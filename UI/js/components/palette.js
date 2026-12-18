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
{id:"nav-cve",label:"Go to Library (CVE)",keywords:"library codex intel cve vulnerability vulnerabilities nvd kev epss news",run:()=>{goToPage("cve");if(typeof intelOpen==="function")intelOpen("cve")}},{id:"nav-intel-resources",label:"Library: Resources",keywords:"library codex intel resources websites sites links",run:()=>{goToPage("cve");if(typeof intelOpen==="function")intelOpen("resources")}},{id:"nav-intel-os",label:"Library: OS paths",keywords:"library codex intel os paths locations windows linux macos android ios",run:()=>{goToPage("cve");if(typeof intelOpen==="function")intelOpen("os")}},{id:"nav-intel-cheats",label:"Library: Cheat sheets",keywords:"library codex intel cheat sheet commands bash powershell cmd",run:()=>{goToPage("cve");if(typeof intelOpen==="function")intelOpen("cheats")}},{id:"nav-intel-utilities",label:"Library: Utilities",keywords:"library codex intel utilities encode decode hash jwt subnet regex",run:()=>{goToPage("cve");if(typeof intelOpen==="function")intelOpen("utilities")}},
{id:"nav-targets",label:"Go to Targets",keywords:"profiles workspace",run:()=>goToPage("targets")},
{id:"targets-new-profile",label:"Targets: New profile",keywords:"add target create profile",run:()=>goToPage("targets").then(()=>{if(typeof profilesOpenCreate==="function")profilesOpenCreate()})},
{id:"targets-elements",label:"Targets: Elements",keywords:"placeholders keys parameters set elements",run:()=>goToPage("targets").then(()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("elements")})},
{id:"targets-loot",label:"Targets: Workspace loot",keywords:"credentials passwords hashes secrets data",run:()=>goToPage("targets").then(()=>{if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")})},
{id:"nav-physical-map",label:"Go to Physical Map",keywords:"floor plan building map pins cameras devices 3d walk site",run:()=>{if(typeof PhysicalView!=="undefined")PhysicalView.open()}},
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
{id:"appearance-presets",label:"Appearance: Pick a look",keywords:"preset presets look theme style accent midnight daylight royal kali calm",run:()=>{if(typeof openSettingsTab==="function")openSettingsTab("appearance",{focus:"#setPresetGrid"})}},
{id:"appearance-background",label:"Appearance: Change background",keywords:"background aurora constellation grid matrix noise calm wallpaper intensity speed",run:()=>{if(typeof openSettingsTab==="function")openSettingsTab("appearance",{focus:"#setBackgroundGrid"})}},
]
function paletteMatchActions(query){
const q=(query||"").trim().toLowerCase()
if(!q)return []
return paletteAllActions().filter((a)=>(a.label+" "+(a.keywords||"")).toLowerCase().includes(q))
}
const PALETTE_KINDS={note:{icon:"icon-edit",label:"Note",group:"Notes"},command:{icon:"icon-command-line",label:"Command",group:"Commands"},target:{icon:"icon-target",label:"Profile",group:"Profiles"},record:{icon:"icon-list",label:"Record",group:"Records"},project:{icon:"icon-briefcase",label:"Project",group:"Projects"},report:{icon:"icon-report",label:"Report",group:"Reports"},finding:{icon:"icon-flow-finding",label:"Finding",group:"Findings"},chain:{icon:"icon-chain",label:"Chain",group:"Chains"},tool:{icon:"icon-wrench",label:"Tool",group:"Tools"},loot:{icon:"icon-key",label:"Loot",group:"Loot"}}
const PALETTE_ROW_LIMIT=50
const PALETTE_RECENT_LIMIT=6
const PALETTE_RECENT_KEY="loya.palette.recent"
const PALETTE_QUICK_ACTIONS=["new-note","open-terminal","open-ai","appearance-presets","appearance-background","toggle-theme"]
const PALETTE_ACTION_KEYS={"new-note":"Alt+N","targets-new-profile":"Alt+T"}
const PALETTE_ACTION_ICONS=[["new-","icon-add"],["nav-settings","icon-settings"],["nav-archive","icon-archive"],["nav-dashboard","icon-home"],["nav-","icon-arrow-right"],["term","icon-command-line"],["open-terminal","icon-command-line"],["open-ai","icon-brain"],["toggle-theme","icon-color"],["appearance-","icon-color"],["report","icon-report"],["targets","icon-target"],["tool-launch-","icon-play"],["tools","icon-wrench"],["projects","icon-briefcase"]]
const PALETTE_FOOTER_HINTS=[["Up","Down","Move"],["Enter","Open"],["#","Tags"],["Esc","Close"]]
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
paletteRecentRemember(item)
paletteClose()
if(item.__action){item.run();return}
const open=PALETTE_OPENERS[item.kind]
if(open)Promise.resolve(open(item)).catch(()=>{})
}
function paletteMergeResults(actions,rows){
const launched=new Set(actions.map((action)=>String(action.id||"")).filter((id)=>id.indexOf("tool-launch-")===0).map((id)=>id.slice(12)))
return actions.concat((rows||[]).filter((row)=>!(row&&row.kind==="tool"&&launched.has(String(row.id)))))
}
function paletteActionIcon(action){
const id=String((action&&action.id)||"")
const found=PALETTE_ACTION_ICONS.find((pair)=>id.indexOf(pair[0])===0)
return found?found[1]:"icon-star-filled"
}
function paletteActionKeys(action){
const id=String((action&&action.id)||"")
return String((action&&action.keys)||PALETTE_ACTION_KEYS[id]||"")
}
function paletteAllActions(){
const toolActions=typeof toolsPaletteActions==="function"?toolsPaletteActions():[]
return PALETTE_ACTIONS.concat(Array.isArray(toolActions)?toolActions:[])
}
function paletteGroupKey(item){
if(item&&item.__group)return item.__group
if(item&&item.__action)return "action"
return item&&PALETTE_KINDS[item.kind]?item.kind:"other"
}
function paletteGroupLabel(key){
if(key==="recent")return "Recent"
if(key==="action")return "Actions"
return (PALETTE_KINDS[key]&&PALETTE_KINDS[key].group)||"Other"
}
function paletteGroupItems(items,limit){
const order=[],groups={}
;(items||[]).forEach((item)=>{
if(!item)return
const key=paletteGroupKey(item)
if(!groups[key]){groups[key]=[];order.push(key)}
groups[key].push(item)
})
return order.reduce((all,key)=>all.concat(groups[key]),[]).slice(0,limit||PALETTE_ROW_LIMIT)
}
function paletteMarkHtml(text,query){
const value=String(text===undefined||text===null?"":text),needle=String(query||"").trim().toLowerCase()
const at=needle?value.toLowerCase().indexOf(needle):-1
if(at<0)return paletteEscapeHtml(value)
return paletteEscapeHtml(value.slice(0,at))+'<mark class="palette-hit">'+paletteEscapeHtml(value.slice(at,at+needle.length))+"</mark>"+paletteEscapeHtml(value.slice(at+needle.length))
}
function paletteKeysHtml(keys){
return String(keys||"").split("+").filter(Boolean).map((key)=>"<kbd>"+paletteEscapeHtml(key)+"</kbd>").join("")
}
let paletteRecent=null
function paletteRecentKey(entry){
return entry.action?"action|"+entry.action:[entry.kind,entry.id,entry.section||""].join("|")
}
function paletteRecentValid(entry){
return !!entry&&typeof entry==="object"&&(typeof entry.action==="string"&&!!entry.action||typeof entry.kind==="string"&&Object.prototype.hasOwnProperty.call(PALETTE_KINDS,entry.kind)&&entry.id!==undefined&&entry.id!==null)
}
function paletteRecentLoad(){
if(paletteRecent&&typeof LoyaPrefs==="undefined")return paletteRecent
paletteRecent=[]
try{
const saved=typeof LoyaPrefs!=="undefined"?LoyaPrefs.get(PALETTE_RECENT_KEY,[]):JSON.parse(localStorage.getItem(PALETTE_RECENT_KEY)||"[]")
if(Array.isArray(saved))paletteRecent=saved.filter(paletteRecentValid).slice(0,PALETTE_RECENT_LIMIT)
}catch(_){paletteRecent=[]}
return paletteRecent
}
function paletteRecentEntry(item){
if(item.__action)return {action:String(item.id||""),title:String(item.label||"")}
const entry={kind:item.kind,id:item.id,title:String(item.title||""),preview:String(item.preview||"")}
;["src","section","report_id"].forEach((name)=>{if(item[name]!==undefined&&item[name]!==null)entry[name]=item[name]})
return entry
}
function paletteRecentRemember(item){
const entry=paletteRecentEntry(item)
if(!paletteRecentValid(entry))return paletteRecentLoad()
const key=paletteRecentKey(entry)
paletteRecent=[entry].concat(paletteRecentLoad().filter((other)=>paletteRecentKey(other)!==key)).slice(0,PALETTE_RECENT_LIMIT)
if(typeof LoyaPrefs!=="undefined")LoyaPrefs.set(PALETTE_RECENT_KEY,paletteRecent)
else try{localStorage.setItem(PALETTE_RECENT_KEY,JSON.stringify(paletteRecent))}catch(_){}
return paletteRecent
}
function paletteRecentItems(){
const actions=paletteAllActions()
return paletteRecentLoad().map((entry)=>{
if(!entry.action)return {...entry,__group:"recent"}
const action=actions.find((other)=>other.id===entry.action)
return action?{...action,__action:true,__group:"recent"}:null
}).filter(Boolean)
}
function paletteHomeItems(){
const recent=paletteRecentItems()
const taken=new Set(recent.filter((item)=>item.__action).map((item)=>item.id))
const quick=PALETTE_QUICK_ACTIONS.map((id)=>PALETTE_ACTIONS.find((action)=>action.id===id)).filter((action)=>action&&!taken.has(action.id)).map((action)=>({...action,__action:true}))
return paletteGroupItems(recent.concat(quick))
}
function paletteRowHtml(item,query){
const action=!!item.__action
const icon=action?paletteActionIcon(item):paletteKindIcon(item.kind)
const kindLabel=action?"Action":paletteKindLabel(item.kind)
const title=action?item.label:item.title
const preview=action?"":(item.preview||"")
const keys=action?paletteActionKeys(item):""
return `<span class="palette-item-icon"><i class="icon ${icon}" aria-hidden="true"></i></span><div class="palette-item-body"><div class="palette-item-title">${paletteMarkHtml(title,query)}</div>${preview?`<div class="palette-item-preview">${paletteMarkHtml(preview,query)}</div>`:""}</div>${keys?`<span class="palette-item-keys">${paletteKeysHtml(keys)}</span>`:""}<span class="palette-item-kind">${paletteEscapeHtml(kindLabel)}</span>`
}
function paletteShowCount(){
const count=document.getElementById("paletteCount")
if(!count)return
const total=paletteState.items.length
count.textContent=paletteState.lastQuery&&total?total+(total===1?" result":" results")+(total>=PALETTE_ROW_LIMIT?" (first "+PALETTE_ROW_LIMIT+")":""):""
}
function paletteRenderRows(wrap){
let group=""
paletteState.items.forEach((item,i)=>{
const key=paletteGroupKey(item)
if(key!==group){
group=key
const title=document.createElement("div")
title.className="palette-section-title"
title.textContent=paletteGroupLabel(key)
wrap.appendChild(title)
}
const row=document.createElement("button")
row.type="button"
row.className="palette-item"+(i===paletteState.selected?" active":"")
row.setAttribute("data-kind",item.__action?"action":String(item.kind||"other"))
row.innerHTML=paletteRowHtml(item,paletteState.lastQuery)
row.addEventListener("click",()=>paletteOpenResult(item))
row.addEventListener("mousemove",()=>{if(paletteState.selected!==i){paletteState.selected=i;paletteHighlightSelected(true)}})
wrap.appendChild(row)
})
}
function paletteRenderResults(){
const wrap=document.getElementById("paletteResults")
wrap.innerHTML=""
paletteShowCount()
if(!paletteState.items.length){
const q=document.getElementById("paletteInput").value.trim()
wrap.innerHTML=`<div class="palette-empty">${q?"No matches":PALETTE_EMPTY_TEXT}</div>`
return
}
paletteRenderRows(wrap)
paletteHighlightSelected()
}
function paletteHighlightSelected(still){
const wrap=document.getElementById("paletteResults")
const rows=Array.from(wrap.querySelectorAll(".palette-item"))
rows.forEach((el,i)=>el.classList.toggle("active",i===paletteState.selected))
const active=rows[paletteState.selected]
if(active&&!still)active.scrollIntoView({block:"nearest"})
}
function paletteRenderRecent(){
const wrap=document.getElementById("paletteResults")
paletteState.lastQuery=""
paletteState.items=paletteHomeItems()
paletteState.selected=0
wrap.innerHTML=""
paletteShowCount()
if(paletteState.items.length){paletteRenderRows(wrap);paletteHighlightSelected(true)}
else wrap.innerHTML='<div class="palette-empty">'+PALETTE_EMPTY_TEXT+'</div>'
bridgeCall("search.recent_queries").then((recent)=>{
if(!paletteState.open||document.getElementById("paletteInput").value.trim()||!Array.isArray(recent)||!recent.length)return
const title=document.createElement("div")
title.className="palette-section-title"
title.textContent="Recent Searches"
wrap.appendChild(title)
recent.forEach((q)=>{
const btn=document.createElement("button")
btn.type="button"
btn.className="palette-recent-item"
btn.innerHTML=`<i class="icon icon-clock" aria-hidden="true"></i><span>${paletteEscapeHtml(q)}</span>`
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
paletteRenderRecent()
return
}
if(typeof LoyaTags!=="undefined"&&typeof LoyaTags.paletteQuery==="function"&&LoyaTags.paletteQuery(q)!==null){
LoyaTags.paletteActions(q).then((actions)=>{
if(paletteState.lastQuery!==q)return
paletteState.items=paletteGroupItems(actions||[])
paletteState.selected=0
paletteRenderResults()
}).catch(()=>{paletteState.items=[];paletteRenderResults()})
return
}
const actionMatches=paletteMatchActions(q).map((a)=>({...a,__action:true}))
bridgeCall("search.global_search",[q]).then((rows)=>{
if(paletteState.lastQuery!==q)return
paletteState.items=paletteGroupItems(paletteMergeResults(actionMatches,rows))
paletteState.selected=0
paletteRenderResults()
}).catch(()=>{
paletteState.items=paletteGroupItems(actionMatches)
paletteState.selected=0
paletteRenderResults()
})
}
function paletteOnInput(){
const val=document.getElementById("paletteInput").value
clearTimeout(paletteState.debounceTimer)
if(!val.trim()){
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
paletteRenderFooter()
paletteRenderRecent()
setTimeout(()=>input.focus(),0)
}
function paletteRenderFooter(){
const hints=document.getElementById("paletteHints")
if(!hints||hints.childElementCount)return
hints.innerHTML=PALETTE_FOOTER_HINTS.map((hint)=>`<span class="palette-hint">${hint.slice(0,-1).map((key)=>"<kbd>"+paletteEscapeHtml(key)+"</kbd>").join("")}<span>${paletteEscapeHtml(hint[hint.length-1])}</span></span>`).join("")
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
