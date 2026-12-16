function pfRecordsUi(sectionId){if(!pfEd.recordsUi[sectionId])pfEd.recordsUi[sectionId]={query:"",sort:"name",page:0,size:10,openId:"",newIds:[],undo:null};const ui=pfEd.recordsUi[sectionId];ui.newIds=ui.newIds||[];ui.size=ui.size||10;ui.sort=ui.sort||"name";ui.query=ui.query||"";return ui}
function pfRecordsList(sectionId){return (pfFormDoc().records||{})[sectionId]||[]}
function pfRecordsHaystack(section,record){const doc=pfFormDoc(),parts=[pfRecordTitle(record,section)];section.fields.forEach((field)=>pfDisplayValue(doc,pfEd.index,field,(record.fields||{})[field.id]).forEach((value)=>parts.push(value)));return parts.join(" ").toLowerCase()}
function pfRecordsVisible(section,ui){
const query=ui.query.trim().toLowerCase(),records=pfRecordsList(section.id)
const filtered=query?records.filter((record)=>ui.newIds.indexOf(record.id)>=0||pfRecordsHaystack(section,record).indexOf(query)>=0):records.slice()
const title=(record)=>pfRecordTitle(record,section).toLowerCase()
const sorted=filtered.slice().sort((a,b)=>{
if(ui.sort==="updated")return String(b.updated_at||"").localeCompare(String(a.updated_at||""))
if(ui.sort==="source")return String(a.source||"").localeCompare(String(b.source||""))||title(a).localeCompare(title(b))
return title(a).localeCompare(title(b))
})
const fresh=sorted.filter((record)=>ui.newIds.indexOf(record.id)>=0)
return fresh.concat(sorted.filter((record)=>ui.newIds.indexOf(record.id)<0))
}
function pfRecordsLabel(section,count){const word=section.record_label||"record";return LoyaProfileValues.formatCount(count)+" "+word+(count===1?"":"s")}
function pfRecordsRender(container,section,actions){
const ui=pfRecordsUi(section.id)
const all=pfRecordsList(section.id)
const readOnly=pfEd.readOnly
actions.innerHTML=(all.length>=6||ui.query?'<div class="pf-search pf-rec-search"><i class="icon icon-search"></i><input type="text" aria-label="Search '+pfEsc(section.label)+'" placeholder="Search '+pfEsc(section.label.toLowerCase())+'..." spellcheck="false" autocomplete="off"></div>':"")+(all.length>1?'<select class="pf-select pf-rec-sort" aria-label="Sort"><option value="name">Sort: Name</option><option value="updated">Sort: Updated</option><option value="source">Sort: Source</option></select>':"")+(!readOnly&&section.id==="hosts"&&pfFormCanImportScan()?'<button type="button" class="pf-button pf-rec-scan"><i class="icon icon-flow-scan"></i><span>Import scan</span></button>':"")+(readOnly?"":'<button type="button" class="pf-button pf-button-primary pf-rec-add"><i class="icon icon-add"></i><span>Add '+pfEsc(section.record_label||"record")+'</span></button>')
const search=actions.querySelector(".pf-rec-search input")
if(search){search.value=ui.query;search.addEventListener("input",()=>{ui.query=search.value;ui.page=0;pfRecordsDraw(container,section)})}
const sort=actions.querySelector(".pf-rec-sort")
if(sort){sort.value=ui.sort;sort.addEventListener("change",()=>{ui.sort=sort.value;pfRecordsDraw(container,section)})}
const add=actions.querySelector(".pf-rec-add")
if(add)add.addEventListener("click",()=>pfRecordsAdd(container,section))
const scan=actions.querySelector(".pf-rec-scan")
if(scan)scan.addEventListener("click",()=>pfFormImportScan())
container.innerHTML='<div class="pf-rec-undo is-hidden" role="status"></div><div class="pf-rec" role="list" aria-label="'+pfEsc(section.label)+'"></div><div class="pf-rec-pager"></div>'
container.addEventListener("keydown",(event)=>{
if(event.ctrlKey&&event.shiftKey&&(event.key==="N"||event.key==="n")&&!readOnly){event.preventDefault();pfRecordsAdd(container,section);return}
if(event.ctrlKey&&event.key==="Enter"){const row=event.target.closest(".pf-rec-row");if(row&&row.classList.contains("is-open")){event.preventDefault();pfRecordsToggle(container,section,row.dataset.record,false);const again=container.querySelector('.pf-rec-row[data-record="'+row.dataset.record+'"] .pf-rec-title');if(again)again.focus()}}
})
pfRecordsDraw(container,section)
}
function pfRecordsDraw(container,section){
const ui=pfRecordsUi(section.id)
const list=container.querySelector(".pf-rec"),pagerBox=container.querySelector(".pf-rec-pager")
if(!list)return
const visible=pfRecordsVisible(section,ui)
if(ui.page===-1){const position=visible.findIndex((record)=>record.id===ui.openId);ui.page=position<0?0:Math.floor(position/ui.size)}
const slice=LoyaPager.slice(visible,ui.page,ui.size)
ui.page=slice.page
const all=pfRecordsList(section.id)
if(!all.length){list.innerHTML='<div class="pf-rec-empty"><i class="icon icon-'+pfShellIcon(section.id)+'"></i><p>No '+pfEsc(section.label.toLowerCase())+' yet.</p>'+(pfEd.readOnly?"":'<div class="pf-rec-empty-actions"><button type="button" class="pf-button pf-button-primary" data-empty="add"><i class="icon icon-add"></i><span>Add '+pfEsc(section.record_label||"record")+'</span></button>'+(section.id==="hosts"&&pfFormCanImportScan()?'<button type="button" class="pf-button" data-empty="scan"><i class="icon icon-flow-scan"></i><span>Import scan</span></button>':"")+'</div>')+'</div>';pagerBox.classList.add("is-hidden");pfRecordsWireList(container,section);return}
if(!visible.length){list.innerHTML='<div class="pf-rec-empty"><p>Nothing matches "'+pfEsc(ui.query)+'".</p><button type="button" class="pf-link" data-empty="clear">Clear search</button></div>'}
else list.innerHTML=slice.rows.map((record)=>pfRecordsRowHtml(section,record,record.id===ui.openId)).join("")
slice.rows.forEach((record)=>{if(record.id===ui.openId)pfRecordsFillOpen(container,section,record)})
pfRecordsWireList(container,section)
pagerBox.classList.toggle("is-hidden",visible.length<=10)
if(visible.length>10){
if(!pagerBox.pager)pagerBox.pager=LoyaPager.create(pagerBox,{sizes:[10,20,50],size:ui.size,onPage:(page)=>{ui.page=page;pfRecordsDraw(container,section)},onSize:(size)=>{ui.size=size;ui.page=0;pfRecordsDraw(container,section)}})
pagerBox.pager.update({page:slice.page,pages:slice.pages,size:ui.size,label:pfRecordsLabel(section,visible.length)})
}
}
function pfRecordsRowHtml(section,record,open){
const doc=pfFormDoc()
const cells=pfRecordSubtitles(doc,pfEd.index,section,record)
const extra=section.id==="hosts"?(()=>{const ports=(doc.ports||[]).filter((port)=>port.host_id===record.id),openPorts=ports.filter((port)=>port.status==="open").length;return '<span class="pf-rec-cell pf-rec-ports">'+(ports.length?openPorts+" open of "+ports.length+" ports":"No ports")+'</span>'})():""
const problem=Array.from(pfEd.errors.keys()).concat(Array.from(pfEd.invalid.keys())).some((key)=>key.indexOf(record.id+"|")===0)
return '<div class="pf-rec-row'+(open?" is-open":"")+(problem?" has-problem":"")+'" data-record="'+pfEsc(record.id)+'" role="listitem"><div class="pf-rec-line"><button type="button" class="pf-rec-toggle" aria-expanded="'+open+'" aria-label="'+(open?"Close":"Open")+'"><i class="icon icon-caret-right"></i></button><button type="button" class="pf-rec-title">'+(problem?'<i class="icon icon-warning"></i>':"")+'<span>'+pfEsc(pfRecordTitle(record,section))+'</span></button>'+cells.map((cell,index)=>'<span class="pf-rec-cell'+(index===2?" pf-rec-cell-third":"")+'">'+pfEsc(cell)+'</span>').join("")+extra+'<span class="pf-rec-src">'+LoyaProfileValues.sourceBadgeHtml(record)+'</span>'+(pfEd.readOnly?"":'<button type="button" class="pf-icon-button pf-rec-dup" aria-label="Duplicate"><i class="icon icon-copy"></i></button><button type="button" class="pf-icon-button pf-rec-del is-danger" aria-label="Delete"><i class="icon icon-trash"></i></button>')+'</div>'+(open?'<div class="pf-rec-open"></div>':"")+'</div>'
}
const PF_LINKS_SHOWN=12
function pfRecordsLinkGroups(references){
const groups=[]
references.forEach((reference)=>{
if(reference.section==="ports")return
const key=reference.section+"."+reference.field
let group=groups.find((item)=>item.key===key)
if(!group){group={key,section:reference.section,label:reference.sectionLabel+", "+reference.fieldLabel,items:[]};groups.push(group)}
group.items.push(reference)
})
groups.forEach((group)=>group.items.sort((a,b)=>a.recordTitle.localeCompare(b.recordTitle)))
return groups
}
function pfRecordsLinksHtml(groups,expanded){
if(!groups.length)return '<p class="pf-rec-links-none">No other record links to this one yet.</p>'
return groups.map((group)=>{
const all=expanded.has(group.key),shown=all?group.items:group.items.slice(0,PF_LINKS_SHOWN),rest=group.items.length-shown.length
return '<div class="pf-rec-links-group"><div class="pf-rec-links-label"><span>'+pfEsc(group.label)+'</span><span class="pf-rec-links-count">'+LoyaProfileValues.formatCount(group.items.length)+'</span></div><div class="pf-rec-links-list">'+shown.map((item)=>'<button type="button" class="pf-rec-link" data-link-section="'+pfEsc(item.section)+'" data-link-record="'+pfEsc(item.recordId)+'" data-link-field="'+pfEsc(item.field)+'"><span>'+pfEsc(item.recordTitle||item.sectionLabel)+'</span><i class="icon icon-arrow-right" aria-hidden="true"></i></button>').join("")+(rest>0?'<button type="button" class="pf-link pf-rec-links-more" data-link-more="'+pfEsc(group.key)+'">Show all '+LoyaProfileValues.formatCount(group.items.length)+'</button>':"")+'</div></div>'
}).join("")
}
function pfRecordsLinksRender(box,section,record){
if(!box)return
if(!pfRefFields(pfEd.index,section.id).length){box.classList.add("is-hidden");return}
const groups=pfRecordsLinkGroups(pfReferences(pfFormDoc(),pfEd.index,section.id,record.id)),expanded=new Set()
const total=groups.reduce((sum,group)=>sum+group.items.length,0)
const draw=()=>{box.innerHTML='<h3 class="pf-rec-links-title"><i class="icon icon-link" aria-hidden="true"></i><span>Linked from</span><span class="pf-rec-links-count">'+LoyaProfileValues.formatCount(total)+'</span></h3>'+pfRecordsLinksHtml(groups,expanded)}
draw()
box.onclick=(event)=>{
const more=event.target.closest("[data-link-more]")
if(more){expanded.add(more.dataset.linkMore);draw();return}
const link=event.target.closest(".pf-rec-link")
if(link)pfShellJump({sectionId:link.dataset.linkSection,recordId:link.dataset.linkRecord,fieldId:link.dataset.linkField})
}
}
function pfRecordsFillOpen(container,section,record){
const box=container.querySelector('.pf-rec-row[data-record="'+record.id+'"] .pf-rec-open')
if(!box)return
box.innerHTML='<div class="pf-rec-fields"></div><div class="pf-rec-links"></div><div class="pf-rec-extra"></div>'+(section.id==="hosts"?'<div class="pf-rec-host-ports"></div>':"")+'<div class="pf-rec-open-foot"><span class="pf-rec-meta"></span>'+(section.id==="hosts"&&typeof LoyaSshConnections!=="undefined"?'<button type="button" class="pf-button pf-rec-ssh" title="Open a new SSH connection filled with this host"><i class="icon icon-command-line"></i><span>Connect over SSH</span></button>':"")+'<button type="button" class="pf-button pf-rec-close">Done</button></div>'
pfFieldsRenderGrid(box.querySelector(".pf-rec-fields"),section,record.id,{onChange:()=>pfRecordsRefreshLine(container,section,record.id)})
pfRecordsLinksRender(box.querySelector(".pf-rec-links"),section,record)
const extraBox=box.querySelector(".pf-rec-extra")
pfExtraEditor(extraBox,()=>pfFindRecord(pfFormDoc(),section.id,record.id).extra||[],(next)=>{const current=pfFindRecord(pfFormDoc(),section.id,record.id);current.extra=next;current.updated_at=LoyaProfileValues.nowIso();pfFormChanged()},{title:"Additional fields",compact:true})
const ports=box.querySelector(".pf-rec-host-ports")
if(ports)pfPortsRender(ports,{hostId:record.id,hostLabel:pfRecordTitle(record,section),embedded:true})
box.querySelector(".pf-rec-meta").textContent=[record.created_at?"Added "+LoyaProfileValues.formatDate(record.created_at):"",record.updated_at&&record.updated_at!==record.created_at?"updated "+LoyaProfileValues.formatDate(record.updated_at):""].filter(Boolean).join(", ")
box.querySelector(".pf-rec-close").addEventListener("click",()=>pfRecordsToggle(container,section,record.id,false))
const sshButton=box.querySelector(".pf-rec-ssh")
if(sshButton)sshButton.addEventListener("click",()=>{const current=pfFindRecord(pfFormDoc(),section.id,record.id)||record;LoyaSshConnections.fromRecord(pfEd.targetId||"",(pfEd.view&&pfEd.view.name)||"",current,pfRecordTitle(current,section))})
}
function pfRecordsRefreshLine(container,section,recordId){
const row=container.querySelector('.pf-rec-row[data-record="'+recordId+'"]')
const record=pfFindRecord(pfFormDoc(),section.id,recordId)
if(!row||!record)return
const holder=document.createElement("div")
holder.innerHTML=pfRecordsRowHtml(section,record,false)
const line=holder.querySelector(".pf-rec-line")
row.replaceChild(line,row.querySelector(".pf-rec-line"))
line.querySelector(".pf-rec-toggle").setAttribute("aria-expanded","true")
line.querySelector(".pf-rec-toggle").setAttribute("aria-label","Close")
}
function pfRecordsWireList(container,section){
const list=container.querySelector(".pf-rec")
list.onclick=(event)=>{
const empty=event.target.closest("[data-empty]")
if(empty){if(empty.dataset.empty==="add")pfRecordsAdd(container,section);else if(empty.dataset.empty==="scan")pfFormImportScan();else{pfRecordsUi(section.id).query="";pfShellRenderBody()}return}
const row=event.target.closest(".pf-rec-row")
if(!row||event.target.closest(".pf-rec-open"))return
const id=row.dataset.record
if(event.target.closest(".pf-rec-dup")){pfRecordsDuplicate(container,section,id);return}
if(event.target.closest(".pf-rec-del")){pfRecordsDelete(container,section,id);return}
const badge=event.target.closest("[data-src]")
if(badge){const record=pfFindRecord(pfFormDoc(),section.id,id);if(record)LoyaProfileValues.sourcePopover(badge,Object.assign({value:pfRecordTitle(record,section)},record),{});return}
if(event.target.closest(".pf-rec-toggle,.pf-rec-title,.pf-rec-cell"))pfRecordsToggle(container,section,id,!row.classList.contains("is-open"))
}
}
function pfRecordsToggle(container,section,recordId,open){
const ui=pfRecordsUi(section.id)
if(ui.openId&&ui.openId!==recordId||!open)pfRecordsDropEmpty(section,ui.openId)
ui.openId=open?recordId:""
pfRecordsDraw(container,section)
pfShellRenderRail()
if(open){const row=container.querySelector('.pf-rec-row[data-record="'+recordId+'"]');if(row&&row.scrollIntoView)row.scrollIntoView({block:"nearest"})}
}
function pfRecordsDropEmpty(section,recordId){
if(!recordId)return
const ui=pfRecordsUi(section.id)
const position=ui.newIds.indexOf(recordId)
if(position<0)return
ui.newIds.splice(position,1)
const record=pfFindRecord(pfFormDoc(),section.id,recordId)
if(record&&pfRecordIsEmpty(record)){pfRemoveRecord(pfFormDoc(),pfEd.index,section.id,recordId);pfFormChanged()}
}
function pfRecordsAdd(container,section){
if(pfEd.readOnly)return
const max=Number(section.max_records)||2000
if(pfRecordsList(section.id).length>=max){pfFormNotify("This section holds at most "+LoyaProfileValues.formatCount(max)+" records","error");return}
const ui=pfRecordsUi(section.id)
pfRecordsDropEmpty(section,ui.openId)
const record=pfNewRecord("manual")
const doc=pfFormDoc()
doc.records[section.id]=[record].concat(doc.records[section.id]||[])
ui.newIds.push(record.id)
ui.openId=record.id
ui.page=0
pfFormChanged()
pfRecordsDraw(container,section)
const title=container.querySelector('.pf-rec-row[data-record="'+record.id+'"] .pf-field[data-field="'+section.id+"."+section.title_field+'"] input')
const first=title||container.querySelector('.pf-rec-row[data-record="'+record.id+'"] .pf-rec-open input')
if(first)first.focus()
}
function pfRecordsDuplicate(container,section,recordId){
const doc=pfFormDoc(),list=doc.records[section.id]||[],position=list.findIndex((record)=>record.id===recordId)
if(position<0)return
const copy=pfDuplicateRecord(list[position],section)
list.splice(position+1,0,copy)
const ui=pfRecordsUi(section.id)
ui.openId=copy.id
ui.page=-1
pfFormChanged()
pfRecordsDraw(container,section)
}
function pfRecordsDelete(container,section,recordId){
const doc=pfFormDoc(),record=pfFindRecord(doc,section.id,recordId)
if(!record)return
const refs=pfReferences(doc,pfEd.index,section.id,recordId)
const title=pfRecordTitle(record,section)
const finish=()=>{
const removed=pfRemoveRecord(pfFormDoc(),pfEd.index,section.id,recordId)
const ui=pfRecordsUi(section.id)
if(ui.openId===recordId)ui.openId=""
ui.newIds=ui.newIds.filter((id)=>id!==recordId)
pfFormChanged()
pfRecordsDraw(container,section)
if(!refs.length&&removed)pfRecordsUndo(container,section,removed,title)
}
if(!refs.length){finish();return}
const items=refs.slice(0,10).map((ref)=>'<li>'+pfEsc(ref.sectionLabel+(ref.recordTitle?", "+ref.recordTitle:"")+": "+ref.fieldLabel)+'</li>').join("")+(refs.length>10?'<li>and '+(refs.length-10)+' more</li>':"")
appConfirm("Delete \""+title+"\"?",{okLabel:"Delete and clear links",danger:true,wide:true,bodyHtml:'<p class="pf-confirm-text">Other places link to it. The links are cleared'+(section.id==="hosts"?" and its ports stay on the profile without a host":"")+'.</p><ul class="pf-confirm-list">'+items+'</ul>'}).then((yes)=>{if(yes)finish()})
}
function pfRecordsUndo(container,section,removed,title){
const ui=pfRecordsUi(section.id)
if(ui.undo&&ui.undo.timer)clearTimeout(ui.undo.timer)
const bar=container.querySelector(".pf-rec-undo")
if(!bar)return
bar.innerHTML='<i class="icon icon-trash"></i><span></span><button type="button" class="pf-link">Undo</button>'
bar.querySelector("span").textContent="\""+title+"\" removed"
bar.classList.remove("is-hidden")
const hide=()=>{bar.classList.add("is-hidden");ui.undo=null}
ui.undo={timer:setTimeout(hide,6000)}
bar.querySelector("button").addEventListener("click",()=>{
clearTimeout(ui.undo&&ui.undo.timer)
hide()
const doc=pfFormDoc(),list=(doc.records[section.id]=doc.records[section.id]||[])
list.splice(Math.min(removed.position,list.length),0,removed.record)
pfFormChanged()
pfRecordsDraw(container,section)
})
}
