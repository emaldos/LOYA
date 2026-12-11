const FindingsStatusFile=(()=>{
const Core=FindingDuplicatesCore
function element(tag,className,textValue){
const node=document.createElement(tag)
if(className)node.className=className
if(textValue!==undefined&&textValue!==null)node.textContent=String(textValue)
return node
}
function say(message,isError){if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
function errorText(error,fallback){return error&&error.message?String(error.message):fallback}
function field(label,control){
const wrap=element("label","rpg-field fd-field")
wrap.append(element("span","fd-field-label",label),control)
return wrap
}
function passwordInput(label){
const input=element("input","rpg-input")
input.type="password"
input.autocomplete="new-password"
input.spellcheck=false
input.maxLength=Core.PASSWORD_MAX
input.setAttribute("aria-label",label)
return input
}
function fileName(path){return String(path||"").split(/[\\/]/).pop()}
function open(options){
options=options&&typeof options==="object"?options:{}
if(typeof rpgModal!=="function"||typeof bridgeCall!=="function")return
const scopes=Core.statusScopes(options.reports,options.projects)
if(!scopes.length){say("There is no report to make a status file from.",true);return}
const modal=rpgModal("Client status file","",{cls:"fd-status-modal"})
modal.body.appendChild(element("p","rpg-confirm-note","One HTML file for the client with the findings, their stage and the retest results. It holds no evidence, no descriptions and no notes. The file is encrypted with the password below and opens offline in any current browser."))
const scope=element("select","rpg-select")
scopes.forEach((item)=>{const option=element("option","",item.label);option.value=item.value;scope.appendChild(option)})
scope.value=Core.preferredScope(scopes,options.filters)
const password=passwordInput("Password")
const repeat=passwordInput("Repeat the password")
const showLabel=element("label","fd-append")
const show=element("input")
show.type="checkbox"
showLabel.append(show,element("span","","Show the password"))
const problem=element("div","fd-problem")
problem.setAttribute("role","status")
modal.body.append(field("What the client sees",scope),field("Password (at least "+Core.PASSWORD_MIN+" characters)",password),field("Repeat the password",repeat),showLabel,problem)
modal.body.appendChild(element("p","rpg-confirm-note","The password is not stored anywhere. Send it to the client on another channel than the file. Without it the file cannot be opened, also not by you."))
rpgFootBtn(modal,"Cancel","",()=>closeModal())
const save=rpgFootBtn(modal,"Save the file...","rpg-btn-primary",()=>{
const issue=Core.passwordProblem(password.value,repeat.value)
if(issue){problem.textContent=issue;return}
const chosen=scopes.find((item)=>item.value===scope.value)
if(!chosen)return
const secret=password.value
save.disabled=true
bridgeCall("reportsIO.export_status_file",[chosen.scope,secret]).then((result)=>{
save.disabled=false
if(!result)return
password.value="";repeat.value=""
closeModal()
say("Saved "+fileName(result.path)+" with "+result.findings+" finding"+(result.findings===1?"":"s"),false)
}).catch((error)=>{save.disabled=false;problem.textContent=errorText(error,"Could not save the status file")})
})
const check=()=>{
const issue=password.value||repeat.value?Core.passwordProblem(password.value,repeat.value):""
problem.textContent=issue
save.disabled=!!Core.passwordProblem(password.value,repeat.value)
}
password.addEventListener("input",check)
repeat.addEventListener("input",check)
show.addEventListener("change",()=>{password.type=repeat.type=show.checked?"text":"password"})
check()
password.focus()
}
return {open}
})()
if(typeof window!=="undefined")window.FindingsStatusFile=FindingsStatusFile
