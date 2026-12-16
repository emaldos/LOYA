const PROFILE_OS_PATHS_FIELD="operating_system"
const PROFILE_OS_PATHS_SHOWN=12
const PROFILE_OS_PATHS_FETCH=200
const PROFILE_OS_PATHS_TYPING_MS=350
const ProfileOsPathsCore=(()=>{
const RISKS=["Critical","High"]
function esc(value){return String(value==null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function osKey(text){return String(text==null?"":text).trim().toLowerCase().slice(0,200)}
function top(items,limit){
const wanted=(Array.isArray(items)?items:[]).filter((item)=>item&&typeof item.path==="string"&&item.path&&RISKS.indexOf(item.risk)>=0)
const sorted=RISKS.reduce((all,risk)=>all.concat(wanted.filter((item)=>item.risk===risk)),[])
const size=Math.max(1,Number(limit)||PROFILE_OS_PATHS_SHOWN)
return {rows:sorted.slice(0,size),total:sorted.length,critical:sorted.filter((item)=>item.risk==="Critical").length,high:sorted.filter((item)=>item.risk==="High").length}
}
function listText(osName,rows){
return ["Locations to check: "+osName].concat((rows||[]).map((item)=>"["+item.risk+"] "+item.path+(item.contents?"  ("+item.contents+")":""))).join("\n")
}
function countText(found){
if(!found.total)return "No Critical or High paths for this system."
const shown=found.rows.length
return (shown<found.total?"Top "+shown+" of "+found.total:String(found.total))+" Critical and High "+(found.total===1?"path":"paths")
}
function rowHtml(item,position){
return '<li class="pf-os-paths-row"><span class="pf-os-paths-risk is-'+esc(String(item.risk).toLowerCase())+'">'+esc(item.risk)+'</span><div class="pf-os-paths-main"><code class="pf-os-paths-path">'+esc(item.path)+'</code>'+(item.contents?'<span class="pf-os-paths-what">'+esc(item.contents)+"</span>":"")+'</div><button type="button" class="pf-os-paths-copy" data-os-path="'+position+'" title="Copy the path" aria-label="Copy the path '+esc(item.path)+'"><i class="icon icon-copy"></i></button></li>'
}
function bodyHtml(osName,found,canOpen){
const rows=found.rows.map(rowHtml).join("")
return (rows?'<ul class="pf-os-paths-list">'+rows+"</ul>":"")+'<div class="pf-os-paths-foot"><span class="pf-os-paths-count">'+esc(countText(found))+'</span><span class="pf-os-paths-acts">'+(rows?'<button type="button" class="set-btn" data-os-act="copy">Copy list</button>':"")+(canOpen?'<button type="button" class="set-btn" data-os-act="intel">Open in Intel</button>':"")+"</span></div>"
}
function shellHtml(osName){
return '<div class="pf-os-paths-head"><i class="icon icon-folder"></i><span class="pf-os-paths-title">Locations to check</span><span class="pf-os-paths-os">'+esc(osName)+'</span></div><div class="pf-os-paths-body" aria-live="polite"><p class="pf-os-paths-note">Loading...</p></div>'
}
return {RISKS,esc,osKey,top,listText,countText,rowHtml,bodyHtml,shellHtml}
})()
const profileOsPathsState={matches:new Map(),paths:new Map()}
function profileOsPathsCall(path,args){return typeof bridgeCall==="function"?bridgeCall(path,args):Promise.reject(new Error("bridge missing"))}
function profileOsPathsNotify(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function profileOsPathsCopy(text,done){
if(typeof navigator==="undefined"||!navigator.clipboard||!navigator.clipboard.writeText){profileOsPathsNotify("Clipboard is not available","error");return}
navigator.clipboard.writeText(String(text)).then(()=>profileOsPathsNotify(done)).catch(()=>profileOsPathsNotify("Could not copy","error"))
}
function profileOsPathsMatch(text){
const key=ProfileOsPathsCore.osKey(text)
if(!key)return Promise.resolve("")
if(profileOsPathsState.matches.has(key))return profileOsPathsState.matches.get(key)
const asked=profileOsPathsCall("knowledge.os_match",[{os:key}]).then((reply)=>reply&&typeof reply.os==="string"?reply.os:"").catch(()=>{profileOsPathsState.matches.delete(key);return ""})
profileOsPathsState.matches.set(key,asked)
return asked
}
function profileOsPathsLoad(osName){
if(profileOsPathsState.paths.has(osName))return profileOsPathsState.paths.get(osName)
const asked=profileOsPathsCall("knowledge.pack",[{pack:"os_paths",filters:{os:[osName],risk:ProfileOsPathsCore.RISKS},offset:0,limit:PROFILE_OS_PATHS_FETCH}]).then((reply)=>(reply&&Array.isArray(reply.items))?reply.items:[]).catch((error)=>{profileOsPathsState.paths.delete(osName);throw error})
profileOsPathsState.paths.set(osName,asked)
return asked
}
function profileOsPathsOpen(anchor,osName){
if(!osName||typeof LoyaProfileValues==="undefined"||typeof LoyaProfileValues.openPopover!=="function")return null
const popover=LoyaProfileValues.openPopover(anchor,ProfileOsPathsCore.shellHtml(osName),{className:"pf-os-paths-pop",label:"Locations to check on "+osName,focus:false})
const body=popover.root.querySelector(".pf-os-paths-body")
profileOsPathsLoad(osName).then((items)=>{
if(!document.contains(popover.root))return
const found=ProfileOsPathsCore.top(items,PROFILE_OS_PATHS_SHOWN)
body.innerHTML=ProfileOsPathsCore.bodyHtml(osName,found,typeof intelOpen==="function")
body.addEventListener("click",(event)=>{
const copy=event.target.closest("[data-os-path]")
if(copy){const item=found.rows[Number(copy.dataset.osPath)];if(item)profileOsPathsCopy(item.path,"Path copied");return}
const act=event.target.closest("[data-os-act]")
if(!act)return
if(act.dataset.osAct==="copy"){profileOsPathsCopy(ProfileOsPathsCore.listText(osName,found.rows),"List copied");return}
popover.close()
intelOpen("os",{view:"os_paths",chip:osName})
})
popover.place()
const first=body.querySelector("button")
if(first)try{first.focus()}catch(error){return}
}).catch(()=>{if(document.contains(popover.root)){body.innerHTML='<p class="pf-os-paths-note">The OS paths pack could not be read.</p>';popover.place()}})
return popover
}
function profileOsPathsAttach(wrap,field){
if(!wrap||!field||field.id!==PROFILE_OS_PATHS_FIELD||typeof document==="undefined")return null
const control=wrap.querySelector(".pf-field-control")
const input=control?control.querySelector("input"):null
if(!input||wrap.querySelector(".pf-os-paths"))return null
const row=document.createElement("div")
row.className="pf-os-paths"
row.hidden=true
row.innerHTML='<button type="button" class="pf-os-paths-btn" title="Top Critical and High security paths for this operating system, from the Intel hub"><i class="icon icon-folder"></i><span>Locations to check</span></button><span class="pf-os-paths-as"></span>'
control.insertAdjacentElement("afterend",row)
const button=row.querySelector("button"),label=row.querySelector(".pf-os-paths-as")
let timer=null,run=0
const refresh=()=>{
const mine=++run
profileOsPathsMatch(input.value).then((osName)=>{
if(mine!==run)return
row.hidden=!osName
row.dataset.os=osName
label.textContent=osName&&ProfileOsPathsCore.osKey(input.value)!==osName.toLowerCase()?"matched as "+osName:""
})
}
input.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(refresh,PROFILE_OS_PATHS_TYPING_MS)})
input.addEventListener("blur",()=>{clearTimeout(timer);refresh()})
button.addEventListener("click",()=>profileOsPathsOpen(button,row.dataset.os||""))
refresh()
return row
}
if(typeof module!=="undefined"&&module.exports)module.exports=ProfileOsPathsCore
