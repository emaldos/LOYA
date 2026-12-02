function projectsMoveListHtml(title,section,empty){
const data=section||{count:0,names:[]}
if(!data.count)return empty?'<li class="pj-mv-item is-ok">'+projectsEscape(empty)+'</li>':""
const names=(data.names||data.reports||[]).slice(0,8).join(", ")
const more=(data.names||data.reports||[]).length>8?", ...":""
return '<li class="pj-mv-item is-drop"><b>'+projectsEscape(title.replace("{n}",String(data.count)))+'</b>'+(names?'<span>'+projectsEscape(names+more)+'</span>':"")+'</li>'
}
function projectsMovePreviewHtml(preview){
if(!preview)return '<p class="pj-card-note">Pick the workspace to see what changes.</p>'
const lines=[]
if(preview.copy_profiles)lines.push('<li class="pj-mv-item is-ok"><b>'+projectsEscape(projectsPlural(preview.targets.copied,"profile")+" copied into "+preview.to.name)+'</b><span>Profiles with the same name are merged; the target links point to the copies.</span></li>')
lines.push(projectsMoveListHtml("{n} target link(s) dropped",preview.dropped_targets,preview.copy_profiles?"":"No target links to drop."))
if(preview.default_target_cleared)lines.push('<li class="pj-mv-item is-drop"><b>The default target '+projectsEscape(preview.default_target)+' is cleared</b></li>')
lines.push(projectsMoveListHtml("{n} saved session(s) lose their target binding",preview.sessions))
lines.push(projectsMoveListHtml("{n} note(s) linked only through those targets",preview.notes_via_targets))
if(preview.report_target_rows&&preview.report_target_rows.count)lines.push('<li class="pj-mv-item is-drop"><b>'+projectsEscape(preview.report_target_rows.count+" report target scope row(s) keep pointing to "+preview.from.name)+'</b><span>'+projectsEscape((preview.report_target_rows.reports||[]).join(", "))+'</span></li>')
if(preview.loot_left)lines.push('<li class="pj-mv-item is-drop"><b>'+projectsEscape(projectsPlural(preview.loot_left,"Loot item")+" of the linked targets "+(preview.loot_left===1?"stays":"stay")+" in "+preview.from.name)+'</b></li>')
if(preview.schedules_paused)lines.push('<li class="pj-mv-item is-drop"><b>'+projectsEscape(projectsPlural(preview.schedules_paused,"schedule")+" of the project will be paused")+'</b></li>')
const rename=preview.project.renamed?'<p class="pj-card-note">A project with that name exists there, so it moves as '+projectsEscape(preview.project.final_name)+'.</p>':""
return rename+'<ul class="pj-mv-list">'+lines.filter(Boolean).join("")+'</ul><p class="pj-card-note">Moves with the project: '+projectsEscape((preview.moves_with||[]).join(", "))+'. Bound terminal tabs show the project as in another workspace.</p>'
}
function projectsMoveNeedsName(preview){return !!(preview&&preview.drops_anything)}
function projectsMoveConfirmOk(preview,typed){return !projectsMoveNeedsName(preview)||String(typed||"").trim().toLowerCase()===String(preview.project.name||"").trim().toLowerCase()}
function projectsMoveOpen(project){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
if(project.archived){projectsSay("Restore the project to move it","error");return Promise.resolve(null)}
const workspaces=(projectsState.workspaces||[]).filter((workspace)=>String(workspace.id)!==String(project.workspace_id)&&!workspace.archived_at)
if(!workspaces.length){projectsSay("There is no other workspace. Create one on the Targets page.","error");return Promise.resolve(null)}
const body='<div class="pj-mv"><div class="pj-form"><label class="pj-field"><span class="pj-field-label">Move to workspace</span><select class="pf-input" id="projectsMoveWorkspace">'+workspaces.map((workspace)=>'<option value="'+projectsEscape(workspace.id)+'">'+projectsEscape(workspace.name||workspace.id)+'</option>').join("")+'</select></label><label class="pj-pick-option pj-mv-copy"><input type="checkbox" id="projectsMoveCopy"><span>Copy the linked profiles into the new workspace</span></label></div><div class="pj-mv-preview" id="projectsMovePreview" aria-live="polite"></div><label class="pj-field hidden" id="projectsMoveConfirmRow"><span class="pj-field-label">Type the project name to confirm</span><input type="text" class="pf-input" id="projectsMoveConfirm" autocomplete="off" spellcheck="false" placeholder="'+projectsEscape(project.name)+'"></label></div>'
let preview=null,seq=0
const card=LoyaProfileCard.open({title:"Move to workspace",subtitle:project.name,icon:"folder",size:"md",className:"pj-mv-card",body,initialFocus:"#projectsMoveWorkspace",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"move",label:"Move project",kind:"primary",disabled:true}],onAction:(id)=>{if(id==="move")apply()}})
const root=card.body
const confirmRow=root.querySelector("#projectsMoveConfirmRow"),confirmInput=root.querySelector("#projectsMoveConfirm")
const sync=()=>card.setAction("move",{disabled:!preview||!projectsMoveConfirmOk(preview,confirmInput.value)})
const load=()=>{
const mine=++seq
preview=null;sync()
root.querySelector("#projectsMovePreview").innerHTML='<p class="pj-card-note">Checking what changes...</p>'
return projectsCall("move_preview",[project.id,root.querySelector("#projectsMoveWorkspace").value,{copy_profiles:root.querySelector("#projectsMoveCopy").checked}]).then((data)=>{
if(mine!==seq)return
preview=data
root.querySelector("#projectsMovePreview").innerHTML=projectsMovePreviewHtml(data)
confirmRow.classList.toggle("hidden",!projectsMoveNeedsName(data))
card.setStatus("")
sync()
}).catch((error)=>{if(mine===seq){root.querySelector("#projectsMovePreview").innerHTML="";card.setStatus(projectsErrorText(error,"Could not check the move"),"error")}})
}
const apply=()=>{
if(!preview||!projectsMoveConfirmOk(preview,confirmInput.value)){card.setStatus("Type the project name to confirm the move.","error");return}
card.setBusy(true)
projectsCall("move_apply",[preview.token,preview.project.revision,confirmInput.value||""]).then((result)=>{
card.setBusy(false);card.close("action")
projectsSay("Moved "+project.name+" to "+preview.to.name+(result&&result.dropped_targets?", "+projectsPlural(result.dropped_targets,"target link")+" dropped":""))
projectsNotify("update",project)
projectsState.currentId=null
return projectsRefresh()
}).catch((error)=>{
card.setBusy(false)
if(/^conflict:/.test(String(error&&error.message||""))){card.setStatus("The project changed meanwhile. The preview was refreshed.","error");load();return}
card.setStatus(projectsErrorText(error,"Could not move the project"),"error")
})
}
root.addEventListener("change",(event)=>{if(event.target.id==="projectsMoveWorkspace"||event.target.id==="projectsMoveCopy")load()})
confirmInput.addEventListener("input",sync)
load()
return Promise.resolve(card)
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsMovePreviewHtml,projectsMoveNeedsName,projectsMoveConfirmOk,projectsMoveListHtml}
