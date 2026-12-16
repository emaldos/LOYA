let toastHistory=[]
const TOAST_HISTORY_MAX=50
const TOAST_REPEAT_MS=10000
const TOAST_SHOW_MS=2500
const TOAST_ERROR_SHOW_MS=5000
const TOAST_ACTION_SHOW_MS=8000
const TOAST_HOVER_RESUME_MS=1600
const TOAST_HOVER_LIMIT_MS=12000
let toastLastId=0
const TOAST_STACK_MAX=3
const TOAST_KINDS={error:"error",danger:"error",success:"success",ok:"success",done:"success",warning:"warning",warn:"warning",info:"info"}
const TOAST_FILTERS=[["all","All"],["error","Problems"],["warning","Warnings"],["success","Done"],["info","Info"]]
let toastOpen=[]
let toastHistoryFilter="all"
function toastKind(type){
const name=String(type||"").toLowerCase()
return Object.prototype.hasOwnProperty.call(TOAST_KINDS,name)?TOAST_KINDS[name]:"info"
}
function toastStackOverflow(open,limit){
const extra=open.length-(limit||TOAST_STACK_MAX)
return extra>0?open.slice(0,extra):[]
}
function toastShowMs(type,hasAction){return hasAction?TOAST_ACTION_SHOW_MS:type==="error"?TOAST_ERROR_SHOW_MS:TOAST_SHOW_MS}
function toastHoldTimer(el,close,showMs){
let timer=setTimeout(close,showMs||TOAST_SHOW_MS)
let flip=false
const limit=setTimeout(close,Math.max(showMs||TOAST_SHOW_MS,TOAST_HOVER_LIMIT_MS))
if(el.style&&typeof el.style.setProperty==="function")el.style.setProperty("--toast-ms",(showMs||TOAST_SHOW_MS)+"ms")
el.addEventListener("mouseenter",()=>clearTimeout(timer))
el.addEventListener("mouseleave",()=>{
clearTimeout(timer)
timer=setTimeout(close,TOAST_HOVER_RESUME_MS)
flip=!flip
el.classList.remove(flip?"toast-line-b":"toast-line-a")
el.classList.add(flip?"toast-line-a":"toast-line-b")
})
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
const key=options&&options.key?String(options.key):""
const entry=toastRecord(message,type,{place,key})
const el=document.createElement("div")
const action=toastAction(options)
const replaced=key?toastOpen.find((item)=>item.key===key):null
if(replaced)replaced.close(true)
el.className="toast toast-kind-"+toastKind(type)+(type==="error"?" toast-error":"")+(typeof LoyaNotify==="undefined"?"":" toast-click")+(action?" toast-with-action":"")
el.title=toastCanGo(entry)?toastGoLabel(entry):typeof LoyaNotify==="undefined"?"":"Show details"
let stopTimers=()=>{}
let closed=false
const close=(now)=>{
if(closed)return
closed=true
stopTimers()
toastOpen=toastOpen.filter((item)=>item.el!==el)
el.classList.remove("show")
if(now===true)el.remove()
else setTimeout(()=>el.remove(),200)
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
el.setAttribute("role",toastKind(type)==="error"?"alert":"status")
host.appendChild(el)
toastOpen.push({el,close,key})
toastStackOverflow(toastOpen).forEach((item)=>item.close())
el.addEventListener("click",()=>{close();toastActivate(entry)})
if(replaced)el.classList.add("show")
else requestAnimationFrame(()=>el.classList.add("show"))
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
const keyed=extra.key?toastHistory.find((item)=>item.key===extra.key):null
if(keyed){
keyed.message=text
keyed.type=kind
keyed.ts=now
keyed.seen=false
toastHistory=[keyed].concat(toastHistory.filter((item)=>item!==keyed))
toastUpdateBadge()
return keyed
}
if(last&&!onClick&&!last.onClick&&last.message===text&&last.type===kind&&last.page===page&&now-last.ts<TOAST_REPEAT_MS&&toastPlaceKey(last.place)===toastPlaceKey(place)){
last.count+=1
last.ts=now
last.seen=false
toastUpdateBadge()
return last
}
toastLastId+=1
const entry={id:toastLastId,message:text,type:kind,ts:now,seen:false,count:1,page,place,onClick,key:extra.key||""}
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
const kind=toastKind(entry.type)
const icon=kind==="error"||kind==="warning"?"icon-warning":kind==="success"?"icon-check":"icon-info"
const meta=`<span class="toast-history-time">${toastRelativeTime(entry.ts)}</span>${entry.count>1?`<span class="toast-history-count">${entry.count} times</span>`:""}${go?`<span class="toast-history-go">${toastEscapeHtml(label)}</span>`:""}`
const main=`<button type="button" class="toast-history-main" title="${toastEscapeHtml(label)}"><i class="icon ${icon}" aria-hidden="true"></i><span class="toast-history-text"><span class="toast-history-msg">${toastEscapeHtml(entry.message)}</span><span class="toast-history-meta">${meta}</span></span></button>`
const info=go?'<button type="button" class="toast-history-info" data-info title="Show details" aria-label="Show details"><i class="icon icon-dots" aria-hidden="true"></i></button>':""
return `<div class="toast-history-row${entry.type==="error"?" error":""}${entry.fresh?" unread":""}" data-kind="${kind}" data-id="${entry.id}">${main}${info}</div>`
}
function toastDayKey(ts){
const day=new Date(ts)
return day.getFullYear()*10000+(day.getMonth()+1)*100+day.getDate()
}
function toastDayLabel(ts,now){
const today=new Date(typeof now==="number"?now:Date.now())
const yesterday=new Date(today.getFullYear(),today.getMonth(),today.getDate()-1)
const key=toastDayKey(ts)
if(key===toastDayKey(today.getTime()))return "Today"
if(key===toastDayKey(yesterday.getTime()))return "Yesterday"
return new Date(ts).toLocaleDateString(undefined,{weekday:"short",day:"numeric",month:"short"})
}
function toastHistoryGroups(entries,filter,now){
const groups=[]
;(entries||[]).filter((entry)=>!filter||filter==="all"||toastKind(entry.type)===filter).forEach((entry)=>{
const key=toastDayKey(entry.ts)
const last=groups[groups.length-1]
if(last&&last.key===key)last.entries.push(entry)
else groups.push({key,label:toastDayLabel(entry.ts,now),entries:[entry]})
})
return groups
}
function toastHistoryCounts(entries){
const counts={all:0,error:0,warning:0,success:0,info:0}
;(entries||[]).forEach((entry)=>{counts.all+=1;counts[toastKind(entry.type)]+=1})
return counts
}
function toastFiltersHtml(counts){
return TOAST_FILTERS.filter((filter)=>filter[0]==="all"||counts[filter[0]]>0).map((filter)=>`<button type="button" class="toast-history-filter${toastHistoryFilter===filter[0]?" active":""}" data-filter="${filter[0]}" data-kind="${filter[0]}" aria-pressed="${toastHistoryFilter===filter[0]?"true":"false"}">${filter[1]}<span class="toast-history-filter-count">${counts[filter[0]]}</span></button>`).join("")
}
function toastRenderHistory(pop){
if(!toastHistory.length){
pop.innerHTML='<div class="toast-history-head"><div class="toast-history-title">Notifications</div></div><div class="toast-history-empty">No notifications yet.</div>'
return
}
const counts=toastHistoryCounts(toastHistory)
if(toastHistoryFilter!=="all"&&!counts[toastHistoryFilter])toastHistoryFilter="all"
const groups=toastHistoryGroups(toastHistory,toastHistoryFilter)
const list=groups.map((group)=>`<div class="toast-history-day"><span>${toastEscapeHtml(group.label)}</span><span class="toast-history-day-count">${group.entries.length}</span></div>${group.entries.map(toastRowHtml).join("")}`).join("")
pop.innerHTML=`<div class="toast-history-head"><div class="toast-history-title">Notifications</div><button type="button" class="toast-history-clear" data-clear>Clear all</button></div><div class="toast-history-filters" role="group" aria-label="Show">${toastFiltersHtml(counts)}</div><div class="toast-history-list">${list}</div>`
}
function toastHistoryClick(e,pop,anchorEl){
if(e.target.closest("[data-clear]")){
toastHistory=[]
toastUpdateBadge()
toastRenderHistory(pop)
anchorEl.focus()
return
}
const filter=e.target.closest("[data-filter]")
if(filter){
toastHistoryFilter=filter.getAttribute("data-filter")
toastRenderHistory(pop)
const active=pop.querySelector(".toast-history-filter.active")
if(active)active.focus()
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
