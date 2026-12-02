const LoyaValuePicker=(function(Model){
if(!Model)return undefined
const esc=(value)=>String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
const isChain=(opts)=>opts.mode==="action_chain"||opts.mode==="flow"
const TEXT_ROLES=["search","new"]
const rememberedSave={}
const secretStore=new Map()
const SECRET_STORE_LIMIT=500
let secretSerial=0
let secretListening=false
function call(name,args){return bridgeCall(name,args||[])}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function legacy(){return call("search.live_target").catch(()=>null).then(Model.legacyResolution)}
function load(texts,targetId,projectUid){
if(!projectUid)return call("profiles.run_candidates",[texts,targetId||""])
return call("profiles.run_candidates",[texts,targetId||"",projectUid]).catch(()=>call("profiles.run_candidates",[texts,targetId||""]))
}
const SCOPE_DELAY=250
function scopeGuard(){return typeof ScopeGuard!=="undefined"?ScopeGuard:null}
function filledTexts(view,resolution){
if(isChain(view.opts))return Model.filledLines(view.texts,resolution).filter((line)=>!line.missing.length).map((line)=>line.text)
return Model.expand(view.texts[0]||"",resolution).map((run)=>run.text)
}
function drawScope(view,resolution){
const guard=scopeGuard()
const host=view.root.querySelector('[data-role="scope"]')
if(!guard||!host||view.opts.purpose!=="run")return
clearTimeout(view.scopeTimer)
const serial=(view.scopeSerial||0)+1
view.scopeSerial=serial
view.scopeTimer=setTimeout(()=>{
const targetId=(view.data.profile&&view.data.profile.target_id)||view.opts.targetId||""
guard.check(filledTexts(view,resolution),{project_uid:view.opts.projectUid||"",target_id:targetId,path:"picker",secrets:Model.secretsOf(resolution)}).then((evaluation)=>{
if(view.scopeSerial!==serial||view.settled)return
host.innerHTML=guard.previewHtml(evaluation)
})
},SCOPE_DELAY)
}
function optionsOf(options){return Object.assign({title:"",subtitle:"",mode:"command",force:false,targetId:"",allowEach:true,purpose:"run",runLabel:"",lockTarget:false},options||{})}
function boundRun(opts){return !opts.targetId&&opts.purpose==="run"&&opts.destination!=="new"&&typeof termProjectBeforeRun==="function"&&typeof termActiveBinding==="function"&&!!termActiveBinding()}
function resolveForRun(texts,options){
const opts=optionsOf(options)
const list=(Array.isArray(texts)?texts:[texts]).map((text)=>text===undefined||text===null?"":String(text))
if(!boundRun(opts))return resolveWith(list,opts)
return Promise.resolve(termProjectBeforeRun(opts)).catch(()=>opts).then((bound)=>bound?resolveWith(list,bound).then((result)=>result&&bound.projectUid?Object.assign(result,{projectUid:bound.projectUid}):result):null)
}
function resolveWith(list,opts){
return load(list,opts.targetId,opts.projectUid).then((data)=>{
if(!data||!Array.isArray(data.elements))return legacy()
const state=Model.stateOf(data,opts)
const card=typeof LoyaProfileCard!=="undefined"
if(!state.needsCard){
const quiet=state.hasProfile||isChain(opts)?Model.defaultResolution(data,opts):Model.buildResolution(data,{},opts)
return quiet.unsafe.length&&card&&opts.purpose!=="defaults"?openCard(list,data,opts):quiet
}
if(!card)return Model.defaultResolution(data,opts)
return openCard(list,data,opts)
},()=>legacy())
}
function copyWithValues(text,options){
const raw=text===undefined||text===null?"":String(text)
const opts=Object.assign({mode:"command",force:true,allowEach:true},options||{},{purpose:"copy"})
return resolveForRun([raw],opts).then((resolution)=>{
if(!resolution)return null
const filled=Model.expand(raw,resolution).map((item)=>item.text).join("\n")
if(typeof navigator!=="undefined"&&navigator.clipboard)navigator.clipboard.writeText(filled).then(()=>toast(resolution.each?"Copied "+resolution.each.values.length+" commands":"Copied command")).catch(()=>toast("Copy failed","error"))
return filled
})
}
function chooseDefaults(targetId,names){
const list=(names||[]).map((name)=>"{"+name+"}")
return resolveForRun([list.join(" ")],{title:"Choose values",mode:"command",force:true,targetId:targetId||"",allowEach:false,purpose:"defaults"})
}
function secretKey(value){
secretSerial++
const key="s"+secretSerial
secretStore.set(key,value)
if(secretStore.size>SECRET_STORE_LIMIT)secretStore.delete(secretStore.keys().next().value)
return key
}
function onSecretReveal(event){
const button=event.target&&typeof event.target.closest==="function"?event.target.closest("[data-secret-reveal]"):null
if(!button)return
event.preventDefault()
event.stopPropagation()
const holder=button.closest(".pf-val-secret"),value=holder?secretStore.get(holder.dataset.secret):undefined
if(value===undefined)return
const revealed=button.getAttribute("aria-pressed")!=="true"
holder.querySelector(".pf-val-secret-text").textContent=revealed?value:Model.MASK
holder.classList.toggle("is-revealed",revealed)
button.setAttribute("aria-pressed",revealed?"true":"false")
button.textContent=revealed?"Hide":"Show"
}
function listenSecrets(){
if(secretListening||typeof document==="undefined"||typeof document.addEventListener!=="function")return
secretListening=true
document.addEventListener("click",onSecretReveal,true)
}
function secretHtml(text,secrets){
listenSecrets()
return Model.secretSegments(text,secrets).map((segment)=>segment.secret?`<span class="pf-val-secret" data-secret="${secretKey(segment.text)}"><span class="pf-val-secret-text">${esc(Model.MASK)}</span><button type="button" class="pf-val-secret-reveal" data-secret-reveal aria-pressed="false" aria-label="Show or hide this secret value">Show</button></span>`:esc(segment.text)).join("")
}
function mask(value){return value===undefined||value===null||String(value)===""?"":Model.MASK}
function stateOf(runCandidates,options){return Model.stateOf(runCandidates,options)}
function elementAt(view,lower){return (view.data.elements||[]).find((element)=>Model.lowerOf(element)===lower)}
function titleOf(view){
const opts=view.opts,profile=view.data.profile||{}
if(opts.purpose==="defaults")return "Choose values"+(profile.name?" for "+profile.name:"")
if(opts.purpose==="copy")return "Copy with values"+(opts.title?' "'+opts.title+'"':"")
return (isChain(opts)?"Run chain":"Values for")+(opts.title?' "'+opts.title+'"':"")
}
function actionsOf(view){
const opts=view.opts,out=[]
if(opts.purpose!=="defaults"&&typeof profilesOpenForm==="function")out.push({id:"fill",label:"Fill on profile",icon:"edit",kind:"ghost"})
if(opts.mode==="command"&&opts.purpose==="run")out.push({id:"copy",label:"Copy command",icon:"copy",kind:"ghost"})
out.push({id:"cancel",label:"Cancel",kind:"ghost"})
const icons={defaults:"save",copy:"copy"}
out.push({id:"run",label:opts.runLabel||(opts.purpose==="defaults"?"Save choices":opts.purpose==="copy"?"Copy":isChain(opts)?"Run chain":"Run"),icon:icons[opts.purpose]||"play",kind:"primary"})
return out
}
function profileHtml(view){
if(view.opts.lockTarget&&Model.hasProfile(view.data))return ""
const choices=Array.isArray(view.opts.targetChoices)?view.opts.targetChoices:null
const profiles=(view.data.profiles||[]).filter((profile)=>!choices||choices.includes(profile.target_id)).sort((a,b)=>(b.live?1:0)-(a.live?1:0))
const current=(view.data.profile&&view.data.profile.target_id)||""
const live=!!(view.data.profile&&view.data.profile.live)
const options=(current?"":'<option value="">Choose a profile</option>')+profiles.map((profile)=>`<option value="${esc(profile.target_id)}"${profile.target_id===current?" selected":""}>${esc(profile.name)}${profile.live?" (live)":""}</option>`).join("")
return `<div class="pf-val-target"><label class="pf-val-target-label" for="pfValProfile">Target</label><select id="pfValProfile" class="pf-val-select" data-role="profile">${options}</select><label class="pf-val-check${!current||live||view.opts.hideMakeLive?" hidden":""}"><input type="checkbox" data-role="live"${view.makeLive?" checked":""}><span>Make it live</span></label></div>`
}
function canEachSingle(view,element){return view.allowEach&&!element.multi&&(view.opts.mode==="command"||view.opts.mode==="action_chain")}
function blockHtml(view,element,index){
const lower=Model.lowerOf(element),state=Model.elementState(element),selection=view.selections[lower],opts=view.opts
const listed=Model.listMode(element,selection)
const count=(element.candidates||[]).length,secret=Model.isSecret(element)
const steps=isChain(opts)?Model.stepsUsing(view.texts,lower):[]
const head=`<div class="pf-val-block-head"><span class="pf-val-name" id="pfValName${index}">{${esc(element.name)}}</span><span class="pf-val-tag">${esc(Model.typeLabel(element.value_type))}</span><span class="pf-val-tag">${element.multi?"Multi":"Single"}</span>${steps.length?`<span class="pf-val-steps">steps ${steps.map((number)=>`<button type="button" class="pf-val-step-chip" data-act="step" data-step="${number}">${number}</button>`).join("")}</span>`:""}<span class="pf-val-state" data-role="state"></span></div>`
const search=count>=Model.SEARCH_FROM?`<input type="text" class="pf-val-search" data-role="search" value="${esc(view.search[lower]||"")}" placeholder="Search ${count} values" aria-label="Search the values of {${esc(element.name)}}" autocomplete="off" spellcheck="false">`:""
const list=count?`<div class="pf-val-options" role="${listed?"group":"radiogroup"}" aria-labelledby="pfValName${index}" data-role="options"></div><div class="pf-val-pager hidden" data-role="pager"></div>`:""
const eachSwitch=canEachSingle(view,element)?`<label class="pf-val-check pf-val-each"><input type="checkbox" data-role="each"${selection.mode==="each"?" checked":""}><span>Run once per value</span></label>`:""
const modes=view.allowEach&&element.multi?`<span class="pf-val-seg" role="radiogroup" aria-label="How to use several values"><button type="button" role="radio" data-act="mode" data-mode="join">Join</button><button type="button" role="radio" data-act="mode" data-mode="each">Each</button></span>`:opts.mode==="flow"?'<span class="pf-val-hint">Use a Loop node to run per value</span>':""
const tools=listed?`<div class="pf-val-tools">${count?'<button type="button" class="pf-val-link" data-act="all">Select all shown</button><button type="button" class="pf-val-link" data-act="clear">Clear</button>':""}<span class="pf-val-join" data-role="join"></span>${modes}${eachSwitch}</div>`:eachSwitch?`<div class="pf-val-tools">${eachSwitch}</div>`:""
const typedValue=!listed&&selection.typed.length?` value="${esc(selection.typed[0])}"`:""
const fresh=`<div class="pf-val-new"><input type="${secret?"password":"text"}" class="pf-val-input" data-role="new"${typedValue} placeholder="Enter a new value" aria-label="New value for {${esc(element.name)}}" autocomplete="off" spellcheck="false">${listed?'<button type="button" class="pf-val-button" data-act="add">Add</button>':""}${state==="missing"?'<button type="button" class="pf-val-link" data-act="leave">Leave empty</button>':""}</div><div class="pf-val-chips" data-role="chips"></div><p class="pf-val-error" data-role="error" role="alert"></p><p class="pf-val-warning" data-role="warning"></p>`
const flag=(name,label,on)=>`<label class="pf-val-check"><input type="checkbox" data-flag="${name}"${on?" checked":""}><span>${label}</span></label>`
const flags=Model.hasProfile(view.data)?`<div class="pf-val-flags">${flag("save","Save to profile",selection.save)}${element.collect_choices?flag("remember","Remember as a choice",selection.remember):""}${flag("pin","Pin as default",selection.pin)}</div>`:""
return `<section class="pf-val-block is-${state}" data-element="${esc(lower)}" tabindex="-1">${head}${search}${list}${tools}${fresh}${flags}</section>`
}
function bodyHtml(view){
const elements=view.data.elements||[]
const groups={missing:[],choose:[],filled:[]}
elements.forEach((element,index)=>{const state=Model.elementState(element),lower=Model.lowerOf(element),open=state==="choose"||view.selections[lower].mode==="each"&&!element.multi||Model.valuesOf(element,view.selections[lower]).some(Model.isUnsafeValue);groups[state==="missing"?"missing":open?"choose":"filled"].push(blockHtml(view,element,index))})
const profile=Model.hasProfile(view.data)
const blocks=profile?groups.missing.join("")+groups.choose.join("")+(groups.filled.length?`<div class="pf-val-filled"><button type="button" class="pf-val-filled-toggle" data-act="filled" aria-expanded="${view.expanded}"><i class="icon icon-caret-right"></i><span>Filled automatically (${groups.filled.length})</span><span class="pf-val-filled-list" data-role="filled"></span></button><div class="pf-val-filled-blocks${view.expanded?"":" hidden"}">${groups.filled.join("")}</div></div>`:""):'<p class="pf-val-empty">Choose a profile to see its values.</p>'
const pinRow=groups.choose.length?`<label class="pf-val-check"><input type="checkbox" data-role="pinall"${view.pinAll?" checked":""}><span>Remember these choices for this profile</span></label>`:""
const askRow=view.opts.purpose==="run"?`<label class="pf-val-check"><input type="checkbox" data-role="askagain"${view.askAgain?" checked":""}><span>Ask again next time</span></label>`:""
const remember=profile&&view.opts.purpose!=="defaults"&&(pinRow||askRow)?`<div class="pf-val-options-row">${pinRow}${askRow}</div>`:""
const preview=view.opts.purpose==="defaults"?"":'<div class="pf-val-preview" data-role="preview"></div>'+(view.opts.purpose==="run"?'<div class="sg-preview-slot" data-role="scope"></div>':"")+'<div class="pf-val-unsafe hidden" data-role="unsafe" role="alert"></div>'
view.unsafeShown=null
return profileHtml(view)+`<p class="pf-val-summary">${esc(profile?Model.summaryText(view.data):"")}</p><div class="pf-val-blocks">${blocks}</div>${remember}${preview}`
}
function blockOf(view,lower){return Array.from(view.root.querySelectorAll(".pf-val-block")).find((block)=>block.dataset.element===lower)||null}
function rowsOf(view,element){
const lower=Model.lowerOf(element)
const ordered=Model.orderCandidates(element,Model.chosenRecordIds(view.data,view.selections))
return Model.pageOf(Model.filterCandidates(element,ordered,view.search[lower]),view.page[lower])
}
function optionHtml(view,element,row,index){
const candidate=row.candidate,lower=Model.lowerOf(element),secret=Model.isSecret(element,candidate),revealed=!!view.reveal[candidate.id]
const selected=(view.selections[lower].ids||[]).includes(candidate.id)
const unsafe=Model.isUnsafeValue(candidate.value)
const tags=(candidate.is_default?'<span class="pf-val-tag pf-val-tag-default">Default</span>':"")+(Model.lastUsedIds(element).includes(candidate.id)?'<span class="pf-val-tag pf-val-tag-last">Last used</span>':"")+(row.onHost?'<span class="pf-val-tag">On this host</span>':"")+(candidate.origin==="choice"?'<span class="pf-val-tag">Choice</span>':"")+(unsafe?'<span class="pf-val-tag pf-val-tag-unsafe">Shell characters</span>':"")
return `<label class="pf-val-option${selected?" is-selected":""}${unsafe?" is-unsafe":""}"><input type="${Model.listMode(element,view.selections[lower])?"checkbox":"radio"}" name="pfVal_${esc(lower)}" value="${esc(candidate.id)}"${selected?" checked":""}><span class="pf-val-key" aria-hidden="true">${index<9?index+1:""}</span><span class="pf-val-value${secret&&!revealed?" is-masked":""}">${esc(secret&&revealed?candidate.value:Model.displayOf(element,candidate))}</span><span class="pf-val-context">${esc(Model.contextOf(element,candidate))}</span><span class="pf-val-source"><span class="pf-val-dot" data-source="${esc(candidate.source||candidate.origin||"")}"></span>${esc(Model.sourceOf(candidate))}</span>${tags}${secret?`<button type="button" class="pf-val-link pf-val-reveal" data-act="reveal" data-id="${esc(candidate.id)}">${revealed?"Hide":"Show"}</button>`:""}</label>`
}
function drawOptions(view,lower){
const block=blockOf(view,lower),element=elementAt(view,lower)
const host=block&&block.querySelector('[data-role="options"]')
if(!host)return
const page=rowsOf(view,element)
view.page[lower]=page.page
host.innerHTML=page.rows.length?page.rows.map((row,index)=>optionHtml(view,element,row,index)).join(""):'<p class="pf-val-empty">No value matches your search.</p>'
const pager=block.querySelector('[data-role="pager"]')
pager.classList.toggle("hidden",page.pages<2)
pager.innerHTML=page.pages<2?"":`<button type="button" class="pf-val-link" data-act="page" data-dir="-1"${page.page?"":" disabled"}>Previous</button><span>${page.page+1} of ${page.pages}</span><button type="button" class="pf-val-link" data-act="page" data-dir="1"${page.page+1<page.pages?"":" disabled"}>Next</button>`
}
function drawChips(view,lower){
const block=blockOf(view,lower),element=elementAt(view,lower),host=block&&block.querySelector('[data-role="chips"]')
if(!host)return
if(!Model.listMode(element,view.selections[lower])){host.innerHTML="";return}
const secret=Model.isSecret(element)
host.innerHTML=view.selections[lower].typed.map((value,index)=>`<span class="pf-val-chip"><span>${esc(secret?Model.MASK:value)}</span><button type="button" class="pf-val-chip-remove" data-act="unchip" data-index="${index}" aria-label="Remove ${esc(secret?"this value":value)}"><i class="icon icon-close"></i></button></span>`).join("")
}
function render(view){
view.root.innerHTML=bodyHtml(view)
if(typeof uiSelectEnhanceIn==="function")uiSelectEnhanceIn(view.root)
;(view.data.elements||[]).forEach((element)=>{const lower=Model.lowerOf(element);drawOptions(view,lower);drawChips(view,lower)})
refresh(view)
}
function previewHtml(view,resolution){
const secrets=Model.secretsOf(resolution)
if(isChain(view.opts)){
const lines=Model.filledLines(view.texts,resolution)
const loop=resolution.each?`<p class="pf-val-preview-head">Runs ${resolution.each.values.length} times per step, once for each {${esc(Model.writtenName(view.texts,resolution.each.element,(elementAt(view,resolution.each.element)||{}).name))}}</p>`:'<p class="pf-val-preview-head">Steps</p>'
return loop+'<ol class="pf-val-step-list">'+lines.map((line)=>`<li class="pf-val-step-line ${line.missing.length?"is-missing":"is-ready"}" data-step-line="${line.number}"><span class="pf-val-step-number">${line.number}</span><span class="pf-val-step-mark">${line.missing.length?"!":"ok"}</span><code>${secretHtml(line.text,secrets)}</code>${line.missing.length?`<span class="pf-val-step-missing">missing ${esc(line.missing.map((name)=>"{"+name+"}").join(" "))}</span>`:""}</li>`).join("")+"</ol>"
}
const runs=Model.expand(view.texts[0]||"",resolution)
const head=runs.length>1?`<p class="pf-val-preview-head">Runs ${runs.length} times</p>`:""
return head+`<pre class="pf-val-preview-code">${runs.slice(0,3).map((run)=>secretHtml(run.text,secrets)).join("\n")}</pre>`+(runs.length>3?`<p class="pf-val-preview-more">and ${runs.length-3} more</p>`:"")
}
function unsafeHtml(view,found){
const names=found.map((item)=>"{"+item.name+"}").join(", ")
const shown=found.filter((item)=>!item.secret).map((item)=>item.values.join(", ")).join(", ")
const one=found.length===1
return `<p class="pf-val-unsafe-text"><i class="icon icon-warning"></i><span>${esc(names)} ${one?"has":"have"} shell characters (; &amp; | $ &lt; &gt; ( ) quotes, control characters) or ${one?"starts":"start"} with a dash${shown?": "+esc(shown):""}. Such a value can change what the command does. Check it first.</span></p><label class="pf-val-check"><input type="checkbox" data-role="unsafeok"><span>I checked ${one?"this value":"these values"}, ${view.opts.purpose==="copy"?"copy":"run"} anyway</span></label>`
}
function drawUnsafe(view){
const host=view.root.querySelector('[data-role="unsafe"]')
if(!host)return
const signature=view.opts.purpose==="defaults"?"":Model.unsafeSignature(view.data,view.selections)
if(signature===view.unsafeShown)return
view.unsafeShown=signature
view.unsafeConfirmed=""
host.classList.toggle("hidden",!signature)
host.innerHTML=signature?unsafeHtml(view,Model.unsafeOf(view.data,view.selections)):""
const preview=view.root.querySelector('[data-role="preview"]')
if(preview)preview.classList.toggle("is-unsafe",!!signature)
}
function problemsOf(view){return Model.problems(view.data,view.selections,view.opts,view.texts,view.unsafeConfirmed)}
function refresh(view){
drawUnsafe(view)
const resolution=Model.buildResolution(view.data,view.selections,view.opts)
const shown=Model.maskedResolution(resolution)
;(view.data.elements||[]).forEach((element)=>{
const lower=Model.lowerOf(element),block=blockOf(view,lower)
if(!block)return
const selection=view.selections[lower],values=Model.valuesOf(element,selection)
const state=Model.elementState(element),listed=Model.listMode(element,selection)
block.querySelector('[data-role="state"]').textContent=values.length?(listed?values.length+" chosen":"Chosen"):state==="missing"?"No value":listed?"Choose one or more":"Choose one"
block.classList.toggle("is-done",values.length>0)
const unsafe=values.some(Model.isUnsafeValue)
block.classList.toggle("is-unsafe",unsafe)
const warning=block.querySelector('[data-role="warning"]')
if(warning)warning.textContent=unsafe?"Shell characters or a leading dash in the chosen value, check it before you run":""
const join=block.querySelector('[data-role="join"]')
if(join)join.textContent=selection.mode==="each"&&view.allowEach?"runs once per value":'joined with "'+Model.separatorOf(element).replace(/\n/g,"\\n")+'"'
const taken=Object.keys(view.selections).some((other)=>other!==lower&&view.selections[other].mode==="each")
block.querySelectorAll('[data-act="mode"]').forEach((button)=>{
const on=button.dataset.mode===(view.allowEach?selection.mode:"join")
button.setAttribute("aria-checked",on?"true":"false")
button.disabled=!on&&button.dataset.mode==="each"&&taken&&isChain(view.opts)
})
const eachBox=block.querySelector('[data-role="each"]')
if(eachBox)eachBox.disabled=selection.mode!=="each"&&taken&&isChain(view.opts)
})
const filled=view.root.querySelector('[data-role="filled"]')
if(filled)filled.textContent=(view.data.elements||[]).filter((element)=>["single","default"].includes(Model.elementState(element))).map((element)=>{const value=shown.map[Model.lowerOf(element)];return "{"+element.name+"} "+(value===undefined?"no value":value)}).join("   ")
const preview=view.root.querySelector('[data-role="preview"]')
if(preview)preview.innerHTML=previewHtml(view,resolution)
drawScope(view,resolution)
const blocking=problemsOf(view).some((problem)=>problem.blocking)
if(view.status)view.status.textContent=Model.statusText(view.data,view.selections,view.opts,view.texts,view.unsafeConfirmed)||(view.opts.purpose==="copy"?"Enter to copy":view.opts.mode==="command"?"Enter to run":"")
if(view.card&&view.card.setAction)view.card.setAction("run",{disabled:blocking})
}
function setError(view,lower,message){
const block=blockOf(view,lower),line=block&&block.querySelector('[data-role="error"]')
if(line)line.textContent=message||""
if(block)block.classList.toggle("is-invalid",!!message)
}
function focusProfile(view){
const select=view.root.querySelector('[data-role="profile"]')
const trigger=select&&select.nextElementSibling&&select.nextElementSibling.classList.contains("ui-select-trigger")?select.nextElementSibling:select
if(trigger)trigger.focus()
}
function focusProblem(view,problem){
const box=problem&&problem.unsafe?view.root.querySelector('[data-role="unsafeok"]'):null
if(!box){focusBlock(view,problem?problem.lower:"");return}
box.focus()
if(box.scrollIntoView)box.scrollIntoView({block:"nearest"})
}
function focusBlock(view,lower){
const block=lower?blockOf(view,lower):null
if(!block){focusProfile(view);return}
if(block.closest(".pf-val-filled-blocks.hidden")){view.expanded=true;block.closest(".pf-val-filled-blocks").classList.remove("hidden")}
const target=block.querySelector(".pf-val-options input:checked")||block.querySelector(".pf-val-options input")||block.querySelector('[data-role="new"]')||block
target.focus()
if(block.scrollIntoView)block.scrollIntoView({block:"nearest"})
}
function persist(view){
const targetId=(view.data.profile&&view.data.profile.target_id)||""
if(!targetId)return Promise.resolve()
return (view.data.elements||[]).reduce((chain,element)=>chain.then(()=>{
const lower=Model.lowerOf(element),selection=view.selections[lower]
selection.newIds=[]
const typed=Model.valuesOf(element,{typed:selection.typed,mode:selection.mode})
const saved=selection.save?typed.reduce((step,value)=>step.then(()=>call("profiles.add_element_value",[targetId,element.name,value,!!(selection.remember&&element.collect_choices)]).then((result)=>{if(result&&result.candidate_id)selection.newIds.push(result.candidate_id)})),Promise.resolve()):Promise.resolve()
return saved.then(()=>{
if(!selection.pin||selection.mode==="each")return null
const ids=(element.multi||!typed.length?selection.ids:[]).concat(selection.newIds)
const pins=element.multi?ids:ids.slice(0,1)
return pins.length?call("profiles.set_default",[targetId,element.name,pins]):null
}).catch((error)=>{throw Object.assign(error instanceof Error?error:new Error(String(error)),{lower})})
}),Promise.resolve())
}
function makeLive(view){
const profile=view.data.profile||{}
if(!view.makeLive||!profile.target_id||profile.live)return Promise.resolve()
return call("profiles.set_live",[profile.target_id]).then(()=>{if(typeof document!=="undefined"&&typeof CustomEvent!=="undefined")document.dispatchEvent(new CustomEvent("loya:live-target-changed"))}).catch((error)=>toast(error&&error.message?error.message:"Could not make the profile live","error"))
}
function recordLastUsed(view){
const targetId=(view.data.profile&&view.data.profile.target_id)||""
if(!targetId||view.opts.purpose!=="run")return Promise.resolve()
return (view.data.elements||[]).reduce((chain,element)=>chain.then(()=>{
const selection=view.selections[Model.lowerOf(element)]||{}
const known=new Set((element.candidates||[]).map((candidate)=>candidate.id))
const ids=view.askAgain?[]:(selection.ids||[]).filter((id)=>known.has(id)).concat(selection.newIds||[])
const skip=view.askAgain?!Model.lastUsedIds(element).length:!ids.length||Model.elementState(element)!=="choose"
if(skip)return null
return call("profiles.set_last_used",[targetId,element.name,Model.listMode(element,selection)?ids:ids.slice(0,1)]).catch(()=>null)
}),Promise.resolve())
}
function confirm(view){
const blocking=problemsOf(view).filter((problem)=>problem.blocking)
if(blocking.length){focusProblem(view,blocking[0]);return Promise.resolve(false)}
if(view.card.setBusy)view.card.setBusy(true)
return persist(view).then(()=>makeLive(view)).then(()=>{
view.settle(Model.buildResolution(view.data,view.selections,view.opts))
view.card.close("action")
recordLastUsed(view)
return true
}).catch((error)=>{
if(view.card.setBusy)view.card.setBusy(false)
setError(view,error.lower,error.message||"Could not save the value")
focusBlock(view,error.lower)
return false
})
}
function copy(view){
const text=Model.expand(view.texts[0]||"",Model.buildResolution(view.data,view.selections,view.opts)).map((item)=>item.text).join("\n")
if(typeof navigator!=="undefined"&&navigator.clipboard)navigator.clipboard.writeText(text).then(()=>toast("Copied command")).catch(()=>toast("Copy failed","error"))
}
function switchProfile(view,select){
const before=(view.data.profile&&view.data.profile.target_id)||""
const typed=Object.keys(view.selections).some((lower)=>view.selections[lower].typed.length)
const ask=typed&&typeof appConfirm==="function"?appConfirm("Switch the profile and drop the values you typed?",{okLabel:"Switch",cancelLabel:"Stay"}):Promise.resolve(true)
return ask.then((ok)=>{
if(!ok){select.value=before;return null}
if(view.card.setBusy)view.card.setBusy(true)
return load(view.texts,select.value).then((data)=>{
view.data=data
view.selections=Model.initialSelections(data,{mode:view.opts.mode,allowEach:view.allowEach,pin:view.pinAll,saved:rememberedSave})
view.search={};view.page={};view.reveal={};view.makeLive=false
render(view)
if(view.card.setTitle)view.card.setTitle(titleOf(view))
focusProblem(view,problemsOf(view).find((problem)=>problem.blocking))
}).catch((error)=>{select.value=before;toast(error&&error.message?error.message:"Could not load the profile","error")}).then(()=>{if(view.card.setBusy)view.card.setBusy(false)})
})
}
function addTyped(view,lower,input){
const element=elementAt(view,lower),checked=Model.validateValue(element.value_type,input.value)
if(checked.error){setError(view,lower,checked.error);return false}
setError(view,lower,"")
const selection=view.selections[lower]
if(!selection.typed.includes(checked.value))selection.typed.push(checked.value)
input.value=""
drawChips(view,lower)
refresh(view)
return true
}
function typeSingle(view,lower,input){
const element=elementAt(view,lower),selection=view.selections[lower]
if(!input.value.trim()){selection.typed=[];setError(view,lower,"");refresh(view);return}
const checked=Model.validateValue(element.value_type,input.value)
setError(view,lower,checked.error)
selection.typed=checked.error?[]:[checked.value]
if(!checked.error){selection.ids=[];blockOf(view,lower).querySelectorAll(".pf-val-options input").forEach((box)=>{box.checked=false;box.closest(".pf-val-option").classList.remove("is-selected")})}
refresh(view)
}
function setPinAll(view,on){
view.pinAll=on
const all=view.root.querySelector('[data-role="pinall"]')
if(all)all.checked=on
;(view.data.elements||[]).forEach((element)=>{if(Model.elementState(element)!=="choose")return;const one=Model.lowerOf(element);view.selections[one].pin=on;const box=blockOf(view,one).querySelector('[data-flag="pin"]');if(box)box.checked=on})
}
function setAskAgain(view,on){
view.askAgain=on
const box=view.root.querySelector('[data-role="askagain"]')
if(box)box.checked=on
}
function collapse(selection){
if(selection.typed.length){selection.typed=[selection.typed[0]];selection.ids=[]}
else selection.ids=selection.ids.slice(0,1)
}
function setMode(view,lower,mode){
const selection=view.selections[lower]
selection.mode=mode
if(mode!=="each"&&!elementAt(view,lower).multi)collapse(selection)
if(mode==="each")Object.keys(view.selections).forEach((other)=>{if(other===lower||view.selections[other].mode!=="each")return;view.selections[other].mode="join";if(!elementAt(view,other).multi)collapse(view.selections[other])})
render(view)
}
function onChange(view,event){
const target=event.target,block=target.closest(".pf-val-block"),lower=block&&block.dataset.element
if(target.dataset.role==="profile")return switchProfile(view,target)
if(target.dataset.role==="live"){view.makeLive=target.checked;return null}
if(target.dataset.role==="pinall"){setPinAll(view,target.checked);if(target.checked)setAskAgain(view,false);return null}
if(target.dataset.role==="askagain"){setAskAgain(view,target.checked);if(target.checked)setPinAll(view,false);return null}
if(target.dataset.role==="unsafeok"){view.unsafeConfirmed=target.checked?Model.unsafeSignature(view.data,view.selections):"";refresh(view);return null}
if(!lower)return null
const selection=view.selections[lower],element=elementAt(view,lower)
if(target.dataset.role==="each"){
setMode(view,lower,target.checked?"each":"join")
const box=blockOf(view,lower).querySelector('[data-role="each"]')
if(box)box.focus()
return null
}
if(target.dataset.flag){selection[target.dataset.flag]=target.checked;if(target.dataset.flag==="save")rememberedSave[lower]=target.checked;return null}
if(!target.closest(".pf-val-options"))return null
if(Model.listMode(element,selection))selection.ids=target.checked?selection.ids.concat([target.value]):selection.ids.filter((id)=>id!==target.value)
else{selection.ids=[target.value];selection.typed=[];const input=block.querySelector('[data-role="new"]');if(input)input.value="";setError(view,lower,"")}
block.querySelectorAll(".pf-val-options input").forEach((box)=>box.closest(".pf-val-option").classList.toggle("is-selected",box.checked))
;(view.data.elements||[]).forEach((other)=>{if(["port","ports"].includes(other.builtin_id||Model.lowerOf(other))&&Model.lowerOf(other)!==lower)drawOptions(view,Model.lowerOf(other))})
refresh(view)
return null
}
function onClick(view,event){
const button=event.target.closest("[data-act]")
if(!button||button.disabled)return
const block=button.closest(".pf-val-block"),lower=block&&block.dataset.element,act=button.dataset.act
if(act==="reveal")event.preventDefault()
if(act==="filled"){view.expanded=!view.expanded;button.setAttribute("aria-expanded",String(view.expanded));view.root.querySelector(".pf-val-filled-blocks").classList.toggle("hidden",!view.expanded);return}
if(act==="step"){const line=view.root.querySelector(`[data-step-line="${button.dataset.step}"]`);if(line&&line.scrollIntoView)line.scrollIntoView({block:"nearest"});return}
if(!lower)return
const selection=view.selections[lower],element=elementAt(view,lower)
if(act==="reveal"){view.reveal[button.dataset.id]=!view.reveal[button.dataset.id];drawOptions(view,lower);return}
if(act==="page"){view.page[lower]=(view.page[lower]||0)+Number(button.dataset.dir);drawOptions(view,lower);return}
if(act==="all"){rowsOf(view,element).rows.forEach((row)=>{if(!selection.ids.includes(row.candidate.id))selection.ids.push(row.candidate.id)});drawOptions(view,lower)}
if(act==="clear"){selection.ids=[];selection.typed=[];drawOptions(view,lower);drawChips(view,lower)}
if(act==="mode"){setMode(view,lower,button.dataset.mode);const again=blockOf(view,lower).querySelector(`[data-act="mode"][data-mode="${button.dataset.mode}"]`);if(again)again.focus();return}
if(act==="add")addTyped(view,lower,block.querySelector('[data-role="new"]'))
if(act==="unchip"){selection.typed.splice(Number(button.dataset.index),1);drawChips(view,lower)}
if(act==="leave"){selection.typed=[];block.querySelector('[data-role="new"]').value="";setError(view,lower,"");focusProblem(view,problemsOf(view).find((problem)=>problem.blocking))}
refresh(view)
}
function onInput(view,event){
const target=event.target,block=target.closest(".pf-val-block"),lower=block&&block.dataset.element
if(!lower)return
if(target.dataset.role==="search"){view.search[lower]=target.value;view.page[lower]=0;drawOptions(view,lower);return}
if(target.dataset.role==="new"&&!Model.listMode(elementAt(view,lower),view.selections[lower]))typeSingle(view,lower,target)
}
function onKey(view,event){
const target=event.target,block=target.closest(".pf-val-block"),lower=block&&block.dataset.element
const typing=TEXT_ROLES.includes(target.dataset&&target.dataset.role)
if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)){event.preventDefault();confirm(view);return}
if(event.key==="Enter"&&!event.shiftKey&&!event.altKey){
if(target.tagName==="BUTTON"||target.tagName==="SELECT")return
event.preventDefault()
if(typing&&target.dataset.role==="new"&&lower&&Model.listMode(elementAt(view,lower),view.selections[lower])&&target.value.trim()){addTyped(view,lower,target);return}
confirm(view)
return
}
if(!block||typing||event.ctrlKey||event.metaKey||event.altKey)return
const inputs=Array.from(block.querySelectorAll(".pf-val-options input"))
if(/^[1-9]$/.test(event.key)&&inputs[Number(event.key)-1]){event.preventDefault();const box=inputs[Number(event.key)-1];box.focus();if(!box.checked||Model.listMode(elementAt(view,lower),view.selections[lower]))box.click();return}
if(event.key==="/"){const search=block.querySelector('[data-role="search"]');if(search){event.preventDefault();search.focus()}return}
if(event.key==="n"||event.key==="N"){const input=block.querySelector('[data-role="new"]');if(input){event.preventDefault();input.focus()}return}
if((event.key==="ArrowDown"||event.key==="ArrowUp")&&target.type==="checkbox"){const at=inputs.indexOf(target)+(event.key==="ArrowDown"?1:-1);if(inputs[at]){event.preventDefault();inputs[at].focus()}}
}
function startSelector(view){
const blocking=problemsOf(view).find((problem)=>problem.blocking&&problem.lower)
const block=blocking?blockOf(view,blocking.lower):view.root.querySelector(".pf-val-block")
if(!Model.hasProfile(view.data)||!block)return ".pf-val-start"
const target=block.querySelector(".pf-val-options input:checked")||block.querySelector(".pf-val-options input")||block.querySelector('[data-role="new"]')
if(target)target.classList.add("pf-val-start")
return ".pf-val-start"
}
function openCard(texts,data,opts){
return new Promise((resolve)=>{
const view={texts,data,opts,search:{},page:{},reveal:{},expanded:false,makeLive:false,pinAll:opts.purpose==="defaults",askAgain:false,unsafeConfirmed:"",unsafeShown:null,allowEach:opts.allowEach!==false&&opts.mode!=="flow"&&opts.purpose!=="defaults",settled:false,card:null,status:null}
view.selections=Model.initialSelections(data,{mode:opts.mode,allowEach:view.allowEach,pin:view.pinAll,saved:rememberedSave})
view.settle=(result)=>{if(view.settled)return;view.settled=true;resolve(result)}
view.root=document.createElement("div")
view.root.className="pf-val-body"
render(view)
view.root.addEventListener("change",(event)=>onChange(view,event))
view.root.addEventListener("click",(event)=>onClick(view,event))
view.root.addEventListener("input",(event)=>onInput(view,event))
view.root.addEventListener("keydown",(event)=>onKey(view,event))
view.card=LoyaProfileCard.open({title:titleOf(view),icon:isChain(opts)?"chain":"command-line",subtitle:[opts.subtitle,opts.bindingLabel].filter(Boolean).join(" - "),size:isChain(opts)?"lg":"md",className:"pf-val"+(isChain(opts)?" pf-val-chain":""),body:view.root,actions:actionsOf(view),closeOnBackdrop:true,initialFocus:startSelector(view),
onAction:(id)=>{
if(id==="run")return confirm(view)
if(id==="copy")return copy(view)
const targetId=(view.data.profile&&view.data.profile.target_id)||""
view.settle(null)
view.card.close("action")
if(id==="fill"&&typeof profilesOpenForm==="function")profilesOpenForm(targetId,{focusElements:problemsOf(view).map((problem)=>problem.name).filter(Boolean)})
return null
},
onClose:()=>view.settle(null)})
view.status=document.createElement("p")
view.status.className="pf-val-status"
view.status.setAttribute("role","status")
const foot=view.card.foot||view.root
foot.insertBefore(view.status,foot.firstChild)
refresh(view)
if(!Model.hasProfile(view.data))setTimeout(()=>focusProfile(view),0)
})
}
return {resolveForRun,chooseDefaults,copyWithValues,secretHtml,secretsOf:Model.secretsOf,isUnsafeValue:Model.isUnsafeValue,unsafeNames:Model.unsafeNames,expand:Model.expand,expandSteps:Model.expandSteps,runItems:Model.runItems,hideSecrets:Model.hideSecrets,mask,stateOf,buildResolution:Model.buildResolution,defaultResolution:Model.defaultResolution,initialSelections:Model.initialSelections,validateValue:Model.validateValue,MASK:Model.MASK,EACH_LIMIT:Model.EACH_LIMIT,Model}
})(typeof LoyaValuePickerModel!=="undefined"?LoyaValuePickerModel:typeof require==="function"?require("./value-picker-model.js"):null)
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaValuePicker
