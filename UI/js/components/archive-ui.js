const ARCH_AREAS={notes:"Note",commands:"Command",reports:"Report",chains:"Chain",targets:"Profile",profiles:"Workspace",projects:"Project"}
const ARCH_AREA_PLURALS={notes:"notes",commands:"commands",reports:"reports",chains:"chains",targets:"profiles",profiles:"workspaces",projects:"projects"}
const ARCH_DAY_MS=86400000
function archEscape(s){return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function archRef(area,item){
if(area==="commands")return {src:item.src||"CommandsNotes",id:Number(item.id)}
if(area==="targets"||area==="profiles")return String(item.id)
return Number(item.id)
}
function archArchiveArgs(area,items,opts){
opts=opts||{}
return [area,(items||[]).map((item)=>archRef(area,item)),opts.reason==="suggested"?"suggested":"manual",!!opts.cascade,opts.profileId||null]
}
function archUnarchiveArgs(area,items,opts){
opts=opts||{}
return [area,(items||[]).map((item)=>archRef(area,item)),!!opts.cascade,opts.profileId||null]
}
function archParseTime(text){
const t=Date.parse(String(text||""))
return isNaN(t)?null:t
}
function archFormatDate(text){
const t=archParseTime(text)
if(t===null)return ""
const d=new Date(t)
return d.toLocaleDateString(undefined,{year:"numeric",month:"short",day:"numeric"})
}
function archIdleDays(row,now){
const stamps=[archParseTime(row.last_used_at),archParseTime(row.updated_at)].filter((t)=>t!==null)
if(!stamps.length)return null
return Math.max(0,Math.floor(((now||Date.now())-Math.max.apply(null,stamps))/ARCH_DAY_MS))
}
function archPlural(count,word){return count+" "+word+(count===1?"":"s")}
function archCascadeText(ties){
const notes=((ties&&ties.notes)||[]).filter((n)=>!n.archived).length
const reports=((ties&&ties.reports)||[]).filter((r)=>!r.archived).length
if(!notes&&!reports)return ""
const parts=[]
if(notes)parts.push(archPlural(notes,"note"))
if(reports)parts.push(archPlural(reports,"report"))
return "This target is tied to "+parts.join(" and ")+". Archive them too?"
}
function archBannerText(item){
const when=archFormatDate(item&&item.archived_at)
const reason=item&&item.archived_reason==="suggested"?" after a suggestion":""
const label=(ARCH_AREAS[item&&item.area]||"Item").toLowerCase()
return "This "+label+" is archived"+(when?" since "+when:"")+reason+". It is read only and hidden from lists, search, pickers and AI context."
}
function archFilterRows(rows,filters,now){
filters=filters||{}
now=now||Date.now()
const q=String(filters.query||"").trim().toLowerCase()
const from=filters.from?archParseTime(filters.from):null
const to=filters.to?archParseTime(filters.to):null
const unused=parseInt(filters.unusedDays,10)
return (rows||[]).filter((row)=>{
if(filters.area&&filters.area!=="all"&&row.area!==filters.area)return false
if(q&&![row.title,row.detail,row.profile_name,ARCH_AREAS[row.area]].join(" ").toLowerCase().includes(q))return false
const at=archParseTime(row.archived_at)
if(from!==null&&(at===null||at<from))return false
if(to!==null&&(at===null||at>=to+ARCH_DAY_MS))return false
if(filters.lastUsed==="never"&&row.last_used_at)return false
if(unused>0){const idle=archIdleDays(row,now);if(idle!==null&&idle<unused)return false}
return true
})
}
function archSortRows(rows,sort){
const list=(rows||[]).slice()
const key=sort||"archived"
const time=(r,f)=>archParseTime(r[f])||0
if(key==="title")return list.sort((a,b)=>String(a.title).toLowerCase().localeCompare(String(b.title).toLowerCase()))
if(key==="used")return list.sort((a,b)=>time(b,"last_used_at")-time(a,"last_used_at"))
if(key==="area")return list.sort((a,b)=>String(a.area).localeCompare(String(b.area))||String(a.title).toLowerCase().localeCompare(String(b.title).toLowerCase()))
return list.sort((a,b)=>time(b,"archived_at")-time(a,"archived_at"))
}
function archGroupByArea(rows){
const out={}
;(rows||[]).forEach((row)=>{(out[row.area]=out[row.area]||[]).push(row)})
return out
}
function archCountsLabel(counts){
const parts=Object.keys(ARCH_AREAS).filter((a)=>counts&&counts[a]).map((a)=>archPlural(counts[a],ARCH_AREAS[a].toLowerCase()))
return parts.length?parts.join(", "):"Nothing is archived"
}
function archSuggestionLabel(row,now){
const idle=row.idle_days!==undefined?row.idle_days:archIdleDays(row,now)
return (ARCH_AREAS[row.area]||"Item")+" not used for "+archPlural(idle||0,"day")
}
function archToggleHtml(id,on,label){
return `<label class="arch-toggle" title="Show archived items in this list"><input type="checkbox" id="${archEscape(id)}"${on?" checked":""}><span>${archEscape(label||"Include archived")}</span></label>`
}
function archChipHtml(item){return item&&item.archived?'<span class="arch-chip" title="Archived">Archived</span>':""}
const archState={include:{}}
function archIncluded(key){return !!archState.include[key]}
function archSetIncluded(key,on){archState.include[key]=!!on}
function archWireToggle(container,key,onChange){
if(!container)return
container.innerHTML=archToggleHtml("archToggle-"+key,archIncluded(key))
const box=container.querySelector("input")
box.addEventListener("change",()=>{archSetIncluded(key,box.checked);onChange(box.checked)})
}
function archSyncToggle(key){
const box=document.getElementById("archToggle-"+key)
if(box)box.checked=archIncluded(key)
return archIncluded(key)
}
function archErr(err,fallback){return err&&err.message?err.message:fallback}
function archNotifyChanged(area){document.dispatchEvent(new CustomEvent("loya:archive-changed",{detail:{area}}))}
function archAskCascade(target,profileId){
return bridgeCall("archive.ties",[target.id,profileId||null]).then((ties)=>{
const text=archCascadeText(ties)
if(!text)return {go:true,cascade:false}
return appConfirm(text,{okLabel:"Archive all",extraLabel:"Only the target",cancelLabel:"Cancel"}).then((answer)=>answer===true?{go:true,cascade:true}:answer==="extra"?{go:true,cascade:false}:{go:false})
}).catch(()=>({go:true,cascade:false}))
}
function archArchive(area,items,opts){
opts=opts||{}
const list=(items||[]).filter(Boolean)
if(!list.length)return Promise.resolve(null)
const ask=area==="targets"&&list.length===1&&opts.cascade===undefined?archAskCascade(list[0],opts.profileId):Promise.resolve({go:true,cascade:!!opts.cascade})
return ask.then((choice)=>{
if(!choice.go)return null
return bridgeCall("archive.archive",archArchiveArgs(area,list,Object.assign({},opts,{cascade:choice.cascade}))).then((res)=>{
const extra=res&&res.cascade&&(res.cascade.notes||res.cascade.reports)?" with "+[res.cascade.notes?archPlural(res.cascade.notes,"note"):"",res.cascade.reports?archPlural(res.cascade.reports,"report"):""].filter(Boolean).join(" and "):""
showToast(list.length===1?"Archived "+(list[0].title||list[0].name||list[0].note_name||ARCH_AREAS[area].toLowerCase())+extra:"Archived "+archPlural(res?res.count:list.length,ARCH_AREAS[area].toLowerCase())+extra,undefined,{kind:"page",page:"archive"})
archNotifyChanged(area)
return res
})
}).catch((err)=>{showToast(archErr(err,"Could not archive"),"error");return null})
}
function archUnarchive(area,items,opts){
opts=opts||{}
const list=(items||[]).filter(Boolean)
if(!list.length)return Promise.resolve(null)
return bridgeCall("archive.unarchive",archUnarchiveArgs(area,list,opts)).then((res)=>{
showToast(list.length===1?"Restored "+(list[0].title||list[0].name||list[0].note_name||ARCH_AREAS[area].toLowerCase()):"Restored "+archPlural(res?res.count:list.length,ARCH_AREAS[area].toLowerCase()))
archNotifyChanged(area)
return res
}).catch((err)=>{showToast(archErr(err,"Could not unarchive"),"error");return null})
}
function archMenuItem(area,item,after,opts){
if(item&&item.archived)return {label:"Unarchive",icon:"restore",fn:()=>archUnarchive(area,[item],opts).then((res)=>{if(res&&after)after(res)})}
return {label:"Archive",icon:"archive",fn:()=>archArchive(area,[item],opts).then((res)=>{if(res&&after)after(res)})}
}
function archRenderBanner(el,item,after){
if(!el)return
if(!item||!item.archived){el.classList.add("hidden");el.innerHTML="";return}
el.classList.remove("hidden")
el.innerHTML=`<i class="icon icon-archive"></i><span class="arch-banner-text">${archEscape(archBannerText(item))}</span><button type="button" class="arch-banner-open">Open Archive</button><button type="button" class="arch-banner-restore">Unarchive</button>`
el.querySelector(".arch-banner-open").addEventListener("click",()=>goToPage("archive"))
el.querySelector(".arch-banner-restore").addEventListener("click",()=>archUnarchive(item.area,[item],{profileId:item.profile_id}).then((res)=>{if(res&&after)after(res)}))
}
