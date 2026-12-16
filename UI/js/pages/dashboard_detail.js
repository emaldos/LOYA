const DashDetail=(()=>{
const OPEN_IN={
notes_count:["Notes","goto",' data-page="notes"'],recent_notes:["Notes","goto",' data-page="notes"'],pinned_notes:["Notes","goto",' data-page="notes"'],notes_by_group:["Notes","goto",' data-page="notes"'],capture_inbox:["Notes","goto",' data-page="notes"'],
commands_count:["Commands","goto",' data-page="commands"'],most_used_commands:["Commands","goto",' data-page="commands"'],favorite_snippets:["Commands","goto",' data-page="commands"'],
targets_count:["Profiles","goto",' data-page="targets"'],engagements:["Profiles","goto",' data-page="targets"'],live_target:["Profiles","goto",' data-page="targets"'],active_engagement:["Profiles","goto",' data-page="targets"'],missing_placeholders:["Elements","goto",' data-page="targets" data-tab="elements"'],
terminal_jobs:["Terminal","goto",' data-page="terminal"'],recent_jobs:["Terminal","goto",' data-page="terminal"'],
reports:["Reporting","goto",' data-page="reporting"'],findings_board:["Findings board","more-board",""],recent_evidence:["Evidence manager","more-evidence",""],
active_projects:["Projects","goto",' data-page="projects"'],project_time:["Projects","goto",' data-page="projects"'],pivot_status:["Projects","goto",' data-page="projects"'],
tools_launch:["Tools","goto",' data-page="tools"'],schedules:["Schedules","more-schedules",""],cve_watch:["CVE news","more-cve",""],osint_summary:["OSINT","more-osint",""],loot_counts:["Loot","more-loot",""],team_chat:["Team chat","more-chat",""],
security_health:["Security settings","settings-tab",' data-tab="security"'],backup_status:["Backup settings","settings-tab",' data-tab="backup"'],update_status:["Update settings","settings-tab",' data-tab="update"'],recycle_bin_count:["Archive","goto",' data-page="archive"']
}
const KPI_KEYS={notes_count:["notes","Notes created"],commands_count:["commands","Commands created"],targets_count:["targets","Profiles created"],terminal_jobs:["jobs","Jobs started"]}
let current=null
function overlay(){return document.getElementById("dashDetailOverlay")}
function isOpen(){return !!overlay()}
function card(){return current?dashState.cards[dashCardIndex(current.id)]||null:null}
function dayLabels(count){
const out=[]
const now=new Date()
for(let index=count-1;index>=0;index--){
const day=new Date(now.getFullYear(),now.getMonth(),now.getDate()-index)
out.push(index===0?"Today":day.toLocaleDateString(undefined,{weekday:"short"}).slice(0,2)+" "+day.getDate())
}
return out
}
function fact(label,value){return `<div class="dash-fact"><span class="dash-fact-value">${dashEsc(value)}</span><span class="dash-fact-label">${dashEsc(label)}</span></div>`}
function kpiExtra(widget,stats){
const spec=KPI_KEYS[widget]
const data=(stats.kpi||{})[spec[0]]
if(!data||!(data.series||[]).length)return ""
const series=data.series.map((value)=>Number(value)||0)
const labels=dayLabels(series.length)
const total=series.reduce((sum,value)=>sum+value,0)
const best=Math.max(...series)
const days=series.map((value,index)=>({label:labels[index],seconds:value}))
return `<div class="dash-detail-block"><div class="dash-tools-head">${dashEsc(spec[1])}, last ${series.length} days</div>${DashMore.columns(days,(value)=>String(value))}<div class="dash-facts">${fact("in "+series.length+" days",total)}${fact("this week",Number(data.week)||0)}${fact("per day on average",(total/series.length).toFixed(1))}${fact("busiest day",best)}</div></div>`
}
function heatExtra(stats){
const days=(stats.activity_heat||{}).days||[]
if(!days.length)return ""
const sum=(key)=>days.reduce((total,day)=>total+(Number(day[key])||0),0)
const busiest=days.slice().sort((a,b)=>b.total-a.total).filter((day)=>day.total>0).slice(0,5)
const list=busiest.length?`<div class="dash-tools-head">Busiest days</div>${DashMore.bars(busiest.map((day)=>({label:day.label,count:day.total})))}`:""
return `<div class="dash-detail-block"><div class="dash-tools-head">By kind</div>${DashMore.bars([{label:"Note edits",count:sum("notes")},{label:"Command changes and runs",count:sum("commands")},{label:"Terminal jobs",count:sum("jobs")}])}${list}</div>`
}
function groupsExtra(stats){
const entries=Object.entries(stats.notes_by_group||{}).sort((a,b)=>b[1]-a[1])
if(!entries.length)return ""
return `<div class="dash-detail-block"><div class="dash-tools-head">Every group</div>${DashMore.bars(entries.map((entry)=>({label:entry[0],count:entry[1]})))}</div>`
}
function statusExtra(stats){
const statuses=(stats.engagements||{}).statuses||[]
if(!statuses.length||!Number((stats.engagements||{}).total))return ""
return `<div class="dash-detail-block"><div class="dash-tools-head">By status</div>${DashMore.bars(statuses.map((status)=>({label:status.label,count:status.count})))}</div>`
}
function extra(widget,stats){
if(!stats||stats.__error)return ""
if(KPI_KEYS[widget])return kpiExtra(widget,stats)
if(widget==="activity_heat")return heatExtra(stats)
if(widget==="notes_by_group")return groupsExtra(stats)
if(widget==="engagements")return statusExtra(stats)
return ""
}
function bodyHtml(widget,stats,kind){
if(DashMore.has(widget)&&stats&&!stats.__error&&(stats.errors||[]).indexOf(widget)===-1)return DashMore.body(widget,stats,true)
return renderCardBody(widget,stats,kind)
}
function fill(){
const box=overlay()
const item=card()
if(!box||!item)return
const meta=widgetMeta(dashState.catalog,item.widget)
const main=box.querySelector(".dash-detail-main")
const side=box.querySelector(".dash-detail-extra")
main.dataset.kind=meta.kind||"stat"
main.innerHTML=bodyHtml(item.widget,dashState.stats,meta.kind)
const more=extra(item.widget,dashState.stats)
side.innerHTML=more
side.classList.toggle("hidden",!more)
box.querySelector(".dash-detail-badge").innerHTML=dashCardBadge(item.widget,dashState.stats)
if(typeof DashMore!=="undefined")DashMore.tick(box)
}
function refresh(){
const box=overlay()
if(!box)return
if(!card()){close(false);return}
const active=document.activeElement
if(active&&box.contains(active)&&/^(INPUT|SELECT|TEXTAREA)$/.test(active.tagName))return
let keep=null
if(active&&box.querySelector(".dash-detail-body").contains(active))keep={act:active.dataset.act||"",idx:active.dataset.idx||"",id:active.dataset.id||""}
const scroll=box.querySelector(".dash-detail-body").scrollTop
fill()
box.querySelector(".dash-detail-body").scrollTop=scroll
if(keep){
const found=Array.from(box.querySelectorAll(".dash-detail-body [data-act]")).find((node)=>(node.dataset.act||"")===keep.act&&(node.dataset.idx||"")===keep.idx&&(node.dataset.id||"")===keep.id)
;(found||box.querySelector(".dash-detail-close")).focus()
}
}
function close(restore){
const box=overlay()
if(!box)return
const id=current&&current.id
box.remove()
current=null
if(restore===false||!id)return
const opener=document.querySelector(`#dashGrid .dash-card[data-id="${CSS.escape(id)}"] .dash-card-open`)
if(opener)opener.focus()
}
function onKey(event){
const box=overlay()
if(!box||document.getElementById("dashPopover")||document.querySelector(".confirm-overlay"))return
confirmTrapKey(event,box.querySelector(".dash-detail"),()=>close())
}
function onClick(event){
const box=overlay()
if(event.target===box){close();return}
const control=event.target.closest("[data-act],[data-health-act],[data-monitor-act]")
if(!control)return
if(control.dataset.act==="detail-close"){close();return}
if(control.dataset.healthAct||control.dataset.monitorAct){close(false);return}
dashHandleAction(control,event)
}
function open(id){
const item=dashState.cards[dashCardIndex(id)]
if(!item||dashState.editMode)return
close(false)
closeDashPopover()
current={id}
const meta=widgetMeta(dashState.catalog,item.widget)
const look=item.look||{}
const target=OPEN_IN[item.widget]
const box=document.createElement("div")
box.id="dashDetailOverlay"
box.className="dash-detail-overlay"
box.innerHTML=`<section class="dash-detail glass-panel" role="dialog" aria-modal="true" aria-labelledby="dashDetailTitle"${look.accent?` data-accent="${dashEsc(look.accent)}"`:""}><header class="dash-detail-head"><span class="dash-detail-icon">${dashIcon(look.icon||meta.icon)}</span><div class="dash-detail-titles"><h2 class="dash-detail-title" id="dashDetailTitle">${dashEsc(meta.label)}</h2><p class="dash-detail-desc">${dashEsc(meta.description||"")}</p></div><span class="dash-detail-badge"></span><button type="button" class="dash-detail-close" data-act="detail-close" title="Close (Esc)" aria-label="Close">${dashIcon("close")}</button></header><div class="dash-detail-body"><div class="dash-detail-main dash-card-body"></div><aside class="dash-detail-extra hidden" aria-label="More details"></aside></div><footer class="dash-detail-foot"><span class="dash-foot-note">Esc closes this card</span>${target?`<button type="button" class="dash-detail-go" data-act="${dashEsc(target[1])}"${target[2]}>${dashIcon("arrow-right")}<span>Open in ${dashEsc(target[0])}</span></button>`:""}</footer></section>`
box.addEventListener("mousedown",(event)=>{if(event.target===box)event.preventDefault()})
box.addEventListener("click",onClick)
box.addEventListener("change",dashHandleGridChange)
box.addEventListener("keydown",onKey)
;(document.getElementById("content")||document.body).appendChild(box)
fill()
box.querySelector(".dash-detail-close").focus()
}
return {open,close,refresh,isOpen,extra,OPEN_IN}
})()
