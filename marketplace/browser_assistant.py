"""User-controlled browser assistant and synthetic test-page verifier.

Design boundaries:
- Never collects, requests, parses, or stores account passwords, session cookies,
  or MFA/OTP codes; fails closed if a page contains sensitive auth fields.
- Real marketplace automation is disabled by default and gated behind explicit
  platform permission + verified real test access flags.
- Synthetic test pages produce normalized commerce-hub-read-v1 records only.
"""
from html.parser import HTMLParser
import re

from .base import InvalidResponse
from .connections import DEFAULT_REGISTRY, SecurityBoundaryError
from .file_bridge import FORMAT, _order, _product

MAX_HTML_BYTES = 512 * 1024
MAX_RECORDS = 500


class AssistantSecurityError(SecurityBoundaryError):
    """Raised when a page or action violates browser-assistant security rules."""


def assert_live_automation_allowed(spec):
    """Block real marketplace browser automation unless permissions and test access are verified."""
    if not spec.automation_enabled:
        raise AssistantSecurityError(
            "Gerçek pazaryeri otomasyonu devre dışı: ilgili platform izinleri ve gerçek test erişimi doğrulanmadı."
        )


def _check_sensitive_text(text):
    lowered = text.lower()
    if any(marker in lowered for marker in ("document.cookie", "set-cookie", "session_cookie", "mfa_code", "totp_secret")):
        raise AssistantSecurityError(
            "Güvenlik engeli: oturum çerezi veya MFA kodu içeren sayfa tarayıcı asistanı tarafından işlenemez."
        )


def _is_sensitive_name(value):
    norm = re.sub(r"[^a-z0-9_]+", "_", (value or "").strip().lower()).strip("_")
    return any(tok in norm for tok in ("password", "passwd", "parola", "sifre", "cookie", "session", "mfa", "totp", "otp", "2fa"))


class SyntheticSellerPanelParser(HTMLParser):
    """Strict parser for offline synthetic seller-panel test pages."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.products = []
        self.orders = []
        self._in_script = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        tag = tag.lower()
        if tag == "script":
            self._in_script = True
        if tag == "input":
            itype = (attr.get("type") or "").strip().lower()
            if itype == "password" or _is_sensitive_name(attr.get("name")) or _is_sensitive_name(attr.get("id")):
                raise AssistantSecurityError(
                    "Güvenlik engeli: şifre, oturum çerezi veya MFA alanı içeren sayfa işlenmez."
                )
            if (attr.get("autocomplete") or "").strip().lower() in ("current-password", "new-password", "one-time-code"):
                raise AssistantSecurityError(
                    "Güvenlik engeli: kimlik bilgisi veya tek kullanımlık kod alanı içeren sayfa işlenmez."
                )
        if tag == "tr" and "data-ch-product" in attr:
            if len(self.products) >= MAX_RECORDS:
                raise InvalidResponse("Sentetik sayfa ürün sınırı aşıldı.")
            stock_raw = attr.get("data-stock")
            stock = None
            if stock_raw is not None and stock_raw != "":
                if not re.fullmatch(r"\d{1,9}", stock_raw):
                    raise InvalidResponse("Sentetik ürün stok değeri geçersiz.")
                stock = int(stock_raw)
            price = attr.get("data-price") or None
            currency = attr.get("data-currency") or None
            row = {
                "external_id": attr.get("data-external-id"),
                "title": attr.get("data-title"),
                "sku": attr.get("data-sku") or None,
                "barcode": attr.get("data-barcode") or None,
                "stock": stock,
                "sale_price": price,
                "currency": currency,
            }
            _product(row)
            self.products.append(row)
        elif tag == "tr" and "data-ch-order" in attr:
            if len(self.orders) >= MAX_RECORDS:
                raise InvalidResponse("Sentetik sayfa sipariş sınırı aşıldı.")
            qty_raw = attr.get("data-line-qty", "")
            if not re.fullmatch(r"[1-9]\d{0,8}", qty_raw):
                raise InvalidResponse("Sentetik sipariş adedi geçersiz.")
            line = {
                "barcode": attr.get("data-line-barcode") or None,
                "quantity": int(qty_raw),
                "sku": attr.get("data-line-sku") or None,
                "external_product_id": attr.get("data-line-product-id") or None,
                "external_line_id": attr.get("data-line-id") or None,
            }
            row = {
                "external_id": attr.get("data-external-id"),
                "order_number": attr.get("data-order-number"),
                "status": attr.get("data-status"),
                "record_kind": attr.get("data-record-kind") or "order_line",
                "lines": [line],
            }
            _order(row)
            self.orders.append(row)

    def handle_endtag(self, tag):
        if tag.lower() == "script":
            self._in_script = False

    def handle_data(self, data):
        if self._in_script:
            _check_sensitive_text(data)


def preview_synthetic_page(channel_name, html_payload, *, registry=None):
    """Run user-controlled assistant extraction on an offline synthetic test page."""
    reg = registry or DEFAULT_REGISTRY
    spec = reg.resolve(channel_name)
    if not spec.supports("browser_assistant"):
        raise AssistantSecurityError("Bu kanal tarayıcı asistanı yöntemini desteklemiyor.")
    if isinstance(html_payload, bytes):
        if len(html_payload) > MAX_HTML_BYTES:
            raise InvalidResponse("Sentetik test sayfası 512 KB sınırını aşıyor.")
        text = html_payload.decode("utf-8")
    elif isinstance(html_payload, str):
        encoded = html_payload.encode("utf-8")
        if len(encoded) > MAX_HTML_BYTES:
            raise InvalidResponse("Sentetik test sayfası 512 KB sınırını aşıyor.")
        text = html_payload
    else:
        raise InvalidResponse("Sentetik HTML içeriği geçersiz.")

    _check_sensitive_text(text)
    parser = SyntheticSellerPanelParser()
    parser.feed(text)
    parser.close()

    normalized = {
        "format": FORMAT,
        "channel": spec.name,
        "products": parser.products,
        "orders": parser.orders,
    }
    return {
        "channel": spec.name,
        "method": "browser_assistant",
        "mode": "synthetic-test-page",
        "live_verified": False,
        "automation_enabled": spec.automation_enabled,
        "products_count": len(parser.products),
        "orders_count": len(parser.orders),
        "normalized": normalized,
    }
