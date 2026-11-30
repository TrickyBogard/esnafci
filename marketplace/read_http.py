"""Bounded HTTPS, explicit read/auth route allowlists, no redirects or retries."""
import http.client
import json
import math
import re
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from .base import (AuthenticationError, ConfigurationError, ForbiddenError, InvalidResponse,
                   PaginationError, RateLimitError, RequestTimeout, Response, TransportError)

MAX_BODY = 5 * 1024 * 1024


def integer(value, minimum=0, maximum=10**15):
    return type(value) is int and minimum <= value <= maximum


def obj(value):
    if not isinstance(value, dict):
        raise InvalidResponse("Beklenmeyen kayıt yapısı.")
    return value


def rows(value):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise InvalidResponse("Beklenmeyen liste yapısı.")
    return value


def string(value, limit=500, optional=False):
    if optional and (value is None or value == ""):
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c)<32 or 127<=ord(c)<=159 for c in value):
        raise InvalidResponse("Metin/kimlik alanı eksik veya geçersiz.")
    return value


def identifier(value):
    return str(value) if integer(value, 1) else string(value, 200)


def money(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        raise InvalidResponse("Fiyat alanı geçersiz.")
    try:
        if isinstance(value, str) and not re.fullmatch(r"[0-9]{1,15}(\.[0-9]{1,8})?", value):
            raise ValueError
        d = Decimal(value)
        if not d.is_finite() or not 0 <= d <= Decimal("999999999999999") or d.as_tuple().exponent < -8:
            raise ValueError
        return d
    except (InvalidOperation, ValueError):
        raise InvalidResponse("Fiyat alanı geçersiz.") from None


def credential(value, maximum=4096):
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c)<33 or ord(c)>126 for c in value):
        raise ConfigurationError("Kimlik bilgileri eksik veya geçersiz.")
    return value


def check_timeout(timeout):
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ConfigurationError("Zaman aşımı 0–60 saniye aralığında olmalı.")


def check_page(page, size, maximum):
    if not integer(page, 0, 100000) or not integer(size, 1, maximum):
        raise ConfigurationError("Sayfa veya sayfa boyutu geçersiz.")


def unique(items):
    values = tuple(items)
    if len({x.external_id for x in values}) != len(values):
        raise InvalidResponse("Sayfada aynı kimliğe sahip kayıtlar var.")
    return values


def _decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError
            result[key] = value
        return result
    try:
        if len(raw) > MAX_BODY:
            raise ValueError
        return json.loads(raw, parse_float=Decimal, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise InvalidResponse("JSON geçersiz veya 5 MB sınırı aşıldı.") from None


def decode_response(response):
    if response.status == 401:
        raise AuthenticationError("Yetkilendirme başarısız (401).")
    if response.status == 403:
        raise ForbiddenError("API erişimi reddedildi (403).")
    if response.status == 429:
        retry = response.retry_after
        raise RateLimitError(int(retry) if isinstance(retry,str) and re.fullmatch(r"[0-9]{1,6}", retry) else None)
    if response.status != 200:
        raise TransportError("Beklenmeyen HTTP durumu; otomatik tekrar yok.")
    return _decode(response.body)


def request_json(call):
    try:
        return decode_response(call())
    except TimeoutError:
        raise RequestTimeout("API isteği zaman aşımına uğradı.") from None
    except (OSError, http.client.HTTPException):
        raise TransportError("API bağlantısı kurulamadı veya kesildi.") from None


class BoundedHTTPS:
    """Subclasses approve only named documented routes. _send is not generic public API."""
    @staticmethod
    def allowed(method, parsed):
        return False

    def _send(self, method, url, headers, timeout, body=None):
        try:
            parsed = urlsplit(url)
        except ValueError:
            raise ConfigurationError("İzin verilmeyen adres.") from None
        check_timeout(timeout)
        if parsed.scheme != "https" or parsed.fragment or not self.allowed(method, parsed):
            raise ConfigurationError("İzin verilmeyen okuma/kimlik doğrulama adresi.")
        if body is not None and (not isinstance(body, bytes) or len(body)>65536):
            raise ConfigurationError("İstek gövdesi geçersiz.")
        conn = http.client.HTTPSConnection(parsed.hostname, timeout=timeout)
        try:
            conn.request(method, parsed.path + ("?" + parsed.query if parsed.query else ""),
                         body=body, headers=headers)
            response = conn.getresponse()
            data = response.read(MAX_BODY+1) if response.status == 200 else b""
            if len(data)>MAX_BODY:
                raise InvalidResponse("API yanıtı 5 MB sınırını aştı.")
            return Response(response.status,data,response.getheader("Retry-After"))
        except TimeoutError:
            raise RequestTimeout("API isteği zaman aşımına uğradı.") from None
        except (OSError,http.client.HTTPException):
            raise TransportError("API bağlantısı kurulamadı veya kesildi.") from None
        finally:
            conn.close()

    def get(self, url, headers, timeout):
        return self._send("GET",url,headers,timeout)


def date_range(start, end, *, default, max_days=14, cutoff=None):
    """Require both ISO UTC timestamps; default window is stable per adapter instance."""
    if start is None and end is None:
        start,end=default
    def parse(value):
        if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z", value):
            raise ConfigurationError("Tarihler ISO UTC olmalı (YYYY-MM-DDTHH:MM:SSZ).")
        try:
            return datetime.fromisoformat(value.replace("Z","+00:00"))
        except ValueError:
            raise ConfigurationError("Tarih geçersiz.") from None
    a,b=parse(start),parse(end)
    if not a<=b or b-a>timedelta(days=max_days) or (cutoff is not None and b>cutoff):
        raise ConfigurationError("Tarih aralığı geçersiz veya çok uzun.")
    return start,end


def default_dates():
    end=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(minutes=5)
    return ((end-timedelta(days=7)).isoformat().replace("+00:00","Z"),
            end.isoformat().replace("+00:00","Z"))


def exact_page(payload, key, total_key, page, size):
    payload=obj(payload)
    found=rows(payload.get(key))
    total=payload.get(total_key)
    if not integer(total) or len(found)!=min(size,max(0,total-page*size)):
        raise InvalidResponse("Sayfalama toplamı veya kayıt sayısı uyuşmuyor.")
    return found,total,(total+size-1)//size


def numbered_iteration(reader, size, max_pages, **kwargs):
    if not integer(max_pages,1,10000):
        raise ConfigurationError("Sayfa sınırı geçersiz.")
    seen, total = set(),None
    for page in range(max_pages):
        result=reader(page=page,size=size,**kwargs)
        if total is not None and total!=result.total_elements:
            raise PaginationError("Okuma sırasında toplam değişti; sonuç eksik.")
        total=result.total_elements
        ids={x.external_id for x in result.items}
        if seen & ids:
            raise PaginationError("Sayfalar arasında tekrar; sonuç eksik.")
        seen.update(ids)
        yield from result.items
        if page+1>=result.total_pages:
            return
    raise PaginationError("Sayfa sınırı aşıldı; sonuç eksik.")
