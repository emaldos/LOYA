let notesTagsSort="count"
const NOTES_TAGS_FIT={short:540,tiny:400,narrow:440,wide:540,rowsMin:5,rowsMax:10,chipsMeasured:60,chunk:80}
const notesTagsCollator=new Intl.Collator(undefined,{numeric:true,sensitivity:"base"})
function notesTagsKey(tag){
return String(tag===undefined||tag===null?"":tag).trim().toLowerCase()
}
function notesTagsParts(text){
const seen=new Set()
return notesSplitTags(text).filter((part)=>{
const key=notesTagsKey(part)
if(seen.has(key))return false
seen.add(key)
return true
})
}
function notesTagsVisible(rows,view){
const needles=view.parts.map(notesTagsKey),one=needles.length===1?needles[0]:""
const rank=(row)=>one?(row.key===one?0:row.key.startsWith(one)?1:2):!needles.length&&!row.on?1:0
const matches=view.only?rows.filter((row)=>view.only.has(row.key)):needles.length?rows.filter((row)=>needles.some((needle)=>row.key.includes(needle))):rows.slice()
const ranks=new Map(matches.map((row)=>[row.key,rank(row)]))
return matches.sort((a,b)=>ranks.get(a.key)-ranks.get(b.key)||(view.sort==="count"?b.count-a.count:0)||notesTagsCollator.compare(a.tag,b.tag)||(a.key<b.key?-1:1))
}
function notesTagsEl(name,className,text){
const el=document.createElement(name)
if(name==="button")el.type="button"
if(className)el.className=className
if(text!==undefined)el.textContent=text
return el
}
function notesTagsIcon(name){
const icon=notesTagsEl("i","icon icon-"+name)
icon.setAttribute("aria-hidden","true")
return icon
}
function notesTagsPaint(el,color){
const hex=NotesPro.normHex(color)
const rgb=notesHexToRgb(hex),light=(rgb.r*0.299+rgb.g*0.587+rgb.b*0.114)/255
el.classList.toggle("coloured",!!hex)
el.classList.toggle("faint",!!hex&&(light<0.22||light>0.82))
if(!hex){["--tag","--tag-soft","--tag-line"].forEach((name)=>el.style.removeProperty(name));return}
const tint=(alpha)=>`rgba(${rgb.r},${rgb.g},${rgb.b},${alpha})`
el.style.setProperty("--tag",hex)
el.style.setProperty("--tag-soft",tint(0.18))
el.style.setProperty("--tag-line",tint(0.6))
}
function notesTagsUsedText(row){
return row.fresh?"new tag":row.count===null?"":row.count===1?"used by 1 note":row.count?`used by ${row.count} notes`:"not used by a saved note yet"
}
function notesTagsLabel(row){
const used=notesTagsUsedText(row),color=`Colour of ${row.tag}`
row.name.textContent=row.tag
row.swatch.title=color
row.swatch.setAttribute("aria-label",color)
row.number.textContent=row.fresh?"new":row.count===null?"":String(row.count)
row.main.title=used?`${row.tag} (${used})`:row.tag
row.main.setAttribute("aria-label",used?`${row.tag}, ${used}`:row.tag)
}
function notesTagsTrap(e,box){
const items=Array.from(box.querySelectorAll("button,input")).filter((item)=>item.tabIndex>=0&&!item.disabled&&!item.closest("[hidden]")&&item.offsetParent!==null)
const first=items[0],last=items[items.length-1],active=document.activeElement
if(!first||active!==(e.shiftKey?first:last))return
e.preventDefault()
;(e.shiftKey?last:first).focus()
}
function notesOpenTagsPicker(){
const run=notesState.editRun,opener=document.getElementById("notesEditorTagsBtn")
const el=notesTagsEl("div","notes-tags-card glass-panel")
el.setAttribute("role","dialog")
el.setAttribute("aria-modal","true")
el.setAttribute("aria-labelledby","notesTagsTitle")
el.innerHTML=`<div class="notes-tags-head"><i class="icon icon-hash" aria-hidden="true"></i><h2 id="notesTagsTitle">Tags</h2><span class="notes-tags-total" id="notesTagsTotal"></span><button type="button" class="notes-tags-x" id="notesTagsClose" title="Close (Esc)" aria-label="Close"><i class="icon icon-close" aria-hidden="true"></i></button></div>
<div class="notes-tags-chosen" role="group" aria-labelledby="notesTagsChosenLabel"><div class="notes-tags-line"><span class="notes-tags-label" id="notesTagsChosenLabel">Selected</span><button type="button" class="notes-tags-link" id="notesTagsClear">Clear all</button></div><div class="notes-tags-chips" id="notesTagsChips"><span class="notes-tags-none" id="notesTagsNone">No tags on this note yet. Pick some below, or type a new name.</span><button type="button" class="notes-tags-more" id="notesTagsMore" aria-pressed="false" hidden></button></div></div>
<div class="notes-tags-search"><i class="icon icon-search" aria-hidden="true"></i><input type="text" id="notesTagsSearch" placeholder="Search tags or type a new one" aria-label="Search tags or type a new one" aria-describedby="notesTagsStatus" autocomplete="off" spellcheck="false"><span class="notes-tags-matches" id="notesTagsMatches"></span><button type="button" class="notes-tags-x" id="notesTagsSearchClear" title="Clear the search" aria-label="Clear the search" hidden><i class="icon icon-close" aria-hidden="true"></i></button></div>
<div class="notes-tags-line notes-tags-tools"><span class="notes-tags-label" id="notesTagsListLabel">All tags</span><button type="button" class="notes-tags-link" id="notesTagsShowAll" hidden>Show all tags</button><div class="notes-tags-sort" role="group" aria-label="Order"><button type="button" data-sort="count">Most used</button><button type="button" data-sort="name">Name</button></div></div>
<div class="notes-tags-scroll" id="notesTagsScroll"><div class="notes-tags-create" id="notesTagsCreate" hidden><button type="button" class="notes-tags-create-main" id="notesTagsCreateMain"><i class="icon icon-add" aria-hidden="true"></i><span id="notesTagsCreateText"></span><kbd id="notesTagsCreateKey">Enter</kbd></button><button type="button" class="notes-tags-swatch" id="notesTagsCreateColor" title="Colour of the new tag" aria-label="Colour of the new tag"><span></span></button></div><div class="notes-tags-message" id="notesTagsMessage"><span id="notesTagsMessageText"></span><button type="button" class="notes-tags-link" id="notesTagsRetry" hidden>Try again</button></div><div class="notes-tags-list" id="notesTagsList" role="group" aria-labelledby="notesTagsListLabel"></div></div>
<div class="notes-tags-foot"><span class="notes-tags-status" id="notesTagsStatus" role="status"></span><span class="notes-tags-hint"><kbd>Arrows</kbd>move<kbd>Space</kbd>select<kbd>Esc</kbd>close</span><button type="button" class="notes-tags-done" id="notesTagsDone">Done</button></div>`
const part=(name)=>el.querySelector("#notesTags"+name)
const search=part("Search"),list=part("List"),scroll=part("Scroll"),chips=part("Chips"),more=part("More"),create=part("Create")
const rows=new Map(),chipOf=new Map()
let shown=[],chosen=new Map(),current=null,target=null,only=null,state="loading",newColor="",colorFrom=null,hadPopover=false,watcher=null,attached=0
const parts=()=>notesTagsParts(search.value)
const missing=()=>parts().filter((name)=>!rows.has(notesTagsKey(name)))
const alive=()=>el.isConnected&&notesSameEdit(run)
const top=()=>{scroll.scrollTop=0}
const say=(text)=>{part("Status").textContent=text;el.classList.toggle("has-status",!!text)}
function close(){
if(watcher)watcher.disconnect()
window.removeEventListener("resize",fit)
notesClosePopover()
if(el.isConnected)closeModal(true)
if(opener)opener.focus({preventScroll:true})
}
function pickColor(anchor,hex,byKeyboard,apply){
const back=()=>{colorFrom=null;if(el.isConnected&&!el.contains(document.activeElement))anchor.focus({preventScroll:true})}
notesOpenColorPopover(anchor,NOTES_TAG_COLOR_PRESETS,(picked)=>{apply(picked==="transparent"?"":picked);back()},hex||"#3b82f6",true)
colorFrom=anchor
const pop=document.getElementById("notesPopover")
if(!pop||!byKeyboard)return
pop.addEventListener("keydown",(e)=>{if(e.key==="Tab")notesTagsTrap(e,pop)})
requestAnimationFrame(()=>requestAnimationFrame(()=>{const first=pop.isConnected&&pop.querySelector("button");if(first)first.focus()}))
}
function saveColor(tag,color){
return bridgeCall("tags.set_color",[tag,color]).then(()=>notesLoadTagColors()).then(()=>{if(el.isConnected)paint(notesTagsKey(tag))}).catch((err)=>showToast(err&&err.message?err.message:"The colour could not be saved.","error"))
}
function paint(key){
const row=rows.get(key),chip=chipOf.get(key)
if(row)notesTagsPaint(row.el,notesTagColor(row.tag))
if(chip)notesTagsPaint(chip,notesTagColor(key))
}
function addRow(tag,count,fresh){
const key=notesTagsKey(tag)
if(!key||rows.has(key))return rows.get(key)
const row={key,tag,count:count===null?null:Number(count)||0,fresh,on:false,el:notesTagsEl("div","notes-tags-row"),main:notesTagsEl("button","notes-tags-main"),swatch:notesTagsEl("button","notes-tags-swatch"),name:notesTagsEl("span","notes-tags-name"),number:notesTagsEl("span","notes-tags-count")}
const box=notesTagsEl("span","notes-tags-box")
box.appendChild(notesTagsIcon("check"))
row.main.append(box,row.name,row.number)
row.main.setAttribute("role","checkbox")
row.main.setAttribute("aria-checked","false")
row.main.tabIndex=-1
row.swatch.tabIndex=-1
row.swatch.appendChild(notesTagsEl("span"))
row.main.addEventListener("click",()=>{row.main.focus({preventScroll:true});setCurrent(row);toggle(row)})
row.main.addEventListener("focus",()=>setCurrent(row))
row.swatch.addEventListener("click",(e)=>{setCurrent(row);pickColor(row.swatch,NotesPro.normHex(notesTagColor(row.tag)),e.detail===0,(color)=>saveColor(row.tag,color))})
row.el.append(row.main,row.swatch)
rows.set(key,row)
notesTagsLabel(row)
notesTagsPaint(row.el,notesTagColor(tag))
return row
}
function addChip(key,name){
const chip=notesTagsEl("span","notes-tags-chip"),text=notesTagsEl("span","notes-tags-chip-name",name),remove=notesTagsEl("button","notes-tags-chip-x")
text.title=name
remove.title=`Remove ${name}`
remove.setAttribute("aria-label",`Remove ${name}`)
remove.appendChild(notesTagsIcon("close"))
remove.addEventListener("click",()=>{
const around=Array.from(chipOf.values()).filter((item)=>!item.hidden),at=around.indexOf(chip),next=around[at+1]||around[at-1]
toggle(rows.get(key))
const beside=next&&next.isConnected&&!next.hidden?next.querySelector("button"):null
;(beside||search).focus({preventScroll:true})
})
chip.append(text,remove)
chips.insertBefore(chip,more)
chipOf.set(key,chip)
notesTagsPaint(chip,notesTagColor(key))
}
function sync(){
chosen=new Map(notesEditorTagsArray().map((name)=>[notesTagsKey(name),name]))
chipOf.forEach((chip,key)=>{if(!chosen.has(key)){chip.remove();chipOf.delete(key)}})
chosen.forEach((name,key)=>{addRow(name,null,state==="ready");if(!chipOf.has(key))addChip(key,name)})
rows.forEach((row)=>{
const on=chosen.has(row.key)
if(on===row.on)return
row.on=on
row.el.classList.toggle("on",on)
row.main.setAttribute("aria-checked",on?"true":"false")
})
part("Total").textContent=chosen.size?`${chosen.size} selected`:"none selected"
part("None").hidden=chosen.size>0
part("Clear").classList.toggle("off",chosen.size<2)
part("Clear").disabled=chosen.size<2
fitChips()
}
function fitChips(){
const all=Array.from(chipOf.values()),limit=el.classList.contains("is-short")?1:2
all.forEach((chip,index)=>{chip.hidden=index>=NOTES_TAGS_FIT.chipsMeasured})
more.hidden=true
const open=()=>all.filter((chip)=>!chip.hidden)
const lines=(items)=>{const tops=[];return items.map((item)=>{const line=tops.indexOf(item.offsetTop);return line<0?tops.push(item.offsetTop)-1:line})}
const before=open()
lines(before).forEach((line,index)=>{if(line>=limit)before[index].hidden=true})
let left=open()
if(left.length===all.length)return
more.hidden=false
for(;;){
more.textContent="+"+(all.length-left.length)
if(left.length<2||lines(left.concat(more)).pop()<limit)break
left.pop().hidden=true
}
more.title=`Show the ${all.length} selected tags in the list`
more.setAttribute("aria-label",`${all.length-left.length} more selected, show all ${all.length} in the list`)
}
function toggle(row){
if(!alive()){close();return}
const was=chosen.has(row.key)
notesToggleEditorTag(chosen.get(row.key)||row.tag)
sync()
say(`${row.tag} ${was?"removed":"added"}`)
}
function setCurrent(row){
if(current===row)return
if(current)current.main.tabIndex=current.swatch.tabIndex=-1
current=row
if(row)row.main.tabIndex=row.swatch.tabIndex=0
}
function setTarget(row){
if(target)target.el.classList.remove("target")
target=row
if(row)row.el.classList.add("target")
}
function attach(wanted){
const end=Math.min(shown.length,wanted)
if(end<=attached)return
list.append(...shown.slice(attached,end).map((row)=>row.el))
attached=end
}
function refresh(){
const wanted=parts(),absent=missing(),one=wanted.length===1?notesTagsKey(wanted[0]):""
shown=notesTagsVisible(Array.from(rows.values()),{parts:wanted,sort:notesTagsSort,only})
attached=0
list.replaceChildren()
attach(NOTES_TAGS_FIT.chunk)
setCurrent(shown.includes(current)?current:shown[0]||null)
setTarget(one?rows.get(one)||shown.find((row)=>!row.on)||shown[0]||null:null)
const offer=state!=="loading"&&(absent.length>0||wanted.length>1),text=(wanted.length===1?"Create ":"Add ")+wanted.map((name)=>`"${name}"`).join(", ")
create.hidden=!offer
create.classList.toggle("target",!target)
part("CreateText").textContent=text
part("CreateMain").title=text
part("CreateKey").textContent=target?"Ctrl Enter":"Enter"
part("CreateColor").hidden=!absent.length
part("SearchClear").hidden=!search.value
part("Matches").textContent=state==="loading"?"":wanted.length?`${shown.length} of ${rows.size}`:rows.size===1?"1 tag":`${rows.size} tags`
part("ListLabel").textContent=only?"Selected tags":wanted.length?"Matching tags":"All tags"
part("ShowAll").hidden=!only
el.classList.toggle("only",!!only)
more.setAttribute("aria-pressed",only?"true":"false")
el.querySelectorAll("[data-sort]").forEach((button)=>button.setAttribute("aria-pressed",button.dataset.sort===notesTagsSort?"true":"false"))
message(wanted)
say(state==="loading"||!offer&&!target?"":!target?(wanted.length===1?`Enter creates ${wanted[0]}`:`Enter adds all ${wanted.length}`):target.on?`${target.tag} is already on this note`:`Enter adds ${target.tag}`)
}
function message(wanted){
const text=state==="loading"?"Loading the tags...":state==="failed"?"The tags could not be loaded. You can still type a new one.":shown.length?"":wanted.length===1?`No tag matches "${wanted[0]}".`:wanted.length?"None of these tags exists yet.":"No tags yet. Type a name above to create the first one."
part("Message").hidden=!text
part("MessageText").textContent=text
part("Retry").hidden=state!=="failed"
}
function createWanted(){
if(state==="loading"){say("Loading the tags...");return}
if(!alive()){close();return}
const wanted=parts(),absent=missing(),color=newColor
if(!wanted.length)return
wanted.forEach((name)=>{
const row=addRow(name,0,true)
if(!notesEditorTagsArray().some((tag)=>notesTagsKey(tag)===row.key))notesToggleEditorTag(row.tag)
})
sync()
clearSearch()
say(absent.length===1?`${absent[0]} created and added`:absent.length?`${absent.length} tags created and added`:`${wanted.length} tags added`)
if(color)absent.reduce((before,name)=>before.then(()=>saveColor(name,color)),Promise.resolve())
}
function clearSearch(){
search.value=""
newColor=""
only=null
notesTagsPaint(create,"")
refresh()
top()
search.focus({preventScroll:true})
}
function enter(e){
const wanted=parts()
if(!wanted.length)return
if(state==="loading"){say("Loading the tags...");return}
if(!target||((e.ctrlKey||e.metaKey)&&missing().length)){createWanted();return}
if(target.on)say(`${target.tag} is already on this note`)
else toggle(target)
search.select()
}
function columns(){
let count=1
while(count<attached&&shown[count].el.offsetTop===shown[0].el.offsetTop)count++
return count
}
function focusRow(row){
attach(shown.indexOf(row)+NOTES_TAGS_FIT.chunk/2)
row.main.focus({preventScroll:true})
setCurrent(row)
row.el.scrollIntoView({block:"nearest"})
}
function rowKey(e,row){
const at=shown.indexOf(row),across=columns(),page=Math.max(1,Math.floor(scroll.clientHeight/(row.el.offsetHeight||1))-1)*across
if(e.key==="ArrowUp"&&at<across){search.focus({preventScroll:true});top();return true}
const step={ArrowUp:-across,ArrowDown:across,ArrowLeft:-1,ArrowRight:1,PageUp:-page,PageDown:page,Home:-shown.length,End:shown.length}[e.key]
if(step===undefined)return false
focusRow(shown[Math.max(0,Math.min(shown.length-1,at+step))])
return true
}
function onKey(e){
if(e.key==="Tab"){notesTagsTrap(e,el);return}
if(e.isComposing)return
const plain=!e.ctrlKey&&!e.altKey&&!e.metaKey,typed=plain&&e.key.length===1
if(typed)e.stopPropagation()
if(e.target===search){
if(e.key==="Enter"){e.preventDefault();enter(e)}
else if(e.key==="ArrowDown"&&shown.length){e.preventDefault();focusRow(target||shown[0])}
return
}
const row=shown.find((item)=>item.main===e.target||item.swatch===e.target)
if(row&&plain&&rowKey(e,row)){e.preventDefault();return}
if(row&&typed&&e.key!==" ")search.focus({preventScroll:true})
}
function fit(){
if(!el.isConnected){window.removeEventListener("resize",fit);return}
const height=el.parentNode.clientHeight
el.classList.toggle("is-short",height<NOTES_TAGS_FIT.short)
el.classList.toggle("is-tiny",height<NOTES_TAGS_FIT.tiny)
el.classList.toggle("is-narrow",el.clientWidth<NOTES_TAGS_FIT.narrow)
fitChips()
}
function reserve(){
const known=new Set((notesState.notes||[]).flatMap((note)=>notesSplitTags(note.tags).map(notesTagsKey))).size||NOTES_TAGS_FIT.rowsMax*2
const lines=Math.ceil(known/(el.clientWidth>=NOTES_TAGS_FIT.wide?2:1))
scroll.style.setProperty("--rows",String(lines>NOTES_TAGS_FIT.rowsMax?NOTES_TAGS_FIT.rowsMax+0.4:Math.max(NOTES_TAGS_FIT.rowsMin,lines)))
}
function load(){
state="loading"
refresh()
return bridgeCall("notes.tags").then((found)=>{
if(!el.isConnected)return
state="ready"
;(found||[]).forEach((item)=>{
const row=addRow(item.tag,item.count,false)
if(!row||row.count!==null)return
row.tag=item.tag
row.count=Number(item.count)||0
notesTagsLabel(row)
})
rows.forEach((row)=>{if(row.count===null){row.fresh=true;notesTagsLabel(row)}})
sync()
refresh()
}).catch(()=>{
if(!el.isConnected)return
state="failed"
refresh()
})
}
const backdrop=openModal(el,{closeOnBackdrop:false,onEscape:(e)=>{
e.preventDefault()
e.stopPropagation()
if(!document.getElementById("notesPopover")){close();return false}
notesClosePopover()
if(colorFrom&&colorFrom.isConnected)colorFrom.focus({preventScroll:true})
colorFrom=null
return false
}})
backdrop.addEventListener("pointerdown",()=>{hadPopover=!!document.getElementById("notesPopover")})
backdrop.addEventListener("mousedown",(e)=>{
if(e.target!==backdrop)return
e.preventDefault()
if(!hadPopover)close()
})
el.addEventListener("keydown",onKey)
scroll.addEventListener("scroll",()=>{if(scroll.scrollTop+scroll.clientHeight*2>scroll.scrollHeight)attach(attached+NOTES_TAGS_FIT.chunk)},{passive:true})
search.addEventListener("input",()=>{only=null;refresh();top()})
part("SearchClear").addEventListener("click",clearSearch)
part("ShowAll").addEventListener("click",clearSearch)
part("Close").addEventListener("click",close)
part("Done").addEventListener("click",close)
part("Clear").addEventListener("click",()=>{
if(!alive()){close();return}
const count=chosen.size
notesSetEditorTags([])
notesMarkDirty()
sync()
say(`${count} tags removed`)
search.focus({preventScroll:true})
})
more.addEventListener("click",()=>{
search.value=""
only=only?null:new Set(chosen.keys())
refresh()
top()
})
part("Retry").addEventListener("click",()=>{search.focus({preventScroll:true});load()})
part("CreateMain").addEventListener("click",createWanted)
part("CreateColor").addEventListener("click",(e)=>pickColor(part("CreateColor"),newColor,e.detail===0,(color)=>{newColor=color;notesTagsPaint(create,color)}))
el.querySelectorAll("[data-sort]").forEach((button)=>button.addEventListener("click",()=>{notesTagsSort=button.dataset.sort;refresh();top()}))
reserve()
sync()
fit()
if(typeof ResizeObserver==="undefined")window.addEventListener("resize",fit)
else{watcher=new ResizeObserver(fit);watcher.observe(backdrop)}
load()
search.focus({preventScroll:true})
}
