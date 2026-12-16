const DashHero=(()=>{
const WIDGET="welcome"
const DAYS=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"]
const MONTHS=["January","February","March","April","May","June","July","August","September","October","November","December"]
const ACTIONS=[["note","New note","edit"],["terminal","Terminal","command-line"],["import","Import scan","upload"]]
function number(value){return Math.max(0,Math.round(Number(value)||0))}
function greeting(hour){
const at=Number(hour)
if(at>=5&&at<12)return "Good morning"
if(at>=12&&at<18)return "Good afternoon"
if(at>=18&&at<23)return "Good evening"
return "Working late"
}
function dateLine(now){return DAYS[now.getDay()]+", "+now.getDate()+" "+MONTHS[now.getMonth()]}
function severityNote(counts){
const critical=number(counts&&counts.critical),high=number(counts&&counts.high)
if(critical)return {level:"critical",text:critical+" critical"}
if(high)return {level:"high",text:high+" high"}
return null
}
function numbers(stats){
const data=stats||{}
const jobs=(data.kpi||{}).jobs||{}
const series=Array.isArray(jobs.series)?jobs.series:[]
const reports=data.reports||{}
const changes=data.monitor_changes||{}
const running=number((data.recent_jobs||{}).running||jobs.value)
const worst=severityNote(reports.open_by_severity)
const changed=severityNote(changes.severity)
return [
{id:"jobs",icon:"command-line",label:"Jobs today",value:number(series[series.length-1]),note:running?running+" running":number(jobs.failed_day)?number(jobs.failed_day)+" failed":"",state:running?"running":number(jobs.failed_day)?"failed":"",act:"goto",attrs:' data-page="terminal"'},
{id:"findings",icon:"bug",label:"Open findings",value:number(reports.open_findings),note:worst?worst.text:"",severity:worst?worst.level:"",act:"more-board",attrs:""},
{id:"changes",icon:"monitor",label:"Changes, "+(number(changes.days)||7)+" days",value:number(changes.total),note:changed?changed.text:"",severity:changed?changed.level:"",act:"goto",attrs:' data-page="targets"'}
]
}
function numberHtml(item){
const mark=item.severity?`<span class="sev-pill is-quiet" data-sev="${dashEsc(item.severity)}">${dashEsc(item.note)}</span>`:item.state?`<span class="state-pill is-quiet" data-state="${dashEsc(item.state)}">${dashEsc(item.note)}</span>`:""
return `<button type="button" class="dash-hero-stat" data-act="${dashEsc(item.act)}"${item.attrs} data-fx="ripple" aria-label="${dashEsc(item.label+": "+item.value+(item.note?", "+item.note:""))}"><span class="dash-hero-stat-icon" aria-hidden="true">${dashIcon(item.icon)}</span><span class="dash-hero-num" data-fx="count" data-fx-key="hero.${dashEsc(item.id)}">${dashEsc(item.value)}</span><span class="dash-hero-stat-label">${dashEsc(item.label)}</span>${mark}</button>`
}
function targetHtml(live){
const data=live||{}
const target=data.target
if(!target)return `<div class="dash-hero-tile is-empty"><span class="dash-hero-tile-kicker">${dashIcon("target")}Live target</span><span class="dash-hero-tile-name">None picked</span><span class="dash-hero-tile-meta">Commands fill in from the live target</span><span class="dash-hero-tile-actions">${(data.targets||[]).length?dashBtn("live-pick","Pick a live target","target","","dash-link-btn"):dashBtn("quick","Add profile","add",' data-q="target"',"dash-link-btn")}</span></div>`
const meta=[target.kind_label,target.engagement_label].filter(Boolean).join(" · ")
return `<div class="dash-hero-tile"><span class="dash-hero-tile-kicker">${dashIcon("target")}Live target<span class="dash-hero-live-dot" aria-hidden="true"></span></span><span class="dash-hero-tile-name" title="${dashEsc(target.name)}">${dashEsc(target.name)}</span><span class="dash-hero-tile-meta">${dashEsc(meta||"Live now")}</span><span class="dash-hero-tile-actions">${dashBtn("live-pick","Switch","shuffle","","dash-link-btn")}${dashBtn("target-edit","Open","arrow-right","","dash-link-btn")}</span></div>`
}
function projectState(project){
if(number(project.overdue_tasks))return {state:"failed",text:project.overdue_tasks+" overdue"}
if(typeof project.days_left==="number"&&project.days_left<0)return {state:"failed",text:"Ended "+Math.abs(project.days_left)+"d ago"}
if(typeof project.days_left==="number")return {state:project.days_left<=3?"held":"running",text:project.days_left===0?"Ends today":project.days_left+"d left"}
if(project.status==="on_hold")return {state:"held",text:"On hold"}
if(project.status==="planned")return {state:"review",text:"Planned"}
return {state:"running",text:project.status_label||"Active"}
}
function projectHtml(projects){
const items=(projects&&projects.items)||[]
const project=items.find((item)=>item.status==="active")||items[0]
if(!project)return `<div class="dash-hero-tile is-empty"><span class="dash-hero-tile-kicker">${dashIcon("briefcase")}Project</span><span class="dash-hero-tile-name">No open project</span><span class="dash-hero-tile-meta">Group targets, reports and notes for one client</span><span class="dash-hero-tile-actions">${dashBtn("project-new","New project","add","","dash-link-btn")}</span></div>`
const state=projectState(project)
const tasks=number(project.open_tasks)?number(project.open_tasks)+" open task"+(number(project.open_tasks)===1?"":"s"):""
return `<div class="dash-hero-tile"><span class="dash-hero-tile-kicker">${dashIcon("briefcase")}Active project</span><span class="dash-hero-tile-name" title="${dashEsc(project.name)}">${dashEsc(project.name)}</span><span class="dash-hero-tile-meta">${dashEsc([project.client,tasks].filter(Boolean).join(" · ")||project.status_label||"")}</span><span class="dash-hero-tile-actions"><span class="state-pill" data-state="${dashEsc(state.state)}">${dashEsc(state.text)}</span>${dashBtn("project-open","Open","arrow-right",` data-id="${dashEsc(project.id)}"`,"dash-link-btn")}</span></div>`
}
function body(stats,now){
const moment=now instanceof Date?now:new Date()
const data=stats||{}
const workspace=(data.live_target||{}).profile||(data.active_engagement||{}).name||""
const actions=ACTIONS.map((item)=>`<button type="button" class="dash-hero-action" data-act="quick" data-q="${item[0]}" data-fx="ripple" title="${dashEsc(item[1])}">${dashIcon(item[2])}<span>${dashEsc(item[1])}</span></button>`).join("")
return `<div class="dash-hero" data-fx="reveal" data-fx-key="hero"><div class="dash-hero-lead"><div class="dash-hero-greeting">${dashEsc(greeting(moment.getHours()))}</div><div class="dash-hero-date">${dashEsc(dateLine(moment))}${workspace?`<span class="dash-hero-workspace">${dashEsc(workspace)}</span>`:""}</div><div class="dash-hero-actions">${actions}</div></div><div class="dash-hero-context">${targetHtml(data.live_target)}${projectHtml(data.active_projects)}</div><div class="dash-hero-stats" role="group" aria-label="Today">${numbers(data).map(numberHtml).join("")}</div></div>`
}
return {WIDGET,body,greeting,dateLine,numbers,projectState}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=DashHero
