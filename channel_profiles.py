"""Declarative, versioned, code-free channel profiles and safe currency/locale parsing."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import urlsplit

import core
from marketplace.connections import (
    CONNECTION_METHODS,
    DEFAULT_REGISTRY,
    OFFICIAL_PANEL_HOSTS,
    SecurityBoundaryError,
    _slugify,
    reject_sensitive_fields,
    validate_method,
)

PROFILE_FORMAT = "commerce-hub-channel-profile-v1"
MAX_PROFILE_BYTES = 512 * 1024
MAX_JSON_DEPTH = 10
MAX_RULE_ENTRIES = 500

ZERO_DECIMAL_CURRENCIES = frozenset({
    "BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW",
    "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF",
})
THREE_DECIMAL_CURRENCIES = frozenset({
    "BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND",
})

ENCODINGS = (
    "utf-8",
    "utf-8-sig",
    "cp1254",
    "iso-8859-9",
    "cp1252",
    "iso-8859-1",
    "shift_jis",
)
DATE_FORMATS = (
    "YYYY-MM-DD",
    "DD.MM.YYYY",
    "DD/MM/YYYY",
    "MM/DD/YYYY",
    "YYYY/MM/DD",
)
_DATE_PATTERNS = {
    "YYYY-MM-DD": (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
    "DD.MM.YYYY": (r"\d{2}\.\d{2}\.\d{4}", "%d.%m.%Y"),
    "DD/MM/YYYY": (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y"),
    "MM/DD/YYYY": (r"\d{2}/\d{2}/\d{4}", "%m/%d/%Y"),
    "YYYY/MM/DD": (r"\d{4}/\d{2}/\d{2}", "%Y/%m/%d"),
}
FILE_FORMATS = ("csv", "tsv", "xlsx", "json")
DELIMITERS = (",", ";", "\t", "|")
DECIMAL_SEPARATORS = (".", ",")
THOUSANDS_SEPARATORS = ("", ",", ".", " ")
PRICE_DISPLAY_MODES = ("two_decimals", "zero_decimals")
CONNECTION_STATES = ("local_file", "prepared", "synthetic_example", "unverified")
PANEL_URL_SOURCES = ("none", "official", "user_defined")

_PATH_LIKE_RE = re.compile(
    r"(?:^|[ \t])(?:file://|[A-Za-z]:\\|\\\\|/(?:home|Users|etc|var|tmp|opt|usr|root)/)",
    re.IGNORECASE,
)
_EXEC_KEY_NAMES = frozenset({
    "eval", "exec", "script", "code", "command", "cmd", "shell", "python",
    "javascript", "js", "expr", "expression", "lambda", "webhook", "callback_url",
})

SCHEMA = """
CREATE TABLE IF NOT EXISTS channel_profiles(
    channel_id INTEGER PRIMARY KEY REFERENCES channels(id),
    profile_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


def init(path):
    """Initialize channel_profiles table."""
    with core.connect(path) as db:
        db.executescript(SCHEMA)


def currency_precision(code):
    """Return supported decimal places (0 or 2) or reject unsupported 3-decimal currencies."""
    cur = core.currency(code)
    if cur in THREE_DECIMAL_CURRENCIES:
        raise ValueError(
            f"{cur}: 3 ondalık basamaklı para birimi bu sürümde desteklenmiyor (yüzdelik saklama sınırı); sessiz yuvarlama yapılmaz."
        )
    if cur in ZERO_DECIMAL_CURRENCIES:
        return 0
    return 2


def parse_localized_amount(
    value,
    *,
    currency_code="TRY",
    decimal_sep=".",
    thousands_sep="",
    allow_signed=False,
):
    """Parse an amount under explicit separators and currency precision without silent rounding."""
    precision = currency_precision(currency_code)
    if decimal_sep not in DECIMAL_SEPARATORS:
        raise ValueError("Geçersiz ondalık ayraç.")
    if thousands_sep not in THOUSANDS_SEPARATORS or thousands_sep == decimal_sep:
        raise ValueError("Geçersiz binlik ayraç.")
    raw = str(value).strip()
    if not raw:
        raise ValueError("Tutar boş olamaz.")
    sign = 1
    if raw[0] in ("+", "-"):
        if not allow_signed:
            raise ValueError("Negatif veya işaretli tutar kabul edilmez.")
        sign = -1 if raw[0] == "-" else 1
        raw = raw[1:].strip()
    if not raw or any(c.isspace() for c in raw) and thousands_sep != " ":
        raise ValueError("Geçersiz tutar biçimi.")
    # Reject scientific notation or unexpected characters
    allowed_chars = set("0123456789" + decimal_sep + thousands_sep)
    if any(ch not in allowed_chars for ch in raw):
        raise ValueError("Tutarda geçersiz karakter var.")
    if raw.count(decimal_sep) > 1:
        raise ValueError("Belirsiz ondalık ayraç sayısı.")
    if decimal_sep in raw:
        int_part, frac_part = raw.split(decimal_sep, 1)
    else:
        int_part, frac_part = raw, ""
    if not int_part:
        raise ValueError("Ondalık öncesinde rakam olmalı.")
    if thousands_sep:
        if thousands_sep in frac_part:
            raise ValueError("Ondalık kısımda binlik ayraç kullanılamaz.")
        if thousands_sep in int_part:
            groups = int_part.split(thousands_sep)
            if not (1 <= len(groups[0]) <= 3 and groups[0].isdigit()) or any(
                len(g) != 3 or not g.isdigit() for g in groups[1:]
            ):
                raise ValueError("Binlik gruplama belirsiz veya hatalı.")
            int_part = "".join(groups)
        elif not int_part.isdigit():
            raise ValueError("Tam kısımda geçersiz rakam.")
    else:
        if not int_part.isdigit():
            raise ValueError("Tam kısımda geçersiz ayraç veya karakter.")
    if len(int_part) > 10:
        raise ValueError("Tutar basamak sınırı aşıldı.")
    if frac_part:
        if not frac_part.isdigit():
            raise ValueError("Ondalık kısımda geçersiz karakter.")
        if precision == 0:
            if any(ch != "0" for ch in frac_part):
                raise ValueError(
                    f"{currency_code} sıfır ondalıklı para birimidir; küsuratlı değer yuvarlanmadan reddedildi."
                )
            frac_part = ""
        elif len(frac_part) > 2:
            raise ValueError("İki ondalık basamağı aşan tutarlar sessiz yuvarlanmaz; en fazla 2 basamak girin.")
    normalized = f"{int_part}.{frac_part}" if frac_part else int_part
    try:
        cents = int(Decimal(normalized) * 100)
    except (InvalidOperation, OverflowError):
        raise ValueError("Geçersiz tutar.") from None
    if cents > core.MAX_AMOUNT:
        raise ValueError("Tutar sınırı aşıldı.")
    return sign * cents


def format_localized_amount(cents, *, currency_code="TRY", decimal_sep=".", thousands_sep=""):
    """Format integer hundredths explicitly according to currency precision and separators."""
    if type(cents) is not int:
        raise TypeError("integer cents required")
    precision = currency_precision(currency_code)
    if decimal_sep not in DECIMAL_SEPARATORS:
        raise ValueError("Geçersiz ondalık ayraç.")
    if thousands_sep not in THOUSANDS_SEPARATORS or thousands_sep == decimal_sep:
        raise ValueError("Geçersiz binlik ayraç.")
    sign = "-" if cents < 0 else ""
    value = abs(cents)
    whole = value // 100
    frac = value % 100
    if precision == 0 and frac != 0:
        raise ValueError(f"{currency_code} için sıfır basamak dışı kuruş/kesir değeri kayıpsız yazılamaz.")
    whole_str = str(whole)
    if thousands_sep:
        parts = []
        while whole_str:
            parts.append(whole_str[-3:])
            whole_str = whole_str[:-3]
        whole_str = thousands_sep.join(reversed(parts))
    if precision == 0:
        return f"{sign}{whole_str}"
    return f"{sign}{whole_str}{decimal_sep}{frac:02d}"


def parse_localized_date(value, date_format):
    """Parse a date strictly matching the user-selected format into ISO YYYY-MM-DD."""
    if date_format not in _DATE_PATTERNS:
        raise ValueError("Desteklenmeyen tarih biçimi.")
    raw = str(value).strip()
    pattern, fmt = _DATE_PATTERNS[date_format]
    if not re.fullmatch(pattern, raw):
        raise ValueError(f"Tarih '{date_format}' biçiminde olmalı.")
    try:
        parsed = datetime.strptime(raw, fmt).date()
    except ValueError:
        raise ValueError(f"Geçersiz takvim tarihi ({date_format}).") from None
    return parsed.isoformat()


def _check_json_depth(node, depth=0):
    if depth > MAX_JSON_DEPTH:
        raise ValueError("JSON iç içe geçme derinliği sınırını aşıyor.")
    if isinstance(node, dict):
        if len(node) > 1000:
            raise ValueError("JSON nesnesi alan sınırı aşıldı.")
        for k, v in node.items():
            norm_k = re.sub(r"[^a-z0-9_]+", "_", str(k).strip().lower()).strip("_")
            if norm_k in _EXEC_KEY_NAMES:
                raise SecurityBoundaryError(f"Güvenilmeyen çalıştırılabilir/komut alanı reddedildi: {k}")
            if isinstance(v, str) and _PATH_LIKE_RE.search(v):
                raise SecurityBoundaryError("Profil içinde yerel dosya yolu veya file:// adresi bulunamaz.")
            _check_json_depth(v, depth + 1)
    elif isinstance(node, list):
        if len(node) > 5000:
            raise ValueError("JSON liste sınırı aşıldı.")
        for item in node:
            _check_json_depth(item, depth + 1)
    elif isinstance(node, str):
        if "\x00" in node or any(0xD800 <= ord(c) <= 0xDFFF for c in node):
            raise ValueError("Geçersiz metin karakteri.")
        if _PATH_LIKE_RE.search(node):
            raise SecurityBoundaryError("Profil içinde yerel dosya yolu bulunamaz.")


def json_loads_bounded(raw, *, max_bytes=MAX_PROFILE_BYTES, max_depth=MAX_JSON_DEPTH):
    """Decode untrusted JSON with strict size, depth, duplicate-key, and security checks."""
    if isinstance(raw, (bytes, bytearray)):
        if not raw or len(raw) > max_bytes:
            raise ValueError("JSON boyutu boş veya sınırı aşıyor.")
        try:
            text = bytes(raw).decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("JSON dosyası geçerli UTF-8 olmalı.") from None
    elif isinstance(raw, str):
        if not raw.strip() or len(raw.encode("utf-8")) > max_bytes:
            raise ValueError("JSON boyutu boş veya sınırı aşıyor.")
        text = raw
    else:
        raise ValueError("Geçersiz JSON girdisi.")

    def no_dups(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Tekrarlı JSON anahtarı: {k}")
            out[k] = v
        return out

    def reject_const(c):
        raise ValueError(f"Geçersiz JSON sabiti: {c}")

    try:
        parsed = json.loads(text, object_pairs_hook=no_dups, parse_constant=reject_const)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Geçersiz JSON: {exc}") from None
    reject_sensitive_fields(parsed)
    _check_json_depth(parsed, 0 if max_depth == MAX_JSON_DEPTH else max(0, MAX_JSON_DEPTH - max_depth))
    return parsed


def validate_panel_url(url, source="none"):
    """Validate optional panel URL; strict HTTPS, no credentials, never auto-visited."""
    if source not in PANEL_URL_SOURCES:
        raise ValueError("Geçersiz panel bağlantı kaynağı.")
    if url is None or str(url).strip() == "":
        return None, "none"
    val = str(url).strip()
    if len(val) > 512 or any(ord(c) < 33 or ord(c) > 126 for c in val):
        raise SecurityBoundaryError("Panel adresi geçersiz karakter veya uzunluk içeriyor.")
    parsed = urlsplit(val)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise SecurityBoundaryError("Yalnızca kimlik bilgisi içermeyen güvenli HTTPS panel adresi kabul edilir.")
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        raise SecurityBoundaryError("Panel adresi yerel ağ adresi olamaz.")
    actual_source = "official" if host in OFFICIAL_PANEL_HOSTS and source != "user_defined" else "user_defined"
    if source == "official" and host not in OFFICIAL_PANEL_HOSTS:
        raise SecurityBoundaryError("Resmî panel kaynağı yalnızca doğrulanan bilinen alan adları için kullanılabilir.")
    return val, actual_source


def _validate_rule_dict(raw, *, name="Kural"):
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"{name} JSON nesnesi olmalı.")
    if len(raw) > MAX_RULE_ENTRIES:
        raise ValueError(f"{name} sınırı aşıldı.")
    return raw


def _validate_mapping_spec(spec):
    """Validate declarative column/rule mapping dict (no code, no expressions, no URLs)."""
    if not isinstance(spec, dict):
        raise ValueError("Eşleme kuralı nesne olmalı.")
    allowed_top = {"fields", "constants", "lookups", "concats", "validations"}
    if not set(spec) <= allowed_top:
        raise ValueError("Eşleme kuralında izin verilmeyen alan var.")
    out = {}
    fields = _validate_rule_dict(spec.get("fields", {}), name="Alan eşlemesi")
    out["fields"] = {core.clean(k, "Hedef alan", limit=60): core.clean(v, "Kaynak sütun", required=False, limit=120) for k, v in fields.items()}
    consts = _validate_rule_dict(spec.get("constants", {}), name="Sabit değerler")
    out["constants"] = {core.clean(k, "Sabit alan", limit=60): core.clean(v, "Sabit değer", required=False, limit=300) for k, v in consts.items()}
    lookups = _validate_rule_dict(spec.get("lookups", {}), name="Sözlük kuralları")
    clean_lookups = {}
    for target, rule in lookups.items():
        t_key = core.clean(target, "Sözlük alanı", limit=60)
        if not isinstance(rule, dict) or not set(rule) <= {"source", "map", "default"}:
            raise ValueError("Sözlük kuralı yalnızca source, map ve isteğe bağlı default içerebilir.")
        src = core.clean(rule.get("source", ""), "Sözlük kaynak sütunu", limit=120)
        mp = _validate_rule_dict(rule.get("map", {}), name="Sözlük haritası")
        clean_map = {str(mk)[:120]: core.clean(mv, "Sözlük hedef değeri", limit=120) for mk, mv in mp.items()}
        item = {"source": src, "map": clean_map}
        if "default" in rule and rule["default"] is not None:
            item["default"] = core.clean(rule["default"], "Varsayılan sözlük değeri", required=False, limit=120)
        clean_lookups[t_key] = item
    out["lookups"] = clean_lookups
    concats = _validate_rule_dict(spec.get("concats", {}), name="Birleştirme kuralları")
    clean_concats = {}
    for target, rule in concats.items():
        t_key = core.clean(target, "Birleştirme alanı", limit=60)
        if not isinstance(rule, dict) or not set(rule) <= {"columns", "separator"}:
            raise ValueError("Birleştirme kuralı yalnızca columns ve separator içerebilir.")
        cols = rule.get("columns")
        if not isinstance(cols, list) or not 2 <= len(cols) <= 4:
            raise ValueError("Metin birleştirme 2–4 sütun içermeli.")
        clean_cols = [core.clean(c, "Birleştirme sütunu", limit=120) for c in cols]
        sep = str(rule.get("separator", " "))
        if len(sep) > 10 or "\n" in sep or "\r" in sep:
            raise ValueError("Birleştirme ayracı en fazla 10 karakter olmalı.")
        clean_concats[t_key] = {"columns": clean_cols, "separator": sep}
    out["concats"] = clean_concats
    validations = _validate_rule_dict(spec.get("validations", {}), name="Doğrulama kuralları")
    clean_val = {}
    for target, rule in validations.items():
        t_key = core.clean(target, "Doğrulama alanı", limit=60)
        if not isinstance(rule, dict) or not set(rule) <= {"required", "max_length", "min_value", "max_value"}:
            raise ValueError("Doğrulama kuralı geçersiz anahtar içeriyor.")
        v_item = {}
        if "required" in rule:
            if type(rule["required"]) is not bool:
                raise ValueError("required alanı true/false olmalı.")
            v_item["required"] = rule["required"]
        if "max_length" in rule:
            ml = rule["max_length"]
            if type(ml) is not int or not 1 <= ml <= 4000:
                raise ValueError("max_length 1–4000 arası tam sayı olmalı.")
            v_item["max_length"] = ml
        for bound in ("min_value", "max_value"):
            if bound in rule and rule[bound] is not None:
                v_item[bound] = core.clean(rule[bound], bound, limit=40)
        clean_val[t_key] = v_item
    out["validations"] = clean_val
    return out


def validate_profile(raw):
    """Validate and normalize a declarative channel profile."""
    if not isinstance(raw, dict):
        raise ValueError("Kanal profili JSON nesnesi olmalı.")
    reject_sensitive_fields(raw)
    _check_json_depth(raw)
    allowed_keys = {
        "format", "profile_version", "channel_slug", "channel_name", "description",
        "panel_url", "panel_url_source", "connection_method", "connection_state",
        "verified_live", "currency", "price_display", "file_format", "date_format",
        "encoding", "delimiter", "decimal_separator", "thousands_separator",
        "sheet_name", "header_row", "data_start_row", "import_mappings", "export_templates",
    }
    unknown = set(raw) - allowed_keys
    if unknown:
        raise ValueError(f"Kanal profilinde bilinmeyen alanlar: {', '.join(sorted(unknown))}")
    if raw.get("format") != PROFILE_FORMAT:
        raise ValueError(f"Profil biçimi '{PROFILE_FORMAT}' olmalı.")
    ver = raw.get("profile_version", 1)
    if type(ver) is not int or not 1 <= ver <= 1000:
        raise ValueError("profile_version 1–1000 arası tam sayı olmalı.")
    if raw.get("verified_live") is True:
        raise SecurityBoundaryError("İçe aktarılan veya kullanıcı tanımlı profil kendisini canlı doğrulanmış ilan edemez.")
    name = core.clean(raw.get("channel_name", ""), "Kanal adı", limit=80)
    slug = raw.get("channel_slug") or _slugify(name)
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug):
        raise ValueError("Geçersiz kanal kodu (channel_slug).")
    description = core.clean(raw.get("description", ""), "Açıklama", required=False, limit=500)
    panel_url, panel_source = validate_panel_url(raw.get("panel_url"), raw.get("panel_url_source", "none"))
    method = validate_method(raw.get("connection_method", "file_transfer"))
    conn_state = raw.get("connection_state", "local_file")
    if conn_state not in CONNECTION_STATES:
        raise ValueError("Geçersiz bağlantı durumu.")
    cur = core.currency(raw.get("currency", "TRY"))
    precision = currency_precision(cur)
    price_display = raw.get("price_display", "zero_decimals" if precision == 0 else "two_decimals")
    if price_display not in PRICE_DISPLAY_MODES:
        raise ValueError("Fiyat gösterimi 'zero_decimals' veya 'two_decimals' olmalı.")
    if precision == 0 and price_display != "zero_decimals":
        raise ValueError(f"{cur} sıfır ondalıklı olduğu için fiyat gösterimi 'zero_decimals' olmalı.")
    file_fmt = raw.get("file_format", "csv")
    if file_fmt not in FILE_FORMATS:
        raise ValueError("Desteklenmeyen dosya biçimi.")
    date_fmt = raw.get("date_format", "YYYY-MM-DD")
    if date_fmt not in DATE_FORMATS:
        raise ValueError("Desteklenmeyen tarih biçimi.")
    enc = raw.get("encoding", "utf-8")
    if enc not in ENCODINGS:
        raise ValueError("Desteklenmeyen karakter kodlaması.")
    delim = raw.get("delimiter", "\t" if file_fmt == "tsv" else ",")
    if delim not in DELIMITERS:
        raise ValueError("Desteklenmeyen sütun ayracı.")
    dec_sep = raw.get("decimal_separator", ".")
    if dec_sep not in DECIMAL_SEPARATORS:
        raise ValueError("Desteklenmeyen ondalık ayraç.")
    thou_sep = raw.get("thousands_separator", "")
    if thou_sep not in THOUSANDS_SEPARATORS or thou_sep == dec_sep:
        raise ValueError("Binlik ayraç ondalık ayraçtan farklı ve desteklenen bir karakter olmalı.")
    sheet_name = core.clean(raw.get("sheet_name", ""), "Çalışma sayfası", required=False, limit=120)
    header_row = raw.get("header_row", 1)
    data_start_row = raw.get("data_start_row", 2)
    if type(header_row) is not int or not 1 <= header_row <= 50:
        raise ValueError("header_row 1–50 arası tam sayı olmalı.")
    if type(data_start_row) is not int or not (header_row + 1) <= data_start_row <= 100:
        raise ValueError("data_start_row başlık satırından büyük ve en fazla 100 olmalı.")
    imp_raw = raw.get("import_mappings", {})
    if not isinstance(imp_raw, dict) or not set(imp_raw) <= {"products", "finance_orders", "finance_transactions", "finance_payouts"}:
        raise ValueError("import_mappings yalnızca desteklenen aktarım türlerini içerebilir.")
    import_mappings = {k: _validate_mapping_spec(v) for k, v in imp_raw.items()}
    exp_raw = raw.get("export_templates", {})
    if not isinstance(exp_raw, dict) or not set(exp_raw) <= {"default"}:
        raise ValueError("export_templates yalnızca 'default' şablon tanımı içerebilir.")
    export_templates = {}
    if "default" in exp_raw:
        et = exp_raw["default"]
        if not isinstance(et, dict) or not set(et) <= {
            "output_format", "sheet_name", "header_row", "data_start_row",
            "columns", "required_fields", "max_lengths", "image_url_prefix", "require_image_url",
        }:
            raise ValueError("Dışa aktarım şablonunda geçersiz alan.")
        out_fmt = et.get("output_format", file_fmt)
        if out_fmt not in FILE_FORMATS:
            raise ValueError("Geçersiz dışa aktarım dosya biçimi.")
        et_header = et.get("header_row", 1)
        et_start = et.get("data_start_row", 2)
        if type(et_header) is not int or not 1 <= et_header <= 50 or type(et_start) is not int or not (et_header + 1) <= et_start <= 100:
            raise ValueError("Dışa aktarım başlık/veri satırı geçersiz.")
        cols = et.get("columns", [])
        if not isinstance(cols, list) or len(cols) > 60:
            raise ValueError("Dışa aktarım sütun listesi geçersiz.")
        clean_cols = []
        for col in cols:
            if not isinstance(col, dict) or not set(col) <= {"target", "source", "constant"}:
                raise ValueError("Dışa aktarım sütun tanımı geçersiz.")
            clean_cols.append({
                "target": core.clean(col.get("target", ""), "Hedef sütun", limit=120),
                "source": core.clean(col.get("source", ""), "Kaynak alan", required=False, limit=60),
                "constant": core.clean(col.get("constant", ""), "Sabit değer", required=False, limit=200),
            })
        req_fields = et.get("required_fields", [])
        if not isinstance(req_fields, list) or any(not isinstance(x, str) or not x.strip() for x in req_fields):
            raise ValueError("required_fields metin listesi olmalı.")
        max_lens = _validate_rule_dict(et.get("max_lengths", {}), name="Uzunluk sınırları")
        clean_lens = {}
        for k, v in max_lens.items():
            if type(v) is not int or not 1 <= v <= 4000:
                raise ValueError("Uzunluk sınırı 1–4000 arası tam sayı olmalı.")
            clean_lens[core.clean(k, "Alan", limit=60)] = v
        prefix = et.get("image_url_prefix")
        if prefix is not None and str(prefix).strip():
            prefix_url, _ = validate_panel_url(prefix, "user_defined")
        else:
            prefix_url = ""
        req_img_url = et.get("require_image_url", False)
        if type(req_img_url) is not bool:
            raise ValueError("require_image_url true/false olmalı.")
        export_templates["default"] = {
            "output_format": out_fmt,
            "sheet_name": core.clean(et.get("sheet_name", ""), "Sayfa", required=False, limit=120),
            "header_row": et_header,
            "data_start_row": et_start,
            "columns": clean_cols,
            "required_fields": [core.clean(x, "Zorunlu alan", limit=60) for x in req_fields],
            "max_lengths": clean_lens,
            "image_url_prefix": prefix_url,
            "require_image_url": req_img_url,
        }
    return {
        "format": PROFILE_FORMAT,
        "profile_version": ver,
        "channel_slug": slug,
        "channel_name": name,
        "description": description,
        "panel_url": panel_url,
        "panel_url_source": panel_source,
        "connection_method": method,
        "connection_state": conn_state,
        "verified_live": False,
        "currency": cur,
        "price_display": price_display,
        "file_format": file_fmt,
        "date_format": date_fmt,
        "encoding": enc,
        "delimiter": delim,
        "decimal_separator": dec_sep,
        "thousands_separator": thou_sep,
        "sheet_name": sheet_name,
        "header_row": header_row,
        "data_start_row": data_start_row,
        "import_mappings": import_mappings,
        "export_templates": export_templates,
    }


