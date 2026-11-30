#!/usr/bin/env python3
"""Explicit bulk read-only API collection; no marketplace mutation or background task.

Configuration check never calls a remote server. Stage never persists data.
Production + --save commits both completed scoped resources for each channel in
a separate API cache, not the catalogue, finances, or simulation.
"""
import argparse
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

import core
import read_workspace as workspace
from marketplace import CHANNELS, create_adapter
from marketplace.__main__ import SCOPES, default_size
from marketplace.base import (AdapterError, AuthenticationError, ConfigurationError, ForbiddenError,
                              InvalidResponse, PaginationError, RateLimitError, RequestTimeout, TransportError)
from marketplace.file_bridge import BRIDGES, FORMAT
from marketplace.read_http import _decode, MAX_BODY

MAX_RESOURCE_BYTES=20*1024*1024
MAX_PAGES=100
SUCCESS={"CONFIGURED","READ_OK","SAVED","FILE_OK","FILE_SAVED"}
MISSING={"MISSING_OR_INVALID_CONFIG","FILE_REQUIRED"}

class AccountMismatch(ValueError):
    pass
class ConcurrentSync(ValueError):
    pass
class SnapshotLimit(ValueError):
    pass

def window(days=7,now=None):
    if type(days) is not int or not 1<=days<=14: raise ValueError("Tarih aralığı 1–14 gün olmalı.")
    end=(now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)-timedelta(minutes=5)
    start=end-timedelta(days=days)
    return start.isoformat().replace("+00:00","Z"),end.isoformat().replace("+00:00","Z")

def _account_hash(slug,adapter):
    # Pin the configured account identifier (not the API token). This prevents
    # accidental local cross-account mixing; it is not remote account attestation.
    creds=adapter._credentials
    identity=creds.merchant_id.lower() if slug=="hepsiburada" else creds.seller_id
    if not isinstance(identity,str) or not identity:
        raise ConfigurationError("Satıcı kimliği eksik.")
    return hashlib.sha256(("commerce-hub-api-account-v1\0"+slug+"\0"+identity).encode()).hexdigest()

def _before(path,channel,identity):
    with core.connect(path) as db:
        db.execute("BEGIN")
        ch=db.execute("SELECT id FROM channels WHERE name=? COLLATE BINARY",(channel,)).fetchone()
        if not ch: raise ValueError("Yerel kanal bulunamadı.")
        pinned=db.execute("SELECT * FROM api_read_accounts WHERE channel_id=?",(ch["id"],)).fetchone()
        if pinned and pinned["identity_hash"]!=identity: raise AccountMismatch("Başka satıcı kimliği.")
        if not pinned and db.execute("SELECT 1 FROM api_read_batches WHERE channel_id=? LIMIT 1",(ch["id"],)).fetchone():
            raise AccountMismatch("Mevcut kopyanın hesap bağı eksik.")
        return ch["id"],pinned["generation"] if pinned else None

def _commit(path,channel_id,identity,generation,batches):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        pinned=db.execute("SELECT * FROM api_read_accounts WHERE channel_id=?",(channel_id,)).fetchone()
        if pinned and pinned["identity_hash"]!=identity: raise AccountMismatch("Başka satıcı kimliği.")
        current=pinned["generation"] if pinned else None
        if generation!=current: raise ConcurrentSync("Kopya daha yeni bir işlemle değişti.")
        if not pinned and db.execute("SELECT 1 FROM api_read_batches WHERE channel_id=? LIMIT 1",(channel_id,)).fetchone():
            raise AccountMismatch("Mevcut kopyanın hesap bağı eksik.")
        result={}
        for resource,scope,values in batches:
            # Include actual scan start/window, even if the content is unchanged.
            bid,added=workspace._save(db,"api",channel_id,resource,scope,values)
            result[resource]={"batch":bid,"records":len(values),"new":added}
        if pinned:
            db.execute("UPDATE api_read_accounts SET generation=generation+1 WHERE channel_id=?",(channel_id,))
        else:
            db.execute("INSERT INTO api_read_accounts(channel_id,identity_hash) VALUES(?,?)",(channel_id,identity))
        return result

