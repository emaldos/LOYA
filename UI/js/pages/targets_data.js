const TGT_DATA_AREAS=[{id:"loot",label:"Loot",icon:"key",mount:(host)=>lootMount(host),refresh:()=>lootRefresh(),count:()=>lootCount()}]
const tgtDataState={nav:null,body:null,active:"",hosts:{}}
function tgtDataEscape(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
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
tgtDataState.nav.innerHTML=tgtDataNavHtml(TGT_DATA_AREAS,tgtDataState.active||(TGT_DATA_AREAS[0]||{}).id,tgtDataCounts(TGT_DATA_AREAS))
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
area.mount(host)
tgtDataState.hosts[area.id]=host
return host
}
function tgtDataShow(areaId){
const area=tgtDataAreaById(TGT_DATA_AREAS,areaId)
if(!area)return Promise.resolve(false)
tgtDataState.active=area.id
if(typeof tgtState!=="undefined")tgtState.dataArea=area.id
const host=tgtDataHost(area)
Object.keys(tgtDataState.hosts).forEach((key)=>tgtDataState.hosts[key].classList.toggle("hidden",key!==area.id))
if(host)host.classList.remove("hidden")
tgtDataRenderNav()
return Promise.resolve(area.refresh()).then(()=>{tgtDataRenderNav();return true})
}
function tgtDataRefresh(){
const area=tgtDataAreaById(TGT_DATA_AREAS,tgtDataState.active)
if(!area||!tgtDataState.hosts[area.id])return Promise.resolve()
return Promise.resolve(area.refresh()).then(()=>tgtDataRenderNav())
}
if(typeof module!=="undefined"&&module.exports)module.exports={TGT_DATA_AREAS,tgtDataAreaById,tgtDataNavHtml,tgtDataCounts}
