const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
const toasts=[]
const rows=[
{id:1,uid:"m1",room_uid:"r1",sender_device:"tc_a",own:true,kind:"text",body:"old one",sent_at:"2026-12-03T10:42:00Z",state:"delivered",receipts:{total:1,delivered:1,read:1}},
{id:2,uid:"m2",room_uid:"r1",sender_device:"tc_a",own:true,kind:"text",body:"waiting",sent_at:"2026-12-03T10:43:00Z",state:"queued",receipts:{total:1,delivered:0,read:0}},
{id:3,uid:"m3",room_uid:"r1",sender_device:"tc_a",own:true,kind:"text",body:"to the group",sent_at:"2026-12-03T10:44:00Z",state:"sent",receipts:{total:2,delivered:0,read:0}}]
let nextId=9
const bridge={
status:()=>({enabled:false,listening:false}),
messages:()=>rows.map((row)=>Object.assign({},row)),
send:(room,text)=>{nextId+=1;return {id:nextId,uid:"m"+nextId,room_uid:room,own:true,kind:"text",body:text,state:"queued",sent_at:"2026-12-03T10:50:00Z",receipts:{total:1,delivered:0,read:0}}},
mark_read:()=>true
}
global.bridgeResolve=(name)=>{const key=name.split(".").pop();return name.indexOf("teamchat.")===0&&bridge[key]?{fn:bridge[key]}:null}
global.bridgeCall=(name,args)=>{calls.push([name,args]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing "+name))}
global.showToast=(text,type)=>toasts.push([text,type])
const opened=[]
global.openSettingsTab=(tab)=>{opened.push(tab);return true}
const cards=[]
global.LoyaProfileCard={open(options){const card={options,open:true,root:doc.createElement("div"),close(reason){if(!card.open)return;card.open=false;if(typeof options.onClose==="function")options.onClose(reason||"api")},setBusy(){},setStatus(){},setTitle(){},setSubtitle(){},setActions(){},isOpen(){return card.open},action(id){const handled=typeof options.onAction==="function"?options.onAction(id,card):undefined;if(id==="cancel"&&handled!==false)card.close("action")}};cards.push(card);return card}}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
const {LoyaTeamChatMessages}=require(path.join(ROOT,"UI","js","components","team-chat-messages.js"))
const {LoyaTeamChatPairing}=require(path.join(ROOT,"UI","js","components","team-chat-pairing.js"))
const {LoyaTeamChatRooms}=require(path.join(ROOT,"UI","js","components","team-chat-rooms.js"))
const fs=require("fs")
global.LoyaTeamChat=LoyaTeamChat
global.LoyaTeamChatPairing=LoyaTeamChatPairing
global.LoyaTeamChatRooms=LoyaTeamChatRooms
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
;(async()=>{
const later=LoyaTeamChatMessages.laterState
check("a state never goes back",later("sent","queued")==="sent"&&later("delivered","sent")==="delivered"&&later("delivered","failed")==="delivered")
check("a state moves forward",later("queued","sent")==="sent"&&later("sent","delivered")==="delivered"&&later("sent","failed")==="failed"&&later("failed","delivered")==="delivered")
check("unknown states change nothing",later("sent","")==="sent"&&later("sent","bogus")==="sent"&&later("","queued")==="queued"&&later("local","sent")==="sent")
const shown=LoyaTeamChatMessages.shownState
check("read needs every receipt",shown({own:true,state:"delivered",receipts:{total:2,delivered:2,read:1}})==="delivered"&&shown({own:true,state:"delivered",receipts:{total:2,delivered:2,read:2}})==="read")
check("read never hides a failure or shows on a foreign row",shown({own:true,state:"failed",receipts:{total:1,delivered:0,read:1}})==="failed"&&shown({own:false,state:"received",receipts:{total:1,delivered:1,read:1}})==="received"&&shown({own:true,state:"sent",receipts:{total:0,delivered:0,read:0}})==="sent")
LoyaTeamChat.state.rooms=[{uid:"r1",kind:"adhoc",name:"Recon",members:[{device_id:"tc_a",label:"Me"},{device_id:"tc_b",label:"Sam"}]}]
const host=doc.createElement("div")
doc.body.append(host)
const view=LoyaTeamChatMessages.mount(host,{room:"r1"})
await tick();await tick()
const chip=(uid)=>{const node=host.querySelectorAll(".tchat-msg").find((entry)=>entry.dataset.uid===uid);return node?node.querySelector(".tchat-msg-state"):null}
check("loaded states are shown",chip("m1").textContent==="Read"&&chip("m1").className==="tchat-msg-state tchat-state-read"&&chip("m2").textContent==="Queued"&&chip("m3").textContent==="Sent")
LoyaTeamChat.handleEvent({type:"message_state",room:"r1",uid:"m2",state:"sent"})
check("sent arrives live with the room named",chip("m2").textContent==="Sent"&&chip("m2").className==="tchat-msg-state tchat-state-sent")
const input=host.querySelector("textarea")
input.value="fresh"
input.dispatchEvent(dom.makeEvent("input"))
host.querySelector("form.tchat-composer").dispatchEvent(dom.makeEvent("submit"))
await tick();await tick()
check("a new message starts queued",chip("m10")&&chip("m10").textContent==="Queued")
LoyaTeamChat.handleEvent({type:"message_state",uid:"m10",state:"sent"})
check("sent arrives live even without a room on the event",chip("m10").textContent==="Sent")
LoyaTeamChat.handleEvent({type:"message",room:"r1",uid:"m10",own:true,message:{id:10,uid:"m10",room_uid:"r1",own:true,kind:"text",body:"fresh",state:"queued",sent_at:"2026-12-03T10:50:00Z",receipts:{total:1,delivered:0,read:0}}})
check("an older copy of the message does not put it back to queued",chip("m10").textContent==="Sent"&&host.querySelectorAll(".tchat-msg").length===4)
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",uid:"m10",device:"tc_b",state:"delivered",receipts:{total:1,delivered:1,read:0}})
check("delivery receipt arrives live",chip("m10").textContent==="Delivered"&&chip("m10").className==="tchat-msg-state tchat-state-delivered")
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",device:"tc_b",read_up_to:10,read:[{uid:"m10",receipts:{total:1,delivered:1,read:1}}]})
check("read receipt arrives live",chip("m10").textContent==="Read"&&chip("m10").className==="tchat-msg-state tchat-state-read")
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",uid:"m3",device:"tc_b",state:"sent",receipts:{total:2,delivered:1,read:0}})
check("a group message stays sent until everyone has it",chip("m3").textContent==="Sent")
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",uid:"m3",device:"tc_c",state:"delivered",receipts:{total:2,delivered:2,read:0}})
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",device:"tc_b",read_up_to:3,read:[{uid:"m3",receipts:{total:2,delivered:2,read:1}}]})
check("a group message is read only when everyone read it",chip("m3").textContent==="Delivered")
LoyaTeamChat.handleEvent({type:"receipt",room:"r1",device:"tc_c",read_up_to:3,read:[{uid:"m3",receipts:{total:2,delivered:2,read:2}}]})
check("then it shows read",chip("m3").textContent==="Read")
LoyaTeamChat.handleEvent({type:"message_state",room:"other",uid:"m2",state:"failed"})
LoyaTeamChat.handleEvent({type:"receipt",room:"other",uid:"m2",state:"delivered"})
check("events of another room are ignored",chip("m2").textContent==="Sent")
LoyaTeamChat.handleEvent({type:"message_state",room:"r1",uid:"m2",state:"failed"})
check("a failure arrives live",chip("m2").textContent==="Not delivered"&&chip("m2").className==="tchat-msg-state tchat-state-failed")
LoyaTeamChat.handleEvent({type:"message_state",room:"r1",uid:"m20",state:"sent"})
LoyaTeamChat.handleEvent({type:"message",room:"r1",uid:"m20",own:true,message:{id:20,uid:"m20",room_uid:"r1",own:true,kind:"text",body:"raced",state:"queued",sent_at:"2026-12-03T10:55:00Z"}})
check("a state that arrives before its message is kept for it",chip("m20")&&chip("m20").textContent==="Sent")
view.destroy()
check("the off text is the one Settings uses",LoyaTeamChatPairing.OFF_TEXT==="Turn Team chat on first."&&fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-settings.js"),"utf8").indexOf('chat.say("'+LoyaTeamChatPairing.OFF_TEXT+'"')>=0)
LoyaTeamChat.state.status=null
LoyaTeamChat.state.enabled=false
const before=cards.length
check("with the state unknown pairing asks first",LoyaTeamChatRooms.openPairing()===null&&cards.length===before)
await tick();await tick()
check("pairing with chat off opens a notice",cards.length===before+1&&calls.some((call)=>call[0]==="teamchat.status"))
const notice=cards[cards.length-1]
check("the notice says to turn Team chat on first",notice.options.title==="Pair a device"&&notice.options.body.querySelector(".tchat-text-block").textContent==="Turn Team chat on first.")
check("the notice offers the Team chat settings",notice.options.actions.map((action)=>action.id+":"+action.label).join(",")==="cancel:Close,settings:Open Team chat settings")
check("no pairing call is made while chat is off",!calls.some((call)=>/pair_/.test(call[0])))
notice.action("settings")
check("the settings button closes the notice and opens the Team chat tab",!notice.open&&opened.length===1&&opened[0]===LoyaTeamChat.SETTINGS_TAB)
const direct=LoyaTeamChatPairing.open()
check("a second try with chat known off shows the notice at once",direct&&direct.open&&cards.length===before+2)
direct.action("cancel")
check("close only closes",!direct.open&&opened.length===1)
const keep=global.LoyaProfileCard
delete global.LoyaProfileCard
toasts.length=0
check("without the card the message is a toast",LoyaTeamChatPairing.open()===null&&toasts.length===1&&toasts[0][0]==="Turn Team chat on first.")
global.LoyaProfileCard=keep
LoyaTeamChat.state.status={enabled:true}
LoyaTeamChat.state.enabled=true
const real=LoyaTeamChatPairing.open()
check("with chat on the pairing dialog opens",real&&real.options.closeOnBackdrop===false&&real.options.actions.length===1&&real.options.body.querySelectorAll(".tchat-pair-choice").length===2)
real.close()
LoyaTeamChat.state.enabled=false
console.log((failed?"FAIL":"PASS")+" team_chat_live_state: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})()
