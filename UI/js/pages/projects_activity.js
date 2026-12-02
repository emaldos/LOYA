const PROJECTS_ACTIVITY_PAGE=100
const PROJECTS_ACTIVITY_KINDS=[["job","Jobs","command-line","Job"],["command","Commands","commands","Command"],["chain_run","Chains","chain","Chain"],["evidence","Evidence","image","Evidence"],["event","Events","history","Event"],["time","Time","clock","Time"],["scope_override","Scope","scope","Scope"],["schedule_run","Schedules","play","Schedule"],["sync","Sync","refresh","Sync"]]
const PROJECTS_ACTIVITY_SOURCES={timer:"Timer",manual:"Manual",suggested:"From activity",import:"Imported",ai:"by AI",schedule:"Schedule",terminal:"Terminal",commands:"Commands"}
const projectsActivityState={projectId:null,items:[],total:0,kinds:[],since:"",until:"",loading:false,error:"",host:null}
function projectsActivityKindMeta(kind){return PROJECTS_ACTIVITY_KINDS.find((entry)=>entry[0]===kind)||[kind,kind,"history",kind]}
function projectsActivityFilters(state,offset){
const filters={limit:PROJECTS_ACTIVITY_PAGE,offset:offset||0,tz_offset:new Date().getTimezoneOffset()}
if(state.since)filters.since=state.since
if(state.until)filters.until=state.until
if(state.kinds&&state.kinds.length)filters.kinds=state.kinds.slice()
return filters
}
function projectsActivityRowHtml(item){
const meta=projectsActivityKindMeta(item.kind)
const operator=item.operator?'<span class="pj-chip">'+projectsEscape(item.operator)+'</span>':""
const source=item.source&&item.source!=="system"&&item.source!=="user"?'<span class="pj-chip">'+projectsEscape(PROJECTS_ACTIVITY_SOURCES[item.source]||item.source)+'</span>':""
return '<div class="pj-act-row pj-act-'+projectsEscape(item.kind)+'"><span class="pj-tl-time">'+projectsEscape(projectsFormatTime(item.ts))+'</span><span class="pj-tl-icon">'+projectsIconHtml(meta[2])+'</span><div class="pj-tl-text"><span class="pj-tl-title"><span class="pj-act-kind">'+projectsEscape(meta[3])+'</span>'+projectsEscape(item.title||"")+source+operator+'</span>'+(item.detail?'<span class="pj-tl-detail">'+projectsEscape(item.detail)+'</span>':"")+'</div></div>'
}
function projectsActivityBodyHtml(state){
if(state.error)return '<p class="pj-card-note is-error">'+projectsEscape(state.error)+'</p>'
if(state.loading&&!state.items.length)return '<p class="pj-card-note">Loading the activity...</p>'
if(!state.items.length)return '<p class="pj-card-note">No activity in this range. Runs in bound terminal tabs, chain runs, evidence, time entries and project events show here.</p>'
return projectsTimelineDays(state.items).map((day)=>'<div class="pj-tl-day"><h5 class="pj-tl-day-label">'+projectsEscape(day.label)+'</h5>'+day.entries.map(projectsActivityRowHtml).join("")+'</div>').join("")
}
function projectsActivityToolbarHtml(state){
const kinds='<div class="pj-act-kinds" role="group" aria-label="Kinds">'+PROJECTS_ACTIVITY_KINDS.map(([id,label])=>{const on=state.kinds.indexOf(id)>=0;return '<button type="button" class="pj-act-chip'+(on?" is-on":"")+'" data-pj-act-log="kind" data-kind="'+id+'" aria-pressed="'+(on?"true":"false")+'">'+projectsEscape(label)+'</button>'}).join("")+'</div>'
const range='<div class="pj-act-range"><label class="pj-field"><span class="pj-field-label">From</span><input type="date" class="pf-input" id="projectsActivitySince" value="'+projectsEscape(state.since)+'"></label><label class="pj-field"><span class="pj-field-label">To</span><input type="date" class="pf-input" id="projectsActivityUntil" value="'+projectsEscape(state.until)+'"></label></div>'
const tools='<div class="pj-card-tools">'+projectsButtonHtml("export-csv","CSV","download",{small:true,title:"Export the filtered activity as CSV"})+projectsButtonHtml("export-md","Markdown","download",{small:true,title:"Export the filtered activity as Markdown"})+'</div>'
return '<div class="pj-act-toolbar">'+range+kinds+tools+'</div>'
}
function projectsActivityDraw(host){
const state=projectsActivityState
const more=state.items.length<state.total?'<div class="pj-tl-more">'+projectsButtonHtml("more","Show older","history",{small:true})+'</div>':""
projectsKeepFocus(host,()=>{host.innerHTML=projectsActivityToolbarHtml(state)+'<p class="pj-card-note pj-act-count">'+projectsEscape(projectsPlural(state.total,"item"))+'</p><div class="pj-timeline" aria-busy="'+(state.loading?"true":"false")+'">'+projectsActivityBodyHtml(state)+'</div>'+more})
}
function projectsActivityLoad(host,project,append){
const state=projectsActivityState
if(!append){state.items=[];state.total=0}
state.loading=true;state.error=""
projectsActivityDraw(host)
return projectsCall("activity",[project.id,projectsActivityFilters(state,append?state.items.length:0)]).then((data)=>{
if(state.host!==host)return
state.items=state.items.concat((data&&data.items)||[])
state.total=Number(data&&data.total)||state.items.length
state.loading=false
projectsActivityDraw(host)
}).catch((error)=>{state.loading=false;state.error=projectsErrorText(error,"Could not load the activity");projectsActivityDraw(host)})
}
function projectsActivityExport(project,format){
return projectsCall("activity_export",[project.id,format,projectsActivityFilters(projectsActivityState,0)]).then((result)=>{if(result)projectsSay("Saved "+projectsPlural(result.count,"item")+" to "+result.path)}).catch((error)=>projectsSay(projectsErrorText(error,"Export failed"),"error"))
}
function projectsActivityMount(container,project){
const state=projectsActivityState
if(state.projectId!==project.id){state.projectId=project.id;state.kinds=[];state.since="";state.until=""}
state.host=container
const click=(event)=>{
const button=event.target.closest("[data-pj-act],[data-pj-act-log]")
if(!button||button.disabled)return
if(button.dataset.pjActLog==="kind"){const kind=button.dataset.kind;state.kinds=state.kinds.indexOf(kind)>=0?state.kinds.filter((item)=>item!==kind):state.kinds.concat([kind]);projectsActivityLoad(container,project,false);return}
const action=button.dataset.pjAct
if(action==="more")projectsActivityLoad(container,project,true)
else if(action==="export-csv")projectsActivityExport(project,"csv")
else if(action==="export-md")projectsActivityExport(project,"markdown")
}
const change=(event)=>{
if(event.target.id==="projectsActivitySince")state.since=event.target.value||""
else if(event.target.id==="projectsActivityUntil")state.until=event.target.value||""
else return
projectsActivityLoad(container,project,false)
}
container.addEventListener("click",click)
container.addEventListener("change",change)
projectsActivityLoad(container,project,false)
return ()=>{container.removeEventListener("click",click);container.removeEventListener("change",change);if(state.host===container)state.host=null}
}
if(typeof LoyaExtensions!=="undefined"&&LoyaExtensions)LoyaExtensions.register("projects.tabs",{id:"activity",label:"Activity",icon:"history",order:30,mount:projectsActivityMount})
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_ACTIVITY_KINDS,projectsActivityState,projectsActivityFilters,projectsActivityRowHtml,projectsActivityBodyHtml,projectsActivityToolbarHtml,projectsActivityMount}
