"use strict";
const $=id=>document.getElementById(id), M=globalThis.CommerceMath;
const locales=globalThis.CommerceLocales;
function resolveLocale(value){
  if(typeof value!=="string")return "en";
  const code=value.toLowerCase().replaceAll("_","-");
  if(code==="zh"||code.startsWith("zh-"))return /(?:^|-)(?:tw|hk|mo|hant)(?:-|$)/.test(code)?"zh-Hant":"zh-Hans";
  const base=code.split("-")[0]==="fil"?"tl":code.split("-")[0];
  return Object.hasOwn(locales,base)?base:"en";
}
let lang=resolveLocale(navigator.language),theme=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
try{const old=localStorage.getItem("language");if(Object.hasOwn(locales,old))lang=old;
  const chosen=localStorage.getItem("theme");if(chosen==="dark"||chosen==="light")theme=chosen;
}catch{}
function preferences(){try{localStorage.setItem("language",lang);localStorage.setItem("theme",theme);}catch{}}
function msg(key){return locales[lang].messages[key];}
for(const [code,locale] of Object.entries(locales)){
  const option=document.createElement("option");option.value=code;option.textContent=locale.name;
  option.lang=code;option.dir=locale.dir;$("language").append(option);
}
function renderPrefs(){
  document.documentElement.lang=lang;document.documentElement.dir=locales[lang].dir;document.documentElement.dataset.theme=theme;
  document.querySelectorAll("[data-i]").forEach(el=>{el.textContent=msg(el.dataset.i);});
  $("language").value=lang;
  $("language").setAttribute("aria-label",msg("language"));$("language").title=msg("language");
  $("theme").setAttribute("aria-label",msg("theme"));$("theme").title=msg("theme");
  document.querySelector("nav").setAttribute("aria-label",msg("tools"));
  $("theme").setAttribute("aria-pressed",String(theme==="dark"));
}
$("language").addEventListener("change",()=>{const selected=$("language").value;if(!Object.hasOwn(locales,selected))return;lang=selected;renderPrefs();preferences();runCalc();$("bulkError").textContent="";});
$("theme").addEventListener("click",()=>{theme=theme==="dark"?"light":"dark";renderPrefs();preferences();});
document.querySelectorAll("[data-view]").forEach(btn=>btn.addEventListener("click",()=>{
  for(const b of document.querySelectorAll("[data-view]")){b.setAttribute("aria-pressed",String(b===btn));$(b.dataset.view).hidden=b!==btn;}
}));
const values=()=>Object.fromEntries(new FormData($("calc")));
const number=n=>new Intl.NumberFormat(lang,{minimumFractionDigits:2,maximumFractionDigits:2}).format(n/100);
function errorMessage(){return msg("invalid");}
function runCalc(){
  $("targetResult").textContent="—";
  try{const r=M.calculate(values());$("contribution").textContent=number(r.contribution);$("contribution").classList.toggle("negative",r.contribution<0);$("saleResult").textContent=number(r.sale);$("commResult").textContent=number(r.commission);$("calcError").textContent="";}
  catch(e){for(const id of ["contribution","saleResult","commResult"])$(id).textContent="—";$("calcError").textContent=errorMessage(e);}
}
$("calc").addEventListener("submit",e=>{e.preventDefault();runCalc();});
$("calc").addEventListener("input",runCalc);
$("target").addEventListener("input",()=>{$("targetResult").textContent="—";});
$("find").addEventListener("click",()=>{
  try{const r=M.targetPrice(values(),$("target").value);$("targetResult").textContent=r?number(r.price):msg("unreachable");$("calcError").textContent="";}
  catch(e){$("targetResult").textContent="—";$("calcError").textContent=errorMessage(e);}
});
const header="SKU\tPRICE\tCOST\tDISCOUNT_PCT\tCOMMISSION_PCT\tSHIPPING\tOTHER";
function clearBatch(){$("bulkOutput").value="";$("download").disabled=true;$("bulkError").textContent="";}
$("bulkInput").addEventListener("input",clearBatch);
$("example").addEventListener("click",()=>{$("bulkInput").value=header+"\nDEMO-1\t150\t65\t0\t10\t15\t5\nDEMO-2\t100\t80\t5\t15\t20\t0";clearBatch();});
$("bulkCalc").addEventListener("click",()=>{
  clearBatch();
  try{const rows=M.batch($("bulkInput").value);$("bulkOutput").value="SKU\tPRICE\tDISCOUNT\tCOMMISSION\tCONTRIBUTION\n"+rows.map(r=>[r.sku,M.fixed(r.price),M.fixed(r.discount),M.fixed(r.commission),M.fixed(r.contribution)].join("\t")).join("\n");$("download").disabled=false;}
  catch(e){$("bulkError").textContent=msg("bulkError")+" "+(/^ROW [0-9]+$/.test(e.message)?e.message.slice(4):"—");}
});
$("download").addEventListener("click",()=>{
  if(!$("bulkOutput").value)return;
  const url=URL.createObjectURL(new Blob([$("bulkOutput").value],{type:"text/tab-separated-values;charset=utf-8"}));
  const a=document.createElement("a");a.href=url;a.download="esnafci-pricing.tsv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
renderPrefs();runCalc();
