import http.client
from pathlib import Path
from urllib.parse import urlencode
import unittest
import core
import simulation
import test_http

class HTTPNewTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    def send_upload(self,filename,contents,token=None):
        boundary="CommerceTestBoundary"
        csrf=self.token if token is None else token
        body=(f'--{boundary}\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n{csrf}\r\n'
              f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+contents+f'\r\n--{boundary}--\r\n'.encode()
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            c.request("POST","/import",body,{"Content-Type":f"multipart/form-data; boundary={boundary}"})
            r=c.getresponse()
            return r.status,r.getheader("Location"),r.read().decode()
        finally: c.close()
    def test_upload_and_sim_workflow(self):
        root=Path(__file__).resolve().parents[1]
        csv=(root/"samples/products-demo.csv").read_bytes()
        self.assertEqual(self.send_upload("demo.csv",csv,"wrong")[0],403)
        self.assertEqual(self.send_upload("demo.csv",csv)[0],303)
        self.assertEqual(self.send_upload("demo.csv",csv)[0],400)
        self.assertEqual(len(core.read_all(self.db)[0]),3)
        self.assertEqual(self.request("POST","/sim_start",{"csrf":self.token})[0],303)
        rid=simulation.read(self.db)[1]
        order=dict(csrf=self.token,run_id=rid,channel_id=1,external_id="P1",sku="DEMO-001",qty=2)
        self.assertEqual(self.request("POST","/sim_order",order)[0],303)
        self.assertEqual(self.request("POST","/sim_order",order)[0],303)
        status,page=self.request("GET",f"/?run={rid}")
        self.assertEqual(status,200)
        self.assertIn("Kalan test stoku",page)
        self.assertIn("P1",page)
        oid=simulation.read(self.db,rid)[3][0]["id"]
        self.assertEqual(self.request("POST","/sim_cancel",dict(csrf=self.token,order_id=oid))[0],303)
        self.assertEqual(self.request("GET","/?run=999")[0],400)
    def test_xlsx_upload(self):
        try: import openpyxl
        except ImportError: self.skipTest("Optional openpyxl not installed")
        root=Path(__file__).resolve().parents[1]
        blob=(root/"samples/products-demo.xlsx").read_bytes()
        self.assertEqual(self.send_upload("demo.xlsx",blob)[0],303)
        self.assertEqual(len(core.read_all(self.db)[0]),3)
    def test_sample_csv_download(self):
        status,body=self.request("GET","/samples/products-demo.csv")
        self.assertEqual(status,200)
        self.assertIn("DEMO-001",body)

if __name__=="__main__":
    unittest.main()
