"""Local product profiles, bounded image preparation and transactional offer previews.

No marketplace networking. Money is always integer hundredths; image bytes are
decoded only by the optional Pillow dependency and re-encoded without metadata.
"""
import hashlib
import io
import json
import math
import sqlite3
import warnings
import zipfile
import core
import imports

MAX_IMAGE_BYTES=20*1024*1024
MAX_UPLOAD_BYTES=40*1024*1024
MAX_INPUT_PIXELS=64_000_000
MAX_INPUT_EDGE=16_000
# Stored editing sources retain the existing bounded working resolution.
MAX_WORKING_EDGE=8000
MAX_NORMALIZED_BYTES=8*1024*1024
MAX_PIXELS=16_000_000
MAX_IMAGES=10
MAX_PLAN_ROWS=1000
SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_profiles(
    sku TEXT PRIMARY KEY REFERENCES products(sku),
    brand TEXT NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL,
    attributes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_images(
    id INTEGER PRIMARY KEY, sku TEXT NOT NULL REFERENCES products(sku),
    original BLOB NOT NULL, original_mime TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
    prepared BLOB, prepared_mime TEXT, prepared_width INTEGER, prepared_height INTEGER
);
CREATE TABLE IF NOT EXISTS studio_plans(
    id INTEGER PRIMARY KEY, payload TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('READY','APPLIED','CANCELLED','STALE'))
);
"""
def init(path):
    with core.connect(path) as db: db.executescript(SCHEMA)

def _text(value,label,limit,required=False):
    value=core.clean(value,label,required,limit)
    if any((ord(c)<32 and not (label in ("Açıklama","Özellikler") and c in "\n\r\t")) or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in value):
        raise ValueError(label+": geçersiz karakter.")
    return value

def save_product(path,sku,name,barcode,currency,cost,stock,brand="",category="",description="",attributes="",new="0"):
    if new not in ("0","1"): raise ValueError("Geçersiz işlem.")
    sku=_text(sku,"SKU",100,True);name=_text(name,"Ürün adı",200,True);barcode=_text(barcode,"Barkod",100)
    currency=core.currency(currency);cost=core.amount(cost);stock=core.count(stock)
    brand=_text(brand,"Marka",100);category=_text(category,"Kategori",100);description=_text(description,"Açıklama",4000)
    attrs={}
    attributes=_text(attributes,"Özellikler",6000)
    for line in attributes.splitlines():
        if not line.strip(): continue
        if ":" not in line: raise ValueError("Özellikleri 'Renk: Mavi' biçiminde, ayrı satırlarda girin.")
        k,v=line.split(":",1)
        k=_text(k,"Özellik adı",100,True);v=_text(v,"Özellik değeri",500,True)
        if k in attrs or len(attrs)>=50: raise ValueError("Tekrarlanan veya çok fazla özellik.")
        attrs[k]=v
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT currency FROM products WHERE sku=?",(sku,)).fetchone()
        if new=="1" and old: raise ValueError("SKU zaten mevcut; düzenleme için ürünü seçin.")
        if new=="0" and not old: raise ValueError("Ürün bulunamadı.")
        if old and old["currency"]!=currency and db.execute("SELECT 1 FROM offers WHERE sku=?",(sku,)).fetchone():
            raise ValueError("Kanal kayıtları bulunan ürünün para birimi değiştirilemez.")
        db.execute("""INSERT INTO products(sku,name,barcode,currency,cost,stock) VALUES(?,?,?,?,?,?)
        ON CONFLICT(sku) DO UPDATE SET name=excluded.name,barcode=excluded.barcode,currency=excluded.currency,cost=excluded.cost,stock=excluded.stock""",(sku,name,barcode,currency,cost,stock))
        db.execute("""INSERT INTO studio_profiles VALUES(?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET
        brand=excluded.brand,category=excluded.category,description=excluded.description,attributes=excluded.attributes""",
        (sku,brand,category,description,json.dumps(attrs,ensure_ascii=False)))
    return sku

def read(path,sku=""):
    with core.connect(path) as db:
        products=[dict(r) for r in db.execute("SELECT * FROM products ORDER BY name,sku")]
        channels=[dict(r) for r in db.execute("SELECT * FROM channels ORDER BY id")]
        selected=next((p for p in products if p["sku"]==sku),None)
        profile=None;images=[]
        if selected:
            r=db.execute("SELECT * FROM studio_profiles WHERE sku=?",(sku,)).fetchone()
            if r:profile=dict(r);profile["attributes"]=json.loads(profile["attributes"])
            images=[dict(r) for r in db.execute("""SELECT id,width,height,prepared_width,prepared_height,prepared_mime FROM studio_images WHERE sku=? ORDER BY id""",(sku,))]
        return products,channels,selected,profile,images

def _pillow():
    try:
        from PIL import Image,ImageOps,UnidentifiedImageError
        return Image,ImageOps,UnidentifiedImageError
    except ImportError: raise ValueError("Görsel araçları için Pillow gerekli. README'deki kurulumu uygulayın.") from None

def image_available():
    try: _pillow();return True
    except ValueError:return False

def _encode(image,fmt,*,enforce_limit=True):
    Image,_,_=_pillow()
    # Copy pixels to a fresh image so EXIF/ICC/text metadata is not retained.
    if fmt=="JPEG":
        canvas=Image.new("RGB",image.size,"white")
        if image.mode=="RGBA":canvas.paste(image,(0,0),image.getchannel("A"))
        else:canvas.paste(image.convert("RGB"),(0,0))
    else:
        mode="RGBA" if image.mode=="RGBA" else "RGB"
        canvas=Image.new(mode,image.size);canvas.paste(image.convert(mode))
    b=io.BytesIO()
    canvas.save(b,format=fmt,**({"quality":92,"optimize":True} if fmt=="JPEG" else {}))
    result=b.getvalue()
    if enforce_limit and len(result)>MAX_NORMALIZED_BYTES:raise ValueError("Çıktı 8 MB sınırını aşıyor. Daha küçük piksel boyutu veya JPG seçin.")
    return result,"image/jpeg" if fmt=="JPEG" else "image/png"

def _working_size(width,height):
    scale=min(1,MAX_WORKING_EDGE/max(width,height),math.sqrt(MAX_PIXELS/(width*height)))
    return max(1,int(width*scale)),max(1,int(height*scale))

def _decode(data,uploaded=True):
    Image,ImageOps,UnidentifiedImageError=_pillow()
    if not 0<len(data)<=(MAX_IMAGE_BYTES if uploaded else MAX_NORMALIZED_BYTES):
        raise ValueError("Kaynak dosya en fazla 20 MB olabilir." if uploaded else "Kayıtlı görsel boyutu sınır dışında.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                if img.format not in ("JPEG","PNG","WEBP") or getattr(img,"n_frames",1)!=1:
                    raise ValueError("Yalnız tek kare JPG, PNG ve WebP kabul edilir.")
                pixels,edge=(MAX_INPUT_PIXELS,MAX_INPUT_EDGE) if uploaded else (MAX_PIXELS,MAX_WORKING_EDGE)
                # Check declared dimensions before decompressing pixels; never disable Pillow's bomb protection.
                if img.width*img.height>pixels or max(img.size)>edge:
                    if uploaded:
                        raise ValueError(f"Kaynak {img.width} × {img.height} px; güvenli sınır 64 MP ve kenar başına 16.000 px. Önce bu sınırın altına küçültün.")
                    raise ValueError("Kayıtlı görsel güvenli çalışma boyutunu aşıyor.")
                target=_working_size(*img.size) if uploaded else img.size
                if img.format=="JPEG" and target!=img.size:
                    img.draft(None,target)
                img.load()
                mode="RGBA" if "A" in img.getbands() or "transparency" in img.info else "RGB"
                work=img if img.mode==mode else img.convert(mode)
                if work.size!=target:
                    work=work.resize(target,Image.Resampling.LANCZOS,reducing_gap=3)
                return ImageOps.exif_transpose(work)
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError,Image.DecompressionBombWarning, OverflowError):
        raise ValueError("Görsel açılamadı veya güvenli kaynak sınırı (64 MP / 16.000 px kenar) aşıldı.") from None

def _normalize_upload(raw):
    Image,_,_=_pillow()
    im=_decode(raw)
    fmt="PNG" if im.mode=="RGBA" else "JPEG"
    # A dense PNG (or JPG) can still be larger than the stored-source byte cap.
    # Reduce the working copy proportionally, preserving transparency and the requested format.
    for _ in range(6):
        data,mime=_encode(im,fmt,enforce_limit=False)
        if len(data)<=MAX_NORMALIZED_BYTES:
            return data,mime,im.width,im.height
        scale=min(.85,math.sqrt(MAX_NORMALIZED_BYTES/len(data))*.9)
        size=tuple(max(1,int(n*scale)) for n in im.size)
        if size==im.size:break
        im=im.resize(size,Image.Resampling.LANCZOS,reducing_gap=3)
    raise ValueError("Görselin düzenleme kopyası 8 MB altına indirilemedi.")


def upload_images(path,sku,files):
    sku=_text(sku,"SKU",100,True)
    if not 1<=len(files)<=MAX_IMAGES or sum(len(f) for f in files)>MAX_UPLOAD_BYTES:raise ValueError("En fazla 10 görsel / toplam 40 MB.")
    normalized=[]
    for raw in files:
        normalized.append((sku,*_normalize_upload(raw)))
    if sum(len(row[1]) for row in normalized)>32*1024*1024:raise ValueError("Düzenleme kopyaları toplam 32 MB sınırını aşıyor. Daha küçük gruplar halinde yükleyin.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM products WHERE sku=?",(sku,)).fetchone():raise ValueError("Ürün bulunamadı.")
        if db.execute("SELECT COUNT(*) FROM studio_images WHERE sku=?",(sku,)).fetchone()[0]+len(normalized)>MAX_IMAGES:raise ValueError("Ürün başına en fazla 10 görsel.")
        db.executemany("INSERT INTO studio_images(sku,original,original_mime,width,height) VALUES(?,?,?,?,?)",normalized)
    return len(normalized)

def remove_image(path,sku,image_id,confirmed):
    if confirmed!="1":raise ValueError("Görseli silmek için onay gerekli.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("DELETE FROM studio_images WHERE sku=? AND id=?",(_text(sku,"SKU",100,True),core.count(image_id))).rowcount!=1:
            raise ValueError("Görsel bulunamadı.")

def image_data(path,image_id,kind):
    if kind not in ("original","prepared"):raise ValueError("Geçersiz görsel türü.")
    with core.connect(path) as db:
        r=db.execute(f"SELECT {kind},{kind}_mime FROM studio_images WHERE id=?",(core.count(image_id),)).fetchone()
        if r is None or r[0] is None:raise ValueError("Görsel bulunamadı.")
        return bytes(r[0]),r[1]

def _size(value,label):
    n=core.count(value)
    if not 64<=n<=3000:raise ValueError(label+" 64–3000 piksel olmalı.")
    return n

def _recipe(width,height,ratio,fit,anchor,rotation,fmt,crop_x,crop_y,crop_w,crop_h):
    width=_size(width,"Genişlik")
    ratios={"1:1":(1,1),"4:5":(4,5),"3:4":(3,4),"16:9":(16,9)}
    if ratio=="custom":height=_size(height,"Yükseklik")
    elif ratio in ratios:
        a,b=ratios[ratio];height=_size(str((width*b+a//2)//a),"Yükseklik")
    else:raise ValueError("Geçersiz en-boy oranı.")
    if fit not in ("crop","pad") or anchor not in ("center","top","bottom","left","right") or rotation not in ("0","90","180","270") or fmt not in ("JPEG","PNG"):raise ValueError("Geçersiz görsel seçimi.")
    coords=[core.count(v) for v in (crop_x,crop_y,crop_w,crop_h)]
    x,y,w,h=coords
    if not 0<=x<100 or not 0<=y<100 or w<1 or h<1 or x+w>100 or y+h>100:raise ValueError("Kırpma alanı yüzde 0–100 sınırında olmalı.")
    return width,height,fit,anchor,int(rotation),fmt,coords

def prepare_images(path,sku,image_id="all",width="1200",height="1200",ratio="1:1",fit="crop",anchor="center",rotation="0",fmt="JPEG",crop_x="0",crop_y="0",crop_w="100",crop_h="100",scope="product"):
    Image,ImageOps,_=_pillow()
    width,height,fit,anchor,rotation,fmt,coords=_recipe(width,height,ratio,fit,anchor,rotation,fmt,crop_x,crop_y,crop_w,crop_h)
    sku=_text(sku,"SKU",100,True)
    if scope not in ("product","catalog") or (scope=="catalog" and image_id!="all"):
        raise ValueError("Tüm katalog için tüm görselleri seçin.")
    where=" WHERE sku=?"+("" if image_id=="all" else " AND id=?") if scope=="product" else ""
    params=((sku,) if image_id=="all" else (sku,core.count(image_id))) if scope=="product" else ()
    with core.connect(path) as db:
        db.execute("BEGIN")
        n,total=db.execute("SELECT COUNT(*),COALESCE(SUM(length(original)),0) FROM studio_images"+where,params).fetchone()
        if n>20 or total>40*1024*1024:raise ValueError("Bir hazırlama işleminde en fazla 20 görsel / 40 MB kaynak.")
        rows=db.execute("SELECT id,sku,original FROM studio_images"+where+" ORDER BY id",params).fetchall()
    if not rows:raise ValueError("Hazırlanacak görsel yok.")
    prepared=[]
    for r in rows:
        im=_decode(bytes(r["original"]),uploaded=False)
        if rotation:im=im.rotate(-rotation,expand=True)
        x,y,w,h=coords
        box=(im.width*x//100,im.height*y//100,im.width*(x+w)//100,im.height*(y+h)//100)
        if box[2]<=box[0] or box[3]<=box[1]:raise ValueError("Kırpma alanı çok küçük.")
        im=im.crop(box)
        center={"center":(.5,.5),"top":(.5,0),"bottom":(.5,1),"left":(0,.5),"right":(1,.5)}[anchor]
        if fit=="crop": im=ImageOps.fit(im,(width,height),method=Image.Resampling.LANCZOS,centering=center)
        else:
            # White padding, never distorted stretch.
            fitted=ImageOps.contain(im,(width,height),method=Image.Resampling.LANCZOS)
            canvas=Image.new("RGB",(width,height),"white")
            xy=(round((width-fitted.width)*center[0]),round((height-fitted.height)*center[1]))
            if fitted.mode=="RGBA":canvas.paste(fitted,xy,fitted.getchannel("A"))
            else:canvas.paste(fitted,xy)
            im=canvas
        data,mime=_encode(im,fmt)
        prepared.append((data,mime,width,height,r["id"],r["sku"],hashlib.sha256(r["original"]).digest()))
    if sum(len(row[0]) for row in prepared)>32*1024*1024:raise ValueError("Hazırlanan toplam görsel sınırı aşıldı.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for data,mime,w,h,i,sku,digest in prepared:
            r=db.execute("SELECT original FROM studio_images WHERE sku=? AND id=?",(sku,i)).fetchone()
            if not r or hashlib.sha256(r[0]).digest()!=digest:raise ValueError("Görseller değişti; tekrar deneyin.")
        db.executemany("UPDATE studio_images SET prepared=?,prepared_mime=?,prepared_width=?,prepared_height=? WHERE id=? AND sku=?",[x[:-1] for x in prepared])
    return len(prepared)

def csv_add(path,text):
    return imports.import_products(path,"products.csv",text.encode("utf-8"))

FIELDS=("price","discount","commission","shipping","other")
def _offer_row(db,sku,cid):
    r=db.execute("SELECT channel_sku,price,discount,commission,shipping,other FROM offers WHERE sku=? AND channel_id=?",(sku,cid)).fetchone()
    return dict(r) if r else None

def _rate(value):
    n=core.amount(value)
    if n>10000:raise ValueError("Oran %0–100 arası olmalı.")
    return n

def _percent(base,bps):return (base*bps+5000)//10000

def preview_offers(path,scope,skus,channel_id,price="",discount_mode="keep",discount_value="",commission_mode="keep",commission_value="",shipping="",other="",include_missing="0",channel_sku=""):
    if scope not in ("all","selected") or include_missing not in ("0","1"):raise ValueError("Geçersiz kapsam.")
    cid=core.count(channel_id)
    selected={x.strip() for x in skus.splitlines() if x.strip()}
    if scope=="selected" and (not selected or len(selected)>MAX_PLAN_ROWS):raise ValueError("Bir veya daha fazla SKU girin (her satır bir SKU).")
    channel_sku=_text(channel_sku,"Kanal ürün kodu",100)
    if channel_sku and (scope!="selected" or len(selected)!=1 or not cid):raise ValueError("Kanal ürün kodu için tek ürün ve tek kanal seçin.")
    if scope=="all" and selected:raise ValueError("Tüm ürünler seçiliyken SKU listesi boş olmalı.")
    if any(len(x)>100 for x in selected):raise ValueError("SKU çok uzun.")
    if include_missing=="1" and not cid:raise ValueError("Yeni kanal kayıtları için tek kanal seçin.")
    if include_missing=="1" and not price.strip():raise ValueError("Yeni kanal kayıtları için satış fiyatı zorunlu.")
    modes={"keep","amount","percent"}
    if discount_mode not in modes or commission_mode not in modes:raise ValueError("Geçersiz oran/tutar seçimi.")
    for mode,val in [(discount_mode,discount_value),(commission_mode,commission_value)]:
        if (mode=="keep")!= (not val.strip()):raise ValueError("Değiştirilecek tutar/oranı girin veya 'koru' seçin ve alanı boş bırakın.")
    fixed={k:core.amount(v) for k,v in (("price",price),("shipping",shipping),("other",other)) if v.strip()}
    dv=core.amount(discount_value) if discount_mode=="amount" else _rate(discount_value) if discount_mode=="percent" else None
    cv=core.amount(commission_value) if commission_mode=="amount" else _rate(commission_value) if commission_mode=="percent" else None
    if not fixed and dv is None and cv is None and not channel_sku:raise ValueError("En az bir değişiklik seçin.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        products=[dict(r) for r in db.execute("SELECT sku,currency,cost FROM products ORDER BY sku") if scope=="all" or r["sku"] in selected]
        if scope=="selected" and len(products)!=len(selected):raise ValueError("Listede bulunamayan SKU var.")
        channels=[dict(r) for r in db.execute("SELECT id,name FROM channels ORDER BY id") if not cid or r["id"]==cid]
        if not channels:raise ValueError("Kanal bulunamadı.")
        rows=[]
        for p in products:
            for ch in channels:
                before=_offer_row(db,p["sku"],ch["id"])
                if before is None and include_missing!="1":continue
                after=dict(before or dict(channel_sku="",price=0,discount=0,commission=0,shipping=0,other=0))
                after.update(fixed)
                if channel_sku:after["channel_sku"]=channel_sku
                if discount_mode=="amount":after["discount"]=dv
                elif discount_mode=="percent":after["discount"]=_percent(after["price"],dv)
                if after["discount"]>after["price"]:raise ValueError(f'{p["sku"]}: indirim fiyatı aşamaz.')
                if commission_mode=="amount":after["commission"]=cv
                elif commission_mode=="percent":after["commission"]=_percent(after["price"]-after["discount"],cv)
                if after==before:continue
                rows.append(dict(sku=p["sku"],channel_id=ch["id"],channel=ch["name"],currency=p["currency"],cost=p["cost"],before=before,after=after,contribution=core.contribution(p["cost"],*(after[k] for k in FIELDS))))
                if len(rows)>MAX_PLAN_ROWS:raise ValueError("Tek önizlemede en fazla 1000 kanal kaydı.")
        if not rows:raise ValueError("Değişecek kanal kaydı bulunamadı.")
        if len({r["currency"] for r in rows})>1 and (fixed or discount_mode=="amount" or commission_mode=="amount"):raise ValueError("Sabit tutarlarla farklı para birimleri aynı planda kullanılamaz.")
        return db.execute("INSERT INTO studio_plans(payload,state) VALUES(?, 'READY')",(json.dumps(rows,ensure_ascii=False),)).lastrowid

def read_plan(path,plan_id):
    with core.connect(path) as db:
        r=db.execute("SELECT state,payload FROM studio_plans WHERE id=?",(core.count(plan_id),)).fetchone()
        if not r:raise ValueError("Plan bulunamadı.")
        return r["state"],json.loads(r["payload"])

def finish_plan(path,plan_id,decision,allow_loss="0"):
    pid=core.count(plan_id)
    if decision not in ("apply","cancel") or allow_loss not in ("0","1"):raise ValueError("Geçersiz onay.")
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        r=db.execute("SELECT state,payload FROM studio_plans WHERE id=?",(pid,)).fetchone()
        if not r:raise ValueError("Plan bulunamadı.")
        if r["state"]!="READY":return r["state"]
        if decision=="cancel":
            db.execute("UPDATE studio_plans SET state='CANCELLED' WHERE id=?",(pid,));return "CANCELLED"
        rows=json.loads(r["payload"])
        for row in rows:
            p=db.execute("SELECT currency,cost FROM products WHERE sku=?",(row["sku"],)).fetchone()
            if not p or p["currency"]!=row["currency"] or p["cost"]!=row["cost"] or not db.execute("SELECT 1 FROM channels WHERE id=?",(row["channel_id"],)).fetchone() or _offer_row(db,row["sku"],row["channel_id"])!=row["before"]:
                db.execute("UPDATE studio_plans SET state='STALE' WHERE id=?",(pid,));return "STALE"
        if any(r["contribution"]<0 for r in rows) and allow_loss!="1":raise ValueError("Zarar görünen kayıtları ayrıca onaylayın.")
        for row in rows:
            a=row["after"]
            db.execute("""INSERT INTO offers(sku,channel_id,channel_sku,price,discount,commission,shipping,other) VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(sku,channel_id) DO UPDATE SET channel_sku=excluded.channel_sku,price=excluded.price,discount=excluded.discount,commission=excluded.commission,shipping=excluded.shipping,other=excluded.other""",
            (row["sku"],row["channel_id"],a["channel_sku"],*(a[k] for k in FIELDS)))
        db.execute("UPDATE studio_plans SET state='APPLIED' WHERE id=?",(pid,))
        return "APPLIED"

def export_package(path,sku=""):
    """Channel-neutral local draft ZIP, not an API payload; filenames not user-derived."""
    with core.connect(path) as db:
        db.execute("BEGIN")
        products=[dict(r) for r in db.execute("SELECT * FROM products ORDER BY sku") if not sku or r["sku"]==sku]
        if not products or len(products)>100:raise ValueError("Paket için 1–100 ürün seçin veya tek ürün indirin.")
        out=io.BytesIO();manifest=[];total=0
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
            for i,p in enumerate(products,1):
                profile=db.execute("SELECT * FROM studio_profiles WHERE sku=?",(p["sku"],)).fetchone()
                profile=dict(profile) if profile else {}
                if profile:profile["attributes"]=json.loads(profile["attributes"])
                photos=[]
                for j,r in enumerate(db.execute("SELECT * FROM studio_images WHERE sku=? ORDER BY id",(p["sku"],)),1):
                    data=r["prepared"] if r["prepared"] is not None else r["original"]
                    mime=r["prepared_mime"] if r["prepared"] is not None else r["original_mime"]
                    total+=len(data)
                    if total>40*1024*1024:raise ValueError("Paket 40 MB görsel sınırını aşıyor; tek ürün indirin.")
                    name=f"products/{i:04d}/images/{j:02d}."+("png" if mime=="image/png" else "jpg")
                    z.writestr(name,data);photos.append(dict(file=name,prepared=r["prepared"] is not None))
                offers=[dict(r) for r in db.execute("SELECT o.*,c.name AS channel FROM offers o JOIN channels c ON c.id=o.channel_id WHERE sku=?",(p["sku"],))]
                manifest.append(dict(product=p,profile=profile,images=photos,offers=offers))
            z.writestr("catalog.json",json.dumps(dict(format="commerce-hub-local-draft-1",money_unit="hundredths",marketplace_payload=False,products=manifest),ensure_ascii=False,indent=2))
    return out.getvalue()


def recent_plans(path):
    with core.connect(path) as db:
        return [dict(r) for r in db.execute("SELECT id,state FROM studio_plans ORDER BY id DESC LIMIT 15")]

def populate_demo(path):
    """One geometric, non-marketplace sample to make the editor directly testable."""
    init(path)
    products,_,p,_,_=read(path,"DEMO-001")
    if p:
        save_product(path,p["sku"],p["name"],p["barcode"] or "",p["currency"],core.format_amount(p["cost"]),str(p["stock"]),"Örnek marka","Ev ve yaşam","Sentetik ürün örneği; gerçek listeleme değildir.","Renk: Lacivert")
        if image_available():
            from PIL import Image,ImageDraw
            im=Image.new("RGB",(640,420),"#F6F7F9")
            draw=ImageDraw.Draw(im)
            draw.rounded_rectangle((185,85,455,335),radius=18,fill="#192143")
            draw.ellipse((405,145,495,278),outline="#192143",width=15)
            draw.rectangle((210,135,430,160),fill="#E3B947")
            draw.rectangle((210,180,430,190),fill="#AC195F")
            output=io.BytesIO();im.save(output,"PNG")
            upload_images(path,p["sku"],[output.getvalue()])
            prepare_images(path,p["sku"],width="320",ratio="4:5",fit="pad")
