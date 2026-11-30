"""Vendor-neutral listing drafts and a strictly offline, transactional test queue.

Nothing here can contact a marketplace. All operations affect only local test
copies. Category and attribute identifiers are user-supplied or synthetic.
"""
from collections import Counter
import json
from pathlib import Path
from urllib.parse import urlsplit

import automation
import core
import simulation
from marketplace.base import AdapterError, InvalidResponse
from marketplace.read_http import _decode, obj, rows, string
from marketplace.file_bridge import _keys

FORMAT="commerce-hub-listing-rules-v1"
MAX_ROWS=5000
MAX_ATTR=100
MAX_PLANS=200
MAX_PLAN_BYTES=20*1024*1024
SCHEMA="""
CREATE TABLE IF NOT EXISTS pub_runs(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL CHECK(source IN ('demo','catalog')),
 created_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
 state TEXT NOT NULL, config TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pub_plans(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES pub_runs(id),
 revision INTEGER NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('list','stock','both')),
 reserve INTEGER NOT NULL, max_change_bps INTEGER NOT NULL, payload TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('READY','BLOCKED','QUEUED','DONE','FAILED','STALE','CANCELLED')),
 attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pub_jobs(
 id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES pub_plans(id),
 listing_id INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('QUEUED','DONE','FAILED','STALE','CANCELLED')),
 UNIQUE(plan_id,listing_id)
);
CREATE TABLE IF NOT EXISTS pub_events(
 id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES pub_plans(id),
 event TEXT NOT NULL, created_at TEXT NOT NULL
);
"""

def init(path):
    with core.connect(path) as db:
        db.executescript(SCHEMA)

def _json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def _run(db,run_id):
    rid=core.count(run_id)
    row=db.execute("SELECT * FROM pub_runs WHERE id=?",(rid,)).fetchone()
    if not row: raise ValueError("Listeleme test oturumu bulunamadı.")
    return dict(row),json.loads(row["state"]),json.loads(row["config"])

def _plan(db,plan_id):
    pid=core.count(plan_id)
    row=db.execute("SELECT * FROM pub_plans WHERE id=?",(pid,)).fetchone()
    if not row: raise ValueError("Kuyruk planı bulunamadı.")
    return dict(row)

def _event(db,pid,event):
    db.execute("INSERT INTO pub_events(plan_id,event,created_at) VALUES(?,?,?)",(pid,event,simulation.now()))

def _status(db,pid,status):
    db.execute("UPDATE pub_plans SET status=?,updated_at=? WHERE id=?",(status,simulation.now(),pid))
    if status in ("QUEUED","DONE","FAILED","STALE","CANCELLED"):
        db.execute("UPDATE pub_jobs SET status=? WHERE plan_id=?",(status,pid))
    _event(db,pid,status)

def _new_state(products,offers,channels):
    if not products or not offers: raise ValueError("Önce ürün ve kanal fiyat kaydı ekleyin.")
    if len(products)>MAX_ROWS or len(offers)>MAX_ROWS:
        raise ValueError("Test oturumunda en fazla 5000 ürün ve 5000 kanal kaydı.")
    channel_by_id={c["id"]:c["name"] for c in channels}
    used={o["sku"] for o in offers}
    items=[{"sku":p["sku"],"name":p["name"],"barcode":p.get("barcode"),"currency":p["currency"],
            "cost":p["cost"],"available":p["stock"]} for p in sorted(products,key=lambda p:p["sku"]) if p["sku"] in used]
    listings=[]
    for ix,o in enumerate(sorted(offers,key=lambda o:(o["sku"],o["channel_id"])),1):
        listings.append(dict(id=ix,sku=o["sku"],channel_id=o["channel_id"],channel=channel_by_id[o["channel_id"]],
                     channel_sku=o["channel_sku"],price=o["price"],mock_stock=0,listed=False,
                     discount=o["discount"],shipping=o["shipping"],other=o["other"],draft=None))
    return {"items":items,"listings":listings}

def _insert(db,source,state,config):
    return db.execute("INSERT INTO pub_runs(source,created_at,state,config) VALUES(?,?,?,?)",
        (source,simulation.now(),_json(state),_json(config))).lastrowid

