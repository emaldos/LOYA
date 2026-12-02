const PF_DEFAULT_KIND="host"
const PF_ELEMENTS_SECTION="__elements"
const PF_EXTRA_SECTION="__extra"
const PF_EXTRA_MAX=200
const PF_ENGAGEMENT=[["not_started","Not started"],["in_progress","In progress"],["compromised","Compromised"],["reported","Reported"]]
const PF_ALIASES={cidr_list:"subnet cidr range network block",ipv4_list:"ip address ipv4 host",ipv6_list:"ip address ipv6",ip_list:"ip address",domain_list:"dns domain zone",hostname_list:"host fqdn machine",url_list:"link website address",email_list:"mail address contact",phone_list:"telephone number contact",mac_list:"hardware address",date:"day when",record_ref:"link reference",record_ref_list:"links references"}
const pfDrafts=new Map()
function pfClone(value){return value===undefined?undefined:JSON.parse(JSON.stringify(value))}
function pfText(value){return value===undefined||value===null?"":String(value)}
function pfResolveOptions(options,sets){if(typeof options==="string"&&options[0]==="@")return ((sets||{})[options.slice(1)]||[]).slice();return Array.isArray(options)?options.slice():undefined}
function pfIndexCatalog(catalog){
const source=catalog||{}
const sections=new Map(),fields=new Map()
;(source.sections||[]).forEach((section)=>{
const copy=Object.assign({},section,{fields:(section.fields||[]).map((field)=>Object.assign({},field,{options:pfResolveOptions(field.options,source.option_sets),path:section.id+"."+field.id,section:section.id}))})
sections.set(copy.id,copy)
copy.fields.forEach((field)=>fields.set(field.path,field))
})
const groups=(source.groups||[]).map((group)=>Object.assign({},group))
const kinds=(source.kinds||[]).map((kind)=>Object.assign({},kind))
return {catalog:source,sections,fields,groups,kinds,order:Array.from(sections.keys())}
}
function pfKindSections(index,kind,showAll){
const all=index.order.slice()
if(showAll)return all
const found=index.kinds.find((item)=>item.id===kind)
if(!found||!Array.isArray(found.sections)||found.sections.indexOf("*")>=0||found.sections.indexOf("all")>=0)return all
return all.filter((id)=>found.sections.indexOf(id)>=0)
}
function pfKindLabel(index,kind){const found=index.kinds.find((item)=>item.id===kind);return found?found.label:pfText(kind)}
function pfEmptyDocument(){return {fields:{},records:{},ports:[],element_values:{},defaults:{},extra:[],imports:[]}}
function pfNormalizeDocument(document){
const out=Object.assign(pfEmptyDocument(),pfClone(document||{}))
;["fields","records","element_values","defaults"].forEach((key)=>{if(!out[key]||typeof out[key]!=="object"||Array.isArray(out[key]))out[key]={}})
;["ports","extra","imports"].forEach((key)=>{if(!Array.isArray(out[key]))out[key]=[]})
return out
}
function pfIsFilled(value){if(Array.isArray(value))return value.length>0;if(value&&typeof value==="object")return value.value!==undefined&&value.value!==null&&value.value!==""&&!(Array.isArray(value.value)&&!value.value.length);return false}
function pfFindRecord(document,sectionId,recordId){return ((document.records||{})[sectionId]||[]).find((record)=>record.id===recordId)||null}
function pfGetValue(document,sectionId,fieldId,recordId){
if(recordId){const record=pfFindRecord(document,sectionId,recordId);return record&&record.fields?record.fields[fieldId]:undefined}
return (document.fields||{})[sectionId+"."+fieldId]
}
function pfSetValue(document,sectionId,fieldId,value,recordId){
const empty=value===undefined||value===null||(Array.isArray(value)&&!value.length)
if(recordId){
const record=pfFindRecord(document,sectionId,recordId)
if(!record)return false
record.fields=record.fields||{}
if(empty)delete record.fields[fieldId]
else record.fields[fieldId]=value
record.updated_at=LoyaProfileValues.nowIso()
return true
}
document.fields=document.fields||{}
if(empty)delete document.fields[sectionId+"."+fieldId]
else document.fields[sectionId+"."+fieldId]=value
return true
}
function pfScalarEntry(existing,value,source){
if(value===undefined||value===null||value==="")return undefined
if(existing&&existing.value===value)return existing
if(existing&&typeof existing==="object")return LoyaProfileValues.touchEntry(existing,value,source||"manual")
return LoyaProfileValues.newEntry(value,source||"manual")
}
function pfEntryValues(value){if(Array.isArray(value))return value.map((entry)=>entry&&typeof entry==="object"?entry.value:entry);if(value&&typeof value==="object")return [value.value];return value===undefined||value===null?[]:[value]}
function pfRecordTitle(record,section){
const title=record&&record.fields?pfEntryValues(record.fields[section&&section.title_field]).filter((value)=>value!==""&&value!==null)[0]:""
return title?String(title):"Untitled "+((section&&section.record_label)||"record")
}
function pfDisplayValue(document,index,field,value){
const values=pfEntryValues(value)
if(field&&(field.type==="record_ref"||field.type==="record_ref_list"))return values.map((id)=>{const record=pfFindRecord(document,field.ref,id);return record?pfRecordTitle(record,index.sections.get(field.ref)):"Missing record"})
return values.map(pfText)
}
function pfSummaryText(values,limit){const shown=values.slice(0,limit||1).join(", ");return values.length>(limit||1)?shown+" +"+(values.length-(limit||1)):shown}
function pfRecordSubtitles(document,index,section,record){
return (section.subtitle_fields||[]).slice(0,3).map((fieldId)=>{const field=index.fields.get(section.id+"."+fieldId);return pfSummaryText(pfDisplayValue(document,index,field,record.fields?record.fields[fieldId]:undefined),1)})
}
function pfNewRecord(source){const at=LoyaProfileValues.nowIso();return {id:LoyaProfileValues.newId("r"),fields:{},extra:[],source:source||"manual",import_id:"",created_at:at,updated_at:at}}
function pfRecordIsEmpty(record){return !record||(!Object.keys(record.fields||{}).some((key)=>pfIsFilled(record.fields[key]))&&!(record.extra||[]).length)}
function pfDuplicateRecord(record,section){
const copy=pfClone(record),at=LoyaProfileValues.nowIso()
copy.id=LoyaProfileValues.newId("r")
copy.created_at=at
copy.updated_at=at
copy.source="manual"
copy.import_id=""
Object.keys(copy.fields||{}).forEach((key)=>{const value=copy.fields[key];if(Array.isArray(value))value.forEach((entry)=>{if(entry&&typeof entry==="object")entry.id=LoyaProfileValues.newId("v")});else if(value&&typeof value==="object")value.id=LoyaProfileValues.newId("v")})
const titleField=section&&section.title_field
if(titleField&&copy.fields[titleField]&&!Array.isArray(copy.fields[titleField]))copy.fields[titleField].value=String(copy.fields[titleField].value)+" (copy)"
return copy
}
function pfRefFields(index,targetSection){
const out=[]
index.sections.forEach((section)=>section.fields.forEach((field)=>{if((field.type==="record_ref"||field.type==="record_ref_list")&&field.ref===targetSection)out.push({section,field})}))
return out
}
function pfReferences(document,index,sectionId,recordId){
const out=[]
pfRefFields(index,sectionId).forEach(({section,field})=>{
const holds=(value)=>pfEntryValues(value).indexOf(recordId)>=0
if(!section.repeatable){if(holds(document.fields[field.path]))out.push({section:section.id,sectionLabel:section.label,recordId:"",recordTitle:"",field:field.id,fieldLabel:field.label});return}
;((document.records||{})[section.id]||[]).forEach((record)=>{if(record.id!==recordId&&holds((record.fields||{})[field.id]))out.push({section:section.id,sectionLabel:section.label,recordId:record.id,recordTitle:pfRecordTitle(record,section),field:field.id,fieldLabel:field.label})})
})
if(sectionId==="hosts"){const ports=(document.ports||[]).filter((port)=>port.host_id===recordId).length;if(ports)out.push({section:"ports",sectionLabel:"Ports",recordId:"",recordTitle:"",field:"host_id",fieldLabel:ports+" port"+(ports===1?"":"s"),ports})}
return out
}
function pfClearReferences(document,index,sectionId,recordId){
const strip=(value)=>{if(Array.isArray(value)){const kept=value.filter((entry)=>pfEntryValues(entry)[0]!==recordId);return kept.length?kept:undefined}return pfEntryValues(value)[0]===recordId?undefined:value}
pfRefFields(index,sectionId).forEach(({section,field})=>{
if(!section.repeatable){const next=strip(document.fields[field.path]);if(next===undefined)delete document.fields[field.path];else document.fields[field.path]=next;return}
;((document.records||{})[section.id]||[]).forEach((record)=>{if(!record.fields||record.fields[field.id]===undefined)return;const next=strip(record.fields[field.id]);if(next===undefined)delete record.fields[field.id];else record.fields[field.id]=next})
})
if(sectionId==="hosts")(document.ports||[]).forEach((port)=>{if(port.host_id===recordId)port.host_id=""})
}
function pfRemoveRecord(document,index,sectionId,recordId){
const list=(document.records||{})[sectionId]||[]
const position=list.findIndex((record)=>record.id===recordId)
if(position<0)return null
const removed=list.splice(position,1)[0]
if(!list.length)delete document.records[sectionId]
pfClearReferences(document,index,sectionId,recordId)
return {record:removed,position}
}
function pfSignature(state){return JSON.stringify([pfText(state.name),pfText(state.kind),pfText(state.engagement),state.document])}
function pfChanges(saved,current,index){
const out=[]
const same=(a,b)=>JSON.stringify(a===undefined?null:a)===JSON.stringify(b===undefined?null:b)
if(pfText(saved.name)!==pfText(current.name))out.push({key:"name",section:"",label:"Profile name"})
if(pfText(saved.kind)!==pfText(current.kind))out.push({key:"kind",section:"",label:"Profile type"})
if(pfText(saved.engagement)!==pfText(current.engagement))out.push({key:"engagement",section:"",label:"Engagement status"})
const a=saved.document||pfEmptyDocument(),b=current.document||pfEmptyDocument()
new Set(Object.keys(a.fields||{}).concat(Object.keys(b.fields||{}))).forEach((path)=>{if(same(a.fields[path],b.fields[path]))return;const field=index.fields.get(path),section=index.sections.get(path.split(".")[0]);out.push({key:path,section:section?section.id:path.split(".")[0],field:field?field.id:path.split(".")[1],recordId:"",label:(section?section.label:"")+", "+(field?field.label:path)})})
new Set(Object.keys(a.records||{}).concat(Object.keys(b.records||{}))).forEach((sectionId)=>{
const section=index.sections.get(sectionId)||{id:sectionId,label:sectionId}
const before=new Map(((a.records||{})[sectionId]||[]).map((record)=>[record.id,record])),after=new Map(((b.records||{})[sectionId]||[]).map((record)=>[record.id,record]))
after.forEach((record,id)=>{const old=before.get(id);if(!old){out.push({key:sectionId+":"+id,section:sectionId,recordId:id,label:section.label+", new: "+pfRecordTitle(record,section)});return}if(!same(old,record))out.push({key:sectionId+":"+id,section:sectionId,recordId:id,label:section.label+", "+pfRecordTitle(record,section)})})
before.forEach((record,id)=>{if(!after.has(id))out.push({key:sectionId+":"+id,section:sectionId,recordId:"",removed:true,label:section.label+", removed: "+pfRecordTitle(record,section)})})
})
const portsBefore=new Map((a.ports||[]).map((port)=>[port.id,port])),portsAfter=new Map((b.ports||[]).map((port)=>[port.id,port]))
const portLabel=(port)=>"Ports, "+port.port+"/"+port.protocol
portsAfter.forEach((port,id)=>{const old=portsBefore.get(id);if(!old||!same(old,port))out.push({key:"port:"+id,section:"ports",portId:id,label:portLabel(port)+(old?"":" added")})})
portsBefore.forEach((port,id)=>{if(!portsAfter.has(id))out.push({key:"port:"+id,section:"ports",removed:true,label:portLabel(port)+" removed"})})
new Set(Object.keys(a.element_values||{}).concat(Object.keys(b.element_values||{}))).forEach((name)=>{if(!same(a.element_values[name],b.element_values[name]))out.push({key:"element:"+name,section:PF_ELEMENTS_SECTION,label:"Command values, {"+name+"}"})})
new Set(Object.keys(a.defaults||{}).concat(Object.keys(b.defaults||{}))).forEach((name)=>{if(!same(a.defaults[name],b.defaults[name]))out.push({key:"default:"+name,section:PF_ELEMENTS_SECTION,label:"Default value of {"+name+"}"})})
if(!same(a.extra,b.extra))out.push({key:"extra",section:PF_EXTRA_SECTION,label:"Additional fields"})
return out
}
function pfApplyChange(target,mine,change){
const doc=target.document,source=mine.document
if(change.key==="name")target.name=mine.name
else if(change.key==="kind")target.kind=mine.kind
else if(change.key==="engagement")target.engagement=mine.engagement
else if(change.key==="extra")doc.extra=pfClone(source.extra)
else if(change.key.indexOf("element:")===0){const name=change.key.slice(8);if(source.element_values[name]===undefined)delete doc.element_values[name];else doc.element_values[name]=pfClone(source.element_values[name])}
else if(change.key.indexOf("default:")===0){const name=change.key.slice(8);if(source.defaults[name]===undefined)delete doc.defaults[name];else doc.defaults[name]=pfClone(source.defaults[name])}
else if(change.key.indexOf("port:")===0){const id=change.key.slice(5),port=(source.ports||[]).find((item)=>item.id===id);doc.ports=doc.ports||[];const position=doc.ports.findIndex((item)=>item.id===id);if(port&&position>=0)doc.ports[position]=pfClone(port);else if(port)doc.ports.push(pfClone(port));else if(position>=0)doc.ports.splice(position,1)}
else if(change.recordId!==undefined&&change.key.indexOf(":")>0){const sectionId=change.section,id=change.key.slice(sectionId.length+1),record=pfFindRecord(source,sectionId,id),list=(doc.records[sectionId]=doc.records[sectionId]||[]),position=list.findIndex((item)=>item.id===id);if(record){if(position>=0)list[position]=pfClone(record);else list.push(pfClone(record))}else if(position>=0)list.splice(position,1);if(!list.length)delete doc.records[sectionId]}
else{if(source.fields[change.key]===undefined)delete doc.fields[change.key];else doc.fields[change.key]=pfClone(source.fields[change.key])}
}
function pfSectionStats(document,index,sectionId){
if(sectionId==="ports"){const ports=document.ports||[],current=pfFreshPorts(ports).length;return {count:current,filled:current,started:ports.length>0,stale:ports.length-current,imported:ports.some((port)=>port.source&&port.source!=="manual")}}
if(sectionId===PF_EXTRA_SECTION){const total=(document.extra||[]).length;return {count:total,filled:total,started:total>0,imported:false}}
if(sectionId===PF_ELEMENTS_SECTION){const total=Object.keys(document.element_values||{}).length+Object.keys(document.defaults||{}).length;return {count:total,filled:total,started:total>0,imported:false}}
const section=index.sections.get(sectionId)
if(!section)return {count:0,filled:0,started:false,imported:false}
if(section.repeatable){const records=(document.records||{})[sectionId]||[];return {count:records.length,filled:records.length,started:records.length>0,imported:records.some((record)=>record.source&&record.source!=="manual")}}
let filled=0,imported=false
section.fields.forEach((field)=>{const value=(document.fields||{})[field.path];if(pfIsFilled(value)){filled++;if((Array.isArray(value)?value:[value]).some((entry)=>LoyaProfileValues.isImported(entry)))imported=true}})
return {count:filled,filled,started:filled>0,imported}
}
function pfCoverage(document,index,sectionIds){
const ids=(sectionIds||index.order).filter((id)=>id!==PF_ELEMENTS_SECTION)
const started=ids.filter((id)=>pfSectionStats(document,index,id).started).length
return {started,total:ids.length,text:started+" of "+ids.length+" sections started"}
}
function pfFreshPorts(ports){return (ports||[]).filter((port)=>port&&!port.stale)}
function pfCounts(document){
const records=document.records||{},ports=document.ports||[]
const listCount=(path)=>pfEntryValues((document.fields||{})[path]).length
return {hosts:(records.hosts||[]).length,ports:pfFreshPorts(ports).length,ports_open:pfFreshPorts(ports).filter((port)=>port.status==="open").length,domains:(records.domains||[]).length+listCount("online.domains"),employees:(records.employees||[]).length,applications:(records.applications||[]).length,findings:(records.findings||[]).length,addresses:listCount("network.ipv4_addresses")+listCount("network.ipv6_addresses")}
}
function pfErrorMessage(error){if(error&&typeof error==="object"&&error.message)return String(error.message);return pfText(error)}
function pfIsConflict(error){return /(^|\W)conflict:/i.test(pfErrorMessage(error))}
function pfParseErrors(error){
const message=pfErrorMessage(error),at=message.indexOf("errors:")
if(at<0)return null
try{const list=JSON.parse(message.slice(at+7).trim());return Array.isArray(list)?list:null}catch(_){return null}
}
function pfErrorKey(path,recordId){return (recordId?recordId+"|":"")+pfText(path)}
function pfErrorMap(errors){
const map=new Map()
;(errors||[]).forEach((error)=>{const key=pfErrorKey(error.path,error.record_id);const text=(error.index!==undefined&&error.index!==null&&error.index!==""?"Value "+(Number(error.index)+1)+": ":"")+pfText(error.message);map.set(key,map.has(key)?map.get(key)+". "+text:text)})
return map
}
function pfErrorSection(error){const path=pfText(error&&error.path);if(!path||path==="name"||path==="kind")return "";if(path.indexOf("element:")===0||path.indexOf("element_values")===0||path.indexOf("defaults")===0)return PF_ELEMENTS_SECTION;if(path.indexOf("extra")===0)return PF_EXTRA_SECTION;if(path.indexOf("ports")===0)return "ports";return path.split(".")[0]}
function pfElementOwnValues(document,name){const wanted=pfText(name).toLowerCase(),values=(document&&document.element_values)||{};const key=Object.keys(values).find((item)=>item.toLowerCase()===wanted);return key?values[key]||[]:[]}
function pfElementHasValues(row,document){return !!row&&(Number(row.candidate_count)>0||pfElementOwnValues(document,row.name).length>0)}
function pfElementGroups(rows,document){const filled=[],empty=[];(rows||[]).forEach((row)=>(pfElementHasValues(row,document)?filled:empty).push(row));return {filled,empty}}
function pfElementClick(ui,hit){
const state={open:pfText(ui&&ui.open),showEmpty:!!(ui&&ui.showEmpty)}
if(!hit||hit.inBody)return state
if(hit.group){state.showEmpty=!state.showEmpty;return state}
if(hit.head)state.open=state.open===hit.head?"":hit.head
return state
}
function pfDraftKey(key){return pfText(key)||"new"}
function pfDraftCall(path,args){if(typeof bridgeCall!=="function")return Promise.resolve(null);try{return Promise.resolve(bridgeCall(path,args)).catch(()=>null)}catch(_){return Promise.resolve(null)}}
function pfDraftSave(key,data){const entry=Object.assign({at:Date.now()},pfClone(data));pfDrafts.set(pfDraftKey(key),entry);return pfDraftCall("profiles.draft_save",[pfDraftKey(key),entry,Number(entry.revision)||0])}
function pfDraftGet(key){return pfDrafts.get(pfDraftKey(key))||null}
function pfDraftLoad(key){const found=pfDraftGet(key);if(found)return Promise.resolve(found);return pfDraftCall("profiles.draft_get",[pfDraftKey(key)]).then((stored)=>{const data=stored&&stored.data;if(!data||!data.state||typeof data.state!=="object")return null;pfDrafts.set(pfDraftKey(key),data);return data})}
function pfDraftDrop(key){pfDrafts.delete(pfDraftKey(key));return pfDraftCall("profiles.draft_drop",[pfDraftKey(key)])}
function pfImportItems(document,importId){
const out=[],wanted=pfText(importId)
if(!wanted||!document)return out
const entries=(stored)=>Array.isArray(stored)?stored:stored&&typeof stored==="object"?[stored]:[]
Object.keys(document.fields||{}).forEach((path)=>entries(document.fields[path]).forEach((entry)=>{if(entry&&entry.import_id===wanted)out.push({kind:"value",path,recordId:"",value:entry.masked?"Hidden value":pfText(entry.value)})}))
Object.keys(document.records||{}).forEach((sectionId)=>((document.records||{})[sectionId]||[]).forEach((record)=>{if(!record)return;if(record.import_id===wanted){out.push({kind:"record",path:sectionId,recordId:record.id,value:record.id});return}Object.keys(record.fields||{}).forEach((fieldId)=>entries(record.fields[fieldId]).forEach((entry)=>{if(entry&&entry.import_id===wanted)out.push({kind:"value",path:sectionId+"."+fieldId,recordId:record.id,value:pfText(entry.value)})}))}))
Object.keys(document.element_values||{}).forEach((name)=>entries(document.element_values[name]).forEach((entry)=>{if(entry&&entry.import_id===wanted)out.push({kind:"value",path:"element:"+name,recordId:"",value:entry.masked||entry.secret?"Hidden value":pfText(entry.value)})}))
;(document.ports||[]).forEach((port)=>{if(port&&port.import_id===wanted)out.push({kind:"port",path:"ports",recordId:"",value:port.port+"/"+(port.protocol||"tcp")})})
return out
}
function pfImportCounts(items){const counts={values:0,records:0,ports:0,stale:0};(items||[]).forEach((item)=>{counts[item.kind==="record"?"records":item.kind==="port"?"ports":item.kind==="stale"?"stale":"values"]++});return counts}
function pfUndoImportLocal(document,index,importId){
const wanted=pfText(importId),removed={values:0,records:0,ports:0,stale:0}
if(!wanted||!document)return removed
const strip=(container,key)=>{const stored=container[key];if(Array.isArray(stored)){const kept=stored.filter((entry)=>!(entry&&entry.import_id===wanted));removed.values+=stored.length-kept.length;if(kept.length)container[key]=kept;else delete container[key]}else if(stored&&typeof stored==="object"&&stored.import_id===wanted){delete container[key];removed.values++}}
Object.keys(document.fields||{}).forEach((path)=>strip(document.fields,path))
Object.keys(document.element_values||{}).forEach((name)=>strip(document.element_values,name))
Object.keys(document.records||{}).forEach((sectionId)=>{const gone=((document.records||{})[sectionId]||[]).filter((record)=>record&&record.import_id===wanted).map((record)=>record.id);((document.records||{})[sectionId]||[]).forEach((record)=>{if(record&&record.import_id!==wanted&&record.fields)Object.keys(record.fields).forEach((fieldId)=>strip(record.fields,fieldId))});gone.forEach((recordId)=>{if(pfRemoveRecord(document,index,sectionId,recordId))removed.records++})})
const before=(document.ports||[]).length
document.ports=(document.ports||[]).filter((port)=>!(port&&port.import_id===wanted))
removed.ports=before-document.ports.length
document.imports=(document.imports||[]).filter((item)=>!(item&&item.id===wanted))
return removed
}
function pfBulkImportEntry(bulk){const count=Number(bulk&&bulk.count)||0;return {id:pfText(bulk&&bulk.id),source:pfText(bulk&&bulk.source)||"manual",format:"bulk",label:pfText(bulk&&bulk.label).slice(0,200)||"Bulk add",imported_at:LoyaProfileValues.nowIso(),by:"operator",counts:{values:count,records:0,ports:0,skipped:0}}}
function pfFinderEntries(document,index,sectionIds){
const out=[]
const add=(entry)=>{entry.haystack=(entry.label+" "+entry.sectionLabel+" "+(entry.aliases||"")+" "+entry.values.join(" ")).toLowerCase();entry.snippet=entry.values.length?pfSummaryText(entry.values.map(pfText),3):"empty";out.push(entry)}
sectionIds.forEach((sectionId)=>{
const section=index.sections.get(sectionId)
if(!section)return
if(section.repeatable){
const records=(document.records||{})[sectionId]||[]
add({sectionId,fieldId:"",recordId:"",label:section.label,sectionLabel:section.label,aliases:(section.record_label||"")+" records",values:records.length?[records.length+" records"]:[]})
records.forEach((record)=>{const values=[];section.fields.forEach((field)=>pfDisplayValue(document,index,field,(record.fields||{})[field.id]).forEach((value)=>values.push(value)));add({sectionId,fieldId:"",recordId:record.id,label:pfRecordTitle(record,section),sectionLabel:section.label,aliases:section.record_label||"",values})})
section.fields.forEach((field)=>add({sectionId,fieldId:field.id,recordId:"",label:field.label,sectionLabel:section.label,aliases:(PF_ALIASES[field.type]||"")+" "+pfText(field.aliases),values:[]}))
return
}
section.fields.forEach((field)=>add({sectionId,fieldId:field.id,recordId:"",label:field.label,sectionLabel:section.label,aliases:(PF_ALIASES[field.type]||"")+" "+pfText(field.aliases),values:pfDisplayValue(document,index,field,(document.fields||{})[field.path])}))
})
return out
}
function pfFinderSearch(entries,query,limit){
const tokens=pfText(query).toLowerCase().split(/\s+/).filter(Boolean)
if(!tokens.length)return []
const scored=[]
entries.forEach((entry,order)=>{
if(!tokens.every((token)=>entry.haystack.indexOf(token)>=0))return
const label=entry.label.toLowerCase()
const score=label.indexOf(tokens[0])===0?0:tokens.every((token)=>label.indexOf(token)>=0)?1:2
let snippet=entry.snippet
if(score===2&&entry.values.length){const hit=entry.values.find((value)=>tokens.some((token)=>pfText(value).toLowerCase().indexOf(token)>=0));if(hit!==undefined)snippet=pfText(hit)}
scored.push({entry,score,order,snippet})
})
scored.sort((x,y)=>x.score-y.score||x.order-y.order)
return scored.slice(0,limit||60).map((item)=>Object.assign({},item.entry,{snippet:item.snippet,score:item.score}))
}
function pfSectionMatchCounts(results){const counts={};results.forEach((result)=>{counts[result.sectionId]=(counts[result.sectionId]||0)+1});return counts}
function pfSizeClasses(width,height){
const out=[]
if(width>=1180)out.push("is-wide")
if(width>0&&width<900)out.push("is-narrow")
if(width>0&&width<680)out.push("is-compact")
if(height>0&&height<560)out.push("is-short")
return out
}
function pfTextareaRows(value){const lines=pfText(value).split("\n").length+Math.floor(pfText(value).length/90);return Math.max(3,Math.min(12,lines))}
function pfIsExpiryField(field){return /expir|valid_until|retention_date|end_date/.test(pfText(field&&field.id))}
function pfIsPast(dateText){const today=new Date().toISOString().slice(0,10);return /^\d{4}-\d{2}-\d{2}$/.test(pfText(dateText))&&pfText(dateText)<today}
function pfPayload(state){return {name:pfText(state.name).trim(),kind:state.kind||PF_DEFAULT_KIND,engagement_status:state.engagement||"not_started",document:pfClone(state.document)}}
if(typeof module!=="undefined"&&module.exports)module.exports={pfElementOwnValues,pfElementHasValues,pfElementGroups,pfElementClick,pfIndexCatalog,pfResolveOptions,pfKindSections,pfKindLabel,pfEmptyDocument,pfNormalizeDocument,pfIsFilled,pfFindRecord,pfGetValue,pfSetValue,pfScalarEntry,pfEntryValues,pfRecordTitle,pfDisplayValue,pfSummaryText,pfRecordSubtitles,pfNewRecord,pfRecordIsEmpty,pfDuplicateRecord,pfReferences,pfClearReferences,pfRemoveRecord,pfSignature,pfChanges,pfApplyChange,pfSectionStats,pfCoverage,pfCounts,pfErrorMessage,pfIsConflict,pfParseErrors,pfErrorKey,pfErrorMap,pfErrorSection,pfDraftSave,pfDraftGet,pfDraftDrop,pfDraftLoad,pfFreshPorts,pfImportItems,pfImportCounts,pfUndoImportLocal,pfBulkImportEntry,pfFinderEntries,pfFinderSearch,pfSectionMatchCounts,pfSizeClasses,pfTextareaRows,pfIsExpiryField,pfIsPast,pfPayload,pfClone,PF_DEFAULT_KIND,PF_ELEMENTS_SECTION,PF_EXTRA_SECTION,PF_ENGAGEMENT}
