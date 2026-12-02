const LoyaSyncConflicts=(()=>{
const SIDE_TEXT={local:"Here",remote:"Team"}
const FIELD_LABELS={name:"Name",client:"Client",code:"Code",status:"Status",color:"Colour",start_date:"Start",end_date:"End",scope_note:"Scope reminder",description:"Description",contacts:"Contacts",default_target_id:"Default profile",default_report_uid:"Default report",title:"Title",done:"Done",due:"Due",position:"Order",created_at:"Created",done_at:"Done at",ts:"When",kind:"Kind",detail:"Detail",ref_kind:"Item kind",ref:"Item",source:"Source",started_at:"Started",ended_at:"Ended",seconds:"Seconds",operator:"Operator",note:"Note",element_name:"Element",value:"Value",secret:"Secret",username:"Username",hash_type:"Hash type",hashcat_mode:"Hashcat mode",verified:"Verified",group:"Group",tags:"Tags",sections:"Sections",findings:"Findings",engagement_status:"Engagement",label:"Label",ref_uid:"Item"}
function fieldLabel(field){return FIELD_LABELS[field]||String(field||"").replace(/_/g," ")}
function sideState(item){
if(item.local_deleted)return "Deleted here, changed by "+(item.remote_device||"the team")
if(item.remote_deleted)return "Changed here, deleted by "+(item.remote_device||"the team")
return "Changed here and by "+(item.remote_device||"the team")
}
function describe(item){
const data=item||{}
return {title:(data.kind_label||data.kind||"Item")+": "+(data.label||"(no name)"),state:sideState(data),error:data.error||""}
}
function fieldRows(item){return ((item&&item.fields)||[]).map((row)=>({field:row.field,label:fieldLabel(row.field),local:row.secret?"******":String(row.local===undefined||row.local===null?"":row.local),remote:row.secret?"******":String(row.remote===undefined||row.remote===null?"":row.remote),secret:!!row.secret}))}
function sectionRows(item){return ((item&&item.sections)||[]).map((row)=>({area:row.area,label:row.label,local:(row.local||[]).join(", "),remote:(row.remote||[]).join(", "),merged:(row.merged||[]).join(", "),secret:!!row.secret}))}
function choices(item){return ((item&&item.choices)||[]).map((choice)=>({id:choice.id,label:choice.label,danger:choice.id==="theirs"&&!!(item&&item.remote_deleted)}))}
function canPickFields(item){return !!item&&!item.local_deleted&&!item.remote_deleted&&item.kind!=="profile"&&item.kind!=="note"&&((item.choices||[]).some((choice)=>choice.id==="merge"))}
function mergePicks(picks){
const fields={}
Object.keys(picks||{}).forEach((field)=>{if(picks[field]==="theirs")fields[field]="theirs"})
return {fields}
}
function countText(count){const number=Number(count)||0;return number===0?"No conflicts":number===1?"1 conflict to review":number+" conflicts to review"}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(text,className,run){
const node=el("button","sync-button"+(className?" "+className:""),text)
node.type="button"
node.addEventListener("click",run)
return node
}
function say(text,type){if(typeof showToast==="function")showToast(text,type||"info")}
function errorText(error,fallback){return error&&error.message?error.message:fallback}
function tableFor(rows,withPick,picks){
const table=el("table","sync-diff")
const head=el("tr")
;["Field",SIDE_TEXT.local,SIDE_TEXT.remote].concat(withPick?["Use"]:[]).forEach((text)=>head.append(el("th","",text)))
table.append(head)
rows.forEach((row)=>{
const line=el("tr")
line.append(el("td","sync-diff-field",row.label),el("td","sync-diff-local",row.local),el("td","sync-diff-remote",row.remote))
if(withPick){
const cell=el("td")
const select=el("select","sync-input sync-pick")
select.setAttribute("aria-label","Use for "+row.label)
;[["mine","Here"],["theirs","Team"]].forEach(([value,text])=>{const option=el("option","",text);option.value=value;select.append(option)})
select.value=picks[row.field]||"mine"
select.addEventListener("change",()=>{picks[row.field]=select.value})
cell.append(select)
line.append(cell)
}
table.append(line)
})
return table
}
function sectionTable(rows){
const table=el("table","sync-diff")
const head=el("tr")
;["Part",SIDE_TEXT.local,SIDE_TEXT.remote,"After merge"].forEach((text)=>head.append(el("th","",text)))
table.append(head)
rows.forEach((row)=>{
const line=el("tr")
line.append(el("td","sync-diff-field",row.area+": "+row.label),el("td","sync-diff-local",row.local),el("td","sync-diff-remote",row.remote),el("td","sync-diff-merged",row.merged))
table.append(line)
})
return table
}
function card(item,onResolve){
const info=describe(item)
const box=el("li","sync-conflict")
const top=el("div","sync-conflict-top")
top.append(el("strong","sync-conflict-title",info.title),el("span","sync-chip sync-chip-warn",info.state))
box.append(top)
if(info.error)box.append(el("div","sync-muted","Could not apply the team version: "+info.error))
const picks={}
const rows=fieldRows(item)
if(rows.length)box.append(tableFor(rows,canPickFields(item),picks))
if(item.local_text!==undefined||item.remote_text!==undefined){
const texts=el("div","sync-texts")
texts.append(el("div","sync-text",SIDE_TEXT.local+": "+(item.local_text||"(empty)")),el("div","sync-text",SIDE_TEXT.remote+": "+(item.remote_text||"(empty)")))
box.append(texts)
}
const sections=sectionRows(item)
if(sections.length)box.append(sectionTable(sections))
const actions=el("div","sync-actions")
choices(item).forEach((choice)=>{
actions.append(button(choice.label,choice.id==="mine"?"sync-primary":choice.danger?"sync-danger":"",()=>{
const all=actions.querySelectorAll("button")
all.forEach((node)=>{node.disabled=true})
onResolve(item,choice.id,choice.id==="merge"?mergePicks(picks):null).catch(()=>{}).then(()=>all.forEach((node)=>{node.disabled=false}))
}))
})
box.append(actions)
return box
}
function render(container,spaceId,onChange){
const host=el("div","sync-conflicts")
container.append(host)
const reload=()=>bridgeCall("sync.conflicts",[spaceId]).then(draw).catch((error)=>{host.textContent="";host.append(el("div","sync-problem",errorText(error,"Conflicts could not be loaded.")))})
const resolve=(item,choice,merged)=>bridgeCall("sync.resolve",[item.id,choice,merged||{}]).then((result)=>{say("Conflict resolved. Sync now to share the result.","success");draw((result&&result.conflicts)||[]);if(typeof onChange==="function")onChange()}).catch((error)=>{say(errorText(error,"The conflict could not be resolved."),"error");throw error})
const draw=(items)=>{
host.textContent=""
host.append(el("h4","sync-subtitle",countText(items.length)))
if(!items.length)return
const list=el("ul","sync-conflict-list")
items.forEach((item)=>list.append(card(item,resolve)))
host.append(list)
}
reload()
return {reload}
}
return {describe,fieldRows,sectionRows,choices,canPickFields,mergePicks,countText,fieldLabel,render}
})()
if(typeof window!=="undefined")window.LoyaSyncConflicts=LoyaSyncConflicts
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaSyncConflicts}
