const LoyaMicro=(()=>{
const TILT_MAX=4
const COUNT_MS=700
const RIPPLE_MS=520
const REVEAL_STEP_MS=45
const REVEAL_LIMIT_MS=1200
const PULSE_MS=520
const REST_MS=220
const TILT_EASE=0.3
const HOVER_SELECTOR='[data-fx~="tilt"],[data-fx~="glow"]'
const state={wired:false,hovered:null,pointer:null,rect:null,angle:{x:0,y:0},frame:0,layer:null,dot:null,layerTimer:0,counting:[],countFrame:0,observer:null,lastValues:new Map(),revealed:new Set()}
function root(){return typeof document!=="undefined"?document.documentElement:null}
function reduced(){const html=root();return !!(html&&html.getAttribute("data-motion")==="reduce")}
function light(){const html=root();return !!(html&&html.classList&&html.classList.contains("engine-webkit"))}
function allowed(effect){
if(reduced())return false
if(light()&&(effect==="tilt"||effect==="glow"))return false
return true
}
function effects(el){return el&&typeof el.getAttribute==="function"?String(el.getAttribute("data-fx")||"").split(/\s+/).filter(Boolean):[]}
function has(el,name){return effects(el).indexOf(name)!==-1}
function parse(text){
const match=/^(\D*?)(\d[\d,]*)(\D*)$/.exec(String(text===null||text===undefined?"":text).trim())
if(!match)return null
return {prefix:match[1],value:parseInt(match[2].replace(/,/g,""),10),suffix:match[3]}
}
function ease(progress){return 1-Math.pow(1-Math.min(1,Math.max(0,progress)),3)}
function countValue(from,to,progress){return Math.round(from+(to-from)*ease(progress))}
function tiltAngles(rect,pointer,max){
if(!rect||!pointer||!rect.width||!rect.height)return {x:0,y:0}
const limit=typeof max==="number"?max:TILT_MAX
const across=Math.min(0.5,Math.max(-0.5,(pointer.x-rect.left)/rect.width-0.5))
const down=Math.min(0.5,Math.max(-0.5,(pointer.y-rect.top)/rect.height-0.5))
return {x:Number((-down*2*limit).toFixed(2)),y:Number((across*2*limit).toFixed(2))}
}
function busy(el){return !!(el&&el.classList&&(el.classList.contains("editing")||el.classList.contains("dragging")))}
function dropLayer(){
if(state.layerTimer){clearTimeout(state.layerTimer);state.layerTimer=0}
if(state.layer&&state.layer.parentNode)state.layer.parentNode.removeChild(state.layer)
}
function hideLayer(){
if(!state.layer)return
state.layer.classList.remove("is-on")
if(state.layerTimer)clearTimeout(state.layerTimer)
state.layerTimer=setTimeout(dropLayer,220)
}
function showLayer(el){
if(!state.layer){
state.layer=document.createElement("span")
state.layer.className="fx-layer fx-glow-layer"
state.layer.setAttribute("aria-hidden","true")
state.dot=document.createElement("span")
state.dot.className="fx-glow-dot"
state.layer.appendChild(state.dot)
}
if(state.layerTimer){clearTimeout(state.layerTimer);state.layerTimer=0}
if(state.layer.parentNode!==el)el.appendChild(state.layer)
}
function clearHover(){
const el=state.hovered
state.hovered=null
state.pointer=null
state.rect=null
state.angle={x:0,y:0}
if(el&&el.style&&el.classList.contains("fx-live")){
el.classList.remove("fx-live")
el.classList.add("fx-rest")
el.style.removeProperty("--fx-tilt-x")
el.style.removeProperty("--fx-tilt-y")
setTimeout(()=>el.classList.remove("fx-rest"),REST_MS)
}
hideLayer()
}
function applyHover(){
state.frame=0
const el=state.hovered
if(!el||!state.pointer)return
if(!el.isConnected||busy(el))return clearHover()
if(!state.rect)state.rect=el.getBoundingClientRect()
const rect=state.rect
if(!rect.width||!rect.height)return
let moving=false
if(has(el,"tilt")&&allowed("tilt")){
const goal=tiltAngles(rect,state.pointer,TILT_MAX)
const gapX=goal.x-state.angle.x,gapY=goal.y-state.angle.y
moving=Math.abs(gapX)>0.05||Math.abs(gapY)>0.05
state.angle=moving?{x:state.angle.x+gapX*TILT_EASE,y:state.angle.y+gapY*TILT_EASE}:goal
el.style.setProperty("--fx-tilt-x",state.angle.x.toFixed(2)+"deg")
el.style.setProperty("--fx-tilt-y",state.angle.y.toFixed(2)+"deg")
el.classList.remove("fx-rest")
el.classList.add("fx-live")
}
if(has(el,"glow")&&allowed("glow")){
showLayer(el)
state.dot.style.transform="translate3d("+Math.round(state.pointer.x-rect.left)+"px,"+Math.round(state.pointer.y-rect.top)+"px,0)"
state.layer.classList.add("is-on")
}
if(moving)state.frame=requestAnimationFrame(applyHover)
}
function onMove(event){
if(event.pointerType==="touch"||!(allowed("tilt")||allowed("glow"))){if(state.hovered)clearHover();return}
const target=event.target
const el=target&&typeof target.closest==="function"?target.closest(HOVER_SELECTOR):null
if(el!==state.hovered){clearHover();state.hovered=el&&!busy(el)?el:null}
if(!state.hovered)return
state.pointer={x:event.clientX,y:event.clientY}
if(!state.hovered.classList.contains("fx-live"))state.rect=null
if(!state.frame)state.frame=requestAnimationFrame(applyHover)
}
function ripple(el,event){
if(!el||!allowed("ripple")||el.disabled||busy(el))return null
const rect=el.getBoundingClientRect()
if(!rect.width||!rect.height)return null
const x=event&&typeof event.clientX==="number"&&(event.clientX||event.clientY)?event.clientX-rect.left:rect.width/2
const y=event&&typeof event.clientY==="number"&&(event.clientX||event.clientY)?event.clientY-rect.top:rect.height/2
const reach=Math.ceil(Math.sqrt(Math.pow(Math.max(x,rect.width-x),2)+Math.pow(Math.max(y,rect.height-y),2)))
const layer=document.createElement("span")
layer.className="fx-layer fx-ripple-layer"
layer.setAttribute("aria-hidden","true")
const wave=document.createElement("span")
wave.className="fx-ripple"
wave.style.width=reach*2+"px"
wave.style.height=reach*2+"px"
wave.style.left=Math.round(x-reach)+"px"
wave.style.top=Math.round(y-reach)+"px"
layer.appendChild(wave)
el.appendChild(layer)
setTimeout(()=>{if(layer.parentNode)layer.parentNode.removeChild(layer)},RIPPLE_MS+40)
return layer
}
function onDown(event){
if(event.button)return
const target=event.target
const el=target&&typeof target.closest==="function"?target.closest('[data-fx~="ripple"]'):null
if(el)ripple(el,event)
}
function onPointer(event){
if(event.type==="pointermove")return onMove(event)
if(event.type==="pointerdown")return onDown(event)
if(state.hovered&&(event.type==="blur"||!event.relatedTarget))clearHover()
}
function stepCount(now){
state.countFrame=0
state.counting=state.counting.filter((job)=>{
if(!job.node.isConnected)return false
const progress=Math.min(1,(now-job.start)/job.duration)
job.node.textContent=job.prefix+countValue(job.from,job.to,progress)+job.suffix
if(progress<1)return true
delete job.node.dataset.counting
return false
})
if(state.counting.length)state.countFrame=requestAnimationFrame(stepCount)
}
function count(node,to,options){
const settings=options||{}
const prefix=settings.prefix||"",suffix=settings.suffix||""
const from=typeof settings.from==="number"?settings.from:0
const final=prefix+to+suffix
if(!node)return false
if(from===to||!allowed("count")||typeof requestAnimationFrame!=="function"){node.textContent=final;return false}
state.counting=state.counting.filter((job)=>job.node!==node)
node.dataset.counting="1"
node.textContent=prefix+from+suffix
state.counting.push({node,from,to,prefix,suffix,start:typeof performance!=="undefined"?performance.now():Date.now(),duration:Math.min(800,Math.max(120,settings.duration||COUNT_MS))})
if(!state.countFrame)state.countFrame=requestAnimationFrame(stepCount)
return true
}
function scanCounts(scope){
scope.querySelectorAll('[data-fx~="count"]').forEach((node)=>{
if(node.dataset.counting||node.dataset.fxCounted)return
const parts=parse(node.textContent)
if(!parts)return
node.dataset.fxCounted="1"
const key=node.getAttribute("data-fx-key")||""
const known=key&&state.lastValues.has(key)
const from=known?state.lastValues.get(key):0
if(key)state.lastValues.set(key,parts.value)
count(node,parts.value,{from,prefix:parts.prefix,suffix:parts.suffix})
})
}
function settle(node){
node.classList.remove("fx-pending","fx-shown")
node.style.removeProperty("--fx-delay")
}
function show(node,order){
if(!node.classList.contains("fx-pending"))return
node.style.setProperty("--fx-delay",Math.min(6,order)*REVEAL_STEP_MS+"ms")
node.classList.add("fx-shown")
node.classList.remove("fx-pending")
setTimeout(()=>settle(node),420+Math.min(6,order)*REVEAL_STEP_MS)
}
function watcher(){
if(state.observer||typeof IntersectionObserver!=="function")return state.observer
state.observer=new IntersectionObserver((entries)=>{
let order=0
entries.forEach((entry)=>{
if(!entry.isIntersecting)return
state.observer.unobserve(entry.target)
show(entry.target,order++)
})
},{threshold:0.05})
return state.observer
}
function scanReveals(scope){
const nodes=Array.from(scope.querySelectorAll('[data-fx~="reveal"]')).filter((node)=>!node.dataset.fxSeen)
if(!nodes.length)return
const observer=allowed("reveal")?watcher():null
const fresh=[]
nodes.forEach((node)=>{
node.dataset.fxSeen="1"
const key=node.getAttribute("data-fx-key")||""
if(!observer||(key&&state.revealed.has(key)))return
if(key)state.revealed.add(key)
node.classList.add("fx-pending")
observer.observe(node)
fresh.push(node)
})
if(fresh.length)setTimeout(()=>fresh.forEach((node,index)=>{if(node.classList.contains("fx-pending")){observer.unobserve(node);show(node,index)}}),REVEAL_LIMIT_MS)
}
function scan(scope){
const within=scope||(typeof document!=="undefined"?document:null)
if(!within||typeof within.querySelectorAll!=="function")return
scanCounts(within)
scanReveals(within)
}
function pulse(el){
if(!el||!el.classList||!allowed("pulse"))return false
el.classList.remove("fx-pulse")
void el.offsetWidth
el.classList.add("fx-pulse")
setTimeout(()=>el.classList.remove("fx-pulse"),PULSE_MS)
return true
}
function forget(){state.revealed.clear()}
function init(){
if(state.wired||typeof document==="undefined")return false
state.wired=true
document.addEventListener("pointermove",onPointer,{passive:true})
document.addEventListener("pointerdown",onPointer,{passive:true})
document.addEventListener("pointerout",onPointer,{passive:true})
window.addEventListener("blur",onPointer)
if(root())root().classList.add("fx-ready")
return true
}
function status(){return {wired:state.wired,hovered:state.hovered,counting:state.counting.length,layer:state.layer}}
if(typeof document!=="undefined"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init)
else init()
}
return {init,scan,count,ripple,pulse,allowed,effects,has,parse,tiltAngles,countValue,status,forget,TILT_MAX,COUNT_MS,RIPPLE_MS}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaMicro
