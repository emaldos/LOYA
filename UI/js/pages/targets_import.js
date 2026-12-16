let tgtImpState={plan:null,excluded:new Set(),live:"",format:"auto",needEmail:false,needUrl:false,text:"",file:null,folder:"",shots:"",options:{mode:"merge",elements:["IPv4","IPv6","Host","Ports","Domain","URL"],scope:"",destination:"per_host",target_id:""},busy:false,timer:null}
const tgtImpListState={card:null,plan:null,staged:"",targetId:"",columns:null,sections:[],section:"",sectionTouched:false,kindTouched:false,fields:[],mapping:{},columnsTimer:null,columnsToken:0}
const TGT_IMP_FORMATS=[["auto","Detect automatically","LOYA reads the output and picks the tool",""],["nmap","nmap (normal)","Hosts, open ports, services and versions","network"],["nmap_xml","nmap XML (-oX)","Hosts, ports, versions, OS, MAC, certificates, the SMB domain, and findings from the vulners and ssl-enum-ciphers scripts","network"],["nmap_grep","nmap grepable (-oG)","Hosts and ports with their services","network"],["masscan_list","masscan list (-oL)","Hosts and open ports","network"],["masscan_json","masscan JSON (-oJ)","Hosts and open ports","network"],["masscan_xml","masscan XML (-oX)","Hosts and open ports","network"],["nuclei","nuclei JSONL","Hosts and findings with their severity","vuln"],["ffuf","ffuf JSON","Hosts and the paths found, as applications","web"],["httpx","httpx JSONL (-json)","Hosts, web ports and applications with title, server and tech","web"],["subfinder","subfinder (list or -oJ)","Subdomains and domain records","network"],["amass","amass (list, JSON or graph)","Subdomains, domain records and the addresses amass resolved","network"],["assetfinder","assetfinder list","Subdomains and domain records","network"],["dnsx","dnsx JSONL (-json)","Hosts with the addresses and names dnsx resolved","network"],["naabu","naabu JSONL (-json)","Hosts and open ports","network"],["theharvester","theHarvester JSON (-f)","Employees from work emails, and host names. Into one profile only","network"],["crtsh","crt.sh JSON","Certificates, subdomains and domain records. Into one profile only","tls"],["holehe","holehe CSV","Social accounts of the employee with the email you enter. Into one profile only","network"],["nessus","Nessus (.nessus v2)","Hosts, open ports, OS and vulnerabilities as findings with CVE ids","vuln"],["openvas","OpenVAS or Greenbone XML report","Hosts, open ports, OS and vulnerabilities as findings with CVE ids","vuln"],["burp","Burp Suite issues XML","Hosts, web paths as applications and issues as findings. Requests and responses are left out","web"],["zap","OWASP ZAP report (XML or JSON)","Sites, alert URLs as applications and alerts as findings","web"],["nikto","nikto (XML or JSON)","Hosts, the web server banner, paths as applications and each item as an informational finding","web"],["testssl","testssl.sh JSON (--json or --json-pretty)","Certificates and TLS weaknesses as findings with CVE ids","tls"],["sslscan","sslscan XML (--xml)","Certificates, old protocols, weak ciphers and certificate problems as findings","tls"],["gobuster","gobuster (dir or dns text)","Paths found as applications, or subdomains with their addresses. Paths need the URL gobuster scanned","web"],["feroxbuster","feroxbuster (text or JSON)","Paths found as applications with their HTTP status","web"],["theharvester_text","theHarvester (terminal output)","Employees from work emails, and host names, from what theHarvester printed. Into one profile only","osint"],["theharvester_xml","theHarvester XML (-f)","Employees from work emails, and host names with their addresses, from the XML file theHarvester saves. Into one profile only","osint"],["holehe_text","holehe (terminal output)","Social accounts of the email holehe checked, from what it printed. Into one profile only","osint"],["sherlock","sherlock (CSV or terminal output)","Accounts for the username, held for review unless the platform is a work platform. Into one profile only","osint"],["maigret","maigret JSON report (-J simple or ndjson)","Accounts for the username and the names maigret found, held for review. Into one profile only","osint"],["spiderfoot","SpiderFoot export (JSON or CSV)","Domains, addresses, emails, accounts, ASNs and breaches by event type. Into one profile only","osint"],["recon_ng","recon-ng JSON report","Domains, hosts, contacts, profiles and netblocks. Credentials go to Loot. Into one profile only","osint"],["exiftool","exiftool JSON (-j)","Document authors, software and internal paths. GPS positions are held for your review. Into one profile only","osint"],["metagoofil","metagoofil output","Documents found with their users, software and paths. Into one profile only","osint"],["whois","whois (domain or network)","Registrar, dates, name servers and ranges. Registrant person fields are dropped. Into one profile only","osint"],["dnsrecon","dnsrecon JSON (-j)","DNS records, SPF, DMARC and hosts. Into one profile only","osint"],["asnmap","asnmap JSONL (-json)","ASNs and their address ranges. Into one profile only","osint"],["h8mail","h8mail (CSV or JSON)","Breaches per email. Cleartext and hashes go to Loot, never into the profile. Into one profile only","osint"],["gowitness","gowitness (JSONL or SQLite)","Web applications per host. Choose the report folder to attach the screenshots as evidence","web"],["aquatone","aquatone session JSON","Web applications per host. Choose the report folder to attach the screenshots as evidence","web"],["eyewitness","EyeWitness HTML report","Web applications per host. Choose the report folder to attach the screenshots as evidence","web"],["bloodhound","BloodHound (zip or JSON)","Active Directory users, groups, computers, sessions and rights for attack paths","network"],["metasploit","Metasploit db_export XML","Hosts, services, vulnerabilities; credentials and loot go to Loot","vuln"],["kerberos","Kerberos tickets and keytabs","Ticket and key metadata (.kirbi, .ccache, keytab, Rubeus base64) into Loot, never the key bytes","network"],["prowler","Prowler (OCSF JSON)","Cloud accounts and resources into Cloud, failed checks as findings","vuln"],["scoutsuite","ScoutSuite results","Cloud resources from the scoutsuite_results file, flagged rules as findings","vuln"],["mobsf","MobSF JSON report","Mobile app name, package, version and permissions, and its findings, never the hardcoded secrets","vuln"],["airodump","airodump-ng CSV","Wireless networks, BSSIDs, channels, encryption and clients","network"],["kismet","Kismet (netxml or device JSON)","Wireless networks, clients and encryption, handshakes as Loot metadata only","network"],["har","HAR file","Every request and response as an evidence item with cookies, Authorization and tokens removed, and API endpoints per application","web"]]
const TGT_IMP_FORMAT_GROUPS=[["network","Network"],["web","Web"],["tls","TLS"],["vuln","Vulnerability"],["osint","OSINT"]]
const TGT_IMP_PROFILE_ONLY=["theharvester","crtsh","holehe","theharvester_text","theharvester_xml","holehe_text","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail"]
const TGT_IMP_OSINT_FORMATS=["theharvester","theharvester_text","theharvester_xml","holehe","holehe_text","amass","subfinder","dnsx","crtsh","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail"]
const TGT_IMP_SCREEN_FORMATS=["gowitness","aquatone","eyewitness"]
const TGT_IMP_TOOL_CSV=[["username","url_user","exists"],["target","type","data"],["type","data","module"],["name","domain","exists"]]
const TGT_IMP_COUNT_PARTS=[["values_new","new value","new values"],["values_dup","value already there","values already there"],["records_new","new record","new records"],["records_updated","updated record","updated records"],["ports_new","new port","new ports"],["ports_updated","updated port","updated ports"],["ports_stale","stale port","stale ports"],["invalid","invalid line","invalid lines"],["warnings","warning","warnings"]]
const TGT_IMP_CHANGE_KEYS=["values_new","records_new","records_updated","ports_new","ports_updated","ports_stale"]
const TGT_IMP_ROW_ACTIONS={add:"Add",new:"Add",update:"Update",stale:"Stale"}
const TGT_IMP_ELEMENTS=["IPv4","IPv6","Host","Ports","Domain","URL"]
const TGT_IMP_TEXT_MAX=8*1024*1024
const TGT_IMP_LIST_MAX=5*1024*1024
const TGT_IMP_LIST_KINDS=[["ipv4","IPv4 addresses"],["ipv6","IPv6 addresses"],["cidr","CIDR ranges"],["hostnames","Host names"],["subdomains","Subdomains"],["domains","Domains"],["urls","URLs"],["emails","Email addresses"],["employees_csv","Employees (CSV)"],["csv_records","Records (CSV with a header row)"]]
function tgtImpEsc(s){return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function tgtImpActionLabel(row){return {create:"Create",update:"Update",skip:"Skip"}[row&&row.action]||"Skip"}
function tgtImpIncluded(plan,excluded){
const out=[]
;((plan&&plan.rows)||[]).forEach((row)=>{if(row.action!=="skip"&&!(excluded&&excluded.has(row.key)))out.push(row.key)})
return out
}
function tgtImpServiceLine(s){return [String(s.port)+"/"+(s.proto||"tcp"),s.service||"",s.version||""].filter(Boolean).join(" ")}
function tgtImpRowHtml(row,included,live){
const skip=row.action==="skip"
const on=!skip&&included.indexOf(row.key)>=0
const host=`<div class="tgt-imp-host"><span class="tgt-imp-ip">${tgtImpEsc(row.ip||row.hostname)}</span>${row.ip&&row.hostname?`<span class="tgt-imp-name">${tgtImpEsc(row.hostname)}</span>`:""}</div>`
const target=row.action==="create"?`<span class="tgt-imp-new">New:</span> ${tgtImpEsc(row.target_name)}`:tgtImpEsc(row.target_name||"-")
const action=`<span class="tgt-imp-action tgt-imp-${tgtImpEsc(row.action)}">${tgtImpActionLabel(row)}</span>${skip&&row.reason?`<span class="tgt-imp-reason">${tgtImpEsc(row.reason)}</span>`:""}`
const changes=(row.changes||[]).map((c)=>`<span class="tgt-imp-el${c.exists?"":" is-new"}" title="${c.before?tgtImpEsc("Was: "+c.before):"Empty before"}"><b>{${tgtImpEsc(c.element)}}</b> ${tgtImpEsc(c.after)}</span>`).join("")||'<span class="tgt-imp-none">No change</span>'
const services=(row.services||[]).slice(0,8).map((s)=>`<div>${tgtImpEsc(tgtImpServiceLine(s))}</div>`).join("")+((row.services||[]).length>8?`<div class="tgt-imp-more">+${row.services.length-8} more</div>`:"")+((row.findings||[]).length?`<div class="tgt-imp-more">${row.findings.length} finding${row.findings.length===1?"":"s"}</div>`:"")
return `<tr class="tgt-imp-row${skip?" is-skip":""}${on?"":" is-off"}" data-key="${tgtImpEsc(row.key)}"><td><input type="checkbox" class="tgt-imp-include" aria-label="Import ${tgtImpEsc(row.key)}"${on?" checked":""}${skip?" disabled":""}></td><td>${host}</td><td>${target}</td><td>${action}</td><td class="tgt-imp-els">${changes}</td><td class="tgt-imp-svc">${services||'<span class="tgt-imp-none">-</span>'}</td><td><input type="radio" name="tgtImpLive" class="tgt-imp-live" aria-label="Make ${tgtImpEsc(row.key)} the live profile"${live===row.key?" checked":""}${skip?" disabled":""}></td></tr>`
}
function tgtImpRowsHtml(plan,excluded,live){
const included=tgtImpIncluded(plan,excluded)
return ((plan&&plan.rows)||[]).map((row)=>tgtImpRowHtml(row,included,live)).join("")
}
function tgtImpSummaryText(plan,excluded){
const rows=(plan&&plan.rows)||[]
const included=tgtImpIncluded(plan,excluded)
const create=rows.filter((r)=>r.action==="create"&&included.indexOf(r.key)>=0).length
const update=rows.filter((r)=>r.action==="update"&&included.indexOf(r.key)>=0).length
const skipped=rows.length-create-update
return `${rows.length} host${rows.length===1?"":"s"} found: ${create} to create, ${update} to update, ${skipped} skipped`
}
function tgtImpChoices(plan,excluded,options,live){
const include=tgtImpIncluded(plan,excluded)
const choices={mode:options.mode==="skip"?"skip":"merge",elements:TGT_IMP_ELEMENTS.filter((e)=>(options.elements||[]).indexOf(e)>=0),scope:String(options.scope||"").trim(),include,live:include.indexOf(live)>=0?live:""}
if(options.destination==="profile"){choices.destination="profile";choices.target_id=String(options.target_id||"")}
return choices
}
function tgtImpToastText(summary){
const parts=[]
if(summary.created)parts.push(summary.created+" created")
if(summary.updated)parts.push(summary.updated+" updated")
if(summary.skipped)parts.push(summary.skipped+" skipped")
let text="Scan imported: "+(parts.join(", ")||"nothing changed")
if((summary.elements_added||[]).length)text+=". New elements: "+summary.elements_added.map((e)=>"{"+e+"}").join(", ")
if(summary.live)text+=". Live: "+summary.live
return text
}
function tgtImpServicesHtml(services){
const list=(services||[]).filter((s)=>s&&s.port!==undefined)
if(!list.length)return ""
return `<div class="tgt-form-sec-title">Open services <span class="tgt-form-filled">${list.length} from scans</span></div><div class="tgt-imp-services">${list.map((s)=>`<div class="tgt-imp-service"><b>${tgtImpEsc(String(s.port)+"/"+(s.proto||"tcp"))}</b><span>${tgtImpEsc([s.service,s.version].filter(Boolean).join(" ")||"unknown")}</span></div>`).join("")}</div>`
}
function tgtImpIngestSummary(counts){
counts=counts||{}
const parts=TGT_IMP_COUNT_PARTS.filter(([key])=>(counts[key]|0)>0).map(([key,one,many])=>counts[key]+" "+(counts[key]===1?one:many))
return parts.length?parts.join(", "):"Nothing new to add"
}
function tgtImpIngestHasChanges(counts){
counts=counts||{}
return TGT_IMP_CHANGE_KEYS.some((key)=>(counts[key]|0)>0)
}
function tgtImpIngestActionLabel(action){const key=String(action||"");return TGT_IMP_ROW_ACTIONS[key]||key}
function tgtImpIngestRowsHtml(plan){
const rows=((plan&&plan.rows)||[]).slice(0,200).map((row)=>{const action=String(row.action||row.change||row.kind||""),key=action.toLowerCase().replace(/[^a-z_]/g,"");return `<tr class="tgt-imp-row${key?" is-"+key:""}"><td><span class="tgt-imp-change${key?" is-"+key:""}"${key==="stale"?' title="Missing from this rescan. The port stays in the profile, marked stale."':""}>${tgtImpEsc(tgtImpIngestActionLabel(action))}</span></td><td>${tgtImpEsc(row.label||row.path||row.section||row.field||"")}</td><td class="tgt-imp-svc">${tgtImpEsc(row.value!==undefined?row.value:row.display||row.title||"")}</td></tr>`}).join("")
const warnings=((plan&&plan.warnings)||[]).slice(0,50).map((row)=>`<tr class="tgt-imp-row is-warn"><td><span class="tgt-imp-change is-warn">Warning</span></td><td>${tgtImpEsc(row.reason||row.message||"")}</td><td class="tgt-imp-svc">${tgtImpEsc(row.value!==undefined?row.value:"")}</td></tr>`).join("")
const invalid=((plan&&plan.invalid)||[]).slice(0,50).map((row)=>`<tr class="tgt-imp-row is-skip"><td>Invalid</td><td>${tgtImpEsc(row.reason||row.message||row.error||"")}</td><td class="tgt-imp-svc">${tgtImpEsc(row.value!==undefined?row.value:row.line||row.text||"")}</td></tr>`).join("")
return rows+warnings+invalid
}
function tgtImpIngestNotesHtml(counts){
counts=counts||{}
const notes=[]
if((counts.ports_stale|0)>0)notes.push(`${counts.ports_stale} port${counts.ports_stale===1?" was":"s were"} not seen in this rescan. They stay in the profile, marked stale.`)
if((counts.warnings|0)>0)notes.push(`${counts.warnings} value${counts.warnings===1?" was":"s were"} left out on purpose. The warnings below say why.`)
return notes.map((note)=>`<div class="tgt-imp-note">${tgtImpEsc(note)}</div>`).join("")
}
function tgtImpFormatOptionsHtml(selected){
const option=(item)=>`<option value="${tgtImpEsc(item[0])}"${item[0]===selected?" selected":""}>${tgtImpEsc(item[1])}</option>`
const loose=TGT_IMP_FORMATS.filter((item)=>!TGT_IMP_FORMAT_GROUPS.some((group)=>group[0]===item[3])).map(option).join("")
return loose+TGT_IMP_FORMAT_GROUPS.map(([key,label])=>{const items=TGT_IMP_FORMATS.filter((item)=>item[3]===key);return items.length?`<optgroup label="${tgtImpEsc(label)}">${items.map(option).join("")}</optgroup>`:""}).join("")
}
function tgtImpNeedsUrl(message){return /enter the url gobuster scanned/i.test(String(message||""))}
function tgtImpFormatEntry(format){return TGT_IMP_FORMATS.find((item)=>item[0]===format)||null}
function tgtImpFormatHint(format){const entry=tgtImpFormatEntry(format);return entry?entry[2]:""}
function tgtImpProfileOnly(format){return TGT_IMP_PROFILE_ONLY.indexOf(format)>=0}
function tgtImpNameKey(text){return String(text||"").toLowerCase().replace(/[^a-z0-9]+/g,"")}
function tgtImpSingular(key){return String(key||"").replace(/ies$/,"y").replace(/(ss|x|ch|sh)es$/,"$1").replace(/([^s])s$/,"$1")}
function tgtImpMatchScore(column,field){
const key=tgtImpNameKey(column)
if(!key||!field)return 0
const names=[tgtImpNameKey(field.id),tgtImpNameKey(field.label)].filter(Boolean)
if(names.indexOf(key)>=0)return 4
const single=tgtImpSingular(key)
if(names.some((name)=>tgtImpSingular(name)===single))return 3
if(key.length>=3&&names.some((name)=>name.indexOf(key)===0||(name.length>=3&&key.indexOf(name)===0)))return 2
if(key.length>=4&&names.some((name)=>name.indexOf(key)>=0||(name.length>=4&&key.indexOf(name)>=0)))return 1
return 0
}
function tgtImpAutoMap(columns,fields){
const pairs=[]
;(columns||[]).forEach((column,index)=>(fields||[]).forEach((field,order)=>{const score=tgtImpMatchScore(column,field);if(score)pairs.push({column,field:field.id,score,index,order})}))
pairs.sort((first,second)=>second.score-first.score||first.index-second.index||first.order-second.order)
const mapping={},used=new Set()
pairs.forEach((pair)=>{if(Object.prototype.hasOwnProperty.call(mapping,pair.column)||used.has(pair.field))return;mapping[pair.column]=pair.field;used.add(pair.field)})
return mapping
}
function tgtImpRepeatableSections(catalog){return ((catalog&&catalog.sections)||[]).filter((section)=>section&&section.repeatable)}
function tgtImpRecordKeys(section){return [section&&section.title_field].concat((section&&section.match_fields)||[]).filter(Boolean)}
function tgtImpMappingNamesRecord(mapping,section){const keys=tgtImpRecordKeys(section);return Object.keys(mapping||{}).some((column)=>keys.indexOf(mapping[column])>=0)}
function tgtImpGuessSection(columns,sections){
let best="",bestScore=0
;(sections||[]).forEach((section)=>{
const fields=section.fields||[]
const mapping=tgtImpAutoMap(columns,fields)
let score=Object.keys(mapping).reduce((total,column)=>total+tgtImpMatchScore(column,fields.find((field)=>field.id===mapping[column])),0)
if(score&&tgtImpMappingNamesRecord(mapping,section))score+=2
if(score>bestScore){best=section.id;bestScore=score}
})
return best
}
function tgtImpMapNoteText(info,section,fields,mapping){
if(!info)return "Paste the CSV or choose a file to see its columns."
const labelOf=(id)=>{const field=(fields||[]).find((item)=>item.id===id);return field?field.label:id}
const count=info.rows|0
const rows=count+" row"+(count===1?"":"s")
const mapped=Object.keys(mapping||{}).filter((column)=>mapping[column]).length
const keys=tgtImpRecordKeys(section).map(labelOf).join(", ")
if(!mapped)return rows+". Map at least one column to a field."
if(section&&!tgtImpMappingNamesRecord(mapping,section))return rows+". Map a column to one of these fields so each row names its record: "+keys+"."
return rows+", "+mapped+" column"+(mapped===1?"":"s")+" mapped. A row that matches a record by "+keys+" updates it, the others become new records."
}
function tgtImpSectionOptions(sections,selected){return (sections||[]).map((section)=>`<option value="${tgtImpEsc(section.id)}"${section.id===selected?" selected":""}>${tgtImpEsc(section.label||section.id)}</option>`).join("")}
function tgtImpMapRowsHtml(columns,sample,fields,mapping){
if(!(columns||[]).length)return '<tr><td colspan="3" class="tgt-imp-none">Paste the CSV or choose a file to see its columns.</td></tr>'
return columns.map((column,index)=>{const first=((sample||[])[0]||[])[index]||"";const chosen=(mapping||{})[column]||"";return `<tr class="tgt-imp-row${chosen?"":" is-off"}" data-column="${tgtImpEsc(column)}"><td class="tgt-imp-map-col">${tgtImpEsc(column||"(no name)")}</td><td class="tgt-imp-svc">${tgtImpEsc(first)}</td><td><select class="tgt-imp-map-field" aria-label="Field for the column ${tgtImpEsc(column)}"><option value="">Skip this column</option>${(fields||[]).map((field)=>`<option value="${tgtImpEsc(field.id)}"${field.id===chosen?" selected":""}>${tgtImpEsc(field.label||field.id)}</option>`).join("")}</select></td></tr>`}).join("")
}
function tgtImpProfileOptions(profiles,selected,emptyLabel){
const sorted=(profiles||[]).filter((profile)=>!profile.archived).slice().sort((first,second)=>String(first.name).localeCompare(String(second.name)))
return `<option value="">${tgtImpEsc(emptyLabel)}</option>`+sorted.map((profile)=>`<option value="${tgtImpEsc(profile.id)}"${String(profile.id)===String(selected||"")?" selected":""}>${tgtImpEsc(profile.name)}</option>`).join("")
}
function tgtImpLooksLikeProfiles(name,head){
const lower=String(name||"").toLowerCase()
const text=String(head||"")
if(lower.endsWith(".json"))return /"format"\s*:\s*"loya-profiles"/.test(text)||(/"values"\s*:\s*\{/.test(text)&&/"name"\s*:/.test(text))
if(!lower.endsWith(".csv"))return false
const header=text.split("\n")[0].toLowerCase().split(",").map((cell)=>cell.trim().replace(/^"|"$/g,""))
return header.includes("name")&&(header.includes("values_json")||header.includes("status"))
}
function tgtImpServicesSection(target){
const html=tgtImpServicesHtml(target&&target.services)
if(!html)return null
const section=document.createElement("section")
section.className="tgt-form-sec tgt-imp-services-sec"
section.innerHTML=html
return section
}
function tgtImpReadB64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const s=String(reader.result||"");resolve(s.slice(s.indexOf(",")+1))};reader.onerror=()=>reject(new Error("Could not read the file."));reader.readAsDataURL(file)})}
function tgtImpProfileName(targetId){const hit=(tgtState.profiles||[]).find((profile)=>String(profile.id)===String(targetId));return hit?hit.name:""}
function tgtImpOpen(file,options){
options=options||{}
tgtImpState.plan=null;tgtImpState.excluded=new Set();tgtImpState.live="";tgtImpState.busy=false;tgtImpState.format="auto";tgtImpState.needEmail=false;tgtImpState.text="";tgtImpState.file=null
tgtImpState.needUrl=false
delete tgtImpState.options.email;delete tgtImpState.options.username;delete tgtImpState.options.file_name;delete tgtImpState.options.base_url;delete tgtImpState.options.folder;delete tgtImpState.options.raw_output;tgtImpState.folder="";tgtImpState.shots=""
tgtImpState.options.destination=options.destination==="profile"?"profile":"per_host"
tgtImpState.options.target_id=String(options.targetId||"")
const inputs=options.inputs&&typeof options.inputs==="object"?options.inputs:{}
if(typeof inputs.email==="string"&&inputs.email.trim())tgtImpState.options.email=inputs.email.trim().slice(0,254)
if(typeof inputs.username==="string"&&inputs.username.trim())tgtImpState.options.username=inputs.username.trim().slice(0,100)
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover tgt-imp glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-labelledby","tgtImpTitle")
pop.innerHTML=`<div class="tgt-popover-title" id="tgtImpTitle">Import scan</div><div class="tgt-imp-body" id="tgtImpBody"></div><div class="tgt-popover-error hidden" id="tgtImpError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="tgtImpCancel">Cancel</button><button type="button" class="hidden" id="tgtImpBack">Back</button><button type="button" class="tgt-popover-confirm" id="tgtImpGo">Preview</button></div>`
openModal(pop)
pop.querySelector("#tgtImpCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#tgtImpBack").addEventListener("click",()=>tgtImpRenderInput(pop))
pop.querySelector("#tgtImpGo").addEventListener("click",()=>tgtImpState.plan?tgtImpApply(pop):tgtImpPreviewFromInput(pop))
tgtImpRenderInput(pop)
if(file)tgtImpPreviewFile(pop,file)
}
function tgtImpError(pop,message){
const el=pop.querySelector("#tgtImpError")
if(!el)return
el.textContent=message||""
el.classList.toggle("hidden",!message)
}
function tgtImpSetBusy(pop,busy,label){
tgtImpState.busy=busy
const go=pop.querySelector("#tgtImpGo")
if(go){go.disabled=busy;if(label)go.textContent=label}
}
function tgtImpDestinationHtml(options){
const intoProfile=options.destination==="profile"
return `<div class="tgt-popover-field tgt-imp-dest"><span class="tgt-imp-dest-label">Where the scan goes</span><div class="tgt-imp-dest-row"><label class="tgt-check"><input type="radio" name="tgtImpDest" value="per_host"${intoProfile?"":" checked"}><span>One profile per host</span></label><label class="tgt-check"><input type="radio" name="tgtImpDest" value="profile"${intoProfile?" checked":""}><span>Into one profile</span></label><select id="tgtImpProfile" aria-label="Profile to import into"${intoProfile?"":" disabled"}>${tgtImpProfileOptions(tgtState.profiles,options.target_id,"Choose a profile")}</select></div></div>`
}
function tgtImpRenderInput(pop){
tgtImpState.plan=null
const body=pop.querySelector("#tgtImpBody")
const options=tgtImpFormatOptionsHtml(tgtImpState.format)
body.innerHTML=`${tgtImpDestinationHtml(tgtImpState.options)}<div class="tgt-imp-drop" id="tgtImpDrop" tabindex="0" role="button" aria-label="Choose or drop a scan file"><i class="icon icon-flow-scan"></i><span><b>Drop a scan file here</b> or click to choose one</span><small>nmap, masscan, nuclei, ffuf, httpx, subfinder, amass, assetfinder, dnsx, naabu, theHarvester, crt.sh, holehe, Nessus, OpenVAS, Burp, ZAP, nikto, testssl.sh, sslscan, gobuster, feroxbuster, sherlock, maigret, SpiderFoot, recon-ng, exiftool, metagoofil, whois, dnsrecon, asnmap, h8mail, gowitness, aquatone, EyeWitness</small><small class="tgt-imp-hint" id="tgtImpFileName">${tgtImpEsc(tgtImpChosenFileText(tgtImpState.file))}</small><input type="file" id="tgtImpFile" class="hidden"></div><div class="tgt-popover-field tgt-imp-folder"><button type="button" id="tgtImpFolder">Choose report folder...</button><small class="tgt-imp-hint">gowitness, aquatone and EyeWitness: the folder holds the report and the screenshots, which are attached as sealed evidence</small><span class="tgt-imp-folder-name" id="tgtImpFolderName"></span></div><div class="tgt-popover-field"><label for="tgtImpText">Or paste the output</label><textarea id="tgtImpText" class="tgt-imp-text" spellcheck="false" placeholder="Nmap scan report for 192.0.2.10..."></textarea></div><div class="tgt-imp-format-row"><div class="tgt-popover-field"><label for="tgtImpFormat">Format</label><select id="tgtImpFormat">${options}</select><small class="tgt-imp-hint" id="tgtImpFormatHint"></small></div><div class="tgt-popover-field hidden" id="tgtImpEmailField"><label for="tgtImpEmail">Email holehe checked</label><input type="email" id="tgtImpEmail" value="${tgtImpEsc(tgtImpState.options.email||"")}" placeholder="name@example.com" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-field hidden" id="tgtImpUrlField"><label for="tgtImpBaseUrl">URL gobuster scanned</label><input type="url" id="tgtImpBaseUrl" value="${tgtImpEsc(tgtImpState.options.base_url||"")}" placeholder="https://www.example.com" autocomplete="off" spellcheck="false"></div></div>`
pop.querySelector("#tgtImpBack").classList.add("hidden")
tgtImpSetBusy(pop,false,"Preview")
pop.classList.remove("tgt-imp-wide")
const profileSelect=body.querySelector("#tgtImpProfile")
body.querySelectorAll('input[name="tgtImpDest"]').forEach((radio)=>radio.addEventListener("change",()=>{tgtImpState.options.destination=radio.value;profileSelect.disabled=radio.value!=="profile"}))
profileSelect.addEventListener("change",()=>{tgtImpState.options.target_id=profileSelect.value})
body.querySelector("#tgtImpFormat").addEventListener("change",()=>tgtImpSyncFormat(pop))
body.querySelector("#tgtImpEmail").addEventListener("input",(e)=>{tgtImpState.options.email=e.target.value.trim()})
body.querySelector("#tgtImpBaseUrl").addEventListener("input",(e)=>{const value=e.target.value.trim();if(value)tgtImpState.options.base_url=value;else delete tgtImpState.options.base_url})
tgtImpSyncFormat(pop)
const textArea=body.querySelector("#tgtImpText")
textArea.value=tgtImpState.text
textArea.addEventListener("input",()=>{tgtImpState.text=textArea.value;if(tgtImpState.file){tgtImpState.file=null;body.querySelector("#tgtImpFileName").textContent=""}})
const drop=body.querySelector("#tgtImpDrop"),input=body.querySelector("#tgtImpFile")
drop.addEventListener("click",()=>{input.value="";input.click()})
drop.addEventListener("keydown",(e)=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();input.value="";input.click()}})
input.addEventListener("change",()=>{if(input.files&&input.files[0])tgtImpPickFile(pop,input.files[0])})
body.querySelector("#tgtImpFolderName").textContent=tgtImpState.folder?"Folder: "+tgtImpState.folder:""
body.querySelector("#tgtImpFolder").addEventListener("click",()=>tgtImpChooseFolder(pop))
let depth=0
drop.addEventListener("dragenter",(e)=>{e.preventDefault();depth++;drop.classList.add("drag-over")})
drop.addEventListener("dragover",(e)=>{e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect="copy"})
drop.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)drop.classList.remove("drag-over")})
drop.addEventListener("drop",(e)=>{e.preventDefault();depth=0;drop.classList.remove("drag-over");loyaDroppedFiles(e).then((files)=>{if(files[0])tgtImpPickFile(pop,files[0])}).catch((err)=>tgtImpError(pop,tgtErr(err,"Could not read the scan file.")))})
}
function tgtImpFormat(pop){const el=pop.querySelector("#tgtImpFormat");return el?el.value:"auto"}
function tgtImpSyncFormat(pop){
const format=tgtImpFormat(pop)
tgtImpState.format=format
const hint=pop.querySelector("#tgtImpFormatHint")
if(hint)hint.textContent=tgtImpFormatHint(format)
const email=pop.querySelector("#tgtImpEmailField")
if(email)email.classList.toggle("hidden",format!=="holehe"&&!tgtImpState.needEmail)
const url=pop.querySelector("#tgtImpUrlField")
if(url)url.classList.toggle("hidden",format!=="gobuster"&&!tgtImpState.needUrl)
}
function tgtImpAskUrl(pop){
const select=pop.querySelector("#tgtImpFormat")
if(!select)return
tgtImpState.needUrl=true
select.value="gobuster"
tgtImpSyncFormat(pop)
const input=pop.querySelector("#tgtImpBaseUrl")
if(input)input.focus()
}
function tgtImpAskEmail(pop){
const select=pop.querySelector("#tgtImpFormat")
if(!select)return
tgtImpState.needEmail=true
tgtImpSyncFormat(pop)
const input=pop.querySelector("#tgtImpEmail")
if(input)input.focus()
}
function tgtImpDestinationReady(pop){
const format=tgtImpFormat(pop)
if(tgtImpProfileOnly(format)&&tgtImpState.options.destination!=="profile"){const entry=tgtImpFormatEntry(format);tgtImpError(pop,(entry?entry[1]:format)+" output goes into one profile. Choose Into one profile and the profile.");return false}
if(tgtImpState.options.destination!=="profile"||tgtImpState.options.target_id)return true
tgtImpError(pop,"Choose the profile the scan goes into.")
return false
}
function tgtImpChosenFileText(file){return file&&file.name?"Chosen file: "+file.name:""}
function tgtImpSourceChoice(hasFile,hasText){return hasFile&&hasText?"ask":hasFile?"file":hasText?"text":"none"}
function tgtImpPastedText(pop){return (pop.querySelector("#tgtImpText")||{}).value||""}
function tgtImpAskSource(file,text){
if(typeof appConfirm!=="function")return Promise.resolve("file")
const lines=String(text||"").split(/\r\n|\r|\n/).filter((line)=>line.trim()).length
return appConfirm("Use the file or the pasted text?",{okLabel:"Use the file",extraLabel:"Use the pasted text",cancelLabel:"Cancel",bodyHtml:'<p class="tgt-imp-ask">You chose '+tgtImpEsc(file&&file.name?file.name:"a file")+' and pasted '+lines+' line'+(lines===1?"":"s")+' of output. Only one of them is read.</p>'}).then((answer)=>answer===true?"file":answer==="extra"?"text":"")
}
function tgtImpUseText(pop){tgtImpState.file=null;const chosen=pop.querySelector("#tgtImpFileName");if(chosen)chosen.textContent=""}
function tgtImpUseFile(pop){tgtImpState.text="";const area=pop.querySelector("#tgtImpText");if(area)area.value=""}
function tgtImpPickFile(pop,file){
const text=tgtImpPastedText(pop)
if(tgtImpSourceChoice(true,!!text.trim())!=="ask"){tgtImpPreviewFile(pop,file);return Promise.resolve("file")}
return tgtImpAskSource(file,text).then((pick)=>{
if(pick==="file"){tgtImpUseFile(pop);tgtImpPreviewFile(pop,file)}
else if(pick==="text"){tgtImpUseText(pop);tgtImpPreviewText(pop,text)}
return pick
})
}
function tgtImpChooseFolder(pop){
return Promise.resolve(bridgeCall("tools.choose_folder",[])).then((found)=>{
if(!found||found.cancelled||!found.path)return null
tgtImpState.folder=String(found.path)
tgtImpState.options.folder=tgtImpState.folder
const name=pop.querySelector("#tgtImpFolderName")
if(name)name.textContent="Folder: "+tgtImpState.folder
if(!tgtImpState.file&&!tgtImpPastedText(pop).trim()){
if(!tgtImpDestinationReady(pop))return null
tgtImpRequest(pop,["",tgtImpFormat(pop),tgtImpState.options,"",""])
}
return tgtImpState.folder
}).catch((err)=>{tgtImpError(pop,tgtErr(err,"Could not open the folder."));return null})
}
function tgtImpPreviewFromInput(pop){
const text=tgtImpPastedText(pop)
if(tgtImpState.folder&&!tgtImpState.file&&!text.trim()){if(tgtImpDestinationReady(pop))tgtImpRequest(pop,["",tgtImpFormat(pop),tgtImpState.options,"",""]);return}
const choice=tgtImpSourceChoice(!!tgtImpState.file,!!text.trim())
if(choice==="ask")return tgtImpPickFile(pop,tgtImpState.file)
if(choice==="file"){tgtImpPreviewFile(pop,tgtImpState.file);return}
tgtImpPreviewText(pop,text)
}
function tgtImpPreviewText(pop,text){
if(!tgtImpDestinationReady(pop))return
if(!text.trim()){tgtImpError(pop,"Paste scan output or choose a file first.");return}
if(text.length>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan output is larger than 8 MB.");return}
delete tgtImpState.options.file_name
tgtImpRequest(pop,[text,tgtImpFormat(pop),tgtImpState.options,"",""])
}
function tgtImpPreviewFile(pop,file){
tgtImpState.file=file
const chosen=pop.querySelector("#tgtImpFileName")
if(chosen)chosen.textContent=tgtImpChosenFileText(file)
if(file.size>TGT_IMP_TEXT_MAX){tgtImpError(pop,"The scan file is larger than 8 MB.");return}
if(!tgtImpDestinationReady(pop))return
tgtImpError(pop,"")
tgtImpSetBusy(pop,true,"Reading...")
const fmt=tgtImpFormat(pop)
tgtImpState.options.file_name=String(file.name||"")
tgtImpReadB64(file).then((b64)=>bridgeCall("importExport.stage_upload",[file.name,b64])).then((up)=>tgtImpRequest(pop,["",fmt,tgtImpState.options,"",up.path])).catch((err)=>{tgtImpSetBusy(pop,false,"Preview");tgtImpError(pop,tgtErr(err,"Could not read the scan file."))})
}
function tgtImpIsOsint(plan){return !!plan&&(!!plan.osint||TGT_IMP_OSINT_FORMATS.indexOf(String(plan.format||""))>=0)}
function tgtImpWantsRaw(plan,options){return !!plan&&!!plan.plan_id&&!!options&&options.destination==="profile"&&tgtImpIsOsint(plan)}
function tgtImpWantsShots(plan){return !!plan&&!!plan.plan_id&&((Number(plan.screenshot_count)||0)>0||TGT_IMP_SCREEN_FORMATS.indexOf(String(plan.format||""))>=0)}
function tgtImpReadText(file){return new Promise((resolve)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||""));reader.onerror=()=>resolve("");reader.readAsText(file)})}
function tgtImpRawText(pop){
if(tgtImpState.file)return tgtImpReadText(tgtImpState.file)
return Promise.resolve(tgtImpState.text||tgtImpPastedText(pop))
}
function tgtImpKeepRaw(pop,plan){
if(!tgtImpWantsRaw(plan,tgtImpState.options))return Promise.resolve(plan)
return tgtImpRawText(pop).then((raw)=>{
if(!String(raw||"").trim()||raw.length>TGT_IMP_TEXT_MAX)return plan
return bridgeCall("targets.scan_preview",["","auto",Object.assign({},tgtImpState.options,{raw_output:raw}),plan.plan_id,""]).then((next)=>next&&next.plan_id?Object.assign(next,{raw_kept:true}):plan).catch(()=>plan)
})
}
function tgtImpStageShots(plan){
tgtImpState.shots=""
if(!tgtImpWantsShots(plan))return Promise.resolve(plan)
return Promise.resolve(bridgeCall("tools.screenshots_stage",[plan.plan_id])).then((staged)=>{tgtImpState.shots=staged&&staged.token?String(staged.token):"";if(staged&&staged.count!==undefined)plan.screenshot_count=staged.count;return plan}).catch(()=>plan)
}
function tgtImpRequest(pop,args){
tgtImpError(pop,"")
tgtImpSetBusy(pop,true,"Reading...")
return bridgeCall("targets.scan_preview",args).then((plan)=>tgtImpKeepRaw(pop,plan)).then((plan)=>tgtImpStageShots(plan)).then((plan)=>{
tgtImpState.plan=plan
tgtImpRenderPreview(pop)
}).catch((err)=>{
tgtImpSetBusy(pop,false,tgtImpState.plan?"Import":"Preview")
const message=tgtErr(err,"Could not read the scan output.")
tgtImpError(pop,message)
if(!tgtImpState.plan&&/enter that email/i.test(message))tgtImpAskEmail(pop)
if(!tgtImpState.plan&&tgtImpNeedsUrl(message))tgtImpAskUrl(pop)
})
}
function tgtImpReplan(pop){
clearTimeout(tgtImpState.timer)
tgtImpState.timer=setTimeout(()=>{if(tgtImpState.plan)tgtImpRequest(pop,["","auto",tgtImpState.options,tgtImpState.plan.plan_id,""])},300)
}
function tgtImpRenderIngest(pop){
const plan=tgtImpState.plan
const name=tgtImpProfileName(tgtImpState.options.target_id)
pop.querySelector("#tgtImpBody").innerHTML=`<div class="tgt-imp-summary"><span class="tgt-imp-format">${tgtImpEsc(plan.format_label||plan.format||plan.source||"scan")}</span><span>Into ${tgtImpEsc(name||"the profile")}: ${tgtImpEsc(tgtImpIngestSummary(plan.counts))}</span></div>${tgtImpIngestNotesHtml(plan.counts)}${tgtImpOsintNotesHtml(plan)}<div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th>Change</th><th>Where</th><th>Value</th></tr></thead><tbody>${tgtImpIngestRowsHtml(plan)}</tbody></table></div>`
const ready=tgtImpIngestHasChanges(plan.counts)
tgtImpSetBusy(pop,false,ready?"Import into "+(name||"profile"):"Nothing to import")
pop.querySelector("#tgtImpGo").disabled=!ready
}
function tgtImpOsintNotes(plan){
if(!plan)return []
const notes=[]
const osint=plan.osint||{}
const plural=(count,one,many)=>count+" "+(count===1?one:many)
const held=Number(osint.held!==undefined?osint.held:plan.held_count)||0
const credentials=Number(osint.credentials!==undefined?osint.credentials:plan.credential_count)||0
const shots=Number(plan.screenshot_count)||0
if(held)notes.push(plural(held,"result","results")+" held for your review (personal, out of scope or in conflict)")
if(credentials)notes.push(plural(credentials,"credential goes","credentials go")+" to Loot, never into the profile")
if(shots)notes.push(plural(shots,"screenshot","screenshots")+" will be attached as sealed evidence")
if(plan.raw_kept)notes.push("The raw output is kept as sealed evidence, with secrets removed")
if(tgtImpIsOsint(plan)&&plan.destination==="profile")notes.push("New results wait unchecked in the OSINT review of the profile")
return notes
}
function tgtImpOsintNotesHtml(plan){const notes=tgtImpOsintNotes(plan);return notes.length?`<ul class="tgt-imp-osint">${notes.map((note)=>`<li>${tgtImpEsc(note)}</li>`).join("")}</ul>`:""}
function tgtImpAttachShots(label){
const token=tgtImpState.shots
tgtImpState.shots=""
if(!token)return Promise.resolve(null)
return Promise.resolve(bridgeCall("tools.screenshots_attach",[token,"",label||"Screenshot"])).then((result)=>{
if(result&&result.saved)showToast(result.saved+" screenshot"+(result.saved===1?"":"s")+" attached as evidence"+(result.skipped?", "+result.skipped+" skipped":""))
else if(result&&result.skipped)showToast("No screenshot could be attached: "+((result.problems||[])[0]||"the files changed"),"error")
return result
}).catch((err)=>{showToast(tgtErr(err,"Could not attach the screenshots"),"error");return null})
}
function tgtImpRenderPreview(pop){
const plan=tgtImpState.plan
const body=pop.querySelector("#tgtImpBody")
pop.classList.add("tgt-imp-wide")
pop.querySelector("#tgtImpBack").classList.remove("hidden")
if(tgtImpState.options.destination==="profile"){tgtImpRenderIngest(pop);return}
const o=tgtImpState.options
const elementBoxes=TGT_IMP_ELEMENTS.map((e)=>`<label class="tgt-check"><input type="checkbox" class="tgt-imp-elopt" value="${e}"${o.elements.indexOf(e)>=0?" checked":""}><span>{${e}}</span></label>`).join("")
const newEls=(plan.new_elements||[]).length?`<div class="tgt-imp-newels">New elements: ${plan.new_elements.map((e)=>"<b>{"+tgtImpEsc(e)+"}</b>").join(", ")}</div>`:""
body.innerHTML=`<div class="tgt-imp-summary"><span class="tgt-imp-format">${tgtImpEsc(plan.format_label||plan.format)}</span><span id="tgtImpSummary">${tgtImpEsc(tgtImpSummaryText(plan,tgtImpState.excluded))}</span></div><div class="tgt-imp-options"><div class="tgt-popover-field"><label for="tgtImpMode">Existing profiles</label><select id="tgtImpMode"><option value="merge"${o.mode!=="skip"?" selected":""}>Merge the scan into them</option><option value="skip"${o.mode==="skip"?" selected":""}>Leave them as they are</option></select></div><div class="tgt-popover-field"><label for="tgtImpScope">Scope (IPs or CIDR ranges, optional)</label><input type="text" id="tgtImpScope" value="${tgtImpEsc(o.scope)}" placeholder="192.0.2.0/24, 198.51.100.7" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-field tgt-imp-elopts"><label>Fill these elements</label><div class="tgt-imp-elrow">${elementBoxes}</div></div></div>${newEls}<div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th><input type="checkbox" id="tgtImpAll" aria-label="Import every host" checked></th><th>Host</th><th>Profile</th><th>Action</th><th>Elements</th><th>Open services</th><th title="Make it the live profile after the import">Live</th></tr></thead><tbody id="tgtImpRows">${tgtImpRowsHtml(plan,tgtImpState.excluded,tgtImpState.live)}</tbody></table></div>`
tgtImpSyncGo(pop)
body.querySelector("#tgtImpMode").addEventListener("change",(e)=>{o.mode=e.target.value;tgtImpReplan(pop)})
body.querySelector("#tgtImpScope").addEventListener("input",(e)=>{o.scope=e.target.value;tgtImpReplan(pop)})
body.querySelectorAll(".tgt-imp-elopt").forEach((box)=>box.addEventListener("change",()=>{o.elements=Array.from(body.querySelectorAll(".tgt-imp-elopt:checked")).map((b)=>b.value);tgtImpReplan(pop)}))
body.querySelector("#tgtImpAll").addEventListener("change",(e)=>{
tgtImpState.excluded=new Set(e.target.checked?[]:plan.rows.map((r)=>r.key))
body.querySelector("#tgtImpRows").innerHTML=tgtImpRowsHtml(plan,tgtImpState.excluded,tgtImpState.live)
tgtImpSyncGo(pop)
})
body.querySelector("#tgtImpRows").addEventListener("change",(e)=>{
const tr=e.target.closest(".tgt-imp-row")
if(!tr)return
const key=tr.dataset.key
if(e.target.classList.contains("tgt-imp-include")){
if(e.target.checked)tgtImpState.excluded.delete(key)
else tgtImpState.excluded.add(key)
tr.classList.toggle("is-off",!e.target.checked)
}else if(e.target.classList.contains("tgt-imp-live"))tgtImpState.live=key
tgtImpSyncGo(pop)
})
}
function tgtImpSyncGo(pop){
const plan=tgtImpState.plan
const count=tgtImpIncluded(plan,tgtImpState.excluded).length
const summary=pop.querySelector("#tgtImpSummary")
if(summary)summary.textContent=tgtImpSummaryText(plan,tgtImpState.excluded)
tgtImpSetBusy(pop,false,count?`Import ${count} profile${count===1?"":"s"}`:"Nothing to import")
const go=pop.querySelector("#tgtImpGo")
if(go)go.disabled=!count
}
function tgtImpReloadOpenForm(targetId){if(typeof profilesFormIsOpen==="function"&&profilesFormIsOpen()&&pfEd.targetId===String(targetId))profilesOpenForm(targetId)}
function tgtImpApply(pop){
if(tgtImpState.busy||!tgtImpState.plan)return
const intoProfile=tgtImpState.options.destination==="profile"
const choices=tgtImpChoices(tgtImpState.plan,tgtImpState.excluded,tgtImpState.options,tgtImpState.live)
if(!intoProfile&&!choices.include.length)return
tgtImpSetBusy(pop,true,"Importing...")
const label=tgtImpState.plan.format_label||tgtImpState.plan.format||"Screenshot"
const osintTarget=intoProfile&&tgtImpIsOsint(tgtImpState.plan)?String(choices.target_id||""):""
bridgeCall("targets.scan_apply",[tgtImpState.plan.plan_id,choices]).then((summary)=>{
closeModal(true)
tgtImpState.plan=null
summary=summary||{}
tgtImpAttachShots(label)
if(osintTarget&&typeof LoyaToolsOsint!=="undefined"&&LoyaToolsOsint)showToast("New OSINT results wait for your review","success",undefined,{action:{label:"Review in OSINT",onClick:()=>LoyaToolsOsint.openReview(osintTarget)}})
if(intoProfile){
const targetId=choices.target_id
showToast("Scan imported into "+(tgtImpProfileName(targetId)||"the profile")+": "+tgtImpIngestSummary(summary.counts||summary),undefined,{kind:"target",id:targetId,name:tgtImpProfileName(targetId)})
return tgtKeysChanged("import").then(()=>{tgtSwitchTab("targets");profilesShowTarget(targetId);tgtImpReloadOpenForm(targetId)})
}
showToast(tgtImpToastText(summary),undefined,{kind:"target",name:(summary.targets||[])[0]||""})
return tgtKeysChanged("import").then(()=>{
tgtSwitchTab("targets")
tgtShowTargetNamed((summary.targets||[])[0])
})
}).catch((err)=>{
tgtImpSetBusy(pop,false,"Import")
tgtImpError(pop,tgtErr(err,"Import failed"))
})
}
function tgtImpListBodyHtml(targetId){
const kinds=TGT_IMP_LIST_KINDS.map(([value,label])=>`<option value="${value}">${tgtImpEsc(label)}</option>`).join("")
return `<div class="tgt-imp-list"><div class="tgt-imp-list-grid"><div class="tgt-popover-field"><label for="tgtImpListProfile">Profile</label><select id="tgtImpListProfile">${tgtImpProfileOptions(tgtState.profiles,targetId,"Choose a profile")}</select></div><div class="tgt-popover-field"><label for="tgtImpListKind">What the list holds</label><select id="tgtImpListKind">${kinds}</select></div></div><div class="tgt-imp-drop" id="tgtImpListDrop" tabindex="0" role="button" aria-label="Choose or drop a text or CSV file"><i class="icon icon-file"></i><span><b>Drop a .txt, .lst or .csv file</b> or click to choose one</span><small id="tgtImpListFileName">Up to 5 MB. A CSV file uses its first column.</small><input type="file" id="tgtImpListFile" class="hidden" accept=".txt,.lst,.csv"></div><div class="tgt-popover-field"><label for="tgtImpListText">Or paste the values, one per line</label><textarea id="tgtImpListText" class="tgt-imp-text" spellcheck="false"></textarea></div><div class="tgt-hint hidden" id="tgtImpListCsvHint">Header row: full_name, work_email, job_title, department, phone. Departments are matched by name or created.</div><div class="tgt-imp-map hidden" id="tgtImpListMap"><div class="tgt-imp-map-head"><div class="tgt-popover-field"><label for="tgtImpListSection">Records go into</label><select id="tgtImpListSection"></select></div><div class="tgt-imp-map-note" id="tgtImpListMapNote" aria-live="polite"></div></div><div class="tgt-imp-table-wrap tgt-imp-map-wrap"><table class="tgt-imp-table"><thead><tr><th>Column</th><th>First row</th><th>Field</th></tr></thead><tbody id="tgtImpListMapRows"></tbody></table></div></div><div class="tgt-imp-list-preview hidden" id="tgtImpListPreview"></div><div class="tgt-popover-error hidden" id="tgtImpListError" role="alert"></div></div>`
}
function tgtImpListError(message){
const line=tgtImpListState.card&&tgtImpListState.card.body.querySelector("#tgtImpListError")
if(!line)return
line.textContent=message||""
line.classList.toggle("hidden",!message)
}
function tgtImpListReset(){
tgtImpListState.plan=null
if(!tgtImpListState.card)return
tgtImpListState.card.body.querySelector("#tgtImpListPreview").classList.add("hidden")
tgtImpListState.card.setAction("go",{label:"Preview",disabled:false})
}
function tgtImpListStageFile(file){
if(!file)return
if(file.size>TGT_IMP_LIST_MAX){tgtImpListError("The file is larger than 5 MB.");return}
const card=tgtImpListState.card
card.setBusy(true)
tgtImpReadB64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>{
card.setBusy(false)
tgtImpListState.staged=upload.path
card.body.querySelector("#tgtImpListFileName").textContent=file.name
const kind=card.body.querySelector("#tgtImpListKind")
const isCsv=/\.csv$/i.test(file.name)
if(isCsv&&/employee|staff|people/i.test(file.name)&&!tgtImpListState.kindTouched)kind.value="employees_csv"
if(kind.value==="csv_records"){tgtImpListSyncKind();return}
tgtImpListSyncKind()
if(isCsv&&!tgtImpListState.kindTouched&&kind.value!=="employees_csv")bridgeCall("profiles.csv_columns",["",upload.path]).then((info)=>{if(tgtImpListState.card===card&&!tgtImpListState.kindTouched&&info&&(info.columns||[]).length>1){kind.value="csv_records";tgtImpListSyncKind(info)}}).catch(()=>{})
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Could not read the file."))})
}
function tgtImpListPreview(){
const card=tgtImpListState.card
const body=card.body
const targetId=body.querySelector("#tgtImpListProfile").value
const text=body.querySelector("#tgtImpListText").value
if(!targetId){tgtImpListError("Choose the profile the list goes into.");return}
if(!tgtImpListState.staged&&!text.trim()){tgtImpListError("Paste the values or choose a file first.");return}
const kind=body.querySelector("#tgtImpListKind").value
const args=[targetId,kind,tgtImpListState.staged?"":text,tgtImpListState.staged]
if(kind==="csv_records"){
const section=tgtImpListState.sections.find((item)=>item.id===tgtImpListState.section)
const mapping=tgtImpListMapping()
if(!Object.keys(mapping).length||(section&&!tgtImpMappingNamesRecord(mapping,section))){tgtImpListError(tgtImpMapNoteText(tgtImpListState.columns||{rows:0},section,tgtImpListState.fields,mapping));return}
args.push(mapping,tgtImpListState.section)
}
tgtImpListError("")
card.setBusy(true)
bridgeCall("profiles.list_import_preview",args).then((plan)=>{
card.setBusy(false)
tgtImpListState.plan=plan
tgtImpListState.targetId=targetId
const preview=body.querySelector("#tgtImpListPreview")
preview.innerHTML=`<div class="tgt-imp-summary">${tgtImpEsc(tgtImpIngestSummary(plan&&plan.counts))}</div>${tgtImpIngestNotesHtml(plan&&plan.counts)}<div class="tgt-imp-table-wrap"><table class="tgt-imp-table"><thead><tr><th>Change</th><th>Where</th><th>Value</th></tr></thead><tbody>${tgtImpIngestRowsHtml(plan)}</tbody></table></div>`
preview.classList.remove("hidden")
const ready=tgtImpIngestHasChanges(plan&&plan.counts)
card.setAction("go",{label:ready?"Add to profile":"Nothing to add",disabled:!ready})
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Could not read the list."))})
}
function tgtImpListApply(){
const card=tgtImpListState.card
const targetId=tgtImpListState.targetId
card.setBusy(true)
bridgeCall("profiles.ingest_apply",[tgtImpListState.plan.plan_id,null]).then((summary)=>{
card.close("action")
showToast("List imported into "+(tgtImpProfileName(targetId)||"the profile")+": "+tgtImpIngestSummary((summary&&summary.counts)||summary),undefined,{kind:"target",id:targetId,name:tgtImpProfileName(targetId)})
return tgtKeysChanged("import").then(()=>{tgtSwitchTab("profiles");profilesShowTarget(targetId);tgtImpReloadOpenForm(targetId)})
}).catch((err)=>{card.setBusy(false);tgtImpListError(tgtErr(err,"Import failed"))})
}
function tgtImpListMapping(){const out={};Object.keys(tgtImpListState.mapping).forEach((column)=>{if(tgtImpListState.mapping[column])out[column]=tgtImpListState.mapping[column]});return out}
function tgtImpListRenderMap(){
const card=tgtImpListState.card
if(!card)return
const body=card.body
const info=tgtImpListState.columns
const section=tgtImpListState.sections.find((item)=>item.id===tgtImpListState.section)
body.querySelector("#tgtImpListSection").innerHTML=tgtImpSectionOptions(tgtImpListState.sections,tgtImpListState.section)
body.querySelector("#tgtImpListMapRows").innerHTML=tgtImpMapRowsHtml(info?info.columns:[],info?info.sample:[],tgtImpListState.fields,tgtImpListState.mapping)
body.querySelector("#tgtImpListMapNote").textContent=tgtImpMapNoteText(info,section,tgtImpListState.fields,tgtImpListMapping())
}
function tgtImpListLoadSections(){
if(tgtImpListState.sections.length)return Promise.resolve(tgtImpListState.sections)
const load=typeof profilesLoadCatalog==="function"?profilesLoadCatalog():bridgeCall("profiles.catalog")
return Promise.resolve(load).then((catalog)=>{
tgtImpListState.sections=tgtImpRepeatableSections(catalog)
if(!tgtImpListState.section&&tgtImpListState.sections.length)tgtImpListState.section=(tgtImpListState.sections.find((section)=>section.id==="hosts")||tgtImpListState.sections[0]).id
return tgtImpListState.sections
})
}
function tgtImpListLoadFields(remap){
const section=tgtImpListState.section
if(!section){tgtImpListRenderMap();return Promise.resolve()}
return bridgeCall("profiles.mapping_fields",[section]).then((fields)=>{
if(!tgtImpListState.card||section!==tgtImpListState.section)return
tgtImpListState.fields=Array.isArray(fields)?fields:[]
if(remap)tgtImpListState.mapping=tgtImpAutoMap((tgtImpListState.columns&&tgtImpListState.columns.columns)||[],tgtImpListState.fields)
tgtImpListRenderMap()
}).catch((err)=>tgtImpListError(tgtErr(err,"Could not load the fields of this section.")))
}
function tgtImpListLoadColumns(preloaded){
const card=tgtImpListState.card
if(!card)return Promise.resolve()
const text=card.body.querySelector("#tgtImpListText").value
const token=++tgtImpListState.columnsToken
if(!tgtImpListState.staged&&!text.trim()){tgtImpListState.columns=null;return tgtImpListLoadSections().then(()=>tgtImpListRenderMap()).catch(()=>tgtImpListRenderMap())}
const columns=preloaded?Promise.resolve(preloaded):bridgeCall("profiles.csv_columns",[tgtImpListState.staged?"":text,tgtImpListState.staged])
return Promise.all([columns,tgtImpListLoadSections()]).then(([info])=>{
if(token!==tgtImpListState.columnsToken||tgtImpListState.card!==card)return
tgtImpListState.columns={columns:(info&&info.columns)||[],sample:(info&&info.sample)||[],rows:(info&&info.rows)|0}
if(!tgtImpListState.sectionTouched){const guess=tgtImpGuessSection(tgtImpListState.columns.columns,tgtImpListState.sections);if(guess)tgtImpListState.section=guess}
tgtImpListError("")
return tgtImpListLoadFields(true)
}).catch((err)=>{if(token===tgtImpListState.columnsToken)tgtImpListError(tgtErr(err,"Could not read the CSV header."))})
}
function tgtImpListSyncKind(preloaded){
const card=tgtImpListState.card
if(!card)return
const body=card.body
const kind=body.querySelector("#tgtImpListKind").value
body.querySelector("#tgtImpListCsvHint").classList.toggle("hidden",kind!=="employees_csv")
body.querySelector("#tgtImpListMap").classList.toggle("hidden",kind!=="csv_records")
if(!tgtImpListState.staged)body.querySelector("#tgtImpListFileName").textContent=kind==="csv_records"?"Up to 5 MB. The first row names the columns.":"Up to 5 MB. A CSV file uses its first column."
tgtImpListReset()
if(kind==="csv_records")tgtImpListLoadColumns(preloaded)
}
function tgtImpListMapChanged(select){
const row=select.closest("[data-column]")
if(!row)return
const column=row.dataset.column,field=select.value
if(field)Object.keys(tgtImpListState.mapping).forEach((other)=>{if(other!==column&&tgtImpListState.mapping[other]===field)delete tgtImpListState.mapping[other]})
if(field)tgtImpListState.mapping[column]=field
else delete tgtImpListState.mapping[column]
tgtImpListReset()
tgtImpListRenderMap()
}
function tgtImpOpenList(targetId,file){
tgtImpListState.plan=null
tgtImpListState.staged=""
tgtImpListState.columns=null;tgtImpListState.mapping={};tgtImpListState.fields=[];tgtImpListState.sectionTouched=false;tgtImpListState.kindTouched=false
const card=tgtImpListState.card=LoyaProfileCard.open({title:"Import a list",icon:"list",subtitle:"Addresses, domains, URLs, emails, employees or records from a CSV",size:"md",className:"tgt-imp-list-card",body:tgtImpListBodyHtml(targetId),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"go",label:"Preview",kind:"primary"}],initialFocus:targetId?"#tgtImpListKind":"#tgtImpListProfile",onAction:(id,openCard)=>{if(id==="cancel")openCard.close("action");else if(tgtImpListState.plan)tgtImpListApply();else tgtImpListPreview()},onClose:()=>{clearTimeout(tgtImpListState.columnsTimer);tgtImpListState.card=null;tgtImpListState.plan=null}})
const body=card.body
const kind=body.querySelector("#tgtImpListKind")
kind.addEventListener("change",()=>{tgtImpListState.kindTouched=true;tgtImpListSyncKind()})
body.querySelector("#tgtImpListProfile").addEventListener("change",tgtImpListReset)
body.querySelector("#tgtImpListText").addEventListener("input",()=>{
tgtImpListReset()
if(kind.value!=="csv_records")return
clearTimeout(tgtImpListState.columnsTimer)
tgtImpListState.columnsTimer=setTimeout(()=>tgtImpListLoadColumns(),400)
})
body.querySelector("#tgtImpListSection").addEventListener("change",(e)=>{tgtImpListState.section=e.target.value;tgtImpListState.sectionTouched=true;tgtImpListState.fields=[];tgtImpListReset();tgtImpListLoadFields(true)})
body.querySelector("#tgtImpListMapRows").addEventListener("change",(e)=>{if(e.target.classList.contains("tgt-imp-map-field"))tgtImpListMapChanged(e.target)})
const drop=body.querySelector("#tgtImpListDrop"),input=body.querySelector("#tgtImpListFile")
drop.addEventListener("click",()=>{input.value="";input.click()})
drop.addEventListener("keydown",(e)=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();input.value="";input.click()}})
input.addEventListener("change",()=>tgtImpListStageFile(input.files&&input.files[0]))
drop.addEventListener("dragover",(e)=>{e.preventDefault();drop.classList.add("drag-over")})
drop.addEventListener("dragleave",()=>drop.classList.remove("drag-over"))
drop.addEventListener("drop",(e)=>{e.preventDefault();e.stopPropagation();drop.classList.remove("drag-over");loyaDroppedFiles(e).then((files)=>tgtImpListStageFile(files[0])).catch((err)=>tgtImpListError(tgtErr(err,"Could not read the file.")))})
if(file)tgtImpListStageFile(file)
return card
}
function tgtImpReadHead(file){return new Promise((resolve)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||""));reader.onerror=()=>resolve("");reader.readAsText(file.slice(0,65536))})}
function tgtImpRouteFile(file){
const lower=String(file.name||"").toLowerCase()
if(!lower.endsWith(".json")&&!lower.endsWith(".csv"))return Promise.resolve(tgtImpOpen(file))
return tgtImpReadHead(file).then((head)=>{
if(tgtImpLooksLikeProfiles(file.name,head))return profilesOpenImport(file)
if(lower.endsWith(".csv")&&!tgtImpLooksLikeToolCsv(head))return tgtImpOpenList("",file)
return tgtImpOpen(file)
})
}
function tgtImpLooksLikeToolCsv(head){
const columns=String(head||"").replace(/^\ufeff/,"").split(/\r?\n/)[0].toLowerCase().split(",").map((cell)=>cell.trim().replace(/^"|"$/g,""))
return TGT_IMP_TOOL_CSV.some((wanted)=>wanted.every((name)=>columns.indexOf(name)>=0))
}
function tgtImpHasFiles(e){return loyaDropHasFiles(e)}
function tgtImpBindPageDrop(page){
if(!page||page.dataset.scanDrop)return
page.dataset.scanDrop="1"
let depth=0
const active=()=>!document.getElementById("appModalBackdrop")&&!(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())
page.addEventListener("dragenter",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();depth++;page.classList.add("tgt-drop-active")})
page.addEventListener("dragover",(e)=>{if(!tgtImpHasFiles(e)||!active())return;e.preventDefault();e.dataTransfer.dropEffect="copy"})
page.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)page.classList.remove("tgt-drop-active")})
page.addEventListener("drop",(e)=>{
depth=0;page.classList.remove("tgt-drop-active")
if(!tgtImpHasFiles(e)||!active())return
e.preventDefault()
loyaDroppedFiles(e).then((files)=>{
if(!files.length)return
if(files.length>1)showToast("Importing the first file only. Drop one file at a time.","info")
tgtImpRouteFile(files[0])
}).catch((err)=>showToast(tgtErr(err,"Could not read the dropped file."),"error"))
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={tgtImpSourceChoice,tgtImpChosenFileText,tgtImpActionLabel,tgtImpIncluded,tgtImpRowsHtml,tgtImpSummaryText,tgtImpChoices,tgtImpToastText,tgtImpServicesHtml,tgtImpIngestSummary,tgtImpIngestHasChanges,tgtImpIngestActionLabel,tgtImpIngestRowsHtml,tgtImpIngestNotesHtml,tgtImpProfileOptions,tgtImpLooksLikeProfiles,tgtImpFormatHint,tgtImpFormatOptionsHtml,tgtImpNeedsUrl,tgtImpProfileOnly,tgtImpNameKey,tgtImpSingular,tgtImpMatchScore,tgtImpAutoMap,tgtImpRepeatableSections,tgtImpGuessSection,tgtImpMappingNamesRecord,tgtImpMapNoteText,tgtImpSectionOptions,tgtImpMapRowsHtml,TGT_IMP_ELEMENTS,TGT_IMP_LIST_KINDS,TGT_IMP_FORMATS,TGT_IMP_FORMAT_GROUPS,TGT_IMP_PROFILE_ONLY,TGT_IMP_OSINT_FORMATS,TGT_IMP_SCREEN_FORMATS,tgtImpIsOsint,tgtImpWantsRaw,tgtImpWantsShots,tgtImpOsintNotes,tgtImpOsintNotesHtml,tgtImpLooksLikeToolCsv}
