const LoyaScopeEditor=(()=>{
const MODES=[["include","Include"],["exclude","Exclude"]]
const TYPES=[["auto","Auto"],["ip","IP"],["cidr","CIDR"],["range","Range"],["domain","Domain"],["url","URL"],["host","Host"],["email","Email"],["username","Username"]]
const ENFORCEMENTS=[["","Default"],["off","Off"],["warn","Warn and ask"],["block","Block"]]
const GLOBAL_ENFORCEMENTS=[["off","Off"],["warn","Warn and ask"],["block","Block"]]
const DAY_TEXT="mon,tue,wed,thu,fri,sat,sun"
const OVERRIDES_SHOWN=10
const PATH_LABELS={terminal:"Terminal",typed:"Typed line",picker:"Value picker",chain:"Action Chain",batch:"Run against targets",diagram:"Diagram",tools:"Tools",mini:"Mini window",mcp:"AI request",schedule:"Schedule",run:"Run"}
function esc(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function available(name){
if(typeof bridgeCall!=="function")return false
if(typeof bridgeResolve!=="function")return true
try{return !!bridgeResolve(name)}catch(_){return true}
}
function options(list,selected){return list.map((item)=>'<option value="'+esc(item[0])+'"'+(item[0]===selected?" selected":"")+">"+esc(item[1])+"</option>").join("")}
function blankRule(){return {mode:"include",type:"auto",value:"",note:""}}
function blankWindow(){return {days:["mon","tue","wed","thu","fri"],start_time:"09:00",end_time:"18:00",tz:"local",valid_from:"",valid_to:"",note:""}}
function daysText(days){
if(typeof days==="string")return days
const list=Array.isArray(days)?days:[]
return list.length===7?"daily":list.join(",")
}
function readDays(text){const value=String(text||"").trim().toLowerCase();return value||DAY_TEXT}
function ruleRowHtml(rule,index,readOnly){
const off=readOnly?" disabled":""
return '<tr class="se-rule" data-index="'+index+'"><td><select class="se-select" data-field="mode" aria-label="Include or exclude"'+off+">"+options(MODES,rule.mode)+'</select></td><td><select class="se-select" data-field="type" aria-label="Rule type"'+off+">"+options(TYPES,rule.type||"auto")+'</select></td><td><input class="se-input se-value" data-field="value" value="'+esc(rule.value)+'" placeholder="203.0.113.0/24" aria-label="Value" spellcheck="false"'+off+'></td><td><input class="se-input" data-field="note" value="'+esc(rule.note)+'" placeholder="Note" aria-label="Note"'+off+"></td><td>"+(readOnly?"":'<button type="button" class="se-icon-btn" data-act="remove-rule" title="Remove rule" aria-label="Remove rule"><i class="icon icon-close"></i></button>')+"</td></tr>"
}
function windowRowHtml(window,index,readOnly){
const off=readOnly?" disabled":""
return '<tr class="se-window" data-index="'+index+'"><td><input class="se-input se-days" data-field="days" value="'+esc(daysText(window.days))+'" placeholder="mon-fri" aria-label="Days"'+off+'></td><td><input type="time" class="se-input se-time" data-field="start_time" value="'+esc(window.start_time)+'" aria-label="Start"'+off+'></td><td><input type="time" class="se-input se-time" data-field="end_time" value="'+esc(window.end_time)+'" aria-label="End"'+off+'></td><td><input class="se-input se-tz" data-field="tz" value="'+esc(window.tz||"local")+'" placeholder="local or +02:00" aria-label="Time zone"'+off+'></td><td><input type="date" class="se-input se-date" data-field="valid_from" value="'+esc(window.valid_from)+'" aria-label="Valid from"'+off+'></td><td><input type="date" class="se-input se-date" data-field="valid_to" value="'+esc(window.valid_to)+'" aria-label="Valid to"'+off+"></td><td>"+(readOnly?"":'<button type="button" class="se-icon-btn" data-act="remove-window" title="Remove window" aria-label="Remove window"><i class="icon icon-close"></i></button>')+"</td></tr>"
}
function sourcesText(effective){
const sources=((effective&&effective.sources)||[]).filter((source)=>source.kind==="profile").map((source)=>source.name)
const dates=((effective&&effective.dates)||[]).map((date)=>date.label+" "+(date.start||"...")+" to "+(date.end||"..."))
const parts=[]
if(sources.length)parts.push("Also from linked profiles: "+sources.join(", ")+".")
if(dates.length)parts.push("Dates: "+dates.join("; ")+".")
if(!parts.length)parts.push("No linked profile has a scope section yet.")
return parts.join(" ")
}
function overridesHtml(rows){
if(!rows||!rows.length)return '<p class="se-muted">No run went out of scope yet.</p>'
return '<ul class="se-overrides">'+rows.slice(0,OVERRIDES_SHOWN).map((row)=>'<li class="se-override"><span class="se-override-when">'+esc(String(row.ts||"").replace("T"," ").slice(0,16))+'</span><span class="se-override-path">'+esc(PATH_LABELS[row.path]||row.path)+'</span><span class="se-override-hosts">'+esc((row.hosts||[]).slice(0,4).join(", ")+((row.hosts||[]).length>4?" and more":"")||"outside the test window")+"</span>"+(row.reason?'<span class="se-override-reason">'+esc(row.reason)+"</span>":"")+"</li>").join("")+"</ul>"
}
function editorHtml(view){
const readOnly=view.readOnly
const data=view.data
const enforcement=(data.settings&&data.settings.enforcement)||""
const fallback=(data.defaults&&data.defaults.enforcement)||"warn"
const rules=view.rules.map((rule,index)=>ruleRowHtml(rule,index,readOnly)).join("")
const windows=view.windows.map((window,index)=>windowRowHtml(window,index,readOnly)).join("")
const warnings=(view.warnings||[]).length?'<ul class="se-warnings" role="alert">'+view.warnings.map((text)=>"<li>"+esc(text)+"</li>").join("")+"</ul>":""
return '<div class="se-root">'+(readOnly?'<p class="se-muted">This project is archived. Restore it to change its scope.</p>':"")
+'<section class="se-section"><div class="se-head"><h3 class="se-title">Enforcement</h3></div><label class="se-row"><span class="se-label">When a run is out of scope or outside the test window</span><select class="se-select" data-role="enforcement"'+(readOnly?" disabled":"")+">"+options(ENFORCEMENTS.map((item)=>item[0]===""?["","Default ("+(GLOBAL_ENFORCEMENTS.find((entry)=>entry[0]===fallback)||["","Warn"])[1].toLowerCase()+")"]:item),enforcement)+'</select></label><p class="se-muted">'+esc(sourcesText(data.effective))+"</p></section>"
+'<section class="se-section"><div class="se-head"><h3 class="se-title">Rules</h3>'+(readOnly?"":'<button type="button" class="se-btn" data-act="add-rule"><i class="icon icon-add"></i><span>Add rule</span></button>')+'</div>'+(rules?'<div class="se-table-wrap"><table class="se-table"><thead><tr><th>Mode</th><th>Type</th><th>Value</th><th>Note</th><th></th></tr></thead><tbody>'+rules+"</tbody></table></div>":'<p class="se-muted">No project rules. Exclusions win over inclusions; with no inclusion at all, every host that is not excluded is in scope.</p>')+"</section>"
+'<section class="se-section"><div class="se-head"><h3 class="se-title">Test windows</h3>'+(readOnly?"":'<button type="button" class="se-btn" data-act="add-window"><i class="icon icon-add"></i><span>Add window</span></button>')+'</div>'+(windows?'<div class="se-table-wrap"><table class="se-table"><thead><tr><th>Days</th><th>From</th><th>To</th><th>Time zone</th><th>Valid from</th><th>Valid to</th><th></th></tr></thead><tbody>'+windows+"</tbody></table></div>":'<p class="se-muted">No test window: runs are allowed at any time inside the project dates.</p>')+'<p class="se-muted">Time zones are local time or a fixed offset like +02:00.</p></section>'
+warnings
+(readOnly?"":'<div class="se-actions"><span class="se-status" data-role="status" role="status"></span><button type="button" class="se-btn se-primary" data-act="save">Save scope</button></div>')
+'<section class="se-section"><div class="se-head"><h3 class="se-title">Test a command</h3></div><div class="se-test"><input class="se-input se-test-input" data-role="test" placeholder="nmap -sV 203.0.113.10" aria-label="Command to test" spellcheck="false"><button type="button" class="se-btn" data-act="test">Check</button></div><div class="se-test-result" data-role="test-result"></div></section>'
+'<section class="se-section"><div class="se-head"><h3 class="se-title">Runs out of scope</h3></div>'+overridesHtml(data.overrides)+"</section></div>"
}
function testHtml(evaluation){
if(typeof ScopeGuard==="undefined"||!evaluation)return '<p class="se-muted">The check is not available.</p>'
const items=(evaluation.items||[])
const preview=ScopeGuard.previewHtml(evaluation)||ScopeGuard.noScopeHtml(evaluation)||'<p class="se-muted">No host found in the command.</p>'
const list=items.length?'<ul class="sg-hosts">'+items.map((item)=>'<li class="sg-host"><code>'+esc(item.host)+'</code><span class="sg-verdict sg-verdict-'+esc(item.verdict)+'">'+esc(item.verdict==="in"?"in scope":item.verdict.replace("_"," "))+"</span>"+(item.rule_label?'<span class="sg-rule">'+esc(item.rule_label)+"</span>":"")+"</li>").join("")+"</ul>":""
const message=evaluation.window&&evaluation.window.ok===false?'<div class="sg-window">'+esc(evaluation.window.message)+"</div>":""
return preview+list+message
}
function collect(view){
view.rules=Array.from(view.root.querySelectorAll(".se-rule")).map((row)=>({mode:row.querySelector('[data-field="mode"]').value,type:row.querySelector('[data-field="type"]').value,value:row.querySelector('[data-field="value"]').value.trim(),note:row.querySelector('[data-field="note"]').value.trim()}))
const before=view.windows
view.windows=Array.from(view.root.querySelectorAll(".se-window")).map((row)=>({days:readDays(row.querySelector('[data-field="days"]').value),start_time:row.querySelector('[data-field="start_time"]').value,end_time:row.querySelector('[data-field="end_time"]').value,tz:row.querySelector('[data-field="tz"]').value.trim()||"local",valid_from:row.querySelector('[data-field="valid_from"]').value,valid_to:row.querySelector('[data-field="valid_to"]').value,note:(before[Number(row.dataset.index)]||{}).note||""}))
const select=view.root.querySelector('[data-role="enforcement"]')
view.enforcement=select?select.value:""
}
function payloadOf(view){return {rules:view.rules.filter((rule)=>rule.value),windows:view.windows,settings:{enforcement:view.enforcement}}}
function render(view){
view.root.innerHTML=editorHtml(view)
if(typeof uiSelectEnhanceIn==="function")uiSelectEnhanceIn(view.root)
}
function setStatus(view,text){const status=view.root.querySelector('[data-role="status"]');if(status)status.textContent=text||""}
function load(view){
return bridgeCall("scope.get",["project",view.project.uid]).then((data)=>{
if(view.closed)return
view.data=data||{}
view.rules=(view.data.rules||[]).map((rule)=>({mode:rule.mode,type:rule.type,value:rule.value,note:rule.note||""}))
view.windows=(view.data.windows||[]).map((window)=>Object.assign(blankWindow(),window))
view.warnings=(view.data.warnings||[]).concat(((view.data.effective&&view.data.effective.warnings)||[]))
render(view)
}).catch((error)=>{if(!view.closed)view.root.innerHTML='<p class="se-muted">'+esc(error&&error.message?error.message:"Could not load the scope.")+"</p>"})
}
function save(view){
collect(view)
setStatus(view,"Saving...")
return bridgeCall("scope.save",["project",view.project.uid,payloadOf(view),view.data.revision||""]).then((saved)=>{
if(typeof ScopeGuard!=="undefined")ScopeGuard.forgetDefaults()
return load(view).then(()=>{setStatus(view,"Saved");const warnings=(saved&&saved.warnings)||[];if(warnings.length)toast(warnings[0])})
}).catch((error)=>{
const message=String(error&&error.message?error.message:"Could not save the scope")
if(message.startsWith("conflict:")){toast(message.slice(9).trim(),"error");return load(view)}
setStatus(view,"")
toast(message,"error")
})
}
function testCommand(view){
const input=view.root.querySelector('[data-role="test"]')
const out=view.root.querySelector('[data-role="test-result"]')
const command=input?input.value.trim():""
if(!out)return Promise.resolve(null)
if(!command){out.innerHTML='<p class="se-muted">Type a command first.</p>';return Promise.resolve(null)}
const check=typeof ScopeGuard!=="undefined"?ScopeGuard.check([command],{project_uid:view.project.uid,path:"run"}):Promise.resolve(null)
return check.then((evaluation)=>{if(!view.closed)out.innerHTML=testHtml(evaluation);return evaluation})
}
function onClick(view,event){
const button=event.target.closest&&event.target.closest("[data-act]")
if(!button||!view.root.contains(button))return
const act=button.dataset.act
if(act==="test"){testCommand(view);return}
if(view.readOnly)return
collect(view)
if(act==="add-rule"){view.rules.push(blankRule());render(view);const inputs=view.root.querySelectorAll(".se-value");if(inputs.length)inputs[inputs.length-1].focus();return}
if(act==="add-window"){view.windows.push(blankWindow());render(view);return}
const row=button.closest("[data-index]")
const index=row?Number(row.dataset.index):-1
if(act==="remove-rule"&&index>=0){view.rules.splice(index,1);render(view);return}
if(act==="remove-window"&&index>=0){view.windows.splice(index,1);render(view);return}
if(act==="save")save(view)
}
function onKey(view,event){
if(event.key==="Enter"&&event.target&&event.target.dataset&&event.target.dataset.role==="test"){event.preventDefault();testCommand(view)}
}
function mountProject(container,project){
if(!container||!project||!project.uid)return null
const root=document.createElement("div")
root.className="se-host"
container.appendChild(root)
const view={root,project,data:{},rules:[],windows:[],warnings:[],readOnly:!!project.archived,closed:false}
root.innerHTML='<p class="se-muted">Loading the scope...</p>'
root.addEventListener("click",(event)=>onClick(view,event))
root.addEventListener("keydown",(event)=>onKey(view,event))
if(!available("scope.get")){root.innerHTML='<p class="se-muted">Scope checks are not available in this build.</p>';return ()=>{view.closed=true;root.remove()}}
load(view)
return ()=>{view.closed=true;root.remove()}
}
function settingsHtml(defaults){
const enforcement=(defaults&&defaults.enforcement)||"warn"
return '<div class="se-settings"><p class="se-muted">Runs are checked against the scope of their project, or of their profile when there is no project. A project can choose its own enforcement.</p><label class="se-row"><span class="se-label">Default enforcement</span><select class="se-select" data-role="global-enforcement">'+options(GLOBAL_ENFORCEMENTS,enforcement)+'</select></label><label class="se-check"><input type="checkbox" data-role="check-typed"'+(defaults&&defaults.check_typed?" checked":"")+'><span>Check typed commands in every tab (tabs bound to a project are always checked; full terminal mode is never checked)</span></label></div>'
}
function mountSettings(container){
if(!container)return null
const root=document.createElement("div")
root.className="se-host"
container.appendChild(root)
let closed=false
if(!available("scope.defaults")){root.innerHTML='<p class="se-muted">Scope checks are not available in this build.</p>';return ()=>{closed=true;root.remove()}}
const draw=(defaults)=>{if(closed)return;root.innerHTML=settingsHtml(defaults);if(typeof uiSelectEnhanceIn==="function")uiSelectEnhanceIn(root)}
bridgeCall("scope.defaults",[]).then(draw).catch(()=>draw({enforcement:"warn",check_typed:false}))
root.addEventListener("change",(event)=>{
const target=event.target
if(!target||!target.dataset)return
const patch=target.dataset.role==="global-enforcement"?{enforcement:target.value}:target.dataset.role==="check-typed"?{check_typed:!!target.checked}:null
if(!patch)return
bridgeCall("scope.set_defaults",[patch]).then((saved)=>{if(typeof ScopeGuard!=="undefined")ScopeGuard.forgetDefaults();draw(saved);toast("Scope checks saved")}).catch((error)=>toast(error&&error.message?error.message:"Could not save","error"))
})
return ()=>{closed=true;root.remove()}
}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions)return false
LoyaExtensions.register("projects.tabs",{id:"scope",label:"Scope",icon:"scope",order:40,mount:mountProject})
LoyaExtensions.register("settings.cards",{id:"scope-checks",section:"extensions",title:"Scope checks",order:15,mount:mountSettings})
return true
}
register()
return {register,mountProject,mountSettings,editorHtml,testHtml,settingsHtml,sourcesText,overridesHtml,payloadOf,readDays,daysText}
})()
if(typeof window!=="undefined")window.LoyaScopeEditor=LoyaScopeEditor
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaScopeEditor}
