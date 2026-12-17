const PROJECTS_PURPLE_OUTCOMES=[["pending","Not reported yet","The blue team has not answered yet."],["detected","Detected","Seen in logs or telemetry, no alert was raised."],["alerted","Alerted","An alert was raised for an analyst."],["blocked","Blocked","The action was stopped by a control."],["missed","Missed","Nothing was seen."]]
const PROJECTS_PURPLE_EXPORTS=[["csv","CSV","Table for a spreadsheet or a SIEM import"],["json","JSON","Runs and coverage summary for tools"],["html","HTML","A styled page for the SOC"],["pdf","PDF","The same page as a PDF file"]]
const PROJECTS_PURPLE_COVERAGE={covered:"Covered",partial:"Partly covered",gap:"Gap",pending:"Waiting for the blue team"}
const PROJECTS_PURPLE_SEARCH_MAX=8
const PROJECTS_PURPLE_HISTORY_MAX=30
function projectsPurpleOutcomeLabel(outcome){const found=PROJECTS_PURPLE_OUTCOMES.find((entry)=>entry[0]===outcome);return found?found[1]:PROJECTS_PURPLE_OUTCOMES[0][1]}
function projectsPurplePad(number){return (number<10?"0":"")+number}
function projectsPurpleLocalInput(text){
const moment=text?new Date(String(text)):new Date()
if(Number.isNaN(moment.getTime()))return ""
return moment.getFullYear()+"-"+projectsPurplePad(moment.getMonth()+1)+"-"+projectsPurplePad(moment.getDate())+"T"+projectsPurplePad(moment.getHours())+":"+projectsPurplePad(moment.getMinutes())
}
function projectsPurpleIso(localText){
const clean=String(localText||"").trim()
if(!clean)return ""
const moment=new Date(clean)
return Number.isNaN(moment.getTime())?null:moment.toISOString()
}
function projectsPurpleWhen(text){
const moment=new Date(String(text||""))
if(Number.isNaN(moment.getTime()))return ""
const day=moment.getFullYear()+"-"+projectsPurplePad(moment.getMonth()+1)+"-"+projectsPurplePad(moment.getDate())
return (projectsFormatDate(day)||day)+", "+projectsPurplePad(moment.getHours())+":"+projectsPurplePad(moment.getMinutes())
}
function projectsPurpleTileHtml(value,label,tone,title){return '<div class="pj-pt-tile'+(tone?" is-"+tone:"")+'"'+(title?' title="'+projectsEscape(title)+'"':"")+'><b>'+projectsEscape(value)+'</b><span>'+projectsEscape(label)+'</span></div>'}
function projectsPurpleBarHtml(summary){
const total=Number(summary.runs)||0
if(!total)return ""
const parts=PROJECTS_PURPLE_OUTCOMES.map(([id,label])=>[id,label,Number(summary.counts[id])||0]).filter((part)=>part[2])
const text=parts.map((part)=>part[2]+" "+part[1].toLowerCase()).join(", ")
return '<div class="pj-pt-bar" role="img" aria-label="'+projectsEscape("Results: "+text)+'">'+parts.map((part)=>'<span class="pj-pt-seg" data-outcome="'+part[0]+'" data-share="'+Math.max(1,Math.round(100*part[2]/total))+'" title="'+projectsEscape(part[1]+": "+part[2])+'"></span>').join("")+'</div><div class="pj-pt-legend">'+parts.map((part)=>'<span class="pj-pt-key" data-outcome="'+part[0]+'"><i aria-hidden="true"></i>'+projectsEscape(part[1])+' <b>'+part[2]+'</b></span>').join("")+'</div>'
}
function projectsPurpleSummaryHtml(summary){
if(!summary||!summary.runs)return ""
const reported=Number(summary.reported)||0
const percent=(value)=>reported?value+"%":"-"
return '<section class="pj-pt-summary" aria-label="Coverage summary"><div class="pj-pt-tiles">'+projectsPurpleTileHtml(summary.runs,projectsPlural(summary.runs,"run").replace(/^\d+ /,""),"","Technique runs recorded")+projectsPurpleTileHtml(summary.techniques,summary.techniques===1?"technique":"techniques","","ATT&CK techniques tested")+projectsPurpleTileHtml(percent(summary.seen_percent),"seen","seen","Detected, alerted or blocked, of the runs the blue team reported on")+projectsPurpleTileHtml(percent(summary.alerted_percent),"alerted or blocked","alerted","Runs that raised an alert or were blocked")+projectsPurpleTileHtml(percent(summary.missed_percent),"missed","missed","Runs the blue team did not see")+'</div>'+projectsPurpleBarHtml(summary)+'</section>'
}
function projectsPurpleOutcomeSelectHtml(run,disabled){return '<select class="pj-pt-outcome" data-outcome="'+projectsEscape(run.outcome)+'" data-pt-outcome="'+projectsEscape(run.uid)+'" aria-label="'+projectsEscape("Blue team result for "+run.technique_id)+'"'+(disabled?" disabled":"")+'>'+PROJECTS_PURPLE_OUTCOMES.map(([id,label])=>'<option value="'+id+'"'+(id===run.outcome?" selected":"")+'>'+projectsEscape(label)+'</option>').join("")+'</select>'}
function projectsPurpleRowHtml(run,archived){
const source=run.from_terminal?'<span class="pj-chip pj-pt-linked" title="'+(run.history_found?"This command came from the terminal history of this project":"This command came from the terminal history. The history entry is gone.")+'"><i class="icon icon-command-line" aria-hidden="true"></i>Terminal</span>':""
const ai=run.source==="ai"?'<span class="pj-chip" title="Recorded by the AI">AI</span>':""
const blue=[run.detection_source?'<b>'+projectsEscape(run.detection_source)+'</b>':"",run.blue_notes?projectsEscape(run.blue_notes):""].filter(Boolean).join(" ")
const tools=archived?"":'<td class="pj-pt-tools"><button type="button" class="pj-btn pj-btn-small pj-btn-icon" data-pt-act="edit" data-pt-uid="'+projectsEscape(run.uid)+'" title="Edit this run" aria-label="Edit this run" aria-haspopup="dialog"><i class="icon icon-edit"></i></button><button type="button" class="pj-btn pj-btn-small pj-btn-icon" data-pt-act="delete" data-pt-uid="'+projectsEscape(run.uid)+'" title="Delete this run" aria-label="Delete this run"><i class="icon icon-trash"></i></button></td>'
return '<tr data-pt-row="'+projectsEscape(run.uid)+'" data-outcome="'+projectsEscape(run.outcome)+'"><td class="pj-pt-time">'+projectsEscape(projectsPurpleWhen(run.ran_at))+'</td><td class="pj-pt-tech"><span class="pj-pt-id">'+projectsEscape(run.technique_id)+'</span><span class="pj-pt-name">'+projectsEscape(run.technique_name||"")+'</span>'+(run.tactic?'<span class="pj-pt-tactic">'+projectsEscape(run.tactic)+'</span>':"")+'</td><td class="pj-pt-run">'+(run.command?'<code class="pj-pt-command">'+projectsEscape(run.command)+'</code>':"")+'<span class="pj-pt-run-meta">'+(run.target?'<span class="pj-chip" title="Target"><i class="icon icon-target" aria-hidden="true"></i>'+projectsEscape(run.target)+'</span>':"")+source+ai+'</span></td><td class="pj-pt-expected">'+projectsEscape(run.expected||"")+'</td><td class="pj-pt-result">'+projectsPurpleOutcomeSelectHtml(run,archived)+(blue?'<span class="pj-pt-blue">'+blue+'</span>':"")+'</td>'+tools+'</tr>'
}
function projectsPurpleTableHtml(runs,archived){return '<div class="pj-pt-scroll"><table class="pj-pt-table"><caption class="pj-pt-caption">Purple team runs: what was run, what the blue team should see and what it saw</caption><thead><tr><th scope="col">Time</th><th scope="col">Technique</th><th scope="col">Command</th><th scope="col">Expected detection</th><th scope="col">Blue team saw</th>'+(archived?"":'<th scope="col"><span class="pj-pt-caption">Actions</span></th>')+'</tr></thead><tbody>'+runs.map((run)=>projectsPurpleRowHtml(run,archived)).join("")+'</tbody></table></div>'}
function projectsPurpleCoverageHtml(summary){
if(!summary||!summary.runs)return ""
const count=(row,name)=>'<td class="pj-pt-num"'+(row.counts[name]?' data-outcome="'+name+'"':"")+'>'+row.counts[name]+'</td>'
const tactics=summary.by_tactic.map((row)=>'<tr><th scope="row">'+projectsEscape(row.tactic)+'</th><td class="pj-pt-num">'+row.techniques+'</td><td class="pj-pt-num">'+row.runs+'</td>'+count(row,"detected")+count(row,"alerted")+count(row,"blocked")+count(row,"missed")+count(row,"pending")+'<td class="pj-pt-num">'+(row.reported?row.seen_percent+"%":"-")+'</td></tr>').join("")
const techniques=summary.by_technique.map((row)=>'<tr><th scope="row"><span class="pj-pt-id">'+projectsEscape(row.technique_id)+'</span> '+projectsEscape(row.technique_name)+'</th><td>'+projectsEscape(row.tactic)+'</td><td class="pj-pt-num">'+row.runs+'</td><td><span class="pj-chip pj-pt-cover" data-cover="'+projectsEscape(row.coverage)+'">'+projectsEscape(PROJECTS_PURPLE_COVERAGE[row.coverage]||row.coverage)+'</span></td></tr>').join("")
return '<details class="pj-pt-details" open><summary>Coverage by tactic</summary><div class="pj-pt-scroll"><table class="pj-pt-table is-compact"><thead><tr><th scope="col">Tactic</th><th scope="col" class="pj-pt-num">Techniques</th><th scope="col" class="pj-pt-num">Runs</th><th scope="col" class="pj-pt-num">Detected</th><th scope="col" class="pj-pt-num">Alerted</th><th scope="col" class="pj-pt-num">Blocked</th><th scope="col" class="pj-pt-num">Missed</th><th scope="col" class="pj-pt-num">Not reported</th><th scope="col" class="pj-pt-num">Seen</th></tr></thead><tbody>'+tactics+'</tbody></table></div></details><details class="pj-pt-details"><summary>Coverage by technique</summary><div class="pj-pt-scroll"><table class="pj-pt-table is-compact"><thead><tr><th scope="col">Technique</th><th scope="col">Tactic</th><th scope="col" class="pj-pt-num">Runs</th><th scope="col">Coverage</th></tr></thead><tbody>'+techniques+'</tbody></table></div></details>'
}
function projectsPurpleFilter(runs,filter){return filter&&filter!=="all"?runs.filter((run)=>run.outcome===filter):runs}
function projectsPurpleToolbarHtml(data,filter,archived){
const counts=(data.summary&&data.summary.counts)||{}
const filters='<div class="pj-pt-filters" role="group" aria-label="Filter by result">'+[["all","All",data.count]].concat(PROJECTS_PURPLE_OUTCOMES.map(([id,label])=>[id,label,counts[id]||0])).map(([id,label,count])=>'<button type="button" class="pj-act-chip'+(filter===id?" is-on":"")+'" data-pt-filter="'+id+'" aria-pressed="'+(filter===id?"true":"false")+'">'+projectsEscape(label)+' <b>'+count+'</b></button>').join("")+'</div>'
const exports=data.count?'<div class="pj-card-tools pj-pt-exports" role="group" aria-label="Export for the SOC"><span class="pj-card-note">Export</span>'+PROJECTS_PURPLE_EXPORTS.map(([id,label,title])=>'<button type="button" class="pj-btn pj-btn-small" data-pt-act="export" data-pt-format="'+id+'" title="'+projectsEscape(title)+'"><i class="icon icon-download" aria-hidden="true"></i><span>'+label+'</span></button>').join("")+(archived?"":'<button type="button" class="pj-btn pj-btn-small" data-pt-act="report" title="Add the results as a section of a report of this project" aria-haspopup="dialog"><i class="icon icon-report" aria-hidden="true"></i><span>Add to report</span></button>')+'</div>':""
return '<div class="pj-pt-toolbar">'+(archived?"":'<button type="button" class="pj-btn pj-btn-primary" data-pt-act="new" aria-haspopup="dialog"><i class="icon icon-add" aria-hidden="true"></i><span>Record a run</span></button>')+(data.count?filters:"")+exports+'</div>'
}
function projectsPurpleHtml(data,filter,error){
if(error)return '<p class="pj-card-note is-error">'+projectsEscape(error)+'</p>'
if(!data)return '<p class="pj-card-note">Loading the purple team runs...</p>'
const archived=!!(data.project&&data.project.archived)
const shown=projectsPurpleFilter(data.runs,filter)
const intro='<p class="pj-card-note">Purple team mode: record each technique you run with its ATT&CK id, the command, what the blue team should see and what it saw. The result table and the coverage summary export for the SOC as CSV, JSON, HTML or PDF, with secrets masked.</p>'
const body=!data.count?'<div class="pj-pt-empty">'+projectsEmptyHtml("No technique runs yet. Record the first one, by hand or from the terminal history of this project.",archived?[]:['<button type="button" class="pj-btn pj-btn-primary" data-pt-act="new" aria-haspopup="dialog"><i class="icon icon-add" aria-hidden="true"></i><span>Record a run</span></button>'])+'</div>':!shown.length?'<p class="pj-card-note pj-pt-none">No runs with this result.</p>':projectsPurpleTableHtml(shown,archived)
return '<div class="pj-pt">'+intro+projectsPurpleSummaryHtml(data.summary)+(data.count?projectsPurpleToolbarHtml(data,filter,archived):"")+body+projectsPurpleCoverageHtml(data.summary)+(data.attack&&data.attack.notice?'<p class="pj-card-note pj-pt-notice">'+projectsEscape((data.attack.version?"ATT&CK v"+data.attack.version+". ":"")+data.attack.notice)+'</p>':"")+'</div>'
}
function projectsPurpleFormHtml(run){
const current=run||{}
const outcomes='<div class="pj-pt-radio" role="radiogroup" aria-label="What the blue team saw">'+PROJECTS_PURPLE_OUTCOMES.map(([id,label,hint])=>'<label class="pj-pt-choice" data-outcome="'+id+'" title="'+projectsEscape(hint)+'"><input type="radio" name="projectsPurpleOutcome" value="'+id+'"'+((current.outcome||"pending")===id?" checked":"")+'><span>'+projectsEscape(label)+'</span></label>').join("")+'</div>'
const picked=current.technique_id?'<span class="pj-pt-id">'+projectsEscape(current.technique_id)+'</span> '+projectsEscape(current.technique_name||""):"No technique picked yet"
return '<div class="pj-form pj-pt-form"><div class="pj-field is-wide"><label class="pj-field-label" for="projectsPurpleSearch">ATT&CK technique</label><input type="text" class="pf-input" id="projectsPurpleSearch" data-pt-field="search" autocomplete="off" spellcheck="false" placeholder="Search by id or name, like T1110 or password spraying" aria-controls="projectsPurpleResults"><div class="pj-pt-results" id="projectsPurpleResults" role="listbox" aria-label="Matching techniques"></div><p class="pj-pt-picked" data-pt-picked aria-live="polite">'+picked+'</p><input type="hidden" data-pt-field="technique_id" value="'+projectsEscape(current.technique_id||"")+'"><input type="hidden" data-pt-field="tactic" value="'+projectsEscape(current.tactic||"")+'"></div><label class="pj-field"><span class="pj-field-label">Time of the run</span><input type="datetime-local" class="pf-input" data-pt-field="ran_at" value="'+projectsEscape(projectsPurpleLocalInput(current.ran_at))+'"></label><label class="pj-field"><span class="pj-field-label">Target (optional)</span><input type="text" class="pf-input" data-pt-field="target" maxlength="200" autocomplete="off" spellcheck="false" placeholder="Host, user or system" value="'+projectsEscape(current.target||"")+'"></label><div class="pj-field is-wide"><span class="pj-pt-label-row"><label class="pj-field-label" for="projectsPurpleCommand">Command</label><button type="button" class="pj-btn pj-btn-small" data-pt-form="history" aria-expanded="false"><i class="icon icon-command-line" aria-hidden="true"></i><span>From terminal history</span></button></span><textarea class="pf-textarea is-mono" id="projectsPurpleCommand" data-pt-field="command" rows="2" maxlength="4000" spellcheck="false" placeholder="What was run">'+projectsEscape(current.command||"")+'</textarea><input type="hidden" data-pt-field="history_kind" value="'+projectsEscape(current.history_kind||"")+'"><input type="hidden" data-pt-field="history_ref" value="'+projectsEscape(current.history_ref||"")+'"><p class="pj-card-note pj-pt-link'+(current.history_ref?"":" hidden")+'" data-pt-link><i class="icon icon-link" aria-hidden="true"></i><span>Linked to the terminal history of this project.</span><button type="button" class="pj-btn pj-btn-small" data-pt-form="unlink">Unlink</button></p><div class="pj-pt-history hidden" data-pt-history></div></div><label class="pj-field is-wide"><span class="pj-field-label">Expected detection</span><textarea class="pf-textarea" data-pt-field="expected" rows="2" maxlength="2000" placeholder="What the blue team should see: the log source, the rule or the alert">'+projectsEscape(current.expected||"")+'</textarea></label><div class="pj-field is-wide"><span class="pj-field-label">What the blue team saw</span>'+outcomes+'</div><label class="pj-field"><span class="pj-field-label">Detected by (optional)</span><input type="text" class="pf-input" data-pt-field="detection_source" maxlength="200" autocomplete="off" placeholder="Tool, rule or analyst" value="'+projectsEscape(current.detection_source||"")+'"></label><label class="pj-field"><span class="pj-field-label">Blue team notes (optional)</span><input type="text" class="pf-input" data-pt-field="blue_notes" maxlength="4000" autocomplete="off" placeholder="Time to detect, ticket, gaps" value="'+projectsEscape(current.blue_notes||"")+'"></label><label class="pj-field is-wide"><span class="pj-field-label">Operator notes (optional)</span><textarea class="pf-textarea" data-pt-field="notes" rows="2" maxlength="4000">'+projectsEscape(current.notes||"")+'</textarea></label></div>'
}
function projectsPurpleResultsHtml(results){return results.length?results.slice(0,PROJECTS_PURPLE_SEARCH_MAX).map((item)=>'<button type="button" class="pj-pt-option" role="option" data-pt-pick="'+projectsEscape(item.id)+'" data-pt-name="'+projectsEscape((item.parent?item.parent+": ":"")+item.name)+'" data-pt-tactic="'+projectsEscape((item.tactics||[])[0]||"")+'"><span class="pj-pt-id">'+projectsEscape(item.id)+'</span><span class="pj-pt-option-name">'+projectsEscape((item.parent?item.parent+": ":"")+item.name)+'</span><span class="pj-pt-tactic">'+projectsEscape((item.tactics||[]).join(", "))+'</span></button>').join(""):'<p class="pj-card-note">No technique matches.</p>'}
function projectsPurpleHistoryHtml(items){return items.length?items.map((item,index)=>'<button type="button" class="pj-pt-option" data-pt-history-pick="'+index+'"><span class="pj-pt-time">'+projectsEscape(projectsPurpleWhen(item.ran_at))+'</span><code class="pj-pt-option-name">'+projectsEscape(item.command)+'</code><span class="pj-pt-tactic">'+projectsEscape(item.kind==="job"?"Terminal job":"Command run")+'</span></button>').join(""):'<p class="pj-card-note">No terminal commands are tagged with this project yet. Runs from a terminal tab bound to the project show here.</p>'}
function projectsPurpleRead(root){
const value=(name)=>{const field=root.querySelector('[data-pt-field="'+name+'"]');return field?String(field.value||""):""}
const checked=root.querySelector('input[name="projectsPurpleOutcome"]:checked')
const payload={technique_id:value("technique_id"),tactic:value("tactic"),target:value("target"),command:value("command"),expected:value("expected"),outcome:checked?checked.value:"pending",detection_source:value("detection_source"),blue_notes:value("blue_notes"),notes:value("notes"),history_kind:value("history_kind"),history_ref:value("history_ref")}
const stamp=projectsPurpleIso(value("ran_at"))
if(stamp===null)return {payload,error:"Use a valid time for the run."}
if(stamp)payload.ran_at=stamp
if(!payload.technique_id)return {payload,error:"Pick an ATT&CK technique first."}
if(!payload.command.trim()&&!payload.expected.trim()&&!payload.history_ref)return {payload,error:"Write the command that ran or what the blue team should see."}
return {payload,error:""}
}
function projectsPurpleOpen(project,run,onSaved){
if(!project||typeof LoyaProfileCard==="undefined")return null
let timer=null,token=0,history=[]
const card=LoyaProfileCard.open({title:run?"Edit the run":"Record a run",subtitle:project.name,icon:"shield",size:"lg",className:"pj-pt-card",body:projectsPurpleFormHtml(run),initialFocus:run?'[data-pt-field="expected"]':'[data-pt-field="search"]',actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:run?"Save":"Record",kind:"primary"}],onAction:(id)=>{
if(id!=="save")return
const read=projectsPurpleRead(card.body)
if(read.error){card.setStatus(read.error,"error");return}
if(run)read.payload.uid=run.uid
card.setBusy(true)
projectsCall("purple_save",[project.id,read.payload]).then(()=>{card.setBusy(false);card.close("action");projectsSay(run?"Run saved":"Run recorded");if(typeof onSaved==="function")onSaved()}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not save the run"),"error")})
}})
const find=(selector)=>card.body.querySelector(selector)
const setField=(name,value)=>{const field=find('[data-pt-field="'+name+'"]');if(field)field.value=value}
const search=()=>{
const input=find('[data-pt-field="search"]'),mine=++token
if(!input)return
const query=input.value.trim()
if(!query){find("#projectsPurpleResults").innerHTML="";return}
projectsCall("purple_techniques",[query,PROJECTS_PURPLE_SEARCH_MAX]).then((found)=>{if(mine!==token)return;find("#projectsPurpleResults").innerHTML=found&&found.available===false?'<p class="pj-card-note">The bundled ATT&CK index is missing. Type the id, like T1110.003, and press Enter.</p>':projectsPurpleResultsHtml((found&&found.results)||[])}).catch(()=>{})
}
const setLink=(kind,ref)=>{setField("history_kind",kind);setField("history_ref",ref);const note=find("[data-pt-link]");if(note)note.classList.toggle("hidden",!ref)}
card.body.addEventListener("input",(event)=>{if(event.target&&event.target.dataset&&event.target.dataset.ptField==="search"){clearTimeout(timer);timer=setTimeout(search,160)}})
card.body.addEventListener("keydown",(event)=>{
if(event.key!=="Enter"||!event.target||!event.target.dataset||event.target.dataset.ptField!=="search")return
event.preventDefault()
const first=find("[data-pt-pick]"),typed=event.target.value.trim().toUpperCase()
if(first)first.click()
else if(/^T\d{4}(\.\d{3})?$/.test(typed)){setField("technique_id",typed);setField("tactic","");find("[data-pt-picked]").innerHTML='<span class="pj-pt-id">'+projectsEscape(typed)+'</span>'}
})
card.body.addEventListener("click",(event)=>{
const pick=event.target.closest("[data-pt-pick]")
if(pick){
setField("technique_id",pick.dataset.ptPick);setField("tactic",pick.dataset.ptTactic||"")
find("[data-pt-picked]").innerHTML='<span class="pj-pt-id">'+projectsEscape(pick.dataset.ptPick)+'</span> '+projectsEscape(pick.dataset.ptName||"")
find("#projectsPurpleResults").innerHTML="";setField("search","")
const next=find('[data-pt-field="command"]');if(next)next.focus()
return
}
const picked=event.target.closest("[data-pt-history-pick]")
if(picked){
const item=history[Number(picked.dataset.ptHistoryPick)]
if(!item)return
setField("command",item.command);setField("ran_at",projectsPurpleLocalInput(item.ran_at));setLink(item.kind,item.ref)
find("[data-pt-history]").classList.add("hidden")
const toggle=find('[data-pt-form="history"]');if(toggle){toggle.setAttribute("aria-expanded","false");toggle.focus()}
return
}
const form=event.target.closest("[data-pt-form]")
if(!form)return
if(form.dataset.ptForm==="unlink"){setLink("","");return}
const box=find("[data-pt-history]")
const open=box.classList.contains("hidden")
box.classList.toggle("hidden",!open)
form.setAttribute("aria-expanded",open?"true":"false")
if(!open)return
box.innerHTML='<p class="pj-card-note">Loading the terminal history...</p>'
projectsCall("purple_history",[project.id,"",PROJECTS_PURPLE_HISTORY_MAX]).then((found)=>{history=(found&&found.items)||[];box.innerHTML=projectsPurpleHistoryHtml(history)}).catch((error)=>{box.innerHTML='<p class="pj-card-note is-error">'+projectsEscape(projectsErrorText(error,"Could not load the terminal history"))+'</p>'})
})
return card
}
function projectsPurpleReportOpen(project,onDone){
return projectsCall("links",[project.id,"report"]).then((links)=>{
const reports=(links||[]).filter((link)=>link.state!=="missing")
if(!reports.length){projectsSay("Link a report to this project first, then add the results to it.","warning");return null}
const card=LoyaProfileCard.open({title:"Add to a report",subtitle:"Purple team results",icon:"report",size:"sm",body:'<div class="pj-form"><label class="pj-field is-wide"><span class="pj-field-label">Report</span><select class="pf-select" data-pt-report>'+reports.map((link)=>'<option value="'+projectsEscape(link.ref)+'">'+projectsEscape(link.label)+'</option>').join("")+'</select></label><p class="pj-card-note is-wide">Adds a section with the coverage summary and the result table at the end of the report. You can move or edit it on the Reporting page.</p></div>',initialFocus:"[data-pt-report]",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"add",label:"Add section",kind:"primary"}],onAction:(id)=>{
if(id!=="add")return
card.setBusy(true)
projectsCall("purple_add_to_report",[project.id,card.body.querySelector("[data-pt-report]").value]).then(()=>{card.setBusy(false);card.close("action");projectsSay("Section added to the report");if(typeof onDone==="function")onDone()}).catch((error)=>{card.setBusy(false);card.setStatus(projectsErrorText(error,"Could not add the section"),"error")})
}})
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not load the reports"),"error");return null})
}
function projectsPurpleSizeBar(host){host.querySelectorAll(".pj-pt-seg[data-share]").forEach((segment)=>{segment.style.flexGrow=segment.dataset.share})}
function projectsPurpleMount(host,project){
let alive=true,data=null,filter="all",token=0
const draw=(error)=>{if(!alive)return;projectsKeepFocus(host,()=>{host.innerHTML=projectsPurpleHtml(data,filter,error||"")});projectsPurpleSizeBar(host)}
const load=()=>{
const mine=++token
return projectsCall("purple",[project.id]).then((found)=>{if(!alive||mine!==token)return;data=found;draw()}).catch((error)=>{if(alive&&mine===token)draw(projectsErrorText(error,"Could not load the purple team runs"))})
}
const runOf=(uid)=>((data&&data.runs)||[]).find((run)=>run.uid===uid)||null
const onClick=(event)=>{
const chip=event.target.closest("[data-pt-filter]")
if(chip){filter=chip.dataset.ptFilter;draw();return}
const button=event.target.closest("[data-pt-act]")
if(!button)return
const action=button.dataset.ptAct
if(action==="new"){projectsPurpleOpen(project,null,load);return}
if(action==="edit"){const run=runOf(button.dataset.ptUid);if(run)projectsPurpleOpen(project,run,load);return}
if(action==="report"){projectsPurpleReportOpen(project);return}
if(action==="export"){
button.disabled=true
projectsCall("purple_export",[project.id,button.dataset.ptFormat]).then((result)=>{if(result)projectsSay("Saved "+projectsPlural(result.count,"run")+" to "+result.path)}).catch((error)=>projectsSay(projectsErrorText(error,"Export failed"),"error")).then(()=>{button.disabled=false})
return
}
if(action==="delete"){
const run=runOf(button.dataset.ptUid)
if(!run)return
appConfirm("Delete the run of "+run.technique_id+" from "+projectsPurpleWhen(run.ran_at)+"?",{okLabel:"Delete",danger:true}).then((yes)=>yes?projectsCall("purple_delete",[run.uid]).then(()=>{projectsSay("Run deleted");return load()}):null).catch((error)=>projectsSay(projectsErrorText(error,"Could not delete the run"),"error"))
}
}
const onChange=(event)=>{
const select=event.target.closest("[data-pt-outcome]")
if(!select)return
select.dataset.outcome=select.value
projectsCall("purple_save",[project.id,{uid:select.dataset.ptOutcome,outcome:select.value}]).then(()=>{projectsSay("Result set to "+projectsPurpleOutcomeLabel(select.value).toLowerCase());return load()}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not save the result"),"error");return load()})
}
host.classList.add("pj-pt-host")
host.addEventListener("click",onClick)
host.addEventListener("change",onChange)
draw()
load()
return ()=>{alive=false;host.removeEventListener("click",onClick);host.removeEventListener("change",onChange)}
}
function projectsPurpleRegister(registry){
if(!registry||typeof registry.register!=="function")return false
registry.register("projects.tabs",{id:"purple",label:"Purple team",icon:"shield",order:70,mount:projectsPurpleMount})
return true
}
if(typeof window!=="undefined")projectsPurpleRegister(window.LoyaExtensions)
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_PURPLE_OUTCOMES,PROJECTS_PURPLE_EXPORTS,PROJECTS_PURPLE_COVERAGE,projectsPurpleOutcomeLabel,projectsPurpleLocalInput,projectsPurpleIso,projectsPurpleWhen,projectsPurpleTileHtml,projectsPurpleBarHtml,projectsPurpleSummaryHtml,projectsPurpleOutcomeSelectHtml,projectsPurpleRowHtml,projectsPurpleTableHtml,projectsPurpleCoverageHtml,projectsPurpleFilter,projectsPurpleToolbarHtml,projectsPurpleHtml,projectsPurpleFormHtml,projectsPurpleResultsHtml,projectsPurpleHistoryHtml,projectsPurpleRead,projectsPurpleMount,projectsPurpleRegister}
