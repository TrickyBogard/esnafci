"""Offline normalized financial records; demo and imported records are strictly separate.

No platform-specific accounting or tax assumptions. No external calls.
All amounts are signed integer hundredths of the declared currency.
"""
from collections import defaultdict
from datetime import date
from pathlib import Path
import re
import core
import imports

DATASETS = ("demo","local")
EVENT_TYPES = ("SALE_CREDIT","COMMISSION","SHIPPING","SERVICE","REFUND","DISCOUNT","WITHHOLDING","ADJUSTMENT","OTHER")
NEGATIVE_TYPES = {"COMMISSION","SHIPPING","SERVICE","REFUND","DISCOUNT","WITHHOLDING"}
HEADERS = {
    "orders": ("channel","order_id","line_id","order_date","sku","quantity","currency","gross","seller_discount","unit_cost"),
    "transactions": ("channel","event_id","event_date","currency","order_id","payout_id","kind","amount"),
    "payouts": ("channel","payout_id","paid_date","currency","amount"),
}
SAMPLE_FILES = {k:f"finance-{k}-demo.csv" for k in HEADERS}
SCHEMA = """
CREATE TABLE IF NOT EXISTS fin_orders(
 id INTEGER PRIMARY KEY,
 dataset TEXT NOT NULL CHECK(dataset IN ('demo','local')),
 channel_id INTEGER NOT NULL REFERENCES channels(id),
 order_ref TEXT NOT NULL, order_date TEXT NOT NULL, currency TEXT NOT NULL,
 UNIQUE(dataset,channel_id,order_ref));
CREATE TABLE IF NOT EXISTS fin_lines(
 order_id INTEGER NOT NULL REFERENCES fin_orders(id), line_ref TEXT NOT NULL,
 sku TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
 gross INTEGER NOT NULL CHECK(gross>=0), discount INTEGER NOT NULL CHECK(discount>=0 AND discount<=gross),
 unit_cost INTEGER CHECK(unit_cost>=0), PRIMARY KEY(order_id,line_ref));
CREATE TABLE IF NOT EXISTS fin_events(
 dataset TEXT NOT NULL CHECK(dataset IN ('demo','local')),
 channel_id INTEGER NOT NULL REFERENCES channels(id), event_ref TEXT NOT NULL,
 event_date TEXT NOT NULL, currency TEXT NOT NULL, order_ref TEXT, payout_ref TEXT,
 kind TEXT NOT NULL, amount INTEGER NOT NULL,
 PRIMARY KEY(dataset,channel_id,event_ref));
CREATE TABLE IF NOT EXISTS fin_payouts(
 dataset TEXT NOT NULL CHECK(dataset IN ('demo','local')),
 channel_id INTEGER NOT NULL REFERENCES channels(id), payout_ref TEXT NOT NULL,
 paid_date TEXT NOT NULL, currency TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>=0),
 PRIMARY KEY(dataset,channel_id,payout_ref));
"""
def init(path):
    with core.connect(path) as db:
        db.executescript(SCHEMA)

def dataset_check(dataset):
    if dataset not in DATASETS:
        raise ValueError("Geçersiz finans veri alanı.")
    return dataset

def signed_amount(value):
    s=str(value).strip()
    if s.startswith("-"):
        return -core.amount(s[1:])
    if s.startswith("+"):
        return core.amount(s[1:])
    return core.amount(s)

def day(value):
    value=str(value).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        raise ValueError("Tarih YYYY-MM-DD biçiminde olmalı.")
    return date.fromisoformat(value).isoformat()

def code(value,title="Kimlik",required=True):
    return core.clean(value,title,required=required,limit=100)

