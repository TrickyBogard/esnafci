#!/usr/bin/env python3
"""Install an extracted portable bundle into the user's account, no sudo.
Application files are separate from Esnafci's database and Debian package.
"""
import os,shlex,shutil,tempfile
from pathlib import Path
VERSION="0.22.1-rc3"
MARKER="Esnafci portable installer"
def main():
    if hasattr(os,"geteuid") and os.geteuid()==0:
        raise SystemExit("Do not run this installer as root.")
    source=Path(__file__).resolve().parent
    if not (source/"app/desktop.py").is_file() or not (source/"esnafci").is_file():
        raise SystemExit("Run this script from an extracted Esnafci-Linux bundle.")
    home=Path.home()
    data=Path(os.environ.get("XDG_DATA_HOME",str(home/".local/share")))
    if not data.is_absolute():raise SystemExit("XDG_DATA_HOME must be absolute.")
    if any(ord(c)<32 or ord(c)==127 for c in str(home)+str(data)):raise SystemExit("Control characters in installation path.")
    base=data/"commerce-hub-portable-app"  # Preserve the existing version-refusal namespace.
    target=base/VERSION
    launcher=home/".local/bin/esnafci-portable"
    desktop=data/"applications/esnafci-portable.desktop"
    for path in (launcher,desktop):
        if path.is_symlink() or (path.exists() and MARKER not in path.read_text(encoding="utf-8")[:300]):
            raise SystemExit("Refusing to overwrite unmanaged path: "+str(path))
    if target.exists() or target.is_symlink():raise SystemExit("Version already installed: "+str(target))
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".install-",dir=base) as tmp:
        staged=Path(tmp)/"bundle"
        shutil.copytree(source,staged,symlinks=False)
        staged.rename(target)
    def write_owned(path,contents,mode):
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(prefix=".esnafci-",dir=path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as h:h.write(contents)
            os.chmod(temp,mode);os.replace(temp,path)
        finally:
            if os.path.exists(temp):os.unlink(temp)
    command=shlex.quote(str(target/"esnafci"))
    write_owned(launcher,'#!/bin/sh\n# '+MARKER+'\nexec '+command+' "$@"\n',0o755)
    # freedesktop Exec quoting, no shell evaluation.
    escaped=str(launcher).replace("\\","\\\\").replace('"','\\"').replace('$','\\$').replace('`','\\`').replace('%','%%')
    icon=str(target/"app/assets/esnafci.svg").replace("\\","\\\\")
    write_owned(desktop,'[Desktop Entry]\n# '+MARKER+'\nType=Application\nName=Esnafci (Portable)\nExec="'+escaped+'"\nIcon='+icon+'\nTerminal=false\nCategories=Office;\n',0o644)
    print("Installed:",target)
    print("Start:",launcher,"--demo")
    print("Existing Esnafci database was not modified.")
if __name__=="__main__":main()
