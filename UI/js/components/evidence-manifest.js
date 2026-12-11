const LoyaEvidenceManifest=(()=>{
const BRIDGE="manifest"
const UNMASKED_HINT="Writes every listed capture and screenshot into an evidence folder so the client can re-hash them. The captures are stored text, not masked: leave this off when they may hold credentials."
const ROTATE_TEXT="Make a new signing key?"
const ROTATE_BODY="The current private key is destroyed and new manifests are signed with a new key. Manifests you already delivered still verify: the old public key stays listed. Give your clients the new fingerprint."
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(label,className){
const node=el("button","evm-button"+(className?" "+className:""),label)
node.type="button"
return node
}
function call(name,args){return bridgeCall(BRIDGE+"."+name,args||[])}
function available(){return typeof bridgeResolve!=="function"||!!bridgeResolve(BRIDGE+".key_status")}
function toast(text,type){if(typeof showToast==="function")showToast(String(text||""),type)}
function errorText(error,fallback){return error&&error.message?String(error.message):(typeof error==="string"&&error?error:fallback)}
function plural(count,one,many){return count+" "+(count===1?one:(many||one+"s"))}
function sizeText(bytes){
const value=Number(bytes)||0
if(value<1024)return value+" B"
if(value<1024*1024)return (value/1024).toFixed(1)+" KB"
return (value/1024/1024).toFixed(1)+" MB"
}
function scopeOf(options){
options=options||{}
const scope={}
if(options.reportId!==undefined&&options.reportId!==null&&options.reportId!=="")scope.report_id=options.reportId
else if(options.projectUid)scope.project_uid=String(options.projectUid)
return scope
}
function countLines(counts){
counts=counts||{}
const lines=[plural(Number(counts.evidence)||0,"evidence item")+" will be listed with its SHA-256 seal."]
if(counts.changed)lines.push(plural(counts.changed,"item")+" no longer match the seal made at capture. The manifest says so.")
if(counts.withheld)lines.push(plural(counts.withheld,"item")+" marked secret: withheld, counted only.")
if(counts.recording_in_progress)lines.push(plural(counts.recording_in_progress,"recording")+" still running: left out. Stop it first to include it.")
if(counts.not_found)lines.push(plural(counts.not_found,"linked item")+" could not be found and is left out.")
return lines
}
function keyLine(key){
if(!key||!key.active)return "No signing key yet. One is made with the first manifest and kept in the OS keyring or the encrypted database."
if(key.active.lost)return "The private key of "+key.active.fingerprint_text+" is missing on this computer. Nothing can be signed until you move the data folder back or make a new key in Settings."
return "Signed with key "+key.active.fingerprint_text+" ("+key.active.store_label+")."
}
function keyWarnings(key){return key&&Array.isArray(key.warnings)?key.warnings.map(String):[]}
function copyText(text){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text)
return Promise.reject(new Error("The clipboard is not available."))
}
function open(options){
const scope=scopeOf(options)
if(!scope.report_id&&!scope.project_uid){toast("Open a report or a project first.","error");return null}
if(!available()){toast("The evidence manifest is not available in this build.","error");return null}
const before=document.activeElement
const overlay=el("div","evm-overlay")
const box=el("div","evm-dialog glass-panel")
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-label","Export evidence manifest")
const title=el("div","evm-title","Export evidence manifest")
const subtitle=el("div","evm-muted",options&&options.title?String(options.title):"")
const intro=el("p","evm-text","A signed list of every evidence item and the report files you choose, each with its SHA-256 hash. Your client checks the signature with your public key and sees that nothing was changed.")
const counts=el("div","evm-counts","Reading the evidence...")
const filesLabel=el("div","evm-label","Report files to include")
const filesList=el("div","evm-files")
const addFiles=button("Add report files...")
const evidenceWrap=el("label","evm-check")
const evidenceInput=el("input")
evidenceInput.type="checkbox"
const evidenceText=el("span","evm-check-text")
evidenceText.append(el("span","evm-check-label","Also write the evidence files"),el("span","evm-muted",UNMASKED_HINT))
evidenceWrap.append(evidenceInput,evidenceText)
const keyInfo=el("div","evm-muted","")
const status=el("div","evm-status","")
status.setAttribute("role","status")
const actions=el("div","evm-actions")
const close=button("Close")
const run=button("Export...","evm-primary")
run.disabled=true
actions.append(close,run)
box.append(title,subtitle,intro,counts,filesLabel,filesList,addFiles,evidenceWrap,keyInfo,status,actions)
overlay.append(box)
document.body.append(overlay)
const state={files:[],busy:false,ready:false}
function renderFiles(){
filesList.textContent=""
if(!state.files.length){filesList.append(el("div","evm-muted","No files chosen. Export the report first, then add the PDF or other files you deliver."));return}
state.files.forEach((file)=>{
const row=el("div","evm-file")
const remove=button("Remove","evm-link")
remove.addEventListener("click",()=>{state.files=state.files.filter((item)=>item.path!==file.path);renderFiles()})
row.append(el("span","evm-file-name",file.name),el("span","evm-muted",sizeText(file.size)),remove)
filesList.append(row)
})
}
function sync(){
run.disabled=state.busy||!state.ready
addFiles.disabled=state.busy
evidenceInput.disabled=state.busy
}
function done(){
document.removeEventListener("keydown",onKey,true)
overlay.remove()
try{if(before&&typeof before.focus==="function"&&document.contains(before))before.focus()}catch(_){}
}
function onKey(event){
if(event.key!=="Escape"||state.busy||document.querySelector(".confirm-overlay"))return
event.preventDefault()
event.stopPropagation()
done()
}
function showResult(result){
status.textContent=""
status.className="evm-status evm-ok"
status.append(el("div","",plural(result.counts.evidence,"evidence item")+" and "+plural(result.counts.files,"file")+" signed. Saved to:"))
status.append(el("div","evm-path",result.folder))
const copyPath=button("Copy path","evm-link")
copyPath.addEventListener("click",()=>copyText(result.folder).then(()=>toast("Copied","success")).catch((error)=>toast(errorText(error,"Copy failed"),"error")))
const copyFingerprint=button("Copy key fingerprint","evm-link")
copyFingerprint.addEventListener("click",()=>copyText(result.fingerprint).then(()=>toast("Copied","success")).catch((error)=>toast(errorText(error,"Copy failed"),"error")))
const links=el("div","evm-links")
links.append(copyPath,copyFingerprint)
status.append(links)
status.append(el("div","","Give the client the key fingerprint over another channel: "+result.fingerprint_text))
;(result.warnings||[]).forEach((warning)=>status.append(el("div","evm-warn",warning)))
}
close.addEventListener("click",()=>{if(!state.busy)done()})
overlay.addEventListener("mousedown",(event)=>{if(event.target===overlay&&!state.busy)done()})
document.addEventListener("keydown",onKey,true)
addFiles.addEventListener("click",()=>{
state.busy=true;sync()
call("pick_files",[]).then((picked)=>{
;(Array.isArray(picked)?picked:[]).forEach((file)=>{if(file&&file.path&&!state.files.some((item)=>item.path===file.path))state.files.push(file)})
renderFiles()
}).catch((error)=>toast(errorText(error,"The files could not be chosen."),"error")).then(()=>{state.busy=false;sync()})
})
run.addEventListener("click",()=>{
if(state.busy||!state.ready)return
state.busy=true;sync()
status.className="evm-status"
status.textContent="Choose the folder for the manifest..."
call("export",[scope,state.files.map((file)=>file.path),{include_evidence_files:evidenceInput.checked}]).then((result)=>{
if(!result||!result.folder){status.textContent="Export cancelled.";return}
showResult(result)
toast("Evidence manifest exported","success")
}).catch((error)=>{status.className="evm-status evm-error";status.textContent=errorText(error,"The manifest could not be exported.")}).then(()=>{state.busy=false;sync()})
})
renderFiles()
call("preview",[scope]).then((preview)=>{
counts.textContent=""
countLines(preview.counts).forEach((line)=>counts.append(el("div","",line)))
keyInfo.textContent=keyLine(preview.key)
keyWarnings(preview.key).forEach((warning)=>keyInfo.append(el("div","evm-warn",warning)))
state.ready=!(preview.key&&preview.key.active&&preview.key.active.lost)
sync()
}).catch((error)=>{counts.className="evm-counts evm-error";counts.textContent=errorText(error,"The evidence could not be read.")})
try{close.focus()}catch(_){}
return {close:done}
}
function mountSettings(container){
const card=el("div","evm-card")
const intro=el("p","evm-text","Evidence manifests are signed with an Ed25519 key that belongs to this install. The private key stays in the OS keyring or the encrypted database and is never shown or exported. Clients verify with the public key and its fingerprint.")
const rows=el("dl","evm-rows")
const warnings=el("div","evm-warnings")
const actions=el("div","evm-actions evm-actions-left")
const exportKey=button("Export public key...")
const copy=button("Copy fingerprint")
const rotate=button("Rotate key...","evm-danger")
actions.append(exportKey,copy,rotate)
const retiredTitle=el("div","evm-label","Earlier keys")
const retired=el("div","evm-retired")
card.append(intro,rows,warnings,actions,retiredTitle,retired)
container.append(card)
let current=null
let alive=true
function row(label,value){
const line=el("div","evm-row")
line.append(el("dt","",label),el("dd","",value))
rows.append(line)
}
function saveKey(keyId){
return call("export_public_key",keyId?[keyId]:[]).then((path)=>{if(path)toast("Public key saved to "+path,"success")}).catch((error)=>toast(errorText(error,"The public key could not be saved."),"error"))
}
function render(status){
if(!alive)return
current=status&&status.active?status.active:null
rows.textContent=""
if(current){
row("Fingerprint",current.fingerprint_text)
row("Algorithm",status.algorithm||"Ed25519")
row("Private key kept in",current.lost?"Missing on this computer":(current.store_label||current.store))
row("Created",current.created_at)
}else row("Signing key","Not made yet. It is made with the first manifest you export.")
warnings.textContent=""
;(status&&status.warnings||[]).forEach((warning)=>warnings.append(el("div","evm-warn",warning)))
exportKey.disabled=!current
copy.disabled=!current
rotate.textContent=current?(current.lost?"Make a new key...":"Rotate key..."):"Make the key now"
retired.textContent=""
const list=status&&Array.isArray(status.retired)?status.retired:[]
retiredTitle.classList.toggle("hidden",!list.length)
list.forEach((key)=>{
const line=el("div","evm-retired-row")
const save=button("Export public key...","evm-link")
save.addEventListener("click",()=>saveKey(key.id))
line.append(el("span","evm-fingerprint",key.fingerprint_text),el("span","evm-muted","retired "+(key.retired_at||"")),save)
retired.append(line)
})
}
function load(){return call("key_status",[]).then(render).catch((error)=>{rows.textContent="";row("Signing key",errorText(error,"The key could not be read."))})}
exportKey.addEventListener("click",()=>saveKey(""))
copy.addEventListener("click",()=>{if(current)copyText(current.fingerprint).then(()=>toast("Fingerprint copied","success")).catch((error)=>toast(errorText(error,"Copy failed"),"error"))})
rotate.addEventListener("click",()=>{
const ask=current&&typeof appConfirm==="function"?appConfirm(ROTATE_TEXT,{danger:true,okLabel:"Rotate key",bodyHtml:"<p>"+ROTATE_BODY+"</p>"}):Promise.resolve(true)
ask.then((confirmed)=>{
if(confirmed!==true)return null
rotate.disabled=true
return call("rotate_key",[]).then((status)=>{render(status);toast(current?"New signing key made":"The key could not be made",current?"success":"error")}).catch((error)=>toast(errorText(error,"The key could not be rotated."),"error")).then(()=>{rotate.disabled=false})
})
})
load()
return ()=>{alive=false;card.remove()}
}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("settings.cards",{id:"evidence-manifest-key",section:"security",title:"Evidence manifest signing key",order:80,mount:mountSettings})
LoyaExtensions.register("projects.actions",{id:"evidence-manifest",label:"Evidence manifest",icon:"icon-certificate",order:80,allowArchived:true,run:(project)=>open({projectUid:project&&project.uid,title:project&&project.name})})
return true
}
register()
return {open,mountSettings,register,scopeOf,countLines,keyLine,keyWarnings,sizeText,plural}
})()
if(typeof window!=="undefined")window.LoyaEvidenceManifest=LoyaEvidenceManifest
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaEvidenceManifest}
