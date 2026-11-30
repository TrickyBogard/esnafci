"""Build architecture-independent Debian package, without network or sudo."""
import shutil
import subprocess
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"dist"
def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="esnafci-deb-") as tmp:
        stage=Path(tmp)/"package"
        runtime=stage/"opt/esnafci"
        runtime.mkdir(parents=True)
        for path in ROOT.glob("*.py"):
            if path.name!="test_all.py": shutil.copy2(path,runtime)
        for name in ("LICENSE","NOTICE","requirements.txt","PRIVACY.md","TERMS.md","SECURITY.md"):
            shutil.copy2(ROOT/name,runtime)
        for name in ("assets","samples","marketplace","tests/fixtures","locales"):
            shutil.copytree(ROOT/name,runtime/name,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        shutil.copytree(ROOT/"licenses",runtime/"licenses")
        shutil.copy2(ROOT/"THIRD_PARTY_NOTICES.md",runtime/"THIRD_PARTY_NOTICES.md")
        for source,dest in [
            ("esnafci","usr/bin/esnafci"),
            ("esnafci.desktop","usr/share/applications/esnafci.desktop"),
            ("esnafci.svg","usr/share/icons/hicolor/scalable/apps/esnafci.svg")]:
            target=stage/dest
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/"packaging"/source,target)
            target.chmod(0o755 if source=="esnafci" else 0o644)
        docs=stage/"usr/share/doc/esnafci"
        docs.mkdir(parents=True)
        shutil.copyfile(ROOT/"LICENSE",docs/"copyright")
        for name in ("PRIVACY.md","TERMS.md","SECURITY.md","THIRD_PARTY_NOTICES.md"):
            shutil.copy2(ROOT/name,docs/name)
        (stage/"DEBIAN").mkdir()
        (stage/"DEBIAN/control").write_text(
            "Package: esnafci\nVersion: 0.22.1~rc3\nSection: utils\nPriority: optional\n"
            "Conflicts: commerce-hub\nReplaces: commerce-hub\n"
            "Architecture: all\nMaintainer: Esnafci (TrickyBogard)\n"
            "Depends: python3 (>= 3.10), python3-pil, python3-openpyxl, python3-defusedxml\n"
            "Description: Free local-first e-commerce toolkit (global workspace)\n"
            " Local catalog, universal channel profiles, file wizard, finance, image prep and simulations.\n"
            " No marketplace write operations.\n",encoding="utf-8")
        # Package code should be public/readable, never inherit build user's private umask.
        for item in stage.rglob("*"):
            if item.is_dir(): item.chmod(0o755)
            elif item.is_file(): item.chmod(0o755 if item == stage/"usr/bin/esnafci" else 0o644)
        subprocess.run(["dpkg-deb","--root-owner-group","--build",str(stage),str(OUT/"esnafci_0.22.1-rc3_all.deb")],check=True)
if __name__=="__main__": main()
