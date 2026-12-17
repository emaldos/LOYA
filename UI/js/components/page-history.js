const PAGE_HISTORY_LIMIT=50
const pageHistoryState={current:"",back:[],forward:[],pending:"",pendingDirection:""}
function pageHistoryRecord(state,page){
if(!page||page===state.current)return state
if(state.pending&&page===state.pending){
state.pending=""
state.pendingDirection=""
state.current=page
return state
}
state.pending=""
state.pendingDirection=""
if(state.current){
state.back.push(state.current)
if(state.back.length>PAGE_HISTORY_LIMIT)state.back.shift()
}
state.forward=[]
state.current=page
return state
}
function pageHistoryStep(state,direction){
const from=direction==="back"?state.back:state.forward
const to=direction==="back"?state.forward:state.back
while(from.length&&from[from.length-1]===state.current)from.pop()
if(!from.length)return ""
const target=from.pop()
if(state.current)to.push(state.current)
state.pending=target
state.pendingDirection=direction
return target
}
function pageHistoryBlocked(){
if(typeof document==="undefined")return true
const root=document.documentElement
if(root&&root.classList&&root.classList.contains("panic-locked"))return true
const lock=document.getElementById("lockOverlay")
return !!(lock&&!lock.classList.contains("hidden"))
}
function pageHistoryGo(direction){
if(pageHistoryBlocked()||typeof goToPage!=="function")return ""
const target=pageHistoryStep(pageHistoryState,direction)
if(target)goToPage(target)
return target
}
function pageHistoryDirection(event){
if(!event)return ""
if(event.type==="mouseup"&&event.button===3)return "back"
if(event.type==="mouseup"&&event.button===4)return "forward"
if(event.type==="keydown"&&event.key==="BrowserBack")return "back"
if(event.type==="keydown"&&event.key==="BrowserForward")return "forward"
return ""
}
function pageHistoryOnInput(event){
const direction=pageHistoryDirection(event)
if(!direction)return
event.preventDefault()
pageHistoryGo(direction)
}
function initPageHistory(){
if(typeof document==="undefined"||pageHistoryState.wired)return
pageHistoryState.wired=true
const active=document.querySelector(".page.active")
if(active&&active.dataset&&active.dataset.page)pageHistoryState.current=active.dataset.page
document.addEventListener("loya:page-shown",(event)=>{if(event.detail&&event.detail.page)pageHistoryRecord(pageHistoryState,event.detail.page)})
window.addEventListener("mouseup",pageHistoryOnInput)
window.addEventListener("keydown",pageHistoryOnInput)
}
if(typeof document!=="undefined"){if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",initPageHistory);else initPageHistory()}
if(typeof module!=="undefined"&&module.exports)module.exports={PAGE_HISTORY_LIMIT,pageHistoryRecord,pageHistoryStep,pageHistoryDirection}
