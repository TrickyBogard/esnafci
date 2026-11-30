"""Offline, responsive application shell with an optional same-origin script. No CDN or external network I/O."""
from html import escape
import json
from urllib.parse import urlencode
import i18n

NAV=(
    ("overview","Genel bakış","/","▦",""),
    ("catalog","Ürünler","/?view=catalog","▤",""),
    ("channels","Kanallar ve şablonlar","/channels","⊞",""),
    ("simulation","Siparişler","/?view=simulation","↳",""),
    ("finance","Finans","/?view=finance","₺",""),
    ("automation","Stok & fiyat","/?view=automation","↻","OTOMASYON"),
    ("publishing","Toplu listeleme","/publishing","⇥",""),
    ("reads","Kanal veri merkezi","/reads","▥","BAĞLANTILAR"),
    ("adapters","Satış kanalları","/?view=adapters","◎",""),
    ("help","Yardım","/help","?",""),
)
VIEWS={k for k,_,_,_,_ in NAV if k not in ("reads","publishing","help","channels")}
ADVANCED={"automation","publishing","reads","adapters"}
NAV_LANGUAGE={"overview":"overview","catalog":"catalog","channels":"channelsTemplates","simulation":"orders","finance":"finance","automation":"stockPrice","publishing":"publishing","reads":"reads","adapters":"channels","help":"help"}
def label(key,original):
    return esc(original if i18n.current()=="tr" else i18n.t(key))
def nav_label(key,original):
    return label(NAV_LANGUAGE[key],original)
def display_title(title):
    for key,name,*_ in NAV:
        if title==name:return nav_label(key,name)
    return esc(i18n.detail(title))
def html_language():
    code=i18n.current()
    return f'lang="{code}"'+(f' dir="{i18n.direction()}"' if code!="tr" else "")
def language_picker(token,return_to):
    if not token:return ""
    opts="".join(f'<option value="{esc(code)}" lang="{esc(code)}"{" selected" if code==i18n.current() else ""}>{esc(loc["name"])}</option>' for code,loc in i18n.LOCALES.items())
    return f'<form class="language-form" method="post" action="/language"><input type="hidden" name="csrf" value="{esc(token)}"><input type="hidden" name="return_to" value="{esc(return_to)}"><select name="mode" aria-label="{esc(i18n.t("language"))}" title="{esc(i18n.t("language"))}">{opts}</select><button class="btn secondary small" type="submit">OK</button></form>'


