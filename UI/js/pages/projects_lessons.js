const PROJECTS_LESSON_FIELDS=[["worked","What worked","Approaches, tools and habits worth repeating."],["not_worked","What did not work","Dead ends, delays and things to change next time."],["tools","Tools to add","Tools, wordlists, templates or scripts missing on this engagement."]]
const PROJECTS_LESSONS_NOTE="Internal only. Lessons stay in this encrypted database and are never part of client reports, the close-out record or project export files."
const projectsLessonsState={query:"",allWorkspaces:false,data:null,error:"",token:0,timer:null}
function projectsLessonsHours(seconds){const hours=Math.round((Number(seconds)||0)/36)/100;return hours?String(hours):""}
function projectsLessonsSeconds(text){
const clean=String(text===undefined||text===null?"":text).trim().replace(",",".")
if(!clean)return 0
const hours=Number(clean)
return Number.isFinite(hours)&&hours>=0?Math.round(hours*3600):null
}
function projectsLessonsPhaseRowsHtml(view){
const suggestion={}
;((view&&view.suggestion)||[]).forEach((row)=>{suggestion[row.phase]=row})
return ((view&&view.phase_time)||[]).map((row)=>{
const tracked=suggestion[row.phase]&&suggestion[row.phase].seconds?suggestion[row.phase]:null
return '<label class="pj-ll-phase"><span class="pj-ll-phase-name">'+projectsEscape(row.label)+'</span><input type="text" class="pf-input" inputmode="decimal" data-ll-phase="'+projectsEscape(row.phase)+'" value="'+projectsEscape(projectsLessonsHours(row.seconds))+'" placeholder="0" aria-label="'+projectsEscape("Hours for "+row.label)+'"><span class="pj-ll-phase-unit">h</span><span class="pj-ll-phase-tracked">'+(tracked?"tracked "+projectsEscape(tracked.text):"")+'</span></label>'
}).join("")
}
function projectsLessonsFormHtml(view){
const fields=PROJECTS_LESSON_FIELDS.map(([id,label,hint])=>'<label class="pj-field is-wide"><span class="pj-field-label">'+label+'</span><textarea class="pf-textarea" data-ll-field="'+id+'" rows="4" maxlength="8000" placeholder="'+projectsEscape(hint)+'">'+projectsEscape((view&&view[id])||"")+'</textarea></label>').join("")
const tracked=view&&view.tracked_seconds?'<button type="button" class="pj-btn pj-btn-small" data-ll-act="use-tracked"><i class="icon icon-clock"></i><span>Use tracked time ('+projectsEscape(view.tracked_text)+')</span></button>':'<span class="pj-card-note">No tracked time on this project yet. Type the hours by hand.</span>'
return '<div class="pj-ll-form"><p class="pj-card-note pj-ll-private"><i class="icon icon-lock" aria-hidden="true"></i>'+PROJECTS_LESSONS_NOTE+'</p><div class="pj-form">'+fields+'</div><section class="pj-ll-time"><header class="pj-ll-time-head"><b>Time per phase</b>'+tracked+'</header><p class="pj-card-note">Tracked time is split by the checklist phase that was still open when each time entry started. Adjust the hours as needed.</p><div class="pj-ll-phases">'+projectsLessonsPhaseRowsHtml(view)+'</div></section></div>'
}
function projectsLessonsRead(root){
const payload={phase_time:{}}
let error=""
PROJECTS_LESSON_FIELDS.forEach(([id])=>{const field=root.querySelector('[data-ll-field="'+id+'"]');payload[id]=field?String(field.value||""):""})
root.querySelectorAll("[data-ll-phase]").forEach((input)=>{
const seconds=projectsLessonsSeconds(input.value)
if(seconds===null)error="Use a number of hours, like 6 or 2.5."
else if(seconds)payload.phase_time[input.dataset.llPhase]=seconds
})
const empty=!PROJECTS_LESSON_FIELDS.some(([id])=>payload[id].trim())&&!Object.keys(payload.phase_time).length
return {payload,error:error||(empty?"Write at least one lesson or one phase time.":"")}
}
function projectsLessonsOpen(project,onSaved){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("lessons_get",[project.id]).then((view)=>{
const actions=[{id:"cancel",label:"Cancel",kind:"ghost"}].concat(view.recorded?[{id:"delete",label:"Delete",kind:"danger"}]:[],[{id:"save",label:"Save lessons",kind:"primary"}])
const done=(message)=>{card.setBusy(false);card.close("action");projectsSay(message);if(typeof onSaved==="function")onSaved();if(projectsCalendarState.view==="lessons")projectsLessonsLoad()}
const card=LoyaProfileCard.open({title:"Lessons learned",subtitle:view.project.name,icon:"checklist",size:"lg",className:"pj-ll-card",body:projectsLessonsFormHtml(view),initialFocus:'[data-ll-field="worked"]',actions,onAction:(id)=>{
if(id==="delete"){appConfirm("Delete the lessons learned of "+view.project.name+"?",{okLabel:"Delete",danger:true}).then((yes)=>{if(!yes)return null;card.setBusy(true);return projectsCall("lessons_delete",[project.id]).then(()=>done("Lessons deleted"))}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not delete the lessons"),"error")});return}
if(id!=="save")return
const read=projectsLessonsRead(card.body)
if(read.error){card.setStatus(read.error,"error");return}
card.setBusy(true)
projectsCall("lessons_save",[project.id,read.payload]).then(()=>done("Lessons saved")).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the lessons"),"error")})
}})
card.body.addEventListener("click",(event)=>{
if(!event.target.closest('[data-ll-act="use-tracked"]'))return
;(view.suggestion||[]).forEach((row)=>{const input=card.body.querySelector('[data-ll-phase="'+row.phase+'"]');if(input)input.value=projectsLessonsHours(row.seconds)})
})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not open the lessons"),"error");return null})
}
function projectsLessonsCloseoutHtml(view,ui){
const project=(view&&view.project)||{}
const known=ui.lessons&&ui.lessons.projectId===project.id?ui.lessons:null
if(!known&&ui.lessonsLoading!==project.id&&typeof projectsCall==="function"){
ui.lessonsLoading=project.id
projectsCall("lessons_get",[project.id]).then((found)=>{ui.lessons={projectId:project.id,recorded:!!found.recorded,updated:found.updated_at,total:found.total_text,tracked:found.tracked_text};ui.lessonsLoading=null;if(typeof projectsCloseoutDraw==="function")projectsCloseoutDraw()}).catch(()=>{ui.lessons={projectId:project.id,recorded:false,failed:true};ui.lessonsLoading=null})
}
const state=!known?'<span class="pj-co-step-state">Checking...</span>':known.recorded?'<span class="pj-co-step-state is-done">Recorded '+projectsEscape(projectsLessonsDate(known.updated))+(known.total&&known.total!=="0 h"?", "+projectsEscape(known.total)+" by phase":"")+'</span>':'<span class="pj-co-step-state">Not written yet'+(known.tracked&&known.tracked!=="0 h"?", "+projectsEscape(known.tracked)+" tracked":"")+'</span>'
return '<section class="pj-ll-closeout"><div class="pj-ll-closeout-text"><b>Lessons learned</b><p class="pj-card-note">Before you archive: what worked, what did not, tools to add and the time per phase. Internal only, never in client reports or in this close-out record.</p></div>'+state+'<button type="button" class="pf-button pf-button-ghost" data-pj-co="lessons">'+(known&&known.recorded?"Edit lessons":"Write lessons")+'</button></section>'
}
function projectsLessonsLocalDay(text){
const moment=new Date(String(text||""))
if(Number.isNaN(moment.getTime()))return String(text||"").slice(0,10)
return moment.getFullYear()+"-"+String(moment.getMonth()+1).padStart(2,"0")+"-"+String(moment.getDate()).padStart(2,"0")
}
function projectsLessonsDate(text){const day=projectsLessonsLocalDay(text);return typeof projectsFormatDate==="function"?projectsFormatDate(day):day}
function projectsLessonsCardHtml(item){
const project=item.project||{}
const blocks=PROJECTS_LESSON_FIELDS.filter(([id])=>item[id]).map(([id,label])=>'<div class="pj-ll-block" data-field="'+id+'"><span class="pj-ll-block-label">'+label+'</span><p>'+projectsEscape(item[id])+'</p></div>').join("")
const phases=(item.phase_time||[]).map((row)=>'<span class="pj-chip" title="'+projectsEscape(row.label)+'">'+projectsEscape(row.label+" "+row.text)+'</span>').join("")
return '<article class="pj-ll-item '+projectsColorClass(project.color)+'"><header class="pj-ll-item-head"><span class="pj-dot" aria-hidden="true"></span><button type="button" class="pj-ll-item-name" data-ll-project="'+projectsEscape(project.id)+'" title="Open the project">'+projectsEscape(project.name||"Project")+'</button>'+(project.client?'<span class="pj-ll-item-client">'+projectsEscape(project.client)+'</span>':"")+(project.archived?'<span class="pj-chip pj-state-archived">Archived</span>':"")+(project.workspace_name&&projectsLessonsState.allWorkspaces?'<span class="pj-chip">'+projectsEscape(project.workspace_name)+'</span>':"")+'<span class="pj-ll-item-date">Updated '+projectsEscape(projectsLessonsDate(item.updated_at))+'</span><button type="button" class="pj-btn pj-btn-small" data-ll-edit="'+projectsEscape(project.id)+'"><i class="icon icon-edit"></i><span>Edit</span></button></header>'+(blocks?'<div class="pj-ll-blocks">'+blocks+'</div>':"")+(phases?'<footer class="pj-ll-item-time"><i class="icon icon-clock" aria-hidden="true"></i><b>'+projectsEscape(item.total_text)+'</b>'+phases+'</footer>':"")+'</article>'
}
function projectsLessonsListHtml(state){
if(state.error)return '<div class="pj-view-empty">'+projectsEmptyHtml(state.error,[])+'</div>'
if(!state.data)return '<p class="pj-card-note pj-view-loading">Loading the lessons...</p>'
if(!state.data.items.length)return '<div class="pj-view-empty">'+projectsEmptyHtml(state.query.trim()?"No lessons match that search.":"No lessons learned yet. Write them from a project (More, Lessons learned) or in the last step of the close-out wizard.",[])+'</div>'
return '<div class="pj-ll-list">'+state.data.items.map(projectsLessonsCardHtml).join("")+'</div>'
}
function projectsLessonsHtml(state){return '<div class="pj-ll"><div class="pj-ll-bar"><h3 class="pj-cal-title">Lessons learned</h3><div class="pj-search pj-ll-search"><i class="icon icon-search"></i><input type="text" id="projectsLessonsSearch" placeholder="Search lessons, projects and clients..." autocomplete="off" spellcheck="false" aria-label="Search lessons" value="'+projectsEscape(state.query)+'"></div><label class="pj-cal-check"><input type="checkbox" id="projectsLessonsAll"'+(state.allWorkspaces?" checked":"")+'><span>All workspaces</span></label><span class="pj-card-note" id="projectsLessonsCount">'+(state.data?projectsPlural(state.data.count,"project"):"")+'</span></div><p class="pj-card-note pj-ll-private"><i class="icon icon-lock" aria-hidden="true"></i>'+PROJECTS_LESSONS_NOTE+'</p><div class="pj-ll-body" id="projectsLessonsBody">'+projectsLessonsListHtml(state)+'</div></div>'}
function projectsLessonsDrawBody(){
const body=document.getElementById("projectsLessonsBody"),count=document.getElementById("projectsLessonsCount")
if(body)body.innerHTML=projectsLessonsListHtml(projectsLessonsState)
if(count)count.textContent=projectsLessonsState.data?projectsPlural(projectsLessonsState.data.count,"project"):""
}
function projectsLessonsLoad(){
const state=projectsLessonsState,token=++state.token
return projectsCall("lessons_list",[state.query,state.allWorkspaces]).then((data)=>{
if(token!==state.token)return
state.error="";state.data=data&&Array.isArray(data.items)?data:{items:[],count:0}
projectsLessonsDrawBody()
}).catch((error)=>{
if(token!==state.token)return
state.data=null;state.error=projectsErrorText(error,"Could not load the lessons")
projectsLessonsDrawBody()
})
}
function projectsLessonsShow(panel){
panel.innerHTML=projectsLessonsHtml(projectsLessonsState)
return projectsLessonsLoad()
}
if(typeof document!=="undefined"&&document.addEventListener){
document.addEventListener("input",(event)=>{
if(!event.target||event.target.id!=="projectsLessonsSearch")return
projectsLessonsState.query=event.target.value
clearTimeout(projectsLessonsState.timer)
projectsLessonsState.timer=setTimeout(projectsLessonsLoad,180)
})
document.addEventListener("change",(event)=>{if(event.target&&event.target.id==="projectsLessonsAll"){projectsLessonsState.allWorkspaces=event.target.checked;projectsLessonsLoad()}})
document.addEventListener("click",(event)=>{
if(!event.target||typeof event.target.closest!=="function"||!event.target.closest("#projectsLessonsBody"))return
const edit=event.target.closest("[data-ll-edit]")
if(edit){projectsLessonsOpen({id:Number(edit.dataset.llEdit)});return}
const open=event.target.closest("[data-ll-project]")
if(open&&typeof LoyaProjects!=="undefined"){projectsViewSet("projects");LoyaProjects.open(Number(open.dataset.llProject),"overview")}
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsLessonsCloseoutHtml,PROJECTS_LESSON_FIELDS,PROJECTS_LESSONS_NOTE,projectsLessonsState,projectsLessonsHours,projectsLessonsSeconds,projectsLessonsPhaseRowsHtml,projectsLessonsFormHtml,projectsLessonsRead,projectsLessonsCardHtml,projectsLessonsListHtml,projectsLessonsHtml}
