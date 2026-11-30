"""Browser form-policy and progressively disclosed UI regression tests."""
import http.client
from http.server import HTTPServer
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import threading
from urllib.parse import urlencode
import unittest
import app, core, demo_data, local_access

class Markup(HTMLParser):
    """Collect the actual form fields, links and disclosure states from HTML."""
    def __init__(self, html):
        super().__init__()
        self.forms=[]; self.form=None; self.details=[]; self.links=[]
        self.feed(html)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="form":
            self.form={"action":a.get("action"),"method":a.get("method"),"fields":{},"buttons":[]}
            self.forms.append(self.form)
        elif tag=="input" and self.form is not None and a.get("name"):
            self.form["fields"][a["name"]]=a.get("value","")
        elif tag=="button" and self.form is not None and a.get("name"):
            self.form["buttons"].append(a)
        elif tag=="details":
            self.details.append(a)
        elif tag=="a":
            self.links.append(a)
    def handle_endtag(self, tag):
        if tag=="form":self.form=None
    def post_fields(self,path,mode=None):
        form=next(x for x in self.forms if x["action"]==path and x["method"]=="post")
        fields=form["fields"].copy()
        if mode is not None:
            # Only the activated submit button is a successful form control.
            clicked=next(b for b in form["buttons"] if b.get("name")=="mode" and b.get("value")==mode)
            fields[clicked["name"]]=clicked["value"]
        return fields

class BrowserFormAndUI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.sqlite3"
        demo_data.populate(self.path)
        self.access=local_access.LocalAccess()
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,demo=True))
        self.port=self.server.server_port
        self.origin=f"http://127.0.0.1:{self.port}"
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,demo=True)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
    def req(self,path,fields=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        h=dict(headers or {})
        try:
            if fields is None:c.request("GET",path,headers=h)
            else:
                h["Content-Type"]="application/x-www-form-urlencoded"
                c.request("POST",path,urlencode(fields),headers=h)
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode("utf-8")
        finally:c.close()
    def test_policy_and_real_theme_form_roundtrip(self):
        # Fetch standard §3.2: a no-referrer HTML navigation POST gets Origin:null.
        # A same-origin policy preserves Origin for forms submitted on the local host.
        # This models those request headers, not a real browser render.
        before=self.path.read_bytes()
        for host in (f"127.0.0.1:{self.port}",f"localhost:{self.port}"):
            headers={"Host":host}
            status,h,html=self.req("/?view=catalog&q=DEMO",headers=headers)
            self.assertEqual(status,200)
            self.assertEqual(h["Referrer-Policy"],"same-origin")
            fields=Markup(html).post_fields("/theme","dark")
            self.assertEqual(fields["mode"],"dark")
            browser_headers={**headers,"Origin":"http://"+host,"Referer":"http://"+host+"/?view=catalog&q=DEMO"}
            code,h,_=self.req("/theme",fields,browser_headers)
            self.assertEqual(code,303)
            self.assertIn("commerce_hub_theme=dark",h["Set-Cookie"])
            self.assertEqual(h["Location"],"/?view=catalog&q=DEMO")
            headers["Cookie"]=h["Set-Cookie"].split(";",1)[0]
            _,h,html=self.req("/?view=catalog&q=DEMO",headers=headers)
            self.assertIn('data-theme="dark"',html)
            self.assertEqual(h["Referrer-Policy"],"same-origin")
            fields=Markup(html).post_fields("/theme","light")
            self.assertEqual(fields["mode"],"light")
            code,h,_=self.req("/theme",fields,{**browser_headers,"Cookie":headers["Cookie"]})
            self.assertEqual(code,303)
            self.assertIn("commerce_hub_theme=light",h["Set-Cookie"])
        self.assertEqual(self.path.read_bytes(),before)
    def test_null_foreign_mismatched_origin_refused_even_with_csrf(self):
        _,_,html=self.req("/")
        fields=Markup(html).post_fields("/theme","dark")
        for origin in ("null","https://evil.example",f"http://localhost:{self.port}",f"http://127.0.0.1:{self.port+1}"):
            with self.subTest(origin=origin):
                code,h,_=self.req("/theme",fields,{"Origin":origin})
                self.assertEqual(code,403)
                self.assertNotIn("Set-Cookie",h)
        self.assertEqual(self.req("/theme",{**fields,"csrf":"wrong"},{"Origin":self.origin})[0],403)
    def test_normal_login_and_product_form_with_browser_origin(self):
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=self.access)
        status,h,html=self.req("/")
        self.assertEqual(status,401)
        self.assertEqual(h["Referrer-Policy"],"same-origin")
        fields=Markup(html).post_fields("/login")
        fields["code"]=self.access.code
        code,h,_=self.req("/login",fields,{"Origin":self.origin})
        self.assertEqual(code,303)
        self.assertEqual(h["Referrer-Policy"],"same-origin")
        headers={"Cookie":h["Set-Cookie"].split(";",1)[0],"Origin":self.origin}
        _,_,html=self.req("/?view=catalog&edit=DEMO-002",headers=headers)
        fields=Markup(html).post_fields("/product")
        fields["stock"]="9"
        self.assertEqual(self.req("/product",fields,headers)[0],303)
        product=next(x for x in core.read_all(self.path)[0] if x["sku"]=="DEMO-002")
        self.assertEqual(product["stock"],9)
        _,_,html=self.req("/",headers=headers)
        fields=Markup(html).post_fields("/logout")
        self.assertEqual(self.req("/logout",fields,headers)[0],303)
        self.assertEqual(self.req("/",headers=headers)[0],401)
    def test_daily_navigation_and_advanced_pages_remain_reachable(self):
        for route in ("/","/?view=catalog","/?view=simulation","/?view=finance","/help","/?view=automation","/publishing","/reads","/?view=adapters"):
            code,_,html=self.req(route)
            self.assertEqual(code,200)
            tree=Markup(html)
            advanced=next(x for x in tree.details if x.get("class")=="advanced-nav")
            self.assertEqual("open" in advanced, route in ("/?view=automation","/publishing","/reads","/?view=adapters"))
            self.assertEqual(sum(x.get("aria-current")=="page" for x in tree.links),1)
            for link in ("/?view=automation","/publishing","/reads","/?view=adapters"):
                self.assertIn(link,[x.get("href") for x in tree.links])
        _,_,html=self.req("/")
        self.assertIn('id="daily-summary"',html)
        self.assertIn('<details class="optional-panel advanced-status">',html)
    def test_secondary_actions_remain_in_collapsed_sections(self):
        _,_,html=self.req("/?view=catalog")
        self.assertIn('<details class="optional-panel"><summary>Excel / CSV ürün aktarımı</summary>',html)
        self.assertIn('<details class="optional-panel"><summary>Kanal bazlı fiyat ve katkı tahmini</summary>',html)
        tree=Markup(html)
        for action in ("/product","/import","/offer"):
            self.assertIn(action,[x["action"] for x in tree.forms])
        _,_,html=self.req("/?view=simulation")
        self.assertIn('<details><summary>Test oturumları ve stok durumu</summary>',html)
        self.assertIn('<details class="new-order">',html)
        tree=Markup(html)
        for action in ("/sim_order","/sim_start","/sim_trendyol","/sim_cancel"):
            self.assertIn(action,[x["action"] for x in tree.forms])
        _,_,html=self.req("/?finance=local")
        self.assertIn('<details><summary>Finans kayıtlarını dosyadan aktar</summary>',html)
        self.assertIn('<details><summary>Hakediş hareketleri</summary>',html)
