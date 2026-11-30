"""Private graphical access-code page; never put the code in a URL or command line."""
from contextlib import contextmanager
from html import escape
from pathlib import Path
import os
import tempfile
import branding


@contextmanager
def access_page(directory, port, code):
    """Store only for the running session, in the existing private user directory."""
    with tempfile.TemporaryDirectory(prefix="launch-", dir=directory) as temp:
        path = Path(temp) / "Esnafci.html"
        # Exclusive creation inside a new private directory, not a predictable shared path.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        url = f"http://127.0.0.1:{int(port)}/"
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f'''<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Esnafci · Local access / Yerel giriş</title><style>
body{{font:17px system-ui,sans-serif;background:#f5f7f9;color:#1b2936;margin:0;padding:24px}}
main{{max-width:560px;margin:8vh auto;background:white;border:1px solid #d3dce4;border-radius:16px;padding:28px}}
h1{{margin-top:0;display:flex;align-items:center;gap:12px}} h1 svg{{width:48px;height:48px;flex-shrink:0}} small{{color:#465565}} input{{box-sizing:border-box;width:100%;padding:12px;font:15px monospace;border:1px solid #9aabba;border-radius:8px}}
a{{display:inline-block;margin:12px 0;padding:13px 20px;background:#125c4a;color:white;border-radius:8px;text-decoration:none;font-weight:bold}}
</style></head><body><main><h1>{branding.svg_markup()}Esnafci</h1>
<p><b>Yerel çalışma alanı hazır.</b> Aşağıdaki özel giriş kodunu kopyalayın ve Esnafci'yi açın.</p>
<p lang="en"><b>Your local workspace is ready.</b> Copy the private access code below, then open Esnafci.</p>
<label for="access-code">Giriş kodu / Access code</label>
<input id="access-code" value="{escape(code, quote=True)}" readonly autocomplete="off" spellcheck="false" dir="ltr">
<p><a href="{url}" target="_blank" rel="noopener noreferrer">Esnafci'yi aç / Open Esnafci</a></p>
<small>Bu sayfayı özel tutun. Kod yalnızca bu başlatma için geçerlidir.<br>
<span lang="en">Keep this page private. The code is valid only for this application run.</span></small>
</main></body></html>''')
        yield path
