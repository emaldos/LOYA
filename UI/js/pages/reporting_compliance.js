"use strict"
var ReportCompliance=(function(){
const FRAMEWORKS=[{id:"pci_dss",label:"PCI DSS 4.0"},{id:"iso_27001",label:"ISO/IEC 27001 Annex A 2022"},{id:"nist_csf",label:"NIST CSF 2.0"},{id:"owasp_asvs",label:"OWASP ASVS 4.0.3"}]
const FRAMEWORK_IDS=FRAMEWORKS.map((framework)=>framework.id)
function escapeHtml(value){return String(value===undefined||value===null?"":value).replace(/[&<>"']/g,(character)=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[character]))}
function chosen(section){
const options=section&&section.options&&typeof section.options==="object"?section.options:{}
const value=options.frameworks
if(!Array.isArray(value))return FRAMEWORK_IDS.slice()
const wanted=new Set(value.map((item)=>String(item).trim().toLowerCase()))
return FRAMEWORK_IDS.filter((id)=>wanted.has(id))
}
function toggled(list,id,on){
const wanted=new Set(list||[])
if(on)wanted.add(id);else wanted.delete(id)
return FRAMEWORK_IDS.filter((item)=>wanted.has(item))
}
function parseCwes(value){
let text=Array.isArray(value)?value.join(" "):String(value===undefined||value===null?"":value).trim()
if(/^\d{1,5}$/.test(text))text="CWE-"+text
const found=[]
const pattern=/\bCWE\s*[-:]?\s*(\d{1,5})\b/gi
let match
while((match=pattern.exec(text))!==null){
const cwe="CWE-"+parseInt(match[1],10)
if(!found.includes(cwe))found.push(cwe)
}
return found
}
function basisText(finding){
const cwes=parseCwes(finding&&finding.cwe)
if(cwes.length)return cwes.join(", ")
return /\bA\s*\d{1,2}\s*:\s*2021\b/i.test(String(finding&&finding.owasp||""))?"OWASP category":"Category from the title, if clear"
}
function summary(findings){
const list=(findings||[]).filter(Boolean)
const withCwe=list.filter((finding)=>parseCwes(finding.cwe).length).length
return {total:list.length,withCwe:withCwe,withoutCwe:list.length-withCwe}
}
function summaryText(findings){
const counts=summary(findings)
if(!counts.total)return "No findings yet. The mapping is built from the findings when the report is exported."
const parts=[counts.withCwe+" of "+counts.total+" finding"+(counts.total===1?"":"s")+" have a CWE"]
if(counts.withoutCwe)parts.push(counts.withoutCwe+" without one map by OWASP Top 10 2021 id or a clear title keyword, or are listed as not mapped")
return parts.join("; ")+"."
}
function frameworksHtml(list){
return FRAMEWORKS.map((framework)=>`<label class="rpg-check rpc-framework"><input type="checkbox" data-framework="${escapeHtml(framework.id)}"${list.includes(framework.id)?" checked":""}><span>${escapeHtml(framework.label)}</span></label>`).join("")
}
function findingsHtml(findings,numberOf){
const list=(findings||[]).filter(Boolean)
if(!list.length)return ""
return `<div class="rpg-table-wrap"><table class="rpg-table rpc-table"><thead><tr><th>ID</th><th>Finding</th><th>Mapped from</th></tr></thead><tbody>${list.map((finding,index)=>`<tr><td class="rpg-mono">${escapeHtml(numberOf?numberOf(index):index+1)}</td><td>${escapeHtml(finding.title||"Untitled finding")}</td><td class="${parseCwes(finding.cwe).length?"rpg-mono":"rpg-dim"}">${escapeHtml(basisText(finding))}</td></tr>`).join("")}</tbody></table></div>`
}
function previewHtml(result){
const frameworks=result&&Array.isArray(result.frameworks)?result.frameworks:[]
if(!frameworks.length)return ""
return frameworks.map((framework)=>`<div class="rpc-preview-head">${escapeHtml(framework.label||framework.id)}</div>${(framework.controls||[]).length?`<div class="rpg-table-wrap"><table class="rpg-table rpc-table"><thead><tr><th>Control</th><th>Control area</th><th>Findings</th></tr></thead><tbody>${framework.controls.map((control)=>`<tr><td class="rpg-mono">${escapeHtml(control.id)}</td><td>${escapeHtml(control.title)}</td><td class="rpg-mono">${escapeHtml((control.findings||[]).join(", "))}</td></tr>`).join("")}</tbody></table></div>`:'<div class="rpg-none">No finding maps to this framework.</div>'}`).join("")
}
function mount(host,options){
if(!host)return null
const settings=options||{}
const section=settings.section||{}
const report=settings.report||{}
let list=chosen(section)
const paintPreview=()=>{
const target=host.querySelector(".rpc-preview")
if(!target||typeof settings.preview!=="function")return
if(!list.length){target.innerHTML="";return}
target.innerHTML='<div class="rpg-none">Loading the mapping...</div>'
Promise.resolve(settings.preview(list.slice())).then((result)=>{target.innerHTML=previewHtml(result)}).catch(()=>{target.innerHTML='<div class="rpg-none error">The mapping preview is not available.</div>'})
}
host.innerHTML=`<div class="rpg-gen-title">Generated on export from the CWE of each finding <span class="rpg-dim">(or its finding category when it has no CWE)</span></div>
<div class="rpc-frameworks" role="group" aria-label="Frameworks">${frameworksHtml(list)}</div>
<div class="rpc-note${list.length?"":" rpc-warn"}">${list.length?escapeHtml(summaryText(report.findings)):"Choose at least one framework, or the section only prints a note."}</div>
${findingsHtml(report.findings,settings.numberOf)}
<div class="rpc-preview"></div>
<div class="rpc-disclaimer">Control ids with short titles in our own wording, for orientation. The standard itself is the authority.</div>`
host.querySelectorAll("input[data-framework]").forEach((box)=>box.addEventListener("change",()=>{
list=toggled(list,box.getAttribute("data-framework"),box.checked)
const note=host.querySelector(".rpc-note")
if(note){note.classList.toggle("rpc-warn",!list.length);note.textContent=list.length?summaryText(report.findings):"Choose at least one framework, or the section only prints a note."}
if(typeof settings.onChange==="function")settings.onChange(list.slice())
paintPreview()
}))
paintPreview()
return {chosen:()=>list.slice()}
}
return {FRAMEWORKS:FRAMEWORKS,mount:mount,_pure:{chosen:chosen,toggled:toggled,parseCwes:parseCwes,basisText:basisText,summary:summary,summaryText:summaryText,previewHtml:previewHtml,escapeHtml:escapeHtml}}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=ReportCompliance
if(typeof window!=="undefined")window.ReportCompliance=ReportCompliance
