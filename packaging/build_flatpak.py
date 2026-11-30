"""Private x86_64 Flatpak candidate built locally; no store uploads or sudo.

Uses the installed Freedesktop 25.08 SDK to select wheels matching its Python
ABI. Verifies wheel SHA-256 against PyPI before offline installation by builder.
"""
import argparse
import configparser
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote
from urllib.request import urlopen

from build_rpm import stage_payload

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "io.github.trickybogard.esnafci"
VERSION = "0.22.1-rc3"
ARCH = "x86_64"
RUNTIME = "org.freedesktop.Platform"
SDK = "org.freedesktop.Sdk"
BRANCH = "25.08"
RUNTIME_REPO = "https://dl.flathub.org/repo/flathub.flatpakrepo"
FINISH_ARGS = ["--share=network"]


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def requirement_pins(path):
    result = {}
    for text in path.read_text(encoding="utf-8").splitlines():
        line = text.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+==[0-9]+(?:\.[0-9]+)+", line):
            raise ValueError(f"Non-exact requirement: {line}")
        name, version = line.split("==")
        result[name] = version
    if not result:
        raise ValueError("No requirements")
    return result


def verify_wheels(pins, wheels, metadata):
    """Match every selected wheel to an official PyPI digest, exactly one per pin."""
    records = []
    matched = set()
    files = sorted(wheels.glob("*.whl"))
    for name, version in pins.items():
        project = metadata[name]
        if str(project.get("info", {}).get("version")) != version:
            raise ValueError("PyPI metadata version mismatch: " + name)
        published = {item["filename"]: item["digests"]["sha256"]
                     for item in project.get("urls", [])
                     if item.get("packagetype") == "bdist_wheel" and not item.get("yanked")}
        candidates = [path for path in files if path.name in published]
        if len(candidates) != 1:
            raise ValueError("Expected one wheel for " + name)
        path = candidates[0]
        expected = published[path.name]
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or sha256(path) != expected:
            raise ValueError("PyPI wheel hash mismatch: " + path.name)
        if path.name in matched:
            raise ValueError("Wheel matched multiple packages")
        matched.add(path.name)
        records.append({"name": name, "version": version, "wheel": path.name,
                        "sha256": expected})
    if matched != {path.name for path in files}:
        raise ValueError("Unexpected wheel in wheelhouse")
    return records


def manifests():
    """No host/home filesystem, display socket, device or unrestricted D-Bus grants."""
    return {
        "app-id": APP_ID,
        "runtime": RUNTIME,
        "runtime-version": BRANCH,
        "branch": "stable",
        "sdk": SDK,
        "command": "esnafci",
        "finish-args": list(FINISH_ARGS),
        "appstream-compose": False,
        "modules": [{
            "name": "esnafci",
            "buildsystem": "simple",
            "build-commands": [
                "python3 -m pip --isolated install --disable-pip-version-check --no-index --no-deps --no-compile --no-cache-dir --require-hashes --find-links=wheelhouse --target=/app/lib/esnafci-python -r wheelhouse/requirements-lock.txt",
                "install -d /app/share/esnafci /app/bin /app/share/applications /app/share/icons/hicolor/scalable/apps",
                "cp -a payload/opt/esnafci/. /app/share/esnafci/",
                "install -m 0755 esnafci-launcher /app/bin/esnafci",
                f"install -m 0644 esnafci.desktop /app/share/applications/{APP_ID}.desktop",
                f"install -m 0644 payload/usr/share/icons/hicolor/scalable/apps/esnafci.svg /app/share/icons/hicolor/scalable/apps/{APP_ID}.svg",
                "install -m 0644 FLATPAK_BUILD_INFO.json /app/share/esnafci/FLATPAK_BUILD_INFO.json",
            ],
            "sources": [
                {"type": "dir", "path": "payload", "dest": "payload"},
                {"type": "dir", "path": "wheelhouse", "dest": "wheelhouse"},
                {"type": "file", "path": "esnafci-launcher"},
                {"type": "file", "path": "esnafci.desktop"},
                {"type": "file", "path": "FLATPAK_BUILD_INFO.json"},
            ],
        }],
    }


