let tgtState={tab:"profiles",dataArea:"loot",profiles:[],catalog:null,workspaces:[],workspaceName:"Default",search:"",filters:{liveOnly:false,engagement:""},selected:new Set(),loading:false,loadError:"",loaded:false,pages:{targets:0,loot:0},sizes:{targets:20,loot:20}}
Object.defineProperty(tgtState,"targets",{get(){return tgtState.profiles},set(list){tgtState.profiles=Array.isArray(list)?list:[]}})
Object.defineProperty(tgtState,"profileName",{get(){return tgtState.workspaceName}})
function tgtEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function tgtStripBraces(key){
key=(key||"").trim()
if(key.length>=2&&key.startsWith("{")&&key.endsWith("}"))key=key.slice(1,-1).trim()
return key
}
function tgtErr(err,fallback){return err&&err.message?err.message:fallback}
const TGT_EYE_SVG='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>'
const TGT_TABS=["profiles","elements"]
const TGT_WORKSPACE_PANEL="workspace"
const TGT_TAB_ALIASES={targets:{tab:"profiles",area:""},loot:{tab:TGT_WORKSPACE_PANEL,area:"loot"},data:{tab:TGT_WORKSPACE_PANEL,area:""},workspace:{tab:TGT_WORKSPACE_PANEL,area:""}}
function tgtNormalizeTab(tab){
const alias=TGT_TAB_ALIASES[tab]
if(alias)return {tab:alias.tab,area:alias.area}
return {tab:TGT_TABS.includes(tab)?tab:"profiles",area:""}
}
function tgtShownTab(tab){return tab===TGT_WORKSPACE_PANEL?"profiles":tab}
function tgtCountLabel(shown,total,noun){
if(shown===total)return total+" "+noun+(total===1?"":"s")
return shown+" of "+total
}
function tgtPageOf(list,matches,size){
const index=list.findIndex(matches)
return index<0?-1:Math.floor(index/Math.max(1,size))
}
const TGT_ENGAGEMENT_STATUSES=[{value:"not_started",label:"Not Started"},{value:"in_progress",label:"In Progress"},{value:"compromised",label:"Compromised"},{value:"reported",label:"Reported"}]
function tgtEngagementOptionsHtml(current){
return TGT_ENGAGEMENT_STATUSES.map((status)=>`<option value="${status.value}"${status.value===current?" selected":""}>${status.label}</option>`).join("")
}
function tgtSwitchTab(tab){
const target=tgtNormalizeTab(tab)
if(target.tab!=="profiles"&&typeof profilesFormIsOpen==="function"&&profilesFormIsOpen()&&typeof pfFormLeave==="function")return pfFormLeave().then((left)=>{if(left)tgtSwitchTab(tab)})
tgtState.tab=target.tab
const shown=tgtShownTab(target.tab)
document.querySelectorAll(".tgt-tab").forEach((button)=>{const on=button.dataset.tab===shown;button.classList.toggle("active",on);button.setAttribute("aria-selected",on?"true":"false")})
document.querySelectorAll(".tgt-panel").forEach((panel)=>panel.classList.toggle("active",panel.dataset.tabPanel===target.tab))
tgtCloseMenus()
if(target.tab===TGT_WORKSPACE_PANEL&&typeof tgtDataShow==="function")tgtDataShow(target.area||tgtState.dataArea)
}
function tgtCloseMenus(){
if(typeof profilesCloseImportMenu==="function")profilesCloseImportMenu()
if(typeof elementsTabCloseToolsMenu==="function")elementsTabCloseToolsMenu()
}
function tgtOpenTargetForm(target,options){
const targetId=target&&typeof target==="object"?target.id:target
if(typeof profilesOpenForm!=="function"){showToast("The profile form is not available yet","error");return null}
if(tgtState.tab!=="profiles")tgtSwitchTab("profiles")
return profilesOpenForm(targetId?String(targetId):"",options||{})
}
function tgtRefreshTargets(){return profilesRefresh()}
function tgtShowTarget(targetId){return profilesShowTarget(targetId)}
function tgtShowTargetNamed(name){
const wanted=String(name||"").trim().toLowerCase()
const hit=wanted&&tgtState.profiles.find((profile)=>(profile.name||"").trim().toLowerCase()===wanted)
return !!hit&&profilesShowTarget(hit.id)
}
function tgtRevealTarget(targetId){
tgtSwitchTab("profiles")
return profilesRefresh().then(()=>profilesShowTarget(targetId))
}
function tgtRefreshKeys(){return Promise.resolve(typeof elementsTabRefresh==="function"?elementsTabRefresh():null)}
function tgtShowKey(name){return typeof elementsTabShowKey==="function"&&!!elementsTabShowKey(name)}
function tgtRefreshAll(){return Promise.all([profilesRefresh(),tgtRefreshKeys()])}
function tgtKeysChanged(kind){
document.dispatchEvent(new CustomEvent("loya:target-keys-changed",{detail:{kind}}))
return tgtRefreshAll()
}
const TGT_PAGERS={targets:{host:"tgtPager",body:"tgtTableBody",render:()=>profilesRender(),bar:null},loot:{host:"lootPager",body:"lootTableBody",render:()=>tgtLootRender(),bar:null}}
function tgtGoToTablePage(tab,page){
const spec=TGT_PAGERS[tab]
tgtState.pages[tab]=page
spec.render()
const body=document.getElementById(spec.body)
const scroller=body&&body.closest(".data-scroll")
if(scroller)scroller.scrollTop=0
}
const tgtSizeRequests={}
function tgtSetPageSize(tab,size){
const request=tgtSizeRequests[tab]={size}
const before=tgtState.sizes[tab]
const apply=(value)=>{tgtState.sizes[tab]=value;tgtGoToTablePage(tab,0)}
const restore=(value)=>{if(tgtSizeRequests[tab]===request)apply(value)}
apply(size)
return bridgeCall("targets.set_page_size",[tab,size]).then(()=>{
const newest=tgtSizeRequests[tab]
if(newest!==request)return bridgeCall("targets.set_page_size",[tab,newest.size])
}).catch((err)=>{
showToast(err&&err.message?err.message:"Could not save the setting","error")
return bridgeCall("targets.get_page_sizes").then((sizes)=>restore((sizes&&sizes[tab])||before),()=>restore(before))
})
}
function tgtPageRows(tab,list,label){
const spec=TGT_PAGERS[tab]
const view=LoyaPager.slice(list,tgtState.pages[tab],tgtState.sizes[tab])
tgtState.pages[tab]=view.page
const host=document.getElementById(spec.host)
if(host&&(!spec.bar||spec.bar.element!==host))spec.bar=LoyaPager.create(host,{size:tgtState.sizes[tab],onPage:(page)=>tgtGoToTablePage(tab,page),onSize:(size)=>tgtSetPageSize(tab,size)})
if(spec.bar)spec.bar.update({page:view.page,pages:view.pages,label,size:tgtState.sizes[tab]})
return view.rows
}
function tgtResetPages(){Object.keys(tgtState.pages).forEach((tab)=>{tgtState.pages[tab]=0})}
function tgtLoadPageSizes(){
return bridgeCall("targets.get_page_sizes").then((sizes)=>{
Object.keys(tgtState.sizes).forEach((tab)=>{const size=parseInt(sizes&&sizes[tab],10);if(LoyaPager.DEFAULT_SIZES.includes(size))tgtState.sizes[tab]=size})
}).catch(()=>{})
}
function tgtFindRow(tab,rowId){
const body=document.getElementById(TGT_PAGERS[tab].body)
return body?Array.from(body.children).find((row)=>row.dataset.rowId===String(rowId))||null:null
}
function tgtShowInTable(tab,list,matches,rowId){
const page=tgtPageOf(list,matches,tgtState.sizes[tab])
if(page<0)return false
if(page!==tgtState.pages[tab])tgtGoToTablePage(tab,page)
const row=tgtFindRow(tab,rowId)
if(!row)return false
row.scrollIntoView({block:"nearest"})
row.classList.add("is-found")
setTimeout(()=>row.classList.remove("is-found"),1600)
return true
}
function tgtEmptyHtml(icon,title,sub,buttonLabel,action){
return `${typeof EmptyState!=="undefined"?EmptyState.artForIcon(icon):""}<i class="icon ${icon} tgt-empty-icon"></i><div class="tgt-empty-title">${title}</div><div class="tgt-empty-sub">${sub}</div>${buttonLabel?`<button type="button" class="tgt-new-btn" data-empty-act="${action}">${action==="add"?'<i class="icon icon-add"></i>':""}<span>${buttonLabel}</span></button>`:""}`
}
function tgtSyncSearchClear(inputId){
const input=document.getElementById(inputId)
const button=document.querySelector(`.tgt-search-clear[data-clear="${inputId}"]`)
if(input&&button)button.classList.toggle("hidden",!input.value)
}
function tgtSetChip(chipId,on){
const chip=document.getElementById(chipId)
if(!chip)return
chip.classList.toggle("active",on)
chip.setAttribute("aria-pressed",on?"true":"false")
}
function tgtSyncWorkspaceLabel(){
return bridgeCall("targets.list_workspaces").then((workspaces)=>{
tgtState.workspaces=workspaces||[]
const active=tgtState.workspaces.find((workspace)=>workspace.active)
tgtState.workspaceName=active?active.name:"Default"
const label=document.getElementById("tgtWorkspaceBtnLabel")
if(label)label.textContent=tgtState.workspaceName
}).catch(()=>{})
}
function tgtWorkspaceChanged(){
tgtSyncWorkspaceLabel()
tgtResetPages()
tgtState.selected.clear()
document.dispatchEvent(new CustomEvent("loya:target-keys-changed",{detail:{kind:"profile"}}))
return tgtRefreshAll().then(()=>{if(tgtState.tab===TGT_WORKSPACE_PANEL&&typeof tgtDataRefresh==="function")return tgtDataRefresh()})
}
function tgtWorkspaceRowHtml(workspace){
const id=tgtEscapeHtml(workspace.id)
const archiveButton=workspace.id!=="default"&&!workspace.active?`<button type="button" class="tgt-profile-delete" data-arch-workspace="${id}" data-archived="${workspace.archived?"1":""}" aria-label="${workspace.archived?"Unarchive workspace":"Archive workspace"}"><i class="icon icon-${workspace.archived?"restore":"archive"}"></i></button>`:""
const deleteButton=workspace.id!=="default"?`<button type="button" class="tgt-profile-delete" data-delete-workspace="${id}" aria-label="Delete workspace"><i class="icon icon-close"></i></button>`:""
return `<div class="tgt-profile-row${workspace.archived?" tgt-profile-archived":""}"><button type="button" class="tgt-profile-apply${workspace.active?" active":""}" data-id="${id}"${workspace.archived?" disabled":""}><i class="icon icon-folder"></i><span>${tgtEscapeHtml(workspace.name)}</span>${workspace.active?'<span class="tgt-profile-active-tag">Active</span>':""}${archChipHtml(workspace)}</button>${archiveButton}${deleteButton}</div>`
}
function tgtOpenWorkspacesMenu(){
bridgeCall("targets.list_workspaces",[true]).then((workspaces)=>{
const pop=document.createElement("div")
pop.className="tgt-popover glass-panel"
pop.setAttribute("role","dialog")
pop.innerHTML=`<div class="tgt-popover-title">Workspaces</div><div class="tgt-hint">A workspace holds its own profiles, elements and loot.</div><div class="tgt-popover-values">${(workspaces||[]).map(tgtWorkspaceRowHtml).join("")}</div><div class="tgt-popover-field"><label for="tgtNewWorkspaceInput">New workspace name</label><input type="text" id="tgtNewWorkspaceInput" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-error hidden" id="tgtWorkspaceError"></div><div class="tgt-popover-actions"><button type="button" id="tgtWorkspaceCloseBtn">Close</button><button type="button" class="tgt-popover-confirm" id="tgtWorkspaceCreateBtn">Create workspace</button></div>`
openModal(pop)
if(typeof backgroundScopeDecorateWorkspaces==="function")backgroundScopeDecorateWorkspaces(pop)
pop.querySelectorAll(".tgt-profile-apply").forEach((button)=>button.addEventListener("click",()=>{
if(button.classList.contains("active")){closeModal();return}
bridgeCall("targets.switch_workspace",[button.dataset.id]).then(()=>{closeModal();return tgtWorkspaceChanged()}).catch((err)=>showToast(tgtErr(err,"Switch failed"),"error"))
}))
pop.querySelectorAll("[data-arch-workspace]").forEach((button)=>button.addEventListener("click",(event)=>{
event.stopPropagation()
const item={id:button.dataset.archWorkspace,title:"workspace",archived:!!button.dataset.archived}
;(item.archived?archUnarchive("profiles",[item]):archArchive("profiles",[item])).then((result)=>{if(result){closeModal();tgtOpenWorkspacesMenu()}})
}))
pop.querySelectorAll("[data-delete-workspace]").forEach((button)=>button.addEventListener("click",(event)=>{
event.stopPropagation()
appConfirm("Delete this workspace? Its profiles and element values cannot be recovered.",{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return
bridgeCall("targets.delete_workspace",[button.dataset.deleteWorkspace]).then(()=>{tgtWorkspaceChanged();tgtOpenWorkspacesMenu()}).catch((err)=>showToast(tgtErr(err,"Delete failed"),"error"))
})
}))
const input=pop.querySelector("#tgtNewWorkspaceInput")
const errorLine=pop.querySelector("#tgtWorkspaceError")
const create=()=>{
const name=input.value.trim()
errorLine.classList.add("hidden")
if(!name){errorLine.textContent="Workspace name is required.";errorLine.classList.remove("hidden");input.focus();return}
bridgeCall("targets.create_workspace",[name]).then(()=>{closeModal();tgtOpenWorkspacesMenu()}).catch((err)=>{errorLine.textContent=tgtErr(err,"Create failed");errorLine.classList.remove("hidden")})
}
pop.querySelector("#tgtWorkspaceCloseBtn").addEventListener("click",()=>closeModal())
pop.querySelector("#tgtWorkspaceCreateBtn").addEventListener("click",create)
input.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();create()}})
}).catch((err)=>showToast(tgtErr(err,"Could not list the workspaces"),"error"))
}
function tgtUpgradeNoticeHtml(notice){
const names=((notice&&notice.workspaces)||[]).map((workspace)=>workspace.name).filter(Boolean)
const where=names.length>1?" in "+names.length+" workspaces ("+names.slice(0,4).join(", ")+(names.length>4?" and more":"")+")":""
return `<i class="icon icon-info tgt-upgrade-icon" aria-hidden="true"></i><div class="tgt-upgrade-text"><div class="tgt-upgrade-title">Your targets are profiles now</div><ul class="tgt-upgrade-list"><li>Each target became a profile on the Profiles tab${tgtEscapeHtml(where)}. Every value was kept, and a copy from before 3.0.0 was saved first.</li><li>Set Elements is now the Elements tab. Loot, Reuse, OSINT and Graph are views inside each profile, and Workspace data on the Profiles tab shows them across every profile.</li><li>Target profiles are called workspaces now. Switch them with the Workspace button.</li><li>To go back, open Elements, then Tools, then Restore targets from before 3.0.0. It shows what changes before anything is replaced, one profile or all.</li></ul></div><div class="tgt-upgrade-actions">${notice&&notice.active_has_backup?'<button type="button" class="tgt-merge-btn" data-upgrade="restore"><i class="icon icon-restore"></i><span>Review the restore</span></button>':""}<button type="button" class="tgt-new-btn" data-upgrade="dismiss"><span>Got it</span></button></div>`
}
function tgtShowUpgradeNotice(){
if(typeof bridgeCall!=="function")return Promise.resolve(false)
return bridgeCall("profiles.upgrade_notice").then((notice)=>{
const page=document.querySelector(".tgt-page")
if(!notice||!notice.show||!page||page.querySelector(".tgt-upgrade"))return false
const box=document.createElement("section")
box.className="tgt-upgrade glass-panel"
box.setAttribute("aria-label","What changed in 3.0.0")
box.innerHTML=tgtUpgradeNoticeHtml(notice)
const head=page.querySelector(".tgt-head")
page.insertBefore(box,head?head.nextSibling:page.firstChild)
box.addEventListener("click",(event)=>{
const button=event.target.closest("[data-upgrade]")
if(!button)return
if(button.dataset.upgrade==="restore"){Promise.resolve(tgtSwitchTab("elements")).then(()=>{if(typeof elementsTabRestoreBackup==="function")elementsTabRestoreBackup()});return}
tgtDismissUpgradeNotice(box)
})
return true
}).catch(()=>false)
}
function tgtDismissUpgradeNotice(box){if(box)box.remove();return bridgeCall("profiles.dismiss_upgrade_notice").catch(()=>false)}
function initTargets(){
return fetch("../pages/targets.html").then((response)=>response.text()).then((html)=>{
document.querySelector('.page[data-page="targets"]').innerHTML=html
document.querySelectorAll(".tgt-tab").forEach((button)=>button.addEventListener("click",()=>tgtSwitchTab(button.dataset.tab)))
document.getElementById("tgtWorkspaceBtn").addEventListener("click",tgtOpenWorkspacesMenu)
const workspaceData=document.getElementById("tgtWorkspaceDataBtn")
if(workspaceData)workspaceData.addEventListener("click",()=>tgtSwitchTab(TGT_WORKSPACE_PANEL))
const dataBack=document.getElementById("pfDataBackBtn")
if(dataBack)dataBack.addEventListener("click",()=>tgtSwitchTab("profiles"))
tgtImpBindPageDrop(document.querySelector(".tgt-page"))
profilesInitList()
if(typeof elementsTabInit==="function")elementsTabInit(document.getElementById("elementsTabPanel"),document.getElementById("elementsTabToolbar"))
if(typeof tgtDataInit==="function")tgtDataInit(document.getElementById("pfDataNav"),document.getElementById("pfDataBody"))
tgtSyncWorkspaceLabel()
return tgtLoadPageSizes().then(()=>tgtRefreshAll()).then(()=>{tgtShowUpgradeNotice()})
}).catch((err)=>console.error("targets init failed",err))
}
if(typeof document!=="undefined")document.addEventListener("loya:page-shown",(event)=>{
const detail=event.detail||{}
if(detail.page!=="targets"){tgtCloseMenus();return}
if(detail.first)return
tgtSyncWorkspaceLabel()
tgtRefreshAll().then(()=>{if(tgtState.tab===TGT_WORKSPACE_PANEL&&typeof tgtDataRefresh==="function")return tgtDataRefresh()}).catch((err)=>console.error("targets refresh failed",err))
})
if(typeof module!=="undefined"&&module.exports)module.exports={TGT_TABS,TGT_WORKSPACE_PANEL,tgtShownTab,tgtUpgradeNoticeHtml,tgtShowUpgradeNotice,tgtNormalizeTab,tgtCountLabel,tgtPageOf,tgtEngagementOptionsHtml,TGT_ENGAGEMENT_STATUSES}
