"""v0.16 regression: bounded grids, atomic edits, preferences, local script and UI flows."""
import http.client
from http.server import HTTPServer
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app
import catalog_workspace as grid
import core
import demo_data
import local_access
import product_studio as studio

def payload(*rows):
    return json.dumps(rows,ensure_ascii=False)

def edit_row(p,cost=None,stock=None):
    return {"sku":p["sku"],"currency":p["currency"],"old_cost":core.format_amount(p["cost"]),"old_stock":str(p["stock"]),
            "cost":core.format_amount(p["cost"]) if cost is None else cost,"stock":str(p["stock"]) if stock is None else stock}

class WorkbenchCore(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"catalog.db"
        demo_data.populate(self.path)
        studio.init(self.path)
    def map(self):
        return {p["sku"]:p for p in core.read_all(self.path)[0]}
    def test_two_edits_change_only_expected_columns(self):
        before=self.map(); offers=core.read_all(self.path)[2]
        a,b=sorted(before)[:2]
        self.assertEqual(grid.apply_edits(self.path,payload(edit_row(before[a],cost="29,95"),edit_row(before[b],stock="77"))),2)
        expected={k:dict(v) for k,v in before.items()}
        expected[a]["cost"]=2995;expected[b]["stock"]=77
        self.assertEqual(self.map(),expected)
        # Offer figures unchanged; indicative contribution reads current product cost as designed.
        keys=("sku","channel_id","price","discount","commission","shipping","other")
        self.assertEqual([tuple(o[k] for k in keys) for o in core.read_all(self.path)[2]],
                         [tuple(o[k] for k in keys) for o in offers])
    def test_stale_row_rolls_back_every_edit(self):
        before=self.map();a,b=sorted(before)[:2]
        rows=payload(edit_row(before[a],stock="87"),edit_row(before[b],stock="99"))
        with core.connect(self.path) as db:db.execute("UPDATE products SET stock=50 WHERE sku=?",(b,))
        changed=self.map()
        with self.assertRaises(ValueError):grid.apply_edits(self.path,rows)
        self.assertEqual(self.map(),changed)
    def test_invalid_payloads_are_atomic(self):
        before=self.map();a,b=sorted(before)[:2];valid=edit_row(before[a],stock="77")
        bad=[[],[valid,valid],[{**valid,"stock":"-1"}],[{**valid,"cost":"1e3"}],[{**valid,"currency":"USD"}],
             [{**valid,"sku":"missing"}],[{**valid,"old_cost":"99999"}],[{**valid,"stock":88}],[{**valid,"extra":"yes"}],
             [edit_row(before[b])],[valid]*51,{"rows":[valid]},[valid,{**edit_row(before[b],stock="10"),"cost":"1.234"}],
             [{**valid,"cost":"10000000000"}]]
        for rows in bad:
            with self.subTest(rows=str(rows)[:100]),self.assertRaises(ValueError):grid.apply_edits(self.path,json.dumps(rows))
            self.assertEqual(self.map(),before)
        for raw in ("[]x",'[{"sku":"A","sku":"B"}]',"["*60000):
            with self.assertRaises(ValueError):grid.apply_edits(self.path,raw)
    def test_price_selection_validates_exact_skus(self):
        keys=sorted(self.map())[:3]
        self.assertEqual(grid.selected_skus(self.path,json.dumps(keys)),keys)
        for rows in ([],[keys[0],keys[0]],["not-found"],[123],[keys[0]+"\nX"],[" "+keys[0]],["A"]*51):
            with self.subTest(rows=str(rows)[:100]),self.assertRaises(ValueError):grid.selected_skus(self.path,json.dumps(rows))
    def test_cost_edit_makes_previous_price_plan_stale(self):
        before=self.map();sku=next(o["sku"] for o in core.read_all(self.path)[2])
        pid=studio.preview_offers(self.path,"selected",sku,"0",price="997")
        grid.apply_edits(self.path,payload(edit_row(before[sku],cost="1")))
        self.assertEqual(studio.finish_plan(self.path,str(pid),"apply"),"STALE")

class Markup(HTMLParser):
    def __init__(self,html):
        super().__init__();self.forms=[];self.script=[];self.skus=[];self.body={};self.data=[]
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form":self.forms.append(a.get("action"))
        if tag=="script":self.script.append(a)
        if tag=="tr" and "data-sku" in a:self.skus.append(a["data-sku"])
        if tag=="body":self.body=a
        self.data.append((tag,a))

class WorkbenchHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.db"
        demo_data.populate(self.path)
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
            else:
                h={"Origin":self.origin,"Content-Type":"application/x-www-form-urlencoded",**h}
                c.request("POST",url,urlencode(fields),h)
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read().decode("utf-8")
        finally:c.close()
    def test_density_persistent_independent_and_safe(self):
        target="/?view=catalog&q=DEMO&sort=stock&cat_page=1"
        before=self.path.read_bytes()
        code,h,_=self.req("/density",{"csrf":"csrf","mode":"compact","return_to":target})
        self.assertEqual(code,303);self.assertEqual(h["Location"],target)
        self.assertIn("HttpOnly",h["Set-Cookie"]);self.assertIn("SameSite=Lax",h["Set-Cookie"])
        cookie=h["Set-Cookie"].split(";",1)[0]+"; commerce_hub_theme=dark; commerce_hub_layout=center"
        for url in (target,"/","/reads","/publishing","/studio","/help"):
            code,_,html=self.req(url,headers={"Cookie":cookie})
            self.assertEqual(code,200);self.assertIn('data-theme="dark"',html)
            self.assertEqual(Markup(html).body["data-density"],"compact")
            self.assertEqual(Markup(html).body["data-menu"],"center")
        for bad in ("https://evil.example","//evil.example","/product"):
            self.assertEqual(self.req("/density",{"csrf":"csrf","mode":"compact","return_to":bad})[0],400)
        self.assertEqual(self.req("/density",{"csrf":"wrong","mode":"compact","return_to":target})[0],403)
        self.assertEqual(self.req("/density",{"csrf":"csrf","mode":"compact","return_to":target},{"Origin":"null"})[0],403)
        self.assertEqual(self.req("/density",{"csrf":"csrf","mode":"invalid","return_to":target})[0],400)
        self.assertEqual(self.path.read_bytes(),before)
    def test_static_script_only_and_security_headers(self):
        code,h,html=self.req("/")
        self.assertEqual(code,200);self.assertEqual(Markup(html).script,[{"src":"/assets/workspace.js","defer":None}])
        for directive in ("default-src 'none'","script-src 'self'","connect-src 'none'","form-action 'self'","frame-ancestors 'none'"):
            self.assertIn(directive,h["Content-Security-Policy"])
        code,h,js=self.req("/assets/workspace.js")
        self.assertEqual(code,200);self.assertEqual(h["Content-Type"],"text/javascript; charset=utf-8")
        self.assertEqual(h["X-Content-Type-Options"],"nosniff");self.assertIn("previewGeometry",js)
        for path in ("/assets/workspace.js?x=1","/assets/../app.py","/assets/unknown.js"):
            self.assertEqual(self.req(path)[0],404)
        self.assertEqual(self.req("/assets/workspace.js",headers={"Host":"evil.example"})[0],403)
        self.assertIn("data-command-dialog",html);self.assertIn("data-command-query",html)
    def test_pagination_sort_editor_and_html_escape(self):
        with core.connect(self.path) as db:
            db.executemany("INSERT INTO products VALUES(?,?,?,?,?,?)",[(f"P-{i:03}",f"Product {i:03}","", "TRY",100,i) for i in range(103)])
            db.execute("INSERT INTO products VALUES(?,?,?,?,?,?)",('<script>alert(1)</script>',"<unsafe>","", "TRY",100,1))
        p1=self.req("/?view=catalog&q=Product&sort=stock&cat_page=1")[2]
        p2=self.req("/?view=catalog&q=Product&sort=stock&cat_page=2")[2]
        p3=self.req("/?view=catalog&q=Product&sort=stock&cat_page=3")[2]
        self.assertEqual(Markup(p1).skus,[f"P-{i:03}" for i in range(50)])
        self.assertEqual(Markup(p2).skus,[f"P-{i:03}" for i in range(50,100)])
        self.assertEqual(Markup(p3).skus,[f"P-{i:03}" for i in range(100,103)])
        self.assertEqual(self.req("/?view=catalog&q=Product&sort=stock&cat_page=4")[0],400)
        self.assertEqual(self.req("/?view=catalog&sort=evil")[0],400)
        html=self.req("/?view=catalog&q=unsafe")[2]
        self.assertEqual(Markup(html).script,[{"src":"/assets/workspace.js","defer":None}])
        self.assertNotIn("<script>alert(1)</script>",html)
        html=self.req("/?view=catalog&edit=P-001")[2]
        self.assertIn('role="region" aria-label="Ürün ayrıntıları"',html)
        self.assertIn("/catalog/apply",Markup(html).forms)
        self.assertIn("/catalog/prices",Markup(html).forms)
    def test_application_and_selection_post_contract(self):
        before={p["sku"]:p for p in core.read_all(self.path)[0]};sku=sorted(before)[0]
        target="/?view=catalog&q=DEMO&sort=stock&cat_page=1"
        data={"csrf":"csrf","changes":payload(edit_row(before[sku],stock="17")),"return_to":target}
        self.assertEqual(self.req("/catalog/apply",data,{"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.req("/catalog/apply",{**data,"csrf":"wrong"})[0],403)
        self.assertEqual(self.req("/catalog/apply",{**data,"return_to":"https://evil.example"})[0],400)
        code,h,_=self.req("/catalog/apply",data);self.assertEqual(code,303)
        self.assertEqual(self.req(h["Location"])[0],200)
        self.assertEqual(next(p["stock"] for p in core.read_all(self.path)[0] if p["sku"]==sku),17)
        self.assertEqual(self.req("/catalog/apply",data)[0],400) # stale replay
        selected=sorted(before)[:2];pre=core.read_all(self.path)
        code,_,html=self.req("/catalog/prices",{"csrf":"csrf","selection":json.dumps(selected)})
        self.assertEqual(code,200);self.assertIn("2 ürün katalogdan seçildi",html)
        self.assertIn("\n".join(selected),html)
        self.assertEqual(core.read_all(self.path),pre)
        self.assertEqual(self.req("/catalog/prices",{"csrf":"csrf","selection":json.dumps(["bad"])})[0],400)
    def test_normal_mode_blocks_new_routes_before_login(self):
        access=local_access.LocalAccess()
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=access)
        self.assertEqual(self.req("/assets/workspace.js")[0],401)
        for route in ("/density","/catalog/apply","/catalog/prices"):
            self.assertEqual(self.req(route,{"csrf":"csrf"})[0],403)
    @unittest.skipUnless(studio.image_available(),"Pillow gerekli")
    def test_studio_wizard_drop_zone_and_preview(self):
        from PIL import Image
        import io
        bio=io.BytesIO();Image.new("RGB",(200,120),"red").save(bio,format="PNG")
        studio.upload_images(self.path,"DEMO-001",[bio.getvalue()])
        code,_,html=self.req("/studio?sku=DEMO-001&tab=images")
        self.assertEqual(code,200)
        for token in ("data-drop-zone","data-preview-form","data-preview-canvas","data-source-image","data-preview-source","aria-current=\"step\""):
            self.assertIn(token,html)
        self.assertIn("Yaklaşık tarayıcı önizlemesi",html)
        self.assertIn("/studio/prepare",Markup(html).forms)
        self.assertIn("/studio/upload",Markup(html).forms)
