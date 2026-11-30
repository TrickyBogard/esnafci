"""Desktop GUI handoff: authenticated local exit and no console/code URL."""
import contextlib
import http.client
import io
import os
from pathlib import Path
import re
import socket
import tempfile
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import app
import core
import desktop_launch
import host_browser
import branding


class DesktopLaunchTests(unittest.TestCase):
    def test_private_page_is_local_and_removed(self):
        with tempfile.TemporaryDirectory() as root:
            code = "private-code-<>&"
            with desktop_launch.access_page(root, 8766, code) as page:
                self.assertEqual(page.parent.parent, Path(root))
                html = page.read_text(encoding="utf-8")
                self.assertIn('value="private-code-&lt;&gt;&amp;"', html)
                self.assertIn('href="http://127.0.0.1:8766/"', html)
                self.assertNotIn(code, page.as_uri())
                self.assertIn("default-src 'none'", html)
                if os.name == "posix":
                    self.assertEqual(page.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(page.parent.stat().st_mode & 0o777, 0o700)
                with patch.object(host_browser.webbrowser, "open", return_value=True) as opener:
                    self.assertTrue(host_browser.open_access_page(page))
                    opener.assert_called_once_with(page.resolve().as_uri(), new=2)
            self.assertFalse(page.exists())
            self.assertFalse(page.parent.exists())

    def test_launch_login_and_exit(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "catalog.sqlite3"
            core.init(path)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            def req(route, fields=None, cookie=None, origin=True):
                headers = {}
                if cookie:
                    headers["Cookie"] = cookie
                if fields is not None:
                    headers["Content-Type"] = "application/x-www-form-urlencoded"
                    if origin:
                        headers["Origin"] = f"http://127.0.0.1:{port}"
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
                try:
                    conn.request("GET" if fields is None else "POST", route,
                                 urlencode(fields) if fields is not None else None, headers)
                    response = conn.getresponse()
                    return response.status, dict(response.getheaders()), response.read()
                finally:
                    conn.close()
            # Launch the real HTTP server in a separate process. Slow native
            # initialization (including OS name resolution) must not outlive a
            # browser mock or the temporary database on test failure.
            child_code = """
from pathlib import Path
import sys
import app
import host_browser

def browser(page):
    print("WELCOME_READY", flush=True)
    return True

host_browser.open_access_page = browser
app.serve(Path(sys.argv[1]), int(sys.argv[2]), False,
          open_browser=True, desktop=True)
"""
            logfile = Path(root) / "launch.log"
            with logfile.open("wb") as output:
                child = subprocess.Popen(
                    [sys.executable, "-c", child_code, str(path), str(port)],
                    cwd=Path(__file__).resolve().parents[1],
                    stdout=output, stderr=subprocess.STDOUT)
                try:
                    deadline = time.monotonic() + 90
                    while "WELCOME_READY" not in logfile.read_text(encoding="utf-8", errors="replace"):
                        self.assertIsNone(child.poll(), "Launcher exited before the private welcome page")
                        if time.monotonic() >= deadline:
                            self.fail("Launcher did not reach the private welcome page within 90s")
                        time.sleep(.05)
                    pages = list(Path(root).glob("launch-*/Esnafci.html"))
                    self.assertEqual(len(pages), 1)
                    page = pages[0]
                    code = re.search(r'id="access-code" value="([A-Za-z0-9_-]+)"', page.read_text(encoding="utf-8")).group(1)
                    end = time.monotonic() + 10
                    while True:
                        try:
                            status, _, body = req("/")
                            break
                        except OSError:
                            if time.monotonic() >= end:
                                raise
                            time.sleep(.05)
                    self.assertEqual(status, 401)
                    mark_status, mark_headers, mark_body = req("/assets/esnafci.svg")
                    self.assertEqual(mark_status, 200)
                    self.assertEqual(mark_headers["Content-Type"], "image/svg+xml")
                    self.assertEqual(mark_body, branding.svg_markup().encode("utf-8"))
                    self.assertEqual(req("/assets/workspace.js")[0], 401)
                    csrf = re.search(rb'name="csrf" value="([^"]+)"', body).group(1).decode()
                    self.assertEqual(req("/shutdown", {"csrf": csrf})[0], 403)
                    status, headers, _ = req("/login", {"csrf": csrf, "code": code})
                    self.assertEqual(status, 303)
                    cookie = headers["Set-Cookie"].split(";", 1)[0]
                    self.assertIn("HttpOnly; SameSite=Strict", headers["Set-Cookie"])
                    self.assertEqual(req("/shutdown", {"csrf": "wrong"}, cookie)[0], 403)
                    self.assertEqual(req("/shutdown", {"csrf": csrf}, cookie, origin=False)[0], 403)
                    self.assertIn(b'action="/shutdown"', req("/", cookie=cookie)[2])
                    self.assertEqual(req("/shutdown", {"csrf": csrf}, cookie)[0], 200)
                    self.assertEqual(child.wait(timeout=20), 0)
                    self.assertNotIn(code, logfile.read_text(encoding="utf-8", errors="replace"))
                    self.assertFalse(page.exists())
                    self.assertTrue(path.exists())
                finally:
                    # Always reap a failed disposable test process; never stop
                    # a real user process or leave a live server with no mock.
                    if child.poll() is None:
                        child.terminate()
                        try:
                            child.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait(timeout=10)

    def test_normal_no_browser_console_and_windowed_modes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "catalog.sqlite3"
            core.init(path)
            for windowed, frozen_windows in ((False, False), (True, False), (False, True)):
                with self.subTest(windowed=windowed, frozen_windows=frozen_windows):
                    output = None if windowed else io.StringIO()
                    with (patch.object(sys, "platform", "win32" if frozen_windows else sys.platform),
                          patch.object(sys, "frozen", frozen_windows, create=True),
                          patch.object(app, "HTTPServer") as server,
                          patch.object(host_browser, "open_access_page") as browser,
                          patch.object(desktop_launch, "access_page", wraps=desktop_launch.access_page) as welcome,
                          contextlib.redirect_stdout(output)):
                        app.serve(path, 8766, False, open_browser=False, desktop=True)
                    browser.assert_not_called()
                    server.return_value.serve_forever.assert_called_once_with()
                    server.return_value.server_close.assert_called_once_with()
                    self.assertEqual(welcome.call_count, int(windowed or frozen_windows))
                    if output is not None:
                        if frozen_windows:
                            self.assertNotIn("Yerel giriş kodu", output.getvalue())
                        else:
                            self.assertIn("Yerel giriş kodu", output.getvalue())
                    self.assertFalse(list(Path(root).glob("launch-*/Esnafci.html")))

    def test_no_terminal_packaging_recipe(self):
        root = Path(__file__).resolve().parents[1]
        self.assertIn("Terminal=false", (root/"packaging/esnafci.desktop").read_text(encoding="utf-8"))
        self.assertIn("Terminal=false", (root/"packaging/install_user.py").read_text(encoding="utf-8"))
        self.assertIn('"--noconsole"', (root/"packaging/build_windows.py").read_text(encoding="utf-8"))
        self.assertNotIn("osascript", (root/"packaging/build_macos.py").read_text(encoding="utf-8"))
