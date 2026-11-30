"""Explicit trusted UI strings. No automatic translation of user data."""
from contextvars import ContextVar
from pathlib import Path
import json
LOCALES=json.loads((Path(__file__).resolve().parent/"locales/catalog.json").read_text(encoding="utf-8"))
# Desktop-only notices describe the current partial detail coverage; the
# shared browser extension catalog is unchanged.
_notice_path=Path(__file__).resolve().parent/"locales/desktop-notices.json"
if _notice_path.is_file():
    _notices=json.loads(_notice_path.read_text(encoding="utf-8"))
    if set(_notices)!=set(LOCALES)-{"tr","en"} or any(not isinstance(x,str) or not x.strip() for x in _notices.values()):
        raise ValueError("Invalid desktop translation notices")
    for _locale,_notice in _notices.items():
        LOCALES[_locale]["messages"]["partial"]=_notice
# Desktop-only graphical launch strings; keep the extension catalog unchanged.
_launch_strings=json.loads((Path(__file__).resolve().parent/"locales/desktop-launch.json").read_text(encoding="utf-8"))
if set(_launch_strings)!=set(LOCALES) or any(set(v)!={"loginHelp","quitEsnafci"} or any(not isinstance(x,str) or not x.strip() for x in v.values()) for v in _launch_strings.values()):
    raise ValueError("Invalid desktop launch localization")
LANG=ContextVar("commerce_language",default="tr")
def set_language(code):
    LANG.set(code if code in LOCALES else "tr")
def current():
    return LANG.get()
def t(key):
    return _launch_strings[current()][key] if key in _launch_strings[current()] else LOCALES[current()]["messages"][key]
def direction():
    return LOCALES[current()]["dir"]
def preferred(header):
    # Use languages only, never send or persist the full browser header.
    candidates=[]
    for n,item in enumerate((header or "")[:1024].split(",")[:20]):
        parts=item.strip().split(";")
        tag=parts[0].strip().replace("_","-").lower()
        try:q=float(parts[1].strip()[2:]) if len(parts)>1 and parts[1].strip().startswith("q=") else 1.0
        except ValueError:continue
        if not 0<q<=1:continue
        if tag=="zh" or tag.startswith("zh-"):
            tag="zh-Hant" if any(x in tag.split("-") for x in ("tw","hk","mo","hant")) else "zh-Hans"
        else:tag=tag.split("-")[0]
        if tag=="fil":tag="tl"
        if tag in LOCALES:candidates.append((-q,n,tag))
    return min(candidates)[2] if candidates else "tr"

# Presentation-only dictionary. Keys are trusted source literals; never translate
# catalog names, SKUs, imported fields, file paths, URLs or database values.
DETAIL_EN=json.loads((Path(__file__).resolve().parent/"locales/desktop-en.json").read_text(encoding="utf-8"))
# Optional locale overlays: only bundled dictionaries for registered locale IDs.
# Missing keys use the already translated English source, not a network service.
DETAIL_OVERLAYS={}
for _code in LOCALES:
    if _code in ("tr","en"):continue
    _file=Path(__file__).resolve().parent/"locales"/f"desktop-{_code}.json"
    if _file.is_file():
        _data=json.loads(_file.read_text(encoding="utf-8"))
        if not isinstance(_data,dict) or any(k not in DETAIL_EN or not isinstance(v,str) or not v.strip() for k,v in _data.items()):
            raise ValueError("Invalid desktop locale overlay: "+_code)
        DETAIL_OVERLAYS[_code]=_data
def detail(source):
    return source if current()=="tr" else DETAIL_OVERLAYS.get(current(),{}).get(source,DETAIL_EN.get(source,source))

def detail_complete(code=None):
    code=current() if code is None else code
    if code in ("tr","en"):return True
    overlay=DETAIL_OVERLAYS.get(code)
    return bool(overlay) and set(DETAIL_EN)<=set(overlay)

def detail_language():
    code=current()
    if code=="tr":return "tr"
    return code if detail_complete(code) else "en"

def detail_direction():
    code=current()
    if code=="tr":return "ltr"
    return direction() if detail_complete(code) else "ltr"

def js_messages():
    keys=(
        ("noFile","Dosya seçilmedi."),
        ("maxFiles","En fazla {maxFiles} dosya, her biri {maxFileMB} MB, toplam {maxTotalMB} MB."),
        ("selectedSuffix"," seçili"),
        ("confirmDiscardPrices","Kaydedilmemiş tablo değişikliklerini bırakıp fiyatlara geçmek istiyor musun?"),
        ("fixInvalid","Geçersiz hücreleri düzelt"),
        ("changesSuffix"," değişiklik"),
        ("confirmDiscard","Tablo değişiklikleri kaydedilmeden silinsin mi?"),
        ("invalidPaste","Yapıştırma geçersiz; hücreler değişmedi."),
        ("atomicSaveSuffix"," ürün atomik olarak kaydedilecek; arada değişen kayıt varsa hiçbir değişiklik yapılmayacak."),
        ("filesMiddle"," dosya · "),
        ("noDragDrop","Bu tarayıcı sürükle-bırak dosya seçimini desteklemiyor; dosyaları seçin."),
        ("selectImage","Görsel seçin."),
        ("imageLoadFailed","Görsel yüklenemedi."),
        ("imageLoading","Kaynak görsel yükleniyor…"),
        ("invalidBounds","Boyut veya kırpma sınırları geçersiz."),
        ("previewUnavailable","Önizleme kullanılamıyor."),
        ("pxPreview"," px · yaklaşık önizleme"),
    )
    return {name:detail(src) for name,src in keys}

