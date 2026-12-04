const fs=require("fs"),path=require("path")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
const toasts=[]
const PREVIEW="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
const PNG=Buffer.from(PREVIEW.split(",")[1],"base64")
let tokenCount=0
let sendAnswer=null
const bridge={
file_stage_open:(room,name,size)=>{tokenCount+=1;return {token:"tok"+tokenCount,name}},
file_stage_write:(token,b64)=>({written:Buffer.from(b64,"base64").length}),
file_stage_close:(token)=>({token,name:token==="tok2"?"shot.png":"notes.txt",size:5,mime:token==="tok2"?"image/png":"text/plain",type_label:token==="tok2"?"PNG":"Text",executable:false,warning:"",preview:token==="tok2"?PREVIEW:""}),
file_stage_paste:(room,b64)=>({token:"paste1",name:"Screenshot 2026-12-05 10-00-00.png",size:Buffer.from(b64,"base64").length,mime:"image/png",type_label:"PNG",executable:false,warning:"",preview:PREVIEW}),
file_stage_dropped:()=>({items:[{token:"native1",name:"scan.xml",size:12,mime:"text/plain",type_label:"Text",preview:""}],refused:[{name:"loot",reason:"Folders are not sent. Drop the files inside it."}]}),
file_send_staged:(room,tokens)=>sendAnswer||{sent:tokens.map((token)=>({uid:"f_"+token})),failed:[]},
file_discard_staged:(tokens)=>({removed:tokens.length})
}
global.bridgeResolve=(name)=>name.indexOf("teamchat.")===0?{fn:()=>null}:null
global.bridgeCall=(name,args)=>{calls.push([name,args||[]]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing "+name))}
global.showToast=(text,type)=>toasts.push([text,type])
global.btoa=(text)=>Buffer.from(text,"binary").toString("base64")
const cards=[]
global.LoyaProfileCard={open:(settings)=>{
let open=true
const actions={}
;(settings.actions||[]).forEach((action)=>{actions[action.id]=Object.assign({},action)})
const card={settings,body:settings.body,actions,status:"",busy:false,isOpen:()=>open,setBusy(flag){card.busy=flag},setStatus(text){card.status=text},close:(reason)=>{if(!open)return;open=false;if(typeof settings.onClose==="function")settings.onClose(reason)},click(id){const handled=settings.onAction(id,card);if(id==="cancel"&&handled!==false)card.close("action")}}
cards.push(card)
return card
}}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const {LoyaTeamChatShare}=require(path.join(ROOT,"UI","js","components","team-chat-share.js"))
global.LoyaTeamChatShare=LoyaTeamChatShare
const {LoyaTeamChatDrop}=require(path.join(ROOT,"UI","js","components","team-chat-drop.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const flush=async()=>{for(let i=0;i<30;i++)await new Promise((resolve)=>setImmediate(resolve))}
const named=(name)=>calls.filter((call)=>call[0]==="teamchat."+name)
const reset=()=>{calls.length=0;toasts.length=0;cards.length=0;tokenCount=0;sendAnswer=null}
const fileItem=(file)=>({kind:"file",type:file.type,getAsFile:()=>file,webkitGetAsEntry:()=>({name:file.name,isDirectory:false})})
const folderItem=(name)=>({kind:"file",type:"",getAsFile:()=>new File([],name),webkitGetAsEntry:()=>({name,isDirectory:true})})
const dragEvent=(type,items,extra)=>dom.makeEvent(type,Object.assign({dataTransfer:{types:["Files"],items:items||[],files:(items||[]).map((item)=>item.getAsFile()),dropEffect:""}},extra||{}))
const ops={uid:"room_ops",kind:"adhoc",name:"Ops room",members:[]}
const lee={uid:"dm_lee",kind:"direct",peer_label:"Lee laptop",peer_device:"tc_lee",members:[]}
;(async()=>{
LoyaTeamChat.state.rooms=[ops,lee]
LoyaTeamChat.state.settings={file_max_mb:1,file_max_mb_limit:200}
check("overlay: chat off says so",LoyaTeamChatDrop.overlayState({enabled:false,room:ops}).ok===false&&LoyaTeamChatDrop.overlayState({enabled:false,room:ops}).text===LoyaTeamChatDrop.OFF_TEXT)
check("overlay: no room open says so",LoyaTeamChatDrop.overlayState({enabled:true,room:null}).text===LoyaTeamChatDrop.NO_ROOM_TEXT)
check("overlay: locked and left rooms refuse",LoyaTeamChatDrop.overlayState({enabled:true,locked:true,room:ops}).ok===false&&LoyaTeamChatDrop.overlayState({enabled:true,room:{name:"Gone",left_at:"2026-12-01"}}).ok===false)
const ready=LoyaTeamChatDrop.overlayState({enabled:true,room:ops})
check("overlay: an open room names the target",ready.ok&&ready.text+ready.target==="Drop to send to # Ops room")
check("overlay: a direct room names the person",LoyaTeamChatDrop.overlayState({enabled:true,room:lee}).target==="Lee laptop")
check("limit: comes from file_max_mb and is clamped",LoyaTeamChatDrop.capBytes({file_max_mb:1})===1048576&&LoyaTeamChatDrop.capBytes({})===50*1048576&&LoyaTeamChatDrop.capBytes({file_max_mb:900,file_max_mb_limit:200})===200*1048576&&LoyaTeamChatDrop.capText(1048576)==="Larger than the 1 MB file limit.")
const small=new File(["hello"],"notes.txt",{type:"text/plain"})
const big=new File([Buffer.alloc(1048577)],"dump.bin")
check("refusal: folders, empty and too big files get a clear line",LoyaTeamChatDrop.refusal({folder:true,name:"loot"},1048576)===LoyaTeamChatDrop.FOLDER_TEXT&&LoyaTeamChatDrop.refusal({file:new File([],"e.txt"),name:"e.txt"},1048576)==="The file is empty."&&LoyaTeamChatDrop.refusal({file:big,name:"dump.bin"},1048576)==="Larger than the 1 MB file limit."&&LoyaTeamChatDrop.refusal({file:small,name:"notes.txt"},1048576)==="")
const entries=LoyaTeamChatDrop.droppedEntries({items:[fileItem(small),folderItem("loot")],files:[small]})
check("entries: a dropped folder is marked as a folder",entries.length===2&&entries[0].file===small&&!entries[0].folder&&entries[1].folder&&entries[1].name==="loot")
check("entries: plain file lists still work",LoyaTeamChatDrop.droppedEntries({files:[small]}).length===1)
const shot=new File([PNG],"image.png",{type:"image/png"})
check("paste: an image alone is taken",LoyaTeamChatDrop.pastedImage({types:["Files"],items:[{kind:"file",type:"image/png",getAsFile:()=>shot}]})===shot)
check("paste: text keeps today's behaviour",LoyaTeamChatDrop.pastedImage({types:["text/plain","Files"],items:[{kind:"file",type:"image/png",getAsFile:()=>shot}]})===null&&LoyaTeamChatDrop.pastedImage({types:["text/plain"],items:[{kind:"string",type:"text/plain"}]})===null)
check("paste: a non image file is left alone",LoyaTeamChatDrop.pastedImage({types:["Files"],items:[{kind:"file",type:"application/pdf",getAsFile:()=>small}]})===null)
check("base64 matches node",LoyaTeamChatDrop.base64(new Uint8Array(PNG))===PNG.toString("base64"))
const host=doc.createElement("div")
doc.body.append(host)
let openRoom=""
const drop=LoyaTeamChatDrop.attach(host,{room:()=>openRoom})
const overlay=drop.element
LoyaTeamChat.state.enabled=false
openRoom="room_ops"
reset()
const enterOff=dragEvent("dragenter",[fileItem(small)])
host.dispatchEvent(enterOff)
const overOff=dragEvent("dragover",[fileItem(small)])
host.dispatchEvent(overOff)
check("off: the overlay shows why",drop.visible()&&overlay.classList.contains("tchat-drop-blocked")&&overlay.textContent===LoyaTeamChatDrop.OFF_TEXT&&overOff.dataTransfer.dropEffect==="none"&&overOff.defaultPrevented)
const dropOff=dragEvent("drop",[fileItem(small)])
host.dispatchEvent(dropOff)
await flush()
check("off: a drop does nothing",dropOff.defaultPrevented&&calls.length===0&&cards.length===0&&!drop.visible())
LoyaTeamChat.state.enabled=true
openRoom=""
host.dispatchEvent(dragEvent("dragenter",[fileItem(small)]))
check("no room: the overlay asks for a room",drop.visible()&&overlay.textContent===LoyaTeamChatDrop.NO_ROOM_TEXT)
host.dispatchEvent(dragEvent("drop",[fileItem(small)]))
await flush()
check("no room: a drop does nothing",calls.length===0&&cards.length===0)
openRoom="room_ops"
host.dispatchEvent(dragEvent("dragenter",[fileItem(small)]))
const over=dragEvent("dragover",[fileItem(small)])
host.dispatchEvent(over)
check("room open: Drop to send to # room with the room in bold",drop.visible()&&!overlay.classList.contains("tchat-drop-blocked")&&overlay.textContent==="Drop to send to # Ops room"&&overlay.querySelector("strong.tchat-drop-room").textContent==="# Ops room"&&over.dataTransfer.dropEffect==="copy")
LoyaTeamChat.state.enabled=false
const overChanged=dragEvent("dragover",[fileItem(small)])
host.dispatchEvent(overChanged)
check("mid drag: the overlay follows a state change",overlay.textContent===LoyaTeamChatDrop.OFF_TEXT&&overChanged.dataTransfer.dropEffect==="none")
LoyaTeamChat.state.enabled=true
host.dispatchEvent(dragEvent("dragover",[fileItem(small)]))
check("mid drag: and back again",overlay.textContent==="Drop to send to # Ops room")
host.dispatchEvent(dragEvent("dragenter",[fileItem(small)]))
host.dispatchEvent(dragEvent("dragleave",[fileItem(small)]))
check("leave: a child leave keeps the overlay",drop.visible())
host.dispatchEvent(dragEvent("dragleave",[fileItem(small)]))
check("leave: the last leave hides it",!drop.visible())
const textDrag=dom.makeEvent("dragenter",{dataTransfer:{types:["text/plain"],items:[],files:[]}})
host.dispatchEvent(textDrag)
check("text drags are not files and show nothing",!drop.visible()&&!textDrag.defaultPrevented)
reset()
const pngFile=new File([PNG],"shot.png",{type:"image/png"})
host.dispatchEvent(dragEvent("drop",[fileItem(small),fileItem(pngFile),folderItem("loot"),fileItem(big)]))
await flush()
check("drop: files are staged as bytes, never as a path",named("file_stage_open").length===2&&named("file_stage_open").every((call)=>call[1][0]==="room_ops"&&call[1].length===3&&typeof call[1][2]==="number")&&named("file_stage_write").length===2&&named("file_stage_close").length===2)
check("drop: the bytes sent are the file bytes",Buffer.from(named("file_stage_write")[1][1][1],"base64").equals(PNG))
check("drop: refused files are not read or staged",!named("file_stage_open").some((call)=>call[1][1]==="dump.bin"||call[1][1]==="loot"))
check("drop: nothing is sent before the click",named("file_send_staged").length===0&&cards.length===1)
const card=cards[0]
const text=card.body.textContent
check("card: room in bold, names and sizes",card.settings.title==="Send 2 files"&&card.body.querySelector("strong.tchat-send-room").textContent==="# Ops room"&&/notes\.txt/.test(text)&&/shot\.png/.test(text)&&/5 B/.test(text))
const previews=card.body.querySelectorAll("img.tchat-send-preview")
check("card: the image has a preview from the re-encoded data",previews.length===1&&previews[0].src===PREVIEW&&previews[0].alt==="Preview of shot.png")
check("card: folder and too big files show a clear line",card.body.querySelectorAll(".tchat-send-refused").length===2&&text.indexOf(LoyaTeamChatDrop.FOLDER_TEXT)>=0&&text.indexOf("Larger than the 1 MB file limit.")>=0)
check("card: Send and Cancel, focus on Cancel",card.actions.send&&card.actions.send.disabled===false&&card.actions.cancel&&card.settings.initialFocus==='[data-action="cancel"]')
card.click("send")
await flush()
check("send: the click sends the staged tokens to the room",named("file_send_staged").length===1&&JSON.stringify(named("file_send_staged")[0][1])===JSON.stringify(["room_ops",["tok1","tok2"]])&&!card.isOpen()&&toasts.some((toast)=>toast[1]==="success"&&/2 files offered/.test(toast[0])))
check("send: a sent card does not discard",named("file_discard_staged").length===0)
reset()
host.dispatchEvent(dragEvent("drop",[fileItem(small)]))
await flush()
cards[0].click("cancel")
await flush()
check("cancel: staged files are discarded and nothing is sent",named("file_send_staged").length===0&&named("file_discard_staged").length===1&&JSON.stringify(named("file_discard_staged")[0][1])===JSON.stringify([["tok1"]]))
reset()
sendAnswer=Promise.reject(new Error("You are no longer in this room."))
sendAnswer.catch(()=>null)
host.dispatchEvent(dragEvent("drop",[fileItem(small)]))
await flush()
cards[0].click("send")
await flush()
check("send error: the card stays with the reason",cards[0].isOpen()&&cards[0].status==="You are no longer in this room."&&cards[0].busy===false)
reset()
host.dispatchEvent(dragEvent("drop",[folderItem("loot")]))
await flush()
check("only a folder: no staging, a card that cannot send",calls.length===0&&cards.length===1&&cards[0].actions.send.disabled===true&&cards[0].settings.title==="Nothing to send"&&cards[0].body.textContent.indexOf(LoyaTeamChatDrop.FOLDER_TEXT)>=0)
reset()
const large=new File([Buffer.alloc(LoyaTeamChatDrop.PART_BYTES+10,7)],"large.bin")
LoyaTeamChat.state.settings={file_max_mb:5}
host.dispatchEvent(dragEvent("drop",[fileItem(large)]))
await flush()
check("large: read in parts",named("file_stage_write").length===2&&Buffer.from(named("file_stage_write")[1][1][1],"base64").length===10)
LoyaTeamChat.state.settings={file_max_mb:1}
reset()
global.loyaDropHasFiles=(event)=>{const types=event.dataTransfer.types;return types.indexOf("Files")>=0||types.indexOf("text/uri-list")>=0}
host.dispatchEvent(dom.makeEvent("drop",{dataTransfer:{types:["text/uri-list"],items:[],files:[]}}))
await flush()
check("linux: an empty file list asks the native drop capture",named("file_stage_dropped").length===1&&JSON.stringify(named("file_stage_dropped")[0][1])===JSON.stringify(["room_ops"])&&cards.length===1&&/scan\.xml/.test(cards[0].body.textContent)&&/Folders are not sent/.test(cards[0].body.textContent))
delete global.loyaDropHasFiles
reset()
const pasteEvent=(types,items)=>dom.makeEvent("paste",{clipboardData:{types,items}})
const textPaste=pasteEvent(["text/plain"],[{kind:"string",type:"text/plain"}])
check("paste text: default kept",LoyaTeamChatDrop.onPaste("room_ops",textPaste)===null&&!textPaste.defaultPrevented&&calls.length===0)
const imagePaste=pasteEvent(["Files"],[{kind:"file",type:"image/png",getAsFile:()=>shot}])
await LoyaTeamChatDrop.onPaste("room_ops",imagePaste)
await flush()
check("paste image: PNG bytes go to the paste bridge",imagePaste.defaultPrevented&&named("file_stage_paste").length===1&&Buffer.from(named("file_stage_paste")[0][1][1],"base64").equals(PNG)&&named("file_stage_paste")[0][1][0]==="room_ops")
check("paste image: confirm card with the screenshot preview",cards.length===1&&cards[0].settings.title==="Send a file"&&cards[0].body.querySelectorAll("img.tchat-send-preview").length===1&&named("file_send_staged").length===0)
reset()
const hugeShot=new File([PNG,Buffer.alloc(1048576)],"big.png",{type:"image/png"})
await LoyaTeamChatDrop.onPaste("room_ops",pasteEvent(["Files"],[{kind:"file",type:"image/png",getAsFile:()=>hugeShot}]))
await flush()
check("paste too big: refused before the bridge",named("file_stage_paste").length===0&&cards.length===1&&cards[0].actions.send.disabled===true&&cards[0].body.textContent.indexOf("Larger than the 1 MB file limit.")>=0)
reset()
const jpeg=new File([Buffer.from([255,216,255,224])],"photo.jpg",{type:"image/jpeg"})
await LoyaTeamChatDrop.onPaste("room_ops",pasteEvent(["Files"],[{kind:"file",type:"image/jpeg",getAsFile:()=>jpeg}]))
await flush()
check("paste non PNG without a converter: refused with a line",named("file_stage_paste").length===0&&cards.length===1&&/PNG/.test(cards[0].body.textContent))
reset()
LoyaTeamChat.state.enabled=false
await LoyaTeamChatDrop.onPaste("room_ops",pasteEvent(["Files"],[{kind:"file",type:"image/png",getAsFile:()=>shot}]))
await flush()
check("paste while chat is off: says why, sends nothing",calls.length===0&&cards.length===0&&toasts.some((toast)=>toast[0]===LoyaTeamChatDrop.OFF_TEXT))
LoyaTeamChat.state.enabled=true
drop.detach()
check("detach removes the overlay",!host.contains(overlay))
const source=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const dropSource=source("UI","js","components","team-chat-drop.js")
const used=Array.from(new Set((dropSource.match(/chat\.call\("([a-z_]+)"/g)||[]).map((text)=>text.slice(11,-1)))).sort()
check("drop code calls only the staging bridge",JSON.stringify(used)===JSON.stringify(["file_discard_staged","file_send_staged","file_stage_close","file_stage_dropped","file_stage_open","file_stage_paste","file_stage_write"]))
check("drop code never reads a native path",!/pywebviewFullPath|\.path\b|file_offer/.test(dropSource))
check("sidebar and tab: the drawer root takes drops",/view\.drop=LoyaTeamChatDrop\.attach\(view\.root,\{room:\(\)=>view\.open&&!view\.offline\?view\.room:""\}\)/.test(source("UI","js","components","team-chat-drawer.js")))
check("project tab: its room takes drops and lets go",/LoyaTeamChatDrop\.attach\(host,\{room:\(\)=>messages\?roomUid:""\}\)/.test(source("UI","js","components","team-chat-project-tab.js"))&&/if\(drop\)drop\.detach\(\)/.test(source("UI","js","components","team-chat-project-tab.js")))
check("message box: paste goes through the drop module",/input\.addEventListener\("paste",\(event\)=>\{if\(typeof LoyaTeamChatDrop!=="undefined"\)LoyaTeamChatDrop\.onPaste\(roomUid,event\)\}\)/.test(source("UI","js","components","team-chat-messages.js")))
check("main window loads the drop module",source("UI","windows","main.html").indexOf('<script src="../js/components/team-chat-drop.js"></script>')>0)
const css=source("UI","css","team-chat.css")
check("css: overlay and card rules exist and stay WebKitGTK safe",/\.tchat-drop \{[^}]*pointer-events: none;/.test(css)&&/\.tchat-send-preview \{/.test(css)&&!/:has\(|color-mix|@container|backdrop-filter|@media/.test(css))
console.log((failed?"FAIL":"PASS")+" team_chat_drop: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
})()