def _collect(adapter,slug,resource,start,end,max_pages):
    kwargs=dict(size=default_size(slug,resource),max_pages=max_pages)
    if resource=="orders" and slug!="hepsiburada":
        if slug=="trendyol":
            kwargs.update(start_date=int(datetime.fromisoformat(start.replace("Z","+00:00")).timestamp()*1000),
                          end_date=int(datetime.fromisoformat(end.replace("Z","+00:00")).timestamp()*1000))
        else:
            kwargs.update(start_date=start,end_date=end)
    records=[];size=0;lines=0
    for item in getattr(adapter,"iter_"+resource)(**kwargs):
        if len(records)>=workspace.MAX_ROWS: raise SnapshotLimit("Kaynak satır sınırı; eksik kopya alınmadı.")
        row=asdict(item)
        if resource=="orders":
            lines+=len(row["lines"])
            if lines>workspace.MAX_LINES: raise SnapshotLimit("Sipariş kalemi sınırı.")
        encoded=workspace._canonical(row)
        size+=len(encoded.encode("utf-8"))+1
        if size>MAX_RESOURCE_BYTES: raise SnapshotLimit("Kaynak boyutu sınırı.")
        records.append(json.loads(encoded))
    # Strict schema plus duplicate check across all pages.
    return workspace._normalize(resource,records)

def _scope(slug,resource,start,end,started):
    scope=SCOPES[slug][resource]
    date=f" · sorgu {start} – {end}" if resource=="orders" and slug!="hepsiburada" else ""
    return f"API production okuma · {scope}{date} · tarama {started} · tanımlı sorgu sayfaları"

def _bridge(path,filename,channel,save=False):
    # Explicitly supplied normalized JSON, not a raw vendor response.
    with Path(filename).open("rb") as f:
        raw=f.read(MAX_BODY+1)
    data=_decode(raw)
    if not isinstance(data,dict) or data.get("format")!=FORMAT or data.get("channel")!=channel:
        raise InvalidResponse("Kanal veya dosya biçimi yanlış.")
    _,batches=workspace._parse(raw)
    counts={r:len(values) for r,_,values in batches}
    if save:
        cid,added,repeat=workspace.import_file(path,"bridge.json",raw)
        return "FILE_SAVED",counts
    return "FILE_OK",counts

def _error_code(exc):
    if isinstance(exc,AccountMismatch):return "ACCOUNT_MISMATCH"
    if isinstance(exc,ConcurrentSync):return "CONCURRENT_SYNC"
    if isinstance(exc,SnapshotLimit):return "SNAPSHOT_LIMIT"
    if isinstance(exc,ConfigurationError):return "MISSING_OR_INVALID_CONFIG"
    if isinstance(exc,AuthenticationError):return "HTTP_401"
    if isinstance(exc,ForbiddenError):return "HTTP_403"
    if isinstance(exc,RateLimitError):return "HTTP_429"
    if isinstance(exc,RequestTimeout):return "TIMEOUT"
    if isinstance(exc,PaginationError):return "INCOMPLETE_PAGINATION"
    if isinstance(exc,InvalidResponse):return "INVALID_RESPONSE"
    if isinstance(exc,TransportError):return "TRANSPORT_ERROR"
    if isinstance(exc,sqlite3.Error):return "LOCAL_DATABASE_ERROR"
    if isinstance(exc,OSError):return "LOCAL_FILE_ERROR"
    if isinstance(exc,(ValueError,TypeError,KeyError,RecursionError)):return "INVALID_OR_LOCAL_ERROR"
    return "UNEXPECTED_ERROR"

