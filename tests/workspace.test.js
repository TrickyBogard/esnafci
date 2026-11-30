"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {fold,cents,count,changedRow,previewGeometry} = require("../assets/workspace.js");

const recipe = {width:"1200",height:"1200",ratio:"1:1",fit:"crop",anchor:"center",rotation:"0",fmt:"JPEG",crop_x:"0",crop_y:"0",crop_w:"100",crop_h:"100"};
const base = {sku:"SKU <A>",currency:"TRY",old_cost:"49,90",old_stock:"3"};
test("Turkish command search and case folding",()=>{
  assert.equal(fold("ŞARJ İŞLEMİ"),"sarj islemi");
  assert.equal(fold("Fiyat ve iskonto"),"fiyat ve iskonto");
});
test("money values use bounded integer cents",()=>{
  assert.equal(cents("49,90"),4990); assert.equal(cents("49.9"),4990);
  assert.equal(cents("1000000000"),100000000000);
  for (const bad of ["","-1","1e3","1,234","1000000001","1.2.3"]) assert.equal(cents(bad),null);
});
test("stock values are bounded nonnegative integers",()=>{
  assert.equal(count("0"),0); assert.equal(count("00017"),17);
  for(const bad of ["","-1","1.5","1e1","1000000000"])assert.equal(count(bad),null);
});
test("grid changes carry exact old values and reject invalid inputs",()=>{
  assert.equal(changedRow(base,{cost:"49.9",stock:"03"}),false);
  assert.equal(changedRow(base,{cost:"x",stock:"3"}),null);
  assert.deepEqual(changedRow(base,{cost:" 50,00 ",stock:"10"}),{...base,cost:"50,00",stock:"10"});
});
test("square centered crop preserves ratio without stretching",()=>{
  const g=previewGeometry(200,100,recipe);
  assert.deepEqual([g.sw,g.sh,g.sx,g.sy],[100,100,50,0]);
  assert.deepEqual([g.dw,g.dh],[1200,1200]);
});
test("crop anchors select the requested side",()=>{
  assert.equal(previewGeometry(200,100,{...recipe,anchor:"left"}).sx,0);
  assert.equal(previewGeometry(200,100,{...recipe,anchor:"right"}).sx,100);
  assert.equal(previewGeometry(100,200,{...recipe,anchor:"bottom"}).sy,100);
});
test("padding retains whole source image",()=>{
  const g=previewGeometry(200,100,{...recipe,fit:"pad"});
  assert.deepEqual([g.sx,g.sy,g.sw,g.sh],[0,0,200,100]);
  assert.deepEqual([g.dx,g.dy,g.dw,g.dh],[0,300,1200,600]);
});
test("rotation, crop percentages, non-square output",()=>{
  const g=previewGeometry(200,100,{...recipe,rotation:"90",crop_x:"10",crop_y:"25",crop_w:"80",crop_h:"50",ratio:"4:5"});
  assert.deepEqual([g.rw,g.rh,g.w,g.h,g.sx,g.sy,g.sw,g.sh],[100,200,1200,1500,10,50,80,100]);
});
test("custom and fixed ratios match server output geometry",()=>{
  assert.equal(previewGeometry(200,100,{...recipe,width:"1001",ratio:"16:9"}).h,563);
  assert.deepEqual([previewGeometry(100,100,{...recipe,width:"256",height:"512",ratio:"custom"}).w,previewGeometry(100,100,{...recipe,width:"256",height:"512",ratio:"custom"}).h],[256,512]);
});
test("invalid recipe and bounds fail closed",()=>{
  for(const edit of [{width:"0"},{width:"3001"},{ratio:"custom",height:"3001"},{ratio:"__proto__"},{rotation:"45"},{crop_x:"90",crop_w:"11"},{crop_h:"0"},{crop_y:"-1"},{anchor:"__proto__"},{fmt:"SVG"}]){
    assert.equal(previewGeometry(200,100,{...recipe,...edit}),null);
  }
  assert.equal(previewGeometry(0,100,recipe),null);
});
const {parseGridPaste}=require("../assets/workspace.js");
test("Excel/TSV paste validates the whole matrix and maps both columns",()=>{
  assert.deepEqual(parseGridPaste("10,25\t14\r\n20,50\t8\r\n",2,0,5),[
    {row:2,col:0,value:"10,25"},{row:2,col:1,value:"14"},
    {row:3,col:0,value:"20,50"},{row:3,col:1,value:"8"}
  ]);
  assert.deepEqual(parseGridPaste("7\n9",1,1,3),[{row:1,col:1,value:"7"},{row:2,col:1,value:"9"}]);
  for(const invalid of ["1\t2\t3","1\t-3","1\t2\nabc\t4","1\t","1\n2\n3","=1+1\t5"])
    assert.equal(parseGridPaste(invalid,1,0,3),null);
  assert.equal(parseGridPaste("1\t2",1,1,3),null);
});

const {validateUpload}=require("../assets/workspace.js");
test("photo upload accepts files larger than the old limit but rejects new per-file and total limits",()=>{
  const mb=1024*1024,check=sizes=>validateUpload(sizes.map(size=>({size})),10,20*mb,40*mb);
  assert.equal(check([6*mb,20*mb]),"");
  assert.equal(check([20*mb,20*mb]),"");
  for (const sizes of [[],[0],[20*mb+1],[20*mb,20*mb,1],Array(11).fill(1)]) assert.notEqual(check(sizes),"");
});
