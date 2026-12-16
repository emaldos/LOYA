const LoyaTeamChatMessages=(()=>{
const PAGE_SIZE=100
const COUNTER_FROM=15000
const STATE_TEXT={queued:"Queued",sent:"Sent",delivered:"Delivered",read:"Read",failed:"Not delivered"}
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function splitFences(text){
const source=String(text===undefined||text===null?"":text)
const parts=[]
const pattern=/```([A-Za-z0-9_+.-]{0,20})[^\S\n]*\n?([\s\S]*?)```/g
let last=0
let match
while((match=pattern.exec(source))){
if(match.index>last)parts.push({type:"text",text:source.slice(last,match.index)})
parts.push({type:"code",lang:match[1]||"",text:match[2].replace(/\n$/,"")})
last=pattern.lastIndex
}
if(last<source.length)parts.push({type:"text",text:source.slice(last)})
return parts.filter((part)=>part.type==="code"||part.text.length)
}
function copyText(text){
const chat=core()
const done=()=>chat.say("Copied.","success")
const failed=()=>chat.say("Could not copy.","error")
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text).then(done,failed)
failed()
return Promise.resolve()
}
function renderBody(container,text){
const chat=core()
splitFences(text).forEach((part)=>{
if(part.type==="text"){container.append(chat.el("span","tchat-msg-text",part.text));return}
const box=chat.el("figure","tchat-code")
const head=chat.el("figcaption","tchat-code-head")
head.append(chat.el("span","tchat-code-lang",part.lang||"code"),chat.button("Copy","tchat-small",()=>copyText(part.text),{icon:"copy",label:"Copy this code"}))
const pre=chat.el("pre","tchat-code-body")
pre.append(chat.el("code","",part.text))
pre.tabIndex=0
box.append(head,pre)
container.append(box)
})
return container
}
const STATE_RANK={queued:0,sent:1,failed:2,delivered:3,read:4}
const PENDING_STATES_MAX=200
function shownState(row){
if(!row)return ""
const counts=row.receipts
if(row.own&&counts&&Number(counts.total)>0&&Number(counts.read)>=Number(counts.total)&&(row.state==="sent"||row.state==="delivered"))return "read"
return row.state||""
}
function stateText(row){return STATE_TEXT[shownState(row)]||""}
function laterState(current,next){
if(!next||STATE_RANK[next]===undefined)return current||""
if(!current||STATE_RANK[current]===undefined)return next
return STATE_RANK[next]>=STATE_RANK[current]?next:current
}
function sortRows(rows){return (rows||[]).slice().sort((first,second)=>(Number(first.id)||0)-(Number(second.id)||0))}
function mergeRows(current,incoming){
const byUid=new Map()
;(current||[]).concat(incoming||[]).forEach((row)=>{if(row&&row.uid)byUid.set(row.uid,Object.assign({},byUid.get(row.uid)||{},row))})
return sortRows(Array.from(byUid.values()))
}
function counterText(length){
const left=core().MESSAGE_MAX-length
if(length<COUNTER_FROM)return ""
return left>=0?left+" characters left":"Too long by "+(-left)+" characters"
}
function senderName(row){
const chat=core()
if(row.own)return "You"
return row.sender_label||chat.peerLabel(row.sender_device)
}
function mount(container,options){
const chat=core()
options=options||{}
let roomUid=options.room||""
let rows=[]
let replyTo=null
let alive=true
let hasOlder=false
let readTimer=null
let searching=false
const cards=new Map()
const pendingStates=new Map()
const host=chat.el("section","tchat-room-view")
const head=chat.el("header","tchat-room-head")
const titleBox=chat.el("div","tchat-room-titles")
const title=chat.el("h3","tchat-room-title")
const sub=chat.el("span","tchat-muted tchat-room-sub")
titleBox.append(title,sub)
const tools=chat.el("div","tchat-room-tools")
const back=chat.button("","tchat-icon-button tchat-back",()=>{if(typeof options.onBack==="function")options.onBack()},{icon:"arrow-left",label:"Back to the rooms"})
if(typeof options.onBack!=="function")back.classList.add("hidden")
const searchButton=chat.button("","tchat-icon-button",()=>toggleSearch(),{icon:"search",label:"Search in this room"})
const settingsButton=chat.button("","tchat-icon-button",()=>{const room=chat.roomByUid(roomUid);if(room&&typeof LoyaTeamChatRooms!=="undefined")LoyaTeamChatRooms.openSettings(room)},{icon:"settings",label:"Room settings"})
const inviteButton=chat.button("Invite","tchat-small tchat-invite hidden",()=>{const room=chat.roomByUid(roomUid);if(room&&typeof LoyaTeamChatRooms!=="undefined"&&LoyaTeamChatRooms.openInvite)LoyaTeamChatRooms.openInvite(room)},{icon:"users"})
inviteButton.setAttribute("aria-haspopup","dialog")
tools.append(inviteButton,searchButton,settingsButton)
head.append(back,titleBox,tools)
const members=chat.el("ul","tchat-members")
members.setAttribute("aria-label","Room members")
if(!options.showMembers)members.classList.add("hidden")
const searchBar=chat.el("form","tchat-search hidden")
searchBar.setAttribute("role","search")
const searchInput=chat.el("input","tchat-input")
searchInput.type="search"
searchInput.setAttribute("aria-label","Search text in this room")
searchInput.placeholder="Search in this room"
searchBar.append(searchInput,chat.button("Close","tchat-small",()=>toggleSearch(false)))
const results=chat.el("ul","tchat-results hidden")
results.setAttribute("aria-label","Search results")
const log=chat.el("ol","tchat-log")
log.setAttribute("role","log")
log.setAttribute("aria-live","polite")
log.setAttribute("aria-relevant","additions")
log.tabIndex=0
const olderButton=chat.button("Load older messages","tchat-small tchat-older hidden",()=>loadOlder())
const empty=chat.el("p","tchat-muted tchat-empty","No messages yet. Say hello.")
if(typeof EmptyState!=="undefined")EmptyState.decorate(empty,"chat")
const composer=chat.el("form","tchat-composer")
const replyChip=chat.el("div","tchat-reply-chip hidden")
const replyText=chat.el("span","tchat-reply-text")
replyChip.append(replyText,chat.button("","tchat-icon-button",()=>setReply(null),{icon:"close",label:"Cancel the reply"}))
const input=chat.el("textarea","tchat-input tchat-composer-input")
input.rows=2
input.placeholder="Type a message"
input.setAttribute("aria-label","Message")
input.maxLength=chat.MESSAGE_MAX
const counter=chat.el("span","tchat-muted tchat-counter")
counter.setAttribute("aria-live","polite")
const shareButton=chat.button("Share","tchat-small",()=>{if(typeof LoyaTeamChatShare!=="undefined")LoyaTeamChatShare.openMenu(shareButton,roomUid)},{icon:"add",title:"Share profiles, notes, commands, chains, findings, Loot or a file"})
shareButton.setAttribute("aria-haspopup","menu")
const sendButton=chat.button("Send","tchat-primary",null,{icon:"send"})
sendButton.type="submit"
const row=chat.el("div","tchat-composer-row")
row.append(shareButton,counter,sendButton)
composer.append(replyChip,input,row)
host.append(head,members,searchBar,results,olderButton,log,empty,composer)
container.append(host)
const drawHead=()=>{
const room=chat.roomByUid(roomUid)
title.textContent=room&&typeof LoyaTeamChatRooms!=="undefined"?LoyaTeamChatRooms.roomTitle(room):"Room"
const count=room&&typeof LoyaTeamChatRooms!=="undefined"?LoyaTeamChatRooms.memberCount(room):0
const parts=[room?chat.kindText(room.kind):""]
if(room&&room.kind==="direct")parts.push(chat.presenceText(chat.state.presence[room.peer_device]))
else if(count)parts.push(count+" member"+(count===1?"":"s"))
if(room&&room.allow_secrets)parts.push("secrets allowed")
sub.textContent=parts.filter(Boolean).join(", ")
const direct=!!(room&&room.kind==="direct")
inviteButton.classList.toggle("hidden",!direct)
const inviteText=direct?"Invite "+chat.roomName(room)+" to a room":"Invite to a room"
inviteButton.title=inviteText
inviteButton.setAttribute("aria-label",inviteText)
members.textContent=""
;((room&&room.members)||[]).filter((member)=>!member.removed_at).forEach((member)=>{
const presence=chat.state.presence[member.device_id]||(chat.state.identity&&member.device_id===chat.state.identity.device_id?"online":"offline")
const chip=chat.el("li","tchat-member tchat-presence-"+presence)
chip.append(chat.el("span","tchat-dot"),chat.el("span","",member.label||chat.peerLabel(member.device_id)))
chip.title=chat.presenceText(presence)
chip.setAttribute("aria-label",(member.label||chat.peerLabel(member.device_id))+", "+chat.presenceText(presence))
members.append(chip)
})
}
const findRow=(uid)=>rows.find((item)=>item.uid===uid)||null
const setReply=(target)=>{
replyTo=target?target.uid:null
replyChip.classList.toggle("hidden",!target)
replyText.textContent=target?"Reply to "+senderName(target)+": "+String(target.body||"").replace(/\s+/g," ").slice(0,90):""
if(target)input.focus()
}
const messageNode=(item)=>{
if(item.kind==="system"){const line=chat.el("li","tchat-msg tchat-msg-system",item.body||"");line.dataset.uid=item.uid;return line}
const node=chat.el("li","tchat-msg"+(item.own?" tchat-msg-own":"")+(item.kind==="share"||item.kind==="file"?" tchat-msg-card":""))
node.dataset.uid=item.uid
const top=chat.el("div","tchat-msg-head")
const who=chat.el("strong","tchat-msg-who",senderName(item))
const time=chat.el("time","tchat-msg-time",chat.timeText(item.sent_at||item.received_at))
if(item.sent_at)time.dateTime=String(item.sent_at)
top.append(who,time)
if(item.own&&stateText(item)){const chip=chat.el("span","tchat-msg-state tchat-state-"+shownState(item),stateText(item));top.append(chip)}
node.append(top)
if(item.reply_to){
const quoted=findRow(item.reply_to)
const quote=chat.el("blockquote","tchat-quote",quoted?senderName(quoted)+": "+String(quoted.body||"").replace(/\s+/g," ").slice(0,120):"Reply to an earlier message")
node.append(quote)
}
if(item.kind==="share"&&typeof LoyaTeamChatShare!=="undefined"){const card=LoyaTeamChatShare.shareCard(item);cards.set((item.share&&item.share.uid)||item.ref_uid||item.uid,card);node.append(card.element)}
else if(item.kind==="file"&&typeof LoyaTeamChatShare!=="undefined"){const card=LoyaTeamChatShare.fileCard(item);cards.set((item.file&&item.file.uid)||item.ref_uid||item.uid,card);node.append(card.element)}
else renderBody(node.appendChild(chat.el("div","tchat-msg-body")),item.body)
const actions=chat.el("div","tchat-msg-actions")
actions.append(chat.button("","tchat-icon-button",()=>setReply(item),{icon:"reply",label:"Reply to "+senderName(item)}),chat.button("","tchat-icon-button",()=>removeLocal(item),{icon:"trash",label:"Delete this message here only"}))
node.append(actions)
return node
}
const nearBottom=()=>log.scrollHeight-log.scrollTop-log.clientHeight<80
const focusSpot=()=>{
const active=document.activeElement
const item=active&&log.contains(active)?active.closest(".tchat-msg"):null
if(!item)return null
return {uid:item.dataset.uid,index:Array.from(item.querySelectorAll("button,pre,[tabindex]")).indexOf(active)}
}
const restoreFocus=(spot)=>{
if(!spot)return
const item=Array.from(log.querySelectorAll(".tchat-msg")).find((node)=>node.dataset.uid===spot.uid)
const target=item?item.querySelectorAll("button,pre,[tabindex]")[spot.index]:null
try{(target||log).focus()}catch(_){}
}
const draw=(stick)=>{
const keep=stick||nearBottom()
const spot=focusSpot()
cards.clear()
log.textContent=""
rows.forEach((item)=>log.append(messageNode(item)))
empty.classList.toggle("hidden",rows.length>0)
olderButton.classList.toggle("hidden",!hasOlder)
if(keep)log.scrollTop=log.scrollHeight
restoreFocus(spot)
}
const paintState=(item)=>{
const holder=Array.from(log.querySelectorAll(".tchat-msg")).find((entry)=>entry.dataset.uid===item.uid)
const node=holder?holder.querySelector(".tchat-msg-state"):null
if(!node){draw(false);return}
node.textContent=stateText(item)
node.className="tchat-msg-state tchat-state-"+shownState(item)
}
const applyState=(uid,state,counts)=>{
if(!uid)return
const item=findRow(uid)
if(!item){
if(state){const prior=pendingStates.get(uid);pendingStates.delete(uid);pendingStates.set(uid,laterState(prior,state));if(pendingStates.size>PENDING_STATES_MAX)pendingStates.delete(pendingStates.keys().next().value)}
return
}
const before=shownState(item)
item.state=laterState(item.state,state)
if(counts&&typeof counts==="object")item.receipts=Object.assign({},item.receipts||{},counts)
if(shownState(item)!==before)paintState(item)
}
const upsert=(item)=>{
if(!item||!item.uid)return
const known=findRow(item.uid)
const waiting=pendingStates.get(item.uid)
pendingStates.delete(item.uid)
if(item.own&&(known||waiting))item=Object.assign({},item,{state:laterState(laterState(known?known.state:"",waiting),item.state)})
const last=rows[rows.length-1]
if(!known&&(!last||(Number(item.id)||0)>(Number(last.id)||0))){
const keep=nearBottom()||item.own
rows=rows.concat([item])
log.append(messageNode(item))
empty.classList.add("hidden")
if(keep)log.scrollTop=log.scrollHeight
return
}
rows=mergeRows(rows,[item])
draw(false)
}
const markRead=()=>{
if(readTimer)clearTimeout(readTimer)
readTimer=setTimeout(()=>{
readTimer=null
if(!alive||!roomUid||!rows.length||!chat.focused()||host.offsetParent===null)return
const last=rows[rows.length-1]
if(!chat.unreadFor(roomUid))return
chat.state.unread[roomUid]=0
chat.emit("unread",chat.state.unread)
chat.call("mark_read",[roomUid,last.id]).catch(()=>null)
},400)
}
const load=()=>{
rows=[];hasOlder=false;pendingStates.clear();setReply(null);draw(true)
drawHead()
if(!roomUid){empty.textContent="Pick a room.";return Promise.resolve()}
empty.textContent="Loading..."
const asked=roomUid
return chat.call("messages",[roomUid,0,PAGE_SIZE]).then((list)=>{
if(!alive||asked!==roomUid)return
rows=sortRows(Array.isArray(list)?list:[])
hasOlder=rows.length>=PAGE_SIZE
empty.textContent="No messages yet. Say hello."
draw(true)
markRead()
}).catch((error)=>{if(alive)empty.textContent=chat.errorText(error,"Messages could not be loaded.")})
}
const loadOlder=()=>{
if(!rows.length)return
const first=rows[0]
olderButton.disabled=true
chat.call("messages",[roomUid,first.id,PAGE_SIZE]).then((list)=>{
const older=Array.isArray(list)?list:[]
hasOlder=older.length>=PAGE_SIZE
const height=log.scrollHeight
rows=mergeRows(older,rows)
draw(false)
log.scrollTop=log.scrollHeight-height
}).catch((error)=>chat.say(chat.errorText(error,"Older messages could not be loaded."),"error")).then(()=>{olderButton.disabled=false})
}
const removeLocal=(item)=>{
const ask=typeof appConfirm==="function"?appConfirm("Delete this message on this device only? The others keep their copy.",{okLabel:"Delete here",danger:true}):Promise.resolve(true)
ask.then((yes)=>{if(!yes)return;chat.call("delete_local",[item.uid]).then(()=>{rows=rows.filter((entry)=>entry.uid!==item.uid);draw(false)}).catch((error)=>chat.say(chat.errorText(error,"The message could not be deleted."),"error"))})
}
const syncComposer=()=>{
const length=input.value.length
counter.textContent=counterText(length)
sendButton.disabled=!input.value.trim()||length>chat.MESSAGE_MAX||!roomUid
}
const send=()=>{
const text=input.value
if(!text.trim()||text.length>chat.MESSAGE_MAX||!roomUid)return
sendButton.disabled=true
chat.call("send",[roomUid,text,replyTo||""]).then((sent)=>{
input.value=""
setReply(null)
if(sent&&sent.uid)upsert(Object.assign({own:true},sent))
}).catch((error)=>chat.say(chat.errorText(error,"The message was not sent."),"error")).then(()=>{syncComposer();input.focus()})
}
composer.addEventListener("submit",(event)=>{event.preventDefault();send()})
input.addEventListener("input",syncComposer)
input.addEventListener("paste",(event)=>{if(typeof LoyaTeamChatDrop!=="undefined")LoyaTeamChatDrop.onPaste(roomUid,event)})
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"&&!event.shiftKey&&!event.isComposing){event.preventDefault();send();return}
if(event.key==="Escape"&&replyTo){event.preventDefault();event.stopPropagation();setReply(null)}
})
const toggleSearch=(flag)=>{
searching=flag===undefined?!searching:!!flag
searchBar.classList.toggle("hidden",!searching)
results.classList.toggle("hidden",!searching)
searchButton.setAttribute("aria-expanded",searching?"true":"false")
results.textContent=""
if(searching)searchInput.focus();else{searchInput.value="";input.focus()}
}
searchBar.addEventListener("submit",(event)=>{
event.preventDefault()
const query=searchInput.value.trim()
results.textContent=""
if(!query)return
chat.call("search",[roomUid,query]).then((list)=>{
results.textContent=""
const found=Array.isArray(list)?list:[]
if(!found.length){results.append(chat.el("li","tchat-muted","Nothing found."));return}
found.forEach((item)=>{const line=chat.el("li","tchat-result");line.append(chat.el("strong","",senderName(item)),chat.el("span","tchat-muted"," "+chat.timeText(item.sent_at)+" "),chat.el("span","",String(item.body||"").replace(/\s+/g," ").slice(0,200)));results.append(line)})
}).catch((error)=>results.append(chat.el("li","tchat-problem",chat.errorText(error,"Search failed."))))
})
searchInput.addEventListener("keydown",(event)=>{if(event.key==="Escape"){event.preventDefault();event.stopPropagation();toggleSearch(false)}})
const forRoom=(event)=>{const item=event.message||event;return (event.room||item.room_uid)===roomUid}
const offs=[
chat.on("message",(event)=>{if(!forRoom(event))return;upsert(event.message||event);markRead()}),
chat.on("message_state",(event)=>{if(event.room&&event.room!==roomUid)return;applyState(event.uid,event.state)}),
chat.on("receipt",(event)=>{
if(event.room&&event.room!==roomUid)return
if(event.uid)applyState(event.uid,event.state,event.receipts)
;(Array.isArray(event.read)?event.read:[]).forEach((entry)=>{if(entry&&entry.uid)applyState(entry.uid,"",entry.receipts)})
}),
chat.on("share_state",(event)=>{const card=cards.get(event.uid);if(card)card.update(event)}),
chat.on("file_progress",(event)=>{const card=cards.get(event.uid);if(card)card.update(event)}),
chat.on("share_offer",(event)=>{if(forRoom(event)&&event.message)upsert(event.message)}),
chat.on("file_offer",(event)=>{if(forRoom(event)&&event.message)upsert(event.message)}),
chat.on("rooms",drawHead),
chat.on("presence",drawHead)
]
const onFocus=()=>markRead()
if(typeof window!=="undefined")window.addEventListener("focus",onFocus)
chat.setViewing(roomUid,true)
syncComposer()
load()
return {
element:host,
room(){return roomUid},
setRoom(uid){if(uid===roomUid)return;chat.setViewing(roomUid,false);roomUid=uid||"";chat.setViewing(roomUid,true);toggleSearch(false);syncComposer();load()},
focus(){try{input.focus()}catch(_){}},
reload:load,
destroy(){alive=false;if(readTimer)clearTimeout(readTimer);chat.setViewing(roomUid,false);offs.forEach((off)=>off());if(typeof window!=="undefined")window.removeEventListener("focus",onFocus);host.remove()}
}
}
return {PAGE_SIZE,splitFences,renderBody,stateText,shownState,laterState,sortRows,mergeRows,counterText,mount}
})()
if(typeof window!=="undefined")window.LoyaTeamChatMessages=LoyaTeamChatMessages
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatMessages}
