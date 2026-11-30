"""Local development UI. Binds exclusively to loopback, never contacts marketplaces."""
import argparse
import json
from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer as _HTTPServer
import socket
from pathlib import Path
import secrets
import sys
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs, parse_qsl, urlsplit, urlencode
import core
import imports
import finance
import automation
import simulation
import marketplace
from marketplace import browser_assistant
import read_workspace
import read_ui
import publishing
import publish_ui

import dashboard_ui as ui
import help_ui
import local_access
import i18n
import product_studio
import studio_ui
import catalog_workspace
import channel_profiles
import file_wizard
import template_export
import channels_ui
CSS = ui.CSS

def e(value):
    return escape(str(value), quote=True)

def field(label,name,value="",kind="text",required=True):
    req = " required" if required else ""
    return f'<label>{e(label)}<input name="{e(name)}" type="{kind}" value="{e(value)}"{req}></label>'

def form(action, token, fields, button):
    return f'<form method="post" action="/{action}"><input type="hidden" name="csrf" value="{e(token)}"><div class="fields">{fields}</div><button>{e(button)}</button></form>'

def table(headers, rows):
    numeric={i18n.detail('Adet'),i18n.detail('Başlangıç'),i18n.detail('Kalan test stoku'),i18n.detail('Birim maliyet'),i18n.detail('Fiziksel stok'),i18n.detail('Fiyat'),i18n.detail('İndirim'),i18n.detail('Komisyon'),i18n.detail('Kargo'),i18n.detail('Diğer'),i18n.detail('Katkı tahmini'),i18n.detail('Sipariş'),i18n.detail('İndirim sonrası satış'),i18n.detail('Kayıtlı net hareket'),i18n.detail('Bildirilen ödeme'),i18n.detail('Brüt'),i18n.detail('Satıcı indirimi'),i18n.detail('Satış tutarı'),i18n.detail('Kayıtlı alacak'),i18n.detail('Ürün maliyeti'),i18n.detail('Net hareket'),i18n.detail('Geçici katkı'),i18n.detail('Tutar'),i18n.detail('Bağlı net hareket'),i18n.detail('Ödeme − hareket farkı')}
    attrs=[' class="num"' if h in numeric else "" for h in headers]
    head = "".join(f"<th{attrs[i]}>{e(h)}</th>" for i,h in enumerate(headers))
    body = "".join("<tr>"+"".join(f"<td{attrs[i]}>{cell}</td>" for i,cell in enumerate(row))+"</tr>" for row in rows)
    if not body:
        body = f'''<tr><td colspan="{len(headers)}{i18n.detail('">Henüz kayıt yok.</td></tr>')}'''
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

def simulator_panel(path,token,channels,run_id=None):
    runs,rid,stock,orders=simulation.read(path,run_id)
    panel=i18n.detail('<article id="simulation"><h2>Sipariş ve ortak stok simülasyonu</h2><p><small>Gerçek katalog stokundan kopya alınır. Test siparişleri sadece bu kopyayı değiştirir. Önceki oturumlar silinmez.</small></p>')
    if rid is None:
        panel+=form("sim_start",token,"",i18n.detail('Yeni test oturumu oluştur'))
        return panel+i18n.detail('<p>Önce ürün ekleyin veya örnek dosyayı içe aktarın, ardından yeni test oturumu oluşturun.</p></article>')
    session_tools=i18n.detail('<details><summary>Test oturumları ve stok durumu</summary>')+form("sim_start",token,"",i18n.detail('Yeni test oturumu oluştur'))+'<div class="channels">'+''.join(f"""<a class="badge" href="/?run={r['id']}#simulation">Test #{r['id']}{(i18n.detail(' · açık') if r['id'] == rid else '')}</a>""" for r in runs[:50])+'</div>'
    session_tools+=f"<h3>Test #{rid}{i18n.detail(' — stok</h3>')}"
    session_tools+=table(["SKU",i18n.detail('Ürün'),i18n.detail('Başlangıç'),i18n.detail('Kalan test stoku')],[[e(x["sku"]),e(x["name"]),e(x["initial_stock"]),e(x["available"])] for x in stock])+"</details>"
    hidden=f'<input type="hidden" name="run_id" value="{rid}">'
    skus="".join(f'<option value="{e(x["sku"])}">{e(x["sku"])} — {e(x["name"])}</option>' for x in stock)
    channel_options="".join(f'<option value="{c["id"]}">{e(c["name"])}</option>' for c in channels)
    order_tools=i18n.detail('<details class="new-order"><summary>Yeni test siparişi oluştur</summary>')
    order_tools+=form("sim_order",token,hidden+f"""{i18n.detail('<label>Kanal<select name="channel_id" required>')}{channel_options}</select></label>"""+field(i18n.detail('Sahte sipariş kimliği'),"external_id","TEST-"+secrets.token_hex(4).upper())+f"""{i18n.detail('<label>Ürün<select name="sku" required>')}{skus}</select></label>"""+field(i18n.detail('Adet'),"qty","1"),i18n.detail('Test siparişini işle'))
    order_tools+=i18n.detail('<p><small>Aynı kanal ve kimlik tekrar gelirse stok değişmez. Aynı kimliğin farklı ürünü veya adedi reddedilir.</small></p></details>')
    json_tools=i18n.detail('<details><summary>Trendyol v2 biçiminde örnek paket (JSON)</summary><p><small>Belgedeki sınırlı Created alanlarını kullanan sentetik paket. Gerçek API çağrısı, paket bölünmesi veya canlı durum geçişi yapılmaz. Barkod test kataloğunda tekil olmalıdır.</small></p><p><a href="/samples/trendyol-created-demo.json">Örnek JSON indir</a> (örnek katalogla uyumlu)</p>')
    json_tools+=form("sim_trendyol",token,hidden+i18n.detail('<label>Sentetik JSON<textarea name="payload" rows="9" required placeholder="Örnek JSON içeriğini buraya yapıştırın."></textarea></label>'),i18n.detail('Örnek paketi işle'))+"</details>"
    rows=[]
    for o in orders:
        cancel=form("sim_cancel",token,f'<input type="hidden" name="order_id" value="{o["id"]}">',i18n.detail('Test iptali')) if o["status"]=="ACCEPTED" else i18n.detail('İptal edildi')
        rows.append([e(o["channel_name"]),e(o["external_id"]),e(o["order_number"]),e(", ".join(f'{x["sku"]} × {x["qty"]}' for x in o["lines"])),e(i18n.detail('Kabul') if o["status"]=="ACCEPTED" else i18n.detail('İptal')),cancel])
    panel+=f"<p><small>Test #{rid} · {len(orders)}{i18n.detail(' sipariş</small></p>')}"+order_tools+i18n.detail('<h3>Test siparişleri</h3>')+table([i18n.detail('Kanal'),i18n.detail('Paket / kimlik'),i18n.detail('Sipariş no'),i18n.detail('Kalemler'),i18n.detail('Durum'),i18n.detail('İşlem')],rows)+session_tools+json_tools+"</article>"
    return panel

