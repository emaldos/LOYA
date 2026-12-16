const PROJECTS_BLUEPRINT_NOTE="A project template keeps structure only: the checklist with relative due dates, linked chains, the report template choice, scope enforcement and test window hours. Client name, contacts, targets, notes, findings, evidence and dates are never copied."
function projectsBlueprintSummary(item){
const counts=(item&&item.counts)||{}
return [projectsPlural(counts.tasks||0,"task"),counts.chains?projectsPlural(counts.chains,"chain"):"",counts.windows?projectsPlural(counts.windows,"test window"):"",counts.scope_rules?projectsPlural(counts.scope_rules,"scope rule"):"",item&&item.report_template?"report template "+item.report_template:"",item&&item.duration_days?projectsPlural(item.duration_days,"day"):""].filter(Boolean).join(", ")
}
function projectsBlueprintSaveHtml(project){return '<div class="pj-form"><label class="pj-field is-wide"><span class="pj-field-label">Template name</span><input type="text" class="pf-input" id="projectsBlueprintName" maxlength="120" autocomplete="off" placeholder="For example: External network test"></label><label class="pj-field is-wide"><span class="pj-field-label">Description</span><textarea class="pf-textarea" id="projectsBlueprintDescription" rows="2" maxlength="2000" placeholder="When to use this template"></textarea></label><label class="pj-pick-option is-wide pj-bp-rules"><input type="checkbox" id="projectsBlueprintRules"><span><b>Also copy the scope rules</b><span class="pj-card-note">Scope rules hold this client\'s addresses and domains. Leave this off unless the next project tests the same client.</span></span></label><p class="pj-card-note is-wide">'+PROJECTS_BLUEPRINT_NOTE+'</p></div>'}
function projectsBlueprintSave(project){
if(!project||typeof LoyaProfileCard==="undefined")return null
const card=LoyaProfileCard.open({title:"Save as project template",subtitle:project.name,icon:"layers",size:"sm",className:"pj-bp-card",body:projectsBlueprintSaveHtml(project),initialFocus:"#projectsBlueprintName",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save template",kind:"primary"}],onAction:(id)=>{
if(id!=="save")return
const name=String(card.body.querySelector("#projectsBlueprintName").value||"").trim()
if(!name){card.setStatus("Give the template a name.","error");return}
card.setBusy(true)
projectsCall("project_template_save",[project.id,name,card.body.querySelector("#projectsBlueprintDescription").value||"",{include_scope_rules:card.body.querySelector("#projectsBlueprintRules").checked}]).then((saved)=>{card.setBusy(false);card.close("action");projectsSay("Saved the project template "+((saved&&saved.name)||name)+": "+projectsBlueprintSummary(saved))}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the template"),"error")})
}})
return card
}
function projectsBlueprintListHtml(list,selected){
if(!list.length)return '<p class="pj-card-note">No project templates yet. Open a project that is set up the way you like, then use More, Save as project template.</p>'
return '<div class="pj-bp-list" role="radiogroup" aria-label="Project template">'+list.map((item)=>'<div class="pj-bp-row'+(item.uid===selected?" is-on":"")+' '+projectsColorClass(item.color)+'"><label class="pj-bp-pick"><input type="radio" name="projectsBlueprintPick" value="'+projectsEscape(item.uid)+'"'+(item.uid===selected?" checked":"")+'><span class="pj-dot" aria-hidden="true"></span><span class="pj-bp-text"><b>'+projectsEscape(item.name)+'</b><span class="pj-card-note">'+projectsEscape(projectsBlueprintSummary(item))+(item.description?" | "+projectsEscape(item.description):"")+'</span></span></label>'+(item.holds_scope_rules?'<span class="pj-chip pj-state-missing" title="This template copies scope rules of the project it was saved from">Holds scope rules</span>':"")+'<button type="button" class="pj-icon-btn is-danger" data-bp-delete="'+projectsEscape(item.uid)+'" title="Delete template" aria-label="'+projectsEscape("Delete "+item.name)+'">'+projectsIconHtml("trash")+'</button></div>').join("")+'</div>'
}
function projectsBlueprintNewHtml(list,selected){return '<div class="pj-bp-new"><div id="projectsBlueprintList">'+projectsBlueprintListHtml(list,selected)+'</div><div class="pj-form"><label class="pj-field is-wide"><span class="pj-field-label">Project name</span><input type="text" class="pf-input" id="projectsBlueprintProjectName" maxlength="120" autocomplete="off"></label><label class="pj-field"><span class="pj-field-label">Client</span><input type="text" class="pf-input" id="projectsBlueprintClient" maxlength="200" autocomplete="off"></label><label class="pj-field"><span class="pj-field-label">Code</span><input type="text" class="pf-input" id="projectsBlueprintCode" maxlength="60" autocomplete="off"></label><label class="pj-field"><span class="pj-field-label">Start date</span><input type="date" class="pf-input" id="projectsBlueprintStart"></label><label class="pj-field"><span class="pj-field-label">End date</span><input type="date" class="pf-input" id="projectsBlueprintEnd"></label><p class="pj-card-note is-wide">Checklist due dates follow the start date. Leave the end date empty to use the length of the project the template came from.</p></div></div>'}
function projectsBlueprintNew(){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
return projectsCall("project_templates").then((rows)=>{
let list=Array.isArray(rows)?rows:[]
let selected=list[0]?list[0].uid:""
const card=LoyaProfileCard.open({title:"New project from a template",icon:"layers",size:"md",className:"pj-bp-card",body:projectsBlueprintNewHtml(list,selected),initialFocus:"#projectsBlueprintProjectName",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"create",label:"Create project",kind:"primary",disabled:!selected}],onAction:(id)=>{
if(id!=="create"||!selected)return
const value=(fieldId)=>String(card.body.querySelector("#"+fieldId).value||"").trim()
if(!value("projectsBlueprintProjectName")){card.setStatus("Give the project a name.","error");return}
card.setBusy(true)
projectsCall("project_template_create",[selected,{name:value("projectsBlueprintProjectName"),client:value("projectsBlueprintClient"),code:value("projectsBlueprintCode"),start_date:value("projectsBlueprintStart"),end_date:value("projectsBlueprintEnd")}]).then((made)=>{
card.setBusy(false);card.close("action")
const missing=(made.chains_missing||[]).length
projectsSay("Created "+made.project.name+" with "+projectsPlural(made.tasks_added,"task")+" and "+projectsPlural(made.chains_linked,"chain")+(missing?". "+projectsPlural(missing,"chain")+" no longer exist and were skipped":""),missing?"warning":undefined)
projectsNotify("create",made.project)
projectsViewSet("projects")
projectsState.currentId=made.project.id
return projectsRefresh()
}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not create the project"),"error")})
}})
const redraw=()=>{card.body.querySelector("#projectsBlueprintList").innerHTML=projectsBlueprintListHtml(list,selected);card.setAction("create",{disabled:!selected})}
card.body.addEventListener("change",(event)=>{if(event.target.name==="projectsBlueprintPick"){selected=event.target.value;redraw()}})
card.body.addEventListener("click",(event)=>{
const button=event.target.closest("[data-bp-delete]")
if(!button)return
const uid=button.dataset.bpDelete
appConfirm("Delete this project template? Projects made from it stay as they are.",{okLabel:"Delete",danger:true}).then((yes)=>yes?projectsCall("project_template_delete",[uid]).then(()=>{list=list.filter((item)=>item.uid!==uid);if(selected===uid)selected=list[0]?list[0].uid:"";redraw()}):null).catch((error)=>card.setStatus(projectsErrorText(error,"Could not delete the template"),"error"))
})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not load the project templates"),"error");return null})
}
function projectsBlueprintReportTemplate(project){return project?projectsCall("project_template_report",[project.id]).then((found)=>String((found&&found.report_template)||"")).catch(()=>""):Promise.resolve("")}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_BLUEPRINT_NOTE,projectsBlueprintSummary,projectsBlueprintSaveHtml,projectsBlueprintListHtml,projectsBlueprintNewHtml}
