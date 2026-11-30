"""Explicit CLI reads. Default entirely offline; all-channel check cannot use live."""
import argparse
from dataclasses import asdict
from decimal import Decimal
import json
from pathlib import Path
import secrets
import sys

from . import CHANNELS, create_adapter
from .base import AdapterError, ConfigurationError
from .demo import DemoTransport, HepsiburadaDemoTransport, AmazonDemoTransport, CiceksepetiDemoTransport
from .hepsiburada import Credentials as HBCredentials, HepsiburadaAdapter
from .trendyol import Credentials, TrendyolAdapter
from .amazon import AmazonAdapter, Credentials as AmazonCredentials
from .ciceksepeti import CiceksepetiAdapter, Credentials as CSCredentials
from .file_bridge import BRIDGES, FileReadAdapter

SCOPES={
    "trendyol":{"products":"approved_variants","orders":"shipment_packages"},
    "hepsiburada":{"products":"matched_catalogue_metadata","orders":"paid_open_unpacked_order_lines"},
    "amazon":{"products":"tr_listings_b2c_merchant_default_stock","orders":"tr_orders"},
    "ciceksepeti":{"products":"seller_listings","orders":"supplier_order_lines"},
    "pazarama":{"products":"normalized_local_file","orders":"normalized_local_file"},
    "getircarsi":{"products":"normalized_local_file","orders":"normalized_local_file"},
}

def offline_adapter(slug, environment="stage", file=None):
    channel=CHANNELS[slug]
    if file is not None and channel not in BRIDGES:
        raise ConfigurationError("Dosya köprüsü bu komutta yalnız Pazarama ve GetirÇarşı için.")
    if channel in BRIDGES:
        path=file or Path(__file__).resolve().parent.parent/"tests"/"fixtures"/(slug+"-bridge.json")
        return FileReadAdapter(channel,environment,path)
    if slug=="hepsiburada":
        return HepsiburadaAdapter(environment,HBCredentials(
            "00000000-0000-0000-0000-000000000001","synthetic",secrets.token_urlsafe(24),"CommerceHubSynthetic"),
            transport=HepsiburadaDemoTransport())
    if slug=="amazon":
        return AmazonAdapter(environment,AmazonCredentials("DEMOSELLER","synthetic-client","synthetic-secret","synthetic-refresh"),
                             transport=AmazonDemoTransport())
    if slug=="ciceksepeti":
        return CiceksepetiAdapter(environment,CSCredentials("synthetic-key","999999"),
                                  transport=CiceksepetiDemoTransport())
    return TrendyolAdapter(environment,Credentials("99999999",secrets.token_urlsafe(24),secrets.token_urlsafe(24)),
                           transport=DemoTransport())

def default_size(slug,resource):
    return {"amazon":20,"ciceksepeti":60}.get(slug,100) if resource=="products" else 100

def all_checks():
    """Run independent checks for all six; a failed resource cannot hide others."""
    results=[]
    for slug,channel in CHANNELS.items():
        for resource in ("products","orders"):
            entry={"channel":channel,"resource":resource,"mode":"synthetic-file-bridge" if channel in BRIDGES else "synthetic-offline"}
            try:
                adapter=offline_adapter(slug)
                # Read all supported synthetic pages. Trendyol fixtures contain only page 0.
                if slug in ("amazon","ciceksepeti"):
                    value=list(getattr(adapter,"iter_"+resource)(size=1,max_pages=10))
                else:
                    value=getattr(adapter,"get_"+resource)(size=default_size(slug,resource)).items
                if not value:
                    raise ConfigurationError("Sentetik kontrol beklenen örnek kaydı döndürmedi.")
                entry.update(result="PASS", records=len(value))
            except Exception as exc:
                # Do not print arbitrary exception strings, credentials or remote bodies.
                entry.update(result="FAIL", error_type=type(exc).__name__)
            results.append(entry)
    return {"mode":"offline-all-channel-check","checks":results,
            "passed":sum(x["result"]=="PASS" for x in results),"total":len(results),
            "live_requests":0,"live_verified":False}

def main(argv=None):
    parser=argparse.ArgumentParser(description="Esnafci salt-okunur bağlantılar; varsayılan çevrimdışı.")
    parser.add_argument("resource",choices=("products","orders","check-all"))
    parser.add_argument("--channel",choices=tuple(CHANNELS),default="trendyol")
    parser.add_argument("--environment",choices=("stage","production"))
    parser.add_argument("--live",action="store_true",help="Açıkça gerçek okuma/kimlik doğrulama isteği yapar.")
    parser.add_argument("--page",type=int,default=0)
    parser.add_argument("--size",type=int)
    parser.add_argument("--file",help="Yerel normalleştirilmiş JSON (Pazarama/GetirÇarşı).")
    parser.add_argument("--start-date",help="Amazon/Çiçeksepeti: ISO UTC başlangıç.")
    parser.add_argument("--end-date",help="Amazon/Çiçeksepeti: ISO UTC bitiş.")
    args=parser.parse_args(argv)
    if args.resource=="check-all":
        if args.live or args.file is not None or args.environment is not None or args.page or args.size is not None or args.start_date or args.end_date:
            parser.error("check-all yalnız çevrimdışı, sabit sentetik örnekleri kullanır.")
        result=all_checks()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return int(result["passed"]!=result["total"])
    if args.live and args.environment is None:
        parser.error("Gerçek okuma için --environment stage veya production açıkça seçilmeli.")
    if args.live and args.file is not None:
        parser.error("Yerel dosya ve canlı okuma birlikte kullanılamaz.")
    if (args.start_date is not None or args.end_date is not None) and (
            args.resource!="orders" or args.channel not in ("amazon","ciceksepeti")):
        parser.error("ISO UTC tarih filtresi yalnız Amazon/Çiçeksepeti siparişlerinde desteklenir.")
    try:
        channel=CHANNELS[args.channel]
        adapter=(create_adapter(channel,args.environment) if args.live else
                 offline_adapter(args.channel,args.environment or "stage",args.file))
        size=args.size if args.size is not None else default_size(args.channel,args.resource)
        options=dict(page=args.page,size=size)
        if args.start_date is not None or args.end_date is not None:
            options.update(start_date=args.start_date,end_date=args.end_date)
        # Amazon tokens intentionally never printed; multi-page reading is programmatic.
        result=getattr(adapter,"get_"+args.resource)(**options)
        output={"mode":("live-read" if args.live else "local-file" if args.file else "synthetic-offline"),
                "channel":channel,"scope":SCOPES[args.channel][args.resource],
                "environment":adapter.environment.value,"page":result.page,"size":result.size,
                "total_pages":result.total_pages,"total_elements":result.total_elements,
                "has_next_page_token":bool(result.next_page_token),"items":[asdict(item) for item in result.items]}
        print(json.dumps(output,ensure_ascii=False,indent=2,default=lambda v:str(v) if isinstance(v,Decimal) else None))
        return 0
    except AdapterError as exc:
        print(str(exc),file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
