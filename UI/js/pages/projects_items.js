const PROJECTS_ITEM_KINDS={target:{title:"Targets",single:"target",icon:"target",create:"New target"},report:{title:"Reports",single:"report",icon:"report",create:"New report"},note:{title:"Notes",single:"note",icon:"edit",create:"New note"},chain:{title:"Chains",single:"chain",icon:"chain",create:""},session:{title:"Sessions",single:"saved session",icon:"folder",create:""},evidence:{title:"Evidence",single:"evidence item",icon:"image",create:""}}
const PROJECTS_TARGET_KINDS_FALLBACK=[{id:"host",label:"Host"},{id:"organization",label:"Organization"},{id:"web_application",label:"Web application"},{id:"network",label:"Network"},{id:"custom",label:"Custom"}]
function projectsItemsFromOverview(overview){
const data=overview||{}
const links=[]
;(data.targets||[]).forEach((target)=>links.push({kind:"target",ref:String(target.target_id),label:target.name||target.target_id,state:target.state==="ok"||!target.state?"ok":"missing",extra:{}}))
;(data.reports||[]).forEach((report)=>links.push({kind:"report",ref:String(report.uid||""),label:report.title||"Untitled report",state:"ok",extra:{id:report.id,status:report.status}}))
;(data.notes||[]).filter((note)=>note.via!=="target").forEach((note)=>links.push({kind:"note",ref:String(note.id),label:note.name||"Untitled note",state:"ok",extra:{}}))
;(data.sessions||[]).filter((session)=>session.linked!==false).forEach((session)=>links.push({kind:"session",ref:String(session.id||session.ref||""),label:session.name||session.label||"Saved session",state:session.state||"ok",extra:{}}))
return links
}
function projectsItemsGroup(links){
const groups={}
PROJECTS_LINK_KINDS.forEach((kind)=>{groups[kind]=[]})
;(Array.isArray(links)?links:[]).forEach((link)=>{if(link&&groups[link.kind])groups[link.kind].push(link)})
return groups
}
function projectsItemRowHtml(link,archivedProject){
const meta=PROJECTS_ITEM_KINDS[link.kind]||{icon:"file"}
const state=String(link.state||"ok")
const canOpen=state!=="missing"
return '<div class="pj-item-row'+(state==="missing"?" pj-state-missing":state==="archived"?" pj-state-archived":"")+'">'+projectsIconHtml(meta.icon)+'<span class="pj-item-label" title="'+projectsEscape(link.label)+'">'+projectsEscape(link.label||link.ref)+'</span>'+(link.linked_by==="auto"?'<span class="pj-chip">auto</span>':link.linked_by==="ai"?'<span class="pj-chip">by AI</span>':"")+projectsStateChipHtml(state)+'<span class="pj-item-actions"><button type="button" class="pj-icon-btn" data-pj-item="open" data-kind="'+projectsEscape(link.kind)+'" data-ref="'+projectsEscape(link.ref)+'" title="Open" aria-label="'+projectsEscape("Open "+(link.label||link.ref))+'"'+(canOpen?"":" disabled")+'>'+projectsIconHtml("file")+'</button><button type="button" class="pj-icon-btn is-danger" data-pj-item="remove" data-kind="'+projectsEscape(link.kind)+'" data-ref="'+projectsEscape(link.ref)+'" title="Remove link" aria-label="'+projectsEscape("Remove the link to "+(link.label||link.ref))+'"'+(archivedProject?" disabled":"")+'>'+projectsIconHtml("close")+'</button></span></div>'
}
function projectsItemsSectionHtml(kind,links,archivedProject){
const meta=PROJECTS_ITEM_KINDS[kind]
const tools=archivedProject?"":projectsButtonHtml("link","Link existing","link",{small:true})+(meta.create?projectsButtonHtml("create",meta.create,"add",{small:true}):"")
const body=links.length?links.map((link)=>projectsItemRowHtml(link,archivedProject)).join(""):'<p class="pj-card-note">No '+projectsEscape(meta.title.toLowerCase())+' linked.</p>'
return '<section class="pj-items-section" data-kind="'+kind+'"><header class="pj-items-head"><h4 class="pj-card-title">'+projectsIconHtml(meta.icon)+'<span>'+projectsEscape(meta.title)+'</span><span class="pj-card-count">'+links.length+'</span></h4><div class="pj-card-tools">'+tools+'</div></header><div class="pj-items-body">'+body+'</div></section>'
}
function projectsItemsHtml(links,archivedProject){
const groups=projectsItemsGroup(links)
return '<div class="pj-items">'+PROJECTS_LINK_KINDS.map((kind)=>projectsItemsSectionHtml(kind,groups[kind],archivedProject)).join("")+'</div>'
}
function projectsItemsLoad(){
const project=projectsState.current
if(!project)return Promise.resolve([])
return projectsCall("links",[project.id]).catch(()=>projectsItemsFromOverview(projectsState.overview)).then((links)=>{
if(projectsState.current&&projectsState.current.id===project.id)projectsState.links=Array.isArray(links)?links:[]
return projectsState.links
})
}
function projectsItemsRefresh(){
return Promise.all([projectsItemsLoad(),projectsCall("overview",[projectsState.current.id]).then((overview)=>{projectsState.overview=overview}).catch(()=>{}),projectsRefreshListOnly()]).then(()=>{if(projectsState.tab==="items"||projectsState.tab==="overview")projectsRenderTabs()})
}
function projectsItemsReportId(link){
if(link.extra&&link.extra.id)return Promise.resolve(link.extra.id)
const known=((projectsState.overview&&projectsState.overview.reports)||[]).find((report)=>String(report.uid)===String(link.ref))
if(known)return Promise.resolve(known.id)
return bridgeCall("reports.list",[true]).then((rows)=>{const hit=(rows||[]).find((report)=>String(report.uid)===String(link.ref));return hit?hit.id:null})
}
function projectsItemsOpen(link){
const kind=link&&link.kind,ref=link&&link.ref
if(!kind||ref===undefined||ref===null||ref==="")return Promise.resolve(null)
if(link.state==="archived"&&kind==="target"&&typeof archSetIncluded==="function")archSetIncluded("targets",true)
if(kind==="target")return Promise.resolve(goToPage("targets")).then(()=>{if(typeof profilesOpenFormFor==="function")profilesOpenFormFor(String(ref))})
if(kind==="report")return projectsItemsReportId(link).then((id)=>{if(!id){projectsSay("That report is not found","error");return null}return projectsOpenReport({id})})
if(kind==="note")return Promise.resolve(goToPage("notes")).then(()=>{if(typeof notesOpen==="function")notesOpen(Number(ref))})
if(kind==="chain")return typeof loyaOpenChain==="function"?loyaOpenChain(Number(ref)||ref):Promise.resolve(goToPage("chains"))
if(kind==="session")return typeof termOpenSavedSession==="function"?Promise.resolve(termOpenSavedSession(String(ref))).then((id)=>{if(!id)projectsSay("That saved session is not found","error");return id}):Promise.resolve(null)
if(kind==="evidence"&&window.ReportEvidence&&typeof ReportEvidence.openManager==="function")return Promise.resolve(ReportEvidence.openManager())
return Promise.resolve(null)
}
function projectsItemsRemove(kind,ref){
const project=projectsState.current
if(!project)return Promise.resolve(null)
return projectsCall("unlink",[project.id,kind,ref]).then((links)=>{
if(Array.isArray(links))projectsState.links=links
projectsSay("Link removed. The "+PROJECTS_ITEM_KINDS[kind].single+" itself is not changed.")
projectsNotify("unlink",project)
return projectsItemsRefresh()
}).catch((error)=>projectsSay(projectsErrorText(error,"Could not remove the link"),"error"))
}
function projectsItemsCandidates(kind){
const project=projectsState.current||{}
const workspaces=projectsWorkspaceNames()
const sources={
target:()=>bridgeCall("profiles.list",[false]).then((rows)=>(rows||[]).map((row)=>({ref:String(row.id),label:row.name,detail:String(row.kind||"").replace(/_/g," ")}))),
report:()=>bridgeCall("reports.list",[false]).then((rows)=>(rows||[]).map((row)=>({ref:String(row.uid),label:row.title||"Untitled report",detail:[PROJECTS_REPORT_STATUS_LABELS[row.status]||row.status,row.profile_id&&String(row.profile_id)!==String(project.workspace_id)?"workspace "+(row.profile_name||workspaces[row.profile_id]||row.profile_id):""].filter(Boolean).join(", "),id:row.id}))),
note:()=>bridgeCall("notes.list",[false]).then((rows)=>(rows||[]).map((row)=>({ref:String(row.id),label:row.note_name||"Untitled note",detail:row.group_name||""}))),
chain:()=>bridgeCall("playbooks.list",[false]).then((rows)=>(rows||[]).map((row)=>({ref:String(row.id),label:row.name||"Chain",detail:row.caller?"/"+row.caller:projectsPlural(Number(row.step_count)||0,"step")}))),
session:()=>bridgeCall("terminal.sessions_state").then((state)=>((state&&state.saved)||[]).map((row)=>({ref:String(row.id),label:row.name,detail:row.cwd||""}))),
evidence:()=>bridgeCall("evidence.list",[{}]).then((rows)=>(rows||[]).map((row)=>({ref:String(row.uid||row.id),label:row.title||row.command||"Evidence",detail:[row.kind,row.target].filter(Boolean).join(", ")})))
}
const linked=new Set((projectsState.links||projectsItemsFromOverview(projectsState.overview)).filter((link)=>link.kind===kind).map((link)=>String(link.ref)))
return (sources[kind]?sources[kind]():Promise.resolve([])).then((rows)=>rows.map((row)=>Object.assign(row,{linked:linked.has(String(row.ref))})))
}
function projectsPickerRowsHtml(rows,query,picked){
const words=projectsWords(query)
const shown=rows.filter((row)=>!words.length||words.every((word)=>(row.label+" "+row.detail).toLowerCase().includes(word)))
if(!shown.length)return '<p class="pj-card-note">'+(rows.length?"Nothing matches.":"Nothing to link yet.")+'</p>'
return shown.slice(0,300).map((row)=>'<label class="pj-pick-row'+(row.linked?" is-linked":"")+'"><input type="checkbox" data-ref="'+projectsEscape(row.ref)+'"'+(row.linked?" checked disabled":picked.has(row.ref)?" checked":"")+'><span class="pj-pick-label">'+projectsEscape(row.label)+'</span><span class="pj-pick-detail">'+projectsEscape(row.linked?"linked":row.detail)+'</span></label>').join("")
}
function projectsItemsOpenPicker(kind){
const project=projectsState.current
if(!project||!PROJECTS_ITEM_KINDS[kind]||typeof LoyaProfileCard==="undefined")return null
if(project.archived){projectsSay("Restore the project to edit it","error");return null}
const meta=PROJECTS_ITEM_KINDS[kind]
const picked=new Set()
let rows=[]
const extra=kind==="report"&&projectsTargetIds().length?'<label class="pj-pick-option"><input type="checkbox" id="projectsPickTargets" checked><span>Link this project\'s targets to the report</span></label>':""
const body='<div class="pj-picker"><div class="pf-search"><i class="icon icon-search"></i><input type="text" id="projectsPickSearch" placeholder="Search..." autocomplete="off" spellcheck="false" aria-label="Search"></div><div class="pj-pick-list" id="projectsPickList" role="group" aria-label="'+projectsEscape(meta.title)+'"><p class="pj-card-note">Loading...</p></div>'+extra+'</div>'
const card=LoyaProfileCard.open({title:"Link "+meta.title.toLowerCase(),subtitle:project.name,icon:meta.icon,size:"md",className:"pj-picker-card",body,initialFocus:"#projectsPickSearch",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"link",label:"Link",kind:"primary",disabled:true}],onAction:(id)=>{if(id==="link")submit()}})
const list=card.body.querySelector("#projectsPickList"),search=card.body.querySelector("#projectsPickSearch")
const draw=()=>{list.innerHTML=projectsPickerRowsHtml(rows,search.value,picked);card.setAction("link",{disabled:!picked.size,label:picked.size?"Link "+picked.size:"Link"})}
search.addEventListener("input",draw)
list.addEventListener("change",(event)=>{const box=event.target.closest("[data-ref]");if(!box)return;if(box.checked)picked.add(box.dataset.ref);else picked.delete(box.dataset.ref);card.setAction("link",{disabled:!picked.size,label:picked.size?"Link "+picked.size:"Link"})})
projectsItemsCandidates(kind).then((list)=>{rows=list;draw()}).catch((error)=>{list.innerHTML='<p class="pj-card-note is-error">'+projectsEscape(projectsErrorText(error,"Could not load the list"))+'</p>'})
const submit=()=>{
const items=rows.filter((row)=>picked.has(row.ref)).map((row)=>({kind,ref:row.ref,label:row.label}))
if(!items.length)return
const linkTargets=kind==="report"&&!!card.body.querySelector("#projectsPickTargets:checked")
card.setBusy(true)
projectsItemsLink(items).then((done)=>{
card.setBusy(false)
if(!done)return
card.close("action")
if(linkTargets)return projectsItemsLinkTargetsToReports(rows.filter((row)=>picked.has(row.ref)))
}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not link"),"error")})
}
return card
}
function projectsItemsLink(items){
const project=projectsState.current
return projectsCall("link",[project.id,items]).catch((error)=>{
const text=String(error&&error.message||"")
if(!/^moved:/.test(text))throw error
return appConfirm(projectsErrorText(error)+" Move it to "+project.name+"?",{okLabel:"Move here"}).then((yes)=>yes?projectsCall("link",[project.id,items.map((item)=>Object.assign({},item,{move:true}))]):null)
}).then((links)=>{
if(!links)return false
if(Array.isArray(links))projectsState.links=links
projectsSay("Linked "+projectsPlural(items.length,PROJECTS_ITEM_KINDS[items[0].kind].single)+" to "+project.name)
projectsNotify("link",project)
projectsItemsRefresh()
return true
})
}
function projectsItemsLinkTargetsToReports(reports){
const project=projectsState.current
const targets=projectsTargetIds().map((targetId)=>({target_id:targetId,profile_id:project.workspace_id}))
if(!targets.length)return Promise.resolve()
return Promise.all(reports.filter((report)=>report.id).map((report)=>bridgeCall("reports.target_link",[report.id,targets]))).then(()=>projectsSay("Linked the project's targets to the report")).catch((error)=>projectsSay(projectsErrorText(error,"Could not link the targets to the report"),"error"))
}
function projectsTargetKinds(){return bridgeCall("profiles.catalog").then((catalog)=>{const kinds=(catalog&&catalog.kinds||[]).map((kind)=>({id:kind.id,label:kind.label||kind.id}));return {kinds:kinds.length?kinds:PROJECTS_TARGET_KINDS_FALLBACK,fallback:catalog&&catalog.default_kind||"host"}}).catch(()=>({kinds:PROJECTS_TARGET_KINDS_FALLBACK,fallback:"host"}))}
function projectsItemsCreate(kind){
const project=projectsState.current
if(!project||typeof LoyaProfileCard==="undefined")return null
if(project.archived){projectsSay("Restore the project to edit it","error");return null}
if(kind==="report")return projectsNewReport()
if(kind==="target")return projectsTargetKinds().then((info)=>projectsItemsCreateCard(kind,'<div class="pj-form"><label class="pj-field"><span>Name</span><input type="text" class="pf-input" id="projectsCreateName" maxlength="200" autocomplete="off" spellcheck="false"></label><label class="pj-field"><span>Kind</span><select class="pf-input" id="projectsCreateKind">'+info.kinds.map((item)=>'<option value="'+projectsEscape(item.id)+'"'+(item.id===info.fallback?" selected":"")+'>'+projectsEscape(item.label)+'</option>').join("")+'</select></label></div>'))
if(kind==="note")return projectsItemsCreateCard(kind,'<div class="pj-form"><label class="pj-field"><span>Name</span><input type="text" class="pf-input" id="projectsCreateName" maxlength="200" autocomplete="off" spellcheck="false"></label></div>')
return null
}
function projectsItemsCreateCard(kind,body){
const project=projectsState.current
const meta=PROJECTS_ITEM_KINDS[kind]
const card=LoyaProfileCard.open({title:meta.create,subtitle:"Linked to "+project.name,icon:meta.icon,size:"sm",className:"pj-create-item-card",body,initialFocus:"#projectsCreateName",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"create",label:"Create and link",kind:"primary"}],onAction:(id)=>{if(id==="create")submit()}})
const nameInput=card.body.querySelector("#projectsCreateName")
nameInput.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();submit()}})
const submit=()=>{
const name=String(nameInput.value||"").trim()
if(!name){card.setStatus("Type a name.","error");nameInput.focus();return}
card.setBusy(true)
const create=kind==="target"?bridgeCall("profiles.create",[{name,kind:card.body.querySelector("#projectsCreateKind").value,engagement_status:"not_started",document:null}]).then((view)=>({ref:String(view.id),label:view.name})):bridgeCall("notes.save",[null,name,"","<h1>"+projectsEscape(name)+"</h1>",[],""]).then((result)=>({ref:String(result&&result.id),label:name}))
create.then((item)=>projectsItemsLink([{kind,ref:item.ref,label:item.label}])).then((done)=>{card.setBusy(false);if(done)card.close("action")}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not create it"),"error")})
}
return card
}
function projectsItemsRender(panel,state){
const project=state.current
if(!project){panel.innerHTML="";return}
const host=document.createElement("div")
host.className="pj-items-host"
panel.innerHTML=""
panel.appendChild(host)
const draw=()=>projectsKeepFocus(host,()=>{host.innerHTML=projectsItemsHtml(state.links||[],!!project.archived)})
if(state.links)draw()
else{host.innerHTML='<p class="pj-card-note">Loading linked items...</p>';projectsItemsLoad().then(()=>{if(projectsState.tab==="items"&&projectsState.current===project)draw()}).catch((error)=>{host.innerHTML=projectsEmptyHtml(projectsErrorText(error,"Could not load the linked items"),[])})}
host.addEventListener("click",(event)=>{
const itemButton=event.target.closest("[data-pj-item]")
if(itemButton&&!itemButton.disabled){
const link=(state.links||[]).find((item)=>item.kind===itemButton.dataset.kind&&String(item.ref)===itemButton.dataset.ref)||{kind:itemButton.dataset.kind,ref:itemButton.dataset.ref,state:"ok"}
if(itemButton.dataset.pjItem==="open")projectsItemsOpen(link)
else projectsItemsRemove(link.kind,link.ref)
return
}
const action=event.target.closest("[data-pj-act]")
const section=event.target.closest("[data-kind]")
if(!action||!section||action.disabled)return
if(action.dataset.pjAct==="link")projectsItemsOpenPicker(section.dataset.kind)
else if(action.dataset.pjAct==="create")projectsItemsCreate(section.dataset.kind)
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_ITEM_KINDS,projectsItemsFromOverview,projectsItemsGroup,projectsItemRowHtml,projectsItemsSectionHtml,projectsItemsHtml,projectsPickerRowsHtml}
