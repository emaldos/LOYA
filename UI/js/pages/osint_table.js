const osvTable={rows:[],pager:null,pickAll:null}
function osvHostChips(entity){
const detail=entity.host||entity.detail||null
const chips=[]
if(!detail)return chips
const make=(tone,text,title)=>{const chip=osvEl("span","osv-chip is-"+tone,"",{title:title||false});chip.appendChild(osvEl("span","",text));chips.push(chip)}
if(detail.owned)make("owned",detail.admin?"Owned, admin":"Owned","A credential works on this host")
if(detail.severity)make("severity-"+String(detail.severity).replace(/[^a-z]/g,""),String(detail.severity),entity.type==="finding"?"Severity":"Worst finding on this host")
if(entity.type==="credential"&&detail.verified)make("ok","Verified","")
return chips
}
function osvTableRefs(){return osvTable.rows.map((entity)=>entity.ref)}
function osvTableCell(entity,column){
const cell=osvEl("td","osv-td osv-td-"+column.id)
const reveal=osvState.reveal
if(column.id==="type"){const box=osvEl("span","osv-type-tag");box.appendChild(osvIcon(osvTypeIcon(entity.type)));box.appendChild(osvEl("span","",oscType(entity.type).label));cell.appendChild(box)}
else if(column.id==="label"){const text=oscDisplayLabel(entity,reveal)||oscType(entity.type).label;const button=osvEl("button","osv-td-open",text,{type:"button",title:text,tabindex:"-1"});cell.appendChild(button);if(entity.loot){const chip=osvEl("span","osv-chip is-loot","",{title:oscPlural(entity.loot,"credential")+" in Loot"});chip.appendChild(osvIcon("lock"));chip.appendChild(osvEl("span","",String(entity.loot)));cell.appendChild(chip)}osvHostChips(entity).forEach((chip)=>cell.appendChild(chip))}
else if(column.id==="key"){const fields=osvKeyFields(entity,1);if(fields.length){cell.appendChild(osvEl("span","osv-td-key",fields[0].label));cell.appendChild(osvEl("span","osv-td-value",fields[0].value,{title:fields[0].value}))}}
else if(column.id==="sources")cell.appendChild(osvSourceBadges(entity.sources,2))
else if(column.id==="confidence"){if(entity.extra)cell.appendChild(osvEl("span","osv-td-checked","Not rated",{title:"Confidence is kept for OSINT data only"}));else cell.appendChild(osvConfidenceDot(entity.confidence,true))}
else if(column.id==="first_seen"||column.id==="last_seen")cell.textContent=oscFormatDate(entity[column.id],Date.now())
else if(column.id==="review"){if(entity.extra)cell.appendChild(osvEl("span","osv-td-checked",""));else if(entity.review){const chip=osvEl("span","osv-chip is-review");chip.appendChild(osvIcon("osint-review"));chip.appendChild(osvEl("span","","Review"));cell.appendChild(chip)}else cell.appendChild(osvEl("span","osv-td-checked","Checked"))}
return cell
}
function osvTableRender(host,tools){
const columns=osvState.columns.filter((column)=>column.shown)
const sorted=oscSort(osvState.filtered,osvState.sort.key,osvState.sort.direction)
const slice=typeof LoyaPager!=="undefined"?LoyaPager.slice(sorted,osvState.page,osvState.pageSize):{rows:sorted.slice(0,osvState.pageSize),page:0,pages:1}
osvState.page=slice.page
osvTable.rows=slice.rows
const chooser=osvButton("pf-chip osv-columns","Columns","osint-columns",{"aria-haspopup":"menu"})
chooser.addEventListener("click",()=>osvTableColumnsMenu(chooser))
tools.appendChild(chooser)
const wrap=osvEl("div","osv-table-wrap")
const table=osvEl("table","osv-table","",{role:"grid","aria-label":"Entities","aria-multiselectable":"true","aria-rowcount":String(sorted.length)})
const headRow=osvEl("tr")
const pickCell=osvEl("th","osv-th osv-th-pick","",{scope:"col"})
const pickAll=osvEl("input","osv-pick-all","",{type:"checkbox","aria-label":"Select every item on this page"})
pickCell.appendChild(pickAll)
headRow.appendChild(pickCell)
osvTable.pickAll=pickAll
columns.forEach((column)=>{
const active=osvState.sort.key===column.id
const th=osvEl("th","osv-th osv-th-"+column.id,"",{scope:"col","aria-sort":active?(osvState.sort.direction==="asc"?"ascending":"descending"):"none"})
const button=osvButton("pf-sort"+(active?" is-active":"")+(active&&osvState.sort.direction==="asc"?" is-asc":""),column.label,"",{"data-sort":column.id,title:"Sort by "+column.label.toLowerCase()})
button.appendChild(osvIcon("caret-down","pf-sort-caret"))
th.appendChild(button)
headRow.appendChild(th)
})
const head=osvEl("thead")
head.appendChild(headRow)
table.appendChild(head)
const body=osvEl("tbody")
slice.rows.forEach((entity)=>{
const selected=osvState.selected.has(entity.ref)
const row=osvEl("tr","osv-row"+(selected?" is-selected":"")+(entity.ref===osvState.detailRef?" is-open":"")+(entity.review?" needs-review":""),"",{"aria-selected":String(selected),tabindex:"-1","data-ref":entity.ref})
const pick=osvEl("td","osv-td osv-td-pick")
const box=osvEl("input","osv-pick","",{type:"checkbox","aria-label":"Select "+(oscDisplayLabel(entity,osvState.reveal)||oscType(entity.type).label),tabindex:"-1"})
box.checked=selected
pick.appendChild(box)
row.appendChild(pick)
columns.forEach((column)=>row.appendChild(osvTableCell(entity,column)))
osvRegisterNode(entity.ref,row)
body.appendChild(row)
})
table.appendChild(body)
wrap.appendChild(table)
host.appendChild(wrap)
const pagerHost=osvEl("div","osv-pager")
host.appendChild(pagerHost)
if(typeof LoyaPager!=="undefined"){
osvTable.pager=LoyaPager.create(pagerHost,{size:osvState.pageSize,sizes:[25,50,100,200],onPage:(page)=>{osvState.page=page;osvRenderPane();osvFocusFirst()},onSize:(size)=>{osvState.pageSize=size;osvState.page=0;osvRenderPane()}})
osvTable.pager.update({page:slice.page,pages:slice.pages,size:osvState.pageSize,label:oscPlural(sorted.length,"item")})
}
const first=osvState.focusRef&&osvState.nodes.has(osvState.focusRef)?osvState.nodes.get(osvState.focusRef):osvState.nodes.values().next().value
if(first)first.tabIndex=0
osvTableSyncHead()
head.addEventListener("click",(event)=>{
const button=event.target.closest("[data-sort]")
if(!button)return
const key=button.dataset.sort
osvState.sort=osvState.sort.key===key?{key,direction:osvState.sort.direction==="asc"?"desc":"asc"}:{key,direction:key==="last_seen"||key==="first_seen"||key==="confidence"||key==="review"?"desc":"asc"}
osvState.page=0
osvRenderPane()
const again=osvState.dom.panes.querySelector('[data-sort="'+key+'"]')
if(again)again.focus()
})
pickAll.addEventListener("change",()=>{
const refs=osvTableRefs()
const next=new Set(osvState.selected)
refs.forEach((ref)=>{if(pickAll.checked)next.add(ref);else next.delete(ref)})
osvState.selected=next
osvSyncSelection()
})
body.addEventListener("click",(event)=>{
const row=event.target.closest(".osv-row")
if(!row)return
const ref=row.dataset.ref
if(event.target.classList.contains("osv-pick")){osvFocusRef(ref);osvPick(ref,event.shiftKey?"range":"toggle");return}
osvFocusRef(ref)
osvActivate(ref,event)
})
body.addEventListener("contextmenu",(event)=>{
const row=event.target.closest(".osv-row")
if(!row)return
event.preventDefault()
if(!osvState.selected.has(row.dataset.ref))osvPick(row.dataset.ref,"single")
osvEntityMenu(row.querySelector(".osv-td-open")||row,row.dataset.ref)
})
body.addEventListener("keydown",(event)=>{
const row=event.target.closest(".osv-row")
if(!row)return
const key=event.key
if(key==="ArrowDown"||key==="ArrowUp"||key==="Home"||key==="End"){
event.preventDefault()
const refs=osvTableRefs(),position=refs.indexOf(row.dataset.ref)
const next=key==="Home"?refs[0]:key==="End"?refs[refs.length-1]:refs[Math.max(0,Math.min(refs.length-1,position+(key==="ArrowDown"?1:-1)))]
osvFocusRef(next)
if(event.shiftKey)osvPick(next,"range")
return
}
if(key==="Enter"){event.preventDefault();event.stopPropagation();osvPick(row.dataset.ref,"single");osvDetailOpen(row.dataset.ref,true);return}
if(key===" "){event.preventDefault();osvPick(row.dataset.ref,"toggle");return}
if(key==="ContextMenu"||(key==="F10"&&event.shiftKey)){event.preventDefault();if(!osvState.selected.has(row.dataset.ref))osvPick(row.dataset.ref,"single");osvEntityMenu(row.querySelector(".osv-td-open")||row,row.dataset.ref)}
})
}
function osvTableSyncHead(){
const box=osvTable.pickAll
if(!box||!document.contains(box))return
const refs=osvTableRefs(),picked=refs.filter((ref)=>osvState.selected.has(ref)).length
box.checked=refs.length>0&&picked===refs.length
box.indeterminate=picked>0&&picked<refs.length
}
function osvTableColumnsMenu(anchor){
const items=[{title:"Columns"}].concat(osvState.columns.filter((column)=>!column.locked).map((column)=>({id:column.id,label:column.label,icon:column.shown?"check":"",checked:column.shown})))
osvMenu(anchor,items,"Columns",(id)=>{
const shown=osvState.columns.filter((column)=>column.shown&&column.id!==id).map((column)=>column.id)
if(!osvState.columns.find((column)=>column.id===id).shown)shown.push(id)
osvState.columns=oscNormalizeColumns(shown)
if(!osvState.columns.some((column)=>column.shown&&column.id===osvState.sort.key))osvState.sort={key:"label",direction:"asc"}
osvRenderPane()
const again=osvState.dom.tools.querySelector(".osv-columns")
if(again)again.focus()
})
}
