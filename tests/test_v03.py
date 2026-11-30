import csv
import io
import tempfile
import unittest
from pathlib import Path
import core
import finance
import simulation
import imports
import upgrade

SAMPLES=Path(__file__).resolve().parents[1]/"samples"
def data(kind,*rows):
    f=io.StringIO(newline="")
    w=csv.writer(f); w.writerow(finance.HEADERS[kind]); w.writerows(rows)
    return f.getvalue().encode()
def order(oid="A",lid="1",cur="TRY",cost="49.90",gross="150",discount="10",channel="Trendyol",when="2026-11-20"):
    return (channel,oid,lid,when,"SKU",1,cur,gross,discount,cost)
def event(eid="E1",oid="A",pid="P",cur="TRY",kind="SALE_CREDIT",amount="140",channel="Trendyol"):
    return (channel,eid,"2026-11-20",cur,oid,pid,kind,amount)
def payout(pid="P",cur="TRY",amount="140",channel="Trendyol"):
    return (channel,pid,"2026-11-25",cur,amount)

class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.path); simulation.init(self.path); finance.init(self.path)
    def tearDown(self): self.tmp.cleanup()
    def load(self,kind,*rows):
        return finance.import_file(self.path,kind,"x.csv",data(kind,*rows))
    def report(self,dataset="local"): return finance.report(self.path,dataset)
    def test_demo_values_exact_and_separate(self):
        self.assertEqual(finance.load_demo(self.path,SAMPLES),(16,0))
        r=self.report("demo")
        self.assertEqual({o["order_ref"]:o["contribution"] for o in r["orders"]},{"DEMO-TR-001":4510,"DEMO-HB-001":2150,"DEMO-AM-001":None,"DEMO-RETURN-001":None})
        self.assertEqual({p["payout_ref"]:p["difference"] for p in r["payouts"]},{"PAY-TR-001":0,"PAY-HB-001":-300})
        self.assertEqual(finance.load_demo(self.path,SAMPLES),(0,16))
        self.assertEqual(self.report()["orders"],[])
        self.load("orders",order("DEMO-TR-001"))
        self.assertEqual(len(self.report()["orders"]),1)
        self.assertEqual(self.report("demo"),r)
    def test_order_multiline_historical_cost(self):
        self.load("orders",order(),order(lid="2",cost="20",gross="30",discount="0"))
        self.load("transactions",event(amount="170"),event("E2",kind="COMMISSION",amount="-20"))
        r=self.report()["orders"][0]
        self.assertEqual((r["gross"],r["expected"],r["cost"],r["recorded_net"],r["contribution"]),(18000,17000,6990,15000,8010))
    def test_repeated_every_type(self):
        for kind,row in [("orders",order()),("transactions",event()),("payouts",payout())]:
            self.assertEqual(self.load(kind,row),(1,0))
            self.assertEqual(self.load(kind,row),(0,1))
        r=self.report()
        self.assertEqual((len(r["orders"]),len(r["events"]),len(r["payouts"])),(1,1,1))
    def test_conflicting_event_atomic(self):
        self.load("transactions",event())
        before=self.report()
        with self.assertRaises(ValueError):
            self.load("transactions",event("E2",kind="COMMISSION",amount="-3"),event(amount="123"))
        self.assertEqual(self.report(),before)
    def test_order_header_conflict_atomic(self):
        self.load("orders",order())
        before=self.report()
        with self.assertRaises(ValueError):
            self.load("orders",order("B"),order(lid="2",cur="EUR"))
        self.assertEqual(self.report(),before)
    def test_same_order_id_different_channels(self):
        self.load("orders",order(),order(channel="Amazon"))
        self.load("transactions",event(channel="Amazon"))
        r={x["channel"]:x for x in self.report()["orders"]}
        self.assertIsNone(r["Trendyol"]["contribution"])
        self.assertEqual(r["Amazon"]["contribution"],9010)
    def test_missing_cost_and_refund_never_assumed(self):
        self.load("orders",order(cost=""),order("B"))
        self.load("transactions",event(),event("E2",oid="B"),event("E3",oid="B",kind="REFUND",amount="-30"))
        r={o["order_ref"]:o for o in self.report()["orders"]}
        self.assertEqual(r["A"]["state"],"COST_UNKNOWN")
        self.assertEqual(r["B"]["state"],"REFUND_REVIEW")
        self.assertTrue(all(o["contribution"] is None for o in r.values()))
    def test_unmatched_order_and_later_match(self):
        self.load("transactions",event())
        self.assertEqual(self.report()["events"][0]["order_link"],"UNMATCHED")
        self.load("orders",order())
        self.assertEqual(self.report()["events"][0]["order_link"],"MATCHED")
    def test_cross_currency_conflict_and_separation(self):
        self.load("orders",order())
        self.load("transactions",event(),event("E2",cur="EUR",kind="COMMISSION",amount="-1"))
        self.load("payouts",payout())
        r=self.report()
        self.assertEqual(r["orders"][0]["state"],"CURRENCY_REVIEW")
        self.assertIsNone(r["orders"][0]["contribution"])
        self.assertEqual(r["payouts"][0]["state"],"CURRENCY_REVIEW")
        self.assertEqual({g["currency"] for g in r["groups"]},{"TRY","EUR"})
    def test_missing_and_mismatched_sale_credits(self):
        self.load("orders",order(),order("B"))
        self.load("transactions",event(kind="COMMISSION",amount="-1"),event("E2",oid="B",amount="139"))
        r=self.report()["orders"]
        self.assertTrue(all(o["state"]=="CREDIT_REVIEW" and o["contribution"] is None for o in r))
    def test_payout_not_double_subtracted(self):
        self.load("orders",order())
        self.load("transactions",event())
        self.load("payouts",payout())
        r=self.report()
        self.assertEqual(r["orders"][0]["recorded_net"],14000)
        self.assertEqual(r["orders"][0]["contribution"],9010)
        self.assertEqual(r["payouts"][0]["difference"],0)
    def test_unallocated_fee_payout_matches(self):
        self.load("orders",order())
        self.load("transactions",event(),event("E2",oid="",kind="SERVICE",amount="-4"))
        self.load("payouts",payout(amount="136"))
        r=self.report()
        self.assertEqual(r["payouts"][0]["difference"],0)
        self.assertEqual(r["orders"][0]["recorded_net"],14000)
        self.assertTrue(any(x["order_link"]=="UNALLOCATED" for x in r["events"]))
    def test_payout_without_transactions_unknown(self):
        self.load("payouts",payout())
        self.assertIsNone(self.report()["payouts"][0]["difference"])
    def test_invalid_amount_sign_date_and_missing_channel(self):
        for kind,row in [("transactions",event(kind="SHIPPING",amount="1")),("transactions",event(amount="-5")),("orders",order(when="2026-02-30")),("orders",order(channel="not-registered")),("orders",order(discount="999")),("payouts",payout(amount="-2"))]:
            with self.subTest(kind=kind,row=row),self.assertRaises(ValueError):
                self.load(kind,row)
        self.assertEqual(self.report()["groups"],[])
    def test_v02_data_untouched_and_migration(self):
        old=Path(self.tmp.name)/"old.sqlite3"
        core.init(old);simulation.init(old)
        imports.import_products(old,"demo.csv",(SAMPLES/"products-demo.csv").read_bytes())
        run=simulation.create_run(old)
        simulation.place_manual(old,run,1,"Q","DEMO-001",1)
        actual=core.read_all(old);sim=simulation.read(old)
        before=old.read_bytes()
        target=Path(self.tmp.name)/"v03.sqlite3"
        upgrade.upgrade(old,target);finance.init(target)
        finance.load_demo(target,SAMPLES)
        self.assertEqual(core.read_all(target),actual)
        self.assertEqual(simulation.read(target),sim)
        self.assertEqual(old.read_bytes(),before)
    def test_custom_channel_supported(self):
        core.add_channel(self.path,"New Vendor")
        self.load("orders",order(channel="New Vendor"))
        self.load("transactions",event(channel="New Vendor"))
        self.assertEqual(self.report()["orders"][0]["contribution"],9010)

if __name__=="__main__": unittest.main()