def run(*,environment,live=False,save=False,db=None,slugs=None,bridges=None,days=7,max_pages=MAX_PAGES,adapter_factory=None):
    """Process all requested channels independently; scope and status only.

    Factory injection is for offline tests. The CLI always uses registered real
    read adapters when --live is supplied. No credentials or source bodies are
    emitted, even on unexpected exceptions.
    """
    if environment not in ("stage","production"):raise ValueError("Ortam seçilmeli.")
    if save and (not live or environment!="production" or db is None):
        raise ValueError("Yalnız açık production okuma + save yerel API kopyası yazabilir.")
    if type(max_pages) is not int or not 1<=max_pages<=MAX_PAGES:raise ValueError("Sayfa sınırı 1–100.")
    start,end=window(days)
    wanted=list(CHANNELS if slugs is None else slugs)
    if not wanted or len(set(wanted))!=len(wanted) or any(s not in CHANNELS for s in wanted):raise ValueError("Geçersiz kanal seçimi.")
    bridges=bridges or {}
    if any(slug not in wanted or CHANNELS.get(slug) not in BRIDGES for slug in bridges):raise ValueError("Geçersiz dosya köprüsü.")
    factory=adapter_factory or create_adapter
    results=[]
    if save:
        core.init(db);workspace.init(db)
    for slug in wanted:
        channel=CHANNELS[slug]
        result={"channel":channel,"mode":"file" if channel in BRIDGES else "api","status":None}
        phase="config"
        try:
            if channel in BRIDGES:
                filename=bridges.get(slug)
                if not filename:
                    result["status"]="FILE_REQUIRED"
                else:
                    phase="file"
                    result["status"],result["records"]=_bridge(db,filename,channel,save)
            else:
                adapter=factory(channel,environment)
                if adapter.environment.value!=environment:
                    raise ConfigurationError("Adaptör ortamı uyuşmuyor.")
                if not live:
                    result["status"]="CONFIGURED"
                else:
                    started=datetime.now(timezone.utc).isoformat(timespec="microseconds")
                    identity=_account_hash(slug,adapter)
                    if save:
                        phase="account"
                        channel_id,generation=_before(db,channel,identity)
                    batches=[]
                    for resource in ("products","orders"):
                        phase=resource
                        values=_collect(adapter,slug,resource,start,end,max_pages)
                        batches.append((resource,_scope(slug,resource,start,end,started),values))
                    result["records"]={r:len(values) for r,_,values in batches}
                    if save:
                        phase="commit"
                        result["snapshots"]=_commit(db,channel_id,identity,generation,batches)
                        result["status"]="SAVED"
                    else:
                        result["status"]="READ_OK"
        except Exception as exc:
            # Never emit the exception repr/message, URL, headers or response.
            status=_error_code(exc)
            if status=="MISSING_OR_INVALID_CONFIG" and phase!="config":status="INVALID_READ_CONFIGURATION"
            result.update(status=status,phase=phase)
            if isinstance(exc,RateLimitError) and type(exc.retry_after) is int and 0<=exc.retry_after<=999999:
                result["retry_after_seconds"]=exc.retry_after
        results.append(result)
    passed=sum(r["status"] in SUCCESS for r in results)
    statuses={r["status"] for r in results}
    verdict="PASS" if passed==len(results) else "INCOMPLETE" if statuses<=SUCCESS|MISSING else "FAIL"
    return {"environment":environment,"mode":"authenticated-read" if live else "config-check",
            "save":save,"order_query_utc":{"start":start,"end":end,"hepsiburada":"unpacked/open scope; no date filter"},
            "results":results,"passed":passed,"total":len(results),"result":verdict,
            "stage_persistent_writes":False,"marketplace_mutation_enabled":False}

# Credential variable names from the existing four adapters, no values printed.
KEYS={
 "trendyol":("TRENDYOL",("SELLER_ID","API_KEY","API_SECRET")),
 "hepsiburada":("HEPSIBURADA",("MERCHANT_ID","USERNAME","SERVICE_KEY","USER_AGENT")),
 "amazon":("AMAZON",("SELLER_ID","CLIENT_ID","CLIENT_SECRET","REFRESH_TOKEN")),
 "ciceksepeti":("CICEKSEPETI",("SELLER_ID","API_KEY")),
}

