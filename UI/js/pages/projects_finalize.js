const PROJECTS_FINALIZE_STATUS={draft:"Draft",review:"In review",final:"Final"}
function projectsFinalizeHtml(offer){
const data=offer||{}
const reports=(data.reports||[]).map((report)=>'<label class="pj-pick-row"><input type="checkbox" data-report-uid="'+projectsEscape(report.uid)+'"'+(report.default?" checked":"")+'><span class="pj-pick-label">'+projectsEscape(report.title||"Untitled report")+'</span><span class="pj-pick-detail">'+projectsEscape((PROJECTS_FINALIZE_STATUS[report.status]||report.status||"Draft")+(report.default?", default report":""))+'</span></label>').join("")
const timer=data.timer?'<label class="pj-pick-option"><input type="checkbox" id="projectsFinalizeTimer" checked><span>Stop the timer (running since '+projectsEscape(projectsFormatTime(data.timer.started_at))+')</span></label>':""
const schedules=data.schedules&&data.schedules_available?'<label class="pj-pick-option"><input type="checkbox" id="projectsFinalizeSchedules" checked><span>Pause its '+projectsEscape(projectsPlural(data.schedules,"schedule"))+'</span></label>':""
return '<div class="pj-fin">'+(reports?'<p class="pj-card-note">Mark its reports as Final? Nothing is locked: a final report can still be edited.</p><div class="pj-check-list">'+reports+'</div>':'<p class="pj-card-note">Every linked report is already final.</p>')+(timer||schedules?'<div class="pj-fin-extra">'+timer+schedules+'</div>':"")+'</div>'
}
function projectsFinalizeRead(root){
return {reports:Array.from(root.querySelectorAll("[data-report-uid]:checked")).map((box)=>box.dataset.reportUid),stop_timer:!!(root.querySelector("#projectsFinalizeTimer")||{}).checked,pause_schedules:!!(root.querySelector("#projectsFinalizeSchedules")||{}).checked}
}
function projectsFinalizeSummary(result){
const parts=[]
const count=((result&&result.finalized)||[]).length
if(count)parts.push(projectsPlural(count,"report")+" marked final")
if(result&&result.timer_stopped)parts.push("timer stopped")
if(result&&result.schedules_paused)parts.push(projectsPlural(result.schedules_paused,"schedule")+" paused")
return parts.length?parts.join(", "):"Nothing changed"
}
function projectsFinalizeOffer(project){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("finalize_offer",[project.id]).then((offer)=>{
if(!offer||!offer.offer)return null
const card=LoyaProfileCard.open({title:"This project is done",subtitle:project.name,icon:"check",size:"md",className:"pj-fin-card",body:projectsFinalizeHtml(offer),actions:[{id:"cancel",label:"Not now",kind:"ghost"},{id:"apply",label:"Apply",kind:"primary"}],onAction:(id)=>{
if(id!=="apply")return
const choice=projectsFinalizeRead(card.body)
if(!choice.reports.length&&!choice.stop_timer&&!choice.pause_schedules){card.close("action");return}
card.setBusy(true)
projectsCall("finalize_apply",[project.id,choice]).then((result)=>{
card.setBusy(false);card.close("action")
const failed=(result&&result.failed)||[]
projectsSay(projectsFinalizeSummary(result)+(failed.length?". "+projectsPlural(failed.length,"report")+" could not be changed":""),failed.length?"error":undefined)
projectsNotify("update",project)
Promise.resolve(typeof projectsOverviewReload==="function"?projectsOverviewReload():null).then(()=>{if(typeof projectsTimeRenderHead==="function"&&projectsState.current)projectsTimeRenderHead(projectsState.current)})
}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not apply"),"error")})
}})
return card
}).catch(()=>null)
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsFinalizeHtml,projectsFinalizeRead,projectsFinalizeSummary,projectsFinalizeOffer}