def stage_metadata(work):
    stage_payload(ROOT, work / "payload")
    launcher = work / "esnafci-launcher"
    launcher.write_text(
        '#!/bin/sh\nexport PYTHONNOUSERSITE=1\n'
        'export PYTHONPATH=/app/lib/esnafci-python\n'
        'exec /usr/bin/python3 /app/share/esnafci/desktop.py "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    desktop = (ROOT / "packaging/esnafci.desktop").read_text(encoding="utf-8")
    (work / "esnafci.desktop").write_text(
        desktop.replace("Icon=esnafci\n", f"Icon={APP_ID}\n"), encoding="utf-8")
    manifest = work / f"{APP_ID}.json"
    manifest.write_text(json.dumps(manifests(), indent=2) + "\n", encoding="utf-8")
    return manifest


def installation_scope():
    for scope in ("--user", "--system"):
        commits = {}
        for name in (RUNTIME, SDK):
            result = subprocess.run(
                ["flatpak", "info", scope, "--arch=" + ARCH, "--show-commit", f"{name}//{BRANCH}"],
                text=True, capture_output=True)
            value = result.stdout.strip()
            if result.returncode != 0 or not re.fullmatch(r"[0-9a-f]{64}", value):
                break
            commits[name] = value
        if len(commits) == 2:
            return scope, commits
    raise RuntimeError("BLOCKED: matching Freedesktop 25.08 runtime and SDK must be installed")


def fetch_wheels(work, scope):
    wheels = work / "wheelhouse"
    wheels.mkdir()
    requirements = work / "requirements.txt"
    shutil.copy2(ROOT / "requirements.txt", requirements)
    pins = requirement_pins(requirements)
    sdk_python = ["flatpak", "run", scope, "--arch=" + ARCH, "--command=python3",
                  "--share=network", "--filesystem=" + str(work) + ":rw", f"{SDK}//{BRANCH}"]
    version = subprocess.check_output(sdk_python + ["--version"], text=True).strip()
    subprocess.run(sdk_python + ["-m", "pip", "--isolated", "download",
                    "--disable-pip-version-check", "--no-cache-dir", "--index-url",
                    "https://pypi.org/simple", "--only-binary=:all:", "--no-deps",
                    "-r", str(requirements), "--dest", str(wheels)], check=True)
    metadata = {}
    for name, pin in pins.items():
        with urlopen(f"https://pypi.org/pypi/{quote(name)}/{quote(pin)}/json", timeout=30) as response:
            metadata[name] = json.load(response)
    records = verify_wheels(pins, wheels, metadata)
    (wheels / "requirements-lock.txt").write_text(
        "".join(f"{r['name']}=={r['version']} --hash=sha256:{r['sha256']}\n" for r in records),
        encoding="utf-8")
    return version, records


def validate_finished_metadata(path):
    metadata = configparser.ConfigParser(interpolation=None)
    metadata.read(path, encoding="utf-8")
    if metadata.get("Application", "name") != APP_ID or metadata.get("Application", "command") != "esnafci":
        raise RuntimeError("Unexpected Flatpak app metadata")
    if metadata.get("Application", "runtime") != f"{RUNTIME}/{ARCH}/{BRANCH}":
        raise RuntimeError("Unexpected Flatpak runtime")
    context = metadata["Context"]
    shared = {x for x in context.get("shared", "").split(";") if x}
    if shared != {"network"}:
        raise RuntimeError("Unexpected Flatpak share permissions")
    for key in ("sockets", "devices", "filesystems", "features", "persistent"):
        if context.get(key, "").strip(";"):
            raise RuntimeError("Unexpected Flatpak permission: " + key)
    for section in ("Session Bus Policy", "System Bus Policy"):
        if metadata.has_section(section) and list(metadata.items(section)):
            raise RuntimeError("Unexpected explicit D-Bus policy: " + section)


def wait_for_smoke_exit(child):
    # The sandbox's own bounded timeout sends SIGINT, letting the launcher and
    # flatpak-builder release the build mounts normally. Do not kill the
    # complete builder process group during a successful smoke test.
    try:
        result = child.wait(timeout=55)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGTERM)
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=5)
        raise RuntimeError("Flatpak smoke sandbox did not close within its timeout")
    if result not in (0, 124, 130):
        raise RuntimeError(f"Unexpected Flatpak smoke exit: {result}")