def default_profile_for_channel(channel_name, method=None, *, currency="TRY"):
    """Build a valid default declarative profile for a built-in or custom channel."""
    spec = DEFAULT_REGISTRY.resolve(channel_name)
    chosen = method if method in CONNECTION_METHODS else spec.default_method
    state = "prepared" if spec.builtin and chosen != "file_transfer" else "local_file"
    prec = currency_precision(currency)
    return validate_profile({
        "format": PROFILE_FORMAT,
        "profile_version": 1,
        "channel_slug": spec.slug,
        "channel_name": channel_name,
        "description": "Yerleşik kanal profili" if spec.builtin else "Kullanıcı tanımlı özel kanal profili",
        "panel_url": spec.official_panel_url,
        "panel_url_source": "official" if spec.official_panel_url else "none",
        "connection_method": chosen,
        "connection_state": state,
        "verified_live": False,
        "currency": currency,
        "price_display": "zero_decimals" if prec == 0 else "two_decimals",
        "file_format": "csv",
        "date_format": "YYYY-MM-DD",
        "encoding": "utf-8",
        "delimiter": ";",
        "decimal_separator": ",",
        "thousands_separator": "",
        "sheet_name": "",
        "header_row": 1,
        "data_start_row": 2,
        "import_mappings": {},
        "export_templates": {},
    })


