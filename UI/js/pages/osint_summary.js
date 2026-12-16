const ossState={view:null,targetId:"",suggestions:null,summary:null,loading:false,summaryLoading:false,failed:"",token:0,busy:false}
function ossAvailable(method){return typeof bridgeResolve!=="function"||!!bridgeResolve("osint."+method)}
function ossFresh(){return ossState.view===osvState.view&&ossState.targetId===osvState.targetId}
function ossReset(){
ossState.view=osvState.view
ossState.targetId=osvState.targetId
ossState.suggestions=null
ossState.summary=null
ossState.loading=false
ossState.summaryLoading=false
ossState.failed=""
ossState.token++
}
function ossRepaint(token){if(token===ossState.token&&osvState.detailRef)osvDetailRender()}
function ossLoadSuggestions(){
if(ossState.loading||ossState.suggestions||ossState.failed||!ossAvailable("suggestions")||!osvState.targetId)return
const token=ossState.token
ossState.loading=true
osvCall("suggestions",[{target_id:osvState.targetId}]).then((raw)=>{
if(token!==ossState.token)return
ossState.loading=false
ossState.suggestions=osmNormalizeSuggestions(raw)
ossRepaint(token)
}).catch((error)=>{
if(token!==ossState.token)return
ossState.loading=false
ossState.failed=oscErrorText(error,"The suggestions could not be loaded")
ossRepaint(token)
})
}
function ossLoadSummary(){
if(ossState.summaryLoading||ossState.summary||!ossAvailable("summary")||!osvState.targetId)return
const token=ossState.token
ossState.summaryLoading=true
osvCall("summary",[{target_id:osvState.targetId}]).then((raw)=>{
if(token!==ossState.token)return
ossState.summaryLoading=false
ossState.summary=osmNormalizeSummary(raw)
ossRepaint(token)
}).catch(()=>{
if(token!==ossState.token)return
ossState.summaryLoading=false
ossState.summary=osmNormalizeSummary({})
ossState.summary.failed=true
ossRepaint(token)
})
}
function ossEnsure(root){
if(!ossFresh())ossReset()
ossLoadSuggestions()
if(root)ossLoadSummary()
}
function ossBar(percent,label){
const value=osmPercent(percent)
const wrap=osvEl("div","oss-meter")
const bar=osvEl("progress","oss-bar is-"+osmTone(value),"",{max:"100",value:String(Math.max(0,value)),"aria-label":label||"Completeness"})
wrap.appendChild(bar)
wrap.appendChild(osvEl("span","oss-meter-value",value<0?"":value+"%"))
return wrap
}
function ossCompleteness(entity){
const text=osmCompletenessText(entity)
if(!text)return null
const section=osvDetailSection("Completeness")
section.classList.add("oss-section")
if(entity.to_sort===true){
const note=osvEl("p","oss-note is-sort")
note.appendChild(osvIcon("osint-review"))
note.appendChild(osvEl("span","",text))
section.appendChild(note)
return section
}
section.appendChild(ossBar(entity.completeness,"Completeness of this entity"))
section.appendChild(osvEl("p","oss-note",text))
const missing=(entity.missing||[]).slice(0,12)
if(missing.length){
const list=osvEl("ul","oss-missing","",{"aria-label":"Missing key fields"})
missing.forEach((label)=>list.appendChild(osvEl("li","oss-missing-item",label)))
section.appendChild(list)
}
return section
}
function ossDecide(item,action){
if(ossState.busy)return
ossState.busy=true
osvDetailRender()
osvCall("suggestion_decide",[{id:item.id,action,target_id:osvState.targetId}]).then((answer)=>{
ossState.busy=false
const toast=osmDecisionToast(answer,item)
osvToast(toast.text,toast.kind)
const next=answer&&answer.entity&&typeof answer.entity==="object"?oscText(answer.entity.ref):""
ossState.view=null
return osvReload(action==="accept").then(()=>{if(next&&osvState.byRef.has(next)&&osvState.detailRef!==next)osvDetailOpen(next,false)})
}).catch((error)=>{
ossState.busy=false
ossState.view=null
osvFail(error,action==="accept"?"The suggestion could not be applied":"The suggestion could not be dismissed")
osvDetailRender()
})
}
function ossSetApplySure(checked){
if(ossState.busy)return
ossState.busy=true
osvCall("settings_save",[{apply_sure_suggestions:checked===true}]).then((answer)=>{
ossState.busy=false
const on=!!(answer&&answer.settings&&answer.settings.apply_sure_suggestions===true)
if(ossState.suggestions)ossState.suggestions.applySure=on
if(ossState.summary)ossState.summary.applySure=on
osvToast(on?"Sure suggestions for new notes are applied on their own from now on":"Suggestions wait for your decision again","info")
osvDetailRender()
}).catch((error)=>{
ossState.busy=false
osvFail(error,"The setting could not be saved")
osvDetailRender()
})
}
function ossSuggestionRow(item,reason,root){
const row=osvEl("li","oss-suggestion is-"+item.kind)
const body=osvEl("div","oss-suggestion-body")
const kind=osmKind(item.kind)
const mark=osvEl("span","oss-suggestion-kind")
mark.appendChild(osvIcon(kind.icon))
mark.appendChild(osvEl("span","",kind.label))
body.appendChild(mark)
body.appendChild(osvEl("p","oss-suggestion-text",osmSuggestionText(item,osvState.reveal)))
if(root&&osvState.byRef.has(item.ref)){const chips=osvEl("div","oss-suggestion-about");chips.appendChild(osvEntityChip(item.ref));body.appendChild(chips)}
row.appendChild(body)
const actions=osvEl("div","oss-suggestion-actions")
const blocked=reason||(ossState.busy?"Working...":"")
const accept=osvButton("pf-button pf-button-primary oss-accept",osmAcceptLabel(item),"check",{"data-keep":"oss-accept-"+item.id,disabled:blocked?true:false,title:blocked||"Apply this suggestion. It goes through the same checks as any other change."})
accept.addEventListener("click",()=>ossDecide(item,"accept"))
const dismiss=osvButton("pf-button oss-dismiss","Dismiss","close",{"data-keep":"oss-dismiss-"+item.id,disabled:ossState.busy?true:false,title:"Dismiss. This suggestion will not come back."})
dismiss.addEventListener("click",()=>ossDecide(item,"dismiss"))
actions.appendChild(accept)
actions.appendChild(dismiss)
row.appendChild(actions)
return row
}
function ossSuggestions(ref,entity,reason){
const root=entity.root===true
const loaded=ossState.suggestions
const items=loaded?osmSuggestionsFor(loaded.items,ref,root):[]
if(!root&&!items.length)return null
const section=osvDetailSection("Suggestions",loaded?items.length:null)
section.classList.add("oss-section")
if(ossState.failed)section.appendChild(osvEl("p","osv-detail-empty",ossState.failed))
else if(!loaded)section.appendChild(osvEl("div","pf-skeleton osv-skeleton-row"))
else if(!items.length)section.appendChild(osvEl("p","osv-detail-empty","Nothing to suggest right now. Notes and unchecked results that look like a known type show up here."))
else{
const list=osvEl("ul","oss-suggestions")
items.slice(0,root?20:8).forEach((item)=>list.appendChild(ossSuggestionRow(item,reason,root)))
section.appendChild(list)
if(items.length>(root?20:8))section.appendChild(osvEl("p","osv-field-more","and "+(items.length-(root?20:8))+" more"))
}
if(root&&loaded){
const label=osvEl("label","pf-switch oss-apply","",{title:"When on, a new note that is surely an address, a domain, an email or another known type becomes that type at once. It still goes through the review rules."})
const input=osvEl("input","","",{type:"checkbox","data-keep":"oss-apply",disabled:reason||ossState.busy?true:false})
input.checked=loaded.applySure
input.addEventListener("change",()=>ossSetApplySure(input.checked))
label.appendChild(input)
label.appendChild(osvEl("span","pf-switch-track","",{"aria-hidden":"true"}))
label.appendChild(osvEl("span","","Apply sure suggestions on new notes"))
section.appendChild(label)
}
return section
}
function ossSummary(){
const section=osvDetailSection("OSINT summary")
section.classList.add("oss-section")
const summary=ossState.summary
if(!summary){section.appendChild(osvEl("div","pf-skeleton osv-skeleton-row"));return section}
if(summary.failed){section.appendChild(osvEl("p","osv-detail-empty","The summary could not be loaded."));return section}
if(!summary.total){section.appendChild(osvEl("p","osv-detail-empty","Nothing collected yet. Add a node in the graph or run a tool to start."));return section}
section.appendChild(ossBar(summary.overall,"Overall completeness"))
section.appendChild(osvEl("p","oss-note",osmPercent(summary.overall)+"% of the key fields are filled across "+oscPlural(summary.total,"item")))
const waiting=osmWaiting(summary)
if(waiting.length){
const list=osvEl("ul","oss-waiting","",{"aria-label":"Waiting for you"})
waiting.forEach((text)=>list.appendChild(osvEl("li","oss-waiting-item",text)))
section.appendChild(list)
}
const table=osvEl("table","oss-counts")
const head=osvEl("tr","")
;["Type","Count","Complete"].forEach((text)=>head.appendChild(osvEl("th","",text,{scope:"col"})))
const top=osvEl("thead","")
top.appendChild(head)
table.appendChild(top)
const body=osvEl("tbody","")
summary.rows.forEach((row)=>{
const line=osvEl("tr","")
line.appendChild(osvEl("th","oss-count-type",osmTypeLabel(row.type,true),{scope:"row"}))
line.appendChild(osvEl("td","oss-count-number",String(row.count)))
const cell=osvEl("td","oss-count-bar")
if(row.completeness>=0)cell.appendChild(ossBar(row.completeness,"Completeness of "+osmTypeLabel(row.type,true).toLowerCase()))
else cell.appendChild(osvEl("span","oss-count-none",row.type==="text"?"to sort":""))
line.appendChild(cell)
body.appendChild(line)
})
table.appendChild(body)
section.appendChild(table)
if(summary.missing.length){
section.appendChild(osvEl("div","oss-subtitle","Most often missing"))
const list=osvEl("ul","oss-missing")
summary.missing.forEach((row)=>list.appendChild(osvEl("li","oss-missing-item",row.label+" ("+osmTypeLabel(row.type,row.count!==1).toLowerCase()+": "+row.count+")")))
section.appendChild(list)
}
const least=summary.least.filter((row)=>osvState.byRef.has(row.ref))
if(least.length){
section.appendChild(osvEl("div","oss-subtitle","Least complete"))
least.forEach((row)=>{
const line=osvEl("div","oss-least-row")
line.appendChild(osvEntityChip(row.ref))
line.appendChild(osvEl("span","oss-least-value is-"+osmTone(row.completeness),row.completeness+"%",{title:"Missing: "+row.missing.join(", ")}))
section.appendChild(line)
})
}
return section
}
function ossDetailSections(side,ref,entity,reason){
if(!side||!entity||entity.extra)return
ossEnsure(entity.root===true)
const parts=[ossSuggestions(ref,entity,reason),entity.root===true?ossSummary():ossCompleteness(entity)]
parts.forEach((part)=>{if(part)side.appendChild(part)})
}
