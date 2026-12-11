const LoyaHealth=(()=>{
const STATE_ORDER=["bad","warn","info","ok"]
const STATE_TEXT={bad:"Problem",warn:"Warning",info:"Info",ok:"OK"}
const OVERALL_TEXT={bad:"Action needed",warn:"Needs attention",ok:"All good"}
const TARGET_PATTERN=/^(settings|page):([a-z_]{1,30})$/
const CARD_ROWS=6
let openPanel=null
function escapeText(value){
return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function cleanState(state){return STATE_ORDER.indexOf(state)===-1?"info":state}
function cleanSummary(summary){
const source=summary&&typeof summary==="object"?summary:{}
const checks=(Array.isArray(source.checks)?source.checks:[]).filter((check)=>check&&typeof check==="object"&&check.id).map((check)=>{
const action=check.action&&typeof check.action==="object"&&parseTarget(check.action.target)?{label:String(check.action.label||"Open"),target:String(check.action.target)}:null
return {id:String(check.id),area:String(check.area||"Other"),state:cleanState(check.state),title:String(check.title||""),detail:String(check.detail||""),action:action}
})
const counts={bad:0,warn:0,info:0,ok:0}
checks.forEach((check)=>{counts[check.state]+=1})
const overall=counts.bad?"bad":counts.warn?"warn":"ok"
return {overall:overall,counts:counts,checks:sortChecks(checks)}
}
function sortChecks(checks){
return checks.map((check,index)=>({check:check,index:index})).sort((left,right)=>STATE_ORDER.indexOf(left.check.state)-STATE_ORDER.indexOf(right.check.state)||left.index-right.index).map((entry)=>entry.check)
}
function parseTarget(target){
const text=String(target===undefined||target===null?"":target)
if(text==="schedules")return {kind:"schedules",value:""}
const found=TARGET_PATTERN.exec(text)
return found?{kind:found[1],value:found[2]}:null
}
function countText(counts){
const parts=[]
if(counts.bad)parts.push(counts.bad+" problem"+(counts.bad===1?"":"s"))
if(counts.warn)parts.push(counts.warn+" warning"+(counts.warn===1?"":"s"))
parts.push(counts.ok+" OK")
if(counts.info)parts.push(counts.info+" info")
return parts.join(", ")
}
function stateMark(state){
return `<span class="health-dot health-${escapeText(state)}" aria-hidden="true"></span><span class="health-state-text health-text-${escapeText(state)}">${escapeText(STATE_TEXT[state])}</span>`
}
function badgeHtml(summary){
const clean=cleanSummary(summary)
if(!clean.checks.length||clean.overall==="ok")return ""
const count=clean.counts.bad||clean.counts.warn
return `<span class="dash-pill ${clean.overall==="bad"?"bad":"warn"}">${escapeText(count)} ${clean.overall==="bad"?"problem":"warning"}${count===1?"":"s"}</span>`
}
function cardHtml(summary){
const clean=cleanSummary(summary)
if(!clean.checks.length)return `<div class="dash-empty"><div class="dash-empty-text">No health checks available.</div></div>`
const open=clean.checks.filter((check)=>check.state==="bad"||check.state==="warn")
const rows=open.slice(0,CARD_ROWS).map((check)=>`<li><button type="button" class="health-card-row" data-health-act="open" data-health-check="${escapeText(check.id)}" title="${escapeText(check.detail)}">${stateMark(check.state)}<span class="health-card-title">${escapeText(check.title)}</span></button></li>`).join("")
const more=open.length>CARD_ROWS?`<li class="health-card-more">+${open.length-CARD_ROWS} more</li>`:""
const list=open.length?`<ul class="health-card-list">${rows}${more}</ul>`:`<p class="health-card-calm">Every check passed. Open the list to see what was checked.</p>`
return `<div class="health-card"><div class="health-overall health-overall-${clean.overall}" role="status"><span class="health-dot health-${clean.overall}" aria-hidden="true"></span><span class="health-overall-text">${escapeText(OVERALL_TEXT[clean.overall])}</span><span class="health-overall-counts">${escapeText(countText(clean.counts))}</span></div>${list}<button type="button" class="health-all-btn" data-health-act="open">Show all ${clean.checks.length} checks</button></div>`
}
function checkHtml(check){
const action=check.action?`<button type="button" class="health-action" data-health-act="go" data-health-target="${escapeText(check.action.target)}">${escapeText(check.action.label)}</button>`:""
return `<li class="health-check health-check-${escapeText(check.state)}" data-health-id="${escapeText(check.id)}" tabindex="-1"><div class="health-check-head">${stateMark(check.state)}<span class="health-check-area">${escapeText(check.area)}</span></div><div class="health-check-title">${escapeText(check.title)}</div>${check.detail?`<div class="health-check-detail">${escapeText(check.detail)}</div>`:""}${action}</li>`
}
function panelHtml(summary){
const clean=cleanSummary(summary)
const body=clean.checks.length?`<ul class="health-list">${clean.checks.map(checkHtml).join("")}</ul>`:`<p class="health-panel-note">No health checks available.</p>`
return `<div class="health-panel-head"><h2 class="health-panel-title" id="healthPanelTitle">Workspace health</h2><div class="health-panel-buttons"><button type="button" class="health-button" data-health-act="refresh">Refresh</button><button type="button" class="health-button" data-health-act="close">Close</button></div></div><div class="health-overall health-overall-${clean.overall}" role="status"><span class="health-dot health-${clean.overall}" aria-hidden="true"></span><span class="health-overall-text">${escapeText(OVERALL_TEXT[clean.overall])}</span><span class="health-overall-counts">${escapeText(countText(clean.counts))}</span></div><p class="health-panel-note">Checked on this computer, nothing is sent anywhere. The buttons only open the place where you change it.</p><div class="health-panel-body">${body}</div>`
}
function currentSummary(){
return typeof dashState!=="undefined"&&dashState.stats?dashState.stats.workspace_health:null
}
function closePanel(){
if(!openPanel)return
const panel=openPanel
openPanel=null
document.removeEventListener("keydown",panel.onKey,true)
panel.overlay.remove()
try{if(panel.before&&panel.before.focus&&document.contains(panel.before))panel.before.focus()}catch(_){}
}
function focusCheck(drawer,checkId){
const items=Array.from(drawer.querySelectorAll(".health-check"))
const wanted=items.find((item)=>item.dataset.healthId===checkId)
const target=wanted||drawer.querySelector('[data-health-act="close"]')
if(!target)return
if(wanted&&wanted.scrollIntoView)wanted.scrollIntoView({block:"center"})
try{target.focus({preventScroll:!!wanted})}catch(_){}
}
function showPanel(checkId){
closePanel()
const overlay=document.createElement("div")
overlay.className="confirm-overlay health-overlay"
const drawer=document.createElement("div")
drawer.className="glass-panel health-panel"
drawer.setAttribute("role","dialog")
drawer.setAttribute("aria-modal","true")
drawer.setAttribute("aria-labelledby","healthPanelTitle")
drawer.innerHTML=panelHtml(currentSummary())
overlay.append(drawer)
const onKey=(event)=>{
if(typeof confirmTrapKey==="function"){confirmTrapKey(event,drawer,closePanel);return}
if(event.key==="Escape"){event.preventDefault();closePanel()}
}
openPanel={overlay:overlay,drawer:drawer,onKey:onKey,before:document.activeElement}
overlay.addEventListener("mousedown",(event)=>{if(event.target===overlay)closePanel()})
document.addEventListener("keydown",onKey,true)
document.body.append(overlay)
focusCheck(drawer,checkId||"")
}
function refreshPanel(){
if(!openPanel)return Promise.resolve()
const panel=openPanel
const load=typeof dashRefresh==="function"?Promise.resolve(dashRefresh(true,true)):Promise.resolve()
return load.then(()=>{
if(openPanel!==panel)return
panel.drawer.innerHTML=panelHtml(currentSummary())
focusCheck(panel.drawer,"")
if(typeof showToast==="function")showToast("Workspace health checked again","success")
})
}
function navigate(target){
const found=parseTarget(target)
if(!found)return Promise.resolve(false)
closePanel()
if(found.kind==="schedules"){
if(typeof LoyaSchedules==="undefined")return Promise.resolve(false)
LoyaSchedules.openDrawer({})
return Promise.resolve(true)
}
if(found.kind==="settings")return typeof openSettingsTab==="function"?Promise.resolve(openSettingsTab(found.value)):Promise.resolve(false)
return typeof goToPage==="function"?Promise.resolve(goToPage(found.value)).then(()=>true):Promise.resolve(false)
}
function handleClick(event){
const control=event.target&&event.target.closest?event.target.closest("[data-health-act]"):null
if(!control)return
const act=control.dataset.healthAct
event.preventDefault()
if(act==="open")return showPanel(control.dataset.healthCheck||"")
if(act==="close")return closePanel()
if(act==="refresh")return refreshPanel()
if(act==="go")return navigate(control.dataset.healthTarget)
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("click",handleClick)
return {cardHtml,badgeHtml,panelHtml,cleanSummary,sortChecks,parseTarget,countText,showPanel,closePanel,navigate}
})()
