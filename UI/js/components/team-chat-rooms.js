const LoyaTeamChatRooms=(()=>{
const ROOM_NAME_MAX=80
const ROOM_MEMBERS_MAX=31
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function activity(room){return String(room.last_activity_at||room.updated_at||room.created_at||"")}
function byActivity(first,second){return activity(second).localeCompare(activity(first))||String(first.name||"").localeCompare(String(second.name||""))}
function visibleRooms(rooms){return (rooms||[]).filter((room)=>room&&room.uid&&!room.left_at&&!room.left)}
function groupRooms(rooms){
const list=visibleRooms(rooms)
return {rooms:list.filter((room)=>room.kind!=="direct").sort(byActivity),direct:list.filter((room)=>room.kind==="direct").sort(byActivity)}
}
function roomTitle(room){
const chat=core()
const name=chat?chat.roomName(room):(room&&room.name)||"Room"
return (room&&room.kind==="direct"?"@ ":"# ")+name
}
function roomPresence(room,presence){
if(!room||room.kind!=="direct")return ""
const value=(presence||{})[room.peer_device]
return value&&value!=="offline"?"":"offline"
}
function memberCount(room){
if(room&&Array.isArray(room.members))return room.members.filter((member)=>!member.removed_at).length
return Math.max(0,Number(room&&room.member_count)||0)
}
function activePeers(peers){return (peers||[]).filter((peer)=>peer&&peer.device_id&&(peer.state||"active")==="active")}
function memberCandidates(peers,members){
const taken=new Set((members||[]).filter((member)=>!member.removed_at).map((member)=>member.device_id))
return activePeers(peers).filter((peer)=>!taken.has(peer.device_id))
}
function checkRoomName(value){
const text=String(value||"").trim()
if(!text)return {ok:false,message:"Give the room a name."}
if(text.length>ROOM_NAME_MAX)return {ok:false,message:"Keep the name under "+ROOM_NAME_MAX+" characters."}
return {ok:true,value:text,message:""}
}
function moveFocus(list,event){
const items=Array.from(list.querySelectorAll(".tchat-room"))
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
function roomItem(room,selected,onSelect){
const chat=core()
const item=chat.el("li","tchat-room-row")
const unread=chat.unreadFor(room.uid)
const offline=roomPresence(room,chat.state.presence)
const node=chat.button("","tchat-room"+(room.uid===selected?" tchat-room-on":"")+(room.muted?" tchat-room-muted":""),()=>onSelect(room.uid))
node.dataset.room=room.uid
if(room.uid===selected)node.setAttribute("aria-current","true")
node.append(chat.el("span","tchat-room-name",roomTitle(room)))
if(room.kind==="project")node.append(chat.el("span","tchat-room-tag","project"))
if(room.kind==="direct"){const presence=(chat.state.presence||{})[room.peer_device]||"offline";const dot=chat.el("span","tchat-dot tchat-presence-"+presence);dot.title=chat.presenceText(presence);node.append(dot)}
if(room.muted)node.append(chat.el("span","tchat-room-meta","muted"))
const label=[roomTitle(room).slice(2),chat.kindText(room.kind),offline,room.muted?"muted":""]
if(unread>0){const count=chat.el("span","tchat-count",chat.unreadText(unread));count.setAttribute("aria-hidden","true");node.append(count);label.push(unread+" unread")}
node.setAttribute("aria-label",label.filter(Boolean).join(", "))
item.append(node)
return item
}
function renderList(container,options){
const chat=core()
options=options||{}
let selected=options.selected||""
const host=chat.el("nav","tchat-rooms")
host.setAttribute("aria-label","Rooms and direct messages")
container.append(host)
let signature=""
const draw=(force)=>{
const groups=groupRooms(chat.state.rooms)
const next=JSON.stringify([selected,groups.rooms.concat(groups.direct).map((room)=>[room.uid,roomTitle(room),room.muted,room.kind,chat.unreadFor(room.uid),(chat.state.presence||{})[room.peer_device]||""])])
if(force!==true&&next===signature)return
signature=next
const focusedRoom=host.contains(document.activeElement)&&document.activeElement.dataset?document.activeElement.dataset.room||"":""
host.textContent=""
const select=(uid)=>{selected=uid;draw(true);if(typeof options.onSelect==="function")options.onSelect(uid)}
const section=(title,rooms,empty)=>{
const heading=chat.el("h3","tchat-rooms-title",title)
const list=chat.el("ul","tchat-room-list")
list.addEventListener("keydown",(event)=>moveFocus(list,event))
rooms.forEach((room)=>list.append(roomItem(room,selected,select)))
host.append(heading)
if(rooms.length)host.append(list);else host.append(chat.el("p","tchat-muted tchat-rooms-empty",empty))
}
section("Rooms",groups.rooms,"No rooms yet.")
section("Direct",groups.direct,"No direct messages yet.")
const actions=chat.el("div","tchat-rooms-actions")
actions.append(chat.button("Room","tchat-small",()=>openCreate({kind:"adhoc"}).then((room)=>{if(room&&room.uid)select(room.uid)}),{icon:"add",title:"New room"}),chat.button("Direct","tchat-small",()=>openDirect().then((room)=>{if(room&&room.uid)select(room.uid)}),{icon:"user",title:"New direct message"}))
host.append(actions)
if(focusedRoom){const again=Array.from(host.querySelectorAll(".tchat-room")).find((node)=>node.dataset.room===focusedRoom);if(again)again.focus()}
}
const offs=["rooms","unread","presence","peers"].map((type)=>chat.on(type,()=>draw(false)))
draw(true)
return {setSelected(uid){selected=uid||"";draw(false)},redraw:()=>draw(true),destroy(){offs.forEach((off)=>off());host.remove()},element:host}
}
function peerChecks(chat,peers,picked){
const box=chat.el("div","tchat-peer-checks")
const inputs=[]
if(!peers.length)box.append(chat.el("p","tchat-muted","No paired devices yet. Pair one in Settings, Extensions, Team chat."))
peers.forEach((peer)=>{
const online=(chat.state.presence[peer.device_id]||"offline")!=="offline"
const item=chat.check((peer.label||peer.device_id)+"  "+(peer.short_fingerprint||chat.shortFingerprint(peer.fingerprint||peer.spki_sha256||""))+(online?"":"  (offline)"),picked&&picked.indexOf(peer.device_id)>=0)
item.input.value=peer.device_id
inputs.push(item.input)
box.append(item.box)
})
return {box,values:()=>inputs.filter((input)=>input.checked).map((input)=>input.value)}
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
name.value=project?String(project.name||""):""
const peers=activePeers(chat.state.peers)
const members=peerChecks(chat,peers,[])
body.append(chat.field(project?"Room name (the project)":"Room name",name),chat.el("span","tchat-field-label","Members"),members.box,chat.el("p","tchat-muted","You own the room: only you add or remove members. Up to 32 members."))
let done=null
const create=(card)=>{
const checked=checkRoomName(name.value)
if(!checked.ok){card.setStatus(checked.message,"error");name.focus();return}
const picked=members.values()
if(picked.length>ROOM_MEMBERS_MAX){card.setStatus("A room holds up to 32 members.","error");return}
card.setBusy(true)
chat.call("room_create",[kind,checked.value,project?String(project.uid||""):"",picked]).then((room)=>{done=room||null;card.close("action");chat.refreshRooms();chat.say("Room "+checked.value+" created.","success")}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The room could not be created."),"error")})
}
LoyaProfileCard.open({title:project?"Create the project room":"New room",icon:"chat",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"create",label:"Create",kind:"primary"}],onAction:(id,card)=>{if(id==="create")create(card)},onClose:()=>resolve(done)})
name.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();const card=LoyaProfileCard.top();if(card)create(card)}})
})
}
function openDirect(){
const chat=core()
return new Promise((resolve)=>{
if(typeof LoyaProfileCard==="undefined"){resolve(null);return}
const body=chat.el("div","tchat-dialog")
const peers=activePeers(chat.state.peers)
const list=chat.el("ul","tchat-peer-pick")
let done=null
let card=null
if(!peers.length)body.append(chat.el("p","tchat-muted","No paired devices yet. Pair one in Settings, Extensions, Team chat."))
peers.forEach((peer)=>{
const item=chat.el("li")
item.append(chat.button(peer.label||peer.device_id,"tchat-peer-button",()=>{
card.setBusy(true)
chat.call("direct_room",[peer.device_id]).then((room)=>{done=room||null;card.close("action");chat.refreshRooms()}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The direct message could not be opened."),"error")})
},{icon:"user",label:"Message "+(peer.label||peer.device_id)}))
list.append(item)
})
body.append(list)
card=LoyaProfileCard.open({title:"Direct message",icon:"user",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}],onClose:()=>resolve(done)})
})
}
function openSettings(room){
const chat=core()
if(!room||typeof LoyaProfileCard==="undefined")return null
const own=!!(room.is_owner||(chat.state.identity&&room.owner_device===chat.state.identity.device_id))
const body=chat.el("div","tchat-dialog")
const name=chat.el("input","tchat-input")
name.type="text"
name.maxLength=ROOM_NAME_MAX
name.value=room.name||""
name.disabled=!own||room.kind==="direct"
const muted=chat.check("Mute this room (no alerts, not counted in the badge)",room.muted)
const secrets=chat.check("Allow Loot and secret values here",room.allow_secrets,"switch")
body.append(chat.field("Name",name,own?"":"Only the room owner can rename it."),muted.box,secrets.box,chat.el("p","tchat-muted","Secret bearing shares travel only when you and every member switched this on."))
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
const adding=candidates.length?peerChecks(chat,candidates,[]):null
if(adding)body.append(chat.el("span","tchat-field-label","Add members"),adding.box)
const save=(card)=>{
const patch={}
const checked=checkRoomName(name.value)
if(!name.disabled&&checked.ok&&checked.value!==room.name)patch.name=checked.value
if(!name.disabled&&!checked.ok){card.setStatus(checked.message,"error");return}
if(muted.input.checked!==!!room.muted)patch.muted=muted.input.checked
const wantSecrets=secrets.input.checked!==!!room.allow_secrets
const add=adding?adding.values():[]
const remove=Array.from(removed)
const ask=wantSecrets&&secrets.input.checked?chat.typedConfirm({title:"Allow secrets in this room",message:"Loot and secret values can then travel in this room when every member allows it too.",word:"SHARE SECRETS",okLabel:"Allow",danger:true}):Promise.resolve(true)
ask.then((yes)=>{
if(wantSecrets&&secrets.input.checked&&!yes){secrets.input.checked=false;return}
if(wantSecrets){patch.allow_secrets=secrets.input.checked;if(secrets.input.checked)patch.confirm="SHARE SECRETS"}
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
return {ROOM_NAME_MAX,groupRooms,roomTitle,roomPresence,memberCount,activePeers,memberCandidates,checkRoomName,renderList,openCreate,openDirect,openSettings}
})()
if(typeof window!=="undefined")window.LoyaTeamChatRooms=LoyaTeamChatRooms
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatRooms}
