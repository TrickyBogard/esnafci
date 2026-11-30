"""Bounded catalog grid and atomic local edits. No automatic channel operations."""
import i18n
import json
from html import escape
from urllib.parse import urlencode
import core

PAGE_SIZE=50

def e(x):return escape(str(x),quote=True)
def url(**kw):return "/?"+urlencode({"view":"catalog",**kw})
def parse_rows(payload):
    if not isinstance(payload,str) or len(payload.encode("utf-8"))>50000:
        raise ValueError("Seçim boyutu geçersiz.")
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError("Tekrarlı değişiklik alanı.")
            obj[k]=v
        return obj
    try:
        rows=json.loads(payload,object_pairs_hook=unique)
    except (ValueError,RecursionError):
        raise ValueError("Geçersiz seçim verisi.") from None
    if not isinstance(rows,list) or not 1<=len(rows)<=PAGE_SIZE:
        raise ValueError("Bir işlemde 1–50 ürün seçin.")
    return rows

def selected_skus(path,payload):
    rows=parse_rows(payload)
    if any(not isinstance(x,str) or not x or len(x)>100 or x.strip()!=x or "\n" in x or "\r" in x for x in rows) or len(set(rows))!=len(rows):
        raise ValueError("Geçersiz veya tekrar eden SKU. Satır sonu olan kodlar tek tek düzenlenmelidir.")
    with core.connect(path) as db:
        for sku in rows:
            if db.execute("SELECT 1 FROM products WHERE sku=?",(sku,)).fetchone() is None:
                raise ValueError("Seçilen ürün bulunamadı.")
    return rows

def apply_edits(path,payload):
    rows=parse_rows(payload)
    normalized=[]
    seen=set()
    fields={"sku","currency","old_cost","old_stock","cost","stock"}
    for row in rows:
        if not isinstance(row,dict) or set(row)!=fields or any(not isinstance(v,str) for v in row.values()):
            raise ValueError("Geçersiz tablo değişikliği.")
        sku=core.clean(row["sku"],"SKU",limit=100)
        if sku!=row["sku"] or sku in seen:raise ValueError("Tekrarlı veya geçersiz SKU.")
        seen.add(sku)
        currency=core.currency(row["currency"])
        old_cost=core.amount(row["old_cost"]); old_stock=core.count(row["old_stock"])
        cost=core.amount(row["cost"]);stock=core.count(row["stock"])
        if (cost,stock)==(old_cost,old_stock):raise ValueError("Değişmemiş satır gönderildi.")
        normalized.append((sku,currency,old_cost,old_stock,cost,stock))
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for sku,currency,old_cost,old_stock,cost,stock in normalized:
            current=db.execute("SELECT currency,cost,stock FROM products WHERE sku=?",(sku,)).fetchone()
            if current is None or tuple(current)!=(currency,old_cost,old_stock):
                raise ValueError("Katalog değişmiş. Sayfayı yenileyip tekrar deneyin; hiçbir satır kaydedilmedi.")
        db.executemany("UPDATE products SET cost=?,stock=? WHERE sku=?",[(cost,stock,sku) for sku,_,_,_,cost,stock in normalized])
    return len(normalized)

SORTS={
    "name":("Ürün adı",lambda p:(p["name"].casefold(),p["sku"])),
    "sku":("SKU",lambda p:p["sku"]),
    "stock":("Stok: azdan çoğa",lambda p:(p["stock"],p["sku"])),
    "cost":("Para birimi / maliyet",lambda p:(p["currency"],p["cost"],p["sku"])),
}

