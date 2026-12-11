const CAPTURE_CLOSE_DELAY_MS=650
const CAPTURE_MIN_DRAG_PIXELS=6
const CAPTURE_NO_PROJECT_LABEL="Quick Space (no project)"
const captureState={mode:"note",kind:"note",token:"",area:null,busy:false,imageSource:"",closeTimer:null}
function captureClamp(value){return Math.min(1,Math.max(0,value))}
function captureAreaFromPoints(start,end,box){
if(!box||!(box.width>0)||!(box.height>0))return null
if(Math.abs(end.x-start.x)<CAPTURE_MIN_DRAG_PIXELS||Math.abs(end.y-start.y)<CAPTURE_MIN_DRAG_PIXELS)return null
const left=captureClamp((Math.min(start.x,end.x)-box.left)/box.width)
const top=captureClamp((Math.min(start.y,end.y)-box.top)/box.height)
const right=captureClamp((Math.max(start.x,end.x)-box.left)/box.width)
const bottom=captureClamp((Math.max(start.y,end.y)-box.top)/box.height)
if(right<=left||bottom<=top)return null
return {x:left,y:top,w:right-left,h:bottom-top}
}
function captureAreaLabel(area,width,height){
if(!area)return "Whole image, "+width+" x "+height
return "Area "+Math.round(area.w*width)+" x "+Math.round(area.h*height)
}
function captureMergeText(existing,incoming){
const current=String(existing||"")
const added=String(incoming||"")
if(!current.trim())return added
return current.replace(/\s+$/,"")+"\n"+added
}
function captureSavedText(saved){
const result=saved||{}
if(result.place==="evidence")return (result.sealed?"Saved as sealed evidence":"Saved as evidence")+(result.project_name?" in "+result.project_name:"")
if(result.place==="inbox")return "Saved to the inbox of "+result.project_name
return "Saved to Quick Space"
}
function captureIsLockedError(error){return /locked/i.test(String((error&&error.message)||error||""))}
function captureErrorText(error,fallback){
const text=String((error&&error.message)||error||"").replace(/^Error:\s*/,"")
return text||fallback
}
function captureElement(id){return document.getElementById(id)}
function captureSetStatus(text,kind){
const status=captureElement("captureStatus")
status.textContent=text||""
status.classList.toggle("error",kind==="error")
status.classList.toggle("success",kind==="success")
}
function captureSetBusy(busy){
captureState.busy=!!busy
captureElement("captureSave").disabled=!!busy
document.querySelectorAll(".capture-action").forEach((button)=>{button.disabled=!!busy})
}
function captureMarkAction(action){
document.querySelectorAll(".capture-action").forEach((button)=>{
const active=button.dataset.action===action
button.classList.toggle("active",active)
button.setAttribute("aria-pressed",active?"true":"false")
})
}
function captureProjectUid(){return captureElement("captureProject").value||""}
function captureFillProjects(context){
const select=captureElement("captureProject")
select.textContent=""
const none=document.createElement("option")
none.value=""
none.textContent=CAPTURE_NO_PROJECT_LABEL
select.appendChild(none)
;((context&&context.projects)||[]).forEach((project)=>{
const option=document.createElement("option")
option.value=project.uid
option.textContent=project.name
select.appendChild(option)
})
select.value=(context&&context.project_uid)||""
if(select.value!==((context&&context.project_uid)||""))select.value=""
}
function captureDrawSelection(){
const selection=captureElement("captureSelection")
const image=captureElement("capturePreview")
const area=captureState.area
captureElement("captureArea").textContent=captureAreaLabel(area,captureState.width||0,captureState.height||0)
if(!area){selection.classList.add("hidden");return}
const stage=captureElement("captureStage").getBoundingClientRect()
const box=image.getBoundingClientRect()
selection.style.left=(box.left-stage.left+area.x*box.width)+"px"
selection.style.top=(box.top-stage.top+area.y*box.height)+"px"
selection.style.width=(area.w*box.width)+"px"
selection.style.height=(area.h*box.height)+"px"
selection.classList.remove("hidden")
}
function captureShowNote(kind){
captureState.mode="note"
captureState.kind=kind||"note"
captureState.token=""
captureState.area=null
captureState.imageSource=""
captureElement("captureFrame").dataset.mode="note"
captureElement("capturePreview").removeAttribute("src")
captureElement("captureTitle").value=""
captureElement("captureHint").textContent="Enter saves, Shift+Enter adds a line, Esc closes"
captureMarkAction(captureState.kind==="clipboard"?"clipboard":"note")
captureDrawSelection()
captureElement("captureText").focus()
}
function captureShowImage(shot){
captureState.mode="image"
captureState.token=shot.token
captureState.area=null
captureState.width=shot.width
captureState.height=shot.height
captureState.imageSource=shot.source
captureElement("captureFrame").dataset.mode="image"
const image=captureElement("capturePreview")
image.onload=captureDrawSelection
image.src=shot.preview
captureElement("captureHint").textContent="Drag to pick an area, double-click for the whole image, Enter saves, Esc closes"
captureMarkAction(shot.source==="clipboard"?"clipboard":"screenshot")
captureDrawSelection()
captureElement("captureTitle").focus()
}
function captureLeaveImage(){
const token=captureState.token
if(!token)return Promise.resolve(false)
captureState.token=""
return bridgeCall("capture.discard",[token]).catch(()=>false).then(()=>bridgeCall("window.set_mode",["compact"])).catch(()=>false)
}
function captureFail(error,fallback){
captureSetBusy(false)
if(captureIsLockedError(error)){captureShowLocked();return}
captureSetStatus(captureErrorText(error,fallback),"error")
}
function captureShowLocked(){
captureElement("captureLocked").classList.remove("hidden")
captureElement("captureText").value=""
captureElement("capturePreview").removeAttribute("src")
captureState.token=""
setTimeout(()=>captureClose(),CAPTURE_CLOSE_DELAY_MS*2)
}
function captureClose(){
if(captureState.closeTimer){clearTimeout(captureState.closeTimer);captureState.closeTimer=null}
return bridgeCall("window.close",[]).catch(()=>false)
}
function captureSaved(saved){
captureSetBusy(false)
captureSetStatus(captureSavedText(saved),"success")
captureElement("captureText").value=""
captureState.token=""
captureState.closeTimer=setTimeout(()=>{captureState.closeTimer=null;captureClose()},CAPTURE_CLOSE_DELAY_MS)
}
function captureSave(){
if(captureState.busy)return Promise.resolve(false)
if(captureState.mode==="image"){
if(!captureState.token){captureSetStatus("Take the capture again.","error");return Promise.resolve(false)}
captureSetBusy(true)
captureSetStatus("Saving...")
return bridgeCall("capture.save_image",[captureState.token,captureState.area,captureElement("captureTitle").value,captureProjectUid()]).then(captureSaved).catch((error)=>captureFail(error,"The image was not saved."))
}
const text=captureElement("captureText").value
if(!text.trim()){captureSetStatus("Type something first.","error");return Promise.resolve(false)}
captureSetBusy(true)
captureSetStatus("Saving...")
return bridgeCall("capture.save_note",[text,captureProjectUid(),captureState.kind]).then(captureSaved).catch((error)=>captureFail(error,"The note was not saved."))
}
function captureFromClipboard(){
if(captureState.busy)return Promise.resolve(false)
captureSetBusy(true)
captureSetStatus("Reading the clipboard...")
return captureLeaveImage().then(()=>bridgeCall("capture.clipboard",[])).then((found)=>{
captureSetBusy(false)
captureSetStatus("")
if(!found||found.kind==="empty"){captureShowNote("note");captureSetStatus("The clipboard has no text or image.","error");return false}
if(found.kind==="image")return bridgeCall("window.set_mode",["image"]).catch(()=>false).then(()=>{captureShowImage(found);return true})
const field=captureElement("captureText")
field.value=captureMergeText(field.value,found.text)
captureShowNote("clipboard")
if(found.truncated)captureSetStatus("The clipboard text was cut to the size limit.","error")
return true
}).catch((error)=>captureFail(error,"The clipboard could not be read."))
}
function captureFromScreen(){
if(captureState.busy)return Promise.resolve(false)
captureSetBusy(true)
captureSetStatus("Capturing the screen...")
return captureLeaveImage().then(()=>bridgeCall("capture.screenshot",[])).then((shot)=>{
captureSetBusy(false)
captureSetStatus("")
captureShowImage(shot)
return true
}).catch((error)=>{bridgeCall("window.set_mode",["compact"]).catch(()=>false);captureShowNote("note");captureFail(error,"The screenshot could not be taken.")})
}
function captureToNote(){
if(captureState.busy)return Promise.resolve(false)
captureSetStatus("")
return captureLeaveImage().then(()=>{captureShowNote("note");return true})
}
function captureLoadContext(){
return bridgeCall("capture.context",[]).then((context)=>{captureFillProjects(context);return context}).catch((error)=>{
if(captureIsLockedError(error))captureShowLocked()
else captureSetStatus(captureErrorText(error,"The projects could not be loaded."),"error")
return null
})
}
function captureOpened(fresh){
if(captureState.closeTimer){clearTimeout(captureState.closeTimer);captureState.closeTimer=null}
if(typeof themeApplyAll==="function")themeApplyAll().catch(()=>{})
if(fresh!==false){
captureElement("captureLocked").classList.add("hidden")
captureElement("captureText").value=""
captureSetBusy(false)
captureSetStatus("")
captureShowNote("note")
captureLoadContext()
}
if(captureState.mode==="image")captureElement("captureTitle").focus()
else captureElement("captureText").focus()
return true
}
function captureWireDrag(){
const bar=captureElement("captureTopbar")
let dragging=false,anchorX=0,anchorY=0
const toViewport=(value)=>typeof uiZoomToViewport==="function"?uiZoomToViewport(value):value
bar.addEventListener("mousedown",(event)=>{
if(event.target.closest("button")||event.target.closest("select"))return
dragging=true;anchorX=toViewport(event.clientX);anchorY=toViewport(event.clientY);event.preventDefault()
})
window.addEventListener("mousemove",(event)=>{if(dragging)bridgeCall("window.drag_to",[event.screenX-anchorX,event.screenY-anchorY]).catch(()=>{})})
window.addEventListener("mouseup",()=>{dragging=false})
}
function captureWireSelection(){
const stage=captureElement("captureStage")
const image=captureElement("capturePreview")
let start=null
stage.addEventListener("mousedown",(event)=>{
if(captureState.mode!=="image"||event.button!==0)return
start={x:event.clientX,y:event.clientY}
event.preventDefault()
})
window.addEventListener("mousemove",(event)=>{
if(!start)return
captureState.area=captureAreaFromPoints(start,{x:event.clientX,y:event.clientY},image.getBoundingClientRect())
captureDrawSelection()
})
window.addEventListener("mouseup",()=>{start=null})
stage.addEventListener("dblclick",()=>{captureState.area=null;captureDrawSelection()})
window.addEventListener("resize",captureDrawSelection)
}
function captureOnKey(event){
if(event.key==="Escape"){event.preventDefault();captureClose();return}
if(event.key!=="Enter"||event.isComposing)return
if(event.target&&event.target.closest&&event.target.closest("button,select"))return
if(captureState.mode==="note"&&event.shiftKey)return
event.preventDefault()
captureSave()
}
function captureInit(){
if(typeof themeApplyAll==="function")themeApplyAll().catch(()=>{})
bridgeCall("window.chrome",[]).then((chrome)=>{document.documentElement.classList.toggle("window-rounded",!!(chrome&&chrome.rounded))}).catch(()=>{})
captureWireDrag()
captureWireSelection()
document.addEventListener("keydown",captureOnKey)
captureElement("captureText").addEventListener("input",()=>{if(!captureState.busy)captureSetStatus("")})
captureElement("captureClose").addEventListener("click",()=>captureClose())
captureElement("captureSave").addEventListener("click",()=>captureSave())
const handlers={note:captureToNote,clipboard:captureFromClipboard,screenshot:captureFromScreen}
document.querySelectorAll(".capture-action").forEach((button)=>button.addEventListener("click",()=>handlers[button.dataset.action]()))
bridgeCall("security.is_locked",[]).then((locked)=>{if(locked)captureShowLocked();else captureOpened(true)}).catch(()=>captureOpened(true))
}
if(typeof document!=="undefined"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",captureInit)
else captureInit()
}
if(typeof module!=="undefined"&&module.exports)module.exports={captureAreaFromPoints,captureAreaLabel,captureMergeText,captureSavedText,captureIsLockedError,captureErrorText,captureClamp}
