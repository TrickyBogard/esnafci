"""All responses are synthetic; external network access is forbidden in these tests."""
import base64
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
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
from marketplace.demo import DemoTransport
from marketplace.trendyol import (Credentials, Environment, HOSTS, HTTPSGetTransport,
                                  MAX_BODY, TrendyolAdapter)

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(kind="products", *, page=0, size=100, total=1, token=None):
    data = json.loads((FIXTURES / ("trendyol-" + kind + "-v2.json")).read_text(encoding="utf-8"))
    data.update(page=page, size=size, totalPages=(total + size - 1) // size, totalElements=total)
    data.pop("nextPageToken", None)
    if page and data.get("content"):
        entry=data["content"][0]
        if kind=="products":
            entry["contentId"]+=page
        elif "id" in entry:
            entry["id"]+=page
    if token:
        data["nextPageToken"] = token
    return data


def response(data, status=200, retry=None):
    return Response(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), retry)


class QueueTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, headers, timeout):
        self.calls.append((url, headers, timeout))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.network = patch.object(socket.socket, "connect", side_effect=AssertionError("External network forbidden"))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.credentials = Credentials("99999999", secrets.token_urlsafe(24), secrets.token_urlsafe(24))

    def adapter(self, *responses, environment="stage"):
        self.transport = QueueTransport(*responses)
        return TrendyolAdapter(environment, self.credentials, transport=self.transport, timeout=3)

    def test_product_v2_variants_and_optional_fields(self):
        result = self.adapter(response(fixture())).get_products()
        self.assertEqual(len(result.items), 2)
        a, b = result.items
        self.assertEqual((a.external_id, a.sku, a.barcode, a.stock, a.sale_price),
                         ("900001:900011", "TEST-SKU-001", "SYNTHETIC-001", 7, Decimal("125.5")))
        self.assertIsNone(b.stock)
        self.assertIsNone(b.sale_price)
        self.assertEqual((result.page, result.size, result.total_elements), (0, 100, 1))

    def test_order_v2_package_id_and_lines(self):
        result = self.adapter(response(fixture("orders"))).get_orders()
        order = result.items[0]
        self.assertEqual(order.external_id, "800001")
        self.assertEqual(order.order_number, "SYNTHETIC-ORDER-001")
        self.assertEqual(order.lines[0].quantity, 2)

    def test_package_fallback_and_same_order_number(self):
        data = fixture("orders", total=2)
        second = deepcopy(data["content"][0])
        second["shipmentPackageId"] = second.pop("id") + 1
        data["content"].append(second)
        items = self.adapter(response(data)).get_orders().items
        self.assertEqual(items[0].order_number, items[1].order_number)
        self.assertNotEqual(items[0].external_id, items[1].external_id)

    def test_normalized_response_drops_personal_and_unexpected_data(self):
        data = fixture("orders")
        marker = secrets.token_hex(12)
        data["content"][0].update(customerEmail=marker, shipmentAddress={"fullAddress": marker},
                                   invoiceAddress={"taxNumber": marker}, apiSecret=marker)
        order = self.adapter(response(data)).get_orders().items[0]
        self.assertNotIn(marker, repr(order))
        self.assertFalse(hasattr(order, "raw"))

    def test_stage_production_hosts_and_auth_headers(self):
        for env in Environment:
            with self.subTest(env=env):
                adapter = self.adapter(response(fixture()), environment=env)
                adapter.get_products()
                url, headers, timeout = self.transport.calls[0]
                self.assertEqual(urlsplit(url).hostname, HOSTS[env])
                self.assertEqual(urlsplit(url).path, "/integration/product/sellers/99999999/products/approved")
                self.assertEqual(base64.b64decode(headers["Authorization"][6:]).decode(),
                                 self.credentials.api_key + ":" + self.credentials.api_secret)
                self.assertEqual(headers["User-Agent"], "99999999 - SelfIntegration")
                self.assertEqual(timeout, 3)
                self.assertNotIn(self.credentials.api_key, url)
                self.assertNotIn(self.credentials.api_secret, url)

    def test_order_v2_path_and_filters(self):
        adapter = self.adapter(response(fixture("orders", page=1, size=1, total=2)))
        adapter.get_orders(page=1, size=1, start_date=100, end_date=200, status="Cancelled,UnSupplied")
        parsed = urlsplit(self.transport.calls[0][0])
        self.assertEqual(parsed.path, "/integration/order/sellers/99999999/v2/orders")
        self.assertEqual(parse_qs(parsed.query), dict(page=["1"], size=["1"], startDate=["100"],
                                                    endDate=["200"], status=["Cancelled,UnSupplied"]))

    def test_environment_credentials_never_fall_back(self):
        env = {"TRENDYOL_STAGE_SELLER_ID": "99999999", "TRENDYOL_STAGE_API_KEY": self.credentials.api_key,
               "TRENDYOL_STAGE_API_SECRET": self.credentials.api_secret}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(Credentials.from_env("stage").api_key, self.credentials.api_key)
            with self.assertRaises(ConfigurationError):
                Credentials.from_env("production")
            env.update(TRENDYOL_PRODUCTION_SELLER_ID="88888888", TRENDYOL_PRODUCTION_API_KEY=secrets.token_urlsafe(24),
                       TRENDYOL_PRODUCTION_API_SECRET=secrets.token_urlsafe(24))
            with patch.dict(os.environ, env, clear=True):
                production = Credentials.from_env("production")
                self.assertEqual(production.seller_id, "88888888")
                self.assertNotEqual(production.api_key, self.credentials.api_key)

    def test_invalid_environment_no_default(self):
        for env in (None, "prod", "STAGE", "https://example.invalid"):
            with self.subTest(env=env), self.assertRaises(ConfigurationError):
                TrendyolAdapter(env, self.credentials)

    def test_missing_credentials_stop_before_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(HTTPSGetTransport, "get") as get:
            with self.assertRaises(ConfigurationError):
                marketplace.create_adapter("Trendyol", "stage")
            get.assert_not_called()

    def test_credentials_validation_and_redacted_repr(self):
        for seller, key, secret in (("../other", "x", "y"), ("1", "", "y"),
                                    ("1", "x:y", "y"), ("1", "x\r\n", "y"), ("1", "x", "\n")):
            with self.subTest(seller=seller), self.assertRaises(ConfigurationError):
                Credentials(seller, key, secret)
        self.assertNotIn(self.credentials.api_key, repr(self.credentials))
        self.assertNotIn(self.credentials.api_secret, repr(self.credentials))
        self.assertNotIn(self.credentials.api_key, repr(self.adapter()))

    def test_unimplemented_adapters_are_explicit(self):
        self.assertEqual(set(marketplace.IMPLEMENTED), {"Trendyol", "Hepsiburada", "Amazon", "Çiçeksepeti"})
        for name in ("Özel kanal",):
            with self.subTest(name=name):
                self.assertIn("henüz uygulanmadı", marketplace.adapter_status(name))
                with self.assertRaises(ConfigurationError):
                    marketplace.create_adapter(name, "stage")

    def test_page_number_pagination(self):
        adapter = self.adapter(response(fixture(page=0, size=1, total=2)),
                               response(fixture(page=1, size=1, total=2)))
        self.assertEqual(len(list(adapter.iter_products(size=1))), 4)
        self.assertEqual([parse_qs(urlsplit(x[0]).query)["page"] for x in self.transport.calls], [["0"], ["1"]])

    def test_next_page_token_is_encoded_and_page_is_omitted(self):
        token = "synthetic+/=&? token"
        adapter = self.adapter(response(fixture(page=0, size=1, total=2, token=token)),
                               response(fixture(page=1, size=1, total=2)))
        self.assertEqual(len(list(adapter.iter_products(size=1))), 4)
        params = parse_qs(urlsplit(self.transport.calls[1][0]).query)
        self.assertEqual(params, {"size": ["1"], "nextPageToken": [token]})

    def test_product_10000_boundary_requires_token(self):
        adapter = self.adapter(response(fixture(page=100, size=100, total=10001)))
        with self.assertRaises(PaginationError):
            adapter.get_products(page=100, size=100)
        self.assertEqual(len(self.transport.calls), 0)
        result = adapter.get_products(page=100, size=100, next_page_token="synthetic-token")
        self.assertEqual(result.page, 100)

    def test_repeated_token_stops_iteration(self):
        adapter = self.adapter(response(fixture(page=0, size=1, total=3, token="same")),
                               response(fixture(page=1, size=1, total=3, token="same")))
        with self.assertRaises(PaginationError):
            list(adapter.iter_products(size=1))
        self.assertEqual(len(self.transport.calls), 2)

    def test_page_limit_reports_incomplete_read(self):
        adapter = self.adapter(response(fixture(size=1, total=2)))
        with self.assertRaises(PaginationError):
            list(adapter.iter_products(size=1, max_pages=1))
        self.assertEqual(len(self.transport.calls), 1)

    def test_empty_collection_stops(self):
        data = fixture(total=0)
        data["content"] = []
        adapter = self.adapter(response(data))
        self.assertEqual(list(adapter.iter_products()), [])
        self.assertEqual(len(self.transport.calls), 1)

    def test_order_pagination_keeps_filters(self):
        adapter = self.adapter(response(fixture("orders", size=1, total=2)),
                               response(fixture("orders", page=1, size=1, total=2)))
        self.assertEqual(len(list(adapter.iter_orders(size=1, start_date=100, end_date=200, status="Created"))), 2)
        for url, _, _ in self.transport.calls:
            self.assertEqual(parse_qs(urlsplit(url).query)["status"], ["Created"])

    def test_order_window_does_not_silently_truncate(self):
        adapter = self.adapter(response(fixture("orders", total=10001)))
        with self.assertRaises(PaginationError):
            next(adapter.iter_orders())
        with self.assertRaises(PaginationError):
            adapter.get_orders(page=50, size=200)
        self.assertEqual(len(self.transport.calls), 1)

    def test_invalid_request_rejected_without_call(self):
        adapter = self.adapter()
        cases = [(adapter.get_products, {"page": -1}), (adapter.get_products, {"page": True}),
                 (adapter.get_products, {"size": 101}), (adapter.get_products, {"size": 0}),
                 (adapter.get_products, {"next_page_token": ""}), (adapter.get_orders, {"size": 201}),
                 (adapter.get_orders, {"start_date": 1}), (adapter.get_orders, {"end_date": 1}),
                 (adapter.get_orders, {"start_date": 2, "end_date": 1}),
                 (adapter.get_orders, {"start_date": 0, "end_date": 15 * 86400000}),
                 (adapter.get_orders, {"status": "Other"})]
        for method, params in cases:
            with self.subTest(params=params), self.assertRaises(ConfigurationError):
                method(**params)
        self.assertEqual(self.transport.calls, [])

    def test_timeout_configuration_is_bounded(self):
        for value in (0, -1, 61, True, "10", float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(ConfigurationError):
                TrendyolAdapter("stage", self.credentials, timeout=value)

    def test_401_and_403_do_not_retry_or_leak(self):
        marker = self.credentials.api_key + self.credentials.api_secret
        for status, error in ((401, AuthenticationError), (403, ForbiddenError)):
            with self.subTest(status=status):
                adapter = self.adapter(Response(status, marker.encode()))
                with self.assertRaises(error) as caught:
                    adapter.get_orders()
                self.assertNotIn(marker, str(caught.exception))
                self.assertEqual(len(self.transport.calls), 1)

    def test_429_retry_after_is_safe_and_no_retry(self):
        for value, expected in (("12", 12), (None, None), ("bad", None),
                                ("Wed, 01 Jan 2030 00:00:00 GMT", None), ("-1", None)):
            with self.subTest(value=value):
                adapter = self.adapter(Response(429, b"sensitive remote body", value))
                with self.assertRaises(RateLimitError) as caught:
                    adapter.get_products()
                self.assertEqual(caught.exception.retry_after, expected)
                self.assertNotIn("sensitive", str(caught.exception))
                self.assertEqual(len(self.transport.calls), 1)

    def test_timeout_and_connection_failure_are_sanitized(self):
        for failure, expected in ((TimeoutError(self.credentials.api_key), RequestTimeout),
                                  (ConnectionError(self.credentials.api_secret), TransportError)):
            with self.subTest(expected=expected):
                adapter = self.adapter(failure)
                with self.assertRaises(expected) as caught:
                    adapter.get_products()
                self.assertTrue(caught.exception.__suppress_context__)
                self.assertNotIn(self.credentials.api_key, str(caught.exception))
                self.assertNotIn(self.credentials.api_secret, str(caught.exception))
                self.assertEqual(len(self.transport.calls), 1)

    def test_redirect_and_server_errors_are_not_followed(self):
        for status in (301, 302, 307, 308, 404, 500, 503):
            with self.subTest(status=status):
                adapter = self.adapter(Response(status, b"private remote error"))
                with self.assertRaises(TransportError):
                    adapter.get_products()
                self.assertEqual(len(self.transport.calls), 1)

    def test_invalid_json_encoding_nonfinite_and_oversize(self):
        for body in (b"<html>error</html>", b"\xff", b"{", b"NaN", b"Infinity", b"x" * (MAX_BODY + 1)):
            with self.subTest(length=len(body)), self.assertRaises(InvalidResponse):
                self.adapter(Response(200, body)).get_products()

    def test_invalid_page_structure_and_metadata(self):
        invalid = [[], None, {}, {"content": []}]
        for key, value in (("page", 1), ("size", 99), ("totalPages", -1), ("totalPages", 2),
                           ("totalElements", True), ("content", {}), ("content", [None]),
                           ("content", []), ("nextPageToken", 3)):
            data = fixture()
            data[key] = value
            invalid.append(data)
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(InvalidResponse):
                self.adapter(response(data)).get_products()

    def test_invalid_product_variant_rejected(self):
        for key, value in (("variantId", None), ("barcode", ""), ("stockCode", 9),
                           ("stock", {"quantity": -1}), ("stock", []),
                           ("price", {"salePrice": True}), ("price", {"salePrice": -1}),
                           ("price", {"salePrice": "125.5"}), ("price", [])):
            data = fixture()
            data["content"][0]["variants"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(InvalidResponse):
                self.adapter(response(data)).get_products()

    def test_invalid_order_lines_rejected(self):
        for lines in (None, [], [None], [{"barcode": "X", "quantity": 0}],
                      [{"barcode": "X", "quantity": True}], [{"quantity": 1}]):
            data = fixture("orders")
            data["content"][0]["lines"] = lines
            with self.subTest(lines=lines), self.assertRaises(InvalidResponse):
                self.adapter(response(data)).get_orders()

    def test_get_transport_and_adapter_expose_no_write_methods(self):
        for value in (HTTPSGetTransport(), self.adapter()):
            for name in ("post", "put", "patch", "delete", "request", "save_product", "update_stock"):
                self.assertFalse(hasattr(value, name))

    def test_transport_sends_only_get_and_closes(self):
        remote = Mock(status=200)
        remote.read.return_value = b"{}"
        remote.getheader.return_value = None
        connection = Mock()
        connection.getresponse.return_value = remote
        with patch("marketplace.trendyol.http.client.HTTPSConnection", return_value=connection) as factory:
            url = "https://stageapigw.trendyol.com/integration/order/sellers/99999999/v2/orders?page=0"
            result = HTTPSGetTransport().get(url, {"Accept": "application/json"}, 2)
        factory.assert_called_once_with("stageapigw.trendyol.com", timeout=2)
        connection.request.assert_called_once_with("GET", "/integration/order/sellers/99999999/v2/orders?page=0",
                                                  headers={"Accept": "application/json"})
        remote.read.assert_called_once_with(MAX_BODY + 1)
        connection.close.assert_called_once()
        self.assertEqual(result.body, b"{}")

    def test_transport_never_reads_error_or_redirect_bodies(self):
        for status in (401, 403, 429, 302, 500):
            remote = Mock(status=status)
            remote.getheader.return_value = "10"
            connection = Mock()
            connection.getresponse.return_value = remote
            with patch("marketplace.trendyol.http.client.HTTPSConnection", return_value=connection):
                result = HTTPSGetTransport().get(
                    "https://apigw.trendyol.com/integration/product/sellers/99999999/products/approved", {}, 2)
            remote.read.assert_not_called()
            self.assertEqual(result.body, b"")
            connection.request.assert_called_once()
            connection.close.assert_called_once()

    def test_transport_forbids_custom_hosts_http_and_write_paths(self):
        for url in ("http://apigw.trendyol.com/integration/order/sellers/1/v2/orders",
                    "https://example.invalid/integration/order/sellers/1/v2/orders",
                    "https://apigw.trendyol.com.evil.invalid/integration/order/sellers/1/v2/orders",
                    "https://apigw.trendyol.com/integration/product/sellers/1/products",
                    "https://apigw.trendyol.com/integration/order/sellers/1/v2/orders#fragment"):
            with self.subTest(url=url), self.assertRaises(ConfigurationError):
                HTTPSGetTransport().get(url, {}, 2)

    def test_transport_timeout_at_request_response_and_read(self):
        for target in ("request", "getresponse", "read"):
            remote = Mock(status=200)
            remote.read.return_value = b"{}"
            connection = Mock()
            connection.getresponse.return_value = remote
            obj = remote if target == "read" else connection
            getattr(obj, target).side_effect = TimeoutError(self.credentials.api_key)
            with patch("marketplace.trendyol.http.client.HTTPSConnection", return_value=connection):
                with self.assertRaises(RequestTimeout) as caught:
                    HTTPSGetTransport().get("https://apigw.trendyol.com/integration/order/sellers/1/v2/orders", {}, 2)
            self.assertNotIn(self.credentials.api_key, str(caught.exception))
            connection.close.assert_called_once()

    def test_transport_oversize_and_broken_connection(self):
        for body, failure, expected in ((b"x" * (MAX_BODY + 1), None, InvalidResponse),
                                        (b"", ConnectionResetError("private"), TransportError)):
            remote = Mock(status=200)
            remote.read.return_value = body
            remote.read.side_effect = failure
            connection = Mock()
            connection.getresponse.return_value = remote
            with patch("marketplace.trendyol.http.client.HTTPSConnection", return_value=connection):
                with self.assertRaises(expected):
                    HTTPSGetTransport().get("https://apigw.trendyol.com/integration/order/sellers/1/v2/orders", {}, 2)
            connection.close.assert_called_once()

    def test_cli_defaults_to_offline_even_with_credentials(self):
        for kind in ("products", "orders"):
            out = io.StringIO()
            with patch.object(HTTPSGetTransport, "get", side_effect=AssertionError("No live calls")), redirect_stdout(out):
                self.assertEqual(main([kind]), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result["mode"], "synthetic-offline")
            self.assertNotIn(self.credentials.api_key, out.getvalue())
            self.assertNotIn(self.credentials.api_secret, out.getvalue())

    def test_cli_live_requires_explicit_environment(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["products", "--live"])
        self.assertEqual(caught.exception.code, 2)

    def test_cli_missing_key_has_safe_error_and_no_request(self):
        err = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(err), patch.object(HTTPSGetTransport, "get") as get:
            self.assertEqual(main(["orders", "--live", "--environment", "stage"]), 1)
            get.assert_not_called()
        self.assertNotIn("Traceback", err.getvalue())

    def test_demo_first_page_only(self):
        adapter = TrendyolAdapter("production", self.credentials, transport=DemoTransport())
        self.assertEqual(adapter.get_orders(size=1).size, 1)
        with self.assertRaises(ConfigurationError):
            adapter.get_orders(page=1)

    def test_api_reads_do_not_access_database_or_emit_logs(self):
        out, err = io.StringIO(), io.StringIO()
        adapter = self.adapter(response(fixture()), response(fixture("orders")))
        with patch("sqlite3.connect", side_effect=AssertionError("API must not access SQLite")), \
                redirect_stdout(out), redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            adapter.get_products()
            adapter.get_orders()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")

    def test_ui_advertises_actual_support_and_does_not_connect(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.sqlite3"
            core.init(path)
            app.handler_for(path, "synthetic-csrf", 0)
            before = path.read_bytes()
            with patch.object(HTTPSGetTransport, "get", side_effect=AssertionError("UI must stay offline")):
                markup = app.page(path, "synthetic-csrf")
            self.assertIn("v0.9", markup)
            self.assertIn("canlı doğrulanmadı", markup)
            self.assertEqual(markup.count("API adaptörü henüz uygulanmadı"), 0)
            self.assertEqual(before, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