def render(products,query,sort,page,edit,token):
    if sort not in SORTS:raise ValueError(i18n.detail('Geçersiz sıralama.'))
    page=core.count(page)
    if page<1:raise ValueError(i18n.detail('Geçersiz sayfa.'))
    fold=lambda x:str(x).casefold().replace("\u0307","").replace("ı","i")
    matched=sorted((p for p in products if fold(query) in fold(" ".join(str(p[k] or "") for k in ("sku","name","barcode")))),key=SORTS[sort][1])
    pages=max(1,(len(matched)+PAGE_SIZE-1)//PAGE_SIZE)
    if page>pages:raise ValueError(i18n.detail('Katalog sayfası bulunamadı.'))
    shown=matched[(page-1)*PAGE_SIZE:page*PAGE_SIZE]
    qs=dict(q=query,sort=sort,cat_page=page)
    target=url(**qs)
    options="".join(f'<option value="{k}"{" selected" if k==sort else ""}>{e(i18n.detail(label))}</option>' for k,(label,_) in SORTS.items())
    out=f"""{i18n.detail('<div class="catalog-toolbar"><form method="get" action="/" class="searchbar"><input type="hidden" name="view" value="catalog"><label>Ürün ara (SKU, ad, barkod)<input name="q" value="')}{e(query)}{i18n.detail('" placeholder="Ürün, SKU veya barkod" maxlength="200"></label><label>Sıralama<select name="sort">')}{options}{i18n.detail('</select></label><button>Ara</button><a class="btn secondary" href="/?view=catalog">Temizle</a></form>\n    <div class="catalog-meta"><small>')}{len(matched)} / {len(products)}{i18n.detail(' ürün gösteriliyor · Bu sayfada ')}{len(shown)}{i18n.detail('</small><button type="button" class="btn secondary small" data-grid-edit hidden>Tabloyu düzenle</button></div></div>\n    <div class="catalog-selection" data-grid-actions hidden role="group" aria-label="Seçili ürün işlemleri"><strong data-grid-count aria-live="polite">0 seçili</strong><button type="button" class="btn secondary small" data-grid-prices>Fiyat / komisyon</button><button type="button" class="btn secondary small" data-grid-clear>Seçimi temizle</button></div>\n    <div class="grid-edit-bar" data-edit-actions hidden><span>Stok veya maliyeti hücreden değiştir; Excel’den yapıştırabilirsin. <b data-change-count aria-live="polite">0 değişiklik</b></span><button type="button" data-grid-review disabled>Önizle</button><button type="button" class="btn secondary" data-grid-discard>Vazgeç</button></div>\n    <div class="wrap catalog-table"><table data-catalog-grid><thead><tr><th data-select-col hidden><input type="checkbox" data-select-all aria-label="Bu sayfadaki tüm ürünleri seç"></th><th>SKU</th><th>Ürün</th><th>Barkod</th><th class="num">Birim maliyet</th><th class="num">Fiziksel stok</th><th>İşlem</th></tr></thead><tbody>')}"""
    for p in shown:
        sku=p["sku"]; cost=core.format_amount(p["cost"]);stock=p["stock"]
        out+=f'''<tr data-sku="{e(sku)}" data-currency="{e(p['currency'])}" data-old-cost="{e(cost)}" data-old-stock="{stock}">\n        <td data-select-col hidden><input type="checkbox" data-row-select aria-label="{e(sku)} {e(i18n.detail('seç'))}"></td>\n        <td class="sku-cell">{e(sku)}</td><td class="product-name"><a href="{e(url(**qs, edit=sku))}#catalog">{e(p['name'])}</a></td><td>{e(p['barcode'] or '—')}</td>\n        <td class="num"><span data-cell-read>{e(i18n.display_amount(p['cost']))} {e(p['currency'])}</span><label class="cell-edit" hidden><span class="sr-only">{e(sku)}{i18n.detail(' birim maliyet</span><input data-cost inputmode="decimal" maxlength="14" value="')}{e(cost)}"><small>{e(p['currency'])}</small></label></td>\n        <td class="num"><span data-cell-read class="badge {('warn' if stock <= 2 else '')}">{stock}{i18n.detail(' adet</span><label class="cell-edit" hidden><span class="sr-only">')}{e(sku)}{i18n.detail(' stok</span><input data-stock inputmode="numeric" maxlength="9" value="')}{stock}"></label></td>\n        <td><a class="btn secondary small" href="{e(url(**qs, edit=sku))}{i18n.detail('#catalog">Düzenle</a> <a class="btn secondary small" href="/studio?')}{e(urlencode({'sku': sku}))}{i18n.detail('">Hazırla</a></td></tr>')}'''
    if not shown:out+=i18n.detail('<tr><td colspan="7" class="empty">Henüz kayıt yok veya aramaya uygun ürün bulunamadı.</td></tr>')
    out+='</tbody></table></div>'
    prev=f'''<a class="btn secondary small" href="{e(url(q=query, sort=sort, cat_page=page - 1))}{i18n.detail('">← Önceki</a>')}''' if page>1 else ''
    nxt=f'''<a class="btn secondary small" href="{e(url(q=query, sort=sort, cat_page=page + 1))}{i18n.detail('">Sonraki →</a>')}''' if page<pages else ''
    out+=f"""<div class="pagination">{prev}{i18n.detail('<small>Sayfa ')}{page} / {pages}</small>{nxt}</div>"""
    out+=f'''<form method="post" action="/catalog/prices" data-selection-form hidden><input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="selection" value=""></form>\n    <dialog class="workspace-dialog" data-grid-dialog aria-labelledby="grid-preview-title"><form method="post" action="/catalog/apply" data-edit-form>\n      <input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="changes" value=""><input type="hidden" name="return_to" value="{e(target)}{i18n.detail('">\n      <div class="dialog-head"><h2 id="grid-preview-title">Değişiklik önizlemesi</h2><button class="btn secondary small" type="button" data-grid-cancel>Geri</button></div>\n      <p>Yalnız yerel katalog değişir. Fiyat ve stok otomasyonu planları yeniden kontrol edilmelidir.</p><div class="wrap"><table><thead><tr><th>SKU</th><th>Maliyet: eski → yeni</th><th>Stok: eski → yeni</th></tr></thead><tbody data-grid-preview></tbody></table></div>\n      <p data-grid-preview-note class="notice">Değişiklikleri kontrol etmeden kaydetme.</p><button type="submit">Onayla ve yerelde kaydet</button>\n    </form></dialog>\n    <details class="context-help"><summary>Tablo nasıl kullanılır?</summary><p>Arama ve sıralama sunucuda yapılır. Tabloyu düzenle ile bu sayfadaki en fazla 50 ürünün maliyet ve stok hücrelerini değiştir; Excel/TSV’den tek veya iki sütunu yapıştırabilirsin. Enter alt satıra, Shift+Enter üst satıra gider. Kaydetmeden önce önizleme görürsün. Ürün kutularından seçim yapıp Fiyat / komisyon ile satış koşullarına geçebilirsin. Seçim yalnız mevcut sayfa içindir; sayfa değiştirince temizlenir. Javascript kapalıysa Düzenle ve Ürün hazırlama çalışır.</p></details>')}'''
    return out
