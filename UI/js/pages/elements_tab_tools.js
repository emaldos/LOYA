function elementsTabMenu(){return document.querySelector(".pf-el-menu")}
function elementsTabCloseToolsMenu(){
const menu=elementsTabMenu()
if(menu)menu.remove()
document.removeEventListener("mousedown",elementsTabMenuOutside,true)
document.removeEventListener("keydown",elementsTabMenuKeydown,true)
window.removeEventListener("resize",elementsTabCloseToolsMenu)
const button=elementsTabState.toolbar&&elementsTabState.toolbar.querySelector('[data-act="tools"]')
if(button){button.classList.remove("open");button.setAttribute("aria-expanded","false")}
}
function elementsTabMenuOutside(event){
const menu=elementsTabMenu()
if(menu&&!menu.contains(event.target)&&!event.target.closest('.pf-el-toolbar [data-act="tools"]'))elementsTabCloseToolsMenu()
}
function elementsTabMenuKeydown(event){
const menu=elementsTabMenu()
if(!menu)return
if(event.key==="Escape"){
event.preventDefault()
event.stopPropagation()
elementsTabCloseToolsMenu()
const button=elementsTabState.toolbar&&elementsTabState.toolbar.querySelector('[data-act="tools"]')
if(button)button.focus()
return
}
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return
const items=Array.from(menu.querySelectorAll(".pf-el-menu-item,input"))
if(!items.length)return
event.preventDefault()
const index=items.indexOf(document.activeElement)
const next=event.key==="ArrowDown"?(index+1)%items.length:(index<=0?items.length-1:index-1)
items[next].focus()
}
function elementsTabPatternToggleHtml(id){
return `<label class="pf-el-setting" for="${id}"><input type="checkbox" id="${id}" data-role="pattern"${elementsTabState.keyPattern?" checked":""}><span><b>Accept spaces and symbols in element names</b><small>Off: letters, digits and _ only (recommended for commands).</small></span></label>`
}
function elementsTabBindPatternToggle(input){
if(!input)return
input.addEventListener("change",()=>{
const value=input.checked
bridgeCall("targets.set_key_pattern",[value]).then(()=>{elementsTabState.keyPattern=value}).catch((error)=>{input.checked=!value;showToast(elementsTabError(error,"Could not change the name setting"),"error")})
})
}
function elementsTabToggleToolsMenu(button){
if(elementsTabMenu()){elementsTabCloseToolsMenu();return}
const menu=document.createElement("div")
menu.className="pf-el-menu"
menu.setAttribute("role","menu")
menu.setAttribute("aria-label","Element tools")
menu.innerHTML=`<button type="button" class="pf-el-menu-item" role="menuitem" data-menu="audit"><i class="icon icon-search"></i><span><b>Audit elements...</b><small>Unused elements and undefined placeholders</small></span></button><button type="button" class="pf-el-menu-item" role="menuitem" data-menu="merge"><i class="icon icon-link"></i><span><b>Merge elements...</b><small>Fold several elements into one</small></span></button><div class="pf-el-menu-sep" role="separator"></div><button type="button" class="pf-el-menu-item" role="menuitem" data-menu="restore"><i class="icon icon-restore"></i><span><b>Restore targets from before 3.0.0...</b><small>Put back the targets and values saved before the upgrade</small></span></button><div class="pf-el-menu-sep" role="separator"></div>${elementsTabPatternToggleHtml(elementsTabUid("pfElPattern"))}`
document.body.appendChild(menu)
const rect=button.getBoundingClientRect()
const width=menu.offsetWidth||320
menu.style.left=Math.round(Math.max(8,Math.min(rect.right-width,window.innerWidth-width-8)))+"px"
menu.style.top=Math.round(rect.bottom+6)+"px"
button.classList.add("open")
button.setAttribute("aria-expanded","true")
menu.addEventListener("click",(event)=>{
const item=event.target.closest("[data-menu]")
if(!item)return
elementsTabCloseToolsMenu()
if(item.dataset.menu==="audit")elementsTabOpenAuditCard()
else if(item.dataset.menu==="merge")elementsTabOpenMergeCard()
else if(item.dataset.menu==="restore")elementsTabRestoreBackup()
})
elementsTabBindPatternToggle(menu.querySelector('[data-role="pattern"]'))
const first=menu.querySelector(".pf-el-menu-item")
if(first)first.focus()
setTimeout(()=>{document.addEventListener("mousedown",elementsTabMenuOutside,true);document.addEventListener("keydown",elementsTabMenuKeydown,true);window.addEventListener("resize",elementsTabCloseToolsMenu)},0)
}
function elementsTabNode(className,html){
const node=document.createElement("div")
node.className=className
node.innerHTML=html
return node
}
function elementsTabShowError(node,message){
const line=node.querySelector('[data-role="error"]')
if(!line)return
line.textContent=message||""
line.hidden=!message
}
function elementsTabOpenAddCard(){
elementsTabCloseToolsMenu()
const nameId=elementsTabUid("pfElAddName")
const priorityId=elementsTabUid("pfElAddPriority")
const next=elementsTabState.rows.reduce((highest,row)=>Math.max(highest,row.priority|0),-1)+1
const body=elementsTabNode("pf-el-form",`<div class="pf-el-field"><label class="pf-el-label" for="${nameId}">Element name</label><div class="pf-el-name-box"><span class="pf-el-brace">{</span><input type="text" class="pf-el-input pf-el-mono" id="${nameId}" data-role="name" placeholder="IPv4, URL, DC_IP..." autocomplete="off" spellcheck="false"><span class="pf-el-brace">}</span></div><p class="pf-el-note">Commands use it as <code data-role="preview">{Name}</code>. Braces are optional.</p></div><div class="pf-el-field"><label class="pf-el-label" for="${priorityId}">Priority</label><div class="pf-el-stepper pf-el-stepper-large"><button type="button" class="pf-el-step" data-step="-1" aria-label="Lower">&minus;</button><input type="text" inputmode="numeric" class="pf-el-priority" id="${priorityId}" data-role="priority" value="${next}"><button type="button" class="pf-el-step" data-step="1" aria-label="Higher">+</button></div><p class="pf-el-note">Lower numbers are listed first in forms and pickers.</p></div>${elementsTabPatternToggleHtml(elementsTabUid("pfElAddPattern"))}<p class="pf-el-error" data-role="error" role="alert" hidden></p>`)
const nameInput=body.querySelector('[data-role="name"]')
const priorityInput=body.querySelector('[data-role="priority"]')
nameInput.addEventListener("input",()=>{
const typedName=nameInput.value.trim()
if(typedName.length>2&&typedName.startsWith("{")&&typedName.endsWith("}")&&LoyaElementsCore.stripBraces(typedName)!==typedName)nameInput.value=LoyaElementsCore.stripBraces(typedName)
body.querySelector('[data-role="preview"]').textContent="{"+(LoyaElementsCore.stripBraces(nameInput.value)||"Name")+"}"
elementsTabShowError(body,"")
})
body.querySelectorAll(".pf-el-step").forEach((button)=>button.addEventListener("click",()=>{const current=parseInt(priorityInput.value,10)||0;priorityInput.value=String(Math.max(0,Math.min(65535,current+parseInt(button.dataset.step,10))))}))
elementsTabBindPatternToggle(body.querySelector('[data-role="pattern"]'))
const card=elementsTabCard({title:"Add Element",icon:"add",size:"sm",className:"pf-el-card",body,initialFocus:'[data-role="name"]',actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"setup",label:"Add and set up",kind:"ghost"},{id:"add",label:"Add Element",kind:"primary"}],onAction:(id,openCard)=>{if(id==="cancel")openCard.close("action");else elementsTabAddElement(openCard,body,id==="setup")}})
;[nameInput,priorityInput].forEach((input)=>input.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();elementsTabAddElement(card,body,false)}}))
return card
}
function elementsTabAddElement(card,body,openEditor){
if(!card||card.adding)return Promise.resolve(false)
const core=LoyaElementsCore
const nameInput=body.querySelector('[data-role="name"]')
const name=core.stripBraces(nameInput.value)
if(!name){elementsTabShowError(body,"Enter an element name, for example IPv4.");nameInput.focus();return Promise.resolve(false)}
if(elementsTabRowByName(name)){elementsTabShowError(body,`{${name}} already exists.`);nameInput.focus();return Promise.resolve(false)}
const priority=Math.max(0,Math.min(65535,parseInt(body.querySelector('[data-role="priority"]').value,10)||0))
card.adding=true
if(card.setBusy)card.setBusy(true)
return bridgeCall("targets.add_key",[name,priority]).then(()=>{
card.close("action")
showToast(`Added element {${name}}`)
return elementsTabChanged("add").then(()=>{elementsTabShowKey(name);if(openEditor)elementsTabOpenEditor(name);return true})
}).catch((error)=>{
elementsTabShowError(body,elementsTabError(error,"Add failed"))
return false
}).then((result)=>{card.adding=false;if(card.setBusy)card.setBusy(false);return result})
}
function elementsTabOpenUsageCard(name){
const core=LoyaElementsCore
const body=elementsTabNode("pf-el-usage",'<div class="pf-el-usage-list" data-role="list"><p class="pf-el-muted">Loading...</p></div>')
const card=elementsTabCard({title:`Usage of {${name}}`,icon:"link",size:"md",className:"pf-el-card",body,actions:[{id:"close",label:"Close",kind:"ghost"}],onAction:(id,openCard)=>openCard.close("action")})
const list=body.querySelector('[data-role="list"]')
return bridgeCall("targets.key_usage",[name]).then((rows)=>{
if(!(rows||[]).length){list.innerHTML='<p class="pf-el-muted">Not used anywhere.</p>';return card}
list.innerHTML=rows.map((row)=>`<div class="pf-el-usage-item"><div class="pf-el-usage-where">${core.escapeHtml(row.note)}, ${core.escapeHtml(row.src)}</div><div class="pf-el-usage-command">${core.escapeHtml(row.command)}</div></div>`).join("")
return card
}).catch((error)=>{list.innerHTML=`<p class="pf-el-error">${core.escapeHtml(elementsTabError(error,"Could not load the usage"))}</p>`;return card})
}
function elementsTabCheckListHtml(items,extra){
const core=LoyaElementsCore
if(!items.length)return '<p class="pf-el-muted">Nothing to show.</p>'
return items.map((item)=>`<label class="pf-el-check"><input type="checkbox" value="${core.escapeHtml(item.key)}"><span>${core.escapeHtml(item.key)}${extra?extra(item):""}</span></label>`).join("")
}
function elementsTabChecked(node,selector){return Array.from(node.querySelectorAll(selector+" input[type=checkbox]")).filter((input)=>input.checked).map((input)=>input.value)}
function elementsTabOpenMergeCard(preset){
const targetId=elementsTabUid("pfElMergeTarget")
const body=elementsTabNode("pf-el-form",`<p class="pf-el-note">Pick the elements to fold into one. Commands and notes that use them are rewritten.</p><div class="pf-el-check-list" data-role="sources">${elementsTabCheckListHtml(elementsTabState.rows)}</div><div class="pf-el-field"><label class="pf-el-label" for="${targetId}">Merge into (new or existing element)</label><input type="text" class="pf-el-input pf-el-mono" id="${targetId}" data-role="target" autocomplete="off" spellcheck="false"></div><p class="pf-el-error" data-role="error" role="alert" hidden></p>`)
;(preset||[]).forEach((name)=>body.querySelectorAll('[data-role="sources"] input').forEach((input)=>{if(LoyaElementsCore.sameName(input.value,name))input.checked=true}))
return elementsTabCard({title:"Merge elements",icon:"link",size:"md",className:"pf-el-card",body,initialFocus:'[data-role="target"]',actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"merge",label:"Merge",kind:"primary"}],onAction:(id,card)=>{if(id==="cancel")card.close("action");else elementsTabMerge(card,body)}})
}
function elementsTabMerge(card,body){
const core=LoyaElementsCore
const target=core.stripBraces(body.querySelector('[data-role="target"]').value)
const sources=elementsTabChecked(body,'[data-role="sources"]').filter((name)=>!core.sameName(name,target))
if(!sources.length||!target){elementsTabShowError(body,"Select at least one element and a target name.");return Promise.resolve(false)}
return appConfirm(`Merge ${sources.length} element${sources.length===1?"":"s"} into {${target}}? This updates commands and notes.`,{okLabel:"Merge"}).then((yes)=>{
if(!yes)return false
return bridgeCall("targets.bulk_rename",[sources,target]).then((message)=>{
card.close("action")
showToast(`Renamed: ${message||target}`)
return elementsTabChanged("merge").then(()=>true)
}).catch((error)=>{elementsTabShowError(body,elementsTabError(error,"Merge failed"));return false})
})
}
function elementsTabOpenAuditCard(){
const body=elementsTabNode("pf-el-audit",`<section class="pf-el-audit-section"><div class="pf-el-audit-head"><span class="pf-el-audit-title" data-role="unused-title">Unused elements</span><label class="pf-el-check"><input type="checkbox" data-role="unused-all"><span>Select all</span></label></div><div class="pf-el-check-list" data-role="unused"><p class="pf-el-muted">Loading...</p></div><p class="pf-el-note">Built-in elements are not listed here: hide them in the element editor instead.</p><div class="pf-el-audit-actions"><button type="button" class="pf-el-button pf-el-button-danger" data-act="remove">Remove selected</button></div></section><section class="pf-el-audit-section"><div class="pf-el-audit-head"><span class="pf-el-audit-title" data-role="undefined-title">Undefined placeholders</span><label class="pf-el-check"><input type="checkbox" data-role="undefined-all"><span>Select all</span></label></div><div class="pf-el-check-list" data-role="undefined"><p class="pf-el-muted">Loading...</p></div><div class="pf-el-audit-actions"><button type="button" class="pf-el-button pf-el-button-primary" data-act="register">Register selected</button></div></section><p class="pf-el-status" data-role="status" role="status"></p>`)
const card=elementsTabCard({title:"Audit elements",icon:"search",size:"md",className:"pf-el-card",body,actions:[{id:"close",label:"Close",kind:"ghost"}],onAction:(id,openCard)=>openCard.close("action")})
const selectAll=(role,listRole)=>body.querySelector(`[data-role="${role}"]`).addEventListener("change",(event)=>body.querySelectorAll(`[data-role="${listRole}"] input[type=checkbox]`).forEach((input)=>{input.checked=event.target.checked}))
selectAll("unused-all","unused")
selectAll("undefined-all","undefined")
const status=body.querySelector('[data-role="status"]')
const runAll=(names,method,argumentsOf,verb,kind)=>{
if(!names.length)return Promise.resolve(false)
status.classList.remove("is-error")
status.textContent=verb+"..."
return Promise.all(names.map((name)=>bridgeCall(method,argumentsOf(name)).then(()=>true,()=>false))).then((results)=>{
const failed=results.filter((ok)=>!ok).length
status.textContent=failed?`${verb} ${names.length-failed}, ${failed} failed.`:`${verb} ${names.length} element${names.length===1?"":"s"}.`
return Promise.all([elementsTabChanged(kind),elementsTabRefreshAudit(body)]).then(()=>true)
})
}
body.querySelector('[data-act="remove"]').addEventListener("click",()=>runAll(elementsTabChecked(body,'[data-role="unused"]'),"targets.remove_key",(name)=>[name],"Removed","remove"))
body.querySelector('[data-act="register"]').addEventListener("click",()=>runAll(elementsTabChecked(body,'[data-role="undefined"]'),"targets.add_key",(name)=>[name,0],"Registered","add"))
elementsTabRefreshAudit(body)
return card
}
function elementsTabRefreshAudit(body){
return bridgeCall("targets.audit").then((result)=>{
const unused=(result.unused||[]).filter((item)=>!LoyaElementsCore.isBuiltin(elementsTabRowByName(item.key)))
const missing=result.undefined||[]
body.querySelector('[data-role="unused-title"]').textContent=`Unused elements (${unused.length}): registered but never used`
body.querySelector('[data-role="unused"]').innerHTML=elementsTabCheckListHtml(unused)
body.querySelector('[data-role="undefined-title"]').textContent=`Undefined placeholders (${missing.length}): used but not registered`
body.querySelector('[data-role="undefined"]').innerHTML=elementsTabCheckListHtml(missing,(item)=>` <span class="pf-el-muted">(${item.count} use${item.count===1?"":"s"})</span>`)
body.querySelector('[data-role="unused-all"]').checked=false
body.querySelector('[data-role="undefined-all"]').checked=false
}).catch((error)=>{
const status=body.querySelector('[data-role="status"]')
status.textContent=elementsTabError(error,"Could not load the audit")
status.classList.add("is-error")
})
}
const ELEMENTS_TAB_RESTORE_WORD="RESTORE"
const ELEMENTS_TAB_RESTORE_STATES={changed:"Changed since the upgrade",unchanged:"Same as after the upgrade",deleted:"Deleted since the upgrade"}
function elementsTabRestoreCountText(counts){const values=Number(counts&&counts.values)||0,ports=Number(counts&&counts.ports)||0;return values+" value"+(values===1?"":"s")+", "+ports+" port"+(ports===1?"":"s")}
function elementsTabRestoreNeedsWord(profiles,keys){return (profiles||[]).some((item)=>item.state==="changed"&&keys.indexOf(item.key)>=0)}
function elementsTabRestoreRowHtml(item){
const esc=LoyaElementsCore.escapeHtml
const now=item.state==="deleted"?"Not in the workspace now":"Now: "+elementsTabRestoreCountText(item.now)+(item.current_name&&item.current_name!==item.name?", named "+item.current_name:"")
return `<label class="pf-el-check pf-el-restore-row is-${esc(item.state)}"><input type="checkbox" value="${esc(item.key)}"><span class="pf-el-restore-main"><span class="pf-el-restore-name">${esc(item.name)}</span><span class="pf-el-restore-state">${esc(ELEMENTS_TAB_RESTORE_STATES[item.state]||item.state)}</span><span class="pf-el-restore-diff">Before 3.0.0: ${esc(elementsTabRestoreCountText(item.before))}. ${esc(now)}.</span></span></label>`
}
function elementsTabRestoreBodyHtml(preview,wordId){
const esc=LoyaElementsCore.escapeHtml,counts=preview.counts||{},when=String(preview.created_at||"").slice(0,10)
const fresh=(preview.new_since||[]).map((item)=>item.name).filter(Boolean)
return `<p class="pf-el-note">${when?"Copy saved on "+esc(when)+". ":""}Pick the profiles to put back as they were before 3.0.0. A profile that changed since the upgrade goes to the Recycle Bin first. Commands and notes do not change.</p><p class="pf-el-restore-summary">${esc([counts.changed+" changed",counts.unchanged+" the same",counts.deleted+" deleted"].join(", "))}${fresh.length?esc(", "+fresh.length+" made after the upgrade stay as they are"):""}</p><label class="pf-el-check pf-el-restore-all"><input type="checkbox" data-role="all"><span>Select all</span></label><div class="pf-el-check-list pf-el-restore-list" data-role="list">${(preview.profiles||[]).map(elementsTabRestoreRowHtml).join("")||'<p class="pf-el-muted">Nothing to show.</p>'}</div>${fresh.length?`<p class="pf-el-note">Made after the upgrade, kept: ${esc(fresh.slice(0,12).join(", "))}${fresh.length>12?esc(" and "+(fresh.length-12)+" more"):""}</p>`:""}<div class="pf-el-field" data-role="word-field" hidden><label class="pf-el-label" for="${wordId}">Type ${ELEMENTS_TAB_RESTORE_WORD} to replace the changed profiles</label><input type="text" class="pf-el-input pf-el-mono" id="${wordId}" data-role="word" autocomplete="off" spellcheck="false"></div><p class="pf-el-error" data-role="error" role="alert" hidden></p>`
}
function elementsTabRestoreBackup(){
return bridgeCall("profiles.restore_preview").then((preview)=>{
if(!preview||!preview.available){showToast("This workspace has no copy from before 3.0.0","error");return false}
return elementsTabOpenRestoreCard(preview)
}).catch((error)=>{showToast(elementsTabError(error,"Could not read the copy from before 3.0.0"),"error");return false})
}
function elementsTabOpenRestoreCard(preview){
const profiles=preview.profiles||[]
const body=elementsTabNode("pf-el-form pf-el-restore",elementsTabRestoreBodyHtml(preview,elementsTabUid("pfElRestoreWord")))
const card=elementsTabCard({title:"Restore targets from before 3.0.0",icon:"restore",size:"md",className:"pf-el-card pf-el-restore-card",body,initialFocus:'[data-role="all"]',closeOnBackdrop:false,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"restore",label:"Restore",kind:"danger",disabled:true}],onAction:(id,openCard)=>{if(id==="cancel")openCard.close("action");else elementsTabRunRestore(openCard,body,profiles)}})
if(!card)return null
const sync=()=>{
const keys=elementsTabChecked(body,'[data-role="list"]')
const needsWord=elementsTabRestoreNeedsWord(profiles,keys)
const field=body.querySelector('[data-role="word-field"]'),word=body.querySelector('[data-role="word"]')
field.hidden=!needsWord
const typed=word.value.trim().toUpperCase()===ELEMENTS_TAB_RESTORE_WORD
body.querySelector('[data-role="all"]').checked=keys.length>0&&keys.length===profiles.length
card.setAction("restore",{disabled:!keys.length||(needsWord&&!typed),label:keys.length?(keys.length===profiles.length?"Restore all "+keys.length:"Restore "+keys.length):"Restore"})
card.setStatus(keys.length?keys.length+" of "+profiles.length+" selected":"")
}
body.querySelector('[data-role="all"]').addEventListener("change",(event)=>{body.querySelectorAll('[data-role="list"] input[type=checkbox]').forEach((input)=>{input.checked=event.target.checked});sync()})
body.querySelector('[data-role="list"]').addEventListener("change",sync)
body.querySelector('[data-role="word"]').addEventListener("input",sync)
sync()
return card
}
function elementsTabRunRestore(card,body,profiles){
const keys=elementsTabChecked(body,'[data-role="list"]')
if(!keys.length){elementsTabShowError(body,"Pick at least one profile.");return Promise.resolve(false)}
if(elementsTabRestoreNeedsWord(profiles,keys)&&body.querySelector('[data-role="word"]').value.trim().toUpperCase()!==ELEMENTS_TAB_RESTORE_WORD){elementsTabShowError(body,"Type "+ELEMENTS_TAB_RESTORE_WORD+" to confirm.");return Promise.resolve(false)}
card.setAction("restore",{disabled:true})
return bridgeCall("profiles.restore_apply",[keys.length===profiles.length?"all":keys]).then((result)=>{
card.close("action")
const count=result&&result.restored
showToast(result&&result.message?String(result.message):`Restored ${count} target${count===1?"":"s"} from before 3.0.0`)
return elementsTabChanged("restore").then(()=>true)
}).catch((error)=>{elementsTabShowError(body,elementsTabError(error,"Could not restore the targets"));card.setAction("restore",{disabled:false});return false})
}
function elementsTabRename(oldName,rawName,input){
const core=LoyaElementsCore
const newName=core.stripBraces(rawName)
const putBack=()=>{if(input){input.value=oldName;elementsTabFitName(input)}}
if(!newName||newName===oldName){putBack();return Promise.resolve(false)}
const merge=elementsTabState.rows.some((row)=>core.sameName(row.key,newName)&&!core.sameName(row.key,oldName))
const builtin=core.isBuiltin(elementsTabRowByName(oldName))
const text=`Rename {${oldName}} to {${newName}}? Commands and notes are rewritten.${builtin?" The element keeps its built-in settings.":""}${merge?" This merges the two elements.":""}`
return appConfirm(text,{okLabel:merge?"Merge":"Rename"}).then((yes)=>{
if(!yes){putBack();return false}
return bridgeCall("targets.rename_key",[oldName,newName]).then((message)=>{
showToast(`Renamed: ${message||newName}`)
return elementsTabChanged("rename").then(()=>true)
}).catch((error)=>{showToast(elementsTabError(error,"Rename failed"),"error");putBack();return false})
})
}
function elementsTabSetPriority(name,value,input,previous){
const raw=String(value||"").trim()
if(!/^\d+$/.test(raw)){if(input)input.value=String(previous||0);return Promise.resolve(false)}
const priority=Math.min(65535,parseInt(raw,10))
return bridgeCall("targets.set_priority",[name,priority]).then(()=>elementsTabRefresh()).then(()=>true).catch((error)=>{
if(input)input.value=String(previous||0)
showToast(elementsTabError(error,"Priority update failed"),"error")
return false
})
}
function elementsTabRemove(row,skipConfirm){
const links=row.links|0
if(LoyaElementsCore.isBuiltin(row)){
return appConfirm(`{${row.key}} is a built-in element and cannot be removed. Hide it in the element editor instead.`,{okLabel:"Open editor",cancelLabel:"Close"}).then((yes)=>{if(yes)elementsTabOpenEditor(row.key);return false})
}
if(links>0){
return appConfirm(`{${row.key}} is used in ${links} place${links===1?"":"s"} (commands and note blocks). Remove it from ${links===1?"there":"those places"} first, then remove the element.`,{okLabel:"Show usage",cancelLabel:"Close"}).then((yes)=>{if(yes)elementsTabOpenUsageCard(row.key);return false})
}
const ask=skipConfirm?Promise.resolve(true):appConfirm(`Remove element {${row.key}}? Its values typed on profiles of this workspace are cleared.`,{okLabel:"Remove",danger:true})
return ask.then((yes)=>{
if(!yes)return false
return bridgeCall("targets.remove_key",[row.key]).then(()=>elementsTabChanged("remove")).then(()=>true).catch((error)=>{showToast(elementsTabError(error,"Remove failed"),"error");return false})
})
}
function elementsTabSetMulti(row,multi){
if(!!row.multi===multi)return Promise.resolve(false)
const ask=multi?Promise.resolve(true):appConfirm(`Switch {${row.key}} to a single value? Profiles that picked more than one default value keep only the first one.`,{okLabel:"Switch"})
return ask.then((yes)=>{
if(!yes){elementsTabRender();return false}
return bridgeCall("targets.set_element_config",[row.key,{multi}]).then(()=>{
showToast(`{${row.key}} now takes ${multi?"several values":"one value"}`)
return elementsTabChanged("config").then(()=>true)
}).catch((error)=>{showToast(elementsTabError(error,"Could not change the selection"),"error");elementsTabRender();return false})
})
}
function elementsTabResetElement(name){
const text=`Reset {${name}} to its default settings? Selection, separator, profile fields, choices, port statuses and the hidden switch go back to the defaults. The name stays.`
return appConfirm(text,{okLabel:"Reset",danger:true}).then((yes)=>{
if(!yes)return null
return bridgeCall("targets.reset_element",[name]).then((config)=>{
showToast(`{${name}} is back to its default settings`)
return elementsTabChanged("config").then(()=>config||{})
}).catch((error)=>{showToast(elementsTabError(error,"Reset failed"),"error");return null})
})
}
function elementsTabAdopt(suggestion){
const name=suggestion.name
const builtinName=suggestion.builtin_name||suggestion.builtin_id
const text=`Use {${name}} as the ${builtinName} element? {${name}} takes the built-in settings and reads the profile fields of ${builtinName}. Its choices are kept and no command or note changes. The unused {${builtinName}} entry is removed from every workspace.`
return appConfirm(text,{okLabel:"Use it"}).then((yes)=>{
if(!yes)return false
return bridgeCall("targets.adopt_builtin",[suggestion.builtin_id,name]).then(()=>{
showToast(`{${name}} is now the ${builtinName} element`)
return elementsTabChanged("adopt").then(()=>true)
}).catch((error)=>{showToast(elementsTabError(error,"Could not use it as the built-in element"),"error");return false})
})
}
function elementsTabMergeSuggestion(suggestion){
const name=suggestion.name
const builtinName=suggestion.builtin_name||suggestion.builtin_id
return appConfirm(`Merge {${builtinName}} into {${name}}? Commands and notes that use {${builtinName}} are rewritten to {${name}}, and {${name}} keeps the built-in settings.`,{okLabel:"Merge"}).then((yes)=>{
if(!yes)return false
return bridgeCall("targets.bulk_rename",[[builtinName],name]).then((message)=>{
showToast(`Renamed: ${message||name}`)
return elementsTabChanged("merge").then(()=>true)
}).catch((error)=>{showToast(elementsTabError(error,"Merge failed"),"error");return false})
})
}
if(typeof document!=="undefined")document.addEventListener("loya:page-shown",(event)=>{if(!event.detail||event.detail.page!=="targets")elementsTabCloseToolsMenu()})
