"""Offline orders and inventory snapshots; never changes real catalog or channel offers."""
from collections import Counter
from datetime import datetime, timezone
import core

SCHEMA = """
CREATE TABLE IF NOT EXISTS sim_runs(
 id INTEGER PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sim_stock(
 run_id INTEGER NOT NULL REFERENCES sim_runs(id),
 sku TEXT NOT NULL REFERENCES products(sku),
 name TEXT NOT NULL, barcode TEXT,
 initial_stock INTEGER NOT NULL CHECK(initial_stock>=0),
 available INTEGER NOT NULL CHECK(available>=0 AND available<=initial_stock),
 PRIMARY KEY(run_id,sku));
CREATE TABLE IF NOT EXISTS sim_orders(
 id INTEGER PRIMARY KEY,
 run_id INTEGER NOT NULL REFERENCES sim_runs(id),
 channel_id INTEGER NOT NULL REFERENCES channels(id),
 external_id TEXT NOT NULL, order_number TEXT NOT NULL,
 source TEXT NOT NULL CHECK(source IN ('manual','trendyol_fixture')),
 status TEXT NOT NULL CHECK(status IN ('ACCEPTED','CANCELLED')),
 created_at TEXT NOT NULL, cancelled_at TEXT,
 UNIQUE(run_id,channel_id,external_id));
CREATE TABLE IF NOT EXISTS sim_lines(
 order_id INTEGER NOT NULL REFERENCES sim_orders(id),
 sku TEXT NOT NULL REFERENCES products(sku),
 qty INTEGER NOT NULL CHECK(qty>0),
 PRIMARY KEY(order_id,sku));
"""
def init(path):
    with core.connect(path) as db:
        db.executescript(SCHEMA)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def create_run(path):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            raise ValueError("Önce ürün kataloğuna kayıt ekleyin.")
        rid=db.execute("INSERT INTO sim_runs(created_at) VALUES(?)",(now(),)).lastrowid
        db.execute("INSERT INTO sim_stock(run_id,sku,name,barcode,initial_stock,available) SELECT ?,sku,name,barcode,stock,stock FROM products",(rid,))
    return rid

def normalized_lines(lines):
    summed=Counter()
    for sku,qty in lines:
        sku=core.clean(sku,"SKU",limit=100)
        qty=core.count(qty)
        if qty<1:
            raise ValueError("Sipariş adedi en az 1 olmalı.")
        summed[sku]+=qty
        if summed[sku]>999_999_999:
            raise ValueError("Sipariş adedi sınırı aşıldı.")
    if not summed:
        raise ValueError("Sipariş satırı boş.")
    return sorted(summed.items())

def _place(db, run_id, channel_id, external_id, order_number, source, lines):
    """Called in BEGIN IMMEDIATE; all lines or none."""
    lines=normalized_lines(lines)
    rid,cid=core.count(run_id),core.count(channel_id)
    external_id=core.clean(external_id,"Sipariş/paket kimliği",limit=100)
    order_number=core.clean(order_number,"Sipariş numarası",limit=100)
    if not db.execute("SELECT 1 FROM sim_runs WHERE id=?",(rid,)).fetchone():
        raise ValueError("Test oturumu bulunamadı.")
    if not db.execute("SELECT 1 FROM channels WHERE id=?",(cid,)).fetchone():
        raise ValueError("Kanal bulunamadı.")
    old=db.execute("SELECT * FROM sim_orders WHERE run_id=? AND channel_id=? AND external_id=?",(rid,cid,external_id)).fetchone()
    if old:
        saved=[tuple(r) for r in db.execute("SELECT sku,qty FROM sim_lines WHERE order_id=? ORDER BY sku",(old["id"],))]
        if saved!=lines or old["order_number"]!=order_number or old["source"]!=source:
            raise ValueError("Aynı sipariş/paket kimliği farklı içerikle geldi. Stok değiştirilmedi.")
        return old["id"],"DUPLICATE"
    for sku,qty in lines:
        row=db.execute("SELECT available FROM sim_stock WHERE run_id=? AND sku=?",(rid,sku)).fetchone()
        if row is None:
            raise ValueError(f"SKU test oturumunda yok: {sku}")
        if row["available"]<qty:
            raise ValueError(f"Yetersiz test stoku: {sku}. Kayıt yapılmadı.")
    oid=db.execute("""INSERT INTO sim_orders(run_id,channel_id,external_id,order_number,source,status,created_at)
                      VALUES(?,?,?,?,?,'ACCEPTED',?)""",(rid,cid,external_id,order_number,source,now())).lastrowid
    for sku,qty in lines:
        db.execute("INSERT INTO sim_lines VALUES(?,?,?)",(oid,sku,qty))
        db.execute("UPDATE sim_stock SET available=available-? WHERE run_id=? AND sku=?",(qty,rid,sku))
    return oid,"ACCEPTED"

