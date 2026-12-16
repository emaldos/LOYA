const LoyaTeamChatPairing=(()=>{
const STATE_POLL_MS=1000
const OFF_TEXT="Turn Team chat on first."
const FINAL=["paired","mismatch","failed","timeout","cancelled"]
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function phaseOf(pairState){
const value=String((pairState&&pairState.state)||"waiting")
if(value==="compare"||value==="confirm"||value==="sas")return "compare"
if(value==="confirmed"||value==="waiting_peer")return "confirmed"
if(value==="paired"||value==="done")return "paired"
if(value==="mismatch"||value==="differ"||value==="aborted")return "mismatch"
if(value==="timeout"||value==="expired")return "timeout"
if(value==="cancelled"||value==="canceled")return "cancelled"
if(value==="failed"||value==="error")return "failed"
if(value==="connecting")return "connecting"
return "waiting"
}
function pairingView(pairState){
const phase=phaseOf(pairState)
const peer=(pairState&&pairState.peer_label)||"The other device"
const reason=pairState&&pairState.reason?String(pairState.reason):""
const views={
waiting:{title:"Pair a device",message:"Waiting for the other device...",code:false,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}]},
connecting:{title:"Pair a device",message:"Connecting to the other device...",code:false,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}]},
compare:{title:"Compare the codes",message:peer+" wants to pair. Compare this code with the other screen:",code:true,actions:[{id:"differ",label:"Codes differ",kind:"danger"},{id:"match",label:"Codes match",kind:"primary"}]},
confirmed:{title:"Compare the codes",message:"You confirmed. Waiting for the operator of "+peer+" to confirm too...",code:true,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}]},
paired:{title:"Paired",message:"Paired with "+peer+". You can now add this device to rooms.",code:false,actions:[{id:"done",label:"Done",kind:"primary"}]},
mismatch:{title:"Not paired",message:"The codes did not match, so nothing was stored. Someone may be in the middle: check the network before you try again.",code:false,actions:[{id:"retry",label:"Try again",kind:"ghost"},{id:"done",label:"Close",kind:"primary"}]},
timeout:{title:"Not paired",message:"The pairing window closed after 2 minutes. Nothing was stored.",code:false,actions:[{id:"retry",label:"Try again",kind:"ghost"},{id:"done",label:"Close",kind:"primary"}]},
cancelled:{title:"Not paired",message:"Pairing was cancelled. Nothing was stored.",code:false,actions:[{id:"retry",label:"Try again",kind:"ghost"},{id:"done",label:"Close",kind:"primary"}]},
failed:{title:"Not paired",message:"Pairing failed"+(reason?": "+reason:".")+" Nothing was stored.",code:false,actions:[{id:"retry",label:"Try again",kind:"ghost"},{id:"done",label:"Close",kind:"primary"}]}
}
return Object.assign({phase,final:FINAL.indexOf(phase)>=0},views[phase])
}
function fingerprintBlock(chat,label,value,full){
const row=chat.el("div","tchat-fp-row")
row.append(chat.el("span","tchat-fp-label",label))
const text=full?chat.fingerprintGroups(value):chat.shortFingerprint(value)
const code=chat.el("code","tchat-fp"+(full?" tchat-fp-full":""),text||"unknown")
row.append(code)
return row
}
function offNotice(chat){
if(typeof LoyaProfileCard==="undefined"){chat.say(OFF_TEXT,"info");return null}
const body=chat.el("div","tchat-dialog tchat-pairing")
const text=chat.el("p","tchat-text-block",OFF_TEXT)
text.setAttribute("role","status")
body.append(text,chat.el("p","tchat-muted","Pairing needs Team chat running on this device. Switch it on in Settings, Extensions, Team chat, then pair."))
return LoyaProfileCard.open({title:"Pair a device",icon:"shield",size:"md",className:"tchat-card-dialog",body,closeOnBackdrop:true,actions:[{id:"cancel",label:"Close",kind:"ghost"},{id:"settings",label:"Open Team chat settings",kind:"primary"}],onAction:(id,openCard)=>{if(id==="settings"){openCard.close("action");chat.openSettings()}}})
}
function open(options){
const chat=core()
if(!chat)return null
options=options||{}
if(!chat.state.enabled){
if(chat.state.status||options.checked||!chat.bridgeReady())return offNotice(chat)
Promise.resolve(chat.refresh()).then(()=>open(Object.assign({},options,{checked:true})))
return null
}
if(typeof LoyaProfileCard==="undefined")return null
let pairId=""
let mode=""
let timer=null
let tick=null
let last=null
let showFull=false
let sending=false
const body=chat.el("div","tchat-dialog tchat-pairing")
const stopTimers=()=>{if(timer)clearTimeout(timer);if(tick)clearInterval(tick);timer=null;tick=null}
const card=LoyaProfileCard.open({title:"Pair a device",icon:"shield",size:"md",className:"tchat-card-dialog",body,closeOnBackdrop:false,actions:[{id:"cancel",label:"Cancel",kind:"ghost"}],onAction:(id,openCard)=>act(id,openCard),onClose:()=>{stopTimers();abandon();if(typeof options.onClose==="function")options.onClose(last)}})
const abandon=()=>{
if(!pairId||(last&&pairingView(last).final))return
const id=pairId
pairId=""
if(mode==="listen")chat.call("pair_listen_stop",[id]).catch(()=>null)
else chat.call("pair_confirm",[id,false]).catch(()=>null)
}
const act=(id,openCard)=>{
if(id==="cancel"){abandon();openCard.close("action");return false}
if(id==="done"){openCard.close("action");return}
if(id==="retry"){stopTimers();pairId="";last=null;choose();return}
if(id==="match"||id==="differ"){
if(sending)return
sending=true
openCard.setBusy(true)
chat.call("pair_confirm",[pairId,id==="match"]).then(()=>{sending=false;openCard.setBusy(false);poll(0)}).catch((error)=>{sending=false;openCard.setBusy(false);openCard.setStatus(chat.errorText(error,"The answer was not sent."),"error")})
}
}
const ownFingerprint=()=>(last&&last.own_fingerprint)||(chat.state.identity&&chat.state.identity.fingerprint)||""
const choose=()=>{
card.setTitle("Pair a device")
card.setSubtitle("")
card.setStatus("")
card.setActions([{id:"cancel",label:"Cancel",kind:"ghost"}])
body.textContent=""
body.append(chat.el("p","tchat-text-block","Pair two devices once. Both operators then compare an 8 digit code. Do it side by side or over a phone call, never through the chat you are setting up."))
const choices=chat.el("div","tchat-pair-choices")
const wait=chat.button("Wait for a device","tchat-pair-choice",()=>listen(),{icon:"wifi"})
wait.append(chat.el("small","tchat-muted","This device shows an address, the other one types it."))
const connect=chat.button("Connect to a device","tchat-pair-choice",()=>connectForm(),{icon:"network"})
connect.append(chat.el("small","tchat-muted","Type the address shown on the other device."))
choices.append(wait,connect)
body.append(choices)
const identity=chat.state.identity
if(identity){const own=chat.el("div","tchat-fp-box");own.append(fingerprintBlock(chat,"This device",identity.fingerprint,true));body.append(own)}
wait.focus()
}
const listen=()=>{
mode="listen"
body.textContent=""
body.append(chat.el("p","tchat-muted","Opening the pairing port..."))
card.setBusy(true)
chat.call("pair_listen_start").then((started)=>{
card.setBusy(false)
pairId=started&&started.pair_id?String(started.pair_id):""
if(!pairId){body.textContent="";body.append(chat.el("p","tchat-problem","The pairing port could not be opened."));return}
last={state:"waiting",expires_at:started.expires_at}
drawWaiting(started)
poll(STATE_POLL_MS)
}).catch((error)=>{card.setBusy(false);body.textContent="";body.append(chat.el("p","tchat-problem",chat.errorText(error,"The pairing port could not be opened.")))})
}
const drawWaiting=(started)=>{
body.textContent=""
const where=chat.el("p","tchat-text-block")
where.append(chat.el("span","","On the other device, choose Connect to a device and enter: "),chat.el("strong","tchat-address",String(started.address||"")),chat.el("span",""," port "),chat.el("strong","tchat-address",String(started.port||"")))
const copy=chat.button("Copy","tchat-small",()=>{if(navigator.clipboard)navigator.clipboard.writeText(String(started.address||"")+" "+String(started.port||"")).then(()=>chat.say("Copied.","success"),()=>null)},{icon:"copy",label:"Copy the address and port"})
const left=chat.el("p","tchat-muted tchat-countdown")
left.setAttribute("aria-live","off")
const update=()=>{left.textContent="Waiting... "+chat.countdownText(started.expires_at)+" left"}
update()
if(tick)clearInterval(tick)
tick=setInterval(update,1000)
const own=chat.el("div","tchat-fp-box")
own.append(fingerprintBlock(chat,"This device",ownFingerprint(),true))
body.append(where,copy,left,own)
card.setActions(pairingView({state:"waiting"}).actions)
}
const connectForm=()=>{
mode="connect"
body.textContent=""
const form=chat.el("form","tchat-form")
const address=chat.el("input","tchat-input")
address.type="text"
address.autocomplete="off"
address.spellcheck=false
address.placeholder="192.168.56.20"
const port=chat.el("input","tchat-input")
port.type="text"
port.inputMode="numeric"
port.placeholder="47821"
const problem=chat.el("p","tchat-problem hidden")
problem.setAttribute("role","alert")
const found=chat.el("ul","tchat-found")
found.setAttribute("aria-label","Devices that announce pairing")
form.append(chat.field("Address of the other device",address),chat.field("Pairing port",port,"The other device shows it, it is the chat port plus 1."),problem)
const submit=chat.button("Connect","tchat-primary",null,{icon:"network"})
submit.type="submit"
form.append(submit)
body.append(form,chat.el("h4","tchat-subtitle","Seen on this network"),found)
form.addEventListener("submit",(event)=>{
event.preventDefault()
const checked=chat.checkAddress(address.value)
const portChecked=chat.checkPort(port.value,{max:65535})
const message=!checked.ok?checked.message:!portChecked.ok?portChecked.message:""
problem.textContent=message
problem.classList.toggle("hidden",!message)
if(message){(!checked.ok?address:port).focus();return}
card.setBusy(true)
chat.call("pair_connect",[checked.address,portChecked.value]).then((started)=>{
card.setBusy(false)
pairId=started&&started.pair_id?String(started.pair_id):""
if(!pairId){problem.textContent="The other device did not answer.";problem.classList.remove("hidden");return}
last={state:"connecting"}
draw(last)
poll(STATE_POLL_MS)
}).catch((error)=>{card.setBusy(false);problem.textContent=chat.errorText(error,"The other device did not answer.");problem.classList.remove("hidden")})
})
if(chat.has("discovered"))chat.call("discovered").then((items)=>{
const list=(Array.isArray(items)?items:[]).filter((item)=>item&&item.kind==="pairing")
if(!list.length){found.append(chat.el("li","tchat-muted","No device announces pairing. Type the address instead."));return}
list.forEach((item)=>{const row=chat.el("li","tchat-found-row");row.append(chat.el("span","",String(item.label||"Device")),chat.el("code","tchat-fp",String(item.short_fingerprint||"")),chat.el("span","tchat-muted",String(item.address||"")+" port "+String(item.port||"")),chat.button("Use","tchat-small",()=>{address.value=String(item.address||"");port.value=String(item.port||"");submit.focus()},{label:"Use "+String(item.label||"this device")}));found.append(row)})
}).catch(()=>null)
else found.append(chat.el("li","tchat-muted","Discovery is off. Type the address instead."))
card.setActions([{id:"cancel",label:"Cancel",kind:"ghost"}])
address.focus()
}
const draw=(pairState)=>{
const view=pairingView(pairState)
card.setTitle(view.title)
card.setStatus("")
if(view.phase==="waiting"&&mode==="listen"&&body.querySelector(".tchat-countdown"))return
body.textContent=""
const message=chat.el("p","tchat-text-block",view.message)
body.append(message)
if(view.code){
if(tick){clearInterval(tick);tick=null}
const code=chat.el("div","tchat-sas",chat.sasText(pairState.sas))
code.setAttribute("role","img")
code.setAttribute("aria-label","Code "+chat.sasSpoken(pairState.sas))
code.tabIndex=-1
const prints=chat.el("div","tchat-fp-box")
prints.append(fingerprintBlock(chat,"This device",ownFingerprint(),showFull),fingerprintBlock(chat,"Other device",pairState.peer_fingerprint,showFull))
const toggle=chat.button(showFull?"Show short fingerprints":"Show full fingerprints","tchat-small",()=>{showFull=!showFull;draw(last)})
toggle.setAttribute("aria-pressed",showFull?"true":"false")
body.append(code,prints,toggle,chat.el("p","tchat-warning","Only click Codes match if both screens show this code. Compare every digit."))
if(pairState.expires_at){const left=chat.el("p","tchat-muted");const update=()=>{left.textContent=chat.countdownText(pairState.expires_at)+" left"};update();tick=setInterval(update,1000);body.append(left)}
card.setActions(view.actions)
if(view.phase==="compare")code.focus()
return
}
card.setActions(view.actions)
if(view.phase==="paired"){chat.refreshPeers();chat.say("Paired with "+(pairState.peer_label||"the device")+".","success")}
const primary=card.root.querySelector(".pf-card-actions .pf-button-primary")
if(primary&&view.final)primary.focus()
}
const poll=(delay)=>{
if(timer)clearTimeout(timer)
timer=setTimeout(()=>{
timer=null
if(!card.isOpen()||!pairId)return
chat.call("pair_state",[pairId]).then((pairState)=>{
if(!card.isOpen())return
const before=last?phaseOf(last):""
const changed=!last||before!==phaseOf(pairState)||String(last.sas||"")!==String(pairState&&pairState.sas||"")
last=Object.assign({},pairState||{})
if(changed)draw(last)
if(!pairingView(last).final)poll(STATE_POLL_MS);else stopTimers()
}).catch(()=>{if(card.isOpen())poll(STATE_POLL_MS)})
},delay===undefined?STATE_POLL_MS:delay)
}
if(options.mode==="listen")listen();else if(options.mode==="connect")connectForm();else choose()
return card
}
return {OFF_TEXT,phaseOf,pairingView,offNotice,open}
})()
if(typeof window!=="undefined")window.LoyaTeamChatPairing=LoyaTeamChatPairing
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatPairing}
