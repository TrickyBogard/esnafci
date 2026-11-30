"""Local snapshots of normalized marketplace reads. No stock or money mutation."""
from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import core
from marketplace import CHANNELS
from marketplace.base import AdapterError, InvalidResponse
from marketplace.file_bridge import FORMAT, _keys, _order, _product
from marketplace.read_http import _decode, integer, obj, rows, string

MAX_ROWS = 5000
MAX_HISTORY = 20
MAX_LINES = 20000
PAGE_SIZE = 40
SCHEMA = """
CREATE TABLE IF NOT EXISTS read_batches(
 id INTEGER PRIMARY KEY,
 dataset TEXT NOT NULL CHECK(dataset IN ('demo','local')),
 channel_id INTEGER NOT NULL REFERENCES channels(id),
 resource TEXT NOT NULL CHECK(resource IN ('products','orders')),
 source TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS read_batch_lookup ON read_batches(dataset,channel_id,resource,id DESC);
CREATE TABLE IF NOT EXISTS read_links(
 dataset TEXT NOT NULL CHECK(dataset IN ('demo','local')),
 channel_id INTEGER NOT NULL REFERENCES channels(id),
 external_id TEXT NOT NULL, local_sku TEXT NOT NULL REFERENCES products(sku),
 identity TEXT NOT NULL,
 PRIMARY KEY(dataset,channel_id,external_id),
 UNIQUE(dataset,channel_id,local_sku)
);
"""

def _prune_table(db, table):
    # Retain only the 20 newest normalized snapshots per dataset/channel/resource.
    db.execute(
        f"""DELETE FROM {table}
            WHERE id IN (
                SELECT old.id FROM {table} AS old
                WHERE (
                    SELECT COUNT(*) FROM {table} AS newer
                    WHERE newer.dataset=old.dataset
                      AND newer.channel_id=old.channel_id
                      AND newer.resource=old.resource
                      AND newer.id>old.id
                ) >= ?
            )""",
        (MAX_HISTORY,),
    )


def init(path):
    with core.connect(path) as db:
        db.executescript(SCHEMA)
        # Parallel tables preserve the exact v0.8 schema and isolate direct
        # authenticated reads from demo and user-declared files.
        api_schema=SCHEMA.replace("read_batches","api_read_batches").replace("read_links","api_read_links").replace("read_batch_lookup","api_read_batch_lookup").replace("IN ('demo','local')","IN ('api')")
        db.executescript(api_schema)
        db.execute("""CREATE TABLE IF NOT EXISTS api_read_accounts(
            channel_id INTEGER PRIMARY KEY REFERENCES channels(id),
            identity_hash TEXT NOT NULL,
            generation INTEGER NOT NULL DEFAULT 1,
            confirmed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""")
        _prune_table(db, "read_batches")
        _prune_table(db, "api_read_batches")

def _dataset(value):
    if value not in ("demo","local","api"):
        raise ValueError("Geçersiz veri alanı.")
    return value

def _tables(dataset):
    return ("api_read_batches","api_read_links") if _dataset(dataset)=="api" else ("read_batches","read_links")

def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",",":"), default=lambda v: str(v) if isinstance(v,Decimal) else None)

def _normalize(resource, items):
    items=rows(items)
    if len(items)>MAX_ROWS:
        raise InvalidResponse("Bir kaynakta en fazla 5000 kayıt bulunabilir.")
    normalized=[]
    line_count=0
    if resource=="products":
        for row in items:
            _keys(row,("external_id","title","sku","barcode","stock","sale_price","currency","catalog_id","stock_scope"))
            base={k:v for k,v in row.items() if k not in ("catalog_id","stock_scope")}
            # Some existing API reads do not provide currency. Preserve missing
            # currency; never fabricate one just to make price comparison possible.
            cur=base.get("currency")
            reported=base.get("sale_price")
            if cur is None and reported is not None:
                base["sale_price"]=None
            p=asdict(_product(base))
            from marketplace.read_http import money
            p["sale_price"]=money(reported)
            p["catalog_id"]=string(row.get("catalog_id"),200,True)
            p["stock_scope"]=string(row.get("stock_scope"),100,True)
            normalized.append(p)
    elif resource=="orders":
        for row in items:
            _keys(row,("external_id","order_number","status","record_kind","lines","fulfillment_channel"))
            line_count+=len(rows(row.get("lines")))
            if line_count>MAX_LINES:
                raise InvalidResponse("Toplam 20.000 sipariş kalemi sınırı aşıldı.")
            o=asdict(_order({k:v for k,v in row.items() if k!="fulfillment_channel"}))
            o["fulfillment_channel"]=string(row.get("fulfillment_channel"),100,True)
            normalized.append(o)
    else:
        raise InvalidResponse("Geçersiz kaynak türü.")
    if len({x["external_id"] for x in normalized})!=len(normalized):
        raise InvalidResponse("Aynı kaynak kimliği birden fazla kez bulunuyor.")
    return sorted(normalized,key=lambda x:x["external_id"])

