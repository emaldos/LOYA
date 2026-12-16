let dashState={cards:[],catalog:{widgets:[],sizes:[]},stats:null,editMode:false,dragId:null,timer:null,loading:false,pending:null,again:false,liveSeq:0,liveSwitch:null,ticker:null}
const DASH_REFRESH_MS=20000
const DASH_SIZE_LABELS={"0.25x1":"Small","0.25x1.5":"Tile","0.25x2":"Tile tall","1x0.5":"Strip","1x1":"Medium","1x1.5":"Medium tall","1x2":"Tall","1x3":"Tower","0.75x1":"Three quarter","0.75x1.5":"Three quarter tall","0.75x2":"Three quarter large","2x0.5":"Wide strip","2x1":"Wide","2x1.5":"Wide tall","2x2":"Large","full":"Full"}
const DASH_STAY_ACTS=["copy-value","live-pick","live-switch","retry","cmd-copy","cmd-run","cmd-insert","job-rerun","tool-launch"]
function dashCardIndex(id){
return dashState.cards.findIndex((c)=>c.id===id)
}
function dashPageActive(){
const p=document.querySelector('.page[data-page="dashboard"]')
return !!(p&&p.classList.contains("active"))&&!document.hidden
}
function persistDashLayout(){
const cards=dashState.cards.map((c)=>{
const out={id:c.id,widget:c.widget,size:c.size}
if(c.look&&Object.keys(c.look).length)out.look=c.look
return out
})
bridgeCall("dashboard.save_layout",[cards]).then(()=>DashLayouts.load()).catch((err)=>{console.error("dashboard save failed",err);showToast("Could not save the dashboard layout","error")})
}
function closeDashPopover(){
const existing=document.getElementById("dashPopover")
if(existing)existing.remove()
document.removeEventListener("mousedown",dashPopoverOutsideClick,true)
document.removeEventListener("keydown",dashPopoverKeydown,true)
const held=document.querySelector("[data-held-title]")
if(held){held.title=held.dataset.heldTitle;delete held.dataset.heldTitle}
}
function dashPopoverOutsideClick(e){
const pop=document.getElementById("dashPopover")
if(pop&&!pop.contains(e.target))closeDashPopover()
}
function dashPopoverKeydown(e){
if(e.key!=="Escape")return
const pop=document.getElementById("dashPopover")
if(!pop)return
e.stopPropagation()
const id=pop.dataset.cardId
closeDashPopover()
const card=document.querySelector(`.dash-card[data-id="${CSS.escape(id||"")}"]`)
if(card)card.focus()
}
function dashWidgetButton(w,active){
const item=document.createElement("button")
item.type="button"
item.className="dash-popover-item"+(active?" active":"")
item.innerHTML=`<i class="icon icon-${dashEsc(w.icon)}" aria-hidden="true"></i><span>${dashEsc(w.label)}</span>`
return item
}
function dashPopoverTab(pop,name){
pop.dataset.tab=name
pop.querySelectorAll(".dash-pop-tab").forEach((tab)=>{
const on=tab.dataset.tab===name
tab.classList.toggle("active",on)
tab.setAttribute("aria-selected",on?"true":"false")
tab.tabIndex=on?0:-1
})
pop.querySelectorAll(".dash-pop-pane").forEach((pane)=>pane.classList.toggle("hidden",pane.dataset.tab!==name))
}
function dashPlacePopover(pop,rect){
const popH=pop.offsetHeight
const spaceBelow=window.innerHeight-rect.bottom-6
const spaceAbove=rect.top-6
let top=spaceBelow>=popH||spaceBelow>=spaceAbove?Math.round(rect.bottom+6):Math.round(rect.top-popH-6)
pop.style.top=Math.max(8,Math.min(top,window.innerHeight-popH-8))+"px"
}
function openDashPopover(cardId,anchorEl,tabName){
closeDashPopover()
const card=dashState.cards[dashCardIndex(cardId)]
if(!card)return
const meta=widgetMeta(dashState.catalog,card.widget)
const rect=anchorEl.getBoundingClientRect()
const pop=document.createElement("div")
pop.id="dashPopover"
pop.dataset.cardId=cardId
pop.className="dash-popover dash-card-popover glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-label","Card options")
pop.style.visibility="hidden"
pop.style.left=Math.round(Math.max(8,Math.min(rect.left,window.innerWidth-312)))+"px"
pop.style.top="0px"
const tabs=document.createElement("div")
tabs.className="dash-pop-tabs"
tabs.setAttribute("role","tablist")
;[["size","Size"],["look","Look"],["show","Show"]].forEach((item)=>{
const tab=document.createElement("button")
tab.type="button"
tab.className="dash-pop-tab"
tab.dataset.tab=item[0]
tab.setAttribute("role","tab")
tab.textContent=item[1]
tab.addEventListener("click",()=>{dashPopoverTab(pop,item[0]);dashPlacePopover(pop,anchorEl.isConnected?anchorEl.getBoundingClientRect():rect)})
tabs.appendChild(tab)
})
tabs.addEventListener("keydown",(e)=>{
if(e.key!=="ArrowRight"&&e.key!=="ArrowLeft")return
const all=Array.from(tabs.children)
const next=all[(all.indexOf(document.activeElement)+(e.key==="ArrowRight"?1:all.length-1))%all.length]
e.preventDefault()
next.click()
next.focus()
})
pop.appendChild(tabs)
const sizePane=document.createElement("div")
sizePane.className="dash-pop-pane"
sizePane.dataset.tab="size"
sizePane.appendChild(renderSizePicker(dashState.catalog.sizes,card.size,(size)=>{card.size=size;renderDashGrid();persistDashLayout();closeDashPopover();dashFocusCard(cardId)},DASH_SIZE_LABELS))
pop.appendChild(sizePane)
const lookPane=document.createElement("div")
lookPane.className="dash-pop-pane"
lookPane.dataset.tab="look"
lookPane.appendChild(DashLooks.editor(card,meta,(look)=>{
if(Object.keys(look).length)card.look=look
else delete card.look
renderDashGrid()
persistDashLayout()
}))
pop.appendChild(lookPane)
const showPane=document.createElement("div")
showPane.className="dash-pop-pane"
showPane.dataset.tab="show"
const list=document.createElement("div")
list.className="dash-popover-list"
dashState.catalog.widgets.forEach((w)=>{
const item=dashWidgetButton(w,w.id===card.widget)
item.addEventListener("click",()=>{card.widget=w.id;renderDashGrid();persistDashLayout();closeDashPopover();dashRefresh(true)})
list.appendChild(item)
})
showPane.appendChild(list)
pop.appendChild(showPane)
const removeBtn=document.createElement("button")
removeBtn.type="button"
removeBtn.className="dash-popover-remove"
removeBtn.textContent="Remove card"
removeBtn.addEventListener("click",()=>{
dashState.cards.splice(dashCardIndex(cardId),1)
renderDashGrid()
persistDashLayout()
closeDashPopover()
})
pop.appendChild(removeBtn)
document.body.appendChild(pop)
dashPopoverTab(pop,tabName||"size")
dashPlacePopover(pop,rect)
pop.style.visibility="visible"
const first=pop.querySelector(".dash-pop-tab.active")
if(first)first.focus()
setTimeout(()=>{document.addEventListener("mousedown",dashPopoverOutsideClick,true);document.addEventListener("keydown",dashPopoverKeydown,true)},0)
}
function dashFocusCard(id){
const el=document.querySelector(`#dashGrid .dash-card[data-id="${CSS.escape(id)}"]`)
if(el)el.focus()
}
function dashMoveCard(id,delta){
const from=dashCardIndex(id)
const to=from+delta
if(from<0||to<0||to>=dashState.cards.length)return
const moved=dashState.cards.splice(from,1)[0]
dashState.cards.splice(to,0,moved)
renderDashGrid()
persistDashLayout()
dashFocusCard(id)
}
function wireDashCardEvents(){
const grid=document.getElementById("dashGrid")
if(!dashState.editMode)return
grid.querySelectorAll(".dash-card-menu").forEach((btn)=>{
btn.addEventListener("click",(e)=>{e.stopPropagation();openDashPopover(btn.dataset.id,btn)})
})
grid.querySelectorAll(".dash-card").forEach((el)=>{
el.addEventListener("dragstart",()=>{dashState.dragId=el.dataset.id;el.classList.add("dragging")})
el.addEventListener("dragend",()=>{el.classList.remove("dragging");dashState.dragId=null})
el.addEventListener("dragover",(e)=>{if(dashState.editMode)e.preventDefault()})
el.addEventListener("drop",(e)=>{
e.preventDefault()
if(!dashState.dragId||dashState.dragId===el.dataset.id)return
const from=dashCardIndex(dashState.dragId)
const to=dashCardIndex(el.dataset.id)
if(from<0||to<0)return
const moved=dashState.cards.splice(from,1)[0]
dashState.cards.splice(to,0,moved)
renderDashGrid()
persistDashLayout()
})
// Keyboard reordering: arrows move the focused card, Enter/Space opens its options.
el.addEventListener("keydown",(e)=>{
if(e.target!==el)return
if(e.key==="ArrowLeft"||e.key==="ArrowUp"){e.preventDefault();dashMoveCard(el.dataset.id,-1)}
else if(e.key==="ArrowRight"||e.key==="ArrowDown"){e.preventDefault();dashMoveCard(el.dataset.id,1)}
else if(e.key==="Enter"||e.key===" "){e.preventDefault();const b=el.querySelector(".dash-card-menu");if(b)openDashPopover(el.dataset.id,b)}
else if(e.key==="Delete"){e.preventDefault();dashState.cards.splice(dashCardIndex(el.dataset.id),1);renderDashGrid();persistDashLayout()}
})
})
}
function addDashCard(){
const pop=document.createElement("div")
pop.className="dash-popover glass-panel dash-add-modal"
pop.innerHTML='<div class="dash-popover-title">Add Card</div><div class="dash-add-groups"></div>'
const wrap=pop.querySelector(".dash-add-groups")
const groups={}
dashState.catalog.widgets.forEach((w)=>{(groups[w.group||"Other"]=groups[w.group||"Other"]||[]).push(w)})
Object.keys(groups).forEach((g)=>{
const sec=document.createElement("div")
sec.className="dash-add-group"
sec.innerHTML=`<div class="dash-add-group-title">${dashEsc(g)}</div>`
groups[g].forEach((w)=>{
const used=dashState.cards.some((c)=>c.widget===w.id)
const item=document.createElement("button")
item.type="button"
item.className="dash-add-item"
item.innerHTML=`<i class="icon icon-${dashEsc(w.icon)}" aria-hidden="true"></i><span class="dash-add-text"><span class="dash-add-label">${dashEsc(w.label)}${used?' <span class="dash-add-used">on dashboard</span>':""}</span><span class="dash-add-desc">${dashEsc(w.description||"")}</span></span>`
item.addEventListener("click",()=>{
const id=w.id+"-"+Math.random().toString(36).slice(2,8)
dashState.cards.push({id:id,widget:w.id,size:w.default_size||"1x1"})
renderDashGrid()
persistDashLayout()
closeModal()
dashFocusCard(id)
dashRefresh(true)
})
sec.appendChild(item)
})
wrap.appendChild(sec)
})
openModal(pop)
const first=pop.querySelector(".dash-add-item")
if(first)first.focus()
}
function dashSyncHeader(){
// The header quick buttons duplicate the Quick Actions card; hide them while that card is on the dashboard.
const hasCard=dashState.cards.some((c)=>c.widget==="quick_actions")
const qa=document.querySelector(".dash-quick-actions")
if(qa)qa.classList.toggle("hidden",hasCard)
}
function renderDashGrid(){
const grid=document.getElementById("dashGrid")
if(!grid)return
// Keep keyboard focus across re-renders (timer refreshes rebuild every card).
const active=document.activeElement
let focusSel=null
if(active&&grid.contains(active)){
const card=active.closest(".dash-card")
if(card){
const act=active.dataset&&active.dataset.act
focusSel={card:card.dataset.id,act:act||null,idx:active.dataset?active.dataset.idx:null,self:active===card}
}
}
grid.innerHTML=""
const stats=dashState.stats&&dashState.liveSwitch?Object.assign({},dashState.stats,{live_switch:dashState.liveSwitch}):dashState.stats
const ctx={catalog:dashState.catalog,stats:stats,editMode:dashState.editMode}
dashState.cards.forEach((card)=>grid.appendChild(renderCard(card,ctx)))
if(!dashState.cards.length&&!dashState.editMode&&dashState.ready){
const empty=document.createElement("div")
empty.className="dash-grid-empty glass-panel"
empty.innerHTML='<div>This layout has no cards.</div><div class="dash-grid-empty-actions"><button type="button" class="dash-empty-btn" data-act="edit-layout"><span>Add cards</span></button><button type="button" class="dash-empty-btn" data-act="layouts-open"><span>Pick a layout</span></button></div>'
grid.appendChild(empty)
}
if(dashState.editMode){
const addTile=document.createElement("button")
addTile.type="button"
addTile.className="dash-add-tile"
addTile.setAttribute("aria-label","Add card")
addTile.innerHTML=`<i class="icon icon-add" aria-hidden="true"></i><span>Add card</span>`
addTile.addEventListener("click",addDashCard)
grid.appendChild(addTile)
}
wireDashCardEvents()
dashSyncHeader()
DashLooks.afterRender(grid)
DashMore.tick(grid)
DashDetail.refresh()
if(focusSel){
const card=grid.querySelector(`.dash-card[data-id="${CSS.escape(focusSel.card)}"]`)
let target=null
if(card&&focusSel.self)target=card
else if(card&&focusSel.act){
const cands=Array.from(card.querySelectorAll(`[data-act="${CSS.escape(focusSel.act)}"]`))
target=cands.find((b)=>(b.dataset.idx||null)===(focusSel.idx||null))||cands[0]
}
if(target)target.focus()
}
}
function toggleDashEditMode(){
dashState.editMode=!dashState.editMode
if(dashState.editMode)DashDetail.close(false)
const btn=document.getElementById("dashEditBtn")
btn.classList.toggle("active",dashState.editMode)
btn.setAttribute("aria-pressed",dashState.editMode?"true":"false")
btn.querySelector("span").textContent=dashState.editMode?"Done":"Edit Layout"
document.getElementById("dashGrid").classList.toggle("editing",dashState.editMode)
closeDashPopover()
renderDashGrid()
if(dashState.editMode)showStatusIsland("Drag cards, or focus one and use the arrow keys to move it")
}
function dashEscapeHtml(s){return dashEsc(s)}
function dashQuickGoto(page,after){
return goToPage(page).then(()=>{if(typeof after==="function")after()})
}
function dashErr(err,fallback){return err&&err.message?err.message:fallback}
function dashOpenTerminal(){
if(!termState.open)termOpenPanel()
else{const i=document.getElementById("terminalInput");if(i)i.focus()}
}
function dashQuickAction(q){
if(q==="note")return dashQuickGoto("notes",notesOpenNewNote)
if(q==="command")return dashQuickGoto("commands",()=>cmdsOpenForm(null))
if(q==="target")return dashQuickGoto("targets",()=>tgtOpenTargetForm(null))
if(q==="project")return dashNewProject()
if(q==="import")return dashImportScan()
if(q==="terminal")return dashOpenTerminal()
if(q==="playbooks")return dashQuickGoto("chains")
if(q==="tools")return dashQuickGoto("tools")
if(q==="search"&&typeof paletteToggle==="function")return paletteToggle()
}
function dashNewProject(){return dashQuickGoto("projects",()=>{if(typeof projectsDetailsOpenCard==="function")projectsDetailsOpenCard(null)})}
function dashOpenProject(id){
if(typeof LoyaProjects!=="undefined"&&LoyaProjects)return Promise.resolve(LoyaProjects.open(id)).catch((err)=>showToast(dashErr(err,"Could not open the project"),"error"))
return dashQuickGoto("projects")
}
function dashImportScan(){return dashQuickGoto("targets",()=>{if(typeof tgtImpOpen==="function")tgtImpOpen(null)})}
function dashOpenChainRun(runId){
return dashQuickGoto("chains",()=>{
if(typeof chainsSetTab==="function")chainsSetTab("history")
if(typeof chhOpenRun==="function")return chhOpenRun(runId)
})
}
function dashOpenProfile(id){
return dashQuickGoto("targets",()=>{
if(typeof tgtRevealTarget==="function")return Promise.resolve(tgtRevealTarget(id)).then((found)=>{if(found===false)showToast("That profile is no longer here","error")})
const t=(tgtState.profiles||tgtState.targets||[]).find((x)=>x.id===id)
if(t)tgtOpenTargetForm(t)
})
}
function dashLaunchTool(id){
if(typeof LoyaTools==="undefined"||!LoyaTools)return dashQuickGoto("tools")
return Promise.resolve(LoyaTools.load()).then(()=>{
const tool=LoyaTools.byId(id)
if(!tool){showToast("That tool is no longer in the library","error");return null}
return LoyaTools.launch(tool,{via:"dashboard"})
}).then((result)=>{if(result)setTimeout(()=>dashRefresh(true),1500);return result}).catch((err)=>showToast(dashErr(err,"Could not launch the tool"),"error"))
}
function wireDashQuickActions(){
document.getElementById("dashQuickNote").addEventListener("click",()=>dashQuickAction("note"))
document.getElementById("dashQuickCommand").addEventListener("click",()=>dashQuickAction("command"))
document.getElementById("dashQuickTarget").addEventListener("click",()=>dashQuickAction("target"))
}
function dashHandleKeydown(e){
if(!e.altKey)return
if(!document.querySelector('.page[data-page="dashboard"]').classList.contains("active"))return
const active=document.activeElement
const tag=active?active.tagName:""
if(tag==="INPUT"||tag==="TEXTAREA"||(active&&active.isContentEditable))return
const key=e.key.toLowerCase()
if(key==="n"){e.preventDefault();dashQuickAction("note")}
else if(key==="c"){e.preventDefault();dashQuickAction("command")}
else if(key==="t"){e.preventDefault();dashQuickAction("target")}
}
function dashCopy(text,msg){
if(!text){showToast("Nothing to copy","error");return}
if(navigator.clipboard)navigator.clipboard.writeText(text).then(()=>showToast(msg||"Copied")).catch(()=>showToast("Copy failed","error"))
}
function dashLiveTarget(){return ((dashState.stats||{}).live_target||{}).target||null}
function dashLiveSwitchStart(id){
dashState.liveSeq++
const listing=((dashState.stats||{}).live_target||{}).targets||[]
const found=listing.find((target)=>target.id===id)
const seq=dashState.liveSeq
dashState.liveSwitch={id:id||"",name:found?found.name:"",values:[]}
if(dashState.stats&&!dashState.stats.__error&&!dashBusy(true))renderDashGrid()
if(!id)return
bridgeCall("search.live_target").then((live)=>{
if(seq!==dashState.liveSeq||!dashState.liveSwitch||!live)return
if(live.target_id&&live.target_id!==id)return
const map=live.map&&typeof live.map==="object"?live.map:{}
dashState.liveSwitch.name=live.name||dashState.liveSwitch.name
dashState.liveSwitch.values=Object.keys(map).filter((key)=>String(map[key]||"").trim()).slice(0,12).map((key)=>({key:key,value:String(map[key])}))
if(!dashBusy(true))renderDashGrid()
}).catch(()=>{})
}
function dashOnLiveChanged(e){
const detail=e&&e.detail
const known=detail&&typeof detail.id==="string"
if(dashState.liveHandled&&known&&dashState.liveHandled===("id:"+detail.id)){dashState.liveHandled=null;return}
dashState.liveHandled=null
if(known)dashLiveSwitchStart(detail.id)
else{dashState.liveSeq++;dashState.liveSwitch=null}
if(dashPageActive())dashRefresh(true)
}
function dashOpenLiveTargetForm(findKey){
const live=dashLiveTarget()
return dashQuickGoto("targets",()=>{
if(!live){tgtSwitchTab("targets");return}
const t=(tgtState.profiles||tgtState.targets||[]).find((x)=>x.id===live.id)||live
tgtOpenTargetForm(t,findKey?{focusElements:[findKey]}:undefined)
})
}
function dashCmdItem(el){
const list=(dashState.stats||{})[el.dataset.list]||[]
return list[parseInt(el.dataset.idx,10)]||null
}
function dashCmdRow(c){return {id:c.id,src:c.src,noise_level:c.noise_level,title:c.title,command:c.command}}
function dashRunCommand(c,stage){
if(typeof LoyaValuePicker!=="undefined"&&((c.missing||[]).length||LoyaElements.keys(c.command||"").length))return dashRunPicked(c,stage)
const text=c.resolved||LoyaElements.plain(c.command)
if(stage){termStageCommand(text,LoyaElements.resolve(c.command,{}).ignored).catch((err)=>showToast(dashErr(err,"Terminal unavailable"),"error"));return}
dashDispatchRun(c,text,c.missing,c.lookalikes)
}
function dashRunSnapshot(map,resolution){return resolution&&resolution.targetId?{target_id:resolution.targetId,map:Object.assign({},map)}:map}
function dashDispatchRun(c,text,unresolved,lookalikes,map,resolution){
return termDispatchRun(text,Object.assign({noise_level:c.noise_level,confirmMode:termState.commandRunConfirm,source:"dashboard",unresolved,lookalikes},resolution?{resolution}:{})).then((id)=>{
if(!id)return
;(map?Promise.resolve(dashRunSnapshot(map,resolution)):bridgeCall("search.live_target").then((res)=>(res&&res.map)||{})).then((snapshot)=>bridgeCall("commands.record_run",[c.id,c.src,text,snapshot])).catch(()=>{}).then(()=>dashRefresh(true))
}).catch((err)=>showToast(dashErr(err,"Run failed"),"error"))
}
function dashRunPicked(c,stage){
return LoyaValuePicker.resolveForRun([c.command],{title:c.title,mode:"command",allowEach:!stage}).then((resolution)=>{
if(!resolution)return null
const filled=LoyaElements.resolve(c.command,resolution.map,resolution.names)
if(stage)return termStageCommand(filled.text,filled.ignored)
if(resolution.each&&resolution.each.values.length>1)return dashRunEach(c,resolution)
return dashDispatchRun(c,filled.text,filled.missing,filled.lookalikes,resolution.map,resolution)
}).catch((err)=>showToast(dashErr(err,"Run failed"),"error"))
}
function dashRunEach(c,resolution){
const items=LoyaValuePicker.runItems(c.command,resolution,c.title)
return termRunEach(items,c.title||"Command",{noise_level:c.noise_level,confirmMode:termState.commandRunConfirm,resolution}).then((started)=>{
if(!started)return started
const records=items.map((item)=>bridgeCall("commands.record_run",[c.id,c.src,item.command,dashRunSnapshot(Object.assign({},resolution.map,{[resolution.each.element]:item.value}),resolution)]).catch(()=>{}))
return Promise.all(records).then(()=>{dashRefresh(true);return started})
})
}
function dashOpenCommand(id,src){
return dashQuickGoto("commands",()=>cmdsOpenCommand(id,src))
}
function dashOpenJob(job){
if(!job)return
if(typeof termFindTab==="function"&&termFindTab(job.session_id)&&typeof termJumpToJob==="function"){
if(!termState.open)termOpenPanel()
termJumpToJob(job.session_id,job.job_key)
return
}
if(typeof termShowJobOutput==="function")termShowJobOutput(job)
}
function dashFeedOpen(el){
const kind=el.dataset.kind,id=el.dataset.id,src=el.dataset.src
if(kind==="note")return dashQuickGoto("notes",()=>notesOpen(parseInt(id,10)))
if(kind==="command")return dashOpenCommand(parseInt(id,10),src)
if(kind==="target")return dashOpenProfile(id)
if(kind==="import")return dashOpenProfile(src)
if(kind==="project")return dashOpenProject(parseInt(id,10))
if(kind==="chain")return dashOpenChainRun(id)
if(kind==="report"){
if(typeof Reporting==="undefined")return showToast("Reporting is not available","error")
return Promise.resolve(Reporting.open(parseInt(id,10))).catch((err)=>showToast(dashErr(err,"Could not open the report"),"error"))
}
if(kind==="job"){
const jobs=((dashState.stats||{}).recent_jobs||{}).items||[]
const job=jobs.find((j)=>j.job_key===id)
if(job)return dashOpenJob(job)
bridgeCall("terminal.job_get",[id]).then((j)=>{if(j)dashOpenJob(j);else showToast("That job is no longer recorded","error")}).catch(()=>showToast("That job is no longer recorded","error"))
}
}
// Live-target picker: a search box over the profile's targets (name, IP, domain); arrows + Enter pick, Esc closes.
function dashOpenLivePicker(anchorEl){
closeDashPopover()
// GTK keeps the native tooltip on screen after the click, over the search box: no title while the picker is open.
if(anchorEl.title){anchorEl.dataset.heldTitle=anchorEl.title;anchorEl.removeAttribute("title")}
const data=(dashState.stats||{}).live_target||{}
const all=data.targets||[]
const rect=anchorEl.getBoundingClientRect()
const pop=document.createElement("div")
pop.id="dashPopover"
pop.className="dash-popover dash-live-picker glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-label","Choose the live target")
pop.style.visibility="hidden"
pop.style.top="0px"
pop.innerHTML=`<div class="dash-live-search">${typeof dashIcon==="function"?dashIcon("search"):""}<input type="text" id="dashLiveSearch" placeholder="Search targets by name, IP or domain..." autocomplete="off" spellcheck="false" aria-label="Search targets"></div><div class="dash-live-results" role="listbox" id="dashLiveResults"></div>`
document.body.appendChild(pop)
const input=pop.querySelector("#dashLiveSearch"),box=pop.querySelector("#dashLiveResults")
let rows=[],active=0
const render=()=>{
const q=input.value
rows=dashFilterTargets(all,q)
const live=all.some((t)=>t.live)
const none=live&&!q.trim()?[{id:"",name:"No live target",hint:"Stop filling {PLACEHOLDERS} from a target"}]:[]
rows=none.concat(rows)
if(active>=rows.length)active=Math.max(0,rows.length-1)
box.innerHTML=rows.length?rows.map((t,i)=>`<button type="button" class="dash-live-row${i===active?" active":""}${t.live?" is-live":""}" role="option" aria-selected="${i===active}" data-i="${i}"><span class="dash-live-row-name">${dashEsc(t.name)}${t.live?' <span class="dash-live-row-badge">live</span>':""}</span>${t.hint?`<span class="dash-live-row-hint mono">${dashEsc(t.hint)}</span>`:""}</button>`).join(""):`<div class="dash-live-empty">No target matches "${dashEsc(q)}"</div>`
const a=box.querySelector(".dash-live-row.active");if(a)a.scrollIntoView({block:"nearest"})
}
const pick=(i)=>{const t=rows[i];if(!t)return;closeDashPopover();if(t.live)return;dashSwitchLive(t.id)}
input.addEventListener("input",()=>{active=0;render()})
input.addEventListener("keydown",(e)=>{
if(e.key==="ArrowDown"){e.preventDefault();if(rows.length){active=(active+1)%rows.length;render()}}
else if(e.key==="ArrowUp"){e.preventDefault();if(rows.length){active=(active-1+rows.length)%rows.length;render()}}
else if(e.key==="Enter"){e.preventDefault();pick(active)}
})
box.addEventListener("mousedown",(e)=>{const b=e.target.closest(".dash-live-row");if(b){e.preventDefault();pick(Number(b.dataset.i))}})
active=Math.max(0,all.findIndex((t)=>t.live)+(all.some((t)=>t.live)?1:0))
render()
const w=Math.max(rect.width,320)
pop.style.width=w+"px"
pop.style.left=Math.round(Math.max(8,Math.min(rect.left,window.innerWidth-w-8)))+"px"
const popH=pop.offsetHeight,spaceBelow=window.innerHeight-rect.bottom-6,spaceAbove=rect.top-6
let top=spaceBelow>=popH||spaceBelow>=spaceAbove?Math.round(rect.bottom+6):Math.round(rect.top-popH-6)
pop.style.top=Math.max(8,Math.min(top,window.innerHeight-popH-8))+"px"
pop.style.visibility=""
document.addEventListener("mousedown",dashPopoverOutsideClick,true)
document.addEventListener("keydown",dashPopoverKeydown,true)
input.focus()
}
function dashSwitchLive(tid){
const live=dashLiveTarget()
let call
if(tid)call=bridgeCall("targets.set_live_target",[tid])
else if(live)call=bridgeCall("targets.clear_live_target",[])
else return
dashLiveSwitchStart(tid||"")
call.then(()=>{
dashState.liveSeq++
dashState.liveHandled="id:"+(tid||"")
document.dispatchEvent(new CustomEvent("loya:live-target-changed",{detail:{id:tid||""}}))
dashState.liveHandled=null
showToast(tid?"Live target switched":"No target in use now",undefined,tid?{kind:"target",id:tid}:undefined)
return dashRefresh(true)
}).catch((err)=>{dashState.liveSeq++;dashState.liveSwitch=null;showToast(dashErr(err,"Could not change the live target"),"error");dashRefresh(true)})
}
function dashHandleGridClick(e){
const grid=document.getElementById("dashGrid")
const el=e.target.closest("[data-act]")
if(el&&grid.contains(el)){
if(dashState.editMode&&el.closest(".dash-card-body"))return
return dashHandleAction(el,e)
}
if(dashState.editMode)return
const cardEl=e.target.closest(".dash-card")
if(!cardEl||!grid.contains(cardEl))return
if(e.target.closest("button,a,input,select,textarea,summary,[role=option],[data-health-act],[data-monitor-act],[data-monitor-id]"))return
if(String(window.getSelection?window.getSelection():"").trim())return
DashDetail.open(cardEl.dataset.id)
}
function dashHandleAction(el,e){
const act=el.dataset.act
if(act==="live-switch")return
e.preventDefault()
if(act==="card-open")return DashDetail.open(el.dataset.id)
if(act==="layouts-open")return DashLayouts.open()
if(DashDetail.isOpen()&&DASH_STAY_ACTS.indexOf(act)===-1)DashDetail.close(false)
if(act.indexOf("more-")===0)return DashMore.act(act,el)
if(act==="live-pick")return dashOpenLivePicker(el)
if(act==="goto"){
const page=el.dataset.page
if(page==="terminal")return dashOpenTerminal()
if(page==="targets"&&el.dataset.edit==="live")return dashOpenLiveTargetForm()
return dashQuickGoto(page,()=>{if(page==="targets"&&typeof tgtSwitchTab==="function")tgtSwitchTab(el.dataset.tab||"targets")})
}
if(act==="quick")return dashQuickAction(el.dataset.q)
if(act==="report-open"||act==="report-new"){
if(typeof Reporting==="undefined")return showToast("Reporting is not available","error")
const p=act==="report-new"?Reporting.newReport():Reporting.open(parseInt(el.dataset.id,10))
return Promise.resolve(p).catch((err)=>showToast(dashErr(err,"Could not open the report"),"error"))
}
if(act==="project-open")return dashOpenProject(parseInt(el.dataset.id,10))
if(act==="project-new")return dashNewProject()
if(act==="tool-launch")return dashLaunchTool(el.dataset.id)
if(act==="retry")return dashRefresh(true)
if(act==="edit-layout"){if(!dashState.editMode)toggleDashEditMode();return addDashCard()}
if(act==="feed-open")return dashFeedOpen(el)
if(act==="note-open")return dashQuickGoto("notes",()=>notesOpen(parseInt(el.dataset.id,10)))
if(act==="settings-tab")return dashQuickGoto("settings",()=>{if(typeof setSwitchTab==="function")setSwitchTab(el.dataset.tab)})
if(act==="copy-value"){
const t=dashLiveTarget()
const v=t&&t.values[parseInt(el.dataset.idx,10)]
if(v)dashCopy(v.value,"Copied {"+v.key+"}")
return
}
if(act==="target-edit")return dashOpenLiveTargetForm()
if(act==="missing-key"){
const mp=(dashState.stats||{}).missing_placeholders||{}
if(mp.live)return dashOpenLiveTargetForm(el.dataset.key)
return dashQuickGoto("targets",()=>tgtSwitchTab("targets"))
}
if(act==="job-open"||act==="job-rerun"){
const job=(((dashState.stats||{}).recent_jobs||{}).items||[])[parseInt(el.dataset.idx,10)]
if(!job)return
if(act==="job-open")return dashOpenJob(job)
termRerunJob(job,{}).then(()=>setTimeout(dashRefresh,800)).catch((err)=>showToast(dashErr(err,"Run failed"),"error"))
return
}
if(act==="cmd-open"||act==="cmd-run"||act==="cmd-insert"||act==="cmd-copy"){
const c=dashCmdItem(el)
if(!c)return
if(act==="cmd-open")return dashOpenCommand(c.id,c.src)
if(act==="cmd-copy")return dashCopy(c.resolved||LoyaElements.plain(c.command),"Copied command")
return dashRunCommand(c,act==="cmd-insert")
}
}
function dashHandleGridChange(e){
const el=e.target.closest('[data-act="live-switch"]')
if(el)dashSwitchLive(el.value)
}
function dashApplyCards(cards){
dashState.cards=cards||[]
closeDashPopover()
DashDetail.close(false)
renderDashGrid()
}
function dashBusy(force){
// Do not rebuild the cards under the user while they drag, use a popover or have the live-target select open.
if(dashState.dragId||document.getElementById("dashPopover"))return true
if(force)return false
const a=document.activeElement
return !!(a&&a.tagName==="SELECT"&&a.closest("#dashGrid"))
}
function dashArchSuggestText(data){
if(!data||!data.enabled||!data.total)return ""
return archPlural(data.total,"item")+" not used for "+data.days+" days. Archive them to keep your lists short; nothing is archived until you choose."
}
function dashRenderArchSuggest(data){
const box=document.getElementById("dashArchSuggest")
if(!box)return
const text=dashArchSuggestText(data)
if(!text){box.classList.add("hidden");box.innerHTML="";return}
box.classList.remove("hidden")
box.innerHTML=`<i class="icon icon-archive"></i><span class="arch-dash-text">${archEscape(text)}</span><button type="button" class="arch-btn" data-dash-arch="later">Not now</button><button type="button" class="arch-btn arch-primary" data-dash-arch="review">Review</button>`
box.querySelector('[data-dash-arch="review"]').addEventListener("click",()=>goToPage("archive"))
box.querySelector('[data-dash-arch="later"]').addEventListener("click",()=>bridgeCall("archive.dismiss",[(data.items||[]).map((row)=>row.area+":"+row.key)]).then(()=>dashRenderArchSuggest(null)).catch((err)=>showToast(archErr(err,"Could not hide the suggestion"),"error")))
}
function dashNewCardsButton(label,primary,run){
const button=document.createElement("button")
button.type="button"
button.className="arch-btn"+(primary?" arch-primary":"")
button.textContent=label
button.addEventListener("click",run)
return button
}
function dashRenderNewCards(list){
const box=document.getElementById("dashNewCards")
if(!box)return
const cards=Array.isArray(list)?list.filter((card)=>card&&typeof card.id==="string"&&typeof card.label==="string"):[]
box.textContent=""
if(!cards.length){box.classList.add("hidden");return}
box.classList.remove("hidden")
const icon=document.createElement("i")
icon.className="icon icon-add"
icon.setAttribute("aria-hidden","true")
const text=document.createElement("span")
text.className="arch-dash-text"
text.textContent="New cards are available for your saved layout: "+cards.map((card)=>card.label).join(", ")+"."
box.append(icon,text,dashNewCardsButton("Dismiss",false,dashDismissNewCards),dashNewCardsButton("Add them",true,()=>dashAddNewCards(cards)))
}
function dashDismissNewCards(){
if(dashState.stats)dashState.stats.new_cards=[]
dashRenderNewCards([])
return bridgeCall("dashboard.dismiss_new_cards",[]).catch(()=>null)
}
function dashAddNewCards(cards){
const known=new Set(dashState.cards.map((card)=>card.widget))
cards.filter((card)=>!known.has(card.id)).forEach((card)=>dashState.cards.push({id:card.id+"-"+Math.random().toString(36).slice(2,8),widget:card.id,size:card.size||"1x1.5"}))
persistDashLayout()
renderDashGrid()
return dashDismissNewCards()
}
function dashRefreshArchSuggest(){
return bridgeCall("archive.suggestions",[500]).then(dashRenderArchSuggest).catch(()=>dashRenderArchSuggest(null))
}
function dashWidgetIds(){return Array.from(new Set(dashState.cards.map((card)=>card.widget))).filter((widget)=>DashMore.has(widget))}
function dashCardStats(){
const widgets=dashWidgetIds()
if(!widgets.length)return Promise.resolve({})
return bridgeCall("dashboard.card_stats",[widgets]).catch(()=>({errors:widgets}))
}
function dashMergeStats(stats,more){
const merged=Object.assign({},stats||{},more||{})
merged.errors=((stats||{}).errors||[]).concat((more||{}).errors||[])
return merged
}
function dashRefresh(force,fresh){
// force: the user asked for it (switch, retry, run), so re-render even if the live-target select still has focus.
if(force)dashState.forceRender=true
// One request at a time; a refresh asked for meanwhile runs once more afterwards so it sees the newest data.
if(dashState.pending){dashState.again=true;if(fresh)dashState.againFresh=true;return dashState.pending}
dashState.loading=true
dashRefreshArchSuggest()
const liveSeq=dashState.liveSeq
const more=dashCardStats()
dashState.pending=(fresh?bridgeCall("dashboard.stats",[true]).catch(()=>bridgeCall("dashboard.stats")):bridgeCall("dashboard.stats")).then((stats)=>more.then((extra)=>dashMergeStats(stats,extra))).then((stats)=>{
if(liveSeq!==dashState.liveSeq){dashState.again=true;return}
dashState.stats=stats||{}
dashState.liveSwitch=null
dashRenderNewCards(dashState.stats.new_cards)
DashLayouts.banner(dashState.stats.new_layouts)
}).catch((err)=>{
console.error("dashboard stats failed",err)
dashState.liveSwitch=null
if(!dashState.stats||dashState.stats.__error)dashState.stats={__error:true}
else showToast("Could not refresh the dashboard","error")
}).then(()=>{
dashState.loading=false
dashState.pending=null
// With a follow-up queued, keep the force flag for that run (it renders the newest data).
const force=dashState.forceRender&&!dashState.again
if(!dashState.again)dashState.forceRender=false
if(!dashBusy(force))renderDashGrid()
if(dashState.again){const again=!!dashState.againFresh;dashState.again=false;dashState.againFresh=false;return dashRefresh(false,again)}
})
return dashState.pending
}
function dashStartTimer(){
dashStopTimer()
dashState.timer=setInterval(()=>{
if(!dashPageActive()){dashStopTimer();return}
if(!dashBusy())dashRefresh()
},DASH_REFRESH_MS)
}
function dashStopTimer(){
if(dashState.timer){clearInterval(dashState.timer);dashState.timer=null}
}
function dashOnPageShown(e){
const page=e.detail&&e.detail.page
if(page!=="dashboard"){dashStopTimer();return}
if(!e.detail.first)dashRefresh()
dashStartTimer()
}
function initDashboard(){
return fetch("../pages/dashboard.html").then((r)=>r.text()).then((html)=>{
document.querySelector('.page[data-page="dashboard"]').innerHTML=html
document.getElementById("dashEditBtn").addEventListener("click",toggleDashEditMode)
document.getElementById("dashLayoutsBtn").addEventListener("click",()=>DashLayouts.open())
DashLooks.wire(document.getElementById("dashGrid"))
if(!dashState.ticker)dashState.ticker=setInterval(()=>{if(dashPageActive())DashMore.tick(document)},1000)
const grid=document.getElementById("dashGrid")
grid.addEventListener("click",dashHandleGridClick)
grid.addEventListener("change",dashHandleGridChange)
wireDashQuickActions()
document.addEventListener("keydown",dashHandleKeydown)
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&dashPageActive()){dashRefresh();dashStartTimer()}})
renderDashGrid()
return Promise.all([bridgeCall("dashboard.catalog"),bridgeCall("dashboard.get_layout")])
}).then((results)=>{
dashState.catalog=results[0]
dashState.cards=results[1]
dashState.ready=true
renderDashGrid()
DashLayouts.load()
return dashRefresh()
}).catch((err)=>{
console.error("dashboard init failed",err)
dashState.ready=true
dashState.stats={__error:true}
renderDashGrid()
})
}
document.addEventListener("loya:page-shown",dashOnPageShown)
document.addEventListener("loya:live-target-changed",dashOnLiveChanged)