def row_values(kind,row):
    channel=core.clean(row[0],"Kanal",limit=80)
    if kind=="orders":
        _,oid,lid,when,sku,qty,cur,gross,discount,cost=row
        oid,lid,sku=code(oid),code(lid),code(sku,"SKU")
        when=day(when); qty=core.count(qty)
        if qty<1 or qty>1_000_000:
            raise ValueError("Adet 1–1000000 arası olmalı.")
        cur=core.currency(cur)
        gross,discount=core.amount(gross),core.amount(discount)
        if discount>gross:
            raise ValueError("İndirim satış tutarını aşamaz.")
        cost=core.amount(cost) if str(cost).strip() else None
        # Bound aggregate multiplication to remain within the integer money range.
        if cost is not None and qty*cost>core.MAX_AMOUNT:
            raise ValueError("Satır maliyeti sınırı aşıldı.")
        return channel,(oid,lid,when,sku,qty,cur,gross,discount,cost)
    if kind=="transactions":
        _,eid,when,cur,oid,pid,event_kind,amount=row
        eid=code(eid); when=day(when);cur=core.currency(cur)
        oid=code(oid,required=False) or None
        pid=code(pid,required=False) or None
        event_kind=event_kind.strip().upper()
        if event_kind not in EVENT_TYPES:
            raise ValueError("Bilinmeyen hareket türü.")
        amount=signed_amount(amount)
        if event_kind=="SALE_CREDIT" and amount<=0:
            raise ValueError("Satış alacağı pozitif olmalı.")
        if event_kind in NEGATIVE_TYPES and amount>=0:
            raise ValueError("Kesinti veya iade tutarı negatif olmalı.")
        if event_kind in ("SALE_CREDIT","REFUND") and not oid:
            raise ValueError("Satış ve iade hareketi için sipariş kimliği gerekli.")
        return channel,(eid,when,cur,oid,pid,event_kind,amount)
    if kind=="payouts":
        _,pid,when,cur,amount=row
        return channel,(code(pid),day(when),core.currency(cur),core.amount(amount))
    raise ValueError("Geçersiz dosya türü.")

def parse(kind, filename, data):
    if kind not in HEADERS or Path(filename).suffix.lower()!=".csv" or not data or len(data)>imports.MAX_BYTES:
        raise ValueError("Geçerli, en fazla 5 MB boyutunda CSV dosyası gerekli.")
    rows=imports.read_csv(data)
    headers=HEADERS[kind]
    try:
        head=next(rows,None)
        if head is None or tuple(x.strip().lower() for x in head)!=headers:
            raise ValueError("CSV başlığı şablonla aynı olmalı: "+", ".join(headers))
        result=[]
        for nr,row in enumerate(rows,2):
            if nr>imports.MAX_ROWS+1:
                raise ValueError("En fazla 5000 satır desteklenir.")
            if not any(str(v).strip() for v in row):
                continue
            try:
                if len(row)!=len(headers):
                    raise ValueError("Eksik veya fazla sütun.")
                result.append(row_values(kind,row))
            except ValueError as ex:
                raise ValueError(f"Satır {nr}: {ex}") from None
    finally:
        rows.close()
    if not result:
        raise ValueError("CSV'de veri yok.")
    return result

def _channel(db,name):
    res=db.execute("SELECT id FROM channels WHERE name=? COLLATE NOCASE",(name,)).fetchone()
    if not res:
        raise ValueError(f"Kanal bulunamadı: {name}. Önce satış kanalı ekleyin.")
    return res["id"]

