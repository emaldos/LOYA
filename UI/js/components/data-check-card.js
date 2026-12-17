const LoyaDataCheck=(()=>{
const STATE_LABELS={ok:"OK",info:"Info",warn:"Check",bad:"Problem"}
const PROTECT_LABELS={pin:"Encrypted with your password",password:"Encrypted with the backup password",none:"Not encrypted (encryption at rest was off)",damaged:"Unreadable header"}
const CLEANUP_TEXT={done:"Done",pending:"Waiting to run",interrupted:"Interrupted, it resumes at the next start",held:"On hold",locked:"Unlock LOYA NG to see it",error:"Its state could not be read"}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function toast(text,type){if(typeof showToast==="function")showToast(text,type)}
function errorText(error,fallback){return error&&error.message?error.message:fallback}
function sizeText(bytes){
const value=Number(bytes)||0
if(value<1024)return value+" B"
if(value<1048576)return (value/1024).toFixed(1)+" KB"
if(value<1073741824)return (value/1048576).toFixed(1)+" MB"
return (value/1073741824).toFixed(2)+" GB"
}
function whenText(iso){
if(!iso)return ""
const moment=new Date(iso)
return isNaN(moment.getTime())?String(iso):moment.toLocaleString()
}
function needsPassword(copy){return !!copy&&(copy.protect==="pin"||copy.protect==="password")}
function pendingLines(pending){
const lines=[]
if(!pending)return lines
if(pending.targets_file)lines.push("Data/Targes.json moves to Data/Targets.json")
const workspaces=Object.keys(pending.targets_rows||{})
if(workspaces.length)lines.push("Targets in "+workspaces.length+(workspaces.length===1?" workspace move":" workspaces move")+" to the profile shape")
if(pending.notes_content)lines.push(pending.notes_content+(pending.notes_content===1?" note moves":" notes move")+" from the original app's command blocks to command cards")
return lines
}
function cleanupLines(status){
status=status||{}
const lines=["State: "+(CLEANUP_TEXT[status.state]||status.state||"unknown")]
if(status.state==="done"&&status.applied_at)lines.push("Finished "+whenText(status.applied_at))
if(status.hold&&status.hold.reason)lines.push(status.hold.reason)
if(status.journal&&status.journal.error)lines.push("Last attempt: "+status.journal.error)
pendingLines(status.pending).forEach((line)=>lines.push(line))
const last=status.last
if(last&&last.rollback)lines.push("Rollback copy made before it: "+last.rollback)
return lines
}
function checkRows(report){
if(!report||!Array.isArray(report.checks))return []
return report.checks.map((check)=>({state:STATE_LABELS[check.state]?check.state:"info",label:STATE_LABELS[check.state]||"Info",title:String(check.title||""),detail:String(check.detail||""),items:(check.items||[]).map(String),more:Math.max(0,(Number(check.count)||0)-(check.items||[]).length)}))
}
function copyText(text){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text)
return Promise.reject(new Error("The clipboard is not available."))
}
function confirmRestore(copy){
const text="Restore the rollback copy "+copy.name+"? It replaces all current data with the copy from "+whenText(copy.modified)+". The 4.0 clean up then waits until you run it again."
if(typeof appConfirm==="function")return appConfirm(text,{danger:true,okLabel:"Restore"})
return Promise.resolve(false)
}
function mount(container){
const card=el("div","dchk-card")
const intro=el("p","dchk-muted","The data check reads the database and the data files and lists what it finds. It never changes or deletes anything.")
const checkActions=el("div","dchk-actions")
const run=el("button","dchk-button","Run data check");run.type="button"
const copy=el("button","dchk-button","Copy report");copy.type="button";copy.disabled=true
checkActions.append(run,copy)
const results=el("div","dchk-results")
const cleanupTitle=el("div","dchk-heading","4.0 data clean up")
const cleanup=el("div","dchk-lines")
const cleanupActions=el("div","dchk-actions")
const cleanupRun=el("button","dchk-button","Run the clean up now");cleanupRun.type="button";cleanupRun.hidden=true
cleanupActions.append(cleanupRun)
const copiesTitle=el("div","dchk-heading","Rollback copies")
const copiesNote=el("p","dchk-muted","")
const password=el("input","dchk-input");password.type="password";password.autocomplete="off";password.placeholder="Password for an encrypted copy";password.setAttribute("aria-label","Password for an encrypted rollback copy")
const copies=el("div","dchk-copies")
card.append(intro,checkActions,results,cleanupTitle,cleanup,cleanupActions,copiesTitle,copiesNote,password,copies)
container.append(card)
let alive=true
function renderReport(report){
results.textContent=""
checkRows(report).forEach((row)=>{
const item=el("div","dchk-check")
const head=el("div","dchk-check-head")
head.append(el("span","dchk-state dchk-state-"+row.state,row.label),el("span","dchk-check-title",row.title))
item.append(head,el("div","dchk-check-detail",row.detail))
row.items.forEach((line)=>item.append(el("div","dchk-item",line)))
if(row.more)item.append(el("div","dchk-item","... and "+row.more+" more"))
results.append(item)
})
copy.disabled=!report
}
function renderStatus(status){
if(!alive)return
cleanup.textContent=""
cleanupLines(status).forEach((line)=>cleanup.append(el("div","dchk-line",line)))
cleanupRun.hidden=!status||status.state==="done"||status.state==="locked"
const rows=(status&&status.rollback_copies)||[]
copiesNote.textContent=rows.length?"LOYA keeps the newest "+(status.rollback_keep||3)+" copies. A copy is made before the clean up changes anything.":"No rollback copy yet. One is made before the clean up changes anything."
password.hidden=!rows.some(needsPassword)
copies.textContent=""
rows.forEach((row)=>{
const line=el("div","dchk-copy")
const text=el("div","dchk-copy-text")
text.append(el("div","dchk-copy-name",row.name),el("div","dchk-muted",whenText(row.modified)+" · "+sizeText(row.size)+" · "+(PROTECT_LABELS[row.protect]||row.protect)))
const restore=el("button","dchk-button","Restore");restore.type="button"
restore.addEventListener("click",()=>{
if(needsPassword(row)&&!password.value){toast("Enter the password for this copy first.","error");password.focus();return}
confirmRestore(row).then((ok)=>{
if(ok!==true)return
restore.disabled=true
return call("diagnostics.rollback_restore",[row.name,password.value||null]).then((message)=>{password.value="";toast(message||"Rollback copy restored.","success");refresh()}).catch((error)=>toast(errorText(error,"The rollback copy could not be restored."),"error")).then(()=>{restore.disabled=false})
})
})
line.append(text,restore)
copies.append(line)
})
}
function refresh(){return call("diagnostics.cleanup_status",[]).then(renderStatus).catch((error)=>{if(alive)cleanup.textContent=errorText(error,"The clean up state could not be read.")})}
run.addEventListener("click",()=>{
run.disabled=true
call("diagnostics.data_check",[]).then((report)=>{renderReport(report);toast(report&&report.state==="ok"?"Data check: no problems found":"Data check finished",report&&report.state==="bad"?"error":"success")}).catch((error)=>toast(errorText(error,"The data check could not run."),"error")).then(()=>{run.disabled=false})
})
copy.addEventListener("click",()=>{call("diagnostics.data_check_text",[]).then(copyText).then(()=>toast("Data check report copied","success")).catch((error)=>toast(errorText(error,"The report could not be copied."),"error"))})
cleanupRun.addEventListener("click",()=>{
cleanupRun.disabled=true
call("diagnostics.cleanup_run",[]).then(()=>{toast("Clean up finished","success");return refresh()}).catch((error)=>toast(errorText(error,"The clean up could not run."),"error")).then(()=>{cleanupRun.disabled=false})
})
call("diagnostics.data_check_last",[]).then((report)=>{if(alive&&report)renderReport(report)}).catch(()=>{})
refresh()
return ()=>{alive=false;password.value="";card.remove()}
}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("settings.cards",{id:"data-check",section:"backup",title:"Data check and rollback copies",order:50,mount})
return true
}
register()
return {mount,register,checkRows,cleanupLines,pendingLines,sizeText,needsPassword,PROTECT_LABELS}
})()
if(typeof window!=="undefined")window.LoyaDataCheck=LoyaDataCheck
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaDataCheck}
