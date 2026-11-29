"""Paper track record for posted alerts: how each BUY alert's stock did 1 week, 30 days and 90 days after it was
posted, next to the S&P 500 (SPY) over the same days, plus one self-updating scoreboard message in the channel.

The same file lives in WhiskeyGinger/insider-buys and WhiskeyGinger/congress-trades; keep the two copies identical.
Prices: Yahoo's free chart API, falling back to Stooq's free CSV. They are fetched at most once a day, after the US
market closes. The ledger is never pruned. It is kept in the workflow cache and copied to this repo's `data` branch
(track.json), which restores it if the cache is ever lost. Research only, not investment advice.
"""
import csv, datetime as dt, hashlib, io, json, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

LEDGER=Path('.state/track.json')
TICKER_RX=re.compile(r'^[A-Z]{1,5}([.-][A-Z]{1,2})?$')
HORIZONS=((7,'1 week'),(30,'30 days'),(90,'90 days'))
NO_DATA_AFTER=14          # days without any price for a ticker before it is marked untrackable
MAX_TICKERS=80            # price requests per daily update (SPY included)
COLOR=15844367

def central(now):
    """US Central time (DST from the US rule), without a timezone database."""
    now=now.astimezone(dt.timezone.utc); y=now.year
    def sunday(month, n):
        d=dt.date(y,month,1); d+=dt.timedelta(days=(6-d.weekday())%7); return d+dt.timedelta(weeks=n-1)
    start=dt.datetime.combine(sunday(3,2),dt.time(8),dt.timezone.utc); end=dt.datetime.combine(sunday(11,1),dt.time(7),dt.timezone.utc)
    return now+dt.timedelta(hours=-5 if start<=now<end else -6)

# --- ledger ------------------------------------------------------------------------------------------------------------
def load(path=LEDGER):
    try: d=json.loads(Path(path).read_text()); d=d if isinstance(d,dict) else {}
    except (OSError,ValueError): d={}
    d.setdefault('alerts',[]); d.setdefault('board',{}); d.setdefault('priced_on',''); return d

def save(ledger, path=LEDGER):
    Path(path).parent.mkdir(parents=True,exist_ok=True); Path(path).write_text(json.dumps(ledger,indent=1,sort_keys=True))

def add(ledger, alerts):
    """Record BUY alerts that were posted: dicts with id, ticker, posted (YYYY-MM-DD), who, detail, url.
    Unknown or odd tickers are skipped (they can't be priced). Returns how many were added."""
    have={a['id'] for a in ledger['alerts']}; n=0
    for a in alerts:
        tk=str(a.get('ticker') or '').upper().replace('/','.')
        if not a.get('id') or a['id'] in have or not TICKER_RX.match(tk) or not a.get('posted'): continue
        ledger['alerts'].append({'id':str(a['id']),'ticker':tk,'posted':a['posted'],'who':a.get('who') or '','detail':a.get('detail') or '',
                                 'url':a.get('url') or '','entry':None,'results':{},'status':'tracking'})
        have.add(a['id']); n+=1
    return n

