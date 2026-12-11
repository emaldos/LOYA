const LoyaPivotProfile=(()=>{
const CHANGED_EVENT="loya:pivot-changed"
const PROXY_TYPES=["socks5","socks4","http"]
const LOGIN_TYPES=["socks5","http"]
const SCOPE_NOTE="The pivot does not change scope checks. Every command is still checked against the project scope before the pivot prefix is added."
const TEST_NOTE="Test opens a TCP connection to the proxy port only. Nothing is sent through the proxy."
const HTTP_NOTE="Chain HTTP nodes can use SOCKS5, SOCKS4 and HTTP proxies. A proxychains config file cannot route them."
const state={info:null,loading:null}
function ready(){return typeof bridgeCall==="function"}
function call(method,args){return ready()?bridgeCall("pivot."+method,args||[]):Promise.reject(new Error("The pivot bridge is not available."))}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function messageOf(error){return String(error&&error.message!==undefined?error.message:error||"The pivot could not be saved.").replace(/^(?:[A-Za-z]*Error:\s*)+/,"")}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function icon(name){return el("i","icon "+name)}
function describe(){
if(state.info)return Promise.resolve(state.info)
if(!state.loading)state.loading=call("describe").then((info)=>{state.info=info||{};state.loading=null;return state.info},(error)=>{state.loading=null;throw error})
return state.loading
}
function announce(projectUid,view){if(typeof document!=="undefined")document.dispatchEvent(new CustomEvent(CHANGED_EVENT,{detail:{projectUid,view}}))}
function field(labelText,control,hint){
const row=el("label","pivot-field")
row.append(el("span","pivot-field-label",labelText),control)
if(hint)row.append(el("span","pivot-field-hint",hint))
return row
}
function input(type,placeholder,maxLength){
const node=el("input","pivot-input")
node.type=type
node.placeholder=placeholder||""
node.autocomplete=type==="password"?"new-password":"off"
node.spellcheck=false
if(maxLength)node.maxLength=maxLength
return node
}
function select(options){
const node=el("select","pivot-input")
options.forEach((option)=>{
const item=el("option","",option.label)
item.value=option.id
node.append(item)
})
return node
}
function check(labelText){
const row=el("label","pivot-check")
const box=el("input","")
box.type="checkbox"
row.append(box,el("span","",labelText))
return {row,box}
}
function badgeText(view){return view&&view.type!=="none"&&view.active?view.label:""}
function buildForm(info){
const controls={type:select(info.types||[]),host:input("text","127.0.0.1",253),port:input("text","1080",5),username:input("text","optional",255),password:input("password","optional",255),chain:select(info.chains||[]),confPath:input("text","/etc/proxychains4.conf",1024),proxyDns:check("Resolve names through the proxy (proxy_dns)"),clearPassword:check("Remove the stored password"),uses:{}}
controls.port.inputMode="numeric"
const rows={endpoint:el("div","pivot-row"),login:el("div","pivot-row"),options:el("div","pivot-row"),conf:el("div","pivot-row"),uses:el("div","pivot-uses")}
rows.endpoint.append(field("Host",controls.host,"Loopback and private addresses are fine: a pivot is usually a local SSH tunnel."),field("Port",controls.port))
rows.login.append(field("User name",controls.username),field("Password",controls.password,"Kept in the OS keyring or the encrypted store, never in settings or logs."),controls.clearPassword.row)
rows.options.append(field("proxychains chain",controls.chain),controls.proxyDns.row)
rows.conf.append(field("Config file",controls.confPath,"An absolute Linux path. Used as proxychains4 -q -f <file>."))
rows.uses.append(el("span","pivot-field-label","Use the pivot for"))
;(info.uses||[]).forEach((use)=>{
const item=check(use.label)
item.box.dataset.use=use.id
controls.uses[use.id]=item
rows.uses.append(item.row)
})
return {controls,rows}
}
function mountTab(container,project){
if(!container||!project)return ()=>{}
let alive=true
let view=null
const card=el("section","pj-card pivot-card")
const head=el("div","pj-card-head")
const title=el("h4","pj-card-title")
title.append(icon("pivot-icon-network"),el("span","","Pivot"))
const status=el("span","pivot-badge hidden")
head.append(title,status)
const body=el("div","pj-card-body pivot-body")
card.append(head,body)
container.append(card)
body.append(el("p","pj-card-note","Loading the pivot..."))
const draw=(info)=>{
if(!alive)return
body.textContent=""
const form=buildForm(info)
const controls=form.controls
const warnings=el("ul","pivot-warnings")
const result=el("p","pj-card-note pivot-result")
const actions=el("div","pivot-actions")
const testButton=el("button","pj-btn","Test")
const saveButton=el("button","pj-btn pj-btn-primary","Save")
const removeButton=el("button","pj-btn","Remove pivot")
;[testButton,saveButton,removeButton].forEach((button)=>{button.type="button"})
testButton.title=TEST_NOTE
actions.append(testButton,saveButton,removeButton)
body.append(el("p","pj-card-note","One SOCKS, HTTP proxy or proxychains setting for this project. Commands show the pivot prefix before they run, nothing is added silently."),field("Type",controls.type),form.rows.endpoint,form.rows.login,form.rows.options,form.rows.conf,form.rows.uses,warnings,actions,result,el("p","pj-card-note",TEST_NOTE),el("p","pj-card-note",HTTP_NOTE),el("p","pj-card-note",SCOPE_NOTE))
const disabled=!!project.archived
const sync=()=>{
const kind=controls.type.value
const proxied=PROXY_TYPES.indexOf(kind)>=0
const login=LOGIN_TYPES.indexOf(kind)>=0
form.rows.endpoint.classList.toggle("hidden",!proxied)
form.rows.login.classList.toggle("hidden",!proxied)
controls.password.closest(".pivot-field").classList.toggle("hidden",!login)
controls.clearPassword.row.classList.toggle("hidden",!(login&&view&&view.password_stored&&view.type===kind))
form.rows.options.classList.toggle("hidden",!proxied)
form.rows.conf.classList.toggle("hidden",kind!=="proxychains")
form.rows.uses.classList.toggle("hidden",kind==="none")
Object.keys(controls.uses).forEach((use)=>{
const blocked=kind==="proxychains"&&use==="chain_http"
controls.uses[use].box.disabled=blocked||disabled
controls.uses[use].row.classList.toggle("is-off",blocked)
})
testButton.disabled=kind==="none"
removeButton.disabled=disabled||!view||view.type==="none"
saveButton.disabled=disabled
}
const fill=(next)=>{
view=next||{type:"none",uses:[]}
controls.type.value=view.type||"none"
controls.host.value=view.host||""
controls.port.value=view.port?String(view.port):""
controls.username.value=view.username||""
controls.password.value=""
controls.password.placeholder=view.password_stored?"Stored. Type a new one to replace it.":"optional"
controls.clearPassword.box.checked=false
controls.chain.value=view.chain||"strict"
controls.proxyDns.box.checked=view.proxy_dns!==false
controls.confPath.value=view.conf_path||""
Object.keys(controls.uses).forEach((use)=>{controls.uses[use].box.checked=(view.uses||[]).indexOf(use)>=0})
warnings.textContent=""
;(view.warnings||[]).forEach((text)=>warnings.append(el("li","",text)))
warnings.classList.toggle("hidden",!(view.warnings||[]).length)
const text=badgeText(view)
status.textContent=text
status.classList.toggle("hidden",!text)
sync()
}
const payload=()=>({type:controls.type.value,host:controls.host.value,port:controls.port.value,username:controls.username.value,password:controls.password.value,clear_password:controls.clearPassword.box.checked,chain:controls.chain.value,proxy_dns:controls.proxyDns.box.checked,conf_path:controls.confPath.value,uses:Object.keys(controls.uses).filter((use)=>controls.uses[use].box.checked&&!controls.uses[use].box.disabled)})
const show=(text,isError)=>{
result.textContent=text||""
result.classList.toggle("is-error",!!isError)
}
controls.type.addEventListener("change",sync)
testButton.addEventListener("click",()=>{
testButton.disabled=true
show("Testing...",false)
call("test",[String(project.uid||""),payload()]).then((answer)=>{if(alive)show(answer.message+(answer.ok?" ("+answer.elapsed_ms+" ms)":""),!answer.ok)},(error)=>{if(alive)show(messageOf(error),true)}).then(()=>{if(alive)sync()})
})
saveButton.addEventListener("click",()=>{
saveButton.disabled=true
call("save",[String(project.uid||""),payload()]).then((saved)=>{
if(!alive)return
fill(saved)
show(saved.type==="none"?"Pivot removed.":"Pivot saved.",false)
announce(project.uid,saved)
},(error)=>{if(alive){show(messageOf(error),true);sync()}})
})
removeButton.addEventListener("click",()=>{
removeButton.disabled=true
call("remove",[String(project.uid||"")]).then((saved)=>{
if(!alive)return
fill(saved)
show("Pivot removed.",false)
announce(project.uid,saved)
},(error)=>{if(alive){show(messageOf(error),true);sync()}})
})
if(disabled)Array.from(body.querySelectorAll("input,select")).forEach((node)=>{node.disabled=true})
fill(null)
return call("get",[String(project.uid||"")]).then((found)=>{if(alive)fill(found)})
}
describe().then(draw).catch((error)=>{
if(!alive)return
body.textContent=""
body.append(el("p","pj-card-note is-error",messageOf(error)))
})
return ()=>{alive=false}
}
function mountBadge(slot,project){
if(!slot||!project||!ready())return ()=>{}
let alive=true
const badge=el("span","pivot-badge hidden")
badge.title="This project routes its terminal, chain and tool traffic through a pivot. Open the Pivot tab to change it."
slot.append(badge)
const apply=(view)=>{
if(!alive)return
const text=badgeText(view)
badge.textContent=text
badge.classList.toggle("hidden",!text)
}
const load=()=>call("get",[String(project.uid||"")]).then(apply).catch(()=>apply(null))
const onChange=(event)=>{if(!event.detail||event.detail.projectUid===project.uid)load()}
document.addEventListener(CHANGED_EVENT,onChange)
load()
return ()=>{alive=false;document.removeEventListener(CHANGED_EVENT,onChange)}
}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("projects.tabs",{id:"pivot",label:"Pivot",order:60,mount:mountTab})
LoyaExtensions.register("projects.actions",{id:"pivot-badge",order:90,allowArchived:true,mount:mountBadge})
return true
}
register()
return {CHANGED_EVENT,mountTab,mountBadge,register,badgeText,describe,messageOf}
})()
if(typeof window!=="undefined")window.LoyaPivotProfile=LoyaPivotProfile
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaPivotProfile}
