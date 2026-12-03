const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
const MAIN=read("UI","windows","main.html"),APP=read("UI","js","app.js"),HTML=read("UI","pages","projects.html")
const SCRIPT_NAMES=["projects_model","projects_overview","projects_items","projects_timeline","projects_details","projects_transfer","projects"]
const SCRIPTS=SCRIPT_NAMES.map((name)=>read("UI","js","pages",name+".js"))
const CSS_FILES=[["UI","css","pages","projects.css"],["UI","css","pages","projects_items.css"]]
const CSS=CSS_FILES.map((parts)=>read(...parts))
const right=MAIN.slice(MAIN.indexOf('id="bottomNavRight"'),MAIN.indexOf("</nav>"))
const button='<button class="nav-btn" data-page="projects" title="Projects: one place for a client\'s targets, reports, notes and terminal work"><i class="icon icon-briefcase"></i><span>Projects</span></button>'
check("main: Projects button opens the right group, right before Chains",right.indexOf(button)===right.indexOf("\n")+1&&right.indexOf(button)<right.indexOf('data-page="chains"'))
check("main: in the full tab chat mode the Chat button goes right before Projects",/view\.right\.insertBefore\(view\.toggle,view\.right\.children\[0\]\|\|null\)/.test(read("UI","js","components","team-chat-drawer.js")))
check("main: one Projects button and one section",MAIN.split('data-page="projects"').length===3)
check("main: section right after tools",MAIN.includes('<section class="page" data-page="tools"></section>\n<section class="page" data-page="projects"></section>\n'))
const links=MAIN.match(/<link rel="stylesheet"[^>]*>/g)||[]
const linkIndex=(name)=>links.findIndex((link)=>link.includes('href="../css/'+name+'"'))
check("main: stylesheets of the projects packages before glass.css",["terminal-project.css","pages/reporting_project.css","pages/projects.css","pages/projects_items.css"].every((name)=>linkIndex(name)>=0&&linkIndex(name)<links.length-1)&&links[links.length-1].includes("glass.css"))
check("main: projects.css before projects_items.css",linkIndex("pages/projects.css")<linkIndex("pages/projects_items.css"))
check("main: terminal-project.js right after terminal-mini.js",MAIN.includes('<script src="../js/components/terminal-mini.js"></script>\n<script src="../js/components/terminal-project.js"></script>\n'))
check("main: reporting_project.js right after reporting.js",MAIN.includes('<script src="../js/pages/reporting.js"></script>\n<script src="../js/pages/reporting_project.js"></script>\n'))
check("main: the seven projects scripts right after tools_detect.js in order",MAIN.includes(['tools_detect'].concat(SCRIPT_NAMES).map((name)=>'<script src="../js/pages/'+name+'.js"></script>').join("\n")+"\n"))
check("main: projects scripts load before app.js and after profile-card.js",MAIN.indexOf("pages/projects.js")<MAIN.indexOf("js/app.js")&&MAIN.indexOf("components/profile-card.js")<MAIN.indexOf("pages/projects_model.js"))
check("app: projects page loader",/const PAGE_LOADERS=\{[^}]*\bprojects:initProjects\b[^}]*\}/.test(APP))
const allJs=SCRIPTS.join("\n")
const generated=new Set((allJs.match(/id="([A-Za-z][\w-]*)"/g)||[]).map((text)=>text.slice(4,-1)))
const used=Array.from(new Set((allJs.match(/getElementById\("([^"]+)"\)/g)||[]).map((text)=>/"([^"]+)"/.exec(text)[1])))
const missing=used.filter((id)=>!HTML.includes('id="'+id+'"')&&!generated.has(id))
check("html: every id the page scripts ask for exists",used.length>=15&&!missing.length,missing)
const htmlIds=HTML.match(/id="([^"]+)"/g)||[]
check("html: ids are unique",new Set(htmlIds).size===htmlIds.length)
check("html: no inline style, style block, script or handler",!/\sstyle=|<style|<script|\son[a-z]+\s*=/i.test(HTML))
check("html: the workspace chip explains workspaces",HTML.includes('title="Projects live inside a workspace. Switch workspace on the Targets page."'))
const mine=[["UI","pages","projects.html"]].concat(SCRIPT_NAMES.map((name)=>["UI","js","pages",name+".js"]),CSS_FILES,[["tests","js","projects_model.js"],["tests","js","projects_page.js"]])
mine.forEach((parts)=>{
const text=read(...parts),name=parts[parts.length-1]
check(name+": LF line endings",!text.includes("\r"))
check(name+": no blank lines",!/\n\s*\n/.test(text.trimEnd()))
check(name+": no em or en dash",![8211,8212].some((code)=>text.includes(String.fromCharCode(code))))
check(name+": no comments",!/^\s*\/\/|\/\*/m.test(text.replace(/"[^"\n]*"|'[^'\n]*'/g,"")))
})
CSS.forEach((text,position)=>{
const name=CSS_FILES[position][CSS_FILES[position].length-1]
const lines=text.trimEnd().split("\n")
check(name+": one rule per line",lines.every((line)=>line.endsWith("}")&&(line.match(/\{/g)||[]).length===(line.match(/\}/g)||[]).length),lines.filter((line)=>!line.endsWith("}")))
check(name+": colours only through var()",!/#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(/.test(text))
const classes=Array.from(new Set((text.replace(/\{[^{}]*\}/g," ").match(/\.[A-Za-z][\w-]*/g)||[]).map((token)=>token.slice(1))))
const foreign=classes.filter((token)=>!/^pj-/.test(token)&&!/^is-/.test(token)&&token!=="icon")
check(name+": classes start with pj-",classes.length>10&&!foreign.length,foreign)
check(name+": no backdrop-filter on nested elements",!/backdrop-filter/.test(text))
})
check("css: project colours map to theme tokens",PROJECTS_COLOR_RULES())
function PROJECTS_COLOR_RULES(){return ["blue","green","amber","red","violet","teal","grey"].every((color)=>new RegExp("^\\.pj-color-"+color+"\\{--pj-color:var\\(--[a-z-]+\\)\\}$","m").test(CSS[0]))}
const components=read("UI","css","components.css")
check("icon: .icon-briefcase rule with the -webkit- mask twin, local file",/\.icon-briefcase\{-webkit-mask-image:url\(\.\.\/\.\.\/Assets\/icons\/briefcase\.svg\);mask-image:url\(\.\.\/\.\.\/Assets\/icons\/briefcase\.svg\)\}/.test(components))
const svg=read("Assets","icons","briefcase.svg")
check("icon: briefcase.svg is a local 24x24 stroke icon",/viewBox="0 0 24 24"/.test(svg)&&/stroke="currentColor"/.test(svg)&&!/https?:\/\/(?!www\.w3\.org)/.test(svg))
const palette=read("UI","js","components","palette.js")
check("palette: Go to Projects, New project, Bind this tab",palette.includes('{id:"nav-projects",label:"Go to Projects"')&&palette.includes('{id:"projects-new",label:"Projects: New project"')&&palette.includes('{id:"terminal-bind-project",label:"Terminal: Bind this tab to a project"')&&palette.includes("LoyaProjectTerminal.bindActive()"))
const archiveUi=read("UI","js","components","archive-ui.js"),archivePage=read("UI","js","pages","archive.js"),archiveHtml=read("UI","pages","archive.html")
check("archive: projects area, label and plural",archiveUi.includes('projects:"Project"}')&&archiveUi.includes('projects:"projects"}'))
check("archive: open action goes to the project",archivePage.includes('if(row.area==="projects")return window.LoyaProjects?LoyaProjects.open(row.id):goToPage("projects")'))
check("archive: type filter lists projects",archiveHtml.includes('<option value="projects">Projects</option>'))
check("settings: Recycle Bin label",read("UI","js","pages","settings.js").includes('project:"Project"}'))
const events=[],calls=[],toasts=[],pages=[]
const documentStub={listeners:{},addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)},dispatchEvent(event){events.push(event);(this.listeners[event.type]||[]).forEach((handler)=>handler(event));return true},querySelector:()=>null,querySelectorAll:()=>[],getElementById:()=>null}
const bridge={}
const sandbox={console,document:documentStub,window:{},module:{exports:{}},CustomEvent:function(type,init){this.type=type;this.detail=init&&init.detail},setTimeout,Promise,showToast:(message,type)=>toasts.push([message,type||""]),bridgeCall:(name,args)=>{calls.push([name,args||[]]);const handler=bridge[name];return handler?Promise.resolve().then(()=>handler(...(args||[]))):Promise.reject(new Error("bridge method missing: "+name))},goToPage:(page)=>{pages.push(page);return Promise.resolve()},appConfirm:()=>Promise.resolve(true)}
vm.createContext(sandbox)
SCRIPTS.forEach((code,position)=>vm.runInContext(code,sandbox,{filename:SCRIPT_NAMES[position]+".js"}))
const run=(code)=>vm.runInContext(code,sandbox)
check("global: LoyaProjects with open, refresh, current",typeof sandbox.window.LoyaProjects==="object"&&["open","refresh","current"].every((key)=>typeof sandbox.window.LoyaProjects[key]==="function"))
check("global: initProjects fetches its own page",typeof sandbox.initProjects==="function"&&SCRIPTS[6].includes('fetch("../pages/projects.html")'))
run('projectsState.loading=false;projectsState.activeWorkspaceId="w1";projectsState.workspaces=[{id:"w1",name:"Default",active:true},{id:"w2",name:"Lab"}];projectsState.list=[{id:1,name:"Acme <b>",client:"Acme",status:"active",color:"teal",workspace_id:"w1",counts:{targets:2}},{id:2,name:"Beta",status:"planned",color:"red",workspace_id:"w1",archived:true},{id:3,name:"Gamma",status:"done",workspace_id:"w2"}];projectsState.currentId=1')
const listHtml=run("projectsListHtml()")
check("list: rows of the active workspace, escaped, selected row marked",listHtml.includes('data-project-id="1"')&&listHtml.includes("Acme &lt;b&gt;")&&!listHtml.includes("<b>")&&/pj-list-row pj-color-teal is-on/.test(listHtml)&&listHtml.includes("Acme, 2 targets"))
check("list: archived chip",/data-project-id="2"[\s\S]*?Archived/.test(listHtml))
check("list: other workspaces collapsed with a count",listHtml.includes("In other workspaces (1)")&&!listHtml.includes("Gamma")&&listHtml.includes('aria-expanded="false"'))
run("projectsState.othersOpen=true")
const openHtml=run("projectsListHtml()")
check("list: open group says where to switch, row cannot be opened",openHtml.includes("Switch to Lab to open")&&openHtml.includes("In workspace Lab. Switch workspace on the Targets page to open it.")&&!openHtml.includes('data-project-id="3"'))
run('projectsState.status="done"')
check("list: filters that hide everything say so",run("projectsListHtml()").includes("No projects match these filters."))
run('projectsState.status="all";projectsState.list=[];')
check("list: empty workspace",run("projectsListHtml()").includes("No projects in this workspace yet."))
check("empty state text of the plan",run("PROJECTS_EMPTY_TEXT")==="A project gathers one client's targets, reports, notes and terminal work. Nothing moves: every item stays in its own tab.")
const project={id:1,uid:"pj_0123456789abcdef",name:"Acme",status:"active",color:"blue",workspace_id:"w1",default_target_id:"t1",default_report_uid:"r2",scope_note:"No DoS",start_date:"2026-12-01",end_date:"2026-12-12",archived:false,contacts:[]}
const overview={targets:[{target_id:"t1",name:"web01",engagement_status:"in_progress",live:true,state:"ok"},{target_id:"t2",name:"api<01>",engagement_status:"not_started",state:"missing"}],reports:[{id:5,uid:"r1",title:"Old",status:"final",findings:{high:1}},{id:6,uid:"r2",title:"Acme external",status:"draft",findings:{critical:1,medium:2}}],runs:[{command:"nmap -sV web01",state:"done",exit_code:0,started_at:"2026-12-02T12:01:00",target_name:"web01"}],tasks_open:[{id:9,title:"Retest SQLi"}],notes:[{id:3,name:"Recon",via:"target"}],loot_count:4,evidence_count:2}
sandbox.__project=project
sandbox.__overview=overview
const ovHtml=run("projectsOverviewHtml(__overview,__project)")
check("overview: every card of the plan",["targets","report","findings","runs","tasks","notes","tabs","loot","scope"].every((card)=>ovHtml.includes('data-card="'+card+'"')))
check("overview: default target, live tag and missing state, names escaped",ovHtml.includes(">default<")&&ovHtml.includes(">live<")&&ovHtml.includes("Not found")&&ovHtml.includes("api&lt;01&gt;"))
check("overview: default report wins over the first",ovHtml.includes(">Acme external<")&&ovHtml.includes("+1 more"))
check("overview: findings by severity over linked reports",/pj-sev-critical"><b>1<\/b>/.test(ovHtml)&&/pj-sev-high"><b>1<\/b>/.test(ovHtml)&&/pj-sev-medium"><b>2<\/b>/.test(ovHtml))
check("overview: runs, tasks, notes via target, counts",ovHtml.includes("nmap -sV web01")&&ovHtml.includes('data-task-id="9"')&&ovHtml.includes("via target")&&/<b>4<\/b><span>Loot/.test(ovHtml))
const emptyOverview=run('projectsOverviewHtml({targets:[],reports:[],runs:[],tasks_open:[],notes:[]},__project)')
check("overview: empty states of the plan",emptyOverview.includes("Link the client&#39;s profiles so terminal tabs can fill commands from them.")&&emptyOverview.includes("No report yet.")&&emptyOverview.includes("Bind a terminal tab to this project to see its runs here.")&&emptyOverview.includes('data-pj-act="link-target"')&&emptyOverview.includes('data-pj-act="create-target"')&&emptyOverview.includes('data-pj-act="new-report"')&&emptyOverview.includes('data-pj-act="link-report"')&&emptyOverview.includes('data-pj-act="open-terminal"'))
sandbox.window.LoyaProjectTerminal={bindings:()=>[{sessionId:"s1",label:"Acme 1",projectUid:"pj_0123456789abcdef",targetName:"web01"},{sessionId:"s2",label:"Other",projectUid:"pj_ffffffffffffffff"}]}
const tabsHtml=run("projectsOverviewTabsBodyHtml(__project)")
check("overview: open tabs only of this project",tabsHtml.includes('data-session="s1"')&&!tabsHtml.includes('data-session="s2"'))
const itemsHtml=run('projectsItemsHtml([{kind:"target",ref:"t1",label:"web01",state:"ok"},{kind:"report",ref:"r9",label:"Gone",state:"missing"},{kind:"note",ref:"4",label:"Archived note",state:"archived",linked_by:"auto"}],false)')
check("items: six sections with Link existing, create only where it makes sense",(itemsHtml.match(/class="pj-items-section"/g)||[]).length===6&&(itemsHtml.match(/data-pj-act="link"/g)||[]).length===6&&(itemsHtml.match(/data-pj-act="create"/g)||[]).length===3)
check("items: missing rows grey with Not found and no Open",/pj-item-row pj-state-missing[\s\S]*?Not found[\s\S]*?data-pj-item="open"[^>]*disabled/.test(itemsHtml))
check("items: archived state and auto chip",itemsHtml.includes("pj-state-archived")&&itemsHtml.includes(">auto<"))
check("items: archived project hides the link buttons",!run('projectsItemsHtml([],true)').includes('data-pj-act="link"'))
eq("items: overview fallback keeps direct notes only",run('projectsItemsFromOverview(__overview)').map((link)=>link.kind+":"+link.ref),["target:t1","target:t2","report:r1","report:r2"])
const timelineHtml=run('projectsTimelineBodyHtml([{id:1,ts:"2026-12-02T10:00:00",kind:"milestone",title:"Kick-off",source:"user"},{ts:"2026-12-02T09:00:00",kind:"run",title:"nmap <x>",source:"system"},{id:2,ts:"2026-12-01T09:00:00",kind:"created",title:"Created",source:"ai"}],"all",false,new Date(2026,11,2,15).getTime())')
check("timeline: day separators, escaped titles, delete only on user kinds",timelineHtml.includes(">Today<")&&timelineHtml.includes(">Yesterday<")&&timelineHtml.includes("nmap &lt;x&gt;")&&(timelineHtml.match(/data-pj-tl="delete"/g)||[]).length===1&&timelineHtml.includes("by AI"))
check("timeline: filters of the plan",run('projectsTimelineToolbarHtml("runs",false)').includes('data-pj-tl-filter="runs" class="is-on"')&&["all","runs","evidence","reports","milestones"].every((id)=>run('projectsTimelineToolbarHtml("all",false)').includes('data-pj-tl-filter="'+id+'"')))
const formHtml=run('projectsFormHtml("projectsForm",Object.assign({},__project,{contacts:[{name:"Jane",email:"j@x",primary:true}]}),{full:true,targets:__overview.targets,reports:__overview.reports})')
check("details: every field of the plan",["name","client","code","status","start_date","end_date","default_target_id","default_report_uid","scope_note","description"].every((field)=>formHtml.includes('id="projectsForm'+field+'"'))&&(formHtml.match(/name="projectsFormColor"/g)||[]).length===7&&formHtml.includes('name="projectsFormPrimary" data-contact-field="primary" checked'))
check("create card: workspace targets checklist",run('projectsFormHtml("projectsCard",{},{create:true,workspaceTargets:[{id:"t1",name:"web01",kind:"host"}],pickedTargets:["t1"]})').includes('data-target-id="t1" checked'))
eq("export options: links only drops the bundle parts",run('projectsExportOptions(false,{reports:true,profiles:true},"1234")'),{bundle:{reports:false,profiles:false,notes:false},pin:"1234"})
eq("import summary",run('projectsImportSummaryText(projectsImportSummary({links:[{status:"found"},{status:"found_by_name"},{status:"bundle"},{status:"weird"}]}))'),"1 found, 1 found by name, 1 import from bundle, 1 missing, dropped")
check("import preview: clash names the imported project",run('projectsImportPreviewHtml({name:"Acme (imported)",clash:true,links:[]})').includes("imported as Acme (imported)"))
check("import preview: reads the backend shape with project.final_name",run('projectsImportPreviewHtml({token:"t",project:{name:"Acme",final_name:"Acme (imported)",clash:true},links:[{kind:"note",label:"N",status:"missing"}]})').includes("imported as Acme (imported)"))
const settle=()=>new Promise((resolve)=>setTimeout(resolve,20))
;(async()=>{
run("projectsState.current=__project;projectsState.overview=__overview;projectsItemsRefresh=()=>Promise.resolve()")
let attempts=0
bridge["projects.link"]=(projectId,items)=>{attempts++;if(!items[0].move)throw new Error("moved: That report is in project Beta.");return [{kind:"report",ref:items[0].ref,label:"R",state:"ok"}]}
const linked=await run('projectsItemsLink([{kind:"report",ref:"r7",label:"R"}])')
check("link: a report in another project asks, then moves it",linked===true&&attempts===2&&calls.filter((call)=>call[0]==="projects.link").pop()[1][1][0].move===true)
check("link: dispatches loya:projects-changed from the page",events.some((event)=>event.type==="loya:projects-changed"&&event.detail.source==="projects-page"&&event.detail.action==="link"&&event.detail.projectUid===project.uid))
sandbox.appConfirm=()=>Promise.resolve(false)
const declined=await run('projectsItemsLink([{kind:"report",ref:"r8",label:"R"}])')
check("link: declining the move links nothing",declined===false)
bridge["reports.target_link"]=()=>true
await run('projectsItemsLinkTargetsToReports([{id:6}])')
const targetCall=calls.filter((call)=>call[0]==="reports.target_link").pop()
eq("link: the project's targets go to the report with the workspace",targetCall&&targetCall[1],[6,[{target_id:"t1",profile_id:"w1"}]])
pages.length=0
run('projectsState.ready=false')
await sandbox.window.LoyaProjects.open(7,"timeline")
check("open: goes to the page and remembers the project and tab",pages[0]==="projects"&&run("projectsState.currentId")===7&&run("projectsState.tab")==="timeline"&&run("projectsState.forceId")===7)
check("current: a copy of the open project",JSON.stringify(sandbox.window.LoyaProjects.current())===JSON.stringify(project)&&sandbox.window.LoyaProjects.current()!==run("projectsState.current"))
sandbox.window.LoyaProjectTerminal={openTab:(uid,options)=>{sandbox.__opened=[uid,options];return Promise.resolve("s9")}}
await run("projectsOpenTerminal(__project)")
eq("open terminal: bound to the project and its default target",sandbox.__opened,["pj_0123456789abcdef",{targetId:"t1"}])
sandbox.window.LoyaProjectTerminal=undefined
toasts.length=0
await run("projectsOpenTerminal(__project)")
check("open terminal: says so while the terminal package is missing",toasts.length===1&&toasts[0][1]==="error")
sandbox.window.Reporting={newReport:(options)=>{sandbox.__report=options;return Promise.resolve()}}
sandbox.Reporting=sandbox.window.Reporting
await run("projectsNewReport()")
eq("new report: opens the dialog with the project and its live targets",sandbox.__report,{projectId:1,targetIds:["t1"]})
bridge["projects.unlink"]=()=>[]
toasts.length=0
await run('projectsItemsRemove("target","t1")')
check("remove link: says the item itself is unchanged",toasts.some((toast)=>/not changed/.test(toast[0])))
check("errors: prefixes are stripped",run('projectsErrorText(new Error("conflict: Changed elsewhere"))')==="Changed elsewhere"&&run('projectsErrorText(null,"x")')==="x")
await settle()
console.log("projects_page: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL: async "+(error&&error.stack||error));process.exit(1)})
