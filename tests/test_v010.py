import http.client
from html.parser import HTMLParser
from http.server import HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import app, core, demo_data, finance, simulation, publishing, automation, read_workspace

class DemoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.sqlite3"
        demo_data.populate(self.path)
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"ui-test",0,demo=True))
        self.port=self.server.server_port
        self.server.RequestHandlerClass=app.handler_for(self.path,"ui-test",self.port,demo=True)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def req(self,url,fields=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            if fields is None: c.request("GET",url)
            else: c.request("POST",url,urlencode(fields),{"Content-Type":"application/x-www-form-urlencoded"})
            r=c.getresponse()
            return r.status,r.getheader("Location"),r.read().decode("utf-8"),r.getheader("Content-Security-Policy")
        finally: c.close()

    def test_all_screens_and_navigation(self):
        for key,url in (("overview","/"),("catalog","/?view=catalog"),
                ("simulation","/?view=simulation"),("finance","/?view=finance"),
                ("automation","/?view=automation"),("adapters","/?view=adapters"),
                ("reads","/reads"),("publishing","/publishing")):
            with self.subTest(key=key):
                status,_,html,policy=self.req(url)
                self.assertEqual(status,200)
                self.assertIn("DEMO • Geçici veriler",html)
                self.assertIn("aria-current=\"page\"",html)
                self.assertEqual(html.count('aria-current="page"'),1)
                self.assertIn("default-src 'none'",policy)
                self.assertEqual(html.count("<script"),1)
                self.assertIn('<script src="/assets/workspace.js" defer></script>',html)
                self.assertNotIn("<script>",html)
                if url.startswith("/?") or url=="/":
                    self.assertIn(f'id="{key}-view">',html)
                    self.assertEqual(html.count('class="view"'),6)
                    self.assertEqual(html.count('-view" hidden'),5)

    def test_populated_data_and_distinct_storage(self):
        products,channels,offers=core.read_all(self.path)
        self.assertEqual((len(products),len(channels),len(offers)),(8,6,16))
        self.assertEqual(len(simulation.read(self.path)[3]),3)
        self.assertEqual(len(finance.report(self.path,"demo")["orders"]),4)
        self.assertEqual(len(finance.report(self.path,"local")["orders"]),0)
        pub=publishing.read(self.path)
        self.assertEqual(sum(x["listed"] for x in pub["state"]["listings"]),12)
        self.assertTrue(automation.read(self.path)[4])
        for c in channels:
            self.assertTrue(read_workspace.read(self.path,"demo",c["id"])["products"])
        normal=Path(self.tmp.name)/"normal.sqlite3"
        core.init(normal)
        before=normal.read_bytes()
        with self.assertRaises(ValueError): demo_data.populate(normal)
        self.assertEqual(normal.read_bytes(),before)
        self.assertEqual(len(core.read_all(normal)[0]),0)

    def test_catalog_search_and_edit(self):
        status,_,html,_=self.req("/?view=catalog&q="+urlencode({"q":"ŞARJ"}).split("=",1)[1])
        self.assertEqual(status,200)
        self.assertIn("1 / 8 ürün gösteriliyor",html)
        status,_,html,_=self.req("/?view=catalog&edit=DEMO-002")
        self.assertEqual(status,200)
        self.assertIn('name="sku" readonly type="text" value="DEMO-002"',html)
        self.assertIn('value="49,90"',html)
        status,location,_,_=self.req("/product",dict(csrf="ui-test",sku="DEMO-002",name="Yeni demo adı",barcode="0000000000002",currency="TRY",cost="49.90",stock="3"))
        self.assertEqual(status,303)
        self.assertIn("view=catalog",location)
        self.assertEqual(next(x["stock"] for x in core.read_all(self.path)[0] if x["sku"]=="DEMO-002"),3)

    def test_order_in_browser_route(self):
        _,rid,_,_=simulation.read(self.path)
        status,location,_,_=self.req("/sim_order",dict(csrf="ui-test",run_id=rid,channel_id=1,external_id="MORE",sku="DEMO-006",qty=1))
        self.assertEqual(status,303)
        self.assertIn("#simulation",location)
        page=self.req(location.split("#")[0])
        self.assertEqual(page[0],200)
        self.assertIn('id="simulation-view">',page[2])
        self.assertIn("MORE",page[2])
        self.assertEqual(next(x["stock"] for x in core.read_all(self.path)[0] if x["sku"]=="DEMO-006"),24)

    def test_query_escaping_and_error(self):
        status,_,html,_=self.req("/?view=catalog&q=%3Cscript%3E")
        self.assertEqual(status,200)
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertEqual(self.req("/?view=catalog&edit=not-found")[0],400)
        self.assertEqual(self.req("/product",dict(csrf="wrong"))[0],403)

class DemoLaunchTests(unittest.TestCase):
    def test_cli_demo_uses_temporary_database_and_cleans_up(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        import io
        called=[]
        def fake_serve(path,port,demo):
            called.append(Path(path))
            self.assertTrue(demo)
            self.assertEqual(port,8766)
            self.assertTrue(Path(path).is_file())
            self.assertEqual(len(core.read_all(path)[0]),8)
        with patch("sys.argv",["app.py","--demo","--port","8766"]),patch("app.serve",side_effect=fake_serve),redirect_stdout(io.StringIO()):
            app.main()
        self.assertEqual(len(called),1)
        self.assertFalse(called[0].exists())

    def test_cli_demo_rejects_real_db_argument(self):
        from unittest.mock import patch
        from contextlib import redirect_stderr
        import io
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"real.sqlite3"
            core.init(path)
            before=path.read_bytes()
            with patch("sys.argv",["app.py","--demo","--db",str(path)]),patch("app.serve") as serve,redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): app.main()
                serve.assert_not_called()
            self.assertEqual(path.read_bytes(),before)
