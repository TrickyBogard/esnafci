"""Accessible navigation controls: actual form markup and local request integration."""
import http.client
from html.parser import HTMLParser
from http.server import HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app
import dashboard_ui as ui
import demo_data


class LayoutHTML(HTMLParser):
    def __init__(self,html):
        super().__init__()
        self.inside=False
        self.forms=0
        self.buttons=[]
        self.inputs={}
        self.selects=0
        self.icons=0
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form" and a.get("action")=="/layout":
            self.inside=True
            self.forms+=1
            self.method=a.get("method")
        elif self.inside:
            if tag=="input": self.inputs[a["name"]]=a["value"]
            if tag=="button": self.buttons.append(a)
            if tag=="select": self.selects+=1
            if tag=="svg": self.icons+=1
    def handle_endtag(self,tag):
        if tag=="form":self.inside=False


class LayoutMarkup(unittest.TestCase):
    def test_all_layouts_in_both_themes(self):
        for theme in ("light","dark"):
            for mode in ("side","center","top"):
                with self.subTest(theme=theme,mode=mode):
                    html=ui.shell("Ürünler","catalog","",theme=theme,token="csrf",return_to="/?view=catalog",menu_layout=mode)
                    p=LayoutHTML(html)
                    self.assertEqual(p.forms,1)
                    self.assertEqual(p.method,"post")
                    self.assertEqual(p.selects,0)
                    self.assertEqual(len(p.buttons),3)
                    self.assertEqual(p.icons,3)
                    self.assertEqual(p.inputs,{"csrf":"csrf","return_to":"/?view=catalog"})
                    self.assertEqual({b["value"] for b in p.buttons},{"side","center","top"})
                    self.assertEqual([b["value"] for b in p.buttons if b["aria-pressed"]=="true"],[mode])
                    for b in p.buttons:
                        self.assertEqual(b["name"],"mode")
                        self.assertEqual(b["type"],"submit")
                        self.assertTrue(b["aria-label"])
                        self.assertEqual(b["title"],b["aria-label"])
                    self.assertEqual(html.count('aria-current="page"'),1)
                    self.assertNotIn("Uygula</button></form>",html)
    def test_layout_picker_escapes_values(self):
        p=LayoutHTML(ui.layout_picker('"><svg onload="x', '/?x="<test>&y=1',"side"))
        self.assertEqual(p.inputs["csrf"],'"><svg onload="x')
        self.assertEqual(p.inputs["return_to"],'/?x="<test>&y=1')
        self.assertEqual(p.icons,3)
    def test_layout_requires_token_and_invalid_value_falls_back(self):
        self.assertEqual(ui.layout_picker("","/","side"),"")
        html=ui.shell("Başlık","overview","",token="t",menu_layout="invalid")
        self.assertIn('data-menu="side"',html)
        self.assertEqual([b["value"] for b in LayoutHTML(html).buttons if b["aria-pressed"]=="true"],["side"])


class LayoutHTTP(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/"db"
        demo_data.populate(path)
        server=HTTPServer(("127.0.0.1",0),app.handler_for(path,"csrf",0,demo=True))
        self.port=server.server_port
        server.RequestHandlerClass=app.handler_for(path,"csrf",self.port,demo=True)
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(t.join)
        self.addCleanup(server.shutdown)
    def request(self,path,fields=None,cookie=""):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        headers={"Cookie":cookie}
        try:
            if fields is None:c.request("GET",path,headers=headers)
            else:
                headers.update({"Content-Type":"application/x-www-form-urlencoded","Origin":f"http://127.0.0.1:{self.port}"})
                c.request("POST",path,urlencode(fields),headers)
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode()
        finally:c.close()
    def test_click_each_rendered_button_keeps_page_and_theme(self):
        target="/studio?tab=bulk"
        cookie="commerce_hub_theme=dark"
        for mode in ("center","top","side"):
            status,_,html=self.request(target,cookie=cookie)
            self.assertEqual(status,200)
            p=LayoutHTML(html)
            b=next(b for b in p.buttons if b["value"]==mode)
            status,h,_=self.request("/layout",{**p.inputs,b["name"]:b["value"]},cookie)
            self.assertEqual(status,303)
            self.assertEqual(h["Location"],target)
            self.assertIn("HttpOnly",h["Set-Cookie"])
            self.assertIn("SameSite=Lax",h["Set-Cookie"])
            cookie="commerce_hub_theme=dark; "+h["Set-Cookie"].split(";",1)[0]
            status,_,html=self.request(h["Location"],cookie=cookie)
            self.assertEqual(status,200)
            self.assertIn('data-theme="dark"',html)
            self.assertIn(f'data-menu="{mode}"',html)
            self.assertEqual([b["value"] for b in LayoutHTML(html).buttons if b["aria-pressed"]=="true"],[mode])
