const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
const HOSTILE='<img src=x onerror="window.pwned=1">'
const ME="tc_me"
const LEE="tc_lee",SAM="tc_sam",KIM="tc_kim",OLD="tc_old"
const peerList=[{device_id:LEE,label:"Lee laptop",short_fingerprint:"c081 9e44 1a2f 0d6b",state:"active"},{device_id:SAM,label:"Sam "+HOSTILE,short_fingerprint:"77aa 0b13 cdcd cdcd",state:"active"},{device_id:KIM,label:"Kim desktop",fingerprint:"5e5e1234efefefef",state:"active"},{device_id:OLD,label:"Old box",short_fingerprint:"9999",state:"revoked"},{device_id:ME,label:"Me",state:"active"}]
let peersNow=peerList
const bridge={peers:()=>peersNow,rooms:()=>global.LoyaTeamChat?global.LoyaTeamChat.state.rooms:[],room_create:(kind,name,project,members)=>({uid:"rm_new",kind,name,members:[{device_id:ME,role:"owner"}].concat(members.map((device)=>({device_id:device,role:"member"})))}),room_members:(uid,add)=>({uid,add}),direct_room:(device)=>({uid:"dm_"+device,kind:"direct",peer_device:device})}
global.bridgeResolve=(name)=>{const key=name.split(".").pop();return name.indexOf("teamchat.")===0&&bridge[key]?{fn:bridge[key]}:null}
global.bridgeCall=(name,args)=>{calls.push([name,args]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing "+name))}
global.showToast=()=>{}
const cards=[]
global.LoyaProfileCard={open(options){const card={options,open:true,status:"",busy:false,close(reason){if(!card.open)return;card.open=false;if(typeof options.onClose==="function")options.onClose(reason||"api")},setBusy(flag){card.busy=!!flag},setStatus(text){card.status=text||""},isOpen(){return card.open},action(id){if(typeof options.onAction==="function")options.onAction(id,card);if(id==="cancel")card.close("action")}};cards.push(card);return card},top(){return cards.filter((card)=>card.open).pop()||null}}
const pairings=[]
global.LoyaTeamChatPairing={open(options){pairings.push(options);return {}}}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const {LoyaTeamChatRooms}=require(path.join(ROOT,"UI","js","components","team-chat-rooms.js"))
global.LoyaTeamChatRooms=LoyaTeamChatRooms
const {LoyaTeamChatMessages}=require(path.join(ROOT,"UI","js","components","team-chat-messages.js"))
const R=LoyaTeamChatRooms
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":" "+JSON.stringify(extra)))}}
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
const texts=(node,selector)=>node.querySelectorAll(selector).map((item)=>item.textContent)
const buttonNamed=(node,text)=>node.querySelectorAll("button").find((item)=>item.textContent===text)
const lastCard=()=>cards[cards.length-1]
const state=LoyaTeamChat.state
state.identity={device_id:ME}
state.enabled=true
;(async()=>{
state.peers=[]
state.rooms=[]
const host=doc.createElement("div")
doc.body.append(host)
const list=R.renderList(host,{onSelect:()=>{}})
check("top: full width Find or create field and a New button with a menu",!!host.querySelector(".tchat-rooms-top .tchat-find")&&host.querySelector(".tchat-find").textContent==="Find or create a room"&&host.querySelector(".tchat-new").getAttribute("aria-haspopup")==="menu")
check("empty, nothing paired: a friendly box says to pair first",/No conversations yet/.test(host.textContent)&&/First pair a device/.test(host.textContent)&&!host.querySelector(".tchat-rooms-title"))
check("empty, nothing paired: Pair a device is the first, primary button",texts(host.querySelector(".tchat-welcome-actions"),".tchat-button")[0]==="Pair a device"&&host.querySelector(".tchat-welcome-actions").querySelector(".tchat-button").classList.contains("tchat-primary"))
buttonNamed(host.querySelector(".tchat-welcome-actions"),"Pair a device").click()
check("empty: Pair a device opens the pairing flow",pairings.length===1)
state.peers=peerList
LoyaTeamChat.emit("peers",state.peers)
check("empty, paired: Direct message comes first, then New room and Pair a device",JSON.stringify(texts(host.querySelector(".tchat-welcome-actions"),".tchat-button"))===JSON.stringify(["Direct message","New room","Pair a device"]))
state.rooms=[{uid:"rm_acme",kind:"project",name:"ACME external",is_owner:true,owner_device:ME,members:[{device_id:ME},{device_id:SAM}],last_activity_at:"2026-12-03T10:00:00Z"},{uid:"rm_ctf",kind:"adhoc",name:"CTF "+HOSTILE,owner_device:LEE,members:[{device_id:ME},{device_id:LEE}],last_activity_at:"2026-12-03T09:00:00Z"},{uid:"rm_web",kind:"adhoc",name:"Web retest",is_owner:true,owner_device:ME,members:[{device_id:ME}],last_activity_at:"2026-12-02T09:00:00Z"},{uid:"dm_lee",kind:"direct",peer_device:LEE,peer_label:"Lee",members:[{device_id:ME},{device_id:LEE}],last_activity_at:"2026-12-03T11:00:00Z"}]
state.unread={rm_acme:3,dm_lee:1}
state.presence={[LEE]:"online"}
LoyaTeamChat.emit("rooms",state.rooms)
const titles=host.querySelectorAll(".tchat-rooms-title")
check("sections: clear headers with counts",titles.length===2&&texts(host,".tchat-rooms-label").join(",")==="Rooms,Direct messages"&&texts(host,".tchat-rooms-count").join(",")==="3,1"&&titles[0].getAttribute("aria-label")==="Rooms, 3")
const rows=host.querySelectorAll(".tchat-room-list .tchat-room")
check("rows: every row is the same button kind with a glyph slot",rows.length===4&&rows.every((row)=>row.querySelector(".tchat-room-glyph")&&row.querySelector(".tchat-room-name")))
check("rows: direct rows carry a presence dot, rooms a hash",rows[3].querySelector(".tchat-room-glyph .tchat-dot.tchat-presence-online")&&rows[0].querySelector(".tchat-room-glyph").textContent==="#")
check("rows: unread badges",rows[0].querySelector(".tchat-count").textContent==="3"&&rows[3].querySelector(".tchat-count").textContent==="1"&&!rows[1].querySelector(".tchat-count"))
check("rows: hostile room names stay text",rows[1].querySelector(".tchat-room-name").textContent==="CTF "+HOSTILE&&host.querySelectorAll("img").length===0)
const newButton=host.querySelector(".tchat-new")
newButton.click()
const menu=host.querySelector(".tchat-menu")
check("New menu: Room, Direct message, Pair a device",!!menu&&JSON.stringify(texts(menu,".tchat-menu-item"))===JSON.stringify(["Room","Direct message","Pair a device"])&&newButton.getAttribute("aria-expanded")==="true"&&menu.classList.contains("tchat-menu-down"))
menu.dispatchEvent(dom.makeEvent("keydown",{key:"Escape"}))
check("New menu: Escape closes it and gives focus back",!host.querySelector(".tchat-menu")&&doc.activeElement===newButton&&newButton.getAttribute("aria-expanded")==="false")
newButton.click()
buttonNamed(host.querySelector(".tchat-menu"),"Pair a device").click()
check("New menu: Pair a device opens pairing and closes the menu",pairings.length===2&&!host.querySelector(".tchat-menu"))
check("find: filters project, ad hoc and direct rooms by name",R.matchRooms(state.rooms,"acme").map((room)=>room.uid).join()==="rm_acme"&&R.matchRooms(state.rooms,"LEE").map((room)=>room.uid).join()==="dm_lee"&&R.matchRooms(state.rooms,"").length===4&&R.matchRooms(state.rooms,"zzz").length===0)
let found=R.openFind({query:"ctf"})
let card=lastCard()
check("find dialog: titled and lists matches",card.options.title==="Find or create a room"&&card.options.body.querySelectorAll(".tchat-room").length===1&&/1 match/.test(card.options.body.textContent))
const input=card.options.body.querySelector("input")
input.value="re"
input.dispatchEvent(dom.makeEvent("input"))
check("find dialog: typing filters again",card.options.body.querySelectorAll(".tchat-room").length===1&&card.options.body.querySelector(".tchat-room").dataset.room==="rm_web")
card.options.body.querySelector(".tchat-room").click()
check("find dialog: clicking a match opens it",(await found).uid==="rm_web"&&!card.open)
found=R.openFind({})
card=lastCard()
const findInput=card.options.body.querySelector("input")
findInput.value="Night ops"
findInput.dispatchEvent(dom.makeEvent("input"))
check("find dialog: no match says so and offers to create it",/No room matches Night ops/.test(card.options.body.textContent)&&card.options.body.querySelector(".tchat-find-create").textContent==="Create new room \"Night ops\"")
card.options.body.querySelector(".tchat-find-create").click()
await tick()
const create=lastCard()
check("find dialog: Create new room opens the form prefilled with the typed name",create!==card&&create.options.title==="New room"&&create.options.body.querySelector("input").value==="Night ops")
const checks=create.options.body.querySelectorAll(".tchat-peer-check")
check("create: every active paired device is a choice, revoked and own device are not",checks.length===3&&texts(create.options.body,".tchat-peer-name").join("|")==="Lee laptop|Sam "+HOSTILE+"|Kim desktop")
check("create: each choice shows a checkbox, a short fingerprint and the online state",checks.every((row)=>row.querySelector("input").type==="checkbox"&&row.querySelector(".tchat-dot"))&&texts(create.options.body,".tchat-peer-fp").join("|")==="c081 9e44 1a2f 0d6b|77aa 0b13 cdcd cdcd|5e5e 1234 efef efef"&&texts(create.options.body,".tchat-peer-state").join("|")==="Online|Offline|Offline")
check("create: offline devices can be picked and the form says when they get the room",!checks[2].querySelector("input").disabled&&/Offline devices get the room when they are back online/.test(create.options.body.textContent))
checks[0].querySelector("input").checked=true
checks[0].querySelector("input").dispatchEvent(dom.makeEvent("change"))
checks[2].querySelector("input").checked=true
checks[2].querySelector("input").dispatchEvent(dom.makeEvent("change"))
calls.length=0
create.action("create")
await tick();await tick()
const made=calls.find((entry)=>entry[0]==="teamchat.room_create")
check("create: sends the picked devices, online and offline",made&&JSON.stringify(made[1])===JSON.stringify(["adhoc","Night ops","",[LEE,KIM]]))
check("find dialog: resolves with the new room",(await found).uid==="rm_new")
peersNow=[]
state.peers=[]
const lonely=R.openCreate({})
const lonelyCard=lastCard()
await tick()
check("create, nothing paired: says so with a Pair a device button",/No paired devices yet/.test(lonelyCard.options.body.textContent)&&!!buttonNamed(lonelyCard.options.body,"Pair a device"))
buttonNamed(lonelyCard.options.body,"Pair a device").click()
check("create, nothing paired: the button opens pairing on top of the form",pairings.length===3&&lonelyCard.open)
peersNow=peerList
pairings[2].onClose()
await tick();await tick()
check("create: the list fills in once a device is paired",lonelyCard.options.body.querySelectorAll(".tchat-peer-check").length===3)
lonelyCard.close("action")
await lonely
peersNow=[]
state.peers=[]
const direct=R.openDirect()
const directCard=lastCard()
check("direct, nothing paired: says so and Pair a device comes first as the primary action",/No device is paired yet/.test(directCard.options.body.textContent)&&directCard.options.body.querySelector(".tchat-button").textContent==="Pair a device"&&directCard.options.body.querySelector(".tchat-button").classList.contains("tchat-primary"))
directCard.options.body.querySelector(".tchat-button").click()
check("direct: Pair a device opens the pairing flow",pairings.length===4)
peersNow=peerList
pairings[3].onClose()
await tick();await tick()
const directButtons=directCard.options.body.querySelectorAll(".tchat-peer-button")
check("direct: after pairing the devices are listed with Pair a device still offered",directButtons.length===3&&!!buttonNamed(directCard.options.body,"Pair a device")&&/Message Lee laptop, Online/.test(directButtons[0].getAttribute("aria-label")))
directButtons[0].click()
await tick();await tick()
check("direct: picking a device opens the direct message",(await direct).uid==="dm_"+LEE)
state.peers=peerList
const targets=R.inviteTargets(state.rooms,LEE)
check("invite: only rooms you own where the peer is not a member",targets.map((item)=>item.room.uid).join()==="rm_acme,rm_web"&&targets.every((item)=>!item.full),targets.map((item)=>item.room.uid))
const crowd=[{device_id:ME}].concat(Array.from({length:31},(_,index)=>({device_id:"tc_"+index})))
check("invite: a room at the member limit is marked full",R.inviteTargets([{uid:"rm_big",kind:"adhoc",name:"Big",is_owner:true,members:crowd}],LEE)[0].full===true&&R.MEMBERS_MAX===32)
calls.length=0
const invite=R.openInvite(state.rooms[3])
const inviteCard=lastCard()
const inviteRows=inviteCard.options.body.querySelectorAll(".tchat-room")
check("invite dialog: lists the owned rooms and a New room with the peer",inviteRows.length===2&&!!buttonNamed(inviteCard.options.body,"New room with Lee")&&inviteCard.options.subtitle==="Lee")
check("invite dialog: never offers rooms you do not own",!inviteRows.some((row)=>row.dataset.room==="rm_ctf"))
inviteRows.find((row)=>row.dataset.room==="rm_web").click()
await tick();await tick()
const added=calls.find((entry)=>entry[0]==="teamchat.room_members")
check("invite: uses the owner signed member change of room settings",added&&JSON.stringify(added[1])===JSON.stringify(["rm_web",[LEE],[]]))
check("invite: resolves when the peer was added",(await invite).uid==="rm_web"&&!inviteCard.open)
const fresh=R.openInvite(state.rooms[3])
const freshCard=lastCard()
buttonNamed(freshCard.options.body,"New room with Lee").click()
await tick()
const withPeer=lastCard()
check("invite: New room with the peer opens the form with the peer picked",withPeer.options.title==="New room"&&withPeer.options.body.querySelectorAll(".tchat-peer-check input").filter((box)=>box.checked).map((box)=>box.value).join()===LEE)
withPeer.close("action")
await fresh
state.peers=peerList.map((peer)=>peer.device_id===LEE?Object.assign({},peer,{state:"revoked"}):peer)
R.openInvite(state.rooms[3])
check("invite: a revoked peer cannot be added",/not a paired device any more/.test(lastCard().options.body.textContent)&&lastCard().options.body.querySelectorAll(".tchat-room").length===0)
lastCard().close("action")
state.peers=peerList
const view=doc.createElement("div")
doc.body.append(view)
bridge.messages=()=>[]
bridge.mark_read=()=>true
const mounted=LoyaTeamChatMessages.mount(view,{room:"dm_lee"})
await tick()
const inviteButton=view.querySelector(".tchat-invite")
check("direct chat header: Invite to a room is shown",!!inviteButton&&!inviteButton.classList.contains("hidden")&&inviteButton.getAttribute("aria-label")==="Invite Lee to a room")
inviteButton.click()
check("direct chat header: the button opens the invite dialog",lastCard().options.title==="Invite to a room")
lastCard().close("action")
mounted.setRoom("rm_acme")
LoyaTeamChat.emit("rooms",state.rooms)
check("room header: no invite button outside direct chats",view.querySelector(".tchat-invite").classList.contains("hidden"))
mounted.destroy()
list.destroy()
check("nothing ever written through innerHTML",dom.htmlWrites.length===0)
const drawer=fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-drawer.js"),"utf8")
check("drawer: opening focuses the first room, the welcome button or the find field",drawer.indexOf('".tchat-room,.tchat-rooms-welcome .tchat-button,.tchat-find"')>=0)
console.log((failed?"FAIL":"PASS")+" team_chat_rooms: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_rooms: "+(error&&error.stack||error));process.exit(1)})
