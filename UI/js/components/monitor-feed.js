const LoyaMonitorFeed=(()=>{
const core=typeof module!=="undefined"&&module.exports&&typeof require==="function"?require("./monitor-feed-core.js"):{MFC_KINDS,MFC_SEVERITIES,MFC_SOURCES,MFC_PAGE,mfcNormalize,mfcTime,mfcClock,mfcGroupDays,mfcTitle,mfcMeta,mfcOrigin,mfcFilterPayload,mfcFiltersActive,mfcCountsText,mfcEmptyText,mfcBadgeHtml,mfcCardHtml,mfcKind,mfcSeverity}
let dialog=null
function element(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text)
Object.keys(attributes||{}).forEach((name)=>{if(attributes[name]!==false&&attributes[name]!==undefined&&attributes[name]!==null)node.setAttribute(name,String(attributes[name]))})
return node
}
function icon(name){return element("i","icon "+String(name).replace(/[^a-z0-9-]/gi,""),"",{"aria-hidden":"true"})}
function call(method,args){return typeof bridgeCall==="function"?bridgeCall("monitor."+method,args||[]):Promise.reject(new Error("bridge missing"))}
function errorText(error,fallback){
const text=String(error&&error.message?error.message:error||"").replace(/^Error:\s*/,"").trim()
return text&&text.length<300?text:fallback
}
function option(select,value,label){select.appendChild(element("option","",label,{value}))}
function rowNode(item){
const row=element("li","mf-row mf-row-"+item.severity,"",{"data-monitor-id":item.id})
const mark=element("span","mf-mark mf-mark-"+item.severity,"",{title:core.mfcSeverity(item.severity).label+" severity"})
mark.appendChild(icon(core.mfcKind(item.kind).icon))
row.appendChild(mark)
const text=element("div","mf-text")
const head=element("div","mf-head")
head.appendChild(element("span","mf-title mf-change-"+item.change,core.mfcTitle(item)))
if(item.count===1)head.appendChild(element("span","mf-label",item.label))
if(item.masked)head.appendChild(element("span","mf-chip mf-chip-masked","Masked",{title:"Personal data is masked in this feed"}))
text.appendChild(head)
const meta=core.mfcMeta(item)
if(meta)text.appendChild(element("div","mf-detail",meta))
text.appendChild(element("div","mf-origin",core.mfcOrigin(item)))
row.appendChild(text)
const side=element("div","mf-side")
side.appendChild(element("span","mf-severity mf-severity-"+item.severity,core.mfcSeverity(item.severity).label))
side.appendChild(element("span","mf-when",core.mfcClock(core.mfcTime(item.at))))
if(item.compare&&typeof LoyaScreenshotCompare!=="undefined")LoyaScreenshotCompare.attach(side,text,item.compare)
row.appendChild(side)
return row
}
function mount(container,context){
const settings=context||{}
const projectId=settings.projectId===undefined||settings.projectId===null?(settings.id===undefined?null:settings.id):settings.projectId
const state={severity:"",kind:"",source:"",targetId:"",since:"",until:"",items:[],result:null,loading:false,error:"",token:0,alive:true}
const root=element("div","mf-panel")
const toolbar=element("div","mf-toolbar","",{role:"group","aria-label":"Filter changes"})
const levels=element("div","mf-segment","",{role:"group","aria-label":"Severity"})
const levelButtons=[{id:"",label:"All"}].concat(core.MFC_SEVERITIES).map((level)=>{const button=element("button","mf-segment-button",level.label,{type:"button","data-monitor-level":level.id,"aria-pressed":"false"});levels.appendChild(button);return button})
const kindSelect=element("select","mf-select","",{"aria-label":"Kind of change"})
option(kindSelect,"","All kinds")
core.MFC_KINDS.forEach((kind)=>option(kindSelect,kind.id,kind.plural))
const targetSelect=element("select","mf-select","",{"aria-label":"Profile"})
option(targetSelect,"","All profiles")
const sourceSelect=element("select","mf-select","",{"aria-label":"Source"})
option(sourceSelect,"","All sources")
core.MFC_SOURCES.forEach((source)=>option(sourceSelect,source.id,source.label))
const since=element("input","mf-date","",{type:"date","aria-label":"From date",title:"From date"})
const until=element("input","mf-date","",{type:"date","aria-label":"To date",title:"To date"})
const refresh=element("button","mf-button","",{type:"button",title:"Check again","aria-label":"Check again"})
refresh.appendChild(icon("icon-refresh"))
const notify=element("button","mf-link","",{type:"button",title:"Send new changes to your ntfy, Gotify or Matrix server"})
notify.appendChild(icon("icon-bell"))
notify.appendChild(element("span","","Notify me"))
toolbar.append(levels,kindSelect,targetSelect,sourceSelect,since,until,refresh,notify)
const status=element("div","mf-status","",{role:"status","aria-live":"polite"})
const notes=element("div","mf-notes")
const list=element("div","mf-list","",{"aria-busy":"false"})
const more=element("button","mf-button mf-more is-hidden","Show older",{type:"button"})
root.append(toolbar,status,notes,list,more)
container.textContent=""
container.appendChild(root)
function paintLevels(){levelButtons.forEach((button)=>{const on=button.dataset.monitorLevel===state.severity;button.classList.toggle("is-on",on);button.setAttribute("aria-pressed",on?"true":"false")})}
function paintTargets(){
const targets=state.result&&Array.isArray(state.result.targets)?state.result.targets:[]
const keep=state.targetId
while(targetSelect.options.length>1)targetSelect.remove(1)
targets.slice(0,300).forEach((target)=>option(targetSelect,String(target.id||""),String(target.name||"Profile")))
targetSelect.value=keep
if(targetSelect.value!==keep){state.targetId="";targetSelect.value=""}
targetSelect.classList.toggle("is-hidden",targets.length<2)
}
function paint(){
paintLevels()
list.setAttribute("aria-busy",state.loading?"true":"false")
list.textContent=""
notes.textContent=""
if(state.error){
status.textContent=""
list.appendChild(element("p","mf-empty is-error",state.error))
more.classList.add("is-hidden")
return
}
if(state.loading&&!state.items.length){
status.textContent="Loading changes..."
more.classList.add("is-hidden")
return
}
const result=state.result||{total:0}
status.textContent=core.mfcCountsText(result)+(result.masked&&result.total?". Personal values are masked.":"")
;(Array.isArray(result.notes)?result.notes:[]).slice(0,4).forEach((note)=>notes.appendChild(element("p","mf-note",String(note).slice(0,300))))
if(!state.items.length){
list.appendChild(element("p","mf-empty",core.mfcEmptyText(result,core.mfcFiltersActive(state)>0)))
more.classList.add("is-hidden")
return
}
core.mfcGroupDays(state.items).forEach((group)=>{
const section=element("section","mf-day")
section.appendChild(element("h5","mf-day-label",group.label))
const rows=element("ul","mf-rows")
group.items.forEach((item)=>rows.appendChild(rowNode(item)))
section.appendChild(rows)
list.appendChild(section)
})
more.classList.toggle("is-hidden",!result.more)
more.disabled=state.loading
}
function load(append){
const token=++state.token
state.loading=true;state.error=""
if(!append)state.items=[]
paint()
return call("feed",[projectId,core.mfcFilterPayload(state,append?state.items.length:0)]).then((result)=>{
if(!state.alive||token!==state.token)return
state.loading=false
state.result=result&&typeof result==="object"?result:{total:0,items:[]}
const fresh=(Array.isArray(state.result.items)?state.result.items:[]).map(core.mfcNormalize)
state.items=append?state.items.concat(fresh):fresh
paintTargets()
paint()
}).catch((error)=>{
if(!state.alive||token!==state.token)return
state.loading=false
state.error=errorText(error,"The changes could not be loaded")
paint()
})
}
levels.addEventListener("click",(event)=>{const button=event.target.closest("[data-monitor-level]");if(!button)return;state.severity=button.dataset.monitorLevel;load(false)})
kindSelect.addEventListener("change",()=>{state.kind=kindSelect.value;load(false)})
targetSelect.addEventListener("change",()=>{state.targetId=targetSelect.value;load(false)})
sourceSelect.addEventListener("change",()=>{state.source=sourceSelect.value;load(false)})
since.addEventListener("change",()=>{state.since=since.value;load(false)})
until.addEventListener("change",()=>{state.until=until.value;load(false)})
refresh.addEventListener("click",()=>load(false))
more.addEventListener("click",()=>load(true))
notify.addEventListener("click",()=>{closeDialog();if(typeof openSettingsTab==="function")openSettingsTab("extensions",{focus:"#setChannelsBox"})})
load(false)
return ()=>{state.alive=false;state.token++}
}
function closeDialog(){
const open=dialog
dialog=null
if(open&&open.card&&typeof open.card.close==="function")open.card.close("api")
if(open&&typeof open.cleanup==="function")open.cleanup()
}
function open(projectId,title){
if(typeof LoyaProfileCard==="undefined")return null
closeDialog()
const body=element("div","mf-dialog")
const cleanup=mount(body,{projectId:projectId===undefined?null:projectId})
const card=LoyaProfileCard.open({title:"What changed",subtitle:title||"Every profile of this workspace",icon:"monitor",size:"lg",className:"mf-card-dialog",body,actions:[{id:"close",label:"Close"}],onAction:(id,opened)=>{if(id==="close")opened.close("action")},onClose:()=>{if(dialog&&dialog.card===card)dialog=null;cleanup()}})
dialog={card,cleanup}
return card
}
function handleClick(event){
const control=event.target&&event.target.closest?event.target.closest("[data-monitor-act]"):null
if(!control)return
event.preventDefault()
event.stopPropagation()
if(control.dataset.monitorAct==="open")open(null)
}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("projects.tabs",{id:"changes",label:"Changes",icon:"icon-monitor",order:55,mount:(container,project)=>mount(container,{projectId:project&&project.id})})
return true
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("click",handleClick,true)
register()
return {mount,open,closeDialog,register,rowNode,cardHtml:core.mfcCardHtml,badgeHtml:core.mfcBadgeHtml}
})()
if(typeof window!=="undefined")window.LoyaMonitorFeed=LoyaMonitorFeed
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaMonitorFeed}
