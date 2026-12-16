const PROFILE_NEXT_REFRESH_MS=1500
const PROFILE_NEXT_SOURCES={library:"My commands",builtin:"Built in",ai:"AI"}
const PROFILE_NEXT_SAVE_NOTE="Next steps"
const ProfileNextStepsCore={
escape(value){return String(value===null||value===undefined?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")},
plural(count,word){return count+" "+word+(count===1?"":"s")},
countLabel(count){return count>99?"99+":String(count)},
chipTitle(count){return "Next steps: "+ProfileNextStepsCore.plural(count,"suggested command")+" for this target. Nothing runs by itself"},
chipHtml(count){
if(!(count>0))return ""
const escape=ProfileNextStepsCore.escape
return '<button type="button" class="pf-next-chip" data-next-open aria-haspopup="dialog" title="'+escape(ProfileNextStepsCore.chipTitle(count))+'" aria-label="'+escape(ProfileNextStepsCore.chipTitle(count))+'"><i class="icon pf-next-icon-steps" aria-hidden="true"></i><span>Next steps</span><span class="pf-next-chip-count">'+ProfileNextStepsCore.countLabel(count)+'</span></button>'
},
scopeClass(status){return /^(in_scope|out_of_scope|no_scope)$/.test(status||"")?"is-"+status.replace(/_/g,"-"):"is-unknown"},
scopeHtml(scope){
const item=scope||{}
return '<span class="pf-next-scope '+ProfileNextStepsCore.scopeClass(item.status)+'" title="'+ProfileNextStepsCore.escape(item.detail||"")+'"><i class="icon pf-next-icon-scope" aria-hidden="true"></i><span>'+ProfileNextStepsCore.escape(item.label||"Scope not checked")+'</span></span>'
},
groups(suggestions){
const order=[],byRule={}
;(suggestions||[]).forEach((suggestion,index)=>{
if(!suggestion||!suggestion.command)return
const key=suggestion.source==="ai"?"ai":String(suggestion.rule||"other")
if(!byRule[key]){byRule[key]={key,label:suggestion.source==="ai"?"From the AI":String(suggestion.rule_label||"Other"),items:[]};order.push(key)}
byRule[key].items.push({suggestion,index})
})
return order.sort((left,right)=>(right==="ai")-(left==="ai")).map((key)=>byRule[key])
},
rowHtml(suggestion,index){
const escape=ProfileNextStepsCore.escape
const source=PROFILE_NEXT_SOURCES[suggestion.source]?suggestion.source:"builtin"
const save=source==="library"?"":'<button type="button" class="pf-next-act" data-next-act="save" data-next-index="'+index+'" title="Save to my commands"><i class="icon pf-next-icon-save" aria-hidden="true"></i><span>Save</span></button>'
return '<article class="pf-next-row is-'+source+'"><header class="pf-next-row-head"><span class="pf-next-row-title">'+escape(suggestion.title)+'</span><span class="pf-next-source is-'+source+'">'+PROFILE_NEXT_SOURCES[source]+'</span></header><pre class="pf-next-command"><code>'+escape(suggestion.command)+'</code></pre><p class="pf-next-reason">'+escape(suggestion.reason)+'</p><footer class="pf-next-row-foot"><span class="pf-next-row-scope '+ProfileNextStepsCore.scopeClass(suggestion.scope)+'">'+escape(suggestion.scope_label||"Scope not checked")+'</span><span class="pf-next-acts"><button type="button" class="pf-next-act" data-next-act="copy" data-next-index="'+index+'" title="Copy the command"><i class="icon pf-next-icon-copy" aria-hidden="true"></i><span>Copy</span></button><button type="button" class="pf-next-act" data-next-act="stage" data-next-index="'+index+'" title="Put it on the terminal input line. It does not run until you press Enter"><i class="icon pf-next-icon-stage" aria-hidden="true"></i><span>Stage in terminal</span></button>'+save+'</span></footer></article>'
},
askHtml(ai){
const state=ai||{}
const blocked=!state.available?String(state.reason||"No AI provider is ready."):(state.permission==="deny"?"AI access to targets is set to Deny in Settings > AI > Roles.":"")
return '<button type="button" class="pf-button pf-next-ask" data-next-ask'+(blocked?' disabled title="'+ProfileNextStepsCore.escape(blocked)+'"':' title="Review a masked summary, then ask the AI for more ideas"')+'><i class="icon pf-next-icon-ai" aria-hidden="true"></i><span>Ask AI</span></button>'
},
bodyHtml(result,ai){
const escape=ProfileNextStepsCore.escape
const data=result||{}
const suggestions=data.suggestions||[]
const lists=ProfileNextStepsCore.groups(suggestions).map((group)=>'<section class="pf-next-group"><h4 class="pf-next-group-head"><span>'+escape(group.label)+'</span><span class="pf-next-group-count">'+group.items.length+'</span></h4>'+group.items.map((item)=>ProfileNextStepsCore.rowHtml(item.suggestion,item.index)).join("")+'</section>').join("")
const empty='<p class="pf-next-empty">No suggestions yet. Add open ports to this target first.</p>'
return '<header class="pf-next-head"><span class="pf-next-badge" aria-hidden="true"><i class="icon pf-next-icon-steps"></i></span><div class="pf-next-head-text"><h3 class="pf-next-title">Next steps</h3><p class="pf-next-sub">'+escape(ProfileNextStepsCore.plural(Number(data.open_ports)||0,"open port"))+' in the saved profile. Suggestions only: nothing runs without you.</p></div>'+ProfileNextStepsCore.scopeHtml(data.scope)+'</header><div class="pf-next-list">'+(lists||empty)+'</div><footer class="pf-next-foot"><span class="pf-next-foot-note">The AI only sees a masked summary that you review first.</span>'+ProfileNextStepsCore.askHtml(ai)+'</footer>'
},
consentHtml(preview){
const escape=ProfileNextStepsCore.escape
const data=preview||{}
const where=data.local?"This machine":"Leaves this machine"
return '<header class="pf-next-head"><span class="pf-next-badge" aria-hidden="true"><i class="icon pf-next-icon-ai"></i></span><div class="pf-next-head-text"><h3 class="pf-next-title">Ask AI for next steps</h3><p class="pf-next-sub">Review what will be sent. Nothing is sent until you choose Send.</p></div></header><div class="pf-next-list pf-next-consent"><dl class="pf-next-dest'+(data.local?"":" is-remote")+'"><dt>Provider</dt><dd>'+escape(data.provider)+'</dd><dt>Model</dt><dd>'+escape(data.model||"The provider's default model")+'</dd><dt>Destination</dt><dd>'+escape(data.destination)+' ('+where+')</dd></dl>'+(data.note?'<p class="pf-next-warn">'+escape(data.note)+'</p>':"")+'<ul class="pf-next-sent">'+(data.summary||[]).map((line)=>'<li>'+escape(line)+'</li>').join("")+'</ul><details class="pf-next-exact"><summary>Show the exact text ('+escape(Number(data.prompt_chars)||0)+' characters)</summary><pre class="pf-next-exact-text">'+escape(data.system)+'\n\n'+escape(data.prompt)+'</pre></details></div><footer class="pf-next-foot"><button type="button" class="pf-button" data-next-back>Cancel</button><button type="button" class="pf-button pf-next-send" data-next-send>Send</button></footer>'
},
merge(result,aiSuggestions){
const data=Object.assign({},result||{})
const known=new Set((aiSuggestions||[]).map((item)=>String(item.command||"").trim().toLowerCase()))
data.suggestions=(aiSuggestions||[]).concat(((result&&result.suggestions)||[]).filter((item)=>item.source!=="ai"&&!known.has(String(item.command||"").trim().toLowerCase())))
return data
},
saveArguments(suggestion){
const item=suggestion||{}
const tags=["next-steps"].concat(item.rule&&item.rule!=="ai"?[String(item.rule)]:[]).concat(item.source==="ai"?["ai"]:[])
return [PROFILE_NEXT_SAVE_NOTE,"Next steps",String(item.rule_label||"General"),String(item.command||""),tags.join(","),String(item.reason||""),"other","normal"]
}
}
const profileNextState={targetId:"",result:null,ai:null,loadedAt:0,loading:null,popover:null}
function profileNextCall(method,args){return typeof bridgeCall==="function"?bridgeCall("nextSteps."+method,args||[]):Promise.reject(new Error("bridge missing"))}
function profileNextTargetId(){return typeof pfEd!=="undefined"&&pfEd.open&&!pfEd.isNew?String(pfEd.targetId||""):""}
function profileNextToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function profileNextError(error,fallback){return String((error&&error.message)||(typeof error==="string"?error:"")||fallback)}
function profileNextPaint(root){
if(!root||!root.isConnected||root.classList.contains("is-embedded"))return
const filters=root.querySelector(".pf-ports-filters")
if(!filters)return
const targetId=profileNextTargetId()
const count=targetId&&targetId===profileNextState.targetId&&profileNextState.result?(profileNextState.result.suggestions||[]).length:0
const old=filters.querySelector(".pf-next-chip")
if(old&&Number(old.dataset.nextCount)===count)return
if(old)old.remove()
if(!count)return
filters.insertAdjacentHTML("beforeend",ProfileNextStepsCore.chipHtml(count))
filters.querySelector(".pf-next-chip").dataset.nextCount=String(count)
}
function profileNextPaintAll(){document.querySelectorAll(".pf-ports").forEach(profileNextPaint)}
function profileNextLoad(force){
const targetId=profileNextTargetId()
if(!targetId)return Promise.resolve()
if(profileNextState.loading&&profileNextState.loading.targetId===targetId&&!force)return profileNextState.loading.promise
if(!force&&profileNextState.targetId===targetId&&Date.now()-profileNextState.loadedAt<PROFILE_NEXT_REFRESH_MS)return Promise.resolve()
const promise=profileNextCall("for_target",[targetId]).then((result)=>{
if(profileNextTargetId()!==targetId)return
const kept=profileNextState.targetId===targetId&&profileNextState.result?(profileNextState.result.suggestions||[]).filter((item)=>item.source==="ai"):[]
profileNextState.targetId=targetId
profileNextState.result=ProfileNextStepsCore.merge(result||{},kept)
profileNextState.loadedAt=Date.now()
profileNextPaintAll()
}).catch(()=>{}).then(()=>{if(profileNextState.loading&&profileNextState.loading.promise===promise)profileNextState.loading=null})
profileNextState.loading={targetId,promise}
return promise
}
function profileNextStepsDecorate(root){
profileNextPaint(root)
return profileNextLoad(false)
}
function profileNextCopy(suggestion){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(suggestion.command).then(()=>profileNextToast("Copied")).catch(()=>profileNextToast("Could not copy","error"))
profileNextToast("Could not copy","error")
return Promise.resolve()
}
function profileNextStage(suggestion){
if(typeof termStageCommand!=="function"){profileNextToast("The terminal is not available","error");return Promise.resolve()}
if(profileNextState.popover)profileNextState.popover.close()
const raw=String(suggestion.command||"")
const filled=typeof aiFillForTerminal==="function"?aiFillForTerminal(raw,"Next step",()=>Promise.resolve(raw)):Promise.resolve({text:raw})
return Promise.resolve(filled).then((ready)=>ready?termStageCommand(ready.text):null).catch((error)=>profileNextToast(profileNextError(error,"Could not reach the terminal"),"error"))
}
function profileNextSave(suggestion,button){
if(button)button.disabled=true
return bridgeCall("commands.create",ProfileNextStepsCore.saveArguments(suggestion)).then(()=>{profileNextToast("Saved to my commands");if(button)button.classList.add("is-done")}).catch((error)=>{if(button)button.disabled=false;profileNextToast(profileNextError(error,"Could not save the command"),"error")})
}
function profileNextOpen(anchor){
const targetId=profileNextTargetId()
if(!targetId||typeof LoyaProfileValues==="undefined"||typeof LoyaProfileValues.openPopover!=="function")return null
const box=document.createElement("div")
box.className="pf-next"
box.innerHTML='<p class="pf-next-loading">Working out the next steps...</p>'
const pop=LoyaProfileValues.openPopover(anchor,box,{className:"pf-next-popover",label:"Next steps",focus:false,onClose:()=>{profileNextState.popover=null}})
profileNextState.popover=pop
let preview=null
const alive=()=>box.isConnected&&profileNextTargetId()===targetId
const draw=()=>{
if(!alive())return
box.innerHTML=ProfileNextStepsCore.bodyHtml(profileNextState.result||{},profileNextState.ai)
pop.place()
}
const message=(text)=>{if(alive()){box.innerHTML='<p class="pf-next-loading">'+ProfileNextStepsCore.escape(text)+'</p>';pop.place()}}
const ask=()=>{
message("Preparing the masked summary...")
profileNextCall("ai_preview",[targetId]).then((found)=>{
if(!alive())return
preview=found||{}
box.innerHTML=ProfileNextStepsCore.consentHtml(preview)
pop.place()
}).catch((error)=>{profileNextToast(profileNextError(error,"The AI is not available"),"error");draw()})
}
const send=()=>{
if(!preview||!preview.digest)return
const digest=preview.digest
preview=null
message("Waiting for the AI. Nothing will run.")
profileNextCall("ai_run",[targetId,digest]).then((found)=>{
if(profileNextTargetId()!==targetId)return
profileNextState.result=ProfileNextStepsCore.merge(profileNextState.result||{},(found&&found.suggestions)||[])
profileNextPaintAll()
draw()
}).catch((error)=>{profileNextToast(profileNextError(error,"The AI request failed"),"error");draw()})
}
box.addEventListener("click",(event)=>{
const action=event.target.closest("[data-next-act]")
if(action){
const suggestion=((profileNextState.result&&profileNextState.result.suggestions)||[])[Number(action.dataset.nextIndex)]
if(!suggestion)return
if(action.dataset.nextAct==="copy")profileNextCopy(suggestion)
else if(action.dataset.nextAct==="stage")profileNextStage(suggestion)
else if(action.dataset.nextAct==="save")profileNextSave(suggestion,action)
return
}
if(event.target.closest("[data-next-ask]")){ask();return}
if(event.target.closest("[data-next-send]")){send();return}
if(event.target.closest("[data-next-back]")){preview=null;draw()}
})
Promise.all([profileNextLoad(true),profileNextCall("ai_status",[]).then((status)=>{profileNextState.ai=status||null}).catch(()=>{profileNextState.ai=null})]).then(draw)
return pop
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("click",(event)=>{
const target=event.target&&event.target.closest?event.target:null
if(!target)return
const chip=target.closest(".pf-next-chip")
if(chip){event.preventDefault();event.stopPropagation();profileNextOpen(chip)}
},true)
if(typeof module!=="undefined"&&module.exports)module.exports=ProfileNextStepsCore