def _write(db,dataset,kind,rows):
    added,repeated=0,0
    for channel,params in rows:
        cid=_channel(db,channel)
        if kind=="orders":
            oid,lid,when,sku,qty,cur,gross,discount,cost=params
            head=db.execute("SELECT id,order_date,currency FROM fin_orders WHERE dataset=? AND channel_id=? AND order_ref=?",(dataset,cid,oid)).fetchone()
            if head is None:
                hid=db.execute("INSERT INTO fin_orders(dataset,channel_id,order_ref,order_date,currency) VALUES(?,?,?,?,?)",(dataset,cid,oid,when,cur)).lastrowid
            else:
                if (head["order_date"],head["currency"])!=(when,cur):
                    raise ValueError(f"Sipariş kimliği çelişkili tarih/para birimi taşıyor: {oid}")
                hid=head["id"]
            incoming=(sku,qty,gross,discount,cost)
            current=db.execute("SELECT sku,quantity,gross,discount,unit_cost FROM fin_lines WHERE order_id=? AND line_ref=?",(hid,lid)).fetchone()
            if current is not None:
                if tuple(current)!=incoming:
                    raise ValueError(f"Sipariş satırı farklı içerikle tekrar geldi: {oid}/{lid}")
                repeated+=1
                continue
            db.execute("INSERT INTO fin_lines VALUES(?,?,?,?,?,?,?)",(hid,lid,*incoming))
        elif kind=="transactions":
            eid,when,cur,oid,pid,event_kind,amount=params
            incoming=(when,cur,oid,pid,event_kind,amount)
            current=db.execute("SELECT event_date,currency,order_ref,payout_ref,kind,amount FROM fin_events WHERE dataset=? AND channel_id=? AND event_ref=?",(dataset,cid,eid)).fetchone()
            if current is not None:
                if tuple(current)!=incoming:
                    raise ValueError(f"Hareket kimliği farklı içerikle tekrar geldi: {eid}")
                repeated+=1
                continue
            db.execute("INSERT INTO fin_events VALUES(?,?,?,?,?,?,?,?,?)",(dataset,cid,eid,*incoming))
        elif kind=="payouts":
            pid,when,cur,amount=params
            incoming=(when,cur,amount)
            current=db.execute("SELECT paid_date,currency,amount FROM fin_payouts WHERE dataset=? AND channel_id=? AND payout_ref=?",(dataset,cid,pid)).fetchone()
            if current is not None:
                if tuple(current)!=incoming:
                    raise ValueError(f"Ödeme kimliği farklı içerikle tekrar geldi: {pid}")
                repeated+=1
                continue
            db.execute("INSERT INTO fin_payouts VALUES(?,?,?,?,?,?)",(dataset,cid,pid,*incoming))
        else:
            raise ValueError("Geçersiz dosya türü.")
        added+=1
    return added,repeated

def import_file(path,kind,filename,data):
    """User import is always local; no simulated data is copied here."""
    rows=parse(kind,filename,data)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return _write(db,"local",kind,rows)

def load_demo(path,sample_dir):
    batches={}
    for kind,filename in SAMPLE_FILES.items():
        batches[kind]=parse(kind,filename,(Path(sample_dir)/filename).read_bytes())
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        totals=[_write(db,"demo",kind,rows) for kind,rows in batches.items()]
    return sum(x[0] for x in totals),sum(x[1] for x in totals)

