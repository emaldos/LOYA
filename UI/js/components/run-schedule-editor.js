const LoyaScheduleEditor=(()=>{
const WEEKDAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
const SPEC_TYPES=[["daily","Daily"],["weekly","Weekly"],["interval","Every N minutes"],["once","Once"]]
const INTERVAL_MIN=15
const STATUS_TEXT={no_scope:"No scope set",in_scope:"In scope",out_of_scope:"Out of scope",outside_window:"Outside the test window",blocked:"Blocked by scope"}
const TARGET_STATE={ready:"Runs",waiting:"Waits for the test window",skipped:"Skipped"}
const ENTRY_NODE_PATTERN=/^[A-Za-z0-9_-]{1,40}$/
function entryNodeOf(preset){
const source=preset||{},inner=source.spec&&typeof source.spec==="object"?source.spec:{}
const found=String(source.entry_node||inner.entry_node||"").trim()
return ENTRY_NODE_PATTERN.test(found)?found:""
}
function isEvent(preset){
const source=preset||{},inner=source.spec&&typeof source.spec==="object"?source.spec:{}
return source.entry_type==="event_trigger"||inner.type==="event"
}
function entryText(title,nodeId,event){
const shown=String(title||"").trim(),word=event?"Event trigger":"Schedule trigger"
return "Starts at: "+word+" "+(shown&&shown!==word?"\""+shown+"\" ("+nodeId+")":nodeId)
}
function specFromForm(values){
const type=String(values.type||"daily")
if(type==="event")return {type}
if(type==="once")return {type,at:String(values.at||"")}
if(type==="interval")return {type,minutes:Number(values.minutes)||0}
if(type==="weekly")return {type,days:(values.days||[]).map(Number).filter((day)=>day>=0&&day<=6).sort(),time:String(values.time||"")}
return {type:"daily",time:String(values.time||"")}
}
function specText(spec){
if(!spec||!spec.type)return ""
if(spec.type==="event")return "When its event happens"
if(spec.type==="once")return "Once at "+String(spec.at||"").replace("T"," ")
if(spec.type==="interval"){
const minutes=Number(spec.minutes)||0
if(minutes&&minutes%1440===0)return "Every "+minutes/1440+" day"+(minutes===1440?"":"s")
if(minutes&&minutes%60===0)return "Every "+minutes/60+" hour"+(minutes===60?"":"s")
return "Every "+minutes+" minutes"
}
if(spec.type==="daily")return "Daily at "+(spec.time||"")
if(spec.type==="weekly")return "Weekly on "+(spec.days||[]).map((day)=>WEEKDAYS[day]).join(", ")+" at "+(spec.time||"")
return ""
}
function specProblem(spec){
if(spec.type==="once"&&!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(spec.at||""))return "Pick the date and time."
if(spec.type==="interval"&&!(spec.minutes>=INTERVAL_MIN))return "The shortest interval is "+INTERVAL_MIN+" minutes."
if((spec.type==="daily"||spec.type==="weekly")&&!/^\d{1,2}:\d{2}$/.test(spec.time||""))return "Pick the time."
if(spec.type==="weekly"&&!(spec.days||[]).length)return "Pick at least one day."
return ""
}
function payloadFromForm(values){
const payload={name:String(values.name||"").trim(),kind:values.kind==="rescan"?"rescan":"chain",target_ids:(values.target_ids||[]).slice(),project_uid:String(values.project_uid||""),spec:specFromForm(values),enabled:values.enabled!==false}
if(values.id)payload.id=values.id
if(values.workspace_id)payload.workspace_id=values.workspace_id
if(payload.kind==="chain"){
payload.chain_id=Number(values.chain_id)||0
const entry=entryNodeOf({entry_node:values.entry_node})
if(entry)payload.entry_node=entry
}
else{const parts=String(values.command||"").split(":");payload.command_src=parts[0]||"";payload.command_id=Number(parts[1])||0}
return payload
}
function formProblem(values){
const payload=payloadFromForm(values)
if(!payload.name)return "Give the schedule a name."
if(payload.kind==="chain"&&!payload.chain_id)return "Choose the Action Chain."
if(payload.kind==="rescan"&&!payload.command_id)return "Choose the saved scan command."
if(!payload.target_ids.length)return "Pick at least one profile."
return specProblem(payload.spec)
}
function riskLines(plan){
const risks=(plan&&plan.risks)||{},lines=[]
if(risks.destructive)lines.push({level:"high",text:"Destructive commands: the run can delete or change data."})
if(risks.profile_apply)lines.push({level:"high",text:"Add to profile in apply mode, "+risks.profile_apply+" node"+(risks.profile_apply===1?"":"s")+" in the diagram or its sub-chains: parsed results go straight onto the profiles with no review."})
if(risks.block_enforcement)lines.push({level:"high",text:"The project blocks out of scope runs."})
if((risks.out_of_scope||[]).length)lines.push({level:"high",text:"Out of scope, skipped at run time: "+risks.out_of_scope.join(", ")})
if((risks.unsafe_values||[]).length)lines.push({level:"high",text:"Unsafe characters in "+risks.unsafe_values.map((name)=>"{"+name+"}").join(", ")+": those profiles are skipped."})
if((risks.outside_window||[]).length)lines.push({level:"medium",text:"Outside the test window now, the run waits for it: "+risks.outside_window.join(", ")})
if((risks.secrets_used||[]).length)lines.push({level:"medium",text:"Uses secret values: "+risks.secrets_used.map((name)=>"{"+name+"}").join(", ")+" (masked here and in the logs)."})
if((risks.new_values||[]).length)lines.push({level:"medium",text:"Values that are not on the profile: "+risks.new_values.join(", ")})
if(risks.approval_steps)lines.push({level:"medium",text:risks.approval_steps+" approval step(s) in the diagram wait for you while it runs."})
if(risks.noise)lines.push({level:risks.noise==="destructive"?"high":risks.noise==="noisy"?"medium":"low",text:"Noise level: "+risks.noise})
if(risks.scope_checked===false)lines.push({level:"low",text:"Scope rules are not checked on this build."})
return lines
}
function approvalReady(plan,confirmed,typed){
if(!plan||(plan.blocking||[]).length||!confirmed)return false
if(plan.typed_name_required)return String(typed||"").trim()===String(plan.name||"")
return true
}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function field(labelText,control){
const wrap=el("label","rs-field")
wrap.append(el("span","rs-field-label",labelText),control)
return wrap
}
function option(value,text,selected){
const node=el("option","",text)
node.value=String(value)
if(selected)node.selected=true
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function open(preset,onSaved,options){
preset=preset||{}
options=options||{}
const entry=preset.kind==="rescan"?"":entryNodeOf(preset)
const event=!!entry&&isEvent(preset)
const before=document.activeElement
const overlay=el("div","confirm-overlay rs-overlay")
const box=el("div","glass-panel rs-editor")
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
const title=el("h2","rs-editor-title",event?(preset.id?"Edit event run":"New event run"):preset.id?"Edit schedule":"New schedule")
title.id="rsEditorTitle"
box.setAttribute("aria-labelledby",title.id)
const body=el("div","rs-editor-body")
const footer=el("div","rs-editor-actions")
const problem=el("div","rs-problem hidden")
problem.setAttribute("role","alert")
box.append(title,body,problem,footer)
overlay.append(box)
const state={plan:null,choices:null}
const close=()=>{document.removeEventListener("keydown",onKey,true);overlay.remove();try{if(before&&before.focus)before.focus()}catch(_){}}
const onKey=(event)=>{if(typeof confirmTrapKey==="function")confirmTrapKey(event,box,close);else if(event.key==="Escape")close()}
document.addEventListener("keydown",onKey,true)
document.body.append(overlay)
const show=(text)=>{problem.textContent=text||"";problem.classList.toggle("hidden",!text)}
body.append(el("div","rs-muted","Loading..."))
call("schedules.choices",[preset.workspace_id||""]).then((choices)=>{state.choices=choices;render(choices)}).catch((error)=>show(error&&error.message?error.message:"The choices could not be loaded."))
function render(choices){
body.textContent=""
const name=el("input","rs-input");name.type="text";name.maxLength=120;name.value=preset.name||""
const kind=el("select","rs-input")
kind.append(option("chain","Action Chain or diagram",preset.kind!=="rescan"),option("rescan","Rescan (saved scan command)",preset.kind==="rescan"))
const chain=el("select","rs-input")
chain.append(option("","Choose a chain",!preset.chain_id))
;(choices.chains||[]).forEach((item)=>chain.append(option(item.id,item.name+(item.diagram?" (diagram)":""),Number(preset.chain_id)===item.id)))
const entryLine=el("div","rs-entry",entry?entryText(preset.entry_title,entry,event):"")
if(entry){
if(preset.chain_id&&!(choices.chains||[]).some((item)=>Number(item.id)===Number(preset.chain_id)))chain.append(option(preset.chain_id,preset.chain_name||"Chain #"+Number(preset.chain_id),true))
kind.disabled=true
chain.disabled=true
kind.title=chain.title=event?"This event run belongs to an Event trigger of this diagram.":"This schedule belongs to a Schedule trigger of this diagram."
call("flows.get",[Number(preset.chain_id)||0]).then((flow)=>{
const node=((flow&&flow.graph&&flow.graph.nodes)||[]).find((item)=>item&&item.id===entry)
if(node&&node.type===(event?"event_trigger":"schedule"))entryLine.textContent=entryText(node.title,entry,event)
else{entryLine.textContent="The "+(event?"Event":"Schedule")+" trigger "+entry+" is no longer in the saved diagram. Save the diagram with the trigger, or delete this schedule.";entryLine.classList.add("rs-entry-missing")}
}).catch(()=>{})
}
const command=el("select","rs-input")
command.append(option("","Choose a scan command",!preset.command_id))
;(choices.commands||[]).forEach((item)=>command.append(option(item.src+":"+item.id,item.title+(item.output_file?"":" (imports the output)"),Number(preset.command_id)===item.id&&(preset.command_src||item.src)===item.src)))
const profiles=el("div","rs-checks")
const chosen=new Set(preset.target_ids||[])
;(choices.profiles||[]).forEach((item)=>{
const line=el("label","rs-check"),box=el("input");box.type="checkbox";box.value=item.target_id;box.checked=chosen.has(item.target_id)
line.append(box,el("span","",item.name+(item.live?" (live)":"")))
profiles.append(line)
})
if(!(choices.profiles||[]).length)profiles.append(el("div","rs-muted","No profiles in this workspace."))
const project=el("select","rs-input")
project.append(option("","No project",!preset.project_uid))
;(choices.projects||[]).forEach((item)=>project.append(option(item.uid,item.name,preset.project_uid===item.uid)))
const spec=preset.spec||{}
const type=el("select","rs-input")
if(event)type.append(option("event","When its event happens",true))
else SPEC_TYPES.forEach(([value,text])=>type.append(option(value,text,(spec.type||"daily")===value)))
type.disabled=event
if(event)type.title="The event, its filters and its limits are set on the Event trigger node. The run starts only on the profile the event happened on."
const at=el("input","rs-input");at.type="datetime-local";at.value=spec.at||""
const minutes=el("input","rs-input");minutes.type="number";minutes.min=String(INTERVAL_MIN);minutes.step="5";minutes.value=String(spec.minutes||60)
const time=el("input","rs-input");time.type="time";time.value=spec.time||"02:00"
const days=el("div","rs-days")
WEEKDAYS.forEach((label,index)=>{const line=el("label","rs-check"),box=el("input");box.type="checkbox";box.value=String(index);box.checked=(spec.days||[0,1,2,3,4]).includes(index);line.append(box,el("span","",label));days.append(line)})
const enabled=el("input");enabled.type="checkbox";enabled.checked=preset.enabled!==false
const enabledLine=el("label","rs-check");enabledLine.append(enabled,el("span","","Enabled"))
const chainField=field("Chain",chain),commandField=field("Scan command",command),atField=field("Date and time",at),minutesField=field("Minutes between runs",minutes),timeField=field("Time",time),daysField=field("Days",days)
const planBox=el("div","rs-plan")
body.append(field("Name",name),field("What runs",kind),chainField,entryLine,commandField,field("Profiles",profiles),field("Project",project),field("When",type),atField,minutesField,timeField,daysField,enabledLine,planBox)
const values=()=>({id:preset.id,workspace_id:choices.workspace_id,name:name.value,kind:kind.value,entry_node:entry,chain_id:chain.value,command:command.value,target_ids:Array.from(profiles.querySelectorAll("input:checked")).map((item)=>item.value),project_uid:project.value,type:type.value,at:at.value,minutes:minutes.value,time:time.value,days:Array.from(days.querySelectorAll("input:checked")).map((item)=>Number(item.value)),enabled:enabled.checked})
const layout=()=>{
chainField.classList.toggle("hidden",kind.value!=="chain")
entryLine.classList.toggle("hidden",!entry||kind.value!=="chain")
commandField.classList.toggle("hidden",kind.value!=="rescan")
atField.classList.toggle("hidden",type.value!=="once")
minutesField.classList.toggle("hidden",type.value!=="interval")
timeField.classList.toggle("hidden",type.value!=="daily"&&type.value!=="weekly")
daysField.classList.toggle("hidden",type.value!=="weekly")
}
const invalidate=()=>{state.plan=null;planBox.textContent="";save.disabled=true;show("");layout()}
body.addEventListener("input",invalidate)
body.addEventListener("change",invalidate)
footer.textContent=""
const cancel=el("button","rs-button","Cancel");cancel.type="button";cancel.addEventListener("click",close)
const check=el("button","rs-button","Check plan");check.type="button"
const save=el("button","rs-button rs-primary","Approve and save");save.type="button";save.disabled=true
footer.append(cancel,check,save)
check.addEventListener("click",()=>{
const current=values(),wrong=formProblem(current)
if(wrong){show(wrong);return}
show("");check.disabled=true
call("schedules.plan",[payloadFromForm(current)]).then((plan)=>{state.plan=plan;renderPlan(plan,planBox,save)}).catch((error)=>show(error&&error.message?error.message:"The plan could not be checked.")).then(()=>{check.disabled=false})
})
save.addEventListener("click",()=>{
const plan=state.plan
const confirmed=!!planBox.querySelector(".rs-approve input:checked")
const typedInput=planBox.querySelector(".rs-typed")
const typed=typedInput?typedInput.value:""
if(!approvalReady(plan,confirmed,typed)){show(plan&&plan.typed_name_required?"Tick the approval and type the schedule name exactly.":"Tick the approval first.");return}
save.disabled=true
call("schedules.save",[payloadFromForm(values()),{confirm:true,fingerprint:plan.fingerprint,typed_name:typed}]).then((saved)=>{close();if(typeof showToast==="function")showToast("Schedule '"+saved.name+"' saved","success");if(typeof onSaved==="function")onSaved(saved)}).catch((error)=>{show(error&&error.message?error.message:"The schedule could not be saved.");save.disabled=false})
})
layout()
name.focus()
if(options.check&&!formProblem(values()))check.click()
}
}
function renderPlan(plan,planBox,save){
planBox.textContent=""
planBox.append(el("div","rs-plan-head",(plan.source_name||"")+" | "+(plan.spec_text||"")+(plan.next_run_at?" | next run "+new Date(plan.next_run_at).toLocaleString():"")))
;(plan.blocking||[]).forEach((text)=>planBox.append(el("div","rs-risk rs-risk-high",text)))
const risks=el("ul","rs-risks")
riskLines(plan).forEach((line)=>risks.append(el("li","rs-risk rs-risk-"+line.level,line.text)))
planBox.append(risks)
;(plan.targets||[]).forEach((target)=>{
const card=el("div","rs-target rs-target-"+target.state)
card.append(el("div","rs-target-name",(target.name||target.target_id)+": "+(TARGET_STATE[target.state]||target.state)+" | "+(STATUS_TEXT[target.scope&&target.scope.status]||"")))
;(target.reasons||[]).forEach((text)=>card.append(el("div","rs-muted",text)))
const list=el("ol","rs-commands")
;(target.commands||[]).forEach((text)=>list.append(el("li","rs-command",text)))
card.append(list)
planBox.append(card)
})
const approve=el("label","rs-check rs-approve"),tick=el("input");tick.type="checkbox"
approve.append(tick,el("span","","I approve these commands to run unattended on the profiles above. Approval lasts 30 days."))
planBox.append(approve)
let typed=null
if(plan.typed_name_required){
typed=el("input","rs-input rs-typed");typed.type="text";typed.placeholder="Type the schedule name: "+plan.name
planBox.append(field("This schedule is risky",typed))
}
const refresh=()=>{save.disabled=!approvalReady(plan,tick.checked,typed?typed.value:"")}
planBox.addEventListener("input",(event)=>{event.stopPropagation();refresh()})
planBox.addEventListener("change",(event)=>{event.stopPropagation();refresh()})
refresh()
}
return {open,isEvent,entryNodeOf,entryText,specFromForm,specText,specProblem,payloadFromForm,formProblem,riskLines,approvalReady,WEEKDAYS}
})()
if(typeof window!=="undefined")window.LoyaScheduleEditor=LoyaScheduleEditor
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaScheduleEditor}
