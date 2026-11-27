const UI_ZOOM_LEVELS=[80,90,100,110,120,130,140,150]
const UI_ZOOM_DEFAULT=100
const UI_ZOOM_SAVE_DELAY=250
const uiZoomState={percent:UI_ZOOM_DEFAULT,zoom:1,rectScale:1,viewportUnitScale:1,native:null,saveTimer:null}
function uiZoomClamp(percent){
const value=typeof percent==="boolean"||percent===null||percent===""?NaN:Number(percent)
if(!isFinite(value))return UI_ZOOM_DEFAULT
return Math.min(UI_ZOOM_LEVELS[UI_ZOOM_LEVELS.length-1],Math.max(UI_ZOOM_LEVELS[0],Math.round(value/10)*10))
}
function uiZoomStep(percent,direction){
if(!direction)return UI_ZOOM_DEFAULT
return uiZoomClamp(uiZoomClamp(percent)+(direction>0?10:-10))
}
function uiZoomKeyDirection(e){
if(!e||(e.type&&e.type!=="keydown")||!e.ctrlKey||e.altKey||e.metaKey)return null
const key=String(e.key||"")
if(key==="="||key==="+"||e.code==="NumpadAdd")return 1
if(key==="-"||e.code==="NumpadSubtract")return -1
if((key==="0"&&!e.shiftKey)||e.code==="Numpad0")return 0
if(e.code==="Equal")return 1
if(e.code==="Minus"&&!e.shiftKey)return -1
if(e.code==="Digit0"&&!e.shiftKey)return 0
return null
}
function uiZoomKeyBelongsToTerminal(target){
return !!(target&&typeof target.closest==="function"&&target.closest(".terminal-emu-host"))
}
function uiZoomScaleValue(value,factor){
return !factor||factor===1?value:value/factor
}
function uiZoomScaleRect(rect,factor){
if(!rect||!factor||factor===1)return rect
const left=rect.left/factor,top=rect.top/factor,width=rect.width/factor,height=rect.height/factor
if(typeof DOMRect==="function")return new DOMRect(left,top,width,height)
return {x:left,y:top,left,top,width,height,right:left+width,bottom:top+height}
}
function uiZoomScaleRectList(list,factor){
if(!list||!factor||factor===1)return list
const out=Array.from(list,(rect)=>uiZoomScaleRect(rect,factor))
out.item=(index)=>out[index]||null
return out
}
function uiZoomRectScaleFrom(measured,cssLength){
const ratio=Number(measured)/Number(cssLength)
return isFinite(ratio)&&ratio>0?ratio:1
}
function uiZoomViewportUnitScaleFrom(renderedViewportPx,viewportPx,zoom){
if(!zoom||zoom===1||!viewportPx)return 1
return Math.abs(renderedViewportPx-viewportPx*zoom)<Math.abs(renderedViewportPx-viewportPx)?1/zoom:1
}
function uiZoomFactor(){
return uiZoomState.zoom
}
function uiZoomToViewport(value){
return value*uiZoomState.zoom
}
function uiZoomFromScreen(value){
return uiZoomScaleValue(value,uiZoomState.zoom)
}
function uiZoomPatchRects(proto,native,key){
if(!proto)return
const one=proto.getBoundingClientRect,many=proto.getClientRects
if(typeof one==="function"){
if(key)native[key]=one
proto.getBoundingClientRect=function(){return uiZoomScaleRect(one.call(this),uiZoomState.rectScale)}
}
if(typeof many==="function")proto.getClientRects=function(){return uiZoomScaleRectList(many.call(this),uiZoomState.rectScale)}
}
function uiZoomPatchPointers(proto){
if(!proto)return
;["clientX","clientY","pageX","pageY","x","y"].forEach((name)=>{
const descriptor=Object.getOwnPropertyDescriptor(proto,name)
if(!descriptor||typeof descriptor.get!=="function"||!descriptor.configurable)return
Object.defineProperty(proto,name,{configurable:true,enumerable:descriptor.enumerable,get(){return uiZoomScaleValue(descriptor.get.call(this),uiZoomState.zoom)}})
})
}
function uiZoomPatchHitTests(proto){
if(!proto)return
;["elementFromPoint","elementsFromPoint","caretRangeFromPoint","caretPositionFromPoint"].forEach((name)=>{
const original=proto[name]
if(typeof original!=="function")return
proto[name]=function(x,y,...rest){const zoom=uiZoomState.zoom;return zoom===1?original.call(this,x,y,...rest):original.call(this,x*zoom,y*zoom,...rest)}
})
}
function uiZoomPatchViewport(scope,native){
;["innerWidth","innerHeight"].forEach((name)=>{
const descriptor=Object.getOwnPropertyDescriptor(scope,name)
if(!descriptor)return
const read=typeof descriptor.get==="function"?()=>descriptor.get.call(scope):()=>descriptor.value
native[name]=read
if(!descriptor.configurable)return
try{Object.defineProperty(scope,name,{configurable:true,enumerable:descriptor.enumerable,get(){return uiZoomScaleValue(read(),uiZoomState.zoom)}})}catch(e){}
})
}
function uiZoomInstall(scope){
if(!scope||uiZoomState.native)return false
const native={}
uiZoomPatchRects(scope.Element&&scope.Element.prototype,native,"rect")
uiZoomPatchRects(scope.Range&&scope.Range.prototype,native,"")
uiZoomPatchPointers(scope.MouseEvent&&scope.MouseEvent.prototype)
uiZoomPatchHitTests(scope.Document&&scope.Document.prototype)
uiZoomPatchHitTests(scope.ShadowRoot&&scope.ShadowRoot.prototype)
uiZoomPatchViewport(scope,native)
uiZoomState.native=native
return true
}
function uiZoomMeasure(doc,zoom){
const native=uiZoomState.native
if(!doc||!native||!native.rect||zoom===1)return {rectScale:1,viewportUnitScale:1}
const host=doc.body||doc.documentElement
const probe=doc.createElement("div")
probe.className="ui-zoom-probe"
host.appendChild(probe)
const box=native.rect.call(probe)
probe.remove()
const rectScale=uiZoomRectScaleFrom(box.width,100)
const viewportHeight=native.innerHeight?native.innerHeight():0
return {rectScale,viewportUnitScale:uiZoomViewportUnitScaleFrom(box.height*zoom/rectScale,viewportHeight,zoom)}
}
function uiZoomApply(percent){
const value=uiZoomClamp(percent)
const root=document.documentElement
const changed=value!==uiZoomState.percent
root.setAttribute("data-zoom",String(value))
uiZoomState.percent=value
uiZoomState.zoom=value/100
const measured=uiZoomMeasure(document,uiZoomState.zoom)
uiZoomState.rectScale=measured.rectScale
uiZoomState.viewportUnitScale=measured.viewportUnitScale
root.style.setProperty("--ui-vu",String(measured.viewportUnitScale))
if(changed){
window.dispatchEvent(new Event("resize"))
document.dispatchEvent(new CustomEvent("loya:zoom-changed",{detail:{zoom:value}}))
}
return value
}
function uiZoomSave(value){
clearTimeout(uiZoomState.saveTimer)
uiZoomState.saveTimer=setTimeout(()=>{bridgeCall("theme.set_zoom",[value]).catch((err)=>showToast(err&&err.message?err.message:"Could not save the zoom.","error"))},UI_ZOOM_SAVE_DELAY)
}
function uiZoomSet(percent){
const before=uiZoomState.percent
const value=uiZoomApply(percent)
if(value!==before)uiZoomSave(value)
return value
}
function uiZoomChange(direction){
const before=uiZoomState.percent
const value=uiZoomSet(uiZoomStep(before,direction))
if(value!==before&&typeof showToast==="function")showToast("Zoom "+value+"%")
return value
}
function uiZoomOnKeydown(e){
if(e.defaultPrevented||e.isComposing)return
const direction=uiZoomKeyDirection(e)
if(direction===null||uiZoomKeyBelongsToTerminal(e.target))return
e.preventDefault()
uiZoomChange(direction)
}
function initUiZoom(){
uiZoomInstall(window)
uiZoomState.percent=uiZoomClamp(document.documentElement.getAttribute("data-zoom"))
uiZoomApply(uiZoomState.percent)
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&document.documentElement&&typeof module==="undefined")initUiZoom()
if(typeof module!=="undefined"&&module.exports)module.exports={UI_ZOOM_LEVELS,UI_ZOOM_DEFAULT,uiZoomState,uiZoomClamp,uiZoomStep,uiZoomKeyDirection,uiZoomKeyBelongsToTerminal,uiZoomScaleValue,uiZoomScaleRect,uiZoomScaleRectList,uiZoomRectScaleFrom,uiZoomViewportUnitScaleFrom,uiZoomFactor,uiZoomToViewport,uiZoomFromScreen,uiZoomInstall,uiZoomMeasure}
