const LoyaTeamChatSettings=(()=>{
const DEFAULT_PORT=47820
const RETENTION_UNITS=[["hours","Hours"],["days","Days"]]
const RETENTION_DEFAULT_HOURS=2160
const RETENTION_MAX_HOURS=87600
const VIEW_MODES=[["sidebar","Sidebar"],["tab","Full tab"]]
const DISCOVERY=[["off","Off"],["paired","Paired devices"],["paired_and_pairing","Paired devices and pairing announce"]]
const PEER_STATE={active:"Active",revoked:"Revoked",needs_pairing:"Pair again"}
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function checkFileSize(value,limit){
const max=Number(limit)>0?Number(limit):200
const text=String(value===undefined||value===null?"":value).trim()
if(!/^\d+$/.test(text))return {ok:false,message:"The size must be a whole number of MB."}
const size=Number(text)
if(size<1||size>max)return {ok:false,message:"Pick a size from 1 to "+max+" MB."}
return {ok:true,value:size,message:""}
}
function retentionView(settings){
const unit=settings&&settings.retention_unit==="hours"?"hours":"days"
const stored=settings&&settings.retention_hours!==undefined&&settings.retention_hours!==null&&settings.retention_hours!==""?Math.floor(Number(settings.retention_hours)):RETENTION_DEFAULT_HOURS
const on=isFinite(stored)&&stored>0
const hours=on?stored:RETENTION_DEFAULT_HOURS
return {on,unit,value:unit==="days"?Math.max(1,Math.round(hours/24)):hours}
}
function retentionPatch(on,value,unit){
const cleanUnit=unit==="hours"?"hours":"days"
if(!on)return {ok:true,patch:{retention_hours:0,retention_unit:cleanUnit},message:""}
const text=String(value===undefined||value===null?"":value).trim()
if(!/^\d+$/.test(text))return {ok:false,message:"Type a whole number of "+cleanUnit+"."}
const hours=Number(text)*(cleanUnit==="days"?24:1)
if(hours<1||hours>RETENTION_MAX_HOURS)return {ok:false,message:"Pick from 1 hour to 3650 days."}
return {ok:true,patch:{retention_hours:hours,retention_unit:cleanUnit},message:""}
}
function retentionHint(on,value,unit){
if(!on)return "Chat history stays on this device until you delete it. Other devices keep their own copy."
const number=Number(value)
const word=unit==="hours"?(number===1?"hour":"hours"):(number===1?"day":"days")
return "Messages older than "+number+" "+word+" are deleted from this device. Other devices keep their own copy."
}
const BIND_CLASSES=["ok","confirm","refused"]
function bindClass(item){
if(!item)return {bind:"refused",reason:""}
if(BIND_CLASSES.indexOf(item.bind)>=0)return {bind:item.bind,reason:String(item.bind_reason||"")}
if(item.allowed===false)return {bind:"refused",reason:"public address"}
if(item.vpn)return {bind:"confirm",reason:"VPN or tunnel"}
if(item.cgnat)return {bind:"confirm",reason:"carrier grade NAT"}
return {bind:"ok",reason:""}
}
function interfaceLabel(item){
if(!item)return ""
const name=[item.name,item.description].filter(Boolean).join(", ")
const kind=bindClass(item)
const note=kind.bind==="refused"?"  "+(kind.reason||"not allowed")+", cannot be used":(kind.reason?"  "+kind.reason:"")
return String(item.address||"")+(item.prefix!==undefined&&item.prefix!==null&&item.prefix!==""?"/"+item.prefix:"")+(name?"  ("+name+")":"")+note
}
function findInterface(interfaces,address){return (interfaces||[]).find((item)=>item&&item.address===address)||null}
function bindNeedsVpnConfirm(interfaces,address){const item=findInterface(interfaces,address);return !!item&&bindClass(item).bind==="confirm"}
function enablePlan(settings,interfaces){
const port=Number(settings&&settings.port)||DEFAULT_PORT
const address=String((settings&&settings.bind_address)||"")
const item=findInterface(interfaces,address)
const lines=["TCP port "+port+" on "+(address||"(no address picked)")+" for chat with paired devices.","TCP port "+(port+1)+" only while a Pair a device dialog is open."]
if(settings&&settings.discovery&&settings.discovery!=="off")lines.push("UDP port "+port+" for discovery beacons.")
if(item)lines.push("Interface: "+interfaceLabel(item)+".")
if(item&&item.profile==="Public")lines.push("Windows marks this network as Public. Allow LOYA NG on Private networks only.")
const kind=bindClass(item)
const refused=!!item&&kind.bind==="refused"
return {ok:!!item&&!refused,lines,vpn:!!item&&kind.bind==="confirm",reason:item?kind.reason:"",message:!item?"Pick the address Team chat listens on first.":(refused?"This address cannot be used ("+(kind.reason||"not allowed")+"). Pick a private or link local address.":"")}
}
function statusText(status){
if(!status||!status.enabled)return "Off. No port is open."
if(status.listening)return "Listening on "+status.address+":"+status.port+(status.sessions?", "+status.sessions+" connected":"")
return "Not listening"+(status.last_error?": "+status.last_error:".")
}
function select(chat,options,value,label){
const node=chat.el("select","tchat-input")
if(label)node.setAttribute("aria-label",label)
options.forEach(([key,text])=>{const option=chat.el("option","",text);option.value=key;if(String(key)===String(value))option.selected=true;node.append(option)})
return node
}
function section(chat,title,className){
const box=chat.el("section","tchat-set-section"+(className?" "+className:""))
box.append(chat.el("h4","tchat-subtitle",title))
return box
}
function mount(container){
const chat=core()
const host=chat.el("div","tchat-settings")
container.append(host)
let alive=true
const data={info:null,settings:{},status:null,identity:null,interfaces:[],peers:[]}
const save=(patch,message)=>chat.call("settings_set",[patch]).then((settings)=>{if(settings&&typeof settings==="object")data.settings=Object.assign({},data.settings,settings);if(message)chat.say(message,"success");chat.refreshSettings();return true}).catch((error)=>{chat.say(chat.errorText(error,"The setting was not saved."),"error");reload();return false})
const reload=()=>{
if(!alive)return Promise.resolve()
if(!chat.bridgeReady()){host.textContent="";host.append(chat.el("p","tchat-muted","Team chat is not part of this build."));return Promise.resolve()}
const safe=(name,args,fallback)=>chat.call(name,args).catch(()=>fallback)
return Promise.all([safe("available",[],null),safe("settings_get",[],{}),safe("status",[],null),safe("identity",[],null),safe("interfaces",[],[]),safe("peers",[],[])]).then(([info,settings,status,identity,interfaces,peers])=>{
if(!alive)return
Object.assign(data,{info,settings:settings||{},status,identity,interfaces:Array.isArray(interfaces)?interfaces:[],peers:Array.isArray(peers)?peers:[]})
if(identity)chat.state.identity=identity
chat.state.peers=data.peers
if(status)chat.applyStatus(status)
draw()
})
}
const draw=()=>{
host.textContent=""
const usable=chat.availability(data.info)
const enabled=!!(data.status&&data.status.enabled)
const status=section(chat,"Status","tchat-set-wide")
status.append(chat.el("p","tchat-muted","Chat, share and pair with teammates on the same local network. Off by default. TLS 1.3 with pinned device keys, an end to end layer on top, no server and no internet."))
const top=chat.el("div","tchat-set-top")
const toggle=chat.check("Team chat",enabled,"switch")
toggle.input.disabled=!usable.ok
toggle.input.addEventListener("change",()=>{
const wanted=toggle.input.checked
toggle.input.checked=enabled
if(wanted)openEnable();else chat.call("disable").then(()=>{chat.say("Team chat is off. Its ports are closed.","success");return chat.refresh()}).then(reload).catch((error)=>chat.say(chat.errorText(error,"Team chat could not be switched off."),"error"))
})
const panicButton=chat.button("Panic","tchat-danger tchat-panic",()=>chat.panic().then(reload),{icon:"panic",title:"Close every port and session now (Ctrl+Shift+F12)"})
panicButton.setAttribute("aria-keyshortcuts","Control+Shift+F12")
top.append(toggle.box,chat.el("span","tchat-set-status",statusText(data.status)),panicButton)
status.append(top,chat.el("small","tchat-muted","Panic (Ctrl+Shift+F12, anywhere in LOYA NG) closes every port and session at once and turns Team chat off."))
host.append(status)
if(!usable.ok){host.append(chat.problemBox(usable));return}
const grid=chat.el("div","tchat-set-grid")
grid.append(identitySection(),networkSection(enabled),viewSection(),messagesSection(),historySection(),peersSection(enabled))
host.append(grid)
}
const viewSection=()=>{
const box=section(chat,"Chat view","tchat-set-area-view")
const mode=select(chat,VIEW_MODES,data.settings.view_mode==="tab"?"tab":"sidebar","Open Team chat as")
mode.classList.add("tchat-view-mode")
mode.addEventListener("change",()=>{if(typeof LoyaTeamChatDrawer!=="undefined"&&LoyaTeamChatDrawer.setMode)LoyaTeamChatDrawer.setMode(mode.value);else save({view_mode:mode.value})})
box.append(chat.field("Open Team chat as",mode,"Ctrl+Shift+O or the button in the chat header switches it at any time."))
return box
}
const identitySection=()=>{
const box=section(chat,"This device","tchat-set-area-device")
const identity=data.identity
if(!identity){box.append(chat.el("p","tchat-muted","The device identity is made when you turn Team chat on for the first time."));return box}
const label=chat.el("input","tchat-input")
label.type="text"
label.maxLength=80
label.value=identity.label||""
label.addEventListener("change",()=>chat.call("set_label",[label.value.trim()]).then(()=>chat.say("Device name saved.","success")).catch((error)=>chat.say(chat.errorText(error,"The name was not saved."),"error")))
box.append(chat.field("Device name",label,"The others see it while pairing and in rooms. Leave out your real name if you like."))
const print=chat.el("div","tchat-fp-row")
print.append(chat.el("span","tchat-fp-label","Fingerprint"),chat.el("code","tchat-fp tchat-fp-full",chat.fingerprintGroups(identity.fingerprint)),chat.button("Copy","tchat-small",()=>{if(navigator.clipboard)navigator.clipboard.writeText(chat.fingerprintGroups(identity.fingerprint)).then(()=>chat.say("Fingerprint copied.","success"),()=>null)},{icon:"copy",label:"Copy the fingerprint"}),chat.button("New identity","tchat-small tchat-danger",()=>chat.typedConfirm({title:"New device identity",message:"Makes a new key and certificate. Every paired device must pair with this device again.",word:"NEW IDENTITY",okLabel:"Make a new identity",danger:true}).then((yes)=>{if(!yes)return;chat.call("rotate_identity",["NEW IDENTITY"]).then(()=>{chat.say("New identity made. Pair your devices again.","success");reload()}).catch((error)=>chat.say(chat.errorText(error,"The identity was not changed."),"error"))}),{icon:"key"}))
box.append(print)
return box
}
const networkSection=(enabled)=>{
const box=section(chat,"Network","tchat-set-area-network")
const settings=data.settings
const address=chat.el("select","tchat-input")
const none=chat.el("option","","Pick an address")
none.value=""
address.append(none)
data.interfaces.forEach((item)=>{const option=chat.el("option","",interfaceLabel(item));option.value=item.address;if(bindClass(item).bind==="refused")option.disabled=true;if(item.address===settings.bind_address)option.selected=true;address.append(option)})
address.addEventListener("change",()=>{
const item=findInterface(data.interfaces,address.value)
if(!item)return
const kind=bindClass(item)
if(kind.bind==="refused"){address.value=settings.bind_address||"";chat.say("This address cannot be used ("+(kind.reason||"not allowed")+").","error");return}
const confirmNeeded=kind.bind==="confirm"
const ask=confirmNeeded?chat.typedConfirm({title:"Bind to a VPN, tunnel or CGNAT network",message:"This address is on a "+(kind.reason||"VPN or tunnel")+" network, which may be hostile (CTF and lab VPNs are). Others on it can reach the port and try to pair while a pairing dialog is open.",word:"BIND VPN",okLabel:"Use it",danger:true}):Promise.resolve(true)
ask.then((yes)=>{if(!yes){address.value=settings.bind_address||"";return}save({bind_address:item.address,bind_interface:item.name||"",confirm:confirmNeeded?"BIND VPN":""},enabled?"Saved. Team chat moves to the new address.":"Saved.")})
})
const port=chat.el("input","tchat-input tchat-port")
port.type="text"
port.inputMode="numeric"
port.value=String(settings.port||DEFAULT_PORT)
const pairPort=chat.el("input","tchat-input tchat-port")
pairPort.type="text"
pairPort.readOnly=true
pairPort.value=String((Number(settings.port)||DEFAULT_PORT)+1)
const portProblem=chat.el("small","tchat-problem-text")
portProblem.setAttribute("role","alert")
port.addEventListener("change",()=>{
const checked=chat.checkPort(port.value,{avoid:settings.mcp_port?[settings.mcp_port,Number(settings.mcp_port)-1]:[]})
portProblem.textContent=checked.message
if(!checked.ok)return
pairPort.value=String(checked.value+1)
save({port:checked.value},"Port saved.")
})
const row=chat.el("div","tchat-set-row")
row.append(chat.field("Address",address),chat.field("Chat port",port),chat.field("Pairing port",pairPort))
box.append(row,portProblem)
const item=findInterface(data.interfaces,settings.bind_address)
if(item&&item.profile==="Public")box.append(chat.el("p","tchat-problem","Windows marks this network as Public. Allow LOYA NG on Private networks only."))
if(item&&bindClass(item).bind==="confirm")box.append(chat.el("p","tchat-problem",bindClass(item).reason+": this network may be hostile."))
const subnet=chat.check("Same subnet only",settings.same_subnet!==false)
subnet.input.addEventListener("change",()=>save({same_subnet:subnet.input.checked}))
const discovery=select(chat,DISCOVERY,settings.discovery||"off","Discovery")
discovery.addEventListener("change",()=>save({discovery:discovery.value}))
const second=chat.el("div","tchat-set-row")
second.append(chat.field("Discovery",discovery,"Paired beacons carry no name or fingerprint."),subnet.box)
box.append(second)
const actions=chat.el("div","tchat-actions")
actions.append(chat.button("Firewall help","",()=>openFirewall(),{icon:"lock"}))
box.append(chat.el("small","tchat-muted","LOYA NG never changes your firewall. Firewall help shows ready rules you can run yourself."),actions)
return box
}
const messagesSection=()=>{
const box=section(chat,"Messages and files","tchat-set-area-messages")
const settings=data.settings
const receipts=chat.check("Read receipts",!!settings.read_receipts)
receipts.input.addEventListener("change",()=>save({read_receipts:receipts.input.checked}))
const outbox=chat.check("Offline queue (up to 7 days)",settings.outbox!==false)
outbox.input.addEventListener("change",()=>save({outbox:outbox.input.checked}))
const notifyText=chat.check("Show message text in notifications",!!settings.notify_text)
notifyText.input.addEventListener("change",()=>save({notify_text:notifyText.input.checked}))
const resume=chat.check("Resume interrupted file transfers",settings.resume!==false)
resume.input.addEventListener("change",()=>save({resume:resume.input.checked}))
const checks=chat.el("div","tchat-set-checks")
checks.append(receipts.box,outbox.box,notifyText.box,resume.box)
const size=chat.el("input","tchat-input tchat-port")
size.type="text"
size.inputMode="numeric"
size.value=String(settings.file_max_mb||50)
const sizeProblem=chat.el("small","tchat-problem-text")
sizeProblem.setAttribute("role","alert")
size.addEventListener("change",()=>{const checked=checkFileSize(size.value,settings.file_max_mb_limit);sizeProblem.textContent=checked.message;if(checked.ok)save({file_max_mb:checked.value})})
const row=chat.el("div","tchat-set-row")
row.append(chat.field("Max file size (MB)",size))
box.append(checks,row,sizeProblem)
return box
}
const historySection=()=>{
const box=section(chat,"Chat history","tchat-set-area-history")
const settings=data.settings
const kept=retentionView(settings)
const auto=chat.check("Delete old chat history automatically",kept.on,"switch")
const amount=chat.el("input","tchat-input tchat-port")
amount.type="text"
amount.inputMode="numeric"
amount.value=String(kept.value)
amount.setAttribute("aria-label","Delete messages older than")
const unit=select(chat,RETENTION_UNITS,kept.unit,"Unit")
const hint=chat.el("small","tchat-muted tchat-retention-hint",retentionHint(kept.on,kept.value,kept.unit))
const retentionProblem=chat.el("small","tchat-problem-text")
retentionProblem.setAttribute("role","alert")
const syncRetention=()=>{amount.disabled=!auto.input.checked;unit.disabled=!auto.input.checked}
const applyRetention=()=>{
syncRetention()
const checked=retentionPatch(auto.input.checked,amount.value,unit.value)
retentionProblem.textContent=checked.message
if(!checked.ok)return
hint.textContent=retentionHint(auto.input.checked,amount.value.trim(),unit.value)
save(checked.patch,"History setting saved.")
}
auto.input.addEventListener("change",applyRetention)
amount.addEventListener("change",applyRetention)
unit.addEventListener("change",applyRetention)
syncRetention()
const keep=chat.el("div","tchat-set-row tchat-retention-row")
keep.append(chat.field("Delete messages older than",amount),chat.field("Unit",unit))
box.append(auto.box,keep,hint,retentionProblem)
return box
}
const peersSection=(enabled)=>{
const box=section(chat,"Paired devices","tchat-set-wide tchat-set-area-peers")
const actions=chat.el("div","tchat-actions")
actions.append(chat.button("Pair a device","tchat-primary",()=>{if(!enabled){chat.say("Turn Team chat on first.","info");return}if(typeof LoyaTeamChatPairing!=="undefined")LoyaTeamChatPairing.open({onClose:()=>reload()})},{icon:"shield",title:enabled?"Pair a device on your network":"Turn Team chat on first"}))
if(!data.peers.length){box.append(chat.el("p","tchat-muted","No paired devices yet. Turn Team chat on, then pair a device that runs LOYA NG on the same network."),actions);return box}
const table=chat.el("table","tchat-peers")
const head=chat.el("tr")
;["Device","Fingerprint","State","Last seen","Address","Loot and secrets",""].forEach((text)=>{const cell=chat.el("th","",text);cell.scope="col";head.append(cell)})
const thead=chat.el("thead")
thead.append(head)
const tbody=chat.el("tbody")
data.peers.forEach((peer)=>{
const row=chat.el("tr",peer.state==="revoked"?"tchat-peer-revoked":"")
const online=(chat.state.presence[peer.device_id]||"offline")!=="offline"
const secrets=chat.check("",!!peer.allow_secrets,"switch")
secrets.input.setAttribute("aria-label","Allow Loot and secret values with "+(peer.label||peer.device_id))
secrets.input.disabled=peer.state!=="active"
secrets.input.addEventListener("change",()=>{
const wanted=secrets.input.checked
const ask=wanted?chat.typedConfirm({title:"Allow secrets with "+(peer.label||"this device"),message:"Loot and secret values can then travel to this device when it allows it too.",word:"SHARE SECRETS",okLabel:"Allow",danger:true}):Promise.resolve(true)
ask.then((yes)=>{if(!yes){secrets.input.checked=!wanted;return}chat.call("peer_update",[peer.device_id,wanted?{allow_secrets:true,confirm:"SHARE SECRETS"}:{allow_secrets:false}]).then(()=>chat.say("Saved.","success")).catch((error)=>{secrets.input.checked=!wanted;chat.say(chat.errorText(error,"Not saved."),"error")})})
})
const revoke=chat.button("Revoke","tchat-small tchat-danger",()=>{
const ask=typeof appConfirm==="function"?appConfirm("Revoke "+(peer.label||peer.device_id)+"? Trust ends at once, live sessions close and its queued messages are dropped.",{okLabel:"Revoke",extraLabel:"Revoke and tell the rooms",danger:true}):Promise.resolve(true)
ask.then((answer)=>{if(!answer)return;chat.call("revoke",[peer.device_id,answer==="extra"]).then(()=>{chat.say("Device revoked.","success");reload()}).catch((error)=>chat.say(chat.errorText(error,"The device was not revoked."),"error"))})
},{label:"Revoke "+(peer.label||peer.device_id)})
revoke.disabled=peer.state==="revoked"
const cells=[peer.label||peer.device_id,peer.short_fingerprint||chat.shortFingerprint(peer.fingerprint||peer.spki_sha256),PEER_STATE[peer.state]||peer.state||"",online?"online":chat.timeText(peer.last_seen_at)||"never",peer.address?String(peer.address)+(peer.port?":"+peer.port:""):""]
cells.forEach((text,index)=>{const cell=chat.el("td",index===1?"tchat-fp":"",text);row.append(cell)})
const secretCell=chat.el("td")
secretCell.append(secrets.box)
const revokeCell=chat.el("td")
revokeCell.append(revoke)
row.append(secretCell,revokeCell)
tbody.append(row)
})
table.append(thead,tbody)
const wrap=chat.el("div","tchat-table-wrap")
wrap.append(table)
box.append(wrap,actions)
return box
}
const openEnable=()=>{
if(typeof LoyaProfileCard==="undefined")return
const plan=enablePlan(data.settings,data.interfaces)
const body=chat.el("div","tchat-dialog")
body.append(chat.el("p","tchat-text-block","Turning Team chat on opens:"))
const list=chat.el("ul","tchat-plain-list")
plan.lines.forEach((line)=>list.append(chat.el("li","",line)))
body.append(list,chat.el("p","tchat-muted","Your firewall may ask about LOYA NG. Allow it on Private networks only. Firewall help shows ready rules."))
let vpnInput=null
if(plan.vpn){vpnInput=chat.el("input","tchat-input");vpnInput.type="text";vpnInput.autocomplete="off";body.append(chat.field("This is a "+(plan.reason||"VPN or tunnel")+" network. Type BIND VPN",vpnInput))}
if(!plan.ok)body.append(chat.el("p","tchat-problem",plan.message))
LoyaProfileCard.open({title:"Turn on Team chat",icon:"chat",size:"sm",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"on",label:"Turn on",kind:"primary",disabled:!plan.ok}],onAction:(id,card)=>{
if(id!=="on")return
if(vpnInput&&vpnInput.value.trim()!=="BIND VPN"){card.setStatus("Type BIND VPN to bind to this network.","error");vpnInput.focus();return}
card.setBusy(true)
card.setStatus("Starting Team chat: checking TLS, making this device's keys and opening the ports. This takes a few seconds.","")
const bound=vpnInput?chat.call("settings_set",[{bind_address:data.settings.bind_address,confirm:"BIND VPN"}]):Promise.resolve(null)
bound.then(()=>chat.call("enable",[{confirm:true}])).then(()=>{card.close("action");chat.say("Team chat is on.","success");return chat.refresh()}).then(reload).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"Team chat could not start."),"error")})
}})
}
const openFirewall=()=>{
if(typeof LoyaProfileCard==="undefined")return
const body=chat.el("div","tchat-dialog")
body.append(chat.el("p","tchat-muted","Loading..."))
LoyaProfileCard.open({title:"Firewall help",icon:"lock",size:"lg",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Close",kind:"ghost"}]})
chat.call("firewall_help").then((help)=>{
body.textContent=""
body.append(chat.el("p","tchat-muted","LOYA NG never changes your firewall. Run these yourself if you want a scoped rule, and remove them when Team chat is off."))
const blocks=Array.isArray(help)?help:help&&Array.isArray(help.blocks)?help.blocks:[{title:"",text:typeof help==="string"?help:help&&help.text?help.text:""}]
blocks.forEach((block)=>{
if(block.title)body.append(chat.el("h4","tchat-subtitle",String(block.title)))
const figure=chat.el("figure","tchat-code")
const head=chat.el("figcaption","tchat-code-head")
head.append(chat.el("span","tchat-code-lang",String(block.shell||"text")),chat.button("Copy","tchat-small",()=>{if(navigator.clipboard)navigator.clipboard.writeText(String(block.text||"")).then(()=>chat.say("Copied.","success"),()=>null)},{icon:"copy",label:"Copy "+String(block.title||"the rule")}))
const pre=chat.el("pre","tchat-code-body")
pre.tabIndex=0
pre.append(chat.el("code","",String(block.text||"")))
figure.append(head,pre)
body.append(figure)
})
}).catch((error)=>{body.textContent="";body.append(chat.el("p","tchat-problem",chat.errorText(error,"No firewall help.")))})
}
const offs=[chat.on("view-mode",(mode)=>{const node=alive?host.querySelector(".tchat-view-mode"):null;if(node)node.value=mode}),chat.on("status",(status)=>{if(!alive)return;const was=!!(data.status&&data.status.enabled);data.status=status;if(was!==!!(status&&status.enabled))reload();else{const line=host.querySelector(".tchat-set-status");if(line)line.textContent=statusText(status)}}),chat.on("identity",(identity)=>{if(alive&&identity===null)reload()}),chat.on("settings-shown",()=>{if(alive&&!chat.locked())reload()})]
reload()
return ()=>{alive=false;offs.forEach((off)=>off());host.remove()}
}
function register(registry){
if(!registry||typeof registry.register!=="function")return false
registry.register("settings.cards",{id:"teamchat",section:"teamchat",title:"Team chat",order:60,mount})
return true
}
if(typeof window!=="undefined")register(window.LoyaExtensions)
return {DEFAULT_PORT,RETENTION_DEFAULT_HOURS,RETENTION_MAX_HOURS,retentionView,retentionPatch,retentionHint,checkFileSize,bindClass,interfaceLabel,findInterface,bindNeedsVpnConfirm,enablePlan,statusText,mount,register}
})()
if(typeof window!=="undefined")window.LoyaTeamChatSettings=LoyaTeamChatSettings
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatSettings}