def smoke_host_loopback(builder, builddir, manifest, work):
    """Test host-browser reachability into build sandbox without installing app."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = builder + ["--run", str(builddir), str(manifest), "sh", "-c",
                         'export XDG_DATA_HOME="$(mktemp -d)" || exit 1; '
                         'exec timeout --signal=INT --kill-after=5 35 /app/bin/esnafci "$@"',
                         "esnafci-smoke", "--demo", "--no-browser", "--port", str(port)]
    logpath = work / "flatpak-smoke.log"
    with logpath.open("w+b") as log:
        child = subprocess.Popen(command, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError("Flatpak sandbox launcher stopped")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.5):
                        break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("Flatpak sandbox host loopback startup timed out")
            for path, marker in (("/", b"Esnafci"), ("/help", b"Esnafci"),
                                 ("/assets/workspace.js", b"function"),
                                 ("/samples/products-demo.csv", b"DEMO-001")):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    if response.status != 200 or marker not in response.read():
                        raise RuntimeError(f"Flatpak sandbox HTTP failure: {path}")
                finally:
                    conn.close()
        finally:
            try:
                wait_for_smoke_exit(child)
            finally:
                log.seek(0)
                print(log.read().decode("utf-8", errors="replace"))
    print("FLATPAK_BUILD_SANDBOX_HOST_LOOPBACK=PASS; SANDBOX_EXIT=PASS", flush=True)


def build(work, scope, commits):
    manifest = stage_metadata(work)
    python_version, wheels = fetch_wheels(work, scope)
    info = {"app_id": APP_ID, "version": VERSION, "architecture": ARCH,
            "runtime_branch": BRANCH, "runtime_commits": commits,
            "sdk_python": python_version, "wheel_hashes": wheels,
            "finish_args": FINISH_ARGS, "bundled_license_review": "PENDING"}
    (work / "FLATPAK_BUILD_INFO.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    builder = ["flatpak-builder", scope, "--arch=" + ARCH, "--default-branch=stable"]
    builddir = work / "build"
    repo = work / "repo"
    subprocess.run(builder + ["--disable-rofiles-fuse", "--disable-download", "--disable-updates",
                   "--repo=" + str(repo), str(builddir), str(manifest)], check=True, cwd=work)
    validate_finished_metadata(builddir / "metadata")
    runtime = builddir / "files/share/esnafci"
    for name in ("LICENSE", "NOTICE", "PRIVACY.md", "TERMS.md", "SECURITY.md",
                 "THIRD_PARTY_NOTICES.md", "FLATPAK_BUILD_INFO.json"):
        if not (runtime / name).is_file():
            raise RuntimeError("Missing Flatpak policy/inventory: " + name)
    smoke_host_loopback(["flatpak-builder", "--arch=" + ARCH], builddir, manifest, work)
    bundle = work / f"Esnafci-{VERSION}-{ARCH}.flatpak"
    subprocess.run(["flatpak", "build-bundle", "--arch=" + ARCH,
                    "--runtime-repo=" + RUNTIME_REPO, str(repo), str(bundle), APP_ID, "stable"],
                   check=True, cwd=work)
    if not bundle.is_file() or bundle.stat().st_size == 0:
        raise RuntimeError("Flatpak bundle missing")
    imported = work / "imported"
    subprocess.run(["ostree", "--repo=" + str(imported), "init", "--mode=archive"], check=True)
    subprocess.run(["flatpak", "build-import-bundle", str(imported), str(bundle)], check=True, cwd=work)
    ref = f"app/{APP_ID}/{ARCH}/stable"
    def commit(path):
        return subprocess.check_output(["ostree", "--repo=" + str(path), "rev-parse", ref], text=True).strip()
    if commit(repo) != commit(imported):
        raise RuntimeError("Exported and re-imported Flatpak commits differ")
    if installation_scope() != (scope, commits):
        raise RuntimeError("Runtime/SDK changed during build; rebuild against one recorded version")
    out = ROOT / "dist"
    shutil.copy2(bundle, out / bundle.name)
    shutil.copy2(work / "FLATPAK_BUILD_INFO.json", out / "FLATPAK_BUILD_INFO.json")
    print(f"FLATPAK_SHA256={sha256(out / bundle.name)}")
    print("FLATPAK_BUILD_BUNDLE_IMPORT_SMOKE=PASS; TARGET_INSTALL=NOT_RUN; LICENSE_REVIEW=PENDING")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-wheels", action="store_true",
                        help="Explicitly fetch pinned wheel dependencies from PyPI")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != ARCH:
        raise SystemExit("BLOCKED: native Linux x86_64 required")
    if not args.fetch_wheels:
        raise SystemExit("BLOCKED: explicit --fetch-wheels required")
    for tool in ("flatpak", "flatpak-builder", "ostree"):
        if not shutil.which(tool):
            raise SystemExit("BLOCKED: missing " + tool)
    scope, commits = installation_scope()
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    if shutil.disk_usage(out).free < 2 * 1024**3:
        raise SystemExit("BLOCKED: require at least 2 GiB free for temporary Flatpak build")
    # /tmp can be private inside Flatpak; use a fresh scoped folder, exposed
    # only to the SDK for wheel download, then remove it on normal exit.
    with tempfile.TemporaryDirectory(prefix="flatpak-build-", dir=out) as tmp:
        build(Path(tmp), scope, commits)
    print("FLATPAK_TEMP_CLEANUP=PASS")


if __name__ == "__main__":
    main()
