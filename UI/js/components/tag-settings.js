(function(root){
const tags=root.LoyaTags||(typeof require==="function"?require("./tag-tagged.js").LoyaTags:null)
if(!tags)return
const SHORT_LABELS={note:"Notes",command:"Commands",finding:"Findings",profile:"Profiles",project:"Projects",report:"Reports",chain:"Chains",loot:"Loot"}
const SINGULAR={note:"note",command:"command",finding:"finding",profile:"profile",project:"project",report:"report",chain:"chain",loot:"loot item"}
function filterRows(rows,query,kind){
const needle=tags.keyOf(query)
return (rows||[]).filter((row)=>row&&row.tag&&(!needle||tags.keyOf(row.tag).indexOf(needle)>=0)&&(!kind||Number((row.counts||{})[kind]||0)>0))
}
function checkAction(mode,selected,newName){
if(!selected.length)return "Select at least one tag."
if(mode==="rename"&&selected.length!==1)return "Select exactly one tag to rename."
if(mode==="merge"&&selected.length<2)return "Select two or more tags to merge."
if(mode!=="delete"&&!tags.label(newName))return "Enter the new tag name."
if(mode==="rename"&&tags.label(newName)===selected[0])return "The new name matches the old tag."
return ""
}
function countsText(counts){
const parts=tags.KINDS.filter((kind)=>Number((counts||{})[kind]||0)>0).map((kind)=>counts[kind]+" "+(Number(counts[kind])===1?SINGULAR[kind]:SHORT_LABELS[kind].toLowerCase()))
return parts.length?parts.join(", "):"no items"
}
function confirmText(mode,selected,newName,preview){
const head=mode==="delete"?"Remove "+selected.join(", ")+" from every item?":(mode==="rename"?"Rename "+selected[0]+" to "+tags.label(newName)+"?":"Merge "+selected.join(", ")+" into "+tags.label(newName)+"?")
return head+"\n\nThis changes "+countsText(preview&&preview.counts)+" across every workspace."
}
function rowHtml(row,selected){
const picked=selected.has(row.tag)
const color=tags.colorOf(row.tag)||"#808080"
return '<tr class="tg-set-row'+(picked?" selected":"")+'" data-tg-row="'+tags.escapeHtml(row.tag)+'"><td class="tg-set-pick"><input type="checkbox" aria-label="Select '+tags.escapeHtml(row.tag)+'"'+(picked?" checked":"")+'></td><td class="tg-set-tag">'+tags.chipHtml(row.tag)+(row.description?'<span class="tg-set-desc">'+tags.escapeHtml(row.description)+"</span>":"")+'</td><td class="tg-set-color"><input type="color" value="'+tags.escapeHtml(color)+'"'+(tags.colorOf(row.tag)?"":' class="tg-set-color-none" title="No colour yet"')+' aria-label="Colour of '+tags.escapeHtml(row.tag)+'" data-tg-color-input>'+(tags.colorOf(row.tag)?'<button type="button" class="tg-set-color-clear" data-tg-color-clear aria-label="Clear the colour of '+tags.escapeHtml(row.tag)+'"><i class="icon icon-close"></i></button>':"")+"</td>"+tags.KINDS.map((kind)=>'<td class="tg-set-num">'+Number((row.counts||{})[kind]||0)+"</td>").join("")+'<td class="tg-set-num tg-set-total">'+Number(row.total||0)+"</td></tr>"
}
function mount(container,context){
if(!container)return null
if(context&&context.section&&context.section!=="tags")return null
const state={rows:[],selected:new Set(),query:"",kind:""}
const card=document.createElement("section")
card.className="tg-set"
card.setAttribute("aria-label","Tags across every kind")
card.innerHTML='<div class="tg-set-head"><h3 class="tg-set-title">Tags</h3><span class="tg-set-hint">One list for notes, commands, findings, profiles, projects, reports, chains and loot. Click a tag to see everything that carries it.</span></div><div class="tg-set-bar"><input type="text" class="tg-set-search" placeholder="Search tags" aria-label="Search tags" autocomplete="off" spellcheck="false"><select class="tg-set-kind" aria-label="Kind"><option value="">All kinds</option>'+tags.KINDS.map((kind)=>'<option value="'+kind+'">'+SHORT_LABELS[kind]+"</option>").join("")+'</select><button type="button" class="tg-set-btn" data-tg-act="refresh">Refresh</button></div><div class="tg-set-bar"><input type="text" class="tg-set-new" maxlength="'+tags.LABEL_MAX+'" placeholder="New name (for Rename or Merge)" aria-label="New tag name"><button type="button" class="tg-set-btn primary" data-tg-act="rename">Rename</button><button type="button" class="tg-set-btn" data-tg-act="merge">Merge</button><button type="button" class="tg-set-btn danger" data-tg-act="delete">Delete</button><label class="tg-set-check"><input type="checkbox" class="tg-set-linked" checked><span>Also update command cards inside notes</span></label></div><div class="tg-set-table-wrap"><table class="tg-set-table"><thead><tr><th class="tg-set-pick"><span class="tg-sr">Select</span></th><th>Tag</th><th>Colour</th>'+tags.KINDS.map((kind)=>'<th class="tg-set-num">'+SHORT_LABELS[kind]+"</th>").join("")+'<th class="tg-set-num">Total</th></tr></thead><tbody></tbody></table></div><div class="tg-set-status" role="status" aria-live="polite"></div>'
container.appendChild(card)
const body=card.querySelector("tbody")
const status=card.querySelector(".tg-set-status")
const newName=card.querySelector(".tg-set-new")
function setStatus(text,isError){status.textContent=text||"";status.classList.toggle("tg-error",!!isError)}
function render(){
const rows=filterRows(state.rows,state.query,state.kind)
body.innerHTML=rows.length?rows.map((row)=>rowHtml(row,state.selected)).join(""):'<tr><td colspan="'+(tags.KINDS.length+4)+'" class="tg-set-empty">'+(state.rows.length?"No tag matches.":"No tags yet. Add tags to notes, commands, findings, profiles, projects, reports, chains or loot.")+"</td></tr>"
tags.paint(body)
}
function refresh(){
tags.forgetCatalog()
return Promise.all([tags.catalog(true),tags.loadColors(true)]).then(([rows])=>{
state.rows=rows
const live=new Set(rows.map((row)=>row.tag))
Array.from(state.selected).forEach((tag)=>{if(!live.has(tag))state.selected.delete(tag)})
render()
}).catch((error)=>setStatus(error&&error.message?error.message:"The tags could not be loaded.",true))
}
function apply(mode){
const selected=Array.from(state.selected)
const name=newName.value
const problem=checkAction(mode,selected,name)
if(problem){setStatus(problem,true);return Promise.resolve()}
const linked=card.querySelector(".tg-set-linked").checked
return bridgeCall("tags.preview",[selected]).then((preview)=>appConfirm(confirmText(mode,selected,name,preview),{okLabel:mode==="delete"?"Delete":"Apply",danger:mode==="delete"})).then((yes)=>{
if(!yes){setStatus("Cancelled. Nothing was changed.");return null}
const call=mode==="rename"?bridgeCall("tags.rename",[selected,tags.label(name),linked]):mode==="merge"?bridgeCall("tags.merge",[selected,tags.label(name),linked]):bridgeCall("tags.delete",[selected,linked])
return call.then((result)=>{
setStatus("Updated "+countsText(result&&result.counts)+((result&&result.profiles_failed)?". "+result.profiles_failed+" profile(s) could not be saved.":"."),!!(result&&result.profiles_failed))
state.selected.clear()
newName.value=""
tags.changed({mode})
return refresh()
})
}).catch((error)=>setStatus(error&&error.message?error.message:"The tags were not changed.",true))
}
card.querySelector(".tg-set-search").addEventListener("input",(event)=>{state.query=event.target.value;render()})
card.querySelector(".tg-set-kind").addEventListener("change",(event)=>{state.kind=event.target.value;render()})
card.addEventListener("click",(event)=>{
const action=event.target.closest("[data-tg-act]")
if(action){const mode=action.getAttribute("data-tg-act");if(mode==="refresh")refresh().then(()=>setStatus(state.rows.length+" tag"+(state.rows.length===1?"":"s")+"."));else apply(mode);return}
const clear=event.target.closest("[data-tg-color-clear]")
if(clear){const row=clear.closest("[data-tg-row]");bridgeCall("tags.set_color",[row.getAttribute("data-tg-row"),""]).then(()=>tags.changed({color:true})).catch((error)=>setStatus(error&&error.message?error.message:"The colour was not saved.",true))}
})
body.addEventListener("change",(event)=>{
const row=event.target.closest("[data-tg-row]")
if(!row)return
const tag=row.getAttribute("data-tg-row")
if(event.target.matches('input[type="checkbox"]')){if(event.target.checked)state.selected.add(tag);else state.selected.delete(tag);row.classList.toggle("selected",event.target.checked);return}
if(event.target.matches("[data-tg-color-input]"))bridgeCall("tags.set_color",[tag,event.target.value]).then(()=>tags.changed({color:true})).catch((error)=>setStatus(error&&error.message?error.message:"The colour was not saved.",true))
})
const onChanged=(event)=>{if(event&&event.detail&&event.detail.mode)return;refresh()}
document.addEventListener("loya:tags-changed",onChanged)
refresh()
return ()=>{document.removeEventListener("loya:tags-changed",onChanged);card.remove()}
}
const api={mount,filterRows,checkAction,countsText,confirmText}
root.LoyaTagSettings=api
if(root.LoyaExtensions&&typeof root.LoyaExtensions.register==="function")root.LoyaExtensions.register("settings.cards",{id:"tags.all_kinds",section:"tags",title:"Tags",order:10,mount})
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTagSettings:api,LoyaTags:tags}
})(typeof window!=="undefined"?window:globalThis)