def report(path,dataset):
    dataset_check(dataset)
    with core.connect(path) as db:
        db.execute("BEGIN")
        heads=[dict(x) for x in db.execute("""SELECT f.*,c.name AS channel FROM fin_orders f JOIN channels c ON c.id=f.channel_id
                                           WHERE dataset=? ORDER BY order_date DESC,order_ref""",(dataset,))]
        line_map=defaultdict(list)
        for line in db.execute("SELECT l.* FROM fin_lines l JOIN fin_orders o ON l.order_id=o.id WHERE o.dataset=?",(dataset,)):
            line_map[line["order_id"]].append(dict(line))
        events=[dict(x) for x in db.execute("""SELECT f.*,c.name AS channel FROM fin_events f JOIN channels c ON c.id=f.channel_id
                                            WHERE dataset=? ORDER BY event_date DESC,event_ref""",(dataset,))]
        payouts=[dict(x) for x in db.execute("""SELECT f.*,c.name AS channel FROM fin_payouts f JOIN channels c ON c.id=f.channel_id
                                             WHERE dataset=? ORDER BY paid_date DESC,payout_ref""",(dataset,))]
    head_keys={(h["channel_id"],h["currency"],h["order_ref"]) for h in heads}
    payout_keys={(p["channel_id"],p["currency"],p["payout_ref"]) for p in payouts}
    order_events=defaultdict(list); payout_events=defaultdict(list)
    order_currencies=defaultdict(set); payout_currencies=defaultdict(set)
    for event in events:
        key=(event["channel_id"],event["currency"],event["order_ref"])
        pkey=(event["channel_id"],event["currency"],event["payout_ref"])
        if event["order_ref"]:
            order_events[key].append(event)
            order_currencies[(event["channel_id"],event["order_ref"])].add(event["currency"])
            event["order_link"]="MATCHED" if key in head_keys else "UNMATCHED"
        else: event["order_link"]="UNALLOCATED"
        if event["payout_ref"]:
            payout_events[pkey].append(event)
            payout_currencies[(event["channel_id"],event["payout_ref"])].add(event["currency"])
            event["payout_link"]="MATCHED" if pkey in payout_keys else "UNMATCHED"
        else: event["payout_link"]="UNALLOCATED"
    for h in heads:
        lines=line_map[h["id"]]
        h["lines"]=lines
        h["gross"]=sum(x["gross"] for x in lines)
        h["discount"]=sum(x["discount"] for x in lines)
        h["expected"]=h["gross"]-h["discount"]
        h["cost"]=sum(x["quantity"]*x["unit_cost"] for x in lines) if all(x["unit_cost"] is not None for x in lines) else None
        matched=order_events[(h["channel_id"],h["currency"],h["order_ref"])]
        h["recorded_net"]=sum(e["amount"] for e in matched) if matched else None
        credits=[e for e in matched if e["kind"]=="SALE_CREDIT"]
        h["sale_credit"]=sum(e["amount"] for e in credits) if credits else None
        h["credit_delta"]=h["sale_credit"]-h["expected"] if credits else None
        # No contribution claim on absent cost, absent/mismatched sale credit or refund.
        if order_currencies[(h["channel_id"],h["order_ref"])]-{h["currency"]}:
            h["state"]="CURRENCY_REVIEW"; h["contribution"]=None
        elif not matched:
            h["state"]="NO_EVENTS"; h["contribution"]=None
        elif any(e["kind"]=="REFUND" for e in matched):
            h["state"]="REFUND_REVIEW"; h["contribution"]=None
        elif h["cost"] is None:
            h["state"]="COST_UNKNOWN"; h["contribution"]=None
        elif h["sale_credit"] is None or h["credit_delta"]!=0:
            h["state"]="CREDIT_REVIEW"; h["contribution"]=None
        else:
            h["state"]="PROVISIONAL"; h["contribution"]=h["recorded_net"]-h["cost"]
    for p in payouts:
        linked=payout_events[(p["channel_id"],p["currency"],p["payout_ref"])]
        p["recorded_net"]=sum(x["amount"] for x in linked) if linked else None
        p["difference"]=p["amount"]-p["recorded_net"] if linked else None
        if payout_currencies[(p["channel_id"],p["payout_ref"])]-{p["currency"]}:
            p["state"]="CURRENCY_REVIEW"; p["difference"]=None
        else:
            p["state"]="NO_EVENTS" if not linked else "MATCH" if p["difference"]==0 else "DIFFERENCE"
    groups={}
    def group(item):
        key=(item["channel_id"],item["currency"])
        if key not in groups:
            groups[key]={"channel":item["channel"],"currency":item["currency"],"orders":0,"expected":0,"event_count":0,"recorded_net":0,"payout_count":0,"paid":0}
        return groups[key]
    for h in heads:
        g=group(h);g["orders"]+=1;g["expected"]+=h["expected"]
    for x in events:
        g=group(x);g["event_count"]+=1;g["recorded_net"]+=x["amount"]
    for p in payouts:
        g=group(p);g["payout_count"]+=1;g["paid"]+=p["amount"]
    return {"orders":heads,"events":events,"payouts":payouts,"groups":sorted(groups.values(),key=lambda g:(g["channel"],g["currency"]))}
