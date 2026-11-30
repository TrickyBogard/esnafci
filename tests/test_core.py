import tempfile
import unittest
from pathlib import Path
import core

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.db)
    def tearDown(self):
        self.tmp.cleanup()
    def product(self,sku="A",cur="TRY"):
        core.save_product(self.db,sku,"Generic product","",cur,"120,50","5")
    def offer(self,sku="A",channel=1,discount="10"):
        core.save_offer(self.db,sku,channel,"external","200",discount,"20","12.50","2")
    def test_initial_and_custom_channels(self):
        self.assertEqual(len(core.read_all(self.db)[1]),6)
        core.add_channel(self.db,"New store")
        core.init(self.db)
        self.assertEqual(len(core.read_all(self.db)[1]),7)
        with self.assertRaises(ValueError): core.add_channel(self.db,"new store")
    def test_amount_exact(self):
        self.assertEqual(core.amount("0,29"),29)
        self.assertEqual(core.amount("123.40"),12340)
        for wrong in ("-1","NaN","0.001","1e4","","1.000,00"):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError): core.amount(wrong)
    def test_contribution(self):
        self.product()
        self.offer()
        self.assertEqual(core.read_all(self.db)[2][0]["contribution"],3500)
    def test_stock_update(self):
        self.product()
        self.product("B")
        core.save_product(self.db,"A","Updated","","TRY","2","3")
        self.assertEqual({p["sku"]:p["stock"] for p in core.read_all(self.db)[0]},{"A":3,"B":5})
    def test_negative_stock(self):
        with self.assertRaises(ValueError):
            core.save_product(self.db,"A","N","","TRY","1","-1")
        self.assertEqual(core.read_all(self.db)[0],[])
    def test_invalid_offer_keeps_previous(self):
        self.product()
        self.offer()
        before=core.read_all(self.db)[2]
        with self.assertRaises(ValueError): self.offer(discount="200.01")
        self.assertEqual(core.read_all(self.db)[2],before)
    def test_unknown_product_channel(self):
        with self.assertRaises(ValueError): self.offer()
        self.product()
        with self.assertRaises(ValueError): self.offer(channel=999)
    def test_offer_scope(self):
        self.product()
        self.offer(channel=1)
        self.offer(channel=2)
        self.offer(channel=1,discount="15")
        offers=core.read_all(self.db)[2]
        self.assertEqual(len(offers),2)
        self.assertEqual({o["channel_id"]:o["discount"] for o in offers},{1:1500,2:1000})
    def test_currency_no_relabel(self):
        self.product()
        self.offer()
        with self.assertRaises(ValueError): self.product(cur="EUR")
        self.assertEqual(core.read_all(self.db)[0][0]["currency"],"TRY")
    def test_currency_generic(self):
        self.product("EU","EUR")
        self.offer("EU")
        self.assertEqual(core.read_all(self.db)[2][0]["currency"],"EUR")
    def test_negative_contribution(self):
        self.assertEqual(core.contribution(10000,5000,0,100,0,0),-5100)

if __name__=="__main__":
    unittest.main()
