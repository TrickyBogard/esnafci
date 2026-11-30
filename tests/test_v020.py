import http.client
from http.server import HTTPServer
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app,core,i18n,dashboard_ui as ui,local_access
import json,runpy
ROOT=Path(__file__).resolve().parents[1]
class LocaleTests(unittest.TestCase):
    def tearDown(self):i18n.set_language("tr")
    def test_catalog_30_languages_complete(self):
        source=(ROOT/"locales/catalog.tsv").read_text(encoding="utf-8").splitlines()
        keys=source[0].split("|")[3:]
        self.assertEqual(len(i18n.LOCALES),30)
        for code,loc in i18n.LOCALES.items():
            self.assertEqual(set(loc["messages"]),set(keys),code)
            self.assertTrue(all(v.strip() for v in loc["messages"].values()),code)
    def test_preferred_language(self):
        for header,wanted in [("zh-HK","zh-Hant"),("zh-CN","zh-Hans"),("es-MX,en;q=.8","es"),("en;q=.1,ar;q=.9","ar"),("unknown;q=1","tr"),("en;q=0","tr"),("tr-TR","tr")]:
            self.assertEqual(i18n.preferred(header),wanted)
    def test_all_shells_and_login_keep_data_untranslated(self):
        for code,loc in i18n.LOCALES.items():
            i18n.set_language(code)
            body='<p id="product">Ürünler &amp; test SKU</p>'
            markup=ui.shell("Genel bakış","overview",body,demo=True,token="csrf")
            self.assertIn(f'lang="{code}"',markup)
            self.assertIn(body,markup)
            self.assertIn('action="/language"',markup)
            if code!="tr":
                self.assertIn(loc["messages"]["partial"],markup)
                self.assertIn(loc["messages"]["demoNotice"],markup)
            login=ui.login_page("csrf")
            self.assertIn('name="code"',login)
            self.assertIn('action="/language"',login)
    def test_rtl(self):
        for code in ("ar","ur","fa"):
            i18n.set_language(code)
            self.assertIn('dir="rtl"',ui.login_page("csrf"))
    def test_untrusted_locale_rejected(self):
        i18n.set_language('<script>')
        self.assertEqual(i18n.current(),"tr")
        with self.assertRaises(ValueError):app.appearance_cookie("commerce_hub_language","bad")

class LocaleHTTP(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"catalog.sqlite3";core.init(self.path)
        self.access=local_access.LocalAccess()
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,access=self.access))
        self.port=self.server.server_port
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=self.access)
        t=threading.Thread(target=self.server.serve_forever,daemon=True);t.start()
        self.addCleanup(self.server.server_close);self.addCleanup(t.join);self.addCleanup(self.server.shutdown)
    def req(self,path,data=None,headers=None):
        h=dict(headers or {})
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            if data is None:c.request("GET",path,headers=h)
            else:
                h["Content-Type"]="application/x-www-form-urlencoded";c.request("POST",path,urlencode(data),headers=h)
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read().decode()
        finally:c.close()
    def test_browser_locale_before_login(self):
        status,h,body=self.req("/",headers={"Accept-Language":"ar, en;q=.9"})
        self.assertEqual(status,401);self.assertIn('lang="ar" dir="rtl"',body)
    def test_language_selection_and_session_still_locked(self):
        status,h,body=self.req("/language",{"csrf":"csrf","mode":"ja","return_to":"/studio"})
        self.assertEqual(status,303);self.assertEqual(h["Location"],"/")
        self.assertIn("HttpOnly; SameSite=Lax",h["Set-Cookie"])
        cookie=h["Set-Cookie"].split(";",1)[0]
        status,h,body=self.req("/",headers={"Cookie":cookie,"Accept-Language":"tr"})
        self.assertEqual(status,401);self.assertIn('lang="ja"',body)
        self.assertEqual(self.req("/product",{"csrf":"csrf"})[0],403)
    def test_language_csrf_redirect_and_origin(self):
        d={"csrf":"csrf","mode":"fr","return_to":"/"}
        self.assertEqual(self.req("/language",{**d,"csrf":"wrong"})[0],403)
        self.assertEqual(self.req("/language",{**d,"mode":"invalid"})[0],400)
        self.assertEqual(self.req("/language",{**d,"return_to":"//evil.example"})[0],400)
        self.assertEqual(self.req("/language",d,{"Origin":"https://evil.example"})[0],403)
    def test_authenticated_locale_preserves_route(self):
        status,h,_=self.req("/login",{"csrf":"csrf","code":self.access.code})
        self.assertEqual(status,303)
        cookie=h["Set-Cookie"].split(";",1)[0]
        status,h,_=self.req("/language",{"csrf":"csrf","mode":"es","return_to":"/?view=catalog"},headers={"Cookie":cookie})
        self.assertEqual(status,303);self.assertEqual(h["Location"],"/?view=catalog")
        lang=h["Set-Cookie"].split(";",1)[0]
        status,h,body=self.req("/?view=catalog",headers={"Cookie":cookie+"; "+lang})
        self.assertEqual(status,200);self.assertIn('lang="es"',body)
        self.assertIn("Productos",body)
