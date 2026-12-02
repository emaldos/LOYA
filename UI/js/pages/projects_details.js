const PROJECTS_COLOR_LABELS={blue:"Blue",green:"Green",amber:"Amber",red:"Red",violet:"Violet",teal:"Teal",grey:"Grey"}
const projectsDetailsState={dirty:false}
function projectsFieldHtml(prefix,field,label,control,wide){return '<label class="pj-field'+(wide?" is-wide":"")+'" data-field="'+projectsEscape(field)+'"><span class="pj-field-label">'+projectsEscape(label)+'</span>'+control+'</label>'}
function projectsInputHtml(prefix,field,value,options){const settings=options||{};return '<input type="'+(settings.type||"text")+'" class="pf-input" id="'+prefix+field+'" data-pj-field="'+field+'" value="'+projectsEscape(value)+'"'+(settings.max?' maxlength="'+settings.max+'"':"")+(settings.placeholder?' placeholder="'+projectsEscape(settings.placeholder)+'"':"")+' autocomplete="off" spellcheck="false">'}
function projectsTextareaHtml(prefix,field,value,max,rows,placeholder){return '<textarea class="pf-textarea" id="'+prefix+field+'" data-pj-field="'+field+'" maxlength="'+max+'" rows="'+rows+'"'+(placeholder?' placeholder="'+projectsEscape(placeholder)+'"':"")+'>'+projectsEscape(value)+'</textarea>'}
function projectsSelectHtml(prefix,field,value,options){return '<select class="pf-input" id="'+prefix+field+'" data-pj-field="'+field+'">'+options.map(([id,label])=>'<option value="'+projectsEscape(id)+'"'+(String(id)===String(value)?" selected":"")+'>'+projectsEscape(label)+'</option>').join("")+'</select>'}
function projectsSwatchesHtml(prefix,value){return '<div class="pj-swatches" role="radiogroup" aria-label="Colour">'+PROJECTS_COLORS.map((color)=>'<label class="pj-swatch '+projectsColorClass(color)+'" title="'+PROJECTS_COLOR_LABELS[color]+'"><input type="radio" name="'+prefix+'Color" value="'+color+'"'+(color===projectsColorName(value)?" checked":"")+' aria-label="'+PROJECTS_COLOR_LABELS[color]+'"><span class="pj-dot" aria-hidden="true"></span></label>').join("")+'</div>'}
function projectsContactRowHtml(prefix,contact,position){
const item=contact||{}
const cell=(field,max,placeholder)=>'<td><input type="text" class="pf-input" data-contact-field="'+field+'" maxlength="'+max+'" value="'+projectsEscape(item[field])+'" placeholder="'+projectsEscape(placeholder)+'" aria-label="'+projectsEscape(placeholder)+'"></td>'
return '<tr data-contact-row="'+position+'">'+cell("name",PROJECTS_LIMITS.contactName,"Name")+cell("role",PROJECTS_LIMITS.contactRole,"Role")+cell("email",PROJECTS_LIMITS.contactEmail,"Email")+cell("phone",PROJECTS_LIMITS.contactPhone,"Phone")+cell("note",PROJECTS_LIMITS.contactNote,"Note")+'<td class="pj-col-primary"><input type="radio" name="'+prefix+'Primary" data-contact-field="primary"'+(item.primary?" checked":"")+' aria-label="Primary contact"></td><td class="pj-col-remove"><button type="button" class="pj-icon-btn is-danger" data-pj-contact="remove" title="Remove contact" aria-label="Remove contact">'+projectsIconHtml("close")+'</button></td></tr>'
}
function projectsContactsHtml(prefix,contacts){
const rows=(contacts||[]).map((contact,position)=>projectsContactRowHtml(prefix,contact,position)).join("")
return '<div class="pj-contacts"><div class="pf-table-wrap"><table class="pf-table"><thead><tr><th>Name</th><th>Role</th><th>Email</th><th>Phone</th><th>Note</th><th class="pj-col-primary">Primary</th><th class="pj-col-remove"><span class="pf-visually-hidden">Remove</span></th></tr></thead><tbody data-pj-contacts>'+rows+'</tbody></table></div><button type="button" class="pj-btn pj-btn-small" data-pj-contact="add">'+projectsIconHtml("add")+'<span>Add contact</span></button></div>'
}
function projectsTargetChecklistHtml(prefix,targets,picked){
if(!targets.length)return '<p class="pj-card-note">No profiles in this workspace yet. Link them later from the project.</p>'
return '<div class="pj-check-list" id="'+prefix+'Targets">'+targets.map((target)=>'<label class="pj-pick-row"><input type="checkbox" data-target-id="'+projectsEscape(target.id)+'"'+(picked.has(String(target.id))?" checked":"")+'><span class="pj-pick-label">'+projectsEscape(target.name)+'</span><span class="pj-pick-detail">'+projectsEscape(String(target.kind||"").replace(/_/g," "))+'</span></label>').join("")+'</div>'
}
function projectsFormHtml(prefix,values,options){
const settings=options||{}
const project=values||{}
const statusOptions=PROJECTS_STATUSES.map((status)=>[status,projectsStatusLabel(status)])
let html='<div class="pj-form">'
html+=projectsFieldHtml(prefix,"name","Name",projectsInputHtml(prefix,"name",project.name,{max:PROJECTS_LIMITS.name,placeholder:"Acme external 2026"}),true)
html+=projectsFieldHtml(prefix,"client","Client",projectsInputHtml(prefix,"client",project.client,{max:PROJECTS_LIMITS.client,placeholder:"Acme Ltd"}))
html+=projectsFieldHtml(prefix,"code","Code",projectsInputHtml(prefix,"code",project.code,{max:PROJECTS_LIMITS.code,placeholder:"PO or SOW reference"}))
html+=projectsFieldHtml(prefix,"status","Status",projectsSelectHtml(prefix,"status",project.status||"active",statusOptions))
html+='<div class="pj-field" data-field="color"><span class="pj-field-label">Colour</span>'+projectsSwatchesHtml(prefix,project.color)+'</div>'
html+=projectsFieldHtml(prefix,"start_date","Start date",projectsInputHtml(prefix,"start_date",project.start_date,{type:"date"}))
html+=projectsFieldHtml(prefix,"end_date","End date",projectsInputHtml(prefix,"end_date",project.end_date,{type:"date"}))
if(settings.full){
html+=projectsFieldHtml(prefix,"default_target_id","Default target",projectsSelectHtml(prefix,"default_target_id",project.default_target_id||"",[["","None"]].concat((settings.targets||[]).map((target)=>[target.target_id,target.name||target.target_id]))))
html+=projectsFieldHtml(prefix,"default_report_uid","Default report",projectsSelectHtml(prefix,"default_report_uid",project.default_report_uid||"",[["","None"]].concat((settings.reports||[]).map((report)=>[report.uid,report.title||"Untitled report"]))))
}
html+=projectsFieldHtml(prefix,"scope_note","Scope reminder",projectsTextareaHtml(prefix,"scope_note",project.scope_note,PROJECTS_LIMITS.scope_note,3,"No DoS. 10.0.0.0/24 and *.acme.test only."),true)
if(settings.full){
html+=projectsFieldHtml(prefix,"description","Description",projectsTextareaHtml(prefix,"description",project.description,PROJECTS_LIMITS.description,5,""),true)
html+='<div class="pj-field is-wide" data-field="contacts"><span class="pj-field-label">Contacts</span>'+projectsContactsHtml(prefix,project.contacts)+'</div>'
}
if(settings.create)html+='<div class="pj-field is-wide" data-field="targets"><span class="pj-field-label">Targets</span>'+projectsTargetChecklistHtml(prefix,settings.workspaceTargets||[],new Set(settings.pickedTargets||[]))+'</div>'
return html+'</div>'
}
function projectsFormRead(root,prefix){
const value=(field)=>{const element=root.querySelector("#"+prefix+field);return element?String(element.value||""):undefined}
const values={name:String(value("name")||"").trim(),client:String(value("client")||"").trim(),code:String(value("code")||"").trim(),status:value("status"),start_date:value("start_date")||"",end_date:value("end_date")||"",scope_note:value("scope_note")||""}
const color=root.querySelector('input[name="'+prefix+'Color"]:checked')
values.color=color?color.value:"blue"
if(root.querySelector("#"+prefix+"description"))values.description=value("description")
if(root.querySelector("#"+prefix+"default_target_id"))values.default_target_id=value("default_target_id")
if(root.querySelector("#"+prefix+"default_report_uid"))values.default_report_uid=value("default_report_uid")
const contactRows=root.querySelectorAll("[data-contact-row]")
if(root.querySelector("[data-pj-contacts]"))values.contacts=Array.from(contactRows).map((row)=>{const read=(field)=>String((row.querySelector('[data-contact-field="'+field+'"]')||{}).value||"").trim();return {name:read("name"),role:read("role"),email:read("email"),phone:read("phone"),note:read("note"),primary:!!(row.querySelector('[data-contact-field="primary"]')||{}).checked}}).filter((contact)=>contact.name||contact.email||contact.role||contact.phone||contact.note)
const targets=root.querySelector("#"+prefix+"Targets")
if(targets)values.target_ids=Array.from(targets.querySelectorAll("input[data-target-id]:checked")).map((box)=>box.dataset.targetId)
return values
}
function projectsFormShowErrors(root,errors){
root.querySelectorAll(".pj-field.is-invalid").forEach((field)=>field.classList.remove("is-invalid"))
;(errors||[]).forEach((error)=>{const field=root.querySelector('[data-field="'+String(error.field).split(".")[0]+'"]');if(field)field.classList.add("is-invalid")})
const first=errors&&errors[0]?root.querySelector('[data-field="'+String(errors[0].field).split(".")[0]+'"] :is(input,textarea,select)'):null
if(first)try{first.focus()}catch(_){}
}
function projectsWireContacts(root,prefix,onChange){
root.addEventListener("click",(event)=>{
const button=event.target.closest("[data-pj-contact]")
if(!button)return
const body=root.querySelector("[data-pj-contacts]")
if(!body)return
if(button.dataset.pjContact==="add"){
if(body.children.length>=PROJECTS_LIMITS.contacts){projectsSay("Up to "+PROJECTS_LIMITS.contacts+" contacts","error");return}
body.insertAdjacentHTML("beforeend",projectsContactRowHtml(prefix,{primary:!body.children.length},body.children.length))
const first=body.lastElementChild.querySelector("input")
if(first)first.focus()
}else{const row=button.closest("[data-contact-row]");if(row){const next=row.nextElementSibling||row.previousElementSibling;row.remove();const focus=next?next.querySelector('[data-pj-contact="remove"]'):root.querySelector('[data-pj-contact="add"]');if(focus)focus.focus()}}
if(onChange)onChange()
})
}
function projectsExistingNames(exceptId){return projectsGroups().current.filter((project)=>String(project.id)!==String(exceptId)).map((project)=>project.name)}
function projectsDetailsRender(panel,state){
const project=state.current
if(!project){panel.innerHTML="";return}
const overview=state.overview||{}
projectsDetailsState.dirty=false
const host=document.createElement("form")
host.className="pj-details"
host.noValidate=true
host.innerHTML=projectsFormHtml("projectsForm",project,{full:true,targets:overview.targets||[],reports:overview.reports||[]})+'<div class="pj-details-foot"><span class="pj-details-status" id="projectsFormStatus" aria-live="polite"></span><button type="button" class="pj-btn" data-pj-act="reset">Reset</button><button type="submit" class="pj-btn pj-btn-primary" data-pj-act="save"'+(project.archived?" disabled":"")+'>'+projectsIconHtml("save")+'<span>Save</span></button></div>'
panel.innerHTML=""
panel.appendChild(host)
if(project.archived)host.querySelectorAll("input,select,textarea,[data-pj-contact]").forEach((element)=>{element.disabled=true})
const status=host.querySelector("#projectsFormStatus")
const markDirty=()=>{projectsDetailsState.dirty=true;status.textContent="Unsaved changes";status.classList.remove("is-error")}
host.addEventListener("input",markDirty)
host.addEventListener("change",markDirty)
projectsWireContacts(host,"projectsForm",markDirty)
host.querySelector('[data-pj-act="reset"]').addEventListener("click",()=>{projectsDetailsState.dirty=false;projectsDetailsRender(panel,projectsState)})
host.addEventListener("submit",(event)=>{event.preventDefault();projectsDetailsSave(host,status)})
}
function projectsDetailsSave(host,status){
const project=projectsState.current
if(!project||project.archived)return Promise.resolve()
const values=projectsFormRead(host,"projectsForm")
const errors=projectsValidate(values,{existingNames:projectsExistingNames(project.id)})
projectsFormShowErrors(host,errors)
if(errors.length){status.textContent=errors[0].message;status.classList.add("is-error");return Promise.resolve()}
const patch=projectsPatch(project,values)
const defaultTarget=values.default_target_id!==undefined&&values.default_target_id!==(project.default_target_id||"")
const defaultReport=values.default_report_uid!==undefined&&values.default_report_uid!==(project.default_report_uid||"")
if(!Object.keys(patch).length&&!defaultTarget&&!defaultReport){projectsDetailsState.dirty=false;status.textContent="Nothing changed";return Promise.resolve()}
status.textContent="Saving..."
const update=Object.keys(patch).length?projectsCall("update",[project.id,patch,project.revision]):Promise.resolve(project)
return update.then(()=>defaultTarget?projectsCall("set_default_target",[project.id,values.default_target_id]):null).then(()=>defaultReport?projectsCall("set_default_report",[project.id,values.default_report_uid]):null).then(()=>{
projectsDetailsState.dirty=false
projectsSay("Saved "+(values.name||project.name))
projectsNotify("update",project)
return Promise.all([projectsRefreshListOnly(),projectsSelect(project.id,"details")])
}).catch((error)=>{
if(/^conflict:/.test(String(error&&error.message||""))){projectsDetailsState.dirty=false;projectsSay("Changed elsewhere, reloaded","error");return projectsSelect(project.id,"details")}
status.textContent=projectsErrorText(error,"Could not save")
status.classList.add("is-error")
})
}
function projectsDetailsBeforeLeave(){
if(!projectsDetailsState.dirty)return Promise.resolve(true)
return appConfirm("Discard the unsaved changes to the details?",{okLabel:"Discard",danger:true}).then((yes)=>{if(yes)projectsDetailsState.dirty=false;return !!yes})
}
function projectsDetailsOpenCard(project){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
const creating=!project
const targets=creating?bridgeCall("profiles.list",[false]).catch(()=>[]):Promise.resolve([])
return targets.then((workspaceTargets)=>{
const prefix="projectsCard"
const values=creating?{status:"active",color:"blue"}:project
const body=projectsFormHtml(prefix,values,{create:creating,workspaceTargets:workspaceTargets||[]})
const card=LoyaProfileCard.open({title:creating?"New project":"Edit project",subtitle:creating?"Created in workspace "+(projectsState.workspaceName||"Default"):project.name,icon:"briefcase",size:"lg",className:"pj-project-card",body,initialFocus:"#"+prefix+"name",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:creating?"Create project":"Save",kind:"primary"}],onAction:(id)=>{if(id==="save")submit()}})
const submit=()=>{
const form=projectsFormRead(card.body,prefix)
const errors=projectsValidate(form,{existingNames:projectsExistingNames(creating?null:project.id)})
projectsFormShowErrors(card.body,errors)
if(errors.length){card.setStatus(errors[0].message,"error");return}
card.setBusy(true)
const call=creating?projectsCall("create",[form]):(Object.keys(projectsPatch(project,form)).length?projectsCall("update",[project.id,projectsPatch(project,form),project.revision]):Promise.resolve(project))
call.then((view)=>{
card.setBusy(false)
card.close("action")
const saved=view||project
projectsSay(creating?"Created "+saved.name:"Saved "+saved.name)
projectsNotify(creating?"create":"update",saved)
projectsState.currentId=saved.id
if(creating)projectsState.tab="overview"
return projectsRefresh().then(()=>{if(typeof projectsFocusIfLost==="function")projectsFocusIfLost()})
}).catch((error)=>{
card.setBusy(false)
if(!creating&&/^conflict:/.test(String(error&&error.message||""))){card.close("action");projectsSay("Changed elsewhere, reloaded","error");projectsSelect(project.id,projectsState.tab);return}
card.setStatus(projectsErrorText(error,creating?"Could not create the project":"Could not save"),"error")
})
}
card.body.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&event.target.tagName==="INPUT"&&event.target.type!=="checkbox"&&event.target.type!=="radio"){event.preventDefault();submit()}})
return card
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsFormHtml,projectsFormRead,projectsContactsHtml,projectsContactRowHtml,projectsSwatchesHtml,projectsTargetChecklistHtml,projectsDetailsState}