# --- prices --------------------------------------------------------------------------------------------------------------
def fetch_text(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (AlertTrackRecord/1.0)'})
    with urllib.request.urlopen(req,timeout=30) as r: return r.read().decode()

def closes(ticker, start, end, fetch=fetch_text):
    """Daily closes [(date, close)] from Yahoo's chart API, falling back to Stooq's CSV. [] if neither has data."""
    t0=int(dt.datetime.combine(start,dt.time(),dt.timezone.utc).timestamp()); t1=int(dt.datetime.combine(end+dt.timedelta(days=1),dt.time(),dt.timezone.utc).timestamp())
    try:
        r=json.loads(fetch('https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d'%(urllib.parse.quote(ticker.replace('.','-')),t0,t1)))['chart']['result'][0]
        out=[(dt.datetime.fromtimestamp(ts,dt.timezone.utc).date(),c) for ts,c in zip(r['timestamp'],r['indicators']['quote'][0]['close']) if c]
        if out: return out
    except Exception: pass
    try:
        rows=csv.DictReader(io.StringIO(fetch('https://stooq.com/q/d/l/?s=%s.us&d1=%s&d2=%s&i=d'%(ticker.lower().replace('.','-'),start.strftime('%Y%m%d'),end.strftime('%Y%m%d')))))
        return [(dt.date.fromisoformat(r['Date']),float(r['Close'])) for r in rows if r.get('Close') not in (None,'','null') and float(r['Close'])>0]
    except Exception: return []

def first_on_or_after(series, day):
    return next(((d,c) for d,c in series if d>=day),None)

def due(now):
    """Prices update once a day after the 3 PM Central close (or any time once a day has been missed)."""
    return central(now).hour>=16

def update(ledger, now, fetch=fetch_text, sleep=time.sleep, pause=0.3, max_tickers=MAX_TICKERS, force=False):
    """Fill entry prices and 1-week / 30-day / 90-day results. Entry = the close on the day the alert was posted
    (the first close on or after it), which is what a member could have bought at. Returns a small report."""
    today=central(now).date(); rep={'priced':0,'results':0,'requests':0,'no_data':0}
    last=ledger.get('priced_on') or ''
    if not force and (last==today.isoformat() or (not due(now) and last>=(today-dt.timedelta(days=1)).isoformat())):
        rep['skipped']='already_priced_today' if last==today.isoformat() else 'before_market_close'; return rep
    open_=[a for a in ledger['alerts'] if a['status']=='tracking']
    if not open_: ledger['priced_on']=today.isoformat(); return rep
    start=min(dt.date.fromisoformat(a['posted']) for a in open_)-dt.timedelta(days=3)
    cache={}
    def series(t):
        if t not in cache:
            if len(cache)>=max_tickers: return None
            s=closes(t,start,today,fetch); rep['requests']+=1
            cache[t]=s if due(now) else [x for x in s if x[0]<today]      # before the close, today's bar is still moving
            if pause: sleep(pause)
        return cache[t]
    spy=series('SPY')
    if not spy: rep['error']='no_spy_prices'; return rep              # try again next run; never record results without the benchmark
    for a in sorted(open_,key=lambda a:a['posted']):
        s=series(a['ticker'])
        if s is None: continue                                         # request budget used up; continue tomorrow
        posted=dt.date.fromisoformat(a['posted'])
        if not s:
            if (today-posted).days>=NO_DATA_AFTER: a['status']='no_data'; rep['no_data']+=1
            continue
        if not a['entry']:
            e=first_on_or_after(s,posted); m=first_on_or_after(spy,e[0]) if e else None
            if not e or not m: continue
            a['entry']={'date':e[0].isoformat(),'close':e[1],'spy':m[1]}; rep['priced']+=1
        ed=dt.date.fromisoformat(a['entry']['date'])
        for days,_ in HORIZONS:
            if str(days) in a['results']: continue
            target=ed+dt.timedelta(days=days); x=first_on_or_after(s,target); m=first_on_or_after(spy,target)
            if not x or not m: continue
            a['results'][str(days)]={'date':x[0].isoformat(),'ret':round(x[1]/a['entry']['close']-1,5),'spy':round(m[1]/a['entry']['spy']-1,5)}
            rep['results']+=1
        if all(str(d) in a['results'] for d,_ in HORIZONS): a['status']='done'
    ledger['priced_on']=today.isoformat(); return rep

# --- scoreboard ------------------------------------------------------------------------------------------------------------
def pct(x): return '%s%.1f%%'%('+' if x>=0 else '−',abs(x)*100)

def stats(ledger, days):
    rs=[a['results'][str(days)] for a in ledger['alerts'] if str(days) in a['results']]
    if not rs: return None
    n=len(rs); avg=sum(r['ret'] for r in rs)/n; mkt=sum(r['spy'] for r in rs)/n
    return {'n':n,'avg':avg,'mkt':mkt,'beat':sum(r['ret']>r['spy'] for r in rs),'up':sum(r['ret']>0 for r in rs)}

def board(ledger, now, title, noun, since=None):
    """The scoreboard embed. `noun` is what was alerted, e.g. 'insider buys' or 'Congress buys'."""
    lines=[]
    for days,label in HORIZONS:
        s=stats(ledger,days)
        if not s: lines.append('**After %s:** not enough time has passed yet'%label); continue
        lines.append('**After %s** (%d alert%s): avg **%s** vs S&P 500 **%s** · beat the market **%d of %d** · went up %d of %d'%(
            label,s['n'],'' if s['n']==1 else 's',pct(s['avg']),pct(s['mkt']),s['beat'],s['n'],s['up'],s['n']))
    fields=[{'name':'📊 How the stocks did after each alert','value':'\n'.join(lines)[:1024],'inline':False}]
    done=[(a,a['results']['30']) for a in ledger['alerts'] if '30' in a['results']]
    if len(done)>=3:
        best=max(done,key=lambda x:x[1]['ret']); worst=min(done,key=lambda x:x[1]['ret'])
        fmt=lambda x:'**%s** %s (%s, posted %s)'%(x[0]['ticker'],pct(x[1]['ret']),x[0]['who'] or noun,nice(x[0]['posted']))
        fields.append({'name':'🏅 Best and worst after 30 days','value':('Best: %s\nWorst: %s'%(fmt(best),fmt(worst)))[:1024],'inline':False})
    tracking=sum(a['status']=='tracking' for a in ledger['alerts']); total=len(ledger['alerts'])
    since=since or min((a['posted'] for a in ledger['alerts']),default=None)
    fields.append({'name':'📒 What this is','value':(
        'Every %s alert is tracked from the **closing price on the day it was posted**: what you could have bought at. '
        'Results count wins **and** losses, nothing is removed. **%d** alerts tracked%s, **%d** still waiting for their 90-day result.\n'
        '_Beating the S&P 500 is the bar: anyone can buy the whole market instead. Past results don\'t predict future ones. Not financial advice._')%(
        noun,total,(' since %s'%nice(since)) if since else '',tracking)[:1024],'inline':False})
    return {'title':title,'color':COLOR,'fields':fields,'timestamp':now.isoformat(),
            'footer':{'text':'Updates itself once a day after the market closes'}}

def nice(iso):
    try: d=dt.date.fromisoformat(iso); return d.strftime('%b ')+str(d.day)
    except (TypeError,ValueError): return str(iso)

# --- one message, edited in place ---------------------------------------------------------------------------------------------
def _fp(*parts): return hashlib.sha256(json.dumps(parts,sort_keys=True,default=str).encode()).hexdigest()[:16]

def _request(url, payload, method, opener):
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','User-Agent':'AlertTrackRecord/1.0'},method=method)
    try:
        with opener(req,timeout=30) as r:
            body=r.read() or b'{}'
            return 200<=r.status<300, json.loads(body)
    except urllib.error.HTTPError as e: return False,{'error':'http_%d'%e.code}
    except (OSError,ValueError): return False,{'error':'connection_error'}

def publish(ledger, hook, payload, opener=urllib.request.urlopen):
    """Edit the saved scoreboard message; post a new one if there is none, the webhook changed, or the edit fails
    (e.g. it was deleted). Never pings anyone. Skips the call when only the timestamp changed."""
    b=ledger.setdefault('board',{}); e=payload['embeds'][0]
    fp=_fp([f for f in e['fields']]); hk=_fp(hook); base,_,query=hook.partition('?')
    same=b.get('hook')==hk and b.get('message_id')
    if same and b.get('content')==fp: return {'board':'unchanged'}
    payload=dict(payload,allowed_mentions={'parse':[]})
    if same:
        ok,_=_request(base.rstrip('/')+'/messages/'+urllib.parse.quote(str(b['message_id']),safe='')+('?'+query if query else ''),payload,'PATCH',opener)
        if ok: b['content']=fp; return {'board':'edited'}
    ok,body=_request(hook+('&' if '?' in hook else '?')+'wait=true',payload,'POST',opener)
    if ok and body.get('id'): ledger['board']={'message_id':body['id'],'hook':hk,'content':fp}; return {'board':'posted'}
    return {'board':'failed','error':body.get('error')}

def daily(ledger, now, hook, title, noun, since=None, username='Track Record', fetch=fetch_text, sleep=time.sleep, opener=urllib.request.urlopen, force=False):
    """Main entry: update prices (once a day) and refresh the scoreboard when prices changed. Never raises."""
    try:
        rep=update(ledger,now,fetch,sleep,force=force)
        if hook and ledger['alerts'] and 'skipped' not in rep and 'error' not in rep:
            rep.update(publish(ledger,hook,{'username':username,'embeds':[board(ledger,now,title,noun,since)]},opener))
        return rep
    except Exception as e: return {'error':type(e).__name__}
