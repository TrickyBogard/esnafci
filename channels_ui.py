"""Server-rendered UI for Universal Channel Profiles, File Mapping Wizard, and Upload Template Export."""
from html import escape
import json
from urllib.parse import urlencode

import channel_profiles
import core
import dashboard_ui as ui
import file_wizard
import i18n
import template_export


def e(val):
    return escape(str(val), quote=True)


def _hidden(name, val):
    return f'<input type="hidden" name="{e(name)}" value="{e(val)}">'


def _select(label_txt, name, options, selected="", include_empty=False, empty_label="—"):
    opts = []
    if include_empty:
        opts.append(f'<option value="">{e(empty_label)}</option>')
    for k, v in options:
        sel = " selected" if str(k) == str(selected) else ""
        opts.append(f'<option value="{e(k)}"{sel}>{e(v)}</option>')
    return f'<label>{e(label_txt)}<select name="{e(name)}">{"".join(opts)}</select></label>'


def _subnav(active, channel_id=None):
    qs = f"?channel_id={channel_id}" if channel_id else ""
    items = (
        ("channels", "/channels" + qs, i18n.detail("1. Evrensel kanal profili"), i18n.detail("Biçim, para birimi, bağlantı")),
        ("wizard", "/wizard" + qs, i18n.detail("2. Dosya eşleştirme sihirbazı"), i18n.detail("CSV, TSV, XLSX, JSON aktarımı")),
        ("export", "/export" + qs, i18n.detail("3. Yükleme şablonu dışa aktarımı"), i18n.detail("Şablon koruma ve görsel paketi")),
    )
    links = []
    for key, href, title, hint in items:
        cur = ' aria-current="step"' if key == active else ""
        links.append(
            f'<a class="step-link" href="{e(href)}"{cur}><span class="step-number">{key[0].upper()}</span>'
            f'<span><b>{e(title)}</b><small>{e(hint)}</small></span></a>'
        )
    return f'<nav class="studio-tabs" aria-label="{e(i18n.detail("Kanal ve dosya araçları"))}">{"".join(links)}</nav>'


