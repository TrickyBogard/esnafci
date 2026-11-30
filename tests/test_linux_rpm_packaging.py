"""Offline RPM recipe tests; these do not claim a real RPM build or installation."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_rpm", ROOT / "packaging/build_rpm.py")
rpm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rpm)


class RpmPackagingTests(unittest.TestCase):
    def test_staged_payload_and_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "package"
            rpm.stage_payload(ROOT, stage)
            runtime = stage / "opt/esnafci"
            for name in rpm.POLICY:
                self.assertEqual((runtime / name).read_bytes(), (ROOT / name).read_bytes())
            for name in rpm.DIRECTORIES:
                self.assertTrue((runtime / name).is_dir(), name)
            self.assertTrue((runtime / "desktop.py").is_file())
            self.assertFalse((runtime / "test_all.py").exists())
            self.assertFalse((runtime / "data").exists())
            self.assertFalse(any(runtime.rglob("*.pyc")))
            self.assertFalse(any(runtime.rglob("*.sqlite3")))
            self.assertEqual((stage / "usr/bin/esnafci").read_bytes(),
                             (ROOT / "packaging/esnafci").read_bytes())

    def test_spec_noarch_unprivileged_build_and_dependencies(self):
        s = (ROOT / "packaging/esnafci.spec.in").read_text(encoding="utf-8")
        for field in ("BuildArch: noarch", "Requires: python3 >= 3.10",
                      "Requires: python3dist(pillow)", "Requires: python3dist(openpyxl)",
                      "Requires: python3dist(defusedxml)", "Conflicts: commerce-hub",
                      "%license /opt/esnafci/licenses"):
            self.assertIn(field, s)
        for scriptlet in ("%post", "%pre", "%postun", "%preun"):
            self.assertNotIn(scriptlet, {line.split()[0] for line in s.splitlines() if line.strip()})
