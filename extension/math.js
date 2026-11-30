/* Integer hundredths, rational percentage rounding; no floating point money. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports) module.exports=api; else root.CommerceMath=api;
})(typeof globalThis!=="undefined"?globalThis:this,function(){
  "use strict";
  const MAX=100000000000;
  function decimal(v,max=MAX){
    const digits=[0x0660,0x06f0,0x0966,0x09e6,0x0a66,0x0be6,0x0c66,0x0e50,0xff10];
    const s=Array.from(String(v).trim(),ch=>{
      const cp=ch.codePointAt(0);
      for(const start of digits)if(cp>=start&&cp<=start+9)return String(cp-start);
      return ch==="٫"||ch==="．"||ch===","||ch==="，"?".":ch;
    }).join("");
    if(!/^\d{1,10}(?:\.\d{1,2})?$/.test(s)) throw Error("NUMBER");
    const [a,b=""]=s.split(".");
    const value=Number(a)*100+Number(b.padEnd(2,"0"));
    if(!Number.isSafeInteger(value)||value>max)throw Error("NUMBER");
    return value;
  }
  const percentage=v=>decimal(v,10000);
  const mul=(n,p)=>Number((BigInt(n)*BigInt(p)+5000n)/10000n);
  function parameters(input){
    return {price:decimal(input.price),cost:decimal(input.cost),discount:percentage(input.discount),
      commission:percentage(input.commission),shipping:decimal(input.shipping),other:decimal(input.other)};
  }
  function result(p,price=p.price){
    const discount=mul(price,p.discount);
    const sale=price-discount;
    const commission=mul(sale,p.commission);
    const contribution=sale-commission-p.shipping-p.other-p.cost;
    return {price,discount,sale,commission,contribution};
  }
  function calculate(input){return result(parameters(input));}
  function targetPrice(input,target){
    const p=parameters({...input,price:"0"}),t=decimal(target);
    if(result(p,MAX).contribution<t)return null;
    let lo=1,hi=MAX;
    while(lo<hi){
      const mid=Math.floor((lo+hi)/2);
      if(result(p,mid).contribution>=t)hi=mid;else lo=mid+1;
    }
    return result(p,lo);
  }
  function batch(text){
    if(typeof text!=="string"||text.length>500000)throw Error("LIMIT");
    const lines=text.trim().split(/\r?\n/);
    if(lines[0]==="SKU\tPRICE\tCOST\tDISCOUNT_PCT\tCOMMISSION_PCT\tSHIPPING\tOTHER")lines.shift();
    if(!lines.length||lines.length>1000)throw Error("LIMIT");
    const seen=new Set();
    return lines.map((line,i)=>{
      const a=line.split("\t");
      if(a.length!==7||!a[0].trim()||a[0].length>100||/^[\s]*[=+@-]/.test(a[0])||/[\x00-\x1f\x7f]/.test(a[0])||seen.has(a[0]))throw Error("ROW "+(i+1));
      seen.add(a[0]);
      try{
        return {sku:a[0],...calculate({price:a[1],cost:a[2],discount:a[3],commission:a[4],shipping:a[5],other:a[6]})};
      }catch(e){throw Error("ROW "+(i+1));}
    });
  }
  function fixed(n){return (n/100).toFixed(2);}
  return {decimal,percentage,calculate,targetPrice,batch,fixed};
});
