"""Listing specification, queue lifecyle, mutation boundaries, and local UI."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import copy
import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app
import core
import publishing as pub
import publish_ui
import read_workspace
import upgrade
import test_http

def encode(x):
    return json.dumps(x,ensure_ascii=False).encode("utf-8")

class Publishing(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.db)
        app.handler_for(self.db,"token",0)
        core.save_product(self.db,"LOCAL","Asıl ürün","0123","TRY","12","6")
        core.save_offer(self.db,"LOCAL",1,"EXT","30","0","0","2","1")
        self.rid=pub.create_demo(self.db)

    def read(self,pid=None):
        return pub.read(self.db,self.rid,pid)
    def config(self):
        return pub.config_template(self.db,self.rid)
    def put(self,d):
        return pub.import_config(self.db,self.rid,"rules.json",encode(d))
    def plan(self,mode="list",reserve="1",limit="40"):
        _,pid,status=pub.preview(self.db,self.rid,mode,reserve,limit)
        return pid,status
    def listed(self):
        pid,status=self.plan()
        self.assertEqual(status,"READY")
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
        return pid
    def queued_update(self,mode="both",reserve="1",limit="40"):
        pid,status=self.plan(mode,reserve,limit)
        self.assertEqual(status,"READY")
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
        return pid
    def assert_block(self,code,mode="list",limit="40"):
        pid,status=self.plan(mode,limit=limit)
        self.assertEqual(status,"BLOCKED")
        self.assertTrue(any(any(i.startswith(code) for i in r["issues"]) for r in self.read(pid)["plan"]["rows"]))
        self.assertEqual(pub.approve(self.db,pid)[1],"BLOCKED")
        self.assertEqual(self.read(pid)["plan"]["jobs"],{})
        return pid

    def test_full_demo_one_click(self):
        before=core.read_all(self.db)
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("No network")):
            rid=pub.demo_workflow(self.db)
        view=pub.read(self.db,rid)
        self.assertEqual(len(view["state"]["listings"]),12)
        self.assertTrue(all(l["listed"] for l in view["state"]["listings"]))
        self.assertEqual({l["channel"] for l in view["state"]["listings"]},set(core.INITIAL_CHANNELS))
        self.assertEqual([x["status"] for x in view["plans"]],["DONE","DONE"])
        self.assertEqual(view["plans"][0]["attempts"],2)
        self.assertEqual([e["event"] for e in view["plan"]["events"]],["READY","QUEUED","FAILED","QUEUED","DONE"])
        self.assertEqual(before,core.read_all(self.db))
    def test_listing_mapping_distinct_ids_zero_initial_stock(self):
        pid,status=self.plan()
        self.assertEqual(status,"READY")
        rows=self.read(pid)["plan"]["rows"]
        self.assertEqual(len(rows),12)
        for x in rows:
            d=x["draft"]
            self.assertEqual(d["stock"],0); self.assertEqual(x["new_stock"],0)
            self.assertTrue(d["category_id"].startswith("DEMO-CAT-"))
            self.assertTrue(d["brand_id"].startswith("DEMO-BRAND-"))
            self.assertEqual(len(d["attributes"]),2)
            self.assertEqual(d["sku"],x["sku"])
        self.assertEqual(len({x["draft"]["category_id"] for x in rows}),12)
        self.assertFalse(any(x["listed"] for x in self.read()["state"]["listings"]))
    def test_approval_does_not_apply(self):
        pid,_=self.plan()
        before=self.read()["state"]
        self.assertEqual(pub.process(self.db,pid)[1],"READY")
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
        self.assertEqual(self.read()["state"],before)
        self.assertEqual(set(self.read(pid)["plan"]["jobs"].values()),{"QUEUED"})
    def test_jobs_not_duplicated_by_repeat_approval(self):
        pid,_=self.plan()
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
        self.assertEqual(len(self.read(pid)["plan"]["jobs"]),12)
        self.assertEqual([x["event"] for x in self.read(pid)["plan"]["events"]],["READY","QUEUED"])
    def test_atomic_listing_failure_and_retry(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        initial=self.read()["state"]; rev=self.read()["run"]["revision"]
        self.assertEqual(pub.process(self.db,pid,"fail")[1],"FAILED")
        failed=self.read(pid)
        self.assertEqual(failed["state"],initial)
        self.assertEqual(failed["run"]["revision"],rev)
        self.assertEqual(failed["plan"]["attempts"],1)
        self.assertEqual(set(failed["plan"]["jobs"].values()),{"FAILED"})
        self.assertEqual(pub.process(self.db,pid)[1],"FAILED")
        self.assertEqual(pub.retry(self.db,pid)[1],"QUEUED")
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
        done=self.read(pid)
        self.assertTrue(all(x["listed"] and x["mock_stock"]==0 for x in done["state"]["listings"]))
        self.assertEqual(done["plan"]["attempts"],2)
        self.assertEqual(set(done["plan"]["jobs"].values()),{"DONE"})
    def test_process_repeat_idempotent(self):
        pid=self.listed();before=self.read(pid)
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
        after=self.read(pid)
        self.assertEqual(before,after)
    def test_cancel_before_approval(self):
        pid,_=self.plan()
        self.assertEqual(pub.cancel(self.db,pid)[1],"CANCELLED")
        self.assertEqual(pub.approve(self.db,pid)[1],"CANCELLED")
        self.assertEqual(pub.process(self.db,pid)[1],"CANCELLED")
    def test_cancel_queued_and_failed(self):
        for outcome in ("queued","failed"):
            pid,_=self.plan();pub.approve(self.db,pid)
            if outcome=="failed":pub.process(self.db,pid,"fail")
            self.assertEqual(pub.cancel(self.db,pid)[1],"CANCELLED")
            self.assertEqual(set(self.read(pid)["plan"]["jobs"].values()),{"CANCELLED"})
            self.assertEqual(pub.retry(self.db,pid)[1],"CANCELLED")
    def test_stock_and_price_allocate_without_exceeding_reserve(self):
        self.listed();pid=self.queued_update()
        before=core.read_all(self.db)
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
        view=self.read(pid);total=Counter()
        for l in view["state"]["listings"]:
            total[l["sku"]]+=l["mock_stock"]
            self.assertGreater(l["price"],0)
        for p in view["state"]["items"]:self.assertEqual(total[p["sku"]],p["available"]-1)
        self.assertEqual(before,core.read_all(self.db))
    def test_shared_last_unit(self):
        self.listed()
        pub.set_stock(self.db,self.rid,"PUB-DEMO-01","1")
        pid=self.queued_update("stock","0")
        pub.process(self.db,pid)
        ls=[x["mock_stock"] for x in self.read()["state"]["listings"] if x["sku"]=="PUB-DEMO-01"]
        self.assertEqual(sum(ls),1)
        self.assertEqual(sorted(ls),[0,0,0,0,0,1])
    def test_reserve_larger_than_stock(self):
        self.listed();pid=self.queued_update("stock","100")
        pub.process(self.db,pid)
        self.assertTrue(all(x["mock_stock"]==0 for x in self.read()["state"]["listings"]))
    def test_stock_only_preserves_prices(self):
        self.listed()
        before=[x["price"] for x in self.read()["state"]["listings"]]
        pid=self.queued_update("stock","0");pub.process(self.db,pid)
        self.assertEqual(before,[x["price"] for x in self.read()["state"]["listings"]])
    def test_stock_only_requires_safe_price_when_positive(self):
        self.listed();d=self.config()
        d["channels"][0]["pricing"]["currencies"]["TRY"]["minimum_contribution"]="1000"
        self.put(d)
        self.assert_block("BELOW_MINIMUM","stock")
    def test_stock_only_zero_does_not_require_pricing(self):
        self.listed();d=self.config();d["channels"]=[];self.put(d)
        pid=self.queued_update("stock","100")
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
        self.assertTrue(all(l["mock_stock"]==0 for l in self.read()["state"]["listings"]))
    def test_price_guard_blocks_large_change(self):
        self.listed();self.assert_block("CHANGE_LIMIT","both","1")
    def test_price_guard_blocks_below_minimum_target(self):
        self.listed();d=self.config()
        d["channels"][0]["pricing"]["target_prices"]={"PUB-DEMO-01":"1"}
        self.put(d);self.assert_block("BELOW_MINIMUM","both","100")
    def test_update_failure_rolls_back_both_stock_and_price(self):
        self.listed();pid=self.queued_update()
        before=self.read()["state"];rev=self.read()["run"]["revision"]
        self.assertEqual(pub.process(self.db,pid,"fail")[1],"FAILED")
        self.assertEqual(self.read()["state"],before)
        self.assertEqual(self.read()["run"]["revision"],rev)
        self.assertEqual(pub.retry(self.db,pid)[1],"QUEUED")
        self.assertEqual(pub.process(self.db,pid)[1],"DONE")
    def test_stale_preview_after_stock_change(self):
        pid,_=self.plan()
        pub.set_stock(self.db,self.rid,"PUB-DEMO-01","4")
        self.assertEqual(pub.approve(self.db,pid)[1],"STALE")
        self.assertEqual(self.read(pid)["plan"]["jobs"],{})
    def test_stale_queued_after_config_change(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        d=self.config();d["profiles"][0]["description"]="Güncel"
        self.put(d)
        self.assertEqual(pub.process(self.db,pid)[1],"STALE")
        self.assertEqual(set(self.read(pid)["plan"]["jobs"].values()),{"STALE"})
        self.assertFalse(any(l["listed"] for l in self.read()["state"]["listings"]))
    def test_stale_retry_after_change(self):
        pid,_=self.plan();pub.approve(self.db,pid);pub.process(self.db,pid,"fail")
        pub.set_stock(self.db,self.rid,"PUB-DEMO-01","0")
        self.assertEqual(pub.retry(self.db,pid)[1],"STALE")
    def test_two_queued_plans_fifo_stale_second(self):
        first,_=self.plan();second,_=self.plan()
        pub.approve(self.db,first);pub.approve(self.db,second)
        self.assertEqual(pub.drain(self.db,self.rid),(self.rid,{"DONE":1,"STALE":1}))
        self.assertEqual(self.read(first)["plan"]["status"],"DONE")
        self.assertEqual(self.read(second)["plan"]["status"],"STALE")
    def test_concurrent_two_processors_single_apply(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        with ThreadPoolExecutor(max_workers=2) as e:
            result=list(e.map(lambda _:pub.process(self.db,pid)[1],range(2)))
        self.assertEqual(result,["DONE","DONE"])
        self.assertEqual(self.read(pid)["plan"]["attempts"],1)
    def test_preview_payload_tampered_is_stale(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        with core.connect(self.db) as db:
            rows=json.loads(db.execute("SELECT payload FROM pub_plans WHERE id=?",(pid,)).fetchone()[0])
            rows[0]["new_stock"]=999
            db.execute("UPDATE pub_plans SET payload=? WHERE id=?",(json.dumps(rows),pid))
        self.assertEqual(pub.process(self.db,pid)[1],"STALE")
    def test_missing_jobs_is_stale(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        with core.connect(self.db) as db:
            db.execute("DELETE FROM pub_jobs WHERE plan_id=? AND listing_id=1",(pid,))
        self.assertEqual(pub.process(self.db,pid)[1],"STALE")
    def test_repeat_config_keeps_revision_valid(self):
        pid,_=self.plan();rev=self.read()["run"]["revision"]
        self.assertEqual(self.put(self.config()),(self.rid,False))
        self.assertEqual(self.read()["run"]["revision"],rev)
        self.assertEqual(pub.approve(self.db,pid)[1],"QUEUED")
    def test_invalid_configuration_atomic(self):
        before=self.read()
        for d in ({"format":"wrong"}, {"format":pub.FORMAT,"profiles":[],"channels":[],"api_key":"secret"}):
            with self.assertRaises(ValueError):self.put(d)
            self.assertEqual(self.read(),before)
    def test_required_attribute_missing(self):
        d=self.config();d["profiles"][0]["attributes"].pop("Renk")
        self.put(d);self.assert_block("REQUIRED_ATTRIBUTE")
    def test_attribute_value_unmapped(self):
        d=self.config();d["profiles"][0]["attributes"]["Renk"]="Kırmızı"
        self.put(d);self.assert_block("VALUE_UNMAPPED")
    def test_missing_category_brand(self):
        d=self.config();d["profiles"][0].update(category="Kategorisiz",brand="Başka marka")
        self.put(d);pid=self.assert_block("CATEGORY_UNMAPPED")
        self.assertTrue(any("BRAND_UNMAPPED" in x["issues"] for x in self.read(pid)["plan"]["rows"]))
    def test_missing_profile_and_channel(self):
        d=self.config();d["profiles"].pop(0);d["channels"].pop(0)
        self.put(d);pid=self.assert_block("PROFILE_MISSING")
        self.assertTrue(any("CHANNEL_RULE_MISSING" in x["issues"] for x in self.read(pid)["plan"]["rows"]))
    def test_missing_description_image(self):
        d=self.config();d["profiles"][0].update(description=None,images=[])
        self.put(d);pid=self.assert_block("DESCRIPTION_REQUIRED")
        self.assertTrue(any("IMAGES_REQUIRED" in x["issues"] for x in self.read(pid)["plan"]["rows"]))
    def test_currency_rule_missing_not_converted(self):
        d=self.config();d["channels"][0]["pricing"]["currencies"]={"USD":{"commission_pct":"10","minimum_contribution":"1"}}
        self.put(d);self.assert_block("PRICE_INPUT_UNKNOWN")
    def test_duplicate_remote_attribute_id_rejected(self):
        d=self.config()
        rules=next(iter(d["channels"][0]["categories"].values()))["attributes"]
        for r in rules.values():r["id"]="same"
        with self.assertRaises(ValueError):self.put(d)
    def test_value_map_must_be_explicit(self):
        d=self.config()
        rules=next(iter(d["channels"][0]["categories"].values()))["attributes"]
        next(iter(rules.values())).pop("values")
        with self.assertRaises(ValueError):self.put(d)
    def test_invalid_unicode_rejected(self):
        d=self.config(); d["profiles"][0]["category"]="\ud800"
        with self.assertRaises(ValueError):pub.import_config(self.db,self.rid,"rules.json",json.dumps(d).encode())
    def test_invalid_image_refs_rejected(self):
        for u in ("http://example.invalid/x","https://user:pass@example.invalid/x","https://example.invalid/x?secret=abc","javascript:alert(1)"):
            d=self.config();d["profiles"][0]["images"]=[u]
            with self.assertRaises(ValueError):self.put(d)
    def test_bad_rates_and_money(self):
        for value in ("100","-1","1.001",True,12):
            d=self.config();d["channels"][0]["pricing"]["currencies"]["TRY"]["commission_pct"]=value
            with self.assertRaises(ValueError):self.put(d)
    def test_unknown_sku_channel_or_duplicate(self):
        for kind in ("sku","channel","duplicate"):
            d=self.config()
            if kind=="sku":d["profiles"][0]["sku"]="unknown"
            if kind=="channel":d["channels"][0]["channel"]="unknown"
            if kind=="duplicate":d["profiles"].append(copy.deepcopy(d["profiles"][0]))
            with self.assertRaises(ValueError):self.put(d)
    def test_no_update_before_any_listing(self):
        with self.assertRaises(ValueError):self.plan("stock")
    def test_cannot_create_duplicate_listing_after_success(self):
        self.listed()
        with self.assertRaises(ValueError):self.plan("list")
    def test_config_file_size_and_extension(self):
        with self.assertRaises(ValueError):pub.import_config(self.db,self.rid,"x.csv",encode(self.config()))
        with self.assertRaises(ValueError):pub.import_config(self.db,self.rid,"x.json",b" "*((5*1024*1024)+1))
    def test_custom_channel_catalog_copy(self):
        core.add_channel(self.db,"Yeni kanal")
        cid=core.read_all(self.db)[1][-1]["id"]
        core.save_offer(self.db,"LOCAL",cid,"NEW-EXT","30","0","0","2","1")
        before=core.read_all(self.db)
        self.rid=pub.create_catalog(self.db)
        template=self.config()
        self.assertEqual({r["channel"] for r in template["channels"]},{"Trendyol","Yeni kanal"})
        self.assertEqual(template["profiles"][0]["sku"],"LOCAL")
        template["profiles"][0].update(category="Kategori",brand="Marka",attributes={})
        for c in template["channels"]:
            c["brands"]={"Marka":"BR1"}
            c["categories"]={"Kategori":dict(id="CAT1",require_barcode=True,require_description=False,require_images=False,attributes={})}
            c["pricing"]["currencies"]={"TRY":{"commission_pct":"10","minimum_contribution":"1"}}
        self.put(template)
        self.listed()
        self.assertEqual(before,core.read_all(self.db))
        self.assertEqual(len(self.read()["state"]["listings"]),2)
    def test_mixed_currency_explicit_pricing(self):
        core.save_product(self.db,"USD-1","USD ürün","","USD","1","3")
        core.save_offer(self.db,"USD-1",1,"USD-EXT","5","0","0","0","0")
        self.rid=pub.create_catalog(self.db)
        d=self.config()
        for p in d["profiles"]:p.update(category="C",brand="B",attributes={})
        for c in d["channels"]:
            c["brands"]={"B":"B1"};c["categories"]={"C":dict(id="C1",require_barcode=False,require_description=False,require_images=False,attributes={})}
            c["pricing"]["currencies"]={"TRY":{"commission_pct":"10","minimum_contribution":"1"}}
        self.put(d);self.assert_block("PRICE_INPUT_UNKNOWN")
        d["channels"][0]["pricing"]["currencies"]["USD"]={"commission_pct":"20","minimum_contribution":"1"}
        self.put(d);self.listed()
        self.assertEqual({x["currency"] for x in self.read()["state"]["items"]},{"TRY","USD"})
    def test_read_only_render(self):
        self.listed()
        before=self.db.read_bytes()
        html=publish_ui.render(self.db,"token",self.rid)
        self.assertIn("Sahte ilan",html)
        self.assertEqual(before,self.db.read_bytes())
    def test_migration_previous_read_workspace(self):
        old=Path(self.tmp.name)/"old.db"
        core.init(old);read_workspace.init(old);read_workspace.load_demo(old)
        orig=old.read_bytes();dest=Path(self.tmp.name)/"new.db"
        upgrade.upgrade(old,dest);app.handler_for(dest,"token",0)
        pub.demo_workflow(dest)
        self.assertEqual(old.read_bytes(),orig)
        self.assertEqual(len(read_workspace.read(dest,"demo",1)["products"]),2)
    def test_queue_persists_after_reopening(self):
        pid,_=self.plan();pub.approve(self.db,pid)
        clone=Path(self.tmp.name)/"clone.db"
        upgrade.upgrade(self.db,clone)
        self.assertEqual(pub.read(clone,self.rid,pid)["plan"]["status"],"QUEUED")
        self.assertEqual(pub.process(clone,pid)[1],"DONE")
        self.assertEqual(self.read(pid)["plan"]["status"],"QUEUED")
    def test_catalog_duplicate_channel_sku_blocks(self):
        core.save_product(self.db,"SECOND","İkinci","0444","TRY","10","3")
        core.save_offer(self.db,"SECOND",1,"EXT","30","0","0","0","0")
        self.rid=pub.create_catalog(self.db)
        self.assert_block("MAPPING_DUPLICATE")

class PublishingHTTP(unittest.TestCase):
    setUp=test_http.HTTPTests.setUp
    tearDown=test_http.HTTPTests.tearDown
    request=test_http.HTTPTests.request
    def upload(self,rid,data,token=None):
        token=self.token if token is None else token
        body=(f'--PUBtest\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n{token}\r\n'
              '--PUBtest\r\nContent-Disposition: form-data; name="file"; filename="config.json"\r\nContent-Type: application/json\r\n\r\n').encode()+encode(data)+b'\r\n--PUBtest--\r\n'
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            c.request("POST",f"/pub_config/{rid}",body,{"Content-Type":"multipart/form-data; boundary=PUBtest"})
            r=c.getresponse()
            return r.status,r.getheader("Location"),r.read().decode()
        finally:c.close()
    def post(self,path,**extra):
        return self.request("POST",path,dict(csrf=self.token,**extra))
    def test_one_click_flow(self):
        self.assertIn("Toplu listeleme ve kuyruk",self.request("GET","/")[1])
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("No network")):
            self.assertEqual(self.post("/pub_demo_workflow")[0],303)
            code,html=self.request("GET","/publishing")
        self.assertEqual(code,200)
        self.assertIn("12/12 sahte ilan",html)
        self.assertIn("Test hatası — geri alındı",html)
    def test_manual_flow_and_config_download_upload(self):
        self.assertEqual(self.post("/pub_demo")[0],303)
        rid=pub.read(self.db)["run"]["id"]
        code,body=self.request("GET",f"/publishing/config?run={rid}")
        self.assertEqual(code,200)
        config=json.loads(body);self.assertEqual(config["format"],pub.FORMAT)
        self.assertEqual(self.upload(rid,config)[0],303)
        self.assertEqual(self.post("/pub_preview",run_id=rid,mode="list",reserve="1",max_change_pct="20")[0],303)
        pid=pub.read(self.db,rid)["plan"]["id"]
        self.assertEqual(self.post("/pub_approve",plan_id=pid)[0],303)
        self.assertEqual(self.post("/pub_process",plan_id=pid,outcome="fail")[0],303)
        self.assertEqual(self.post("/pub_retry",plan_id=pid)[0],303)
        self.assertEqual(self.post("/pub_process",plan_id=pid,outcome="success")[0],303)
        self.assertIn("12/12 sahte ilan",self.request("GET",f"/publishing?run={rid}")[1])
    def test_csrf_origin_and_host(self):
        self.assertEqual(self.request("POST","/pub_demo",{"csrf":"bad"})[0],403)
        self.assertEqual(self.request("POST","/pub_demo",{"csrf":self.token},{"Origin":"https://bad.invalid"})[0],403)
        self.assertEqual(self.request("GET","/publishing",headers={"Host":"bad.invalid"})[0],403)
        self.assertEqual(self.upload(1,{},"bad")[0],403)
    def test_invalid_queries_and_upload(self):
        self.assertEqual(self.post("/pub_demo")[0],303)
        self.assertEqual(self.request("GET","/publishing?run=999")[0],400)
        self.assertEqual(self.request("GET","/publishing/config?run=999")[0],400)
        self.assertEqual(self.upload(1,{"format":"wrong"})[0],400)
    def test_escaping_draft(self):
        self.post("/pub_demo");rid=pub.read(self.db)["run"]["id"]
        d=pub.config_template(self.db,rid)
        d["profiles"][0]["description"]="<script>test</script>"
        self.assertEqual(self.upload(rid,d)[0],303)
        self.post("/pub_preview",run_id=rid,mode="list")
        html=self.request("GET",f"/publishing?run={rid}")[1]
        self.assertIn("&lt;script&gt;test&lt;/script&gt;",html)
        self.assertNotIn("<script>test</script>",html)
    def test_list_rule_sample(self):
        status,body=self.request("GET","/samples/listing-rules-template.json")
        self.assertEqual(status,200);self.assertEqual(json.loads(body)["format"],pub.FORMAT)

if __name__=="__main__":unittest.main()
