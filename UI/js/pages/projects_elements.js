const projectsElementsState={projectId:null,data:null,revealed:{},editing:"",host:null}
function projectsElementsBare(name){return String(name||"").trim().replace(/^\{+|\}+$/g,"").trim()}
function projectsElementsValidate(form){
const name=projectsElementsBare(form&&form.name)
if(!name)return "Name the element, for example User_Agent."
if(name.length>80||/["'$`,;=|<>()*\\{}\r\n]/.test(name)||/^[\d\s.]+$/.test(name))return "That is not a valid element name."
if(!String(form&&form.value||"").trim())return "Give the value."
return ""
}
function projectsElementsRowHtml(item,revealed,archived){
const shown=item.secret?(revealed!==undefined?revealed:item.value):item.value
const reveal=item.secret?'<button type="button" class="pj-icon-btn" data-pj-el="reveal" data-name="'+projectsEscape(item.name)+'" title="'+(revealed!==undefined?"Hide":"Show")+'" aria-label="'+projectsEscape((revealed!==undefined?"Hide ":"Show ")+item.name)+'">'+projectsIconHtml(revealed!==undefined?"eye-off":"eye")+'</button>':""
const tools=archived?reveal:reveal+'<button type="button" class="pj-icon-btn" data-pj-el="edit" data-name="'+projectsEscape(item.name)+'" title="Edit" aria-label="'+projectsEscape("Edit "+item.name)+'">'+projectsIconHtml("edit")+'</button><button type="button" class="pj-icon-btn is-danger" data-pj-el="delete" data-name="'+projectsEscape(item.name)+'" title="Remove" aria-label="'+projectsEscape("Remove "+item.name)+'">'+projectsIconHtml("trash")+'</button>'
return '<div class="pj-el-row'+(item.secret?" is-secret":"")+'"><span class="pj-el-name">{'+projectsEscape(item.name)+'}</span><span class="pj-el-value'+(item.secret&&revealed===undefined?" is-masked":"")+'" title="'+projectsEscape(item.secret&&revealed===undefined?"Secret value":shown)+'">'+projectsEscape(shown)+'</span>'+'<span class="pj-el-flag">'+(item.secret?'<span class="pj-chip">secret</span>':"")+'</span>'+'<span class="pj-el-note" title="'+projectsEscape(item.note||"")+'">'+projectsEscape(item.note||"")+'</span><span class="pj-item-actions">'+tools+'</span></div>'
}
function projectsElementsFormHtml(data,editing){
const current=editing?((data&&data.items)||[]).find((item)=>item.name===editing):null
const options=((data&&data.known)||[]).map((name)=>'<option value="'+projectsEscape(name)+'"></option>').join("")
return '<form class="pj-el-form" data-pj-form="element"><label class="pj-field"><span class="pj-field-label">Element</span><input type="text" class="pf-input" id="projectsElementName" list="projectsElementNames" maxlength="80" autocomplete="off" spellcheck="false" placeholder="User_Agent" value="'+projectsEscape(current?current.name:"")+'"'+(current?" readonly":"")+'><datalist id="projectsElementNames">'+options+'</datalist></label><label class="pj-field"><span class="pj-field-label">Value</span><input type="'+(current&&current.secret?"password":"text")+'" class="pf-input" id="projectsElementValue" autocomplete="off" spellcheck="false" value="'+projectsEscape(current&&!current.secret?current.value:"")+'" placeholder="'+projectsEscape(current&&current.secret?"Type the new secret value":"Value for this project")+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Note</span><input type="text" class="pf-input" id="projectsElementNote" maxlength="500" value="'+projectsEscape(current?current.note:"")+'" placeholder="Why this project uses its own value"></label><div class="pj-el-form-foot"><span class="pj-details-status" id="projectsElementStatus" aria-live="polite"></span>'+(current?'<button type="button" class="pj-btn pj-btn-small" data-pj-el="cancel">Cancel</button>':"")+'<button type="submit" class="pj-btn pj-btn-small pj-btn-primary">'+projectsIconHtml(current?"save":"add")+'<span>'+(current?"Save":"Set value")+'</span></button></div></form>'
}
function projectsElementsHtml(data,project){
const state=projectsElementsState
const archived=!!project.archived
const rows=((data&&data.items)||[]).map((item)=>projectsElementsRowHtml(item,state.revealed[item.name],archived)).join("")
const intro='<p class="pj-card-note">A project value is offered first in every run with this project (a bound terminal tab, a project chain or batch) and is preselected. It stays changeable in the value picker. Without the project nothing changes.</p>'
return '<div class="pj-el">'+intro+(archived?"":'<section class="pj-card">'+projectsElementsFormHtml(data,state.editing)+'</section>')+'<section class="pj-card"><header class="pj-card-head"><h4 class="pj-card-title">'+projectsIconHtml("key")+'<span>Project values</span><span class="pj-card-count">'+((data&&data.items)||[]).length+'</span></h4></header><div class="pj-el-list">'+(rows||'<p class="pj-card-note">No project values yet.</p>')+'</div></section></div>'
}
function projectsElementsDraw(host,project){projectsKeepFocus(host,()=>{host.innerHTML=projectsElementsHtml(projectsElementsState.data,project)})}
function projectsElementsLoad(host,project){
return projectsCall("elements",[project.id]).then((data)=>{
if(projectsElementsState.host!==host)return
projectsElementsState.data=data
projectsElementsDraw(host,project)
}).catch((error)=>{host.innerHTML=projectsEmptyHtml(projectsErrorText(error,"Could not load the project values"),[])})
}
function projectsElementsSubmit(host,project){
const status=host.querySelector("#projectsElementStatus")
const form={name:(host.querySelector("#projectsElementName")||{}).value,value:(host.querySelector("#projectsElementValue")||{}).value,note:(host.querySelector("#projectsElementNote")||{}).value}
const error=projectsElementsValidate(form)
if(error){if(status){status.textContent=error;status.classList.add("is-error")}return Promise.resolve(null)}
return projectsCall("element_set",[project.id,projectsElementsBare(form.name),form.value,form.note||""]).then((item)=>{
projectsElementsState.editing=""
delete projectsElementsState.revealed[item.name]
projectsSay("Set {"+item.name+"} for "+project.name)
return projectsElementsLoad(host,project)
}).catch((failure)=>{if(status){status.textContent=projectsErrorText(failure,"Could not save the value");status.classList.add("is-error")}})
}
function projectsElementsAction(action,name,host,project){
const state=projectsElementsState
if(action==="cancel"){state.editing="";projectsElementsDraw(host,project);return null}
if(action==="edit"){state.editing=name;projectsElementsDraw(host,project);const input=host.querySelector("#projectsElementValue");if(input)input.focus();return null}
if(action==="reveal"){
if(state.revealed[name]!==undefined){delete state.revealed[name];projectsElementsDraw(host,project);return null}
return projectsCall("element_reveal",[project.id,name]).then((value)=>{state.revealed[name]=String(value);projectsElementsDraw(host,project)}).catch((error)=>projectsSay(projectsErrorText(error,"Could not show the value"),"error"))
}
if(action==="delete")return appConfirm("Remove the project value of {"+name+"}? Runs fall back to the profile values.",{okLabel:"Remove",danger:true}).then((yes)=>yes?projectsCall("element_delete",[project.id,name]).then(()=>{delete state.revealed[name];return projectsElementsLoad(host,project)}):null).catch((error)=>projectsSay(projectsErrorText(error,"Could not remove the value"),"error"))
return null
}
function projectsElementsMount(container,project){
const state=projectsElementsState
if(state.projectId!==project.id){state.projectId=project.id;state.revealed={};state.editing=""}
state.host=container
container.innerHTML='<p class="pj-card-note">Loading the project values...</p>'
const click=(event)=>{const button=event.target.closest("[data-pj-el]");if(button&&!button.disabled)projectsElementsAction(button.dataset.pjEl,button.dataset.name||"",container,project)}
const submit=(event)=>{if(!event.target.closest('[data-pj-form="element"]'))return;event.preventDefault();projectsElementsSubmit(container,project)}
container.addEventListener("click",click)
container.addEventListener("submit",submit)
projectsElementsLoad(container,project)
return ()=>{container.removeEventListener("click",click);container.removeEventListener("submit",submit);state.revealed={};if(state.host===container)state.host=null}
}
if(typeof LoyaExtensions!=="undefined"&&LoyaExtensions)LoyaExtensions.register("projects.tabs",{id:"elements",label:"Elements",icon:"key",order:40,mount:projectsElementsMount})
if(typeof module!=="undefined"&&module.exports)module.exports={projectsElementsState,projectsElementsBare,projectsElementsValidate,projectsElementsRowHtml,projectsElementsFormHtml,projectsElementsHtml,projectsElementsMount}
