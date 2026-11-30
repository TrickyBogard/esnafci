"""Amazon TR SP-API: Listings Items 2021-08-01 and Orders 2026-01-01.
LWA token refresh is the only POST and it is limited to the auth host.
"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import os
import re
import time
from urllib.parse import urlencode
from .base import ConfigurationError, InvalidResponse, Order, OrderLine, Page, PaginationError, Product
from .trendyol import Environment, _environment
from .read_http import (BoundedHTTPS, check_page, check_timeout, credential, date_range, default_dates,
                        integer, money, obj, request_json, rows, string, unique)

MARKETPLACE = "A33AVAJ2PDY3EV"
HOSTS = {Environment.STAGE:"sandbox.sellingpartnerapi-eu.amazon.com",
         Environment.PRODUCTION:"sellingpartnerapi-eu.amazon.com"}
ORDERS_PATH = "/orders/2026-01-01/orders"
LISTINGS_PATH = "/listings/2021-08-01/items/"
STATUSES = {"PENDING_AVAILABILITY","PENDING","UNSHIPPED","PARTIALLY_SHIPPED","SHIPPED","CANCELLED","UNFULFILLABLE"}


@dataclass(frozen=True,repr=False)
class Credentials:
    seller_id: str
    client_id: str
    client_secret: str
    refresh_token: str
    def __post_init__(self):
        if not isinstance(self.seller_id,str) or not re.fullmatch(r"[A-Za-z0-9]{1,40}",self.seller_id):
            raise ConfigurationError("Amazon satıcı kimliği geçersiz.")
        for value in (self.client_id,self.client_secret,self.refresh_token):
            credential(value)
    @classmethod
    def from_env(cls, environment):
        prefix="AMAZON_"+_environment(environment).value.upper()+"_"
        return cls(*(os.environ.get(prefix+k,"") for k in ("SELLER_ID","CLIENT_ID","CLIENT_SECRET","REFRESH_TOKEN")))


class AmazonTransport(BoundedHTTPS):
    @staticmethod
    def allowed(method, parsed):
        if method=="POST":
            return parsed.netloc=="api.amazon.com" and parsed.path=="/auth/o2/token" and not parsed.query
        return method=="GET" and parsed.netloc in HOSTS.values() and (
            parsed.path==ORDERS_PATH or re.fullmatch(LISTINGS_PATH+r"[A-Za-z0-9]{1,40}",parsed.path))

    def exchange(self, credentials, timeout):
        body=urlencode(dict(grant_type="refresh_token",client_id=credentials.client_id,
                            client_secret=credentials.client_secret,refresh_token=credentials.refresh_token)).encode("ascii")
        return self._send("POST","https://api.amazon.com/auth/o2/token",
                          {"Content-Type":"application/x-www-form-urlencoded;charset=UTF-8","Accept":"application/json"},
                          timeout,body)


def token_arg(page, token):
    if (page==0 and token is not None) or (page>0 and token is None):
        raise ConfigurationError("Amazon sonraki sayfa için sayfa belirteci gerekir.")
    if token is not None:
        credential(token,8192)


def next_token(payload):
    pagination=payload.get("pagination")
    if pagination is None:
        return None
    token=obj(pagination).get("nextToken")
    if token is None:
        return None
    if not isinstance(token,str) or not token or len(token)>8192 or any(ord(c)<33 or ord(c)>126 for c in token):
        raise InvalidResponse("Amazon sayfa belirteci geçersiz.")
    return token


class AmazonAdapter:
    def __init__(self,environment,credentials,*,transport=None,timeout=10):
        self.environment=_environment(environment)
        if not isinstance(credentials,Credentials):
            raise ConfigurationError("Amazon kimlik bilgileri gerekli.")
        check_timeout(timeout)
        self._credentials=credentials
        self._transport=transport if transport is not None else AmazonTransport()
        self.timeout=timeout
        self._access=None
        self._expires=0
        self._dates=default_dates()
    @classmethod
    def from_env(cls,environment,**kwargs):
        return cls(environment,Credentials.from_env(environment),**kwargs)
    def _token(self):
        if self._access and time.monotonic()<self._expires:
            return self._access
        self._access=None
        payload=obj(request_json(lambda:self._transport.exchange(self._credentials,self.timeout)))
        token_type=payload.get("token_type")
        if not isinstance(token_type,str) or token_type.lower()!="bearer":
            raise InvalidResponse("Amazon kimlik doğrulama yanıtı geçersiz.")
        expires=payload.get("expires_in")
        if not integer(expires,1,86400):
            raise InvalidResponse("Amazon erişim belirteci süresi geçersiz.")
        try:
            self._access=credential(payload.get("access_token"),2048)
        except ConfigurationError:
            raise InvalidResponse("Amazon erişim belirteci geçersiz.") from None
        self._expires=time.monotonic()+max(0,expires-60)
        return self._access
    def _get(self,path,params):
        headers={"x-amz-access-token":self._token(),"Accept":"application/json",
                 "User-Agent":"Esnafci/0.6 (Language=Python)",
                 "x-amz-date":datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}
        url="https://"+HOSTS[self.environment]+path+"?"+urlencode(params)
        payload=obj(request_json(lambda:self._transport.get(url,headers,self.timeout)))
        if payload.get("errors"):
            raise InvalidResponse("Amazon hata yanıtı döndürdü.")
        return payload

    @staticmethod
    def _product(row):
        sku=string(row.get("sku"),200)
        summaries=[s for s in rows(row.get("summaries",[])) if s.get("marketplaceId")==MARKETPLACE]
        if len(summaries)!=1:
            raise InvalidResponse("Amazon Türkiye özeti eksik veya birden fazla.")
        summ=summaries[0]
        title=string(summ.get("itemName"),500,True)
        asin=string(summ.get("asin"),100,True)
        stocks=[s for s in rows(row.get("fulfillmentAvailability",[]))
                if s.get("fulfillmentChannelCode")=="DEFAULT"]
        offers=[s for s in rows(row.get("offers",[])) if s.get("marketplaceId")==MARKETPLACE
                and s.get("offerType")=="B2C" and obj(s.get("audience",{})).get("value","ALL")=="ALL"]
        stock=price=currency=None
        if len(stocks)==1 and stocks[0].get("quantity") is not None:
            stock=stocks[0]["quantity"]
            if not integer(stock):
                raise InvalidResponse("Amazon stok adedi geçersiz.")
        if len(offers)==1:
            price_obj=obj(offers[0].get("price"))
            if price_obj.get("currencyCode")!="TRY":
                raise InvalidResponse("Amazon Türkiye fiyat para birimi uyuşmuyor.")
            price=money(price_obj.get("amount"))
            currency="TRY" if price is not None else None
        return Product(sku,title,sku,None,stock,price,currency,asin,"merchant_default" if stock is not None else None)

    def get_products(self,*,page=0,size=20,next_page_token=None):
        check_page(page,size,20); token_arg(page,next_page_token)
        params=dict(marketplaceIds=MARKETPLACE,includedData="summaries,offers,fulfillmentAvailability",
                    pageSize=size)
        if next_page_token is not None: params["pageToken"]=next_page_token
        payload=self._get(LISTINGS_PATH+self._credentials.seller_id,params)
        data=rows(payload.get("items")); total=payload.get("numberOfResults")
        token=next_token(payload)
        if not integer(total) or len(data)>size or len(data)>total or (token and not data):
            raise InvalidResponse("Amazon ürün sayfası tutarsız.")
        return Page(unique(self._product(r) for r in data),page,size,None,total,token)

    @staticmethod
    def _order(row):
        order_id=string(row.get("orderId"),100)
        if obj(row.get("salesChannel")).get("marketplaceId")!=MARKETPLACE:
            raise InvalidResponse("Amazon sipariş mağazası uyuşmuyor.")
        fulfillment=obj(row.get("fulfillment",{}))
        status=string(fulfillment.get("fulfillmentStatus"),100,True) or "UNKNOWN"
        method=string(fulfillment.get("fulfilledBy"),100,True)
        lines=[]; seen=set()
        for line in rows(row.get("orderItems")):
            line_id=string(line.get("orderItemId"),200)
            if line_id in seen or not integer(line.get("quantityOrdered"),1) or line.get("measurement") is not None:
                raise InvalidResponse("Amazon sipariş kalemi, adet veya ölçü birimi desteklenmiyor.")
            seen.add(line_id)
            prod=obj(line.get("product"))
            sku=string(prod.get("sellerSku"),200,True); asin=string(prod.get("asin"),100,True)
            if sku is None and asin is None:
                raise InvalidResponse("Amazon sipariş ürünü kimliği eksik.")
            lines.append(OrderLine(None,line["quantityOrdered"],sku,asin,line_id))
        if not lines: raise InvalidResponse("Amazon sipariş kalemleri eksik.")
        return Order(order_id,order_id,status,tuple(lines),"order",method)

    def get_orders(self,*,page=0,size=100,start_date=None,end_date=None,status=None,next_page_token=None):
        check_page(page,size,100); token_arg(page,next_page_token)
        start,end=date_range(start_date,end_date,default=self._dates,max_days=14,
                             cutoff=datetime.now(timezone.utc)-timedelta(minutes=2))
        params=dict(marketplaceIds=MARKETPLACE,createdAfter=start,createdBefore=end,
                    maxResultsPerPage=size,includedData="FULFILLMENT")
        if status is not None:
            if not isinstance(status,str) or not set(status.split(",")).issubset(STATUSES):
                raise ConfigurationError("Amazon sipariş durumu geçersiz.")
            params["fulfillmentStatuses"]=status
        if next_page_token is not None: params["paginationToken"]=next_page_token
        payload=self._get(ORDERS_PATH,params)
        data=rows(payload.get("orders")); token=next_token(payload)
        if len(data)>size or (token and not data):
            raise InvalidResponse("Amazon sipariş sayfası tutarsız.")
        return Page(unique(self._order(r) for r in data),page,size,None,None,token)

    def iter_products(self,*,size=20,max_pages=1000):
        yield from self._iterate(self.get_products,size,max_pages,True)
    def iter_orders(self,*,size=100,max_pages=100,start_date=None,end_date=None,status=None):
        yield from self._iterate(self.get_orders,size,max_pages,False,start_date=start_date,end_date=end_date,status=status)
    def _iterate(self,reader,size,max_pages,products,**kwargs):
        if not integer(max_pages,1,10000): raise ConfigurationError("Sayfa sınırı geçersiz.")
        token=None; tokens=set(); seen=set(); total=None
        for page in range(max_pages):
            result=reader(page=page,size=size,next_page_token=token,**kwargs)
            if products:
                if result.total_elements>1000:
                    raise PaginationError("Amazon 1.000 ilan sınırı; tüm ilanlar okunmadı.")
                if total is not None and total!=result.total_elements:
                    raise PaginationError("Amazon ilan toplamı değişti.")
                total=result.total_elements
            ids={r.external_id for r in result.items}
            if ids & seen: raise PaginationError("Amazon yinelenen kayıt.")
            seen.update(ids)
            token=result.next_page_token
            if token is not None and token in tokens: raise PaginationError("Amazon yinelenen belirteç.")
            if not token and products and len(seen)!=total: raise PaginationError("Amazon eksik ilan sayfası.")
            yield from result.items
            if token is None: return
            tokens.add(token)
        raise PaginationError("Amazon sayfa sınırı; sonuç eksik.")