def create_catalog(path):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        products=[dict(r) for r in db.execute("SELECT * FROM products")]
        channels=[dict(r) for r in db.execute("SELECT * FROM channels")]
        offers=[dict(r) for r in db.execute("SELECT * FROM offers")]
        profiles={}
        # Prepared local images have no verified remote URL. Do not pretend they
        # meet the marketplace image-reference requirement.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_profiles'").fetchone():
            for p in db.execute("SELECT * FROM studio_profiles"):
                if p["category"] and p["brand"]:
                    profiles[p["sku"]]=dict(category=p["category"],brand=p["brand"],description=p["description"] or None,images=[],attributes=json.loads(p["attributes"]))
        return _insert(db,"catalog",_new_state(products,offers,channels),{"profiles":profiles,"channels":{}})

def _attr_map(raw,limit,label):
    raw=obj(raw)
    if len(raw)>limit: raise InvalidResponse(label+" sınırı aşıldı.")
    return raw

def _text(value,limit=200,optional=False):
    value=string(value,limit,optional)
    if value is not None and any(0xD800<=ord(c)<=0xDFFF for c in value):
        raise InvalidResponse("Geçersiz Unicode metin.")
    return value

def _description(value):
    if value is None: return None
    if (not isinstance(value,str) or len(value)>4000 or not value.strip()
        or any((ord(c)<32 and c not in "\n\r\t") or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in value)):
        raise InvalidResponse("Ürün açıklaması geçersiz.")
    return value

def _img(value):
    value=_text(value,1000)
    try:
        p=urlsplit(value)
        if p.scheme!="https" or not p.hostname or p.username is not None or p.password is not None or p.query or p.fragment:
            raise ValueError
        if any(c.isspace() for c in value): raise ValueError
        _=p.port
    except ValueError: raise InvalidResponse("Görsel referansı kimlik bilgisi/sorgu içermeyen HTTPS URL olmalı.") from None
    return value

def _boolean(value):
    if type(value) is not bool: raise InvalidResponse("Zorunluluk alanı true/false olmalı.")
    return value

def _amount(value):
    # Config money and percentages must be explicit decimal strings; do not
    # accept a coercible bool, float or ambiguous null.
    if not isinstance(value,str): raise InvalidResponse("Fiyat kuralı ondalık metin olmalı.")
    return core.amount(value)

