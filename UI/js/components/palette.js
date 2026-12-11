let paletteState={open:false,items:[],selected:0,debounceTimer:null,lastQuery:""}
// Escapes quotes too: the result is also placed inside HTML attributes (title, data-*, value). The old textContent/innerHTML
// trick left " unescaped, so a saved name like  " onmouseover="...  injected a handler with full bridge access.
function paletteEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
const PALETTE_ACTIONS=[
{id:"nav-dashboard",label:"Go to Dashboard",run:()=>goToPage("dashboard")},
{id:"nav-notes",label:"Go to Notes",run:()=>goToPage("notes")},
{id:"nav-reporting",label:"Go to Reporting",keywords:"reports pentest findings export pdf word",run:()=>goToPage("reporting")},
{id:"new-report",label:"New Report",keywords:"reporting pentest template",run:()=>goToPage("reporting").then(()=>window.Reporting&&Reporting.newReport())},
{id:"report-autogen",label:"Reporting: Auto-generate Report from Sessions",keywords:"terminal recording evidence draft",run:()=>goToPage("reporting").then(()=>window.ReportEvidence&&ReportEvidence.openAutogen())},
{id:"report-evidence",label:"Reporting: Open Evidence",keywords:"saved results recordings screenshots",run:()=>window.ReportEvidence&&ReportEvidence.openManager()},
{id:"report-library",label:"Reporting: Findings Library",keywords:"reusable findings",run:()=>goToPage("reporting").then(()=>window.ReportFindings&&ReportFindings.openLibrary())},
{id:"report-timeline",label:"Reporting: Open Timeline",keywords:"schedule milestones deadline reminder",run:()=>goToPage("reporting").then(()=>window.Reporting&&Reporting.current()?Reporting.openEntry("timeline"):showToast("Open a report first"))},
{id:"report-add-section",label:"Reporting: Add Section...",keywords:"executive summary scope methodology risk matrix attack narrative",run:()=>goToPage("reporting").then(()=>window.Reporting&&Reporting.current()?Reporting.addSection():showToast("Open a report first"))},
{id:"report-undo",label:"Reporting: Undo",run:()=>window.Reporting&&Reporting.undo()},
{id:"report-redo",label:"Reporting: Redo",run:()=>window.Reporting&&Reporting.redo()},
{id:"nav-chains",label:"Go to Chains",keywords:"action chains playbooks caller run sequence",run:()=>goToPage("chains")},
{id:"new-chain",label:"New chain",keywords:"chains playbook caller diagram demo template action chain step list",run:()=>goToPage("chains").then(()=>chainsNewChooser())},
{id:"nav-cve",label:"Go to CVE Intel",keywords:"cve vulnerability vulnerabilities nvd kev epss news",run:()=>goToPage("cve")},
{id:"nav-targets",label:"Go to Targets",keywords:"profiles workspace",run:()=>goToPage("targets")},
{id:"targets-new-profile",label:"Targets: New profile",keywords:"add target create profile",run:()=>goToPage("targets").then(()=>{if(typeof profilesOpenCreate==="function")profilesOpenCreate()})},
{id:"targets-elements",label:"Targets: Elements",keywords:"placeholders keys parameters set elements",run:()=>goToPage("targets").then(()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("elements")})},
{id:"targets-loot",label:"Targets: Workspace loot",keywords:"credentials passwords hashes secrets data",run:()=>goToPage("targets").then(()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")})},
{id:"targets-import-profiles",label:"Targets: Import profiles",keywords:"profiles file json",run:()=>goToPage("targets").then(()=>{if(typeof profilesOpenImport==="function")profilesOpenImport(null)})},
{id:"nav-tools",label:"Go to Tools",keywords:"kali launch hot key alias wsl",run:()=>goToPage("tools")},
{id:"tools-detect",label:"Tools: Detect installed tools",keywords:"kali scan installed wsl",run:()=>goToPage("tools").then(()=>{if(typeof toolsOpenDetect==="function")toolsOpenDetect()})},
{id:"tools-add",label:"Tools: Add a tool",keywords:"kali new tool launcher",run:()=>goToPage("tools").then(()=>{if(typeof toolsOpenEditor==="function")toolsOpenEditor(null)})},
{id:"nav-projects",label:"Go to Projects",keywords:"client engagement project targets reports",run:()=>goToPage("projects")},
{id:"projects-new",label:"Projects: New project",keywords:"client engagement create add",run:()=>goToPage("projects").then(()=>{if(typeof projectsDetailsOpenCard==="function")projectsDetailsOpenCard(null)})},
{id:"terminal-bind-project",label:"Terminal: Bind this tab to a project",keywords:"project client target bind tab",run:()=>{if(window.LoyaProjectTerminal&&typeof LoyaProjectTerminal.bindActive==="function")LoyaProjectTerminal.bindActive();else showToast("Project binding is not available yet","error")}},
{id:"nav-commands",label:"Go to Commands",run:()=>goToPage("commands")},
{id:"nav-snippets",label:"Commands: Fill for live target",keywords:"quick run snippets cheat sheet favourites favorites",run:()=>goToPage("snippets")},
{id:"nav-settings",label:"Go to Settings",run:()=>goToPage("settings")},
{id:"nav-archive",label:"Go to Archive",keywords:"archived old unarchive restore hidden",run:()=>goToPage("archive")},
{id:"new-note",label:"New Note",run:()=>goToPage("notes").then(()=>notesOpenNewNote())},
{id:"toggle-theme",label:"Toggle Theme",run:()=>window.__toggleTheme&&window.__toggleTheme()},
{id:"open-terminal",label:"Open Terminal",run:()=>termTogglePanel()},
{id:"open-ai",label:"Open AI Assistant",run:()=>aiTogglePanel()},
{id:"term-new-session",label:"Terminal: New Session",run:()=>termPaletteAction(()=>termNewTab())},
{id:"term-reopen-closed",label:"Terminal: Reopen Closed Session",run:()=>termPaletteAction(()=>termReopenClosed())},
{id:"term-sessions",label:"Terminal: Saved Sessions",run:()=>termPaletteAction(()=>{if(!termState.sessionsOpen)termToggleSessionsDrawer()})},
{id:"term-jobs",label:"Terminal: Show Jobs",run:()=>termPaletteAction(()=>{if(!termState.jobsOpen)termToggleJobsDrawer()})},
{id:"term-search",label:"Terminal: Search Output",run:()=>termPaletteAction(termOpenSearch)},
{id:"term-iocs",label:"Terminal: Extract Indicators",run:()=>termPaletteAction(termOpenIocModal)},
{id:"term-rerun-last",label:"Terminal: Run Last Command Again",run:()=>termPaletteAction(termRunLastCommand)},
{id:"term-kill-jobs",label:"Terminal: Interrupt All Running Jobs",run:()=>termPaletteAction(termKillAllJobs)},
{id:"term-clear",label:"Terminal: Clear Output",run:()=>termPaletteAction(termClearOutput)},
]
function paletteMatchActions(query){
const q=(query||"").trim().toLowerCase()
if(!q)return []
const toolActions=typeof toolsPaletteActions==="function"?toolsPaletteActions():[]
return PALETTE_ACTIONS.concat(Array.isArray(toolActions)?toolActions:[]).filter((a)=>(a.label+" "+(a.keywords||"")).toLowerCase().includes(q))
}
const PALETTE_KINDS={note:{icon:"icon-edit",label:"Note"},command:{icon:"icon-command-line",label:"Command"},target:{icon:"icon-target",label:"Profile"},record:{icon:"icon-list",label:"Record"},project:{icon:"icon-briefcase",label:"Project"},report:{icon:"icon-report",label:"Report"},finding:{icon:"icon-flow-finding",label:"Finding"},chain:{icon:"icon-chain",label:"Chain"},tool:{icon:"icon-wrench",label:"Tool"},loot:{icon:"icon-key",label:"Loot"}}
const PALETTE_EMPTY_TEXT="Type to search notes, commands, profiles, projects, reports, chains, tools and actions. Type # and a tag to see everything with that tag"
function paletteKindIcon(kind){return (PALETTE_KINDS[kind]&&PALETTE_KINDS[kind].icon)||"icon-star"}
function paletteKindLabel(kind){return (PALETTE_KINDS[kind]&&PALETTE_KINDS[kind].label)||"Action"}
function paletteOpenFinding(item){
if(!window.Reporting||typeof Reporting.open!=="function")return Promise.resolve(goToPage("reporting"))
return Promise.resolve(Reporting.open(item.report_id)).then(()=>{
const report=typeof Reporting.current==="function"?Reporting.current():null
const section=report&&Array.isArray(report.sections)?report.sections.find((entry)=>entry.kind==="findings"):null
if(!section||typeof Reporting.openEntry!=="function")return null
return Promise.resolve(Reporting.openEntry("sec:"+section.id)).then(()=>{if(typeof rpgS!=="undefined"&&rpgS.findings&&typeof rpgS.findings.openFinding==="function")rpgS.findings.openFinding(item.id)})
})
}
function paletteOpenLoot(item){
return Promise.resolve(goToPage("targets")).then(()=>{
if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")
return typeof tgtLootRefresh==="function"?tgtLootRefresh():null
}).then(()=>{if(typeof tgtLootShowItem==="function")tgtLootShowItem(item.id)})
}
function paletteOpenTool(item){
return Promise.resolve(goToPage("tools")).then(()=>{
const search=document.getElementById("toolsSearch")
if(!search)return
search.value=String(item.title||"")
search.dispatchEvent(new Event("input"))
})
}
const PALETTE_OPENERS={
note:(item)=>goToPage("notes").then(()=>{if(typeof notesOpen==="function")notesOpen(item.id)}),
command:(item)=>goToPage("commands").then(()=>{if(typeof cmdsOpenCommand==="function")return cmdsOpenCommand(item.id,item.src)}),
target:(item)=>goToPage("targets").then(()=>{if(typeof tgtRevealTarget==="function")return tgtRevealTarget(item.id).catch(()=>{})}),
record:(item)=>goToPage("targets").then(()=>{if(typeof profilesOpenFormFor==="function")return profilesOpenFormFor(String(item.id),{section:item.section})}),
project:(item)=>goToPage("projects").then(()=>{if(typeof projectsSelect==="function")return projectsSelect(item.id,"overview")}),
report:(item)=>window.Reporting&&typeof Reporting.open==="function"?Reporting.open(item.id):goToPage("reporting"),
finding:paletteOpenFinding,
chain:(item)=>typeof loyaOpenChain==="function"?loyaOpenChain(item.id):goToPage("chains"),
tool:paletteOpenTool,
loot:paletteOpenLoot
}
function paletteOpenResult(item){
const q=document.getElementById("paletteInput").value.trim()
if(q&&!item.__action)bridgeCall("search.record_recent_query",[q]).catch(()=>{})
paletteClose()
if(item.__action){item.run();return}
const open=PALETTE_OPENERS[item.kind]
if(open)Promise.resolve(open(item)).catch(()=>{})
}
function paletteMergeResults(actions,rows){
const launched=new Set(actions.map((action)=>String(action.id||"")).filter((id)=>id.indexOf("tool-launch-")===0).map((id)=>id.slice(12)))
return actions.concat((rows||[]).filter((row)=>!(row&&row.kind==="tool"&&launched.has(String(row.id)))))
}
function paletteRenderResults(){
const wrap=document.getElementById("paletteResults")
wrap.innerHTML=""
if(!paletteState.items.length){
const q=document.getElementById("paletteInput").value.trim()
wrap.innerHTML=`<div class="palette-empty">${q?"No matches":PALETTE_EMPTY_TEXT}</div>`
return
}
paletteState.items.forEach((item,i)=>{
const row=document.createElement("button")
row.type="button"
row.className="palette-item"+(i===paletteState.selected?" active":"")
const icon=item.__action?"icon-star-filled":paletteKindIcon(item.kind)
const kindLabel=item.__action?"Action":paletteKindLabel(item.kind)
const title=item.__action?item.label:item.title
const preview=item.__action?"":(item.preview||"")
row.innerHTML=`<i class="icon ${icon}"></i><div class="palette-item-body"><div class="palette-item-title">${paletteEscapeHtml(title)}</div>${preview?`<div class="palette-item-preview">${paletteEscapeHtml(preview)}</div>`:""}</div><span class="palette-item-kind">${paletteEscapeHtml(kindLabel)}</span>`
row.addEventListener("click",()=>paletteOpenResult(item))
row.addEventListener("mouseenter",()=>{paletteState.selected=i;paletteHighlightSelected()})
wrap.appendChild(row)
})
paletteHighlightSelected()
}
function paletteHighlightSelected(){
const wrap=document.getElementById("paletteResults")
Array.from(wrap.children).forEach((el,i)=>el.classList.toggle("active",i===paletteState.selected))
const active=wrap.children[paletteState.selected]
if(active)active.scrollIntoView({block:"nearest"})
}
function paletteRenderRecent(){
bridgeCall("search.recent_queries").then((recent)=>{
const wrap=document.getElementById("paletteResults")
if(!recent.length){
wrap.innerHTML='<div class="palette-empty">'+PALETTE_EMPTY_TEXT+'</div>'
return
}
wrap.innerHTML='<div class="palette-section-title">Recent Searches</div>'
recent.forEach((q)=>{
const btn=document.createElement("button")
btn.type="button"
btn.className="palette-recent-item"
btn.innerHTML=`<i class="icon icon-list"></i><span>${paletteEscapeHtml(q)}</span>`
btn.addEventListener("click",()=>{
document.getElementById("paletteInput").value=q
paletteRunQuery(q)
})
wrap.appendChild(btn)
})
}).catch(()=>{})
}
function paletteRunQuery(query){
const q=(query||"").trim()
paletteState.lastQuery=q
if(!q){
paletteState.items=paletteMatchActions("")
paletteRenderRecent()
return
}
if(typeof LoyaTags!=="undefined"&&typeof LoyaTags.paletteQuery==="function"&&LoyaTags.paletteQuery(q)!==null){
LoyaTags.paletteActions(q).then((actions)=>{
if(paletteState.lastQuery!==q)return
paletteState.items=actions||[]
paletteState.selected=0
paletteRenderResults()
}).catch(()=>{paletteState.items=[];paletteRenderResults()})
return
}
const actionMatches=paletteMatchActions(q).map((a)=>({...a,__action:true}))
bridgeCall("search.global_search",[q]).then((rows)=>{
if(paletteState.lastQuery!==q)return
paletteState.items=paletteMergeResults(actionMatches,rows)
paletteState.selected=0
paletteRenderResults()
}).catch(()=>{
paletteState.items=actionMatches
paletteState.selected=0
paletteRenderResults()
})
}
function paletteOnInput(){
const val=document.getElementById("paletteInput").value
clearTimeout(paletteState.debounceTimer)
if(!val.trim()){
paletteState.items=[]
paletteRenderRecent()
return
}
paletteState.debounceTimer=setTimeout(()=>paletteRunQuery(val),150)
}
function paletteOpen(){
if(paletteState.open)return
paletteState.open=true
const input=document.getElementById("paletteInput")
input.value=""
paletteState.items=[]
paletteState.selected=0
document.getElementById("paletteOverlay").classList.remove("hidden")
paletteRenderRecent()
setTimeout(()=>input.focus(),0)
}
function paletteClose(){
if(!paletteState.open)return
paletteState.open=false
document.getElementById("paletteOverlay").classList.add("hidden")
}
function paletteToggle(){
if(paletteState.open)paletteClose()
else paletteOpen()
}
function paletteMoveSelection(dir){
if(!paletteState.items.length)return
paletteState.selected=(paletteState.selected+dir+paletteState.items.length)%paletteState.items.length
paletteHighlightSelected()
}
function paletteConfirmSelection(){
if(paletteState.items.length)paletteOpenResult(paletteState.items[paletteState.selected])
}
function initPalette(){
document.getElementById("paletteInput").addEventListener("input",paletteOnInput)
document.getElementById("paletteInput").addEventListener("keydown",(e)=>{
if(e.key==="ArrowDown"){e.preventDefault();paletteMoveSelection(1)}
else if(e.key==="ArrowUp"){e.preventDefault();paletteMoveSelection(-1)}
else if(e.key==="Enter"){e.preventDefault();paletteConfirmSelection()}
else if(e.key==="Escape"){e.preventDefault();paletteClose()}
})
document.getElementById("paletteOverlay").addEventListener("mousedown",(e)=>{
if(e.target.id==="paletteOverlay")paletteClose()
})
document.addEventListener("keydown",(e)=>{
const mod=e.ctrlKey||e.metaKey
if(mod&&(e.key==="k"||e.key==="K")){e.preventDefault();paletteToggle()}
})
}
