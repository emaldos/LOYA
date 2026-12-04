const PROFILES_IMPORT_MAX_BYTES=32*1024*1024
const PROFILES_IMPORT_COUNT_PARTS=[["sections","section filled","sections filled"],["values","value","values"],["hosts","host","hosts"],["ports","port","ports"],["employees","employee","employees"]]
const PROFILES_IMPORT_DECISIONS=[["Merge","Merge into it"],["Replace","Replace it"],["Copy","Keep both (copy)"],["Skip","Skip"]]
function profilesTransferEscape(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function profilesExportWhatText(targetIds,names,total){
const count=(targetIds||[]).length
if(!count)return "All "+total+" profile"+(total===1?"":"s")+" of this workspace"
if(count===1)return String((names||[])[0]||"1 profile")
return count+" profiles"
}
function profilesImportName(value){
if(value&&typeof value==="object")return String(value.name||value.id||"")
return String(value===undefined||value===null?"":value)
}
function profilesImportCountsText(counts){
const parts=PROFILES_IMPORT_COUNT_PARTS.filter(([key])=>counts&&typeof counts[key]==="number"&&counts[key]>0).map(([key,one,many])=>counts[key]+" "+(counts[key]===1?one:many))
return parts.join(", ")||"empty"
}
function profilesImportMatchText(dup){
const existing=dup&&dup.existing&&typeof dup.existing==="object"?dup.existing:{}
const counts=existing.counts?profilesImportCountsText(existing.counts):""
return "Matches \""+profilesImportName(dup&&dup.existing)+"\" by "+(dup&&dup.match==="id"?"id":"name")+(counts?", which has "+counts:"")+(existing.archived?" (archived)":"")
}
function profilesImportKeptText(result){
const names=((result&&result.secrets_kept)||[]).map((name)=>String(name===undefined||name===null?"":name)).filter(Boolean)
return names.length?"Kept the secret values of: "+names.join(", "):""
}
function profilesExportOptions(format,includeElements,includeSecrets,pin){return {include_secret_values:!!includeSecrets,include_element_config:format!=="csv"&&!!includeElements,format:format==="csv"?"csv":"json",pin:pin||null}}
function profilesImportDecisions(plan,choices){
const decisions={}
;((plan&&plan.dups)||[]).forEach((dup)=>{
const picked=choices&&choices[dup.index]
decisions[dup.index]=PROFILES_IMPORT_DECISIONS.some(([value])=>value===picked)?picked:"Merge"
})
return decisions
}
function profilesImportResultText(result){
result=result||{}
const parts=[["added","added"],["merged","merged"],["replaced","replaced"],["copied","copied"],["skipped","skipped"]].filter(([key])=>(result[key]|0)>0).map(([key,word])=>result[key]+" "+word)
return parts.length?parts.join(", "):"Nothing changed"
}
function profilesImportCount(plan,decisions){
const news=((plan&&plan.new)||[]).length
const dups=Object.keys(decisions||{}).filter((index)=>decisions[index]!=="Skip").length
return news+dups
}
function profilesExportBodyHtml(what,encrypted){
return `<div class="pf-io"><div class="pf-io-row"><span class="pf-io-label">What</span><div class="pf-io-value"><b class="pf-io-what">${profilesTransferEscape(what)}</b><small>Loot, live status and archive state stay on this install.</small></div></div><div class="pf-io-row"><span class="pf-io-label">Format</span><div class="pf-io-value" role="radiogroup" aria-label="Format"><label class="pf-io-choice"><input type="radio" name="pfExportFormat" value="json" checked><span><b>LOYA profiles file (.json)</b><small>Can be imported again, with sources and history.</small></span></label><label class="pf-io-choice"><input type="radio" name="pfExportFormat" value="csv"><span><b>Summary table (.csv)</b><small>One row per profile with its element values. It cannot be imported as profiles.</small></span></label></div></div><div class="pf-io-row"><span class="pf-io-label">Include</span><div class="pf-io-value"><label class="tgt-check"><input type="checkbox" id="pfExportElements" checked><span>Element settings (choices, multiple values, fields they read)</span></label></div></div><div class="pf-io-row"><span class="pf-io-label">Secrets</span><div class="pf-io-value"><label class="tgt-check"><input type="checkbox" id="pfExportSecrets"><span>Include secret values</span></label><small>Off by default. Works for the .json file and the .csv table.</small><div class="pf-io-warn hidden" id="pfExportSecretsWarn" role="note"><i class="icon icon-warning"></i><span>Passwords, hashes, tokens and every other secret value are written in clear text. Anyone who gets the file can read them.</span></div></div></div><div class="pf-io-row${encrypted?"":" hidden"}" id="pfExportPinRow"><label class="pf-io-label" for="pfExportPin">Password</label><div class="pf-io-value tgt-popover-field"><input type="password" id="pfExportPin" autocomplete="off"><small>Encryption at rest is on, so a plain file needs your password.</small></div></div><div class="tgt-popover-error hidden" id="pfExportError" role="alert"></div></div>`
}
function profilesOpenExport(targetIds){
const ids=(targetIds||[]).filter(Boolean).map(String)
const total=tgtState.profiles.length
if(!total){showToast("There are no profiles to export","error");return Promise.resolve(null)}
const names=ids.map((targetId)=>{const hit=profilesFind(targetId);return hit?hit.name:targetId})
return bridgeCall("security.status").then((status)=>!!(status&&status.enc_enabled),()=>false).then((encrypted)=>{
const card=LoyaProfileCard.open({title:ids.length===1?"Export profile":"Export profiles",icon:"upload",size:"md",className:"pf-io-card",body:profilesExportBodyHtml(profilesExportWhatText(ids,names,total),encrypted),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"export",label:"Export",kind:"primary"}],onAction:(id,openCard)=>{if(id==="export")run();else openCard.close("action")}})
const root=card.body
const errorLine=root.querySelector("#pfExportError")
const secrets=root.querySelector("#pfExportSecrets")
const elements=root.querySelector("#pfExportElements")
const format=()=>{const picked=root.querySelector('input[name="pfExportFormat"]:checked');return picked?picked.value:"json"}
const showError=(message)=>{errorLine.textContent=message||"";errorLine.classList.toggle("hidden",!message)}
secrets.addEventListener("change",()=>root.querySelector("#pfExportSecretsWarn").classList.toggle("hidden",!secrets.checked))
root.querySelectorAll('input[name="pfExportFormat"]').forEach((radio)=>radio.addEventListener("change",()=>{elements.disabled=format()==="csv"}))
const run=()=>{
const pin=encrypted?root.querySelector("#pfExportPin").value:""
if(encrypted&&!pin){showError("Type your password to write the file.");root.querySelector("#pfExportPin").focus();return}
showError("")
card.setBusy(true)
bridgeCall("profiles.export",[ids,profilesExportOptions(format(),elements.checked,secrets.checked,pin)]).then((result)=>{
card.setBusy(false)
if(!result)return
card.close("action")
showToast("Exported "+result.count+" profile"+(result.count===1?"":"s")+" to "+result.path)
}).catch((err)=>{card.setBusy(false);showError(tgtErr(err,"Export failed"))})
}
return card
})
}
const profilesImportState={card:null,plan:null,choices:{},step:1,fileName:""}
function profilesImportStepsHtml(step){return `<ol class="pf-io-steps">${["File","Review","Done"].map((label,index)=>`<li class="${index+1===step?"is-on":index+1<step?"is-done":""}">${index+1} ${label}</li>`).join("")}</ol>`}
function profilesImportFileHtml(){return `${profilesImportStepsHtml(1)}<div class="tgt-imp-drop pf-io-drop" id="pfImportDrop" tabindex="0" role="button" aria-label="Choose or drop a profiles file"><i class="icon icon-download"></i><span><b>Drop a profiles file here</b> or click to choose one</span><small>LOYA profiles (.json), older targets exports (.json or .csv)</small><input type="file" id="pfImportFile" class="hidden" accept=".json,.csv"></div><button type="button" class="tgt-link" id="pfImportDialog">Use the system file dialog</button><div class="tgt-popover-error hidden" id="pfImportError" role="alert"></div>`}
function profilesImportReviewHtml(plan,choices){
const kindTag=(kind)=>kind?`<span class="pf-kind-tag">${profilesTransferEscape(profilesKindLabel(kind,tgtState.catalog))}</span>`:""
const news=(plan.new||[]).map((entry)=>`<li class="pf-io-item"><span class="pf-io-item-name">${profilesTransferEscape(entry.name)}</span>${kindTag(entry.kind)}<span class="pf-io-item-info"><span class="pf-io-item-meta">${profilesTransferEscape(profilesImportCountsText(entry.counts))}</span><span class="pf-io-item-match">No match in this workspace</span></span><span class="pf-io-item-action">Create new</span></li>`).join("")
const dups=(plan.dups||[]).map((dup)=>{
const existing=profilesImportName(dup.existing)
const options=PROFILES_IMPORT_DECISIONS.map(([value,label])=>`<option value="${value}"${choices[dup.index]===value?" selected":""}>${label}</option>`).join("")
const incoming=dup.incoming&&typeof dup.incoming==="object"?dup.incoming:{}
return `<li class="pf-io-item"><span class="pf-io-item-name">${profilesTransferEscape(profilesImportName(dup.incoming))}</span>${kindTag(incoming.kind)}<span class="pf-io-item-info"><span class="pf-io-item-meta">${profilesTransferEscape(profilesImportCountsText(incoming.counts))}</span><span class="pf-io-item-match is-dup">${profilesTransferEscape(profilesImportMatchText(dup))}</span></span><select class="pf-io-decision" data-dup-index="${profilesTransferEscape(dup.index)}" aria-label="What to do with ${profilesTransferEscape(existing)}">${options}</select></li>`
}).join("")
const elements=plan.elements||{}
const elementLine=((elements.new||[]).length||(elements.changed||[]).length)?`<div class="pf-io-note">Elements: ${(elements.new||[]).length} new, ${(elements.changed||[]).length} with new choices.</div>`:""
const warnings=(plan.warnings||[]).map((warning)=>`<li><i class="icon icon-warning"></i><span>${profilesTransferEscape(warning)}</span></li>`).join("")
return `${profilesImportStepsHtml(2)}<div class="pf-io-file">${profilesTransferEscape(profilesImportState.fileName||"Profiles file")}<span>${profilesTransferEscape(plan.format||"")}${plan.version?" v"+profilesTransferEscape(plan.version):""}</span></div>${news?`<div class="pf-io-group-title">New profiles</div><ul class="pf-io-list">${news}</ul>`:""}${dups?`<div class="pf-io-group-title">Already in this workspace</div><ul class="pf-io-list">${dups}</ul>`:""}${!news&&!dups?'<div class="pf-io-note">The file holds no profiles.</div>':""}${elementLine}${warnings?`<ul class="pf-io-warnings">${warnings}</ul>`:""}<div class="tgt-popover-error hidden" id="pfImportError" role="alert"></div>`
}
function profilesImportError(message){
const line=profilesImportState.card&&profilesImportState.card.body.querySelector("#pfImportError")
if(!line)return
line.textContent=message||""
line.classList.toggle("hidden",!message)
}
function profilesImportPreview(stagedPath){
const card=profilesImportState.card
card.setBusy(true)
profilesImportError("")
return bridgeCall("profiles.import_preview",[stagedPath||""]).then((plan)=>{
card.setBusy(false)
if(!plan)return
profilesImportState.plan=plan
profilesImportState.choices={}
;(plan.dups||[]).forEach((dup)=>{profilesImportState.choices[dup.index]="Merge"})
profilesImportRenderReview()
}).catch((err)=>{card.setBusy(false);profilesImportError(tgtErr(err,"This is not a profiles file LOYA can read."))})
}
function profilesImportFile(file){
if(!file)return
if(file.size>PROFILES_IMPORT_MAX_BYTES){profilesImportError("The file is larger than 32 MB.");return}
profilesImportState.fileName=file.name
profilesImportState.card.setBusy(true)
tgtImpReadB64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>profilesImportPreview(upload.path)).catch((err)=>{profilesImportState.card.setBusy(false);profilesImportError(tgtErr(err,"Could not read the file."))})
}
function profilesImportRenderFile(){
const card=profilesImportState.card
profilesImportState.step=1
profilesImportState.plan=null
card.body.innerHTML=profilesImportFileHtml()
card.setAction("back",{disabled:true})
card.setAction("next",{label:"Next",disabled:true})
const drop=card.body.querySelector("#pfImportDrop")
const input=card.body.querySelector("#pfImportFile")
const choose=()=>{input.value="";input.click()}
drop.addEventListener("click",choose)
drop.addEventListener("keydown",(event)=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();choose()}})
input.addEventListener("change",()=>profilesImportFile(input.files&&input.files[0]))
drop.addEventListener("dragover",(event)=>{event.preventDefault();drop.classList.add("drag-over")})
drop.addEventListener("dragleave",()=>drop.classList.remove("drag-over"))
drop.addEventListener("drop",(event)=>{event.preventDefault();event.stopPropagation();drop.classList.remove("drag-over");loyaDroppedFiles(event).then((files)=>profilesImportFile(files[0])).catch((err)=>showToast(err&&err.message?err.message:"Could not read the dropped file.","error"))})
card.body.querySelector("#pfImportDialog").addEventListener("click",()=>{profilesImportState.fileName="";profilesImportPreview("")})
}
function profilesImportRenderReview(){
const card=profilesImportState.card
const plan=profilesImportState.plan
profilesImportState.step=2
card.body.innerHTML=profilesImportReviewHtml(plan,profilesImportState.choices)
card.body.querySelectorAll(".pf-io-decision").forEach((select)=>select.addEventListener("change",()=>{profilesImportState.choices[select.dataset.dupIndex]=select.value;profilesImportSyncNext()}))
card.setAction("back",{disabled:false})
profilesImportSyncNext()
}
function profilesImportSyncNext(){
const count=profilesImportCount(profilesImportState.plan,profilesImportDecisions(profilesImportState.plan,profilesImportState.choices))
profilesImportState.card.setAction("next",{label:count?"Import "+count+" profile"+(count===1?"":"s"):"Nothing to import",disabled:!count})
}
function profilesImportApply(){
const card=profilesImportState.card
const plan=profilesImportState.plan
const decisions=profilesImportDecisions(plan,profilesImportState.choices)
const replaced=Object.keys(decisions).filter((index)=>decisions[index]==="Replace").length
const ask=replaced?appConfirm(`Replace ${replaced} profile${replaced===1?"":"s"}? The current version of each goes to the Recycle Bin first.`,{okLabel:"Replace",danger:true}):Promise.resolve(true)
return ask.then((yes)=>{
if(!yes)return
card.setBusy(true)
return bridgeCall("profiles.import_apply",[plan.plan_id,decisions]).then((result)=>{
card.setBusy(false)
profilesImportState.step=3
const kept=profilesImportKeptText(result)
card.body.innerHTML=`${profilesImportStepsHtml(3)}<div class="pf-io-done"><i class="icon icon-check"></i><b>${profilesTransferEscape(profilesImportResultText(result))}</b>${kept?`<span class="pf-io-kept"><i class="icon icon-key"></i><span>${profilesTransferEscape(kept)}</span></span>`:""}<small>Imported values carry the Import source.</small></div>`
card.setAction("back",{disabled:true,hidden:true})
card.setAction("cancel",{disabled:true,hidden:true})
card.setAction("next",{label:"Done",disabled:false})
showToast("Profiles imported: "+profilesImportResultText(result))
return tgtKeysChanged("import")
}).catch((err)=>{card.setBusy(false);profilesImportError(tgtErr(err,"Import failed"))})
})
}
function profilesOpenImport(file){
profilesImportState.choices={}
profilesImportState.fileName=""
return profilesLoadCatalog().then(()=>{
profilesImportState.card=LoyaProfileCard.open({title:"Import profiles",icon:"download",size:"lg",className:"pf-io-card pf-io-import",body:"",actions:[{id:"back",label:"Back",kind:"ghost",disabled:true},{id:"cancel",label:"Cancel",kind:"ghost"},{id:"next",label:"Next",kind:"primary",disabled:true}],onAction:(id,card)=>{
if(id==="cancel")card.close("action")
else if(id==="back")profilesImportRenderFile()
else if(profilesImportState.step===2)profilesImportApply()
else if(profilesImportState.step===3)card.close("action")
},onClose:()=>{profilesImportState.card=null;profilesImportState.plan=null}})
profilesImportRenderFile()
if(file)profilesImportFile(file)
return profilesImportState.card
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={profilesExportWhatText,profilesExportOptions,profilesExportBodyHtml,profilesImportName,profilesImportCountsText,profilesImportMatchText,profilesImportKeptText,profilesImportDecisions,profilesImportResultText,profilesImportCount,PROFILES_IMPORT_DECISIONS}
