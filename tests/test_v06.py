"""All-channel release: read semantics, security, bridge and single-command checks."""
from contextlib import redirect_stdout,redirect_stderr
from copy import deepcopy
from decimal import Decimal
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock,patch
from urllib.parse import parse_qs,urlsplit

import app
import core
import marketplace
from marketplace import amazon as am, ciceksepeti as cs
from marketplace.base import (AuthenticationError,ConfigurationError,ForbiddenError,InvalidResponse,
    PaginationError,RateLimitError,RequestTimeout,Response,TransportError)
from marketplace.file_bridge import FileReadAdapter
from marketplace.demo import AmazonDemoTransport,CiceksepetiDemoTransport
from marketplace.__main__ import main,offline_adapter,all_checks
from marketplace.read_http import MAX_BODY

FIXTURES=Path(__file__).parent/"fixtures"
def fixture(name):
    return json.loads((FIXTURES/name).read_text())
def response(value,status=200,retry=None):
    return Response(status,json.dumps(value).encode(),retry)
def token():
    return response({"access_token":"fake-access-token","token_type":"bearer","expires_in":3600})


class NetworkFree(unittest.TestCase):
    def setUp(self):
        guard=patch.object(socket.socket,"connect",side_effect=AssertionError("No network"))
        guard.start(); self.addCleanup(guard.stop)


