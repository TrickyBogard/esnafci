"""Local HTML for the listing test workspace and persistent simulated queue."""
import i18n
import json
from urllib.parse import urlencode
import core
import publishing

LABELS={"READY":"Onaya hazır","BLOCKED":"Engelli","QUEUED":"Kuyrukta","DONE":"Testte tamamlandı",
        "FAILED":"Test hatası — geri alındı","STALE":"Eski plan","CANCELLED":"İptal edildi"}
ISSUES={"MAPPING_MISSING":"Kanal SKU yok","MAPPING_DUPLICATE":"Kanal SKU çakışıyor","PROFILE_MISSING":"Ürün profili eksik",
        "CHANNEL_RULE_MISSING":"Kanal kuralı eksik","CATEGORY_UNMAPPED":"Kategori eşleşmemiş","BRAND_UNMAPPED":"Marka eşleşmemiş",
        "BARCODE_REQUIRED":"Barkod gerekli","DESCRIPTION_REQUIRED":"Açıklama gerekli","IMAGES_REQUIRED":"Görsel referansı gerekli",
        "REQUIRED_ATTRIBUTE":"Zorunlu özellik eksik","VALUE_UNMAPPED":"Özellik seçeneği eşleşmemiş","INVALID_TITLE":"Ürün adı geçersiz",
        "PRICE_INPUT_UNKNOWN":"Para birimi için fiyat kuralı eksik","INVALID_PRICE":"Geçersiz fiyat",
        "BELOW_MINIMUM":"Asgari katkının altında","CHANGE_LIMIT":"Fiyat değişimi sınırı aşıldı","PRICE_UNREACHABLE":"Hedef fiyat hesaplanamadı"}
MODES={"list":"Yeni ilan taslağı","stock":"Yalnız stok","both":"Stok + fiyat"}

def render(path,token,run_id=None,plan_id=None,page="0",stock_page="0",note="",demo=False,theme="light",return_to="/",protected=False,menu_layout='side',density='comfortable'):
    from app import CSS,e,form,table,field
    s=publishing.read(path,run_id,plan_id)
    run=s["run"]
    info=f'<div class="notice success">{e(i18n.feedback(note))}</div>' if note else ""
    common=i18n.detail('<article><h2>Toplu test oturumu</h2><p>Örnek iş akışı 2 farklı sektörden ürünü 6 sahte kanala hazırlar, sonra stok/fiyat kuyruğunda kontrollü hata ve yeniden deneme yapar. Tek düğme; gerçek katalog etkilenmez.</p>')
    common+=form("pub_demo_workflow",token,"",i18n.detail('Bütün örnek akışı çalıştır (12 ilan + kuyruk)'))
    common+=form("pub_demo",token,"",i18n.detail('Boş işlem kuyruklu örnek oturum aç'))
    common+=form("pub_catalog",token,"",i18n.detail('Katalog ve kanal kayıtlarından ayrı test kopyası oluştur'))
    common+=i18n.detail('<p><a href="/samples/listing-rules-template.json">Genel kural dosyası örneği</a></p><p><small>Kuralların kimlik ve komisyon değerleri kullanıcı tarafından sağlanır; hiçbir örnek gerçek pazaryeri API sözleşmesi değildir.</small></p></article>')
    body=f"""{info}{i18n.detail('<div class="notice"><b>YALNIZ SİMÜLASYON:</b> Bu ekran hiçbir mağazaya ürün, fiyat veya stok göndermez. Gerçek ürün, finans, kanal okuma ve stok kayıtları değişmez. Görsel adresleri ziyaret edilmez.</div>')}{common}"""
    def hidden(n,v):
        return f'<input type="hidden" name="{e(n)}" value="{e(v)}">'
    def href(r,p=None,pg=0,sp=0,anchor=""):
        q={"run":r,"page":pg,"stock_page":sp}
        if p is not None:q["plan"]=p
        return e("/publishing?"+urlencode(q)+anchor)
    def currency(v,cur):
        return "—" if v is None else e(i18n.display_amount(v)+" "+cur)
    if run is not None:
        rid=run["id"];state=s["state"];config=s["config"];listings=state["listings"];items={x["sku"]:x for x in state["items"]}
        runs=" ".join(f'<a class="badge" href="{href(x["id"])}">#{x["id"]} · {e(x["source"])}</a>' for x in s["runs"])
        body+=f"{i18n.detail('<article><h2>Test oturumu #')}{rid} · {e(run['source'])}{i18n.detail(' · Revizyon ')}{run['revision']}</h2>{runs}{i18n.detail('<p>Profilli SKU: ')}{len(config['profiles'])}{i18n.detail(' · Kuralı bulunan kanal: ')}{len(config['channels'])} · {sum((x['listed'] for x in listings))}/{len(listings)}{i18n.detail(' sahte ilan oluşturulmuş</p>')}"
        body+=f"""<p><a href="/publishing/config?run={rid}{i18n.detail('">Bu oturumun düzenlenebilir kural dosyasını indir</a> · Mevcut yerel SKU ve kanal adları hazırdır. Boş alanları ve kategori/marka/özellik eşlemelerini doldurun.</p>')}"""
        body+=f"""<form method="post" action="/pub_config/{rid}" enctype="multipart/form-data">{hidden('csrf', token)}{i18n.detail('<label>Kural dosyası (.json)<input type="file" name="file" accept=".json" required></label><button>Kuralları test oturumuna yükle</button></form>')}"""
        body+=i18n.detail('<p><small>Kural dosyası mevcut test profillerini ve eşlemeleri bütünüyle değiştirir. Aynı içerik tekrar yüklenirse revizyon değişmez. Zorunlu alanlar ve kategori/marka/özellik kimlikleri önizlemede denetlenir. Önceden oluşturulan sahte ilanların ürün detayları otomatik değiştirilmez.</small></p></article>')
        sku_options="".join(f'<option value="{e(x)}">{e(x)} · {e(items[x]["name"])}</option>' for x in items)
        body+=i18n.detail('<article id="inventory"><h2>Test stoku ve sahte ilanlar</h2>')
        body+=form("pub_stock",token,hidden("run_id",rid)+f'<label>SKU<select name="sku">{sku_options}</select></label>'+field(i18n.detail('Yeni test adedi'),"available"),i18n.detail('Yalnız test stokunu değiştir'))
        # Show aggregate inventory and listing state on one page (bounded).
        cap=30;sp=core.count(stock_page);last=max(0,(len(listings)-1)//cap);sp=min(sp,last)
        stock_total={}
        for l in listings:
            if l["listed"]:stock_total[l["sku"]]=stock_total.get(l["sku"],0)+l["mock_stock"]
        body+=table(["SKU",i18n.detail('Ürün'),i18n.detail('Kullanılabilir'),i18n.detail('Dağıtılmış'),i18n.detail('Fark')],[[e(x["sku"]),e(x["name"]),e(x["available"]),e(stock_total.get(x["sku"],0)),e(x["available"]-stock_total.get(x["sku"],0))] for x in list(items.values())[:100]])
        if len(items)>100:body+=f"{i18n.detail('<p><small>İlk 100/')}{len(items)}{i18n.detail(' ürün özeti; ilan tablosunun tüm sayfaları açılabilir.</small></p>')}"
        body+=table(["SKU",i18n.detail('Kanal'),i18n.detail('Kanal SKU'),i18n.detail('Durum'),i18n.detail('Test stok'),i18n.detail('Test fiyat')],[[e(l["sku"]),e(l["channel"]),e(l["channel_sku"] or "—"),i18n.detail('Sahte ilan') if l["listed"] else i18n.detail('Taslak bekliyor'),e(l["mock_stock"]),currency(l["price"],items[l["sku"]]["currency"])] for l in listings[sp*cap:(sp+1)*cap]])
        def pager(n,last,resource,pid=None,pg=0,sp=0):
            def a(i):return href(rid,pid,pg=i if resource=="plan" else pg,sp=i if resource=="inventory" else sp,anchor="#"+resource)
            return '<p>'+ (f'''<a href="{a(n - 1)}{i18n.detail('">Önceki</a> · ')}''' if n>0 else '')+f"{i18n.detail('Sayfa ')}{n + 1}/{last + 1}"+(f''' · <a href="{a(n + 1)}{i18n.detail('">Sonraki</a>')}''' if n<last else '')+'</p>'
        pid=s["plan"]["id"] if s["plan"] else None
        body+=pager(sp,last,"inventory",pid=pid)+'</article>'
        body+=i18n.detail('<article><h2>Yeni toplu önizleme</h2><p>İlan taslakları başlangıçta sıfır stokla oluşturulur. Sonraki stok planı kullanılabilir miktar eksi rezervi açılmış sahte kanallara bölüştürür. Fiyat planı, belirtilen para birimi için açık komisyon ve asgari katkı kuralını kullanır; maliyetler muhasebe kârı değildir. Bir engel varsa bütün grup durur.</p>')
        body+=form("pub_preview",token,hidden("run_id",rid)+i18n.detail('<label>İşlem türü<select name="mode"><option value="list">Toplu ilan</option><option value="stock">Yalnız stok</option><option value="both">Stok + fiyat</option></select></label>')+field(i18n.detail('Ürün başına rezerv'),"reserve","1")+field(i18n.detail('Azami fiyat değişimi (%)'),"max_change_pct","20"),i18n.detail('Önizleme oluştur'))
        body+=form("pub_drain",token,hidden("run_id",rid),i18n.detail('Bu oturumun onaylanmış kuyruğunu işle (sahte)'))
        body+=table(["Plan",i18n.detail('Tür'),i18n.detail('Durum'),i18n.detail('Deneme')],[[f'<a href="{href(rid,x["id"],anchor="#plan")}">#{x["id"]}</a>',e(i18n.detail(MODES[x["mode"]])),e(i18n.detail(LABELS[x["display_status"]])),e(x["attempts"])] for x in s["plans"]])+'</article>'
        plan=s["plan"]
        if plan:
            status=plan["status"];pid=plan["id"];rows=plan["rows"]
            display=next(x["display_status"] for x in s["plans"] if x["id"]==pid)
            pg=core.count(page);last=max(0,(len(rows)-1)//cap);pg=min(pg,last)
            body+=f"""<article id="plan"><h2>Plan #{pid} · {e(i18n.detail(MODES[plan['mode']]))} · {e(i18n.detail(LABELS[display]))}</h2><p>{len(rows)}{i18n.detail(' kayıt · ')}{sum((bool(x['issues']) for x in rows))}{i18n.detail(' engelli · ')}{plan['attempts']}{i18n.detail(' işlem denemesi · Plan revizyonu ')}{plan['revision']}</p>"""
            fixed=hidden("plan_id",pid)
            if status=="READY":
                body+=form("pub_approve",token,fixed,i18n.detail('Bu önizlemeyi onayla ve kuyruğa ekle'))
            if status=="QUEUED":
                body+=form("pub_process",token,fixed+hidden("outcome","success"),i18n.detail('Sahte kuyruğu uygula'))
                body+=form("pub_process",token,fixed+hidden("outcome","fail"),i18n.detail('Bilerek test hatası üret (tamamı geri alınır)'))
            if status=="FAILED":
                body+=form("pub_retry",token,fixed,i18n.detail('Yeniden kuyruğa al'))
            if status in ("READY","QUEUED","FAILED"):
                body+=form("pub_cancel",token,fixed,i18n.detail('Planı iptal et'))
            pr=[]
            for x in rows[pg*cap:(pg+1)*cap]:
                texts=[]
                for issue in x["issues"]:
                    prefix,sep,tail=issue.partition(": ")
                    texts.append(i18n.detail(ISSUES.get(prefix,prefix))+(sep+tail if sep else ""))
                if x["draft"] is not None:
                    draft=i18n.detail('<details><summary>Genel ilan taslağı (API değil)</summary><pre style="white-space:pre-wrap;max-width:500px">')+e(json.dumps(x["draft"],ensure_ascii=False,indent=2))+'</pre></details>'
                else:draft="—"
                pr.append([e(x["sku"]),e(x["channel"]),e(x["channel_sku"] or "—"),e(str(x["old_stock"] if x["old_stock"] is not None else "—")+" → "+str(x["new_stock"])),
                           currency(x["old_price"],x["currency"])+" → "+currency(x["new_price"],x["currency"]),
                           currency(x["contribution"],x["currency"]),e(" · ".join(texts) or i18n.detail('Engel yok')),e(i18n.detail(LABELS.get(plan["jobs"].get(x["listing_id"]),"—"))),draft])
            body+=table(["SKU",i18n.detail('Kanal'),i18n.detail('Kanal SKU'),i18n.detail('Stok'),i18n.detail('Fiyat'),i18n.detail('Katkı tahmini'),i18n.detail('Kontrol'),i18n.detail('Kuyruk kaydı'),i18n.detail('Taslak')],pr)
            body+=pager(pg,last,"plan",pid=pid,sp=sp)
            body+=i18n.detail('<h3>İşlem geçmişi</h3>')+table([i18n.detail('Zaman (UTC)'),i18n.detail('Olay')],[[e(x["created_at"]),e(i18n.detail(LABELS.get(x["event"],x["event"])))] for x in plan["events"]])+"</article>"
    from dashboard_ui import shell,heading
    return shell(i18n.detail('Toplu listeleme'),"publishing",heading(i18n.detail('Toplu listeleme ve işlem kuyruğu'),i18n.detail('Kategori, marka, özellik eşleştirme ve güvenli toplu işlem'))+body,demo,theme=theme,token=token,return_to=return_to,protected=protected,menu_layout=menu_layout,density=density)
