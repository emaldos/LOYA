let tgtLootState={items:[],filters:{query:"",kind:"",target:"*",verifiedOnly:false},revealed:new Map(),selected:new Set(),loaded:false}
// ---- Loot pure helpers ----
const TGT_LOOT_KINDS=[["password","Password"],["hash","Hash"],["token","Token"],["key","Key"],["username","Username"],["other","Other"]]
const TGT_LOOT_MASK="••••••••"
function tgtLootEsc(s){return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function tgtLootKindLabel(kind){const hit=TGT_LOOT_KINDS.find((k)=>k[0]===kind);return hit?hit[1]:String(kind||"")}
function tgtLootFilter(items,filters){
filters=filters||{}
const q=String(filters.query||"").trim().toLowerCase()
return (items||[]).filter((it)=>{
if(filters.kind&&it.kind!==filters.kind)return false
if(filters.target!==undefined&&filters.target!=="*"&&String(it.target_id||"")!==String(filters.target))return false
if(filters.verifiedOnly&&!it.verified)return false
if(filters.tagRefs&&!filters.tagRefs.has(String(it.id)))return false
if(!q)return true
return [it.username,it.hash_type,it.source,it.note,it.target_name,tgtLootKindLabel(it.kind)].join(" ").toLowerCase().includes(q)
})
}
function tgtLootSecretText(item,revealed){
if(!item||!item.has_secret)return ""
if(revealed&&revealed.has(item.id))return revealed.get(item.id)
return TGT_LOOT_MASK
}
function tgtLootHashLabel(item){
if(!item||item.kind!=="hash"||!item.hash_type)return ""
return item.hash_type+(item.hashcat_mode!==null&&item.hashcat_mode!==undefined?" (hashcat "+item.hashcat_mode+")":"")
}
function tgtLootRowHtml(item,revealed,selected){
const shown=revealed&&revealed.has(item.id)
const secret=item.has_secret?`<div class="tgt-loot-secret${shown?" is-shown":""}"><code>${tgtLootEsc(tgtLootSecretText(item,revealed))}</code><button type="button" class="tgt-vbtn" data-loot-act="reveal" title="${shown?"Hide":"Show"} secret" aria-label="${shown?"Hide":"Show"} secret"><i class="icon ${shown?"icon-shrink":"icon-expand"}"></i></button><button type="button" class="tgt-vbtn" data-loot-act="copy" title="Copy secret" aria-label="Copy secret"><i class="icon icon-copy"></i></button></div>`:'<span class="tgt-loot-none">-</span>'
const hash=tgtLootHashLabel(item)
return `<tr class="tgt-row tgt-loot-row" data-loot-id="${tgtLootEsc(item.id)}" data-row-id="${tgtLootEsc(item.id)}"><td><input type="checkbox" class="tgt-loot-pick" aria-label="Select"${selected&&selected.has(item.id)?" checked":""}></td><td>${item.target_id?tgtLootEsc(item.target_name||"(deleted profile)"):'<span class="tgt-loot-none">Workspace</span>'}</td><td><span class="tgt-loot-kind tgt-loot-kind-${tgtLootEsc(item.kind)}">${tgtLootEsc(tgtLootKindLabel(item.kind))}</span></td><td class="tgt-loot-user">${tgtLootEsc(item.username)||'<span class="tgt-loot-none">-</span>'}<div class="tgt-loot-tags" data-loot-tags="${tgtLootEsc(item.id)}"></div></td><td>${secret}${hash?`<div class="tgt-loot-hash">${tgtLootEsc(hash)}</div>`:""}</td><td class="tgt-loot-source">${tgtLootEsc(item.source)}${item.note?`<div class="tgt-loot-note">${tgtLootEsc(item.note)}</div>`:""}</td><td><button type="button" class="tgt-loot-verified${item.verified?" on":""}" data-loot-act="verify" aria-pressed="${item.verified?"true":"false"}" title="${item.verified?"Verified - click to unmark":"Mark as verified"}">${item.verified?"Verified":"Not verified"}</button></td><td class="tgt-col-actions"><div class="tgt-row-actions"><button type="button" class="tgt-icon-btn" data-loot-act="checks" title="Where it was tried (hosts and results)" aria-label="Checks of this credential"><i class="icon icon-table"></i></button><button type="button" class="tgt-icon-btn" data-loot-act="edit" title="Edit"><i class="icon icon-edit"></i></button><button type="button" class="tgt-icon-btn danger" data-loot-act="delete" title="Delete (Shift+click skips the confirm)"><i class="icon icon-trash"></i></button></div></td></tr>`
}
function tgtLootFormPayload(values){
values=values||{}
const out={target_id:String(values.target_id||""),kind:String(values.kind||""),username:String(values.username||"").trim(),secret:String(values.secret||"").trim(),source:String(values.source||"").trim(),note:String(values.note||"").trim(),verified:!!values.verified}
const mode=String(values.hashcat_mode===undefined||values.hashcat_mode===null?"":values.hashcat_mode).trim()
if(out.kind==="hash"){out.hash_type=String(values.hash_type||"").trim();out.hashcat_mode=mode===""?null:mode}
return out
}
function tgtLootFormError(payload){
if(!payload.username&&!payload.secret)return "Enter a username or a secret."
if(payload.kind==="hash"&&payload.hashcat_mode!==null&&payload.hashcat_mode!==undefined&&!/^\d{1,6}$/.test(String(payload.hashcat_mode)))return "The hashcat mode is a whole number."
return ""
}
function tgtLootCountLabel(shown,total){return total?(shown===total?total+" item"+(total===1?"":"s"):shown+" of "+total):""}
// ---- end loot pure helpers ----
function tgtLootTargets(){return (typeof tgtState!=="undefined"&&tgtState.targets)||[]}
function tgtLootTargetOptions(selected,withAll){
const opts=(withAll?['<option value="*">All profiles</option>']:[]).concat([`<option value=""${selected===""?" selected":""}>${withAll?"Not tied to a profile":"No profile (whole workspace)"}</option>`])
tgtLootTargets().slice().sort((a,b)=>String(a.name).localeCompare(String(b.name))).forEach((t)=>opts.push(`<option value="${tgtLootEsc(t.id)}"${selected===t.id?" selected":""}>${tgtLootEsc(t.name)}</option>`))
return opts.join("")
}
function tgtLootRefresh(){
return bridgeCall("loot.list",[{}]).then((items)=>{
tgtLootState.items=items||[]
tgtLootState.loaded=true
const ids=new Set(tgtLootState.items.map((i)=>i.id))
tgtLootState.selected.forEach((id)=>{if(!ids.has(id))tgtLootState.selected.delete(id)})
tgtLootSyncTargetFilter()
tgtLootRender()
if(typeof tgtDataRenderNav==="function")tgtDataRenderNav()
}).catch((err)=>showToast(tgtErr(err,"Could not load the loot"),"error"))
}
function tgtLootSyncTargetFilter(){
const sel=document.getElementById("lootTargetFilter")
if(!sel)return
const keep=tgtLootState.filters.target
sel.innerHTML=tgtLootTargetOptions(keep,true)
sel.value=keep
if(sel.value!==keep){sel.value="*";tgtLootState.filters.target="*"}
}
function tgtLootRender(){
const tbody=document.getElementById("lootTableBody")
if(!tbody)return
const list=tgtLootFilter(tgtLootState.items,tgtLootState.filters)
const empty=document.getElementById("lootEmptyMsg")
const total=tgtLootState.items.length
tbody.innerHTML=tgtPageRows("loot",list,tgtLootCountLabel(list.length,total)).map((it)=>tgtLootRowHtml(it,tgtLootState.revealed,tgtLootState.selected)).join("")
empty.classList.toggle("hidden",list.length>0)
tbody.closest("table").classList.toggle("hidden",list.length===0)
if(!list.length)empty.innerHTML=total?tgtEmptyHtml("icon-search","No loot matches these filters","Clear the search or pick another kind or profile.","",""):tgtEmptyHtml("icon-key","No loot in this workspace yet","Usernames, passwords, hashes, tokens and keys you collect show up here, one place for every profile.","Add Loot","add")
const report=document.getElementById("lootReportBtn")
if(report){report.disabled=!tgtLootState.selected.size;report.querySelector("span").textContent=tgtLootState.selected.size?`Add ${tgtLootState.selected.size} to report`:"Add to report"}
tgtLootRenderTags(tbody)
}
function tgtLootTagsReady(){return typeof LoyaTags!=="undefined"&&LoyaTags&&typeof bridgeCall==="function"}
function tgtLootTagRefs(result){
const refs=new Set()
const add=(entry)=>{if(entry&&typeof entry==="object"){if(entry.kind===undefined||entry.kind==="loot")refs.add(String(entry.ref!==undefined?entry.ref:entry.id))}else if(entry!==undefined&&entry!==null)refs.add(String(entry))}
if(Array.isArray(result))result.forEach(add)
else if(result&&typeof result==="object"){
if(Array.isArray(result.items))result.items.forEach(add)
else if(Array.isArray(result.loot))result.loot.forEach(add)
else if(result.groups&&Array.isArray(result.groups.loot))result.groups.loot.forEach(add)
}
return refs
}
function tgtLootRenderTags(tbody){
if(!tgtLootTagsReady()||!tbody)return
const boxes=Array.from(tbody.querySelectorAll("[data-loot-tags]"))
if(!boxes.length)return
const refs=boxes.map((box)=>box.dataset.lootTags)
bridgeCall("tags.of",["loot",refs]).then((map)=>{
boxes.forEach((box)=>{
try{
const chips=LoyaTags.chips("loot",box.dataset.lootTags,(map&&map[box.dataset.lootTags])||[])
if(typeof chips==="string")box.innerHTML=chips
else if(chips&&typeof chips==="object"&&chips.nodeType)box.replaceChildren(chips)
}catch(_){}
})
}).catch(()=>{})
}
function tgtLootMountTagFilter(toolbar){
if(!tgtLootTagsReady()||typeof LoyaTags.filterBar!=="function"||!toolbar||toolbar.querySelector(".tgt-loot-tagbar"))return
const bar=document.createElement("div")
bar.className="tgt-loot-tagbar"
const actions=toolbar.querySelector(".tgt-actions")
toolbar.insertBefore(bar,actions)
try{
LoyaTags.filterBar(bar,"loot",(selection)=>{
const tags=Array.isArray(selection)?selection:(selection&&selection.tags)||[]
const match=(selection&&selection.match)||"any"
if(!tags.length){tgtLootState.filters.tagRefs=null;tgtLootFiltersChanged();return}
bridgeCall("tags.items",[tags,["loot"],match]).then((result)=>{tgtLootState.filters.tagRefs=tgtLootTagRefs(result);tgtLootFiltersChanged()}).catch((err)=>showToast(tgtErr(err,"Could not filter by tag"),"error"))
})
}catch(_){bar.remove()}
}
function tgtLootMountReuseButton(toolbar){
if(!toolbar||toolbar.querySelector("[data-loot-reuse]")||typeof tgtDataShow!=="function")return
const button=document.createElement("button")
button.type="button"
button.className="tgt-merge-btn"
button.dataset.lootReuse="1"
button.title="Which credential works on which host"
button.innerHTML='<i class="icon icon-table"></i><span>Reuse matrix</span>'
button.addEventListener("click",()=>tgtDataShow("reuse"))
const actions=toolbar.querySelector(".tgt-actions")
if(actions)actions.insertBefore(button,actions.firstChild)
}
function tgtLootFiltersChanged(){tgtGoToTablePage("loot",0)}
function tgtLootShowItem(id){return tgtShowInTable("loot",tgtLootFilter(tgtLootState.items,tgtLootState.filters),(it)=>it.id===id,id)}
function tgtLootItem(id){return tgtLootState.items.find((i)=>String(i.id)===String(id))}
function tgtLootReveal(item){
if(tgtLootState.revealed.has(item.id))return Promise.resolve(tgtLootState.revealed.get(item.id))
return bridgeCall("loot.reveal",[item.id]).then((secret)=>{tgtLootState.revealed.set(item.id,secret);return secret})
}
function tgtLootOnTableClick(e){
const tr=e.target.closest(".tgt-loot-row")
if(!tr)return
const item=tgtLootItem(tr.dataset.lootId)
if(!item)return
if(e.target.classList.contains("tgt-loot-pick")){
if(e.target.checked)tgtLootState.selected.add(item.id)
else tgtLootState.selected.delete(item.id)
tgtLootRender()
return
}
const btn=e.target.closest("[data-loot-act]")
if(!btn)return
const act=btn.dataset.lootAct
if(act==="reveal"){
if(tgtLootState.revealed.has(item.id)){tgtLootState.revealed.delete(item.id);tgtLootRender();return}
tgtLootState.revealed.clear()
tgtLootReveal(item).then(()=>tgtLootRender()).catch((err)=>showToast(tgtErr(err,"Could not show the secret"),"error"))
}else if(act==="copy"){
(tgtLootState.revealed.has(item.id)?Promise.resolve(tgtLootState.revealed.get(item.id)):bridgeCall("loot.reveal",[item.id])).then((secret)=>navigator.clipboard.writeText(secret)).then(()=>showToast("Secret copied")).catch((err)=>showToast(tgtErr(err,"Copy failed"),"error"))
}else if(act==="verify"){
bridgeCall("loot.set_verified",[item.id,!item.verified]).then(()=>tgtLootRefresh()).catch((err)=>showToast(tgtErr(err,"Update failed"),"error"))
}else if(act==="checks"){
if(typeof lmOpenChecksDialog==="function")lmOpenChecksDialog(item)
}else if(act==="edit")tgtLootOpenForm(item,null)
else if(act==="delete"){
const ask=e.shiftKey?Promise.resolve(true):appConfirm("Delete this loot entry? It moves to the Recycle Bin.",{okLabel:"Delete",danger:true})
ask.then((yes)=>{if(!yes)return;bridgeCall("loot.delete",[item.id]).then(()=>{tgtLootState.revealed.delete(item.id);tgtLootState.selected.delete(item.id);return tgtLootRefresh()}).catch((err)=>showToast(tgtErr(err,"Delete failed"),"error"))})
}
}
function tgtLootOpenForm(item,targetId,onSaved){
const isEdit=!!item
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover tgt-loot-form glass-panel"
pop.setAttribute("role","dialog")
pop.setAttribute("aria-labelledby","tgtLootFormTitle")
const target=isEdit?String(item.target_id||""):String(targetId||"")
const kind=isEdit?item.kind:""
const kinds=['<option value="">Guess from the secret</option>'].concat(TGT_LOOT_KINDS.map(([v,l])=>`<option value="${v}"${kind===v?" selected":""}>${l}</option>`)).join("")
pop.innerHTML=`<div class="tgt-popover-title" id="tgtLootFormTitle">${isEdit?"Edit loot":"Add loot"}</div><div class="tgt-loot-grid"><div class="tgt-popover-field"><label for="lootFTarget">Profile</label><select id="lootFTarget">${tgtLootTargetOptions(target,false)}</select></div><div class="tgt-popover-field"><label for="lootFKind">Kind</label><select id="lootFKind">${kinds}</select></div><div class="tgt-popover-field"><label for="lootFUser">Username</label><input type="text" id="lootFUser" autocomplete="off" spellcheck="false"></div><div class="tgt-popover-field"><label for="lootFSecret">Secret (password, hash, token or key)</label><div class="tgt-vinput"><input type="password" id="lootFSecret" autocomplete="new-password" spellcheck="false" placeholder="${isEdit&&item.has_secret?"Unchanged":""}"><button type="button" class="tgt-vbtn" id="lootFReveal" tabindex="-1" title="Show" aria-label="Show secret">${typeof TGT_EYE_SVG!=="undefined"?TGT_EYE_SVG:""}</button></div></div><div class="tgt-popover-field tgt-loot-hashrow"><label for="lootFHashType">Hash type</label><input type="text" id="lootFHashType" autocomplete="off" spellcheck="false" placeholder="Identified when saved"><div class="tgt-loot-guess" id="lootFGuess" aria-live="polite"></div></div><div class="tgt-popover-field tgt-loot-hashrow"><label for="lootFMode">Hashcat mode</label><input type="text" id="lootFMode" inputmode="numeric" autocomplete="off"></div><div class="tgt-popover-field"><label for="lootFSource">Source</label><input type="text" id="lootFSource" autocomplete="off" spellcheck="false" placeholder="secretsdump, hydra, config file..."></div><div class="tgt-popover-field"><label for="lootFNote">Note</label><input type="text" id="lootFNote" autocomplete="off" spellcheck="false"></div></div><label class="tgt-check"><input type="checkbox" id="lootFVerified"><span>Verified (it works)</span></label><div class="tgt-popover-error hidden" id="lootFError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="lootFCancel">Cancel</button><button type="button" class="tgt-popover-confirm" id="lootFSave">${isEdit?"Save":"Add"}</button></div>`
openModal(pop)
const $=(id)=>pop.querySelector(id)
if(isEdit&&tgtLootTagsReady()&&typeof LoyaTags.editor==="function"){
const tags=document.createElement("div")
tags.className="tgt-popover-field tgt-loot-tag-editor"
tags.innerHTML='<label>Tags</label><div class="tgt-loot-tag-host"></div>'
pop.insertBefore(tags,$("#lootFError"))
try{LoyaTags.editor(tags.querySelector(".tgt-loot-tag-host"),"loot",String(item.id),()=>tgtLootRender())}catch(_){tags.remove()}
}
if(isEdit){$("#lootFUser").value=item.username||"";$("#lootFHashType").value=item.hash_type||"";$("#lootFMode").value=item.hashcat_mode===null||item.hashcat_mode===undefined?"":String(item.hashcat_mode);$("#lootFSource").value=item.source||"";$("#lootFNote").value=item.note||"";$("#lootFVerified").checked=!!item.verified}
const syncKind=()=>pop.querySelectorAll(".tgt-loot-hashrow").forEach((el)=>el.classList.toggle("hidden",$("#lootFKind").value!=="hash"&&$("#lootFKind").value!==""))
$("#lootFKind").addEventListener("change",syncKind)
syncKind()
let timer=null
$("#lootFSecret").addEventListener("input",()=>{
clearTimeout(timer)
const text=$("#lootFSecret").value
timer=setTimeout(()=>{
if(!text.trim()){$("#lootFGuess").textContent="";return}
bridgeCall("loot.identify",[text,$("#lootFSource").value]).then((found)=>{
$("#lootFGuess").textContent=found&&found.length?"Looks like: "+found.slice(0,3).map((c)=>c.name+(c.hashcat_mode!==null?" ("+c.hashcat_mode+")":"")).join(", "):"No known hash format"
}).catch(()=>{})
},250)
})
$("#lootFReveal").addEventListener("click",()=>{const input=$("#lootFSecret");input.type=input.type==="password"?"text":"password"})
$("#lootFCancel").addEventListener("click",()=>closeModal())
$("#lootFSave").addEventListener("click",()=>{
const payload=tgtLootFormPayload({target_id:$("#lootFTarget").value,kind:$("#lootFKind").value,username:$("#lootFUser").value,secret:$("#lootFSecret").value,hash_type:$("#lootFHashType").value,hashcat_mode:$("#lootFMode").value,source:$("#lootFSource").value,note:$("#lootFNote").value,verified:$("#lootFVerified").checked})
const editKeepsSecret=isEdit&&!payload.secret&&item.has_secret
if(editKeepsSecret)delete payload.secret
if(isEdit&&!payload.kind)payload.kind=item.kind
const msg=editKeepsSecret?(payload.username||item.has_secret?"":"Enter a username or a secret."):tgtLootFormError(payload)
const err=$("#lootFError")
if(msg){err.textContent=msg;err.classList.remove("hidden");return}
if(payload.kind==="hash"&&!payload.hash_type){delete payload.hash_type;if(payload.hashcat_mode===null)delete payload.hashcat_mode}
const call=isEdit?bridgeCall("loot.update",[item.id,payload]):bridgeCall("loot.add",[payload])
call.then((res)=>{
closeModal(true)
tgtLootState.revealed.delete(isEdit?item.id:-1)
showToast(isEdit?"Loot saved":(res&&res.duplicate?"Already in the loot list":"Loot added"),undefined,{kind:"loot",id:isEdit?item.id:res&&res.item&&res.item.id})
if(onSaved)onSaved()
const saved=isEdit?item.id:res&&res.item&&res.item.id
return tgtLootRefresh().then(()=>tgtLootShowItem(saved))
}).catch((e)=>{err.textContent=tgtErr(e,"Save failed");err.classList.remove("hidden")})
})
$("#lootFUser").focus()
}
function tgtLootOpenExport(){
const list=tgtLootFilter(tgtLootState.items,tgtLootState.filters)
if(!list.length){showToast("No loot to export","error");return}
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover glass-panel"
pop.innerHTML=`<div class="tgt-popover-title">Export loot to CSV</div><div class="tgt-hint">${list.length} item${list.length===1?"":"s"} (the current filters). Cells that start like a spreadsheet formula are written as text.</div><label class="tgt-check"><input type="checkbox" id="lootExpSecrets"><span>Include the secrets (the file is not encrypted)</span></label><div class="tgt-popover-field hidden" id="lootExpPinWrap"><label for="lootExpPin">Password (encryption at rest is on)</label><input type="password" id="lootExpPin" autocomplete="off"></div><div class="tgt-popover-error hidden" id="lootExpError" role="alert"></div><div class="tgt-popover-actions"><button type="button" id="lootExpCancel">Cancel</button><button type="button" class="tgt-popover-confirm" id="lootExpGo">Export...</button></div>`
openModal(pop)
let encrypted=false
bridgeCall("security.status").then((st)=>{encrypted=!!(st&&st.enc_enabled)}).catch(()=>{})
const secrets=pop.querySelector("#lootExpSecrets")
secrets.addEventListener("change",()=>pop.querySelector("#lootExpPinWrap").classList.toggle("hidden",!(secrets.checked&&encrypted)))
pop.querySelector("#lootExpCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#lootExpGo").addEventListener("click",()=>{
const err=pop.querySelector("#lootExpError")
err.classList.add("hidden")
bridgeCall("loot.export_csv",[list.map((i)=>i.id),secrets.checked,secrets.checked?pop.querySelector("#lootExpPin").value:null]).then((res)=>{
if(!res)return
closeModal(true)
showToast(`Exported ${res.count} item${res.count===1?"":"s"}`)
}).catch((e)=>{err.textContent=tgtErr(e,"Export failed");err.classList.remove("hidden");if(secrets.checked)pop.querySelector("#lootExpPinWrap").classList.remove("hidden")})
})
}
function tgtLootOpenReportPicker(){
const ids=Array.from(tgtLootState.selected)
if(!ids.length)return
bridgeCall("reports.list").then((reports)=>{
if(!reports||!reports.length){showToast("Create a report first","error");return}
const pop=document.createElement("div")
pop.id="tgtPopover"
pop.className="tgt-popover glass-panel"
pop.innerHTML=`<div class="tgt-popover-title">Add ${ids.length} credential${ids.length===1?"":"s"} to a report</div><div class="tgt-popover-field"><label for="lootRptPick">Report</label><select id="lootRptPick">${reports.map((r)=>`<option value="${tgtLootEsc(r.id)}">${tgtLootEsc(r.title||"Untitled report")}</option>`).join("")}</select></div><div class="tgt-hint">A "Credentials" section with one credential callout per item is added. Report exports mask the secrets unless you turn that off.</div><div class="tgt-popover-actions"><button type="button" id="lootRptCancel">Cancel</button><button type="button" class="tgt-popover-confirm" id="lootRptGo">Add to report</button></div>`
openModal(pop)
pop.querySelector("#lootRptCancel").addEventListener("click",()=>closeModal())
pop.querySelector("#lootRptGo").addEventListener("click",()=>{
const rid=pop.querySelector("#lootRptPick").value
bridgeCall("loot.add_to_report",[rid,ids]).then((res)=>{
closeModal(true)
tgtLootState.selected.clear()
tgtLootRender()
showToast(`Added ${res.count} credential${res.count===1?"":"s"} to the report`)
}).catch((err)=>showToast(tgtErr(err,"Could not add to the report"),"error"))
})
}).catch((err)=>showToast(tgtErr(err,"Could not list the reports"),"error"))
}
function tgtLootFormSection(target){
const section=document.createElement("section")
section.className="tgt-form-sec tgt-loot-sec"
section.innerHTML=`<div class="tgt-form-sec-head"><div class="tgt-form-sec-title">Loot <span class="tgt-form-filled" data-loot-count></span></div><button type="button" class="tgt-link" data-loot-sec="add"><i class="icon icon-add"></i><span>Add loot</span></button><button type="button" class="tgt-link" data-loot-sec="open"><span>Open in Data, Loot</span></button></div><div class="tgt-loot-mini">Loading...</div>`
const load=()=>bridgeCall("loot.list",[{target_id:target.id}]).then((items)=>{
const box=section.querySelector(".tgt-loot-mini")
section.querySelector("[data-loot-count]").textContent=items.length?String(items.length):""
box.innerHTML=items.length?items.slice(0,12).map((it)=>`<div class="tgt-loot-mini-row"><span class="tgt-loot-kind tgt-loot-kind-${tgtLootEsc(it.kind)}">${tgtLootEsc(tgtLootKindLabel(it.kind))}</span><span class="tgt-loot-user">${tgtLootEsc(it.username||"-")}</span><code>${it.has_secret?TGT_LOOT_MASK:""}</code><span class="tgt-loot-hash">${tgtLootEsc(tgtLootHashLabel(it))}</span>${it.verified?'<span class="tgt-loot-verified on">Verified</span>':""}</div>`).join("")+(items.length>12?`<div class="tgt-loot-note">+${items.length-12} more in Data, Loot</div>`:""):'<div class="tgt-loot-note">No credentials saved for this profile yet.</div>'
}).catch(()=>{section.querySelector(".tgt-loot-mini").textContent="Could not load the loot."})
section.querySelector('[data-loot-sec="add"]').addEventListener("click",()=>{
Promise.resolve(typeof tgtFormConfirmDiscard==="function"?tgtFormConfirmDiscard(document.getElementById("tgtPopover")):true).then((ok)=>{if(ok!==false){closeModal(true);tgtLootOpenForm(null,target.id)}})
})
section.querySelector('[data-loot-sec="open"]').addEventListener("click",()=>{
Promise.resolve(typeof tgtFormConfirmDiscard==="function"?tgtFormConfirmDiscard(document.getElementById("tgtPopover")):true).then((ok)=>{if(ok===false)return;closeModal(true);tgtLootState.filters.target=target.id;tgtState.pages.loot=0;tgtSwitchTab("loot")})
})
load()
return section
}
function tgtLootInit(host){
const area=host||document.querySelector('[data-data-area="loot"]')
if(!area||area.dataset.wired)return
area.dataset.wired="1"
const kind=document.getElementById("lootKindFilter")
kind.innerHTML='<option value="">All kinds</option>'+TGT_LOOT_KINDS.map(([v,l])=>`<option value="${v}">${l}</option>`).join("")
kind.addEventListener("change",()=>{tgtLootState.filters.kind=kind.value;tgtLootFiltersChanged()})
document.getElementById("lootTargetFilter").addEventListener("change",(e)=>{tgtLootState.filters.target=e.target.value;tgtLootFiltersChanged()})
const search=document.getElementById("lootSearchInput")
search.addEventListener("input",()=>{tgtLootState.filters.query=search.value;tgtSyncSearchClear("lootSearchInput");tgtLootFiltersChanged()})
document.querySelector('.tgt-search-clear[data-clear="lootSearchInput"]').addEventListener("click",()=>{search.value="";tgtLootState.filters.query="";tgtSyncSearchClear("lootSearchInput");tgtLootFiltersChanged();search.focus()})
document.getElementById("lootVerifiedFilter").addEventListener("click",()=>{tgtLootState.filters.verifiedOnly=!tgtLootState.filters.verifiedOnly;tgtSetChip("lootVerifiedFilter",tgtLootState.filters.verifiedOnly);tgtLootFiltersChanged()})
document.getElementById("lootAddBtn").addEventListener("click",()=>tgtLootOpenForm(null,tgtLootState.filters.target!=="*"?tgtLootState.filters.target:""))
document.getElementById("lootExportBtn").addEventListener("click",tgtLootOpenExport)
document.getElementById("lootReportBtn").addEventListener("click",tgtLootOpenReportPicker)
document.getElementById("lootTableBody").addEventListener("click",tgtLootOnTableClick)
document.getElementById("lootEmptyMsg").addEventListener("click",(e)=>{if(e.target.closest('[data-empty-act="add"]'))tgtLootOpenForm(null,"")})
const toolbar=area.querySelector("[data-loot-toolbar]")
tgtLootMountReuseButton(toolbar)
tgtLootMountTagFilter(toolbar)
}
function lootMount(host){tgtLootInit(host)}
function lootRefresh(){
tgtLootInit()
tgtLootSyncTargetFilter()
return tgtLootRefresh()
}
function lootCount(){return tgtLootState.loaded?tgtLootState.items.length:null}
function tgtLootShown(){return lootRefresh()}
