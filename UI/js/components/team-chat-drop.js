const LoyaTeamChatDrop=(()=>{
const PART_BYTES=2*1048576
const DEFAULT_MB=50
const LIMIT_MB=200
const PNG_TYPE="image/png"
const PASTE_NAME="Pasted image"
const FOLDER_TEXT="Folders are not sent. Drop the files inside it."
const EMPTY_TEXT="The file is empty."
const NOTHING_TEXT="Nothing could be read from this drop. Folders are not sent, drop the files inside."
const OFF_TEXT="Team chat is off. Turn it on to send files."
const LOCKED_TEXT="LOYA NG is locked."
const NO_ROOM_TEXT="Open a room first, then drop the files on it."
const LEFT_TEXT="You are no longer in this room."
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function capBytes(settings){
const wanted=Math.floor(Number(settings&&settings.file_max_mb)||DEFAULT_MB)
const limit=Math.floor(Number(settings&&settings.file_max_mb_limit)||LIMIT_MB)
return Math.max(1,Math.min(wanted,limit))*1048576
}
function capText(cap){return "Larger than the "+Math.max(1,Math.floor(cap/1048576))+" MB file limit."}
function roomLabel(room){
const chat=core()
if(!room)return ""
const name=chat.roomName(room)
return room.kind==="direct"?name:"# "+name
}
function overlayState(options){
const settings=options||{}
if(!settings.enabled)return {ok:false,text:OFF_TEXT,target:""}
if(settings.locked)return {ok:false,text:LOCKED_TEXT,target:""}
const room=settings.room
if(!room)return {ok:false,text:NO_ROOM_TEXT,target:""}
if(room.left||room.left_at)return {ok:false,text:LEFT_TEXT,target:""}
return {ok:true,text:"Drop to send to ",target:roomLabel(room)}
}
function stateFor(roomUid){
const chat=core()
const uid=String(roomUid||"")
const room=uid?chat.roomByUid(uid)||{uid,kind:"adhoc",name:"this room"}:null
return overlayState({enabled:!!chat.state.enabled,locked:chat.locked(),room})
}
function hasFiles(event){
if(typeof loyaDropHasFiles==="function")return loyaDropHasFiles(event)
const types=Array.from((event&&event.dataTransfer&&event.dataTransfer.types)||[])
return types.indexOf("Files")>=0
}
function droppedEntries(transfer){
if(!transfer)return []
const items=Array.from(transfer.items||[]).filter((item)=>item&&item.kind==="file")
if(items.length)return items.map((item)=>{
const entry=typeof item.webkitGetAsEntry==="function"?item.webkitGetAsEntry():null
const file=typeof item.getAsFile==="function"?item.getAsFile():null
return {file,name:String((entry&&entry.name)||(file&&file.name)||"file"),folder:!!(entry&&entry.isDirectory)}
}).filter((entry)=>entry.file||entry.folder)
return Array.from(transfer.files||[]).map((file)=>({file,name:String(file.name||"file"),folder:false}))
}
function refusal(entry,cap){
if(!entry||entry.folder)return FOLDER_TEXT
const size=Number(entry.file&&entry.file.size)
if(!(size>0))return EMPTY_TEXT
if(size>cap)return capText(cap)
return ""
}
function pastedImage(transfer){
if(!transfer)return null
const types=Array.from(transfer.types||[])
if(types.indexOf("text/plain")>=0)return null
const item=Array.from(transfer.items||[]).find((entry)=>entry&&entry.kind==="file"&&String(entry.type||"").indexOf("image/")===0)
return item&&typeof item.getAsFile==="function"?item.getAsFile():null
}
function base64(bytes){
let text=""
const step=0x8000
for(let index=0;index<bytes.length;index+=step)text+=String.fromCharCode.apply(null,bytes.subarray(index,index+step))
return btoa(text)
}
function readBytes(blob){
if(blob&&typeof blob.arrayBuffer==="function")return blob.arrayBuffer().then((buffer)=>new Uint8Array(buffer))
return new Promise((resolve,reject)=>{
const reader=new FileReader()
reader.onload=()=>resolve(new Uint8Array(reader.result))
reader.onerror=()=>reject(new Error("The file could not be read."))
reader.readAsArrayBuffer(blob)
})
}
function pngBytes(file){
if(!file)return Promise.reject(new Error("Only images can be pasted."))
if(file.type===PNG_TYPE)return readBytes(file)
if(typeof createImageBitmap!=="function"||typeof document==="undefined")return Promise.reject(new Error("This image could not be turned into a PNG."))
return createImageBitmap(file).then((bitmap)=>new Promise((resolve,reject)=>{
const canvas=document.createElement("canvas")
canvas.width=bitmap.width
canvas.height=bitmap.height
canvas.getContext("2d").drawImage(bitmap,0,0)
canvas.toBlob((blob)=>{if(blob)resolve(readBytes(blob));else reject(new Error("This image could not be turned into a PNG."))},PNG_TYPE)
}))
}
function stageFile(roomUid,file){
const chat=core()
return chat.call("file_stage_open",[roomUid,file.name,file.size]).then((opened)=>{
let offset=0
const next=()=>{
if(offset>=file.size)return chat.call("file_stage_close",[opened.token])
const part=file.slice(offset,offset+PART_BYTES)
offset+=PART_BYTES
return readBytes(part).then((bytes)=>chat.call("file_stage_write",[opened.token,base64(bytes)])).then(next)
}
return next().catch((error)=>{chat.call("file_discard_staged",[[opened.token]]).catch(()=>null);throw error})
})
}
function stageAll(roomUid,entries,cap){
const chat=core()
const items=[]
const refused=[]
return entries.reduce((chain,entry)=>chain.then(()=>{
const reason=refusal(entry,cap)
if(reason){refused.push({name:entry.name,reason});return null}
return stageFile(roomUid,entry.file).then((view)=>{items.push(view)}).catch((error)=>{refused.push({name:entry.name,reason:chat.errorText(error,"The file could not be read.")})})
}),Promise.resolve()).then(()=>({items,refused}))
}
function itemRow(item){
const chat=core()
const row=chat.el("li","tchat-send-item")
const url=typeof LoyaTeamChatShare!=="undefined"?LoyaTeamChatShare.safeImageUrl(item.preview):null
if(url){
const preview=chat.el("img","tchat-send-preview")
preview.alt="Preview of "+item.name
preview.src=url
row.append(preview)
}else{
const icon=chat.icon(item.executable?"warning":"file")
icon.classList.add("tchat-send-icon")
row.append(icon)
}
const text=chat.el("div","tchat-send-text")
text.append(chat.el("strong","tchat-send-name",item.name),chat.el("span","tchat-muted",chat.sizeText(item.size)+", "+(item.executable?"Executable":item.type_label||"File")))
if(item.warning)text.append(chat.el("span","tchat-problem-text",item.warning))
row.append(text)
return row
}
function refusedRow(item){
const chat=core()
const row=chat.el("li","tchat-send-item tchat-send-refused")
const icon=chat.icon("close")
icon.classList.add("tchat-send-icon")
const text=chat.el("div","tchat-send-text")
if(item.name)text.append(chat.el("strong","tchat-send-name",item.name))
text.append(chat.el("span","tchat-problem-text",item.reason))
row.append(icon,text)
return row
}
function sentText(count){return count===1?"File offered. It moves only when the others accept it.":count+" files offered. They move only when the others accept them."}
function openConfirm(roomUid,staged){
const chat=core()
if(typeof LoyaProfileCard==="undefined")return null
const room=chat.roomByUid(roomUid)
const items=(staged&&Array.isArray(staged.items)?staged.items:[]).filter((item)=>item&&item.token)
const refused=staged&&Array.isArray(staged.refused)?staged.refused.slice():[]
if(!items.length&&!refused.length)refused.push({name:"",reason:NOTHING_TEXT})
const tokens=items.map((item)=>item.token)
const body=chat.el("div","tchat-dialog tchat-send-files")
const lead=chat.el("p","tchat-send-to")
lead.append(chat.el("span","",items.length?"Send to ":"Nothing to send to "),chat.el("strong","tchat-send-room",roomLabel(room)||"this room"))
const list=chat.el("ul","tchat-send-list")
list.setAttribute("aria-label","Files to send")
items.forEach((item)=>list.append(itemRow(item)))
refused.forEach((item)=>list.append(refusedRow(item)))
body.append(lead,list)
if(items.length)body.append(chat.el("p","tchat-muted","The others see the name and size first. A file moves only when they accept it, and LOYA NG never opens it for them."))
let sent=false
const discard=()=>{if(!sent&&tokens.length)chat.call("file_discard_staged",[tokens]).catch(()=>null)}
const send=(card)=>{
card.setBusy(true)
chat.call("file_send_staged",[roomUid,tokens]).then((result)=>{
sent=true
const done=result&&Array.isArray(result.sent)?result.sent.length:0
const failed=result&&Array.isArray(result.failed)?result.failed:[]
card.close("action")
if(failed.length)chat.say(sentText(done)+" Not sent: "+failed.map((item)=>(item.name?item.name+": ":"")+item.reason).join(" "),"error")
else chat.say(sentText(done),"success")
}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The files were not sent."),"error")})
}
const title=items.length>1?"Send "+items.length+" files":items.length?"Send a file":"Nothing to send"
return LoyaProfileCard.open({title,icon:"upload",size:"md",className:"tchat-card-dialog tchat-send-card",body,initialFocus:'[data-action="cancel"]',onClose:()=>discard(),actions:[{id:"cancel",label:items.length?"Cancel":"Close",kind:"ghost"},{id:"send",label:"Send",kind:"primary",icon:"send",disabled:!items.length}],onAction:(id,card)=>{if(id==="send"){send(card);return false}return undefined}})
}
function dropFiles(roomUid,event){
const chat=core()
const transfer=event&&event.dataTransfer
const entries=droppedEntries(transfer)
const cap=capBytes(chat.state.settings)
if(entries.length)return stageAll(roomUid,entries,cap).then((staged)=>openConfirm(roomUid,staged))
if(!hasFiles(event))return Promise.resolve(null)
return chat.call("file_stage_dropped",[roomUid]).then((staged)=>openConfirm(roomUid,staged||{})).catch((error)=>{chat.say(chat.errorText(error,"The files could not be read."),"error");return null})
}
function pasteImage(roomUid,file){
const chat=core()
const state=stateFor(roomUid)
if(!state.ok){chat.say(state.text,"info");return Promise.resolve(null)}
const cap=capBytes(chat.state.settings)
return pngBytes(file).then((bytes)=>{
if(bytes.length>cap)return {items:[],refused:[{name:PASTE_NAME,reason:capText(cap)}]}
return chat.call("file_stage_paste",[roomUid,base64(bytes)]).then((view)=>({items:[view],refused:[]}))
}).catch((error)=>({items:[],refused:[{name:PASTE_NAME,reason:chat.errorText(error,"The image could not be read.")}]})).then((staged)=>openConfirm(roomUid,staged))
}
function onPaste(roomUid,event){
const file=pastedImage(event&&event.clipboardData)
if(!file)return null
event.preventDefault()
return pasteImage(roomUid,file)
}
function attach(element,options){
const chat=core()
if(!chat||!element)return {element:null,state:()=>null,detach(){}}
const settings=options||{}
const roomOf=typeof settings.room==="function"?settings.room:()=>""
const overlay=chat.el("div","tchat-drop hidden")
overlay.setAttribute("aria-hidden","true")
const label=chat.el("p","tchat-drop-text")
overlay.append(chat.icon("upload"),label)
let depth=0
let busy=false
let shown=""
const keyOf=(state)=>(state.ok?"ok":"no")+"|"+state.text+"|"+state.target
const current=()=>{const uid=String(roomOf()||"");return {uid,state:stateFor(uid)}}
const show=(state)=>{
if(overlay.parentNode!==element)element.append(overlay)
shown=keyOf(state)
label.textContent=""
if(state.ok)label.append(chat.el("span","",state.text),chat.el("strong","tchat-drop-room",state.target))
else label.textContent=state.text
overlay.classList.toggle("tchat-drop-blocked",!state.ok)
overlay.classList.remove("hidden")
}
const hide=()=>{depth=0;if(!busy)overlay.classList.add("hidden")}
const onEnter=(event)=>{
if(!hasFiles(event)||busy)return
event.preventDefault()
depth+=1
show(current().state)
}
const onOver=(event)=>{
if(!hasFiles(event))return
event.preventDefault()
const state=current().state
if(event.dataTransfer)event.dataTransfer.dropEffect=state.ok&&!busy?"copy":"none"
if(!busy&&(overlay.classList.contains("hidden")||shown!==keyOf(state)))show(state)
}
const onLeave=(event)=>{
if(!hasFiles(event))return
depth=Math.max(0,depth-1)
if(!depth)hide()
}
const onDrop=(event)=>{
if(!hasFiles(event))return
event.preventDefault()
event.stopPropagation()
const {uid,state}=current()
hide()
if(!state.ok||busy)return null
busy=true
show({ok:true,text:"Reading the files for ",target:state.target})
overlay.classList.add("tchat-drop-busy")
const done=()=>{busy=false;overlay.classList.remove("tchat-drop-busy");overlay.classList.add("hidden")}
return dropFiles(uid,event).catch((error)=>{chat.say(chat.errorText(error,"The files could not be read."),"error");return null}).then((card)=>{done();return card})
}
const onAnywhere=()=>hide()
element.addEventListener("dragenter",onEnter)
element.addEventListener("dragover",onOver)
element.addEventListener("dragleave",onLeave)
element.addEventListener("drop",onDrop)
if(typeof document!=="undefined"){document.addEventListener("drop",onAnywhere,true);document.addEventListener("dragend",onAnywhere,true)}
return {
element:overlay,
state:()=>current().state,
visible:()=>!overlay.classList.contains("hidden"),
detach(){
element.removeEventListener("dragenter",onEnter)
element.removeEventListener("dragover",onOver)
element.removeEventListener("dragleave",onLeave)
element.removeEventListener("drop",onDrop)
if(typeof document!=="undefined"){document.removeEventListener("drop",onAnywhere,true);document.removeEventListener("dragend",onAnywhere,true)}
overlay.remove()
}
}
}
return {PART_BYTES,FOLDER_TEXT,OFF_TEXT,NO_ROOM_TEXT,NOTHING_TEXT,capBytes,capText,roomLabel,overlayState,stateFor,droppedEntries,refusal,pastedImage,base64,pngBytes,stageFile,stageAll,openConfirm,dropFiles,pasteImage,onPaste,attach}
})()
if(typeof window!=="undefined")window.LoyaTeamChatDrop=LoyaTeamChatDrop
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatDrop}
