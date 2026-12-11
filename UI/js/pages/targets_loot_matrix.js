const LM_RESULTS=[["success","Works","check"],["admin","Works as admin","shield"],["fail","Failed","close"],["locked","Locked out","lock"],["expired","Expired","clock"],["disabled","Disabled","stop"],["error","Error","warning"],["unknown","Unknown","info"]]
const LM_SOURCES={netexec:"NetExec",manual:"Manual",chain:"Action Chain",import:"Import"}
const LM_ROW_HEIGHT=34
const LM_WINDOW=60
const LM_BUFFER=10
const LM_MASK="\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022"
const lmState={host:null,context:null,data:null,filters:{project_uid:"",target_id:"",service:"",successes_only:false,reused_only:false,split_service:false},selectedCells:new Map(),selectedRows:new Set(),focus:{row:0,col:0},projects:[],range:{start:0,end:0},error:"",loaded:false,frame:0,scopeTarget:""}
function lmEsc(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function lmResultMeta(result){const hit=LM_RESULTS.find((item)=>item[0]===result)||LM_RESULTS[LM_RESULTS.length-1];return {id:hit[0],label:hit[1],icon:hit[2]}}
function lmCellKey(lootId,columnKey){return String(lootId)+":"+String(columnKey)}
function lmServiceLabel(service,port){return [service||"",port?String(port):""].filter(Boolean).join("/")}
function lmDate(stamp){
const parsed=new Date(String(stamp||""))
if(!stamp||isNaN(parsed.getTime()))return String(stamp||"").slice(0,16)
const pad=(number)=>String(number).padStart(2,"0")
return parsed.getFullYear()+"-"+pad(parsed.getMonth()+1)+"-"+pad(parsed.getDate())+" "+pad(parsed.getHours())+":"+pad(parsed.getMinutes())
}
function lmCheckLine(check){
const service=lmServiceLabel(check.service,check.port)
const meta=lmResultMeta(check.result)
return [service||"any service",meta.label+(check.admin&&check.result!=="admin"?" (admin)":""),lmDate(check.checked_at),LM_SOURCES[check.source]||check.source||""].filter(Boolean).join(", ")+(check.note?": "+check.note:"")
}
function lmRowLabel(row){return row.username||row.hash_type||row.kind_label||"Credential"}
function lmCellTitle(row,column,cell){
const head=lmRowLabel(row)+" on "+column.host+(column.target_name?" ("+column.target_name+")":"")
if(!cell)return head+"\nNot tested. Press Enter to add a check."
return head+"\n"+cell.checks.map(lmCheckLine).join("\n")+(cell.count>cell.checks.length?"\n+"+(cell.count-cell.checks.length)+" more":"")
}
function lmColumnTitle(column){return column.host+(column.service||column.port?" "+lmServiceLabel(column.service,column.port):"")+(column.target_name?"\nProfile: "+column.target_name:"\nNot matched to a profile")}
function lmWindow(total,scrollTop,viewHeight){
const first=Math.max(0,Math.floor((Number(scrollTop)||0)/LM_ROW_HEIGHT)-LM_BUFFER)
const visible=Math.ceil((Number(viewHeight)||0)/LM_ROW_HEIGHT)+LM_BUFFER*2
const end=Math.min(total,first+Math.max(LM_WINDOW,visible))
return {start:Math.min(first,Math.max(0,end-Math.max(LM_WINDOW,visible))),end}
}
function lmMoveFocus(focus,key,rowCount,colCount,page){
if(!rowCount||!colCount)return null
let row=focus.row,col=focus.col
const step=page||20
if(key==="ArrowUp")row-=1
else if(key==="ArrowDown")row+=1
else if(key==="ArrowLeft")col-=1
else if(key==="ArrowRight")col+=1
else if(key==="Home")col=0
else if(key==="End")col=colCount-1
else if(key==="PageUp")row-=step
else if(key==="PageDown")row+=step
else return null
return {row:Math.max(0,Math.min(rowCount-1,row)),col:Math.max(0,Math.min(colCount-1,col))}
}
function lmHeadHtml(data){
const groups=(data.groups||[]).map((group)=>`<th class="lm-group" colspan="${group.columns.length}" scope="colgroup" title="${lmEsc(group.label)}"><span>${lmEsc(group.label)}</span></th>`).join("")
const hosts=(data.columns||[]).map((column,index)=>`<th class="lm-host" scope="col" data-c="${index}" title="${lmEsc(lmColumnTitle(column))}"><span class="lm-host-text">${lmEsc(column.host)}${column.service||column.port?`<small>${lmEsc(lmServiceLabel(column.service,column.port))}</small>`:""}</span></th>`).join("")
return `<thead><tr class="lm-group-row"><th class="lm-corner" rowspan="2" scope="col"><span>Credential</span><small>works on / tested</small></th>${groups}</tr><tr class="lm-host-row">${hosts}</tr></thead>`
}
function lmCellHtml(row,column,cell,rowIndex,colIndex,state){
const key=lmCellKey(row.loot_id,column.key)
const selected=state&&state.selectedCells&&state.selectedCells.has(key)
const focused=state&&state.focus&&state.focus.row===rowIndex&&state.focus.col===colIndex
const title=lmEsc(lmCellTitle(row,column,cell))
if(!cell)return `<td class="lm-cell lm-empty${selected?" is-selected":""}" role="gridcell" data-r="${rowIndex}" data-c="${colIndex}" tabindex="${focused?0:-1}" title="${title}" aria-label="${title}" aria-selected="${selected?"true":"false"}"></td>`
const meta=lmResultMeta(cell.result)
const admin=cell.admin&&cell.result!=="admin"
return `<td class="lm-cell lm-r-${meta.id}${admin?" lm-admin":""}${selected?" is-selected":""}" role="gridcell" data-r="${rowIndex}" data-c="${colIndex}" tabindex="${focused?0:-1}" title="${title}" aria-label="${title}" aria-selected="${selected?"true":"false"}"><i class="icon lm-ic lm-ic-${meta.icon}"></i>${cell.count>1?`<span class="lm-cell-count">${cell.count}</span>`:""}</td>`
}
function lmRowHtml(row,data,rowIndex,state){
const picked=state&&state.selectedRows&&state.selectedRows.has(row.loot_id)
const meta=[row.kind_label,row.hash_type].filter(Boolean).join(", ")
const cells=(data.columns||[]).map((column,colIndex)=>lmCellHtml(row,column,(data.cells||{})[lmCellKey(row.loot_id,column.key)],rowIndex,colIndex,state)).join("")
return `<tr class="lm-row${row.reused?" is-reused":""}" data-r="${rowIndex}" aria-rowindex="${rowIndex+3}"><th class="lm-cred" scope="row"><input type="checkbox" class="lm-row-pick" data-lm-row="${lmEsc(row.loot_id)}" aria-label="Select ${lmEsc(lmRowLabel(row))}"${picked?" checked":""}><span class="lm-cred-main"><span class="lm-cred-user">${lmEsc(row.username||"(no username)")}</span><span class="lm-cred-meta"><span class="tgt-loot-kind tgt-loot-kind-${lmEsc(row.kind)}">${lmEsc(meta)}</span>${row.has_secret?`<code class="lm-cred-secret">${LM_MASK}</code>`:""}</span></span><span class="lm-cred-count${row.reused?" is-reused":""}" title="Works on ${row.success_hosts} of ${row.checked_hosts} tested host${row.checked_hosts===1?"":"s"}">${row.success_hosts}/${row.checked_hosts}</span></th>${cells}</tr>`
}
function lmBodyHtml(data,state,range){
const rows=data.rows||[]
const span=(data.columns||[]).length+1
const top=range.start>0?`<tr class="lm-spacer" data-spacer="top" aria-hidden="true"><td colspan="${span}"></td></tr>`:""
const bottom=range.end<rows.length?`<tr class="lm-spacer" data-spacer="bottom" aria-hidden="true"><td colspan="${span}"></td></tr>`:""
return top+rows.slice(range.start,range.end).map((row,offset)=>lmRowHtml(row,data,range.start+offset,state)).join("")+bottom
}
function lmLegendHtml(){return `<div class="lm-legend" aria-label="Legend">${LM_RESULTS.map(([id,label,icon])=>`<span class="lm-legend-item lm-r-${id}"><i class="icon lm-ic lm-ic-${icon}"></i>${lmEsc(label)}</span>`).join("")}</div>`}
function lmOptions(items,selected,emptyLabel){return `<option value="">${lmEsc(emptyLabel)}</option>`+(items||[]).map((item)=>`<option value="${lmEsc(item.value)}"${String(item.value)===String(selected)?" selected":""}>${lmEsc(item.label)}</option>`).join("")}
function lmToolbarHtml(state,data,targets,projects){
const filters=state.filters
const profileItems=(targets||[]).slice().sort((first,second)=>String(first.name).localeCompare(String(second.name))).map((target)=>({value:target.id,label:target.name}))
const projectItems=(projects||[]).map((project)=>({value:project.uid,label:project.name}))
const serviceItems=((data&&data.services)||[]).map((service)=>({value:service,label:service}))
const chip=(id,on,label,title)=>`<button type="button" class="tgt-chip${on?" active":""}" data-lm-chip="${id}" aria-pressed="${on?"true":"false"}" title="${lmEsc(title)}">${lmEsc(label)}</button>`
const cells=state.selectedCells.size,rows=state.selectedRows.size
return `<div class="tgt-toolbar pf-data-toolbar lm-toolbar"><select class="tgt-loot-filter" data-lm-filter="project_uid" aria-label="Filter by project">${lmOptions(projectItems,filters.project_uid,"All projects")}</select>${state.scopeTarget?"":`<select class="tgt-loot-filter" data-lm-filter="target_id" aria-label="Filter by profile">${lmOptions(profileItems,filters.target_id,"All profiles")}</select>`}<select class="tgt-loot-filter" data-lm-filter="service" aria-label="Filter by service">${lmOptions(serviceItems,filters.service,"All services")}</select><div class="tgt-chips" role="group" aria-label="Filters">${chip("successes_only",filters.successes_only,"Only successes","Only checks where the credential worked")}${chip("reused_only",filters.reused_only,"Only reused","Credentials that work on two or more hosts")}${chip("split_service",filters.split_service,"Split per service","One column per host and service")}</div><div class="tgt-actions"><button type="button" class="tgt-merge-btn" data-lm-act="mark"${cells?"":" disabled"} title="Record a result for the selected cells (Ctrl+click or Space selects a cell)"><i class="icon icon-check lm-ic lm-ic-check"></i><span>${cells?"Mark "+cells+" tested":"Mark tested"}</span></button><button type="button" class="tgt-merge-btn" data-lm-act="report"${rows?"":" disabled"} title="Add a credential reuse table of the selected credentials to a report, without secrets"><i class="icon icon-report"></i><span>${rows?"Add "+rows+" to report":"Add to report"}</span></button><button type="button" class="tgt-new-btn" data-lm-act="add"><i class="icon icon-add"></i><span>Add check</span></button></div></div>`
}
function lmSummaryText(data){
if(!data)return ""
const totals=data.totals||{}
return `${totals.rows||0} credential${totals.rows===1?"":"s"}, ${totals.columns||0} host${totals.columns===1?"":"s"}, ${totals.checks||0} check${totals.checks===1?"":"s"}, ${totals.reused||0} reused`+(data.truncated?". Only the first hosts are shown: filter by profile or service to see the rest.":"")
}
function lmEmptyHtml(data,filters,scoped){
const any=filters&&(filters.project_uid||(!scoped&&filters.target_id)||filters.service||filters.successes_only||filters.reused_only)
if(data&&(data.rows||[]).length)return ""
if(scoped&&!any)return `<div class="tgt-empty lm-empty-msg"><i class="icon icon-table tgt-empty-icon"></i><div class="tgt-empty-title">No credential reuse for this target yet</div><div class="tgt-empty-sub">Save credentials in the Loot view of this target, then record where they work. Credentials of other profiles that were tried on this target show up here too.</div></div>`
return `<div class="tgt-empty lm-empty-msg"><i class="icon ${any?"icon-search":"icon-table"} tgt-empty-icon"></i><div class="tgt-empty-title">${any?"No credential matches these filters":"No credentials to compare yet"}</div><div class="tgt-empty-sub">${any?"Clear a filter to see more.":"Save credentials in Loot, then record where they work: NetExec imports fill this in, or add a check by hand."}</div></div>`
}
function lmSelectionCells(data,selected){
const out=[]
;(selected||new Map()).forEach((cell)=>out.push({loot_id:cell.loot_id,host:cell.host,service:cell.service||"",port:cell.port||"",target_id:cell.target_id||""}))
return out
}
function lmMarkPayload(values){
const port=String(values.port===undefined||values.port===null?"":values.port).trim()
return {result:String(values.result||"").trim(),fields:{service:String(values.service||"").trim().toLowerCase(),port:port===""?null:port,note:String(values.note||"").trim(),admin:!!values.admin}}
}
function lmCheckPayload(values){
const port=String(values.port===undefined||values.port===null?"":values.port).trim()
return {loot_id:Number(values.loot_id),host:String(values.host||"").trim(),service:String(values.service||"").trim().toLowerCase(),port:port===""?null:port,result:String(values.result||"").trim(),admin:!!values.admin,note:String(values.note||"").trim(),target_id:String(values.target_id||"")}
}
function lmCheckError(payload){
if(!payload.loot_id)return "Pick a credential."
if(!payload.host)return "Enter the host where it was tried."
if(/\s/.test(payload.host))return "A host has no spaces."
if(payload.port!==null&&!/^\d{1,5}$/.test(String(payload.port)))return "The port is a number from 1 to 65535."
if(payload.port!==null&&(Number(payload.port)<1||Number(payload.port)>65535))return "The port is a number from 1 to 65535."
if(!LM_RESULTS.some((item)=>item[0]===payload.result))return "Pick a result."
return ""
}
function lmErr(err,fallback){return typeof tgtErr==="function"?tgtErr(err,fallback):(err&&err.message)||fallback}
function lmToast(text,kind){if(typeof showToast==="function")showToast(text,kind)}
function lmTargets(){const context=lmState.context;try{return context&&typeof context.targets==="function"?context.targets()||[]:[]}catch(_){return []}}
function lmFiltersPayload(){
const filters=lmState.filters
return {project_uid:filters.project_uid,target_id:lmState.scopeTarget?"":filters.target_id,focus_target_id:lmState.scopeTarget,service:filters.service,successes_only:filters.successes_only,reused_only:filters.reused_only,split_service:filters.split_service}
}
function lmScopeOf(context){return String((context&&context.target_id)||"")}
function lmSetScope(context){
const target=lmScopeOf(context)
if(target===lmState.scopeTarget)return false
lmState.scopeTarget=target
lmState.data=null
lmState.loaded=false
lmState.error=""
lmState.selectedCells.clear()
lmState.selectedRows.clear()
lmState.focus={row:0,col:0}
return true
}
function lmScopeSummary(data){
if(!lmState.scopeTarget||!data)return ""
const own=(data.rows||[]).filter((row)=>String(row.target_id||"")===lmState.scopeTarget).length
const other=(data.rows||[]).length-own
return `${own} from this target, ${other} from other profiles.`
}
function lmSummaryLine(data){
const summary=lmSummaryText(data),scope=lmScopeSummary(data)
if(!scope)return summary
return summary+(summary.endsWith(".")?" ":". ")+scope
}
function lmCount(context){
const target=lmScopeOf(context)
if(!target)return null
if(lmState.loaded&&lmState.scopeTarget===target&&lmState.data&&lmState.host)return (lmState.data.totals||{}).checks||0
return bridgeCall("loot.matrix",[{focus_target_id:target}]).then((data)=>((data&&data.totals)||{}).checks||0)
}
function lmLoadProjects(){
return bridgeCall("projects.list").then((items)=>{lmState.projects=(items||[]).map((project)=>({uid:project.uid,name:project.name}))}).catch(()=>{lmState.projects=[]})
}
function lmLoad(){
if(!lmState.host)return Promise.resolve()
lmState.error=""
return Promise.all([bridgeCall("loot.matrix",[lmFiltersPayload()]),lmState.projects.length?Promise.resolve():lmLoadProjects()]).then(([data])=>{
lmState.data=data
lmState.loaded=true
const keep=new Set((data.rows||[]).map((row)=>row.loot_id))
lmState.selectedRows.forEach((id)=>{if(!keep.has(id))lmState.selectedRows.delete(id)})
lmState.selectedCells.forEach((cell,key)=>{if(!keep.has(cell.loot_id))lmState.selectedCells.delete(key)})
lmRender()
if(lmState.scopeTarget&&lmState.context&&typeof lmState.context.refreshCounts==="function")lmState.context.refreshCounts()
}).catch((err)=>{
const message=lmErr(err,"Could not load the reuse matrix")
if(lmState.filters.project_uid&&/project/i.test(message)){lmState.filters.project_uid="";lmState.projects=[];return lmLoad()}
lmState.error=message
lmRender()
})
}
function lmRender(){
const host=lmState.host
if(!host)return
const data=lmState.data||{rows:[],columns:[],groups:[],cells:{},services:[]}
const scroll=host.querySelector(".lm-scroll")
const keepTop=scroll?scroll.scrollTop:0
const keepLeft=scroll?scroll.scrollLeft:0
const rows=data.rows||[]
if(lmState.focus.row>=rows.length)lmState.focus.row=Math.max(0,rows.length-1)
if(lmState.focus.col>=(data.columns||[]).length)lmState.focus.col=Math.max(0,(data.columns||[]).length-1)
host.innerHTML=lmToolbarHtml(lmState,data,lmTargets(),lmState.projects)+`<div class="lm-info"><span class="lm-summary" aria-live="polite">${lmEsc(lmState.error||lmSummaryLine(lmState.data))}</span>${lmLegendHtml()}</div>`+(lmState.error?"":lmEmptyHtml(lmState.data,lmState.filters,!!lmState.scopeTarget))+(rows.length&&!lmState.error?`<div class="lm-card data-card glass-panel"><div class="lm-scroll" tabindex="-1"><table class="lm-table" role="grid" aria-label="Credential reuse matrix" aria-rowcount="${rows.length+2}" aria-colcount="${(data.columns||[]).length+1}">${lmHeadHtml(data)}<tbody></tbody></table></div></div>`:"")
const newScroll=host.querySelector(".lm-scroll")
if(newScroll){newScroll.scrollTop=keepTop;newScroll.scrollLeft=keepLeft;lmRenderRows(true)}
}
function lmRenderRows(force){
const host=lmState.host
const scroll=host&&host.querySelector(".lm-scroll")
const data=lmState.data
if(!scroll||!data)return
const range=lmWindow((data.rows||[]).length,scroll.scrollTop,scroll.clientHeight)
if(!force&&range.start===lmState.range.start&&range.end===lmState.range.end)return
lmState.range=range
const body=scroll.querySelector("tbody")
body.innerHTML=lmBodyHtml(data,lmState,range)
const top=body.querySelector('[data-spacer="top"]')
const bottom=body.querySelector('[data-spacer="bottom"]')
if(top)top.style.height=(range.start*LM_ROW_HEIGHT)+"px"
if(bottom)bottom.style.height=(((data.rows||[]).length-range.end)*LM_ROW_HEIGHT)+"px"
if(!body.querySelector('.lm-cell[tabindex="0"]')){const first=body.querySelector(".lm-cell");if(first)first.setAttribute("tabindex","0")}
}
function lmCellAt(rowIndex,colIndex){
const data=lmState.data
if(!data)return null
const row=(data.rows||[])[rowIndex],column=(data.columns||[])[colIndex]
if(!row||!column)return null
return {row,column,cell:(data.cells||{})[lmCellKey(row.loot_id,column.key)]||null}
}
function lmFocusCell(rowIndex,colIndex){
const scroll=lmState.host&&lmState.host.querySelector(".lm-scroll")
if(!scroll)return
lmState.focus={row:rowIndex,col:colIndex}
if(rowIndex<lmState.range.start+2||rowIndex>=lmState.range.end-2){
const head=scroll.querySelector("thead")
const headHeight=head?head.offsetHeight:0
const top=rowIndex*LM_ROW_HEIGHT
if(top<scroll.scrollTop||top+LM_ROW_HEIGHT>scroll.scrollTop+scroll.clientHeight-headHeight)scroll.scrollTop=Math.max(0,top-Math.floor((scroll.clientHeight-headHeight)/2))
}
lmRenderRows(true)
const cell=scroll.querySelector(`.lm-cell[data-r="${rowIndex}"][data-c="${colIndex}"]`)
if(cell){scroll.querySelectorAll('.lm-cell[tabindex="0"]').forEach((other)=>other.setAttribute("tabindex","-1"));cell.setAttribute("tabindex","0");cell.focus({preventScroll:false})}
}
function lmToggleCell(rowIndex,colIndex){
const found=lmCellAt(rowIndex,colIndex)
if(!found)return
const key=lmCellKey(found.row.loot_id,found.column.key)
if(lmState.selectedCells.has(key))lmState.selectedCells.delete(key)
else lmState.selectedCells.set(key,{loot_id:found.row.loot_id,host:found.column.host,service:found.column.service,port:found.column.port,target_id:found.column.target_id})
lmRenderToolbarOnly()
lmRenderRows(true)
const scroll=lmState.host.querySelector(".lm-scroll")
const cell=scroll&&scroll.querySelector(`.lm-cell[data-r="${rowIndex}"][data-c="${colIndex}"]`)
if(cell)cell.focus()
}
function lmRenderToolbarOnly(){
const host=lmState.host
const old=host&&host.querySelector(".lm-toolbar")
if(!old)return
const holder=document.createElement("div")
holder.innerHTML=lmToolbarHtml(lmState,lmState.data,lmTargets(),lmState.projects)
old.replaceWith(holder.firstElementChild)
}
function lmOnClick(event){
const chip=event.target.closest("[data-lm-chip]")
if(chip){const name=chip.dataset.lmChip;lmState.filters[name]=!lmState.filters[name];lmState.selectedCells.clear();lmLoad();return}
const act=event.target.closest("[data-lm-act]")
if(act){
const name=act.dataset.lmAct
if(name==="add")lmOpenCheckDialog({rows:(lmState.data&&lmState.data.rows)||[]})
else if(name==="mark")lmOpenMarkDialog()
else if(name==="report")lmOpenReportDialog()
return
}
const pick=event.target.closest(".lm-row-pick")
if(pick){const id=Number(pick.dataset.lmRow);if(pick.checked)lmState.selectedRows.add(id);else lmState.selectedRows.delete(id);lmRenderToolbarOnly();return}
const cell=event.target.closest(".lm-cell")
if(cell){
const rowIndex=Number(cell.dataset.r),colIndex=Number(cell.dataset.c)
lmState.focus={row:rowIndex,col:colIndex}
if(event.ctrlKey||event.metaKey||event.shiftKey){lmToggleCell(rowIndex,colIndex);return}
lmOpenCell(rowIndex,colIndex)
}
}
function lmOnChange(event){
const select=event.target.closest("[data-lm-filter]")
if(!select)return
lmState.filters[select.dataset.lmFilter]=select.value
lmState.selectedCells.clear()
lmLoad()
}
function lmOnKey(event){
const cell=event.target.closest&&event.target.closest(".lm-cell")
if(!cell)return
const data=lmState.data
const rowIndex=Number(cell.dataset.r),colIndex=Number(cell.dataset.c)
if(event.key==="Enter"){event.preventDefault();lmOpenCell(rowIndex,colIndex);return}
if(event.key===" "){event.preventDefault();lmState.focus={row:rowIndex,col:colIndex};lmToggleCell(rowIndex,colIndex);return}
if(event.key==="Escape"&&lmState.selectedCells.size){event.preventDefault();lmState.selectedCells.clear();lmRenderToolbarOnly();lmRenderRows(true);return}
const next=lmMoveFocus({row:rowIndex,col:colIndex},event.key,(data.rows||[]).length,(data.columns||[]).length)
if(!next)return
event.preventDefault()
lmFocusCell(next.row,next.col)
}
function lmOnScroll(){
if(lmState.frame)return
const schedule=typeof requestAnimationFrame==="function"?requestAnimationFrame:(callback)=>setTimeout(callback,16)
lmState.frame=schedule(()=>{lmState.frame=0;lmRenderRows(false)})
}
function lmOnScrollCapture(event){if(event.target&&event.target.classList&&event.target.classList.contains("lm-scroll"))lmOnScroll()}
function lmOpenCell(rowIndex,colIndex){
const found=lmCellAt(rowIndex,colIndex)
if(!found)return
lmOpenCheckDialog({row:found.row,column:found.column,cell:found.cell})
}
function lmResultOptions(selected){return LM_RESULTS.map(([id,label])=>`<option value="${id}"${id===selected?" selected":""}>${lmEsc(label)}</option>`).join("")}
function lmChecksListHtml(checks,withHost){
if(!checks||!checks.length)return '<div class="lm-dlg-empty">No checks recorded yet.</div>'
return `<ul class="lm-dlg-list">${checks.map((check)=>{const meta=lmResultMeta(check.result);return `<li class="lm-dlg-item lm-r-${meta.id}" data-check-id="${lmEsc(check.id)}"><i class="icon lm-ic lm-ic-${meta.icon}"></i><span class="lm-dlg-line">${withHost?`<b>${lmEsc(check.host)}</b>${check.target_name?` <small>${lmEsc(check.target_name)}</small>`:""} `:""}${lmEsc(lmCheckLine(check))}</span><button type="button" class="tgt-icon-btn danger" data-lm-del="${lmEsc(check.id)}" title="Delete this check" aria-label="Delete this check"><i class="icon icon-trash"></i></button></li>`}).join("")}</ul>`
}
function lmCheckFormHtml(options){
const rows=options.rows||[]
const credential=options.row?`<div class="lm-dlg-fixed">${lmEsc(lmRowLabel(options.row))}</div>`:`<select id="lmFLoot">${rows.map((row)=>`<option value="${lmEsc(row.loot_id)}">${lmEsc(lmRowLabel(row)+(row.kind_label?" ("+row.kind_label+")":""))}</option>`).join("")}</select>`
const host=options.column?`<div class="lm-dlg-fixed">${lmEsc(options.column.host)}</div>`:'<input type="text" id="lmFHost" autocomplete="off" spellcheck="false" placeholder="10.0.0.5 or dc01.corp.example.com">'
const service=options.column&&options.column.service?options.column.service:""
const port=options.column&&options.column.port?options.column.port:""
return `<div class="tgt-loot-grid lm-dlg-grid"><div class="tgt-popover-field"><label for="lmFLoot">Credential</label>${credential}</div><div class="tgt-popover-field"><label for="lmFHost">Host</label>${host}</div><div class="tgt-popover-field"><label for="lmFService">Service</label><input type="text" id="lmFService" autocomplete="off" spellcheck="false" placeholder="smb, winrm, ssh..." value="${lmEsc(service)}"></div><div class="tgt-popover-field"><label for="lmFPort">Port</label><input type="text" id="lmFPort" inputmode="numeric" autocomplete="off" value="${lmEsc(port)}"></div><div class="tgt-popover-field"><label for="lmFResult">Result</label><select id="lmFResult">${lmResultOptions("success")}</select></div><div class="tgt-popover-field"><label for="lmFNote">Note</label><input type="text" id="lmFNote" autocomplete="off" spellcheck="false"></div></div><label class="tgt-check"><input type="checkbox" id="lmFAdmin"><span>Administrator rights</span></label>`
}
function lmOpenCheckDialog(options){
options=options||{}
if(!options.row&&!(options.rows||[]).length&&options.lootId===undefined){lmToast("Save a credential in Loot first","error");return}
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover tgt-loot-form lm-dlg glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-labelledby","lmDlgTitle")
const row=options.row||null,column=options.column||null
const title=row&&column?lmRowLabel(row)+" on "+column.host:(options.title||"Add a check")
const fixedRow=row||(options.lootId!==undefined?{loot_id:options.lootId,username:options.label||"",kind_label:""}:null)
pop.innerHTML=`<div class="tgt-popover-title" id="lmDlgTitle">${lmEsc(title)}</div><div class="lm-dlg-checks">${options.lootId!==undefined||(row&&column)?'<div class="lm-dlg-empty">Loading...</div>':""}</div><div class="lm-dlg-sub">${row&&column?"Add or update a check":"New check"}</div>${lmCheckFormHtml({row:fixedRow,column,rows:options.rows})}<div class="tgt-popover-error hidden" id="lmFError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="lmFCancel">Close</button><button type="button" class="tgt-popover-confirm" id="lmFSave">Save check</button></div>`
openModal(pop)
const $=(selector)=>pop.querySelector(selector)
const lootId=()=>fixedRow?fixedRow.loot_id:Number($("#lmFLoot").value)
const list=$(".lm-dlg-checks")
let changed=false
const loadChecks=()=>{
if(!(options.lootId!==undefined||(row&&column)))return Promise.resolve()
return bridgeCall("loot.checks",[lootId()]).then((checks)=>{
const shown=column?(checks||[]).filter((check)=>check.host===column.host&&(!column.service||check.service===column.service)&&(!column.port||Number(check.port)===Number(column.port))):(checks||[])
list.innerHTML=lmChecksListHtml(shown,!column)
}).catch((err)=>{list.innerHTML=`<div class="lm-dlg-empty">${lmEsc(lmErr(err,"Could not load the checks"))}</div>`})
}
list.addEventListener("click",(event)=>{
const del=event.target.closest("[data-lm-del]")
if(!del)return
bridgeCall("loot.check_delete",[Number(del.dataset.lmDel)]).then(()=>{changed=true;return loadChecks()}).catch((err)=>lmToast(lmErr(err,"Delete failed"),"error"))
})
const finish=()=>{closeModal(true);if(changed){if(typeof options.onChanged==="function")options.onChanged();if(lmState.host)lmLoad()}}
$("#lmFCancel").addEventListener("click",finish)
$("#lmFSave").addEventListener("click",()=>{
const payload=lmCheckPayload({loot_id:lootId(),host:column?column.host:$("#lmFHost").value,service:$("#lmFService").value,port:$("#lmFPort").value,result:$("#lmFResult").value,admin:$("#lmFAdmin").checked,note:$("#lmFNote").value,target_id:column?column.target_id:""})
const error=lmCheckError(payload)
const box=$("#lmFError")
if(error){box.textContent=error;box.classList.remove("hidden");return}
box.classList.add("hidden")
bridgeCall("loot.check_add",[payload]).then((saved)=>{
changed=true
lmToast(saved&&saved.outcome==="skipped"?"That check is already recorded":"Check saved")
if(options.lootId!==undefined||(row&&column)){$("#lmFNote").value="";return loadChecks()}
finish()
}).catch((err)=>{box.textContent=lmErr(err,"Save failed");box.classList.remove("hidden")})
})
loadChecks()
const first=pop.querySelector("#lmFHost")||pop.querySelector("#lmFService")
if(first)first.focus()
}
function lmOpenChecksDialog(item,onChanged){
if(!item)return
lmOpenCheckDialog({lootId:item.id,label:item.username||item.hash_type||item.kind_label||"Credential",title:"Checks of "+(item.username||item.hash_type||item.kind_label||"this credential"),onChanged})
}
function lmOpenMarkDialog(){
const cells=lmSelectionCells(lmState.data,lmState.selectedCells)
if(!cells.length)return
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover tgt-loot-form lm-dlg glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-labelledby","lmMarkTitle")
pop.innerHTML=`<div class="tgt-popover-title" id="lmMarkTitle">Mark ${cells.length} cell${cells.length===1?"":"s"} tested</div><div class="tgt-hint">One check per selected credential and host. A newer check for the same host and service replaces the older one.</div><div class="tgt-loot-grid lm-dlg-grid"><div class="tgt-popover-field"><label for="lmMResult">Result</label><select id="lmMResult">${lmResultOptions("fail")}</select></div><div class="tgt-popover-field"><label for="lmMService">Service</label><input type="text" id="lmMService" autocomplete="off" spellcheck="false" placeholder="smb, winrm, ssh..."></div><div class="tgt-popover-field"><label for="lmMPort">Port</label><input type="text" id="lmMPort" inputmode="numeric" autocomplete="off"></div><div class="tgt-popover-field"><label for="lmMNote">Note</label><input type="text" id="lmMNote" autocomplete="off" spellcheck="false"></div></div><label class="tgt-check"><input type="checkbox" id="lmMAdmin"><span>Administrator rights</span></label><div class="tgt-popover-error hidden" id="lmMError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="lmMCancel">Cancel</button><button type="button" class="tgt-popover-confirm" id="lmMGo">Mark tested</button></div>`
openModal(pop)
const $=(selector)=>pop.querySelector(selector)
$("#lmMCancel").addEventListener("click",()=>closeModal())
$("#lmMGo").addEventListener("click",()=>{
const payload=lmMarkPayload({result:$("#lmMResult").value,service:$("#lmMService").value,port:$("#lmMPort").value,note:$("#lmMNote").value,admin:$("#lmMAdmin").checked})
bridgeCall("loot.check_mark",[cells,payload.result,payload.fields]).then((res)=>{
closeModal(true)
lmState.selectedCells.clear()
lmToast(`${(res.added||0)+(res.updated||0)} check${(res.added||0)+(res.updated||0)===1?"":"s"} saved`+(res.skipped?`, ${res.skipped} unchanged`:""))
lmLoad()
}).catch((err)=>{const box=$("#lmMError");box.textContent=lmErr(err,"Could not save the checks");box.classList.remove("hidden")})
})
$("#lmMResult").focus()
}
function lmOpenReportDialog(){
const ids=Array.from(lmState.selectedRows)
if(!ids.length)return
bridgeCall("reports.list").then((reports)=>{
if(!reports||!reports.length){lmToast("Create a report first","error");return}
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover glass-panel"
pop.setAttribute("role","dialog")
pop.innerHTML=`<div class="tgt-popover-title">Add credential reuse to a report</div><div class="tgt-popover-field"><label for="lmRptPick">Report</label><select id="lmRptPick">${reports.map((report)=>`<option value="${lmEsc(report.id)}">${lmEsc(report.title||"Untitled report")}</option>`).join("")}</select></div><div class="tgt-hint">A "Credential reuse" section is added with one table row per credential: user, hosts where it worked, service and admin rights. Secrets are never included. Credentials without a successful check are left out.</div><div class="tgt-popover-actions"><button type="button" id="lmRptCancel">Cancel</button><button type="button" class="tgt-popover-confirm" id="lmRptGo">Add to report</button></div>`
openModal(pop)
pop.querySelector("#lmRptCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#lmRptGo").addEventListener("click",()=>{
bridgeCall("loot.reuse_to_report",[pop.querySelector("#lmRptPick").value,ids]).then((res)=>{
closeModal(true)
lmState.selectedRows.clear()
lmRenderToolbarOnly()
lmRender()
lmToast(`Added ${res.count} credential${res.count===1?"":"s"} to the report`)
}).catch((err)=>lmToast(lmErr(err,"Could not add to the report"),"error"))
})
}).catch((err)=>lmToast(lmErr(err,"Could not list the reports"),"error"))
}
function lmMount(container,context){
lmState.host=container
lmState.context=context||null
lmSetScope(context)
container.classList.add("lm-view")
container.addEventListener("click",lmOnClick)
container.addEventListener("change",lmOnChange)
container.addEventListener("keydown",lmOnKey)
container.addEventListener("scroll",lmOnScrollCapture,true)
lmRender()
return ()=>{container.removeEventListener("click",lmOnClick);container.removeEventListener("change",lmOnChange);container.removeEventListener("keydown",lmOnKey);container.removeEventListener("scroll",lmOnScrollCapture,true);if(lmState.host===container)lmState.host=null}
}
function lmRefresh(container,context){
if(context)lmState.context=context
if(container&&lmState.host!==container)lmState.host=container
if(lmSetScope(lmState.context))lmRender()
return lmLoad()
}
if(typeof LoyaExtensions!=="undefined"){
LoyaExtensions.register("targets.workspace_views",{id:"reuse",label:"Reuse",icon:"table",order:20,mount:lmMount,refresh:lmRefresh})
LoyaExtensions.register("targets.profile_views",{id:"reuse",label:"Reuse",icon:"table",order:20,mount:lmMount,refresh:lmRefresh,count:lmCount})
}
if(typeof module!=="undefined"&&module.exports)module.exports={LM_RESULTS,LM_ROW_HEIGHT,LM_WINDOW,LM_MASK,lmState,lmEsc,lmDate,lmResultMeta,lmCellKey,lmCheckLine,lmCellTitle,lmWindow,lmMoveFocus,lmHeadHtml,lmCellHtml,lmRowHtml,lmBodyHtml,lmToolbarHtml,lmSummaryText,lmEmptyHtml,lmSelectionCells,lmMarkPayload,lmCheckPayload,lmCheckError,lmChecksListHtml,lmCheckFormHtml,lmMount,lmRefresh,lmFiltersPayload,lmSetScope,lmScopeSummary,lmSummaryLine,lmCount}
