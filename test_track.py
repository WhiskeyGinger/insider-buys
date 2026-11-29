import datetime as dt, json, unittest
import track

AFTER_CLOSE=dt.datetime(2027,3,10,22,0,tzinfo=dt.timezone.utc)      # 4 PM Central (CST in early March before DST? DST starts Mar 14 2027)

def series(start, prices):
    d=start; out=[]
    for p in prices:
        while d.weekday()>=5: d+=dt.timedelta(days=1)
        out.append((d,p)); d+=dt.timedelta(days=1)
    return out

def yahoo(s):
    ts=[int(dt.datetime.combine(d,dt.time(14,30),dt.timezone.utc).timestamp()) for d,_ in s]
    return json.dumps({'chart':{'result':[{'timestamp':ts,'indicators':{'quote':[{'close':[c for _,c in s]}]}}]}})

class Track(unittest.TestCase):
    def setUp(self):
        start=dt.date(2026,11,30)
        self.px={'SPY':series(start,[100+0.1*i for i in range(80)]),'AAA':series(start,[10+0.2*i for i in range(80)])}
        self.calls=[]
    def fetch(self, url):
        self.calls.append(url)
        for t,s in self.px.items():
            if '/chart/%s?'%t in url: return yahoo(s)
        raise OSError('no data')

    def led(self):
        l=track.load('/nonexistent/x.json')
        track.add(l,[{'id':'1','ticker':'AAA','posted':'2026-11-30','who':'Rep. X (D-CA01)'},
                     {'id':'2','ticker':'ZZZZ','posted':'2026-11-30'},{'id':'3','ticker':'not a ticker','posted':'2026-11-30'},
                     {'id':'1','ticker':'AAA','posted':'2026-11-30'}])
        return l

    def test_add_skips_bad_and_duplicate(self):
        self.assertEqual([a['ticker'] for a in self.led()['alerts']],['AAA','ZZZZ'])

    def test_entry_and_results_vs_spy(self):
        l=self.led(); rep=track.update(l,AFTER_CLOSE,self.fetch,lambda s:None)
        a=l['alerts'][0]
        self.assertEqual(a['entry']['date'],'2026-11-30'); self.assertEqual(a['entry']['close'],10)
        r7=a['results']['7']; self.assertEqual(r7['date'],'2026-12-07')
        self.assertAlmostEqual(r7['ret'],0.1); self.assertAlmostEqual(r7['spy'],0.005)
        self.assertIn('30',a['results']); self.assertIn('90',a['results']); self.assertEqual(a['status'],'done')
        self.assertEqual(rep['priced'],1)

    def test_untradeable_ticker_marked_after_two_weeks(self):
        l=self.led(); track.update(l,AFTER_CLOSE,self.fetch,lambda s:None)
        self.assertEqual(l['alerts'][1]['status'],'no_data')

    def test_once_a_day_after_close(self):
        l=self.led(); track.update(l,AFTER_CLOSE,self.fetch,lambda s:None); n=len(self.calls)
        self.assertEqual(track.update(l,AFTER_CLOSE+dt.timedelta(hours=1),self.fetch,lambda s:None)['skipped'],'already_priced_today')
        morning=AFTER_CLOSE+dt.timedelta(hours=16)       # next day 8 AM Central, priced yesterday
        self.assertEqual(track.update(l,morning,self.fetch,lambda s:None)['skipped'],'before_market_close')
        self.assertEqual(len(self.calls),n)

    def test_no_results_without_benchmark(self):
        del self.px['SPY']; l=self.led()
        self.assertEqual(track.update(l,AFTER_CLOSE,self.fetch,lambda s:None)['error'],'no_spy_prices')
        self.assertIsNone(l['alerts'][0]['entry']); self.assertEqual(l['priced_on'],'')

    def test_board_text(self):
        l=self.led(); track.update(l,AFTER_CLOSE,self.fetch,lambda s:None)
        e=track.board(l,AFTER_CLOSE,'📊 T','Congress buy'); text=json.dumps(e,ensure_ascii=False)
        self.assertIn('After 1 week',text); self.assertIn('beat the market **1 of 1**',text); self.assertIn('since Nov 30',text)
        for f in e['fields']: self.assertLessEqual(len(f['value']),1024)

    def test_central_time_dst(self):
        self.assertEqual(track.central(dt.datetime(2026,7,1,21,0,tzinfo=dt.timezone.utc)).hour,16)
        self.assertEqual(track.central(dt.datetime(2026,12,1,22,0,tzinfo=dt.timezone.utc)).hour,16)

class Publish(unittest.TestCase):
    def setUp(self): self.reqs=[]
    def opener(self, status=200, body=b'{"id":"m1"}'):
        test=self
        class R:
            def __init__(s,st,b): s.status=st; s.b=b
            def __enter__(s): return s
            def __exit__(s,*a): return False
            def read(s): return s.b
        def op(req,timeout): test.reqs.append((req.get_method(),req.full_url,json.loads(req.data))); return R(status,body)
        return op
    def payload(self,v): return {'username':'U','embeds':[{'title':'t','fields':[{'name':'a','value':v}]}]}

    def test_post_then_edit_then_skip(self):
        l={'alerts':[],'board':{}}
        self.assertEqual(track.publish(l,'https://d/api/webhooks/1/t',self.payload('x'),self.opener())['board'],'posted')
        self.assertEqual(track.publish(l,'https://d/api/webhooks/1/t',self.payload('x'),self.opener())['board'],'unchanged')
        self.assertEqual(track.publish(l,'https://d/api/webhooks/1/t',self.payload('y'),self.opener())['board'],'edited')
        self.assertEqual([r[0] for r in self.reqs],['POST','PATCH']); self.assertEqual(self.reqs[1][1],'https://d/api/webhooks/1/t/messages/m1')
        self.assertEqual(self.reqs[0][2]['allowed_mentions'],{'parse':[]})

    def test_deleted_message_reposts(self):
        import urllib.error
        l={'alerts':[],'board':{'message_id':'m0','hook':track._fp('https://h'),'content':'old'}}
        def op(req,timeout):
            if req.get_method()=='PATCH': raise urllib.error.HTTPError(req.full_url,404,'gone',{},None)
            return self.opener()(req,timeout)
        self.assertEqual(track.publish(l,'https://h',self.payload('z'),op)['board'],'posted'); self.assertEqual(l['board']['message_id'],'m1')

    def test_daily_never_raises(self):
        self.assertIn('error',track.daily({'alerts':None},AFTER_CLOSE,'h','t','n'))

if __name__=='__main__': unittest.main()
