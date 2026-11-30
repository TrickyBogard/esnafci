"""Theme and help must stay entirely local and preserve existing application data."""
import http.client
from http.cookies import SimpleCookie
from http.server import HTTPServer
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app, core, demo_data, dashboard_ui

class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.sqlite3"
        demo_data.populate(self.path)
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"theme-csrf",0,demo=True))
        self.port=self.server.server_port
        self.server.RequestHandlerClass=app.handler_for(self.path,"theme-csrf",self.port,demo=True)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
    def req(self,url,fields=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        h=dict(headers or {})
        try:
            if fields is None: conn.request("GET",url,headers=h)
            else:
                h["Content-Type"]="application/x-www-form-urlencoded"
                conn.request("POST",url,urlencode(fields),headers=h)
            r=conn.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode("utf-8")
        finally:conn.close()
    def switch(self,mode,target="/",token="theme-csrf",headers=None):
        return self.req("/theme",dict(csrf=token,mode=mode,return_to=target),headers)
    def test_dark_and_light_on_every_screen(self):
        before=self.path.read_bytes()
        self.assertIn('<html lang="tr" data-theme="light">',self.req("/")[2])
        code,headers,_=self.switch("dark","/reads?dataset=demo&channel=2")
        self.assertEqual(code,303)
        self.assertEqual(headers["Location"],"/reads?dataset=demo&channel=2")
        cookie=headers["Set-Cookie"]
        self.assertIn("HttpOnly",cookie)
        self.assertIn("SameSite=Lax",cookie)
        self.assertIn("Max-Age=31536000",cookie)
        h={"Cookie":cookie.split(";",1)[0]}
        for url in ("/","/?view=catalog","/?view=simulation","/?view=finance","/?view=automation","/?view=adapters","/reads","/publishing","/help"):
            with self.subTest(url=url):
                code,headers,html=self.req(url,headers=h)
                self.assertEqual(code,200)
                self.assertIn('<html lang="tr" data-theme="dark">',html)
                self.assertIn('aria-label="Açık moda geç"',html)
                self.assertIn('name="mode" value="light"',html)
                self.assertEqual(html.count('aria-current="page"'),1)
                self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
                self.assertEqual(html.count("<script"),1)
                self.assertIn('<script src="/assets/workspace.js" defer></script>',html)
                self.assertNotIn("<script>",html)
        code,headers,_=self.switch("light","/help",headers=h)
        self.assertEqual(code,303)
        self.assertEqual(headers["Location"],"/help")
        self.assertIn("commerce_hub_theme=light",headers["Set-Cookie"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_preference_cookie_validation(self):
        for value in ("unknown","<script>","DARK",""):
            code,_,html=self.req("/",headers={"Cookie":"commerce_hub_theme="+value})
            self.assertEqual(code,200)
            self.assertIn('<html lang="tr" data-theme="light">',html)

    def test_theme_requires_csrf_and_same_origin(self):
        self.assertEqual(self.switch("dark",token="wrong")[0],403)
        self.assertEqual(self.switch("dark",headers={"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.switch("auto")[0],400)
        self.assertEqual(self.req("/theme?mode=dark")[0],404)

    def test_theme_never_redirects_offsite_or_mutating_route(self):
        for target in ("https://evil.example/","//evil.example/","/\\evil.example/","/product","/\r\nX-Test: yes","/reads?channel=1&channel=2","/help?evil=1"):
            with self.subTest(target=target):
                code,headers,_=self.switch("dark",target)
                self.assertEqual(code,400)
                self.assertNotIn("Set-Cookie",headers)
        code,headers,_=self.switch("dark","/?view=catalog&q=%C5%9Farj")
        self.assertEqual(code,303)
        self.assertEqual(headers["Location"],"/?view=catalog&q=%C5%9Farj")

    def test_help_covers_modules_safe_limits_and_links(self):
        code,_,html=self.req("/help")
        self.assertEqual(code,200)
        for needle in ('Kullanım rehberi','İlk 5 adım','Merkezi ürün kataloğu','Sipariş ve ortak stok','Finans ve hakediş','Stok &amp; fiyat otomasyonu','Toplu listeleme ve işlem kuyruğu','Kanal veri merkezi','Satış kanalları ve entegrasyonlar','Kanal bağlantıları — mevcut durum','Güvenlik ve veri alanları','Sık sorulanlar','Başlatma ve bakım komutları','Canlı yazma kapalı','Pazarama','GetirÇarşı','python3 app.py --demo --port 8766'):
            self.assertIn(needle,html)
        for href in ('/','/?view=catalog','/?view=simulation','/?view=finance','/?view=automation','/publishing','/reads','/?view=adapters'):
            self.assertIn('href="'+href+'"',html)
        self.assertIn('href="/help"',self.req("/")[2])

    def test_return_url_in_theme_form_and_tracking(self):
        code,_,html=self.req("/?view=catalog&q=DEMO-002&utm_source=chatgpt.com")
        self.assertEqual(code,200)
        self.assertIn('name="return_to" value="/?view=catalog&amp;q=DEMO-002"',html)
        self.assertIn('aria-label="Koyu moda geç"',html)

class ContrastTests(unittest.TestCase):
    def test_theme_palette_contrast(self):
        # WCAG-style sRGB contrast check on the actual CSS tokens, not screenshots.
        def luminance(value):
            rgb=[int(value[i:i+2],16)/255 for i in (1,3,5)]
            return sum(w*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for w,x in zip((.2126,.7152,.0722),rgb))
        def contrast(a,b):
            la,lb=sorted((luminance(a),luminance(b)))
            return (lb+.05)/(la+.05)
        rules=re.findall(r':root(?:\[data-theme="dark"\])?\{([^}]+)\}',dashboard_ui.CSS)
        self.assertEqual(len(rules),2)
        for rule in rules:
            tokens=dict(re.findall(r'--([\w-]+):(#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3}))',rule))
            def expand(v):
                return "#"+"".join(c*2 for c in v[1:]) if len(v)==4 else v
            for fg,bg in [('ink','paper'),('ink','page'),('ink','input'),('muted','paper'),('muted','page'),('link','paper'),('link','page'),('button-text','brand'),('button-text','brand-hover'),('side-text','side'),('side-muted','side'),('gold-text','gold'),('notice-text','notice-bg'),('ok-text','ok-bg'),('error-text','error-bg'),('neutral-text','neutral-bg')]:
                with self.subTest(fg=fg,bg=bg,rule=rule[:30]):
                    self.assertGreaterEqual(contrast(expand(tokens[fg]),expand(tokens[bg])),4.5)
