const LoyaSchedules=(()=>{
const NOTICE_POLL_MS=30000
const NOTICE_FIRST_MS=12000
const STATE_TEXT={ok:"Approved",needs_approval:"Needs approval",expired:"Approval expired",error:"Error"}
const LOG_TEXT={running:"Running",done:"Done",partial:"Partly done",failed:"Failed",skipped:"Skipped",missed:"Missed",needs_approval:"Needs approval",waiting:"Waiting for the window",stopped:"Stopped"}
const KIND_TEXT={chain:"Chain",diagram:"Diagram",rescan:"Rescan"}
let noticeTimer=null
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(text,className,run,title){
const node=el("button","rs-button"+(className?" "+className:""),text)
node.type="button"
if(title)node.title=title
node.addEventListener("click",run)
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function message(error,fallback){return error&&error.message?error.message:fallback}
function toast(text,type,place){if(typeof showToast==="function")showToast(text,type,place)}
function when(value){
if(!value)return "-"
const moment=new Date(value)
return isNaN(moment.getTime())?String(value):moment.toLocaleString()
}
function stateText(row){
if(row.running)return "Running"
if(row.waiting)return "Waiting for the window"
if(row.approval&&row.approval.expired)return STATE_TEXT.expired
return STATE_TEXT[row.state]||row.state||""
}
function stateClass(row){
if(row.running||row.waiting)return "rs-chip-busy"
if(row.state!=="ok"||(row.approval&&row.approval.expired))return "rs-chip-warn"
return row.enabled?"rs-chip-ok":"rs-chip-off"
}
function rowSummary(row){
const entry=row.spec&&/^[A-Za-z0-9_-]{1,40}$/.test(String(row.spec.entry_node||""))?String(row.spec.entry_node):""
const parts=[KIND_TEXT[row.kind]||row.kind,entry?"starts at "+(row.spec.type==="event"?"Event":"Schedule")+" trigger "+entry:"",row.spec_text,(row.target_ids||[]).length+" profile"+((row.target_ids||[]).length===1?"":"s")]
if(row.enabled&&row.next_run_at)parts.push("next "+when(row.next_run_at))
if(row.last_log)parts.push("last: "+(LOG_TEXT[row.last_log.state]||row.last_log.state))
return parts.filter(Boolean).join(" | ")
}
function renderList(container,filters,options){
options=options||{}
const host=el("div","rs-list-host")
container.append(host)
const reload=()=>{
host.textContent=""
host.append(el("div","rs-muted","Loading..."))
return Promise.all([call("schedules.list",[filters||{}]),call("schedules.settings",[])]).then(([rows,settings])=>draw(rows||[],settings||{})).catch((error)=>{host.textContent="";host.append(el("div","rs-problem",message(error,"Schedules could not be loaded.")))})
}
const draw=(rows,settings)=>{
host.textContent=""
const head=el("div","rs-list-head")
head.append(button("New schedule","rs-primary",()=>LoyaScheduleEditor.open(Object.assign({},options.preset||{}),reload)))
if(!settings.enabled)head.append(el("span","rs-muted","Scheduled runs are off. Turn them on in Settings > Extensions > Scheduled runs."))
host.append(head)
if(!rows.length){host.append(el("div","rs-empty","No schedules yet."));return}
const list=el("ul","rs-list")
rows.forEach((row)=>list.append(renderRow(row,reload)))
host.append(list)
}
reload()
return reload
}
function renderRow(row,reload){
const item=el("li","rs-row")
const top=el("div","rs-row-top")
top.append(el("span","rs-row-name",row.name),el("span","rs-chip "+stateClass(row),stateText(row)))
const meta=el("div","rs-row-meta",rowSummary(row))
const actions=el("div","rs-row-actions")
const toggle=button(row.enabled?"Disable":"Enable","",()=>{toggle.disabled=true;call("schedules.enable",[row.id,!row.enabled]).then(reload).catch((error)=>{toast(message(error,"The schedule could not be changed."),"error");reload()})})
const runNow=button("Run now","",()=>{runNow.disabled=true;call("schedules.run_now",[row.id]).then((result)=>{toast(result&&result.queued?"'"+row.name+"' waits for a free slot":"'"+row.name+"' started","success");reload()}).catch((error)=>{toast(message(error,"The schedule could not start."),"error");reload()})})
runNow.disabled=!!row.running
const edit=button("Edit","",()=>LoyaScheduleEditor.open(Object.assign({},row,{command_src:row.command_src}),reload))
const history=button("Log","",()=>openLog(row,item))
const remove=button("Delete","rs-danger",()=>{
const ask=typeof appConfirm==="function"?appConfirm("Delete the schedule '"+row.name+"' and its log?",{danger:true,okLabel:"Delete"}):Promise.resolve(true)
ask.then((ok)=>{if(ok===true)return call("schedules.delete",[row.id]).then(reload)}).catch((error)=>toast(message(error,"The schedule could not be deleted."),"error"))
})
actions.append(toggle,runNow,edit,history,remove)
item.append(top,meta,actions)
return item
}
function openLog(row,item){
const existing=item.querySelector(".rs-log")
if(existing){existing.remove();return}
const box=el("div","rs-log")
box.append(el("div","rs-muted","Loading..."))
item.append(box)
call("schedules.log",[row.id,50]).then((entries)=>{
box.textContent=""
if(!(entries||[]).length){box.append(el("div","rs-muted","No runs yet."));return}
entries.forEach((entry)=>box.append(renderLogEntry(entry)))
}).catch((error)=>{box.textContent="";box.append(el("div","rs-problem",message(error,"The log could not be loaded.")))})
}
function renderLogEntry(entry){
const node=el("div","rs-log-entry rs-log-"+entry.state)
node.append(el("div","rs-log-head",when(entry.started_at||entry.planned_at)+" | "+(LOG_TEXT[entry.state]||entry.state)))
if(entry.message)node.append(el("div","rs-log-message",entry.message))
const summary=entry.summary||{}
;(summary.targets||[]).forEach((target)=>node.append(el("div","rs-log-target",(target.name||target.target_id)+": "+(LOG_TEXT[target.state]||target.state)+(target.reason?" ("+target.reason+")":""))))
;(summary.diff||[]).forEach((diff)=>{
node.append(el("div","rs-log-target",(diff.name||"")+": "+diff.new+" new, "+diff.closed+" closed, "+diff.changed+" changed"))
const lines=el("pre","rs-diff")
lines.textContent=(diff.lines||[]).join("\n")
if((diff.lines||[]).length)node.append(lines)
})
return node
}
function openDrawer(filters,preset){
const before=document.activeElement
const overlay=el("div","confirm-overlay rs-overlay")
const drawer=el("div","glass-panel rs-drawer")
drawer.setAttribute("role","dialog")
drawer.setAttribute("aria-modal","true")
const head=el("div","rs-drawer-head")
const title=el("h2","rs-drawer-title","Scheduled runs")
title.id="rsDrawerTitle"
drawer.setAttribute("aria-labelledby",title.id)
const close=()=>{document.removeEventListener("keydown",onKey,true);overlay.remove();try{if(before&&before.focus)before.focus()}catch(_){}}
const onKey=(event)=>{if(document.querySelector(".rs-editor"))return;if(typeof confirmTrapKey==="function")confirmTrapKey(event,drawer,close);else if(event.key==="Escape")close()}
head.append(title,button("Close","",close))
const body=el("div","rs-drawer-body")
drawer.append(head,body)
overlay.append(drawer)
overlay.addEventListener("click",(event)=>{if(event.target===overlay)close()})
document.addEventListener("keydown",onKey,true)
document.body.append(overlay)
renderList(body,filters||{},{preset:preset||{}})
return close
}
function mountProjectTab(container,project){
const uid=project&&project.uid?project.uid:""
const wrap=el("div","rs-project")
wrap.append(el("p","rs-muted","Chains and rescans of this project that run on a timer while LOYA is open."))
container.append(wrap)
renderList(wrap,{project_uid:uid},{preset:{project_uid:uid}})
return ()=>wrap.remove()
}
function mountSettingsCard(container){
const card=el("div","rs-settings")
const status=el("div","rs-muted")
const enabled=el("input");enabled.type="checkbox"
const catchUp=el("input");catchUp.type="checkbox"
const events=el("input");events.type="checkbox";events.className="rs-event-switch"
const concurrent=el("select","rs-input")
;[1,2].forEach((value)=>{const node=el("option","",String(value));node.value=String(value);concurrent.append(node)})
const line=(input,text,hint)=>{const label=el("label","rs-check");label.append(input,el("span","",text));const wrap=el("div","rs-setting");wrap.append(label);if(hint)wrap.append(el("div","rs-muted",hint));return wrap}
const concurrentLine=el("label","rs-field");concurrentLine.append(el("span","rs-field-label","Max scheduled runs at once"),concurrent)
const manage=button("Open schedules","",()=>openDrawer({}))
card.append(line(enabled,"Scheduled runs","Off by default. Approved chains and rescans run only while LOYA is open and unlocked."),line(catchUp,"Catch up","A run missed while LOYA was closed runs once at the next start, when it is less than 2 hours late."),line(events,"Event triggers","Off by default. This is the kill switch for every Event trigger: while it is off, no chain starts on a new port, subdomain, held OSINT item, finding move or certificate change."),concurrentLine,manage,status)
container.append(card)
const apply=(settings)=>{
enabled.checked=!!settings.enabled
catchUp.checked=!!settings.catch_up
events.checked=!!settings.event_triggers
concurrent.value=String(settings.max_concurrent||2)
const active=settings.status&&settings.status.active?settings.status.active.length:0
status.textContent=settings.enabled?(active?active+" scheduled run(s) going on now.":"No scheduled run is going on."):"Schedules do not run while this is off."
}
const save=(patch)=>call("schedules.set_settings",[patch]).then((settings)=>{apply(settings);toast("Scheduled run settings saved","success")}).catch((error)=>toast(message(error,"The settings could not be saved."),"error"))
enabled.addEventListener("change",()=>save({enabled:enabled.checked}))
catchUp.addEventListener("change",()=>save({catch_up:catchUp.checked}))
events.addEventListener("change",()=>save({event_triggers:events.checked}))
concurrent.addEventListener("change",()=>save({max_concurrent:Number(concurrent.value)}))
call("schedules.settings",[]).then(apply).catch((error)=>{status.textContent=message(error,"The settings could not be loaded.")})
return ()=>card.remove()
}
function focused(){
if(typeof document.hasFocus!=="function")return !document.hidden
return document.hasFocus()&&!document.hidden
}
function locked(){
const overlay=document.getElementById("lockOverlay")
return !!(overlay&&!overlay.classList.contains("hidden"))
}
function noticeType(level){return level==="error"?"error":level==="success"?"success":undefined}
function pollNotices(){
if(typeof bridgeResolve!=="function"||!bridgeResolve("schedules.notices")||locked())return Promise.resolve([])
return call("schedules.notices",[focused()]).then((result)=>{
const notices=result&&Array.isArray(result.notices)?result.notices.filter((item)=>item&&item.message):[]
notices.forEach((item)=>toast(String(item.message),noticeType(item.level),item.place&&typeof item.place==="object"?item.place:undefined))
return notices
}).catch(()=>[])
}
function startNotices(){
if(noticeTimer||typeof setInterval!=="function")return false
noticeTimer=setInterval(pollNotices,NOTICE_POLL_MS)
setTimeout(pollNotices,NOTICE_FIRST_MS)
return true
}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("chains.toolbar",{id:"schedules",label:"Schedules",icon:"clock",order:50,run:(context)=>openDrawer({},{})})
LoyaExtensions.register("chains.row_actions",{id:"schedule",label:"Schedule...",icon:"clock",order:50,run:(chain)=>LoyaScheduleEditor.open({kind:"chain",chain_id:chain&&(chain.id||chain.playbook_id),name:chain&&chain.name?chain.name:""},null)})
LoyaExtensions.register("projects.tabs",{id:"schedules",label:"Schedules",icon:"clock",order:60,mount:mountProjectTab})
LoyaExtensions.register("settings.cards",{id:"scheduled-runs",section:"extensions",title:"Scheduled runs",order:60,mount:mountSettingsCard})
return true
}
register()
return {openDrawer,renderList,renderLogEntry,mountProjectTab,mountSettingsCard,pollNotices,startNotices,stateText,rowSummary,register}
})()
if(typeof window!=="undefined"){window.LoyaSchedules=LoyaSchedules;if(typeof window.addEventListener==="function")window.addEventListener("load",()=>LoyaSchedules.startNotices())}
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaSchedules}
