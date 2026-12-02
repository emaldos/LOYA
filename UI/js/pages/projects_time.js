const PROJECTS_TIME_SOURCES={timer:"Timer",manual:"Manual",suggested:"From activity",import:"Imported"}
const projectsTimeState={tick:0,data:null,projectId:null,host:null,busy:false}
function projectsTimeOffset(){return new Date().getTimezoneOffset()}
function projectsTimeDuration(seconds){
const total=Math.max(0,Math.floor(Number(seconds)||0))
const hours=Math.floor(total/3600),minutes=Math.floor((total%3600)/60)
if(hours&&minutes)return hours+" h "+minutes+" min"
if(hours)return hours+" h"
return minutes+" min"
}
function projectsTimeClock(seconds){
const total=Math.max(0,Math.floor(Number(seconds)||0))
const hours=Math.floor(total/3600),minutes=Math.floor((total%3600)/60),rest=total%60
return hours+":"+String(minutes).padStart(2,"0")+":"+String(rest).padStart(2,"0")
}
function projectsTimeLocalIso(day,clock){
if(!/^\d{4}-\d{2}-\d{2}$/.test(String(day||""))||!/^\d{2}:\d{2}$/.test(String(clock||"")))return ""
const parts=String(day).split("-").map(Number),time=String(clock).split(":").map(Number)
const moment=new Date(parts[0],parts[1]-1,parts[2],time[0],time[1],0,0)
return isNaN(moment.getTime())?"":moment.toISOString()
}
function projectsTimeLocalParts(iso){
const time=projectsParseTime(iso)
if(time===null)return {day:"",clock:""}
const date=new Date(time)
return {day:projectsDayKey(time),clock:String(date.getHours()).padStart(2,"0")+":"+String(date.getMinutes()).padStart(2,"0")}
}
function projectsTimeEntryPayload(form){
const values=form||{}
const started=projectsTimeLocalIso(values.day,values.start)
if(!started)return {error:"Give the date and the start time."}
const note=String(values.note||"").trim()
if(values.end){
let ended=projectsTimeLocalIso(values.day,values.end)
if(!ended)return {error:"The end time is not valid."}
if(ended<=started)ended=new Date(Date.parse(ended)+86400000).toISOString()
if(Date.parse(ended)-Date.parse(started)>86400000)return {error:"One entry can be at most 24 hours."}
return {payload:{started_at:started,ended_at:ended,note}}
}
const minutes=Number(values.minutes)
if(!(minutes>0))return {error:"Give an end time or a duration in minutes."}
if(minutes>1440)return {error:"One entry can be at most 24 hours."}
return {payload:{started_at:started,minutes,note}}
}
function projectsTimeOverviewOf(project){const overview=projectsState.overview;return overview&&overview.project&&project&&String(overview.project.id)===String(project.id)?overview:null}
function projectsTimeRunningFor(project){
const overview=projectsTimeOverviewOf(project)
const running=overview?overview.timer:null
if(running&&!running.seen_at)running.seen_at=Date.now()
return running||null
}
function projectsTimeSetRunning(project,running){
const overview=projectsTimeOverviewOf(project)
const mine=running&&String(running.project_id)===String(project.id)?Object.assign({},running,{seen_at:Date.now()}):null
if(overview)overview.timer=mine
return mine
}
function projectsTimeElapsed(running,now){return running?Math.max(0,Number(running.seconds||0)+Math.floor(((now||Date.now())-(running.seen_at||now||Date.now()))/1000)):0}
function projectsTimeRenderHead(project){
const button=typeof document!=="undefined"?document.getElementById("projectsTimerBtn"):null
if(!button)return
const running=projectsTimeRunningFor(project)
const text=document.getElementById("projectsTimerText")
button.classList.toggle("is-on",!!running)
button.setAttribute("aria-pressed",running?"true":"false")
button.disabled=!project||(!!project.archived&&!running)
if(text)text.textContent=running?"Stop "+projectsTimeClock(projectsTimeElapsed(running)):"Start timer"
button.title=running?"Stop the timer of this project":"Start a timer for this project. Starting one stops any other."
if(running&&!projectsTimeState.tick)projectsTimeState.tick=setInterval(()=>{if(projectsState.current)projectsTimeRenderHead(projectsState.current)},1000)
if(!running&&projectsTimeState.tick){clearInterval(projectsTimeState.tick);projectsTimeState.tick=0}
}
function projectsTimeToggle(project){
if(!project||projectsTimeState.busy)return Promise.resolve(null)
const running=projectsTimeRunningFor(project)
projectsTimeState.busy=true
const call=running?projectsCall("timer_stop",[project.id]):projectsCall("timer_start",[project.id,""])
return call.then((result)=>{
projectsTimeState.busy=false
projectsTimeSetRunning(project,result&&result.running)
const stopped=(result&&result.stopped)||[]
projectsSay(running?"Timer stopped":stopped.some((item)=>String(item.project_id)!==String(project.id))?"Timer started. The timer of another project was stopped.":"Timer started")
projectsTimeRenderHead(project)
if(projectsTimeState.host&&projectsTimeState.projectId===project.id)projectsTimeLoad(projectsTimeState.host,project)
return result
}).catch((error)=>{projectsTimeState.busy=false;projectsSay(projectsErrorText(error,"Could not change the timer"),"error");return null})
}
function projectsTimeEntryRowHtml(entry,archived){
const start=projectsTimeLocalParts(entry.started_at),end=projectsTimeLocalParts(entry.ended_at)
const span=entry.running?start.clock+" to now":start.clock+(end.clock?" to "+end.clock+(end.day&&end.day!==start.day?" (+1)":""):"")
const tools=archived||entry.running?"":'<span class="pj-item-actions"><button type="button" class="pj-icon-btn" data-pj-tt="edit" data-entry-id="'+projectsEscape(entry.id)+'" title="Edit entry" aria-label="Edit entry">'+projectsIconHtml("edit")+'</button><button type="button" class="pj-icon-btn is-danger" data-pj-tt="delete" data-entry-id="'+projectsEscape(entry.id)+'" title="Delete entry" aria-label="Delete entry">'+projectsIconHtml("trash")+'</button></span>'
return '<div class="pj-tt-row'+(entry.running?" is-running":"")+'"><span class="pj-tt-day">'+projectsEscape(projectsFormatDate(start.day))+'</span><span class="pj-tt-span">'+projectsEscape(span)+'</span><span class="pj-tt-dur">'+projectsEscape(entry.running?"running":projectsTimeDuration(entry.seconds))+'</span><span class="pj-tt-note" title="'+projectsEscape(entry.note||"")+'">'+projectsEscape(entry.note||"")+'</span><span class="pj-chip">'+projectsEscape(PROJECTS_TIME_SOURCES[entry.source]||entry.source||"")+'</span><span class="pj-tt-operator">'+projectsEscape(entry.operator||"")+'</span>'+tools+'</div>'
}
function projectsTimeTotalsHtml(totals){
const data=totals||{days:[],weeks:[]}
const chips=(rows,key,label)=>rows.slice(0,14).map((row)=>'<span class="pj-tt-total"><b>'+projectsEscape(projectsTimeDuration(row.seconds))+'</b><span>'+projectsEscape(label(row[key]))+'</span></span>').join("")
return '<div class="pj-tt-totals"><span class="pj-tt-total is-main"><b>'+projectsEscape(projectsTimeDuration(data.total_seconds))+'</b><span>Total</span></span>'+chips(data.weeks||[],"week",(week)=>"Week "+String(week).split("-W")[1])+'</div><div class="pj-tt-totals is-days">'+chips(data.days||[],"day",(day)=>projectsFormatDate(day))+'</div>'
}
function projectsTimeFormHtml(values,prefix){
const data=values||{}
return '<div class="pj-tt-form" data-pj-form="time"><label class="pj-field"><span class="pj-field-label">Date</span><input type="date" class="pf-input" id="'+prefix+'Day" value="'+projectsEscape(data.day||projectsDayKey(Date.now()))+'"></label><label class="pj-field"><span class="pj-field-label">Start</span><input type="time" class="pf-input" id="'+prefix+'Start" value="'+projectsEscape(data.start||"")+'"></label><label class="pj-field"><span class="pj-field-label">End</span><input type="time" class="pf-input" id="'+prefix+'End" value="'+projectsEscape(data.end||"")+'"></label><label class="pj-field"><span class="pj-field-label">or minutes</span><input type="number" min="1" max="1440" class="pf-input" id="'+prefix+'Minutes" value="'+projectsEscape(data.minutes||"")+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Note</span><input type="text" maxlength="1000" class="pf-input" id="'+prefix+'Note" value="'+projectsEscape(data.note||"")+'" placeholder="What you worked on"></label></div>'
}
function projectsTimeFormRead(root,prefix){
const read=(name)=>{const element=root.querySelector("#"+prefix+name);return element?String(element.value||""):""}
return {day:read("Day"),start:read("Start"),end:read("End"),minutes:read("Minutes"),note:read("Note")}
}
function projectsTimeHtml(data,project){
const archived=!!project.archived
const running=data.running
const elsewhere=data.running_elsewhere
const head='<div class="pj-tt-head-row"><div class="pj-tt-state">'+(running?'<span class="pj-tt-live"></span><span>Timer running since '+projectsEscape(projectsFormatTime(running.started_at))+'</span>':elsewhere?'<span>A timer runs for '+projectsEscape(elsewhere.project_name)+'. Starting here stops it.</span>':'<span>No timer running.</span>')+'</div><div class="pj-card-tools">'+projectsButtonHtml("timer",running?"Stop timer":"Start timer",running?"stop":"play",{small:true,primary:!running,disabled:archived&&!running})+projectsButtonHtml("suggest","Suggest from activity","history",{small:true,disabled:archived})+projectsButtonHtml("export","Export CSV","download",{small:true,disabled:!(data.entries||[]).length})+'</div></div>'
const form=archived?"":'<section class="pj-card"><header class="pj-card-head"><h4 class="pj-card-title">'+projectsIconHtml("add")+'<span>Add time</span></h4></header>'+projectsTimeFormHtml({},"projectsTimeAdd")+'<div class="pj-tt-form-foot"><span class="pj-details-status" id="projectsTimeAddStatus" aria-live="polite"></span>'+projectsButtonHtml("add","Add entry","add",{small:true,primary:true})+'</div></section>'
const entries=(data.entries||[]).map((entry)=>projectsTimeEntryRowHtml(entry,archived)).join("")
return '<div class="pj-tt">'+head+projectsTimeTotalsHtml(data.totals)+form+'<section class="pj-card"><header class="pj-card-head"><h4 class="pj-card-title">'+projectsIconHtml("clock")+'<span>Entries</span><span class="pj-card-count">'+(data.entries||[]).length+'</span></h4><div class="pj-card-tools"><span class="pj-card-note">Operator: '+projectsEscape(data.operator||"Operator")+'</span></div></header><div class="pj-tt-list">'+(entries||'<p class="pj-card-note">No time logged yet. Start the timer, add an entry or let LOYA suggest sessions from the runs and events of this project.</p>')+'</div></section></div>'
}
function projectsTimeLoad(host,project){
projectsTimeState.host=host;projectsTimeState.projectId=project.id
return projectsCall("time_list",[project.id,{tz_offset:projectsTimeOffset()}]).then((data)=>{
if(projectsTimeState.host!==host)return
projectsTimeState.data=data
projectsTimeSetRunning(project,data.running)
projectsKeepFocus(host,()=>{host.innerHTML=projectsTimeHtml(data,project)})
if(projectsState.current&&projectsState.current.id===project.id)projectsTimeRenderHead(projectsState.current)
}).catch((error)=>{host.innerHTML=projectsEmptyHtml(projectsErrorText(error,"Could not load the time entries"),[])})
}
function projectsTimeEdit(entry,host,project){
if(typeof LoyaProfileCard==="undefined")return null
const start=projectsTimeLocalParts(entry.started_at),end=projectsTimeLocalParts(entry.ended_at)
const card=LoyaProfileCard.open({title:"Edit time entry",subtitle:project.name,icon:"clock",size:"sm",className:"pj-tt-card",body:projectsTimeFormHtml({day:start.day,start:start.clock,end:end.clock,note:entry.note},"projectsTimeEdit"),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save",kind:"primary"}],onAction:(id)=>{
if(id!=="save")return
const built=projectsTimeEntryPayload(projectsTimeFormRead(card.body,"projectsTimeEdit"))
if(built.error){card.setStatus(built.error,"error");return}
card.setBusy(true)
projectsCall("time_update",[entry.id,built.payload]).then(()=>{card.setBusy(false);card.close("action");projectsTimeLoad(host,project)}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save"),"error")})
}})
return card
}
function projectsTimeSuggestHtml(sessions){
if(!sessions.length)return '<p class="pj-card-note">No new sessions found. Runs and events of this project that are not covered by a time entry show here, grouped when the gap is under 30 minutes.</p>'
return '<div class="pj-check-list">'+sessions.map((session,index)=>{const start=projectsTimeLocalParts(session.started_at),end=projectsTimeLocalParts(session.ended_at);return '<label class="pj-pick-row"><input type="checkbox" data-session-index="'+index+'" checked><span class="pj-pick-label">'+projectsEscape(projectsFormatDate(start.day)+", "+start.clock+" to "+end.clock)+'</span><span class="pj-pick-detail">'+projectsEscape(projectsTimeDuration(session.seconds)+", "+projectsPlural(session.count,"item"))+'</span></label>'}).join("")+'</div>'
}
function projectsTimeSuggest(host,project){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("time_suggest",[project.id,{tz_offset:projectsTimeOffset()}]).then((data)=>{
const sessions=(data&&data.sessions)||[]
const card=LoyaProfileCard.open({title:"Suggest from activity",subtitle:project.name,icon:"history",size:"md",className:"pj-tt-card",body:'<p class="pj-card-note">Sessions built from the runs and events of each day. Tick the ones to log.</p>'+projectsTimeSuggestHtml(sessions),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"add",label:"Log the ticked sessions",kind:"primary",disabled:!sessions.length}],onAction:(id)=>{
if(id!=="add")return
const picked=Array.from(card.body.querySelectorAll("[data-session-index]:checked")).map((box)=>sessions[Number(box.dataset.sessionIndex)]).filter(Boolean)
if(!picked.length){card.setStatus("Tick at least one session.","error");return}
card.setBusy(true)
projectsCall("time_suggest_apply",[project.id,picked]).then((result)=>{card.setBusy(false);card.close("action");projectsSay("Logged "+projectsPlural(Number(result&&result.added)||0,"session"));projectsTimeLoad(host,project)}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not log the sessions"),"error")})
}})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not build suggestions"),"error");return null})
}
function projectsTimeAction(action,element,host,project){
const data=projectsTimeState.data||{entries:[]}
if(action==="timer")return projectsTimeToggle(project)
if(action==="suggest")return projectsTimeSuggest(host,project)
if(action==="export")return projectsCall("time_export",[project.id]).then((result)=>{if(result)projectsSay("Saved "+projectsPlural(result.count,"entry","entries")+" to "+result.path)}).catch((error)=>projectsSay(projectsErrorText(error,"Export failed"),"error"))
if(action==="add"){
const status=host.querySelector("#projectsTimeAddStatus")
const built=projectsTimeEntryPayload(projectsTimeFormRead(host,"projectsTimeAdd"))
if(built.error){if(status){status.textContent=built.error;status.classList.add("is-error")}return null}
return projectsCall("time_add",[project.id,built.payload]).then(()=>{projectsSay("Time added");return projectsTimeLoad(host,project)}).catch((error)=>{if(status){status.textContent=projectsErrorText(error,"Could not add the entry");status.classList.add("is-error")}})
}
const entry=(data.entries||[]).find((item)=>String(item.id)===String(element.dataset.entryId))
if(!entry)return null
if(action==="edit")return projectsTimeEdit(entry,host,project)
if(action==="delete")return appConfirm("Delete this time entry ("+projectsTimeDuration(entry.seconds)+")?",{okLabel:"Delete",danger:true}).then((yes)=>yes?projectsCall("time_delete",[entry.id]).then(()=>projectsTimeLoad(host,project)):null).catch((error)=>projectsSay(projectsErrorText(error,"Could not delete the entry"),"error"))
return null
}
function projectsTimeMount(container,project){
container.innerHTML='<p class="pj-card-note">Loading the time entries...</p>'
const click=(event)=>{
const button=event.target.closest("[data-pj-act],[data-pj-tt]")
if(!button||button.disabled)return
projectsTimeAction(button.dataset.pjAct||button.dataset.pjTt,button,container,project)
}
container.addEventListener("click",click)
projectsTimeLoad(container,project)
return ()=>{container.removeEventListener("click",click);if(projectsTimeState.host===container)projectsTimeState.host=null}
}
if(typeof LoyaExtensions!=="undefined"&&LoyaExtensions)LoyaExtensions.register("projects.tabs",{id:"time",label:"Time",icon:"clock",order:20,mount:projectsTimeMount})
if(typeof module!=="undefined"&&module.exports)module.exports={projectsTimeElapsed,projectsTimeRunningFor,projectsTimeDuration,projectsTimeClock,projectsTimeLocalIso,projectsTimeLocalParts,projectsTimeEntryPayload,projectsTimeHtml,projectsTimeTotalsHtml,projectsTimeEntryRowHtml,projectsTimeSuggestHtml,projectsTimeMount,projectsTimeState}
