"""Build an unsigned noarch RPM and source RPM locally (no sudo or downloads)."""
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_metadata import neutral_tar_owner

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.22.1"
RELEASE = "0.3.rc3"
NAME = f"esnafci-{VERSION}"
BUILDHOST = "esnafci-build"
POLICY = ("LICENSE", "NOTICE", "requirements.txt", "PRIVACY.md", "TERMS.md",
          "SECURITY.md", "THIRD_PARTY_NOTICES.md")
DIRECTORIES = ("assets", "samples", "marketplace", "tests/fixtures", "locales", "licenses")


def stage_payload(root, stage):
    """Stage code and public resources only; never include user data or caches."""
    runtime = stage / "opt/esnafci"
    runtime.mkdir(parents=True)
    for path in root.glob("*.py"):
        if path.name != "test_all.py":
            shutil.copy2(path, runtime)
    for name in POLICY:
        shutil.copy2(root / name, runtime)
    for name in DIRECTORIES:
        shutil.copytree(root / name, runtime / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    for source, dest in (
        ("esnafci", "usr/bin/esnafci"),
        ("esnafci.desktop", "usr/share/applications/esnafci.desktop"),
        ("esnafci.svg", "usr/share/icons/hicolor/scalable/apps/esnafci.svg"),
    ):
        target = stage / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / "packaging" / source, target)
    for item in stage.rglob("*"):
        item.chmod(0o755 if item.is_dir() or item == stage / "usr/bin/esnafci" else 0o644)


def rpmbuild_args(top, spec):
    # RPM 4.18 supports both macros without root/fakeroot.
    return ["rpmbuild", "--define", f"_topdir {top}",
            "--define", f"_buildhost {BUILDHOST}",
            "--define", "_srcdefattr (-,root,root)", "-ba", str(spec)]


def verify_rpm_privacy(artifact):
    metadata = subprocess.check_output(
        ["rpm", "-qp", "--qf",
         "%{BUILDHOST}\n[%{FILEUSERNAME}:%{FILEGROUPNAME}\n]", str(artifact)],
        text=True).splitlines()
    if len(metadata) < 2 or metadata[0] != BUILDHOST or any(
            owner != "root:root" for owner in metadata[1:]):
        raise RuntimeError("Non-neutral RPM owner or build host; refusing distribution.")


def main():
    if sys.platform != "linux":
        raise SystemExit("RPM builds require Linux.")
    for program in ("rpmbuild", "rpm"):
        if not shutil.which(program):
            raise SystemExit(f"BLOCKED: {program} is not installed. No packages downloaded.")
    with tempfile.TemporaryDirectory(prefix="esnafci-rpm-") as tmp:
        top = Path(tmp)
        for name in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (top / name).mkdir()
        payload = top / NAME
        stage_payload(ROOT, payload)
        with tarfile.open(top / "SOURCES" / f"{NAME}.tar.gz", "w:gz") as archive:
            archive.add(payload, arcname=NAME, filter=neutral_tar_owner)
        spec = top / "SPECS/esnafci.spec"
        shutil.copyfile(ROOT / "packaging/esnafci.spec.in", spec)
        subprocess.run(rpmbuild_args(top, spec), cwd=top, check=True)
        binary = top / "RPMS/noarch" / f"{NAME}-{RELEASE}.noarch.rpm"
        source = top / "SRPMS" / f"{NAME}-{RELEASE}.src.rpm"
        if not binary.is_file() or not source.is_file():
            raise RuntimeError("Expected binary/source RPM missing")
        metadata = subprocess.check_output(
            ["rpm", "-qp", "--qf", "%{NAME} %{VERSION} %{RELEASE} %{ARCH}", str(binary)],
            text=True).strip()
        if metadata != f"esnafci {VERSION} {RELEASE} noarch":
            raise RuntimeError(f"Unexpected RPM metadata: {metadata}")
        files = set(subprocess.check_output(["rpm", "-qpl", str(binary)], text=True).splitlines())
        for path in ("opt/esnafci/desktop.py", "opt/esnafci/LICENSE",
                     "opt/esnafci/PRIVACY.md", "opt/esnafci/TERMS.md",
                     "opt/esnafci/SECURITY.md", "opt/esnafci/THIRD_PARTY_NOTICES.md",
                     "usr/bin/esnafci", "usr/share/applications/esnafci.desktop"):
            if "/" + path not in files:
                raise RuntimeError(f"Missing RPM payload: {path}")
        for artifact in (binary, source):
            verify_rpm_privacy(artifact)
        out = ROOT / "dist"
        out.mkdir(exist_ok=True)
        for artifact in (binary, source):
            shutil.copy2(artifact, out / artifact.name)
            print(out / artifact.name)
        print("RPM_BUILD_AND_METADATA=PASS; TARGET_INSTALL_TEST=NOT_RUN")


if __name__ == "__main__":
    main()
