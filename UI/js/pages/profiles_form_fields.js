let pfFieldCounter=0
const PF_SCALAR_INPUTS=["text","url","email","number","date"]
function pfFieldDomId(){pfFieldCounter+=1;return "pfField"+pfFieldCounter}
function pfFieldSame(a,b){return JSON.stringify(a===undefined?null:a)===JSON.stringify(b===undefined?null:b)}
function pfFieldTitleOf(sectionId){const section=pfEd.index.sections.get(sectionId);return section?section.title_field:""}
function pfFieldsRenderGrid(container,section,recordId,options){
const settings=options||{}
const doc=pfFormDoc()
const fields=section.fields.filter((field)=>!pfEd.onlyFilled||pfIsFilled(pfGetValue(doc,section.id,field.id,recordId))||field.id===section.title_field&&recordId)
if(!fields.length){container.innerHTML='<p class="pf-empty-line">'+(pfEd.onlyFilled?"No filled fields here. Turn off Only filled to see every field.":"This section has no fields.")+'</p>';return}
const groups=[]
fields.forEach((field)=>{const name=field.group||"";let group=groups.find((item)=>item.name===name);if(!group){group={name,fields:[]};groups.push(group)}group.fields.push(field)})
container.replaceChildren()
groups.forEach((group,position)=>{
const grid=document.createElement("div")
grid.className="pf-grid"
group.fields.forEach((field)=>grid.appendChild(pfRenderField(field,{sectionId:section.id,recordId:recordId||"",onChange:settings.onChange})))
if(!group.name){container.appendChild(grid);return}
const key=(recordId||"")+"|"+section.id+"|"+group.name
const open=pfEd.recordsUi.groups&&key in pfEd.recordsUi.groups?pfEd.recordsUi.groups[key]:position===0
const box=document.createElement("div")
box.className="pf-group"+(open?" is-open":"")
box.innerHTML='<button type="button" class="pf-group-head" aria-expanded="'+open+'"><i class="icon icon-caret-right"></i><span>'+pfEsc(group.name)+'</span><span class="pf-group-count">'+group.fields.filter((field)=>pfIsFilled(pfGetValue(doc,section.id,field.id,recordId))).length+' of '+group.fields.length+'</span></button>'
box.appendChild(grid)
box.querySelector(".pf-group-head").addEventListener("click",(event)=>{const now=!box.classList.contains("is-open");box.classList.toggle("is-open",now);event.currentTarget.setAttribute("aria-expanded",String(now));pfEd.recordsUi.groups=Object.assign({},pfEd.recordsUi.groups||{},{[key]:now})})
container.appendChild(box)
})
}
function pfFieldMessage(path,recordId){const key=pfErrorKey(path,recordId);return pfEd.invalid.get(key)||pfEd.errors.get(key)||""}
function pfRenderField(field,ctx){
const path=ctx.sectionId+"."+field.id,recordId=ctx.recordId||""
const doc=pfFormDoc(),value=pfGetValue(doc,ctx.sectionId,field.id,recordId)
const readOnly=pfEd.readOnly
const after=(next)=>{pfSetValue(pfFormDoc(),ctx.sectionId,field.id,next,recordId);pfFieldRefresh(wrap,field,ctx);pfFormChanged({path,recordId});if(typeof ctx.onChange==="function")ctx.onChange(field,next)}
let wrap
if(LoyaProfileValues.isListType(field.type)){
const host=document.createElement("div")
const api=LoyaProfileValues.mountBulkField(host,{label:field.label,type:field.type,path,field,elements:field.elements,disabled:readOnly,placeholder:field.placeholder||"",title:pfFormTargetName()},Array.isArray(value)?value:[],(next,meta)=>{if(meta&&meta.bulk)pfFormLogBulk(meta.bulk);after(next)})
wrap=api.element
wrap.dataset.record=recordId
const problem=pfFieldMessage(path,recordId)
if(problem)api.setMessage(problem,"error")
wrap.classList.toggle("is-changed",!pfFieldSame(value,pfGetValue(pfFormSavedDoc(),ctx.sectionId,field.id,recordId)))
return wrap
}
wrap=document.createElement("div")
const domId=pfFieldDomId()
const required=!!(field.required||(recordId&&field.id===pfFieldTitleOf(ctx.sectionId)))
wrap.className="pf-field"+(field.wide||field.type==="textarea"||field.type==="multi_select"||field.type==="record_ref_list"?" is-wide":"")
wrap.dataset.field=path
wrap.dataset.record=recordId
wrap.dataset.kind=field.type
wrap.innerHTML='<div class="pf-field-head"><label class="pf-field-label" for="'+domId+'">'+pfEsc(field.label)+'</label>'+(required?'<span class="pf-field-need" aria-hidden="true">*</span>':"")+LoyaProfileValues.elementChipsHtml(field.elements)+'<span class="pf-field-src"></span></div><div class="pf-field-control"></div><p class="pf-field-message" id="'+domId+'Message" role="alert"></p>'+(field.help?'<p class="pf-field-help">'+pfEsc(field.help)+'</p>':"")
const control=wrap.querySelector(".pf-field-control")
if(PF_SCALAR_INPUTS.indexOf(field.type)>=0)pfFieldScalar(control,field,ctx,domId,after)
else if(field.type==="textarea")pfFieldTextarea(control,field,ctx,domId,after)
else if(field.type==="select")pfFieldSelect(control,field,ctx,domId,after)
else if(field.type==="multi_select")pfFieldMulti(control,field,ctx,domId,after)
else if(field.type==="record_ref"||field.type==="record_ref_list")pfFieldRef(control,field,ctx,domId,after)
else control.innerHTML='<input type="text" class="pf-input" id="'+domId+'" disabled value="'+pfEsc(pfEntryValues(value).join(", "))+'">'
wrap.querySelector(".pf-field-src").addEventListener("click",(event)=>{const badge=event.target.closest("[data-src]");if(badge)pfFieldSourcePopover(badge,field,ctx,after)})
pfFieldRefresh(wrap,field,ctx)
if(typeof profileOsPathsAttach==="function")profileOsPathsAttach(wrap,field)
return wrap
}
function pfFieldRefresh(wrap,field,ctx){
const recordId=ctx.recordId||"",path=ctx.sectionId+"."+field.id
const value=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId),saved=pfGetValue(pfFormSavedDoc(),ctx.sectionId,field.id,recordId)
wrap.classList.toggle("is-filled",pfIsFilled(value))
wrap.classList.toggle("is-changed",!pfFieldSame(value,saved))
wrap.classList.toggle("is-disabled",pfEd.readOnly)
if(pfEd.readOnly)wrap.setAttribute("aria-disabled","true")
if(LoyaProfileValues.isListType(field.type))return
const single=value&&!Array.isArray(value)&&typeof value==="object"?value:null
wrap.classList.toggle("is-imported",!!single&&LoyaProfileValues.isImported(single))
const src=wrap.querySelector(".pf-field-src")
if(src)src.innerHTML=single&&field.type!=="record_ref"?LoyaProfileValues.sourceBadgeHtml(single):""
const problem=pfFieldMessage(path,recordId)
let warning=""
if(!problem&&field.type==="date"&&single&&pfIsExpiryField(field)&&pfIsPast(single.value))warning="Expired"
if(!problem&&field.type==="record_ref"&&single&&!pfFindRecord(pfFormDoc(),field.ref,single.value))warning="Missing record, clear this link"
const message=wrap.querySelector(".pf-field-message")
if(message&&!wrap.classList.contains("is-typing"))message.textContent=problem||warning||(single&&single.unchecked?"Kept as it was before 3.0.0, not validated":"")
wrap.classList.toggle("is-invalid",!!problem)
wrap.classList.toggle("has-warning",!problem&&!!warning)
}
function pfFieldSourcePopover(anchor,field,ctx,after){
const recordId=ctx.recordId||""
const value=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId),saved=pfGetValue(pfFormSavedDoc(),ctx.sectionId,field.id,recordId)
if(!value||Array.isArray(value))return
const canRevert=!pfEd.readOnly&&!pfFieldSame(value,saved)
LoyaProfileValues.sourcePopover(anchor,value,{revertLabel:saved?"Revert to saved":"Clear",onRevert:canRevert?()=>{after(saved===undefined?undefined:pfClone(saved));pfFieldRerender(anchor,field,ctx)}:null,onRemove:pfEd.readOnly?null:()=>{after(undefined);pfFieldRerender(anchor,field,ctx)},rows:saved&&!pfFieldSame(value,saved)?[["Saved value",pfEntryValues(saved).join(", ")]]:[]})
}
function pfFieldRerender(anchor,field,ctx){const wrap=anchor.closest?anchor.closest(".pf-field"):null;if(!wrap||!wrap.parentNode)return;const next=pfRenderField(field,ctx);wrap.parentNode.replaceChild(next,wrap)}
function pfFieldScalar(control,field,ctx,domId,after){
const recordId=ctx.recordId||"",path=ctx.sectionId+"."+field.id
const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
const placeholders={date:"YYYY-MM-DD",url:"https://example.com",email:"name@example.com",number:"0"}
control.innerHTML='<input type="text" class="pf-input'+(field.type==="number"?" pf-input-number":"")+(["url","email","date","number"].indexOf(field.type)>=0?" is-mono":"")+'" id="'+domId+'" autocomplete="off" spellcheck="false"'+(field.type==="number"?' inputmode="numeric"':"")+' aria-describedby="'+domId+'Message" placeholder="'+pfEsc(field.placeholder||placeholders[field.type]||"")+'"'+(field.max&&field.type==="text"?' maxlength="'+Number(field.max)+'"':"")+'>'+(field.type==="url"?'<button type="button" class="pf-icon-button pf-field-open" aria-label="Open link"><i class="icon icon-link"></i></button>':"")
const input=control.querySelector("input")
input.value=current&&typeof current==="object"&&!Array.isArray(current)?String(current.value):""
input.disabled=pfEd.readOnly
const wrapOf=()=>input.closest(".pf-field")
const commit=(strict)=>{
const raw=input.value
const existing=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
if(!raw.trim()){pfFormSetInvalid(path,recordId,"");if(existing!==undefined)after(undefined);else pfFieldRefresh(wrapOf(),field,ctx);return}
const result=LoyaProfileValues.normalize(field.type,raw,field)
if(!result.ok){if(strict){pfFormSetInvalid(path,recordId,result.error);pfFieldRefresh(wrapOf(),field,ctx)}return}
pfFormSetInvalid(path,recordId,"")
const next=pfScalarEntry(existing,result.value,"manual")
if(strict&&String(result.value)!==raw)input.value=String(result.value)
if(next!==existing)after(next)
else pfFieldRefresh(wrapOf(),field,ctx)
if(strict&&result.warning){const message=wrapOf().querySelector(".pf-field-message");message.textContent=result.warning;wrapOf().classList.add("has-warning")}
}
input.addEventListener("input",()=>{const wrap=wrapOf();wrap.classList.add("is-typing");if(wrap.classList.contains("is-invalid")){wrap.classList.remove("is-invalid");wrap.querySelector(".pf-field-message").textContent=""}commit(false)})
input.addEventListener("blur",()=>{wrapOf().classList.remove("is-typing");commit(true)})
input.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();commit(true)}})
const open=control.querySelector(".pf-field-open")
if(open)open.addEventListener("click",()=>{const value=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId);if(value&&value.value)pfFormCall("notes.open_url",[String(value.value)]).catch(()=>pfFormNotify("Could not open the link","error"))})
}
function pfFieldTextarea(control,field,ctx,domId,after){
control.classList.add("is-stacked")
const recordId=ctx.recordId||"",current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
control.innerHTML='<textarea class="pf-textarea" id="'+domId+'" spellcheck="false" aria-describedby="'+domId+'Message" placeholder="'+pfEsc(field.placeholder||"")+'"></textarea>'+(pfEd.readOnly?"":'<button type="button" class="pf-link pf-field-append"><i class="icon icon-flow-file-in"></i><span>Append text file</span></button><input type="file" class="pf-hidden-file" accept=".txt,.md,.log,.csv" tabindex="-1" aria-hidden="true">')
const area=control.querySelector("textarea")
area.value=current&&typeof current==="object"?String(current.value):""
area.disabled=pfEd.readOnly
const size=()=>{for(let rows=3;rows<=12;rows++)area.classList.remove("rows-"+rows);area.classList.add("rows-"+pfTextareaRows(area.value))}
size()
const commit=()=>{
const existing=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
if(!area.value.trim()){if(existing!==undefined)after(undefined);return}
const result=LoyaProfileValues.normalize("textarea",area.value,field)
pfFormSetInvalid(ctx.sectionId+"."+field.id,recordId,result.ok?"":result.error)
if(!result.ok){pfFieldRefresh(area.closest(".pf-field"),field,ctx);return}
const next=pfScalarEntry(existing,result.value,"manual")
if(next!==existing)after(next)
}
area.addEventListener("input",()=>{size();commit()})
const append=control.querySelector(".pf-field-append"),file=control.querySelector(".pf-hidden-file")
if(append){
append.addEventListener("click",()=>file.click())
file.addEventListener("change",()=>{const chosen=file.files&&file.files[0];file.value="";if(!chosen)return;if(chosen.size>1024*1024){pfFormNotify("The file is larger than 1 MB","error");return}const reader=new FileReader();reader.onload=()=>{area.value=(area.value?area.value.replace(/\s+$/,"")+"\n":"")+String(reader.result||"");size();commit()};reader.onerror=()=>pfFormNotify("Could not read the file","error");reader.readAsText(chosen)})
}
}
function pfFieldSelect(control,field,ctx,domId,after){
const recordId=ctx.recordId||"",current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
const options=(field.options||[]).slice(),value=current&&typeof current==="object"?String(current.value):""
if(value&&options.indexOf(value)<0)options.push(value)
control.innerHTML='<select class="pf-select" id="'+domId+'" aria-describedby="'+domId+'Message"><option value="">Not set</option>'+options.map((option)=>'<option value="'+pfEsc(option)+'">'+pfEsc(option)+'</option>').join("")+'</select>'
const select=control.querySelector("select")
select.value=value
select.disabled=pfEd.readOnly
select.addEventListener("change",()=>{const existing=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId);after(select.value?pfScalarEntry(existing,select.value,"manual"):undefined)})
}
function pfFieldMulti(control,field,ctx,domId,after){
const recordId=ctx.recordId||""
const render=()=>{
const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
const chosen=pfEntryValues(current).map(String)
const options=(field.options||[]).slice()
chosen.forEach((option)=>{if(options.indexOf(option)<0)options.push(option)})
control.innerHTML='<div class="pf-optchips" role="group" id="'+domId+'" aria-label="'+pfEsc(field.label)+'">'+options.map((option)=>'<button type="button" class="pf-optchip'+(chosen.indexOf(option)>=0?" is-on":"")+'" aria-pressed="'+(chosen.indexOf(option)>=0)+'" data-option="'+pfEsc(option)+'"'+(pfEd.readOnly?" disabled":"")+'><i class="icon icon-check"></i><span>'+pfEsc(option)+'</span></button>').join("")+'</div>'
}
render()
control.addEventListener("click",(event)=>{
const chip=event.target.closest("[data-option]")
if(!chip||pfEd.readOnly)return
const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
const list=Array.isArray(current)?current.slice():[]
const option=chip.dataset.option,position=list.findIndex((entry)=>String(entry.value)===option)
if(position>=0)list.splice(position,1)
else list.push(LoyaProfileValues.newEntry(option,"manual"))
after(list)
render()
const again=control.querySelector('[data-option="'+option.replace(/"/g,'\\"')+'"]')
if(again)again.focus()
})
}
function pfFieldRefRecords(field){const section=pfEd.index.sections.get(field.ref);return {section,records:((pfFormDoc().records||{})[field.ref]||[])}}
function pfFieldRef(control,field,ctx,domId,after){
const recordId=ctx.recordId||"",multi=field.type==="record_ref_list"
const render=()=>{
const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
const ids=pfEntryValues(current).map(String)
const {section}=pfFieldRefRecords(field)
const chip=(id)=>{const record=pfFindRecord(pfFormDoc(),field.ref,id);return '<span class="pf-ref-chip'+(record?"":" is-missing")+'" data-id="'+pfEsc(id)+'"><button type="button" class="pf-ref-go"'+(record?"":" disabled")+'><i class="icon icon-'+pfShellIcon(field.ref)+'"></i><span>'+pfEsc(record?pfRecordTitle(record,section):"Missing record")+'</span></button>'+(pfEd.readOnly?"":'<button type="button" class="pf-ref-clear" aria-label="Remove link"><i class="icon icon-close"></i></button>')+'</span>'}
const showTrigger=!pfEd.readOnly&&(multi||!ids.length)
control.innerHTML='<div class="pf-ref">'+ids.map(chip).join("")+(showTrigger?'<button type="button" class="pf-ref-trigger" id="'+domId+'" aria-haspopup="dialog"><span>'+(multi&&ids.length?"Add":"Choose "+pfEsc(section?(section.record_label||section.label):"record"))+'</span><i class="icon icon-arrow-down"></i></button>':"")+(!ids.length&&pfEd.readOnly?'<span class="pf-ref-empty">Not set</span>':"")+'</div>'
}
render()
control.addEventListener("click",(event)=>{
const chip=event.target.closest(".pf-ref-chip")
if(event.target.closest(".pf-ref-clear")&&chip){const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId);if(multi){const list=(current||[]).filter((entry)=>String(entry.value)!==chip.dataset.id);after(list)}else after(undefined);render();return}
if(event.target.closest(".pf-ref-go")&&chip){pfEd.recordsUi[field.ref]=Object.assign({},pfEd.recordsUi[field.ref]||{},{openId:chip.dataset.id,query:"",page:-1});pfFormGoSection(field.ref);return}
const trigger=event.target.closest(".pf-ref-trigger")
if(trigger)pfFieldRefPopover(trigger,field,ctx,after,render)
})
}
function pfFieldRefPopover(anchor,field,ctx,after,render){
const multi=field.type==="record_ref_list",recordId=ctx.recordId||""
const {section,records}=pfFieldRefRecords(field)
const box=document.createElement("div")
box.className="pf-ref-pop"
box.innerHTML='<div class="pf-search"><i class="icon icon-search"></i><input type="text" aria-label="Search '+pfEsc(section?section.label:"records")+'" placeholder="Search or type a new name" spellcheck="false" autocomplete="off"></div><div class="pf-ref-results" role="listbox"></div>'
const input=box.querySelector("input"),results=box.querySelector(".pf-ref-results")
let active=0,rows=[]
const draw=()=>{
const query=input.value.trim().toLowerCase()
const current=pfEntryValues(pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)).map(String)
rows=records.filter((record)=>record.id!==recordId&&current.indexOf(record.id)<0&&(!query||pfRecordTitle(record,section).toLowerCase().indexOf(query)>=0)).slice(0,8).map((record)=>({id:record.id,label:pfRecordTitle(record,section)}))
if(input.value.trim()&&section&&section.repeatable&&!records.some((record)=>pfRecordTitle(record,section).toLowerCase()===query))rows.push({create:input.value.trim(),label:"Create \""+input.value.trim()+"\""})
active=Math.min(active,Math.max(0,rows.length-1))
results.innerHTML=rows.length?rows.map((row,index)=>'<button type="button" class="pf-ref-option'+(index===active?" is-active":"")+(row.create?" is-create":"")+'" role="option" data-index="'+index+'"><i class="icon icon-'+(row.create?"add":pfShellIcon(field.ref))+'"></i><span>'+pfEsc(row.label)+'</span></button>').join(""):'<p class="pf-ref-none">'+(records.length?"No match":"No "+pfEsc(section?section.label.toLowerCase():"records")+" yet. Type a name to create one.")+'</p>'
}
const pick=(row)=>{
if(!row)return
let id=row.id
if(row.create){const record=pfNewRecord("manual");if(section&&section.title_field)record.fields[section.title_field]=LoyaProfileValues.newEntry(row.create,"manual");const doc=pfFormDoc();doc.records[field.ref]=(doc.records[field.ref]||[]).concat([record]);id=record.id}
const current=pfGetValue(pfFormDoc(),ctx.sectionId,field.id,recordId)
if(multi)after((Array.isArray(current)?current:[]).concat([LoyaProfileValues.newEntry(id,"manual")]))
else after(pfScalarEntry(current,id,"manual"))
pop.close()
render()
}
const pop=LoyaProfileValues.openPopover(anchor,box,{className:"pf-ref-popover",label:"Choose a record",initialFocus:"input"})
input.addEventListener("input",()=>{active=0;draw();pop.place()})
input.addEventListener("keydown",(event)=>{if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();if(rows.length){active=(active+(event.key==="ArrowDown"?1:-1)+rows.length)%rows.length;draw()}}else if(event.key==="Enter"){event.preventDefault();pick(rows[active])}})
results.addEventListener("click",(event)=>{const option=event.target.closest("[data-index]");if(option)pick(rows[Number(option.dataset.index)])})
draw()
pop.place()
}
