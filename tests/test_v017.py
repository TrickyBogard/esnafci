"""Focused regression: external navigation, non-sensitive preference cookies, one toolbar."""
from html.parser import HTMLParser
from http.server import HTTPServer
import http.client
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app
import demo_data
import local_access
import product_studio as studio

class Toolbar(HTMLParser):
    def __init__(self,html):
        super().__init__()
        self.forms={};self.current=None;self.inside=False;self.div_depth=0
        self.groups=0;self.body={};self.theme=""
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="html":self.theme=a.get("data-theme")
        if tag=="body":self.body=a
        if tag=="div":
            if self.inside:self.div_depth+=1
            elif a.get("class")=="appearance-toolbar":
                self.inside=True;self.div_depth=1;self.groups+=1
        if self.inside:
            if tag=="form":
                self.current={"action":a["action"],"method":a["method"],"fields":{},"buttons":[]}
                self.forms[a["action"]]=self.current
            elif tag=="input" and self.current is not None:
                self.current["fields"][a["name"]]=a["value"]
            elif tag=="button" and self.current is not None:
                self.current["buttons"].append(a)
    def handle_endtag(self,tag):
        if tag=="form":self.current=None
        if tag=="div" and self.inside:
            self.div_depth-=1
            if self.div_depth==0:self.inside=False
    def click(self,route,mode):
        form=self.forms[route]
        clicked=next(b for b in form["buttons"] if b["value"]==mode)
        return {**form["fields"],clicked["name"]:clicked["value"]}

class AppearanceHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.db";demo_data.populate(self.path)
        studio.populate_demo(self.path)
        server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,demo=True))
        self.port=server.server_port;self.origin=f"http://127.0.0.1:{self.port}"
        server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,demo=True)
        self.server=server
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join);self.addCleanup(server.shutdown)
    def req(self,url,fields=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        h=dict(headers or {})
        try:
            if fields is None:c.request("GET",url,headers=h)
            else:c.request("POST",url,urlencode(fields),{"Origin":self.origin,"Content-Type":"application/x-www-form-urlencoded",**h})
            r=c.getresponse();return r.status,r.getheaders(),r.read().decode("utf-8")
        finally:c.close()
    def test_chatgpt_image_studio_link_roundtrip(self):
        before=self.path.read_bytes()
        for route,expected in (
            ("/studio?sku=DEMO-001&tab=images&utm_source=chatgpt.com","/studio?sku=DEMO-001&tab=images"),
            ("/studio?utm_source=chatgpt.com&sku=DEMO-001&tab=images&utm_medium=referral","/studio?sku=DEMO-001&tab=images"),
            ("/?view=catalog&q=DEMO-001&utm_source=chatgpt.com","/?view=catalog&q=DEMO-001"),
            ("/help?utm_source=chatgpt.com","/help"),
            ("/reads?dataset=demo&utm_campaign=demo","/reads?dataset=demo"),
            ("/publishing?utm_source=chatgpt.com","/publishing"),
        ):
            with self.subTest(route=route):
                code,_,html=self.req(route)
                self.assertEqual(code,200)
                tree=Toolbar(html)
                self.assertTrue(all(f["fields"]["return_to"]==expected for f in tree.forms.values()))
                if route.startswith("/studio"):self.assertIn("data-drop-zone",html)
        self.assertEqual(self.path.read_bytes(),before)
    def test_tracking_does_not_remove_real_invalid_parameters(self):
        for route in (
            "/studio?sku=DEMO-001&tab=images&bad=1&utm_source=chatgpt.com",
            "/studio?sku=DEMO-001&sku=DEMO-002&tab=images&utm_source=chatgpt.com",
            "/studio?sku=missing&tab=images&utm_source=chatgpt.com",
            "/studio?sku=DEMO-001&tab=bad&utm_source=chatgpt.com",
            "/studio/export?sku=DEMO-001&utm_source=chatgpt.com",
            "/studio/image?id=1&kind=original&utm_source=chatgpt.com",
        ):
            self.assertEqual(self.req(route)[0],400,route)
        self.assertEqual(self.req("/theme?utm_source=chatgpt.com",{"csrf":"csrf","mode":"dark","return_to":"/"})[0],404)
        self.assertEqual(self.req("/theme",{"csrf":"csrf","mode":"dark","return_to":"/studio?tab=images&utm_source=chatgpt.com"})[0],400)
    def test_one_toolbar_active_groups_and_cross_site_link_model(self):
        before=self.path.read_bytes()
        target="/studio?sku=DEMO-001&tab=images"
        cookies={}
        desired={"/layout":"center","/density":"compact","/theme":"dark"}
        def header():return "; ".join(f"{k}={v}" for k,v in cookies.items())
        for route,mode in desired.items():
            status,_,html=self.req(target,headers={"Cookie":header()})
            self.assertEqual(status,200);tree=Toolbar(html)
            self.assertEqual(tree.groups,1)
            self.assertEqual(set(tree.forms),set(desired))
            for form,count in zip((tree.forms[x] for x in desired),(3,2,2)):
                self.assertEqual(form["method"],"post")
                self.assertEqual(len(form["buttons"]),count)
                self.assertEqual(sum(b["aria-pressed"]=="true" for b in form["buttons"]),1)
                for b in form["buttons"]:
                    self.assertEqual(b["title"],b["aria-label"])
            code,headers,_=self.req(route,tree.click(route,mode),{"Cookie":header()})
            self.assertEqual(code,303);self.assertEqual(dict(headers)["Location"],target)
            cookie=dict(headers)["Set-Cookie"]
            self.assertIn("SameSite=Lax",cookie);self.assertIn("HttpOnly",cookie);self.assertIn("Max-Age=31536000",cookie)
            k,v=cookie.split(";",1)[0].split("=",1);cookies[k]=v
        # Model a browser's eligible top-level cross-site GET, not a browser renderer.
        for url in (target+"&utm_source=chatgpt.com","/?view=catalog&utm_source=chatgpt.com","/help","/reads","/publishing"):
            status,headers,html=self.req(url,headers={"Cookie":header(),"Sec-Fetch-Site":"cross-site","Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document","Referer":"https://chatgpt.com/"})
            self.assertEqual(status,200)
            tree=Toolbar(html);self.assertEqual(tree.theme,"dark")
            self.assertEqual(tree.body["data-menu"],"center");self.assertEqual(tree.body["data-density"],"compact")
            for route,mode in desired.items():
                self.assertEqual([b["value"] for b in tree.forms[route]["buttons"] if b["aria-pressed"]=="true"],[mode])
            self.assertEqual(len([v for k,v in headers if k=="Set-Cookie"]),3)
        # A fresh application handler/token reads the same persistent browser preferences.
        self.server.RequestHandlerClass=app.handler_for(self.path,"new-csrf",self.port,demo=True)
        status,_,html=self.req(target,headers={"Cookie":header()})
        self.assertEqual(status,200);self.assertEqual(Toolbar(html).theme,"dark")
        self.assertEqual(Toolbar(html).forms["/theme"]["fields"]["csrf"],"new-csrf")
        self.assertEqual(self.path.read_bytes(),before)
    def test_legacy_cookie_migration_without_overwriting_missing_preferences(self):
        status,headers,html=self.req("/",headers={"Cookie":"commerce_hub_theme=dark; commerce_hub_layout=top; commerce_hub_density=compact; commerce_hub_session=not-a-real-session"})
        self.assertEqual(status,200);self.assertEqual(Toolbar(html).theme,"dark")
        values=[v for k,v in headers if k=="Set-Cookie"]
        self.assertEqual(len(values),3)
        self.assertTrue(all("SameSite=Lax" in v and "HttpOnly" in v for v in values))
        self.assertFalse(any("commerce_hub_session" in v for v in values))
        for headers in ({},{"Cookie":"commerce_hub_theme=bogus; commerce_hub_layout=invalid"}):
            status,returned,html=self.req("/",headers=headers)
            self.assertEqual(status,200);self.assertEqual(Toolbar(html).theme,"light")
            self.assertFalse(any(k=="Set-Cookie" for k,v in returned))
    def test_auth_cookie_still_strict_and_foreign_posts_rejected(self):
        access=local_access.LocalAccess()
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=access)
        status,_,html=self.req("/studio?sku=DEMO-001&tab=images&utm_source=chatgpt.com",headers={"Cookie":"commerce_hub_theme=dark"})
        self.assertEqual(status,401);self.assertIn('data-theme="dark"',html)
        code,headers,_=self.req("/login",{"csrf":"csrf","code":access.code})
        self.assertEqual(code,303);cookie=dict(headers)["Set-Cookie"]
        self.assertIn("SameSite=Strict",cookie);self.assertIn("HttpOnly",cookie)
        session=cookie.split(";",1)[0]
        for route,mode in (("/theme","dark"),("/layout","center"),("/density","compact")):
            self.assertEqual(self.req(route,{"csrf":"csrf","mode":mode,"return_to":"/"},{"Cookie":session,"Origin":"https://chatgpt.com"})[0],403)
            self.assertEqual(self.req(route,{"csrf":"wrong","mode":mode,"return_to":"/"},{"Cookie":session})[0],403)
            self.assertEqual(self.req(route,{"csrf":"csrf","mode":mode,"return_to":"//evil.example"},{"Cookie":session})[0],400)
