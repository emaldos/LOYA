const PROJECTS_TABS=["overview","items","timeline","details"]
const PROJECTS_EMPTY_TEXT="A project gathers one client's targets, reports, notes and terminal work. Nothing moves: every item stays in its own tab."
const PROJECTS_WORKSPACE_TIP="Projects live inside a workspace. Switch workspace on the Targets page."
const projectsState={ready:false,loading:true,error:"",list:[],workspaces:[],activeWorkspaceId:"",workspaceName:"",query:"",status:"all",showArchived:false,othersOpen:false,currentId:null,forceId:null,current:null,overview:null,links:null,tab:"overview",token:0,refreshing:null,subscribed:false,tagsByUid:{},tagFilter:{tags:[],match:"any"},tagEditorUid:""}
function projectsTagsReady(){return typeof LoyaTags!=="undefined"&&!!LoyaTags&&typeof LoyaTags.chips==="function"}
function projectsTagsOf(project){return (project&&projectsState.tagsByUid[String(project.uid||"")])||[]}
function projectsTagMatch(project){return !projectsTagsReady()||typeof LoyaTags.matches!=="function"||LoyaTags.matches(projectsTagsOf(project),projectsState.tagFilter)}
function projectsLoadTags(){
if(!projectsTagsReady())return Promise.resolve({})
const uids=projectsState.list.map((project)=>project.uid).filter(Boolean)
if(!uids.length)return Promise.resolve({})
return bridgeCall("tags.of",["project",uids]).then((map)=>{projectsState.tagsByUid=map&&typeof map==="object"?map:{};if(!projectsState.loading)projectsRenderList();return projectsState.tagsByUid}).catch(()=>({}))
}
function projectsRenderTags(project){
const host=typeof document!=="undefined"?document.getElementById("projectsDetailTags"):null
if(!host)return
if(!projectsTagsReady()||!project){host.classList.add("hidden");host.innerHTML="";projectsState.tagEditorUid="";return}
host.classList.remove("hidden")
if(project.archived||typeof LoyaTags.editor!=="function"){projectsState.tagEditorUid="";host.innerHTML=LoyaTags.chips("project",project.uid,projectsTagsOf(project));return}
if(projectsState.tagEditorUid===project.uid&&host.firstChild)return
projectsState.tagEditorUid=project.uid
LoyaTags.editor(host,"project",project.uid,(list)=>{projectsState.tagsByUid[project.uid]=Array.isArray(list)?list:[];projectsRenderList()},{tags:projectsTagsOf(project),placeholder:"Add a tag"})
}
function projectsCall(method,args){return bridgeCall("projects."+method,args||[])}
function projectsAllTabs(){return typeof projectsTabIds==="function"?projectsTabIds():PROJECTS_TABS}
function projectsIsTab(tab){return !!tab&&projectsAllTabs().indexOf(tab)>=0}
function projectsSay(message,type){if(typeof showToast==="function")showToast(message,type)}
function projectsErrorText(error,fallback){
const text=String(error&&error.message||error||"").replace(/^(conflict|moved):\s*/,"")
return text&&text!=="[object Object]"?text:(fallback||"Something went wrong")
}
const PROJECTS_FOCUS_ATTRIBUTES=["data-pj-act","data-pj-ext-action","data-pj-tt","data-pj-act-log","data-pj-el","data-pj-item","data-pj-tl","data-pj-tl-filter","data-pj-contact","data-tab","data-kind","data-ref","data-task-id","data-event-id","data-session","data-project-id","data-status","data-card","data-contact-row","data-contact-field"]
const PROJECTS_FOCUSABLE='button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])'
function projectsAttributeSelector(name,value){return "["+name+'="'+String(value).replace(/["\\]/g,"\\$&")+'"]'}
function projectsFocusSelector(element){
if(!element||typeof element.getAttribute!=="function")return ""
if(element.id)return projectsAttributeSelector("id",element.id)
const parts=PROJECTS_FOCUS_ATTRIBUTES.filter((name)=>element.hasAttribute(name)).map((name)=>projectsAttributeSelector(name,element.getAttribute(name)))
if(parts.length)return String(element.tagName||"").toLowerCase()+parts.join("")
const form=typeof element.closest==="function"?element.closest("[data-pj-form]"):null
return form?projectsAttributeSelector("data-pj-form",form.getAttribute("data-pj-form"))+" "+String(element.tagName||"").toLowerCase():""
}
function projectsFocusPath(element,container){
const path=[]
for(let node=element;node&&node!==container;node=node.parentElement){const selector=projectsFocusSelector(node);if(selector&&path.indexOf(selector)<0)path.push(selector)}
return path
}
function projectsFocusable(element){return !!(element&&typeof element.matches==="function"&&element.matches(PROJECTS_FOCUSABLE))}
function projectsRestoreFocus(container,path){
if(!container)return false
for(const selector of path||[]){
let found=null
try{found=container.querySelector(selector)}catch(_){found=null}
if(!found)continue
const target=projectsFocusable(found)?found:found.querySelector(PROJECTS_FOCUSABLE)
if(target){target.focus();return true}
}
if(!container.hasAttribute("tabindex"))container.setAttribute("tabindex","-1")
container.focus()
return false
}
function projectsKeepFocus(container,render){
const active=typeof document!=="undefined"?document.activeElement:null
const inside=!!(container&&active&&active!==container&&typeof container.contains==="function"&&container.contains(active))
const path=inside?projectsFocusPath(active,container):[]
render()
if(inside&&!(document.activeElement&&container.contains(document.activeElement)&&document.activeElement.isConnected))projectsRestoreFocus(container,path)
}
function projectsFocusLost(){
if(typeof document==="undefined")return false
const active=document.activeElement
return !active||active===document.body||!active.isConnected||(typeof active.getClientRects==="function"&&!active.getClientRects().length)
}
function projectsFocusIfLost(){
if(!projectsPageVisible()||!projectsFocusLost()||document.querySelector(".confirm-overlay")||(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top&&LoyaProfileCard.top()))return
const target=document.querySelector('#projectsList [aria-current="true"]')||document.querySelector("#projectsList [data-project-id]")||document.getElementById("projectsSearch")
if(target)target.focus()
}
function projectsIconHtml(name){return '<i class="icon icon-'+projectsEscape(String(name||"").replace(/^icon-/i,"").replace(/[^a-z0-9-]/gi,""))+'"></i>'}
function projectsButtonHtml(action,label,icon,extra){return '<button type="button" class="pj-btn'+(extra&&extra.primary?" pj-btn-primary":"")+(extra&&extra.small?" pj-btn-small":"")+'" data-pj-act="'+projectsEscape(action)+'"'+(extra&&extra.disabled?" disabled":"")+(extra&&extra.title?' title="'+projectsEscape(extra.title)+'"':"")+'>'+(icon?projectsIconHtml(icon):"")+'<span>'+projectsEscape(label)+'</span></button>'}
function projectsEmptyHtml(text,buttons){return '<div class="pj-empty-box">'+(typeof EmptyState!=="undefined"?EmptyState.art("projects"):"")+'<p>'+projectsEscape(text)+'</p>'+(buttons&&buttons.length?'<div class="pj-empty-actions">'+buttons.join("")+'</div>':"")+'</div>'}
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
function projectsApplyList(rows){
const all=Array.isArray(rows)?rows:[]
projectsState.archivedCount=all.filter((row)=>row&&row.archived&&(!projectsState.activeWorkspaceId||String(row.workspace_id)===String(projectsState.activeWorkspaceId))).length
projectsState.list=projectsState.showArchived?all:all.filter((row)=>!(row&&row.archived))
}
function projectsShowArchivedHtml(){return projectsState.archivedCount&&!projectsState.showArchived?projectsButtonHtml("show-archived","Show archived ("+projectsState.archivedCount+")","archive",{small:true}):""}
function projectsArchivedNoteHtml(){return '<div class="pj-archived-note" role="note"><span>This project is archived, so it is read only.</span>'+projectsButtonHtml("restore-project","Restore to edit","restore",{small:true})+'</div>'}
function projectsRefresh(){
const run=Promise.all([projectsLoadWorkspaces(),projectsCall("list",[true,true]),bridgeCall("search.live_target").catch(()=>null)]).then((results)=>{
projectsApplyList(results[1])
projectsState.liveTargetId=results[2]&&results[2].target_id?String(results[2].target_id):""
return projectsLoadTags()
}).then(()=>{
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
document.querySelectorAll("#projectsStatusFilter [data-status]").forEach((button)=>{const on=button.dataset.status===projectsState.status;button.classList.toggle("is-on",on);button.setAttribute("aria-pressed",on?"true":"false")})
}
function projectsListRowHtml(project,selected){
const archived=project.archived?'<span class="pj-chip pj-state-archived">Archived</span>':""
const tagChips=projectsTagsReady()?LoyaTags.chips("project",project.uid,projectsTagsOf(project),{max:2}):""
const live=!!projectsState.liveTargetId&&String(project.workspace_id||"")===String(projectsState.activeWorkspaceId||project.workspace_id||"")&&(project.target_ids||[]).map(String).indexOf(projectsState.liveTargetId)>=0
return '<div class="pj-list-row '+projectsColorClass(project.color)+(selected?" is-on":"")+(live?" is-live":"")+(tagChips?" has-tags":"")+'"><button type="button" class="pj-list-open" data-project-id="'+projectsEscape(project.id)+'" aria-current="'+(selected?"true":"false")+'"><span class="pj-dot" aria-hidden="true"></span><span class="pj-list-text"><span class="pj-list-name">'+projectsEscape(project.name)+'</span><span class="pj-list-sub">'+projectsEscape(projectsListLine(project))+'</span></span><span class="pj-list-status pj-status-'+projectsEscape(project.status)+'">'+projectsEscape(projectsStatusLabel(project.status))+'</span>'+archived+'</button>'+(tagChips?'<div class="pj-list-tags">'+tagChips+'</div>':"")+'</div>'
}
function projectsOtherRowHtml(project,workspaceName){
const tip="In workspace "+workspaceName+". Switch workspace on the Targets page to open it."
return '<div class="pj-list-row is-other '+projectsColorClass(project.color)+'" title="'+projectsEscape(tip)+'"><span class="pj-dot" aria-hidden="true"></span><span class="pj-list-text"><span class="pj-list-name">'+projectsEscape(project.name)+'</span><span class="pj-list-sub">Switch to '+projectsEscape(workspaceName)+' to open</span></span></div>'
}
function projectsListHtml(){
if(projectsState.loading)return '<div class="pj-list-note">Loading projects...</div>'
if(projectsState.error)return '<div class="pj-list-note is-error">'+projectsEscape(projectsState.error)+'</div>'
const groups=projectsGroups()
const shown=projectsFilter(groups.current,{query:projectsState.query,status:projectsState.status}).filter(projectsTagMatch)
let html=""
if(!groups.current.length)html+=projectsShowArchivedHtml()?'<div class="pj-list-note">No active projects.</div><div class="pj-list-empty-actions">'+projectsShowArchivedHtml()+'</div>':'<div class="pj-list-note">No projects in this workspace yet.</div>'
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
function projectsRenderList(){const list=document.getElementById("projectsList");if(list)projectsKeepFocus(list,()=>{list.innerHTML=projectsListHtml()})}
function projectsSelect(projectId,tab){
const token=++projectsState.token
projectsState.currentId=projectId
if(projectsIsTab(tab))projectsState.tab=tab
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
function projectsRefreshListOnly(){return projectsCall("list",[true,true]).then((rows)=>{projectsApplyList(rows);projectsRenderList()}).catch(()=>{})}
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
projectsShowEmpty(hasAny?projectsEmptyHtml("Pick a project from the list.",[]):projectsEmptyHtml(PROJECTS_EMPTY_TEXT,[projectsButtonHtml("new","New project","add",{primary:true}),projectsShowArchivedHtml()].filter(Boolean)))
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
projectsScopeReminder(project)
const terminal=document.getElementById("projectsOpenTerminalBtn")
terminal.disabled=!!project.archived
terminal.title=project.archived?"Unarchive the project to open a bound terminal tab":"Open a terminal tab bound to this project and its default target"
document.getElementById("projectsNewReportBtn").disabled=!!project.archived
document.getElementById("projectsLinkBtn").disabled=!!project.archived
const edit=document.getElementById("projectsDetailEditBtn")
edit.disabled=!!project.archived
edit.title=project.archived?"Restore the project to edit it":"Edit project"
if(typeof projectsTimeRenderHead==="function")projectsTimeRenderHead(project)
projectsRenderTags(project)
if(typeof projectsExtensionActionsRender==="function")projectsExtensionActionsRender(document.getElementById("projectsExtActions"),project)
projectsRenderTabs()
}
function projectsRenderTabs(){
if(typeof projectsExtensionSyncTabs==="function")projectsExtensionSyncTabs(document.getElementById("projectsTabs"))
if(!projectsIsTab(projectsState.tab))projectsState.tab="overview"
document.querySelectorAll("#projectsTabs [data-tab]").forEach((button)=>{const on=button.dataset.tab===projectsState.tab;button.classList.toggle("is-on",on);button.setAttribute("aria-selected",on?"true":"false");button.id="projectsTab-"+button.dataset.tab;button.setAttribute("aria-controls","projectsTabPanel");button.tabIndex=on?0:-1})
if(typeof projectsTabsLayout==="function")projectsTabsLayout()
const panel=document.getElementById("projectsTabPanel")
if(!panel)return
panel.dataset.tab=projectsState.tab
panel.setAttribute("aria-labelledby","projectsTab-"+projectsState.tab)
if(!panel.hasAttribute("tabindex"))panel.setAttribute("tabindex","-1")
const renderers={overview:typeof projectsOverviewRender==="function"?projectsOverviewRender:null,items:typeof projectsItemsRender==="function"?projectsItemsRender:null,timeline:typeof projectsTimelineRender==="function"?projectsTimelineRender:null,details:typeof projectsDetailsRender==="function"?projectsDetailsRender:null}
const render=renderers[projectsState.tab]
const extension=PROJECTS_TABS.indexOf(projectsState.tab)<0&&typeof projectsExtensionMount==="function"
if(!extension&&typeof projectsExtensionUnmount==="function")projectsExtensionUnmount()
projectsKeepFocus(panel,()=>{if(extension)projectsExtensionMount(panel,projectsState.tab,projectsState.current);else if(render)render(panel,projectsState);else panel.innerHTML="";if(projectsState.current&&projectsState.current.archived)panel.insertAdjacentHTML("afterbegin",projectsArchivedNoteHtml())})
}
const projectsScopeShown=new Set()
function projectsScopeReminder(project){
const note=String(project&&project.scope_note||"").trim()
const key=String(project&&project.uid||"")+"|"+note
if(!note||projectsScopeShown.has(key)||typeof showToast!=="function")return
projectsScopeShown.add(key)
showToast("Scope: "+note,"info","projects",{key:"project-scope",action:{label:"Details",onClick:()=>projectsSwitchTab("details")}})
}
function projectsSwitchTab(tab){
if(!projectsIsTab(tab)||tab===projectsState.tab)return
const leave=typeof projectsDetailsBeforeLeave==="function"&&projectsState.tab==="details"?projectsDetailsBeforeLeave():Promise.resolve(true)
return Promise.resolve(leave).then((free)=>{if(!free)return;projectsState.tab=tab;projectsRenderTabs()})
}
function projectsTabForKey(current,key){
const tabs=projectsAllTabs()
const position=Math.max(0,tabs.indexOf(current))
if(key==="ArrowRight")return tabs[(position+1)%tabs.length]
if(key==="ArrowLeft")return tabs[(position+tabs.length-1)%tabs.length]
if(key==="Home")return tabs[0]
if(key==="End")return tabs[tabs.length-1]
return null
}
function projectsSetStatus(status){
const project=projectsState.current
if(!project||status===project.status)return Promise.resolve()
return projectsCall("set_status",[project.id,status]).then((view)=>{
projectsState.current=view||Object.assign({},project,{status})
projectsSay(project.name+" is now "+projectsStatusLabel(status).toLowerCase())
projectsNotify("status",projectsState.current)
return projectsReload().then(()=>{if(status==="done"&&typeof projectsFinalizeOffer==="function")return projectsFinalizeOffer(projectsState.current||project)})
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
return Promise.all([typeof projectsBlueprintReportTemplate==="function"?projectsBlueprintReportTemplate(project):"",goToPage("reporting")]).then((results)=>{
if(window.Reporting&&typeof Reporting.newReport==="function")return Reporting.newReport(Object.assign({projectId:project.id,targetIds},results[0]?{preselect:results[0]}:{}))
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
return projectsRefresh().then(projectsFocusIfLost)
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
return projectsRefresh().then(projectsFocusIfLost)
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
return projectsRefresh().then(projectsFocusIfLost)
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not duplicate the project"),"error"))
}
function projectsMenuAt(anchor,items){
if(typeof openContextMenu!=="function"||!anchor)return
const rect=anchor.getBoundingClientRect()
const wrapped=items.map((item)=>item.sep||typeof item.fn!=="function"?item:Object.assign({},item,{fn:(event)=>{if(anchor.isConnected&&typeof anchor.focus==="function")anchor.focus();return item.fn(event)}}))
openContextMenu(wrapped,rect.right-210,rect.bottom+4)
projectsMenuKeys(anchor)
}
function projectsMenuNext(list,at,key){
if(!list.length)return null
if(key==="Home")return list[0]
if(key==="End")return list[list.length-1]
if(at<0)return key==="ArrowUp"?list[list.length-1]:list[0]
return list[(at+(key==="ArrowUp"?list.length-1:1))%list.length]
}
function projectsMenuKeys(anchor){
const menu=document.querySelector("#appContextMenu.app-context-menu")
if(!menu)return
menu.setAttribute("role","menu")
const label=anchor.getAttribute("aria-label")||String(anchor.textContent||"").trim()
if(label)menu.setAttribute("aria-label",label)
menu.querySelectorAll(".app-context-menu-item").forEach((button)=>{button.setAttribute("role","menuitem");button.tabIndex=-1})
menu.querySelectorAll(".app-context-menu-sep").forEach((line)=>line.setAttribute("role","separator"))
const entries=()=>Array.from(menu.querySelectorAll(".app-context-menu-item:not(:disabled)"))
menu.addEventListener("keydown",(event)=>{
if(["ArrowDown","ArrowUp","Home","End"].indexOf(event.key)>=0){event.preventDefault();const list=entries();const next=projectsMenuNext(list,list.indexOf(document.activeElement),event.key);if(next)next.focus();return}
if(event.key==="Escape"||event.key==="Tab"){event.preventDefault();event.stopPropagation();if(typeof closeContextMenu==="function")closeContextMenu();if(anchor.isConnected)anchor.focus()}
})
const first=entries()[0]
if(first)first.focus()
}
function projectsOpenMoreMenu(anchor){
const project=projectsState.current
if(!project)return
projectsMenuAt(anchor,[
{label:"Edit details",icon:"edit",disabled:!!project.archived,fn:()=>projectsDetailsOpenCard(project)},
{label:"Duplicate settings",icon:"copy",fn:()=>projectsDuplicate(project)},
{label:"Move to workspace...",icon:"folder",disabled:!!project.archived||typeof projectsMoveOpen!=="function",fn:()=>projectsMoveOpen(project)},
{label:"Checklist templates...",icon:"checklist",disabled:!!project.archived||typeof projectsTemplatesOpen!=="function",fn:()=>projectsTemplatesOpen(project)},
{label:"Close out engagement...",icon:"checklist",disabled:typeof projectsCloseoutOpen!=="function",fn:()=>projectsCloseoutOpen(project)},
{label:"Lessons learned...",icon:"edit",disabled:typeof projectsLessonsOpen!=="function",fn:()=>projectsLessonsOpen(project)},
{label:"Save as project template...",icon:"layers",disabled:typeof projectsBlueprintSave!=="function",fn:()=>projectsBlueprintSave(project)},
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
{label:"New from template...",icon:"layers",disabled:typeof projectsBlueprintNew!=="function",fn:()=>projectsBlueprintNew()},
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
if(action==="show-archived"){projectsState.showArchived=true;return projectsRefresh()}
if(action==="restore-project")return projectsArchive(projectsState.current,false)
return null
}
const PROJECTS_SIZE_CLASSES=[["is-compact",820],["is-small",620],["is-tiny",520]]
const PROJECTS_NARROW_DETAIL=560
function projectsSizeClasses(width){return PROJECTS_SIZE_CLASSES.filter((entry)=>width>0&&width<=entry[1]).map((entry)=>entry[0])}
function projectsWatchSize(root){
const detail=document.getElementById("projectsDetail")
let frame=0,lastPage=-1,lastDetail=-1
const apply=()=>{
frame=0
const page=Math.round(root.clientWidth||0),pane=detail?Math.round(detail.clientWidth||0):0
if(page===lastPage&&pane===lastDetail)return
lastPage=page
lastDetail=pane
const wanted=projectsSizeClasses(page)
PROJECTS_SIZE_CLASSES.forEach((entry)=>root.classList.toggle(entry[0],wanted.indexOf(entry[0])>=0))
if(detail)detail.classList.toggle("is-narrow",pane>0&&pane<PROJECTS_NARROW_DETAIL)
}
const schedule=()=>{if(!frame)frame=(typeof requestAnimationFrame==="function"?requestAnimationFrame:setTimeout)(apply)}
if(typeof ResizeObserver==="function"){const observer=new ResizeObserver(schedule);observer.observe(root);if(detail)observer.observe(detail)}
else window.addEventListener("resize",schedule)
schedule()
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
document.getElementById("projectsExtActions").addEventListener("click",(event)=>{const button=event.target.closest("[data-pj-ext-action]");if(button&&!button.disabled&&typeof projectsExtensionRunAction==="function")projectsExtensionRunAction(button.dataset.pjExtAction,projectsState.current)})
document.getElementById("projectsTimerBtn").addEventListener("click",()=>{if(projectsState.current&&typeof projectsTimeToggle==="function")projectsTimeToggle(projectsState.current)})
document.getElementById("projectsTabPanel").addEventListener("click",(event)=>{const action=event.target.closest('[data-pj-act="restore-project"]');if(action&&!action.disabled)projectsHandleAction("restore-project",action)})
projectsWatchSize(root)
if(typeof projectsTabsWatch==="function")projectsTabsWatch()
if(projectsTagsReady()&&typeof LoyaTags.filterBar==="function")LoyaTags.filterBar(document.getElementById("projectsTagFilter"),"project",(filter)=>{projectsState.tagFilter=filter||{tags:[],match:"any"};projectsRenderList()})
document.getElementById("projectsTabs").addEventListener("click",(event)=>{const button=event.target.closest("[data-tab]");if(button)projectsSwitchTab(button.dataset.tab)})
document.getElementById("projectsTabsRow").addEventListener("keydown",(event)=>{
const next=projectsTabForKey(projectsState.tab,event.key)
if(!next)return
event.preventDefault()
Promise.resolve(projectsSwitchTab(next)).then(()=>{const button=typeof projectsTabsFocusTarget==="function"?projectsTabsFocusTarget(projectsState.tab):document.querySelector('#projectsTabs [data-tab="'+projectsState.tab+'"]');if(button)button.focus()})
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
if(projectsIsTab(tab))projectsState.tab=tab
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
if(typeof module!=="undefined"&&module.exports)module.exports={projectsAllTabs,projectsIsTab,PROJECTS_TABS,PROJECTS_EMPTY_TEXT,projectsState,projectsSizeClasses,projectsApplyList,projectsArchivedNoteHtml,projectsTabForKey,projectsMenuNext,projectsFocusSelector,projectsFocusPath,projectsKeepFocus,projectsErrorText,projectsListHtml,projectsListRowHtml,projectsOtherRowHtml,projectsEmptyHtml,projectsButtonHtml,LoyaProjects}
