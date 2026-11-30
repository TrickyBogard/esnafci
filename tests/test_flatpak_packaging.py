"""Offline checks for the Flatpak recipe; no actual SDK/sandbox execution."""
import hashlib
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import build_flatpak as fp
import host_browser


class FlatpakRecipeTests(unittest.TestCase):
    def test_manifest_is_narrow_and_offline(self):
        manifest = fp.manifests()
        self.assertEqual(manifest["app-id"], fp.APP_ID)
        self.assertEqual(manifest["runtime-version"], "25.08")
        self.assertEqual(manifest["branch"], "stable")
        self.assertEqual(manifest["finish-args"], ["--share=network"])
        module = manifest["modules"][0]
        self.assertTrue(all(s["type"] in {"dir", "file"} for s in module["sources"]))
        pip = module["build-commands"][0]
        for arg in ("--no-index", "--no-deps", "--require-hashes", "--target=/app/lib/esnafci-python"):
            self.assertIn(arg, pip)
        self.assertNotIn("--filesystem=home", str(manifest))
        self.assertNotIn("--filesystem=host", str(manifest))

    def test_staging_preserves_application_and_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            path = fp.stage_metadata(work)
            self.assertTrue(path.is_file())
            payload = work / "payload/opt/esnafci"
            for name in ("desktop.py", "host_browser.py", "LICENSE", "NOTICE", "PRIVACY.md", "TERMS.md", "SECURITY.md"):
                self.assertEqual((payload / name).read_bytes(), (ROOT / name).read_bytes())
            self.assertFalse((payload / "data").exists())
            self.assertIn(f"Icon={fp.APP_ID}", (work / "esnafci.desktop").read_text(encoding="utf-8"))
            self.assertIn("Comment[tr]=", (work / "esnafci.desktop").read_text(encoding="utf-8"))
            self.assertIn('exec /usr/bin/python3 /app/share/esnafci/desktop.py "$@"',
                          (work / "esnafci-launcher").read_text(encoding="utf-8"))

    def test_flatpak_opens_private_file_and_loopback_with_portal_only(self):
        with tempfile.TemporaryDirectory(prefix="esnafci test ") as tmp:
            page = Path(tmp) / "Esnafci.html"
            page.write_text("a synthetic private code", encoding="utf-8")
            with (patch.object(host_browser, "in_flatpak", return_value=True),
                  patch.object(host_browser.webbrowser, "open") as fallback,
                  patch.object(host_browser.subprocess, "run", return_value=Mock(returncode=0)) as runner):
                self.assertTrue(host_browser.open_access_page(page))
                self.assertTrue(host_browser.open_local_browser(8766))
                self.assertEqual([c.args[0] for c in runner.call_args_list], [
                    ["/usr/bin/xdg-open", str(page.resolve())],
                    ["/usr/bin/xdg-open", "http://127.0.0.1:8766"],
                ])
                for call in runner.call_args_list:
                    self.assertEqual(call.kwargs, {
                        "stdin": subprocess.DEVNULL, "timeout": 30, "check": False})
                fallback.assert_not_called()

    def test_flatpak_handoff_fails_closed(self):
        with (patch.object(host_browser, "in_flatpak", return_value=True),
              patch.object(host_browser.webbrowser, "open") as fallback,
              patch.object(host_browser.subprocess, "run") as runner):
            runner.return_value = Mock(returncode=4)
            self.assertFalse(host_browser.open_local_browser(8766))
            for exc in (FileNotFoundError(), subprocess.TimeoutExpired("xdg-open", 30)):
                runner.side_effect = exc
                self.assertFalse(host_browser.open_local_browser(8766))
            fallback.assert_not_called()

    def test_wheel_digest_verified_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            wheels = Path(tmp)
            path = wheels / "example-1.2.3-py3-none-any.whl"
            path.write_bytes(b"synthetic wheel")
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            pins = {"example": "1.2.3"}
            metadata = {"example": {"info": {"version": "1.2.3"}, "urls": [
                {"filename": path.name, "packagetype": "bdist_wheel",
                 "digests": {"sha256": expected}, "yanked": False}]}}
            self.assertEqual(fp.verify_wheels(pins, wheels, metadata)[0]["sha256"], expected)
            stray = wheels / "stray.whl"
            stray.write_bytes(b"unapproved")
            with self.assertRaises(ValueError):
                fp.verify_wheels(pins, wheels, metadata)
            stray.unlink()
            path.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                fp.verify_wheels(pins, wheels, metadata)

    def test_finished_metadata_rejects_extra_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / "metadata"
            base = (f"[Application]\nname={fp.APP_ID}\ncommand=esnafci\n"
                    f"runtime={fp.RUNTIME}/{fp.ARCH}/{fp.BRANCH}\n"
                    "[Context]\nshared=network;\n")
            meta.write_text(base, encoding="utf-8")
            fp.validate_finished_metadata(meta)
            for addition in (
                "filesystems=home;\n", "sockets=x11;\n", "devices=all;\n",
                "[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n",
            ):
                meta.write_text(base + addition, encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    fp.validate_finished_metadata(meta)

    def test_smoke_exit_waits_without_terminating_builder(self):
        child = Mock()
        for status in (0, 124, 130):
            child.wait.return_value = status
            with patch.object(fp.os, "killpg", create=True) as kill:
                fp.wait_for_smoke_exit(child)
                kill.assert_not_called()
        child.wait.return_value = 1
        with self.assertRaises(RuntimeError):
            fp.wait_for_smoke_exit(child)
