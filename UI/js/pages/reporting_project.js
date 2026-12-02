(function(root){
const REPORTING_PROJECT_COLORS=["blue","green","amber","red","violet","teal","grey"]
const REPORTING_PROJECT_RUNS_LIMIT=50
const REPORTING_PROJECT_EVIDENCE_LIMIT=200
const REPORTING_PROJECT_KIND_LABELS={command:"Command",recording:"Recording",text:"Text",image:"Screenshot"}
const REPORTING_PROJECT_RICH_FIELDS=["description","impact","steps","remediation"]
function reportingProjectEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function reportingProjectColor(color){return REPORTING_PROJECT_COLORS.indexOf(color)>=0?color:"blue"}
function reportingProjectChipHtml(project,options){
if(!project||!project.uid)return ""
options=options||{}
const name=String(project.name||"Project")
const state=project.archived?'<span class="pj-rpt-chip-state">Archived</span>':""
return '<button type="button" class="pj-rpt-chip'+(options.compact?" pj-rpt-chip-compact":"")+'" data-color="'+reportingProjectColor(project.color)+'" data-act="'+reportingProjectEscape(options.act||"project")+'" data-project-id="'+reportingProjectEscape(project.id===undefined||project.id===null?"":project.id)+'" tabindex="'+(options.tabindex===undefined?"0":options.tabindex)+'" title="Project '+reportingProjectEscape(name)+'. Open it"><span class="pj-rpt-dot" aria-hidden="true"></span><span class="pj-rpt-chip-name">'+reportingProjectEscape(name)+'</span>'+state+'</button>'
}
function reportingProjectOptions(projects,workspaceId,selectedId){
const wanted=String(selectedId===undefined||selectedId===null?"":selectedId)
return (projects||[]).filter((project)=>project&&!project.archived&&String(project.workspace_id||"")===String(workspaceId||"")).map((project)=>({id:String(project.id),name:String(project.name||"Project"),client:String(project.client||""),selected:String(project.id)===wanted}))
}
function reportingProjectFillChoices(targets,tickedIds,defaultTargetId,hasProject){
const ticked=new Set((tickedIds||[]).map(String))
const options=(targets||[]).filter((target)=>ticked.has(String(target.target_id))).map((target)=>({value:String(target.target_id),label:String(target.name||target.target_id)+(String(target.target_id)===String(defaultTargetId||"")?" (default)":"")}))
let value=""
if(hasProject){
if(options.some((option)=>option.value===String(defaultTargetId||"")))value=String(defaultTargetId)
else if(options.length)value=options[0].value
}
return {options:options.concat([{value:"",label:"Do not fill"}]),value}
}
function reportingProjectCreatePayload(base,state){
const payload=Object.assign({},base||{})
state=state||{}
if(state.projectId)payload.project_id=Number(state.projectId)
const ids=(state.targetIds||[]).map(String).filter(Boolean)
if(ids.length)payload.target_ids=ids
if(state.fillFrom&&ids.indexOf(String(state.fillFrom))>=0)payload.fill_from=String(state.fillFrom)
return payload
}
function reportingProjectValueText(value){
if(Array.isArray(value))return value.map((item)=>String(item===undefined||item===null?"":item).trim()).filter(Boolean).join("\n")
return String(value===undefined||value===null?"":value).trim()
}
function reportingProjectFillRows(preview){
return ((preview&&preview.rows)||[]).filter((row)=>row&&row.key).map((row)=>({key:String(row.key),label:String(row.label||row.key),current:reportingProjectValueText(row.current),proposed:reportingProjectValueText(row.proposed),source:String(row.source||""),ticked:!!row.ticked,value:row.proposed}))
}
function reportingProjectFillValues(preview,tickedKeys){
const keys=new Set((tickedKeys||[]).map(String))
const out={}
reportingProjectFillRows(preview).forEach((row)=>{if(keys.has(row.key))out[row.key]=Array.isArray(row.value)?row.value.slice():row.value})
if(preview&&preview.profile_fields&&typeof preview.profile_fields==="object")out.profile_fields=Object.assign({},preview.profile_fields)
if(preview&&preview.profile_source&&typeof preview.profile_source==="object")out.profile_source=Object.assign({},preview.profile_source)
if(preview&&preview.project&&preview.project.uid)out.project=Object.assign({},preview.project)
return out
}
function reportingProjectUsedEvidence(report){
const out=new Set()
const scan=(html)=>{const pattern=/data-evidence="([^"]+)"/g;let match;while((match=pattern.exec(String(html||""))))out.add(match[1])}
;((report&&report.sections)||[]).forEach((section)=>scan(section.content))
;((report&&report.findings)||[]).forEach((finding)=>{
REPORTING_PROJECT_RICH_FIELDS.forEach((key)=>scan(finding[key]))
;(finding.evidence||[]).forEach((item)=>{if(item&&item.evidence_uid)out.add(item.evidence_uid)})
})
return out
}
function reportingProjectEvidenceOrder(list,used){
const placed=used instanceof Set?used:new Set(used||[])
const stamp=(item)=>String(item.created_at||item.started_at||"")
const rows=(list||[]).filter(Boolean).map((item)=>Object.assign({},item,{placed:placed.has(item.uid)}))
const fresh=rows.filter((item)=>!item.placed).sort((a,b)=>stamp(b).localeCompare(stamp(a)))
const done=rows.filter((item)=>item.placed).sort((a,b)=>stamp(b).localeCompare(stamp(a)))
return fresh.concat(done)
}
function reportingProjectWhen(iso){
const text=String(iso||"")
return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(text)?text.slice(0,16).replace("T"," "):text
}
function reportingProjectRunRow(run){
run=run||{}
const exit=run.exit_code===undefined||run.exit_code===null||run.exit_code===""?"":"exit "+run.exit_code
return {key:String(run.job_key||""),command:String(run.command||""),state:[String(run.state||""),exit].filter(Boolean).join(", "),when:reportingProjectWhen(run.started_at||run.ended_at),target:String(run.target_name||""),chain:String(run.chain_name||"")}
}
function reportingProjectFillTargets(report){
const workspace=String((report&&report.profile_id)||"")
return ((report&&report.targets)||[]).filter((link)=>link&&link.target_id&&link.state!=="removed"&&(!workspace||String(link.profile_id||"")===workspace)).map((link)=>({target_id:String(link.target_id),name:String(link.name||link.target_id)}))
}
function reportingProjectFillDefault(report,targets,project){
const ids=(targets||[]).map((target)=>target.target_id)
const source=report&&report.meta&&report.meta.profile_source
if(source&&ids.indexOf(String(source.target_id))>=0)return String(source.target_id)
if(project&&ids.indexOf(String(project.default_target_id||""))>=0)return String(project.default_target_id)
return ids.length?ids[0]:""
}
const pure={escape:reportingProjectEscape,color:reportingProjectColor,chipHtml:reportingProjectChipHtml,projectOptions:reportingProjectOptions,fillChoices:reportingProjectFillChoices,createPayload:reportingProjectCreatePayload,valueText:reportingProjectValueText,fillRows:reportingProjectFillRows,fillValues:reportingProjectFillValues,usedEvidence:reportingProjectUsedEvidence,evidenceOrder:reportingProjectEvidenceOrder,runRow:reportingProjectRunRow,fillTargets:reportingProjectFillTargets,fillDefault:reportingProjectFillDefault,when:reportingProjectWhen,activityTableHtml:reportingProjectActivityTableHtml}
if(typeof module!=="undefined"&&module.exports)module.exports=pure
if(typeof document==="undefined")return
function reportingProjectHas(path){
const target=typeof bridgeResolve==="function"?bridgeResolve(path):null
return !!(target&&typeof target.fn==="function")
}
function reportingProjectCall(path,args){return bridgeCall(path,args||[])}
function reportingProjectToast(message,isError,place){if(typeof showToast==="function")showToast(message,isError?"error":undefined,place)}
function reportingProjectError(error,fallback){return error&&error.message?String(error.message):fallback}
function reportingProjectReport(){try{return root.Reporting&&typeof root.Reporting.current==="function"?root.Reporting.current():null}catch(error){return null}}
function reportingProjectRefresh(){if(root.Reporting&&typeof root.Reporting.refresh==="function")return Promise.resolve(root.Reporting.refresh()).catch(()=>{})
return Promise.resolve()}
function reportingProjectFlush(){if(root.Reporting&&typeof root.Reporting.flush==="function")return Promise.resolve(root.Reporting.flush())
return Promise.resolve(true)}
function reportingProjectOpenProject(projectId){
if(root.LoyaProjects&&typeof root.LoyaProjects.open==="function")return root.LoyaProjects.open(Number(projectId))
reportingProjectToast("The Projects page is not available in this build.",true)
}
function reportingProjectOf(report){
if(!report||!report.uid||!reportingProjectHas("projects.of_item"))return Promise.resolve(null)
return reportingProjectCall("projects.of_item",["report",report.uid]).then((rows)=>Array.isArray(rows)&&rows.length?rows[0]:null).catch(()=>null)
}
function reportingProjectView(summary){
if(!summary||!reportingProjectHas("projects.get"))return Promise.resolve(summary)
return reportingProjectCall("projects.get",[summary.id]).catch(()=>summary)
}
function reportingProjectCard(options){
if(root.LoyaProfileCard&&typeof root.LoyaProfileCard.open==="function")return root.LoyaProfileCard.open(options)
reportingProjectToast("Cards are not available in this build.",true)
return null
}
function reportingProjectMount(host,report){
if(!host)return
host.innerHTML=""
if(!report)return
const block=document.createElement("div")
block.className="pj-rpt-block"
host.appendChild(block)
const state={report,project:null,view:null}
const fillLabel=report.meta&&report.meta.profile_source&&report.meta.profile_source.target_id?"Update from profile":"Fill from profile"
const paintHead=()=>{
const chip=state.project?reportingProjectChipHtml(state.project,{act:"pj-open"}):'<span class="pj-rpt-dim">No project</span>'
block.innerHTML='<div class="pj-rpt-head"><span class="pj-rpt-title">Project</span>'+chip+'<span class="pj-rpt-spacer"></span><button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="fill" title="Fill client, dates and scope from a target profile"><i class="icon icon-target"></i><span>'+fillLabel+'</span></button><button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="findings" title="Turn findings recorded on the linked target profiles into draft findings"><i class="icon icon-add"></i><span>Import findings from profiles</span></button>'+(state.project?'<button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="activity" title="Insert a table of the runs, chains, evidence and scope overrides of this project"><i class="icon icon-add"></i><span>Testing activity</span></button>':"")+'</div>'+(state.project?'<div class="pj-rpt-section"><div class="pj-rpt-section-head"><span>Evidence from this project</span><button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="reload" title="Reload"><i class="icon icon-refresh"></i></button></div><div class="pj-rpt-list" data-pj-list="evidence"><div class="pj-rpt-dim">Loading...</div></div></div><div class="pj-rpt-section"><div class="pj-rpt-section-head"><span>Runs in this project</span></div><div class="pj-rpt-list" data-pj-list="runs"><div class="pj-rpt-dim">Loading...</div></div></div>':'<div class="pj-rpt-hint">Link this report to a project on the Projects page to see its evidence and runs here.</div>')
}
const evidenceHost=()=>block.querySelector('[data-pj-list="evidence"]')
const runsHost=()=>block.querySelector('[data-pj-list="runs"]')
const loadEvidence=()=>{
const listHost=evidenceHost()
if(!listHost||!state.project)return Promise.resolve()
return reportingProjectCall("evidence.list",[{project_uid:state.project.uid,limit:REPORTING_PROJECT_EVIDENCE_LIMIT}]).then((rows)=>{
if(!block.isConnected)return
const current=reportingProjectReport()||state.report
const ordered=reportingProjectEvidenceOrder(rows,reportingProjectUsedEvidence(current))
state.evidence=ordered
listHost.innerHTML=ordered.length?ordered.map((item)=>'<div class="pj-rpt-row" data-id="'+reportingProjectEscape(item.id)+'"><span class="pj-rpt-kind">'+reportingProjectEscape(REPORTING_PROJECT_KIND_LABELS[item.kind]||"Evidence")+'</span><span class="pj-rpt-row-main"><span class="pj-rpt-row-title">'+reportingProjectEscape(item.title||item.command||"Untitled")+'</span><span class="pj-rpt-row-meta">'+reportingProjectEscape([item.target,reportingProjectWhen(item.started_at||item.created_at)].filter(Boolean).join(" · "))+'</span></span>'+(item.placed?'<span class="pj-rpt-badge">In report</span>':'<span class="pj-rpt-badge pj-rpt-badge-new">New</span>')+'<button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="insert">Insert as figure</button><button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="attach">Add to finding</button></div>').join(""):'<div class="pj-rpt-dim">No evidence from this project yet. Use "Save for report" or record a session in a terminal tab bound to the project.</div>'
}).catch((error)=>{if(block.isConnected)listHost.innerHTML='<div class="pj-rpt-dim">'+reportingProjectEscape(reportingProjectError(error,"Could not load the evidence."))+'</div>'})
}
const loadRuns=()=>{
const listHost=runsHost()
if(!listHost||!state.project)return Promise.resolve()
if(!reportingProjectHas("projects.runs")){listHost.innerHTML='<div class="pj-rpt-dim">Runs are not available in this build.</div>';return Promise.resolve()}
return reportingProjectCall("projects.runs",[state.project.id,REPORTING_PROJECT_RUNS_LIMIT]).then((rows)=>{
if(!block.isConnected)return
state.runs=Array.isArray(rows)?rows:[]
listHost.innerHTML=state.runs.length?state.runs.map((run)=>{const row=reportingProjectRunRow(run);return '<div class="pj-rpt-row" data-key="'+reportingProjectEscape(row.key)+'"><span class="pj-rpt-row-main"><code class="pj-rpt-cmd">'+reportingProjectEscape(row.command||"(no command)")+'</code><span class="pj-rpt-row-meta">'+reportingProjectEscape([row.state,row.target,row.chain,row.when].filter(Boolean).join(" · "))+'</span></span><button type="button" class="rpg-btn rpg-btn-sm" data-pj-act="save-run">Save as evidence</button></div>'}).join(""):'<div class="pj-rpt-dim">Bind a terminal tab to this project to see its runs here.</div>'
}).catch((error)=>{if(block.isConnected)listHost.innerHTML='<div class="pj-rpt-dim">'+reportingProjectEscape(reportingProjectError(error,"Could not load the runs."))+'</div>'})
}
paintHead()
reportingProjectOf(report).then((summary)=>{
if(!block.isConnected||!summary)return
state.project=summary
paintHead()
loadEvidence();loadRuns()
reportingProjectView(summary).then((view)=>{state.view=view||summary})
})
block.addEventListener("click",(event)=>{
const button=event.target.closest("[data-pj-act],[data-act='pj-open']")
if(!button||!block.contains(button))return
const action=button.dataset.pjAct||"open"
const current=reportingProjectReport()||state.report
if(action==="open")return reportingProjectOpenProject(button.dataset.projectId)
if(action==="fill")return reportingProjectFillFromProfile(current,{project:state.view||state.project})
if(action==="findings")return reportingProjectImportFindings(current)
if(action==="reload"){loadEvidence();loadRuns();return}
if(action==="activity"&&state.project)return reportingProjectInsertActivity(current,state.project,button.getBoundingClientRect())
const row=button.closest(".pj-rpt-row")
if(action==="insert"||action==="attach"){
const item=(state.evidence||[]).find((entry)=>String(entry.id)===String(row&&row.dataset.id))
if(!item)return
const rect=button.getBoundingClientRect()
return action==="insert"?reportingProjectInsertFigure(current,item,rect).then((done)=>{if(done)loadEvidence()}):reportingProjectAttach(current,item,rect).then((done)=>{if(done)loadEvidence()})
}
if(action==="save-run"){
const run=(state.runs||[]).find((entry)=>String(entry.job_key)===String(row&&row.dataset.key))
if(!run)return
return reportingProjectSaveRun(run,row,button).then((saved)=>{if(saved)loadEvidence()})
}
})
}
function reportingProjectActivityTableHtml(rows){
const body=(rows||[]).map((row)=>"<tr><td>"+reportingProjectEscape(reportingProjectWhen(row.when)||row.when||"")+"</td><td>"+reportingProjectEscape(row.kind||"")+"</td><td>"+reportingProjectEscape(row.what||"")+"</td><td>"+reportingProjectEscape(row.detail||"")+"</td></tr>").join("")
return "<h3>Testing activity</h3><table><thead><tr><th>When</th><th>Kind</th><th>What</th><th>Detail</th></tr></thead><tbody>"+(body||'<tr><td colspan="4">No recorded activity.</td></tr>')+"</tbody></table>"
}
function reportingProjectInsertActivity(report,project,rect){
const sections=((report&&report.sections)||[]).filter((section)=>section&&section.id)
if(!sections.length){reportingProjectToast("This report has no section to insert into.",true);return Promise.resolve(false)}
if(!reportingProjectHas("projects.activity_table")){reportingProjectToast("Testing activity is not available in this build.",true);return Promise.resolve(false)}
return new Promise((resolve)=>{
reportingProjectMenu(sections.map((section)=>({label:section.title||"Untitled section",fn:()=>{
reportingProjectFlush().then(()=>reportingProjectCall("projects.activity_table",[project.id])).then((rows)=>{
const fresh=(reportingProjectReport()||report).sections.find((entry)=>entry.id===section.id)||section
return reportingProjectCall("reports.section_update",[section.id,{content:String(fresh.content||"")+reportingProjectActivityTableHtml(rows)}])
}).then(()=>reportingProjectRefresh()).then(()=>{reportingProjectToast("Testing activity inserted into "+(section.title||"the section"));resolve(true)}).catch((error)=>{reportingProjectToast(reportingProjectError(error,"Could not insert the testing activity"),true);resolve(false)})
}})),rect)
})
}
function reportingProjectMenu(items,rect){
if(typeof openContextMenu!=="function"){reportingProjectToast("Menus are not available in this build.",true);return}
openContextMenu(items,Math.round(rect.left),Math.round(rect.bottom+4))
}
function reportingProjectInsertFigure(report,item,rect){
const sections=((report&&report.sections)||[]).filter((section)=>section&&section.id)
if(!sections.length){reportingProjectToast("This report has no section to insert into.",true);return Promise.resolve(false)}
return new Promise((resolve)=>{
reportingProjectMenu(sections.map((section)=>({label:section.title||"Untitled section",fn:()=>{
reportingProjectFlush().then(()=>reportingProjectCall("evidence.get",[item.id])).then((full)=>{
const figure=root.ReportCore&&typeof root.ReportCore.evidenceFigureHtml==="function"?root.ReportCore.evidenceFigureHtml(full):""
if(!figure)throw new Error("The figure could not be built.")
const fresh=(reportingProjectReport()||report).sections.find((entry)=>entry.id===section.id)||section
return reportingProjectCall("reports.section_update",[section.id,{content:String(fresh.content||"")+figure}])
}).then(()=>reportingProjectRefresh()).then(()=>{reportingProjectToast("Inserted into "+(section.title||"the section"));resolve(true)}).catch((error)=>{reportingProjectToast(reportingProjectError(error,"Could not insert the evidence"),true);resolve(false)})
}})),rect)
})
}
function reportingProjectAttach(report,item,rect){
const findings=((report&&report.findings)||[]).filter((finding)=>finding&&finding.id)
if(!findings.length){reportingProjectToast("This report has no finding yet.",true);return Promise.resolve(false)}
return new Promise((resolve)=>{
reportingProjectMenu(findings.map((finding)=>({label:finding.title||"Untitled finding",fn:()=>{
reportingProjectFlush().then(()=>reportingProjectCall("reports.finding_get",[finding.id])).then((fresh)=>{
const evidence=Array.isArray(fresh&&fresh.evidence)?fresh.evidence:[]
if(evidence.some((entry)=>entry&&entry.evidence_uid===item.uid))return fresh
return reportingProjectCall("reports.finding_update",[finding.id,{evidence:evidence.concat([{evidence_uid:item.uid,asset_uid:"",caption:item.title||""}])}])
}).then(()=>reportingProjectRefresh()).then(()=>{reportingProjectToast("Added to "+(finding.title||"the finding"));resolve(true)}).catch((error)=>{reportingProjectToast(reportingProjectError(error,"Could not attach the evidence"),true);resolve(false)})
}})),rect)
})
}
function reportingProjectSaveRun(run,row,button){
if(!root.ReportEvidence||typeof root.ReportEvidence.saveJobFromList!=="function"){reportingProjectToast("Evidence saving is not available in this build.",true);return Promise.resolve(null)}
button.disabled=true
return Promise.resolve(root.ReportEvidence.saveJobFromList(run)).then((saved)=>{
const gone=!saved||!String(saved.content||"").trim()
if(gone){
const note=document.createElement("span")
note.className="pj-rpt-dim"
note.textContent="Output no longer available"
button.replaceWith(note)
return saved
}
button.disabled=false
return saved
}).catch(()=>{button.disabled=false;return null})
}
function reportingProjectFillTargetsFor(report){
const linked=reportingProjectFillTargets(report)
if(linked.length||!reportingProjectHas("reports.targets_available"))return Promise.resolve(linked)
return reportingProjectCall("reports.targets_available",[]).then((rows)=>(rows||[]).filter((row)=>!report.profile_id||String(row.profile_id)===String(report.profile_id)).map((row)=>({target_id:String(row.target_id),name:String(row.name||row.target_id)}))).catch(()=>[])
}
function reportingProjectFillRowHtml(row){
return '<label class="pj-fill-row"><input type="checkbox" data-key="'+reportingProjectEscape(row.key)+'"'+(row.ticked?" checked":"")+'><span class="pj-fill-label">'+reportingProjectEscape(row.label)+'</span><span class="pj-fill-values"><span class="pj-fill-current" title="Now">'+(row.current?reportingProjectEscape(row.current):'<span class="pj-rpt-dim">Empty</span>')+'</span><i class="icon icon-arrow-right" aria-hidden="true"></i><span class="pj-fill-proposed" title="From the profile">'+reportingProjectEscape(row.proposed)+'</span></span><span class="pj-fill-source">'+reportingProjectEscape(row.source)+'</span></label>'
}
function reportingProjectApplyMeta(report,values){
if(root.Reporting&&typeof root.Reporting.applyMeta==="function")return Promise.resolve(root.Reporting.applyMeta(values,"fill from profile"))
return reportingProjectCall("reports.update",[report.id,{meta:values}]).then(()=>reportingProjectRefresh())
}
function reportingProjectFillFromProfile(report,options){
options=options||{}
if(!report)return Promise.resolve(null)
if(!reportingProjectHas("reports.profile_fill_preview")){reportingProjectToast("Fill from profile is not available in this build.",true);return Promise.resolve(null)}
return reportingProjectFillTargetsFor(report).then((targets)=>{
if(!targets.length){reportingProjectToast("Link a target profile of this workspace to the report first.",true);return null}
let preview=null,targetId=options.targetId||reportingProjectFillDefault(report,targets,options.project)
const card=reportingProjectCard({title:"Fill from profile",icon:"target",subtitle:"Rows that are empty in the report are ticked. Nothing is written until you apply.",size:"lg",className:"pj-fill-card",body:'<div class="pj-fill-head"><label class="pj-fill-pick"><span>Profile</span><select class="rpg-select" data-pj-fill-target>'+targets.map((target)=>'<option value="'+reportingProjectEscape(target.target_id)+'"'+(target.target_id===targetId?" selected":"")+'>'+reportingProjectEscape(target.name)+'</option>').join("")+'</select></label></div><div class="pj-fill-rows" data-pj-fill-rows><div class="pj-rpt-dim">Loading...</div></div>',actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"apply",label:"Apply",kind:"primary",disabled:true}],onAction:(id,opened)=>{
if(id==="cancel"){opened.close("action");return}
if(id!=="apply"||!preview)return
const keys=Array.from(opened.body.querySelectorAll("[data-key]")).filter((box)=>box.checked).map((box)=>box.dataset.key)
opened.setBusy(true)
reportingProjectApplyMeta(report,reportingProjectFillValues(preview,keys)).then(()=>{opened.close("action");reportingProjectToast(keys.length?"Filled "+keys.length+" field"+(keys.length===1?"":"s")+" from the profile":"Profile snapshot updated")}).catch((error)=>{opened.setBusy(false);reportingProjectToast(reportingProjectError(error,"Could not fill the report"),true)})
}})
if(!card)return null
const rowsHost=card.body.querySelector("[data-pj-fill-rows]")
const load=()=>{
preview=null
card.setAction("apply",{disabled:true})
rowsHost.innerHTML='<div class="pj-rpt-dim">Loading...</div>'
return reportingProjectCall("reports.profile_fill_preview",[report.id,targetId]).then((result)=>{
preview=result||{rows:[]}
const rows=reportingProjectFillRows(preview)
rowsHost.innerHTML=rows.length?rows.map(reportingProjectFillRowHtml).join(""):'<div class="pj-rpt-dim">The report already matches this profile. Apply still refreshes the profile snapshot used by the placeholders.</div>'
card.setAction("apply",{disabled:false})
}).catch((error)=>{rowsHost.innerHTML='<div class="pj-rpt-dim">'+reportingProjectEscape(reportingProjectError(error,"Could not read the profile."))+'</div>'})
}
card.body.querySelector("[data-pj-fill-target]").addEventListener("change",(event)=>{targetId=event.target.value;load()})
load()
return card
})
}
function reportingProjectFindingRowHtml(item){
return '<label class="pj-fill-row pj-fill-row-finding'+(item.imported?" pj-fill-row-off":"")+'"><input type="checkbox" data-target="'+reportingProjectEscape(item.target_id)+'" data-record="'+reportingProjectEscape(item.record_id)+'"'+(item.imported?" disabled":" checked")+'><span class="pj-rpt-sev" data-severity="'+reportingProjectEscape(item.severity)+'">'+reportingProjectEscape(item.severity)+'</span><span class="pj-fill-label">'+reportingProjectEscape(item.title)+'</span><span class="pj-fill-source">'+reportingProjectEscape([item.target_name,item.imported?"already imported":""].filter(Boolean).join(" · "))+'</span></label>'
}
function reportingProjectImportFindings(report){
if(!report)return Promise.resolve(null)
if(!reportingProjectHas("reports.profile_findings")){reportingProjectToast("Importing profile findings is not available in this build.",true);return Promise.resolve(null)}
return reportingProjectCall("reports.profile_findings",[report.id]).then((items)=>{
items=Array.isArray(items)?items:[]
const card=reportingProjectCard({title:"Import findings from profiles",icon:"add",subtitle:"Findings recorded on the linked target profiles that are not linked to another report.",size:"lg",className:"pj-fill-card",body:(items.length?'<div class="pj-fill-rows">'+items.map(reportingProjectFindingRowHtml).join("")+'</div><label class="pj-fill-option"><input type="checkbox" data-pj-write-back checked><span>Write the link back to the profile</span></label>':'<div class="pj-rpt-dim">No profile findings to import. Record findings on the linked target profiles first.</div>'),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"import",label:"Import",kind:"primary",disabled:!items.some((item)=>!item.imported)}],onAction:(id,opened)=>{
if(id==="cancel"){opened.close("action");return}
if(id!=="import")return
const picked=Array.from(opened.body.querySelectorAll("input[data-record]")).filter((box)=>box.checked&&!box.disabled).map((box)=>({target_id:box.dataset.target,record_id:box.dataset.record}))
if(!picked.length){reportingProjectToast("Tick at least one finding",true);return}
const writeBack=!!(opened.body.querySelector("[data-pj-write-back]")||{}).checked
opened.setBusy(true)
reportingProjectFlush().then(()=>reportingProjectCall("reports.profile_findings_import",[report.id,picked,writeBack])).then((result)=>{
opened.close("action")
const created=Number(result&&result.created)||0
reportingProjectToast("Imported "+created+" finding"+(created===1?"":"s")+(writeBack&&result&&result.failed&&result.failed.length?", "+result.failed.length+" link"+(result.failed.length===1?"":"s")+" could not be written back":""),!!(result&&result.failed&&result.failed.length))
return reportingProjectRefresh()
}).catch((error)=>{opened.setBusy(false);reportingProjectToast(reportingProjectError(error,"Could not import the findings"),true)})
}})
return card
}).catch((error)=>{reportingProjectToast(reportingProjectError(error,"Could not read the profile findings"),true);return null})
}
function reportingProjectNewFieldsHtml(){
return '<div class="rpg-field"><span class="rpg-field-label">Project</span><select class="rpg-select" id="rpgNewProject"><option value="">None</option></select></div><div class="rpg-field rpg-span2 pj-rpt-new-targets"><span class="rpg-field-label">Targets</span><div class="pj-rpt-targets" id="rpgNewTargets"><span class="pj-rpt-dim">Choose a workspace first.</span></div></div><div class="rpg-field rpg-span2"><span class="rpg-field-label">Fill details from</span><div class="pj-rpt-fill-line"><select class="rpg-select" id="rpgNewFillFrom"><option value="">Do not fill</option></select><span class="pj-rpt-dim">Fills client, dates and scope</span></div></div>'
}
function reportingProjectWireNew(body,options){
options=options||{}
const state={projects:[],projectId:options.projectId?String(options.projectId):"",targets:[],ticked:new Set((options.targetIds||[]).map(String)),defaultTargetId:"",picking:false,workspace:"",activeWorkspace:"",seq:0}
const projectSelect=body.querySelector("#rpgNewProject"),targetsHost=body.querySelector("#rpgNewTargets"),fillSelect=body.querySelector("#rpgNewFillFrom"),workspaceSelect=body.querySelector("#rpgNewProfile"),clientInput=body.querySelector("#rpgNewClient")
const project=()=>state.projects.find((entry)=>String(entry.id)===state.projectId)||null
const paintFill=()=>{
const choice=reportingProjectFillChoices(state.targets,Array.from(state.ticked),state.defaultTargetId,!!state.projectId)
const keep=fillSelect.dataset.touched?fillSelect.value:choice.value
fillSelect.innerHTML=choice.options.map((option)=>'<option value="'+reportingProjectEscape(option.value)+'">'+reportingProjectEscape(option.label)+'</option>').join("")
fillSelect.value=choice.options.some((option)=>option.value===keep)?keep:choice.value
}
const paintTargets=()=>{
if(!state.workspace){targetsHost.innerHTML='<span class="pj-rpt-dim">Choose a workspace first.</span>';paintFill();return}
const boxes=state.targets.map((target)=>'<label class="pj-rpt-target"><input type="checkbox" data-target="'+reportingProjectEscape(target.target_id)+'"'+(state.ticked.has(String(target.target_id))?" checked":"")+'><span>'+reportingProjectEscape(target.name)+'</span></label>').join("")
const pick=state.projectId?"":'<button type="button" class="rpg-btn rpg-btn-sm" data-pj-pick>'+(state.picking?"Hide targets":"Pick targets...")+'</button>'
targetsHost.innerHTML=(boxes||(state.projectId?'<span class="pj-rpt-dim">This project has no targets yet.</span>':state.picking?'<span class="pj-rpt-dim">No profiles in this workspace.</span>':""))+pick
paintFill()
}
const loadTargets=()=>{
const seq=++state.seq
if(state.projectId){
if(!reportingProjectHas("projects.overview")){state.targets=[];paintTargets();return Promise.resolve()}
return reportingProjectCall("projects.overview",[Number(state.projectId)]).then((overview)=>{
if(seq!==state.seq)return
state.targets=((overview&&overview.targets)||[]).filter((target)=>target&&target.target_id&&(target.state||"ok")==="ok").map((target)=>({target_id:String(target.target_id),name:String(target.name||target.target_id)}))
state.defaultTargetId=String((overview&&overview.project&&overview.project.default_target_id)||(((overview&&overview.targets)||[]).find((target)=>target&&target.default)||{}).target_id||"")
if(!options.targetIds||String(options.projectId)!==state.projectId)state.ticked=new Set(state.targets.map((target)=>target.target_id))
paintTargets()
}).catch(()=>{if(seq===state.seq){state.targets=[];paintTargets()}})
}
state.defaultTargetId=""
if(!state.picking&&!state.ticked.size){state.targets=[];paintTargets();return Promise.resolve()}
return reportingProjectCall("reports.targets_available",[]).then((rows)=>{
if(seq!==state.seq)return
state.targets=(rows||[]).filter((row)=>String(row.profile_id)===state.workspace).map((row)=>({target_id:String(row.target_id),name:String(row.name||row.target_id)}))
paintTargets()
}).catch(()=>{if(seq===state.seq){state.targets=[];paintTargets()}})
}
const paintProjects=()=>{
const choices=reportingProjectOptions(state.projects,state.workspace,state.projectId)
if(!choices.some((choice)=>choice.selected))state.projectId=""
projectSelect.innerHTML='<option value="">None</option>'+choices.map((choice)=>'<option value="'+reportingProjectEscape(choice.id)+'"'+(choice.selected?" selected":"")+'>'+reportingProjectEscape(choice.name)+'</option>').join("")
projectSelect.disabled=!choices.length
}
const ready=(reportingProjectHas("projects.list")?reportingProjectCall("projects.list",[false,true]).catch(()=>[]):Promise.resolve([])).then((rows)=>{state.projects=Array.isArray(rows)?rows:[];return state.projects})
const workspaceChanged=(activeWorkspace)=>{
if(activeWorkspace!==undefined)state.activeWorkspace=String(activeWorkspace||"")
state.workspace=String((workspaceSelect&&workspaceSelect.value)||state.activeWorkspace||"")
paintProjects()
return loadTargets()
}
projectSelect.addEventListener("change",()=>{
state.projectId=projectSelect.value
state.picking=false
state.ticked=new Set()
fillSelect.dataset.touched=""
const chosen=project()
if(chosen&&clientInput&&!clientInput.value.trim()&&chosen.client)clientInput.value=chosen.client
if(chosen&&workspaceSelect&&!workspaceSelect.value&&Array.from(workspaceSelect.options).some((option)=>option.value===String(chosen.workspace_id))){
workspaceSelect.value=String(chosen.workspace_id)
state.syncing=true
workspaceSelect.dispatchEvent(new Event("change"))
state.syncing=false
state.workspace=String(chosen.workspace_id)
}
loadTargets()
})
targetsHost.addEventListener("change",(event)=>{
const box=event.target.closest("input[data-target]")
if(!box)return
if(box.checked)state.ticked.add(box.dataset.target)
else state.ticked.delete(box.dataset.target)
paintFill()
})
targetsHost.addEventListener("click",(event)=>{
if(!event.target.closest("[data-pj-pick]"))return
state.picking=!state.picking
if(!state.picking){state.ticked=new Set();state.targets=[];paintTargets();return}
loadTargets()
})
fillSelect.addEventListener("change",()=>{fillSelect.dataset.touched="1"})
if(workspaceSelect)workspaceSelect.addEventListener("change",()=>{if(state.syncing)return;state.projectId="";state.ticked=new Set();state.picking=false;workspaceChanged()})
return {
ready,
preferredWorkspace(){const chosen=project();return chosen?String(chosen.workspace_id||""):""},
workspaceChanged,
payload(base){return reportingProjectCreatePayload(base,{projectId:state.projectId,targetIds:Array.from(state.ticked),fillFrom:fillSelect.value})}
}
}
root.ReportingProject={mount:reportingProjectMount,fillFromProfile:(report,options)=>reportingProjectFillFromProfile(report||reportingProjectReport(),options),importProfileFindings:(report)=>reportingProjectImportFindings(report||reportingProjectReport()),chipHtml:reportingProjectChipHtml,newFieldsHtml:reportingProjectNewFieldsHtml,wireNew:reportingProjectWireNew,openProject:reportingProjectOpenProject,_pure:pure}
})(typeof window!=="undefined"?window:globalThis)
