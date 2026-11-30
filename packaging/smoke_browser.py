"""Opt-in real Chromium smoke. Temporary profile and demo database only.
Exit 2 = prerequisites/extension loading blocked, 1 = actual failed test.
No download, account sign-in, or existing browser profile access.
"""
import argparse,hashlib,os,shutil,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--executable",help="Existing Chromium-compatible browser binary")
    args=p.parse_args()
    try:from playwright.sync_api import sync_playwright
    except ImportError:
        print("REAL_BROWSER=BLOCKED; REASON=PLAYWRIGHT_MISSING");return 2
    ext=(ROOT/"dist/extension-chromium").resolve()
    if not (ext/"manifest.json").is_file():
        print("REAL_BROWSER=BLOCKED; REASON=EXTENSION_PACKAGE_MISSING");return 2
    # Chromium derives unpacked extension identity from the absolute path.
    extension_id="".join(chr(ord("a")+int(x,16)) for x in hashlib.sha256(os.fsencode(ext)).hexdigest()[:32])
    with tempfile.TemporaryDirectory(prefix="esnafci-browser-") as tmp, sync_playwright() as pw:
        bundled=Path(pw.chromium.executable_path)
        binary=args.executable or (str(bundled) if bundled.is_file() else None)
        if binary is None:
            for name in ("chromium","chromium-browser","google-chrome","brave-browser"):
                candidate=shutil.which(name)
                if candidate:binary=candidate;break
        if not binary:
            print("REAL_BROWSER=BLOCKED; REASON=BROWSER_MISSING");return 2
        try:
            ctx=pw.chromium.launch_persistent_context(str(Path(tmp)/"profile"),
                    executable_path=binary,headless=True,timeout=15000,
                    args=["--disable-background-networking","--disable-sync","--no-first-run",
                          "--disable-extensions-except="+str(ext),"--load-extension="+str(ext)])
        except Exception as ex:
            print("REAL_BROWSER=BLOCKED; REASON=BROWSER_LAUNCH_FAILED",str(ex).splitlines()[0][:200]);return 2
        try:
            ctx.route("**/*",lambda route:route.continue_() if route.request.url.startswith(("chrome-extension://","http://127.0.0.1:")) else route.abort())
            page=ctx.new_page();page.set_default_timeout(8000)
            try:
                page.goto(f"chrome-extension://{extension_id}/panel.html")
                page.locator("#language option").first.wait_for(state="attached")
                identity=page.evaluate("() => typeof chrome!=='undefined' && chrome.runtime && chrome.runtime.id")
            except Exception:
                print("REAL_BROWSER=BLOCKED; REASON=UNPACKED_EXTENSION_UNAVAILABLE");return 2
            if identity!=extension_id:
                print("REAL_BROWSER=BLOCKED; REASON=EXTENSION_IDENTITY_UNVERIFIED");return 2
            # The actual extension context is now verified, not a file-page mock.
            langs=page.locator("#language option").evaluate_all("(xs)=>xs.map(x=>x.value)")
            assert len(langs)==30
            for code in langs:
                page.select_option("#language",code)
                assert page.locator("html").get_attribute("lang")==code
                assert page.locator("html").get_attribute("dir")==("rtl" if code in ("ar","ur","fa") else "ltr")
                expected=page.evaluate("(l)=>new Intl.NumberFormat(l,{minimumFractionDigits:2,maximumFractionDigits:2}).format(50)",code)
                assert page.locator("#contribution").inner_text()==expected,code
            page.select_option("#language","ar")
            page.click("#theme");theme=page.locator("html").get_attribute("data-theme")
            page.reload();assert page.locator("html").get_attribute("lang")=="ar"
            assert page.locator("html").get_attribute("data-theme")==theme
            page.click('[data-view="batch"]');page.click("#example");page.click("#bulkCalc")
            assert "DEMO-1" in page.locator("#bulkOutput").input_value()
            assert not page.locator("#download").is_disabled()
            print("REAL_EXTENSION_RUNTIME=PASS; LOCALES=30/30; THEME=PASS; BULK=PASS",flush=True)
            # Actual desktop HTML + local JS in same disposable browser profile.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            env=os.environ.copy();env.update({"XDG_DATA_HOME":tmp,"TMPDIR":tmp,"PYTHONDONTWRITEBYTECODE":"1"})
            proc=subprocess.Popen([sys.executable,str(ROOT/"desktop.py"),"--demo","--port",str(port),"--no-browser"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if proc.poll() is not None:raise RuntimeError("Demo launcher stopped")
                    try:
                        with socket.create_connection(("127.0.0.1",port),timeout=.2):break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError("Demo launch timeout")
                page.goto(f"http://127.0.0.1:{port}/?view=catalog")
                page.locator(".language-form select").select_option("en")
                page.locator(".language-form button").click()
                assert page.locator("html").get_attribute("lang")=="en"
                assert page.get_by_text("Central product catalog",exact=True).is_visible()
                page.goto(f"http://127.0.0.1:{port}/studio")
                assert page.locator("html").get_attribute("lang")=="en"
                assert page.get_by_text("Product preparation",exact=True).count()>0
                page.goto(f"http://127.0.0.1:{port}/?view=catalog")
                page.locator(".language-form select").select_option("ar")
                page.locator(".language-form button").click()
                assert page.locator("html").get_attribute("lang")=="ar"
                assert page.locator("html").get_attribute("dir")=="rtl"
                assert page.locator('main div[lang="ar"][dir="rtl"]').count()==1
                page.locator("[data-row-select]").first.check()
                assert "1 " in page.locator("[data-grid-count]").inner_text()
                print("REAL_DESKTOP_RUNTIME=PASS; REAL_DESKTOP_RTL=PASS; REAL_BROWSER=PASS")
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        finally:ctx.close()
    return 0

if __name__=="__main__":sys.exit(main())
