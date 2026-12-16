const LoyaFlowTriggers=(()=>{
const NAME_LIMIT=120
const NAME_LIST=5
const STATE_LABELS={running:"Running",waiting:"Waiting for the window",expired:"Approval expired",needs_approval:"Needs approval",error:"Error",off:"Off",ok:"Approved"}
const STATE_TONES={running:"busy",waiting:"busy",expired:"warn",needs_approval:"warn",error:"warn",off:"off",ok:"ok"}
const LOG_LABELS={running:"Running",done:"Done",partial:"Partly done",failed:"Failed",skipped:"Skipped",missed:"Missed",needs_approval:"Needs approval",waiting:"Waiting for the window",stopped:"Stopped"}
const SETTINGS_PATH="Settings > Extensions > Scheduled runs"
const EVENT_TYPE="event_trigger"
const TRIGGER_TYPES=["schedule",EVENT_TYPE]
function isTrigger(type){return TRIGGER_TYPES.indexOf(type)>=0}
function isEventRow(row){return !!(row&&row.spec&&typeof row.spec==="object"&&row.spec.type==="event")}
function expectedType(row){return isEventRow(row)?EVENT_TYPE:"schedule"}
function stamp(value){
if(typeof value==="number")return Number.isFinite(value)?value:0
const moment=new Date(String(value||"").replace(/(\.\d{3})\d+/,"$1"))
return isNaN(moment.getTime())?0:moment.getTime()
}
function when(value){
const time=stamp(value)
return time?new Date(time).toLocaleString():""
}
function plural(count,word){return count+" "+word+(count===1?"":"s")}
function linkedRows(rows,nodeId){
return (Array.isArray(rows)?rows:[]).filter((row)=>row&&row.kind!=="rescan"&&row.spec&&typeof row.spec==="object"&&row.spec.entry_node===nodeId)
}
function approvalCode(row){
const item=row||{},checked=item.approval_state&&typeof item.approval_state==="object"?item.approval_state:null
if(checked)return checked.ok===true||checked.code==="ok"?"ok":checked.code==="expired"?"expired":"needs_approval"
if(item.state==="expired"||(item.approval&&item.approval.expired))return "expired"
return item.state==="needs_approval"?"needs_approval":"ok"
}
function approvalMessage(row){
const checked=row&&row.approval_state&&typeof row.approval_state==="object"?row.approval_state:null
return checked&&checked.ok!==true?String(checked.message||""):""
}
function rowState(row){
const item=row||{},approval=approvalCode(item)
let key="ok"
if(item.running)key="running"
else if(item.waiting)key="waiting"
else if(approval!=="ok")key=approval
else if(item.state&&item.state!=="ok"&&item.state!=="needs_approval"&&item.state!=="expired")key="error"
else if(!item.enabled)key="off"
return {key,label:STATE_LABELS[key],tone:STATE_TONES[key],needsApproval:key==="expired"||key==="needs_approval"}
}
function approvalText(row){
const state=rowState(row),approval=(row&&row.approval)||{}
if(state.needsApproval&&approvalMessage(row))return approvalMessage(row)
if(state.key==="expired")return "Expired"+(when(approval.expires_at)?" "+when(approval.expires_at):"")
if(state.key==="needs_approval")return "Needs a new approval"
return when(approval.expires_at)?"Valid until "+when(approval.expires_at):"Approved"
}
function lastRunText(row){
const log=row&&row.last_log
if(!log)return "Never"
const parts=[LOG_LABELS[log.state]||String(log.state||""),when(log.started_at||log.planned_at)].filter(Boolean)
return parts.join(", ")+(log.message?": "+String(log.message):"")
}
function nextRunText(row){
if(!row||!row.enabled)return "Off"
if(isEventRow(row))return "When its event happens"
return when(row.next_run_at)||"Not planned"
}
function nodeSummary(rows,nodeId,context){
const info=context||{}
if(!info.saved)return {text:"Save the diagram first",tone:"off"}
if(!info.loaded)return null
const linked=linkedRows(rows,nodeId)
if(!linked.length)return {text:info.event?"No event run yet":"No schedule yet",tone:"off"}
const states=linked.map((row)=>rowState(row))
if(states.some((state)=>state.needsApproval))return {text:"Needs approval",tone:"warn"}
const live=linked.filter((row,index)=>states[index].key!=="off"&&states[index].key!=="error")
const word=info.event?"event run":"schedule"
const text=(list)=>list.length===1?String(list[0].spec_text||"1 "+word):plural(list.length,word)
if(!live.length)return {text:text(linked)+" (off)",tone:"off"}
if(info.globalOff)return {text:text(live)+(info.event?" (event triggers are off)":" (scheduled runs are off)"),tone:"off"}
return {text:text(live),tone:"ok"}
}
function nodeTitle(node){
const title=String((node&&node.title)||"").trim()
return title||(node&&node.type===EVENT_TYPE?"Event trigger":"Schedule trigger")
}
function presetFor(chain,node){
const source=chain||{},title=nodeTitle(node)
if(node&&node.type===EVENT_TYPE)return {kind:"chain",chain_id:source.id,chain_name:String(source.name||""),entry_node:String(node.id||""),entry_title:title,entry_type:EVENT_TYPE,spec:{type:"event"},name:(String(source.name||"Chain")+" ("+title+")").slice(0,NAME_LIMIT)}
return {kind:"chain",chain_id:source.id,chain_name:String(source.name||""),entry_node:String((node&&node.id)||""),entry_title:title,name:(String(source.name||"Chain")+" ("+title+")").slice(0,NAME_LIMIT)}
}
function orphanRows(rows,savedTypes){
const types=savedTypes||{}
return (Array.isArray(rows)?rows:[]).filter((row)=>row&&row.kind!=="rescan"&&row.spec&&typeof row.spec==="object"&&row.spec.entry_node&&types[row.spec.entry_node]!==expectedType(row))
}
function nameList(rows){
const names=rows.slice(0,NAME_LIST).map((row)=>"'"+String(row.name||"")+"'")
return names.join(", ")+(rows.length>NAME_LIST?" and "+(rows.length-NAME_LIST)+" more":"")
}
function deleteQuestion(nodes,rows){
const triggers=(Array.isArray(nodes)?nodes:[]).filter((node)=>node&&isTrigger(node.type))
const linked=(Array.isArray(rows)?rows:[]).filter((row)=>triggers.some((node)=>linkedRows([row],node.id).length))
if(!linked.length)return null
const word=triggers.every((node)=>node.type===EVENT_TYPE)?"Event trigger":triggers.every((node)=>node.type==="schedule")?"Schedule trigger":"trigger"
return {rows:linked,message:"Delete "+(triggers.length===1?"the "+word+" \""+nodeTitle(triggers[0])+"\"":plural(triggers.length,word))+"?",detail:plural(linked.length,"schedule")+" start"+(linked.length===1?"s":"")+" here; "+(linked.length===1?"it":"they")+" will stop working once the diagram is saved without the trigger: "+nameList(linked)+".",extraLabel:"Delete it and "+plural(linked.length,"schedule")}
}
function orphanWarning(rows){
if(!rows.length)return ""
return plural(rows.length,"schedule")+" of this chain "+(rows.length===1?"has":"have")+" no Schedule trigger in the saved diagram and will not run: "+nameList(rows)+". Put the trigger back, or delete "+(rows.length===1?"it":"them")+" in Schedules."
}
function baselineText(info){
const targets=Number(info&&info.targets)||0
if(!targets)return "No baseline yet: the first real run stores one."
return "Baseline: stored for "+plural(targets,"target")+(when(info.updated_at)?", updated "+when(info.updated_at):"")+"."
}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(text,className,run,title){
const node=el("button","fi-btn"+(className?" "+className:""),text)
node.type="button"
if(title)node.title=title
node.addEventListener("click",(event)=>{event.stopPropagation();run(node)})
return node
}
function pair(label,value,className){
const line=el("div","ft-kv"+(className?" "+className:""))
line.append(el("span","ft-k",label),el("span","ft-v",value))
return line
}
function create(deps){
deps=deps||{}
const st={rows:null,settings:null,baselines:null,schedulesWait:null,baselinesWait:null,schedulesTried:false,baselinesTried:false,scheduleError:"",baselineError:"",shown:null,destroyed:false}
const bridge=(name,args)=>typeof deps.bridge==="function"?Promise.resolve().then(()=>deps.bridge(name,args||[])):bridgeCall(name,args||[])
const toast=(text,kind)=>{if(typeof deps.toast==="function")deps.toast(text,kind);else if(typeof showToast==="function")showToast(text,kind)}
const message=(error,fallback)=>error&&error.message?String(error.message):fallback
const chain=()=>(typeof deps.chain==="function"?deps.chain():null)||{}
const confirm=(text,options)=>typeof appConfirm==="function"?appConfirm(text,options):Promise.resolve(false)
const nodeSaved=(node)=>{const info=chain();return !!info.saved&&!!info.savedTypes&&info.savedTypes[node.id]===node.type}
function repaint(){
if(st.destroyed)return
if(typeof deps.onUpdate==="function")deps.onUpdate()
const shown=st.shown
if(shown&&shown.slot.isConnected)draw(shown.node,shown.slot)
}
function loadSchedules(force){
const info=chain()
if(st.destroyed||!info.saved)return Promise.resolve()
if(st.schedulesWait)return st.schedulesWait
if(st.schedulesTried&&!force)return Promise.resolve()
st.schedulesTried=true
const chainId=info.id
st.schedulesWait=Promise.all([bridge("schedules.list",[{chain_id:chainId}]),bridge("schedules.settings",[])]).then((found)=>{
if(st.destroyed||chain().id!==chainId)return
st.rows=Array.isArray(found[0])?found[0]:[]
st.settings=found[1]&&typeof found[1]==="object"?found[1]:{}
st.scheduleError=""
}).catch((error)=>{st.scheduleError=message(error,"The schedules could not be loaded.")}).then(()=>{st.schedulesWait=null;repaint()})
return st.schedulesWait
}
function loadBaselines(force){
const info=chain()
if(st.destroyed||!info.saved)return Promise.resolve()
if(st.baselinesWait)return st.baselinesWait
if(st.baselinesTried&&!force)return Promise.resolve()
st.baselinesTried=true
const chainId=info.id
st.baselinesWait=bridge("flows.diff_baselines",[chainId]).then((found)=>{
if(st.destroyed||chain().id!==chainId)return
st.baselines=found&&typeof found==="object"?found:{}
st.baselineError=""
}).catch((error)=>{st.baselineError=message(error,"The baseline could not be read.")}).then(()=>{st.baselinesWait=null;repaint()})
return st.baselinesWait
}
function reload(){
const jobs=[]
if(st.schedulesTried)jobs.push(loadSchedules(true))
if(st.baselinesTried)jobs.push(loadBaselines(true))
if(!jobs.length)repaint()
return Promise.all(jobs)
}
function summaryFor(node){
if(!node||!isTrigger(node.type))return null
const saved=nodeSaved(node),event=node.type===EVENT_TYPE
if(saved&&st.rows===null&&!st.schedulesTried)loadSchedules(false)
return nodeSummary(st.rows,node.id,{saved,loaded:st.rows!==null,event,globalOff:!!st.settings&&!(event?st.settings.event_triggers:st.settings.enabled)})
}
function askDelete(saved){
const question=deleteQuestion(saved,st.rows)
if(!question)return null
return confirm(question.message+" "+question.detail,{danger:true,okLabel:"Delete the trigger only",extraLabel:question.extraLabel,cancelLabel:"Keep it"}).then((choice)=>{
if(choice===true)return true
if(choice!=="extra")return false
return Promise.all(question.rows.map((row)=>bridge("schedules.delete",[row.id]).then(()=>true).catch(()=>false))).then((done)=>{
const failed=done.filter((ok)=>!ok).length
toast(failed?failed+" of "+plural(done.length,"schedule")+" could not be deleted.":plural(done.length,"schedule")+" deleted",failed?"error":"success")
return loadSchedules(true).then(()=>true)
})
})
}
function askDeleteUnknown(saved){
const what=saved.length===1?"the Schedule trigger \""+nodeTitle(saved[0])+"\"":plural(saved.length,"Schedule trigger")
return confirm("Delete "+what+"? The schedules of this chain could not be loaded"+(st.scheduleError?" ("+st.scheduleError+")":"")+", so it is not known whether a schedule starts here. A schedule that starts here will stop working once the diagram is saved without the trigger.",{danger:true,okLabel:"Delete the trigger anyway",cancelLabel:"Keep it"}).then((choice)=>choice===true)
}
function confirmDelete(nodes){
if(st.destroyed)return null
const saved=(Array.isArray(nodes)?nodes:[]).filter((node)=>node&&isTrigger(node.type)&&nodeSaved(node))
if(!saved.length)return null
if(st.rows!==null)return askDelete(saved)
return loadSchedules(true).then(()=>{
if(st.destroyed)return false
if(st.rows===null)return askDeleteUnknown(saved)
const asked=askDelete(saved)
return asked===null?true:asked
})
}
function afterSave(){
if(st.destroyed||!chain().saved)return Promise.resolve("")
const jobs=[loadSchedules(true)]
if(st.baselinesTried)jobs.push(loadBaselines(true))
return Promise.all(jobs).then(()=>{
const text=st.rows===null?"":orphanWarning(orphanRows(st.rows,chain().savedTypes))
if(text)toast(text,"error")
return text
})
}
function openSettings(){
if(typeof openSettingsTab!=="function"){toast("Open "+SETTINGS_PATH+".");return}
openSettingsTab("extensions",{focus:".rs-settings"})
}
function offNotice(event){
const notice=el("div","ft-notice ft-notice-warn ft-notice-row")
notice.append(el("span","ft-notice-text",(event?"Event triggers are off, so no event starts a chain. Turn them on in ":"Scheduled runs are off, so nothing starts on its own. Turn them on in ")+SETTINGS_PATH+"."),button("Open Settings","",openSettings,"Go to "+SETTINGS_PATH+". The switch stays yours to flip."))
return notice
}
function openEditor(preset,options){
if(typeof LoyaScheduleEditor==="undefined"){toast("The schedule editor is not available.","error");return}
LoyaScheduleEditor.open(preset,()=>loadSchedules(true),options||{})
}
function scheduleCard(row,node,info){
const state=rowState(row)
const card=el("div","ft-card"+(state.needsApproval?" ft-card-warn":""))
const top=el("div","ft-card-top")
top.append(el("span","ft-card-name",row.name),el("span","ft-chip ft-chip-"+state.tone,state.label))
const profiles=(row.target_ids||[]).length
card.append(top,el("div","ft-card-line",[row.spec_text,plural(profiles,"profile")].filter(Boolean).join(" | ")),pair(isEventRow(row)?"Starts":"Next run",state.needsApproval?"Waits for approval":nextRunText(row)),pair("Approval",approvalText(row),state.needsApproval?"ft-kv-warn":""),pair("Last run",lastRunText(row)))
const actions=el("div","ft-card-actions")
const preset=()=>Object.assign({},row,{entry_title:nodeTitle(node),chain_name:info.name})
if(state.needsApproval)actions.append(button("Check and approve","ft-primary",()=>openEditor(preset(),{check:true}),"Opens the schedule, checks the plan again and asks for your approval"))
actions.append(button("Edit","",()=>openEditor(preset())))
actions.append(button(row.enabled?"Disable":"Enable","",(self)=>{
self.disabled=true
bridge("schedules.enable",[row.id,!row.enabled]).catch((error)=>toast(message(error,"The schedule could not be changed."),"error")).then(()=>loadSchedules(true))
}))
const runNow=button("Run now","",(self)=>{
self.disabled=true
bridge("schedules.run_now",[row.id]).then((result)=>toast(result&&result.queued?"'"+row.name+"' waits for a free slot":"'"+row.name+"' started","success")).catch((error)=>toast(message(error,"The schedule could not start."),"error")).then(()=>loadSchedules(true))
},isEventRow(row)?"Starts this path now on every approved profile, as a test without an event":"Starts this schedule now, on its approved profiles")
runNow.disabled=!!row.running||state.needsApproval
actions.append(runNow)
actions.append(button("Delete","ft-danger",()=>{
confirm("Delete the schedule '"+row.name+"' and its log?",{danger:true,okLabel:"Delete"}).then((ok)=>{if(ok===true)return bridge("schedules.delete",[row.id]).then(()=>{toast("Schedule '"+row.name+"' deleted","success");return loadSchedules(true)})}).catch((error)=>toast(message(error,"The schedule could not be deleted."),"error"))
}))
card.append(actions)
return card
}
function drawSchedule(node,slot){
const info=chain(),saved=nodeSaved(node),event=node.type===EVENT_TYPE
const hint=event?"The event, its filters and its limits live on this node. The profiles, the project and your approval live in the event run. It starts unattended only after you approve its plan, only on the profile the event happened on, never out of scope, and any saved change to the diagram needs a new approval.":"The timetable, the profiles and your approval live in the schedule, not in the diagram. A schedule runs unattended only after you approve its plan, and any saved change to the diagram needs a new approval."
const panel=el("div","fi-section ft-panel")
const title=el("div","fi-section-title ft-title")
title.append(el("span","",event?"Event runs":"Schedules"))
panel.append(title)
slot.append(panel)
if(!saved){
panel.append(el("div","ft-notice ft-notice-info",event?"Save the diagram first. An event run is linked to this trigger in the saved diagram.":"Save the diagram first. A schedule is linked to this trigger in the saved diagram."))
const blocked=button(event?"New event run":"New schedule","ft-primary",()=>{})
blocked.disabled=true
panel.append(blocked,el("div","fi-hint",event?"The profiles, the project and your approval live in the event run, not in the diagram.":"The timetable, the profiles and your approval live in the schedule, not in the diagram."))
return
}
title.append(button("Refresh","ft-refresh",()=>loadSchedules(true),"Read the schedules again"))
if(st.rows===null){
if(st.scheduleError)panel.append(el("div","ft-notice ft-notice-warn",st.scheduleError))
else{panel.append(el("div","ft-muted","Loading..."));loadSchedules(false)}
return
}
if(st.scheduleError)panel.append(el("div","ft-notice ft-notice-warn",st.scheduleError))
if(st.settings&&!(event?st.settings.event_triggers:st.settings.enabled))panel.append(offNotice(event))
if(info.dirty)panel.append(el("div","ft-notice ft-notice-info",event?"Unsaved changes. Event runs use the saved diagram, and saving a change needs a new approval.":"Unsaved changes. Schedules run the saved diagram, and saving a change needs a new approval."))
const linked=linkedRows(st.rows,node.id)
if(!linked.length)panel.append(el("div","ft-empty",event?"No event run yet. This path runs only when you start it yourself.":"No schedule yet. This path runs only when you start it yourself."))
else{
const list=el("div","ft-list")
linked.forEach((row)=>list.append(scheduleCard(row,node,info)))
panel.append(list)
}
const foot=el("div","ft-foot")
foot.append(button(event?"New event run":"New schedule","ft-primary",()=>openEditor(presetFor(info,node)),event?"Pick the profiles, check the plan, then approve it":"Pick the timetable and the profiles, check the plan, then approve it"))
panel.append(foot,el("div","fi-hint",hint))
}
function drawDiff(node,slot){
const config=node.config&&typeof node.config==="object"?node.config:{}
if(config.mode==="values")return
const info=chain(),saved=nodeSaved(node)
const panel=el("div","fi-section ft-panel")
const title=el("div","fi-section-title ft-title")
title.append(el("span","","Baseline"))
panel.append(title)
slot.append(panel)
const hint=el("div","fi-hint","The baseline is what this node saw on the last real run, kept per target in the encrypted database with secrets removed. Changing this node's settings or deleting the node clears it. Dry runs never change it.")
if(!saved){
panel.append(el("div","ft-baseline",baselineText(null)),hint)
return
}
title.append(button("Refresh","ft-refresh",()=>loadBaselines(true),"Read the baseline again"))
if(st.baselines===null){
if(st.baselineError)panel.append(el("div","ft-notice ft-notice-warn",st.baselineError))
else{panel.append(el("div","ft-muted","Loading..."));loadBaselines(false)}
panel.append(hint)
return
}
const found=st.baselines[node.id]||null,stored=Number(found&&found.targets)||0
panel.append(el("div","ft-baseline"+(stored?" ft-baseline-on":""),baselineText(found)))
if(info.dirty&&stored)panel.append(el("div","ft-notice ft-notice-info","Unsaved changes. Saving a change to this node's settings clears the baseline."))
const forget=button("Forget baseline","ft-danger",()=>{
confirm("Forget the baseline of \""+nodeTitle(node)+"\"?",{danger:true,okLabel:"Forget baseline"}).then((ok)=>{
if(ok!==true)return null
return bridge("flows.forget_baseline",[info.id,node.id]).then((result)=>{toast("Baseline forgotten ("+plural(Number(result&&result.removed)||0,"target")+"). The next real run stores a new one.","success");return loadBaselines(true)})
}).catch((error)=>toast(message(error,"The baseline could not be forgotten."),"error"))
},"The next real run stores a new baseline and leaves on 'first'")
forget.disabled=!stored
const foot=el("div","ft-foot")
foot.append(forget)
panel.append(foot,hint)
}
function draw(node,slot){
slot.textContent=""
if(isTrigger(node.type))drawSchedule(node,slot)
else if(node.type==="diff")drawDiff(node,slot)
}
function extras(node,slot){
if(st.destroyed||!node||!slot)return
if(!isTrigger(node.type)&&node.type!=="diff"){st.shown=null;return}
st.shown={node:{id:node.id,type:node.type,title:node.title,config:node.config},slot}
draw(st.shown.node,slot)
}
function destroy(){st.destroyed=true;st.shown=null}
return {extras,summaryFor,reload,repaint,loadSchedules,loadBaselines,confirmDelete,afterSave,destroy}
}
return {create,isTrigger,isEventRow,stamp,linkedRows,orphanRows,deleteQuestion,orphanWarning,approvalCode,rowState,approvalText,lastRunText,nextRunText,nodeSummary,presetFor,baselineText,STATE_LABELS}
})()
if(typeof window!=="undefined")window.LoyaFlowTriggers=LoyaFlowTriggers
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaFlowTriggers}
