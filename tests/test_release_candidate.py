"""Release-candidate consistency checks for RC2 version, macOS/Windows packaging, OS skips, and CI workflow."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _load(rel_path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReleaseCandidateTests(unittest.TestCase):
    def test_release_version_consistent_across_packaging(self):
        expected_pkg = "0.22.1-rc3"
        self.assertIn(f'VERSION="{expected_pkg}"', (ROOT / "verify_linux.py").read_text(encoding="utf-8"))
        self.assertIn(f'VERSION="{expected_pkg}"', (ROOT / "packaging/build_portable.py").read_text(encoding="utf-8"))
        self.assertIn(f'VERSION="{expected_pkg}"', (ROOT / "packaging/install_user.py").read_text(encoding="utf-8"))
        self.assertIn(f'VERSION = "{expected_pkg}"', (ROOT / "packaging/build_macos.py").read_text(encoding="utf-8"))
        deb = (ROOT / "packaging/build_deb.py").read_text(encoding="utf-8")
        self.assertIn("Version: 0.22.1~rc3", deb)
        self.assertIn("Package: esnafci", deb)
        self.assertIn("Conflicts: commerce-hub", deb)
        self.assertIn("Replaces: commerce-hub", deb)
        self.assertIn(f"esnafci_{expected_pkg}_all.deb", deb)
        iss = (ROOT / "packaging/Esnafci.iss").read_text(encoding="utf-8")
        self.assertIn("AppVersion=0.22.1-rc3", iss)

    def test_extension_manifests_least_privilege(self):
        mod = _load("packaging/build_extensions.py", "build_ext")
        for target in ("chromium", "firefox", "opera"):
            m = mod.manifest(target)
            self.assertEqual(m["manifest_version"], 3)
            self.assertEqual(m["name"], "Esnafci")
            self.assertEqual(m["action"]["default_title"], "Esnafci")
            self.assertEqual(m["version"], "0.22.1")
            self.assertNotIn("host_permissions", m)
            self.assertNotIn("content_scripts", m)
            self.assertNotIn("background", m)
            csp = m["content_security_policy"]["extension_pages"]
            self.assertIn("script-src 'self'", csp)
            self.assertIn("connect-src 'none'", csp)
            if target == "chromium":
                self.assertEqual(m["permissions"], ["sidePanel"])
            else:
                self.assertNotIn("permissions", m)
                self.assertIn("sidebar_action", m)
            if target == "firefox":
                self.assertEqual(m["browser_specific_settings"]["gecko"]["id"], "commerce-hub@trickybogard")
                self.assertEqual(m["browser_specific_settings"]["gecko"]["data_collection_permissions"]["required"], ["none"])

    def test_ci_workflow_pins_actions_and_covers_platforms(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", ci)
        self.assertIn("ubuntu-latest", ci)
        self.assertIn("windows-latest", ci)
        self.assertIn("macos-15", ci)
        self.assertIn("macos-15-intel", ci)
        self.assertIn("plutil -lint dist/Esnafci.app/Contents/Info.plist", ci)
        self.assertIn("packaging/smoke_windows.py dist/Esnafci.exe --portable-only", ci)
        self.assertNotIn("ISCC.exe is required", ci)
        uses = re.findall(r"uses:\s*([^\s#]+)", ci)
        self.assertGreaterEqual(len(uses), 8)
        for ref in uses:
            self.assertRegex(ref, r"^actions/[a-z-]+@[0-9a-f]{40}$", ref)

    def test_privacy_terms_and_security_docs_ship_with_all_packages(self):
        for rel in (
            "packaging/build_deb.py",
            "packaging/build_extensions.py",
            "packaging/build_windows.py",
            "packaging/build_macos.py",
        ):
            source = (ROOT / rel).read_text(encoding="utf-8")
            for doc in ("PRIVACY.md", "TERMS.md", "SECURITY.md"):
                self.assertIn(doc, source, f"{rel} must bundle {doc}")

    def test_native_builds_include_complete_pillow_wheel_license(self):
        native_licenses = _load("packaging/native_licenses.py", "native_licenses")
        notice = native_licenses.pillow_license_path()
        self.assertTrue(notice.is_file())
        self.assertGreater(notice.stat().st_size, 1000)
        windows = (ROOT / "packaging/build_windows.py").read_text(encoding="utf-8")
        macos = (ROOT / "packaging/build_macos.py").read_text(encoding="utf-8")
        self.assertIn("pillow_license_path", windows)
        self.assertIn("Pillow-wheel-LICENSE.txt", windows)
        self.assertIn("pillow_license_path", macos)
        self.assertIn("Pillow-wheel-LICENSE.txt", macos)

    def test_native_upstream_notices_are_preserved_byte_for_byte(self):
        expected = {
            "CPython-3.14.10-LICENSE.txt": "20cf39097c68baa17cc566b64e76d34ebf034044",
            "CPython-3.14.10-NOTICES.txt": "56073c9118f672e29917f0eaea7073edf253d884",
            "CPython-3.12.3-LICENSE.txt": "f26bcf4d2de6eb136e31006ca3ab447d5e488adf",
            "CPython-3.12.3-NOTICES.txt": "21dbd8ebf4338832fbcb807a499915fa9ffbf1cf",
            "OpenSSL-3.5.9-LICENSE.txt": "49cc83d2ee29d13453188217f0e4edd70c7f842f",
        }
        for name, digest in expected.items():
            data = (ROOT / "licenses" / name).read_bytes()
            blob = b"blob " + str(len(data)).encode() + b"\0" + data
            self.assertEqual(hashlib.sha1(blob).hexdigest(), digest, name)

    def test_windows_portable_zip_contains_policy_docs_and_wheel_license(self):
        import zipfile
        win = _load("packaging/build_windows.py", "build_windows")
        docs = ("LICENSE", "NOTICE", "PRIVACY.md", "TERMS.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("dist", "assets", "samples", "tests/fixtures", "locales", "licenses"):
                (root / directory).mkdir(parents=True)
            for doc in docs:
                (root / doc).write_text(doc, encoding="utf-8")
            (root / "licenses/project.txt").write_text("license", encoding="utf-8")
            (root / "licenses/nested").mkdir()
            (root / "licenses/nested/source.txt").write_text("nested notice", encoding="utf-8")
            wheel = root / "wheel-license"
            wheel.write_bytes(b"wheel license test fixture")
            def mock_freeze(args, **kwargs):
                if args[2] == "PyInstaller":
                    self.assertIn("a.binaries = [entry", (root / "build/Esnafci.spec").read_text(encoding="utf-8"))
                    (root / "dist/Esnafci.exe").write_bytes(b"mock executable; not a native build")
                    return
                data_args = [args[i + 1] for i, value in enumerate(args) if value == "--add-data"]
                source, dest = next(value.rsplit(os.pathsep, 1) for value in data_args if "Pillow-wheel-LICENSE.txt" in value)
                self.assertEqual(dest, "licenses")
                self.assertEqual(Path(source).read_bytes(), wheel.read_bytes())
                (root / "build/Esnafci.spec").write_text("pyz = PYZ(a.pure)", encoding="utf-8")
            with patch.object(win, "ROOT", root), patch.object(win, "pillow_license_path", return_value=wheel), patch.object(win.subprocess, "run", side_effect=mock_freeze), patch.object(win, "verify_no_microsoft_runtime") as verify:
                win.build()
                verify.assert_called_once_with(root / "dist/Esnafci.exe")
            with zipfile.ZipFile(root / "dist/Esnafci-Windows-portable.zip") as bundle:
                self.assertIsNone(bundle.testzip())
                for doc in docs:
                    self.assertEqual(bundle.read(doc), doc.encode("utf-8"))
                self.assertEqual(bundle.read("licenses/Pillow-wheel-LICENSE.txt"), wheel.read_bytes())
                self.assertEqual(bundle.read("licenses/project.txt"), b"license")
                self.assertEqual(bundle.read("licenses/nested/source.txt"), b"nested notice")

    def test_windows_spec_excludes_microsoft_runtime(self):
        from types import SimpleNamespace
        win = _load("packaging/build_windows.py", "build_windows")
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "Esnafci.spec"
            spec.write_text("pyz = PYZ(a.pure)", encoding="utf-8")
            win.filter_spec(spec)
            runtime = [("VCRUNTIME140.dll", "", "BINARY"),
                       ("native\\vcruntime140_1.dll", "", "BINARY"),
                       ("folder/msvcp140.dll", "", "BINARY"),
                       ("UCRTBASE.dll", "", "BINARY"),
                       ("api-ms-win-crt-runtime-l1-1-0.dll", "", "BINARY"),
                       ("native\\api-ms-win-core-console-l1-1-0.dll", "", "BINARY"),
                       ("ext-ms-win-ntuser-window-l1-1-0.dll", "", "BINARY"),
                       ("msvcrt.dll", "", "BINARY")]
            safe = [("python314.dll", "", "BINARY"), ("_ssl.pyd", "", "BINARY"),
                    ("libcrypto-3.dll", "", "BINARY")]
            a = SimpleNamespace(binaries=runtime + safe, datas=runtime + safe, pure=[])
            exec(spec.read_text(encoding="utf-8"), {"a": a, "PYZ": lambda x: x})
            self.assertEqual(a.binaries, safe)
            self.assertEqual(a.datas, safe)
            self.assertTrue(all(win.is_microsoft_runtime(x[0]) for x in runtime))
            self.assertFalse(any(win.is_microsoft_runtime(x[0]) for x in safe))
            spec.write_text("unexpected template", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                win.filter_spec(spec)

    def test_macos_info_plist_version_fields(self):
        mac = _load("packaging/build_macos.py", "build_macos")
        plist = mac.info_plist()
        self.assertRegex(plist["CFBundleShortVersionString"], r"^\d+\.\d+\.\d+$")
        self.assertRegex(plist["CFBundleVersion"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(plist["CFBundleExecutable"], "Esnafci")
        self.assertEqual(plist["CFBundleIdentifier"], "io.github.trickybogard.commercehub")
        self.assertEqual(plist["CFBundleGetInfoString"], "Esnafci 0.22.1-rc3")
        with self.assertRaises(ValueError):
            mac.info_plist(bundle_version="0.22.1-rc3")

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_macos_launcher_passes_special_paths_safely_without_terminal(self):
        mac = _load("packaging/build_macos.py", "build_macos")
        script = mac.launcher_script()
        self.assertNotIn("osascript", script)
        self.assertNotIn("Terminal", script)
        with tempfile.TemporaryDirectory() as tmp:
            for folder in ("App With Spaces", "Seller's 'Quoted' App", 'Double "Quote" & $DOLLAR', "Backtick `id` ğüşıöç"):
                with self.subTest(folder=folder):
                    contents = Path(tmp) / folder / "Esnafci.app" / "Contents"
                    entry = contents / "MacOS" / "Esnafci"
                    binary = contents / "Resources" / "EsnafciBin" / "EsnafciBin"
                    for path in (entry, binary):
                        path.parent.mkdir(parents=True, exist_ok=True)
                    entry.write_text(script, encoding="utf-8")
                    binary.write_text("#!/bin/sh\nprintf 'DIRECT_OK:%s\\n' \"$*\"\n", encoding="utf-8")
                    for path in (entry, binary):
                        path.chmod(0o755)
                    for args in ([], ["--demo"]):
                        result = subprocess.run([str(entry), *args], stdin=subprocess.DEVNULL,
                                                capture_output=True, text=True, check=True)
                        self.assertEqual(result.stdout.strip(), "DIRECT_OK:" + " ".join(args))

    def test_smoke_migration_core_resolution(self):
        mig = _load("packaging/smoke_migration.py", "smoke_migration")
        with tempfile.TemporaryDirectory() as tmp:
            app_bin = Path(tmp) / "Esnafci.app/Contents/MacOS/Esnafci"
            app_bin.parent.mkdir(parents=True)
            app_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            self.assertEqual(mig.resolve_core_dir(app_bin), ROOT)
            deb_entry = Path(tmp) / "opt/esnafci/desktop.py"
            deb_entry.parent.mkdir(parents=True)
            (deb_entry.parent / "core.py").write_text("# core\n", encoding="utf-8")
            deb_entry.write_text("# desktop\n", encoding="utf-8")
            self.assertEqual(mig.resolve_core_dir(deb_entry), deb_entry.parent.resolve())
            if os.name == "posix":
                alias = Path(tmp) / "alias"
                alias.symlink_to(deb_entry.parent, target_is_directory=True)
                self.assertEqual(mig.resolve_core_dir(alias / "desktop.py"), deb_entry.parent.resolve())

    def test_test_runner_utf8_stdio(self):
        import io
        ta = _load("test_all.py", "test_all_utf8")
        for name in ("stdout", "stderr"):
            with self.subTest(name=name):
                raw = io.BytesIO()
                wrapped = io.TextIOWrapper(raw, encoding="cp1252")
                with patch.object(sys, name, wrapped):
                    ta.configure_stdio()
                    wrapped.write("GetirÇarşı / Çiçeksepeti / örnek")
                    wrapped.flush()
                    self.assertEqual(wrapped.encoding, "utf-8")
                    self.assertEqual(raw.getvalue().decode("utf-8"), "GetirÇarşı / Çiçeksepeti / örnek")

    def test_macos_dmg_retries_only_resource_busy_and_keeps_zip_fallback(self):
        mac = _load("packaging/build_macos.py", "build_macos_dmg")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "Esnafci.app"
            app.mkdir()
            (app / "marker").write_text("bundle", encoding="utf-8")
            dmg = root / "candidate.dmg"
            results = [1, 0]
            def transient(cmd, **kwargs):
                if cmd[1] == "verify":
                    return subprocess.CompletedProcess(cmd, 0)
                stage = Path(cmd[cmd.index("-srcfolder") + 1])
                self.assertEqual((stage / "Esnafci.app/marker").read_text(encoding="utf-8"), "bundle")
                code = results.pop(0)
                dmg.write_bytes(b"partial" if code else b"image")
                return subprocess.CompletedProcess(cmd, code, stdout="", stderr="Resource busy" if code else "")
            with patch.object(mac.shutil, "which", return_value="/usr/bin/hdiutil"), patch.object(mac.time, "sleep"), patch.object(mac.subprocess, "run", side_effect=transient):
                self.assertEqual(mac._create_dmg(app, dmg), "PASS")
            self.assertEqual(dmg.read_bytes(), b"image")
            busy = subprocess.CompletedProcess([], 1, stdout="", stderr="Resource busy")
            with patch.object(mac.shutil, "which", return_value="/usr/bin/hdiutil"), patch.object(mac.time, "sleep"), patch.object(mac.subprocess, "run", return_value=busy) as run:
                self.assertEqual(mac._create_dmg(app, dmg), "NOT_CREATED_RESOURCE_BUSY")
                self.assertEqual(run.call_count, 3)
                self.assertFalse(dmg.exists())
            bad = subprocess.CompletedProcess([], 1, stdout="", stderr="invalid argument")
            with patch.object(mac.shutil, "which", return_value="/usr/bin/hdiutil"), patch.object(mac.subprocess, "run", return_value=bad) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    mac._create_dmg(app, dmg)
                self.assertEqual(run.call_count, 1)
    
    def test_windows_smoke_rejects_missing_setup_or_uninstaller(self):
        win = _load("packaging/smoke_windows.py", "smoke_windows")
        with tempfile.TemporaryDirectory() as tmp:
            fake_exe = Path(tmp) / "Esnafci.exe"
            fake_exe.write_bytes(b"MZ")
            missing_setup = str(Path(tmp) / "missing.exe")
            with patch.object(win, "_is_windows", return_value=True), patch.object(win, "verify_exe") as v_exe:
                with patch.object(sys, "argv", ["smoke_windows.py", str(fake_exe), "--setup", missing_setup]):
                    self.assertEqual(win.main(), 1)
                with patch.object(sys, "argv", ["smoke_windows.py", str(fake_exe)]):
                    self.assertEqual(win.main(), 1)
                with patch.object(sys, "argv", ["smoke_windows.py", str(fake_exe), "--portable-only"]):
                    self.assertEqual(win.main(), 0)
                self.assertEqual(v_exe.call_count, 3)
            with self.assertRaises(FileNotFoundError):
                win.verify_installer(Path(tmp) / "missing-setup.exe")
            # Missing unins*.exe must fail, never PASS
            setup = Path(tmp) / "Esnafci-Setup.exe"
            setup.write_bytes(b"MZ")
            def fake_run(cmd, **kwargs):
                if str(cmd[0]) == str(setup):
                    d = next(a[5:] for a in cmd if str(a).startswith("/DIR="))
                    Path(d).mkdir(parents=True, exist_ok=True)
                    (Path(d) / "Esnafci.exe").write_bytes(b"MZ")
                elif len(cmd) >= 3 and cmd[1] == "-c":
                    db_path = Path(cmd[-1])
                    db_path.parent.mkdir(parents=True, exist_ok=True)
                    db_path.write_bytes(b"sqlite")
                return subprocess.CompletedProcess(cmd, 0)
            with patch.object(win.subprocess, "run", side_effect=fake_run):
                with self.assertRaisesRegex(FileNotFoundError, "Uninstaller"):
                    win.verify_installer(setup)

    def test_all_skip_allowlist_rules(self):
        ta = _load("test_all.py", "test_all_mod")
        class FakeTest:
            def __init__(self, tid): self._tid = tid
            def id(self): return self._tid
        # Dependency skips must NEVER be allowed
        allowed, bad = ta.classify_skips([(FakeTest("test_xlsx_security.XLSXSecurityTests.test_valid"), "Real defusedxml dependency unavailable")])
        self.assertEqual(allowed, [])
        self.assertEqual(len(bad), 1)
        # Linux XDG skip is rejected on Linux, allowed on Windows/macOS
        with patch.object(ta.os, "name", "posix"), patch.object(ta.sys, "platform", "linux"):
            a, b = ta.classify_skips([
                (FakeTest("test_v019.TestRelease.test_data_path"), "Linux XDG path"),
                (FakeTest("test_v019.TestRelease.test_windows_data_path"), "Windows path"),
                (FakeTest("test_v019.TestRelease.test_macos_data_path"), "macOS path"),
            ])
            self.assertEqual(len(a), 2)
            self.assertEqual(len(b), 1)
        with patch.object(ta.os, "name", "nt"), patch.object(ta.sys, "platform", "win32"):
            a, b = ta.classify_skips([
                (FakeTest("test_v012.PrivateDB.test_new_database_and_folder"), "POSIX permissions"),
                (FakeTest("test_release_candidate.ReleaseCandidateTests.test_macos_launcher_passes_special_paths_safely_without_terminal"), "POSIX permissions"),
                (FakeTest("test_v019.TestRelease.test_data_path"), "Linux XDG path"),
                (FakeTest("test_v019.TestRelease.test_macos_data_path"), "macOS path"),
            ])
            self.assertEqual(len(a), 4)
            self.assertEqual(b, [])

    def test_requirements_pinned(self):
        reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for pin in ("openpyxl==3.1.5", "et-xmlfile==2.0.0", "defusedxml==0.7.1", "Pillow==13.0.0"):
            self.assertIn(pin, reqs)


if __name__ == "__main__":
    unittest.main()
