const PROFILES_DEFAULT_KIND="host"
const PROFILES_KIND_FALLBACK=[{id:"organization",label:"Organization"},{id:"host",label:"Host"},{id:"web_application",label:"Web application"},{id:"network",label:"Network"},{id:"custom",label:"Custom"}]
const PROFILES_COUNT_WORDS=[["hosts","host","hosts"],["ports_open","open port","open ports"],["domains","domain","domains"],["applications","application","applications"],["employees","employee","employees"],["findings","finding","findings"]]
const PROFILES_HEADLINE_KEYS=["ipv4","domain","url"]
const PROFILES_ENGAGEMENT_LABELS={not_started:"Not Started",in_progress:"In Progress",compromised:"Compromised",reported:"Reported"}
const PROFILES_SORT_COLUMNS=[["name","Profile","asc"],["status","Status","asc"],["engagement","Engagement","asc"],["updated","Updated","desc"]]
const profilesSortState={key:"name",direction:"asc"}
function profilesEscape(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function profilesKinds(catalog){
const kinds=catalog&&Array.isArray(catalog.kinds)?catalog.kinds.filter((kind)=>kind&&kind.id):[]
return kinds.length?kinds.map((kind)=>({id:String(kind.id),label:String(kind.label||kind.id),sections:Array.isArray(kind.sections)?kind.sections.length:0})):PROFILES_KIND_FALLBACK.map((kind)=>({id:kind.id,label:kind.label,sections:0}))
}
function profilesKindLabel(kind,catalog){
const hit=profilesKinds(catalog).find((entry)=>entry.id===kind)
return hit?hit.label:String(kind||"Host").replace(/_/g," ")
}
function profilesHeadline(summary){
const headline=(summary&&summary.headline)||{}
const key=PROFILES_HEADLINE_KEYS.find((name)=>String(headline[name]||"").trim())
return key?{key,value:String(headline[key]).trim()}:{key:"",value:""}
}
function profilesCountsText(counts){
counts=counts||{}
const parts=PROFILES_COUNT_WORDS.filter(([key])=>(counts[key]|0)>0).slice(0,3).map(([key,one,many])=>counts[key]+" "+(counts[key]===1?one:many))
if(parts.length)return parts.join(", ")
const values=counts.values|0
return values?values+" value"+(values===1?"":"s"):"Empty"
}
function profilesRelativeTime(iso,now){
const time=Date.parse(String(iso||""))
if(isNaN(time))return ""
const seconds=Math.max(0,Math.round(((now===undefined?Date.now():now)-time)/1000))
if(seconds<60)return "just now"
if(seconds<3600)return Math.floor(seconds/60)+"m ago"
if(seconds<86400)return Math.floor(seconds/3600)+"h ago"
if(seconds<86400*30)return Math.floor(seconds/86400)+"d ago"
return new Date(time).toISOString().slice(0,10)
}
function profilesSortValue(summary,key){
if(key==="status")return summary.status==="live"?0:1
if(key==="engagement"){const position=Object.keys(PROFILES_ENGAGEMENT_LABELS).indexOf(summary.engagement_status||"not_started");return position<0?99:position}
if(key==="updated"){const time=Date.parse(String(summary.updated||""));return isNaN(time)?0:time}
return String(summary.name||"").toLowerCase()
}
function profilesCompare(first,second,sort){
const key=sort&&sort.key||"name"
const sign=sort&&sort.direction==="desc"?-1:1
const firstValue=profilesSortValue(first,key),secondValue=profilesSortValue(second,key)
const primary=typeof firstValue==="string"?firstValue.localeCompare(secondValue):firstValue-secondValue
if(primary)return primary*sign
return String(first.name||"").toLowerCase().localeCompare(String(second.name||"").toLowerCase())
}
function profilesNextSort(sort,key){
const column=PROFILES_SORT_COLUMNS.find((entry)=>entry[0]===key)
if(!column)return {key:sort.key,direction:sort.direction}
if(sort.key===key)return {key,direction:sort.direction==="asc"?"desc":"asc"}
return {key,direction:column[2]}
}
function profilesSortButtonHtml(column,sort){
const active=sort.key===column[0]
return `<button type="button" class="pf-sort${active?" is-active is-"+sort.direction:""}" data-sort="${column[0]}">${column[1]}<i class="icon icon-arrow-down pf-sort-caret" aria-hidden="true"></i></button>`
}
function profilesRenderSortHeaders(){
const table=document.querySelector(".pf-list-table")
if(!table)return
table.querySelectorAll("thead th").forEach((cell)=>{
const column=PROFILES_SORT_COLUMNS.find((entry)=>entry[0]===cell.dataset.sortKey||entry[1]===cell.textContent.trim())
if(!column)return
cell.dataset.sortKey=column[0]
cell.setAttribute("aria-sort",profilesSortState.key===column[0]?(profilesSortState.direction==="asc"?"ascending":"descending"):"none")
cell.innerHTML=profilesSortButtonHtml(column,profilesSortState)
})
}
function profilesBindSortHeaders(){
const table=document.querySelector(".pf-list-table")
if(!table)return
profilesRenderSortHeaders()
table.querySelector("thead").addEventListener("click",(event)=>{
const button=event.target.closest("[data-sort]")
if(!button)return
const next=profilesNextSort(profilesSortState,button.dataset.sort)
profilesSortState.key=next.key
profilesSortState.direction=next.direction
profilesRenderSortHeaders()
const again=table.querySelector('thead [data-sort="'+next.key+'"]')
if(again)again.focus()
tgtGoToTablePage("targets",0)
})
}
function profilesTagMatch(tags,tagFilter){
const wanted=(tagFilter&&Array.isArray(tagFilter.tags)?tagFilter.tags:[]).map((tag)=>String(tag).toLowerCase())
if(!wanted.length)return true
const have=new Set((Array.isArray(tags)?tags:[]).map((tag)=>String(tag).toLowerCase()))
return tagFilter.match==="all"?wanted.every((tag)=>have.has(tag)):wanted.some((tag)=>have.has(tag))
}
function profilesFilter(list,query,filters,catalog,sort){
filters=filters||{}
const needle=String(query||"").trim().toLowerCase()
return (list||[]).filter((summary)=>{
if(filters.liveOnly&&summary.status!=="live")return false
if(filters.engagement&&(summary.engagement_status||"not_started")!==filters.engagement)return false
if(!profilesTagMatch(summary.tags,filters.tags))return false
if(!needle)return true
const headline=summary.headline||{}
return [summary.name,profilesKindLabel(summary.kind,catalog)].concat(PROFILES_HEADLINE_KEYS.map((key)=>headline[key]||""),Array.isArray(summary.tags)?summary.tags:[]).join(" ").toLowerCase().includes(needle)
}).sort((first,second)=>profilesCompare(first,second,sort))
}
function profilesChipsHtml(summary){
if(typeof LoyaTags==="undefined")return ""
const projects=LoyaTags.projectChipsHtml(summary.projects||[],2)
const tags=LoyaTags.chips("profile",summary.id,summary.tags||[],{max:2})
return projects||tags?'<span class="pf-row-chips">'+projects+tags+"</span>":""
}
function profilesLoadDecorations(){
const ids=(tgtState.profiles||[]).map((summary)=>String(summary.id))
if(!ids.length||typeof bridgeCall!=="function")return Promise.resolve()
const tagsCall=bridgeCall("tags.of",["profile",ids]).catch(()=>null)
const projectsCall=typeof LoyaTags!=="undefined"?LoyaTags.projectChipsFor("target",ids):Promise.resolve({})
return Promise.all([tagsCall,projectsCall]).then(([tagMap,projectMap])=>{
let changed=false
tgtState.profiles.forEach((summary)=>{
const id=String(summary.id)
const tags=tagMap&&Array.isArray(tagMap[id])?tagMap[id]:(tagMap?[]:summary.tags||[])
const projects=projectMap&&Array.isArray(projectMap[id])?projectMap[id]:[]
if(JSON.stringify(tags)!==JSON.stringify(summary.tags||[])||JSON.stringify(projects)!==JSON.stringify(summary.projects||[]))changed=true
summary.tags=tags
summary.projects=projects
})
if(changed)profilesRender()
})
}
function profilesErrorText(err,fallback){
const message=err&&err.message?String(err.message):""
const marker=message.indexOf("errors:")
if(marker>=0){
try{
const errors=JSON.parse(message.slice(marker+7).trim())
if(Array.isArray(errors)&&errors.length)return errors.map((entry)=>String(entry&&entry.message||entry)).join(" ")
}catch(parseError){return message.slice(0,marker).trim()||fallback}
}
return message.replace(/^conflict:\s*/,"")||fallback
}
function profilesSelectedIds(selected,list){return (list||[]).filter((summary)=>selected&&selected.has(summary.id)).map((summary)=>summary.id)}
function profilesListLabel(shown,total,selectedCount){
if(selectedCount)return selectedCount+" selected"
if(!total)return ""
return shown===total?total+" profile"+(total===1?"":"s"):shown+" of "+total
}
function profilesRowHtml(summary,catalog,selected,now){
const live=summary.status==="live"
const archived=!!summary.archived
const picked=!!(selected&&selected.has(summary.id))
const engagement=summary.engagement_status||"not_started"
const headline=profilesHeadline(summary)
const name=profilesEscape(summary.name)
const chip=archived?'<span class="arch-chip">Archived</span>':""
const status=live?'<button type="button" class="tgt-status-badge tgt-status-live" data-row-act="live" aria-label="Live profile, click to stop using it"><span class="tgt-live-dot"></span><span>Live</span></button>':'<button type="button" class="tgt-status-badge tgt-status-not-used" data-row-act="live" aria-label="Make this the live profile"><span class="tgt-idle-dot"></span><span>Set live</span></button>'
const options=Object.keys(PROFILES_ENGAGEMENT_LABELS).map((value)=>`<option value="${value}"${value===engagement?" selected":""}>${PROFILES_ENGAGEMENT_LABELS[value]}</option>`).join("")
return `<tr class="tgt-row pf-list-row${live?" tgt-row-live":""}${archived?" tgt-row-archived":""}${picked?" is-selected":""}" data-row-id="${profilesEscape(summary.id)}"><td><input type="checkbox" class="pf-list-pick" aria-label="Select ${name}"${picked?" checked":""}></td><td class="tgt-cell-target"><div class="tgt-target"><span class="tgt-dot${live?" live":""}" aria-hidden="true"></span><div class="tgt-target-text"><button type="button" class="tgt-cell-name" data-row-act="open">${name}</button>${chip}<div class="tgt-target-hint"><span class="pf-kind-tag">${profilesEscape(profilesKindLabel(summary.kind,catalog))}</span>${headline.value?`<span class="tgt-hint-val">${profilesEscape(headline.value)}</span>`:""}</div>${profilesChipsHtml(summary)}</div></div></td><td class="tgt-col-status">${status}</td><td class="tgt-col-engagement"><select class="tgt-engagement-select tgt-engagement-${profilesEscape(engagement)}" data-row-engagement aria-label="Engagement status">${options}</select></td><td class="pf-col-holds"><span class="pf-holds">${profilesEscape(profilesCountsText(summary.counts))}</span></td><td class="pf-col-updated"><span class="pf-updated">${profilesEscape(profilesRelativeTime(summary.updated,now))}</span></td><td class="tgt-col-actions"><div class="tgt-row-actions"><button type="button" class="tgt-icon-btn" data-row-act="edit" aria-label="Edit ${name}"><i class="icon icon-edit"></i></button><button type="button" class="tgt-icon-btn" data-row-act="export" aria-label="Export ${name}"><i class="icon icon-upload"></i></button><button type="button" class="tgt-icon-btn" data-row-act="more" aria-haspopup="menu" aria-label="More actions for ${name}"><i class="icon icon-dots"></i></button></div></td></tr>`
}
function profilesSkeletonHtml(rows){return Array.from({length:rows},()=>'<tr class="pf-skeleton-row" aria-hidden="true"><td></td><td><span class="pf-skeleton"></span></td><td><span class="pf-skeleton"></span></td><td><span class="pf-skeleton"></span></td><td class="pf-col-holds"><span class="pf-skeleton"></span></td><td class="pf-col-updated"><span class="pf-skeleton"></span></td><td></td></tr>').join("")}
function profilesVisible(){return profilesFilter(tgtState.profiles,tgtState.search,tgtState.filters,tgtState.catalog,profilesSortState)}
function profilesFind(targetId){return tgtState.profiles.find((summary)=>String(summary.id)===String(targetId))||null}
function profilesEmptyHtml(total){
if(tgtState.loadError)return tgtEmptyHtml("icon-warning","Could not load profiles",profilesEscape(tgtState.loadError),"Try again","retry")
if(!total)return tgtEmptyHtml("icon-target","No profiles yet","A profile holds everything you know about one target: scope, company, network, applications and more.","New profile","add")
const query=String(tgtState.search||"").trim()
return tgtEmptyHtml("icon-search","Nothing matches",query?"No profile matches “"+profilesEscape(query)+"” with these filters.":"No profile matches these filters.","Clear search and filters","clear")
}
function profilesRender(){
const body=document.getElementById("tgtTableBody")
if(!body)return
const empty=document.getElementById("tgtEmptyMsg")
const table=body.closest("table")
if(tgtState.loading&&!tgtState.loaded){
body.innerHTML=profilesSkeletonHtml(6)
empty.classList.add("hidden")
table.classList.remove("hidden")
return
}
const list=profilesVisible()
const total=tgtState.profiles.length
const ids=new Set(tgtState.profiles.map((summary)=>summary.id))
tgtState.selected.forEach((targetId)=>{if(!ids.has(targetId))tgtState.selected.delete(targetId)})
const showList=list.length>0&&!tgtState.loadError
empty.classList.toggle("hidden",showList)
table.classList.toggle("hidden",!showList)
if(!showList)empty.innerHTML=profilesEmptyHtml(total)
const rows=tgtPageRows("targets",showList?list:[],profilesListLabel(list.length,total,tgtState.selected.size))
const now=Date.now()
body.innerHTML=rows.map((summary)=>profilesRowHtml(summary,tgtState.catalog,tgtState.selected,now)).join("")
if(typeof LoyaTags!=="undefined")LoyaTags.paint(body)
const pickAll=document.getElementById("pfListPickAll")
if(pickAll)pickAll.checked=rows.length>0&&rows.every((summary)=>tgtState.selected.has(summary.id))
profilesSyncExportButton()
}
function profilesSyncExportButton(){
const button=document.getElementById("pfExportBtn")
const label=button&&button.querySelector("span")
if(label)label.textContent=tgtState.selected.size?"Export "+tgtState.selected.size:"Export"
}
function profilesLoadCatalog(){
if(tgtState.catalog)return Promise.resolve(tgtState.catalog)
return bridgeCall("profiles.catalog").then((catalog)=>{tgtState.catalog=catalog||null;return tgtState.catalog}).catch(()=>null)
}
function profilesRefresh(){
tgtState.loading=true
if(!tgtState.loaded)profilesRender()
return Promise.all([bridgeCall("profiles.list",[typeof archSyncToggle==="function"?archSyncToggle("targets"):false]),profilesLoadCatalog()]).then(([list])=>{
const known=new Map((tgtState.profiles||[]).map((summary)=>[String(summary.id),summary]))
tgtState.profiles=(Array.isArray(list)?list:[]).map((summary)=>{const before=known.get(String(summary.id));return before?Object.assign({tags:before.tags,projects:before.projects},summary):summary})
tgtState.loadError=""
tgtState.loaded=true
}).catch((err)=>{tgtState.loadError=tgtErr(err,"The profile list did not load.")}).then(()=>{
tgtState.loading=false
profilesRender()
return profilesLoadDecorations()
})
}
function profilesClearFilters(){
const input=document.getElementById("pfListSearch")
if(input)input.value=""
tgtState.search=""
tgtState.filters.liveOnly=false
tgtState.filters.engagement=""
tgtState.filters.tags={tags:[],match:"any"}
if(profilesTagFilter)profilesTagFilter.clear()
const select=document.getElementById("pfEngagementFilter")
if(select)select.value=""
tgtSetChip("pfLiveFilter",false)
tgtSyncSearchClear("pfListSearch")
tgtGoToTablePage("targets",0)
}
function profilesShowTarget(targetId){
const matches=(summary)=>String(summary.id)===String(targetId)
if(!document.getElementById("tgtTableBody")||!tgtState.profiles.some(matches))return false
if(tgtState.tab!=="profiles")tgtSwitchTab("profiles")
if(!profilesVisible().some(matches))profilesClearFilters()
return tgtShowInTable("targets",profilesVisible(),matches,targetId)
}
function profilesOpenFormFor(targetId,options){
if(typeof profilesOpenForm!=="function"){showToast("The profile form is not available yet","error");return null}
return profilesOpenForm(targetId?String(targetId):"",Object.assign({onSaved:()=>profilesRefresh().then(()=>{if(targetId)profilesShowTarget(targetId)})},options||{}))
}
function profilesToggleLive(summary){
if(summary.archived){showToast("This profile is archived. Unarchive it before you use it.","error");return Promise.resolve()}
const wasLive=summary.status==="live"
return (wasLive?bridgeCall("profiles.clear_live",[]):bridgeCall("profiles.set_live",[summary.id])).then((list)=>{
if(archIncluded("targets"))return profilesRefresh()
tgtState.profiles=Array.isArray(list)?list:tgtState.profiles
profilesRender()
}).then(()=>{
showToast(wasLive?"No profile is live now":"Live profile: "+summary.name,undefined,{kind:"target",id:summary.id,name:summary.name})
document.dispatchEvent(new CustomEvent("loya:live-target-changed",{detail:{id:wasLive?"":summary.id}}))
}).catch((err)=>showToast(tgtErr(err,"Could not change the live profile"),"error"))
}
function profilesSetEngagement(summary,status){
return bridgeCall("profiles.set_engagement_status",[summary.id,status]).then((list)=>{
if(archIncluded("targets"))return profilesRefresh()
tgtState.profiles=Array.isArray(list)?list:tgtState.profiles
profilesRender()
}).catch((err)=>{showToast(tgtErr(err,"Update failed"),"error");profilesRender()})
}
function profilesArchive(summary){
const item={id:summary.id,title:summary.name,archived:!!summary.archived}
return (summary.archived?archUnarchive("targets",[item]):archArchive("targets",[item])).then((result)=>{if(result)return profilesRefresh()})
}
function profilesDelete(summary,skipConfirm){
const ask=skipConfirm?Promise.resolve(true):appConfirm(`Delete profile "${summary.name}"? It moves to the Recycle Bin.`,{okLabel:"Delete",danger:true})
return ask.then((yes)=>{
if(!yes)return
return bridgeCall("profiles.delete",[summary.id]).then(()=>{tgtState.selected.delete(summary.id);return profilesRefresh()}).catch((err)=>showToast(tgtErr(err,"Delete failed"),"error"))
})
}
function profilesRowMenu(summary,x,y){
openContextMenu([
{label:"Open",icon:"edit",fn:()=>profilesOpenFormFor(summary.id)},
{label:summary.status==="live"?"Stop live":"Set live",icon:"target",fn:()=>profilesToggleLive(summary)},
{label:"Export",icon:"upload",fn:()=>profilesOpenExport([summary.id])},
{label:"Import scan into this profile",icon:"flow-scan",fn:()=>tgtImpOpen(null,{destination:"profile",targetId:summary.id})},
{label:"Open loot of this profile",icon:"key",fn:()=>profilesOpenLoot(summary.id)},
...(typeof LoyaSshConnections!=="undefined"?[{label:"Connect over SSH",icon:"command-line",fn:()=>LoyaSshConnections.fromSummary(summary)}]:[]),
{sep:true},
{label:summary.archived?"Unarchive":"Archive",icon:summary.archived?"restore":"archive",fn:()=>profilesArchive(summary)},
{label:"Delete",icon:"trash",danger:true,fn:()=>profilesDelete(summary,false)}
],x,y)
}
function profilesOpenLoot(targetId){return profilesOpenFormFor(String(targetId),{view:"loot"})}
function profilesTogglePick(targetId,on){
if(on)tgtState.selected.add(targetId)
else tgtState.selected.delete(targetId)
profilesRender()
}
function profilesOnTableClick(event){
const row=event.target.closest(".pf-list-row")
if(!row)return
const summary=profilesFind(row.dataset.rowId)
if(!summary)return
if(event.target.classList.contains("pf-list-pick")){profilesTogglePick(summary.id,event.target.checked);return}
const button=event.target.closest("[data-row-act]")
if(!button){if(event.ctrlKey||event.metaKey)profilesTogglePick(summary.id,!tgtState.selected.has(summary.id));return}
const action=button.dataset.rowAct
if(action==="open"||action==="edit")profilesOpenFormFor(summary.id)
else if(action==="live")profilesToggleLive(summary)
else if(action==="export")profilesOpenExport([summary.id])
else if(action==="more"){const rect=button.getBoundingClientRect();profilesRowMenu(summary,rect.left,rect.bottom+4)}
}
function profilesBindTable(){
const body=document.getElementById("tgtTableBody")
body.addEventListener("click",profilesOnTableClick)
body.addEventListener("change",(event)=>{
if(!event.target.matches("[data-row-engagement]"))return
const row=event.target.closest(".pf-list-row")
const summary=row&&profilesFind(row.dataset.rowId)
if(summary)profilesSetEngagement(summary,event.target.value)
})
body.addEventListener("dblclick",(event)=>{
if(event.target.closest("button,select,input,.ui-select-trigger"))return
const row=event.target.closest(".pf-list-row")
if(row)profilesOpenFormFor(row.dataset.rowId)
})
body.addEventListener("contextmenu",(event)=>{
const row=event.target.closest(".pf-list-row")
const summary=row&&profilesFind(row.dataset.rowId)
if(!summary)return
event.preventDefault()
profilesRowMenu(summary,event.clientX,event.clientY)
})
document.getElementById("pfListPickAll").addEventListener("change",(event)=>{
const view=LoyaPager.slice(profilesVisible(),tgtState.pages.targets,tgtState.sizes.targets)
view.rows.forEach((summary)=>{if(event.target.checked)tgtState.selected.add(summary.id);else tgtState.selected.delete(summary.id)})
profilesRender()
})
document.getElementById("tgtEmptyMsg").addEventListener("click",(event)=>{
const button=event.target.closest("[data-empty-act]")
if(!button)return
if(button.dataset.emptyAct==="add")profilesOpenCreate()
else if(button.dataset.emptyAct==="retry")profilesRefresh()
else profilesClearFilters()
})
}
let profilesTagFilter=null
function profilesMountTagFilter(anchor){
if(typeof LoyaTags==="undefined"||typeof LoyaTags.filterBar!=="function"||!anchor||!anchor.parentNode)return
const slot=document.createElement("span")
slot.className="pf-tag-filter-slot"
anchor.parentNode.insertBefore(slot,anchor.nextSibling)
tgtState.filters.tags={tags:[],match:"any"}
profilesTagFilter=LoyaTags.filterBar(slot,"profile",(filter)=>{tgtState.filters.tags=filter;tgtGoToTablePage("targets",0)})
document.addEventListener("loya:tags-changed",()=>{if(tgtState.loaded)profilesLoadDecorations()})
}
function profilesBindToolbar(){
const search=document.getElementById("pfListSearch")
const apply=()=>{tgtState.search=search.value;tgtSyncSearchClear("pfListSearch");tgtGoToTablePage("targets",0)}
search.addEventListener("input",apply)
search.addEventListener("keydown",(event)=>{if(event.key==="Escape"&&search.value){event.stopPropagation();search.value="";apply()}})
document.querySelector('.tgt-search-clear[data-clear="pfListSearch"]').addEventListener("click",()=>{search.value="";apply();search.focus()})
document.getElementById("pfLiveFilter").addEventListener("click",()=>{tgtState.filters.liveOnly=!tgtState.filters.liveOnly;tgtSetChip("pfLiveFilter",tgtState.filters.liveOnly);tgtGoToTablePage("targets",0)})
const engagement=document.getElementById("pfEngagementFilter")
engagement.innerHTML='<option value="">All engagements</option>'+tgtEngagementOptionsHtml("")
engagement.addEventListener("change",()=>{tgtState.filters.engagement=engagement.value;tgtGoToTablePage("targets",0)})
profilesMountTagFilter(engagement)
archWireToggle(document.getElementById("tgtArchToggle"),"targets",()=>{tgtState.pages.targets=0;profilesRefresh()})
document.getElementById("pfImportBtn").addEventListener("click",profilesToggleImportMenu)
document.getElementById("pfExportBtn").addEventListener("click",()=>profilesOpenExport(profilesSelectedIds(tgtState.selected,tgtState.profiles)))
document.getElementById("pfNewBtn").addEventListener("click",()=>profilesOpenCreate())
}
function profilesCloseImportMenu(){
const menu=document.getElementById("pfImportMenu")
if(menu)menu.remove()
document.removeEventListener("mousedown",profilesImportMenuOutside,true)
document.removeEventListener("keydown",profilesImportMenuKeydown,true)
const button=document.getElementById("pfImportBtn")
if(button){button.classList.remove("open");button.setAttribute("aria-expanded","false")}
}
function profilesImportMenuOutside(event){
const menu=document.getElementById("pfImportMenu")
if(menu&&!menu.contains(event.target)&&!event.target.closest("#pfImportBtn"))profilesCloseImportMenu()
}
function profilesImportMenuKeydown(event){if(event.key==="Escape"){event.stopPropagation();profilesCloseImportMenu();const button=document.getElementById("pfImportBtn");if(button)button.focus()}}
const PROFILES_IMPORT_ITEMS=[{id:"scan",icon:"flow-scan",title:"Scan output",text:"nmap, masscan, nuclei, ffuf, httpx, subfinder, amass, dnsx, naabu, theHarvester, crt.sh and more, one profile per host or into one profile",run:()=>tgtImpOpen(null)},{id:"list",icon:"list",title:"List or CSV",text:"Addresses, domains, URLs, emails or employees into one profile",run:()=>tgtImpOpenList("")},{id:"file",icon:"file",title:"Profiles file",text:"A LOYA profiles export or an older targets export",run:()=>profilesOpenImport(null)}]
function profilesToggleImportMenu(){
if(document.getElementById("pfImportMenu")){profilesCloseImportMenu();return}
const button=document.getElementById("pfImportBtn")
const menu=document.createElement("div")
menu.id="pfImportMenu"
menu.className="tgt-menu glass-panel"
menu.setAttribute("role","menu")
menu.innerHTML=PROFILES_IMPORT_ITEMS.map((item)=>`<button type="button" class="tgt-menu-item" role="menuitem" data-import-item="${item.id}"><i class="icon icon-${item.icon}"></i><span><b>${item.title}</b><small>${item.text}</small></span></button>`).join("")
document.body.appendChild(menu)
const rect=button.getBoundingClientRect()
const width=menu.offsetWidth
menu.style.left=Math.round(Math.max(8,Math.min(rect.right-width,window.innerWidth-width-8)))+"px"
menu.style.top=Math.round(rect.bottom+6)+"px"
button.classList.add("open")
button.setAttribute("aria-expanded","true")
menu.addEventListener("click",(event)=>{
const entry=event.target.closest("[data-import-item]")
const item=entry&&PROFILES_IMPORT_ITEMS.find((candidate)=>candidate.id===entry.dataset.importItem)
if(!item)return
profilesCloseImportMenu()
item.run()
})
const first=menu.querySelector(".tgt-menu-item")
if(first)first.focus()
setTimeout(()=>{document.addEventListener("mousedown",profilesImportMenuOutside,true);document.addEventListener("keydown",profilesImportMenuKeydown,true)},0)
}
function profilesCreateBodyHtml(catalog){
const kinds=profilesKinds(catalog)
const fallback=kinds.some((kind)=>kind.id===PROFILES_DEFAULT_KIND)?PROFILES_DEFAULT_KIND:(kinds[0]||{}).id
const segments=kinds.map((kind)=>`<button type="button" class="pf-create-kind${kind.id===fallback?" is-on":""}" role="radio" aria-checked="${kind.id===fallback?"true":"false"}" tabindex="${kind.id===fallback?"0":"-1"}" data-kind="${profilesEscape(kind.id)}">${profilesEscape(kind.label)}</button>`).join("")
return `<div class="pf-create"><div class="tgt-popover-field"><label for="pfCreateName">Name <span class="tgt-req" aria-hidden="true">*</span></label><input type="text" id="pfCreateName" maxlength="200" autocomplete="off" spellcheck="false" aria-required="true" aria-describedby="pfCreateError"><div class="pf-create-error hidden" id="pfCreateError" role="alert"></div></div><div class="tgt-popover-field"><span class="pf-create-label" id="pfCreateKindLabel">Kind</span><div class="pf-create-kinds" role="radiogroup" aria-labelledby="pfCreateKindLabel">${segments}</div><div class="pf-create-hint" id="pfCreateKindHint"></div></div><div class="tgt-popover-field"><label for="pfCreateEngagement">Engagement status</label><select id="pfCreateEngagement">${tgtEngagementOptionsHtml("not_started")}</select></div></div>`
}
function profilesCreateHint(kind,catalog){
const entry=profilesKinds(catalog).find((candidate)=>candidate.id===kind)
const count=entry&&entry.sections?entry.sections+" sections. ":""
return count+"You can change the kind later, nothing is lost."
}
function profilesOpenCreate(){
return profilesLoadCatalog().then((catalog)=>{
let kind=""
const card=LoyaProfileCard.open({title:"New profile",icon:"add",subtitle:"In workspace "+tgtState.workspaceName,size:"sm",className:"pf-create-card",body:profilesCreateBodyHtml(catalog),actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"create",label:"Create",kind:"primary"}],initialFocus:"#pfCreateName",onAction:(id,openCard)=>{if(id==="create")submit();else openCard.close("action")}})
const root=card.body
const nameInput=root.querySelector("#pfCreateName")
const errorLine=root.querySelector("#pfCreateError")
const buttons=Array.from(root.querySelectorAll(".pf-create-kind"))
const showError=(message)=>{errorLine.textContent=message||"";errorLine.classList.toggle("hidden",!message);nameInput.classList.toggle("invalid",!!message)}
const pick=(button,focus)=>{
kind=button.dataset.kind
buttons.forEach((other)=>{const on=other===button;other.classList.toggle("is-on",on);other.setAttribute("aria-checked",on?"true":"false");other.tabIndex=on?0:-1})
root.querySelector("#pfCreateKindHint").textContent=profilesCreateHint(kind,catalog)
if(focus)button.focus()
}
buttons.forEach((button,index)=>{
button.addEventListener("click",()=>pick(button,false))
button.addEventListener("keydown",(event)=>{
const step=event.key==="ArrowRight"||event.key==="ArrowDown"?1:event.key==="ArrowLeft"||event.key==="ArrowUp"?-1:0
if(!step)return
event.preventDefault()
pick(buttons[(index+step+buttons.length)%buttons.length],true)
})
})
const initial=buttons.find((button)=>button.classList.contains("is-on"))||buttons[0]
if(initial)pick(initial,false)
const submit=()=>{
const name=nameInput.value.trim()
if(!name){showError("Name is required.");nameInput.focus();return}
if(tgtState.profiles.some((summary)=>String(summary.name||"").trim().toLowerCase()===name.toLowerCase())){showError("A profile with this name exists in this workspace.");nameInput.focus();return}
showError("")
card.setBusy(true)
bridgeCall("profiles.create",[{name,kind:kind||PROFILES_DEFAULT_KIND,engagement_status:root.querySelector("#pfCreateEngagement").value||"not_started",document:null}]).then((view)=>{
card.close("action")
showToast("Created profile "+name,undefined,{kind:"target",id:view&&view.id,name})
return profilesRefresh().then(()=>{if(view&&view.id){profilesShowTarget(view.id);profilesOpenFormFor(view.id,{section:"overview"})}})
}).catch((err)=>{card.setBusy(false);showError(profilesErrorText(err,"Could not create the profile."));nameInput.focus()})
}
nameInput.addEventListener("input",()=>showError(""))
nameInput.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();submit()}})
return card
})
}
const PROFILES_TIGHT_WIDTH=1480
function profilesWatchWidth(page){
if(!page||typeof ResizeObserver==="undefined")return
new ResizeObserver((entries)=>{
const width=entries[0].contentRect.width
page.classList.toggle("pf-tight",width<PROFILES_TIGHT_WIDTH)
profilesArrangeToolbar(page,width<PROFILES_TIGHT_WIDTH)
page.classList.toggle("pf-hide-holds",width<900)
page.classList.toggle("pf-hide-updated",width<760)
}).observe(page)
}
function profilesArrangeToolbar(page,tight){
const toolbar=page&&page.querySelector('.tgt-toolbar[data-tab-panel="profiles"]')
const children=toolbar?Array.from(toolbar.children):[]
const actions=children.find((child)=>child.classList.contains("tgt-actions"))
if(!actions)return
const atStart=toolbar.firstElementChild===actions
if(tight===atStart)return
const focused=actions.contains(document.activeElement)?document.activeElement:null
let lineBreak=children.find((child)=>child.classList.contains("pf-tight-break"))
if(tight){
toolbar.insertBefore(actions,toolbar.firstElementChild)
if(!lineBreak){lineBreak=document.createElement("span");lineBreak.className="pf-tight-break";lineBreak.setAttribute("aria-hidden","true")}
actions.after(lineBreak)
}else{
if(lineBreak)lineBreak.remove()
toolbar.appendChild(actions)
}
if(focused&&document.activeElement!==focused)focused.focus()
}
function profilesInitList(){
profilesBindToolbar()
profilesBindTable()
profilesBindSortHeaders()
profilesWatchWidth(document.querySelector(".tgt-page"))
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROFILES_DEFAULT_KIND,PROFILES_SORT_COLUMNS,profilesTagMatch,profilesChipsHtml,profilesCompare,profilesNextSort,profilesSortButtonHtml,profilesArrangeToolbar,profilesKinds,profilesKindLabel,profilesHeadline,profilesCountsText,profilesRelativeTime,profilesFilter,profilesErrorText,profilesSelectedIds,profilesListLabel,profilesRowHtml}
