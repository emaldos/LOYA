const LoyaTeamChatRooms=(()=>{
const ROOM_NAME_MAX=80
const ROOM_MEMBERS_MAX=31
const MEMBERS_MAX=32
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function activity(room){return String(room.last_activity_at||room.updated_at||room.created_at||"")}
function byActivity(first,second){return activity(second).localeCompare(activity(first))||String(first.name||"").localeCompare(String(second.name||""))}
function visibleRooms(rooms){return (rooms||[]).filter((room)=>room&&room.uid&&!room.left_at&&!room.left)}
function groupRooms(rooms){
const list=visibleRooms(rooms)
return {rooms:list.filter((room)=>room.kind!=="direct").sort(byActivity),direct:list.filter((room)=>room.kind==="direct").sort(byActivity)}
}
function plainName(room){
const chat=core()
return chat?chat.roomName(room):(room&&room.name)||"Room"
}
function roomTitle(room){return (room&&room.kind==="direct"?"@ ":"# ")+plainName(room)}
function roomPresence(room,presence){
if(!room||room.kind!=="direct")return ""
const value=(presence||{})[room.peer_device]
return value&&value!=="offline"?"":"offline"
}
function memberCount(room){
if(room&&Array.isArray(room.members))return room.members.filter((member)=>!member.removed_at).length
return Math.max(0,Number(room&&room.member_count)||0)
}
function ownDevice(){
const chat=core()
return chat&&chat.state.identity?String(chat.state.identity.device_id||""):""
}
function activePeers(peers){
const own=ownDevice()
return (peers||[]).filter((peer)=>peer&&peer.device_id&&peer.device_id!==own&&(peer.state||"active")==="active")
}
function memberCandidates(peers,members){
const taken=new Set((members||[]).filter((member)=>!member.removed_at).map((member)=>member.device_id))
return activePeers(peers).filter((peer)=>!taken.has(peer.device_id))
}
function isMember(room,deviceId){return !!(room&&Array.isArray(room.members)&&room.members.some((member)=>member.device_id===deviceId&&!member.removed_at))}
function ownsRoom(room){
const own=ownDevice()
return !!(room&&(room.is_owner||(own&&room.owner_device===own)))
}
function roomIsFull(room){return memberCount(room)>=MEMBERS_MAX}
function inviteTargets(rooms,deviceId){return visibleRooms(rooms).filter((room)=>room.kind!=="direct"&&ownsRoom(room)&&!isMember(room,deviceId)).sort(byActivity).map((room)=>({room,full:roomIsFull(room)}))}
function matchRooms(rooms,query){
const words=String(query||"").toLowerCase().split(/\s+/).filter(Boolean)
return visibleRooms(rooms).filter((room)=>{const name=plainName(room).toLowerCase();return words.every((word)=>name.indexOf(word)>=0)}).sort(byActivity)
}
function peerPresence(peer){
const chat=core()
const live=chat&&chat.state.presence?chat.state.presence[peer.device_id]:""
return live||peer.presence||(peer.online?"online":"offline")
}
function peerFingerprint(peer){
const chat=core()
return peer.short_fingerprint||(chat?chat.shortFingerprint(peer.fingerprint||peer.spki_sha256||""):"")
}
function peerSignature(peers){return JSON.stringify(peers.map((peer)=>[peer.device_id,peer.label,peerPresence(peer)]))}
function checkRoomName(value){
const text=String(value||"").trim()
if(!text)return {ok:false,message:"Give the room a name."}
if(text.length>ROOM_NAME_MAX)return {ok:false,message:"Keep the name under "+ROOM_NAME_MAX+" characters."}
return {ok:true,value:text,message:""}
}
function openPairing(after){
const chat=core()
if(typeof LoyaTeamChatPairing==="undefined")return null
return LoyaTeamChatPairing.open({onClose:()=>{Promise.resolve(chat.refreshPeers()).then(()=>{if(typeof after==="function")after()})}})
}
function moveFocus(list,event){
const items=Array.from(list.querySelectorAll(".tchat-room")).filter((node)=>!node.disabled)
const index=items.indexOf(document.activeElement)
let next=-1
if(event.key==="ArrowDown")next=index<0?0:Math.min(items.length-1,index+1)
else if(event.key==="ArrowUp")next=index<0?0:Math.max(0,index-1)
else if(event.key==="Home")next=0
else if(event.key==="End")next=items.length-1
if(next<0||!items[next])return
event.preventDefault()
items[next].focus()
}
function presenceDot(chat,presence){
const dot=chat.el("span","tchat-dot tchat-presence-"+presence)
dot.title=chat.presenceText(presence)
return dot
}
function roomGlyph(chat,room){
const glyph=chat.el("span","tchat-room-glyph",room.kind==="direct"?"":"#")
if(room.kind==="direct")glyph.append(presenceDot(chat,(chat.state.presence||{})[room.peer_device]||"offline"))
else glyph.setAttribute("aria-hidden","true")
return glyph
}
function roomButton(room,className,run,extra){
const chat=core()
const unread=chat.unreadFor(room.uid)
const node=chat.button("","tchat-room"+(className?" "+className:""),run)
node.dataset.room=room.uid
node.title=roomTitle(room)
node.append(roomGlyph(chat,room),chat.el("span","tchat-room-name",plainName(room)))
if(room.kind==="project")node.append(chat.el("span","tchat-room-tag","project"))
if(room.muted)node.append(chat.el("span","tchat-room-meta","muted"))
if(extra)node.append(chat.el("span","tchat-room-meta",extra))
const label=[plainName(room),chat.kindText(room.kind),roomPresence(room,chat.state.presence),room.muted?"muted":"",extra||""]
if(unread>0){const count=chat.el("span","tchat-count",chat.unreadText(unread));count.setAttribute("aria-hidden","true");node.append(count);label.push(unread+" unread")}
node.setAttribute("aria-label",label.filter(Boolean).join(", "))
return node
}
function roomItem(room,selected,onSelect){
const chat=core()
const item=chat.el("li","tchat-room-row")
const node=roomButton(room,(room.uid===selected?"tchat-room-on":"")+(room.muted?" tchat-room-muted":""),()=>onSelect(room.uid))
if(room.uid===selected)node.setAttribute("aria-current","true")
item.append(node)
return item
}
function closeMenus(){if(typeof document!=="undefined")document.querySelectorAll(".tchat-menu").forEach((menu)=>{if(typeof menu._close==="function")menu._close(false)})}
function openNewMenu(anchor,actions){
const chat=core()
const wasOpen=anchor.getAttribute("aria-expanded")==="true"
closeMenus()
if(wasOpen)return null
const menu=chat.el("ul","tchat-menu tchat-menu-down")
menu.setAttribute("role","menu")
menu.setAttribute("aria-label","New")
const close=(refocus)=>{menu.remove();document.removeEventListener("mousedown",outside,true);anchor.setAttribute("aria-expanded","false");if(refocus)anchor.focus()}
const outside=(event)=>{if(!menu.contains(event.target)&&!anchor.contains(event.target))close(false)}
menu._close=close
;[["Room","add",actions.room],["Direct message","user",actions.direct],["Pair a device","shield",actions.pair]].forEach(([label,icon,run])=>{
const item=chat.el("li")
item.setAttribute("role","none")
const node=chat.button(label,"tchat-menu-item",()=>{close(false);run()},{icon})
node.setAttribute("role","menuitem")
node.tabIndex=-1
item.append(node)
menu.append(item)
})
menu.addEventListener("keydown",(event)=>{
const items=Array.from(menu.querySelectorAll(".tchat-menu-item"))
const index=items.indexOf(document.activeElement)
if(event.key==="Escape"||event.key==="Tab"){event.preventDefault();event.stopPropagation();close(true);return}
let next=-1
if(event.key==="ArrowDown")next=(index+1)%items.length
else if(event.key==="ArrowUp")next=(index-1+items.length)%items.length
else if(event.key==="Home")next=0
else if(event.key==="End")next=items.length-1
if(next>=0){event.preventDefault();items[next].focus()}
})
anchor.parentNode.insertBefore(menu,anchor.nextSibling)
anchor.setAttribute("aria-expanded","true")
document.addEventListener("mousedown",outside,true)
const first=menu.querySelector(".tchat-menu-item")
if(first)first.focus()
return menu
}
function welcome(chat,paired,actions){
const box=chat.el("div","tchat-rooms-welcome")
const icon=chat.icon("chat")
icon.classList.add("tchat-welcome-icon")
box.append(icon,chat.el("p","tchat-welcome-title","No conversations yet"))
box.append(chat.el("p","tchat-muted tchat-welcome-text",paired?"Start a direct message with a paired device, or create a room for your team.":"First pair a device on your network. Then start a direct message or create a room."))
const buttons=chat.el("div","tchat-welcome-actions")
if(paired)buttons.append(chat.button("Direct message","tchat-primary",actions.direct,{icon:"user"}),chat.button("New room","",actions.room,{icon:"add"}),chat.button("Pair a device","",actions.pair,{icon:"shield"}))
else buttons.append(chat.button("Pair a device","tchat-primary",actions.pair,{icon:"shield"}),chat.button("New room","",actions.room,{icon:"add"}))
box.append(buttons)
return box
}
function renderList(container,options){
const chat=core()
options=options||{}
let selected=options.selected||""
const host=chat.el("nav","tchat-rooms")
host.setAttribute("aria-label","Rooms and direct messages")
container.append(host)
let signature=""
let draw=()=>{}
const select=(uid)=>{selected=uid;draw(true);if(typeof options.onSelect==="function")options.onSelect(uid)}
const opened=(room)=>{if(room&&room.uid)select(room.uid)}
const actions={find:()=>openFind().then(opened),room:()=>openCreate({kind:"adhoc"}).then(opened),direct:()=>openDirect().then(opened),pair:()=>openPairing()}
const top=chat.el("div","tchat-rooms-top")
const find=chat.button("Find or create a room","tchat-find",()=>actions.find(),{icon:"search",title:"Find a room or a direct message, or create a room"})
find.setAttribute("aria-haspopup","dialog")
const newButton=chat.button("New","tchat-new",()=>openNewMenu(newButton,actions),{icon:"add",title:"New room, direct message or pairing"})
newButton.setAttribute("aria-haspopup","menu")
newButton.setAttribute("aria-expanded","false")
top.append(find,newButton)
const sections=chat.el("div","tchat-rooms-sections")
host.append(top,sections)
draw=(force)=>{
const groups=groupRooms(chat.state.rooms)
const paired=activePeers(chat.state.peers).length>0
const next=JSON.stringify([selected,paired,groups.rooms.concat(groups.direct).map((room)=>[room.uid,roomTitle(room),room.muted,room.kind,chat.unreadFor(room.uid),(chat.state.presence||{})[room.peer_device]||""])])
if(force!==true&&next===signature)return
signature=next
const active=document.activeElement
const focusedRoom=sections.contains(active)&&active.dataset?active.dataset.room||"":""
sections.textContent=""
if(!groups.rooms.length&&!groups.direct.length){sections.append(welcome(chat,paired,actions));return}
const section=(title,rooms,empty)=>{
const heading=chat.el("h3","tchat-rooms-title")
heading.append(chat.el("span","tchat-rooms-label",title),chat.el("span","tchat-rooms-count",String(rooms.length)))
heading.setAttribute("aria-label",title+", "+rooms.length)
sections.append(heading)
if(!rooms.length){sections.append(chat.el("p","tchat-muted tchat-rooms-empty",empty));return}
const list=chat.el("ul","tchat-room-list")
list.addEventListener("keydown",(event)=>moveFocus(list,event))
rooms.forEach((room)=>list.append(roomItem(room,selected,select)))
sections.append(list)
}
section("Rooms",groups.rooms,"No rooms yet. Use Find or create a room.")
section("Direct messages",groups.direct,paired?"No direct messages yet. Use New, Direct message.":"Pair a device to message it.")
if(focusedRoom){const again=Array.from(sections.querySelectorAll(".tchat-room")).find((node)=>node.dataset.room===focusedRoom);if(again)again.focus()}
}
const offs=["rooms","unread","presence","peers"].map((type)=>chat.on(type,()=>draw(false)))
draw(true)
return {setSelected(uid){selected=uid||"";draw(false)},redraw:()=>draw(true),destroy(){closeMenus();offs.forEach((off)=>off());host.remove()},element:host}
}
function peerChecks(chat,peers,picked){
const box=chat.el("ul","tchat-peer-checks")
peers.forEach((peer)=>{
const presence=peerPresence(peer)
const item=chat.el("li")
const row=chat.el("label","tchat-peer-check")
const input=chat.el("input")
input.type="checkbox"
input.value=peer.device_id
input.checked=picked.has(peer.device_id)
input.addEventListener("change",()=>{if(input.checked)picked.add(peer.device_id);else picked.delete(peer.device_id)})
const text=chat.el("span","tchat-peer-text")
text.append(chat.el("span","tchat-peer-name",peer.label||peer.device_id),chat.el("span","tchat-peer-fp",peerFingerprint(peer)))
row.append(input,presenceDot(chat,presence),text,chat.el("span","tchat-peer-state",presence==="offline"?"Offline":chat.presenceText(presence)))
item.append(row)
box.append(item)
})
return box
}
function noPeers(chat,text,after,primary){
const box=chat.el("div","tchat-no-peers")
box.append(chat.el("p","tchat-text-block",text),chat.button("Pair a device",primary?"tchat-primary":"",()=>openPairing(after),{icon:"shield"}))
return box
}
function openCreate(options){
const chat=core()
options=options||{}
return new Promise((resolve)=>{
if(typeof LoyaProfileCard==="undefined"){resolve(null);return}
const project=options.project||null
const kind=project?"project":"adhoc"
const body=chat.el("div","tchat-dialog")
const name=chat.el("input","tchat-input")
name.type="text"
name.maxLength=ROOM_NAME_MAX
name.value=project?String(project.name||""):String(options.name||"").slice(0,ROOM_NAME_MAX)
const picked=new Set((options.members||[]).map(String))
const membersBox=chat.el("div","tchat-member-pick")
let shown=""
let card=null
const fill=(force)=>{
const peers=activePeers(chat.state.peers)
const next=peerSignature(peers)
if(force!==true&&next===shown)return
shown=next
membersBox.textContent=""
if(!peers.length){membersBox.append(noPeers(chat,"No paired devices yet. Pair one to add it here, or create the room now and add members later.",()=>fill(true),false));return}
membersBox.append(peerChecks(chat,peers,picked))
if(peers.some((peer)=>peerPresence(peer)==="offline"))membersBox.append(chat.el("p","tchat-muted","Offline devices get the room when they are back online."))
}
fill(true)
body.append(chat.field(project?"Room name (the project)":"Room name",name),chat.el("span","tchat-field-label","Members"),membersBox,chat.el("p","tchat-muted","You own the room: only you add or remove members. Up to "+MEMBERS_MAX+" members."))
let done=null
const create=(openCard)=>{
const checked=checkRoomName(name.value)
if(!checked.ok){openCard.setStatus(checked.message,"error");name.focus();return}
const allowed=new Set(activePeers(chat.state.peers).map((peer)=>peer.device_id))
const members=Array.from(picked).filter((device)=>allowed.has(device))
if(members.length>ROOM_MEMBERS_MAX){openCard.setStatus("A room holds up to "+MEMBERS_MAX+" members.","error");return}
openCard.setBusy(true)
chat.call("room_create",[kind,checked.value,project?String(project.uid||""):"",members]).then((room)=>{done=room||null;openCard.close("action");chat.refreshRooms();chat.say("Room "+checked.value+" created.","success")}).catch((error)=>{openCard.setBusy(false);openCard.setStatus(chat.errorText(error,"The room could not be created."),"error")})
}
card=LoyaProfileCard.open({title:project?"Create the project room":"New room",icon:"chat",size:"sm",className:"tchat-card-dialog",body,initialFocus:"input",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"create",label:"Create",kind:"primary"}],onAction:(id,openCard)=>{if(id==="create")create(openCard)},onClose:()=>resolve(done)})
name.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();create(card)}})
Promise.resolve(chat.refreshPeers()).then(()=>{if(!card||typeof card.isOpen!=="function"||card.isOpen())fill(false)})
})
}
function openDirect(){
const chat=core()
return new Promise((resolve)=>{
if(typeof LoyaProfileCard==="undefined"){resolve(null);return}
const body=chat.el("div","tchat-dialog")
let done=null
let card=null
let shown=""
const start=(peer)=>{
card.setBusy(true)
chat.call("direct_room",[peer.device_id]).then((room)=>{done=room||null;card.close("action");chat.refreshRooms()}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The direct message could not be opened."),"error")})
}
const fill=(force)=>{
const peers=activePeers(chat.state.peers)
const next=peerSignature(peers)
if(force!==true&&next===shown)return
shown=next
body.textContent=""
if(!peers.length){body.append(noPeers(chat,"No device is paired yet. Pair a device on your network first, then message it here.",()=>fill(true),true));return}
const list=chat.el("ul","tchat-peer-pick")
peers.forEach((peer)=>{
const presence=peerPresence(peer)
const item=chat.el("li")
const node=chat.button("","tchat-peer-button",()=>start(peer),{label:"Message "+(peer.label||peer.device_id)+", "+chat.presenceText(presence)})
const text=chat.el("span","tchat-peer-text")
text.append(chat.el("span","tchat-peer-name",peer.label||peer.device_id),chat.el("span","tchat-peer-fp",peerFingerprint(peer)))
node.append(presenceDot(chat,presence),text,chat.el("span","tchat-peer-state",chat.presenceText(presence)))
item.append(node)
list.append(item)
})
const more=chat.el("div","tchat-direct-more")
more.append(chat.el("span","tchat-muted","Someone else?"),chat.button("Pair a device","tchat-small",()=>openPairing(()=>fill(true)),{icon:"shield"}))
body.append(chat.el("p","tchat-muted","Pick a paired device to message."),list,more)
}
fill(true)
card=LoyaProfileCard.open({title:"Direct message",icon:"user",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}],onClose:()=>resolve(done)})
Promise.resolve(chat.refreshPeers()).then(()=>{if(!card||typeof card.isOpen!=="function"||card.isOpen())fill(false)})
})
}
function openFind(options){
const chat=core()
options=options||{}
return new Promise((resolve)=>{
if(typeof LoyaProfileCard==="undefined"){resolve(null);return}
const body=chat.el("div","tchat-dialog tchat-find-dialog")
const input=chat.el("input","tchat-input")
input.type="search"
input.maxLength=ROOM_NAME_MAX
input.autocomplete="off"
input.spellcheck=false
input.placeholder="Type a room or a name"
input.value=String(options.query||"")
const results=chat.el("ul","tchat-room-list tchat-find-list")
results.setAttribute("aria-label","Matching rooms")
const status=chat.el("p","tchat-muted tchat-find-status")
status.setAttribute("aria-live","polite")
let done=null
let next=null
let card=null
const finish=(room)=>{done=room;card.close("action")}
const createNew=()=>{const checked=checkRoomName(input.value);next={kind:"adhoc",name:checked.ok?checked.value:""};card.close("action")}
const create=chat.button("Create new room","tchat-find-create",()=>createNew(),{icon:"add"})
const draw=()=>{
const query=input.value.trim()
const found=matchRooms(chat.state.rooms,query)
results.textContent=""
found.forEach((room)=>{const item=chat.el("li","tchat-room-row");item.append(roomButton(room,"",()=>finish(room)));results.append(item)})
results.classList.toggle("hidden",!found.length)
status.textContent=found.length?found.length+(found.length===1?" match":" matches"):query?"No room matches "+query+".":"No rooms yet."
create.querySelector(".tchat-button-text").textContent=query?"Create new room \""+query+"\"":"Create new room"
}
input.addEventListener("input",draw)
input.addEventListener("keydown",(event)=>{
if(event.key==="ArrowDown"){const first=results.querySelector(".tchat-room");if(first){event.preventDefault();first.focus()}}
else if(event.key==="Enter"){event.preventDefault();const query=input.value.trim();const found=matchRooms(chat.state.rooms,query);if(query&&found.length)finish(found[0]);else createNew()}
})
results.addEventListener("keydown",(event)=>{if(event.key==="ArrowUp"&&results.querySelector(".tchat-room")===document.activeElement){event.preventDefault();input.focus();return}moveFocus(results,event)})
body.append(chat.field("Find a room or a direct message",input),status,results,create)
draw()
card=LoyaProfileCard.open({title:"Find or create a room",icon:"chat",size:"sm",className:"tchat-card-dialog",body,initialFocus:"input",actions:[{id:"cancel",label:"Cancel",kind:"ghost"}],onClose:()=>{if(next)openCreate(next).then(resolve);else resolve(done)}})
})
}
function openInvite(room){
const chat=core()
return new Promise((resolve)=>{
if(!room||room.kind!=="direct"||typeof LoyaProfileCard==="undefined"){resolve(null);return}
const peerId=String(room.peer_device||"")
const peerName=plainName(room)
const peer=chat.peerByDevice(peerId)
const paired=!!(peer&&(peer.state||"active")==="active")
const body=chat.el("div","tchat-dialog")
let done=null
let next=null
let card=null
const add=(target)=>{
card.setBusy(true)
card.setStatus("")
chat.call("room_members",[target.uid,[peerId],[]]).then((updated)=>{done=updated&&updated.uid?updated:target;card.close("action");chat.refreshRooms();chat.say(peerName+" added to "+roomTitle(target)+".","success")}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,peerName+" could not be added."),"error")})
}
if(!paired)body.append(chat.el("p","tchat-text-block",peerName+" is not a paired device any more, so it cannot join a room."))
else{
const targets=inviteTargets(chat.state.rooms,peerId)
body.append(chat.el("p","tchat-muted","Rooms you own where "+peerName+" is not a member yet. You sign the new member list and it goes to every member."))
if(!targets.length)body.append(chat.el("p","tchat-text-block","You own no room without "+peerName+" yet."))
else{
const list=chat.el("ul","tchat-room-list tchat-invite-list")
list.addEventListener("keydown",(event)=>moveFocus(list,event))
targets.forEach(({room:target,full})=>{
const item=chat.el("li","tchat-room-row")
const count=memberCount(target)
const node=roomButton(target,full?"tchat-room-full":"",()=>add(target),full?"full":count+(count===1?" member":" members"))
node.disabled=full
if(full)node.title="This room already has "+MEMBERS_MAX+" members."
item.append(node)
list.append(item)
})
body.append(list)
}
body.append(chat.button("New room with "+peerName,"tchat-find-create",()=>{next={kind:"adhoc",members:[peerId]};card.close("action")},{icon:"add"}))
}
card=LoyaProfileCard.open({title:"Invite to a room",subtitle:peerName,icon:"chat",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}],onClose:()=>{if(next)openCreate(next).then(resolve);else resolve(done)}})
})
}
function openSettings(room){
const chat=core()
if(!room||typeof LoyaProfileCard==="undefined")return null
const own=ownsRoom(room)
const body=chat.el("div","tchat-dialog")
const name=chat.el("input","tchat-input")
name.type="text"
name.maxLength=ROOM_NAME_MAX
name.value=room.name||""
name.disabled=!own||room.kind==="direct"
const muted=chat.check("Mute this room (no alerts, not counted in the badge)",room.muted)
const secrets=chat.check("Allow Loot and secret values here",room.allow_secrets,"switch")
const personal=chat.check("Allow OSINT personal data here",room.allow_personal,"switch")
body.append(chat.field("Name",name,own?"":"Only the room owner can rename it."),muted.box,secrets.box,chat.el("p","tchat-muted","Secret bearing shares travel only when you and every member switched this on."),personal.box,chat.el("p","tchat-muted","Without it, profiles shared here leave out employees, social accounts, identities and breaches."))
const members=(room.members||[]).filter((member)=>!member.removed_at)
const memberList=chat.el("ul","tchat-member-list")
const removed=new Set()
members.forEach((member)=>{
const row=chat.el("li","tchat-member-row")
row.append(chat.el("span","tchat-member-name",member.label||chat.peerLabel(member.device_id)),chat.el("span","tchat-muted",member.role==="owner"?"owner":""))
if(own&&member.role!=="owner"&&room.kind!=="direct"){
const toggle=chat.button("Remove","tchat-small tchat-danger",()=>{const off=removed.has(member.device_id);if(off)removed.delete(member.device_id);else removed.add(member.device_id);toggle.querySelector(".tchat-button-text").textContent=off?"Remove":"Keep";row.classList.toggle("tchat-member-out",!off)},{label:"Remove "+(member.label||member.device_id)})
row.append(toggle)
}
memberList.append(row)
})
body.append(chat.el("span","tchat-field-label","Members"),memberList)
const candidates=own&&room.kind!=="direct"?memberCandidates(chat.state.peers,members):[]
const addPicked=new Set()
if(candidates.length)body.append(chat.el("span","tchat-field-label","Add members"),peerChecks(chat,candidates,addPicked))
const save=(card)=>{
const patch={}
const checked=checkRoomName(name.value)
if(!name.disabled&&checked.ok&&checked.value!==room.name)patch.name=checked.value
if(!name.disabled&&!checked.ok){card.setStatus(checked.message,"error");return}
if(muted.input.checked!==!!room.muted)patch.muted=muted.input.checked
const wantSecrets=secrets.input.checked!==!!room.allow_secrets
const add=Array.from(addPicked)
const remove=Array.from(removed)
if(memberCount(room)+add.length-remove.length>MEMBERS_MAX){card.setStatus("A room holds up to "+MEMBERS_MAX+" members.","error");return}
const wantPersonal=personal.input.checked!==!!room.allow_personal
const ask=wantSecrets&&secrets.input.checked?chat.typedConfirm({title:"Allow secrets in this room",message:"Loot and secret values can then travel in this room when every member allows it too.",word:"SHARE SECRETS",okLabel:"Allow",danger:true}):Promise.resolve(true)
ask.then((yes)=>{
if(wantSecrets&&secrets.input.checked&&!yes){secrets.input.checked=false;return "stop"}
if(wantSecrets){patch.allow_secrets=secrets.input.checked;if(secrets.input.checked)patch.confirm="SHARE SECRETS"}
return wantPersonal&&personal.input.checked?chat.typedConfirm({title:"Allow OSINT personal data in this room",message:"Names, work emails, phones, handles and breach records of OSINT profiles can then travel in this room.",word:"SHARE PERSONAL DATA",okLabel:"Allow",danger:true}):true
}).then((yes)=>{
if(yes==="stop")return
if(wantPersonal&&personal.input.checked&&!yes){personal.input.checked=false;return}
if(wantPersonal){patch.allow_personal=personal.input.checked;if(personal.input.checked)patch.confirm_personal="SHARE PERSONAL DATA"}
card.setBusy(true)
const steps=[]
if(Object.keys(patch).length)steps.push(chat.call("room_update",[room.uid,patch]))
if(add.length||remove.length)steps.push(chat.call("room_members",[room.uid,add,remove]))
Promise.all(steps).then(()=>{card.close("action");chat.refreshRooms();if(steps.length)chat.say("Room saved.","success")}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The room could not be saved."),"error")})
})
}
const leave=(card)=>{
const ask=typeof appConfirm==="function"?appConfirm("Leave "+chat.roomName(room)+"? The history stays here, read only.",{okLabel:"Leave",danger:true}):Promise.resolve(true)
ask.then((yes)=>{if(!yes)return;card.setBusy(true);chat.call("room_leave",[room.uid]).then(()=>{card.close("action");chat.refreshRooms();chat.say("You left the room.","success")}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"Leaving failed."),"error")})})
}
const actions=[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save",kind:"primary"}]
if(room.kind!=="direct")actions.unshift({id:"leave",label:"Leave room",kind:"danger"})
return LoyaProfileCard.open({title:roomTitle(room),subtitle:chat.kindText(room.kind),icon:"settings",size:"sm",className:"tchat-card-dialog",body,actions,onAction:(id,card)=>{if(id==="save")save(card);else if(id==="leave")leave(card)}})
}
return {ROOM_NAME_MAX,MEMBERS_MAX,groupRooms,roomTitle,roomPresence,memberCount,activePeers,memberCandidates,isMember,ownsRoom,roomIsFull,inviteTargets,matchRooms,peerPresence,checkRoomName,renderList,openCreate,openDirect,openFind,openInvite,openPairing,openSettings,closeMenus}
})()
if(typeof window!=="undefined")window.LoyaTeamChatRooms=LoyaTeamChatRooms
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatRooms}
