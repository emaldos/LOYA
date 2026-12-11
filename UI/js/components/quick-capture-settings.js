const LoyaQuickCapture=(()=>{
const MODIFIER_KEYS=["Control","Alt","Shift","Meta","OS","AltGraph"]
const NAMED_KEYS={" ":"Space",Spacebar:"Space",Insert:"Insert",Home:"Home",End:"End",PageUp:"PageUp",PageDown:"PageDown",PrintScreen:"PrintScreen",Pause:"Pause"}
const SAVED_PLACES={notes:"Quick capture saved to the project inbox",evidence:"Quick capture saved as evidence"}
function keyName(event){
const key=String((event&&event.key)||"")
const code=String((event&&event.code)||"")
if(/^Key[A-Z]$/.test(code))return code.slice(3)
if(/^Digit[0-9]$/.test(code))return code.slice(5)
if(/^F([1-9]|1[0-2])$/.test(key))return key
if(NAMED_KEYS[key])return NAMED_KEYS[key]
if(/^[a-z0-9]$/i.test(key))return key.toUpperCase()
return ""
}
function comboFromEvent(event){
if(!event||MODIFIER_KEYS.indexOf(event.key)>=0)return ""
const key=keyName(event)
if(!key)return ""
const parts=[]
if(event.ctrlKey)parts.push("Ctrl")
if(event.altKey)parts.push("Alt")
if(event.shiftKey)parts.push("Shift")
if(event.metaKey)parts.push("Win")
parts.push(key)
return parts.join("+")
}
function statusModel(settings){
const state=settings||{}
const status=state.status||{}
if(status.available===false)return {text:status.reason||"Not available on this desktop.",kind:"error",usable:false}
if(!state.enabled)return {text:"Off. Turn it on to open the capture box from any program.",kind:"",usable:true}
if(status.active)return {text:"Listening for "+status.hotkey+" in every program.",kind:"ok",usable:true}
if(status.error)return {text:status.error,kind:"error",usable:true}
return {text:"The hotkey is not registered.",kind:"error",usable:true}
}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function toast(text,type){if(typeof showToast==="function")showToast(text,type)}
function errorText(error,fallback){return String((error&&error.message)||fallback).replace(/^Error:\s*/,"")}
function mount(container){
const card=el("div","qcap-card")
const info=el("p","set-info","One key combination from any program opens a small box that saves a quick note, the clipboard or a screenshot into the current project. Everything stays on this computer. While LOYA NG is locked the combination only brings up the unlock prompt.")
const toggleRow=el("div","set-row")
const toggleLabel=el("label","set-check")
const toggle=el("input");toggle.type="checkbox"
toggleLabel.append(toggle,el("span","","Enable the global quick capture hotkey"))
toggleRow.append(toggleLabel)
const keyRow=el("div","set-row")
const keyLabel=el("span","set-label","Hotkey")
const field=el("input","set-input qcap-hotkey");field.type="text";field.readOnly=true;field.setAttribute("aria-label","Hotkey, press the new combination")
const change=el("button","set-btn","Apply");change.type="button";change.disabled=true
const reset=el("button","set-btn","Default");reset.type="button"
const open=el("button","set-btn","Open the capture box");open.type="button"
keyRow.append(keyLabel,field,change,reset,open)
const hint=el("p","set-info","Click the field and press the new combination. It needs Ctrl, Alt or Win with a letter, a digit, F1 to F12, Space, Insert, Home, End, PageUp, PageDown, PrintScreen or Pause.")
const status=el("div","set-status qcap-status")
status.setAttribute("role","status")
card.append(info,toggleRow,keyRow,hint,status)
container.append(card)
let current={enabled:false,hotkey:"",default_hotkey:"Ctrl+Alt+L",status:{}}
let closed=false
function draw(settings){
if(closed)return
current=settings||current
const model=statusModel(current)
toggle.checked=!!current.enabled
toggle.disabled=!model.usable
field.value=current.hotkey||""
field.disabled=!model.usable
reset.disabled=!model.usable||current.hotkey===current.default_hotkey
open.disabled=!model.usable
change.disabled=true
status.textContent=model.text
status.classList.toggle("error",model.kind==="error")
status.classList.toggle("qcap-ok",model.kind==="ok")
}
function fail(error){
status.textContent=errorText(error,"The hotkey setting could not be saved.")
status.classList.add("error")
status.classList.remove("qcap-ok")
}
function save(patch){return call("quickCapture.save_settings",[patch]).then((settings)=>{draw(settings);return settings}).catch((error)=>{draw(current);fail(error)})}
toggle.addEventListener("change",()=>save({enabled:!!toggle.checked}))
field.addEventListener("keydown",(event)=>{
if(event.key==="Tab")return
event.preventDefault()
event.stopPropagation()
if(event.key==="Escape"){field.value=current.hotkey||"";change.disabled=true;return}
const combo=comboFromEvent(event)
if(!combo)return
field.value=combo
change.disabled=combo===current.hotkey
})
change.addEventListener("click",()=>save({hotkey:field.value}))
reset.addEventListener("click",()=>save({hotkey:current.default_hotkey}))
open.addEventListener("click",()=>call("quickCapture.open_box",[]).catch((error)=>toast(errorText(error,"The capture box could not be opened."),"error")))
call("quickCapture.settings",[]).then(draw).catch((error)=>fail(error))
return ()=>{closed=true;card.remove()}
}
function saved(kind){
const text=SAVED_PLACES[kind]
if(text)toast(text,"success")
return !!text
}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("settings.cards",{id:"quick-capture",section:"extensions",title:"Quick capture hotkey",order:20,mount})
return true
}
register()
return {mount,register,comboFromEvent,keyName,statusModel,saved}
})()
function quickCaptureSaved(kind){return LoyaQuickCapture.saved(kind)}
if(typeof window!=="undefined")window.LoyaQuickCapture=LoyaQuickCapture
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaQuickCapture,quickCaptureSaved}
