function osvReviewItems(tab){
const review=osvState.review
return (tab||review.tab)==="held"?review.held:orcFromEntities(osvState.view?osvState.view.entities:[])
}
function osvReviewToggle(force,silent){
const review=osvState.review
const open=force===undefined?!review.open:!!force
if(open===review.open)return
review.open=open
if(osvState.root)osvState.root.classList.toggle("has-review",open)
const button=osvState.dom&&osvState.dom.head.querySelector(".osv-review-button")
if(button)button.setAttribute("aria-expanded",String(open))
if(open){
if(osvState.view&&!osvState.view.review.held&&osvState.view.review.unchecked)review.tab="unchecked"
osvReviewRender()
osvReviewLoad()
const first=osvState.dom.drawer.querySelector(".osv-drawer-tab.is-on")
if(first)first.focus()
return
}
osvReviewRender()
if(!silent&&button)button.focus()
}
function osvReviewLoad(){
const review=osvState.review
const token=osvState.token
review.loading=!review.heldLoaded
review.error=""
osvReviewRender()
return osvCall("held_list",[osvState.targetId]).then((rows)=>{
if(token!==osvState.token)return false
const list=Array.isArray(rows)?rows:rows&&Array.isArray(rows.items)?rows.items:[]
review.held=list.map(orcNormalizeHeld).filter((item)=>item.id!==undefined&&item.id!==null&&item.id!=="")
review.keepReasons=rows&&Array.isArray(rows.keep_reasons)?rows.keep_reasons:null
review.heldLoaded=true
review.loading=false
review.selected=orcPrune(review.selected,review.held.concat(osvReviewItems("unchecked")))
if(osvState.view)osvState.view.review.held=review.held.length
osvReviewRender()
osvReviewSyncButton()
return true
}).catch((error)=>{
if(token!==osvState.token)return false
review.loading=false
review.error=oscErrorText(error,"The held items could not be loaded")
osvReviewRender()
return false
})
}
function osvReviewSyncButton(){
const count=osvState.dom&&osvState.dom.head.querySelector(".osv-review-count")
if(!count||!osvState.view)return
const waiting=osvState.view.review.held+osvState.view.review.unchecked
count.textContent=String(waiting)
count.parentNode.classList.toggle("has-items",waiting>0)
}
function osvReviewReasonChip(reason,count){
const info=orcReason(reason)
return osvEl("span","osv-reason is-"+info.tone,count?info.label+" "+count:info.label,{title:info.text})
}
function osvReviewRow(item,writeReason,manageReason){
const review=osvState.review,reveal=osvState.reveal
const picked=review.selected.has(item.key)
const info=orcReason(item.reason)
const row=osvEl("li","osv-review-row"+(picked?" is-selected":""),"",{"data-key":item.key})
const label=orcItemLabel(item,reveal)
const box=osvEl("input","osv-review-pick","",{type:"checkbox","aria-label":"Select "+label})
box.checked=picked
row.appendChild(box)
const mark=osvEl("span","osv-card-mark osv-type-"+oscType(item.kind).icon)
mark.appendChild(osvIcon(osvTypeIcon(item.kind)))
row.appendChild(mark)
const main=osvEl("div","osv-review-main")
const top=osvEl("div","osv-review-top")
top.appendChild(osvEl("span","osv-review-label",label,{title:label}))
top.appendChild(osvEl("span","osv-review-type",oscType(item.kind).label))
main.appendChild(top)
const why=osvEl("div","osv-review-why")
why.appendChild(osvReviewReasonChip(item.reason))
why.appendChild(osvEl("span","osv-review-text",orcItemWhy(item)))
main.appendChild(why)
const detail=orcItemDetail(item,reveal)
if(detail)main.appendChild(osvEl("div","osv-review-details",detail))
const expiry=orcExpiryText(item,Date.now())
if(expiry)main.appendChild(osvEl("div","osv-review-expiry",expiry))
row.appendChild(main)
const actions=osvEl("div","osv-review-actions")
if(item.tab==="unchecked"){const open=osvButton("pf-icon-button","","info",{"aria-label":"Open details of "+label,title:"Open details","data-review":"open"});actions.appendChild(open)}
const keepBlock=writeReason||(item.keepable?"":"This result cannot be stored, only skipped")
const keep=osvButton("pf-icon-button osv-review-keep","","check",{"aria-label":"Keep "+label,title:keepBlock||"Keep","data-review":"keep",disabled:keepBlock?true:false})
const skip=osvButton("pf-icon-button is-danger osv-review-skip","","close",{"aria-label":"Skip "+label,title:manageReason||"Skip","data-review":"skip",disabled:manageReason?true:false})
actions.append(keep,skip)
actions.appendChild(osvButton("pf-icon-button osv-review-more","","dots",{"aria-label":"More actions for "+label,"aria-haspopup":"menu",title:"Merge into, change type","data-review":"more",disabled:writeReason||!item.keepable?true:false}))
row.appendChild(actions)
return row
}
function osvReviewRender(){
const drawer=osvState.dom&&osvState.dom.drawer
if(!drawer)return
const review=osvState.review
const keepScroll=drawer.querySelector(".osv-drawer-body")?drawer.querySelector(".osv-drawer-body").scrollTop:0
const heldFocus=document.activeElement&&drawer.contains(document.activeElement)?[document.activeElement.dataset.review||document.activeElement.dataset.tab||document.activeElement.className,(document.activeElement.closest("[data-key],[data-group]")||{dataset:{}}).dataset]:null
osvClear(drawer)
drawer.classList.toggle("is-hidden",!review.open)
if(!review.open||!osvState.view)return
const writeReason=oscWriteReason(osvState.access),manageReason=oscManageReason(osvState.access)
const held=osvReviewItems("held"),unchecked=osvReviewItems("unchecked")
const items=review.tab==="held"?held:unchecked
review.selected=orcPrune(review.selected,items)
drawer.setAttribute("aria-labelledby","osvDrawerTitle")
const head=osvEl("header","osv-drawer-head")
head.appendChild(osvIcon("osint-review"))
const titles=osvEl("div","osv-side-titles")
titles.appendChild(osvEl("h3","osv-side-title","Review",{id:"osvDrawerTitle"}))
titles.appendChild(osvEl("div","osv-side-sub","Decide what stays in the profile"))
head.appendChild(titles)
const close=osvButton("pf-icon-button osv-drawer-close","","close",{"aria-label":"Close review",title:"Close (Esc)","data-review":"close"})
head.appendChild(close)
drawer.appendChild(head)
const tabs=osvEl("div","osv-drawer-tabs","",{role:"tablist","aria-label":"Review lists"})
ORC_TABS.forEach((tab)=>{const on=tab.id===review.tab;const count=tab.id==="held"?(review.heldLoaded?held.length:osvState.view.review.held):unchecked.length;const button=osvEl("button","osv-drawer-tab"+(on?" is-on":""),"",{type:"button",role:"tab","aria-selected":String(on),tabindex:on?"0":"-1","data-tab":tab.id});button.appendChild(osvEl("span","",tab.label));button.appendChild(osvEl("span","osv-rail-count",String(count)));tabs.appendChild(button)})
drawer.appendChild(tabs)
drawer.appendChild(osvEl("p","osv-drawer-hint",review.tab==="held"?"Held results are not stored. Keep moves a result into the profile, Skip discards it. Held results expire on their own.":"These results are stored but not confirmed. Keep marks them as checked, Skip removes them from the profile."))
const bar=osvEl("div","osv-drawer-bar","",{role:"toolbar","aria-label":"Actions for the selected items"})
const all=osvEl("input","osv-review-all","",{type:"checkbox","aria-label":"Select every item in this list"})
const picked=items.filter((item)=>review.selected.has(item.key)).length
all.checked=items.length>0&&picked===items.length
all.indeterminate=picked>0&&picked<items.length
all.disabled=!items.length
bar.appendChild(all)
bar.appendChild(osvEl("span","osv-drawer-picked",picked?picked+" selected":oscPlural(items.length,"item")))
bar.appendChild(osvEl("span","osv-spacer"))
bar.appendChild(osvButton("pf-button pf-button-primary","Keep","check",{"data-review":"keep-selected",disabled:!picked||writeReason||review.busy?true:false,title:writeReason||false}))
bar.appendChild(osvButton("pf-button","Skip","close",{"data-review":"skip-selected",disabled:!picked||manageReason||review.busy?true:false,title:manageReason||false}))
drawer.appendChild(bar)
const body=osvEl("div","osv-drawer-body")
if(review.tab==="held"&&review.loading)for(let index=0;index<4;index++)body.appendChild(osvEl("div","pf-skeleton osv-skeleton-row"))
else if(review.tab==="held"&&review.error)body.appendChild(osvEmpty("warning","Could not load the held items",review.error,[{label:"Try again",primary:true,run:()=>osvReviewLoad()}]))
else if(!items.length)body.appendChild(osvEmpty("check",review.tab==="held"?"Nothing is held":"Nothing is waiting for review",review.tab==="held"?"Personal, out of scope and conflicting results from tools show up here.":"Every stored result has been checked.",[]))
else orcGroups(items,Date.now()).forEach((group)=>{
const section=osvEl("section","osv-review-group","",{"data-group":group.key,"aria-label":group.label})
const groupHead=osvEl("div","osv-review-group-head")
const state=orcGroupState(group,review.selected)
const groupBox=osvEl("input","osv-review-group-pick","",{type:"checkbox","aria-label":"Select every item of "+group.label})
groupBox.checked=state==="all"
groupBox.indeterminate=state==="some"
groupHead.appendChild(groupBox)
groupHead.appendChild(osvSourceBadges([group.source],1))
const groupTitles=osvEl("div","osv-review-group-titles")
groupTitles.appendChild(osvEl("span","osv-review-group-title",group.label))
groupTitles.appendChild(osvEl("span","osv-review-group-sub",oscPlural(group.items.length,"item")+(group.when?", "+group.when:"")))
groupHead.appendChild(groupTitles)
groupHead.appendChild(osvButton("pf-button osv-review-group-keep","Keep all","check",{"data-review":"keep-group",disabled:writeReason||review.busy?true:false,title:writeReason||"Keep every item of this import"}))
groupHead.appendChild(osvButton("pf-button osv-review-group-skip","Skip all","close",{"data-review":"skip-group",disabled:manageReason||review.busy?true:false,title:manageReason||"Skip every item of this import"}))
section.appendChild(groupHead)
const reasons=osvEl("div","osv-review-reasons")
group.reasons.forEach((reason)=>reasons.appendChild(osvReviewReasonChip(reason.id,reason.count)))
section.appendChild(reasons)
const list=osvEl("ul","osv-review-list")
group.items.slice(0,200).forEach((item)=>list.appendChild(osvReviewRow(item,writeReason,manageReason)))
section.appendChild(list)
if(group.items.length>200)section.appendChild(osvEl("p","osv-field-more","and "+(group.items.length-200)+" more. Keep all and Skip all cover them too."))
body.appendChild(section)
})
drawer.appendChild(body)
body.scrollTop=keepScroll
drawer.onclick=osvReviewClick
drawer.onchange=osvReviewChange
tabs.onkeydown=(event)=>{if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft")return;event.preventDefault();osvReviewSetTab(review.tab==="held"?"unchecked":"held")}
if(heldFocus){
const scope=heldFocus[1].key?Array.from(drawer.querySelectorAll("[data-key]")).find((node)=>node.dataset.key===heldFocus[1].key):heldFocus[1].group?Array.from(drawer.querySelectorAll("[data-group]")).find((node)=>node.dataset.group===heldFocus[1].group):drawer
const again=scope?Array.from(scope.querySelectorAll("button,input")).find((node)=>!node.disabled&&(node.dataset.review===heldFocus[0]||node.dataset.tab===heldFocus[0]||node.className===heldFocus[0])):null
if(again)again.focus()
else{const fallback=drawer.querySelector(".osv-drawer-tab.is-on");if(fallback)fallback.focus()}
}
}
function osvReviewSetTab(tab){
osvState.review.tab=tab==="unchecked"?"unchecked":"held"
osvState.review.selected=new Set()
osvReviewRender()
const button=osvState.dom.drawer.querySelector(".osv-drawer-tab.is-on")
if(button)button.focus()
}
function osvReviewGroupItems(node){
const section=node.closest("[data-group]")
if(!section)return []
const group=orcGroups(osvReviewItems(),Date.now()).find((item)=>item.key===section.dataset.group)
return group?group.items:[]
}
function osvReviewChange(event){
const review=osvState.review,target=event.target
if(target.classList.contains("osv-review-all"))review.selected=orcSetMany(review.selected,orcKeys(osvReviewItems()),target.checked)
else if(target.classList.contains("osv-review-group-pick"))review.selected=orcSetMany(review.selected,orcKeys(osvReviewGroupItems(target)),target.checked)
else if(target.classList.contains("osv-review-pick")){const row=target.closest("[data-key]");review.selected=orcSetMany(review.selected,[row.dataset.key],target.checked)}
else return
osvReviewRender()
}
function osvReviewClick(event){
const tab=event.target.closest("[data-tab]")
if(tab){osvReviewSetTab(tab.dataset.tab);return}
const button=event.target.closest("[data-review]")
if(!button||button.disabled)return
const id=button.dataset.review,review=osvState.review
if(id==="close"){osvReviewToggle(false);return}
const row=button.closest("[data-key]")
if(id==="open"&&row){const item=osvReviewItems().find((entry)=>entry.key===row.dataset.key);if(item&&item.ref){osvSelectOnly(item.ref);osvDetailOpen(item.ref,true)}return}
if((id==="keep"||id==="skip")&&row){osvReviewDecide([row.dataset.key],id);return}
if(id==="more"&&row){const item=osvReviewItems().find((entry)=>entry.key===row.dataset.key);if(item)osvReviewMore(button,item);return}
if(id==="keep-selected"||id==="skip-selected"){osvReviewDecide(Array.from(review.selected),id.split("-")[0]);return}
if(id==="keep-group"||id==="skip-group")osvReviewDecide(orcKeys(osvReviewGroupItems(button)),id.split("-")[0])
}
function osvReviewMore(anchor,item){
const reason=oscWriteReason(osvState.access)
const targets=orcMergeTargets(item,osvState.view?osvState.view.entities:[])
const types=orcRetypeTypes(item)
const items=[{title:orcItemLabel(item,osvState.reveal)},{id:"merge",label:"Merge into...",icon:"osint-merge",disabled:!!reason||!targets.length,reason:reason||(targets.length?"":"Nothing in the profile can take this result")}]
if(item.tab==="held")items.push({id:"retype",label:"Change type...",icon:"osint-filter",disabled:!!reason||!types.length,reason:reason||(types.length?"":"This result cannot change its type")})
osvMenu(anchor,items,"More review actions",(id)=>{
if(id==="merge")osvReviewMergeInto(item)
if(id==="retype")setTimeout(()=>{const again=osvState.dom&&Array.from(osvState.dom.drawer.querySelectorAll("[data-key]")).find((node)=>node.dataset.key===item.key);osvReviewRetype(again?again.querySelector(".osv-review-more"):anchor,item)},0)
})
}
function osvReviewRetype(anchor,item){
const types=orcRetypeTypes(item)
if(!types.length||!anchor||!document.contains(anchor))return
osvMenu(anchor,[{title:"It is a "+oscType(item.kind).label.toLowerCase()+" now. Change it to:"}].concat(types.map((type)=>({id:type.id,label:type.label,icon:"osint-"+type.icon}))),"Change type",(type)=>{
const review=osvState.review
if(review.busy)return
review.busy=true
osvReviewRender()
osvCall("review_retype",[osvState.targetId,item.id,type]).then(()=>{
review.busy=false
osvToast("Type changed to "+oscType(type).label.toLowerCase()+". It is still held: keep it to store it.")
return osvReviewLoad()
}).catch((error)=>{review.busy=false;osvReviewRender();osvFail(error,"The type could not be changed")})
})
}
function osvReviewMergeInto(item){
if(typeof LoyaProfileCard==="undefined")return
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return}
const targets=orcMergeTargets(item,osvState.view.entities)
if(!targets.length){osvToast("Nothing in the profile can take this result","error");return}
const label=orcItemLabel(item,osvState.reveal)
const body=osvEl("div","osv-form")
body.appendChild(osvEl("p","osv-form-text",item.tab==="held"?"The held result is stored inside the record you choose, not as an entity of its own.":"The unchecked result is merged into the one you choose. Its values, sources and links move over and the emptied one is removed."))
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
const picker=osvPicker({exclude:osvState.view.entities.map((entity)=>entity.ref).filter((ref)=>targets.indexOf(ref)<0),label:"Entity to merge into",placeholder:"Find the entity to merge into...",onChange:()=>error.classList.add("is-hidden")})
body.append(picker.node,error)
LoyaProfileCard.open({title:"Merge into",subtitle:label,icon:"osint-merge",size:"md",body,initialFocus:".osv-picker input",actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Merge",kind:"primary"}],onAction:(id,card)=>{
if(id!=="save")return
const into=picker.value()
if(!into){error.textContent="Choose the entity to merge into";error.classList.remove("is-hidden");picker.input.focus();return}
const ask=orcNeedsReason([item],"merge")?osvReviewAskReason([item]).then((answer)=>answer||null):Promise.resolve("")
ask.then((keepReason)=>{
if(keepReason===null)return
card.setBusy(true)
osvCall("review_decide",[osvState.targetId,[item.id],"merge",keepReason,into]).then((result)=>{
card.close("api")
osvState.review.selected=orcSetMany(osvState.review.selected,[item.key],false)
osvToast(orcResultText(result,"merge",1),result&&(Number(result.not_keepable)||Number(result.missing))?"warning":undefined)
osvReload(true)
}).catch((failure)=>{card.setBusy(false);error.textContent=oscErrorText(failure,"The result could not be merged");error.classList.remove("is-hidden")})
})
}})
}
function osvReviewAskReason(items){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve("")
return new Promise((resolve)=>{
const body=osvEl("div","osv-form")
const personal=items.filter((item)=>item.reason==="personal").length,outside=items.filter((item)=>item.reason==="out_of_scope").length
body.appendChild(osvEl("p","osv-form-text",(personal?oscPlural(personal,"item")+" with personal data":"")+(personal&&outside?" and ":"")+(outside?oscPlural(outside,"item")+" outside the scope":"")+" will be stored in the profile. Choose why. The category and the count go to the audit log, never the values."))
const group=osvEl("div","osv-merge-keep","",{role:"radiogroup","aria-label":"Reason to keep"})
orcKeepReasons(osvState.review.keepReasons).forEach((reason)=>{const row=osvEl("label","osv-radio");row.appendChild(osvEl("input","","",{type:"radio",name:"osvKeepReason",value:reason.id}));row.appendChild(osvEl("span","osv-radio-text",reason.label));group.appendChild(row)})
body.appendChild(group)
const error=osvEl("p","osv-form-error is-hidden","Choose a reason",{role:"alert"})
body.appendChild(error)
let answer=""
LoyaProfileCard.open({title:"Why keep this data?",icon:"osint-review",size:"sm",body,actions:[{id:"cancel",label:"Cancel"},{id:"keep",label:"Keep",kind:"primary"}],onAction:(id,card)=>{
if(id!=="keep")return
const chosen=group.querySelector("input:checked")
if(!chosen){error.classList.remove("is-hidden");return}
answer=chosen.value
card.close("api")
},onClose:()=>resolve(answer)})
})
}
function osvReviewDecide(keys,action){
const review=osvState.review
const writeReason=action==="skip"?oscManageReason(osvState.access):oscWriteReason(osvState.access)
if(writeReason){osvToast(writeReason,"error");return Promise.resolve(false)}
if(review.busy)return Promise.resolve(false)
const items=osvReviewItems()
const wanted=new Set(keys)
const picked=items.filter((item)=>wanted.has(item.key)&&(action==="skip"||item.keepable))
if(!picked.length){osvToast("These results cannot be stored, only skipped","error");return Promise.resolve(false)}
const tab=review.tab
let ask=Promise.resolve("")
if(orcNeedsReason(picked,action))ask=osvReviewAskReason(picked).then((reason)=>reason||null)
else if(action==="skip"&&picked.length>1){const body=osvEl("div","osv-confirm");body.appendChild(osvEl("p","pf-confirm-text",tab==="held"?"Skipped results are discarded and cannot be brought back.":"Skipped results are removed from the profile."));ask=osvConfirm("Skip "+picked.length+" items?",body,"Skip",true).then((yes)=>yes?"":null)}
return ask.then((reason)=>{
if(reason===null)return false
const decision=orcDecision(items,keys,action,reason)
if(!decision.ok){osvToast(decision.error,"error");return false}
review.busy=true
osvReviewRender()
return osvCall("review_decide",[osvState.targetId,decision.ids,decision.action,decision.reason]).then((result)=>{
review.busy=false
review.selected=orcSetMany(review.selected,keys,false)
osvToast(orcResultText(result,action,decision.count),result&&(Number(result.not_keepable)||Number(result.missing))?"warning":undefined)
return osvReload(true)
}).catch((error)=>{review.busy=false;osvReviewRender();osvFail(error,"The decision could not be saved");return false})
})
}