def _validate_config(data,state):
    data=obj(data);_keys(data,("format","profiles","channels"))
    if data.get("format")!=FORMAT: raise InvalidResponse("Listeleme kural şeması geçersiz.")
    profiles=rows(data.get("profiles"));channels=rows(data.get("channels"))
    if len(profiles)>MAX_ROWS or len(channels)>MAX_ROWS: raise InvalidResponse("Kural dosyası kayıt sınırı aşıldı.")
    skus={p["sku"] for p in state["items"]}
    channel_names={l["channel"] for l in state["listings"]}
    eligible={(l["channel"],l["sku"]) for l in state["listings"]}
    result={"profiles":{},"channels":{}}
    for raw in profiles:
        _keys(raw,("sku","category","brand","description","images","attributes"))
        sku=_text(raw.get("sku"),100)
        if sku not in skus or sku in result["profiles"]: raise InvalidResponse("Profil SKU bilinmiyor veya tekrarlanmış.")
        attrs=_attr_map(raw.get("attributes",{}),MAX_ATTR,"Özellik")
        images=raw.get("images",[])
        if not isinstance(images,list) or len(images)>10: raise InvalidResponse("En fazla 10 görsel referansı.")
        images=[_img(x) for x in images]
        if len(set(images))!=len(images): raise InvalidResponse("Tekrarlanan görsel referansı.")
        result["profiles"][sku]=dict(category=_text(raw.get("category"),100),
            brand=_text(raw.get("brand"),100),description=_description(raw.get("description")),
            images=images,attributes={_text(k,100):_text(v,500) for k,v in attrs.items()})
    for raw in channels:
        _keys(raw,("channel","brands","categories","pricing"))
        channel=_text(raw.get("channel"),80)
        if channel not in channel_names or channel in result["channels"]: raise InvalidResponse("Kanal kuralı bilinmiyor veya tekrarlanmış.")
        brands=_attr_map(raw.get("brands"),MAX_ROWS,"Marka")
        categories=_attr_map(raw.get("categories"),MAX_ROWS,"Kategori")
        pricing=obj(raw.get("pricing"))
        _keys(pricing,("currencies","target_prices"))
        currency_rules={}
        for currency,values in _attr_map(pricing.get("currencies"),100,"Para birimi").items():
            if currency!=core.currency(currency): raise InvalidResponse("Para birimi üç büyük harf olmalı.")
            values=obj(values);_keys(values,("commission_pct","minimum_contribution"))
            bps=_amount(values.get("commission_pct"))
            if bps>=10000: raise InvalidResponse("Komisyon %100'den az olmalı.")
            currency_rules[currency]=dict(rate_bps=bps,minimum=_amount(values.get("minimum_contribution")))
        targets={}
        for sku,value in _attr_map(pricing.get("target_prices",{}),MAX_ROWS,"Hedef fiyat").items():
            if (channel,sku) not in eligible: raise InvalidResponse("Hedef fiyat SKU kanalda yok.")
            n=_amount(value)
            if n==0: raise InvalidResponse("Hedef fiyat sıfır olamaz.")
            targets[sku]=n
        parsed={"brands":{_text(k,100):_text(v,200) for k,v in brands.items()},
                "categories":{},"currencies":currency_rules,"target_prices":targets}
        for name,cat in categories.items():
            name=_text(name,100);cat=obj(cat)
            _keys(cat,("id","require_barcode","require_description","require_images","attributes"))
            rules=_attr_map(cat.get("attributes",{}),MAX_ATTR,"Kategori özellik")
            rule=dict(id=_text(cat.get("id"),200),require_barcode=_boolean(cat.get("require_barcode")),
                      require_description=_boolean(cat.get("require_description")),
                      require_images=_boolean(cat.get("require_images")),attributes={})
            seen=set()
            for key,attribute in rules.items():
                key=_text(key,100);attribute=obj(attribute)
                _keys(attribute,("id","required","values"))
                ident=_text(attribute.get("id"),200)
                if ident in seen: raise InvalidResponse("Aynı uzak özellik kimliği tekrar kullanılmış.")
                seen.add(ident)
                if "values" not in attribute:
                    raise InvalidResponse("Özellik için değer haritası veya açık null (serbest metin) gerekli.")
                values=attribute["values"]
                if values is not None:
                    values={_text(k,500):_text(v,500) for k,v in _attr_map(values,MAX_ROWS,"Özellik değer").items()}
                    if not values: raise InvalidResponse("Seçenek haritası boş olamaz; serbest metin için values null.")
                rule["attributes"][key]=dict(id=ident,required=_boolean(attribute.get("required")),values=values)
            parsed["categories"][name]=rule
        result["channels"][channel]=parsed
    return result

def import_config(path,run_id,filename,payload):
    if Path(filename).suffix.lower()!=".json": raise ValueError("Yalnız JSON kural dosyası.")
    try:
        raw=_decode(payload)
        with core.connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            run,state,old=_run(db,run_id)
            config=_validate_config(raw,state)
            if old==config: return run["id"],False
            # Category, brand and attribute edits to already listed copies
            # don't become live listing updates; only future drafts use new rules.
            db.execute("UPDATE pub_runs SET config=?,revision=revision+1 WHERE id=?",(_json(config),run["id"]))
            return run["id"],True
    except AdapterError as exc: raise ValueError(str(exc)) from None

