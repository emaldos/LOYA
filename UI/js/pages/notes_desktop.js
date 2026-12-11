const notesDesk={path:"",history:[],forward:[],clipboard:null,peek:false,card:null,cardTimer:0,cardKey:"",sort:"name",direction:"asc",tree:null,items:[],keys:[],active:"",anchor:"",columns:1,covered:false,drag:null,renaming:null,renameTimer:0,frame:0,typed:"",typedAt:0,elements:new Map(),drawn:"",clickGuard:0}
const NOTES_DESK_DRAG_START=6
const NOTES_DESK_TYPE_PAUSE=700
const NOTES_DESK_RENAME_DELAY=520
const NOTES_DESK_CARD_DELAY=600
const NOTES_DESK_CARD_KEY_DELAY=900
function notesDeskEl(id){return document.getElementById(id)}
function notesDeskOn(){return !!notesSb.prefs.desktop}
function notesDeskVisible(){return notesDeskOn()&&!notesDesk.covered}
function notesDeskLayout(){return NotesDesktop.normLayout(notesSb.prefs.desktop_layout)}
function notesDeskLocked(){const overlay=document.getElementById("lockOverlay");return !!overlay&&!overlay.classList.contains("hidden")}
function notesDeskBusy(){return notesDeskLocked()||!!document.querySelector("#appModalBackdrop,.confirm-overlay,#appContextMenu")||notesEditorOpen()}
function notesDeskFail(error,fallback){showToast(error&&error.message?error.message:fallback,"error")}
function notesDeskApply(){
const desk=notesDeskEl("notesDesk")
if(!desk)return false
const visible=notesDeskVisible(),on=notesDeskOn(),layout=desk.closest(".notes-layout"),list=notesDeskEl("notesDeskRailList")
if(!on)notesDesk.peek=false
desk.parentElement.classList.toggle("notes-desk-on",visible)
desk.classList.toggle("hidden",!visible)
notesDeskEl("notesDeskReturn").classList.toggle("hidden",!(on&&notesDesk.covered))
notesDeskEl("notesDeskRail").classList.toggle("hidden",!on)
layout.classList.toggle("notes-desk-railed",on)
layout.classList.toggle("notes-desk-peek",on&&notesDesk.peek)
list.setAttribute("aria-expanded",notesDesk.peek?"true":"false")
list.title=notesDesk.peek?"Hide the notes list":"Show the notes list"
list.setAttribute("aria-label",list.title)
list.firstElementChild.className="icon icon-"+(notesDesk.peek?"arrow-left":"arrow-right")
document.querySelectorAll(".notes-look-switch [data-look]").forEach((button)=>button.setAttribute("aria-pressed",(button.dataset.look==="desktop")===on?"true":"false"))
if(!visible)notesDeskCardHide()
return visible
}
function notesDeskRender(){
if(!notesDeskApply()){notesDeskStopRename(false);return}
notesDeskEndDrag()
notesDeskStopRename(false)
notesDeskCardHide()
if(!notesSb.loaded)return
const desk=notesDeskEl("notesDesk"),surface=notesDeskEl("notesDeskSurface"),layout=notesDeskLayout()
notesDesk.tree=NotesDesktop.buildTree(notesState.notes,notesSb.data.groups,notesSb.prefs.nested)
notesDesk.path=NotesDesktop.resolvePath(notesDesk.tree,notesDesk.path)
notesDeskClip()
notesDesk.items=NotesDesktop.listFolder(notesDesk.tree,notesDesk.path,notesDesk.sort,notesDesk.direction)
notesDesk.keys=NotesDesktop.keepKeys(notesDesk.items,notesDesk.keys)
if(notesDesk.keys.indexOf(notesDesk.active)<0)notesDesk.active=notesDesk.keys[notesDesk.keys.length-1]||""
if(NotesDesktop.indexOfKey(notesDesk.items,notesDesk.anchor)<0)notesDesk.anchor=notesDesk.active
desk.dataset.layout=layout
surface.removeAttribute("aria-busy")
surface.setAttribute("aria-label","Contents of "+NotesDesktop.breadcrumb(notesDesk.tree,notesDesk.path).map((part)=>part.label).join(", "))
notesDeskDrawBar()
notesDeskDrawHead()
notesDeskDrawEmpty()
notesDesk.drawn=""
notesDeskDrawWindow()
}
function notesDeskDrawCount(){
const chosen=notesDesk.keys.length
notesDeskEl("notesDeskCount").textContent=chosen>1?chosen+" selected":NotesDesktop.countLabel(notesDesk.items)
}
function notesDeskDrawBar(){
const path=notesDeskEl("notesDeskPath"),parts=NotesDesktop.breadcrumb(notesDesk.tree,notesDesk.path),layout=notesDeskLayout()
path.textContent=""
parts.forEach((part,index)=>{
if(index){
const divider=document.createElement("i")
divider.className="icon icon-caret-right notes-desk-divider"
divider.setAttribute("aria-hidden","true")
path.appendChild(divider)
}
const crumb=document.createElement("button")
crumb.type="button"
crumb.className="notes-desk-crumb"
crumb.dataset.crumb=String(index)
crumb.title=part.group||NotesDesktop.ROOT_LABEL
if(index===parts.length-1)crumb.setAttribute("aria-current","location")
if(!index){
const home=document.createElement("i")
home.className="icon icon-home"
crumb.appendChild(home)
}
const label=document.createElement("span")
label.textContent=part.label
crumb.appendChild(label)
path.appendChild(crumb)
})
path.scrollLeft=path.scrollWidth
notesDeskEl("notesDeskBack").disabled=!notesDesk.history.length
notesDeskEl("notesDeskForward").disabled=!notesDesk.forward.length
notesDeskEl("notesDeskUp").disabled=!notesDesk.path
notesDeskDrawCount()
document.querySelectorAll("#notesDeskLayouts [data-layout]").forEach((button)=>button.setAttribute("aria-pressed",button.dataset.layout===layout?"true":"false"))
}
function notesDeskDrawHead(){
document.querySelectorAll("#notesDeskHead [data-sort]").forEach((button)=>{
const active=button.dataset.sort===notesDesk.sort
button.setAttribute("aria-pressed",active?"true":"false")
button.dataset.direction=active?notesDesk.direction:""
button.title="Sort by "+button.dataset.sort+(active?(notesDesk.direction==="desc"?", descending":", ascending"):"")
})
}
function notesDeskDrawEmpty(){
const empty=notesDeskEl("notesDeskEmpty"),none=!notesDesk.items.length
empty.classList.toggle("hidden",!none)
notesDeskEl("notesDeskHead").classList.toggle("hidden",none||notesDeskLayout()!=="details")
if(!none)return
notesDeskEl("notesDeskEmptyTitle").textContent=notesDesk.path?"This folder is empty":"No notes yet"
notesDeskEl("notesDeskEmptyHint").textContent=notesDesk.path?"Add a note here, or drag one onto this folder from another place.":"Create a note or a folder to start."
notesDeskEl("notesDeskEmptyFolder").classList.toggle("hidden",!notesDeskCanAddFolder())
}
function notesDeskGroupStyle(item){
const style=notesSb.prefs.group_styles[item.path]
return style?NotesSidebar.normHex(style.color):""
}
function notesDeskIcon(name){
const icon=document.createElement("i")
icon.className="icon icon-"+name
icon.setAttribute("aria-hidden","true")
return icon
}
function notesDeskSpan(className,text){
const span=document.createElement("span")
span.className=className
if(text!==undefined)span.textContent=text
return span
}
function notesDeskBuildItem(item,index){
const element=document.createElement("div"),folder=item.type==="folder"
const selected=notesDesk.keys.indexOf(item.key)>=0
element.className="notes-desk-item notes-desk-"+item.type+(notesDeskIsCut(item.key)?" cut":"")+(selected?" selected":"")+(item.key===notesDesk.active?" active":"")+(folder&&!item.count&&!item.folders?" vacant":"")
element.id="notesDeskItem"+index
element.dataset.index=String(index)
element.setAttribute("role","option")
element.setAttribute("aria-selected",selected?"true":"false")
element.setAttribute("aria-posinset",String(index+1))
element.setAttribute("aria-setsize",String(notesDesk.items.length))
element.setAttribute("aria-label",folder?"Folder "+item.label+", "+NotesDesktop.folderCountLabel(item):"Note "+item.label+(item.note.pinned?", pinned":""))
const art=notesDeskSpan("notes-desk-art")
art.appendChild(notesDeskIcon(folder?"folder-front":"file-page"))
if(folder){
const color=notesDeskGroupStyle(item)
if(color){art.classList.add("tinted");art.style.setProperty("--desk-folder",color)}
}else if(item.note.pinned){
const pin=notesDeskSpan("notes-desk-pin")
pin.title="Pinned"
pin.appendChild(notesDeskIcon("pin"))
art.appendChild(pin)
}
element.appendChild(art)
element.appendChild(notesDeskSpan("notes-desk-name",item.label))
const updated=notesDeskSpan("notes-desk-updated",folder?"":NotesSidebar.relTimeLong(item.note.updated_ts))
if(!folder)updated.title=String(item.note.updated_label||"")
element.appendChild(updated)
const tags=notesDeskSpan("notes-desk-tags")
if(folder)tags.appendChild(notesDeskSpan("notes-desk-meta",NotesDesktop.folderCountLabel(item)))
else{
item.tags.slice(0,3).forEach((tag)=>tags.appendChild(notesDeskSpan("notes-desk-tag",tag)))
if(item.tags.length>3){
const more=notesDeskSpan("notes-desk-tag notes-desk-tag-more","+"+(item.tags.length-3))
more.title=item.tags.slice(3).join(", ")
tags.appendChild(more)
}
}
element.appendChild(tags)
return element
}
function notesDeskDrawWindow(){
const surface=notesDeskEl("notesDeskSurface"),canvas=notesDeskEl("notesDeskCanvas"),layout=notesDeskLayout()
if(!surface||!notesDesk.tree)return
const size=NotesDesktop.metrics(layout),count=notesDesk.items.length
notesDesk.columns=NotesDesktop.columnsFor(surface.clientWidth,layout)
const range=NotesDesktop.windowRange(count,notesDesk.columns,layout,surface.scrollTop,surface.clientHeight,3)
const stamp=[layout,notesDesk.columns,range.start,range.end,count].join(":")
if(stamp===notesDesk.drawn)return
notesDeskStopRename(true)
notesDesk.drawn=stamp
canvas.style.height=range.height+"px"
canvas.style.paddingTop=range.offset+size.padding+"px"
canvas.style.setProperty("--desk-columns",String(notesDesk.columns))
canvas.textContent=""
notesDesk.elements.clear()
const fragment=document.createDocumentFragment()
for(let index=range.start;index<=range.end;index++){
const element=notesDeskBuildItem(notesDesk.items[index],index)
notesDesk.elements.set(notesDesk.items[index].key,element)
fragment.appendChild(element)
}
canvas.appendChild(fragment)
notesDeskMarkActive()
}
function notesDeskMarkActive(){
const surface=notesDeskEl("notesDeskSurface"),element=notesDesk.elements.get(notesDesk.active)
if(element)surface.setAttribute("aria-activedescendant",element.id)
else surface.removeAttribute("aria-activedescendant")
}
function notesDeskPaintSelection(){
const chosen=new Set(notesDesk.keys)
notesDesk.elements.forEach((element,key)=>{
const selected=chosen.has(key)
element.classList.toggle("selected",selected)
element.classList.toggle("active",key===notesDesk.active)
element.setAttribute("aria-selected",selected?"true":"false")
})
notesDeskMarkActive()
if(notesDesk.tree)notesDeskDrawCount()
}
function notesDeskSetSelection(keys,active,anchor,reveal){
notesDesk.keys=NotesDesktop.keepKeys(notesDesk.items,keys)
notesDesk.active=notesDesk.keys.indexOf(active)>=0?active:notesDesk.keys[notesDesk.keys.length-1]||""
if(anchor!==undefined)notesDesk.anchor=anchor||""
const index=NotesDesktop.indexOfKey(notesDesk.items,reveal?active:"")
if(index>=0){
const surface=notesDeskEl("notesDeskSurface")
surface.scrollTop=NotesDesktop.scrollFor(index,notesDesk.columns,notesDeskLayout(),surface.scrollTop,surface.clientHeight)
notesDeskDrawWindow()
}
notesDeskPaintSelection()
}
function notesDeskSelect(key,reveal){notesDeskSetSelection(key?[key]:[],key||"",key||"",reveal)}
function notesDeskSelectedEntries(){return NotesDesktop.selectedItems(notesDesk.items,notesDesk.keys)}
function notesDeskActiveItem(){
const index=NotesDesktop.indexOfKey(notesDesk.items,notesDesk.active)
return index<0?null:notesDesk.items[index]
}
function notesDeskFocus(){
const surface=notesDeskEl("notesDeskSurface")
if(surface&&notesDeskVisible())surface.focus({preventScroll:true})
}
function notesDeskGo(key,fromHistory){
const from=notesDesk.path,target=NotesDesktop.resolvePath(notesDesk.tree,key)
if(target===from)return
if(!fromHistory){notesDesk.history=NotesDesktop.pushHistory(notesDesk.history,from);notesDesk.forward=[]}
notesDesk.path=target
notesDesk.keys=[]
notesDeskEl("notesDeskSurface").scrollTop=0
notesDeskRender()
notesDeskSelect(NotesDesktop.indexOfKey(notesDesk.items,"folder:"+from)>=0?"folder:"+from:"",true)
notesDeskFocus()
}
function notesDeskGoUp(){
if(notesDesk.path)notesDeskGo(NotesDesktop.parentKey(notesDesk.tree,notesDesk.path),false)
}
function notesDeskGoBack(){
if(!notesDesk.tree)return
const step=NotesDesktop.stepHistory(notesDesk.history,notesDesk.forward,notesDesk.tree,notesDesk.path)
notesDesk.history=step.from
notesDesk.forward=step.to
if(step.key===null){notesDeskDrawBar();return}
notesDeskGo(step.key,true)
}
function notesDeskGoForward(){
if(!notesDesk.tree)return
const step=NotesDesktop.stepHistory(notesDesk.forward,notesDesk.history,notesDesk.tree,notesDesk.path)
notesDesk.forward=step.from
notesDesk.history=step.to
if(step.key===null){notesDeskDrawBar();return}
notesDeskGo(step.key,true)
}
function notesDeskNavigate(direction){
if(direction==="back")notesDeskGoBack()
else if(direction==="forward")notesDeskGoForward()
}
function notesDeskOpenItem(item){
if(!item)return
if(item.type==="folder")notesDeskGo(item.path,false)
else notesOpen(item.note.id)
}
function notesDeskCover(){
if(!notesDeskOn()||notesDesk.covered)return
notesDesk.covered=true
notesDeskEndDrag()
notesDeskStopRename(false)
notesDeskApply()
}
function notesDeskUncover(){
notesDesk.covered=false
notesDeskRender()
notesDeskFocus()
}
function notesDeskSetLook(look){
const desktop=look==="desktop"
notesDesk.covered=false
notesDesk.peek=false
if(desktop!==notesDeskOn())notesSbSetPref("desktop",desktop)
notesDeskRender()
if(desktop)notesDeskFocus()
}
function notesDeskSetPeek(open){
notesDesk.peek=!!open&&notesDeskOn()
notesDeskApply()
if(notesDesk.peek)notesSbRender({keepScroll:true})
if(notesDeskVisible())notesDeskDrawWindow()
}
function notesDeskSearch(){
if(notesDeskOn()&&!notesDesk.peek)notesDeskSetPeek(true)
notesSbFocusSearch()
}
function notesDeskIsCut(key){return !!notesDesk.clipboard&&notesDesk.clipboard.mode==="cut"&&notesDesk.clipboard.entries.some((entry)=>entry.key===key)}
function notesDeskClip(){
notesDesk.clipboard=notesDesk.tree?NotesDesktop.liveClip(notesDesk.clipboard,notesState.notes,notesDesk.tree):null
return notesDesk.clipboard
}
function notesDeskPaintCut(){notesDesk.elements.forEach((element,key)=>element.classList.toggle("cut",notesDeskIsCut(key)))}
function notesDeskCopy(entries,mode){
const taken=mode==="cut"?entries.filter((entry)=>entry.type==="note"||notesSb.prefs.nested):entries
if(!taken.length){showToast("Folders can only be moved when sub groups are switched on.","error");return}
notesDesk.clipboard={mode,entries:NotesDesktop.clipEntries(taken)}
notesDeskPaintCut()
showToast((mode==="cut"?"Cut ":"Copied ")+NotesDesktop.selectionSummary(taken)+". Paste it into a folder.")
}
function notesDeskPastePlan(path,group){return NotesDesktop.pastePlan(notesDeskClip(),path,group,!!notesSb.prefs.nested)}
function notesDeskPaste(path,group){
const plan=notesDeskPastePlan(path,group)
if(!plan){showToast(notesDesk.clipboard?"Nothing to paste here.":"Copy or cut something first.","error");return}
if(plan.mode==="cut"){
notesDesk.clipboard=null
notesDeskPaintCut()
notesDeskMoveNotes(plan.notes,plan.group,plan.folders)
return
}
const jobs=plan.folders.map((folder)=>()=>bridgeCall("notes.duplicate_group",[folder.name,plan.group])).concat(plan.notes.map((note)=>()=>bridgeCall("notes.duplicate_note",[note.id,plan.group])))
const summary=NotesDesktop.selectionSummary(plan.folders.concat(plan.notes.map(()=>({type:"note"}))))
notesDeskChain(jobs).then(()=>notesAfterGroupChange("Copied "+summary+(plan.group?" to "+plan.group:" to the top level"))).catch((error)=>{notesDeskFail(error,"Paste failed");notesRefreshLists()})
}
function notesDeskPasteHere(){notesDeskPaste(notesDesk.path,notesDeskCurrentGroup())}
function notesDeskExport(entries){
const request=NotesDesktop.exportRequest(entries,notesDeskCurrentGroup())
if(!request.ids.length&&!request.groups.length)return
bridgeCall("notes.export_selection",[request.ids,request.groups,request.base]).then((result)=>{if(result)showToast("Exported "+result.notes+(result.notes===1?" note":" notes")+" to "+result.file)}).catch((error)=>notesDeskFail(error,"Export failed"))
}
function notesDeskCardHide(){
clearTimeout(notesDesk.cardTimer)
notesDesk.cardKey=""
if(!notesDesk.card)return
const owner=notesDesk.card.owner
if(owner)owner.removeAttribute("aria-describedby")
notesDesk.card.element.remove()
notesDesk.card=null
}
function notesDeskCardBuild(item){
const nested=!!notesSb.prefs.nested,format=(stamp)=>new Date(stamp).toLocaleString()
const data=item.type==="folder"?NotesDesktop.folderCard(item,notesDeskGroupStyle(item),nested,Date.now(),format):NotesDesktop.noteCard(item.note,nested,Date.now(),format)
const card=document.createElement("div")
card.className="notes-desk-card glass-panel"
card.id="notesDeskCard"
card.setAttribute("role","tooltip")
const head=notesDeskSpan("notes-desk-card-head")
head.appendChild(notesDeskIcon(data.kind==="folder"?"folder":"file-text"))
head.appendChild(notesDeskSpan("notes-desk-card-title",data.title))
card.appendChild(head)
const list=document.createElement("dl")
list.className="notes-desk-card-lines"
data.lines.forEach((line)=>{
const term=document.createElement("dt"),value=document.createElement("dd")
term.textContent=line.label
if(line.label==="Colour"&&data.color){
const swatch=notesDeskSpan("notes-desk-card-swatch")
swatch.style.setProperty("--desk-folder",data.color)
value.appendChild(swatch)
}
value.appendChild(document.createTextNode(line.value))
list.appendChild(term)
list.appendChild(value)
})
card.appendChild(list)
if(data.tags.length){
const tags=notesDeskSpan("notes-desk-card-tags")
data.tags.forEach((tag)=>tags.appendChild(notesDeskSpan("notes-desk-tag",tag)))
card.appendChild(tags)
}
return card
}
function notesDeskCardShow(key){
notesDeskCardHide()
const index=NotesDesktop.indexOfKey(notesDesk.items,key),owner=notesDesk.elements.get(key)
if(index<0||!owner||!notesDeskVisible()||notesDeskBusy()||notesDesk.drag||notesDesk.renaming)return
const card=notesDeskCardBuild(notesDesk.items[index])
document.body.appendChild(card)
const box=owner.getBoundingClientRect(),size=card.getBoundingClientRect(),details=notesDeskLayout()==="details"
let left=details?box.left+72:box.right+8,top=details?box.bottom+6:box.top
if(left+size.width>window.innerWidth-8)left=details?window.innerWidth-size.width-8:box.left-size.width-8
if(top+size.height>window.innerHeight-8)top=details?box.top-size.height-6:window.innerHeight-size.height-8
card.style.left=Math.max(8,Math.round(left))+"px"
card.style.top=Math.max(8,Math.round(top))+"px"
owner.setAttribute("aria-describedby",card.id)
notesDesk.card={element:card,owner,key}
}
function notesDeskCardSchedule(key,delay){
if(!key){notesDeskCardHide();return}
if(notesDesk.card&&notesDesk.card.key===key)return
if(notesDesk.cardKey===key)return
notesDeskCardHide()
notesDesk.cardKey=key
notesDesk.cardTimer=setTimeout(()=>{notesDesk.cardKey="";notesDeskCardShow(key)},delay)
}
function notesDeskOnHover(event){
if(event.pointerType==="touch"||event.buttons||notesDesk.drag||notesDesk.renaming){notesDeskCardHide();return}
const hit=notesDeskItemFromEvent(event)
notesDeskCardSchedule(hit?hit.item.key:"",NOTES_DESK_CARD_DELAY)
}
function notesDeskSetLayout(layout){
if(NotesDesktop.normLayout(layout)===notesDeskLayout())return
notesSbSetPref("desktop_layout",NotesDesktop.normLayout(layout))
notesDeskSetSelection(notesDesk.keys,notesDesk.active,undefined,true)
}
function notesDeskSetSort(clicked){
const next=NotesDesktop.nextSort(notesDesk.sort,notesDesk.direction,clicked)
notesDesk.sort=next.sort
notesDesk.direction=next.direction
notesDeskRender()
notesDeskSetSelection(notesDesk.keys,notesDesk.active,undefined,true)
}
function notesDeskCurrentGroup(){return NotesDesktop.groupOfKey(notesDesk.tree,notesDesk.path)||""}
function notesDeskCanAddFolder(){return !notesDesk.path||notesSb.prefs.nested}
function notesDeskNewNote(){notesSbNewNoteInGroup(notesDeskCurrentGroup())}
function notesDeskNewFolder(){
if(!notesDeskCanAddFolder())return
if(notesDesk.path)notesSbCreateSubGroup(notesDeskCurrentGroup())
else notesCreateGroup()
}
function notesDeskChain(jobs){
let chain=Promise.resolve()
jobs.forEach((job)=>{chain=chain.then(job)})
return chain
}
function notesDeskStopRename(commit){
clearTimeout(notesDesk.renameTimer)
if(notesDesk.renaming)notesDesk.renaming.finish(commit,false)
}
function notesDeskCommitRename(item,value){
if(item.type==="folder"){notesSbRenameGroup(item.name,item.label,value);return}
bridgeCall("notes.rename_note",[item.note.id,value,item.note.updated_at||""]).then((result)=>notesAfterGroupChange("Renamed note to "+(result&&result.note_name?result.note_name:value))).catch((error)=>{notesDeskFail(error,"Rename failed");notesRefreshLists()})
}
function notesDeskRename(item){
if(!item||notesDesk.renaming)return
if(item.type==="note"&&notesEditorOpen()&&notesState.editId===item.note.id){showToast("Close the editor of this note before renaming it.","error");return}
notesDeskSetSelection([item.key],item.key,item.key,true)
const element=notesDesk.elements.get(item.key)
if(!element)return
const name=element.querySelector(".notes-desk-name"),input=document.createElement("input")
input.type="text"
input.className="notes-desk-rename"
input.value=item.label
input.maxLength=NotesDesktop.NAME_LIMIT
input.autocomplete="off"
input.spellcheck=false
input.setAttribute("aria-label",item.type==="folder"?"Folder name":"Note name")
name.classList.add("hidden")
element.insertBefore(input,name.nextSibling)
element.classList.add("renaming")
let done=false
const finish=(commit,refocus)=>{
if(done)return
done=true
notesDesk.renaming=null
const value=NotesDesktop.renameValue(item.label,input.value)
input.remove()
name.classList.remove("hidden")
element.classList.remove("renaming")
if(refocus)notesDeskFocus()
if(commit&&value)notesDeskCommitRename(item,value)
}
notesDesk.renaming={key:item.key,finish}
input.addEventListener("keydown",(event)=>{
event.stopPropagation()
if(event.key==="Enter"){event.preventDefault();finish(true,true)}
else if(event.key==="Escape"){event.preventDefault();finish(false,true)}
})
input.addEventListener("blur",()=>finish(true,false))
;["click","dblclick","pointerdown","contextmenu"].forEach((type)=>input.addEventListener(type,(event)=>event.stopPropagation()))
input.focus()
input.select()
}
function notesDeskDelete(item){
if(!item)return
if(item.type==="note"){notesDeleteNote(item.note,false);return}
if(!item.real){showToast("This folder only holds sub folders. Delete those instead.","error");return}
notesDeleteGroup({group_name:item.name,label:item.name})
}
function notesDeskDeleteMany(entries){
if(entries.some((entry)=>entry.type==="folder")){showToast("Delete folders one at a time. Each one asks for its own confirmation.","error");return}
const ids=entries.map((entry)=>entry.note.id),removed=[]
appConfirm("Delete "+NotesDesktop.selectionSummary(entries)+"? This moves them to the Recycle Bin.",{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return null
return notesLeaveEditorFor(ids).then((free)=>{
if(!free)return null
return notesDeskChain(ids.map((id)=>()=>bridgeCall("notes.delete",[id]).then(()=>{removed.push(id)}))).then(()=>notesAfterGroupDelete(removed,"Moved "+NotesDesktop.selectionSummary(entries)+" to the Recycle Bin"),(error)=>{notesDeskFail(error,"Delete failed");return notesAfterGroupDelete(removed,"")})
})
}).catch((error)=>notesDeskFail(error,"Delete failed"))
}
function notesDeskMoveNotes(notes,group,folders){
const movable=notes.filter((note)=>NotesDesktop.dropAllowed(note,group)),moved=folders||[]
if(!movable.length&&!moved.length)return
if(movable.length===1&&!moved.length){notesMoveNote(movable[0],group);return}
const jobs=moved.map((folder)=>()=>bridgeCall("notes.move_group",[folder.name,group,"",false])).concat(movable.map((note)=>()=>bridgeCall("notes.move_note",[note.id,group])))
const summary=NotesDesktop.selectionSummary(moved.concat(movable.map(()=>({type:"note"}))))
notesDeskChain(jobs).then(()=>notesAfterGroupChange("Moved "+summary+(group?" to "+group:" to the top level"))).catch((error)=>{notesDeskFail(error,"Move failed");notesRefreshLists()})
}
function notesDeskMovePick(entries){
const notes=entries.filter((entry)=>entry.type==="note").map((entry)=>entry.note)
if(!notes.length)return
notesPickGroup(NotesDesktop.commonGroup(notes),notes.length===1?"Move Note":"Move "+notes.length+" notes",(group)=>notesDeskMoveNotes(notes,group))
}
function notesDeskPinMany(entries){
const plan=NotesDesktop.pinPlan(entries.filter((entry)=>entry.type==="note").map((entry)=>entry.note))
if(!plan.notes.length)return
notesDeskChain(plan.notes.map((note)=>()=>bridgeCall("notes.set_pinned",[note.id,note.note_name,plan.pin]))).then(()=>{
const open=notesState.selectedNote
if(open&&plan.notes.some((note)=>note.id===open.id)){open.pinned=plan.pin;notesUpdatePinButton(plan.pin)}
return notesRefreshLists()
}).catch((error)=>{notesDeskFail(error,"Pin failed");notesRefreshLists()})
}
function notesDeskItemMenu(item){
if(item.type==="folder")return [
{label:"Open",icon:"folder",fn:()=>notesDeskOpenItem(item)},
{label:"Rename",icon:"edit",fn:()=>notesDeskRename(item)},
{sep:true},
{label:"Cut",icon:"cut",disabled:!notesSb.prefs.nested,fn:()=>notesDeskCopy([item],"cut")},
{label:"Copy",icon:"copy",fn:()=>notesDeskCopy([item],"copy")},
{label:"Paste into folder",icon:"paste",disabled:!notesDeskPastePlan(item.path,item.name),fn:()=>notesDeskPaste(item.path,item.name)},
{label:"Export...",icon:"download",fn:()=>notesDeskExport([item])},
{sep:true},
{label:"Delete",icon:"trash",danger:true,disabled:!item.real,fn:()=>notesDeskDelete(item)}
]
return [
{label:"Open",icon:"file",fn:()=>notesDeskOpenItem(item)},
{label:"Rename",icon:"edit",fn:()=>notesDeskRename(item)},
{sep:true},
{label:"Cut",icon:"cut",fn:()=>notesDeskCopy([item],"cut")},
{label:"Copy",icon:"copy",fn:()=>notesDeskCopy([item],"copy")},
{sep:true},
{label:"Move to...",icon:"folder",fn:()=>notesDeskMovePick([item])},
{label:item.note.pinned?"Unpin":"Pin",icon:"pin",fn:()=>notesTogglePinned(item.note)},
{label:"Export...",icon:"download",fn:()=>notesDeskExport([item])},
{sep:true},
{label:"Delete",icon:"trash",danger:true,fn:()=>notesDeskDelete(item)}
]
}
function notesDeskBulkMenu(entries){
const notes=entries.filter((entry)=>entry.type==="note"),folders=entries.length-notes.length
const plan=NotesDesktop.pinPlan(notes.map((entry)=>entry.note))
return [
{label:"Cut",icon:"cut",fn:()=>notesDeskCopy(entries,"cut")},
{label:"Copy",icon:"copy",fn:()=>notesDeskCopy(entries,"copy")},
{sep:true},
{label:notes.length?"Move "+NotesDesktop.selectionSummary(notes)+" to...":"Move to...",icon:"folder",disabled:!notes.length,fn:()=>notesDeskMovePick(entries)},
{label:notes.length?(plan.pin?"Pin ":"Unpin ")+NotesDesktop.selectionSummary(notes):"Pin",icon:"pin",disabled:!notes.length,fn:()=>notesDeskPinMany(entries)},
{label:"Export "+NotesDesktop.selectionSummary(entries)+"...",icon:"download",fn:()=>notesDeskExport(entries)},
{sep:true},
{label:"Delete "+NotesDesktop.selectionSummary(entries),icon:"trash",danger:true,disabled:folders>0,fn:()=>notesDeskDeleteMany(entries)}
]
}
function notesDeskSpaceMenu(){
const layout=notesDeskLayout()
const sortItem=(field,label)=>({label:notesSbCheck(notesDesk.sort===field,label),fn:()=>{if(notesDesk.sort!==field)notesDeskSetSort(field)}})
return [
{label:"New note",icon:"add",fn:notesDeskNewNote},
{label:"New folder",icon:"folder",disabled:!notesDeskCanAddFolder(),fn:notesDeskNewFolder},
{label:"Paste",icon:"paste",disabled:!notesDeskPastePlan(notesDesk.path,notesDeskCurrentGroup()),fn:notesDeskPasteHere},
{sep:true},
{label:"Select all",icon:"check",disabled:!notesDesk.items.length,fn:notesDeskSelectAll},
{sep:true},
{label:notesSbCheck(layout==="icons","Large icons"),fn:()=>notesDeskSetLayout("icons")},
{label:notesSbCheck(layout==="details","Details list"),fn:()=>notesDeskSetLayout("details")},
{sep:true},
sortItem("name","Sort by name"),
sortItem("updated","Sort by updated"),
sortItem("tags","Sort by tags"),
{sep:true},
{label:"Up one folder",icon:"arrow-up",disabled:!notesDesk.path,fn:notesDeskGoUp}
]
}
function notesDeskOpenMenu(item,x,y){
notesDeskCardHide()
const entries=notesDeskSelectedEntries()
openContextMenu(!item?notesDeskSpaceMenu():entries.length>1?notesDeskBulkMenu(entries):notesDeskItemMenu(item),x,y)
notesSbFitMenu()
}
function notesDeskSelectAll(){
const keys=notesDesk.items.map((item)=>item.key)
notesDeskSetSelection(keys,notesDesk.active||keys[0]||"",notesDesk.anchor||keys[0]||"",false)
}
function notesDeskItemFromEvent(event){
const element=event.target.closest&&event.target.closest(".notes-desk-item[data-index]")
if(!element)return null
const item=notesDesk.items[Number(element.dataset.index)]
return item?{item,element}:null
}
function notesDeskOnClick(event){
clearTimeout(notesDesk.renameTimer)
if(Date.now()<notesDesk.clickGuard)return
const hit=notesDeskItemFromEvent(event)
if(!hit){if(!event.ctrlKey&&!event.metaKey&&!event.shiftKey)notesDeskSelect("",false);return}
const key=hit.item.key
if(event.shiftKey){notesDeskSetSelection(NotesDesktop.rangeKeys(notesDesk.items,notesDesk.anchor,key),key,undefined,false);return}
if(event.ctrlKey||event.metaKey){notesDeskSetSelection(NotesDesktop.toggleKey(notesDesk.keys,key),key,key,false);return}
const again=notesDesk.keys.length===1&&notesDesk.keys[0]===key&&!!event.target.closest(".notes-desk-name")&&event.detail===1
notesDeskSelect(key,false)
if(again)notesDesk.renameTimer=setTimeout(()=>{if(notesDesk.keys.length===1&&notesDesk.keys[0]===key&&notesDeskVisible()&&!notesDeskBusy())notesDeskRename(hit.item)},NOTES_DESK_RENAME_DELAY)
}
function notesDeskOnDoubleClick(event){
clearTimeout(notesDesk.renameTimer)
const hit=notesDeskItemFromEvent(event)
if(hit&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey)notesDeskOpenItem(hit.item)
}
function notesDeskOnContextMenu(event){
if(event.target.closest("button,input"))return
event.preventDefault()
clearTimeout(notesDesk.renameTimer)
const hit=notesDeskItemFromEvent(event)
if(!hit)notesDeskSelect("",false)
else if(notesDesk.keys.indexOf(hit.item.key)<0)notesDeskSelect(hit.item.key,false)
else notesDeskSetSelection(notesDesk.keys,hit.item.key,undefined,false)
notesDeskFocus()
notesDeskOpenMenu(hit?hit.item:null,event.clientX,event.clientY)
}
function notesDeskOnKeydown(event){
if(notesDesk.drag||notesDesk.renaming||notesDeskLocked())return
clearTimeout(notesDesk.renameTimer)
const shown=!!notesDesk.card
notesDeskCardHide()
if(shown&&event.key==="Escape"){event.preventDefault();event.stopPropagation();return}
const key=event.key,index=NotesDesktop.indexOfKey(notesDesk.items,notesDesk.active),item=index<0?null:notesDesk.items[index]
const command=event.ctrlKey||event.metaKey,plain=!command&&!event.altKey
const done=()=>{event.preventDefault();event.stopPropagation()}
if(event.altKey&&key==="ArrowUp"){done();notesDeskGoUp();return}
if(command&&!event.altKey&&!event.shiftKey&&key.toLowerCase()==="a"){done();notesDeskSelectAll();return}
if(command&&!event.altKey&&!event.shiftKey&&["c","x","v"].indexOf(key.toLowerCase())>=0){
done()
const picked=notesDeskSelectedEntries()
if(key.toLowerCase()==="v")notesDeskPasteHere()
else if(picked.length)notesDeskCopy(picked,key.toLowerCase()==="x"?"cut":"copy")
return
}
if(key==="ContextMenu"||(event.shiftKey&&key==="F10")){
done()
const element=item&&notesDesk.elements.get(item.key)
const box=(element||notesDeskEl("notesDeskSurface")).getBoundingClientRect()
notesDeskOpenMenu(element?item:null,Math.round(box.left+Math.min(box.width,48)),Math.round(box.top+Math.min(box.height,40)))
return
}
if(!plain)return
if(["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End","PageUp","PageDown"].indexOf(key)>=0){
done()
const surface=notesDeskEl("notesDeskSurface")
const pageRows=Math.max(1,Math.floor(surface.clientHeight/NotesDesktop.rowHeight(notesDeskLayout()))-1)
const next=NotesDesktop.moveIndex(notesDesk.items.length,index,notesDesk.columns,key,pageRows)
if(next<0)return
const target=notesDesk.items[next].key
if(event.shiftKey)notesDeskSetSelection(NotesDesktop.rangeKeys(notesDesk.items,notesDesk.anchor||target,target),target,notesDesk.anchor||target,true)
else notesDeskSelect(target,true)
notesDeskCardSchedule(target,NOTES_DESK_CARD_KEY_DELAY)
return
}
const entries=notesDeskSelectedEntries()
if(key==="Enter"){if(item){done();notesDeskOpenItem(item)}return}
if(key==="Backspace"){done();notesDeskGoUp();return}
if(key==="F2"){if(item){done();notesDeskRename(item)}return}
if(key==="Delete"){
if(!entries.length)return
done()
if(entries.length>1)notesDeskDeleteMany(entries)
else notesDeskDelete(entries[0])
return
}
if(key==="Escape"){
if(notesDesk.clipboard&&notesDesk.clipboard.mode==="cut"){done();notesDesk.clipboard=null;notesDeskPaintCut();return}
if(entries.length){done();notesDeskSelect("",false)}
return
}
const now=Date.now(),typing=!!notesDesk.typed&&now-notesDesk.typedAt<=NOTES_DESK_TYPE_PAUSE
if(key.length!==1||((key===" "||key==="/")&&!typing))return
done()
notesDesk.typed=typing?notesDesk.typed+key:key
notesDesk.typedAt=now
const found=NotesDesktop.typeAhead(notesDesk.items,index,notesDesk.typed)
if(found>=0)notesDeskSelect(notesDesk.items[found].key,true)
}
function notesDeskGlobalKeydown(event){
if(!notesDeskVisible()||!notesPageActive()||notesDeskBusy())return
if((event.ctrlKey||event.metaKey)&&!event.shiftKey&&!event.altKey&&(event.key||"").toLowerCase()==="f"){
event.preventDefault()
event.stopPropagation()
notesDeskSearch()
return
}
const typing=event.target&&event.target.closest&&event.target.closest("input,textarea,select,[contenteditable]")
const direction=event.key==="BrowserBack"||event.key==="BrowserForward"||!typing?NotesDesktop.navigationButton({key:event.key,altKey:event.altKey,ctrlKey:event.ctrlKey,metaKey:event.metaKey,shiftKey:event.shiftKey}):""
if(!direction)return
event.preventDefault()
event.stopPropagation()
notesDeskNavigate(direction)
}
function notesDeskSideButton(event){
if(event.button!==3&&event.button!==4)return
if(!notesDeskVisible()||!notesPageActive())return
event.preventDefault()
event.stopPropagation()
if(event.type==="mouseup"&&!notesDeskBusy())notesDeskNavigate(NotesDesktop.navigationButton({button:event.button}))
}
function notesDeskOnScroll(){
notesDeskCardHide()
if(notesDesk.frame)return
notesDesk.frame=requestAnimationFrame(()=>{notesDesk.frame=0;notesDeskDrawWindow()})
}
function notesDeskDropAt(x,y){
const drag=notesDesk.drag,under=document.elementFromPoint(x,y)
if(!drag||!under||!under.closest)return null
const nested=!!notesSb.prefs.nested,crumb=under.closest("#notesDeskPath [data-crumb]")
if(crumb){
const part=NotesDesktop.breadcrumb(notesDesk.tree,notesDesk.path)[Number(crumb.dataset.crumb)]
const plan=part?NotesDesktop.dropPlan(drag.entries,part.key,part.group,nested):null
return plan?{plan,element:crumb}:null
}
const element=under.closest("#notesDeskCanvas .notes-desk-folder[data-index]")
const item=element?notesDesk.items[Number(element.dataset.index)]:null
if(!item||item.type!=="folder")return null
const plan=NotesDesktop.dropPlan(drag.entries,item.path,item.name,nested)
return plan?{plan,element}:null
}
function notesDeskDragStart(entries,item,x,y){
const ghost=notesDeskSpan("notes-desk-ghost")
ghost.appendChild(notesDeskIcon(entries.length===1&&entries[0].type==="folder"?"folder":"file-text"))
ghost.appendChild(notesDeskSpan("notes-desk-ghost-name",entries.length===1?entries[0].label:NotesDesktop.selectionSummary(entries)))
document.body.appendChild(ghost)
notesDesk.drag={entries,ghost,target:null}
notesDeskEl("notesDesk").classList.add("dragging")
if(notesDesk.keys.indexOf(item.key)<0||entries.length===1)notesDeskSelect(item.key,false)
entries.forEach((entry)=>{
const source=notesDesk.elements.get(entry.key)
if(source)source.classList.add("drag-source")
})
notesDeskDragMove(x,y)
}
function notesDeskEdgeScroll(x,y){
const surface=notesDeskEl("notesDeskSurface"),box=surface.getBoundingClientRect()
if(x<box.left||x>box.right)return
if(y<box.top+28&&y>box.top-40)surface.scrollTop-=18
else if(y>box.bottom-28&&y<box.bottom+40)surface.scrollTop+=18
}
function notesDeskDragMove(x,y){
const drag=notesDesk.drag
if(!drag)return
drag.ghost.style.transform="translate("+Math.round(x+12)+"px,"+Math.round(y+14)+"px)"
notesDeskEdgeScroll(x,y)
const target=notesDeskDropAt(x,y)
if(drag.target&&(!target||target.element!==drag.target.element))drag.target.element.classList.remove("drop-target")
if(target)target.element.classList.add("drop-target")
drag.target=target
}
function notesDeskEndDrag(){
const drag=notesDesk.drag
if(!drag)return null
notesDesk.drag=null
if(drag.ghost)drag.ghost.remove()
if(drag.band)drag.band.remove()
if(drag.target)drag.target.element.classList.remove("drop-target")
const desk=notesDeskEl("notesDesk")
desk.classList.remove("dragging")
desk.querySelectorAll(".drag-source").forEach((element)=>element.classList.remove("drag-source"))
if(drag.stop)drag.stop()
return drag
}
function notesDeskTrack(handlers){
const stop=()=>{
document.removeEventListener("pointermove",handlers.move,true)
document.removeEventListener("pointerup",handlers.up,true)
document.removeEventListener("pointercancel",cancel,true)
document.removeEventListener("keydown",escape,true)
window.removeEventListener("blur",cancel)
}
const cancel=()=>{stop();notesDeskEndDrag()}
const escape=(pressed)=>{
if(pressed.key!=="Escape"||!notesDesk.drag)return
pressed.preventDefault()
pressed.stopPropagation()
cancel()
}
document.addEventListener("pointermove",handlers.move,true)
document.addEventListener("pointerup",handlers.up,true)
document.addEventListener("pointercancel",cancel,true)
document.addEventListener("keydown",escape,true)
window.addEventListener("blur",cancel)
return stop
}
function notesDeskDragItems(event,hit){
const entries=NotesDesktop.dragItems(notesDesk.items,notesDesk.keys,hit.item.key,!!notesSb.prefs.nested)
if(!entries.length)return
const startX=event.clientX,startY=event.clientY
let started=false
const stop=notesDeskTrack({move:(moved)=>{
if(!started){
if(Math.hypot(moved.clientX-startX,moved.clientY-startY)<NOTES_DESK_DRAG_START)return
started=true
clearTimeout(notesDesk.renameTimer)
notesDeskDragStart(entries,hit.item,moved.clientX,moved.clientY)
if(notesDesk.drag)notesDesk.drag.stop=stop
return
}
moved.preventDefault()
notesDeskDragMove(moved.clientX,moved.clientY)
},up:(released)=>{
stop()
if(!started)return
notesDeskDragMove(released.clientX,released.clientY)
const drag=notesDeskEndDrag()
notesDesk.clickGuard=Date.now()+350
if(drag&&drag.target)notesDeskMoveNotes(drag.target.plan.notes,drag.target.plan.group,drag.target.plan.folders)
}})
}
function notesDeskBandSelect(event){
const surface=notesDeskEl("notesDeskSurface"),box=surface.getBoundingClientRect()
if(event.clientX-box.left>=surface.clientWidth)return
const point=(x,y)=>({x:Math.max(0,Math.min(surface.clientWidth,x-box.left)),y:Math.max(0,Math.min(surface.scrollHeight,y-box.top+surface.scrollTop))})
const origin=point(event.clientX,event.clientY),startX=event.clientX,startY=event.clientY
const base=event.ctrlKey||event.metaKey||event.shiftKey?notesDesk.keys.slice():[]
let band=null
const stop=notesDeskTrack({move:(moved)=>{
if(!band){
if(Math.hypot(moved.clientX-startX,moved.clientY-startY)<NOTES_DESK_DRAG_START)return
band=document.createElement("div")
band.className="notes-desk-band"
surface.appendChild(band)
notesDesk.drag={entries:[],band,target:null,stop}
}
moved.preventDefault()
notesDeskEdgeScroll(moved.clientX,moved.clientY)
const now=point(moved.clientX,moved.clientY)
const area={left:Math.min(origin.x,now.x),right:Math.max(origin.x,now.x),top:Math.min(origin.y,now.y),bottom:Math.max(origin.y,now.y)}
band.style.left=area.left+"px"
band.style.top=area.top+"px"
band.style.width=area.right-area.left+"px"
band.style.height=area.bottom-area.top+"px"
const hits=NotesDesktop.bandIndices(notesDesk.items.length,notesDesk.columns,notesDeskLayout(),surface.clientWidth,area).map((index)=>notesDesk.items[index].key)
notesDeskSetSelection(base.concat(hits),hits[hits.length-1]||notesDesk.active,hits[0]||notesDesk.anchor,false)
},up:()=>{
stop()
if(!band)return
notesDeskEndDrag()
notesDesk.clickGuard=Date.now()+350
}})
}
function notesDeskOnPointerDown(event){
notesDeskCardHide()
if(event.button!==0||event.pointerType==="touch"||notesDesk.drag||notesDesk.renaming)return
const hit=notesDeskItemFromEvent(event)
if(hit)notesDeskDragItems(event,hit)
else notesDeskBandSelect(event)
}
function notesDeskIgnoreForeignDrop(event){
event.preventDefault()
if(event.dataTransfer)event.dataTransfer.dropEffect="none"
}
function notesDeskInit(){
const desk=notesDeskEl("notesDesk"),surface=notesDeskEl("notesDeskSurface")
if(!desk)return
document.querySelectorAll(".notes-look-switch").forEach((group)=>group.addEventListener("click",(event)=>{
const button=event.target.closest("[data-look]")
if(button)notesDeskSetLook(button.dataset.look)
}))
notesDeskEl("notesDeskRailClassic").addEventListener("click",()=>notesDeskSetLook("classic"))
notesDeskEl("notesDeskRailList").addEventListener("click",()=>notesDeskSetPeek(!notesDesk.peek))
notesDeskEl("notesDeskRailSearch").addEventListener("click",notesDeskSearch)
notesDeskEl("notesDeskRailNew").addEventListener("click",notesDeskNewNote)
notesDeskEl("notesDeskForward").addEventListener("click",notesDeskGoForward)
notesDeskEl("notesDeskReturnButton").addEventListener("click",notesDeskUncover)
notesDeskEl("notesDeskBack").addEventListener("click",notesDeskGoBack)
notesDeskEl("notesDeskUp").addEventListener("click",notesDeskGoUp)
notesDeskEl("notesDeskEmptyNote").addEventListener("click",notesDeskNewNote)
notesDeskEl("notesDeskEmptyFolder").addEventListener("click",notesDeskNewFolder)
notesDeskEl("notesDeskPath").addEventListener("click",(event)=>{
const crumb=event.target.closest("[data-crumb]")
if(!crumb||!notesDesk.tree)return
const part=NotesDesktop.breadcrumb(notesDesk.tree,notesDesk.path)[Number(crumb.dataset.crumb)]
if(part)notesDeskGo(part.key,false)
})
notesDeskEl("notesDeskLayouts").addEventListener("click",(event)=>{
const button=event.target.closest("[data-layout]")
if(button)notesDeskSetLayout(button.dataset.layout)
})
notesDeskEl("notesDeskHead").addEventListener("click",(event)=>{
const button=event.target.closest("[data-sort]")
if(button)notesDeskSetSort(button.dataset.sort)
})
surface.addEventListener("click",notesDeskOnClick)
surface.addEventListener("dblclick",notesDeskOnDoubleClick)
surface.addEventListener("keydown",notesDeskOnKeydown)
surface.addEventListener("scroll",notesDeskOnScroll,{passive:true})
surface.addEventListener("pointerdown",notesDeskOnPointerDown)
surface.addEventListener("focus",()=>{if(!notesDesk.keys.length&&notesDesk.items.length&&surface.matches(":focus-visible"))notesDeskSelect(notesDesk.items[0].key,true)})
surface.addEventListener("pointermove",notesDeskOnHover)
surface.addEventListener("pointerleave",notesDeskCardHide)
surface.addEventListener("blur",notesDeskCardHide)
desk.addEventListener("contextmenu",notesDeskOnContextMenu)
;["mousedown","mouseup","auxclick"].forEach((type)=>document.addEventListener(type,notesDeskSideButton,true))
desk.addEventListener("dragstart",(event)=>event.preventDefault())
desk.addEventListener("dragover",notesDeskIgnoreForeignDrop)
desk.addEventListener("drop",notesDeskIgnoreForeignDrop)
document.addEventListener("keydown",notesDeskGlobalKeydown,true)
if(typeof ResizeObserver!=="undefined")new ResizeObserver(()=>{if(notesDeskVisible())notesDeskDrawWindow()}).observe(surface)
else window.addEventListener("resize",()=>{if(notesDeskVisible())notesDeskDrawWindow()})
notesDeskApply()
}
