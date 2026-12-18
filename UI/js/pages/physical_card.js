const PhysicalCard=(()=>{
const core=PhysicalCore
const ORIGIN_NAMES={osint:"OSINT",target:"Target",map:""}
const LINK_ICONS={person:"phm-user",host:"phm-target",account:"phm-user",evidence:"phm-image",finding:"phys-finding"}
const REF_ROWS=[["person_ref","person","OSINT person",["pin"]],["host_ref","host","Target host",["device","camera","entry"]],["account_ref","account","Account",["pin","device"]]]
let counter=0
function el(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text)
if(attributes)Object.keys(attributes).forEach((key)=>{const value=attributes[key];if(value===false||value===null||value===undefined)return;node.setAttribute(key,value===true?"":String(value))})
return node
}
function icon(name){return el("i","icon icon-"+name,"",{"aria-hidden":"true"})}
function button(className,label,iconName,attributes){
const node=el("button",className,"",Object.assign({type:"button"},attributes||{}))
if(iconName)node.appendChild(icon(iconName))
if(label)node.appendChild(el("span","",label))
return node
}
function known(card,spec,item){
const expected=((spec&&spec.fields)||[]).filter((entry)=>entry.expected).length+(item.kind==="pin"&&core.itemType(item)==="person"?1:0)
const missing=card.missing.length
return {expected:Math.max(expected,missing),filled:Math.max(0,Math.max(expected,missing)-missing)}
}
function head(api,card){
const item=api.item,spec=api.spec
const box=el("header","phm-card-head")
const avatar=el("div","phm-card-avatar phm-c-"+core.colorName(item))
if(card.photo){const image=el("img","phm-card-photo","",{alt:"Photo of "+card.title});image.src=card.photo;avatar.appendChild(image)}
else avatar.appendChild(icon(core.iconClass(spec?spec.icon:core.KIND_ICONS[item.kind])))
box.appendChild(avatar)
const text=el("div","phm-card-titles")
text.appendChild(el("h3","phm-card-title",card.title))
if(card.subtitle)text.appendChild(el("p","phm-card-sub",card.subtitle))
const tags=el("p","phm-card-tags")
tags.appendChild(el("span","phm-tag",spec?spec.label:item.kind))
if(item.source==="ai")tags.appendChild(el("span","phm-tag is-ai","AI suggested"))
if(item.source==="import")tags.appendChild(el("span","phm-tag","Imported"))
if(card.personal)tags.appendChild(el("span","phm-tag is-personal","Personal data"))
text.appendChild(tags)
box.appendChild(text)
const close=button("phm-icon-button","","phm-close",{"aria-label":"Close the card",title:"Close"})
close.addEventListener("click",()=>api.onClose())
box.appendChild(close)
return box
}
function meter(api,card){
const counts=known(card,api.spec,api.item)
if(!counts.expected)return null
const box=el("div","phm-meter"+(counts.filled===counts.expected?" is-full":""),"",{role:"img","aria-label":counts.filled+" of "+counts.expected+" expected details known"})
const bar=el("div","phm-meter-bar")
for(let index=0;index<counts.expected;index++)bar.appendChild(el("span","phm-meter-cell"+(index<counts.filled?" is-on":"")))
box.appendChild(bar)
box.appendChild(el("span","phm-meter-text",counts.filled+" of "+counts.expected+" known"))
return box
}
function section(title,className){
const box=el("section","phm-card-section"+(className?" "+className:""))
box.appendChild(el("h4","phm-card-label",title))
return box
}
function geometry(item){
if(core.LINE_KINDS.indexOf(item.kind)>=0)return "Length "+core.lengthText(core.segmentLength(item))+", from "+item.x+", "+item.y+" to "+item.u+", "+item.v
if(core.POINT_KINDS.indexOf(item.kind)>=0)return "At "+item.x+", "+item.y+" m"+(item.kind==="camera"?", looks "+Math.round(core.finite(item.rotation,0))+" degrees, "+Math.round(core.cameraFov(item))+" degree view, "+core.cameraRange(item)+" m range":"")
return core.round2(item.w)+" x "+core.round2(item.h)+" m at "+core.round2(item.x)+", "+core.round2(item.y)+(core.finite(item.rotation,0)?", turned "+Math.round(item.rotation)+" degrees":"")
}
function renderView(host,api){
const item=api.item,card=api.card||core.localCard(item,api.spec)
host.appendChild(head(api,card))
const body=el("div","phm-card-body")
if(api.loading)body.appendChild(el("p","phm-card-note","Loading linked data...",{role:"status"}))
if(api.error)body.appendChild(el("p","phm-card-note is-warning",api.error,{role:"status"}))
const gauge=meter(api,card)
if(gauge)body.appendChild(gauge)
if(card.fields.length){
const box=section("What we know")
const list=el("dl","phm-fields")
card.fields.forEach((entry)=>{
const row=el("div","phm-field")
row.appendChild(el("dt","",entry.label))
const value=el("dd","",entry.value)
if(ORIGIN_NAMES[entry.origin])value.appendChild(el("span","phm-origin",ORIGIN_NAMES[entry.origin],{title:"Taken from the linked "+ORIGIN_NAMES[entry.origin]+" data"}))
row.appendChild(value)
list.appendChild(row)
})
box.appendChild(list)
body.appendChild(box)
}
if(card.scan&&card.scan.ports.length){
const box=section("Scan data")
const list=el("ul","phm-scan")
card.scan.ports.forEach((entry)=>{
const row=el("li","phm-scan-port"+(entry.risk?" is-"+entry.risk:""))
row.append(el("span","phm-scan-name",core.scanLabel(entry)),el("span","phm-scan-version",entry.version))
if(entry.risk&&entry.risk!=="info")row.appendChild(el("span","phm-scan-risk",entry.risk,{title:"Risk of this port"}))
list.appendChild(row)
})
box.appendChild(list)
if(card.scan.total>card.scan.ports.length)box.appendChild(el("p","phm-card-note",(card.scan.total-card.scan.ports.length)+" more open ports in the profile."))
body.appendChild(box)
}
if(card.missing.length){
const box=section("Missing","is-missing")
const chips=el("div","phm-missing")
card.missing.forEach((label)=>{
const chip=button("phm-missing-chip",label,"phys-missing",{title:api.readOnly?label+" is not known yet":"Fill in "+label,disabled:api.readOnly})
chip.addEventListener("click",()=>api.onEdit(core.slug(label)))
chips.appendChild(chip)
})
box.appendChild(chips)
body.appendChild(box)
}else if(gauge)body.appendChild(el("p","phm-card-note is-good","Every expected detail is known."))
if(card.links.length){
const box=section("Linked in LOYA")
card.links.forEach((link)=>{
const row=button("phm-link",link.label,LINK_ICONS[link.kind]||"phm-link",{title:"Open "+link.label})
row.appendChild(el("span","phm-link-kind",link.kind))
row.addEventListener("click",()=>api.onLink(link))
box.appendChild(row)
})
body.appendChild(box)
}
if(card.findings.length){
const box=section("Findings")
card.findings.forEach((finding)=>{
const row=el("div","phm-finding")
row.appendChild(el("span","phm-severity is-"+(finding.severity||"info"),finding.severity||"info"))
row.appendChild(el("span","phm-finding-title",finding.title))
if(finding.status)row.appendChild(el("span","phm-finding-status",finding.status))
box.appendChild(row)
})
body.appendChild(box)
}
if(item.kind==="door"){
const box=section("Opening")
const swing=core.doorSwing(item,api.items||[])
box.appendChild(el("p","phm-card-note",core.DOOR_SWING_LABELS[swing.name]+(swing.chosen?"":" (default)")))
if(!api.readOnly&&typeof api.onSwing==="function"){
const turns=el("div","phm-swing")
;[["side","Flip side","Open to the other side of the wall (F)"],["hinge","Flip hinge","Hang the door on the other end (Shift+F)"]].forEach((entry)=>{const node=button("phm-button",entry[1],"phys-rotate",{title:entry[2]});node.addEventListener("click",()=>api.onSwing(entry[0]));turns.appendChild(node)})
box.appendChild(turns)
}
body.appendChild(box)
}
body.appendChild(el("p","phm-card-geometry",geometry(item)))
host.appendChild(body)
const actions=el("footer","phm-card-actions")
if(!api.readOnly){
if(item.source==="ai"){const accept=button("phm-button is-primary","Accept","phm-check",{title:"Keep this AI suggested item"});accept.addEventListener("click",()=>api.onAccept());actions.appendChild(accept)}
const edit=button("phm-button"+(item.source==="ai"?"":" is-primary"),"Edit","phm-edit")
edit.addEventListener("click",()=>api.onEdit(""))
actions.appendChild(edit)
if(api.canPhoto){
const input=el("input","phm-file","",{type:"file",accept:"image/png,image/jpeg,image/webp",tabindex:"-1","aria-hidden":"true"})
const attach=button("phm-button",card.photo||core.itemData(item).photo?"Change photo":"Add photo","phm-image")
attach.addEventListener("click",()=>input.click())
input.addEventListener("change",()=>{if(input.files&&input.files[0])api.onPhoto(input.files[0]);input.value=""})
actions.appendChild(attach)
actions.appendChild(input)
if(core.itemData(item).photo){const remove=button("phm-button","Remove photo","");remove.addEventListener("click",()=>api.onPhotoRemove());actions.appendChild(remove)}
}
const remove=button("phm-button is-danger","Delete","phm-trash")
remove.addEventListener("click",()=>api.onDelete())
actions.appendChild(remove)
}
const find=button("phm-button","Show on map","phys-fit")
find.addEventListener("click",()=>api.onFocus())
actions.appendChild(find)
host.appendChild(actions)
}
function row(form,label,control,hint){
const id="phmField"+(++counter)
control.id=id
const box=el("div","phm-form-row")
box.appendChild(el("label","phm-form-label",label,{for:id}))
box.appendChild(control)
if(hint)box.appendChild(el("span","phm-form-hint",hint))
form.appendChild(box)
return control
}
function input(value,attributes){const node=el("input","phm-input","",Object.assign({type:"text",autocomplete:"off",spellcheck:"false"},attributes||{}));node.value=value===undefined||value===null?"":String(value);return node}
function select(options,value){
const node=el("select","phm-input")
options.forEach((option)=>{const entry=el("option","",option[1],{value:option[0]});node.appendChild(entry)})
node.value=value
return node
}
function numberOf(node,fallback,low,high){return core.round2(core.clamp(core.finite(node.value,fallback),low,high))}
function renderEdit(host,api){
const item=api.item,spec=api.spec,data=core.itemData(item)
const form=el("form","phm-card-form","",{novalidate:true})
const title=el("header","phm-card-head")
title.appendChild(el("h3","phm-card-title","Edit "+(spec?spec.label.toLowerCase():item.kind)))
form.appendChild(title)
const body=el("div","phm-card-body")
const controls={fields:{},refs:{}}
const naming=item.kind==="label"||item.kind==="note"?"Text":item.kind==="room"||item.kind==="zone"?"Name":"Title"
controls.name=row(body,naming,input(data.name,{maxlength:"120","data-field":"name"}))
const types=api.types||[]
if(types.length)controls.type=row(body,"Type",select(types.map((entry)=>[entry.type,entry.label]),core.itemType(item)||types[0].type))
if(item.kind==="pin")controls.code=row(body,"Short code on the pin",input(core.itemProps(item).code||"",{maxlength:"3"}),"Up to 3 letters, shown when there is no photo")
;((spec&&spec.fields)||[]).filter((entry)=>entry.key!=="name").forEach((entry)=>{controls.fields[entry.key]=row(body,entry.label+(entry.expected?"":" (optional)"),input(core.fieldValue(item,entry.key),{maxlength:"300","data-field":entry.key}))})
controls.color=row(body,"Color",select(core.COLORS.map((name)=>[name,name.charAt(0).toUpperCase()+name.slice(1)]),core.colorName(item)))
if(item.kind==="door")controls.swing=row(body,"Opening",select([["","Default"]].concat(core.DOOR_SWINGS.map((name)=>[name,core.DOOR_SWING_LABELS[name]])),core.DOOR_SWINGS.indexOf(data.swing)>=0?data.swing:""),"Left and right are seen walking from the first end of the door to the second")
if(item.kind==="camera"){
controls.rotation=row(body,"Direction in degrees",input(Math.round(core.finite(item.rotation,0)),{type:"number",min:"0",max:"359",step:"5"}),"0 points right, 90 points down the plan")
controls.fov=row(body,"View angle in degrees",input(core.cameraFov(item),{type:"number",min:"10",max:"360",step:"5"}))
controls.range=row(body,"Range in meters",input(core.cameraRange(item),{type:"number",min:"0.5",max:"200",step:"0.5"}))
}
if(core.BOX_KINDS.indexOf(item.kind)>=0||core.AREA_KINDS.indexOf(item.kind)>=0){
controls.w=row(body,"Width in meters",input(item.w,{type:"number",min:"0.05",max:"200",step:"0.1"}))
controls.h=row(body,"Depth in meters",input(item.h,{type:"number",min:"0.05",max:"200",step:"0.1"}))
}
if(core.BOX_KINDS.indexOf(item.kind)>=0)controls.rotation=row(body,"Rotation in degrees",input(Math.round(core.finite(item.rotation,0)),{type:"number",min:"0",max:"359",step:"15"}))
REF_ROWS.forEach((entry)=>{
if(entry[3].indexOf(item.kind)<0||!api.entities)return
const list=api.entities[entry[1]]||[]
const current=data[entry[0]]&&data[entry[0]].ref?String(data[entry[0]].ref):""
if(!list.length&&!current)return
const options=[["","Not linked"]].concat(list.map((entity)=>[entity.ref,entity.label]))
if(current&&!list.some((entity)=>entity.ref===current))options.push([current,"Linked ("+current.slice(0,24)+")"])
controls.refs[entry[0]]=row(body,"Link to "+entry[2].toLowerCase(),select(options,current),"Linked data fills the card and shows what is still missing")
})
const notes=el("textarea","phm-input phm-textarea","",{maxlength:"2000",rows:"3"})
notes.value=data.notes||""
controls.notes=row(body,"Notes",notes)
form.appendChild(body)
const actions=el("footer","phm-card-actions")
const save=button("phm-button is-primary","Save","phm-check",{type:"submit"})
const cancel=button("phm-button","Cancel","")
cancel.addEventListener("click",()=>api.onCancel())
actions.appendChild(save)
actions.appendChild(cancel)
form.appendChild(actions)
form.addEventListener("keydown",(event)=>{if(event.key==="Escape"){event.preventDefault();event.stopPropagation();api.onCancel()}})
form.addEventListener("submit",(event)=>{
event.preventDefault()
const next=core.clone(item)
const nextData=Object.assign({},data)
const name=controls.name.value.trim()
if(name)nextData.name=name
else delete nextData.name
if(controls.type)nextData.type=controls.type.value
nextData.color=controls.color.value
const fields={}
Object.keys(core.itemFields(item)).forEach((key)=>{if(!controls.fields[key])fields[key]=core.itemFields(item)[key]})
Object.keys(controls.fields).forEach((key)=>{const value=controls.fields[key].value.trim();if(value)fields[key]=value})
nextData.fields=fields
const noteText=controls.notes.value.trim()
if(noteText)nextData.notes=noteText
else delete nextData.notes
const props=Object.assign({},core.itemProps(item))
if(controls.code){const code=controls.code.value.trim().toUpperCase();if(code)props.code=code;else delete props.code}
if(Object.keys(props).length)nextData.props=props
else delete nextData.props
if(controls.swing){if(controls.swing.value)nextData.swing=controls.swing.value;else delete nextData.swing}
if(controls.fov)nextData.fov=numberOf(controls.fov,90,10,360)
if(controls.range)nextData.range=numberOf(controls.range,8,0.5,200)
Object.keys(controls.refs).forEach((key)=>{
const ref=controls.refs[key].value
const kind=REF_ROWS.find((entry)=>entry[0]===key)[1]
const entity=((api.entities&&api.entities[kind])||[]).find((entry)=>entry.ref===ref)
if(!ref)delete nextData[key]
else if(entity)nextData[key]={target_id:entity.target_id,ref:entity.ref}
})
if(controls.rotation)next.rotation=((Math.round(core.finite(controls.rotation.value,0))%360)+360)%360
if(controls.w&&controls.h){
const centre=core.itemCenter(item),w=numberOf(controls.w,item.w,0.05,200),h=numberOf(controls.h,item.h,0.05,200)
if(w!==item.w||h!==item.h){
const keepCorner=core.AREA_KINDS.indexOf(item.kind)>=0
next.w=w
next.h=h
if(!keepCorner){next.x=core.round2(Math.max(0,centre.x-w/2));next.y=core.round2(Math.max(0,centre.y-h/2))}
}
}
next.data=nextData
api.onSave(next)
})
host.appendChild(form)
const wanted=api.focusField?form.querySelector('[data-field="'+api.focusField+'"]'):null
const first=wanted||controls.name
setTimeout(()=>{try{first.focus();if(first.select)first.select()}catch(_){}},0)
}
function render(host,api){
host.textContent=""
host.classList.toggle("is-editing",!!api.editing)
if(api.editing&&!api.readOnly)renderEdit(host,api)
else renderView(host,api)
}
return {render,known,geometry}
})()
if(typeof window!=="undefined")window.PhysicalCard=PhysicalCard
