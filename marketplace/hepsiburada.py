"""Hepsiburada MPOP MATCHED catalogue and OMS paid/unpacked lines, read-only.

Only documented GET addresses. Synthetic response contract pending SIT validation.
MPOP metadata never represents live listing price/available stock.
"""
import base64
from dataclasses import dataclass
from decimal import Decimal
import http.client
import json
import math
import os
import re
from urllib.parse import urlencode

from .base import (AuthenticationError, ConfigurationError, ForbiddenError,
                   InvalidResponse, Order, OrderLine, Page, PaginationError,
                   Product, RateLimitError, RequestTimeout, TransportError)
from .trendyol import (Environment, HTTPSGetTransport, MAX_BODY, _environment,
                       _integer, _text)

PRODUCT_PATH = "/product/api/products/products-by-merchant-and-status"
MERCHANT_PATTERN = r"[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}"
HOSTS = {
    Environment.STAGE: {"products": "mpop-sit.hepsiburada.com", "orders": "oms-external-sit.hepsiburada.com"},
    Environment.PRODUCTION: {"products": "mpop.hepsiburada.com", "orders": "oms-external.hepsiburada.com"},
}


@dataclass(frozen=True, repr=False)
class Credentials:
    merchant_id: str
    username: str
    service_key: str
    user_agent: str

    def __repr__(self):
        return "HepsiburadaCredentials(<redacted>)"

    def __post_init__(self):
        if not isinstance(self.merchant_id, str) or not re.fullmatch(MERCHANT_PATTERN, self.merchant_id):
            raise ConfigurationError("Geçerli Hepsiburada merchant UUID gerekli.")
        for value in (self.username, self.service_key, self.user_agent):
            if (not isinstance(value, str) or not value.strip() or len(value) > 4096
                    or any(ord(c) < 32 or ord(c) > 126 for c in value)):
                raise ConfigurationError("Hepsiburada kimlik bilgileri veya User-Agent eksik/geçersiz.")
        if ":" in self.username:
            raise ConfigurationError("Hepsiburada kullanıcı adı geçersiz.")

    @classmethod
    def from_env(cls, environment):
        prefix = "HEPSIBURADA_" + _environment(environment).value.upper() + "_"
        return cls(*(os.environ.get(prefix + key, "") for key in
                     ("MERCHANT_ID", "USERNAME", "SERVICE_KEY", "USER_AGENT")))


class HepsiburadaGetTransport(HTTPSGetTransport):
    """Reuse bounded TLS GET implementation, with a distinct strict allowlist."""
    @staticmethod
    def allowed(parsed):
        if parsed.scheme != "https" or parsed.fragment:
            return False
        for hosts in HOSTS.values():
            if parsed.netloc == hosts["products"] and parsed.path == PRODUCT_PATH:
                return True
            if parsed.netloc == hosts["orders"] and re.fullmatch(
                    "/orders/merchantid/" + MERCHANT_PATTERN, parsed.path):
                return True
        return False


def _optional_text(value, limit=100):
    return None if value is None else _text(value, limit)


def _strict_page(payload, *, items_key, total_key, pages_key, page, size):
    if not isinstance(payload, dict):
        raise InvalidResponse("Hepsiburada sayfa yapısı geçersiz.")
    total, pages, items = payload.get(total_key), payload.get(pages_key), payload.get(items_key)
    if (not _integer(total) or not _integer(pages) or not isinstance(items, list)
            or pages != (total + size - 1) // size
            or len(items) != min(size, max(0, total - page * size))):
        raise InvalidResponse("Hepsiburada sayfalama bilgisi tutarsız.")
    if any(not isinstance(item, dict) for item in items):
        raise InvalidResponse("Hepsiburada kayıt yapısı geçersiz.")
    return items, total, pages