class AmazonTests(NetworkFree):
    def setUp(self):
        super().setUp()
        self.creds=am.Credentials("DEMOSELLER","fake-client","fake-secret","fake-refresh")
    def adapter(self,*payloads,environment="stage"):
        self.transport=Mock()
        self.transport.exchange.return_value=token()
        self.transport.get.side_effect=payloads
        return am.AmazonAdapter(environment,self.creds,transport=self.transport)
    def test_normalizes_listings_tr_only(self):
        result=self.adapter(response(fixture("amazon-products.json"))).get_products()
        p,q=result.items
        self.assertEqual((p.external_id,p.catalog_id,p.sku,p.stock,p.sale_price,p.currency,p.stock_scope),
            ("DEMO-AM-001","B0DEMO0001","DEMO-AM-001",7,Decimal("149.95"),"TRY","merchant_default"))
        self.assertIsNone(p.barcode); self.assertIsNone(q.stock); self.assertIsNone(q.sale_price)
        self.assertEqual(result.total_elements,2); self.assertIsNone(result.total_pages)
    def test_order_with_distinct_lines_fulfillment(self):
        result=self.adapter(response(fixture("amazon-orders.json"))).get_orders()
        a,b=result.items
        self.assertEqual(a.record_kind,"order")
        self.assertEqual(a.status,"UNSHIPPED")
        self.assertEqual(a.fulfillment_channel,"MERCHANT")
        self.assertEqual(b.fulfillment_channel,"AMAZON")
        self.assertEqual(a.lines[0].external_line_id,"DEMO-AM-LINE-1")
        self.assertEqual(a.lines[0].external_product_id,"B0DEMO0001")
        self.assertIsNone(a.lines[0].barcode)
        self.assertIsNone(result.total_elements)
    def test_order_without_status_unknown(self):
        p=fixture("amazon-orders.json")
        del p["orders"][0]["fulfillment"]
        a=self.adapter(response(p)).get_orders().items[0]
        self.assertEqual(a.status,"UNKNOWN")
    def test_tr_scope_and_no_pii_request(self):
        self.adapter(response(fixture("amazon-orders.json"))).get_orders()
        url,headers,timeout=self.transport.get.call_args.args
        params=parse_qs(urlsplit(url).query)
        self.assertEqual(params["includedData"],["FULFILLMENT"])
        self.assertEqual(params["marketplaceIds"],[am.MARKETPLACE])
        self.assertIn("createdAfter",params); self.assertIn("createdBefore",params)
        self.assertEqual(headers["x-amz-access-token"],"fake-access-token")
        self.assertNotIn("fake-secret",url)
        self.assertEqual(urlsplit(url).path,am.ORDERS_PATH)
    def test_environments_and_token_cache(self):
        for environment in ("stage","production"):
            adapter=self.adapter(response(fixture("amazon-products.json")),response(fixture("amazon-orders.json")),environment=environment)
            adapter.get_products(); adapter.get_orders()
            for call in self.transport.get.call_args_list:
                self.assertEqual(urlsplit(call.args[0]).netloc,am.HOSTS[environment])
            self.transport.exchange.assert_called_once()
    def test_envs_no_fallback(self):
        vals={"AMAZON_STAGE_"+k:v for k,v in zip(("SELLER_ID","CLIENT_ID","CLIENT_SECRET","REFRESH_TOKEN"),
             ("DEMOSELLER","fake-client","fake-secret","fake-refresh"))}
        with patch.dict(os.environ,vals,clear=True):
            self.assertIsInstance(marketplace.create_adapter("Amazon","stage"),am.AmazonAdapter)
            with self.assertRaises(ConfigurationError): marketplace.create_adapter("Amazon","production")
        self.assertNotIn("fake-secret",repr(self.creds))
    def test_invalid_credentials_before_calls(self):
        for args in (("foo/bar","id","secret","refresh"),("seller","","a","b"),("seller","id","x\n","b")):
            with self.assertRaises(ConfigurationError): am.Credentials(*args)
    def test_invalid_params_before_auth(self):
        a=self.adapter()
        for kwargs in (dict(size=21),dict(page=1),dict(page=0,next_page_token="t"),dict(size=True)):
            with self.assertRaises(ConfigurationError): a.get_products(**kwargs)
        for kwargs in (dict(size=101),dict(start_date="bad"),dict(status="WRONG"),
                       dict(start_date="2026-01-01T00:00:00Z",end_date="2026-02-01T00:00:00Z")):
            with self.assertRaises(ConfigurationError): a.get_orders(**kwargs)
        self.transport.exchange.assert_not_called()
    def test_token_exchange_failure_stops_get(self):
        a=self.adapter()
        self.transport.exchange.return_value=Response(401,b"fake-secret")
        with self.assertRaises(AuthenticationError) as e: a.get_products()
        self.assertNotIn("fake-secret",str(e.exception))
        self.transport.get.assert_not_called()
    def test_token_schema_validation(self):
        for payload in ({"access_token":"x","expires_in":True,"token_type":"bearer"},
                        {"access_token":"x","expires_in":3600,"token_type":"invalid"},
                        {"access_token":"\n","expires_in":3600,"token_type":"bearer"},
                        {"access_token":"x","expires_in":3600,"token_type":None}):
            a=self.adapter(); self.transport.exchange.return_value=response(payload)
            with self.assertRaises(InvalidResponse): a.get_products()
            self.transport.get.assert_not_called()
    def test_product_token_pagination(self):
        a=am.AmazonAdapter("stage",self.creds,transport=AmazonDemoTransport())
        self.assertEqual(len(list(a.iter_products(size=1))),2)
        self.assertEqual(len(list(a.iter_orders(size=1))),2)
    def test_order_next_token_preserves_filters(self):
        first=fixture("amazon-orders.json"); first["orders"]=first["orders"][:1]; first["pagination"]={"nextToken":"next+/="}
        second=fixture("amazon-orders.json"); second["orders"]=second["orders"][1:]
        a=self.adapter(response(first),response(second))
        self.assertEqual(len(list(a.iter_orders(size=1))),2)
        q1,q2=[parse_qs(urlsplit(call.args[0]).query) for call in self.transport.get.call_args_list]
        self.assertEqual(q2.pop("paginationToken"),["next+/="]); self.assertEqual(q1,q2)
    def test_repeat_token_and_record(self):
        p=fixture("amazon-products.json"); p["items"]=p["items"][:1]; p["pagination"]={"nextToken":"same"}
        for second in (deepcopy(p),{"numberOfResults":2,"items":fixture("amazon-products.json")["items"][1:],"pagination":{"nextToken":"same"}}):
            a=self.adapter(response(p),response(second))
            with self.assertRaises(PaginationError): list(a.iter_products(size=1))
    def test_listing_limit_and_missing_page(self):
        p=fixture("amazon-products.json"); p["numberOfResults"]=1001
        with self.assertRaises(PaginationError): list(self.adapter(response(p)).iter_products())
        p["numberOfResults"]=3
        with self.assertRaises(PaginationError): list(self.adapter(response(p)).iter_products())
    def test_other_marketplace_rejected(self):
        p=fixture("amazon-products.json"); p["items"][0]["summaries"][0]["marketplaceId"]="wrong"
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_products()
        o=fixture("amazon-orders.json"); o["orders"][0]["salesChannel"]["marketplaceId"]="wrong"
        with self.assertRaises(InvalidResponse): self.adapter(response(o)).get_orders()
    def test_ambiguous_offer_not_guessed(self):
        p=fixture("amazon-products.json"); item=p["items"][0]; item["offers"].append(deepcopy(item["offers"][0]))
        self.assertIsNone(self.adapter(response(p)).get_products().items[0].sale_price)
    def test_foreign_currency_rejected(self):
        p=fixture("amazon-products.json"); p["items"][0]["offers"][0]["price"]["currencyCode"]="USD"
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_products()
    def test_bad_quantities_and_measurement(self):
        for bad in (True,0,"1",-3):
            o=fixture("amazon-orders.json"); o["orders"][0]["orderItems"][0]["quantityOrdered"]=bad
            with self.assertRaises(InvalidResponse): self.adapter(response(o)).get_orders()
        o=fixture("amazon-orders.json"); o["orders"][0]["orderItems"][0]["measurement"]={"value":1.5,"unit":"kg"}
        with self.assertRaises(InvalidResponse): self.adapter(response(o)).get_orders()
    def test_duplicate_amazon_line_id(self):
        o=fixture("amazon-orders.json"); lines=o["orders"][0]["orderItems"]; lines[1]["orderItemId"]=lines[0]["orderItemId"]
        with self.assertRaises(InvalidResponse): self.adapter(response(o)).get_orders()
    def test_pii_removed(self):
        o=fixture("amazon-orders.json"); o["orders"][0].update(buyer={"name":"privacy-marker"},recipient={"address":"privacy-marker"})
        self.assertNotIn("privacy-marker",repr(self.adapter(response(o)).get_orders()))
    def test_amazon_auth_only_post(self):
        t=am.AmazonTransport()
        conn,reply=Mock(),Mock(status=200)
        reply.read.return_value=token().body; reply.getheader.return_value=None; conn.getresponse.return_value=reply
        with patch("http.client.HTTPSConnection",return_value=conn) as cls:
            t.exchange(self.creds,3)
        cls.assert_called_once_with("api.amazon.com",timeout=3)
        args,kwargs=conn.request.call_args
        self.assertEqual(args,("POST","/auth/o2/token"))
        self.assertEqual(parse_qs(kwargs["body"].decode())["grant_type"],["refresh_token"])
        conn.close.assert_called_once()


