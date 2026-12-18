const AdChecklistCore=(()=>{
const PHASES=[["pre_engagement","Pre engagement"],["recon","Recon"],["scanning","Scanning"],["exploitation","Exploitation"],["post_exploitation","Post exploitation"],["reporting","Reporting"],["clean_up","Clean up"]]
const TAB_ID="adchecklist"
const TEMPLATE_UID="builtin:ad"
function esc(value){return String(value==null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function plural(count,word){return count+" "+word+(count===1?"":"s")}
function icon(name){return '<i class="icon icon-'+esc(String(name||"").replace(/[^a-z0-9-]/gi,""))+'" aria-hidden="true"></i>'}
function button(action,label,iconName,data,title){return '<button type="button" class="pj-btn pj-btn-small adc-link" data-adc-act="'+esc(action)+'"'+Object.keys(data||{}).map((key)=>" data-"+key+'="'+esc(data[key])+'"').join("")+(title?' title="'+esc(title)+'"':"")+'>'+(iconName?icon(iconName):"")+'<span>'+esc(label)+'</span></button>'}
function groups(tasks){
const known=PHASES.map((phase)=>({phase:phase[0],label:phase[1],tasks:[]}))
const index={}
known.forEach((group)=>{index[group.phase]=group})
;(Array.isArray(tasks)?tasks:[]).forEach((task)=>{
const phase=String(task&&task.phase||"")
if(!index[phase]){index[phase]={phase,label:phase?phase.replace(/_/g," "):"Other",tasks:[]};known.push(index[phase])}
index[phase].tasks.push(task)
})
return known.filter((group)=>group.tasks.length)
}
function summary(view){
const tasks=(view&&view.tasks)||[]
const auto=Number(view&&view.auto)||0
return (Number(view&&view.done)||0)+" of "+plural(tasks.length,"step")+" done"+(auto?", "+auto+" ticked by imports":"")
}
function linksHtml(task,archived){
const parts=[]
;(task.builder||[]).forEach((tool)=>parts.push(button("builder",tool,"wrench",{tool},"Open the command builder with "+tool)))
;(task.intel||[]).forEach((name)=>parts.push(button("intel",name,"search",{query:name},"Open "+name+" in the Library tools index")))
;(task.chains||[]).forEach((chain)=>parts.push(button("chain",chain.caller?"/"+chain.caller:chain.name,"chain",{chain:chain.id},(chain.linked?"Linked chain: ":"Chain: ")+chain.name)))
if(!(task.chains||[]).length&&(task.chain_words||[]).length&&!archived)parts.push(button("pack","Chain pack","chain",{},"Import a chain pack with a chain for this step"))
return parts.length?'<div class="adc-links">'+parts.join("")+'</div>':""
}
function proofHtml(task,archived){
if(!task.proof||!task.proof.text)return ""
const auto=task.tick==="auto"&&task.done
const dismissed=task.tick==="dismissed"
const head=auto?"Ticked by an import":dismissed?"You unticked this, imports leave it alone":"Proof from an import"
const tools=archived?"":auto?button("untick","Untick","close",{key:task.key},"Untick this step; later imports leave it alone"):dismissed?button("allow","Let imports tick it","refresh",{key:task.key},"Let this and later imports tick this step again"):""
return '<div class="adc-proof'+(auto?" is-auto":"")+(dismissed?" is-dismissed":"")+'"><span class="adc-proof-head">'+icon(auto?"check":"info")+esc(head)+'</span><span class="adc-proof-text">'+esc(task.proof.text)+'</span>'+tools+'</div>'
}
function rowHtml(task,archived){
return '<div class="adc-task'+(task.done?" is-done":"")+'" data-adc-key="'+esc(task.key)+'"><label class="adc-task-line"><input type="checkbox" data-adc-task="'+esc(task.id)+'"'+(task.done?" checked":"")+(archived?" disabled":"")+'><span class="adc-task-title">'+esc(task.title)+'</span>'+(task.tick==="auto"&&task.done?'<span class="pj-chip pj-chip-accent">auto</span>':"")+(task.provable&&!task.proof?'<span class="pj-chip" title="An import into a linked target can tick this step">import ticks it</span>':"")+'</label>'+proofHtml(task,archived)+linksHtml(task,archived)+'</div>'
}
function viewHtml(view){
if(!view||!view.applied)return '<div class="pj-empty-box"><p>This project has no Active Directory checklist yet. Add it, then its steps link to the tools and chains for each step, and imports tick the steps they prove.</p>'+(view&&view.archived?"":'<div class="pj-empty-actions">'+button("apply","Add the AD checklist","checklist",{})+'</div>')+'</div>'
const archived=!!view.archived
const note=view.linked_targets?"":'<p class="pj-card-note">No target is linked to this project, so imports into any target of its workspace count as proof.</p>'
const body=groups(view.tasks).map((group)=>'<section class="adc-phase" data-phase="'+esc(group.phase)+'"><h4 class="adc-phase-title">'+esc(group.label)+'<span class="pj-card-count">'+esc(group.tasks.filter((task)=>task.done).length+" of "+group.tasks.length)+'</span></h4>'+group.tasks.map((task)=>rowHtml(task,archived)).join("")+'</section>').join("")
return '<div class="adc"><header class="adc-head"><p class="adc-summary">'+esc(summary(view))+'</p>'+(archived?"":button("refresh","Check imports","refresh",{},"Look for imports that prove a step"))+'</header>'+note+body+'</div>'
}
function toastText(result){
const projects=(result&&result.projects)||[]
const count=Number(result&&result.ticked)||0
if(!count)return ""
return "AD checklist: "+plural(count,"step")+" ticked by this import"+(projects.length===1?" in "+projects[0].project_name:" in "+plural(projects.length,"project"))
}
return {PHASES,TAB_ID,TEMPLATE_UID,esc,plural,groups,summary,linksHtml,proofHtml,rowHtml,viewHtml,toastText}
})()
const adChecklistState={host:null,project:null,view:null,busy:false,started:false}
function adChecklistCall(method,args){return bridgeCall("adChecklist."+method,args||[])}
function adChecklistToast(message,type,options){if(typeof showToast==="function"&&message)showToast(message,type,undefined,options)}
function adChecklistError(error,fallback){return error&&error.message?String(error.message):fallback}
function adChecklistDraw(){
const host=adChecklistState.host
if(!host||!host.isConnected)return
host.innerHTML=AdChecklistCore.viewHtml(adChecklistState.view)
}
function adChecklistShow(view){
adChecklistState.view=view
adChecklistDraw()
return view
}
function adChecklistLoad(method){
const host=adChecklistState.host,project=adChecklistState.project
if(!host||!project)return Promise.resolve(null)
return adChecklistCall(method||"sync",[project.id]).then((view)=>{
if(adChecklistState.host!==host)return null
if(view&&view.ticked&&view.ticked.length)adChecklistToast("AD checklist: "+AdChecklistCore.plural(view.ticked.length,"step")+" ticked by imports","success")
return adChecklistShow(view)
}).catch((error)=>{if(adChecklistState.host===host)host.innerHTML='<div class="pj-empty-box"><p>'+AdChecklistCore.esc(adChecklistError(error,"Could not load the AD checklist"))+'</p></div>'})
}
function adChecklistRun(work){
if(adChecklistState.busy)return Promise.resolve(null)
adChecklistState.busy=true
return Promise.resolve().then(work).catch((error)=>adChecklistToast(adChecklistError(error,"Could not change the checklist"),"error")).then((result)=>{adChecklistState.busy=false;return result})
}
function adChecklistOpenPack(){return Promise.resolve(typeof goToPage==="function"?goToPage("chains"):null).then(()=>typeof cpkImport==="function"?cpkImport():null)}
function adChecklistAction(action,element){
const project=adChecklistState.project
if(!project)return null
if(action==="builder")return typeof LoyaCommandBuilder!=="undefined"?LoyaCommandBuilder.open(element.dataset.tool):null
if(action==="intel")return typeof intelOpen==="function"?intelOpen("tools",{view:"tools_index",query:element.dataset.query}):null
if(action==="chain")return typeof loyaOpenChain==="function"?loyaOpenChain(Number(element.dataset.chain)):null
if(action==="pack")return adChecklistOpenPack()
if(action==="apply")return typeof projectsTemplatesOpen==="function"?Promise.resolve(projectsTemplatesOpen(project,AdChecklistCore.TEMPLATE_UID)).then(()=>adChecklistLoad("sync")):null
if(action==="refresh")return adChecklistRun(()=>adChecklistLoad("sync"))
if(action==="untick")return adChecklistRun(()=>adChecklistCall("untick",[project.id,element.dataset.key]).then(adChecklistShow))
if(action==="allow")return adChecklistRun(()=>adChecklistCall("allow_auto",[project.id,element.dataset.key]).then(adChecklistShow))
return null
}
function adChecklistToggle(box){
const project=adChecklistState.project
if(!project||!box)return Promise.resolve(null)
box.disabled=true
return adChecklistRun(()=>bridgeCall("projects.task_update",[Number(box.dataset.adcTask),{done:!!box.checked}]).then(()=>adChecklistLoad("state")).catch((error)=>{box.checked=!box.checked;box.disabled=false;throw error}))
}
function adChecklistMount(container,project){
adChecklistState.host=container
adChecklistState.project=project||null
adChecklistState.view=null
container.classList.add("adc-host")
container.innerHTML='<p class="pj-card-note">Loading the AD checklist...</p>'
const onClick=(event)=>{const target=event.target.closest("[data-adc-act]");if(target&&!target.disabled)adChecklistAction(target.dataset.adcAct,target)}
const onChange=(event)=>{const box=event.target.closest("[data-adc-task]");if(box)adChecklistToggle(box)}
container.addEventListener("click",onClick)
container.addEventListener("change",onChange)
adChecklistLoad("sync")
return ()=>{
container.removeEventListener("click",onClick)
container.removeEventListener("change",onChange)
if(adChecklistState.host===container){adChecklistState.host=null;adChecklistState.project=null;adChecklistState.view=null}
}
}
function adChecklistOpenProject(projectId){
return Promise.resolve(typeof goToPage==="function"?goToPage("projects"):null).then(()=>typeof projectsSelect==="function"?projectsSelect(projectId,"ext-"+AdChecklistCore.TAB_ID):null)
}
function adChecklistOnImport(event){
if(!event||!event.detail||event.detail.kind!=="import"||typeof bridgeCall!=="function")return Promise.resolve(null)
return adChecklistCall("sync_workspace",[""]).then((result)=>{
const text=AdChecklistCore.toastText(result)
if(!text)return result
const first=result.projects[0]
adChecklistToast(text,"success",{action:{label:"Open checklist",onClick:()=>adChecklistOpenProject(first.project_id)}})
if(adChecklistState.host&&adChecklistState.project&&result.projects.some((item)=>item.project_id===adChecklistState.project.id))adChecklistLoad("state")
return result
}).catch(()=>null)
}
function adChecklistRegister(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("projects.tabs",{id:AdChecklistCore.TAB_ID,label:"AD checklist",icon:"checklist",order:35,mount:adChecklistMount})
return true
}
function adChecklistStart(){
if(adChecklistState.started)return
adChecklistState.started=true
adChecklistRegister()
document.addEventListener("loya:target-keys-changed",adChecklistOnImport)
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&typeof document.addEventListener==="function"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",adChecklistStart)
else adChecklistStart()
}
if(typeof module!=="undefined"&&module.exports)module.exports={AdChecklistCore,adChecklistState,adChecklistMount,adChecklistAction,adChecklistOnImport,adChecklistRegister,adChecklistToggle}
