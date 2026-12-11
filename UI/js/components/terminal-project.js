const TERM_PROJECT_NAME_MAX=18
const TERM_PROJECT_SCOPE_OFF="Scope not checked in full terminal mode."
const termProjectListeners=[]
const termProjectNames={loaded:false,loading:null,byUid:{}}
function termProjectEscape(value){return typeof termEscapeHtml==="function"?termEscapeHtml(value===undefined||value===null?"":String(value)):String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function termProjectToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function termProjectIsland(message){if(typeof showStatusIsland==="function")showStatusIsland(message)}
function termProjectTabs(){return typeof termState!=="undefined"&&Array.isArray(termState.tabs)?termState.tabs:[]}
function termProjectFind(sessionId){return termProjectTabs().find((tab)=>tab.sessionId===sessionId)||null}
function termBindingFor(tab){return tab&&tab.project&&tab.project.uid&&tab.project.state!=="deleted"?tab.project:null}
function termActiveBinding(){return typeof termState!=="undefined"?termBindingFor(termProjectFind(termState.activeId)):null}
function termProjectShortName(name){const text=String(name||"Project");return text.length>TERM_PROJECT_NAME_MAX?text.slice(0,TERM_PROJECT_NAME_MAX-1)+"…":text}
function termProjectColor(color){return /^[a-z]{1,12}$/.test(String(color||""))?color:"blue"}
function termProjectRecord(state,bound,uid,previous){
const found=state&&typeof state==="object"?state:{}
const project=found.project||{},target=found.target||null,report=found.report||null,before=previous||{},link=bound||{}
const targets=Array.isArray(found.targets)?found.targets.map((item)=>({targetId:String(item.target_id||""),name:String(item.name||""),state:item.state||"ok"})):(before.targets||[])
return {uid,id:project.id||before.id||null,name:project.name||link.project_name||before.name||"Project",color:termProjectColor(project.color||link.project_color||before.color),targetId:(target&&target.target_id)||link.target_id||before.targetId||"",targetName:(target&&target.name)||link.target_name||before.targetName||"",reportUid:report?String(report.uid||""):"",reportTitle:report?String(report.title||""):"",scopeNote:String(project.scope_note||before.scopeNote||""),state:found.state||before.state||"ok",workspaceId:String(project.workspace_id||before.workspaceId||""),workspaceName:String(project.workspace_name||before.workspaceName||""),targets}
}
function termProjectFromInfo(info){
if(!info||!info.project_uid)return undefined
return {uid:String(info.project_uid),id:null,name:String(info.project_name||"Project"),color:termProjectColor(info.project_color),targetId:String(info.project_target_id||""),targetName:String(info.project_target_name||""),reportUid:"",reportTitle:"",scopeNote:"",state:"ok",workspaceId:"",workspaceName:"",targets:[]}
}
function termProjectRemember(project){if(project&&project.uid)termProjectNames.byUid[project.uid]={name:project.name,color:project.color}}
function termProjectRender(){
if(typeof miniTermRenderSessions==="function"){miniTermRenderSessions();return}
if(typeof document!=="undefined"&&document.getElementById("terminalTabs")&&typeof termRenderTabs==="function")termRenderTabs()
if(typeof termState!=="undefined"&&termState.jobsOpen&&typeof termRenderJobs==="function")termRenderJobs()
}
function termProjectChanged(tab){
termProjectRemember(termBindingFor(tab))
termProjectRender()
if(typeof document!=="undefined"&&document.getElementById("terminalTabs")&&typeof termSaveWorkspaceSoon==="function")termSaveWorkspaceSoon()
termProjectListeners.slice().forEach((listener)=>{try{listener(termProjectBindings())}catch(error){console.error("project binding listener failed",error)}})
}
function termBindTab(tab,projectUid,targetId){
if(!tab)return Promise.reject(new Error("Open a terminal tab first."))
const previous=tab.project&&tab.project.uid===projectUid?tab.project:null
return bridgeCall("terminal.session_bind",[tab.sessionId,projectUid,targetId||""]).then((bound)=>bridgeCall("projects.binding_state",[projectUid,(bound&&bound.target_id)||targetId||""]).catch(()=>null).then((state)=>{
tab.project=termProjectRecord(state,bound,projectUid,previous)
termProjectChanged(tab)
return tab.project
}))
}
function termUnbindTab(tab,message){
if(!tab||!tab.project)return Promise.resolve(false)
const name=tab.project.name
delete tab.project
termProjectChanged(tab)
if(message)termProjectToast(message.replace("{name}",name))
return bridgeCall("terminal.session_unbind",[tab.sessionId]).then(()=>true).catch(()=>false)
}
function termProjectAttach(sessionId,reference){
const tab=termProjectFind(sessionId)
if(!tab||!reference||!reference.uid)return Promise.resolve(null)
return termBindTab(tab,reference.uid,reference.targetId||"").catch(()=>null)
}
function termProjectEntryFields(source){
const project=source&&source.project?termBindingFor(source):null
if(project)return {project_uid:project.uid,project_target_id:project.targetId||""}
return source&&source.project_uid?{project_uid:String(source.project_uid),project_target_id:String(source.project_target_id||"")}:{}
}
function termProjectOpenOptions(source){
const fields=termProjectEntryFields(source)
return fields.project_uid?{project:{uid:fields.project_uid,targetId:fields.project_target_id}}:{}
}
function termProjectChipHtml(tab){
const project=termBindingFor(tab)
if(!project)return ""
const warn=project.state==="other_workspace"||project.state==="target_missing"
const target=project.targetName||"no target"
const unchecked=!!(tab.emulator||tab.rawInput)
const title="Project "+project.name+", target "+target+". Commands here fill from "+target+", not the live target."+(project.state==="archived"?" The project is archived.":"")+(unchecked?" "+TERM_PROJECT_SCOPE_OFF:"")
return '<span class="pj-tab-chip pj-color-'+termProjectEscape(termProjectColor(project.color))+(project.state==="archived"?" pj-chip-archived":"")+(warn?" pj-chip-warn":"")+(unchecked?" sg-tab-unchecked":"")+'" title="'+termProjectEscape(title)+'">'+termProjectEscape(termProjectShortName(project.name))+"</span>"+(typeof termPivotChipHtml==="function"?termPivotChipHtml(tab):"")
}
function termProjectPaneChip(head,tab){
if(!head||typeof head.querySelector!=="function")return
if(typeof termPivotPaneChip==="function")termPivotPaneChip(head,tab)
let chip=head.querySelector(".pj-pane-chip")
const project=termBindingFor(tab)
if(!project){if(chip)chip.remove();return}
if(!chip){
chip=document.createElement("span")
const cwd=head.querySelector(".terminal-pane-cwd")
if(cwd)head.insertBefore(chip,cwd)
else head.appendChild(chip)
}
chip.className="pj-pane-chip pj-color-"+termProjectColor(project.color)+(project.state==="archived"?" pj-chip-archived":"")
chip.textContent=termProjectShortName(project.name)+" / "+(project.targetName||"no target")
chip.title="Project "+project.name+", target "+(project.targetName||"none")
}
function termProjectNewSession(tab){
const project=termBindingFor(tab)
if(!project||typeof termNewTab!=="function")return Promise.resolve(null)
return termNewTab(tab.profileId?"profile:"+tab.profileId:tab.shellId,{cwd:tab.cwd,name:termProjectTabName(project.name),project:{uid:project.uid,targetId:project.targetId}}).catch((error)=>{if(typeof termNewTabFailed==="function")termNewTabFailed(error);return null})
}
function termProjectTabName(name){
const base=String(name||"Project").slice(0,54)
const used=new Set(termProjectTabs().map((tab)=>tab.label))
let number=1
while(used.has(base+" "+number))number++
return base+" "+number
}
function termProjectMenuItems(tab){
if(!tab||tab.elevated)return []
const project=termBindingFor(tab)
if(!project)return [{label:"Bind to project...",icon:"briefcase",fn:()=>termOpenBindCard(tab)}]
return [
{label:"Target: "+(project.targetName||"none")+"...",icon:"target",fn:()=>termOpenBindCard(tab)},
{label:"New session in this project",icon:"add",fn:()=>termProjectNewSession(tab)},
...(typeof termPivotMenuItems==="function"?termPivotMenuItems(tab):[]),
{label:"Unbind from project",icon:"close",fn:()=>termUnbindTab(tab).then(()=>termProjectIsland("Tab unbound from "+project.name))}
]
}
function termProjectTargetOptions(project,selected){
const targets=(project&&project.targets)||[]
if(!targets.length)return '<option value="">No targets linked</option>'
return targets.map((target)=>'<option value="'+termProjectEscape(target.target_id)+'"'+(target.target_id===selected?" selected":"")+">"+termProjectEscape(target.name||target.target_id)+(target.target_id===project.default_target_id?" (default)":"")+(target.live?" (live)":"")+"</option>").join("")
}
function termProjectBindBody(projects,current){
if(!projects.length)return '<div class="pj-bind-card"><p class="pj-bind-empty">No projects in this workspace yet.</p></div>'
const chosen=projects.find((project)=>current&&project.uid===current.uid)||projects[0]
return '<div class="pj-bind-card"><label class="pj-bind-row"><span class="pj-bind-label">Project</span><select class="pf-val-select" data-role="project">'+projects.map((project)=>'<option value="'+termProjectEscape(project.uid)+'"'+(project===chosen?" selected":"")+">"+termProjectEscape(project.name)+"</option>").join("")+'</select></label><label class="pj-bind-row"><span class="pj-bind-label">Target</span><select class="pf-val-select" data-role="target">'+termProjectTargetOptions(chosen,current&&current.uid===chosen.uid?current.targetId:chosen.default_target_id)+'</select></label><div class="pj-bind-row"><span class="pj-bind-label">Report</span><span class="pj-bind-value" data-role="report"></span></div><div class="pj-bind-row"><span class="pj-bind-label">Scope</span><span class="pj-bind-value" data-role="scope"></span></div></div>'
}
function termProjectBindDetails(root,project){
const report=root.querySelector('[data-role="report"]'),scope=root.querySelector('[data-role="scope"]')
if(report)report.textContent=project&&project.report?project.report.title+(project.report.status?" ("+project.report.status+")":""):"No report yet"
if(scope)scope.textContent=project&&project.scope_note?project.scope_note:"No scope reminder"
}
function termProjectOpenPage(){
if(typeof LoyaProjects!=="undefined"&&LoyaProjects&&typeof LoyaProjects.open==="function"){LoyaProjects.open();return}
const button=typeof document!=="undefined"?document.querySelector('.nav-btn[data-page="projects"]'):null
if(button)button.click()
}
function termProjectFocusAnchor(tab){
if(typeof document==="undefined"||!tab)return null
const anchor=document.querySelector('.terminal-tab[data-id="'+String(tab.sessionId||"").replace(/[^A-Za-z0-9_-]/g,"")+'"]')||document.getElementById("terminalMoreBtn")
if(anchor&&typeof anchor.focus==="function")anchor.focus()
return anchor
}
function termOpenBindCard(tab){
if(!tab)return Promise.resolve(null)
if(typeof LoyaProfileCard==="undefined"){termProjectToast("The bind card is not available here.","error");return Promise.resolve(null)}
return bridgeCall("projects.binding_options").then((options)=>new Promise((resolve)=>{
const projects=((options&&options.projects)||[]).filter((project)=>project&&project.uid&&!project.archived)
const root=document.createElement("div")
root.innerHTML=termProjectBindBody(projects,termBindingFor(tab))
const pick=()=>{const select=root.querySelector('[data-role="project"]');return projects.find((project)=>select&&project.uid===select.value)||projects[0]||null}
const refresh=(fillTargets)=>{const project=pick();if(fillTargets){const select=root.querySelector('[data-role="target"]');if(select)select.innerHTML=termProjectTargetOptions(project,project?project.default_target_id:"")}termProjectBindDetails(root,project)}
root.addEventListener("change",(event)=>{if(event.target&&event.target.dataset&&event.target.dataset.role==="project")refresh(true)})
refresh(false)
if(typeof uiSelectEnhanceIn==="function")uiSelectEnhanceIn(root)
const actions=projects.length?[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"bind",label:"Bind",icon:"briefcase",kind:"primary"}]:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"open",label:"Open Projects",icon:"briefcase",kind:"primary"}]
let settled=false
const settle=(value)=>{if(!settled){settled=true;resolve(value)}}
termProjectFocusAnchor(tab)
const card=LoyaProfileCard.open({title:"Bind tab to a project",icon:"briefcase",subtitle:tab.label||"",size:"sm",className:"pj-bind",body:root,actions,closeOnBackdrop:true,onClose:()=>settle(null),onAction:(id)=>{
if(id==="open"){card.close("action");termProjectOpenPage();return null}
if(id!=="bind"){card.close("action");return null}
const project=pick(),target=root.querySelector('[data-role="target"]')
if(!project)return null
if(card.setBusy)card.setBusy(true)
return termBindTab(tab,project.uid,target?target.value:"").then((bound)=>{settle(bound);card.close("action");termProjectIsland("Bound to "+bound.name)}).catch((error)=>{if(card.setBusy)card.setBusy(false);termProjectToast(error&&error.message?error.message:"Could not bind the tab","error")})
}})
}),(error)=>{termProjectToast(error&&error.message?error.message:"Could not load the projects","error");return null})
}
function termProjectChoices(project){return (project.targets||[]).filter((target)=>target.state!=="missing"&&target.state!=="deleted"&&target.targetId).map((target)=>target.targetId)}
function termProjectBoundOptions(project,options,targetId,force){
return Object.assign({},options,{targetId,targetChoices:termProjectChoices(project),bindingLabel:"Project "+project.name,hideMakeLive:true,projectUid:project.uid},force?{force:true}:{})
}
function termProjectOtherWorkspace(tab,project,options,retried){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(options)
return new Promise((resolve)=>{
let settled=false
const settle=(value)=>{if(!settled){settled=true;resolve(value)}}
const body='<div class="pj-bind-card"><p class="pj-bind-note">This tab belongs to '+termProjectEscape(project.name)+" in workspace "+termProjectEscape(project.workspaceName||project.workspaceId||"another workspace")+".</p></div>"
const card=LoyaProfileCard.open({title:"Project in another workspace",icon:"briefcase",size:"sm",className:"pj-bind",body,closeOnBackdrop:true,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"once",label:"Use the live target once",kind:"ghost"},{id:"switch",label:"Switch workspace",kind:"primary",disabled:retried||!project.workspaceId}],onClose:()=>settle(null),onAction:(id)=>{
if(id==="once"){settle(options);card.close("action");return null}
if(id!=="switch"){card.close("action");return null}
if(card.setBusy)card.setBusy(true)
return bridgeCall("targets.switch_workspace",[project.workspaceId]).then(()=>{
if(typeof document!=="undefined"&&typeof CustomEvent!=="undefined")document.dispatchEvent(new CustomEvent("loya:live-target-changed"))
settle(termProjectCheck(tab,options,true))
card.close("action")
}).catch((error)=>{if(card.setBusy)card.setBusy(false);termProjectToast(error&&error.message?error.message:"Could not switch the workspace","error")})
}})
})
}
function termProjectApplyState(tab,state,options,retried){
const before=tab.project
tab.project=termProjectRecord(state,null,before.uid,before)
termProjectRemember(tab.project)
const project=tab.project
if(project.state==="deleted"){
termUnbindTab(tab,"Project {name} was deleted. This tab is no longer bound.")
return Promise.resolve(options)
}
if(project.state!==before.state)termProjectRender()
if(project.state==="other_workspace")return termProjectOtherWorkspace(tab,project,options,retried)
const choices=termProjectChoices(project)
if(project.state==="target_missing"||!project.targetId){
if(!choices.length){termProjectToast("Project "+project.name+" has no targets left.");return Promise.resolve(options)}
if(project.state==="target_missing")termProjectToast("The bound target is gone from project "+project.name+". Pick another target.")
return Promise.resolve(termProjectBoundOptions(project,options,choices[0],true))
}
return Promise.resolve(termProjectBoundOptions(project,options,project.targetId,false))
}
function termProjectCheck(tab,options,retried){
const project=termBindingFor(tab)
if(!project)return Promise.resolve(options)
return bridgeCall("projects.binding_state",[project.uid,project.targetId||""]).then((state)=>termProjectApplyState(tab,state,options,retried),()=>options)
}
function termProjectBeforeRun(options){
const opts=options||{}
const destination=opts.destination||(typeof termState!=="undefined"&&termState.runDestination)||"active"
if(opts.targetId||opts.purpose!=="run"||destination==="new")return Promise.resolve(opts)
const tab=typeof termState!=="undefined"?termProjectFind(termState.activeId):null
if(!termBindingFor(tab))return Promise.resolve(opts)
return termProjectCheck(tab,opts,false)
}
function termProjectRunUid(meta){
const resolved=meta&&meta.resolution&&meta.resolution.projectUid
if(resolved)return String(resolved)
const project=termActiveBinding()
return project?project.uid:""
}
function termProjectScopeHtml(){
const project=termActiveBinding()
if(!project||!project.scopeNote||(typeof termState!=="undefined"&&termState.runDestination==="new"))return ""
return '<div class="pj-scope-line"><i class="icon icon-info"></i><span>Scope for '+termProjectEscape(project.name)+": "+termProjectEscape(project.scopeNote)+"</span></div>"
}
function termProjectFanoutTargets(){
const project=termActiveBinding()
if(!project)return null
const choices=termProjectChoices(project)
return choices.length?choices:(project.targetId?[project.targetId]:null)
}
function termProjectLootTargetId(tab,targets){
const project=termBindingFor(tab)
if(!project||!project.targetId)return ""
return (targets||[]).some((target)=>target&&String(target.id)===project.targetId)?project.targetId:""
}
function termProjectCandidates(texts,targetId,projectUid){
if(!projectUid)return bridgeCall("profiles.run_candidates",[texts,targetId||""])
return bridgeCall("profiles.run_candidates",[texts,targetId||"",projectUid]).catch(()=>bridgeCall("profiles.run_candidates",[texts,targetId||""]))
}
function termProjectSuggestMap(texts){
const project=termActiveBinding()
if(!project||!project.targetId)return null
const model=typeof LoyaValuePickerModel!=="undefined"?LoyaValuePickerModel:null
return termProjectCandidates(texts||[],project.targetId,project.uid).then((data)=>model&&data&&Array.isArray(data.elements)?model.defaultResolution(data,{mode:"command",allowEach:false}).map:{}).catch(()=>({}))
}
function termProjectLoadNames(){
if(termProjectNames.loaded||termProjectNames.loading)return termProjectNames.loading||Promise.resolve()
termProjectNames.loading=bridgeCall("projects.list",[true,true]).then((rows)=>{
;(Array.isArray(rows)?rows:[]).forEach((row)=>{if(row&&row.uid)termProjectNames.byUid[row.uid]={name:row.name,color:row.color}})
}).catch(()=>{}).then(()=>{termProjectNames.loaded=true;termProjectNames.loading=null;termProjectRender()})
return termProjectNames.loading
}
function termProjectJobChipHtml(job){
const uid=job&&job.project_uid
if(!uid)return ""
const active=termActiveBinding()
if(active&&active.uid===uid)return ""
const known=termProjectNames.byUid[uid]
if(!known&&!termProjectNames.loaded){termProjectLoadNames();return ""}
if(!known)return '<span class="pj-job-chip pj-chip-archived" title="The project of this run was deleted">Deleted project</span>'
return '<span class="pj-job-chip pj-color-'+termProjectEscape(termProjectColor(known.color))+'" title="'+termProjectEscape("Project "+known.name)+'">'+termProjectEscape(termProjectShortName(known.name))+"</span>"
}
function termProjectJobsUid(){
const project=termActiveBinding()
return (typeof termState!=="undefined"&&termState.jobsProjectUid)||(project?project.uid:"")
}
function termProjectJobFilter(job){
const uid=termProjectJobsUid()
return !!uid&&!!job&&job.project_uid===uid
}
function termProjectShowJobsFor(projectUid){
if(typeof termState==="undefined"||!projectUid)return false
termState.jobsProjectUid=String(projectUid)
termState.jobsFilter="project"
if(!termState.open&&typeof termOpenPanel==="function")termOpenPanel()
if(!termState.jobsOpen&&typeof termToggleJobsDrawer==="function")termToggleJobsDrawer()
else if(typeof termRefreshJobs==="function")termRefreshJobs()
return true
}
function termProjectJobsFilterSync(){
const bar=typeof document!=="undefined"?document.getElementById("terminalJobsFilters"):null
if(!bar)return
const existing=bar.querySelector('[data-state="project"]')
if(termState.jobsFilter!=="project")termState.jobsProjectUid=""
const project=termProjectJobsUid()
if(project&&!existing){
const button=document.createElement("button")
button.type="button"
button.className="terminal-jobs-filter"
button.dataset.state="project"
button.textContent="This project"
bar.appendChild(button)
}
if(!project&&existing){existing.remove();if(termState.jobsFilter==="project")termState.jobsFilter="all"}
}
function termProjectBindings(){
return termProjectTabs().filter((tab)=>termBindingFor(tab)).map((tab)=>({sessionId:tab.sessionId,label:tab.label,projectUid:tab.project.uid,projectName:tab.project.name,color:tab.project.color,targetId:tab.project.targetId,targetName:tab.project.targetName,state:tab.project.state}))
}
function termProjectOpenTab(projectUid,options){
const opts=options||{}
if(typeof termNewTab!=="function")return Promise.reject(new Error("The terminal is not ready."))
return bridgeCall("projects.binding_state",[projectUid,opts.targetId||""]).catch(()=>null).then((state)=>{
const project=(state&&state.project)||{}
const targetId=opts.targetId||(state&&state.target&&state.target.target_id)||""
const open=typeof termOpenForRun==="function"?termOpenForRun():Promise.resolve()
return open.then(()=>termNewTab(opts.shellId||undefined,{name:termProjectTabName(project.name||"Project"),project:{uid:projectUid,targetId}}))
})
}
function termProjectBindActive(){
const tab=typeof termState!=="undefined"?termProjectFind(termState.activeId):null
if(!tab){termProjectToast("Open a terminal tab first.","error");return Promise.resolve(null)}
return termOpenBindCard(tab)
}
function termProjectRecheckAll(){
return Promise.all(termProjectTabs().filter((tab)=>termBindingFor(tab)).map((tab)=>bridgeCall("projects.binding_state",[tab.project.uid,tab.project.targetId||""]).then((state)=>{
if(!state||!tab.project)return
if(state.state==="deleted"){termUnbindTab(tab,"Project {name} was deleted. This tab is no longer bound.");return}
tab.project=termProjectRecord(state,null,tab.project.uid,tab.project)
termProjectChanged(tab)
}).catch(()=>null))).then(()=>{termProjectNames.loaded=false})
}
const LoyaProjectTerminal={
bindings:termProjectBindings,
openTab:termProjectOpenTab,
bindActive:termProjectBindActive,
activeBinding:termActiveBinding,
showJobsFor:termProjectShowJobsFor,
unbind(sessionId){return termUnbindTab(termProjectFind(sessionId))},
onChange(listener){if(typeof listener==="function")termProjectListeners.push(listener);return ()=>{const at=termProjectListeners.indexOf(listener);if(at>=0)termProjectListeners.splice(at,1)}}
}
if(typeof window!=="undefined")window.LoyaProjectTerminal=LoyaProjectTerminal
if(typeof document!=="undefined"&&typeof document.addEventListener==="function")document.addEventListener("loya:projects-changed",()=>{termProjectRecheckAll()})