def _demo_config(state):
    profiles=[
        dict(sku="PUB-DEMO-01",category="Ev eşyası",brand="Örnek Marka",description="Sentetik kahve kupası.",
             images=["https://example.invalid/demo-cup.jpg"],attributes={"Renk":"Mavi","Hacim":"350 ml"}),
        dict(sku="PUB-DEMO-02",category="Kırtasiye",brand="Örnek Marka",description="Sentetik defter.",
             images=["https://example.invalid/demo-book.jpg"],attributes={"Renk":"Yeşil","Boyut":"A5"})]
    channels=[]
    for lid in state["listings"]:
        name=lid["channel"];cid=lid["channel_id"]
        if any(x["channel"]==name for x in channels): continue
        categories={}
        for category,attrs in (("Ev eşyası",("Renk","Hacim")),("Kırtasiye",("Renk","Boyut"))):
            categories[category]=dict(id=f"DEMO-CAT-{cid}-{len(categories)+1}",require_barcode=True,
                require_images=True,require_description=True,
                attributes={a:dict(id=f"DEMO-ATTR-{cid}-{n}",required=True,
                    values={"Mavi":"DEMO-BLUE-"+str(cid),"Yeşil":"DEMO-GREEN-"+str(cid)} if a=="Renk" else None)
                    for n,a in enumerate(attrs,1)})
        channels.append(dict(channel=name,brands={"Örnek Marka":f"DEMO-BRAND-{cid}"},categories=categories,
                           pricing={"currencies":{"TRY":{"commission_pct":"10.00","minimum_contribution":"10.00"}}}))
    return {"format":FORMAT,"profiles":profiles,"channels":channels}

def create_demo(path):
    products=[dict(sku="PUB-DEMO-01",name="Sentetik kupa",barcode="0000000000121",currency="TRY",cost=6500,stock=13),
              dict(sku="PUB-DEMO-02",name="Sentetik defter",barcode="0000000000122",currency="TRY",cost=2000,stock=7)]
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        channels=[dict(r) for r in db.execute("SELECT * FROM channels ORDER BY id") if r["name"] in core.INITIAL_CHANNELS]
        if len(channels)!=6: raise ValueError("Altı örnek kanal bulunamadı.")
        offers=[dict(sku=p["sku"],channel_id=c["id"],channel_sku=f"DEMO-{c['id']}-{i+1}",
                  price=12000 if i==0 else 5000,discount=0,shipping=1000 if i==0 else 500,other=100)
                  for c in channels for i,p in enumerate(products)]
        state=_new_state(products,offers,channels)
        return _insert(db,"demo",state,_validate_config(_demo_config(state),state))

def set_stock(path,run_id,sku,available):
    qty=core.count(available)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        run,state,config=_run(db,run_id)
        p=next((p for p in state["items"] if p["sku"]==sku),None)
        if not p: raise ValueError("Test SKU bulunamadı.")
        if p["available"]!=qty:
            p["available"]=qty
            db.execute("UPDATE pub_runs SET state=?,revision=revision+1 WHERE id=?",(_json(state),run["id"]))
        return run["id"]

def _profit(p,l,rule,price):
    if rule is None: return None
    if price<=0 or price<l["discount"]: return None
    return automation.contribution(price,l["discount"],rule["rate_bps"],p["cost"],l["shipping"],l["other"])

def _listing_plan(state,config):
    items={p["sku"]:p for p in state["items"]}
    keys=Counter((l["channel_id"],l["channel_sku"]) for l in state["listings"] if l["channel_sku"])
    output=[]
    for l in state["listings"]:
        if l["listed"]: continue
        p=items[l["sku"]]
        profile=config["profiles"].get(p["sku"])
        rule=config["channels"].get(l["channel"])
        issues=[]
        if not l["channel_sku"]: issues.append("MAPPING_MISSING")
        elif keys[l["channel_id"],l["channel_sku"]]>1: issues.append("MAPPING_DUPLICATE")
        if not profile: issues.append("PROFILE_MISSING")
        if not rule: issues.append("CHANNEL_RULE_MISSING")
        category=rule["categories"].get(profile["category"]) if rule and profile else None
        brand=rule["brands"].get(profile["brand"]) if rule and profile else None
        mapped={}
        if profile and rule:
            if not category: issues.append("CATEGORY_UNMAPPED")
            if not brand: issues.append("BRAND_UNMAPPED")
        if category:
            if category["require_barcode"] and not p["barcode"]: issues.append("BARCODE_REQUIRED")
            if category["require_description"] and not profile["description"]: issues.append("DESCRIPTION_REQUIRED")
            if category["require_images"] and not profile["images"]: issues.append("IMAGES_REQUIRED")
            for key,attr in category["attributes"].items():
                value=profile["attributes"].get(key)
                if value is None:
                    if attr["required"]: issues.append("REQUIRED_ATTRIBUTE: "+key)
                    continue
                if attr["values"] is not None:
                    value=attr["values"].get(value)
                    if value is None:
                        issues.append("VALUE_UNMAPPED: "+key);continue
                mapped[attr["id"]]=value
        if not p["name"] or any(ord(c)<32 or 127<=ord(c)<=159 for c in p["name"]):
            issues.append("INVALID_TITLE")
        if l["price"]<=0 or l["price"]<l["discount"]: issues.append("INVALID_PRICE")
        price_rule=rule["currencies"].get(p["currency"]) if rule else None
        if not price_rule: issues.append("PRICE_INPUT_UNKNOWN")
        contrib=_profit(p,l,price_rule,l["price"])
        if price_rule is not None and contrib is not None and contrib<price_rule["minimum"]: issues.append("BELOW_MINIMUM")
        # Not an API request; neutral data model. Stock starts at zero to
        # avoid copying the entire physical stock to every marketplace.
        draft=dict(title=p["name"],sku=l["sku"],channel_sku=l["channel_sku"],barcode=p["barcode"],
                   category_id=category["id"] if category else None,brand_id=brand,
                   attributes=mapped,description=profile["description"] if profile else None,
                   image_refs=profile["images"] if profile else [],currency=p["currency"],
                   price=l["price"],stock=0)
        output.append(dict(listing_id=l["id"],sku=l["sku"],channel=l["channel"],channel_sku=l["channel_sku"],
             old_price=None,new_price=l["price"],old_stock=None,new_stock=0,currency=p["currency"],
             issues=issues,contribution=contrib,draft=draft))
    return output