CSS="""
.language-form{display:flex;align-items:center;gap:4px;margin:0;flex:none}.language-form select{max-width:126px;min-width:74px;padding:6px;font-size:12px;border-radius:7px}.language-form button{margin:0;min-height:30px;padding:4px 7px}.login-shell .language-form button{width:auto}.language-notice{margin:0 0 12px;padding:8px 12px;background:var(--subtle);color:var(--muted);border-radius:7px;font-size:12px}.language-form select:focus-visible{outline:2px solid var(--focus)}

:root{font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color-scheme:light;--ink:#12172A;--muted:#525C75;--brand:#253161;--link:#9B1555;--brand-hover:#192143;--button-text:#fff;--line:#DDE2EA;--paper:#fff;--page:#F6F7F9;--subtle:#EEF1F5;--hover:#F1F3F7;--stripe:#FAFBFC;--input:#fff;--input-border:#AEB8C8;--focus:#AC195F;--side:#F0F2F7;--side-text:#34415D;--side-muted:#55627C;--side-border:#DCE2ED;--side-hover:#E5EAF2;--side-active:#E1E6F1;--gold:#E3B947;--gold-text:#392a02;--hero-start:#1c244a;--hero-end:#39346b;--hero-text:#e6e6f5;--hero-border:#a8aace;--notice-bg:#FFF6D8;--notice-line:#E7CF83;--notice-text:#745500;--ok-bg:#E5F3EA;--ok-line:#B4D8BC;--ok-text:#12603A;--error-bg:#FCE8EC;--error-line:#f1b7c6;--error-text:#A51D35;--neutral-bg:#EEF1F5;--neutral-text:#49536B;--shadow:#20254108;color:var(--ink);background:var(--page);--signature:#AC195F}
:root[data-theme="dark"]{color-scheme:dark;--ink:#EEF1F7;--muted:#A7B3C9;--brand:#3B53B8;--link:#FF8FC4;--brand-hover:#31469F;--button-text:#fff;--line:#28334E;--paper:#141A2B;--page:#0D111C;--subtle:#1C243B;--hover:#202A43;--stripe:#171E31;--input:#101627;--input-border:#64728F;--focus:#E04B8E;--side:#101626;--side-text:#e8e7f4;--side-muted:#b7bfdc;--side-border:#343d60;--side-hover:#272e51;--side-active:#26314D;--gold:#E3B947;--gold-text:#322500;--hero-start:#28335e;--hero-end:#3f3870;--hero-text:#e4e6f7;--hero-border:#a8b2d8;--notice-bg:#342A15;--notice-line:#8B6C28;--notice-text:#FFE29A;--ok-bg:#16372B;--ok-line:#397B60;--ok-text:#83E4B0;--error-bg:#3F2230;--error-line:#98536d;--error-text:#FFB1B9;--neutral-bg:#253047;--neutral-text:#C1CBDE;--shadow:#00000012;--signature:#E04B8E}
*{box-sizing:border-box}body{margin:0;line-height:1.45;font-size:14px}a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}
a:focus-visible,button:focus-visible,input:focus-visible,summary:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
.layout{display:grid;grid-template-columns:218px minmax(0,1fr);min-height:100vh}.sidebar{min-width:0;position:sticky;top:0;height:100vh;overflow:auto;background:var(--side);color:var(--side-text);padding:20px 12px 16px;display:flex;flex-direction:column}
.brand{display:flex;gap:12px;align-items:center;padding:0 8px 14px;color:white;text-decoration:none!important}.brandmark{display:grid;place-items:center;width:32px;height:32px;border-radius:5px;background:var(--side-active);color:#fff;border-left:3px solid var(--signature);font-size:20px;font-weight:800;flex:none}.brand b{display:block;line-height:1.2;font-size:16px}.brand small{display:block;color:var(--side-muted);font-size:11px;letter-spacing:.07em;margin-top:4px}
.nav-group{display:block;color:var(--side-muted);font-size:10px;font-weight:750;letter-spacing:.13em;padding:21px 10px 5px}.nav-link{display:flex;gap:12px;align-items:center;padding:9px 10px;color:var(--side-text);border-radius:4px;font-weight:550;font-size:14px;white-space:nowrap}.nav-link:hover{background:var(--side-hover);color:white;text-decoration:none}.nav-link[aria-current=page]{background:var(--side-active);color:#fff;font-weight:700;box-shadow:inset 3px 0 var(--signature)}[dir="rtl"] .nav-link[aria-current=page]{box-shadow:inset -3px 0 var(--signature)}.nav-icon{width:20px;text-align:center;font-size:15px;color:var(--side-muted)}.side-bottom{margin-top:auto;padding:18px 12px 0;color:var(--side-text);border-top:1px solid var(--side-border);font-size:12px}.side-bottom small{color:var(--side-muted)}
.workspace{min-width:0}.topbar{height:52px;padding:0 24px;display:flex;align-items:center;justify-content:space-between;gap:12px;background:var(--paper);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}.crumb{color:var(--muted);font-size:13px}.crumb b{color:var(--ink)}.mode-chip{display:inline-flex;align-items:center;gap:7px;padding:5px 9px;border:1px solid var(--notice-line);background:var(--notice-bg);color:var(--notice-text);border-radius:4px;font-weight:700;font-size:12px;white-space:nowrap}.mode-chip:before{content:"";width:7px;height:7px;background:var(--gold);border-radius:50%}
main{max-width:1540px;margin:0 auto;padding:22px 24px 30px;display:grid;gap:14px;min-width:0}.view{display:grid;gap:14px;min-width:0}.view[hidden]{display:none}main:has(>.view :target)>.view,main:has(>.view:target)>.view{display:none}main:has(>.view :target)>.view:has(:target),main:has(>.view:target)>.view:target{display:grid}
.view :target,.view:target,article[id]{scroll-margin-top:85px}
.heading{display:flex;gap:18px;justify-content:space-between;align-items:flex-start}.heading h1{font-size:clamp(22px,2.3vw,27px);letter-spacing:-.025em;margin:0;line-height:1.2}.heading p{color:var(--muted);margin:6px 0 0}.eyebrow{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--link);font-weight:750;margin-bottom:9px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px}.stats>div{background:var(--paper);border:1px solid var(--line);border-radius:5px;padding:14px;min-width:0}.stats b{display:block;font-size:26px;letter-spacing:-.025em;line-height:1.3;margin:7px 0;color:var(--ink);font-variant-numeric:tabular-nums}.stats span{font-size:13px;color:var(--muted);font-weight:600}.stats small{display:block;font-size:11px}
article{background:var(--paper);border:1px solid var(--line);border-radius:5px;padding:16px;min-width:0}article h2{margin:0 0 10px;font-size:16px;letter-spacing:-.01em}h3{font-size:15px;margin:22px 0 10px;letter-spacing:-.01em}p{line-height:1.55}small{color:var(--muted);font-size:12px;line-height:1.55}.notice{padding:9px 12px;background:var(--notice-bg);color:var(--notice-text);border:1px solid var(--notice-line);border-radius:5px;font-size:13px;line-height:1.6}.success{background:var(--ok-bg);border-color:var(--ok-line);color:var(--ok-text)}.notice[role=alert]{background:var(--error-bg);border-color:var(--error-line);color:var(--error-text)}
form{margin:13px 0 15px}.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;align-items:end}.fields:empty{display:none}label{display:grid;gap:6px;font-weight:650;font-size:12px;color:var(--ink)}input,select,textarea,button{font:inherit}input,select,textarea{border:1px solid var(--input-border);background:var(--input);border-radius:5px;padding:7px 9px;color:var(--ink);min-width:0;width:100%;min-height:34px}textarea{resize:vertical}input::placeholder{color:var(--muted)}input[type=file]{background:var(--subtle)}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;border:1px solid transparent;padding:7px 12px;border-radius:5px;background:var(--brand);color:var(--button-text);font-weight:700;cursor:pointer;text-decoration:none!important;line-height:1.25;min-height:34px;font-size:13px}button{margin-top:12px}button:hover,.btn:hover{background:var(--brand-hover)}.btn.secondary{background:var(--paper);border-color:var(--input-border);color:var(--link)}.btn.secondary:hover{background:var(--hover)}.btn.small{padding:5px 10px;min-height:29px;font-size:12px}.actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.actions form{margin:0}.actions button{margin:0}
details{margin:12px 0;border:1px solid var(--line);border-radius:5px;padding:11px 13px}summary{cursor:pointer;font-weight:650;color:var(--link)}details[open]>summary{margin-bottom:10px}
.wrap{overflow:auto;border:1px solid var(--line);border-radius:5px;margin-top:13px;max-width:100%}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{padding:9px 10px;text-align:start;border-bottom:1px solid var(--line);vertical-align:middle;white-space:nowrap}input[inputmode="decimal"],input[inputmode="numeric"]{direction:ltr;text-align:end}th{background:var(--subtle);color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.035em;font-weight:750}tbody tr:last-child td{border-bottom:0}tbody tr:hover{background:var(--hover)}td form{margin:0}td button{margin-top:0;font-size:12px;min-height:30px;padding:7px 10px}td form:has(label) button{margin-top:7px}td ul{margin:0}.loss{color:var(--error-text);font-weight:700}.gain{color:var(--ok-text);font-weight:700}
.channels{display:flex;gap:8px;flex-wrap:wrap}.badge{display:inline-block;padding:5px 10px;border-radius:4px;background:var(--ok-bg);color:var(--ok-text);font-size:12px;font-weight:650}.badge.warn{background:var(--notice-bg);color:var(--notice-text)}.badge.neutral{background:var(--neutral-bg);color:var(--neutral-text)}
.hero{background:var(--paper);color:var(--ink);border:1px solid var(--line);padding:26px;display:flex;align-items:center;justify-content:space-between;gap:20px}.hero h2{font-size:26px;letter-spacing:-.04em;margin:3px 0}.hero p{color:var(--muted);max-width:580px}.hero .eyebrow{color:var(--link)}.hero .btn{background:var(--brand);color:var(--button-text)}.hero .btn.secondary{background:var(--paper);border-color:var(--input-border);color:var(--ink)}
.dashboard-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);gap:14px;align-items:start}.channel-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}.channel-card{border:1px solid var(--line);border-radius:5px;padding:13px;display:grid;gap:6px;min-width:0;color:var(--ink)}.channel-card:hover{background:var(--hover);text-decoration:none}.channel-card strong{font-size:14px;overflow-wrap:anywhere}.channel-card small{font-size:11px}.channel-symbol{display:inline-grid;width:31px;height:31px;place-items:center;border-radius:5px;background:var(--gold);color:var(--gold-text);font-weight:800}
.quick-list{display:grid;gap:8px}.quick{display:flex;align-items:center;justify-content:space-between;gap:10px;border:1px solid var(--line);padding:12px;border-radius:5px;color:var(--ink)}.quick:hover{background:var(--hover);text-decoration:none}.quick b{display:block;font-size:13px}.quick small{display:block}.quick-arrow{color:var(--link);font-size:19px}.stage-list{display:grid;gap:12px}.stage{display:flex;align-items:flex-start;gap:10px}.stage .step{display:grid;width:26px;height:26px;place-items:center;border-radius:50%;background:var(--gold);color:var(--gold-text);font-weight:800;flex:none}.stage b{display:block}.stage small{display:block}
.searchbar{display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap}.searchbar label{flex:1;min-width:160px}.searchbar button{margin:0}.empty{color:var(--muted)}
footer{font-size:11px;color:var(--muted);padding:8px 0;text-align:center}code{overflow-wrap:anywhere;white-space:normal;background:var(--subtle);padding:2px 4px;border-radius:4px}
@media(max-width:1060px){.dashboard-grid{grid-template-columns:1fr}.hero{align-items:flex-start;flex-direction:column}}
@media(max-width:850px){.layout{grid-template-columns:1fr}.sidebar{position:relative;height:auto;padding:15px;overflow:visible}.brand{padding:0 0 10px}.sidebar nav{display:flex;overflow-x:auto;gap:5px;padding:3px 0}.nav-group,.side-bottom{display:none}.nav-link{font-size:12px;padding:9px 11px}.topbar{position:static;padding:0 17px;height:54px}main{padding:18px 16px 28px}.view :target,.view:target,article[id]{scroll-margin-top:12px}article{padding:17px}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.heading{flex-direction:column}.hero{padding:20px}}
@media(max-width:420px){.stats>div{padding:13px}.stats b{font-size:25px}.mode-chip{font-size:10px}.crumb{font-size:11px}.fields{grid-template-columns:1fr}.channel-grid{grid-template-columns:1fr}.hero h2{font-size:23px}}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
.topbar-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}.theme-form{margin:0}.theme-toggle{margin:0;background:var(--subtle);border:1px solid var(--line);color:var(--ink);min-height:36px;font-size:12px;white-space:nowrap}.theme-toggle:hover{background:var(--hover)}.theme-toggle span{font-size:17px;line-height:1;color:var(--link)}.help-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}.help-grid article{display:flex;flex-direction:column;gap:6px}.help-grid article p{margin:3px 0}.help-grid article ol,.help-grid article ul{padding-inline-start:20px;margin:8px 0}.help-grid li{margin:5px 0}.help-grid article .actions{margin-top:auto;padding-top:8px}.help-kicker{font-size:11px;letter-spacing:.1em;color:var(--link);font-weight:750}.help-toc{display:flex;flex-wrap:wrap;gap:8px}.help-toc a{border:1px solid var(--line);border-radius:4px;padding:6px 10px;background:var(--subtle);font-size:12px;font-weight:650}.help-intro .stage-list{margin:15px 0}.help-section{scroll-margin-top:85px}.help-section>h2{font-size:21px;margin:4px 0 10px}.help-section>p{color:var(--muted);margin:0 0 13px}.help-grid .badge{align-self:flex-start}.hero .btn:hover{filter:brightness(.95)}.help-grid code{word-break:break-word}
@media(max-width:850px){.topbar{min-height:54px;height:auto;padding-top:8px;padding-bottom:8px}.topbar-actions{gap:6px}.theme-toggle{padding:7px 9px}.help-section{scroll-margin-top:12px}}@media(max-width:480px){.topbar{align-items:flex-start;flex-wrap:wrap}.topbar-actions{justify-content:flex-start}.help-grid{grid-template-columns:minmax(0,1fr)}}
.ops-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);background:var(--paper);border-radius:5px}
.ops-summary>a{padding:14px 16px;border-inline-end:1px solid var(--line);color:var(--ink);min-width:0}.ops-summary>a:last-child{border-inline-end:0}.ops-summary>a:hover{background:var(--hover);text-decoration:none}.ops-summary b{display:block;font-size:26px;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.3;margin:3px 0}.ops-summary span,.ops-summary small{display:block;color:var(--muted)}
.panel-head{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px;margin-bottom:8px}.panel-head h2{margin:0}.panel-head a{font-size:12px;font-weight:650}
.ops-list{display:grid}.ops-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line);color:var(--ink)}.ops-row:last-child{border-bottom:0}.ops-row b{font-weight:620;display:block}.ops-row small{display:block}.ops-row:hover{text-decoration:none;background:var(--hover)}.ops-value{font-variant-numeric:tabular-nums;font-weight:650}.open-link{color:var(--link);font-size:12px;white-space:nowrap}
.num{text-align:right;font-variant-numeric:tabular-nums}.login-shell{max-width:450px;margin:12vh auto 30px;padding:16px}.login-shell article{padding:24px}.login-shell .brand{color:var(--ink)}.login-shell .brand small{color:var(--muted)}.login-shell h1{font-size:23px;margin:0 0 8px}.login-shell button{width:100%}.login-shell .brandmark{background:var(--side);color:#fff}.logout button{margin:0}.catalog-workspace{display:grid;grid-template-columns:minmax(0,1fr)}.catalog-workspace.has-selection{grid-template-columns:minmax(0,1fr) minmax(240px,320px);gap:16px}.catalog-workspace .editor{min-width:0}.catalog-workspace.has-selection .editor{border-inline-start:1px solid var(--line);padding-inline-start:16px}.catalog-workspace.has-selection .editor .fields{grid-template-columns:1fr}.catalog-workspace.has-selection .editor details{border:0;padding:0;margin-top:0}.catalog-workspace .catalog-results{min-width:0}
@media(max-width:850px){.ops-summary{grid-template-columns:repeat(2,minmax(0,1fr))}.ops-summary>a:nth-child(2){border-inline-end:0}.ops-summary>a:nth-child(-n+2){border-bottom:1px solid var(--line)}.catalog-workspace.has-selection{grid-template-columns:minmax(0,1fr)}.catalog-workspace.has-selection .editor{border-inline-start:0;border-top:1px solid var(--line);padding:14px 0 0}}
@media(max-width:420px){.ops-summary>a{padding:10px}.ops-summary b{font-size:23px}.ops-row{gap:6px}}

/* Daily work is visible; specialist operations are progressively disclosed. */
.sidebar nav{display:flex;flex-direction:column;gap:3px}.advanced-nav{margin:10px 0 3px;padding:0;border:0;border-top:1px solid var(--side-border);border-bottom:1px solid var(--side-border);border-radius:0}.advanced-nav summary{color:var(--side-text);padding:10px;font-size:13px;font-weight:600}.advanced-nav[open]>summary{margin-bottom:0}.advanced-nav .nav-link{padding-inline-start:24px;font-size:13px}.advanced-nav .nav-link:last-child{margin-bottom:8px}
#daily-summary{grid-template-columns:repeat(3,minmax(0,1fr))}.daily-main{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:14px;align-items:start}.daily-links{display:grid}.daily-links a{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;padding:12px 0;border-bottom:1px solid var(--line);color:var(--ink)}.daily-links a:last-child{border-bottom:0}.daily-links a:hover{text-decoration:none;background:var(--hover)}.daily-links small{grid-column:1;grid-row:2}.daily-links span{grid-column:2;grid-row:1 / 3;align-self:center;color:var(--link)}.optional-panel{background:var(--paper);padding:14px 16px;margin:0}.optional-panel summary{color:var(--ink);font-size:14px}.advanced-status h2{font-size:15px;margin:14px 0 0}#daily-summary small{font-size:12px}.new-order{max-width:100%;background:var(--subtle)}
@media(max-width:1060px){.daily-main{grid-template-columns:1fr}}
@media(max-width:850px){.sidebar nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));overflow:visible}.sidebar .nav-link{white-space:normal}.advanced-nav{grid-column:1/-1;margin:2px 0}.advanced-nav[open] .nav-link{display:inline-flex;white-space:normal}#daily-summary>a:nth-child(-n+2){border-bottom:0;border-inline-end:1px solid var(--line)}#daily-summary>a:last-child{border-inline-end:0}}
@media(max-width:480px){#daily-summary{grid-template-columns:1fr}#daily-summary>a:nth-child(-n+2){border-inline-end:0;border-bottom:1px solid var(--line)}}

/* Three distinct placements for the same accessible navigation. */
.topbar{height:auto;min-height:56px;padding-top:7px;padding-bottom:7px}
.layout-form{display:flex;align-items:center;margin:0;flex:none}
.layout-switch{display:inline-flex;align-items:center;padding:3px;gap:2px;background:var(--subtle);border:1px solid var(--line);border-radius:10px}
.layout-switch .layout-choice{display:inline-flex;align-items:center;justify-content:center;gap:5px;width:62px;height:32px;min-height:32px;padding:0 5px;margin:0;border:1px solid transparent;border-radius:7px;background:transparent;color:var(--muted);font-size:11px;line-height:1;font-weight:600;white-space:nowrap}
.layout-switch .layout-choice:hover{color:var(--ink);background:var(--hover)}
.layout-switch .layout-choice[aria-pressed="true"]{border-color:var(--input-border);background:var(--paper);color:var(--link);font-weight:750;box-shadow:0 1px 2px var(--shadow)}
.layout-choice svg{width:17px;height:17px;flex:none}
.layout-choice .layout-fill{fill:currentColor;stroke:none;opacity:.74}
.layout-choice[aria-pressed="true"] .layout-fill{opacity:1}
.layout-switch .layout-choice:focus-visible{position:relative;z-index:1;outline-offset:2px}
.theme-toggle{gap:7px;border-radius:8px;background:var(--paper);color:var(--muted);font-weight:600}
.theme-toggle:hover{color:var(--ink)}
.theme-toggle svg{width:17px;height:17px;flex:none}
.topbar-actions{column-gap:9px}
.brand{color:var(--side-text);padding-bottom:19px}
.brandmark{background:transparent;border-radius:8px;object-fit:contain;flex-shrink:0}
.nav-link{border-radius:7px;gap:10px;font-weight:550}
.nav-icon{display:inline-flex;align-items:center;justify-content:center;width:20px;flex:none}
.nav-icon svg{width:17px;height:17px}
.nav-link:hover{color:var(--side-text)}
.nav-link[aria-current=page]{color:var(--side-text);font-weight:650;box-shadow:inset 2px 0 var(--signature)}
[dir="rtl"] .nav-link[aria-current=page]{box-shadow:inset -2px 0 var(--signature)}
:root[data-theme="light"] .nav-link[aria-current=page]{color:#26345B}
:root[data-theme="light"] .nav-link[aria-current=page] .nav-icon{color:var(--link)}
:root[data-theme="dark"] .nav-link[aria-current=page] .nav-icon{color:var(--link)}
.advanced-nav summary{border-radius:7px;color:var(--side-muted)}
.advanced-nav summary:hover{background:var(--side-hover);color:var(--side-text)}
.sidebar{border-inline-end:1px solid var(--side-border)}
body[data-menu="top"] .sidebar,body[data-menu="center"] .sidebar{border-inline-end:0;border-bottom:1px solid var(--side-border)}

body[data-menu="top"] .layout,body[data-menu="center"] .layout{grid-template-columns:minmax(0,1fr)}
body[data-menu="top"] .sidebar,body[data-menu="center"] .sidebar{position:relative;height:auto;overflow:visible;padding:14px 24px}
body[data-menu="top"] .sidebar nav{display:flex;flex-direction:row;flex-wrap:wrap;align-items:flex-start}
body[data-menu="top"] .advanced-nav{margin:0;border:0}body[data-menu="top"] .advanced-nav .nav-link{padding-left:10px;display:inline-flex}
body[data-menu="top"] .side-bottom,body[data-menu="center"] .side-bottom{display:none}
body[data-menu="center"] .sidebar .brand{align-self:center}
body[data-menu="center"] .sidebar nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));width:min(100%,760px);margin:0 auto;gap:8px}
body[data-menu="center"] .sidebar .nav-link{border:1px solid var(--side-border);justify-content:center;padding:11px 8px;white-space:normal}
body[data-menu="center"] .advanced-nav{grid-column:1/-1;margin:0;border:1px solid var(--side-border);border-radius:5px}
body[data-menu="center"] .advanced-nav summary{text-align:center}
body[data-menu="center"] .advanced-nav[open] .nav-link{display:inline-flex;margin:4px 4px 8px}
body[data-menu="center"] main{max-width:1180px;width:100%}
.studio-tabs{display:flex;gap:6px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:12px}.studio-picker{display:flex;align-items:flex-end;gap:10px;margin-bottom:12px;flex-wrap:wrap}.studio-picker form{display:flex;gap:8px;align-items:flex-end;flex:1;min-width:220px;margin:0}.studio-picker label{flex:1}.studio-picker button{margin:0}.studio-photos{display:grid;gap:16px}.photo-pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;border-bottom:1px solid var(--line);padding-bottom:12px}.photo-pair img{width:100%;height:220px;object-fit:contain;background:var(--subtle);border:1px solid var(--line);border-radius:5px;display:block}.photo-pair small{display:block;padding:5px 0}.photo-empty{display:grid;place-items:center;background:var(--subtle);color:var(--muted);min-height:160px}.studio-header{padding:12px}.studio-tabs a{font-weight:600}
@media(max-width:600px){body[data-menu="center"] .sidebar nav{grid-template-columns:repeat(2,minmax(0,1fr))}.layout-switch .layout-choice{width:56px;height:44px;min-height:44px}.theme-toggle{min-height:44px}.studio-picker form{min-width:0;width:100%}.photo-pair img{height:140px}}


/* Workbench: small, predictable controls; no decorative remote assets. */
[hidden]:not(.view){display:none!important}
.sr-only{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.command-trigger{display:inline-flex;align-items:center;gap:7px;color:var(--muted);border:1px solid var(--line);padding:7px 10px;border-radius:8px;font-size:12px;min-height:36px;white-space:nowrap;background:var(--paper)}.command-trigger:hover{text-decoration:none;background:var(--hover);color:var(--ink)}.command-trigger svg{width:16px;height:16px}
kbd{font:inherit;font-size:11px;border:1px solid var(--line);background:var(--subtle);color:var(--muted);border-radius:4px;padding:1px 4px}
/* One continuous, right-aligned appearance control: layout | density | theme. */
.appearance-toolbar{display:inline-flex;align-items:center;justify-content:center;gap:4px;flex:none;background:var(--subtle);border:1px solid var(--line);border-radius:10px;padding:3px}
.appearance-toolbar form{display:flex;align-items:center;margin:0;flex:none}
.appearance-toolbar form+form:before{content:"";width:1px;height:22px;background:var(--line);margin:0 4px 0 0;flex:none}
.appearance-toolbar .layout-switch{background:transparent;border:0;padding:0;border-radius:0;gap:2px}
.appearance-toolbar .layout-choice{width:auto;min-width:34px;height:34px;min-height:34px;gap:5px;padding:0 7px;color:var(--muted)}
.appearance-toolbar .layout-choice[aria-pressed=true]{background:var(--paper);color:var(--link);border-color:var(--input-border)}
.appearance-toolbar .layout-choice svg{width:17px;height:17px}
.appearance-toolbar .layout-choice-label{font-size:11px;white-space:nowrap}
@media(max-width:1400px){.appearance-toolbar .layout-choice{width:34px;padding:0}.appearance-toolbar .layout-choice-label{position:absolute;width:1px;height:1px;margin:-1px;clip:rect(0,0,0,0);overflow:hidden}}
@media(max-width:600px){.topbar{flex-wrap:wrap}.appearance-toolbar .layout-choice{width:35px;height:44px;min-height:44px}.appearance-toolbar{gap:2px}.appearance-toolbar form+form:before{margin-inline-end:2px}.topbar-actions{width:100%;justify-content:flex-start}.appearance-toolbar{margin-inline-start:auto}}

body[data-density=compact] th,body[data-density=compact] td{padding:5px 8px;font-size:12px}body[data-density=compact] td .btn.small{min-height:26px;padding:4px 7px}body[data-density=compact] td .badge{padding:3px 7px}
.workspace-dialog{color:var(--ink);background:var(--paper);border:1px solid var(--input-border);border-radius:14px;padding:20px;width:min(650px,calc(100vw - 30px));max-height:85vh;overflow:auto;box-shadow:0 18px 70px #0003}.workspace-dialog::backdrop{background:#10162a99}.workspace-dialog form{margin:0}.dialog-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 12px}.dialog-head h2{font-size:18px;margin:0}.dialog-head button{margin:0}.command-input{width:100%;min-height:44px;font-size:15px}.command-results{display:grid;margin:12px 0;gap:4px}.command-result{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px;border-radius:7px;color:var(--ink)}.command-result:hover,.command-result:focus-visible{background:var(--subtle);text-decoration:none}.command-result span:last-child{color:var(--muted);font-size:11px}.command-empty{color:var(--muted);padding:10px 0}.command-footer{border-top:1px solid var(--line);padding-top:12px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.catalog-toolbar{display:grid;gap:7px}.catalog-toolbar .searchbar{margin:4px 0}.catalog-toolbar .searchbar label:nth-of-type(2){flex:0 1 174px}.catalog-meta,.pagination{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:8px 0}.catalog-meta button{margin:0}.pagination{justify-content:flex-end}.catalog-selection,.grid-edit-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--line);padding:9px 12px;background:var(--subtle);border-radius:8px;margin:7px 0}.catalog-selection strong,.grid-edit-bar>span{margin-inline-end:auto}.grid-edit-bar button,.catalog-selection button{margin:0}.catalog-table{margin-top:4px;border-radius:8px}.catalog-table th{font-size:11px}.catalog-table td[data-select-col],.catalog-table th[data-select-col]{width:38px;padding:8px}.catalog-table input[type=checkbox]{width:16px;height:16px;min-height:16px;accent-color:var(--link);margin:0}.catalog-table tr[data-selected=true]{background:var(--subtle)}.catalog-table tr[data-changed=true]{box-shadow:inset 3px 0 var(--signature)}[dir="rtl"] .catalog-table tr[data-changed=true]{box-shadow:inset -3px 0 var(--signature)}.catalog-table .sku-cell{font-family:ui-monospace,monospace;font-size:12px;color:var(--muted)}.catalog-table .product-name a{color:var(--ink);font-weight:650}.cell-edit{display:flex;align-items:center;gap:5px;justify-content:flex-end}.cell-edit input{width:106px;text-align:right;min-height:32px}.cell-edit input[data-stock]{width:78px}.cell-edit input[aria-invalid=true]{border-color:var(--error-text);outline:1px solid var(--error-text)}.context-help{background:var(--paper);border-color:var(--line);font-size:13px}.context-help summary{color:var(--muted);font-weight:600}.context-help p{margin-bottom:0}
.catalog-workspace.has-selection{grid-template-columns:minmax(0,1fr) minmax(260px,330px);align-items:start}.catalog-workspace.has-selection .editor{position:sticky;top:75px;background:var(--subtle);border:1px solid var(--line);border-radius:10px;padding:14px;max-height:calc(100vh - 100px);overflow:auto}.drawer-close{float:inline-end;color:var(--muted);font-size:12px;padding:0 0 7px 10px}.catalog-workspace.has-selection .editor summary{color:var(--ink);margin-bottom:12px}
.studio-tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px;border-top:0;padding-top:6px}.studio-tabs .step-link{display:flex;align-items:center;gap:8px;text-decoration:none;border:1px solid var(--line);border-radius:8px;color:var(--muted);padding:10px;min-height:52px}.step-link:hover{background:var(--subtle);color:var(--ink)}.step-link[aria-current=step]{border-color:var(--link);background:var(--subtle);color:var(--ink)}.step-number{display:inline-grid;place-items:center;flex:none;width:25px;height:25px;border-radius:50%;background:var(--subtle);border:1px solid var(--input-border);font-size:12px;font-weight:650}.step-link[aria-current=step] .step-number{background:var(--brand);color:var(--button-text);border-color:var(--brand)}.step-link b{display:block;font-size:13px}.step-link small{display:block;font-size:11px}
.drop-zone{display:grid;gap:10px;border:1px dashed var(--input-border);border-radius:10px;background:var(--subtle);padding:24px;text-align:center;justify-items:center}.drop-zone input{max-width:500px}.drop-zone[data-dragging=true]{border-color:var(--link);outline:2px solid var(--focus);background:var(--hover)}.drop-zone svg{width:28px;height:28px;color:var(--link)}.drop-zone p{margin:0}.file-list{font-size:12px;color:var(--muted);overflow-wrap:anywhere;max-width:100%}
.image-workbench{display:grid;grid-template-columns:minmax(0,1fr) minmax(250px,.85fr);gap:18px;align-items:start}.image-preview{background:var(--subtle);border:1px solid var(--line);border-radius:10px;padding:13px;display:grid;gap:8px;position:sticky;top:75px}.image-preview h3{margin:0;font-size:14px}.canvas-stage{display:grid;min-height:160px;place-items:center;background:var(--paper);border:1px solid var(--line);border-radius:6px;padding:8px;overflow:hidden}.canvas-stage canvas{display:block;max-width:100%;max-height:360px;width:auto;height:auto}.image-preview p{margin:0;font-size:12px;color:var(--muted)}.image-preview select{min-height:32px}.photo-pair img{border-radius:8px}
@media(max-width:1080px){.image-workbench{grid-template-columns:1fr}.image-preview{position:static}.catalog-workspace.has-selection{grid-template-columns:minmax(0,1fr) minmax(248px,300px)}.command-trigger kbd{display:none}}
@media(max-width:850px){.catalog-workspace.has-selection{grid-template-columns:minmax(0,1fr)}.catalog-workspace.has-selection .editor{position:static;max-height:none;overflow:visible;grid-row:1}.studio-tabs{grid-template-columns:repeat(2,minmax(0,1fr))}.image-preview{position:static}}
@media(max-width:480px){.command-trigger{min-height:44px}.catalog-toolbar .searchbar label:nth-of-type(2){flex:1 1 100%}.workspace-dialog{padding:14px}.drop-zone{padding:14px}}
.ltr-val,.sku-cell,code,input[type="url"]{direction:ltr;unicode-bidi:isolate}

"""

