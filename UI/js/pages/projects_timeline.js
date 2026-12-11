const PROJECTS_TIMELINE_PAGE=100
const PROJECTS_TIMELINE_ICONS={runs:"command-line",evidence:"image",reports:"report",milestones:"star"}
const PROJECTS_TIMELINE_KIND_ICONS={created:"add",status:"refresh",link:"link",unlink:"close",entry:"edit",report_status:"report",milestone:"star",closeout:"checklist",osint_import:"globe",osint_review:"check"}
const projectsTimelineState={projectId:null,entries:[],filter:"all",loading:false,more:false,error:""}
function projectsTimelineIcon(entry){return PROJECTS_TIMELINE_KIND_ICONS[entry.kind]||PROJECTS_TIMELINE_ICONS[projectsTimelineGroup(entry)]||"clock"}
function projectsTimelineCanDelete(entry){return !!(entry&&entry.id&&(entry.kind==="milestone"||entry.kind==="entry"))}
function projectsTimelineRowHtml(entry,archivedProject){
const group=projectsTimelineGroup(entry)
const source=entry.source&&entry.source!=="user"&&entry.source!=="system"?'<span class="pj-chip">'+projectsEscape(entry.source==="ai"?"by AI":entry.source)+'</span>':""
const remove=!archivedProject&&projectsTimelineCanDelete(entry)?'<button type="button" class="pj-icon-btn is-danger" data-pj-tl="delete" data-event-id="'+projectsEscape(entry.id)+'" title="Delete this entry" aria-label="'+projectsEscape("Delete entry "+(entry.title||""))+'">'+projectsIconHtml("trash")+'</button>':""
return '<div class="pj-tl-row pj-tl-'+projectsEscape(group)+(entry.kind==="milestone"?" is-milestone":"")+'"><span class="pj-tl-time">'+projectsEscape(projectsFormatTime(entry.ts))+'</span><span class="pj-tl-icon">'+projectsIconHtml(projectsTimelineIcon(entry))+'</span><div class="pj-tl-text"><span class="pj-tl-title">'+projectsEscape(entry.title)+source+'</span>'+(entry.detail?'<span class="pj-tl-detail">'+projectsEscape(entry.detail)+'</span>':"")+'</div>'+remove+'</div>'
}
function projectsTimelineBodyHtml(entries,filter,archivedProject,now){
const shown=(entries||[]).filter((entry)=>projectsTimelineMatches(entry,filter))
if(!shown.length)return '<p class="pj-card-note">'+(entries&&entries.length?"Nothing of this kind yet.":"The timeline fills as you link items, change the status, run commands in bound tabs and add milestones.")+'</p>'
return projectsTimelineDays(shown,now).map((day)=>'<div class="pj-tl-day"><h5 class="pj-tl-day-label">'+projectsEscape(day.label)+'</h5>'+day.entries.map((entry)=>projectsTimelineRowHtml(entry,archivedProject)).join("")+'</div>').join("")
}
function projectsTimelineToolbarHtml(filter,archivedProject){
const filters='<div class="pj-segment" role="group" aria-label="Show">'+PROJECTS_TIMELINE_FILTERS.map(([id,label])=>'<button type="button" data-pj-tl-filter="'+id+'"'+(id===filter?' class="is-on" aria-pressed="true"':' aria-pressed="false"')+'>'+projectsEscape(label)+'</button>').join("")+'</div>'
const adds=archivedProject?"":'<div class="pj-card-tools">'+projectsButtonHtml("add-milestone","Add milestone","star",{small:true})+projectsButtonHtml("add-entry","Add entry","edit",{small:true})+'</div>'
return '<div class="pj-tl-toolbar">'+filters+adds+'</div>'
}
function projectsTimelineLoad(reset){
const project=projectsState.current
if(!project)return Promise.resolve()
if(reset||projectsTimelineState.projectId!==project.id){projectsTimelineState.projectId=project.id;projectsTimelineState.entries=[];projectsTimelineState.more=false;projectsTimelineState.error=""}
const last=projectsTimelineState.entries[projectsTimelineState.entries.length-1]
projectsTimelineState.loading=true
return projectsCall("timeline",[project.id,reset||!last?"":String(last.ts||""),PROJECTS_TIMELINE_PAGE,null]).then((rows)=>{
if(projectsTimelineState.projectId!==project.id)return
const list=Array.isArray(rows)?rows:[]
projectsTimelineState.entries=projectsTimelineState.entries.concat(list)
projectsTimelineState.more=list.length>=PROJECTS_TIMELINE_PAGE
projectsTimelineState.loading=false
}).catch((error)=>{projectsTimelineState.loading=false;projectsTimelineState.error=projectsErrorText(error,"Could not load the timeline")})
}
function projectsTimelineDraw(host){
const project=projectsState.current
if(!host||!project)return
const body=projectsTimelineState.error?'<p class="pj-card-note is-error">'+projectsEscape(projectsTimelineState.error)+'</p>':projectsTimelineState.loading&&!projectsTimelineState.entries.length?'<p class="pj-card-note">Loading the timeline...</p>':projectsTimelineBodyHtml(projectsTimelineState.entries,projectsTimelineState.filter,!!project.archived)
projectsKeepFocus(host,()=>{host.innerHTML=projectsTimelineToolbarHtml(projectsTimelineState.filter,!!project.archived)+'<div class="pj-timeline" aria-busy="'+(projectsTimelineState.loading?"true":"false")+'">'+body+'</div>'+(projectsTimelineState.more?'<div class="pj-tl-more">'+projectsButtonHtml("more","Show older","history",{small:true})+'</div>':"")})
}
function projectsTimelineOpenAdd(kind){
const project=projectsState.current
if(!project||typeof LoyaProfileCard==="undefined")return null
if(project.archived){projectsSay("Restore the project to edit it","error");return null}
const milestone=kind==="milestone"
const body='<div class="pj-form"><label class="pj-field"><span>Title</span><input type="text" class="pf-input" id="projectsEventTitle" maxlength="'+PROJECTS_LIMITS.eventTitle+'" autocomplete="off" placeholder="'+(milestone?"Kick-off call done":"Client asked to pause scans until 14:00")+'"></label><label class="pj-field"><span>Details</span><textarea class="pf-textarea" id="projectsEventDetail" rows="4" maxlength="'+PROJECTS_LIMITS.eventDetail+'"></textarea></label></div>'
const card=LoyaProfileCard.open({title:milestone?"Add milestone":"Add entry",subtitle:project.name,icon:milestone?"star":"edit",size:"sm",className:"pj-event-card",body,initialFocus:"#projectsEventTitle",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"add",label:"Add",kind:"primary"}],onAction:(id)=>{if(id==="add")submit()}})
const submit=()=>{
const title=String(card.body.querySelector("#projectsEventTitle").value||"").trim()
const detail=String(card.body.querySelector("#projectsEventDetail").value||"")
if(!title){card.setStatus("Give it a title.","error");return}
card.setBusy(true)
projectsCall("event_add",[project.id,{kind:milestone?"milestone":"entry",title,detail}]).then(()=>{card.setBusy(false);card.close("action");projectsNotify("event",project);return projectsTimelineRefresh()}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not add it"),"error")})
}
return card
}
function projectsTimelineRefresh(){
const host=document.querySelector("#projectsTabPanel .pj-tl-host")
return projectsTimelineLoad(true).then(()=>projectsTimelineDraw(host))
}
function projectsTimelineDelete(eventId){
return appConfirm("Delete this timeline entry?",{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return null
return projectsCall("event_delete",[Number(eventId)]).then(()=>projectsTimelineRefresh())
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not delete the entry"),"error"))
}
function projectsTimelineRender(panel,state){
if(!state.current){panel.innerHTML="";return}
const host=document.createElement("div")
host.className="pj-tl-host"
panel.innerHTML=""
panel.appendChild(host)
projectsTimelineState.loading=true
projectsTimelineDraw(host)
projectsTimelineLoad(true).then(()=>{if(host.isConnected)projectsTimelineDraw(host)})
host.addEventListener("click",(event)=>{
const filter=event.target.closest("[data-pj-tl-filter]")
if(filter){projectsTimelineState.filter=filter.dataset.pjTlFilter;projectsTimelineDraw(host);return}
const remove=event.target.closest('[data-pj-tl="delete"]')
if(remove){projectsTimelineDelete(remove.dataset.eventId);return}
const action=event.target.closest("[data-pj-act]")
if(!action||action.disabled)return
if(action.dataset.pjAct==="add-milestone")projectsTimelineOpenAdd("milestone")
else if(action.dataset.pjAct==="add-entry")projectsTimelineOpenAdd("entry")
else if(action.dataset.pjAct==="more"){action.disabled=true;projectsTimelineLoad(false).then(()=>projectsTimelineDraw(host))}
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsTimelineState,projectsTimelineIcon,projectsTimelineCanDelete,projectsTimelineRowHtml,projectsTimelineBodyHtml,projectsTimelineToolbarHtml}