def place_manual(path,run_id,channel_id,external_id,sku,qty):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return _place(db,run_id,channel_id,external_id,external_id,"manual",[(sku,qty)])

def parse_trendyol_fixture(payload):
    """Limited synthetic Created package, based on documented v2 fields.
    Live package splitting, pagination, financial data, and status updates are not implemented.
    """
    try:
        content=payload["content"]
        if not isinstance(content,list) or len(content)!=1:
            raise ValueError("Test JSON'u tam bir adet paket içermeli.")
        package=content[0]
        if package["status"]!="Created":
            raise ValueError("Bu simülasyon yalnızca Created durumunu kabul eder.")
        pid=package["shipmentPackageId"]
        if type(pid) is not int or pid<=0:
            raise ValueError("shipmentPackageId pozitif tam sayı olmalı.")
        order=package["orderNumber"]
        if not isinstance(order,str):
            raise ValueError("orderNumber metin olmalı.")
        lines=[]
        raw=package["lines"]
        if not isinstance(raw,list) or not 1<=len(raw)<=100:
            raise ValueError("Geçersiz paket satırları.")
        for line in raw:
            barcode=line["barcode"]
            qty=line["quantity"]
            if not isinstance(barcode,str) or not barcode.strip() or type(qty) is not int or not 1<=qty<=999_999_999:
                raise ValueError("Satırda barkod veya adet hatalı.")
            lines.append((core.clean(barcode,"Barkod",limit=100),qty))
        return str(pid),core.clean(order,"Sipariş numarası",limit=100),lines
    except (KeyError,TypeError,IndexError):
        raise ValueError("Trendyol test JSON alanları eksik veya hatalı.") from None

def place_trendyol_fixture(path,run_id,payload):
    ext,number,barcode_lines=parse_trendyol_fixture(payload)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        channel=db.execute("SELECT id FROM channels WHERE name=? COLLATE NOCASE",("Trendyol",)).fetchone()
        if channel is None:
            raise ValueError("Trendyol kanalı bulunamadı.")
        mapped=[]
        for barcode,qty in barcode_lines:
            matches=db.execute("""SELECT sku FROM sim_stock WHERE barcode=? AND run_id=?""",(barcode,core.count(run_id))).fetchall()
            if len(matches)!=1:
                raise ValueError(f"Barkod test kataloğunda tekil değil veya bulunamadı: {barcode}")
            mapped.append((matches[0]["sku"],qty))
        return _place(db,run_id,channel["id"],ext,number,"trendyol_fixture",mapped)

def cancel(path,order_id):
    oid=core.count(order_id)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        order=db.execute("SELECT * FROM sim_orders WHERE id=?",(oid,)).fetchone()
        if not order:
            raise ValueError("Test siparişi bulunamadı.")
        if order["status"]=="CANCELLED":
            return "DUPLICATE"
        for line in db.execute("SELECT sku,qty FROM sim_lines WHERE order_id=?",(oid,)):
            db.execute("UPDATE sim_stock SET available=available+? WHERE run_id=? AND sku=?",(line["qty"],order["run_id"],line["sku"]))
        db.execute("UPDATE sim_orders SET status='CANCELLED',cancelled_at=? WHERE id=?",(now(),oid))
        return "CANCELLED"

def read(path,run_id=None):
    with core.connect(path) as db:
        runs=[dict(x) for x in db.execute("SELECT * FROM sim_runs ORDER BY id DESC")]
        if not runs:
            return runs, None, [], []
        rid=core.count(run_id) if run_id is not None else runs[0]["id"]
        if not any(r["id"]==rid for r in runs):
            raise ValueError("Test oturumu bulunamadı.")
        stock=[dict(r) for r in db.execute("""SELECT * FROM sim_stock WHERE run_id=? ORDER BY name,sku""",(rid,))]
        orders=[dict(r) for r in db.execute("""SELECT o.*,c.name AS channel_name FROM sim_orders o JOIN channels c ON c.id=o.channel_id
                                             WHERE o.run_id=? ORDER BY o.id DESC""",(rid,))]
        for order in orders:
            order["lines"]=[dict(r) for r in db.execute("SELECT sku,qty FROM sim_lines WHERE order_id=? ORDER BY sku",(order["id"],))]
    return runs,rid,stock,orders
