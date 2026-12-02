const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
dom.install()
global.setTimeout=()=>0
global.clearTimeout=()=>{}
const calls=[]
const answers={}
const bridge={
share_preview:(uid)=>{const list=answers[uid]||[];return list.length>1?list.shift():list[0]},
share_offer:()=>({uid:"s9",label:"2 profiles",secrets_left_out:"Not every member allowed Loot and secrets here."})
}
global.bridgeResolve=(name)=>{const key=name.split(".").pop();return name.indexOf("teamchat.")===0&&bridge[key]?{fn:bridge[key]}:null}
global.bridgeCall=(name,args)=>{calls.push([name,args||[]]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing "+name))}
global.showToast=()=>{}
const cards=[]
global.LoyaProfileCard={open:(settings)=>{
let open=true
const actions={}
;(settings.actions||[]).forEach((action)=>{actions[action.id]=Object.assign({},action)})
const card={settings,body:settings.body,actions,status:"",isOpen:()=>open,setAction:(id,patch)=>{actions[id]=Object.assign(actions[id]||{},patch)},setBusy(){},setStatus(text){card.status=text},close:(reason)=>{if(!open)return;open=false;if(typeof settings.onClose==="function")settings.onClose(reason)}}
cards.push(card)
return card
}}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const {LoyaTeamChatShare}=require(path.join(ROOT,"UI","js","components","team-chat-share.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const flush=async()=>{for(let i=0;i<8;i++)await new Promise((resolve)=>setImmediate(resolve))}
const previews=(uid)=>calls.filter((call)=>call[0]==="teamchat.share_preview"&&call[1][0]===uid).length
;(async()=>{
check("requested with no plan means wait",LoyaTeamChatShare.previewWaiting({state:"requested",plan:null})&&!LoyaTeamChatShare.previewWaiting({state:"ready",plan:{}})&&!LoyaTeamChatShare.previewWaiting(null))
answers.s1=[{state:"requested",plan:null,kind:"findings"},{state:"ready",kind:"findings",plan:{count:3},sender_label:"Lee"}]
const states=[]
const card=LoyaTeamChatShare.openPreview({uid:"s1",kind:"findings",label:"3 findings"},{sender_label:"Lee"},(patch)=>states.push(patch.state))
await flush()
check("first preview asks for the data",previews("s1")===1&&states.join(",")==="requested")
check("import stays off while the data travels",card.actions.import.disabled===true&&/Getting the data/.test(card.body.textContent))
check("polling runs fast while waiting",LoyaTeamChat.state.active.has("share-preview:s1"))
LoyaTeamChat.handleEvent({type:"share_state",uid:"other",state:"ready"})
await flush()
check("another share's event is ignored",previews("s1")===1)
LoyaTeamChat.handleEvent({type:"share_state",uid:"s1",state:"ready"})
await flush()
check("ready event asks for the preview again",previews("s1")===2)
check("the plan is shown and import turns on",card.actions.import.disabled===false&&/3 findings for the library/.test(card.body.textContent)&&states.join(",")==="requested,previewed")
check("fast polling stops once the plan is in",!LoyaTeamChat.state.active.has("share-preview:s1"))
LoyaTeamChat.handleEvent({type:"share_state",uid:"s1",state:"ready"})
await flush()
check("no more preview calls after the plan",previews("s1")===2)
answers.s2=[{state:"requested",plan:null,kind:"notes"}]
const failedStates=[]
const failedCard=LoyaTeamChatShare.openPreview({uid:"s2",kind:"notes"},{},(patch)=>failedStates.push(patch.state))
await flush()
LoyaTeamChat.handleEvent({type:"share_state",uid:"s2",state:"failed"})
await flush()
check("a failed transfer says so",/did not arrive complete/.test(failedCard.body.textContent)&&failedStates.join(",")==="requested,failed"&&failedCard.actions.import.disabled===true)
check("fast polling stops after a failure",!LoyaTeamChat.state.active.has("share-preview:s2"))
answers.s3=[{state:"requested",plan:null,kind:"notes"}]
const closedCard=LoyaTeamChatShare.openPreview({uid:"s3",kind:"notes"},{},()=>null)
await flush()
closedCard.close("cancel")
check("closing the dialog stops waiting",!LoyaTeamChat.state.active.has("share-preview:s3"))
LoyaTeamChat.handleEvent({type:"share_state",uid:"s3",state:"ready"})
await flush()
check("no preview call after the dialog closed",previews("s3")===1)
answers.s4=[{state:"requested",plan:null,kind:"notes"}]
const stuckCard=LoyaTeamChatShare.openPreview({uid:"s4",kind:"notes"},{},()=>null)
await flush()
LoyaTeamChat.handleEvent({type:"share_state",uid:"s4",state:"ready"})
await flush()
check("still no data after ready gives a clear message, no loop",previews("s4")===2&&/did not arrive/.test(stuckCard.body.textContent))
console.log((failed?"FAIL":"PASS")+" team_chat_share_preview: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_share_preview: "+(error&&error.stack||error));process.exit(1)})
