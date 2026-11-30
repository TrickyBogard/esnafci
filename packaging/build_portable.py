"""Create a no-install Linux archive. Uses OS Python and dependencies, not AppImage."""
import os,shutil,subprocess,sys,tarfile,tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_metadata import neutral_tar_owner
ROOT=Path(__file__).resolve().parents[1]
VERSION="0.22.1-rc3"
def main():
    deb=ROOT/"dist"/f"esnafci_{VERSION}_all.deb"
    if not deb.is_file():subprocess.run(["python3",str(ROOT/"packaging/build_deb.py")],check=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)/"unpack";stage.mkdir()
        subprocess.run(["dpkg-deb","-x",str(deb),str(stage)],check=True)
        bundle=Path(tmp)/"Esnafci-Linux";bundle.mkdir()
        shutil.copytree(stage/"opt/esnafci",bundle/"app")
        run=bundle/"esnafci"
        run.write_text('#!/bin/sh\nHERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1\nexec python3 "$HERE/app/desktop.py" "$@"\n',encoding="utf-8")
        run.chmod(0o755)
        shutil.copy2(ROOT/"packaging/install_user.py",bundle/"install-user.py")
        (bundle/"README.txt").write_text("Esnafci Linux Portable — no installation of Esnafci itself. Requires Python 3.10+, Pillow, openpyxl and defusedxml. On Debian/Ubuntu/Mint: sudo apt install python3-pil python3-openpyxl python3-defusedxml. Start: ./esnafci --demo. Normal mode shares the installed application's per-user data directory. Use --migrate only if the target database does not exist. Never run as root. Optional per-user application/menu installation: python3 install-user.py (no sudo).\n",encoding="utf-8")
        with tarfile.open(ROOT/"dist"/f"esnafci-linux-portable-{VERSION}.tar.gz","w:gz") as tar:tar.add(bundle,arcname=bundle.name,filter=neutral_tar_owner)
if __name__=="__main__":main()
