"""Product studio and layout alternatives: local functional regression tests."""
from pathlib import Path
import io
import json
import zipfile
import tempfile
import unittest
import threading
import http.client
from http.server import HTTPServer
from urllib.parse import urlencode, urlsplit, parse_qs
from unittest.mock import patch
import app,core,product_studio as studio,studio_ui,publishing,local_access,demo_data

HAS_IMAGE=studio.image_available()
if HAS_IMAGE:
    from PIL import Image

def make_image(fmt="PNG",size=(90,60),mode="RGB"):
    b=io.BytesIO()
    Image.new(mode,size,(255,30,10,128) if mode=="RGBA" else (255,30,10)).save(b,fmt)
    return b.getvalue()

class Studio(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.path);studio.init(self.path);publishing.init(self.path)
        for sku in ("A","B"):
            studio.save_product(self.path,sku,sku,"","TRY","30","5","M","G","Ürün açıklaması","Renk: Mavi",new="1")
            core.save_offer(self.path,sku,"1",sku,"100","0","0","5","0")
    def offer(self,sku,channel=1):
        return next((r for r in core.read_all(self.path)[2] if r["sku"]==sku and r["channel_id"]==channel),None)
    def test_profile_atomic_and_snapshot(self):
        _,_,p,profile,_=studio.read(self.path,"A")
        self.assertEqual(profile["attributes"],{"Renk":"Mavi"})
        self.assertEqual(p["cost"],3000)
        before=self.path.read_bytes()
        for data in (dict(new="1"),dict(new="0",attributes="Hatalı satır"),dict(new="0",currency="EUR")):
            args=dict(sku="A",name="Değişti",barcode="",currency="TRY",cost="50",stock="0",new="0")
            args.update(data)
            with self.assertRaises(ValueError):studio.save_product(self.path,**args)
        self.assertEqual(self.path.read_bytes(),before)
        rid=publishing.create_catalog(self.path)
        config=publishing.read(self.path,rid)["config"]
        self.assertEqual(config["profiles"]["A"]["attributes"],{"Renk":"Mavi"})
        self.assertEqual(config["profiles"]["A"]["images"],[])
    def test_csv_add_all_or_nothing(self):
        h="sku;name;barcode;currency;cost;stock\n"
        with self.assertRaises(ValueError):studio.csv_add(self.path,h+"C;C;;TRY;20;5\nA;A;;TRY;10;2")
        self.assertEqual(len(core.read_all(self.path)[0]),2)
        self.assertEqual(studio.csv_add(self.path,h+"C;C;;TRY;20;5\nD;D;;TRY;10;2"),2)
    def test_percentage_and_confirmation(self):
        pid=studio.preview_offers(self.path,"all","","1",discount_mode="percent",discount_value="10",commission_mode="percent",commission_value="15")
        state,rows=studio.read_plan(self.path,pid)
        self.assertEqual(state,"READY");self.assertEqual(len(rows),2)
        self.assertEqual(self.offer("A")["discount"],0)
        self.assertEqual(rows[0]["after"]["discount"],1000)
        self.assertEqual(rows[0]["after"]["commission"],1350)
        self.assertEqual(rows[0]["contribution"],4150)
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"APPLIED")
        self.assertEqual(self.offer("A")["commission"],1350)
        self.assertEqual(self.offer("B")["discount"],1000)
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"APPLIED")
    def test_single_and_new_offers(self):
        pid=studio.preview_offers(self.path,"selected","A","2",price="90",discount_mode="amount",discount_value="5",commission_mode="amount",commission_value="12",include_missing="1",channel_sku="HB-A")
        self.assertIsNone(self.offer("A",2))
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"APPLIED")
        self.assertEqual(self.offer("A",2)["channel_sku"],"HB-A")
        self.assertEqual(self.offer("A",2)["commission"],1200)
        self.assertIsNone(self.offer("B",2));self.assertEqual(self.offer("A")["price"],10000)
    def test_stale_plan_and_no_partial_apply(self):
        pid=studio.preview_offers(self.path,"all","","1",price="110")
        core.save_offer(self.path,"B","1","B","120","0","0","5","0")
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"STALE")
        self.assertEqual(self.offer("A")["price"],10000)
        self.assertEqual(self.offer("B")["price"],12000)
    def test_changed_product_cost_invalidates(self):
        pid=studio.preview_offers(self.path,"selected","A","1",price="110")
        core.save_product(self.path,"A","A","","TRY","31","5")
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"STALE")
    def test_loss_and_cancel(self):
        pid=studio.preview_offers(self.path,"selected","A","1",price="10")
        with self.assertRaises(ValueError):studio.finish_plan(self.path,pid,"apply")
        self.assertEqual(self.offer("A")["price"],10000)
        self.assertEqual(studio.finish_plan(self.path,pid,"apply",allow_loss="1"),"APPLIED")
        self.assertLess(self.offer("A")["contribution"],0)
        pid=studio.preview_offers(self.path,"selected","B","1",price="110")
        self.assertEqual(studio.finish_plan(self.path,pid,"cancel"),"CANCELLED")
        self.assertEqual(studio.finish_plan(self.path,pid,"apply"),"CANCELLED")
        self.assertEqual(self.offer("B")["price"],10000)
    def test_invalid_inputs_and_mixed_currencies(self):
        studio.save_product(self.path,"C","C","","EUR","1","1",new="1")
        core.save_offer(self.path,"C","1","C","100","0","0","0","0")
        for kwargs in (dict(price="30"),dict(discount_mode="percent",discount_value="100.01"),dict(discount_mode="amount",discount_value="150"),dict(discount_value="15"),dict(include_missing="1"),dict(channel_sku="SAME")):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                studio.preview_offers(self.path,"all","","1",**kwargs)
        with self.assertRaises(ValueError):studio.preview_offers(self.path,"selected","MISSING","1",price="1")
        pid=studio.preview_offers(self.path,"all","","1",commission_mode="percent",commission_value="12.5")
        self.assertEqual(len(studio.read_plan(self.path,pid)[1]),3)
    def test_export_manifest_no_remote_claim(self):
        z=zipfile.ZipFile(io.BytesIO(studio.export_package(self.path,"A")))
        meta=json.loads(z.read("catalog.json"))
        self.assertFalse(meta["marketplace_payload"])
        self.assertEqual(meta["products"][0]["product"]["sku"],"A")
        self.assertEqual(meta["money_unit"],"hundredths")
    @unittest.skipUnless(HAS_IMAGE,"Görsel testleri için Pillow kurun.")
    def test_image_transform_original_retained_export(self):
        studio.upload_images(self.path,"A",[make_image("PNG",mode="RGBA"),make_image("JPEG")])
        _,_,_,_,images=studio.read(self.path,"A")
        ids=[r["id"] for r in images]
        original=studio.image_data(self.path,ids[0],"original")
        self.assertEqual(studio.prepare_images(self.path,"A",width="120",ratio="4:5",rotation="90",fit="pad"),2)
        self.assertEqual(studio.image_data(self.path,ids[0],"original"),original)
        data,mime=studio.image_data(self.path,ids[0],"prepared")
        self.assertEqual(mime,"image/jpeg")
        with Image.open(io.BytesIO(data)) as im:self.assertEqual(im.size,(120,150))
        studio.prepare_images(self.path,"A",image_id=str(ids[0]),width="100",height="64",ratio="custom",fmt="PNG",crop_x="10",crop_y="10",crop_w="80",crop_h="80")
        data,mime=studio.image_data(self.path,ids[0],"prepared")
        self.assertEqual(mime,"image/png")
        with Image.open(io.BytesIO(data)) as im:self.assertEqual(im.size,(100,64))
        archive=zipfile.ZipFile(io.BytesIO(studio.export_package(self.path,"A")))
        manifest=json.loads(archive.read("catalog.json"))
        self.assertEqual(len(manifest["products"][0]["images"]),2)
        self.assertTrue(all(x["prepared"] for x in manifest["products"][0]["images"]))
        for row in manifest["products"][0]["images"]:self.assertIn(row["file"],archive.namelist())
    @unittest.skipUnless(HAS_IMAGE,"Görsel testleri için Pillow kurun.")
    def test_catalog_image_batch(self):
        for sku in ("A","B"):studio.upload_images(self.path,sku,[make_image()])
        self.assertEqual(studio.prepare_images(self.path,"A",scope="catalog",width="64",ratio="1:1"),2)
        for sku in ("A","B"):
            self.assertEqual(studio.read(self.path,sku)[-1][0]["prepared_width"],64)
    @unittest.skipUnless(HAS_IMAGE,"Görsel testleri için Pillow kurun.")
    def test_malformed_image_batch_atomic_and_image_access_scope(self):
        with self.assertRaises(ValueError):studio.upload_images(self.path,"A",[make_image(),b"<svg/>"])
        self.assertFalse(studio.read(self.path,"A")[-1])
        studio.upload_images(self.path,"A",[make_image()])
        iid=studio.read(self.path,"A")[-1][0]["id"]
        for kwargs in (dict(width="99999"),dict(crop_w="101"),dict(fmt="SVG"),dict(image_id=str(iid+1))):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):studio.prepare_images(self.path,"A",**kwargs)
        with self.assertRaises(ValueError):studio.prepare_images(self.path,"B",image_id=str(iid))
        with self.assertRaises(ValueError):studio.remove_image(self.path,"A",iid,"0")
        with self.assertRaises(ValueError):studio.remove_image(self.path,"B",iid,"1")
        studio.remove_image(self.path,"A",iid,"1")
        self.assertFalse(studio.read(self.path,"A")[-1])

class StudioHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db"
        demo_data.populate(self.path)
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,demo=True))
        self.port=self.server.server_port
        self.origin=f"http://127.0.0.1:{self.port}"
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,demo=True)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.thread.join);self.addCleanup(self.server.shutdown)
    def req(self,path,fields=None,headers=None,raw=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        h=dict(headers or {})
        try:
            if raw is not None:c.request("POST",path,raw,h)
            elif fields is None:c.request("GET",path,headers=h)
            else:
                h["Content-Type"]="application/x-www-form-urlencoded"
                c.request("POST",path,urlencode(fields),headers=h)
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def post(self,path,fields,headers=None):
        return self.req(path,{"csrf":"csrf",**fields},{"Origin":self.origin,**(headers or {})})
    def test_layout_all_pages_and_rejection(self):
        for layout in ("center","top","side"):
            code,h,_=self.post("/layout",{"mode":layout,"return_to":"/studio?tab=bulk"})
            self.assertEqual(code,303);self.assertEqual(h["Location"],"/studio?tab=bulk")
            cookie={"Cookie":h["Set-Cookie"].split(";",1)[0]+"; commerce_hub_theme=dark"}
            for url in ("/","/?view=catalog","/?view=simulation","/?view=finance","/publishing","/reads","/help","/studio?tab=bulk"):
                status,_,body=self.req(url,headers=cookie)
                self.assertEqual(status,200)
                self.assertIn(f'data-menu="{layout}"'.encode(),body)
                self.assertIn(b'data-theme="dark"',body)
                self.assertEqual(body.count(b'aria-current="page"'),1)
        for target in ("https://evil.example","//evil.example"):
            self.assertEqual(self.post("/layout",{"mode":"top","return_to":target})[0],400)
        self.assertEqual(self.post("/layout",{"mode":"top","return_to":"/"},{"Origin":"null"})[0],403)
    def test_new_product_and_offer_form(self):
        code,h,_=self.post("/studio/product",dict(sku="YENİ & 01",name="Yeni ürün",barcode="",currency="TRY",cost="20",stock="2",brand="M",category="C",description="A",attributes="Renk: Mavi",new="1"))
        self.assertEqual(code,303)
        status,_,body=self.req(h["Location"])
        self.assertEqual(status,200)
        self.assertIn("Görselleri ekle".encode(),body)
        code,h,_=self.post("/studio/preview",dict(scope="selected",skus="YENİ & 01",channel_id="1",price="100",include_missing="1"))
        self.assertEqual(code,303)
        status,_,body=self.req(h["Location"])
        self.assertEqual(status,200)
        self.assertIn("Onay bekliyor".encode(),body)
        pid=parse_qs(urlsplit(h["Location"]).query)["plan"][0]
        self.assertEqual(self.post("/studio/finish",dict(plan_id=pid,decision="apply"))[0],303)
        self.assertIn("Yerelde kaydedildi".encode(),self.req(h["Location"])[2])
    @unittest.skipUnless(HAS_IMAGE,"Görsel testleri için Pillow kurun.")
    def test_upload_binary_download_and_auth(self):
        b="hub_boundary_014";data=bytearray()
        for field,value in (("csrf","csrf"),("sku","DEMO-001")):
            data+=f'--{b}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n'.encode()
        for img in (make_image(),make_image("JPEG")):
            data+=f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="photo.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()+img+b"\r\n"
        data+=f"--{b}--\r\n".encode()
        h={"Origin":self.origin,"Content-Type":"multipart/form-data; boundary="+b}
        self.assertEqual(self.req("/studio/upload",headers=h,raw=bytes(data))[0],303)
        iid=studio.read(self.path,"DEMO-001")[-1][0]["id"]
        self.assertEqual(self.post("/studio/prepare",dict(sku="DEMO-001",width="100",ratio="1:1"))[0],303)
        status,headers,body=self.req(f"/studio/image?id={iid}&kind=prepared")
        self.assertEqual(status,200);self.assertEqual(headers["Content-Type"],"image/jpeg")
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(headers["Cross-Origin-Resource-Policy"],"same-origin")
        with Image.open(io.BytesIO(body)) as im:self.assertEqual(im.size,(100,100))
        status,headers,body=self.req("/studio/export?sku=DEMO-001")
        self.assertEqual(status,200);self.assertEqual(headers["Content-Type"],"application/zip")
        self.assertIn("catalog.json",zipfile.ZipFile(io.BytesIO(body)).namelist())
        self.assertIn("img-src 'self'",self.req("/studio?sku=DEMO-001&tab=images")[1]["Content-Security-Policy"])
        access=local_access.LocalAccess()
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=access)
        self.assertEqual(self.req(f"/studio/image?id={iid}&kind=prepared")[0],401)
        self.assertEqual(self.req("/studio/export?sku=DEMO-001")[0],401)
        self.assertEqual(self.req("/studio/upload",headers=h,raw=bytes(data))[0],403)
    def test_optional_pillow_no_breakage(self):
        with patch("product_studio._pillow",side_effect=ValueError("missing")):
            status,_,body=self.req("/studio?sku=DEMO-001&tab=images")
            self.assertEqual(status,200)
            self.assertIn(b"Pillow",body)
            self.assertEqual(self.req("/studio?tab=prices")[0],200)
