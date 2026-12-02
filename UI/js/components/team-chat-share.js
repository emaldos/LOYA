const LoyaTeamChatShare=(()=>{
const KINDS={
profiles:{label:"Profiles",one:"profile",many:"profiles",source:"profiles.list",args:[]},
notes:{label:"Notes",one:"note",many:"notes",source:"notes.list",args:[false]},
commands:{label:"Commands",one:"command",many:"commands",source:"commands.list",args:[false]},
chains:{label:"Chains",one:"chain",many:"chains",source:"playbooks.list",args:[false]},
findings:{label:"Findings",one:"finding",many:"findings",source:"reports.library_list",args:[]},
loot:{label:"Loot",one:"Loot item",many:"Loot items",source:"loot.list",args:[{}]}
}
const KIND_ORDER=["profiles","notes","commands","chains","findings","loot"]
const EXECUTABLE=["exe","dll","msi","ps1","bat","cmd","vbs","js","sh","elf","scr","com","jar","app","run","bin"]
const IMAGE_TYPES=["image/png","image/jpeg","image/gif","image/webp"]
const SHARE_STATE={offered:"Waiting for preview",requested:"Downloading",received:"Ready to preview",previewed:"Previewed",imported:"Imported",dismissed:"Dismissed",refused:"Refused: secrets are not allowed here",failed:"Failed"}
const FILE_STATE={offered:"Waiting",accepted:"Starting",transferring:"Transferring",paused:"Paused, resumes on reconnect",done:"Done",cancelled:"Cancelled",declined:"Declined",failed:"Failed",corrupt:"Checksum failed, discarded"}
const NOTE_DECISIONS=["Skip","Replace","Overwrite"]
const CHAIN_DECISIONS=[["rename","Keep both (rename)"],["skip","Skip"],["replace","Replace"]]
const PROFILE_DECISIONS=[["Merge","Merge into it"],["Replace","Replace it"],["Copy","Keep both (copy)"],["Skip","Skip"]]
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function countsText(counts){
const map=counts&&typeof counts==="object"?counts:{}
const parts=KIND_ORDER.concat(Object.keys(map).filter((key)=>KIND_ORDER.indexOf(key)<0)).filter((key)=>Number(map[key])>0).map((key)=>{const number=Number(map[key]);const kind=KINDS[key];return number+" "+(kind?(number===1?kind.one:kind.many):key)})
return parts.join(", ")
}
function safeImageUrl(value){
const text=String(value||"")
const prefix="data:image/png;base64,"
if(text.indexOf(prefix)!==0)return null
const data=text.slice(prefix.length)
return data.length>0&&/^[A-Za-z0-9+/]+={0,2}$/.test(data)?text:null
}
function extension(name){
const match=/\.([A-Za-z0-9]{1,8})$/.exec(String(name||""))
return match?match[1].toLowerCase():""
}
function isExecutable(file){return !!(file&&(file.executable||EXECUTABLE.indexOf(extension(file.name))>=0))}
function typeText(file){
if(!file)return ""
if(isExecutable(file))return "Executable"
const sniffed=String(file.sniffed||file.kind||"").trim()
if(sniffed)return sniffed.toUpperCase()
const mime=String(file.mime||"")
return mime?mime.split("/").pop().toUpperCase():"Binary"
}
function extensionWarning(file){
if(!file)return ""
if(file.extension_mismatch)return "The name says ."+(extension(file.name)||"nothing")+" but the content looks like "+typeText(file)+"."
return ""
}
function canPreviewImage(file){return !!(file&&file.state==="done"&&!isExecutable(file)&&(file.previewable||IMAGE_TYPES.indexOf(String(file.mime||""))>=0))}
function itemName(kind,row){
if(!row||typeof row!=="object")return ""
if(kind==="commands")return [row.note_name||row.name||"",row.command?String(row.command).slice(0,80):""].filter(Boolean).join(": ")
if(kind==="findings")return row.title||row.name||""
if(kind==="loot")return [row.kind_label||row.kind||"",row.username||row.user||"",row.source||row.service||""].filter(Boolean).join(", ")
return row.name||row.title||row.label||String(row.id||"")
}
function itemRef(kind,row){
if(kind==="commands")return {id:row.id,src:row.src||row.source_table||row.table||""}
return row.uid&&kind==="findings"?row.uid:row.id
}
function shareOf(row){return Object.assign({uid:row.ref_uid||row.uid},row.share||{})}
function fileOf(row){return Object.assign({uid:row.ref_uid||row.uid},row.file||{})}
function shareTitle(row,share){
const chat=core()
const sender=row.own?"You":row.sender_label||chat.peerLabel(row.sender_device)
return sender+" shared "+(share.label||countsText(share.counts)||"items")
}
function shareCard(row){
const chat=core()
let share=shareOf(row)
const element=chat.el("div","tchat-card tchat-share-card")
element.setAttribute("role","group")
const draw=()=>{
element.textContent=""
element.setAttribute("aria-label",shareTitle(row,share))
const top=chat.el("div","tchat-card-top")
top.append(chat.icon(share.kind==="loot"?"key":"users"),chat.el("strong","tchat-card-title",shareTitle(row,share)))
element.append(top)
const meta=[countsText(share.counts),share.size?chat.sizeText(share.size):"",share.secret?"with secrets":"no secrets"].filter(Boolean).join(", ")
element.append(chat.el("span","tchat-muted",meta))
if(share.secret)element.append(chat.el("span","tchat-badge tchat-badge-warn","Loot or secret values inside"))
const stateLine=SHARE_STATE[share.state]||""
if(stateLine&&!(row.own===false&&share.state==="offered"))element.append(chat.el("span","tchat-card-state",row.own&&share.state==="offered"?"Sent, waiting for the others":stateLine))
if(!row.own&&["offered","received","previewed"].indexOf(share.state||"offered")>=0){
const actions=chat.el("div","tchat-card-actions")
actions.append(chat.button("Preview import","tchat-primary tchat-small",()=>openPreview(share,row,(patch)=>update(patch)),{icon:"search"}),chat.button("Dismiss","tchat-small",()=>chat.call("share_dismiss",[share.uid]).then(()=>update({state:"dismissed"})).catch((error)=>chat.say(chat.errorText(error,"Could not dismiss it."),"error"))))
element.append(actions)
}
}
const update=(patch)=>{share=Object.assign({},share,patch&&patch.share?patch.share:patch||{});draw()}
draw()
return {element,update}
}
function fileCard(row){
const chat=core()
let file=fileOf(row)
const element=chat.el("div","tchat-card tchat-file-card")
element.setAttribute("role","group")
const draw=()=>{
element.textContent=""
const sender=row.own?"You":row.sender_label||chat.peerLabel(row.sender_device)
element.setAttribute("aria-label",sender+" sent "+(file.name||"a file"))
const top=chat.el("div","tchat-card-top")
top.append(chat.icon("file"),chat.el("strong","tchat-card-title",sender+" sent "+(file.name||"a file")))
element.append(top)
const meta=chat.el("div","tchat-card-meta")
meta.append(chat.el("span","tchat-muted",chat.sizeText(file.size)))
const type=chat.el("span","tchat-badge"+(isExecutable(file)?" tchat-badge-danger":""),typeText(file))
meta.append(type)
element.append(meta)
const warning=extensionWarning(file)
if(warning)element.append(chat.el("span","tchat-problem",warning))
if(isExecutable(file))element.append(chat.el("span","tchat-problem","Executable file. LOYA NG never opens or runs it. Check it before you open it anywhere."))
const total=Math.max(1,Number(file.chunks_total)||0)
const done=Math.max(0,Number(file.chunks_done)||0)
if(["transferring","paused","accepted"].indexOf(file.state)>=0){
const bar=chat.el("progress","tchat-progress")
bar.max=total
bar.value=Math.min(done,total)
bar.setAttribute("aria-label","Transfer of "+(file.name||"the file"))
element.append(bar)
}
const stateLine=FILE_STATE[file.state]||""
if(stateLine&&file.state!=="offered")element.append(chat.el("span","tchat-card-state",stateLine))
const actions=chat.el("div","tchat-card-actions")
if(!row.own&&(file.state||"offered")==="offered"){
actions.append(chat.button("Accept","tchat-primary tchat-small",()=>chat.call("file_accept",[file.uid]).then(()=>update({state:"accepted"})).catch((error)=>chat.say(chat.errorText(error,"The file could not be accepted."),"error")),{icon:"download"}),chat.button("Decline","tchat-small",()=>chat.call("file_cancel",[file.uid]).then(()=>update({state:"declined"})).catch(()=>null)))
}
if(["accepted","transferring","paused"].indexOf(file.state)>=0)actions.append(chat.button("Cancel","tchat-small",()=>chat.call("file_cancel",[file.uid]).then(()=>update({state:"cancelled"})).catch(()=>null)))
if(!row.own&&file.state==="done"){
actions.append(chat.button("Save as","tchat-small",()=>chat.call("file_save",[file.uid]).then((path)=>{if(path)chat.say("Saved.","success")}).catch((error)=>chat.say(chat.errorText(error,"The file could not be saved."),"error")),{icon:"save"}))
if(canPreviewImage(file))actions.append(chat.button("Preview","tchat-small",()=>openImage(file),{icon:"image"}))
}
if(actions.childNodes.length)element.append(actions)
}
const update=(patch)=>{file=Object.assign({},file,patch&&patch.file?patch.file:patch||{});draw()}
draw()
return {element,update}
}
function openImage(file){
const chat=core()
chat.call("file_preview",[file.uid]).then((value)=>{
const url=safeImageUrl(value)
if(!url){chat.say("No preview for this file.","info");return}
const body=chat.el("div","tchat-image-box")
const image=chat.el("img","tchat-image")
image.alt="Preview of "+(file.name||"the image")
image.src=url
body.append(image,chat.el("p","tchat-muted","Re-encoded by LOYA NG. The original bytes are only written by Save as."))
LoyaProfileCard.open({title:file.name||"Image",icon:"image",size:"lg",className:"tchat-card-dialog",body,actions:[{id:"cancel",label:"Close",kind:"ghost"}]})
}).catch((error)=>chat.say(chat.errorText(error,"No preview."),"error"))
}
function decisionSelect(chat,options,value,label){
const select=chat.el("select","tchat-input tchat-decision")
select.setAttribute("aria-label",label)
options.forEach(([key,text])=>{const option=chat.el("option","",text);option.value=key;if(key===value)option.selected=true;select.append(option)})
return select
}
function profileHelpers(){
return {
decisions:typeof PROFILES_IMPORT_DECISIONS!=="undefined"?PROFILES_IMPORT_DECISIONS:PROFILE_DECISIONS,
name:typeof profilesImportName==="function"?profilesImportName:(value)=>String((value&&value.name)||"Profile"),
counts:typeof profilesImportCountsText==="function"?profilesImportCountsText:(counts)=>Object.keys(counts||{}).filter((key)=>counts[key]>0).map((key)=>counts[key]+" "+key).join(", "),
match:typeof profilesImportMatchText==="function"?profilesImportMatchText:(dup)=>"Matches "+String((dup&&dup.existing&&dup.existing.name)||"a profile here"),
result:typeof profilesImportResultText==="function"?profilesImportResultText:resultText
}
}
function resultText(result){
if(!result||typeof result!=="object")return "Done."
const parts=[]
const walk=(value,prefix)=>Object.keys(value).forEach((key)=>{const item=value[key];if(typeof item==="number"&&item>0)parts.push(item+" "+(prefix?prefix+" ":"")+key);else if(Array.isArray(item)&&item.length&&["created","replaced","skipped"].indexOf(key)>=0)parts.push(item.length+" "+(prefix?prefix+" ":"")+key);else if(item&&typeof item==="object"&&!Array.isArray(item)&&["chains","runs"].indexOf(key)>=0)walk(item,key)})
walk(result,"")
return parts.length?parts.join(", "):"Nothing changed."
}
function list(chat,title,items){
const box=chat.el("div","tchat-plan-group")
box.append(chat.el("h4","tchat-plan-title",title))
const ul=chat.el("ul","pf-io-list tchat-plan-list")
items.forEach((item)=>ul.append(item))
box.append(ul)
return box
}
function planItem(chat,name,meta,extra){
const li=chat.el("li","pf-io-item tchat-plan-item")
li.append(chat.el("span","pf-io-item-name",name))
if(meta)li.append(chat.el("span","pf-io-item-meta",meta))
if(extra)li.append(extra)
return li
}
function renderPlan(container,preview){
const chat=core()
const kind=preview.kind
const plan=preview.plan&&typeof preview.plan==="object"?preview.plan:{}
const choices={}
container.textContent=""
container.append(chat.el("p","tchat-muted","From "+(preview.sender_label||"a teammate")+(preview.secret?", with Loot or secret values":", no secret values")+". Nothing changes until you click Import."))
if(kind==="profiles"){
const help=profileHelpers()
const news=(plan.new||[]).map((entry)=>planItem(chat,String(entry.name||"Profile"),help.counts(entry.counts)+"  Create new"))
const dups=(plan.dups||[]).map((dup)=>{choices[dup.index]="Merge";const select=decisionSelect(chat,help.decisions,"Merge","What to do with "+help.name(dup.existing));select.addEventListener("change",()=>{choices[dup.index]=select.value});return planItem(chat,help.name(dup.incoming),help.match(dup),select)})
if(news.length)container.append(list(chat,"New profiles",news))
if(dups.length)container.append(list(chat,"Already in this workspace",dups))
if(!news.length&&!dups.length)container.append(chat.el("p","tchat-muted","The share holds no profiles."))
;(plan.warnings||[]).forEach((warning)=>container.append(chat.el("p","tchat-problem",String(warning))))
return ()=>typeof profilesImportDecisions==="function"?profilesImportDecisions(plan,choices):Object.assign({},choices)
}
if(kind==="notes"||kind==="commands"){
const fresh=(plan.new||[]).concat(plan.new_commands||[])
if(fresh.length)container.append(list(chat,"New "+KINDS[kind].many,fresh.slice(0,200).map((entry)=>planItem(chat,String(entry.name||entry.key||entry.note_name||entry.command||"Item"),""))))
const dups=(plan.dups||[]).map((dup,index)=>{choices[index]="Skip";const select=decisionSelect(chat,NOTE_DECISIONS.map((value)=>[value,value]),"Skip","What to do with "+String(dup.key||dup.existing_key||"this item"));select.addEventListener("change",()=>{choices[index]=select.value});return planItem(chat,String(dup.key||dup.existing_key||"Item"),"Already here",select)})
if(dups.length)container.append(list(chat,"Already here",dups),chat.el("p","tchat-muted","Replace updates the item in place. Overwrite moves the old one to the Recycle Bin first."))
if(plan.invalid)container.append(chat.el("p","tchat-muted",plan.invalid+" invalid or repeated rows are ignored."))
if(!fresh.length&&!dups.length)container.append(chat.el("p","tchat-muted","Nothing to import."))
return ()=>Object.assign({},choices)
}
if(kind==="chains"){
const chains=(plan.chains||[]).map((chain)=>planItem(chat,String(chain.name||"Chain"),(chain.nodes||0)+" steps"+(chain.conflict?", a chain with this name exists":"")))
if(chains.length)container.append(list(chat,"Chains",chains))
const runs=(plan.runs||[]).length
if(runs)container.append(chat.el("p","tchat-muted",runs+" run log"+(runs===1?"":"s")+" included."))
const select=decisionSelect(chat,CHAIN_DECISIONS,"rename","When a chain with the same name exists")
container.append(chat.field("Same name here",select,"Imported chains run only after the normal approval and scope check."))
;(plan.problems||[]).slice(0,20).forEach((problem)=>container.append(chat.el("p","tchat-problem",String(problem&&problem.message?problem.message:problem))))
return ()=>({chains:select.value,runs:"skip"})
}
if(kind==="findings"){
const items=(plan.items||plan.entries||plan.findings||[]).map((item)=>planItem(chat,String(item.title||item.name||"Finding"),item.severity?String(item.severity):""))
container.append(items.length?list(chat,"Findings for the library",items):chat.el("p","tchat-muted",(plan.count||0)+" findings for the library."))
container.append(chat.el("p","tchat-muted","HTML in the findings is cleaned before it is stored."))
return ()=>({})
}
if(kind==="loot"){
const items=(plan.items||[]).map((item)=>planItem(chat,[item.kind_label||item.kind||"Loot",item.username||""].filter(Boolean).join(": "),String(item.source||"")))
container.append(items.length?list(chat,"Loot",items):chat.el("p","tchat-muted","No Loot items."))
container.append(chat.el("p","tchat-muted","Secret values are not shown here. They are stored encrypted on import."))
return ()=>({})
}
container.append(chat.el("p","tchat-muted",countsText(preview.counts)||"Items to import."))
return ()=>({})
}
function openPreview(share,row,onState){
const chat=core()
if(typeof LoyaProfileCard==="undefined")return null
const body=chat.el("div","tchat-dialog tchat-preview")
body.append(chat.el("p","tchat-muted","Getting the data from the sender..."))
let decide=null
let finished=false
const activeKey="share-preview:"+share.uid
let stopWaiting=null
const stop=()=>{if(stopWaiting){stopWaiting();stopWaiting=null}chat.setActive(activeKey,false)}
const card=LoyaProfileCard.open({title:"Preview import",onClose:()=>stop(),subtitle:share.label||countsText(share.counts),icon:"download",size:"lg",className:"tchat-card-dialog pf-io-card",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"import",label:"Import",kind:"primary",disabled:true}],onAction:(id,openCard)=>{
if(id!=="import")return
if(finished){openCard.close("action");return}
const decisions=decide?decide():{}
openCard.setBusy(true)
chat.call("share_apply",[share.uid,decisions]).then((result)=>{
finished=true
openCard.setBusy(false)
body.textContent=""
body.append(chat.el("p","tchat-done",(share.kind==="profiles"?profileHelpers().result(result):resultText(result))))
openCard.setAction("cancel",{hidden:true})
openCard.setAction("import",{label:"Done",disabled:false})
if(typeof onState==="function")onState({state:"imported"})
chat.say("Imported from Team chat.","success")
}).catch((error)=>{openCard.setBusy(false);openCard.setStatus(chat.errorText(error,"The import failed."),"error")})
}})
const problem=(text)=>{stop();if(card.isOpen()){body.textContent="";body.append(chat.el("p","tchat-problem",text))}}
const show=(preview)=>{
stop()
if(!card.isOpen())return
const data=Object.assign({kind:share.kind,label:share.label,counts:share.counts,secret:share.secret,sender_label:row&&row.sender_label},preview||{})
decide=renderPlan(body,data)
card.setAction("import",{disabled:false})
if(typeof onState==="function")onState({state:"previewed"})
}
const ask=(again)=>chat.call("share_preview",[share.uid]).then((preview)=>{
if(!card.isOpen()){stop();return}
if(previewWaiting(preview)){
if(again){problem("The data did not arrive. Try again when the sender is online.");return}
if(typeof onState==="function")onState({state:"requested"})
waitForData()
return
}
show(preview)
}).catch((error)=>problem(chat.errorText(error,"The preview failed.")))
const waitForData=()=>{
if(stopWaiting)return
chat.setActive(activeKey,true)
stopWaiting=chat.on("share_state",(event)=>{
if(!event||event.uid!==share.uid)return
if(event.state==="ready"){stop();ask(true)}
else if(event.state==="failed"){if(typeof onState==="function")onState({state:"failed"});problem("The data did not arrive complete. Ask the sender to share it again.")}
else if(event.state==="dismissed")problem("This share was dismissed.")
})
}
ask(false)
return card
}
function previewWaiting(preview){return !!(preview&&preview.state==="requested"&&!preview.plan)}
function loadItems(kind){
const spec=KINDS[kind]
if(!spec)return Promise.resolve([])
return bridgeCall(spec.source,spec.args).then((rows)=>{
const list=Array.isArray(rows)?rows:rows&&Array.isArray(rows.items)?rows.items:rows&&Array.isArray(rows.rows)?rows.rows:[]
return list.filter((row)=>row&&!row.archived).map((row)=>({ref:itemRef(kind,row),name:itemName(kind,row)||"(no name)"}))
})
}
function openShareDialog(roomUid,kind){
const chat=core()
const spec=KINDS[kind]
if(!spec||typeof LoyaProfileCard==="undefined")return null
const room=chat.roomByUid(roomUid)
const body=chat.el("div","tchat-dialog")
const filter=chat.el("input","tchat-input")
filter.type="search"
filter.placeholder="Filter"
filter.setAttribute("aria-label","Filter "+spec.many)
const box=chat.el("div","tchat-pick-list")
box.setAttribute("role","group")
box.setAttribute("aria-label",spec.label+" to share")
box.append(chat.el("p","tchat-muted","Loading..."))
const secrets=chat.check("Include secret values (only when everyone in the room allows it)",false)
const secretAllowed=!!(room&&room.allow_secrets)
if(kind==="loot"&&!secretAllowed)body.append(chat.el("p","tchat-problem","Loot travels only in a room where Loot and secret values are allowed. Turn it on in the room settings first."))
body.append(filter,box)
if(kind==="profiles")body.append(secrets.box)
body.append(chat.el("p","tchat-muted","The others see the label and counts first. The data moves only when they open Preview import, and nothing is imported without their click."))
const inputs=[]
loadItems(kind).then((items)=>{
box.textContent=""
if(!items.length){box.append(chat.el("p","tchat-muted","Nothing to share."));return}
items.forEach((item)=>{const entry=chat.check(item.name,false);entry.input._ref=item.ref;entry.box.dataset.name=item.name.toLowerCase();inputs.push(entry.input);box.append(entry.box)})
}).catch((error)=>{box.textContent="";box.append(chat.el("p","tchat-problem",chat.errorText(error,"The list could not be loaded.")))})
filter.addEventListener("input",()=>{const query=filter.value.trim().toLowerCase();box.querySelectorAll(".tchat-check").forEach((node)=>node.classList.toggle("hidden",!!query&&String(node.dataset.name||"").indexOf(query)<0))})
const send=(card)=>{
const refs=inputs.filter((input)=>input.checked).map((input)=>input._ref)
if(!refs.length){card.setStatus("Pick at least one item.","error");return}
card.setBusy(true)
chat.call("share_offer",[roomUid,kind,refs,{include_secrets:kind==="loot"||secrets.input.checked}]).then((result)=>{
card.close("action")
const note=result&&result.secrets_left_out?" Secret values were left out: "+result.secrets_left_out:""
chat.say("Shared "+refs.length+" "+(refs.length===1?spec.one:spec.many)+"."+note,note?"info":"success")
}).catch((error)=>{card.setBusy(false);card.setStatus(chat.errorText(error,"The share was not sent."),"error")})
}
return LoyaProfileCard.open({title:"Share "+spec.many,subtitle:"In "+chat.roomName(room),icon:"upload",size:"md",className:"tchat-card-dialog",body,initialFocus:"input[type=search]",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"send",label:"Share",kind:"primary",disabled:kind==="loot"&&!secretAllowed}],onAction:(id,card)=>{if(id==="send")send(card)}})
}
function offerFile(roomUid){
const chat=core()
return chat.call("file_offer",[roomUid]).then((result)=>{if(result)chat.say("File offered. It moves only when the others accept it.","success");return result}).catch((error)=>{chat.say(chat.errorText(error,"The file was not offered."),"error");return null})
}
function closeMenus(){if(typeof document!=="undefined")document.querySelectorAll(".tchat-menu").forEach((menu)=>{if(typeof menu._close==="function")menu._close(false)})}
function openMenu(anchor,roomUid){
const chat=core()
closeMenus()
if(!anchor||!roomUid)return null
const menu=chat.el("ul","tchat-menu")
menu.setAttribute("role","menu")
menu.setAttribute("aria-label","Share in this room")
const entries=KIND_ORDER.map((kind)=>[KINDS[kind].label,()=>openShareDialog(roomUid,kind)]).concat([["File...",()=>offerFile(roomUid)]])
const close=(refocus)=>{menu.remove();document.removeEventListener("mousedown",outside,true);anchor.setAttribute("aria-expanded","false");if(refocus)anchor.focus()}
const outside=(event)=>{if(!menu.contains(event.target)&&event.target!==anchor)close(false)}
menu._close=close
entries.forEach(([label,run])=>{
const item=chat.el("li")
item.setAttribute("role","none")
const node=chat.button(label,"tchat-menu-item",()=>{close(false);run()})
node.setAttribute("role","menuitem")
node.tabIndex=-1
item.append(node)
menu.append(item)
})
menu.addEventListener("keydown",(event)=>{
const items=Array.from(menu.querySelectorAll(".tchat-menu-item"))
const index=items.indexOf(document.activeElement)
if(event.key==="Escape"||event.key==="Tab"){event.preventDefault();event.stopPropagation();close(true);return}
let next=-1
if(event.key==="ArrowDown")next=(index+1)%items.length
else if(event.key==="ArrowUp")next=(index-1+items.length)%items.length
else if(event.key==="Home")next=0
else if(event.key==="End")next=items.length-1
if(next>=0){event.preventDefault();items[next].focus()}
})
anchor.parentNode.insertBefore(menu,anchor)
anchor.setAttribute("aria-expanded","true")
document.addEventListener("mousedown",outside,true)
const first=menu.querySelector(".tchat-menu-item")
if(first)first.focus()
return menu
}
return {previewWaiting,KINDS,KIND_ORDER,countsText,safeImageUrl,isExecutable,typeText,extensionWarning,canPreviewImage,itemName,itemRef,resultText,shareCard,fileCard,renderPlan,openPreview,openShareDialog,offerFile,openMenu,closeMenus}
})()
if(typeof window!=="undefined")window.LoyaTeamChatShare=LoyaTeamChatShare
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatShare}
