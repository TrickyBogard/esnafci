"""Product preparation workspace; server-rendered with a local progressive enhancement."""
import i18n
from html import escape
from urllib.parse import urlencode
import core
import product_studio as studio
import dashboard_ui as ui

def e(x):return escape(str(x),quote=True)
def href(**qs):return "/studio"+("?" + urlencode(qs) if qs else "")
def input_(label,name,value="",required=False,kind="text"):
    return f'<label>{e(label)}<input name="{e(name)}" type="{kind}" value="{e(value)}"{" required" if required else ""}></label>'
def select(label,name,options,value=""):
    return f'<label>{e(label)}<select name="{name}">'+''.join(f'<option value="{e(k)}"{" selected" if str(k)==str(value) else ""}>{e(v)}</option>' for k,v in options)+'</select></label>'
def hidden(name,value):return f'<input type="hidden" name="{name}" value="{e(value)}">'
def form(action,token,html,label):
    return f'<form method="post" action="/studio/{action}">{hidden("csrf",token)}{html}<button>{e(label)}</button></form>'
def fields(html):return '<div class="fields">'+html+'</div>'
def tab_bar(sku,tab):
    items=(("info","1",i18n.detail('Ürün bilgileri'),i18n.detail('Kimlik ve özellikler')),("images","2",i18n.detail('Görseller'),i18n.detail('Kırp ve boyutlandır')),("prices","3",i18n.detail('Satış koşulları'),i18n.detail('Fiyat ve katkı')),("bulk","+",i18n.detail('Toplu ürün ekle'),"Excel / CSV"))
    return i18n.detail('<nav class="studio-tabs" aria-label="Ürün hazırlama adımları">')+''.join(f'<a class="step-link" href="{e(href(sku=sku,tab=key))}"{' aria-current="step"' if key==tab else ""}><span class="step-number">{n}</span><span><b>{label}</b><small>{hint}</small></span></a>' for key,n,label,hint in items)+'</nav>'