class CicekTests(NetworkFree):
    def setUp(self):
        super().setUp()
        self.creds=cs.Credentials("fake-key","12345")
    def adapter(self,*payloads,environment="stage"):
        self.transport=Mock()
        self.transport.get.side_effect=payloads
        self.transport.query_orders.side_effect=payloads
        return cs.CiceksepetiAdapter(environment,self.creds,transport=self.transport)
    def test_stock_and_price_aliases(self):
        p=fixture("ciceksepeti-products.json")
        p["products"][0]["TotalPrice"]=139
        a,b=self.adapter(response(p)).get_products().items
        self.assertEqual(a.stock,4); self.assertEqual(a.sale_price,Decimal("139"))
        self.assertIsNone(a.currency); self.assertIsNone(b.stock); self.assertIsNone(b.barcode)
    def test_conflicting_alias_rejected(self):
        p=fixture("ciceksepeti-products.json"); p["products"][0]["TotalPrice"]=140
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_products()
        p=fixture("ciceksepeti-products.json"); p["products"][0]["stock"]=0
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_products()
    def test_stockflag_false_and_unknown_untracked(self):
        p=fixture("ciceksepeti-products.json"); del p["products"][0]["isUseStockQuantity"]
        self.assertIsNone(self.adapter(response(p)).get_products().items[0].stock)
    def test_order_distinct_suborders(self):
        a,b=self.adapter(response(fixture("ciceksepeti-orders.json"))).get_orders().items
        self.assertEqual(a.order_number,b.order_number)
        self.assertNotEqual(a.external_id,b.external_id)
        self.assertEqual(a.record_kind,"order_line")
        self.assertEqual(a.lines[0].quantity,2)
        self.assertEqual(a.lines[0].sku,"DEMO-CS-001")
    def test_product_one_based_page_orders_zero_based(self):
        p=fixture("ciceksepeti-products.json"); p["products"]=p["products"][1:]
        self.adapter(response(p)).get_products(page=1,size=1)
        url,headers,_=self.transport.get.call_args.args
        self.assertEqual(parse_qs(urlsplit(url).query),{"Page":["2"],"PageSize":["1"]})
        self.assertEqual(headers["x-api-key"],"fake-key"); self.assertEqual(headers["User-Agent"],"12345")
        o=fixture("ciceksepeti-orders.json"); o["supplierOrderListWithBranch"]=o["supplierOrderListWithBranch"][1:]
        self.adapter(response(o)).get_orders(page=1,size=1)
        url,headers,_,body=self.transport.query_orders.call_args.args
        self.assertEqual(body["page"],1); self.assertEqual(body["pageSize"],1)
        self.assertEqual(urlsplit(url).path,cs.ORDER_PATH)
    def test_stage_prod_hosts(self):
        for env in ("stage","production"):
            self.adapter(response(fixture("ciceksepeti-products.json")),environment=env).get_products()
            self.assertEqual(urlsplit(self.transport.get.call_args.args[0]).netloc,cs.HOSTS[env])
            self.adapter(response(fixture("ciceksepeti-orders.json")),environment=env).get_orders()
            self.assertEqual(urlsplit(self.transport.query_orders.call_args.args[0]).netloc,cs.HOSTS[env])
    def test_envs_no_fallback(self):
        with patch.dict(os.environ,{"CICEKSEPETI_STAGE_API_KEY":"fake-key","CICEKSEPETI_STAGE_SELLER_ID":"12345"},clear=True):
            self.assertIsInstance(marketplace.create_adapter("Çiçeksepeti","stage"),cs.CiceksepetiAdapter)
            with self.assertRaises(ConfigurationError): marketplace.create_adapter("Çiçeksepeti","production")
        self.assertNotIn("fake-key",repr(self.creds))
    def test_invalid_dates_size_token(self):
        a=self.adapter()
        for kwargs in (dict(size=61),dict(page=-1),dict(next_page_token="x")):
            with self.assertRaises(ConfigurationError): a.get_products(**kwargs)
        for kwargs in (dict(size=101),dict(start_date="x"),dict(status=True),
                dict(start_date="2026-01-01T00:00:00Z",end_date="2026-02-01T00:00:00Z")):
            with self.assertRaises(ConfigurationError): a.get_orders(**kwargs)
        self.transport.get.assert_not_called(); self.transport.query_orders.assert_not_called()
    def test_all_pages_and_duplicate_detection(self):
        a=cs.CiceksepetiAdapter("stage",self.creds,transport=CiceksepetiDemoTransport())
        self.assertEqual(len(list(a.iter_products(size=1))),2)
        self.assertEqual(len(list(a.iter_orders(size=1))),2)
        p=fixture("ciceksepeti-products.json"); p["products"]=p["products"][:1]
        with self.assertRaises(PaginationError): list(self.adapter(response(p),response(p)).iter_products(size=1))
    def test_invalid_envelope_and_quantity(self):
        p=fixture("ciceksepeti-products.json"); p["totalCount"]=3
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_products()
        for v in (True,0,"1"):
            p=fixture("ciceksepeti-orders.json"); p["supplierOrderListWithBranch"][0]["quantity"]=v
            with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_orders()
        p=fixture("ciceksepeti-orders.json"); p["supplierOrderListWithBranch"][0]["quantityUnit"]="kg"
        with self.assertRaises(InvalidResponse): self.adapter(response(p)).get_orders()
    def test_pii_removed(self):
        o=fixture("ciceksepeti-orders.json"); o["supplierOrderListWithBranch"][0].update(receiverAddress="privacy-marker",cardMessage="privacy-marker")
        self.assertNotIn("privacy-marker",repr(self.adapter(response(o)).get_orders()))
    def test_cicek_post_only_read_route(self):
        t=cs.CiceksepetiTransport(); conn,reply=Mock(),Mock(status=200)
        reply.read.return_value=b"{}"; reply.getheader.return_value=None; conn.getresponse.return_value=reply
        path="https://sandbox-apis.ciceksepeti.com"+cs.ORDER_PATH
        with patch("http.client.HTTPSConnection",return_value=conn):
            t.query_orders(path,{"x-api-key":"fake"},3,{"page":0,"pageSize":10,"startDate":"x","endDate":"y"})
        args,kwargs=conn.request.call_args
        self.assertEqual(args,("POST",cs.ORDER_PATH)); self.assertEqual(json.loads(kwargs["body"])["page"],0)
        with self.assertRaises(ConfigurationError): t.query_orders(path,{},3,{"updateStatus":1})
    def test_status_fallback_is_documented_id(self):
        o=fixture("ciceksepeti-orders.json"); del o["supplierOrderListWithBranch"][0]["orderProductStatus"]
        self.assertEqual(self.adapter(response(o)).get_orders().items[0].status,"1")


