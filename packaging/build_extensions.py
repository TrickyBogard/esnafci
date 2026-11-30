"""Create local unpacked extension bundles and ZIP store upload candidates."""
import json
import zipfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from brand_assets import render_icon
ROOT=Path(__file__).resolve().parents[1]
def manifest(target):
    m={"manifest_version":3,"name":"Esnafci","version":"0.22.1",
       "description":"Free local-first ecommerce pricing and bulk contribution calculator.",
       "action":{"default_popup":"panel.html","default_title":"Esnafci","default_icon":{"16":"icon16.png","32":"icon32.png","48":"icon48.png","128":"icon128.png"}},
       "icons":{"16":"icon16.png","32":"icon32.png","48":"icon48.png","128":"icon128.png"},
       "content_security_policy":{"extension_pages":"script-src 'self'; object-src 'none'; connect-src 'none'; base-uri 'none'"}}
    if target=="chromium":
        m.update({"permissions":["sidePanel"],"side_panel":{"default_path":"panel.html"}})
    elif target in ("firefox","opera"):
        m["sidebar_action"]={"default_title":"Esnafci","default_panel":"panel.html","default_icon":"icon48.png"}
        if target=="firefox":
            m["browser_specific_settings"]={"gecko":{"id":"commerce-hub@trickybogard","strict_min_version":"140.0","data_collection_permissions":{"required":["none"]}}}
    else: raise ValueError(target)
    return m
def main():
    import runpy;runpy.run_path(str(ROOT/"packaging/build_locales.py"))["build"]()
    out=ROOT/"dist";out.mkdir(exist_ok=True)
    for target in ("chromium","firefox","opera"):
        folder=out/f"extension-{target}";folder.mkdir(exist_ok=True)
        for name in ("panel.html","panel.css","panel.js","math.js","locales.js"):
            (folder/name).write_bytes((ROOT/"extension"/name).read_bytes())
        for name in ("LICENSE","NOTICE","PRIVACY.md","TERMS.md","SECURITY.md","THIRD_PARTY_NOTICES.md"):
            (folder/name).write_bytes((ROOT/name).read_bytes())
        for n in (16,32,48,128):
            render_icon(n).save(folder/f"icon{n}.png")
        (folder/"manifest.json").write_text(json.dumps(manifest(target),indent=2)+"\n")
        with zipfile.ZipFile(out/f"esnafci-{target}-0.22.1.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.iterdir()):
                if f.is_file():z.write(f,f.name)
if __name__=="__main__":main()