def _parse(payload):
    """Accept the existing generic channel file or one explicit CLI read page.
    No raw vendor response, secrets or unknown fields.
    """
    data=obj(_decode(payload))
    channel=string(data.get("channel"),80)
    if data.get("format")==FORMAT:
        _keys(data,("format","channel","products","orders"))
        return channel,[(r,"Kullanıcı dosyası · kapsam doğrulanmadı",_normalize(r,data.get(r))) for r in ("products","orders")]
    _keys(data,("mode","channel","scope","environment","page","size","total_pages",
                "total_elements","has_next_page_token","items"))
    if data.get("mode")!="live-read" or data.get("environment")!="production":
        raise InvalidResponse("Yerel veri alanında yalnız production olarak bildirilmiş CLI okuma dosyaları veya genel şablon kabul edilir. Test kayıtlarını karıştırmayın.")
    scope=string(data.get("scope"),100)
    from marketplace.__main__ import SCOPES
    slug=next((s for s,name in CHANNELS.items() if name==channel),None)
    if slug is None:
        raise InvalidResponse("Özel kanallarda genel JSON şablonunu kullanın.")
    resources=[r for r,v in SCOPES[slug].items() if v==scope]
    if len(resources)!=1:
        raise InvalidResponse("Kaynak kapsamı tanınmadı.")
    if not integer(data.get("page"),0,100000) or not integer(data.get("size"),1,1000):
        raise InvalidResponse("Sayfa bilgisi geçersiz.")
    for key in ("total_pages","total_elements"):
        if data.get(key) is not None and not integer(data[key]):
            raise InvalidResponse("Toplam bilgisi geçersiz.")
    if type(data.get("has_next_page_token")) is not bool:
        raise InvalidResponse("Sayfa işareti geçersiz.")
    # A file-supplied live-read declaration is not proof of live verification.
    source=f"CLI dosyası · bildirilen production · {scope} · sayfa {data['page']} · tamlık doğrulanmadı"
    return channel,[(resources[0],source,_normalize(resources[0],data.get("items")))]

def _save(db,dataset,channel_id,resource,source,items):
    payload=_canonical(items)
    digest=hashlib.sha256(_canonical([source,items]).encode()).hexdigest()
    batches,_=_tables(dataset)
    prev=db.execute(f"SELECT id,digest FROM {batches} WHERE dataset=? AND channel_id=? AND resource=? ORDER BY id DESC LIMIT 1",
                    (dataset,channel_id,resource)).fetchone()
    if prev and prev["digest"]==digest:
        _prune_table(db, batches)
        return prev["id"],False
    cur=db.execute(f"INSERT INTO {batches}(dataset,channel_id,resource,source,digest,payload) VALUES(?,?,?,?,?,?)",
                   (dataset,channel_id,resource,source,digest,payload))
    _prune_table(db, batches)
    return cur.lastrowid,True

def import_file(path,filename,payload):
    if Path(filename).suffix.lower()!=".json":
        raise ValueError("Yalnız genel JSON veya normalleştirilmiş CLI JSON dosyası kabul edilir.")
    try:
        channel,batches=_parse(payload)
    except AdapterError as exc:
        raise ValueError(str(exc)) from None
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        ch=db.execute("SELECT id FROM channels WHERE name=? COLLATE BINARY",(channel,)).fetchone()
        if not ch:
            raise ValueError("Dosya kanalı kayıtlı değil. Önce aynı adla satış kanalı ekleyin.")
        added=sum(_save(db,"local",ch["id"],r,s,items)[1] for r,s,items in batches)
    return ch["id"],added,len(batches)-added

