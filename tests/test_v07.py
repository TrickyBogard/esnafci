"""End-to-end checks for the offline read workspace."""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from decimal import Decimal
import core
import app
import read_workspace as w
import read_ui
import upgrade
import test_http

def payload(channel="Trendyol"):
    return {"format":"commerce-hub-read-v1","channel":channel,
            "products":[{"external_id":"P1","sku":"EXT","barcode":"0123","title":"A","stock":9,"sale_price":"15.50","currency":"TRY"}],
            "orders":[{"external_id":"O1","order_number":"N1","status":"Created","record_kind":"order","lines":[{"external_product_id":"P1","sku":"EXT","barcode":"0123","quantity":1}]}]}

def blob(d):
    return json.dumps(d,ensure_ascii=False).encode()

class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.path)
        app.handler_for(self.path,"token",0)
        core.save_product(self.path,"LOCAL","Yerel ürün","0123","TRY","5","3")
        core.save_offer(self.path,"LOCAL",1,"EXT","12","0","0","0","0")

    def put(self,d=None):
        return w.import_file(self.path,"read.json",blob(payload() if d is None else d))
    def view(self,dataset="local",channel=1):
        return w.read(self.path,dataset,channel)
    def link(self,sku="LOCAL",ext="P1",dataset="local",channel=1,batch=None):
        if batch is None:
            batch=self.view(dataset,channel)["latest"]["products"]["id"]
        return w.save_link(self.path,dataset,channel,batch,ext,sku)
    def raw(self,t):
        with core.connect(self.path) as db:
            return [tuple(r) for r in db.execute("SELECT * FROM "+t)]
    def test_demo_all_six_and_repeat(self):
        before=core.read_all(self.path)
        self.assertEqual(w.load_demo(self.path),(12,0))
        self.assertEqual(w.load_demo(self.path),(0,12))
        self.assertEqual(len(self.raw("read_batches")),12)
        for i in range(1,7):
            v=self.view("demo",i)
            self.assertTrue(v["products"])
            self.assertTrue(v["orders"])
            self.assertEqual(self.view("local",i)["products"],[])
        self.assertEqual(before,core.read_all(self.path))
    def test_demo_atomic_on_error(self):
        from marketplace.__main__ import offline_adapter
        def fail(slug):
            if slug=="getircarsi": raise ValueError("offline failure")
            return offline_adapter(slug)
        with patch("marketplace.__main__.offline_adapter",side_effect=fail):
            with self.assertRaises(ValueError): w.load_demo(self.path)
        self.assertEqual(self.raw("read_batches"),[])
    def test_custom_channel(self):
        core.add_channel(self.path,"Yeni mağaza")
        cid=core.read_all(self.path)[1][-1]["id"]
        self.assertEqual(self.put(payload("Yeni mağaza")),(cid,2,0))
        self.assertEqual(self.view(channel=cid)["products"][0]["stock"],9)
        self.assertEqual(self.view()["products"],[])
    def test_unknown_channel(self):
        with self.assertRaises(ValueError): self.put(payload("Kayıtsız"))
        self.assertEqual(self.raw("read_batches"),[])
    def test_atomic_invalid_orders(self):
        self.put()
        before=self.raw("read_batches")
        d=payload(); d["products"][0]["stock"]=5; d["orders"][0]["lines"][0]["quantity"]=0
        with self.assertRaises(ValueError): self.put(d)
        self.assertEqual(before,self.raw("read_batches"))
    def test_repeated_same_snapshot(self):
        self.assertEqual(self.put(),(1,2,0))
        self.assertEqual(self.put(),(1,0,2))
        d=payload();d["products"][0]["stock"]=8
        self.assertEqual(self.put(d),(1,1,1))
        self.assertEqual(self.put(),(1,1,1))
        self.assertEqual(len(self.raw("read_batches")),4)
        self.assertEqual(self.view()["products"][0]["stock"],9)
    def test_no_pii_unknown_fields(self):
        for where in ("top","product","order","line"):
            d=payload()
            row={"top":d,"product":d["products"][0],"order":d["orders"][0],"line":d["orders"][0]["lines"][0]}[where]
            row["address"]="SECRET-MARKER"
            with self.assertRaises(ValueError) as ex:self.put(d)
            self.assertNotIn("SECRET-MARKER",str(ex.exception))
        self.assertEqual(self.raw("read_batches"),[])
    def test_duplicate_external_id_rejected(self):
        d=payload(); d["products"]*=2
        with self.assertRaises(ValueError):self.put(d)
    def test_wrong_format_or_json(self):
        for data in (b'{"channel":"Trendyol","channel":"Amazon"}',b'{"format":"wrong"}',b'[]',b'not-json'):
            with self.assertRaises(ValueError):w.import_file(self.path,"data.json",data)
        with self.assertRaises(ValueError):w.import_file(self.path,"data.csv",blob(payload()))
    def test_untrusted_cli_scope_and_mode(self):
        sample=self.cli_page()
        for patchdata in ({"environment":"stage"},{"mode":"synthetic-offline"},{"scope":"unknown"},{"has_next_page_token":"no"},{"page":True}):
            with self.assertRaises(ValueError):self.put({**sample,**patchdata})
        self.assertEqual(self.raw("read_batches"),[])
    def cli_page(self):
        return dict(mode="live-read",channel="Trendyol",scope="approved_variants",environment="production",page=0,size=100,
                    total_pages=2,total_elements=101,has_next_page_token=False,items=payload()["products"])
    def test_cli_declared_page_not_verified_complete(self):
        d=self.cli_page()
        self.assertEqual(self.put(d),(1,1,0))
        state=self.view()
        self.assertIn("tamlık doğrulanmadı",state["latest"]["products"]["source"])
        self.assertNotIn("orders",state["latest"])
        d["page"]=1; d["items"]=[]
        self.put(d)
        self.assertEqual(self.view()["products"],[])
        self.assertEqual(len(self.raw("read_batches")),2)
    def test_suggestions_no_automatic_links(self):
        self.put()
        p=self.view()["products"][0]
        self.assertEqual(p["suggestions"],["LOCAL"])
        self.assertIsNone(p["linked_sku"])
        self.assertIsNone(p["price_diff"])
        self.assertIsNone(self.view()["orders"][0]["lines"][0]["linked_sku"])
    def test_explicit_link_and_no_stock_mutation(self):
        before=core.read_all(self.path)
        self.put();self.link()
        p=self.view()["products"][0]
        self.assertEqual(p["local_stock"],3)
        self.assertEqual(p["price_diff"],Decimal("3.50"))
        self.assertEqual(self.view()["orders"][0]["lines"][0]["linked_sku"],"LOCAL")
        self.assertEqual(before,core.read_all(self.path))
    def test_price_missing_currency_or_mismatch(self):
        d=payload();d["products"][0]["currency"]=None
        self.put(d);self.link()
        p=self.view()["products"][0]
        self.assertEqual(p["sale_price"],"15.50");self.assertIsNone(p["price_diff"])
        d["products"][0]["currency"]="USD";self.put(d)
        self.assertIsNone(self.view()["products"][0]["price_diff"])
    def test_unknown_price_stock_stays_unknown(self):
        d=payload();d["products"][0].update(stock=None,sale_price=None,currency=None)
        self.put(d);self.link()
        p=self.view()["products"][0]
        self.assertIsNone(p["stock"]); self.assertIsNone(p["sale_price"]);self.assertIsNone(p["price_diff"])
    def test_conflicting_suggestions_not_automatically_resolved(self):
        core.save_product(self.path,"OTHER","A","0123","TRY","1","1")
        self.put()
        self.assertEqual(self.view()["products"][0]["suggestions"],["LOCAL","OTHER"])
        self.assertIsNone(self.view()["products"][0]["linked_sku"])
    def test_mapping_identity_change_stales_and_reconfirm(self):
        self.put();self.link()
        d=payload();d["products"][0]["sku"]="NEW"
        self.put(d)
        p=self.view()["products"][0]
        self.assertEqual(p["old_sku"],"LOCAL")
        self.assertIsNone(p["linked_sku"])
        self.link()
        self.assertEqual(self.view()["products"][0]["linked_sku"],"LOCAL")
    def test_stale_batch_cannot_change_link(self):
        self.put()
        previous=self.view()["latest"]["products"]["id"]
        d=payload();d["products"][0]["stock"]=17;self.put(d)
        with self.assertRaises(ValueError):self.link(batch=previous)
        self.assertEqual(self.raw("read_links"),[])
    def test_duplicate_local_target_rejected(self):
        d=payload();d["products"].append({**d["products"][0],"external_id":"P2"})
        self.put(d);self.link()
        with self.assertRaises(ValueError):self.link(ext="P2")
        self.assertEqual(len(self.raw("read_links")),1)
    def test_remove_mapping_and_orphan(self):
        self.put();self.link()
        d=payload();d["products"]=[];self.put(d)
        self.assertEqual(len(self.view()["orphan_links"]),1)
        self.link(sku="")
        self.assertEqual(self.view()["orphan_links"],[])
    def test_nonexistent_local_sku(self):
        self.put()
        with self.assertRaises(ValueError):self.link("MISSING")
    def test_channel_isolation(self):
        self.put();self.put(payload("Hepsiburada"));self.link()
        self.assertIsNone(self.view(channel=2)["products"][0]["linked_sku"])
        self.link(channel=2)
        self.assertEqual(len(self.raw("read_links")),2)
    def test_dataset_isolation(self):
        w.load_demo(self.path)
        p=self.view("demo")["products"][0]
        self.link(dataset="demo",ext=p["external_id"])
        d=payload();d["products"][0]["external_id"]=p["external_id"]
        self.put(d)
        self.assertIsNone(self.view()["products"][0]["linked_sku"])
    def test_order_conflicting_identifiers_do_not_resolve(self):
        d=payload(); d["orders"][0]["lines"][0]["sku"]="WRONG"
        self.put(d);self.link()
        self.assertIsNone(self.view()["orders"][0]["lines"][0]["linked_sku"])
    def test_ambiguous_order_barcode(self):
        d=payload();d["products"].append({**d["products"][0],"external_id":"P2"})
        d["orders"][0]["lines"][0]={"barcode":"0123","quantity":1}
        self.put(d);self.link()
        self.assertIsNone(self.view()["orders"][0]["lines"][0]["linked_sku"])
    def test_amazon_order_uses_seller_sku_and_asin_not_listing_id(self):
        w.load_demo(self.path)
        v=self.view("demo",3)
        p=v["products"][0]
        self.link(dataset="demo",channel=3,ext=p["external_id"])
        state=self.view("demo",3)
        matching=[l for o in state["orders"] for l in o["lines"] if l["sku"]==p["sku"] and l["external_product_id"]==p["catalog_id"]]
        self.assertTrue(matching)
        self.assertTrue(all(l["linked_sku"]=="LOCAL" for l in matching))
    def test_read_only_view(self):
        self.put();self.link()
        before=self.path.read_bytes()
        read_ui.render(self.path,"token","local",1)
        self.assertEqual(before,self.path.read_bytes())
    def test_migration_preserves_prior_data(self):
        old=Path(self.tmp.name)/"old.db"
        core.init(old);core.save_product(old,"X","X","","TRY","1","2")
        original=old.read_bytes();new=Path(self.tmp.name)/"new.db"
        upgrade.upgrade(old,new);app.handler_for(new,"token",0)
        w.load_demo(new)
        self.assertEqual(old.read_bytes(),original)
        self.assertEqual(core.read_all(new)[0][0]["sku"],"X")
        self.assertEqual(len(w.read(new,"demo",1)["products"]),2)

