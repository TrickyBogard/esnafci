import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import automation as a
import core, finance, simulation, upgrade, imports
SAMPLES=Path(__file__).resolve().parents[1]/"samples"

class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.path);simulation.init(self.path);finance.init(self.path);a.init(self.path)
    def tearDown(self): self.tmp.cleanup()
    def demo(self): return a.create_demo(self.path)
    def preview(self,rid,mode="both",buffer="0",limit="20"): return a.preview(self.path,rid,mode,buffer,limit)
    def read(self,rid): return a.read(self.path,rid)
    def test_demo_price_and_stock_exact(self):
        rid=self.demo()
        before=self.read(rid)[3]
        pid,status=self.preview(rid)
        self.assertEqual(status,"READY")
        self.assertEqual(before,self.read(rid)[3])
        rows=self.read(rid)[4][0]["rows"]
        self.assertEqual([x["new_stock"] for x in rows],[1,0])
        self.assertEqual([x["new_price"] for x in rows],[13333,13333])
        self.assertEqual([x["contribution"] for x in rows],[3500,3500])
    def test_apply_and_duplicate(self):
        rid=self.demo()
        prev=core.read_all(self.path)
        pid,_=self.preview(rid)
        self.assertEqual(a.apply(self.path,pid),(rid,"APPLIED"))
        self.assertEqual(a.apply(self.path,pid),(rid,"DUPLICATE"))
        self.assertEqual(sum(x["mock_stock"] for x in self.read(rid)[3]),1)
        self.assertEqual(core.read_all(self.path),prev)
    def test_change_limit_block(self):
        rid=self.demo(); before=self.read(rid)[3]
        pid,status=self.preview(rid,limit="5")
        self.assertEqual(status,"BLOCKED")
        self.assertTrue(all("CHANGE_LIMIT" in x["issues"] for x in self.read(rid)[4][0]["rows"]))
        self.assertEqual(a.apply(self.path,pid),(rid,"BLOCKED"))
        self.assertEqual(self.read(rid)[3],before)
    def test_loss_guard_and_reserve(self):
        rid=self.demo(); lid=self.read(rid)[3][0]["id"]
        a.config(self.path,lid,"10","35","50")
        pid,status=self.preview(rid)
        self.assertEqual(status,"BLOCKED")
        issues=self.read(rid)[4][0]["rows"][0]["issues"]
        self.assertIn("BELOW_MINIMUM",issues)
        self.assertIn("CHANGE_LIMIT",issues)
        pid,status=self.preview(rid,mode="stock",buffer="1")
        self.assertEqual(status,"READY")
        self.assertTrue(all(x["new_stock"]==0 for x in self.read(rid)[4][0]["rows"]))
    def test_stale_after_inventory_change(self):
        rid=self.demo();pid,_=self.preview(rid)
        before=self.read(rid)[3]
        a.set_stock(self.path,rid,"AUTO-DEMO-1","0")
        self.assertEqual(a.apply(self.path,pid),(rid,"STALE"))
        self.assertEqual(self.read(rid)[3],before)
    def test_stale_after_rule_change(self):
        rid=self.demo();pid,_=self.preview(rid)
        lid=self.read(rid)[3][0]["id"]
        a.config(self.path,lid,"11","35","")
        self.assertEqual(a.apply(self.path,pid),(rid,"STALE"))
    def test_other_pending_plan_stale_after_apply(self):
        rid=self.demo()
        p1,_=self.preview(rid);p2,_=self.preview(rid)
        self.assertEqual(a.apply(self.path,p1),(rid,"APPLIED"))
        self.assertEqual(a.apply(self.path,p2),(rid,"STALE"))
    def test_reserved_stock_and_many_quantities(self):
        rid=self.demo()
        for qty,buffer in [(4,1),(9,2),(0,1),(1,2),(25,0)]:
            a.set_stock(self.path,rid,"AUTO-DEMO-1",str(qty))
            pid,status=self.preview(rid,mode="stock",buffer=str(buffer))
            rows=self.read(rid)[4][0]["rows"]
            self.assertEqual(status,"READY")
            self.assertEqual(sum(r["new_stock"] for r in rows),max(0,qty-buffer))
            self.assertLessEqual(abs(rows[0]["new_stock"]-rows[1]["new_stock"]),1)
    def catalog(self,mapper="mapped",same_channel=False):
        core.save_product(self.path,"A","A","","TRY","60","5")
        core.save_offer(self.path,"A",1,mapper,"120","0","15","10","0")
        if same_channel:
            core.save_product(self.path,"B","B","","TRY","10","1")
            core.save_offer(self.path,"B",1,mapper,"50","0","5","5","0")
        else:
            core.add_channel(self.path,"Custom")
            cid=core.read_all(self.path)[1][-1]["id"]
            core.save_offer(self.path,"A",cid,"B-custom","120","0","15","10","0")
        return a.create_catalog(self.path)
    def test_catalog_cost_fee_rate_not_fabricated(self):
        rid=self.catalog()
        _,_,_,listings,_=self.read(rid)
        self.assertTrue(all(x["rate_bps"] is None and x["mock_stock"]==0 for x in listings))
        pid,status=self.preview(rid)
        self.assertEqual(status,"BLOCKED")
        self.assertIn("PRICE_INPUT_UNKNOWN",self.read(rid)[4][0]["rows"][0]["issues"])
        pid,status=self.preview(rid,mode="stock")
        self.assertEqual(status,"READY")
        self.assertEqual(sum(x["new_stock"] for x in self.read(rid)[4][0]["rows"]),5)
        self.assertEqual(a.apply(self.path,pid),(rid,"APPLIED"))
        self.assertEqual(core.read_all(self.path)[0][0]["stock"],5)
        self.assertEqual(core.read_all(self.path)[2][0]["price"],12000)
    def test_stock_only_zero_price_blocked(self):
        core.save_product(self.path,"Z","Zero","","TRY","10","1")
        core.save_offer(self.path,"Z",1,"Z-ext","0","0","0","0","0")
        rid=a.create_catalog(self.path)
        pid,status=self.preview(rid,mode="stock")
        self.assertEqual(status,"BLOCKED")
        self.assertIn("INVALID_PRICE",self.read(rid)[4][0]["rows"][0]["issues"])
    def test_missing_and_duplicate_mapping(self):
        rid=self.catalog(mapper="")
        p,s=self.preview(rid,mode="stock");self.assertEqual(s,"BLOCKED")
        self.assertTrue(any("MAPPING_MISSING" in x["issues"] for x in self.read(rid)[4][0]["rows"]))
        core.save_product(self.path,"B","B","","TRY","5","1")
        core.save_offer(self.path,"A",1,"dupe","120","0","10","10","0")
        core.save_offer(self.path,"B",1,"dupe","50","0","10","10","0")
        rid2=a.create_catalog(self.path)
        p,s=self.preview(rid2,mode="stock");self.assertEqual(s,"BLOCKED")
        self.assertEqual(sum("MAPPING_DUPLICATE" in x["issues"] for x in self.read(rid2)[4][0]["rows"]),2)
    def test_catalog_rules_per_channel(self):
        rid=self.catalog()
        for x in self.read(rid)[3]:
            a.config(self.path,x["id"],"10","20","")
        pid,status=self.preview(rid)
        self.assertEqual(status,"READY")
        self.assertTrue(all(x["contribution"]>=2000 for x in self.read(rid)[4][0]["rows"]))
    def test_floor_exact_integer_rounding(self):
        for rate in [0,1,1000,3333,9500,9999]:
            for least in [0,500,1234]:
                value=a.price_floor(123,rate,450,240,80,least)
                self.assertGreaterEqual(a.contribution(value,123,rate,450,240,80),least)
                if value>123:
                    self.assertLess(a.contribution(value-1,123,rate,450,240,80),least)
    def test_invalid_configuration(self):
        rid=self.demo(); lid=self.read(rid)[3][0]["id"]
        for rate,minimum,target in [("100","1",""),("-1","1",""),("1","-1",""),("1","0","0")]:
            with self.subTest(rate=rate,minimum=minimum,target=target),self.assertRaises(ValueError):
                a.config(self.path,lid,rate,minimum,target)
        for limit in ["-1","101"]:
            with self.assertRaises(ValueError): self.preview(rid,limit=limit)
        with self.assertRaises(ValueError): a.set_stock(self.path,rid,"AUTO-DEMO-1","-1")
    def test_concurrent_apply(self):
        rid=self.demo();pid,_=self.preview(rid)
        with ThreadPoolExecutor(max_workers=2) as pool:
            out=list(pool.map(lambda _:a.apply(self.path,pid)[1],[0,1]))
        self.assertEqual(sorted(out),["APPLIED","DUPLICATE"])
    def test_migration_preserves_all_previous_data(self):
        old=Path(self.tmp.name)/"prior.sqlite3"
        core.init(old);simulation.init(old);finance.init(old)
        imports.import_products(old,"p.csv",(SAMPLES/"products-demo.csv").read_bytes())
        rid=simulation.create_run(old)
        simulation.place_manual(old,rid,1,"P","DEMO-001",1)
        finance.load_demo(old,SAMPLES)
        before=(core.read_all(old),simulation.read(old),finance.report(old,"demo"))
        oldbytes=old.read_bytes()
        dest=Path(self.tmp.name)/"new.sqlite3"
        upgrade.upgrade(old,dest);a.init(dest)
        ar=a.create_demo(dest);p,_=a.preview(dest,ar,"both","0","20");a.apply(dest,p)
        self.assertEqual(before,(core.read_all(dest),simulation.read(dest),finance.report(dest,"demo")))
        self.assertEqual(old.read_bytes(),oldbytes)
if __name__=="__main__":unittest.main()