def load_demo(path):
    """Read every channel and resource from packaged adapters then commit together."""
    from marketplace.__main__ import offline_adapter, default_size
    batches=[]
    for slug,channel in CHANNELS.items():
        adapter=offline_adapter(slug)
        for resource in ("products","orders"):
            if hasattr(adapter,"iter_"+resource):
                values=list(getattr(adapter,"iter_"+resource)(size=default_size(slug,resource),max_pages=10))
            else:
                values=list(getattr(adapter,"get_"+resource)(size=100).items)
            if not values:
                raise ValueError("Beklenen örnek kayıt yok.")
            items=_normalize(resource,json.loads(_canonical([asdict(x) for x in values])))
            batches.append((channel,resource,items))
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        added=0
        for channel,resource,items in batches:
            ch=db.execute("SELECT id FROM channels WHERE name=? COLLATE BINARY",(channel,)).fetchone()
            if not ch:
                raise ValueError("Örnek kanal yok.")
            added+=_save(db,"demo",ch["id"],resource,"Paketlenmiş sentetik örnek",items)[1]
    return added,len(batches)-added

def _latest(db,dataset,channel_id):
    out={}
    batches,_=_tables(dataset)
    for resource in ("products","orders"):
        row=db.execute(f"SELECT * FROM {batches} WHERE dataset=? AND channel_id=? AND resource=? ORDER BY id DESC LIMIT 1",
                       (dataset,channel_id,resource)).fetchone()
        if row:
            out[resource]=dict(row)
            out[resource]["items"]=json.loads(row["payload"])
            del out[resource]["payload"]
    return out

def _identity(p):
    return _canonical([p["sku"],p["barcode"],p["catalog_id"]])

def save_link(path,dataset,channel_id,batch_id,external_id,local_sku):
    dataset=_dataset(dataset)
    channel_id,batch_id=core.count(channel_id),core.count(batch_id)
    if not isinstance(external_id,str) or not external_id.strip() or len(external_id)>200:
        raise ValueError("Kaynak kimliği geçersiz.")
    # Unlike cleaned local SKU, preserve exact external identity (no whitespace trimming).
    local_sku=core.clean(local_sku,"Yerel SKU",required=False,limit=100)
    _,links_table=_tables(dataset)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        batch=_latest(db,dataset,channel_id).get("products")
        if batch is None or batch["id"]!=batch_id:
            raise ValueError("Kaynak ürün görünümü güncel değil; sayfayı yeniden açın.")
        p=next((p for p in batch["items"] if p["external_id"]==external_id),None)
        if not local_sku:
            db.execute(f"DELETE FROM {links_table} WHERE dataset=? AND channel_id=? AND external_id=?",(dataset,channel_id,external_id))
            return
        if not p:
            raise ValueError("Kaynak ürün yok.")
        if not db.execute("SELECT 1 FROM products WHERE sku=?",(local_sku,)).fetchone():
            raise ValueError("Yerel SKU bulunamadı.")
        prev=db.execute(f"SELECT external_id FROM {links_table} WHERE dataset=? AND channel_id=? AND local_sku=?",
                        (dataset,channel_id,local_sku)).fetchone()
        if prev and prev["external_id"]!=external_id:
            raise ValueError("Bu yerel SKU aynı kanalda başka bir kaynak kaydına bağlı; önce eski bağlantıyı kaldırın.")
        db.execute(f"""INSERT INTO {links_table} VALUES(?,?,?,?,?) ON CONFLICT(dataset,channel_id,external_id)
                      DO UPDATE SET local_sku=excluded.local_sku, identity=excluded.identity""",
                   (dataset,channel_id,external_id,local_sku,_identity(p)))

def _indices(items,fields):
    index={field:{} for field in fields}
    for p in items:
        for field in fields:
            value=p.get(field)
            if value is not None and value!="":
                index[field].setdefault(value,[]).append(p)
    return index

