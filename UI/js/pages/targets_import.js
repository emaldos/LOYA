let tgtImpState={plan:null,excluded:new Set(),live:"",options:{mode:"merge",elements:["IPv4","IPv6","Host","Ports","Domain","URL"],scope:""},busy:false,timer:null}
// ---- Scan import pure helpers ----
const TGT_IMP_FORMATS=[["auto","Detect automatically"],["nmap","nmap (normal)"],["nmap_xml","nmap XML (-oX)"],["nmap_grep","nmap grepable (-oG)"],["masscan_list","masscan list (-oL)"],["masscan_json","masscan JSON (-oJ)"],["masscan_xml","masscan XML (-oX)"],["nuclei","nuclei JSONL"],["ffuf","ffuf JSON"]]
const TGT_IMP_ELEMENTS=["IPv4","IPv6","Host","Ports","Domain","URL"]
const TGT_IMP_TEXT_MAX=8*1024*1024
function tgtImpEsc(s){return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function tgtImpActionLabel(row){return {create:"Create",update:"Update",skip:"Skip"}[row&&row.action]||"Skip"}
function tgtImpIncluded(plan,excluded){
const out=[]
;((plan&&plan.rows)||[]).forEach((row)=>{if(row.action!=="skip"&&!(excluded&&excluded.has(row.key)))out.push(row.key)})
return out
}
function tgtImpServiceLine(s){return [String(s.port)+"/"+(s.proto||"tcp"),s.service||"",s.version||""].filter(Boolean).join(" ")}
function tgtImpRowHtml(row,included,live){
const skip=row.action==="skip"
const on=!skip&&included.indexOf(row.key)>=0
const host=`<div class="tgt-imp-host"><span class="tgt-imp-ip">${tgtImpEsc(row.ip||row.hostname)}</span>${row.ip&&row.hostname?`<span class="tgt-imp-name">${tgtImpEsc(row.hostname)}</span>`:""}</div>`
const target=row.action==="create"?`<span class="tgt-imp-new">New:</span> ${tgtImpEsc(row.target_name)}`:tgtImpEsc(row.target_name||"-")
const action=`<span class="tgt-imp-action tgt-imp-${tgtImpEsc(row.action)}">${tgtImpActionLabel(row)}</span>${skip&&row.reason?`<span class="tgt-imp-reason">${tgtImpEsc(row.reason)}</span>`:""}`
const changes=(row.changes||[]).map((c)=>`<span class="tgt-imp-el${c.exists?"":" is-new"}" title="${c.before?tgtImpEsc("Was: "+c.before):"Empty before"}"><b>{${tgtImpEsc(c.element)}}</b> ${tgtImpEsc(c.after)}</span>`).join("")||'<span class="tgt-imp-none">No change</span>'
const services=(row.services||[]).slice(0,8).map((s)=>`<div>${tgtImpEsc(tgtImpServiceLine(s))}</div>`).join("")+((row.services||[]).length>8?`<div class="tgt-imp-more">+${row.services.length-8} more</div>`:"")+((row.findings||[]).length?`<div class="tgt-imp-more">${row.findings.length} finding${row.findings.length===1?"":"s"}</div>`:"")
return `<tr class="tgt-imp-row${skip?" is-skip":""}${on?"":" is-off"}" data-key="${tgtImpEsc(row.key)}"><td><input type="checkbox" class="tgt-imp-include" aria-label="Import ${tgtImpEsc(row.key)}"${on?" checked":""}${skip?" disabled":""}></td><td>${host}</td><td>${target}</td><td>${action}</td><td class="tgt-imp-els">${changes}</td><td class="tgt-imp-svc">${services||'<span class="tgt-imp-none">-</span>'}</td><td><input type="radio" name="tgtImpLive" class="tgt-imp-live" aria-label="Make ${tgtImpEsc(row.key)} the live target"${live===row.key?" checked":""}${skip?" disabled":""}></td></tr>`
}
function tgtImpRowsHtml(plan,excluded,live){
const included=tgtImpIncluded(plan,excluded)
return ((plan&&plan.rows)||[]).map((row)=>tgtImpRowHtml(row,included,live)).join("")
}
function tgtImpSummaryText(plan,excluded){
const rows=(plan&&plan.rows)||[]
const included=tgtImpIncluded(plan,excluded)
const create=rows.filter((r)=>r.action==="create"&&included.indexOf(r.key)>=0).length
const update=rows.filter((r)=>r.action==="update"&&included.indexOf(r.key)>=0).length
const skipped=rows.length-create-update
return `${rows.length} host${rows.length===1?"":"s"} found: ${create} to create, ${update} to update, ${skipped} skipped`
}
function tgtImpChoices(plan,excluded,options,live){
const include=tgtImpIncluded(plan,excluded)
return {mode:options.mode==="skip"?"skip":"merge",elements:TGT_IMP_ELEMENTS.filter((e)=>(options.elements||[]).indexOf(e)>=0),scope:String(options.scope||"").trim(),include,live:include.indexOf(live)>=0?live:""}
}
function tgtImpToastText(summary){
const parts=[]
if(summary.created)parts.push(summary.created+" created")
if(summary.updated)parts.push(summary.updated+" updated")
if(summary.skipped)parts.push(summary.skipped+" skipped")
let text="Scan imported: "+(parts.join(", ")||"nothing changed")
if((summary.elements_added||[]).length)text+=". New elements: "+summary.elements_added.map((e)=>"{"+e+"}").join(", ")
if(summary.live)text+=". Live: "+summary.live
return text
}
function tgtImpServicesHtml(services){
const list=(services||[]).filter((s)=>s&&s.port!==undefined)
if(!list.length)return ""
return `<div class="tgt-form-sec-title">Open services <span class="tgt-form-filled">${list.length} from scans</span></div><div class="tgt-imp-services">${list.map((s)=>`<div class="tgt-imp-service"><b>${tgtImpEsc(String(s.port)+"/"+(s.proto||"tcp"))}</b><span>${tgtImpEsc([s.service,s.version].filter(Boolean).join(" ")||"unknown")}</span></div>`).join("")}</div>`
}
// ---- end scan import pure helpers ----
function tgtImpServicesSection(target){
const html=tgtImpServicesHtml(target&&target.services)
if(!html)return null
const section=document.createElement("section")
section.className="tgt-form-sec tgt-imp-services-sec"
section.innerHTML=html
return section
}
function tgtImpReadB64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const s=String(reader.result||"");resolve(s.slice(s.indexOf(",")+1))};reader.onerror=()=>reject(new Error("Could not read the file."));reader.readAsDataURL(file)})}
function tgtImpOpen(file){
tgtImpState.plan=null;tgtImpState.excluded=new Set();tgtImpState.live="";tgtImpState.busy=false
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover tgt-imp glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-labelledby","tgtImpTitle")
pop.innerHTML=`<div class="tgt-popover-title" id="tgtImpTitle">Import scan</div><div class="tgt-imp-body" id="tgtImpBody"></div><div class="tgt-popover-error hidden" id="tgtImpError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="tgtImpCancel">Cancel</button><button type="button" class="hidden" id="tgtImpBack">Back</button><button type="button" class="tgt-popover-confirm" id="tgtImpGo">Preview</button></div>`
openModal(pop)
pop.querySelector("#tgtImpCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#tgtImpBack").addEventListener("click",()=>tgtImpRenderInput(pop))
pop.querySelector("#tgtImpGo").addEventListener("click",()=>tgtImpState.plan?tgtImpApply(pop):tgtImpPreviewFromInput(pop))
tgtImpRenderInput(pop)
if(file)tgtImpPreviewFile(pop,file)
}
function tgtImpError(pop,message){
const el=pop.querySelector("#tgtImpError")
if(!el)return
el.textContent=message||""
el.classList.toggle("hidden",!message)
}
function tgtImpSetBusy(pop,busy,label){
tgtImpState.busy=busy
const go=pop.querySelector("#tgtImpGo")
if(go){go.disabled=busy;if(label)go.textContent=label}
}
function tgtImpRenderInput(pop){
tgtImpState.plan=null
const body=pop.querySelector("#tgtImpBody")
const options=TGT_IMP_FORMATS.map(([value,label])=>`<option value="${value}">${tgtImpEsc(label)}</option>`).join("")
body.innerHTML=`<div class="tgt-imp-drop" id="tgtImpDrop" tabindex="0" role="button" aria-label="Choose or drop a scan file"><i class="icon icon-flow-scan"></i><span><b>Drop a scan file here</b> or click to choose one</span><small>nmap (normal, XML, grepable), masscan (list, JSON, XML), nuclei JSONL, ffuf JSON</small><input type="file" id="tgtImpFile" class="hidden"></div><div class="tgt-popover-field"><label for="tgtImpText">Or paste the output</label><textarea id="tgtImpText" class="tgt-imp-text" spellcheck="false" placeholder="Nmap scan report for 192.0.2.10..."></textarea></div><div class="tgt-popover-field"><label for="tgtImpFormat">Format</label><select id="tgtImpFormat">${options}</select></div>`
pop.querySelector("#tgtImpBack").classList.add("hidden")
tgtImpSetBusy(pop,false,"Preview")
pop.classList.remove("tgt-imp-wide")
const drop=body.querySelector("#tgtImpDrop"),input=body.querySelector("#tgtImpFile")
drop.addEventListener("click",()=>{input.value="";input.click()})
drop.addEventListener("keydown",(e)=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();input.value="";input.click()}})
input.addEventListener("change",()=>{if(input.files&&input.files[0])tgtImpPreviewFile(pop,input.files[0])})
let depth=0
drop.addEventListener("dragenter",(e)=>{e.preventDefault();depth++;drop.classList.add("drag-over")})
drop.addEventListener("dragover",(e)=>{e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect="copy"})
drop.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)drop.classList.remove("drag-over")})
drop.addEventListener("drop",(e)=>{e.preventDefault();depth=0;drop.classList.remove("drag-over");const files=e.dataTransfer&&e.dataTransfer.files;if(files&&files[0])tgtImpPreviewFile(pop,files[0])})
}
function tgtImpFormat(pop){const el=pop.querySelector("#tgtImpFormat");return el?el.value:"auto"}
function tgtImpPreviewFromInput(pop){
const text=(pop.querySelector("#tgtImpText")||{}).value||""
if(!text.trim()){tgtImpError(pop,"Paste scan output or choose a file first.");return}
if(text.length>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan output is larger than 8 MB.");return}
tgtImpRequest(pop,[text,tgtImpFormat(pop),tgtImpState.options,"",""])
}
function tgtImpPreviewFile(pop,file){
if(file.size>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan file is larger than 8 MB.");return}
tgtImpError(pop,"")
tgtImpSetBusy(pop,true,"Reading...")
const fmt=tgtImpFormat(pop)
tgtImpReadB64(file).then((b64)=>bridgeCall("importExport.stage_upload",[file.name,b64])).then((up)=>tgtImpRequest(pop,["",fmt,tgtImpState.options,"",up.path])).catch((err)=>{tgtImpSetBusy(pop,false,"Preview");tgtImpError(pop,tgtErr(err,"Could not read the scan file."))})
}
function tgtImpRequest(pop,args){
tgtImpError(pop,"")
tgtImpSetBusy(pop,true,"Reading...")
return bridgeCall("targets.scan_preview",args).then((plan)=>{
tgtImpState.plan=plan
tgtImpRenderPreview(pop)
}).catch((err)=>{
tgtImpSetBusy(pop,false,tgtImpState.plan?"Import":"Preview")
tgtImpError(pop,tgtErr(err,"Could not read the scan output."))
})
}
function tgtImpReplan(pop){
clearTimeout(tgtImpState.timer)
tgtImpState.timer=setTimeout(()=>{if(tgtImpState.plan)tgtImpRequest(pop,["","auto",tgtImpState.options,tgtImpState.plan.plan_id,""])},300)
}
function tgtImpRenderPreview(pop){
const plan=tgtImpState.plan
const body=pop.querySelector("#tgtImpBody")
pop.classList.add("tgt-imp-wide")
pop.querySelector("#tgtImpBack").classList.remove("hidden")
const o=tgtImpState.options
const elementBoxes=TGT_IMP_ELEMENTS.map((e)=>`<label class="tgt-check"><input type="checkbox" class="tgt-imp-elopt" value="${e}"${o.elements.indexOf(e)>=0?" checked":""}><span>{${e}}</span></label>`).join("")
const newEls=(plan.new_elements||[]).length?`<div class="tgt-imp-newels">New elements: ${plan.new_elements.map((e)=>"<b>{"+tgtImpEsc(e)+"}</b>").join(", ")}</div>`:""
body.innerHTML=`<div class="tgt-imp-summary"><span class="tgt-imp-format">${tgtImpEsc(plan.format_label||plan.format)}</span><span id="tgtImpSummary">${tgtImpEsc(tgtImpSummaryText(plan,tgtImpState.excluded))}</span></div><div class="tgt-imp-options"><div class="tgt-popover-field"><label for="tgtImpMode">Existing targets</label><select id="tgtImpMode"><option value="merge"${o.mode!=="skip"?" selected":""}>Merge the scan into them</option><option value="skip"${o.mode==="skip"?" selected":""}>Leave them as they are</option></select></div><div class="tgt-popover-field"><label for="tgtImpScope">Scope (IPs or CIDR ranges, optional)</label><input type="text" id="tgtImpScope" value="${tgtImpEsc(o.scope)}" placeholder="192.0.2.0/24, 198.51.100.7" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-field tgt-imp-elopts"><label>Fill these elements</label><div class="tgt-imp-elrow">${elementBoxes}</div></div></div>${newEls}<div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th><input type="checkbox" id="tgtImpAll" aria-label="Import every host" checked></th><th>Host</th><th>Target</th><th>Action</th><th>Elements</th><th>Open services</th><th title="Make it the live target after the import">Live</th></tr></thead><tbody id="tgtImpRows">${tgtImpRowsHtml(plan,tgtImpState.excluded,tgtImpState.live)}</tbody></table></div>`
tgtImpSyncGo(pop)
body.querySelector("#tgtImpMode").addEventListener("change",(e)=>{o.mode=e.target.value;tgtImpReplan(pop)})
body.querySelector("#tgtImpScope").addEventListener("input",(e)=>{o.scope=e.target.value;tgtImpReplan(pop)})
body.querySelectorAll(".tgt-imp-elopt").forEach((box)=>box.addEventListener("change",()=>{o.elements=Array.from(body.querySelectorAll(".tgt-imp-elopt:checked")).map((b)=>b.value);tgtImpReplan(pop)}))
body.querySelector("#tgtImpAll").addEventListener("change",(e)=>{
tgtImpState.excluded=new Set(e.target.checked?[]:plan.rows.map((r)=>r.key))
body.querySelector("#tgtImpRows").innerHTML=tgtImpRowsHtml(plan,tgtImpState.excluded,tgtImpState.live)
tgtImpSyncGo(pop)
})
body.querySelector("#tgtImpRows").addEventListener("change",(e)=>{
const tr=e.target.closest(".tgt-imp-row")
if(!tr)return
const key=tr.dataset.key
if(e.target.classList.contains("tgt-imp-include")){
if(e.target.checked)tgtImpState.excluded.delete(key)
else tgtImpState.excluded.add(key)
tr.classList.toggle("is-off",!e.target.checked)
}else if(e.target.classList.contains("tgt-imp-live"))tgtImpState.live=key
tgtImpSyncGo(pop)
})
}
function tgtImpSyncGo(pop){
const plan=tgtImpState.plan
const count=tgtImpIncluded(plan,tgtImpState.excluded).length
const summary=pop.querySelector("#tgtImpSummary")
if(summary)summary.textContent=tgtImpSummaryText(plan,tgtImpState.excluded)
tgtImpSetBusy(pop,false,count?`Import ${count} target${count===1?"":"s"}`:"Nothing to import")
const go=pop.querySelector("#tgtImpGo")
if(go)go.disabled=!count
}
function tgtImpApply(pop){
if(tgtImpState.busy||!tgtImpState.plan)return
const choices=tgtImpChoices(tgtImpState.plan,tgtImpState.excluded,tgtImpState.options,tgtImpState.live)
if(!choices.include.length)return
tgtImpSetBusy(pop,true,"Importing...")
bridgeCall("targets.scan_apply",[tgtImpState.plan.plan_id,choices]).then((summary)=>{
closeModal(true)
tgtImpState.plan=null
showToast(tgtImpToastText(summary),undefined,{kind:"target",name:(summary.targets||[])[0]||""})
return tgtKeysChanged("import").then(()=>{
tgtSwitchTab("targets")
tgtShowTargetNamed((summary.targets||[])[0])
})
}).catch((err)=>{
tgtImpSetBusy(pop,false,"Import")
tgtImpError(pop,tgtErr(err,"Import failed"))
})
}
function tgtImpHasFiles(e){return !!(e.dataTransfer&&Array.prototype.indexOf.call(e.dataTransfer.types||[],"Files")>=0)}
function tgtImpBindPageDrop(page){
if(!page||page.dataset.scanDrop)return
page.dataset.scanDrop="1"
let depth=0
const active=()=>!document.getElementById("appModalBackdrop")
page.addEventListener("dragenter",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();depth++;page.classList.add("tgt-drop-active")})
page.addEventListener("dragover",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();e.dataTransfer.dropEffect="copy"})
page.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)page.classList.remove("tgt-drop-active")})
page.addEventListener("drop",(e)=>{
depth=0;page.classList.remove("tgt-drop-active")
if(!tgtImpHasFiles(e)||!active())return
e.preventDefault()
const files=e.dataTransfer.files
if(!files||!files.length)return
if(files.length>1)showToast("Importing the first file only - drop one scan at a time.","info")
tgtImpOpen(files[0])
})
}
