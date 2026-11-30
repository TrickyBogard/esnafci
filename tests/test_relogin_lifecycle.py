"""Real loopback authentication lifecycle; old tabs/codes/cookies fail closed."""
import contextlib
import http.client
import re
import tempfile
import threading
from pathlib import Path
import unittest
from urllib.parse import urlencode
from unittest.mock import patch

import app
import core
import local_access


class ReloginLifecycle(unittest.TestCase):
    def test_restart_rejects_old_credentials_and_returns_fresh_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "data.sqlite3"
            core.init(db)
            core.save_product(db, "LOCAL-RELOGIN", "Existing product", "", "TRY", "9.00", "4")

            @contextlib.contextmanager
            def running(access, csrf, port=0):
                server = app.HTTPServer(("127.0.0.1", port), app.handler_for(db, csrf, port, access=access))
                actual = server.server_port
                server.RequestHandlerClass = app.handler_for(db, csrf, actual, access=access)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    yield actual
                finally:
                    server.shutdown()
                    thread.join(timeout=10)
                    server.server_close()
                    self.assertFalse(thread.is_alive())

            def req(port, route="/", fields=None, cookie=None):
                h = {}
                if cookie:
                    h["Cookie"] = cookie
                if fields is not None:
                    h.update({"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/x-www-form-urlencoded"})
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    c.request("POST" if fields is not None else "GET", route, urlencode(fields) if fields is not None else None, h)
                    r = c.getresponse()
                    return r.status, dict(r.getheaders()), r.read()
                finally:
                    c.close()

            first = local_access.LocalAccess()
            with running(first, "first-csrf") as port:
                status, h, _ = req(port, "/login", {"csrf": "first-csrf", "code": first.code})
                self.assertEqual(status, 303)
                old_cookie = h["Set-Cookie"].split(";", 1)[0]
                self.assertEqual(req(port, "/?view=catalog", cookie=old_cookie)[0], 200)
                # An overlapping Esnafci listener must never be admitted.
                with self.assertRaises(OSError):
                    app.HTTPServer(("127.0.0.1", port), app.handler_for(db, "other", port, access=local_access.LocalAccess()))

            second = local_access.LocalAccess()
            self.assertNotEqual(first.code, second.code)
            with running(second, "second-csrf", port) as actual:
                self.assertEqual(actual, port)
                self.assertEqual(req(port, cookie=old_cookie)[0], 401)
                status, h, body = req(port, "/login", {"csrf": "first-csrf", "code": second.code}, old_cookie)
                self.assertEqual(status, 403)
                self.assertEqual(h["Cache-Control"], "no-store")
                self.assertIn(b'action="/login"', body)
                self.assertIn(b'name="csrf" value="second-csrf"', body)
                self.assertNotIn(second.code.encode(), body)
                self.assertNotIn(b"LOCAL-RELOGIN", body)
                self.assertNotIn("Set-Cookie", h)
                self.assertEqual(req(port, "/login", {"csrf": "second-csrf", "code": first.code})[0], 403)
                status, h, _ = req(port, "/login", {"csrf": "second-csrf", "code": " " + second.code + "\r\n"})
                self.assertEqual(status, 303)
                cookie = h["Set-Cookie"].split(";", 1)[0]
                self.assertNotEqual(cookie, old_cookie)
                status, _, body = req(port, "/?view=catalog", cookie=cookie)
                self.assertEqual(status, 200)
                self.assertIn(b"LOCAL-RELOGIN", body)
                self.assertEqual(req(port, "/logout", {"csrf": "second-csrf"}, cookie)[0], 303)
                self.assertEqual(req(port, cookie=cookie)[0], 401)
                self.assertEqual(req(port, "/login", {"csrf": "second-csrf", "code": second.code})[0], 303)

    def test_windows_exclusive_option_set_before_bind(self):
        from unittest.mock import Mock
        import socket
        server = object.__new__(app.HTTPServer)
        server.socket = Mock()
        server.allow_reuse_address = True
        server.allow_reuse_port = True
        with patch.object(app.sys, "platform", "win32"), patch.object(socket, "SO_EXCLUSIVEADDRUSE", 12345, create=True), patch.object(app._HTTPServer, "server_bind") as bind:
            app.HTTPServer.server_bind(server)
            self.assertFalse(server.allow_reuse_address)
            self.assertFalse(server.allow_reuse_port)
            server.socket.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 12345, 1)
            bind.assert_called_once_with()