def _resolve_line(line,indices,amazon_order=False):
    matches=[]
    # Amazon order product ID is ASIN, not seller SKU. An ASIN alone
    # does not prove which seller listing was sold.
    if amazon_order and not line.get("sku"):
        return None
    for line_key,product_key in (("external_product_id","catalog_id" if amazon_order else "external_id"),("sku","sku"),("barcode","barcode")):
        value=line.get(line_key)
        if value is not None:
            matches.append({p["external_id"] for p in indices[product_key].get(value,[])})
    if not matches:
        return None
    candidates=set.intersection(*matches)
    return next(iter(candidates)) if len(candidates)==1 else None

def read(path,dataset="demo",channel_id=None):
    dataset=_dataset(dataset)
    batches_table,links_table=_tables(dataset)
    with core.connect(path) as db:
        db.execute("BEGIN")
        channels=[dict(row) for row in db.execute("SELECT id,name FROM channels ORDER BY id")]
        if channel_id is None:
            channel_id=channels[0]["id"] if channels else None
        else:
            channel_id=core.count(channel_id)
            if not any(c["id"]==channel_id for c in channels):
                raise ValueError("Kanal yok.")
        summary=[dict(row) for row in db.execute(f"""SELECT b.channel_id,b.resource,b.id,b.source,b.created_at
              FROM {batches_table} b WHERE b.dataset=? AND b.id=(SELECT MAX(c.id) FROM {batches_table} c
                  WHERE c.dataset=b.dataset AND c.channel_id=b.channel_id AND c.resource=b.resource)""",(dataset,))]
        latest=_latest(db,dataset,channel_id)
        local=[dict(row) for row in db.execute("SELECT * FROM products")]
        offers={row["sku"]:dict(row) for row in db.execute("SELECT * FROM offers WHERE channel_id=?",(channel_id,))}
        links={row["external_id"]:dict(row) for row in db.execute(f"SELECT * FROM {links_table} WHERE dataset=? AND channel_id=?",(dataset,channel_id))}
        history=[dict(row) for row in db.execute(f"SELECT id,resource,created_at,source FROM {batches_table} WHERE dataset=? AND channel_id=? ORDER BY id DESC LIMIT 20",(dataset,channel_id))]
    products=latest.get("products",{}).get("items",[])
    orders=latest.get("orders",{}).get("items",[])
    by_sku={p["sku"]:p for p in local}
    local_index=_indices(local,("sku","barcode"))
    offer_index=_indices(list(offers.values()),("channel_sku",))
    resolved={}
    for p in products:
        candidates=set()
        if p["sku"]:
            candidates.update(x["sku"] for x in local_index["sku"].get(p["sku"],[]))
            candidates.update(x["sku"] for x in offer_index["channel_sku"].get(p["sku"],[]))
        if p["barcode"]:
            candidates.update(x["sku"] for x in local_index["barcode"].get(p["barcode"],[]))
        link=links.get(p["external_id"])
        actual=by_sku.get(link["local_sku"]) if link and link["identity"]==_identity(p) else None
        p["linked_sku"]=actual["sku"] if actual else None
        p["old_sku"]=link["local_sku"] if link else None
        p["suggestions"]=sorted(candidates)
        p["local_stock"]=actual["stock"] if actual else None
        offer=offers.get(actual["sku"]) if actual else None
        p["local_price"]=offer["price"] if offer else None
        p["local_currency"]=actual["currency"] if offer else None
        p["price_diff"]=None
        if offer and p["sale_price"] is not None and p["currency"]==actual["currency"]:
            p["price_diff"]=Decimal(p["sale_price"])-Decimal(offer["price"])/100
        resolved[p["external_id"]]=p["linked_sku"]
    indices=_indices(products,("external_id","sku","barcode","catalog_id"))
    channel_name=next((c["name"] for c in channels if c["id"]==channel_id),None)
    amazon_order=channel_name=="Amazon" and (dataset in ("demo","api") or latest.get("orders",{}).get("source","").startswith("CLI dosyası"))
    for order in orders:
        for line in order["lines"]:
            match=_resolve_line(line,indices,amazon_order)
            line["linked_sku"]=resolved.get(match)
    return dict(channels=channels,channel_id=channel_id,summary=summary,latest=latest,
                products=products,orders=orders,history=history,
                orphan_links=[x for key,x in links.items() if key not in resolved])

