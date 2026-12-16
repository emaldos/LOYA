let archPgState={rows:[],selected:new Set(),filters:{area:"all",query:"",from:"",to:"",lastUsed:"",unusedDays:"",sort:"archived"},suggest:null,loaded:false}
function archPgKey(row){return row.area+":"+row.key}
function archPgFiltersFrom(values){
values=values||{}
const used=String(values.used||"")
return {area:values.area||"all",query:values.query||"",from:values.from||"",to:values.to||"",lastUsed:used==="never"?"never":"",unusedDays:/^\d+$/.test(used)?used:"",sort:values.sort||"archived"}
}
function archPgRowHtml(row,selected,now){
const used=row.last_used_at?archFormatDate(row.last_used_at):"Never"
const idle=archIdleDays(row,now)
const reason=row.archived_reason==="suggested"?"Suggested":"By you"
const where=row.profile_name?`<span class="arch-row-profile" title="Workspace">${archEscape(row.profile_name)}</span>`:""
const open=row.area==="profiles"?"":`<button type="button" class="arch-icon-btn" data-arch-act="open" title="Open it read only"><i class="icon icon-file"></i></button>`
return `<label class="arch-row-pick"><input type="checkbox" data-arch-key="${archEscape(archPgKey(row))}"${selected?" checked":""}></label><span class="arch-row-type arch-type-${archEscape(row.area)}">${archEscape(ARCH_AREAS[row.area]||row.area)}</span><span class="arch-row-main"><span class="arch-row-title" title="${archEscape(row.title)}">${archEscape(row.title)}</span><span class="arch-row-detail">${archEscape(row.detail)}${where}</span></span><span class="arch-row-when" title="${archEscape(reason)}">${archEscape(archFormatDate(row.archived_at))}<span class="arch-row-reason">${archEscape(reason)}</span></span><span class="arch-row-used" title="${idle===null?"":archEscape(archPlural(idle,"day")+" since it was last used or changed")}">${archEscape(used)}</span><span class="arch-row-actions">${open}<button type="button" class="arch-icon-btn" data-arch-act="restore" title="Unarchive"><i class="icon icon-restore"></i></button></span>`
}
function archPgDeletePayload(rows){return (rows||[]).map((row)=>({area:row.area,id:row.id,src:row.src||"",profile_id:row.profile_id||"",key:row.key,title:row.title}))}
function archPgRestoreGroups(rows){
const groups=new Map()
;(rows||[]).forEach((row)=>{
const key=row.area+"|"+(row.area==="targets"?row.profile_id||"":"")
if(!groups.has(key))groups.set(key,{area:row.area,profileId:row.area==="targets"?row.profile_id||null:null,items:[]})
groups.get(key).items.push(row)
})
return Array.from(groups.values())
}
function archPgSelectLabel(selected,shown){return selected?selected+" selected":(shown?"Select all":"Nothing to select")}
function archPgReadFilters(){
const v=(id)=>{const el=document.getElementById(id);return el?el.value:""}
archPgState.filters=archPgFiltersFrom({area:v("archAreaFilter"),query:v("archSearch"),from:v("archFrom"),to:v("archTo"),used:v("archUsedFilter"),sort:v("archSort")})
}
function archPgVisible(){return archSortRows(archFilterRows(archPgState.rows,archPgState.filters),archPgState.filters.sort)}
function archPgSelectedRows(){return archPgVisible().filter((row)=>archPgState.selected.has(archPgKey(row)))}
function archPgSyncBulk(){
const shown=archPgVisible()
const picked=archPgSelectedRows().length
const all=document.getElementById("archSelectAll")
if(all){all.checked=!!shown.length&&picked===shown.length;all.indeterminate=picked>0&&picked<shown.length;all.disabled=!shown.length}
const label=document.getElementById("archSelectLabel")
if(label)label.textContent=archPgSelectLabel(picked,shown.length)
document.getElementById("archBulkRestore").disabled=!picked
document.getElementById("archBulkDelete").disabled=!picked
}
function archPgRender(){
const list=document.getElementById("archList")
if(!list)return
const shown=archPgVisible()
const now=Date.now()
const counts={}
archPgState.rows.forEach((row)=>{counts[row.area]=(counts[row.area]||0)+1})
document.getElementById("archCounts").textContent=archCountsLabel(counts)
document.getElementById("archShown").textContent=archPgState.rows.length?(shown.length===archPgState.rows.length?archPlural(shown.length,"item"):shown.length+" of "+archPgState.rows.length):""
list.innerHTML=""
if(!shown.length){
const empty=document.createElement("div")
empty.className="arch-empty"
empty.textContent=archPgState.rows.length?"No archived items match these filters.":"Nothing is archived yet. Archive notes, commands, reports, chains, targets and projects from their menus: they leave the everyday lists and come back here with one click."
if(typeof EmptyState!=="undefined"&&archPgState.rows.length)EmptyState.decorate(empty,"search")
list.appendChild(empty)
archPgSyncBulk()
return
}
shown.forEach((row)=>{
const el=document.createElement("div")
el.className="arch-row"
el.innerHTML=archPgRowHtml(row,archPgState.selected.has(archPgKey(row)),now)
el.querySelector("input[data-arch-key]").addEventListener("change",(e)=>{if(e.target.checked)archPgState.selected.add(archPgKey(row));else archPgState.selected.delete(archPgKey(row));archPgSyncBulk()})
const openBtn=el.querySelector('[data-arch-act="open"]')
if(openBtn)openBtn.addEventListener("click",()=>archPgOpen(row))
el.querySelector('[data-arch-act="restore"]').addEventListener("click",()=>archPgRestore([row]))
list.appendChild(el)
})
archPgSyncBulk()
}
function archPgRefresh(){
return Promise.all([bridgeCall("archive.list"),bridgeCall("archive.suggestions").catch(()=>null)]).then((results)=>{
archPgState.rows=results[0]||[]
const live=new Set(archPgState.rows.map(archPgKey))
archPgState.selected=new Set(Array.from(archPgState.selected).filter((k)=>live.has(k)))
archPgState.loaded=true
archPgRender()
archPgRenderSuggest(results[1])
}).catch((err)=>showToast(archErr(err,"Could not load the archive"),"error"))
}
function archPgRestore(rows){
const groups=archPgRestoreGroups(rows)
return groups.reduce((chain,group)=>chain.then(()=>bridgeCall("archive.unarchive",archUnarchiveArgs(group.area,group.items,{profileId:group.profileId}))),Promise.resolve()).then(()=>{
showToast(rows.length===1?"Restored "+rows[0].title:"Restored "+archPlural(rows.length,"item"))
rows.forEach((row)=>archNotifyChanged(row.area))
return archPgRefresh()
}).catch((err)=>{showToast(archErr(err,"Could not unarchive"),"error");return archPgRefresh()})
}
function archPgDelete(rows){
return appConfirm("Delete "+archPlural(rows.length,"archived item")+"? Notes, commands, reports, profiles and projects move to the Recycle Bin. Chains and workspaces are skipped.",{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return null
return bridgeCall("archive.delete",[archPgDeletePayload(rows)]).then((res)=>{
const skipped=(res&&res.skipped)||[]
showToast("Moved "+archPlural(res?res.deleted:0,"item")+" to the Recycle Bin"+(skipped.length?". Skipped "+skipped.length+": "+skipped[0].reason:""),skipped.length?"error":undefined)
archPgState.selected.clear()
return archPgRefresh()
})
}).catch((err)=>showToast(archErr(err,"Delete failed"),"error"))
}
function archPgOpen(row){
if(row.area==="notes")return goToPage("notes").then(()=>notesOpen(row.id))
if(row.area==="reports")return goToPage("reporting").then(()=>window.Reporting&&window.Reporting.open(row.id))
if(row.area==="chains")return goToPage("chains").then(()=>chainsOpenChain(row.id))
if(row.area==="projects")return window.LoyaProjects?LoyaProjects.open(row.id):goToPage("projects")
archSetIncluded(row.area,true)
return goToPage(row.area)
}
function archPgRenderSuggest(data){
const box=document.getElementById("archSuggest")
if(!box)return
archPgState.suggest=data
if(!data||!data.enabled||!data.items||!data.items.length){box.classList.add("hidden");box.innerHTML="";return}
box.classList.remove("hidden")
box.innerHTML=`<div class="arch-suggest-head"><i class="icon icon-clock"></i><span>${archEscape(archPlural(data.total,"item"))} not used for ${archEscape(data.days)} days. Archive them? Nothing is archived until you choose.</span></div><div class="arch-suggest-list"></div><div class="arch-suggest-actions"><button type="button" class="arch-btn" data-arch-sug="dismiss-all">Not now</button><button type="button" class="arch-btn arch-primary" data-arch-sug="archive-all">Archive these ${archEscape(data.items.length)}</button></div>`
const list=box.querySelector(".arch-suggest-list")
data.items.slice(0,8).forEach((row)=>{
const el=document.createElement("div")
el.className="arch-suggest-row"
el.innerHTML=`<span class="arch-row-type arch-type-${archEscape(row.area)}">${archEscape(ARCH_AREAS[row.area]||row.area)}</span><span class="arch-row-title">${archEscape(row.title)}</span><span class="arch-row-detail">${archEscape(archSuggestionLabel(row))}</span><button type="button" class="arch-icon-btn" data-arch-sug="keep" title="Keep it, do not suggest it again"><i class="icon icon-close"></i></button><button type="button" class="arch-icon-btn" data-arch-sug="archive" title="Archive"><i class="icon icon-archive"></i></button>`
el.querySelector('[data-arch-sug="keep"]').addEventListener("click",()=>bridgeCall("archive.dismiss",[[row.area+":"+row.key]]).then(archPgRefresh))
el.querySelector('[data-arch-sug="archive"]').addEventListener("click",()=>archArchive(row.area,[row],{reason:"suggested",cascade:false,profileId:row.profile_id}).then(archPgRefresh))
list.appendChild(el)
})
box.querySelector('[data-arch-sug="dismiss-all"]').addEventListener("click",()=>bridgeCall("archive.dismiss",[data.items.map((row)=>row.area+":"+row.key)]).then(archPgRefresh))
box.querySelector('[data-arch-sug="archive-all"]').addEventListener("click",()=>{
const groups=archPgRestoreGroups(data.items)
groups.reduce((chain,group)=>chain.then(()=>bridgeCall("archive.archive",archArchiveArgs(group.area,group.items,{reason:"suggested",profileId:group.profileId}))),Promise.resolve()).then(()=>{showToast("Archived "+archPlural(data.items.length,"item"));groups.forEach((g)=>archNotifyChanged(g.area));return archPgRefresh()}).catch((err)=>showToast(archErr(err,"Could not archive"),"error"))
})
}
function archPgOpenSettings(){
bridgeCall("archive.settings").then((cfg)=>{
const pop=document.createElement("div")
pop.className="arch-settings glass-panel"
pop.innerHTML=`<div class="arch-settings-title">Archive suggestions</div><label class="arch-toggle"><input type="checkbox" id="archSetEnabled"${cfg.suggest_enabled?" checked":""}><span>Suggest archiving items I have not used</span></label><label class="arch-field"><span>Not used for (days)</span><input type="number" id="archSetDays" min="${cfg.days_min}" max="${cfg.days_max}" value="${cfg.suggest_days}"></label><div class="arch-settings-note">Off by default. Suggestions only list items; nothing is archived until you confirm.</div><div class="arch-settings-actions"><button type="button" class="arch-btn" id="archSetCancel">Cancel</button><button type="button" class="arch-btn arch-primary" id="archSetSave">Save</button></div>`
openModal(pop)
pop.querySelector("#archSetCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#archSetSave").addEventListener("click",()=>{
bridgeCall("archive.set_settings",[pop.querySelector("#archSetEnabled").checked,parseInt(pop.querySelector("#archSetDays").value,10)]).then(()=>{closeModal();showToast("Saved");archPgRefresh()}).catch((err)=>showToast(archErr(err,"Could not save"),"error"))
})
}).catch((err)=>showToast(archErr(err,"Could not load the settings"),"error"))
}
function initArchive(){
return fetch("../pages/archive.html").then((r)=>r.text()).then((html)=>{
document.querySelector('.page[data-page="archive"]').innerHTML=html
const rerender=()=>{archPgReadFilters();archPgRender()}
;["archAreaFilter","archFrom","archTo","archUsedFilter","archSort"].forEach((id)=>document.getElementById(id).addEventListener("change",rerender))
document.getElementById("archSearch").addEventListener("input",rerender)
document.getElementById("archRefreshBtn").addEventListener("click",archPgRefresh)
document.getElementById("archSettingsBtn").addEventListener("click",archPgOpenSettings)
document.getElementById("archSelectAll").addEventListener("change",(e)=>{
const shown=archPgVisible()
if(e.target.checked)shown.forEach((row)=>archPgState.selected.add(archPgKey(row)))
else shown.forEach((row)=>archPgState.selected.delete(archPgKey(row)))
archPgRender()
})
document.getElementById("archBulkRestore").addEventListener("click",()=>{const rows=archPgSelectedRows();if(rows.length)archPgRestore(rows)})
document.getElementById("archBulkDelete").addEventListener("click",()=>{const rows=archPgSelectedRows();if(rows.length)archPgDelete(rows)})
document.addEventListener("loya:page-shown",(e)=>{if(e.detail&&e.detail.page==="archive"&&!e.detail.first)archPgRefresh()})
archPgReadFilters()
return archPgRefresh()
}).catch((err)=>console.error("archive init failed",err))
}
