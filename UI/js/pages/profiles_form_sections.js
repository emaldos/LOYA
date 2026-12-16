const PF_VALUE_TYPE_FIELDS={ipv4:"ipv4_list",ipv6:"ipv6_list",ip:"ip_list",cidr:"cidr_list",hostname:"hostname_list",domain:"domain_list",url:"url_list",email:"email_list"}
const pfElementsUi={open:"",showEmpty:false,candidates:{},loading:"",error:"",reveal:{}}
function pfSectionsTiles(){
const counts=pfCounts(pfFormDoc())
const has=(id)=>pfEd.index.sections.has(id)
return [["hosts","server","Hosts",counts.hosts],["ports","plug","Open ports",pfSectionsOpenPorts(pfFormDoc())],["domains","globe","Domains",counts.domains],["employees","user","Employees",counts.employees],["applications","app-window","Applications",counts.applications],["findings","bug","Findings",counts.findings]].filter((tile)=>has(tile[0]))
}
function pfSectionsOpenPorts(profileDocument){return (profileDocument.ports||[]).filter((port)=>port&&port.status==="open"&&!port.stale).length}
function pfSectionsCountText(count,one,many){const number=Number(count)||0;return number?LoyaProfileValues.formatCount(number)+" "+(number===1?one:many):""}
function pfSectionsRenderOverview(body,section,actions){
const doc=pfFormDoc(),view=pfEd.view||{}
const allImports=(doc.imports||[]).slice().reverse(),imports=pfEd.recordsUi.allImports?allImports:allImports.slice(0,PF_IMPORTS_SHOWN)
const live=view.status==="live"
body.innerHTML='<div class="pf-ov"><div class="pf-ov-tiles">'+pfSectionsTiles().map((tile)=>'<button type="button" class="pf-ov-tile" data-section="'+tile[0]+'"><i class="icon icon-'+tile[1]+'"></i><span class="pf-ov-tile-count">'+LoyaProfileValues.formatCount(tile[3])+'</span><span class="pf-ov-tile-label">'+tile[2]+'</span></button>').join("")+'</div><div class="pf-ov-facts"><div class="pf-ov-fact"><span class="pf-ov-fact-label">Live</span><span class="pf-ov-fact-value">'+(pfEd.isNew?"Not saved yet":live?'<span class="pf-tag is-live">Live</span>':"Not live")+'</span></div><div class="pf-ov-fact"><span class="pf-ov-fact-label">Type</span><span class="pf-ov-fact-value">'+pfEsc(pfKindLabel(pfEd.index,pfEd.current.kind))+'</span></div><div class="pf-ov-fact"><span class="pf-ov-fact-label">Coverage</span><span class="pf-ov-fact-value">'+pfEsc(pfCoverage(doc,pfEd.index,pfFormVisibleSections()).text)+'</span></div>'+(view.updated?'<div class="pf-ov-fact"><span class="pf-ov-fact-label">Updated</span><span class="pf-ov-fact-value">'+pfEsc(LoyaProfileValues.formatDate(view.updated))+'</span></div>':"")+'</div>'+(pfEd.isNew?"":'<div class="pf-ov-incoming"></div>')+(imports.length?'<div class="pf-ov-sources"><h3>Imports</h3><ul>'+imports.map(pfSectionsImportRowHtml).join("")+'</ul>'+(allImports.length>PF_IMPORTS_SHOWN?'<button type="button" class="pf-link pf-ov-sources-all">'+(pfEd.recordsUi.allImports?"Show the last "+PF_IMPORTS_SHOWN:"Show all "+LoyaProfileValues.formatCount(allImports.length))+'</button>':"")+'</div>':"")+'<div class="pf-ov-fields"></div>'+(pfEd.isNew?"":'<div class="pf-ov-links"><div class="pf-ov-notes"></div><div class="pf-ov-loot"></div></div>')+'</div>'
body.querySelectorAll(".pf-ov-tile").forEach((tile)=>tile.addEventListener("click",()=>pfFormGoSection(tile.dataset.section)))
body.querySelectorAll("[data-import]").forEach((button)=>button.addEventListener("click",()=>pfSectionsOpenImport(button.dataset.import)))
const showAll=body.querySelector(".pf-ov-sources-all")
if(showAll)showAll.addEventListener("click",()=>{pfEd.recordsUi.allImports=!pfEd.recordsUi.allImports;pfShellRenderBody()})
if(section)pfFieldsRenderGrid(body.querySelector(".pf-ov-fields"),section,"")
if(pfEd.isNew)return
pfSectionsIncoming(body.querySelector(".pf-ov-incoming"))
pfSectionsNotes(body.querySelector(".pf-ov-notes"))
const loot=body.querySelector(".pf-ov-loot")
if(typeof tgtLootFormSection==="function")try{loot.appendChild(tgtLootFormSection({id:pfEd.targetId,name:pfFormTargetName()}))}catch(_){}
}
function pfSectionsIncomingUndone(result){
pfFormApplyView(result.profile)
pfShellRender()
document.dispatchEvent(new CustomEvent("loya:profiles-changed",{detail:{targetId:pfEd.targetId,created:false}}))
if(typeof profilesRefresh==="function")try{profilesRefresh()}catch(_){}
}
function pfSectionsIncoming(box){
if(!box||typeof LoyaProfileIncoming==="undefined")return null
return LoyaProfileIncoming.mount(box,{targetId:pfEd.targetId,readOnly:pfEd.readOnly,revision:()=>pfEd.revision,dirty:pfFormDirty,call:pfFormCall,notify:pfFormNotify,open:pfSectionsOpenImport,undone:pfSectionsIncomingUndone,conflict:(error)=>{if(!pfIsConflict(error))return false;pfFormConflict();return true}})
}
const PF_IMPORTS_SHOWN=5
const PF_IMPORT_KIND_LABELS={value:"Value",record:"Record",port:"Port",stale:"Stale mark"}
function pfSectionsImportMeta(item){const counts=item.counts||{};return [LoyaProfileValues.formatDate(item.imported_at),pfSectionsCountText(counts.values,"value","values"),pfSectionsCountText(counts.records,"record","records"),pfSectionsCountText(counts.ports,"port","ports")].filter(Boolean).join(", ")}
function pfSectionsImportTitle(item){return String((item&&(item.label||item.format||item.source))||"Import")}
function pfSectionsImportRowHtml(item){return '<li><button type="button" class="pf-ov-source" data-import="'+pfEsc(item.id)+'" aria-label="Details of '+pfEsc(pfSectionsImportTitle(item))+'">'+LoyaProfileValues.sourceBadgeHtml({source:item.source},{dotOnly:true})+'<span class="pf-ov-source-label">'+pfEsc(pfSectionsImportTitle(item))+'</span>'+(item.undone_at?'<span class="pf-tag pf-ov-undone">Undone</span>':"")+'<span class="pf-ov-source-meta">'+pfEsc(pfSectionsImportMeta(item))+'</span><i class="icon icon-caret-right" aria-hidden="true"></i></button></li>'}
function pfSectionsImportPlace(item){
const path=String(item.path||"")
if(item.label)return item.label
if(path.indexOf("element:")===0)return "{"+path.slice(8)+"}"
const index=typeof pfEd!=="undefined"&&pfEd.index
const field=index&&index.fields.get(path),section=index&&index.sections.get(path.split(".")[0])
if(item.kind==="record")return section?section.label:path
return (section?section.label:path.split(".")[0])+(field?", "+field.label:"")
}
function pfSectionsImportValue(item){
if(item.kind!=="record"||item.label||typeof pfEd==="undefined"||!pfEd.index)return String(item.value===undefined||item.value===null?"":item.value)
const record=pfFindRecord(pfFormDoc(),item.path,item.recordId)
return record?pfRecordTitle(record,pfEd.index.sections.get(item.path)):String(item.value||"")
}
function pfImportDetailHtml(meta,remaining,rows,total,note){
const counts=meta.counts||{},left=remaining||{},list=rows||[]
const facts=[["Source",LoyaProfileValues.sourceInfo({source:meta.source}).label],["Format",meta.format||""],["By",meta.by==="ai"?"AI":meta.by==="chain"?"Chain":"Operator"],["When",LoyaProfileValues.formatDate(meta.imported_at)]].filter((fact)=>fact[1])
const count=(value,one,many)=>LoyaProfileValues.formatCount(Number(value)||0)+" "+((Number(value)||0)===1?one:many)
const extra=(value,one,many)=>Number(value)?", "+count(value,one,many):""
const atImport=[count(counts.values,"value","values"),count(counts.records,"record","records"),count(counts.ports,"port","ports")].join(", ")+extra(counts.skipped,"skipped","skipped")+extra(counts.stale,"stale mark","stale marks")
const now=[count(left.values,"value","values"),count(left.records,"record","records"),count(left.ports,"port","ports")].join(", ")+extra(left.stale,"stale mark","stale marks")
const notice=meta.undone_at?'<p class="pf-note"><i class="icon icon-history"></i><span>Undone on '+pfEsc(LoyaProfileValues.formatDate(meta.undone_at))+'.</span></p>':note?'<p class="pf-note"><i class="icon icon-info"></i><span>'+pfEsc(note)+'</span></p>':""
const table=list.length?'<div class="pf-table-wrap pf-imp-table-wrap"><table class="pf-table pf-imp-table"><thead><tr><th>Kind</th><th>Where</th><th>Value</th></tr></thead><tbody>'+list.map((item)=>'<tr><td>'+pfEsc(PF_IMPORT_KIND_LABELS[item.kind]||item.kind)+'</td><td>'+pfEsc(pfSectionsImportPlace(item))+'</td><td class="pf-imp-value">'+pfEsc(pfSectionsImportValue(item))+'</td></tr>').join("")+'</tbody></table></div>'+((Number(total)||0)>list.length?'<p class="pf-empty-line">Showing '+LoyaProfileValues.formatCount(list.length)+' of '+LoyaProfileValues.formatCount(total)+' rows.</p>':""):'<p class="pf-empty-line">Nothing from this import is left in the profile.</p>'
return '<div class="pf-imp-detail"><dl class="pf-imp-facts">'+facts.map((fact)=>'<dt>'+pfEsc(fact[0])+'</dt><dd>'+pfEsc(fact[1])+'</dd>').join("")+'</dl><div class="pf-imp-counts"><div class="pf-imp-count"><span class="pf-imp-count-label">At import</span><span>'+pfEsc(atImport)+'</span></div><div class="pf-imp-count"><span class="pf-imp-count-label">In the profile now</span><span>'+pfEsc(now)+'</span></div></div>'+notice+table+'</div>'
}
function pfSectionsImportLocal(importId){
const meta=(pfFormDoc().imports||[]).find((item)=>item&&item.id===importId)
if(!meta||(pfFormSavedDoc().imports||[]).some((item)=>item&&item.id===importId))return null
const rows=pfImportItems(pfFormDoc(),importId)
return {import:meta,remaining:pfImportCounts(rows),rows,rows_total:rows.length,can_undo:rows.length>0,undo_note:rows.length?"Not saved yet. Undo takes these values out of the editor.":"",local:true}
}
function pfSectionsOpenImport(importId){
const local=pfSectionsImportLocal(importId)
const load=local?Promise.resolve(local):pfFormCall("profiles.import_detail",[pfEd.targetId,importId])
return load.then((detail)=>{
const body=document.createElement("div")
body.innerHTML=pfImportDetailHtml(detail.import||{},detail.remaining,detail.rows||[],Number(detail.rows_total)||0,detail.undo_note)
const blocked=!detail.can_undo||pfEd.readOnly
const card=LoyaProfileCard.open({title:"Import details",subtitle:pfSectionsImportTitle(detail.import||{}),icon:"history",size:"lg",className:"pf-imp-card",body,actions:[{id:"undo",label:"Undo this import",icon:"history",kind:"danger",disabled:blocked,hidden:pfEd.readOnly},{id:"cancel",label:"Close",kind:"primary"}],onAction:(id)=>{if(id==="undo")pfSectionsUndoImport(importId,detail,card)}})
if(!blocked&&!detail.local&&pfFormDirty())card.setStatus("Save or discard your changes before you undo an import.")
return card
}).catch((error)=>{pfFormNotify(pfErrorMessage(error)||"Could not load the import","error");return null})
}
function pfSectionsUndoText(detail){const left=(detail&&detail.remaining)||{},parts=[];if(left.values)parts.push(LoyaProfileValues.plural(left.values,"value"));if(left.records)parts.push(LoyaProfileValues.plural(left.records,"record"));if(left.ports)parts.push(LoyaProfileValues.plural(left.ports,"port"));if(left.stale)parts.push(LoyaProfileValues.plural(left.stale,"stale mark"));return parts.join(", ")}
function pfSectionsUndoImport(importId,detail,card){
if(detail.local){pfUndoImportLocal(pfFormDoc(),pfEd.index,importId);card.close("action");pfEd.finderEntries=null;pfFormChanged();pfShellRender();pfFormNotify("Bulk add taken back");return Promise.resolve(true)}
if(pfFormDirty()){pfFormNotify("Save or discard your changes before you undo an import","error");return Promise.resolve(false)}
return appConfirm("Undo this import?",{okLabel:"Undo import",danger:true,bodyHtml:'<p class="pf-confirm-text">This takes '+pfEsc(pfSectionsUndoText(detail)||"its items")+' out of the profile. A record it created goes with every value in it. Changes it made to items that were already there stay.</p>'}).then((yes)=>{
if(!yes)return false
return pfFormCall("profiles.import_undo",[pfEd.targetId,importId,pfEd.revision]).then((result)=>{
card.close("action")
pfFormApplyView(result.profile)
pfShellRender()
pfFormNotify("Import undone")
document.dispatchEvent(new CustomEvent("loya:profiles-changed",{detail:{targetId:pfEd.targetId,created:false}}))
if(typeof profilesRefresh==="function")try{profilesRefresh()}catch(_){}
return true
}).catch((error)=>{if(pfIsConflict(error)){card.close("action");pfFormConflict();return false}pfFormNotify(pfErrorMessage(error)||"Could not undo the import","error");return false})
})
}
function pfSectionsNotes(box){
box.innerHTML='<h3 class="pf-ov-sub"><i class="icon icon-edit"></i><span>Linked notes</span></h3><div class="pf-ov-note-list"><p class="pf-empty-line">Loading notes...</p></div>'
const list=box.querySelector(".pf-ov-note-list")
bridgeCall("targets.notes_of",[pfEd.targetId]).then((notes)=>{
if(!(notes||[]).length){list.innerHTML='<p class="pf-empty-line">No notes are tied to this profile. Tie one from the note header in Notes.</p>';return}
list.innerHTML=notes.slice(0,50).map((note)=>'<button type="button" class="pf-ov-note" data-note="'+pfEsc(note.id)+'"><i class="icon icon-file"></i><span class="pf-ov-note-name">'+pfEsc(note.note_name)+'</span><span class="pf-ov-note-meta">'+pfEsc(note.group_name||"Ungrouped")+'</span></button>').join("")
}).catch(()=>{list.innerHTML='<p class="pf-empty-line">Could not load the notes.</p>'})
list.addEventListener("click",(event)=>{
const button=event.target.closest("[data-note]")
if(!button||typeof goToPage!=="function")return
const id=Number(button.dataset.note)||button.dataset.note
pfFormAsk(false).then((answer)=>{if(answer===false)return;goToPage("notes").then(()=>notesOpen(id))})
})
}
function pfSectionsElementFields(name){const lower=String(name).toLowerCase();return Array.from(pfEd.index.fields.values()).filter((field)=>(field.elements||[]).some((item)=>String(item).toLowerCase()===lower))}
function pfSectionsElementRows(){
const view=pfEd.view||{},doc=pfFormDoc()
const rows=(view.elements||[]).map((element)=>Object.assign({},element))
const known=new Set(rows.map((row)=>String(row.lower||row.name).toLowerCase()))
Object.keys(doc.element_values||{}).forEach((name)=>{if(!known.has(name.toLowerCase())){rows.push({name,lower:name.toLowerCase(),value_type:"text",multi:false,secret:false,candidate_count:(doc.element_values[name]||[]).length,default_ids:[]});known.add(name.toLowerCase())}})
return rows.sort((a,b)=>(b.candidate_count>0)-(a.candidate_count>0)||String(a.name).localeCompare(String(b.name)))
}
function pfSectionsRenderElements(body,actions){
if(pfEd.isNew){body.innerHTML='<p class="pf-empty-line">Save the profile first. Then this section shows every command element with the values this profile gives it.</p>';return}
const rows=pfSectionsElementRows(),doc=pfFormDoc()
if(!rows.length){body.innerHTML='<p class="pf-empty-line">No command elements yet. Elements appear here once commands use them or values feed them.</p>';return}
const groups=pfElementGroups(rows,doc),withValues=groups.filled,empty=groups.empty
const openInEmpty=empty.some((row)=>String(row.lower||row.name).toLowerCase()===pfElementsUi.open)
const showEmpty=pfElementsUi.showEmpty||openInEmpty||!withValues.length
body.innerHTML=(pfFormDirty()?'<p class="pf-note"><i class="icon icon-info"></i><span>Values you add now show up here as choices after you save.</span></p>':"")+(withValues.length?'<div class="pf-cvs">'+withValues.map(pfSectionsElementRowHtml).join("")+'</div>':'<p class="pf-empty-line">No element has a value in this profile yet. Open an element below to add one, or fill the fields it reads.</p>')+(empty.length?'<div class="pf-cvs-more'+(showEmpty?" is-open":"")+'"><button type="button" class="pf-cvs-toggle" aria-expanded="'+showEmpty+'"><i class="icon icon-caret-right"></i><span>Elements without a value in this profile</span><span class="pf-cvs-count">'+empty.length+'</span></button>'+(showEmpty?'<div class="pf-cvs">'+empty.map(pfSectionsElementRowHtml).join("")+'</div>':"")+'</div>':"")
body.querySelectorAll(".pf-cv-row.is-open").forEach((row)=>pfSectionsFillElement(row))
body.onclick=(event)=>{
if(event.target.closest(".pf-cv-body"))return
const link=event.target.closest("[data-jump]")
if(link){pfEd.found=[link.dataset.jump];pfFormGoSection(link.dataset.jump.split(".")[0],pfShellApplyFound);return}
const head=event.target.closest(".pf-cv-head"),group=event.target.closest(".pf-cvs-toggle")
if(!head&&!group)return
const next=pfElementClick(Object.assign({},pfElementsUi,{showEmpty}),{head:head?head.closest(".pf-cv-row").dataset.element:"",group:!!group,inBody:false})
if(group&&!next.showEmpty&&openInEmpty)next.open=""
pfElementsUi.open=next.open
pfElementsUi.showEmpty=next.showEmpty
pfShellRenderBody()
}
}
function pfSectionsDefaultIds(lower){const pin=(pfFormDoc().defaults||{})[lower];return pin&&Array.isArray(pin.ids)?pin.ids:[]}
function pfSectionsElementRowHtml(row){
const lower=String(row.lower||row.name).toLowerCase(),open=pfElementsUi.open===lower
const fields=pfSectionsElementFields(row.name)
const port=row.builtin_id==="port"||row.builtin_id==="ports"||row.value_type==="port"
const from=fields.length?fields.slice(0,2).map((field)=>'<button type="button" class="pf-link" data-jump="'+pfEsc(field.path)+'">'+pfEsc(pfFormSectionLabel(field.section)+", "+field.label)+'</button>').join("")+(fields.length>2?'<span class="pf-cv-more">+'+(fields.length-2)+'</span>':""):port?'<button type="button" class="pf-link" data-jump="ports.">Ports and services</button>':'<span class="pf-cv-own">Own values</span>'
const pinned=pfSectionsDefaultIds(lower).length
return '<div class="pf-cv-row'+(open?" is-open":"")+'" data-element="'+pfEsc(lower)+'"><button type="button" class="pf-cv-head" aria-expanded="'+open+'"><i class="icon icon-caret-right"></i><span class="pf-cv-name">{'+pfEsc(row.name)+'}</span><span class="pf-tag">'+pfEsc(row.value_type||"text")+'</span>'+(row.multi?'<span class="pf-tag">multi</span>':"")+(row.secret?'<i class="icon icon-lock" aria-label="Secret"></i>':"")+'<span class="pf-cv-count">'+(row.candidate_count?LoyaProfileValues.plural(row.candidate_count,"value"):"No values")+'</span>'+(pinned?'<span class="pf-tag is-default">Default set</span>':row.candidate_count>1?'<span class="pf-tag is-ask">Asks at run</span>':"")+'</button><div class="pf-cv-from">'+from+'</div>'+(open?'<div class="pf-cv-body"></div>':"")+'</div>'
}
function pfSectionsFillElement(rowElement){
const lower=rowElement.dataset.element
const row=pfSectionsElementRows().find((item)=>String(item.lower||item.name).toLowerCase()===lower)
const box=rowElement.querySelector(".pf-cv-body")
if(!row||!box)return
box.innerHTML='<div class="pf-cv-cands"></div><div class="pf-cv-own-box"></div>'
const fields=pfSectionsElementFields(row.name),port=row.builtin_id==="port"||row.builtin_id==="ports"||row.value_type==="port"
if(!fields.length&&!port)pfSectionsOwnValues(box.querySelector(".pf-cv-own-box"),row)
const cands=box.querySelector(".pf-cv-cands")
const cached=pfElementsUi.candidates[lower]
if(cached){pfSectionsCandidates(cands,row,cached);return}
cands.innerHTML='<p class="pf-empty-line">Loading values...</p>'
pfFormCall("profiles.run_candidates",[["{"+row.name+"}"],pfEd.targetId]).then((result)=>{
const element=((result&&result.elements)||[]).find((item)=>String(item.lower||item.name).toLowerCase()===lower)
pfElementsUi.candidates[lower]=element?element.candidates||[]:[]
if(cands.isConnected)pfSectionsCandidates(cands,row,pfElementsUi.candidates[lower])
}).catch((error)=>{cands.innerHTML='<p class="pf-empty-line is-error">'+pfEsc(pfErrorMessage(error)||"Could not load the values")+'</p>'})
}
function pfSectionsCandidates(box,row,candidates){
const lower=String(row.lower||row.name).toLowerCase(),own=candidates.filter((item)=>item.origin!=="choice")
if(!candidates.length){box.innerHTML='<p class="pf-empty-line">'+(pfSectionsElementFields(row.name).length?"This profile has no value for {"+pfEsc(row.name)+"} yet. Fill the fields listed above and save.":"This profile has no value for {"+pfEsc(row.name)+"} yet.")+'</p>';return}
const ids=pfSectionsDefaultIds(lower),multi=!!row.multi
const asks=!ids.length
box.innerHTML='<div class="pf-cv-cand-head"><span>'+(multi?"Default values":"Default value")+'</span><label class="pf-switch"><input type="checkbox" class="pf-cv-ask"'+(asks?" checked":"")+(pfEd.readOnly?" disabled":"")+'><span class="pf-switch-track" aria-hidden="true"></span><span>Ask every time</span></label></div><ul class="pf-cv-cand-list" role="'+(multi?"group":"radiogroup")+'">'+candidates.slice(0,200).map((item)=>{const on=ids.indexOf(item.id)>=0;const shown=item.secret?"Hidden value":(item.display||item.value);return '<li class="pf-cv-cand'+(on?" is-on":"")+'"><label><input type="'+(multi?"checkbox":"radio")+'" name="pfElDefault'+pfEsc(lower)+'" value="'+pfEsc(item.id)+'"'+(on?" checked":"")+(pfEd.readOnly?" disabled":"")+'><span class="pf-cv-cand-value">'+pfEsc(shown)+'</span></label>'+LoyaProfileValues.sourceBadgeHtml({source:item.source||"manual"},{dotOnly:true})+'<span class="pf-cv-cand-origin">'+pfEsc(item.record_title||item.origin||"")+'</span></li>'}).join("")+'</ul>'+(candidates.length>200?'<p class="pf-empty-line">Showing 200 of '+LoyaProfileValues.formatCount(candidates.length)+' values.</p>':"")+(own.length<candidates.length?'<p class="pf-field-help">Global choices of the element are listed too.</p>':"")
box.onchange=(event)=>{
const doc=pfFormDoc()
if(event.target.classList.contains("pf-cv-ask")){if(event.target.checked)delete doc.defaults[lower];else{const first=candidates[0];doc.defaults[lower]={ids:first?[first.id]:[],by:"user",at:LoyaProfileValues.nowIso()}}pfFormChanged();pfShellRenderBody();return}
const chosen=Array.from(box.querySelectorAll(".pf-cv-cand input:checked")).map((input)=>input.value)
if(chosen.length)doc.defaults[lower]={ids:multi?chosen:chosen.slice(0,1),by:"user",at:LoyaProfileValues.nowIso()}
else delete doc.defaults[lower]
pfFormChanged()
pfShellRenderBody()
}
}
function pfSectionsOwnValues(box,row){
const doc=pfFormDoc(),name=Object.keys(doc.element_values||{}).find((key)=>key.toLowerCase()===String(row.name).toLowerCase())||row.name
const entries=doc.element_values[name]||[]
if(row.secret){pfSectionsSecretValues(box,row,name,entries);return}
const type=PF_VALUE_TYPE_FIELDS[row.value_type]||"list"
const field=row.value_type==="port"?{type:"list",pattern:"^\\d{1,5}(-\\d{1,5})?$",pattern_message:"A port is 1 to 65535, a range looks like 8000-8010"}:row.value_type==="interface"?{type:"list",pattern:"^[A-Za-z0-9_.:-]{1,32}$",pattern_message:"An interface name has letters, digits and _ . : -"}:{type}
const host=document.createElement("div")
box.appendChild(host)
LoyaProfileValues.mountBulkField(host,{label:"Own values of {"+row.name+"}",type,field,path:"element:"+name,disabled:pfEd.readOnly,title:pfFormTargetName()},entries,(next,meta)=>{if(meta&&meta.bulk)pfFormLogBulk(meta.bulk);if(next.length)doc.element_values[name]=next;else delete doc.element_values[name];delete pfElementsUi.candidates[String(row.lower||row.name).toLowerCase()];pfFormChanged()})
}
function pfSectionsSecretValues(box,row,name,entries){
const doc=pfFormDoc()
const draw=()=>{
const list=doc.element_values[name]||[]
box.innerHTML='<div class="pf-field is-wide"><div class="pf-field-head"><span class="pf-field-label">Own values of {'+pfEsc(row.name)+'}</span><i class="icon icon-lock"></i></div><ul class="pf-secret-list">'+list.map((entry)=>{const shown=pfElementsUi.reveal[entry.id];return '<li class="pf-secret-row" data-id="'+pfEsc(entry.id)+'"><span class="pf-secret-value">'+pfEsc(shown!==undefined?shown:(entry.masked?"Hidden value":"New value, not saved"))+'</span>'+(entry.masked?'<button type="button" class="pf-icon-button" data-secret="reveal" aria-label="Reveal"><i class="icon icon-'+(shown!==undefined?"eye-off":"eye")+'"></i></button>':"")+(pfEd.readOnly?"":'<button type="button" class="pf-icon-button is-danger" data-secret="remove" aria-label="Remove"><i class="icon icon-trash"></i></button>')+'</li>'}).join("")+'</ul>'+(pfEd.readOnly?"":'<div class="pf-multi-entry"><input type="password" class="pf-input pf-secret-input" autocomplete="new-password" aria-label="New secret value" placeholder="Type a secret value"><button type="button" class="pf-button" data-secret="add">Add</button></div>')+'</div>'
}
draw()
box.onclick=(event)=>{
const button=event.target.closest("[data-secret]")
if(!button)return
const act=button.dataset.secret,rowElement=button.closest("[data-id]"),id=rowElement?rowElement.dataset.id:""
if(act==="add"){const input=box.querySelector(".pf-secret-input");if(!input.value)return;doc.element_values[name]=(doc.element_values[name]||[]).concat([LoyaProfileValues.newEntry(input.value,"manual")]);pfFormChanged();draw();return}
if(act==="remove"){doc.element_values[name]=(doc.element_values[name]||[]).filter((entry)=>entry.id!==id);if(!doc.element_values[name].length)delete doc.element_values[name];pfFormChanged();draw();return}
if(act==="reveal"){if(pfElementsUi.reveal[id]!==undefined){delete pfElementsUi.reveal[id];draw();return}pfFormCall("profiles.reveal_value",[pfEd.targetId,name,id]).then((value)=>{pfElementsUi.reveal[id]=String(value);draw();setTimeout(()=>{delete pfElementsUi.reveal[id];if(box.isConnected)draw()},20000)}).catch((error)=>pfFormNotify(pfErrorMessage(error)||"Could not reveal the value","error"))}
}
}
function pfSectionsRenderExtra(body,actions){
pfExtraEditor(body,()=>pfFormDoc().extra||[],(next)=>{pfFormDoc().extra=next;pfFormChanged()},{title:"",max:PF_EXTRA_MAX})
}
function pfExtraEditor(box,getList,setList,options){
const settings=options||{},max=settings.max||PF_EXTRA_MAX
const draw=()=>{
const list=getList()
box.innerHTML='<div class="pf-extra'+(settings.compact?" is-compact":"")+'">'+(settings.title?'<div class="pf-extra-head"><span>'+pfEsc(settings.title)+'</span><span class="pf-extra-count">'+(list.length||"")+'</span></div>':"")+(list.length?'<ul class="pf-extra-list">'+list.map((item)=>'<li class="pf-extra-row" data-id="'+pfEsc(item.id)+'"><input type="text" class="pf-input pf-extra-label" aria-label="Field label" placeholder="Label" maxlength="120" spellcheck="false"'+(pfEd.readOnly?" disabled":"")+'><input type="text" class="pf-input pf-extra-value" aria-label="Field value" placeholder="Value" maxlength="2000" spellcheck="false"'+(pfEd.readOnly?" disabled":"")+'>'+(pfEd.readOnly?"":'<button type="button" class="pf-icon-button is-danger pf-extra-remove" aria-label="Remove field"><i class="icon icon-trash"></i></button>')+'</li>').join("")+'</ul>':(settings.compact?"":'<p class="pf-empty-line">Add your own label and value pairs for anything the sections above do not cover.</p>'))+(pfEd.readOnly||list.length>=max?"":'<button type="button" class="pf-link pf-extra-add"><i class="icon icon-add"></i><span>Add field</span></button>')+'</div>'
box.querySelectorAll(".pf-extra-row").forEach((rowElement)=>{const item=list.find((entry)=>entry.id===rowElement.dataset.id);rowElement.querySelector(".pf-extra-label").value=item.label||"";rowElement.querySelector(".pf-extra-value").value=item.value||""})
}
draw()
box.oninput=(event)=>{
const rowElement=event.target.closest(".pf-extra-row")
if(!rowElement)return
const list=getList().map((item)=>item.id===rowElement.dataset.id?Object.assign({},item,{label:rowElement.querySelector(".pf-extra-label").value,value:rowElement.querySelector(".pf-extra-value").value}):item)
setList(list)
}
box.onclick=(event)=>{
if(event.target.closest(".pf-extra-add")){setList(getList().concat([{id:LoyaProfileValues.newId("x"),label:"",value:""}]));draw();const rows=box.querySelectorAll(".pf-extra-label");if(rows.length)rows[rows.length-1].focus();return}
const remove=event.target.closest(".pf-extra-remove")
if(remove){const id=remove.closest(".pf-extra-row").dataset.id;setList(getList().filter((item)=>item.id!==id));draw()}
}
}
if(typeof module!=="undefined"&&module.exports)module.exports={pfSectionsOpenPorts,pfSectionsCountText,pfImportDetailHtml,pfSectionsImportRowHtml,pfSectionsUndoText}
