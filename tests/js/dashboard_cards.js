// Dashboard card renderers (UI/js/components/card.js): escaping of user text, empty/loading/error states, KPI fallback.
const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const ctx={console,LoyaElements:require("../../UI/js/components/elements.js")}
vm.createContext(ctx)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","card.js"),"utf8"),ctx)
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const EVIL='<img src=x onerror="alert(1)">'
function clean(name,html){
check(name+": no raw tag",html.indexOf("<img")===-1&&html.indexOf("<script")===-1,html.slice(0,200))
check(name+": text kept escaped",html.indexOf("&lt;img")!==-1||html.indexOf("&lt;script")!==-1,html.slice(0,200))
}
const r=(widget,stats)=>vm.runInContext("renderCardBody",ctx)(widget,stats)
check("dashEsc escapes all five",ctx.dashEsc(`<a href="x" title='y'>&</a>`)==="&lt;a href=&quot;x&quot; title=&#39;y&#39;&gt;&amp;&lt;/a&gt;")
check("dashEsc handles null/number",ctx.dashEsc(null)===""&&ctx.dashEsc(0)==="0")
clean("feed",r("recent_activity",{activity_feed:[{kind:"note",action:"edited",title:EVIL,relative:"1m ago",ref_id:1,ref_src:""}]}))
clean("jobs",r("recent_jobs",{recent_jobs:{running:0,items:[{command:EVIL,shown:EVIL,state:"failed",exit_code:2,relative:"",duration_s:61}]}}))
clean("commands",r("most_used_commands",{most_used_commands:[{id:1,src:"CommandsNotes",title:EVIL,command:"x",resolved:"<script>x</script>",shown:"<script>x</script>",runs:2}]}))
clean("notes",r("recent_notes",{recent_notes:[{id:1,name:EVIL,group:"g",relative:""}]}))
clean("live target",r("live_target",{live_target:{profile:EVIL,targets:[{id:"t",name:EVIL,live:true}],target:{id:"t",name:EVIL,engagement_status:"in_progress",engagement_label:"In Progress",values:[{key:"IPv4",value:EVIL}],value_count:1}}}))
clean("missing",r("missing_placeholders",{missing_placeholders:{live:true,live_name:EVIL,used_keys:2,missing_count:1,missing:[{key:"<script>",commands:1,notes:0}]}}))
clean("wheel legend",r("notes_by_group",{notes_by_group:{[EVIL]:2}}))
clean("legacy stat",r("active_engagement",{active_engagement:{name:EVIL,targets_count:1}}))
clean("legacy activity list",r("recent_activity",{recent_activity:[{label:EVIL,relative:"now"}]}))
check("jobs empty state",r("recent_jobs",{recent_jobs:{items:[]}}).indexOf("No jobs yet - run a command from Commands.")!==-1)
check("feed empty state",r("recent_activity",{activity_feed:[]}).indexOf("No activity yet")!==-1)
check("favourites empty state",/star commands on the Commands page/.test(r("favorite_snippets",{favorite_snippets:[]}))&&/data-page="commands"/.test(r("favorite_snippets",{favorite_snippets:[]})))
const multi=r("live_target",{live_target:{profile:"Default",targets:[{id:"t",name:"web",live:true}],target:{id:"t",name:"web",kind:"organization",kind_label:"Organization",counts:{hosts:3,ports_open:1,values:12},engagement_status:"in_progress",engagement_label:"In Progress",values:[{key:"IPv4",value:"10.0.0.5",count:3,state:"choose"},{key:"Domain",value:"acme.example",count:1}],value_count:2}}})
check("live: the kind is shown",/>Organization</.test(multi))
check("live: the counts are shown",/3 hosts, 1 open port, 12 values/.test(multi))
check("live: several values are counted once",/>3 values</.test(multi)&&(multi.match(/\d+ values<\/span>/g)||[]).length===1)
check("live: the counts helper skips zero counts",ctx.dashLiveCounts({hosts:0,ports_open:2,values:0})==="2 open ports"&&ctx.dashLiveCounts(null)==="")
check("live no targets",r("live_target",{live_target:{targets:[],target:null}}).indexOf("No profiles yet")!==-1&&/Add profile/.test(r("live_target",{live_target:{targets:[],target:null}})))
check("live no live target keeps switch",/No live target/.test(r("live_target",{live_target:{targets:[{id:"a",name:"A",live:false}],target:null}}))&&/data-act="live-pick"/.test(r("live_target",{live_target:{targets:[{id:"a",name:"A",live:false}],target:null}})))
check("missing all filled",r("missing_placeholders",{missing_placeholders:{live:true,live_name:"L",used_keys:3,missing_count:0,missing:[]}}).indexOf("All 3 elements are filled")!==-1)
check("engagements empty",r("engagements",{engagements:{total:0,statuses:[]}}).indexOf("No profiles yet")!==-1)
check("loading state",r("notes_count",null).indexOf("dash-loading")!==-1)
check("global error has retry",/data-act="retry"/.test(r("notes_count",{__error:true})))
check("per-card error",r("recent_jobs",{errors:["recent_jobs"],recent_jobs:{items:[]}}).indexOf("load this card")!==-1)
check("other cards unaffected by per-card error",r("engagements",{errors:["recent_jobs"],engagements:{total:0}}).indexOf("load this card")===-1)
const kpi=r("notes_count",{kpi:{notes:{value:7,week:3,series:[0,1,2,0,4]}}})
check("kpi value and delta",kpi.indexOf(">7<")!==-1&&kpi.indexOf("+3 new this week")!==-1&&kpi.indexOf("dash-spark")!==-1)
const legacy=r("notes_count",{notes_count:4})
check("kpi falls back to legacy counts without a kpi block",legacy.indexOf(">4<")!==-1&&legacy.indexOf("new this week")===-1,legacy)
check("kpi jobs failed today",r("terminal_jobs",{kpi:{jobs:{value:1,week:2,series:[],failed_day:2}}}).indexOf("2 failed today")!==-1)
check("sparkline needs two points",ctx.renderSparkline([3])===""&&ctx.renderSparkline([0,0]).indexOf("polyline")!==-1)
check("duration format",ctx.dashFmtDuration(59)==="59s"&&ctx.dashFmtDuration(61)==="1m 1s"&&ctx.dashFmtDuration(3700)==="1h 1m"&&ctx.dashFmtDuration(null)==="")
check("heat levels",ctx.dashHeatLevel(0,10)===0&&ctx.dashHeatLevel(10,10)===4&&ctx.dashHeatLevel(2,3)===2)
check("deleted feed item not clickable",r("recent_activity",{activity_feed:[{kind:"note",action:"deleted",deleted:true,title:"x",relative:""}]}).indexOf("feed-open")===-1)
{
const R={reports:3,by_status:{draft:1,review:1,final:1},findings:{critical:2,high:1,medium:0,low:0,info:4},open_by_severity:{critical:1,high:1,medium:0,low:0,info:0},open_findings:2,recent:[{id:7,title:EVIL,status:"review",updated_at:""},{id:8,title:"B",status:"draft"},{id:9,title:"C",status:"final"},{id:10,title:"D",status:"draft"}],next_deadline:{report_id:7,title:EVIL,label:EVIL,date:"2026-11-20",days_left:-3,overdue:true},overdue:2}
const h=r("reports",{reports:R})
clean("reports",h)
check("reports: counts by status",/<strong>1<\/strong> Draft/.test(h)&&/<strong>1<\/strong> In review/.test(h)&&/<strong>1<\/strong> Final/.test(h),h)
check("reports: open severity pills, zero ones hidden",/sev-critical[^>]*>1 Critical/.test(h)&&/sev-high[^>]*>1 High/.test(h)&&h.indexOf("sev-medium")===-1&&h.indexOf("sev-info")===-1,h)
check("reports: open findings total",h.indexOf("2 open findings")!==-1)
check("reports: overdue deadline is flagged",/dash-rep-deadline overdue/.test(h)&&h.indexOf("3 days overdue")!==-1,h)
check("reports: at most three recent, each opens its report",(h.match(/class="dash-row-main" data-act="report-open"/g)||[]).length===3&&/data-act="report-open" data-id="7"/.test(h))
check("reports: new report action",/data-act="report-new"/.test(h))
const soon=r("reports",{reports:Object.assign({},R,{overdue:0,next_deadline:{report_id:8,title:"B",label:"Draft due",date:"2026-11-24",days_left:1,overdue:false}})})
check("reports: upcoming deadline is not red",soon.indexOf("dash-rep-deadline overdue")===-1&&soon.indexOf("Draft due - B - 2026-11-24 (tomorrow)")!==-1,soon)
check("reports: no deadline line",r("reports",{reports:Object.assign({},R,{next_deadline:null,overdue:0})}).indexOf("No upcoming deadline")!==-1)
check("reports: falls back to all findings without the open split",/sev-info[^>]*>4 Info/.test(r("reports",{reports:Object.assign({},R,{open_by_severity:undefined})})))
const none=r("reports",{reports:{reports:0}})
check("reports: empty state offers a new report",none.indexOf("No reports yet")!==-1&&/data-act="report-new"/.test(none))
check("reports: per-card error",r("reports",{errors:["reports"],reports:{reports:0}}).indexOf("load this card")!==-1)
check("reports: overdue badge in the head",ctx.dashCardBadge("reports",{reports:R}).indexOf("2 overdue")!==-1&&ctx.dashCardBadge("reports",{reports:{overdue:0}})==="")
}
{
const P={total:3,open:2,counts:{active:1,planned:1,done:1},overdue_tasks:1,items:[{id:4,uid:"pj_1",name:EVIL,client:EVIL,status:"active",status_label:"Active",color:"red",start_date:"2026-11-01",end_date:"2026-12-03",days_left:1,starts_in:-31,open_tasks:3,done_tasks:1,overdue_tasks:1,next_task:{title:EVIL,due:"2026-11-30",days_left:-2}},{id:5,uid:"pj_2",name:"Globex",client:"",status:"planned",status_label:"Planned",color:"blue",start_date:"2026-12-10",end_date:"",days_left:null,starts_in:8,open_tasks:0,done_tasks:0,overdue_tasks:0,next_task:null}]}
const h=r("active_projects",{active_projects:P})
clean("projects",h)
check("projects: each row opens its project",/data-act="project-open" data-id="4"/.test(h)&&/data-act="project-open" data-id="5"/.test(h))
check("projects: status, dates and open tasks",/>Active</.test(h)&&h.indexOf("2026-11-01 to 2026-12-03 - 3 open tasks, 1 overdue")!==-1&&h.indexOf("Starts 2026-12-10 - No tasks")!==-1,h)
check("projects: the end date is counted down",h.indexOf("Ends tomorrow")!==-1&&/dash-pj-when warn/.test(h)&&h.indexOf("Starts in 8 days")!==-1)
check("projects: the next task is in the tip",h.indexOf("Next task: &lt;img")!==-1&&h.indexOf("2 days overdue")!==-1)
check("projects: the colour dot comes from the project",/pj-dot pj-color-red/.test(h))
check("projects: foot links",/data-page="projects"/.test(h)&&/data-act="project-new"/.test(h)&&h.indexOf("2 open projects")!==-1)
check("projects: an ended project that is not done is red",ctx.dashProjectWhen({days_left:-3}).level==="bad"&&ctx.dashProjectWhen({days_left:-3}).text==="Ended 3 days ago, not marked done")
check("projects: overdue badge",ctx.dashCardBadge("active_projects",{active_projects:P}).indexOf("1 overdue")!==-1&&ctx.dashCardBadge("active_projects",{active_projects:{overdue_tasks:0}})==="")
const none=r("active_projects",{active_projects:{total:0,open:0,items:[]}})
check("projects: empty state offers a new project",none.indexOf("No projects yet")!==-1&&/data-act="project-new"/.test(none))
check("projects: all done says so",r("active_projects",{active_projects:{total:2,open:0,items:[]}}).indexOf("every project in this workspace is done")!==-1)
check("projects: per-card error",r("active_projects",{errors:["active_projects"],active_projects:{items:[]}}).indexOf("load this card")!==-1)
const T={total:40,favorite_count:1,favorites:[{id:"b_nmap",name:EVIL,alias:"nmap",kind:"cli",icon:"crosshair"}],recent:[{id:"b_ffuf",name:"ffuf",alias:"ffuf",kind:"cli",icon:"globe",relative:"5m ago"}]}
const t=r("tools_launch",{tools_launch:T})
clean("tools",t)
check("tools: favourites and last launched",t.indexOf(">Favourites<")!==-1&&t.indexOf(">Last launched<")!==-1&&t.indexOf("5m ago")!==-1)
check("tools: each tool launches by id",/data-act="tool-launch" data-id="b_nmap"/.test(t)&&/data-act="tool-launch" data-id="b_ffuf"/.test(t))
check("tools: the tool icon is used",/icon-crosshair/.test(t)&&/icon-globe/.test(t))
check("tools: empty library points to Tools",/data-page="tools"/.test(r("tools_launch",{tools_launch:{total:0,favorites:[],recent:[]}}))&&r("tools_launch",{tools_launch:{total:0,favorites:[],recent:[]}}).indexOf("No tools yet")!==-1)
check("tools: no favourites says how to add one",r("tools_launch",{tools_launch:{total:5,favorites:[],recent:[]}}).indexOf("star tools on the Tools page")!==-1)
const actions=ctx.renderActions()
check("quick actions: new project, import scan and tools",/data-q="project"/.test(actions)&&/data-q="import"/.test(actions)&&/data-q="tools"/.test(actions)&&/>New profile</.test(actions)&&actions.indexOf("New target")===-1)
const feed=r("recent_activity",{activity_feed:[{kind:"report",action:"edited",title:"R",relative:"",ref_id:1,ref_src:""},{kind:"project",action:"status changed to Active",title:"P",relative:"",ref_id:2,ref_src:""},{kind:"chain",action:"cancelled",title:"C",relative:"",ref_id:"r1",ref_src:""},{kind:"import",action:"imported",title:"nmap into web",relative:"",ref_id:"t1:i1",ref_src:"t1"},{kind:"target",action:"updated",title:"T",relative:"",ref_id:"t1",ref_src:""}]})
check("feed: reports, projects, chain runs, imports and profiles",feed.indexOf("Report edited")!==-1&&feed.indexOf("Project status changed to Active")!==-1&&feed.indexOf("Chain cancelled")!==-1&&feed.indexOf("Import imported")!==-1&&feed.indexOf("Profile updated")!==-1,feed)
check("feed: new kinds have their icons",/icon-report/.test(feed)&&/icon-briefcase/.test(feed)&&/icon-chain/.test(feed)&&/icon-flow-scan/.test(feed))
check("feed: a cancelled chain is flagged",/dash-feed-chain bad/.test(feed))
check("wording: no Set Elements and no target profile",r("missing_placeholders",{missing_placeholders:{live:true,live_name:"L",used_keys:2,missing_count:1,missing:[{key:"IP",commands:1,notes:0}]}}).indexOf("Set Elements")===-1&&/<span>Elements<\/span>/.test(r("missing_placeholders",{missing_placeholders:{live:true,live_name:"L",used_keys:2,missing_count:1,missing:[{key:"IP",commands:1,notes:0}]}})))
check("wording: the workspace card counts profiles",r("active_engagement",{active_engagement:{name:"Main",targets_count:3}}).indexOf("3 profiles in this workspace")!==-1)
check("wording: the profiles KPI",r("targets_count",{kpi:{targets:{value:2,week:0,series:[]}}}).indexOf(">profiles<")!==-1)
}
const head=ctx.renderCardHtml({id:"c<1>",widget:"unknown<w>",size:"1x1"},{catalog:{widgets:[]},stats:{},editMode:true})
check("card head escapes id and unknown widget",head.indexOf("c<1>")===-1&&head.indexOf("unknown<w>")===-1)
check("edit mode makes body inert",/data-kind="stat" inert/.test(head))
console.log("")
// Live target picker search (dashFilterTargets): name, hint and searchable values; all words must match; live first.
{
const L=[{id:"1",name:"web01.acme",hint:"10.10.20.15 · acme.example",search:"10.10.20.15 acme.example 443",live:false},{id:"2",name:"dc01.globex",hint:"172.16.5.10",search:"172.16.5.10 globex.local",live:true},{id:"3",name:"mail01.acme",hint:"10.10.20.25",search:"10.10.20.25",live:false}]
const f=(q)=>ctx.dashFilterTargets(L,q).map((t)=>t.id).join(",")
check("picker: empty query lists all, live first",f("")==="2,3,1",f(""))
check("picker: search by name",f("acme")==="3,1",f("acme"))
check("picker: search by IP",f("172.16")==="2",f("172.16"))
check("picker: search by a value not in the hint",f("443")==="1",f("443"))
check("picker: all words must match",f("acme 20.25")==="3",f("acme 20.25"))
check("picker: case-insensitive",f("WEB01")==="1",f("WEB01"))
check("picker: no match is empty",f("zzz")==="",f("zzz"))
check("picker: the live target name is escaped in the button",!/<img/.test(r("live_target",{live_target:{targets:[{id:"t",name:EVIL,live:true}],target:{id:"t",name:EVIL,engagement_status:"x",engagement_label:"X",values:[]}}})))
}
// GTK leaves the native tooltip over the open picker: its title is held while open and restored by closeDashPopover.
{
const dsrc=fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8")
check("picker: the trigger title is held while the picker is open",/function dashOpenLivePicker\(anchorEl\)\{\ncloseDashPopover\(\)\n[^\n]*\nif\(anchorEl\.title\)\{anchorEl\.dataset\.heldTitle=anchorEl\.title;anchorEl\.removeAttribute\("title"\)\}/.test(dsrc))
check("picker: closing a dashboard popover restores a held title",/function closeDashPopover\(\)\{[\s\S]*?held\.title=held\.dataset\.heldTitle[\s\S]*?\n\}/.test(dsrc))
}
const dashRuns=async()=>{
const runs=[],eaches=[],records=[]
const answers=[{targetId:"t1",targetName:"web01",map:{ipv4:"10.0.0.7"},names:["IPv4"],each:null,secretValues:[]},{targetId:"t1",targetName:"web01",map:{ipv4:"10.0.0.5"},names:["IPv4"],each:{element:"ipv4",values:["10.0.0.5","10.0.0.6"]},secretValues:[]}]
const sandbox={console,setTimeout,clearTimeout,document:{addEventListener(){},removeEventListener(){},getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]},window:{addEventListener(){}},showToast(){},termState:{commandRunConfirm:"risky"},
LoyaElements:require("../../UI/js/components/elements.js"),
bridgeCall:(name,args)=>{if(name==="commands.record_run")records.push(args);return Promise.resolve({})},
termDispatchRun:(text,meta)=>{runs.push([text,meta]);return Promise.resolve("s1")},
termRunEach:(items,title,meta)=>{eaches.push([items.map((item)=>item.command),meta]);return Promise.resolve({chain_id:"c1"})},
LoyaValuePicker:{resolveForRun:()=>Promise.resolve(answers.shift()),runItems:require("../../UI/js/components/value-picker-model.js").runItems}}
vm.createContext(sandbox)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8")+"\n;dashRefresh=()=>{}",sandbox)
const command={id:1,src:"Commands",title:"D",command:"x {IPv4}",resolved:"x {IPv4}",missing:["IPv4"]}
await sandbox.dashRunCommand(command,false)
await new Promise((resolve)=>setTimeout(resolve,5))
check("runs: a dashboard picker run sends the resolution to the terminal",runs.length===1&&runs[0][0]==="x 10.0.0.7"&&runs[0][1].resolution&&runs[0][1].resolution.targetId==="t1",JSON.stringify(runs))
check("runs: a dashboard picker run records its profile with the map",JSON.stringify(records)===JSON.stringify([[1,"Commands","x 10.0.0.7",{target_id:"t1",map:{ipv4:"10.0.0.7"}}]]),JSON.stringify(records))
records.length=0
await sandbox.dashRunCommand(command,false)
await new Promise((resolve)=>setTimeout(resolve,5))
check("runs: a dashboard each run sends the resolution to the terminal",eaches.length===1&&eaches[0][1].resolution&&eaches[0][1].resolution.each.element==="ipv4",JSON.stringify(eaches))
check("runs: every value of a dashboard each run records its profile",JSON.stringify(records.map((args)=>args[3]))===JSON.stringify([{target_id:"t1",map:{ipv4:"10.0.0.5"}},{target_id:"t1",map:{ipv4:"10.0.0.6"}}]),JSON.stringify(records))
}
dashRuns().catch((error)=>check("runs: the dashboard run checks finished",false,error&&error.stack)).then(()=>{
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