def get_profile(path, channel_id):
    """Fetch stored channel profile or construct a truthful default."""
    cid = core.count(channel_id)
    init(path)
    with core.connect(path) as db:
        ch = db.execute("SELECT id, name, connector FROM channels WHERE id=?", (cid,)).fetchone()
        if not ch:
            raise ValueError("Kanal bulunamadı.")
        conn = db.execute("SELECT method, verified FROM channel_connections WHERE channel_id=?", (cid,)).fetchone()
        row = db.execute("SELECT profile_json, updated_at FROM channel_profiles WHERE channel_id=?", (cid,)).fetchone()
    method = conn["method"] if conn else (ch["connector"] if ch["connector"] in CONNECTION_METHODS else "file_transfer")
    if row:
        profile = validate_profile(json.loads(row["profile_json"]))
        profile["verified_live"] = False
        return {"channel_id": cid, "updated_at": row["updated_at"], "stored": True, "profile": profile}
    return {
        "channel_id": cid,
        "updated_at": None,
        "stored": False,
        "profile": default_profile_for_channel(ch["name"], method=method),
    }


def list_profiles(path):
    """Return all registered channels with their declarative profiles."""
    init(path)
    with core.connect(path) as db:
        channels = [dict(r) for r in db.execute("SELECT id, name, connector FROM channels ORDER BY id")]
    return [get_profile(path, c["id"]) for c in channels]


