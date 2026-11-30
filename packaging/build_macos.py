"""Run natively on macOS with PyInstaller installed. Produces unsigned .app ZIP (and DMG if hdiutil is available)."""
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_licenses import pillow_license_path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.22.1-rc3"
BUNDLE_VERSION = "0.22.1"
NUMERIC_VERSION_RE = r"^\d+\.\d+\.\d+$"


def launcher_script():
    """Return POSIX launcher that passes the binary path safely as an osascript argument."""
    return (
        "#!/bin/sh\n"
        'HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1\n'
        'BIN="$HERE/../Resources/EsnafciBin/EsnafciBin"\n'
        'if [ "$#" -eq 0 ] && [ ! -t 0 ] && [ ! -t 1 ]; then\n'
        "  exec /usr/bin/osascript -e 'on run argv' -e 'tell application \"Terminal\"' "
        "-e 'activate' -e 'do script (quoted form of (item 1 of argv))' "
        "-e 'end tell' -e 'end run' -- \"$BIN\"\n"
        "fi\n"
        'exec "$BIN" "$@"\n'
    )


def info_plist(bundle_version=BUNDLE_VERSION, rc_version=VERSION):
    """Build and validate Apple Info.plist metadata with numeric CFBundle version fields."""
    import re
    for key, val in (("CFBundleShortVersionString", bundle_version), ("CFBundleVersion", bundle_version)):
        if not re.fullmatch(NUMERIC_VERSION_RE, val):
            raise ValueError(f"{key} must be numeric MAJOR.MINOR.PATCH, got {val!r}")
    return {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": "Esnafci",
        "CFBundleGetInfoString": f"Esnafci {rc_version}",
        "CFBundleIdentifier": "io.github.trickybogard.commercehub",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "Esnafci",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": bundle_version,
        "CFBundleVersion": bundle_version,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
    }


def _arch():
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        return "arm64"
    if machine in ("x86_64", "amd64"):
        return "x86_64"
    return machine


def _write_zip(app_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(app_dir.rglob("*")):
            rel = Path(app_dir.name) / path.relative_to(app_dir)
            if path.is_symlink():
                info = zipfile.ZipInfo(str(rel))
                info.create_system = 3
                info.external_attr = (0o120777 << 16)
                zf.writestr(info, os.readlink(path))
            elif path.is_dir():
                info = zipfile.ZipInfo(str(rel) + "/")
                info.create_system = 3
                info.external_attr = ((0o40000 | (path.stat().st_mode & 0o777)) << 16)
                zf.writestr(info, b"")
            else:
                info = zipfile.ZipInfo(str(rel))
                info.create_system = 3
                info.external_attr = ((0o100000 | (path.stat().st_mode & 0o777)) << 16)
                zf.writestr(info, path.read_bytes())


def _create_dmg(app_dir, dmg_path):
    """Package the app bundle itself, retrying only the observed transient busy error."""
    dmg_path.unlink(missing_ok=True)
    if not shutil.which("hdiutil"):
        return "NOT_CREATED_HDIUTIL_MISSING"
    with tempfile.TemporaryDirectory(prefix="esnafci-dmg-") as staging:
        stage = Path(staging)
        shutil.copytree(app_dir, stage / app_dir.name, symlinks=True)
        command = [
            "hdiutil", "create", "-volname", "Esnafci", "-srcfolder", str(stage),
            "-ov", "-format", "UDZO", str(dmg_path),
        ]
        for attempt in range(3):
            completed = subprocess.run(command, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", check=False)
            if completed.returncode == 0:
                if not dmg_path.is_file():
                    raise RuntimeError("hdiutil reported success but no DMG exists")
                subprocess.run(["hdiutil", "verify", str(dmg_path)], check=True)
                return "PASS"
            print(f"DMG attempt {attempt + 1}: {completed.stderr or completed.stdout}", flush=True)
            dmg_path.unlink(missing_ok=True)
            if "resource busy" not in (completed.stderr + completed.stdout).lower():
                raise subprocess.CalledProcessError(completed.returncode, command,
                                                    output=completed.stdout, stderr=completed.stderr)
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    # A verified .app ZIP remains deliverable; never claim a missing DMG passed.
    return "NOT_CREATED_RESOURCE_BUSY"


def main():
    if sys.platform != "darwin":
        raise SystemExit("macOS build must run on macOS.")
    arch = _arch()
    build_dir = ROOT / "build-macos"
    dist_dir = ROOT / "dist"
    dist_dir.mkdir(exist_ok=True)
    if build_dir.exists():
        shutil.rmtree(build_dir)

    pyinstaller_args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir", "--console",
        "--name", "EsnafciBin",
        "--distpath", str(build_dir / "dist"),
        "--workpath", str(build_dir / "work"),
        "--specpath", str(build_dir / "spec"),
        "--collect-all", "PIL",
        "--collect-all", "openpyxl",
        "--collect-all", "defusedxml",
    ]
    for directory in ("assets", "samples", "tests/fixtures", "locales"):
        pyinstaller_args += ["--add-data", f"{ROOT / directory}{os.pathsep}{directory}"]
    pillow_notice = pillow_license_path()
    with tempfile.TemporaryDirectory(prefix="esnafci-licenses-") as staging:
        notice = Path(staging) / "Pillow-wheel-LICENSE.txt"
        shutil.copy2(pillow_notice, notice)
        pyinstaller_args += ["--add-data", f"{notice}{os.pathsep}licenses"]
        pyinstaller_args.append(str(ROOT / "desktop.py"))
        subprocess.run(pyinstaller_args, cwd=ROOT, check=True)

    app_dir = dist_dir / "Esnafci.app"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    contents = app_dir / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"
    macos_dir.mkdir(parents=True)
    resources_dir.mkdir(parents=True)

    shutil.copytree(build_dir / "dist" / "EsnafciBin", resources_dir / "EsnafciBin", symlinks=True)
    for doc in ("LICENSE", "NOTICE", "PRIVACY.md", "TERMS.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / doc, resources_dir / doc)
    shutil.copytree(ROOT / "licenses", resources_dir / "licenses")
    shutil.copy2(pillow_notice, resources_dir / "licenses" / "Pillow-wheel-LICENSE.txt")

    # Preserve console visibility for the ephemeral access code when opened from Finder,
    # while running directly in the caller's terminal for CLI and CI smoke tests.
    launcher = macos_dir / "Esnafci"
    launcher.write_text(launcher_script(), encoding="utf-8")
    launcher.chmod(0o755)

    plist = info_plist()
    with (contents / "Info.plist").open("wb") as fh:
        plistlib.dump(plist, fh)

    zip_path = dist_dir / f"esnafci-macos-{arch}-{VERSION}.zip"
    if shutil.which("ditto"):
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_dir), str(zip_path)], check=True)
    else:
        _write_zip(app_dir, zip_path)

    dmg_path = dist_dir / f"esnafci-macos-{arch}-{VERSION}.dmg"
    dmg_status = _create_dmg(app_dir, dmg_path)
    print(f"MACOS_BUILD=PASS; ARCH={arch}; SIGNED=NO (unsigned/ad-hoc candidate); ZIP={zip_path.name}; DMG={dmg_status}")


if __name__ == "__main__":
    main()
