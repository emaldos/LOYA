const IntelCore=(()=>{
const PAGE_SIZE=80
const QUERY_WORDS_MAX=12
const URL_PATTERN=/^https?:\/\/[A-Za-z0-9.-]+(?::\d{1,5})?(?:[/?#][^\s<>"'`\\]*)?$/
const ATTACK_PATTERN=/^T\d{4}(?:\.\d{3})?$/
const SHELL_LABELS={bash:"Bash",powershell:"PowerShell",cmd:"CMD",macos:"macOS",wireshark:"Wireshark",bpf:"BPF capture",tshark:"tshark"}
const TABS=[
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
Object.keys(item).forEach((key)=>{if(key!=="page"&&key!=="reviewed"&&key!=="id")flatten(item[key],parts)})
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
function action(name,index,field,icon,label){return `<button type="button" class="intel-act" data-intel-act="${name}" data-intel-row="${index}"${field?` data-intel-field="${esc(field)}"`:""} title="${esc(label)}" aria-label="${esc(label)}"><i class="icon icon-${icon}"></i></button>`}
function code(text){return `<code class="intel-code">${esc(text)}</code>`}
function commandActions(index,field,context,canSave){
return `<span class="intel-acts">${action("copy",index,field,"copy","Copy")}${context.terminal?action("terminal",index,field,"send","Send to the terminal input line. It is not run for you"):""}${canSave&&context.commands?action("addcmd",index,field,"add","Add to my commands"):""}</span>`
}
function chipList(values,className){return (values||[]).length?`<span class="intel-chips">${values.map((value)=>`<span class="intel-chip${className?" "+className:""}">${esc(value)}</span>`).join("")}</span>`:""}
function attackChips(values){
return (values||[]).length?`<span class="intel-chips">${values.map((value)=>attackUrl(value)?`<button type="button" class="intel-chip intel-chip-attack" data-intel-act="open" data-intel-value="${esc(attackUrl(value))}" title="Open ${esc(value)} on attack.mitre.org">${esc(value)}</button>`:`<span class="intel-chip intel-chip-attack">${esc(value)}</span>`).join("")}</span>`:""
}
function riskBadge(risk){return risk?`<span class="intel-badge intel-risk-${slug(risk)}">${esc(risk)}</span>`:""}
function rowResource(item,index,context){
const favourite=context.favourites&&context.favourites.has(item.id)
return `<article class="intel-card${item.own?" intel-card-own":""}" data-fx="tilt glow"><div class="intel-card-head"><span class="intel-card-title">${esc(item.name)}</span>${item.pricing?`<span class="intel-badge intel-price-${slug(item.pricing)}">${esc(item.pricing)}</span>`:""}${item.own?'<span class="intel-badge intel-badge-own">Yours</span>':""}<button type="button" class="intel-act intel-fav${favourite?" active":""}" data-intel-act="favourite" data-intel-row="${index}" aria-pressed="${favourite?"true":"false"}" title="${favourite?"Remove from favourites":"Add to favourites"}" aria-label="${favourite?"Remove from favourites":"Add to favourites"}"><i class="icon icon-${favourite?"star-filled":"star"}"></i></button></div><p class="intel-card-text">${esc(item.description)}</p>${chipList(item.tags)}<div class="intel-card-foot"><span class="intel-host">${esc(hostOf(item.url))}</span>${item.own?action("editsite",index,"","edit","Edit this site")+action("deletesite",index,"","trash","Delete this site"):""}${action("copy",index,"url","copy","Copy the address")}<button type="button" class="intel-open" data-intel-act="open" data-intel-row="${index}" data-intel-field="url"><span>Open</span><i class="icon icon-link"></i></button></div></article>`
}
function rowOsPath(item,index){
return `<div class="intel-row intel-row-os-paths"><div class="intel-cell"><div class="intel-line">${code(item.path)}${action("copy",index,"path","copy","Copy the path")}</div><div class="intel-dim">${esc(item.category)}</div></div><div class="intel-cell"><div class="intel-strong">${esc(item.contents)}</div><div class="intel-text">${esc(item.why)}</div></div><div class="intel-cell intel-cell-side">${riskBadge(item.risk)}${attackChips(item.attack)}</div></div>`
}
function rowOsTriage(item,index,context){
return `<div class="intel-row intel-row-command"><div class="intel-cell"><div class="intel-strong">${esc(item.task)}</div><div class="intel-dim">${esc(item.notes)}</div></div><div class="intel-cell"><div class="intel-line">${code(item.command)}${commandActions(index,"command",context,true)}</div></div></div>`
}
function rowOsHardening(item,index,context){
const done=context.checked&&context.checked.has(item.id)
return `<label class="intel-row intel-row-check${done?" done":""}"><input type="checkbox" data-intel-check="${index}"${done?" checked":""}><span>${esc(item.item)}</span></label>`
}
function rowArtifact(item,index){
return `<div class="intel-row intel-row-four"><div class="intel-cell intel-strong">${esc(item.artifact)}</div>${["windows","macos","linux"].map((field)=>`<div class="intel-cell"><div class="intel-line">${code(item[field])}${item[field]?action("copy",index,field,"copy","Copy"):""}</div></div>`).join("")}</div>`
}
function rowCheat(item,index,context){
return `<div class="intel-row intel-row-cheat"><div class="intel-cell">${code(item.command)}</div><div class="intel-cell intel-text">${esc(item.purpose)}</div><div class="intel-cell"><div class="intel-line">${code(item.example||item.command)}${commandActions(index,item.example?"example":"command",context,true)}</div></div></div>`
}
function rowThreeShell(item,index){
return `<div class="intel-row intel-row-four"><div class="intel-cell intel-strong">${esc(item.task)}</div>${["bash","powershell","cmd"].map((field)=>`<div class="intel-cell"><div class="intel-line">${code(item[field])}${item[field]?action("copy",index,field,"copy","Copy"):""}</div></div>`).join("")}</div>`
}
function rowEvent(item,index){
return `<div class="intel-row intel-row-event"><div class="intel-cell"><div class="intel-line">${code(item.id)}${action("copy",index,"id","copy","Copy the Event ID")}</div></div><div class="intel-cell"><span class="intel-chip">${esc(item.log)}</span></div><div class="intel-cell intel-text">${esc(item.meaning)}</div></div>`
}
function rowFilter(item,index,context){
return `<div class="intel-row intel-row-pair"><div class="intel-cell"><div class="intel-line">${code(item.filter)}<span class="intel-acts">${action("copy",index,"filter","copy","Copy")}${item.kind==="tshark"&&context.terminal?action("terminal",index,"filter","send","Send to the terminal input line. It is not run for you"):""}</span></div></div><div class="intel-cell intel-text">${esc(item.shows)}</div></div>`
}
function rowCloud(item,index,context){
return `<div class="intel-row intel-row-cheat"><div class="intel-cell">${code(item.command)}${chipList(item.tags)}</div><div class="intel-cell intel-text">${esc(item.purpose)}</div><div class="intel-cell"><div class="intel-line">${code(item.example||item.command)}${commandActions(index,item.example?"example":"command",context,true)}</div></div></div>`
}
function rowMisconfig(item,index,context){
return `<div class="intel-row intel-row-misconfig"><div class="intel-cell"><div class="intel-strong">${esc(item.title)}</div><div class="intel-side-line">${riskBadge(item.risk)}${attackChips(item.attack)}</div></div><div class="intel-cell"><div class="intel-label">Find</div><div class="intel-line">${code(item.find)}${commandActions(index,"find",context,false)}</div><div class="intel-label">Fix</div><div class="intel-text">${esc(item.fix)}</div></div></div>`
}
function rowCloudLog(item){
return `<div class="intel-row intel-row-four"><div class="intel-cell intel-strong">${esc(item.log)}</div><div class="intel-cell"><span class="intel-chip">${esc(item.provider)}</span></div><div class="intel-cell intel-text">${esc(item.records)}</div><div class="intel-cell intel-text">${esc(item.retention)}</div></div>`
}
function rowPort(item,index){
return `<div class="intel-row intel-row-port"><div class="intel-cell"><div class="intel-line"><span class="intel-port">${esc(item.port)}</span>${chipList((item.protocols||[]).map((value)=>String(value).toUpperCase()))}</div></div><div class="intel-cell"><div class="intel-strong">${esc(item.service)}</div><div class="intel-dim">${esc(item.category)}</div></div><div class="intel-cell intel-text">${esc(item.notes)}</div><div class="intel-cell intel-cell-side">${item.c2?'<span class="intel-badge intel-risk-high" title="A default port of a known command and control framework">C2 default</span>':""}${action("copy",index,"port","copy","Copy the port")}</div></div>`
}
function rowTool(item,index){
return `<div class="intel-tile"><span class="intel-tile-name">${esc(item.name)}</span><span class="intel-dim">${esc(item.category)}</span><span class="intel-acts">${action("copy",index,"name","copy","Copy the name")}${safeUrl(item.url)?action("open",index,"url","link","Open on kali.org"):""}</span></div>`
}
function rowAi(item,index){
return `<article class="intel-card intel-card-ai"><div class="intel-card-head"><span class="intel-card-title">${esc(item.title)}</span>${item.kind&&item.kind!=="table"?`<span class="intel-badge">${esc(item.kind==="steps"?"Step":"Checklist")}</span>`:""}${action("copy",index,"text","copy","Copy the text")}</div><p class="intel-card-text intel-pre">${esc(item.text)}</p>${chipList(item.ids,"intel-chip-attack")}${safeUrl(item.url)?`<div class="intel-card-foot"><span class="intel-host">${esc(hostOf(item.url))}</span><button type="button" class="intel-open" data-intel-act="open" data-intel-row="${index}" data-intel-field="url"><span>Open</span><i class="icon icon-link"></i></button></div>`:""}</article>`
}
function rowGlossary(item,index){
return `<div class="intel-row intel-row-term"><div class="intel-cell intel-strong">${esc(item.term)}</div><div class="intel-cell intel-text">${esc(item.definition)}</div><div class="intel-cell intel-cell-side">${action("copy",index,"definition","copy","Copy the definition")}</div></div>`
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
function playbookHtml(playbook,context){
if(!playbook)return ""
const phases=PHASES.map((phase)=>{
const steps=(playbook.phases||{})[phase[0]]||[]
if(!steps.length)return ""
return `<section class="intel-phase intel-phase-${phase[0]}"><h3 class="intel-phase-title"><span class="intel-phase-dot"></span>${phase[1]}<span class="intel-count">${steps.length}</span></h3><ol class="intel-steps">${steps.map((step)=>`<li class="intel-step"><div class="intel-text">${esc(step.text)}</div>${(step.commands||[]).map((command)=>`<div class="intel-line intel-step-command"><span class="intel-chip">${esc(labelOf(command.shell))}</span>${code(command.code)}<span class="intel-acts"><button type="button" class="intel-act" data-intel-act="copy" data-intel-value="${esc(command.code)}" title="Copy" aria-label="Copy"><i class="icon icon-copy"></i></button>${context.terminal?`<button type="button" class="intel-act" data-intel-act="terminal" data-intel-value="${esc(command.code)}" title="Send to the terminal input line. It is not run for you" aria-label="Send to the terminal"><i class="icon icon-send"></i></button>`:""}</span></div>`).join("")}</li>`).join("")}</ol></section>`
}).join("")
return `<div class="intel-playbook-head"><div><h2 class="intel-playbook-title">${esc(playbook.title)}</h2><p class="intel-text">${esc(playbook.summary)}</p></div><div class="intel-playbook-meta"><span class="intel-badge">${esc(playbook.audience==="professional"?"Professional":"Everyday")}</span><button type="button" class="set-btn" data-intel-act="copyplaybook">Copy as text</button></div></div>${phases}`
}
function playbookListHtml(playbooks,activeId){
return (playbooks||[]).map((playbook)=>`<button type="button" class="intel-master-item${playbook.id===activeId?" active":""}" data-intel-playbook="${esc(playbook.id)}" role="option" aria-selected="${playbook.id===activeId?"true":"false"}"><span class="intel-strong">${esc(playbook.title)}</span><span class="intel-dim">${esc(playbook.audience==="professional"?"Professional":"Everyday")} · ${playbookSteps(playbook)} steps</span></button>`).join("")
}
const VIEWS={
resources:{pack:"resources",label:"Sites",noun:"site",placeholder:"Search sites, tags and descriptions",selects:[{field:"category",label:"All categories"},{field:"pricing",label:"Any pricing"},{field:"tags",label:"Any tag",sorted:true}],toggles:[{id:"favourites",label:"Favourites",test:(item,context)=>!!context.favourites&&context.favourites.has(item.id)}],group:"category",layout:"cards",row:rowResource},
os_paths:{pack:"os_paths",label:"Paths",noun:"path",placeholder:"Search paths, contents and ATT&CK ids",chip:{field:"os",shared:"os"},selects:[{field:"category",label:"All categories"},{field:"risk",label:"Any risk",order:["Critical","High","Medium","Low"]}],columns:["Path","What is there and why it matters","Risk and ATT&CK"],layout:"os-paths",row:rowOsPath},
os_triage:{pack:"os_triage",label:"Triage commands",noun:"command",placeholder:"Search triage commands",chip:{field:"os",shared:"os"},columns:["Task","Command"],layout:"command",row:rowOsTriage},
os_hardening:{pack:"os_hardening",label:"Hardening checklist",noun:"check",placeholder:"Search hardening checks",chip:{field:"os",shared:"os"},layout:"check",row:rowOsHardening,progress:true},
os_artifact_map:{pack:"os_artifact_map",label:"Artifact map",noun:"artifact",placeholder:"Search artifacts",columns:["Artifact","Windows","macOS","Linux"],layout:"four",row:rowArtifact},
cheatsheets:{pack:"cheatsheets",label:"Shell commands",noun:"command",placeholder:"Search commands, purposes and examples",chip:{field:"shell"},selects:[{field:"section",label:"All sections",scoped:true}],group:"section",columns:["Command","What it does","Example"],layout:"cheat",row:rowCheat},
three_shell:{pack:"three_shell",label:"Three shells",noun:"task",placeholder:"Search tasks",columns:["Task","Bash","PowerShell","CMD"],layout:"four",row:rowThreeShell},
event_ids:{pack:"event_ids",label:"Event IDs",noun:"Event ID",placeholder:"Search Windows Event IDs",columns:["Event ID","Log","Meaning"],layout:"event",row:rowEvent},
filters:{pack:"filters",label:"Capture filters",noun:"filter",placeholder:"Search Wireshark, BPF and tshark filters",chip:{field:"kind",all:true},group:"section",columns:["Filter or command","What it shows"],layout:"pair",row:rowFilter},
cloud:{pack:"cloud",label:"Cloud CLI",noun:"command",placeholder:"Search cloud commands",chip:{field:"provider",all:true},columns:["Command","What it does","Example"],layout:"cheat",row:rowCloud},
cloud_misconfig:{pack:"cloud_misconfig",label:"Cloud misconfigurations",noun:"misconfiguration",placeholder:"Search misconfigurations",selects:[{field:"risk",label:"Any risk",order:["Critical","High","Medium","Low"]}],layout:"misconfig",row:rowMisconfig},
cloud_logs:{pack:"cloud_logs",label:"Cloud logs",noun:"log",placeholder:"Search cloud logs",columns:["Log","Provider","What it records","Retention"],layout:"four",row:rowCloudLog},
ports:{pack:"ports",label:"Ports",noun:"port",placeholder:"Search ports, services and notes",selects:[{field:"category",label:"All categories"}],toggles:[{id:"c2",label:"C2 defaults",test:(item)=>!!item.c2}],columns:["Port","Service","Defender notes",""],layout:"port",row:rowPort},
tools_index:{pack:"tools_index",label:"Tools",noun:"tool",placeholder:"Search 781 Kali tools by name",selects:[{field:"category",label:"All categories",sorted:true}],layout:"tiles",row:rowTool},
ai_security:{pack:"ai_security",label:"AI security",noun:"entry",placeholder:"Search OWASP LLM, ATLAS ids and checklists",selects:[{field:"section",label:"All sections"},{field:"kind",label:"Any kind"}],group:"section",layout:"cards",row:rowAi},
playbooks:{pack:"playbooks",label:"Playbooks",noun:"playbook",placeholder:"Search playbooks",layout:"playbook"},
glossary:{pack:"glossary",label:"Glossary",noun:"term",placeholder:"Search terms and definitions",chip:{field:"letter",all:true,compact:true},columns:["Term","Definition",""],layout:"term",row:rowGlossary,prepare:(item)=>{item.letter=letterOf(item.term)}}
}
function rowsHtml(viewId,items,start,end,context){
const view=VIEWS[viewId]
let html=""
for(let index=start;index<end&&index<items.length;index++){
const item=items[index]
if(view.group&&(index===0||String(items[index-1][view.group])!==String(item[view.group])))html+=`<h3 class="intel-group">${esc(item[view.group])}</h3>`
html+=view.row(item,index,context||{})
}
return html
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
return {PAGE_SIZE,TABS,VIEWS,PHASES,SHELL_LABELS,esc,safeUrl,hostOf,attackUrl,queryWords,filterItems,distinct,letterOf,labelOf,slug,rowsHtml,countLabel,commandDraft,siteDraft,ownSiteItem,playbookHtml,playbookListHtml,playbookText,playbookSteps}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=IntelCore