def _update_plan(state,config,mode,reserve,limit):
    items={p["sku"]:p for p in state["items"]}
    listings=[]
    for l in state["listings"]:
        if not l["listed"]: continue
        rule=config["channels"].get(l["channel"])
        price_rule=rule["currencies"].get(items[l["sku"]]["currency"]) if rule else None
        listings.append({**l,"rate_bps":price_rule["rate_bps"] if price_rule else None,
                         "minimum":price_rule["minimum"] if price_rule else None,
                         "target_price":rule["target_prices"].get(l["sku"]) if rule else None})
    output=automation.compute(list(items.values()),listings,mode,reserve,limit)
    by_id={l["id"]:l for l in listings}
    for row in output:
        l=by_id[row["listing_id"]]
        if mode=="stock" and row["new_stock"]>0:
            channel_rule=config["channels"].get(l["channel"])
            rule=channel_rule["currencies"].get(items[l["sku"]]["currency"]) if channel_rule else None
            c=_profit(items[l["sku"]],l,rule,l["price"])
            row["contribution"]=c
            if rule is None: row["issues"].append("PRICE_INPUT_UNKNOWN")
            elif c is None: row["issues"].append("INVALID_PRICE")
            elif c<rule["minimum"]: row["issues"].append("BELOW_MINIMUM")
        row["draft"]=None
    return output

def _compute(state,config,mode,reserve,limit):
    if mode=="list": return _listing_plan(state,config)
    if mode not in ("stock","both"): raise ValueError("Geçersiz plan türü.")
    return _update_plan(state,config,mode,reserve,limit)

def preview(path,run_id,mode,reserve="0",max_change_pct="20"):
    buffer=core.count(reserve);limit=automation.pct(max_change_pct,10000)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        run,state,config=_run(db,run_id)
        if db.execute("SELECT COUNT(*) FROM pub_plans WHERE run_id=?",(run["id"],)).fetchone()[0]>=MAX_PLANS:
            raise ValueError("Oturum plan sınırı doldu; yeni test oturumu açın.")
        payload=_compute(state,config,mode,buffer,limit)
        if not payload: raise ValueError("Planlanacak test kaydı yok. Stok/fiyat için önce örnek ilanları oluşturun.")
        status="BLOCKED" if any(r["issues"] for r in payload) else "READY"
        encoded=_json(payload)
        if len(encoded.encode("utf-8"))>MAX_PLAN_BYTES:
            raise ValueError("Önizleme dosyası 20 MB sınırını aşıyor.")
        stamp=simulation.now()
        pid=db.execute("""INSERT INTO pub_plans(run_id,revision,mode,reserve,max_change_bps,payload,status,created_at,updated_at)
                         VALUES(?,?,?,?,?,?,?,?,?)""",(run["id"],run["revision"],mode,buffer,limit,encoded,status,stamp,stamp)).lastrowid
        _event(db,pid,status)
        return run["id"],pid,status

