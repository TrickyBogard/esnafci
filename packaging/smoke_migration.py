"""Linux/macOS packaged normal-mode/migration integration smoke; disposable files only."""
from contextlib import closing
import hashlib
import http.client
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def resolve_core_dir(launcher):
    runtime = Path(launcher).resolve().parent
    return runtime if (runtime / "core.py").is_file() else ROOT


def main():
    launcher=Path(sys.argv[1]).resolve()
    runtime=launcher.parent
    core_dir=resolve_core_dir(launcher)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp); src=p/"old.sqlite3"; env=os.environ.copy()
        core_env=env.copy()
        core_env.update({"HOME":str(p/"home"),"XDG_DATA_HOME":str(p/"user"),"TMPDIR":tmp,"PYTHONDONTWRITEBYTECODE":"1","PYTHONPATH":str(core_dir)})
        env.update({"HOME":str(p/"home"),"XDG_DATA_HOME":str(p/"user"),"TMPDIR":tmp,"PYTHONDONTWRITEBYTECODE":"1"})
        if launcher.suffix==".py":
            env["PYTHONPATH"]=str(core_dir)
        (p/"home").mkdir(exist_ok=True)
        subprocess.run([sys.executable,"-c","import core,sys;core.init(sys.argv[1]);core.save_product(sys.argv[1],'MIG-1','Test migration','','TRY','12.25','8')",str(src)],cwd=core_dir,env=core_env,check=True)
        before=hashlib.sha256(src.read_bytes()).hexdigest()
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        def req(path,data=None,cookie=None):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
            h={}
            if cookie:h["Cookie"]=cookie
            if data is not None:h["Content-Type"]="application/x-www-form-urlencoded";h["Origin"]=f"http://127.0.0.1:{port}"
            try:
                c.request("POST" if data is not None else "GET",path,body=urlencode(data) if data is not None else None,headers=h)
                r=c.getresponse()
                return r.status,dict(r.getheaders()),r.read()
            finally:c.close()
        log=p/"launcher.log"
        cmd=([str(launcher)] if os.access(launcher,os.X_OK) and launcher.suffix!=".py" else [sys.executable,str(launcher)])+["--port",str(port),"--no-browser","--migrate",str(src)]
        with log.open("w",encoding="utf-8") as out:
            child=subprocess.Popen(cmd,cwd=runtime,env=env,stdout=out,stderr=subprocess.STDOUT)
            try:
                end=time.monotonic()+15
                while time.monotonic()<end:
                    if child.poll() is not None:raise RuntimeError("Launcher stopped")
                    try:
                        status,h,b=req("/")
                        break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError("Launcher timeout")
                assert status==401 and b"MIG-1" not in b
                code=re.search(r"Yerel giriş kodu \(bu başlatma için\): ([A-Za-z0-9_-]+)",log.read_text(encoding="utf-8")).group(1)
                csrf=re.search(rb'name="csrf" value="([^"]+)"',b).group(1).decode()
                status,h,b=req("/login",{"csrf":csrf,"code":code})
                assert status==303
                assert "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
                cookie=h["Set-Cookie"].split(";",1)[0]
                status,h,b=req("/?view=catalog",cookie=cookie)
                assert status==200 and b"MIG-1" in b
            finally:
                child.terminate()
                try:
                    child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        target=(p/"home/Library/Application Support/CommerceHub/commerce.sqlite3") if sys.platform=="darwin" else (p/"user/CommerceHub/commerce.sqlite3")
        with closing(sqlite3.connect(target)) as db:
            assert db.execute("SELECT cost,stock FROM products WHERE sku='MIG-1'").fetchone()==(1225,8)
        assert hashlib.sha256(src.read_bytes()).hexdigest()==before
        assert target.stat().st_mode&0o777==0o600
        assert target.parent.stat().st_mode&0o777==0o700
        r=subprocess.run(cmd,cwd=runtime,env=env,capture_output=True,timeout=10)
        assert r.returncode!=0 and hashlib.sha256(src.read_bytes()).hexdigest()==before
        print("NORMAL_MODE_AUTH=PASS; MIGRATION_NO_OVERWRITE=PASS; ORIGINAL_UNCHANGED=PASS; POSIX_PERMISSIONS=PASS")
if __name__=="__main__":main()
