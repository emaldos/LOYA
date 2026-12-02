const LoyaTeamChatDrawer=(()=>{
const WIDTH_KEY="loya.teamchat.drawerWidth"
const MIN_WIDTH=320
const MAX_WIDTH=560
const DEFAULT_WIDTH=380
const WIDE_FROM=520
const STEP=16
const view={open:false,root:null,toggle:null,badge:null,room:"",rooms:null,messages:null,roomsBox:null,mainBox:null,width:DEFAULT_WIDTH,ready:false,showRooms:true,presence:null,statusLine:null}
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function clampWidth(value){
const number=Math.round(Number(value))
if(!isFinite(number)||number<=0)return DEFAULT_WIDTH
return Math.min(MAX_WIDTH,Math.max(MIN_WIDTH,number))
}
function loadWidth(){try{return clampWidth(localStorage.getItem(WIDTH_KEY)||DEFAULT_WIDTH)}catch(_){return DEFAULT_WIDTH}}
function saveWidth(width){try{localStorage.setItem(WIDTH_KEY,String(width))}catch(_){}}
function badgeState(total){
const number=Math.max(0,Math.floor(Number(total)||0))
const chat=core()
return {text:chat?chat.unreadText(number):String(number),hidden:number<=0,label:"Team chat"+(number>0?", "+(number>99?"more than 99":number)+" unread":"")}
}
function syncButton(){
const chat=core()
if(!view.toggle)return
const enabled=!!(chat&&chat.state.enabled)
view.toggle.classList.toggle("hidden",!enabled)
const badge=badgeState(chat?chat.totalUnread(chat.state.rooms,chat.state.unread):0)
if(view.badge){view.badge.textContent=badge.text;view.badge.classList.toggle("hidden",badge.hidden)}
view.toggle.setAttribute("aria-label",badge.label)
view.toggle.title=badge.label
view.toggle.setAttribute("aria-expanded",view.open?"true":"false")
view.toggle.classList.toggle("active",view.open)
}
function statusLine(){
const chat=core()
const status=chat.state.status||{}
if(!status.enabled)return "Off"
if(status.listening)return "Listening on "+status.address+":"+status.port
return "Not listening"+(status.last_error?": "+status.last_error:"")
}
function applyWidth(){
if(!view.root)return
view.root.style.width=view.width+"px"
const wide=view.width>=WIDE_FROM
view.root.classList.toggle("tchat-wide",wide)
view.root.classList.toggle("tchat-narrow",!wide)
view.root.classList.toggle("tchat-show-rooms",!wide&&view.showRooms)
}
function setWidth(width,store){
view.width=clampWidth(width)
applyWidth()
if(store)saveWidth(view.width)
if(view.resize)view.resize.setAttribute("aria-valuenow",String(view.width))
}
function bindResize(handle){
handle.addEventListener("pointerdown",(event)=>{
if(event.button!==0)return
event.preventDefault()
const startX=event.clientX
const startWidth=view.width
try{handle.setPointerCapture(event.pointerId)}catch(_){}
const move=(moveEvent)=>setWidth(startWidth+(startX-moveEvent.clientX),false)
const up=()=>{handle.removeEventListener("pointermove",move);handle.removeEventListener("pointerup",up);handle.removeEventListener("pointercancel",up);saveWidth(view.width)}
handle.addEventListener("pointermove",move)
handle.addEventListener("pointerup",up)
handle.addEventListener("pointercancel",up)
})
handle.addEventListener("keydown",(event)=>{
let next=null
if(event.key==="ArrowLeft")next=view.width+STEP
else if(event.key==="ArrowRight")next=view.width-STEP
else if(event.key==="Home")next=MIN_WIDTH
else if(event.key==="End")next=MAX_WIDTH
if(next===null)return
event.preventDefault()
setWidth(next,true)
})
}
function showRooms(flag){
view.showRooms=!!flag
applyWidth()
if(flag){const current=view.roomsBox&&(view.roomsBox.querySelector('.tchat-room[aria-current="true"]')||view.roomsBox.querySelector(".tchat-room"));if(current)current.focus()}
else if(view.messages)view.messages.focus()
}
function selectRoom(uid){
const chat=core()
view.room=uid||""
if(view.rooms)view.rooms.setSelected(view.room)
if(!view.mainBox)return
if(!view.messages)view.messages=LoyaTeamChatMessages.mount(view.mainBox,{room:view.room,onBack:()=>showRooms(true)})
else view.messages.setRoom(view.room)
view.showRooms=!view.room
applyWidth()
if(view.room&&view.messages)view.messages.focus()
if(chat&&view.room)chat.setViewing(view.room,view.open)
}
function firstRoom(){
const chat=core()
if(typeof LoyaTeamChatRooms==="undefined")return ""
const groups=LoyaTeamChatRooms.groupRooms(chat.state.rooms)
const unread=groups.rooms.concat(groups.direct).find((room)=>chat.unreadFor(room.uid)>0)
const first=unread||groups.rooms[0]||groups.direct[0]
return first?first.uid:""
}
function build(){
const chat=core()
const root=view.root
root.textContent=""
root.classList.add("tchat-drawer")
root.setAttribute("aria-label","Team chat")
const resize=chat.el("div","tchat-resize")
resize.setAttribute("role","separator")
resize.setAttribute("aria-orientation","vertical")
resize.setAttribute("aria-label","Drawer width")
resize.setAttribute("aria-valuemin",String(MIN_WIDTH))
resize.setAttribute("aria-valuemax",String(MAX_WIDTH))
resize.tabIndex=0
bindResize(resize)
view.resize=resize
const head=chat.el("header","tchat-drawer-head")
const title=chat.el("h2","tchat-drawer-title")
title.append(chat.icon("chat"),chat.el("span","","Team chat"))
const line=chat.el("span","tchat-muted tchat-drawer-status",statusLine())
line.setAttribute("aria-live","polite")
view.statusLine=line
const titles=chat.el("div","tchat-drawer-titles")
titles.append(title,line)
const tools=chat.el("div","tchat-drawer-tools")
if(chat.has("presence_set")){
const presence=chat.el("select","tchat-input tchat-presence")
presence.setAttribute("aria-label","Your presence")
;["online","away","busy"].forEach((value)=>{const option=chat.el("option","",chat.presenceText(value));option.value=value;if(value===chat.state.ownPresence)option.selected=true;presence.append(option)})
presence.addEventListener("change",()=>chat.setPresence(presence.value))
view.presence=presence
tools.append(presence)
}
const panic=chat.button("Panic","tchat-danger tchat-panic",()=>chat.panic(),{icon:"panic",title:"Close every port and session now (Ctrl+Shift+F12)"})
panic.setAttribute("aria-keyshortcuts","Control+Shift+F12")
const closeButton=chat.button("","tchat-icon-button",()=>close(),{icon:"close",label:"Close Team chat"})
tools.append(panic,closeButton)
head.append(titles,tools)
const body=chat.el("div","tchat-drawer-body")
const roomsBox=chat.el("div","tchat-drawer-rooms")
const mainBox=chat.el("div","tchat-drawer-main")
body.append(roomsBox,mainBox)
root.append(resize,head,body)
view.roomsBox=roomsBox
view.mainBox=mainBox
view.rooms=LoyaTeamChatRooms.renderList(roomsBox,{selected:view.room,onSelect:(uid)=>selectRoom(uid)})
view.messages=null
setWidth(view.width,false)
view.ready=true
}
function open(roomUid){
const chat=core()
if(!view.root||!chat||!chat.state.enabled)return false
if(!view.ready)build()
view.open=true
view.root.classList.remove("hidden")
shellClass(true)
chat.setActive("drawer",true)
const wanted=roomUid||view.room||firstRoom()
if(wanted)selectRoom(wanted);else{view.showRooms=true;applyWidth();const first=view.root.querySelector(".tchat-room,.tchat-rooms-actions .tchat-button");if(first)first.focus()}
syncButton()
return true
}
function close(){
const chat=core()
if(!view.root||!view.open)return false
view.open=false
view.root.classList.add("hidden")
shellClass(false)
if(chat){chat.setActive("drawer",false);if(view.room)chat.setViewing(view.room,false)}
if(typeof LoyaTeamChatShare!=="undefined")LoyaTeamChatShare.closeMenus()
syncButton()
if(view.toggle&&!view.toggle.classList.contains("hidden"))try{view.toggle.focus()}catch(_){}
return true
}
function shellClass(flag){const shell=view.root&&view.root.parentElement;if(shell)shell.classList.toggle("tchat-drawer-open",!!flag)}
function toggle(){return view.open?close():open()}
function reset(){
if(view.messages){view.messages.destroy();view.messages=null}
if(view.rooms){view.rooms.destroy();view.rooms=null}
view.ready=false
view.room=""
if(view.root)view.root.textContent=""
}
function onKey(event){
if(!view.open||event.key!=="Escape")return
if(core().modalOpen())return
event.preventDefault()
event.stopPropagation()
close()
}
function init(){
const chat=core()
if(!chat||typeof document==="undefined")return false
view.root=document.getElementById("teamChatRoot")
view.toggle=document.getElementById("teamChatToggleBtn")
view.badge=document.getElementById("teamChatBadge")
if(!view.root||!view.toggle)return false
view.width=loadWidth()
view.toggle.setAttribute("aria-controls","teamChatRoot")
view.toggle.setAttribute("aria-expanded","false")
if(view.badge)view.badge.setAttribute("aria-hidden","true")
view.toggle.addEventListener("click",()=>toggle())
view.root.addEventListener("keydown",onKey)
view.toggle.addEventListener("keydown",onKey)
chat.on("status",()=>{if(view.statusLine)view.statusLine.textContent=statusLine();syncButton()})
chat.on("disabled",()=>{close();reset();syncButton()})
chat.on("unread",syncButton)
chat.on("rooms",()=>{syncButton();if(view.open&&view.room&&!chat.roomByUid(view.room))selectRoom(firstRoom())})
chat.on("open-room",(uid)=>open(uid))
chat.on("own-presence",(value)=>{if(view.presence)view.presence.value=value})
syncButton()
return true
}
if(typeof window!=="undefined"&&window.addEventListener)window.addEventListener("load",()=>init())
return {MIN_WIDTH,MAX_WIDTH,DEFAULT_WIDTH,clampWidth,loadWidth,saveWidth,badgeState,init,open,close,toggle,selectRoom,isOpen:()=>view.open,view}
})()
if(typeof window!=="undefined")window.LoyaTeamChatDrawer=LoyaTeamChatDrawer
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatDrawer}
