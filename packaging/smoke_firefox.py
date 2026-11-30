"""Opt-in real Firefox extension + desktop smoke via Marionette.
Exit 2 = prerequisites/extension loading blocked, 1 = actual failed test.
Uses disposable temp profile and synthetic demo database only.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MarionetteClient:
    def __init__(self, port, timeout=15):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buf = b""
        self.mid = 0
        self.hello = self._recv()

    def _recv(self):
        while b":" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("Marionette EOF")
            self.buf += chunk
        length_s, rest = self.buf.split(b":", 1)
        length = int(length_s)
        while len(rest) < length:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("Marionette EOF")
            rest += chunk
        self.buf = rest[length:]
        return json.loads(rest[:length].decode("utf-8"))

    def cmd(self, method, params=None):
        self.mid += 1
        payload = json.dumps([0, self.mid, method, params or {}]).encode("utf-8")
        self.sock.sendall(f"{len(payload)}:".encode("ascii") + payload)
        resp = self._recv()
        if resp[2] is not None:
            raise RuntimeError(f"{method} failed: {resp[2]}")
        return resp[3]

    def close(self):
        self.sock.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--executable", help="Existing Firefox binary")
    args = p.parse_args()
    binary = args.executable or shutil.which("firefox")
    if not binary:
        print("REAL_FIREFOX=BLOCKED; REASON=FIREFOX_MISSING")
        return 2
    ext = (ROOT / "dist/extension-firefox").resolve()
    if not (ext / "manifest.json").is_file():
        print("REAL_FIREFOX=BLOCKED; REASON=EXTENSION_PACKAGE_MISSING")
        return 2

    with tempfile.TemporaryDirectory(prefix="esnafci-firefox-") as tmp:
        prof = Path(tmp) / "profile"
        prof.mkdir()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            mport = s.getsockname()[1]
        (prof / "user.js").write_text(
            f'user_pref("marionette.port", {mport});\n'
            'user_pref("xpinstall.signatures.required", false);\n'
            'user_pref("browser.shell.checkDefaultBrowser", false);\n',
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.update({"HOME": tmp, "MOZ_HEADLESS": "1", "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1", "TMPDIR": tmp})
        proc = subprocess.Popen(
            [binary, "--headless", "--no-remote", "--marionette", "--profile", str(prof), "about:blank"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        client = None
        try:
            for _ in range(75):
                if proc.poll() is not None:
                    print("REAL_FIREFOX=BLOCKED; REASON=FIREFOX_LAUNCH_FAILED")
                    return 2
                try:
                    client = MarionetteClient(mport)
                    break
                except OSError:
                    time.sleep(0.2)
            if client is None:
                print("REAL_FIREFOX=BLOCKED; REASON=MARIONETTE_TIMEOUT")
                return 2

            client.cmd("WebDriver:NewSession", {"capabilities": {}})
            addon = client.cmd("Addon:Install", {"path": str(ext), "temporary": True})
            if addon.get("value") != "commerce-hub@trickybogard":
                print("REAL_FIREFOX=BLOCKED; REASON=ADDON_ID_MISMATCH")
                return 2

            client.cmd("Marionette:SetContext", {"value": "chrome"})
            uuids_raw = client.cmd(
                "WebDriver:ExecuteScript",
                {"script": "return Services.prefs.getStringPref('extensions.webextensions.uuids', '{}');", "args": []},
            )["value"]
            client.cmd("Marionette:SetContext", {"value": "content"})
            uuid_map = json.loads(uuids_raw)
            ext_uuid = uuid_map.get("commerce-hub@trickybogard")
            if not ext_uuid:
                print("REAL_FIREFOX=BLOCKED; REASON=EXTENSION_UUID_UNAVAILABLE")
                return 2

            client.cmd("WebDriver:Navigate", {"url": f"moz-extension://{ext_uuid}/panel.html"})
            # Verify all 30 locales, RTL direction, Intl formatting, theme persistence, and bulk TSV.
            result = client.cmd(
                "WebDriver:ExecuteScript",
                {
                    "script": """
                    const sel = document.getElementById('language');
                    const langs = Array.from(sel.options).map(o => o.value);
                    if (langs.length !== 30) return 'BAD_COUNT:' + langs.length;
                    for (const code of langs) {
                      sel.value = code;
                      sel.dispatchEvent(new Event('change'));
                      if (document.documentElement.lang !== code) return 'BAD_LANG:' + code;
                      const wantDir = (code === 'ar' || code === 'ur' || code === 'fa') ? 'rtl' : 'ltr';
                      if (document.documentElement.dir !== wantDir) return 'BAD_DIR:' + code;
                      const expected = new Intl.NumberFormat(code, {minimumFractionDigits:2, maximumFractionDigits:2}).format(50);
                      if (document.getElementById('contribution').textContent !== expected) return 'BAD_CALC:' + code;
                    }
                    sel.value = 'ar';
                    sel.dispatchEvent(new Event('change'));
                    document.getElementById('theme').click();
                    const theme = document.documentElement.dataset.theme;
                    document.querySelector('[data-view="batch"]').click();
                    document.getElementById('example').click();
                    document.getElementById('bulkCalc').click();
                    const bulk = document.getElementById('bulkOutput').value;
                    if (!bulk.includes('DEMO-1') || document.getElementById('download').disabled) return 'BAD_BULK';
                    return 'OK:' + theme;
                    """,
                    "args": [],
                },
            )["value"]
            if not isinstance(result, str) or not result.startswith("OK:"):
                raise AssertionError(f"Firefox extension check failed: {result}")
            saved_theme = result.split(":", 1)[1]
            client.cmd("WebDriver:Refresh", {})
            persisted = client.cmd(
                "WebDriver:ExecuteScript",
                {"script": "return document.documentElement.lang + ':' + document.documentElement.dataset.theme;", "args": []},
            )["value"]
            if persisted != f"ar:{saved_theme}":
                raise AssertionError(f"Firefox reload state mismatch: {persisted}")
            print("REAL_FIREFOX_EXTENSION_RUNTIME=PASS; LOCALES=30/30; THEME=PASS; BULK=PASS", flush=True)

            # Verify desktop HTML + RTL/localization inside real Firefox against local 127.0.0.1 demo.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                dport = sock.getsockname()[1]
            denv = os.environ.copy()
            denv.update({"XDG_DATA_HOME": tmp, "TMPDIR": tmp, "PYTHONDONTWRITEBYTECODE": "1"})
            dproc = subprocess.Popen(
                [sys.executable, str(ROOT / "desktop.py"), "--demo", "--port", str(dport), "--no-browser"],
                env=denv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                for _ in range(100):
                    if dproc.poll() is not None:
                        raise RuntimeError("Demo launcher stopped")
                    try:
                        with socket.create_connection(("127.0.0.1", dport), timeout=0.2):
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Demo launch timeout")

                client.cmd("WebDriver:Navigate", {"url": f"http://127.0.0.1:{dport}/?view=catalog"})
                desktop_ok = client.cmd(
                    "WebDriver:ExecuteScript",
                    {
                        "script": """
                        const form = document.querySelector('.language-form');
                        form.querySelector('select').value = 'en';
                        form.querySelector('button').click();
                        return true;
                        """,
                        "args": [],
                    },
                )["value"]
                assert desktop_ok is True
                time.sleep(0.4)
                body_text = client.cmd(
                    "WebDriver:ExecuteScript",
                    {"script": "return document.documentElement.lang + '|' + document.body.innerText;", "args": []},
                )["value"]
                assert body_text.startswith("en|") and "Central product catalog" in body_text
                client.cmd(
                    "WebDriver:ExecuteScript",
                    {
                        "script": """
                        const form = document.querySelector('.language-form');
                        form.querySelector('select').value = 'ar';
                        form.querySelector('button').click();
                        return true;
                        """,
                        "args": [],
                    },
                )
                time.sleep(0.4)
                rtl_state = client.cmd(
                    "WebDriver:ExecuteScript",
                    {
                        "script": "return document.documentElement.lang + ':' + document.documentElement.dir + ':' + Boolean(document.querySelector('main div[lang=\"ar\"][dir=\"rtl\"]'));",
                        "args": [],
                    },
                )["value"]
                assert rtl_state == "ar:rtl:true", rtl_state
                print("REAL_FIREFOX_DESKTOP_RUNTIME=PASS; REAL_FIREFOX_RTL=PASS; REAL_FIREFOX=PASS")
            finally:
                dproc.terminate()
                try:
                    dproc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    dproc.kill()
                    dproc.wait()
        finally:
            if client is not None:
                try:
                    client.close()
                except OSError:
                    pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
