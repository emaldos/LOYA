const OGC_REF=/^(?:rec:[a-z_]{1,40}:r_[0-9a-f]{12}|val:[a-z_]{1,40}\.[a-z0-9_]{1,60}:v_[0-9a-f]{12}|tgt:[A-Za-z0-9_.-]{1,120})$/
const OGC_SELECTION_MAX=200
const OGC_LIST_MAX=60
const OGC_ACTIONS=[{id:"glue-finding",label:"Add to finding...",icon:"report",many:true,root:true},{id:"glue-note",label:"Add to note...",icon:"edit",many:true,root:true},{id:"glue-element",label:"Use as element value...",icon:"list",many:false,root:false},{id:"glue-footprint",label:"External footprint section...",icon:"globe",many:false,root:true,rootOnly:true}]
function ogcText(value,limit){return String(value===undefined||value===null?"":value).replace(/\s+/g," ").trim().slice(0,limit||300)}
function ogcRefs(refs){
const out=[]
;(Array.isArray(refs)?refs:[refs]).forEach((ref)=>{const text=String(ref||"");if(OGC_REF.test(text)&&out.indexOf(text)<0)out.push(text)})
return out.slice(0,OGC_SELECTION_MAX)
}
function ogcMenuItems(refs,entity,many){
const count=ogcRefs(refs).length
if(!count||!entity)return []
const items=OGC_ACTIONS.filter((action)=>(many?action.many:true)&&(entity.root?action.root:!action.rootOnly)).map((action)=>({id:action.id,label:many&&action.many?action.label.replace("...","")+" ("+count+")...":action.label,icon:action.icon}))
return items.length?[{separator:true}].concat(items):[]
}
function ogcIsAction(id){return OGC_ACTIONS.some((action)=>action.id===id)}
function ogcPreviewLines(block){
const source=block&&typeof block==="object"?block:{}
const lines=(Array.isArray(source.lines)?source.lines:[]).map((line)=>ogcText(line,400)).filter(Boolean)
return {head:ogcText(source.head,300),lines:lines.slice(0,OGC_LIST_MAX),more:Math.max(0,lines.length-OGC_LIST_MAX),foot:ogcText(source.foot,300),count:Math.max(0,Math.floor(Number(source.count)||0)),personal:Math.max(0,Math.floor(Number(source.personal)||0)),mode:source.mode==="omitted"?"omitted":"masked"}
}
function ogcItemLine(item){
const source=item&&typeof item==="object"?item:{}
const label=ogcText(source.label)||"(no value)",detail=ogcText(source.detail)
return {type:ogcText(source.type_label||source.type,40)||"Entity",label,detail:detail&&detail!==label?detail:"",personal:source.personal===true}
}
function ogcNotes(notes,query,linked){
const wanted=ogcText(query,120).toLowerCase(),pinned=new Set((Array.isArray(linked)?linked:[]).map((id)=>Number(id)))
const rows=(Array.isArray(notes)?notes:[]).map((note)=>({id:Number(note&&note.id),name:ogcText(note&&note.name,200)||"Untitled note",group:ogcText(note&&note.group,200),updated:ogcText(note&&note.updated_at,40),linked:pinned.has(Number(note&&note.id))})).filter((note)=>Number.isInteger(note.id)&&note.id>0)
const found=wanted?rows.filter((note)=>(note.name+" "+note.group).toLowerCase().indexOf(wanted)>=0):rows
found.sort((first,second)=>Number(second.linked)-Number(first.linked)||second.updated.localeCompare(first.updated)||first.name.localeCompare(second.name))
return {rows:found.slice(0,OGC_LIST_MAX),total:found.length}
}
function ogcReports(reports,query){
const wanted=ogcText(query,120).toLowerCase()
const rows=(Array.isArray(reports)?reports:[]).map((report)=>({id:Number(report&&report.id),title:ogcText(report&&report.title,200)||"Untitled report",status:ogcText(report&&report.status,20)||"draft",linked:!!(report&&report.linked)})).filter((report)=>Number.isInteger(report.id)&&report.id>0)
const found=wanted?rows.filter((report)=>report.title.toLowerCase().indexOf(wanted)>=0):rows
return {rows:found.slice(0,OGC_LIST_MAX),total:found.length}
}
function ogcDefaultReport(reports){
const rows=ogcReports(reports,"").rows
const linked=rows.filter((report)=>report.linked&&report.status!=="final")
return linked.length===1?linked[0].id:rows.length===1?rows[0].id:0
}
function ogcTemplates(templates){
const rows=(Array.isArray(templates)?templates:[]).map((template)=>({uid:ogcText(template&&template.uid,80),title:ogcText(template&&template.title,200),severity:ogcText(template&&template.severity,20)||"info",suggested:!!(template&&template.suggested)})).filter((template)=>template.uid&&template.title)
const suggested=rows.find((template)=>template.suggested)
return {rows,chosen:suggested?suggested.uid:""}
}
function ogcNotePayload(targetId,refs,noteId){
const clean=ogcRefs(refs),id=Number(noteId)
if(!/^[A-Za-z0-9_.-]{1,120}$/.test(String(targetId||"")))return {ok:false,error:"Open a profile first"}
if(!clean.length)return {ok:false,error:"Select at least one entity"}
if(!Number.isInteger(id)||id<1)return {ok:false,error:"Choose a note"}
return {ok:true,args:[String(targetId),clean,id]}
}
function ogcFindingPayload(targetId,refs,reportId,templateUid,title){
const clean=ogcRefs(refs),id=Number(reportId)
if(!/^[A-Za-z0-9_.-]{1,120}$/.test(String(targetId||"")))return {ok:false,error:"Open a profile first"}
if(!clean.length)return {ok:false,error:"Select at least one entity"}
if(!Number.isInteger(id)||id<1)return {ok:false,error:"Choose a report"}
return {ok:true,args:[String(targetId),clean,id,ogcText(templateUid,80),ogcText(title,200)]}
}
function ogcPlural(count,word,plural){return count+" "+(count===1?word:plural||word+"s")}
function ogcResultText(kind,result){
const source=result&&typeof result==="object"?result:{}
if(kind==="note")return ogcPlural(Number(source.count)||0,"entity","entities")+" added to the note "+ogcText(source.note&&source.note.name,80)+(source.linked?", and the note is linked to the profile":"")
if(kind==="finding")return "Finding draft added to "+(ogcText(source.report&&source.report.title,80)||"the report")+(Number(source.evidence)?" with "+ogcPlural(Number(source.evidence),"evidence item"):"")
if(kind==="element")return "{"+ogcText(source.element,80)+"} now uses "+ogcText(source.label,120)
if(kind==="footprint")return "External footprint section added to "+(ogcText(source.report&&source.report.title,80)||"the report")
return "Done"
}
function ogcModeText(mode,personal){
if(!personal)return ""
if(mode==="omitted")return "Personal data is left out, following the OSINT setting for reports."
if(mode==="full")return "This report prints personal data in full."
return "Personal values are masked."
}
function ogcFootprintLines(data){
const source=data&&typeof data==="object"?data:{}
const number=(value)=>Math.max(0,Math.floor(Number(value)||0))
const lines=[]
;(Array.isArray(source.counts)?source.counts:[]).slice(0,20).forEach((item)=>lines.push(ogcText(item&&item.label,40)+": "+number(item&&item.count)))
const breaches=source.breaches&&typeof source.breaches==="object"?number(source.breaches.total):0
const changes=source.changes&&typeof source.changes==="object"?number(source.changes.total):0
if(breaches)lines.push("Breaches listed: "+breaches)
if(changes)lines.push("Notable changes in the last 30 days: "+changes)
return {total:number(source.total),lines,mode:source.mode==="omitted"?"omitted":source.mode==="full"?"full":"masked"}
}
if(typeof module!=="undefined"&&module.exports)module.exports={OGC_REF,OGC_ACTIONS,OGC_SELECTION_MAX,OGC_LIST_MAX,ogcText,ogcRefs,ogcMenuItems,ogcIsAction,ogcPreviewLines,ogcItemLine,ogcNotes,ogcReports,ogcDefaultReport,ogcTemplates,ogcNotePayload,ogcFindingPayload,ogcPlural,ogcResultText,ogcModeText,ogcFootprintLines}
