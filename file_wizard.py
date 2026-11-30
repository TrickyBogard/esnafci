"""User-controlled file mapping wizard for CSV, TSV, XLSX, and documented JSON."""
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import channel_profiles
import core
import finance
import imports
import product_studio

MAX_ROWS = imports.MAX_ROWS
MAX_BYTES = imports.MAX_BYTES
MAX_COLS = 80
MAX_SESSIONS = 15
SESSION_RETENTION_DAYS = 7

TARGET_SCHEMAS = {
    "products": {
        "required": ("sku", "name", "currency", "cost", "stock"),
        "optional": (
            "barcode", "brand", "category", "description", "variant_id", "attributes",
            "channel_sku", "price", "discount", "commission", "shipping", "other",
        ),
        "id_fields": ("sku", "barcode", "channel_sku"),
    },
    "finance_orders": {
        "required": ("channel", "order_id", "line_id", "order_date", "sku", "quantity", "currency", "gross", "seller_discount"),
        "optional": ("unit_cost",),
        "id_fields": ("order_id", "line_id", "sku"),
    },
    "finance_transactions": {
        "required": ("channel", "event_id", "event_date", "currency", "kind", "amount"),
        "optional": ("order_id", "payout_id"),
        "id_fields": ("event_id", "order_id", "payout_id"),
    },
    "finance_payouts": {
        "required": ("channel", "payout_id", "paid_date", "currency", "amount"),
        "optional": (),
        "id_fields": ("payout_id",),
    },
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS wizard_sessions(
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    file_bytes BLOB NOT NULL,
    target_kind TEXT NOT NULL,
    channel_id INTEGER REFERENCES channels(id),
    options_json TEXT NOT NULL,
    mapping_json TEXT NOT NULL,
    overrides_json TEXT NOT NULL DEFAULT '{}',
    preview_json TEXT,
    preview_digest TEXT,
    status TEXT NOT NULL CHECK(status IN ('UPLOADED','PREVIEWED','COMMITTED','CANCELLED')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


def init(path):
    """Initialize wizard_sessions table."""
    with core.connect(path) as db:
        db.executescript(SCHEMA)
        # Purge abandoned source uploads after seven days on startup / wizard use.
        db.execute(
            "DELETE FROM wizard_sessions WHERE created_at < strftime('%Y-%m-%dT%H:%M:%fZ','now',?)",
            (f"-{SESSION_RETENTION_DAYS} days",),
        )


def _cell(value, *, numeric_excel=False):
    return {"text": value, "numeric_excel": numeric_excel}


def _read_delimited(data, *, encoding, delimiter):
    if encoding not in channel_profiles.ENCODINGS:
        raise ValueError("Desteklenmeyen karakter kodlaması.")
    if delimiter not in channel_profiles.DELIMITERS:
        raise ValueError("Desteklenmeyen sütun ayracı.")
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        raise ValueError(f"Dosya seçilen '{encoding}' kodlaması ile çözülemedi.") from None
    if not text or "\x00" in text:
        raise ValueError("Dosya boş veya geçersiz ikili veri içeriyor.")
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        rows = []
        for idx, row in enumerate(reader, 1):
            if idx > MAX_ROWS + 100:
                raise ValueError(f"En fazla {MAX_ROWS} veri satırı desteklenir.")
            if len(row) > MAX_COLS:
                raise ValueError(f"Satır {idx}: en fazla {MAX_COLS} sütun desteklenir.")
            rows.append([_cell(v) for v in row])
    except csv.Error as exc:
        raise ValueError(f"Ayraçlı dosya biçimi hatalı: {exc}") from None
    return rows


def _read_xlsx_rows(data, *, sheet_name=""):
    openpyxl = imports._safe_xlsx_backend()
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > 1500 or sum(x.file_size for x in infos) > imports.MAX_UNCOMPRESSED:
                raise ValueError("Excel dosyası güvenli açma sınırını aşıyor.")
            if any(x.flag_bits & 1 for x in infos):
                raise ValueError("Şifreli Excel desteklenmiyor.")
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Geçerli bir XLSX dosyası açılamadı.") from exc
    try:
        sheets = list(book.sheetnames)
        if not sheets:
            raise ValueError("Excel dosyasında çalışma sayfası yok.")
        chosen = sheet_name.strip() if sheet_name else sheets[0]
        if chosen not in sheets:
            raise ValueError(f"Çalışma sayfası bulunamadı: {chosen}")
        ws = book[chosen]
        ws.reset_dimensions()
        rows = []
        for idx, row in enumerate(ws.iter_rows(), 1):
            if idx > MAX_ROWS + 100:
                raise ValueError(f"En fazla {MAX_ROWS} veri satırı desteklenir.")
            if len(row) > MAX_COLS:
                raise ValueError(f"Satır {idx}: en fazla {MAX_COLS} sütun desteklenir.")
            if any(cell.data_type in ("f", "e") for cell in row):
                raise ValueError(f"Satır {idx}: formül veya hata hücresi desteklenmez.")
            cells = []
            for cell in row:
                val = cell.value
                is_num = val is not None and not isinstance(val, (str, bool)) and cell.data_type == "n"
                cells.append(_cell("" if val is None else str(val), numeric_excel=is_num))
            rows.append(cells)
        return sheets, chosen, rows
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Excel sayfası güvenle okunamadı.") from exc
    finally:
        book.close()


def _read_json_rows(data, *, json_list_key=""):
    parsed = channel_profiles.json_loads_bounded(data, max_bytes=MAX_BYTES, max_depth=12)
    if isinstance(parsed, list):
        items = parsed
    elif isinstance(parsed, dict):
        if json_list_key:
            if json_list_key not in parsed or not isinstance(parsed[json_list_key], list):
                raise ValueError(f"JSON içinde '{json_list_key}' listesi bulunamadı.")
            items = parsed[json_list_key]
        else:
            list_keys = [k for k, v in parsed.items() if isinstance(v, list)]
            if len(list_keys) != 1:
                raise ValueError("JSON nesnesinde tek bir kayıt listesi anahtarı bulunmalı veya liste anahtarı belirtilmeli.")
            items = parsed[list_keys[0]]
    else:
        raise ValueError("JSON yalnızca kayıt nesneleri listesi veya tek liste içeren nesne olabilir.")
    if not items:
        raise ValueError("JSON kayıt listesi boş.")
    if len(items) > MAX_ROWS:
        raise ValueError(f"En fazla {MAX_ROWS} kayıt desteklenir.")
    headers = []
    seen_headers = set()
    for idx, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"JSON kayıt {idx}: nesne olmalı.")
        for k, v in item.items():
            if isinstance(v, (dict, list)):
                raise ValueError(f"JSON kayıt {idx} ({k}): karmaşık iç içe nesne/liste doğrudan sütuna eşlenemez.")
            key = str(k)
            if key not in seen_headers:
                seen_headers.add(key)
                headers.append(key)
                if len(headers) > MAX_COLS:
                    raise ValueError(f"En fazla {MAX_COLS} alan desteklenir.")
    rows = [[_cell(h) for h in headers]]
    for item in items:
        row = []
        for h in headers:
            v = item.get(h)
            if v is None:
                row.append(_cell(""))
            elif isinstance(v, bool):
                row.append(_cell("true" if v else "false"))
            else:
                row.append(_cell(str(v)))
        rows.append(row)
    return rows


def load_tabular(filename, data, options):
    """Read CSV, TSV, XLSX, or documented JSON into headers + indexed data rows."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Dosya boş veya 5 MB sınırını aşıyor.")
    ext = Path(filename).suffix.lower()
    if ext not in (".csv", ".tsv", ".xlsx", ".json"):
        raise ValueError("Yalnız .csv, .tsv, .xlsx veya .json kabul edilir.")
    header_row = int(options.get("header_row", 1))
    data_start_row = int(options.get("data_start_row", 2))
    if ext == ".json":
        header_row = 1
        data_start_row = 2
    if not 1 <= header_row <= 50 or not (header_row + 1) <= data_start_row <= 100:
        raise ValueError("Başlık ve veri başlangıç satırı geçersiz.")
    sheets = []
    selected_sheet = ""
    if ext in (".csv", ".tsv"):
        delim = options.get("delimiter", "\t" if ext == ".tsv" else ",")
        raw_rows = _read_delimited(data, encoding=options.get("encoding", "utf-8"), delimiter=delim)
    elif ext == ".xlsx":
        sheets, selected_sheet, raw_rows = _read_xlsx_rows(data, sheet_name=options.get("sheet_name", ""))
    else:
        raw_rows = _read_json_rows(data, json_list_key=options.get("json_list_key", ""))
    if len(raw_rows) < header_row:
        raise ValueError("Seçilen başlık satırı dosyada bulunmuyor.")
    header_cells = raw_rows[header_row - 1]
    headers = []
    seen = {}
    for idx, c in enumerate(header_cells):
        name = c["text"].strip()
        if not name:
            name = f"col_{idx + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    if not headers or all(h.startswith("col_") for h in headers):
        raise ValueError("Geçerli sütun başlığı bulunamadı.")
    data_rows = []
    for row_num in range(data_start_row, len(raw_rows) + 1):
        cells = raw_rows[row_num - 1]
        if not any(c["text"].strip() for c in cells):
            continue
        padded = cells + [_cell("")] * max(0, len(headers) - len(cells))
        if len(cells) > len(headers):
            raise ValueError(f"Satır {row_num}: başlık satırından fazla sütun içeriyor.")
        data_rows.append((row_num, {headers[i]: padded[i] for i in range(len(headers))}))
        if len(data_rows) > MAX_ROWS:
            raise ValueError(f"En fazla {MAX_ROWS} veri satırı desteklenir.")
    if not data_rows:
        raise ValueError("Veri satırı bulunamadı.")
    return {
        "file_format": ext.lstrip("."),
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "headers": headers,
        "rows": data_rows,
    }


def _apply_overrides(rows, headers, overrides):
    if not overrides:
        return rows
    out = []
    for row_num, cells in rows:
        patch = overrides.get(str(row_num)) or overrides.get(row_num)
        if patch and isinstance(patch, dict):
            updated = dict(cells)
            for col, val in patch.items():
                if col in headers:
                    updated[col] = _cell(str(val), numeric_excel=False)
            out.append((row_num, updated))
        else:
            out.append((row_num, cells))
    return out


def _resolve_field_value(field, row_cells, mapping, *, is_id_field=False):
    """Evaluate allowed declarative rule: concat, lookup, column, or constant (no eval)."""
    concats = mapping.get("concats", {})
    lookups = mapping.get("lookups", {})
    fields = mapping.get("fields", {})
    consts = mapping.get("constants", {})

    if field in concats:
        rule = concats[field]
        parts = []
        for col in rule["columns"]:
            if col not in row_cells:
                raise ValueError(f"Birleştirme sütunu bulunamadı: {col}")
            c = row_cells[col]
            if is_id_field and c["numeric_excel"]:
                raise ValueError(f"Excel hücresi ({col}) sayısal biçimde; kimlik alanı metin olmalı.")
            parts.append(c["text"].strip())
        val = rule["separator"].join(p for p in parts if p != "")
    elif field in lookups:
        rule = lookups[field]
        col = rule["source"]
        if col not in row_cells:
            raise ValueError(f"Sözlük kaynak sütunu bulunamadı: {col}")
        c = row_cells[col]
        if is_id_field and c["numeric_excel"]:
            raise ValueError(f"Excel hücresi ({col}) sayısal biçimde; kimlik alanı metin olmalı.")
        raw_val = c["text"].strip()
        if raw_val in rule["map"]:
            val = rule["map"][raw_val]
        elif "default" in rule:
            val = rule["default"]
        else:
            raise ValueError(f"Sözlükte eşleşmeyen değer: '{raw_val}'")
    elif field in fields and fields[field]:
        col = fields[field]
        if col not in row_cells:
            raise ValueError(f"Eşlenen sütun bulunamadı: {col}")
        c = row_cells[col]
        if is_id_field and c["numeric_excel"]:
            raise ValueError(
                f"Excel hücresi ({col}) sayısal biçimde saklanmış; baştaki sıfırlar veya uzun kimlik basamakları kaybolmuş olabilir."
            )
        val = c["text"].strip()
    elif field in consts:
        val = str(consts[field]).strip()
    else:
        val = ""

    val_rule = mapping.get("validations", {}).get(field, {})
    if val_rule.get("required") and not val:
        raise ValueError(f"Zorunlu alan boş: {field}")
    if "max_length" in val_rule and len(val) > val_rule["max_length"]:
        raise ValueError(f"'{field}' alanı {val_rule['max_length']} karakter sınırını aşıyor (sessiz kırpma yapılmaz).")
    return val


def _snapshot_products_digest(db, skus, channel_id):
    rows = []
    for sku in sorted(set(skus)):
        p = db.execute("SELECT sku, name, barcode, currency, cost, stock FROM products WHERE sku=?", (sku,)).fetchone()
        sp = db.execute("SELECT brand, category, description, attributes FROM studio_profiles WHERE sku=?", (sku,)).fetchone()
        off = (
            db.execute(
                "SELECT channel_sku, price, discount, commission, shipping, other FROM offers WHERE sku=? AND channel_id=?",
                (sku, channel_id),
            ).fetchone()
            if channel_id
            else None
        )
        rows.append({
            "sku": sku,
            "product": tuple(p) if p else None,
            "profile": tuple(sp) if sp else None,
            "offer": tuple(off) if off else None,
        })
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _parse_attrs_text(raw):
    attrs = {}
    for line in str(raw or "").splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError("Özellikler 'Ad: Değer' biçiminde olmalı.")
        k, v = line.split(":", 1)
        k = product_studio._text(k, "Özellik adı", 100, True)
        v = product_studio._text(v, "Özellik değeri", 500, True)
        if k in attrs or len(attrs) >= 50:
            raise ValueError("Tekrarlı veya çok fazla özellik.")
        attrs[k] = v
    return attrs


def preview_mapping(path, filename, data, *, target_kind, channel_id=None, options=None, mapping=None, overrides=None):
    """Parse, validate, diff, and preview a file import without changing target records."""
    if target_kind not in TARGET_SCHEMAS:
        raise ValueError("Desteklenmeyen aktarım hedefi.")
    options = dict(options or {})
    mapping = channel_profiles._validate_mapping_spec(mapping or {})
    update_mode = options.get("update_mode", "add_only")
    if update_mode not in ("add_only", "update_existing"):
        raise ValueError("Geçersiz güncelleme modu.")
    dec_sep = options.get("decimal_separator", ".")
    thou_sep = options.get("thousands_separator", "")
    date_fmt = options.get("date_format", "YYYY-MM-DD")

    parsed = load_tabular(filename, data, options)
    headers = parsed["headers"]
    rows = _apply_overrides(parsed["rows"], headers, overrides or {})
    schema = TARGET_SCHEMAS[target_kind]
    all_fields = schema["required"] + schema["optional"]
    id_fields = set(schema["id_fields"])

    with core.connect(path) as db:
        channels = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM channels")}
        channel_by_name = {r["name"].casefold(): r["id"] for r in db.execute("SELECT id, name FROM channels")}
        cid = core.count(channel_id) if channel_id is not None and str(channel_id).strip() else None
        if cid is not None and cid not in channels:
            raise ValueError("Seçilen kanal bulunamadı.")
        existing_products = {r["sku"]: dict(r) for r in db.execute("SELECT * FROM products")}
        existing_offers = (
            {r["sku"]: dict(r) for r in db.execute("SELECT * FROM offers WHERE channel_id=?", (cid,))}
            if cid
            else {}
        )
        existing_profiles = {r["sku"]: dict(r) for r in db.execute("SELECT * FROM studio_profiles")} if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_profiles'"
        ).fetchone() else {}

    accepted = []
    errors = []
    diffs = []
    seen_keys = set()
    offer_fields = ("channel_sku", "price", "discount", "commission", "shipping", "other")

    for row_num, cells in rows:
        row_err = None
        values = {}
        try:
            for fld in all_fields:
                values[fld] = _resolve_field_value(fld, cells, mapping, is_id_field=(fld in id_fields))
            if target_kind == "products":
                sku = core.clean(values["sku"], "SKU", limit=100)
                if sku in seen_keys:
                    raise ValueError(f"Dosyada yinelenen SKU: {sku}")
                seen_keys.add(sku)
                name = core.clean(values["name"], "Ürün adı", limit=200)
                barcode = core.clean(values["barcode"], "Barkod", required=False, limit=100)
                cur = core.currency(values["currency"])
                cost = channel_profiles.parse_localized_amount(
                    values["cost"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                )
                stock = core.count(values["stock"])
                val_rule = mapping.get("validations", {})
                if "cost" in val_rule:
                    if "min_value" in val_rule["cost"] and cost < channel_profiles.parse_localized_amount(val_rule["cost"]["min_value"], currency_code=cur):
                        raise ValueError("Maliyet asgari değerin altında.")
                    if "max_value" in val_rule["cost"] and cost > channel_profiles.parse_localized_amount(val_rule["cost"]["max_value"], currency_code=cur):
                        raise ValueError("Maliyet azami değerin üstünde.")

                brand = product_studio._text(values["brand"], "Marka", 100) if values["brand"] else ""
                category = product_studio._text(values["category"], "Kategori", 100) if values["category"] else ""
                description = product_studio._text(values["description"], "Açıklama", 4000) if values["description"] else ""
                attrs = _parse_attrs_text(values["attributes"])
                if values["variant_id"]:
                    attrs["variant_id"] = product_studio._text(values["variant_id"], "Varyant kimliği", 100)

                has_offer = any(values[k] for k in offer_fields)
                offer = None
                if has_offer:
                    if cid is None:
                        raise ValueError("Kanal fiyat/SKU alanlarını aktarmak için hedef kanal seçin.")
                    ch_sku = core.clean(values["channel_sku"], "Kanal ürün kodu", required=False, limit=100)
                    price = channel_profiles.parse_localized_amount(
                        values["price"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    ) if values["price"] else 0
                    discount = channel_profiles.parse_localized_amount(
                        values["discount"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    ) if values["discount"] else 0
                    if discount > price:
                        raise ValueError("Satıcı indirimi satış fiyatını aşamaz.")
                    commission = channel_profiles.parse_localized_amount(
                        values["commission"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    ) if values["commission"] else 0
                    shipping = channel_profiles.parse_localized_amount(
                        values["shipping"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    ) if values["shipping"] else 0
                    other = channel_profiles.parse_localized_amount(
                        values["other"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    ) if values["other"] else 0
                    offer = {
                        "channel_id": cid, "channel_sku": ch_sku, "price": price,
                        "discount": discount, "commission": commission, "shipping": shipping, "other": other,
                    }

                old_p = existing_products.get(sku)
                if old_p is not None and update_mode == "add_only":
                    raise ValueError(f"SKU zaten mevcut: {sku} (mevcut kayıtları güncellemek için açık güncelleme seçin).")
                if old_p is not None and old_p["currency"] != cur and (sku in existing_offers or offer is not None):
                    raise ValueError("Kanal kayıtları bulunan ürünün para birimi değiştirilemez.")

                record = {
                    "row": row_num, "sku": sku, "name": name, "barcode": barcode,
                    "currency": cur, "cost": cost, "stock": stock,
                    "brand": brand, "category": category, "description": description, "attributes": attrs,
                    "offer": offer, "action": "update" if old_p else "insert",
                }
                if old_p:
                    changes = {}
                    for k in ("name", "barcode", "currency", "cost", "stock"):
                        if old_p[k] != record[k]:
                            changes[k] = {"old": old_p[k], "new": record[k]}
                    if offer:
                        old_off = existing_offers.get(sku)
                        changes["offer"] = {"old": old_off, "new": offer}
                    diffs.append({"sku": sku, "changes": changes})
                accepted.append(record)

            elif target_kind == "finance_orders":
                ch_name = values["channel"] or (channels[cid] if cid else "")
                ch_name = core.clean(ch_name, "Kanal", limit=80)
                if ch_name.casefold() not in channel_by_name:
                    raise ValueError(f"Kanal bulunamadı: {ch_name}")
                oid = finance.code(values["order_id"], "Sipariş ID")
                lid = finance.code(values["line_id"], "Satır ID")
                if (ch_name.casefold(), oid, lid) in seen_keys:
                    raise ValueError(f"Yinelenen sipariş satırı: {oid}/{lid}")
                seen_keys.add((ch_name.casefold(), oid, lid))
                when = channel_profiles.parse_localized_date(values["order_date"], date_fmt)
                sku = finance.code(values["sku"], "SKU")
                qty = core.count(values["quantity"])
                if not 1 <= qty <= 1_000_000:
                    raise ValueError("Adet 1–1000000 arası olmalı.")
                cur = core.currency(values["currency"])
                gross = channel_profiles.parse_localized_amount(
                    values["gross"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                )
                discount = channel_profiles.parse_localized_amount(
                    values["seller_discount"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                ) if values["seller_discount"] else 0
                if discount > gross:
                    raise ValueError("İndirim satış tutarını aşamaz.")
                unit_cost = (
                    channel_profiles.parse_localized_amount(
                        values["unit_cost"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                    )
                    if values["unit_cost"]
                    else None
                )
                if unit_cost is not None and qty * unit_cost > core.MAX_AMOUNT:
                    raise ValueError("Satır maliyeti sınırı aşıldı.")
                accepted.append({
                    "row": row_num,
                    "channel": channels[channel_by_name[ch_name.casefold()]],
                    "params": (oid, lid, when, sku, qty, cur, gross, discount, unit_cost),
                })

            elif target_kind == "finance_transactions":
                ch_name = values["channel"] or (channels[cid] if cid else "")
                ch_name = core.clean(ch_name, "Kanal", limit=80)
                if ch_name.casefold() not in channel_by_name:
                    raise ValueError(f"Kanal bulunamadı: {ch_name}")
                eid = finance.code(values["event_id"], "Hareket ID")
                if (ch_name.casefold(), eid) in seen_keys:
                    raise ValueError(f"Yinelenen hareket kimliği: {eid}")
                seen_keys.add((ch_name.casefold(), eid))
                when = channel_profiles.parse_localized_date(values["event_date"], date_fmt)
                cur = core.currency(values["currency"])
                oid = finance.code(values["order_id"], "Sipariş ID", required=False) or None
                pid = finance.code(values["payout_id"], "Ödeme ID", required=False) or None
                kind_val = values["kind"].strip().upper()
                if kind_val not in finance.EVENT_TYPES:
                    raise ValueError(f"Bilinmeyen hareket türü: '{values['kind']}'. Sözlük kuralıyla eşleştirin.")
                amt = channel_profiles.parse_localized_amount(
                    values["amount"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep, allow_signed=True
                )
                if kind_val == "SALE_CREDIT" and amt <= 0:
                    raise ValueError("Satış alacağı pozitif olmalı.")
                if kind_val in finance.NEGATIVE_TYPES and amt >= 0:
                    raise ValueError("Kesinti veya iade tutarı negatif olmalı.")
                if kind_val in ("SALE_CREDIT", "REFUND") and not oid:
                    raise ValueError("Satış ve iade hareketi için sipariş kimliği gerekli.")
                accepted.append({
                    "row": row_num,
                    "channel": channels[channel_by_name[ch_name.casefold()]],
                    "params": (eid, when, cur, oid, pid, kind_val, amt),
                })

            elif target_kind == "finance_payouts":
                ch_name = values["channel"] or (channels[cid] if cid else "")
                ch_name = core.clean(ch_name, "Kanal", limit=80)
                if ch_name.casefold() not in channel_by_name:
                    raise ValueError(f"Kanal bulunamadı: {ch_name}")
                pid = finance.code(values["payout_id"], "Ödeme ID")
                if (ch_name.casefold(), pid) in seen_keys:
                    raise ValueError(f"Yinelenen ödeme kimliği: {pid}")
                seen_keys.add((ch_name.casefold(), pid))
                when = channel_profiles.parse_localized_date(values["paid_date"], date_fmt)
                cur = core.currency(values["currency"])
                amt = channel_profiles.parse_localized_amount(
                    values["amount"], currency_code=cur, decimal_sep=dec_sep, thousands_sep=thou_sep
                )
                accepted.append({
                    "row": row_num,
                    "channel": channels[channel_by_name[ch_name.casefold()]],
                    "params": (pid, when, cur, amt),
                })
        except ValueError as exc:
            row_err = str(exc)
            errors.append({"row": row_num, "message": row_err, "raw_cells": {k: v["text"] for k, v in cells.items()}})

    state_digest = ""
    if target_kind == "products":
        with core.connect(path) as db:
            state_digest = _snapshot_products_digest(db, [r["sku"] for r in accepted], cid)

    return {
        "target_kind": target_kind,
        "channel_id": cid,
        "file_format": parsed["file_format"],
        "sheets": parsed["sheets"],
        "selected_sheet": parsed["selected_sheet"],
        "headers": headers,
        "total_rows": len(rows),
        "accepted_count": len(accepted),
        "error_count": len(errors),
        "errors": errors,
        "diffs": diffs,
        "sample_accepted": accepted[:25],
        "accepted": accepted,
        "state_digest": state_digest,
        "atomic_ready": len(accepted) > 0 and len(errors) == 0,
    }


def create_session(path, filename, data, *, target_kind="products", channel_id=None, options=None):
    """Create a bounded staged wizard session for multi-step file mapping."""
    if target_kind not in TARGET_SCHEMAS:
        raise ValueError("Desteklenmeyen aktarım hedefi.")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Dosya boş veya 5 MB sınırını aşıyor.")
    ext = Path(filename).suffix.lower()
    if ext not in (".csv", ".tsv", ".xlsx", ".json"):
        raise ValueError("Yalnız .csv, .tsv, .xlsx veya .json kabul edilir.")
    init(path)
    product_studio.init(path)
    finance.init(path)
    opts = dict(options or {})
    if ext == ".tsv" and "delimiter" not in opts:
        opts["delimiter"] = "\t"
    # Validate readability immediately without mutating catalog/finance.
    inspected = load_tabular(filename, data, opts)
    cid = core.count(channel_id) if channel_id is not None and str(channel_id).strip() else None
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if cid is not None and not db.execute("SELECT 1 FROM channels WHERE id=?", (cid,)).fetchone():
            raise ValueError("Kanal bulunamadı.")
        sid = db.execute(
            """INSERT INTO wizard_sessions(filename, file_bytes, target_kind, channel_id, options_json, mapping_json, status)
               VALUES(?, ?, ?, ?, ?, ?, 'UPLOADED')""",
            (Path(filename).name[:200], bytes(data), target_kind, cid, json.dumps(opts), json.dumps({})),
        ).lastrowid
        # Keep bounded number of recent sessions.
        db.execute(
            "DELETE FROM wizard_sessions WHERE id NOT IN (SELECT id FROM wizard_sessions ORDER BY id DESC LIMIT ?)",
            (MAX_SESSIONS,),
        )
    return sid, inspected


def get_session(path, session_id):
    """Fetch a wizard session and its parsed headers/preview."""
    sid = core.count(session_id)
    init(path)
    with core.connect(path) as db:
        row = db.execute("SELECT * FROM wizard_sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            raise ValueError("Sihirbaz oturumu bulunamadı.")
        item = dict(row)
    options = json.loads(item["options_json"])
    mapping = json.loads(item["mapping_json"])
    overrides = json.loads(item["overrides_json"])
    preview = json.loads(item["preview_json"]) if item["preview_json"] else None
    tabular = load_tabular(item["filename"], bytes(item["file_bytes"]), options)
    return {
        "id": item["id"],
        "filename": item["filename"],
        "target_kind": item["target_kind"],
        "channel_id": item["channel_id"],
        "options": options,
        "mapping": mapping,
        "overrides": overrides,
        "preview": preview,
        "preview_digest": item["preview_digest"],
        "status": item["status"],
        "tabular": tabular,
    }


def update_session_preview(path, session_id, *, target_kind=None, channel_id=None, options=None, mapping=None, overrides=None):
    """Update wizard mapping/options/row overrides and build a fresh atomic preview."""
    sid = core.count(session_id)
    sess = get_session(path, sid)
    if sess["status"] == "COMMITTED":
        raise ValueError("Bu sihirbaz oturumu zaten onaylanıp aktarıldı; yeni oturum açın.")
    tk = target_kind or sess["target_kind"]
    cid = channel_id if channel_id is not None else sess["channel_id"]
    opts = dict(sess["options"])
    if options:
        opts.update(options)
    mp = mapping if mapping is not None else sess["mapping"]
    ov = dict(sess["overrides"])
    if overrides:
        ov.update(overrides)
    with core.connect(path) as db:
        raw_bytes = db.execute("SELECT file_bytes FROM wizard_sessions WHERE id=?", (sid,)).fetchone()["file_bytes"]
    prev = preview_mapping(
        path, sess["filename"], bytes(raw_bytes),
        target_kind=tk, channel_id=cid, options=opts, mapping=mp, overrides=ov,
    )
    # Persist preview summary (without logging raw file bytes or PII).
    summary = {k: v for k, v in prev.items() if k != "accepted"}
    digest_payload = json.dumps(
        {"tk": tk, "cid": cid, "opts": opts, "mp": mp, "ov": ov, "sd": prev["state_digest"]},
        ensure_ascii=False, sort_keys=True,
    )
    preview_digest = hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """UPDATE wizard_sessions
               SET target_kind=?, channel_id=?, options_json=?, mapping_json=?, overrides_json=?,
                   preview_json=?, preview_digest=?, status='PREVIEWED'
               WHERE id=?""",
            (
                tk, core.count(cid) if cid is not None and str(cid).strip() else None,
                json.dumps(opts, ensure_ascii=False), json.dumps(mp, ensure_ascii=False),
                json.dumps(ov, ensure_ascii=False), json.dumps(summary, ensure_ascii=False),
                preview_digest, sid,
            ),
        )
    return prev


def commit_session(path, session_id, *, confirm_update=False):
    """Atomically apply a clean, validated wizard preview to local catalog or finance tables."""
    sid = core.count(session_id)
    sess = get_session(path, sid)
    if sess["status"] != "PREVIEWED" or not sess["preview"]:
        raise ValueError("Aktarım öncesi önizleme zorunludur.")
    with core.connect(path) as db:
        raw_bytes = db.execute("SELECT file_bytes FROM wizard_sessions WHERE id=?", (sid,)).fetchone()["file_bytes"]
    fresh = preview_mapping(
        path, sess["filename"], bytes(raw_bytes),
        target_kind=sess["target_kind"], channel_id=sess["channel_id"],
        options=sess["options"], mapping=sess["mapping"], overrides=sess["overrides"],
    )
    if fresh["error_count"] > 0 or not fresh["accepted"]:
        raise ValueError("Hatalı veya boş satırlar varken aktarım yapılamaz (atomik koruma).")
    if sess["preview"].get("state_digest") != fresh["state_digest"]:
        raise ValueError("Veriler önizlemeden sonra değişmiş; lütfen yeniden önizleme alın.")
    if fresh["diffs"] and not confirm_update:
        raise ValueError("Mevcut ürün güncellemeleri için eski/yeni fark onayını işaretleyin.")

    product_studio.init(path)
    finance.init(path)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if sess["target_kind"] == "products":
            current_digest = _snapshot_products_digest(db, [r["sku"] for r in fresh["accepted"]], sess["channel_id"])
            if current_digest != fresh["state_digest"]:
                raise ValueError("Eşzamanlı değişiklik algılandı; hiçbir kayıt değiştirilmedi. Yeniden önizleyin.")
            inserted, updated = 0, 0
            for r in fresh["accepted"]:
                db.execute(
                    """INSERT INTO products(sku, name, barcode, currency, cost, stock)
                       VALUES(?, ?, ?, ?, ?, ?)
                       ON CONFLICT(sku) DO UPDATE SET
                       name=excluded.name, barcode=excluded.barcode, currency=excluded.currency,
                       cost=excluded.cost, stock=excluded.stock""",
                    (r["sku"], r["name"], r["barcode"], r["currency"], r["cost"], r["stock"]),
                )
                if r["brand"] or r["category"] or r["description"] or r["attributes"]:
                    existing_sp = db.execute(
                        "SELECT brand, category, description, attributes FROM studio_profiles WHERE sku=?",
                        (r["sku"],),
                    ).fetchone()
                    merged_attrs = json.loads(existing_sp["attributes"]) if existing_sp else {}
                    merged_attrs.update(r["attributes"])
                    db.execute(
                        """INSERT INTO studio_profiles(sku, brand, category, description, attributes)
                           VALUES(?, ?, ?, ?, ?)
                           ON CONFLICT(sku) DO UPDATE SET
                           brand=excluded.brand, category=excluded.category,
                           description=excluded.description, attributes=excluded.attributes""",
                        (
                            r["sku"],
                            r["brand"] or (existing_sp["brand"] if existing_sp else ""),
                            r["category"] or (existing_sp["category"] if existing_sp else ""),
                            r["description"] or (existing_sp["description"] if existing_sp else ""),
                            json.dumps(merged_attrs, ensure_ascii=False),
                        ),
                    )
                if r["offer"]:
                    o = r["offer"]
                    db.execute(
                        """INSERT INTO offers(sku, channel_id, channel_sku, price, discount, commission, shipping, other)
                           VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(sku, channel_id) DO UPDATE SET
                           channel_sku=excluded.channel_sku, price=excluded.price, discount=excluded.discount,
                           commission=excluded.commission, shipping=excluded.shipping, other=excluded.other""",
                        (
                            r["sku"], o["channel_id"], o["channel_sku"], o["price"],
                            o["discount"], o["commission"], o["shipping"], o["other"],
                        ),
                    )
                if r["action"] == "update":
                    updated += 1
                else:
                    inserted += 1
            result = {"target_kind": "products", "inserted": inserted, "updated": updated, "repeated": 0}
        else:
            fin_kind = sess["target_kind"].split("_", 1)[1]
            rows = [(r["channel"], r["params"]) for r in fresh["accepted"]]
            added, repeated = finance._write(db, "local", fin_kind, rows)
            result = {"target_kind": sess["target_kind"], "inserted": added, "updated": 0, "repeated": repeated}

        # The committed business rows are now durable; discard the staged source file,
        # mapping, preview and other transient import metadata in the same transaction.
        db.execute("DELETE FROM wizard_sessions WHERE id=?", (sid,))
    return result
