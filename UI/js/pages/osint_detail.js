function osvDetailOpen(ref,focus){
if(!osvState.byRef.has(ref)||!osvState.dom)return false
if(osvState.review.open)osvReviewToggle(false,true)
osvState.detailRef=ref
osvState.detail=null
osvDetailRender()
osvSyncSelection()
osvDetailLoad()
if(focus){const close=osvState.dom.side.querySelector(".osv-side-close");if(close)close.focus()}
return true
}
function osvDetailClose(){
const ref=osvState.detailRef
osvState.detailRef=""
osvState.detail=null
osvState.detailToken++
osvDetailRender()
osvSyncSelection()
if(ref)osvFocusRef(ref)
}
function osvDetailLoad(){
const ref=osvState.detailRef
if(!ref)return Promise.resolve(false)
const token=++osvState.detailToken
const known=osvState.byRef.get(ref)
if(known&&known.extra){osvState.detail=oscNormalizeDetail({},known);osvState.detail.loaded=true;osvDetailRender();return Promise.resolve(true)}
return osvCall("entity",[osvState.targetId,ref]).then((raw)=>{
if(token!==osvState.detailToken||ref!==osvState.detailRef)return false
osvState.detail=oscNormalizeDetail(raw,osvState.byRef.get(ref))
osvState.detail.loaded=true
osvDetailRender()
return true
}).catch((error)=>{
if(token!==osvState.detailToken||ref!==osvState.detailRef)return false
osvState.detail=oscNormalizeDetail({},osvState.byRef.get(ref))
osvState.detail.loaded=true
osvState.detail.error=oscErrorText(error,"The history could not be loaded")
osvDetailRender()
return false
})
}
function osvDetailSection(title,count){
const section=osvEl("section","osv-detail-section")
const head=osvEl("h4","osv-detail-title",title)
if(count!==undefined&&count!==null)head.appendChild(osvEl("span","osv-detail-count",String(count)))
section.appendChild(head)
return section
}
function osvEntityChip(ref,other){
const entity=osvState.byRef.get(ref)
const outside=!entity&&other&&other.label&&other.label!==ref?other:null
const button=osvEl("button","osv-entity-chip","",{type:"button","data-open":entity?ref:false,disabled:entity?false:true,title:entity?"Open "+oscType(entity.type).label.toLowerCase():"Not in this view"})
button.appendChild(osvIcon(entity?osvTypeIcon(entity.type):outside?osvTypeIcon(outside.type==="tgt"?"target":outside.type):"osint-other"))
button.appendChild(osvEl("span","osv-entity-chip-text",entity?oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label:outside?outside.label:ref))
return button
}
function osvDetailLinks(ref,list,manage){
const groups=oscLinksFor(ref,list,osvState.byRef)
const total=groups.reduce((sum,group)=>sum+group.items.length,0)
const links=osvDetailSection("Links",total)
if(!total)links.appendChild(osvEl("p","osv-detail-empty","Not linked to anything yet."))
groups.forEach((group)=>{
const block=osvEl("div","osv-link-group")
block.appendChild(osvEl("div","osv-link-relation",group.label))
group.items.slice(0,60).forEach((item)=>{
const row=osvEl("div","osv-link-row")
row.appendChild(osvEntityChip(item.ref,item.other))
row.appendChild(osvEl("span","osv-origin is-"+item.link.origin,oscOriginLabel(item.link.origin),{title:item.link.rule?"Rule: "+item.link.rule:false}))
if(item.link.origin==="stored"&&/^\d+$/.test(String(item.link.id))){const remove=osvButton("pf-icon-button is-danger osv-link-remove","","close",{"aria-label":"Remove this link","data-unlink":String(item.link.id),disabled:manage?true:false,title:manage||"Remove this link"});row.appendChild(remove)}
block.appendChild(row)
})
if(group.items.length>60)block.appendChild(osvEl("p","osv-field-more","and "+(group.items.length-60)+" more"))
links.appendChild(block)
})
return links
}
function osvDetailExtra(side,ref,entity){
const reveal=osvState.reveal
const detail=entity.detail||{}
const label=oscDisplayLabel(entity,reveal)||oscType(entity.type).label
const head=osvEl("header","osv-side-head")
const mark=osvEl("span","osv-card-mark osv-type-"+oscType(entity.type).icon)
mark.appendChild(osvIcon(osvTypeIcon(entity.type)))
head.appendChild(mark)
const titles=osvEl("div","osv-side-titles")
titles.appendChild(osvEl("h3","osv-side-title",label,{id:"osvSideTitle"}))
const where=entity.type==="credential"?"kept in Loot":entity.type==="finding"?(detail.source==="report"?"from a report":"from the profile"):entity.type==="service"?"from a scan":"from the profile"
titles.appendChild(osvEl("div","osv-side-sub",oscType(entity.type).label+", "+where))
head.appendChild(titles)
const close=osvButton("pf-icon-button osv-side-close","","close",{"aria-label":"Close details",title:"Close (Esc)","data-keep":"close"})
close.addEventListener("click",()=>osvDetailClose())
head.appendChild(close)
side.appendChild(head)
side.setAttribute("aria-labelledby","osvSideTitle")
const chips=osvEl("div","osv-side-chips")
if(entity.personal){const chip=osvEl("span","osv-chip is-personal","",{title:reveal&&!entity.masked?"Shown in full":"Masked on screen"});chip.appendChild(osvIcon(reveal&&!entity.masked?"osint-reveal":"osint-masked"));chip.appendChild(osvEl("span","",reveal&&!entity.masked?"Shown in full":"Masked"));chips.appendChild(chip)}
if(typeof osvHostChips==="function")osvHostChips(entity).forEach((chip)=>chips.appendChild(chip))
if(chips.firstChild)side.appendChild(chips)
const actions=osvEl("div","osv-side-actions","",{role:"toolbar","aria-label":"Actions for this item"})
const jump=entity.type==="credential"?{id:"loot",label:"Open in Loot",icon:"key"}:entity.type==="segment"?{id:"form",section:"segments",label:"Open in the profile form",icon:"edit"}:entity.type==="host"&&ref.indexOf("hg:")!==0?{id:"form",section:"hosts",label:"Open in the profile form",icon:"edit"}:null
if(jump){const button=osvButton("pf-button",jump.label,jump.icon,{"data-keep":"jump"});button.addEventListener("click",()=>{if(jump.id==="loot"&&typeof osvState.options.onView==="function")osvState.options.onView("loot");else if(jump.id==="form")osvGoForm(jump.section)});actions.appendChild(button)}
if(actions.firstChild)side.appendChild(actions)
side.appendChild(osvEl("p","osv-detail-note",entity.type==="credential"?"The secret stays in Loot. Review, confidence and delete are done there.":"This item comes from the host data of this target. It is changed where it lives, not in OSINT."))
const rows=oscAllFields(entity,reveal)
const fields=osvDetailSection("Fields",rows.length)
if(rows.length){
const list=osvEl("dl","osv-fields")
rows.forEach((row)=>{list.appendChild(osvEl("dt","osv-field-key",row.label));const value=osvEl("dd","osv-field-values");row.values.slice(0,40).forEach((text)=>value.appendChild(osvEl("span","osv-field-value",text)));list.appendChild(value)})
fields.appendChild(list)
}else fields.appendChild(osvEl("p","osv-detail-empty","Nothing else is stored for this item."))
side.appendChild(fields)
side.appendChild(osvDetailLinks(ref,osvState.links,"Links of host data are made by Loot checks and findings"))
side.appendChild(osvEl("div","osv-side-ref",ref,{title:"Reference of this item"}))
side.onclick=(event)=>{const open=event.target.closest("[data-open]");if(open&&!open.disabled){osvSelectOnly(open.dataset.open);osvDetailOpen(open.dataset.open,true)}}
}
function osvDetailRender(){
const side=osvState.dom&&osvState.dom.side
if(!side)return
const ref=osvState.detailRef
const keepScroll=side.dataset.ref===ref?side.scrollTop:0
const heldFocus=document.activeElement&&side.contains(document.activeElement)?document.activeElement.dataset.keep:""
osvClear(side)
side.classList.toggle("is-hidden",!ref)
if(osvState.root)osvState.root.classList.toggle("has-detail",!!ref)
side.dataset.ref=ref
if(!ref)return
const detail=osvState.detail
const entity=osvState.byRef.get(ref)||(detail&&detail.entity)
if(!entity){osvState.detailRef="";side.classList.add("is-hidden");return}
if(entity.extra){osvDetailExtra(side,ref,entity);side.scrollTop=keepScroll;return}
const reveal=osvState.reveal,access=osvState.access
const reason=oscWriteReason(access),manage=oscManageReason(access)
const label=oscDisplayLabel(entity,reveal)||oscType(entity.type).label
const head=osvEl("header","osv-side-head")
const mark=osvEl("span","osv-card-mark osv-type-"+oscType(entity.type).icon)
mark.appendChild(osvIcon(osvTypeIcon(entity.type)))
head.appendChild(mark)
const titles=osvEl("div","osv-side-titles")
titles.appendChild(osvEl("h3","osv-side-title",label,{id:"osvSideTitle"}))
titles.appendChild(osvEl("div","osv-side-sub",oscType(entity.type).label+" . "+oscSeenText(entity,Date.now())))
head.appendChild(titles)
const close=osvButton("pf-icon-button osv-side-close","","close",{"aria-label":"Close details",title:"Close (Esc)","data-keep":"close"})
close.addEventListener("click",()=>osvDetailClose())
head.appendChild(close)
side.appendChild(head)
side.setAttribute("aria-labelledby","osvSideTitle")
const chips=osvEl("div","osv-side-chips")
if(entity.review){const chip=osvEl("span","osv-chip is-review");chip.appendChild(osvIcon("osint-review"));chip.appendChild(osvEl("span","","Needs review"));chips.appendChild(chip)}
if(entity.personal){const chip=osvEl("span","osv-chip is-personal","",{title:reveal?"Personal data, shown in full":"Personal data, masked on screen"});chip.appendChild(osvIcon(reveal?"osint-reveal":"osint-masked"));chip.appendChild(osvEl("span","",reveal?"Personal data":"Personal data, masked"));chips.appendChild(chip)}
if(entity.loot){const chip=osvEl("span","osv-chip is-loot");chip.appendChild(osvIcon("lock"));chip.appendChild(osvEl("span","",oscPlural(entity.loot,"credential")+" in Loot"));chips.appendChild(chip)}
if(typeof osvHostChips==="function")osvHostChips(entity).forEach((chip)=>chips.appendChild(chip))
if(chips.firstChild)side.appendChild(chips)
const actions=osvEl("div","osv-side-actions","",{role:"toolbar","aria-label":"Actions for this entity"})
const action=(id,text,icon,extra,disabled,title)=>{const button=osvButton("pf-button "+(extra||""),text,icon,{"data-detail":id,"data-keep":id,disabled:disabled?true:false,title:title||false});actions.appendChild(button)}
if(entity.review)action("keep","Keep","check","pf-button-primary",!!reason,reason||"Mark this result as checked")
action("link","Link to...","osint-link","",!!reason,reason)
if(!entity.root){
action("merge","Merge with...","osint-merge","",!!reason,reason)
action("delete","Delete","trash","pf-button-danger",!!manage,manage)
}
if(osvState.mode==="graph"&&typeof ogoFocusCycle==="function")action("focus","Focus","oso-focus","",false,"Show only this item and its neighbours in the graph (F)")
if(oscToolSubject(entity)){const collect=oscCollectReason(osvState.access);action("run-tool","Run tool...","play","",!!collect,collect||"Stage an OSINT tool in the terminal for this entity")}
if(typeof osgMenuItems==="function")osgMenuItems([ref],entity,false).filter((item)=>item.id).forEach((item)=>action(item.id,item.label,item.icon,"osv-glue-action",false,""))
side.appendChild(actions)
const confidence=osvDetailSection("Confidence")
const levels=osvEl("div","pf-segment osv-levels","",{role:"radiogroup","aria-label":"Confidence"})
OSC_CONFIDENCE.forEach((level)=>{const on=level.id===entity.confidence;const button=osvEl("button","osv-level is-"+level.id+(on?" is-on":""),"",{type:"button",role:"radio","aria-checked":String(on),"data-level":level.id,"data-keep":"level-"+level.id,disabled:reason?true:false,title:reason||false});button.appendChild(osvEl("span","osv-conf-dot","",{"aria-hidden":"true"}));button.appendChild(osvEl("span","",level.label));levels.appendChild(button)})
confidence.appendChild(levels)
side.appendChild(confidence)
osvDetailStudio(side,ref,entity,reason)
const rows=oscAllFields(entity,reveal)
const fields=osvDetailSection("Fields",rows.length)
if(rows.length){
const list=osvEl("dl","osv-fields")
rows.forEach((row)=>{list.appendChild(osvEl("dt","osv-field-key",row.label));const value=osvEl("dd","osv-field-values");row.values.slice(0,40).forEach((text)=>value.appendChild(osvEl("span","osv-field-value",text)));if(row.values.length>40)value.appendChild(osvEl("span","osv-field-more","and "+(row.values.length-40)+" more"));list.appendChild(value)})
fields.appendChild(list)
}else fields.appendChild(osvEl("p","osv-detail-empty","No other fields are stored for this entity."))
const edit=osvButton("pf-link osv-edit-form","Edit in the profile form","edit",{"data-detail":"form","data-keep":"form"})
fields.appendChild(edit)
side.appendChild(fields)
const sources=osvDetailSection("Sources",entity.sources.length)
const sourceList=osvEl("ul","osv-source-list")
const sourceRow=osvEl("li","osv-source-row")
sourceRow.appendChild(osvSourceBadges(entity.sources,12))
sourceList.appendChild(sourceRow)
;(detail?detail.imports:[]).slice(0,20).forEach((row)=>{
const item=osvEl("li","osv-source-row osv-import-row"+(row.undone?" is-undone":""))
item.appendChild(osvEl("span","osv-source-import",row.label||oscSourceLabel(row.source)+" import"))
item.appendChild(osvEl("span","osv-source-seen",[oscFormatDateTime(row.imported_at),row.by].filter(Boolean).join(", ")))
if(row.evidence_uid)item.appendChild(osvEl("span","osv-source-evidence","Raw output kept as evidence",{title:"Passwords, hashes and other secrets were removed from it before it was sealed"}))
if(row.undone)item.appendChild(osvEl("span","osv-source-evidence","Import undone"))
sourceList.appendChild(item)
})
sources.appendChild(sourceList)
side.appendChild(sources)
side.appendChild(osvDetailLinks(ref,(detail&&detail.links?detail.links:osvState.view.links).concat(osvState.links.filter((link)=>link.origin==="host")),manage))
const history=osvDetailSection("History",detail&&detail.loaded?detail.history.length:null)
if(!detail||!detail.loaded)history.appendChild(osvEl("div","pf-skeleton osv-skeleton-row"))
else if(detail.error)history.appendChild(osvEl("p","osv-detail-empty",detail.error))
else if(!detail.history.length)history.appendChild(osvEl("p","osv-detail-empty","No recorded changes."))
else{
const list=osvEl("ol","osv-history")
detail.history.slice(0,40).forEach((row)=>{const item=osvEl("li","osv-history-row is-"+row.change.replace(/[^a-z]/g,""));item.appendChild(osvEl("span","osv-history-when",oscFormatDateTime(row.at)));item.appendChild(osvEl("span","osv-history-text",oscHistoryText(row,entity,reveal)));if(row.source||row.by)item.appendChild(osvEl("span","osv-history-by",[row.source?oscSourceLabel(row.source):"",row.by].filter(Boolean).join(", ")));list.appendChild(item)})
history.appendChild(list)
if(detail.history.length>40)history.appendChild(osvEl("p","osv-field-more","and "+(detail.history.length-40)+" older changes"))
}
side.appendChild(history)
side.appendChild(osvEl("div","osv-side-ref",ref,{title:"Stable reference of this entity"}))
side.onclick=(event)=>{
const open=event.target.closest("[data-open]")
if(open&&!open.disabled){osvSelectOnly(open.dataset.open);osvDetailOpen(open.dataset.open,true);return}
const unlink=event.target.closest("[data-unlink]")
if(unlink&&!unlink.disabled){osvLinkRemove(unlink.dataset.unlink);return}
const level=event.target.closest("[data-level]")
if(level&&!level.disabled){osvSetConfidence([ref],level.dataset.level);return}
const button=event.target.closest("[data-detail]")
if(!button||button.disabled)return
const id=button.dataset.detail
if(id==="keep")osvKeep([ref])
if(id==="link")osvLinkDialog(ref)
if(id==="merge")osvMergeDialog(ref)
if(id==="delete")osvDelete([ref])
if(id==="form")osvGoForm(oscRefParts(ref).section)
if(id==="run-tool")osvRunToolOpen(button,ref)
if(id==="focus"&&typeof ogoFocusCycle==="function")ogoFocusCycle(ref)
if(typeof osgMenuPick==="function")osgMenuPick(id,[ref],ref)
}
levels.onkeydown=(event)=>{
if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft")return
event.preventDefault()
const list=Array.from(levels.querySelectorAll("button:not([disabled])")),position=list.indexOf(document.activeElement)
const next=list[(position+(event.key==="ArrowRight"?1:-1)+list.length)%list.length]
if(next)next.focus()
}
side.scrollTop=keepScroll
if(heldFocus){const again=Array.from(side.querySelectorAll("[data-keep]")).find((node)=>node.dataset.keep===heldFocus&&!node.disabled);if(again)again.focus()}
}
function osvEntityMenu(anchor,ref){
const entity=osvState.byRef.get(ref)
if(!entity)return
const many=osvState.selected.size>1&&osvState.selected.has(ref)
const refs=many?Array.from(osvState.selected):[ref]
const reason=oscWriteReason(osvState.access),manage=oscManageReason(osvState.access)
const needs=refs.filter((item)=>{const found=osvState.byRef.get(item);return found&&found.review})
const items=[{title:many?refs.length+" selected":oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label}]
if(!many)items.push({id:"open",label:"Open details",icon:"info",hint:"Enter"})
if(!osvReal(refs).length){osvMenu(anchor,items,"Item actions",(id)=>{if(id==="open")osvDetailOpen(ref,true)});return}
if(needs.length)items.push({id:"keep",label:many?"Keep ("+needs.length+")":"Keep",icon:"check",disabled:!!reason,reason})
items.push({id:"confidence",label:"Set confidence...",icon:"gauge",disabled:!!reason,reason})
if(!many)items.push({id:"link",label:"Link to...",icon:"osint-link",disabled:!!reason,reason})
if(!many&&!entity.root)items.push({id:"merge",label:"Merge with...",icon:"osint-merge",disabled:!!reason,reason})
if(!many&&oscToolSubject(entity)){const collect=oscCollectReason(osvState.access);items.push({id:"run-tool",label:"Run tool...",icon:"play",disabled:!!collect,reason:collect})}
if(typeof osgMenuItems==="function")osgMenuItems(refs,entity,many).forEach((item)=>items.push(item))
if(many||!entity.root)items.push({separator:true},{id:"delete",label:"Delete",icon:"trash",danger:true,hint:"Del",disabled:!!manage,reason:manage})
osvMenu(anchor,items,"Entity actions",(id)=>{
if(id==="open")osvDetailOpen(ref,true)
if(id==="keep")osvKeep(needs)
if(id==="confidence")setTimeout(()=>osvConfidenceMenu(anchor,refs),0)
if(id==="run-tool")setTimeout(()=>osvRunToolOpen(anchor,ref),0)
if(id==="link")osvLinkDialog(ref)
if(id==="merge")osvMergeDialog(ref)
if(id==="delete")osvDelete(refs)
if(typeof osgMenuPick==="function")osgMenuPick(id,refs,ref)
})
}
function osvConfidenceMenu(anchor,refs){
const levels=new Set(refs.map((ref)=>{const entity=osvState.byRef.get(ref);return entity?entity.confidence:""}))
const current=levels.size===1?Array.from(levels)[0]:""
osvMenu(anchor,[{title:refs.length===1?"Confidence":"Confidence for "+refs.length+" entities"}].concat(OSC_CONFIDENCE.map((level)=>({id:level.id,label:level.label,icon:level.id===current?"check":"",checked:level.id===current,radio:true}))),"Set confidence",(level)=>osvSetConfidence(refs,level))
}
function osvSetConfidence(refs,level){
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
const list=refs.filter((ref)=>osvState.byRef.has(ref))
if(!list.length)return Promise.resolve(false)
const wanted=oscConfidence(level).id
return osvCall("set_confidence",[osvState.targetId,list,wanted]).then(()=>{
list.forEach((ref)=>{osvState.byRef.get(ref).confidence=wanted})
osvToast(list.length===1?"Confidence set to "+oscConfidence(wanted).label.toLowerCase():"Confidence set for "+list.length+" entities")
osvRenderAll()
return osvReload(true)
}).catch((error)=>{osvFail(error,"The confidence could not be changed");return false})
}
function osvKeep(refs){
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
const list=refs.filter((ref)=>{const entity=osvState.byRef.get(ref);return entity&&entity.review})
if(!list.length)return Promise.resolve(false)
return osvCall("review_decide",[osvState.targetId,list,"keep",""]).then((result)=>{
list.forEach((ref)=>{osvState.byRef.get(ref).review=false})
osvToast(orcResultText(result,"keep",list.length))
osvState.view.review.unchecked=Math.max(0,osvState.view.review.unchecked-list.length)
osvRenderAll()
return osvReload(true)
}).catch((error)=>{osvFail(error,"The items could not be kept");return false})
}
function osvLinkRemove(linkId){
const reason=oscManageReason(osvState.access)
if(reason){osvToast(reason,"error");return}
osvConfirm("Remove this link?",null,"Remove",true).then((yes)=>{
if(!yes)return
osvCall("link_remove",[osvState.targetId,Number(linkId)]).then(()=>{osvToast("Link removed");osvReload(true)}).catch((error)=>osvFail(error,"The link could not be removed"))
})
}
function osvPicker(options){
const settings=options||{}
const box=osvEl("div","osv-picker")
const search=osvEl("div","pf-search")
search.appendChild(osvIcon("search"))
const input=osvEl("input","","",{type:"text",placeholder:settings.placeholder||"Find an entity...","aria-label":settings.label||"Find an entity",autocomplete:"off",spellcheck:"false",role:"combobox","aria-expanded":"true","aria-controls":"osvPickerList"})
search.appendChild(input)
const list=osvEl("div","osv-picker-list","",{role:"listbox",id:"osvPickerList","aria-label":settings.label||"Entities"})
box.append(search,list)
let chosen="",active=-1,shownRefs=[]
const draw=()=>{
osvClear(list)
const found=oscPickCandidates(osvState.view.entities,input.value,settings.exclude||[],settings.type||"",40)
shownRefs=found.map((entity)=>entity.ref)
if(active>=found.length)active=found.length-1
if(!found.length){list.appendChild(osvEl("p","osv-picker-none",settings.type?"No other "+oscType(settings.type).label.toLowerCase()+" matches":"No entity matches"));return}
found.forEach((entity,index)=>{
const on=entity.ref===chosen
const row=osvEl("button","osv-picker-row"+(on?" is-on":"")+(index===active?" is-active":""),"",{type:"button",role:"option","aria-selected":String(on),"data-pick":entity.ref,tabindex:"-1"})
row.appendChild(osvIcon(osvTypeIcon(entity.type)))
row.appendChild(osvEl("span","osv-picker-label",oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label))
row.appendChild(osvEl("span","osv-picker-type",oscType(entity.type).label))
list.appendChild(row)
})
const current=list.querySelector(".is-active")
if(current&&current.scrollIntoView)current.scrollIntoView({block:"nearest"})
}
const choose=(ref)=>{chosen=ref;draw();if(typeof settings.onChange==="function")settings.onChange(ref)}
input.addEventListener("input",()=>{active=-1;draw()})
input.addEventListener("keydown",(event)=>{
if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();if(!shownRefs.length)return;active=(active+(event.key==="ArrowDown"?1:-1)+shownRefs.length)%shownRefs.length;draw()}
else if(event.key==="Enter"&&active>=0&&shownRefs[active]){event.preventDefault();event.stopPropagation();choose(shownRefs[active])}
})
list.addEventListener("click",(event)=>{const row=event.target.closest("[data-pick]");if(row)choose(row.dataset.pick)})
draw()
return {node:box,input,value:()=>chosen}
}
function osvLinkDialog(ref){
const entity=osvState.byRef.get(ref)
if(!entity||typeof LoyaProfileCard==="undefined")return
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return}
const label=oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label
const body=osvEl("div","osv-form")
const sentence=osvEl("div","osv-link-sentence")
const first=osvEl("span","osv-link-end",label)
const relation=osvEl("select","pf-select osv-link-relation-select","",{"aria-label":"Relation"})
OSC_RELATIONS.forEach((id)=>relation.appendChild(osvEl("option","",oscRelationLabel(id),{value:id})))
relation.value="related_to"
const second=osvEl("span","osv-link-end is-empty","choose below")
sentence.append(first,relation,second)
body.appendChild(sentence)
let reversed=false
const swap=osvButton("pf-link","Swap direction","osint-link")
body.appendChild(swap)
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
const paint=()=>{
const other=osvState.byRef.get(picker.value())
const otherText=other?oscDisplayLabel(other,osvState.reveal)||oscType(other.type).label:"choose below"
first.textContent=reversed?otherText:label
second.textContent=reversed?label:otherText
first.classList.toggle("is-empty",reversed&&!other)
second.classList.toggle("is-empty",!reversed&&!other)
swap.disabled=OSC_SYMMETRIC.indexOf(relation.value)>=0
}
const picker=osvPicker({exclude:[ref],label:"Link target",placeholder:"Find the entity to link...",onChange:()=>{error.classList.add("is-hidden");paint()}})
body.appendChild(picker.node)
const confidence=osvEl("select","pf-select","",{"aria-label":"Confidence"})
OSC_CONFIDENCE.forEach((level)=>confidence.appendChild(osvEl("option","",level.label,{value:level.id})))
const note=osvEl("input","pf-input","",{type:"text",maxlength:"500",placeholder:"Why these two belong together (optional)",autocomplete:"off"})
const pair=osvEl("div","osv-form-pair")
pair.append(osvField("Confidence",confidence),osvField("Note",note))
body.appendChild(pair)
body.appendChild(error)
swap.addEventListener("click",()=>{reversed=!reversed;paint()})
relation.addEventListener("change",paint)
paint()
LoyaProfileCard.open({title:"Link to another entity",subtitle:label,icon:"osint-link",size:"md",body,initialFocus:".osv-picker input",actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Add link",kind:"primary"}],onAction:(id,card)=>{
if(id!=="save")return
const other=picker.value()
if(!other){error.textContent="Choose the entity to link to";error.classList.remove("is-hidden");picker.input.focus();return}
const from=reversed&&OSC_SYMMETRIC.indexOf(relation.value)<0?other:ref,to=from===ref?other:ref
card.setBusy(true)
osvCall("link_add",[osvState.targetId,from,to,relation.value,confidence.value,note.value.trim()]).then(()=>{card.close("api");osvToast("Link added");osvReload(true)}).catch((failure)=>{card.setBusy(false);error.textContent=oscErrorText(failure,"The link could not be added");error.classList.remove("is-hidden")})
}})
}
function osvMergeDialog(ref){
const entity=osvState.byRef.get(ref)
if(!entity||typeof LoyaProfileCard==="undefined")return
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return}
const label=oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label
const body=osvEl("div","osv-form")
body.appendChild(osvEl("p","osv-form-text","Merging says two records are the same "+oscType(entity.type).label.toLowerCase()+". The values, sources and links of one move into the other, and the emptied record is removed."))
const sameKind=osvState.view.entities.filter((item)=>item.ref!==ref&&oscRefParts(item.ref).kind===oscRefParts(ref).kind&&(oscRefParts(ref).kind!=="rec"||oscRefParts(item.ref).section===oscRefParts(ref).section)).map((item)=>item.ref)
const picker=osvPicker({exclude:osvState.view.entities.map((item)=>item.ref).filter((item)=>sameKind.indexOf(item)<0),type:entity.type,label:"Record to merge with",placeholder:"Find the duplicate...",onChange:()=>{error.classList.add("is-hidden");paint()}})
body.appendChild(picker.node)
const keepBox=osvEl("div","osv-merge-keep","",{role:"radiogroup","aria-label":"Record to keep"})
const option=(value,checked)=>{const row=osvEl("label","osv-radio");const input=osvEl("input","","",{type:"radio",name:"osvMergeKeep",value});input.checked=checked;row.appendChild(input);row.appendChild(osvEl("span","osv-radio-text",""));keepBox.appendChild(row);return row}
const keepThis=option("this",true),keepOther=option("other",false)
body.appendChild(keepBox)
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
body.appendChild(error)
const paint=()=>{
const other=osvState.byRef.get(picker.value())
keepThis.querySelector(".osv-radio-text").textContent="Keep "+label
keepOther.querySelector(".osv-radio-text").textContent=other?"Keep "+(oscDisplayLabel(other,osvState.reveal)||oscType(other.type).label):"Keep the other record"
keepOther.querySelector("input").disabled=!other
}
paint()
LoyaProfileCard.open({title:"Merge with another record",subtitle:label,icon:"osint-merge",size:"md",body,initialFocus:".osv-picker input",actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Merge",kind:"danger"}],onAction:(id,card)=>{
if(id!=="save")return
const other=picker.value()
if(!other){error.textContent="Choose the record to merge with";error.classList.remove("is-hidden");picker.input.focus();return}
const keepOtherOne=keepOther.querySelector("input").checked
const keep=keepOtherOne?other:ref,drop=keepOtherOne?ref:other
card.setBusy(true)
osvCall("merge",[osvState.targetId,keep,drop]).then(()=>{card.close("api");osvToast("Records merged");osvState.detailRef=keep;osvState.selected=new Set([keep]);osvReload(true)}).catch((failure)=>{card.setBusy(false);error.textContent=oscErrorText(failure,"The records could not be merged");error.classList.remove("is-hidden")})
}})
}
function osvDelete(refs){
const reason=oscManageReason(osvState.access)
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
const list=refs.filter((ref)=>osvState.byRef.has(ref))
if(!list.length)return Promise.resolve(false)
const plan=oscDeletePlan(list)
if(!plan.records.length&&!plan.values.length){osvToast(list.length===1?"This entity is kept elsewhere and cannot be deleted from the OSINT view":"These entities are kept elsewhere and cannot be deleted from the OSINT view","error");return Promise.resolve(false)}
const count=plan.records.length+plan.values.length
const first=osvState.byRef.get(list[0])
const title=count===1?"Delete \""+(oscDisplayLabel(first,osvState.reveal)||oscType(first.type).label)+"\"?":"Delete "+count+" entities?"
const body=osvEl("div","osv-confirm")
body.appendChild(osvEl("p","pf-confirm-text",(count===1?"It moves":"They move")+" to the Recycle Bin together with "+(count===1?"its":"their")+" links and can be restored from Settings."+(plan.unsupported.length?" "+oscPlural(plan.unsupported.length,"selected item")+" kept elsewhere will stay.":"")))
return osvConfirm(title,body,"Delete",true).then((yes)=>{
if(!yes)return false
return osvCall("delete",[osvState.targetId,plan.records.concat(plan.values).map((item)=>item.ref),osvState.view.target.revision]).then((result)=>{
const removed=Math.max(0,Math.floor(Number(result&&result.deleted)||0))
if(!removed){osvToast("Nothing was deleted, the profile changed. Refreshing.","error");osvReload(false);return false}
osvToast((removed===1?"Entity":removed+" entities")+" moved to the Recycle Bin")
osvState.selected=new Set()
if(list.indexOf(osvState.detailRef)>=0){osvState.detailRef="";osvState.detail=null}
osvReload(true)
return true
}).catch((error)=>{osvFail(error,"The delete failed");if(/changed meanwhile/.test(oscErrorText(error,"")))osvReload(false);return false})
})
}
function osvDetailStudio(side,ref,entity,reason){if(typeof ossDetailSections==="function")ossDetailSections(side,ref,entity,reason)}
