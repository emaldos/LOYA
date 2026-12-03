let toastHistory=[]
const TOAST_HISTORY_MAX=50
const TOAST_REPEAT_MS=10000
const TOAST_SHOW_MS=2500
const TOAST_ERROR_SHOW_MS=5000
const TOAST_ACTION_SHOW_MS=8000
const TOAST_HOVER_RESUME_MS=1600
const TOAST_HOVER_LIMIT_MS=12000
let toastLastId=0
function toastShowMs(type,hasAction){return hasAction?TOAST_ACTION_SHOW_MS:type==="error"?TOAST_ERROR_SHOW_MS:TOAST_SHOW_MS}
function toastHoldTimer(el,close,showMs){
let timer=setTimeout(close,showMs||TOAST_SHOW_MS)
const limit=setTimeout(close,Math.max(showMs||TOAST_SHOW_MS,TOAST_HOVER_LIMIT_MS))
el.addEventListener("mouseenter",()=>clearTimeout(timer))
el.addEventListener("mouseleave",()=>{clearTimeout(timer);timer=setTimeout(close,TOAST_HOVER_RESUME_MS)})
return ()=>{clearTimeout(timer);clearTimeout(limit)}
}
function toastAction(options){
const action=options&&options.action
return action&&typeof action.onClick==="function"?{label:String(action.label||"Open"),onClick:action.onClick}:null
}
function showToast(message,type,place,options){
let host=document.getElementById("toastHost")
if(!host){
host=document.createElement("div")
host.id="toastHost"
host.className="toast-host"
document.body.appendChild(host)
}
const entry=toastRecord(message,type,{place})
const el=document.createElement("div")
const action=toastAction(options)
el.className="toast"+(type==="error"?" toast-error":"")+(typeof LoyaNotify==="undefined"?"":" toast-click")+(action?" toast-with-action":"")
el.title=toastCanGo(entry)?toastGoLabel(entry):typeof LoyaNotify==="undefined"?"":"Show details"
let stopTimers=()=>{}
let closed=false
const close=()=>{
if(closed)return
closed=true
stopTimers()
el.classList.remove("show")
setTimeout(()=>el.remove(),200)
}
if(action){
const text=document.createElement("span")
text.className="toast-text"
text.textContent=message
const button=document.createElement("button")
button.type="button"
button.className="toast-action"
button.textContent=action.label
button.addEventListener("click",(event)=>{event.stopPropagation();close();action.onClick()})
el.appendChild(text)
el.appendChild(button)
}else{
const text=document.createElement("span")
text.className="toast-text"
text.textContent=message
el.appendChild(text)
}
const closeButton=document.createElement("button")
closeButton.type="button"
closeButton.className="toast-close"
closeButton.setAttribute("aria-label","Close notification")
closeButton.title="Close"
closeButton.innerHTML='<i class="icon icon-close" aria-hidden="true"></i>'
closeButton.addEventListener("click",(event)=>{event.stopPropagation();close()})
el.appendChild(closeButton)
host.appendChild(el)
el.addEventListener("click",()=>{close();toastActivate(entry)})
requestAnimationFrame(()=>el.classList.add("show"))
stopTimers=toastHoldTimer(el,close,toastShowMs(type,!!action))
}
// A bell entry without a toast; onClick (optional) runs when the entry is clicked in the history popover.
function toastAddHistory(message,type,onClick,place){
return toastRecord(message,type,{place,onClick:typeof onClick==="function"?onClick:null})
}
function toastActivePage(){
const page=typeof document.querySelector==="function"?document.querySelector(".page.active"):null
return page&&page.dataset?page.dataset.page||"":""
}
function toastPlaceKey(place){
return place?[place.kind,place.id,place.name,place.page].join("|"):""
}
function toastRecord(message,type,extra){
const text=String(message===undefined||message===null?"":message),kind=type||"info",now=Date.now(),last=toastHistory[0]
const place=extra.place&&typeof extra.place==="object"?extra.place:null,onClick=extra.onClick||null,page=toastActivePage()
if(last&&!onClick&&!last.onClick&&last.message===text&&last.type===kind&&last.page===page&&now-last.ts<TOAST_REPEAT_MS&&toastPlaceKey(last.place)===toastPlaceKey(place)){
last.count+=1
last.ts=now
last.seen=false
toastUpdateBadge()
return last
}
toastLastId+=1
const entry={id:toastLastId,message:text,type:kind,ts:now,seen:false,count:1,page,place,onClick}
toastHistory.unshift(entry)
if(toastHistory.length>TOAST_HISTORY_MAX)toastHistory.length=TOAST_HISTORY_MAX
toastUpdateBadge()
return entry
}
function toastCanGo(entry){
return !!entry&&(!!entry.onClick||typeof LoyaNotify!=="undefined"&&LoyaNotify.known(entry.place))
}
function toastGoLabel(entry){
return entry.onClick?"Open":LoyaNotify.label(entry.place)
}
function toastActivate(entry){
if(typeof LoyaNotify==="undefined"){if(entry.onClick)entry.onClick();return}
if(toastCanGo(entry))LoyaNotify.go(entry)
else LoyaNotify.card(entry)
}
function toastRemove(entry){
toastHistory=toastHistory.filter((item)=>item!==entry)
toastUpdateBadge()
}
function toastUpdateBadge(){
const badge=document.getElementById("titlebarNotifyBadge")
if(!badge)return
badge.classList.toggle("hidden",!toastHistory.some((t)=>!t.seen))
}
// Escapes quotes too: the result is also placed inside HTML attributes (title, data-*, value). The old textContent/innerHTML
// trick left " unescaped, so a saved name like  " onmouseover="...  injected a handler with full bridge access.
function toastEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function toastRelativeTime(ts){
const delta=Math.max(0,Date.now()-ts)
if(delta<60000)return "Just now"
if(delta<3600000)return Math.floor(delta/60000)+"m ago"
if(delta<86400000)return Math.floor(delta/3600000)+"h ago"
return Math.floor(delta/86400000)+"d ago"
}
function closeToastHistory(){
const existing=document.getElementById("toastHistoryPopover")
if(existing)existing.remove()
document.removeEventListener("mousedown",toastHistoryOutsideClick,true)
document.removeEventListener("keydown",toastHistoryKey,true)
const bell=document.getElementById("btnToastHistory")
if(bell&&bell.dataset.heldTitle){bell.title=bell.dataset.heldTitle;delete bell.dataset.heldTitle}
}
// The bell itself is not "outside": its click handler toggles, so a second click closes instead of close-then-reopen.
function toastHistoryOutsideClick(e){
const pop=document.getElementById("toastHistoryPopover"),bell=document.getElementById("btnToastHistory")
if(pop&&!pop.contains(e.target)&&!(bell&&bell.contains(e.target)))closeToastHistory()
}
function toastHistoryKey(e){if(e.key==="Escape"){e.stopPropagation();closeToastHistory();const b=document.getElementById("btnToastHistory");if(b)b.focus()}}
function toastRowHtml(entry){
const go=toastCanGo(entry),label=go?toastGoLabel(entry):"Show details"
const icon=entry.type==="error"?"icon-warning":entry.type==="success"?"icon-check":"icon-info"
const meta=`<span class="toast-history-time">${toastRelativeTime(entry.ts)}</span>${entry.count>1?`<span class="toast-history-count">${entry.count} times</span>`:""}${go?`<span class="toast-history-go">${toastEscapeHtml(label)}</span>`:""}`
const main=`<button type="button" class="toast-history-main" title="${toastEscapeHtml(label)}"><i class="icon ${icon}" aria-hidden="true"></i><span class="toast-history-text"><span class="toast-history-msg">${toastEscapeHtml(entry.message)}</span><span class="toast-history-meta">${meta}</span></span></button>`
const info=go?'<button type="button" class="toast-history-info" data-info title="Show details" aria-label="Show details"><i class="icon icon-dots" aria-hidden="true"></i></button>':""
return `<div class="toast-history-row${entry.type==="error"?" error":""}${entry.fresh?" unread":""}" data-id="${entry.id}">${main}${info}</div>`
}
function toastRenderHistory(pop){
if(!toastHistory.length){
pop.innerHTML='<div class="toast-history-head"><div class="toast-history-title">Notifications</div></div><div class="toast-history-empty">No notifications yet.</div>'
return
}
pop.innerHTML=`<div class="toast-history-head"><div class="toast-history-title">Notifications</div><button type="button" class="toast-history-clear" data-clear>Clear all</button></div><div class="toast-history-list">${toastHistory.map(toastRowHtml).join("")}</div>`
}
function toastHistoryClick(e,pop,anchorEl){
if(e.target.closest("[data-clear]")){
toastHistory=[]
toastUpdateBadge()
toastRenderHistory(pop)
anchorEl.focus()
return
}
const row=e.target.closest(".toast-history-row")
const entry=row?toastHistory.find((item)=>item.id===Number(row.dataset.id)):null
if(!entry)return
closeToastHistory()
if(e.target.closest("[data-info]")&&typeof LoyaNotify!=="undefined")LoyaNotify.card(entry)
else toastActivate(entry)
}
function openToastHistory(anchorEl){
if(document.getElementById("toastHistoryPopover")){closeToastHistory();return}
closeToastHistory()
toastHistory.forEach((t)=>{t.fresh=!t.seen;t.seen=true})
toastUpdateBadge()
const pop=document.createElement("div")
pop.id="toastHistoryPopover"
pop.className="toast-history-popover glass-panel"
toastRenderHistory(pop)
pop.addEventListener("click",(e)=>toastHistoryClick(e,pop,anchorEl))
document.body.appendChild(pop)
// GTK keeps the native tooltip on screen after the click, over the popover header: no title while it is open.
if(anchorEl.title){anchorEl.dataset.heldTitle=anchorEl.title;anchorEl.removeAttribute("title")}
const rect=anchorEl.getBoundingClientRect()
pop.style.left=Math.round(Math.max(8,Math.min(rect.left,window.innerWidth-356)))+"px"
pop.style.top=Math.round(rect.bottom+6)+"px"
setTimeout(()=>{if(!document.getElementById("toastHistoryPopover"))return;document.addEventListener("mousedown",toastHistoryOutsideClick,true);document.addEventListener("keydown",toastHistoryKey,true)},0)
}
function initToastHistory(){
document.getElementById("btnToastHistory").addEventListener("click",(e)=>openToastHistory(e.currentTarget))
}
