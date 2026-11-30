"""Offline stock allocation and price preview. No marketplace calls."""
from collections import Counter,defaultdict
import json
import core
import simulation

SCHEMA = """
CREATE TABLE IF NOT EXISTS auto_runs(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL CHECK(source IN ('demo','catalog')),
 created_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS auto_items(
 run_id INTEGER NOT NULL REFERENCES auto_runs(id), sku TEXT NOT NULL,
 name TEXT NOT NULL, currency TEXT NOT NULL, cost INTEGER NOT NULL CHECK(cost>=0),
 available INTEGER NOT NULL CHECK(available>=0), PRIMARY KEY(run_id,sku));
CREATE TABLE IF NOT EXISTS auto_listings(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, sku TEXT NOT NULL,
 channel_id INTEGER NOT NULL REFERENCES channels(id), channel_sku TEXT,
 price INTEGER NOT NULL CHECK(price>=0), mock_stock INTEGER NOT NULL CHECK(mock_stock>=0),
 discount INTEGER NOT NULL CHECK(discount>=0), shipping INTEGER NOT NULL CHECK(shipping>=0),
 other INTEGER NOT NULL CHECK(other>=0), rate_bps INTEGER CHECK(rate_bps BETWEEN 0 AND 9999),
 minimum INTEGER CHECK(minimum>=0), target_price INTEGER CHECK(target_price>0),
 UNIQUE(run_id,sku,channel_id), FOREIGN KEY(run_id,sku) REFERENCES auto_items(run_id,sku));
CREATE TABLE IF NOT EXISTS auto_plans(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES auto_runs(id), revision INTEGER NOT NULL,
 mode TEXT NOT NULL, buffer INTEGER NOT NULL, max_change_bps INTEGER NOT NULL,
 created_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('READY','BLOCKED','APPLIED','STALE')),
 payload TEXT NOT NULL, applied_at TEXT);
"""
def init(path):
    with core.connect(path) as db: db.executescript(SCHEMA)

def _run(db,rid):
    rid=core.count(rid)
    result=db.execute("SELECT * FROM auto_runs WHERE id=?",(rid,)).fetchone()
    if not result: raise ValueError("Otomasyon oturumu bulunamadı.")
    return result

def _create(db,source):
    return db.execute("INSERT INTO auto_runs(source,created_at) VALUES(?,?)",(source,simulation.now())).lastrowid

def create_demo(path):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        rid=_create(db,"demo")
        db.execute("INSERT INTO auto_items VALUES(?,?,?,?,?,?)",(rid,"AUTO-DEMO-1","Örnek ürün", "TRY",6500,1))
        for name,p in [("Trendyol",15000),("Hepsiburada",12000)]:
            row=db.execute("SELECT id FROM channels WHERE name=?",(name,)).fetchone()
            if row is None: raise ValueError("Örnek kanallar bulunamadı.")
            db.execute("""INSERT INTO auto_listings(run_id,sku,channel_id,channel_sku,price,mock_stock,discount,shipping,other,rate_bps,minimum)
                          VALUES(?,?,?,?,?,1,0,1500,500,1000,3500)""",(rid,"AUTO-DEMO-1",row["id"],f"AUTO-{row['id']}",p))
    return rid

def create_catalog(path):
    """Copy current local items and offers; initial channel stock is an explicit zero mock baseline."""
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM offers LIMIT 1").fetchone():
            raise ValueError("Önce katalogdaki ürünlere kanal fiyat kaydı ekleyin.")
        rid=_create(db,"catalog")
        db.execute("""INSERT INTO auto_items(run_id,sku,name,currency,cost,available)
                      SELECT ?,sku,name,currency,cost,stock FROM products WHERE EXISTS
                      (SELECT 1 FROM offers WHERE offers.sku=products.sku)""",(rid,))
        db.execute("""INSERT INTO auto_listings(run_id,sku,channel_id,channel_sku,price,mock_stock,discount,shipping,other)
                      SELECT ?,sku,channel_id,channel_sku,price,0,discount,shipping,other FROM offers""",(rid,))
    return rid

def pct(value,limit):
    bps=core.amount(value)
    if bps>limit: raise ValueError("Yüzde sınırı aşıldı.")
    return bps

