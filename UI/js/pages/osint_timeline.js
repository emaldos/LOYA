const otv={host:null,context:null,dom:null,items:[],truncated:false,filters:otcEmptyFilters(),facets:{sources:[],types:[]},facetsOpen:false,shown:OTC_PAGE,open:new Set(),details:new Map(),viewRef:null,targetId:"",reveal:false,loading:false,loaded:false,error:"",token:0,timer:0,undoing:false}
function otvMount(host,context){
otvUnmount()
otv.host=host
otv.context=context
otv.items=[];otv.truncated=false;otv.filters=otcEmptyFilters();otv.facets={sources:[],types:[]};otv.facetsOpen=false;otv.shown=OTC_PAGE;otv.open=new Set();otv.details=new Map();otv.viewRef=null;otv.targetId="";otv.loaded=false;otv.error=""
const root=osvEl("div","otl")
const dom={root,bar:osvEl("div","otl-bar","",{role:"toolbar","aria-label":"Timeline filters"}),facets:osvEl("div","otl-facets is-hidden"),body:osvEl("div","otl-body","",{tabindex:"-1"}),live:osvEl("div","osv-sr","",{"aria-live":"polite"})}
root.append(dom.bar,dom.facets,dom.body,dom.live)
otv.dom=dom
host.appendChild(root)
dom.body.addEventListener("keydown",otvKeydown)
dom.body.addEventListener("click",otvClick)
}
function otvUnmount(){
if(!otv.dom)return
if(otv.timer)clearTimeout(otv.timer)
otv.timer=0
otv.token++
if(otv.dom.root.parentNode)otv.dom.root.parentNode.removeChild(otv.dom.root)
otv.dom=null;otv.host=null;otv.context=null;otv.viewRef=null;otv.items=[]
}
function otvRefresh(host,context){
if(!otv.dom||otv.host!==host)otvMount(host,context)
otv.context=context
const targetId=String(context.targetId)
if(targetId!==otv.targetId){otv.targetId=targetId;otv.filters=otcEmptyFilters();otv.facets={sources:[],types:[]};otv.open=new Set();otv.details=new Map();otv.items=[];otv.loaded=false;otv.shown=OTC_PAGE}
if(context.view!==otv.viewRef){otv.viewRef=context.view;otv.reveal=context.reveal===true;otv.details=new Map();otvLoad();return}
if(otv.reveal!==(context.reveal===true)){otv.reveal=context.reveal===true;otvRender()}
}
function otvByRef(){
const map=new Map()
const view=otv.context&&otv.context.view
if(view)view.entities.forEach((entity)=>map.set(entity.ref,entity))
return map
}
function otvLoad(){
const context=otv.context
if(!context||!otv.dom)return Promise.resolve(false)
const token=++otv.token
const query=otcQuery(otv.filters,Date.now())
otv.loading=true
otv.error=""
otvRender()
return context.call("timeline",[context.targetId,query.since,query.until,query.types,query.sources]).then((raw)=>{
if(token!==otv.token||!otv.dom)return false
const answer=otcNormalize(raw)
otv.loading=false
otv.loaded=true
otv.items=answer.items
otv.truncated=answer.truncated
const facets=otcFacets(answer.items)
const merge=(known,fresh,exact)=>{const map=new Map(exact?[]:known.map((entry)=>[entry.id,Object.assign({},entry,{count:0})]));fresh.forEach((entry)=>map.set(entry.id,entry));return Array.from(map.values())}
const unfiltered=!query.since&&!query.until&&!query.types.length&&!query.sources.length
otv.facets={sources:merge(otv.facets.sources,facets.sources,unfiltered),types:merge(otv.facets.types,facets.types,unfiltered)}
otvRender()
return true
}).catch((error)=>{
if(token!==otv.token||!otv.dom)return false
otv.loading=false
otv.error=oscErrorText(error,"The timeline could not be loaded")
otvRender()
return false
})
}
function otvSetFilters(patch,focusSelector){
otv.filters=otcNormalizeFilters(Object.assign({},otv.filters,patch))
otv.shown=OTC_PAGE
otvRenderBar()
if(focusSelector){const again=otv.dom.root.querySelector(focusSelector);if(again)again.focus()}
if(otv.timer)clearTimeout(otv.timer)
otv.timer=setTimeout(()=>{otv.timer=0;otvLoad()},180)
otvRenderBody()
}
function otvFocusKey(){
const active=document.activeElement
if(!active||!otv.dom||!(otv.dom.bar.contains(active)||otv.dom.facets.contains(active)))return ""
const names=["kind","range","date","facet"]
for(let index=0;index<names.length;index++){const value=active.dataset[names[index]];if(value!==undefined)return "[data-"+names[index]+'="'+value.replace(/[^a-z0-9_:-]/gi,"")+'"]'}
return active.classList.contains("otl-more")?".otl-more":active.classList.contains("otl-refresh")?".otl-refresh":""
}
function otvRender(){
if(!otv.dom)return
const key=otvFocusKey()
otvRenderBar()
otvRenderBody()
if(key){const again=otv.dom.root.querySelector(key);if(again)again.focus()}
}
function otvRenderBar(){
const dom=otv.dom,filters=otv.filters
osvClear(dom.bar)
const kinds=osvEl("div","otl-segment","",{role:"radiogroup","aria-label":"Show"})
OTC_KINDS.forEach((kind)=>{
const on=filters.kind===kind.id
const button=osvButton("otl-segment-item"+(on?" is-on":""),kind.label,"",{role:"radio","aria-checked":String(on),"data-kind":kind.id,tabindex:on?"0":"-1"})
button.addEventListener("click",()=>otvSetFilters({kind:kind.id},'[data-kind="'+kind.id+'"]'))
kinds.appendChild(button)
})
kinds.addEventListener("keydown",(event)=>{
if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft")return
event.preventDefault()
const position=OTC_KINDS.findIndex((kind)=>kind.id===filters.kind)
const next=OTC_KINDS[(position+(event.key==="ArrowRight"?1:-1)+OTC_KINDS.length)%OTC_KINDS.length]
otvSetFilters({kind:next.id},'[data-kind="'+next.id+'"]')
})
dom.bar.appendChild(kinds)
const ranges=osvEl("div","otl-ranges","",{role:"group","aria-label":"Date range"})
OTC_RANGES.forEach((range)=>{
const on=filters.range===range.id
const chip=osvButton("pf-chip"+(on?" is-on":""),range.label,"",{"aria-pressed":String(on),"data-range":range.id})
chip.addEventListener("click",()=>otvSetFilters({range:range.id},'[data-range="'+range.id+'"]'))
ranges.appendChild(chip)
})
if(filters.range==="custom"){
const date=(name,label)=>{
const input=osvEl("input","pf-input otl-date","",{type:"date","aria-label":label,title:label,"data-date":name,max:"9999-12-31"})
input.value=filters[name]
input.addEventListener("change",()=>otvSetFilters({[name]:input.value},'[data-date="'+name+'"]'))
return input
}
ranges.append(date("since","From this day"),osvEl("span","otl-date-dash","to"),date("until","Up to this day"))
}
dom.bar.appendChild(ranges)
const picked=filters.types.length+filters.sources.length
const more=osvButton("pf-chip otl-more"+(otv.facetsOpen||picked?" is-on":""),picked?"Types and sources ("+picked+")":"Types and sources","osint-filter",{"aria-expanded":String(otv.facetsOpen)})
more.addEventListener("click",()=>{otv.facetsOpen=!otv.facetsOpen;otvRenderBar();const again=otv.dom.bar.querySelector(".otl-more");if(again)again.focus()})
dom.bar.appendChild(more)
if(otcActiveCount(filters)){
const clear=osvButton("pf-button otl-clear","Clear filters","close")
clear.addEventListener("click",()=>{otv.filters=otcEmptyFilters();otv.shown=OTC_PAGE;otvRender();otvLoad()})
dom.bar.appendChild(clear)
}
dom.bar.appendChild(osvEl("span","osv-spacer"))
dom.result=osvEl("span","otl-result","",{role:"status"})
dom.bar.appendChild(dom.result)
const refresh=osvButton("pf-button otl-refresh","","refresh",{"aria-label":"Reload the timeline",title:"Reload the timeline"})
refresh.addEventListener("click",()=>otvLoad())
dom.bar.appendChild(refresh)
osvClear(dom.facets)
dom.facets.classList.toggle("is-hidden",!otv.facetsOpen)
if(!otv.facetsOpen)return
const row=(title,entries,key,empty)=>{
const box=osvEl("div","otl-facet","",{role:"group","aria-label":title})
box.appendChild(osvEl("span","otl-facet-title",title))
if(!entries.length)box.appendChild(osvEl("span","otl-facet-empty",empty))
entries.forEach((entry)=>{
const on=filters[key].indexOf(entry.id)>=0
const chip=osvButton("pf-chip"+(on?" is-on":""),entry.label,key==="types"?"osint-"+oscType(entry.id).icon:"",{"aria-pressed":String(on),"data-facet":key+":"+entry.id})
if(entry.count)chip.appendChild(osvEl("span","otl-facet-count",String(entry.count)))
chip.addEventListener("click",()=>otvSetFilters({[key]:otcToggle(filters[key],entry.id)},'[data-facet="'+key+":"+entry.id+'"]'))
box.appendChild(chip)
})
return box
}
dom.facets.appendChild(row("Types",otv.facets.types,"types","No recorded changes yet"))
dom.facets.appendChild(row("Sources",otv.facets.sources,"sources","No sources yet"))
if(filters.types.length)dom.facets.appendChild(osvEl("p","otl-facet-note","A type filter keeps the changes of that type and the imports that touched it."))
}
function otvVisible(){return otcFilter(otv.items,otv.filters,Date.now())}
function otvRenderBody(){
const dom=otv.dom
const body=dom.body
const keepScroll=body.scrollTop
osvClear(body)
if(otv.error){body.appendChild(osvEmpty("warning","The timeline could not be loaded",otv.error,[{label:"Try again",icon:"refresh",primary:true,run:()=>otvLoad()}]));dom.result.textContent="";return}
if(!otv.loaded){body.appendChild(osvEl("p","osv-loading-text otl-loading","Loading the timeline..."));dom.result.textContent="";return}
const visible=otvVisible()
dom.result.textContent=(otv.loading?"Loading... ":"")+otcResultText(Math.min(otv.shown,visible.length),visible.length,otv.truncated)
if(!visible.length){
if(otcActiveCount(otv.filters))body.appendChild(osvEmpty("osint-filter","Nothing in the timeline matches these filters","Change or clear the filters.",[{label:"Clear filters",primary:true,run:()=>{otv.filters=otcEmptyFilters();otvRender();otvLoad()}}]))
else body.appendChild(osvEmpty("osint-timeline","No activity yet","Imports and every change to an entity show up here, newest first."+(otv.context.access&&!otv.context.access.encrypted?" Changes are recorded only while encryption at rest is on.":""),[]))
return
}
const byRef=otvByRef(),now=Date.now()
const days=osvEl("ol","otl-days")
otcGroup(visible.slice(0,otv.shown),now).forEach((group)=>{
const day=osvEl("li","otl-day")
const head=osvEl("h3","otl-day-head")
head.append(osvEl("span","otl-day-label",group.label),osvEl("span","otl-day-summary",otcGroupSummary(group)))
day.appendChild(head)
const rows=osvEl("ol","otl-rows")
group.items.forEach((item)=>rows.appendChild(item.kind==="import"?otvImportRow(item,byRef):otvChangeRow(item,byRef)))
day.appendChild(rows)
days.appendChild(day)
})
body.appendChild(days)
if(visible.length>otv.shown){
const more=osvButton("pf-button otl-show-more","Show "+Math.min(OTC_PAGE,visible.length-otv.shown)+" more","")
more.addEventListener("click",()=>{const before=otv.shown;otv.shown+=OTC_PAGE;otvRenderBody();const next=otv.dom.body.querySelectorAll(".otl-item")[before];if(next)next.focus()})
body.appendChild(more)
}
if(otv.truncated)body.appendChild(osvEl("p","otl-note","Only the newest "+OTC_ITEMS_MAX+" entries are loaded. Narrow the date range to see older ones."))
body.scrollTop=keepScroll
}
function otvMeta(item){
const meta=osvEl("span","otl-meta")
if(item.source)meta.appendChild(osvSourceBadges([item.source],1))
if(item.by)meta.appendChild(osvEl("span","otl-by",item.by))
return meta
}
function otvChangeRow(item,byRef){
const row=osvEl("li","otl-row is-"+OTC_CHANGES[item.change].tone)
const subject=otcSubject(item,byRef,otv.reveal)
const button=osvButton("otl-item","","",{"data-ref":item.exists?item.ref:false,"aria-disabled":item.exists?false:"true",title:item.exists?"Open "+subject:"This entity is no longer in the profile"})
button.appendChild(osvEl("span","otl-time",otcTimeText(item.time)))
button.appendChild(osvIcon("osint-"+oscType(item.type).icon,"otl-icon"))
const main=osvEl("span","otl-main")
const title=osvEl("span","otl-title")
title.appendChild(osvEl("span","otl-subject",subject))
title.appendChild(osvEl("span","otl-tag otl-tag-"+OTC_CHANGES[item.change].tone,OTC_CHANGES[item.change].label))
if(!item.exists)title.appendChild(osvEl("span","otl-tag otl-tag-gone","No longer in the profile"))
main.appendChild(title)
main.appendChild(osvEl("span","otl-text",otcChangeText(item,byRef,otv.reveal)))
button.appendChild(main)
button.appendChild(otvMeta(item))
row.appendChild(button)
return row
}
function otvImportRow(item,byRef){
const open=otv.open.has(item.key)
const row=osvEl("li","otl-row is-import"+(item.undone?" is-undone":""))
const button=osvButton("otl-item","","",{"data-import":item.key,"aria-expanded":String(open),title:open?"Hide the import details":"Show the import details"})
button.appendChild(osvEl("span","otl-time",otcTimeText(item.time)))
button.appendChild(osvIcon("upload","otl-icon"))
const main=osvEl("span","otl-main")
const title=osvEl("span","otl-title")
title.appendChild(osvEl("span","otl-subject",item.title))
title.appendChild(osvEl("span","otl-tag otl-tag-import","Import"))
if(item.undone)title.appendChild(osvEl("span","otl-tag otl-tag-undone","Undone"))
if(item.evidence)title.appendChild(osvEl("span","otl-tag otl-tag-evidence","Raw output kept"))
main.appendChild(title)
main.appendChild(osvEl("span","otl-text",otcImportText(item)))
button.appendChild(main)
button.appendChild(otvMeta(item))
row.appendChild(button)
if(open)row.appendChild(otvImportDetail(item,byRef))
return row
}
function otvImportDetail(item,byRef){
const box=osvEl("div","otl-detail")
const facts=osvEl("dl","otl-facts")
const fact=(name,value)=>{if(!value)return;facts.append(osvEl("dt","",name),osvEl("dd","",value))}
fact("When",oscFormatDateTime(item.at))
fact("Source",oscSourceLabel(item.source))
fact("By",item.by)
fact("Result",otcCountParts(item).join(", ")||"Nothing new")
fact("Touched",otcTypeParts(item.types).join(", "))
fact("State",item.undone?"This import was undone. Its values are no longer in the profile.":"")
fact("Evidence",item.evidence?"The raw tool output is kept as evidence item "+item.evidence+". Passwords, hashes and other secrets were removed from it before it was sealed.":"No raw output was kept for this import.")
const detail=otv.details.get(item.importId)
if(detail&&detail.error)fact("Still in the profile",detail.error)
else if(detail&&detail.loaded){
const left=[detail.remaining.values?oscPlural(detail.remaining.values,"value"):"",detail.remaining.records?oscPlural(detail.remaining.records,"record"):"",detail.remaining.ports?oscPlural(detail.remaining.ports,"port"):"",detail.remaining.stale?oscPlural(detail.remaining.stale,"stale mark"):""].filter(Boolean)
fact("Still in the profile",left.length?left.join(", "):"Nothing from this import is left")
fact("Undo",detail.canUndo?(otvUndoReason()||"Takes what is left of this import out of the profile"):detail.undoNote)
}else if(item.importId)fact("Still in the profile","Checking...")
box.appendChild(facts)
const actions=osvEl("div","otl-actions")
if(item.evidence&&typeof ReportEvidence!=="undefined"&&typeof ReportEvidence.openItem==="function")actions.appendChild(osvButton("pf-button otl-evidence-open","Open the raw output","osint-document",{"data-evidence":item.key}))
if(item.importId&&!item.undone&&detail&&detail.loaded&&detail.canUndo)actions.appendChild(osvButton("pf-button pf-button-danger otl-undo","Undo this import","history",{"data-undo":item.key,disabled:otvUndoReason()||otv.undoing?true:false,title:otvUndoReason()||false}))
if(actions.firstChild)box.appendChild(actions)
const related=otv.items.filter((other)=>other.kind==="change"&&item.importId&&other.importId===item.importId)
if(related.length){
box.appendChild(osvEl("p","otl-detail-title",oscPlural(related.length,"recorded change")+" from this import"))
const list=osvEl("ul","otl-related")
related.slice(0,12).forEach((other)=>{
const entry=osvEl("li","otl-related-row")
const subject=otcSubject(other,byRef,otv.reveal)
const open=osvButton("otl-related-open",subject,"osint-"+oscType(other.type).icon,{"data-ref":other.exists?other.ref:false,disabled:other.exists?false:true})
entry.append(open,osvEl("span","otl-related-text",otcChangeText(other,byRef,otv.reveal)))
list.appendChild(entry)
})
box.appendChild(list)
if(related.length>12)box.appendChild(osvEl("p","otl-note","and "+(related.length-12)+" more in the list"))
}
return box
}
function otvLoadDetail(item){
if(!item.importId||otv.details.has(item.importId)||typeof bridgeCall!=="function")return
const targetId=otv.targetId
otv.details.set(item.importId,{loaded:false})
bridgeCall("profiles.import_detail",[targetId,item.importId]).then((raw)=>{
const remaining=raw&&raw.remaining&&typeof raw.remaining==="object"?raw.remaining:{}
const count=(key)=>Math.max(0,Math.floor(Number(remaining[key])||0))
return {loaded:true,remaining:{values:count("values"),records:count("records"),ports:count("ports"),stale:count("stale")},canUndo:!!(raw&&raw.can_undo),undoNote:String(raw&&raw.undo_note||"")}
}).catch((error)=>({loaded:true,error:oscErrorText(error,"The import details could not be loaded")})).then((detail)=>{
if(!otv.dom||otv.targetId!==targetId)return
otv.details.set(item.importId,detail)
if(otv.open.has(item.key))otvRenderBody()
})
}
function otvUndoReason(){return otv.context&&otv.context.access?oscManageReason(otv.context.access):""}
function otvOpenEvidence(item){
if(!item.evidence||typeof ReportEvidence==="undefined"||typeof ReportEvidence.openItem!=="function")return Promise.resolve(false)
return ReportEvidence.openItem(item.evidence).catch((error)=>{osvToast(oscErrorText(error,"The evidence item could not be opened"),"error");return false})
}
function otvUndo(item){
const context=otv.context,targetId=otv.targetId
if(!context||!item.importId||item.undone||otv.undoing||typeof bridgeCall!=="function")return Promise.resolve(false)
const reason=otvUndoReason()
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
const body=osvEl("div","osv-confirm")
body.appendChild(osvEl("p","pf-confirm-text","Everything that is still in the profile from this import is taken out. Values that other imports also found stay. The import stays in the timeline, marked as undone."))
return osvConfirm("Undo the import \""+item.title+"\"?",body,"Undo import",true).then((yes)=>{
if(!yes||otv.targetId!==targetId)return false
otv.undoing=true
otvRenderBody()
return Promise.all([bridgeCall("profiles.get",[targetId]),bridgeCall("profiles.import_detail",[targetId,item.importId])]).then(([profile,detail])=>{
if(!detail||!detail.can_undo)throw new Error(String(detail&&detail.undo_note||"This import can no longer be undone."))
const revision=Math.floor(Number(profile&&profile.revision))
if(!(revision>0))throw new Error("The profile could not be read again.")
return bridgeCall("profiles.import_undo",[targetId,item.importId,revision])
}).then(()=>{
otv.undoing=false
otv.details.delete(item.importId)
osvToast("Import undone")
if(typeof context.reload==="function")context.reload(true)
return true
}).catch((error)=>{
otv.undoing=false
const text=oscErrorText(error,"The import could not be undone")
osvToast(/conflict/i.test(text)?"The profile changed meanwhile. Nothing was undone, try again.":text,"error")
otv.details.delete(item.importId)
if(otv.dom){otvLoadDetail(item);otvRenderBody()}
return false
})
})
}
function otvOpenEntity(ref){
const context=otv.context
if(!context||!ref)return
if(typeof context.select==="function")try{context.select(ref)}catch(_){}
let opened=false
if(typeof context.openDetail==="function")try{opened=context.openDetail(ref)}catch(_){opened=false}
if(opened===false)otv.dom.live.textContent="This entity is hidden by the filters of the view or is no longer in the profile."
}
function otvClick(event){
const entity=event.target.closest("[data-ref]")
if(entity&&otv.dom.body.contains(entity)){otvOpenEntity(entity.dataset.ref);return}
const action=event.target.closest("[data-evidence],[data-undo]")
if(action&&otv.dom.body.contains(action)){
const wanted=action.dataset.evidence||action.dataset.undo
const found=otv.items.find((entry)=>entry.key===wanted)
if(found&&!action.disabled){if(action.dataset.undo)otvUndo(found);else otvOpenEvidence(found)}
return
}
const button=event.target.closest("[data-import]")
if(!button||!otv.dom.body.contains(button))return
const key=button.dataset.import
const item=otv.items.find((entry)=>entry.key===key)
if(!item)return
if(otv.open.has(key))otv.open.delete(key)
else{otv.open.add(key);otvLoadDetail(item)}
otvRenderBody()
const again=Array.from(otv.dom.body.querySelectorAll("[data-import]")).find((node)=>node.dataset.import===key)
if(again)again.focus()
}
function otvKeydown(event){
if(event.ctrlKey||event.metaKey||event.altKey)return
const key=event.key
if(key!=="ArrowDown"&&key!=="ArrowUp"&&key!=="Home"&&key!=="End")return
const items=Array.from(otv.dom.body.querySelectorAll(".otl-item"))
if(!items.length)return
const position=items.indexOf(document.activeElement)
if(position<0&&(key==="Home"||key==="End"))return
const next=key==="Home"?0:key==="End"?items.length-1:Math.max(0,Math.min(items.length-1,position+(key==="ArrowDown"?1:-1)))
event.preventDefault()
event.stopPropagation()
items[next].focus()
}
const LoyaOsintTimeline={mount:otvMount,refresh:otvRefresh,unmount:otvUnmount,state:otv,reload:otvLoad,setFilters:otvSetFilters,undo:otvUndo,openEvidence:otvOpenEvidence}
if(typeof window!=="undefined"){
window.LoyaOsintTimeline=LoyaOsintTimeline
if(typeof LoyaOsintView!=="undefined")LoyaOsintView.registerPane("timeline",{mount:otvMount,refresh:otvRefresh,unmount:otvUnmount})
}
