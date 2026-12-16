const PANIC_LOCK_STORAGE_KEY="loya.panicLock"
const PANIC_LOCK_DEFAULT_COMBO="Ctrl+Shift+Q"
const PANIC_LOCK_RECENT_MINUTES=10
const PANIC_LOCK_AUDIT_REASON="panic_lock"
const PANIC_LOCK_CLIPBOARD_MODES=[{id:"always",label:"Always clear it"},{id:"recent",label:"Clear it if LOYA NG copied text in the last "+PANIC_LOCK_RECENT_MINUTES+" minutes"},{id:"never",label:"Leave it as it is"}]
const PANIC_LOCK_TAKEN_COMBOS={"Ctrl+Shift+F12":"Team chat panic","Ctrl+K":"the command palette","Ctrl+Shift+L":"the chain diagram auto-layout","Ctrl+Shift+P":"the report preview","Ctrl+Shift+O":"Team chat"}
const panicLockState={active:false,lastCopyAt:0,clearing:false,writeText:null,veil:null,sheetRow:null}
function panicLockStorage(){
try{return typeof localStorage!=="undefined"&&localStorage?localStorage:null}catch(error){return null}
}
function panicLockSettings(){
const store=panicLockStorage()
let saved={}
if(typeof LoyaPrefs!=="undefined"&&LoyaPrefs.known&&LoyaPrefs.known(PANIC_LOCK_STORAGE_KEY))saved=LoyaPrefs.get(PANIC_LOCK_STORAGE_KEY,{})||{}
else try{saved=JSON.parse(store&&store.getItem(PANIC_LOCK_STORAGE_KEY)||"{}")||{}}catch(error){saved={}}
const combo=typeof saved.combo==="string"&&(saved.combo===""||!panicLockComboProblem(saved.combo))?saved.combo:PANIC_LOCK_DEFAULT_COMBO
const clipboard=PANIC_LOCK_CLIPBOARD_MODES.some((mode)=>mode.id===saved.clipboard)?saved.clipboard:"always"
return {combo,clipboard,recentMinutes:PANIC_LOCK_RECENT_MINUTES}
}
function panicLockSaveSettings(changes){
const next=Object.assign(panicLockSettings(),changes||{})
const store=panicLockStorage()
if(typeof LoyaPrefs!=="undefined"&&LoyaPrefs.known&&LoyaPrefs.known(PANIC_LOCK_STORAGE_KEY))LoyaPrefs.set(PANIC_LOCK_STORAGE_KEY,{combo:next.combo,clipboard:next.clipboard})
else if(store)try{store.setItem(PANIC_LOCK_STORAGE_KEY,JSON.stringify({combo:next.combo,clipboard:next.clipboard}))}catch(error){return panicLockSettings()}
panicLockUpdateSheetRow()
return panicLockSettings()
}
function panicLockComboProblem(combo){
const normal=typeof shortcutNormalize==="function"?shortcutNormalize(combo):combo
if(!normal)return combo+" needs Ctrl or Alt, or use F1-F12."
if(normal!==combo)return combo+" is not a usable key."
if(Object.prototype.hasOwnProperty.call(PANIC_LOCK_TAKEN_COMBOS,normal))return normal+" is already used by "+PANIC_LOCK_TAKEN_COMBOS[normal]+"."
return typeof shortcutConflict==="function"?shortcutConflict(normal):""
}
function panicLockNoteCopy(){
if(!panicLockState.clearing)panicLockState.lastCopyAt=Date.now()
}
function panicLockShouldClearClipboard(settings,now){
if(settings.clipboard==="never")return false
if(settings.clipboard==="always")return true
return panicLockState.lastCopyAt>0&&now-panicLockState.lastCopyAt<=settings.recentMinutes*60000
}
function panicLockWatchClipboard(){
document.addEventListener("copy",panicLockNoteCopy,true)
document.addEventListener("cut",panicLockNoteCopy,true)
const clipboard=typeof navigator!=="undefined"?navigator.clipboard:null
if(!clipboard)return
;["writeText","write"].forEach((name)=>{
if(typeof clipboard[name]!=="function"||clipboard[name].panicLockWatched)return
const original=clipboard[name].bind(clipboard)
if(name==="writeText")panicLockState.writeText=original
const watched=(...args)=>{panicLockNoteCopy();return original(...args)}
watched.panicLockWatched=true
try{clipboard[name]=watched}catch(error){}
})
}
function panicLockClearClipboard(){
panicLockState.clearing=true
const onCopy=(event)=>{if(event.clipboardData){event.clipboardData.setData("text/plain","");event.preventDefault();if(typeof event.stopImmediatePropagation==="function")event.stopImmediatePropagation()}}
document.addEventListener("copy",onCopy,true)
try{if(typeof document.execCommand==="function")document.execCommand("copy")}catch(error){}
document.removeEventListener("copy",onCopy,true)
panicLockState.clearing=false
const clipboard=typeof navigator!=="undefined"?navigator.clipboard:null
const writeText=panicLockState.writeText||(clipboard&&typeof clipboard.writeText==="function"?clipboard.writeText.bind(clipboard):null)
panicLockState.lastCopyAt=0
if(!writeText)return Promise.resolve(false)
try{return Promise.resolve(writeText("")).then(()=>true,()=>false)}catch(error){return Promise.resolve(false)}
}
function panicLockClosePreviews(){
let closed=0
const backdrop=document.getElementById("appModalBackdrop")
const guarded=typeof _modalOpts!=="undefined"&&_modalOpts&&typeof _modalOpts.onBeforeClose==="function"
if(backdrop&&!guarded&&typeof closeModal==="function"){closeModal(true);closed++}
if(document.getElementById("appContextMenu")&&typeof closeContextMenu==="function"){closeContextMenu();closed++}
if(typeof paletteState!=="undefined"&&paletteState&&paletteState.open&&typeof paletteClose==="function"){paletteClose();closed++}
return closed
}
function panicLockShowVeil(){
if(panicLockState.veil)return panicLockState.veil
const veil=document.createElement("div")
veil.className="panic-lock-veil"
veil.setAttribute("aria-hidden","true")
document.body.appendChild(veil)
if(document.documentElement&&document.documentElement.classList)document.documentElement.classList.add("panic-locked")
panicLockState.veil=veil
return veil
}
function panicLockRemoveVeil(){
if(panicLockState.veil)panicLockState.veil.remove()
panicLockState.veil=null
if(document.documentElement&&document.documentElement.classList)document.documentElement.classList.remove("panic-locked")
}
function panicLockFinish(){
panicLockRemoveVeil()
panicLockState.active=false
if(typeof idleOnUnlocked==="function")idleOnUnlocked()
else if(typeof idleState!=="undefined"&&idleState)idleState.locked=false
}
function panicLockShowCover(){
const veil=panicLockShowVeil()
veil.removeAttribute("aria-hidden")
veil.classList.add("is-cover")
veil.setAttribute("role","dialog")
const box=document.createElement("div")
box.className="panic-lock-cover glass-panel"
const title=document.createElement("div")
title.className="lock-title"
title.textContent="LOYA NG is hidden"
const text=document.createElement("div")
text.className="lock-subtitle"
text.textContent="No password is set, so this only covers the window and anyone can open it. Set a password in Settings > Security to make panic lock a real lock."
const button=document.createElement("button")
button.type="button"
button.className="lock-submit"
button.textContent="Show LOYA NG"
button.addEventListener("click",panicLockFinish)
box.append(title,text,button)
veil.appendChild(box)
button.focus()
}
function panicLockAlreadyLocked(){
const overlay=document.getElementById("lockOverlay")
return !!(overlay&&!overlay.classList.contains("hidden"))
}
function panicLock(){
if(panicLockState.active||panicLockAlreadyLocked())return Promise.resolve(false)
panicLockState.active=true
panicLockShowVeil()
const settings=panicLockSettings()
if(panicLockShouldClearClipboard(settings,Date.now()))panicLockClearClipboard()
panicLockClosePreviews()
if(typeof idleState!=="undefined"&&idleState)idleState.locked=true
const lockNow=()=>showLockScreen(panicLockFinish)
let call
try{call=Promise.resolve(bridgeCall("security.lock",[PANIC_LOCK_AUDIT_REASON]))}catch(error){call=Promise.reject(error)}
return call.then((locked)=>{
if(locked===false){panicLockShowCover();return false}
lockNow()
return true
}).catch(()=>{lockNow();return true})
}
function panicLockOnKeydown(event){
const settings=panicLockSettings()
if(!settings.combo||typeof shortcutMatches!=="function"||!shortcutMatches(event,settings.combo))return
if(event.target&&event.target.classList&&event.target.classList.contains("set-shortcut-input"))return
event.preventDefault()
event.stopPropagation()
panicLock()
}
function panicLockSheetText(combo){return combo||"Not set"}
function panicLockUpdateSheetRow(){
if(!panicLockState.sheetRow)return
panicLockState.sheetRow.keys=panicLockSheetText(panicLockSettings().combo)
const button=document.getElementById("btnPanicLock")
if(button)button.title="Panic lock"+(panicLockSettings().combo?" ("+panicLockSettings().combo+")":"")
}
function panicLockAddSheetRow(){
if(typeof APP_SHORTCUTS==="undefined"||!Array.isArray(APP_SHORTCUTS)||!APP_SHORTCUTS.length)return
const global=APP_SHORTCUTS.find((section)=>section.scope==="Global")||APP_SHORTCUTS[0]
panicLockState.sheetRow={keys:"",desc:"Panic lock: lock now, clear the clipboard and close previews (Settings, Extensions)"}
global.items.push(panicLockState.sheetRow)
panicLockUpdateSheetRow()
}
function panicLockElement(tag,className,text){
const element=document.createElement(tag)
if(className)element.className=className
if(text)element.textContent=text
return element
}
function panicLockSetStatus(box,message,isError){
const status=box.querySelector(".panic-lock-status")
if(!status)return
status.textContent=message
status.classList.toggle("error",!!isError)
}
function panicLockRenderSettings(){
const box=document.getElementById("setPanicLockBox")
if(!box||box.dataset.rendered==="1")return false
box.dataset.rendered="1"
const settings=panicLockSettings()
const comboRow=panicLockElement("div","set-row set-shortcut-row")
const comboInput=panicLockElement("input","set-input set-shortcut-input panic-lock-combo")
comboInput.type="text"
comboInput.readOnly=true
comboInput.setAttribute("aria-label","Panic lock key")
const reset=panicLockElement("button","set-btn","Reset")
reset.type="button"
const showCombo=(combo)=>{comboInput.dataset.combo=combo;comboInput.value=panicLockSheetText(combo);reset.disabled=combo===PANIC_LOCK_DEFAULT_COMBO}
showCombo(settings.combo)
comboRow.append(panicLockElement("span","","Panic lock key"),comboInput,reset)
const clipboardRow=panicLockElement("div","set-row")
const select=panicLockElement("select","set-select panic-lock-clipboard")
select.setAttribute("aria-label","Clipboard on panic lock")
PANIC_LOCK_CLIPBOARD_MODES.forEach((mode)=>{const option=panicLockElement("option","",mode.label);option.value=mode.id;select.appendChild(option)})
select.value=settings.clipboard
clipboardRow.append(panicLockElement("span","","Clipboard"),select)
const passwordNote=panicLockElement("p","set-info panic-lock-password","")
box.append(panicLockElement("div","set-box-title","Panic Lock"),panicLockElement("p","set-info","The lock button in the title bar or the panic key locks LOYA NG at once through the same lock as Settings > Security. It blurs the window first, closes previews and menus that show content, and clears the clipboard. Editors with unsaved changes stay open under the lock. The key works only while LOYA NG has focus."),comboRow,clipboardRow,passwordNote,panicLockElement("p","set-info","Click the key box and press a new combination. Backspace turns the key off, Esc cancels."),panicLockElement("div","set-status panic-lock-status",""))
const save=(changes,message)=>{const saved=panicLockSaveSettings(changes);showCombo(saved.combo);select.value=saved.clipboard;panicLockSetStatus(box,message,false)}
comboInput.addEventListener("focus",()=>{comboInput.classList.add("recording");comboInput.value="Press keys..."})
comboInput.addEventListener("blur",()=>{comboInput.classList.remove("recording");comboInput.value=panicLockSheetText(comboInput.dataset.combo)})
comboInput.addEventListener("keydown",(event)=>{
event.preventDefault()
event.stopPropagation()
if(event.key==="Escape"){comboInput.blur();return}
if((event.key==="Backspace"||event.key==="Delete")&&!event.ctrlKey&&!event.altKey){save({combo:""},"Panic key turned off.");comboInput.blur();return}
const combo=typeof shortcutFromEvent==="function"?shortcutFromEvent(event):""
if(!combo)return
const problem=panicLockComboProblem(typeof shortcutNormalize==="function"?shortcutNormalize(combo)||combo:combo)
if(problem){panicLockSetStatus(box,problem,true);return}
save({combo:shortcutNormalize(combo)},"Saved.")
comboInput.blur()
})
reset.addEventListener("click",()=>save({combo:PANIC_LOCK_DEFAULT_COMBO},"Saved."))
select.addEventListener("change",()=>save({clipboard:select.value},"Saved."))
if(typeof bridgeCall==="function")Promise.resolve().then(()=>bridgeCall("security.status")).then((status)=>{
passwordNote.textContent=status&&status.pin_set?"A password is set, so panic lock asks for it to open LOYA NG again.":"No password is set. Panic lock still covers the window and clears the clipboard, but anyone can uncover it. Set a password in Settings > Security to make it a real lock."
}).catch(()=>{})
return true
}
function initPanicLock(){
panicLockWatchClipboard()
window.addEventListener("keydown",panicLockOnKeydown,true)
const button=document.getElementById("btnPanicLock")
if(button)button.addEventListener("click",()=>panicLock())
panicLockAddSheetRow()
panicLockRenderSettings()
document.addEventListener("loya:page-shown",(event)=>{if(event.detail&&event.detail.page==="settings")panicLockRenderSettings()})
}
if(typeof module!=="undefined"&&module.exports)module.exports={panicLock,panicLockSettings,panicLockSaveSettings,panicLockComboProblem,panicLockShouldClearClipboard,panicLockClosePreviews,panicLockRenderSettings,initPanicLock,panicLockState}
else if(typeof document!=="undefined"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",initPanicLock)
else initPanicLock()
}
