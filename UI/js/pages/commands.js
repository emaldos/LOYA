let cmdsState={rows:[],search:"",categoryFilter:"",linkFilter:"",sortKey:"",sortDir:1,history:{},page:0,pageSize:20,stamp:"",pollTimer:null,clickTimer:null,sortMode:"",fillLive:true,favorites:[],favoritesOnly:false,favoritesSaved:false,liveMap:{},liveName:"",liveSig:""}
let cmdsPager=null
let cmdsSaveQueue=Promise.resolve()
let cmdsRefreshStarted=0,cmdsRefreshApplied=0
let cmdsFavoriteTurn=0,cmdsFavoriteApplied=0
const CMDS_SAVE_WAIT_MS=8000,CMDS_STAMP_WAIT_MS=3000
const cmdsFavoriteRequests=new Map()
const cmdsFavoriteNewest=new Map()
const cmdsSettingRequests=new Map()
// Escapes quotes too: the result is also placed inside HTML attributes (title, data-*, value). The old textContent/innerHTML
// trick left " unescaped, so a saved name like  " onmouseover="...  injected a handler with full bridge access.
function cmdsEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function cmdsFilterRows(rows,st){
let list=rows||[]
const q=(st.search||"").trim().toLowerCase()
if(st.linkFilter==="linked")list=list.filter((r)=>r.src==="Commands")
else if(st.linkFilter==="standalone")list=list.filter((r)=>r.src==="CommandsNotes")
if(q)list=list.filter((r)=>[r.title,r.note_name,r.group_name,r.category,r.sub,r.tags,r.command,r.description].join(" ").toLowerCase().includes(q))
if(st.categoryFilter)list=list.filter((r)=>r.category===st.categoryFilter)
if(st.favoritesOnly)list=list.filter((r)=>(st.favorites||[]).includes(snipFavKey(r)))
if(st.sortMode)return snipSortRows(list,st.sortMode,(r)=>(st.favorites||[]).includes(snipFavKey(r)))
const key=st.sortKey,dir=st.sortDir||1
if(!key)return list.slice()
return list.slice().sort((a,b)=>{
const av=(a[key]||"").toString().toLowerCase()
const bv=(b[key]||"").toString().toLowerCase()
if(av<bv)return -1*dir
if(av>bv)return 1*dir
return 0
})
}
function cmdsBraceContext(text,pos){
const left=String(text||"").slice(0,pos)
const lastOpen=left.lastIndexOf("{")
if(lastOpen<0)return null
const lastClose=left.lastIndexOf("}")
if(lastClose>lastOpen)return null
if(left.slice(lastClose+1,lastOpen).includes("{"))return null
const prefix=left.slice(lastOpen+1)
if(/[{}\r\n]/.test(prefix))return null
return {prefix,start:lastOpen+1,end:pos}
}
function cmdsApplyBraceKey(text,ctx,key){
const t=String(text||"")
const before=t.slice(0,ctx.start)+key
let after=t.slice(ctx.end)
if(!after.startsWith("}"))after="}"+after
return {text:before+after,pos:before.length+1}
}
function cmdsInsertToken(text,selStart,selEnd,token){
const raw=String(token||"").trim().replace(/^\{+|\}+$/g,"")
const t=String(text||"")
if(!raw)return {text:t,pos:selEnd}
const tok="{"+raw+"}"
const before=t.slice(0,selStart)+tok
return {text:before+t.slice(selEnd),pos:before.length}
}
function cmdsElementMatches(rows,prefix,limit){
const p=String(prefix||"").trim().replace(/^\{+|\}+$/g,"").toLowerCase()
const out=(rows||[]).filter((r)=>r&&r.key&&(!p||r.key.toLowerCase().startsWith(p)))
return limit>0?out.slice(0,limit):out
}
function cmdsSplitTags(s){
const out=[],seen=new Set()
String(s||"").replace(/;/g,",").split(",").forEach((p)=>{
const t=p.trim().split(/\s+/).filter(Boolean).join(" ")
if(!t||seen.has(t.toLowerCase()))return
seen.add(t.toLowerCase());out.push(t)
})
return out
}
function cmdsTagContext(text,pos){
const t=String(text||"")
const isSep=(c)=>c===","||c===";"
let start=pos
while(start>0&&!isSep(t[start-1]))start--
let end=pos
while(end<t.length&&!isSep(t[end]))end++
return {prefix:t.slice(start,pos).trim(),start,end}
}
function cmdsTagMatches(all,text,ctx,limit){
const p=(ctx.prefix||"").toLowerCase()
if(!p)return []
const others=new Set(cmdsSplitTags(text.slice(0,ctx.start)+","+text.slice(ctx.end)).map((x)=>x.toLowerCase()))
const seen=new Set()
return (all||[]).filter((tag)=>{
const k=String(tag||"").toLowerCase()
if(!k||seen.has(k)||others.has(k)||k===p||!k.startsWith(p))return false
seen.add(k);return true
}).slice(0,limit||8)
}
function cmdsApplyTag(text,ctx,tag){
const t=String(text||"")
const before=t.slice(0,ctx.start).replace(/\s+$/,"")
const after=t.slice(ctx.end).replace(/^[,;]\s*/,"")
const head=(before?before.replace(/[,;]$/,"")+", ":"")+tag+", "
return {text:head+after,pos:head.length}
}
function cmdsFormSig(d){
return JSON.stringify([d.cmd_note_title,d.command_type,d.noise_level,d.category,d.sub_category,d.description,d.tags,d.command].map((v)=>String(v==null?"":v)))
}
function cmdsRelatedSummary(notes){
const names=(notes||[]).map((n)=>n.note_name||"").filter(Boolean)
const shown=names.slice(0,3)
if(names.length>3)shown.push("+"+(names.length-3)+" more")
return shown.join(", ")||"-"
}
function cmdsSizeLabel(cmd){
const s=String(cmd||"")
const lines=Math.max(1,s.split(/\r?\n/).length)
return s.length+" chars | "+lines+" line"+(lines===1?"":"s")
}
function cmdsFilterSort(){
return cmdsFilterRows(cmdsState.rows,cmdsState)
}
function cmdsRenderCategoryFilter(){
const sel=document.getElementById("cmdsCategoryFilter")
const cur=sel.value
const cats=Array.from(new Set(cmdsState.rows.map((r)=>r.category).filter(Boolean))).sort((a,b)=>a.localeCompare(b))
sel.innerHTML='<option value="">All Categories</option>'+cats.map((c)=>`<option value="${cmdsEscapeHtml(c)}">${cmdsEscapeHtml(c)}</option>`).join("")
sel.value=cats.includes(cur)?cur:""
cmdsState.categoryFilter=sel.value
}
function cmdsRowKey(row){return row.src+":"+row.id}
function cmdsRowHtml(row){
const linked=row.src==="Commands"
const favorite=cmdsIsFavorite(row)
const shown=cmdsShownCommand(row)
return `<td class="cmds-cell-fav"><button type="button" class="cmds-fav-toggle${favorite?" active":""}" title="${favorite?"Remove Favorite":"Add Favorite"}" aria-pressed="${favorite}"><i class="icon ${favorite?"icon-star-filled":"icon-star"}"></i></button></td><td class="cmds-cell-title" title="${cmdsEscapeHtml(row.title)}">${cmdsEscapeHtml(row.title)}</td><td>${notesCmdTypeBadgeHtml(row.command_type)}</td><td>${cmdsNoiseBadgeHtml(row.noise_level)}</td><td>${cmdsEscapeHtml(row.category)}</td><td>${cmdsEscapeHtml(row.sub)}</td><td class="cmds-cell-command" title="${cmdsEscapeHtml(shown)}">${cmdsEscapeHtml(shown)}</td><td class="cmds-cell-desc" title="${cmdsEscapeHtml(row.description)}">${cmdsEscapeHtml(row.description)}</td><td><span class="cmds-badge ${linked?"cmds-badge-linked":"cmds-badge-standalone"}">${linked?"Linked":"Standalone"}</span>${archChipHtml(row)}</td><td class="cmds-cell-run"><button type="button" class="cmds-run-btn cmds-copy-btn" title="Copy Command" aria-label="Copy Command"><i class="icon icon-copy"></i></button><button type="button" class="cmds-run-btn cmds-go-btn" title="Run in Terminal" aria-label="Run in Terminal"><i class="icon icon-command-line"></i></button></td>`
}
function cmdsFocusRow(key){
const tbody=document.getElementById("cmdsTableBody")
const row=tbody&&Array.from(tbody.children).find((item)=>item.dataset.key===key)
if(row)row.focus()
}
function cmdsRowKeydown(row,tr,event){
if(event.target!==tr)return
if(event.key==="Enter"||event.key===" "){event.preventDefault();cmdsRowAction(row,event);return}
const step=event.key==="ArrowDown"?tr.nextElementSibling:event.key==="ArrowUp"?tr.previousElementSibling:null
if(step){event.preventDefault();step.focus()}
}
function cmdsRenderRow(row){
const tr=document.createElement("tr")
tr.className="cmds-row"
tr.tabIndex=0
tr.dataset.key=cmdsRowKey(row)
tr.innerHTML=cmdsRowHtml(row)
tr.querySelector(".cmds-fav-toggle").addEventListener("click",(e)=>{e.stopPropagation();cmdsToggleFavorite(row)})
tr.querySelector(".cmds-copy-btn").addEventListener("click",(e)=>{e.stopPropagation();cmdsCopyCommand(row);showToast("Copied command")})
tr.querySelector(".cmds-go-btn").addEventListener("click",(e)=>{e.stopPropagation();cmdsRunButton(row,e)})
tr.querySelectorAll("button").forEach((button)=>button.addEventListener("dblclick",(e)=>e.stopPropagation()))
tr.addEventListener("click",(e)=>cmdsHandleRowClick(row,e))
tr.addEventListener("keydown",(e)=>cmdsRowKeydown(row,tr,e))
tr.addEventListener("dblclick",(e)=>{e.preventDefault();clearTimeout(cmdsState.clickTimer);cmdsOpenForm(row)})
tr.addEventListener("auxclick",(e)=>{if(e.button===1){e.preventDefault();cmdsRunRow(row,"new")}})
tr.addEventListener("contextmenu",(e)=>{e.preventDefault();cmdsOpenContextMenu(row,e.clientX,e.clientY)})
return tr
}
function cmdsRenderTable(){
const tbody=document.getElementById("cmdsTableBody")
if(!tbody)return
const active=document.activeElement
const focusedRow=active&&tbody.contains(active)?active.closest("tr"):null
tbody.innerHTML=""
const list=cmdsFilterSort()
const view=LoyaPager.slice(list,cmdsState.page,cmdsState.pageSize)
cmdsState.page=view.page
const empty=document.getElementById("cmdsEmptyMsg")
empty.classList.toggle("hidden",list.length>0)
empty.textContent=cmdsState.favoritesOnly?"No favorite commands found. Star a command, or turn Favorites off to see them all.":"No commands found"
cmdsSyncToolbar()
view.rows.forEach((row)=>tbody.appendChild(cmdsRenderRow(row)))
if(focusedRow)cmdsFocusRow(focusedRow.dataset.key)
document.querySelectorAll(".cmds-table th[data-sort]").forEach((th)=>{
const on=th.dataset.sort===cmdsState.sortKey
th.classList.toggle("sorted",on)
if(!th.dataset.label)th.dataset.label=th.textContent
th.textContent=th.dataset.label+(on?(cmdsState.sortDir>0?" ▲":" ▼"):"")
})
if(cmdsPager)cmdsPager.update({page:view.page,pages:view.pages,label:cmdsTotalLabel(list.length,cmdsState),size:cmdsState.pageSize})
}
function cmdsShowPage(page){
cmdsState.page=page
cmdsRenderTable()
const scroller=document.getElementById("cmdsTableScroll")
if(scroller)scroller.scrollTop=0
}
function cmdsSetPageSize(size){
if(!LoyaPager.DEFAULT_SIZES.includes(size))return
return cmdsSaveSetting("page_size",size,cmdsState.pageSize,(value)=>{cmdsState.pageSize=value;cmdsShowPage(0)})
}
function cmdsCopyText(text){
if(navigator.clipboard)navigator.clipboard.writeText(text||"").catch(()=>{})
}
function cmdsShownCommand(row){
return cmdsApplyLiveMap(String(row.command||"").trim(),cmdsState.fillLive?cmdsState.liveMap:{})
}
function cmdsCopyCommand(row){
cmdsCopyText(cmdsShownCommand(row))
}
function cmdsTotalLabel(count,state){
const total=count===state.rows.length?"Total: "+count:"Total: "+count+" of "+state.rows.length
if(!state.fillLive)return total
return total+(state.liveName?", filled for "+state.liveName:", no live target")
}
function cmdsSyncToolbar(){
;[["cmdsFillBtn",cmdsState.fillLive],["cmdsFavBtn",cmdsState.favoritesOnly]].forEach(([id,on])=>{
const button=document.getElementById(id)
button.classList.toggle("active",on)
button.setAttribute("aria-pressed",String(on))
})
const sort=document.getElementById("cmdsSortMode")
if(sort.value!==cmdsState.sortMode)sort.value=cmdsState.sortMode
}
function cmdsIsFavorite(row){return cmdsState.favorites.includes(snipFavKey(row))}
function cmdsSettled(promise,milliseconds){
return new Promise((resolve)=>{
const timer=setTimeout(()=>resolve(false),milliseconds)
const end=()=>{clearTimeout(timer);resolve(true)}
promise.then(end,end)
})
}
function cmdsQueued(task){
let late=false
const run=cmdsSaveQueue.then(()=>task(()=>late))
cmdsSaveQueue=cmdsSaveQueue.then(()=>cmdsSettled(run,CMDS_SAVE_WAIT_MS)).then((done)=>{late=!done})
return run
}
function cmdsApplyFavorites(stored,turn){
if(turn<cmdsFavoriteApplied)return false
cmdsFavoriteApplied=turn
cmdsState.favorites=stored.favorites
cmdsState.favoritesSaved=stored.favorites_only
return true
}
function cmdsReadFavorites(){
const turn=++cmdsFavoriteTurn
return cmdsQueued(()=>bridgeCall("search.favorites").then((stored)=>cmdsApplyFavorites(stored,turn)))
}
function cmdsSaveFailed(err,fallback){showToast(err&&err.message?err.message:fallback,"error")}
function cmdsChangeFavorites(name,wanted,method,args,applied){
const request={wanted,again:()=>cmdsChangeFavorites(name,wanted,method,args,applied)}
const turn=++cmdsFavoriteTurn
cmdsFavoriteRequests.set(name,request)
cmdsFavoriteNewest.set(name,request)
const done=(stored)=>{
if(cmdsApplyFavorites(stored,turn)){if(applied)applied();return}
if(cmdsFavoriteNewest.get(name)!==request)cmdsFavoriteNewest.get(name).again()
else cmdsReadFavorites().then(()=>{if(applied)applied();cmdsRenderTable()}).catch(()=>{})
}
return cmdsQueued(()=>bridgeCall(method,args).then(done).catch((err)=>{
cmdsSaveFailed(err,"Could not save the favorites")
return bridgeCall("search.favorites").then(done).catch(()=>{})
})).then(()=>{
if(cmdsFavoriteRequests.get(name)===request)cmdsFavoriteRequests.delete(name)
cmdsRenderTable()
})
}
function cmdsWanted(name,shown){
const request=cmdsFavoriteRequests.get(name)
return !(request?request.wanted:shown)
}
function cmdsToggleFavorite(row){
const key=snipFavKey(row)
const add=cmdsWanted("star:"+key,cmdsIsFavorite(row))
return cmdsChangeFavorites("star:"+key,add,"search.set_favorite",[key,add])
}
function cmdsToggleFavoritesOnly(){
const on=cmdsWanted("filter",cmdsState.favoritesOnly)
return cmdsChangeFavorites("filter",on,"search.set_favorites_only",[on],()=>{cmdsState.favoritesOnly=cmdsState.favoritesSaved;cmdsState.page=0})
}
function cmdsSaveSetting(name,value,before,apply){
const request={value}
cmdsSettingRequests.set(name,request)
const restore=(stored)=>{if(cmdsSettingRequests.get(name)===request)apply(stored)}
apply(value)
return cmdsQueued((isLate)=>bridgeCall("commands.set_"+name,[value]).then(()=>{
const newest=cmdsSettingRequests.get(name)
if(isLate()&&newest!==request&&newest&&"value" in newest)cmdsQueued(()=>bridgeCall("commands.set_"+name,[newest.value])).catch((err)=>cmdsSaveFailed(err,"Could not save the setting"))
},(err)=>{
cmdsSaveFailed(err,"Could not save the setting")
return bridgeCall("commands.get_"+name).then(restore,()=>restore(before))
}))
}
function cmdsSetFillLive(on){
return cmdsSaveSetting("fill_live",on,cmdsState.fillLive,(value)=>{cmdsState.fillLive=value!==false;cmdsRenderTable()})
}
function cmdsReadSetting(name,apply){
const request={}
cmdsSettingRequests.set(name,request)
return cmdsQueued(()=>bridgeCall("commands.get_"+name)).then((stored)=>{if(cmdsSettingRequests.get(name)===request){apply(stored);cmdsRenderTable()}}).catch(()=>{})
}
function cmdsApplyLive(result){
const signature=snipLiveSig(result)
if(signature===cmdsState.liveSig)return false
cmdsState.liveSig=signature
cmdsState.liveMap=(result&&result.map)||{}
cmdsState.liveName=(result&&result.name)||""
return true
}
function cmdsRefreshLive(){
return bridgeCall("search.live_target").then((result)=>{if(cmdsApplyLive(result)&&cmdsState.fillLive)cmdsRenderTable()}).catch(()=>{})
}
function cmdsOpenQuickRun(){
cmdsSettingRequests.set("fill_live",{})
cmdsState.fillLive=true
return cmdsRefresh().then(()=>{
const favorites=cmdsReadFavorites()
favorites.then(()=>{cmdsState.favoritesOnly=cmdsState.favoritesSaved;cmdsShowPage(0)}).catch(()=>{})
return cmdsSettled(favorites,CMDS_SAVE_WAIT_MS)
})
}
const NOISE_LEVEL_OPTIONS=["stealthy","normal","noisy","destructive"]
function cmdsNoiseBadgeHtml(level){
const v=(level||"normal").toLowerCase()
return `<span class="cmds-noise cmds-noise-${cmdsEscapeHtml(v)}">${cmdsEscapeHtml(v)}</span>`
}
function cmdsTargetSnapshot(){
return bridgeCall("search.live_target").then((res)=>(res&&res.map)||{}).catch(()=>({}))
}
function cmdsRecordRun(row,text){
return cmdsTargetSnapshot().then((snap)=>bridgeCall("commands.record_run",[row.id,row.src,text,snap]).catch(()=>{}))
}
// Fill {KEY} placeholders from the live target; keys without a live value stay as {KEY} for the run prompt.
function cmdsApplyLiveMap(text,map){return LoyaElements.resolve(text,map).text}
function cmdsResolveLive(text){return cmdsTargetSnapshot().then((map)=>LoyaElements.resolve(text,map))}
function cmdsRunInTerminal(row,textOverride,event){
const raw=textOverride!==undefined?textOverride:(row.command||"")
if(!raw.trim()){showToast("Nothing to run","error");return}
const meta={noise_level:row.noise_level,confirmMode:event&&event.confirmMode?event.confirmMode:termState.commandRunConfirm,destination:event&&event.destination?event.destination:undefined}
;(textOverride!==undefined?Promise.resolve({text:raw}):cmdsResolveLive(raw)).then((filled)=>termDispatchRun(filled.text,Object.assign(meta,{unresolved:filled.missing})).then((id)=>{
if(id)cmdsRecordRun(row,filled.text)
})).catch((err)=>showToast(err&&err.message?err.message:"Run failed","error"))
}
function cmdsStricterConfirm(first,second){return termStricterConfirm(first,second)}
function cmdsConfirmMode(){return cmdsStricterConfirm(termState.commandRunConfirm,termState.snippetRunConfirm)}
function cmdsRunRow(row,destination){cmdsRunInTerminal(row,undefined,{confirmMode:cmdsConfirmMode(),destination})}
function cmdsRunButton(row,event){
if(event.altKey){cmdsCopyText(row.command);showToast("Copied raw command");return}
const action=termResolveClickAction("run",event)
if(action==="run"){cmdsRunRow(row);return}
cmdsResolveLive(row.command||"").then((filled)=>termPerformClickAction(action,filled.text,{noise_level:row.noise_level,confirmMode:cmdsConfirmMode(),unresolved:filled.missing,ignored:filled.ignored},event))
}
function cmdsHandleRowClick(row,event){
if(event&&event.altKey){cmdsCopyText(row.command);showToast("Copied raw command");return}
clearTimeout(cmdsState.clickTimer)
if(event&&event.detail>1)return
const ev={ctrlKey:event.ctrlKey,metaKey:event.metaKey,shiftKey:event.shiftKey,altKey:false,clientX:event.clientX,clientY:event.clientY}
cmdsState.clickTimer=setTimeout(()=>{if(cmdsPageActive())cmdsRowAction(row,ev)},240)
}
function cmdsRowAction(row,ev){
const action=termResolveClickAction(termState.commandClickAction,ev)
if(action==="copy"){cmdsOpenCard(row);return}
if(action==="run"){cmdsRunRow(row);return}
const meta={noise_level:row.noise_level,confirmMode:cmdsConfirmMode()}
cmdsResolveLive(row.command||"").then((filled)=>termPerformClickAction(action,filled.text,Object.assign(meta,{unresolved:filled.missing,ignored:filled.ignored}),ev))
}
function cmdsOpenRelatedNote(row,x,y){
if(row.src!=="Commands"){showToast("This command is not linked to a note.","error");return}
snipShowInNote(row,x==null?Math.round(window.innerWidth/2-140):x,y==null?120:y)
}
function cmdsDeleteCommand(row){
if(row.src!=="CommandsNotes"){
const name=row.note_name&&row.note_name!=="Unlinked"?row.note_name:"(unknown note)"
appConfirm(`You can't delete this here. This command belongs to Note: ${name}. Delete it from the original note, or delete the note itself.`,{okLabel:"Open Note",cancelLabel:"Close"}).then((yes)=>{if(yes)cmdsOpenRelatedNote(row)})
return
}
appConfirm(`Delete "${row.title}"? This moves it to the Recycle Bin.`,{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return
bridgeCall("commands.delete",[row.id,row.src]).then(()=>cmdsRefresh()).catch((err)=>showToast(err&&err.message?err.message:"Delete failed","error"))
})
}
function cmdsArchiveItem(row){
if(row.archived&&row.src==="Commands"&&!row.own_archived)return {label:"Archived with its note",icon:"archive",disabled:true,fn:()=>{}}
return archMenuItem("commands",{id:row.id,src:row.src,title:row.title,archived:!!row.archived},()=>cmdsRefresh())
}
function cmdsOpenContextMenu(row,x,y){
const items=[{label:"Command Info",icon:"info",fn:()=>cmdsOpenCard(row)},{label:"Copy Command",icon:"copy",fn:()=>cmdsCopyCommand(row)},{label:"Copy Raw Command",icon:"copy",fn:()=>cmdsCopyText(row.command)},{label:"Copy Title",icon:"copy",fn:()=>cmdsCopyText(row.title)},{label:"Run in Terminal",icon:"command-line",fn:()=>cmdsRunRow(row)},{label:"Run against targets...",icon:"target",fn:()=>termOpenFanoutModal(row.command||"",{noise_level:row.noise_level})}]
items.push({label:cmdsIsFavorite(row)?"Remove Favorite":"Add Favorite",icon:"star",fn:()=>cmdsToggleFavorite(row)})
if(row.src==="Commands")items.push({label:"Open Related Note",icon:"edit",fn:()=>cmdsOpenRelatedNote(row,x,y)})
items.push({label:"Edit",icon:"edit",fn:()=>cmdsOpenForm(row)})
items.push({sep:true})
items.push(cmdsArchiveItem(row))
items.push({label:"Delete",icon:"close",fn:()=>cmdsDeleteCommand(row),danger:row.src==="CommandsNotes"})
openContextMenu(items,x,Math.max(8,Math.min(y,window.innerHeight-items.length*36-24)))
}
function cmdsFormatTime(text){
const stamp=Date.parse(String(text||""))
return isNaN(stamp)?String(text||"")||"-":new Date(stamp).toLocaleString(undefined,{year:"numeric",month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})
}
function cmdsCardFields(row){
const linked=row.src==="Commands"
return [["Shell",row.command_type||"other"],["Noise",row.noise_level||"normal"],["Category",row.category],["Sub Category",row.sub],["Type",linked?"Linked to a note":"Standalone"],["Linked note",linked?row.note_name:"","cmdsCardNotes"],["Used in",linked?"...":"0 notes","cmdsCardUsedIn"],["Group",row.group_name],["Size",cmdsSizeLabel(row.command)],["Last run","...","cmdsCardLastRun"],["Created","...","cmdsCardCreated"],["Updated","...","cmdsCardUpdated"]]
}
function cmdsCardFieldHtml(field){
return `<div class="cmds-card-field"><dt>${cmdsEscapeHtml(field[0])}</dt><dd${field[2]?` id="${cmdsEscapeHtml(field[2])}"`:""}>${cmdsEscapeHtml(field[1]||"-")}</dd></div>`
}
function cmdsCardButtonHtml(id,label,icon,title){
return `<button type="button" class="cmds-card-btn" id="${id}"${title?` title="${cmdsEscapeHtml(title)}"`:""}><i class="icon icon-${icon}"></i><span>${cmdsEscapeHtml(label)}</span></button>`
}
function cmdsCardHtml(row){
const linked=row.src==="Commands"
const tags=cmdsSplitTags(row.tags)
const archive=cmdsArchiveItem(row)
const head=`<div class="cmds-card-head"><h3 id="cmdsCardTitle">${cmdsEscapeHtml(row.title)}</h3>${notesCmdTypeBadgeHtml(row.command_type)}${cmdsNoiseBadgeHtml(row.noise_level)}${archChipHtml(row)}<button type="button" class="cmds-card-close cmds-fav-toggle" id="cmdsCardFav"><i class="icon"></i></button><button type="button" class="cmds-card-close" id="cmdsCardClose" title="Close" aria-label="Close"><i class="icon icon-close"></i></button></div>`
const command=`<section class="cmds-card-section"><div class="cmds-card-section-head"><h4>Command</h4><label class="cmds-card-fill"><input type="checkbox" id="cmdsCardFill"><span>Fill for live target</span></label></div><pre class="cmds-card-code" id="cmdsCardCode" tabindex="0"></pre><p class="cmds-card-missing hidden" id="cmdsCardMissing"></p><div class="cmds-card-buttons">${cmdsCardButtonHtml("cmdsCardCopy","Copy","copy","Copy the command as shown")}${cmdsCardButtonHtml("cmdsCardCopyRaw","Copy raw","copy","Copy the command with its placeholders")}${cmdsCardButtonHtml("cmdsCardRun","Run","command-line","Run in the terminal, filled for the live target")}${cmdsCardButtonHtml("cmdsCardInsert","Type without running","edit","Put the filled command in the terminal input")}${cmdsCardButtonHtml("cmdsCardFanout","Run against targets...","target")}</div></section>`
const description=`<section class="cmds-card-section"><h4>Description</h4><p class="cmds-card-text">${cmdsEscapeHtml(row.description||"-")}</p></section>`
const tagList=`<section class="cmds-card-section"><h4>Tags</h4><div class="cmds-card-tags">${tags.length?tags.map((tag)=>`<span class="cmds-tag">${cmdsEscapeHtml(tag)}</span>`).join(""):"-"}</div></section>`
const extra='<section class="cmds-card-section hidden" id="cmdsCardLinks"></section><section class="cmds-card-section hidden" id="cmdsCardRuns"></section>'
const foot=`<div class="cmds-card-foot">${cmdsCardButtonHtml("cmdsCardEdit","Edit","edit")}${linked?cmdsCardButtonHtml("cmdsCardRelated","Open Related Note","link"):""}${cmdsCardButtonHtml("cmdsCardArchive",archive.label,archive.icon)}<button type="button" class="cmds-card-btn danger" id="cmdsCardDelete"><i class="icon icon-trash"></i><span>Delete</span></button></div>`
return `${head}<div class="cmds-card-body"><dl class="cmds-card-grid">${cmdsCardFields(row).map(cmdsCardFieldHtml).join("")}</dl>${command}${description}${tagList}${extra}</div>${foot}`
}
function cmdsCardTrapTab(card,event){
if(event.key!=="Tab")return
const stops=Array.from(card.querySelectorAll("button,input,[tabindex]")).filter((item)=>!item.disabled&&item.tabIndex>=0&&item.offsetParent!==null)
if(!stops.length)return
const first=stops[0],last=stops[stops.length-1]
if(event.shiftKey&&(document.activeElement===first||document.activeElement===card)){event.preventDefault();last.focus()}
else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
}
function cmdsOpenCard(row){
const linked=row.src==="Commands"
const key=cmdsRowKey(row)
const card=document.createElement("div")
card.id="cmdsCard"
card.className="cmds-card glass-panel"
card.tabIndex=-1
card.setAttribute("role","dialog")
card.setAttribute("aria-modal","true")
card.setAttribute("aria-labelledby","cmdsCardTitle")
card.innerHTML=cmdsCardHtml(row)
const part=(id)=>card.querySelector("#"+id)
let liveMap=cmdsState.liveMap
const fill=part("cmdsCardFill")
fill.checked=cmdsState.fillLive
function showFavorite(){
const on=cmdsIsFavorite(row)
const button=part("cmdsCardFav")
button.classList.toggle("active",on)
button.title=on?"Remove Favorite":"Add Favorite"
button.setAttribute("aria-label",button.title)
button.setAttribute("aria-pressed",String(on))
button.firstElementChild.className="icon "+(on?"icon-star-filled":"icon-star")
}
const shownText=()=>cmdsApplyLiveMap(row.command||"",fill.checked?liveMap:{})
function showCommand(){
part("cmdsCardCode").textContent=shownText()
const missing=LoyaElements.resolve(row.command||"",liveMap).missing
part("cmdsCardMissing").textContent=missing.length?"No value in the live target for: "+missing.map((name)=>"{"+name+"}").join(", "):""
part("cmdsCardMissing").classList.toggle("hidden",!missing.length||!fill.checked)
}
const closeThen=(action)=>(event)=>{closeModal(true);action(event)}
part("cmdsCardClose").addEventListener("click",()=>closeModal())
part("cmdsCardFav").addEventListener("click",()=>cmdsToggleFavorite(row).then(showFavorite))
part("cmdsCardCopyRaw").addEventListener("click",()=>{cmdsCopyText(row.command);showToast("Copied raw command")})
fill.addEventListener("change",showCommand)
part("cmdsCardCopy").addEventListener("click",()=>{cmdsCopyText(shownText());showToast("Copied command")})
part("cmdsCardRun").addEventListener("click",()=>cmdsRunRow(row))
part("cmdsCardInsert").addEventListener("click",()=>cmdsResolveLive(row.command||"").then((filled)=>termPerformClickAction("insert",filled.text,{ignored:filled.ignored})))
part("cmdsCardFanout").addEventListener("click",()=>termOpenFanoutModal(row.command||"",{noise_level:row.noise_level}))
part("cmdsCardEdit").addEventListener("click",closeThen(()=>cmdsOpenForm(row)))
part("cmdsCardDelete").addEventListener("click",closeThen(()=>cmdsDeleteCommand(row)))
const archive=cmdsArchiveItem(row)
part("cmdsCardArchive").disabled=!!archive.disabled
part("cmdsCardArchive").addEventListener("click",closeThen(archive.fn))
card.addEventListener("keydown",(event)=>cmdsCardTrapTab(card,event))
openModal(card,{onBeforeClose:()=>{setTimeout(()=>cmdsFocusRow(key),0);return true}})
showCommand()
showFavorite()
card.focus()
const current=(apply)=>(result)=>{if(document.getElementById("cmdsCard")===card)apply(result)}
cmdsTargetSnapshot().then(current((map)=>{liveMap=map;showCommand()}))
bridgeCall("commands.details",[row.id,row.src]).then(current((details)=>{
part("cmdsCardCreated").textContent=cmdsFormatTime(details.created_at)
part("cmdsCardUpdated").textContent=cmdsFormatTime(details.updated_at)
})).catch((err)=>console.error("command details failed",err))
bridgeCall("commands.runs",[row.id,row.src]).then(current((runs)=>{
part("cmdsCardLastRun").textContent=runs.length?cmdsFormatTime(runs[0].ran_at):"Never"
if(!runs.length)return
const wrap=part("cmdsCardRuns")
wrap.classList.remove("hidden")
wrap.innerHTML="<h4>Recently run</h4>"+runs.map((run)=>`<div class="cmds-card-run" title="${cmdsEscapeHtml(run.text)}"><span>${cmdsEscapeHtml(cmdsFormatTime(run.ran_at))}</span><code>${cmdsEscapeHtml(run.text)}</code></div>`).join("")
})).catch((err)=>console.error("command runs failed",err))
if(!linked)return
const related=part("cmdsCardRelated")
related.disabled=true
related.addEventListener("click",closeThen((event)=>cmdsOpenRelatedNote(row,event.clientX-280,event.clientY-120)))
bridgeCall("search.related_notes",[row]).then(current((all)=>{
const notes=all||[]
const openable=notes.filter((note)=>note.note_id!=null)
part("cmdsCardUsedIn").textContent=notes.length+" note"+(notes.length===1?"":"s")
if(notes.length)part("cmdsCardNotes").textContent=cmdsRelatedSummary(notes)
related.disabled=!openable.length
if(!openable.length)return
const wrap=part("cmdsCardLinks")
wrap.classList.remove("hidden")
wrap.innerHTML=`<h4>Used in ${openable.length} note${openable.length===1?"":"s"}</h4>`
openable.forEach((note)=>{
const button=document.createElement("button")
button.type="button"
button.className="cmds-card-link"
button.textContent=(note.note_name||"Untitled")+(note.group_name?"  |  "+note.group_name:"")
button.addEventListener("click",closeThen(()=>goToPage("notes").then(()=>notesOpen(note.note_id))))
wrap.appendChild(button)
})
})).catch((err)=>console.error("related notes failed",err))
}
function cmdsOpenCommand(id,src){
const find=()=>(cmdsState.rows||[]).find((row)=>String(row.id)===String(id)&&row.src===src)
const ready=find()?Promise.resolve():cmdsRefresh()
return ready.then(()=>{
const row=find()
if(row)cmdsOpenCard(row)
else showToast("That command no longer exists","error")
})
}
function cmdsClosePopover(){
closeModal(true)
}
function cmdsSuggestHide(){
const el=document.getElementById("cmdsSuggest")
if(el)el.remove()
cmdsSuggestState={items:[],selected:0,onPick:null,input:null}
}
let cmdsSuggestState={items:[],selected:0,onPick:null,input:null}
function cmdsSuggestRender(){
const st=cmdsSuggestState
let el=document.getElementById("cmdsSuggest")
if(!st.items.length||!st.input){cmdsSuggestHide();return}
if(!el){
el=document.createElement("div")
el.id="cmdsSuggest"
el.className="cmds-suggest glass-panel"
document.body.appendChild(el)
}
el.innerHTML=""
st.items.forEach((it,i)=>{
const b=document.createElement("button")
b.type="button"
b.className="cmds-suggest-item"+(i===st.selected?" active":"")
b.textContent=it.label
if(it.title)b.title=it.title
b.addEventListener("mousedown",(e)=>{e.preventDefault();cmdsSuggestPick(i)})
el.appendChild(b)
})
const input=st.input
let top,left
if(input.tagName==="TEXTAREA"&&typeof notesCaretCoords==="function"){const c=notesCaretCoords(input,input.selectionStart);top=c.top;left=c.left}
else{const r=input.getBoundingClientRect();top=r.bottom+2;left=r.left}
el.style.top=Math.round(Math.max(4,Math.min(top,window.innerHeight-el.offsetHeight-8)))+"px"
el.style.left=Math.round(Math.max(4,Math.min(left,window.innerWidth-el.offsetWidth-8)))+"px"
}
function cmdsSuggestShow(input,items,onPick){
cmdsSuggestState={items,selected:0,onPick,input}
cmdsSuggestRender()
}
function cmdsSuggestPick(i){
const st=cmdsSuggestState
const it=st.items[i]
const fn=st.onPick
cmdsSuggestHide()
if(it&&fn)fn(it)
}
function cmdsSuggestKeydown(e,input){
const st=cmdsSuggestState
if(!st.items.length||st.input!==input)return false
if(e.key==="ArrowDown"){e.preventDefault();st.selected=Math.min(st.items.length-1,st.selected+1);cmdsSuggestRender();return true}
if(e.key==="ArrowUp"){e.preventDefault();st.selected=Math.max(0,st.selected-1);cmdsSuggestRender();return true}
if(e.key==="Enter"||e.key==="Tab"){e.preventDefault();cmdsSuggestPick(st.selected);return true}
if(e.key==="Escape"){e.preventDefault();cmdsSuggestHide();return true}
return false
}
function cmdsWireCommandSuggest(ta,getRows,markDirty){
function refresh(){
const ctx=cmdsBraceContext(ta.value,ta.selectionStart)
if(!ctx||ta.selectionStart!==ta.selectionEnd||document.activeElement!==ta){if(cmdsSuggestState.input===ta)cmdsSuggestHide();return}
getRows().then((rows)=>{
const ctx2=cmdsBraceContext(ta.value,ta.selectionStart)
if(!ctx2||document.activeElement!==ta)return
const items=cmdsElementMatches(rows,ctx2.prefix,3).map((r)=>({label:r.token||"{"+r.key+"}",key:r.key,title:"Usage: "+(r.usage||0)+" | Priority: "+(r.priority||0)}))
if(!items.length){if(cmdsSuggestState.input===ta)cmdsSuggestHide();return}
cmdsSuggestShow(ta,items,(it)=>{
const c=cmdsBraceContext(ta.value,ta.selectionStart)
if(!c)return
const res=cmdsApplyBraceKey(ta.value,c,it.key)
ta.value=res.text
ta.selectionStart=ta.selectionEnd=res.pos
ta.focus()
markDirty()
})
})
}
ta.addEventListener("keydown",(e)=>{
if(cmdsSuggestKeydown(e,ta))return
if(e.key==="{"&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
e.preventDefault()
const s=ta.selectionStart,en=ta.selectionEnd
ta.value=ta.value.slice(0,s)+"{}"+ta.value.slice(en)
ta.selectionStart=ta.selectionEnd=s+1
markDirty()
refresh()
return
}
if(e.key==="}"&&cmdsSuggestState.input===ta)cmdsSuggestHide()
if(e.key==="}"&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&ta.selectionStart===ta.selectionEnd&&ta.value.charAt(ta.selectionStart)==="}"){e.preventDefault();ta.selectionStart=ta.selectionEnd=ta.selectionStart+1}
})
ta.addEventListener("input",refresh)
ta.addEventListener("click",refresh)
ta.addEventListener("blur",()=>setTimeout(()=>{if(cmdsSuggestState.input===ta&&document.activeElement!==ta)cmdsSuggestHide()},150))
}
function cmdsWireTagSuggest(input){
function refresh(){
const ctx=cmdsTagContext(input.value,input.selectionStart)
const items=cmdsTagMatches(cmdsState.history.tags||[],input.value,ctx,8).map((t)=>({label:t,tag:t}))
if(!items.length||document.activeElement!==input){if(cmdsSuggestState.input===input)cmdsSuggestHide();return}
cmdsSuggestShow(input,items,(it)=>{
const c=cmdsTagContext(input.value,input.selectionStart)
const res=cmdsApplyTag(input.value,c,it.tag)
input.value=res.text
input.selectionStart=input.selectionEnd=res.pos
input.focus()
input.dispatchEvent(new Event("input"))
})
}
input.addEventListener("keydown",(e)=>{cmdsSuggestKeydown(e,input)})
input.addEventListener("input",refresh)
input.addEventListener("blur",()=>setTimeout(()=>{if(cmdsSuggestState.input===input&&document.activeElement!==input)cmdsSuggestHide()},150))
}
function cmdsOpenElementsPanel(pop,ta,getRows,markDirty){
const panel=pop.querySelector("#cmdsElementsPanel")
if(!panel.classList.contains("hidden")){panel.classList.add("hidden");return}
const sel={start:ta.selectionStart,end:ta.selectionEnd}
panel.classList.remove("hidden")
const search=panel.querySelector("#cmdsElementsSearch")
const list=panel.querySelector("#cmdsElementsList")
search.value=""
list.innerHTML='<div class="cmds-elements-empty">Loading...</div>'
function insert(r){
const res=cmdsInsertToken(ta.value,sel.start,sel.end,r.token||r.key)
ta.value=res.text
panel.classList.add("hidden")
ta.focus()
ta.selectionStart=ta.selectionEnd=res.pos
markDirty()
}
getRows().then((rows)=>{
function render(){
const q=search.value.trim().replace(/^\{+|\}+$/g,"").toLowerCase()
const shown=(rows||[]).filter((r)=>!q||(r.key+" "+(r.source||"")).toLowerCase().includes(q))
list.innerHTML=shown.length?"":'<div class="cmds-elements-empty">No elements found</div>'
shown.forEach((r)=>{
const b=document.createElement("button")
b.type="button"
b.className="cmds-elements-item"
b.innerHTML=`<span class="cmds-elements-token">${cmdsEscapeHtml(r.token||"{"+r.key+"}")}</span><span class="cmds-elements-meta">${cmdsEscapeHtml("used "+(r.usage||0)+" | "+(r.source||""))}</span>`
b.title="Usage: "+(r.usage||0)+" | Priority: "+(r.priority||0)+" | Source: "+(r.source||"")
b.addEventListener("click",()=>insert(r))
list.appendChild(b)
})
}
search.oninput=render
search.onkeydown=(e)=>{if(e.key==="Enter"){e.preventDefault();const first=list.querySelector(".cmds-elements-item");if(first)first.click()}}
render()
search.focus()
})
}
function cmdsOpenForm(row){
const isEdit=!!row
const isLinked=isEdit&&row.src==="Commands"
const pop=document.createElement("div")
pop.id="cmdsFormPopover"
pop.className="cmds-popover glass-panel"
const typeOptions=COMMAND_TYPE_OPTIONS.map((t)=>`<option value="${cmdsEscapeHtml(t)}">${cmdsEscapeHtml(t)}</option>`).join("")
const noiseOptions=NOISE_LEVEL_OPTIONS.map((t)=>`<option value="${t}">${t.charAt(0).toUpperCase()+t.slice(1)}</option>`).join("")
pop.innerHTML=`<div class="cmds-popover-title">${isEdit?"Edit Command":"New Command"}</div><div class="cmds-popover-warning hidden" id="cmdsFormWarning"></div><div class="cmds-popover-field"><label>Command Note Title</label><input type="text" id="cmdsFieldTitle" list="cmdsNoteHistory"></div><div class="cmds-popover-field"><label>Command Type</label><select id="cmdsFieldType">${typeOptions}</select></div><div class="cmds-popover-field hidden" id="cmdsFieldTypeOtherWrap"><label>Custom Type</label><input type="text" id="cmdsFieldTypeOther"></div><div class="cmds-popover-field"><label>OPSEC / Noise Level</label><select id="cmdsFieldNoise">${noiseOptions}</select></div><div class="cmds-popover-field"><label>Category</label><input type="text" id="cmdsFieldCategory" list="cmdsCategoryHistory"></div><div class="cmds-popover-field"><label>Sub Category</label><input type="text" id="cmdsFieldSub" list="cmdsSubHistory"></div><div class="cmds-popover-field"><label>Description</label><input type="text" id="cmdsFieldDesc"></div><div class="cmds-popover-field"><label>Tags (comma separated)</label><input type="text" id="cmdsFieldTags" autocomplete="off"></div><div class="cmds-popover-field cmds-command-field"><div class="cmds-field-head"><label>Command</label><button type="button" class="cmds-elements-btn" id="cmdsElementsBtn" title="Insert an existing target element">{ } Elements</button></div><textarea id="cmdsFieldCommand" placeholder="Type { to insert a target element"></textarea><div class="cmds-elements-panel hidden" id="cmdsElementsPanel"><input type="text" id="cmdsElementsSearch" placeholder="Search elements..." autocomplete="off"><div class="cmds-elements-list" id="cmdsElementsList"></div></div></div><div class="cmds-popover-error hidden" id="cmdsFormError"></div><div class="cmds-popover-actions"><button type="button" id="cmdsFormCancel">Cancel</button><button type="button" class="cmds-popover-confirm" id="cmdsFormSave">${isEdit?"Save":"Create"}</button></div>`
const typeSelect=pop.querySelector("#cmdsFieldType")
const typeOtherWrap=pop.querySelector("#cmdsFieldTypeOtherWrap")
const typeOtherInput=pop.querySelector("#cmdsFieldTypeOther")
const ta=pop.querySelector("#cmdsFieldCommand")
const elementsPanel=pop.querySelector("#cmdsElementsPanel")
let savedSig="",saving=false,elementRows=null
function getRows(){
if(!elementRows)elementRows=bridgeCall("commands.target_elements",["",0]).catch(()=>{elementRows=null;return []})
return elementRows
}
function readForm(){
const commandType=typeSelect.value==="Other"?(typeOtherInput.value.trim()||"Other"):typeSelect.value
return {cmd_note_title:pop.querySelector("#cmdsFieldTitle").value.trim(),category:pop.querySelector("#cmdsFieldCategory").value.trim(),sub_category:pop.querySelector("#cmdsFieldSub").value.trim(),description:pop.querySelector("#cmdsFieldDesc").value.trim(),tags:pop.querySelector("#cmdsFieldTags").value.trim(),command:ta.value,command_type:commandType,noise_level:pop.querySelector("#cmdsFieldNoise").value}
}
const isDirty=()=>cmdsFormSig(readForm())!==savedSig
function save(){
if(saving)return Promise.resolve(false)
const data=readForm()
const errEl=pop.querySelector("#cmdsFormError")
errEl.classList.add("hidden")
let action
if(!isEdit)action=bridgeCall("commands.create",[data.cmd_note_title,data.category,data.sub_category,data.command,data.tags,data.description,data.command_type,data.noise_level])
else if(isLinked)action=bridgeCall("commands.update_linked",[row,data])
else action=bridgeCall("commands.update",[row.id,data.cmd_note_title,data.category,data.sub_category,data.command,data.tags,data.description,data.command_type,data.noise_level])
saving=true
return action.then(()=>{saving=false;cmdsSuggestHide();cmdsClosePopover();cmdsRefresh();return true}).catch((err)=>{
saving=false
errEl.textContent=err&&err.message?err.message:"Save failed"
errEl.classList.remove("hidden")
return false
})
}
function beforeClose(){
cmdsSuggestHide()
if(!isDirty())return true
return appConfirm("You have unsaved changes to this command.",{okLabel:"Save",extraLabel:"Discard",cancelLabel:"Keep Editing"}).then((r)=>{
if(r==="extra")return true
if(r===true)return save().then(()=>false)
return false
})
}
function onEscape(){
if(cmdsSuggestState.items.length){cmdsSuggestHide();return false}
if(!elementsPanel.classList.contains("hidden")){elementsPanel.classList.add("hidden");ta.focus();return false}
return true
}
openModal(pop,{closeOnBackdrop:false,onBeforeClose:beforeClose,onEscape})
function syncTypeOtherVisibility(){
typeOtherWrap.classList.toggle("hidden",typeSelect.value!=="Other")
}
typeSelect.addEventListener("change",syncTypeOtherVisibility)
if(isEdit){
pop.querySelector("#cmdsFieldTitle").value=row.cmd_note_title||row.title||""
const existingType=row.command_type||"other"
if(COMMAND_TYPE_OPTIONS.some((t)=>t.toLowerCase()===existingType.toLowerCase())){
typeSelect.value=COMMAND_TYPE_OPTIONS.find((t)=>t.toLowerCase()===existingType.toLowerCase())
}else{
typeSelect.value="Other"
typeOtherInput.value=row.command_type||""
}
pop.querySelector("#cmdsFieldNoise").value=NOISE_LEVEL_OPTIONS.includes(row.noise_level)?row.noise_level:"normal"
pop.querySelector("#cmdsFieldCategory").value=row.category||""
pop.querySelector("#cmdsFieldSub").value=row.sub||""
pop.querySelector("#cmdsFieldDesc").value=row.description||""
pop.querySelector("#cmdsFieldTags").value=row.tags||""
ta.value=row.command||""
}else{
const h=cmdsState.history||{}
pop.querySelector("#cmdsFieldTitle").value=h.last_note||""
pop.querySelector("#cmdsFieldCategory").value=h.last_category||""
pop.querySelector("#cmdsFieldSub").value=h.last_subcategory||""
pop.querySelector("#cmdsFieldNoise").value="normal"
}
syncTypeOtherVisibility()
savedSig=cmdsFormSig(readForm())
if(isLinked){
bridgeCall("commands.linked_note_count",[row]).then((count)=>{
if(count>=1){
const w=pop.querySelector("#cmdsFormWarning")
w.textContent="This command is used in "+count+" note"+(count===1?"":"s")+". If you update it here, it will be updated in all related notes."
w.classList.remove("hidden")
}
}).catch(()=>{})
}
cmdsWireCommandSuggest(ta,getRows,()=>{})
cmdsWireTagSuggest(pop.querySelector("#cmdsFieldTags"))
pop.querySelector("#cmdsElementsBtn").addEventListener("click",()=>cmdsOpenElementsPanel(pop,ta,getRows,()=>{}))
pop.querySelector("#cmdsFormCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#cmdsFormSave").addEventListener("click",save)
const titleEl=pop.querySelector("#cmdsFieldTitle")
;(isEdit||titleEl.value?ta:titleEl).focus()
}
function cmdsPopulateHistoryLists(){
const h=cmdsState.history
document.getElementById("cmdsNoteHistory").innerHTML=(h.notes||[]).map((n)=>`<option value="${cmdsEscapeHtml(n)}">`).join("")
document.getElementById("cmdsCategoryHistory").innerHTML=(h.categories||[]).map((n)=>`<option value="${cmdsEscapeHtml(n)}">`).join("")
document.getElementById("cmdsSubHistory").innerHTML=(h.subcategories||[]).map((n)=>`<option value="${cmdsEscapeHtml(n)}">`).join("")
}
function cmdsRefresh(){
const started=++cmdsRefreshStarted
let stamp=""
const stamped=bridgeCall("commands.stamp").then((found)=>{stamp=found||""})
cmdsReadFavorites().then(()=>cmdsRenderTable()).catch(()=>{})
bridgeCall("commands.history").then((history)=>{cmdsState.history=history;cmdsPopulateHistoryLists()}).catch(()=>{})
bridgeCall("search.live_target").then((result)=>{if(cmdsApplyLive(result))cmdsRenderTable()}).catch(()=>{})
return cmdsSettled(stamped,CMDS_STAMP_WAIT_MS).then(()=>bridgeCall("commands.list",[archSyncToggle("commands")])).then((rows)=>{
if(started<cmdsRefreshApplied)return
cmdsRefreshApplied=started
cmdsState.stamp=stamp
cmdsState.rows=rows
cmdsRenderCategoryFilter()
cmdsRenderTable()
})
}
function cmdsPageActive(){
const p=document.querySelector('.page[data-page="commands"]')
return !!(p&&p.classList.contains("active"))&&!document.hidden
}
function cmdsPollStamp(){
if(!cmdsPageActive())return
if(cmdsState.fillLive)cmdsRefreshLive()
if(!cmdsState.stamp)return
bridgeCall("commands.stamp").then((st)=>{if(st&&st!==cmdsState.stamp)cmdsRefresh()}).catch(()=>{})
}
function cmdsWireTableHeader(){
document.querySelectorAll(".cmds-table th[data-sort]").forEach((th)=>{
th.addEventListener("click",()=>{
const key=th.dataset.sort
if(cmdsState.sortKey===key)cmdsState.sortDir*=-1
else{cmdsState.sortKey=key;cmdsState.sortDir=1}
cmdsState.sortMode=""
cmdsState.page=0
cmdsRenderTable()
})
})
}
function initCommands(){
return fetch("../pages/commands.html").then((r)=>r.text()).then((html)=>{
document.querySelector('.page[data-page="commands"]').innerHTML=html
document.getElementById("cmdsSearchInput").addEventListener("input",(e)=>{cmdsState.search=e.target.value;cmdsState.page=0;cmdsRenderTable()})
document.getElementById("cmdsCategoryFilter").addEventListener("change",(e)=>{cmdsState.categoryFilter=e.target.value;cmdsState.page=0;cmdsRenderTable()})
document.getElementById("cmdsLinkFilter").addEventListener("change",(e)=>{cmdsState.linkFilter=e.target.value;cmdsState.page=0;cmdsRenderTable()})
document.getElementById("cmdsSortMode").addEventListener("change",(e)=>{cmdsState.sortMode=e.target.value;cmdsState.sortKey="";cmdsShowPage(0)})
document.getElementById("cmdsFillBtn").addEventListener("click",()=>cmdsSetFillLive(!cmdsState.fillLive))
document.getElementById("cmdsFavBtn").addEventListener("click",cmdsToggleFavoritesOnly)
cmdsReadSetting("fill_live",(on)=>{cmdsState.fillLive=on!==false})
cmdsPager=LoyaPager.create(document.getElementById("cmdsPager"),{size:cmdsState.pageSize,onPage:cmdsShowPage,onSize:cmdsSetPageSize})
// Saved through the bridge: WebKitGTK runs in private mode, where localStorage does not exist.
cmdsReadSetting("page_size",(saved)=>{const size=parseInt(saved,10);if(LoyaPager.DEFAULT_SIZES.includes(size))cmdsState.pageSize=size})
document.addEventListener("loya:page-shown",(e)=>{if(e.detail&&e.detail.page==="commands"&&!e.detail.first)cmdsRefresh().catch((err)=>console.error("commands refresh failed",err))})
document.addEventListener("loya:live-target-changed",()=>{if(cmdsPageActive())cmdsRefreshLive()})
document.addEventListener("loya:ai-data-changed",(e)=>{if(e.detail&&e.detail.kind==="quickrun"&&cmdsPageActive())cmdsRefresh().catch((err)=>console.error("commands refresh failed",err))})
// A key rename or merge in Targets rewrites {KEY}s inside saved commands, so reload the table.
document.addEventListener("loya:target-keys-changed",()=>{cmdsRefresh().catch((err)=>console.error("commands refresh failed",err))})
if(cmdsState.pollTimer)clearInterval(cmdsState.pollTimer)
cmdsState.pollTimer=setInterval(cmdsPollStamp,2500)
document.getElementById("cmdsNewBtn").addEventListener("click",()=>cmdsOpenForm(null))
archWireToggle(document.getElementById("cmdsArchToggle"),"commands",()=>{cmdsState.page=0;cmdsRefresh()})
cmdsWireTableHeader()
return cmdsRefresh()
}).catch((err)=>console.error("commands init failed",err))
}
