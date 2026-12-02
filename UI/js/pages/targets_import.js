let tgtImpState={plan:null,excluded:new Set(),live:"",options:{mode:"merge",elements:["IPv4","IPv6","Host","Ports","Domain","URL"],scope:"",destination:"per_host",target_id:""},busy:false,timer:null}
const tgtImpListState={card:null,plan:null,staged:"",targetId:""}
const TGT_IMP_FORMATS=[["auto","Detect automatically"],["nmap","nmap (normal)"],["nmap_xml","nmap XML (-oX)"],["nmap_grep","nmap grepable (-oG)"],["masscan_list","masscan list (-oL)"],["masscan_json","masscan JSON (-oJ)"],["masscan_xml","masscan XML (-oX)"],["nuclei","nuclei JSONL"],["ffuf","ffuf JSON"]]
const TGT_IMP_ELEMENTS=["IPv4","IPv6","Host","Ports","Domain","URL"]
const TGT_IMP_TEXT_MAX=8*1024*1024
const TGT_IMP_LIST_MAX=5*1024*1024
const TGT_IMP_LIST_KINDS=[["ipv4","IPv4 addresses"],["ipv6","IPv6 addresses"],["cidr","CIDR ranges"],["hostnames","Host names"],["subdomains","Subdomains"],["domains","Domains"],["urls","URLs"],["emails","Email addresses"],["employees_csv","Employees (CSV)"]]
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
return `<tr class="tgt-imp-row${skip?" is-skip":""}${on?"":" is-off"}" data-key="${tgtImpEsc(row.key)}"><td><input type="checkbox" class="tgt-imp-include" aria-label="Import ${tgtImpEsc(row.key)}"${on?" checked":""}${skip?" disabled":""}></td><td>${host}</td><td>${target}</td><td>${action}</td><td class="tgt-imp-els">${changes}</td><td class="tgt-imp-svc">${services||'<span class="tgt-imp-none">-</span>'}</td><td><input type="radio" name="tgtImpLive" class="tgt-imp-live" aria-label="Make ${tgtImpEsc(row.key)} the live profile"${live===row.key?" checked":""}${skip?" disabled":""}></td></tr>`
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
const choices={mode:options.mode==="skip"?"skip":"merge",elements:TGT_IMP_ELEMENTS.filter((e)=>(options.elements||[]).indexOf(e)>=0),scope:String(options.scope||"").trim(),include,live:include.indexOf(live)>=0?live:""}
if(options.destination==="profile"){choices.destination="profile";choices.target_id=String(options.target_id||"")}
return choices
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
function tgtImpIngestSummary(counts){
counts=counts||{}
const parts=[["values_new","new value","new values"],["values_dup","value already there","values already there"],["records_new","new record","new records"],["records_updated","updated record","updated records"],["ports_new","new port","new ports"],["ports_updated","updated port","updated ports"],["invalid","invalid line","invalid lines"]].filter(([key])=>(counts[key]|0)>0).map(([key,one,many])=>counts[key]+" "+(counts[key]===1?one:many))
return parts.length?parts.join(", "):"Nothing new to add"
}
function tgtImpIngestHasChanges(counts){
counts=counts||{}
return ["values_new","records_new","records_updated","ports_new","ports_updated"].some((key)=>(counts[key]|0)>0)
}
function tgtImpIngestRowsHtml(plan){
const rows=((plan&&plan.rows)||[]).slice(0,200).map((row)=>`<tr class="tgt-imp-row"><td>${tgtImpEsc(row.action||row.change||row.kind||"")}</td><td>${tgtImpEsc(row.label||row.path||row.section||row.field||"")}</td><td class="tgt-imp-svc">${tgtImpEsc(row.value!==undefined?row.value:row.display||row.title||"")}</td></tr>`).join("")
const invalid=((plan&&plan.invalid)||[]).slice(0,50).map((row)=>`<tr class="tgt-imp-row is-skip"><td>Invalid</td><td>${tgtImpEsc(row.reason||row.message||row.error||"")}</td><td class="tgt-imp-svc">${tgtImpEsc(row.value!==undefined?row.value:row.line||row.text||"")}</td></tr>`).join("")
return rows+invalid
}
function tgtImpProfileOptions(profiles,selected,emptyLabel){
const sorted=(profiles||[]).filter((profile)=>!profile.archived).slice().sort((first,second)=>String(first.name).localeCompare(String(second.name)))
return `<option value="">${tgtImpEsc(emptyLabel)}</option>`+sorted.map((profile)=>`<option value="${tgtImpEsc(profile.id)}"${String(profile.id)===String(selected||"")?" selected":""}>${tgtImpEsc(profile.name)}</option>`).join("")
}
function tgtImpLooksLikeProfiles(name,head){
const lower=String(name||"").toLowerCase()
const text=String(head||"")
if(lower.endsWith(".json"))return /"format"\s*:\s*"loya-profiles"/.test(text)||(/"values"\s*:\s*\{/.test(text)&&/"name"\s*:/.test(text))
if(!lower.endsWith(".csv"))return false
const header=text.split("\n")[0].toLowerCase().split(",").map((cell)=>cell.trim().replace(/^"|"$/g,""))
return header.includes("name")&&(header.includes("values_json")||header.includes("status"))
}
function tgtImpServicesSection(target){
const html=tgtImpServicesHtml(target&&target.services)
if(!html)return null
const section=document.createElement("section")
section.className="tgt-form-sec tgt-imp-services-sec"
section.innerHTML=html
return section
}
function tgtImpReadB64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const s=String(reader.result||"");resolve(s.slice(s.indexOf(",")+1))};reader.onerror=()=>reject(new Error("Could not read the file."));reader.readAsDataURL(file)})}
function tgtImpProfileName(targetId){const hit=(tgtState.profiles||[]).find((profile)=>String(profile.id)===String(targetId));return hit?hit.name:""}
function tgtImpOpen(file,options){
options=options||{}
tgtImpState.plan=null;tgtImpState.excluded=new Set();tgtImpState.live="";tgtImpState.busy=false
tgtImpState.options.destination=options.destination==="profile"?"profile":"per_host"
tgtImpState.options.target_id=String(options.targetId||"")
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
function tgtImpDestinationHtml(options){
const intoProfile=options.destination==="profile"
return `<div class="tgt-popover-field tgt-imp-dest"><span class="tgt-imp-dest-label">Where the scan goes</span><div class="tgt-imp-dest-row"><label class="tgt-check"><input type="radio" name="tgtImpDest" value="per_host"${intoProfile?"":" checked"}><span>One profile per host</span></label><label class="tgt-check"><input type="radio" name="tgtImpDest" value="profile"${intoProfile?" checked":""}><span>Into one profile</span></label><select id="tgtImpProfile" aria-label="Profile to import into"${intoProfile?"":" disabled"}>${tgtImpProfileOptions(tgtState.profiles,options.target_id,"Choose a profile")}</select></div></div>`
}
function tgtImpRenderInput(pop){
tgtImpState.plan=null
const body=pop.querySelector("#tgtImpBody")
const options=TGT_IMP_FORMATS.map(([value,label])=>`<option value="${value}">${tgtImpEsc(label)}</option>`).join("")
body.innerHTML=`${tgtImpDestinationHtml(tgtImpState.options)}<div class="tgt-imp-drop" id="tgtImpDrop" tabindex="0" role="button" aria-label="Choose or drop a scan file"><i class="icon icon-flow-scan"></i><span><b>Drop a scan file here</b> or click to choose one</span><small>nmap (normal, XML, grepable), masscan (list, JSON, XML), nuclei JSONL, ffuf JSON</small><input type="file" id="tgtImpFile" class="hidden"></div><div class="tgt-popover-field"><label for="tgtImpText">Or paste the output</label><textarea id="tgtImpText" class="tgt-imp-text" spellcheck="false" placeholder="Nmap scan report for 192.0.2.10..."></textarea></div><div class="tgt-popover-field"><label for="tgtImpFormat">Format</label><select id="tgtImpFormat">${options}</select></div>`
pop.querySelector("#tgtImpBack").classList.add("hidden")
tgtImpSetBusy(pop,false,"Preview")
pop.classList.remove("tgt-imp-wide")
const profileSelect=body.querySelector("#tgtImpProfile")
body.querySelectorAll('input[name="tgtImpDest"]').forEach((radio)=>radio.addEventListener("change",()=>{tgtImpState.options.destination=radio.value;profileSelect.disabled=radio.value!=="profile"}))
profileSelect.addEventListener("change",()=>{tgtImpState.options.target_id=profileSelect.value})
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
function tgtImpDestinationReady(pop){
if(tgtImpState.options.destination!=="profile"||tgtImpState.options.target_id)return true
tgtImpError(pop,"Choose the profile the scan goes into.")
return false
}
function tgtImpPreviewFromInput(pop){
const text=(pop.querySelector("#tgtImpText")||{}).value||""
if(!tgtImpDestinationReady(pop))return
if(!text.trim()){tgtImpError(pop,"Paste scan output or choose a file first.");return}
if(text.length>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan output is larger than 8 MB.");return}
tgtImpRequest(pop,[text,tgtImpFormat(pop),tgtImpState.options,"",""])
}
function tgtImpPreviewFile(pop,file){
if(file.size>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan file is larger than 8 MB.");return}
if(!tgtImpDestinationReady(pop))return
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
function tgtImpRenderIngest(pop){
const plan=tgtImpState.plan
const name=tgtImpProfileName(tgtImpState.options.target_id)
pop.querySelector("#tgtImpBody").innerHTML=`<div class="tgt-imp-summary"><span class="tgt-imp-format">${tgtImpEsc(plan.format_label||plan.format||plan.source||"scan")}</span><span>Into ${tgtImpEsc(name||"the profile")}: ${tgtImpEsc(tgtImpIngestSummary(plan.counts))}</span></div><div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th>Change</th><th>Where</th><th>Value</th></tr></thead><tbody>${tgtImpIngestRowsHtml(plan)}</tbody></table></div>`
const ready=tgtImpIngestHasChanges(plan.counts)
tgtImpSetBusy(pop,false,ready?"Import into "+(name||"profile"):"Nothing to import")
pop.querySelector("#tgtImpGo").disabled=!ready
}
function tgtImpRenderPreview(pop){
const plan=tgtImpState.plan
const body=pop.querySelector("#tgtImpBody")
pop.classList.add("tgt-imp-wide")
pop.querySelector("#tgtImpBack").classList.remove("hidden")
if(tgtImpState.options.destination==="profile"){tgtImpRenderIngest(pop);return}
const o=tgtImpState.options
const elementBoxes=TGT_IMP_ELEMENTS.map((e)=>`<label class="tgt-check"><input type="checkbox" class="tgt-imp-elopt" value="${e}"${o.elements.indexOf(e)>=0?" checked":""}><span>{${e}}</span></label>`).join("")
const newEls=(plan.new_elements||[]).length?`<div class="tgt-imp-newels">New elements: ${plan.new_elements.map((e)=>"<b>{"+tgtImpEsc(e)+"}</b>").join(", ")}</div>`:""
body.innerHTML=`<div class="tgt-imp-summary"><span class="tgt-imp-format">${tgtImpEsc(plan.format_label||plan.format)}</span><span id="tgtImpSummary">${tgtImpEsc(tgtImpSummaryText(plan,tgtImpState.excluded))}</span></div><div class="tgt-imp-options"><div class="tgt-popover-field"><label for="tgtImpMode">Existing profiles</label><select id="tgtImpMode"><option value="merge"${o.mode!=="skip"?" selected":""}>Merge the scan into them</option><option value="skip"${o.mode==="skip"?" selected":""}>Leave them as they are</option></select></div><div class="tgt-popover-field"><label for="tgtImpScope">Scope (IPs or CIDR ranges, optional)</label><input type="text" id="tgtImpScope" value="${tgtImpEsc(o.scope)}" placeholder="192.0.2.0/24, 198.51.100.7" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-field tgt-imp-elopts"><label>Fill these elements</label><div class="tgt-imp-elrow">${elementBoxes}</div></div></div>${newEls}<div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th><input type="checkbox" id="tgtImpAll" aria-label="Import every host" checked></th><th>Host</th><th>Profile</th><th>Action</th><th>Elements</th><th>Open services</th><th title="Make it the live profile after the import">Live</th></tr></thead><tbody id="tgtImpRows">${tgtImpRowsHtml(plan,tgtImpState.excluded,tgtImpState.live)}</tbody></table></div>`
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
tgtImpSetBusy(pop,false,count?`Import ${count} profile${count===1?"":"s"}`:"Nothing to import")
const go=pop.querySelector("#tgtImpGo")
if(go)go.disabled=!count
}
function tgtImpApply(pop){
if(tgtImpState.busy||!tgtImpState.plan)return
const intoProfile=tgtImpState.options.destination==="profile"
const choices=tgtImpChoices(tgtImpState.plan,tgtImpState.excluded,tgtImpState.options,tgtImpState.live)
if(!intoProfile&&!choices.include.length)return
tgtImpSetBusy(pop,true,"Importing...")
bridgeCall("targets.scan_apply",[tgtImpState.plan.plan_id,choices]).then((summary)=>{
closeModal(true)
tgtImpState.plan=null
summary=summary||{}
if(intoProfile){
const targetId=choices.target_id
showToast("Scan imported into "+(tgtImpProfileName(targetId)||"the profile")+": "+tgtImpIngestSummary(summary.counts||summary),undefined,{kind:"target",id:targetId,name:tgtImpProfileName(targetId)})
return tgtKeysChanged("import").then(()=>{tgtSwitchTab("targets");profilesShowTarget(targetId)})
}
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
function tgtImpListBodyHtml(targetId){
const kinds=TGT_IMP_LIST_KINDS.map(([value,label])=>`<option value="${value}">${tgtImpEsc(label)}</option>`).join("")
return `<div class="tgt-imp-list"><div class="tgt-imp-list-grid"><div class="tgt-popover-field"><label for="tgtImpListProfile">Profile</label><select id="tgtImpListProfile">${tgtImpProfileOptions(tgtState.profiles,targetId,"Choose a profile")}</select></div><div class="tgt-popover-field"><label for="tgtImpListKind">What the list holds</label><select id="tgtImpListKind">${kinds}</select></div></div><div class="tgt-imp-drop" id="tgtImpListDrop" tabindex="0" role="button" aria-label="Choose or drop a text or CSV file"><i class="icon icon-file"></i><span><b>Drop a .txt, .lst or .csv file</b> or click to choose one</span><small id="tgtImpListFileName">Up to 5 MB. A CSV file uses its first column.</small><input type="file" id="tgtImpListFile" class="hidden" accept=".txt,.lst,.csv"></div><div class="tgt-popover-field"><label for="tgtImpListText">Or paste the values, one per line</label><textarea id="tgtImpListText" class="tgt-imp-text" spellcheck="false"></textarea></div><div class="tgt-hint hidden" id="tgtImpListCsvHint">Header row: full_name, work_email, job_title, department, phone. Departments are matched by name or created.</div><div class="tgt-imp-list-preview hidden" id="tgtImpListPreview"></div><div class="tgt-popover-error hidden" id="tgtImpListError" role="alert"></div></div>`
}
function tgtImpListError(message){
const line=tgtImpListState.card&&tgtImpListState.card.body.querySelector("#tgtImpListError")
if(!line)return
line.textContent=message||""
line.classList.toggle("hidden",!message)
}
function tgtImpListReset(){
tgtImpListState.plan=null
if(!tgtImpListState.card)return
tgtImpListState.card.body.querySelector("#tgtImpListPreview").classList.add("hidden")
tgtImpListState.card.setAction("go",{label:"Preview",disabled:false})
}
function tgtImpListStageFile(file){
if(!file)return
if(file.size>TGT_IMP_LIST_MAX){tgtImpListError("The file is larger than 5 MB.");return}
const card=tgtImpListState.card
card.setBusy(true)
tgtImpReadB64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>{
card.setBusy(false)
tgtImpListState.staged=upload.path
card.body.querySelector("#tgtImpListFileName").textContent=file.name
if(/\.csv$/i.test(file.name)&&/employee|staff|people/i.test(file.name))card.body.querySelector("#tgtImpListKind").value="employees_csv"
tgtImpListReset()
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Could not read the file."))})
}
function tgtImpListPreview(){
const card=tgtImpListState.card
const body=card.body
const targetId=body.querySelector("#tgtImpListProfile").value
const text=body.querySelector("#tgtImpListText").value
if(!targetId){tgtImpListError("Choose the profile the list goes into.");return}
if(!tgtImpListState.staged&&!text.trim()){tgtImpListError("Paste the values or choose a file first.");return}
tgtImpListError("")
card.setBusy(true)
bridgeCall("profiles.list_import_preview",[targetId,body.querySelector("#tgtImpListKind").value,tgtImpListState.staged?"":text,tgtImpListState.staged]).then((plan)=>{
card.setBusy(false)
tgtImpListState.plan=plan
tgtImpListState.targetId=targetId
const preview=body.querySelector("#tgtImpListPreview")
preview.innerHTML=`<div class="tgt-imp-summary">${tgtImpEsc(tgtImpIngestSummary(plan&&plan.counts))}</div><div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th>Change</th><th>Where</th><th>Value</th></tr></thead><tbody>${tgtImpIngestRowsHtml(plan)}</tbody></table></div>`
preview.classList.remove("hidden")
const ready=tgtImpIngestHasChanges(plan&&plan.counts)
card.setAction("go",{label:ready?"Add to profile":"Nothing to add",disabled:!ready})
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Could not read the list."))})
}
function tgtImpListApply(){
const card=tgtImpListState.card
const targetId=tgtImpListState.targetId
card.setBusy(true)
bridgeCall("profiles.ingest_apply",[tgtImpListState.plan.plan_id,null]).then((summary)=>{
card.close("action")
showToast("List imported into "+(tgtImpProfileName(targetId)||"the profile")+": "+tgtImpIngestSummary((summary&&summary.counts)||summary),undefined,{kind:"target",id:targetId,name:tgtImpProfileName(targetId)})
return tgtKeysChanged("import").then(()=>{tgtSwitchTab("profiles");profilesShowTarget(targetId)})
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Import failed"))})
}
function tgtImpOpenList(targetId,file){
tgtImpListState.plan=null
tgtImpListState.staged=""
const card=tgtImpListState.card=LoyaProfileCard.open({title:"Import a list",icon:"list",subtitle:"Addresses, domains, URLs, emails or employees",size:"md",className:"tgt-imp-list-card",body:tgtImpListBodyHtml(targetId),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"go",label:"Preview",kind:"primary"}],initialFocus:targetId?"#tgtImpListKind":"#tgtImpListProfile",onAction:(id,openCard)=>{if(id==="cancel")openCard.close("action");else if(tgtImpListState.plan)tgtImpListApply();else tgtImpListPreview()},onClose:()=>{tgtImpListState.card=null;tgtImpListState.plan=null}})
const body=card.body
const kind=body.querySelector("#tgtImpListKind")
const syncKind=()=>{body.querySelector("#tgtImpListCsvHint").classList.toggle("hidden",kind.value!=="employees_csv");tgtImpListReset()}
kind.addEventListener("change",syncKind)
body.querySelector("#tgtImpListProfile").addEventListener("change",tgtImpListReset)
body.querySelector("#tgtImpListText").addEventListener("input",tgtImpListReset)
const drop=body.querySelector("#tgtImpListDrop"),input=body.querySelector("#tgtImpListFile")
drop.addEventListener("click",()=>{input.value="";input.click()})
drop.addEventListener("keydown",(e)=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();input.value="";input.click()}})
input.addEventListener("change",()=>tgtImpListStageFile(input.files&&input.files[0]))
drop.addEventListener("dragover",(e)=>{e.preventDefault();drop.classList.add("drag-over")})
drop.addEventListener("dragleave",()=>drop.classList.remove("drag-over"))
drop.addEventListener("drop",(e)=>{e.preventDefault();e.stopPropagation();drop.classList.remove("drag-over");const files=e.dataTransfer&&e.dataTransfer.files;tgtImpListStageFile(files&&files[0])})
if(file)tgtImpListStageFile(file)
return card
}
function tgtImpReadHead(file){return new Promise((resolve)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||""));reader.onerror=()=>resolve("");reader.readAsText(file.slice(0,65536))})}
function tgtImpRouteFile(file){
const lower=String(file.name||"").toLowerCase()
if(!lower.endsWith(".json")&&!lower.endsWith(".csv"))return Promise.resolve(tgtImpOpen(file))
return tgtImpReadHead(file).then((head)=>{
if(tgtImpLooksLikeProfiles(file.name,head))return profilesOpenImport(file)
if(lower.endsWith(".csv"))return tgtImpOpenList("",file)
return tgtImpOpen(file)
})
}
function tgtImpHasFiles(e){return !!(e.dataTransfer&&Array.prototype.indexOf.call(e.dataTransfer.types||[],"Files")>=0)}
function tgtImpBindPageDrop(page){
if(!page||page.dataset.scanDrop)return
page.dataset.scanDrop="1"
let depth=0
const active=()=>!document.getElementById("appModalBackdrop")&&!(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())
page.addEventListener("dragenter",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();depth++;page.classList.add("tgt-drop-active")})
page.addEventListener("dragover",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();e.dataTransfer.dropEffect="copy"})
page.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)page.classList.remove("tgt-drop-active")})
page.addEventListener("drop",(e)=>{
depth=0;page.classList.remove("tgt-drop-active")
if(!tgtImpHasFiles(e)||!active())return
e.preventDefault()
const files=e.dataTransfer.files
if(!files||!files.length)return
if(files.length>1)showToast("Importing the first file only. Drop one file at a time.","info")
tgtImpRouteFile(files[0])
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={tgtImpActionLabel,tgtImpIncluded,tgtImpRowsHtml,tgtImpSummaryText,tgtImpChoices,tgtImpToastText,tgtImpServicesHtml,tgtImpIngestSummary,tgtImpIngestHasChanges,tgtImpIngestRowsHtml,tgtImpProfileOptions,tgtImpLooksLikeProfiles,TGT_IMP_ELEMENTS,TGT_IMP_LIST_KINDS}
