"""Odds & Ends picture cards: one shared look for every scanner's Discord alerts (house style v2, Dec 2026).

The same file is copied into each scanner repo; keep the copies identical. A card is HTML inside the brand frame
(logo mark, ODDS & ENDS wordmark, a channel tag, a pill on the right). Headless Chrome turns it into a PNG; Chrome
is preinstalled on GitHub's Ubuntu runners. The PNG is attached to the webhook message, and the embed shows it with
image = attachment://<name>. Any failure (no Chrome, render error, upload refused) returns None or False, so the
caller sends its normal text message instead. Alerts are never lost because of a picture. No logos or trademarks of
other companies are drawn; only text, colors and, where the source provides one, its own promo image.
"""
import html, json, os, shutil, subprocess, tempfile, time, urllib.error, urllib.request, uuid
from pathlib import Path

W, H = 1000, 560
GREEN, GOLD, INK, MUTED, EMBER = '#8BFF2E', '#F2C230', '#0c0f0a', '#aab3a3', '#FF7A59'
GOLD_INT = 0xF2C230            # embed side color for every scanner

# The cast: one avatar per scanner (brand/avatars in WhiskeyGinger/prediction-contest, public).
AVATAR_BASE = 'https://raw.githubusercontent.com/WhiskeyGinger/prediction-contest/main/brand/avatars/'
CAST = {'analyst': 'Kalshi Picks', 'whale': 'Whale Watch', 'frog': 'Meme Radar', 'insider': 'Insider Buys',
        'capitol': 'Congress Trades', 'gamer': 'Free Games', 'jackpot': 'Lottery Value', 'clock': 'Crunch Time'}

def identity(who, name=None):
    """Webhook username + avatar for one member of the cast: {'username': 'Odds & Ends · Insider Buys', 'avatar_url': ...}."""
    return {'username': 'Odds & Ends · ' + (name or CAST.get(who, who)), 'avatar_url': AVATAR_BASE + who + '.png'}

def esc(s): return html.escape(str(s if s is not None else ''))

def enabled(env=None):
    return (os.environ if env is None else env).get('DISCORD_PICK_IMAGES', 'off').lower() == 'on'

def shade(hex_color, f):
    """Darken #rrggbb by factor f (0..1) so white text always reads on it."""
    h = str(hex_color).lstrip('#')
    try: r, g, b = (int(h[i:i+2], 16) for i in (0, 2, 4))
    except ValueError: r, g, b = 11, 61, 11
    return '#%02x%02x%02x' % (int(r*f), int(g*f), int(b*f))

CSS = '''
:root{--green:%(green)s;--gold:%(gold)s;--ink:%(ink)s;--panel:rgba(8,10,8,.74);--muted:%(muted)s}
*{box-sizing:border-box}html,body{margin:0;background:transparent}
body{font-family:Inter,"Helvetica Neue",Arial,"Liberation Sans","DejaVu Sans",sans-serif}
.m{font-family:"JetBrains Mono","DejaVu Sans Mono","Liberation Mono",monospace}
.card{width:%(w)dpx;height:%(h)dpx;position:relative;overflow:hidden;border-radius:28px;padding:40px 52px;color:#fff;background:%(bg)s;border:2px solid rgba(242,194,48,.45)}
.card:before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(135deg,rgba(139,255,46,.035) 0 2px,transparent 2px 16px)}
.card>*{position:relative}
.ghost{position:absolute;font-weight:800;font-size:200px;letter-spacing:-6px;opacity:.07;top:50px;right:40px;white-space:nowrap}
.top{display:flex;align-items:center;justify-content:space-between}
.brand{display:flex;align-items:center;gap:14px}.mark{width:58px;height:58px;border-radius:50%%;border:3px solid var(--green);background:radial-gradient(circle,#26360f,#070906);display:flex;align-items:center;justify-content:center;font-weight:800;color:var(--gold);font-size:18px}
.word{font-weight:800;font-size:30px;letter-spacing:2px}.word span{color:var(--green)}
.tag{font-weight:700;letter-spacing:4px;color:var(--muted);font-size:20px;margin-left:18px;padding-left:18px;border-left:2px solid rgba(255,255,255,.2)}
.pill{background:var(--green);color:var(--ink);font-weight:800;letter-spacing:3px;padding:12px 26px;border-radius:40px;font-size:20px;white-space:nowrap}
.row{display:flex;align-items:center;gap:22px;margin-top:26px}
.badge{background:var(--green);color:var(--ink);font-weight:700;font-size:40px;padding:10px 22px;border-radius:14px;white-space:nowrap}
.kind{font-weight:800;font-size:34px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.when{margin-left:auto;color:#d9dde3;font-size:26px;font-weight:500;white-space:nowrap}
.sub{color:#d6dbe0;font-size:28px;margin:14px 0 22px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.box{background:var(--panel);border:1px solid rgba(255,255,255,.08);border-radius:22px;padding:22px 30px;display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;gap:20px}
.big{font-weight:800;font-size:38px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.src{letter-spacing:3px;color:var(--muted);font-size:19px;margin-top:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.num{font-weight:700;font-size:42px;text-align:right;white-space:nowrap}.note{color:var(--muted);font-size:21px;text-align:right;margin-top:4px;white-space:nowrap}
.grn{color:var(--green)}.gold{color:var(--gold)}.red{color:%(ember)s}
.ctx{color:var(--muted);font-size:22px;letter-spacing:2px;margin-top:34px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.head{font-weight:800;font-size:74px;letter-spacing:-1.5px;line-height:1.02;margin-top:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.line{color:#d8ddd2;font-size:26px;margin-top:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tiles{position:absolute;left:52px;right:52px;bottom:78px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.tile{background:#141a12;border-radius:16px;padding:16px 20px}.tile .k{color:var(--muted);font-size:17px;letter-spacing:2px}.tile .v{font-weight:700;font-size:38px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.foot{position:absolute;left:52px;right:52px;bottom:30px;display:flex;justify-content:space-between;color:var(--muted);font-size:19px;letter-spacing:1px}
'''

