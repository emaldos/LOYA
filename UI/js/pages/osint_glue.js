function osgCall(method,args){return typeof bridgeCall==="function"?bridgeCall("osintGlue."+method,args||[]):Promise.reject(new Error("bridge missing"))}
function osgMenuItems(refs,entity,many){return ogcMenuItems(refs,entity,many)}
function osgMenuPick(id,refs,ref){
if(!ogcIsAction(id))return false
if(id==="glue-finding")osgFindingDialog(refs)
if(id==="glue-note")osgNoteDialog(refs)
if(id==="glue-element")osgElementDialog(ref)
if(id==="glue-footprint")osgFootprintDialog()
return true
}
function osgError(node,text){
node.textContent=text||""
node.classList.toggle("is-hidden",!text)
}
function osgItemsList(items,limit){
const list=osvEl("ul","osg-items")
const rows=(Array.isArray(items)?items:[]).map(ogcItemLine)
rows.slice(0,limit).forEach((row)=>{
const item=osvEl("li","osg-item")
item.appendChild(osvEl("span","osg-item-type",row.type))
item.appendChild(osvEl("span","osg-item-label",row.label))
if(row.detail)item.appendChild(osvEl("span","osg-item-detail",row.detail))
if(row.personal)item.appendChild(osvEl("span","osg-chip","Personal",{title:"Personal data, masked"}))
list.appendChild(item)
})
if(rows.length>limit)list.appendChild(osvEl("li","osg-item osg-item-more","and "+(rows.length-limit)+" more"))
return list
}
function osgChooser(label,placeholder,rowsOf,render){
const box=osvEl("div","osg-chooser")
const search=osvEl("input","pf-input","",{type:"search",placeholder,autocomplete:"off","aria-label":placeholder})
const list=osvEl("div","osg-chooser-list","",{role:"listbox","aria-label":label})
const count=osvEl("p","osg-chooser-count","")
let chosen=""
const draw=()=>{
osvClear(list)
const found=rowsOf(search.value)
if(!found.rows.length)list.appendChild(osvEl("p","osg-chooser-none","Nothing matches"))
found.rows.forEach((row)=>{
const key=String(row.id)
const button=osvEl("button","osg-chooser-row"+(key===chosen?" is-on":""),"",{type:"button",role:"option","aria-selected":String(key===chosen),"data-choose":key})
render(button,row)
list.appendChild(button)
})
count.textContent=found.total>found.rows.length?"Showing "+found.rows.length+" of "+found.total+". Type to narrow the list.":""
}
search.addEventListener("input",draw)
list.addEventListener("click",(event)=>{const button=event.target.closest("[data-choose]");if(!button)return;chosen=button.dataset.choose;draw();if(typeof box.onChoose==="function")box.onChoose(chosen)})
box.append(search,list,count)
return {node:box,input:search,value:()=>chosen,set:(value)=>{chosen=String(value||"");draw()},draw,box}
}
function osgLoading(body,text){
osvClear(body)
body.appendChild(osvEl("p","osv-form-text",text))
}
function osgFindingDialog(refs){
const clean=ogcRefs(refs)
if(!clean.length||typeof LoyaProfileCard==="undefined")return null
const targetId=osvState.targetId
const body=osvEl("div","osv-form osg-form")
osgLoading(body,"Loading reports and templates...")
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
let chooser=null,template=null,title=null
const card=LoyaProfileCard.open({title:"Add to finding",subtitle:ogcPlural(clean.length,"entity","entities")+" selected",icon:"report",size:"md",className:"osg-card",body,actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Create finding draft",kind:"primary",disabled:true}],onAction:(id,opened)=>{
if(id!=="save")return
const payload=ogcFindingPayload(targetId,clean,chooser?chooser.value():0,template?template.value:"",title?title.value:"")
if(!payload.ok){osgError(error,payload.error);return false}
opened.setBusy(true)
osgCall("add_to_finding",payload.args).then((result)=>{opened.close("api");osvToast(ogcResultText("finding",result));osvReload(true)}).catch((failure)=>{opened.setBusy(false);osgError(error,oscErrorText(failure,"The finding could not be created"))})
return false
}})
osgCall("finding_options",[targetId,clean]).then((options)=>{
osvClear(body)
body.appendChild(osvEl("p","osv-form-text","A finding draft is created in the report you choose. The selected entities are listed in its description and the raw output kept at import is attached as evidence."))
body.appendChild(osgItemsList(options.items,8))
const note=ogcModeText("masked",Number(options.personal)||0)
if(note)body.appendChild(osvEl("p","osg-note",note+" The report setting for OSINT personal data decides what the finding prints."))
const templates=ogcTemplates(options.templates)
template=osvEl("select","pf-select","",{"aria-label":"Finding template"})
template.appendChild(osvEl("option","","No template (empty finding)",{value:""}))
templates.rows.forEach((row)=>template.appendChild(osvEl("option","",row.title+" ("+row.severity+")",{value:row.uid})))
template.value=templates.chosen
body.appendChild(osvField("Template",template,"From the findings library, category OSINT"))
title=osvEl("input","pf-input","",{type:"text",maxlength:"200",placeholder:"Keep the title of the template",autocomplete:"off"})
body.appendChild(osvField("Title (optional)",title))
const reports=Array.isArray(options.reports)?options.reports:[]
if(!reports.length){body.appendChild(osvEl("p","osv-form-error","There is no report yet. Create one in Reporting first."));return}
chooser=osgChooser("Reports","Find a report...",(query)=>ogcReports(reports,query),(button,row)=>{
button.appendChild(osvEl("span","osg-chooser-label",row.title))
button.appendChild(osvEl("span","osg-chooser-meta",row.linked?"same project, "+row.status:row.status))
})
chooser.box.onChoose=()=>{osgError(error,"");card.setAction("save",{disabled:false})}
body.appendChild(osvField("Report",chooser.node))
body.appendChild(error)
const first=ogcDefaultReport(reports)
chooser.set(first?String(first):"")
if(first)card.setAction("save",{disabled:false})
}).catch((failure)=>{osvClear(body);body.appendChild(osvEl("p","osv-form-error",oscErrorText(failure,"The options could not be loaded")))})
return card
}
function osgNoteDialog(refs){
const clean=ogcRefs(refs)
if(!clean.length||typeof LoyaProfileCard==="undefined")return null
const targetId=osvState.targetId
const body=osvEl("div","osv-form osg-form")
osgLoading(body,"Loading notes...")
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
let chooser=null
const card=LoyaProfileCard.open({title:"Add to note",subtitle:ogcPlural(clean.length,"entity","entities")+" selected",icon:"edit",size:"md",className:"osg-card",body,actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Add to note",kind:"primary",disabled:true}],onAction:(id,opened)=>{
if(id!=="save")return
const payload=ogcNotePayload(targetId,clean,chooser?chooser.value():0)
if(!payload.ok){osgError(error,payload.error);return false}
opened.setBusy(true)
osgCall("add_to_note",payload.args).then((result)=>{opened.close("api");osvToast(ogcResultText("note",result))}).catch((failure)=>{opened.setBusy(false);osgError(error,oscErrorText(failure,"The note could not be changed"))})
return false
}})
osgCall("note_options",[targetId,clean]).then((options)=>{
osvClear(body)
const block=ogcPreviewLines(options.block)
body.appendChild(osvEl("p","osv-form-text","This block is added to the end of the note you choose, and the note is linked to the profile."))
const preview=osvEl("div","osg-preview","",{"aria-label":"Preview of the block"})
preview.appendChild(osvEl("p","osg-preview-head",block.head))
const lines=osvEl("ul","osg-preview-lines")
block.lines.forEach((line)=>lines.appendChild(osvEl("li","",line)))
if(block.more)lines.appendChild(osvEl("li","osg-item-more","and "+block.more+" more"))
preview.appendChild(lines)
if(block.foot)preview.appendChild(osvEl("p","osg-preview-foot",block.foot))
body.appendChild(preview)
const notes=Array.isArray(options.notes)?options.notes:[]
if(!notes.length){body.appendChild(osvEl("p","osv-form-error","There is no note yet. Create one in Notes first."));return}
chooser=osgChooser("Notes","Find a note...",(query)=>ogcNotes(notes,query,options.linked),(button,row)=>{
button.appendChild(osvEl("span","osg-chooser-label",row.name))
button.appendChild(osvEl("span","osg-chooser-meta",row.linked?"linked to this profile":row.group))
})
chooser.box.onChoose=()=>{osgError(error,"");card.setAction("save",{disabled:false})}
body.appendChild(osvField("Note",chooser.node))
body.appendChild(error)
chooser.draw()
chooser.input.focus()
}).catch((failure)=>{osvClear(body);body.appendChild(osvEl("p","osv-form-error",oscErrorText(failure,"The notes could not be loaded")))})
return card
}
function osgElementDialog(ref){
const clean=ogcRefs([ref])
if(!clean.length||typeof LoyaProfileCard==="undefined")return null
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return null}
const targetId=osvState.targetId
const body=osvEl("div","osv-form osg-form")
osgLoading(body,"Looking for elements that take this value...")
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
let chosen=""
const card=LoyaProfileCard.open({title:"Use as element value",subtitle:"Pick the element that should use this value in commands",icon:"list",size:"sm",className:"osg-card",body,actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Use value",kind:"primary",disabled:true}],onAction:(id,opened)=>{
if(id!=="save")return
if(!chosen){osgError(error,"Choose an element");return false}
opened.setBusy(true)
osgCall("use_as_element",[targetId,clean[0],chosen]).then((result)=>{opened.close("api");osvToast(ogcResultText("element",result));osvReload(true)}).catch((failure)=>{opened.setBusy(false);osgError(error,oscErrorText(failure,"The element could not be set"))})
return false
}})
osgCall("element_options",[targetId,clean[0]]).then((options)=>{
osvClear(body)
const value=osvEl("p","osg-value")
value.appendChild(osvEl("span","osg-item-type",ogcText(options.type_label,40)))
value.appendChild(osvEl("span","osg-item-label",ogcText(options.label)))
body.appendChild(value)
const rows=Array.isArray(options.options)?options.options:[]
if(!rows.length){body.appendChild(osvEl("p","osv-form-text","No element takes this value yet. An element offers a value when one of its feeds points at the field this entity is stored in. Add the feed in Profiles, Elements."));return}
body.appendChild(osvEl("p","osv-form-text","The element is pinned to this value for this profile, so commands and chains fill it in without asking."))
const group=osvEl("div","osg-radios","",{role:"radiogroup","aria-label":"Element"})
rows.slice(0,40).forEach((row,index)=>{
const name=ogcText(row.element,120)
const line=osvEl("label","osv-radio")
const input=osvEl("input","","",{type:"radio",name:"osgElement",value:name})
if(rows.length===1||index===0&&!rows.some((item)=>item.is_default)){input.checked=true;chosen=name}
line.appendChild(input)
line.appendChild(osvEl("span","osv-radio-text","{"+name+"}"+(row.is_default?" (already uses it)":row.multi?" (added to its values)":"")))
group.appendChild(line)
})
group.addEventListener("change",(event)=>{if(event.target&&event.target.name==="osgElement"){chosen=event.target.value;osgError(error,"");card.setAction("save",{disabled:false})}})
body.appendChild(group)
body.appendChild(error)
if(chosen)card.setAction("save",{disabled:false})
}).catch((failure)=>{osvClear(body);body.appendChild(osvEl("p","osv-form-error",oscErrorText(failure,"The elements could not be loaded")))})
return card
}
function osgFootprintDialog(){
if(typeof LoyaProfileCard==="undefined"||!osvState.targetId)return null
const targetId=osvState.targetId
const body=osvEl("div","osv-form osg-form")
osgLoading(body,"Counting the footprint...")
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
let chooser=null
const card=LoyaProfileCard.open({title:"External footprint section",subtitle:"A report section with the figures of this profile",icon:"globe",size:"md",className:"osg-card",body,actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Add section",kind:"primary",disabled:true}],onAction:(id,opened)=>{
if(id!=="save")return
const reportId=Number(chooser?chooser.value():0)
if(!Number.isInteger(reportId)||reportId<1){osgError(error,"Choose a report");return false}
opened.setBusy(true)
osgCall("report_section_add",[reportId,targetId,null]).then((result)=>{opened.close("api");osvToast(ogcResultText("footprint",result))}).catch((failure)=>{opened.setBusy(false);osgError(error,oscErrorText(failure,"The section could not be added"))})
return false
}})
osgCall("report_options",[targetId]).then((options)=>{
osvClear(body)
const data=ogcFootprintLines(options.footprint)
body.appendChild(osvEl("p","osv-form-text","The section lists counts per entity type, key domains and subdomains, exposed accounts, breaches and notable changes. "+(ogcModeText(data.mode,1)||"")+" The report setting for OSINT personal data decides what is printed."))
const preview=osvEl("div","osg-preview")
preview.appendChild(osvEl("p","osg-preview-head",ogcPlural(data.total,"entity","entities")+" in this profile"))
const lines=osvEl("ul","osg-preview-lines")
data.lines.forEach((line)=>lines.appendChild(osvEl("li","",line)))
preview.appendChild(lines)
body.appendChild(preview)
const reports=Array.isArray(options.reports)?options.reports:[]
if(!reports.length){body.appendChild(osvEl("p","osv-form-error","There is no report yet. Create one in Reporting first."));return}
chooser=osgChooser("Reports","Find a report...",(query)=>ogcReports(reports,query),(button,row)=>{
button.appendChild(osvEl("span","osg-chooser-label",row.title))
button.appendChild(osvEl("span","osg-chooser-meta",row.linked?"same project, "+row.status:row.status))
})
chooser.box.onChoose=()=>{osgError(error,"");card.setAction("save",{disabled:false})}
body.appendChild(osvField("Report",chooser.node))
body.appendChild(error)
const first=ogcDefaultReport(reports)
chooser.set(first?String(first):"")
if(first)card.setAction("save",{disabled:false})
}).catch((failure)=>{osvClear(body);body.appendChild(osvEl("p","osv-form-error",oscErrorText(failure,"The footprint could not be loaded")))})
return card
}
if(typeof module!=="undefined"&&module.exports)module.exports={osgCall,osgMenuItems,osgMenuPick,osgFindingDialog,osgNoteDialog,osgElementDialog,osgFootprintDialog}
