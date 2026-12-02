const LoyaCommandForm=(function(){
const T=LoyaCommandText
const FOCUSABLE="button:not([disabled]),input:not([disabled]),textarea:not([disabled]),summary,[tabindex]:not([tabindex='-1'])"
const TYPES=["Linux Shell","PowerShell","CMD","SQL","Other"]
const NOISE=["stealthy","normal","noisy","destructive"]
const REQUIRED={cmd_note_title:"Give the command a title.",category:"Choose or type a category.",sub_category:"Choose or type a sub category.",command:"Write the command first."}
const FIELDS={cmd_note_title:"Title",type:"Type",noise_level:"Noise",category:"Category",sub_category:"Sub",description:"Desc",tags:"Tags",command:"Command"}
let current=null,held=null,watching=false
const esc=(value)=>String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
const locked=()=>{const overlay=document.getElementById("lockOverlay");return !!overlay&&!overlay.classList.contains("hidden")}
function lockChanged(){
if(locked()){if(current)current.lock();return}
if(!held)return
const kept=held
held=null
Promise.resolve(kept.run).then((stored)=>{
if(stored===true)return
open(kept.options,kept)
showToast("The command you were writing is back as it was before the lock.")
})
}
function watchLock(){
const overlay=document.getElementById("lockOverlay")
if(watching||!overlay||typeof MutationObserver==="undefined")return
watching=true
new MutationObserver(lockChanged).observe(overlay,{attributes:true,attributeFilter:["class"]})
}
function leave(){return current?current.close(true):Promise.resolve(true)}
function beforePage(key){
if(!current)return null
const page=document.querySelector(".page.active")
return page&&page.dataset.page===key?null:leave()
}
function typeChoice(value){
const known=TYPES.find((type)=>type.toLowerCase()===String(value||"").toLowerCase())
if(!value)return {type:TYPES[0],other:""}
return known?{type:known,other:""}:{type:"Other",other:String(value)}
}
function signature(data){return JSON.stringify([data.cmd_note_title,data.command_type,data.noise_level,data.category,data.sub_category,data.description,data.tags,data.command,data.align].map((value)=>value===undefined||value===null?"":String(value)))}
function fieldOfError(message){
const text=String(message||"").toLowerCase()
if(text.includes("tags"))return "tags"
if(text.includes("sub category"))return "sub_category"
if(text.includes("category"))return "category"
if(text.includes("title"))return "cmd_note_title"
if(/^command is required/.test(text))return "command"
return ""
}
function check(data,options){
const errors={}
;(options.required||["command"]).forEach((name)=>{if(!String(data[name]||"").trim())errors[name]=REQUIRED[name]})
if(options.tagMax&&typeof NotesEd!=="undefined"){const state=NotesEd.cmdTagState(data.tags,options.tagsBefore||"");if(!state.ok)errors.tags=state.message}
return errors
}
function tagCounter(text,options){
const tags=typeof NotesEd!=="undefined"?NotesEd.cmdTagList(text):String(text||"").split(/[,;]/).map((tag)=>tag.trim()).filter(Boolean)
return options.tagMax?{label:tags.length+" / "+options.tagMax,full:tags.length>=options.tagMax}:{label:tags.length===1?"1 tag":tags.length+" tags",full:false}
}
function testRunReady(){return typeof LoyaValuePicker!=="undefined"&&!!LoyaValuePicker&&typeof termDispatchRun==="function"}
function chipModel(list,live){
const find=T.lookup(live&&live.map)
const counts=new Map()
list.forEach((span)=>{
const ignored=span.kind==="ignored"
const id=(ignored?"!":"")+span.key
const chip=counts.get(id)||{key:span.key,ignored,count:0,spans:[]}
chip.count++
chip.spans.push(span)
if(!ignored){
const value=live&&live.name?find(span.key):undefined
const set=value!==undefined&&value!==null&&String(value)!==""
const several=!set&&live&&live.name?Number((live.choices||{})[span.key.toLowerCase()])||0:0
chip.state=!live||!live.name?"none":set?"set":several>1?"choose":"missing"
chip.value=set?(T.isSecret(span.key)?T.MASK:String(value)):several>1?several+" values":""
}
counts.set(id,chip)
})
return Array.from(counts.values())
}
function refusal(editor,range,result){
const found=editor.explained.find((item)=>item.kind==="plain"&&item.reason&&item.number>0&&item.start<range.end&&item.end>range.start)
const name=result.refused[0].name
return found?"{"+(name.length>40?name.slice(0,40)+"...":name)+"}: "+found.reason:result.refused[0].reason
}
function menuModel(hit,editor,context){
const out=[]
const span=hit.selection?null:hit.span
const word=(key)=>"{"+key+"}"
if(hit.range){
const result=hit.selection||!span||span.kind==="ignored"?editor.force(hit.range):null
const touches=hit.selection?/[{}]/.test(editor.text.slice(hit.range.start,hit.range.end)):!!hit.pair
if(hit.selection&&touches&&result){
if(result.count)out.push({label:result.count===1?"Element":"Element ("+result.count+" in the selection)",icon:"target",run:()=>editor.apply(result.text),note:result.refused.length?result.refused.length+" left out: "+result.refused[0].reason:""})
else if(result.refused.length)out.push({label:"Element",icon:"target",disabled:true,note:refusal(editor,hit.range,result)})
}else if(!hit.selection&&!span&&hit.pair&&result){
if(result.count)out.push({label:"Element",icon:"target",note:editor.reason(hit.pair.start),run:()=>editor.apply(result.text)})
else if(result.refused.length)out.push({label:"Element",icon:"target",disabled:true,note:refusal(editor,hit.range,result)})
}
}
if(span){
const ignored=span.kind==="ignored"
const same=editor.spans.filter((item)=>item.key===span.key&&(item.kind==="ignored")===ignored).length
out.push({label:ignored?"Use as element":"Ignore - Not element",icon:ignored?"target":"eye-off",run:()=>editor.toggle(span)})
if(same>1)out.push({label:(ignored?"Use all ":"Ignore all ")+word(span.key)+(ignored?" as elements":" in this command"),icon:ignored?"target":"eye-off",note:same+" times",run:()=>editor.toggleAll(span.key,span.kind)})
if(!ignored){
out.push({label:"Set value for the live target",icon:"edit",disabled:!context.live||!context.live.name,note:context.live&&context.live.name?context.live.name:"No live target",run:()=>context.setValue(span)})
out.push({label:"Find in Targets",icon:"search",disabled:!!context.findBlocked,note:context.findBlocked||"",run:()=>context.find(span)})
}
}
if(out.length)out.push({sep:true})
const selected=editor.input.selectionStart!==editor.input.selectionEnd
out.push({label:"Undo",icon:"undo",keys:"Ctrl+Z",run:()=>{if(!editor.undo())document.execCommand("undo")}})
out.push({label:"Redo",icon:"redo",keys:"Ctrl+Y",run:()=>{if(!editor.redo())document.execCommand("redo")}})
out.push({label:"Cut",icon:"cut",keys:"Ctrl+X",disabled:!selected,run:()=>document.execCommand("cut")})
out.push({label:"Copy",icon:"copy",keys:"Ctrl+C",disabled:!selected,run:()=>document.execCommand("copy")})
out.push({label:"Paste",icon:"paste",keys:"Ctrl+V",run:()=>context.paste()})
out.push({label:"Select all",icon:"text",keys:"Ctrl+A",run:()=>editor.input.select()})
return out
}
const menuState={el:null,items:[],index:-1,owner:null}
function menuClose(){
if(!menuState.el)return
menuState.el.remove()
if(menuState.owner)menuState.owner.removeAttribute("aria-activedescendant")
menuState.el=null
document.removeEventListener("mousedown",menuOutside,true)
window.removeEventListener("blur",menuClose)
}
function menuOutside(event){if(menuState.el&&!menuState.el.contains(event.target))menuClose()}
function menuMark(index){
menuState.index=index
Array.from(menuState.el.querySelectorAll(".cmdform-menu-item")).forEach((item,at)=>{
item.classList.toggle("active",at===index)
if(at===index&&menuState.owner)menuState.owner.setAttribute("aria-activedescendant",item.id)
})
}
function menuStep(step){
const usable=menuState.items.map((item,at)=>item.disabled?-1:at).filter((at)=>at>=0)
if(!usable.length)return
const place=usable.indexOf(menuState.index)
menuMark(place<0?(step>0?usable[0]:usable[usable.length-1]):usable[(place+step+usable.length)%usable.length])
}
function menuRun(index){
const item=menuState.items[index]
if(!item||item.disabled)return
menuClose()
item.run()
}
function menuKey(event){
if(!menuState.el)return false
const key=event.key
if(key==="Escape"||key==="Tab")menuClose()
else if(key==="ArrowDown")menuStep(1)
else if(key==="ArrowUp")menuStep(-1)
else if(key==="Home"||key==="End"){menuState.index=-1;menuStep(key==="Home"?1:-1)}
else if(key==="Enter"||key===" ")menuRun(menuState.index)
else if(["Control","Shift","Alt","Meta"].includes(key))return false
else{menuClose();return false}
event.preventDefault()
event.stopImmediatePropagation()
return true
}
function menuOpen(model,x,y,owner,keyboard){
menuClose()
const el=document.createElement("div")
el.className="cmdform-menu"
el.setAttribute("role","menu")
menuState.items=model.filter((item)=>!item.sep)
menuState.owner=owner
menuState.index=-1
let at=0
model.forEach((item)=>{
if(item.sep){const line=document.createElement("div");line.className="cmdform-menu-sep";line.setAttribute("role","separator");el.appendChild(line);return}
const index=at++
const button=document.createElement("button")
button.type="button"
button.tabIndex=-1
button.id="cmdFormMenu"+index
button.className="cmdform-menu-item"
button.setAttribute("role","menuitem")
button.disabled=!!item.disabled
button.setAttribute("aria-disabled",item.disabled?"true":"false")
button.innerHTML=`<i class="icon icon-${esc(item.icon)}"></i><span class="cmdform-menu-text"><span class="cmdform-menu-label">${esc(item.label)}</span>${item.note?`<span class="cmdform-menu-note">${esc(item.note)}</span>`:""}</span>${item.keys?`<kbd>${esc(item.keys)}</kbd>`:""}`
button.addEventListener("mousemove",()=>{if(!item.disabled)menuMark(index)})
button.addEventListener("click",()=>menuRun(index))
el.appendChild(button)
})
el.addEventListener("mousedown",(event)=>event.preventDefault())
el.addEventListener("contextmenu",(event)=>event.preventDefault())
document.body.appendChild(el)
menuState.el=el
el.style.left=Math.round(Math.max(8,Math.min(x,window.innerWidth-el.offsetWidth-8)))+"px"
el.style.top=Math.round(Math.max(8,y+el.offsetHeight+8>window.innerHeight?Math.min(y,window.innerHeight)-el.offsetHeight-4:y))+"px"
if(parseFloat(el.style.top)+el.offsetHeight>window.innerHeight-4)el.style.top=Math.max(8,window.innerHeight-el.offsetHeight-8)+"px"
document.addEventListener("mousedown",menuOutside,true)
window.addEventListener("blur",menuClose)
if(keyboard)menuStep(1)
}
function markup(options){
const input=(name,label,extra,hint)=>`<div class="cmdform-field" data-field="${name}"><div class="cmdform-label"><label for="cmdForm${FIELDS[name]}">${label}</label>${hint||""}</div><input type="text" id="cmdForm${FIELDS[name]}" autocomplete="off" aria-describedby="cmdFormError${FIELDS[name]}"${extra||""}><p class="cmdform-error" id="cmdFormError${FIELDS[name]}" role="alert"></p></div>`
const select=(name,label,items)=>`<div class="cmdform-field" data-field="${name}"><div class="cmdform-label"><label for="cmdForm${FIELDS[name]}">${label}</label></div><select id="cmdForm${FIELDS[name]}">${items.map((item)=>`<option value="${esc(item)}">${esc(item.charAt(0).toUpperCase()+item.slice(1))}</option>`).join("")}</select></div>`
const need=(name)=>(options.required||["command"]).includes(name)?' <span class="cmdform-need" aria-hidden="true">*</span>':""
return `<div class="cmdform-head"><i class="icon icon-command-line cmdform-head-icon"></i><div class="cmdform-head-text"><h2 id="cmdFormTitleText">${esc(options.title)}</h2>${options.subtitle?`<p>${esc(options.subtitle)}</p>`:""}</div><button type="button" class="cmdform-x" id="cmdFormX" aria-label="Close" title="Close (Esc)"><i class="icon icon-close"></i></button></div>
<div class="cmdform-body">
<div class="cmdform-warning hidden" id="cmdFormWarning" role="status"></div>
${input("cmd_note_title","Title"+need("cmd_note_title"),' list="cmdFormTitles" placeholder="What this command does"')}
<div class="cmdform-field cmdform-command" data-field="command">
<div class="cmdform-label"><label for="cmdFormCommand">Command${need("command")}</label><span class="cmdform-size" id="cmdFormSize"></span>${testRunReady()?'<button type="button" class="cmdform-link" id="cmdFormTestRun"><i class="icon icon-play"></i> Test run</button>':""}<button type="button" class="cmdform-link" id="cmdFormElementsBtn" aria-expanded="false" aria-controls="cmdFormElements"><span class="cmdform-braces" aria-hidden="true">{ }</span> Insert element</button></div>
<div class="cmdform-elements hidden" id="cmdFormElements"><input type="text" id="cmdsElementsSearch" placeholder="Search elements..." aria-label="Search elements" autocomplete="off"><div class="cmds-elements-list" id="cmdsElementsList"></div></div>
<div class="cmdform-editor" id="cmdFormEditor"></div>
<p class="cmdform-error" id="cmdFormErrorCommand" role="alert"></p>
<div class="cmdform-found" id="cmdFormFound" role="group" aria-label="Elements in this command"><span class="cmdform-found-none" id="cmdFormNone">No elements. Write {IPv4} to use a value of the live target.</span></div>
<div class="cmdform-value hidden" id="cmdFormValue"></div>
<div class="cmdform-runs hidden" id="cmdFormRuns"><button type="button" class="cmdform-preview" id="cmdFormPreview" aria-expanded="false" aria-controls="cmdFormFull"><i class="icon icon-caret-right"></i><span class="cmdform-preview-label"></span><code></code></button><div class="cmdform-full" id="cmdFormFull" role="region" aria-label="The whole command as it runs" tabindex="0" hidden></div></div>
</div>
<div class="cmdform-row">
${select("type","Shell type",TYPES)}
${options.noise?select("noise_level","Noise",NOISE):""}
${input("category","Category"+need("category"),' list="cmdFormCategories"')}
${input("sub_category","Sub category"+need("sub_category"),' list="cmdFormSubs"')}
</div>
<div class="cmdform-field hidden" id="cmdFormOtherWrap"><div class="cmdform-label"><label for="cmdFormOther">Custom shell type</label></div><input type="text" id="cmdFormOther" autocomplete="off" placeholder="Python, MSF, Cypher..."></div>
${input("description","Description",' placeholder="When to use it, what to look for"')}
${input("tags","Tags",' placeholder="recon, web"','<span class="cmdform-count" id="cmdFormCount" aria-live="polite"></span>')}
${options.align?`<details class="cmdform-more" id="cmdFormMore"><summary>Advanced</summary><div class="cmdform-field"><div class="cmdform-label" id="cmdFormAlignLabel">Place of the block in the note</div><div class="cmdform-seg" role="radiogroup" aria-labelledby="cmdFormAlignLabel">${[["","Full width"],["left","Left"],["center","Centre"],["right","Right"]].map(([value,label])=>`<button type="button" role="radio" data-align="${value}" aria-checked="false">${label}</button>`).join("")}</div></div></details>`:""}
<datalist id="cmdFormTitles"></datalist><datalist id="cmdFormCategories"></datalist><datalist id="cmdFormSubs"></datalist>
</div>
<div class="cmdform-foot"><p class="cmdform-hint"><kbd>Ctrl+Enter</kbd> ${esc(options.saveLabel||"Save")} <span class="cmdform-hint-more"><kbd>Right click</kbd> on <span class="cmd-card-el cmd-card-el-element">{ }</span> for its menu</span></p><p class="cmdform-error cmdform-error-foot" id="cmdFormErrorAll" role="alert"></p><button type="button" class="cmdform-cancel" id="cmdFormCancel">Cancel</button><button type="button" class="cmdform-save" id="cmdFormSave">${esc(options.saveLabel||"Save")}</button></div>`
}
function open(options,resumed){
if(current)return leave().then((free)=>free?open(options,resumed):null)
watchLock()
const values=Object.assign({cmd_note_title:"",command_type:"",noise_level:"normal",category:"",sub_category:"",description:"",tags:"",command:"",align:""},options.values||{},resumed?resumed.values:{})
const before=document.activeElement
const backdrop=document.createElement("div")
backdrop.id="cmdForm"
backdrop.className="cmdform-backdrop"
const box=document.createElement("div")
box.className="cmdform"
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-labelledby","cmdFormTitleText")
box.innerHTML=markup(options)
backdrop.appendChild(box)
const part=(id)=>box.querySelector("#"+id)
const fieldInput=(name)=>part("cmdForm"+FIELDS[name])
let live=null,saving=false,saveRun=null,busy=null,closed=false,elementRows=null,history={tags:[]},chipFrame=0,startSignature="",guarding=false,baseline=null,fullOpen=false
let editor=null
editor=LoyaCommandEditor.create(part("cmdFormEditor"),{id:"cmdFormCommand",label:"Command",placeholder:"nmap -sV {IPv4}    type { for an element",value:values.command,onChange:()=>changed(),onMenu:(hit)=>openMenu(hit)})
editor.input.setAttribute("aria-describedby","cmdFormErrorCommand")
const typeSelect=part("cmdFormType"),other=part("cmdFormOther")
const choice=typeChoice(values.command_type)
typeSelect.value=choice.type
other.value=choice.other
;["cmd_note_title","category","sub_category","description","tags"].forEach((name)=>{fieldInput(name).value=values[name]||""})
if(options.noise)part("cmdFormNoise").value=NOISE.includes(values.noise_level)?values.noise_level:"normal"
let align=values.align||""
function showAlign(){box.querySelectorAll(".cmdform-seg button").forEach((button)=>{const on=button.dataset.align===align;button.setAttribute("aria-checked",on?"true":"false");button.tabIndex=on?0:-1})}
function syncOther(){part("cmdFormOtherWrap").classList.toggle("hidden",typeSelect.value!=="Other")}
function read(){
const data={cmd_note_title:fieldInput("cmd_note_title").value.trim(),command_type:typeSelect.value==="Other"?(other.value.trim()||"Other"):typeSelect.value,category:fieldInput("category").value.trim(),sub_category:fieldInput("sub_category").value.trim(),description:fieldInput("description").value.trim(),tags:fieldInput("tags").value.trim(),command:editor.value()}
if(options.noise)data.noise_level=part("cmdFormNoise").value
if(options.align)data.align=align
return data
}
const dirty=()=>!!editor&&signature(read())!==startSignature
function showErrors(errors,overall){
Object.keys(FIELDS).forEach((name)=>{
const line=part("cmdFormError"+FIELDS[name]),field=box.querySelector(`[data-field="${name}"]`)
if(!line||!field)return
line.textContent=errors[name]||""
field.classList.toggle("has-error",!!errors[name])
const control=name==="command"?editor.input:fieldInput(name)
control.setAttribute("aria-invalid",errors[name]?"true":"false")
})
part("cmdFormErrorAll").textContent=overall||""
const first=["cmd_note_title","command","category","sub_category","description","tags"].find((name)=>errors[name])
if(first){const control=first==="command"?editor.input:fieldInput(first);control.focus();control.closest(".cmdform-field").scrollIntoView({block:"nearest"})}
}
function clearError(name){
const line=part("cmdFormError"+FIELDS[name]),field=box.querySelector(`[data-field="${name}"]`)
if(line&&line.textContent){line.textContent="";field.classList.remove("has-error");(name==="command"?editor.input:fieldInput(name)).setAttribute("aria-invalid","false")}
if(part("cmdFormErrorAll").textContent)part("cmdFormErrorAll").textContent=""
}
function changed(){
if(!editor)return
clearError("command")
if(!chipFrame)chipFrame=requestAnimationFrame(drawFound)
}
function setText(node,value){
if(node.firstChild&&node.firstChild.nodeType===3){if(node.firstChild.nodeValue!==value)node.firstChild.nodeValue=value}
else if(value)node.appendChild(document.createTextNode(value))
}
const chips=[]
function newChip(){
const button=document.createElement("button")
button.type="button"
button.innerHTML='<span class="cmdform-chip-key"></span><span class="cmdform-chip-value"></span><span class="cmdform-chip-count"></span>'
const item={button,chip:null,next:0}
const own=()=>editor.spans.filter((span)=>span.key===item.chip.key&&(span.kind==="ignored")===item.chip.ignored)
button.addEventListener("click",()=>{const list=own();if(list.length)editor.go(list[item.next++%list.length])})
button.addEventListener("contextmenu",(event)=>{
event.preventDefault()
const span=own()[0],box=button.getBoundingClientRect(),mouse=event.button===2
if(span)openMenu({x:mouse?event.clientX:box.left,y:mouse?event.clientY:box.bottom+4,span,pair:null,selection:null,range:null,keyboard:!mouse})
})
part("cmdFormFound").appendChild(button)
chips.push(item)
return item
}
function drawFound(){
chipFrame=0
if(closed)return
setText(part("cmdFormSize"),editor.text.length+" chars, "+editor.text.split("\n").length+(editor.text.includes("\n")?" lines":" line"))
const model=chipModel(editor.spans,live)
model.forEach((chip,index)=>{
const item=chips[index]||newChip(),button=item.button
if(!item.chip||item.chip.key!==chip.key||item.chip.ignored!==chip.ignored)item.next=0
item.chip=chip
button.hidden=false
button.className="cmdform-chip "+(chip.ignored?"is-ignored":"is-element is-"+chip.state)
setText(button.children[0],"{"+chip.key+"}")
setText(button.children[1],chip.ignored?"not an element":chip.state==="none"?"":chip.state==="set"||chip.state==="choose"?chip.value:"no value")
setText(button.children[2],chip.count>1?"x"+chip.count:"")
button.title=chip.ignored?"Not an element: sent as it is written. Click to go to it.":chip.state==="missing"?"The live target has no value for it. Click to go to it.":chip.state==="choose"?"The live profile has "+chip.value+" for it: a run asks which one to use. Click to go to it.":"Click to go to it."
})
chips.slice(model.length).forEach((item)=>{item.button.hidden=true})
part("cmdFormNone").hidden=!!model.length
const line=part("cmdFormPreview"),full=part("cmdFormFull")
const show=!!(live&&live.name&&editor.text.trim())
part("cmdFormRuns").classList.toggle("hidden",!show)
if(!show)return
const text=T.preview(editor.value(),live.map)
const shown=text.length>2000?text.slice(0,2000)+"...":text
setText(line.querySelector(".cmdform-preview-label"),"Runs on "+live.name)
setText(line.querySelector("code"),shown)
line.title=fullOpen?"Show one line":"Show the whole command"
line.setAttribute("aria-expanded",fullOpen?"true":"false")
full.hidden=!fullOpen
if(fullOpen)drawFull(full,T.filledParts(editor.value(),live.map))
}
function drawFull(full,parts){
parts.forEach((item,index)=>{
let cell=full.children[index]
if(!cell)cell=full.appendChild(document.createElement("span"))
const name=item.state?"cmdform-full-"+item.state:""
if(cell.className!==name)cell.className=name
const title=item.state==="missing"?"The live target has no value for it":""
if(cell.title!==title)cell.title=title
setText(cell,item.text)
})
for(let index=parts.length;index<full.children.length;index++){setText(full.children[index],"");if(full.children[index].className)full.children[index].className=""}
}
function testRun(){
const text=editor.value()
if(!text.trim()){showToast("Nothing to run","error");return null}
const noise=options.noise?part("cmdFormNoise").value:values.noise_level
const meta={noise_level:noise,confirmMode:typeof termState!=="undefined"?termState.commandRunConfirm:"risky",source:"command"}
const title=fieldInput("cmd_note_title").value.trim()||"Test run"
return LoyaValuePicker.resolveForRun([text],{title,mode:"command"}).then((resolution)=>{
if(!resolution)return null
if(resolution.each&&resolution.each.values.length>1&&typeof termRunEach==="function")return termRunEach(LoyaValuePicker.runItems(text,resolution,title),title,Object.assign(meta,{resolution}))
const filled=LoyaElements.resolve(text,resolution.map,resolution.names)
return termDispatchRun(filled.text,Object.assign(meta,{unresolved:filled.missing,lookalikes:filled.lookalikes,resolution}))
}).catch((err)=>showToast(err&&err.message?err.message:"Run failed","error"))
}
function loadLive(){return bridgeCall("search.live_target").catch(()=>null).then((found)=>{if(closed)return;live=found&&found.name?found:null;drawFound()})}
function rows(){
if(!elementRows)elementRows=bridgeCall("commands.target_elements",["",0]).catch(()=>{elementRows=null;return []})
return elementRows
}
function setValue(span){
const holder=part("cmdFormValue")
const secret=T.isSecret(span.key)
holder.innerHTML=`<label for="cmdFormValueInput">{${esc(span.key)}} for ${esc(live?live.name:"")}</label><input type="${secret?"password":"text"}" id="cmdFormValueInput" autocomplete="off"><button type="button" class="cmdform-cancel" id="cmdFormValueCancel">Cancel</button><button type="button" class="cmdform-save" id="cmdFormValueSave">Set</button>`
holder.classList.remove("hidden")
const input=holder.querySelector("input")
const shown=T.lookup(live&&live.map)(span.key)
if(!secret&&shown!==undefined)input.value=shown
const close=()=>{holder.classList.add("hidden");holder.innerHTML="";editor.focus()}
const store=()=>{
const value=input.value.trim()
if(!value){input.focus();return}
saveValue(span.key,value).then(()=>{close();showToast("Set {"+span.key+"} for "+(live?live.name:"the live target"));return loadLive()}).catch((err)=>showToast(err&&err.message?err.message:"Could not set the value","error"))
}
holder.querySelector("#cmdFormValueCancel").addEventListener("click",close)
holder.querySelector("#cmdFormValueSave").addEventListener("click",store)
input.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&!event.ctrlKey){event.preventDefault();event.stopPropagation();store()}})
input.focus()
input.select()
}
function saveValue(key,value){
return Promise.all([bridgeCall("targets.targets"),bridgeCall("targets.keys")]).then(([targets,keys])=>{
const target=(targets||[]).find((item)=>String(item.status||"").toLowerCase()==="live")
if(!target)throw new Error("There is no live target any more.")
const known=(keys||[]).find((item)=>item.key.toLowerCase()===key.toLowerCase())
return (known?Promise.resolve():bridgeCall("targets.add_key",[key,100])).then(()=>bridgeCall("targets.upsert_target",[target.id,target.name,target.status,Object.assign({},target.values,{[known?known.key:key]:value}),null])).then((after)=>{
if(typeof liveBadgeRefresh==="function")liveBadgeRefresh()
return after
})
})
}
function findInTargets(span){
requestClose().then((ok)=>{
if(!ok)return
Promise.resolve(goToPage("targets")).then(()=>{
if(typeof tgtSwitchTab==="function")tgtSwitchTab("elements")
const showKey=typeof elementsTabShowKey==="function"?elementsTabShowKey:typeof tgtShowKey==="function"?tgtShowKey:null
const refreshKeys=typeof elementsTabRefresh==="function"?elementsTabRefresh:typeof tgtRefreshKeys==="function"?tgtRefreshKeys:null
const show=()=>{if(!showKey||!showKey(span.key))showToast("{"+span.key+"} is not in Elements yet","error")}
if(refreshKeys)Promise.resolve(refreshKeys()).then(show,show);else setTimeout(show,0)
})
})
}
function pasteText(){
if(!navigator.clipboard||!navigator.clipboard.readText){showToast("Use Ctrl+V to paste here","error");return}
navigator.clipboard.readText().then((raw)=>{
if(!raw||closed)return
editor.focus()
editor.paste(raw.replace(/\r\n?/g,"\n"))
}).catch(()=>showToast("Use Ctrl+V to paste here","error"))
}
function openMenu(hit){
if(saving)return
const inNote=typeof notesEditorOpen==="function"&&notesEditorOpen()
menuOpen(menuModel(hit,editor,{live,setValue,find:findInTargets,findBlocked:inNote?"Close the note first":"",paste:pasteText}),hit.x,hit.y,editor.input,hit.keyboard)
}
function suggestClose(){
if(typeof cmdsSuggestState!=="undefined"&&cmdsSuggestState.items.length){cmdsSuggestHide();return true}
return false
}
function elementsOpen(){return !part("cmdFormElements").classList.contains("hidden")}
function elementsToggle(on){
part("cmdFormElements").classList.toggle("hidden",!on)
part("cmdFormElementsBtn").setAttribute("aria-expanded",on?"true":"false")
}
function save(){
if(saving||closed)return Promise.resolve(false)
limitTags()
const data=read()
const errors=check(data,options)
showErrors(errors,"")
if(Object.keys(errors).length)return Promise.resolve(false)
const gone=options.gone?options.gone():""
if(gone){showErrors({},gone);return Promise.resolve(false)}
setBusy(true)
saveRun=conflict().then((go)=>go&&!closed?options.onSave(data):false).then((result)=>{
setBusy(false)
if(result===false)return false
destroy(true)
return true
}).catch((err)=>{
setBusy(false)
const message=err&&err.message?err.message:"Save failed"
const name=fieldOfError(message)
if(!closed)showErrors(name?{[name]:message}:{},name?"":message)
return false
})
return saveRun
}
function setBusy(on){
saving=on
if(closed)return
editor.input.readOnly=on
box.setAttribute("aria-busy",on?"true":"false")
part("cmdFormSave").textContent=on?"Saving...":options.saveLabel||"Save"
if(on){
menuClose()
suggestClose()
if(typeof uiSelectClose==="function")uiSelectClose()
const active=document.activeElement
busy={active,controls:Array.from(box.querySelectorAll("button,input,select")).filter((control)=>!control.disabled)}
busy.controls.forEach((control)=>{control.disabled=true})
return
}
saveRun=null
busy.controls.forEach((control)=>{control.disabled=false})
if(box.contains(busy.active)&&!box.contains(document.activeElement))busy.active.focus({preventScroll:true})
busy=null
}
function stored(){return options.current?Promise.resolve().then(options.current).catch(()=>undefined):Promise.resolve(undefined)}
function conflict(){
if(!options.current||!baseline)return Promise.resolve(true)
return stored().then((now)=>{
if(now===undefined||now&&signature(now)===signature(baseline))return true
const text=now?"This command was changed somewhere else while you were editing it, for example by the AI.":"This command is no longer where it was when you opened it. It was changed or removed somewhere else."
return appConfirm(text+" What should be kept?",{okLabel:"Save mine",extraLabel:now?"Load the other version":undefined,cancelLabel:"Keep editing",wide:true}).then((answer)=>{
if(answer==="extra"&&now){baseline=now;loadValues(now)}
return answer===true
})
})
}
function loadValues(next){
const found=typeChoice(next.command_type)
typeSelect.value=found.type
other.value=found.other
;["cmd_note_title","category","sub_category","description","tags"].forEach((name)=>{fieldInput(name).value=next[name]||""})
if(options.noise)part("cmdFormNoise").value=NOISE.includes(next.noise_level)?next.noise_level:"normal"
if(options.align){align=next.align||"";showAlign()}
editor.load(next.command||"")
syncOther()
showCount()
startSignature=signature(read())
editor.focus()
}
function requestClose(leaving){
if(closed)return Promise.resolve(true)
if(saving)return saveRun.then(()=>closed||requestClose(leaving))
if(guarding)return Promise.resolve(false)
if(!dirty()){destroy(false);return Promise.resolve(true)}
guarding=true
return appConfirm("You have unsaved changes to this command.",{okLabel:options.saveLabel||"Save",extraLabel:"Discard",cancelLabel:leaving===true?"Stay":"Keep editing"}).then((answer)=>{
guarding=false
if(closed){if(answer==="extra"&&held&&held.box===box)held=null;return false}
if(answer==="extra"){destroy(false);return true}
if(answer===true)return save()
return false
})
}
function lock(){
if(dirty()||saving)held={options,values:read(),signature:startSignature,baseline,run:saveRun,box}
destroy(false,true)
}
function destroy(saved,quiet){
if(closed)return
closed=true
current=null
if(chipFrame)cancelAnimationFrame(chipFrame)
menuClose()
suggestClose()
window.removeEventListener("keydown",onKey,true)
backdrop.remove()
if(quiet)return
if(options.onClose)options.onClose(!!saved)
else if(before&&typeof before.focus==="function"&&document.contains(before))before.focus({preventScroll:true})
}
function onKey(event){
if(closed||locked()||document.querySelector(".confirm-overlay")||document.querySelector(".palette-overlay:not(.hidden)"))return
if(menuKey(event))return
const mod=event.ctrlKey||event.metaKey
if(event.key==="Enter"&&mod&&!event.isComposing){event.preventDefault();event.stopImmediatePropagation();save();return}
if(mod&&(event.key||"").toLowerCase()==="s"){event.preventDefault();event.stopImmediatePropagation();save();return}
if(event.key==="Escape"&&!event.isComposing){
if(document.getElementById("uiSelectPopover"))return
event.preventDefault()
event.stopPropagation()
if(saving||suggestClose())return
if(!part("cmdFormValue").classList.contains("hidden")){part("cmdFormValueCancel").click();return}
if(elementsOpen()){elementsToggle(false);editor.focus();return}
requestClose()
return
}
if(event.key!=="Tab"||mod||event.altKey)return
if(typeof cmdsSuggestState!=="undefined"&&cmdsSuggestState.items.length)return
const items=Array.from(box.querySelectorAll(FOCUSABLE)).filter((item)=>item.tabIndex>=0&&item.getClientRects().length)
if(!items.length)return
const first=items[0],last=items[items.length-1],active=document.activeElement
if(event.shiftKey&&(active===first||!box.contains(active))){event.preventDefault();last.focus()}
else if(!event.shiftKey&&(active===last||!box.contains(active))){event.preventDefault();first.focus()}
}
function showCount(){
const state=tagCounter(fieldInput("tags").value,options)
const count=part("cmdFormCount")
count.textContent=state.label
count.classList.toggle("full",state.full)
}
function limitTags(event){
if(event&&event.isComposing)return
clearError("tags")
if(options.tagMax&&typeof NotesEd!=="undefined"){
const input=fieldInput("tags")
const limited=NotesEd.cmdTagClamp(input.value,options.tagsBefore||"")
if(limited.cut){input.value=limited.text;part("cmdFormErrorTags").textContent=`A command block can have at most ${options.tagMax} tags: ${limited.cut} left out.`;box.querySelector('[data-field="tags"]').classList.add("has-error")}
}
showCount()
}
part("cmdFormElementsBtn").addEventListener("click",()=>{
if(elementsOpen()){elementsToggle(false);editor.focus();return}
elementsToggle(true)
const start=editor.input.selectionStart,end=editor.input.selectionEnd
const search=part("cmdsElementsSearch"),list=part("cmdsElementsList")
search.value=""
list.innerHTML='<div class="cmds-elements-empty">Loading...</div>'
rows().then((found)=>{
const draw=()=>{
const wanted=search.value.trim().replace(/^\{+|\}+$/g,"").toLowerCase()
const shown=(found||[]).filter((row)=>!wanted||(row.key+" "+(row.source||"")).toLowerCase().includes(wanted))
list.innerHTML=shown.length?"":'<div class="cmds-elements-empty">No elements found</div>'
shown.forEach((row)=>{
const button=document.createElement("button")
button.type="button"
button.className="cmds-elements-item"
button.innerHTML=`<span class="cmds-elements-token">${esc(row.token||"{"+row.key+"}")}</span><span class="cmds-elements-meta">${esc("used "+(row.usage||0)+" | "+(row.source||""))}</span>`
button.addEventListener("click",()=>{elementsToggle(false);const token="{"+row.key+"}";editor.insert(start,end,token,start+token.length);editor.focus()})
list.appendChild(button)
})
}
search.oninput=draw
search.onkeydown=(event)=>{if(event.key==="Enter"&&!event.ctrlKey){event.preventDefault();const first=list.querySelector(".cmds-elements-item");if(first)first.click()}}
draw()
search.focus()
})
})
typeSelect.addEventListener("change",syncOther)
;["cmd_note_title","category","sub_category","description"].forEach((name)=>fieldInput(name).addEventListener("input",()=>clearError(name)))
fieldInput("tags").addEventListener("input",limitTags)
fieldInput("tags").addEventListener("compositionend",()=>limitTags())
box.querySelectorAll(".cmdform-seg button").forEach((button)=>button.addEventListener("click",()=>{align=button.dataset.align;showAlign();button.focus()}))
box.querySelectorAll(".cmdform-seg").forEach((group)=>group.addEventListener("keydown",(event)=>{
const step=event.key==="ArrowRight"||event.key==="ArrowDown"?1:event.key==="ArrowLeft"||event.key==="ArrowUp"?-1:0
if(!step)return
event.preventDefault()
const buttons=Array.from(group.children)
buttons[(buttons.findIndex((button)=>button.dataset.align===align)+step+buttons.length)%buttons.length].click()
}))
part("cmdFormPreview").addEventListener("click",()=>{
fullOpen=!fullOpen
drawFound()
if(fullOpen)part("cmdFormRuns").scrollIntoView({block:"nearest"})
})
if(testRunReady()&&part("cmdFormTestRun"))part("cmdFormTestRun").addEventListener("click",testRun)
part("cmdFormSave").addEventListener("click",save)
part("cmdFormCancel").addEventListener("click",()=>requestClose())
part("cmdFormX").addEventListener("click",()=>requestClose())
backdrop.addEventListener("mousedown",(event)=>{if(event.target===backdrop&&!saving)requestClose()})
backdrop.addEventListener("keydown",(event)=>{if(!((event.ctrlKey||event.metaKey)&&/^[=+\-0k]$/i.test(event.key)))event.stopPropagation()})
window.addEventListener("keydown",onKey,true)
if(typeof cmdsWireCommandSuggest==="function")cmdsWireCommandSuggest(editor.input,rows,()=>{},(start,end,text,caret)=>editor.insert(start,end,text,caret))
if(typeof cmdsWireTagSuggest==="function")cmdsWireTagSuggest(fieldInput("tags"),()=>history.tags||[])
;(document.getElementById("content")||document.body).appendChild(backdrop)
showAlign()
syncOther()
showCount()
startSignature=resumed?resumed.signature:signature(read())
if(resumed&&resumed.baseline)baseline=resumed.baseline
else if(options.current)stored().then((now)=>{baseline=now||null})
if(align&&part("cmdFormMore"))part("cmdFormMore").open=true
bridgeCall("commands.history").catch(()=>null).then((found)=>{
if(!found||closed)return
history=found
const fill=(id,list)=>{part(id).innerHTML=(list||[]).map((item)=>`<option value="${esc(item)}">`).join("")}
fill("cmdFormTitles",found.notes)
fill("cmdFormCategories",found.categories)
fill("cmdFormSubs",found.subcategories)
})
if(options.warning)Promise.resolve(options.warning()).then((text)=>{if(text&&!closed){const line=part("cmdFormWarning");line.textContent=text;line.classList.remove("hidden")}}).catch(()=>{})
if(options.height&&options.height.value)editor.root.style.setProperty("--cmded-start",Math.round(options.height.value)+"px")
if(options.height&&options.height.store){
let last=editor.root.offsetHeight
editor.root.addEventListener("mouseup",()=>{const now=editor.root.offsetHeight;if(editor.root.style.height&&Math.abs(now-last)>2){last=now;options.height.store(now)}})
}
drawFound()
loadLive()
;(options.focus==="command"||fieldInput("cmd_note_title").value.trim()?editor.input:fieldInput("cmd_note_title")).focus({preventScroll:true})
current={close:requestClose,lock,destroy:()=>destroy(false),editor,save,dirty,read}
if(resumed&&options.gone&&options.gone())showErrors({},options.gone())
return current
}
return {open,leave,beforePage,isOpen:()=>!!current,get current(){return current},check,typeChoice,signature,fieldOfError,tagCounter,chipModel,menuModel,TYPES,NOISE}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaCommandForm
