const test=require("node:test"),a=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const M=require("../extension/math.js"), locales=require("../extension/locales.js");
const html=fs.readFileSync(path.join(__dirname,"../extension/panel.html"),"utf8");
const code=fs.readFileSync(path.join(__dirname,"../extension/panel.js"),"utf8");
const keys=[...html.matchAll(/data-i="([^"]+)"/g)].map(x=>x[1]);
test("all 30 catalogs cover all static UI and runtime messages",()=>{
 a.equal(Object.keys(locales).length,30);
 for(const [locale,d] of Object.entries(locales)){
  for(const key of [...keys,"invalid","unreachable","bulkError","theme","language","tools"])a.ok(d.messages[key],locale+" "+key);
  a.doesNotThrow(()=>new Intl.NumberFormat(locale).format(1.23));
 }
});
test("localized decimal digits are exact; grouping is not silently accepted",()=>{
 for(const x of ["١٢٫٣٤","۱۲٫۳۴","१२.३४","১২,৩৪","੧੨.੩੪","௧௨.௩௪","౧౨.౩౪","๑๒.๓๔","１２．３４"])a.equal(M.decimal(x),1234);
 for(const x of ["1,234.56","١٬٢٣٤٫٥٦","1 234","1.234,56","1.234"])a.throws(()=>M.decimal(x));
});
function fake(locale,stored={}){
 const elems={};
 function el(id){return elems[id]??=( {dataset:{},value:"",textContent:"",options:[],events:{},attributes:{},classList:{toggle(){}},setAttribute(k,v){this.attributes[k]=v;},append(c){this.options.push(c)},addEventListener(k,f){this.events[k]=f;},click(){}} );}
 const labels=keys.map(k=>({dataset:{i:k},textContent:""}));
 const views=["pricing","batch","help"].map(k=>Object.assign(el("tab-"+k),{dataset:{view:k}}));
 const doc={documentElement:{dataset:{}},getElementById:el,createElement:()=>({}),querySelectorAll:s=>s==="[data-i]"?labels:views,querySelector:()=>el("nav")};
 const sample={price:"150",cost:"65",discount:"0",commission:"10",shipping:"15",other:"5"};
 class FD {constructor(){return Object.entries(sample);}}
 const context={document:doc,navigator:{language:locale},localStorage:{getItem:k=>stored[k],setItem:(k,v)=>stored[k]=v},matchMedia:()=>({matches:false}),CommerceMath:M,CommerceLocales:locales,FormData:FD,Intl,URL,Blob,setTimeout};
 vm.runInNewContext(code,context);
 return {doc,el,labels,stored,sample};
}
test("actual panel script sets every language, RTL, preserves selection and updates calculation",()=>{
 const x=fake("tr-TR");a.equal(x.el("language").options.length,30);
 for(const [locale,d] of Object.entries(locales)){
  x.el("language").value=locale;x.el("language").events.change();
  a.equal(x.doc.documentElement.lang,locale);a.equal(x.doc.documentElement.dir,d.dir);
  a.equal(x.stored.language,locale);
  for(const node of x.labels)a.equal(node.textContent,d.messages[node.dataset.i]);
  a.equal(x.el("contribution").textContent,new Intl.NumberFormat(locale,{minimumFractionDigits:2,maximumFractionDigits:2}).format(50));
 }
});
test("detect browser locale and stored preference wins, theme persists",()=>{
 a.equal(fake("zh-TW").doc.documentElement.lang,"zh-Hant");
 a.equal(fake("fil-PH").doc.documentElement.lang,"tl");
 const x=fake("en-US",{language:"fa",theme:"dark"});
 a.equal(x.doc.documentElement.lang,"fa");a.equal(x.doc.documentElement.dataset.theme,"dark");
 x.el("theme").events.click();a.equal(x.stored.theme,"light");
});
test("localized invalid value and target error",()=>{
 const x=fake("es");
 x.sample.price="-1";x.el("calc").events.input();a.equal(x.el("calcError").textContent,locales.es.messages.invalid);
 x.sample.price="10";x.sample.commission="100";x.el("target").value="100";x.el("find").events.click();a.equal(x.el("targetResult").textContent,locales.es.messages.unreachable);
});
