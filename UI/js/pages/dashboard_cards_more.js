const DashMore=(()=>{
const SEVERITIES=[["critical","Critical"],["high","High"],["medium","Medium"],["low","Low"],["info","Info"]]
const EVIDENCE_ICONS={command:"command-line",recording:"play",text:"file-text",image:"image"}
const USE_LABELS={terminal:"Terminal",chain_http:"Chain HTTP",tools:"Tools",chains:"Chains"}
function number(value){return Number(value)||0}
function head(value,label,extra){
return `<div class="dash-more-head"><span class="dash-kpi-value small dash-num">${dashEsc(value)}</span><span class="dash-kpi-sub">${dashEsc(label)}</span>${extra||""}</div>`
}
function foot(note,buttons){
return `<div class="dash-card-foot">${note?`<span class="dash-foot-note">${dashEsc(note)}</span>`:""}${buttons||""}</div>`
}
function link(act,label,icon,attrs){return dashBtn(act,label,icon,attrs||"","dash-link-btn")}
function split(main,extra){
return `<div class="dash-more-cols"><div class="dash-more-main">${main}</div>${extra?`<div class="dash-more-extra">${extra}</div>`:""}</div>`
}
function locked(text){
return `<div class="dash-locked">${dashIcon("lock")}<span>${dashEsc(text)}</span></div>`
}
function clock(seconds){
const total=Math.max(0,Math.floor(number(seconds)))
const pad=(part)=>String(part).padStart(2,"0")
return pad(Math.floor(total/3600))+":"+pad(Math.floor((total%3600)/60))+":"+pad(total%60)
}
function span(seconds){
const total=Math.max(0,Math.round(number(seconds)))
if(total<60)return total+"s"
if(total<3600)return Math.floor(total/60)+"m"
return Math.floor(total/3600)+"h "+Math.floor((total%3600)/60)+"m"
}
function bars(rows,format){
const max=Math.max(1,...rows.map((row)=>number(row.count)))
return `<ul class="dash-meter-list">${rows.map((row)=>`<li class="dash-meter"><span class="dash-meter-label">${dashEsc(row.label)}</span><span class="dash-meter-track"><span class="dash-meter-fill" style="width:${Math.max(2,Math.round(100*number(row.count)/max))}%"></span></span><span class="dash-meter-count">${dashEsc(format?format(row.count):row.count)}</span></li>`).join("")}</ul>`
}
function columns(days,format){
const max=Math.max(1,...days.map((day)=>number(day.seconds)))
return `<div class="dash-cols" role="img" aria-label="${dashEsc(days.map((day)=>day.label+" "+format(day.seconds)).join(", "))}">${days.map((day,index)=>`<span class="dash-col${index===days.length-1?" now":""}" title="${dashEsc(day.label+": "+format(day.seconds))}"><span class="dash-col-bar" style="height:${number(day.seconds)?Math.max(6,Math.round(100*number(day.seconds)/max)):0}%"></span><span class="dash-col-label">${dashEsc(day.label)}</span></span>`).join("")}</div>`
}
function schedules(data,detail){
const items=data.items||[]
const off=data.enabled?"":`<span class="dash-pill warn" title="Scheduled runs are switched off in Settings">Scheduled runs off</span>`
if(!number(data.total))return dashEmpty("No schedules yet - schedule a chain, a diagram or a rescan and its next run shows here.",dashBtn("goto","Open Chains","chain",' data-page="chains"',"dash-empty-btn"))
const rows=items.slice(0,detail?items.length:6).map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-schedules" title="${dashEsc(item.when)}"><span class="dash-row-icon">${dashIcon("flow-schedule")}</span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(item.name)}</span><span class="dash-row-meta">${dashEsc([item.kind_label,item.when,item.last_text?"last run "+item.last_text:""].filter(Boolean).join(" - "))}</span></span><span class="dash-pill${number(item.next_in)<3600?" run":""}">${dashEsc(item.next_text)}</span></button></li>`).join("")
const list=rows?`<ul class="dash-list">${rows}</ul>`:dashEmpty(number(data.on)?"No run is planned right now.":"Every schedule in this workspace is paused.")
return `<div class="dash-more">${head(number(data.on),"of "+dashPlural(number(data.total),"schedule")+" on",off)}${list}${foot(number(data.due_day)?dashPlural(number(data.due_day),"run")+" in the next 24 hours":"",link("more-schedules","All schedules","list"))}</div>`
}
function expiry(data,detail){
const items=data.items||[]
if(!items.length)return `<div class="dash-allgood">${dashIcon("check")}<span>Nothing expires in the next 30 days.</span></div>`
const rows=items.slice(0,detail?items.length:6).map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-place" data-kind="${dashEsc(item.place_kind)}" data-id="${dashEsc(item.place_id)}" title="${dashEsc(item.text)}"><span class="dash-status-dot ${dashEsc(item.level==="info"?"":item.level)}" aria-hidden="true"></span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(item.text)}</span><span class="dash-row-meta">${dashEsc([item.place_name,item.date].filter(Boolean).join(" - "))}</span></span><span class="dash-pill${item.level==="bad"?" bad":item.level==="warn"?" warn":""}">${dashEsc(item.when)}</span></button></li>`).join("")
const more=number(data.total)>items.length?"+"+(number(data.total)-items.length)+" more":""
return `<div class="dash-more">${head(number(data.week),"within 7 days, "+number(data.total)+" within 30")}<ul class="dash-list">${rows}</ul>${more?foot(more,""):""}</div>`
}
function osint(data,detail){
if(!number(data.records)&&!number(data.held))return dashEmpty(number(data.profiles)?"No records yet - import a scan or add OSINT to a profile and the counts show here.":"No profiles yet - add one to start collecting.",dashBtn("more-osint","Open OSINT","globe","","dash-empty-btn"))
const held=number(data.held)?`<span class="dash-pill warn" title="Items held back until you review them">${dashEsc(number(data.held))} to review</span>`:""
const sections=data.sections||[]
const top=(data.top||[]).length?`<div class="dash-tools-head">Profiles with the most records</div><ul class="dash-list">${data.top.map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-place" data-kind="target" data-id="${dashEsc(item.id)}"><span class="dash-row-icon">${dashIcon("target")}</span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(item.name)}</span></span><span class="dash-pill">${dashEsc(dashPlural(number(item.count),"record"))}</span></button></li>`).join("")}</ul>`:""
const note=data.state==="locked"?"Review counts need the app unlocked":number(data.more_sections)?"+"+number(data.more_sections)+" more sections":"Counts only, values stay in the profile"
return `<div class="dash-more">${head(number(data.records),"records in "+number(data.with_records)+" of "+dashPlural(number(data.profiles),"profile"),held)}${split(bars(sections),top)}${foot(note,link("more-osint","Open OSINT","globe"))}</div>`
}
function board(data,detail){
if(!number(data.total))return dashEmpty("No findings yet - add findings to a report and the board fills up.",dashBtn("report-new","New report","report","","dash-empty-btn"))
const cols=(data.columns||[]).map((column)=>`<button type="button" class="dash-board-col${number(column.count)?"":" none"}" data-act="more-board" title="Open the board"><span class="dash-board-count dash-num">${dashEsc(number(column.count))}</span><span class="dash-board-label">${dashEsc(column.label)}</span></button>`).join("")
const severity=data.severity||{}
const pills=SEVERITIES.filter((item)=>number(severity[item[0]])>0).map((item)=>`<span class="dash-pill sev-${item[0]}">${dashEsc(severity[item[0]])} ${dashEsc(item[1])}</span>`).join("")
const recent=(data.recent||[]).length?`<div class="dash-tools-head">Open findings</div><ul class="dash-list">${data.recent.map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="report-open" data-id="${dashEsc(item.report_id)}"><span class="dash-pill sev-${dashEsc(item.severity)}">${dashEsc(item.severity)}</span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(item.title)}</span><span class="dash-row-meta">${dashEsc(item.report_title)}</span></span></button></li>`).join("")}</ul>`:""
return `<div class="dash-more">${split(`<div class="dash-board">${cols}</div><div class="dash-rep-sevs"><span class="dash-foot-note">${dashEsc(dashPlural(number(data.open),"open finding")+" in "+dashPlural(number(data.reports),"report"))}</span>${pills}</div>`,recent)}${foot("",link("more-board","Open board","board-columns"))}</div>`
}
function evidence(data,detail){
const items=data.items||[]
if(!items.length)return dashEmpty("No evidence yet - keep a terminal job, record a session or capture a screenshot.",dashBtn("more-evidence","Evidence manager","image","","dash-empty-btn"))
const rows=items.slice(0,detail?items.length:6).map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-evidence" data-uid="${dashEsc(item.uid)}"><span class="dash-row-icon">${dashIcon(EVIDENCE_ICONS[item.kind]||"file")}</span><span class="dash-row-text"><span class="dash-row-title${item.kind==="command"?" mono":""}">${dashEsc(item.title)}</span><span class="dash-row-meta">${dashEsc([item.kind_label,item.source,item.relative].filter(Boolean).join(" - "))}</span></span></button></li>`).join("")
const kinds=detail?`<div class="dash-chips">${(data.kinds||[]).map((kind)=>`<span class="dash-pill">${dashEsc(kind.count)} ${dashEsc(kind.label)}</span>`).join("")}</div>`:""
return `<div class="dash-more">${head(number(data.total),"items, "+number(data.week)+" this week")}${kinds}<ul class="dash-list">${rows}</ul>${foot("",link("more-evidence","Evidence manager","image"))}</div>`
}
function teamchat(data){
if(data.state==="off")return dashEmpty("Team chat is off. Turn it on to talk to paired devices on your network.",dashBtn("settings-tab","Team chat settings","chat",' data-tab="teamchat"',"dash-empty-btn"))
if(data.state==="locked")return locked("Team chat needs encryption at rest and an unlocked app.")
const rooms=data.rooms||[]
if(!rooms.length)return dashEmpty("No rooms yet - pair a device and start a room.",dashBtn("more-chat","Open Team chat","chat","","dash-empty-btn"))
const rows=rooms.map((room)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-chat"><span class="dash-row-icon">${dashIcon(room.kind==="project"?"briefcase":"chat")}</span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(room.name)}</span><span class="dash-row-meta">${dashEsc([dashPlural(number(room.members),"member"),room.relative].filter(Boolean).join(" - "))}</span></span>${number(room.unread)?`<span class="dash-pill run">${dashEsc(number(room.unread)>99?"99+":number(room.unread))}</span>`:""}</button></li>`).join("")
return `<div class="dash-more">${head(number(data.unread),"unread in "+dashPlural(number(data.room_count),"room"),`<span class="dash-pill${data.listening?" ok":""}">${data.listening?"Listening":"Not listening"}</span>`)}<ul class="dash-list">${rows}</ul>${foot(dashPlural(number(data.paired_devices),"paired device"),link("more-chat","Open Team chat","chat"))}</div>`
}
function cveRows(items){
return items.map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-cve" title="${dashEsc(item.title)}"><span class="dash-pill sev-${dashEsc(item.severity||"info")}">${dashEsc(item.score!==null&&item.score!==undefined?item.score:(item.severity||"n/a"))}</span><span class="dash-row-text"><span class="dash-row-title mono">${dashEsc(item.id)}${item.kev?' <span class="dash-cve-kev">KEV</span>':""}</span><span class="dash-row-meta">${dashEsc([item.published,(item.watch||[]).join(", "),item.title].filter(Boolean).join(" - "))}</span></span></button></li>`).join("")
}
function cve(data,detail){
if(data.state==="locked")return locked("Unlock LOYA NG to see CVE news.")
const kev=data.kev||[],watch=data.watch||[]
const stats=`<div class="dash-duo"><button type="button" class="dash-duo-item" data-act="more-cve"><span class="dash-kpi-value small dash-num">${dashEsc(number(data.kev_new))}</span><span class="dash-kpi-sub">new KEV</span></button><button type="button" class="dash-duo-item" data-act="more-cve"><span class="dash-kpi-value small dash-num">${dashEsc(number(data.watch_hits))}</span><span class="dash-kpi-sub">watchlist hits</span></button></div>`
if(!kev.length&&!watch.length)return `<div class="dash-more">${stats}${dashEmpty(number(data.watchlist)?"No new KEV entries and nothing matches your watchlist.":"No new KEV entries. Add products to the watchlist in CVE settings to get hits here.",dashBtn("more-cve","Open CVE news","bug","","dash-empty-btn"))}</div>`
const limit=detail?5:2
const kevHtml=kev.length?`<div class="dash-tools-head">New known exploited${detail?"":" ("+number(data.kev_new)+")"}</div><ul class="dash-list dash-list-fit">${cveRows(kev.slice(0,limit))}</ul>`:""
const watchHtml=watch.length?`<div class="dash-tools-head">Watchlist hits${detail?"":" ("+number(data.watch_hits)+")"}</div><ul class="dash-list dash-list-fit">${cveRows(watch.slice(0,limit))}</ul>`:""
return `<div class="dash-more dash-more-scroll">${detail?stats:""}<div class="dash-more-fill">${kevHtml}${watchHtml}</div>${foot([dashPlural(number(data.unread),"unread CVE"),data.refreshed?"updated "+data.refreshed:""].filter(Boolean).join(", "),link("more-cve","CVE news","bug"))}</div>`
}
function inbox(data){
const notes=data.notes||[]
const shots=`<span class="dash-pill" title="Screenshots and clipboard images saved as evidence in the last 7 days">${dashEsc(dashPlural(number(data.images_week),"image"))} this week</span>`
const off=data.enabled?(data.hotkey?"Hotkey "+data.hotkey:""):"Quick Capture is off"
if(!notes.length)return `<div class="dash-more">${dashEmpty(data.enabled?"The inbox is empty - press the Quick Capture hotkey to drop text or a screenshot here.":"Quick Capture is off. Turn it on to capture text and screenshots from anywhere.",dashBtn("settings-tab","Quick Capture settings","sliders",' data-tab="extensions"',"dash-empty-btn"))}</div>`
const rows=notes.map((note)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="note-open" data-id="${dashEsc(note.id)}"><span class="dash-row-icon">${dashIcon("clipboard-check")}</span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(note.name)}</span><span class="dash-row-meta">${dashEsc(note.relative)}</span></span>${note.fresh?'<span class="dash-pill run">new</span>':""}</button></li>`).join("")
return `<div class="dash-more">${head(number(data.note_count),dashPlural(number(data.note_count),"inbox note").replace(/^\d+ /,""),shots)}<ul class="dash-list">${rows}</ul>${foot(off,link("settings-tab","Settings","sliders",' data-tab="extensions"'))}</div>`
}
function time(data,detail){
const running=data.running
const days=data.days||[]
if(!running&&!number(data.week_seconds))return dashEmpty("No time tracked this week - start the timer on a project.",dashBtn("goto","Open Projects","briefcase",' data-page="projects"',"dash-empty-btn"))
const now=running?`<button type="button" class="dash-timer running" data-act="more-project" data-id="${dashEsc(running.project_id)}" data-tab="ext-time" title="Open the time tab of this project"><span class="pj-dot pj-color-${dashEsc(running.color)}" aria-hidden="true"></span><span class="dash-timer-text"><span class="dash-timer-clock mono dash-tick" data-tick-seconds="${dashEsc(number(running.seconds))}" data-tick-from="${Date.now()}">${dashEsc(clock(running.seconds))}</span><span class="dash-kpi-sub">${dashEsc(running.project_name)}</span></span><span class="dash-pill run">Running</span></button>`:`<div class="dash-timer"><span class="dash-timer-text"><span class="dash-timer-clock mono">00:00:00</span><span class="dash-kpi-sub">No timer running</span></span></div>`
const totals=`<div class="dash-duo"><div class="dash-duo-item"><span class="dash-kpi-value small">${dashEsc(span(data.today_seconds))}</span><span class="dash-kpi-sub">today</span></div><div class="dash-duo-item"><span class="dash-kpi-value small">${dashEsc(span(data.week_seconds))}</span><span class="dash-kpi-sub">last 7 days</span></div></div>`
const projects=(data.projects||[]).length?`<div class="dash-tools-head">Where it went</div><ul class="dash-list">${data.projects.map((project)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-project" data-id="${dashEsc(project.id)}" data-tab="ext-time"><span class="pj-dot pj-color-${dashEsc(project.color)}" aria-hidden="true"></span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(project.name)}</span></span><span class="dash-pill">${dashEsc(span(project.seconds))}</span></button></li>`).join("")}</ul>`:""
return `<div class="dash-more">${split(now+totals+(days.length?columns(days,span):""),projects)}</div>`
}
function pivot(data){
const items=data.items||[]
if(!items.length)return dashEmpty("No pivot proxy is set for a project in this workspace.",dashBtn("goto","Open Projects","briefcase",' data-page="projects"',"dash-empty-btn"))
const rows=items.map((item)=>`<li class="dash-row"><button type="button" class="dash-row-main" data-act="more-project" data-id="${dashEsc(item.project_id)}" data-tab="ext-pivot"><span class="pj-dot pj-color-${dashEsc(item.color)}" aria-hidden="true"></span><span class="dash-row-text"><span class="dash-row-title">${dashEsc(item.project_name)}</span><span class="dash-row-meta mono">${dashEsc(item.type_label+" "+item.endpoint)}</span>${(item.uses||[]).length?`<span class="dash-row-meta">${dashEsc("Used by "+item.uses.map((use)=>USE_LABELS[use]||use).join(", "))}</span>`:""}</span><span class="dash-pill${item.active?" ok":""}">${item.active?"In use":"Idle"}</span></button></li>`).join("")
return `<div class="dash-more">${head(number(data.active),"in use of "+dashPlural(number(data.total),"pivot"))}<ul class="dash-list">${rows}</ul></div>`
}
function loot(data,detail){
if(!number(data.total))return dashEmpty("No loot yet - save credentials, hashes and tokens you find to a profile.",dashBtn("more-loot","Open Loot","key","","dash-empty-btn"))
const tiles=(data.kinds||[]).map((kind)=>`<button type="button" class="dash-loot-kind${number(kind.count)?"":" none"}" data-act="more-loot"><span class="dash-loot-count dash-num">${dashEsc(number(kind.count))}</span><span class="dash-loot-label">${dashEsc(kind.label)}</span></button>`).join("")
const pills=`<span class="dash-pill ok" title="Marked as verified">${dashEsc(number(data.verified))} verified</span>${number(data.week)?`<span class="dash-pill run">+${dashEsc(number(data.week))} this week</span>`:""}`
const targets=(data.targets||[]).length?`<div class="dash-tools-head">By profile</div>${bars(data.targets.map((target)=>({label:target.name,count:target.count})))}`:""
return `<div class="dash-more">${head(number(data.total),dashPlural(number(data.total),"item").replace(/^\d+ /,""),pills)}${split(`<div class="dash-loot">${tiles}</div>`,targets)}${foot("Counts only, secrets stay hidden",link("more-loot","Open Loot","key"))}</div>`
}
const RENDER={schedules,expiry_alerts:expiry,osint_summary:osint,findings_board:board,recent_evidence:evidence,team_chat:teamchat,cve_watch:cve,capture_inbox:inbox,project_time:time,pivot_status:pivot,loot_counts:loot}
function has(widget){return Object.prototype.hasOwnProperty.call(RENDER,widget)}
function body(widget,stats,detail){
const data=stats?stats[widget]:null
if(data===undefined||data===null)return '<div class="dash-loading" aria-busy="true"><span class="dash-skel"></span><span class="dash-skel short"></span></div>'
return RENDER[widget](data,detail===true)
}
function badge(widget,stats){
const data=stats&&stats[widget]
if(!data)return ""
if(widget==="schedules"&&number(data.due_day))return `<span class="dash-pill run">${dashEsc(number(data.due_day))} today</span>`
if(widget==="expiry_alerts"&&number(data.week))return `<span class="dash-pill warn">${dashEsc(number(data.week))} soon</span>`
if(widget==="osint_summary"&&number(data.held))return `<span class="dash-pill warn">${dashEsc(number(data.held))} held</span>`
if(widget==="team_chat"&&number(data.unread))return `<span class="dash-pill run">${dashEsc(number(data.unread)>99?"99+":number(data.unread))}</span>`
if(widget==="cve_watch"&&number(data.kev_new))return `<span class="dash-pill bad">${dashEsc(number(data.kev_new))} KEV</span>`
if(widget==="capture_inbox"&&number(data.fresh))return `<span class="dash-pill run">${dashEsc(number(data.fresh))} new</span>`
if(widget==="project_time"&&data.running)return `<span class="dash-status-dot ok dash-live-dot" aria-label="Timer running"></span>`
if(widget==="pivot_status"&&number(data.active))return `<span class="dash-pill ok">${dashEsc(number(data.active))} in use</span>`
return ""
}
function tick(root){
const now=Date.now()
;(root||document).querySelectorAll(".dash-tick").forEach((node)=>{
node.textContent=clock(number(node.dataset.tickSeconds)+(now-number(node.dataset.tickFrom))/1000)
})
}
function goto(page,after){return dashQuickGoto(page,after)}
function act(name,el){
if(name==="more-schedules"){
if(typeof LoyaSchedules!=="undefined"&&LoyaSchedules&&typeof LoyaSchedules.openDrawer==="function")return LoyaSchedules.openDrawer({})
return goto("chains")
}
if(name==="more-place"){
if(el.dataset.kind==="target"&&el.dataset.id)return dashOpenProfile(el.dataset.id)
if(el.dataset.kind==="project"&&el.dataset.id)return dashOpenProject(parseInt(el.dataset.id,10))
return goto("targets")
}
if(name==="more-osint")return goto("targets",()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("workspace");if(typeof tgtDataShow==="function")tgtDataShow("osint")})
if(name==="more-board"){
if(typeof FindingsBoard!=="undefined"&&FindingsBoard&&typeof FindingsBoard.open==="function")return Promise.resolve(FindingsBoard.open({})).catch((err)=>showToast(dashErr(err,"Could not open the board"),"error"))
return goto("reporting")
}
if(name==="more-evidence"){
if(typeof ReportEvidence==="undefined"||!ReportEvidence)return goto("reporting")
if(el.dataset.uid&&typeof ReportEvidence.openItem==="function")return ReportEvidence.openItem(el.dataset.uid)
if(typeof ReportEvidence.openManager==="function")return ReportEvidence.openManager({})
return goto("reporting")
}
if(name==="more-chat"){
if(typeof LoyaTeamChatDrawer!=="undefined"&&LoyaTeamChatDrawer&&typeof LoyaTeamChatDrawer.open==="function")return LoyaTeamChatDrawer.open()
return goto("settings",()=>{if(typeof setSwitchTab==="function")setSwitchTab("teamchat")})
}
if(name==="more-cve")return goto("cve",()=>{if(typeof cveSwitchTab==="function")cveSwitchTab("news")})
if(name==="more-project"){
const id=parseInt(el.dataset.id,10)
if(typeof LoyaProjects!=="undefined"&&LoyaProjects&&id)return Promise.resolve(LoyaProjects.open(id,el.dataset.tab||undefined)).catch((err)=>showToast(dashErr(err,"Could not open the project"),"error"))
return goto("projects")
}
if(name==="more-loot")return goto("targets",()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")})
return undefined
}
return {has,body,badge,act,tick,clock,span,bars,columns,widgets:()=>Object.keys(RENDER)}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=DashMore
