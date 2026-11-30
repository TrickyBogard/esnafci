"""Trendyol approved Product V2 and Order V2 GET adapter.

Credentials exist only in process memory, obtained from environment per environment.
No logging, database writes, redirects, retries, proxy environment or remote URL overrides.
"""
import base64
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
import http.client
import json
import math
import os
import re
from urllib.parse import urlencode, urlsplit

from .base import (AuthenticationError, ConfigurationError, ForbiddenError,
                   InvalidResponse, Order, OrderLine, Page, PaginationError,
                   Product, RateLimitError, RequestTimeout, Response, TransportError)


class Environment(str, Enum):
    STAGE = "stage"
    PRODUCTION = "production"


HOSTS = {Environment.STAGE: "stageapigw.trendyol.com",
         Environment.PRODUCTION: "apigw.trendyol.com"}
MAX_BODY = 5 * 1024 * 1024


@dataclass(frozen=True, repr=False)
class Credentials:
    seller_id: str
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)

    def __repr__(self):
        return "Credentials(<redacted>)"

    def __post_init__(self):
        if not isinstance(self.seller_id, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", self.seller_id):
            raise ConfigurationError("Geçerli satıcı kimliği gerekli.")
        for value in (self.api_key, self.api_secret):
            if (not isinstance(value, str) or not value or len(value) > 4096
                    or any(ord(c) < 33 or ord(c) > 126 for c in value)):
                raise ConfigurationError("API kimlik bilgileri eksik veya geçersiz.")
        if ":" in self.api_key:
            raise ConfigurationError("API anahtarı geçersiz.")

    @classmethod
    def from_env(cls, environment):
        env = _environment(environment)
        prefix = "TRENDYOL_" + env.value.upper() + "_"
        return cls(*(os.environ.get(prefix + name, "") for name in
                     ("SELLER_ID", "API_KEY", "API_SECRET")))


def _environment(value):
    try:
        return Environment(value)
    except (ValueError, TypeError):
        raise ConfigurationError("Ortam stage veya production olmalı.") from None


def _integer(value, minimum=0, maximum=10**15):
    return type(value) is int and minimum <= value <= maximum


def _text(value, limit=500):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InvalidResponse("Yanıt alanı eksik veya geçersiz.")
    return value


def _identifier(value):
    if _integer(value, 1):
        return str(value)
    return _text(value, 100)


class HTTPSGetTransport:
    """TLS verification uses Python defaults. GET is the only exposed operation."""
    @staticmethod
    def allowed(parsed):
        return (parsed.scheme == "https" and parsed.netloc in HOSTS.values()
                and not parsed.fragment and re.fullmatch(
                    r"/integration/(product/sellers/[1-9][0-9]*/products/approved|order/sellers/[1-9][0-9]*/v2/orders)",
                    parsed.path))

    def get(self, url, headers, timeout):
        parsed = urlsplit(url)
        if not self.allowed(parsed):
            raise ConfigurationError("İzin verilmeyen API adresi.")
        connection = http.client.HTTPSConnection(parsed.hostname, timeout=timeout)
        try:
            connection.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""),
                               headers=headers)
            response = connection.getresponse()
            # Error bodies can contain secrets and personal data; never read them.
            body = response.read(MAX_BODY + 1) if response.status == 200 else b""
            if len(body) > MAX_BODY:
                raise InvalidResponse("API yanıtı boyut sınırını aştı.")
            return Response(response.status, body, response.getheader("Retry-After"))
        except TimeoutError:
            raise RequestTimeout("API isteği zaman aşımına uğradı.") from None
        except (OSError, http.client.HTTPException):
            raise TransportError("API bağlantısı kurulamadı veya kesildi.") from None
        finally:
            connection.close()


