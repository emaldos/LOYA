"use strict"
var ReportRetestRunner=(function(){
const POLL_MILLISECONDS=1500
const DIFF_ROWS=12
const ORIGIN_LABELS={command:"Command",chain:"Chain",manual:"Manual"}
const RESULT_BUTTONS=[{id:"fixed",label:"Fixed"},{id:"partially_fixed",label:"Partially fixed"},{id:"not_fixed",label:"Still open"}]
const RESULT_LABELS={fixed:"Fixed",partially_fixed:"Partially fixed",not_fixed:"Still open"}
const PHASE_TEXT={starting:"Starting",running:"Running",waiting:"Waiting for your approval on the Chains page",collecting:"Comparing the output",skipped:"Not started",untracked:"Started as a step list. Record the result by hand.",error:"Failed"}
const sessions={}
function escapeHtml(value){return String(value===undefined||value===null?"":value).replace(/[&<>"']/g,(character)=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[character]))}
function runnable(item){return !!item&&(item.origin==="command"||item.origin==="chain")}
function busy(row){return !!row&&["starting","running","waiting","collecting"].includes(row.phase)}
function rowOf(rows,item){return (rows&&rows[String(item.finding_id)])||{phase:"idle",checked:runnable(item)}}
function picked(plan,rows){return ((plan&&plan.items)||[]).filter((item)=>runnable(item)&&rowOf(rows,item).checked!==false&&!busy(rowOf(rows,item)))}
function countText(count,word){return count+" "+word+(count===1?"":"s")}
function summaryText(plan){
const counts=(plan&&plan.counts)||{}
const total=((plan&&plan.items)||[]).length
if(!total)return "This report has no findings to retest."
return countText(counts.command||0,"command")+" and "+countText(counts.chain||0,"chain")+" can run again, "+(counts.manual||0)+" manual."
}
function whatRuns(item){return item.origin==="chain"?"Chain: "+(item.chain_name||"Chain"):item.command}
function confirmHtml(items){
return '<div class="rrr-confirm-note">Each command runs through the terminal with the scope check. Each chain opens its own run dialog. A run out of scope asks or is blocked as always.</div><ul class="rrr-confirm-list">'+items.map((item)=>'<li class="rrr-confirm-row"><span class="rrr-number">'+escapeHtml(item.number)+'</span><span class="rrr-confirm-title">'+escapeHtml(item.title)+'</span><code class="rrr-code">'+escapeHtml(whatRuns(item))+"</code></li>").join("")+"</ul>"
}
function linesHtml(label,lines){
const shown=(lines||[]).slice(0,DIFF_ROWS)
if(!shown.length)return ""
return '<div class="rrr-diff-block"><div class="rrr-diff-label">'+escapeHtml(label)+" ("+(lines||[]).length+')</div><pre class="rrr-diff-lines">'+shown.map(escapeHtml).join("\n")+"</pre></div>"
}
function proposalHtml(item,row){
const result=row.result||{}
const buttons=RESULT_BUTTONS.map((button)=>'<button type="button" class="rpg-btn rpg-btn-sm'+(button.id===result.proposal?" rpg-btn-primary":"")+'" data-rrr-action="confirm" data-result="'+button.id+'" data-finding="'+escapeHtml(item.finding_id)+'">'+escapeHtml(button.label)+"</button>").join("")
const diff=linesHtml("Gone from the output",result.removed)+linesHtml("New in the output",result.added)
return '<div class="rrr-proposal"><div class="rrr-proposal-head"><span class="rrr-badge rrr-proposal-'+escapeHtml(result.proposal||"review")+'">Proposed: '+escapeHtml(result.proposal_label||"Review by hand")+'</span><span class="rrr-why">'+escapeHtml(result.why||"")+"</span></div>"+(diff?'<details class="rrr-diff"><summary>Compare with the original ('+escapeHtml(result.summary||"")+")</summary>"+diff+"</details>":"")+'<div class="rrr-confirm-buttons"><span class="rrr-dim">The new output is saved as retest evidence. Confirm the status:</span>'+buttons+"</div></div>"
}
function stateHtml(item,row){
if(row.phase==="confirmed")return '<span class="rrr-badge rrr-proposal-'+escapeHtml(row.confirmed)+'">Confirmed: '+escapeHtml(RESULT_LABELS[row.confirmed]||row.confirmed)+"</span>"
if(row.phase==="proposed")return ""
if(row.phase==="error")return '<span class="rrr-state rrr-error">'+escapeHtml(row.message||PHASE_TEXT.error)+"</span>"
if(PHASE_TEXT[row.phase])return '<span class="rrr-state'+(busy(row)?" rrr-busy":"")+'">'+escapeHtml(row.message||PHASE_TEXT[row.phase])+"</span>"
if(!runnable(item))return ""
return '<button type="button" class="rpg-btn rpg-btn-sm" data-rrr-action="run-one" data-finding="'+escapeHtml(item.finding_id)+'">Retest</button>'
}
function rowHtml(item,row){
const canPick=runnable(item)&&!busy(row)
const what=item.origin==="manual"?'<span class="rrr-dim">'+escapeHtml(item.reason)+"</span>":'<code class="rrr-code">'+escapeHtml(whatRuns(item))+"</code>"
return '<div class="rrr-row" data-finding="'+escapeHtml(item.finding_id)+'"><div class="rrr-row-main"><input type="checkbox" class="rrr-pick" data-rrr-action="pick" data-finding="'+escapeHtml(item.finding_id)+'" aria-label="Retest '+escapeHtml(item.title)+'"'+(canPick&&row.checked!==false?" checked":"")+(canPick?"":" disabled")+'><span class="rrr-number">'+escapeHtml(item.number)+'</span><span class="rrr-title">'+escapeHtml(item.title)+'</span><span class="rrr-badge rrr-origin-'+escapeHtml(item.origin)+'">'+escapeHtml(ORIGIN_LABELS[item.origin]||item.origin)+'</span><span class="rrr-actions">'+stateHtml(item,row)+'</span></div><div class="rrr-what">'+what+"</div>"+(row.phase==="proposed"?proposalHtml(item,row):"")+"</div>"
}
function panelHtml(plan,rows){
const head='<div class="rrr-bar"><button type="button" class="rpg-btn rpg-btn-sm rpg-btn-primary" data-rrr-action="open"><i class="icon icon-refresh"></i>Run retest</button><span class="rrr-dim">'+escapeHtml(plan?summaryText(plan):"Proposes the command or chain that found each finding. Nothing runs until you confirm.")+"</span></div>"
if(!plan)return head
const count=picked(plan,rows).length
const items=plan.items||[]
return head+(items.length?'<div class="rrr-list">'+items.map((item)=>rowHtml(item,rowOf(rows,item))).join("")+'</div><div class="rrr-foot"><button type="button" class="rpg-btn rpg-btn-sm rpg-btn-primary" data-rrr-action="run-picked"'+(count?"":" disabled")+">Run "+countText(count,"picked retest")+"</button></div>":"")
}
function messageOf(error,fallback){
const text=typeof ScopeGuard!=="undefined"&&ScopeGuard&&typeof ScopeGuard.cleanMessage==="function"?ScopeGuard.cleanMessage(error):String(error&&error.message!==undefined?error.message:error||"")
return text||fallback
}
function defaults(){
return {
bridge:(name,parameters)=>Promise.resolve(bridgeCall(name,parameters)),
confirm:(message,options)=>typeof appConfirm==="function"?appConfirm(message,options):Promise.resolve(false),
guard:(path,call)=>typeof ScopeGuard!=="undefined"&&ScopeGuard&&typeof ScopeGuard.guardCall==="function"?ScopeGuard.guardCall(path,call):call(),
runChain:(chainId,name)=>typeof acRunChain==="function"?acRunChain(chainId,{source:"chains",name:name}):Promise.reject(new Error("Chains are not available in this window.")),
schedule:(call,milliseconds)=>setTimeout(call,milliseconds),
toast:(message,isError)=>{if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
}
}
function mount(host,options){
if(!host||!options||!options.report)return null
const reportId=String(options.report.id)
const state=sessions[reportId]||(sessions[reportId]={plan:null,rows:{}})
state.tools=Object.assign(defaults(),options.tools||{})
state.onConfirmed=options.onConfirmed
const root=typeof document!=="undefined"&&options.root===undefined?document.createElement("div"):options.root
root.className="rrr-root"
state.root=root
if(typeof host.appendChild==="function")host.appendChild(root)
function row(findingId){return state.rows[String(findingId)]||(state.rows[String(findingId)]={phase:"idle",checked:true})}
function item(findingId){return ((state.plan&&state.plan.items)||[]).find((entry)=>String(entry.finding_id)===String(findingId))}
function paint(){if(state.root)state.root.innerHTML=panelHtml(state.plan,state.rows)}
function fail(findingId,error,fallback){Object.assign(row(findingId),{phase:"error",message:messageOf(error,fallback)});paint()}
function load(){
return state.tools.bridge("reports.retest_plan",[options.report.id]).then((plan)=>{
state.plan=plan
for(const entry of plan.items||[])if(!state.rows[String(entry.finding_id)])state.rows[String(entry.finding_id)]={phase:"idle",checked:runnable(entry)}
paint()
return plan
}).catch((error)=>{state.tools.toast(messageOf(error,"Could not prepare the retest"),true);return null})
}
function poll(findingId){
const current=row(findingId)
return state.tools.bridge("reports.retest_status",[current.runKey]).then((status)=>{
if(!status.finished){
current.phase=status.waiting_approval?"waiting":"running"
paint()
state.tools.schedule(()=>poll(findingId),POLL_MILLISECONDS)
return null
}
current.phase="collecting"
paint()
return state.tools.bridge("reports.retest_collect",[current.runKey]).then((result)=>{Object.assign(current,{phase:"proposed",result:result});paint();return result})
}).catch((error)=>fail(findingId,error,"The retest run was lost"))
}
function begin(entry){
if(entry.origin==="command")return state.tools.guard("batch",()=>state.tools.bridge("reports.retest_start",[entry.finding_id,true]))
return state.tools.bridge("reports.retest_chain_request",[entry.finding_id,true]).then((request)=>state.tools.runChain(request.chain_id,request.chain_name)).then((out)=>{
if(!out||!out.started)return null
if(!out.run_id)return {run_key:""}
return state.tools.bridge("reports.retest_chain_started",[entry.finding_id,out.run_id])
})
}
function startOne(entry){
const current=row(entry.finding_id)
Object.assign(current,{phase:"starting",message:"",result:null})
paint()
return Promise.resolve().then(()=>begin(entry)).then((started)=>{
if(!started){current.phase="skipped";paint();return null}
if(!started.run_key){current.phase="untracked";paint();return null}
Object.assign(current,{phase:"running",runKey:started.run_key})
paint()
state.tools.schedule(()=>poll(entry.finding_id),POLL_MILLISECONDS)
return started
}).catch((error)=>fail(entry.finding_id,error,"The retest could not start"))
}
function run(entries){
const wanted=(entries||[]).filter((entry)=>runnable(entry)&&!busy(row(entry.finding_id)))
if(!wanted.length)return Promise.resolve(false)
return state.tools.confirm("Run "+countText(wanted.length,"retest")+"?",{okLabel:"Run retest",cancelLabel:"Cancel",wide:true,bodyHtml:confirmHtml(wanted)}).then((choice)=>{
if(choice!==true)return false
return wanted.reduce((chain,entry)=>chain.then(()=>startOne(entry)),Promise.resolve()).then(()=>true)
})
}
function confirmResult(findingId,result){
const current=row(findingId)
return state.tools.bridge("reports.retest_confirm",[Number(findingId),result,current.runKey||""]).then((finding)=>{
Object.assign(current,{phase:"confirmed",confirmed:result})
paint()
state.tools.toast("Retest result recorded: "+(RESULT_LABELS[result]||result))
if(typeof state.onConfirmed==="function")state.onConfirmed(finding)
return finding
}).catch((error)=>{state.tools.toast(messageOf(error,"Could not record the retest result"),true);return null})
}
function act(action,findingId,extra){
if(action==="open")return load()
if(action==="pick"){row(findingId).checked=!!extra;paint();return Promise.resolve()}
if(action==="run-picked")return run(picked(state.plan,state.rows))
if(action==="run-one")return run([item(findingId)].filter(Boolean))
if(action==="confirm")return confirmResult(findingId,extra)
return Promise.resolve()
}
if(typeof root.addEventListener==="function"){
root.addEventListener("click",(event)=>{
const target=event.target&&typeof event.target.closest==="function"?event.target.closest("[data-rrr-action]"):null
if(!target||target.dataset.rrrAction==="pick")return
act(target.dataset.rrrAction,target.dataset.finding,target.dataset.result)
})
root.addEventListener("change",(event)=>{
const target=event.target
if(target&&target.dataset&&target.dataset.rrrAction==="pick")act("pick",target.dataset.finding,target.checked)
})
}
paint()
return {act:act,state:state}
}
function forget(){for(const key of Object.keys(sessions))delete sessions[key]}
return {mount:mount,forget:forget,_pure:{escapeHtml:escapeHtml,runnable:runnable,busy:busy,picked:picked,summaryText:summaryText,confirmHtml:confirmHtml,rowHtml:rowHtml,panelHtml:panelHtml,proposalHtml:proposalHtml,whatRuns:whatRuns}}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=ReportRetestRunner
if(typeof window!=="undefined")window.ReportRetestRunner=ReportRetestRunner
