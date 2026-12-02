const PROJECTS_PHASES=[["pre_engagement","Pre engagement"],["recon","Recon"],["scanning","Scanning"],["exploitation","Exploitation"],["post_exploitation","Post exploitation"],["reporting","Reporting"],["clean_up","Clean up"]]
const PROJECTS_DUE_RULE=/^(start|end)([+-]\d{1,3})?$/
function projectsPhaseLabel(phase){const found=PROJECTS_PHASES.find((entry)=>entry[0]===phase);return found?found[1]:phase?String(phase).replace(/_/g," "):"Other"}
function projectsTemplatesOptionsHtml(templates,selected){
const group=(label,rows)=>rows.length?'<optgroup label="'+projectsEscape(label)+'">'+rows.map((item)=>'<option value="'+projectsEscape(item.uid)+'"'+(item.uid===selected?" selected":"")+'>'+projectsEscape(item.name+" ("+item.count+" tasks)")+'</option>').join("")+'</optgroup>':""
return group("Built in",templates.filter((item)=>item.builtin))+group("Your templates",templates.filter((item)=>!item.builtin))
}
function projectsTemplatesPhaseHtml(phase){
const fresh=phase.tasks.filter((task)=>!task.applied)
const rows=phase.tasks.map((task)=>'<label class="pj-tpl-task'+(task.applied?" is-applied":"")+'"><input type="checkbox" data-task-key="'+projectsEscape(task.key)+'" data-phase="'+projectsEscape(phase.phase)+'"'+(task.applied?" disabled":" checked")+'><span class="pj-tpl-text"><span class="pj-tpl-title">'+projectsEscape(task.title)+'</span>'+(task.hint?'<span class="pj-tpl-hint">'+projectsEscape(task.hint)+'</span>':"")+'</span>'+(task.applied?'<span class="pj-chip">Added</span>':task.due_date?'<span class="pj-tpl-due">'+projectsEscape(projectsFormatDate(task.due_date))+'</span>':"")+'</label>').join("")
return '<section class="pj-tpl-phase" data-phase="'+projectsEscape(phase.phase)+'"><header class="pj-tpl-phase-head"><label class="pj-pick-option"><input type="checkbox" data-phase-toggle="'+projectsEscape(phase.phase)+'"'+(fresh.length?" checked":" disabled")+'><b>'+projectsEscape(phase.label||projectsPhaseLabel(phase.phase))+'</b></label><span class="pj-card-note">'+projectsEscape(fresh.length+" new of "+phase.tasks.length)+'</span></header><div class="pj-tpl-tasks">'+rows+'</div></section>'
}
function projectsTemplatesPreviewHtml(preview){
if(!preview)return '<p class="pj-card-note">Loading the checklist...</p>'
const template=preview.template||{}
return '<p class="pj-card-note">'+projectsEscape(template.description||"")+(preview.applied?" "+projectsPlural(preview.applied,"task")+" of this checklist are already in the project and are skipped.":"")+'</p><div class="pj-tpl-phases">'+(preview.phases||[]).map(projectsTemplatesPhaseHtml).join("")+'</div>'
}
function projectsTemplatesPicked(root){return Array.from(root.querySelectorAll("[data-task-key]:checked:not(:disabled)")).map((box)=>box.dataset.taskKey)}
function projectsTemplatesSyncPhase(root,phase){
const toggle=root.querySelector('[data-phase-toggle="'+phase+'"]')
if(!toggle)return
const boxes=Array.from(root.querySelectorAll('[data-task-key][data-phase="'+phase+'"]:not(:disabled)'))
const checked=boxes.filter((box)=>box.checked).length
toggle.checked=!!boxes.length&&checked===boxes.length
toggle.indeterminate=checked>0&&checked<boxes.length
}
function projectsTemplatesOpen(project,templateUid){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
if(project.archived){projectsSay("Restore the project to edit it","error");return Promise.resolve(null)}
return projectsCall("task_templates").then((templates)=>{
const list=Array.isArray(templates)?templates:[]
const suggestion=projectsState.overview&&projectsState.overview.checklist_suggestion
let selected=templateUid||(suggestion&&suggestion.template&&suggestion.template.uid)||(list[0]&&list[0].uid)||""
const body='<div class="pj-tpl"><div class="pj-tpl-pick"><label class="pj-field is-wide"><span class="pj-field-label">Checklist</span><select class="pf-input" id="projectsTemplateSelect">'+projectsTemplatesOptionsHtml(list,selected)+'</select></label><div class="pj-card-tools">'+projectsButtonHtml("tpl-save","Save these tasks as a template","save",{small:true})+projectsButtonHtml("tpl-manage","Your templates","list",{small:true})+'</div></div><div class="pj-tpl-preview" id="projectsTemplatePreview"></div></div>'
const card=LoyaProfileCard.open({title:"Add a checklist",subtitle:project.name,icon:"checklist",size:"lg",className:"pj-tpl-card",body,initialFocus:"#projectsTemplateSelect",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"apply",label:"Add tasks",kind:"primary",disabled:true}],onAction:(id)=>{if(id==="apply")apply()}})
const root=card.body,host=root.querySelector("#projectsTemplatePreview")
const count=()=>{const picked=projectsTemplatesPicked(root).length;card.setAction("apply",{label:picked?"Add "+projectsPlural(picked,"task"):"Add tasks",disabled:!picked})}
const load=()=>{
host.innerHTML=projectsTemplatesPreviewHtml(null)
if(!selected){host.innerHTML='<p class="pj-card-note">No checklist templates.</p>';count();return Promise.resolve()}
return projectsCall("task_template_preview",[project.id,selected]).then((preview)=>{host.innerHTML=projectsTemplatesPreviewHtml(preview);count()}).catch((error)=>{host.innerHTML='<p class="pj-card-note is-error">'+projectsEscape(projectsErrorText(error,"Could not load the checklist"))+'</p>';count()})
}
const apply=()=>{
const keys=projectsTemplatesPicked(root)
if(!keys.length)return
card.setBusy(true)
projectsCall("task_template_apply",[project.id,selected,keys]).then((result)=>{
card.setBusy(false);card.close("action")
projectsSay("Added "+projectsPlural(Number(result&&result.added)||0,"task")+" from "+((result&&result.template&&result.template.name)||"the checklist"))
projectsNotify("update",project)
if(typeof projectsOverviewReload==="function")projectsOverviewReload()
}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not add the tasks"),"error")})
}
root.addEventListener("change",(event)=>{
if(event.target.id==="projectsTemplateSelect"){selected=event.target.value;load();return}
const toggle=event.target.closest("[data-phase-toggle]")
if(toggle){root.querySelectorAll('[data-task-key][data-phase="'+toggle.dataset.phaseToggle+'"]:not(:disabled)').forEach((box)=>{box.checked=toggle.checked});count();return}
const box=event.target.closest("[data-task-key]")
if(box){projectsTemplatesSyncPhase(root,box.dataset.phase);count()}
})
root.addEventListener("click",(event)=>{
const button=event.target.closest("[data-pj-act]")
if(!button)return
if(button.dataset.pjAct==="tpl-save")projectsTemplatesSaveCard(project)
else if(button.dataset.pjAct==="tpl-manage")projectsTemplatesManage()
})
load()
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not load the checklists"),"error");return null})
}
function projectsTemplatesSaveCard(project){
if(typeof LoyaProfileCard==="undefined")return null
const body='<div class="pj-form"><label class="pj-field is-wide"><span class="pj-field-label">Name</span><input type="text" class="pf-input" id="projectsTemplateName" maxlength="120" autocomplete="off" placeholder="'+projectsEscape((project.client||project.name)+" checklist")+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Description</span><textarea class="pf-textarea" id="projectsTemplateDescription" rows="3" maxlength="2000"></textarea></label><p class="pj-card-note is-wide">Every task of this project goes into the template with its phase. Due dates become rules relative to the project dates.</p></div>'
const card=LoyaProfileCard.open({title:"Save as a checklist template",subtitle:project.name,icon:"save",size:"sm",className:"pj-tpl-card",body,initialFocus:"#projectsTemplateName",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save template",kind:"primary"}],onAction:(id)=>{
if(id!=="save")return
const name=String(card.body.querySelector("#projectsTemplateName").value||"").trim()
if(!name){card.setStatus("Give the template a name.","error");return}
card.setBusy(true)
projectsCall("task_template_save",[project.id,name,card.body.querySelector("#projectsTemplateDescription").value||""]).then((saved)=>{card.setBusy(false);card.close("action");projectsSay("Saved the checklist "+((saved&&saved.name)||name))}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the template"),"error")})
}})
return card
}
function projectsTemplatesManageHtml(templates){
const own=templates.filter((item)=>!item.builtin)
if(!own.length)return '<p class="pj-card-note">You have no own checklists yet. Open a project, shape its tasks and use "Save these tasks as a template".</p>'
return '<div class="pj-tpl-own">'+own.map((item)=>'<div class="pj-item-row"><span class="pj-item-label">'+projectsEscape(item.name)+'</span><span class="pj-chip">'+projectsEscape(projectsPlural(item.count,"task"))+'</span><span class="pj-item-actions"><button type="button" class="pj-icon-btn" data-pj-tpl="edit" data-uid="'+projectsEscape(item.uid)+'" title="Edit" aria-label="'+projectsEscape("Edit "+item.name)+'">'+projectsIconHtml("edit")+'</button><button type="button" class="pj-icon-btn is-danger" data-pj-tpl="delete" data-uid="'+projectsEscape(item.uid)+'" title="Delete" aria-label="'+projectsEscape("Delete "+item.name)+'">'+projectsIconHtml("trash")+'</button></span></div>').join("")+'</div>'
}
function projectsTemplatesManage(){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("task_templates").then((templates)=>{
const card=LoyaProfileCard.open({title:"Your checklist templates",icon:"list",size:"md",className:"pj-tpl-card",body:projectsTemplatesManageHtml(templates||[]),actions:[{id:"cancel",label:"Close",kind:"ghost"}]})
const refresh=()=>projectsCall("task_templates").then((rows)=>{card.body.innerHTML=projectsTemplatesManageHtml(rows||[])})
card.body.addEventListener("click",(event)=>{
const button=event.target.closest("[data-pj-tpl]")
if(!button)return
const uid=button.dataset.uid
if(button.dataset.pjTpl==="delete")appConfirm("Delete this checklist template? Tasks already added to projects stay.",{okLabel:"Delete",danger:true}).then((yes)=>yes?projectsCall("task_template_delete",[uid]).then(refresh):null).catch((error)=>projectsSay(projectsErrorText(error,"Could not delete the template"),"error"))
else projectsTemplatesEdit(uid,refresh)
})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not load the templates"),"error");return null})
}
function projectsTemplateRowHtml(task,index){
const phases='<select class="pf-input" data-tpl-field="phase" aria-label="Phase"><option value="">No phase</option>'+PROJECTS_PHASES.map(([id,label])=>'<option value="'+id+'"'+(id===task.phase?" selected":"")+'>'+label+'</option>').join("")+'</select>'
return '<div class="pj-tpl-edit-row" data-tpl-row="'+index+'" data-key="'+projectsEscape(task.key||"")+'" data-hint="'+projectsEscape(task.hint||"")+'"><input type="text" class="pf-input" data-tpl-field="title" maxlength="300" value="'+projectsEscape(task.title||"")+'" aria-label="Task">'+phases+'<input type="text" class="pf-input" data-tpl-field="due" maxlength="10" value="'+projectsEscape(task.due||"")+'" placeholder="start+2" aria-label="Due rule"><button type="button" class="pj-icon-btn is-danger" data-pj-tpl-row="remove" title="Remove task" aria-label="Remove task">'+projectsIconHtml("close")+'</button></div>'
}
function projectsTemplateRead(root){
const tasks=Array.from(root.querySelectorAll("[data-tpl-row]")).map((row)=>({key:row.dataset.key||"",hint:row.dataset.hint||"",title:String(row.querySelector('[data-tpl-field="title"]').value||"").trim(),phase:row.querySelector('[data-tpl-field="phase"]').value,due:String(row.querySelector('[data-tpl-field="due"]').value||"").trim().replace(/\s+/g,"")})).filter((task)=>task.title)
const bad=tasks.find((task)=>task.due&&!PROJECTS_DUE_RULE.test(task.due))
return {name:String((root.querySelector("#projectsTemplateEditName")||{}).value||"").trim(),description:String((root.querySelector("#projectsTemplateEditDescription")||{}).value||""),tasks,error:bad?"Use a due rule like start, start+3, end or end-2 ("+bad.title+").":""}
}
function projectsTemplatesEdit(uid,onSaved){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("task_template_get",[uid]).then((template)=>{
const body='<div class="pj-form"><label class="pj-field is-wide"><span class="pj-field-label">Name</span><input type="text" class="pf-input" id="projectsTemplateEditName" maxlength="120" value="'+projectsEscape(template.name)+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Description</span><textarea class="pf-textarea" id="projectsTemplateEditDescription" rows="2" maxlength="2000">'+projectsEscape(template.description||"")+'</textarea></label><div class="pj-field is-wide"><span class="pj-field-label">Tasks</span><div class="pj-tpl-edit" id="projectsTemplateRows">'+(template.tasks||[]).map(projectsTemplateRowHtml).join("")+'</div><button type="button" class="pj-btn pj-btn-small" data-pj-tpl-row="add">'+projectsIconHtml("add")+'<span>Add task</span></button></div></div>'
const card=LoyaProfileCard.open({title:"Edit checklist template",subtitle:template.name,icon:"edit",size:"lg",className:"pj-tpl-card",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save",kind:"primary"}],onAction:(id)=>{
if(id!=="save")return
const read=projectsTemplateRead(card.body)
if(read.error){card.setStatus(read.error,"error");return}
if(!read.name||!read.tasks.length){card.setStatus("A template needs a name and at least one task.","error");return}
card.setBusy(true)
projectsCall("task_template_update",[uid,{name:read.name,description:read.description,tasks:read.tasks}]).then(()=>{card.setBusy(false);card.close("action");projectsSay("Saved "+read.name);if(typeof onSaved==="function")onSaved()}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the template"),"error")})
}})
card.body.addEventListener("click",(event)=>{
const button=event.target.closest("[data-pj-tpl-row]")
if(!button)return
const rows=card.body.querySelector("#projectsTemplateRows")
if(button.dataset.pjTplRow==="add"){rows.insertAdjacentHTML("beforeend",projectsTemplateRowHtml({},rows.children.length));const input=rows.lastElementChild.querySelector("input");if(input)input.focus()}
else{const row=button.closest("[data-tpl-row]");if(row)row.remove()}
})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not open the template"),"error");return null})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_PHASES,projectsPhaseLabel,projectsTemplatesOptionsHtml,projectsTemplatesPhaseHtml,projectsTemplatesPreviewHtml,projectsTemplatesPicked,projectsTemplatesManageHtml,projectsTemplateRowHtml,projectsTemplateRead}
