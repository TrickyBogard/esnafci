"""Smoke-test launcher or built EXE with synthetic data. No external access."""
import argparse
from http.client import HTTPConnection
import signal
import subprocess
import socket
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import os
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",nargs="+",help="Executable or python desktop.py")
    args=p.parse_args()
    with socket.socket() as s:
        s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    with TemporaryDirectory() as tmp:
        env=os.environ.copy()
        env.update({"XDG_DATA_HOME":tmp,"LOCALAPPDATA":tmp,"PYTHONDONTWRITEBYTECODE":"1","TMPDIR":tmp,"TEMP":tmp,"TMP":tmp})
        popen_kwargs={}
        if os.name=="nt":
            popen_kwargs["creationflags"]=getattr(subprocess,"CREATE_NEW_PROCESS_GROUP",0)
        with open(Path(tmp)/"log","w+b") as log:
            child=subprocess.Popen(args.command+["--demo","--port",str(port),"--no-browser"],stdout=log,stderr=subprocess.STDOUT,env=env,**popen_kwargs)
            try:
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    if child.poll() is not None:break
                    try:
                        with socket.create_connection(("127.0.0.1",port),timeout=1):break
                    except OSError:time.sleep(.2)
                else:raise RuntimeError("Launch timeout")
                if child.poll() is not None:raise RuntimeError("Launcher stopped")
                for path,expected in [("/",b"Esnafci"),("/help",b"Esnafci"),("/studio",b"Esnafci"),("/assets/workspace.js",b"function"),("/samples/products-demo.csv",b"DEMO-001")]:
                    c=HTTPConnection("127.0.0.1",port,timeout=15)
                    try:
                        c.request("GET",path)
                        r=c.getresponse();body=r.read()
                        if r.status!=200 or expected not in body:raise RuntimeError(f"{path}: {r.status}")
                    finally:c.close()
                print("DESKTOP_DEMO_HTTP_SMOKE=PASS")
            finally:
                # Forced exit only for disposable synthetic data; never a real catalog.
                if child.poll() is None:
                    if os.name=="nt":
                        ctrl_break=getattr(signal,"CTRL_BREAK_EVENT",None)
                        if ctrl_break is not None:
                            try:
                                child.send_signal(ctrl_break)
                                child.wait(timeout=5)
                            except (OSError,subprocess.TimeoutExpired):pass
                        if child.poll() is None:
                            subprocess.run(["taskkill","/PID",str(child.pid),"/T","/F"],capture_output=True,check=False,timeout=10)
                    else:
                        child.terminate()
                    if child.poll() is None:
                        try:child.wait(timeout=10)
                        except subprocess.TimeoutExpired:child.kill();child.wait()
                log.seek(0);print(log.read().decode("utf-8",errors="strict"))
if __name__=="__main__":main()
