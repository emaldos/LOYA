(()=>{
const FORMAT="loya-status-file"
const lockView=document.getElementById("lockView")
const statusView=document.getElementById("statusView")
const form=document.getElementById("lockForm")
const input=document.getElementById("lockPassword")
const button=document.getElementById("lockButton")
const message=document.getElementById("lockMessage")
function bytes(text){const raw=atob(text);const out=new Uint8Array(raw.length);for(let index=0;index<raw.length;index++)out[index]=raw.charCodeAt(index);return out}
function envelope(){
const data=JSON.parse(document.getElementById("statusData").textContent)
if(!data||data.format!==FORMAT||data.kdf!=="PBKDF2-SHA256"||data.cipher!=="AES-256-GCM"||!Number.isInteger(data.iterations)||data.iterations<100000)throw new Error("format")
return data
}
async function decrypt(data,password){
const material=await crypto.subtle.importKey("raw",new TextEncoder().encode(password),"PBKDF2",false,["deriveKey"])
const key=await crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt:bytes(data.salt),iterations:data.iterations},material,{name:"AES-GCM",length:256},false,["decrypt"])
const plain=await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(data.iv),additionalData:bytes(data.aad)},key,bytes(data.data))
const payload=JSON.parse(new TextDecoder().decode(plain))
if(!payload||payload.format!==FORMAT)throw new Error("format")
return payload
}
function element(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function text(value){return typeof value==="string"?value:typeof value==="number"&&isFinite(value)?String(value):""}
function key(value){return /^[a-z_]{1,20}$/.test(text(value))?text(value):""}
function list(value){return Array.isArray(value)?value:[]}
function count(value){return Number.isInteger(value)&&value>=0?value:0}
function tiles(title,rows){
const panel=element("section","panel")
panel.appendChild(element("h2","",title))
const grid=element("div","tiles")
list(rows).forEach((row)=>{
const tile=element("div","tile")
tile.dataset.key=key(row&&row.id)
tile.append(element("b","",count(row&&row.count)),element("span","",text(row&&row.label)))
grid.appendChild(tile)
})
panel.appendChild(grid)
return panel
}
function chip(label,id){
const node=element("span","chip",label)
node.dataset.key=key(id)
return node
}
function cell(className,child){
const node=element("td",className)
if(child instanceof Node)node.appendChild(child)
else node.textContent=text(child)
return node
}
function findingRow(finding){
const row=element("tr")
const score=typeof finding.cvss==="number"&&isFinite(finding.cvss)?" "+finding.cvss.toFixed(1):""
row.append(cell("number",finding.number),cell("title",finding.title),cell("",chip(text(finding.severity).replace(/^./,(letter)=>letter.toUpperCase())+score,finding.severity)),cell("",chip(text(finding.stage_label),finding.stage)),cell("",finding.status_label),cell("",finding.retest?chip(text(finding.retest_label),finding.retest):""),cell("date",finding.retest_date),cell("targets",list(finding.targets).map(text).filter(Boolean).join(", ")))
row.dataset.search=[finding.number,finding.title,finding.severity,finding.stage_label,finding.status_label,finding.retest_label].concat(list(finding.targets)).map(text).join("\n").toLowerCase()
return row
}
function reportPanel(report,stageLabels,many){
const panel=element("section","panel report")
if(many)panel.appendChild(element("h3","",text(report.title)))
else panel.appendChild(element("h2","","Findings"))
const findings=list(report.findings)
if(!findings.length){panel.appendChild(element("p","empty","No findings."));return panel}
const wrap=element("div","table-wrap")
const table=element("table")
const head=element("tr")
;["ID","Finding","Severity","Stage","Status","Retest result","Retest date","Target"].forEach((label)=>{const th=element("th","",label);th.scope="col";head.appendChild(th)})
const thead=element("thead")
thead.appendChild(head)
const body=element("tbody")
findings.forEach((finding)=>{if(finding&&typeof finding==="object")body.appendChild(findingRow(Object.assign({},finding,{stage_label:stageLabels[key(finding.stage)]||""})))})
table.append(thead,body)
wrap.appendChild(table)
panel.appendChild(wrap)
panel.appendChild(Object.assign(element("p","empty","No finding matches the search."),{hidden:true}))
return panel
}
function applySearch(query){
const words=query.toLowerCase().split(/\s+/).filter(Boolean)
statusView.querySelectorAll(".report").forEach((panel)=>{
let shown=0
panel.querySelectorAll("tbody tr").forEach((row)=>{const hit=words.every((word)=>row.dataset.search.indexOf(word)>=0);row.hidden=!hit;if(hit)shown++})
const empty=panel.querySelector("table+.empty,.table-wrap+.empty")
if(empty)empty.hidden=shown>0||!panel.querySelector("tbody tr")
})
}
function lock(){
statusView.textContent=""
statusView.hidden=true
lockView.hidden=false
input.value=""
message.textContent=""
input.focus()
}
function show(payload){
statusView.textContent=""
const head=element("header","head")
const headText=element("div","head-text")
headText.appendChild(element("h1","",text(payload.title)||"Findings status"))
headText.appendChild(element("p","",[text(payload.client),"Status of "+text(payload.generated),count(payload.total)+" finding"+(count(payload.total)===1?"":"s")].filter(Boolean).join(", ")))
const tools=element("div","tools")
const print=element("button","tool","Print")
print.type="button"
print.addEventListener("click",()=>window.print())
const close=element("button","tool","Lock")
close.type="button"
close.addEventListener("click",lock)
tools.append(print,close)
head.append(headText,tools)
statusView.appendChild(head)
statusView.appendChild(tiles("Progress by stage",payload.stages))
statusView.appendChild(tiles("Findings by severity",payload.severities))
const retest=tiles("Retest results",payload.retests)
const fixed=count((list(payload.stages).find((row)=>row&&row.id==="fixed")||{}).count)
const progress=element("div","progress")
const bar=element("progress")
bar.max=Math.max(1,count(payload.total))
bar.value=Math.min(fixed,bar.max)
bar.setAttribute("aria-label","Fixed findings")
progress.append(bar,element("span","",fixed+" of "+count(payload.total)+" findings fixed"))
retest.appendChild(progress)
statusView.appendChild(retest)
const search=element("input","search")
search.type="search"
search.placeholder="Search findings..."
search.setAttribute("aria-label","Search findings")
search.addEventListener("input",()=>applySearch(search.value))
statusView.appendChild(search)
const stageLabels={}
list(payload.stages).forEach((row)=>{if(row&&key(row.id))stageLabels[key(row.id)]=text(row.label)})
const reports=list(payload.reports).filter((report)=>report&&typeof report==="object")
reports.forEach((report)=>statusView.appendChild(reportPanel(report,stageLabels,reports.length>1)))
statusView.appendChild(element("p","foot","This file holds a snapshot. Ask your tester for a new file to see later progress."))
lockView.hidden=true
statusView.hidden=false
}
form.addEventListener("submit",async(event)=>{
event.preventDefault()
message.textContent=""
if(!window.crypto||!crypto.subtle){message.textContent="This browser cannot decrypt the file. Open it in a current version of Firefox, Chrome, Edge or Safari.";return}
button.disabled=true
button.textContent="Opening..."
try{show(await decrypt(envelope(),input.value))}
catch(error){message.textContent=error&&error.message==="format"?"This file is damaged or was made by a newer version.":"Wrong password, or the file is damaged."}
button.disabled=false
button.textContent="Open"
input.value=""
})
input.focus()
})()