class HepsiburadaAdapter:
    def __init__(self, environment, credentials, *, transport=None, timeout=10):
        self.environment = _environment(environment)
        if not isinstance(credentials, Credentials):
            raise ConfigurationError("Hepsiburada kimlik bilgileri gerekli.")
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or not 0 < timeout <= 60):
            raise ConfigurationError("Zaman aşımı 0–60 saniye aralığında olmalı.")
        self._credentials = credentials
        self._transport = transport if transport is not None else HepsiburadaGetTransport()
        self.timeout = timeout

    @classmethod
    def from_env(cls, environment, **kwargs):
        return cls(environment, Credentials.from_env(environment), **kwargs)

    def _get(self, resource, path, params):
        c = self._credentials
        url = "https://" + HOSTS[self.environment][resource] + path + "?" + urlencode(params)
        headers = {"Authorization": "Basic " + base64.b64encode(
            (c.username + ":" + c.service_key).encode("ascii")).decode("ascii"),
                   "User-Agent": c.user_agent, "Accept": "application/json"}
        try:
            response = self._transport.get(url, headers, self.timeout)
        except TimeoutError:
            raise RequestTimeout("Hepsiburada isteği zaman aşımına uğradı.") from None
        except (OSError, http.client.HTTPException):
            raise TransportError("Hepsiburada API bağlantısı kurulamadı veya kesildi.") from None
        if response.status == 401:
            raise AuthenticationError("Yetkilendirme başarısız (401).")
        if response.status == 403:
            raise ForbiddenError("API erişimi reddedildi (403); yetki ve User-Agent kontrol edilmeli.")
        if response.status == 429:
            retry = response.retry_after
            raise RateLimitError(int(retry) if isinstance(retry, str)
                                 and re.fullmatch(r"[0-9]{1,6}", retry) else None)
        if response.status != 200:
            raise TransportError("Beklenmeyen API HTTP durumu; otomatik tekrar yapılmadı.")
        try:
            if len(response.body) > MAX_BODY:
                raise ValueError
            return json.loads(response.body, parse_float=Decimal,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise InvalidResponse("Hepsiburada yanıtı geçerli JSON değil veya boyut sınırını aştı.") from None

    @staticmethod
    def _pagination(page, size):
        if not _integer(page, 0, 100000) or not _integer(size, 1, 100):
            raise ConfigurationError("Geçersiz sayfa/sayfa boyutu (1–100).")

    def _check_merchant(self, row, field):
        merchant = row.get(field)
        if merchant is not None and (not isinstance(merchant, str)
                or merchant.lower() != self._credentials.merchant_id.lower()):
            raise InvalidResponse("Hepsiburada satıcı kimliği uyuşmuyor.")

    @staticmethod
    def _unique(items):
        if len({item.external_id for item in items}) != len(items):
            raise InvalidResponse("Sayfada tekrarlanan Hepsiburada kayıt kimliği.")
        return tuple(items)

    def get_products(self, *, page=0, size=100, next_page_token=None):
        """MATCHED status only. No listing stock, listing price or barcode from this service."""
        self._pagination(page, size)
        if next_page_token is not None:
            raise ConfigurationError("Hepsiburada MPOP numaralı sayfalama kullanır; token desteklenmez.")
        payload = self._get("products", PRODUCT_PATH,
                            dict(merchantId=self._credentials.merchant_id,
                                 productStatus="MATCHED", taskStatus="false", version=1,
                                 page=page, size=size))
        if (not isinstance(payload, dict) or payload.get("success") is not True
                or type(payload.get("code")) is not int or payload["code"] != 0
                or not _integer(payload.get("number")) or payload["number"] != page):
            raise InvalidResponse("Hepsiburada MPOP başarı/sayfa bilgisi geçersiz.")
        rows, total, pages = _strict_page(payload, items_key="data", total_key="totalElements",
                                          pages_key="totalPages", page=page, size=size)
        if "numberOfElements" in payload and (not _integer(payload["numberOfElements"])
                                               or payload["numberOfElements"] != len(rows)):
            raise InvalidResponse("Hepsiburada MPOP kayıt sayısı uyuşmuyor.")
        items = []
        for row in rows:
            self._check_merchant(row, "merchant")
            if row.get("productStatus", "MATCHED") != "MATCHED":
                raise InvalidResponse("Hepsiburada MPOP beklenmeyen ürün statüsü.")
            items.append(Product(_text(row.get("hbSku"), 100),
                                 _optional_text(row.get("productName"), 500),
                                 _optional_text(row.get("merchantSku")),
                                 None, None, None))
        return Page(self._unique(items), page, size, pages, total)

    def get_orders(self, *, page=0, size=100, start_date=None, end_date=None, status=None):
        """OMS paid, packageable lines. Dates/status filters intentionally not exposed."""
        self._pagination(page, size)
        if start_date is not None or end_date is not None or status is not None:
            raise ConfigurationError("Hepsiburada bu sürümde tarih/durum filtresi desteklemiyor.")
        offset = page * size
        payload = self._get("orders", "/orders/merchantid/" + self._credentials.merchant_id,
                            dict(offset=offset, limit=size))
        if (not isinstance(payload, dict) or not _integer(payload.get("offset"))
                or payload["offset"] != offset or not _integer(payload.get("limit"), 1, 100)
                or payload["limit"] != size):
            raise InvalidResponse("Hepsiburada OMS offset/limit bilgisi uyuşmuyor.")
        rows, total, pages = _strict_page(payload, items_key="items", total_key="totalCount",
                                          pages_key="pageCount", page=page, size=size)
        items = []
        for row in rows:
            self._check_merchant(row, "merchantId")
            if not _integer(row.get("quantity"), 1) or row.get("status") not in ("Open", "Unpacked"):
                raise InvalidResponse("Hepsiburada OMS adet/durum alanı geçersiz.")
            line = OrderLine(None, row["quantity"], _optional_text(row.get("merchantSku")),
                             _text(row.get("sku"), 100))
            items.append(Order(_text(row.get("id"), 100), _text(row.get("orderNumber"), 100),
                               row["status"], (line,), "order_line"))
        return Page(self._unique(items), page, size, pages, total)

    def iter_products(self, *, size=100, max_pages=1000):
        yield from self._iterate(self.get_products, size, max_pages)

    def iter_orders(self, *, size=100, max_pages=100):
        yield from self._iterate(self.get_orders, size, max_pages)

    def _iterate(self, reader, size, max_pages):
        if not _integer(max_pages, 1, 10000):
            raise ConfigurationError("Geçersiz en fazla sayfa sayısı.")
        seen, expected_total = set(), None
        for page in range(max_pages):
            result = reader(page=page, size=size)
            if expected_total is not None and result.total_elements != expected_total:
                raise PaginationError("Okuma sırasında toplam değişti; okuma tamamlanmadı.")
            expected_total = result.total_elements
            ids = {row.external_id for row in result.items}
            if seen.intersection(ids):
                raise PaginationError("Sayfalar arasında tekrarlanan kayıt; okuma tamamlanmadı.")
            seen.update(ids)
            yield from result.items
            if page + 1 >= result.total_pages:
                return
        raise PaginationError("Sayfa sınırına ulaşıldı; okuma tamamlanmadı.")
