"""Bulk read-only sync: isolation, scoped pagination, failure and account boundaries."""
from contextlib import redirect_stdout,redirect_stderr
from dataclasses import replace
from datetime import datetime,timezone
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sqlite3

import app
import core
import read_workspace as w
import sync_read as sync
import publishing
import upgrade
from marketplace import CHANNELS
from marketplace.__main__ import offline_adapter
from marketplace.base import (Product,Order,OrderLine,ConfigurationError,AuthenticationError,
                             RateLimitError,PaginationError,InvalidResponse,TransportError)
import test_http
import test_v05

FIXTURES=Path(__file__).parent/"fixtures"
FOUR=list(CHANNELS)[:4]
BRIDGE_FILES={s:FIXTURES/(s+"-bridge.json") for s in ("pazarama","getircarsi")}

def fake_factory(channel,env):
    return offline_adapter(next(k for k,v in CHANNELS.items() if v==channel),env)

class ReadSync(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.db);app.handler_for(self.db,"token",0)
        core.save_product(self.db,"LOCAL","Asıl ürün","0123","TRY","1","3")
        core.save_offer(self.db,"LOCAL",1,"LOCAL-EXT","5","0","0","0","0")
    def do(self,slugs=None,**kwargs):
        options=dict(environment="production",live=True,save=True,db=self.db,slugs=slugs or FOUR,
                     adapter_factory=fake_factory)
        options.update(kwargs);return sync.run(**options)
    def rows(self,table):
        with core.connect(self.db) as db:return [tuple(r) for r in db.execute("SELECT * FROM "+table)]
    def view(self,cid,dataset="api"):
        return w.read(self.db,dataset,cid)
    def test_all_six_single_read_run_with_bridge_files(self):
        before=core.read_all(self.db)
        w.load_demo(self.db)
        publication=publishing.demo_workflow(self.db)
        pub_before=publishing.read(self.db,publication)
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("No external network")):
            r=self.do(list(CHANNELS),bridges=BRIDGE_FILES)
        self.assertEqual(r["result"],"PASS");self.assertEqual(r["passed"],6)
        self.assertEqual([x["status"] for x in r["results"]],["SAVED"]*4+["FILE_SAVED"]*2)
        for i in range(1,5):
            self.assertTrue(self.view(i)["products"])
            self.assertTrue(self.view(i)["orders"])
            self.assertFalse(self.view(i,"local")["products"])
        for i in (5,6):
            self.assertFalse(self.view(i)["products"])
            self.assertTrue(self.view(i,"local")["products"])
        self.assertEqual(len(self.rows("api_read_batches")),8)
        self.assertEqual(len(self.rows("api_read_accounts")),4)
        self.assertEqual(before,core.read_all(self.db))
        self.assertEqual(pub_before,publishing.read(self.db,publication))
    def test_bulk_collector_merges_all_pages(self):
        with patch.object(sync,"default_size",return_value=1):
            r=self.do()
        self.assertEqual(r["result"],"PASS")
        self.assertEqual([x["records"]["products"] for x in r["results"]],[2,2,2,2])
        self.assertEqual([x["records"]["orders"] for x in r["results"]],[1,2,2,2])
    def test_stage_live_reads_no_persistent_writes(self):
        before=self.db.read_bytes()
        r=self.do(environment="stage",save=False,slugs=list(CHANNELS),bridges=BRIDGE_FILES)
        self.assertEqual(r["result"],"PASS")
        self.assertEqual([x["status"] for x in r["results"]],["READ_OK"]*4+["FILE_OK"]*2)
        self.assertFalse(r["stage_persistent_writes"])
        self.assertEqual(before,self.db.read_bytes())
    def test_stage_save_rejected_before_adapter(self):
        with patch.object(sync,"create_adapter") as f:
            with self.assertRaises(ValueError):sync.run(environment="stage",live=True,save=True,db=self.db)
            f.assert_not_called()
    def test_no_live_save_rejected(self):
        with self.assertRaises(ValueError):sync.run(environment="production",live=False,save=True,db=self.db)
    def test_config_check_no_credentials_no_network_or_db_creation(self):
        p=Path(self.tmp.name)/"nonexistent.db"
        with patch.dict(os.environ,{},clear=True),patch("http.client.HTTPSConnection") as conn:
            r=sync.run(environment="stage",db=p)
            conn.assert_not_called()
        self.assertEqual(r["result"],"INCOMPLETE")
        self.assertEqual([x["status"] for x in r["results"]],["MISSING_OR_INVALID_CONFIG"]*4+["FILE_REQUIRED"]*2)
        self.assertFalse(p.exists())
    def test_config_check_valid_without_reading(self):
        def factory(channel,env):
            a=fake_factory(channel,env)
            a.iter_products=lambda **kw:(_ for _ in ()).throw(AssertionError("must not read"))
            a.iter_orders=a.iter_products
            return a
        r=sync.run(environment="production",adapter_factory=factory,slugs=FOUR)
        self.assertEqual([x["status"] for x in r["results"]],["CONFIGURED"]*4)
        self.assertEqual(self.rows("api_read_batches"),[])
    def test_missing_bridge_not_false_pass(self):
        r=self.do(list(CHANNELS))
        self.assertEqual(r["result"],"INCOMPLETE")
        self.assertEqual(r["passed"],4)
        self.assertEqual(r["results"][-1]["status"],"FILE_REQUIRED")
    def test_one_channel_failure_preserves_prior_and_others_finish(self):
        self.do()
        old=self.view(1)["latest"];old_hb=self.view(2)["latest"]
        def factory(channel,env):
            a=fake_factory(channel,env)
            if channel=="Trendyol":
                def failure(**kwargs):
                    raise AuthenticationError("SECRET-LEAK-MARKER")
                a.iter_orders=failure
            return a
        r=self.do(adapter_factory=factory)
        self.assertEqual(r["result"],"FAIL")
        self.assertEqual(r["results"][0]["status"],"HTTP_401")
        self.assertEqual(r["results"][0]["phase"],"orders")
        self.assertNotIn("SECRET-LEAK-MARKER",json.dumps(r))
        self.assertEqual(self.view(1)["latest"],old)
        self.assertNotEqual(self.view(2)["latest"],old_hb)
        self.assertEqual([x["status"] for x in r["results"][1:]],["SAVED"]*3)
    def test_partial_order_pages_not_committed(self):
        self.do(["trendyol"])
        before=self.rows("api_read_batches")
        def factory(channel,env):
            a=fake_factory(channel,env)
            underlying=a.iter_orders
            def failure(**kwargs):
                yield from underlying(**kwargs)
                raise PaginationError("private")
            a.iter_orders=failure
            return a
        r=self.do(["trendyol"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"INCOMPLETE_PAGINATION")
        self.assertEqual(before,self.rows("api_read_batches"))
    def test_missing_products_never_creates_half_pair(self):
        def factory(channel,env):
            a=fake_factory(channel,env)
            a.iter_products=lambda **kw:(_ for _ in ()).throw(TransportError("secret"))
            return a
        r=self.do(["amazon"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"TRANSPORT_ERROR")
        self.assertEqual(self.rows("api_read_batches"),[])
        self.assertEqual(self.rows("api_read_accounts"),[])
    def test_account_mismatch_stops_before_reads(self):
        self.do(["trendyol"])
        old=self.rows("api_read_batches")
        called=[]
        def factory(channel,env):
            a=fake_factory(channel,env)
            a._credentials=replace(a._credentials,seller_id="123456")
            def should_not_read(**kw):
                called.append(1);raise AssertionError
            a.iter_products=should_not_read
            return a
        r=self.do(["trendyol"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"ACCOUNT_MISMATCH")
        self.assertEqual(called,[])
        self.assertEqual(old,self.rows("api_read_batches"))
    def test_rotating_key_same_configured_account_allowed(self):
        def factory(channel,env):
            a=fake_factory(channel,env)
            a._credentials=replace(a._credentials,api_key="MARKER-API-KEY",api_secret="MARKER-API-SECRET")
            return a
        self.do(["trendyol"]);r=self.do(["trendyol"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"SAVED")
        self.assertNotIn(b"MARKER-API-KEY",self.db.read_bytes())
        self.assertNotIn(b"MARKER-API-SECRET",self.db.read_bytes())
        self.assertNotIn("MARKER-API",json.dumps(r))
        self.assertEqual(len(self.rows("api_read_accounts")),1)
        self.assertEqual(self.rows("api_read_accounts")[0][2],2)
    def test_concurrent_generation_does_not_overwrite_newer_copy(self):
        self.do(["trendyol"])
        before=self.rows("api_read_batches")
        def factory(channel,env):
            a=fake_factory(channel,env)
            original=a.iter_orders
            def racing(**kw):
                yield from original(**kw)
                with core.connect(self.db) as d:
                    d.execute("UPDATE api_read_accounts SET generation=generation+1 WHERE channel_id=1")
            a.iter_orders=racing
            return a
        r=self.do(["trendyol"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"CONCURRENT_SYNC")
        self.assertEqual(self.rows("api_read_batches"),before)
    def test_orphan_api_cache_without_identity_binding_rejected(self):
        self.do(["trendyol"])
        with core.connect(self.db) as d:d.execute("DELETE FROM api_read_accounts")
        self.assertEqual(self.do(["trendyol"])["results"][0]["status"],"ACCOUNT_MISMATCH")
    def test_commit_second_resource_error_rolls_back_first(self):
        self.do(["trendyol"])
        before=self.rows("api_read_batches");accounts=self.rows("api_read_accounts")
        original=w._save
        def failing(db,dataset,cid,resource,source,items):
            if resource=="orders":raise sqlite3.OperationalError("fake failure")
            return original(db,dataset,cid,resource,source,items)
        with patch.object(w,"_save",side_effect=failing):
            r=self.do(["trendyol"])
        self.assertEqual(r["results"][0]["status"],"LOCAL_DATABASE_ERROR")
        self.assertEqual(before,self.rows("api_read_batches"))
        self.assertEqual(accounts,self.rows("api_read_accounts"))
    def test_retry_after_safe_numeric_no_retry(self):
        calls=[]
        def factory(channel,env):
            a=fake_factory(channel,env)
            def failing(**kw):
                calls.append(1);raise RateLimitError(42)
            a.iter_products=failing
            return a
        r=self.do(["amazon"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"HTTP_429")
        self.assertEqual(r["results"][0]["retry_after_seconds"],42)
        self.assertEqual(len(calls),1)
    def test_source_scope_query_window_and_no_raw_records_in_report(self):
        seen={}
        def factory(channel,env):
            a=fake_factory(channel,env)
            orig=a.iter_orders
            def record(**kwargs):
                seen[channel]=kwargs
                yield from orig(**kwargs)
            a.iter_orders=record
            return a
        r=self.do(days=3,adapter_factory=factory)
        self.assertEqual(r["result"],"PASS")
        self.assertNotIn("SYNTHETIC-ORDER",json.dumps(r))
        start,end=r["order_query_utc"]["start"],r["order_query_utc"]["end"]
        self.assertEqual(seen["Amazon"]["start_date"],start);self.assertEqual(seen["Çiçeksepeti"]["end_date"],end)
        self.assertEqual(seen["Trendyol"]["start_date"],int(datetime.fromisoformat(start.replace("Z","+00:00")).timestamp()*1000))
        self.assertNotIn("start_date",seen["Hepsiburada"])
        self.assertIn(start,self.view(1)["latest"]["orders"]["source"])
        self.assertIn("paid_open_unpacked_order_lines",self.view(2)["latest"]["orders"]["source"])
    def test_valid_empty_scoped_response_not_full_catalog_claim(self):
        def factory(channel,env):
            a=fake_factory(channel,env)
            a.iter_products=lambda **kw:iter(())
            a.iter_orders=lambda **kw:iter(())
            return a
        self.do(["trendyol"])
        r=self.do(["trendyol"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["records"],{"products":0,"orders":0})
        self.assertEqual(self.view(1)["products"],[])
        self.assertEqual(len(self.rows("api_read_batches")),4)
    def test_duplicate_records_fail_no_commit(self):
        def factory(channel,env):
            a=fake_factory(channel,env)
            p=Product("D","D","A",None,None,None)
            a.iter_products=lambda **kw:iter((p,p))
            return a
        r=self.do(["amazon"],adapter_factory=factory)
        self.assertEqual(r["results"][0]["status"],"INVALID_RESPONSE")
        self.assertEqual(self.rows("api_read_batches"),[])
    def test_row_and_byte_limits_preserve_old(self):
        self.do(["trendyol"])
        old=self.rows("api_read_batches")
        with patch.object(w,"MAX_ROWS",1):
            r=self.do(["trendyol"])
        self.assertEqual(r["results"][0]["status"],"SNAPSHOT_LIMIT")
        self.assertEqual(old,self.rows("api_read_batches"))
        with patch.object(sync,"MAX_RESOURCE_BYTES",1):
            r=self.do(["trendyol"])
        self.assertEqual(r["results"][0]["status"],"SNAPSHOT_LIMIT")
    def test_order_line_limit(self):
        self.do(["trendyol"])
        old=self.rows("api_read_batches")
        with patch.object(w,"MAX_LINES",0):
            r=self.do(["trendyol"])
        self.assertEqual(r["results"][0]["status"],"SNAPSHOT_LIMIT")
        self.assertEqual(old,self.rows("api_read_batches"))
    def test_bridge_wrong_channel_rejected_other_bridge_succeeds(self):
        r=self.do(["pazarama","getircarsi"],bridges={"pazarama":BRIDGE_FILES["getircarsi"],"getircarsi":BRIDGE_FILES["getircarsi"]})
        self.assertEqual([x["status"] for x in r["results"]],["INVALID_RESPONSE","FILE_SAVED"])
        self.assertFalse(self.view(5,"local")["products"])
        self.assertTrue(self.view(6,"local")["products"])
    def test_bridge_file_missing_no_leak(self):
        r=self.do(["pazarama"],bridges={"pazarama":Path(self.tmp.name)/"SECRET-PATH.json"})
        self.assertEqual(r["results"][0]["status"],"LOCAL_FILE_ERROR")
        self.assertNotIn("SECRET-PATH",json.dumps(r))
    def test_api_links_isolated_from_demo_and_local_links(self):
        self.do(["trendyol"]);w.load_demo(self.db)
        x=self.view(1)["products"][0];bid=self.view(1)["latest"]["products"]["id"]
        w.save_link(self.db,"api",1,bid,x["external_id"],"LOCAL")
        self.assertEqual(self.view(1)["products"][0]["linked_sku"],"LOCAL")
        self.assertIsNone(self.view(1,"demo")["products"][0]["linked_sku"])
        b={"format":"commerce-hub-read-v1","channel":"Trendyol","products":[{"external_id":x["external_id"],"sku":x["sku"],"barcode":x["barcode"]}],"orders":[]}
        w.import_file(self.db,"data.json",json.dumps(b).encode())
        self.assertIsNone(self.view(1,"local")["products"][0]["linked_sku"])
    def test_amazon_asin_linking_on_api_dataset(self):
        self.do(["amazon"])
        v=self.view(3);p=v["products"][0]
        w.save_link(self.db,"api",3,v["latest"]["products"]["id"],p["external_id"],"LOCAL")
        lines=[l for o in self.view(3)["orders"] for l in o["lines"] if l["sku"]==p["sku"] and l["external_product_id"]==p["catalog_id"]]
        self.assertTrue(lines);self.assertTrue(all(l["linked_sku"]=="LOCAL" for l in lines))
    def test_api_ui_dataset_shows_scope_not_live_query(self):
        self.do(["trendyol"])
        before=self.db.read_bytes()
        import read_ui
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("Offline panel")):
            html=read_ui.render(self.db,"token","api",1)
        self.assertIn("API OKUMA KOPYASI",html)
        self.assertIn("SYNTHETIC-001",html)
        self.assertIn("tanımlı sorgu sayfaları",html)
        self.assertEqual(before,self.db.read_bytes())
    def test_upgrade_prior_tables_and_new_api_cache(self):
        old=Path(self.tmp.name)/"old.db"
        core.init(old)
        with core.connect(old) as d:d.executescript(w.SCHEMA)
        w.load_demo(old)
        orig=old.read_bytes()
        new=Path(self.tmp.name)/"migrated.db";upgrade.upgrade(old,new)
        r=self.do(["trendyol"],db=new)
        self.assertTrue(r["passed"])
        self.assertEqual(old.read_bytes(),orig)
        self.assertEqual(len(w.read(new,"demo",1)["products"]),2)
        self.assertEqual(len(w.read(new,"api",1)["products"]),2)
    def test_validation_invalid_days_pages_and_channel_selection(self):
        for options in ({"days":0},{"days":15},{"max_pages":101},{"slugs":["no"]},{"slugs":["amazon","amazon"]}):
            with self.assertRaises(ValueError):sync.run(environment="stage",**options)
    def test_cli_rejects_implicit_live_and_stage_save(self):
        for args in (["--live"],["--live","--environment","stage","--save"],["--check-config","--save"]):
            with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as cm:
                sync.main(args)
            self.assertEqual(cm.exception.code,2)
    def test_cli_check_config_incomplete_has_no_credentials(self):
        out=io.StringIO()
        with patch.dict(os.environ,{},clear=True),redirect_stdout(out),patch("http.client.HTTPSConnection") as conn:
            code=sync.main(["--check-config","--environment","stage","--channel","amazon"])
            conn.assert_not_called()
        self.assertEqual(code,2);self.assertIn("MISSING_OR_INVALID_CONFIG",out.getvalue())
        self.assertIn("MARKETPLACE_MUTATION=NO",out.getvalue())
    def test_cli_secure_prompt_requires_terminal(self):
        err=io.StringIO()
        with patch.object(sync.sys.stdin,"isatty",return_value=False),redirect_stderr(err):
            self.assertEqual(sync.main(["--prompt","--channel","trendyol"]),1)

class TrendyolReadSafety(unittest.TestCase):
    # Real adapter and synthetic responses: count is parent content, not variants.
    def adapter(self,*responses):
        from marketplace.trendyol import Credentials,TrendyolAdapter
        return TrendyolAdapter("stage",Credentials("99999999","demo-key","demo-secret"),
                               transport=test_v05.QueueTransport(*responses))
    def test_short_raw_page_rejected_even_with_many_variants(self):
        r=test_v05.response(test_v05.fixture(size=2,total=2))
        with self.assertRaises(PaginationError):list(self.adapter(r).iter_products(size=2))
    def test_changed_totals_across_pages_rejected(self):
        r1=test_v05.response(test_v05.fixture(size=1,total=2))
        r2=test_v05.response(test_v05.fixture(page=1,size=1,total=3))
        with self.assertRaises(PaginationError):list(self.adapter(r1,r2).iter_products(size=1))
    def test_duplicate_variant_ids_across_pages_rejected(self):
        a=test_v05.fixture(size=1,total=2);b=test_v05.fixture(page=1,size=1,total=2)
        b["content"]=a["content"]
        with self.assertRaises(PaginationError):list(self.adapter(test_v05.response(a),test_v05.response(b)).iter_products(size=1))
    def test_unique_variants_across_pages_preserved(self):
        a=test_v05.fixture(size=1,total=2);b=test_v05.fixture(page=1,size=1,total=2)
        values=list(self.adapter(test_v05.response(a),test_v05.response(b)).iter_products(size=1))
        self.assertEqual(len(values),4);self.assertEqual(len({x.external_id for x in values}),4)

class ReadSyncHTTP(unittest.TestCase):
    setUp=test_http.HTTPTests.setUp
    tearDown=test_http.HTTPTests.tearDown
    request=test_http.HTTPTests.request
    def test_api_cache_ui_and_mapping(self):
        sync.run(environment="production",live=True,save=True,db=self.db,slugs=["amazon"],adapter_factory=fake_factory)
        v=w.read(self.db,"api",3)
        p=v["products"][0]
        core.save_product(self.db,"LOCAL","Ürün","","TRY","1","2")
        status,_=self.request("POST","/read_map",dict(csrf=self.token,dataset="api",channel_id=3,
                    batch_id=v["latest"]["products"]["id"],external_id=p["external_id"],local_sku="LOCAL"))
        self.assertEqual(status,303)
        code,html=self.request("GET","/reads?dataset=api&channel=3")
        self.assertEqual(code,200);self.assertIn("Onaylı: LOCAL",html)
        self.assertIn("API okuma kopyaları",html)
        self.assertNotIn(p["external_id"],self.request("GET","/reads?dataset=local&channel=3")[1])
    def test_panel_has_no_live_operation_route(self):
        with patch("http.client.HTTPSConnection",side_effect=AssertionError("Network forbidden")):
            code,html=self.request("GET","/reads?dataset=api")
            self.assertEqual(code,200)
            self.assertIn("--check-config --environment stage",html)
            self.assertEqual(self.request("POST","/sync_read",dict(csrf=self.token))[0],404)

if __name__=="__main__":unittest.main()
