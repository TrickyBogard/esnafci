"""Safe upload template export (CSV/TSV/JSON/XLSX preservation) and deterministic image manifests."""
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

import channel_profiles
import core
import imports
import product_studio

MAX_TEMPLATE_BYTES = imports.MAX_BYTES
MAX_EXPORT_ROWS = imports.MAX_ROWS

_FORMULA_PREFIXES = ("=", "+", "@", "\t", "\r", "\n")
_FORBIDDEN_TEMPLATE_PATHS = (
    "xl/vbaproject.bin",
    "xl/embeddings/",
    "xl/activex/",
    "xl/controlproperties/",
    "xl/externallinks/",
    "xl/connections.xml",
    "xl/querytables/",
    "xl/pivottables/",
    "xl/slicers/",
    "xl/drawings/",
    "xl/charts/",
)

EXPORT_SOURCES = (
    "sku",
    "channel_sku",
    "name",
    "barcode",
    "brand",
    "category",
    "description",
    "variant_id",
    "currency",
    "cost",
    "stock",
    "price",
    "discount",
    "commission",
    "shipping",
    "other",
    "contribution",
    "image_url",
    "image_file",
)

NUMERIC_SOURCES = frozenset({
    "cost", "stock", "price", "discount", "commission", "shipping", "other", "contribution",
})
ID_TEXT_SOURCES = frozenset({"sku", "channel_sku", "barcode", "variant_id"})