def esc(s):
    return escape(str(s), quote=True)

# Inline, original SVG geometry: no font glyph dependence and no remote icon assets.
def line_icon(paths):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>'

NAV_ICONS={
    "overview": '<rect x="3" y="3" width="8" height="8" rx="1.4"/><rect x="13" y="3" width="8" height="8" rx="1.4"/><rect x="3" y="13" width="8" height="8" rx="1.4"/><rect x="13" y="13" width="8" height="8" rx="1.4"/>',
    "catalog": '<path d="M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10M7.5 5l9 4"/>',
    "channels": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 9v12"/>',
    "simulation": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2h6v2M9 10h6M9 14h6M9 18h3"/>',
    "finance": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 15l4-4 3 3 3-5M15 9h2v2"/>',
    "automation": '<path d="M19.5 8a8 8 0 0 0-13-3L4 8M4 3v5h5M4.5 16a8 8 0 0 0 13 3l2.5-3M20 21v-5h-5"/>',
    "publishing": '<rect x="3" y="11" width="18" height="10" rx="2"/><path d="M12 16V3M7 8l5-5 5 5"/>',
    "reads": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11M15 9v11M3 14h18"/>',
    "adapters": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><path d="M10 6.5h5a3 3 0 0 1 3 3V14M14 17.5H9a3 3 0 0 1-3-3V10"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4 2l-1.5 1.5V14M12 17h.01"/>',
}
LAYOUT_ICONS={
    "side": '<rect class="layout-fill" x="4.7" y="5" width="4.9" height="14" rx=".6"/><path d="M11.5 8h6M11.5 11h4M11.5 14h5"/>',
    "center": '<rect class="layout-fill" x="7.5" y="6" width="4" height="3" rx=".6"/><rect class="layout-fill" x="12.5" y="6" width="4" height="3" rx=".6"/><rect class="layout-fill" x="7.5" y="10" width="4" height="3" rx=".6"/><rect class="layout-fill" x="12.5" y="10" width="4" height="3" rx=".6"/><path d="M8 16h8M9.5 18h5"/>',
    "top": '<rect class="layout-fill" x="5" y="5.4" width="14" height="4" rx=".6"/><path d="M7 12.5h10M7 15.5h7"/>',
}

