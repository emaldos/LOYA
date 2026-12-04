const PROJECTS_IMPORT_STATUS_LABELS={found:"Found",found_by_name:"Found by name",bundle:"Import from bundle",missing:"Missing, dropped"}
function projectsExportOptions(bundle,parts,pin){
const on=!!bundle
return {bundle:{reports:on&&!!(parts&&parts.reports),profiles:on&&!!(parts&&parts.profiles),notes:on&&!!(parts&&parts.notes)},pin:String(pin||"")}
}
function projectsExportBodyHtml(project,encrypted){
const choice=(value,title,text,checked)=>'<label class="pj-io-choice"><input type="radio" name="projectsExportMode" value="'+value+'"'+(checked?" checked":"")+'><span><b>'+projectsEscape(title)+'</b><small>'+projectsEscape(text)+'</small></span></label>'
const part=(id,label,checked)=>'<label class="pj-pick-option"><input type="checkbox" id="'+id+'"'+(checked?" checked":"")+' disabled><span>'+projectsEscape(label)+'</span></label>'
return '<div class="pj-io"><p class="pj-card-note">Exports '+projectsEscape(project.name)+' as a .loyaproject file: fields, contacts, tasks, timeline and the list of linked items.</p><div class="pj-io-group" role="radiogroup" aria-label="What to export">'+choice("links","Links only","Another install re-links items it already has, by id or by name.",true)+choice("bundle","With a bundle of linked items","Copies the chosen items into the file so they can be imported too.",false)+'</div><div class="pj-io-parts" id="projectsExportParts">'+part("projectsExportReports","Reports (with their own masking options)",true)+part("projectsExportProfiles","Profiles (no secret values)",true)+part("projectsExportNotes","Notes",false)+'</div><p class="pj-card-note">Loot, secret element values, chains, sessions and terminal output are never bundled.</p><label class="pj-field'+(encrypted?"":" hidden")+'" id="projectsExportPinRow"><span class="pj-field-label">Password</span><input type="password" class="pf-input" id="projectsExportPin" autocomplete="off"><small class="pj-card-note">Encryption at rest is on, so a plain file needs your password.</small></label></div>'
}
function projectsTransferOpenExport(project){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return bridgeCall("security.status").then((status)=>!!(status&&status.enc_enabled),()=>false).then((encrypted)=>{
const card=LoyaProfileCard.open({title:"Export project",subtitle:project.name,icon:"upload",size:"md",className:"pj-io-card",body:projectsExportBodyHtml(project,encrypted),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"export",label:"Export",kind:"primary"}],onAction:(id)=>{if(id==="export")run()}})
const root=card.body
const mode=()=>{const picked=root.querySelector('input[name="projectsExportMode"]:checked');return picked?picked.value:"links"}
root.querySelectorAll('input[name="projectsExportMode"]').forEach((radio)=>radio.addEventListener("change",()=>{root.querySelectorAll("#projectsExportParts input").forEach((box)=>{box.disabled=mode()!=="bundle"})}))
const run=()=>{
const pin=encrypted?root.querySelector("#projectsExportPin").value:""
if(encrypted&&!pin){card.setStatus("Type your password to write the file.","error");root.querySelector("#projectsExportPin").focus();return}
const checked=(id)=>!!root.querySelector("#"+id+":checked")
card.setBusy(true)
projectsCall("export_file",[project.id,projectsExportOptions(mode()==="bundle",{reports:checked("projectsExportReports"),profiles:checked("projectsExportProfiles"),notes:checked("projectsExportNotes")},pin)]).then((result)=>{
card.setBusy(false)
if(!result)return
card.close("action")
projectsSay("Exported "+project.name+" to "+result.path)
}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Export failed"),"error")})
}
return card
})
}
function projectsImportStatus(link){const raw=String(link&&(link.status||link.match_state||link.resolution)||"missing");return PROJECTS_IMPORT_STATUS_LABELS[raw]?raw:"missing"}
function projectsImportName(preview){const data=preview||{},project=data.project||{};return String(project.final_name||data.name||project.name||"Imported project")}
function projectsImportClash(preview){const data=preview||{};return !!(data.clash||(data.project&&data.project.clash))}
function projectsImportSummary(preview){
const counts={found:0,found_by_name:0,bundle:0,missing:0}
;((preview&&preview.links)||[]).forEach((link)=>{counts[projectsImportStatus(link)]++})
return counts
}
function projectsImportSummaryText(counts){
const parts=Object.keys(PROJECTS_IMPORT_STATUS_LABELS).filter((key)=>counts[key]).map((key)=>counts[key]+" "+PROJECTS_IMPORT_STATUS_LABELS[key].toLowerCase())
return parts.length?parts.join(", "):"No linked items"
}
function projectsImportPreviewHtml(preview){
const data=preview||{}
const name=projectsImportName(data)
const clash=projectsImportClash(data)?'<p class="pj-card-note">A project with that name exists here, so it is imported as '+projectsEscape(name)+'.</p>':""
const links=(data.links||[]).map((link)=>{const status=projectsImportStatus(link);const meta=PROJECTS_ITEM_KINDS[link.kind]||{icon:"file"};return '<div class="pj-item-row'+(status==="missing"?" pj-state-missing":"")+'">'+projectsIconHtml(meta.icon)+'<span class="pj-item-label">'+projectsEscape(link.label||link.ref||"")+'</span><span class="pj-chip pj-import-'+status+'">'+projectsEscape(PROJECTS_IMPORT_STATUS_LABELS[status])+'</span></div>'}).join("")
return '<div class="pj-io"><div class="pj-io-head">'+projectsIconHtml("briefcase")+'<b>'+projectsEscape(name)+'</b></div>'+clash+'<p class="pj-card-note">Created in workspace '+projectsEscape(projectsState.workspaceName||"Default")+'. '+projectsEscape(projectsImportSummaryText(projectsImportSummary(data)))+'.</p><div class="pj-io-links">'+(links||'<p class="pj-card-note">The file lists no linked items.</p>')+'</div></div>'
}
function projectsImportResultText(result){
const created=(result&&result.created)||{}
const parts=Object.keys(created).filter((key)=>Number(created[key])).map((key)=>created[key]+" "+key)
const dropped=((result&&result.dropped)||[]).length
return "Imported the project"+(parts.length?" with "+parts.join(", "):"")+(dropped?". "+projectsPlural(dropped,"link")+" dropped":"")
}
function projectsTransferOpenImport(){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("import_file").then((preview)=>{
if(!preview)return null
const card=LoyaProfileCard.open({title:"Import project",icon:"download",size:"md",className:"pj-io-card",body:projectsImportPreviewHtml(preview),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"import",label:"Import",kind:"primary",disabled:!preview.token}],onAction:(id,openCard)=>{
if(id==="done"){openCard.close("action");return}
if(id!=="import")return
openCard.setBusy(true)
projectsCall("import_apply",[preview.token,null]).then((result)=>{
openCard.setBusy(false)
const dropped=(result&&result.dropped)||[]
openCard.setActions([{id:"done",label:"Done",kind:"primary"}])
openCard.setStatus(projectsImportResultText(result))
if(dropped.length)openCard.body.insertAdjacentHTML("beforeend",'<div class="pj-io-dropped"><b>Dropped links</b>'+dropped.map((item)=>'<div class="pj-item-row pj-state-missing"><span class="pj-item-label">'+projectsEscape(item.label||item.ref||item)+'</span></div>').join("")+'</div>')
projectsSay(projectsImportResultText(result))
projectsNotify("import",result&&result.project_id?{id:result.project_id,uid:""}:null)
if(result&&result.project_id){projectsState.currentId=result.project_id;projectsState.tab="overview"}
if(projectsState.ready)projectsRefresh()
}).catch((error)=>{openCard.setBusy(false);openCard.setStatus(projectsErrorText(error,"Import failed"),"error")})
}})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not read the project file"),"error");return null})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_IMPORT_STATUS_LABELS,projectsExportOptions,projectsExportBodyHtml,projectsImportStatus,projectsImportName,projectsImportClash,projectsImportSummary,projectsImportSummaryText,projectsImportPreviewHtml,projectsImportResultText}