def config(path,listing_id,rate,minimum,target_price):
    lid=core.count(listing_id)
    bps=pct(rate,9999) if str(rate).strip() else None
    least=core.amount(minimum) if str(minimum).strip() else None
    target=core.amount(target_price) if str(target_price).strip() else None
    if target==0: raise ValueError("Hedef fiyat sıfır olamaz.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM auto_listings WHERE id=?",(lid,)).fetchone()
        if not row: raise ValueError("Test kanal kaydı bulunamadı.")
        old=(row["rate_bps"],row["minimum"],row["target_price"])
        if old!=(bps,least,target):
            db.execute("UPDATE auto_listings SET rate_bps=?,minimum=?,target_price=? WHERE id=?",(bps,least,target,lid))
            db.execute("UPDATE auto_runs SET revision=revision+1 WHERE id=?",(row["run_id"],))
        return row["run_id"]

def set_stock(path,run_id,sku,available):
    rid=core.count(run_id); qty=core.count(available)
    sku=core.clean(sku,"SKU",limit=100)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        _run(db,rid)
        row=db.execute("SELECT available FROM auto_items WHERE run_id=? AND sku=?",(rid,sku)).fetchone()
        if not row: raise ValueError("Oturumda SKU bulunamadı.")
        if row["available"]!=qty:
            db.execute("UPDATE auto_items SET available=? WHERE run_id=? AND sku=?",(qty,rid,sku))
            db.execute("UPDATE auto_runs SET revision=revision+1 WHERE id=?",(rid,))
    return rid

def contribution(price,discount,rate_bps,cost,shipping,other):
    if price<discount or not 0<=rate_bps<10000:
        raise ValueError("Fiyat/indirim veya komisyon varsayımı hatalı.")
    after=price-discount
    commission=(after*rate_bps+5000)//10000
    return after-commission-cost-shipping-other

def price_floor(discount,rate_bps,cost,shipping,other,minimum):
    """Lowest positive cent price with rounded commission and chosen contribution."""
    if not 0<=rate_bps<10000: raise ValueError("Komisyon %100'den küçük olmalı.")
    lo=max(1,discount); hi=core.MAX_AMOUNT
    if lo>hi or contribution(hi,discount,rate_bps,cost,shipping,other)<minimum:
        raise ValueError("Hedef katkıyı sağlayan fiyat hesaplama sınırını aşıyor.")
    while lo<hi:
        mid=(lo+hi)//2
        if contribution(mid,discount,rate_bps,cost,shipping,other)>=minimum: hi=mid
        else: lo=mid+1
    return lo

def _state(db,rid):
    items=[dict(x) for x in db.execute("SELECT * FROM auto_items WHERE run_id=? ORDER BY sku",(rid,))]
    listings=[dict(x) for x in db.execute("""SELECT l.*,c.name AS channel FROM auto_listings l JOIN channels c ON c.id=l.channel_id
                                              WHERE run_id=? ORDER BY sku,channel_id""",(rid,))]
    return items,listings

def compute(items,listings,mode,buffer,max_change_bps):
    if mode not in ("stock","both"): raise ValueError("Geçersiz plan türü.")
    by_sku=defaultdict(list)
    keys=Counter((r["channel_id"],r["channel_sku"]) for r in listings if r["channel_sku"])
    for l in listings: by_sku[l["sku"]].append(l)
    proposals=[]
    for item in items:
        ls=by_sku[item["sku"]]
        if not ls: continue
        sellable=max(0,item["available"]-buffer)
        base,remainder=divmod(sellable,len(ls))
        for index,l in enumerate(ls):
            issues=[]
            if not l["channel_sku"]: issues.append("MAPPING_MISSING")
            elif keys[(l["channel_id"],l["channel_sku"])]>1: issues.append("MAPPING_DUPLICATE")
            new_stock=base+(index<remainder)
            new_price=l["price"];predicted=None;floor=None
            if mode=="stock" and new_stock>0 and new_price<=0:
                issues.append("INVALID_PRICE")
            if mode=="both":
                if l["rate_bps"] is None or l["minimum"] is None:
                    issues.append("PRICE_INPUT_UNKNOWN")
                else:
                    try:
                        args=(l["discount"],l["rate_bps"],item["cost"],l["shipping"],l["other"])
                        floor=price_floor(*args,l["minimum"])
                        new_price=l["target_price"] if l["target_price"] is not None else floor
                        if new_price<=0 or new_price<l["discount"]:
                            issues.append("INVALID_PRICE")
                        else:
                            predicted=contribution(new_price,*args)
                            if predicted<l["minimum"]: issues.append("BELOW_MINIMUM")
                        if new_price!=l["price"] and (l["price"]==0 or abs(new_price-l["price"])*10000>l["price"]*max_change_bps):
                            issues.append("CHANGE_LIMIT")
                    except ValueError:
                        issues.append("PRICE_UNREACHABLE")
            proposals.append({"listing_id":l["id"],"sku":l["sku"],"channel":l["channel"],"channel_sku":l["channel_sku"],
                              "currency":item["currency"],"old_stock":l["mock_stock"],"new_stock":new_stock,
                              "old_price":l["price"],"new_price":new_price,"floor":floor,"contribution":predicted,"issues":issues})
    return proposals

