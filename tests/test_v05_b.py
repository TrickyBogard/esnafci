"""Hepsiburada contract tests: synthetic responses, no external networking."""
import base64
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import secrets
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import app
import core
import marketplace
from marketplace.__main__ import main
from marketplace.base import (AuthenticationError, ConfigurationError, ForbiddenError,
                              InvalidResponse, PaginationError, RateLimitError,
                              RequestTimeout, Response, TransportError)
from marketplace.demo import HepsiburadaDemoTransport
from marketplace.hepsiburada import (Credentials, HepsiburadaAdapter,
                                    HepsiburadaGetTransport, HOSTS, PRODUCT_PATH)
from marketplace.trendyol import Environment, HTTPSGetTransport, MAX_BODY

MERCHANT = "00000000-0000-0000-0000-000000000001"
FIXTURES = Path(__file__).parent / "fixtures"


def fixture(kind, *, page=0, size=100):
    data = json.loads((FIXTURES / ("hepsiburada-" + kind + ".json")).read_text(encoding="utf-8"))
    if kind == "products":
        rows = data["data"]
        data.update(data=rows[page * size:(page + 1) * size], number=page,
                    totalPages=(len(rows) + size - 1) // size)
        data["numberOfElements"] = len(data["data"])
    else:
        rows = data["items"]
        data.update(items=rows[page * size:(page + 1) * size], limit=size, offset=page * size,
                    pageCount=(len(rows) + size - 1) // size)
    return data


def response(payload, status=200, retry=None):
    return Response(status, json.dumps(payload).encode(), retry)


class HBTests(unittest.TestCase):
    def setUp(self):
        guard = patch.object(socket.socket, "connect", side_effect=AssertionError("External network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)
        self.key = secrets.token_urlsafe(25)
        self.creds = Credentials(MERCHANT, "synthetic-service", self.key, "SyntheticIntegration")

    def adapter(self, *responses, environment="stage"):
        self.transport = Mock()
        self.transport.get.side_effect = responses
        return HepsiburadaAdapter(environment, self.creds, transport=self.transport, timeout=4)

    def test_products_metadata_only(self):
        payload = fixture("products")
        payload["data"][0].update(stock=99, price=1, barcode="INVALID-NOT-DOCUMENTED")
        result = self.adapter(response(payload)).get_products()
        row = result.items[0]
        self.assertEqual((row.external_id, row.title, row.sku),
                         ("HB-DEMO-001", "Örnek kahve kupası", "DEMO-001"))
        self.assertEqual((row.stock, row.sale_price, row.barcode), (None, None, None))
        self.assertEqual((result.total_pages, result.total_elements), (1, 2))

    def test_optional_metadata_not_invented(self):
        data = fixture("products")
        del data["data"][0]["merchantSku"], data["data"][0]["productName"]
        row = self.adapter(response(data)).get_products().items[0]
        self.assertIsNone(row.sku)
        self.assertIsNone(row.title)

    def test_orders_are_distinct_lines_not_packages(self):
        items = self.adapter(response(fixture("orders"))).get_orders().items
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].order_number, items[1].order_number)
        self.assertNotEqual(items[0].external_id, items[1].external_id)
        self.assertEqual(items[0].record_kind, "order_line")
        self.assertEqual(items[0].lines[0].external_product_id, "HB-DEMO-001")
        self.assertEqual(items[0].lines[0].sku, "DEMO-001")
        self.assertIsNone(items[0].lines[0].barcode)
        self.assertEqual(items[0].lines[0].quantity, 2)

    def test_unpacked_and_missing_merchant_sku(self):
        data = fixture("orders")
        data["items"][0]["status"] = "Unpacked"
        del data["items"][0]["merchantSku"]
        row = self.adapter(response(data)).get_orders().items[0]
        self.assertEqual(row.status, "Unpacked")
        self.assertIsNone(row.lines[0].sku)

    def test_personal_data_discarded(self):
        marker = secrets.token_hex(20)
        data = fixture("orders")
        data["items"][0].update(customerName=marker, shippingAddress={"detail": marker},
                                email=marker, invoiceAddress=marker, customizedProductValue=marker)
        result = self.adapter(response(data)).get_orders()
        self.assertNotIn(marker, repr(result))
        self.assertNotIn(self.key, repr(self.creds))

    def test_product_urls_and_headers(self):
        for env in Environment:
            with self.subTest(env=env):
                self.adapter(response(fixture("products", page=1, size=1)), environment=env).get_products(page=1, size=1)
                url, headers, timeout = self.transport.get.call_args.args
                parsed = urlsplit(url)
                self.assertEqual(parsed.netloc, HOSTS[env]["products"])
                self.assertEqual(parsed.path, PRODUCT_PATH)
                self.assertEqual(parse_qs(parsed.query), dict(merchantId=[MERCHANT], productStatus=["MATCHED"],
                    taskStatus=["false"], version=["1"], page=["1"], size=["1"]))
                self.assertEqual(headers["User-Agent"], self.creds.user_agent)
                self.assertEqual(base64.b64decode(headers["Authorization"][6:]).decode(),
                                 self.creds.username + ":" + self.key)
                self.assertEqual(timeout, 4)
                self.assertNotIn(self.key, url)

    def test_order_urls_and_offset(self):
        for env in Environment:
            self.adapter(response(fixture("orders", page=1, size=1)), environment=env).get_orders(page=1, size=1)
            parsed = urlsplit(self.transport.get.call_args.args[0])
            self.assertEqual(parsed.netloc, HOSTS[env]["orders"])
            self.assertEqual(parsed.path, "/orders/merchantid/" + MERCHANT)
            self.assertEqual(parse_qs(parsed.query), {"offset": ["1"], "limit": ["1"]})

    def test_envs_and_factory(self):
        creds = dict(MERCHANT_ID=MERCHANT, USERNAME="synthetic", SERVICE_KEY=self.key, USER_AGENT="test")
        stage = {"HEPSIBURADA_STAGE_" + k: v for k, v in creds.items()}
        prod = {"HEPSIBURADA_PRODUCTION_" + k: v for k, v in creds.items()}
        prod["HEPSIBURADA_PRODUCTION_SERVICE_KEY"] = secrets.token_urlsafe(25)
        with patch.dict(os.environ, stage, clear=True):
            self.assertIsInstance(marketplace.create_adapter("Hepsiburada", "stage"), HepsiburadaAdapter)
            with self.assertRaises(ConfigurationError):
                marketplace.create_adapter("Hepsiburada", "production")
            with patch.dict(os.environ, prod):
                self.assertNotEqual(Credentials.from_env("production").service_key, self.key)

    def test_invalid_credentials(self):
        for values in (("wrong", "u", "s", "a"), (MERCHANT, "x:y", "s", "a"),
                       (MERCHANT, "u", "", "a"), (MERCHANT, "u", "s", "a\r\n"),
                       (MERCHANT, None, "s", "a"), (MERCHANT, "u", "s", " ")):
            with self.subTest(values=values), self.assertRaises(ConfigurationError):
                Credentials(*values)

    def test_invalid_environment_and_timeout(self):
        for env in ("fake", None, ""):
            with self.assertRaises(ConfigurationError):
                HepsiburadaAdapter(env, self.creds)
        for timeout in (0, -1, 61, True, float("nan"), "10"):
            with self.assertRaises(ConfigurationError):
                HepsiburadaAdapter("stage", self.creds, timeout=timeout)

    def test_invalid_request_no_get(self):
        adapter = self.adapter()
        for kwargs in (dict(size=0), dict(size=101), dict(page=-1), dict(page=True), dict(page=100001)):
            for reader in (adapter.get_products, adapter.get_orders):
                with self.assertRaises(ConfigurationError):
                    reader(**kwargs)
        with self.assertRaises(ConfigurationError):
            adapter.get_products(next_page_token="test")
        for kwargs in (dict(status="Open"), dict(start_date=1), dict(end_date=2)):
            with self.assertRaises(ConfigurationError):
                adapter.get_orders(**kwargs)
        self.transport.get.assert_not_called()

    def test_products_iteration(self):
        adapter = self.adapter(*(response(fixture("products", page=i, size=1)) for i in range(2)))
        self.assertEqual(len(list(adapter.iter_products(size=1))), 2)
        self.assertEqual(self.transport.get.call_count, 2)

    def test_orders_iteration(self):
        adapter = self.adapter(*(response(fixture("orders", page=i, size=1)) for i in range(2)))
        self.assertEqual(len(list(adapter.iter_orders(size=1))), 2)
        self.assertEqual(self.transport.get.call_count, 2)

    def test_empty_and_out_of_range_pages(self):
        for kind, reader in (("products", "get_products"), ("orders", "get_orders")):
            raw = fixture(kind, page=5, size=1)
            result = getattr(self.adapter(response(raw)), reader)(page=5, size=1)
            self.assertEqual(result.items, ())
            if kind == "products":
                raw.update(data=[], totalElements=0, totalPages=0, number=0, numberOfElements=0)
            else:
                raw.update(items=[], totalCount=0, pageCount=0, offset=0)
            self.assertEqual(getattr(self.adapter(response(raw)), reader)(size=1).total_elements, 0)

    def test_repeated_id_across_pages(self):
        first, second = (fixture("orders", page=i, size=1) for i in range(2))
        second["items"][0]["id"] = first["items"][0]["id"]
        adapter = self.adapter(response(first), response(second))
        with self.assertRaises(PaginationError):
            list(adapter.iter_orders(size=1))

    def test_changed_total_across_pages(self):
        first, second = (fixture("products", page=i, size=1) for i in range(2))
        second.update(totalElements=3, totalPages=3)
        adapter = self.adapter(response(first), response(second))
        with self.assertRaises(PaginationError):
            list(adapter.iter_products(size=1))

    def test_max_pages_reports_incomplete(self):
        adapter = self.adapter(response(fixture("orders", size=1)))
        with self.assertRaises(PaginationError):
            list(adapter.iter_orders(size=1, max_pages=1))
        with self.assertRaises(ConfigurationError):
            list(adapter.iter_products(max_pages=0))

    def test_products_invalid_envelopes(self):
        for key, value in (("success", False), ("code", True), ("code", 5), ("number", 3),
                           ("data", []), ("totalElements", False), ("totalPages", 4),
                           ("numberOfElements", 1), ("data", [1, 2])):
            raw = fixture("products")
            raw[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(InvalidResponse):
                self.adapter(response(raw)).get_products()

    def test_orders_invalid_envelopes(self):
        for key, value in (("offset", 1), ("limit", 1), ("limit", True), ("items", []),
                           ("totalCount", -1), ("pageCount", 3), ("items", [1, 2])):
            raw = fixture("orders")
            raw[key] = value
            with self.subTest(key=key), self.assertRaises(InvalidResponse):
                self.adapter(response(raw)).get_orders()

    def test_invalid_product_entries(self):
        for key, value in (("hbSku", None), ("hbSku", ""), ("merchantSku", 3),
                           ("productName", 4), ("productStatus", "WAITING"),
                           ("merchant", "another")):
            raw = fixture("products")
            raw["data"][0][key] = value
            with self.subTest(key=key), self.assertRaises(InvalidResponse):
                self.adapter(response(raw)).get_products()

    def test_invalid_order_entries(self):
        for key, value in (("id", None), ("orderNumber", None), ("sku", None),
                           ("quantity", 0), ("quantity", True), ("quantity", "1"),
                           ("status", "Cancelled"), ("merchantId", "another")):
            raw = fixture("orders")
            raw["items"][0][key] = value
            with self.subTest(key=key), self.assertRaises(InvalidResponse):
                self.adapter(response(raw)).get_orders()

    def test_duplicate_ids_inside_pages(self):
        for kind, key, id_key in (("products", "data", "hbSku"), ("orders", "items", "id")):
            raw = fixture(kind)
            raw[key][1][id_key] = raw[key][0][id_key]
            with self.assertRaises(InvalidResponse):
                getattr(self.adapter(response(raw)), "get_" + kind)()

    def test_safe_http_failures(self):
        for code, expected in ((401, AuthenticationError), (403, ForbiddenError),
                               (429, RateLimitError), (302, TransportError), (500, TransportError)):
            with self.subTest(code=code), self.assertRaises(expected) as caught:
                self.adapter(Response(code, self.key.encode(), "5")).get_orders()
            self.assertNotIn(self.key, str(caught.exception))
            self.transport.get.assert_called_once()
            if code == 429:
                self.assertEqual(caught.exception.retry_after, 5)

    def test_invalid_retry_after_sanitized(self):
        with self.assertRaises(RateLimitError) as caught:
            self.adapter(Response(429, b"", self.key)).get_products()
        self.assertIsNone(caught.exception.retry_after)

    def test_transport_failures(self):
        for exception, expected in ((TimeoutError(self.key), RequestTimeout),
                                    (OSError(self.key), TransportError)):
            with self.assertRaises(expected) as caught:
                self.adapter(exception).get_orders()
            self.assertNotIn(self.key, str(caught.exception))

    def test_invalid_json_and_size(self):
        for data in (b"not-json", b"\xff", b'{"x":NaN}', b" " * (MAX_BODY + 1)):
            with self.assertRaises(InvalidResponse):
                self.adapter(Response(200, data)).get_orders()

    def test_transport_only_exact_hosts_and_paths(self):
        for url in ("http://mpop.hepsiburada.com" + PRODUCT_PATH,
                    "https://mpop.hepsiburada.com.evil.invalid" + PRODUCT_PATH,
                    "https://mpop.hepsiburada.com:443" + PRODUCT_PATH,
                    "https://mpop.hepsiburada.com" + PRODUCT_PATH + "/delete",
                    "https://oms-external.hepsiburada.com" + PRODUCT_PATH,
                    "https://mpop.hepsiburada.com/orders/merchantid/" + MERCHANT,
                    "https://oms-external.hepsiburada.com/orders/merchantid/../bad",
                    "https://mpop.hepsiburada.com" + PRODUCT_PATH + "#fragment"):
            with patch("http.client.HTTPSConnection") as conn, self.assertRaises(ConfigurationError):
                HepsiburadaGetTransport().get(url, {}, 2)
            conn.assert_not_called()
        with self.assertRaises(ConfigurationError):
            HTTPSGetTransport().get("https://mpop.hepsiburada.com" + PRODUCT_PATH, {}, 2)

    def test_transport_get_only_no_redirect_body(self):
        conn, reply = Mock(), Mock(status=302)
        conn.getresponse.return_value = reply
        reply.getheader.return_value = None
        url = "https://oms-external-sit.hepsiburada.com/orders/merchantid/" + MERCHANT + "?offset=0&limit=100"
        with patch("http.client.HTTPSConnection", return_value=conn):
            resp = HepsiburadaGetTransport().get(url, {}, 2)
        self.assertEqual(resp.status, 302)
        conn.request.assert_called_once_with("GET", urlsplit(url).path + "?" + urlsplit(url).query, headers={})
        reply.read.assert_not_called()
        conn.close.assert_called_once()

    def test_cli_offline_both_envs_and_pagination(self):
        for kind in ("products", "orders"):
            out = io.StringIO()
            with patch.object(HepsiburadaGetTransport, "get", side_effect=AssertionError("No network")), redirect_stdout(out):
                self.assertEqual(main([kind, "--channel", "hepsiburada", "--environment", "production",
                                       "--size", "1", "--page", "1"]), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result["mode"], "synthetic-offline")
            self.assertEqual(result["channel"], "Hepsiburada")
            self.assertEqual(len(result["items"]), 1)
            self.assertEqual(result["total_elements"], 2)

    def test_cli_live_missing_credentials_no_network(self):
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()), \
                patch.object(HepsiburadaGetTransport, "get") as get:
            self.assertEqual(main(["orders", "--channel", "hepsiburada", "--live", "--environment", "stage"]), 1)
            get.assert_not_called()

    def test_cli_live_requires_explicit_environment(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["orders", "--channel", "hepsiburada", "--live"])
        self.assertEqual(caught.exception.code, 2)

    def test_no_db_no_logs_in_adapter(self):
        a = HepsiburadaAdapter("stage", self.creds, transport=HepsiburadaDemoTransport())
        with patch("sqlite3.connect", side_effect=AssertionError("No db")), self.assertNoLogs(level="DEBUG"):
            a.get_products()
            a.get_orders()
        self.assertFalse(any(hasattr(a, op) for op in ("post", "put", "patch", "delete", "update_stock")))

    def test_ui_offline_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.sqlite3"
            core.init(db)
            app.handler_for(db, "test-csrf", 0)
            before = db.read_bytes()
            with patch.object(HepsiburadaGetTransport, "get", side_effect=AssertionError("No UI network")):
                html = app.page(db, "test-csrf")
            self.assertIn("v0.9", html)
            self.assertIn("Hepsiburada MPOP/OMS GET adaptörü", html)
            self.assertIn("Hepsiburada canlı ilan stoku ve fiyatı kapsam dışıdır", html)
            self.assertEqual(before, db.read_bytes())


if __name__ == "__main__":
    unittest.main()
