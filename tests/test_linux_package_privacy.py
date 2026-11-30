"""Check privacy-safe archive ownership and RPM arguments without requiring RPM."""
import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
from archive_metadata import neutral_tar_owner
import build_rpm


class LinuxPackagePrivacyTests(unittest.TestCase):
    def test_neutral_tar_header_preserves_payload(self):
        info = tarfile.TarInfo("app/example.txt")
        info.uid, info.gid = 1001, 1002
        info.uname, info.gname = "local-builder", "local-group"
        info.pax_headers = {"uid": "1001", "gid": "1002", "uname": "local-builder",
                            "gname": "local-group"}
        info.mode, info.size = 0o755, 5
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as ar:
            ar.addfile(neutral_tar_owner(info), io.BytesIO(b"hello"))
        with tarfile.open(fileobj=io.BytesIO(buffer.getvalue())) as ar:
            m = ar.getmembers()[0]
            self.assertEqual((m.uid,m.gid,m.uname,m.gname),(0,0,"root","root"))
            self.assertEqual(m.mode,0o755)
            self.assertEqual(ar.extractfile(m).read(),b"hello")
            self.assertFalse(set(m.pax_headers) & {"uid","gid","uname","gname"})

    def test_both_tar_recipes_use_filter(self):
        for name in ("build_rpm.py","build_portable.py"):
            self.assertIn("filter=neutral_tar_owner",
                          (ROOT/"packaging"/name).read_text(encoding="utf-8"))

    def test_rpm_macros_and_fail_closed_metadata(self):
        args = build_rpm.rpmbuild_args(Path("/tmp/build"),Path("/tmp/spec"))
        self.assertIn("_buildhost esnafci-build", args)
        self.assertIn("_srcdefattr (-,root,root)", args)
        with patch.object(build_rpm.subprocess,"check_output",return_value="esnafci-build\nroot:root\n"):
            build_rpm.verify_rpm_privacy(Path("example.rpm"))
        for bad in ("machine.local\nroot:root\n", "esnafci-build\nlocal-builder:local-group\n"):
            with patch.object(build_rpm.subprocess,"check_output",return_value=bad):
                with self.assertRaises(RuntimeError):
                    build_rpm.verify_rpm_privacy(Path("example.rpm"))
