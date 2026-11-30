/* Local progressive enhancement. No remote requests, tracking, HTML injection, or
   credentials in browser storage. Server remains authoritative for every write. */
(function () {
  "use strict";
  const jsStrings=(()=>{try{if(typeof document==="undefined")return {};const el=document.getElementById("workspace-i18n");return el&&el.dataset.strings?JSON.parse(el.dataset.strings):{};}catch{return {};}})();
  const say=(tr,en)=>typeof document==="undefined"||document.documentElement.lang==="tr"?tr:en;
  const msg=(key,tr,en)=>Object.hasOwn(jsStrings,key)?jsStrings[key]:say(tr,en);

  const fold = value => String(value).toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
  function cents(value) {
    const v = String(value).trim().replace(",", ".");
    if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(v)) return null;
    const n = Math.round(Number(v) * 100);
    return n <= 100000000000 ? n : null;
  }
  function count(value) {
    const v = String(value).trim();
    return /^\d{1,9}$/.test(v) ? Number(v) : null;
  }
  function changedRow(original, current) {
    const c = cents(current.cost), s = count(current.stock);
    if (c === null || s === null) return null;
    if (c === cents(original.old_cost) && s === count(original.old_stock)) return false;
    return {sku:original.sku, currency:original.currency, old_cost:original.old_cost, old_stock:original.old_stock, cost:current.cost.trim(), stock:current.stock.trim()};
  }
  // Excel/TSV paste is bounded to the visible grid; no partial paste on invalid input.
  function parseGridPaste(text,startRow,startCol,rowCount) {
    if (typeof text!=="string" || text.length>5000 || ![0,1].includes(startCol) || !Number.isInteger(startRow) || startRow<0 || startRow>=rowCount) return null;
    const raw=text.replace(/\r\n/g,"\n").replace(/\r/g,"\n").replace(/\n$/,"");
    const matrix=raw.split("\n").map(row=>row.split("\t"));
    if (matrix.length+startRow>rowCount || matrix.some(row=>!row.length||row.length+startCol>2)) return null;
    const edits=[];
    for(let r=0;r<matrix.length;r++){
      for(let c=0;c<matrix[r].length;c++){
        const column=c+startCol,value=matrix[r][c].trim();
        if((column===0?cents(value):count(value))===null)return null;
        edits.push({row:startRow+r,col:column,value});
      }
    }
    return edits;
  }
  const ratios = {"1:1":[1,1], "4:5":[4,5], "3:4":[3,4], "16:9":[16,9]};
  const anchors = {center:[.5,.5],top:[.5,0],bottom:[.5,1],left:[0,.5],right:[1,.5]};
  function previewGeometry(sourceW, sourceH, recipe) {
    const w = count(recipe.width);
    const pair = Object.hasOwn(ratios,recipe.ratio) ? ratios[recipe.ratio] : null;
    const h = recipe.ratio === "custom" ? count(recipe.height) : pair && w !== null ? Math.floor((w*pair[1]+Math.floor(pair[0]/2))/pair[0]) : null;
    const rotation = count(recipe.rotation);
    const coords = ["crop_x","crop_y","crop_w","crop_h"].map(k => count(recipe[k]));
    const [x,y,cw,ch] = coords;
    if (!w || !h || w<64 || w>3000 || h<64 || h>3000 || ![0,90,180,270].includes(rotation) || coords.includes(null) || x+cw>100 || y+ch>100 || cw<1 || ch<1 || !Object.hasOwn(anchors,recipe.anchor) || !["crop","pad"].includes(recipe.fit) || !["JPEG","PNG"].includes(recipe.fmt)) return null;
    if (!Number.isFinite(sourceW) || !Number.isFinite(sourceH) || sourceW<1 || sourceH<1) return null;
    const rw = rotation%180 ? sourceH : sourceW, rh = rotation%180 ? sourceW : sourceH;
    const sx = Math.floor(rw*x/100), sy = Math.floor(rh*y/100);
    const sw = Math.floor(rw*(x+cw)/100)-sx, sh = Math.floor(rh*(y+ch)/100)-sy;
    if (sw<1 || sh<1) return null;
    const [ax,ay] = anchors[recipe.anchor];
    let rect = {sx,sy,sw,sh,dx:0,dy:0,dw:w,dh:h};
    if (recipe.fit === "crop") {
      if (sw/sh > w/h) {
        const cropped = sh*w/h;
        rect.sx += (sw-cropped)*ax; rect.sw=cropped;
      } else {
        const cropped = sw*h/w;
        rect.sy += (sh-cropped)*ay; rect.sh=cropped;
      }
    } else {
      const scale = Math.min(w/sw,h/sh);
      rect.dw=sw*scale; rect.dh=sh*scale;
      rect.dx=(w-rect.dw)*ax; rect.dy=(h-rect.dh)*ay;
    }
    return {w,h,rotation,rw,rh,...rect};
  }
  // Testable pure helpers; nothing exported to the browser global scope.
  function validateUpload(files,maxFiles,maxFile,maxTotal) {
    if (!files.length)return msg("noFile","Dosya seçilmedi.","No file selected.");
    if (files.length>maxFiles || files.some(f=>f.size>maxFile||f.size<1)||files.reduce((sum,f)=>sum+f.size,0)>maxTotal)
      return msg("maxFiles","En fazla {maxFiles} dosya, her biri {maxFileMB} MB, toplam {maxTotalMB} MB.","Maximum {maxFiles} files, {maxFileMB} MB each, {maxTotalMB} MB total.")
        .replaceAll("{maxFiles}",String(maxFiles))
        .replaceAll("{maxFileMB}",String(maxFile/1024/1024))
        .replaceAll("{maxTotalMB}",String(maxTotal/1024/1024));
    return "";
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {fold,cents,count,changedRow,previewGeometry,parseGridPaste,validateUpload};
    return;
  }
  const $ = (selector, root=document) => root.querySelector(selector);
  const $$ = (selector, root=document) => Array.from(root.querySelectorAll(selector));

  function commandCenter() {
    const d=$("[data-command-dialog]"), trigger=$("[data-command-open]");
    if (!d || !trigger || typeof d.showModal!=="function") return;
    const input=$("[data-command-query]",d);
    const links=$$(".command-result",d);
    function filter() {
      const q=fold(input.value.trim());
      links.forEach(a=>{a.hidden=!fold(a.textContent).includes(q);});
      $("[data-command-empty]",d).hidden=links.some(a=>!a.hidden);
    }
    function open() {
      if (d.open || $("dialog[open]")) return;
      input.value=""; filter(); d.showModal(); input.focus();
    }
    trigger.addEventListener("click",event=>{event.preventDefault();open();});
    $("[data-command-close]",d).addEventListener("click",()=>d.close());
    d.addEventListener("close",()=>trigger.focus());
    input.addEventListener("input",filter);
    document.addEventListener("keydown",event=>{
      if ((event.ctrlKey||event.metaKey) && !event.altKey && fold(event.key)==="k") {
        event.preventDefault();open();
      }
    });
    d.addEventListener("keydown",event=>{
      if (!["ArrowUp","ArrowDown"].includes(event.key))return;
      const visible=links.filter(a=>!a.hidden);
      if (!visible.length)return;
      const i=visible.indexOf(document.activeElement);
      const next=event.key==="ArrowDown" ? (i+1)%visible.length : (i<0?visible.length-1:(i-1+visible.length)%visible.length);
      event.preventDefault();visible[next].focus();
    });
  }

  function catalogGrid() {
    const table=$("[data-catalog-grid]");
    if (!table) return;
    const region=table.closest(".catalog-results");
    const rows=$$("tr[data-sku]",table);
    if (!rows.length) return;
    const action=$("[data-grid-actions]",region), editActions=$("[data-edit-actions]",region),
          editButton=$("[data-grid-edit]",region), checkAll=$("[data-select-all]",table),
          review=$("[data-grid-review]",region), d=$("[data-grid-dialog]",region);
    const reviewForm=$("[data-edit-form]",d), selectionForm=$("[data-selection-form]",region);
    let editing=false, saving=false, changes=[], invalid=false;
    $$("[data-select-col]",table).forEach(el=>el.hidden=false);
    const check = row=>$("[data-row-select]",row);
    const selected=()=>rows.filter(row=>check(row).checked);
    function updateSelection() {
      const picks=selected();
      rows.forEach(row=>row.dataset.selected=String(check(row).checked));
      checkAll.checked=picks.length===rows.length;
      checkAll.indeterminate=picks.length>0 && picks.length<rows.length;
      action.hidden=!picks.length;
      $("[data-grid-count]",action).textContent=picks.length+msg("selectedSuffix"," seçili"," selected");
    }
    checkAll.addEventListener("change",()=>{rows.forEach(row=>check(row).checked=checkAll.checked);updateSelection();});
    rows.forEach(row=>check(row).addEventListener("change",updateSelection));
    $("[data-grid-clear]",action).addEventListener("click",()=>{rows.forEach(row=>check(row).checked=false);updateSelection();});
    $("[data-grid-prices]",action).addEventListener("click",()=>{
      if (editing && (changes.length||invalid) && !window.confirm(msg("confirmDiscardPrices","Kaydedilmemiş tablo değişikliklerini bırakıp fiyatlara geçmek istiyor musun?","Discard unsaved table changes and open prices?"))) return;
      selectionForm.elements.selection.value=JSON.stringify(selected().map(row=>row.dataset.sku));
      saving=true; selectionForm.requestSubmit();
    });
    if (typeof d.showModal!=="function") return;
    editButton.hidden=false;
    function recompute() {
      invalid=false;changes=[];
      rows.forEach(row=>{
        const cost=$("[data-cost]",row), stock=$("[data-stock]",row);
        const original={sku:row.dataset.sku,currency:row.dataset.currency,old_cost:row.dataset.oldCost,old_stock:row.dataset.oldStock};
        const result=changedRow(original,{cost:cost.value,stock:stock.value});
        cost.setAttribute("aria-invalid",String(cents(cost.value)===null));
        stock.setAttribute("aria-invalid",String(count(stock.value)===null));
        row.dataset.changed=String(Boolean(result));
        invalid ||= result===null;
        if (result) changes.push(result);
      });
      $("[data-change-count]",region).textContent=invalid?msg("fixInvalid","Geçersiz hücreleri düzelt","Fix invalid cells"):changes.length+msg("changesSuffix"," değişiklik"," changes");
      review.disabled=invalid||!changes.length;
    }
    function setEditing(value) {
      editing=value;editActions.hidden=!value;editButton.hidden=value;
      $$("[data-cell-read]",table).forEach(x=>x.hidden=value);
      $$(".cell-edit",table).forEach(x=>x.hidden=!value);
      if (!value) {
        rows.forEach(row=>{$("[data-cost]",row).value=row.dataset.oldCost;$("[data-stock]",row).value=row.dataset.oldStock;});
      }
      recompute();
    }
    editButton.addEventListener("click",()=>{setEditing(true);$("[data-cost]",rows[0]).focus();});
    $("[data-grid-discard]",region).addEventListener("click",()=>{
      if ((changes.length||invalid) && !window.confirm(msg("confirmDiscard","Tablo değişiklikleri kaydedilmeden silinsin mi?","Discard unsaved table changes?"))) return;
      setEditing(false);editButton.focus();
    });
    table.addEventListener("input",event=>{if (event.target.matches("[data-cost],[data-stock]"))recompute();});
    table.addEventListener("paste",event=>{
      if(!editing||!event.target.matches("[data-cost],[data-stock]"))return;
      const text=event.clipboardData?.getData("text/plain");
      if(typeof text!=="string"||!/[\t\r\n]/.test(text))return;
      event.preventDefault();
      const r=rows.indexOf(event.target.closest("tr")),c=event.target.matches("[data-cost]")?0:1;
      const edits=parseGridPaste(text,r,c,rows.length);
      if(!edits){$("[data-change-count]",region).textContent=msg("invalidPaste","Yapıştırma geçersiz; hücreler değişmedi.","Invalid paste; cells unchanged.");return;}
      edits.forEach(item=>{$(item.col===0?"[data-cost]":"[data-stock]",rows[item.row]).value=item.value;});
      recompute();
    });
    table.addEventListener("keydown",event=>{
      if(!editing||event.key!=="Enter"||!event.target.matches("[data-cost],[data-stock]"))return;
      const i=rows.indexOf(event.target.closest("tr"))+(event.shiftKey?-1:1);
      if(i>=0&&i<rows.length){event.preventDefault();$(event.target.matches("[data-cost]")?"[data-cost]":"[data-stock]",rows[i]).focus();}
    });
    review.addEventListener("click",()=>{
      recompute();if (review.disabled)return;
      const tbody=$("[data-grid-preview]",d);
      tbody.replaceChildren();
      changes.forEach(row=>{
        const tr=document.createElement("tr");
        [row.sku,row.old_cost+" → "+row.cost+" "+row.currency,row.old_stock+" → "+row.stock].forEach(v=>{
          const td=document.createElement("td");td.textContent=v;tr.append(td);
        });
        tbody.append(tr);
      });
      reviewForm.elements.changes.value=JSON.stringify(changes);
      $("[data-grid-preview-note]",d).textContent=changes.length+msg("atomicSaveSuffix"," ürün atomik olarak kaydedilecek; arada değişen kayıt varsa hiçbir değişiklik yapılmayacak."," products will be saved atomically; if any record changed, none will be saved.");
      d.showModal();
    });
    $("[data-grid-cancel]",d).addEventListener("click",()=>d.close());
    reviewForm.addEventListener("submit",()=>{saving=true;});
    window.addEventListener("beforeunload",event=>{
      if (!saving && editing && (changes.length||invalid)) {event.preventDefault();event.returnValue="";}
    });
  }

  function dropZones() {
    $$("[data-drop-zone]").forEach(zone=>{
      const input=$("input[type=file]",zone), message=$("[data-file-list]",zone);
      const submit=$("button[type=submit], button:not([type])",input.form);
      function validate(files) {
        return validateUpload(files,Number(zone.dataset.maxFiles),Number(zone.dataset.maxFileBytes),Number(zone.dataset.maxTotalBytes));
      }
      function report() {
        const files=Array.from(input.files), error=validate(files);
        message.textContent=error||files.length+msg("filesMiddle"," dosya · "," files · ")+files.map(f=>f.name).join(", ");
        if (submit)submit.disabled=Boolean(error);
      }
      input.addEventListener("change",report);
      zone.addEventListener("dragover",event=>{event.preventDefault();zone.dataset.dragging="true";});
      zone.addEventListener("dragleave",event=>{if(!zone.contains(event.relatedTarget))zone.dataset.dragging="false";});
      zone.addEventListener("drop",event=>{
        event.preventDefault();zone.dataset.dragging="false";
        const files=Array.from(event.dataTransfer?.files||[]);
        const error=validate(files);
        if (error) { input.value="";report();message.textContent=error;return; }
        try {
          const transfer=new DataTransfer(); files.forEach(f=>transfer.items.add(f));
          input.files=transfer.files;report();
        } catch (_) { message.textContent=msg("noDragDrop","Bu tarayıcı sürükle-bırak dosya seçimini desteklemiyor; dosyaları seçin.","This browser does not support drag-and-drop file selection; choose files instead."); }
      });
      report();
    });
    // Dropping a file outside the upload area must not navigate away.
    if ($("[data-drop-zone]")) document.addEventListener("drop",event=>{
      if (event.dataTransfer?.types?.includes("Files"))event.preventDefault();
    });
    if ($("[data-drop-zone]")) document.addEventListener("dragover",event=>{
      if (event.dataTransfer?.types?.includes("Files"))event.preventDefault();
    });
  }

  function imagePreview() {
    const panel=$("[data-image-preview]"), form=$("[data-preview-form]");
    if (!panel||!form)return;
    const canvas=$("[data-preview-canvas]",panel), status=$("[data-preview-status]",panel), source=$("[data-preview-source]",panel);
    const images=$$("[data-source-image]");
    if (!canvas.getContext("2d"))return;
    panel.hidden=false;
    let pending=0;
    function queue() {cancelAnimationFrame(pending);pending=requestAnimationFrame(draw);}
    function draw() {
      const selected=form.elements.image_id.value;
      if(selected!=="all")source.value=selected;
      source.disabled=selected!=="all";
      const image=images.find(x=>x.dataset.sourceImage===source.value);
      const context=canvas.getContext("2d");
      if (!image) {status.textContent=msg("selectImage","Görsel seçin.","Select an image.");canvas.hidden=true;return;}
      image.loading="eager";
      if(!image.complete||!image.naturalWidth){status.textContent=image.complete?msg("imageLoadFailed","Görsel yüklenemedi.","Image could not be loaded."):msg("imageLoading","Kaynak görsel yükleniyor…","Loading source image…");canvas.hidden=true;return;}
      const recipe=Object.fromEntries(["width","height","ratio","fit","anchor","rotation","fmt","crop_x","crop_y","crop_w","crop_h"].map(k=>[k,form.elements[k].value]));
      const geometry=previewGeometry(image.naturalWidth,image.naturalHeight,recipe);
      if(!geometry){status.textContent=msg("invalidBounds","Boyut veya kırpma sınırları geçersiz.","Invalid size or crop bounds.");canvas.hidden=true;return;}
      const g=geometry, scale=Math.min(1,1200/Math.max(g.rw,g.rh));
      const rotated=document.createElement("canvas");
      rotated.width=Math.max(1,Math.round(g.rw*scale));rotated.height=Math.max(1,Math.round(g.rh*scale));
      const rctx=rotated.getContext("2d");
      if(!rctx){status.textContent=msg("previewUnavailable","Önizleme kullanılamıyor.","Preview unavailable.");return;}
      rctx.translate(rotated.width/2,rotated.height/2);rctx.rotate(g.rotation*Math.PI/180);
      rctx.drawImage(image,-image.naturalWidth*scale/2,-image.naturalHeight*scale/2,image.naturalWidth*scale,image.naturalHeight*scale);
      const previewScale=Math.min(1,640/Math.max(g.w,g.h));
      canvas.width=Math.max(1,Math.round(g.w*previewScale));canvas.height=Math.max(1,Math.round(g.h*previewScale));
      if(recipe.fmt==="JPEG"||recipe.fit==="pad"){context.fillStyle="#fff";context.fillRect(0,0,canvas.width,canvas.height);}
      context.drawImage(rotated,g.sx*rotated.width/g.rw,g.sy*rotated.height/g.rh,g.sw*rotated.width/g.rw,g.sh*rotated.height/g.rh,g.dx*canvas.width/g.w,g.dy*canvas.height/g.h,g.dw*canvas.width/g.w,g.dh*canvas.height/g.h);
      canvas.hidden=false;status.textContent=g.w+" × "+g.h+msg("pxPreview"," px · yaklaşık önizleme"," px · approximate preview");
    }
    form.addEventListener("input",queue);
    form.addEventListener("change",queue);
    source.addEventListener("change",queue);
    images.forEach(img=>{img.addEventListener("load",queue);img.addEventListener("error",()=>{if(img.dataset.sourceImage===source.value){status.textContent=msg("imageLoadFailed","Görsel yüklenemedi.","Image could not be loaded.");canvas.hidden=true;}});});
    queue();
  }

  commandCenter();
  catalogGrid();
  dropZones();
  imagePreview();
})();
