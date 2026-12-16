"use strict"
var ReportAiReview=(function(){
const POLL_MILLISECONDS=700
const KINDS=["unclear","missing_remediation","tone","inconsistency","severity_mismatch"]
const LEVELS=["error","warning","info"]
function element(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=text
return node
}
function toast(message,isError){if(typeof showToast==="function")showToast(String(message||""),isError?"error":undefined)}
function errorText(error,fallback){return error&&error.message?String(error.message):(typeof error==="string"&&error?error:fallback)}
function call(method,args){return bridgeCall("reportsIO."+method,args||[])}
function available(){return typeof window!=="undefined"&&!!window.ReportAI&&!!window.ReportWidgets}
function validIssue(issue){
const target=issue&&issue.target
if(!target||(target.kind!=="finding"&&target.kind!=="section"))return false
if(target.id===undefined||target.id===null)return false
return KINDS.indexOf(issue.kind)>=0&&LEVELS.indexOf(issue.severity)>=0&&typeof issue.message==="string"
}
function normalize(result){
const issues=result&&Array.isArray(result.issues)?result.issues.filter(validIssue):[]
return {issues:issues,total:issues.length,truncated:!!(result&&result.truncated),provider:String(result&&result.provider||""),model:String(result&&result.model||"")}
}
function summaryText(result){
const total=normalize(result).total
if(!total)return "The AI found nothing to improve. Read the report yourself as well."
return total+(total===1?" suggestion":" suggestions")+" from the AI. Nothing was changed: review each one."
}
function canApply(issue,reporting){
return !!(issue&&issue.target&&issue.target.kind==="finding"&&issue.field&&issue.rewrite&&reporting&&typeof reporting.applyFindingField==="function")
}
function escapeText(text){return String(text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function rewriteValue(field,text){
const value=String(text||"").trim()
if(field==="title")return value.split(/\s+/).join(" ")
return value.split(/\n\s*\n/).map((part)=>part.trim()).filter(Boolean).map((part)=>"<p>"+escapeText(part).replace(/\n/g,"<br>")+"</p>").join("")
}
function copyText(text){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(String(text)).then(()=>toast("Copied."),()=>toast("Could not copy the text.",true))
toast("Could not copy the text.",true)
return Promise.resolve()
}
function consentBody(preview){
const box=element("div","rai-box")
const destination=element("div","rai-dest"+(preview.local?"":" rai-dest-remote"))
const row=(label,value)=>{
const line=element("div","rai-dest-row")
line.appendChild(element("span","rai-dest-label",label))
line.appendChild(element("span","rai-dest-value",value))
destination.appendChild(line)
}
row("Provider",String(preview.provider||"AI provider"))
row("Model",String(preview.model||"default"))
row("Destination",preview.local?"On this machine"+(preview.destination?" ("+preview.destination+")":""):(preview.destination?"Sent to "+preview.destination:"Sent over the network"))
box.appendChild(destination)
if(preview.note)box.appendChild(element("div","rai-warn",preview.note))
box.appendChild(element("div","rai-head","What will be sent"))
const list=element("ul","rai-list")
;(preview.summary||[]).forEach((line)=>list.appendChild(element("li","",line)))
box.appendChild(list)
const meta=element("div","rai-meta")
meta.appendChild(element("span","","About "+(Number(preview.prompt_chars)||0).toLocaleString()+" characters in total."))
const toggle=element("button","rpt-link rai-toggle","Show the exact text")
toggle.type="button"
meta.appendChild(toggle)
box.appendChild(meta)
const details=element("div","rai-details hidden")
details.appendChild(element("div","rai-details-label","Instructions to the model"))
details.appendChild(element("pre","rai-pre",preview.system||""))
details.appendChild(element("div","rai-details-label","Data from this app"))
details.appendChild(element("pre","rai-pre",preview.prompt||""))
box.appendChild(details)
toggle.addEventListener("click",()=>{toggle.textContent=details.classList.toggle("hidden")?"Show the exact text":"Hide the exact text"})
box.appendChild(element("div","rai-foot","Nothing has been sent yet. The AI only lists suggestions: it never changes the report. One consent covers one review."))
return box
}
function review(reportId){
return call("ai_review_preview",[reportId]).then((preview)=>new Promise((resolve)=>{
let settled=false,jobId=null,timer=null,control=null
function settle(value){
if(settled)return
settled=true
if(timer){clearTimeout(timer);timer=null}
if(jobId){call("ai_review_cancel",[jobId]).catch(()=>{});jobId=null}
resolve(value)
}
function setBody(node){control.body.textContent="";control.body.appendChild(node)}
function fail(error){
if(settled)return
jobId=null
const box=element("div","rai-box")
box.appendChild(element("div","rai-error",errorText(error,"The AI review failed.")))
box.appendChild(element("div","rai-foot","Nothing was changed in the report."))
setBody(box)
control.setButtons([{label:"Close"}])
}
function poll(){
if(settled||!jobId)return
call("ai_review_poll",[jobId]).then((reply)=>{
if(settled)return
if(!reply||!reply.done){timer=setTimeout(poll,POLL_MILLISECONDS);return}
jobId=null
if(reply.error){fail(new Error(reply.error));return}
const result=reply.result
settled=true
control.close()
resolve(result)
}).catch(fail)
}
function send(){
const box=element("div","rai-box rai-progress")
box.appendChild(element("div","rai-spinner"))
box.appendChild(element("div","rai-progress-text","Waiting for "+String(preview.provider||"the AI")+"..."))
setBody(box)
control.setButtons([{label:"Cancel"}])
call("ai_review_start",[reportId,preview.digest||null]).then((reply)=>{
if(settled){if(reply&&reply.job_id)call("ai_review_cancel",[reply.job_id]).catch(()=>{});return}
jobId=reply&&reply.job_id
if(!jobId){fail(new Error("The AI review could not be started."));return}
timer=setTimeout(poll,POLL_MILLISECONDS)
}).catch(fail)
}
control=window.ReportWidgets.modal({title:"Send to AI: AI report review",bodyEl:consentBody(preview),className:"rai-modal",closeOnBackdrop:false,onClose:()=>settle(null),buttons:[{label:"Cancel"},{label:"Send to AI",primary:true,keepOpen:true,onClick:()=>{send();return false}}]})
if(!control)settle(null)
}),(error)=>{toast(errorText(error,"The AI review is not available."),true);return null})
}
function renderGroup(host,reportId,result,onJump,jumpLabel){
const data=normalize(result)
const reporting=typeof window!=="undefined"?window.Reporting:null
const block=element("div","rpt-check-group rpt-check-ai")
block.appendChild(element("div","rpt-check-group-title","AI review ("+data.total+")"))
block.appendChild(element("div","rpt-check-where",summaryText(result)))
const list=element("div","rpt-check-list")
data.issues.forEach((issue)=>{
const row=element("div","rpt-check-row rpt-check-row-"+issue.severity)
row.appendChild(element("span","rpt-check-badge rpt-check-badge-"+issue.severity,issue.label||issue.kind))
const text=element("div","rpt-check-text")
text.appendChild(element("div","rpt-check-message",issue.message))
if(issue.where)text.appendChild(element("div","rpt-check-where",issue.where))
if(issue.rewrite){
text.appendChild(element("pre","rai-pre",issue.rewrite))
const actions=element("div","rai-meta")
const copy=element("button","rpt-link","Copy")
copy.type="button"
copy.addEventListener("click",()=>copyText(issue.rewrite))
actions.appendChild(copy)
if(canApply(issue,reporting)){
const apply=element("button","rpt-link","Apply")
apply.type="button"
apply.addEventListener("click",()=>{
apply.disabled=true
Promise.resolve(reporting.applyFindingField(reportId,issue.target.id,issue.field,rewriteValue(issue.field,issue.rewrite),"apply the AI suggestion")).then(()=>{apply.textContent="Applied (Ctrl+Z to undo)"}).catch((error)=>{apply.disabled=false;toast(errorText(error,"Could not apply the suggestion."),true)})
})
actions.appendChild(apply)
}
text.appendChild(actions)
}
row.appendChild(text)
const link=element("button","rpt-check-jump",jumpLabel?jumpLabel(issue):(issue.target.kind==="finding"?"Open finding":"Open section"))
link.type="button"
link.addEventListener("click",()=>onJump(issue))
row.appendChild(link)
list.appendChild(row)
})
block.appendChild(list)
host.appendChild(block)
return block
}
return {available:available,review:review,renderGroup:renderGroup,_pure:{KINDS:KINDS,validIssue:validIssue,normalize:normalize,summaryText:summaryText,canApply:canApply,rewriteValue:rewriteValue}}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=ReportAiReview
if(typeof window!=="undefined")window.ReportAiReview=ReportAiReview
