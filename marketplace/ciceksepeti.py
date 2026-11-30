"""Çiçeksepeti documented product GET and order-query POST, never mutation."""
from dataclasses import dataclass
import json
import os
from urllib.parse import urlencode
from .base import ConfigurationError, InvalidResponse, Order, OrderLine, Page, Product
from .trendyol import Environment, _environment
from .read_http import (BoundedHTTPS, check_page, check_timeout, credential, date_range, default_dates,
                        exact_page, identifier, integer, money, numbered_iteration, request_json, string, unique)

HOSTS={Environment.STAGE:"sandbox-apis.ciceksepeti.com",Environment.PRODUCTION:"apis.ciceksepeti.com"}
PRODUCT_PATH="/api/v1/Products"
ORDER_PATH="/api/v1/Order/GetOrders"


@dataclass(frozen=True,repr=False)
class Credentials:
    api_key: str
    seller_id: str
    def __post_init__(self):
        credential(self.api_key)
        credential(self.seller_id,100)
    @classmethod
    def from_env(cls,environment):
        prefix="CICEKSEPETI_"+_environment(environment).value.upper()+"_"
        return cls(os.environ.get(prefix+"API_KEY",""),os.environ.get(prefix+"SELLER_ID",""))


class CiceksepetiTransport(BoundedHTTPS):
    @staticmethod
    def allowed(method,parsed):
        return parsed.netloc in HOSTS.values() and ((method=="GET" and parsed.path==PRODUCT_PATH)
                or (method=="POST" and parsed.path==ORDER_PATH and not parsed.query))

    def query_orders(self,url,headers,timeout,params):
        # Read query, NOT a write or state transition.
        if set(params)-{"startDate","endDate","pageSize","page","statusId"}:
            raise ConfigurationError("İzin verilmeyen sipariş sorgusu alanı.")
        return self._send("POST",url,{**headers,"Content-Type":"application/json"},timeout,
                          json.dumps(params,separators=(",",":")).encode("utf-8"))


def alias(row,names,convert):
    found=[convert(row[k]) for k in names if k in row and row[k] is not None]
    if len(found)>1 and any(item!=found[0] for item in found[1:]):
        raise InvalidResponse("Çiçeksepeti alanları çelişiyor.")
    return found[0] if found else None

def stock_value(value):
    if not integer(value): raise InvalidResponse("Çiçeksepeti stok adedi geçersiz.")
    return value


class CiceksepetiAdapter:
    def __init__(self,environment,credentials,*,transport=None,timeout=10):
        self.environment=_environment(environment)
        if not isinstance(credentials,Credentials): raise ConfigurationError("Çiçeksepeti kimlik bilgileri gerekli.")
        check_timeout(timeout)
        self._credentials=credentials
        self._transport=transport if transport is not None else CiceksepetiTransport()
        self.timeout=timeout
        self._dates=default_dates()
    @classmethod
    def from_env(cls,environment,**kwargs):
        return cls(environment,Credentials.from_env(environment),**kwargs)
    def _headers(self):
        return {"x-api-key":self._credentials.api_key,"User-Agent":self._credentials.seller_id,"Accept":"application/json"}
    def get_products(self,*,page=0,size=60,next_page_token=None):
        check_page(page,size,60)
        if next_page_token is not None: raise ConfigurationError("Çiçeksepeti token kullanmaz.")
        url="https://"+HOSTS[self.environment]+PRODUCT_PATH+"?"+urlencode(dict(Page=page+1,PageSize=size))
        payload=request_json(lambda:self._transport.get(url,self._headers(),self.timeout))
        data,total,pages=exact_page(payload,"products","totalCount",page,size)
        items=[]
        for row in data:
            code=string(row.get("productCode"),100)
            sku=alias(row,("stockCode","StockCode"),lambda x:string(x,200,True))
            stockflag=row.get("isUseStockQuantity")
            if stockflag is not None and type(stockflag) is not bool:
                raise InvalidResponse("Çiçeksepeti stok kullanım alanı geçersiz.")
            stock=alias(row,("StockQuantity","stockQuantity","stock"),stock_value) if stockflag is True else None
            price=alias(row,("TotalPrice","totalPrice","salesPrice"),money)
            items.append(Product(code,string(row.get("productName"),500,True),sku,
                                 string(row.get("barcode"),100,True),stock,price,None,None,
                                 "listing" if stock is not None else None))
        return Page(unique(items),page,size,pages,total)
    def get_orders(self,*,page=0,size=100,start_date=None,end_date=None,status=None):
        check_page(page,size,100)
        start,end=date_range(start_date,end_date,default=self._dates)
        params=dict(startDate=start,endDate=end,pageSize=size,page=page)
        if status is not None:
            if not integer(status,1,1000): raise ConfigurationError("Çiçeksepeti durum kimliği geçersiz.")
            params["statusId"]=status
        url="https://"+HOSTS[self.environment]+ORDER_PATH
        payload=request_json(lambda:self._transport.query_orders(url,self._headers(),self.timeout,params))
        data,total,pages=exact_page(payload,"supplierOrderListWithBranch","orderListCount",page,size)
        items=[]
        for row in data:
            if not integer(row.get("quantity"),1) or row.get("quantityUnit") not in (None,"Ad","Adet"):
                raise InvalidResponse("Çiçeksepeti adet veya ölçü birimi desteklenmiyor.")
            line_id=identifier(row.get("orderItemId")); order_id=identifier(row.get("orderId"))
            status=string(row.get("orderProductStatus"),100,True)
            if status is None:
                status=identifier(row.get("orderItemStatusId"))
            line=OrderLine(string(row.get("barcode"),100,True),row["quantity"],
                           string(row.get("code"),200,True),string(row.get("productCode"),100,True),line_id)
            if not (line.barcode or line.sku or line.external_product_id):
                raise InvalidResponse("Çiçeksepeti sipariş ürün kimliği eksik.")
            items.append(Order(line_id,order_id,status,(line,),"order_line"))
        return Page(unique(items),page,size,pages,total)
    def iter_products(self,*,size=60,max_pages=1000):
        yield from numbered_iteration(self.get_products,size,max_pages)
    def iter_orders(self,*,size=100,max_pages=100,start_date=None,end_date=None,status=None):
        yield from numbered_iteration(self.get_orders,size,max_pages,start_date=start_date,end_date=end_date,status=status)
