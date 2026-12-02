const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const shortcutsSource=read("UI","js","components","shortcuts.js")
function element(classes,closestMatches){
const list=new Set(classes||[])
return {classList:{contains:(name)=>list.has(name),add:(name)=>list.add(name),remove:(name)=>list.delete(name)},closest:(selector)=>selector.split(",").some((one)=>(closestMatches||[]).includes(one.trim()))?{}:null}
}
function world(){
const state={layers:false,lock:element(["hidden"]),palette:element(["hidden"]),active:element([],[]),listeners:{},documentListeners:{},launches:[],settings:{hotkeys_enabled:true},loaded:true,loads:0,changes:[]}
const tools=[{id:"b_nmap",name:"Nmap",alias:"nmap",hotkey:"Alt+Shift+N"},{id:"b_burp",name:"<b>Burp</b>",alias:"burp",hotkey:"Ctrl+Alt+Shift+B"},{id:"b_hidden",name:"Hidden",alias:"hidden",hotkey:"Alt+Shift+H",hidden:true},{id:"b_none",name:"None",alias:"none",hotkey:""}]
const context={console,Date,Promise,
window:{addEventListener:(type,listener,capture)=>{state.listeners[type]={listener,capture:!!capture}}},
document:{getElementById:(id)=>id==="lockOverlay"?state.lock:id==="paletteOverlay"?state.palette:null,querySelector:()=>state.layers?{}:null,get activeElement(){return state.active},addEventListener:(type,listener)=>{state.documentListeners[type]=listener}},
LoyaTools:{loaded:()=>state.loaded,load:()=>{state.loads++;return Promise.resolve({})},settings:()=>state.settings,list:()=>tools,onChange:(listener)=>{state.changes.push(listener);return ()=>{}},launch:(tool,options)=>{state.launches.push([tool.id,options.via]);return Promise.resolve({started:true})}}}
vm.createContext(context)
vm.runInContext(shortcutsSource.slice(shortcutsSource.indexOf("const SHORTCUT_MODIFIER_KEYS"),shortcutsSource.indexOf("function shortcutSheetSections")),context)
vm.runInContext(read("UI","js","components","tools-model.js"),context,{filename:"tools-model.js"})
vm.runInContext(read("UI","js","components","tools-hotkeys.js"),context,{filename:"tools-hotkeys.js"})
vm.runInContext("initToolsHotkeys()",context)
return {state,context,run:(code)=>vm.runInContext(code,context)}
}
function keyEvent(extra){
const event=Object.assign({key:"n",code:"KeyN",altKey:true,shiftKey:true,ctrlKey:false,metaKey:false,repeat:false,isComposing:false,defaultPrevented:false,target:null},extra||{})
event.preventDefault=()=>{event.defaultPrevented=true}
event.stopPropagation=()=>{event.stopped=true}
return event
}
const w=world()
check("init: keydown on window in the bubble phase",w.state.listeners.keydown&&w.state.listeners.keydown.capture===false)
check("init: subscribes to cache changes",w.state.changes.length===1)
const fire=(extra)=>{const event=keyEvent(extra);const handled=w.state.listeners.keydown.listener(event);return {handled,prevented:event.defaultPrevented}}
let outcome=fire()
eq("dispatch: a match launches the tool",[outcome.handled,outcome.prevented,w.state.launches],[true,true,[["b_nmap","hotkey"]]])
eq("dispatch: modifier order from the event",[fire({key:"B",code:"KeyB",ctrlKey:true,altKey:true,shiftKey:true}).handled,w.state.launches.slice(-1)[0]],[true,["b_burp","hotkey"]])
const count=()=>w.state.launches.length
let before=count()
eq("dispatch: repeat is ignored",[fire({repeat:true}).handled,count()],[false,before])
eq("dispatch: defaultPrevented is ignored",[fire({defaultPrevented:true}).handled,count()],[false,before])
eq("dispatch: composition is ignored",[fire({isComposing:true}).handled,count()],[false,before])
eq("dispatch: no match is left alone",[fire({key:"q",code:"KeyQ"}).handled,fire({key:"q",code:"KeyQ"}).prevented],[false,false])
eq("dispatch: hidden tools have no hot key",[fire({key:"h",code:"KeyH"}).handled,count()],[false,before])
w.state.active=element([],[".xterm"])
eq("dispatch: focus inside .xterm is ignored",[fire().handled,count()],[false,before])
w.state.active=element([],[])
eq("dispatch: event from inside .xterm is ignored",[fire({target:element([],[".xterm"])}).handled,count()],[false,before])
w.state.active=element([],[".tl-hk-input"])
eq("dispatch: the recorder is ignored",[fire().handled,count()],[false,before])
w.state.active=element([],[])
w.state.layers=true
eq("dispatch: an open card, confirm or modal blocks it",[fire().handled,fire().prevented,count()],[false,false,before])
w.state.layers=false
w.state.lock.classList.remove("hidden")
eq("dispatch: the lock overlay blocks it",[fire().handled,count()],[false,before])
w.state.lock.classList.add("hidden")
w.state.palette.classList.remove("hidden")
eq("dispatch: the open palette blocks it",[fire().handled,count()],[false,before])
w.state.palette.classList.add("hidden")
w.state.settings={hotkeys_enabled:false}
eq("dispatch: disabled setting",[fire().handled,count()],[false,before])
w.state.settings={hotkeys_enabled:true}
eq("dispatch: works again after all blockers are gone",[fire().handled,count()],[true,before+1])
w.state.loaded=false
const loadsBefore=w.state.loads
eq("dispatch: an empty cache loads instead of launching",[fire().handled,count(),w.state.loads>=loadsBefore],[false,before+1,true])
w.state.loaded=true
const record=(extra,toolId)=>{w.context.__event=keyEvent(extra);return w.run("toolsHotkeyRecorderKey(__event,"+JSON.stringify(toolId||"t_new")+")")}
eq("recorder: Escape cancels",record({key:"Escape",code:"Escape",altKey:false,shiftKey:false}).action,"cancel")
eq("recorder: Backspace clears",record({key:"Backspace",code:"Backspace",altKey:false,shiftKey:false}).action,"clear")
eq("recorder: Delete clears",record({key:"Delete",code:"Delete",altKey:false,shiftKey:false}).action,"clear")
eq("recorder: a modifier alone waits",record({key:"Shift",code:"ShiftLeft"}).action,"wait")
eq("recorder: a free combo is set",[record({key:"q",code:"KeyQ"}).action,record({key:"q",code:"KeyQ"}).combo],["set","Alt+Shift+Q"])
eq("recorder: a reserved combo is refused",record({key:"c",code:"KeyC",ctrlKey:true,altKey:false,shiftKey:false}).action,"refuse")
eq("recorder: another tool's key is refused",record({key:"n",code:"KeyN"}).conflict.message,"Already used by Nmap.")
eq("recorder: its own key is fine",record({key:"n",code:"KeyN"},"b_nmap").action,"set")
eq("recorder: a key without Ctrl or Alt is refused",record({key:"q",code:"KeyQ",altKey:false,shiftKey:false}).action,"refuse")
eq("recorder: AltGr warning keeps the key",[record({key:"q",code:"KeyQ",ctrlKey:true,altKey:true,shiftKey:false}).action,record({key:"q",code:"KeyQ",ctrlKey:true,altKey:true,shiftKey:false}).conflict.level],["set","warn"])
w.context.__input={value:"",readOnly:false,listeners:{},addEventListener(type,listener){this.listeners[type]=listener}}
w.context.__changes=[]
w.run("globalThis.__recorder=toolsHotkeyAttachRecorder(__input,{toolId:'t_new',value:'Alt+Shift+Z',onChange:(change)=>__changes.push([change.action,change.value])})")
const press=(extra)=>{const event=keyEvent(extra);w.context.__input.listeners.keydown(event);return event.defaultPrevented}
check("attach: read-only with the old value",w.context.__input.readOnly===true&&w.context.__input.value==="Alt+Shift+Z")
check("attach: keys are swallowed",press({key:"q",code:"KeyQ"}))
eq("attach: a free combo replaces the value",[w.context.__input.value,w.run("__recorder.value")],["Alt+Shift+Q","Alt+Shift+Q"])
press({key:"c",code:"KeyC",ctrlKey:true,altKey:false,shiftKey:false})
eq("attach: an error keeps the old value",w.context.__input.value,"Alt+Shift+Q")
press({key:"Backspace",code:"Backspace",altKey:false,shiftKey:false})
eq("attach: Backspace clears",w.context.__input.value,"")
eq("attach: changes reported",w.context.__changes,[["set","Alt+Shift+Q"],["refuse","Alt+Shift+Q"],["clear",""]])
check("attach: Tab moves focus as usual",!press({key:"Tab",code:"Tab",altKey:false,shiftKey:false}))
const rows=w.run("toolsShortcutSheetItems()")
eq("sheet: alias row then one row per visible hot key, sorted, escaped",rows,[{keys:"@alias  then Enter",desc:"Start a tool from the terminal; @@ sends a plain @"},{keys:"Ctrl+Alt+Shift+B",desc:"Launch &lt;b&gt;Burp&lt;/b&gt; (@burp)"},{keys:"Alt+Shift+N",desc:"Launch Nmap (@nmap)"}])
w.state.settings={hotkeys_enabled:false}
eq("sheet: hot key rows hidden when hot keys are off",w.run("toolsShortcutSheetItems().length"),1)
const sheet=new Function("toolsShortcutSheetItems",shortcutsSource.slice(0,shortcutsSource.indexOf("function shortcutSheetColumns"))+";return shortcutSheetSections()")
const withTools=sheet(()=>[{keys:"Alt+Shift+N",desc:"Launch Nmap"}])
eq("sheet: Tools section is appended last",[withTools[withTools.length-1].scope,withTools[withTools.length-1].items.length],["Tools",1])
check("sheet: no Tools section without rows",sheet(()=>[]).every((section)=>section.scope!=="Tools"))
check("sheet: no Tools section without the runtime",sheet(undefined).every((section)=>section.scope!=="Tools"))
check("sheet: APP_SHORTCUTS has no static Tools rows",!/scope:"Tools"/.test(shortcutsSource.slice(shortcutsSource.indexOf("const APP_SHORTCUTS"),shortcutsSource.indexOf("const SHORTCUT_MODIFIER_KEYS"))))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
