const PROJECTS_SEVERITY_LABELS={critical:"Critical",high:"High",medium:"Medium",low:"Low",info:"Info"}
const PROJECTS_ENGAGEMENT_LABELS={not_started:"Not started",in_progress:"In progress",compromised:"Compromised",reported:"Reported"}
const PROJECTS_REPORT_STATUS_LABELS={draft:"Draft",review:"In review",final:"Final",delivered:"Delivered"}
function projectsCardHtml(id,title,icon,count,tools,body){return '<section class="pj-card" data-fx="glow" data-card="'+projectsEscape(id)+'"><header class="pj-card-head"><h4 class="pj-card-title">'+projectsIconHtml(icon)+'<span>'+projectsEscape(title)+'</span>'+(count===null||count===undefined?"":'<span class="pj-card-count">'+projectsEscape(count)+'</span>')+'</h4><div class="pj-card-tools">'+(tools||"")+'</div></header><div class="pj-card-body">'+body+'</div></section>'}
function projectsCardEmptyHtml(text,buttons){return '<div class="pj-card-empty"><p>'+projectsEscape(text)+'</p>'+(buttons&&buttons.length?'<div class="pj-empty-actions">'+buttons.join("")+'</div>':"")+'</div>'}
function projectsStateChipHtml(state){const label=projectsLinkStateLabel(state);return label?'<span class="pj-chip '+(state==="archived"?"pj-state-archived":"pj-state-missing")+'">'+projectsEscape(label)+'</span>':""}
function projectsOverviewTargetsHtml(overview,project){
const targets=overview.targets||[]
const tools=project.archived?"":projectsButtonHtml("link-target","Add","add",{small:true,title:"Link profiles"})
if(!targets.length)return projectsCardHtml("targets","Targets","target",0,tools,projectsCardEmptyHtml(project.archived?"No targets linked.":"Link the client's profiles so terminal tabs can fill commands from them.",project.archived?[]:[projectsButtonHtml("link-target","Link targets","link",{small:true}),projectsButtonHtml("create-target","New target","add",{small:true})]))
const rows=targets.map((target)=>{
const isDefault=target.default||String(target.target_id)===String(project.default_target_id)
const status=String(target.engagement_status||"not_started")
return '<button type="button" class="pj-ov-row'+(target.state&&target.state!=="ok"?" pj-state-missing":"")+'" data-pj-act="open-item" data-kind="target" data-ref="'+projectsEscape(target.target_id)+'" title="'+projectsEscape(PROJECTS_ENGAGEMENT_LABELS[status]||status)+'"><span class="pj-eng-dot pj-eng-'+projectsEscape(status)+'" aria-hidden="true"></span><span class="pj-ov-label">'+projectsEscape(target.name||target.target_id)+'</span>'+(isDefault?'<span class="pj-chip pj-chip-accent">default</span>':"")+(target.live?'<span class="pj-chip">live</span>':"")+projectsStateChipHtml(target.state)+'</button>'
}).join("")
return projectsCardHtml("targets","Targets","target",targets.length,tools,'<div class="pj-ov-list">'+rows+'</div>')
}
function projectsDefaultReport(overview,project){
const reports=overview.reports||[]
return reports.find((report)=>report.uid&&report.uid===project.default_report_uid)||reports[0]||null
}
function projectsOverviewReportHtml(overview,project){
const reports=overview.reports||[]
const report=projectsDefaultReport(overview,project)
if(!report)return projectsCardHtml("report","Report","report",null,"",projectsCardEmptyHtml("No report yet.",project.archived?[]:[projectsButtonHtml("new-report","New report","add",{small:true,primary:true}),projectsButtonHtml("link-report","Link report","link",{small:true})]))
const total=projectsSeverityTotals([report]).total
const deadline=projectsDeadlineLabel(report.deadline)
const line=[PROJECTS_REPORT_STATUS_LABELS[report.status]||report.status||"Draft",deadline,projectsPlural(total,"finding")].filter(Boolean).join(", ")
const more=reports.length>1?'<button type="button" class="pj-link-btn" data-pj-act="tab-items">'+projectsEscape("+"+(reports.length-1)+" more")+'</button>':""
const tools=projectsButtonHtml("open-report","Open","file",{small:true})+(project.archived?"":projectsButtonHtml("new-report","New report","add",{small:true}))
return projectsCardHtml("report","Report","report",null,tools,'<button type="button" class="pj-ov-title" data-pj-act="open-report">'+projectsEscape(report.title||"Untitled report")+'</button><div class="pj-ov-sub">'+projectsEscape(line)+'</div>'+more)
}
function projectsOverviewFindingsHtml(overview){
const totals=projectsSeverityTotals(overview.reports||[])
const cells=PROJECTS_SEVERITIES.map((severity)=>'<span class="pj-sev pj-sev-'+severity+(totals[severity]?"":" is-zero")+'"><b>'+totals[severity]+'</b><span>'+PROJECTS_SEVERITY_LABELS[severity]+'</span></span>').join("")
const body=(overview.reports||[]).length?'<div class="pj-sev-grid">'+cells+'</div>':projectsCardEmptyHtml("Findings of the project's reports show here.",[])
return projectsCardHtml("findings","Findings","bug",totals.total,"",body)
}
function projectsOverviewRunsHtml(overview,project){
const runs=(overview.runs||[]).slice(0,10)
const tools=runs.length?projectsButtonHtml("open-runs","Jobs","list",{small:true,title:"Open the Jobs drawer"}):""
if(!runs.length)return projectsCardHtml("runs","Recent runs","history",null,"",projectsCardEmptyHtml("Bind a terminal tab to this project to see its runs here.",[projectsButtonHtml("open-terminal","Open terminal","command-line",{small:true,disabled:!!project.archived})]))
const rows=runs.map((run)=>{
const state=projectsRunState(run)
return '<button type="button" class="pj-ov-row pj-run" data-pj-act="open-runs" title="'+projectsEscape(run.command)+'"><span class="pj-run-dot pj-run-'+projectsEscape(state)+'" aria-hidden="true"></span><span class="pj-run-cmd">'+projectsEscape(run.chain_name?run.chain_name+": "+(run.command||""):run.command)+'</span><span class="pj-run-target">'+projectsEscape(run.target_name||"")+'</span><span class="pj-run-time">'+projectsEscape(projectsFormatTime(run.started_at))+'</span></button>'
}).join("")
return projectsCardHtml("runs","Recent runs","history",null,tools,'<div class="pj-ov-list">'+rows+'</div>')
}
const PROJECTS_PHASE_LABELS={pre_engagement:"Pre engagement",recon:"Recon",scanning:"Scanning",exploitation:"Exploitation",post_exploitation:"Post exploitation",reporting:"Reporting",clean_up:"Clean up"}
function projectsTaskRowHtml(task,project){return '<label class="pj-task"'+(task.hint?' title="'+projectsEscape(task.hint)+'"':"")+'><input type="checkbox" data-task-id="'+projectsEscape(task.id)+'"'+(project.archived?" disabled":"")+'><span class="pj-task-title">'+projectsEscape(task.title)+'</span>'+(task.due?'<span class="pj-task-due">'+projectsEscape(projectsFormatDate(task.due))+'</span>':"")+'</label>'}
function projectsTaskGroups(tasks,phases){
const groups=(Array.isArray(phases)?phases:[]).map((phase)=>({phase:String(phase.phase||""),label:phase.label||PROJECTS_PHASE_LABELS[phase.phase]||"Other",done:Number(phase.done)||0,total:Number(phase.total)||0,tasks:[]}))
const index={}
groups.forEach((group)=>{index[group.phase]=group})
;(Array.isArray(tasks)?tasks:[]).forEach((task)=>{
const phase=String(task.phase||"")
if(!index[phase]){index[phase]={phase,label:PROJECTS_PHASE_LABELS[phase]||(phase?phase.replace(/_/g," "):"Other"),done:0,total:1,tasks:[]};groups.push(index[phase])}
index[phase].tasks.push(task)
})
return groups
}
function projectsTaskGroupHtml(group,project){
const percent=group.total?Math.round(group.done*100/group.total):0
const head='<div class="pj-phase-head'+(group.done===group.total&&group.total?" is-done":"")+'"><span class="pj-phase-label">'+projectsEscape(group.label)+'</span><span class="pj-phase-count">'+projectsEscape(group.done+" of "+group.total)+'</span><span class="pj-phase-bar" role="progressbar" aria-label="'+projectsEscape(group.label+" progress")+'" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+percent+'"><span class="pj-phase-fill pj-fill-'+(Math.round(percent/10)*10)+'"></span></span></div>'
return '<div class="pj-phase" data-phase="'+projectsEscape(group.phase)+'">'+head+(group.tasks.length?'<div class="pj-task-list">'+group.tasks.map((task)=>projectsTaskRowHtml(task,project)).join("")+'</div>':"")+'</div>'
}
function projectsOverviewTasksHtml(overview,project){
const tasks=overview.tasks_open||[]
const groups=projectsTaskGroups(tasks,overview.tasks_phases)
const phased=groups.some((group)=>group.phase)
const rows=phased?groups.map((group)=>projectsTaskGroupHtml(group,project)).join(""):tasks.map((task)=>projectsTaskRowHtml(task,project)).join("")
const suggestion=overview.checklist_suggestion&&overview.checklist_suggestion.template&&!project.archived?'<div class="pj-tpl-suggest"><span>The report template matches the '+projectsEscape(overview.checklist_suggestion.template.name)+' checklist.</span>'+projectsButtonHtml("checklist-suggested","Preview","checklist",{small:true})+'</div>':""
const form=project.archived?"":'<form class="pj-task-add" data-pj-form="task"><input type="text" class="pf-input" maxlength="300" placeholder="Add a task..." aria-label="New task"><button type="submit" class="pj-btn pj-btn-small">'+projectsIconHtml("add")+'<span>Add</span></button></form>'
const tools=project.archived?"":projectsButtonHtml("checklist","Checklist","checklist",{small:true,title:"Add tasks from a checklist template"})
const progress=Number(overview.tasks_total)?'<p class="pj-card-note">'+projectsEscape((Number(overview.tasks_done)||0)+" of "+overview.tasks_total+" done")+'</p>':""
return projectsCardHtml("tasks","Open tasks","checklist",tasks.length,tools,suggestion+progress+(rows?(phased?'<div class="pj-phases">'+rows+'</div>':'<div class="pj-task-list">'+rows+'</div>'):'<p class="pj-card-note">No open tasks.</p>')+form)
}
function projectsOverviewNotesHtml(overview,project){
const archived=!!(project&&project.archived)
const notes=(overview.notes||[]).slice(0,6)
if(!notes.length)return projectsCardHtml("notes","Notes","edit",null,archived?"":projectsButtonHtml("link-note","Link","link",{small:true}),projectsCardEmptyHtml("Notes linked to the project or to its targets show here.",[]))
const rows=notes.map((note)=>'<button type="button" class="pj-ov-row" data-pj-act="open-item" data-kind="note" data-ref="'+projectsEscape(note.id)+'"><span class="pj-ov-label">'+projectsEscape(note.name||"Untitled note")+'</span>'+(note.via==="target"?'<span class="pj-chip">via target</span>':"")+'</button>').join("")
return projectsCardHtml("notes","Notes","edit",(overview.notes||[]).length,archived?"":projectsButtonHtml("link-note","Link","link",{small:true}),'<div class="pj-ov-list">'+rows+'</div>')
}
function projectsBindingsFor(project){
const api=typeof window!=="undefined"?window.LoyaProjectTerminal:null
if(!project||!api||typeof api.bindings!=="function")return []
let list=[]
try{list=api.bindings()||[]}catch(_){list=[]}
return list.filter((item)=>item&&String(item.projectUid||item.project_uid||(item.project&&item.project.uid)||"")===String(project.uid))
}
function projectsOverviewTabsBodyHtml(project){
const bindings=projectsBindingsFor(project)
if(!bindings.length)return projectsCardEmptyHtml("No terminal tab is bound to this project right now.",[projectsButtonHtml("open-terminal","Open terminal","command-line",{small:true,disabled:!!project.archived})])
return '<div class="pj-ov-list">'+bindings.map((item)=>{
const sessionId=item.sessionId||item.session_id||""
const target=item.targetName||item.target_name||(item.project&&item.project.targetName)||""
return '<button type="button" class="pj-ov-row" data-pj-act="focus-tab" data-session="'+projectsEscape(sessionId)+'">'+projectsIconHtml("command-line")+'<span class="pj-ov-label">'+projectsEscape(item.label||item.name||"Terminal")+'</span>'+(target?'<span class="pj-chip">'+projectsEscape(target)+'</span>':"")+'</button>'
}).join("")+'</div>'
}
function projectsOverviewLootHtml(overview){
const loot=Number(overview.loot_count)||0,evidence=Number(overview.evidence_count)||0
const body='<div class="pj-count-row"><span class="pj-count"><b>'+loot+'</b><span>Loot</span></span><span class="pj-count"><b>'+evidence+'</b><span>Evidence</span></span></div><div class="pj-empty-actions">'+projectsButtonHtml("open-loot","Open in Targets Loot","key",{small:true})+projectsButtonHtml("open-evidence","Evidence","image",{small:true})+'</div>'
return projectsCardHtml("loot","Loot and evidence","database",null,"",body)
}
function projectsOverviewScopeHtml(project){
const dates=projectsDateRangeLabel(project.start_date,project.end_date)
const body=(project.scope_note?'<p class="pj-scope-text">'+projectsEscape(project.scope_note)+'</p>':'<p class="pj-card-note">No scope reminder yet. It shows on bound terminal tabs and before runs.</p>')+(dates?'<div class="pj-ov-sub">'+projectsEscape(dates)+'</div>':"")
return projectsCardHtml("scope","Scope","scope",null,project.archived?"":projectsButtonHtml("tab-details","Edit","edit",{small:true}),body)
}
function projectsOverviewHtml(overview,project){
return '<div class="pj-card-grid">'+[projectsOverviewTargetsHtml(overview,project),projectsOverviewReportHtml(overview,project),projectsOverviewFindingsHtml(overview),projectsOverviewRunsHtml(overview,project),projectsOverviewTasksHtml(overview,project),projectsOverviewNotesHtml(overview,project),projectsCardHtml("tabs","Open tabs","command-line",null,"",'<div id="projectsOverviewTabs">'+projectsOverviewTabsBodyHtml(project)+'</div>'),projectsOverviewLootHtml(overview),projectsOverviewScopeHtml(project)].join("")+'</div>'
}
function projectsOverviewRenderTabs(){
const host=document.getElementById("projectsOverviewTabs")
if(host&&projectsState.current)host.innerHTML=projectsOverviewTabsBodyHtml(projectsState.current)
}
function projectsOverviewReload(){
const project=projectsState.current
if(!project)return Promise.resolve()
return projectsCall("overview",[project.id]).then((overview)=>{
if(!projectsState.current||projectsState.current.id!==project.id)return
projectsState.overview=overview
if(projectsState.tab==="overview")projectsRenderTabs()
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not reload the project"),"error"))
}
function projectsOpenReport(report){
if(!report)return Promise.resolve()
return Promise.resolve(goToPage("reporting")).then(()=>{if(window.Reporting&&typeof Reporting.open==="function")return Reporting.open(report.id)})
}
function projectsFocusTab(sessionId){
if(!sessionId)return
Promise.resolve(typeof termOpenForRun==="function"?termOpenForRun():null).then(()=>{if(typeof termActivateTab==="function")termActivateTab(sessionId)})
}
const PROJECTS_OVERVIEW_WRITE_ACTIONS=["link-target","create-target","link-report","link-note","new-report","open-terminal","tab-details","checklist","checklist-suggested"]
function projectsOverviewAction(action,element){
const project=projectsState.current,overview=projectsState.overview||{}
if(!project)return
if(project.archived&&PROJECTS_OVERVIEW_WRITE_ACTIONS.indexOf(action)>=0){projectsSay("Restore the project to edit it","error");return}
if(action==="link-target")return projectsItemsOpenPicker("target")
if(action==="create-target")return projectsItemsCreate("target")
if(action==="link-report")return projectsItemsOpenPicker("report")
if(action==="link-note")return projectsItemsOpenPicker("note")
if(action==="new-report")return projectsNewReport()
if(action==="open-report")return projectsOpenReport(projectsDefaultReport(overview,project))
if(action==="open-runs")return projectsOpenRuns()
if(action==="open-terminal")return projectsOpenTerminal(project)
if(action==="focus-tab")return projectsFocusTab(element.dataset.session)
if(action==="open-item")return projectsItemsOpen({kind:element.dataset.kind,ref:element.dataset.ref,state:"ok"})
if(action==="open-loot")return Promise.resolve(goToPage("targets")).then(()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")})
if(action==="open-evidence")return window.ReportEvidence&&typeof ReportEvidence.openManager==="function"?ReportEvidence.openManager():projectsSay("Evidence is not available","error")
if(action==="tab-items")return projectsSwitchTab("items")
if(action==="tab-details")return projectsSwitchTab("details")
if(action==="checklist")return typeof projectsTemplatesOpen==="function"?projectsTemplatesOpen(project):null
if(action==="checklist-suggested")return typeof projectsTemplatesOpen==="function"?projectsTemplatesOpen(project,overview.checklist_suggestion&&overview.checklist_suggestion.template&&overview.checklist_suggestion.template.uid):null
}
function projectsOverviewFocusTasks(doneTaskId){
if(projectsState.tab!=="overview")return
const card=document.querySelector('#projectsTabPanel [data-card="tasks"]')
if(!card)return
const boxes=Array.from(card.querySelectorAll("[data-task-id]:not(:disabled)")).filter((box)=>box.dataset.taskId!==String(doneTaskId))
const target=(doneTaskId&&boxes[0])||card.querySelector('[data-pj-form="task"] input')||boxes[0]
if(target)target.focus()
}
function projectsOverviewRender(panel,state){
const project=state.current
if(!project){panel.innerHTML="";return}
if(!state.overview){panel.innerHTML=projectsEmptyHtml("Could not load the overview of this project.",[projectsButtonHtml("retry","Try again","refresh")]);const retry=panel.querySelector('[data-pj-act="retry"]');if(retry)retry.addEventListener("click",projectsOverviewReload);return}
const host=document.createElement("div")
host.className="pj-overview"
host.innerHTML=projectsOverviewHtml(state.overview,project)
panel.innerHTML=""
panel.appendChild(host)
host.addEventListener("click",(event)=>{const button=event.target.closest("[data-pj-act]");if(button&&!button.disabled)projectsOverviewAction(button.dataset.pjAct,button)})
host.addEventListener("change",(event)=>{
const box=event.target.closest("[data-task-id]")
if(!box||!box.checked)return
box.disabled=true
projectsCall("task_update",[Number(box.dataset.taskId),{done:true}]).then(()=>projectsOverviewReload()).then(()=>projectsOverviewFocusTasks(box.dataset.taskId)).catch((error)=>{box.checked=false;box.disabled=false;projectsSay(projectsErrorText(error,"Could not update the task"),"error")})
})
host.addEventListener("submit",(event)=>{
const form=event.target.closest('[data-pj-form="task"]')
if(!form)return
event.preventDefault()
const input=form.querySelector("input")
const title=String(input.value||"").trim()
if(!title){input.focus();return}
if(title.length>PROJECTS_LIMITS.taskTitle){projectsSay("Keep the task under "+PROJECTS_LIMITS.taskTitle+" characters","error");return}
input.disabled=true
projectsCall("task_add",[project.id,title,""]).then(()=>projectsOverviewReload()).then(()=>projectsOverviewFocusTasks("")).catch((error)=>{input.disabled=false;projectsSay(projectsErrorText(error,"Could not add the task"),"error")})
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsTaskGroups,projectsTaskGroupHtml,projectsTaskRowHtml,projectsCardHtml,projectsOverviewHtml,projectsOverviewTargetsHtml,projectsOverviewReportHtml,projectsOverviewFindingsHtml,projectsOverviewRunsHtml,projectsOverviewTasksHtml,projectsOverviewNotesHtml,projectsOverviewTabsBodyHtml,projectsDefaultReport,projectsBindingsFor}
