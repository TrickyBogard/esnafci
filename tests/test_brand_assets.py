"""All platform icons derive from the approved Anadolu seal; no downloads."""
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import branding
from brand_assets import render_icon, write_ico, write_icns


class BrandAssetTests(unittest.TestCase):
    def test_packaged_vector_copies_match_canonical_geometry(self):
        expected = branding.svg_markup().encode("utf-8")
        for rel in ("assets/esnafci.svg", "packaging/esnafci.svg", "docs/esnafci.svg"):
            self.assertEqual((ROOT / rel).read_bytes(), expected, rel)

    def test_raster_icon_sizes_and_native_formats(self):
        for n in (16, 32, 48, 128, 256, 1024):
            icon = render_icon(n)
            self.assertEqual(icon.size, (n, n))
            self.assertEqual(icon.mode, "RGBA")
            self.assertEqual(icon.getpixel((0, 0))[3], 0)
            self.assertEqual(icon.getpixel((n//2, n//2))[3], 255)
        with tempfile.TemporaryDirectory() as tmp:
            for name, writer, fmt in (("Esnafci.ico", write_ico, "ICO"), ("Esnafci.icns", write_icns, "ICNS")):
                target = Path(tmp) / name
                writer(target)
                with Image.open(target) as icon:
                    self.assertEqual(icon.format, fmt)
                    icon.load()
                    if fmt == "ICO":
                        self.assertIn((16,16), icon.info["sizes"])
                        self.assertIn((256,256), icon.info["sizes"])

    def test_brand_used_in_all_surfaces(self):
        for path, needle in (
            ("packaging/build_windows.py", '"--icon"'),
            ("packaging/build_macos.py", '"CFBundleIconFile": "Esnafci.icns"'),
            ("packaging/build_extensions.py", "render_icon(n)"),
            ("extension/panel.html", 'src="icon48.png"'),
            ("dashboard_ui.py", 'src="/assets/esnafci.svg"'),
            ("desktop_launch.py", "branding.svg_markup()"),
            ("README.md", 'src="assets/esnafci.svg"'),
        ):
            self.assertIn(needle, (ROOT / path).read_text(encoding="utf-8"), path)
