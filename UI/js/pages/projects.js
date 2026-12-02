const PROJECTS_TABS=["overview","items","timeline","details"]
const PROJECTS_EMPTY_TEXT="A project gathers one client's targets, reports, notes and terminal work. Nothing moves: every item stays in its own tab."
const PROJECTS_WORKSPACE_TIP="Projects live inside a workspace. Switch workspace on the Targets page."
const projectsState={ready:false,loading:true,error:"",list:[],workspaces:[],activeWorkspaceId:"",workspaceName:"",query:"",status:"all",showArchived:false,othersOpen:false,currentId:null,forceId:null,current:null,overview:null,links:null,tab:"overview",token:0,refreshing:null,subscribed:false}
function projectsCall(method,args){return bridgeCall("projects."+method,args||[])}
function projectsSay(message,type){if(typeof showToast==="function")showToast(message,type)}
function projectsErrorText(error,fallback){
const text=String(error&&error.message||error||"").replace(/^(conflict|moved):\s*/,"")
return text&&text!=="[object Object]"?text:(fallback||"Something went wrong")
}
function projectsIconHtml(name){return '<i class="icon icon-'+projectsEscape(String(name||"").replace(/[^a-z0-9-]/gi,""))+'"></i>'}
function projectsButtonHtml(action,label,icon,extra){return '<button type="button" class="pj-btn'+(extra&&extra.primary?" pj-btn-primary":"")+(extra&&extra.small?" pj-btn-small":"")+'" data-pj-act="'+projectsEscape(action)+'"'+(extra&&extra.disabled?" disabled":"")+(extra&&extra.title?' title="'+projectsEscape(extra.title)+'"':"")+'>'+(icon?projectsIconHtml(icon):"")+'<span>'+projectsEscape(label)+'</span></button>'}
function projectsEmptyHtml(text,buttons){return '<div class="pj-empty-box"><p>'+projectsEscape(text)+'</p>'+(buttons&&buttons.length?'<div class="pj-empty-actions">'+buttons.join("")+'</div>':"")+'</div>'}
function projectsWorkspaceNames(){const names={};projectsState.workspaces.forEach((workspace)=>{names[String(workspace.id)]=workspace.name||String(workspace.id)});return names}
function projectsWorkspaceName(workspaceId){return projectsWorkspaceNames()[String(workspaceId)]||String(workspaceId||"")}
function projectsGroups(){return projectsGroupByWorkspace(projectsState.list,projectsState.activeWorkspaceId,projectsWorkspaceNames())}
function projectsNotify(action,project){
if(typeof document==="undefined"||typeof CustomEvent!=="function")return
document.dispatchEvent(new CustomEvent("loya:projects-changed",{detail:{source:"projects-page",action,projectId:project?project.id:null,projectUid:project?project.uid:""}}))
}
function projectsLoadWorkspaces(){
return bridgeCall("targets.list_workspaces").then((rows)=>{
projectsState.workspaces=Array.isArray(rows)?rows:[]
const active=projectsState.workspaces.find((workspace)=>workspace.active)||projectsState.workspaces[0]||null
projectsState.activeWorkspaceId=active?String(active.id):""
projectsState.workspaceName=active?String(active.name||active.id):""
}).catch(()=>{})
}
function projectsRefresh(){
const run=Promise.all([projectsLoadWorkspaces(),projectsCall("list",[projectsState.showArchived,true]),bridgeCall("search.live_target").catch(()=>null)]).then((results)=>{
projectsState.list=Array.isArray(results[1])?results[1]:[]
projectsState.liveTargetId=results[2]&&results[2].target_id?String(results[2].target_id):""
projectsState.loading=false
projectsState.error=""
projectsRenderHead()
projectsRenderList()
const current=projectsGroups().current
const wanted=projectsState.currentId
if(wanted!==null&&(current.some((project)=>String(project.id)===String(wanted))||String(projectsState.forceId)===String(wanted)))return projectsSelect(wanted,projectsState.tab)
const first=projectsFilter(current,{query:projectsState.query,status:projectsState.status})[0]
if(first)return projectsSelect(first.id,projectsState.tab)
projectsState.currentId=null
projectsState.current=null
projectsRenderDetail()
}).catch((error)=>{
projectsState.loading=false
projectsState.error=projectsErrorText(error,"Could not load the projects")
projectsRenderList()
projectsRenderDetail()
})
projectsState.refreshing=run
return run
}
function projectsRenderHead(){
const name=document.getElementById("projectsWorkspaceName")
if(name)name.textContent="Workspace: "+(projectsState.workspaceName||"Default")
document.querySelectorAll("#projectsStatusFilter [data-status]").forEach((button)=>button.classList.toggle("is-on",button.dataset.status===projectsState.status))
}
function projectsListRowHtml(project,selected){
const archived=project.archived?'<span class="pj-chip pj-state-archived">Archived</span>':""
const live=!!projectsState.liveTargetId&&String(project.workspace_id||"")===String(projectsState.activeWorkspaceId||project.workspace_id||"")&&(project.target_ids||[]).map(String).indexOf(projectsState.liveTargetId)>=0
return '<button type="button" class="pj-list-row '+projectsColorClass(project.color)+(selected?" is-on":"")+(live?" is-live":"")+'" data-project-id="'+projectsEscape(project.id)+'" aria-current="'+(selected?"true":"false")+'"><span class="pj-dot" aria-hidden="true"></span><span class="pj-list-text"><span class="pj-list-name">'+projectsEscape(project.name)+'</span><span class="pj-list-sub">'+projectsEscape(projectsListLine(project))+'</span></span><span class="pj-list-status pj-status-'+projectsEscape(project.status)+'">'+projectsEscape(projectsStatusLabel(project.status))+'</span>'+archived+'</button>'
}
function projectsOtherRowHtml(project,workspaceName){
const tip="In workspace "+workspaceName+". Switch workspace on the Targets page to open it."
return '<div class="pj-list-row is-other '+projectsColorClass(project.color)+'" title="'+projectsEscape(tip)+'"><span class="pj-dot" aria-hidden="true"></span><span class="pj-list-text"><span class="pj-list-name">'+projectsEscape(project.name)+'</span><span class="pj-list-sub">Switch to '+projectsEscape(workspaceName)+' to open</span></span></div>'
}
function projectsListHtml(){
if(projectsState.loading)return '<div class="pj-list-note">Loading projects...</div>'
if(projectsState.error)return '<div class="pj-list-note is-error">'+projectsEscape(projectsState.error)+'</div>'
const groups=projectsGroups()
const shown=projectsFilter(groups.current,{query:projectsState.query,status:projectsState.status})
let html=""
if(!groups.current.length)html+='<div class="pj-list-note">No projects in this workspace yet.</div>'
else if(!shown.length)html+='<div class="pj-list-note">No projects match these filters.</div>'
else html+=shown.map((project)=>projectsListRowHtml(project,String(project.id)===String(projectsState.currentId))).join("")
if(groups.otherCount){
const open=projectsState.othersOpen
html+='<div class="pj-list-group'+(open?" is-open":"")+'"><button type="button" class="pj-list-group-head" data-pj-act="toggle-others" aria-expanded="'+(open?"true":"false")+'">'+projectsIconHtml(open?"caret-down":"caret-right")+'<span>In other workspaces ('+groups.otherCount+')</span></button>'
if(open)html+='<div class="pj-list-group-body">'+groups.others.map((group)=>group.projects.map((project)=>projectsOtherRowHtml(project,group.workspaceName)).join("")).join("")+'</div>'
html+='</div>'
}
return html
}
function projectsRenderList(){const list=document.getElementById("projectsList");if(list)list.innerHTML=projectsListHtml()}
function projectsSelect(projectId,tab){
const token=++projectsState.token
projectsState.currentId=projectId
if(tab&&PROJECTS_TABS.indexOf(tab)>=0)projectsState.tab=tab
projectsRenderList()
return Promise.all([projectsCall("get",[projectId]),projectsCall("overview",[projectId]).catch(()=>null)]).then((results)=>{
if(token!==projectsState.token)return
projectsState.current=results[0]||null
projectsState.overview=results[1]
projectsState.links=null
projectsRenderDetail()
}).catch((error)=>{
if(token!==projectsState.token)return
projectsState.current=null
projectsState.currentId=null
projectsSay(projectsErrorText(error,"Could not open the project"),"error")
projectsRenderList()
projectsRenderDetail()
})
}
function projectsReload(){return projectsState.currentId===null?projectsRefresh():Promise.all([projectsRefreshListOnly(),projectsSelect(projectsState.currentId,projectsState.tab)])}
function projectsRefreshListOnly(){return projectsCall("list",[projectsState.showArchived,true]).then((rows)=>{projectsState.list=Array.isArray(rows)?rows:[];projectsRenderList()}).catch(()=>{})}
function projectsShowEmpty(html){
const empty=document.getElementById("projectsEmpty"),main=document.getElementById("projectsDetailMain")
if(!empty||!main)return
empty.innerHTML=html
empty.classList.remove("hidden")
main.classList.add("hidden")
}
function projectsRenderDetail(){
const project=projectsState.current
if(projectsState.loading){projectsShowEmpty('<div class="pj-list-note">Loading...</div>');return}
if(!project){
const hasAny=projectsGroups().current.length>0
projectsShowEmpty(hasAny?projectsEmptyHtml("Pick a project from the list.",[]):projectsEmptyHtml(PROJECTS_EMPTY_TEXT,[projectsButtonHtml("new","New project","add",{primary:true})]))
return
}
if(projectsState.activeWorkspaceId&&project.workspace_id&&String(project.workspace_id)!==projectsState.activeWorkspaceId){
const workspaceName=project.workspace_name||projectsWorkspaceName(project.workspace_id)
projectsShowEmpty(projectsEmptyHtml(project.name+" is in workspace "+workspaceName+". Switch workspace on the Targets page to open it.",[projectsButtonHtml("go-targets","Open Targets","target")]))
return
}
document.getElementById("projectsEmpty").classList.add("hidden")
document.getElementById("projectsDetailMain").classList.remove("hidden")
document.getElementById("projectsDetailDot").className="pj-dot "+projectsColorClass(project.color)
document.getElementById("projectsDetailName").textContent=project.name
document.getElementById("projectsDetailArchived").classList.toggle("hidden",!project.archived)
const status=document.getElementById("projectsDetailStatus")
status.value=project.status
status.disabled=!!project.archived
const meta=[project.client,project.code,projectsDateRangeLabel(project.start_date,project.end_date)].filter(Boolean)
document.getElementById("projectsDetailMeta").innerHTML=meta.map((part)=>'<span>'+projectsEscape(part)+'</span>').join("")
const scope=document.getElementById("projectsDetailScope")
scope.textContent=project.scope_note?"Scope: "+project.scope_note:""
scope.classList.toggle("hidden",!project.scope_note)
const terminal=document.getElementById("projectsOpenTerminalBtn")
terminal.disabled=!!project.archived
terminal.title=project.archived?"Unarchive the project to open a bound terminal tab":"Open a terminal tab bound to this project and its default target"
document.getElementById("projectsNewReportBtn").disabled=!!project.archived
document.getElementById("projectsLinkBtn").disabled=!!project.archived
projectsRenderTabs()
}
function projectsRenderTabs(){
document.querySelectorAll("#projectsTabs [data-tab]").forEach((button)=>{const on=button.dataset.tab===projectsState.tab;button.classList.toggle("is-on",on);button.setAttribute("aria-selected",on?"true":"false")})
const panel=document.getElementById("projectsTabPanel")
if(!panel)return
panel.dataset.tab=projectsState.tab
const renderers={overview:typeof projectsOverviewRender==="function"?projectsOverviewRender:null,items:typeof projectsItemsRender==="function"?projectsItemsRender:null,timeline:typeof projectsTimelineRender==="function"?projectsTimelineRender:null,details:typeof projectsDetailsRender==="function"?projectsDetailsRender:null}
const render=renderers[projectsState.tab]
if(render)render(panel,projectsState)
else panel.innerHTML=""
}
function projectsSwitchTab(tab){
if(PROJECTS_TABS.indexOf(tab)<0||tab===projectsState.tab)return
const leave=typeof projectsDetailsBeforeLeave==="function"&&projectsState.tab==="details"?projectsDetailsBeforeLeave():Promise.resolve(true)
Promise.resolve(leave).then((free)=>{if(!free)return;projectsState.tab=tab;projectsRenderTabs()})
}
function projectsSetStatus(status){
const project=projectsState.current
if(!project||status===project.status)return Promise.resolve()
return projectsCall("set_status",[project.id,status]).then((view)=>{
projectsState.current=view||Object.assign({},project,{status})
projectsSay(project.name+" is now "+projectsStatusLabel(status).toLowerCase())
projectsNotify("status",projectsState.current)
return projectsReload()
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not change the status"),"error");projectsRenderDetail()})
}
function projectsOpenTerminal(project){
const target=project||projectsState.current
if(!target)return Promise.resolve(null)
const api=typeof window!=="undefined"?window.LoyaProjectTerminal:null
if(!api||typeof api.openTab!=="function"){projectsSay("Bound terminal tabs are not available yet","error");return Promise.resolve(null)}
return Promise.resolve(api.openTab(target.uid,{targetId:target.default_target_id||""})).catch((error)=>{projectsSay(projectsErrorText(error,"Could not open the terminal"),"error");return null})
}
function projectsTargetIds(){return ((projectsState.overview&&projectsState.overview.targets)||[]).filter((target)=>target.state!=="missing").map((target)=>String(target.target_id))}
function projectsNewReport(){
const project=projectsState.current
if(!project)return Promise.resolve(null)
const targetIds=projectsTargetIds()
return Promise.resolve(goToPage("reporting")).then(()=>{
if(window.Reporting&&typeof Reporting.newReport==="function")return Reporting.newReport({projectId:project.id,targetIds})
projectsSay("Reporting is not ready yet","error")
return null
})
}
function projectsOpenRuns(){
const open=()=>{if(typeof termState!=="undefined"&&!termState.jobsOpen&&typeof termToggleJobsDrawer==="function")termToggleJobsDrawer()}
if(typeof termOpenForRun==="function")return Promise.resolve(termOpenForRun()).then(open).catch(()=>{})
open()
return Promise.resolve()
}
function projectsArchive(project,archive){
if(!project)return Promise.resolve(null)
const item={id:project.id,title:project.name,name:project.name,archived:project.archived}
const call=archive?(typeof archArchive==="function"?archArchive("projects",[item],{cascade:false}):bridgeCall("archive.archive",["projects",[project.id],"manual",false,null])):(typeof archUnarchive==="function"?archUnarchive("projects",[item],{}):bridgeCall("archive.unarchive",["projects",[project.id],false,null]))
return Promise.resolve(call).then((result)=>{
if(!result)return null
if(archive&&!projectsState.showArchived)projectsState.currentId=null
projectsNotify(archive?"archive":"unarchive",project)
return projectsRefresh()
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not archive the project"),"error");return null})
}
function projectsDelete(project){
if(!project)return Promise.resolve(null)
return appConfirm("Delete project "+project.name+"? Linked targets, reports, notes and chains are not deleted.",{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return null
return projectsCall("delete",[project.id]).then(()=>{
projectsSay("Moved "+project.name+" to the Recycle Bin. Restore it in Settings, Recycle Bin.")
projectsState.currentId=null
projectsState.forceId=null
projectsNotify("delete",project)
return projectsRefresh()
})
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not delete the project"),"error"))
}
function projectsDuplicate(project){
if(!project)return Promise.resolve(null)
const names=projectsGroups().current.map((item)=>item.name)
const payload={name:projectsNewTitle(project.name+" copy",names),client:project.client||"",code:project.code||"",status:"planned",color:project.color,start_date:project.start_date||"",end_date:project.end_date||"",scope_note:project.scope_note||"",description:project.description||"",contacts:project.contacts||[],target_ids:projectsTargetIds()}
return projectsCall("create",[payload]).then((view)=>{
projectsSay("Created "+view.name+" with the same settings and targets")
projectsState.currentId=view.id
projectsState.tab="overview"
projectsNotify("create",view)
return projectsRefresh()
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not duplicate the project"),"error"))
}
function projectsMenuAt(anchor,items){
if(typeof openContextMenu!=="function"||!anchor)return
const rect=anchor.getBoundingClientRect()
openContextMenu(items,rect.right-210,rect.bottom+4)
}
function projectsOpenMoreMenu(anchor){
const project=projectsState.current
if(!project)return
projectsMenuAt(anchor,[
{label:"Edit details",icon:"edit",disabled:!!project.archived,fn:()=>projectsDetailsOpenCard(project)},
{label:"Duplicate settings",icon:"copy",fn:()=>projectsDuplicate(project)},
{label:project.archived?"Unarchive":"Archive",icon:project.archived?"restore":"archive",fn:()=>projectsArchive(project,!project.archived)},
{sep:true},
{label:"Export project...",icon:"upload",fn:()=>projectsTransferOpenExport(project)},
{label:"Import project...",icon:"download",fn:()=>projectsTransferOpenImport()},
{sep:true},
{label:"Delete project",icon:"trash",danger:true,fn:()=>projectsDelete(project)}
])
}
function projectsOpenHeadMenu(anchor){
projectsMenuAt(anchor,[
{label:"Import project...",icon:"download",fn:()=>projectsTransferOpenImport()},
{label:projectsState.showArchived?"Hide archived projects":"Show archived projects",icon:"archive",fn:()=>{projectsState.showArchived=!projectsState.showArchived;projectsRefresh()}},
{label:"Open Archive",icon:"archive",fn:()=>goToPage("archive")}
])
}
function projectsOpenLinkMenu(anchor){
const labels={target:["Targets","target"],report:["Reports","report"],note:["Notes","edit"],chain:["Chains","chain"],session:["Saved sessions","folder"],evidence:["Evidence","image"]}
projectsMenuAt(anchor,PROJECTS_LINK_KINDS.map((kind)=>({label:"Link "+labels[kind][0].toLowerCase()+"...",icon:labels[kind][1],fn:()=>projectsItemsOpenPicker(kind)})))
}
function projectsHandleAction(action,element){
if(action==="new")return projectsDetailsOpenCard(null)
if(action==="go-targets")return goToPage("targets")
if(action==="toggle-others"){projectsState.othersOpen=!projectsState.othersOpen;projectsRenderList();return null}
return null
}
function projectsBindPage(root){
if(!root)return
document.getElementById("projectsSearch").addEventListener("input",(event)=>{projectsState.query=event.target.value;projectsRenderList()})
document.getElementById("projectsStatusFilter").addEventListener("click",(event)=>{const button=event.target.closest("[data-status]");if(!button)return;projectsState.status=button.dataset.status;projectsRenderHead();projectsRenderList()})
document.getElementById("projectsNewBtn").addEventListener("click",()=>projectsDetailsOpenCard(null))
document.getElementById("projectsHeadMoreBtn").addEventListener("click",(event)=>projectsOpenHeadMenu(event.currentTarget))
document.getElementById("projectsWorkspaceChip").addEventListener("click",()=>goToPage("targets"))
document.getElementById("projectsWorkspaceChip").title=PROJECTS_WORKSPACE_TIP
document.getElementById("projectsList").addEventListener("click",(event)=>{
const row=event.target.closest("[data-project-id]")
if(row){projectsState.forceId=null;projectsSelect(row.dataset.projectId);return}
const action=event.target.closest("[data-pj-act]")
if(action)projectsHandleAction(action.dataset.pjAct,action)
})
document.getElementById("projectsEmpty").addEventListener("click",(event)=>{const action=event.target.closest("[data-pj-act]");if(action)projectsHandleAction(action.dataset.pjAct,action)})
document.getElementById("projectsDetailStatus").addEventListener("change",(event)=>projectsSetStatus(event.target.value))
document.getElementById("projectsDetailEditBtn").addEventListener("click",()=>{if(projectsState.current)projectsDetailsOpenCard(projectsState.current)})
document.getElementById("projectsDetailMoreBtn").addEventListener("click",(event)=>projectsOpenMoreMenu(event.currentTarget))
document.getElementById("projectsOpenTerminalBtn").addEventListener("click",()=>projectsOpenTerminal())
document.getElementById("projectsNewReportBtn").addEventListener("click",()=>projectsNewReport())
document.getElementById("projectsLinkBtn").addEventListener("click",(event)=>projectsOpenLinkMenu(event.currentTarget))
document.getElementById("projectsExportBtn").addEventListener("click",()=>{if(projectsState.current)projectsTransferOpenExport(projectsState.current)})
document.getElementById("projectsTabs").addEventListener("click",(event)=>{const button=event.target.closest("[data-tab]");if(button)projectsSwitchTab(button.dataset.tab)})
document.getElementById("projectsTabs").addEventListener("keydown",(event)=>{
if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft")return
const position=PROJECTS_TABS.indexOf(projectsState.tab)
const next=PROJECTS_TABS[(position+(event.key==="ArrowRight"?1:PROJECTS_TABS.length-1))%PROJECTS_TABS.length]
event.preventDefault()
projectsSwitchTab(next)
const button=document.querySelector('#projectsTabs [data-tab="'+next+'"]')
if(button)button.focus()
})
}
function projectsSubscribe(){
if(projectsState.subscribed)return
projectsState.subscribed=true
const api=typeof window!=="undefined"?window.LoyaProjectTerminal:null
if(api&&typeof api.onChange==="function")api.onChange(()=>{if(projectsState.ready&&projectsState.tab==="overview"&&projectsState.current&&typeof projectsOverviewRenderTabs==="function")projectsOverviewRenderTabs()})
}
function projectsPageVisible(){const page=document.querySelector('.page[data-page="projects"]');return !!(page&&page.classList.contains("active"))}
function initProjects(){
return fetch("../pages/projects.html").then((response)=>response.text()).then((html)=>{
document.querySelector('.page[data-page="projects"]').innerHTML=html
projectsBindPage(document.getElementById("projectsPage"))
projectsState.ready=true
projectsSubscribe()
return projectsRefresh()
}).catch((error)=>console.error("projects init failed",error))
}
const LoyaProjects={
open(projectId,tab){
projectsState.currentId=projectId
projectsState.forceId=projectId
if(tab&&PROJECTS_TABS.indexOf(tab)>=0)projectsState.tab=tab
const shown=projectsPageVisible()
return Promise.resolve(goToPage("projects")).then(()=>shown?projectsSelect(projectId,projectsState.tab):projectsState.refreshing)
},
refresh(){return projectsState.ready?projectsRefresh():Promise.resolve()},
current(){return projectsState.current?Object.assign({},projectsState.current):null}
}
if(typeof window!=="undefined")window.LoyaProjects=LoyaProjects
if(typeof document!=="undefined"&&document.addEventListener){
document.addEventListener("loya:page-shown",(event)=>{
const detail=event.detail||{}
if(detail.page!=="projects"||detail.first||!projectsState.ready)return
projectsRefresh()
})
document.addEventListener("loya:live-target-changed",()=>{if(projectsState.ready)bridgeCall("search.live_target").then((live)=>{projectsState.liveTargetId=live&&live.target_id?String(live.target_id):"";projectsRenderList()}).catch(()=>{})})
document.addEventListener("loya:ai-data-changed",(event)=>{if(event.detail&&event.detail.kind==="projects"&&projectsState.ready&&projectsPageVisible())projectsRefresh()})
document.addEventListener("loya:projects-changed",(event)=>{
const detail=event.detail||{}
if(detail.source==="projects-page"||!projectsState.ready)return
if(projectsPageVisible())projectsRefresh()
})
document.addEventListener("loya:archive-changed",(event)=>{
const detail=event.detail||{}
if(detail.area==="projects"&&projectsState.ready&&projectsPageVisible())projectsRefresh()
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_TABS,PROJECTS_EMPTY_TEXT,projectsState,projectsErrorText,projectsListHtml,projectsListRowHtml,projectsOtherRowHtml,projectsEmptyHtml,projectsButtonHtml,LoyaProjects}
