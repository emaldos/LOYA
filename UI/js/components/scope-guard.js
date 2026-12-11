const ScopeGuard=(()=>{
const OUT_VERDICTS=["excluded","not_included","partial"]
const VERDICT_LABELS={excluded:"excluded",not_included:"not in scope",partial:"partly outside"}
const ERROR_RX=/\s*\[scope_check:(\{[\s\S]*\})\]\s*$/
const DEFAULTS_SECONDS=30
const HOSTS_SHOWN=12
const state={reason:"",defaults:null,defaultsAt:0,loading:null}
function esc(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function available(name){
if(typeof bridgeCall!=="function")return false
if(typeof bridgeResolve!=="function")return true
try{return !!bridgeResolve(name||"scope.check")}catch(_){return true}
}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function list(texts){return (Array.isArray(texts)?texts:[texts]).map((text)=>text===undefined||text===null?"":String(text)).filter((text)=>text.trim())}
function check(texts,ctx){
const items=list(texts)
if(!items.length||!available("scope.check"))return Promise.resolve(null)
return Promise.resolve(bridgeCall("scope.check",[items,ctx||{}])).then((found)=>found&&typeof found==="object"?found:null).catch(()=>null)
}
function needsConfirm(evaluation){return !!evaluation&&["out_of_scope","outside_window","blocked"].includes(evaluation.status)}
function blocked(evaluation){return !!evaluation&&evaluation.status==="blocked"}
function outItems(evaluation){return ((evaluation&&evaluation.items)||[]).filter((item)=>OUT_VERDICTS.includes(item.verdict))}
function windowMessage(evaluation){return evaluation&&evaluation.window&&evaluation.window.ok===false?String(evaluation.window.message||"Now is outside the test window."):""}
function hostCount(count){return count+" host"+(count===1?"":"s")}
function previewText(evaluation){
if(!evaluation||evaluation.status==="no_scope")return ""
const out=outItems(evaluation).length
const parts=[]
if(out)parts.push(hostCount(out)+" out of scope")
if(windowMessage(evaluation))parts.push("outside the test window")
if(!parts.length)return "In scope of "+(evaluation.scope_label||"the scope")
return parts.join(", ").replace(/^./,(first)=>first.toUpperCase())+(evaluation.status==="blocked"?", blocked":"")
}
function previewHtml(evaluation){
const text=previewText(evaluation)
if(!text)return ""
const kind=evaluation.status==="in_scope"?"ok":evaluation.status==="blocked"?"block":"warn"
return '<div class="sg-preview sg-'+kind+'" role="status"><i class="icon icon-'+(kind==="ok"?"check":"warning")+'"></i><span>'+esc(text)+"</span></div>"
}
function title(evaluation){
if(blocked(evaluation))return "This run is blocked by the scope"
const out=outItems(evaluation).length
if(out)return hostCount(out)+" out of scope. Run anyway?"
return "Outside the test window. Run anyway?"
}
function hostsHtml(evaluation){
const out=outItems(evaluation)
if(!out.length)return ""
const shown=out.slice(0,HOSTS_SHOWN).map((item)=>'<li class="sg-host"><code>'+esc(item.host)+'</code><span class="sg-verdict sg-verdict-'+esc(item.verdict)+'">'+esc(VERDICT_LABELS[item.verdict]||item.verdict)+"</span>"+(item.rule_label?'<span class="sg-rule">'+esc(item.rule_label)+"</span>":"")+"</li>").join("")
return '<ul class="sg-hosts">'+shown+(out.length>HOSTS_SHOWN?'<li class="sg-host sg-more">and '+(out.length-HOSTS_SHOWN)+" more</li>":"")+"</ul>"
}
function confirmHtml(evaluation,options){
if(!needsConfirm(evaluation))return ""
const opts=options||{}
const message=windowMessage(evaluation)
const isBlocked=blocked(evaluation)
const head='<div class="sg-head"><i class="icon icon-warning"></i><span>'+esc(isBlocked?"Runs out of scope are blocked for "+(evaluation.scope_label||"this scope")+".":"Scope: "+(evaluation.scope_label||"the scope"))+"</span></div>"
const reason=!isBlocked&&opts.reason!==false?'<label class="sg-reason-row"><span class="sg-reason-label">Reason (optional, logged)</span><input type="text" class="sg-reason" maxlength="300" autocomplete="off" spellcheck="false"></label>':""
const capped=evaluation.capped?'<div class="sg-note">Only the first 200 hosts were checked.</div>':""
return '<div class="sg-box '+(isBlocked?"sg-block":"sg-warn")+'">'+head+hostsHtml(evaluation)+(message?'<div class="sg-window">'+esc(message)+"</div>":"")+capped+reason+"</div>"
}
function noScopeHtml(evaluation){return evaluation&&evaluation.status==="no_scope"&&evaluation.enforcement!=="off"?'<div class="sg-muted">No scope set</div>':""}
function takeReason(){const reason=state.reason;state.reason="";return reason}
function override(evaluation,path,reason){
if(!needsConfirm(evaluation))return Promise.resolve({token:null,logged:false})
return Promise.resolve(bridgeCall("scope.override",[evaluation.fingerprint,path||"run",reason||""]))
}
function openScope(evaluation){
const project=evaluation&&evaluation.project
if(project&&project.id&&typeof LoyaProjects!=="undefined"&&LoyaProjects&&typeof LoyaProjects.open==="function"){LoyaProjects.open(project.id,"scope");return true}
if(typeof goToPage==="function")goToPage("targets")
toast("Change the scope in the Scope and authorization section of the profile.")
return false
}
function blockedFlow(evaluation){
if(typeof appConfirm!=="function"){toast(title(evaluation),"error");return Promise.resolve({ok:false})}
return appConfirm(title(evaluation),{okLabel:"Open scope",cancelLabel:"Close",wide:true,danger:true,bodyHtml:confirmHtml(evaluation,{reason:false})}).then((choice)=>{if(choice===true)openScope(evaluation);return {ok:false}})
}
function overrideFlow(evaluation,path){
if(!needsConfirm(evaluation))return Promise.resolve({ok:true,token:null})
if(blocked(evaluation))return blockedFlow(evaluation)
if(typeof appConfirm!=="function")return Promise.resolve({ok:false})
state.reason=""
return appConfirm(title(evaluation),{okLabel:"Run anyway",cancelLabel:"Cancel",wide:true,danger:true,bodyHtml:confirmHtml(evaluation)}).then((choice)=>{
if(choice!==true)return {ok:false}
return override(evaluation,path,takeReason()).then((result)=>({ok:true,token:(result&&result.token)||null}),(error)=>{toast(error&&error.message?error.message:"The scope override failed","error");return {ok:false}})
})
}
function gate(texts,ctx,path){return check(texts,Object.assign({},ctx||{},{path:path||"run"})).then((evaluation)=>overrideFlow(evaluation,path||"run")).then((result)=>!!result.ok)}
function parseError(error){
const match=ERROR_RX.exec(String(error&&error.message!==undefined?error.message:error||""))
if(!match)return null
try{return JSON.parse(match[1])}catch(_){return null}
}
function cleanMessage(error){return String(error&&error.message!==undefined?error.message:error||"").replace(ERROR_RX,"")}
function guardCall(path,run){
return Promise.resolve().then(run).catch((error)=>{
const evaluation=parseError(error)
if(!evaluation)throw error
return overrideFlow(evaluation,path).then((result)=>result.ok?run():null)
})
}
function boundProject(){return typeof termActiveBinding==="function"?termActiveBinding():null}
function context(meta,path){
const found=meta||{}
const resolution=found.resolution||{}
const project=boundProject()
const projectUid=found.projectUid!==undefined?String(found.projectUid||""):typeof termProjectRunUid==="function"?termProjectRunUid(found):(project?project.uid:"")
const targetId=String(resolution.targetId||found.targetId||(project&&projectUid===project.uid?project.targetId||"":"")||"")
const secrets=Array.isArray(resolution.secretValues)?resolution.secretValues.filter((value)=>value!==undefined&&value!==null&&String(value).trim()).map(String):[]
const out={project_uid:projectUid,target_id:targetId,path:path||"run",secrets}
if(found.scopeInputs&&typeof found.scopeInputs==="object")out.inputs=found.scopeInputs
return out
}
function defaults(){
const now=Date.now()
if(state.defaults&&now-state.defaultsAt<DEFAULTS_SECONDS*1000)return Promise.resolve(state.defaults)
if(state.loading)return state.loading
if(!available("scope.defaults"))return Promise.resolve({enforcement:"warn",check_typed:false})
state.loading=Promise.resolve(bridgeCall("scope.defaults",[])).then((found)=>{state.defaults=found||{};state.defaultsAt=Date.now();return state.defaults}).catch(()=>({enforcement:"warn",check_typed:false})).then((found)=>{state.loading=null;return found})
return state.loading
}
function forgetDefaults(){state.defaults=null;state.defaultsAt=0}
function typedWanted(tab){
if(!tab||tab.rawInput||tab.emulator)return Promise.resolve(false)
const bound=typeof termBindingFor==="function"&&!!termBindingFor(tab)
if(bound)return Promise.resolve(true)
return defaults().then((found)=>!!(found&&found.check_typed))
}
function gateTyped(tab,line){
const text=String(line||"")
if(!text.trim())return Promise.resolve(true)
return typedWanted(tab).then((wanted)=>{
if(!wanted)return true
const project=typeof termBindingFor==="function"?termBindingFor(tab):null
return gate([text],{project_uid:project?project.uid:"",target_id:project?project.targetId||"":"",path:"typed"},"typed")
})
}
if(typeof document!=="undefined"&&typeof document.addEventListener==="function")document.addEventListener("input",(event)=>{const target=event&&event.target;if(target&&target.classList&&target.classList.contains("sg-reason"))state.reason=String(target.value||"").slice(0,300)},true)
return {check,needsConfirm,blocked,outItems,previewText,previewHtml,title,confirmHtml,noScopeHtml,takeReason,override,overrideFlow,gate,gateTyped,typedWanted,parseError,cleanMessage,guardCall,context,defaults,forgetDefaults,openScope,_state:state}
})()
if(typeof window!=="undefined")window.ScopeGuard=ScopeGuard
if(typeof module!=="undefined"&&module.exports)module.exports={ScopeGuard}
