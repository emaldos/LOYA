const historyChainState={root:null,step:"pick",options:{targets:[],projects:[]},view:{scope:"session",projectUid:"",targetId:"",dateFrom:"",dateTo:"",query:"",successOnly:true},items:[],total:0,picked:[],pickedItems:{},order:[],steps:{},form:{name:"",nameTouched:false,kind:"diagram",tags:"",targetId:"",projectUid:"",stopOnFail:true},sessionId:"",token:0,busy:false,dragIndex:-1,queryTimer:null,status:"",statusKind:""}
function historyChainNode(tag,className,textValue){
const node=document.createElement(tag)
if(className)node.className=className
if(textValue!==undefined&&textValue!==null)node.textContent=String(textValue)
return node
}
function historyChainIcon(name){return historyChainNode("i","icon icon-"+name)}
function historyChainErrorText(error,fallback){return error&&error.message?String(error.message):typeof error==="string"&&error?error:fallback}
function historyChainToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function historyChainButton(label,className,onClick){
const button=historyChainNode("button",className,label)
button.type="button"
button.addEventListener("click",onClick)
return button
}
function historyChainIconButton(icon,title,className,onClick){
const button=historyChainNode("button",className)
button.type="button"
button.title=title
button.setAttribute("aria-label",title)
button.appendChild(historyChainIcon(icon))
button.addEventListener("click",onClick)
return button
}
function historyChainSelect(className,label,entries,current,onChange){
const select=historyChainNode("select",className)
select.setAttribute("aria-label",label)
select.title=label
entries.forEach((entry)=>{
const option=historyChainNode("option","",entry.label)
option.value=entry.value
select.appendChild(option)
})
select.value=current
select.addEventListener("change",()=>onChange(select.value))
return select
}
function historyChainField(label,control){
const wrap=historyChainNode("label","history-chain-field")
wrap.appendChild(historyChainNode("span","history-chain-field-label",label))
wrap.appendChild(control)
return wrap
}
function historyChainInput(type,className,value,label,onInput){
const input=historyChainNode("input",className)
input.type=type
input.value=value
input.setAttribute("aria-label",label)
input.autocomplete="off"
input.spellcheck=false
input.addEventListener(type==="date"?"change":"input",()=>onInput(input.value))
return input
}
function historyChainCheck(label,checked,onChange){
const wrap=historyChainNode("label","history-chain-check")
const input=historyChainNode("input")
input.type="checkbox"
input.checked=!!checked
input.addEventListener("change",()=>onChange(input.checked))
wrap.appendChild(input)
wrap.appendChild(historyChainNode("span","",label))
return wrap
}
function historyChainSetStatus(message,kind){
const state=historyChainState
state.status=message||""
state.statusKind=kind||""
const line=state.root?state.root.querySelector(".history-chain-status"):null
if(!line)return
line.textContent=state.status
line.classList.toggle("warn",state.statusKind==="error")
}
function historyChainTargetEntries(emptyLabel){
return [{value:"",label:emptyLabel}].concat(historyChainState.options.targets.map((target)=>({value:target.target_id,label:target.name+(target.live?" (live)":"")})))
}
function historyChainProjectEntries(emptyLabel){
return [{value:"",label:emptyLabel}].concat(historyChainState.options.projects.map((project)=>({value:project.uid,label:project.name})))
}
function historyChainLoadHistory(){
const state=historyChainState,token=++state.token
const problem=HistoryChainCore.rangeError(state.view)
if(problem){historyChainSetStatus(problem,"error");return Promise.resolve()}
historyChainSetStatus("Loading history...")
return bridgeCall("historyChain.history",[HistoryChainCore.historyFilters(state.view,state.sessionId)]).then((page)=>{
if(token!==state.token||!state.root)return
state.items=page&&Array.isArray(page.items)?page.items:[]
state.total=page&&Number(page.total)||state.items.length
historyChainRenderList()
}).catch((error)=>{
if(token!==state.token)return
state.items=[];state.total=0
historyChainRenderList()
historyChainSetStatus(historyChainErrorText(error,"Could not load the history."),"error")
})
}
function historyChainRowNode(item){
const state=historyChainState
const row=historyChainNode("label","history-chain-row")
const box=historyChainNode("input")
box.type="checkbox"
box.checked=state.picked.indexOf(item.job_key)>=0
box.addEventListener("change",()=>{
const next=HistoryChainCore.togglePick(state.picked,item.job_key,HistoryChainCore.STEPS_MAX)
if(box.checked&&next.indexOf(item.job_key)<0){box.checked=false;historyChainSetStatus("Pick at most "+HistoryChainCore.STEPS_MAX+" commands.","error");return}
state.picked=next
if(box.checked)state.pickedItems[item.job_key]=item
else delete state.pickedItems[item.job_key]
historyChainSyncPick()
})
row.appendChild(box)
row.appendChild(historyChainNode("span","history-chain-time",HistoryChainCore.timeLabel(item.started_at)))
const ok=item.state==="done"&&item.exit_code===0
row.appendChild(historyChainNode("span","history-chain-state "+(ok?"ok":"bad"),HistoryChainCore.stateLabel(item)))
const command=historyChainNode("span","history-chain-command",item.command)
command.title=item.command
row.appendChild(command)
if(item.needs_secret){
const flag=historyChainNode("span","history-chain-flag")
flag.title="This command held a secret. The chain gets a placeholder instead."
flag.appendChild(historyChainIcon("key"))
row.appendChild(flag)
}
if(item.target_name)row.appendChild(historyChainNode("span","history-chain-meta",item.target_name))
return row
}
function historyChainSyncPick(){
const state=historyChainState
if(!state.root)return
const next=state.root.querySelector(".history-chain-next")
if(next)next.disabled=!state.picked.length
historyChainSetStatus(HistoryChainCore.countLabel(state.picked.length,state.items.length,state.total))
}
function historyChainRenderList(){
const state=historyChainState
const list=state.root?state.root.querySelector(".history-chain-list"):null
if(!list)return
const nodes=state.items.map(historyChainRowNode)
if(!nodes.length)nodes.push(historyChainNode("div","history-chain-empty","No commands match. Try another session, a wider time range or turn off Successful only."))
list.replaceChildren.apply(list,nodes)
historyChainSyncPick()
}
function historyChainFilterChanged(key,value){
historyChainState.view[key]=value
historyChainLoadHistory()
}
function historyChainRenderPick(){
const state=historyChainState,root=state.root
state.step="pick"
const filters=historyChainNode("div","history-chain-filters")
const scopes=[{value:"all",label:"All sessions"}]
if(state.sessionId)scopes.unshift({value:"session",label:"This session"})
filters.appendChild(historyChainSelect("history-chain-select","History scope",scopes,state.sessionId?state.view.scope:"all",(value)=>historyChainFilterChanged("scope",value)))
filters.appendChild(historyChainSelect("history-chain-select","Project",historyChainProjectEntries("Any project"),state.view.projectUid,(value)=>historyChainFilterChanged("projectUid",value)))
filters.appendChild(historyChainSelect("history-chain-select","Target",historyChainTargetEntries("Any target"),state.view.targetId,(value)=>historyChainFilterChanged("targetId",value)))
const from=historyChainInput("date","history-chain-date",state.view.dateFrom,"From date",(value)=>historyChainFilterChanged("dateFrom",value))
from.title="From date"
const to=historyChainInput("date","history-chain-date",state.view.dateTo,"To date",(value)=>historyChainFilterChanged("dateTo",value))
to.title="To date"
filters.appendChild(from)
filters.appendChild(to)
const search=historyChainInput("text","history-chain-search",state.view.query,"Search commands",(value)=>{
state.view.query=value
clearTimeout(state.queryTimer)
state.queryTimer=setTimeout(historyChainLoadHistory,220)
})
search.placeholder="Search commands..."
filters.appendChild(search)
filters.appendChild(historyChainCheck("Successful only",state.view.successOnly,(value)=>historyChainFilterChanged("successOnly",value)))
const list=historyChainNode("div","history-chain-list")
const actions=historyChainNode("div","history-chain-actions")
actions.appendChild(historyChainButton("Cancel","",()=>closeModal()))
const next=historyChainButton("Next","history-chain-primary history-chain-next",historyChainGoReview)
next.disabled=!state.picked.length
actions.appendChild(next)
root.replaceChildren(historyChainNode("div","history-chain-title","Make chain from history"),historyChainNode("div","history-chain-note","Pick the commands that worked. Nothing is run. Secrets never go into the chain."),filters,list,historyChainNode("div","history-chain-status"),actions)
historyChainRenderList()
}
function historyChainGoReview(){
const state=historyChainState
if(!state.picked.length){historyChainSyncPick();return}
const known=state.order.filter((key)=>state.picked.indexOf(key)>=0)
const fresh=HistoryChainCore.chronological(state.picked.filter((key)=>known.indexOf(key)<0),state.picked.map((key)=>state.pickedItems[key]).filter(Boolean))
state.order=known.concat(fresh)
historyChainRenderReview()
historyChainLoadPreview()
}
function historyChainLoadPreview(){
const state=historyChainState,token=++state.token
historyChainSetStatus("Building the preview...")
return bridgeCall("historyChain.preview",[{job_keys:state.order,target_id:state.form.targetId,project_uid:state.form.projectUid}]).then((result)=>{
if(token!==state.token||!state.root||state.step!=="review")return
const steps={}
;(result&&Array.isArray(result.steps)?result.steps:[]).forEach((step)=>{
const before=state.steps[step.job_key]
const same=before&&before.text===step.text&&JSON.stringify(before.replacements)===JSON.stringify(step.replacements)
steps[step.job_key]={text:step.text,replacements:step.replacements||[],flagged:!!step.flagged,accepted:same?before.accepted:HistoryChainCore.defaultAccepted(step.replacements),choices:same?before.choices:{}}
})
state.steps=steps
state.previewTarget=result?result.target:null
if(!state.form.nameTouched){
state.form.name=HistoryChainCore.suggestName(state.order.map((key)=>steps[key]).filter(Boolean))
const nameInput=state.root.querySelector(".history-chain-name")
if(nameInput)nameInput.value=state.form.name
}
historyChainRenderSteps()
const target=state.previewTarget&&state.previewTarget.name?state.previewTarget.name:""
historyChainSetStatus(target?(result.value_count?"Values come from the target "+target+". Click a highlighted value to change it.":"The target "+target+" has no values to swap in."):"No live target: pick a target to swap its values for placeholders.")
}).catch((error)=>{
if(token!==state.token)return
historyChainSetStatus(historyChainErrorText(error,"Could not build the preview."),"error")
})
}
function historyChainCycleSwap(step,part){
const position=part.options.indexOf(part.name)
if(!part.accepted){
step.accepted=HistoryChainCore.toggleAccepted(step.accepted,part.index)
step.choices[part.index]=part.options[0]
return
}
if(position>=0&&position<part.options.length-1){step.choices[part.index]=part.options[position+1];return}
step.accepted=HistoryChainCore.toggleAccepted(step.accepted,part.index)
}
function historyChainCommandNode(step){
const line=historyChainNode("div","history-chain-step-command")
HistoryChainCore.segments(step.text,step.replacements,step.accepted,step.choices).forEach((part)=>{
if(part.type==="text"){line.appendChild(historyChainNode("span","",part.text));return}
const swap=historyChainButton(part.text,"history-chain-swap"+(part.accepted?"":" rejected"),()=>{
historyChainCycleSwap(step,part)
historyChainRenderSteps()
})
swap.setAttribute("aria-pressed",part.accepted?"true":"false")
swap.title=part.accepted?"Was "+part.value+". Click to "+(part.options.length>1?"try the next placeholder or keep the value.":"keep the value as typed."):"Click to use {"+part.options[0]+"} instead of this value."
line.appendChild(swap)
})
return line
}
function historyChainMove(from,to){
const state=historyChainState
state.order=HistoryChainCore.moveKey(state.order,from,to)
historyChainRenderSteps()
}
function historyChainStepNode(key,index){
const state=historyChainState,step=state.steps[key]
const item=historyChainNode("li","history-chain-step")
item.draggable=true
item.addEventListener("dragstart",(event)=>{
state.dragIndex=index
item.classList.add("dragging")
if(event.dataTransfer){event.dataTransfer.effectAllowed="move";event.dataTransfer.setData("text/plain",String(index))}
})
item.addEventListener("dragend",()=>{state.dragIndex=-1;item.classList.remove("dragging")})
item.addEventListener("dragover",(event)=>{if(state.dragIndex>=0){event.preventDefault();item.classList.add("drop-target")}})
item.addEventListener("dragleave",()=>item.classList.remove("drop-target"))
item.addEventListener("drop",(event)=>{
event.preventDefault()
item.classList.remove("drop-target")
const from=state.dragIndex
state.dragIndex=-1
if(from>=0)historyChainMove(from,index)
})
const grip=historyChainNode("span","history-chain-grip")
grip.title="Drag to reorder"
grip.appendChild(historyChainIcon("grip"))
item.appendChild(grip)
item.appendChild(historyChainNode("span","history-chain-step-number",String(index+1)))
if(step)item.appendChild(historyChainCommandNode(step))
else item.appendChild(historyChainNode("div","history-chain-step-command pending","..."))
if(step&&step.flagged){
const flag=historyChainNode("span","history-chain-flag")
flag.title="This command held a secret. It was replaced by a placeholder and is never saved."
flag.appendChild(historyChainIcon("key"))
flag.appendChild(historyChainNode("span","","secret"))
item.appendChild(flag)
}
const up=historyChainIconButton("arrow-up","Move up","history-chain-step-button",()=>historyChainMove(index,index-1))
up.disabled=index===0
const down=historyChainIconButton("arrow-down","Move down","history-chain-step-button",()=>historyChainMove(index,index+1))
down.disabled=index===state.order.length-1
item.appendChild(up)
item.appendChild(down)
item.appendChild(historyChainIconButton("close","Remove this step","history-chain-step-button",()=>{
state.order=state.order.filter((other)=>other!==key)
state.picked=state.picked.filter((other)=>other!==key)
delete state.pickedItems[key]
if(!state.order.length){historyChainRenderPick();return}
historyChainRenderSteps()
}))
return item
}
function historyChainRenderSteps(){
const state=historyChainState
const list=state.root?state.root.querySelector(".history-chain-steps"):null
if(!list)return
list.replaceChildren.apply(list,state.order.map(historyChainStepNode))
}
function historyChainKindNode(){
const state=historyChainState
const wrap=historyChainNode("div","history-chain-kinds")
wrap.setAttribute("role","radiogroup")
wrap.setAttribute("aria-label","Chain type")
const stop=historyChainCheck("Stop on fail",state.form.stopOnFail,(value)=>{state.form.stopOnFail=value})
stop.classList.add("history-chain-stop")
stop.title="When a step fails the chain stops. Turn off to go on with the next step."
;[{value:"diagram",label:"Chain Diagram"},{value:"chain",label:"Action Chain"}].forEach((entry)=>{
const label=historyChainNode("label","history-chain-check")
const radio=historyChainNode("input")
radio.type="radio"
radio.name="historyChainKind"
radio.value=entry.value
radio.checked=state.form.kind===entry.value
radio.addEventListener("change",()=>{
state.form.kind=entry.value
stop.classList.toggle("hidden",entry.value!=="diagram")
})
label.appendChild(radio)
label.appendChild(historyChainNode("span","",entry.label))
wrap.appendChild(label)
})
stop.classList.toggle("hidden",state.form.kind!=="diagram")
wrap.appendChild(stop)
return wrap
}
function historyChainRenderReview(){
const state=historyChainState,root=state.root
state.step="review"
const fill=historyChainNode("div","history-chain-filters")
fill.appendChild(historyChainField("Fill placeholders from",historyChainSelect("history-chain-select","Fill placeholders from",historyChainTargetEntries("Live target"),state.form.targetId,(value)=>{state.form.targetId=value;historyChainLoadPreview()})))
fill.appendChild(historyChainField("Link to project",historyChainSelect("history-chain-select","Link to project",historyChainProjectEntries("No project"),state.form.projectUid,(value)=>{state.form.projectUid=value;historyChainLoadPreview()})))
const steps=historyChainNode("ol","history-chain-steps")
const form=historyChainNode("div","history-chain-form")
const name=historyChainInput("text","history-chain-name",state.form.name,"Chain name",(value)=>{state.form.name=value;state.form.nameTouched=true;if(state.statusKind==="error")historyChainSetStatus("")})
name.maxLength=HistoryChainCore.NAME_MAX
name.placeholder="Chain name"
form.appendChild(historyChainField("Name",name))
const tags=historyChainInput("text","history-chain-tags",state.form.tags,"Tags",(value)=>{state.form.tags=value})
tags.placeholder="recon, web"
form.appendChild(historyChainField("Tags",tags))
form.appendChild(historyChainKindNode())
const actions=historyChainNode("div","history-chain-actions")
actions.appendChild(historyChainButton("Back","",()=>{state.token++;historyChainRenderPick()}))
actions.appendChild(historyChainButton("Create chain","history-chain-primary history-chain-create",historyChainCreate))
root.replaceChildren(historyChainNode("div","history-chain-title","Review the chain"),historyChainNode("div","history-chain-note","Highlighted parts are target values swapped for placeholders. Drag the steps into the order they should run."),fill,steps,form,historyChainNode("div","history-chain-status"),actions)
historyChainRenderSteps()
}
function historyChainOpenCreated(result){
if(typeof goToPage!=="function")return Promise.resolve()
return Promise.resolve(goToPage("chains")).then(()=>typeof chainsRefreshList==="function"?chainsRefreshList():null).then(()=>typeof chainsFlowRefreshIndex==="function"?chainsFlowRefreshIndex():null).then(()=>{if(typeof chainsOpenChain==="function")return chainsOpenChain(result.playbook_id)}).catch(()=>{})
}
function historyChainCreate(){
const state=historyChainState
if(state.busy)return
const problem=HistoryChainCore.formError(state.form,state.order)
if(problem){historyChainSetStatus(problem,"error");return}
if(state.order.some((key)=>!state.steps[key])){historyChainSetStatus("Wait for the preview to finish.","error");return}
state.busy=true
const button=state.root.querySelector(".history-chain-create")
if(button)button.disabled=true
historyChainSetStatus("Creating the chain...")
bridgeCall("historyChain.create",[HistoryChainCore.buildRequest(state.form,state.order,state.steps)]).then((result)=>{
state.busy=false
closeModal(true)
const secretNote=result.flagged&&result.flagged.length?" "+result.flagged.length+" step"+(result.flagged.length===1?"":"s")+" held a secret and use a placeholder.":""
historyChainToast("Chain "+result.name+" created with "+result.step_count+" step"+(result.step_count===1?"":"s")+"."+secretNote,"success")
;(result.notes||[]).forEach((note)=>historyChainToast(note,"error"))
return historyChainOpenCreated(result)
}).catch((error)=>{
state.busy=false
if(button)button.disabled=false
historyChainSetStatus(historyChainErrorText(error,"Could not create the chain."),"error")
})
}
function historyChainActiveSession(){
if(typeof termState==="undefined"||!termState.activeId)return {sessionId:"",projectUid:""}
const tab=(termState.tabs||[]).find((entry)=>entry.sessionId===termState.activeId)
const binding=tab&&typeof termBindingFor==="function"?termBindingFor(tab):null
return {sessionId:String(termState.activeId),projectUid:binding&&binding.uid?String(binding.uid):""}
}
function historyChainOpen(){
const state=historyChainState,active=historyChainActiveSession()
state.sessionId=active.sessionId
state.view={scope:active.sessionId?"session":"all",projectUid:"",targetId:"",dateFrom:"",dateTo:"",query:"",successOnly:true}
state.form={name:"",nameTouched:false,kind:"diagram",tags:"",targetId:"",projectUid:active.projectUid,stopOnFail:true}
state.items=[];state.total=0;state.picked=[];state.pickedItems={};state.order=[];state.steps={};state.busy=false;state.dragIndex=-1
state.root=historyChainNode("div","history-chain-modal glass-panel")
state.root.setAttribute("role","dialog")
state.root.setAttribute("aria-label","Make chain from history")
openModal(state.root,{closeOnBackdrop:false})
historyChainRenderPick()
return bridgeCall("historyChain.options").then((found)=>{
if(!state.root||!state.root.isConnected)return
state.options={targets:found&&Array.isArray(found.targets)?found.targets:[],projects:found&&Array.isArray(found.projects)?found.projects:[]}
if(state.form.projectUid&&!state.options.projects.some((project)=>project.uid===state.form.projectUid))state.form.projectUid=""
historyChainRenderPick()
return historyChainLoadHistory()
}).catch((error)=>historyChainSetStatus(historyChainErrorText(error,"Could not load the history."),"error"))
}
function historyChainMountEntry(){
const head=document.querySelector("#terminalJobsDrawer .terminal-jobs-head")
if(!head||document.getElementById("terminalHistoryChainBtn"))return
const button=historyChainIconButton("chain","Make chain from history","terminal-head-btn",historyChainOpen)
button.id="terminalHistoryChainBtn"
head.insertBefore(button,document.getElementById("terminalJobsRefreshBtn"))
}
window.loyaOpenHistoryChain=historyChainOpen
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",historyChainMountEntry)
else historyChainMountEntry()
