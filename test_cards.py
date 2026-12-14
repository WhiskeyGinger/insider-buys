import json, os, unittest, urllib.error
import cardkit, insiders as I

B={'issuer':{'cik':'1','name':'A&B <Corp>','ticker':'EXMP'},'owner':{'name':'JANE EXAMPLE','director':False,'officer':True,'ten_pct':False,'title':'Chief Executive Officer'},
   'co_owners':[],'shares':40000,'value':1.2e6,'avg_price':30.0,'after':250000,'first_date':'2026-11-24','last_date':'2026-11-24','trades':1,'plan':False}

class Card(unittest.TestCase):
    def test_content_and_escaping(self):
        h=I.card_html(B,'2026-11-26',3)
        for s in ('$1.2M','CEO bought','Traded Nov 24','JANE EXAMPLE','CHIEF EXECUTIVE OFFICER','$30.00','40,000 shares','NOW OWNS 250,000 SHARES','+19% MORE','3 insiders','3 INSIDERS','SEC Form 4 · filed Nov 26','A&amp;B &lt;Corp&gt;'):
            self.assertIn(s,h)
        self.assertNotIn('<Corp>',h)
    def test_plan_and_single_insider(self):
        h=I.card_html(dict(B,plan=True),'2026-11-26',1)
        self.assertIn('10b5-1 PLAN',h); self.assertIn('OPEN-MARKET BUY',h); self.assertNotIn('insiders</div>',h)
    def test_short_roles(self):
        self.assertEqual(I.short_role({'title':'Chief Financial Officer','officer':True}),'CFO')
        self.assertEqual(I.short_role({'title':'','director':True}),'Director')
    @unittest.skipUnless(cardkit.chrome(),'needs Chrome (present on GitHub runners)')
    def test_real_render(self):
        # A cold Chrome start on a busy runner sometimes takes longer than 40 s (Dec 9 failure); the real run
        # falls back to a text post then, so retry here instead of failing the whole hourly check.
        p=None
        for _ in range(3):
            p=cardkit.render(I.card_html(B,'2026-11-26',3),'t.png',I.CARD_H,timeout=90)
            if p: break
        self.assertTrue(p); self.assertEqual(open(p,'rb').read(4),b'\x89PNG')

class Deliver(unittest.TestCase):
    def setUp(self): self.old=os.environ.get('DISCORD_PICK_IMAGES'); os.environ['DISCORD_PICK_IMAGES']='on'; self.reqs=[]
    def tearDown(self):
        if self.old is None: os.environ.pop('DISCORD_PICK_IMAGES',None)
        else: os.environ['DISCORD_PICK_IMAGES']=self.old
    def opener(self, fail_multipart=False):
        test=self
        class R:
            status=200
            def __enter__(s): return s
            def __exit__(s,*a): return False
        def op(req,timeout):
            test.reqs.append(req)
            if fail_multipart and req.headers.get('Content-type','').startswith('multipart'): raise urllib.error.HTTPError(req.full_url,413,'big',{},None)
            return R()
        return op
    def fake(self, page, name, height=None):
        import tempfile, pathlib
        p=pathlib.Path(tempfile.mkdtemp(),name); p.write_bytes(b'\x89PNG'+b'0'*2000); return str(p)
    def msg(self): return I.message([I.embed(B,'2026-11-26','https://sec.gov/x',3)],[I.card_html(B,'2026-11-26',3)])

    def test_multipart_with_card_on_alert_embed(self):
        self.assertTrue(I.deliver('https://d/api/webhooks/1/t',self.msg(),self.opener(),lambda s:None,render=self.fake))
        q=self.reqs[0]; self.assertTrue(q.headers['Content-type'].startswith('multipart/form-data'))
        self.assertIn(b'filename="insider-0.png"',q.data); self.assertIn(b'attachment://insider-0.png',q.data); self.assertNotIn(b'_cards',q.data)

    def test_falls_back_to_text_when_upload_refused_or_render_fails(self):
        self.assertTrue(I.deliver('https://d/api/webhooks/1/t',self.msg(),self.opener(True),lambda s:None,attempts=1,render=self.fake))
        last=json.loads(self.reqs[-1].data); self.assertNotIn('image',last['embeds'][0]); self.assertNotIn('_cards',last)
        self.reqs=[]
        self.assertTrue(I.deliver('https://d/api/webhooks/1/t',self.msg(),self.opener(),lambda s:None,render=lambda p,n,h=None:None))
        self.assertEqual(self.reqs[0].headers['Content-type'],'application/json')

    def test_off_sends_plain_json(self):
        os.environ['DISCORD_PICK_IMAGES']='off'
        self.assertTrue(I.deliver('https://d/api/webhooks/1/t',self.msg(),self.opener(),lambda s:None,render=self.fake))
        self.assertEqual(self.reqs[0].headers['Content-type'],'application/json')

    def test_run_attaches_cards_when_on(self):
        self.assertIn('_cards',I.sample(__import__('datetime').datetime.now()))

if __name__=='__main__': unittest.main()
