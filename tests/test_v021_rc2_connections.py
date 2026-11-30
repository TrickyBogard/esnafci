"""Tests for modular 4-method connection registry, safe official panel redirect, and synthetic browser assistant."""
import http.client
from http.server import HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode

import app
import core
import local_access
import marketplace
from marketplace import browser_assistant
from marketplace.base import ConfigurationError
from marketplace.connections import (
    CONNECTION_METHODS,
    DEFAULT_REGISTRY,
    ChannelRegistry,
    ChannelSpec,
    SecurityBoundaryError,
    reject_sensitive_fields,
    validate_official_panel_url,
)

ROOT = Path(__file__).resolve().parents[1]
SYNTH_HTML = ROOT / "tests" / "fixtures" / "synthetic-seller-panel.html"


class ConnectionArchitectureTests(unittest.TestCase):
    def test_four_methods_and_six_builtin_channels(self):
        self.assertEqual(
            CONNECTION_METHODS,
            ("api_credentials", "official_oauth", "browser_assistant", "file_transfer"),
        )
        specs = DEFAULT_REGISTRY.list_specs()
        self.assertEqual(len(specs), 6)
        amazon = DEFAULT_REGISTRY.get("Amazon")
        self.assertIn("official_oauth", amazon.supported_methods)
        self.assertEqual(amazon.default_method, "official_oauth")
        for spec in specs:
            self.assertFalse(spec.live_verified)
            self.assertFalse(spec.automation_enabled)
            for method in spec.supported_methods:
                status = spec.connection_status(method)
                self.assertFalse(status["verified"])
                self.assertFalse(status["automation_enabled"])

    def test_modular_future_channel_registration(self):
        reg = ChannelRegistry(DEFAULT_REGISTRY.list_specs())
        future = ChannelSpec(
            slug="n11",
            name="N11",
            supported_methods=("api_credentials", "browser_assistant", "file_transfer"),
            default_method="file_transfer",
            official_panel_url="https://so.n11.com/",
            builtin=False,
        )
        reg.register(future)
        resolved = reg.resolve("N11")
        self.assertEqual(resolved.slug, "n11")
        self.assertEqual(reg.safe_panel_url("N11"), "https://so.n11.com/")
        self.assertFalse(resolved.automation_enabled)
        # Unregistered custom channel falls back safely without fake panel URL
        custom = reg.resolve("Yeni Özel Pazaryeri")
        self.assertEqual(custom.default_method, "file_transfer")
        self.assertIsNone(custom.official_panel_url)
        with self.assertRaises(ConfigurationError):
            reg.safe_panel_url("Yeni Özel Pazaryeri")

    def test_official_panel_url_allowlist_and_secret_rejection(self):
        self.assertEqual(DEFAULT_REGISTRY.safe_panel_url("Trendyol"), "https://partner.trendyol.com/")
        for bad in (
            "http://partner.trendyol.com/",
            "javascript:alert(1)",
            "https://evil.example/partner.trendyol.com",
            "https://user:pass@partner.trendyol.com/",
            "https://partner.trendyol.com/?token=abc",
            "https://partner.trendyol.com/#frag",
        ):
            with self.subTest(url=bad), self.assertRaises(SecurityBoundaryError):
                validate_official_panel_url(bad)

        for key in ("password", "sifre", "cookie", "session_id", "mfa_code", "totp", "otp"):
            with self.subTest(key=key), self.assertRaises(SecurityBoundaryError):
                reject_sensitive_fields({key: "secret"})

    def test_synthetic_browser_assistant_and_security_gates(self):
        result = browser_assistant.preview_synthetic_page("Trendyol", SYNTH_HTML.read_bytes())
        self.assertEqual(result["channel"], "Trendyol")
        self.assertEqual(result["method"], "browser_assistant")
        self.assertEqual(result["mode"], "synthetic-test-page")
        self.assertFalse(result["live_verified"])
        self.assertFalse(result["automation_enabled"])
        self.assertEqual(result["products_count"], 2)
        self.assertEqual(result["orders_count"], 1)
        self.assertEqual(result["normalized"]["format"], "commerce-hub-read-v1")

        # Live marketplace automation remains blocked without verified platform permission + test access
        with self.assertRaises(browser_assistant.AssistantSecurityError):
            browser_assistant.assert_live_automation_allowed(DEFAULT_REGISTRY.resolve("Trendyol"))

        # Pages with password, cookie, or MFA inputs are rejected fail-closed
        for trap in (
            '<form><input type="password" name="pw"></form>',
            '<form><input type="text" name="mfa_code"></form>',
            '<script>const x = document.cookie;</script>',
            '<input type="text" autocomplete="one-time-code">',
        ):
            with self.subTest(trap=trap), self.assertRaises(browser_assistant.AssistantSecurityError):
                browser_assistant.preview_synthetic_page("Trendyol", trap)


class ConnectionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite3"
        core.init(self.db)
        self.access = local_access.LocalAccess()
        self.server = HTTPServer(("127.0.0.1", 0), app.handler_for(self.db, "csrf", 0, access=self.access))
        self.port = self.server.server_port
        self.server.RequestHandlerClass = app.handler_for(self.db, "csrf", self.port, access=self.access)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def req(self, path, fields=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = dict(headers or {})
        try:
            if fields is None:
                c.request("GET", path, headers=h)
            else:
                h["Content-Type"] = "application/x-www-form-urlencoded"
                c.request("POST", path, urlencode(fields), headers=h)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read().decode("utf-8")
        finally:
            c.close()

    def login(self):
        status, h, _ = self.req("/login", {"csrf": "csrf", "code": self.access.code})
        self.assertEqual(status, 303)
        return {"Cookie": h["Set-Cookie"].split(";", 1)[0]}

    def test_connection_selection_safe_redirect_and_synthetic_assistant_http(self):
        # Unauthenticated gate blocks new endpoints
        self.assertEqual(self.req("/panel_redirect?channel_id=1")[0], 401)
        self.assertEqual(self.req("/assistant/synthetic")[0], 401)
        self.assertEqual(self.req("/channel_connection", {"csrf": "csrf", "channel_id": "1", "method": "browser_assistant"})[0], 403)

        h = self.login()
        # Select browser_assistant for Trendyol (channel 1)
        status, headers, _ = self.req(
            "/channel_connection",
            {"csrf": "csrf", "channel_id": "1", "method": "browser_assistant"},
            headers=h,
        )
        self.assertEqual(status, 303)
        self.assertIn("view=adapters", headers["Location"])
        conns = core.read_channel_connections(self.db)
        self.assertEqual(conns[1]["method"], "browser_assistant")
        self.assertFalse(conns[1]["verified"])

        # Reject unsupported method for Pazarama (channel 5 does not support api_credentials)
        self.assertEqual(
            self.req("/channel_connection", {"csrf": "csrf", "channel_id": "5", "method": "api_credentials"}, headers=h)[0],
            400,
        )

        # Safe official panel redirect interstitial
        status, _, html = self.req("/panel_redirect?channel_id=1", headers=h)
        self.assertEqual(status, 200)
        self.assertIn("https://partner.trendyol.com/", html)

        # Synthetic test page served locally and assistant verification succeeds without touching real catalog
        status, _, synth = self.req("/assistant/synthetic", headers=h)
        self.assertEqual(status, 200)
        self.assertIn("SYN-P-1", synth)
        status, headers, _ = self.req("/assistant_synthetic", {"csrf": "csrf", "channel_id": "1"}, headers=h)
        self.assertEqual(status, 303)
        self.assertIn("2%20%C3%BCr%C3%BCn", headers["Location"])
        follow_path = headers["Location"].split("#", 1)[0]
        status, _, follow_html = self.req(follow_path, headers=h)
        self.assertEqual(status, 200)
        self.assertIn("2 ürün, 1 sipariş", follow_html)
        self.assertEqual(core.read_all(self.db)[0], [])

        # Adapters & connections view renders safely across TR, EN, and RTL locales
        import i18n
        self.addCleanup(i18n.set_language, "tr")
        for loc in ("tr", "en", "ar"):
            i18n.set_language(loc)
            rendered = app.page(self.db, "fixed", view="adapters", demo=True)
            self.assertIn('action="/channel_connection"', rendered)
            self.assertIn('action="/assistant_synthetic"', rendered)
            self.assertIn('/panel_redirect?channel_id=1', rendered)

        # Sensitive field (password/cookie/mfa) submitted to connection endpoint is rejected
        self.assertEqual(
            self.req("/channel_connection", {"csrf": "csrf", "channel_id": "1", "method": "file_transfer", "password": "x"}, headers=h)[0],
            400,
        )


if __name__ == "__main__":
    unittest.main()
