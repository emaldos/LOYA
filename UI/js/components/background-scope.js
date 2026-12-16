const BACKGROUND_SCOPE_FADE_MILLISECONDS=170
const BACKGROUND_SCOPE_RETRY_MILLISECONDS=3000
const BACKGROUND_SCOPE_KINDS=["workspace","project"]
const BACKGROUND_SCOPE_TINTS=[["","Theme colors"],["#3b82f6","Blue"],["#14b8a6","Teal"],["#22c55e","Green"],["#f59e0b","Amber"],["#ef4444","Red"],["#ec4899","Pink"],["#a855f7","Violet"],["#94a3b8","Grey"]]
const BACKGROUND_SCOPE_STYLE_LABELS={"":"Same as the app",calm:"Calm",aurora:"Aurora",constellation:"Constellation",grid:"Grid horizon",matrix:"Matrix rain",noise:"Noise gradient",none:"None"}
const BACKGROUND_SCOPE_STYLE_ORDER=["","calm","aurora","constellation","grid","matrix","noise","none"]
const backgroundScopeState={scopes:{},loaded:false,loading:null,lastLoad:0,workspaceId:"",applied:"",swap:0,timers:[],editing:false,started:false}
function backgroundScopeKey(kind,id){
const name=String(id===undefined||id===null?"":id).trim()
return BACKGROUND_SCOPE_KINDS.indexOf(kind)!==-1&&/^[A-Za-z0-9_.-]{1,80}$/.test(name)?kind+":"+name:""
}
function backgroundScopeClean(raw){
if(!raw||typeof raw!=="object")return null
const style=typeof raw.style==="string"?raw.style.trim().toLowerCase():""
const tint=typeof raw.tint==="string"?raw.tint.trim().toLowerCase():""
const value={style:Object.prototype.hasOwnProperty.call(BACKGROUND_SCOPE_STYLE_LABELS,style)?style:"",tint:/^#[0-9a-f]{6}$/.test(tint)?tint:""}
return value.style||value.tint?value:null
}
function backgroundScopeChain(context){
const situation=context||{}
return [["project",situation.viewedProjectUid],["project",situation.boundProjectUid],["workspace",situation.workspaceId]].map(([kind,id])=>backgroundScopeKey(kind,id)).filter((key,index,keys)=>key&&keys.indexOf(key)===index)
}
function backgroundScopePick(scopes,context){
const source=scopes&&typeof scopes==="object"?scopes:{}
const picked={style:"",tint:"",keys:[]}
backgroundScopeChain(context).forEach((key)=>{
const value=backgroundScopeClean(source[key])
if(!value)return
let used=false
if(!picked.style&&value.style){picked.style=value.style;used=true}
if(!picked.tint&&value.tint){picked.tint=value.tint;used=true}
if(used)picked.keys.push(key)
})
return picked.style||picked.tint?picked:null
}
function backgroundScopeSignature(value){return value?value.style+"|"+value.tint:""}
function backgroundScopeEngine(){return typeof window!=="undefined"&&window.backgroundEngine&&typeof window.backgroundEngine.setScope==="function"?window.backgroundEngine:null}
function backgroundScopeLocked(){
const overlay=document.getElementById("lockOverlay")
return !!overlay&&!!overlay.classList&&!overlay.classList.contains("hidden")
}
function backgroundScopeContext(){
const page=document.querySelector(".page.active")
const onProjects=!!page&&page.dataset&&page.dataset.page==="projects"
const viewed=onProjects&&typeof projectsState!=="undefined"&&projectsState&&projectsState.current?projectsState.current.uid:""
const bound=typeof termActiveBinding==="function"?termActiveBinding():null
return {viewedProjectUid:viewed||"",boundProjectUid:bound&&bound.uid?bound.uid:"",workspaceId:backgroundScopeState.workspaceId}
}
function backgroundScopeShow(value,instant){
const engine=backgroundScopeEngine()
if(!engine)return false
const signature=backgroundScopeSignature(value)
if(signature===backgroundScopeState.applied)return false
backgroundScopeState.applied=signature
const token=backgroundScopeState.swap+=1
const layer=document.getElementById("appBackground")
const still=document.documentElement.getAttribute("data-motion")==="reduce"
if(instant||still||!layer||!layer.classList||backgroundScopeLocked()){
if(layer&&layer.classList)layer.classList.remove("background-swapping")
engine.setScope(value)
return true
}
layer.classList.add("background-swapping")
setTimeout(()=>{
if(token!==backgroundScopeState.swap)return
engine.setScope(value)
layer.classList.remove("background-swapping")
},BACKGROUND_SCOPE_FADE_MILLISECONDS)
return true
}
function backgroundScopeLoad(){
if(backgroundScopeState.loading)return backgroundScopeState.loading
if(typeof bridgeCall!=="function"||backgroundScopeLocked())return Promise.resolve(false)
backgroundScopeState.lastLoad=Date.now()
backgroundScopeState.loading=Promise.all([bridgeCall("theme.background_scopes"),bridgeCall("targets.list_workspaces")]).then(([saved,workspaces])=>{
backgroundScopeState.scopes=saved&&saved.scopes&&typeof saved.scopes==="object"?saved.scopes:{}
const active=(Array.isArray(workspaces)?workspaces:[]).find((workspace)=>workspace&&workspace.active)
backgroundScopeState.workspaceId=active?String(active.id):""
backgroundScopeState.loaded=true
return true
}).catch(()=>false).then((done)=>{
backgroundScopeState.loading=null
if(done)backgroundScopeSync()
return done
})
return backgroundScopeState.loading
}
function backgroundScopeSync(){
if(backgroundScopeState.editing)return null
if(!backgroundScopeState.loaded){
if(Date.now()-backgroundScopeState.lastLoad>=BACKGROUND_SCOPE_RETRY_MILLISECONDS)backgroundScopeLoad()
return null
}
const picked=backgroundScopePick(backgroundScopeState.scopes,backgroundScopeContext())
backgroundScopeShow(picked)
return picked
}
function backgroundScopeSchedule(){
if(backgroundScopeState.timers.length)return
;[140,900].forEach((delay)=>backgroundScopeState.timers.push(setTimeout(()=>{
backgroundScopeState.timers.shift()
backgroundScopeSync()
},delay)))
}
function backgroundScopeReload(){
backgroundScopeState.loaded=false
backgroundScopeState.lastLoad=0
return backgroundScopeLoad()
}
function backgroundScopeEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function backgroundScopeEditorHtml(value){
const current=value||{style:"",tint:""}
const cells=BACKGROUND_SCOPE_STYLE_ORDER.map((style)=>'<button type="button" class="set-background-cell background-scope-cell'+(style===current.style?" active":"")+'" role="radio" aria-checked="'+(style===current.style?"true":"false")+'" data-scope-style="'+style+'">'+(style?'<canvas class="set-background-thumb" width="320" height="180" data-style="'+style+'"></canvas>':'<span class="set-background-thumb background-scope-inherit"><i class="icon icon-refresh" aria-hidden="true"></i></span>')+'<span>'+backgroundScopeEscape(BACKGROUND_SCOPE_STYLE_LABELS[style])+'</span></button>').join("")
const tints=BACKGROUND_SCOPE_TINTS.map(([tint,label])=>'<button type="button" class="background-scope-tint'+(tint===current.tint?" active":"")+(tint?"":" background-scope-tint-theme")+'" role="radio" aria-checked="'+(tint===current.tint?"true":"false")+'" data-scope-tint="'+tint+'" data-tint-name="'+(tint?label.toLowerCase():"theme")+'" title="'+backgroundScopeEscape(label)+'" aria-label="'+backgroundScopeEscape(label)+'"></button>').join("")
return '<div class="background-scope-editor"><div class="background-scope-label" id="backgroundScopeStyleLabel">Style</div><div class="set-background-grid background-scope-grid" role="radiogroup" aria-labelledby="backgroundScopeStyleLabel">'+cells+'</div><div class="background-scope-label" id="backgroundScopeTintLabel">Tint</div><div class="background-scope-tints" role="radiogroup" aria-labelledby="backgroundScopeTintLabel">'+tints+'</div><p class="background-scope-note">Intensity, speed and the pointer effect stay as set in Settings &gt; Appearance.</p></div>'
}
function backgroundScopePaintEditor(root,value){
const engine=backgroundScopeEngine()
if(!engine||typeof backgroundPaintThumbnail!=="function")return
const palette=engine.palette()
root.querySelectorAll("canvas.set-background-thumb").forEach((canvas)=>backgroundPaintThumbnail(canvas,canvas.getAttribute("data-style"),palette,document))
}
function backgroundScopeMarkEditor(root,value){
root.querySelectorAll("[data-scope-style]").forEach((cell)=>{
const active=cell.getAttribute("data-scope-style")===value.style
cell.classList.toggle("active",active)
cell.setAttribute("aria-checked",active?"true":"false")
})
root.querySelectorAll("[data-scope-tint]").forEach((cell)=>{
const active=cell.getAttribute("data-scope-tint")===value.tint
cell.classList.toggle("active",active)
cell.setAttribute("aria-checked",active?"true":"false")
})
}
function backgroundScopeSave(kind,id,value){
const key=backgroundScopeKey(kind,id)
if(!key||typeof bridgeCall!=="function")return Promise.reject(new Error("This background cannot be pinned here."))
return bridgeCall("theme.set_background_scope",[kind,String(id),backgroundScopeClean(value)]).then((saved)=>{
backgroundScopeState.scopes=saved&&saved.scopes&&typeof saved.scopes==="object"?saved.scopes:{}
backgroundScopeState.loaded=true
return backgroundScopeState.scopes
})
}
function backgroundScopeOpenEditor(kind,id,name){
const key=backgroundScopeKey(kind,id)
if(!key||typeof LoyaProfileCard==="undefined"||!LoyaProfileCard||typeof LoyaProfileCard.open!=="function"){
if(typeof showToast==="function")showToast("The background picker is not available here.","error")
return null
}
const saved=backgroundScopeClean(backgroundScopeState.scopes[key])
const value=Object.assign({style:"",tint:""},saved||{})
const root=document.createElement("div")
root.innerHTML=backgroundScopeEditorHtml(value)
const preview=()=>{
const engine=backgroundScopeEngine()
const layer=document.getElementById("appBackground")
backgroundScopeState.swap+=1
if(layer&&layer.classList)layer.classList.remove("background-swapping")
if(engine)engine.setScope(backgroundScopeClean(value))
backgroundScopePaintEditor(root,value)
backgroundScopeMarkEditor(root,value)
}
root.addEventListener("click",(event)=>{
const target=event.target&&typeof event.target.closest==="function"?event.target.closest("[data-scope-style],[data-scope-tint]"):null
if(!target)return
if(target.hasAttribute("data-scope-style"))value.style=target.getAttribute("data-scope-style")
else value.tint=target.getAttribute("data-scope-tint")
preview()
})
const finish=()=>{
const engine=backgroundScopeEngine()
backgroundScopeState.editing=false
backgroundScopeState.applied=backgroundScopeSignature(engine?engine.scope():null)
backgroundScopeSync()
}
backgroundScopeState.editing=true
const card=LoyaProfileCard.open({title:"Background for this "+kind,icon:"image",subtitle:name||"",size:"md",className:"background-scope-card",body:root,closeOnBackdrop:true,actions:[{id:"clear",label:"Use the app background",kind:"ghost",disabled:!saved},{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Pin background",kind:"primary"}],onClose:finish,onAction:(action)=>{
if(action==="cancel"){card.close("action");return null}
if(card.setBusy)card.setBusy(true)
return backgroundScopeSave(kind,id,action==="clear"?null:value).then(()=>{
card.close("action")
if(typeof showStatusIsland==="function")showStatusIsland(action==="clear"||!backgroundScopeClean(value)?"Background pin removed":"Background pinned")
}).catch((error)=>{
if(card.setBusy)card.setBusy(false)
if(typeof showToast==="function")showToast(error&&error.message?error.message:"Could not save the background","error")
})
}})
preview()
const chosen=root.querySelector(".background-scope-cell.active")
if(chosen&&typeof chosen.focus==="function")chosen.focus()
return card
}
function backgroundScopeDecorateWorkspaces(popover){
if(!popover||typeof popover.querySelectorAll!=="function")return 0
let added=0
popover.querySelectorAll(".tgt-profile-row").forEach((row)=>{
const apply=row.querySelector(".tgt-profile-apply[data-id]")
if(!apply||row.querySelector("[data-background-workspace]"))return
const id=apply.dataset.id
if(!backgroundScopeKey("workspace",id))return
const label=apply.querySelector("span")
const button=document.createElement("button")
button.type="button"
button.className="tgt-profile-delete background-scope-open"+(backgroundScopeClean(backgroundScopeState.scopes[backgroundScopeKey("workspace",id)])?" is-pinned":"")
button.dataset.backgroundWorkspace=id
button.setAttribute("aria-label","Workspace background")
button.title="Workspace background"
button.innerHTML='<i class="icon icon-image" aria-hidden="true"></i>'
button.addEventListener("click",(event)=>{
event.stopPropagation()
if(typeof closeModal==="function")closeModal()
backgroundScopeOpenEditor("workspace",id,label?label.textContent:id)
})
apply.insertAdjacentElement("afterend",button)
added+=1
})
return added
}
function backgroundScopeRegister(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("projects.actions",{id:"background",label:"Background",icon:"icon-image",order:85,allowArchived:true,run:(project)=>project&&project.uid?backgroundScopeOpenEditor("project",project.uid,project.name||""):null})
return true
}
function backgroundScopeStart(){
if(backgroundScopeState.started)return
backgroundScopeState.started=true
backgroundScopeRegister()
;["loya:page-shown","loya:projects-changed"].forEach((name)=>document.addEventListener(name,backgroundScopeSchedule))
;["loya:live-target-changed","loya:target-keys-changed"].forEach((name)=>document.addEventListener(name,()=>{backgroundScopeReload()}))
document.addEventListener("click",backgroundScopeSchedule,{capture:true,passive:true})
document.addEventListener("keyup",backgroundScopeSchedule,{capture:true,passive:true})
backgroundScopeLoad()
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&typeof document.addEventListener==="function"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",backgroundScopeStart)
else backgroundScopeStart()
}
if(typeof module!=="undefined"&&module.exports)module.exports={BACKGROUND_SCOPE_FADE_MILLISECONDS,BACKGROUND_SCOPE_TINTS,BACKGROUND_SCOPE_STYLE_ORDER,backgroundScopeState,backgroundScopeKey,backgroundScopeClean,backgroundScopeChain,backgroundScopePick,backgroundScopeSignature,backgroundScopeShow,backgroundScopeSync,backgroundScopeLoad,backgroundScopeSave,backgroundScopeEditorHtml,backgroundScopeDecorateWorkspaces,backgroundScopeOpenEditor,backgroundScopeRegister,backgroundScopeStart}
