"""AppImage recipe and frozen-host-browser regression tests (no network or native tools)."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import host_browser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import build_appimage as ai


class AppImageRecipeTests(unittest.TestCase):
    def test_release_digest_fail_closed(self):
        fake_digest = "a" * 64
        r = {"tag_name": "tag", "draft": False, "prerelease": False,
             "assets": [{"name": "binary", "digest": "sha256:" + fake_digest}]}
        self.assertEqual(ai.release_asset(r, "tag", "binary"), fake_digest)
        for bad in (
            {**r, "tag_name": "latest"},
            {**r, "draft": True},
            {**r, "prerelease": True},
            {**r, "assets": []},
            {**r, "assets": [{"name": "binary", "digest": None}]},
            {**r, "assets": r["assets"] * 2},
        ):
            with self.assertRaises(ValueError):
                ai.release_asset(bad, "tag", "binary")

    def test_relocatable_appdir_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            appdir = Path(tmp) / "Esnafci space & quote ' AppDir"
            if os.name == "nt":
                # Windows is not an AppImage build host; avoid Windows symlink privilege.
                with patch("pathlib.Path.symlink_to"):
                    ai.appdir_metadata(ROOT, appdir)
            else:
                ai.appdir_metadata(ROOT, appdir)
                self.assertEqual(os.readlink(appdir / ".DirIcon"), "esnafci.svg")
            self.assertIn("Exec=esnafci", (appdir / "esnafci.desktop").read_text(encoding="utf-8"))
            self.assertIn("Comment[tr]=", (appdir / "esnafci.desktop").read_text(encoding="utf-8"))
            self.assertTrue((appdir / "esnafci.svg").is_file())
            if os.name == "posix":
                fake = appdir / "usr/bin/esnafci-bin/Esnafci"
                fake.parent.mkdir()
                fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
                fake.chmod(0o755)
                value = "special & quote ' arg"
                output = subprocess.check_output([str(appdir / "AppRun"), value], text=True)
                self.assertEqual(output, value + "\n")

    def test_unused_readline_must_not_be_bundled(self):
        recipe = (ROOT / "packaging/build_appimage.py").read_text(encoding="utf-8")
        self.assertIn('"--exclude-module", "readline"', recipe)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "libpython3.12.so").touch()
            ai.validate_frozen_payload(root)
            for name in ("libreadline.so.8", "readline.cpython-312-x86_64-linux-gnu.so"):
                (root / name).touch()
                with self.assertRaises(RuntimeError):
                    ai.validate_frozen_payload(root)
                (root / name).unlink()

    def test_frozen_browser_restores_host_and_bundle_library_paths(self):
        with patch.object(sys, "platform", "linux"), patch.object(sys, "frozen", True, create=True):
            with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/bundle", "LD_LIBRARY_PATH_ORIG": "/host"}, clear=True):
                def browser(url, **kwargs):
                    self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/host")
                    self.assertEqual(url, "http://127.0.0.1:8766")
                    return True
                with patch.object(host_browser.webbrowser, "open", side_effect=browser):
                    self.assertTrue(host_browser.open_local_browser(8766))
                self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/bundle")
            with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/bundle"}, clear=True):
                with self.assertRaises(OSError):
                    with host_browser.host_library_path():
                        self.assertNotIn("LD_LIBRARY_PATH", os.environ)
                        raise OSError("fixture")
                self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/bundle")

    def test_unfrozen_host_path_is_unchanged(self):
        with patch.object(sys, "platform", "linux"), patch.object(sys, "frozen", False, create=True):
            with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/original"}, clear=True):
                with host_browser.host_library_path():
                    self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/original")
