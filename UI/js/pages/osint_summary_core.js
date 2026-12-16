const OSM_KINDS=[{id:"retype",label:"Change type",accept:"Make it",icon:"osint-review"},{id:"link",label:"Link",accept:"Link them",icon:"osint-link"},{id:"merge",label:"Merge",accept:"Merge",icon:"osint-merge"}]
const OSM_TYPE_LABELS={text:"Text note",person:"Person",email:"Email",phone:"Phone",domain:"Domain",host:"Host",account:"Account",username:"Username",asn:"ASN",document:"Document",image:"Image",breach:"Breach",certificate:"Certificate",organization:"Organization",target:"Target",finding:"Finding"}
const OSM_TYPE_PLURALS={text:"Text notes",person:"People",email:"Emails",phone:"Phones",domain:"Domains",host:"Hosts",account:"Accounts",username:"Usernames",asn:"ASNs",document:"Documents",image:"Images",breach:"Breaches",certificate:"Certificates",organization:"Organizations",target:"Targets",finding:"Findings"}
const OSM_TEXT_MAX=400
const OSM_ITEMS_MAX=300
function osmText(value,limit){return (value===undefined||value===null||typeof value==="object"?"":String(value)).slice(0,limit||OSM_TEXT_MAX)}
function osmNumber(value,high){const number=Math.floor(Number(value));return isFinite(number)&&number>0?Math.min(number,high||1000000):0}
function osmPercent(value){const number=Math.round(Number(value));return value===null||value===undefined||value===""||typeof value==="boolean"||!isFinite(number)||number<0?-1:Math.min(100,number)}
function osmList(value){return Array.isArray(value)?value:[]}
function osmTypeId(value){const id=osmText(value,30).toLowerCase();return /^[a-z_]{1,30}$/.test(id)?id:""}
function osmTypeLabel(type,many){const id=osmTypeId(type);const found=(many?OSM_TYPE_PLURALS:OSM_TYPE_LABELS)[id];return found||(id?id.charAt(0).toUpperCase()+id.slice(1).replace(/_/g," "):"Other")}
function osmKind(id){return OSM_KINDS.find((kind)=>kind.id===id)||null}
function osmNormalizeSuggestion(raw){
const source=raw&&typeof raw==="object"?raw:{}
const kind=osmKind(osmText(source.kind,20).toLowerCase())
const id=Math.floor(Number(source.id))
const ref=osmText(source.ref,200)
const text=osmText(source.text)
if(!kind||!isFinite(id)||id<1||!ref||!text)return null
const proposed=source.proposed&&typeof source.proposed==="object"&&!Array.isArray(source.proposed)?source.proposed:{}
const confidence=osmText(source.confidence,10).toLowerCase()
return {id,ref,kind:kind.id,text,maskedText:osmText(source.masked_text)||text,confidence:["sure","likely","maybe"].indexOf(confidence)>=0?confidence:"sure",proposed:{type:osmTypeId(proposed.type),toRef:osmText(proposed.to_ref,200),intoRef:osmText(proposed.into_ref,200),relation:osmText(proposed.relation,40)}}
}
function osmNormalizeSuggestions(raw){
const source=raw&&typeof raw==="object"?raw:{}
const seen=new Set()
const items=osmList(source.items).slice(0,OSM_ITEMS_MAX).map(osmNormalizeSuggestion).filter((item)=>{if(!item||seen.has(item.id))return false;seen.add(item.id);return true})
const settings=source.settings&&typeof source.settings==="object"?source.settings:{}
return {items,total:items.length,applySure:settings.apply_sure_suggestions===true,writable:source.writable===true}
}
function osmSuggestionText(item,reveal){return item?(reveal===true?item.text:item.maskedText):""}
function osmSuggestionsFor(items,ref,root){return osmList(items).filter((item)=>item&&(root===true||item.ref===ref))}
function osmAcceptLabel(item){
const kind=osmKind(item&&item.kind)
if(!kind)return "Accept"
if(kind.id==="retype"&&item.proposed&&item.proposed.type)return "Make it "+(/^[aeio]/i.test(osmTypeLabel(item.proposed.type))?"an ":"a ")+osmTypeLabel(item.proposed.type)
return kind.accept
}
function osmTone(percent){const value=osmPercent(percent);return value<0?"none":value<40?"low":value<75?"mid":"high"}
function osmCompletenessText(entity){
const source=entity&&typeof entity==="object"?entity:{}
const percent=osmPercent(source.completeness)
if(source.to_sort===true)return "To sort: this note has no type yet"
if(percent<0)return ""
const missing=osmList(source.missing).length
return percent>=100||!missing?"All key fields are filled":percent+"% complete, "+missing+" key "+(missing===1?"field":"fields")+" missing"
}
function osmNormalizeSummary(raw){
const source=raw&&typeof raw==="object"?raw:{}
const counts=source.counts&&typeof source.counts==="object"?source.counts:{}
const completeness=source.completeness&&typeof source.completeness==="object"?source.completeness:{}
const byType=completeness.by_type&&typeof completeness.by_type==="object"?completeness.by_type:{}
const rows=Object.keys(counts).map((key)=>({type:osmTypeId(key),count:osmNumber(counts[key]),completeness:osmPercent(byType[key])})).filter((row)=>row.type&&row.count).sort((first,second)=>second.count-first.count||first.type.localeCompare(second.type)).slice(0,30)
const missing=osmList(source.missing_top).slice(0,12).map((row)=>{const item=row&&typeof row==="object"?row:{};return {type:osmTypeId(item.type),label:osmText(item.label,80),count:osmNumber(item.count)}}).filter((row)=>row.type&&row.label&&row.count)
const least=osmList(source.least_complete).slice(0,10).map((row)=>{const item=row&&typeof row==="object"?row:{};return {ref:osmText(item.ref,200),type:osmTypeId(item.type),label:osmText(item.label,200),personal:item.personal===true,completeness:osmPercent(item.completeness),missing:osmList(item.missing).slice(0,12).map((text)=>osmText(text,80)).filter(Boolean)}}).filter((row)=>row.ref&&row.type)
const settings=source.settings&&typeof source.settings==="object"?source.settings:{}
return {targetId:osmText(source.target_id,120),total:osmNumber(source.total),rows,overall:osmPercent(completeness.overall),profile:osmPercent(completeness.profile),profileMissing:osmList(completeness.profile_missing).slice(0,12).map((text)=>osmText(text,80)).filter(Boolean),toSort:osmNumber(source.to_sort),unchecked:osmNumber(source.unchecked),held:osmNumber(source.held),suggestions:osmNumber(source.suggestions),missing,least,applySure:settings.apply_sure_suggestions===true,writable:source.writable===true}
}
function osmWaiting(summary){
const source=summary||{}
const parts=[]
const add=(count,one,many)=>{if(count)parts.push(count+" "+(count===1?one:many))}
add(source.toSort,"note to sort","notes to sort")
add(source.suggestions,"suggestion waiting","suggestions waiting")
add(source.held,"item held for review","items held for review")
add(source.unchecked,"result to check","results to check")
return parts
}
function osmDecisionToast(answer,item){
const source=answer&&typeof answer==="object"?answer:{}
if(source.status==="dismissed")return {text:"Suggestion dismissed. It will not come back.",kind:"info"}
if(source.held===true)return {text:osmText(source.message,300)||"This item is held for review. Open the review queue to keep or skip it.",kind:"info"}
const kind=item?item.kind:osmText(source.kind,20)
return {text:kind==="merge"?"Merged":kind==="link"?"Linked":"Type changed",kind:"success"}
}
const LoyaOsintSummaryCore={OSM_KINDS,OSM_TYPE_LABELS,osmText,osmNumber,osmPercent,osmTypeLabel,osmKind,osmNormalizeSuggestion,osmNormalizeSuggestions,osmSuggestionText,osmSuggestionsFor,osmAcceptLabel,osmTone,osmCompletenessText,osmNormalizeSummary,osmWaiting,osmDecisionToast}
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintSummaryCore
