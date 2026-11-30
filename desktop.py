"""Installed launcher. Keeps user data out of the installation directory."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import app
import core
import upgrade

def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass

def data_dir():
    if os.name == "nt":
        raw = os.environ.get("LOCALAPPDATA", "")
        base = Path(raw) if raw and Path(raw).is_absolute() else (Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        # XDG_DATA_HOME must be absolute.
        raw = os.environ.get("XDG_DATA_HOME", "")
        base = Path(raw) if raw and Path(raw).is_absolute() else (Path.home() / ".local" / "share")
    return base / "CommerceHub"

def main():
    configure_stdio()
    p=argparse.ArgumentParser(description="Esnafci Desktop — Free & Open Source")
    p.add_argument("--demo",action="store_true")
    p.add_argument("--port",type=int,default=8766)
    p.add_argument("--no-browser",action="store_true",help="Start without opening the browser")
    p.add_argument("--migrate",type=Path,help="Copy previous database only if installed target does not exist")
    args=p.parse_args()
    if not 1<=args.port<=65535: p.error("Port: 1–65535")
    if args.demo and args.migrate: p.error("--demo and --migrate are mutually exclusive")
    if hasattr(os, "umask"): os.umask(0o077)
    if args.demo:
        import demo_data, product_studio
        with tempfile.TemporaryDirectory(prefix="esnafci-demo-") as tmp:
            path=Path(tmp)/"demo.sqlite3"
            demo_data.populate(path)
            product_studio.populate_demo(path)
            app.serve(path,args.port,True,open_browser=not args.no_browser)
    else:
        directory=data_dir()
        core.private_default_dir(directory)
        path=directory/"commerce.sqlite3"
        if args.migrate:
            try:
                upgrade.upgrade(args.migrate,path)
            except (OSError,ValueError) as exc:
                p.exit(1,f"Migration failed; no existing target overwritten: {exc}\n")
        core.init(path)
        print(f"Veri / Data: {path}",flush=True)
        app.serve(path,args.port,False,open_browser=not args.no_browser,desktop=True)

if __name__=="__main__":
    main()
