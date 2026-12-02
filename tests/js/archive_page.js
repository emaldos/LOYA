const fs=require("fs")
const path=require("path")
const read=(...p)=>fs.readFileSync(path.join(__dirname,"..","..",...p),"utf8")
const UI=read("UI","js","components","archive-ui.js")
const PAGE=read("UI","js","pages","archive.js")
const MAIN=read("UI","windows","main.html")
const APP=read("UI","js","app.js")
const CSS=read("UI","css","pages","archive.css")
const HTML=read("UI","pages","archive.html")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,got,want){const a=JSON.stringify(got),b=JSON.stringify(want);check(name,a===b,a+" != "+b)}
const calls=[]
const toasts=[]
const sandbox={bridgeCall:(name,args)=>{calls.push([name,args]);return Promise.resolve(name==="archive.ties"?{notes:[{id:1,archived:false}],reports:[]}:{count:(args&&args[1]||[]).length,cascade:{notes:args&&args[3]?1:0,reports:0}})},showToast:(m,t)=>toasts.push([m,t||""]),appConfirm:()=>Promise.resolve(sandbox.answer),document:{dispatchEvent:()=>true},CustomEvent:function(name,init){this.type=name;this.detail=init&&init.detail},goToPage:()=>Promise.resolve(),answer:true}
const names=["ARCH_AREAS","archRef","archArchiveArgs","archUnarchiveArgs","archFormatDate","archIdleDays","archCascadeText","archBannerText","archFilterRows","archSortRows","archGroupByArea","archCountsLabel","archSuggestionLabel","archToggleHtml","archChipHtml","archArchive","archUnarchive","archMenuItem","archIncluded","archSetIncluded","archPgFiltersFrom","archPgRowHtml","archPgDeletePayload","archPgRestoreGroups","archPgSelectLabel","archPgKey"]
const A=new Function(...Object.keys(sandbox),UI+"\n"+PAGE+";return{"+names.join(",")+"}")(...Object.values(sandbox))
const NOW=Date.parse("2026-11-28T12:00:00Z")
const day=(n)=>new Date(NOW-n*86400000).toISOString()
const rows=[
{area:"notes",id:1,key:"1",title:"Old recon",detail:"Recon",archived_at:day(2),archived_reason:"manual",last_used_at:day(200),updated_at:day(210)},
{area:"reports",id:4,key:"4",title:"ACME 2025",detail:"final",archived_at:day(40),archived_reason:"suggested",last_used_at:"",updated_at:day(400)},
{area:"commands",id:7,src:"CommandsNotes",key:"CommandsNotes:7",title:"Spray",detail:"nxc smb {IP}",archived_at:day(10),archived_reason:"manual",last_used_at:day(5),updated_at:day(50)},
{area:"targets",id:"t1",key:"p1:t1",profile_id:"p1",profile_name:"ACME",title:"dc01",detail:"",archived_at:day(1),archived_reason:"manual",last_used_at:"",updated_at:day(90)},
{area:"targets",id:"t2",key:"default:t2",profile_id:"default",profile_name:"Default",title:"web01",detail:"",archived_at:day(3),archived_reason:"manual",last_used_at:"",updated_at:day(1)}]
const ids=(list)=>list.map((r)=>r.area+":"+r.id).join(",")
check("filter: all",ids(A.archFilterRows(rows,{},NOW))===ids(rows))
eq("filter: by type",ids(A.archFilterRows(rows,{area:"targets"},NOW)),"targets:t1,targets:t2")
eq("filter: query on title, detail and profile",[ids(A.archFilterRows(rows,{query:"acme"},NOW)),ids(A.archFilterRows(rows,{query:"NXC"},NOW))],["reports:4,targets:t1","commands:7"])
const from=day(5).slice(0,10),to=day(1).slice(0,10)
eq("filter: archived date range is inclusive",ids(A.archFilterRows(rows,{from,to},NOW)),"notes:1,targets:t1,targets:t2")
eq("filter: never used",ids(A.archFilterRows(rows,{lastUsed:"never"},NOW)),"reports:4,targets:t1,targets:t2")
eq("filter: not used for 90 days",ids(A.archFilterRows(rows,{unusedDays:"90"},NOW)),"notes:1,reports:4,targets:t1")
eq("sort: newest archived first",ids(A.archSortRows(rows,"archived")),"targets:t1,notes:1,targets:t2,commands:7,reports:4")
eq("sort: name",A.archSortRows(rows,"title").map((r)=>r.title),["ACME 2025","dc01","Old recon","Spray","web01"])
eq("sort: last used first",A.archSortRows(rows,"used").map((r)=>r.id)[0],7)
eq("idle days use the latest of last used and changed",[A.archIdleDays(rows[0],NOW),A.archIdleDays(rows[2],NOW),A.archIdleDays({},NOW)],[200,5,null])
eq("group by area",Object.keys(A.archGroupByArea(rows)),["notes","reports","commands","targets"])
eq("counts label",[A.archCountsLabel({notes:2,targets:1}),A.archCountsLabel({})],["2 notes, 1 profile","Nothing is archived"])
eq("filters from the page controls",A.archPgFiltersFrom({area:"notes",used:"90",sort:"title"}),{area:"notes",query:"",from:"",to:"",lastUsed:"",unusedDays:"90",sort:"title"})
eq("filters: never used",A.archPgFiltersFrom({used:"never"}).lastUsed,"never")
eq("payload: archive args per area",[A.archArchiveArgs("notes",[{id:"3"}]),A.archArchiveArgs("commands",[{id:7,src:"Commands"}],{reason:"suggested"}),A.archArchiveArgs("targets",[{id:"t1"}],{cascade:true,profileId:"p1"})],[["notes",[3],"manual",false,null],["commands",[{src:"Commands",id:7}],"suggested",false,null],["targets",["t1"],"manual",true,"p1"]])
eq("payload: a standalone command defaults to CommandsNotes",A.archRef("commands",{id:"9"}),{src:"CommandsNotes",id:9})
eq("payload: unarchive args",A.archUnarchiveArgs("targets",[{id:"t1"}],{cascade:true,profileId:"p1"}),["targets",["t1"],true,"p1"])
eq("payload: bulk delete keeps what the bridge needs",A.archPgDeletePayload([rows[2],rows[3]]),[{area:"commands",id:7,src:"CommandsNotes",profile_id:"",key:"CommandsNotes:7",title:"Spray"},{area:"targets",id:"t1",src:"",profile_id:"p1",key:"p1:t1",title:"dc01"}])
const groups=A.archPgRestoreGroups(rows)
eq("bulk restore: one call per area and target profile",groups.map((g)=>[g.area,g.profileId,g.items.length]),[["notes",null,1],["reports",null,1],["commands",null,1],["targets","p1",1],["targets","default",1]])
check("cascade text",A.archCascadeText({notes:[{archived:false},{archived:false}],reports:[{archived:false},{archived:true}]})==="This target is tied to 2 notes and 1 report. Archive them too?")
check("cascade text: nothing tied",A.archCascadeText({notes:[{archived:true}],reports:[]})==="")
const banner=A.archBannerText({area:"reports",archived_at:"2026-11-20T10:00:00Z",archived_reason:"suggested"})
check("banner: names the type, the date and that it is read only",/^This report is archived since .+2026 after a suggestion\. It is read only/.test(banner),banner)
check("banner: no date",A.archBannerText({area:"notes"}).startsWith("This note is archived. It is read only"))
check("suggestion label",A.archSuggestionLabel({area:"chains",idle_days:120})==="Chain not used for 120 days"&&A.archSuggestionLabel({area:"notes",idle_days:1})==="Note not used for 1 day")
const html=A.archPgRowHtml(Object.assign({},rows[3],{title:"<img src=x>"}),true,NOW)
check("row: escapes, keeps the profile and the selection",html.includes("&lt;img src=x&gt;")&&!html.includes("<img")&&html.includes("ACME")&&/data-arch-key="targets:p1:t1" checked/.test(html))
check("row: never used and the reason",html.includes(">Never<")&&A.archPgRowHtml(rows[1],false,NOW).includes("Suggested"))
check("row: profiles cannot be opened",!A.archPgRowHtml({area:"profiles",id:"p",key:"p",title:"P",archived_at:day(1)},false,NOW).includes('data-arch-act="open"')&&A.archPgRowHtml(rows[0],false,NOW).includes('data-arch-act="open"'))
check("select label",A.archPgSelectLabel(0,3)==="Select all"&&A.archPgSelectLabel(2,3)==="2 selected"&&A.archPgSelectLabel(0,0)==="Nothing to select")
check("toggle html",A.archToggleHtml("archToggle-notes",true).includes('id="archToggle-notes" checked')&&A.archToggleHtml("x",false).includes("Include archived"))
check("chip only on archived items",A.archChipHtml({archived:true}).includes("Archived")&&A.archChipHtml({archived:false})==="")
A.archSetIncluded("notes",true)
check("include flag is per list",A.archIncluded("notes")&&!A.archIncluded("reports"))
const menu=A.archMenuItem("notes",{id:1,archived:false}),menu2=A.archMenuItem("notes",{id:1,archived:true})
check("menu item: archive or unarchive",menu.label==="Archive"&&menu.icon==="archive"&&menu2.label==="Unarchive"&&menu2.icon==="restore")
check("html: filters, bulk actions and list",["archAreaFilter","archSearch","archFrom","archTo","archUsedFilter","archSort","archSelectAll","archBulkRestore","archBulkDelete","archList","archSuggest"].every((id)=>HTML.includes('id="'+id+'"')))
check("html: no inline style or script",!/style=|<script/i.test(HTML))
check("main: page section, stylesheet and scripts in order",MAIN.includes('<section class="page" data-page="archive"></section>')&&MAIN.includes('href="../css/pages/archive.css"')&&MAIN.indexOf("components/archive-ui.js")<MAIN.indexOf("pages/notes.js")&&MAIN.indexOf("pages/archive.js")<MAIN.indexOf("js/app.js"))
check("app: page loader",/archive:initArchive/.test(APP))
check("css: one rule per line and viewport units go through --ui-vu",CSS.split("\n").filter(Boolean).every((l)=>/^[^{}]+\{[^{}]*\}$/.test(l))&&!/\d(vh|vw)(?!\*var\(--ui-vu\))/.test(CSS.replace(/calc\(\d+v[hw]\*var\(--ui-vu\)\)/g,"")))
check("no comments in the new files",!/^\s*\/\//m.test(UI)&&!/^\s*\/\//m.test(PAGE)&&!/\/\*/.test(CSS))
check("no long dashes",![UI,PAGE,CSS,HTML].some((t)=>/[–—]/.test(t)))
const pageFiles=["notes.js","notes_sidebar.js","commands.js","reporting.js","profiles_list.js","chains.js","dashboard.js","settings.js"].map((f)=>[f,read("UI","js","pages",f)])
check("pages: every list passes its include flag",["notes.js","commands.js","reporting.js","profiles_list.js","chains.js"].every((f)=>pageFiles.find((p)=>p[0]===f)[1].includes("archSyncToggle(")||pageFiles.find((p)=>p[0]===f)[1].includes('archIncluded("notes")')))
check("pages: banner on direct open",["notes.js","reporting.js","chains.js"].every((f)=>pageFiles.find((p)=>p[0]===f)[1].includes("archRenderBanner(")))
check("pages: archive in the item menus",pageFiles.filter((p)=>/archMenuItem\(|rpgArchiveMenuItem\(|profilesArchive\(|chainsArchiveCurrent/.test(p[1])).length>=5)
check("settings: suggestion threshold is wired",pageFiles.find((p)=>p[0]==="settings.js")[1].includes('bridgeCall("archive.set_settings"')&&read("UI","pages","settings.html").includes('id="setArchDays"'))
check("dashboard: suggestion card",pageFiles.find((p)=>p[0]==="dashboard.js")[1].includes('bridgeCall("archive.suggestions"')&&read("UI","pages","dashboard.html").includes('id="dashArchSuggest"'))
sandbox.answer=true
A.archArchive("targets",[{id:"t1",name:"dc01"}],{profileId:"p1"}).then(()=>{
const call=calls.find((c)=>c[0]==="archive.archive")
eq("archive a target asks about its ties, then cascades",[calls[0][0],call&&call[1]],["archive.ties",["targets",["t1"],"manual",true,"p1"]])
check("toast names the cascade",toasts.some((t)=>t[0]==="Archived dc01 with 1 note"),JSON.stringify(toasts))
calls.length=0;sandbox.answer="extra"
return A.archArchive("targets",[{id:"t1",name:"dc01"}])
}).then(()=>{
eq("only the target",calls.find((c)=>c[0]==="archive.archive")[1][3],false)
calls.length=0;sandbox.answer=false
return A.archArchive("targets",[{id:"t1",name:"dc01"}])
}).then((res)=>{
check("cancel archives nothing",res===null&&!calls.some((c)=>c[0]==="archive.archive"))
calls.length=0
return A.archUnarchive("commands",[{id:7,src:"CommandsNotes",title:"Spray"}])
}).then(()=>{
eq("unarchive payload",calls[0],["archive.unarchive",["commands",[{src:"CommandsNotes",id:7}],false,null]])
console.log(`archive_page: ${passed} passed, ${failed} failed`)
process.exit(failed?1:0)
}).catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
