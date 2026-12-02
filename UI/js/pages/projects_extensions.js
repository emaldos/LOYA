const projectsExtensionState={cleanup:null,tabId:"",actionsCleanup:null}
function projectsExtensionApi(){return typeof LoyaExtensions!=="undefined"&&LoyaExtensions&&typeof LoyaExtensions.list==="function"?LoyaExtensions:null}
function projectsExtensionTabs(){
const api=projectsExtensionApi()
if(!api)return []
let list=[]
try{list=api.list("projects.tabs")||[]}catch(_){list=[]}
return list.filter((spec)=>spec&&spec.id&&typeof spec.mount==="function"&&PROJECTS_TABS.indexOf(String(spec.id))<0)
}
function projectsExtensionTabId(spec){return "ext-"+String(spec.id).replace(/[^A-Za-z0-9_-]/g,"")}
function projectsTabIds(){return PROJECTS_TABS.concat(projectsExtensionTabs().map(projectsExtensionTabId))}
function projectsExtensionSpec(tabId){return projectsExtensionTabs().find((spec)=>projectsExtensionTabId(spec)===tabId)||null}
function projectsExtensionTabsHtml(){return projectsExtensionTabs().map((spec)=>'<button type="button" role="tab" class="pj-ext-tab" data-tab="'+projectsEscape(projectsExtensionTabId(spec))+'" aria-selected="false">'+projectsEscape(spec.label||spec.id)+'</button>').join("")}
function projectsExtensionSyncTabs(tabs){
if(!tabs)return
tabs.querySelectorAll(".pj-ext-tab").forEach((button)=>button.remove())
tabs.insertAdjacentHTML("beforeend",projectsExtensionTabsHtml())
}
function projectsExtensionUnmount(){
const cleanup=projectsExtensionState.cleanup
projectsExtensionState.cleanup=null
projectsExtensionState.tabId=""
if(typeof cleanup==="function")try{cleanup()}catch(_){}
}
function projectsExtensionMount(panel,tabId,project){
projectsExtensionUnmount()
const spec=projectsExtensionSpec(tabId)
panel.innerHTML=""
if(!spec||!project){panel.innerHTML=projectsEmptyHtml("This view is not available.",[]);return}
const host=document.createElement("div")
host.className="pj-ext-panel"
host.dataset.extension=String(spec.id)
panel.appendChild(host)
try{
const cleanup=spec.mount(host,Object.assign({},project))
projectsExtensionState.cleanup=typeof cleanup==="function"?cleanup:null
projectsExtensionState.tabId=tabId
}catch(error){
host.innerHTML=projectsEmptyHtml("This view failed to load.",[])
if(typeof console!=="undefined")console.warn("Project tab "+spec.id+" failed",error)
}
}
function projectsExtensionActions(){
const api=projectsExtensionApi()
if(!api)return []
let list=[]
try{list=api.list("projects.actions")||[]}catch(_){list=[]}
return list.filter((spec)=>spec&&spec.id&&(typeof spec.run==="function"||typeof spec.mount==="function"))
}
function projectsExtensionActionsRender(container,project){
if(!container)return
const cleanup=projectsExtensionState.actionsCleanup
projectsExtensionState.actionsCleanup=null
if(typeof cleanup==="function")try{cleanup()}catch(_){}
container.innerHTML=""
if(!project)return
const cleanups=[]
projectsExtensionActions().forEach((spec)=>{
if(typeof spec.mount==="function"){
const slot=document.createElement("span")
slot.className="pj-ext-slot"
slot.dataset.extension=String(spec.id)
container.appendChild(slot)
try{const done=spec.mount(slot,Object.assign({},project));if(typeof done==="function")cleanups.push(done)}catch(error){slot.remove();if(typeof console!=="undefined")console.warn("Project action "+spec.id+" failed",error)}
return
}
container.insertAdjacentHTML("beforeend",'<button type="button" class="pj-btn" data-pj-ext-action="'+projectsEscape(spec.id)+'"'+(project.archived&&!spec.allowArchived?" disabled":"")+'>'+(spec.icon?projectsIconHtml(spec.icon):"")+'<span>'+projectsEscape(spec.label||spec.id)+'</span></button>')
})
projectsExtensionState.actionsCleanup=()=>cleanups.forEach((done)=>{try{done()}catch(_){}})
}
function projectsExtensionRunAction(id,project){
const api=projectsExtensionApi()
if(!api||!project)return null
return api.run("projects.actions",id,Object.assign({},project))
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsExtensionState,projectsExtensionTabs,projectsExtensionTabId,projectsTabIds,projectsExtensionSpec,projectsExtensionTabsHtml,projectsExtensionMount,projectsExtensionUnmount,projectsExtensionActions,projectsExtensionActionsRender,projectsExtensionRunAction}