class SharedAndBridgeTests(NetworkFree):
    def test_exact_method_host_path_allowlist(self):
        for t,method,url in (
            (am.AmazonTransport(),"POST","https://sellingpartnerapi-eu.amazon.com/orders/2026-01-01/orders"),
            (am.AmazonTransport(),"GET","https://api.amazon.com/auth/o2/token"),
            (am.AmazonTransport(),"GET","https://sellingpartnerapi-eu.amazon.com/listings/2021-08-01/items/abc/sku"),
            (am.AmazonTransport(),"GET","https://sellingpartnerapi-eu.amazon.com.evil.test"+am.ORDERS_PATH),
            (am.AmazonTransport(),"GET","http://sellingpartnerapi-eu.amazon.com"+am.ORDERS_PATH),
            (cs.CiceksepetiTransport(),"POST","https://apis.ciceksepeti.com/api/v1/Products"),
            (cs.CiceksepetiTransport(),"POST","https://apis.ciceksepeti.com/api/v1/Order/Cancel"),
            (cs.CiceksepetiTransport(),"GET","https://apis.ciceksepeti.com"+cs.ORDER_PATH),
            (cs.CiceksepetiTransport(),"POST","https://apis.ciceksepeti.com"+cs.ORDER_PATH+"?x=1"),
        ):
            with self.subTest(url=url,method=method),patch("http.client.HTTPSConnection") as conn:
                with self.assertRaises(ConfigurationError): t._send(method,url,{},3)
                conn.assert_not_called()
    def test_transport_error_body_and_redirect_not_read(self):
        conn,reply=Mock(),Mock(status=302); reply.getheader.return_value=None; conn.getresponse.return_value=reply
        with patch("http.client.HTTPSConnection",return_value=conn):
            r=cs.CiceksepetiTransport().get("https://apis.ciceksepeti.com"+cs.PRODUCT_PATH,{},3)
        self.assertEqual(r.body,b""); reply.read.assert_not_called(); conn.close.assert_called_once()
    def test_response_errors_safe(self):
        for code,typ in ((401,AuthenticationError),(403,ForbiddenError),(429,RateLimitError),(500,TransportError),(302,TransportError)):
            t=Mock(); t.get.return_value=Response(code,b"secret-marker","abc")
            a=cs.CiceksepetiAdapter("stage",cs.Credentials("key","123"),transport=t)
            with self.assertRaises(typ) as e: a.get_products()
            self.assertNotIn("secret-marker",str(e.exception))
            t.get.assert_called_once()
    def test_invalid_json_oversize_duplicate_key(self):
        for raw in (b'{"a":1,"a":2}',b"\xff",b'{"a":NaN}',b" "*(MAX_BODY+1)):
            t=Mock(); t.get.return_value=Response(200,raw)
            a=cs.CiceksepetiAdapter("stage",cs.Credentials("key","123"),transport=t)
            with self.assertRaises(InvalidResponse): a.get_products()
    def test_timeout_and_connection_safe(self):
        for exc,typ in ((TimeoutError("secret-marker"),RequestTimeout),(OSError("secret-marker"),TransportError)):
            t=Mock(); t.get.side_effect=exc
            a=cs.CiceksepetiAdapter("stage",cs.Credentials("key","123"),transport=t)
            with self.assertRaises(typ) as e: a.get_products()
            self.assertNotIn("secret-marker",str(e.exception))
    def test_file_bridge_valid(self):
        for slug,channel in (("pazarama","Pazarama"),("getircarsi","GetirÇarşı")):
            a=FileReadAdapter(channel,"stage",FIXTURES/(slug+"-bridge.json"))
            self.assertEqual(a.get_products(size=1).total_elements,2)
            self.assertEqual(a.get_products(size=1,page=1).items[0].stock,None)
            self.assertEqual(a.get_orders().items[0].lines[0].quantity,1)
    def test_file_unsupported_live_even_with_creds(self):
        for channel in ("Pazarama","GetirÇarşı"):
            with self.assertRaises(ConfigurationError): marketplace.create_adapter(channel,"production")
    def _bridge_reject(self,mutation):
        data=fixture("pazarama-bridge.json"); mutation(data)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.json"; path.write_text(json.dumps(data))
            with self.assertRaises(InvalidResponse): FileReadAdapter("Pazarama","stage",path)
    def test_bridge_reject_wrong_format_channel_and_keys(self):
        for mutation in (lambda x:x.update(channel="GetirÇarşı"),lambda x:x.update(format="unknown"),
                lambda x:x["orders"][0].update(receiverAddress="not-allowed"),
                lambda x:x["products"][0].update(unknown="not-allowed")):
            self._bridge_reject(mutation)
    def test_bridge_reject_ambiguous_or_fractional(self):
        for mutation in (lambda x:x["products"][0].update(stock=1.5),lambda x:x["products"][0].update(currency=None),
                lambda x:x["orders"][0]["lines"][0].update(quantity=0.5),
                lambda x:x["orders"][0].update(record_kind="unknown"),
                lambda x:x["products"].append(deepcopy(x["products"][0]))):
            self._bridge_reject(mutation)
    def test_bridge_channel_matching_and_missing_file(self):
        with self.assertRaises(InvalidResponse):
            FileReadAdapter("GetirÇarşı","stage",FIXTURES/"pazarama-bridge.json")
        with self.assertRaises(ConfigurationError):
            FileReadAdapter("Pazarama","stage",FIXTURES/"missing.json")
    def test_batch_all_12_independent(self):
        with patch("sqlite3.connect",side_effect=AssertionError("No db")),self.assertNoLogs(level="DEBUG"):
            r=all_checks()
        self.assertEqual((r["passed"],r["total"],r["live_requests"]),(12,12,0))
        self.assertEqual(sum(x["mode"]=="synthetic-file-bridge" for x in r["checks"]),4)
        self.assertFalse(r["live_verified"])
    def test_batch_failure_reports_and_continues(self):
        real=offline_adapter
        def adapter(slug,*args,**kwargs):
            if slug=="amazon": raise InvalidResponse("secret-marker")
            return real(slug,*args,**kwargs)
        with patch("marketplace.__main__.offline_adapter",side_effect=adapter):
            out=io.StringIO()
            with redirect_stdout(out): self.assertEqual(main(["check-all"]),1)
        result=json.loads(out.getvalue())
        self.assertEqual((result["passed"],result["total"]),(10,12))
        self.assertNotIn("secret-marker",out.getvalue())
    def test_cli_batch_live_disallowed(self):
        with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as e:
            main(["check-all","--live","--environment","production"])
        self.assertEqual(e.exception.code,2)
    def test_cli_defaults_and_file_mode(self):
        for slug in ("amazon","ciceksepeti","pazarama","getircarsi"):
            for resource in ("products","orders"):
                out=io.StringIO()
                with redirect_stdout(out): self.assertEqual(main([resource,"--channel",slug]),0)
                self.assertEqual(json.loads(out.getvalue())["mode"],"synthetic-offline")
        out=io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["orders","--channel","pazarama","--file",str(FIXTURES/"pazarama-bridge.json")]),0)
        self.assertEqual(json.loads(out.getvalue())["mode"],"local-file")
    def test_cli_missing_keys_fail_before_network(self):
        for slug in ("amazon","ciceksepeti","pazarama","getircarsi"):
            with patch.dict(os.environ,{},clear=True),redirect_stderr(io.StringIO()),patch("http.client.HTTPSConnection") as conn:
                self.assertEqual(main(["orders","--channel",slug,"--live","--environment","stage"]),1)
                conn.assert_not_called()
    def test_ui_reports_real_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.sqlite3"; core.init(path); app.handler_for(path,"csrf",0)
            before=path.read_bytes()
            with patch("http.client.HTTPSConnection",side_effect=AssertionError("No network")):
                html=app.page(path,"csrf")
            self.assertIn("v0.9",html); self.assertIn("python3 test_all.py",html)
            self.assertEqual(html.count("Yerel dosya köprüsü · API sözleşmesi bekleniyor"),2)
            self.assertEqual(before,path.read_bytes())


if __name__=="__main__": unittest.main()
