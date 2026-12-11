const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const C=require(path.join(ROOT,"UI","js","components","monitor-feed-core.js"))
const {makeDocument,texts,settle}=require("./fake_dom.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const HOSTILE='<img src=x onerror="alert(1)">'
const NOW=new Date(2026,11,10,12,0,0).getTime()
function local(year,month,day,hour,minute){return new Date(year,month-1,day,hour,minute,0).toISOString()}
const raw=[
{id:"osint:5",at:local(2026,12,10,9,30),kind:"port",change:"added",severity:"high",label:"203.0.113.9 443/tcp https",detail:"Port open",source:"profile",origin:"nmap",target_id:"t1",target_name:"Example Corp",count:1},
{id:"osint:4",at:local(2026,12,10,8,5),kind:"email",change:"added",severity:"medium",label:"j***@example.com",detail:"Work emails",source:"osint",origin:"theharvester",target_id:"t1",target_name:"Example Corp",masked:true},
{id:"chain:1",at:local(2026,12,9,22,0),kind:"header",change:"changed",severity:"medium",label:"Server",detail:"Compare headers",old_value:"nginx/1.24",new_value:"nginx/1.27",source:"chain",origin:"Recon watch"},
{id:"schedule:1",at:local(2026,12,1,6,0),kind:"subdomain",change:"added",severity:"medium",label:"3 new subdomain items",source:"schedule",origin:"Nightly",count:3,target_name:"Example Corp"},
{id:HOSTILE,at:"bad",kind:HOSTILE,change:HOSTILE,severity:HOSTILE,label:HOSTILE,detail:HOSTILE,source:HOSTILE,origin:HOSTILE,target_name:HOSTILE,count:-4}
]
const items=raw.map(C.mfcNormalize)
eq("normalize: kinds, changes and severities are from the known lists",items.map((item)=>[item.kind,item.change,item.severity,item.source]),[["port","added","high","profile"],["email","added","medium","osint"],["header","changed","medium","chain"],["subdomain","added","medium","schedule"],["other","changed","low",""]])
eq("normalize: a broken row is still a plain item",[C.mfcNormalize(null).label,C.mfcNormalize(null).count,items[4].count,items[4].label],["(no value)",1,1,HOSTILE])
eq("titles: change and kind, or the count line",items.slice(0,4).map(C.mfcTitle),["New port","New email","Changed header","3 new subdomain items"])
eq("meta: a change shows both sides once",[C.mfcMeta(items[2]),C.mfcMeta(items[0]),C.mfcMeta(C.mfcNormalize({change:"changed",detail:"Registrar, was Old",old_value:"Old",new_value:"New"}))],["Compare headers. was nginx/1.24, now nginx/1.27","Port open","Registrar, was Old"])
eq("origin: source, tool and profile",[C.mfcOrigin(items[0]),C.mfcOrigin(items[2])],["Profile ports / nmap / Example Corp","Chain diff / Recon watch"])
const groups=C.mfcGroupDays(items,NOW)
eq("days: today, yesterday, a date and no date",groups.map((group)=>[group.label,group.items.length]),[["Today",2],["Yesterday",1],["1 Dec",1],["No date",1]])
eq("days: another year is named",C.mfcDayLabel(new Date(2025,0,5,10,0).getTime(),NOW),"5 Jan 2025")
eq("clock: local hours and minutes",[C.mfcClock(C.mfcTime(local(2026,12,10,9,5))),C.mfcClock(0)],["09:05",""])
eq("filters: only clean values reach the bridge",C.mfcFilterPayload({severity:"high",kind:"port",source:"chain",targetId:"t1",since:"2026-12-01",until:"2026-12-10",query:"  vpn  "},100),{limit:50,offset:100,severities:["high"],kinds:["port"],sources:["chain"],target_id:"t1",since:"2026-12-01",until:"2026-12-10",query:"vpn"})
eq("filters: hostile values are dropped",C.mfcFilterPayload({severity:HOSTILE,kind:"nope",source:"x",targetId:"../etc",since:"12/10/2026",until:HOSTILE},-5),{limit:50,offset:0})
eq("filters: how many are set",[C.mfcFiltersActive({}),C.mfcFiltersActive({severity:"high",kind:"port"})],[0,2])
eq("counts: totals with the severities that occur",[C.mfcCountsText({total:0}),C.mfcCountsText({total:1,counts:{severity:{high:1}}}),C.mfcCountsText({total:5,counts:{severity:{high:1,medium:3,low:1}}})],["No changes","1 change: 1 high","5 changes: 1 high, 3 medium, 1 low"])
check("empty: project, workspace and filtered texts differ",new Set([C.mfcEmptyText({project:{id:1}},false),C.mfcEmptyText({},false),C.mfcEmptyText({},true)]).size===3)
const summary={total:4,days:7,severity:{high:1,medium:3,low:0},profiles:2,items:raw.slice(0,4),notes:[HOSTILE]}
const card=C.mfcCardHtml(summary,NOW)
check("card: totals, levels and rows",card.indexOf("4 changes")>=0&&card.indexOf("last 7 days")>=0&&card.indexOf("1 high")>=0&&card.indexOf("New port")>=0&&card.indexOf('data-monitor-act="open"')>=0)
check("card: the empty state still opens the feed",C.mfcCardHtml({total:0,days:7},NOW).indexOf("No changes in the last 7 days.")>=0&&C.mfcCardHtml(null,NOW).indexOf('data-monitor-act="open"')>=0)
const hostileCard=C.mfcCardHtml({total:1,days:7,severity:{high:1},items:[raw[4]]},NOW)
check("card: data is escaped",hostileCard.indexOf("<img")<0&&hostileCard.indexOf("&lt;img")>=0,hostileCard)
eq("badge: only when something is high",[C.mfcBadgeHtml(summary),C.mfcBadgeHtml({total:3,severity:{medium:3}}),C.mfcBadgeHtml(null)],['<span class="dash-pill bad">1 high</span>',"",""])
eq("summary: numbers are clamped",[C.mfcCleanSummary({total:-5,days:0,severity:{high:"x"}}).total,C.mfcCleanSummary({total:-5,days:0}).days,C.mfcCleanSummary({severity:{high:"x"}}).high],[0,7,0])
const cardSource=fs.readFileSync(path.join(ROOT,"UI","js","components","card.js"),"utf8")
check("dashboard: the card and its badge are wired",cardSource.indexOf('widget==="monitor_changes"')>=0&&cardSource.indexOf("LoyaMonitorFeed.cardHtml(stats.monitor_changes)")>=0&&cardSource.indexOf("LoyaMonitorFeed.badgeHtml(stats.monitor_changes)")>=0&&cardSource.indexOf('monitor_changes:"monitor_changes"')>=0)
async function panel(){
const document=makeDocument()
const calls=[];const registered=[];const opened=[]
let reply=()=>({project:null,items:raw,total:5,more:true,masked:true,counts:{severity:{high:1,medium:3,low:1}},targets:[{id:"t1",name:"Example Corp"},{id:"t2",name:HOSTILE}],notes:["OSINT history is kept only with encryption at rest turned on."]})
const context={document,console,setTimeout,Promise,bridgeCall:(method,args)=>{calls.push([method,JSON.parse(JSON.stringify(args))]);try{return Promise.resolve(reply(args))}catch(error){return Promise.reject(error)}},LoyaExtensions:{register:(point,spec)=>registered.push([point,spec.id,spec.label,spec.order])},openSettingsTab:(tab,options)=>opened.push([tab,options&&options.focus])}
context.window=context
vm.createContext(context)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","monitor-feed-core.js"),"utf8"),context)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","monitor-feed.js"),"utf8")+"\nthis.LoyaMonitorFeed=LoyaMonitorFeed",context)
const feed=context.LoyaMonitorFeed
eq("panel: it registers the Changes tab of a project",registered,[["projects.tabs","changes","Changes",55]])
const host=document.createElement("div")
const cleanup=feed.mount(host,{id:7})
eq("panel: loading is announced",texts(host,".mf-status"),["Loading changes..."])
await settle()
eq("panel: the first call asks for the project feed",calls[0],["monitor.feed",[7,{limit:50,offset:0}]])
eq("panel: rows are grouped by day",texts(host,".mf-day-label").length>=3,true)
eq("panel: one row per item with its title",texts(host,".mf-title"),["New port","New email","Changed header","3 new subdomain items","Changed other"])
eq("panel: hostile text stays text",[host.querySelectorAll("img").length,texts(host,".mf-label")[3]],[0,HOSTILE])
eq("panel: masked rows say so",host.querySelectorAll(".mf-chip-masked").length,1)
eq("panel: the status counts and tells about masking",texts(host,".mf-status"),["5 changes: 1 high, 3 medium, 1 low. Personal values are masked."])
eq("panel: service notes are shown",texts(host,".mf-note"),["OSINT history is kept only with encryption at rest turned on."])
const select=host.querySelectorAll("select")[1]
eq("panel: the profile filter lists the profiles as text",select.children.map((option)=>option.textContent),["All profiles","Example Corp",HOSTILE])
const more=host.querySelector(".mf-more")
check("panel: more rows can be asked for",!more.classList.contains("is-hidden"))
more.click()
await settle()
eq("panel: the next page starts after the rows on screen",calls[1],["monitor.feed",[7,{limit:50,offset:5}]])
eq("panel: pages add up",host.querySelectorAll(".mf-row").length,10)
host.querySelectorAll("[data-monitor-level]")[1].click()
await settle()
eq("panel: a severity filter reloads from the start",calls[2],["monitor.feed",[7,{limit:50,offset:0,severities:["high"]}]])
eq("panel: the pressed level is marked",host.querySelectorAll("[data-monitor-level]").map((button)=>button.getAttribute("aria-pressed")),["false","true","false","false"])
const kind=host.querySelectorAll("select")[0]
kind.value="port";kind.dispatch("change")
await settle()
eq("panel: filters combine",calls[3][1][1],{limit:50,offset:0,severities:["high"],kinds:["port"]})
reply=()=>({project:null,items:[],total:0,more:false,counts:{severity:{}},targets:[]})
host.querySelector(".mf-button").click()
await settle()
eq("panel: an empty filtered feed says why",texts(host,".mf-empty"),["No change matches these filters."])
reply=()=>{throw new Error("Error: The workspace is locked.")}
host.querySelector(".mf-button").click()
await settle()
eq("panel: a failure is shown as text",texts(host,".mf-empty"),["The workspace is locked."])
host.querySelector(".mf-link").click()
eq("panel: Notify me opens the channels in Settings",opened,[["extensions","#setChannelsBox"]])
const before=calls.length
cleanup()
reply=()=>({items:raw,total:5})
host.querySelector(".mf-button").click()
await settle()
eq("panel: a late answer after leaving the tab draws nothing",[calls.length-before,host.querySelectorAll(".mf-row").length],[1,0])
const second=document.createElement("div")
feed.mount(second,{projectId:null})
await settle()
eq("panel: without a project it asks for the workspace",calls[calls.length-1][1][0],null)
}
panel().catch((error)=>{failed++;console.log("  FAIL  panel crashed  ->  "+(error&&error.stack||error))}).then(()=>{
console.log("monitor feed: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
