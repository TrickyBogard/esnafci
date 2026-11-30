import http.client
from http.server import HTTPServer
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app
import core

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/"test.sqlite3"
        core.init(self.db)
        self.token=secrets.token_urlsafe(32)
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.db,self.token,0))
        self.port=self.server.server_port
        self.server.RequestHandlerClass=app.handler_for(self.db,self.token,self.port)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.tmp.cleanup()
    def request(self,method,path,fields=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            h=dict(headers or {})
            body=None
            if fields is not None:
                body=urlencode(fields)
                h["Content-Type"]="application/x-www-form-urlencoded"
            c.request(method,path,body,h)
            r=c.getresponse()
            return r.status,r.read().decode("utf-8")
        finally:
            c.close()
    def test_full_workflow(self):
        s,p=self.request("GET","/")
        self.assertEqual(s,200)
        self.assertIn("Trendyol",p)
        self.assertNotIn("Örnek ürün",p)
        self.assertEqual(self.request("POST","/product",dict(csrf=self.token,sku="S1",name="A <b>ürün</b>",barcode="",currency="TRY",cost="90",stock="7"))[0],303)
        self.assertEqual(self.request("POST","/channel",dict(csrf=self.token,name="Yeni kanal"))[0],303)
        channel=core.read_all(self.db)[1][-1]["id"]
        self.assertEqual(self.request("POST","/offer",dict(csrf=self.token,sku="S1",channel_id=channel,channel_sku="ext1",price="150",discount="5",commission="15",shipping="10",other="5"))[0],303)
        s,p=self.request("GET","/")
        self.assertEqual(s,200)
        self.assertIn("25,00 TRY",p)
        self.assertIn("A &lt;b&gt;ürün&lt;/b&gt;",p)
        self.assertNotIn("A <b>ürün</b>",p)
        self.assertIn("Yeni kanal",p)
    def test_csrf_and_origin_and_host(self):
        self.assertEqual(self.request("POST","/channel",dict(csrf="bad",name="bad"))[0],403)
        self.assertEqual(self.request("POST","/channel",dict(csrf=self.token,name="bad"),{"Origin":"https://bad.invalid"})[0],403)
        self.assertEqual(self.request("GET","/",headers={"Host":"bad.invalid"})[0],403)
        self.assertEqual(len(core.read_all(self.db)[1]),6)
    def test_invalid_value_rejected(self):
        s,p=self.request("POST","/product",dict(csrf=self.token,sku="S",name="A",barcode="",currency="TRY",cost="NaN",stock="1"))
        self.assertEqual(s,400)
        self.assertEqual(core.read_all(self.db)[0],[])

if __name__=="__main__":
    unittest.main()