def layout_picker(token,return_to,menu_layout):
    if not token:
        return ""
    choices=[]
    for mode,label,short in (("side","Sol menü","Sol"),("center","Orta menü","Orta"),("top","Üst menü","Üst")):
        icon=line_icon('<rect x="2.5" y="3" width="19" height="18" rx="2.2"/>'+LAYOUT_ICONS[mode])
        if i18n.current()!="tr":label=short=i18n.t(mode)
        pressed="true" if mode==menu_layout else "false"
        choices.append(f'<button class="layout-choice" type="submit" name="mode" value="{mode}" aria-label="{esc(label)}" title="{esc(label)}" aria-pressed="{pressed}">{icon}<span class="layout-choice-label">{esc(short)}</span></button>')
    return f'<form class="layout-form" method="post" action="/layout"><input type="hidden" name="csrf" value="{esc(token)}"><input type="hidden" name="return_to" value="{esc(return_to)}"><div class="layout-switch" role="group" aria-label="{esc(i18n.detail("Menü yerleşimi"))}">{"".join(choices)}</div></form>'


def preference_picker(token,return_to,density):
    if not token:return ""
    choices=[]
    for mode,label,short,shape in (
        ("comfortable","Normal tablo yoğunluğu","Normal",'<path d="M4 5h16M4 12h16M4 19h16"/>'),
        ("compact","Kompakt tablo yoğunluğu","Kompakt",'<path d="M4 4h16M4 9h16M4 14h16M4 19h16"/>'),
    ):
        if i18n.current()!="tr":label=short=i18n.t("normal" if mode=="comfortable" else "compact")
        pressed="true" if mode==density else "false"
        choices.append(f'<button class="layout-choice" type="submit" name="mode" value="{mode}" aria-label="{esc(label)}" title="{esc(label)}" aria-pressed="{pressed}">{line_icon(shape)}<span class="layout-choice-label">{esc(short)}</span></button>')
    return f'<form class="density-form" method="post" action="/density"><input type="hidden" name="csrf" value="{esc(token)}"><input type="hidden" name="return_to" value="{esc(return_to)}"><div class="layout-switch" role="group" aria-label="{esc(i18n.detail("Tablo yoğunluğu"))}">{"".join(choices)}</div></form>'

