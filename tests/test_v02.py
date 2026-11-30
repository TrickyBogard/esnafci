import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import core
import imports
import simulation
import upgrade

SAMPLES=Path(__file__).resolve().parents[1]/"samples"
HEADER=b"sku,name,barcode,currency,cost,stock\n"

class NewFeatures(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.path)
        simulation.init(self.path)
    def tearDown(self):
        self.tmp.cleanup()
    def demo(self):
        return imports.import_products(self.path,"test.csv",(SAMPLES/"products-demo.csv").read_bytes())
    def start(self):
        self.demo()
        return simulation.create_run(self.path)
    def test_csv_bom_semicolon(self):
        self.assertEqual(self.demo(),3)
        items=core.read_all(self.path)[0]
        self.assertEqual({p["sku"]:p["barcode"] for p in items}["DEMO-001"],"0000000000001")
        self.assertEqual({p["sku"]:p["cost"] for p in items}["DEMO-001"],6550)
    def test_csv_comma(self):
        self.assertEqual(imports.import_products(self.path,"p.csv",HEADER+b'X,"Tea, large",0001,EUR,1.23,4\n'),1)
        self.assertEqual(core.read_all(self.path)[0][0]["cost"],123)
    def test_invalid_row_rolls_back(self):
        with self.assertRaises(ValueError):
            imports.import_products(self.path,"p.csv",HEADER+b"A,A,001,TRY,1,2\nB,B,002,TRY,2,-1\n")
        self.assertEqual(core.read_all(self.path)[0],[])
    def test_existing_sku_never_overwritten(self):
        core.save_product(self.path,"A","Existing","001","TRY","2","3")
        before=core.read_all(self.path)
        with self.assertRaises(ValueError):
            imports.import_products(self.path,"p.csv",HEADER+b"B,B,002,TRY,1,2\nA,Oops,001,TRY,2,9\n")
        self.assertEqual(core.read_all(self.path),before)
    def test_duplicate_in_file(self):
        with self.assertRaises(ValueError):
            imports.import_products(self.path,"p.csv",HEADER+b"A,A,001,TRY,1,2\nA,B,002,TRY,2,1\n")
        self.assertEqual(core.read_all(self.path)[0],[])
    def test_wrong_headers(self):
        with self.assertRaises(ValueError): imports.parse("oops.csv",b"sku,title,stock\nA,A,2\n")
    def test_xlsx_example_matches_csv(self):
        try: import openpyxl
        except ImportError: self.skipTest("Optional openpyxl not installed")
        csv_rows=imports.parse("a.csv",(SAMPLES/"products-demo.csv").read_bytes())
        excel_rows=imports.parse("a.xlsx",(SAMPLES/"products-demo.xlsx").read_bytes())
        self.assertEqual(csv_rows,excel_rows)
    def test_xlsx_formula_and_numeric_code_rejected(self):
        try: import openpyxl
        except ImportError: self.skipTest("Optional openpyxl not installed")
        for row in [("X","X","001","TRY","=1+2",1),(123,"X","001","TRY",2,1),("A","X",123,"TRY",2,1)]:
            with self.subTest(row=row):
                book=openpyxl.Workbook()
                ws=book.active; ws.append(imports.HEADERS); ws.append(row)
                buf=io.BytesIO(); book.save(buf); book.close()
                with self.assertRaises(ValueError): imports.parse("a.xlsx",buf.getvalue())
    def test_sim_no_product_no_run(self):
        with self.assertRaises(ValueError): simulation.create_run(self.path)
    def test_sim_duplicate_conflict_cancel(self):
        r=self.start(); before=core.read_all(self.path)
        oid,status=simulation.place_manual(self.path,r,1,"Q","DEMO-001",2)
        self.assertEqual(status,"ACCEPTED")
        self.assertEqual(simulation.place_manual(self.path,r,1,"Q","DEMO-001",2),(oid,"DUPLICATE"))
        with self.assertRaises(ValueError): simulation.place_manual(self.path,r,1,"Q","DEMO-001",3)
        bysku=lambda:{x["sku"]:x["available"] for x in simulation.read(self.path,r)[2]}
        self.assertEqual(bysku()["DEMO-001"],3)
        self.assertEqual(simulation.cancel(self.path,oid),"CANCELLED")
        self.assertEqual(simulation.cancel(self.path,oid),"DUPLICATE")
        self.assertEqual(simulation.place_manual(self.path,r,1,"Q","DEMO-001",2),(oid,"DUPLICATE"))
        self.assertEqual(bysku()["DEMO-001"],5)
        self.assertEqual(core.read_all(self.path),before)
    def test_shared_inventory_no_overselling(self):
        r=self.start()
        gate=threading.Barrier(2)
        def attempt(c):
            gate.wait()
            try: return simulation.place_manual(self.path,r,c,"A","DEMO-002",1)[1]
            except ValueError: return "REJECTED"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt,[1,2])),["ACCEPTED","REJECTED"])
        self.assertEqual({x["sku"]:x["available"] for x in simulation.read(self.path,r)[2]}["DEMO-002"],0)
        self.assertEqual({x["sku"]:x["stock"] for x in core.read_all(self.path)[0]}["DEMO-002"],1)
    def test_sim_new_custom_channel(self):
        r=self.start()
        core.add_channel(self.path,"Other Store")
        cid=core.read_all(self.path)[1][-1]["id"]
        self.assertEqual(simulation.place_manual(self.path,r,cid,"A","DEMO-003",1)[1],"ACCEPTED")
    def test_new_session_preserves_old(self):
        r=self.start()
        simulation.place_manual(self.path,r,1,"A","DEMO-001",2)
        r2=simulation.create_run(self.path)
        self.assertNotEqual(r,r2)
        self.assertEqual(len(simulation.read(self.path,r)[3]),1)
        self.assertEqual(len(simulation.read(self.path,r2)[3]),0)
    def test_trendyol_multiline_repeat_snapshot(self):
        r=self.start()
        payload=json.loads((SAMPLES/"trendyol-created-demo.json").read_text())
        core.save_product(self.path,"DEMO-001","Renamed","999","TRY","10","20")
        first=simulation.place_trendyol_fixture(self.path,r,payload)
        self.assertEqual(first[1],"ACCEPTED")
        self.assertEqual(simulation.place_trendyol_fixture(self.path,r,payload),(first[0],"DUPLICATE"))
        self.assertEqual({x["sku"]:x["available"] for x in simulation.read(self.path,r)[2]},{"DEMO-001":3,"DEMO-002":0,"DEMO-003":4})
        self.assertEqual({x["sku"]:x["stock"] for x in core.read_all(self.path)[0]}["DEMO-001"],20)
    def test_trendyol_shortage_atomic(self):
        r=self.start()
        payload=json.loads((SAMPLES/"trendyol-created-demo.json").read_text())
        payload["content"][0]["lines"][1]["quantity"]=2
        before=simulation.read(self.path,r)
        with self.assertRaises(ValueError): simulation.place_trendyol_fixture(self.path,r,payload)
        self.assertEqual(simulation.read(self.path,r),before)
    def test_trendyol_unsupported_status(self):
        r=self.start()
        payload=json.loads((SAMPLES/"trendyol-created-demo.json").read_text())
        payload["content"][0]["status"]="Cancelled"
        with self.assertRaises(ValueError): simulation.place_trendyol_fixture(self.path,r,payload)
    def test_trendyol_ambiguous_barcode(self):
        self.demo()
        core.save_product(self.path,"D","duplicate","0000000000001","TRY","1","1")
        r=simulation.create_run(self.path)
        payload=json.loads((SAMPLES/"trendyol-created-demo.json").read_text())
        with self.assertRaises(ValueError): simulation.place_trendyol_fixture(self.path,r,payload)
    def test_upgrade_does_not_mutate_original(self):
        # Construct the actual v0.1 schema, without any sim tables.
        old=Path(self.tmp.name)/"old.sqlite3"
        core.init(old)
        core.save_product(old,"OLD","Original","00001","TRY","10","2")
        core.save_offer(old,"OLD",1,"ext","30","2","3","4","0")
        old_bytes=old.read_bytes(); original=core.read_all(old)
        target=Path(self.tmp.name)/"new.sqlite3"
        upgrade.upgrade(old,target)
        simulation.init(target)
        self.assertEqual(core.read_all(target),original)
        self.assertEqual(old.read_bytes(),old_bytes)
        with self.assertRaises(FileExistsError): upgrade.upgrade(old,target)

if __name__=="__main__":
    unittest.main()
