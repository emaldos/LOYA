"use strict"
var ReportChecker=(function(){
const LEVELS=[["error","Errors"],["warning","Warnings"],["info","Notes"]]
const SCORES=[["count","Number of findings, notes and chain runs"],["severity","Highest finding severity"]]
function plural(count,one,many){return count+" "+(count===1?one:(many||one+"s"))}
function counts(result){
const source=result&&result.counts||{}
return {error:Number(source.error)||0,warning:Number(source.warning)||0,info:Number(source.info)||0}
}
function decision(result){
const found=counts(result)
return found.error?"errors":(found.warning?"warnings":(found.info?"notes":"clean"))
}
function summary(result){
const found=counts(result)
if(!found.error&&!found.warning&&!found.info)return "No issues found. The report is ready to export."
const parts=[]
if(found.error)parts.push(plural(found.error,"error"))
if(found.warning)parts.push(plural(found.warning,"warning"))
if(found.info)parts.push(plural(found.info,"note"))
return parts.join(", ")+(found.error?". Fix the errors before the report goes out.":". Nothing blocks the export.")
}
function grouped(result){
const issues=result&&Array.isArray(result.issues)?result.issues:[]
return LEVELS.map((level)=>({level:level[0],label:level[1],issues:issues.filter((issue)=>issue&&issue.severity===level[0])})).filter((group)=>group.issues.length)
}
function jumpTarget(issue){
const target=issue&&issue.target||{}
if(target.kind==="finding"&&target.id!==undefined&&target.id!==null)return {kind:"finding",id:target.id,label:"Open finding"}
if(target.kind==="section"&&target.id!==undefined&&target.id!==null)return {kind:"entry",entry:"sec:"+target.id,label:"Open section"}
if(target.kind==="details")return {kind:"entry",entry:"details",label:"Open details"}
return null
}
function confirmText(result){
const found=counts(result)
return "The check found "+plural(found.error,"error")+". Export the report anyway?"
}
function element(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=text
return node
}
function toast(message,isError){if(typeof showToast==="function")showToast(String(message||""),isError?"error":undefined)}
function errorText(error,fallback){return error&&error.message?String(error.message):(typeof error==="string"&&error?error:fallback)}
function modal(options){
if(window.ReportWidgets&&typeof ReportWidgets.modal==="function")return ReportWidgets.modal(options)
toast("This feature is not available in this build.",true)
return null
}
function jump(reportId,issue){
const target=jumpTarget(issue)
if(!target||!window.Reporting)return Promise.resolve(false)
if(target.kind==="finding"&&typeof Reporting.openFinding==="function")return Promise.resolve(Reporting.openFinding(reportId,target.id)).then(()=>true)
if(target.kind==="entry"&&typeof Reporting.openEntry==="function"){
const current=typeof Reporting.current==="function"?Reporting.current():null
const ready=current&&current.id===reportId?Promise.resolve():Promise.resolve(Reporting.open(reportId))
return ready.then(()=>Reporting.openEntry(target.entry)).then(()=>true)
}
return Promise.resolve(false)
}
function renderIssues(host,result,onJump){
host.textContent=""
const head=element("div","rpt-check-summary rpt-check-"+decision(result),summary(result))
host.appendChild(head)
grouped(result).forEach((group)=>{
const block=element("div","rpt-check-group")
block.appendChild(element("div","rpt-check-group-title",group.label+" ("+group.issues.length+")"))
const list=element("div","rpt-check-list")
group.issues.forEach((issue)=>{
const row=element("div","rpt-check-row rpt-check-row-"+group.level)
row.appendChild(element("span","rpt-check-badge rpt-check-badge-"+group.level,issue.label||group.level))
const text=element("div","rpt-check-text")
text.appendChild(element("div","rpt-check-message",issue.message||""))
if(issue.where)text.appendChild(element("div","rpt-check-where",issue.where))
row.appendChild(text)
const target=jumpTarget(issue)
if(target){
const link=element("button","rpt-check-jump",target.label)
link.type="button"
link.addEventListener("click",()=>onJump(issue))
row.appendChild(link)
}
list.appendChild(row)
})
block.appendChild(list)
host.appendChild(block)
})
if(result&&result.truncated)host.appendChild(element("div","rpt-check-where","Only the first issues are listed. Fix these and check again."))
}
function panel(reportId,options,settings){
settings=settings||{}
const body=element("div","rpt-check")
const status=element("div","rpt-check-status","Checking the report...")
const host=element("div","rpt-check-host")
body.appendChild(status)
body.appendChild(host)
let latest=settings.result||null,closedByChoice=false,aiResult=null
const buttons=[{label:"Check again",left:true,keepOpen:true,onClick:()=>{load();return false}},{label:settings.gate?"Cancel":"Close",primary:!settings.gate}]
if(window.ReportAiReview&&ReportAiReview.available())buttons.splice(1,0,{label:"AI review",left:true,keepOpen:true,onClick:()=>{ReportAiReview.review(reportId).then((result)=>{if(result){aiResult=result;if(latest)show(latest)}});return false}})
if(settings.gate)buttons.push({label:"Export anyway",primary:true,keepOpen:true,onClick:()=>{
closedByChoice=true
control.close()
settings.onDecision(true)
return false
}})
const control=modal({title:"Check Report",bodyEl:body,wide:true,className:"rpt-check-modal",buttons:buttons,onClose:()=>{if(settings.gate&&!closedByChoice)settings.onDecision(false)}})
if(!control){if(settings.gate)settings.onDecision(false);return null}
function jumpTo(issue){
closedByChoice=true
control.close()
if(settings.gate)settings.onDecision(false)
if(typeof settings.onJump==="function")settings.onJump(issue)
jump(reportId,issue).catch((error)=>toast(errorText(error,"Could not open that part of the report."),true))
}
function show(result){
latest=result
status.textContent=settings.gate&&decision(result)==="errors"?confirmText(result):""
renderIssues(host,result,jumpTo)
if(aiResult&&window.ReportAiReview)ReportAiReview.renderGroup(host,reportId,aiResult,jumpTo,(issue)=>(jumpTarget(issue)||{label:"Open"}).label)
}
function load(){
status.textContent="Checking the report..."
host.textContent=""
aiResult=null
return bridgeCall("reportsIO.check",[reportId,options||{}]).then(show).catch((error)=>{status.textContent=errorText(error,"The check failed.")})
}
if(latest)show(latest)
else load()
return control
}
function open(reportId,options,settings){return panel(reportId,options,settings)}
function gate(reportId,options,settings){
return bridgeCall("reportsIO.check",[reportId,options||{}]).then((result)=>{
if(decision(result)!=="errors")return true
return new Promise((resolve)=>{panel(reportId,options,Object.assign({},settings||{},{gate:true,result:result,onDecision:resolve}))})
}).catch(()=>true)
}
function openData(reportId,options){
const body=element("div","rpt-check rpt-data")
body.appendChild(element("div","rpt-check-where","Offline files only: nothing is sent anywhere. Secrets and personal data are masked the same way as in a report export."))
const scoreField=element("label","rpt-data-field")
scoreField.appendChild(element("span","rpt-data-label","ATT&CK layer score"))
const score=element("select","rpt-input rpt-select")
SCORES.forEach((pair)=>{const option=element("option",null,pair[1]);option.value=pair[0];score.appendChild(option)})
scoreField.appendChild(score)
body.appendChild(scoreField)
const list=element("div","rpt-data-list")
const status=element("div","rpt-check-status")
body.appendChild(list)
body.appendChild(status)
const control=modal({title:"Trackers and ATT&CK Navigator",bodyEl:body,wide:true,className:"rpt-check-modal",buttons:[{label:"Close",primary:true}]})
if(!control)return null
bridgeCall("reportsIO.data_formats",[]).then((formats)=>{
(Array.isArray(formats)?formats:[]).forEach((format)=>{
const row=element("div","rpt-data-row")
const text=element("div","rpt-check-text")
text.appendChild(element("div","rpt-check-message",format.label+" (."+format.ext+")"))
text.appendChild(element("div","rpt-check-where",format.description||""))
row.appendChild(text)
const button=element("button","rpt-btn rpt-btn-small","Export...")
button.type="button"
button.addEventListener("click",()=>{
button.disabled=true
status.textContent="Choose where to save the file..."
bridgeCall("reportsIO.export_data",[reportId,format.id,Object.assign({},options||{},{score:score.value})]).then((info)=>{
button.disabled=false
status.textContent=info&&info.path?format.label+" file saved to "+info.path:"Export cancelled."
if(info&&info.path)toast(format.label+" file saved to "+info.path)
}).catch((error)=>{button.disabled=false;status.textContent=errorText(error,"Export failed.")})
})
row.appendChild(button)
list.appendChild(row)
})
}).catch((error)=>{status.textContent=errorText(error,"The export formats could not be loaded.")})
return control
}
return {open:open,gate:gate,openData:openData,_pure:{LEVELS:LEVELS,SCORES:SCORES,counts:counts,decision:decision,summary:summary,grouped:grouped,jumpTarget:jumpTarget,confirmText:confirmText,plural:plural}}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=ReportChecker
if(typeof window!=="undefined")window.ReportChecker=ReportChecker