class TrendyolAdapter:
    def __init__(self, environment, credentials, *, transport=None, timeout=10):
        self.environment = _environment(environment)
        if not isinstance(credentials, Credentials):
            raise ConfigurationError("API kimlik bilgileri gerekli.")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 60:
            raise ConfigurationError("Zaman aşımı 0–60 saniye aralığında olmalı.")
        self._credentials = credentials
        self._transport = transport if transport is not None else HTTPSGetTransport()
        self.timeout = timeout

    @classmethod
    def from_env(cls, environment, **kwargs):
        return cls(environment, Credentials.from_env(environment), **kwargs)

    def _get(self, resource, params):
        credentials = self._credentials
        path = (f"product/sellers/{credentials.seller_id}/products/approved" if resource == "products"
                else f"order/sellers/{credentials.seller_id}/v2/orders")
        url = "https://" + HOSTS[self.environment] + "/integration/" + path + "?" + urlencode(params)
        auth = base64.b64encode((credentials.api_key + ":" + credentials.api_secret).encode("ascii")).decode("ascii")
        headers = {"Authorization": "Basic " + auth,
                   "User-Agent": credentials.seller_id + " - SelfIntegration",
                   "Accept": "application/json"}
        try:
            response = self._transport.get(url, headers, self.timeout)
        except TimeoutError:
            raise RequestTimeout("API isteği zaman aşımına uğradı.") from None
        except (OSError, http.client.HTTPException):
            raise TransportError("API bağlantısı kurulamadı veya kesildi.") from None
        if response.status == 401:
            raise AuthenticationError("Yetkilendirme başarısız (401).")
        if response.status == 403:
            raise ForbiddenError("API erişimi reddedildi (403); yetki ve User-Agent kontrol edilmeli.")
        if response.status == 429:
            retry = response.retry_after
            seconds = int(retry) if isinstance(retry, str) and re.fullmatch(r"[0-9]{1,6}", retry) else None
            raise RateLimitError(seconds)
        if response.status != 200:
            raise TransportError("Beklenmeyen API HTTP durumu; otomatik tekrar yapılmadı.")
        try:
            if len(response.body) > MAX_BODY:
                raise ValueError
            payload = json.loads(response.body, parse_float=Decimal,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise InvalidResponse("API yanıtı geçerli JSON değil veya boyut sınırını aştı.") from None
        return payload

    def _page(self, payload, page, size, normalizer):
        if not isinstance(payload, dict):
            raise InvalidResponse("API sayfa yapısı geçersiz.")
        for key in ("page", "size", "totalPages", "totalElements"):
            if not _integer(payload.get(key)):
                raise InvalidResponse("API sayfalama bilgisi geçersiz.")
        content = payload.get("content")
        if (payload["page"] != page or payload["size"] != size
                or not isinstance(content, list) or len(content) > size
                or payload["totalElements"] < page * size + len(content)
                or payload["totalPages"] != (payload["totalElements"] + size - 1) // size
                or (page < payload["totalPages"] and not content)):
            raise InvalidResponse("API sayfası istek veya toplamlarla tutarsız.")
        token = payload.get("nextPageToken")
        if token is not None and (not isinstance(token, str) or len(token) > 8192):
            raise InvalidResponse("API sayfa belirteci geçersiz.")
        items = []
        for entry in content:
            if not isinstance(entry, dict):
                raise InvalidResponse("API kayıt yapısı geçersiz.")
            items.extend(normalizer(entry))
        return Page(tuple(items), page, size, payload["totalPages"], payload["totalElements"], token or None, len(content))

    @staticmethod
    def _pagination(page, size, maximum):
        if not _integer(page) or not _integer(size, 1, maximum):
            raise ConfigurationError("Geçersiz sayfa veya sayfa boyutu.")

    def get_products(self, *, page=0, size=100, next_page_token=None):
        self._pagination(page, size, 100)
        params = {"size": size}
        if next_page_token is not None:
            if not isinstance(next_page_token, str) or not next_page_token or len(next_page_token) > 8192:
                raise ConfigurationError("Geçersiz sayfa belirteci.")
            params["nextPageToken"] = next_page_token
        else:
            if page * size >= 10000:
                raise PaginationError("10.000 ürün penceresi aşıldı; nextPageToken gerekli.")
            params["page"] = page
        return self._page(self._get("products", params), page, size, self._products)

    @staticmethod
    def _products(entry):
        content_id = _identifier(entry.get("contentId"))
        title = _text(entry.get("title"))
        variants = entry.get("variants")
        if not isinstance(variants, list):
            raise InvalidResponse("Ürün varyantları geçersiz.")
        products = []
        for variant in variants:
            if not isinstance(variant, dict):
                raise InvalidResponse("Ürün varyantı geçersiz.")
            variant_id = _identifier(variant.get("variantId"))
            barcode = _text(variant.get("barcode"), 100)
            sku = variant.get("stockCode")
            if sku is not None:
                sku = _text(sku, 100)
            stock = variant.get("stock", {})
            price = variant.get("price", {})
            if not isinstance(stock, dict) or not isinstance(price, dict):
                raise InvalidResponse("Ürün stok/fiyat yapısı geçersiz.")
            quantity = stock.get("quantity")
            if quantity is not None and not _integer(quantity):
                raise InvalidResponse("Ürün stok miktarı geçersiz.")
            sale = price.get("salePrice")
            if sale is not None:
                try:
                    if isinstance(sale, bool) or not isinstance(sale, (int, Decimal)):
                        raise ValueError
                    sale = Decimal(sale)
                    if not sale.is_finite() or sale < 0:
                        raise ValueError
                except (ValueError, InvalidOperation):
                    raise InvalidResponse("Ürün fiyatı geçersiz.") from None
            products.append(Product(content_id + ":" + variant_id, title, sku, barcode, quantity, sale))
        return products

    def get_orders(self, *, page=0, size=100, start_date=None, end_date=None, status=None):
        self._pagination(page, size, 200)
        if (page + 1) * size > 10000:
            raise PaginationError("10.000 paket penceresi aşıldı; tarih/durum filtresini daraltın.")
        params = {"page": page, "size": size}
        if start_date is not None or end_date is not None:
            if (not _integer(start_date) or not _integer(end_date) or end_date < start_date
                    or end_date - start_date > 14 * 24 * 60 * 60 * 1000):
                raise ConfigurationError("Tarihler milisaniye olmalı; aralık en fazla iki hafta.")
            params.update(startDate=start_date, endDate=end_date)
        if status is not None:
            allowed = {"Created", "Picking", "Invoiced", "Shipped", "Cancelled", "Delivered",
                       "UnDelivered", "Returned", "AtCollectionPoint", "UnPacked", "UnSupplied", "Awaiting", "Verified"}
            if not isinstance(status, str) or not status or not set(status.split(",")).issubset(allowed):
                raise ConfigurationError("Geçersiz sipariş durumu.")
            params["status"] = status
        return self._page(self._get("orders", params), page, size, self._orders)

    @staticmethod
    def _orders(entry):
        external_id = _identifier(entry.get("id", entry.get("shipmentPackageId")))
        order_number = _text(entry.get("orderNumber"), 100)
        status = _text(entry.get("status"), 100)
        lines = entry.get("lines")
        if not isinstance(lines, list) or not lines:
            raise InvalidResponse("Sipariş satırları eksik veya geçersiz.")
        normalized = []
        for line in lines:
            if not isinstance(line, dict) or not _integer(line.get("quantity"), 1):
                raise InvalidResponse("Sipariş satırı veya adedi geçersiz.")
            normalized.append(OrderLine(_text(line.get("barcode"), 100), line["quantity"]))
        return [Order(external_id, order_number, status, tuple(normalized))]

    def iter_products(self, *, size=100, max_pages=1000):
        yield from self._iterate("products", size, max_pages, {})

    def iter_orders(self, *, size=100, max_pages=100, start_date=None, end_date=None, status=None):
        yield from self._iterate("orders", size, max_pages,
                                 dict(start_date=start_date, end_date=end_date, status=status))

    def _iterate(self, resource, size, max_pages, filters):
        if not _integer(max_pages, 1, 10000):
            raise ConfigurationError("Geçersiz en fazla sayfa sayısı.")
        token, seen = None, set()
        seen_ids, total = set(), None
        for number in range(max_pages):
            result = (self.get_products(page=number, size=size, next_page_token=token)
                      if resource == "products" else self.get_orders(page=number, size=size, **filters))
            if resource == "orders" and result.total_elements > 10000:
                raise PaginationError("10.000'den fazla paket var; tarih/durum filtresini daraltın.")
            if total is not None and total!=result.total_elements:
                raise PaginationError("Okuma sırasında toplam değişti; sonuç eksik.")
            total=result.total_elements
            if result.source_count!=min(size,max(0,total-number*size)):
                raise PaginationError("Ham içerik sayısı sayfa toplamıyla uyuşmuyor.")
            identities={x.external_id for x in result.items}
            if len(identities)!=len(result.items) or identities & seen_ids:
                raise PaginationError("Sayfada veya sayfalar arasında tekrarlanan kimlik.")
            seen_ids.update(identities)
            yield from result.items
            if number + 1 >= result.total_pages:
                return
            if resource == "products":
                token = result.next_page_token
                if token:
                    if token in seen:
                        raise PaginationError("Tekrarlanan sayfa belirteci; okuma durduruldu.")
                    seen.add(token)
        raise PaginationError("Sayfa sınırına ulaşıldı; okuma tamamlanmadı.")
