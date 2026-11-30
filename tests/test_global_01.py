"""Comprehensive unit, security, localization, and HTTP tests for GLOBAL-01."""
import http.client
from http.server import HTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlencode
from zipfile import ZipFile

import openpyxl

import app
import channel_profiles
import channels_ui
import core
import file_wizard
import finance
import i18n
import local_access
import product_studio
import read_workspace
import template_export
import test_v021

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "samples" / "global_examples"


def _multipart_body(boundary, fields, file_field=None):
    parts = []
    for k, v in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
        )
    if file_field is not None:
        fname, data, ctype = file_field
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode("utf-8")
            + data
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts)


class GlobalChannelAndWizardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "global.sqlite3"
        core.init(self.db)
        channel_profiles.init(self.db)
        file_wizard.init(self.db)
        template_export.init(self.db)
        product_studio.init(self.db)
        finance.init(self.db)

    def test_template_rejects_formulas_outside_old_scan_rectangle(self):
        for coordinate in ("A2001", "CW2", "XFD1048576"):
            with self.subTest(coordinate=coordinate):
                book = openpyxl.Workbook()
                book.active["A1"] = "sku"
                book.active[coordinate] = "=1+1"
                raw = io.BytesIO()
                book.save(raw)
                book.close()
                with self.assertRaisesRegex(ValueError, "formül|Formül"):
                    template_export.inspect_xlsx_template(raw.getvalue())

    def test_template_rejects_massive_merged_range_before_loading(self):
        book = openpyxl.Workbook()
        book.active["A1"] = "sku"
        raw = io.BytesIO()
        book.save(raw)
        book.close()
        modified = io.BytesIO()
        with ZipFile(raw) as z, ZipFile(modified, "w") as out:
            for info in z.infolist():
                data = z.read(info)
                if info.filename == "xl/worksheets/sheet1.xml":
                    data = data.replace(b"</worksheet>", b'<mergeCells count="1"><mergeCell ref="A1:XFD1048576"/></mergeCells></worksheet>')
                out.writestr(info, data)
        with self.assertRaisesRegex(ValueError, "birleştirilmiş hücre"):
            template_export.inspect_xlsx_template(modified.getvalue())

    def test_currency_precision_and_ambiguous_numbers(self):
        # 0-decimal JPY exact
        self.assertEqual(channel_profiles.currency_precision("JPY"), 0)
        self.assertEqual(channel_profiles.parse_localized_amount("1500", currency_code="JPY"), 150000)
        self.assertEqual(channel_profiles.format_localized_amount(150000, currency_code="JPY"), "1500")
        with self.assertRaisesRegex(ValueError, "sıfır ondalıklı"):
            channel_profiles.parse_localized_amount("1500.50", currency_code="JPY")

        # 3-decimal currencies explicitly unsupported
        for cur in ("BHD", "KWD", "OMR"):
            with self.subTest(cur=cur), self.assertRaisesRegex(ValueError, "desteklenmiyor"):
                channel_profiles.currency_precision(cur)

        # >2 decimal precision rejected without silent rounding
        with self.assertRaisesRegex(ValueError, "İki ondalık"):
            channel_profiles.parse_localized_amount("12.345", currency_code="EUR", decimal_sep=".")

        # Ambiguous thousands/decimal grouping rejected
        with self.assertRaises(ValueError):
            channel_profiles.parse_localized_amount("1.23", currency_code="EUR", decimal_sep=",", thousands_sep=".")
        self.assertEqual(
            channel_profiles.parse_localized_amount("1.299,50", currency_code="EUR", decimal_sep=",", thousands_sep="."),
            129950,
        )

    def test_untrusted_profile_import_security_and_overwrite_protection(self):
        base = channel_profiles.default_profile_for_channel("NordicCraft EU", currency="EUR")
        # Reject secrets, paths, executable keys, verified_live spoof, localhost URL
        bad_variants = [
            {**base, "password": "secret"},
            {**base, "verified_live": True},
            {**base, "description": "/home/example/secret.txt"},
            {**base, "eval": "1+1"},
            {**base, "panel_url": "https://127.0.0.1/panel", "panel_url_source": "user_defined"},
            {**base, "panel_url": "http://seller.example.com", "panel_url_source": "user_defined"},
            {**base, "panel_url": "https://evil.example/panel", "panel_url_source": "official"},
        ]
        for bad in bad_variants:
            raw = json.dumps(bad).encode("utf-8")
            with self.subTest(bad=list(bad.keys())[-1]), self.assertRaises((ValueError, Exception)):
                channel_profiles.preview_import_profile(self.db, raw)

        # Reject NaN / excessive nesting
        with self.assertRaises(ValueError):
            channel_profiles.json_loads_bounded('{"a": NaN}')
        deep = "{" * 15 + '"a":1' + "}" * 15
        with self.assertRaises(ValueError):
            channel_profiles.json_loads_bounded(deep)

        # Import NordicCraft profile (creates custom channel), then refuse silent overwrite
        nordic_bytes = (EXAMPLES / "nordiccraft-profile.json").read_bytes()
        cid, saved = channel_profiles.commit_import_profile(self.db, nordic_bytes, create_if_missing=True)
        self.assertFalse(saved["verified_live"])
        self.assertEqual(saved["currency"], "EUR")
        with self.assertRaisesRegex(ValueError, "açık onay"):
            channel_profiles.commit_import_profile(self.db, nordic_bytes, target_channel_id=cid, confirm_overwrite=False)
        cid2, _ = channel_profiles.commit_import_profile(self.db, nordic_bytes, target_channel_id=cid, confirm_overwrite=True)
        self.assertEqual(cid, cid2)

    def test_nordiccraft_eu_end_to_end_unlisted_channel(self):
        # 1. Import profile for unlisted channel NordicCraft EU
        cid, prof = channel_profiles.commit_import_profile(
            self.db, (EXAMPLES / "nordiccraft-profile.json").read_bytes(), create_if_missing=True
        )
        opts = {k: prof[k] for k in ("encoding", "delimiter", "decimal_separator", "thousands_separator", "date_format", "header_row", "data_start_row")}
        opts["header_row"] = 1
        opts["data_start_row"] = 2

        # 2. Upload CSV with error -> atomic block -> fix inline -> commit
        sid, _ = file_wizard.create_session(
            self.db, "nordiccraft-products-with-error.csv",
            (EXAMPLES / "nordiccraft-products-with-error.csv").read_bytes(),
            target_kind="products", channel_id=cid, options=opts,
        )
        prev = file_wizard.update_session_preview(
            self.db, sid, mapping=prof["import_mappings"]["products"], options=opts,
        )
        self.assertEqual(prev["accepted_count"], 2)
        self.assertEqual(prev["error_count"], 1)
        self.assertFalse(prev["atomic_ready"])
        with self.assertRaisesRegex(ValueError, "atomik"):
            file_wizard.commit_session(self.db, sid)
        self.assertEqual(core.read_all(self.db)[0], [])

        # Fix row 3 inline and re-preview
        fixed = file_wizard.update_session_preview(self.db, sid, overrides={"3": {"Einkaufspreis": "18,00"}})
        self.assertEqual(fixed["error_count"], 0)
        self.assertTrue(fixed["atomic_ready"])
        res = file_wizard.commit_session(self.db, sid)
        self.assertEqual(res["inserted"], 3)
        with core.connect(self.db) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM wizard_sessions WHERE id=?", (sid,)).fetchone())

        prods, _, offers = core.read_all(self.db)
        by_sku = {p["sku"]: p for p in prods}
        self.assertEqual(by_sku["NC-001"]["barcode"], "0049123456789")
        self.assertIn("Müller", by_sku["NC-001"]["name"])
        self.assertEqual(by_sku["NC-003"]["cost"], 105000)
        self.assertEqual({o["sku"]: o["price"] for o in offers}["NC-003"], 129950)

        # 3. Concurrency protection on update_existing
        sid2, _ = file_wizard.create_session(
            self.db, "nordiccraft-products.csv",
            (EXAMPLES / "nordiccraft-products.csv").read_bytes(),
            target_kind="products", channel_id=cid, options={**opts, "update_mode": "update_existing"},
        )
        file_wizard.update_session_preview(self.db, sid2, mapping=prof["import_mappings"]["products"], options={**opts, "update_mode": "update_existing"})
        # Mutate NC-001 behind the preview's back
        core.save_product(self.db, "NC-001", "Modified", "0049123456789", "EUR", "13.00", "15")
        with self.assertRaisesRegex(ValueError, "değişmiş"):
            file_wizard.commit_session(self.db, sid2, confirm_update=True)

        # 4. Import NordicCraft orders, settlements (lookup), payouts into finance engine
        ord_map = {
            "fields": {
                "order_id": "BestellNr", "line_id": "PosNr", "order_date": "Datum",
                "sku": "Artikelnr", "quantity": "Menge", "gross": "Brutto",
                "seller_discount": "Rabatt", "unit_cost": "HistorischeKosten",
            },
            "constants": {"channel": "NordicCraft EU", "currency": "EUR"},
        }
        s_ord, _ = file_wizard.create_session(
            self.db, "nordiccraft-orders.csv", (EXAMPLES / "nordiccraft-orders.csv").read_bytes(),
            target_kind="finance_orders", channel_id=cid, options=opts,
        )
        p_ord = file_wizard.update_session_preview(self.db, s_ord, mapping=ord_map, options=opts)
        self.assertEqual(p_ord["error_count"], 0)
        file_wizard.commit_session(self.db, s_ord)

        s_tx, _ = file_wizard.create_session(
            self.db, "nordiccraft-settlements.csv", (EXAMPLES / "nordiccraft-settlements.csv").read_bytes(),
            target_kind="finance_transactions", channel_id=cid, options=opts,
        )
        p_tx = file_wizard.update_session_preview(self.db, s_tx, mapping=prof["import_mappings"]["finance_transactions"], options=opts)
        self.assertEqual(p_tx["error_count"], 0)
        file_wizard.commit_session(self.db, s_tx)

        pay_map = {"fields": {"payout_id": "AuszahlungNr", "paid_date": "Datum", "amount": "Betrag"}, "constants": {"channel": "NordicCraft EU", "currency": "EUR"}}
        s_pay, _ = file_wizard.create_session(
            self.db, "nordiccraft-payouts.csv", (EXAMPLES / "nordiccraft-payouts.csv").read_bytes(),
            target_kind="finance_payouts", channel_id=cid, options=opts,
        )
        file_wizard.update_session_preview(self.db, s_pay, mapping=pay_map, options=opts)
        file_wizard.commit_session(self.db, s_pay)

        rep = finance.report(self.db, "local")
        ords = {o["order_ref"]: o for o in rep["orders"]}
        self.assertEqual(ords["NC-ORD-9001"]["state"], "PROVISIONAL")
        self.assertEqual(ords["NC-ORD-9001"]["contribution"], 4980 - 747 - 450 - 2500)
        # Missing unit_cost stays COST_UNKNOWN, never replaced with current catalog cost!
        self.assertEqual(ords["NC-ORD-9002"]["state"], "COST_UNKNOWN")
        self.assertIsNone(ords["NC-ORD-9002"]["contribution"])
        self.assertEqual(rep["payouts"][0]["state"], "MATCH")

        # 5. Export into multi-sheet XLSX template preserving sheets, hidden ReferenceLists, styles, DataValidation
        tmpl_bytes = (EXAMPLES / "nordiccraft-template.xlsx").read_bytes()
        tid, _ = template_export.save_template(self.db, cid, "nordiccraft-template.xlsx", tmpl_bytes, sheet_name="ListingUpload", header_row=3)
        out = template_export.generate_export_file(
            self.db, cid, output_format="xlsx", template_id=tid,
            sheet_name="ListingUpload", header_row=3, data_start_row=4,
        )
        # Re-parse generated XLSX and verify preservation + types
        wb = openpyxl.load_workbook(io.BytesIO(out["bytes"]), data_only=False)
        self.assertEqual(wb.sheetnames, ["Instructions", "ListingUpload", "ReferenceLists"])
        self.assertEqual(wb["ReferenceLists"].sheet_state, "hidden")
        ws = wb["ListingUpload"]
        self.assertEqual(len(ws.data_validations.dataValidation), 1)
        self.assertTrue(ws["A3"].font.bold)
        self.assertEqual(ws["A4"].value, "NC-001")
        self.assertEqual(ws["D4"].value, "0049123456789")
        self.assertEqual(ws["D4"].data_type, "s")
        self.assertEqual(ws["D4"].number_format, "@")
        self.assertEqual(float(ws["G6"].value), 1299.50)
        wb.close()
        # Original template file unchanged
        self.assertEqual((EXAMPLES / "nordiccraft-template.xlsx").read_bytes(), tmpl_bytes)

    def test_tokyogadget_jp_zero_decimal_shift_jis_and_json_orders(self):
        # Also seed NordicCraft in same DB to test currency separation
        cid_eu, _ = channel_profiles.commit_import_profile(
            self.db, (EXAMPLES / "nordiccraft-profile.json").read_bytes(), create_if_missing=True
        )
        cid_jp, prof_jp = channel_profiles.commit_import_profile(
            self.db, (EXAMPLES / "tokyogadget-profile.json").read_bytes(), create_if_missing=True
        )
        opts_jp = {k: prof_jp[k] for k in ("encoding", "delimiter", "decimal_separator", "thousands_separator", "date_format", "header_row", "data_start_row")}

        # Import shift_jis TSV products
        sid, _ = file_wizard.create_session(
            self.db, "tokyogadget-products.tsv", (EXAMPLES / "tokyogadget-products.tsv").read_bytes(),
            target_kind="products", channel_id=cid_jp, options=opts_jp,
        )
        file_wizard.update_session_preview(self.db, sid, mapping=prof_jp["import_mappings"]["products"], options=opts_jp)
        res = file_wizard.commit_session(self.db, sid)
        self.assertEqual(res["inserted"], 2)

        # Import JSON orders (YYYY/MM/DD)
        ord_map = {
            "fields": {
                "order_id": "order_no", "line_id": "line_no", "order_date": "date",
                "sku": "sku", "quantity": "qty", "gross": "gross",
                "seller_discount": "disc", "unit_cost": "unit_cost",
            },
            "constants": {"channel": "TokyoGadget JP", "currency": "JPY"},
        }
        s_ord, _ = file_wizard.create_session(
            self.db, "tokyogadget-orders.json", (EXAMPLES / "tokyogadget-orders.json").read_bytes(),
            target_kind="finance_orders", channel_id=cid_jp, options=opts_jp,
        )
        file_wizard.update_session_preview(self.db, s_ord, mapping=ord_map, options=opts_jp)
        file_wizard.commit_session(self.db, s_ord)

        # Import shift_jis TSV settlements & payouts
        s_tx, _ = file_wizard.create_session(
            self.db, "tokyogadget-settlements.tsv", (EXAMPLES / "tokyogadget-settlements.tsv").read_bytes(),
            target_kind="finance_transactions", channel_id=cid_jp, options=opts_jp,
        )
        file_wizard.update_session_preview(self.db, s_tx, mapping=prof_jp["import_mappings"]["finance_transactions"], options=opts_jp)
        file_wizard.commit_session(self.db, s_tx)

        pay_map = {"fields": {"payout_id": "入金ID", "paid_date": "入金日", "amount": "金額"}, "constants": {"channel": "TokyoGadget JP", "currency": "JPY"}}
        s_pay, _ = file_wizard.create_session(
            self.db, "tokyogadget-payouts.tsv", (EXAMPLES / "tokyogadget-payouts.tsv").read_bytes(),
            target_kind="finance_payouts", channel_id=cid_jp, options=opts_jp,
        )
        file_wizard.update_session_preview(self.db, s_pay, mapping=pay_map, options=opts_jp)
        file_wizard.commit_session(self.db, s_pay)

        rep = finance.report(self.db, "local")
        self.assertEqual([g["currency"] for g in rep["groups"]], ["JPY"])
        self.assertEqual(rep["payouts"][0]["state"], "MATCH")
        self.assertEqual(rep["payouts"][0]["amount"], 990000)

        # Export TokyoGadget TSV (shift_jis, 0-decimal JPY) and re-verify
        out_tsv = template_export.generate_export_file(self.db, cid_jp, output_format="tsv", encoding="shift_jis")
        decoded = out_tsv["bytes"].decode("shift_jis")
        self.assertIn("TG-001\tUSB-C ハブ 4ポート\t0491234567890\tJPY\t3500\t20", decoded)
        self.assertNotIn("3500.00", decoded)

        # Non-representable text in cp1252 fails explicitly
        with self.assertRaisesRegex(ValueError, "kayıpsız"):
            template_export.generate_export_file(self.db, cid_jp, output_format="csv", encoding="cp1252")

        # Export deterministic images + manifest ZIP (no path traversal, collision-safe)
        product_studio.save_product(self.db, "TG/COLLIDE", "Path Safe", "001", "JPY", "100", "2", new="1")
        product_studio.save_product(self.db, "TG_COLLIDE", "Path Safe 2", "002", "JPY", "100", "2", new="1")
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (100, 100), "navy").save(buf, "PNG")
        product_studio.upload_images(self.db, "TG/COLLIDE", [buf.getvalue()])
        product_studio.upload_images(self.db, "TG_COLLIDE", [buf.getvalue()])
        zbytes, manifest = template_export.export_images_zip(
            self.db, skus=["TG/COLLIDE", "TG_COLLIDE"], image_url_prefix="https://cdn.example.invalid/img"
        )
        files = [f["file"] for item in manifest["items"] for f in item["files"]]
        self.assertEqual(len(set(files)), 2)
        self.assertTrue(all(".." not in f and f.startswith("images/") for f in files))
        with ZipFile(io.BytesIO(zbytes)) as z:
            self.assertIn("manifest.json", z.namelist())
            self.assertIn("manifest.csv", z.namelist())

    def test_security_rejections_xlsx_and_formula_injection(self):
        # 1. Excel numeric ID cell rejected
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["sku", "name", "barcode", "currency", "cost", "stock"])
        ws.append([12345, "Numeric SKU", "001", "TRY", 10, 5])
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()
        sid, _ = file_wizard.create_session(self.db, "num.xlsx", buf.getvalue(), target_kind="products")
        prev = file_wizard.update_session_preview(
            self.db, sid, mapping={"fields": {"sku": "sku", "name": "name", "barcode": "barcode", "currency": "currency", "cost": "cost", "stock": "stock"}},
        )
        self.assertEqual(prev["error_count"], 1)
        self.assertIn("sayısal", prev["errors"][0]["message"])

        # 2. Unsafe XLSX templates rejected fail-closed (macro, formula, external rel, embedded ole)
        base_xlsx = (EXAMPLES / "nordiccraft-template.xlsx").read_bytes()

        def mutate_zip(extra_name=None, extra_bytes=None, patch_rel=False):
            out = io.BytesIO()
            with ZipFile(io.BytesIO(base_xlsx)) as zin, ZipFile(out, "w") as zout:
                for info in zin.infolist():
                    payload = zin.read(info.filename)
                    if patch_rel and info.filename == "xl/_rels/workbook.xml.rels":
                        payload = payload.replace(
                            b"</Relationships>",
                            b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/externalLink" Target="https://evil.example/x.xlsx" TargetMode="External"/></Relationships>',
                        )
                    zout.writestr(info, payload)
                if extra_name:
                    zout.writestr(extra_name, extra_bytes)
            return out.getvalue()

        for bad_tmpl in (
            mutate_zip("xl/vbaProject.bin", b"fake-vba"),
            mutate_zip("xl/embeddings/oleObject1.bin", b"fake-ole"),
            mutate_zip(patch_rel=True),
        ):
            with self.assertRaises(ValueError):
                template_export.inspect_xlsx_template(bad_tmpl)

        # Formula in template rejected
        wb_f = openpyxl.Workbook()
        wb_f.active["A1"] = "=1+1"
        f_buf = io.BytesIO()
        wb_f.save(f_buf)
        wb_f.close()
        with self.assertRaisesRegex(ValueError, "formül"):
            template_export.inspect_xlsx_template(f_buf.getvalue())

        # 3. CSV/XLSX formula injection rejected without silent "'" mutation
        core.save_product(self.db, "=SUM(1,2)", "Safe Name", "001", "TRY", "10", "1")
        with self.assertRaisesRegex(ValueError, "formül enjeksiyonu"):
            template_export.generate_export_file(self.db, 1, skus=["=SUM(1,2)"], output_format="csv")

        # 4. Concat and max_length validation (no silent truncation)
        core.add_channel(self.db, "ConcatShop", method="file_transfer")
        csv_concat = "a,b,name,cur,cost,stock\nSKU,100,VeryLongTitleHere,TRY,10,2\n".encode("utf-8")
        sid_c, _ = file_wizard.create_session(self.db, "c.csv", csv_concat, target_kind="products")
        prev_c = file_wizard.update_session_preview(
            self.db, sid_c, mapping={
                "fields": {"name": "name", "currency": "cur", "cost": "cost", "stock": "stock"},
                "concats": {"sku": {"columns": ["a", "b"], "separator": "-"}},
                "validations": {"name": {"max_length": 5}},
            },
        )
        self.assertEqual(prev_c["error_count"], 1)
        self.assertIn("sınırını aşıyor", prev_c["errors"][0]["message"])

        # 5. Unknown finance transaction kind rejected, never hidden
        tx_bad = "id,date,cur,kind,amt\nE1,2026-11-01,TRY,MYSTERY_FEE,-5.00\n".encode("utf-8")
        sid_tx, _ = file_wizard.create_session(self.db, "tx.csv", tx_bad, target_kind="finance_transactions", channel_id=1)
        prev_tx = file_wizard.update_session_preview(
            self.db, sid_tx, mapping={"fields": {"event_id": "id", "event_date": "date", "currency": "cur", "kind": "kind", "amount": "amt"}, "constants": {"channel": "Trendyol"}},
        )
        self.assertEqual(prev_tx["error_count"], 1)
        self.assertIn("Bilinmeyen hareket türü", prev_tx["errors"][0]["message"])


    def test_sqlite_secure_delete_is_enabled(self):
        with core.connect(self.db) as db:
            self.assertEqual(db.execute("PRAGMA secure_delete").fetchone()[0], 1)

    def test_abandoned_wizard_sessions_expire_after_seven_days(self):
        sid, _ = file_wizard.create_session(
            self.db, "retention.csv", b"sku,name,currency,cost,stock\nR-1,Retention,TRY,1,1\n",
            target_kind="products",
        )
        with core.connect(self.db) as db:
            db.execute(
                "UPDATE wizard_sessions SET created_at=strftime('%Y-%m-%dT%H:%M:%fZ','now','-8 days') WHERE id=?",
                (sid,),
            )
        file_wizard.init(self.db)
        with core.connect(self.db) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM wizard_sessions WHERE id=?", (sid,)).fetchone())

    def test_read_workspace_retains_only_twenty_snapshots(self):
        read_workspace.init(self.db)
        with core.connect(self.db) as db:
            for i in range(25):
                read_workspace._save(db, "api", 1, "products", f"snapshot-{i}", [
                    {"external_id": f"product-{i}", "title": f"Product {i}"}
                ])
            count = db.execute(
                "SELECT COUNT(*) FROM api_read_batches WHERE dataset='api' AND channel_id=1 AND resource='products'"
            ).fetchone()[0]
            oldest = db.execute(
                "SELECT source FROM api_read_batches WHERE dataset='api' AND channel_id=1 AND resource='products' ORDER BY id LIMIT 1"
            ).fetchone()[0]
        self.assertEqual(count, 20)
        self.assertEqual(oldest, "snapshot-5")

class GlobalHTTPAndLocaleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "http.sqlite3"
        core.init(self.db)
        self.access = local_access.LocalAccess()
        self.server = HTTPServer(("127.0.0.1", 0), app.handler_for(self.db, "csrf", 0, access=self.access))
        self.port = self.server.server_port
        self.server.RequestHandlerClass = app.handler_for(self.db, "csrf", self.port, access=self.access)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def req(self, path, fields=None, headers=None, raw_body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = dict(headers or {})
        try:
            if raw_body is not None:
                c.request("POST", path, raw_body, headers=h)
            elif fields is None:
                c.request("GET", path, headers=h)
            else:
                h["Content-Type"] = "application/x-www-form-urlencoded"
                c.request("POST", path, urlencode(fields), headers=h)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def test_auth_csrf_and_full_http_workflow(self):
        for route in ("/channels", "/wizard", "/export", "/channels/profile_export?channel_id=1"):
            self.assertEqual(self.req(route)[0], 401)
        self.assertEqual(self.req("/channels/add", {"csrf": "csrf", "name": "X"})[0], 403)

        st, hdrs, _ = self.req("/login", {"csrf": "csrf", "code": self.access.code})
        self.assertEqual(st, 303)
        cookie = hdrs["Set-Cookie"].split(";", 1)[0]
        auth_hdr = {"Cookie": cookie, "Origin": f"http://127.0.0.1:{self.port}"}

        # Foreign origin blocked
        self.assertEqual(self.req("/channels/add", {"csrf": "csrf", "name": "Evil"}, {"Cookie": cookie, "Origin": "https://evil.example"})[0], 403)

        # Import NordicCraft profile via preview -> commit
        boundary = "----GlobalBoundary777"
        body = _multipart_body(boundary, {"csrf": "csrf", "channel_id": ""}, ("nordic.json", (EXAMPLES / "nordiccraft-profile.json").read_bytes(), "application/json"))
        st, _, html_bytes = self.req("/channels/profile_preview", headers={**auth_hdr, "Content-Type": f"multipart/form-data; boundary={boundary}"}, raw_body=body)
        self.assertEqual(st, 200)
        self.assertIn("NordicCraft EU", html_bytes.decode("utf-8"))

        st, hdrs, _ = self.req(
            "/channels/profile_commit",
            {"csrf": "csrf", "channel_id": "", "profile_json": (EXAMPLES / "nordiccraft-profile.json").read_text(encoding="utf-8"), "create_if_missing": "1"},
            headers=auth_hdr,
        )
        self.assertEqual(st, 303)
        cid = hdrs["Location"].split("channel_id=")[1].split("&")[0]

        # Upload CSV with error -> preview -> fix_row -> commit -> export XLSX
        up_body = _multipart_body(
            boundary,
            {
                "csrf": "csrf", "target_kind": "products", "channel_id": cid,
                "encoding": "cp1252", "delimiter": ";", "decimal_separator": ",",
                "thousands_separator": ".", "date_format": "DD.MM.YYYY",
                "sheet_name": "", "header_row": "1", "data_start_row": "2",
            },
            ("nordic_err.csv", (EXAMPLES / "nordiccraft-products-with-error.csv").read_bytes(), "text/csv"),
        )
        st, hdrs, _ = self.req("/wizard/upload", headers={**auth_hdr, "Content-Type": f"multipart/form-data; boundary={boundary}"}, raw_body=up_body)
        self.assertEqual(st, 303)
        sid = hdrs["Location"].split("session_id=")[1].split("&")[0]

        # Export blocked before price offer exists (required_fields includes price)
        # Map product + offer fields in wizard preview
        st, _, _ = self.req("/wizard/preview", {
            "csrf": "csrf", "session_id": sid, "target_kind": "products", "channel_id": cid,
            "sheet_name": "", "update_mode": "add_only", "decimal_separator": ",", "thousands_separator": ".", "date_format": "DD.MM.YYYY",
            "field_sku": "Artikelnr", "field_name": "Titel", "field_barcode": "EAN", "const_currency": "EUR",
            "field_cost": "Einkaufspreis", "field_stock": "Bestand",
            "field_channel_sku": "ShopID", "field_price": "Verkaufspreis", "field_commission": "Provision",
        }, headers=auth_hdr)
        self.assertEqual(st, 303)
        self.assertEqual(core.read_all(self.db)[0], [])

        # Fix invalid row 3
        st, _, _ = self.req("/wizard/fix_row", {"csrf": "csrf", "session_id": sid, "row_num": "3", "cell_Einkaufspreis": "18,00"}, headers=auth_hdr)
        self.assertEqual(st, 303)

        st, _, _ = self.req("/wizard/commit", {"csrf": "csrf", "session_id": sid}, headers=auth_hdr)
        self.assertEqual(st, 303)
        self.assertEqual(len(core.read_all(self.db)[0]), 3)

        # Download CSV draft
        st, dh, csv_bytes = self.req("/export/download", {"csrf": "csrf", "channel_id": cid, "output_format": "csv", "encoding": "utf-8"}, headers=auth_hdr)
        self.assertEqual(st, 200)
        self.assertIn("attachment;", dh["Content-Disposition"])
        self.assertIn("NC-001", csv_bytes.decode("utf-8"))
        self.assertIn("1.299,50", csv_bytes.decode("utf-8"))

    def test_new_pages_30_locales_contract_and_rtl(self):
        self.addCleanup(i18n.set_language, "tr")
        def render_all():
            return [
                channels_ui.render_channels(self.db, "fixed", demo=True),
                channels_ui.render_wizard(self.db, "fixed", demo=True),
                channels_ui.render_export(self.db, "fixed", demo=True),
            ]
        i18n.set_language("tr")
        baseline = [test_v021.Contract(p).tags for p in render_all()]
        for code, loc in i18n.LOCALES.items():
            with self.subTest(locale=code):
                i18n.set_language(code)
                pages = render_all()
                for idx, p in enumerate(pages):
                    self.assertEqual(test_v021.Contract(p).tags, baseline[idx], f"{code}:{idx}")
                    self.assertIn(f'<html lang="{code}"', p)
                    if code in ("ar", "ur", "fa"):
                        self.assertIn('dir="rtl"', p)


if __name__ == "__main__":
    unittest.main()
