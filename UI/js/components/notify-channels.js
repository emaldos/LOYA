const NOTIFY_CHANNEL_TOPIC_LABELS={ntfy:"Topic",matrix:"Room ID",gotify:""}
const NOTIFY_CHANNEL_TOPIC_HINTS={ntfy:"loya_runs",matrix:"!roomid:example.org",gotify:""}
const NOTIFY_CHANNEL_TOKEN_LABELS={ntfy:"Access token (optional)",gotify:"App token",matrix:"Access token"}
const NOTIFY_CHANNEL_STORES={keyring:"stored in the OS keyring",encrypted:"stored in the encrypted database",session:"kept until LOYA NG closes"}
const NOTIFY_CHANNEL_INTRO="Off by default. LOYA NG sends nothing online by itself. A channel sends a short message to a server you run (ntfy, Gotify or Matrix) when a scheduled run ends."
const NOTIFY_CHANNEL_PRIVACY="Messages leave this computer and go to the server you set. Only summaries are sent."
const NOTIFY_CHANNEL_CONTENT="A message holds the state and the counts, for example \"A scheduled run finished: 2 done, 1 failed. Ports: 3 added, 0 closed, 1 changed.\" It never holds command output, passwords, target data or notes."
function notifyChannelsHost(address){
const text=String(address===undefined||address===null?"":address).trim()
if(!/^https?:\/\//i.test(text))return ""
try{
const parsed=new URL(text)
if(parsed.username||parsed.password)return ""
return parsed.host
}catch(error){return ""}
}
function notifyChannelsPlainHttp(address){
const text=String(address===undefined||address===null?"":address).trim()
const match=/^http:\/\/([^\/?#]*)/i.exec(text)
if(!match)return false
const authority=match[1].slice(match[1].lastIndexOf("@")+1)
const host=(authority.charAt(0)==="["?authority.slice(0,authority.indexOf("]")+1):authority.split(":")[0]).toLowerCase().replace(/\.$/,"")
const octet="(25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)"
const loopback=host==="localhost"||host==="[::1]"||new RegExp("^127\\."+octet+"\\."+octet+"\\."+octet+"$").test(host)
return !loopback
}
function notifyChannelsLastText(last){
if(!last||!last.at)return "No message sent yet."
const when=new Date(last.at)
const stamp=isNaN(when.getTime())?String(last.at):when.toLocaleString()
return (last.test?"Last test":"Last message")+" "+stamp+": "+(last.ok?"sent":"failed")+(last.message?" ("+String(last.message)+")":"")
}
function notifyChannelsBlank(){return {id:"",name:"",type:"ntfy",server:"",topic:"",enabled:false,events:["schedule_finished","schedule_failed","changes_found"],detail:"minimal",verify_tls:true,token_stored:false,token_store:""}}
function notifyChannelsPayload(values){
const source=values&&typeof values==="object"?values:{}
const payload={type:String(source.type||"ntfy"),name:String(source.name||"").trim(),server:String(source.server||"").trim(),topic:String(source.topic||"").trim(),enabled:source.enabled===true,events:Array.isArray(source.events)?source.events.map(String):[],detail:source.detail==="names"?"names":"minimal",verify_tls:source.verify_tls!==false}
if(source.id)payload.id=String(source.id)
if(source.token)payload.token=String(source.token)
return payload
}
function notifyChannelsElement(tag,className,text){
const element=document.createElement(tag)
if(className)element.className=className
if(text!==undefined&&text!==null)element.textContent=String(text)
return element
}
function notifyChannelsButton(label,className,onClick){
const button=notifyChannelsElement("button","set-btn"+(className?" "+className:""),label)
button.type="button"
button.addEventListener("click",onClick)
return button
}
function notifyChannelsField(label,control){
const field=notifyChannelsElement("label","notify-field")
field.appendChild(notifyChannelsElement("span","notify-field-label",label))
field.appendChild(control)
return field
}
function notifyChannelsCheck(label,checked){
const wrap=notifyChannelsElement("label","set-check")
const input=document.createElement("input")
input.type="checkbox"
input.checked=!!checked
wrap.appendChild(input)
wrap.appendChild(notifyChannelsElement("span","",label))
return {wrap,input}
}
function notifyChannelsSelect(options,value){
const select=notifyChannelsElement("select","set-select")
options.forEach((option)=>{
const item=notifyChannelsElement("option","",option.label)
item.value=option.id
select.appendChild(item)
})
select.value=value
return select
}
function notifyChannelsInput(type,value,placeholder){
const input=notifyChannelsElement("input","set-input")
input.type=type
input.value=value||""
input.placeholder=placeholder||""
input.autocomplete=type==="password"?"new-password":"off"
input.spellcheck=false
return input
}
function notifyChannelsMount(host){
if(!host||typeof bridgeCall!=="function")return Promise.resolve(false)
const state={data:null,editing:null,status:"",statusError:false,busy:""}
const say=(message,isError)=>{state.status=message||"";state.statusError=!!isError}
const failure=(error)=>error&&error.message?String(error.message):"That did not work."
const reload=()=>bridgeCall("notifyChannels.list").then((data)=>{state.data=data;render();return true})
function row(channel){
const item=notifyChannelsElement("div","notify-row"+(channel.enabled?" is-on":""))
const head=notifyChannelsElement("div","notify-row-head")
head.appendChild(notifyChannelsElement("span","notify-row-name",channel.name))
head.appendChild(notifyChannelsElement("span","notify-row-type",channel.type_label))
head.appendChild(notifyChannelsElement("span","notify-row-state"+(channel.enabled?" is-on":""),channel.enabled?"On":"Off"))
item.appendChild(head)
const destination=notifyChannelsElement("div","notify-row-destination","Sends to ")
destination.appendChild(notifyChannelsElement("strong","notify-host",channel.host||channel.server))
if(channel.topic)destination.appendChild(notifyChannelsElement("span","notify-row-topic",(channel.type==="matrix"?" room ":" topic ")+channel.topic))
item.appendChild(destination)
item.appendChild(notifyChannelsElement("div","notify-row-token","Token: "+(channel.token_stored?(NOTIFY_CHANNEL_STORES[channel.token_store]||"stored"):"none")))
item.appendChild(notifyChannelsElement("div","notify-row-last"+(channel.last&&channel.last.at&&!channel.last.ok?" is-bad":""),notifyChannelsLastText(channel.last)))
;(channel.warnings||[]).forEach((warning)=>item.appendChild(notifyChannelsElement("div","notify-warning",warning)))
const actions=notifyChannelsElement("div","set-row")
const toggle=notifyChannelsCheck("Enabled",channel.enabled)
toggle.input.addEventListener("change",()=>{
bridgeCall("notifyChannels.enable",[channel.id,toggle.input.checked]).then(()=>{say(toggle.input.checked?"Channel on. Messages now go to "+channel.host+".":"Channel off. Nothing is sent to "+channel.host+".",false);return reload()}).catch((error)=>{say(failure(error),true);render()})
})
actions.appendChild(toggle.wrap)
const test=notifyChannelsButton(state.busy===channel.id?"Sending...":"Send test message","",()=>{
state.busy=channel.id
say("Sending one test message to "+channel.host+"...",false)
render()
bridgeCall("notifyChannels.send_test",[channel.id]).then((answer)=>{state.busy="";say(answer&&answer.result&&answer.result.ok?"Test message sent to "+channel.host+".":"Test failed: "+(answer&&answer.result?answer.result.message:""),!(answer&&answer.result&&answer.result.ok));return reload()}).catch((error)=>{state.busy="";say(failure(error),true);render()})
})
test.disabled=state.busy===channel.id
actions.appendChild(test)
actions.appendChild(notifyChannelsButton("Edit","",()=>{state.editing=Object.assign({},channel,{replaceToken:!channel.token_stored});say("",false);render()}))
const remove=notifyChannelsButton("Delete","danger",()=>{
if(remove.dataset.armed!=="1"){remove.dataset.armed="1";remove.textContent="Delete this channel?";return}
bridgeCall("notifyChannels.delete",[channel.id]).then(()=>{say("Channel deleted. Its token was removed.",false);return reload()}).catch((error)=>{say(failure(error),true);render()})
})
actions.appendChild(remove)
item.appendChild(actions)
return item
}
function form(channel){
const data=state.data||{}
const box=notifyChannelsElement("div","notify-form")
box.appendChild(notifyChannelsElement("div","notify-form-title",channel.id?"Edit channel":"New channel"))
const type=notifyChannelsSelect(data.types||[],channel.type)
const name=notifyChannelsInput("text",channel.name,"Name, for example Ops phone")
name.maxLength=60
const server=notifyChannelsInput("url",channel.server,"https://ntfy.example.org")
server.maxLength=300
const topic=notifyChannelsInput("text",channel.topic,"")
const topicField=notifyChannelsField("Topic",topic)
const token=notifyChannelsInput("password","","")
token.maxLength=4096
const tokenField=notifyChannelsField("Token",token)
const stored=notifyChannelsElement("div","set-row notify-token-stored")
stored.appendChild(notifyChannelsElement("span","notify-token-state","Token: "+(NOTIFY_CHANNEL_STORES[channel.token_store]||"stored")+". It is not shown again."))
stored.appendChild(notifyChannelsButton("Replace token","",()=>{channel.replaceToken=true;sync()}))
const detail=notifyChannelsSelect(data.details||[],channel.detail)
const events=(data.events||[]).map((event)=>{
const check=notifyChannelsCheck(event.label,(channel.events||[]).indexOf(event.id)>=0)
check.id=event.id
return check
})
const verify=notifyChannelsCheck("Verify the TLS certificate",channel.verify_tls!==false)
const verifyWarning=notifyChannelsElement("div","notify-warning","Certificate checks are off: anyone between this computer and the server can read the token and the messages. Use this only for a lab server you own.")
const enabled=notifyChannelsCheck("Enabled: send messages to this server",channel.enabled)
const destination=notifyChannelsElement("div","notify-destination")
const plain=notifyChannelsElement("div","notify-warning","This address is not HTTPS: the token and the messages travel unencrypted.")
function sync(){
const kind=type.value
topicField.classList.toggle("hidden",!NOTIFY_CHANNEL_TOPIC_LABELS[kind])
topicField.firstChild.textContent=NOTIFY_CHANNEL_TOPIC_LABELS[kind]||"Topic"
topic.placeholder=NOTIFY_CHANNEL_TOPIC_HINTS[kind]||""
tokenField.firstChild.textContent=NOTIFY_CHANNEL_TOKEN_LABELS[kind]||"Token"
const showStored=!!channel.token_stored&&!channel.replaceToken
stored.classList.toggle("hidden",!showStored)
tokenField.classList.toggle("hidden",showStored)
verifyWarning.classList.toggle("hidden",verify.input.checked)
const hostName=notifyChannelsHost(server.value)
destination.textContent=""
destination.appendChild(document.createTextNode(hostName?"Messages will go to ":"Type the address of your own server. "))
if(hostName)destination.appendChild(notifyChannelsElement("strong","notify-host",hostName))
plain.classList.toggle("hidden",!notifyChannelsPlainHttp(server.value))
}
;[type,server].forEach((control)=>control.addEventListener("input",sync))
type.addEventListener("change",sync)
verify.input.addEventListener("change",sync)
const grid=notifyChannelsElement("div","notify-grid")
grid.appendChild(notifyChannelsField("Type",type))
grid.appendChild(notifyChannelsField("Name",name))
grid.appendChild(notifyChannelsField("Server address",server))
grid.appendChild(topicField)
grid.appendChild(tokenField)
grid.appendChild(notifyChannelsField("Detail level",detail))
box.appendChild(grid)
box.appendChild(stored)
box.appendChild(destination)
box.appendChild(plain)
box.appendChild(notifyChannelsElement("div","notify-field-label","Send a message when"))
const eventList=notifyChannelsElement("div","notify-events")
events.forEach((check)=>eventList.appendChild(check.wrap))
box.appendChild(eventList)
box.appendChild(verify.wrap)
box.appendChild(verifyWarning)
box.appendChild(enabled.wrap)
const actions=notifyChannelsElement("div","set-row")
actions.appendChild(notifyChannelsButton("Save channel","primary",()=>{
const payload=notifyChannelsPayload({id:channel.id,type:type.value,name:name.value,server:server.value,topic:topic.value,enabled:enabled.input.checked,events:events.filter((check)=>check.input.checked).map((check)=>check.id),detail:detail.value,verify_tls:verify.input.checked,token:channel.token_stored&&!channel.replaceToken?"":token.value})
if(channel.token_stored&&channel.replaceToken&&!payload.token)payload.clear_token=true
token.value=""
bridgeCall("notifyChannels.save",[payload]).then((saved)=>{state.editing=null;say(saved.enabled?"Saved. Messages go to "+saved.host+".":"Saved. The channel is off, nothing is sent.",false);return reload()}).catch((error)=>{say(failure(error),true);renderStatus()})
}))
actions.appendChild(notifyChannelsButton("Cancel","",()=>{state.editing=null;say("",false);render()}))
box.appendChild(actions)
sync()
return box
}
function renderStatus(){
const status=host.querySelector(".notify-status")
if(!status)return
status.textContent=state.status
status.classList.toggle("error",state.statusError)
}
function render(){
const data=state.data||{channels:[]}
host.textContent=""
host.classList.remove("hidden")
host.classList.add("notify-box")
host.appendChild(notifyChannelsElement("div","set-box-title","Channels"))
host.appendChild(notifyChannelsElement("p","set-info",NOTIFY_CHANNEL_INTRO))
const privacy=notifyChannelsElement("div","notify-privacy")
privacy.appendChild(notifyChannelsElement("strong","",data.privacy||NOTIFY_CHANNEL_PRIVACY))
privacy.appendChild(notifyChannelsElement("span","",NOTIFY_CHANNEL_CONTENT))
host.appendChild(privacy)
const list=notifyChannelsElement("div","notify-list")
if(!data.channels.length)list.appendChild(notifyChannelsElement("div","notify-empty","No channels. Nothing is sent."))
data.channels.forEach((channel)=>list.appendChild(row(channel)))
host.appendChild(list)
if(state.editing)host.appendChild(form(state.editing))
else{
const add=notifyChannelsButton("Add channel","",()=>{state.editing=Object.assign(notifyChannelsBlank(),{replaceToken:true});say("",false);render()})
add.disabled=data.channels.length>=(data.max||10)
const bar=notifyChannelsElement("div","set-row")
bar.appendChild(add)
host.appendChild(bar)
}
host.appendChild(notifyChannelsElement("div","set-status notify-status",""))
renderStatus()
}
return reload().catch(()=>{host.classList.add("hidden");return false})
}
if(typeof module!=="undefined"&&module.exports)module.exports={notifyChannelsHost,notifyChannelsPlainHttp,notifyChannelsLastText,notifyChannelsBlank,notifyChannelsPayload,notifyChannelsMount}
