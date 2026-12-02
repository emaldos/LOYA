const toolsHotkeyState={table:{},bound:false,lastLoad:0}
const TOOLS_HOTKEY_BLOCKING_LAYERS=".confirm-overlay,.pf-card-layer,.modal-overlay,.app-modal-backdrop"
const TOOLS_HOTKEY_BLOCKING_FOCUS=".xterm,.tl-hk-input"
function toolsHotkeyEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function toolsHotkeyTable(tools){
const table={}
;(Array.isArray(tools)?tools:[]).forEach((tool)=>{if(tool&&!tool.hidden&&tool.hotkey&&!table[tool.hotkey])table[tool.hotkey]=tool})
return table
}
function toolsHotkeyRebuild(){toolsHotkeyState.table=typeof LoyaTools!=="undefined"&&LoyaTools?toolsHotkeyTable(LoyaTools.list()):{}}
function toolsHotkeyLoad(){
if(typeof LoyaTools==="undefined"||!LoyaTools)return
const now=Date.now()
if(now-toolsHotkeyState.lastLoad<5000)return
toolsHotkeyState.lastLoad=now
LoyaTools.load(false).catch(()=>null)
}
function toolsHotkeyInside(node,selector){return !!(node&&typeof node.closest==="function"&&node.closest(selector))}
function toolsHotkeyBlocked(event){
if(typeof document==="undefined")return true
const lock=document.getElementById("lockOverlay")
if(lock&&!lock.classList.contains("hidden"))return true
if(document.querySelector(TOOLS_HOTKEY_BLOCKING_LAYERS))return true
const palette=document.getElementById("paletteOverlay")
if(palette&&!palette.classList.contains("hidden"))return true
return toolsHotkeyInside(document.activeElement,TOOLS_HOTKEY_BLOCKING_FOCUS)||toolsHotkeyInside(event.target,TOOLS_HOTKEY_BLOCKING_FOCUS)
}
function toolsHotkeyDispatch(event){
if(!event||event.defaultPrevented||event.repeat||event.isComposing)return false
if(typeof LoyaTools==="undefined"||!LoyaTools||typeof shortcutFromEvent!=="function")return false
if(!LoyaTools.loaded()){toolsHotkeyLoad();return false}
if(LoyaTools.settings().hotkeys_enabled===false)return false
const combo=shortcutFromEvent(event)
const tool=combo?toolsHotkeyState.table[combo]:null
if(!tool||toolsHotkeyBlocked(event))return false
event.preventDefault()
LoyaTools.launch(tool,{via:"hotkey"})
return true
}
function toolsHotkeyRecorderKey(event,toolId,context){
if(!event||event.isComposing)return {action:"ignore"}
const plain=!event.ctrlKey&&!event.altKey&&!event.metaKey&&!event.shiftKey
if(event.key==="Escape"&&plain)return {action:"cancel"}
if((event.key==="Backspace"||event.key==="Delete")&&plain)return {action:"clear",combo:"",conflict:{level:"",message:"",combo:""}}
if(event.key==="Tab"&&!event.ctrlKey&&!event.altKey&&!event.metaKey)return {action:"ignore"}
const raw=typeof shortcutFromEvent==="function"?shortcutFromEvent(event):""
if(!raw)return {action:"wait"}
const conflict=toolsHotkeyConflict(raw,toolId,context)
if(conflict.level==="error")return {action:"refuse",combo:conflict.combo,conflict}
return {action:"set",combo:conflict.combo,conflict}
}
function toolsHotkeyAttachRecorder(input,options){
const settings=Object.assign({toolId:"",value:"",context:null,onChange:null,onCancel:null},options||{})
let saved=String(settings.value||"")
input.readOnly=true
input.value=saved
input.addEventListener("keydown",(event)=>{
const result=toolsHotkeyRecorderKey(event,settings.toolId,settings.context||undefined)
if(result.action==="ignore")return
event.preventDefault()
event.stopPropagation()
if(result.action==="wait")return
if(result.action==="cancel"){input.value=saved;if(typeof settings.onCancel==="function")settings.onCancel(saved);return}
if(result.action==="set"||result.action==="clear"){saved=result.combo;input.value=saved}
if(typeof settings.onChange==="function")settings.onChange(Object.assign({value:saved},result))
})
return {get value(){return saved},set value(next){saved=String(next||"");input.value=saved}}
}
function toolsShortcutSheetItems(){
if(typeof LoyaTools==="undefined"||!LoyaTools)return []
const rows=[{keys:"@alias  then Enter",desc:"Start a tool from the terminal; @@ sends a plain @"}]
if(LoyaTools.settings().hotkeys_enabled===false)return rows
LoyaTools.list().filter((tool)=>tool&&!tool.hidden&&tool.hotkey).sort((first,second)=>String(first.name||"").toLowerCase().localeCompare(String(second.name||"").toLowerCase())).forEach((tool)=>rows.push({keys:toolsHotkeyEscape(tool.hotkey),desc:toolsHotkeyEscape("Launch "+tool.name+" (@"+tool.alias+")")}))
return rows
}
function initToolsHotkeys(){
if(toolsHotkeyState.bound||typeof LoyaTools==="undefined"||!LoyaTools)return
toolsHotkeyState.bound=true
LoyaTools.onChange(toolsHotkeyRebuild)
toolsHotkeyRebuild()
window.addEventListener("keydown",toolsHotkeyDispatch)
document.addEventListener("loya:page-shown",()=>{if(!LoyaTools.loaded())toolsHotkeyLoad()})
toolsHotkeyLoad()
}
