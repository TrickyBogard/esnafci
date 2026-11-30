"""Local gate, private storage and compact operations UI regression checks."""
import contextlib
import http.client
from http.server import HTTPServer
from pathlib import Path
import io
import os
import stat
import tempfile
import threading
import unittest
from urllib.parse import urlencode
from unittest.mock import patch
import app, core, dashboard_ui, demo_data, local_access

class PrivateDB(unittest.TestCase):
    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_new_database_and_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"data"/"commerce.sqlite3"
            old=os.umask(0o022)
            try:core.init(path)
            finally:os.umask(old)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode),0o700)
    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_existing_file_hardened_without_rewriting_data_or_custom_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"commerce.sqlite3"
            core.init(path)
            path.chmod(0o644)
            path.parent.chmod(0o755)
            before=path.read_bytes()
            core.init(path)
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode),0o755)
            core.private_default_dir(path.parent)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode),0o700)
    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_reject_file_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            original=Path(tmp)/"original"
            core.init(original)
            original.chmod(0o644)
            for symlink in (True,False):
                link=Path(tmp)/"link"
                if symlink:link.symlink_to(original)
                else:os.link(original,link)
                with self.assertRaises(OSError):core.init(link)
                link.unlink()
                self.assertEqual(stat.S_IMODE(original.stat().st_mode),0o644)

class LocalSessions(unittest.TestCase):
    def test_session_expiry_limit_and_revocation(self):
        now=[0]
        access=local_access.LocalAccess(lambda:now[0])
        for _ in range(5): self.assertEqual(access.login("yanlış")[1],403)
        self.assertEqual(access.login(access.code)[1],429)
        now[0]=61
        token,status=access.login(access.code)
        self.assertEqual(status,303)
        self.assertTrue(access.valid(token))
        now[0]+=local_access.IDLE_SECONDS
        self.assertFalse(access.valid(token))
        token,status=access.login(access.code)
        access.revoke(token)
        self.assertFalse(access.valid(token))
        self.assertFalse(local_access.LocalAccess().valid(token))
    def test_bounded_sessions(self):
        access=local_access.LocalAccess()
        tokens=[access.login(access.code)[0] for _ in range(local_access.MAX_SESSIONS+1)]
        self.assertFalse(access.valid(tokens[0]))
        self.assertTrue(access.valid(tokens[-1]))

class AccessHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db.sqlite3"
        demo_data.populate(self.path)
        self.access=local_access.LocalAccess()
        self.server=HTTPServer(("127.0.0.1",0),app.handler_for(self.path,"csrf",0,access=self.access))
        self.port=self.server.server_port
        self.server.RequestHandlerClass=app.handler_for(self.path,"csrf",self.port,access=self.access)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
    def req(self,path,fields=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        h=dict(headers or {})
        try:
            if fields is None:conn.request("GET",path,headers=h)
            else:
                h["Content-Type"]="application/x-www-form-urlencoded"
                conn.request("POST",path,urlencode(fields),headers=h)
            r=conn.getresponse()
            return r.status,dict(r.getheaders()),r.read()
        finally:conn.close()
    def login(self):
        code,h,body=self.req("/login",dict(csrf="csrf",code=self.access.code))
        self.assertEqual(code,303)
        self.assertIn("HttpOnly",h["Set-Cookie"])
        self.assertIn("SameSite=Strict",h["Set-Cookie"])
        self.assertNotIn(self.access.code.encode(),body)
        return {"Cookie":h["Set-Cookie"].split(";",1)[0]}
    def test_gate_covers_all_data_paths_and_writes(self):
        for path in ("/","/?view=catalog","/help","/publishing","/publishing/config?run=1","/reads","/samples/products-demo.csv"):
            status,h,body=self.req(path)
            self.assertEqual(status,401)
            self.assertNotIn(b"DEMO-002",body)
            self.assertNotIn(self.access.code.encode(),body)
            self.assertEqual(h["Cache-Control"],"no-store")
        before=self.path.read_bytes()
        for path in ("/product","/pub_demo","/read_demo","/sim_start","/import","/logout"):
            self.assertEqual(self.req(path,dict(csrf="csrf"))[0],403)
        self.assertEqual(self.path.read_bytes(),before)
    def test_login_protected_routes_and_lock(self):
        self.assertEqual(self.req("/login",dict(csrf="wrong",code=self.access.code))[0],403)
        self.assertEqual(self.req("/login",dict(csrf="csrf",code=self.access.code),{"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.req("/login",dict(csrf="csrf",code="wrong"))[0],403)
        self.assertEqual(self.req("/login",dict(csrf="csrf",code=self.access.code),{"Host":"evil.example"})[0],403)
        h=self.login()
        for path in ("/","/?view=catalog","/help","/publishing","/reads"):
            status,_,body=self.req(path,headers=h)
            self.assertEqual(status,200)
            self.assertIn(b'action="/logout"',body)
        self.assertEqual(self.req("/product",dict(csrf="wrong"),h)[0],403)
        status,headers,_=self.req("/logout",dict(csrf="csrf"),h)
        self.assertEqual(status,303)
        self.assertIn("Max-Age=0",headers["Set-Cookie"])
        self.assertEqual(self.req("/",headers=h)[0],401)
    def test_bad_login_body_never_renders_catalog(self):
        status,_,body=self.req("/login",dict(csrf="csrf",code="no",extra="bad"))
        self.assertEqual(status,400)
        self.assertNotIn(b"DEMO-002",body)
    def test_sensitive_query_not_logged(self):
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.req("/?secret=TEST_PRIVATE_VALUE")
        self.assertNotIn("TEST_PRIVATE_VALUE",stderr.getvalue())
    def test_operations_surface_uses_actual_demo_rows(self):
        h=self.login()
        body=self.req("/",headers=h)[2].decode()
        for needle in ('class="ops-summary"','İşlem merkezi','Düşük stok','Okuma adaptörü','Dosya köprüsü','Canlı mağaza bağlantısı doğrulanmadı','Toplu listeleme ve kuyruk'):
            self.assertIn(needle,body)
        self.assertNotIn('linear-gradient(',body)
        body=self.req("/?view=catalog&edit=DEMO-002",headers=h)[2].decode()
        self.assertIn('class="catalog-workspace has-selection"',body)
        self.assertIn('class="num"',body)

class ServeWiring(unittest.TestCase):
    def test_normal_mode_gates_and_demo_is_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"example.sqlite3"
            core.init(path)
            for demo in (True,False):
                with patch("app.handler_for") as handler,patch("app.HTTPServer") as server,contextlib.redirect_stdout(io.StringIO()):
                    app.serve(path,8766,demo)
                    self.assertEqual(server.call_args.args[0],("127.0.0.1",8766))
                    self.assertEqual(handler.call_args.kwargs["demo"],demo)
                    self.assertEqual(handler.call_args.kwargs["access"] is None,demo)
