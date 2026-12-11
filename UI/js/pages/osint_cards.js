function osvCard(entity){
const reveal=osvState.reveal
const selected=osvState.selected.has(entity.ref)
const card=osvEl("div","osv-card is-"+oscConfidence(entity.confidence).id+(selected?" is-selected":"")+(entity.ref===osvState.detailRef?" is-open":"")+(entity.review?" needs-review":""),"",{role:"option","aria-selected":String(selected),tabindex:"-1","data-ref":entity.ref})
const head=osvEl("div","osv-card-head")
const mark=osvEl("span","osv-card-mark osv-type-"+oscType(entity.type).icon)
mark.appendChild(osvIcon(osvTypeIcon(entity.type)))
head.appendChild(mark)
const label=oscDisplayLabel(entity,reveal)
const titles=osvEl("div","osv-card-titles")
titles.appendChild(osvEl("div","osv-card-label",label||oscType(entity.type).label,{title:label||false}))
titles.appendChild(osvEl("div","osv-card-type",oscType(entity.type).label))
head.appendChild(titles)
head.appendChild(osvConfidenceDot(entity.confidence,false))
card.appendChild(head)
const fields=osvEl("div","osv-card-fields")
osvKeyFields(entity,2).forEach((field)=>{const row=osvEl("div","osv-card-field");row.appendChild(osvEl("span","osv-card-key",field.label));row.appendChild(osvEl("span","osv-card-value",field.value,{title:field.value}));fields.appendChild(row)})
card.appendChild(fields)
const foot=osvEl("div","osv-card-foot")
foot.appendChild(osvSourceBadges(entity.sources,2))
if(entity.review){const chip=osvEl("span","osv-chip is-review");chip.appendChild(osvIcon("osint-review"));chip.appendChild(osvEl("span","","Review"));foot.appendChild(chip)}
if(entity.loot){const chip=osvEl("span","osv-chip is-loot","",{title:oscPlural(entity.loot,"credential")+" in Loot. The secret is never shown here."});chip.appendChild(osvIcon("lock"));chip.appendChild(osvEl("span","",String(entity.loot)));foot.appendChild(chip)}
card.appendChild(foot)
card.appendChild(osvEl("div","osv-card-seen",oscSeenText(entity,Date.now())))
return card
}
function osvCardsRender(host){
const keep=osvState.cardsScroll||0
const scroller=osvEl("div","osv-cards","",{role:"listbox","aria-multiselectable":"true","aria-label":"Entities by type"})
const groups=oscGroup(osvState.filtered)
groups.forEach((group)=>{
const section=osvEl("section","osv-group","",{role:"group","aria-label":group.label})
const head=osvEl("div","osv-group-head")
head.appendChild(osvIcon("osint-"+group.icon))
head.appendChild(osvEl("h3","osv-group-title",group.label))
head.appendChild(osvEl("span","osv-group-count",String(group.items.length)))
if(group.review){const chip=osvEl("span","osv-chip is-review");chip.appendChild(osvIcon("osint-review"));chip.appendChild(osvEl("span","",group.review+" to review"));head.appendChild(chip)}
section.appendChild(head)
const grid=osvEl("div","osv-grid")
const slice=oscGroupSlice(group,osvState.shown[group.type])
slice.items.forEach((entity)=>{const card=osvCard(entity);osvRegisterNode(entity.ref,card);grid.appendChild(card)})
section.appendChild(grid)
if(slice.more){
const more=osvButton("pf-button osv-more","Show "+Math.min(slice.more,OSC_CARD_STEP*2)+" more of "+slice.more,"",{"data-more":group.type})
section.appendChild(more)
}
scroller.appendChild(section)
})
host.appendChild(scroller)
const first=osvState.focusRef&&osvState.nodes.has(osvState.focusRef)?osvState.nodes.get(osvState.focusRef):osvState.nodes.values().next().value
if(first)first.tabIndex=0
scroller.scrollTop=keep
scroller.addEventListener("scroll",()=>{osvState.cardsScroll=scroller.scrollTop},{passive:true})
scroller.addEventListener("click",(event)=>{
const more=event.target.closest("[data-more]")
if(more){const type=more.dataset.more;const last=Array.from(osvState.nodes.keys()).filter((ref)=>osvState.byRef.get(ref).type===type).pop();osvState.shown[type]=Math.max(OSC_CARD_STEP,Number(osvState.shown[type])||OSC_CARD_STEP)+OSC_CARD_STEP*2;osvState.focusRef=last||osvState.focusRef;osvRenderPane();osvFocusFirst();return}
const card=event.target.closest(".osv-card")
if(!card)return
osvFocusRef(card.dataset.ref)
osvActivate(card.dataset.ref,event)
})
scroller.addEventListener("contextmenu",(event)=>{
const card=event.target.closest(".osv-card")
if(!card)return
event.preventDefault()
if(!osvState.selected.has(card.dataset.ref))osvPick(card.dataset.ref,"single")
osvEntityMenu(card,card.dataset.ref)
})
scroller.addEventListener("keydown",(event)=>osvCardsKeydown(event,scroller))
}
function osvCardsNeighbor(current,direction){
const nodes=Array.from(osvState.nodes.values())
const position=nodes.indexOf(current)
if(direction==="next")return nodes[Math.min(nodes.length-1,position+1)]
if(direction==="previous")return nodes[Math.max(0,position-1)]
const here=current.getBoundingClientRect()
let best=null,bestGap=Infinity,bestOffset=Infinity
const step=direction==="down"?1:-1
for(let index=position+step;index>=0&&index<nodes.length;index+=step){
const rect=nodes[index].getBoundingClientRect()
const gap=direction==="down"?rect.top-here.top:here.top-rect.top
if(gap<4)continue
if(gap>bestGap+4)break
const offset=Math.abs(rect.left-here.left)
if(gap<bestGap-4||offset<bestOffset){best=nodes[index];bestGap=Math.min(bestGap,gap);bestOffset=offset}
}
return best||current
}
function osvCardsKeydown(event,scroller){
const card=event.target.closest(".osv-card")
if(!card||!scroller.contains(card))return
const key=event.key
const moves={ArrowRight:"next",ArrowLeft:"previous",ArrowDown:"down",ArrowUp:"up"}
if(moves[key]||key==="Home"||key==="End"){
event.preventDefault()
const nodes=Array.from(osvState.nodes.values())
const target=key==="Home"?nodes[0]:key==="End"?nodes[nodes.length-1]:osvCardsNeighbor(card,moves[key])
if(!target)return
osvFocusRef(target.dataset.ref)
if(event.shiftKey)osvPick(target.dataset.ref,"range")
return
}
if(key==="Enter"){event.preventDefault();event.stopPropagation();osvPick(card.dataset.ref,"single");osvDetailOpen(card.dataset.ref,true);return}
if(key===" "){event.preventDefault();osvPick(card.dataset.ref,"toggle");return}
if(key==="ContextMenu"||(key==="F10"&&event.shiftKey)){event.preventDefault();if(!osvState.selected.has(card.dataset.ref))osvPick(card.dataset.ref,"single");osvEntityMenu(card,card.dataset.ref)}
}
