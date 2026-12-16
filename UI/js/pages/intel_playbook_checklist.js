const IntelPlaybookChecklistCore=(()=>{
const PHASES=[["contain","Contain"],["investigate","Investigate"],["recover","Recover"],["report","Report"]]
const TITLE_MAX=300
const PROJECT_TASKS_MAX=500
function esc(value){return String(value==null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function titleOf(text){
const title=String(text==null?"":text).split(/\s+/).filter(Boolean).join(" ")
return title.length>TITLE_MAX?title.slice(0,TITLE_MAX-3).trimEnd()+"...":title
}
function titleKey(title){return titleOf(title).toLowerCase()}
function tasks(playbook){
const out=[],seen=new Set()
const phases=playbook&&playbook.phases&&typeof playbook.phases==="object"?playbook.phases:{}
PHASES.forEach((phase)=>{
;(Array.isArray(phases[phase[0]])?phases[phase[0]]:[]).forEach((step)=>{
const title=titleOf(step&&step.text)
if(!title||seen.has(title.toLowerCase()))return
seen.add(title.toLowerCase())
out.push({title,phase:phase[0]})
})
})
return out
}
function fresh(wanted,openTasks){
const taken=new Set((Array.isArray(openTasks)?openTasks:[]).map((task)=>titleKey(task&&task.title)))
return (wanted||[]).filter((task)=>!taken.has(task.title.toLowerCase()))
}
function room(overview){
const total=overview&&typeof overview.tasks_total==="number"?overview.tasks_total:0
return Math.max(0,PROJECT_TASKS_MAX-total)
}
function projectLabel(project){
const name=String((project&&project.name)||"Project")
const client=String((project&&project.client)||"")
return client?name+" ("+client+")":name
}
function usable(projects){return (Array.isArray(projects)?projects:[]).filter((project)=>project&&project.id!==undefined&&project.id!==null&&!project.archived)}
function plural(count,word){return count+" "+word+(count===1?"":"s")}
function dialogHtml(playbook,projects){
const count=tasks(playbook).length
const options=projects.map((project)=>'<option value="'+esc(project.id)+'">'+esc(projectLabel(project))+"</option>").join("")
return '<p class="intel-checklist-text">'+esc(plural(count,"step"))+" of <strong>"+esc(playbook.title)+'</strong> become open tasks in the project checklist, grouped as Contain, Investigate, Recover and Report. Steps that are already open tasks there are skipped.</p><label class="intel-checklist-field"><span>Project</span><select class="set-select" data-intel-checklist-project aria-label="Project">'+options+"</select></label>"
}
function resultText(added,skipped,projectName){
if(!added)return "Every step of this playbook is already an open task in "+projectName
return plural(added,"task")+" added to "+projectName+(skipped?", "+skipped+" already there":"")
}
return {PHASES,TITLE_MAX,PROJECT_TASKS_MAX,esc,titleOf,titleKey,tasks,fresh,room,projectLabel,usable,plural,dialogHtml,resultText}
})()
const intelPlaybookChecklistState={busy:false}
function intelPlaybookChecklistToast(message,type){if(typeof showToast==="function")showToast(message,type)}
function intelPlaybookChecklistError(error,fallback){return error&&error.message?String(error.message):fallback}
function intelPlaybookChecklistButton(list){
const meta=list?list.querySelector(".intel-playbook-meta"):null
if(!meta||meta.querySelector('[data-intel-act="playbookchecklist"]')||typeof bridgeCall!=="function")return
const button=document.createElement("button")
button.type="button"
button.className="set-btn"
button.dataset.intelAct="playbookchecklist"
button.title="Add the steps of this playbook to a project as checklist tasks"
button.textContent="Use as project checklist"
meta.appendChild(button)
}
function intelPlaybookChecklistAdd(projectId,wanted){
let added=0
function next(position){
if(position>=wanted.length)return Promise.resolve(added)
return bridgeCall("projects.task_add",[projectId,wanted[position].title,"",wanted[position].phase]).then(()=>{added+=1;return next(position+1)})
}
return next(0).catch((error)=>{error.added=added;throw error})
}
function intelPlaybookChecklistApply(playbook,project){
const core=IntelPlaybookChecklistCore
const all=core.tasks(playbook)
const name=core.projectLabel(project)
return bridgeCall("projects.overview",[project.id]).then((overview)=>{
const wanted=core.fresh(all,overview&&overview.tasks_open)
if(!wanted.length){intelPlaybookChecklistToast(core.resultText(0,all.length,name));return 0}
if(wanted.length>core.room(overview))throw new Error("A project can hold up to "+core.PROJECT_TASKS_MAX+" tasks. This project has no room for "+core.plural(wanted.length,"more task")+".")
return intelPlaybookChecklistAdd(project.id,wanted).then((added)=>{
intelPlaybookChecklistToast(core.resultText(added,all.length-wanted.length,name))
return bridgeCall("projects.event_add",[project.id,{kind:"entry",title:core.titleOf("Playbook added as checklist: "+playbook.title),detail:core.plural(added,"task")+" from the Intel hub playbook."}]).then(()=>added).catch(()=>added)
})
}).catch((error)=>{
const done=error&&error.added?core.plural(error.added,"task")+" added, then it stopped: ":""
intelPlaybookChecklistToast(done+intelPlaybookChecklistError(error,"Could not add the checklist"),"error")
return 0
})
}
function intelPlaybookChecklistUse(playbook){
const core=IntelPlaybookChecklistCore
if(!playbook||intelPlaybookChecklistState.busy||typeof bridgeCall!=="function")return Promise.resolve(0)
if(!core.tasks(playbook).length){intelPlaybookChecklistToast("This playbook has no steps","error");return Promise.resolve(0)}
intelPlaybookChecklistState.busy=true
return bridgeCall("projects.list",[false,false]).then((found)=>{
const projects=core.usable(found)
if(!projects.length){intelPlaybookChecklistToast("Create a project first, then use the playbook as its checklist","error");return 0}
if(typeof appConfirm!=="function")return 0
const asked=appConfirm("Use as project checklist",{bodyHtml:core.dialogHtml(playbook,projects),okLabel:"Add tasks",wide:true})
const select=document.querySelector(".confirm-overlay [data-intel-checklist-project]")
if(select)try{select.focus()}catch(error){}
return Promise.resolve(asked).then((agreed)=>{
if(agreed!==true)return 0
const picked=projects.find((project)=>String(project.id)===String(select?select.value:projects[0].id))||projects[0]
return intelPlaybookChecklistApply(playbook,picked)
})
}).catch((error)=>{intelPlaybookChecklistToast(intelPlaybookChecklistError(error,"Could not read the projects"),"error");return 0}).then((added)=>{intelPlaybookChecklistState.busy=false;return added})
}
if(typeof module!=="undefined"&&module.exports)module.exports=IntelPlaybookChecklistCore
