const LOCK_VISUAL_SWEEP_MILLISECONDS=760
const LOCK_VISUAL_SHAKE_MILLISECONDS=420
const START_SPLASH_FAILSAFE_MILLISECONDS=2600
const START_SPLASH_REVEAL_MILLISECONDS=460
const lockVisualState={attempted:false,visible:false,started:false,frame:0,startedAt:0,splashDone:false}
function lockVisualOverlay(){return document.getElementById("lockOverlay")}
function lockVisualIsShown(overlay){return !!overlay&&!!overlay.classList&&!overlay.classList.contains("hidden")}
function lockVisualReduced(){return document.documentElement.getAttribute("data-motion")==="reduce"}
function lockVisualCanvas(overlay){
let canvas=overlay.querySelector(".lock-backdrop")
if(canvas)return canvas
canvas=document.createElement("canvas")
canvas.className="lock-backdrop"
canvas.setAttribute("aria-hidden","true")
canvas.width=1
canvas.height=1
overlay.insertBefore(canvas,overlay.firstChild)
return canvas
}
function lockVisualPaint(){
const overlay=lockVisualOverlay()
if(!lockVisualIsShown(overlay))return ""
const engine=window.backgroundEngine
const canvas=lockVisualCanvas(overlay)
const style=engine&&typeof engine.paintStill==="function"?engine.paintStill(canvas,{width:overlay.clientWidth,height:overlay.clientHeight}):""
overlay.setAttribute("data-lock-backdrop",style||"none")
return style||""
}
function lockVisualRelease(){
const overlay=lockVisualOverlay()
const canvas=overlay?overlay.querySelector(".lock-backdrop"):null
if(canvas){canvas.width=1;canvas.height=1}
}
function lockVisualSweep(){
if(lockVisualReduced()||!document.body)return null
const sweep=document.createElement("div")
sweep.className="lock-sweep"
sweep.setAttribute("aria-hidden","true")
document.body.appendChild(sweep)
setTimeout(()=>sweep.remove(),LOCK_VISUAL_SWEEP_MILLISECONDS)
return sweep
}
function lockVisualShake(){
const overlay=lockVisualOverlay()
const box=overlay?overlay.querySelector(".lock-box"):null
if(!box||lockVisualReduced())return false
box.classList.remove("lock-shake")
void box.offsetWidth
box.classList.add("lock-shake")
setTimeout(()=>box.classList.remove("lock-shake"),LOCK_VISUAL_SHAKE_MILLISECONDS)
return true
}
function lockVisualOverlayChanged(){
const shown=lockVisualIsShown(lockVisualOverlay())
if(shown===lockVisualState.visible)return
lockVisualState.visible=shown
if(shown){
lockVisualState.attempted=false
startSplashFinish()
lockVisualPaint()
return
}
const attempted=lockVisualState.attempted
lockVisualState.attempted=false
lockVisualRelease()
if(attempted)lockVisualSweep()
}
function lockVisualErrorChanged(){
const error=document.getElementById("lockError")
if(lockVisualState.attempted&&lockVisualState.visible&&error&&!error.classList.contains("hidden"))lockVisualShake()
}
function lockVisualNoteAttempt(event){
const target=event.target
if(!target||typeof target.closest!=="function")return
if(event.type==="click"&&target.closest("#lockSubmitBtn"))lockVisualState.attempted=true
if(event.type==="keydown"&&event.key==="Enter"&&target.closest("#lockPinInput"))lockVisualState.attempted=true
}
function lockVisualRepaintSoon(){
if(!lockVisualState.visible||lockVisualState.frame||typeof requestAnimationFrame!=="function")return
lockVisualState.frame=requestAnimationFrame(()=>{
lockVisualState.frame=0
lockVisualPaint()
})
}
function startSplashFinish(){
if(lockVisualState.splashDone)return
lockVisualState.splashDone=true
const root=document.documentElement
if(!root.hasAttribute("data-start"))return
const late=Date.now()-lockVisualState.startedAt>=START_SPLASH_FAILSAFE_MILLISECONDS
if(late||lockVisualReduced()){root.removeAttribute("data-start");return}
root.setAttribute("data-start","ready")
setTimeout(()=>root.removeAttribute("data-start"),START_SPLASH_REVEAL_MILLISECONDS)
}
function lockVisualStart(){
if(lockVisualState.started)return
lockVisualState.started=true
lockVisualState.startedAt=Date.now()
const overlay=lockVisualOverlay()
document.addEventListener("loya:page-shown",startSplashFinish)
setTimeout(startSplashFinish,START_SPLASH_FAILSAFE_MILLISECONDS+START_SPLASH_REVEAL_MILLISECONDS)
if(!overlay)return
overlay.addEventListener("click",lockVisualNoteAttempt,true)
overlay.addEventListener("keydown",lockVisualNoteAttempt,true)
if(typeof MutationObserver==="function"){
new MutationObserver(lockVisualOverlayChanged).observe(overlay,{attributes:true,attributeFilter:["class"]})
const error=document.getElementById("lockError")
if(error)new MutationObserver(lockVisualErrorChanged).observe(error,{attributes:true,attributeFilter:["class"]})
}
window.addEventListener("resize",lockVisualRepaintSoon)
if(window.backgroundEngine&&typeof window.backgroundEngine.onChange==="function")window.backgroundEngine.onChange(lockVisualRepaintSoon)
lockVisualOverlayChanged()
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&typeof document.addEventListener==="function"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",lockVisualStart)
else lockVisualStart()
}
if(typeof module!=="undefined"&&module.exports)module.exports={lockVisualState,lockVisualPaint,lockVisualSweep,lockVisualShake,lockVisualOverlayChanged,lockVisualErrorChanged,lockVisualNoteAttempt,lockVisualRelease,startSplashFinish,lockVisualStart,START_SPLASH_FAILSAFE_MILLISECONDS}