SAMPLES={
    "/samples/products-demo.csv":("products-demo.csv","text/csv; charset=utf-8"),
    "/samples/products-demo.xlsx":("products-demo.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "/samples/listing-rules-template.json":("listing-rules-template.json","application/json"),
    "/samples/channel-read-template.json":("channel-read-template.json","application/json"),
    "/samples/trendyol-created-demo.json":("trendyol-created-demo.json","application/json"),
}

SAMPLES.update({f"/samples/finance-{kind}-template.csv":(f"finance-{kind}-template.csv","text/csv; charset=utf-8") for kind in finance.HEADERS})

def multipart(content_type,body):
    # Parse only a bounded body, fixed form fields, never write uploaded files to disk.
    if "\r" in content_type or "\n" in content_type or len(content_type)>300:
        raise ValueError("Geçersiz dosya yükleme başlığı.")
    msg=BytesParser(policy=policy.default).parsebytes(("Content-Type: "+content_type+"\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii")+body)
    if not msg.is_multipart() or msg.defects:
        raise ValueError("Geçersiz dosya formu.")
    parts={}
    for part in msg.iter_parts():
        if part.is_multipart() or part.defects or part.get_content_disposition()!="form-data":
            raise ValueError("Geçersiz form alanı.")
        name=part.get_param("name",header="content-disposition")
        if name not in ("csrf","file") or name in parts:
            raise ValueError("Tekrarlı veya geçersiz form alanı.")
        parts[name]=(part.get_filename(),part.get_payload(decode=True))
    if set(parts)!={"csrf","file"} or parts["csrf"][0] is not None or not parts["file"][0]:
        raise ValueError("Dosya veya işlem anahtarı eksik.")
    return parts["csrf"][1].decode("utf-8"),parts["file"][0],parts["file"][1]


def media_multipart(content_type,body):
    if "\r" in content_type or "\n" in content_type or len(content_type)>300:
        raise ValueError("Geçersiz görsel formu.")
    msg=BytesParser(policy=policy.default).parsebytes(("Content-Type: "+content_type+"\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii")+body)
    if not msg.is_multipart() or msg.defects:raise ValueError("Geçersiz görsel formu.")
    metadata={};files=[]
    for part in msg.iter_parts():
        if part.is_multipart() or part.defects or part.get_content_disposition()!="form-data":raise ValueError("Geçersiz form alanı.")
        name=part.get_param("name",header="content-disposition")
        raw=part.get_payload(decode=True)
        if name=="file" and part.get_filename():
            if len(files)>=product_studio.MAX_IMAGES or not raw or len(raw)>product_studio.MAX_IMAGE_BYTES:raise ValueError("En fazla 10 görsel; her dosya 1 bayt–20 MB olmalı.")
            files.append(raw)
        elif name in ("csrf","sku") and part.get_filename() is None and name not in metadata and raw is not None and len(raw)<=400:
            metadata[name]=raw.decode("utf-8")
        else:raise ValueError("Geçersiz veya tekrarlı alan.")
    if set(metadata)!={"csrf","sku"} or not files:raise ValueError("Görsel veya işlem anahtarı eksik.")
    return metadata["csrf"],metadata["sku"],files


def wizard_multipart(content_type,body,allowed_fields):
    if "\r" in content_type or "\n" in content_type or len(content_type)>300:
        raise ValueError("Geçersiz dosya yükleme başlığı.")
    msg=BytesParser(policy=policy.default).parsebytes(("Content-Type: "+content_type+"\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii")+body)
    if not msg.is_multipart() or msg.defects:
        raise ValueError("Geçersiz dosya formu.")
    fields={}
    file_part=None
    for part in msg.iter_parts():
        if part.is_multipart() or part.defects or part.get_content_disposition()!="form-data":
            raise ValueError("Geçersiz form alanı.")
        name=part.get_param("name",header="content-disposition")
        raw=part.get_payload(decode=True)
        if name=="file":
            if file_part is not None or not part.get_filename() or raw is None or not 0<len(raw)<=imports.MAX_BYTES:
                raise ValueError("Dosya eksik, boş veya 5 MB sınırını aşıyor.")
            file_part=(part.get_filename(),raw)
        elif name in ("csrf",*allowed_fields) and part.get_filename() is None and name not in fields and raw is not None and len(raw)<=512:
            fields[name]=raw.decode("utf-8")
        else:
            raise ValueError("Geçersiz veya tekrarlı form alanı.")
    if "csrf" not in fields or file_part is None:
        raise ValueError("Dosya veya işlem anahtarı eksik.")
    csrf=fields.pop("csrf")
    return csrf,file_part[0],file_part[1],fields


def finance_panel(path,token,dataset):
    report=finance.report(path,dataset)
    demo=dataset=="demo"
    fmt=lambda n,c: e(i18n.detail('— / bilinmiyor') if n is None else i18n.display_amount(n)+" "+c)
    state_names={"CURRENCY_REVIEW":i18n.detail('Para birimi uyuşmuyor'),"NO_EVENTS":i18n.detail('Hareket yok'),"REFUND_REVIEW":i18n.detail('İade: maliyet incele'),"COST_UNKNOWN":i18n.detail('Maliyet bilinmiyor'),"CREDIT_REVIEW":i18n.detail('Satış alacağı uyuşmuyor'),"PROVISIONAL":i18n.detail('Geçici gösterge'),"MATCH":i18n.detail('Tutar eşleşiyor'),"DIFFERENCE":i18n.detail('Fark var'),"UNMATCHED":i18n.detail('Eşleşmedi'),"UNALLOCATED":i18n.detail('Bağlanmamış'),"MATCHED":i18n.detail('Eşleşti')}
    type_names={"SALE_CREDIT":i18n.detail('Satış alacağı'),"COMMISSION":i18n.detail('Komisyon'),"SHIPPING":i18n.detail('Kargo'),"SERVICE":i18n.detail('Hizmet'),"REFUND":i18n.detail('İade'),"DISCOUNT":i18n.detail('Ek kesinti/indirim'),"WITHHOLDING":i18n.detail('Stopaj/kesinti'),"ADJUSTMENT":i18n.detail('Düzeltme'),"OTHER":i18n.detail('Diğer')}
    panel=i18n.detail('<article id="finance"><h2>Sipariş, hakediş ve kârlılık takibi</h2>')
    panel+=i18n.detail('<div class="channels"><a class="badge" href="/?finance=demo#finance">Örnek finans verileri')+(i18n.detail(' · açık') if demo else "")+i18n.detail('</a><a class="badge" href="/?finance=local#finance">Yerel içe aktarılan kayıtlar')+(i18n.detail(' · açık') if not demo else "")+'</a></div>'
    if demo:
        panel+=i18n.detail('<p class="notice"><b>ÖRNEK VERİ:</b> Bu kayıtlar tamamen sentetiktir; gerçek mali kayıtlarla veya stok simülasyonuyla birleşmez.</p>')
        panel+=form("finance_demo",token,"",i18n.detail('Örnek finans kayıtlarını yükle'))
    else:
        panel+=i18n.detail('<p class="notice"><b>Yerel dosya kayıtları:</b> Kullanıcının yüklediği veriler doğrulanmış banka veya pazaryeri verisi kabul edilmez. Dosyalar birbirinden ayrı aktarılır; canlı stok etkilenmez.</p>')
        panel+=i18n.detail('<details><summary>Finans kayıtlarını dosyadan aktar</summary>')
        panel+=f'<p><a class="btn secondary small" href="/wizard?target_kind=finance_orders">{e(i18n.detail("Özel kanal formatları için Dosya Eşleştirme Sihirbazı"))} →</a></p>'
        for kind,title in [("orders",i18n.detail('Sipariş satırları')),("transactions",i18n.detail('Hakediş hareketleri')),("payouts",i18n.detail('Banka/ödeme kaydı'))]:
            panel+=f'''<p><b>{e(title)}</b> · <a href="/samples/finance-{kind}{i18n.detail('-template.csv">Boş CSV şablonu indir</a></p><form method="post" action="/finance_import/')}{kind}" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{e(token)}{i18n.detail('"><label>CSV dosyası<input type="file" name="file" accept=".csv" required></label><button>Dosyayı aktar</button></form>')}'''
        panel+="</details>"
    groups=report["groups"]
    panel+=i18n.detail('<h3>Kanal ve para birimi özeti</h3>')
    panel+=table([i18n.detail('Kanal'),i18n.detail('Para birimi'),i18n.detail('Sipariş'),i18n.detail('İndirim sonrası satış'),i18n.detail('Kayıtlı net hareket'),i18n.detail('Bildirilen ödeme')],[[e(x["channel"]),e(x["currency"]),e(x["orders"]),fmt(x["expected"],x["currency"]) if x["orders"] else "—",fmt(x["recorded_net"],x["currency"]) if x["event_count"] else "—",fmt(x["paid"],x["currency"]) if x["payout_count"] else "—"] for x in groups])
    panel+=i18n.detail('<small>Para birimleri birbiriyle toplanmaz. Net hareketlerden banka ödemesi ikinci kez düşülmez.</small>')
    panel+=i18n.detail('<details><summary>Sipariş bazında kayıtlı katkı göstergesi</summary>')
    rows=[]
    for x in report["orders"]:
        c=x["currency"]
        items=", ".join(f'{r["sku"]} × {r["quantity"]}' for r in x["lines"])
        rows.append([e(x["channel"]),e(x["order_ref"]),e(i18n.display_date(x["order_date"])),e(items),fmt(x["gross"],c),fmt(x["discount"],c),fmt(x["expected"],c),fmt(x["sale_credit"],c),fmt(x["cost"],c),fmt(x["recorded_net"],c),fmt(x["contribution"],c),e(state_names[x["state"]])])
    panel+=table([i18n.detail('Kanal'),i18n.detail('Sipariş'),i18n.detail('Tarih'),i18n.detail('Kalemler'),i18n.detail('Brüt'),i18n.detail('Satıcı indirimi'),i18n.detail('Satış tutarı'),i18n.detail('Kayıtlı alacak'),i18n.detail('Ürün maliyeti'),i18n.detail('Net hareket'),i18n.detail('Geçici katkı'),i18n.detail('Durum')],rows)
    panel+=i18n.detail('<p><small>Geçici katkı = kayıtlı net hakediş hareketleri − girilen tarihsel ürün maliyeti. Kesintilerin tamamı geldiği doğrulanmadı. Vergi, iade sonrası ürünün durumu, sabit gider ve muhasebe kârı bu göstergeye otomatik dahil değildir. İade veya eksik/uyuşmayan satış alacağı/maliyet halinde katkı değeri gösterilmez. Siparişin güncel katalog maliyetiyle geçmiş maliyeti karıştırılmaz.</small></p></details>')
    panel+=i18n.detail('<h3>Ödeme tutarı karşılaştırması</h3>')
    rows=[]
    for x in report["payouts"]:
        c=x["currency"]
        color="var(--error-text)" if x["state"]=="DIFFERENCE" else "var(--ok-text)" if x["state"]=="MATCH" else "var(--muted)"
        rows.append([e(x["channel"]),e(x["payout_ref"]),e(i18n.display_date(x["paid_date"])),fmt(x["recorded_net"],c),fmt(x["amount"],c),fmt(x["difference"],c),f'<b style="color:{color}">{e(state_names[x["state"]])}</b>'])
    panel+=table([i18n.detail('Kanal'),i18n.detail('Ödeme ID'),i18n.detail('Tarih'),i18n.detail('Bağlı net hareket'),i18n.detail('Bildirilen ödeme'),i18n.detail('Ödeme − hareket farkı'),i18n.detail('Durum')],rows)
    panel+=i18n.detail('<small>Sıfır fark yalnızca yüklenen tutarların aritmetik eşleşmesidir; banka teyidi değildir.</small>')
    panel+=i18n.detail('<details><summary>Hakediş hareketleri</summary>')
    panel+=table([i18n.detail('Kanal'),i18n.detail('Tarih'),i18n.detail('Hareket ID'),i18n.detail('Tür'),i18n.detail('Tutar'),i18n.detail('Sipariş'),i18n.detail('Sipariş eşleme'),i18n.detail('Ödeme'),i18n.detail('Ödeme eşleme')],[[e(x["channel"]),e(i18n.display_date(x["event_date"])),e(x["event_ref"]),e(type_names[x["kind"]]),fmt(x["amount"],x["currency"]),e(x["order_ref"] or "—"),e(state_names[x["order_link"]]),e(x["payout_ref"] or "—"),e(state_names[x["payout_link"]])] for x in report["events"]])
    panel+=i18n.detail('<small>Eşleşmemiş veya bağlanmamış hareketler toplamdan gizlenmez; sipariş veya ödeme ile ilişkilendirildiği varsayılmaz.</small></details></article>')
    return panel


def automation_panel(path,token,run_id=None):
    runs,run,items,listings,plans=automation.read(path,run_id)
    fmt=lambda n,c: i18n.detail('— / bilinmiyor') if n is None else e(i18n.display_amount(n)+" "+c)
    raw=lambda n: "" if n is None else core.format_amount(n).replace(",",".")
    status={"READY":i18n.detail('Uygulanabilir (simülasyon)'),"BLOCKED":i18n.detail('Engellendi'),"APPLIED":i18n.detail('Simülasyona uygulandı'),"STALE":i18n.detail('Güncelliğini kaybetti')}
    issues={"MAPPING_MISSING":i18n.detail('Kanal ürün kodu eksik'),"MAPPING_DUPLICATE":i18n.detail('Kanal ürün kodu çakışıyor'),"PRICE_INPUT_UNKNOWN":i18n.detail('Komisyon/hedef katkı eksik'),"INVALID_PRICE":i18n.detail('Geçersiz fiyat'),"BELOW_MINIMUM":i18n.detail('Hedef katkı altında'),"CHANGE_LIMIT":i18n.detail('Fiyat değişimi sınırı aşıldı'),"PRICE_UNREACHABLE":i18n.detail('Hedefe uygun fiyat hesaplanamadı')}
    panel=i18n.detail('<article id="automation"><h2>Stok ve fiyat otomasyonu</h2><p class="notice"><b>SİMÜLASYON:</b> Bu işlemler hiçbir gerçek mağazaya gönderilmez. Katalog ve mali kayıtlar değişmez. Önizleme oluşturulur; yalnız onaylanan, güncel ve engeli olmayan plan sahte kanal kayıtlarına uygulanır.</p>')
    panel+=form("auto_demo",token,"",i18n.detail('Örnek otomasyon oturumu oluştur'))
    panel+=form("auto_catalog",token,"",i18n.detail('Katalog ve kanal fiyatlarından ayrı test kopyası oluştur'))
    if not run:
        return panel+i18n.detail('<p>Örnek oturumla hemen deneyebilirsiniz; katalog kopyası için kayıtlı kanal ürünleri gerekir.</p></article>')
    rid=run["id"]
    panel+='<div class="channels">'+''.join(f"""<a class="badge" href="/?auto={r['id']}{i18n.detail('#automation">Oturum #')}{r['id']}{(i18n.detail(' · açık') if r['id'] == rid else '')}</a>""" for r in runs[:50])+'</div>'
    panel+=f"{i18n.detail('<h3>Oturum #')}{rid} — {(i18n.detail('örnek') if run['source'] == 'demo' else i18n.detail('yerel katalog kopyası'))}{i18n.detail(' · Revizyon ')}{run['revision']}</h3>"
    panel+=table(["SKU",i18n.detail('Ürün'),i18n.detail('Maliyet'),i18n.detail('Kullanılabilir test stok')],[[e(x["sku"]),e(x["name"]),fmt(x["cost"],x["currency"]),e(x["available"])] for x in items])
    sku_options="".join(f'<option value="{e(x["sku"])}">{e(x["sku"])}</option>' for x in items)
    hidden=f'<input type="hidden" name="run_id" value="{rid}">'
    panel+=i18n.detail('<details><summary>Test stoğunu değiştir (ör. yeni sipariş etkisini dene)</summary>')
    panel+=form("auto_stock",token,hidden+f"""{i18n.detail('<label>Ürün<select name="sku" required>')}{sku_options}</select></label>"""+field(i18n.detail('Yeni kullanılabilir adet'),"available"),i18n.detail('Yalnız test stokunu değiştir'))+"</details>"
    item_by_sku={x["sku"]:x for x in items}
    panel+=i18n.detail('<h3>Sahte kanal kayıtları</h3>')
    panel+=table(["SKU",i18n.detail('Kanal'),i18n.detail('Kanal kodu'),i18n.detail('Sahte fiyat'),i18n.detail('Sahte stok'),i18n.detail('Satıcı indirimi'),i18n.detail('Kargo'),i18n.detail('Diğer'),i18n.detail('Varsayılan komisyon %'),i18n.detail('Minimum katkı')],[
        [e(x["sku"]),e(x["channel"]),e(x["channel_sku"] or "—"),fmt(x["price"],item_by_sku[x["sku"]]["currency"]),e(x["mock_stock"]),fmt(x["discount"],item_by_sku[x["sku"]]["currency"]),fmt(x["shipping"],item_by_sku[x["sku"]]["currency"]),fmt(x["other"],item_by_sku[x["sku"]]["currency"]),e(raw(x["rate_bps"]) or "—"),fmt(x["minimum"],item_by_sku[x["sku"]]["currency"])] for x in listings])
    panel+=i18n.detail('<details><summary>Kanal bazında fiyat varsayımlarını ayarla</summary><p><small>Komisyon, satış fiyatı eksi sabit satıcı indirimi üzerinden varsayılan oranla hesaplanır. Güncel gerçek komisyon oranı olduğu iddia edilmez. Hedef fiyat boşsa motor minimum katkıyı sağlayan en düşük pozitif fiyatı bulur.</small></p>')
    for x in listings:
        panel+=f'<p><b>{e(x["sku"])} · {e(x["channel"])} ({e(item_by_sku[x["sku"]]["currency"])})</b></p>'
        panel+=form("auto_config",token,f'<input type="hidden" name="listing_id" value="{x["id"]}">'+field(i18n.detail('Komisyon oranı (%)'),"rate",raw(x["rate_bps"]),required=False)+field(i18n.detail('Minimum birim katkı'),"minimum",raw(x["minimum"]),required=False)+field(i18n.detail('İsteğe bağlı hedef fiyat'),"target_price",raw(x["target_price"]),required=False),i18n.detail('Test kuralını kaydet'))
    panel+=i18n.detail('</details><h3>Değişiklik önizlemesi</h3>')
    panel+=form("auto_preview",token,hidden+i18n.detail('<label>Plan türü<select name="mode"><option value="both">Stok + fiyat</option><option value="stock">Yalnız stok</option></select></label>')+field(i18n.detail('Her ürün için stok rezervi'),"buffer","0")+field(i18n.detail('En fazla fiyat değişimi (%)'),"max_change_pct","20"),i18n.detail('Önizleme oluştur'))
    panel+=i18n.detail('<small>Stok dağılımı: (kullanılabilir − rezerv) kanallar arasında eşit bölünür; kalan adet en küçük kanal kimliğinden başlayarak verilir. Dağıtım toplamı hiçbir zaman kullanılabilir adedi aşmaz. Yalnız stok planında fiyat güvenliği doğrulanmaz.</small>')
    for p in plans[:20]:
        color="var(--ok-text)" if p["display_status"] in ("READY","APPLIED") else "var(--error-text)"
        panel+=f'<details {"open" if p is plans[0] else ""}><summary>Plan #{p["id"]} — <b style="color:{color}">{e(status[p["display_status"]])}</b></summary>'
        panel+=table(["SKU",i18n.detail('Kanal'),i18n.detail('Stok (eski → yeni)'),i18n.detail('Fiyat (eski → yeni)'),i18n.detail('En düşük fiyat'),i18n.detail('Tahmini katkı'),i18n.detail('Kontrol')],[
            [e(x["sku"]),e(x["channel"]),e(f'{x["old_stock"]} → {x["new_stock"]}'),fmt(x["old_price"],x["currency"])+" → "+fmt(x["new_price"],x["currency"]),fmt(x["floor"],x["currency"]),fmt(x["contribution"],x["currency"]),e("; ".join(issues[i] for i in x["issues"]) or i18n.detail('Engel yok'))] for x in p["rows"]])
        if p["display_status"]=="READY":
            panel+=form("auto_apply",token,f'<input type="hidden" name="plan_id" value="{p["id"]}">',i18n.detail('Planı yalnız simülasyona uygula'))
        panel+="</details>"
    panel+=i18n.detail('<p><small>En fazla son 20 plan gösterilir. Kural, test stoku veya sahte fiyat değiştiğinde eski plan uygulanamaz. Engelli planlar hiçbir sahte kaydı bile değiştirmez. Tahmini katkı, muhasebe kârı değildir.</small></p></article>')
    return panel


def page(path, token, note="", error=False, run_id=None, finance_dataset="demo", auto_run=None, view="overview", query="", edit="", demo=False, theme="light", return_to="/", protected=False, menu_layout="side",density="comfortable",sort="name",cat_page="1"):
    products,channels,offers=core.read_all(path)
    money=lambda x,c: e(f"{i18n.display_amount(x)} {c}")
    from urllib.parse import urlencode
    query=core.clean(query,i18n.detail('Arama'),required=False,limit=200)
    edit=core.clean(edit,"SKU",required=False,limit=100)
    if view not in ui.VIEWS: view="overview"
    selected=next((p for p in products if p["sku"]==edit),None)
    if edit and selected is None: raise ValueError(i18n.detail('Ürün bulunamadı.'))
    catalog_grid=catalog_workspace.render(products,query,sort,cat_page,edit,token)
    offer_rows=[[e(o["sku"]),e(o["channel_name"]),e(o["channel_sku"] or "—"),money(o["price"],o["currency"]),money(o["discount"],o["currency"]),money(o["commission"],o["currency"]),money(o["shipping"],o["currency"]),money(o["other"],o["currency"]),f'<b style="color:{"var(--error-text)" if o["contribution"]<0 else "var(--ok-text)"}">{money(o["contribution"],o["currency"])}</b>'] for o in offers]
    current=selected or dict(sku="",name="",barcode="",currency="TRY",cost=0,stock=0)
    product_fields=field(i18n.detail('Ürün SKU'),"sku",current["sku"])+field(i18n.detail('Ürün adı'),"name",current["name"])+field(i18n.detail('Barkod (isteğe bağlı)'),"barcode",current["barcode"] or "",required=False)+field(i18n.detail('Para birimi'),"currency",current["currency"])+field(i18n.detail('Birim maliyet'),"cost",i18n.input_amount(current["cost"]) if selected else "")+field(i18n.detail('Fiziksel stok'),"stock",current["stock"])
    if selected: product_fields=product_fields.replace('name="sku"','name="sku" readonly',1)
    sku_options="".join(f'<option value="{e(p["sku"])}">{e(p["sku"])} — {e(p["name"])} ({e(p["currency"])})</option>' for p in products)
    channel_options="".join(f'<option value="{c["id"]}">{e(c["name"])}</option>' for c in channels)
    offer_fields=f"""{i18n.detail('<label>Ürün<select name="sku" required>')}{sku_options}{i18n.detail('</select></label><label>Kanal<select name="channel_id" required>')}{channel_options}</select></label>"""+field(i18n.detail('Kanal ürün kodu'),"channel_sku",required=False)+field(i18n.detail('Satış fiyatı'),"price")+field(i18n.detail('Satıcı indirimi'),"discount","0")+field(i18n.detail('Komisyon tutarı'),"commission","0")+field(i18n.detail('Kargo gideri'),"shipping","0")+field(i18n.detail('Diğer gider'),"other","0")
    channel_badges="".join(f"""<span class="badge">{e(c['name'])}{i18n.detail(' · manuel</span>')}""" for c in channels)
    message=f'<div class="notice{" success" if not error else ""}" role="{"alert" if error else "status"}">{e(i18n.feedback(note))}</div>' if note else ""
    parts={}
    _,_,_,sim_orders=simulation.read(path,run_id)
    f_report=finance.report(path,"demo")
    pub=publishing.read(path)
    counts=[p["display_status"] for p in pub["plans"]]
    body=ui.overview(products,channels,offers,len(sim_orders),len(f_report["orders"]),sum(x["listed"] for x in pub["state"]["listings"]) if pub["state"] else 0,demo,pending=sum(x in ("READY","QUEUED") for x in counts),blocked=sum(x in ("BLOCKED","FAILED","STALE") for x in counts))
    parts["overview"]=body
    close_editor=f'''<a class="drawer-close" href="{e(catalog_workspace.url(q=query, sort=sort, cat_page=cat_page))}{i18n.detail('#catalog" aria-label="Düzenlemeyi kapat">Kapat ×</a>')}''' if selected else ""
    editor_attrs=f' role="region" aria-label="{e(i18n.detail("Ürün ayrıntıları"))}"' if selected else ""
    editor=f'''<div class="editor"{editor_attrs}>{close_editor}<details {('open' if selected or not products else '')}><summary>{(i18n.detail('Ürünü düzenle') if selected else i18n.detail('Yeni ürün ekle'))}</summary>{form('product', token, product_fields, i18n.detail('Ürün kaydet / güncelle'))}</details></div>'''
    parts["catalog"]=ui.heading(i18n.detail('Ürünler'),i18n.detail('Ürünlerini, stoklarını ve maliyetlerini yönet.'),i18n.detail('<div class="actions"><a class="btn" href="/studio">Ürün hazırlama</a><a class="btn secondary" href="/wizard">Dosya eşleştirme sihirbazı</a></div>'))+f"""{i18n.detail('\n<article id="catalog"><h2>Merkezi ürün kataloğu</h2><p><small>Aynı SKU ile yeniden kaydetmek ilgili kaydı günceller; diğer ürünleri değiştirmez.</small></p>\n<div class="catalog-workspace')}{(' has-selection' if selected else '')}">\n{('' if selected else editor)}\n<div class="catalog-results">{catalog_grid}</div>\n{(editor if selected else '')}{i18n.detail('</div></article>\n<details class="optional-panel"><summary>Excel / CSV ürün aktarımı</summary><p><small>Şablonu kullanın. Mevcut SKU üzerine yazılmaz. Bir satır hatalıysa tüm işlem iptal edilir. Maksimum 5000 ürün / 5 MB. Excel\'de SKU ve barkod sütunlarını metin olarak koruyun.</small></p><p><a href="/samples/products-demo.csv">Örnek CSV indir</a> · <a href="/samples/products-demo.xlsx">Örnek Excel indir</a></p>\n<form method="post" action="/import" enctype="multipart/form-data"><input type="hidden" name="csrf" value="')}{e(token)}{i18n.detail('"><label>Ürün dosyası (.csv veya .xlsx)<input type="file" name="file" accept=".csv,.xlsx" required></label><button>Ürünleri içe aktar (yalnız yeni SKU)</button></form>\n<small>CSV ek paket gerektirmez. XLSX için README\'de belirtilen openpyxl ve defusedxml kurulumu gerekir.</small></details>\n<details class="optional-panel"><summary>Kanal bazlı fiyat ve katkı tahmini</summary><p><small>Tüm tutarlar ürün başına ve ürünün kendi para biriminde girilir. Komisyon tutarını ve diğer giderleri kendiniz girin. Aynı SKU + kanal kaydı yeniden kaydedilirse güncellenir. İadeler, vergi ve sabit giderler otomatik hesaplanmaz; bu bir muhasebe kârı veya hakediş raporu değildir. Farklı para birimleri dönüştürülmez.</small></p>\n')}{(form('offer', token, offer_fields, i18n.detail('Kanal kaydını kaydet')) if products else i18n.detail('<p>Önce ürün ekleyin.</p>'))}\n{table(['SKU', i18n.detail('Kanal'), i18n.detail('Kanal kodu'), i18n.detail('Fiyat'), i18n.detail('İndirim'), i18n.detail('Komisyon'), i18n.detail('Kargo'), i18n.detail('Diğer'), i18n.detail('Katkı tahmini')], offer_rows)}{i18n.detail('\n<small>Katkı = satış fiyatı − satıcı indirimi − komisyon − kargo − diğer gider − ürün maliyeti.</small></details>\n')}"""
    parts["simulation"]=ui.heading(i18n.detail('Siparişler'),i18n.detail('Test siparişlerini oluştur, incele ve iptal et.'))+simulator_panel(path,token,channels,run_id)
    parts["finance"]=ui.heading(i18n.detail('Finans'),i18n.detail('Satışları, kesintileri ve ödemeleri karşılaştır.'))+finance_panel(path,token,finance_dataset)
    parts["automation"]=ui.heading(i18n.detail('Stok & fiyat'),i18n.detail('Plan oluştur, güvenlik kontrollerini incele ve testte uygula'))+automation_panel(path,token,auto_run)
    connections=core.read_channel_connections(path)
    conn_rows=[]
    assistant_opts=[]
    for c in channels:
        spec=marketplace.channel_spec(c["name"])
        selected_method=connections.get(c["id"],{}).get("method",spec.default_method)
        if not spec.supports(selected_method):
            selected_method=spec.default_method
        status_info=spec.connection_status(selected_method)
        method_opts="".join(
            f'<option value="{e(m)}"{" selected" if m==selected_method else ""}>{e(i18n.detail(marketplace.METHOD_LABELS[m]))}</option>'
            for m in spec.supported_methods
        )
        method_form=form(
            "channel_connection",
            token,
            f'<input type="hidden" name="channel_id" value="{c["id"]}"><label>{e(i18n.detail("Bağlantı yöntemi"))}<select name="method" required>{method_opts}</select></label>',
            i18n.detail("Yöntemi kaydet"),
        )
        panel_link=(
            f'<a class="btn secondary small" href="/panel_redirect?channel_id={c["id"]}" target="_blank" rel="noopener noreferrer">{e(i18n.detail("Resmî panel"))} ↗</a>'
            if spec.official_panel_url
            else e(i18n.detail("Doğrulanmış panel adresi yok"))
        )
        status_cell=f'<span class="badge warn">{e(i18n.detail(status_info["badge"]))}</span><br><small>{e(i18n.detail(status_info["detail"]))}</small>'
        conn_rows.append([e(c["name"]),method_form,status_cell,panel_link])
        if spec.supports("browser_assistant"):
            assistant_opts.append(f'<option value="{c["id"]}">{e(c["name"])}</option>')
    assistant_form=form(
        "assistant_synthetic",
        token,
        f'<label>{e(i18n.detail("Kanal"))}<select name="channel_id" required>{"".join(assistant_opts)}</select></label>',
        i18n.detail("Sentetik test sayfasında doğrula"),
    )
    parts["adapters"]=ui.heading(i18n.detail('Satış kanalları'),i18n.detail('Yeni satış kanalı ekle ve entegrasyon durumlarını incele'))+f"""{i18n.detail('\n<article id="channels"><h2>Satış kanalları</h2><div class="channels">')}{channel_badges}{i18n.detail('</div><p><small>Yeni kanal eklemek mümkündür; eklenen kanal yalnızca manuel kayıttır, API bağlantısı oluşturmaz.</small></p>\n')}{form('channel', token, field(i18n.detail('Kanal adı'), 'name'), i18n.detail('Kanal ekle'))}{i18n.detail('</article>\n<article id="adapters"><h2>Pazaryeri API adaptörleri</h2>\n<p>Altı kanalın çevrimdışı örnekleri tek komutla kontrol edilir. Trendyol, Hepsiburada, Amazon ve Çiçeksepeti okuma adaptörleri canlı doğrulanmadı. Pazarama ve GetirÇarşı yalnızca yerel dosya köprüsüdür; resmî API sözleşmesi bekleniyor. Hepsiburada canlı ilan stoku ve fiyatı kapsam dışıdır. Amazon kimlik doğrulaması ve Çiçeksepeti sipariş sorgusu POST kullanır; mağaza değişikliği yapan uçlar yoktur. Panel API isteği göndermez.</p>\n')}{table([i18n.detail('Kanal'), i18n.detail('API durumu')], [[e(c['name']), e(i18n.detail(marketplace.adapter_status(c['name'])))] for c in channels])}{i18n.detail('\n<p>Tüm kanalları bir defada dene: <code>python3 test_all.py</code>. Sadece örnek kontrolleri: <code>python3 -m marketplace check-all</code>. Ortam seçimi ve kullanım için README\'ye bakın. Toplu API okuması terminalden açık izinle ayrı kopyaya kaydedilebilir. API sonuçları kataloğa, finansa veya otomasyona otomatik aktarılmaz. <a href="/reads">Kanal veri merkezi</a> örnekleri ve yerel normalleştirilmiş dosyaları ayrı görünümde gösterir.</p></article>\n')}{i18n.detail('<article id="connections"><h2>Bağlantı yöntemleri ve resmî panel yönlendirmesi</h2>\n<p><small>Dört bağlantı yöntemi desteklenir: API kimlik bilgileri, resmî OAuth yetkilendirmesi, kullanıcı kontrollü tarayıcı asistanı ve dosya aktarımı. Hesap şifresi, oturum çerezi veya MFA kodu toplanmaz ve saklanmaz. Doğrulanmamış bağlantılar çalışıyor olarak gösterilmez.</small></p>\n')}{table([i18n.detail('Kanal'), i18n.detail('Bağlantı yöntemi'), i18n.detail('Doğrulama durumu'), i18n.detail('Resmî satıcı paneli')], conn_rows)}{i18n.detail('</article>\n<article id="browser-assistant"><h2>Kullanıcı kontrollü tarayıcı asistanı (sentetik doğrulama)</h2>\n<p><small>Gerçek pazaryeri otomasyonu ilgili platform izinleri ve gerçek test erişimi doğrulanmadan etkinleştirilmez. Mevcut tarayıcı eklentisi varsayılan düşük izin profilini korur.</small></p>\n<p><a class="btn secondary small" href="/assistant/synthetic" target="_blank" rel="noopener noreferrer">Sentetik satıcı paneli sayfasını aç</a></p>\n')}{assistant_form}</article>"""
    # Existing HTML and form contracts remain available; selected screen has priority.
    # The CSS :target fallback honors historical fragment links.
    sections="".join(f'<section class="view" id="{key}-view"{" hidden" if key!=view else ""}>{html}</section>' for key,html in parts.items())
    return ui.shell(next(title for key,title,_,_,_ in ui.NAV if key==view),view,message+sections,demo,theme=theme,token=token,return_to=return_to,protected=protected,menu_layout=menu_layout,density=density)


# Only non-functional campaign tags on read-only UI navigation are discarded.
# Real route arguments and duplicate fields retain their existing validation.
NAVIGATION_PAGES={"/","/reads","/publishing","/help","/studio","/channels","/wizard","/export"}
NAVIGATION_TRACKING={"utm_source","utm_medium","utm_campaign","utm_term","utm_content","utm_id"}
APPEARANCE_COOKIES={
    "commerce_hub_theme":(("light","dark"),"light"),
    "commerce_hub_layout":(("side","center","top"),"side"),
    "commerce_hub_density":(("comfortable","compact"),"comfortable"),
    "commerce_hub_language":(tuple(i18n.LOCALES),"tr"),
}

def clean_navigation_tracking(target):
    if len(target)>4096:return target
    parsed=urlsplit(target)
    if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path not in NAVIGATION_PAGES:return target
    try:pairs=parse_qsl(parsed.query,keep_blank_values=True,max_num_fields=12)
    except ValueError:return target
    cleaned=[(k,v) for k,v in pairs if k not in NAVIGATION_TRACKING]
    if len(cleaned)==len(pairs):return target
    return parsed.path+("?" + urlencode(cleaned) if cleaned else "")

def appearance_cookie(name,value):
    if name not in APPEARANCE_COOKIES or value not in APPEARANCE_COOKIES[name][0]:
        raise ValueError("Geçersiz görünüm tercihi.")
    # These cookies affect presentation only. Lax permits top-level GET navigation
    # from e.g. ChatGPT. The authentication cookie is deliberately still Strict.
    return f"{name}={value}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"

def theme_target(target):
    from urllib.parse import urlencode
    if len(target)>4096 or any(ord(c)<32 or ord(c)==127 for c in target) or "\\" in target:
        raise ValueError("Geçersiz dönüş adresi.")
    parsed=urlsplit(target)
    allowed={
        "/":{"view","q","edit","run","finance","auto","saved","note","sort","cat_page"},
        "/reads":{"dataset","channel","p","o","note"},
        "/publishing":{"run","plan","page","stock_page","note"},
        "/help":set(),
        "/studio":{"sku","tab","plan","note"},
        "/channels":{"channel_id","note"},
        "/wizard":{"session_id","channel_id","target_kind","note"},
        "/export":{"channel_id","template_id","note"},
    }
    if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path not in allowed or not target.startswith("/") or target.startswith("//"):
        raise ValueError("Geçersiz dönüş adresi.")
    qs=parse_qs(parsed.query,keep_blank_values=True,max_num_fields=5)
    if not set(qs)<=allowed[parsed.path] or any(len(values)!=1 for values in qs.values()):
        raise ValueError("Geçersiz dönüş adresi.")
    return parsed.path+("?" + urlencode({k:v[0] for k,v in qs.items()}) if qs else "")

class HTTPServer(_HTTPServer):
    """Keep a second Windows process from sharing the same loopback listener."""
    def server_bind(self):
        if sys.platform == "win32":
            # Windows SO_REUSEADDR can admit an overlapping listener; reject
            # duplicates explicitly. Never relax the loopback-only binding.
            self.allow_reuse_address = False
            self.allow_reuse_port = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

def handler_for(path, token, port, demo=False, access=None):
    simulation.init(path)
    finance.init(path)
    automation.init(path)
    read_workspace.init(path)
    publishing.init(path)
    product_studio.init(path)
    channel_profiles.init(path)
    file_wizard.init(path)
    template_export.init(path)
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(15)
        def log_message(self, format, *args):
            # Never emit raw HTTP paths, queries, headers or form data.
            pass
        def session_token(self):
            try:
                cookies=SimpleCookie()
                cookies.load(self.headers.get("Cookie",""))
                return cookies[local_access.COOKIE].value if local_access.COOKIE in cookies else ""
            except CookieError:
                return ""
        def login_page(self, status=401, error=""):
            return self.reply(status,ui.login_page(token,self.current_theme(),error))
        def session_redirect(self, value, target):
            self.send_response(303)
            self.send_header("Location",target)
            self.send_header("Cache-Control","no-store")
            self.send_header("Referrer-Policy","same-origin")
            self.send_header("Set-Cookie",f'{local_access.COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict'+("" if value else "; Max-Age=0"))
            self.end_headers()
        def host_ok(self):
            return len(self.headers.get_all("Host",[]))==1 and self.headers.get("Host","") in (f"127.0.0.1:{port}",f"localhost:{port}")
        def supplied_appearance(self):
            try:
                cookies=SimpleCookie();cookies.load(self.headers.get("Cookie",""))
            except CookieError:return {}
            return {name:cookies[name].value for name,(values,_) in APPEARANCE_COOKIES.items() if name in cookies and cookies[name].value in values}
        def current_theme(self):
            return self.supplied_appearance().get("commerce_hub_theme","light")
        def current_layout(self):
            return self.supplied_appearance().get("commerce_hub_layout","side")
        def current_density(self):
            return self.supplied_appearance().get("commerce_hub_density","comfortable")
        def current_language(self):
            return self.supplied_appearance().get("commerce_hub_language",i18n.preferred(self.headers.get("Accept-Language","")))
        def ui_params(self):
            try:
                target=theme_target(self.path)
            except ValueError:
                from urllib.parse import urlencode
                parsed=urlsplit(self.path)
                target=parsed.path if parsed.path in ("/","/reads","/publishing","/help","/studio") else "/"
                try:
                    qs=parse_qs(parsed.query,keep_blank_values=True,max_num_fields=12)
                    tracked={k:v[0] for k,v in qs.items() if len(v)==1 and k in {"view","q","edit","run","finance","auto","saved","note","dataset","channel","p","o","plan","page","stock_page","sku","tab","sort","cat_page"}}
                    target=theme_target(target+("?" + urlencode(tracked) if tracked else ""))
                except ValueError:
                    pass
            return dict(theme=self.current_theme(),return_to=target,protected=access is not None,menu_layout=self.current_layout(),density=self.current_density())
        def reply(self, status, markup):
            data=markup.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            # no-referrer can turn a normal navigation POST Origin into null.
            # same-origin preserves the local Origin and suppresses external referrers.
            self.send_header("Referrer-Policy","same-origin")
            if self.command=="GET" and status==200:
                for name,value in self.supplied_appearance().items():
                    self.send_header("Set-Cookie",appearance_cookie(name,value))
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; connect-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)
        def binary(self,data,mime,name=None):
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cross-Origin-Resource-Policy","same-origin")
            if name:self.send_header("Content-Disposition",f'attachment; filename="{name}"')
            self.end_headers();self.wfile.write(data)
        def studio_redirect(self,**qs):
            from urllib.parse import urlencode
            self.send_response(303);self.send_header("Location","/studio?"+urlencode(qs))
            self.send_header("Cache-Control","no-store");self.end_headers()
        def do_GET(self):
            i18n.set_language(self.current_language())
            if not self.host_ok():
                return self.reply(403,e(i18n.feedback("Geçersiz host.")))
            self.path=clean_navigation_tracking(self.path)
            parsed=urlsplit(self.path)
            # Only the fixed, trusted product mark is public before local login.
            if parsed.path=="/assets/esnafci.svg" and not parsed.query:
                return self.binary((Path(__file__).resolve().parent/"assets"/"esnafci.svg").read_bytes(),"image/svg+xml")
            if access is not None and not access.valid(self.session_token()):
                return self.login_page()
            if parsed.path=="/assets/workspace.js" and not parsed.query:
                return self.binary((Path(__file__).resolve().parent/"assets"/"workspace.js").read_bytes(),"text/javascript; charset=utf-8")
            if access is not None and parsed.path=="/login":
                return self.redirect("/")
            if parsed.path in ("/studio","/studio/image","/studio/export"):
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5,keep_blank_values=True)
                    if any(len(v)!=1 for v in qs.values()):raise ValueError("Tekrarlı alan.")
                    args={k:v[0] for k,v in qs.items()}
                    if parsed.path=="/studio":
                        if not set(args)<={"sku","tab","plan","note"}:raise ValueError("Geçersiz alan.")
                        return self.reply(200,studio_ui.render(path,token,demo=demo,**args,**self.ui_params()))
                    if parsed.path=="/studio/image":
                        if not {"id","kind"}<=set(args) or not set(args)<={"id","kind","download"}:raise ValueError("Geçersiz görsel isteği.")
                        blob,mime=product_studio.image_data(path,args["id"],args["kind"])
                        name="product."+("png" if mime=="image/png" else "jpg")
                        return self.binary(blob,mime,name if args.get("download")=="1" else None)
                    if not set(args)<={"sku"}:raise ValueError("Geçersiz paket isteği.")
                    blob=product_studio.export_package(path,**args)
                    return self.binary(blob,"application/zip","esnafci-product-draft.zip")
                except (ValueError,TypeError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/studio">Ürün hazırlamaya dön</a>'))
            if parsed.path in SAMPLES and not parsed.query:
                filename,mime=SAMPLES[parsed.path]
                data=(Path(__file__).resolve().parent/"samples"/filename).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type",mime)
                self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
                self.send_header("Content-Length",str(len(data)))
                self.send_header("X-Content-Type-Options","nosniff")
                self.end_headers()
                self.wfile.write(data)
                return
            if parsed.path=="/help":
                return self.reply(200,help_ui.render(token,demo=demo,**self.ui_params()))
            if parsed.path=="/publishing/config":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=1)
                    rid=core.count(qs.get("run",[""])[0])
                    data=json.dumps(publishing.config_template(path,rid),ensure_ascii=False,indent=2).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type","application/json; charset=utf-8")
                    self.send_header("Content-Disposition",f'attachment; filename="listing-config-{rid}.json"')
                    self.send_header("Content-Length",str(len(data)))
                    self.send_header("Cache-Control","no-store")
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.end_headers()
                    self.wfile.write(data)
                except ValueError as ex:
                    self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/publishing">Listelemeye dön</a>'))
                return
            if parsed.path=="/publishing":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5)
                    self.reply(200,publish_ui.render(path,token,run_id=qs.get("run",[None])[0],
                        plan_id=qs.get("plan",[None])[0],page=qs.get("page",["0"])[0],
                        stock_page=qs.get("stock_page",["0"])[0],demo=demo,**self.ui_params(),note=core.clean(qs.get("note",[""])[0],"Bildirim",required=False,limit=200)))
                except ValueError as ex:
                    self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/publishing">Listelemeye dön</a>'))
                return
            if parsed.path=="/panel_redirect":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=1)
                    cid=core.count(qs.get("channel_id",[""])[0])
                    _,channels,_=core.read_all(path)
                    ch=next((c for c in channels if c["id"]==cid),None)
                    if not ch: raise ValueError("Kanal bulunamadı.")
                    panel_url=marketplace.DEFAULT_REGISTRY.safe_panel_url(ch["name"])
                    body=(
                        ui.heading(i18n.detail("Resmî satıcı paneli yönlendirmesi"),e(ch["name"]))
                        + f'<article><div class="notice">{e(i18n.detail("Yalnız kullanıcı kontrollü resmî satıcı paneline güvenli yönlendirme. Hesap şifresi, oturum çerezi veya MFA kodu toplanmaz ve saklanmaz."))}</div>'
                        + f'<p><code>{e(panel_url)}</code></p>'
                        + f'<div class="actions"><a class="btn" href="{e(panel_url)}" target="_blank" rel="noopener noreferrer">{e(i18n.detail("Resmî satıcı panelini aç"))} ↗</a>'
                        + f'<a class="btn secondary" href="/?view=adapters#connections">{e(i18n.detail("Satış kanallarına dön"))}</a></div></article>'
                    )
                    return self.reply(200,ui.shell(i18n.detail("Satış kanalları"),"adapters",body,demo=demo,**self.ui_params()))
                except (ValueError,marketplace.base.AdapterError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/?view=adapters">Satış kanallarına dön</a>'))
            if parsed.path=="/assistant/synthetic" and not parsed.query:
                synth_html=(Path(__file__).resolve().parent/"tests"/"fixtures"/"synthetic-seller-panel.html").read_text(encoding="utf-8")
                return self.reply(200,synth_html)
            if parsed.path=="/reads":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5)
                    self.reply(200,read_ui.render(path,token,dataset=qs.get("dataset",["demo"])[0],
                        channel_id=qs.get("channel",[None])[0],p=qs.get("p",["0"])[0],
                        o=qs.get("o",["0"])[0],demo=demo,**self.ui_params(),note=core.clean(qs.get("note",[""])[0],"Bildirim",required=False,limit=200)))
                except ValueError as ex:
                    self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/reads">Kanal veri merkezine dön</a>'))
                return
            if parsed.path=="/channels":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5,keep_blank_values=True)
                    if any(len(v)!=1 for v in qs.values()):raise ValueError("Tekrarlı alan.")
                    args={k:v[0] for k,v in qs.items()}
                    if not set(args)<={"channel_id","note"}:raise ValueError("Geçersiz alan.")
                    return self.reply(200,channels_ui.render_channels(path,token,channel_id=args.get("channel_id"),note=core.clean(args.get("note",""),"Bildirim",required=False,limit=200),demo=demo,**self.ui_params()))
                except (ValueError,marketplace.base.AdapterError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/channels">Kanallara dön</a>'))
            if parsed.path=="/channels/profile_export":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=2)
                    cid=core.count(qs.get("channel_id",[""])[0])
                    payload=channel_profiles.export_profile_json(path,cid).encode("utf-8")
                    slug=channel_profiles.get_profile(path,cid)["profile"]["channel_slug"]
                    return self.binary(payload,"application/json; charset=utf-8",f"{slug}-profile.json")
                except (ValueError,marketplace.base.AdapterError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/channels">Kanallara dön</a>'))
            if parsed.path=="/wizard":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5,keep_blank_values=True)
                    if any(len(v)!=1 for v in qs.values()):raise ValueError("Tekrarlı alan.")
                    args={k:v[0] for k,v in qs.items()}
                    if not set(args)<={"session_id","channel_id","target_kind","note"}:raise ValueError("Geçersiz alan.")
                    return self.reply(200,channels_ui.render_wizard(path,token,session_id=args.get("session_id"),channel_id=args.get("channel_id"),target_kind=args.get("target_kind"),note=core.clean(args.get("note",""),"Bildirim",required=False,limit=200),demo=demo,**self.ui_params()))
                except (ValueError,marketplace.base.AdapterError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/wizard">Sihirbaza dön</a>'))
            if parsed.path=="/export":
                try:
                    qs=parse_qs(parsed.query,max_num_fields=5,keep_blank_values=True)
                    if any(len(v)!=1 for v in qs.values()):raise ValueError("Tekrarlı alan.")
                    args={k:v[0] for k,v in qs.items()}
                    if not set(args)<={"channel_id","template_id","note"}:raise ValueError("Geçersiz alan.")
                    return self.reply(200,channels_ui.render_export(path,token,channel_id=args.get("channel_id"),template_id=args.get("template_id"),note=core.clean(args.get("note",""),"Bildirim",required=False,limit=200),demo=demo,**self.ui_params()))
                except (ValueError,marketplace.base.AdapterError) as ex:
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/export">Dışa aktarıma dön</a>'))
            if parsed.path!="/":
                return self.reply(404,e(i18n.feedback("Bulunamadı.")))
            try:
                qs=parse_qs(parsed.query,max_num_fields=5)
                note="Kayıt tamamlandı." if qs.get("saved")==["1"] else ""
                if "note" in qs:
                    note=core.clean(qs["note"][0],"Bildirim",limit=200)
                selected=qs.get("view",["automation" if "auto" in qs else "simulation" if "run" in qs else "finance" if "finance" in qs else "overview"])[0]
                self.reply(200,page(path,token,note,run_id=qs.get("run",[None])[0],finance_dataset=qs.get("finance",["demo"])[0],auto_run=qs.get("auto",[None])[0],view=selected,query=qs.get("q",[""])[0],edit=qs.get("edit",[""])[0],sort=qs.get("sort",["name"])[0],cat_page=qs.get("cat_page",["1"])[0],demo=demo,**self.ui_params()))
            except ValueError as ex:
                self.reply(400,page(path,token,str(ex),True,demo=demo,theme=self.current_theme(),return_to="/",protected=access is not None,menu_layout=self.current_layout(),density=self.current_density()))
        def do_POST(self):
            i18n.set_language(self.current_language())
            if not self.host_ok():
                return self.reply(403,e(i18n.feedback("Geçersiz host.")))
            if len(self.headers.get_all("Origin",[]))>1 or self.headers.get("Origin") not in (None,"http://"+self.headers["Host"]):
                return self.reply(403,e(i18n.feedback("Geçersiz kaynak.")))
            if access is not None and self.path not in ("/login","/language") and not access.valid(self.session_token()):
                return self.reply(403,e(i18n.feedback("Yerel oturum kilitli.")))
            try:
                length=int(self.headers.get("Content-Length","0"))
                if self.path=="/studio/upload":
                    if self.headers.get_content_type()!="multipart/form-data" or not 0<length<=product_studio.MAX_UPLOAD_BYTES+65536:
                        return self.reply(400,e(i18n.feedback("Görsel yüklemesi geçersiz veya toplam 40 MB sınırını aşıyor.")))
                    supplied,sku,files=media_multipart(self.headers.get("Content-Type",""),self.rfile.read(length))
                    if not secrets.compare_digest(supplied.encode("utf-8"),token.encode("utf-8")):
                        return self.reply(403,e(i18n.feedback("Geçersiz işlem anahtarı.")))
                    n=product_studio.upload_images(path,sku,files)
                    return self.studio_redirect(sku=sku,tab="images",note=f"{n} görsel eklendi. Büyük kaynaklar gerekirse oranı korunarak düzenleme boyutuna küçültüldü.")
                if self.path in ("/import","/read_import") or self.path.startswith(("/finance_import/","/pub_config/")):
                    if self.headers.get_content_type()!="multipart/form-data":
                        return self.reply(415,e(i18n.feedback("Geçersiz içerik türü.")))
                    if not 0<length<=imports.MAX_BYTES+65536:
                        return self.reply(400,e(i18n.feedback("Dosya yükleme boyutu sınırı aşıldı.")))
                    supplied,filename,payload=multipart(self.headers.get("Content-Type",""),self.rfile.read(length))
                    if not secrets.compare_digest(supplied.encode("utf-8"),token.encode("utf-8")):
                        return self.reply(403,e(i18n.feedback("Geçersiz işlem anahtarı.")))
                    if self.path=="/import":
                        count=imports.import_products(path,filename,payload)
                        return self.redirect(f"/?view=catalog&note={count} yeni ürün aktarıldı.")
                    if self.path=="/read_import":
                        cid,added,repeat=read_workspace.import_file(path,filename,payload)
                        return self.redirect(f"/reads?dataset=local&channel={cid}&note={added} görünüm, {repeat} tekrar")
                    if self.path.startswith("/pub_config/"):
                        rid,changed=publishing.import_config(path,self.path.rsplit("/",1)[-1],filename,payload)
                        return self.pub_redirect(rid,"Kural değiştirildi." if changed else "Aynı kural; revizyon değişmedi.")
                    kind=self.path.rsplit("/",1)[-1]
                    added,repeat=finance.import_file(path,kind,filename,payload)
                    return self.redirect(f"/?finance=local&note={added} yeni kayıt, {repeat} tekrar.#finance")
                if self.path in ("/channels/profile_preview","/wizard/upload","/export/template_upload"):
                    if self.headers.get_content_type()!="multipart/form-data":
                        return self.reply(415,e(i18n.feedback("Geçersiz içerik türü.")))
                    if not 0<length<=imports.MAX_BYTES+65536:
                        return self.reply(400,e(i18n.feedback("Dosya yükleme boyutu sınırı aşıldı.")))
                    allowed_multi={
                        "/channels/profile_preview":("channel_id",),
                        "/wizard/upload":("target_kind","channel_id","encoding","delimiter","decimal_separator","thousands_separator","date_format","sheet_name","header_row","data_start_row"),
                        "/export/template_upload":("channel_id",),
                    }[self.path]
                    supplied,filename,payload,mfields=wizard_multipart(self.headers.get("Content-Type",""),self.rfile.read(length),allowed_multi)
                    if not secrets.compare_digest(supplied.encode("utf-8"),token.encode("utf-8")):
                        return self.reply(403,e(i18n.feedback("Geçersiz işlem anahtarı.")))
                    if self.path=="/channels/profile_preview":
                        prev=channel_profiles.preview_import_profile(path,payload,target_channel_id=mfields.get("channel_id") or None)
                        cid_arg=prev["existing_channel"]["id"] if prev["existing_channel"] else mfields.get("channel_id")
                        return self.reply(200,channels_ui.render_channels(path,token,channel_id=cid_arg,import_preview=prev,import_raw=payload.decode("utf-8"),demo=demo,**self.ui_params()))
                    if self.path=="/wizard/upload":
                        opts={k:mfields[k] for k in ("encoding","delimiter","decimal_separator","thousands_separator","date_format","sheet_name","header_row","data_start_row") if k in mfields}
                        sid,_=file_wizard.create_session(path,filename,payload,target_kind=mfields.get("target_kind","products"),channel_id=mfields.get("channel_id") or None,options=opts)
                        return self.redirect(f"/wizard?session_id={sid}&note=Dosya yüklendi; alanları eşleştirin.")
                    cid=core.count(mfields.get("channel_id",""))
                    tid,_=template_export.save_template(path,cid,filename,payload)
                    return self.redirect(f"/export?channel_id={cid}&template_id={tid}&note=Güvenli XLSX şablonu yüklendi.")
                if self.headers.get_content_type()!="application/x-www-form-urlencoded":
                    return self.reply(415,e(i18n.feedback("Geçersiz içerik türü.")))
                large_form=self.path.startswith(("/wizard/","/export/","/channels/profile_"))
                max_len=524288 if large_form else 65536
                max_fields=150 if large_form else 30
                if not 0<length<=max_len:
                    return self.reply(400,e(i18n.feedback("Geçersiz istek boyutu.")))
                raw=parse_qs(self.rfile.read(length).decode("utf-8"),keep_blank_values=True,max_num_fields=max_fields)
                if any(len(v)!=1 for v in raw.values()):
                    return self.reply(400,e(i18n.feedback("Tekrarlı alan.")))
                data={k:v[0] for k,v in raw.items()}
                if not secrets.compare_digest(data.pop("csrf","").encode("utf-8"),token.encode("utf-8")):
                    # A tab from an earlier run has an expired form token. Reject
                    # the submitted action, but return a fresh login form so the
                    # user can enter the current code without a dead-end page.
                    if access is not None and self.path=="/login":
                        return self.login_page(403,i18n.t("loginInvalid"))
                    return self.reply(403,e(i18n.feedback("Geçersiz işlem anahtarı.")))
                if self.path=="/language":
                    if set(data)!={"mode","return_to"} or data["mode"] not in i18n.LOCALES:
                        return self.reply(400,"Geçersiz dil / Invalid language.")
                    target=theme_target(data["return_to"])
                    if access is not None and not access.valid(self.session_token()):
                        target="/"
                    self.send_response(303);self.send_header("Location",target)
                    self.send_header("Set-Cookie",appearance_cookie("commerce_hub_language",data["mode"]))
                    self.send_header("Cache-Control","no-store");self.end_headers();return
                if access is not None and self.path=="/login":
                    if set(data)!={"code"}:
                        return self.login_page(400,i18n.t("loginInvalid"))
                    session,status=access.login(data["code"])
                    if session is None:
                        return self.login_page(status,i18n.t("loginRate" if status==429 else "loginWrong"))
                    access.revoke(self.session_token())
                    return self.session_redirect(session,"/")
                if access is not None and self.path=="/logout":
                    if data:
                        return self.reply(400,e(i18n.feedback("Geçersiz alan.")))
                    access.revoke(self.session_token())
                    return self.session_redirect("","/login")
                if self.path=="/shutdown":
                    if data or self.headers.get("Origin") != "http://"+self.headers["Host"]:
                        return self.reply(403,"Invalid exit request.")
                    if access is not None:
                        access.revoke(self.session_token())
                    try:
                        self.reply(200, '<!doctype html><html><head><meta charset="utf-8"><title>Esnafci</title></head><body><h1>Esnafci</h1><p>Uygulama kapatıldı. / Application closed.</p><p>Bu sekmeyi kapatabilirsiniz. / You may close this tab.</p></body></html>')
                    finally:
                        import threading
                        # HTTPServer.shutdown must run outside the request-serving thread.
                        threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                if self.path=="/density":
                    if set(data)!={"mode","return_to"} or data["mode"] not in ("comfortable","compact"):
                        return self.reply(400,e(i18n.feedback("Geçersiz tablo yoğunluğu.")))
                    target=theme_target(data["return_to"])
                    self.send_response(303);self.send_header("Location",target)
                    self.send_header("Set-Cookie",appearance_cookie("commerce_hub_density",data["mode"]))
                    self.send_header("Cache-Control","no-store");self.end_headers();return
                if self.path=="/catalog/apply":
                    if set(data)!={"changes","return_to"}:raise ValueError("Geçersiz tablo alanı.")
                    target=theme_target(data["return_to"])
                    t=urlsplit(target);params=parse_qs(t.query,keep_blank_values=True)
                    if t.path!="/" or params.get("view")!=["catalog"] or not set(params)<={"view","q","sort","cat_page"}:
                        raise ValueError("Geçersiz katalog dönüşü.")
                    if params.get("sort",["name"])[0] not in catalog_workspace.SORTS or core.count(params.get("cat_page",["1"])[0])<1:
                        raise ValueError("Geçersiz katalog dönüşü.")
                    core.clean(params.get("q",[""])[0],"Arama",False,200)
                    n=catalog_workspace.apply_edits(path,data["changes"])
                    # Sorting changes may move edited rows; keep valid current page.
                    from urllib.parse import urlencode
                    params={k:v[0] for k,v in params.items()}
                    params["note"]=f"{n} ürünün yerel maliyet/stok bilgisi güncellendi."
                    self.send_response(303);self.send_header("Location","/?"+urlencode(params));self.end_headers();return
                if self.path=="/catalog/prices":
                    if set(data)!={"selection"}:raise ValueError("Geçersiz seçili ürün alanı.")
                    selected=catalog_workspace.selected_skus(path,data["selection"])
                    prefs=self.ui_params();prefs["return_to"]="/studio?tab=prices"
                    return self.reply(200,studio_ui.render(path,token,tab="prices",selected_skus=selected,demo=demo,**prefs))
                if self.path=="/layout":
                    if set(data)!={"mode","return_to"} or data["mode"] not in ("side","center","top"):
                        return self.reply(400,e(i18n.feedback("Geçersiz menü yerleşimi.")))
                    target=theme_target(data["return_to"])
                    self.send_response(303);self.send_header("Location",target)
                    self.send_header("Set-Cookie",appearance_cookie("commerce_hub_layout",data["mode"]))
                    self.send_header("Cache-Control","no-store");self.end_headers();return
                if self.path.startswith("/studio/"):
                    action=self.path.rsplit("/",1)[-1]
                    if action=="product":
                        sku=product_studio.save_product(path,**data)
                        return self.studio_redirect(sku=sku,tab="images",note="Ürün kaydedildi.")
                    if action=="prepare":
                        n=product_studio.prepare_images(path,**data)
                        return self.studio_redirect(sku=data["sku"],tab="images",note=f"{n} görsel hazırlandı.")
                    if action=="remove_image":
                        product_studio.remove_image(path,**data)
                        return self.studio_redirect(sku=data["sku"],tab="images",note="Görsel yerel üründen kaldırıldı.")
                    if action=="csv":
                        if set(data)!={"csv_text"}:raise ValueError("Geçersiz alan.")
                        n=product_studio.csv_add(path,data["csv_text"])
                        return self.studio_redirect(tab="bulk",note=f"{n} yeni ürün eklendi.")
                    if action=="preview":
                        pid=product_studio.preview_offers(path,**data)
                        selected=data.get("skus","").strip()
                        return self.studio_redirect(tab="prices",plan=pid,**({"sku":selected} if data.get("scope")=="selected" and "\n" not in selected and "\r" not in selected else {}))
                    if action=="finish":
                        status=product_studio.finish_plan(path,**data)
                        return self.studio_redirect(tab="prices",plan=data["plan_id"])
                    return self.reply(404,e(i18n.feedback("Bulunamadı.")))
                if self.path=="/theme":
                    if set(data)!={"mode","return_to"} or data["mode"] not in ("light","dark"):
                        return self.reply(400,e(i18n.feedback("Geçersiz tema seçimi.")))
                    try:
                        target=theme_target(data["return_to"])
                    except ValueError:
                        return self.reply(400,e(i18n.feedback("Geçersiz dönüş adresi.")))
                    self.send_response(303)
                    self.send_header("Location",target)
                    self.send_header("Set-Cookie",appearance_cookie("commerce_hub_theme",data["mode"]))
                    self.send_header("Cache-Control","no-store")
                    self.end_headers()
                    return
                if self.path in ("/pub_demo","/pub_demo_workflow","/pub_catalog"):
                    if data: raise ValueError("Geçersiz alan.")
                    action={"/pub_demo":publishing.create_demo,"/pub_demo_workflow":publishing.demo_workflow,"/pub_catalog":publishing.create_catalog}[self.path]
                    rid=action(path)
                    return self.pub_redirect(rid,"Örnek iş akışı tamamlandı." if self.path=="/pub_demo_workflow" else "Test oturumu oluşturuldu.")
                if self.path=="/pub_stock":
                    rid=publishing.set_stock(path,**data)
                    return self.pub_redirect(rid,"Yalnız test stoku değişti.")
                if self.path=="/pub_preview":
                    rid,pid,status=publishing.preview(path,**data)
                    return self.pub_redirect(rid,publish_ui.LABELS[status],pid)
                if self.path=="/pub_drain":
                    rid,results=publishing.drain(path,**data)
                    return self.pub_redirect(rid,"Kuyruk: "+(", ".join(f"{publish_ui.LABELS[k]} {v}" for k,v in sorted(results.items())) or "İşlem yok."))
                pub_actions={"/pub_approve":publishing.approve,"/pub_process":publishing.process,
                             "/pub_retry":publishing.retry,"/pub_cancel":publishing.cancel}
                if self.path in pub_actions:
                    rid,status=pub_actions[self.path](path,**data)
                    return self.pub_redirect(rid,publish_ui.LABELS[status],core.count(data["plan_id"]))
                if self.path=="/read_demo":
                    if data: raise ValueError("Geçersiz alan.")
                    try:
                        added,repeat=read_workspace.load_demo(path)
                    except marketplace.base.AdapterError as ex:
                        raise ValueError(str(ex)) from None
                    return self.redirect(f"/reads?dataset=demo&note={added} örnek görünüm, {repeat} tekrar")
                if self.path=="/read_map":
                    read_workspace.save_link(path,**data)
                    return self.redirect(f"/reads?dataset={data['dataset']}&channel={core.count(data['channel_id'])}&note=Bağlantı kaydedildi.#products")
                if self.path in ("/auto_demo","/auto_catalog"):
                    if data: raise ValueError("Geçersiz alan.")
                    rid=(automation.create_demo if self.path=="/auto_demo" else automation.create_catalog)(path)
                    return self.auto_redirect(rid,"Test oturumu oluşturuldu.")
                if self.path=="/auto_stock":
                    rid=automation.set_stock(path,**data)
                    return self.auto_redirect(rid,"Test stoku değiştirildi.")
                if self.path=="/auto_config":
                    rid=automation.config(path,**data)
                    return self.auto_redirect(rid,"Test kuralı kaydedildi.")
                if self.path=="/auto_preview":
                    rid=core.count(data["run_id"])
                    pid,status=automation.preview(path,**data)
                    return self.auto_redirect(rid,f"Plan #{pid}: "+("önizleme hazır." if status=="READY" else "engellendi."))
                if self.path=="/auto_apply":
                    rid,status=automation.apply(path,**data)
                    notes={"APPLIED":"Yalnız test kayıtlarına uygulandı.","DUPLICATE":"Plan zaten uygulanmış.","BLOCKED":"Plan engelli, işlem yapılmadı.","STALE":"Plan güncel değil, işlem yapılmadı."}
                    return self.auto_redirect(rid,notes[status])
                if self.path=="/finance_demo":
                    if data:
                        raise ValueError("Geçersiz alan.")
                    added,repeat=finance.load_demo(path,Path(__file__).resolve().parent/"samples")
                    return self.redirect(f"/?finance=demo&note={added} örnek finans kaydı, {repeat} tekrar.#finance")
                if self.path=="/sim_start":
                    if data:
                        raise ValueError("Geçersiz alan.")
                    rid=simulation.create_run(path)
                    return self.redirect(f"/?run={rid}&saved=1#simulation")
                if self.path=="/sim_order":
                    rid=data.get("run_id")
                    _,status=simulation.place_manual(path,**data)
                    return self.sim_redirect(rid,status)
                if self.path=="/sim_trendyol":
                    rid=data.pop("run_id")
                    payload=json.loads(data.pop("payload"))
                    if data:
                        raise ValueError("Geçersiz alan.")
                    _,status=simulation.place_trendyol_fixture(path,rid,payload)
                    return self.sim_redirect(rid,status)
                if self.path=="/sim_cancel":
                    status=simulation.cancel(path,**data)
                    with core.connect(path) as db:
                        rid=db.execute("SELECT run_id FROM sim_orders WHERE id=?",(core.count(data["order_id"]),)).fetchone()["run_id"]
                    return self.sim_redirect(rid,status)
                if self.path=="/channel_connection":
                    marketplace.reject_sensitive_fields(data)
                    if set(data)!={"channel_id","method"}:
                        raise ValueError("Geçersiz bağlantı alanı.")
                    cid=core.count(data["channel_id"])
                    _,channels,_=core.read_all(path)
                    ch=next((c for c in channels if c["id"]==cid),None)
                    if not ch:
                        raise ValueError("Kanal bulunamadı.")
                    method=marketplace.validate_method(data["method"])
                    spec=marketplace.channel_spec(ch["name"])
                    if not spec.supports(method):
                        raise ValueError("Bu kanal seçilen bağlantı yöntemini desteklemiyor.")
                    core.set_channel_connection(path,cid,method)
                    return self.redirect("/?view=adapters&note=Bağlantı yöntemi kaydedildi (canlı doğrulanmadı).#connections")
                if self.path=="/assistant_synthetic":
                    marketplace.reject_sensitive_fields(data)
                    if set(data)!={"channel_id"}:
                        raise ValueError("Geçersiz asistan alanı.")
                    cid=core.count(data["channel_id"])
                    _,channels,_=core.read_all(path)
                    ch=next((c for c in channels if c["id"]==cid),None)
                    if not ch:
                        raise ValueError("Kanal bulunamadı.")
                    synth_path=Path(__file__).resolve().parent/"tests"/"fixtures"/"synthetic-seller-panel.html"
                    res=browser_assistant.preview_synthetic_page(ch["name"],synth_path.read_bytes())
                    return self.redirect(f"/?view=adapters&note=Sentetik test sayfası doğrulandı: {res['products_count']} ürün, {res['orders_count']} sipariş (canlı otomasyon kapalı).#browser-assistant")
                if self.path=="/channels/add":
                    marketplace.reject_sensitive_fields(data)
                    if set(data)!={"name"}:
                        raise ValueError("Geçersiz kanal alanı.")
                    core.add_channel(path,data["name"],method="file_transfer")
                    with core.connect(path) as db:
                        cid=db.execute("SELECT id FROM channels WHERE name=? COLLATE NOCASE",(core.clean(data["name"],"Kanal adı",limit=80),)).fetchone()["id"]
                    return self.redirect(f"/channels?channel_id={cid}&note=Özel kanal eklendi (canlı doğrulanmadı).")
                if self.path=="/channels/save":
                    cid=core.count(data.pop("channel_id",""))
                    info=channel_profiles.get_profile(path,cid)
                    prof=dict(info["profile"])
                    prof.update({
                        "description":data.get("description",""),
                        "connection_method":data.get("connection_method","file_transfer"),
                        "connection_state":data.get("connection_state","local_file"),
                        "panel_url_source":data.get("panel_url_source","none"),
                        "panel_url":data.get("panel_url","") or None,
                        "currency":data.get("currency","TRY"),
                        "price_display":data.get("price_display","two_decimals"),
                        "file_format":data.get("file_format","csv"),
                        "date_format":data.get("date_format","YYYY-MM-DD"),
                        "encoding":data.get("encoding","utf-8"),
                        "delimiter":data.get("delimiter",","),
                        "decimal_separator":data.get("decimal_separator","."),
                        "thousands_separator":data.get("thousands_separator",""),
                        "sheet_name":data.get("sheet_name",""),
                        "header_row":int(data.get("header_row","1")),
                        "data_start_row":int(data.get("data_start_row","2")),
                        "verified_live":False,
                    })
                    channel_profiles.save_profile(path,cid,prof)
                    return self.redirect(f"/channels?channel_id={cid}&note=Kanal profili kaydedildi.")
                if self.path=="/channels/profile_commit":
                    cid,saved=channel_profiles.commit_import_profile(
                        path,data.get("profile_json",""),
                        target_channel_id=data.get("channel_id") or None,
                        confirm_overwrite=data.get("confirm_overwrite")=="1",
                        create_if_missing=data.get("create_if_missing")=="1",
                    )
                    return self.redirect(f"/channels?channel_id={cid}&note=Kanal profili içe aktarıldı.")
                if self.path in ("/wizard/preview","/wizard/save_mapping"):
                    sid=core.count(data.get("session_id",""))
                    fields_map={k[6:]:v for k,v in data.items() if k.startswith("field_") and v.strip()}
                    consts_map={k[6:]:v for k,v in data.items() if k.startswith("const_") and v.strip()}
                    lookups=channel_profiles.json_loads_bounded(data["lookups_json"]) if data.get("lookups_json","").strip() else {}
                    concats=channel_profiles.json_loads_bounded(data["concats_json"]) if data.get("concats_json","").strip() else {}
                    vals=channel_profiles.json_loads_bounded(data["validations_json"]) if data.get("validations_json","").strip() else {}
                    mapping={"fields":fields_map,"constants":consts_map,"lookups":lookups,"concats":concats,"validations":vals}
                    opts={k:data[k] for k in ("sheet_name","update_mode","decimal_separator","thousands_separator","date_format") if k in data}
                    cid=data.get("channel_id") or None
                    if self.path=="/wizard/save_mapping":
                        if not cid: raise ValueError("Eşlemeyi kaydetmek için kanal seçin.")
                        info=channel_profiles.get_profile(path,cid)
                        prof=dict(info["profile"])
                        prof["import_mappings"][data.get("target_kind","products")]=mapping
                        channel_profiles.save_profile(path,cid,prof)
                    prev=file_wizard.update_session_preview(path,sid,target_kind=data.get("target_kind"),channel_id=cid,options=opts,mapping=mapping)
                    msg="Eşleme profile kaydedildi ve önizleme yenilendi." if self.path=="/wizard/save_mapping" else f"Önizleme hazır: {prev['accepted_count']} kabul, {prev['error_count']} hata."
                    return self.redirect(f"/wizard?session_id={sid}&note={msg}#wizard-preview")
                if self.path=="/wizard/fix_row":
                    sid=core.count(data.get("session_id",""))
                    rnum=str(core.count(data.get("row_num","")))
                    patch={k[5:]:v for k,v in data.items() if k.startswith("cell_")}
                    file_wizard.update_session_preview(path,sid,overrides={rnum:patch})
                    return self.redirect(f"/wizard?session_id={sid}&note=Satır düzeltildi ve yeniden doğrulandı.#wizard-preview")
                if self.path=="/wizard/commit":
                    sid=core.count(data.get("session_id",""))
                    res=file_wizard.commit_session(path,sid,confirm_update=data.get("confirm_update")=="1")
                    return self.redirect(f"/wizard?note=Aktarım tamamlandı: {res['inserted']} eklendi, {res['updated']} güncellendi.")
                if self.path in ("/export/download","/export/images_zip"):
                    cid=core.count(data.get("channel_id",""))
                    skus=[x.strip() for x in data.get("skus","").splitlines() if x.strip()] or None
                    if self.path=="/export/images_zip":
                        zip_bytes,_=template_export.export_images_zip(path,skus=skus,image_url_prefix=data.get("image_url_prefix",""))
                        slug=channel_profiles.get_profile(path,cid)["profile"]["channel_slug"]
                        return self.binary(zip_bytes,"application/zip",f"{slug}-images-manifest.zip")
                    cols=channel_profiles.json_loads_bounded(data["columns_json"]) if data.get("columns_json","").strip() else None
                    out=template_export.generate_export_file(
                        path,cid,skus=skus,
                        output_format=data.get("output_format"),encoding=data.get("encoding"),
                        delimiter=data.get("delimiter"),decimal_separator=data.get("decimal_separator"),
                        thousands_separator=data.get("thousands_separator"),columns=cols,
                        template_id=data.get("template_id") or None,sheet_name=data.get("sheet_name",""),
                        header_row=int(data.get("header_row","1")),data_start_row=int(data.get("data_start_row","2")),
                        image_url_prefix=data.get("image_url_prefix",""),
                    )
                    return self.binary(out["bytes"],out["mime"],out["filename"])
                actions={"/product":core.save_product,"/channel":core.add_channel,"/offer":core.save_offer}
                action=actions.get(self.path)
                if action is None:
                    return self.reply(404,e(i18n.feedback("Bulunamadı.")))
                if self.path=="/channel":
                    marketplace.reject_sensitive_fields(data)
                if self.path=="/product":
                    data["currency_code"]=data.pop("currency")
                action(path,**data)
            except (ValueError,TypeError,KeyError,RecursionError,marketplace.base.AdapterError) as ex:
                if access is not None and self.path=="/login":
                    return self.login_page(400,i18n.t("loginInvalid"))
                if self.path.startswith("/catalog/") or self.path=="/density":
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/?view=catalog">Ürün listesine dön</a>'))
                if self.path.startswith("/studio/") or self.path=="/layout":
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/studio">Ürün hazırlamaya dön</a>'))
                if self.path.startswith("/pub_"):
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/publishing">Listelemeye dön</a>'))
                if self.path.startswith("/read_"):
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/reads">Kanal veri merkezine dön</a>'))
                if self.path.startswith("/channels"):
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/channels">Kanallara dön</a>'))
                if self.path.startswith("/wizard"):
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/wizard">Sihirbaza dön</a>'))
                if self.path.startswith("/export"):
                    return self.reply(400,e(i18n.feedback(str(ex)))+i18n.detail(' <a href="/export">Dışa aktarıma dön</a>'))
                return self.reply(400,page(path,token,str(ex),True,finance_dataset="local" if self.path.startswith("/finance_import/") else "demo",view="finance" if self.path.startswith("/finance_") else "simulation" if self.path.startswith("/sim_") else "automation" if self.path.startswith("/auto_") else "adapters" if self.path in ("/channel","/channel_connection","/assistant_synthetic") else "catalog",demo=demo,theme=self.current_theme(),return_to="/",protected=access is not None,menu_layout=self.current_layout(),density=self.current_density()))
            self.redirect("/?saved=1&view="+("adapters" if self.path=="/channel" else "catalog"))
        def redirect(self,url):
            # Location is assembled from fixed paths plus encoded, locally generated values.
            from urllib.parse import quote
            self.send_response(303)
            self.send_header("Location",quote(url,safe="/?&=+#"))
            self.end_headers()
        def pub_redirect(self,rid,note,pid=None):
            return self.redirect(f"/publishing?run={rid}"+(f"&plan={pid}" if pid is not None else "")+f"&note={note}"+("#plan" if pid is not None else ""))
        def auto_redirect(self,rid,note):
            return self.redirect(f"/?auto={rid}&note={note}#automation")
        def sim_redirect(self,rid,status):
            notes={"ACCEPTED":"Test siparişi işlendi.","CANCELLED":"Test iptali işlendi.","DUPLICATE":"Tekrar işlem: stok değiştirilmedi."}
            return self.redirect(f"/?run={core.count(rid)}&note={notes[status]}#simulation")
    return Handler

def configure_stdio():
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass

def main():
    configure_stdio()
    parser=argparse.ArgumentParser(description="Yerel E-Ticaret Merkezi")
    parser.add_argument("--db",default=None)
    parser.add_argument("--demo",action="store_true",help="Geçici veritabanı, tüm örnek kayıtlar; çıkışta silinir.")
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    if not 1<=args.port<=65535:
        parser.error("Port 1–65535 arası olmalı.")
    if args.demo and args.db is not None:
        parser.error("--demo ve --db birlikte kullanılamaz.")
    import tempfile
    from contextlib import nullcontext
    with (tempfile.TemporaryDirectory(prefix="esnafci-demo-") if args.demo else nullcontext(None)) as tmp:
        path=Path(tmp)/"demo.sqlite3" if args.demo else args.db or Path(__file__).resolve().parent/"data"/"commerce.sqlite3"
        if args.demo:
            import demo_data
            demo_data.populate(path)
            product_studio.populate_demo(path)
        else:
            if args.db is None: core.private_default_dir(Path(path).parent)
            core.init(path)
        serve(path,args.port,args.demo)

def serve(path,port,demo,open_browser=False,desktop=False):
    configure_stdio()
    # Apply local data-retention cleanup before accepting requests.
    file_wizard.init(path)
    read_workspace.init(path)
    # Demo uses only a temporary synthetic database; persistent mode always has a gate.
    access=None if demo else local_access.LocalAccess()
    try:
        server=HTTPServer(("127.0.0.1",port),handler_for(path,secrets.token_urlsafe(32),port,demo=demo,access=access))
    except OSError as ex:
        if ex.errno in (98,48,10048) or (sys.platform=="win32" and (ex.errno==10013 or getattr(ex,"winerror",None) in (10013,10048))):
            if desktop and open_browser and sys.platform=="win32":
                from host_browser import show_port_busy
                show_port_busy(port)
            raise SystemExit(f"Port {port} kullanımda / Port already in use.")
        raise
    print(f"Tarayıcı: http://127.0.0.1:{port}",flush=True)
    if demo: print("DEMO: Geçici örnek veriler. Normal çıkışta silinir.",flush=True)
    from contextlib import nullcontext
    from desktop_launch import access_page
    from host_browser import open_access_page, open_local_browser
    # GUI launch and windowed Windows smoke use a private file, not console output.
    # Frozen Windows desktop uses a private page even when stdout is redirected.
    frozen_windows = sys.platform == "win32" and getattr(sys, "frozen", False)
    graphical = desktop and access is not None and (open_browser or sys.stdout is None or frozen_windows)
    if access is not None and not graphical:
        print("Yerel giriş kodu (bu başlatma için): "+access.code,flush=True)
    try:
        with (access_page(Path(path).parent, port, access.code) if graphical else nullcontext()) as welcome:
            if open_browser:
                # A failed browser handoff must not leave an invisible server running.
                opened = open_access_page(welcome) if welcome else open_local_browser(port)
                if not opened:
                    raise SystemExit("Tarayıcı açılamadı / Could not open the browser.")
            if not open_browser and not graphical:
                print("Durdurmak için Ctrl+C veya uygulamadaki Çıkış. Canlı API bağlantısı yok.",flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__=="__main__":
    main()
