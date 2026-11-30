"""Small marketplace-independent read contract. No persistence or write methods."""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Generic, Protocol, TypeVar


class AdapterError(Exception):
    """Only fixed, safe messages; never include remote bodies or credentials."""


class ConfigurationError(AdapterError):
    pass


class AuthenticationError(AdapterError):
    pass


class ForbiddenError(AdapterError):
    pass


class RateLimitError(AdapterError):
    def __init__(self, retry_after=None):
        super().__init__("İstek sınırı aşıldı (429); otomatik tekrar yapılmadı.")
        self.retry_after = retry_after


class RequestTimeout(AdapterError):
    pass


class TransportError(AdapterError):
    pass


class InvalidResponse(AdapterError):
    pass


class PaginationError(AdapterError):
    pass


@dataclass(frozen=True)
class Product:
    external_id: str
    title: str | None
    sku: str | None
    barcode: str | None
    stock: int | None
    sale_price: Decimal | None
    currency: str | None = None
    catalog_id: str | None = None  # platform catalogue identity, not a barcode
    stock_scope: str | None = None


@dataclass(frozen=True)
class OrderLine:
    barcode: str | None
    quantity: int
    sku: str | None = None
    external_product_id: str | None = None
    external_line_id: str | None = None


@dataclass(frozen=True)
class Order:
    external_id: str  # identity of source record, never inferred from order number
    order_number: str
    status: str
    lines: tuple[OrderLine, ...]
    record_kind: str = "shipment_package"  # shipment_package, order_line or order
    fulfillment_channel: str | None = None


T = TypeVar("T")


@dataclass(frozen=True)
class Page(Generic[T]):
    items: tuple[T, ...]
    page: int
    size: int
    total_pages: int | None
    total_elements: int | None
    next_page_token: str | None = field(default=None, repr=False)
    source_count: int | None = None  # source entries before variant expansion


class ReadAdapter(Protocol):
    def get_products(self, *, page=0, size=100, next_page_token=None) -> Page[Product]: ...
    def get_orders(self, *, page=0, size=100, start_date=None, end_date=None,
                   status=None) -> Page[Order]: ...


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes = field(repr=False)
    retry_after: str | None = None


class GetTransport(Protocol):
    def get(self, url: str, headers: dict, timeout: float) -> Response: ...
