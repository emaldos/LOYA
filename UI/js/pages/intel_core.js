const IntelCore=(()=>{
const PAGE_SIZE=80
const QUERY_WORDS_MAX=12
const TONES=8
const TAGS_SHOWN=3
const URL_PATTERN=/^https?:\/\/[A-Za-z0-9.-]+(?::\d{1,5})?(?:[/?#][^\s<>"'`\\]*)?$/
const ATTACK_PATTERN=/^T\d{4}(?:\.\d{3})?$/
const SHELL_LABELS={bash:"Bash",powershell:"PowerShell",cmd:"CMD",macos:"macOS",wireshark:"Wireshark",bpf:"BPF capture",tshark:"tshark",table:"Reference",steps:"Steps",checklist:"Checklists"}
const RISK_ORDER=["Critical","High","Medium","Low"]
const RESOURCE_ICONS={"Standards and Frameworks":"certificate","Learning Platforms and Labs":"graduation-cap","CTFs and Wargames":"flag","AI Security Labs and References":"brain","Vulnerability Databases and Advisories":"bug","Threat Intelligence and Reputation":"eye","Malware Analysis and Sandboxes":"flask","Reverse Engineering":"cpu","OSINT and Attack Surface":"globe","Detection Engineering":"crosshair","Offensive Knowledge Bases":"file-text","Offensive Tool Projects":"wrench","Cloud and Container Security":"cloud","DFIR and Blue Team Knowledge":"shield","Online Utilities":"hash","Bug Bounty Platforms":"target","News and Research":"rss","My sites":"star"}
const PORT_ICONS={"Remote Access and VPN":"key","Web and Proxies":"globe","Email":"mail","File Sharing and Printing":"folder","Directory and Authentication":"id-badge","Databases and Caches":"database","Network Services":"network","Containers and Orchestration":"box","Industrial and IoT":"plug","Common Malware and C2 Defaults":"bug"}
const PATH_ICONS={"Credentials and Secrets":"key","Persistence and Autostart":"pin","Logs and Forensic Artifacts":"file-text","Network and Remote Access":"network","User Data and Browsers":"user","System Binaries and Configuration":"settings","Active Directory":"users","Server Roles":"server","Services and Containers":"box","Tool Data and Loot":"wrench","Wordlists":"list","Package Sources and Keyring":"download","Privacy and Security Controls":"lock","Backup and pairing locations on host computers":"archive"}
const TOOL_ICONS={"Information Gathering":"search","Utilities":"wrench","Post Exploitation":"crown","Exploitation":"bug","Cryptography":"lock","Forensics":"scope","Reverse Engineering":"cpu","Wireless":"wifi","Mobile":"smartphone","Hardware":"plug","Web":"globe","Fuzzing":"shuffle","Social Engineering":"users","Sniffing and Spoofing":"eye","Passwords":"key","Cloud and Containers":"cloud","Vulnerability Analysis":"crosshair","Reporting":"report","Database":"database","VoIP":"phone"}
const CHIP_ICONS={"Windows 11":"monitor","Windows Server":"server","Ubuntu Server":"server","Kali Linux":"command-line","macOS":"laptop","Android":"smartphone","iOS":"smartphone",AWS:"cloud",Azure:"cloud","Google Cloud":"cloud","Microsoft Graph":"network",GCP:"cloud"}
const TABS=[
{id:"home",label:"Home",icon:"compass",hint:"Everything in the Library at a glance, with one search across every pack"},
{id:"cve",label:"CVE",icon:"shield",hint:"Look up CVEs and follow the newest ones"},
{id:"resources",label:"Resources",icon:"globe",hint:"Checked security websites by category",views:["resources"]},
{id:"os",label:"OS paths",icon:"folder",hint:"Security paths, triage commands and hardening per operating system",views:["os_paths","os_triage","os_hardening","os_artifact_map"]},
{id:"cheats",label:"Cheat sheets",icon:"command-line",hint:"Shell commands, Event IDs, capture filters and cloud commands",views:["cheatsheets","three_shell","event_ids","filters","cloud","cloud_misconfig","cloud_logs"]},
{id:"ports",label:"Ports",icon:"network",hint:"Known ports with defender notes and C2 defaults",views:["ports"]},
{id:"tools",label:"Tools index",icon:"wrench",hint:"Kali tools A to Z with a link to kali.org",views:["tools_index"]},
{id:"utilities",label:"Utilities",icon:"hash",hint:"Offline encoders, hashes, JWT, subnets, regex and more"},
{id:"ai",label:"AI security",icon:"brain",hint:"OWASP LLM Top 10, ATLAS, prompt injection and red team checklists",views:["ai_security"]},
{id:"playbooks",label:"Playbooks",icon:"checklist",hint:"Incident response playbooks in phases",views:["playbooks"]},
{id:"glossary",label:"Glossary",icon:"file-text",hint:"Security terms A to Z",views:["glossary"]}
]
function esc(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function safeUrl(value){
const text=String(value===undefined||value===null?"":value).trim()
return text.length<=2000&&URL_PATTERN.test(text)?text:""
}
function hostOf(value){
const found=/^https?:\/\/([^/?#:]+)/.exec(safeUrl(value))
return found?found[1].replace(/^www\./,""):""
}
function attackUrl(identifier){
const text=String(identifier||"").trim().toUpperCase()
return ATTACK_PATTERN.test(text)?"https://attack.mitre.org/techniques/"+text.replace(".","/")+"/":""
}
function queryWords(query){return String(query||"").toLowerCase().split(/\s+/).filter(Boolean).slice(0,QUERY_WORDS_MAX)}
function flatten(value,parts){
if(value===undefined||value===null)return
if(Array.isArray(value))value.forEach((entry)=>flatten(entry,parts))
else if(typeof value==="object")Object.keys(value).forEach((key)=>flatten(value[key],parts))
else parts.push(String(value))
}
const haystacks=new WeakMap()
function haystackOf(item){
let text=haystacks.get(item)
if(text===undefined){
const parts=[]
Object.keys(item).forEach((key)=>{if(key!=="page"&&key!=="reviewed"&&(key!=="id"||/^\d+$/.test(String(item.id))))flatten(item[key],parts)})
text=parts.join(" \n ").toLowerCase()
haystacks.set(item,text)
}
return text
}
function fieldValues(item,field){
const value=item[field]
if(Array.isArray(value))return value.map(String)
return value===undefined||value===null||value===""?[]:[String(value)]
}
function matches(item,filter,context){
const equals=filter.equals||{}
for(const field of Object.keys(equals)){
if(equals[field]&&fieldValues(item,field).indexOf(equals[field])<0)return false
}
for(const test of filter.tests||[]){if(!test(item,context||{}))return false}
const words=filter.words||[]
if(!words.length)return true
const text=haystackOf(item)
return words.every((word)=>text.indexOf(word)>=0)
}
function filterItems(items,filter,context){
const ready=Object.assign({},filter,{words:queryWords(filter.query)})
return (items||[]).filter((item)=>matches(item,ready,context))
}
function distinct(items,field){
const order=[]
const counts=new Map()
;(items||[]).forEach((item)=>fieldValues(item,field).forEach((value)=>{
if(!counts.has(value)){counts.set(value,0);order.push(value)}
counts.set(value,counts.get(value)+1)
}))
return order.map((value)=>({value,count:counts.get(value)}))
}
function letterOf(term){
const first=String(term||"").trim().charAt(0).toUpperCase()
return /[A-Z]/.test(first)?first:"#"
}
function labelOf(value){return SHELL_LABELS[value]||String(value)}
function slug(value){return String(value||"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")}
function toneOf(value){
const text=String(value===undefined||value===null?"":value)
let total=0
for(let position=0;position<text.length;position++)total=(total*31+text.charCodeAt(position))%9973
return (total%TONES)+1
}
function ico(name){return `<i class="icon intel-ico-${slug(name)}"></i>`}
function initialOf(value){
const found=/[A-Za-z0-9]/.exec(String(value||""))
return found?found[0].toUpperCase():"#"
}
function action(name,index,field,icon,label){return `<button type="button" class="intel-act" data-intel-act="${name}" data-intel-row="${index}"${field?` data-intel-field="${esc(field)}"`:""} title="${esc(label)}" aria-label="${esc(label)}"><i class="icon icon-${icon}"></i></button>`}
function wideAction(name,index,field,icon,label){return `<button type="button" class="intel-wide-act" data-intel-act="${name}" data-intel-row="${index}"${field?` data-intel-field="${esc(field)}"`:""}><i class="icon icon-${icon}"></i><span>${esc(label)}</span></button>`}
function pick(index,html,className){return `<button type="button" class="intel-pick${className?" "+className:""}" data-intel-pick="${index}" title="Show the details">${html}</button>`}
function code(text){return `<code class="intel-code">${esc(text)}</code>`}
function commandActions(index,field,context,canSave){
return `<span class="intel-acts">${action("copy",index,field,"copy","Copy")}${context.terminal?action("terminal",index,field,"send","Send to the terminal input line. It is not run for you"):""}${canSave&&context.commands?action("addcmd",index,field,"add","Add to my commands"):""}</span>`
}
function chipList(values,className,limit){
const all=values||[]
if(!all.length)return ""
const shown=limit&&all.length>limit?all.slice(0,limit):all
return `<span class="intel-chips">${shown.map((value)=>`<span class="intel-chip${className?" "+className:""}">${esc(value)}</span>`).join("")}${shown.length<all.length?`<span class="intel-chip intel-chip-more">+${all.length-shown.length}</span>`:""}</span>`
}
function attackChips(values){
return (values||[]).length?`<span class="intel-chips">${values.map((value)=>attackUrl(value)?`<button type="button" class="intel-chip intel-chip-attack" data-intel-act="open" data-intel-value="${esc(attackUrl(value))}" title="Open ${esc(value)} on attack.mitre.org">${esc(value)}</button>`:`<span class="intel-chip intel-chip-attack">${esc(value)}</span>`).join("")}</span>`:""
}
function riskBadge(risk){return risk?`<span class="intel-badge intel-risk-${slug(risk)}">${esc(risk)}</span>`:""}
function favouriteButton(item,index,context){
const favourite=context.favourites&&context.favourites.has(item.id)
const label=favourite?"Remove from favourites":"Add to favourites"
return `<button type="button" class="intel-act intel-fav${favourite?" active":""}" data-intel-act="favourite" data-intel-row="${index}" aria-pressed="${favourite?"true":"false"}" title="${label}" aria-label="${label}"><i class="icon icon-${favourite?"star-filled":"star"}"></i></button>`
}
function trio(title,item,index,columns){
return `<div class="intel-row intel-trio"><div class="intel-trio-title">${esc(title)}</div><div class="intel-trio-columns">${columns.map((column)=>`<div class="intel-trio-column intel-trio-${column[0]}"><span class="intel-trio-label">${column[1]}</span>${item[column[0]]?`<div class="intel-line">${code(item[column[0]])}${action("copy",index,column[0],"copy","Copy the "+column[1]+" version")}</div>`:'<span class="intel-dim">No direct equivalent</span>'}</div>`).join("")}</div></div>`
}
function rowResource(item,index,context){
return `<article class="intel-card intel-site intel-tone-${toneOf(item.category)}${item.own?" intel-card-own":""}" data-fx="tilt glow" data-intel-item="${index}"><div class="intel-card-head"><span class="intel-avatar" aria-hidden="true">${esc(initialOf(item.name))}</span>${pick(index,esc(item.name),"intel-card-title")}${item.pricing?`<span class="intel-badge intel-price-${slug(item.pricing)}">${esc(item.pricing)}</span>`:""}${item.own?'<span class="intel-badge intel-badge-own">Yours</span>':""}${favouriteButton(item,index,context)}</div><p class="intel-card-text intel-clamp">${esc(item.description)}</p>${chipList(item.tags,"",TAGS_SHOWN)}<div class="intel-card-foot"><span class="intel-host">${esc(hostOf(item.url))}</span>${item.own?action("editsite",index,"","edit","Edit this site")+action("deletesite",index,"","trash","Delete this site"):""}${action("copy",index,"url","copy","Copy the address")}<button type="button" class="intel-open" data-intel-act="open" data-intel-row="${index}" data-intel-field="url"><span>Open</span><i class="icon icon-link"></i></button></div></article>`
}
function rowOsPath(item,index){
return `<div class="intel-row intel-row-os-paths intel-band-${slug(item.risk)}" data-intel-item="${index}"><div class="intel-cell"><div class="intel-line">${code(item.path)}${action("copy",index,"path","copy","Copy the path")}</div></div><div class="intel-cell">${pick(index,esc(item.contents),"intel-strong")}<div class="intel-text intel-clamp">${esc(item.why)}</div></div><div class="intel-cell intel-cell-side">${riskBadge(item.risk)}${attackChips(item.attack)}</div></div>`
}
function rowOsTriage(item,index,context){
return `<div class="intel-row intel-row-command"><div class="intel-cell"><div class="intel-strong">${esc(item.task)}</div><div class="intel-dim">${esc(item.notes)}</div></div><div class="intel-cell"><div class="intel-line">${code(item.command)}${commandActions(index,"command",context,true)}</div></div></div>`
}
function rowOsHardening(item,index,context){
const done=context.checked&&context.checked.has(item.id)
return `<label class="intel-row intel-row-check${done?" done":""}"><input type="checkbox" data-intel-check="${index}"${done?" checked":""}><span>${esc(item.item)}</span></label>`
}
function rowArtifact(item,index){return trio(item.artifact,item,index,[["windows","Windows"],["macos","macOS"],["linux","Linux"]])}
function rowCheat(item,index,context){
return `<div class="intel-row intel-row-cheat"><div class="intel-cell">${code(item.command)}</div><div class="intel-cell intel-text">${esc(item.purpose)}</div><div class="intel-cell"><div class="intel-line">${code(item.example||item.command)}${commandActions(index,item.example?"example":"command",context,true)}</div></div></div>`
}
function rowThreeShell(item,index){return trio(item.task,item,index,[["bash","Bash"],["powershell","PowerShell"],["cmd","CMD"]])}
function rowEvent(item,index){
return `<div class="intel-event intel-tone-${toneOf(item.log)}"><div class="intel-event-head"><span class="intel-event-id">${esc(item.id)}</span>${action("copy",index,"id","copy","Copy the Event ID")}</div><div class="intel-text">${esc(item.meaning)}</div></div>`
}
function rowFilter(item,index,context){
return `<div class="intel-row intel-row-pair"><div class="intel-cell"><div class="intel-line">${code(item.filter)}<span class="intel-acts">${action("copy",index,"filter","copy","Copy")}${item.kind==="tshark"&&context.terminal?action("terminal",index,"filter","send","Send to the terminal input line. It is not run for you"):""}</span></div></div><div class="intel-cell intel-text">${esc(item.shows)}</div></div>`
}
function rowCloud(item,index,context){
return `<div class="intel-row intel-row-cheat"><div class="intel-cell">${code(item.command)}${chipList(item.tags)}</div><div class="intel-cell intel-text">${esc(item.purpose)}</div><div class="intel-cell"><div class="intel-line">${code(item.example||item.command)}${commandActions(index,item.example?"example":"command",context,true)}</div></div></div>`
}
function rowMisconfig(item,index,context){
return `<article class="intel-card intel-misconfig intel-band-${slug(item.risk)}"><div class="intel-card-head"><span class="intel-card-title">${esc(item.title)}</span>${riskBadge(item.risk)}</div>${attackChips(item.attack)}<div class="intel-label">Find it</div><div class="intel-line">${code(item.find)}${commandActions(index,"find",context,false)}</div><div class="intel-label">Fix it</div><div class="intel-text">${esc(item.fix)}</div></article>`
}
function rowCloudLog(item){
return `<article class="intel-card intel-cloud-log intel-tone-${toneOf(item.provider)}"><div class="intel-card-head"><span class="intel-card-title">${esc(item.log)}</span><span class="intel-chip">${esc(item.provider)}</span></div><div class="intel-label">What it records</div><div class="intel-text">${esc(item.records)}</div><div class="intel-label">Retention</div><div class="intel-text">${esc(item.retention)}</div></article>`
}
function rowPort(item,index){
return `<div class="intel-port-tile${item.c2?" intel-port-c2":""}" data-intel-item="${index}">${pick(index,`<span class="intel-port">${esc(item.port)}</span><span class="intel-port-service">${esc(item.service)}</span>`,"intel-port-pick")}<div class="intel-port-meta">${chipList((item.protocols||[]).map((value)=>String(value).toUpperCase()))}${item.c2?'<span class="intel-badge intel-risk-high" title="A default port of a known command and control framework">C2 default</span>':""}<span class="intel-spacer"></span>${action("copy",index,"port","copy","Copy the port")}</div></div>`
}
function rowTool(item,index){
return `<div class="intel-tile" data-intel-item="${index}">${pick(index,esc(item.name),"intel-tile-name")}<span class="intel-dim">${esc(item.category)}</span><span class="intel-acts">${action("copy",index,"name","copy","Copy the name")}${safeUrl(item.url)?action("open",index,"url","link","Open on kali.org"):""}</span></div>`
}
function kindBadge(item){return item.kind&&item.kind!=="table"?`<span class="intel-badge">${esc(item.kind==="steps"?"Step":"Checklist")}</span>`:""}
function rowAi(item,index){
return `<article class="intel-card intel-card-ai" data-intel-item="${index}"><div class="intel-card-head">${pick(index,esc(item.title),"intel-card-title")}${kindBadge(item)}${action("copy",index,"text","copy","Copy the text")}</div><p class="intel-card-text intel-pre intel-clamp-long">${esc(item.text)}</p>${chipList(item.ids,"intel-chip-attack")}${safeUrl(item.url)?`<div class="intel-card-foot"><span class="intel-host">${esc(hostOf(item.url))}</span><button type="button" class="intel-open" data-intel-act="open" data-intel-row="${index}" data-intel-field="url"><span>Open</span><i class="icon icon-link"></i></button></div>`:""}</article>`
}
function rowGlossary(item,index){
return `<div class="intel-row intel-row-term"><div class="intel-cell"><div class="intel-term">${esc(item.term)}</div><div class="intel-text">${esc(item.definition)}</div></div><div class="intel-cell intel-cell-side">${action("copy",index,"definition","copy","Copy the definition")}</div></div>`
}
function detailBlock(label,html){return html?`<section class="intel-detail-block"><h3 class="intel-label">${esc(label)}</h3>${html}</section>`:""}
function detailHead(kicker,icon,title,badges){return `<div class="intel-detail-kicker">${ico(icon)}<span>${esc(kicker)}</span></div><h2 class="intel-detail-title">${esc(title)}</h2>${badges?`<div class="intel-detail-badges">${badges}</div>`:""}`}
function detailActions(html){return `<div class="intel-detail-actions">${html}</div>`}
function detailResource(item,index,context){
const favourite=context.favourites&&context.favourites.has(item.id)
return `${detailHead(item.category,RESOURCE_ICONS[item.category]||"globe",item.name,(item.pricing?`<span class="intel-badge intel-price-${slug(item.pricing)}">${esc(item.pricing)}</span>`:"")+(item.own?'<span class="intel-badge intel-badge-own">Yours</span>':""))}${detailBlock("About",item.description?`<p class="intel-text">${esc(item.description)}</p>`:"")}${detailBlock("Tags",chipList(item.tags))}${detailBlock("Address",`<div class="intel-line">${code(item.url)}${action("copy",index,"url","copy","Copy the address")}</div>`)}${item.reviewed?detailBlock("Checked",`<p class="intel-dim">${esc(item.reviewed)}</p>`):""}${detailActions(wideAction("open",index,"url","link","Open in the browser")+wideAction("favourite",index,"",favourite?"star-filled":"star",favourite?"Remove from favourites":"Add to favourites")+(item.own?wideAction("editsite",index,"","edit","Edit")+wideAction("deletesite",index,"","trash","Delete"):""))}`
}
function detailOsPath(item,index){
return `${detailHead(item.os+" · "+item.category,PATH_ICONS[item.category]||"folder",item.contents,riskBadge(item.risk))}${detailBlock("Path",`<div class="intel-line">${code(item.path)}${action("copy",index,"path","copy","Copy the path")}</div>`)}${detailBlock("Why it matters",`<p class="intel-text">${esc(item.why)}</p>`)}${detailBlock("ATT&CK techniques",attackChips(item.attack))}${detailActions(wideAction("copy",index,"path","copy","Copy the path"))}`
}
function detailPort(item,index){
return `${detailHead(item.category,PORT_ICONS[item.category]||"network","Port "+item.port,chipList((item.protocols||[]).map((value)=>String(value).toUpperCase()))+(item.c2?'<span class="intel-badge intel-risk-high">C2 default</span>':""))}${detailBlock("Service",`<p class="intel-strong">${esc(item.service)}</p>`)}${detailBlock("Defender notes",`<p class="intel-text">${esc(item.notes)}</p>`)}${detailActions(wideAction("copy",index,"port","copy","Copy the port")+wideAction("copy",index,"service","copy","Copy the service"))}`
}
function detailTool(item,index){
return `${detailHead(item.category,TOOL_ICONS[item.category]||"wrench",item.name,"")}${detailBlock("Package page",safeUrl(item.url)?`<div class="intel-line">${code(item.url)}${action("copy",index,"url","copy","Copy the address")}</div>`:"")}${detailActions(wideAction("copy",index,"name","copy","Copy the name")+(safeUrl(item.url)?wideAction("open",index,"url","link","Open on kali.org"):""))}`
}
function detailAi(item,index){
return `${detailHead(item.section,"brain",item.title,kindBadge(item))}${detailBlock("Entry",`<p class="intel-text intel-pre">${esc(item.text)}</p>`)}${detailBlock("Framework ids",chipList(item.ids,"intel-chip-attack"))}${safeUrl(item.url)?detailBlock("Source",`<div class="intel-line">${code(item.url)}${action("copy",index,"url","copy","Copy the address")}</div>`):""}${detailActions(wideAction("copy",index,"text","copy","Copy the text")+(safeUrl(item.url)?wideAction("open",index,"url","link","Open the source"):""))}`
}
const PHASES=[["contain","Contain"],["investigate","Investigate"],["recover","Recover"],["report","Report"]]
function playbookSteps(playbook){return PHASES.reduce((total,phase)=>total+((playbook.phases||{})[phase[0]]||[]).length,0)}
function playbookText(playbook){
const lines=[playbook.title,playbook.summary,""]
PHASES.forEach((phase)=>{
const steps=(playbook.phases||{})[phase[0]]||[]
if(!steps.length)return
lines.push(phase[1])
steps.forEach((step,position)=>{
lines.push((position+1)+". "+step.text)
;(step.commands||[]).forEach((command)=>lines.push("   ["+labelOf(command.shell)+"] "+command.code))
})
lines.push("")
})
return lines.join("\n").trim()
}
function audienceLabel(playbook){return playbook.audience==="professional"?"Professional":"Everyday"}
function playbookTimeline(playbook){
return `<ol class="intel-timeline" aria-label="Phases">${PHASES.map((phase,position)=>{
const count=((playbook.phases||{})[phase[0]]||[]).length
return `<li class="intel-stop intel-stop-${phase[0]}"><button type="button" class="intel-stop-button" data-intel-phase="${phase[0]}"${count?"":" disabled"} title="${count?"Jump to "+phase[1]:"No steps in this phase"}"><span class="intel-stop-number">${position+1}</span><span class="intel-stop-label">${phase[1]}</span><span class="intel-stop-count">${count} ${count===1?"step":"steps"}</span></button></li>`
}).join("")}</ol>`
}
function playbookDots(playbook){
return `<span class="intel-dots" aria-hidden="true">${PHASES.map((phase)=>((playbook.phases||{})[phase[0]]||[]).slice(0,12).map(()=>`<span class="intel-dot intel-dot-${phase[0]}"></span>`).join("")).join("")}</span>`
}
function playbookHtml(playbook,context){
if(!playbook)return ""
const phases=PHASES.map((phase)=>{
const steps=(playbook.phases||{})[phase[0]]||[]
if(!steps.length)return ""
return `<section class="intel-phase intel-phase-${phase[0]}" data-intel-phase-section="${phase[0]}"><h3 class="intel-phase-title"><span class="intel-phase-dot"></span>${phase[1]}<span class="intel-count">${steps.length}</span></h3><ol class="intel-steps">${steps.map((step)=>`<li class="intel-step"><div class="intel-text">${esc(step.text)}</div>${(step.commands||[]).map((command)=>`<div class="intel-line intel-step-command"><span class="intel-chip">${esc(labelOf(command.shell))}</span>${code(command.code)}<span class="intel-acts"><button type="button" class="intel-act" data-intel-act="copy" data-intel-value="${esc(command.code)}" title="Copy" aria-label="Copy"><i class="icon icon-copy"></i></button>${context.terminal?`<button type="button" class="intel-act" data-intel-act="terminal" data-intel-value="${esc(command.code)}" title="Send to the terminal input line. It is not run for you" aria-label="Send to the terminal"><i class="icon icon-send"></i></button>`:""}</span></div>`).join("")}</li>`).join("")}</ol></section>`
}).join("")
return `<div class="intel-playbook-head"><div><h2 class="intel-playbook-title">${esc(playbook.title)}</h2><p class="intel-text">${esc(playbook.summary)}</p></div><div class="intel-playbook-meta"><span class="intel-badge">${esc(audienceLabel(playbook))}</span><button type="button" class="set-btn" data-intel-act="copyplaybook">Copy as text</button></div></div>${playbookTimeline(playbook)}${phases}`
}
function playbookListHtml(playbooks,activeId){
let html=""
;["everyday","professional"].forEach((audience)=>{
const found=(playbooks||[]).filter((playbook)=>(playbook.audience==="professional")===(audience==="professional"))
if(!found.length)return
html+=`<div class="intel-master-group" role="presentation">${audience==="professional"?"For professionals":"For everyone"}<span class="intel-count">${found.length}</span></div>`
html+=found.map((playbook)=>`<button type="button" class="intel-master-item${playbook.id===activeId?" active":""}" data-intel-playbook="${esc(playbook.id)}" role="option" aria-selected="${playbook.id===activeId?"true":"false"}"><span class="intel-strong">${esc(playbook.title)}</span><span class="intel-dim">${esc(audienceLabel(playbook))} · ${playbookSteps(playbook)} steps</span>${playbookDots(playbook)}</button>`).join("")
})
return html
}
const VIEWS={
resources:{pack:"resources",label:"Sites",noun:"site",title:"name",placeholder:"Search sites, tags and descriptions",selects:[{field:"category",label:"All shelves",as:"rail",title:"Shelves",icons:RESOURCE_ICONS,icon:"globe"},{field:"pricing",label:"Any pricing",as:"chips",title:"Pricing"},{field:"tags",label:"Any tag",sorted:true}],toggles:[{id:"favourites",label:"Favourites",test:(item,context)=>!!context.favourites&&context.favourites.has(item.id)}],group:"category",groupIcons:RESOURCE_ICONS,layout:"cards",row:rowResource,detail:detailResource},
os_paths:{pack:"os_paths",label:"Paths",noun:"path",title:"path",placeholder:"Search paths, contents and ATT&CK ids",chip:{field:"os",shared:"os",icons:CHIP_ICONS},selects:[{field:"category",label:"All categories",as:"rail",title:"Categories",icons:PATH_ICONS,icon:"folder"},{field:"risk",label:"Any risk",as:"chips",title:"Risk",risk:true,order:RISK_ORDER}],modes:[["tree","Folder tree"],["list","By category"]],group:"category",groupIcons:PATH_ICONS,layout:"os-paths",row:rowOsPath,detail:detailOsPath},
os_triage:{pack:"os_triage",label:"Triage commands",noun:"command",title:"task",placeholder:"Search triage commands",chip:{field:"os",shared:"os",icons:CHIP_ICONS},columns:["Task","Command"],layout:"command",row:rowOsTriage},
os_hardening:{pack:"os_hardening",label:"Hardening checklist",noun:"check",title:"item",placeholder:"Search hardening checks",chip:{field:"os",shared:"os",icons:CHIP_ICONS},layout:"check",row:rowOsHardening,progress:true},
os_artifact_map:{pack:"os_artifact_map",label:"Artifact map",noun:"artifact",title:"artifact",placeholder:"Search artifacts",layout:"trio",row:rowArtifact},
cheatsheets:{pack:"cheatsheets",label:"Shell commands",noun:"command",title:"command",placeholder:"Search commands, purposes and examples",chip:{field:"shell"},selects:[{field:"section",label:"All sections",as:"rail",title:"Sections",icon:"command-line",scoped:true}],group:"section",columns:["Command","What it does","Example"],layout:"cheat",row:rowCheat},
three_shell:{pack:"three_shell",label:"Three shells",noun:"task",title:"task",placeholder:"Search tasks",layout:"trio",row:rowThreeShell},
event_ids:{pack:"event_ids",label:"Event IDs",noun:"Event ID",title:"id",placeholder:"Search Windows Event IDs",selects:[{field:"log",label:"All logs",as:"chips",title:"Log"}],group:"log",layout:"events",row:rowEvent},
filters:{pack:"filters",label:"Capture filters",noun:"filter",title:"filter",placeholder:"Search Wireshark, BPF and tshark filters",chip:{field:"kind",all:true},selects:[{field:"section",label:"All sections",as:"rail",title:"Sections",icon:"filter",scoped:true}],group:"section",columns:["Filter or command","What it shows"],layout:"pair",row:rowFilter},
cloud:{pack:"cloud",label:"Cloud CLI",noun:"command",title:"command",placeholder:"Search cloud commands",chip:{field:"provider",all:true,icons:CHIP_ICONS},selects:[{field:"tags",label:"All topics",as:"rail",title:"Topics",icon:"cloud",scoped:true}],columns:["Command","What it does","Example"],layout:"cheat",row:rowCloud},
cloud_misconfig:{pack:"cloud_misconfig",label:"Cloud misconfigurations",noun:"misconfiguration",title:"title",placeholder:"Search misconfigurations",selects:[{field:"risk",label:"Any risk",as:"chips",title:"Risk",risk:true,order:RISK_ORDER}],layout:"cards-wide",row:rowMisconfig},
cloud_logs:{pack:"cloud_logs",label:"Cloud logs",noun:"log",title:"log",placeholder:"Search cloud logs",selects:[{field:"provider",label:"All providers",as:"chips",title:"Provider"}],group:"provider",layout:"cards-wide",row:rowCloudLog},
ports:{pack:"ports",label:"Ports",noun:"port",title:"service",placeholder:"Search ports, services and notes",selects:[{field:"category",label:"All families",as:"rail",title:"Service families",icons:PORT_ICONS,icon:"network"}],toggles:[{id:"c2",label:"C2 defaults",test:(item)=>!!item.c2}],group:"category",groupIcons:PORT_ICONS,layout:"ports",row:rowPort,detail:detailPort},
tools_index:{pack:"tools_index",label:"Tools",noun:"tool",title:"name",placeholder:"Search 781 Kali tools by name",chip:{field:"letter",all:true,compact:true},selects:[{field:"category",label:"All categories",as:"rail",title:"Categories",icons:TOOL_ICONS,icon:"wrench",sorted:true}],group:"letter",layout:"tiles",row:rowTool,detail:detailTool,prepare:(item)=>{item.letter=letterOf(item.name)}},
ai_security:{pack:"ai_security",label:"AI security",noun:"entry",title:"title",placeholder:"Search OWASP LLM, ATLAS ids and checklists",selects:[{field:"section",label:"All chapters",as:"rail",title:"Chapters",icon:"brain"},{field:"kind",label:"Any kind",as:"chips",title:"Kind"}],group:"section",layout:"cards",row:rowAi,detail:detailAi},
playbooks:{pack:"playbooks",label:"Playbooks",noun:"playbook",title:"title",placeholder:"Search playbooks",layout:"playbook"},
glossary:{pack:"glossary",label:"Glossary",noun:"term",title:"term",placeholder:"Search terms and definitions",selects:[{field:"letter",label:"All",as:"rail",title:"A to Z",letters:true}],group:"letter",layout:"terms",row:rowGlossary,prepare:(item)=>{item.letter=letterOf(item.term)}}
}
function groupHeading(view,value,count){
const icon=view.groupIcons?view.groupIcons[value]:""
return `<h3 class="intel-group">${icon?`<span class="intel-group-icon intel-tone-${toneOf(value)}">${ico(icon)}</span>`:""}<span class="intel-group-name">${esc(labelOf(value))}</span><span class="intel-count">${count}</span></h3>`
}
function rowsHtml(viewId,items,start,end,context){
const view=VIEWS[viewId]
const counts=new Map()
if(view.group)items.forEach((item)=>{const key=String(item[view.group]);counts.set(key,(counts.get(key)||0)+1)})
let html=""
for(let index=start;index<end&&index<items.length;index++){
const item=items[index]
if(view.group&&(index===0||String(items[index-1][view.group])!==String(item[view.group])))html+=groupHeading(view,item[view.group],counts.get(String(item[view.group])))
html+=view.row(item,index,context||{})
}
return html
}
function detailHtml(viewId,item,index,context){
const view=VIEWS[viewId]
return view&&view.detail&&item?view.detail(item,index,context||{}):""
}
function groupSort(items,field){
if(!field)return items||[]
const order=new Map()
;(items||[]).forEach((item)=>{const key=String(item[field]);if(!order.has(key))order.set(key,order.size)})
return (items||[]).map((item,position)=>({item,position})).sort((left,right)=>order.get(String(left.item[field]))-order.get(String(right.item[field]))||left.position-right.position).map((entry)=>entry.item)
}
function countLabel(shown,total,noun){
const plural=noun==="entry"?"entries":noun+"s"
return shown===total?total+" "+(total===1?noun:plural):shown+" of "+total+" "+plural
}
function commandDraft(viewId,item,field){
const command=String(item[field]||item.command||"").trim()
if(!command)return null
if(viewId==="cheatsheets")return [item.command+" ("+labelOf(item.shell)+")","Cheat sheets",item.section||labelOf(item.shell),command,"intel,"+item.shell,item.purpose||"","other","normal"]
if(viewId==="os_triage")return [item.task+" ("+item.os+")","Triage",item.os,command,"intel,triage",item.notes||"","other","normal"]
if(viewId==="cloud")return [item.provider+": "+item.command,"Cloud",item.provider,command,"intel,cloud",item.purpose||"","other","normal"]
return null
}
function siteDraft(form){
const name=String(form.name||"").replace(/\s+/g," ").trim()
const url=String(form.url||"").trim()
if(!name)return {error:"Give the site a name."}
if(!safeUrl(url))return {error:"The address must start with https:// or http:// and name a host."}
const tags=String(form.tags||"").split(",").map((tag)=>tag.replace(/\s+/g," ").trim()).filter(Boolean)
if(tags.length>10)return {error:"Use at most 10 tags."}
const site={name:name.slice(0,120),url,category:String(form.category||"").replace(/\s+/g," ").trim().slice(0,60),tags:tags.map((tag)=>tag.slice(0,40)),description:String(form.description||"").replace(/\s+/g," ").trim().slice(0,500)}
if(form.id)site.id=String(form.id)
return {site}
}
function ownSiteItem(site){return {id:site.id,name:site.name,category:"My sites",tags:(site.tags||[]).concat(site.category?[site.category]:[]),ownCategory:site.category||"",ownTags:site.tags||[],pricing:"",description:site.description||"",url:site.url,own:true}}
return {PAGE_SIZE,TABS,VIEWS,PHASES,SHELL_LABELS,RISK_ORDER,CHIP_ICONS,esc,safeUrl,hostOf,attackUrl,queryWords,filterItems,distinct,letterOf,labelOf,slug,toneOf,ico,initialOf,rowsHtml,detailHtml,groupSort,countLabel,commandDraft,siteDraft,ownSiteItem,playbookHtml,playbookListHtml,playbookText,playbookSteps}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=IntelCore
