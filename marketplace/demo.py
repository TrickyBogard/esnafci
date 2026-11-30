"""Offline transport: only packaged synthetic fixtures; never opens a socket."""
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json

from .base import ConfigurationError, Response


class DemoTransport:
    def get(self, url, headers, timeout):
        parsed = urlsplit(url)
        params = parse_qs(parsed.query)
        if params.get("page", ["0"]) != ["0"] or "nextPageToken" in params:
            raise ConfigurationError("Çevrimdışı örnek yalnızca ilk sayfayı içerir.")
        kind = "products" if parsed.path.endswith("/products/approved") else "orders"
        source = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / ("trendyol-" + kind + "-v2.json")
        payload = json.loads(source.read_text(encoding="utf-8"))
        payload["size"] = int(params["size"][0])
        return Response(200, json.dumps(payload).encode("utf-8"))


class HepsiburadaDemoTransport:
    """Synthetic catalogue and line items; independent of actual account credentials."""
    def get(self, url, headers, timeout):
        parsed = urlsplit(url)
        params = parse_qs(parsed.query)
        kind = "products" if parsed.path.endswith("/products-by-merchant-and-status") else "orders"
        source = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / ("hepsiburada-" + kind + ".json")
        payload = json.loads(source.read_text(encoding="utf-8"))
        if kind == "products":
            size, page = int(params["size"][0]), int(params["page"][0])
            rows = payload["data"]
            payload.update(data=rows[page * size:(page + 1) * size], number=page,
                           totalPages=(len(rows) + size - 1) // size)
            payload["numberOfElements"] = len(payload["data"])
        else:
            size, offset = int(params["limit"][0]), int(params["offset"][0])
            rows = payload["items"]
            payload.update(items=rows[offset:offset + size], limit=size, offset=offset,
                           pageCount=(len(rows) + size - 1) // size)
        return Response(200, json.dumps(payload).encode("utf-8"))


def _read_fixture(name):
    return json.loads((Path(__file__).resolve().parent.parent / "tests" / "fixtures" / name).read_text(encoding="utf-8"))


class AmazonDemoTransport:
    """Local LWA and SP-API fixture transport; no networking."""
    def exchange(self, credentials, timeout):
        return Response(200,b'{"access_token":"synthetic-access-token","expires_in":3600,"token_type":"bearer"}')
    def get(self,url,headers,timeout):
        parsed=urlsplit(url); params=parse_qs(parsed.query)
        products=parsed.path.startswith("/listings/")
        payload=_read_fixture("amazon-"+("products" if products else "orders")+".json")
        size=int(params["pageSize" if products else "maxResultsPerPage"][0])
        token=params.get("pageToken" if products else "paginationToken")
        offset=0
        if token:
            if len(token)!=1 or not token[0].startswith("demo-offset-"):
                raise ConfigurationError("Sentetik sayfa belirteci geçersiz.")
            try: offset=int(token[0].removeprefix("demo-offset-"))
            except ValueError: raise ConfigurationError("Sentetik sayfa belirteci geçersiz.") from None
            if offset<0: raise ConfigurationError("Sentetik sayfa belirteci geçersiz.")
        key="items" if products else "orders"
        data=payload[key]; payload[key]=data[offset:offset+size]
        if offset+size<len(data):
            payload["pagination"]={"nextToken":f"demo-offset-{offset+size}"}
        return Response(200,json.dumps(payload).encode("utf-8"))


class CiceksepetiDemoTransport:
    def get(self,url,headers,timeout):
        params=parse_qs(urlsplit(url).query)
        payload=_read_fixture("ciceksepeti-products.json")
        page,size=int(params["Page"][0])-1,int(params["PageSize"][0])
        payload["products"]=payload["products"][page*size:(page+1)*size]
        return Response(200,json.dumps(payload).encode("utf-8"))
    def query_orders(self,url,headers,timeout,params):
        payload=_read_fixture("ciceksepeti-orders.json")
        page,size=params["page"],params["pageSize"]
        payload["supplierOrderListWithBranch"]=payload["supplierOrderListWithBranch"][page*size:(page+1)*size]
        return Response(200,json.dumps(payload).encode("utf-8"))
