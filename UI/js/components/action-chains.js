// Action chains (internally "playbooks"): /caller lookup, the pre-run checks against the live target, and the live progress card.
// terminal.js, commands.js and the AI panel all start a chain through acRunChain / loyaRunChainByCaller, so the checks live in one place.
// The progress card reads the same TerminalJobs records (chain_id/chain_pos/state) the Jobs drawer shows - there is no second model.
const AC_RESERVED_CALLERS=["help","explain","summarize-note","new-note","new-command","fix-command","suggest-next","run","target","search","newchain"]
const AC_CALLER_RE=/^[a-z0-9_-]{1,32}$/
const AC_CALLER_MAX=32
const AC_POLL_MS=700
const AC_CALLERS_TTL_MS=3000
let acState={callers:[],loadedAt:0,loading:null,runs:[]}
function acEscape(value){
return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
// ---- Pure helpers (also loaded by tests/js) ----
function acNormalizeCaller(value){
let text=String(value===undefined||value===null?"":value).trim()
if(text.charAt(0)==="/")text=text.slice(1).trim()
return text.toLowerCase()
}
// "" when the caller is fine. callers: the known chains [{id,caller}]; selfId: the chain being edited (its own caller is not a clash).
function acCallerError(caller,callers,selfId){
const value=acNormalizeCaller(caller)
if(!value)return "A caller is required."
if(value.length>AC_CALLER_MAX)return "A caller is at most "+AC_CALLER_MAX+" characters."
if(!AC_CALLER_RE.test(value))return "A caller may only use lowercase letters, digits, - and _."
if(AC_RESERVED_CALLERS.indexOf(value)!==-1)return "/"+value+" is a built-in AI command - pick another caller."
const clash=(callers||[]).find((c)=>c&&c.caller===value&&String(c.id)!==String(selfId))
if(clash)return "/"+value+" is already used by "+(clash.name||"another action chain")+"."
return ""
}
function acSlugifyCaller(name){
let text=String(name||"")
if(text.normalize)text=text.normalize("NFKD")
text=text.replace(/[̀-ͯ]/g,"").toLowerCase().replace(/[^a-z0-9_-]+/g,"-").replace(/-{2,}/g,"-").replace(/^[-_]+|[-_]+$/g,"")
return text.slice(0,AC_CALLER_MAX).replace(/[-_]+$/,"")
}
// The terminal shows chain suggestions only while the line is a single token that starts with "/" at position 0.
function acIsSlashTrigger(value){
const text=String(value===undefined||value===null?"":value)
return text.charAt(0)==="/"&&!/\s/.test(text)
}
function acMatchCallers(callers,value){
if(!acIsSlashTrigger(value))return []
const q=String(value).slice(1).toLowerCase()
if(q.indexOf("/")!==-1)return []
const list=(callers||[]).filter((c)=>c&&c.caller)
const starts=list.filter((c)=>c.caller.indexOf(q)===0).sort((a,b)=>a.caller.length-b.caller.length||(a.caller<b.caller?-1:a.caller>b.caller?1:0))
const rest=q?list.filter((c)=>c.caller.indexOf(q)!==0&&(c.caller.indexOf(q)!==-1||String(c.name||"").toLowerCase().indexOf(q)!==-1)):[]
return starts.concat(rest)
}
// Enter only runs a chain when the whole line is exactly "/caller" (trailing blanks allowed). /usr/bin/id and friends go to the shell.
function acExactCaller(callers,value){
const text=String(value===undefined||value===null?"":value).replace(/[ \t]+$/,"")
if(!/^\/[a-z0-9_-]{1,32}$/.test(text))return null
const name=text.slice(1)
return (callers||[]).find((c)=>c&&c.caller===name)||null
}
function acPlaceholderKeys(command){
const seen={}
return LoyaElements.keys(command).filter((key)=>{
const lower=key.toLowerCase()
if(seen[lower])return false
seen[lower]=true
return true
})
}
function acValueMap(values){
const map={}
Object.keys(values||{}).forEach((key)=>{
const value=values[key]
const text=value===undefined||value===null?"":String(value).trim()
if(text)map[String(key).toLowerCase()]=text
})
return map
}
// One entry per step that uses an element the target has no value for: [{index,label,command,missing:[key]}].
function acMissingByStep(steps,values){
const map=acValueMap(values)
const out=[]
;(steps||[]).forEach((step,index)=>{
const missing=acPlaceholderKeys(step&&step.command).filter((key)=>!Object.prototype.hasOwnProperty.call(map,key.toLowerCase()))
if(missing.length)out.push({index:index,label:(step&&step.label)||"Step "+(index+1),command:(step&&step.command)||"",missing:missing})
})
return out
}
function acFirstBlockedStep(steps,values){
const missing=acMissingByStep(steps,values)
return missing.length?missing[0].index:-1
}
function acResolveCommand(command,values){return LoyaElements.resolve(command,acValueMap(values)).text}
function acMissingIndex(steps,values){
const missing={}
acMissingByStep(steps,values).forEach((row)=>{missing[row.index]=row.missing})
return missing
}
function acStopItems(rows,stopAt,missing){
return rows.map((row,index)=>{
const item={label:row.label||"",command:row.command}
if(row.group!==undefined)item.group=row.group
if(stopAt>=0&&index>=stopAt){
const own=missing[row.step]?"Missing "+missing[row.step].map((k)=>"{"+k+"}").join(", "):""
item.skip_reason=index===stopAt?own||"Stopped here":"Stopped before step "+(stopAt+1)+(own?" - also "+own.charAt(0).toLowerCase()+own.slice(1):"")
}
return item
})
}
function acBuildChainItems(steps,values,stopAt){
return acStopItems((steps||[]).map((step,index)=>({label:step.label,command:acResolveCommand(step.command,values),step:index})),stopAt,acMissingIndex(steps,values))
}
function acParseTime(value){
if(!value)return NaN
// JavaScriptCore rejects more than 3 fractional digits; the backend writes microseconds.
return Date.parse(String(value).replace(/(\.\d{3})\d+/,"$1"))
}
function acFormatDuration(ms){
if(!(ms>=0))return ""
const seconds=Math.floor(ms/1000)
if(seconds<60)return seconds+"s"
if(seconds<3600)return Math.floor(seconds/60)+"m "+String(seconds%60).padStart(2,"0")+"s"
return Math.floor(seconds/3600)+"h "+String(Math.floor((seconds%3600)/60)).padStart(2,"0")+"m"
}
function acStepDuration(step,now){
if(!step||step.state==="pending"||step.state==="skipped")return ""
const start=acParseTime(step.started_at)
const end=step.ended_at?acParseTime(step.ended_at):(now||Date.now())
if(isNaN(start)||isNaN(end)||end<start)return ""
return acFormatDuration(end-start)
}
function acRunSummary(status){
const steps=(status&&status.steps)||[]
const count=(state)=>steps.filter((s)=>s.state===state).length
const settled=steps.filter((s)=>s.state!=="pending"&&s.state!=="running").length
const runningIndex=steps.findIndex((s)=>s.state==="running")
const active=steps.some((s)=>s.state==="running"||s.state==="pending")
const failed=count("failed")+count("killed")+count("orphaned")
return {total:steps.length,settled:settled,done:count("done"),failed:failed,skipped:count("skipped"),running:runningIndex,active:active,percent:steps.length?Math.round(settled/steps.length*100):0,state:active?"running":failed?"failed":count("skipped")?"stopped":"done"}
}
// ---- Callers cache ----
function acRefreshCallers(force){
if(acState.loading)return acState.loading
if(!force&&acState.loadedAt&&Date.now()-acState.loadedAt<AC_CALLERS_TTL_MS)return Promise.resolve(acState.callers)
if(typeof bridgeCall!=="function")return Promise.resolve(acState.callers)
acState.loading=bridgeCall("playbooks.callers").then((rows)=>{
acState.callers=(Array.isArray(rows)?rows:[]).filter((r)=>r&&r.caller)
acState.loadedAt=Date.now()
return acState.callers
}).catch(()=>acState.callers).then((rows)=>{acState.loading=null;return rows})
return acState.loading
}
function acInvalidateCallers(){
acState.loadedAt=0
return acRefreshCallers(true)
}
// Terminal hooks (terminal.js calls these when present).
function acTerminalSlashActive(value,caret){
const text=String(value||"")
if(caret!==undefined&&caret!==null&&caret!==text.length)return false
return acIsSlashTrigger(text)
}
function acTerminalSuggestItems(value){
return acMatchCallers(acState.callers,value).slice(0,8).map((c)=>({command:"/"+c.caller,title:"Action chain - "+c.steps+" step"+(c.steps===1?"":"s"),category:c.name,chainCaller:c.caller,family:"any"}))
}
function acTerminalExactCaller(value){
return acExactCaller(acState.callers,value)
}
// ---- Public API for the AI panel (and anyone else) ----
function loyaChainCallers(){
return acRefreshCallers(true).then((rows)=>rows.map((c)=>({caller:c.caller,name:c.name||"",steps:parseInt(c.steps,10)||0,description:c.description||""})))
}
function loyaRunChainByCaller(caller,opts){
opts=opts||{}
const wanted=acNormalizeCaller(caller)
return acRefreshCallers(true).then((rows)=>{
const hit=rows.find((c)=>c.caller===wanted)
if(!hit){
if(typeof showToast==="function")showToast("No action chain is called /"+wanted,"error")
return {started:false,reason:"unknown-caller"}
}
return acRunChain(hit.id,{name:hit.name,caller:hit.caller,source:opts.source||"terminal",chooseValues:!!opts.chooseValues})
})
}
// ---- Running ----
function acChainTitle(ctx){
return (ctx.name||"Action chain")+(ctx.caller?" (/"+ctx.caller+")":"")
}
function acStepTexts(steps){return (steps||[]).map((step)=>String((step&&step.command)||""))}
function acPicker(){return typeof LoyaValuePicker!=="undefined"&&LoyaValuePicker&&typeof LoyaValuePicker.resolveForRun==="function"?LoyaValuePicker:null}
function acLegacyResolution(live){
const found=live||{}
return {targetId:String(found.target_id||""),targetName:String(found.name||""),map:Object.assign({},found.map||{}),each:null,selections:{},names:(found.names||[]).slice(),secretValues:[]}
}
function acResolveValues(ctx,steps){
const picker=acPicker()
if(!picker)return bridgeCall("search.live_target").catch(()=>null).then(acLegacyResolution)
return picker.resolveForRun(acStepTexts(steps),{title:ctx.name||"Action chain",subtitle:ctx.caller?"/"+ctx.caller:"",mode:"action_chain",force:!!ctx.chooseValues})
}
function acLoopRows(steps,resolution,expandSteps){
const count=Math.max(1,(steps||[]).length)
return expandSteps(steps,resolution).map((item,index)=>({label:item.label,command:item.command,step:item.step-1,value:item.value,group:Math.floor(index/count)}))
}
function acRunPlan(steps,resolution,expandSteps){
const found=resolution||{}
const values=found.map||{}
const loop=!!(found.each&&found.each.values&&found.each.values.length>1&&typeof expandSteps==="function")
if(!loop){const stopAt=acFirstBlockedStep(steps,values);return {items:acBuildChainItems(steps,values,stopAt),steps:(steps||[]).map((step,index)=>index),stopAt:stopAt,loop:false}}
const missing=acMissingIndex(steps,values)
const rows=acLoopRows(steps,found,expandSteps)
const stopAt=rows.findIndex((row)=>missing[row.step])
return {items:acStopItems(rows,stopAt,missing),steps:rows.map((row)=>row.step),values:rows.map((row)=>row.value),stopAt:stopAt,loop:true}
}
function acText(value){return value===undefined||value===null?"":String(value)}
function acSecretList(resolution){
const found=resolution||{},map=found.map||{}
const named=Object.keys(map).filter((key)=>LoyaElements.isSecret(key)).map((key)=>map[key])
const looped=found.each&&LoyaElements.isSecret(found.each.element)?found.each.values||[]:[]
return Array.from(new Set((found.secretValues||[]).concat(named,looped).map((value)=>acText(value).trim()).filter(Boolean))).sort((first,second)=>second.length-first.length)
}
function acHoldsSecret(value,secrets){
const text=acText(value).trim()
return !!text&&secrets.some((secret)=>text.indexOf(secret)!==-1)
}
function acSecretKeys(resolution){
const found=resolution||{},map=found.map||{},secrets=acSecretList(found),out=new Set()
Object.keys(map).forEach((key)=>{if(LoyaElements.isSecret(key)||acHoldsSecret(map[key],secrets))out.add(key.toLowerCase())})
Object.keys(found.selections||{}).forEach((name)=>{const values=(found.selections[name]&&found.selections[name].values)||[];if(LoyaElements.isSecret(name)||values.some((value)=>acHoldsSecret(value,secrets)))out.add(name.toLowerCase())})
if(found.each&&(LoyaElements.isSecret(found.each.element)||(found.each.values||[]).some((value)=>acHoldsSecret(value,secrets))))out.add(String(found.each.element).toLowerCase())
return out
}
function acSecretName(secret,resolution){
const found=resolution||{},map=found.map||{}
const chosen=Object.keys(found.selections||{}).find((name)=>((found.selections[name]&&found.selections[name].values)||[]).some((value)=>acText(value).indexOf(secret)!==-1))
if(chosen)return chosen
const key=Object.keys(map).find((name)=>acText(map[name]).indexOf(secret)!==-1)
if(key)return (found.names||[]).find((name)=>String(name).toLowerCase()===key.toLowerCase())||key
return found.each&&(found.each.values||[]).some((value)=>acText(value).indexOf(secret)!==-1)?acLoopName(found):"secret"
}
function acStoredCommand(command,resolution,value){
const found=resolution||{},hidden=acSecretKeys(found),values={}
Object.keys(found.map||{}).forEach((key)=>{if(!hidden.has(key.toLowerCase()))values[key]=found.map[key]})
if(found.each&&value!==undefined&&value!==""&&!hidden.has(String(found.each.element).toLowerCase()))values[found.each.element]=value
const text=LoyaElements.resolve(acText(command),values,found.names||[]).text
return acSecretList(found).reduce((out,secret)=>out.split(secret).join("{"+acSecretName(secret,found)+"}"),text)
}
function acStoredItems(items,steps,plan,resolution){
return items.map((item,index)=>Object.assign({},item,{stored_command:acStoredCommand((steps[plan.steps[index]]||{}).command,resolution,plan.loop?(plan.values||[])[index]:undefined)}))
}
function acMaskedSelections(resolution){
const found=resolution||{},secrets=acSecretList(found),out={}
Object.keys(found.selections||{}).forEach((name)=>{
const selection=found.selections[name]||{}
const secret=LoyaElements.isSecret(name)
out[name]=Object.assign({},selection,{values:(selection.values||[]).map((value)=>secret||acHoldsSecret(value,secrets)?LoyaElements.MASK:value)})
})
return out
}
function acMaskedValues(resolution){
const found=resolution||{},secrets=acSecretList(found),masked=LoyaElements.maskValues(found.map||{}),out={}
Object.keys(masked).forEach((key)=>{out[key]=acHoldsSecret(masked[key],secrets)?LoyaElements.MASK:masked[key]})
return out
}
function acRunProfile(ctx,target,resolution){
const found=resolution||{}
const base=found.targetId?{target_id:found.targetId,name:target.name||found.targetName||""}:(target&&target.id?{target_id:String(target.id),name:target.name||""}:{target_id:"",name:""})
return Object.assign(base,{playbook_id:ctx.id===undefined||ctx.id===null?null:ctx.id,values:acMaskedValues(found),selections:acMaskedSelections(found)})
}
function acShownPlan(steps,resolution,plan,expandSteps,model){
const found=resolution||{}
const hide=(text)=>model&&typeof model.hideSecrets==="function"?model.hideSecrets(text,found):text
if(plan.loop&&model&&typeof model.maskedResolution==="function")return acRunPlan(steps,model.maskedResolution(found),expandSteps).items.map((item)=>Object.assign({},item,{command:hide(item.command),label:hide(item.label)}))
return acBuildChainItems(steps,LoyaElements.maskValues(found.map||{}),plan.stopAt).map((item)=>Object.assign({},item,{command:hide(item.command)}))
}
function acLoopName(resolution){
const each=resolution&&resolution.each
if(!each)return ""
return Object.keys(resolution.selections||{}).find((name)=>name.toLowerCase()===each.element)||each.element
}
function acRunChain(playbookId,opts){
const ctx=Object.assign({source:"chains"},opts||{},{id:playbookId})
if(!ctx.linear&&typeof chainsFlowRunChain==="function")return chainsFlowRunChain(playbookId,ctx).then((handled)=>handled||acRunChain(playbookId,Object.assign({},ctx,{linear:true})))
return Promise.all([bridgeCall("playbooks.get",[playbookId]),bridgeCall("playbooks.commands",[playbookId])]).then((res)=>{
const book=res[0]||{}
const steps=Array.isArray(res[1])?res[1]:[]
ctx.name=book.name||ctx.name||"Action chain"
ctx.caller=book.caller||ctx.caller||""
if(!steps.length){showToast("This action chain has no runnable steps","error");return {started:false,reason:"empty"}}
return acResolveValues(ctx,steps).then((resolution)=>{
if(!resolution)return {started:false,reason:"cancelled"}
const target={id:resolution.targetId||"",name:resolution.targetName||"",values:resolution.map||{}}
return acConfirmAndStart(ctx,steps,target,acFirstBlockedStep(steps,target.values),resolution)
})
}).catch((err)=>{
showToast(err&&err.message?err.message:"Could not load the action chain","error")
return {started:false,reason:"error"}
})
}
function acChainAiMade(ctx){
if(ctx&&ctx.aiMade)return true
const meta=typeof chainsFlowState!=="undefined"&&chainsFlowState&&chainsFlowState.meta?chainsFlowState.meta[String(ctx&&ctx.id)]:null
return !!(meta&&meta.aiMade)
}
function acExpandToolSteps(items,shellId,aiMade){
if(aiMade||typeof toolsChainStepLine!=="function")return Promise.resolve(items)
return Promise.all((items||[]).map((item)=>toolsChainStepLine(item.command,shellId).then((plan)=>{
if(!plan)return item
const stored=item.stored_command&&item.stored_command!==item.command?toolsChainStepLine(item.stored_command,shellId).then((storedPlan)=>storedPlan?storedPlan.line:item.stored_command):Promise.resolve(item.stored_command?plan.line:"")
return stored.then((storedLine)=>Object.assign({},item,{command:plan.line,stored_command:storedLine}))
})))
}
function acRunChainWithValues(playbookId,opts){return acRunChain(playbookId,Object.assign({},opts||{},{chooseValues:true}))}
function acConfirmAndStart(ctx,steps,target,stopAt,resolution){
const known=resolution&&Array.isArray(resolution.names)&&resolution.names.length?Promise.resolve(resolution.names):bridgeCall("search.live_target").then((live)=>(live&&live.names)||[]).catch(()=>[])
return known.then((names)=>acConfirmWithNames(ctx,steps,target,stopAt,names,resolution))
}
function acConfirmWithNames(ctx,steps,target,stopAt,names,resolution){
const picker=acPicker()
const expandSteps=picker&&typeof picker.expandSteps==="function"?picker.expandSteps:null
const found=resolution||{map:target.values}
const plan=acRunPlan(steps,Object.assign({},found,{map:found.map||target.values}),expandSteps)
if(!plan.loop&&stopAt>=0&&plan.stopAt<0){plan.stopAt=stopAt;plan.items=acBuildChainItems(steps,target.values,stopAt)}
const items=acStoredItems(plan.items,steps,plan,Object.assign({},found,{map:found.map||target.values}))
const runnable=plan.stopAt>=0?items.slice(0,plan.stopAt):items
const lookalikes=runnable.map((item,i)=>LoyaElements.lookalikes(steps[plan.steps[i]].command,names))
const risky=runnable.filter((item,i)=>typeof termCommandRisks==="function"&&termCommandRisks(item.command,{noise_level:steps[plan.steps[i]].noise_level,unresolved:LoyaElements.resolve(steps[plan.steps[i]].command,acValueMap(target.values)).missing,lookalikes:lookalikes[i]}).length).length
const notes=[]
if(plan.loop)notes.push("<li>Runs the "+steps.length+" step"+(steps.length===1?"":"s")+" once for each of "+found.each.values.length+" values of {"+acEscape(acLoopName(found))+"}: "+items.length+" items.</li>")
if(risky)notes.push("<li>"+risky+" of "+runnable.length+" steps were flagged risky.</li>")
const warning=LoyaElements.lookalikeText(Array.from(new Set(lookalikes.flat())))
if(warning)notes.push("<li>"+acEscape(warning)+"</li>")
if(plan.stopAt>=0)notes.push("<li>Stops before step "+(plan.stopAt+1)+" - steps "+(plan.stopAt+1)+"-"+items.length+" will be skipped (missing target values).</li>")
const shown=acShownPlan(steps,Object.assign({},found,{map:found.map||target.values}),plan,expandSteps,picker&&picker.Model)
const preview=shown.map((item,i)=>(plan.stopAt>=0&&i>=plan.stopAt?"-- ":"")+(i+1)+". "+item.command).join("\n")
const body='<div class="term-run-destination">'+(target.name?"Target <b>"+acEscape(target.name)+"</b>. ":"No live target. ")+"Steps run one at a time in the background, not in a terminal session.</div>"+(notes.length?'<ul class="term-risk-list">'+notes.join("")+"</ul>":"")+'<pre class="term-run-preview">'+acEscape(preview)+"</pre>"
const shellSelect=document.getElementById("terminalShellSelect")
const shellId=shellSelect?shellSelect.value:""
const profile=acRunProfile(ctx,target,Object.assign({},found,{map:found.map||target.values}))
const projectUid=typeof termProjectRunUid==="function"?termProjectRunUid({}):""
const guard=acScopeGuard()
return acExpandToolSteps(items,shellId,acChainAiMade(ctx)).then((ready)=>{
const scopeContext={project_uid:projectUid,target_id:(profile&&profile.target_id)||"",path:"chain",secrets:(found&&found.secretValues)||[]}
return (guard?guard.check(acRunnableCommands(ready),scopeContext):Promise.resolve(null)).then((scope)=>{
if(guard&&guard.blocked(scope))return guard.overrideFlow(scope,"chain").then(()=>({started:false,reason:"scope"}))
const outside=!!guard&&guard.needsConfirm(scope)
if(outside)guard.takeReason()
const fullBody=(outside?guard.confirmHtml(scope):"")+body+(guard&&!outside?guard.noScopeHtml(scope):"")
const ask=typeof termAskChainPolicy==="function"?termAskChainPolicy(acChainTitle(ctx),runnable.length,fullBody,risky>0||outside):Promise.resolve("stop")
return ask.then((policy)=>{
if(!policy)return {started:false,reason:"cancelled"}
const allowed=outside?guard.override(scope,"chain",guard.takeReason()):Promise.resolve(null)
const start=()=>bridgeCall("terminal.chain_start",[shellId,ready,policy,"playbook",ctx.name,profile,projectUid])
return allowed.then(()=>guard?guard.guardCall("chain",start):start()).then((res)=>{
if(!res)return {started:false,reason:"cancelled"}
if(typeof showStatusIsland==="function")showStatusIsland("Running "+acChainTitle(ctx)+(target.name?" on "+target.name:""))
const run=acTrackRun(res.chain_id,ctx,target,policy)
if(typeof termRefreshJobs==="function")termRefreshJobs()
if(typeof termStartJobsWatch==="function")termStartJobsWatch()
return {started:true,chain_id:res.chain_id,stop_at:plan.stopAt,policy:policy,target:target.name,target_id:target.id||"",items:items.length,run:run?run.chainId:null}
})
})
})
}).catch((err)=>{
showToast(err&&err.message?(guard?guard.cleanMessage(err):err.message):"Could not start the chain","error")
return {started:false,reason:"error"}
})
}
function acScopeGuard(){return typeof ScopeGuard!=="undefined"?ScopeGuard:null}
function acRunnableCommands(items){
const out=[]
for(const item of items||[]){
if(item&&item.skip_reason)break
if(item&&String(item.command||"").trim())out.push(String(item.command).trim())
}
return out
}
// ---- Live progress card ----
function acTrackRun(chainId,ctx,target,policy){
const run={chainId:chainId,playbookId:ctx.id,name:ctx.name,caller:ctx.caller,source:ctx.source,target:target?target.name:"",policy:policy,status:null,open:{},outputs:{},views:[],timer:null,collapsed:false}
acState.runs=acState.runs.filter((r)=>r.views.length||r.status&&acRunSummary(r.status).active).concat([run])
if(acState.runs.length>12)acState.runs.splice(0,acState.runs.length-12)
const host=acHostFor(ctx.source)
if(host)acMountRun(run,host)
// The Chains page detail view also shows the run when that chain is open there, wherever the run started.
const chainsHost=document.getElementById("cmdsChainRunHost")
if(chainsHost&&chainsHost!==host&&typeof chainsState!=="undefined"&&String(chainsState.currentId)===String(ctx.id))acMountRun(run,chainsHost)
acPollRun(run)
run.timer=setInterval(()=>acPollRun(run),AC_POLL_MS)
return run
}
function acHostFor(source){
const panel=document.getElementById("terminalPanel")
const panelOpen=panel&&!panel.classList.contains("hidden")
if(source==="chains"||source==="commands"){
const host=document.getElementById("cmdsChainRunHost")
// The host itself is display:none while empty, so test the chain view around it (visible while a chain is open).
if(host&&host.parentElement&&host.parentElement.offsetParent!==null)return host
}
if(source==="terminal"||panelOpen){
if(panel&&panelOpen)return acTerminalHost(panel)
}
return acDockHost()
}
function acTerminalHost(panel){
let host=document.getElementById("acTerminalRuns")
if(!host){
host=document.createElement("div")
host.id="acTerminalRuns"
host.className="ac-runs-overlay"
panel.appendChild(host)
}
return host
}
function acDockHost(){
let host=document.getElementById("acChainDock")
if(!host){
host=document.createElement("div")
host.id="acChainDock"
host.className="ac-runs-dock"
;(document.getElementById("content")||document.body).appendChild(host)
}
return host
}
function acMountRun(run,host){
if(run.views.some((v)=>v.parentNode===host))return
// One card per host: a newer run replaces a finished one in the same spot.
host.querySelectorAll(".ac-run").forEach((el)=>{
const other=acState.runs.find((r)=>r.views.indexOf(el)!==-1)
if(other&&other.status&&acRunSummary(other.status).active&&host.id!=="cmdsChainRunHost")return
if(other)other.views=other.views.filter((v)=>v!==el)
el.remove()
})
const el=document.createElement("div")
el.className="ac-run"
el.dataset.chain=run.chainId
el.addEventListener("click",(e)=>acHandleRunClick(run,el,e))
host.appendChild(el)
run.views.push(el)
acRenderRun(run)
}
function acUnmountView(run,el){
run.views=run.views.filter((v)=>v!==el)
el.remove()
}
// Shows the latest run of a chain inside the Chains page detail view (called by pages/chains.js).
function acShowRunsFor(playbookId,host){
if(!host)return
host.querySelectorAll(".ac-run").forEach((el)=>{
acState.runs.forEach((r)=>{r.views=r.views.filter((v)=>v!==el)})
el.remove()
})
const runs=acState.runs.filter((r)=>String(r.playbookId)===String(playbookId))
if(runs.length)acMountRun(runs[runs.length-1],host)
}
function acPollRun(run){
if(run.polling)return
run.polling=true
bridgeCall("terminal.chain_status",[run.chainId]).then((status)=>{
if(!status){acStopPolling(run);return}
run.status=status
const outs=Object.keys(run.open).filter((key)=>run.open[key]).map((key)=>{
const step=status.steps.find((s)=>s.job_key===key)
if(!step||step.state==="pending"||step.state==="skipped")return null
if(run.outputs[key]!==undefined&&step.state!=="running"&&run.outputs[key+":final"])return null
return bridgeCall("terminal.batch_output",[key,false]).then((text)=>{run.outputs[key]=text||"";if(step.state!=="running")run.outputs[key+":final"]=true}).catch(()=>{})
}).filter(Boolean)
return Promise.all(outs).then(()=>{
acRenderRun(run)
if(!acRunSummary(status).active){
acStopPolling(run)
acRunFinished(run)
}
})
}).catch(()=>{}).then(()=>{run.polling=false})
}
function acStopPolling(run){
if(run.timer)clearInterval(run.timer)
run.timer=null
}
function acRunFinished(run){
const s=acRunSummary(run.status)
if(typeof termRefreshJobs==="function")termRefreshJobs()
const text=acChainTitle(run)+(s.failed?" - "+s.failed+" failed":s.skipped?" - stopped, "+s.skipped+" skipped":" - all "+s.total+" steps done")
if(typeof showStatusIsland==="function")showStatusIsland(text,s.failed?"error":"")
if(typeof toastAddHistory==="function")toastAddHistory(text,s.failed?"error":"success",null,{kind:"jobs"})
}
function acRunElapsed(run){
const steps=(run.status&&run.status.steps)||[]
const starts=steps.filter((s)=>s.state!=="pending"&&s.state!=="skipped").map((s)=>acParseTime(s.started_at)).filter((t)=>!isNaN(t))
if(!starts.length)return ""
const start=Math.min.apply(null,starts)
const s=acRunSummary(run.status)
let end=Date.now()
if(!s.active){
const ends=steps.map((x)=>acParseTime(x.ended_at)).filter((t)=>!isNaN(t))
if(ends.length)end=Math.max.apply(null,ends)
}
return acFormatDuration(Math.max(0,end-start))
}
function acStepMeta(step){
if(step.state==="pending")return "pending"
if(step.state==="running")return "running "+acStepDuration(step)
if(step.state==="skipped")return "skipped"
const code=step.exit_code===null||step.exit_code===undefined?"":"exit "+step.exit_code
if(step.state==="done")return [code||"done",acStepDuration(step)].filter(Boolean).join(" - ")
return [step.state==="failed"?code||"failed":step.state,acStepDuration(step)].filter(Boolean).join(" - ")
}
function acRunHtml(run){
const status=run.status
const steps=(status&&status.steps)||[]
const s=acRunSummary(status)
const current=s.running>=0?"Step "+(s.running+1)+" of "+s.total:s.active?"Starting...":s.state==="done"?"All "+s.total+" steps done":s.state==="failed"?s.failed+" failed":"Stopped"
const sub=[current,acRunElapsed(run),run.target?"on "+run.target:""].filter(Boolean).join(" - ")
const actions=(s.active?'<button type="button" class="ac-run-btn ac-run-cancel" data-ac="cancel" title="Cancel the rest of this chain"><i class="icon icon-stop"></i><span>Cancel</span></button>':'<button type="button" class="ac-run-btn" data-ac="again" title="Run this chain again"><i class="icon icon-refresh"></i></button><button type="button" class="ac-run-btn" data-ac="again-values" title="Run with values..."><i class="icon icon-sliders"></i></button>')+'<button type="button" class="ac-run-btn" data-ac="collapse" title="'+(run.collapsed?"Show steps":"Hide steps")+'"><i class="icon icon-arrow-'+(run.collapsed?"down":"up")+'"></i></button>'+(s.active?"":'<button type="button" class="ac-run-btn" data-ac="close" title="Close"><i class="icon icon-close"></i></button>')
const bar='<div class="ac-run-bar" title="'+s.percent+'%">'+steps.map((step)=>'<span class="ac-seg ac-'+acEscape(step.state)+'"></span>').join("")+"</div>"
const rows=steps.map((step,i)=>{
const open=!!run.open[step.job_key]
const reason=step.state==="skipped"&&step.skip_reason?'<div class="ac-step-reason">'+acEscape(step.skip_reason)+"</div>":""
const out=open?'<pre class="ac-step-out" data-out="'+acEscape(step.job_key)+'">'+acEscape(step.state==="pending"?"Not started yet.":step.state==="skipped"?"This step did not run.":run.outputs[step.job_key]===undefined?"Loading output...":run.outputs[step.job_key]||"(no output)")+"</pre>":""
return '<div class="ac-step ac-'+acEscape(step.state)+(open?" open":"")+'" data-job="'+acEscape(step.job_key)+'" title="Click to '+(open?"hide":"show")+' this step\'s output"><span class="ac-step-mark"></span><span class="ac-step-num">'+(i+1)+'</span><div class="ac-step-main"><div class="ac-step-label">'+acEscape(step.label||"Step "+(i+1))+'</div><div class="ac-step-cmd">'+acEscape(step.command||"")+"</div>"+reason+'</div><span class="ac-step-meta">'+acEscape(acStepMeta(step))+"</span></div>"+out
}).join("")
const foot=s.active?"":'<div class="ac-run-foot"><span>'+[s.done+" done",s.failed?s.failed+" failed":"",s.skipped?s.skipped+" skipped":""].filter(Boolean).join(" - ")+'</span>'+(typeof loyaOpenChain==="function"?'<button type="button" class="ac-run-link" data-ac="open" title="Open this chain on the Chains page">Open chain</button>':"")+'<button type="button" class="ac-run-link" data-ac="jobs">Open in Jobs</button></div>'
return '<div class="ac-run-head"><span class="ac-run-icon"></span><div class="ac-run-titles"><div class="ac-run-name">'+(run.caller?'<span class="ac-run-caller">/'+acEscape(run.caller)+"</span>":"")+acEscape(run.name||"Action chain")+'</div><div class="ac-run-sub">'+acEscape(sub)+'</div></div><div class="ac-run-actions">'+actions+'</div></div>'+bar+'<div class="ac-run-steps">'+rows+"</div>"+foot
}
function acRenderRun(run){
const s=acRunSummary(run.status)
run.views.forEach((el)=>{
const list=el.querySelector(".ac-run-steps")
const listTop=list?list.scrollTop:0
const pins={}
el.querySelectorAll(".ac-step-out").forEach((pre)=>{pins[pre.dataset.out]={top:pre.scrollTop,bottom:pre.scrollTop+pre.clientHeight>=pre.scrollHeight-4}})
el.className="ac-run ac-run-"+s.state+(run.collapsed?" collapsed":"")
el.innerHTML=run.status?acRunHtml(run):'<div class="ac-run-head"><span class="ac-run-icon"></span><div class="ac-run-titles"><div class="ac-run-name">'+acEscape(run.name||"Action chain")+'</div><div class="ac-run-sub">Starting...</div></div></div>'
const newList=el.querySelector(".ac-run-steps")
if(newList)newList.scrollTop=listTop
el.querySelectorAll(".ac-step-out").forEach((pre)=>{
const pin=pins[pre.dataset.out]
pre.scrollTop=!pin||pin.bottom?pre.scrollHeight:pin.top
})
})
}
function acHandleRunClick(run,el,e){
const btn=e.target.closest("[data-ac]")
if(btn){
e.stopPropagation()
const what=btn.dataset.ac
if(what==="cancel"){
bridgeCall("terminal.chain_cancel",[run.chainId]).then(()=>{showStatusIsland("Chain cancelled - remaining steps skipped");acPollRun(run)}).catch((err)=>showToast(err&&err.message?err.message:"Could not cancel the chain","error"))
}else if(what==="close")acUnmountView(run,el)
else if(what==="collapse"){run.collapsed=!run.collapsed;acRenderRun(run)}
else if(what==="again")acRunChain(run.playbookId,{name:run.name,caller:run.caller,source:run.source})
else if(what==="again-values")acRunChainWithValues(run.playbookId,{name:run.name,caller:run.caller,source:run.source})
else if(what==="open"&&typeof loyaOpenChain==="function")loyaOpenChain(run.playbookId).catch(()=>{})
else if(what==="jobs"&&typeof termToggleJobsDrawer==="function"){
if(typeof termOpenPanel==="function"&&typeof termState!=="undefined"&&!termState.open)termOpenPanel()
if(typeof termState!=="undefined"&&!termState.jobsOpen)termToggleJobsDrawer()
}
return
}
if(e.target.closest(".ac-step-out"))return
const row=e.target.closest(".ac-step")
if(!row)return
const key=row.dataset.job
run.open[key]=!run.open[key]
acRenderRun(run)
if(run.open[key])bridgeCall("terminal.batch_output",[key,false]).then((text)=>{run.outputs[key]=text||"";acRenderRun(run)}).catch(()=>{})
}
document.addEventListener("DOMContentLoaded",()=>{setTimeout(()=>acRefreshCallers(true),1500)})
if(typeof module!=="undefined"&&module.exports)module.exports={acNormalizeCaller,acCallerError,acSlugifyCaller,acIsSlashTrigger,acMatchCallers,acExactCaller,acPlaceholderKeys,acValueMap,acMissingByStep,acFirstBlockedStep,acResolveCommand,acMissingIndex,acStopItems,acBuildChainItems,acStepTexts,acLegacyResolution,acRunPlan,acLoopName,acSecretList,acSecretKeys,acStoredCommand,acStoredItems,acMaskedSelections,acMaskedValues,acRunProfile,acParseTime,acFormatDuration,acRunSummary,AC_RESERVED_CALLERS}