class HTTPWorkspace(unittest.TestCase):
    setUp=test_http.HTTPTests.setUp
    tearDown=test_http.HTTPTests.tearDown
    request=test_http.HTTPTests.request
    def upload(self, data,token=None):
        token=self.token if token is None else token
        body=(f'--READtest\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n{token}\r\n'
              '--READtest\r\nContent-Disposition: form-data; name="file"; filename="data.json"\r\nContent-Type: application/json\r\n\r\n').encode()+blob(data)+b'\r\n--READtest--\r\n'
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            c.request("POST","/read_import",body,{"Content-Type":"multipart/form-data; boundary=READtest"})
            r=c.getresponse()
            return r.status,r.getheader("Location"),r.read().decode()
        finally:c.close()
    def test_panel_demo_and_no_network(self):
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("No network")):
            self.assertEqual(self.request("GET","/reads")[0],200)
            self.assertEqual(self.request("POST","/read_demo",{"csrf":self.token})[0],303)
            code,html=self.request("GET","/reads?dataset=demo")
            self.assertEqual(code,200)
            self.assertIn("SYNTHETIC-001",html)
            self.assertNotIn("SYNTHETIC-001",self.request("GET","/reads?dataset=local")[1])
    def test_import_custom_and_match(self):
        core.add_channel(self.db,"Yeni kanal")
        cid=core.read_all(self.db)[1][-1]["id"]
        d=payload("Yeni kanal")
        status,loc,_=self.upload(d)
        self.assertEqual(status,303);self.assertIn(f"channel={cid}",loc)
        view=w.read(self.db,"local",cid)
        core.save_product(self.db,"LOCAL","Ürün","0123","TRY","1","2")
        fields=dict(csrf=self.token,dataset="local",channel_id=cid,batch_id=view["latest"]["products"]["id"],external_id="P1",local_sku="LOCAL")
        self.assertEqual(self.request("POST","/read_map",fields)[0],303)
        self.assertIn("Onaylı: LOCAL",self.request("GET",f"/reads?dataset=local&channel={cid}")[1])
    def test_csrf_origin_host(self):
        self.assertEqual(self.request("POST","/read_demo",{"csrf":"bad"})[0],403)
        self.assertEqual(self.upload(payload(),"bad")[0],403)
        self.assertEqual(self.request("POST","/read_demo",{"csrf":self.token},{"Origin":"https://bad.invalid"})[0],403)
        self.assertEqual(self.request("GET","/reads",headers={"Host":"bad.invalid"})[0],403)
    def test_html_escaping_and_invalid_queries(self):
        d=payload();d["products"][0]["title"]="<script>MARKER</script>"
        self.assertEqual(self.upload(d)[0],303)
        h=self.request("GET","/reads?dataset=local")[1]
        self.assertIn("&lt;script&gt;MARKER&lt;/script&gt;",h)
        self.assertNotIn("<script>MARKER</script>",h)
        self.assertEqual(self.request("GET","/reads?dataset=bad")[0],400)
        self.assertEqual(self.request("GET","/reads?channel=999")[0],400)
    def test_pagination(self):
        d=payload(); d["products"]=[{**d["products"][0],"external_id":"P%03d"%i} for i in range(45)]
        self.assertEqual(self.upload(d)[0],303)
        h=self.request("GET","/reads?dataset=local&p=1")[1]
        self.assertIn("P044",h)
        self.assertIn("Sayfa 2/2",h)
        self.assertNotIn("P000",h)
    def test_generic_template(self):
        code,body=self.request("GET","/samples/channel-read-template.json")
        self.assertEqual(code,200)
        self.assertEqual(json.loads(body)["format"],"commerce-hub-read-v1")

if __name__=="__main__":unittest.main()
