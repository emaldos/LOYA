const LoyaTeamChat=(()=>{
const FAST_POLL_MS=1000
const SLOW_POLL_MS=5000
const ACTIVITY_MS=30000
const MESSAGE_MAX=16000
const PRESENCE_TEXT={online:"Online",away:"Away",busy:"Busy",offline:"Offline"}
const KIND_TEXT={project:"Project room",adhoc:"Room",direct:"Direct message"}
const SETTINGS_TAB="teamchat"
const ENCRYPTION_TARGET="#setEncToggle"
const OFFLINE_TEXT="Team chat is off. Turn it on to chat with paired devices on your network."
const ALLOWED_V4=[["10.0.0.0",8],["172.16.0.0",12],["192.168.0.0",16],["169.254.0.0",16]]
const state={status:null,info:null,identity:null,settings:null,rooms:[],peers:[],unread:{},presence:{},cursor:"",enabled:false,timer:null,polling:false,active:new Set(),viewing:new Set(),manualPresence:"online",ownPresence:"online",activityPending:false,lastActivitySent:0,started:false,wasLocked:false,lockDeferred:false}
const listeners=new Map()
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function icon(name){
const node=el("i","tchat-icon tchat-icon-"+name)
node.setAttribute("aria-hidden","true")
return node
}
function button(text,className,run,options){
options=options||{}
const node=el("button","tchat-button"+(className?" "+className:""))
node.type="button"
if(options.icon)node.append(icon(options.icon))
if(text)node.append(el("span","tchat-button-text",text))
if(options.title)node.title=options.title
if(options.label)node.setAttribute("aria-label",options.label)
if(typeof run==="function")node.addEventListener("click",run)
return node
}
function field(label,input,hint){
const box=el("label","tchat-field")
box.append(el("span","tchat-field-label",label),input)
if(hint)box.append(el("small","tchat-muted",hint))
return box
}
function check(label,checked,role){
const box=el("label","tchat-check")
const input=el("input")
input.type="checkbox"
input.checked=!!checked
if(role)input.setAttribute("role",role)
box.append(input,el("span","",label))
return {box,input}
}
function bridgeReady(){return typeof bridgeResolve==="function"&&!!bridgeResolve("teamchat.status")}
function has(name){return typeof bridgeResolve==="function"&&!!bridgeResolve("teamchat."+name)}
function call(name,args){return bridgeCall("teamchat."+name,args||[])}
function errorText(error,fallback){return error&&error.message?String(error.message):fallback}
function say(text,type,options){if(typeof showToast==="function")showToast(text,type||"info",undefined,options)}
function on(type,handler){
const list=listeners.get(type)||[]
list.push(handler)
listeners.set(type,list)
return ()=>{const now=listeners.get(type)||[];listeners.set(type,now.filter((item)=>item!==handler))}
}
function emit(type,payload){(listeners.get(type)||[]).slice().forEach((handler)=>{try{handler(payload)}catch(error){if(typeof console!=="undefined")console.warn("Team chat listener failed",error)}})}
function unreadText(count){
const number=Math.max(0,Math.floor(Number(count)||0))
return number<=0?"":number>99?"99+":String(number)
}
function fingerprintGroups(hex){
const clean=String(hex||"").toLowerCase().replace(/[^0-9a-f]/g,"")
const groups=clean.match(/.{1,4}/g)
return groups?groups.join(" "):""
}
function shortFingerprint(hex){return fingerprintGroups(hex).split(" ").slice(0,4).join(" ")}
function sasText(value){
const digits=String(value===undefined||value===null?"":value).replace(/\D/g,"")
if(!digits)return ""
const padded=digits.padStart(8,"0").slice(-8)
return padded.slice(0,4)+" "+padded.slice(4)
}
function sasSpoken(value){return sasText(value).replace(" ","").split("").join(" ")}
function pad(number){return String(number).padStart(2,"0")}
function timeText(value,now){
if(!value)return ""
const moment=new Date(value)
if(isNaN(moment.getTime()))return String(value)
const today=now?new Date(now):new Date()
const clock=pad(moment.getHours())+":"+pad(moment.getMinutes())
if(moment.toDateString()===today.toDateString())return clock
return moment.getFullYear()+"-"+pad(moment.getMonth()+1)+"-"+pad(moment.getDate())+" "+clock
}
function sizeText(bytes){
const number=Math.max(0,Number(bytes)||0)
if(number<1024)return number+" B"
if(number<1048576)return (number/1024).toFixed(number<10240?1:0)+" KB"
if(number<1073741824)return (number/1048576).toFixed(1)+" MB"
return (number/1073741824).toFixed(2)+" GB"
}
function countdownText(expiresAt,now){
const end=new Date(expiresAt).getTime()
if(!isFinite(end))return ""
const left=Math.max(0,Math.round((end-(now===undefined?Date.now():now))/1000))
return pad(Math.floor(left/60))+":"+pad(left%60)
}
function pollDelay(enabled,activeCount){return !enabled?0:activeCount>0?FAST_POLL_MS:SLOW_POLL_MS}
function nextCursor(current,result){return result&&result.cursor!==undefined&&result.cursor!==null&&result.cursor!==""?result.cursor:current}
function availability(info){
if(!info)return {ok:false,reason:"Team chat is not part of this build."}
if(!info.encryption)return {ok:false,need:"encryption",reason:"Team chat needs encryption at rest. Turn it on in Settings, Security, then come back."}
const tls=info.tls&&typeof info.tls==="object"?info.tls:{}
const tlsOk=info.tls_ok!==undefined?!!info.tls_ok:tls.ok!==false
if(!tlsOk)return {ok:false,reason:String(tls.message||info.tls_message||"The TLS check of this system failed, so Team chat cannot start.")}
return {ok:true,reason:""}
}
function openSettingsPage(tab,focus){
if(typeof openSettingsTab==="function")return Promise.resolve(openSettingsTab(tab,focus?{focus}:{}))
const go=typeof goToPage==="function"?Promise.resolve(goToPage("settings")):Promise.resolve()
return go.then(()=>{if(typeof setSwitchTab==="function")setSwitchTab(tab);return true}).catch(()=>false)
}
function openSettings(){return openSettingsPage(SETTINGS_TAB)}
function openEncryptionSettings(){return openSettingsPage("security",ENCRYPTION_TARGET)}
function settingsButton(className){return button("Open Team chat settings",className||"tchat-small",()=>openSettings(),{icon:"settings"})}
function encryptionButton(className){return button("Open encryption settings",className||"tchat-small",()=>openEncryptionSettings(),{icon:"lock"})}
function problemBox(usable){
const box=el("div","tchat-problem-box")
box.append(el("p","tchat-problem",usable&&usable.reason?usable.reason:"Team chat is not available."))
if(usable&&usable.need==="encryption")box.append(encryptionButton())
return box
}
function checkPort(value,options){
options=options||{}
const text=String(value===undefined||value===null?"":value).trim()
if(!/^\d+$/.test(text))return {ok:false,message:"The port must be a whole number."}
const port=Number(text)
const max=options.max||65534
if(port<1024||port>max)return {ok:false,message:"Pick a port from 1024 to "+max+"."}
if(options.avoid&&options.avoid.map(Number).indexOf(port)>=0)return {ok:false,message:"This port is taken by the MCP server. Pick another one."}
return {ok:true,value:port,message:""}
}
function ipv4Number(text){
const parts=String(text).split(".")
if(parts.length!==4||parts.some((part)=>!/^\d{1,3}$/.test(part)||Number(part)>255))return null
return parts.reduce((total,part)=>total*256+Number(part),0)
}
function checkAddress(value){
const text=String(value===undefined||value===null?"":value).trim().replace(/^\[|\]$/g,"")
if(!text)return {ok:false,message:"Type the address shown on the other device."}
const v4=ipv4Number(text)
if(v4!==null){
const inside=ALLOWED_V4.some(([base,bits])=>{const size=Math.pow(2,32-bits);return Math.floor(v4/size)===Math.floor(ipv4Number(base)/size)})
return inside?{ok:true,address:text,message:""}:{ok:false,message:"Only private and link local addresses work: 10.x, 172.16 to 172.31, 192.168.x or 169.254.x."}
}
const scoped=text.split("%")
const v6=scoped[0].toLowerCase()
if(scoped.length<=2&&/^[0-9a-f:]+$/.test(v6)&&v6.indexOf(":")>=0&&(v6.match(/::/g)||[]).length<=1){
const first=parseInt((v6.split(":")[0]||"0"),16)
if((first&0xfe00)===0xfc00||(first&0xffc0)===0xfe80)return {ok:true,address:text,message:""}
return {ok:false,message:"Only unique local (fc00::/7) and link local (fe80::/10) IPv6 addresses work."}
}
return {ok:false,message:"This is not an IP address. Names are not used, type the address."}
}
function presenceText(value){return PRESENCE_TEXT[value]||PRESENCE_TEXT.offline}
function kindText(kind){return KIND_TEXT[kind]||"Room"}
function locked(){
if(typeof document==="undefined")return false
const overlay=document.getElementById("lockOverlay")
return !!(overlay&&!overlay.classList.contains("hidden"))
}
function lockCheck(){
const now=locked()
if(now===state.wasLocked)return now
state.wasLocked=now
emit("lock",now)
if(!now&&state.lockDeferred){
state.lockDeferred=false
const was=state.enabled
refresh().then(()=>{if(was&&state.enabled){refreshIdentity();refreshSettings();refreshPeers();refreshRooms()}})
}
return now
}
function heldByLock(){
if(!lockCheck())return false
state.lockDeferred=true
return true
}
function watchLock(){
document.addEventListener("loya:page-shown",()=>lockCheck())
const overlay=document.getElementById("lockOverlay")
if(overlay&&typeof MutationObserver!=="undefined")new MutationObserver(()=>lockCheck()).observe(overlay,{attributes:true,attributeFilter:["class"]})
lockCheck()
}
function focused(){
if(typeof document==="undefined")return false
if(typeof document.hasFocus!=="function")return !document.hidden
return document.hasFocus()&&!document.hidden
}
function modalOpen(){return typeof document!=="undefined"&&!!document.querySelector(".confirm-overlay,.pf-card-layer")}
function roomByUid(uid){return state.rooms.find((room)=>room.uid===uid)||null}
function peerByDevice(deviceId){return state.peers.find((peer)=>peer.device_id===deviceId)||null}
function peerLabel(deviceId){
const peer=peerByDevice(deviceId)
if(peer&&peer.label)return peer.label
if(state.identity&&state.identity.device_id===deviceId)return "You"
return deviceId?String(deviceId):"Someone"
}
function roomName(room){
if(!room)return "a room"
if(room.kind==="direct")return room.peer_label||(room.peer_device?peerLabel(room.peer_device):"")||room.name||"Direct message"
return room.name||"Room"
}
function totalUnread(rooms,unread){
const map=unread||{}
const muted=new Set((rooms||[]).filter((room)=>room.muted).map((room)=>room.uid))
return Object.keys(map).reduce((total,uid)=>muted.has(uid)?total:total+Math.max(0,Number(map[uid])||0),0)
}
function unreadFor(uid){return Math.max(0,Number(state.unread[uid])||0)}
function refreshRooms(){
if(!state.enabled||heldByLock())return Promise.resolve(state.rooms)
return call("rooms").then((rooms)=>{state.rooms=Array.isArray(rooms)?rooms:[];rooms&&rooms.forEach((room)=>{if(room&&room.unread!==undefined&&state.unread[room.uid]===undefined)state.unread[room.uid]=room.unread});emit("rooms",state.rooms);emit("unread",state.unread);return state.rooms}).catch(()=>state.rooms)
}
function refreshRoom(uid){
if(!uid||!has("room")||locked())return refreshRooms()
return call("room",[uid]).then((room)=>{
if(!room||!room.uid)return refreshRooms()
const others=state.rooms.filter((item)=>item.uid!==room.uid)
const index=state.rooms.findIndex((item)=>item.uid===room.uid)
if(room.left||room.left_at)state.rooms=others
else if(index<0)state.rooms=others.concat([room])
else state.rooms=state.rooms.map((item)=>item.uid===room.uid?room:item)
emit("rooms",state.rooms)
return state.rooms
}).catch(()=>refreshRooms())
}
function loadInfo(){
if(!has("available")||heldByLock())return Promise.resolve(state.info)
return call("available").then((info)=>{state.info=info||null;emit("info",state.info);return state.info}).catch(()=>state.info)
}
function refreshPeers(){
if(heldByLock())return Promise.resolve(state.peers)
return call("peers").then((peers)=>{state.peers=Array.isArray(peers)?peers:[];emit("peers",state.peers);return state.peers}).catch(()=>state.peers)
}
function refreshIdentity(){
if(heldByLock())return Promise.resolve(state.identity)
return call("identity").then((identity)=>{state.identity=identity||null;emit("identity",state.identity);return state.identity}).catch(()=>state.identity)
}
function refreshSettings(){
if(heldByLock())return Promise.resolve(state.settings)
return call("settings_get").then((settings)=>{state.settings=settings||null;emit("settings",state.settings);return state.settings}).catch(()=>state.settings)
}
function stopPolling(){
if(state.timer)clearTimeout(state.timer)
state.timer=null
}
function schedule(delay){
stopPolling()
if(!state.enabled)return
const wait=delay===undefined?pollDelay(true,state.active.size):delay
state.timer=setTimeout(pollOnce,wait)
}
function applyStatus(status){
const was=state.enabled
state.status=status||null
state.enabled=!!(status&&status.enabled)
emit("status",state.status)
if(state.enabled&&!was){refreshIdentity();refreshSettings();refreshPeers();refreshRooms();schedule(0);return}
if(!state.enabled&&was){stopPolling();state.cursor="";state.unread={};emit("unread",state.unread);emit("disabled",state.status);return}
if(state.enabled&&!state.timer&&!state.polling)schedule()
}
function refresh(){
if(!bridgeReady())return Promise.resolve(null)
if(heldByLock())return Promise.resolve(null)
return call("status").then((status)=>{applyStatus(status);return status}).catch(()=>null)
}
function handleEvent(event){
if(!event||typeof event!=="object"||!event.type)return
if(event.type==="status"){applyStatus(Object.assign({},state.status||{},event.status||event));return}
if(event.type==="room"){if(event.action==="left")refreshRooms();else refreshRoom(event.room)}
if(event.type==="peer")refreshPeers()
if(event.type==="message"||event.type==="share_offer"||event.type==="file_offer")notify(event)
emit(event.type,event)
}
function handlePoll(result){
if(!result||typeof result!=="object")return
state.cursor=nextCursor(state.cursor,result)
;(Array.isArray(result.events)?result.events:[]).forEach(handleEvent)
if(result.unread&&typeof result.unread==="object"){state.unread=Object.assign({},result.unread);emit("unread",state.unread)}
if(result.presence&&typeof result.presence==="object"){state.presence=Object.assign({},result.presence);emit("presence",state.presence)}
if(result.own_presence)ownPresence(result.own_presence)
if(result.reset){refreshRooms();emit("reset",result)}
}
function pollOnce(){
state.timer=null
if(!state.enabled)return
if(lockCheck()||state.polling){schedule();return}
state.polling=true
call("poll",[state.cursor,focused()]).then(handlePoll).catch(()=>null).then(()=>{state.polling=false;schedule()})
}
function setActive(key,flag){
const before=state.active.size
if(flag)state.active.add(key);else state.active.delete(key)
if(state.enabled&&before===0&&state.active.size>0&&!state.polling)schedule(0)
}
function setViewing(roomUid,flag){if(flag)state.viewing.add(roomUid);else state.viewing.delete(roomUid)}
function isViewing(roomUid){return state.viewing.has(roomUid)&&focused()}
function shortText(text,limit){
const flat=String(text||"").replace(/\s+/g," ").trim()
return flat.length>limit?flat.slice(0,limit-3)+"...":flat
}
function noticeText(event,room,settings){
const row=event.message||event.share||event.file||event
const sender=row.sender_label||peerLabel(row.sender_device)
const where=room?(room.kind==="direct"?"":" in "+roomName(room)):""
if(event.type==="share_offer")return sender+" shared "+((row.share&&row.share.label)||row.label||"items")+where+"."
if(event.type==="file_offer")return sender+" sent a file"+where+"."
const text=settings&&settings.notify_text&&row.body?": "+shortText(row.body,140):"."
return "New message from "+sender+where+text
}
function notify(event){
const row=event.message||event.share||event.file||event
if(row.own||(state.identity&&row.sender_device===state.identity.device_id))return
const roomUid=event.room||row.room_uid
if(isViewing(roomUid))return
const room=roomByUid(roomUid)
if(room&&room.muted)return
say(noticeText(event,room,state.settings),"info",{action:{label:"Open",onClick:()=>openRoom(roomUid)}})
}
function openRoom(roomUid){emit("open-room",roomUid)}
function ownPresence(value){
if(!PRESENCE_TEXT[value]||value===state.ownPresence)return
state.ownPresence=value
emit("own-presence",value)
}
function setPresence(value){
if(!has("presence_set")||!PRESENCE_TEXT[value]||value==="offline")return Promise.resolve(false)
state.manualPresence=value
return call("presence_set",[value]).then((result)=>{ownPresence(result&&result.state?result.state:value);return true}).catch(()=>false)
}
function activityDue(now){return now-state.lastActivitySent>=ACTIVITY_MS||(state.ownPresence==="away"&&state.manualPresence!=="away")}
function noteInput(){
const now=Date.now()
if(!state.enabled||state.activityPending||!activityDue(now)||!has("activity"))return
state.activityPending=true
state.lastActivitySent=now
call("activity").then((result)=>{if(result&&result.state)ownPresence(result.state)}).catch(()=>null).then(()=>{state.activityPending=false})
}
function typedConfirm(options){
options=options||{}
return new Promise((resolve)=>{
if(typeof LoyaProfileCard==="undefined"){resolve(false);return}
const body=el("div","tchat-dialog")
body.append(el("p","tchat-text-block",options.message||""))
const input=el("input","tchat-input")
input.type="text"
input.autocomplete="off"
input.spellcheck=false
body.append(field("Type "+options.word+" to go on",input))
let answered=false
const card=LoyaProfileCard.open({title:options.title||"Confirm",icon:options.icon||"warning",size:"sm",className:"tchat-card-dialog",body,initialFocus:"input",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"ok",label:options.okLabel||"Go on",kind:options.danger?"danger":"primary",disabled:true}],onAction:(id,openCard)=>{if(id==="ok"&&input.value.trim()===options.word){answered=true;openCard.close("action");resolve(true)}},onClose:()=>{if(!answered)resolve(false)}})
input.addEventListener("input",()=>card.setAction("ok",{disabled:input.value.trim()!==options.word}))
input.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&input.value.trim()===options.word){event.preventDefault();answered=true;card.close("action");resolve(true)}})
})
}
function panicFollowUp(){
if(typeof LoyaProfileCard==="undefined")return
const body=el("div","tchat-dialog")
body.append(el("p","tchat-text-block","Team chat is off. Ports are closed, sessions ended and session keys wiped. Turn it on again in Settings, Team chat."))
const forget=check("Also forget this device identity (every pairing becomes void)")
const wipe=check("Also delete the chat history on this device")
const confirm=el("input","tchat-input")
confirm.type="text"
confirm.autocomplete="off"
const confirmField=field("Type DELETE CHAT",confirm)
confirmField.classList.add("hidden")
wipe.input.addEventListener("change",()=>confirmField.classList.toggle("hidden",!wipe.input.checked))
body.append(forget.box,wipe.box,confirmField)
LoyaProfileCard.open({title:"Team chat stopped",icon:"lock",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Done",kind:"ghost"},{id:"more",label:"Apply",kind:"danger"}],onAction:(id,card)=>{
if(id!=="more")return
if(!forget.input.checked&&!wipe.input.checked){card.close("action");return}
if(wipe.input.checked&&confirm.value.trim()!=="DELETE CHAT"){card.setStatus("Type DELETE CHAT to delete the history.","error");return}
card.setBusy(true)
call("panic",[{forget_identity:forget.input.checked,delete_history:wipe.input.checked,confirm:wipe.input.checked?"DELETE CHAT":""}]).then(()=>{card.close("action");say((forget.input.checked?"Device identity forgotten. ":"")+(wipe.input.checked?"Chat history deleted.":""),"success");emit("identity",null)}).catch((error)=>{card.setBusy(false);card.setStatus(errorText(error,"That step failed."),"error")})
}})
}
function panic(){
if(!bridgeReady())return Promise.resolve(null)
return call("panic",[{}]).then((result)=>{
applyStatus(Object.assign({},state.status||{},{enabled:false,listening:false}))
emit("panic",result)
say("Team chat stopped: ports closed, sessions ended, keys wiped.","success")
panicFollowUp()
return result
}).catch((error)=>{say(errorText(error,"Panic failed. Close LOYA NG to be sure every port is closed."),"error");return null})
}
function isPanicKey(event){return !!(event&&event.ctrlKey&&event.shiftKey&&!event.altKey&&(event.key==="F12"||event.code==="F12"))}
function onKey(event){
if(!isPanicKey(event))return
event.preventDefault()
event.stopPropagation()
panic()
}
function start(){
if(state.started||typeof document==="undefined")return false
state.started=true
document.addEventListener("keydown",onKey,true)
watchLock()
;["keydown","pointerdown","wheel"].forEach((name)=>document.addEventListener(name,noteInput,{passive:true,capture:true}))
if(!bridgeReady()){
if(typeof window!=="undefined"&&window.addEventListener)window.addEventListener("pywebviewready",()=>refresh(),{once:true})
return true
}
refresh()
return true
}
const api={MESSAGE_MAX,SETTINGS_TAB,ENCRYPTION_TARGET,OFFLINE_TEXT,FAST_POLL_MS,SLOW_POLL_MS,ACTIVITY_MS,state,el,icon,button,field,check,bridgeReady,has,call,errorText,say,on,emit,unreadText,fingerprintGroups,shortFingerprint,sasText,sasSpoken,timeText,sizeText,countdownText,pollDelay,nextCursor,availability,openSettingsPage,openSettings,openEncryptionSettings,settingsButton,encryptionButton,problemBox,loadInfo,checkPort,checkAddress,presenceText,kindText,locked,lockCheck,focused,modalOpen,roomByUid,peerByDevice,peerLabel,roomName,totalUnread,unreadFor,refresh,refreshRooms,refreshRoom,refreshPeers,refreshIdentity,refreshSettings,applyStatus,handlePoll,handleEvent,pollOnce,setActive,setViewing,isViewing,noticeText,notify,openRoom,setPresence,ownPresence,activityDue,typedConfirm,panic,isPanicKey,start,stopPolling}
return api
})()
if(typeof window!=="undefined"){window.LoyaTeamChat=LoyaTeamChat;if(window.addEventListener)window.addEventListener("load",()=>LoyaTeamChat.start())}
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChat}