# Amount displays only: non-editable values are integer cents. Never use these
# displays as machine data, CSV exports, input values, or calculation operands.
_DECIMAL_COMMA=set("tr es pt fr de ru id it nl pl uk vi".split())
_DIGITS={"ar":"٠١٢٣٤٥٦٧٨٩","fa":"۰۱۲۳۴۵۶۷۸۹","ur":"۰۱۲۳۴۵۶۷۸۹","bn":"০১২৩৪৫৬৭৮৯","mr":"०१२३४५६७८९"}
def display_amount(cents):
    if type(cents) is not int:raise TypeError("integer cents required")
    code=current()
    sep="٫" if code in ("ar","fa","ur") else "," if code in _DECIMAL_COMMA else "."
    sign="-" if cents<0 else ""
    value=abs(cents)
    out=f"{sign}{value//100}{sep}{value%100:02d}"
    return out.translate(str.maketrans("0123456789",_DIGITS[code])) if code in _DIGITS else out

def input_amount(cents):
    # Keep form values parseable by both Python and the grid's JS code.
    return display_amount(cents) if current()=="tr" else f"{'-' if cents<0 else ''}{abs(cents)//100}.{abs(cents)%100:02d}"

def display_date(iso):
    # Only ISO dates in read-only table cells; timestamps and exported data stay ISO.
    import datetime
    if current()=="tr" or not isinstance(iso,str) or len(iso)!=10:return iso
    try:d=datetime.date.fromisoformat(iso)
    except ValueError:return iso
    code=current()
    if code in ("zh-Hans","zh-Hant","ja","ko","en"):return iso
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"

_FEEDBACK_PATTERNS=(
    (r"^(\d+) görsel eklendi\. Büyük kaynaklar gerekirse oranı korunarak düzenleme boyutuna küçültüldü\.$","{n} görsel eklendi. Büyük kaynaklar gerekirse oranı korunarak düzenleme boyutuna küçültüldü.",("n",)),
    (r"^(\d+) yeni ürün aktarıldı\.$","{n} yeni ürün aktarıldı.",("n",)),
    (r"^(\d+) görünüm, (\d+) tekrar$","{a} görünüm, {r} tekrar",("a","r")),
    (r"^(\d+) yeni kayıt, (\d+) tekrar\.$","{a} yeni kayıt, {r} tekrar.",("a","r")),
    (r"^(\d+) ürünün yerel maliyet/stok bilgisi güncellendi\.$","{n} ürünün yerel maliyet/stok bilgisi güncellendi.",("n",)),
    (r"^(\d+) görsel hazırlandı\.$","{n} görsel hazırlandı.",("n",)),
    (r"^(\d+) yeni ürün eklendi\.$","{n} yeni ürün eklendi.",("n",)),
    (r"^(\d+) örnek görünüm, (\d+) tekrar$","{a} örnek görünüm, {r} tekrar",("a","r")),
    (r"^(\d+) örnek finans kaydı, (\d+) tekrar\.$","{a} örnek finans kaydı, {r} tekrar.",("a","r")),
    (r"^Plan #(\d+): önizleme hazır\.$","Plan #{n}: önizleme hazır.",("n",)),
    (r"^Plan #(\d+): engellendi\.$","Plan #{n}: engellendi.",("n",)),
    (r"^Sentetik test sayfası doğrulandı: (\d+) ürün, (\d+) sipariş \(canlı otomasyon kapalı\)\.$","Sentetik test sayfası doğrulandı: {p} ürün, {o} sipariş (canlı otomasyon kapalı).",("p","o")),
    (r"^Önizleme hazır: (\d+) kabul, (\d+) hata\.$","Önizleme hazır: {a} kabul, {r} hata.",("a","r")),
    (r"^Aktarım tamamlandı: (\d+) eklendi, (\d+) güncellendi\.$","Aktarım tamamlandı: {a} eklendi, {r} güncellendi.",("a","r")),
)

def feedback(source):
    # Exact known feedback only; dynamic details are preserved unmodified.
    if not isinstance(source,str):return source
    if current()=="tr":return source
    if source in DETAIL_EN or source in DETAIL_OVERLAYS.get(current(),{}):
        return detail(source)
    import re
    for pattern,template,names in _FEEDBACK_PATTERNS:
        m=re.fullmatch(pattern,source)
        if m:
            return detail(template).format(**dict(zip(names,m.groups())))
    if source.startswith("Kuyruk: "):
        tail=source[len("Kuyruk: "):]
        return detail("Kuyruk: {s}").format(s=detail(tail) if tail=="İşlem yok." else tail)
    return detail(source)