def render_channels(
    path,
    token,
    *,
    channel_id=None,
    note="",
    error=False,
    import_preview=None,
    import_raw="",
    demo=False,
    theme="light",
    return_to="/channels",
    protected=False,
    menu_layout="side",
    density="comfortable",
):
    channel_profiles.init(path)
    _, channels, _ = core.read_all(path)
    cid = core.count(channel_id) if channel_id is not None and str(channel_id).strip() else (channels[0]["id"] if channels else None)
    info = channel_profiles.get_profile(path, cid) if cid else None
    prof = info["profile"] if info else None

    body = ui.heading(
        i18n.detail("Kanallar ve dosya şablonları"),
        i18n.detail("Kod yazmadan yeni satış kanalı tanımla, dosya biçimi/para birimi profilini yönet ve şablonları hazırla."),
        f'<a class="btn secondary" href="/wizard?channel_id={cid or ""}">{e(i18n.detail("Dosya sihirbazını aç"))} →</a>',
    )
    if note:
        role = "alert" if error else "status"
        cls = "notice" if error else "notice success"
        body += f'<div class="{cls}" role="{role}">{e(i18n.feedback(note))}</div>'

    body += f'<article class="studio-header">{_subnav("channels", cid)}</article>'

    # Channel selector + add custom channel
    ch_opts = [(c["id"], c["name"]) for c in channels]
    picker = (
        '<div class="studio-picker">'
        + f'<form method="get" action="/channels">{_select(i18n.detail("Kanal seç"), "channel_id", ch_opts, cid or "")}'
        + f'<button>{e(i18n.detail("Profili aç"))}</button></form>'
        + f'<form method="post" action="/channels/add">{_hidden("csrf", token)}'
        + f'<label>{e(i18n.detail("Yeni özel kanal adı"))}<input name="name" maxlength="80" required placeholder="{e(i18n.detail("ör. NordicCraft EU"))}"></label>'
        + f'<button>{e(i18n.detail("Özel kanal ekle"))}</button></form>'
        + "</div>"
    )
    body += f'<article><h2>{e(i18n.detail("Kayıtlı satış kanalları"))}</h2>{picker}'
    body += f'<p><small>{e(i18n.detail("Kullanıcı tanımlı kanallar otomatik olarak bağlı görünmez; canlı mağaza yazması her zaman kapalıdır."))}</small></p></article>'

    if prof:
        state_labels = {
            "local_file": i18n.detail("Yerel dosya akışı"),
            "prepared": i18n.detail("Hazırlanmış yapı (doğrulanmadı)"),
            "synthetic_example": i18n.detail("Sentetik örnek"),
            "unverified": i18n.detail("Doğrulanmadı"),
        }
        method_labels = {
            "file_transfer": i18n.detail("Dosya aktarımı"),
            "api_credentials": i18n.detail("API kimlik bilgileri"),
            "official_oauth": i18n.detail("Resmî OAuth yetkilendirmesi"),
            "browser_assistant": i18n.detail("Kullanıcı kontrollü tarayıcı asistanı"),
        }
        delim_opts = [(",", ", (virgül)"), (";", "; (noktalı virgül)"), ("\t", "TAB"), ("|", "| (dikey çizgi)")]
        dec_opts = [(".", ". (nokta)"), (",", ", (virgül)")]
        thou_opts = [("", i18n.detail("Yok")), (",", ", (virgül)"), (".", ". (nokta)"), (" ", i18n.detail("Boşluk"))]
        price_opts = [
            ("two_decimals", i18n.detail("2 ondalık (ör. 129.90)")),
            ("zero_decimals", i18n.detail("0 ondalık (ör. JPY 1500)")),
        ]
        url_src_opts = [
            ("none", i18n.detail("Bağlantı yok")),
            ("user_defined", i18n.detail("Kullanıcı tanımlı HTTPS")),
            ("official", i18n.detail("Doğrulanmış resmî panel")),
        ]
        panel_badge = ""
        if prof["panel_url"]:
            src_txt = i18n.detail("Resmî panel") if prof["panel_url_source"] == "official" else i18n.detail("Kullanıcı tanımlı bağlantı")
            panel_badge = (
                f'<p><small>{e(src_txt)}: <code class="ltr-val">{e(prof["panel_url"])}</code> · '
                f'<a href="{e(prof["panel_url"])}" target="_blank" rel="noopener noreferrer">{e(i18n.detail("Paneli tarayıcıda aç"))} ↗</a> '
                f'({e(i18n.detail("otomatik ziyaret yapılmaz"))})</small></p>'
            )

        live_badge = f'<span class="badge warn">{e(i18n.detail("Canlı doğrulama: YOK"))}</span>'
        stored_badge = f'<span class="badge {"neutral" if info["stored"] else "warn"}">{e(i18n.detail("Kayıtlı özel profil" if info["stored"] else "Varsayılan profil"))}</span>'

        fields_html = (
            '<div class="fields">'
            + f'<label>{e(i18n.detail("Açıklama"))}<input name="description" maxlength="500" value="{e(prof["description"])}"></label>'
            + _select(i18n.detail("Bağlantı yöntemi"), "connection_method", [(k, method_labels[k]) for k in method_labels], prof["connection_method"])
            + _select(i18n.detail("Bağlantı durumu"), "connection_state", [(k, state_labels[k]) for k in state_labels], prof["connection_state"])
            + _select(i18n.detail("Panel bağlantısı kaynağı"), "panel_url_source", url_src_opts, prof["panel_url_source"])
            + f'<label>{e(i18n.detail("İsteğe bağlı HTTPS panel adresi"))}<input class="ltr-val" name="panel_url" type="url" maxlength="512" value="{e(prof["panel_url"] or "")}" placeholder="https://..."></label>'
            + f'<label>{e(i18n.detail("Para birimi (3 harf; 3 ondalıklı BHD/KWD desteklenmez)"))}<input class="ltr-val" name="currency" maxlength="3" required value="{e(prof["currency"])}"></label>'
            + _select(i18n.detail("Fiyat gösterimi"), "price_display", price_opts, prof["price_display"])
            + _select(i18n.detail("Varsayılan dosya biçimi"), "file_format", [(x, x.upper()) for x in channel_profiles.FILE_FORMATS], prof["file_format"])
            + _select(i18n.detail("Tarih biçimi"), "date_format", [(x, x) for x in channel_profiles.DATE_FORMATS], prof["date_format"])
            + _select(i18n.detail("Karakter kodlaması"), "encoding", [(x, x) for x in channel_profiles.ENCODINGS], prof["encoding"])
            + _select(i18n.detail("Sütun ayracı"), "delimiter", delim_opts, prof["delimiter"])
            + _select(i18n.detail("Ondalık ayraç"), "decimal_separator", dec_opts, prof["decimal_separator"])
            + _select(i18n.detail("Binlik ayraç"), "thousands_separator", thou_opts, prof["thousands_separator"])
            + f'<label>{e(i18n.detail("Çalışma sayfası adı (XLSX)"))}<input name="sheet_name" maxlength="120" value="{e(prof["sheet_name"])}"></label>'
            + f'<label>{e(i18n.detail("Başlık satırı"))}<input name="header_row" type="number" min="1" max="50" required value="{prof["header_row"]}"></label>'
            + f'<label>{e(i18n.detail("Veri başlangıç satırı"))}<input name="data_start_row" type="number" min="2" max="100" required value="{prof["data_start_row"]}"></label>'
            + "</div>"
        )
        body += (
            f'<article><h2>{e(prof["channel_name"])} · {e(i18n.detail("Profil ayarları"))}</h2>'
            f'<div class="channels">{stored_badge} {live_badge} <span class="badge neutral ltr-val">{e(prof["channel_slug"])}</span></div>'
            f'{panel_badge}'
            f'<form method="post" action="/channels/save">{_hidden("csrf", token)}{_hidden("channel_id", cid)}{fields_html}'
            f'<div class="actions"><button>{e(i18n.detail("Kanal profilini kaydet"))}</button>'
            f'<a class="btn secondary" href="/channels/profile_export?channel_id={cid}">{e(i18n.detail("Profili JSON indir"))}</a>'
            f'<a class="btn secondary" href="/wizard?channel_id={cid}">{e(i18n.detail("Bu kanala dosya aktar"))}</a>'
            f'<a class="btn secondary" href="/export?channel_id={cid}">{e(i18n.detail("Yükleme şablonu hazırla"))}</a></div></form></article>'
        )

    # Profile JSON Import (untrusted preview -> explicit confirmation)
    body += (
        f'<article><h2>{e(i18n.detail("Profil paketi içe aktar (JSON)"))}</h2>'
        f'<p><small>{e(i18n.detail("İçe aktarılan profiller güvenilmeyen veri kabul edilir; sır, yerel yol veya çalıştırılabilir kod içeremez. Mevcut profilin üzerine sessizce yazılmaz."))}</small></p>'
        f'<form method="post" action="/channels/profile_preview" enctype="multipart/form-data">{_hidden("csrf", token)}'
        + _hidden("channel_id", cid or "")
        + f'<div class="fields"><label>{e(i18n.detail("Profil JSON dosyası"))}<input type="file" name="file" accept=".json" required></label></div>'
        + f'<button>{e(i18n.detail("Profili doğrula ve önizle"))}</button></form>'
    )
    if import_preview:
        inc = import_preview["incoming"]
        diff_rows = "".join(
            f'<tr><td><code>{e(d["field"])}</code></td><td>{e(d["old"] if d["old"] is not None else "—")}</td><td>{e(d["new"] if d["new"] is not None else "—")}</td></tr>'
            for d in import_preview["diffs"]
        ) or f'<tr><td colspan="3">{e(i18n.detail("Fark yok"))}</td></tr>'
        needs_overwrite = import_preview["has_stored_profile"]
        needs_create = import_preview["existing_channel"] is None
        confirm_controls = ""
        if needs_overwrite:
            confirm_controls += f'<label><input type="checkbox" name="confirm_overwrite" value="1" required> {e(i18n.detail("Mevcut profilin üzerine yazmayı onaylıyorum"))}</label>'
        if needs_create:
            confirm_controls += f'<label><input type="checkbox" name="create_if_missing" value="1" checked> {e(i18n.detail("Yeni özel kanal oluştur"))}: <b>{e(inc["channel_name"])}</b></label>'
        body += (
            f'<div class="notice">{e(i18n.detail("Profil önizlemesi hazır. Onaylamadan veritabanı değişmez."))}</div>'
            f'<div class="wrap"><table><thead><tr><th>{e(i18n.detail("Alan"))}</th><th>{e(i18n.detail("Mevcut"))}</th><th>{e(i18n.detail("Yeni"))}</th></tr></thead><tbody>{diff_rows}</tbody></table></div>'
            f'<form method="post" action="/channels/profile_commit">{_hidden("csrf", token)}{_hidden("channel_id", cid or "")}{_hidden("profile_json", import_raw)}{confirm_controls}<button>{e(i18n.detail("Profili onayla ve kaydet"))}</button></form>'
        )
    body += "</article>"

    return ui.shell(
        i18n.detail("Kanallar ve dosya şablonları"),
        "channels",
        body,
        demo=demo,
        theme=theme,
        token=token,
        return_to=return_to,
        protected=protected,
        menu_layout=menu_layout,
        density=density,
    )


