const LoyaTeamChatDrawer=(()=>{
const WIDTH_KEY="loya.teamchat.drawerWidth"
const MIN_WIDTH=320
const MAX_WIDTH=560
const DEFAULT_WIDTH=380
const WIDE_FROM=520
const STEP=16
const MODES=["sidebar","tab"]
const DEFAULT_MODE="sidebar"
const PAGE="chat"
const VIEW_KEY="Ctrl+Shift+O"
const VIEW_KEY_ARIA="Control+Shift+O"
const KEY_BLOCKING_FOCUS=".xterm,.tl-hk-input"
const OFF_LABEL="Team chat (off)"
const LOOKS={sidebar:{className:"ai-toggle-btn tchat-dock-btn",page:""},tab:{className:"nav-btn tchat-dock-btn tchat-dock-nav",page:PAGE}}
const view={open:false,root:null,toggle:null,badge:null,room:"",rooms:null,messages:null,roomsBox:null,mainBox:null,width:DEFAULT_WIDTH,ready:false,showRooms:true,presence:null,statusLine:null,mode:DEFAULT_MODE,page:null,home:null,homeNext:null,centre:null,terminalButton:null,returnPage:"",pendingRoom:"",refocus:null,scrolls:null,modeButton:null,modeIcon:null,offline:false,offlineBody:null,settingsAsked:false,drop:null}
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function normalizeMode(value){return MODES.indexOf(value)>=0?value:DEFAULT_MODE}
function otherMode(mode){return normalizeMode(mode)==="tab"?"sidebar":"tab"}
function buttonLook(mode){return Object.assign({},LOOKS[normalizeMode(mode)])}
function isViewKey(event){return !!(event&&event.ctrlKey&&event.shiftKey&&!event.altKey&&!event.metaKey&&(event.code==="KeyO"||String(event.key||"").toLowerCase()==="o"))}
function modeButtonText(mode){return normalizeMode(mode)==="tab"?"Show Team chat as a sidebar ("+VIEW_KEY+")":"Open Team chat as a full tab ("+VIEW_KEY+")"}
function clampWidth(value){
const number=Math.round(Number(value))
if(!isFinite(number)||number<=0)return DEFAULT_WIDTH
return Math.min(MAX_WIDTH,Math.max(MIN_WIDTH,number))
}
function loadWidth(){if(typeof LoyaPrefs!=="undefined"&&LoyaPrefs.known&&LoyaPrefs.known(WIDTH_KEY))return clampWidth(LoyaPrefs.get(WIDTH_KEY,DEFAULT_WIDTH));try{return clampWidth(localStorage.getItem(WIDTH_KEY)||DEFAULT_WIDTH)}catch(_){return DEFAULT_WIDTH}}
function saveWidth(width){if(typeof LoyaPrefs!=="undefined"&&LoyaPrefs.known&&LoyaPrefs.known(WIDTH_KEY)){LoyaPrefs.set(WIDTH_KEY,clampWidth(width));return}try{localStorage.setItem(WIDTH_KEY,String(width))}catch(_){}}
function badgeState(total){
const number=Math.max(0,Math.floor(Number(total)||0))
const chat=core()
return {text:chat?chat.unreadText(number):String(number),hidden:number<=0,label:"Team chat"+(number>0?", "+(number>99?"more than 99":number)+" unread":"")}
}
function syncButton(){
const chat=core()
if(!view.toggle)return
const enabled=!!(chat&&chat.state.enabled)
view.toggle.classList.remove("hidden")
const badge=badgeState(enabled?chat.totalUnread(chat.state.rooms,chat.state.unread):0)
if(view.badge){view.badge.textContent=badge.text;view.badge.classList.toggle("hidden",badge.hidden)}
const label=enabled?badge.label:OFF_LABEL
view.toggle.setAttribute("aria-label",label)
view.toggle.title=label
if(view.mode==="tab"){
view.toggle.removeAttribute("aria-expanded")
view.toggle.removeAttribute("aria-controls")
if(view.open)view.toggle.setAttribute("aria-current","page");else view.toggle.removeAttribute("aria-current")
}else{
view.toggle.removeAttribute("aria-current")
view.toggle.setAttribute("aria-controls","teamChatRoot")
view.toggle.setAttribute("aria-expanded",view.open?"true":"false")
}
view.toggle.classList.toggle("active",view.open)
}
function placeButton(){
if(!view.toggle)return
const look=buttonLook(view.mode)
const hidden=view.toggle.classList.contains("hidden")
const active=view.toggle.classList.contains("active")
view.toggle.className=look.className+(hidden?" hidden":"")+(active?" active":"")
if(look.page){view.toggle.setAttribute("data-page",look.page);if(view.toggle.dataset)view.toggle.dataset.page=look.page}
else{view.toggle.removeAttribute("data-page");if(view.toggle.dataset)delete view.toggle.dataset.page}
if(!view.centre)return
const before=view.terminalButton&&view.terminalButton.parentNode===view.centre?view.terminalButton:null
const list=Array.from(view.centre.children)
const placed=view.toggle.parentNode===view.centre&&(before?list[list.indexOf(view.toggle)+1]===before:list[list.length-1]===view.toggle)
if(!placed)view.centre.insertBefore(view.toggle,before)
}
function placeRoot(){
if(!view.root)return
const tab=view.mode==="tab"&&!!view.page
const target=tab?view.page:view.home
if(target&&view.root.parentNode!==target){if(tab)target.append(view.root);else target.insertBefore(view.root,view.homeNext&&view.homeNext.parentNode===target?view.homeNext:null)}
view.root.classList.toggle("tchat-in-page",tab)
}
function restoreScroll(){(view.scrolls||[]).forEach(([node,top,gap])=>{node.scrollTop=gap<80?node.scrollHeight:top})}
function keepView(run){
view.scrolls=view.root?Array.from(view.root.querySelectorAll("*")).filter((node)=>node.scrollTop>0||node.scrollHeight>node.clientHeight).map((node)=>[node,node.scrollTop,node.scrollHeight-node.clientHeight-node.scrollTop]):[]
const active=typeof document!=="undefined"?document.activeElement:null
const focused=!!(active&&view.root&&view.root.contains(active))
run()
restoreScroll()
if(focused){view.refocus=active;try{active.focus()}catch(_){}}
}
function updateModeButton(){
if(!view.modeButton)return
const text=modeButtonText(view.mode)
view.modeButton.title=text
view.modeButton.setAttribute("aria-label",text)
if(view.modeIcon)view.modeIcon.className="tchat-icon tchat-icon-"+(view.mode==="tab"?"restore":"maximize")
}
function currentPage(){
if(typeof document==="undefined")return ""
const active=document.querySelector(".page.active")
return active&&active.dataset?String(active.dataset.page||""):""
}
function navigate(page){
if(typeof goToPage!=="function")return null
try{return goToPage(page)}catch(_){return null}
}
function leavePage(){if(currentPage()===PAGE)navigate(view.returnPage&&view.returnPage!==PAGE?view.returnPage:"dashboard")}
function statusLine(){
const chat=core()
const status=chat.state.status||{}
if(!status.enabled)return "Off"
if(status.listening)return "Listening on "+status.address+":"+status.port
return "Not listening"+(status.last_error?": "+status.last_error:"")
}
function applyWidth(){
if(!view.root)return
const tab=view.mode==="tab"
view.root.style.width=tab?"":view.width+"px"
const wide=tab||view.width>=WIDE_FROM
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
if(event.button!==0||view.mode!=="sidebar")return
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
function resizeHandle(chat){
const resize=chat.el("div","tchat-resize")
resize.setAttribute("role","separator")
resize.setAttribute("aria-orientation","vertical")
resize.setAttribute("aria-label","Drawer width")
resize.setAttribute("aria-valuemin",String(MIN_WIDTH))
resize.setAttribute("aria-valuemax",String(MAX_WIDTH))
resize.tabIndex=0
bindResize(resize)
view.resize=resize
return resize
}
function header(chat,online){
const head=chat.el("header","tchat-drawer-head")
const title=chat.el("h2","tchat-drawer-title")
title.append(chat.icon("chat"),chat.el("span","","Team chat"))
const line=chat.el("span","tchat-muted tchat-drawer-status",online?statusLine():"Off")
line.setAttribute("aria-live","polite")
view.statusLine=line
const titles=chat.el("div","tchat-drawer-titles")
titles.append(title,line)
const tools=chat.el("div","tchat-drawer-tools")
const closeButton=chat.button("","tchat-icon-button",()=>close(),{icon:"close",label:"Close Team chat"})
head.append(titles,tools)
if(!online){view.presence=null;tools.append(closeButton);return head}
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
const modeButton=chat.button("","tchat-icon-button tchat-mode-btn",()=>setMode(otherMode(view.mode)),{icon:"maximize",label:modeButtonText(view.mode)})
modeButton.setAttribute("aria-keyshortcuts",VIEW_KEY_ARIA)
view.modeButton=modeButton
view.modeIcon=modeButton.querySelector(".tchat-icon")
updateModeButton()
tools.append(panic,modeButton,closeButton)
return head
}
function prepare(chat,root){
root.textContent=""
root.classList.add("tchat-drawer")
root.setAttribute("aria-label","Team chat")
}
function leaveTo(run){
if(view.open)markClosed()
return run()
}
function fillOffline(){
const chat=core()
const box=view.offlineBody
if(!chat||!box)return
const active=typeof document!=="undefined"?document.activeElement:null
const hadFocus=!!(active&&box.contains(active))
box.textContent=""
const icon=chat.icon("chat")
icon.classList.add("tchat-offline-icon")
box.append(icon,chat.el("p","tchat-offline-text",chat.OFFLINE_TEXT))
const usable=chat.bridgeReady()?(chat.state.info?chat.availability(chat.state.info):{ok:true}):chat.availability(null)
const actions=chat.el("div","tchat-actions tchat-offline-actions")
if(chat.bridgeReady())actions.append(chat.button("Open Team chat settings","tchat-primary",()=>leaveTo(()=>chat.openSettings()),{icon:"settings"}))
if(usable.need==="encryption")actions.append(chat.button("Open encryption settings","",()=>leaveTo(()=>chat.openEncryptionSettings()),{icon:"lock"}))
if(!usable.ok)box.append(chat.el("p","tchat-problem",usable.reason))
box.append(actions)
const first=actions.querySelector(".tchat-button")
if(hadFocus&&first)first.focus()
}
function buildOffline(){
const chat=core()
reset()
const root=view.root
prepare(chat,root)
const body=chat.el("div","tchat-drawer-body tchat-offline-body")
const box=chat.el("div","tchat-offline")
box.setAttribute("role","status")
body.append(box)
root.append(resizeHandle(chat),header(chat,false),body)
view.offlineBody=box
view.offline=true
view.ready=true
setWidth(view.width,false)
fillOffline()
}
function refreshOffline(){
const chat=core()
if(!chat||!chat.bridgeReady())return Promise.resolve(null)
return chat.loadInfo().then(()=>{if(view.open&&view.offline)fillOffline()})
}
function build(){
const chat=core()
const root=view.root
prepare(chat,root)
const resize=resizeHandle(chat)
const head=header(chat,true)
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
function markOpen(roomUid){
const chat=core()
if(!view.root||!chat||chat.locked())return false
if(!chat.state.enabled){
if(!view.ready||!view.offline)buildOffline()
view.open=true
view.root.classList.remove("hidden")
shellClass(view.mode==="sidebar")
syncButton()
const first=view.root.querySelector(".tchat-offline-actions .tchat-button")
if(first)first.focus()
refreshOffline()
return true
}
if(!view.ready||view.offline){reset();build()}
view.open=true
view.root.classList.remove("hidden")
shellClass(view.mode==="sidebar")
chat.setActive("drawer",true)
const wanted=roomUid||view.room||firstRoom()
if(wanted)selectRoom(wanted);else{view.showRooms=true;applyWidth();const first=view.root.querySelector(".tchat-room,.tchat-rooms-welcome .tchat-button,.tchat-find");if(first)first.focus()}
syncButton()
return true
}
function markClosed(){
const chat=core()
view.open=false
if(view.mode==="sidebar"&&view.root)view.root.classList.add("hidden")
shellClass(false)
if(chat){chat.setActive("drawer",false);if(view.room)chat.setViewing(view.room,false)}
if(typeof LoyaTeamChatShare!=="undefined")LoyaTeamChatShare.closeMenus()
if(view.offline)reset()
syncButton()
}
function open(roomUid){
const chat=core()
if(!view.root||!chat||chat.locked())return false
if(view.mode!=="tab")return markOpen(roomUid)
const page=currentPage()
if(page===PAGE)return markOpen(roomUid)
if(page)view.returnPage=page
view.pendingRoom=roomUid||""
navigate(PAGE)
return true
}
function close(){
if(!view.root||!view.open)return false
markClosed()
if(view.mode==="tab")leavePage()
if(view.toggle&&!view.toggle.classList.contains("hidden"))try{view.toggle.focus()}catch(_){}
return true
}
function shellClass(flag){const shell=view.home||(view.root&&view.root.parentNode);if(shell&&shell.classList)shell.classList.toggle("tchat-drawer-open",!!flag)}
function toggle(){return view.mode==="tab"?open():view.open?close():open()}
function applyMode(mode){
const next=normalizeMode(mode)
if(next===view.mode)return false
const chat=core()
const wasOpen=view.open
keepView(()=>{view.mode=next;placeRoot();placeButton()})
if(wasOpen&&next==="tab"){
shellClass(false)
view.root.classList.remove("hidden")
const page=currentPage()
if(page&&page!==PAGE)view.returnPage=page
if(page!==PAGE)navigate(PAGE)
}else if(wasOpen){
view.root.classList.remove("hidden")
shellClass(true)
leavePage()
}else if(next==="sidebar"&&view.root)view.root.classList.add("hidden")
applyWidth()
updateModeButton()
syncButton()
if(chat)chat.emit("view-mode",next)
return true
}
function setMode(mode){
const chat=core()
const next=normalizeMode(mode)
const before=view.mode
applyMode(next)
if(!chat||!chat.has("settings_set"))return Promise.resolve(false)
return chat.call("settings_set",[{view_mode:next}]).then((settings)=>{if(settings&&typeof settings==="object"){chat.state.settings=Object.assign({},chat.state.settings||{},settings);if(settings.view_mode)applyMode(settings.view_mode)}return true}).catch((error)=>{chat.say(chat.errorText(error,"The chat view was not saved."),"error");applyMode(before);return false})
}
function keyBlocked(event){
const inside=(node)=>!!(node&&typeof node.closest==="function"&&node.closest(KEY_BLOCKING_FOCUS))
return inside(typeof document!=="undefined"?document.activeElement:null)||inside(event.target)
}
function onViewKey(event){
if(!isViewKey(event)||event.repeat||event.isComposing||event.defaultPrevented)return false
const chat=core()
if(!chat||!chat.state.enabled||chat.locked()||chat.modalOpen()||keyBlocked(event))return false
event.preventDefault()
const next=otherMode(view.mode)
setMode(next)
if(!view.open)chat.say(next==="tab"?"Team chat now opens as a full tab.":"Team chat now opens as a sidebar.","info")
return true
}
function onPageShown(page){
if(view.mode!=="tab")return
if(page===PAGE){
if(view.open){restoreScroll();view.scrolls=null;if(view.refocus){try{view.refocus.focus()}catch(_){}view.refocus=null}return}
const room=view.pendingRoom
view.pendingRoom=""
if(!markOpen(room))leavePage()
return
}
if(page)view.returnPage=page
if(view.open)markClosed()
}
function reset(){
if(view.messages){view.messages.destroy();view.messages=null}
if(view.rooms){view.rooms.destroy();view.rooms=null}
view.ready=false
view.room=""
view.modeButton=null
view.modeIcon=null
view.offline=false
view.offlineBody=null
view.presence=null
view.statusLine=null
if(view.root)view.root.textContent=""
}
function onLock(isLocked){
if(!isLocked)return
const room=view.room
if(view.open)markClosed()
if(view.root&&view.mode==="sidebar")view.root.classList.add("hidden")
reset()
view.room=room
}
function onKey(event){
if(!view.open||view.mode!=="sidebar"||event.key!=="Escape")return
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
view.home=view.root.parentNode
const siblings=view.home?Array.from(view.home.children):[]
view.homeNext=siblings[siblings.indexOf(view.root)+1]||null
view.page=document.querySelector('.page[data-page="'+PAGE+'"]')
view.centre=document.getElementById("bottomNavCenter")
view.terminalButton=document.getElementById("dockTerminalBtn")
view.width=loadWidth()
view.toggle.setAttribute("aria-controls","teamChatRoot")
view.toggle.setAttribute("aria-expanded","false")
if(view.badge)view.badge.setAttribute("aria-hidden","true")
view.toggle.addEventListener("click",()=>toggle())
view.root.addEventListener("keydown",onKey)
if(typeof LoyaTeamChatDrop!=="undefined")view.drop=LoyaTeamChatDrop.attach(view.root,{room:()=>view.open&&!view.offline?view.room:""})
view.toggle.addEventListener("keydown",onKey)
chat.on("status",()=>{
if(view.statusLine&&!view.offline)view.statusLine.textContent=statusLine()
if(chat.state.enabled&&view.offline){const wasOpen=view.open;reset();if(wasOpen)markOpen()}
if(!chat.state.enabled&&!view.settingsAsked&&chat.bridgeReady()&&!chat.state.settings&&chat.has("settings_get")){view.settingsAsked=true;chat.refreshSettings()}
syncButton()
})
chat.on("disabled",()=>{if(view.open)markClosed();if(view.root)view.root.classList.add("hidden");leavePage();reset();syncButton()})
chat.on("unread",syncButton)
chat.on("rooms",()=>{syncButton();if(view.open&&view.room&&!chat.roomByUid(view.room))selectRoom(firstRoom())})
chat.on("open-room",(uid)=>open(uid))
chat.on("lock",onLock)
chat.on("own-presence",(value)=>{if(view.presence)view.presence.value=value})
chat.on("settings",(settings)=>{if(settings&&typeof settings==="object"&&settings.view_mode)applyMode(settings.view_mode)})
document.addEventListener("keydown",onViewKey)
document.addEventListener("loya:page-shown",(event)=>onPageShown(event&&event.detail?event.detail.page:""))
placeButton()
syncButton()
return true
}
if(typeof window!=="undefined"&&window.addEventListener)window.addEventListener("load",()=>init())
return {MIN_WIDTH,MAX_WIDTH,DEFAULT_WIDTH,MODES,DEFAULT_MODE,PAGE,VIEW_KEY,clampWidth,loadWidth,saveWidth,badgeState,normalizeMode,otherMode,buttonLook,isViewKey,modeButtonText,init,open,close,toggle,selectRoom,onLock,applyMode,setMode,onViewKey,pageShown:onPageShown,mode:()=>view.mode,isOpen:()=>view.open,view}
})()
if(typeof window!=="undefined")window.LoyaTeamChatDrawer=LoyaTeamChatDrawer
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatDrawer}