SCHEMA = """
CREATE TABLE IF NOT EXISTS export_templates(
    id INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    filename TEXT NOT NULL,
    template_bytes BLOB NOT NULL,
    sheets_json TEXT NOT NULL,
    headers_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


def init(path):
    """Initialize export_templates table."""
    with core.connect(path) as db:
        db.executescript(SCHEMA)


def _safe_filename_stem(sku):
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", str(sku)).strip("_-") or "item"
    digest = hashlib.sha256(str(sku).encode("utf-8")).hexdigest()[:8]
    return f"{cleaned[:40]}-{digest}"


def _check_text_safety(value, *, label, is_numeric=False):
    text = "" if value is None else str(value)
    if "\x00" in text or any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise ValueError(f"{label}: geçersiz kontrol/Unicode karakteri.")
    if not is_numeric and text:
        if text[0] in _FORMULA_PREFIXES or text[0] == "-":
            raise ValueError(
                f"{label}: '{text[0]}' ile başlayan metin formül enjeksiyonu riski nedeniyle reddedildi (kimlikler sessizce değiştirilmez)."
            )
    return text


def inspect_xlsx_template(data, *, sheet_name="", header_row=1):
    """Strictly validate an uploaded XLSX template and extract sheets + header row columns."""
    if not data or len(data) > MAX_TEMPLATE_BYTES:
        raise ValueError("Şablon dosyası boş veya 5 MB sınırını aşıyor.")
    openpyxl = imports._safe_xlsx_backend()
    from defusedxml import ElementTree as SafeET
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > 1500 or sum(x.file_size for x in infos) > imports.MAX_UNCOMPRESSED:
                raise ValueError("Excel şablonu güvenli açma sınırını aşıyor.")
            if any(x.flag_bits & 1 for x in infos):
                raise ValueError("Şifreli Excel şablonu desteklenmiyor.")
            merged_cells = 0
            for info in infos:
                low = info.filename.lower()
                if low.startswith("xl/worksheets/") and low.endswith(".xml"):
                    sheet_xml = SafeET.fromstring(archive.read(info))
                    for elem in sheet_xml.iter():
                        tag = elem.tag.rsplit("}", 1)[-1]
                        if tag == "f" or (tag == "c" and elem.attrib.get("t") == "e"):
                            raise ValueError("Şablon formül veya hata hücresi içeriyor; reddedildi.")
                        if tag == "mergeCell":
                            from openpyxl.utils.cell import range_boundaries
                            min_c, min_r, max_c, max_r = range_boundaries(elem.attrib["ref"])
                            merged_cells += (max_c-min_c+1)*(max_r-min_r+1)
                            if merged_cells > 100_000:
                                raise ValueError("Excel şablonu birleştirilmiş hücre sınırını aşıyor.")
                if any(low == f or low.startswith(f) for f in _FORBIDDEN_TEMPLATE_PATHS) or low.endswith(".bin"):
                    raise ValueError(
                        f"Güvenilmeyen veya korunamayan şablon yapısı reddedildi: {info.filename} (makro, gömülü nesne, harici bağlantı, çizim/pivot)."
                    )
                if low.endswith(".rels"):
                    rel_xml = archive.read(info.filename)
                    root = SafeET.fromstring(rel_xml)
                    for elem in root.iter():
                        if elem.attrib.get("TargetMode", "").lower() == "external":
                            raise ValueError(f"Harici bağlantı içeren şablon reddedildi: {info.filename}")
                        target = elem.attrib.get("Target", "")
                        if target.lower().startswith(("http://", "https://", "file://", "ftp://")):
                            raise ValueError(f"Harici hedef içeren şablon reddedildi: {info.filename}")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Excel şablonu güvenli XML/ZIP denetiminden geçemedi.") from exc

    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=False, data_only=False, keep_links=False)
    except Exception as exc:
        raise ValueError("Excel şablonu açılamadı.") from exc

    try:
        if getattr(book, "vba_archive", None) is not None:
            raise ValueError("Makro içeren Excel şablonu reddedildi.")
        sheets = list(book.sheetnames)
        if not sheets:
            raise ValueError("Excel şablonunda çalışma sayfası yok.")
        # Scan all sheets for formulas or error cells fail-closed.
        for sname in sheets:
            ws = book[sname]
            if getattr(ws, "_images", None) or getattr(ws, "_charts", None):
                raise ValueError(f"Sayfa '{sname}': görsel/grafik katmanları güvenli şablon dışa aktarımında desteklenmiyor.")
            # The pinned openpyxl 3.1.5 stores existing sparse cells in _cells.
            # Iterating a fixed rectangle misses formulas outside it and creates blank cells.
            for cell in ws._cells.values():
                if cell.data_type in ("f", "e") or (isinstance(cell.value, str) and cell.value.startswith("=")):
                    raise ValueError(f"Şablon sayfası '{sname}' satır {cell.row}: formül veya hata hücresi reddedildi.")

        chosen = sheet_name.strip() if sheet_name else sheets[0]
        if chosen not in sheets:
            raise ValueError(f"Çalışma sayfası bulunamadı: {chosen}")
        target_ws = book[chosen]
        if not 1 <= int(header_row) <= 50:
            raise ValueError("Başlık satırı 1–50 arası olmalı.")
        hdr_cells = list(target_ws.iter_rows(min_row=int(header_row), max_row=int(header_row), values_only=True))
        headers = []
        if hdr_cells:
            for idx, val in enumerate(hdr_cells[0]):
                txt = "" if val is None else str(val).strip()
                if txt:
                    headers.append({"col_index": idx + 1, "name": txt})
        return {
            "sheets": sheets,
            "selected_sheet": chosen,
            "headers": headers,
        }
    finally:
        book.close()


def save_template(path, channel_id, filename, data, *, sheet_name="", header_row=1):
    """Store a validated read-only XLSX template for a channel without overwriting originals."""
    cid = core.count(channel_id)
    if Path(filename).suffix.lower() != ".xlsx":
        raise ValueError("Yalnız .xlsx şablon dosyası yüklenebilir.")
    info = inspect_xlsx_template(data, sheet_name=sheet_name, header_row=header_row)
    init(path)
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM channels WHERE id=?", (cid,)).fetchone():
            raise ValueError("Kanal bulunamadı.")
        tid = db.execute(
            """INSERT INTO export_templates(channel_id, filename, template_bytes, sheets_json, headers_json)
               VALUES(?, ?, ?, ?, ?)""",
            (
                cid,
                Path(filename).name[:200],
                bytes(data),
                json.dumps(info["sheets"], ensure_ascii=False),
                json.dumps(info["headers"], ensure_ascii=False),
            ),
        ).lastrowid
    return tid, info


def list_templates(path, channel_id=None):
    """List saved XLSX templates without returning raw blobs."""
    init(path)
    with core.connect(path) as db:
        if channel_id is not None and str(channel_id).strip():
            rows = db.execute(
                "SELECT id, channel_id, filename, sheets_json, headers_json, created_at FROM export_templates WHERE channel_id=? ORDER BY id DESC",
                (core.count(channel_id),),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT id, channel_id, filename, sheets_json, headers_json, created_at FROM export_templates ORDER BY id DESC LIMIT 50"
            ).fetchall()
    return [
        {
            "id": r["id"],
            "channel_id": r["channel_id"],
            "filename": r["filename"],
            "sheets": json.loads(r["sheets_json"]),
            "headers": json.loads(r["headers_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def collect_image_manifest(path, skus=None, *, image_url_prefix=""):
    """Collect deterministic image filenames and SKU manifest from product_studio."""
    product_studio.init(path)
    prefix = ""
    if image_url_prefix and str(image_url_prefix).strip():
        prefix, _ = channel_profiles.validate_panel_url(image_url_prefix, "user_defined")
        prefix = prefix.rstrip("/")
    with core.connect(path) as db:
        products = [dict(r) for r in db.execute("SELECT sku, name FROM products ORDER BY sku")]
        if skus:
            wanted = set(skus)
            products = [p for p in products if p["sku"] in wanted]
        items = []
        total_bytes = 0
        for p in products:
            stem = _safe_filename_stem(p["sku"])
            imgs = db.execute(
                "SELECT id, original, original_mime, width, height, prepared, prepared_mime, prepared_width, prepared_height FROM studio_images WHERE sku=? ORDER BY id",
                (p["sku"],),
            ).fetchall()
            sku_files = []
            for idx, r in enumerate(imgs, 1):
                blob = r["prepared"] if r["prepared"] is not None else r["original"]
                mime = r["prepared_mime"] if r["prepared"] is not None else r["original_mime"]
                w = r["prepared_width"] if r["prepared"] is not None else r["width"]
                h = r["prepared_height"] if r["prepared_height"] is not None else r["height"]
                ext = "png" if mime == "image/png" else "jpg"
                fname = f"images/{stem}-{idx:02d}.{ext}"
                data = bytes(blob)
                total_bytes += len(data)
                if total_bytes > 40 * 1024 * 1024:
                    raise ValueError("Görsel dışa aktarım paketi 40 MB sınırını aşıyor; daha az ürün seçin.")
                sha = hashlib.sha256(data).hexdigest()
                url = f"{prefix}/{fname}" if prefix else ""
                sku_files.append({
                    "sku": p["sku"],
                    "file": fname,
                    "prepared": r["prepared"] is not None,
                    "mime": mime,
                    "width": w,
                    "height": h,
                    "sha256": sha,
                    "url": url,
                    "bytes": data,
                })
            items.append({"sku": p["sku"], "files": sku_files})
    return items


def export_images_zip(path, skus=None, *, image_url_prefix=""):
    """Build deterministic ZIP with exported images + SKU->file manifest JSON & CSV."""
    manifest_items = collect_image_manifest(path, skus=skus, image_url_prefix=image_url_prefix)
    out = io.BytesIO()
    json_manifest = {
        "format": "commerce-hub-image-manifest-v1",
        "draft_only": True,
        "remote_upload_performed": False,
        "items": [],
    }
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf, delimiter=",", lineterminator="\n")
    writer.writerow(["sku", "file", "prepared", "mime", "width", "height", "sha256", "url"])
    with ZipFile(out, "w") as z:
        for group in manifest_items:
            group_files = []
            for f in group["files"]:
                z.writestr(f["file"], f["bytes"])
                row_meta = {k: v for k, v in f.items() if k != "bytes"}
                group_files.append(row_meta)
                writer.writerow([
                    f["sku"], f["file"], "true" if f["prepared"] else "false",
                    f["mime"], f["width"], f["height"], f["sha256"], f["url"],
                ])
            json_manifest["items"].append({"sku": group["sku"], "files": group_files})
        z.writestr("manifest.json", json.dumps(json_manifest, ensure_ascii=False, indent=2) + "\n")
        z.writestr("manifest.csv", csv_buf.getvalue().encode("utf-8"))
    return out.getvalue(), json_manifest


def build_export_rows(path, channel_id, *, skus=None, template_spec=None, image_url_prefix=""):
    """Resolve canonical products + offers + studio profiles + image manifest and validate rules."""
    cid = core.count(channel_id)
    prof_info = channel_profiles.get_profile(path, cid)
    profile = prof_info["profile"]
    spec = dict(profile["export_templates"].get("default") or {})
    if template_spec:
        spec.update(template_spec)
    prefix = image_url_prefix or spec.get("image_url_prefix", "")
    if prefix:
        prefix, _ = channel_profiles.validate_panel_url(prefix, "user_defined")

    product_studio.init(path)
    with core.connect(path) as db:
        ch = db.execute("SELECT id, name FROM channels WHERE id=?", (cid,)).fetchone()
        if not ch:
            raise ValueError("Kanal bulunamadı.")
        all_products = [dict(r) for r in db.execute("SELECT * FROM products ORDER BY sku")]
        if skus:
            wanted = set(skus)
            products = [p for p in all_products if p["sku"] in wanted]
            if len(products) != len(wanted):
                raise ValueError("Seçilen SKU'lardan bazıları katalogda bulunamadı.")
        else:
            products = all_products
        if not products:
            raise ValueError("Dışa aktarılacak ürün yok.")
        if len(products) > MAX_EXPORT_ROWS:
            raise ValueError(f"En fazla {MAX_EXPORT_ROWS} ürün dışa aktarılabilir.")
        offers = {
            r["sku"]: dict(r)
            for r in db.execute("SELECT * FROM offers WHERE channel_id=?", (cid,))
        }
        studio_rows = {
            r["sku"]: dict(r)
            for r in db.execute("SELECT * FROM studio_profiles")
        }

    images_by_sku = {
        item["sku"]: item["files"]
        for item in collect_image_manifest(path, [p["sku"] for p in products], image_url_prefix=prefix)
    }

    req_fields = set(spec.get("required_fields", []))
    max_lengths = spec.get("max_lengths", {})
    require_image_url = bool(spec.get("require_image_url", False))

    columns = spec.get("columns") or [
        {"target": "sku", "source": "sku", "constant": ""},
        {"target": "channel_sku", "source": "channel_sku", "constant": ""},
        {"target": "name", "source": "name", "constant": ""},
        {"target": "barcode", "source": "barcode", "constant": ""},
        {"target": "currency", "source": "currency", "constant": ""},
        {"target": "price", "source": "price", "constant": ""},
        {"target": "stock", "source": "stock", "constant": ""},
    ]

    prepared_rows = []
    warnings = []
    blockers = []

    for p in products:
        sku = p["sku"]
        cur = p["currency"]
        channel_profiles.currency_precision(cur)
        off = offers.get(sku)
        sp = studio_rows.get(sku, {})
        attrs = json.loads(sp["attributes"]) if sp.get("attributes") else {}
        files = images_by_sku.get(sku, [])
        first_file = files[0]["file"] if files else ""
        first_url = "|".join(f["url"] for f in files if f["url"])

        if off:
            contrib = core.contribution(
                p["cost"], off["price"], off["discount"], off["commission"], off["shipping"], off["other"]
            )
            if contrib < 0:
                warnings.append(f"{sku}: Tahmini birim katkı negatif ({core.format_amount(contrib)} {cur}).")
        else:
            contrib = None
            warnings.append(f"{sku}: {ch['name']} için kanal fiyat kaydı yok.")
        if p["stock"] == 0:
            warnings.append(f"{sku}: Fiziksel stok 0.")
        if require_image_url and not first_url:
            blockers.append(f"{sku}: Görsel URL zorunlu; görsel ekleyin ve kendi HTTPS URL önekini girin.")

        values = {
            "sku": sku,
            "channel_sku": (off["channel_sku"] or "") if off else "",
            "name": p["name"],
            "barcode": p["barcode"] or "",
            "brand": sp.get("brand", ""),
            "category": sp.get("category", ""),
            "description": sp.get("description", ""),
            "variant_id": attrs.get("variant_id", ""),
            "currency": cur,
            "cost": p["cost"],
            "stock": p["stock"],
            "price": off["price"] if off else None,
            "discount": off["discount"] if off else None,
            "commission": off["commission"] if off else None,
            "shipping": off["shipping"] if off else None,
            "other": off["other"] if off else None,
            "contribution": contrib,
            "image_url": first_url,
            "image_file": first_file,
        }
        for req in req_fields:
            v = values.get(req)
            if v is None or str(v).strip() == "":
                blockers.append(f"{sku}: Zorunlu alan eksik ({req}).")
        for fld, limit in max_lengths.items():
            v = values.get(fld)
            if v is not None and len(str(v)) > int(limit):
                blockers.append(f"{sku}: '{fld}' alanı {limit} karakter sınırını aşıyor ({len(str(v))}).")

        prepared_rows.append({"sku": sku, "currency": cur, "values": values})

    return {
        "channel": dict(ch),
        "profile": profile,
        "columns": columns,
        "rows": prepared_rows,
        "warnings": warnings,
        "blockers": blockers,
        "draft_only": True,
        "draft_notice": "Bu dosya yalnızca yerel yükleme taslağıdır; gerçek pazaryerine gönderilmemiştir.",
    }


def _format_cell_for_text(src, raw_val, *, currency_code, decimal_sep, thousands_sep):
    if raw_val is None:
        return ""
    if src == "stock":
        return str(int(raw_val))
    if src in NUMERIC_SOURCES:
        return channel_profiles.format_localized_amount(
            int(raw_val), currency_code=currency_code, decimal_sep=decimal_sep, thousands_sep=thousands_sep
        )
    return _check_text_safety(raw_val, label=src, is_numeric=False)


def _format_cell_for_xlsx(src, raw_val, *, currency_code):
    if raw_val is None:
        return "", "@"
    if src == "stock":
        return int(raw_val), "0"
    if src in NUMERIC_SOURCES:
        prec = channel_profiles.currency_precision(currency_code)
        cents = int(raw_val)
        if prec == 0:
            if cents % 100 != 0:
                raise ValueError(f"{currency_code} sıfır ondalıklı para biriminde kesir yazılamaz.")
            return cents // 100, "0"
        return Decimal(cents) / Decimal(100), "0.00"
    txt = _check_text_safety(raw_val, label=src, is_numeric=False)
    return txt, "@"


def generate_export_file(
    path,
    channel_id,
    *,
    skus=None,
    output_format=None,
    encoding=None,
    delimiter=None,
    decimal_separator=None,
    thousands_separator=None,
    columns=None,
    template_id=None,
    sheet_name="",
    header_row=1,
    data_start_row=2,
    image_url_prefix="",
    strict_validation=True,
):
    """Generate a validated CSV, TSV, JSON, or XLSX upload draft file (never mutates templates)."""
    spec_override = {"columns": columns} if columns else None
    built = build_export_rows(
        path, channel_id, skus=skus, template_spec=spec_override, image_url_prefix=image_url_prefix
    )
    if strict_validation and built["blockers"]:
        raise ValueError("Dışa aktarım engellendi: " + " | ".join(built["blockers"][:5]))

    prof = built["profile"]
    fmt = (output_format or prof["file_format"]).lower()
    if fmt not in channel_profiles.FILE_FORMATS:
        raise ValueError("Desteklenmeyen dışa aktarım biçimi.")
    enc = encoding or prof["encoding"]
    if enc not in channel_profiles.ENCODINGS:
        raise ValueError("Desteklenmeyen karakter kodlaması.")
    delim = "\t" if fmt == "tsv" else (delimiter or prof["delimiter"])
    if delim not in channel_profiles.DELIMITERS:
        raise ValueError("Desteklenmeyen ayraç.")
    dec_sep = decimal_separator or prof["decimal_separator"]
    thou_sep = prof["thousands_separator"] if thousands_separator is None else thousands_separator
    cols = built["columns"]
    if not cols:
        raise ValueError("En az bir hedef sütun tanımlanmalı.")

    if fmt in ("csv", "tsv"):
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=delim, lineterminator="\n")
        headers = [_check_text_safety(c["target"], label="Başlık") for c in cols]
        writer.writerow(headers)
        for item in built["rows"]:
            row_out = []
            for c in cols:
                if c.get("constant") and not c.get("source"):
                    cell_txt = _check_text_safety(c["constant"], label=c["target"])
                else:
                    src = c["source"]
                    cell_txt = _format_cell_for_text(
                        src, item["values"].get(src),
                        currency_code=item["currency"], decimal_sep=dec_sep, thousands_sep=thou_sep,
                    )
                row_out.append(cell_txt)
            writer.writerow(row_out)
        text = buf.getvalue()
        try:
            payload = text.encode(enc, errors="strict")
        except UnicodeEncodeError as exc:
            raise ValueError(
                f"Seçilen '{enc}' kodlaması tüm karakterleri kayıpsız yazamıyor ({exc.object[exc.start:exc.end]!r}). UTF-8 seçin."
            ) from None
        ext = "tsv" if fmt == "tsv" else "csv"
        mime = "text/tab-separated-values; charset=" + enc if fmt == "tsv" else "text/csv; charset=" + enc
        return {
            "filename": f"{prof['channel_slug']}-upload-draft.{ext}",
            "mime": mime,
            "bytes": payload,
            "row_count": len(built["rows"]),
            "warnings": built["warnings"],
            "draft_notice": built["draft_notice"],
        }

    if fmt == "json":
        out_records = []
        for item in built["rows"]:
            rec = {}
            for c in cols:
                target = _check_text_safety(c["target"], label="Hedef alan")
                if c.get("constant") and not c.get("source"):
                    rec[target] = _check_text_safety(c["constant"], label=target)
                else:
                    src = c["source"]
                    val = item["values"].get(src)
                    if src == "stock":
                        rec[target] = int(val)
                    elif src in NUMERIC_SOURCES:
                        if val is None:
                            rec[target] = None
                        else:
                            rec[target] = _format_cell_for_text(
                                src, val, currency_code=item["currency"], decimal_sep=".", thousands_sep=""
                            )
                    else:
                        rec[target] = _check_text_safety(val, label=target)
            out_records.append(rec)
        payload = json.dumps(
            {
                "format": "commerce-hub-upload-draft-v1",
                "channel": built["channel"]["name"],
                "draft_only": True,
                "remote_submission": False,
                "items": out_records,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        return {
            "filename": f"{prof['channel_slug']}-upload-draft.json",
            "mime": "application/json; charset=utf-8",
            "bytes": payload,
            "row_count": len(built["rows"]),
            "warnings": built["warnings"],
            "draft_notice": built["draft_notice"],
        }

    # XLSX export: either into an uploaded safe template copy or a clean workbook.
    openpyxl = imports._safe_xlsx_backend()
    if template_id is not None and str(template_id).strip():
        init(path)
        tid = core.count(template_id)
        with core.connect(path) as db:
            trow = db.execute(
                "SELECT channel_id, template_bytes FROM export_templates WHERE id=?", (tid,)
            ).fetchone()
        if not trow:
            raise ValueError("Yükleme şablonu bulunamadı.")
        if trow["channel_id"] != built["channel"]["id"]:
            raise ValueError("Şablon seçili kanala ait değil.")
        tmpl_bytes = bytes(trow["template_bytes"])
        info = inspect_xlsx_template(tmpl_bytes, sheet_name=sheet_name, header_row=header_row)
        book = openpyxl.load_workbook(io.BytesIO(tmpl_bytes), read_only=False, data_only=False, keep_links=False)
        ws = book[info["selected_sheet"]]
        hdr_map = {h["name"]: h["col_index"] for h in info["headers"]}
        next_col = (max(hdr_map.values()) + 1) if hdr_map else 1
        col_indices = []
        for c in cols:
            tname = _check_text_safety(c["target"], label="Başlık")
            if tname in hdr_map:
                col_indices.append(hdr_map[tname])
            else:
                ws.cell(row=int(header_row), column=next_col, value=tname)
                col_indices.append(next_col)
                next_col += 1
        start_row = int(data_start_row)
    else:
        book = openpyxl.Workbook()
        ws = book.active
        ws.title = (sheet_name.strip() or "UploadDraft")[:31]
        col_indices = list(range(1, len(cols) + 1))
        for idx, c in zip(col_indices, cols):
            cell = ws.cell(row=1, column=idx, value=_check_text_safety(c["target"], label="Başlık"))
            cell.number_format = "@"
        start_row = 2

    if start_row <= int(header_row) and template_id is not None and str(template_id).strip():
        book.close()
        raise ValueError("Veri başlangıç satırı başlık satırından büyük olmalı.")

    try:
        for r_offset, item in enumerate(built["rows"]):
            row_num = start_row + r_offset
            for col_idx, c in zip(col_indices, cols):
                if c.get("constant") and not c.get("source"):
                    val = _check_text_safety(c["constant"], label=c["target"])
                    num_fmt = "@"
                else:
                    src = c["source"]
                    val, num_fmt = _format_cell_for_xlsx(src, item["values"].get(src), currency_code=item["currency"])
                cell = ws.cell(row=row_num, column=col_idx, value=val)
                if not cell.has_style or num_fmt == "@" or src in NUMERIC_SOURCES:
                    cell.number_format = num_fmt
        out = io.BytesIO()
        book.save(out)
        return {
            "filename": f"{prof['channel_slug']}-upload-draft.xlsx",
            "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "bytes": out.getvalue(),
            "row_count": len(built["rows"]),
            "warnings": built["warnings"],
            "draft_notice": built["draft_notice"],
        }
    finally:
        book.close()
