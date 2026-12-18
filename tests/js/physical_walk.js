const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const {PhysicalCore:core}=require(path.join(ROOT,"UI","js","pages","physical_core.js"))
const {PhysicalPlan:plan}=require(path.join(ROOT,"UI","js","pages","physical_plan.js"))
const {FakeElement}=require(path.join(__dirname,"fake_dom.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
function near(first,second,tolerance){return Math.abs(first-second)<=(tolerance||0.001)}
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","physical_walk.js"),"utf8")
const css=fs.readFileSync(path.join(ROOT,"UI","css","pages","physical.css"),"utf8")
function fakeGraphics(){return new Proxy({},{get:(_target,name)=>name==="getShaderParameter"||name==="getProgramParameter"?()=>true:name==="getExtension"?()=>null:typeof name==="string"&&/^[A-Z_0-9]+$/.test(name)?1:()=>({})})}
function listeners(){
const table={}
return {table,add:(type,handler)=>{(table[type]=table[type]||[]).push(handler)},remove:(type,handler)=>{table[type]=(table[type]||[]).filter((entry)=>entry!==handler)},fire:(type,event)=>{(table[type]||[]).slice().forEach((handler)=>handler(event||{}))},count:(type)=>(table[type]||[]).length}
}
function world(settings){
const lockMode=settings&&settings.lock||"grant"
const documentEvents=listeners(),windowEvents=listeners()
const frames=[],timers=[]
const calls={lockAsked:0,lockLeft:0,prevented:0}
function make(tag){
const node=new FakeElement(tag)
node.style={}
node.clientWidth=800
node.clientHeight=500
node.offsetParent={}
node.getBoundingClientRect=()=>({left:0,top:0,width:800,height:500})
if(String(tag).toLowerCase()==="canvas"){
node.getContext=()=>fakeGraphics()
node.setPointerCapture=()=>{}
if(lockMode!=="missing")node.requestPointerLock=()=>{
calls.lockAsked++
if(lockMode==="grant"){fakeDocument.pointerLockElement=node;documentEvents.fire("pointerlockchange")}
if(lockMode==="refuse")documentEvents.fire("pointerlockerror")
}
}
return node
}
const fakeDocument={hidden:false,pointerLockElement:null,createElement:make,createElementNS:(_space,tag)=>make(tag),querySelector:()=>null,addEventListener:documentEvents.add,removeEventListener:documentEvents.remove,exitPointerLock:()=>{calls.lockLeft++;fakeDocument.pointerLockElement=null;documentEvents.fire("pointerlockchange")}}
const fakeWindow={devicePixelRatio:1,addEventListener:windowEvents.add,removeEventListener:windowEvents.remove}
const sandbox={PhysicalCore:core,PhysicalPlan:plan,document:fakeDocument,window:fakeWindow,getComputedStyle:()=>({color:"rgb(40, 80, 120)"}),requestAnimationFrame:(handler)=>{frames.push(handler);return frames.length},cancelAnimationFrame:()=>{},setTimeout:(handler)=>{timers.push(handler);return timers.length},clearTimeout:()=>{},Date,Math,Number,String,Set,Map,Float32Array,Object,Array,Error,isFinite,console}
vm.runInNewContext(source,sandbox,{filename:"physical_walk.js"})
const walkModule=fakeWindow.PhysicalWalk
const floor={name:"Ground",width_m:30,depth_m:18,height_m:3}
const scene={floor,items:[],mode:"control",hints:[],exits:0}
const host=make("div")
const walk=walkModule.create({host,getFloor:()=>scene.floor,getItems:()=>scene.items,getKinds:()=>core.normalizeKinds(null),getMode:()=>scene.mode,thumbs:new Map(),reduced:()=>false,onHint:(text)=>scene.hints.push(text),onExit:()=>{scene.exits++},onMove:()=>{}})
const canvas=host.children.find((node)=>node.tagName==="CANVAS")
let clock=1000
function frame(milliseconds){clock+=milliseconds;const handler=frames.shift();if(handler)handler(clock)}
function key(type,code,extra){const event=Object.assign({code,target:canvas,preventDefault(){},stopPropagation(){}},extra||{});windowEvents.fire(type,event)}
function mouse(type,event){const payload=Object.assign({target:canvas,preventDefault(){calls.prevented++}},event||{});if(type==="mousedown"||type==="contextmenu")canvas.dispatch(type,payload);if(type!=="mousedown")documentEvents.fire(type,payload)}
return {walk,walkModule,scene,host,canvas,calls,frames,timers,documentEvents,windowEvents,fakeDocument,frame,key,mouse}
}
const first=world()
const walkModule=first.walkModule
check("a normal mouse step passes unchanged",walkModule.lookStep(12,-7).x===12&&walkModule.lookStep(12,-7).y===-7)
check("a large step is clamped on each axis",walkModule.lookStep(200,-250).x===walkModule.LOOK_STEP&&walkModule.lookStep(200,-250).y===-walkModule.LOOK_STEP)
check("a spike on either axis drops the whole event",walkModule.lookStep(900,3).x===0&&walkModule.lookStep(900,3).y===0&&walkModule.lookStep(4,-5000).x===0)
check("a missing or broken delta counts as no movement",walkModule.lookStep(undefined,NaN).x===0&&walkModule.lookStep(undefined,NaN).y===0&&walkModule.lookStep(Infinity,1).y===0)
check("the frame time is clamped after a long pause",walkModule.frameSeconds(60000,1000)===walkModule.FRAME_LIMIT&&walkModule.FRAME_LIMIT<=0.05)
check("the frame time is never negative and starts at zero",walkModule.frameSeconds(1000,2000)===0&&walkModule.frameSeconds(1000,0)===0&&walkModule.frameSeconds(NaN,5)===0)
check("a normal frame keeps its real length",near(walkModule.frameSeconds(1016,1000),0.016))
check("sprint is 2 to 2.5 times the walk speed",walkModule.SPRINT_FACTOR>=2&&walkModule.SPRINT_FACTOR<=2.5&&near(walkModule.moveSpeed(true),walkModule.WALK_SPEED*walkModule.SPRINT_FACTOR)&&walkModule.moveSpeed(false)===walkModule.WALK_SPEED)
check("Shift is the sprint key and never a look toggle",walkModule.walkAction({code:"ShiftLeft"}).type==="run"&&walkModule.walkAction({code:"ShiftRight"}).type==="run"&&walkModule.walkAction({code:"ShiftLeft",altKey:true})===null)
check("the other walk keys keep their actions",walkModule.walkAction({code:"KeyW"}).name==="forward"&&walkModule.walkAction({code:"ArrowLeft"}).name==="left"&&walkModule.walkAction({code:"KeyE"}).type==="inspect"&&walkModule.walkAction({code:"PageUp"}).step===1&&walkModule.walkAction({code:"Escape"}).type==="exit")
check("the hints name the new keys",/WASD or arrows move/.test(walkModule.WALK_HINT)&&/hold Shift to move faster/.test(walkModule.WALK_HINT)&&/hold the right mouse button to look/.test(walkModule.WALK_HINT)&&/release the right mouse button/.test(walkModule.LOOK_HINT)&&walkModule.hintText(true)===walkModule.LOOK_HINT&&walkModule.hintText(false)===walkModule.WALK_HINT)
check("no hint says Shift toggles mouse look",!/Shift for mouse look|Shift to free/.test(source))
check("no dash characters in the walk script",!/[–—]/.test(source)&&source.indexOf("\r")<0)
check("the walk starts",first.walk.ready&&first.walk.start()===true&&first.walk.state.running)
check("starting shows the walk hint",first.scene.hints[first.scene.hints.length-1]===walkModule.WALK_HINT)
first.frame(16)
const startPosition={x:first.walk.state.position.x,y:first.walk.state.position.y}
first.key("keydown","KeyW")
first.frame(40)
const walked=first.walk.state.position.x-startPosition.x
check("W moves forward at the walk speed",near(walked,walkModule.WALK_SPEED*0.04,0.002))
first.key("keydown","ShiftLeft")
check("holding Shift does not start mouse look",first.walk.state.look===false&&first.calls.lockAsked===0&&first.walk.state.keys.has("run"))
const beforeSprint=first.walk.state.position.x
first.frame(40)
check("holding Shift moves faster",near(first.walk.state.position.x-beforeSprint,walkModule.WALK_SPEED*walkModule.SPRINT_FACTOR*0.04,0.002))
first.key("keyup","ShiftLeft")
const beforeNormal=first.walk.state.position.x
first.frame(40)
check("releasing Shift goes back to the walk speed",near(first.walk.state.position.x-beforeNormal,walkModule.WALK_SPEED*0.04,0.002))
const beforePause=first.walk.state.position.x
first.frame(30000)
check("a long frame cannot throw the walker forward",first.walk.state.position.x-beforePause<=walkModule.WALK_SPEED*walkModule.FRAME_LIMIT+0.001)
first.key("keyup","KeyW",{altKey:true})
check("a key released while Alt is held is not left stuck",!first.walk.state.keys.has("forward"))
first.key("keydown","KeyQ")
first.windowEvents.fire("blur",{})
const yawAfterBlur=first.walk.state.yaw
first.frame(40)
check("losing focus clears held keys, the view stops turning",first.walk.state.keys.size===0&&first.walk.state.yaw===yawAfterBlur)
first.key("keydown","KeyD")
first.fakeDocument.hidden=true
first.documentEvents.fire("visibilitychange",{})
first.fakeDocument.hidden=false
check("hiding the page clears held keys",first.walk.state.keys.size===0)
first.mouse("mousemove",{movementX:50,movementY:50,buttons:0,clientX:10,clientY:10})
check("the mouse does not turn the view when no button is held",first.walk.state.yaw===yawAfterBlur&&first.walk.state.pitch===0)
first.mouse("mousedown",{button:0,buttons:1})
check("the left button does not start mouse look",first.walk.state.look===false&&first.calls.lockAsked===0)
first.mouse("mousedown",{button:2,buttons:2})
check("holding the right button starts mouse look with pointer lock",first.walk.state.look===true&&first.walk.state.locked===true&&first.calls.lockAsked===1&&first.host.classList.contains("is-look"))
check("looking shows the look hint",first.scene.hints[first.scene.hints.length-1]===walkModule.LOOK_HINT)
first.mouse("mousemove",{movementX:640,movementY:-380,buttons:2})
check("the first event after the lock is dropped",first.walk.state.yaw===yawAfterBlur&&first.walk.state.pitch===0)
first.mouse("mousemove",{movementX:10,movementY:5,buttons:2})
check("mouse movement turns the view while the button is held",near(first.walk.state.yaw-yawAfterBlur,10*0.0024,0.0001)&&near(first.walk.state.pitch,-5*0.0024,0.0001))
const yawBeforeSpike=first.walk.state.yaw,pitchBeforeSpike=first.walk.state.pitch
first.mouse("mousemove",{movementX:1400,movementY:2,buttons:2})
check("a movement spike under the lock is ignored",first.walk.state.yaw===yawBeforeSpike&&first.walk.state.pitch===pitchBeforeSpike)
for(let index=0;index<60;index++)first.mouse("mousemove",{movementX:0,movementY:-100,buttons:2})
check("the pitch stays clamped",first.walk.state.pitch<=1.2&&first.walk.state.pitch>1.19)
first.mouse("contextmenu",{})
check("the context menu is suppressed on the canvas",first.calls.prevented>=2)
first.mouse("mouseup",{button:2,buttons:0})
check("releasing the right button frees the mouse",first.walk.state.look===false&&first.walk.state.locked===false&&first.calls.lockLeft===1&&first.fakeDocument.pointerLockElement===null&&!first.host.classList.contains("is-look"))
check("freeing the mouse does not leave the walk",first.scene.exits===0&&first.scene.hints[first.scene.hints.length-1]===walkModule.WALK_HINT)
const yawFree=first.walk.state.yaw
first.mouse("mousemove",{movementX:90,movementY:0,buttons:0})
check("the view is still after the button is released",first.walk.state.yaw===yawFree)
first.mouse("mousedown",{button:2,buttons:2})
first.mouse("mousemove",{movementX:0,movementY:0,buttons:2})
first.mouse("mousemove",{movementX:30,movementY:0,buttons:0})
check("under the lock a move without buttons keeps looking, WebKitGTK reports no buttons there",first.walk.state.look===true&&near(first.walk.state.yaw-yawFree,30*0.0024,0.0001))
first.mouse("mouseup",{button:2,buttons:0})
check("the right button release still ends a locked look",first.walk.state.look===false&&first.fakeDocument.pointerLockElement===null)
first.mouse("mousedown",{button:2,buttons:2})
first.windowEvents.fire("blur",{})
check("losing focus releases the lock",first.walk.state.look===false&&first.fakeDocument.pointerLockElement===null)
first.mouse("mousedown",{button:2,buttons:2})
first.fakeDocument.pointerLockElement=null
first.documentEvents.fire("pointerlockchange",{})
check("a lock taken away by the browser ends the look and keeps the walk",first.walk.state.look===false&&first.walk.state.locked===false&&first.scene.exits===0)
first.mouse("mousedown",{button:2,buttons:2})
first.key("keydown","Escape")
check("Esc releases the lock and leaves the walk",first.walk.state.look===false&&first.fakeDocument.pointerLockElement===null&&first.scene.exits===1)
first.walk.state.position={x:7.5,y:6.25}
first.walk.state.yaw=1.234
first.walk.state.pitch=-0.4
first.scene.items=[Object.assign({w:0,h:0,u:0,v:0,rotation:0,z:0,data:{},source:"operator"},{uid:"wall-one",kind:"wall",x:2,y:12,u:12,v:12})]
first.walk.rebuild()
check("a rebuild keeps the position and the angles",near(first.walk.state.position.x,7.5)&&near(first.walk.state.position.y,6.25)&&first.walk.state.yaw===1.234&&first.walk.state.pitch===-0.4)
first.walk.stop()
check("stopping removes every listener",["mousemove","mouseup","contextmenu","pointerlockchange","pointerlockerror","visibilitychange"].every((type)=>first.documentEvents.count(type)===0)&&["keydown","keyup","blur"].every((type)=>first.windowEvents.count(type)===0))
first.walk.start()
check("leaving and coming back keeps the position and the angles",near(first.walk.state.position.x,7.5)&&near(first.walk.state.position.y,6.25)&&first.walk.state.yaw===1.234&&first.walk.state.pitch===-0.4)
first.mouse("mousedown",{button:2,buttons:2})
first.walk.stop()
check("leaving the walk releases the lock",first.walk.state.look===false&&first.fakeDocument.pointerLockElement===null)
first.walk.start()
first.walk.home()
check("only the reset button puts the view back",first.walk.state.yaw===0&&first.walk.state.pitch===0)
first.canvas.dispatch("pointerdown",{button:0,clientX:100,clientY:100,pointerId:1})
first.canvas.dispatch("pointermove",{clientX:140,clientY:100,buttons:1})
const yawDragged=first.walk.state.yaw
check("a left drag still turns the view",yawDragged!==0)
first.canvas.dispatch("pointermove",{clientX:300,clientY:100,buttons:0})
first.canvas.dispatch("pointermove",{clientX:500,clientY:100,buttons:0})
check("a drag whose release was missed stops turning the view",first.walk.state.yaw===yawDragged&&first.walk.state.drag===null)
const refused=world({lock:"refuse"})
refused.walk.start()
refused.frame(16)
refused.mouse("mousedown",{button:2,buttons:2})
check("a refused pointer lock falls back to following the mouse",refused.walk.state.look===true&&refused.walk.state.locked===false&&refused.walk.state.follows===true)
refused.mouse("mousemove",{clientX:400,clientY:300,buttons:2})
check("the first fallback event only sets the anchor",refused.walk.state.yaw===0&&refused.walk.state.pitch===0)
refused.mouse("mousemove",{clientX:410,clientY:300,buttons:2})
check("the fallback turns the view from pointer positions",near(refused.walk.state.yaw,10*0.0042,0.0001))
refused.mouse("mousemove",{clientX:1900,clientY:300,buttons:2})
check("the fallback clamps a jump",refused.walk.state.yaw<10*0.0042+80*0.0042+0.0001)
refused.mouse("mouseup",{button:2,buttons:0})
const yawRefused=refused.walk.state.yaw
refused.mouse("mousemove",{clientX:100,clientY:300,buttons:0})
check("the fallback stops on release",refused.walk.state.look===false&&refused.walk.state.yaw===yawRefused)
const missing=world({lock:"missing"})
missing.walk.start()
missing.mouse("mousedown",{button:2,buttons:2})
check("no pointer lock support still gives a look",missing.walk.state.look===true&&missing.walk.state.follows===true)
const late=world({lock:"silent"})
late.walk.start()
late.mouse("mousedown",{button:2,buttons:2})
late.mouse("mouseup",{button:2,buttons:0})
late.fakeDocument.pointerLockElement=late.canvas
late.documentEvents.fire("pointerlockchange",{})
check("a lock granted after the button was released is given back at once",late.walk.state.look===false&&late.walk.state.locked===false&&late.fakeDocument.pointerLockElement===null)
late.mouse("mousemove",{movementX:70,movementY:70,buttons:0})
check("and the view does not move with it",late.walk.state.yaw===0&&late.walk.state.pitch===0)
late.mouse("mousedown",{button:2,buttons:2})
late.timers.slice().forEach((handler)=>handler())
check("a lock that never answers falls back after the wait",late.walk.state.look===true&&late.walk.state.follows===true)
check("the look cursor rule is still in the stylesheet",css.indexOf(".phm-walk.is-look .phm-walk-canvas { cursor: none; }")>=0)
console.log("physical_walk: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
