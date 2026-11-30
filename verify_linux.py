#!/usr/bin/env python3
"""One-command Linux regression + distribution checks. Does not install or write real data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parent
VERSION="0.22.1-rc3"
def run(*args):
    subprocess.run([str(a) for a in args],cwd=ROOT,check=True)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--packages-only",action="store_true",help="Skip full source regression")
    p.add_argument("--browser",action="store_true",help="Also require real Chromium runtime verification (optional Playwright)")
    p.add_argument("--firefox",action="store_true",help="Also require real Firefox runtime verification via Marionette")
    p.add_argument("--browser-executable",help="Existing Chromium-compatible browser binary")
    args=p.parse_args()
    dist=ROOT/"dist"
    if not args.packages_only:run(sys.executable,ROOT/"test_all.py")
    required={f"esnafci_{VERSION}_all.deb",f"esnafci-linux-portable-{VERSION}.tar.gz",*(f"esnafci-{x}-0.22.1.zip" for x in ("chromium","firefox","opera"))}
    seen=set()
    for line in (dist/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split(None,1);name=name.strip()
        if name not in required or name in seen:raise ValueError("Unexpected checksum entry")
        if hashlib.sha256((dist/name).read_bytes()).hexdigest()!=digest:raise ValueError(f"Checksum mismatch: {name}")
        seen.add(name)
    if seen!=required:raise ValueError("Missing distribution archives")
    for name in sorted(required):
        if not name.endswith(".zip"):continue
        with zipfile.ZipFile(dist/name) as z:
            if z.testzip() is not None:raise ValueError(name)
            m=json.loads(z.read("manifest.json"))
            if m["version"]!="0.22.1" or any(k in m for k in ("host_permissions","content_scripts","background")):raise ValueError(name)
            if "locales.js" not in z.namelist():raise ValueError(name)
    print("DISTRIBUTION_CHECKSUMS=PASS; EXTENSION_ZIPS=3/3",flush=True)
    with tempfile.TemporaryDirectory(prefix="esnafci-verify-") as tmp:
        dest=Path(tmp)
        run("dpkg-deb","-x",dist/f"esnafci_{VERSION}_all.deb",dest/"deb")
        app=dest/"deb/opt/esnafci"
        run(sys.executable,ROOT/"packaging/smoke_desktop.py",sys.executable,app/"desktop.py")
        run(sys.executable,ROOT/"packaging/smoke_migration.py",app/"desktop.py")
        portable=dest/"portable";portable.mkdir()
        run("tar","-xzf",dist/f"esnafci-linux-portable-{VERSION}.tar.gz","-C",portable)
        run(sys.executable,ROOT/"packaging/smoke_desktop.py",portable/"Esnafci-Linux/esnafci")
        home=dest/"profile home";home.mkdir()
        data=home/"data";data.mkdir()
        env={**os.environ,"HOME":str(home),"XDG_DATA_HOME":str(data)}
        # Test install, existing-version refusal, launch. No real home or real database.
        command=[sys.executable,str(portable/"Esnafci-Linux/install-user.py")]
        subprocess.run(command,env=env,check=True)
        repeat=subprocess.run(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if repeat.returncode==0:raise RuntimeError("Installer overwrote existing version")
        launcher=home/".local/bin/esnafci-portable"
        if not launcher.is_file() or not (data/"applications/esnafci-portable.desktop").is_file():
            raise RuntimeError("Per-user launcher missing")
        run(sys.executable,ROOT/"packaging/smoke_desktop.py",launcher)
        print("USER_LOCAL_INSTALL=PASS; EXISTING_VERSION_REFUSAL=PASS")
    print("LINUX_PACKAGE_VERIFICATION=PASS; LIVE_API_VERIFIED=NO",flush=True)
    rc=0
    if args.browser:
        cmd=[sys.executable,str(ROOT/"packaging/smoke_browser.py")]
        if args.browser_executable:cmd+=["--executable",args.browser_executable]
        rc=subprocess.run(cmd,cwd=ROOT).returncode
    else:
        print("REAL_BROWSER_EXTENSION_RUNTIME=NOT_RUN; opt in with --browser")
    if args.firefox:
        frc=subprocess.run([sys.executable,str(ROOT/"packaging/smoke_firefox.py")],cwd=ROOT).returncode
        if rc==0:rc=frc
    return rc
if __name__=="__main__":sys.exit(main())