def theme_picker(token,return_to,theme):
    if not token:return ""
    choices=[]
    for mode,label,short,shape in (
        ("light","Açık moda geç","Açık",'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
        ("dark","Koyu moda geç","Koyu",'<path d="M20.5 15.5A8.7 8.7 0 0 1 8.5 3.5 9 9 0 1 0 20.5 15.5z"/>'),
    ):
        if i18n.current()!="tr":label=short=i18n.t(mode)
        pressed="true" if mode==theme else "false"
        choices.append(f'<button class="layout-choice" type="submit" name="mode" value="{mode}" aria-label="{esc(label)}" title="{esc(label)}" aria-pressed="{pressed}">{line_icon(shape)}<span class="layout-choice-label">{esc(short)}</span></button>')
    return f'<form class="theme-form" method="post" action="/theme"><input type="hidden" name="csrf" value="{esc(token)}"><input type="hidden" name="return_to" value="{esc(return_to)}"><div class="layout-switch" role="group" aria-label="{esc(i18n.detail("Renk teması"))}">{"".join(choices)}</div></form>'

def appearance_toolbar(token,return_to,menu_layout,density,theme):
    if not token:return ""
    return f'<div class="appearance-toolbar" role="group" aria-label="{esc(i18n.detail("Görünüm kontrolleri"))}">{layout_picker(token,return_to,menu_layout)}{preference_picker(token,return_to,density)}{theme_picker(token,return_to,theme)}</div>'

def command_center():
    icon=line_icon('<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>')
    trigger=f"""{i18n.detail('<a class="command-trigger" href="/?view=catalog" data-command-open aria-label="Hızlı arama, Ctrl+K">')}{icon} {label('search', i18n.detail('Ara'))} <kbd>Ctrl K</kbd></a>"""
    commands=[(name if i18n.current()=="tr" else i18n.t(NAV_LANGUAGE[key]),url,i18n.detail('Sayfa')) for key,name,url,_,_ in NAV]+[(i18n.detail('Yeni ürün ekle'),"/studio",i18n.detail('İşlem')),(i18n.detail('Dosya eşleştirme sihirbazı'),"/wizard",i18n.detail('İşlem')),(i18n.detail('Yükleme şablonu dışa aktarımı'),"/export",i18n.detail('İşlem')),(i18n.detail('Ürün görsellerini hazırla'),"/studio?tab=images",i18n.detail('İşlem')),(i18n.detail('Fiyat, iskonto ve komisyon'),"/studio?tab=prices",i18n.detail('İşlem')),(i18n.detail('Toplu ürün ekle'),"/studio?tab=bulk",i18n.detail('İşlem'))]
    links="".join(f'<a class="command-result" href="{esc(url)}"><span>{esc(name)}</span><span>{label}</span></a>' for name,url,label in commands)
    dialog=f"""{i18n.detail('<dialog class="workspace-dialog" data-command-dialog aria-labelledby="command-title"><div class="dialog-head"><h2 id="command-title">Hızlı erişim</h2><button type="button" class="btn secondary small" data-command-close>')}{label('close', i18n.detail('Kapat'))}{i18n.detail(' · Esc</button></div>\n      <form method="get" action="/"><input type="hidden" name="view" value="catalog"><label class="sr-only" for="command-query">Sayfa, işlem veya ürün ara</label><input id="command-query" class="command-input" name="q" maxlength="200" placeholder="Sayfa, işlem veya ürün adı / SKU" autocomplete="off" data-command-query>\n      <div class="command-results" data-command-results>')}{links}{i18n.detail('</div><div class="command-empty" data-command-empty hidden>Bu ada uyan işlem bulunmadı; ürün kataloğunda arayabilirsin.</div>\n      <div class="command-footer"><small>↑ ↓ seç · Enter aç · Esc kapat</small><button type="submit">Ürün kataloğunda ara</button></div></form></dialog>')}"""
    return trigger,dialog

def shell(title,active,body,demo=False,extra_css="",theme="light",token="",return_to="/",protected=False,menu_layout="side",density="comfortable"):
    theme=theme if theme in ("light","dark") else "light"
    menu_layout=menu_layout if menu_layout in ("side","center","top") else "side"
    density=density if density in ("comfortable","compact") else "comfortable"
    logout=f'<form class="theme-form logout" method="post" action="/logout"><input type="hidden" name="csrf" value="{esc(token)}"><button class="theme-toggle">{label("lock","Kilitle")}</button></form>' if protected else ""
    quit_form=f'<form class="theme-form" method="post" action="/shutdown"><input type="hidden" name="csrf" value="{esc(token)}"><button class="theme-toggle">{esc(i18n.t("quitEsnafci"))}</button></form>' if token else ""
    appearance=appearance_toolbar(token,return_to,menu_layout,density,theme)
    command,command_dialog=command_center() if token else ("","")
    links=[]
    advanced=[]
    for key,name,url,icon,group in NAV:
        current=' aria-current="page"' if key==active else ""
        link=f'<a class="nav-link" href="{url}"{current}><span class="nav-icon" aria-hidden="true">{line_icon(NAV_ICONS[key])}</span>{nav_label(key,name)}</a>'
        if key in ADVANCED:
            advanced.append(link)
        else:
            links.append(link)
    tools=f'<details class="advanced-nav"{" open" if active in ADVANCED else ""}><summary>{label("demoLab","Deneme Laboratuvarı")}</summary>{"".join(advanced)}</details>'
    links.insert(-1,tools)
    mode_label="DEMO • Geçici veriler" if demo else "ÇEVRİMDIŞI • Yerel"
    if i18n.current()!="tr":mode_label="DEMO" if demo else i18n.t("local")
    warning=('<div class="notice"><b>Demo ortamı:</b> Örnek kayıtlar kullanılıyor. Çıkışta silinir; gerçek veri girmeyin.</div>' if demo else
             '<div class="notice"><b>Yerel çalışma:</b> Yerel kayıtlar. Canlı mağazaya gönderim kapalı.</div>')
    if i18n.current()!="tr":
        warning=f'<div class="notice">{esc(i18n.t("demoNotice" if demo else "localNotice"))}</div><div class="language-notice">{esc(i18n.t("partial"))}</div>'
        body=f'<div lang="{i18n.detail_language()}" dir="{i18n.detail_direction()}">{body}</div>'
    js_i18n=f'<div id="workspace-i18n" hidden data-strings="{esc(json.dumps(i18n.js_messages(), ensure_ascii=False))}"></div>'
    return f'''<!doctype html><html {html_language()} data-theme="{theme}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" type="image/svg+xml" href="/assets/esnafci.svg"><title>{display_title(title)} · Esnafci</title><style>{CSS}{extra_css}</style><script src="/assets/workspace.js" defer></script></head>
<body data-menu="{menu_layout}" data-density="{density}"><div class="layout"><aside class="sidebar"><a class="brand" href="/"><img class="brandmark" src="/assets/esnafci.svg" alt="" aria-hidden="true"><span><b>Esnafci</b><small>{label("desktop","E-TİCARET MERKEZİ")}</small></span></a><nav aria-label="{esc(i18n.t('tools'))}">{"".join(links)}</nav><div class="side-bottom">● &nbsp; {label("workspace","Yerel çalışma alanı")}<br><small>v0.22.1-rc3 · Open source · v0.9 core<br>{label("liveUnverified","Canlı API doğrulanmadı")}</small></div></aside>
<div class="workspace"><div class="topbar"><div class="crumb">{label("workspace","Çalışma alanı")} &nbsp;/&nbsp; <b>{display_title(title)}</b></div><div class="topbar-actions">{command}<span class="mode-chip">{esc(mode_label)}</span>{logout}{quit_form}{language_picker(token,return_to)}{appearance}</div></div>
<main>{warning}{body}<footer>Esnafci v0.22.1-rc3 · {label("free","Ücretsiz ve açık kaynak")} · {label("liveWriteOff","Canlı yazma kapalı")} · <a href="https://ai-mam-core.pages.dev" target="_blank" rel="noopener noreferrer">{label("discover","Geliştiricinin diğer projesi: AI-MAM Core ↗")}</a></footer></main></div></div>{command_dialog}{js_i18n}</body></html>'''

def heading(title,subtitle,action=""):
    return f'<div class="heading"><div><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>{action}</div>'

def quick(title,desc,href):
    return f'<a class="quick" href="{href}"><span><b>{esc(title)}</b><small>{esc(desc)}</small></span><span class="quick-arrow" aria-hidden="true">→</span></a>'

def overview(products,channels,offers,sim_count,finance_count,pub_count,demo=False,pending=0,blocked=0):
    low=sorted((p for p in products if p["stock"]<=2),key=lambda p:(p["stock"],p["sku"]))
    stats=[(i18n.detail('Ürün çeşidi'),len(products),i18n.detail('Ürünleri yönet'),"/?view=catalog"),(i18n.detail('Test siparişi'),sim_count,i18n.detail('Siparişlere git'),"/?view=simulation"),(i18n.detail('Düşük stok'),len(low),i18n.detail('Stokları kontrol et'),"/?view=catalog")]
    cards=''.join(f'<a href="{href}"><span>{name}</span><b>{n}</b><small>{desc} →</small></a>' for name,n,desc,href in stats)
    def row(title,desc,value,href,warning=False):
        value=f'<span class="badge {"warn" if warning else "neutral"}">{esc(value)}</span>'
        return f'''<a class="ops-row" href="{esc(href)}"><span><b>{esc(title)}</b><small>{esc(desc)}</small></span>{value}{i18n.detail('<span class="open-link">Aç →</span></a>')}'''
    alerts=''.join(row(p["name"],p["sku"],f"{p['stock']}{i18n.detail(' adet')}","/?"+urlencode({"view":"catalog","edit":p["sku"]}),True) for p in low[:5])
    if not alerts:
        alerts=i18n.detail('<p class="empty">Düşük stoklu ürün yok.</p>') if products else i18n.detail('<p class="empty">Henüz ürün yok. <a href="/?view=catalog">İlk ürününü ekle.</a></p>')
    reads={"Trendyol","Hepsiburada","Amazon","Çiçeksepeti"}
    bridges={"Pazarama","GetirÇarşı"}
    channel_rows=''.join(row(c["name"],i18n.detail('Okuma adaptörü') if c["name"] in reads else i18n.detail('Dosya köprüsü') if c["name"] in bridges else i18n.detail('Manuel kayıt'),i18n.detail('Doğrulanmadı') if c["name"] in reads else i18n.detail('API yok'),f'/reads?dataset=demo&channel={c["id"]}') for c in channels)
    action=i18n.detail('<a class="btn secondary" href="/help">Nasıl kullanılır?</a>')
    tasks=row(i18n.detail('Toplu listeleme ve kuyruk'),i18n.detail('Son test oturumu · hazır veya kuyrukta'),f"{pending} plan","/publishing")+row(i18n.detail('Engelli / başarısız planlar'),i18n.detail('Son listeleme test oturumu'),f"{blocked} plan","/publishing",blocked>0)+row(i18n.detail('Stok ve fiyat önizlemesi'),i18n.detail('Yerel kanal fiyat kayıtları'),f"{len(offers)}{i18n.detail(' kayıt')}","/?view=automation")+row(i18n.detail('Sahte ilanlar'),i18n.detail('Son listeleme test oturumu'),pub_count,"/publishing")
    more=f"""{i18n.detail('<p><a href="/?view=catalog">Tüm ürünleri gör</a></p>')}""" if len(low)>5 else ""
    finance_label=f"{finance_count}{i18n.detail(' örnek sipariş')}" if demo else i18n.detail('Kayıtlarını incele')
    finance_url="/?view=finance" if demo else "/?view=finance&finance=local"
    return heading(i18n.detail('Genel bakış'),i18n.detail('Ürünlerini, siparişlerini ve finansını tek yerden yönet.'),action)+f"""\n<div class="ops-summary" id="daily-summary">{cards}{i18n.detail('</div>\n<div class="daily-main"><article><div class="panel-head"><h2>Düşük stok</h2><a href="/?view=catalog">Ürünlere git</a></div><small>2 adet ve altında kalan ürünler</small><div class="ops-list">')}{alerts}</div>{more}{i18n.detail('</article>\n<article><h2>İşlem merkezi</h2><div class="daily-links"><a href="/?view=catalog"><b>1. Katalog ve görseller</b><small>Ürünler, stok, maliyet ve görsel hazırlama</small><span aria-hidden="true">→</span></a><a href="/channels"><b>2. Kanallar ve dosya şablonları</b><small>Evrensel profil, dosya sihirbazı ve şablon dışa aktarımı</small><span aria-hidden="true">→</span></a><a href="/studio?tab=prices"><b>3. Fiyat ve kârlılık</b><small>Kanal fiyatları, indirim, komisyon ve katkı</small><span aria-hidden="true">→</span></a><a href="')}{finance_url}{i18n.detail('"><b>4. Sipariş ve hakediş</b><small>')}{finance_label}{i18n.detail('</small><span aria-hidden="true">→</span></a></div></article></div>\n<details class="optional-panel advanced-status"><summary>Deneme Laboratuvarı ve gelişmiş durum</summary><div class="dashboard-grid"><div><h2>Test işlemleri</h2><div class="ops-list">')}{tasks}{i18n.detail('</div></div><div><h2>Satış kanalları (')}{len(channels)})</h2><div class="ops-list">{channel_rows}{i18n.detail('</div></div></div><p><small>Canlı mağaza bağlantısı doğrulanmadı. Buradaki değerler yerel ve test kayıtlarıdır.</small> · <a href="/?view=adapters">Kanal yönetimi</a></p></details>')}"""

def login_page(token,theme="light",error=""):
    theme=theme if theme in ("light","dark") else "light"
    alert=f'<p class="notice" role="alert">{esc(error)}</p>' if error else ""
    return f'''<!doctype html><html {html_language()} data-theme="{theme}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" type="image/svg+xml" href="/assets/esnafci.svg"><title>{label("loginTitle","Yerel giriş")} · Esnafci</title><style>{CSS}</style></head><body><div class="login-shell"><article><div class="brand"><img class="brandmark" src="/assets/esnafci.svg" alt="" aria-hidden="true"><span><b>Esnafci</b><small>{label("local","YEREL ÇALIŞMA")}</small></span></div><h1>{label("loginTitle","Çalışma alanı kilitli")}</h1><p>{esc(i18n.t("loginHelp"))}</p>{alert}<form method="post" action="/login"><input type="hidden" name="csrf" value="{esc(token)}"><label>{label("loginCode","Yerel giriş kodu")}<input name="code" type="password" autocomplete="one-time-code" spellcheck="false" autocapitalize="off" maxlength="128" required autofocus></label><button>{label("loginOpen","Çalışma alanını aç")}</button></form><small>{label("loginExpiry","30 dakika kullanılmazsa oturum sona erer. Uygulama yeniden başlatıldığında yeni kod üretilir.")}</small>{language_picker(token,"/")}</article></div></body></html>'''
