const PROJECTS_VIEWS=["projects","calendar","tasks","lessons"]
const PROJECTS_CALENDAR_WEEKDAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
const PROJECTS_CALENDAR_MONTHS=["January","February","March","April","May","June","July","August","September","October","November","December"]
const PROJECTS_CALENDAR_CELL_MAX=3
const PROJECTS_CALENDAR_AGENDA_BACK=7
const PROJECTS_CALENDAR_AGENDA_AHEAD=180
const projectsCalendarState={view:"projects",mode:"month",cursor:"",data:null,loading:false,error:"",hidden:{},allWorkspaces:false,token:0,focusDay:""}
function projectsCalendarPad(number){return (number<10?"0":"")+number}
function projectsCalendarIso(year,monthIndex,day){const date=new Date(Date.UTC(year,monthIndex,day));return date.getUTCFullYear()+"-"+projectsCalendarPad(date.getUTCMonth()+1)+"-"+projectsCalendarPad(date.getUTCDate())}
function projectsCalendarParts(iso){const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso||""));return match?[Number(match[1]),Number(match[2])-1,Number(match[3])]:null}
function projectsCalendarAddDays(iso,days){const parts=projectsCalendarParts(iso);return parts?projectsCalendarIso(parts[0],parts[1],parts[2]+days):""}
function projectsCalendarToday(){const now=new Date();return now.getFullYear()+"-"+projectsCalendarPad(now.getMonth()+1)+"-"+projectsCalendarPad(now.getDate())}
function projectsCalendarMonthStart(iso){const parts=projectsCalendarParts(iso);return parts?projectsCalendarIso(parts[0],parts[1],1):""}
function projectsCalendarShiftMonth(iso,months){const parts=projectsCalendarParts(iso);return parts?projectsCalendarIso(parts[0],parts[1]+months,1):""}
function projectsCalendarWeekday(iso){const parts=projectsCalendarParts(iso);return parts?(new Date(Date.UTC(parts[0],parts[1],parts[2])).getUTCDay()+6)%7:0}
function projectsCalendarMonthGrid(cursor){
const first=projectsCalendarMonthStart(cursor)
if(!first)return []
const start=projectsCalendarAddDays(first,-projectsCalendarWeekday(first))
const last=projectsCalendarAddDays(projectsCalendarShiftMonth(first,1),-1)
const weeks=Math.ceil((projectsCalendarWeekday(first)+projectsCalendarParts(last)[2])/7)
return Array.from({length:weeks*7},(_,index)=>projectsCalendarAddDays(start,index))
}
function projectsCalendarMonthLabel(cursor){const parts=projectsCalendarParts(cursor);return parts?PROJECTS_CALENDAR_MONTHS[parts[1]]+" "+parts[0]:""}
function projectsCalendarDayLabel(iso){const parts=projectsCalendarParts(iso);return parts?PROJECTS_CALENDAR_WEEKDAYS[projectsCalendarWeekday(iso)]+" "+parts[2]+" "+PROJECTS_CALENDAR_MONTHS[parts[1]].slice(0,3)+" "+parts[0]:""}
function projectsCalendarRange(mode,cursor,today){
if(mode==="agenda")return {start:projectsCalendarAddDays(today,-PROJECTS_CALENDAR_AGENDA_BACK),end:projectsCalendarAddDays(today,PROJECTS_CALENDAR_AGENDA_AHEAD)}
const grid=projectsCalendarMonthGrid(cursor)
return {start:grid[0]||"",end:grid[grid.length-1]||""}
}
function projectsCalendarVisible(items,hidden){return (items||[]).filter((item)=>item&&!(hidden&&hidden[item.kind]))}
function projectsCalendarRank(item){return (item.end_date&&item.end_date!==item.date?"0":item.time?"2":"1")+(item.time||"")}
function projectsCalendarSorted(list){return list.map((item,index)=>[projectsCalendarRank(item),index,item]).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:a[1]-b[1]).map((entry)=>entry[2])}
function projectsCalendarByDay(items,start,end){
const days={}
;(items||[]).forEach((item)=>{
let day=item.date<start?start:item.date
const last=(item.end_date||item.date)>end?end:(item.end_date||item.date)
for(let guard=0;day&&day<=last&&guard<400;guard++){(days[day]=days[day]||[]).push(item);day=projectsCalendarAddDays(day,1)}
})
Object.keys(days).forEach((day)=>{days[day]=projectsCalendarSorted(days[day])})
return days
}
function projectsCalendarDaysLeft(iso,today){const a=projectsCalendarParts(iso),b=projectsCalendarParts(today);return a&&b?Math.round((Date.UTC(a[0],a[1],a[2])-Date.UTC(b[0],b[1],b[2]))/86400000):0}
function projectsCalendarWhen(daysLeft){
if(daysLeft===0)return "today"
if(daysLeft===1)return "tomorrow"
if(daysLeft===-1)return "yesterday"
return daysLeft>0?"in "+daysLeft+" days":(-daysLeft)+" days ago"
}
function projectsCalendarReminderText(item){
const days=((item&&item.reminders)||[]).slice().sort((a,b)=>b-a)
if(!days.length||item.done)return ""
const parts=days.map((count)=>count===0?"on the day":count===1?"1 day before":count+" days before")
return "Reminder "+(parts.length>1?parts.slice(0,-1).join(", ")+" and "+parts[parts.length-1]:parts[0])
}
function projectsCalendarAgenda(items,today,showPast){
const groups=[]
;(items||[]).forEach((item)=>{
const last=item.end_date||item.date
if(!showPast&&last<today)return
const day=item.date<today&&last>=today&&!showPast?today:item.date
let group=groups.find((entry)=>entry.date===day)
if(!group){group={date:day,items:[]};groups.push(group)}
group.items.push(item)
})
groups.sort((a,b)=>a.date<b.date?-1:a.date>b.date?1:0)
groups.forEach((group)=>{group.items=projectsCalendarSorted(group.items)})
return groups
}
function projectsCalendarItemTitle(item){return item.kind==="milestone"&&item.detail?item.title+" ("+item.detail+")":item.title}
function projectsCalendarTip(item){return [item.kind_label,projectsCalendarItemTitle(item),item.project?item.project.name:"",item.time,item.end_date&&item.end_date!==item.date?item.date+" to "+item.end_date:"",projectsCalendarReminderText(item)].filter(Boolean).join(" | ")}
function projectsCalendarChipHtml(item,day){
const span=item.end_date&&item.end_date!==item.date
const edge=span?(day===item.date?" is-span-start":day===item.end_date?" is-span-end":" is-span-mid"):""
return '<button type="button" class="pj-cal-chip'+edge+(item.done?" is-done":"")+'" data-kind="'+projectsEscape(item.kind)+'" data-cal-item="'+projectsEscape(item.id)+'" title="'+projectsEscape(projectsCalendarTip(item))+'"><span class="pj-cal-mark" aria-hidden="true"></span><span class="pj-cal-chip-text">'+(item.time&&!span?'<b>'+projectsEscape(item.time)+'</b> ':"")+projectsEscape(item.title)+'</span>'+(projectsCalendarReminderText(item)?'<i class="icon icon-bell" aria-hidden="true"></i>':"")+'</button>'
}
function projectsCalendarCellHtml(day,items,cursor,today){
const parts=projectsCalendarParts(day)
const outside=projectsCalendarMonthStart(day)!==projectsCalendarMonthStart(cursor)
const shown=items.slice(0,PROJECTS_CALENDAR_CELL_MAX)
const more=items.length-shown.length
return '<div class="pj-cal-cell'+(outside?" is-outside":"")+(day===today?" is-today":"")+(projectsCalendarWeekday(day)>4?" is-weekend":"")+'" data-day="'+day+'" role="gridcell" aria-label="'+projectsEscape(projectsCalendarDayLabel(day)+(items.length?", "+projectsPlural(items.length,"item"):""))+'"><span class="pj-cal-date">'+parts[2]+'</span>'+shown.map((item)=>projectsCalendarChipHtml(item,day)).join("")+(more>0?'<button type="button" class="pj-cal-more" data-cal-day="'+day+'">+'+more+' more</button>':"")+'</div>'
}
function projectsCalendarMonthHtml(items,cursor,today){
const grid=projectsCalendarMonthGrid(cursor)
const days=projectsCalendarByDay(items,grid[0],grid[grid.length-1])
return '<div class="pj-cal-month" role="grid" aria-label="'+projectsEscape(projectsCalendarMonthLabel(cursor))+'"><div class="pj-cal-weekdays" role="row">'+PROJECTS_CALENDAR_WEEKDAYS.map((name)=>'<span role="columnheader">'+name+'</span>').join("")+'</div><div class="pj-cal-grid pj-cal-weeks-'+(grid.length/7)+'">'+grid.map((day)=>projectsCalendarCellHtml(day,days[day]||[],cursor,today)).join("")+'</div></div>'
}
function projectsCalendarRowHtml(item,today){
const reminder=projectsCalendarReminderText(item)
const span=item.end_date&&item.end_date!==item.date?'<span class="pj-cal-row-span">until '+projectsEscape(projectsCalendarDayLabel(item.end_date))+'</span>':""
return '<button type="button" class="pj-cal-row'+(item.done?" is-done":"")+'" data-kind="'+projectsEscape(item.kind)+'" data-cal-item="'+projectsEscape(item.id)+'"><span class="pj-cal-mark" aria-hidden="true"></span><span class="pj-cal-row-time">'+projectsEscape(item.time||"All day")+'</span><span class="pj-cal-row-main"><span class="pj-cal-row-title">'+projectsEscape(projectsCalendarItemTitle(item))+'</span><span class="pj-cal-row-meta"><span class="pj-cal-row-kind">'+projectsEscape(item.kind_label)+'</span>'+(item.project?'<span class="pj-cal-row-project '+projectsColorClass(item.project.color)+'"><span class="pj-dot" aria-hidden="true"></span>'+projectsEscape(item.project.name)+'</span>':"")+span+(item.kind!=="milestone"&&item.detail?'<span>'+projectsEscape(item.detail)+'</span>':"")+'</span></span>'+(item.done?'<span class="pj-chip">Done</span>':"")+(reminder?'<span class="pj-cal-remind" title="'+projectsEscape(reminder+". Alerts are sent by LOYA alerts.")+'"><i class="icon icon-bell" aria-hidden="true"></i>'+projectsEscape(reminder.replace(/^Reminder /,""))+'</span>':"")+'</button>'
}
function projectsCalendarAgendaHtml(items,today){
const groups=projectsCalendarAgenda(items,today,false)
if(!groups.length)return '<div class="pj-view-empty">'+projectsEmptyHtml("Nothing is planned from today on. Project dates, report milestones, test windows, scheduled runs and OSINT end dates show up here.",[])+'</div>'
return '<div class="pj-cal-agenda">'+groups.map((group)=>{
const left=projectsCalendarDaysLeft(group.date,today)
return '<section class="pj-cal-day'+(group.date===today?" is-today":"")+'" data-day="'+group.date+'"><header class="pj-cal-day-head"><b>'+projectsEscape(projectsCalendarDayLabel(group.date))+'</b><span>'+projectsEscape(projectsCalendarWhen(left))+'</span></header>'+group.items.map((item)=>projectsCalendarRowHtml(item,today)).join("")+'</section>'
}).join("")+'</div>'
}
function projectsCalendarLegendHtml(kinds,hidden){return '<div class="pj-cal-legend" role="group" aria-label="Show on the calendar">'+(kinds||[]).map((kind)=>'<button type="button" class="pj-cal-kind'+(hidden&&hidden[kind.id]?"":" is-on")+'" data-kind="'+projectsEscape(kind.id)+'" data-cal-kind="'+projectsEscape(kind.id)+'" aria-pressed="'+(hidden&&hidden[kind.id]?"false":"true")+'"><span class="pj-cal-mark" aria-hidden="true"></span>'+projectsEscape(kind.label)+'<span class="pj-cal-count">'+Number(kind.count||0)+'</span></button>').join("")+'</div>'}
function projectsCalendarToolbarHtml(state,today){
const month=state.mode==="month"
return '<div class="pj-cal-bar"><div class="pj-cal-nav">'+(month?'<button type="button" class="pj-btn pj-btn-icon" data-cal-act="prev" title="Previous month" aria-label="Previous month"><i class="icon icon-arrow-left"></i></button><button type="button" class="pj-btn pj-btn-icon" data-cal-act="next" title="Next month" aria-label="Next month"><i class="icon icon-arrow-right"></i></button>':"")+'<h3 class="pj-cal-title">'+projectsEscape(month?projectsCalendarMonthLabel(state.cursor):"Agenda")+'</h3>'+(month?'<button type="button" class="pj-btn pj-btn-small" data-cal-act="today"'+(projectsCalendarMonthStart(state.cursor)===projectsCalendarMonthStart(today)?" disabled":"")+'>Today</button>':'<span class="pj-card-note">From today, the next '+PROJECTS_CALENDAR_AGENDA_AHEAD+' days</span>')+'</div><div class="pj-cal-tools"><label class="pj-cal-check"><input type="checkbox" data-cal-act="all"'+(state.allWorkspaces?" checked":"")+'><span>All workspaces</span></label><div class="pj-segment" role="group" aria-label="Calendar view"><button type="button" data-cal-mode="month" class="'+(month?"is-on":"")+'" aria-pressed="'+(month?"true":"false")+'">Month</button><button type="button" data-cal-mode="agenda" class="'+(month?"":"is-on")+'" aria-pressed="'+(month?"false":"true")+'">Agenda</button></div></div></div>'
}
function projectsCalendarHtml(state,today){
const data=state.data
const body=state.error?'<div class="pj-view-empty">'+projectsEmptyHtml(state.error,[])+'</div>':!data?'<p class="pj-card-note pj-view-loading">Loading the calendar...</p>':state.mode==="month"?projectsCalendarMonthHtml(projectsCalendarVisible(data.items,state.hidden),state.cursor,today):projectsCalendarAgendaHtml(projectsCalendarVisible(data.items,state.hidden),today)
return '<div class="pj-cal">'+projectsCalendarToolbarHtml(state,today)+(data?projectsCalendarLegendHtml(data.kinds,state.hidden):"")+'<div class="pj-cal-body">'+body+'</div><p class="pj-card-note pj-cal-foot"><i class="icon icon-bell" aria-hidden="true"></i>Reminders come from LOYA alerts: project start and end, report milestone reminders and the OSINT retention date.</p></div>'
}
function projectsCalendarPanel(){return typeof document!=="undefined"?document.getElementById("projectsViewPanel"):null}
function projectsCalendarDraw(){
const panel=projectsCalendarPanel()
if(!panel||projectsCalendarState.view!=="calendar")return
const draw=()=>{panel.innerHTML=projectsCalendarHtml(projectsCalendarState,projectsCalendarToday())}
if(typeof projectsKeepFocus==="function")projectsKeepFocus(panel,draw)
else draw()
if(projectsCalendarState.focusDay){const section=panel.querySelector('.pj-cal-day[data-day="'+projectsCalendarState.focusDay+'"]');projectsCalendarState.focusDay="";if(section&&typeof section.scrollIntoView==="function")section.scrollIntoView({block:"start"})}
}
function projectsCalendarLoad(){
const state=projectsCalendarState
const today=projectsCalendarToday()
if(!state.cursor)state.cursor=projectsCalendarMonthStart(today)
const range=projectsCalendarRange(state.mode,state.cursor,today)
const token=++state.token
state.loading=true
return projectsCall("calendar",[range.start,range.end,state.allWorkspaces,new Date().getTimezoneOffset()]).then((data)=>{
if(token!==state.token)return
state.loading=false;state.error="";state.data=data&&Array.isArray(data.items)?data:{items:[],kinds:[]}
projectsCalendarDraw()
}).catch((error)=>{
if(token!==state.token)return
state.loading=false;state.data=null;state.error=projectsErrorText(error,"Could not load the calendar")
projectsCalendarDraw()
})
}
function projectsCalendarOpenItem(item){
const target=(item&&item.open)||{}
const projectId=target.project_id||(item&&item.project&&item.project.id)
if(target.kind==="report"&&typeof goToPage==="function")return Promise.resolve(goToPage("reporting")).then(()=>window.Reporting&&typeof Reporting.open==="function"?Reporting.open(target.report_id):null)
if(projectId!==undefined&&projectId!==null&&typeof LoyaProjects!=="undefined"){projectsViewSet("projects");return LoyaProjects.open(projectId,target.tab||"overview")}
if(target.kind==="schedule"&&typeof goToPage==="function")return goToPage("chains")
return null
}
function projectsCalendarClick(event){
const state=projectsCalendarState
const itemButton=event.target.closest("[data-cal-item]")
if(itemButton){const item=((state.data&&state.data.items)||[]).find((entry)=>entry.id===itemButton.dataset.calItem);if(item)projectsCalendarOpenItem(item);return}
const more=event.target.closest("[data-cal-day]")
if(more){state.mode="agenda";state.focusDay=more.dataset.calDay;state.data=null;projectsCalendarDraw();projectsCalendarLoad();return}
const kind=event.target.closest("[data-cal-kind]")
if(kind){state.hidden[kind.dataset.calKind]=!state.hidden[kind.dataset.calKind];projectsCalendarDraw();return}
const mode=event.target.closest("[data-cal-mode]")
if(mode&&mode.dataset.calMode!==state.mode){state.mode=mode.dataset.calMode;state.data=null;projectsCalendarDraw();projectsCalendarLoad();return}
const action=event.target.closest("button[data-cal-act]")
if(!action)return
if(action.dataset.calAct==="prev")state.cursor=projectsCalendarShiftMonth(state.cursor,-1)
else if(action.dataset.calAct==="next")state.cursor=projectsCalendarShiftMonth(state.cursor,1)
else if(action.dataset.calAct==="today")state.cursor=projectsCalendarMonthStart(projectsCalendarToday())
projectsCalendarDraw()
projectsCalendarLoad()
}
function projectsCalendarChange(event){
const box=event.target.closest('input[data-cal-act="all"]')
if(!box)return
projectsCalendarState.allWorkspaces=box.checked
projectsCalendarLoad()
}
function projectsViewSet(view){
if(PROJECTS_VIEWS.indexOf(view)<0)view="projects"
projectsCalendarState.view=view
if(typeof document==="undefined")return view
const page=document.getElementById("projectsPage"),panel=projectsCalendarPanel()
if(!page||!panel)return view
page.classList.toggle("is-view",view!=="projects")
page.dataset.view=view
panel.classList.toggle("hidden",view==="projects")
document.querySelectorAll("#projectsViewSwitch [data-pj-view]").forEach((button)=>{const on=button.dataset.pjView===view;button.classList.toggle("is-on",on);button.setAttribute("aria-selected",on?"true":"false")})
if(view==="calendar"){projectsCalendarDraw();projectsCalendarLoad()}
else if(view==="lessons"&&typeof projectsLessonsShow==="function")projectsLessonsShow(panel)
else if(view==="tasks"&&typeof projectsTasksShow==="function")projectsTasksShow(panel)
else panel.innerHTML=""
return view
}
if(typeof document!=="undefined"&&document.addEventListener){
document.addEventListener("click",(event)=>{
if(!event.target||typeof event.target.closest!=="function")return
const tab=event.target.closest("#projectsViewSwitch [data-pj-view]")
if(tab){projectsViewSet(tab.dataset.pjView);return}
if(projectsCalendarState.view==="calendar"&&event.target.closest("#projectsViewPanel"))projectsCalendarClick(event)
})
document.addEventListener("change",(event)=>{if(projectsCalendarState.view==="calendar"&&event.target&&typeof event.target.closest==="function"&&event.target.closest("#projectsViewPanel"))projectsCalendarChange(event)})
document.addEventListener("loya:page-shown",(event)=>{if(event.detail&&event.detail.page==="projects"&&!event.detail.first&&projectsCalendarState.view!=="projects")projectsViewSet(projectsCalendarState.view)})
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_VIEWS,projectsCalendarState,projectsCalendarIso,projectsCalendarAddDays,projectsCalendarMonthStart,projectsCalendarShiftMonth,projectsCalendarWeekday,projectsCalendarMonthGrid,projectsCalendarMonthLabel,projectsCalendarDayLabel,projectsCalendarRange,projectsCalendarVisible,projectsCalendarByDay,projectsCalendarDaysLeft,projectsCalendarWhen,projectsCalendarReminderText,projectsCalendarAgenda,projectsCalendarChipHtml,projectsCalendarMonthHtml,projectsCalendarAgendaHtml,projectsCalendarLegendHtml,projectsCalendarHtml,projectsCalendarOpenItem,projectsViewSet}