def image_url(i,kind):return f'/studio/image?id={i}&amp;kind={kind}'
def render(path,token,sku="",tab="info",plan="",note="",demo=False,theme="light",return_to="/studio",protected=False,menu_layout="side",density="comfortable",selected_skus=None):
    if tab not in ("info","images","prices","bulk"):raise ValueError(i18n.detail('Geçersiz ürün hazırlama sekmesi.'))
    sku=core.clean(sku,"SKU",False,100)
    products,channels,p,profile,images=studio.read(path,sku)
    if sku and not p:raise ValueError(i18n.detail('Ürün bulunamadı.'))
    product_options=[("",i18n.detail('Yeni ürün / ürün seçin'))]+[(x["sku"],x["sku"]+" · "+x["name"]) for x in products]
    body=ui.heading(i18n.detail('Ürün hazırlama'),i18n.detail('Tek ürün veya toplu kayıt. Hazırla, kontrol et ve yerelde kaydet.'),i18n.detail('<a class="btn secondary" href="/?view=catalog">Ürün listesi</a>'))
    if note:body+=f'<div class="notice success" role="status">{e(i18n.feedback(note))}</div>'
    body+='<article class="studio-header"><div class="studio-picker"><form method="get" action="/studio">'+hidden("tab",tab)+select(i18n.detail('Mevcut ürün'),"sku",product_options,sku)+i18n.detail('<button>Ürünü aç</button></form><a class="btn secondary" href="/studio">Yeni ürün</a></div>')+tab_bar(sku,tab)+'</article>'
    if tab=="info":
        x=p or dict(sku="",name="",barcode="",currency="TRY",cost=0,stock=0)
        profile=profile or dict(brand="",category="",description="",attributes={})
        details=fields(input_(i18n.detail('SKU / stok kodu'),"sku",x["sku"],True)+input_(i18n.detail('Ürün adı'),"name",x["name"],True)+input_(i18n.detail('Barkod'),"barcode",x["barcode"] or "")+input_(i18n.detail('Para birimi'),"currency",x["currency"],True)+input_(i18n.detail('Birim maliyet'),"cost",i18n.input_amount(x["cost"]),True)+input_(i18n.detail('Stok adedi'),"stock",x["stock"],True))
        if p:details=details.replace('name="sku"','name="sku" readonly',1)
        details+=fields(input_(i18n.detail('Marka'),"brand",profile["brand"])+input_(i18n.detail('Genel kategori'),"category",profile["category"]))
        details+=f"""{i18n.detail('<label>Ürün açıklaması<textarea name="description" rows="4" maxlength="4000">')}{e(profile['description'])}</textarea></label>"""
        attrs="\n".join(f"{k}: {v}" for k,v in profile["attributes"].items())
        details+=f"""{i18n.detail('<label>Özellikler (her satır: ad: değer)<textarea name="attributes" rows="4" placeholder="Renk: Mavi&#10;Beden: M">')}{e(attrs)}</textarea></label>"""
        body+=i18n.detail('<article><h2>Ürün bilgileri</h2>')+form("product",token,hidden("new","0" if p else "1")+details,i18n.detail('Kaydet ve görsellere geç'))+i18n.detail('<details class="context-help"><summary>Bu adımda ne yapacağım?</summary><p>SKU benzersiz stok kodudur; maliyet ve stok fiziksel ürünün yerel bilgileridir. Marka ve kategori genel katalog bilgisi olup gerçek pazaryeri kategorisi daha sonra eşlenir. Kaydettiğinde görsel adımına geçersin.</p></details></article>')
        if p:body+=f'''<p><a class="btn secondary" href="{e('/studio/export?' + urlencode({'sku': sku}))}{i18n.detail('">Ürün taslağını ZIP indir</a> <a class="btn secondary" href="/studio/export">Tüm ürünleri ZIP indir (en fazla 100)</a></p>')}'''
    elif tab=="images":
        if not p:body+=i18n.detail('<article><h2>Önce ürün seçin</h2><p>Görseller kayıtlı ürüne eklenir.</p><a class="btn" href="/studio">Ürün ekle</a></article>')
        else:
            body+=i18n.detail('<article><h2>Görselleri ekle</h2><p>JPG, PNG, WebP · 10 görsel/ürün · 20 MB/dosya · 40 MB/yükleme. 64 MP ve 16.000 px kenara kadar fotoğraflar kabul edilir. Büyük görseller otomatik olarak oranı korunarak düzenleme boyutuna küçültülür. Bilgisayarındaki orijinal dosya değişmez.</p>')
            if not studio.image_available():
                body+=i18n.detail('<p class="notice">Görsel işleme için Pillow kurulu değil. README kurulumunu uygulayın; diğer işlevler çalışır.</p>')
            else:
                body+=f'''<form method="post" action="/studio/upload" enctype="multipart/form-data">{hidden('csrf', token)}{hidden('sku', sku)}<div class="drop-zone" data-drop-zone data-max-files="{studio.MAX_IMAGES}" data-max-file-bytes="{studio.MAX_IMAGE_BYTES}" data-max-total-bytes="{studio.MAX_UPLOAD_BYTES}{i18n.detail('"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 16v4h18v-4M12 16V3M7 8l5-5 5 5" stroke-linecap="round" stroke-linejoin="round"/></svg><strong>Fotoğrafları buraya sürükle</strong><p>veya aşağıdan seç · JPG / PNG / WebP</p><label class="sr-only" for="studio-files">Bir veya birden çok fotoğraf seç</label><input id="studio-files" type="file" name="file" accept="image/jpeg,image/png,image/webp" multiple required><div class="file-list" data-file-list aria-live="polite"></div></div><button>Görselleri ekle</button></form>')}'''
            body+='</article>'
            if images:
                body+=i18n.detail('<article><h2>Hazırla / kırp / boyutlandır</h2><p>Yerel düzenleme kaynağı korunur. Yapılan işlem ayrı hazırlanmış kopya oluşturur (64–3000 px/kenar). Baskı ve kanal kuralları burada doğrulanmaz.</p>')
                details=hidden("sku",sku)+fields(select(i18n.detail('Kapsam'),"scope",[("product",i18n.detail('Bu ürün')),("catalog",i18n.detail('Tüm katalog görselleri (en fazla 20)'))],"product")+select(i18n.detail('Hangi görsel?'),"image_id",[("all",i18n.detail('Bu ürünün tüm görselleri'))]+[(x["id"],f"{i18n.detail('Görsel #')}{x['id']}") for x in images],"all")+select(i18n.detail('En-boy oranı'),"ratio",[("1:1",i18n.detail('Kare 1:1')),("4:5",i18n.detail('Dikey 4:5')),("3:4",i18n.detail('Dikey 3:4')),("16:9",i18n.detail('Yatay 16:9')),("custom",i18n.detail('Özel boyut'))],"1:1")+input_(i18n.detail('Genişlik (px)'),"width","1200",True,"number")+input_(i18n.detail('Yükseklik (özel oran için)'),"height","1200",True,"number")+select(i18n.detail('Yerleşim'),"fit",[("crop",i18n.detail('Kırp ve doldur')),("pad",i18n.detail('Beyaz boşlukla sığdır'))],"crop")+select(i18n.detail('Kırpma odağı'),"anchor",[(v,t) for v,t in (("center",i18n.detail('Orta')),("top",i18n.detail('Üst')),("bottom",i18n.detail('Alt')),("left",i18n.detail('Sol')),("right",i18n.detail('Sağ')))],"center")+select(i18n.detail('Döndür'),"rotation",[(x,x+"°") for x in ("0","90","180","270")],"0")+select(i18n.detail('Çıktı biçimi'),"fmt",[("JPEG","JPG"),("PNG","PNG")],"JPEG"))
                details+=i18n.detail('<details><summary>İnce kırpma (yüzde)</summary><p><small>Döndürülmüş görselin sol üstünden başlayan alan. Varsayılan tüm görsel.</small></p>')+fields(input_(i18n.detail('Sol %'),"crop_x","0",True,"number")+input_(i18n.detail('Üst %'),"crop_y","0",True,"number")+input_(i18n.detail('Genişlik %'),"crop_w","100",True,"number")+input_(i18n.detail('Yükseklik %'),"crop_h","100",True,"number"))+'</details>'
                preview_opts="".join(f'''<option value="{x['id']}{i18n.detail('">Görsel #')}{x['id']}</option>''' for x in images)
                preview=f"""{i18n.detail('<aside class="image-preview" data-image-preview hidden><h3>Canlı kırpma önizlemesi</h3><label>Önizlenen görsel<select data-preview-source>')}{preview_opts}{i18n.detail('</select></label><div class="canvas-stage"><canvas data-preview-canvas role="img" aria-label="Ürün görselinin yerel önizlemesi"></canvas></div><p data-preview-status aria-live="polite">Görsel hazırlanıyor…</p><p>Yaklaşık tarayıcı önizlemesi. Kaydetmeden önce kaynak değişmez; çıktıyı sunucu Pillow ile oluşturur. Toplu işlemde burada seçili tek görsel gösterilir.</p></aside>')}"""
                prep=form("prepare",token,details,i18n.detail('Hazırlanmış kopyayı oluştur')).replace('<form method="post"','<form data-preview-form method="post"',1)
                body+='<div class="image-workbench">'+prep+preview+i18n.detail('</div><details class="context-help"><summary>Görsel düzenleme ipuçları</summary><p>Oran, odak, döndürme ve kırpma yüzdeleri önizlemeye yansır. Kırpma, ürünün kenarlarını kesebilir; beyaz boşlukla sığdırma ürünün tamamını korur. Bir görsel ya da tüm seçili ürün görselleri için aynı ayarı kaydedebilirsin. Kaynak korunur.</p></details></article>')

                body+=i18n.detail('<article><h2>Önce / sonra</h2><div class="studio-photos">')
                for x in images:
                    i=x["id"]
                    body+=f'''<div class="photo-pair"><div><img src="{image_url(i, 'original')}" alt="{e(i18n.detail('Kaynak görsel'))} {i}" data-source-image="{i}{i18n.detail('" loading="lazy"><small>Düzenleme kaynağı · ')}{x['width']} × {x['height']}</small></div>'''
                    if x["prepared_mime"]:
                        body+=f'''<div><img src="{image_url(i, 'prepared')}" alt="{e(i18n.detail('Hazırlanmış görsel'))} {i}{i18n.detail('" loading="lazy"><small>Hazır · ')}{x['prepared_width']} × {x['prepared_height']}</small><a href="{image_url(i, 'prepared')}{i18n.detail('&amp;download=1">İndir</a></div>')}'''
                    else:body+=i18n.detail('<div class="photo-empty">Henüz hazırlanmadı</div>')
                    body+=i18n.detail('</div><details><summary>Görseli üründen kaldır</summary>')+form("remove_image",token,hidden("sku",sku)+hidden("image_id",i)+select(i18n.detail('Silme onayı'),"confirmed",[("0",i18n.detail('Silme')),("1",i18n.detail('Evet, yerel görseli kaldır'))],"0"),i18n.detail('Görseli kaldır'))+'</details>'
                body+='</div><p><a class="btn secondary" href="'+e("/studio/export?"+urlencode({"sku":sku}))+i18n.detail('">Ürün ve görselleri paketle</a></p></article>')
            body+=f'''<p><a class="btn" href="{e(href(sku=sku, tab='prices'))}{i18n.detail('">Satış koşullarına geç →</a></p>')}'''
    elif tab=="prices":
        body+=i18n.detail('<article><h2>Satış koşulları · tekli veya toplu</h2><p>Bir SKU veya çok sayıda SKU seç. Tutarları boş bırakırsan mevcut kayıt korunur. Komisyon oranı indirim sonrası satış fiyatından hesaplanır; kanalın gerçek komisyon sözleşmesi değildir.</p>')
        if selected_skus:body+=f"""<p class="notice success">{len(selected_skus)}{i18n.detail(' ürün katalogdan seçildi. Bu seçim yalnız bu sayfadaki plan oluşturma içindir; görünüm/tema değişirse yeniden seç.</p>')}"""
        scopes=[("selected",i18n.detail('Seçili SKU’lar')),("all",i18n.detail('Tüm katalog'))]
        modes=[("keep",i18n.detail('Koru')),("amount",i18n.detail('Sabit tutar')),("percent",i18n.detail('Yüzde'))]
        content=fields(select(i18n.detail('Ürün kapsamı'),"scope",scopes,"selected")+select(i18n.detail('Satış kanalı'),"channel_id",[("0",i18n.detail('Tüm mevcut kanal kayıtları'))]+[(x["id"],x["name"]) for x in channels],"0"))
        content+=f"""{i18n.detail('<label>Seçili SKU’lar (her satır bir SKU; tüm katalog için boş)<textarea name="skus" rows="3">')}{e(chr(10).join(selected_skus) if selected_skus else sku)}</textarea></label>"""
        content+=fields(input_(i18n.detail('Yeni satış fiyatı'),"price")+select(i18n.detail('İskonto yöntemi'),"discount_mode",modes,"keep")+input_(i18n.detail('İskonto değeri'),"discount_value")+select(i18n.detail('Komisyon yöntemi'),"commission_mode",modes,"keep")+input_(i18n.detail('Komisyon değeri'),"commission_value")+input_(i18n.detail('Kargo tutarı'),"shipping")+input_(i18n.detail('Diğer gider'),"other")+input_(i18n.detail('Kanal ürün kodu (tek ürün ve kanal)'),"channel_sku")+select(i18n.detail('Eksik kanal kaydı'),"include_missing",[("0",i18n.detail('Yalnız mevcut kayıtları güncelle')),("1",i18n.detail('Eksik kayıtları da oluştur (tek kanal ve fiyat gerekli)'))],"0"))
        body+=form("preview",token,content,i18n.detail('Değişiklikleri önizle'))+i18n.detail('<details class="context-help"><summary>İskonto ve komisyon nasıl hesaplanır?</summary><p>Sabit tutar doğrudan düşülür. Yüzde iskonto satış fiyatından; yüzde komisyon iskonto sonrası satış fiyatından hesaplanır. Koru mevcut tutarı değiştirmez. Önizlemede eski/yeni tutarı ve tahmini katkıyı kontrol et; onaylamadan yerel fiyat değişmez.</p></details></article>')
        if p:
            offers=[o for o in core.read_all(path)[2] if o["sku"]==sku]
            body+=i18n.detail('<article><h2>Bu ürünün mevcut kanal kayıtları</h2>')
            if offers:
                body+=i18n.detail('<div class="wrap"><table><thead><tr><th>Kanal</th><th>Fiyat</th><th>İskonto</th><th>Komisyon</th><th>Katkı</th></tr></thead><tbody>')
                for o in offers:
                    body+='<tr><td>'+e(o["channel_name"])+'</td>'+''.join('<td class="num">'+e(i18n.display_amount(o[k])+" "+o["currency"])+'</td>' for k in ("price","discount","commission","contribution"))+'</tr>'
                body+='</tbody></table></div>'
            else:body+=i18n.detail('<p>Henüz kanal fiyatı yok. Tek kanal seçip yeni kayıt oluştur.</p>')
            body+='</article>'
        history=studio.recent_plans(path)
        if history:
            body+=i18n.detail('<details class="optional-panel"><summary>Son fiyat planları</summary><div class="ops-list">')+''.join(f'''<a class="ops-row" href="{e(href(sku=sku, tab='prices', plan=r['id']))}"><b>Plan #{r['id']}</b><span class="badge neutral">{e({'READY': i18n.detail('Onay bekliyor'), 'APPLIED': i18n.detail('Kaydedildi'), 'STALE': i18n.detail('Eski plan'), 'CANCELLED': i18n.detail('İptal')}[r['state']])}</span></a>''' for r in history)+'</div></details>'
        if plan:
            state,rows=studio.read_plan(path,plan)
            labels={"READY":i18n.detail('Onay bekliyor'),"APPLIED":i18n.detail('Yerelde kaydedildi'),"CANCELLED":i18n.detail('İptal edildi'),"STALE":i18n.detail('Eski plan; yeniden hazırla')}
            def money(v,c):return i18n.display_amount(v)+" "+c
            def value(r,k):
                old=r["before"];new=r["after"];c=r["currency"]
                return e((i18n.detail('Yeni') if old is None else money(old[k],c))+" → "+money(new[k],c))
            hdr=["SKU",i18n.detail('Kanal'),i18n.detail('Kanal ürün kodu'),i18n.detail('Satış fiyatı'),i18n.detail('İskonto'),i18n.detail('Komisyon'),i18n.detail('Kargo'),i18n.detail('Diğer'),i18n.detail('Yeni katkı')]
            cells=[]
            for r in rows:
                cells.append([e(r["sku"]),e(r["channel"]),e(r["after"]["channel_sku"] or "—")]+[value(r,k) for k in studio.FIELDS]+[f'<span class="{"loss" if r["contribution"]<0 else "gain"}">{e(money(r["contribution"],r["currency"]))}</span>'])
            table='<div class="wrap"><table><thead><tr>'+''.join(f"<th>{x}</th>" for x in hdr)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f"<td>{x}</td>" for x in row)+'</tr>' for row in cells)+'</tbody></table></div>'
            negative=sum(r["contribution"]<0 for r in rows)
            body+=f"""<article id="preview"><h2>Plan #{e(plan)} · {e(labels[state])}</h2><p>{len(rows)}{i18n.detail(' kanal kaydı; ')}{negative}{i18n.detail(' negatif katkı. Yalnız yerel kayıtlar değişebilir.</p>')}"""+table
            if state=="READY":
                content=hidden("plan_id",plan)+hidden("decision","apply")
                if negative:content+=select(i18n.detail('Negatif katkı kayıtları'),"allow_loss",[("0",i18n.detail('Onaylamıyorum')),("1",i18n.detail('Negatif katkıya rağmen yerelde kaydet'))],"0")
                body+=form("finish",token,content,i18n.detail('Onayla ve yerelde kaydet'))+form("finish",token,hidden("plan_id",plan)+hidden("decision","cancel"),i18n.detail('Planı iptal et'))
            body+='</article>'
    else:
        body+=i18n.detail('<article><h2>Toplu ürün ekle</h2><p>Excel / CSV dosyasını kullan ya da aşağıdaki başlıklarla CSV satırlarını yapıştır. Mevcut SKU üzerine yazılmaz; hatalı satır varsa tüm işlem reddedilir.</p><p><a href="/samples/products-demo.csv">CSV örneği</a> · <a href="/samples/products-demo.xlsx">Excel örneği</a></p>')
        body+=f"""<form method="post" action="/import" enctype="multipart/form-data">{hidden('csrf', token)}{i18n.detail('<label>Ürün dosyası<input type="file" name="file" accept=".csv,.xlsx" required></label><button>Dosyadan ürün ekle</button></form>')}"""
        body+=form("csv",token,i18n.detail('<label>CSV satırları<textarea name="csv_text" rows="8" required placeholder="sku;name;barcode;currency;cost;stock&#10;SKU-01;Örnek ürün;00001;TRY;50;10"></textarea></label>'),i18n.detail('Satırları ekle'))+i18n.detail('</article><p><a class="btn secondary" href="/studio/export">Katalog taslağını ZIP indir (en fazla 100 ürün)</a></p>')
    return ui.shell(i18n.detail('Ürün hazırlama'),"catalog",body,demo,theme=theme,token=token,return_to=return_to,protected=protected,menu_layout=menu_layout,density=density)
