"""Local unsigned native Linux x86_64 AppImage candidate.

Downloads only fixed public upstream releases when explicitly requested; validates
GitHub's published SHA-256 before executing a tool. No sudo, CI or publication.
"""
import argparse
import base64
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from native_licenses import pillow_license_path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.22.1-rc3"
ARCH = "x86_64"
TOOL = ("AppImage/appimagetool", "1.9.1", "appimagetool-x86_64.AppImage")
RUNTIME = ("AppImage/type2-runtime", "20251108", "runtime-x86_64")
POLICY = ("LICENSE", "NOTICE", "PRIVACY.md", "TERMS.md", "SECURITY.md",
          "THIRD_PARTY_NOTICES.md", "requirements.txt")
RESOURCES = ("assets", "samples", "tests/fixtures", "locales", "licenses")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def release_asset(release, tag, name):
    """Fail closed for missing/ambiguous assets or absent API digest."""
    if release.get("tag_name") != tag or release.get("draft") or release.get("prerelease"):
        raise ValueError("Unexpected or non-final upstream release")
    matches = [asset for asset in release.get("assets", []) if asset.get("name") == name]
    if len(matches) != 1:
        raise ValueError("Expected exactly one upstream asset")
    asset = matches[0]
    expected = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
        raise ValueError("Upstream release does not supply a SHA-256 digest")
    return expected.split(":", 1)[1]


def fetch_asset(destination, source):
    repo, tag, name = source
    release = json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{repo}/releases/tags/{tag}"], text=True))
    expected = release_asset(release, tag, name)
    subprocess.run(["gh", "release", "download", tag, "--repo", repo,
                    "--pattern", name, "--dir", str(destination)], check=True)
    path = destination / name
    if not path.is_file() or digest(path) != expected:
        raise RuntimeError(f"Upstream SHA-256 mismatch: {name}")
    return path, {"repository": repo, "tag": tag, "asset": name, "sha256": expected}


def fetch_runtime_license(destination):
    repo, tag, _ = RUNTIME
    item = json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{repo}/contents/LICENSE?ref={tag}"], text=True))
    if item.get("type") != "file" or item.get("encoding") != "base64":
        raise RuntimeError("Runtime license unavailable")
    content = base64.b64decode(item["content"])
    blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
    if blob != item.get("sha") or len(content) < 100:
        raise RuntimeError("Runtime license content verification failed")
    target = destination / "AppImage-runtime-LICENSE.txt"
    target.write_bytes(content)
    return target


def check_pins():
    result = {}
    for filename in ("requirements.txt", "requirements-native-build.txt"):
        for line in (ROOT / filename).read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            name, expected = line.strip().split("==", 1)
            actual = importlib.metadata.version(name)
            if actual != expected:
                raise RuntimeError(f"Dependency pin mismatch: {name} {actual} != {expected}")
            result[name] = actual
    return result


