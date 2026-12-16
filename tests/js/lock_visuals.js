const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","lock-visuals.js")
const CSS=read("UI","css","lock-visuals.css")
const LOCK=read("UI","js","components","lock-screen.js")
const MAIN=read("UI","windows","main.html")
function classes(initial){const set=new Set(initial||[]);return {add:(name)=>set.add(name),remove:(name)=>set.delete(name),contains:(name)=>set.has(name),has:(name)=>set.has(name)}}
function load(options){
const settings=options||{}
const timers=[]
const frames=[]
const observers=[]
const bodyChildren=[]
const paints=[]
const listeners={document:{},window:{},overlay:{}}
const rootAttributes=Object.assign({"data-motion":"full"},settings.attributes||{})
let canvas=null
const box={classList:classes(),offsetWidth:360}
const error={classList:classes(["hidden"])}
const overlay={classList:classes(["lock-overlay","hidden"]),clientWidth:1280,clientHeight:656,attributes:{},firstChild:box,
querySelector:(selector)=>selector===".lock-backdrop"?canvas:selector===".lock-box"?box:null,
insertBefore:(node)=>{canvas=node},
setAttribute(name,value){this.attributes[name]=value},
addEventListener:(type,handler)=>{listeners.overlay[type]=handler}}
const root={getAttribute:(name)=>Object.prototype.hasOwnProperty.call(rootAttributes,name)?rootAttributes[name]:null,setAttribute:(name,value)=>{rootAttributes[name]=String(value)},removeAttribute:(name)=>{delete rootAttributes[name]},hasAttribute:(name)=>Object.prototype.hasOwnProperty.call(rootAttributes,name)}
const document={readyState:"complete",documentElement:root,body:{appendChild:(node)=>{bodyChildren.push(node)}},
getElementById:(id)=>id==="lockOverlay"?(settings.noOverlay?null:overlay):id==="lockError"?error:null,
createElement:(tag)=>({tag,className:"",attributes:{},width:300,height:150,setAttribute(name,value){this.attributes[name]=value},remove(){const index=bodyChildren.indexOf(this);if(index>=0)bodyChildren.splice(index,1)}}),
addEventListener:(type,handler)=>{listeners.document[type]=handler}}
const engineListeners=[]
const engine=settings.noEngine?undefined:{paintStill:(target,size)=>{paints.push({target,size});return settings.style||"grid"},onChange:(listener)=>engineListeners.push(listener)}
let clock=1000
const window={backgroundEngine:engine,addEventListener:(type,handler)=>{listeners.window[type]=handler}}
function Observer(callback){this.callback=callback;observers.push(this)}
Observer.prototype.observe=function(target){this.target=target}
const context={window,document,MutationObserver:Observer,setTimeout:(callback,delay)=>{timers.push({callback,delay});return timers.length},requestAnimationFrame:(callback)=>{frames.push(callback);return frames.length},Date:{now:()=>clock},console,module:{exports:{}},bridgeCall:()=>{throw new Error("the visuals must not call the bridge")}}
vm.createContext(context)
vm.runInContext(SOURCE,context)
const notify=(target)=>observers.filter((observer)=>observer.target===target).forEach((observer)=>observer.callback([]))
return {api:context.module.exports,overlay,box,error,root,rootAttributes,timers,frames,bodyChildren,paints,listeners,engineListeners,
get canvas(){return canvas},
advance(milliseconds){clock+=milliseconds},
show(){overlay.classList.remove("hidden");notify(overlay)},
hide(){overlay.classList.add("hidden");notify(overlay)},
fail(){error.classList.remove("hidden");notify(error)},
clearError(){error.classList.add("hidden");notify(error)},
submit(){listeners.overlay.click({type:"click",target:{closest:(selector)=>selector==="#lockSubmitBtn"?{}:null}})},
enter(){listeners.overlay.keydown({type:"keydown",key:"Enter",target:{closest:(selector)=>selector==="#lockPinInput"?{}:null}})},
runTimers(){timers.splice(0).forEach((timer)=>timer.callback())},
runFrames(){frames.splice(0).forEach((callback)=>callback())}}
}
const one=load({style:"constellation"})
check("nothing is drawn while the app is unlocked",one.paints.length===0&&one.canvas===null)
one.show()
check("locking paints one still frame of the chosen background behind the box",one.paints.length===1&&one.canvas&&one.canvas.className==="lock-backdrop"&&one.canvas.attributes["aria-hidden"]==="true"&&one.paints[0].size.width===1280&&one.paints[0].size.height===656&&one.overlay.attributes["data-lock-backdrop"]==="constellation")
check("no frame loop runs for the lock screen",one.frames.length===0&&!/setInterval/.test(SOURCE)&&(SOURCE.match(/requestAnimationFrame\(/g)||[]).length===1)
one.show()
check("a repeated class change does not repaint",one.paints.length===1)
one.listeners.window.resize()
one.listeners.window.resize()
one.engineListeners[0]()
check("a resize or a look change repaints once on the next frame",one.frames.length===1&&(one.runFrames(),one.paints.length===2)&&one.frames.length===0)
one.fail()
check("an error with no attempt does not shake (lockout notice)",!one.box.classList.has("lock-shake"))
one.clearError()
one.submit()
one.fail()
check("a wrong password shakes the box once",one.box.classList.has("lock-shake")&&one.timers.some((timer)=>timer.delay===420))
one.runTimers()
check("the shake class is taken off again",!one.box.classList.has("lock-shake"))
one.hide()
check("a successful unlock plays one light sweep that removes itself",one.bodyChildren.length===1&&one.bodyChildren[0].className==="lock-sweep"&&one.bodyChildren[0].attributes["aria-hidden"]==="true"&&(one.runTimers(),one.bodyChildren.length===0))
check("the backdrop memory is released after unlock",one.canvas.width===1&&one.canvas.height===1)
one.listeners.window.resize()
check("nothing repaints while unlocked",one.frames.length===0)
const two=load()
two.show()
two.hide()
check("the start check with no password set plays no sweep",two.bodyChildren.length===0)
two.show()
two.enter()
two.hide()
check("Enter in the password field counts as an attempt",two.bodyChildren.length===1)
two.show()
two.hide()
check("the attempt mark does not leak into the next lock",two.bodyChildren.length===1)
const still=load({attributes:{"data-motion":"reduce"}})
still.show()
still.submit()
still.fail()
still.hide()
check("Motion: Reduce has no shake and no sweep, the backdrop still shows",!still.box.classList.has("lock-shake")&&still.bodyChildren.length===0&&still.paints.length===1)
const bare=load({noEngine:true})
bare.show()
check("without the engine the lock screen still works with a plain backdrop",bare.overlay.attributes["data-lock-backdrop"]==="none"&&bare.paints.length===0)
check("a window without a lock overlay is left alone",load({noOverlay:true}).api.lockVisualPaint()==="")
const splash=load({attributes:{"data-start":"splash"}})
check("the start screen waits for the first page",splash.rootAttributes["data-start"]==="splash"&&typeof splash.listeners.document["loya:page-shown"]==="function")
splash.listeners.document["loya:page-shown"]()
check("the first page fades the shell in",splash.rootAttributes["data-start"]==="ready")
splash.runTimers()
check("then the start mark is removed",!("data-start" in splash.rootAttributes))
const lockedStart=load({attributes:{"data-start":"splash"}})
lockedStart.show()
check("the lock screen ends the start screen at once",lockedStart.rootAttributes["data-start"]==="ready"&&lockedStart.paints.length===1)
const late=load({attributes:{"data-start":"splash"}})
late.advance(late.api.START_SPLASH_FAILSAFE_MILLISECONDS+10)
late.listeners.document["loya:page-shown"]()
check("after the failsafe showed the shell there is no second fade",!("data-start" in late.rootAttributes))
const stuck=load({attributes:{"data-start":"splash"}})
check("a timer ends the start screen even when no page ever shows",stuck.timers.some((timer)=>timer.delay>=stuck.api.START_SPLASH_FAILSAFE_MILLISECONDS)&&(stuck.runTimers(),stuck.runTimers(),!("data-start" in stuck.rootAttributes)))
const reducedStart=load({attributes:{"data-start":"splash","data-motion":"reduce"}})
reducedStart.listeners.document["loya:page-shown"]()
check("Motion: Reduce shows the shell at once",!("data-start" in reducedStart.rootAttributes))
check("the visuals never call the bridge, read the password or open the overlay",!/bridgeCall|pywebview/.test(SOURCE)&&!/\.value\b/.test(SOURCE)&&!/classList\.(add|remove|toggle)\("hidden"/.test(SOURCE)&&!/overlay\.classList\.(add|remove|toggle)/.test(SOURCE))
check("lock-screen.js keeps its fail closed order and its unlock call",/overlay\.classList\.remove\("hidden"\)\nsetLockedChromeState\(true\)/.test(LOCK)&&/bridgeCall\("security\.unlock",\[pin\]\)\.then\(\(\)=>\{finish\(\);lockShowShortPasswordWarning\(\)\}\)/.test(LOCK)&&!/lockVisual|lock-shake|lock-sweep/.test(LOCK))
const rule=(selector)=>{const line=CSS.split("\n").find((entry)=>entry.startsWith(selector+"{"));return line?line.slice(selector.length):""}
const lockRule=read("UI","css","components.css").split("\n").find((line)=>line.startsWith(".lock-overlay{"))
check("the overlay rule itself is untouched: same cover, blur and layer",/background:var\(--pal-lock-overlay\);backdrop-filter:blur\(34px\) saturate\(130%\)/.test(lockRule)&&/z-index:500/.test(lockRule)&&!CSS.split("\n").some((line)=>line.startsWith(".lock-overlay{")||line.startsWith(".lock-overlay.hidden")))
check("the backdrop is low, behind the box and takes no clicks",/pointer-events:none/.test(rule(".lock-backdrop"))&&/z-index:0/.test(rule(".lock-backdrop"))&&Number((/opacity:([\d.]+)/.exec(rule(".lock-backdrop"))||[])[1])<=0.7&&/z-index:1/.test(rule(".lock-overlay>.lock-box")))
check("the sweep sits under the lock layer and takes no clicks",/z-index:499/.test(rule(".lock-sweep"))&&/pointer-events:none/.test(rule(".lock-sweep")))
check("the shake is one transform animation",/animation:lockShake \d+ms/.test(rule(".lock-overlay>.lock-box.lock-shake"))&&/@keyframes lockShake\{[^@]*transform:translateX/.test(CSS)&&!/@keyframes lockShake\{[^@]*(left|margin|width)/.test(CSS))
check("the start screen can never trap the app: it takes no clicks and a CSS failsafe shows the shell",/pointer-events:none/.test(rule("html[data-start] body::before"))&&/pointer-events:none/.test(rule("html[data-start] body::after"))&&/animation:startShellFailsafe \d+ms ease 2600ms forwards/.test(rule('html[data-start="splash"] #root'))&&/@keyframes startShellFailsafe\{from\{opacity:0\}to\{opacity:1\}\}/.test(CSS))
check("the start screen shows the chosen background at low strength",/opacity:0\.5/.test(rule('html[data-start="splash"] .app-background')))
check("Motion: Reduce turns every lock and start animation off",CSS.includes('html[data-motion="reduce"] .lock-sweep{display:none}')&&/html\[data-motion="reduce"\] \.lock-backdrop,[^{]*\.lock-shake\{animation:none\}/.test(CSS)&&CSS.includes('html[data-motion="reduce"][data-start="ready"] #root{animation:none}'))
check("the logo is a local file",/url\(\.\.\/\.\.\/Assets\/logox\.png\)/.test(CSS)&&!/https?:/.test(CSS)&&fs.existsSync(path.join(ROOT,"Assets","logox.png")))
check("the start mark is set in the head and the visuals load after the lock screen",MAIN.indexOf('<script src="../js/start-splash.js"></script>')>0&&MAIN.indexOf("start-splash.js")<MAIN.indexOf("</head>")&&MAIN.indexOf("components/lock-screen.js")<MAIN.indexOf("components/lock-visuals.js")&&MAIN.indexOf("components/background.js")<MAIN.indexOf("components/lock-visuals.js")&&MAIN.includes('href="../css/lock-visuals.css"')&&read("UI","js","start-splash.js").trim()==='document.documentElement.setAttribute("data-start","splash")')
check("the sheet has one rule per line, no raw viewport units and no comments",CSS.split("\n").slice(0,-1).every((line)=>/^[^{}]+\{([^{}]*|([^{}]+\{[^{}]*\})+)\}$/.test(line))&&!/\d(vw|vh)\b/.test(CSS)&&!/\/\*/.test(CSS))
check("the script has no comments and no blank lines",!/^\s*\/\//m.test(SOURCE)&&!/\n\n/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