def render_wizard(
    path,
    token,
    *,
    session_id=None,
    channel_id=None,
    target_kind=None,
    note="",
    error=False,
    demo=False,
    theme="light",
    return_to="/wizard",
    protected=False,
    menu_layout="side",
    density="comfortable",
):
    file_wizard.init(path)
    channel_profiles.init(path)
    _, channels, _ = core.read_all(path)
    sess = file_wizard.get_session(path, session_id) if session_id else None
    chosen_target = sess["target_kind"] if sess else (target_kind if target_kind in file_wizard.TARGET_SCHEMAS else "products")
    cid = (sess["channel_id"] if sess and sess["channel_id"] else (core.count(channel_id) if channel_id and str(channel_id).strip() else (channels[0]["id"] if channels else None)))
    prof = channel_profiles.get_profile(path, cid)["profile"] if cid else None

    body = ui.heading(
        i18n.detail("Dosya eşleştirme sihirbazı"),
        i18n.detail("CSV, TSV, XLSX veya JSON dosyasını seç; biçimi ve sütunları eşle; önizleyip hataları düzelt; atomik olarak aktar."),
        f'<a class="btn secondary" href="/channels?channel_id={cid or ""}">← {e(i18n.detail("Kanallara dön"))}</a>',
    )
    if note:
        body += f'<div class="notice {"" if error else "success"}" role="{"alert" if error else "status"}">{e(i18n.feedback(note))}</div>'
    body += f'<article class="studio-header">{_subnav("wizard", cid)}</article>'

    # Step 1: Upload
    target_opts = [
        ("products", i18n.detail("Ürünler ve kanal fiyatları")),
        ("finance_orders", i18n.detail("Finans: Sipariş satırları")),
        ("finance_transactions", i18n.detail("Finans: Hakediş hareketleri")),
        ("finance_payouts", i18n.detail("Finans: Ödeme kayıtları")),
    ]
    ch_opts = [(c["id"], c["name"]) for c in channels]
    delim_opts = [(",", ","), (";", ";"), ("\t", "TAB"), ("|", "|")]
    dec_opts = [(".", "."), (",", ",")]
    thou_opts = [("", i18n.detail("Yok")), (",", ","), (".", "."), (" ", i18n.detail("Boşluk"))]
    def_enc = prof["encoding"] if prof else "utf-8"
    def_delim = prof["delimiter"] if prof else ","
    def_dec = prof["decimal_separator"] if prof else "."
    def_thou = prof["thousands_separator"] if prof else ""
    def_date = prof["date_format"] if prof else "YYYY-MM-DD"
    def_sheet = prof["sheet_name"] if prof else ""
    def_hrow = prof["header_row"] if prof else 1
    def_drow = prof["data_start_row"] if prof else 2

    upload_fields = (
        '<div class="fields">'
        + _select(i18n.detail("Aktarım hedefi"), "target_kind", target_opts, chosen_target)
        + _select(i18n.detail("Kanal"), "channel_id", ch_opts, cid or "", include_empty=True, empty_label=i18n.detail("(Genel / dosyadan)"))
        + _select(i18n.detail("Kodlama"), "encoding", [(x, x) for x in channel_profiles.ENCODINGS], sess["options"].get("encoding", def_enc) if sess else def_enc)
        + _select(i18n.detail("Sütun ayracı"), "delimiter", delim_opts, sess["options"].get("delimiter", def_delim) if sess else def_delim)
        + _select(i18n.detail("Ondalık ayraç"), "decimal_separator", dec_opts, sess["options"].get("decimal_separator", def_dec) if sess else def_dec)
        + _select(i18n.detail("Binlik ayraç"), "thousands_separator", thou_opts, sess["options"].get("thousands_separator", def_thou) if sess else def_thou)
        + _select(i18n.detail("Tarih biçimi"), "date_format", [(x, x) for x in channel_profiles.DATE_FORMATS], sess["options"].get("date_format", def_date) if sess else def_date)
        + f'<label>{e(i18n.detail("Çalışma sayfası (XLSX)"))}<input name="sheet_name" value="{e(sess["options"].get("sheet_name", def_sheet) if sess else def_sheet)}"></label>'
        + f'<label>{e(i18n.detail("Başlık satırı"))}<input name="header_row" type="number" min="1" max="50" value="{e(sess["options"].get("header_row", def_hrow) if sess else def_hrow)}"></label>'
        + f'<label>{e(i18n.detail("Veri satırı"))}<input name="data_start_row" type="number" min="2" max="100" value="{e(sess["options"].get("data_start_row", def_drow) if sess else def_drow)}"></label>'
        + f'<label>{e(i18n.detail("Dosya (.csv, .tsv, .xlsx, .json)"))}<input type="file" name="file" accept=".csv,.tsv,.xlsx,.json" required></label>'
        + "</div>"
    )
    body += (
        f'<article><h2>{e(i18n.detail("Adım 1: Dosya ve biçim seçimi"))}</h2>'
        f'<form method="post" action="/wizard/upload" enctype="multipart/form-data">{_hidden("csrf", token)}{upload_fields}'
        f'<button>{e(i18n.detail("Dosyayı yükle ve başlıkları oku"))}</button></form>'
        '<p class="fine">Privacy: source files are staged locally only, deleted after a successful import, and abandoned sessions expire after 7 days (maximum 15 sessions; 5 MB per file). Do not upload customer personal data unless you are authorised to process it. / Gizlilik: kaynak dosyalar yalnızca yerel veritabanında geçici tutulur; başarılı aktarımda silinir, tamamlanmayan oturumlar 7 gün sonra temizlenir (en fazla 15 oturum; dosya başına 5 MB). Yetkiniz yoksa müşteri kişisel verilerini yüklemeyin.</p></article>'
    )

    if sess:
        tab = sess["tabular"]
        headers = tab["headers"]
        schema = file_wizard.TARGET_SCHEMAS[sess["target_kind"]]
        all_fields = schema["required"] + schema["optional"]
        saved_map = (prof["import_mappings"].get(sess["target_kind"], {}) if prof else {})
        cur_map = sess["mapping"] if sess["mapping"].get("fields") or sess["mapping"].get("constants") or sess["mapping"].get("lookups") or sess["mapping"].get("concats") else saved_map
        fmap = cur_map.get("fields", {})
        cmap = cur_map.get("constants", {})
        lookups_json = json.dumps(cur_map.get("lookups", {}), ensure_ascii=False, indent=2) if cur_map.get("lookups") else ""
        concats_json = json.dumps(cur_map.get("concats", {}), ensure_ascii=False, indent=2) if cur_map.get("concats") else ""
        validations_json = json.dumps(cur_map.get("validations", {}), ensure_ascii=False, indent=2) if cur_map.get("validations") else ""

        col_opts = [(h, h) for h in headers]
        map_rows = []
        for fld in all_fields:
            req_tag = f' <span class="badge warn">{e(i18n.detail("Zorunlu"))}</span>' if fld in schema["required"] else ""
            default_col = fmap.get(fld, fld if fld in headers else "")
            sel_html = _select(fld, f"field_{fld}", col_opts, default_col, include_empty=True, empty_label=i18n.detail("(Eşlenmedi)"))
            const_val = cmap.get(fld, "")
            map_rows.append(
                f'<tr><td><b class="ltr-val">{e(fld)}</b>{req_tag}</td><td>{sel_html}</td>'
                f'<td><input name="const_{e(fld)}" maxlength="300" value="{e(const_val)}" placeholder="{e(i18n.detail("Sabit değer"))}"></td></tr>'
            )

        sample_preview = tab["rows"][:3]
        sample_head = "".join(f"<th>{e(h)}</th>" for h in headers)
        sample_body = "".join(
            "<tr>" + "".join(f"<td>{e(cells[h]['text'])}</td>" for h in headers) + "</tr>"
            for _, cells in sample_preview
        )
        sheet_opts = [(s, s) for s in tab["sheets"]]
        sheet_picker = _select(i18n.detail("Çalışma sayfası"), "sheet_name", sheet_opts, tab["selected_sheet"]) if tab["sheets"] else _hidden("sheet_name", "")

        body += (
            f'<article><h2>{e(i18n.detail("Adım 2: Alan eşleştirme ve kurallar"))} · <code class="ltr-val">{e(sess["filename"])}</code></h2>'
            f'<p><small>{e(i18n.detail("İlk örnek satırlar"))} ({len(tab["rows"])} {e(i18n.detail("satır"))})</small></p>'
            f'<div class="wrap"><table><thead><tr>{sample_head}</tr></thead><tbody>{sample_body}</tbody></table></div>'
            f'<form method="post" action="/wizard/preview">{_hidden("csrf", token)}{_hidden("session_id", sess["id"])}'
            f'<div class="fields">'
            + _select(i18n.detail("Aktarım hedefi"), "target_kind", target_opts, sess["target_kind"])
            + _select(i18n.detail("Kanal"), "channel_id", ch_opts, cid or "", include_empty=True, empty_label=i18n.detail("(Genel / dosyadan)"))
            + sheet_picker
            + _select(i18n.detail("Mevcut ürün koruması"), "update_mode", [("add_only", i18n.detail("Yalnız yeni ekle (mevcudu koru)")), ("update_existing", i18n.detail("Mevcutları önizlemeyle güncelle"))], sess["options"].get("update_mode", "add_only"))
            + _select(i18n.detail("Ondalık ayraç"), "decimal_separator", dec_opts, sess["options"].get("decimal_separator", def_dec))
            + _select(i18n.detail("Binlik ayraç"), "thousands_separator", thou_opts, sess["options"].get("thousands_separator", def_thou))
            + _select(i18n.detail("Tarih biçimi"), "date_format", [(x, x) for x in channel_profiles.DATE_FORMATS], sess["options"].get("date_format", def_date))
            + "</div>"
            + f'<div class="wrap"><table><thead><tr><th>{e(i18n.detail("Hedef alan"))}</th><th>{e(i18n.detail("Kaynak sütun"))}</th><th>{e(i18n.detail("İsteğe bağlı sabit değer"))}</th></tr></thead><tbody>{"".join(map_rows)}</tbody></table></div>'
            + f'<details><summary>{e(i18n.detail("İleri kurallar (sözlük, birleştirme, doğrulama — JSON)"))}</summary>'
            + f'<p><small>{e(i18n.detail("Sadece izinli sabit sözlük, metin birleştirme ve uzunluk/aralık doğrulaması desteklenir; kod/eval yoktur."))}</small></p>'
            + f'<label>{e(i18n.detail("Sözlük kuralları (lookups JSON)"))}<textarea name="lookups_json" rows="3">{e(lookups_json)}</textarea></label>'
            + f'<label>{e(i18n.detail("Metin birleştirme (concats JSON)"))}<textarea name="concats_json" rows="2">{e(concats_json)}</textarea></label>'
            + f'<label>{e(i18n.detail("Doğrulama kuralları (validations JSON)"))}<textarea name="validations_json" rows="2">{e(validations_json)}</textarea></label>'
            + "</details>"
            + f'<div class="actions"><button>{e(i18n.detail("Önizleme oluştur ve doğrula"))}</button>'
            + f'<button type="submit" formaction="/wizard/save_mapping" class="btn secondary">{e(i18n.detail("Eşlemeyi kanal profiline kaydet"))}</button></div></form></article>'
        )

        prev = sess["preview"]
        if prev:
            ok_badge = f'<span class="badge">{prev["accepted_count"]} {e(i18n.detail("kabul"))}</span>'
            err_badge = f'<span class="badge {"warn" if prev["error_count"] else "neutral"}">{prev["error_count"]} {e(i18n.detail("hata"))}</span>'
            body += f'<article id="wizard-preview"><h2>{e(i18n.detail("Adım 3: Önizleme, düzeltme ve atomik onay"))}</h2><div class="channels">{ok_badge} {err_badge}</div>'
            if prev["errors"]:
                body += f'<div class="notice" role="alert">{e(i18n.detail("Atomik koruma: Hata sayısı 0 olana kadar hiçbir hedef kayıt değiştirilmez. Hatalı satırı aşağıda düzeltebilirsiniz."))}</div>'
                for err in prev["errors"][:25]:
                    fix_inputs = "".join(
                        f'<label>{e(col)}<input name="cell_{e(col)}" value="{e(val)}"></label>'
                        for col, val in err["raw_cells"].items()
                    )
                    body += (
                        f'<details open><summary>{e(i18n.detail("Satır"))} {err["row"]}: {e(err["message"])}</summary>'
                        f'<form method="post" action="/wizard/fix_row">{_hidden("csrf", token)}{_hidden("session_id", sess["id"])}{_hidden("row_num", err["row"])}'
                        f'<div class="fields">{fix_inputs}</div><button class="btn secondary small">{e(i18n.detail("Satırı düzelt ve yeniden önizle"))}</button></form></details>'
                    )
            if prev["diffs"]:
                diff_html = []
                for d in prev["diffs"][:30]:
                    chg = ", ".join(f'{k}: {v["old"]} → {v["new"]}' for k, v in d["changes"].items())
                    diff_html.append(f'<tr><td class="sku-cell">{e(d["sku"])}</td><td>{e(chg or i18n.detail("Değişiklik yok"))}</td></tr>')
                body += (
                    f'<h3>{e(i18n.detail("Mevcut ürün fark önizlemesi"))}</h3>'
                    f'<div class="wrap"><table><thead><tr><th>SKU</th><th>{e(i18n.detail("Eski → Yeni"))}</th></tr></thead><tbody>{"".join(diff_html)}</tbody></table></div>'
                )
            if prev["atomic_ready"] and sess["status"] == "PREVIEWED":
                update_chk = (
                    f'<label><input type="checkbox" name="confirm_update" value="1" required> {e(i18n.detail("Mevcut kayıt güncellemelerini fark tablosuna göre onaylıyorum"))}</label>'
                    if prev["diffs"]
                    else ""
                )
                body += (
                    f'<form method="post" action="/wizard/commit">{_hidden("csrf", token)}{_hidden("session_id", sess["id"])}'
                    f'{update_chk}<button>{e(i18n.detail("Onayla ve yerelde atomik olarak aktar"))}</button></form>'
                )
            body += "</article>"

    return ui.shell(
        i18n.detail("Dosya eşleştirme sihirbazı"),
        "channels",
        body,
        demo=demo,
        theme=theme,
        token=token,
        return_to=return_to,
        protected=protected,
        menu_layout=menu_layout,
        density=density,
    )


