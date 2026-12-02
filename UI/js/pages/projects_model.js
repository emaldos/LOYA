const PROJECTS_STATUSES=["planned","active","on_hold","done"]
const PROJECTS_STATUS_LABELS={planned:"Planned",active:"Active",on_hold:"On hold",done:"Done"}
const PROJECTS_COLORS=["blue","green","amber","red","violet","teal","grey"]
const PROJECTS_SEVERITIES=["critical","high","medium","low","info"]
const PROJECTS_LINK_KINDS=["target","report","note","chain","session","evidence"]
const PROJECTS_MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
const PROJECTS_LIMITS={name:120,client:200,code:60,scope_note:2000,description:20000,contacts:50,contactName:120,contactRole:120,contactEmail:200,contactPhone:60,contactNote:500,taskTitle:300,eventTitle:300,eventDetail:4000}
const PROJECTS_TIMELINE_FILTERS=[["all","All"],["runs","Runs"],["evidence","Evidence"],["reports","Reports"],["milestones","Milestones"]]
function projectsEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function projectsPlural(count,word,plural){return count+" "+(count===1?word:(plural||word+"s"))}
function projectsStatusLabel(status){return PROJECTS_STATUS_LABELS[status]||"Active"}
function projectsColorName(color){return PROJECTS_COLORS.indexOf(color)>=0?color:"blue"}
function projectsColorClass(color){return "pj-color-"+projectsColorName(color)}
function projectsWords(text){return String(text||"").toLowerCase().split(/\s+/).filter(Boolean)}
function projectsFilter(list,filters){
const settings=filters||{}
const words=projectsWords(settings.query)
const status=settings.status&&settings.status!=="all"?settings.status:""
return (Array.isArray(list)?list:[]).filter((project)=>{
if(!project)return false
if(status&&project.status!==status)return false
if(!words.length)return true
const text=[project.name,project.client,project.code,projectsStatusLabel(project.status)].join(" ").toLowerCase()
return words.every((word)=>text.includes(word))
})
}
function projectsGroupByWorkspace(list,activeWorkspaceId,workspaceNames){
const names=workspaceNames||{}
const current=[],others=[],index={}
;(Array.isArray(list)?list:[]).forEach((project)=>{
if(!project)return
const workspaceId=String(project.workspace_id||"")
if(!activeWorkspaceId||workspaceId===String(activeWorkspaceId)){current.push(project);return}
if(!index[workspaceId]){index[workspaceId]={workspaceId,workspaceName:String(names[workspaceId]||project.workspace_name||workspaceId),projects:[]};others.push(index[workspaceId])}
index[workspaceId].projects.push(project)
})
others.sort((first,second)=>first.workspaceName.toLowerCase().localeCompare(second.workspaceName.toLowerCase()))
return {current,others,otherCount:others.reduce((total,group)=>total+group.projects.length,0)}
}
function projectsSeverityTotals(reports){
const totals={critical:0,high:0,medium:0,low:0,info:0,total:0}
;(Array.isArray(reports)?reports:[]).forEach((report)=>{
const findings=report&&report.findings||{}
PROJECTS_SEVERITIES.forEach((severity)=>{const count=Math.max(0,Number(findings[severity])||0);totals[severity]+=count;totals.total+=count})
})
return totals
}
function projectsParseTime(text){
if(!text)return null
const raw=String(text).trim()
const value=Date.parse(/^\d{4}-\d{2}-\d{2} /.test(raw)?raw.replace(" ","T"):raw)
return isNaN(value)?null:value
}
function projectsDayKey(time){const date=new Date(time);return date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0")+"-"+String(date.getDate()).padStart(2,"0")}
function projectsFormatDate(text){
const match=/^(\d{4})-(\d{2})-(\d{2})/.exec(String(text||""))
if(!match)return ""
const month=Number(match[2])
if(month<1||month>12)return ""
return Number(match[3])+" "+PROJECTS_MONTHS[month-1]+" "+match[1]
}
function projectsFormatTime(text){
const time=projectsParseTime(text)
if(time===null)return ""
const date=new Date(time)
return String(date.getHours()).padStart(2,"0")+":"+String(date.getMinutes()).padStart(2,"0")
}
function projectsDateRangeLabel(start,end){
const first=projectsFormatDate(start),last=projectsFormatDate(end)
if(first&&last)return first+" to "+last
if(first)return "From "+first
if(last)return "Until "+last
return ""
}
function projectsTimelineDays(entries,now){
const reference=now||Date.now()
const today=projectsDayKey(reference),yesterday=projectsDayKey(reference-86400000)
const sorted=(Array.isArray(entries)?entries:[]).filter(Boolean).map((entry)=>({entry,time:projectsParseTime(entry.ts)})).sort((first,second)=>(second.time||0)-(first.time||0))
const days=[],index={}
sorted.forEach((item)=>{
const key=item.time===null?"unknown":projectsDayKey(item.time)
if(!index[key]){index[key]={key,label:key==="unknown"?"No date":key===today?"Today":key===yesterday?"Yesterday":projectsFormatDate(key),entries:[]};days.push(index[key])}
index[key].entries.push(item.entry)
})
return days
}
function projectsTimelineGroup(entry){
const kind=String(entry&&entry.kind||""),refKind=String(entry&&entry.ref_kind||"")
if(kind==="run"||kind==="job"||kind==="chain_run"||refKind==="job"||refKind==="chain_run")return "runs"
if(kind==="evidence"||refKind==="evidence")return "evidence"
if(kind==="report_status"||refKind==="report")return "reports"
if(kind==="milestone")return "milestones"
return "other"
}
function projectsTimelineMatches(entry,filter){return !filter||filter==="all"||projectsTimelineGroup(entry)===filter}
function projectsLinkStateLabel(state){return {missing:"Not found",archived:"Archived",deleted:"Deleted",other_workspace:"Other workspace",target_missing:"Target missing"}[state]||""}
function projectsDeadlineLabel(deadline,now){
const time=projectsParseTime(String(deadline||"").slice(0,10))
if(time===null)return ""
const start=new Date(now||Date.now())
const days=Math.round((time-new Date(start.getFullYear(),start.getMonth(),start.getDate()).getTime())/86400000)
if(days===0)return "due today"
if(days>0)return "due in "+projectsPlural(days,"day")
return projectsPlural(-days,"day")+" late"
}
function projectsListLine(project){
const parts=[]
if(project&&project.client)parts.push(project.client)
const targets=Number(project&&project.counts&&project.counts.targets)||0
if(targets)parts.push(projectsPlural(targets,"target"))
if(!parts.length)parts.push(projectsStatusLabel(project&&project.status))
return parts.join(", ")
}
function projectsValidDate(text){
const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(String(text||""))
if(!match)return false
const date=new Date(Number(match[1]),Number(match[2])-1,Number(match[3]))
return date.getFullYear()===Number(match[1])&&date.getMonth()===Number(match[2])-1&&date.getDate()===Number(match[3])
}
function projectsValidate(form,options){
const settings=options||{}
const values=form||{}
const errors=[]
const add=(field,message)=>errors.push({field,message})
const name=String(values.name||"").trim()
if(!name)add("name","Give the project a name.")
else if(name.length>PROJECTS_LIMITS.name)add("name","Keep the name under "+PROJECTS_LIMITS.name+" characters.")
else if((settings.existingNames||[]).some((other)=>String(other||"").trim().toLowerCase()===name.toLowerCase()))add("name","A project with this name is already in this workspace.")
;[["client","Client"],["code","Code"],["scope_note","Scope reminder"],["description","Description"]].forEach(([field,label])=>{if(String(values[field]||"").length>PROJECTS_LIMITS[field])add(field,label+" is longer than "+PROJECTS_LIMITS[field]+" characters.")})
if(values.status!==undefined&&PROJECTS_STATUSES.indexOf(values.status)<0)add("status","Pick a status.")
if(values.color!==undefined&&PROJECTS_COLORS.indexOf(values.color)<0)add("color","Pick a colour.")
if(values.start_date&&!projectsValidDate(values.start_date))add("start_date","Use a real date.")
if(values.end_date&&!projectsValidDate(values.end_date))add("end_date","Use a real date.")
if(projectsValidDate(values.start_date)&&projectsValidDate(values.end_date)&&values.end_date<values.start_date)add("end_date","The end date is before the start date.")
const contacts=Array.isArray(values.contacts)?values.contacts:[]
if(contacts.length>PROJECTS_LIMITS.contacts)add("contacts","Up to "+PROJECTS_LIMITS.contacts+" contacts.")
if(contacts.filter((contact)=>contact&&contact.primary).length>1)add("contacts","Only one contact can be primary.")
contacts.forEach((contact,position)=>{
const item=contact||{}
if(!String(item.name||"").trim()&&!String(item.email||"").trim())add("contacts."+position,"Contact "+(position+1)+" needs a name or an email.")
if(item.email&&!/^[^\s@]+@[^\s@]+$/.test(String(item.email).trim()))add("contacts."+position,"Contact "+(position+1)+" has an email that does not look right.")
;[["name","contactName"],["role","contactRole"],["email","contactEmail"],["phone","contactPhone"],["note","contactNote"]].forEach(([field,limit])=>{if(String(item[field]||"").length>PROJECTS_LIMITS[limit])add("contacts."+position,"Contact "+(position+1)+": "+field+" is too long.")})
})
return errors
}
function projectsPatch(original,form){
const before=original||{},patch={}
;["name","client","code","status","color","start_date","end_date","scope_note","description"].forEach((field)=>{if(form[field]!==undefined&&String(form[field])!==String(before[field]===undefined||before[field]===null?"":before[field]))patch[field]=form[field]})
if(form.contacts!==undefined&&JSON.stringify(form.contacts)!==JSON.stringify(before.contacts||[]))patch.contacts=form.contacts
return patch
}
function projectsRunState(run){
const state=String(run&&run.state||"")
if(state==="running"||state==="queued")return "running"
if(state==="done"&&(run.exit_code===0||run.exit_code===null||run.exit_code===undefined))return "ok"
if(state==="done"||state==="failed"||state==="error"||state==="killed")return "failed"
return state||"unknown"
}
function projectsNewTitle(name,existing){
const base=String(name||"Project").trim()||"Project"
const taken=new Set((existing||[]).map((item)=>String(item||"").toLowerCase()))
if(!taken.has(base.toLowerCase()))return base
for(let index=2;index<1000;index++){const candidate=base+" "+index;if(!taken.has(candidate.toLowerCase()))return candidate}
return base+" copy"
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_STATUSES,PROJECTS_STATUS_LABELS,PROJECTS_COLORS,PROJECTS_SEVERITIES,PROJECTS_LINK_KINDS,PROJECTS_LIMITS,PROJECTS_TIMELINE_FILTERS,projectsEscape,projectsPlural,projectsStatusLabel,projectsColorName,projectsColorClass,projectsFilter,projectsGroupByWorkspace,projectsSeverityTotals,projectsParseTime,projectsFormatDate,projectsFormatTime,projectsDateRangeLabel,projectsTimelineDays,projectsTimelineGroup,projectsTimelineMatches,projectsLinkStateLabel,projectsDeadlineLabel,projectsListLine,projectsValidDate,projectsValidate,projectsPatch,projectsRunState,projectsNewTitle}