def _prompt(environment,slugs):
    import getpass
    import warnings
    if not sys.stdin.isatty(): raise ValueError("Gizli anahtar girişi gerçek terminal gerektirir.")
    for slug in slugs:
        if slug not in KEYS: continue
        prefix,fields=KEYS[slug];prefix+="_"+environment.upper()+"_"
        keys=[prefix+f for f in fields]
        if all(os.environ.get(k) for k in keys): continue
        print(f"{CHANNELS[slug]} ({environment}): Bu kanalı atlamak için ilk alanda Enter.",file=sys.stderr)
        values={}
        with warnings.catch_warnings():
            warnings.simplefilter("error",getpass.GetPassWarning)
            for key in keys:
                value=getpass.getpass(f"{key}: ")
                if not value:break
                values[key]=value
        if len(values)==len(keys):
            os.environ.update(values)
        else:
            # Do not use half-entered or preexisting fragments after skip.
            for key in keys:os.environ.pop(key,None)

def main(argv=None):
    parser=argparse.ArgumentParser(description="Esnafci: dört salt-okunur API ve iki yerel dosya köprüsü toplu kontrolü.")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--check-config",action="store_true",help="Ağ yok, yalnız kimlik bilgisi biçim kontrolü (varsayılan).")
    mode.add_argument("--live",action="store_true",help="Gerçek okuma uçlarına bağlan (ortam zorunlu).")
    parser.add_argument("--environment",choices=("stage","production"))
    parser.add_argument("--save",action="store_true",help="Yalnız production: tamamlanan okuma çiftini ayrı API veri alanına kaydet.")
    parser.add_argument("--prompt",action="store_true",help="Eksik anahtarları gizli terminal girişinden al; dosyaya yazmaz.")
    parser.add_argument("--channel",action="append",choices=tuple(CHANNELS),help="Tekrar edilebilir; verilmezse altı kanal.")
    parser.add_argument("--db",default=str(Path(__file__).resolve().parent/"data"/"commerce.sqlite3"))
    parser.add_argument("--pazarama-file")
    parser.add_argument("--getircarsi-file")
    parser.add_argument("--days",type=int,default=7,help="Üç tarih filtreli API için 1–14 gün.")
    parser.add_argument("--max-pages",type=int,default=MAX_PAGES,help="Kaynak başına en fazla 100 sayfa.")
    args=parser.parse_args(argv)
    if args.live and args.environment is None:parser.error("--live için --environment açıkça seçilmeli.")
    if args.save and (not args.live or args.environment!="production"):parser.error("--save yalnız --live --environment production ile.")
    env=args.environment or "stage"
    slugs=args.channel or list(CHANNELS)
    files={s:v for s,v in (("pazarama",args.pazarama_file),("getircarsi",args.getircarsi_file)) if v}
    if len(slugs)!=len(set(slugs)) or not 1<=args.days<=14 or not 1<=args.max_pages<=MAX_PAGES or not set(files)<=set(slugs):
        parser.error("Kanal tekrarı, tarih/sayfa sınırı veya dosya seçimi geçersiz.")
    try:
        if args.prompt:_prompt(env,slugs)
        report=run(environment=env,live=args.live,save=args.save,db=args.db,slugs=slugs,bridges=files,days=args.days,max_pages=args.max_pages)
    except (KeyboardInterrupt,EOFError):
        print("İşlem durduruldu; tamamlanmış önceki kanal kopyaları korunur.",file=sys.stderr);return 130
    except Exception as exc:
        print("İşlem başlatılamadı: "+_error_code(exc),file=sys.stderr);return 1
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print(f"CHECKS={report['passed']}/{report['total']}; MARKETPLACE_MUTATION=NO; RESULT={report['result']}")
    return {"PASS":0,"FAIL":1,"INCOMPLETE":2}[report["result"]]

if __name__=="__main__":
    sys.exit(main())
