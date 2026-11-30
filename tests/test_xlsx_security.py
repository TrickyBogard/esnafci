"""Small, inert XML fixtures. Never use real customer data or network targets."""
import builtins
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import core
import imports

SAMPLE = Path(__file__).resolve().parents[1] / "samples/products-demo.xlsx"
CSV = SAMPLE.with_suffix(".csv")


def worksheet_with_dtd(dtd):
    """Add a tiny DTD declaration to the existing sample without mutating it."""
    buf = io.BytesIO()
    with ZipFile(SAMPLE) as original, ZipFile(buf, "w") as modified:
        for info in original.infolist():
            payload = original.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                # Sample may begin with XML declaration; insert after it.
                split = payload.find(b"?>") + 2 if payload.startswith(b"<?xml") else 0
                payload = payload[:split] + dtd + payload[split:]
            modified.writestr(info, payload)
    return buf.getvalue()


class XLSXSecurityTests(unittest.TestCase):
    def test_missing_dependency_blocks_before_load(self):
        import openpyxl
        real_import = builtins.__import__
        def unavailable(name, *args, **kwargs):
            if name == "defusedxml" or name.startswith("defusedxml."):
                raise ImportError("test: dependency missing")
            return real_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=unavailable), patch.object(openpyxl, "load_workbook") as load:
            with self.assertRaisesRegex(ValueError, "defusedxml"):
                imports.parse("sample.xlsx", SAMPLE.read_bytes())
            load.assert_not_called()
            self.assertEqual(len(imports.parse("sample.csv", CSV.read_bytes())), 3)

    def test_unprotected_runtime_is_blocked(self):
        # Works whether the dependency is available or not; no real XLSX parse.
        import openpyxl
        with patch.object(openpyxl, "DEFUSEDXML", False), patch.object(openpyxl, "load_workbook") as load:
            with self.assertRaisesRegex(ValueError, "defusedxml"):
                imports.parse("sample.xlsx", SAMPLE.read_bytes())
            load.assert_not_called()

    def require_real_backend(self):
        try:
            import defusedxml.ElementTree
        except ImportError:
            self.skipTest("Real defusedxml dependency unavailable")
        # If dependency exists but is not active, this must fail, not skip.
        return imports._safe_xlsx_backend()

    def test_substituted_parser_is_blocked(self):
        openpyxl = self.require_real_backend()
        from openpyxl.xml import functions
        import xml.etree.ElementTree as unprotected
        with patch.object(functions, "iterparse", unprotected.iterparse), patch.object(openpyxl, "load_workbook") as load:
            with self.assertRaisesRegex(ValueError, "defusedxml"):
                imports.parse("sample.xlsx", SAMPLE.read_bytes())
            load.assert_not_called()

    def test_valid_workbook_preserved(self):
        self.require_real_backend()
        self.assertEqual(imports.parse("sample.xlsx", SAMPLE.read_bytes()), imports.parse("sample.csv", CSV.read_bytes()))

    def test_internal_entity_declaration_refused(self):
        self.require_real_backend()
        bad = worksheet_with_dtd(b'<!DOCTYPE worksheet [<!ENTITY marker "small harmless marker">]>')
        with self.assertRaisesRegex(ValueError, "XLSX|Excel"):
            imports.parse("sample.xlsx", bad)

    def test_external_entity_refused_without_mutating_data(self):
        self.require_real_backend()
        with tempfile.TemporaryDirectory() as folder:
            sentinel = Path(folder) / "sentinel.txt"
            sentinel.write_text("synthetic sentinel")
            dtd = f'<!DOCTYPE worksheet [<!ENTITY marker SYSTEM "{sentinel.as_uri()}">]>'.encode()
            db = Path(folder) / "catalog.sqlite3"
            core.init(db)
            core.save_product(db, "KEEP", "Existing", "001", "TRY", "10", "1")
            before = core.read_all(db)
            with self.assertRaisesRegex(ValueError, "XLSX|Excel"):
                imports.import_products(db, "sample.xlsx", worksheet_with_dtd(dtd))
            self.assertEqual(core.read_all(db), before)
            self.assertEqual(sentinel.read_text(), "synthetic sentinel")

if __name__ == "__main__":
    unittest.main()
