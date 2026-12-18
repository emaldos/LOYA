const PhysicalWalk=(()=>{
const core=PhysicalCore
const TONES=["floor","ceiling","shell","wall","light","glow","glass","furniture","furnitureTop","plant","device","entry","exit","cone","fog","grid"].concat(core.COLORS.map((name)=>"tint-"+name))
const VERTEX_SOURCE="attribute vec3 aPosition;attribute vec3 aNormal;attribute vec4 aColor;attribute float aMaterial;uniform mat4 uMatrix;varying vec4 vColor;varying vec3 vWorld;varying float vMaterial;varying float vLight;void main(){vWorld=aPosition;vColor=aColor;vMaterial=aMaterial;vLight=0.5+0.5*abs(dot(aNormal,normalize(vec3(0.35,0.8,0.48))));gl_Position=uMatrix*vec4(aPosition,1.0);}"
const FRAGMENT_SOURCE="precision mediump float;uniform vec3 uEye;uniform vec3 uFog;uniform vec3 uGrid;uniform float uDensity;varying vec4 vColor;varying vec3 vWorld;varying float vMaterial;varying float vLight;void main(){vec3 color=vColor.rgb;if(vMaterial<1.5)color*=vLight;if(vMaterial>0.5&&vMaterial<1.5){vec2 cell=abs(fract(vWorld.xz)-0.5);float line=smoothstep(0.47,0.495,max(cell.x,cell.y));color=mix(color,uGrid,line*0.28);}float fog=1.0-exp(-length(vWorld-uEye)*uDensity);if(vMaterial>1.5)fog*=0.35;gl_FragColor=vec4(mix(color,uFog,fog),vColor.a);}"
const WALK_SPEED=2.6
const SPRINT_FACTOR=2.2
const TURN_SPEED=1.9
const LOOK_RATE=0.0024
const FOLLOW_RATE=0.0042
const DRAG_RATE=0.005
const LOOK_STEP=120
const LOOK_SPIKE=320
const FOLLOW_STEP=80
const FRAME_LIMIT=0.05
const RIGHT_BUTTON=2
const MENU_QUIET=500
const WALK_HINT="WASD or arrows move, hold Shift to move faster, hold the right mouse button to look around, Q and R turn, E opens what is in front, Page Up and Page Down change floor at stairs, Esc leaves."
const LOOK_HINT="Looking around, release the right mouse button to free the mouse."
const MARKER_LIMIT=80
const MARKER_REACH=28
const LOCK_WAIT=350
function context(canvas){
const options={antialias:true,alpha:false,powerPreference:"low-power"}
try{return canvas.getContext("webgl",options)||canvas.getContext("experimental-webgl",options)}catch(_){return null}
}
function lookStep(deltaX,deltaY){
const x=Number(deltaX)||0,y=Number(deltaY)||0
if(!isFinite(x)||!isFinite(y)||Math.abs(x)>LOOK_SPIKE||Math.abs(y)>LOOK_SPIKE)return {x:0,y:0}
return {x:core.clamp(x,-LOOK_STEP,LOOK_STEP),y:core.clamp(y,-LOOK_STEP,LOOK_STEP)}
}
function frameSeconds(now,last){
const elapsed=(Number(now)-Number(last||now))/1000
return isFinite(elapsed)?core.clamp(elapsed,0,FRAME_LIMIT):0
}
function moveSpeed(sprinting){return WALK_SPEED*(sprinting?SPRINT_FACTOR:1)}
function sprintKey(code){return code==="ShiftLeft"||code==="ShiftRight"}
function walkAction(event){
const code=String(event&&event.code||"")
if(sprintKey(code))return event.altKey||event.metaKey?null:{type:"run"}
const action=core.walkKey(event)
return action&&action.type==="look"?null:action
}
function hintText(looking){return looking?LOOK_HINT:WALK_HINT}
let supportKnown=null
function supported(){
if(supportKnown!==null)return supportKnown
if(typeof document==="undefined")return false
const gl=context(document.createElement("canvas"))
supportKnown=!!gl
if(gl){const lose=gl.getExtension("WEBGL_lose_context");if(lose)lose.loseContext()}
return supportKnown
}
function element(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text)node.textContent=text
if(attributes)Object.keys(attributes).forEach((key)=>node.setAttribute(key,attributes[key]))
return node
}
function compile(gl,type,source){
const shader=gl.createShader(type)
gl.shaderSource(shader,source)
gl.compileShader(shader)
if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(shader)||"shader failed")
return shader
}
function create(options){
const host=options.host
host.textContent=""
const canvas=element("canvas","phm-walk-canvas","",{"aria-label":"First person view of the floor",tabindex:"0"})
const markers=element("div","phm-markers")
const aim=element("div","phm-aim is-hidden","",{"aria-hidden":"true"})
const prompt=element("button","phm-prompt is-hidden","",{type:"button"})
const radarBox=element("div","phm-radar")
const radarHead=element("div","phm-radar-head")
const zoneLabel=element("span","phm-radar-zone","",{"aria-live":"polite"})
const resetButton=element("button","phm-radar-reset","",{type:"button",title:"Back to the start position","aria-label":"Back to the start position"})
resetButton.appendChild(element("i","icon icon-phys-home","",{"aria-hidden":"true"}))
radarHead.appendChild(zoneLabel)
radarHead.appendChild(resetButton)
const radarSvg=document.createElementNS("http://www.w3.org/2000/svg","svg")
radarSvg.setAttribute("class","phm-radar-map")
radarSvg.setAttribute("viewBox","0 0 150 150")
radarSvg.setAttribute("role","img")
radarSvg.setAttribute("aria-label","Mini map of the floor. With the mouse free, click a place to move there.")
radarBox.appendChild(radarHead)
radarBox.appendChild(radarSvg)
const probe=element("span","phm-tone","",{"aria-hidden":"true"})
;[canvas,markers,aim,prompt,radarBox,probe].forEach((node)=>host.appendChild(node))
const state={running:false,destroyed:false,frame:0,timer:0,last:0,lastDraw:0,position:{x:0,y:0},yaw:0,pitch:0,keys:new Set(),look:false,locked:false,follows:false,lockTimer:0,skipMoves:0,lookEndedAt:0,lastMouse:null,drag:null,mesh:null,segments:[],opaque:[],markerNodes:new Map(),radarAt:0,radarLayout:null,target:null,link:null,placed:false,tones:null,solidCount:0,glassCount:0,failed:false}
let gl=context(canvas),program=null,solidBuffer=null,glassBuffer=null,locations=null
function fail(message){
state.failed=true
stop()
if(typeof options.onFail==="function")options.onFail(message)
}
function setup(){
if(!gl)return false
try{
program=gl.createProgram()
gl.attachShader(program,compile(gl,gl.VERTEX_SHADER,VERTEX_SOURCE))
gl.attachShader(program,compile(gl,gl.FRAGMENT_SHADER,FRAGMENT_SOURCE))
gl.linkProgram(program)
if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error("link failed")
}catch(_){return false}
locations={position:gl.getAttribLocation(program,"aPosition"),normal:gl.getAttribLocation(program,"aNormal"),color:gl.getAttribLocation(program,"aColor"),material:gl.getAttribLocation(program,"aMaterial"),matrix:gl.getUniformLocation(program,"uMatrix"),eye:gl.getUniformLocation(program,"uEye"),fog:gl.getUniformLocation(program,"uFog"),grid:gl.getUniformLocation(program,"uGrid"),density:gl.getUniformLocation(program,"uDensity")}
solidBuffer=gl.createBuffer()
glassBuffer=gl.createBuffer()
return true
}
const ready=setup()
function readTones(){
const tones={}
TONES.forEach((name)=>{
probe.className="phm-tone phm-tone-"+name.replace(/[A-Z]/g,(letter)=>"-"+letter.toLowerCase())
tones[name]=core.parseColor(getComputedStyle(probe).color)||[0.5,0.6,0.7,1]
})
probe.className="phm-tone"
return tones
}
function rebuild(){
if(!ready||state.destroyed)return
const floor=options.getFloor(),items=options.getItems()
if(!floor)return
state.tones=readTones()
state.mesh=core.buildWalkMesh(floor,items,state.tones)
state.segments=core.solidSegments(items)
state.opaque=core.opaqueSegments(items)
gl.bindBuffer(gl.ARRAY_BUFFER,solidBuffer)
gl.bufferData(gl.ARRAY_BUFFER,state.mesh.solid,gl.STATIC_DRAW)
gl.bindBuffer(gl.ARRAY_BUFFER,glassBuffer)
gl.bufferData(gl.ARRAY_BUFFER,state.mesh.glass,gl.STATIC_DRAW)
state.solidCount=state.mesh.solid.length/state.mesh.stride
state.glassCount=state.mesh.glass.length/state.mesh.stride
if(!state.placed)home()
else state.position=core.walkMove(state.position,{x:0,y:0},state.segments,floor)
buildMarkers(items)
state.radarAt=0
}
function home(){
const floor=options.getFloor()
if(!floor)return
state.position=core.spawnPoint(floor,options.getItems(),state.segments)
state.yaw=0
state.pitch=0
state.placed=true
}
function buildMarkers(items){
markers.textContent=""
state.markerNodes.clear()
items.filter((item)=>item.kind==="pin"||item.kind==="note").slice(0,400).forEach((item)=>{
const spec=core.kindSpec(options.getKinds(),item)
const node=element("button","phm-marker is-hidden phm-c-"+core.colorName(item)+(item.source==="ai"?" is-ai":""),"",{type:"button","aria-label":"Open "+core.itemTitle(item,spec)})
node.appendChild(element("span","phm-marker-name",core.itemTitle(item,spec).slice(0,32)))
const head=element("span","phm-marker-head")
const photo=options.thumbs?options.thumbs.get(item.uid):""
if(photo){const image=element("img","phm-marker-photo","",{alt:""});image.src=photo;head.appendChild(image)}
else head.appendChild(element("span","phm-marker-code",core.pinCode(item)))
node.appendChild(head)
node.addEventListener("click",(event)=>{event.stopPropagation();if(typeof options.onInspect==="function")options.onInspect(item)})
markers.appendChild(node)
state.markerNodes.set(item.uid,{node,item})
})
}
function reduced(){return typeof options.reduced==="function"&&options.reduced()}
function resize(){
const ratio=Math.min(reduced()?1:1.5,window.devicePixelRatio||1)
const width=Math.max(2,Math.round(canvas.clientWidth*ratio)),height=Math.max(2,Math.round(canvas.clientHeight*ratio))
if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
gl.viewport(0,0,width,height)
}
function bind(buffer){
const stride=44
gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
gl.enableVertexAttribArray(locations.position)
gl.vertexAttribPointer(locations.position,3,gl.FLOAT,false,stride,0)
gl.enableVertexAttribArray(locations.normal)
gl.vertexAttribPointer(locations.normal,3,gl.FLOAT,false,stride,12)
gl.enableVertexAttribArray(locations.color)
gl.vertexAttribPointer(locations.color,4,gl.FLOAT,false,stride,24)
gl.enableVertexAttribArray(locations.material)
gl.vertexAttribPointer(locations.material,1,gl.FLOAT,false,stride,40)
}
function matrix(){
const eye=[state.position.x,Math.min(core.EYE_HEIGHT,state.mesh.height-0.3),state.position.y]
const projection=core.matrixPerspective(1.15,canvas.width/Math.max(1,canvas.height),0.08,160)
return {eye,combined:core.matrixMultiply(projection,core.matrixView(eye,state.yaw,state.pitch))}
}
function draw(){
if(!state.mesh)return
resize()
const view=matrix(),fog=state.tones.fog,grid=state.tones.grid
gl.clearColor(fog[0],fog[1],fog[2],1)
gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
gl.useProgram(program)
gl.uniformMatrix4fv(locations.matrix,false,new Float32Array(view.combined))
gl.uniform3f(locations.eye,view.eye[0],view.eye[1],view.eye[2])
gl.uniform3f(locations.fog,fog[0],fog[1],fog[2])
gl.uniform3f(locations.grid,grid[0],grid[1],grid[2])
gl.uniform1f(locations.density,reduced()?0.01:0.02)
gl.enable(gl.DEPTH_TEST)
gl.disable(gl.BLEND)
gl.depthMask(true)
bind(solidBuffer)
gl.drawArrays(gl.TRIANGLES,0,state.solidCount)
if(state.glassCount){
gl.enable(gl.BLEND)
gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA)
gl.depthMask(false)
bind(glassBuffer)
gl.drawArrays(gl.TRIANGLES,0,state.glassCount)
gl.depthMask(true)
gl.disable(gl.BLEND)
}
placeMarkers(view.combined)
}
function placeMarkers(combined){
const width=canvas.clientWidth,height=canvas.clientHeight
const near=[]
state.markerNodes.forEach((entry)=>{
const distance=Math.hypot(entry.item.x-state.position.x,entry.item.y-state.position.y)
const spot=distance<=MARKER_REACH&&core.lineOfSight(state.position,entry.item,state.opaque)?core.projectPoint(combined,entry.item.x,1.72,entry.item.y,width,height):null
if(spot&&spot.x>-60&&spot.x<width+60&&spot.y>-80&&spot.y<height+60)near.push({entry,spot,distance})
else entry.node.classList.add("is-hidden")
})
near.sort((first,second)=>first.distance-second.distance)
near.forEach((found,index)=>{
const node=found.entry.node
if(index>=MARKER_LIMIT){node.classList.add("is-hidden");return}
node.classList.remove("is-hidden")
node.classList.toggle("is-far",found.distance>9)
node.style.transform="translate("+Math.round(found.spot.x)+"px,"+Math.round(found.spot.y)+"px) translate(-50%,-100%) scale("+core.clamp(5/Math.max(2.5,found.distance),0.55,1.25).toFixed(2)+")"
node.style.zIndex=String(1000-Math.round(found.distance*10))
})
}
function control(){return options.getMode()==="control"}
function advance(seconds){
const floor=options.getFloor()
if(!floor)return
if(control()){
const keys=state.keys
const speed=moveSpeed(keys.has("run"))*seconds
const forward=(keys.has("forward")?1:0)-(keys.has("back")?1:0),side=(keys.has("right")?1:0)-(keys.has("left")?1:0)
if(keys.has("turnLeft"))state.yaw-=TURN_SPEED*seconds
if(keys.has("turnRight"))state.yaw+=TURN_SPEED*seconds
if(forward||side){
const length=Math.hypot(forward,side),cos=Math.cos(state.yaw),sin=Math.sin(state.yaw)
state.position=core.walkMove(state.position,{x:(cos*forward-sin*side)/length*speed,y:(sin*forward+cos*side)/length*speed},state.segments,floor)
}
}
const items=options.getItems()
state.target=core.inspectTarget(items,state.position,state.yaw,{segments:state.opaque})
state.link=core.floorLink(items,state.position,2.5)
}
function updateHud(now){
const spec=state.target?core.kindSpec(options.getKinds(),state.target):null
let text=""
if(state.link&&control())text="Page Up: floor up   Page Down: floor down"
if(state.target)text=(control()?"E: open ":"Open ")+core.itemTitle(state.target,spec).slice(0,40)
if(prompt.textContent!==text)prompt.textContent=text
prompt.classList.toggle("is-hidden",!text)
aim.classList.toggle("is-hidden",!state.look)
aim.classList.toggle("is-on",!!state.target)
if(now-state.radarAt<140)return
state.radarAt=now
const floor=options.getFloor(),items=options.getItems()
state.radarLayout=PhysicalPlan.radar({floor,items,size:150,you:{x:state.position.x,y:state.position.y,yaw:state.yaw}})
radarSvg.innerHTML=state.radarLayout.markup
const zone=core.zoneAt(items,state.position)||floor.name||"Floor"
if(zoneLabel.textContent!==zone)zoneLabel.textContent=zone
if(typeof options.onMove==="function")options.onMove({x:state.position.x,y:state.position.y,yaw:state.yaw,zone})
}
function visible(){return !document.hidden&&host.offsetParent!==null&&canvas.clientWidth>4}
function loop(now){
state.frame=0
if(!state.running||state.destroyed)return
if(!visible()){release();state.last=0;state.timer=setTimeout(()=>{state.timer=0;schedule()},400);return}
if(core.frameDue(now,state.lastDraw,reduced()?30:60)){
const seconds=frameSeconds(now,state.last)
state.last=now
state.lastDraw=now
try{advance(seconds);draw();updateHud(now)}catch(error){fail("The 3D walk stopped: "+core.errorText(error,"the graphics driver reported an error")+".");return}
}
schedule()
}
function schedule(){if(state.running&&!state.frame&&!state.timer)state.frame=requestAnimationFrame(loop)}
function typing(target){return !!(target&&target.closest&&target.closest("input,textarea,select,[contenteditable='true']"))}
function showHint(){if(state.running&&control()&&typeof options.onHint==="function")options.onHint(hintText(state.look))}
function tellLook(){
host.classList.toggle("is-look",state.look)
showHint()
}
function lookOn(){
if(state.look||!state.running)return
state.look=true
state.follows=false
state.lastMouse=null
state.skipMoves=1
state.drag=null
canvas.focus()
const fallBack=()=>{if(state.look&&!state.locked&&!state.follows){state.follows=true;tellLook()}}
if(canvas.requestPointerLock){
try{const asked=canvas.requestPointerLock();if(asked&&typeof asked.catch==="function")asked.catch(fallBack)}catch(_){fallBack()}
clearTimeout(state.lockTimer)
state.lockTimer=setTimeout(fallBack,LOCK_WAIT)
}else state.follows=true
tellLook()
}
function freePointer(){if(document.pointerLockElement===canvas&&document.exitPointerLock)document.exitPointerLock()}
function lookOff(){
clearTimeout(state.lockTimer)
state.lastMouse=null
const was=state.look
state.look=false
state.follows=false
freePointer()
if(was){state.lookEndedAt=Date.now();tellLook()}
}
function onKeyDown(event){
if(!state.running||!control()||!visible()||typing(event.target))return
if(document.querySelector(".confirm-overlay,.phm-dialog"))return
const action=walkAction(event)
if(!action)return
event.preventDefault()
event.stopPropagation()
if(action.type==="move"||action.type==="run"){state.keys.add(action.type==="run"?"run":action.name);return}
if(event.repeat||action.type==="block")return
if(action.type==="inspect"){if(state.target&&typeof options.onInspect==="function")options.onInspect(state.target);return}
if(action.type==="floor"){
if(!state.link){if(typeof options.onHint==="function")options.onHint("Stand at stairs or an elevator to change floor");return}
if(typeof options.onFloorStep==="function")options.onFloorStep(action.step)
return
}
if(action.type==="exit"){release();if(typeof options.onExit==="function")options.onExit()}
}
function onKeyUp(event){
const code=String(event&&event.code||"")
if(sprintKey(code)||code==="ControlLeft"||code==="ControlRight")state.keys.delete("run")
if(core.WALK_MOVES[code])state.keys.delete(core.WALK_MOVES[code])
}
function release(){
state.keys.clear()
state.drag=null
lookOff()
}
function onHidden(){if(document.hidden)release()}
function onLockChange(){
const locked=document.pointerLockElement===canvas
state.locked=locked
state.lastMouse=null
state.skipMoves=1
clearTimeout(state.lockTimer)
if(locked&&!state.look){freePointer();return}
if(locked){state.follows=false;tellLook();return}
if(state.look){state.look=false;state.follows=false;state.lookEndedAt=Date.now();tellLook()}
}
function onLockError(){if(state.look&&!state.locked){clearTimeout(state.lockTimer);state.follows=true;tellLook()}}
function turn(deltaX,deltaY,rate){
state.yaw+=deltaX*rate
state.pitch=core.clamp(state.pitch-deltaY*rate,-1.2,1.2)
}
function held(event,mask){return typeof event.buttons!=="number"||(event.buttons&mask)!==0}
function onMouseDown(event){
if(event.button!==RIGHT_BUTTON||!state.running)return
event.preventDefault()
lookOn()
}
function onMouseUp(event){if(event.button===RIGHT_BUTTON)lookOff()}
function onContextMenu(event){if(event.target===canvas||state.look||Date.now()-state.lookEndedAt<MENU_QUIET)event.preventDefault()}
function onMouseMove(event){
if(!state.look)return
if(!state.locked&&!held(event,2)){lookOff();return}
if(state.locked){
if(state.skipMoves>0){state.skipMoves--;return}
const step=lookStep(event.movementX,event.movementY)
turn(step.x,step.y,LOOK_RATE)
return
}
if(state.lastMouse)turn(core.clamp(event.clientX-state.lastMouse.x,-FOLLOW_STEP,FOLLOW_STEP),core.clamp(event.clientY-state.lastMouse.y,-FOLLOW_STEP,FOLLOW_STEP),FOLLOW_RATE)
state.lastMouse={x:event.clientX,y:event.clientY}
}
function onPointerDown(event){
if(event.button!==0)return
canvas.focus()
if(state.look)return
state.drag={x:event.clientX,y:event.clientY,moved:0}
if(canvas.setPointerCapture){try{canvas.setPointerCapture(event.pointerId)}catch(_){}}
}
function onPointerMove(event){
if(!state.drag||state.look)return
if(!held(event,1)){state.drag=null;return}
const deltaX=event.clientX-state.drag.x,deltaY=event.clientY-state.drag.y
state.drag.moved+=Math.abs(deltaX)+Math.abs(deltaY)
state.drag.x=event.clientX
state.drag.y=event.clientY
if(state.drag.moved>4)turn(-core.clamp(deltaX,-LOOK_STEP,LOOK_STEP),-core.clamp(deltaY,-LOOK_STEP,LOOK_STEP),DRAG_RATE)
}
function onPointerUp(event){
const drag=state.drag
state.drag=null
if(!drag||state.look||drag.moved>4)return
const picked=pick(event.clientX,event.clientY)
if(picked&&typeof options.onInspect==="function")options.onInspect(picked)
}
function pick(clientX,clientY){
if(!state.mesh)return null
const box=canvas.getBoundingClientRect(),x=clientX-box.left,y=clientY-box.top,combined=matrix().combined
let best=null
options.getItems().forEach((item)=>{
if(["device","camera","entry","furniture","pin","note"].indexOf(item.kind)<0)return
const centre=core.itemCenter(item)
if(Math.hypot(centre.x-state.position.x,centre.y-state.position.y)>18||!core.lineOfSight(state.position,centre,state.opaque))return
const height=item.kind==="camera"?2.5:item.kind==="pin"||item.kind==="note"?1.5:0.8
const spot=core.projectPoint(combined,centre.x,height,centre.y,box.width,box.height)
if(!spot)return
const distance=Math.hypot(spot.x-x,spot.y-y),reach=core.clamp(260/spot.depth,26,120)
if(distance<=reach&&(!best||distance<best.distance))best={item,distance}
})
return best?best.item:null
}
function onRadarClick(event){
if(state.look||!state.radarLayout)return
const box=radarSvg.getBoundingClientRect(),spot=PhysicalPlan.radarPoint(state.radarLayout,(event.clientX-box.left)/box.width*150,(event.clientY-box.top)/box.height*150)
teleport(spot.x,spot.y)
}
function teleport(x,y){
const floor=options.getFloor()
if(!floor)return
state.position=core.walkMove(core.clampToFloor({x,y},floor),{x:0,y:0},state.segments,floor)
state.radarAt=0
}
function onContextLost(event){event.preventDefault();fail("The 3D walk lost its graphics context. The Model view is shown instead.")}
function start(){
if(!ready||state.failed||state.destroyed)return false
if(state.running)return true
state.running=true
state.last=0
rebuild()
window.addEventListener("keydown",onKeyDown,true)
window.addEventListener("keyup",onKeyUp,true)
window.addEventListener("blur",release)
document.addEventListener("visibilitychange",onHidden)
document.addEventListener("pointerlockchange",onLockChange)
document.addEventListener("pointerlockerror",onLockError)
document.addEventListener("mousemove",onMouseMove)
document.addEventListener("mouseup",onMouseUp)
document.addEventListener("contextmenu",onContextMenu,true)
showHint()
schedule()
return true
}
function stop(){
state.running=false
if(state.frame)cancelAnimationFrame(state.frame)
if(state.timer)clearTimeout(state.timer)
state.frame=0
state.timer=0
release()
window.removeEventListener("keydown",onKeyDown,true)
window.removeEventListener("keyup",onKeyUp,true)
window.removeEventListener("blur",release)
document.removeEventListener("visibilitychange",onHidden)
document.removeEventListener("pointerlockchange",onLockChange)
document.removeEventListener("pointerlockerror",onLockError)
document.removeEventListener("mousemove",onMouseMove)
document.removeEventListener("mouseup",onMouseUp)
document.removeEventListener("contextmenu",onContextMenu,true)
}
function destroy(){
stop()
state.destroyed=true
if(gl){const lose=gl.getExtension("WEBGL_lose_context");if(lose)lose.loseContext()}
gl=null
host.textContent=""
}
canvas.addEventListener("pointerdown",onPointerDown)
canvas.addEventListener("pointermove",onPointerMove)
canvas.addEventListener("pointerup",onPointerUp)
canvas.addEventListener("pointercancel",()=>{state.drag=null})
canvas.addEventListener("lostpointercapture",()=>{state.drag=null})
canvas.addEventListener("mousedown",onMouseDown)
canvas.addEventListener("contextmenu",onContextMenu)
canvas.addEventListener("webglcontextlost",onContextLost)
radarSvg.addEventListener("click",onRadarClick)
resetButton.addEventListener("click",()=>{home();state.radarAt=0})
prompt.addEventListener("click",()=>{if(state.target&&typeof options.onInspect==="function")options.onInspect(state.target)})
return {ready,state,start,stop,rebuild,destroy,release,home,teleport,lookOn,lookOff,focus:()=>{canvas.focus();showHint()},modeChanged:()=>{release();showHint()}}
}
return {supported,create,TONES,WALK_SPEED,SPRINT_FACTOR,LOOK_STEP,LOOK_SPIKE,FRAME_LIMIT,WALK_HINT,LOOK_HINT,lookStep,frameSeconds,moveSpeed,walkAction,hintText}
})()
if(typeof window!=="undefined")window.PhysicalWalk=PhysicalWalk
