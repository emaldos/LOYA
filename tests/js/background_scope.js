const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const B=require("../../UI/js/components/background.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const DARK={"--bg":"#05060a","--text":"#eaf6ff","--text-dim":"#9fb3c8","--glass-bg":"rgba(255,255,255,0.06)","--accent-a":"#3b82f6","--accent-b":"#a855f7","--bg-blob-a":"#3b82f688","--bg-blob-b":"#a855f788"}
function fakeEngine(options){
const settings=options||{}
const frames=[]
const operations=[]
const attributes=Object.assign({"data-motion":"full"},settings.attributes||{})
let nextHandle=1
const root={getAttribute:(name)=>Object.prototype.hasOwnProperty.call(attributes,name)?attributes[name]:null,setAttribute:(name,value)=>{attributes[name]=String(value)},classList:{contains:()=>false}}
const makeSurface=(log)=>new Proxy({},{get:(target,key)=>{
if(Object.prototype.hasOwnProperty.call(target,key))return target[key]
if(key==="canvas")return undefined
if(key==="createLinearGradient"||key==="createRadialGradient")return ()=>({addColorStop(){}})
return ()=>{log.push(key)}
},set:(target,key,value)=>{target[key]=value;return true}})
const canvas={width:1,height:1,getContext:()=>makeSurface(operations)}
const layer={clientWidth:1280,clientHeight:720,style:{values:{},setProperty(name,value){this.values[name]=value},removeProperty(name){delete this.values[name]}}}
const view={devicePixelRatio:1,innerWidth:1280,innerHeight:720,requestAnimationFrame:(callback)=>{const handle=nextHandle++;frames.push({handle,callback});return handle},cancelAnimationFrame:(handle)=>{const index=frames.findIndex((frame)=>frame.handle===handle);if(index>=0)frames.splice(index,1)},addEventListener(){},removeEventListener(){},getComputedStyle:()=>({getPropertyValue:(name)=>DARK[name]||""})}
const page={documentElement:root,hidden:false,addEventListener(){},removeEventListener(){},getElementById:()=>null,querySelector:()=>null,createElement:()=>({})}
const engine=B.createBackgroundEngine({window:view,document:page,layer,canvas})
return {engine,frames,operations,attributes,layer,makeSurface}
}
check("a pin is cleaned: known style, six digit tint, nothing else",JSON.stringify(B.backgroundScopeNormalize({style:" Grid ",tint:"#EF4444",speed:3}))===JSON.stringify({style:"grid",tint:"#ef4444"})&&JSON.stringify(B.backgroundScopeNormalize({style:"plasma",tint:"#22c55e"}))===JSON.stringify({style:"",tint:"#22c55e"}))
check("an empty or junk pin is no pin",[null,undefined,7,"grid",{},{style:"plasma"},{tint:"red"},{style:"",tint:"#fff"}].every((value)=>B.backgroundScopeNormalize(value)===null))
check("a pin only swaps the style, the levels stay global",JSON.stringify(B.backgroundScopeSettings({style:"calm",intensity:35,speed:80,pointer:false},{style:"matrix",tint:""}))===JSON.stringify({style:"matrix",intensity:35,speed:80,pointer:false})&&B.backgroundScopeSettings(B.BACKGROUND_DEFAULTS,{style:"",tint:"#ef4444"})===B.BACKGROUND_DEFAULTS&&B.backgroundScopeSettings(B.BACKGROUND_DEFAULTS,null)===B.BACKGROUND_DEFAULTS)
const plain=B.backgroundPalette((name)=>DARK[name]||"")
const tinted=B.backgroundTintedPalette(plain,"#ef4444")
check("a tint recolors the scene and keeps the page colors",tinted.solid[0]==="rgba(239,68,68,1.000)"&&tinted.first.red===239&&tinted.second.red>tinted.first.green&&tinted.base===plain.base&&tinted.text===plain.text&&tinted.dim===plain.dim&&tinted.glowFirst.alpha===plain.glowFirst.alpha&&plain.solid[0]==="rgba(59,130,246,1.000)")
check("a bad tint leaves the palette alone",B.backgroundTintedPalette(plain,"red")===plain)
check("text contrast protection still runs on a tinted scene",B.backgroundSafeAlpha(tinted)>0&&B.backgroundSafeAlpha(tinted)<=1)
const one=fakeEngine()
one.engine.start()
check("without a pin the global choice shows",one.engine.status().style==="calm"&&one.engine.status().scope===null&&one.engine.scope()===null&&one.frames.length===0)
one.engine.setScope({style:"grid",tint:"#ef4444"})
check("a pin shows its style and the global choice is kept",one.engine.status().style==="grid"&&one.engine.status().settings.style==="calm"&&JSON.stringify(one.engine.scope())===JSON.stringify({style:"grid",tint:"#ef4444"})&&one.attributes["data-background"]==="grid")
check("a pinned canvas style starts exactly one loop",one.frames.length===1&&one.engine.status().looping)
check("the tint reaches the CSS layers of the background only",one.layer.style.values["--accent-a"]==="rgba(239,68,68,1.000)"&&/^rgba\(/.test(one.layer.style.values["--accent-b"])&&/^rgba\(239,68,68,0\.5/.test(one.layer.style.values["--bg-blob-a"])&&one.engine.palette().solid[0]==="rgba(239,68,68,1.000)")
one.engine.setScope({style:"matrix",tint:"#ef4444"})
one.engine.setScope({style:"constellation",tint:""})
check("switching pins never leaves two loops alive",one.frames.length===1&&one.engine.status().style==="constellation")
check("dropping the tint gives the theme colors back",!("--accent-a" in one.layer.style.values)&&!("--bg-blob-b" in one.layer.style.values)&&one.engine.palette().solid[0]==="rgba(59,130,246,1.000)")
one.engine.apply({style:"aurora",intensity:40})
check("changing the global choice under a pin keeps the pin on screen",one.engine.status().style==="constellation"&&one.engine.status().settings.style==="aurora"&&one.engine.status().strength===0.4)
const before=one.frames.length
check("the same pin again changes nothing",one.engine.setScope({style:"constellation"}).style==="constellation"&&one.frames.length===before)
one.engine.setScope(null)
check("clearing the pin falls back to the global choice and stops the loop",one.engine.status().style==="aurora"&&one.engine.status().scope===null&&one.frames.length===0&&one.attributes["data-background"]==="aurora")
one.engine.setScope({style:"",tint:"#22c55e"})
check("a tint only pin keeps the global style",one.engine.status().style==="aurora"&&one.engine.scope().tint==="#22c55e"&&one.layer.style.values["--accent-a"]==="rgba(34,197,94,1.000)")
one.engine.setScope(null)
const two=fakeEngine({attributes:{"data-motion":"reduce"}})
two.engine.start()
two.engine.setScope({style:"grid"})
check("Motion: Reduce keeps a pinned style still",two.frames.length===0&&two.engine.status().state==="static"&&two.engine.status().style==="grid")
const still=fakeEngine()
still.engine.start()
still.engine.apply({style:"constellation"})
still.engine.hold("locked")
const stillLog=[]
const stillCanvas={width:1,height:1,clientWidth:900,clientHeight:500,getContext:()=>still.makeSurface(stillLog)}
const framesBefore=still.frames.length
const painted=still.engine.paintStill(stillCanvas,{width:900,height:500})
check("one still frame is painted for the lock screen",painted==="constellation"&&stillCanvas.width===900&&stillCanvas.height===500&&stillLog.indexOf("arc")!==-1&&stillLog.indexOf("clearRect")!==-1)
check("the still frame starts no loop while the app is locked",still.frames.length===framesBefore&&still.frames.length===0&&still.engine.status().reason==="locked")
check("the still frame follows the pin",(still.engine.setScope({style:"grid"}),still.engine.paintStill(stillCanvas,{width:900,height:500}))==="grid")
check("a missing canvas paints nothing",still.engine.paintStill(null)===false&&still.engine.paintStill({})===false)
check("the status line says when a pin is showing",/pinned background/.test(B.backgroundStatusText({style:"grid",state:"running",reason:"",level:0,scope:{style:"grid",tint:""}}))&&B.backgroundStatusText({style:"grid",state:"running",reason:"",level:0,scope:null})==="Running.")
const engineSource=read("UI","js","components","background.js")
check("the engine still has no timers",!/setTimeout|setInterval/.test(engineSource))
const scopeSource=read("UI","js","components","background-scope.js")
function loadScope(options){
const settings=options||{}
const timers=[]
const calls=[]
const layerClasses=new Set()
const layer={classList:{add:(name)=>layerClasses.add(name),remove:(name)=>layerClasses.delete(name),contains:(name)=>layerClasses.has(name)}}
const shown=[]
const engine={current:null,setScope(value){this.current=value;shown.push(value?value.style+"|"+value.tint:"")},scope(){return this.current},palette:()=>({})}
const state={locked:!!settings.locked,motion:settings.motion||"full",page:"dashboard",bound:null,viewed:null}
const document={readyState:"loading",documentElement:{getAttribute:(name)=>name==="data-motion"?state.motion:null},getElementById:(id)=>id==="appBackground"?layer:id==="lockOverlay"?{classList:{contains:()=>!state.locked}}:null,querySelector:(selector)=>selector===".page.active"?{dataset:{page:state.page}}:null,addEventListener(){},createElement:()=>({})}
const context={window:{backgroundEngine:engine},document,setTimeout:(callback,delay)=>{timers.push({callback,delay});return timers.length},Date,Promise,console,bridgeCall:(name,args)=>{calls.push([name,args]);if(settings.fail)return Promise.reject(new Error("locked"));if(name==="theme.background_scopes")return Promise.resolve({scopes:settings.scopes||{}});if(name==="targets.list_workspaces")return Promise.resolve(settings.workspaces||[{id:"default",name:"Default",active:true},{id:"acme",name:"ACME",active:false}]);if(name==="theme.set_background_scope")return Promise.resolve({scopes:{[args[0]+":"+args[1]]:args[2]}});return Promise.resolve(null)},termActiveBinding:()=>state.bound,projectsState:{get current(){return state.viewed}},module:{exports:{}}}
vm.createContext(context)
vm.runInContext(scopeSource,context)
return {api:context.module.exports,context,timers,calls,layerClasses,shown,engine,state,runTimers(){timers.splice(0).forEach((timer)=>timer.callback())}}
}
const pure=loadScope().api
check("keys need a known kind and a safe id",pure.backgroundScopeKey("workspace","default")==="workspace:default"&&pure.backgroundScopeKey("project","pj_0123456789abcdef")==="project:pj_0123456789abcdef"&&pure.backgroundScopeKey("workspace",7)==="workspace:7"&&["","a b","../x","x".repeat(81),null,undefined].every((id)=>pure.backgroundScopeKey("workspace",id)==="")&&pure.backgroundScopeKey("team","x")==="")
const SCOPES={"workspace:default":{style:"aurora",tint:"#3b82f6"},"workspace:acme":{style:"grid",tint:"#ef4444"},"project:pj_1":{style:"matrix",tint:""},"project:pj_2":{style:"",tint:"#22c55e"},"project:pj_bad":{style:"plasma",tint:"oops"}}
const pick=(context)=>{const value=pure.backgroundScopePick(SCOPES,context);return value?value.style+"|"+value.tint+"|"+value.keys.join(","):""}
check("no pin means the global choice",pure.backgroundScopePick({},{workspaceId:"default"})===null&&pure.backgroundScopePick(SCOPES,{workspaceId:"lab"})===null&&pure.backgroundScopePick(null,{})===null)
check("the active workspace pin applies",pick({workspaceId:"default"})==="aurora|#3b82f6|workspace:default"&&pick({workspaceId:"acme"})==="grid|#ef4444|workspace:acme")
check("the bound project wins over the workspace and borrows what it lacks",pick({workspaceId:"default",boundProjectUid:"pj_1"})==="matrix|#3b82f6|project:pj_1,workspace:default"&&pick({workspaceId:"acme",boundProjectUid:"pj_2"})==="grid|#22c55e|project:pj_2,workspace:acme")
check("the project being viewed wins over the bound one",pick({workspaceId:"default",boundProjectUid:"pj_1",viewedProjectUid:"pj_2"})==="matrix|#22c55e|project:pj_2,project:pj_1")
check("a project without a pin or with a damaged one falls back",pick({workspaceId:"acme",boundProjectUid:"pj_none"})==="grid|#ef4444|workspace:acme"&&pick({workspaceId:"acme",viewedProjectUid:"pj_bad"})==="grid|#ef4444|workspace:acme")
;(async()=>{
const live=loadScope({scopes:SCOPES})
await live.api.backgroundScopeLoad()
check("after loading, the active workspace pin fades in: out first, one swap, then in",live.layerClasses.has("background-swapping")&&live.shown.length===0&&live.timers.length===1&&live.timers[0].delay===live.api.BACKGROUND_SCOPE_FADE_MILLISECONDS)
live.runTimers()
check("the swap happens while the layer is invisible",live.shown.join(";")==="aurora|#3b82f6"&&!live.layerClasses.has("background-swapping"))
live.api.backgroundScopeSync()
check("the same pin again does not fade or swap",live.timers.length===0&&live.shown.length===1&&!live.layerClasses.has("background-swapping"))
live.state.bound={uid:"pj_1"}
live.api.backgroundScopeSync()
live.state.bound=null
live.state.page="projects"
live.state.viewed={uid:"pj_2"}
live.api.backgroundScopeSync()
live.runTimers()
check("two quick switches end on the last one with a single swap",live.shown.join(";")==="aurora|#3b82f6;aurora|#22c55e"&&!live.layerClasses.has("background-swapping"))
live.state.page="dashboard"
live.api.backgroundScopeSync()
live.runTimers()
check("leaving the project page goes back to the workspace pin",live.shown[live.shown.length-1]==="aurora|#3b82f6")
const calm=loadScope({scopes:{}})
await calm.api.backgroundScopeLoad()
check("with nothing pinned nothing fades and the engine is not touched",calm.timers.length===0&&calm.shown.length===0&&!calm.layerClasses.has("background-swapping"))
const reduce=loadScope({scopes:SCOPES,motion:"reduce"})
await reduce.api.backgroundScopeLoad()
check("Motion: Reduce swaps at once without a fade",reduce.shown.join(";")==="aurora|#3b82f6"&&reduce.timers.length===0&&!reduce.layerClasses.has("background-swapping"))
const locked=loadScope({scopes:SCOPES,locked:true})
check("nothing is asked from the bridge while the app is locked",await locked.api.backgroundScopeLoad()===false&&locked.calls.length===0)
const refused=loadScope({scopes:SCOPES,fail:true})
check("a refused load leaves the global choice",await refused.api.backgroundScopeLoad()===false&&refused.shown.length===0&&refused.api.backgroundScopeState.loaded===false)
const saver=loadScope({scopes:{}})
await saver.api.backgroundScopeLoad()
await saver.api.backgroundScopeSave("workspace","default",{style:"grid",tint:"#EF4444",speed:9})
const sent=saver.calls.find((call)=>call[0]==="theme.set_background_scope")
check("saving sends the kind, the id and a clean pin",JSON.stringify(sent[1])===JSON.stringify(["workspace","default",{style:"grid",tint:"#ef4444"}])&&saver.api.backgroundScopeState.scopes["workspace:default"].style==="grid")
await saver.api.backgroundScopeSave("workspace","default",null)
check("clearing sends no pin",saver.calls.filter((call)=>call[0]==="theme.set_background_scope")[1][1][2]===null)
let rejected=false
try{await saver.api.backgroundScopeSave("workspace","a b",{style:"grid"})}catch(error){rejected=true}
check("a bad id is refused before the bridge",rejected&&saver.calls.filter((call)=>call[0]==="theme.set_background_scope").length===2)
const editor=pure.backgroundScopeEditorHtml({style:"grid",tint:"#ef4444"})
check("the picker offers every style plus Same as the app, and the tints",pure.BACKGROUND_SCOPE_STYLE_ORDER.every((style)=>editor.includes('data-scope-style="'+style+'"'))&&B.BACKGROUND_STYLES.every((style)=>pure.BACKGROUND_SCOPE_STYLE_ORDER.indexOf(style)!==-1)&&pure.BACKGROUND_SCOPE_TINTS.every(([tint])=>editor.includes('data-scope-tint="'+tint+'"'))&&/data-scope-style="grid">/.test(editor.replace(/ role="radio" aria-checked="true"/,""))&&!/style=/.test(editor.replace(/data-scope-style=|data-style=/g,"")))
const main=read("UI","windows","main.html")
check("the page loads the scope script after the engine and its sheet",main.indexOf("components/background.js")<main.indexOf("components/background-scope.js")&&main.includes('href="../css/background-scope.css"'))
check("the project action and the workspace list hook are wired",/LoyaExtensions\.register\("projects\.actions",\{id:"background"/.test(scopeSource)&&read("UI","js","pages","targets.js").includes('if(typeof backgroundScopeDecorateWorkspaces==="function")backgroundScopeDecorateWorkspaces(pop)'))
const css=read("UI","css","background-scope.css")
const rules=css.split("\n").filter(Boolean)
check("the fade is opacity only",/^html:root \.app-background\.background-swapping\{opacity:0;transition:opacity \d+ms ease\}$/.test(rules[0]))
check("the sheet has one rule per line, no blank lines, no raw viewport units and no comments",css.split("\n").slice(0,-1).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\d(vw|vh)\b/.test(css)&&!/\/\*/.test(css))
check("the scripts have no comments and no blank lines",[scopeSource].every((source)=>!/^\s*\/\//m.test(source)&&!/\n\n/.test(source)))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})()
