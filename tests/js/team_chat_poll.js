const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const timers=[]
global.setTimeout=(run,wait)=>{const timer={run,wait,done:false};timers.push(timer);return timer}
global.clearTimeout=(timer)=>{if(timer)timer.done=true}
global.setInterval=()=>0
const calls=[]
const toasts=[]
let status={enabled:false}
let pollResults=[]
const bridge={
status:()=>status,
poll:(cursor)=>pollResults.shift()||{cursor:"",events:[]},
rooms:()=>[{uid:"r1",kind:"project",name:"ACME"},{uid:"r2",kind:"adhoc",name:"Quiet",muted:true}],
peers:()=>[{device_id:"tc_b",label:"Sam"}],
identity:()=>({device_id:"tc_a",label:"Me"}),
settings_get:()=>({notify_text:false}),
panic:()=>({sessions_closed:2}),
room:(uid)=>({uid,kind:"adhoc",name:"New "+uid}),
activity:()=>({state:"online"}),
presence_set:(value)=>({state:value})
}
global.bridgeResolve=(name)=>{const key=name.split(".").pop();return name.indexOf("teamchat.")===0&&bridge[key]?{fn:bridge[key]}:null}
global.bridgeCall=(name,args)=>{calls.push([name,args||[]]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing"))}
global.showToast=(text,type,place,options)=>toasts.push({text,options})
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const flush=async()=>{for(let i=0;i<8;i++)await new Promise((resolve)=>setImmediate(resolve))}
const pending=()=>timers.filter((timer)=>!timer.done)
const runNext=async()=>{const timer=pending()[0];if(!timer)return null;timer.done=true;timer.run();await flush();return timer}
const pollCalls=()=>calls.filter((call)=>call[0]==="teamchat.poll")
;(async()=>{
check("poll delay: off means no polling",LoyaTeamChat.pollDelay(false,3)===0)
check("poll delay: 5 s for the badge",LoyaTeamChat.pollDelay(true,0)===5000)
check("poll delay: 1 s while a view is open",LoyaTeamChat.pollDelay(true,1)===1000)
check("cursor kept when the answer has none",LoyaTeamChat.nextCursor("7",{})==="7"&&LoyaTeamChat.nextCursor("7",{cursor:""})==="7"&&LoyaTeamChat.nextCursor("7",null)==="7")
check("cursor moves on",LoyaTeamChat.nextCursor("7",{cursor:"9"})==="9"&&LoyaTeamChat.nextCursor("",{cursor:0})===0)
LoyaTeamChat.start()
await flush()
check("status read at start",calls.some((call)=>call[0]==="teamchat.status"))
check("no polling while the feature is off",pending().length===0&&pollCalls().length===0)
status={enabled:true,listening:true}
await LoyaTeamChat.refresh()
await flush()
check("switching on loads rooms, peers, identity and settings",["rooms","peers","identity","settings_get"].every((name)=>calls.some((call)=>call[0]==="teamchat."+name)))
check("first poll right away",pending().length===1&&pending()[0].wait===0)
pollResults.push({cursor:"5",events:[{type:"message",room:"r1",message:{id:1,uid:"m1",room_uid:"r1",sender_device:"tc_b",sender_label:"Sam",body:"secret plan"}}],unread:{r1:1,r2:4},presence:{tc_b:"online"}})
await runNext()
check("poll sends the empty cursor first",pollCalls()[0][1][0]==="")
check("unread and presence stored",LoyaTeamChat.state.unread.r1===1&&LoyaTeamChat.state.presence.tc_b==="online")
check("total skips muted rooms",LoyaTeamChat.totalUnread(LoyaTeamChat.state.rooms,LoyaTeamChat.state.unread)===1)
check("a new message makes an in app toast",toasts.length===1&&toasts[0].text==="New message from Sam in ACME.")
check("message text stays out of alerts by default",toasts[0].text.indexOf("secret plan")<0)
check("toast offers to open the room",toasts[0].options&&toasts[0].options.action&&toasts[0].options.action.label==="Open")
check("next poll in 5 s without a view",pending().length===1&&pending()[0].wait===5000)
LoyaTeamChat.setActive("drawer",true)
check("opening a view polls at once",pending().length===1&&pending()[0].wait===0)
pollResults.push({cursor:"6",events:[]})
await runNext()
check("cursor sent back",pollCalls()[1][1][0]==="5")
check("poll tells the service whether the window has focus",typeof pollCalls()[1][1][1]==="boolean")
check("1 s while a view is open",pending()[0].wait===1000)
LoyaTeamChat.setActive("drawer",false)
LoyaTeamChat.setViewing("r1",true)
pollResults.push({cursor:"7",events:[{type:"message",room:"r1",message:{uid:"m2",room_uid:"r1",sender_device:"tc_b",body:"x"}},{type:"message",room:"r2",message:{uid:"m3",room_uid:"r2",sender_device:"tc_b",body:"x"}},{type:"message",room:"r3",message:{uid:"m4",room_uid:"r3",own:true,body:"x"}}]})
await runNext()
check("no toast for the room on screen, muted rooms or own messages",toasts.length===1)
LoyaTeamChat.setViewing("r1",false)
LoyaTeamChat.state.settings={notify_text:true}
check("text in alerts only when switched on",LoyaTeamChat.noticeText({type:"message",message:{sender_label:"Sam",body:"hello\nthere"}},{uid:"r1",kind:"project",name:"ACME"},{notify_text:true})==="New message from Sam in ACME: hello there")
check("long text cut",LoyaTeamChat.noticeText({type:"message",message:{sender_label:"Sam",body:"y".repeat(400)}},null,{notify_text:true}).length<170)
check("share notice names no data",LoyaTeamChat.noticeText({type:"share_offer",share:{sender_label:"Lee",label:"2 profiles"}},{kind:"direct"},{})==="Lee shared 2 profiles.")
const seen=[]
const off=LoyaTeamChat.on("file_progress",(event)=>seen.push(event.uid))
LoyaTeamChat.handleEvent({type:"file_progress",uid:"f1"})
off()
LoyaTeamChat.handleEvent({type:"file_progress",uid:"f2"})
check("events reach listeners until they leave",seen.join(",")==="f1")
LoyaTeamChat.handleEvent(null)
LoyaTeamChat.handleEvent({nothing:true})
check("junk events ignored",true)
const own=[]
LoyaTeamChat.on("own-presence",(value)=>own.push(value))
const roomsBefore=calls.filter((call)=>call[0]==="teamchat.rooms").length
pollResults.push({cursor:"8",events:[{type:"room",room:"r9",action:"created"}],own_presence:"away"})
await runNext()
check("a room event loads only that room",calls.some((call)=>call[0]==="teamchat.room"&&call[1][0]==="r9")&&!!LoyaTeamChat.roomByUid("r9")&&calls.filter((call)=>call[0]==="teamchat.rooms").length===roomsBefore)
check("own presence comes from the service",LoyaTeamChat.state.ownPresence==="away"&&own.join(",")==="away")
check("activity is due when the service set away on its own",LoyaTeamChat.activityDue(Date.now()))
;(doc.listeners.keydown||[]).forEach((handler)=>handler(dom.makeEvent("keydown",{key:"a"})))
await flush()
check("input reports activity and the service brings presence back",calls.filter((call)=>call[0]==="teamchat.activity").length===1&&LoyaTeamChat.state.ownPresence==="online")
;(doc.listeners.keydown||[]).forEach((handler)=>handler(dom.makeEvent("keydown",{key:"b"})))
await flush()
check("activity is sent at most every 30 s",calls.filter((call)=>call[0]==="teamchat.activity").length===1&&!LoyaTeamChat.activityDue(Date.now()))
pollResults.push({cursor:"8",reset:true,events:[]})
await runNext()
check("a reset reloads the rooms",calls.filter((call)=>call[0]==="teamchat.rooms").length===roomsBefore+1)
await LoyaTeamChat.setPresence("busy")
check("manual presence goes through presence_set",calls.some((call)=>call[0]==="teamchat.presence_set"&&call[1][0]==="busy")&&LoyaTeamChat.state.ownPresence==="busy")
const lock=doc.createElement("div")
lock.id="lockOverlay"
doc.body.append(lock)
const before=pollCalls().length
await runNext()
check("no poll while the app is locked",pollCalls().length===before&&pending().length===1)
const statusCalls=()=>calls.filter((call)=>call[0]==="teamchat.status").length
const roomCalls=()=>calls.filter((call)=>call[0]==="teamchat.rooms").length
const lockedStatus=statusCalls(),lockedRooms=roomCalls()
await LoyaTeamChat.refresh()
await LoyaTeamChat.refreshRooms()
await flush()
check("while the UI is locked no status, rooms or history is read",statusCalls()===lockedStatus&&roomCalls()===lockedRooms)
lock.remove()
;(doc.listeners["loya:page-shown"]||[]).forEach((handler)=>handler(dom.makeEvent("loya:page-shown",{detail:{page:"dashboard"}})))
await flush()
check("unlocking reads the status and the rooms again",statusCalls()===lockedStatus+1&&roomCalls()>lockedRooms)
let disabled=0
LoyaTeamChat.on("disabled",()=>disabled++)
pollResults.push({cursor:"10",events:[{type:"status",status:{enabled:false}}]})
await runNext()
check("status event switching off stops polling",LoyaTeamChat.state.enabled===false&&pending().length===0&&disabled===1)
check("unread cleared when off",LoyaTeamChat.totalUnread([],LoyaTeamChat.state.unread)===0)
status={enabled:true,listening:true}
await LoyaTeamChat.refresh()
await flush()
check("on again polls again",pending().length===1)
check("panic key is Ctrl+Shift+F12 only",LoyaTeamChat.isPanicKey({ctrlKey:true,shiftKey:true,key:"F12"})&&!LoyaTeamChat.isPanicKey({ctrlKey:true,key:"F12"})&&!LoyaTeamChat.isPanicKey({ctrlKey:true,shiftKey:true,altKey:true,key:"F12"})&&!LoyaTeamChat.isPanicKey({shiftKey:true,key:"F12"}))
const keyHandlers=doc.listeners.keydown||[]
const event=dom.makeEvent("keydown",{ctrlKey:true,shiftKey:true,key:"F12"})
keyHandlers.forEach((handler)=>handler(event))
await flush()
check("panic key calls panic with no options first",calls.some((call)=>call[0]==="teamchat.panic"&&JSON.stringify(call[1])==="[{}]")&&event.defaultPrevented)
check("panic switches off and stops polling",LoyaTeamChat.state.enabled===false&&pending().length===0)
check("panic confirmed to the operator",toasts.some((toast)=>/Team chat stopped/.test(toast.text)))
console.log((failed?"FAIL":"PASS")+" team_chat_poll: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_poll: "+(error&&error.stack||error));process.exit(1)})
