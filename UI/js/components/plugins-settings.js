const LoyaPluginsSettings=(()=>{
const BRIDGE="plugins"
const COUNT_WORDS={finding_pack:["finding template","finding templates"],checklist:["checklist","checklists"],report_theme:["report theme","report themes"],chain_pack:["chain","chains"]}
const ITEMS_SHOWN=8
const INTRO="Plugins add finding packs, checklists, report themes and chain packs. LOYA NG installs a plugin only when it is signed with a key you trust, checks every file against its signed manifest, runs the plugin's own tests, and keeps it off until you allow the permissions it asks for."
const TRUST_HINT="You have not trusted this key yet. Compare the fingerprint with the one the author gave you over another channel, not the place you got this file. Trust it only when they match."
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(label,className){
const node=el("button","plg-button"+(className?" "+className:""),label)
node.type="button"
return node
}
function call(name,args){return bridgeCall(BRIDGE+"."+name,args||[])}
function available(){return typeof bridgeResolve!=="function"||!!bridgeResolve(BRIDGE+".overview")}
function toast(text,type){if(typeof showToast==="function")showToast(String(text||""),type)}
function errorText(error,fallback){return error&&error.message?String(error.message):(typeof error==="string"&&error?error:fallback)}
function confirmAction(message,okLabel,danger){return typeof appConfirm==="function"?appConfirm(message,{danger:!!danger,okLabel:okLabel}):Promise.resolve(true)}
function plural(count,words){return count+" "+(count===1?words[0]:words[1])}
function contentLines(counts){
counts=counts||{}
return Object.keys(COUNT_WORDS).filter((kind)=>Number(counts[kind])>0).map((kind)=>plural(Number(counts[kind]),COUNT_WORDS[kind])+(kind==="chain_pack"?" (imported as needs review when you turn it on)":""))
}
function itemNames(items){
items=items||{}
const names=[]
;(items.finding_pack||[]).forEach((item)=>names.push(item.title+" ("+item.severity+")"))
;(items.checklist||[]).forEach((item)=>names.push(item.name+" ("+item.task_count+" tasks)"))
;(items.report_theme||[]).forEach((item)=>names.push("Theme: "+item.name))
;(items.chain_pack||[]).forEach((item)=>names.push("Chain: "+item.name+(item.scripts?" ("+item.scripts+" script nodes)":"")))
return names
}
function kindText(kinds){return (kinds||[]).map((kind)=>kind.label||kind.id).join(", ")}
function permissionIds(plugin){return (plugin&&plugin.permissions||[]).map((permission)=>permission.id)}
function statusText(plugin){
if(!plugin||plugin.status!=="ok")return "Problem"
return plugin.enabled?"On":"Off"
}
function openDialog(title){
const before=document.activeElement
const overlay=el("div","plg-overlay")
const box=el("div","plg-dialog glass-panel")
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-label",title)
const body=el("div","plg-dialog-body")
const actions=el("div","plg-actions")
box.append(el("div","plg-title",title),body,actions)
overlay.append(box)
document.body.append(overlay)
const state={closed:false,onClose:null}
function close(){
if(state.closed)return
state.closed=true
document.removeEventListener("keydown",onKey,true)
overlay.remove()
if(typeof state.onClose==="function")try{state.onClose()}catch(_){}
try{if(before&&typeof before.focus==="function"&&document.contains(before))before.focus()}catch(_){}
}
function onKey(event){
if(event.key!=="Escape"||document.querySelector(".confirm-overlay"))return
event.preventDefault()
event.stopPropagation()
close()
}
document.addEventListener("keydown",onKey,true)
return {box,body,actions,close,state}
}
function section(parent,label,lines,className){
if(!lines||!lines.length)return
parent.append(el("div","plg-label",label))
const list=el("ul","plg-list"+(className?" "+className:""))
lines.forEach((line)=>list.append(el("li","",line)))
parent.append(list)
}
function showPreview(view,refresh){
const dialog=openDialog("Install plugin")
let current=view
let installed=false
dialog.state.onClose=()=>{if(!installed)call("cancel",[{token:current.token}]).catch(()=>{})}
const cancel=button("Cancel")
const install=button("Install","plg-primary")
dialog.actions.append(cancel,install)
cancel.addEventListener("click",dialog.close)
function render(){
const body=dialog.body
body.textContent=""
body.append(el("div","plg-name",current.name+" "+current.version),el("div","plg-muted",(current.author?"By "+current.author:"No author given")+(current.file?" | "+current.file:"")))
if(current.description)body.append(el("p","plg-text",current.description))
const key=el("div","plg-key"+(current.key.trusted?" plg-key-trusted":" plg-key-untrusted"))
key.append(el("div","plg-label","Signed with key"),el("div","plg-fingerprint",current.key.fingerprint_text),el("div","plg-muted",current.key.trusted?"You trust this key.":TRUST_HINT))
if(!current.key.trusted){
const label=el("input","plg-input")
label.type="text"
label.maxLength=80
label.placeholder="Who this key belongs to (optional)"
label.setAttribute("aria-label","Who this key belongs to")
const trust=button("The fingerprints match: trust this key")
trust.addEventListener("click",()=>{
trust.disabled=true
call("trust_and_preview",[{token:current.token,public_key:current.key.public_key,fingerprint:current.key.fingerprint_text,label:label.value}]).then((next)=>{current=next;toast("Key trusted","success");render()}).catch((error)=>{toast(errorText(error,"The key could not be trusted."),"error");trust.disabled=false})
})
key.append(label,trust)
}
body.append(key)
body.append(el("div","plg-label","Kinds"),el("div","plg-text",kindText(current.kinds)))
section(body,"Permissions it asks for",(current.permissions||[]).map((permission)=>permission.text),"plg-permissions")
const names=itemNames(current.content&&current.content.items)
section(body,"What it adds",contentLines(current.content&&current.content.counts).concat(names.slice(0,ITEMS_SHOWN)).concat(names.length>ITEMS_SHOWN?["and "+(names.length-ITEMS_SHOWN)+" more"]:[]))
if((current.tests||[]).length)body.append(el("div","plg-ok",plural(current.tests.length,["test","tests"])+" of the plugin passed."))
section(body,"Why it cannot be installed",current.problems||[],"plg-problems")
if(current.installed)body.append(el("div","plg-muted","Version "+current.installed.version+" is installed now"+(current.installed.enabled?" and on. Installing turns the plugin off until you allow it again.":".")))
body.append(el("p","plg-muted","A new plugin is installed turned off. Turn it on in the list to allow its permissions."))
install.disabled=!current.installable||!current.key.trusted
}
install.addEventListener("click",()=>{
install.disabled=true
call("install",[{token:current.token,digest:current.digest}]).then((result)=>{
installed=true
toast(result.plugin.name+" installed (off)","success")
;(result.notes||[]).forEach((note)=>toast(note,"info"))
dialog.close()
refresh()
}).catch((error)=>{toast(errorText(error,"The plugin could not be installed."),"error");install.disabled=false})
})
render()
return dialog
}
function showEnable(plugin,refresh){
const dialog=openDialog("Turn on "+plugin.name)
dialog.body.append(el("p","plg-text","Turning this plugin on allows it to:"))
section(dialog.body,"Permissions",(plugin.permissions||[]).map((permission)=>permission.text),"plg-permissions")
dialog.body.append(el("div","plg-muted","Signed with key "+plugin.fingerprint_text))
const allowWrap=el("label","plg-check")
const allow=el("input")
allow.type="checkbox"
allowWrap.append(allow,el("span","","I allow these permissions"))
dialog.body.append(allowWrap)
const cancel=button("Cancel")
const enable=button("Turn on","plg-primary")
enable.disabled=true
dialog.actions.append(cancel,enable)
allow.addEventListener("change",()=>{enable.disabled=!allow.checked})
cancel.addEventListener("click",dialog.close)
enable.addEventListener("click",()=>{
enable.disabled=true
call("enable",[{id:plugin.id,permissions:permissionIds(plugin)}]).then(()=>{toast(plugin.name+" is on","success");dialog.close();refresh()}).catch((error)=>{toast(errorText(error,"The plugin could not be turned on."),"error");enable.disabled=!allow.checked})
})
return dialog
}
function pluginRow(plugin,refresh){
const row=el("div","plg-row")
const head=el("div","plg-row-head")
head.append(el("span","plg-name",plugin.name),el("span","plg-muted",plugin.version),el("span","plg-badge plg-badge-"+statusText(plugin).toLowerCase(),statusText(plugin)))
row.append(head)
row.append(el("div","plg-muted",(plugin.author?plugin.author+" | ":"")+kindText(plugin.kinds)))
row.append(el("div","plg-fingerprint plg-small","Key "+plugin.fingerprint_text))
if(plugin.problem)row.append(el("div","plg-error",plugin.problem))
const actions=el("div","plg-row-actions")
if(plugin.enabled){
const off=button("Turn off")
off.addEventListener("click",()=>{off.disabled=true;call("disable",[{id:plugin.id}]).then((result)=>{toast(plugin.name+" is off","success");(result.notes||[]).forEach((note)=>toast(note,"info"));refresh()}).catch((error)=>{toast(errorText(error,"The plugin could not be turned off."),"error");off.disabled=false})})
actions.append(off)
}else if(plugin.status==="ok"&&!plugin.code){
const on=button("Turn on...")
on.addEventListener("click",()=>showEnable(plugin,refresh))
actions.append(on)
}
const remove=button("Remove...","plg-danger")
remove.addEventListener("click",()=>confirmAction("Remove "+plugin.name+"? Its finding templates, checklists and themes leave LOYA NG. Chains it imported stay in the Chains page.","Remove",true).then((ok)=>{
if(ok!==true)return null
remove.disabled=true
return call("remove",[{id:plugin.id}]).then(()=>{toast(plugin.name+" removed","success");refresh()}).catch((error)=>{toast(errorText(error,"The plugin could not be removed."),"error");remove.disabled=false})
}))
actions.append(remove)
row.append(actions)
return row
}
function keyRow(key,refresh){
const row=el("div","plg-row")
row.append(el("div","plg-name",key.label||"Unnamed key"),el("div","plg-fingerprint plg-small",key.fingerprint_text),el("div","plg-muted",key.plugins&&key.plugins.length?"Signs: "+key.plugins.join(", "):"No installed plugin uses it."))
const actions=el("div","plg-row-actions")
const untrust=button("Stop trusting...","plg-danger")
untrust.addEventListener("click",()=>confirmAction("Stop trusting key "+key.fingerprint_text+"? Plugins signed with it are turned off.","Stop trusting",true).then((ok)=>{
if(ok!==true)return null
untrust.disabled=true
return call("untrust_key",[{fingerprint:key.fingerprint}]).then(()=>{toast("Key no longer trusted","success");refresh()}).catch((error)=>{toast(errorText(error,"The key could not be removed."),"error");untrust.disabled=false})
}))
actions.append(untrust)
row.append(actions)
return row
}
function mount(container){
const card=el("div","plg-card")
if(!available()){card.append(el("p","plg-muted","Plugins are not available in this build."));container.append(card);return ()=>card.remove()}
let alive=true
const fromFile=button("Install from file...","plg-primary")
const fromFolder=button("Install from folder...")
const tools=el("div","plg-actions plg-actions-left")
tools.append(fromFile,fromFolder)
const list=el("div","plg-rows")
const keys=el("div","plg-rows")
const note=el("p","plg-muted","")
card.append(el("p","plg-text",INTRO),tools,el("div","plg-label","Installed plugins"),list,el("div","plg-label","Trusted signing keys"),keys,note)
container.append(card)
function render(overview){
if(!alive)return
list.textContent=""
keys.textContent=""
const plugins=overview&&overview.plugins||[]
if(!plugins.length)list.append(el("div","plg-muted","No plugins installed."))
plugins.forEach((plugin)=>list.append(pluginRow(plugin,load)))
const trusted=overview&&overview.keys||[]
if(!trusted.length)keys.append(el("div","plg-muted","No keys trusted yet. You trust a key when you install its first plugin."))
trusted.forEach((key)=>keys.append(keyRow(key,load)))
note.textContent=overview&&overview.code_note||""
}
function load(){return call("overview",[]).then(render).catch((error)=>{if(!alive)return;list.textContent="";list.append(el("div","plg-error",errorText(error,"The plugins could not be read.")))})}
function pick(name,control){
control.disabled=true
call(name,[]).then((view)=>{if(view&&view.ok!==false&&view.token)showPreview(view,load)}).catch((error)=>toast(errorText(error,"The plugin could not be read."),"error")).then(()=>{control.disabled=false})
}
fromFile.addEventListener("click",()=>pick("pick_file",fromFile))
fromFolder.addEventListener("click",()=>pick("pick_folder",fromFolder))
load()
return ()=>{alive=false;card.remove()}
}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("settings.cards",{id:"plugins",section:"plugins",title:"Plugins",order:10,mount})
return true
}
register()
return {mount,register,showPreview,showEnable,contentLines,itemNames,kindText,permissionIds,statusText}
})()
if(typeof window!=="undefined")window.LoyaPluginsSettings=LoyaPluginsSettings
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaPluginsSettings}
