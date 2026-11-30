"""Optional real Chromium GUI-flow smoke: disposable data; no host-browser launch."""
from pathlib import Path
import argparse
import shutil
import socket
import sys
import tempfile
import threading
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app
import core
import host_browser


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", help="Existing Chromium-compatible browser binary")
    args = parser.parse_args()
    # Match smoke_browser.py: use a full installed browser, not an uninstalled
    # Playwright headless-shell revision. Never download a browser here.
    with tempfile.TemporaryDirectory(prefix="esnafci-graphical-") as tmp, sync_playwright() as pw:
        bundled = Path(pw.chromium.executable_path)
        binary = args.executable or (str(bundled) if bundled.is_file() else None)
        if not binary:
            binary = next((path for name in ("chromium", "chromium-browser", "google-chrome", "brave-browser") if (path := shutil.which(name))), None)
        if not binary:
            parser.exit(2, "GRAPHICAL_SMOKE=BLOCKED; REASON=BROWSER_MISSING\n")

        db = Path(tmp) / "catalog.sqlite3"
        core.init(db)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        opened = threading.Event()
        files = []
        errors = []

        def launch(path):
            files.append(path)
            opened.set()
            return True

        def serve():
            try:
                app.serve(db, port, False, open_browser=True, desktop=True)
            except BaseException as exc:
                errors.append(exc)
                opened.set()

        with patch.object(host_browser, "open_access_page", side_effect=launch):
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            assert opened.wait(15) and not errors and len(files) == 1
            browser = pw.chromium.launch(executable_path=binary, headless=True, timeout=15000)
            try:
                context = browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900})
                welcome = context.new_page()
                welcome.goto(files[0].as_uri())
                code = welcome.locator("#access-code").input_value()
                assert code and code not in welcome.url
                with context.expect_page() as popup:
                    welcome.get_by_role("link", name="Esnafci'yi aç / Open Esnafci").click()
                ui = popup.value
                ui.wait_for_load_state()
                assert ui.url == f"http://127.0.0.1:{port}/"
                ui.locator('input[name="code"]').fill(code)
                ui.locator('form[action="/login"] button').click()
                ui.locator('form[action="/shutdown"] button').wait_for()
                assert code not in ui.url
                ui.locator('form[action="/shutdown"] button').click()
                ui.get_by_text("Uygulama kapatıldı.", exact=False).wait_for()
            finally:
                browser.close()
            thread.join(10)
            assert not thread.is_alive() and not files[0].exists() and not errors
        print("REAL_CHROMIUM_PRIVATE_WELCOME_LOGIN_QUIT=PASS")
        print("NATIVE_DESKTOP_ICON_OPEN=NOT_RUN")


if __name__ == "__main__":
    main()