def page(body, tag, pill='', bg=None, height=H, foot_left='', foot_right='Not financial advice'):
    """A full card: brand header (logo mark, wordmark, `tag`, `pill`), then `body` (already-escaped HTML), then a footer."""
    bg = bg or INK
    css = CSS % dict(green=GREEN, gold=GOLD, ink=INK, muted=MUTED, ember=EMBER, w=W, h=height, bg=bg)
    pill_html = '<div class="pill m">%s</div>' % esc(pill) if pill else ''
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card">'
            '<div class="top"><div class="brand"><div class="mark">O&amp;E</div><div class="word">ODDS <span>&amp;</span> ENDS</div>'
            '<div class="tag m">%s</div></div>%s</div>%s<div class="foot m"><span>%s</span><span>%s</span></div></div></body></html>'
            % (css, esc(tag), pill_html, body, esc(foot_left), esc(foot_right)))

def standard(tag, ctx, head, line, tiles, pill='', foot_left='Paper-tracked · Not a guarantee', foot_right='', bg=None):
    """The house-style card: context line, one big headline, one plain-English line, up to three number tiles.
    tiles: [(label, value, tone)] with tone '' / 'up' (green ▲) / 'down' (ember ▼); the arrow is added for you."""
    t = []
    for k, v, tone in list(tiles)[:3]:
        cls, arrow = {'up': ('grn', '▲ '), 'down': ('red', '▼ ')}.get(tone, ('', ''))
        t.append('<div class="tile"><div class="k m">%s</div><div class="v m %s">%s%s</div></div>' % (esc(k), cls, arrow, esc(v)))
    body = ('<div class="ctx m">%s</div><div class="head">%s</div><div class="line">%s</div><div class="tiles">%s</div>'
            % (esc(ctx), esc(head), esc(line), ''.join(t)))
    return page(body, tag, pill, bg=bg, foot_left=foot_left, foot_right=foot_right)

def chrome():
    for c in (os.environ.get('CHROME_PATH'), 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'):
        if c and os.path.isfile(c): return c
        if c and shutil.which(c): return shutil.which(c)
    return None

def render(html_page, name='card.png', height=H, timeout=40, run=subprocess.run):
    """PNG path for the page (transparent corners), or None on any failure."""
    exe = chrome()
    if not exe: return None
    out = Path(tempfile.mkdtemp()) / name
    with tempfile.TemporaryDirectory() as d:
        src = Path(d, 'card.html'); src.write_text(html_page, encoding='utf-8')
        cmd = [exe, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', '--force-device-scale-factor=1',
               '--default-background-color=00000000', '--virtual-time-budget=4000', '--window-size=%d,%d' % (W, height),
               '--screenshot=%s' % out, src.as_uri()]
        try: r = run(cmd, capture_output=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired): return None
    return str(out) if r.returncode == 0 and out.is_file() and out.stat().st_size > 1000 else None

def multipart(payload, files):
    """(body, content type) for a webhook message with attached files [(filename, path)]."""
    b = '----oddsends' + uuid.uuid4().hex; out = []
    pj = dict(payload, attachments=[{'id': i, 'filename': n} for i, (n, _) in enumerate(files)])
    out.append(('--%s\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n' % b).encode() + json.dumps(pj).encode() + b'\r\n')
    for i, (n, p) in enumerate(files):
        out.append(('--%s\r\nContent-Disposition: form-data; name="files[%d]"; filename="%s"\r\nContent-Type: image/png\r\n\r\n' % (b, i, n)).encode() + Path(p).read_bytes() + b'\r\n')
    out.append(('--%s--\r\n' % b).encode())
    return b''.join(out), 'multipart/form-data; boundary=' + b

def post_files(hook, payload, files, opener=urllib.request.urlopen, sleep=time.sleep, attempts=3, ua='OddsEndsCards/1.0'):
    """POST a message with attached files. True when Discord accepted it. Never raises."""
    try: data, ctype = multipart(payload, files)
    except OSError: return False
    url = hook + ('&' if '?' in hook else '?') + 'wait=true'
    for a in range(attempts):
        try:
            req = urllib.request.Request(url, data=data, headers={'Content-Type': ctype, 'User-Agent': ua}, method='POST')
            with opener(req, timeout=60) as r: return 200 <= r.status < 300
        except urllib.error.HTTPError as e:
            if e.code == 429: sleep(2); continue
            if e.code < 500: return False
        except (urllib.error.URLError, TimeoutError, OSError): pass
        if a < attempts - 1: sleep(2 ** (a + 1))
    return False

def with_card(payload, embed_index, html_page, name, height=H):
    """(payload with the picture set on embeds[embed_index], files) or (payload, []) when rendering failed."""
    path = render(html_page, name, height)
    if not path: return payload, []
    es = [dict(e) for e in payload.get('embeds', [])]
    if not 0 <= embed_index < len(es): return payload, []
    es[embed_index]['image'] = {'url': 'attachment://' + name}
    return dict(payload, embeds=es), [(name, path)]
