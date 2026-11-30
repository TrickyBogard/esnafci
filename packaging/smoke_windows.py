"""Windows native verification: portable EXE normal-mode auth, migration, UTF-8 output, SQLite close, and Inno Setup install/uninstall."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import http.client
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]

@contextmanager
def retrying_temporary_directory(attempts=12, delay=0.5):
    """Retry Windows temp cleanup when the uninstaller/AV briefly holds a file handle."""
    temp = tempfile.TemporaryDirectory()
    try:
        yield temp.name
    finally:
        last_error = None
        for _ in range(attempts):
            try:
                temp.cleanup()
                last_error = None
                break
            except PermissionError as exc:
                last_error = exc
                time.sleep(delay)
        if last_error is not None:
            raise last_error



def terminate_process_tree(child, port=None):
    """Gracefully stop a PyInstaller process (and any onefile child tree) and verify exit."""
    if child.poll() is None:
        if os.name == "nt":
            ctrl_break = getattr(signal, "CTRL_BREAK_EVENT", None)
            if ctrl_break is not None:
                try:
                    child.send_signal(ctrl_break)
                    child.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if child.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
        else:
            child.terminate()
        if child.poll() is None:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=10)
    assert child.poll() is not None, "Process did not terminate cleanly"
    if port is not None:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    time.sleep(0.1)
            except OSError:
                break
        else:
            raise RuntimeError(f"Port {port} remained open after process termination")


def verify_exe(exe_path):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        src = p / "old.sqlite3"
        env = os.environ.copy()
        env.update({"LOCALAPPDATA": str(p / "localapp"), "TMP": tmp, "TEMP": tmp, "PYTHONDONTWRITEBYTECODE": "1"})
        subprocess.run(
            [sys.executable, "-c", "import core,sys;core.init(sys.argv[1]);core.save_product(sys.argv[1],'WIN-1','Win migration','','TRY','14.50','6')", str(src)],
            cwd=ROOT,
            env=env,
            check=True,
        )
        before = hashlib.sha256(src.read_bytes()).hexdigest()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        def req(path, data=None, cookie=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            h = {}
            if cookie:
                h["Cookie"] = cookie
            if data is not None:
                h["Content-Type"] = "application/x-www-form-urlencoded"
                h["Origin"] = f"http://127.0.0.1:{port}"
            try:
                c.request("POST" if data is not None else "GET", path, body=urlencode(data) if data is not None else None, headers=h)
                r = c.getresponse()
                return r.status, dict(r.getheaders()), r.read()
            finally:
                c.close()

        log = p / "win.log"
        cmd = [str(exe_path), "--port", str(port), "--no-browser", "--migrate", str(src)]
        popen_kwargs = {}
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        with log.open("w", encoding="utf-8") as out:
            child = subprocess.Popen(cmd, cwd=p, env=env, stdout=out, stderr=subprocess.STDOUT, **popen_kwargs)
            try:
                end = time.monotonic() + 25
                while time.monotonic() < end:
                    if child.poll() is not None:
                        raise RuntimeError("Windows EXE stopped unexpectedly")
                    try:
                        status, _, body = req("/")
                        break
                    except OSError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Windows EXE timeout")
                assert status == 401 and b"WIN-1" not in body
                # Windowed EXE has no console; read its private graphical access page.
                pages = list((p / "localapp/CommerceHub").glob("launch-*/Esnafci.html"))
                assert len(pages) == 1, pages
                welcome = pages[0].read_text(encoding="utf-8")
                code = re.search(r'id="access-code" value="([A-Za-z0-9_-]+)"', welcome).group(1)
                assert code not in log.read_text(encoding="utf-8")
                assert "Yerel çalışma alanı hazır" in welcome
                csrf = re.search(rb'name="csrf" value="([^"]+)"', body).group(1).decode()
                status, headers, _ = req("/login", {"csrf": csrf, "code": code})
                assert status == 303
                assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
                cookie = headers["Set-Cookie"].split(";", 1)[0]
                status, _, body = req("/?view=catalog", cookie=cookie)
                assert status == 200 and b"WIN-1" in body
                assert req("/shutdown", {"csrf": csrf}, cookie)[0] == 200
                child.wait(timeout=20)
                assert child.returncode == 0
                assert not list((p / "localapp/CommerceHub").glob("launch-*/Esnafci.html"))
            finally:
                terminate_process_tree(child, port=port)

        # Replay the exact normal user lifecycle, on the SAME port, data
        # directory and with the previous browser's cookie/form still present.
        restart_cmd = [str(exe_path), "--port", str(port), "--no-browser"]
        with log.open("w", encoding="utf-8") as out:
            child = subprocess.Popen(restart_cmd, cwd=p, env=env, stdout=out, stderr=subprocess.STDOUT, **popen_kwargs)
            try:
                end = time.monotonic() + 40
                while time.monotonic() < end:
                    if child.poll() is not None:
                        raise RuntimeError("Windows EXE stopped on immediate restart")
                    try:
                        status, _, body = req("/", cookie=cookie)
                        break
                    except OSError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Windows EXE restart timeout")
                assert status == 401 and b"WIN-1" not in body
                pages = list((p / "localapp/CommerceHub").glob("launch-*/Esnafci.html"))
                assert len(pages) == 1
                welcome = pages[0].read_text(encoding="utf-8")
                new_code = re.search(r'id="access-code" value="([A-Za-z0-9_-]+)"', welcome).group(1)
                new_csrf = re.search(rb'name="csrf" value="([^"]+)"', body).group(1).decode()
                assert new_code != code and new_csrf != csrf
                # A duplicate windowed run must be rejected without disturbing
                # the active gate or presenting a second welcome code.
                duplicate = subprocess.Popen(restart_cmd, cwd=p, env=env, stdout=out, stderr=subprocess.STDOUT, **popen_kwargs)
                try:
                    assert duplicate.wait(timeout=25) != 0
                finally:
                    terminate_process_tree(duplicate)
                assert list((p / "localapp/CommerceHub").glob("launch-*/Esnafci.html")) == pages
                status, headers, body = req("/login", {"csrf": csrf, "code": new_code}, cookie)
                assert status == 403 and "Set-Cookie" not in headers
                assert b'action="/login"' in body and new_csrf.encode() in body
                assert new_code.encode() not in body and b"WIN-1" not in body
                assert req("/login", {"csrf": new_csrf, "code": code})[0] == 403
                status, headers, _ = req("/login", {"csrf": new_csrf, "code": " " + new_code + "\r\n"})
                assert status == 303
                new_cookie = headers["Set-Cookie"].split(";", 1)[0]
                assert new_cookie != cookie
                status, _, body = req("/?view=catalog", cookie=new_cookie)
                assert status == 200 and b"WIN-1" in body
                assert req("/logout", {"csrf": new_csrf}, new_cookie)[0] == 303
                assert req("/", cookie=new_cookie)[0] == 401
                status, headers, _ = req("/login", {"csrf": new_csrf, "code": new_code})
                assert status == 303
                new_cookie = headers["Set-Cookie"].split(";", 1)[0]
                assert req("/shutdown", {"csrf": new_csrf}, new_cookie)[0] == 200
                assert child.wait(timeout=25) == 0
                assert not list((p / "localapp/CommerceHub").glob("launch-*/Esnafci.html"))
                assert new_code not in log.read_text(encoding="utf-8")
                print("WINDOWS_RESTART_RELOGIN_DUPLICATE_AND_STALE_FORM=PASS")
            finally:
                terminate_process_tree(child, port=port)

        target = p / "localapp/CommerceHub/commerce.sqlite3"
        with closing(sqlite3.connect(target)) as db:
            assert db.execute("SELECT cost,stock FROM products WHERE sku='WIN-1'").fetchone() == (1450, 6)
        assert hashlib.sha256(src.read_bytes()).hexdigest() == before
        repeat = subprocess.run(cmd, cwd=p, env=env, capture_output=True, timeout=15)
        repeat_out = (repeat.stdout or b"").decode("utf-8", errors="strict")
        repeat_err = (repeat.stderr or b"").decode("utf-8", errors="strict")
        assert repeat.returncode != 0 and hashlib.sha256(src.read_bytes()).hexdigest() == before
        print("WINDOWS_EXE_AUTH=PASS; WINDOWS_GRAPHICAL_ACCESS_PAGE=PASS; WINDOWS_SQLITE_CLOSED=PASS; WINDOWS_PROCESS_EXIT=PASS; WINDOWS_MIGRATION_NO_OVERWRITE=PASS")


def verify_installer(setup_exe):
    if not setup_exe or not Path(setup_exe).is_file():
        raise FileNotFoundError(f"Windows installer missing: {setup_exe}")
    with retrying_temporary_directory() as tmp:
        p = Path(tmp)
        install_dir = p / "app"
        localapp = p / "localapp"
        env = os.environ.copy()
        env.update({"LOCALAPPDATA": str(localapp), "TMP": tmp, "TEMP": tmp})
        subprocess.run([str(setup_exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", f"/DIR={install_dir}"], env=env, check=True)
        installed_exe = install_dir / "Esnafci.exe"
        assert installed_exe.is_file(), "Installed Esnafci.exe missing"
        subprocess.run([sys.executable, str(ROOT / "packaging/smoke_desktop.py"), str(installed_exe)], env=env, check=True)
        user_db = localapp / "CommerceHub/commerce.sqlite3"
        subprocess.run([sys.executable, "-c", "import core,sys;core.init(sys.argv[1]);core.save_product(sys.argv[1],'KEEP-WIN','Keep','','TRY','9.99','2')", str(user_db)], cwd=ROOT, env=env, check=True)
        before = hashlib.sha256(user_db.read_bytes()).hexdigest()
        unins = next(install_dir.glob("unins*.exe"), None)
        if not unins or not unins.is_file():
            raise FileNotFoundError("Uninstaller (unins*.exe) missing; installer/uninstall check failed")
        subprocess.run([str(unins), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], env=env, check=True)
        assert user_db.is_file() and hashlib.sha256(user_db.read_bytes()).hexdigest() == before
        print("WINDOWS_INSTALLER=PASS; UNINSTALL_PRESERVES_DATA=PASS")


def _is_windows():
    return os.name == "nt"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("exe", type=Path, help="Path to dist/Esnafci.exe")
    p.add_argument("--setup", type=Path, help="Path to dist/Esnafci-Setup.exe")
    p.add_argument("--portable-only", action="store_true", help="Verify only portable EXE when no installer is tested (never emits WINDOWS_INSTALLER=PASS)")
    args = p.parse_args()
    if not _is_windows():
        print("WINDOWS_SMOKE=BLOCKED; REASON=NOT_WINDOWS")
        return 2
    verify_exe(args.exe.resolve())
    if args.portable_only and args.setup is None:
        print("WINDOWS_INSTALLER=NOT_RUN; REASON=PORTABLE_ONLY")
        return 0
    if args.setup is None or not args.setup.is_file():
        print(f"WINDOWS_INSTALLER=FAIL; REASON=SETUP_MISSING ({args.setup})")
        return 1
    verify_installer(args.setup.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
