"""Generate the 28 partial desktop overlays from curated, static label translations.

Only exact known phrases and complete text nodes are translated. Never interpolate
product data, machine values, code, form attributes or links. Untranslated entries
continue to use the existing English dictionary.
"""
import argparse
import csv
import html
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "locales"
TAG = re.compile(r"""</?[A-Za-z][A-Za-z0-9:_-]*(?:[^"'<>]|"[^"]*"|'[^']*')*>""")
TAG_NAME = re.compile(r"</?([A-Za-z][A-Za-z0-9:_-]*)")
PROTECTED_TAGS = {"code", "pre", "script", "style", "textarea", "option"}
# Option captions are intentionally left alone: some options without explicit
# values use their text as the submitted value.

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def glossary():
    with (LOCALES / "desktop-core.psv").open(encoding="utf-8", newline="") as f:
        table = list(csv.reader(f, delimiter="|", quoting=csv.QUOTE_NONE))
    header = table[0]
    if header[0] != "locale" or len(set(header)) != len(header):
        raise ValueError("Invalid glossary header")
    catalog = read_json(LOCALES / "catalog.json")
    rows = {}
    for row in table[1:]:
        code = row[0]
        if code in rows or len(row) != len(header) or any(not v.strip() or "<" in v or ">" in v or "\x00" in v for v in row):
            raise ValueError("Invalid glossary: " + code)
        # Reuse exact shared labels with the same meaning. Curated desktop
        # terminology takes precedence over general shell text.
        shared = {v: catalog[code]["messages"][k] for k, v in catalog["en"]["messages"].items()}
        shared.update(dict(zip(header[1:], row[1:])))
        rows[code] = shared
    if set(rows) != set(catalog) - {"tr", "en"}:
        raise ValueError("Expected all 28 additional locales")
    return rows

def phrase(segment, translations, markup=False):
    match = re.fullmatch(r"(\s*)(.*?)(\s*)", segment, re.S)
    prefix, label, suffix = match.groups()
    if label not in translations:
        return segment
    value = translations[label]
    return prefix + (html.escape(value, quote=False) if markup else value) + suffix

def translate_fragment(source, translations):
    # Plain source messages contain no HTML and use their existing escaping
    # path at render time.
    if "<" not in source and ">" not in source:
        return phrase(source, translations)
    # Several existing trusted fragments start after a dynamic href or value.
    # Preserve the closing portion of the attribute verbatim.
    prefix = ""
    text = source
    if text.startswith(('">', '#')) and '">' in text:
        end = text.index('">') + 2
        prefix, text = text[:end], text[end:]
    out = [prefix]
    pos = 0
    protected = []
    for m in TAG.finditer(text):
        raw = text[pos:m.start()]
        out.append(raw if protected or "<" in raw or ">" in raw else phrase(raw, translations, markup=True))
        tag = m.group()
        name = TAG_NAME.match(tag).group(1).lower()
        if name in PROTECTED_TAGS:
            if tag.startswith("</"):
                if protected and protected[-1] == name:
                    protected.pop()
            elif not tag.endswith("/>"):
                protected.append(name)
        out.append(tag)
        pos = m.end()
    tail = text[pos:]
    out.append(tail if protected or "<" in tail or ">" in tail else phrase(tail, translations, markup=True))
    result = "".join(out)
    if TAG.findall(source) != TAG.findall(result):
        raise ValueError("Markup changed")
    return result

def seed_overlays():
    source = read_json(LOCALES / "desktop-en.json")
    output = {}
    for code, phrases in glossary().items():
        overlay = {}
        for key, english in source.items():
            translated = translate_fragment(english, phrases)
            if translated != english:
                overlay[key] = translated
        output[code] = overlay
    return output

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--export", choices=sorted(glossary()), help="Export remaining static translation work (JSON) to stdout")
    p.add_argument("--check", action="store_true", help="Compare checked-in seed overlays without changing files")
    args = p.parse_args()
    seeded = seed_overlays()
    english = read_json(LOCALES / "desktop-en.json")
    if args.export:
        # Include all keys where English remains, including partially localized
        # HTML fragments. This is a translation task, not application/customer data.
        code = args.export
        phrases = glossary()[code]
        direct = {k for k,v in english.items() if "<" not in v and ">" not in v and v.strip() in phrases}
        terms = [{"source": k, "english": v, "seed": seeded[code].get(k, v)}
                 for k, v in english.items() if k not in direct]
        print(json.dumps({"locale": code, "note": "Translate visible UI text only; keep machine values and HTML contract; do not overwrite the source keys.", "entries": terms}, ensure_ascii=False, indent=2))
        return
    for code, values in seeded.items():
        dest = LOCALES / f"desktop-{code}.json"
        if dest.exists():
            if read_json(dest) != values:
                raise SystemExit("Existing translation differs; refusing to overwrite: " + str(dest))
        elif args.check:
            raise SystemExit("Missing overlay: " + str(dest))
        else:
            save_json(dest, values)
        print(f"{code}: {len(values)}/{len(english)} changed detail entries (partial, not full)")
if __name__ == "__main__":
    main()
