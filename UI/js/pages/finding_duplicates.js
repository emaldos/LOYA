const FindingDuplicates=(()=>{
const Core=FindingDuplicatesCore
const state={modal:null,scope:null,groups:[],dismissed:new Set(),selected:"",plan:null,busy:false,onMerged:null,parts:{},checked:0}
function element(tag,className,textValue){
const node=document.createElement(tag)
if(className)node.className=className
if(textValue!==undefined&&textValue!==null)node.textContent=String(textValue)
return node
}
function say(message,isError){if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
function errorText(error,fallback){return error&&error.message?String(error.message):fallback}
function visibleGroups(){return state.groups.filter((group)=>!state.dismissed.has(group.key))}
function currentGroup(){return visibleGroups().find((group)=>group.key===state.selected)||null}
function severityChip(finding){
const chip=element("span","rpg-sev rpg-sev-"+finding.severity+" fd-sev")
chip.append(element("i"),element("span","",Core.SEVERITY_LABELS[finding.severity]))
if(finding.cvss_score!==null)chip.appendChild(element("b","",finding.cvss_score.toFixed(1)))
return chip
}
function select(label,kind,group,value,onChange){
const field=element("label","rpg-field fd-field")
field.appendChild(element("span","fd-field-label",label))
const control=element("select","rpg-select")
Core.included(group,state.plan).forEach((finding)=>{const option=element("option","",Core.optionLabel(finding,kind));option.value=String(finding.id);control.appendChild(option)})
control.value=String(value)
control.addEventListener("change",()=>onChange(Number(control.value)))
field.appendChild(control)
return field
}
function findingCard(group,finding){
const on=state.plan.include.has(finding.id)
const card=element("div","fd-finding"+(on?"":" is-off")+(state.plan.keep===finding.id?" is-keep":""))
const head=element("div","fd-finding-head")
const include=element("input")
include.type="checkbox"
include.checked=on
include.setAttribute("aria-label","Include "+finding.title+" in the merge")
include.addEventListener("change",()=>{state.plan=Core.toggleInclude(group,state.plan,finding.id);renderDetail()})
const title=element("div","fd-finding-title",finding.title)
title.dir="auto"
const keepLabel=element("label","fd-keep")
const keep=element("input")
keep.type="radio"
keep.name="fdKeep"
keep.checked=state.plan.keep===finding.id
keep.disabled=!on
keep.addEventListener("change",()=>{state.plan=Core.fixPlan(group,Object.assign({},state.plan,{keep:finding.id,title:state.plan.title===state.plan.keep?finding.id:state.plan.title}));renderDetail()})
keepLabel.append(keep,element("span","","Keep this one"))
head.append(include,severityChip(finding),title,keepLabel)
const meta=element("div","fd-finding-meta")
const add=(label,value)=>{if(!value)return;const row=element("span","fd-meta");row.append(element("b","",label),element("span","",value));meta.appendChild(row)}
add("Report",finding.report_title+(finding.report_status==="final"?" (Final)":""))
add("Found by",finding.found_by.join(", "))
add("Targets",finding.targets.slice(0,4).join(", ")+(finding.targets.length>4?" +"+(finding.targets.length-4):""))
add("CVE",finding.cves.slice(0,4).join(", "))
add("Evidence",finding.evidence_count?String(finding.evidence_count):"")
card.append(head,meta)
if(finding.excerpt){const excerpt=element("div","fd-excerpt",finding.excerpt);excerpt.dir="auto";card.appendChild(excerpt)}
return card
}
function renderDetail(){
const host=state.parts.detail
if(!host)return
host.textContent=""
const group=currentGroup()
if(!group){
host.appendChild(element("div","fd-empty",state.busy?"Looking for duplicates...":visibleGroups().length?"Choose a group on the left.":"No possible duplicates in "+scopeLabel()+"."))
state.parts.merge.disabled=true
state.parts.skip.disabled=true
return
}
state.plan=Core.fixPlan(group,state.plan||Core.defaultPlan(group))
const why=element("div","fd-why")
why.appendChild(element("span","fd-score",Core.scoreLabel(group.score)+" "+group.score+"%"))
group.reasons.forEach((reason)=>why.appendChild(element("span","fd-reason",reason)))
host.appendChild(why)
if(Core.needsFinalConfirm(group,state.plan))host.appendChild(element("div","fd-warning","A finding here belongs to a Final report. Merging changes that report, and you are asked to confirm."))
const list=element("div","fd-findings")
list.setAttribute("role","group")
list.setAttribute("aria-label","Findings in this group")
group.findings.forEach((finding)=>list.appendChild(findingCard(group,finding)))
host.appendChild(list)
if(Core.canMerge(state.plan)){
const choices=element("div","fd-choices")
const set=(key)=>(value)=>{state.plan=Core.fixPlan(group,Object.assign({},state.plan,{[key]:value}));renderDetail()}
choices.append(select("Title","title",group,state.plan.title,set("title")),select("Severity","severity",group,state.plan.severity,set("severity")),select("CVSS","cvss",group,state.plan.cvss,set("cvss")),select("Main description","description",group,state.plan.description,set("description")))
host.appendChild(choices)
const appendLabel=element("label","fd-append")
const append=element("input")
append.type="checkbox"
append.checked=state.plan.append
append.addEventListener("change",()=>{state.plan=Object.assign({},state.plan,{append:append.checked})})
appendLabel.append(append,element("span","","Add the other descriptions below the main one"))
host.appendChild(appendLabel)
const result=Core.preview(group,state.plan)
const preview=element("div","fd-preview")
preview.appendChild(element("div","fd-preview-title","Result"))
const line=element("div","fd-preview-line")
line.append(severityChip({severity:result.severity,cvss_score:result.cvss_score}),element("span","fd-preview-name",result.title))
preview.appendChild(line)
preview.appendChild(element("div","fd-preview-note",[result.found_by.length?"Found by: "+result.found_by.join(", "):"",result.targets.length+" target"+(result.targets.length===1?"":"s"),result.evidence_count+" evidence item"+(result.evidence_count===1?"":"s"),result.removed+" finding"+(result.removed===1?"":"s")+" to the Recycle Bin"].filter(Boolean).join(", ")))
host.appendChild(preview)
}else host.appendChild(element("div","fd-empty","Tick at least two findings to merge them."))
state.parts.merge.disabled=state.busy||!Core.canMerge(state.plan)
state.parts.merge.textContent=Core.canMerge(state.plan)?"Merge "+state.plan.include.size+" findings into one":"Merge"
state.parts.skip.disabled=state.busy
}
function renderList(){
const host=state.parts.list
if(!host)return
host.textContent=""
const groups=visibleGroups()
state.parts.count.textContent=state.busy?"":groups.length+" group"+(groups.length===1?"":"s")+" in "+state.checked+" findings"
groups.forEach((group)=>{
const item=element("button","fd-group"+(group.key===state.selected?" is-active":""))
item.type="button"
item.setAttribute("role","option")
item.setAttribute("aria-selected",group.key===state.selected?"true":"false")
item.append(element("span","fd-group-title",group.findings[0].title),element("span","fd-group-note",Core.summary(group)))
item.addEventListener("click",()=>{state.selected=group.key;state.plan=Core.defaultPlan(group);renderList();renderDetail()})
host.appendChild(item)
})
}
function scopeLabel(){return state.scope&&state.scope.report_id?"this report":state.scope&&state.scope.project_uid?"this project":"all reports"}
function load(){
state.busy=true
renderList();renderDetail()
return bridgeCall("reports.duplicates",[state.scope]).then((data)=>{
state.busy=false
state.groups=Core.normGroups(data)
state.checked=Number(data&&data.checked)||0
const groups=visibleGroups()
if(!groups.some((group)=>group.key===state.selected)){state.selected=groups.length?groups[0].key:"";state.plan=groups.length?Core.defaultPlan(groups[0]):null}
renderList();renderDetail()
}).catch((error)=>{state.busy=false;state.groups=[];renderList();renderDetail();say(errorText(error,"Could not look for duplicates"),true)})
}
function merge(){
const group=currentGroup()
const request=group?Core.request(group,state.plan):null
if(!request||state.busy)return
const confirmFinal=Core.needsFinalConfirm(group,state.plan)
const asked=confirmFinal&&typeof appConfirm==="function"?appConfirm("Merge findings of a Final report?",{okLabel:"Merge anyway"}):Promise.resolve(true)
Promise.resolve(asked).then((ok)=>{
if(!ok)return null
state.busy=true
renderDetail()
return bridgeCall("reports.merge_findings",[request.keep_id,request.merge_ids,request.choices,confirmFinal?{confirm_final:true}:null]).then((answer)=>{
const removed=answer&&Array.isArray(answer.removed)?answer.removed.length:0
say("Merged "+(removed+1)+" findings into one. "+removed+" moved to the Recycle Bin.",false)
if(typeof state.onMerged==="function")try{state.onMerged(answer)}catch(error){}
state.selected=""
return load()
})
}).catch((error)=>{state.busy=false;renderDetail();say(errorText(error,"Could not merge the findings"),true)})
}
function skip(){
const group=currentGroup()
if(!group)return
state.dismissed.add(group.key)
const next=visibleGroups()[0]
state.selected=next?next.key:""
state.plan=next?Core.defaultPlan(next):null
renderList();renderDetail()
}
function open(options){
options=options&&typeof options==="object"?options:{}
if(typeof rpgModal!=="function"||typeof bridgeCall!=="function")return
state.scope=Number.isInteger(options.reportId)&&options.reportId>0?{report_id:options.reportId}:typeof options.projectUid==="string"&&options.projectUid?{project_uid:options.projectUid}:null
state.onMerged=options.onMerged||null
state.groups=[];state.selected="";state.plan=null;state.dismissed=new Set()
const modal=rpgModal("Possible duplicates","",{cls:"fd-modal"})
state.modal=modal
const count=element("span","fd-count")
modal.tools.appendChild(count)
const layout=element("div","fd-layout")
const list=element("div","fd-list")
list.setAttribute("role","listbox")
list.setAttribute("aria-label","Groups of possible duplicates")
const detail=element("div","fd-detail")
detail.setAttribute("aria-live","polite")
layout.append(list,detail)
modal.body.appendChild(layout)
const skipButton=rpgFootBtn(modal,"Not duplicates","",skip)
skipButton.title="Hide this group until the dialog is opened again"
rpgFootBtn(modal,"Close","",()=>closeModal())
const mergeButton=rpgFootBtn(modal,"Merge","rpg-btn-primary",merge)
state.parts={list,detail,count,merge:mergeButton,skip:skipButton}
return load()
}
return {open}
})()
if(typeof window!=="undefined")window.FindingDuplicates=FindingDuplicates
