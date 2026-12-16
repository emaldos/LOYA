const PROJECTS_CLOSEOUT_STEP_HELP={cleanup:"Everything you may have left on the client's systems, collected from Loot, the project's terminal history and notes that mention cleanup. Set a state on each one.",schedules:"Scheduled runs of this project keep starting scans until they are paused.",report:"Mark the report you deliver as Final. Nothing is locked: a final report can still be edited.",manifest:"A signed list of this project's evidence with a hash of each item, so the client can check that nothing was changed later.",osint:"Personal data collected by OSINT has to be erased after the engagement. Plan a date or erase it now.",archive:"Archive the project and keep a close-out record of what was cleaned and what the client was told."}
const PROJECTS_CLOSEOUT_FILTERS=[["all","All"],["todo","To do"],["removed","Removed"],["client_informed","Client informed"],["not_applicable","Not applicable"]]
const PROJECTS_CLOSEOUT_STATUS_LABELS={open:"Open",done:"Done",skipped:"Skipped"}
const projectsCloseoutUi={card:null,view:null,step:"",filter:"all",adding:false,erasing:"",archiving:false,leaving:false}
function projectsCloseoutSteps(view){return (view&&view.steps)||[]}
function projectsCloseoutStepOf(view,step){return projectsCloseoutSteps(view).find((entry)=>entry.id===step)||null}
function projectsCloseoutStartStep(view){
const steps=projectsCloseoutSteps(view)
if(!steps.length)return ""
if(view.step&&projectsCloseoutStepOf(view,view.step))return view.step
const open=steps.find((entry)=>entry.status==="open")
return (open||steps[steps.length-1]).id
}
function projectsCloseoutNeighbour(view,step,direction){
const steps=projectsCloseoutSteps(view)
const index=steps.findIndex((entry)=>entry.id===step)
const next=steps[index+(direction<0?-1:1)]
return index<0||!next?"":next.id
}
function projectsCloseoutProgress(view){
const steps=projectsCloseoutSteps(view)
const handled=steps.filter((entry)=>entry.status!=="open").length
return {handled,total:steps.length,complete:steps.length>0&&handled===steps.length,text:handled+" of "+steps.length+" steps handled"}
}
function projectsCloseoutFilterItems(items,filter){return (items||[]).filter((item)=>!filter||filter==="all"||item.state===filter)}
function projectsCloseoutDay(text){
const value=String(text||"")
const time=value.length>10?projectsParseTime(value):null
return projectsFormatDate(time===null?value.slice(0,10):projectsDayKey(time))
}
function projectsCloseoutRailHtml(view,current){
return '<ol class="pj-co-rail" aria-label="Close-out steps">'+projectsCloseoutSteps(view).map((entry,index)=>'<li><button type="button" class="pj-co-rail-step is-'+projectsEscape(entry.status)+(entry.id===current?" is-current":"")+'" data-pj-co="go" data-step="'+projectsEscape(entry.id)+'"'+(entry.id===current?' aria-current="step"':"")+'><span class="pj-co-rail-mark">'+(entry.status==="done"?projectsIconHtml("check"):entry.status==="skipped"?projectsIconHtml("close"):String(index+1))+'</span><span class="pj-co-rail-text"><b>'+projectsEscape(entry.label)+'</b><span>'+projectsEscape(PROJECTS_CLOSEOUT_STATUS_LABELS[entry.status]||"Open")+(entry.at?", "+projectsEscape(projectsCloseoutDay(entry.at)):"")+'</span></span></button></li>').join("")+'</ol>'
}
function projectsCloseoutButton(action,label,kind,extra){return '<button type="button" class="pf-button'+(kind==="primary"?" pf-button-primary":kind==="danger"?" pf-button-danger":" pf-button-ghost")+'" data-pj-co="'+projectsEscape(action)+'"'+(extra||"")+'>'+projectsEscape(label)+'</button>'}
function projectsCloseoutStepBar(view,step,options){
const entry=projectsCloseoutStepOf(view,step)
if(!entry)return ""
const settings=options||{}
const state=entry.status==="open"?"":'<span class="pj-co-step-state is-'+projectsEscape(entry.status)+'">'+projectsEscape(PROJECTS_CLOSEOUT_STATUS_LABELS[entry.status])+(entry.at?" on "+projectsEscape(projectsCloseoutDay(entry.at)):"")+(entry.detail?": "+projectsEscape(entry.detail):"")+'</span>'
const buttons=entry.status==="open"?(settings.done===false?"":projectsCloseoutButton("step-done",settings.doneLabel||"Mark as done","primary"))+(settings.skip===false?"":projectsCloseoutButton("step-skip","Skip this step")):projectsCloseoutButton("step-open","Reopen")
return '<div class="pj-co-step-bar">'+state+'<span class="pj-co-step-buttons">'+buttons+'</span></div>'
}
function projectsCloseoutItemHtml(item,states){
const options=(states||[]).map((state)=>'<option value="'+projectsEscape(state.id)+'"'+(state.id===item.state?" selected":"")+'>'+projectsEscape(state.label)+'</option>').join("")
const source=[item.origin_label,item.evidence_label].filter(Boolean).join(": ")
const open=item.evidence_kind==="note"&&item.evidence_ref?'<button type="button" class="pf-link" data-pj-co="evidence" data-kind="note" data-ref="'+projectsEscape(item.evidence_ref)+'">Open note</button>':""
const remove=item.origin==="manual"?'<button type="button" class="pf-icon-button is-danger" data-pj-co="item-delete" title="Delete this item" aria-label="Delete this item">'+projectsIconHtml("trash")+'</button>':""
return '<li class="pj-co-item is-'+projectsEscape(item.state)+'" data-item-id="'+projectsEscape(item.id)+'"><div class="pj-co-item-main"><span class="pj-chip">'+projectsEscape(item.category_label||"Other")+'</span><span class="pj-co-item-text">'+projectsEscape(item.description)+'</span></div><div class="pj-co-item-meta">'+(item.target?'<span class="pj-co-item-target">'+projectsEscape(item.target)+'</span>':"")+(source?'<span>'+projectsEscape(source)+'</span>':"")+open+'</div><div class="pj-co-item-edit"><select class="pf-select" data-pj-co-field="state" aria-label="State">'+options+'</select><input type="text" class="pf-input" data-pj-co-field="note" maxlength="1000" placeholder="Note: what was done, who was told" aria-label="Note" value="'+projectsEscape(item.note||"")+'">'+remove+'</div></li>'
}
function projectsCloseoutAddHtml(view){
const categories=((view&&view.categories)||[]).map((category)=>'<option value="'+projectsEscape(category.id)+'"'+(category.id==="other"?" selected":"")+'>'+projectsEscape(category.label)+'</option>').join("")
const targets=((view&&view.targets)||[]).map((name)=>'<option value="'+projectsEscape(name)+'"></option>').join("")
return '<form class="pj-co-add" data-pj-co-form="add"><label class="pj-field is-wide"><span class="pj-field-label">What was left</span><input type="text" class="pf-input" name="description" maxlength="400" placeholder="For example: test account pentest on the mail server" required></label><label class="pj-field"><span class="pj-field-label">Kind</span><select class="pf-select" name="category">'+categories+'</select></label><label class="pj-field"><span class="pj-field-label">Target</span><input type="text" class="pf-input" name="target" maxlength="200" list="projectsCloseoutTargets"><datalist id="projectsCloseoutTargets">'+targets+'</datalist></label><div class="pj-co-add-foot">'+projectsCloseoutButton("add-cancel","Cancel")+'<button type="submit" class="pf-button pf-button-primary">Add item</button></div></form>'
}
function projectsCloseoutCleanupHtml(view,ui){
const state=ui||{}
const counts=view.counts||{}
const filter=state.filter||"all"
const shown=projectsCloseoutFilterItems(view.items,filter)
const filters='<div class="pj-segment" role="group" aria-label="Show">'+PROJECTS_CLOSEOUT_FILTERS.map(([id,label])=>'<button type="button" data-pj-co="filter" data-filter="'+id+'"'+(id===filter?' class="is-on" aria-pressed="true"':' aria-pressed="false"')+'>'+projectsEscape(label)+" "+(id==="all"?counts.total||0:counts[id]||0)+'</button>').join("")+'</div>'
const list=shown.length?'<ul class="pj-co-items">'+shown.map((item)=>projectsCloseoutItemHtml(item,view.item_states)).join("")+'</ul>':'<p class="pj-card-note pj-co-empty">'+((view.items||[]).length?"No item has this state.":"Nothing was found in Loot, the terminal history or the notes of this project. Add what you know you left behind.")+'</p>'
const open=counts.todo||0
return '<div class="pj-co-tools">'+filters+'<span class="pj-co-tools-buttons">'+projectsCloseoutButton("rescan","Scan again")+projectsCloseoutButton("add","Add item")+'</span></div>'+(state.adding?projectsCloseoutAddHtml(view):"")+list+projectsCloseoutStepBar(view,"cleanup",{doneLabel:open?"Finish with "+projectsPlural(open,"item")+" open":"Mark as done",skip:false})
}
function projectsCloseoutSchedulesHtml(view){
const schedules=view.schedules||{}
const text=!schedules.available?"Schedules are not available in this install.":schedules.enabled?projectsPlural(schedules.enabled,"schedule")+" of this project "+(schedules.enabled===1?"is":"are")+" still enabled.":schedules.total?"Every schedule of this project is paused.":"This project has no schedules."
return '<p class="pj-co-fact">'+projectsEscape(text)+'</p>'+(schedules.paused?'<p class="pj-card-note">'+projectsEscape(projectsPlural(schedules.paused,"schedule")+" paused during this close-out.")+'</p>':"")+(schedules.available&&schedules.enabled?'<div class="pj-co-actions">'+projectsCloseoutButton("pause","Pause "+projectsPlural(schedules.enabled,"schedule"),"primary")+'</div>':"")+projectsCloseoutStepBar(view,"schedules",{done:!schedules.enabled})
}
function projectsCloseoutReportHtml(view){
const reports=view.reports||[]
const open=reports.filter((report)=>report.status!=="final")
const final=reports.filter((report)=>report.status==="final")
const done=final.length?'<ul class="pj-co-facts">'+final.map((report)=>'<li>'+projectsIconHtml("check")+'<span>'+projectsEscape(report.title)+'</span><span class="pj-pick-detail">Final</span></li>').join("")+'</ul>':""
const pick=!reports.length?'<p class="pj-co-fact">No report is linked to this project.</p>':open.length?(typeof projectsFinalizeHtml==="function"?projectsFinalizeHtml({reports:open}):"")+'<div class="pj-co-actions">'+projectsCloseoutButton("finalize","Mark as final","primary")+'</div>':'<p class="pj-co-fact">Every linked report is final.</p>'
return done+pick+projectsCloseoutStepBar(view,"report",{done:reports.length>0&&!open.length})
}
function projectsCloseoutManifestHtml(view){
const manifest=view.manifest||{}
const result=manifest.result||{}
const rows=[["Built",result.built_at?projectsCloseoutDay(result.built_at):""],["Evidence items",result.evidence],["Files",result.files],["Withheld",result.withheld],["Signed",result.signed?"Yes":""],["Key fingerprint",result.fingerprint],["Folder",result.path]].filter((row)=>row[1]!==undefined&&row[1]!==null&&row[1]!=="")
const facts=rows.length?'<dl class="pj-co-facts-grid">'+rows.map((row)=>'<dt>'+projectsEscape(row[0])+'</dt><dd>'+projectsEscape(row[1])+'</dd>').join("")+'</dl>':""
if(!manifest.available)return '<p class="pj-co-fact">'+projectsEscape(manifest.message||"The evidence manifest is available after an update.")+'</p>'+projectsCloseoutStepBar(view,"manifest",{done:false})
return facts+'<div class="pj-co-actions">'+projectsCloseoutButton("manifest",rows.length?"Build and sign again":"Build and sign the manifest","primary")+'</div>'+projectsCloseoutStepBar(view,"manifest",{done:rows.length>0})
}
function projectsCloseoutOsintRowHtml(profile,erasing){
if(profile.erased_at)return '<li class="pj-co-osint is-erased"><div class="pj-co-osint-head"><b>'+projectsEscape(profile.name)+'</b><span class="pj-pick-detail">OSINT data erased on '+projectsEscape(projectsCloseoutDay(profile.erased_at))+'</span></div></li>'
const confirm=erasing===profile.target_id?'<form class="pj-co-confirm" data-pj-co-form="erase"><label class="pj-field"><span class="pj-field-label">Type the profile name to erase its OSINT data. This cannot be undone.</span><input type="text" class="pf-input" name="confirm" autocomplete="off" spellcheck="false"></label><div class="pj-co-add-foot">'+projectsCloseoutButton("erase-cancel","Cancel")+'<button type="submit" class="pf-button pf-button-danger">Erase OSINT data</button></div></form>':""
return '<li class="pj-co-osint" data-target-id="'+projectsEscape(profile.target_id)+'"><div class="pj-co-osint-head"><b>'+projectsEscape(profile.name)+'</b><span class="pj-pick-detail">'+(profile.retention_date?"Erase by "+projectsEscape(projectsCloseoutDay(profile.retention_date)):"No retention date: set the project end date")+(profile.reference?", "+projectsEscape(profile.reference):"")+'</span></div><div class="pj-co-osint-edit"><label class="pj-field"><span class="pj-field-label">Planned erase date</span><input type="date" class="pf-input" data-pj-co-field="plan" value="'+projectsEscape(profile.planned_date||"")+'"></label>'+projectsCloseoutButton("erase","Erase now","danger")+'</div>'+confirm+'</li>'
}
function projectsCloseoutOsintHtml(view,ui){
const osint=view.osint||{}
const profiles=osint.profiles||[]
if(!osint.available||!profiles.length)return '<p class="pj-co-fact">'+projectsEscape(osint.message||"OSINT is not part of this install.")+'</p>'+projectsCloseoutStepBar(view,"osint",{done:false})
const pending=profiles.filter((profile)=>!profile.erased_at&&!profile.planned_date).length
return '<ul class="pj-co-osint-list">'+profiles.map((profile)=>projectsCloseoutOsintRowHtml(profile,(ui||{}).erasing||"")).join("")+'</ul><p class="pj-card-note">A planned date is written to the close-out record. LOYA NG never erases on its own: come back on that day and erase here.</p>'+projectsCloseoutStepBar(view,"osint",{done:!pending})
}
function projectsCloseoutSummaryHtml(view){
const counts=view.counts||{}
const tiles=[["Removed",counts.removed||0],["Client informed",counts.client_informed||0],["Not applicable",counts.not_applicable||0],["Still open",counts.todo||0]].map((tile)=>'<div class="pj-co-tile'+(tile[0]==="Still open"&&tile[1]?" is-warning":"")+'"><b>'+tile[1]+'</b><span>'+projectsEscape(tile[0])+'</span></div>').join("")
const steps='<ul class="pj-co-facts">'+projectsCloseoutSteps(view).map((entry)=>'<li class="is-'+projectsEscape(entry.status)+'">'+projectsIconHtml(entry.status==="done"?"check":entry.status==="skipped"?"close":"clock")+'<span>'+projectsEscape(entry.label)+'</span><span class="pj-pick-detail">'+projectsEscape(PROJECTS_CLOSEOUT_STATUS_LABELS[entry.status]||"Open")+(entry.detail?": "+projectsEscape(entry.detail):"")+'</span></li>').join("")+'</ul>'
return '<div class="pj-co-tiles">'+tiles+'</div>'+steps
}
function projectsCloseoutArchiveHtml(view,ui){
const archived=!!(view.project&&view.project.archived)
const confirm=(ui||{}).archiving&&!archived?'<div class="pj-co-confirm"><p class="pj-card-note">Archive '+projectsEscape(view.project.name)+'? It leaves the project list and becomes read only. You can restore it from the Archive at any time.</p><div class="pj-co-add-foot">'+projectsCloseoutButton("archive-cancel","Cancel")+projectsCloseoutButton("archive-confirm","Archive project","primary")+'</div></div>':""
return projectsCloseoutSummaryHtml(view)+(typeof projectsLessonsCloseoutHtml==="function"?projectsLessonsCloseoutHtml(view,ui||{}):"")+'<div class="pj-co-actions">'+projectsCloseoutButton("record","Export close-out record")+(archived?'<span class="pj-co-step-state is-done">The project is archived.</span>':(ui||{}).archiving?"":projectsCloseoutButton("archive","Archive project...","primary"))+'</div>'+confirm+projectsCloseoutStepBar(view,"archive",{done:false})
}
function projectsCloseoutStepHtml(view,step,ui){
const entry=projectsCloseoutStepOf(view,step)
if(!entry)return ""
const body=step==="cleanup"?projectsCloseoutCleanupHtml(view,ui):step==="schedules"?projectsCloseoutSchedulesHtml(view):step==="report"?projectsCloseoutReportHtml(view):step==="manifest"?projectsCloseoutManifestHtml(view):step==="osint"?projectsCloseoutOsintHtml(view,ui):projectsCloseoutArchiveHtml(view,ui)
return '<section class="pj-co-step" data-step="'+projectsEscape(step)+'"><h3 class="pj-co-step-title">'+projectsEscape(entry.label)+'</h3><p class="pj-card-note">'+projectsEscape(PROJECTS_CLOSEOUT_STEP_HELP[step]||"")+'</p>'+body+'</section>'
}
function projectsCloseoutHtml(view,step,ui){return '<div class="pj-co">'+projectsCloseoutRailHtml(view,step)+'<div class="pj-co-pane">'+projectsCloseoutStepHtml(view,step,ui)+'</div></div>'}
function projectsCloseoutActions(view,step){
const actions=[{id:"cancel",label:"Close",kind:"ghost"}]
if(projectsCloseoutNeighbour(view,step,-1))actions.push({id:"back",label:"Back",kind:"ghost"})
if(projectsCloseoutNeighbour(view,step,1))actions.push({id:"next",label:"Next",kind:"primary"})
return actions
}
function projectsCloseoutDraw(){
const ui=projectsCloseoutUi
if(!ui.card||!ui.view)return
const pane=ui.card.body.querySelector(".pj-co-pane")
const scroll=pane?pane.scrollTop:0
ui.card.body.innerHTML=projectsCloseoutHtml(ui.view,ui.step,ui)
const fresh=ui.card.body.querySelector(".pj-co-pane")
if(fresh)fresh.scrollTop=scroll
ui.card.setActions(projectsCloseoutActions(ui.view,ui.step))
const progress=projectsCloseoutProgress(ui.view)
ui.card.setStatus(progress.complete?"Close-out complete":progress.text)
}
function projectsCloseoutApply(view,message){
if(!view)return
projectsCloseoutUi.view=view
projectsCloseoutDraw()
if(message)projectsSay(message)
}
function projectsCloseoutRun(method,args,message,after){
const ui=projectsCloseoutUi
if(!ui.card)return Promise.resolve(null)
ui.card.setBusy(true)
return projectsCall(method,args).then((view)=>{
ui.card.setBusy(false)
if(typeof after==="function")after(view)
projectsCloseoutApply(view,typeof message==="function"?message(view):message)
return view
}).catch((error)=>{ui.card.setBusy(false);ui.card.setStatus(projectsErrorText(error,"Could not save"),"error");return null})
}
function projectsCloseoutGo(step){
const ui=projectsCloseoutUi
if(!step||!ui.view||!projectsCloseoutStepOf(ui.view,step))return
ui.step=step;ui.adding=false;ui.erasing="";ui.archiving=false
projectsCloseoutDraw()
projectsCall("closeout_set_step",[ui.view.project.id,step]).catch(()=>{})
}
function projectsCloseoutStepSet(status){
const ui=projectsCloseoutUi
const open=(ui.view.counts||{}).todo||0
const acknowledge=ui.step==="cleanup"&&status==="done"&&open>0
if(acknowledge&&!ui.leaving){ui.leaving=true;ui.card.setStatus("Click again to finish with "+projectsPlural(open,"item")+" still open. They are listed as open in the record.","warning");return}
ui.leaving=false
projectsCloseoutRun("closeout_step",[ui.view.project.id,ui.step,status,acknowledge])
}
function projectsCloseoutAfterArchive(){
if(typeof projectsReload==="function")Promise.resolve(projectsReload()).catch(()=>{})
if(typeof projectsNotify==="function"&&projectsCloseoutUi.view)projectsNotify("update",projectsCloseoutUi.view.project)
}
function projectsCloseoutClick(event){
const ui=projectsCloseoutUi
const button=event.target.closest("[data-pj-co]")
if(!button||button.disabled||!ui.view)return
const action=button.dataset.pjCo,id=ui.view.project.id
if(action!=="step-done")ui.leaving=false
if(action==="go")projectsCloseoutGo(button.dataset.step)
else if(action==="filter"){ui.filter=button.dataset.filter||"all";projectsCloseoutDraw()}
else if(action==="add"){ui.adding=true;projectsCloseoutDraw();const input=ui.card.body.querySelector('[data-pj-co-form="add"] [name="description"]');if(input)input.focus()}
else if(action==="add-cancel"){ui.adding=false;projectsCloseoutDraw()}
else if(action==="rescan")projectsCloseoutRun("closeout_rescan",[id],(view)=>view.added?projectsPlural(view.added,"new item")+" found":"Nothing new found")
else if(action==="item-delete"){const row=button.closest("[data-item-id]");if(row)projectsCloseoutRun("closeout_item_delete",[Number(row.dataset.itemId)])}
else if(action==="evidence"){if(typeof projectsItemsOpen==="function"){ui.card.close("action");projectsItemsOpen({kind:button.dataset.kind,ref:button.dataset.ref})}}
else if(action==="step-done")projectsCloseoutStepSet("done")
else if(action==="step-skip")projectsCloseoutStepSet("skipped")
else if(action==="step-open")projectsCloseoutStepSet("open")
else if(action==="pause")projectsCloseoutRun("closeout_pause_schedules",[id],(view)=>projectsPlural(view.paused_now||0,"schedule")+" paused")
else if(action==="finalize"){const picked=typeof projectsFinalizeRead==="function"?projectsFinalizeRead(ui.card.body).reports:[];if(!picked.length){ui.card.setStatus("Pick a report first.","error");return}projectsCloseoutRun("closeout_finalize_reports",[id,picked],(view)=>projectsPlural((view.finalized||[]).length,"report")+" marked final"+((view.failed||[]).length?", "+view.failed.length+" could not be changed":""))}
else if(action==="manifest")projectsCloseoutRun("closeout_manifest_build",[id],"Evidence manifest built and signed")
else if(action==="erase"){const row=button.closest("[data-target-id]");ui.erasing=row?row.dataset.targetId:"";projectsCloseoutDraw();const input=ui.card.body.querySelector('[data-pj-co-form="erase"] [name="confirm"]');if(input)input.focus()}
else if(action==="erase-cancel"){ui.erasing="";projectsCloseoutDraw()}
else if(action==="lessons"){if(typeof projectsLessonsOpen==="function")projectsLessonsOpen(ui.view.project,()=>{ui.lessons=null;projectsCloseoutDraw()})}
else if(action==="archive"){ui.archiving=true;projectsCloseoutDraw()}
else if(action==="archive-cancel"){ui.archiving=false;projectsCloseoutDraw()}
else if(action==="archive-confirm"){ui.archiving=false;projectsCloseoutRun("closeout_archive",[id,true],"Project archived",projectsCloseoutAfterArchive)}
else if(action==="record"){ui.card.setBusy(true);projectsCall("closeout_record_export",[id]).then((saved)=>{ui.card.setBusy(false);if(saved)projectsSay("Close-out record saved")}).catch((error)=>{ui.card.setBusy(false);ui.card.setStatus(projectsErrorText(error,"Could not export the record"),"error")})}
}
function projectsCloseoutChange(event){
const ui=projectsCloseoutUi
const field=event.target.closest("[data-pj-co-field]")
if(!field||!ui.view)return
const name=field.dataset.pjCoField
const row=field.closest("[data-item-id]")
if(row&&(name==="state"||name==="note")){
const item=(ui.view.items||[]).find((entry)=>String(entry.id)===row.dataset.itemId)
if(!item||String(item[name]||"")===field.value)return
projectsCloseoutRun("closeout_item_update",[item.id,{[name]:field.value}])
return
}
const profile=field.closest("[data-target-id]")
if(profile&&name==="plan")projectsCloseoutRun("closeout_osint_plan",[ui.view.project.id,profile.dataset.targetId,field.value],field.value?"Erase date planned":"Erase date cleared")
}
function projectsCloseoutSubmit(event){
const ui=projectsCloseoutUi
const form=event.target.closest("[data-pj-co-form]")
if(!form||!ui.view)return
event.preventDefault()
if(form.dataset.pjCoForm==="add"){
const payload={description:form.elements.description.value,category:form.elements.category.value,target:form.elements.target.value}
if(!payload.description.trim()){ui.card.setStatus("Describe what was left.","error");return}
projectsCloseoutRun("closeout_item_add",[ui.view.project.id,payload],"Item added",()=>{ui.adding=false;ui.filter="all"})
return
}
const target=ui.erasing
projectsCloseoutRun("closeout_osint_erase",[ui.view.project.id,target,form.elements.confirm.value],(view)=>"OSINT data erased"+(view.erase_note?". "+view.erase_note:""),()=>{ui.erasing=""})
}
function projectsCloseoutOpen(project){
if(!project||typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
const ui=projectsCloseoutUi
return projectsCall("closeout_open",[project.id]).then((view)=>{
if(!view)return null
Object.assign(ui,{view,step:projectsCloseoutStartStep(view),filter:"all",adding:false,erasing:"",archiving:false,leaving:false})
const card=LoyaProfileCard.open({title:"Close out engagement",subtitle:project.name,icon:"checklist",size:"xl",className:"pj-co-card",body:projectsCloseoutHtml(view,ui.step,ui),closeOnBackdrop:false,actions:projectsCloseoutActions(view,ui.step),onAction:(id)=>{
if(id==="back"||id==="next"){projectsCloseoutGo(projectsCloseoutNeighbour(ui.view,ui.step,id==="back"?-1:1));return false}
},onClose:()=>{ui.card=null;ui.view=null}})
ui.card=card
card.body.addEventListener("click",projectsCloseoutClick)
card.body.addEventListener("change",projectsCloseoutChange)
card.body.addEventListener("submit",projectsCloseoutSubmit)
projectsCloseoutDraw()
if(view.added)projectsSay(projectsPlural(view.added,"cleanup item")+" collected")
return card
}).catch((error)=>{projectsSay(projectsErrorText(error,"Could not open the close-out"),"error");return null})
}
if(typeof module!=="undefined"&&module.exports)module.exports={projectsCloseoutStartStep,projectsCloseoutNeighbour,projectsCloseoutProgress,projectsCloseoutFilterItems,projectsCloseoutHtml,projectsCloseoutStepHtml,projectsCloseoutActions,projectsCloseoutOpen}