def _validate_current(db,plan):
    run,state,config=_run(db,plan["run_id"])
    rows=json.loads(plan["payload"])
    if run["revision"]!=plan["revision"] or rows!=_compute(state,config,plan["mode"],plan["reserve"],plan["max_change_bps"]):
        _status(db,plan["id"],"STALE")
        return None
    if not rows or any(r["issues"] for r in rows):
        _status(db,plan["id"],"STALE")
        return None
    return run,state,rows

def approve(path,plan_id):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        plan=_plan(db,plan_id)
        if plan["status"]!="READY": return plan["run_id"],plan["status"]
        if _validate_current(db,plan) is None: return plan["run_id"],"STALE"
        rows=json.loads(plan["payload"])
        db.executemany("INSERT INTO pub_jobs(plan_id,listing_id,status) VALUES(?,?,'QUEUED')",
                       [(plan["id"],r["listing_id"]) for r in rows])
        _status(db,plan["id"],"QUEUED")
        return plan["run_id"],"QUEUED"

def _apply_mock(state,mode,rows):
    index={l["id"]:l for l in state["listings"]}
    for r in rows:
        l=index[r["listing_id"]]
        if (mode=="list" and l["listed"]) or (mode!="list" and not l["listed"]):
            raise ValueError("Test ilan durumu tutarsız.")
        if mode=="list":
            l["listed"]=True
            l["draft"]=r["draft"]
        l["mock_stock"]=r["new_stock"]
        l["price"]=r["new_price"]
    # Atomic mock stock allocation; compare across all channel listings.
    if mode!="list":
        totals=Counter()
        for l in state["listings"]:
            if l["listed"]: totals[l["sku"]]+=l["mock_stock"]
        if any(totals[p["sku"]]>p["available"] for p in state["items"]):
            raise ValueError("Test toplam stoku kullanılabilir adedi aşıyor.")

