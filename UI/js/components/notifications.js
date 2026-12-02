const LoyaNotify=(function(){
const PAGES={dashboard:"Dashboard",notes:"Notes",reporting:"Reporting",commands:"Commands",chains:"Chains",cve:"CVE Intel",targets:"Targets",tools:"Tools",projects:"Projects",settings:"Settings",archive:"Archive"}
const ALERT_POLL_MS=30000
const ALERT_FIRST_MS=8000
const TYPES={error:{title:"Problem",icon:"icon-warning"},success:{title:"Done",icon:"icon-check"},info:{title:"Information",icon:"icon-info"}}
const missing=(what)=>new Error("This "+what+" is not there any more.")
const named=(what,place)=>place.name?`Open ${what} "${place.name}"`:"Open the "+what
const PLACES={
note:{has:(place)=>!!place.id,label:(place)=>named("note",place),go:(place)=>bridgeCall("notes.get",[place.id]).catch(()=>null).then((note)=>{
if(!note)throw missing("note")
return Promise.resolve(goToPage("notes")).then(()=>notesOpen(place.id))
})},
target:{has:(place)=>!!(place.id||place.name),label:(place)=>named("target",place),go:(place)=>Promise.resolve(goToPage("targets")).then(()=>{
tgtSwitchTab("targets")
return tgtRefreshTargets()
}).then(()=>{if(!(place.id&&tgtShowTarget(place.id)||place.name&&tgtShowTargetNamed(place.name)))throw missing("target")})},
loot:{has:()=>true,label:()=>"Open the loot list",go:(place)=>Promise.resolve(goToPage("targets")).then(()=>{
tgtSwitchTab("loot")
return tgtLootRefresh()
}).then(()=>{if(place.id&&!tgtLootShowItem(place.id))throw missing("loot item")})},
jobs:{has:()=>true,label:()=>"Open the jobs",go:()=>{termPaletteAction(()=>{if(!termState.jobsOpen)termToggleJobsDrawer()})}},
ai:{has:()=>true,label:()=>"Open the AI chat",go:()=>{if(!aiState.open)aiOpenPanel()}},
report:{has:(place)=>!!place.id,label:()=>"Open the report",go:(place)=>window.Reporting.open(place.id)},
project:{has:(place)=>!!place.id,label:(place)=>named("project",place),go:(place)=>typeof LoyaProjects!=="undefined"&&LoyaProjects?LoyaProjects.open(place.id,place.tab):goToPage("projects")},
chain_run:{has:(place)=>!!place.id,label:()=>"Open the chain run",go:(place)=>Promise.resolve(goToPage("chains")).then(()=>{
if(typeof chainsSetTab==="function")chainsSetTab("history")
return typeof chhOpenRun==="function"?chhOpenRun(place.id):null
})},
page:{has:(place)=>Object.prototype.hasOwnProperty.call(PAGES,place.page),label:(place)=>"Go to "+PAGES[place.page],go:(place)=>goToPage(place.page)}
}
let open=null
let alertTimer=null
function handler(place){
return place&&Object.prototype.hasOwnProperty.call(PLACES,place.kind)?PLACES[place.kind]:null
}
function known(place){
const found=handler(place)
return !!found&&found.has(place)
}
function label(place){
return known(place)?handler(place).label(place):""
}
function locked(){
const overlay=document.getElementById("lockOverlay")
return !!(overlay&&!overlay.classList.contains("hidden"))
}
function covered(){
return !!document.querySelector(".confirm-overlay,.onboarding-overlay")
}
function cardOpenBelow(){
return !!document.getElementById("appModalBackdrop")
}
function go(entry){
if(locked()||covered())return Promise.resolve(false)
if(cardOpenBelow()){card(entry,"Another card is open. Close it first, then open this.");return Promise.resolve(false)}
return Promise.resolve().then(()=>entry.onClick?entry.onClick():handler(entry.place).go(entry.place)).then(()=>true).catch((err)=>{
card(entry,err&&err.message?err.message:"This could not be opened.")
return false
})
}
function row(name,value){
const line=document.createElement("div"),term=document.createElement("dt"),text=document.createElement("dd")
line.className="ntf-row"
term.textContent=name
text.textContent=value
line.append(term,text)
return line
}
function button(text,className,run){
const el=document.createElement("button")
el.type="button"
el.className=className
el.textContent=text
el.addEventListener("click",run)
return el
}
function copy(entry,el){
const done=()=>{el.textContent="Copied";setTimeout(()=>{el.textContent="Copy text"},1400)}
const failed=()=>{el.textContent="Could not copy"}
if(!navigator.clipboard||!navigator.clipboard.writeText){failed();return}
navigator.clipboard.writeText(entry.message).then(done).catch(failed)
}
function close(){
if(!open)return
const {overlay,before,onKey}=open
open=null
document.removeEventListener("keydown",onKey,true)
overlay.remove()
try{if(before&&typeof before.focus==="function"&&document.contains(before))before.focus()}catch(_){}
}
function card(entry,problem){
if(locked()||covered()&&!open)return
close()
const type=TYPES[entry.type]||TYPES.info,canGo=toastCanGo(entry),below=cardOpenBelow()
const overlay=document.createElement("div"),box=document.createElement("div")
overlay.className="confirm-overlay ntf-overlay"
box.className="confirm-box confirm-box-wide glass-panel ntf-card"+(entry.type==="error"?" ntf-error":entry.type==="success"?" ntf-success":"")
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-labelledby","ntfTitle")
box.innerHTML='<div class="ntf-head"><span class="ntf-icon"><i class="icon" aria-hidden="true"></i></span><div class="ntf-title" id="ntfTitle"></div><button type="button" class="ntf-x" title="Close" aria-label="Close"><i class="icon icon-close" aria-hidden="true"></i></button></div><div class="ntf-message"></div><div class="ntf-problem hidden" role="alert"></div><dl class="ntf-rows"></dl><div class="ntf-actions"><div class="ntf-left"></div><div class="ntf-right"></div></div>'
const part=(name)=>box.querySelector(".ntf-"+name)
part("icon").firstElementChild.classList.add(type.icon)
part("title").textContent=type.title
part("message").textContent=entry.message
if(problem){part("problem").textContent=problem;part("problem").classList.remove("hidden")}
const rows=part("rows"),when=new Date(entry.ts)
rows.append(row("Time",when.toLocaleString()+" ("+toastRelativeTime(entry.ts).toLowerCase()+")"))
if(entry.count>1)rows.append(row("Repeated",entry.count+" times"))
if(PAGES[entry.page])rows.append(row("You were on",PAGES[entry.page]))
if(canGo&&!entry.onClick)rows.append(row("Opens",label(entry.place)))
const copyButton=button("Copy text","",()=>copy(entry,copyButton))
part("left").append(copyButton,button("Remove","",()=>{toastRemove(entry);close()}))
const samePage=canGo&&entry.place&&entry.place.kind==="page"&&entry.place.page===entry.page
const pageButton=PAGES[entry.page]&&!samePage?button("Go to "+PAGES[entry.page],"",()=>{close();Promise.resolve(goToPage(entry.page)).catch(()=>{})}):null
const goButton=canGo?button(entry.onClick?"Open":label(entry.place),"ntf-go",()=>{close();go(entry)}):null
if(pageButton)part("right").append(pageButton)
if(goButton)part("right").append(goButton)
if(!pageButton&&!goButton)part("right").append(button("Close","ntf-go",close))
;[pageButton,goButton].forEach((el)=>{if(el&&below){el.disabled=true;el.title="Close the other card first"}})
if(goButton&&problem&&!below)goButton.disabled=true
part("x").addEventListener("click",close)
overlay.addEventListener("click",(e)=>{if(e.target===overlay)close()})
overlay.appendChild(box)
const onKey=(e)=>{confirmTrapKey(e,box,close)}
open={overlay,before:document.activeElement,onKey}
document.body.appendChild(overlay)
document.addEventListener("keydown",onKey,true)
const start=[goButton,pageButton,box.querySelector(".ntf-go"),part("x")].find((el)=>el&&!el.disabled)
start.focus()
}
function focused(){
if(typeof document.hasFocus!=="function")return !document.hidden
return document.hasFocus()&&!document.hidden
}
function alertType(notice){return notice.level==="error"?"error":notice.level==="success"?"success":undefined}
function pollAlerts(){
if(typeof bridgeResolve!=="function"||!bridgeResolve("alerts.poll")||locked())return Promise.resolve([])
return bridgeCall("alerts.poll",[focused()]).then((result)=>{
const notices=result&&Array.isArray(result.notices)?result.notices.filter((notice)=>notice&&notice.message):[]
notices.forEach((notice)=>showToast(String(notice.message),alertType(notice),notice.place&&typeof notice.place==="object"?notice.place:undefined))
return notices
}).catch(()=>[])
}
function startAlerts(){
if(alertTimer||typeof setInterval!=="function")return false
alertTimer=setInterval(pollAlerts,ALERT_POLL_MS)
setTimeout(pollAlerts,ALERT_FIRST_MS)
return true
}
return {PAGES,known,label,go,card,close,pollAlerts,startAlerts}
})()
if(typeof window!=="undefined"&&window&&typeof window.addEventListener==="function")window.addEventListener("load",()=>LoyaNotify.startAlerts())
