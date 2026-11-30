"""Exercise the actual detail pages in all 30 locales, not only the menu."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import core
import demo_data
import i18n
import product_studio
import test_v021

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("desktop_seed", ROOT/"packaging/build_desktop_core.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


class DesktopCoreLocaleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"demo.sqlite3"
        demo_data.populate(self.path)
        product_studio.populate_demo(self.path)
        core.save_product(self.path,"X-KEEP","Ürün adı <img onerror=x>","0000123","TRY","10.25","3")
        self.addCleanup(i18n.set_language, "tr")

    pages = test_v021.DesktopLocalizationTests.pages

    def test_seed_overlays_reproducible_and_nonempty(self):
        built = seed.seed_overlays()
        self.assertEqual(set(built),set(i18n.LOCALES)-{"tr","en"})
        for code,mapping in built.items():
            self.assertGreaterEqual(len(mapping),95)
            self.assertTrue(set(mapping)<=set(i18n.DETAIL_OVERLAYS[code]))
            self.assertLessEqual(len(i18n.DETAIL_OVERLAYS[code]),len(i18n.DETAIL_EN))
            for source,value in mapping.items():
                self.assertEqual(seed.TAG.findall(i18n.DETAIL_EN[source]),seed.TAG.findall(value))
                self.assertNotEqual(value,i18n.DETAIL_EN[source])
        self.assertEqual(seed.translate_fragment("<code>Save</code><button>Save</button>",{"Save":"Test"}),"<code>Save</code><button>Test</button>")
        self.assertEqual(seed.translate_fragment('<option>Save</option>',{"Save":"Test"}),'<option>Save</option>')
        self.assertEqual(seed.translate_fragment('<a href="/Save">Save</a>',{"Save":"Test"}),'<a href="/Save">Test</a>')

    def test_all_detail_pages_preserve_form_and_data(self):
        i18n.set_language("en")
        baseline = self.pages()
        protocols = [test_v021.Contract(page).tags for page in baseline]
        for code in i18n.LOCALES:
            with self.subTest(locale=code):
                i18n.set_language(code)
                pages = self.pages()
                for idx,page in enumerate(pages):
                    self.assertEqual(test_v021.Contract(page).tags,protocols[idx],f"{code} page {idx}")
                self.assertIn("Ürün adı &lt;img onerror=x&gt;",pages[0])
                self.assertIn("0000123",pages[0])
                self.assertIn("X-KEEP",pages[0])
                self.assertNotIn("<img onerror=x>",pages[0])
                if code not in {"tr","en"}:
                    label = seed.glossary()[code]["Central product catalog"]
                    self.assertIn(label,pages[0])
                    self.assertIn(i18n.LOCALES[code]["messages"]["partial"],pages[0])

    def test_full_30_locale_coverage_rtl_and_js_feedback(self):
        for code,loc in i18n.LOCALES.items():
            with self.subTest(locale=code):
                i18n.set_language(code)
                self.assertTrue(i18n.detail_complete(code),code)
                self.assertEqual(i18n.detail_language(),code)
                self.assertEqual(i18n.detail_direction(),loc["dir"])
                if code not in ("tr","en"):
                    self.assertEqual(set(i18n.DETAIL_OVERLAYS[code]),set(i18n.DETAIL_EN))
                js_msgs=i18n.js_messages()
                self.assertEqual(len(js_msgs),17)
                self.assertTrue(all(isinstance(v,str) and v.strip() for v in js_msgs.values()))
                for ph in ("{maxFiles}","{maxFileMB}","{maxTotalMB}"):
                    self.assertIn(ph,js_msgs["maxFiles"])
                fb=i18n.feedback("3 yeni ürün aktarıldı.")
                self.assertIn("3",fb)
                if code!="tr":
                    self.assertNotEqual(fb,"3 yeni ürün aktarıldı.")
                page=self.pages()[0]
                self.assertIn('<html lang="'+code+'"',page)
                if code!="tr":
                    self.assertIn(f'lang="{code}" dir="{loc["dir"]}"',page)
                if code in ("ar","ur","fa"):
                    self.assertIn('<html lang="'+code+'" dir="rtl"',page)

if __name__=="__main__":
    unittest.main()
