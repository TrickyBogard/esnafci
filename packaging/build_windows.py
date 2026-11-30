"""Run on Windows with PyInstaller installed. Portable windowed executable."""
import os
import re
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
# Use the OS-installed Microsoft runtime rather than redistributing its DLLs.
_RUNTIME_PATTERN = r"(?i)^(?:(?:vcruntime|msvcp|concrt|vcomp|vccorlib)\d+[\w]*|(?:api-ms-win|ext-ms-win)-[\w-]+|ucrtbase(?:d)?|msvcrt|msvcr\d+)\.dll$"


def is_microsoft_runtime(name):
    return bool(re.fullmatch(_RUNTIME_PATTERN, name.replace("\\", "/").rsplit("/", 1)[-1]))


def filter_spec(spec):
    source = spec.read_text(encoding="utf-8")
    marker = "pyz = PYZ(a.pure)"
    if source.count(marker) != 1:
        raise RuntimeError("Unexpected PyInstaller spec; cannot safely filter native DLLs.")
    code = (
        "import re\n"
        f"_runtime = re.compile({_RUNTIME_PATTERN!r})\n"
        "def _keep(entry):\n"
        "    return not _runtime.fullmatch(entry[0].replace(chr(92), '/').rsplit('/', 1)[-1])\n"
        "a.binaries = [entry for entry in a.binaries if _keep(entry)]\n"
        "a.datas = [entry for entry in a.datas if _keep(entry)]\n"
    )
    spec.write_text(source.replace(marker, code + marker), encoding="utf-8")


def verify_no_microsoft_runtime(executable):
    from PyInstaller.archive.readers import CArchiveReader
    names = CArchiveReader(str(executable)).toc
    unexpected = sorted(name for name in names if is_microsoft_runtime(name))
    if unexpected:
        raise RuntimeError(f"Microsoft runtime unexpectedly bundled: {unexpected}")
    print("WINDOWS_EXTERNAL_VC_RUNTIME=PASS; WINDOWS_EXTERNAL_OS_UCRT=PASS")


def build():
    args=[sys.executable,"-m","PyInstaller.utils.cliutils.makespec","--onefile","--noconsole","--name","Esnafci",
          "--specpath",str(ROOT/"build"),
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
        (ROOT/"build").mkdir(parents=True, exist_ok=True)
        subprocess.run(args,cwd=ROOT,check=True)
        spec = ROOT/"build/Esnafci.spec"
        filter_spec(spec)
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                        "--distpath", str(ROOT/"dist"), "--workpath", str(ROOT/"build"),
                        str(spec)], cwd=ROOT, check=True)
        verify_no_microsoft_runtime(ROOT/"dist/Esnafci.exe")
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