def process(path,plan_id,outcome="success"):
    if outcome not in ("success","fail"): raise ValueError("Geçersiz test senaryosu.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        plan=_plan(db,plan_id)
        pid=plan["id"];rid=plan["run_id"]
        if plan["status"]!="QUEUED":return rid,plan["status"]
        current=_validate_current(db,plan)
        if current is None:return rid,"STALE"
        run,state,rows=current
        jobs=db.execute("SELECT listing_id,status FROM pub_jobs WHERE plan_id=?",(pid,)).fetchall()
        if sorted((j["listing_id"],j["status"]) for j in jobs)!=sorted((r["listing_id"],"QUEUED") for r in rows):
            _status(db,pid,"STALE");return rid,"STALE"
        db.execute("SAVEPOINT simulated_apply")
        _apply_mock(state,plan["mode"],rows)
        db.execute("UPDATE pub_runs SET state=?,revision=revision+1 WHERE id=?",(_json(state),rid))
        if outcome=="fail":
            # Simulate an execution failure after the mock state write; roll
            # back the entire batch. No partial listing/stock/price changes.
            db.execute("ROLLBACK TO simulated_apply")
            db.execute("RELEASE simulated_apply")
            result="FAILED"
        else:
            db.execute("RELEASE simulated_apply")
            result="DONE"
        db.execute("UPDATE pub_plans SET attempts=attempts+1 WHERE id=?",(pid,))
        _status(db,pid,result)
        return rid,result

def retry(path,plan_id):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        p=_plan(db,plan_id)
        if p["status"]!="FAILED":return p["run_id"],p["status"]
        if _validate_current(db,p) is None:return p["run_id"],"STALE"
        _status(db,p["id"],"QUEUED")
        return p["run_id"],"QUEUED"

def cancel(path,plan_id):
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        p=_plan(db,plan_id)
        if p["status"] in ("QUEUED","FAILED","READY"):
            _status(db,p["id"],"CANCELLED")
            return p["run_id"],"CANCELLED"
        return p["run_id"],p["status"]

def drain(path,run_id):
    with core.connect(path) as db:
        run,_,_=_run(db,run_id)
        ids=[r[0] for r in db.execute("SELECT id FROM pub_plans WHERE run_id=? AND status='QUEUED' ORDER BY id",(run["id"],))]
    return run["id"],dict(Counter(process(path,pid)[1] for pid in ids))

def demo_workflow(path):
    """One click, two complete test batches; deliberate failure and retry."""
    rid=create_demo(path)
    _,pid,status=preview(path,rid,"list")
    if status!="READY" or approve(path,pid)[1]!="QUEUED" or process(path,pid)[1]!="DONE":
        raise ValueError("Örnek listeleme akışı başarısız.")
    _,pid,status=preview(path,rid,"both","1","40")
    if (status!="READY" or approve(path,pid)[1]!="QUEUED" or process(path,pid,"fail")[1]!="FAILED"
        or retry(path,pid)[1]!="QUEUED" or process(path,pid)[1]!="DONE"):
        raise ValueError("Örnek test kuyruk akışı başarısız.")
    return rid

def read(path,run_id=None,plan_id=None):
    with core.connect(path) as db:
        db.execute("BEGIN")
        runs=[dict(r) for r in db.execute("SELECT id,source,created_at,revision FROM pub_runs ORDER BY id DESC LIMIT 50")]
        if not runs: return dict(runs=[],run=None,state=None,config=None,plans=[],plan=None)
        run,state,config=_run(db,runs[0]["id"] if run_id is None else run_id)
        plans=[dict(r) for r in db.execute("""SELECT id,revision,mode,reserve,max_change_bps,status,attempts,created_at,updated_at
                 FROM pub_plans WHERE run_id=? ORDER BY id DESC""",(run["id"],))]
        plan=None
        if plans:
            plan=_plan(db,plans[0]["id"] if plan_id is None else plan_id)
            if plan["run_id"]!=run["id"]: raise ValueError("Plan bu test oturumuna ait değil.")
            plan["rows"]=json.loads(plan.pop("payload"))
            plan["jobs"]={r["listing_id"]:r["status"] for r in db.execute("SELECT * FROM pub_jobs WHERE plan_id=?",(plan["id"],))}
            plan["events"]=[dict(r) for r in db.execute("SELECT event,created_at FROM pub_events WHERE plan_id=? ORDER BY id",(plan["id"],))]
        elif plan_id is not None: raise ValueError("Plan yok.")
        # Stale display before action; do not mutate on GET.
        for r in plans:
            r["display_status"]="STALE" if r["status"] in ("READY","QUEUED","FAILED") and r["revision"]!=run["revision"] else r["status"]
        return dict(runs=runs,run=run,state=state,config=config,plans=plans,plan=plan)

def config_template(path,run_id):
    """Round-trip editable config. Fill blanks before importing a new run."""
    with core.connect(path) as db:
        _,state,config=_run(db,run_id)
    profiles=[]
    channels=[]
    for p in state["items"]:
        sku=p["sku"]
        profile=config["profiles"].get(sku)
        if profile is None:
            profile=dict(category="",brand="",description=None,images=[],attributes={})
        profiles.append({"sku":sku,**profile})
    by_sku={p["sku"]:p for p in state["items"]}
    currencies={}
    for l in state["listings"]:
        currencies.setdefault(l["channel"],set()).add(by_sku[l["sku"]]["currency"])
    def decimal_text(cents):
        return core.format_amount(cents).replace(",",".")
    for name,cur in sorted(currencies.items()):
        rule=config["channels"].get(name,{"brands":{},"categories":{},"currencies":{},"target_prices":{}})
        rules={}
        for currency in sorted(cur|set(rule["currencies"])):
            pr=rule["currencies"].get(currency)
            rules[currency]=dict(commission_pct=decimal_text(pr["rate_bps"]) if pr else "",
                                 minimum_contribution=decimal_text(pr["minimum"]) if pr else "")
        channels.append(dict(channel=name,brands=rule["brands"],categories=rule["categories"],
            pricing=dict(currencies=rules,target_prices={k:decimal_text(v) for k,v in rule["target_prices"].items()})))
    return dict(format=FORMAT,profiles=profiles,channels=channels)
