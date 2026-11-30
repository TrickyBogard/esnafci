import http.client
import unittest
from pathlib import Path
import finance
import test_http
import test_http_v02

class FinanceHTTP(unittest.TestCase):
    setUp=test_http.HTTPTests.setUp
    tearDown=test_http.HTTPTests.tearDown
    request=test_http.HTTPTests.request
    def upload(self,kind,data):
        body=(f'--FINtest\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n{self.token}\r\n'
              '--FINtest\r\nContent-Disposition: form-data; name="file"; filename="data.csv"\r\nContent-Type: text/csv\r\n\r\n').encode()+data+b'\r\n--FINtest--\r\n'
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            c.request("POST",f"/finance_import/{kind}",body,{"Content-Type":"multipart/form-data; boundary=FINtest"})
            r=c.getresponse()
            return r.status,r.getheader("Location"),r.read().decode("utf-8")
        finally: c.close()
    def test_demo_panel(self):
        self.assertEqual(self.request("POST","/finance_demo",{"csrf":self.token})[0],303)
        code,body=self.request("GET","/?finance=demo")
        self.assertEqual(code,200)
        self.assertIn("45,10 TRY",body)
        self.assertIn("-3,00 TRY",body)
        self.assertIn("İade: maliyet incele",body)
        code,body=self.request("GET","/?finance=local")
        self.assertEqual(code,200)
        self.assertNotIn("45,10 TRY",body)
    def test_local_import_and_template(self):
        code,body=self.request("GET","/samples/finance-orders-template.csv")
        self.assertEqual(code,200)
        self.assertEqual(body.strip(),",".join(finance.HEADERS["orders"]))
        blob=b"channel,order_id,line_id,order_date,sku,quantity,currency,gross,seller_discount,unit_cost\nTrendyol,L-1,1,2026-11-28,S,1,TRY,60,0,40\n"
        self.assertEqual(self.upload("orders",blob)[0],303)
        self.assertIn("L-1",self.request("GET","/?finance=local")[1])
        self.assertNotIn("L-1",self.request("GET","/?finance=demo")[1])
    def test_invalid_dataset_and_import_type(self):
        self.assertEqual(self.request("GET","/?finance=bogus")[0],400)
        self.assertEqual(self.upload("unknown",b"bad")[0],400)
        self.assertEqual(self.request("POST","/finance_demo",{"csrf":"no"})[0],403)
if __name__=="__main__": unittest.main()
