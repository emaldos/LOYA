const RTK_KIND_LABELS={terminal:"Terminal command",batch:"Background job",chain:"Command chain",flow:"Chain diagram",agent:"External agent"}
const RTK_REFRESH_MS=2000
let rtkState={overlay:null,tasks:[],choices:{},query:"",busy:false,timer:null,before:null}
function rtkEscape(text){
return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function rtkDefaultChoice(task){
return task&&task.can_keep?"keep":"stop"
}
function rtkMergeChoices(tasks,choices){
const merged={}
;(tasks||[]).forEach((task)=>{
const previous=choices?choices[task.id]:undefined
merged[task.id]=previous==="stop"||(previous==="keep"&&task.can_keep)?previous:rtkDefaultChoice(task)
})
return merged
}
function rtkSetChoice(tasks,choices,id,choice){
const task=(tasks||[]).find((entry)=>entry.id===id)
if(!task||(choice!=="keep"&&choice!=="stop"))return choices
if(choice==="keep"&&!task.can_keep)return choices
return Object.assign({},choices,{[id]:choice})
}
function rtkSetAll(tasks,choices,choice){
let next=Object.assign({},choices)
;(tasks||[]).forEach((task)=>{next=rtkSetChoice(tasks,next,task.id,choice)})
return next
}
function rtkTaskText(task){
return [task.name,RTK_KIND_LABELS[task.kind]||task.kind,task.target,task.detail].filter(Boolean).join(" ").toLowerCase()
}
function rtkFilterTasks(tasks,query){
const words=String(query||"").toLowerCase().split(/\s+/).filter(Boolean)
if(!words.length)return (tasks||[]).slice()
return (tasks||[]).filter((task)=>{const text=rtkTaskText(task);return words.every((word)=>text.indexOf(word)>=0)})
}
function rtkPayload(tasks,choices){
const keep=[],stop=[]
;(tasks||[]).forEach((task)=>{(choices[task.id]==="keep"&&task.can_keep?keep:stop).push(task.id)})
return {keep,stop}
}
function rtkElapsed(started,now){
const start=Date.parse(started||"")
if(!isFinite(start))return ""
const seconds=Math.max(0,Math.floor(((now===undefined?Date.now():now)-start)/1000))
if(seconds<60)return seconds+"s"
if(seconds<3600)return Math.floor(seconds/60)+"m "+(seconds%60)+"s"
return Math.floor(seconds/3600)+"h "+Math.floor((seconds%3600)/60)+"m"
}
function rtkSummary(tasks,choices){
const payload=rtkPayload(tasks,choices)
if(!tasks.length)return "Nothing is running any more."
return payload.keep.length+" kept running, "+payload.stop.length+" stopped when LOYA closes"
}
function rtkRowHtml(task,choice,now){
const elapsed=rtkElapsed(task.started,now)
const meta=[RTK_KIND_LABELS[task.kind]||task.kind,task.target,task.detail,elapsed].filter(Boolean).join(" - ")
const keepButton=task.can_keep?'<button type="button" class="rtk-toggle rtk-keep'+(choice==="keep"?" active":"")+'" data-choice="keep" aria-pressed="'+(choice==="keep")+'">Keep running</button>':'<span class="rtk-only-stop" title="'+rtkEscape(task.keep_note||"This task runs inside LOYA and stops when it closes")+'">Stops on close</span>'
return '<div class="rtk-row" data-task="'+rtkEscape(task.id)+'"><span class="rtk-dot '+rtkEscape(choice)+'"></span><span class="rtk-main"><span class="rtk-name" title="'+rtkEscape(task.name)+'">'+rtkEscape(task.name||"Task")+'</span><span class="rtk-meta">'+rtkEscape(meta)+'</span></span><span class="rtk-actions"><button type="button" class="rtk-toggle rtk-stop'+(choice==="stop"?" active":"")+'" data-choice="stop" aria-pressed="'+(choice==="stop")+'">Stop</button>'+keepButton+'</span></div>'
}
function rtkListHtml(tasks,choices,query,now){
const shown=rtkFilterTasks(tasks,query)
if(!tasks.length)return '<div class="rtk-empty">Nothing is running any more. LOYA can close.</div>'
if(!shown.length)return '<div class="rtk-empty">No running task matches the search.</div>'
return shown.map((task)=>rtkRowHtml(task,choices[task.id],now)).join("")
}
function rtkRender(){
const overlay=rtkState.overlay
if(!overlay)return
const list=overlay.querySelector(".rtk-list")
const top=list.scrollTop
const focused=list.contains(document.activeElement)?document.activeElement:null
const focusedRow=focused?focused.closest(".rtk-row"):null
const focusedChoice=focused?focused.dataset.choice:""
list.innerHTML=rtkListHtml(rtkState.tasks,rtkState.choices,rtkState.query)
list.scrollTop=top
if(focusedRow){
const again=Array.from(list.querySelectorAll(".rtk-row")).find((row)=>row.dataset.task===focusedRow.dataset.task)
const button=again?again.querySelector('[data-choice="'+focusedChoice+'"]'):null
if(button)button.focus()
}
overlay.querySelector(".rtk-summary").textContent=rtkSummary(rtkState.tasks,rtkState.choices)
overlay.querySelector('[data-act="keep-all"]').disabled=!rtkState.tasks.some((task)=>task.can_keep)
overlay.querySelector('[data-act="stop-all"]').disabled=!rtkState.tasks.length
overlay.querySelectorAll(".rtk-foot button").forEach((button)=>{if(button.dataset.act==="close"||button.dataset.act==="cancel")button.disabled=rtkState.busy})
}
function rtkApplyTasks(tasks){
rtkState.tasks=Array.isArray(tasks)?tasks:[]
rtkState.choices=rtkMergeChoices(rtkState.tasks,rtkState.choices)
rtkRender()
}
function rtkRefresh(){
return bridgeCall("window.running_tasks").then(rtkApplyTasks).catch(()=>{})
}
function rtkClose(){
if(rtkState.timer){clearInterval(rtkState.timer);rtkState.timer=null}
if(rtkState.overlay){rtkState.overlay.remove();rtkState.overlay=null}
document.removeEventListener("keydown",rtkOnKey,true)
const before=rtkState.before
rtkState.before=null
try{if(before&&typeof before.focus==="function"&&document.contains(before))before.focus()}catch(_){}
}
function rtkConfirmClose(){
if(rtkState.busy)return Promise.resolve(false)
rtkState.busy=true
rtkRender()
return bridgeCall("window.close_with_tasks",[rtkPayload(rtkState.tasks,rtkState.choices)]).then(()=>true).catch((err)=>{
rtkState.busy=false
rtkRender()
if(typeof showToast==="function")showToast(err&&err.message?err.message:"LOYA could not close","error")
return false
})
}
function rtkOnKey(e){
if(!rtkState.overlay)return
const box=rtkState.overlay.querySelector(".confirm-box")
if(typeof confirmTrapKey==="function"&&confirmTrapKey(e,box,rtkClose))return
if(e.key==="Escape"){e.preventDefault();rtkClose()}
}
function rtkOnClick(e){
const toggle=e.target.closest(".rtk-toggle")
if(toggle){
const row=toggle.closest(".rtk-row")
if(row){rtkState.choices=rtkSetChoice(rtkState.tasks,rtkState.choices,row.dataset.task,toggle.dataset.choice);rtkRender()}
return
}
const action=e.target.closest("[data-act]")
if(!action)return
const act=action.dataset.act
if(act==="stop-all"){rtkState.choices=rtkSetAll(rtkState.tasks,rtkState.choices,"stop");rtkRender()}
else if(act==="keep-all"){rtkState.choices=rtkSetAll(rtkState.tasks,rtkState.choices,"keep");rtkRender()}
else if(act==="cancel")rtkClose()
else if(act==="close")rtkConfirmClose()
}
function rtkBuild(){
const overlay=document.createElement("div")
overlay.className="confirm-overlay rtk-overlay"
overlay.innerHTML='<div class="confirm-box confirm-box-wide glass-panel rtk-box" role="dialog" aria-modal="true" aria-labelledby="rtkTitle"><div class="confirm-message" id="rtkTitle">Tasks are still running</div><div class="rtk-intro">Choose what happens to each one when LOYA closes. Kept tasks go on in the background and show up again in the Jobs drawer next time.</div><input type="text" class="rtk-search" placeholder="Search running tasks..." spellcheck="false" autocomplete="off" aria-label="Search running tasks"><div class="rtk-list" role="list"></div><div class="rtk-summary"></div><div class="confirm-actions rtk-foot"><button type="button" data-act="stop-all">Stop all</button><button type="button" data-act="keep-all">Keep all</button><span class="rtk-spacer"></span><button type="button" class="confirm-cancel" data-act="cancel">Cancel</button><button type="button" class="confirm-ok danger" data-act="close">Close LOYA</button></div></div>'
overlay.addEventListener("click",rtkOnClick)
overlay.querySelector(".rtk-search").addEventListener("input",(e)=>{rtkState.query=e.target.value;rtkRender()})
return overlay
}
function runningTasksOpen(){
if(rtkState.overlay)return rtkRefresh()
return bridgeCall("window.running_tasks").then((tasks)=>{
if(!Array.isArray(tasks)||!tasks.length)return bridgeCall("window.close_with_tasks",[{keep:[],stop:[]}])
rtkState.before=document.activeElement
rtkState.query=""
rtkState.busy=false
rtkState.choices={}
rtkState.overlay=rtkBuild()
document.body.appendChild(rtkState.overlay)
document.addEventListener("keydown",rtkOnKey,true)
rtkApplyTasks(tasks)
rtkState.timer=setInterval(rtkRefresh,RTK_REFRESH_MS)
try{rtkState.overlay.querySelector(".rtk-search").focus()}catch(_){}
}).catch((err)=>{if(typeof showToast==="function")showToast(err&&err.message?err.message:"Could not list running tasks","error")})
}
