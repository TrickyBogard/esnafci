"""Local, vendor-neutral import boundary for channels without verified API docs.

Not a vendor API emulator. A user transforms exported data into this explicit
Esnafci schema. No network, credentials, or database access.
"""
from pathlib import Path
from .base import ConfigurationError, InvalidResponse, Order, OrderLine, Page, Product
from .read_http import (MAX_BODY,_decode,check_page,integer,money,obj,rows,string,unique)
from .trendyol import _environment

BRIDGES = {"Pazarama": "pazarama", "GetirÇarşı": "getircarsi"}
FORMAT = "commerce-hub-read-v1"
MAX_ROWS=5000


def _keys(row, allowed):
    if set(row)-set(allowed):
        raise InvalidResponse("Dosyada şablon dışı alan var; kişisel verileri kaldırın.")


def _product(row):
    _keys(row,("external_id","title","sku","barcode","stock","sale_price","currency"))
    stock=row.get("stock")
    if stock is not None and not integer(stock):
        raise InvalidResponse("Dosya stok adedi geçersiz; kesirli birim desteklenmiyor.")
    price=money(row.get("sale_price"))
    currency=string(row.get("currency"),3,True)
    if price is not None and (currency is None or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or currency!=currency.upper()):
        raise InvalidResponse("Dosya fiyatı için üç harfli para birimi gerekli.")
    if price is None and currency is not None:
        raise InvalidResponse("Fiyat olmadan para birimi belirtilmemeli.")
    return Product(string(row.get("external_id"),200),string(row.get("title"),500,True),
                   string(row.get("sku"),200,True),string(row.get("barcode"),100,True),
                   stock,price,currency,None,"reported_file" if stock is not None else None)


def _order(row):
    _keys(row,("external_id","order_number","status","record_kind","lines"))
    kind=row.get("record_kind")
    if kind not in ("order","order_line","shipment_package"):
        raise InvalidResponse("Dosya sipariş kimliği türü geçersiz.")
    lines=[]; ids=set()
    for line in rows(row.get("lines")):
        _keys(line,("barcode","quantity","sku","external_product_id","external_line_id"))
        if not integer(line.get("quantity"),1):
            raise InvalidResponse("Dosya adedi geçersiz; kesirli birim desteklenmiyor.")
        normalized=OrderLine(string(line.get("barcode"),100,True),line["quantity"],
            string(line.get("sku"),200,True),string(line.get("external_product_id"),200,True),
            string(line.get("external_line_id"),200,True))
        if not (normalized.barcode or normalized.sku or normalized.external_product_id):
            raise InvalidResponse("Dosya sipariş ürünü kimliği eksik.")
        if normalized.external_line_id is not None:
            if normalized.external_line_id in ids: raise InvalidResponse("Tekrarlanan dosya kalemi.")
            ids.add(normalized.external_line_id)
        lines.append(normalized)
    if not lines or (kind=="order_line" and len(lines)!=1):
        raise InvalidResponse("Dosya sipariş kalemleri geçersiz.")
    return Order(string(row.get("external_id"),200),string(row.get("order_number"),200),
                 string(row.get("status"),100),tuple(lines),kind)


class FileReadAdapter:
    def __init__(self,channel,environment,source):
        self.environment=_environment(environment)
        if not isinstance(channel,str) or not channel.strip():
            raise ConfigurationError("Dosya kanalı gerekli.")
        try:
            with Path(source).open("rb") as f:
                raw=f.read(MAX_BODY+1)
        except (OSError,TypeError,ValueError):
            raise ConfigurationError("Yerel şablon dosyası okunamadı.") from None
        data=obj(_decode(raw))
        _keys(data,("format","channel","products","orders"))
        if data.get("format")!=FORMAT or data.get("channel")!=channel:
            raise InvalidResponse("Dosya şeması veya kanal adı uyuşmuyor.")
        products=rows(data.get("products")); orders=rows(data.get("orders"))
        if len(products)>MAX_ROWS or len(orders)>MAX_ROWS:
            raise InvalidResponse("Dosya en fazla 5000 ürün ve 5000 sipariş kaydı içerebilir.")
        self._products=unique(_product(row) for row in products)
        self._orders=unique(_order(row) for row in orders)
    @staticmethod
    def _page(items,page,size):
        check_page(page,size,100)
        return Page(items[page*size:(page+1)*size],page,size,(len(items)+size-1)//size,len(items))
    def get_products(self,*,page=0,size=100,next_page_token=None):
        if next_page_token is not None: raise ConfigurationError("Yerel dosya token kullanmaz.")
        return self._page(self._products,page,size)
    def get_orders(self,*,page=0,size=100,start_date=None,end_date=None,status=None):
        if any(x is not None for x in (start_date,end_date,status)):
            raise ConfigurationError("Yerel dosya tarih/durum filtresi uygulamaz.")
        return self._page(self._orders,page,size)