def save_profile(path, channel_id, profile_dict):
    """Validate and save a channel profile cleanly; never auto-verifies live status."""
    cid = core.count(channel_id)
    clean = validate_profile(profile_dict)
    init(path)
    encoded = json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with core.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        ch = db.execute("SELECT id, name FROM channels WHERE id=?", (cid,)).fetchone()
        if not ch:
            raise ValueError("Kanal bulunamadı.")
        clean["channel_name"] = ch["name"]
        encoded = json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        db.execute(
            """INSERT INTO channel_profiles(channel_id, profile_json, updated_at)
               VALUES(?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
               ON CONFLICT(channel_id) DO UPDATE SET
               profile_json=excluded.profile_json, updated_at=excluded.updated_at""",
            (cid, encoded),
        )
        method = clean["connection_method"]
        spec = DEFAULT_REGISTRY.resolve(ch["name"])
        if spec.supports(method):
            db.execute("UPDATE channels SET connector=? WHERE id=?", (method, cid))
            db.execute(
                """INSERT INTO channel_connections(channel_id, method, verified, updated_at)
                   VALUES(?, ?, 0, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                   ON CONFLICT(channel_id) DO UPDATE SET
                   method=excluded.method, verified=0, updated_at=excluded.updated_at""",
                (cid, method),
            )
    return clean


