const OTC_KINDS=[{id:"all",label:"Everything"},{id:"import",label:"Imports"},{id:"change",label:"Changes"}]
const OTC_RANGES=[{id:"any",label:"Any time",days:0},{id:"1",label:"24 hours",days:1},{id:"7",label:"7 days",days:7},{id:"30",label:"30 days",days:30},{id:"custom",label:"Custom",days:0}]
const OTC_CHANGES={added:{label:"Added",tone:"added"},changed:{label:"Changed",tone:"changed"},removed:{label:"Removed",tone:"removed"},stale:{label:"Stale",tone:"stale"}}
const OTC_COUNT_WORDS=[["values","value","values"],["records","record","records"],["ports","port","ports"],["skipped","skipped","skipped"],["values_new","new value","new values"],["records_new","new record","new records"],["records_updated","updated record","updated records"],["ports_new","new port","new ports"],["ports_updated","updated port","updated ports"],["ports_stale","stale port","stale ports"],["values_dup","already known","already known"],["invalid","invalid","invalid"],["warnings","warning","warnings"]]
const OTC_WEEKDAYS=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"]
const OTC_PAGE=150
const OTC_ITEMS_MAX=2000
const OTC_DAY=86400000
const OTC_DATE_PATTERN=/^\d{4}-\d{2}-\d{2}$/
function otcCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("./osint_core.js")}
function otcText(value){return value===undefined||value===null?"":String(value)}
function otcNumbers(raw){
const out={}
if(!raw||typeof raw!=="object"||Array.isArray(raw))return out
Object.keys(raw).slice(0,40).forEach((key)=>{const count=Number(raw[key]);if(typeof raw[key]!=="boolean"&&isFinite(count)&&count>0)out[key]=Math.floor(count)})
return out
}
function otcTypeCounts(raw){
const core=otcCore()
const counts=otcNumbers(raw),out={}
Object.keys(counts).forEach((key)=>{const type=core.oscTypeId(key);if(core.OSC_TYPES.some((entry)=>entry.id===type))out[type]=(out[type]||0)+counts[key]})
return out
}
function otcNormalize(raw){
const core=otcCore()
const source=raw&&typeof raw==="object"?raw:{}
const items=[]
core.oscList(source.items).forEach((entry,position)=>{
if(!entry||typeof entry!=="object"||items.length>=OTC_ITEMS_MAX)return
const at=otcText(entry.at),time=core.oscTime(at)
if(!time)return
if(entry.kind==="import"){
items.push({key:"import:"+otcText(entry.import_id)+":"+position,kind:"import",at,time,title:otcText(entry.title)||core.oscSourceLabel(entry.source)+" import",source:otcText(entry.source).toLowerCase(),importId:otcText(entry.import_id),by:otcText(entry.by),counts:otcNumbers(entry.counts),osint:otcNumbers(entry.osint),types:otcTypeCounts(entry.types),added:otcTypeCounts(entry.added),evidence:otcText(entry.evidence_uid),undone:entry.undone===true})
return
}
if(entry.kind!=="change")return
const change=Object.prototype.hasOwnProperty.call(OTC_CHANGES,entry.change)?entry.change:"changed"
items.push({key:"change:"+(entry.id===undefined||entry.id===null?position:otcText(entry.id)),kind:"change",at,time,title:otcText(entry.title),ref:otcText(entry.ref),exists:entry.exists===true,type:core.oscTypeId(entry.type),label:otcText(entry.label),path:otcText(entry.path),change,oldValue:otcText(entry.old_value),newValue:otcText(entry.new_value),source:otcText(entry.source).toLowerCase(),importId:otcText(entry.import_id),by:otcText(entry.by)})
})
items.sort((first,second)=>second.time-first.time)
return {items,truncated:source.truncated===true}
}
function otcEmptyFilters(){return {kind:"all",types:[],sources:[],range:"any",since:"",until:""}}
function otcNormalizeFilters(filters){
const core=otcCore()
const source=filters&&typeof filters==="object"?filters:{}
const types=core.oscList(source.types).map(core.oscTypeId).filter((type,position,list)=>core.OSC_TYPES.some((entry)=>entry.id===type)&&list.indexOf(type)===position)
const sources=core.oscList(source.sources).map((item)=>otcText(item).trim().toLowerCase()).filter((item,position,list)=>/^[a-z0-9_-]{1,40}$/.test(item)&&list.indexOf(item)===position).slice(0,50)
const range=OTC_RANGES.some((entry)=>entry.id===source.range)?source.range:"any"
const since=OTC_DATE_PATTERN.test(otcText(source.since))?source.since:"",until=OTC_DATE_PATTERN.test(otcText(source.until))?source.until:""
const swapped=since&&until&&since>until
return {kind:OTC_KINDS.some((entry)=>entry.id===source.kind)?source.kind:"all",types,sources,range,since:range==="custom"?(swapped?until:since):"",until:range==="custom"?(swapped?since:until):""}
}
function otcActiveCount(filters){
const clean=otcNormalizeFilters(filters)
return (clean.kind!=="all"?1:0)+clean.types.length+clean.sources.length+(clean.range!=="any"&&(clean.range!=="custom"||clean.since||clean.until)?1:0)
}
function otcDayKey(time){
const date=new Date(time)
return date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0")+"-"+String(date.getDate()).padStart(2,"0")
}
function otcDayStart(key){const parts=otcText(key).split("-").map(Number);return new Date(parts[0],parts[1]-1,parts[2]).getTime()}
function otcBounds(filters,now){
const clean=otcNormalizeFilters(filters)
const current=now||Date.now()
if(clean.range==="custom")return {from:clean.since?otcDayStart(clean.since):0,to:clean.until?otcDayStart(clean.until)+OTC_DAY-1:0}
const range=OTC_RANGES.find((entry)=>entry.id===clean.range)
return {from:range&&range.days?current-range.days*OTC_DAY:0,to:0}
}
function otcQuery(filters,now){
const clean=otcNormalizeFilters(filters),bounds=otcBounds(clean,now)
const stamp=(time)=>new Date(time).toISOString().slice(0,10)
return {since:bounds.from?stamp(bounds.from-OTC_DAY):"",until:bounds.to?stamp(bounds.to+OTC_DAY):"",types:clean.types.filter((type)=>type!=="credential"),sources:clean.sources}
}
function otcFilter(items,filters,now){
const clean=otcNormalizeFilters(filters),bounds=otcBounds(clean,now)
return (items||[]).filter((item)=>{
if(clean.kind!=="all"&&item.kind!==clean.kind)return false
if(clean.types.length&&!(item.kind==="change"?clean.types.indexOf(item.type)>=0:clean.types.some((type)=>item.types&&item.types[type]>0)))return false
if(clean.sources.length&&clean.sources.indexOf(item.source)<0)return false
if(bounds.from&&item.time<bounds.from)return false
if(bounds.to&&item.time>bounds.to)return false
return true
})
}
function otcDayLabel(key,now){
const core=otcCore()
const current=now||Date.now()
const start=otcDayStart(key)
const today=otcDayStart(otcDayKey(current))
const text=core.oscFormatDate(start,current,true)
if(start===today)return "Today, "+text
if(start===otcDayStart(otcDayKey(today-OTC_DAY/2)))return "Yesterday, "+text
return OTC_WEEKDAYS[new Date(start).getDay()]+", "+text
}
function otcGroup(items,now){
const groups=[]
let current=null
;(items||[]).forEach((item)=>{
const day=otcDayKey(item.time)
if(!current||current.day!==day){current={day,label:otcDayLabel(day,now),items:[],imports:0,changes:0};groups.push(current)}
current.items.push(item)
if(item.kind==="import")current.imports++;else current.changes++
})
return groups
}
function otcGroupSummary(group){
const core=otcCore()
return [group.imports?core.oscPlural(group.imports,"import"):"",group.changes?core.oscPlural(group.changes,"change"):""].filter(Boolean).join(", ")
}
function otcTimeText(time){const date=new Date(time);return String(date.getHours()).padStart(2,"0")+":"+String(date.getMinutes()).padStart(2,"0")}
function otcCountParts(item){
const parts=[]
OTC_COUNT_WORDS.forEach((entry)=>{const count=item.counts[entry[0]];if(count)parts.push(count+" "+(count===1?entry[1]:entry[2]))})
if(item.osint.held)parts.push(item.osint.held+" held for review")
if(item.osint.credentials)parts.push(item.osint.credentials+(item.osint.credentials===1?" credential":" credentials")+" sent to Loot")
return parts
}
function otcTypeParts(counts){
const core=otcCore()
const order=core.OSC_TYPES.map((type)=>type.id)
return Object.keys(counts||{}).sort((first,second)=>order.indexOf(first)-order.indexOf(second)).map((type)=>{const info=core.oscType(type);return counts[type]+" "+(counts[type]===1?info.label:info.plural).toLowerCase()})
}
function otcImportText(item){
const found=item.added&&Object.keys(item.added).length?item.added:null
const extra=[item.osint.held?item.osint.held+" held for review":"",item.osint.credentials?item.osint.credentials+(item.osint.credentials===1?" credential":" credentials")+" sent to Loot":""].filter(Boolean)
if(found){
const parts=otcTypeParts(found)
return parts.slice(0,5).join(", ")+(parts.length>5?" and more":"")+" added"+(extra.length?", "+extra.join(", "):"")
}
const main=otcCountParts(item).filter((part)=>!/already known|invalid|warning|skipped/.test(part))
return main.length?main.slice(0,4).join(", "):"Nothing new"
}
function otcEntityOf(item,byRef){
const core=otcCore()
const known=byRef&&typeof byRef.get==="function"?byRef.get(item.ref):null
if(known)return known
const info=core.oscType(item.type)
return {ref:item.ref,type:item.type,label:item.label,personal:info.personal,masked:false}
}
function otcSubject(item,byRef,reveal){
const core=otcCore()
if(item.kind!=="change")return ""
if(!item.label)return item.exists?core.oscType(item.type).label:"Removed "+core.oscType(item.type).label.toLowerCase()
return core.oscDisplayLabel(otcEntityOf(item,byRef),reveal===true)
}
function otcChangeText(item,byRef,reveal){
const core=otcCore()
const entity=otcEntityOf(item,byRef)
const row={path:item.path,change:item.change,old_value:item.oldValue,new_value:item.newValue}
if(reveal===true||entity.masked===true)return core.oscHistoryText(row,entity,reveal===true)
const field=item.path.split(".").pop()
const hide=(value)=>{
if(!value)return ""
const kind=core.oscFieldKind(field)||core.oscGuessKind(value)
if(kind)return core.oscMask(kind,value)
return entity.personal===true&&value===entity.label?core.oscDisplayLabel(entity,false):value
}
return core.oscHistoryText({path:item.path,change:item.change,old_value:hide(item.oldValue),new_value:hide(item.newValue)},Object.assign({},entity,{masked:true}),false)
}
function otcFacets(items){
const core=otcCore()
const sources=new Map(),types=new Map()
;(items||[]).forEach((item)=>{
if(item.source)sources.set(item.source,(sources.get(item.source)||0)+1)
if(item.kind==="change")types.set(item.type,(types.get(item.type)||0)+1)
})
const order=core.OSC_TYPES.map((type)=>type.id)
return {sources:Array.from(sources.keys()).sort().map((id)=>({id,label:core.oscSourceLabel(id),count:sources.get(id)})),types:Array.from(types.keys()).sort((first,second)=>(order.indexOf(first)<0?99:order.indexOf(first))-(order.indexOf(second)<0?99:order.indexOf(second))).map((id)=>({id,label:core.oscType(id).plural,count:types.get(id)}))}
}
function otcToggle(list,value){const next=(list||[]).filter((item)=>item!==value);if(next.length===(list||[]).length)next.push(value);return next}
function otcResultText(shown,total,truncated){
const core=otcCore()
if(!total)return ""
return (shown===total?core.oscPlural(total,"entry","entries"):shown+" of "+core.oscPlural(total,"entry","entries"))+(truncated?", older entries are not loaded":"")
}
const LoyaOsintTimelineCore={OTC_KINDS,OTC_RANGES,OTC_CHANGES,OTC_PAGE,OTC_ITEMS_MAX,otcNormalize,otcEmptyFilters,otcNormalizeFilters,otcActiveCount,otcDayKey,otcDayStart,otcBounds,otcQuery,otcFilter,otcDayLabel,otcGroup,otcGroupSummary,otcTimeText,otcCountParts,otcTypeCounts,otcTypeParts,otcImportText,otcEntityOf,otcSubject,otcChangeText,otcFacets,otcToggle,otcResultText}
if(typeof window!=="undefined")window.LoyaOsintTimelineCore=LoyaOsintTimelineCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintTimelineCore
