const TGT_DATA_AREAS=[{id:"loot",label:"Loot",icon:"key",mount:(host)=>lootMount(host),refresh:()=>lootRefresh(),count:()=>lootCount()}]
const TGT_DATA_POINT="targets.workspace_views"
const TGT_PROFILE_VIEW_POINT="targets.profile_views"
const TGT_PROFILE_VIEW_RESERVED=["form","osint"]
const tgtDataState={nav:null,body:null,active:"",hosts:{},cleanups:{}}
function tgtDataEscape(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function tgtDataExtensionArea(spec,context){
const safe=String(spec.id).replace(/[^a-z0-9_-]/gi,"")
return {id:safe,label:String(spec.label||spec.id),icon:spec.icon||"list",order:Number(spec.order)||100,extension:spec,mount:(host)=>spec.mount(host,context()),refresh:(host)=>typeof spec.refresh==="function"?spec.refresh(host,context()):undefined,count:()=>typeof spec.count==="function"?spec.count():null}
}
function tgtDataAreasFrom(builtIn,extensions,context){
const taken=new Set((builtIn||[]).map((area)=>area.id))
const extra=(extensions||[]).filter((spec)=>spec&&spec.id&&typeof spec.mount==="function").map((spec)=>tgtDataExtensionArea(spec,context||(()=>({})))).filter((area)=>area.id&&!taken.has(area.id))
return (builtIn||[]).concat(extra).sort((first,second)=>(Number(first.order)||0)-(Number(second.order)||0))
}
function tgtProfileViewsFrom(extensions,reserved){
const taken=new Set(reserved||TGT_PROFILE_VIEW_RESERVED)
const views=[]
;(extensions||[]).forEach((spec)=>{
if(!spec||!spec.id||typeof spec.mount!=="function")return
const id=String(spec.id).replace(/[^a-z0-9_-]/gi,"")
if(!id||taken.has(id))return
taken.add(id)
views.push({id,label:String(spec.label||spec.id),icon:String(spec.icon||"list").replace(/^icon-/,"").replace(/[^a-z0-9-]/gi,"")||"list",order:Number(spec.order)||100,spec})
})
return views.sort((first,second)=>first.order-second.order||first.id.localeCompare(second.id))
}
function tgtProfileViews(){return tgtProfileViewsFrom(typeof LoyaExtensions!=="undefined"?LoyaExtensions.list(TGT_PROFILE_VIEW_POINT):[])}
function tgtDataContext(){
const workspaces=typeof tgtState!=="undefined"&&Array.isArray(tgtState.workspaces)?tgtState.workspaces:[]
const active=workspaces.find((workspace)=>workspace.active)
return {workspace_id:active?active.id:"",workspace_name:active?active.name:"",targets:()=>(typeof tgtState!=="undefined"&&tgtState.targets)||[],show:(areaId)=>tgtDataShow(areaId),refreshNav:()=>tgtDataRenderNav()}
}
function tgtDataAreas(){
const extensions=typeof LoyaExtensions!=="undefined"?LoyaExtensions.list(TGT_DATA_POINT):[]
return tgtDataAreasFrom(TGT_DATA_AREAS,extensions,tgtDataContext)
}
function tgtDataAreaById(areas,areaId){return (areas||[]).find((area)=>area.id===areaId)||(areas||[])[0]||null}
function tgtDataNavHtml(areas,activeId,counts){
return (areas||[]).map((area)=>{
const on=area.id===activeId
const count=counts&&counts[area.id]!==undefined&&counts[area.id]!==null?`<span class="pf-data-count">${tgtDataEscape(counts[area.id])}</span>`:""
return `<button type="button" class="pf-data-pill${on?" is-active":""}" data-data-area-id="${tgtDataEscape(area.id)}" aria-pressed="${on?"true":"false"}"><i class="icon icon-${tgtDataEscape(String(area.icon||"list").replace(/[^a-z0-9-]/gi,""))}"></i><span>${tgtDataEscape(area.label)}</span>${count}</button>`
}).join("")
}
function tgtDataCounts(areas){
const counts={}
;(areas||[]).forEach((area)=>{try{counts[area.id]=typeof area.count==="function"?area.count():null}catch(err){counts[area.id]=null}})
return counts
}
function tgtDataRenderNav(){
if(!tgtDataState.nav)return
const areas=tgtDataAreas()
tgtDataState.nav.innerHTML=tgtDataNavHtml(areas,tgtDataState.active||(areas[0]||{}).id,tgtDataCounts(areas))
}
function tgtDataInit(nav,body){
tgtDataState.nav=nav
tgtDataState.body=body
if(nav&&!nav.dataset.wired){
nav.dataset.wired="1"
nav.addEventListener("click",(event)=>{const pill=event.target.closest("[data-data-area-id]");if(pill)tgtDataShow(pill.dataset.dataAreaId)})
}
tgtDataRenderNav()
}
function tgtDataHost(area){
if(tgtDataState.hosts[area.id])return tgtDataState.hosts[area.id]
const body=tgtDataState.body||document.getElementById("pfDataBody")
if(!body)return null
let host=body.querySelector(`[data-data-area="${area.id}"]`)
if(!host){
host=document.createElement("section")
host.className="pf-data-area hidden"
host.dataset.dataArea=area.id
host.setAttribute("aria-label",area.label)
body.appendChild(host)
}
try{
const cleanup=area.mount(host)
if(typeof cleanup==="function")tgtDataState.cleanups[area.id]=cleanup
}catch(error){
if(typeof console!=="undefined")console.warn("Data view "+area.id+" failed",error)
if(area.extension)host.textContent="This view could not be shown."
}
tgtDataState.hosts[area.id]=host
return host
}
function tgtDataRunRefresh(area){
try{return Promise.resolve(area.refresh(tgtDataState.hosts[area.id])).catch((error)=>{if(typeof console!=="undefined")console.warn("Data view "+area.id+" refresh failed",error)})}
catch(error){if(typeof console!=="undefined")console.warn("Data view "+area.id+" refresh failed",error);return Promise.resolve()}
}
function tgtDataShow(areaId){
const area=tgtDataAreaById(tgtDataAreas(),areaId)
if(!area)return Promise.resolve(false)
tgtDataState.active=area.id
if(typeof tgtState!=="undefined")tgtState.dataArea=area.id
const host=tgtDataHost(area)
Object.keys(tgtDataState.hosts).forEach((key)=>tgtDataState.hosts[key].classList.toggle("hidden",key!==area.id))
if(host)host.classList.remove("hidden")
tgtDataRenderNav()
return tgtDataRunRefresh(area).then(()=>{tgtDataRenderNav();return true})
}
function tgtDataRefresh(){
const area=tgtDataAreaById(tgtDataAreas(),tgtDataState.active)
if(!area||!tgtDataState.hosts[area.id])return Promise.resolve()
return tgtDataRunRefresh(area).then(()=>tgtDataRenderNav())
}
if(typeof module!=="undefined"&&module.exports)module.exports={TGT_DATA_AREAS,TGT_DATA_POINT,TGT_PROFILE_VIEW_POINT,TGT_PROFILE_VIEW_RESERVED,tgtProfileViewsFrom,tgtDataAreaById,tgtDataNavHtml,tgtDataCounts,tgtDataAreasFrom,tgtDataExtensionArea}