def preview(path,run_id,mode,buffer,max_change_pct):
    rid=core.count(run_id);buffer=core.count(buffer);limit=pct(max_change_pct,10000)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        run=_run(db,rid)
        items,listings=_state(db,rid)
        proposals=compute(items,listings,mode,buffer,limit)
        if not proposals: raise ValueError("Planlanacak test kanal kaydı yok.")
        status="BLOCKED" if any(row["issues"] for row in proposals) else "READY"
        pid=db.execute("""INSERT INTO auto_plans(run_id,revision,mode,buffer,max_change_bps,created_at,status,payload)
                           VALUES(?,?,?,?,?,?,?,?)""",(rid,run["revision"],mode,buffer,limit,simulation.now(),status,json.dumps(proposals,ensure_ascii=False,sort_keys=True))).lastrowid
    return pid,status

def apply(path,plan_id):
    pid=core.count(plan_id)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        p=db.execute("SELECT * FROM auto_plans WHERE id=?",(pid,)).fetchone()
        if not p: raise ValueError("Plan bulunamadı.")
        rid=p["run_id"]
        run=_run(db,rid)
        if p["status"]=="APPLIED": return rid,"DUPLICATE"
        if p["status"] in ("BLOCKED","STALE"): return rid,p["status"]
        items,listings=_state(db,rid)
        snapshot=json.loads(p["payload"])
        if p["revision"]!=run["revision"] or snapshot!=compute(items,listings,p["mode"],p["buffer"],p["max_change_bps"]):
            db.execute("UPDATE auto_plans SET status='STALE' WHERE id=?",(pid,))
            return rid,"STALE"
        if any(x["issues"] for x in snapshot):
            db.execute("UPDATE auto_plans SET status='BLOCKED' WHERE id=?",(pid,))
            return rid,"BLOCKED"
        for x in snapshot:
            db.execute("UPDATE auto_listings SET mock_stock=?,price=? WHERE id=? AND run_id=?",
                       (x["new_stock"],x["new_price"],x["listing_id"],rid))
        db.execute("UPDATE auto_plans SET status='APPLIED',applied_at=? WHERE id=?",(simulation.now(),pid))
        db.execute("UPDATE auto_runs SET revision=revision+1 WHERE id=?",(rid,))
    return rid,"APPLIED"

def read(path,run_id=None):
    with core.connect(path) as db:
        db.execute("BEGIN")
        runs=[dict(x) for x in db.execute("SELECT * FROM auto_runs ORDER BY id DESC")]
        if not runs: return runs,None,[],[],[]
        rid=core.count(run_id) if run_id is not None else runs[0]["id"]
        run=dict(_run(db,rid))
        items,listings=_state(db,rid)
        plans=[dict(x) for x in db.execute("SELECT * FROM auto_plans WHERE run_id=? ORDER BY id DESC",(rid,))]
        for p in plans:
            p["rows"]=json.loads(p["payload"])
            p["display_status"]="STALE" if p["status"]=="READY" and p["revision"]!=run["revision"] else p["status"]
    return runs,run,items,listings,plans