def export_profile_json(path, channel_id):
    """Export a clean, secret-free, portable channel profile JSON document."""
    info = get_profile(path, channel_id)
    return json.dumps(info["profile"], ensure_ascii=False, indent=2) + "\n"


def preview_import_profile(path, raw, target_channel_id=None):
    """Parse untrusted profile JSON and build a preview diff without mutating the database."""
    parsed = json_loads_bounded(raw)
    incoming = validate_profile(parsed)
    init(path)
    with core.connect(path) as db:
        if target_channel_id is not None and str(target_channel_id).strip():
            cid = core.count(target_channel_id)
            ch = db.execute("SELECT id, name FROM channels WHERE id=?", (cid,)).fetchone()
            if not ch:
                raise ValueError("Hedef kanal bulunamadı.")
        else:
            ch = db.execute(
                "SELECT id, name FROM channels WHERE name=? COLLATE NOCASE",
                (incoming["channel_name"],),
            ).fetchone()
    existing = get_profile(path, ch["id"]) if ch else None
    compare_keys = (
        "channel_name", "description", "panel_url", "panel_url_source",
        "connection_method", "connection_state", "currency", "price_display",
        "file_format", "date_format", "encoding", "delimiter",
        "decimal_separator", "thousands_separator", "sheet_name",
        "header_row", "data_start_row",
    )
    diffs = []
    old_prof = existing["profile"] if existing else {}
    for key in compare_keys:
        old_val = old_prof.get(key)
        new_val = incoming.get(key)
        if old_val != new_val:
            diffs.append({"field": key, "old": old_val, "new": new_val})
    return {
        "incoming": incoming,
        "existing_channel": {"id": ch["id"], "name": ch["name"]} if ch else None,
        "has_stored_profile": bool(existing and existing["stored"]),
        "diffs": diffs,
    }


def commit_import_profile(path, raw, *, target_channel_id=None, confirm_overwrite=False, create_if_missing=False):
    """Apply an imported profile only after explicit user confirmation; never silently overwrite."""
    preview = preview_import_profile(path, raw, target_channel_id=target_channel_id)
    incoming = preview["incoming"]
    existing = preview["existing_channel"]
    if existing is None:
        if not create_if_missing:
            raise ValueError("Kanal bulunamadı; yeni kanal oluşturma seçeneğini onaylayın.")
        core.add_channel(path, incoming["channel_name"], method=incoming["connection_method"])
        with core.connect(path) as db:
            row = db.execute("SELECT id FROM channels WHERE name=? COLLATE NOCASE", (incoming["channel_name"],)).fetchone()
            cid = row["id"]
    else:
        cid = existing["id"]
        if preview["has_stored_profile"] and not confirm_overwrite:
            raise ValueError("Bu kanalda kayıtlı profil var; üzerine yazmak için açık onay verin.")
    saved = save_profile(path, cid, incoming)
    return cid, saved
