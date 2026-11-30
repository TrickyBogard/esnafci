"""Run on Windows with PyInstaller installed. Portable console executable."""
import os
import shutil
import tempfile
import subprocess
import sys
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_licenses import pillow_license_path
from brand_assets import write_ico
ROOT=Path(__file__).resolve().parents[1]
def build():
    args=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onefile","--noconsole","--name","Esnafci",
          "--distpath",str(ROOT/"dist"),"--workpath",str(ROOT/"build"),"--specpath",str(ROOT/"build"),
          "--collect-all","PIL","--collect-all","openpyxl","--collect-all","defusedxml"]
    for directory in ("assets","samples","tests/fixtures","locales"):
        args+=["--add-data",str(ROOT/directory)+os.pathsep+directory]
    for doc in ("LICENSE","NOTICE","PRIVACY.md","TERMS.md","SECURITY.md","THIRD_PARTY_NOTICES.md"):
        args += ["--add-data",str(ROOT/doc)+os.pathsep+"."]
    pillow_notice = pillow_license_path()
    args += ["--add-data", str(ROOT/"licenses")+os.pathsep+"licenses"]
    with tempfile.TemporaryDirectory(prefix="esnafci-licenses-") as staging:
        notice = Path(staging)/"Pillow-wheel-LICENSE.txt"
        shutil.copy2(pillow_notice, notice)
        icon = Path(staging)/"Esnafci.ico"
        write_ico(icon)
        args += ["--icon", str(icon)]
        args += ["--add-data",str(notice)+os.pathsep+"licenses",str(ROOT/"desktop.py")]
        subprocess.run(args,cwd=ROOT,check=True)
    # Ship the project license beside the executable, rather than distributing a bare binary.
    with zipfile.ZipFile(ROOT/"dist/Esnafci-Windows-portable.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(ROOT/"dist/Esnafci.exe", "Esnafci.exe")
        for doc in ("LICENSE","NOTICE","PRIVACY.md","TERMS.md","SECURITY.md","THIRD_PARTY_NOTICES.md"):
            bundle.write(ROOT/doc, doc)
        for license_file in sorted((ROOT/"licenses").rglob("*.txt")):
            bundle.write(license_file, license_file.relative_to(ROOT).as_posix())
        bundle.write(pillow_notice, "licenses/Pillow-wheel-LICENSE.txt")


if __name__=="__main__":
    if os.name!="nt": raise SystemExit("Windows build must run on Windows.")
    build()