def appdir_metadata(root, appdir):
    """A real AppDir; only metadata and a relocatable entry point."""
    appdir.mkdir(parents=True, exist_ok=True)
    launcher = appdir / "AppRun"
    launcher.write_text(
        '#!/bin/sh\nHERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1\n'
        'exec "$HERE/usr/bin/esnafci" "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    wrapper = appdir / "usr/bin/esnafci"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text(
        '#!/bin/sh\nHERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1\n'
        'exec "$HERE/esnafci-bin/Esnafci" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    desktop = (root / "packaging/esnafci.desktop").read_text(encoding="utf-8")
    (appdir / "esnafci.desktop").write_text(
        desktop + f"X-AppImage-Version={VERSION}\n", encoding="utf-8")
    shutil.copy2(root / "packaging/esnafci.svg", appdir / "esnafci.svg")
    (appdir / ".DirIcon").symlink_to("esnafci.svg")


def validate_frozen_payload(payload):
    """Fail closed if the unused interactive Readline module/library is collected."""
    unexpected = [str(path.relative_to(payload)) for path in payload.rglob("*")
                  if (path.is_file() or path.is_symlink())
                  and re.match(r"^(?:lib)?readline(?:[.-]|$)", path.name, re.I)]
    if unexpected:
        raise RuntimeError("Unexpected Readline in AppImage payload: " + ", ".join(unexpected))


def build(tool, runtime, runtime_license, provenance, work, dependencies):
    appdir = work / "Esnafci.AppDir"
    appdir_metadata(ROOT, appdir)
    native = work / "frozen"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--onedir", "--console", "--name", "Esnafci", "--distpath", str(native),
            "--workpath", str(work / "pyinstaller-work"), "--specpath", str(work),
            "--collect-all", "PIL", "--collect-all", "openpyxl",
            "--collect-all", "defusedxml", "--collect-all", "et_xmlfile",
            "--exclude-module", "readline"]
    for directory in RESOURCES:
        args += ["--add-data", str(ROOT / directory) + os.pathsep + directory]
    for document in POLICY:
        args += ["--add-data", str(ROOT / document) + os.pathsep + "."]
    notice = work / "Pillow-wheel-LICENSE.txt"
    shutil.copy2(pillow_license_path(), notice)
    args += ["--add-data", str(notice) + os.pathsep + "licenses", str(ROOT / "desktop.py")]
    subprocess.run(args, cwd=ROOT, check=True)
    payload = appdir / "usr/bin/esnafci-bin"
    payload.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(native / "Esnafci", payload, symlinks=True)
    if not (payload / "Esnafci").is_file():
        raise RuntimeError("Frozen executable missing")
    validate_frozen_payload(payload)
    # Make notices accessible even without running the application.
    docs = appdir / "usr/share/doc/esnafci"
    docs.mkdir(parents=True)
    for document in POLICY:
        shutil.copy2(ROOT / document, docs)
    shutil.copytree(ROOT / "licenses", docs / "licenses")
    shutil.copy2(notice, docs / "licenses/Pillow-wheel-LICENSE.txt")
    shutil.copy2(runtime_license, docs / "licenses/AppImage-runtime-LICENSE.txt")
    build_info = {
        "version": VERSION, "architecture": ARCH,
        "python": platform.python_version(), "libc": platform.libc_ver(),
        "packages": dependencies, "upstream_assets": provenance,
        "native_license_review": "PENDING",
        "appimage_runtime_source": "https://github.com/AppImage/type2-runtime/tree/20251108",
    }
    (docs / "APPIMAGE_BUILD_INFO.json").write_text(
        json.dumps(build_info, indent=2) + "\n", encoding="utf-8")
    tool.chmod(0o755)
    artifact = work / f"Esnafci-{VERSION}-{ARCH}.AppImage"
    env = {**os.environ, "ARCH": ARCH, "VERSION": VERSION, "APPIMAGE_EXTRACT_AND_RUN": "1"}
    # Always supply the checked runtime; never allow appimagetool to fetch latest.
    subprocess.run([str(tool), "--runtime-file", str(runtime), "--no-appstream",
                    str(appdir), str(artifact)], env=env, check=True, cwd=work)
    if not artifact.is_file() or artifact.stat().st_size <= runtime.stat().st_size:
        raise RuntimeError("AppImage output missing or invalid")
    artifact.chmod(0o755)

    # Verify the actual image, not only the intermediate AppDir. Extraction
    # avoids requiring FUSE or touching host application installs.
    extract = work / "extract"
    extract.mkdir()
    subprocess.run([str(artifact), "--appimage-extract"], cwd=extract, check=True,
                   stdout=subprocess.DEVNULL)
    extracted = extract / "squashfs-root"
    validate_frozen_payload(extracted / "usr/bin/esnafci-bin")
    for document in (*POLICY, "licenses/Pillow-wheel-LICENSE.txt", "licenses/AppImage-runtime-LICENSE.txt", "APPIMAGE_BUILD_INFO.json"):
        original = docs / document
        installed = extracted / "usr/share/doc/esnafci" / document
        if digest(original) != digest(installed):
            raise RuntimeError(f"AppImage notice mismatch: {document}")
    subprocess.run([str(artifact), "--help"], env=env, check=True, cwd=work, timeout=60)
    for script in ("smoke_desktop.py", "smoke_migration.py"):
        subprocess.run([sys.executable, str(ROOT / "packaging" / script),
                        str(extracted / "AppRun")], cwd=ROOT, check=True)
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    shutil.copy2(artifact, out / artifact.name)
    shutil.copy2(docs / "APPIMAGE_BUILD_INFO.json", out / "APPIMAGE_BUILD_INFO.json")
    print(f"APPIMAGE_SHA256={digest(out / artifact.name)}")
    print("APPIMAGE_BUILD_AND_EXTRACTED_SMOKE=PASS; FUSE_LAUNCH=NOT_RUN; NATIVE_LICENSE_REVIEW=PENDING")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-tools", action="store_true",
                        help="Explicitly fetch fixed upstream AppImage tool/runtime releases")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != ARCH:
        raise SystemExit("BLOCKED: this candidate requires native Linux x86_64.")
    if not args.fetch_tools:
        raise SystemExit("BLOCKED: explicit --fetch-tools required; no tools downloaded.")
    if not shutil.which("gh"):
        raise SystemExit("BLOCKED: GitHub CLI required to fetch and validate upstream assets.")
    dependencies = check_pins()
    with tempfile.TemporaryDirectory(prefix="esnafci-appimage-") as tmp:
        work = Path(tmp)
        tool, tool_record = fetch_asset(work, TOOL)
        runtime, runtime_record = fetch_asset(work, RUNTIME)
        runtime_license = fetch_runtime_license(work)
        build(tool, runtime, runtime_license, [tool_record, runtime_record], work, dependencies)


if __name__ == "__main__":
    main()
