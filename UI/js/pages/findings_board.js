const FindingsBoard=(()=>{
const Core=FindingsBoardCore
const SEARCH_DELAY=140
const state={view:null,parts:{},open:false,loading:false,watching:false,cards:[],reports:[],projects:[],transitions:{},filters:Core.normFilters({}),selected:new Set(),shown:{},columns:[],returnTo:false,dragIds:[],searchTimer:0,token:0,lockedProject:null,truncated:false,total:0}
function element(tag,className,textValue){
const node=document.createElement(tag)
if(className)node.className=className
if(textValue!==undefined&&textValue!==null)node.textContent=String(textValue)
return node
}
function icon(name){const node=element("i","icon "+name);node.setAttribute("aria-hidden","true");return node}
function button(className,label,iconName,title){
const node=element("button",className)
node.type="button"
if(iconName)node.appendChild(icon(iconName))
if(label)node.appendChild(element("span","",label))
if(title){node.title=title;if(!label)node.setAttribute("aria-label",title)}
return node
}
function say(message,isError){if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
function announce(message){if(state.parts.live)state.parts.live.textContent=message}
function errorText(error,fallback){return error&&error.message?String(error.message):fallback}
function reportingRoot(){return document.getElementById("rpgRoot")}
function pageActive(){const page=document.querySelector('.page[data-page="reporting"]');return !!page&&page.classList.contains("active")}
function option(select,value,label){const node=element("option","",label);node.value=String(value);select.appendChild(node);return node}
function fillSelect(select,first,rows,current){
select.textContent=""
option(select,"",first)
rows.forEach((row)=>option(select,row.value,row.label))
select.value=String(current||"")
if(select.value!==String(current||""))select.value=""
return select.value
}
function labelled(select,label){select.className="rpg-select fb-select";select.setAttribute("aria-label",label);select.title=label;return select}
function build(){
const view=element("div","fb-view")
view.id="fbView"
view.setAttribute("role","region")
view.setAttribute("aria-label","Findings board")
const head=element("div","fb-head")
const back=button("rpg-icon-btn","","icon-arrow-left","Back to the reports")
const title=element("h2","fb-title","Findings board")
const total=element("span","fb-total")
const duplicates=button("rpg-btn rpg-btn-sm","Duplicates","icon-copy","Find findings that describe the same issue and merge them")
const statusFile=button("rpg-btn rpg-btn-sm","Client status file","icon-key","Save an encrypted status file for the client")
const refresh=button("rpg-icon-btn","","icon-refresh","Reload the board")
head.append(back,title,total,duplicates,statusFile,refresh)
const filters=element("div","fb-filters")
filters.setAttribute("role","search")
const searchWrap=element("div","rpg-search fb-search")
const search=element("input")
search.type="text";search.dir="auto";search.placeholder="Search findings...";search.autocomplete="off";search.spellcheck=false;search.maxLength=200
search.setAttribute("aria-label","Search findings")
searchWrap.append(icon("icon-search"),search)
const project=labelled(element("select"),"Filter by project")
const report=labelled(element("select"),"Filter by report")
const severity=labelled(element("select"),"Filter by severity")
const target=labelled(element("select"),"Filter by target")
const sort=labelled(element("select"),"Sort inside the columns")
Core.SORTS.forEach((key)=>option(sort,key,Core.SORT_LABELS[key]))
const clear=button("rpg-btn rpg-btn-sm fb-clear","Clear filters","icon-close")
filters.append(searchWrap,project,report,severity,target,sort,clear)
const bulk=element("div","fb-bulk hidden")
bulk.setAttribute("role","toolbar")
bulk.setAttribute("aria-label","Selected findings")
const bulkCount=element("span","fb-bulk-count")
const bulkMove=button("rpg-btn rpg-btn-sm rpg-btn-primary","Move to...","icon-board-columns")
bulkMove.setAttribute("aria-haspopup","menu")
const bulkAll=button("rpg-btn rpg-btn-sm","Select all shown")
const bulkNone=button("rpg-btn rpg-btn-sm","Clear selection")
bulk.append(bulkCount,bulkMove,bulkAll,bulkNone)
const note=element("div","fb-note hidden")
const columns=element("div","fb-columns")
const live=element("div","fb-live")
live.setAttribute("aria-live","polite")
view.append(head,filters,bulk,note,columns,live)
state.view=view
state.parts={back,total,refresh,search,project,report,severity,target,sort,clear,bulk,bulkCount,bulkMove,bulkAll,bulkNone,note,columns,live}
back.addEventListener("click",close)
duplicates.addEventListener("click",openDuplicates)
statusFile.addEventListener("click",openStatusFile)
refresh.addEventListener("click",()=>load(true))
search.addEventListener("input",()=>{clearTimeout(state.searchTimer);state.searchTimer=setTimeout(()=>setFilter("query",search.value),SEARCH_DELAY)})
search.addEventListener("keydown",(event)=>{
if(event.key==="Escape"&&search.value){event.stopPropagation();search.value="";setFilter("query","")}
else if(event.key==="Enter"){clearTimeout(state.searchTimer);setFilter("query",search.value)}
else if(event.key==="ArrowDown"){const first=columns.querySelector(".fb-card");if(first){event.preventDefault();first.focus()}}
})
project.addEventListener("change",()=>{state.filters.report=0;state.filters.target="";setFilter("project",project.value)})
report.addEventListener("change",()=>setFilter("report",Number(report.value)||0))
severity.addEventListener("change",()=>setFilter("severity",severity.value))
target.addEventListener("change",()=>setFilter("target",target.value))
sort.addEventListener("change",()=>setFilter("sort",sort.value))
clear.addEventListener("click",clearFilters)
bulkMove.addEventListener("click",(event)=>openMoveMenu(selectedCards(),bulkMove,event.detail===0))
bulkAll.addEventListener("click",selectAllShown)
bulkNone.addEventListener("click",()=>{state.selected=new Set();render();announce("Selection cleared")})
columns.addEventListener("click",onClick)
columns.addEventListener("change",onChange)
columns.addEventListener("keydown",onKeydown)
columns.addEventListener("contextmenu",onContextMenu)
columns.addEventListener("dragstart",onDragStart)
columns.addEventListener("dragend",clearDrag)
columns.addEventListener("dragover",onDragOver)
columns.addEventListener("dragleave",onDragLeave)
columns.addEventListener("drop",onDrop)
return view
}
function watchReporting(){
if(state.watching)return
state.watching=true
const list=document.getElementById("rpgListView")
if(list&&typeof MutationObserver!=="undefined")new MutationObserver(()=>{if(state.returnTo&&!state.open&&!list.classList.contains("hidden"))show(true)}).observe(list,{attributes:true,attributeFilter:["class"]})
document.addEventListener("loya:page-shown",(event)=>{if(state.open&&event.detail&&event.detail.page==="reporting"&&!event.detail.first)load(false)})
}
function mount(){
const root=reportingRoot()
if(!root)return false
if(!state.view)build()
if(state.view.parentNode!==root)root.appendChild(state.view)
watchReporting()
return true
}
function show(reload){
if(!mount())return
state.open=true
state.returnTo=false
reportingRoot().classList.add("fb-open")
syncFilterControls()
render()
if(reload)load(false)
}
function hide(){
state.open=false
const root=reportingRoot()
if(root)root.classList.remove("fb-open")
if(typeof rpgCloseMenu==="function")rpgCloseMenu()
}
function close(){
state.returnTo=false
state.selected=new Set()
hide()
if(window.Reporting&&typeof Reporting.refresh==="function"&&!Reporting.current())Reporting.refresh()
const opener=document.querySelector('.rpg-toolbar [data-act="board"]')
if(opener)opener.focus({preventScroll:true})
}
function open(options){
options=options&&typeof options==="object"?options:{}
const ready=typeof initReporting==="function"?initReporting:()=>Promise.resolve()
const navigate=pageActive()||typeof goToPage!=="function"?Promise.resolve():Promise.resolve(goToPage("reporting"))
return navigate.then(()=>ready()).then(()=>window.Reporting&&typeof Reporting.flush==="function"&&Reporting.current()?Reporting.flush():null).then(()=>{
const uid=typeof options.projectUid==="string"?options.projectUid:""
state.lockedProject=uid?{uid,name:typeof options.projectName==="string"&&options.projectName?options.projectName:"Project"}:null
state.filters=Core.normFilters(Object.assign({},state.filters,{project:uid,report:0,target:"",query:uid?"":state.filters.query}))
state.selected=new Set()
state.shown={}
show(false)
return load(true)
}).catch((error)=>say(errorText(error,"Could not open the findings board"),true))
}
function load(showBusy){
if(typeof bridgeCall!=="function")return Promise.resolve()
const token=++state.token
state.loading=true
if(showBusy&&!state.cards.length)render()
return bridgeCall("reports.board",[null]).then((data)=>{
if(token!==state.token)return
data=data&&typeof data==="object"?data:{}
state.loading=false
state.cards=Core.normCards(data.cards)
state.reports=Array.isArray(data.reports)?data.reports:[]
state.projects=(Array.isArray(data.projects)?data.projects:[]).filter((chip)=>chip&&typeof chip.uid==="string"&&chip.uid).map((chip)=>({uid:chip.uid,name:typeof chip.name==="string"&&chip.name?chip.name:"Project",archived:chip.archived===true}))
state.transitions=Core.normTransitions(data.transitions)
state.truncated=data.truncated===true
state.total=Number(data.total)||state.cards.length
state.selected=Core.keepSelected(state.selected,state.cards)
syncFilterControls()
render()
}).catch((error)=>{
if(token!==state.token)return
state.loading=false
render()
say(errorText(error,"Could not load the findings board"),true)
})
}
function syncFilterControls(){
const parts=state.parts
if(!parts.search)return
const projects=state.projects.map((chip)=>({value:chip.uid,label:chip.name+(chip.archived?" (archived)":"")}))
if(state.lockedProject&&!projects.some((row)=>row.value===state.lockedProject.uid))projects.push({value:state.lockedProject.uid,label:state.lockedProject.name})
state.filters.project=fillSelect(parts.project,"All projects",projects,state.filters.project)
const reports=Core.reportOptions(state.reports,state.filters.project).map((report)=>({value:report.id,label:report.title}))
state.filters.report=Number(fillSelect(parts.report,"All reports",reports,state.filters.report||""))||0
state.filters.severity=fillSelect(parts.severity,"All severities",Core.SEVERITIES.map((key)=>({value:key,label:Core.SEVERITY_LABELS[key]})),state.filters.severity)
const scoped=Core.filterCards(state.cards,{project:state.filters.project,report:state.filters.report})
state.filters.target=fillSelect(parts.target,"All targets",Core.targetOptions(scoped).map((name)=>({value:name,label:name})),state.filters.target)
parts.sort.value=state.filters.sort
if(parts.search.value!==state.filters.query&&document.activeElement!==parts.search)parts.search.value=state.filters.query
parts.project.classList.toggle("hidden",projects.length===0)
}
function setFilter(key,value){
const next=Object.assign({},state.filters)
next[key]=value
state.filters=Core.normFilters(next)
state.shown={}
syncFilterControls()
render()
}
function clearFilters(){
state.filters=Core.normFilters({sort:state.filters.sort})
state.lockedProject=null
state.shown={}
state.parts.search.value=""
syncFilterControls()
render()
state.parts.search.focus({preventScroll:true})
}
function openDuplicates(){
if(!window.FindingDuplicates){say("The duplicate finder is not available in this build.",true);return}
FindingDuplicates.open({reportId:state.filters.report||0,projectUid:state.filters.report?"":state.filters.project,onMerged:()=>load(false)})
}
function openStatusFile(){
if(!window.FindingsStatusFile){say("The status file export is not available in this build.",true);return}
FindingsStatusFile.open({reports:Core.reportOptions(state.reports,""),projects:state.projects,filters:state.filters})
}
function cardById(id){return state.cards.find((card)=>card.id===id)||null}
function selectedCards(){return state.cards.filter((card)=>state.selected.has(card.id))}
function shownCount(column){return Math.min(column.cards.length,state.shown[column.id]||Core.PAGE_SIZE)}
function shownCards(){return state.columns.reduce((all,column)=>all.concat(column.cards.slice(0,shownCount(column))),[])}
function selectAllShown(){
state.selected=new Set(shownCards().map((card)=>card.id))
render()
announce(state.selected.size+" findings selected")
}
function chip(className,textValue,title){const node=element("span",className,textValue);if(title)node.title=title;return node}
function cardNode(card,now){
const node=element("article","fb-card rpg-sev-"+card.severity+(state.selected.has(card.id)?" is-selected":""))
node.dataset.id=String(card.id)
node.tabIndex=0
node.draggable=true
node.setAttribute("role","listitem")
const score=Core.cvssLabel(card)
node.setAttribute("aria-label",[card.title,Core.SEVERITY_LABELS[card.severity]+(score?" "+score:""),card.report_title,Core.COLUMN_LABELS[card.column]].join(", "))
const top=element("div","fb-card-top")
const check=element("input","fb-check")
check.type="checkbox"
check.checked=state.selected.has(card.id)
check.tabIndex=-1
check.setAttribute("aria-label","Select "+card.title)
const severity=element("span","rpg-sev fb-sev")
severity.append(element("i"),element("span","",Core.SEVERITY_LABELS[card.severity]))
if(score){const value=element("b","",score);value.title="CVSS score";severity.appendChild(value)}
const age=chip("fb-age",Core.ageLabel(card.created_at,now),card.created_at?"Created "+card.created_at.slice(0,10):"")
const move=button("rpg-icon-btn fb-move-btn","","icon-dots-vertical","Move "+card.title)
move.tabIndex=-1
move.setAttribute("aria-haspopup","menu")
top.append(check,severity,age,move)
const title=element("div","fb-card-title",card.title)
title.dir="auto"
const meta=element("div","fb-card-meta")
const report=element("span","fb-meta-item fb-report")
report.append(icon("icon-report"),element("span","",card.report_title))
report.title="Report: "+card.report_title
meta.appendChild(report)
if(card.targets.length){
const target=element("span","fb-meta-item fb-target")
target.append(icon("icon-target"),element("span","",card.targets[0]+(card.targets.length>1?" +"+(card.targets.length-1):"")))
target.title="Targets: "+card.targets.join(", ")
meta.appendChild(target)
}
const foot=element("div","fb-card-foot")
if(card.retest_status){
const badge=chip("fb-badge fb-retest",Core.RETEST_LABELS[card.retest_status],"Retest result"+(card.retest_date?" on "+card.retest_date:""))
badge.dataset.result=card.retest_status
foot.appendChild(badge)
}
if(card.accepted)foot.appendChild(chip("fb-badge fb-accepted","Risk accepted","The client accepted this risk"))
if(card.found_by.length)foot.appendChild(chip("fb-badge fb-found","Found by "+card.found_by.slice(0,3).join(", ")+(card.found_by.length>3?" +"+(card.found_by.length-3):""),card.merged?card.merged+" merged duplicate"+(card.merged===1?"":"s"):"Sources of this finding"))
if(card.is_retest&&!card.retest_status)foot.appendChild(chip("fb-badge","Retest copy","A copy made by Start retest"))
const evidence=element("span","fb-evidence"+(card.evidence_count?"":" is-empty"))
evidence.append(icon("icon-image"),element("span","",String(card.evidence_count)))
evidence.title=card.evidence_count+" evidence item"+(card.evidence_count===1?"":"s")
foot.appendChild(evidence)
const moved=Core.moveNote(card,now)
if(moved)node.title=moved
node.append(top,title,meta,foot)
return node
}
function columnNode(column,now){
const section=element("section","fb-column")
section.dataset.column=column.id
const headingId="fbColumn-"+column.id
section.setAttribute("aria-labelledby",headingId)
const head=element("header","fb-column-head")
const heading=element("h3","fb-column-title",column.label)
heading.id=headingId
const count=element("span","fb-column-count",Core.countLabel(column.count,column.total))
count.setAttribute("aria-label",column.count+" of "+column.total+" findings")
head.append(heading,count)
const list=element("div","fb-cards")
list.setAttribute("role","list")
list.setAttribute("aria-labelledby",headingId)
const limit=shownCount(column)
const fragment=document.createDocumentFragment()
column.cards.slice(0,limit).forEach((card)=>fragment.appendChild(cardNode(card,now)))
list.appendChild(fragment)
if(!column.cards.length)list.appendChild(element("div","fb-column-empty",state.loading?"Loading...":column.total?"Nothing matches the filters":"No findings"))
if(column.cards.length>limit){
const more=button("rpg-btn rpg-btn-sm fb-more","Show "+Math.min(Core.PAGE_SIZE,column.cards.length-limit)+" more ("+(column.cards.length-limit)+" left)")
more.dataset.more=column.id
list.appendChild(more)
}
section.append(head,list)
return section
}
function focusedCardId(){
const active=document.activeElement
const card=active&&active.closest&&state.parts.columns&&state.parts.columns.contains(active)?active.closest(".fb-card"):null
return card?Number(card.dataset.id):0
}
function focusCard(id){
const node=state.parts.columns.querySelector('.fb-card[data-id="'+Number(id)+'"]')
if(node)node.focus()
return !!node
}
function render(focusId){
const parts=state.parts
if(!parts.columns)return
const keep=focusId||focusedCardId()
const scroll={}
parts.columns.querySelectorAll(".fb-column").forEach((section)=>{scroll[section.dataset.column]=section.querySelector(".fb-cards").scrollTop})
state.columns=Core.buildColumns(state.cards,state.filters)
const now=Date.now()
const fragment=document.createDocumentFragment()
state.columns.forEach((column)=>fragment.appendChild(columnNode(column,now)))
parts.columns.textContent=""
parts.columns.appendChild(fragment)
parts.columns.querySelectorAll(".fb-column").forEach((section)=>{if(scroll[section.dataset.column])section.querySelector(".fb-cards").scrollTop=scroll[section.dataset.column]})
const visible=state.columns.reduce((sum,column)=>sum+column.count,0)
const reports=new Set(state.cards.map((card)=>card.report_id)).size
parts.total.textContent=state.loading&&!state.cards.length?"Loading...":Core.countLabel(visible,state.cards.length)+" finding"+(state.cards.length===1?"":"s")+" in "+reports+" report"+(reports===1?"":"s")
parts.clear.classList.toggle("hidden",!Core.filtersActive(state.filters))
parts.bulk.classList.toggle("hidden",state.selected.size===0)
parts.bulkCount.textContent=state.selected.size+" selected"
const noteText=state.truncated?"Showing the "+state.cards.length+" most recently updated of "+state.total+" findings.":!state.loading&&!state.cards.length?"No findings yet. Findings of every report show up here as soon as they are added.":""
parts.note.textContent=noteText
parts.note.classList.toggle("hidden",!noteText)
if(keep)focusCard(keep)
}
function toggleSelect(id){
state.selected=Core.toggleSelected(state.selected,id)
render(id)
announce(state.selected.size+" selected")
}
function openFinding(card){
if(!window.Reporting||typeof Reporting.openFinding!=="function"){say("The report editor is not available.",true);return}
hide()
state.returnTo=true
Promise.resolve(Reporting.openFinding(card.report_id,card.id)).then((report)=>{if(!report){state.returnTo=false;show(true)}})
}
function moveCards(ids,column,result){
if(!ids.length||typeof bridgeCall!=="function")return Promise.resolve()
const focus=focusedCardId()||ids[0]
return bridgeCall("reports.board_move",[ids,column,result?{result}:null]).then((answer)=>{
state.cards=Core.applyMoved(state.cards,answer)
const moved=new Set((answer&&Array.isArray(answer.moved)?answer.moved:[]).map((item)=>Number(item.id)))
state.selected=new Set(Array.from(state.selected).filter((id)=>!moved.has(id)))
render(focus)
const summary=Core.moveSummary(answer)
const reason=answer&&Array.isArray(answer.skipped)&&answer.skipped.length&&typeof answer.skipped[0].reason==="string"?". "+answer.skipped[0].reason:""
say(summary+reason,false)
announce(summary)
}).catch((error)=>{
const message=errorText(error,"Could not move the finding")
say(message,true)
announce(message)
return load(false)
})
}
function openMoveMenu(cards,anchor,keyboard){
if(!cards.length||typeof rpgOpenMenu!=="function")return
const bulk=cards.length>1
const items=[]
Core.moveChoices(state.transitions,cards).forEach((choice)=>{
if(!bulk&&choice.column===cards[0].column)return
const note=bulk&&choice.enabled&&choice.able<choice.total?choice.able+" of "+choice.total:""
const send=(result)=>()=>moveCards(Core.movableIds(state.transitions,cards,choice.column),choice.column,result)
if(choice.results.length){choice.results.forEach((result)=>items.push({label:"Move to "+choice.label+": "+Core.RETEST_LABELS[result].toLowerCase(),note,disabled:!choice.enabled,fn:send(result)}));return}
items.push({label:"Move to "+choice.label,note,disabled:!choice.enabled,fn:send("")})
})
if(!bulk){
items.push({sep:true})
items.push({label:"Open in the report",icon:"icon-report",fn:()=>openFinding(cards[0])})
items.push({label:state.selected.has(cards[0].id)?"Remove from the selection":"Select",icon:"icon-check",fn:()=>toggleSelect(cards[0].id)})
}
rpgOpenMenu(anchor,items,{kbd:keyboard})
}
function cardOf(event){const node=event.target.closest?event.target.closest(".fb-card"):null;return node?cardById(Number(node.dataset.id)):null}
function menuCards(card){return state.selected.has(card.id)&&state.selected.size>1?selectedCards():[card]}
function onClick(event){
const more=event.target.closest("[data-more]")
if(more){
const column=state.columns.find((item)=>item.id===more.dataset.more)
if(!column)return
const from=shownCount(column)
state.shown[column.id]=from+Core.PAGE_SIZE
render(column.cards[from]?column.cards[from].id:0)
return
}
const card=cardOf(event)
if(!card||event.target.closest(".fb-check"))return
const move=event.target.closest(".fb-move-btn")
if(move){openMoveMenu(menuCards(card),move,event.detail===0);return}
if(event.ctrlKey||event.metaKey||event.shiftKey){toggleSelect(card.id);return}
openFinding(card)
}
function onChange(event){
if(!event.target.classList||!event.target.classList.contains("fb-check"))return
const card=cardOf(event)
if(card)toggleSelect(card.id)
}
function onContextMenu(event){
const card=cardOf(event)
if(!card)return
event.preventDefault()
const keyboard=event.button!==2
openMoveMenu(menuCards(card),keyboard?event.target.closest(".fb-card"):{x:event.clientX,y:event.clientY},keyboard)
}
function onKeydown(event){
const node=event.target.closest?event.target.closest(".fb-card"):null
if(!node||event.target!==node||event.altKey||event.ctrlKey||event.metaKey)return
const card=cardById(Number(node.dataset.id))
if(!card)return
const key=event.key
if(key==="Enter"){event.preventDefault();openFinding(card);return}
if(key===" "||key==="Spacebar"){event.preventDefault();toggleSelect(card.id);return}
if(key==="m"||key==="M"||(key==="F10"&&event.shiftKey)){event.preventDefault();openMoveMenu(menuCards(card),node,true);return}
if(key==="Escape"&&state.selected.size){event.preventDefault();event.stopPropagation();state.selected=new Set();render(card.id);announce("Selection cleared");return}
if(["ArrowDown","ArrowUp","ArrowLeft","ArrowRight","Home","End"].indexOf(key)<0)return
event.preventDefault()
const column=state.columns.find((item)=>item.id===card.column)
const index=column?column.cards.findIndex((item)=>item.id===card.id):0
const next=Core.stepFocus(state.columns.map((item)=>({id:item.id,shown:shownCount(item)})),card.column,Math.max(0,index),key)
if(!next)return
const target=state.columns.find((item)=>item.id===next.column).cards[next.index]
if(target)focusCard(target.id)
}
function columnOf(event){return event.target.closest?event.target.closest(".fb-column"):null}
function onDragStart(event){
const card=cardOf(event)
if(!card||!event.dataTransfer){event.preventDefault();return}
const cards=state.selected.has(card.id)?selectedCards():[card]
state.dragIds=cards.map((item)=>item.id)
event.dataTransfer.effectAllowed="move"
event.dataTransfer.setData("text/plain",String(cards.length))
event.target.closest(".fb-card").classList.add("is-dragging")
state.parts.columns.querySelectorAll(".fb-column").forEach((section)=>section.classList.add(Core.movableIds(state.transitions,cards,section.dataset.column).length?"can-drop":"no-drop"))
}
function clearDrag(){
state.dragIds=[]
if(!state.parts.columns)return
state.parts.columns.querySelectorAll(".fb-column").forEach((section)=>section.classList.remove("can-drop","no-drop","is-over"))
state.parts.columns.querySelectorAll(".is-dragging").forEach((node)=>node.classList.remove("is-dragging"))
}
function onDragOver(event){
const section=columnOf(event)
if(!section||!state.dragIds.length||!section.classList.contains("can-drop"))return
event.preventDefault()
event.dataTransfer.dropEffect="move"
section.classList.add("is-over")
}
function onDragLeave(event){
const section=columnOf(event)
if(section&&!section.contains(event.relatedTarget))section.classList.remove("is-over")
}
function onDrop(event){
const section=columnOf(event)
const ids=state.dragIds.slice()
if(!section||!ids.length||!section.classList.contains("can-drop")){clearDrag();return}
event.preventDefault()
const column=section.dataset.column
const cards=state.cards.filter((card)=>ids.indexOf(card.id)>=0)
clearDrag()
moveCards(Core.movableIds(state.transitions,cards,column),column,"")
}
if(typeof LoyaExtensions!=="undefined"&&LoyaExtensions&&typeof LoyaExtensions.register==="function")LoyaExtensions.register("projects.actions",{id:"findings-board",label:"Findings board",icon:"icon-board-columns",order:70,allowArchived:true,run:(project)=>open({projectUid:project&&project.uid,projectName:project&&project.name})})
return {open,close,reload:()=>load(false),isOpen:()=>state.open}
})()
if(typeof window!=="undefined")window.FindingsBoard=FindingsBoard
