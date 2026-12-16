const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","panic-lock.js")
const SHORTCUTS=read("UI","js","components","shortcuts.js")
const MAIN=read("UI","windows","main.html")
const SETTINGS_HTML=read("UI","pages","settings.html")
const CSS=read("UI","css","panic-lock.css")
function classes(initial){const set=new Set(initial||[]);return {add:(name)=>set.add(name),remove:(name)=>set.delete(name),contains:(name)=>set.has(name),toggle:(name,on)=>{if(on===undefined?!set.has(name):on)set.add(name);else set.delete(name)}}}
function makeElement(tag){
const element={tag,className:"",attributes:{},children:[],listeners:{},dataset:{},textContent:"",value:"",parent:null,focused:false,
get classList(){if(!this._classes){this._classes=classes(String(this.className).split(" ").filter(Boolean))}return this._classes},
setAttribute(name,value){this.attributes[name]=String(value)},removeAttribute(name){delete this.attributes[name]},
append(...nodes){nodes.forEach((node)=>this.appendChild(node))},appendChild(node){node.parent=this;this.children.push(node);return node},
remove(){if(this.parent){this.parent.children=this.parent.children.filter((child)=>child!==this);this.parent=null}},
addEventListener(type,handler){this.listeners[type]=handler},focus(){this.focused=true},
querySelector(selector){const name=selector.replace(/^\./,"");const walk=(node)=>{for(const child of node.children){if(String(child.className).split(" ").includes(name))return child;const found=walk(child);if(found)return found}return null};return walk(this)}}
return element
}
function load(options){
const settings=options||{}
const calls=[]
const lockScreens=[]
const commands=[]
const writes=[]
const store={}
const body=makeElement("body")
const overlay=makeElement("div")
overlay.className=settings.overlayVisible?"lock-overlay":"lock-overlay hidden"
const panicButton=makeElement("button")
const settingsBox=makeElement("div")
const modal=settings.modal?makeElement("div"):null
const listeners={document:{},window:{}}
const root={classList:classes()}
const document={readyState:"complete",body,documentElement:root,
getElementById:(id)=>id==="lockOverlay"?overlay:id==="btnPanicLock"?panicButton:id==="appModalBackdrop"?(context.modalOpen?modal:null):id==="setPanicLockBox"&&settings.settingsBox?settingsBox:null,
createElement:makeElement,querySelectorAll:()=>[],
addEventListener:(type,handler)=>{(listeners.document[type]=listeners.document[type]||[]).push(handler)},
removeEventListener:(type,handler)=>{listeners.document[type]=(listeners.document[type]||[]).filter((other)=>other!==handler)},
execCommand:(name)=>{commands.push(name);(listeners.document[name]||[]).slice().forEach((handler)=>handler({clipboardData:{setData:(type,value)=>writes.push(["setData",type,value])},preventDefault(){}}));return true}}
const clipboard={writeText:(text)=>{writes.push(["writeText",text]);return Promise.resolve()}}
const context={document,console,Promise,Date,JSON,Object,Array,String,Number,Set,Map,setTimeout,clearTimeout,
module:{exports:{}},navigator:{clipboard},localStorage:{getItem:(key)=>Object.prototype.hasOwnProperty.call(store,key)?store[key]:null,setItem:(key,value)=>{store[key]=String(value)}},
window:{addEventListener:(type,handler,capture)=>{listeners.window[type]={handler,capture}}},
modalOpen:!!settings.modal,
bridgeCall:(method,args)=>{calls.push({method,args,veil:!!body.children.find((child)=>String(child.className).includes("panic-lock-veil")),cleared:commands.length});if(method==="security.status")return Promise.resolve({pin_set:settings.pinSet!==false});if(settings.bridgeFails)return Promise.reject(new Error("bridge down"));return Promise.resolve(settings.locked===undefined?true:settings.locked)},
showLockScreen:(onUnlock)=>{lockScreens.push(onUnlock)},
idleState:{locked:false},
idleOnUnlocked:()=>{context.idleUnlocks=(context.idleUnlocks||0)+1;context.idleState.locked=false},
closeModal:(force)=>{context.modalClosed=force;context.modalOpen=false},
_modalOpts:settings.guardedModal?{onBeforeClose:()=>false}:{}}
if(settings.storedSettings)store["loya.panicLock"]=JSON.stringify(settings.storedSettings)
vm.createContext(context)
vm.runInContext(SHORTCUTS,context,{filename:"shortcuts.js"})
vm.runInContext(SOURCE+"\n;this.__panic=module.exports",context,{filename:"panic-lock.js"})
return {api:context.__panic,context,calls,lockScreens,commands,writes,store,body,overlay,panicButton,settingsBox,listeners,root}
}
const flush=()=>new Promise((resolve)=>setTimeout(resolve,0))
const veilOf=(env)=>env.body.children.find((child)=>String(child.className).includes("panic-lock-veil"))
async function main(){
{
const env=load()
const settings=env.api.panicLockSettings()
check("default key is Ctrl+Shift+Q",settings.combo==="Ctrl+Shift+Q",settings.combo)
check("default clipboard mode is always clear",settings.clipboard==="always",settings.clipboard)
check("Ctrl+Shift+L is refused, the chain diagram uses it",/auto-layout/.test(env.api.panicLockComboProblem("Ctrl+Shift+L")))
check("Ctrl+Shift+F12 is refused, Team chat panic uses it",/Team chat/.test(env.api.panicLockComboProblem("Ctrl+Shift+F12")))
check("Ctrl+C is refused as a reserved key",!!env.api.panicLockComboProblem("Ctrl+C"))
check("a plain letter is refused",!!env.api.panicLockComboProblem("Q"))
check("Ctrl+Shift+Q is accepted",env.api.panicLockComboProblem("Ctrl+Shift+Q")==="")
const saved=env.api.panicLockSaveSettings({combo:"Ctrl+Alt+P",clipboard:"recent"})
check("saved settings come back",saved.combo==="Ctrl+Alt+P"&&saved.clipboard==="recent",JSON.stringify(saved))
check("settings are kept under loya.panicLock",JSON.parse(env.store["loya.panicLock"]).combo==="Ctrl+Alt+P")
}
{
const env=load({storedSettings:{combo:"Ctrl+C",clipboard:"sometimes"}})
const settings=env.api.panicLockSettings()
check("a stored reserved key falls back to the default",settings.combo==="Ctrl+Shift+Q",settings.combo)
check("a stored unknown clipboard mode falls back to always",settings.clipboard==="always")
const off=load({storedSettings:{combo:""}})
check("an empty stored key keeps the key off",off.api.panicLockSettings().combo==="")
}
{
const env=load()
const now=Date.now()
const state=env.api.panicLockState
check("always clears with no copy",env.api.panicLockShouldClearClipboard({clipboard:"always",recentMinutes:10},now)===true)
check("never leaves the clipboard",env.api.panicLockShouldClearClipboard({clipboard:"never",recentMinutes:10},now)===false)
state.lastCopyAt=0
check("recent with no LOYA copy leaves the clipboard",env.api.panicLockShouldClearClipboard({clipboard:"recent",recentMinutes:10},now)===false)
state.lastCopyAt=now-5*60000
check("recent clears after a copy 5 minutes ago",env.api.panicLockShouldClearClipboard({clipboard:"recent",recentMinutes:10},now)===true)
state.lastCopyAt=now-11*60000
check("recent leaves a copy 11 minutes old",env.api.panicLockShouldClearClipboard({clipboard:"recent",recentMinutes:10},now)===false)
}
{
const env=load({modal:true})
const result=await env.api.panicLock()
check("panic lock returns true when locked",result===true)
const lockCalls=env.calls.filter((call)=>call.method==="security.lock")
check("panic lock calls the same security.lock path once",lockCalls.length===1,JSON.stringify(env.calls))
check("the lock is audited with the panic_lock reason",lockCalls[0]&&lockCalls[0].args[0]==="panic_lock")
check("the veil is up before the lock call",lockCalls[0]&&lockCalls[0].veil)
check("the clipboard is cleared before the lock call",lockCalls[0]&&lockCalls[0].cleared===1)
check("the clipboard copy handler writes an empty text",env.writes.some((write)=>write[0]==="setData"&&write[2]===""))
check("the async clipboard is written empty",env.writes.some((write)=>write[0]==="writeText"&&write[1]===""))
check("a modal with no unsaved guard is closed",env.context.modalClosed===true)
check("the lock screen is shown",env.lockScreens.length===1)
check("the window content is blurred",env.root.classList.contains("panic-locked"))
check("idle lock does not stack a second lock",env.context.idleState.locked===true)
const again=await env.api.panicLock()
check("a second panic while locking does nothing",again===false&&env.calls.filter((call)=>call.method==="security.lock").length===1)
env.lockScreens[0]()
check("unlock removes the veil",!veilOf(env)&&!env.root.classList.contains("panic-locked"))
check("unlock reloads the page like the idle unlock",env.context.idleUnlocks===1&&env.context.idleState.locked===false)
check("panic lock can run again after unlock",env.api.panicLockState.active===false)
}
{
const env=load({modal:true,guardedModal:true})
await env.api.panicLock()
check("a modal with unsaved changes stays open under the lock",env.context.modalClosed===undefined)
}
{
const env=load({locked:false})
const result=await env.api.panicLock()
check("no password: returns false",result===false)
check("no password: no lock screen",env.lockScreens.length===0)
const veil=veilOf(env)
check("no password: the content stays covered",!!veil&&veil.classList.contains("is-cover"))
const cover=veil&&veil.querySelector(".panic-lock-cover")
const button=cover&&cover.children.find((child)=>child.tag==="button")
check("no password: the cover says no password is set",!!cover&&cover.children.some((child)=>/No password is set/.test(child.textContent)))
if(button)button.listeners.click()
check("no password: Show LOYA NG removes the cover",!veilOf(env)&&env.api.panicLockState.active===false)
}
{
const env=load({bridgeFails:true})
const result=await env.api.panicLock()
check("a failed lock call still shows the lock screen (fail closed)",result===true&&env.lockScreens.length===1)
}
{
const env=load({overlayVisible:true})
const result=await env.api.panicLock()
check("an app that is already locked is not locked again",result===false&&env.calls.length===0)
}
{
const env=load({storedSettings:{clipboard:"never"}})
await env.api.panicLock()
check("clipboard never: the clipboard is not touched",env.commands.length===0&&!env.writes.length)
}
{
const env=load({settingsBox:true,pinSet:false})
env.api.initPanicLock()
const handler=env.listeners.window.keydown
check("the key is listened for in the capture phase",!!handler&&handler.capture===true)
let stopped=false
const event=(key,code,ctrl,shift)=>({key,code,ctrlKey:ctrl,shiftKey:shift,altKey:false,metaKey:false,target:{classList:classes()},preventDefault(){},stopPropagation(){stopped=true}})
const recording=event("Q","KeyQ",true,true)
recording.target={classList:classes(["set-shortcut-input"])}
handler.handler(recording)
check("a key recorder box gets the key instead of a lock",env.calls.filter((call)=>call.method==="security.lock").length===0)
handler.handler(event("a","KeyA",true,true))
check("another key does not lock",env.calls.filter((call)=>call.method==="security.lock").length===0)
handler.handler(event("Q","KeyQ",true,true))
await flush()
check("Ctrl+Shift+Q locks",env.calls.filter((call)=>call.method==="security.lock").length===1&&stopped)
check("the title bar button is wired",typeof env.panicButton.listeners.click==="function")
check("the settings box is rendered",env.settingsBox.dataset.rendered==="1"&&env.settingsBox.children.some((child)=>child.textContent==="Panic Lock"))
await flush()
const note=env.settingsBox.querySelector(".panic-lock-password")
check("settings say when no password is set",!!note&&/No password is set/.test(note.textContent),note&&note.textContent)
check("a second render does nothing",env.api.panicLockRenderSettings()===false)
}
{
const scripts=[...MAIN.matchAll(/<script src="([^"]+)"/g)].map((match)=>match[1])
const at=(name)=>scripts.indexOf("../js/components/"+name)
check("panic-lock.js is loaded once",scripts.filter((src)=>src.endsWith("/panic-lock.js")).length===1)
check("panic-lock.js loads after lock-screen.js and shortcuts.js",at("panic-lock.js")>at("lock-screen.js")&&at("panic-lock.js")>at("shortcuts.js"))
const sheets=[...MAIN.matchAll(/<link rel="stylesheet" href="([^"]+)"/g)].map((match)=>match[1])
check("glass.css stays the last sheet",sheets[sheets.length-1]==="../css/glass.css")
check("panic-lock.css is linked before the flow and chains sheets",sheets.indexOf("../css/panic-lock.css")>=0&&sheets.indexOf("../css/panic-lock.css")<sheets.indexOf("../css/flow-editor.css"))
check("the title bar has the panic lock button",/id="btnPanicLock"/.test(MAIN))
check("the settings page has the panic lock box",/id="setPanicLockBox"/.test(SETTINGS_HTML))
check("panic lock never calls the lower lock calls directly",!/set_locked|lock_now/.test(SOURCE))
check("no dashes in the panic lock files",!/[–—]/.test(SOURCE+CSS))
check("one CSS rule per line",CSS.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
}
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