def render_export(
    path,
    token,
    *,
    channel_id=None,
    template_id=None,
    note="",
    error=False,
    demo=False,
    theme="light",
    return_to="/export",
    protected=False,
    menu_layout="side",
    density="comfortable",
):
    channel_profiles.init(path)
    template_export.init(path)
    products, channels, _ = core.read_all(path)
    cid = core.count(channel_id) if channel_id and str(channel_id).strip() else (channels[0]["id"] if channels else None)
    prof = channel_profiles.get_profile(path, cid)["profile"] if cid else None
    templates = template_export.list_templates(path, cid) if cid else []
    tid = core.count(template_id) if template_id and str(template_id).strip() else (templates[0]["id"] if templates else None)

    body = ui.heading(
        i18n.detail("Yükleme şablonu dışa aktarımı"),
        i18n.detail("Seçilen ürünleri kanal şablonuna CSV/TSV/JSON veya güvenli XLSX olarak hazırla; görselleri manifestle paketle."),
        f'<a class="btn secondary" href="/channels?channel_id={cid or ""}">← {e(i18n.detail("Kanallara dön"))}</a>',
    )
    if note:
        body += f'<div class="notice {"" if error else "success"}" role="{"alert" if error else "status"}">{e(i18n.feedback(note))}</div>'
    body += f'<article class="studio-header">{_subnav("export", cid)}</article>'
    body += f'<div class="notice">{e(i18n.detail("YEREL TASLAK: Buradan indirilen dosyalar pazaryerine gönderilmez; sadece yerel inceleme ve kullanıcı yüklemesi içindir."))}</div>'

    ch_opts = [(c["id"], c["name"]) for c in channels]
    body += (
        f'<article><h2>{e(i18n.detail("Kanal ve XLSX şablonu"))}</h2>'
        f'<div class="studio-picker">'
        f'<form method="get" action="/export">{_select(i18n.detail("Hedef kanal"), "channel_id", ch_opts, cid or "")}<button>{e(i18n.detail("Kanalı seç"))}</button></form>'
        f'<form method="post" action="/export/template_upload" enctype="multipart/form-data">{_hidden("csrf", token)}{_hidden("channel_id", cid or "")}'
        f'<label>{e(i18n.detail("İsteğe bağlı XLSX şablonu yükle (orijinal korunur)"))}<input type="file" name="file" accept=".xlsx" required></label>'
        f'<button>{e(i18n.detail("Güvenli şablonu yükle"))}</button></form></div>'
    )
    if templates:
        tlist = ", ".join(f'#{t["id"]} {t["filename"]} ({", ".join(t["sheets"])})' for t in templates[:5])
        body += f'<p><small>{e(i18n.detail("Yüklü şablonlar"))}: {e(tlist)}</small></p>'
    body += "</article>"

    if cid and products:
        preview_data = template_export.build_export_rows(path, cid)
        for msg_txt in preview_data["blockers"][:5]:
            body += f'<div class="notice" role="alert">{e(msg_txt)}</div>'
        for msg_txt in preview_data["warnings"][:5]:
            body += f'<div class="notice">{e(msg_txt)}</div>'

        tmpl_opts = [("", i18n.detail("Temiz yeni dosya / şablonsuz"))] + [(t["id"], f'#{t["id"]} · {t["filename"]}') for t in templates]
        delim_opts = [(",", ","), (";", ";"), ("\t", "TAB"), ("|", "|")]
        dec_opts = [(".", "."), (",", ",")]
        thou_opts = [("", i18n.detail("Yok")), (",", ","), (".", "."), (" ", i18n.detail("Boşluk"))]
        default_cols_json = json.dumps(preview_data["columns"], ensure_ascii=False, indent=2)

        exp_fields = (
            '<div class="fields">'
            + _select(i18n.detail("Çıktı biçimi"), "output_format", [(x, x.upper()) for x in channel_profiles.FILE_FORMATS], prof["file_format"] if prof else "csv")
            + _select(i18n.detail("Kodlama"), "encoding", [(x, x) for x in channel_profiles.ENCODINGS], prof["encoding"] if prof else "utf-8")
            + _select(i18n.detail("Ayraç"), "delimiter", delim_opts, prof["delimiter"] if prof else ",")
            + _select(i18n.detail("Ondalık ayraç"), "decimal_separator", dec_opts, prof["decimal_separator"] if prof else ".")
            + _select(i18n.detail("Binlik ayraç"), "thousands_separator", thou_opts, prof["thousands_separator"] if prof else "")
            + _select(i18n.detail("XLSX şablonu"), "template_id", tmpl_opts, tid or "")
            + f'<label>{e(i18n.detail("XLSX hedef sayfası"))}<input name="sheet_name" value="{e(prof["sheet_name"] if prof else "")}"></label>'
            + f'<label>{e(i18n.detail("Başlık satırı"))}<input name="header_row" type="number" min="1" max="50" value="{prof["header_row"] if prof else 1}"></label>'
            + f'<label>{e(i18n.detail("Veri başlangıç satırı"))}<input name="data_start_row" type="number" min="2" max="100" value="{prof["data_start_row"] if prof else 2}"></label>'
            + f'<label>{e(i18n.detail("İsteğe bağlı HTTPS görsel URL öneki (ziyaret edilmez)"))}<input class="ltr-val" name="image_url_prefix" type="url" placeholder="https://cdn.example.com/shop"></label>'
            + "</div>"
            + f'<label>{e(i18n.detail("Seçili SKU listesi (her satır bir SKU; boş = tüm ürünler)"))}<textarea name="skus" rows="2"></textarea></label>'
            + f'<label>{e(i18n.detail("Hedef sütun eşlemesi (JSON)"))}<textarea name="columns_json" rows="6">{e(default_cols_json)}</textarea></label>'
        )
        body += (
            f'<article><h2>{e(i18n.detail("Taslak yükleme dosyası ve görsel manifesti indir"))}</h2>'
            f'<form method="post" action="/export/download">{_hidden("csrf", token)}{_hidden("channel_id", cid)}{exp_fields}'
            f'<div class="actions"><button>{e(i18n.detail("Yükleme taslağını indir"))}</button>'
            f'<button type="submit" formaction="/export/images_zip" class="btn secondary">{e(i18n.detail("Görselleri + SKU manifestini ZIP indir"))}</button></div></form></article>'
        )
    elif cid:
        body += f'<article><p>{e(i18n.detail("Dışa aktarım için önce katalog veya dosya sihirbazı ile ürün ekleyin."))}</p></article>'

    return ui.shell(
        i18n.detail("Yükleme şablonu dışa aktarımı"),
        "channels",
        body,
        demo=demo,
        theme=theme,
        token=token,
        return_to=return_to,
        protected=protected,
        menu_layout=menu_layout,
        density=density,
    )
