const LoyaOsintSettings=(()=>{
const NUMBERS=[{key:"held_days",label:"Held items expire after",unit:"days",min:1,max:60},{key:"retention_days_after_project",label:"Retention after the project ends",unit:"days",min:0,max:3650}]
const CHOICES=[{key:"report_personal",label:"Personal data in reports",options:[["masked","Masked (j***@example.com, J. E.)"],["omitted","Left out"],["full","Full values"]]},{key:"ai_personal",label:"Personal data sent to AI",options:[["never","Never: masked placeholders"],["pseudonymized","Pseudonyms (person-1a2b..., stable per session)"],["local_only","Real values only to Ollama or LM Studio on this computer"]]},{key:"review_tool_results",label:"Review tool results",options:[["always","Every result lands unchecked"],["held_only","Only held items wait for review"]]}]
const SWITCHES=[{key:"keep_gps",label:"Keep GPS coordinates from image metadata"},{key:"apply_sure_suggestions",label:"Apply sure suggestions on new notes",hint:"When you add a text note in the OSINT graph and it is surely something else (an email, a domain, an address), it becomes that type on its own. Every other suggestion still waits for your decision."}]
const RISKY={report_personal:"full",ai_personal:"local_only"}
const RISK_TEXT={report_personal:"Reports will show full personal values unless a report picks otherwise. Every export with personal data is audited. Continue?",ai_personal:"Real personal values go to Ollama or LM Studio when it runs on this computer. Online providers and external AI clients still get masked values. Continue?",keep_gps:"GPS coordinates from image metadata will be stored as values instead of being held. Continue?"}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function errorText(error,fallback){return String((error&&error.message)||fallback).replace(/^Error:\s*/,"")}
function confirmRisk(text){
if(typeof appConfirm==="function")return appConfirm(text,{okLabel:"Continue"})
return Promise.resolve(true)
}
function risky(patch,current){
return Object.keys(patch).filter((key)=>(RISKY[key]&&patch[key]===RISKY[key]&&current[key]!==RISKY[key])||(key==="keep_gps"&&patch[key]===true&&current[key]!==true))
}
function readPatch(inputs,current){
const patch={}
NUMBERS.forEach((spec)=>{
const raw=String(inputs[spec.key].value||"").trim()
const number=Number(raw)
if(raw!==""&&Number.isInteger(number)&&number!==current[spec.key])patch[spec.key]=number
else if(raw!==""&&!Number.isInteger(number))patch[spec.key]=raw
})
CHOICES.forEach((spec)=>{if(inputs[spec.key].value!==current[spec.key])patch[spec.key]=inputs[spec.key].value})
SWITCHES.forEach((spec)=>{if(inputs[spec.key]&&inputs[spec.key].checked!==!!current[spec.key])patch[spec.key]=inputs[spec.key].checked})
return patch
}
function mount(container){
const card=el("div","osp-card")
const info=el("p","set-info","OSINT keeps work data of in-scope organizations only. Personal mailboxes, personal accounts and GPS are held for review and expire on their own. These settings decide how personal values leave the OSINT view.")
card.append(info)
const inputs={}
NUMBERS.forEach((spec)=>{
const row=el("div","set-row osp-row")
const label=el("label","set-label osp-label",spec.label)
const input=el("input","set-input set-input-sm osp-number")
input.type="number";input.min=String(spec.min);input.max=String(spec.max);input.step="1"
input.id="ospSetting_"+spec.key
label.htmlFor=input.id
row.append(label,input,el("span","osp-unit",spec.unit+" ("+spec.min+" to "+spec.max+")"))
card.append(row)
inputs[spec.key]=input
})
CHOICES.forEach((spec)=>{
const row=el("div","set-row osp-row")
const label=el("label","set-label osp-label",spec.label)
const select=el("select","set-select osp-select")
select.id="ospSetting_"+spec.key
label.htmlFor=select.id
spec.options.forEach((option)=>{const item=el("option","",option[1]);item.value=option[0];select.append(item)})
row.append(label,select)
card.append(row)
inputs[spec.key]=select
})
SWITCHES.forEach((spec)=>{
const row=el("div","set-row osp-row osp-switch-row")
const label=el("label","set-check")
const box=el("input");box.type="checkbox"
box.id="ospSetting_"+spec.key
label.append(box,el("span","",spec.label))
row.append(label)
card.append(row)
if(spec.hint){const hint=el("p","set-info osp-hint",spec.hint);hint.id=box.id+"_hint";box.setAttribute("aria-describedby",hint.id);card.append(hint)}
inputs[spec.key]=box
})
const actions=el("div","set-row osp-actions")
const save=el("button","set-btn","Save");save.type="button";save.disabled=true
const revert=el("button","set-btn","Revert");revert.type="button";revert.disabled=true
actions.append(save,revert)
const note=el("p","set-info","External AI clients and online providers never get real personal values: they get masked values or pseudonyms. Each AI read of OSINT data is audited with counts only.")
const status=el("div","set-status osp-status")
status.setAttribute("role","status")
card.append(actions,note,status)
container.append(card)
let current={}
let closed=false
let busy=false
function dirty(){return Object.keys(readPatch(inputs,current)).length>0}
function refresh(){const changed=dirty();save.disabled=busy||!changed;revert.disabled=busy||!changed}
function draw(result){
if(closed)return
current=Object.assign({},result&&result.settings?result.settings:current)
NUMBERS.forEach((spec)=>{inputs[spec.key].value=current[spec.key]===undefined?"":String(current[spec.key])})
CHOICES.forEach((spec)=>{inputs[spec.key].value=current[spec.key]||spec.options[0][0]})
SWITCHES.forEach((spec)=>{inputs[spec.key].checked=!!current[spec.key]})
refresh()
}
function fail(error,fallback){
status.textContent=errorText(error,fallback)
status.classList.add("error")
}
function store(){
const patch=readPatch(inputs,current)
if(!Object.keys(patch).length)return
const asks=risky(patch,current)
let chain=Promise.resolve(true)
asks.forEach((key)=>{chain=chain.then((yes)=>yes?confirmRisk(RISK_TEXT[key]):false)})
chain.then((yes)=>{
if(!yes){draw({settings:current});return}
busy=true;refresh()
status.textContent="Saving...";status.classList.remove("error")
call("osint.settings_save",[patch]).then((result)=>{busy=false;draw(result);status.textContent="Saved."}).catch((error)=>{busy=false;refresh();fail(error,"The OSINT settings could not be saved.")})
})
}
card.addEventListener("input",refresh)
card.addEventListener("change",refresh)
save.addEventListener("click",store)
revert.addEventListener("click",()=>{draw({settings:current});status.textContent=""})
call("osint.settings_get",[]).then(draw).catch((error)=>fail(error,"The OSINT settings could not be loaded."))
return ()=>{closed=true;card.remove()}
}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("settings.cards",{id:"osint-privacy",section:"security",title:"OSINT and privacy",order:70,mount})
return true
}
register()
if(typeof module!=="undefined"&&module.exports)module.exports={readPatch,risky,NUMBERS,CHOICES,SWITCHES}
return {mount,readPatch,risky}
})()
