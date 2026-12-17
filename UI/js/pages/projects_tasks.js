const PROJECTS_TASK_SCOPES=[["mine","Assigned to me"],["by_me","Assigned by me"],["team","Team"]]
const PROJECTS_TASK_STATES=[["open","Open"],["done","Closed"],["all","All"]]
const PROJECTS_TASK_KIND_ICONS={finding:"report",task:"checklist",host:"target"}
const PROJECTS_TASK_EMPTY={mine:{open:"Nothing is assigned to you. Open a project, go to its Assign tab and take an item, or wait for a teammate to send you one over team chat.",done:"No closed tasks yet.",all:"Nothing was assigned to you yet."},by_me:{open:"You have no open assignments with teammates. Open a project and use its Assign tab to hand out findings, checklist tasks and hosts.",done:"No closed assignments yet.",all:"You have not assigned anything to a teammate yet."},team:{open:"No open tasks between your teammates in the rooms you share.",done:"No closed team tasks yet.",all:"No team tasks were seen in the rooms you share."}}
const PROJECTS_TASK_SEVERITIES=["critical","high","medium","low","info"]
const projectsTasksState={scope:"mine",state:"open",data:null,error:"",token:0}
function projectsTasksChat(){return typeof LoyaTeamChat!=="undefined"&&LoyaTeamChat?LoyaTeamChat:null}
function projectsTasksDetailHtml(item){
const detail=String(item.detail||"")
if(!detail)return ""
const severity=item.kind==="finding"&&PROJECTS_TASK_SEVERITIES.indexOf(detail.toLowerCase())>=0?detail.toLowerCase():""
return '<span class="pj-chip'+(severity?" pj-tk-sev":"")+'"'+(severity?' data-sev="'+severity+'"':"")+'>'+projectsEscape(severity?severity.charAt(0).toUpperCase()+severity.slice(1):detail)+'</span>'
}
function projectsTasksDueHtml(item){
if(!item.due)return ""
return '<span class="pj-chip pj-tk-due'+(item.overdue?" is-overdue":"")+'" title="'+(item.overdue?"Overdue":"Due date")+'"><i class="icon icon-clock" aria-hidden="true"></i>'+projectsEscape((item.overdue?"Overdue, ":"Due ")+(projectsFormatDate(item.due)||item.due))+'</span>'
}
function projectsTasksPeopleText(item){
if(item.mine)return item.assigner.self?"Taken by you":"From "+item.assigner.label
if(item.origin==="own")return "To "+item.assignee.label
return item.assigner.label+" to "+item.assignee.label
}
function projectsTasksStateHtml(item){
if(item.state==="open"&&item.sendable)return '<span class="pj-chip pj-tk-state is-local" title="Not sent yet. It stays on this device until you press Send.">Not sent</span>'
if(item.state==="unassigned"&&item.sendable)return '<span class="pj-chip pj-tk-state is-local" title="The teammate was not told yet. Press Send.">Withdrawn, not sent</span>'
if(item.state==="open")return ""
return '<span class="pj-chip pj-tk-state is-'+projectsEscape(item.state)+'">'+projectsEscape(item.state_label)+'</span>'
}
function projectsTasksActionHtml(action,uid,label,icon,title){return '<button type="button" class="pj-btn pj-btn-small" data-tk-act="'+action+'" data-tk-uid="'+projectsEscape(uid)+'"'+(title?' title="'+projectsEscape(title)+'"':"")+'><i class="icon icon-'+icon+'" aria-hidden="true"></i><span>'+projectsEscape(label)+'</span></button>'}
function projectsTasksActionsHtml(item){
const out=[]
if(item.sendable)out.push(projectsTasksActionHtml("send",item.uid,"Send","send","Send it to "+item.assignee.label+" over team chat"))
if(item.can_finish&&item.state==="open")out.push(projectsTasksActionHtml("done",item.uid,"Done","check","Mark this task done"))
if(item.can_finish&&item.state==="done")out.push(projectsTasksActionHtml("reopen",item.uid,"Reopen","refresh","Open this task again"))
if(item.can_unassign)out.push(projectsTasksActionHtml("unassign",item.uid,"Withdraw","close","Take this assignment back"))
if(item.can_remove&&item.state!=="open")out.push(projectsTasksActionHtml("remove",item.uid,"Remove","trash","Remove it from this list"))
return out.join("")
}
function projectsTasksRowHtml(item,options){
const project=item.project||{}
const showProject=!(options&&options.hideProject)
const projectHtml=!showProject?"":project.local?'<button type="button" class="pj-tk-project '+projectsColorClass(project.color)+'" data-tk-project="'+projectsEscape(project.id)+'" title="Open the project"><span class="pj-dot" aria-hidden="true"></span><span>'+projectsEscape(project.name||"Project")+'</span></button>':'<span class="pj-tk-project is-remote" title="This project is not on this device"><span class="pj-dot" aria-hidden="true"></span><span>'+projectsEscape(project.name||"Project of a teammate")+'</span></span>'
return '<article class="pj-tk-row is-'+projectsEscape(item.state)+(item.overdue?" is-overdue":"")+'" data-tk-row="'+projectsEscape(item.uid)+'"><span class="pj-tk-kind" title="'+projectsEscape(item.kind_label)+'"><i class="icon icon-'+(PROJECTS_TASK_KIND_ICONS[item.kind]||"checklist")+'" aria-hidden="true"></i></span><div class="pj-tk-main"><div class="pj-tk-line"><span class="pj-tk-title">'+projectsEscape(item.title)+'</span>'+projectsTasksDetailHtml(item)+projectsTasksDueHtml(item)+projectsTasksStateHtml(item)+'</div><div class="pj-tk-meta"><span class="pj-tk-kind-label">'+projectsEscape(item.kind_label)+'</span>'+projectHtml+'<span class="pj-tk-people"><i class="icon icon-user" aria-hidden="true"></i>'+projectsEscape(projectsTasksPeopleText(item))+'</span></div>'+(item.note?'<p class="pj-tk-note">'+projectsEscape(item.note)+'</p>':"")+'</div><div class="pj-tk-actions">'+projectsTasksActionsHtml(item)+'</div></article>'
}
function projectsTasksHintHtml(team){
if(!team||!team.hint)return ""
const chat=team.chat||{}
const button=chat.encryption?'<button type="button" class="pj-btn pj-btn-small" data-tk-act="chat-settings"><i class="icon icon-settings" aria-hidden="true"></i><span>Team chat settings</span></button>':""
return '<p class="pj-card-note pj-tk-hint" role="note"><i class="icon icon-users" aria-hidden="true"></i><span>'+projectsEscape(team.hint)+'</span>'+button+'</p>'
}
function projectsTasksListHtml(state){
if(state.error)return '<div class="pj-view-empty">'+projectsEmptyHtml(state.error,[])+'</div>'
if(!state.data)return '<p class="pj-card-note pj-view-loading">Loading the tasks...</p>'
if(!state.data.items.length)return '<div class="pj-view-empty">'+projectsEmptyHtml((PROJECTS_TASK_EMPTY[state.scope]||PROJECTS_TASK_EMPTY.mine)[state.state]||"",[])+'</div>'
return '<div class="pj-tk-list">'+state.data.items.map((item)=>projectsTasksRowHtml(item)).join("")+'</div>'
}
function projectsTasksSegmentHtml(name,entries,current,counts){return '<div class="pj-segment" role="group" aria-label="'+name+'">'+entries.map(([id,label])=>'<button type="button" class="'+(id===current?"is-on":"")+'" data-tk-'+name+'="'+id+'" aria-pressed="'+(id===current?"true":"false")+'">'+projectsEscape(label)+(counts&&counts[id]?'<span class="pj-card-count">'+Number(counts[id])+'</span>':"")+'</button>').join("")+'</div>'}
function projectsTasksHtml(state){
const counts=state.data&&state.data.counts
return '<div class="pj-tk"><div class="pj-ll-bar"><h3 class="pj-cal-title">My tasks</h3>'+projectsTasksSegmentHtml("scope",PROJECTS_TASK_SCOPES,state.scope,counts)+projectsTasksSegmentHtml("state",PROJECTS_TASK_STATES,state.state,null)+'<span class="pj-card-note" id="projectsTasksCount">'+(state.data?projectsPlural(state.data.count,"task"):"")+'</span></div>'+projectsTasksHintHtml(state.data&&state.data.team)+'<div class="pj-ll-body" id="projectsTasksBody">'+projectsTasksListHtml(state)+'</div></div>'
}
function projectsTasksBadge(count){
if(typeof document==="undefined")return
const button=document.querySelector('#projectsViewSwitch [data-pj-view="tasks"]')
if(!button)return
let badge=button.querySelector(".pj-card-count")
if(!count){if(badge)badge.remove();return}
if(!badge){badge=document.createElement("span");badge.className="pj-card-count";button.appendChild(badge)}
badge.textContent=String(count)
badge.setAttribute("aria-label",projectsPlural(count,"open task"))
}
function projectsTasksDraw(){
const panel=typeof document!=="undefined"?document.getElementById("projectsViewPanel"):null
if(!panel||projectsCalendarState.view!=="tasks")return
projectsKeepFocus(panel,()=>{panel.innerHTML=projectsTasksHtml(projectsTasksState)})
}
function projectsTasksLoad(){
const state=projectsTasksState,token=++state.token
return projectsCall("assignments_list",[state.scope,state.state]).then((data)=>{
if(token!==state.token)return
state.error="";state.data=data&&Array.isArray(data.items)?data:{items:[],count:0,counts:{}}
projectsTasksBadge(state.data.counts&&state.data.counts.mine)
projectsTasksDraw()
}).catch((error)=>{
if(token!==state.token)return
state.data=null;state.error=projectsErrorText(error,"Could not load the tasks")
projectsTasksDraw()
})
}
function projectsTasksShow(panel){
panel.innerHTML=projectsTasksHtml(projectsTasksState)
return projectsTasksLoad()
}
function projectsTasksRefreshBadge(){return projectsCall("assignments_list",["mine","open"]).then((data)=>projectsTasksBadge(data&&data.counts&&data.counts.mine)).catch(()=>{})}
function projectsTasksAfter(result,message){
if(result&&result.hint)projectsSay(result.hint,"warning")
else projectsSay(message)
return result
}
function projectsTasksRun(action,uid){
if(action==="chat-settings"){const chat=projectsTasksChat();if(chat&&typeof chat.openSettings==="function")chat.openSettings();return Promise.resolve(null)}
if(action==="done")return projectsCall("assignment_state",[uid,"done"]).then((result)=>projectsTasksAfter(result,"Task marked done"))
if(action==="reopen")return projectsCall("assignment_state",[uid,"open"]).then((result)=>projectsTasksAfter(result,"Task opened again"))
if(action==="send")return projectsCall("assignment_send",[uid]).then((result)=>projectsTasksAfter(result,"Sent over team chat"))
if(action==="remove")return projectsCall("assignment_remove",[uid]).then(()=>projectsSay("Removed"))
if(action==="unassign")return appConfirm("Withdraw this assignment?",{okLabel:"Withdraw",danger:true}).then((yes)=>yes?projectsCall("assignment_unassign",[uid]).then((result)=>projectsTasksAfter(result,"Assignment withdrawn")):null)
return Promise.resolve(null)
}
function projectsTasksClick(event,reload){
const button=event.target.closest("[data-tk-act]")
if(button){
button.disabled=true
projectsTasksRun(button.dataset.tkAct,button.dataset.tkUid||"").catch((error)=>projectsSay(projectsErrorText(error,"That did not work"),"error")).then(()=>{button.disabled=false;return reload()})
return true
}
const project=event.target.closest("[data-tk-project]")
if(project&&typeof LoyaProjects!=="undefined"){projectsViewSet("projects");LoyaProjects.open(Number(project.dataset.tkProject),"ext-assign");return true}
return false
}
function projectsAssignChipHtml(assignment){
if(!assignment)return '<span class="pj-tk-nobody">Nobody</span>'
return '<span class="pj-chip pj-chip-accent pj-tk-who" title="'+projectsEscape(projectsTasksPeopleText(assignment))+'"><i class="icon icon-user" aria-hidden="true"></i>'+projectsEscape(assignment.assignee.label)+'</span>'+projectsTasksDueHtml(assignment)+projectsTasksStateHtml(assignment)
}
function projectsAssignItemHtml(item,archived){
const assignment=item.assignment
const mayChange=!archived&&(!assignment||assignment.origin==="own")
return '<div class="pj-tk-item'+(item.closed?" is-closed":"")+'"><div class="pj-tk-item-text"><span class="pj-tk-title">'+projectsEscape(item.title)+'</span>'+projectsTasksDetailHtml(item)+(item.group?'<span class="pj-tk-group">'+projectsEscape(item.group)+'</span>':"")+'</div><div class="pj-tk-item-who">'+projectsAssignChipHtml(assignment)+'</div>'+(mayChange?'<button type="button" class="pj-btn pj-btn-small" data-tk-assign="'+projectsEscape(item.kind)+'" data-tk-ref="'+projectsEscape(item.ref)+'" aria-haspopup="dialog">'+(assignment?"Change":"Assign")+'</button>':'<span class="pj-tk-item-gap"></span>')+'</div>'
}
function projectsAssignGroupHtml(group,archived){
const empty={finding:"No findings yet. Link a report with findings to this project.",task:"No checklist tasks yet. Add tasks on the Overview tab.",host:"No hosts yet. Link target profiles to this project."}
const assigned=group.items.filter((item)=>item.assignment).length
return '<section class="pj-card pj-tk-group-card"><header class="pj-card-head"><h4 class="pj-card-title"><i class="icon icon-'+(PROJECTS_TASK_KIND_ICONS[group.kind]||"checklist")+'" aria-hidden="true"></i><span>'+projectsEscape(group.label)+'s</span><span class="pj-card-count">'+group.items.length+'</span></h4>'+(assigned?'<span class="pj-card-note">'+assigned+' assigned</span>':"")+'</header><div class="pj-card-body">'+(group.items.length?group.items.map((item)=>projectsAssignItemHtml(item,archived)).join(""):'<p class="pj-card-note">'+empty[group.kind]+'</p>')+'</div></section>'
}
function projectsAssignHtml(view,error){
if(error)return '<p class="pj-card-note is-error">'+projectsEscape(error)+'</p>'
if(!view)return '<p class="pj-card-note">Loading the assignments...</p>'
const archived=!!(view.project&&view.project.archived)
const others=view.others&&view.others.length?'<section class="pj-card pj-tk-group-card"><header class="pj-card-head"><h4 class="pj-card-title"><i class="icon icon-users" aria-hidden="true"></i><span>From teammates and history</span><span class="pj-card-count">'+view.others.length+'</span></h4></header><div class="pj-tk-list">'+view.others.map((item)=>projectsTasksRowHtml(item,{hideProject:true})).join("")+'</div></section>':""
return '<div class="pj-tk-assign"><p class="pj-card-note">Hand out the findings, checklist tasks and hosts of this project. A teammate is a paired team chat device: the assignment travels over team chat and shows in their My tasks view.</p>'+projectsTasksHintHtml(view.team)+view.groups.map((group)=>projectsAssignGroupHtml(group,archived)).join("")+others+'</div>'
}
function projectsAssignFind(view,kind,ref){
const group=((view&&view.groups)||[]).find((entry)=>entry.kind===kind)
return group?group.items.find((item)=>String(item.ref)===String(ref))||null:null
}
function projectsAssignFormHtml(item,team){
const current=item.assignment
const people=((team&&team.people)||[]).map((person)=>'<option value="'+projectsEscape(person.id)+'"'+(current&&current.assignee.id===person.id?" selected":"")+'>'+projectsEscape(person.label+(person.self?"":person.online?" (online)":" (offline)"))+'</option>').join("")
return '<div class="pj-form pj-tk-form"><label class="pj-field"><span class="pj-field-label">Assign to</span><select class="pf-select" data-tk-field="assignee">'+people+'</select></label><label class="pj-field"><span class="pj-field-label">Due date (optional)</span><input type="date" class="pf-input" data-tk-field="due" value="'+projectsEscape(current?current.due:"")+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Note (optional)</span><textarea class="pf-textarea" data-tk-field="note" rows="3" maxlength="2000" placeholder="What to do, where to start, what to watch for.">'+projectsEscape(current?current.note:"")+'</textarea></label><p class="pj-card-note is-wide" data-tk-form-hint>'+projectsEscape((team&&team.hint)||"")+'</p></div>'
}
function projectsAssignOpen(project,item,team,onDone){
if(!project||!item||typeof LoyaProfileCard==="undefined")return null
const current=item.assignment
const actions=[{id:"cancel",label:"Cancel",kind:"ghost"}].concat(current?[{id:"unassign",label:"Withdraw",kind:"danger"}]:[],[{id:"assign",label:current?"Save":"Assign",kind:"primary"}])
const fail=(error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the assignment"),"error")}
const finish=(result,message)=>{card.setBusy(false);card.close("action");projectsTasksAfter(result,message);if(typeof onDone==="function")onDone();projectsTasksRefreshBadge()}
const card=LoyaProfileCard.open({title:"Assign "+item.kind_label,subtitle:item.title,icon:"users",size:"md",className:"pj-tk-card",body:projectsAssignFormHtml(Object.assign({},item),team),initialFocus:'[data-tk-field="assignee"]',actions,onAction:(id)=>{
if(id==="unassign"){card.setBusy(true);projectsCall("assignment_unassign",[current.uid]).then((result)=>finish(result,"Assignment withdrawn")).catch(fail);return}
if(id!=="assign")return
const read=(name)=>{const field=card.body.querySelector('[data-tk-field="'+name+'"]');return field?String(field.value||""):""}
card.setBusy(true)
projectsCall("assignment_assign",[project.id,{kind:item.kind,ref:item.ref,assignee:read("assignee")||"self",due:read("due"),note:read("note")}]).then((result)=>finish(result,"Assigned to "+((result&&result.assignment&&result.assignment.assignee.label)||"you"))).catch(fail)
}})
return card
}
function projectsAssignMount(host,project){
let alive=true,view=null,token=0
const draw=(error)=>{if(alive)projectsKeepFocus(host,()=>{host.innerHTML=projectsAssignHtml(view,error||"")})}
const load=()=>{
const mine=++token
return projectsCall("assignments",[project.id]).then((data)=>{if(!alive||mine!==token)return;view=data;draw()}).catch((error)=>{if(alive&&mine===token)draw(projectsErrorText(error,"Could not load the assignments"))})
}
const onClick=(event)=>{
const assign=event.target.closest("[data-tk-assign]")
if(assign){
const item=projectsAssignFind(view,assign.dataset.tkAssign,assign.dataset.tkRef)
if(item)projectsAssignOpen(project,Object.assign({kind_label:(view.groups.find((group)=>group.kind===item.kind)||{}).label||"item"},item),view.team,load)
return
}
projectsTasksClick(event,()=>{projectsTasksRefreshBadge();return load()})
}
host.classList.add("pj-tk-host")
host.addEventListener("click",onClick)
const chat=projectsTasksChat()
const offs=chat&&typeof chat.on==="function"?[chat.on("task",()=>load())]:[]
draw()
load()
return ()=>{alive=false;host.removeEventListener("click",onClick);offs.forEach((off)=>{if(typeof off==="function")off()})}
}
function projectsAssignRegister(registry){
if(!registry||typeof registry.register!=="function")return false
registry.register("projects.tabs",{id:"assign",label:"Assign",icon:"users",order:60,mount:projectsAssignMount})
return true
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&document.addEventListener){
projectsAssignRegister(window.LoyaExtensions)
document.addEventListener("click",(event)=>{
if(!event.target||typeof event.target.closest!=="function"||projectsCalendarState.view!=="tasks"||!event.target.closest("#projectsViewPanel .pj-tk"))return
const scope=event.target.closest("[data-tk-scope]"),state=event.target.closest("[data-tk-state]")
if(scope){projectsTasksState.scope=scope.dataset.tkScope;projectsTasksState.data=null;projectsTasksDraw();projectsTasksLoad();return}
if(state){projectsTasksState.state=state.dataset.tkState;projectsTasksState.data=null;projectsTasksDraw();projectsTasksLoad();return}
projectsTasksClick(event,projectsTasksLoad)
})
document.addEventListener("loya:page-shown",(event)=>{if(event.detail&&event.detail.page==="projects")projectsTasksRefreshBadge()})
const chat=projectsTasksChat()
if(chat&&typeof chat.on==="function")chat.on("task",()=>{if(typeof projectsPageVisible==="function"&&!projectsPageVisible())return;if(projectsCalendarState.view==="tasks")projectsTasksLoad();else projectsTasksRefreshBadge()})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_TASK_SCOPES,PROJECTS_TASK_STATES,PROJECTS_TASK_EMPTY,projectsTasksState,projectsTasksDetailHtml,projectsTasksDueHtml,projectsTasksPeopleText,projectsTasksStateHtml,projectsTasksActionsHtml,projectsTasksRowHtml,projectsTasksHintHtml,projectsTasksListHtml,projectsTasksHtml,projectsAssignChipHtml,projectsAssignItemHtml,projectsAssignGroupHtml,projectsAssignHtml,projectsAssignFind,projectsAssignFormHtml,projectsAssignMount,projectsAssignRegister}
