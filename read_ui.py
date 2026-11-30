"""Render read-only snapshot workspace using existing local HTML helpers."""
import i18n
from urllib.parse import urlencode
import core
import read_workspace as workspace

def render(path,token,dataset="demo",channel_id=None,p="0",o="0",note="",demo=False,theme="light",return_to="/",protected=False,menu_layout='side',density='comfortable'):
    # Import lazily to avoid circular app dependency at module load.
    from app import CSS,e,form,table,field
    state=workspace.read(path,dataset,channel_id)
    channel_id=state["channel_id"]
    products,orders=state["products"],state["orders"]
    p,o=core.count(p),core.count(o)
    limit=workspace.PAGE_SIZE
    pmax=max(0,(len(products)-1)//limit)
    omax=max(0,(len(orders)-1)//limit)
    p,o=min(p,pmax),min(o,omax)
    def link(d=dataset,c=channel_id,pp=0,oo=0,anchor=""):
        return e("/reads?"+urlencode(dict(dataset=d,channel=c,p=pp,o=oo))+anchor)
    def nav(index,last,resource):
        parts=[f"{i18n.detail('Sayfa ')}{index + 1}/{last + 1}"]
        def href(n):
            return link(pp=n if resource=="products" else p,oo=n if resource=="orders" else o,anchor="#"+resource)
        if index>0: parts.insert(0,f'''<a href="{href(index - 1)}{i18n.detail('">Önceki</a>')}''')
        if index<last: parts.append(f'''<a href="{href(index + 1)}{i18n.detail('">Sonraki</a>')}''')
        return '<p>'+" · ".join(parts)+'</p>'
    def hidden(n,v):
        return f'<input type="hidden" name="{e(n)}" value="{e(v)}">'
    def map_form(external,sku):
        fields="".join(hidden(n,v) for n,v in (("dataset",dataset),("channel_id",channel_id),
                 ("batch_id",state["latest"]["products"]["id"]),("external_id",external)))
        return form("read_map",token,fields+field(i18n.detail('Yerel SKU (boş = bağlantıyı kaldır)'),"local_sku",sku or "",required=False),i18n.detail('Kaydet'))
    def fmt(x):
        return "—" if x is None else e(x)
    def price(value,cur):
        return "—" if value is None else e(str(value).replace(".",",")+" "+(cur or i18n.detail('(para birimi bilinmiyor)')))
    def money(cents,cur):
        return "—" if cents is None else e(i18n.display_amount(cents)+" "+cur)
    summary={(x["channel_id"],x["resource"]):x for x in state["summary"]}
    channel_rows=[]
    for channel in state["channels"]:
        cid=channel["id"]
        cells=[f'<a href="{link(c=cid)}">{e(channel["name"])}</a>']
        for r in ("products","orders"):
            row=summary.get((cid,r))
            cells.append(e(f'#{row["id"]} · {row["created_at"]}') if row else i18n.detail('Görüntü yok'))
        channel_rows.append(cells)
    product_rows=[]
    for x in products[p*limit:(p+1)*limit]:
        match=(i18n.detail('Onaylı: ')+x["linked_sku"] if x["linked_sku"] else
               i18n.detail('Kimlik değişmiş; yeniden onayla') if x["old_sku"] else i18n.detail('Eşleşmemiş'))
        suggestions=", ".join(x["suggestions"][:15])
        if len(x["suggestions"])>15: suggestions+=" …"
        product_rows.append([e(x["external_id"]),fmt(x["title"]),fmt(x["sku"]),fmt(x["barcode"]),fmt(x["catalog_id"]),
             fmt(x["stock"]),fmt(x["stock_scope"]),price(x["sale_price"],x["currency"]),
             e(match),e(suggestions or "—"),fmt(x["local_stock"]),
             money(x["local_price"],x["local_currency"]),
             price(x["price_diff"],x["currency"]),map_form(x["external_id"],x["old_sku"])])
    order_rows=[]
    for x in orders[o*limit:(o+1)*limit]:
        lines=[]
        for line in x["lines"][:20]:
            ids=" / ".join(str(line[k]) for k in ("sku","barcode","external_product_id") if line[k] is not None)
            lines.append(e(f'{ids} × {line["quantity"]} → '+(line["linked_sku"] or i18n.detail('eşleşmedi'))))
        if len(x["lines"])>20: lines.append(e(f"{len(x['lines']) - 20}{i18n.detail(' ek kalem (bu tabloda gösterilmiyor)')}"))
        order_rows.append([e(x["external_id"]),e(x["order_number"]),e(x["record_kind"]),e(x["status"]),fmt(x["fulfillment_channel"]),
             "<ul>"+"".join("<li>"+v+"</li>" for v in lines)+"</ul>"])
    latest=state["latest"]
    def source(r):
        x=latest.get(r)
        return i18n.detail('<p>Henüz görünüm yok.</p>') if x is None else f"{i18n.detail('<p><small>Görünüm #')}{x['id']} · {e(x['created_at'])} · {e(x['source'])}</small></p>"
    info=f'<div class="notice success">{e(i18n.feedback(note))}</div>' if note else ""
    mode={"demo":i18n.detail('ÖRNEK (sentetik)'),"local":i18n.detail('YEREL DOSYA (kaynağı kullanıcı tarafından bildirildi)'),"api":i18n.detail('API OKUMA KOPYASI (production sorgusu; kayıt zamanı aşağıda)')}[dataset]
    count=sum(x["linked_sku"] is not None for x in products)
    orphan=""
    if state["orphan_links"] and "products" in latest:
        orphan=i18n.detail('<h3>Son görünümde artık bulunmayan bağlı kimlikler</h3>')+table([i18n.detail('Kaynak kimliği'),i18n.detail('Yerel SKU'),i18n.detail('Bağlantıyı kaldır')],
            [[e(x["external_id"]),e(x["local_sku"]),map_form(x["external_id"],"")] for x in state["orphan_links"][:40]])
    history=table([i18n.detail('Görünüm'),i18n.detail('Tür'),i18n.detail('Yerel kayıt zamanı (UTC)'),i18n.detail('Kaynak')],
                  [[e(x["id"]),e(x["resource"]),e(x["created_at"]),e(x["source"])] for x in state["history"]])
    from dashboard_ui import shell,heading
    body=f"""{info}<div class="notice"><b>{e(mode)}{i18n.detail('</b> · Bu panel internete bağlanmaz. Gerçek katalog, finans, stok ve fiyat kayıtlarını değiştirmez. Görünümler güncel canlı mağaza verisi anlamına gelmez.</div>\n<article><h2>Veri alanı</h2><p><a class="badge" href="')}{link(d='demo')}{i18n.detail('">Örnek veriler</a> <a class="badge" href="')}{link(d='local')}{i18n.detail('">Yerel dosyalar</a> <a class="badge" href="')}{link(d='api')}{i18n.detail('">API okuma kopyaları</a></p>\n')}{form('read_demo', token, '', i18n.detail('Altı kanalın örnek ürün ve siparişlerini tek seferde yükle'))}{i18n.detail('\n<p><b>Toplu API okuma:</b> Terminalde <code>python3 sync_read.py --check-config --environment stage</code> ile anahtar durumunu kontrol edin. Test ortamı yalnız okuma yapar ve buraya kayıt yazmaz. Production kopyası için açık <code>--live --environment production --save</code> gerekir. Kimlik bilgisi panelden alınmaz; README yönergelerine bakın.</p><p>Yerel dosya aktarımı: kayıtlı herhangi bir kanal için ortak JSON veya production olarak bildirilen normalleştirilmiş CLI sayfası. Ham API yanıtı, kişisel veri veya kimlik bilgisi yüklemeyin. Bir dosya hatalıysa tamamı reddedilir.</p>\n<p><a href="/samples/channel-read-template.json">Genel JSON şablonunu indir</a> · Önce ana panelde aynı isimle satış kanalı kayıtlı olmalı. Şablon içindeki örnek kanal ve kimlikleri değiştirin.</p>\n<form method="post" action="/read_import" enctype="multipart/form-data"><input type="hidden" name="csrf" value="')}{e(token)}{i18n.detail('"><label>JSON dosyası<input type="file" name="file" accept=".json" required></label><button>Yerel görünüm olarak aktar</button></form>\n<p><small>Her kanal ve kaynak türünün yalnız son aktarılan görünümü aşağıda gösterilir. Yerel dosya/CLI tek sayfa arşivleri ayrı kalır. API toplu okuması ise tanımlı sorgunun sayfalarını birleştirir, hata olursa eski kopyayı korur. Eksik veya boş görünüm bütün mağazanın boş olduğu anlamına gelmez. Önceki kayıtlar dışlanmaz, katalog veya sipariş durumu güncellenmez.</small></p>\n')}{table([i18n.detail('Kanal (seç)'), i18n.detail('Son ürün görünümü'), i18n.detail('Son sipariş görünümü')], channel_rows)}{i18n.detail('</article>\n<div class="stats"><div><span>Görünen ürün kaydı</span><b>')}{len(products)}{i18n.detail('</b></div><div><span>Onaylı SKU bağlantısı</span><b>')}{count}{i18n.detail('</b></div><div><span>Görünen sipariş/paket/kalem kaydı</span><b>')}{len(orders)}{i18n.detail('</b></div></div>\n<article id="products"><h2>Ürünler ve fark karşılaştırması</h2>')}{source('products')}{i18n.detail('<p><small>SKU/barkod eşitliği yalnız öneridir. Açıkça onaylanan bağlantı ile yerel fiziksel stok ve yerel kanal fiyatı yan yana gösterilir. Kanal stoku fiziksel stokla aynı kapsamda olmayabilir; aritmetik stok farkı bir güncelleme emri değildir. Fiyat farkı = kaynak fiyat − yerel kanal fiyatı; yalnız para birimi eşitse gösterilir. Eksik alanlar sıfır sayılmaz. Aynı kanalda bir yerel SKU\'ya tek kaynak kimliği bağlanabilir.</small></p>')}\n{table([i18n.detail('Kaynak kimliği'), i18n.detail('Ürün'), i18n.detail('Kanal SKU'), i18n.detail('Barkod'), i18n.detail('Katalog ID'), i18n.detail('Kanal stoku'), i18n.detail('Stok kapsamı'), i18n.detail('Kanal fiyatı'), i18n.detail('Eşleşme'), i18n.detail('SKU önerisi'), i18n.detail('Fiziksel stok'), i18n.detail('Yerel kanal fiyatı'), i18n.detail('Fiyat farkı'), i18n.detail('Onay/değiştir')], product_rows)}\n{nav(p, pmax, 'products')}{orphan}{i18n.detail('</article>\n<article id="orders"><h2>Sipariş / paket / kalem görünümleri</h2>')}{source('orders')}{i18n.detail('<p><small>Kaynağın durum etiketi değiştirilmeden gösterilir. Kalem, son ürün görünümünde sağlanan kimliklerin tamamı ile tekil olarak eşleşir ve ürün bağlantısı onaylıysa yerel SKU görünür. Görünümler farklı zamanlardan gelebilir; stok düşülmez, ciro/finans kaydı üretilmez.</small></p>\n')}{table([i18n.detail('Kaynak kimliği'), i18n.detail('Sipariş no'), i18n.detail('Kayıt türü'), i18n.detail('Durum'), i18n.detail('Gönderim'), i18n.detail('Kalemler → yerel SKU')], order_rows)}{nav(o, omax, 'orders')}{i18n.detail('</article>\n<article><h2>Son 20 görünümün kayıt geçmişi</h2>')}{history}{i18n.detail('<p><small>Geçmiş veri silinmez; bu ekranda yalnız son görünümün içeriği açılır.</small></p></article>\n')}"""
    return shell(i18n.detail('Kanal veri merkezi'),"reads",heading(i18n.detail('Kanal veri merkezi'),i18n.detail('Ürünler, siparişler, SKU eşleştirme ve fark kontrolü'))+body,demo,theme=theme,token=token,return_to=return_to,protected=protected,menu_layout=menu_layout,density=density,extra_css="td form{min-width:170px}td ul{min-width:260px;white-space:normal;padding-left:1.2em}")
