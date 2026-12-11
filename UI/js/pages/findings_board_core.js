const FindingsBoardCore=(()=>{
const COLUMNS=["new","confirmed","reported","retest","fixed"]
const COLUMN_LABELS={new:"New",confirmed:"Confirmed",reported:"Reported",retest:"Retest",fixed:"Fixed"}
const SEVERITIES=["critical","high","medium","low","info"]
const SEVERITY_LABELS={critical:"Critical",high:"High",medium:"Medium",low:"Low",info:"Info"}
const RETEST_LABELS={not_tested:"Not tested",fixed:"Fixed",partially_fixed:"Partially fixed",not_fixed:"Not fixed"}
const SORTS=["severity","updated","age","title","report"]
const SORT_LABELS={severity:"Highest severity",updated:"Recently updated",age:"Oldest first",title:"Title",report:"Report"}
const REOPEN_RESULTS=["not_fixed","partially_fixed"]
const PAGE_SIZE=60
const TEXT_LIMIT=200
function text(value){return typeof value==="string"?value:""}
function pick(value,allowed,fallback){const key=text(value).trim().toLowerCase();return allowed.indexOf(key)>=0?key:fallback}
function normColumn(value){return pick(value,COLUMNS,"")}
function normSort(value){return pick(value,SORTS,"severity")}
function normFilters(filters){
const source=filters&&typeof filters==="object"?filters:{}
const report=Number(source.report)
return {query:text(source.query).slice(0,TEXT_LIMIT),project:text(source.project).slice(0,64),report:Number.isInteger(report)&&report>0?report:0,severity:pick(source.severity,SEVERITIES,""),target:text(source.target).slice(0,TEXT_LIMIT),sort:normSort(source.sort)}
}
function filtersActive(filters){const clean=normFilters(filters);return !!(clean.query.trim()||clean.project||clean.report||clean.severity||clean.target)}
function parseTime(value){
const raw=text(value).trim()
if(!raw)return NaN
return Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(raw)?raw:raw.replace(" ","T")+"Z")
}
function ageLabel(value,now){
const time=parseTime(value)
if(isNaN(time))return ""
const minutes=Math.max(0,Math.floor(((now===undefined?Date.now():now)-time)/60000))
if(minutes<60)return minutes<1?"now":minutes+"m"
const hours=Math.floor(minutes/60)
if(hours<24)return hours+"h"
const days=Math.floor(hours/24)
if(days<60)return days+"d"
if(days<730)return Math.floor(days/30)+"mo"
return Math.floor(days/365)+"y"
}
function normCard(card){
const source=card&&typeof card==="object"?card:{}
const list=(value)=>Array.isArray(value)?value.map(text).filter(Boolean):[]
const score=typeof source.cvss_score==="number"&&isFinite(source.cvss_score)?source.cvss_score:null
const move=source.last_move&&typeof source.last_move==="object"?{at:text(source.last_move.at),by:text(source.last_move.by),from:normColumn(source.last_move.from),to:normColumn(source.last_move.to),action:source.last_move.action==="merge"?"merge":"move",count:Math.max(0,Math.floor(Number(source.last_move.count)||0))}:null
return {id:Number(source.id)||0,uid:text(source.uid),report_id:Number(source.report_id)||0,report_title:text(source.report_title)||"Untitled report",project_uid:text(source.project_uid),title:text(source.title)||"Untitled finding",severity:pick(source.severity,SEVERITIES,"info"),cvss_score:score,column:normColumn(source.column)||"new",status:text(source.status),accepted:source.accepted===true,retest_status:pick(source.retest_status,Object.keys(RETEST_LABELS),""),retest_date:text(source.retest_date),is_retest:source.is_retest===true,targets:list(source.targets),tags:list(source.tags),evidence_count:Math.max(0,Math.floor(Number(source.evidence_count)||0)),created_at:text(source.created_at),updated_at:text(source.updated_at),last_move:move,moves:Math.max(0,Math.floor(Number(source.moves)||0)),found_by:list(source.found_by),merged:Math.max(0,Math.floor(Number(source.merged)||0))}
}
function normCards(cards){
const seen=new Set()
return (Array.isArray(cards)?cards:[]).map(normCard).filter((card)=>{if(!card.id||seen.has(card.id))return false;seen.add(card.id);return true})
}
function haystack(card){return [card.title,card.report_title,SEVERITY_LABELS[card.severity],COLUMN_LABELS[card.column],RETEST_LABELS[card.retest_status]||"",card.accepted?"risk accepted":""].concat(card.targets,card.tags,card.found_by).join("\n").toLowerCase()}
function filterCards(cards,filters){
const clean=normFilters(filters)
const words=clean.query.toLowerCase().split(/\s+/).filter(Boolean)
const target=clean.target.toLowerCase()
return (cards||[]).filter((card)=>{
if(clean.project&&card.project_uid!==clean.project)return false
if(clean.report&&card.report_id!==clean.report)return false
if(clean.severity&&card.severity!==clean.severity)return false
if(target&&!card.targets.some((name)=>name.toLowerCase()===target))return false
if(!words.length)return true
const hay=haystack(card)
return words.every((word)=>hay.indexOf(word)>=0)
})
}
function severityRank(severity){const index=SEVERITIES.indexOf(severity);return index<0?SEVERITIES.length:index}
function timeOf(value){const time=parseTime(value);return isNaN(time)?0:time}
function compareText(first,second){const left=first.toLowerCase(),right=second.toLowerCase();return left<right?-1:left>right?1:0}
function sortCards(cards,sort){
const key=normSort(sort)
const bySeverity=(first,second)=>severityRank(first.severity)-severityRank(second.severity)||(second.cvss_score===null?-1:second.cvss_score)-(first.cvss_score===null?-1:first.cvss_score)
const compare={
severity:(first,second)=>bySeverity(first,second)||compareText(first.title,second.title),
updated:(first,second)=>timeOf(second.updated_at)-timeOf(first.updated_at)||bySeverity(first,second),
age:(first,second)=>timeOf(first.created_at)-timeOf(second.created_at)||bySeverity(first,second),
title:(first,second)=>compareText(first.title,second.title)||bySeverity(first,second),
report:(first,second)=>compareText(first.report_title,second.report_title)||bySeverity(first,second)||compareText(first.title,second.title)
}[key]
return (cards||[]).slice().sort((first,second)=>compare(first,second)||first.id-second.id)
}
function groupCards(cards){
const groups={}
COLUMNS.forEach((column)=>{groups[column]=[]})
;(cards||[]).forEach((card)=>{groups[normColumn(card.column)||"new"].push(card)})
return groups
}
function buildColumns(cards,filters){
const clean=normFilters(filters)
const groups=groupCards(sortCards(filterCards(cards,clean),clean.sort))
const totals=groupCards(cards)
return COLUMNS.map((column)=>({id:column,label:COLUMN_LABELS[column],cards:groups[column],count:groups[column].length,total:totals[column].length}))
}
function countLabel(count,total){return count===total?String(total):count+" of "+total}
function normTransitions(transitions){
const out={}
COLUMNS.forEach((column)=>{
const list=transitions&&Array.isArray(transitions[column])?transitions[column]:[]
out[column]=COLUMNS.filter((target)=>target!==column&&list.indexOf(target)>=0)
})
return out
}
function canMove(transitions,from,to){const source=normColumn(from),target=normColumn(to);return !!source&&!!target&&normTransitions(transitions)[source].indexOf(target)>=0}
function moveChoices(transitions,cards){
const list=(cards||[]).filter(Boolean)
return COLUMNS.map((column)=>{
const able=list.filter((card)=>canMove(transitions,card.column,column)).length
const result=list.length>0&&list.every((card)=>card.column==="retest")&&column==="reported"
return {column,label:COLUMN_LABELS[column],able,total:list.length,enabled:able>0,results:result?REOPEN_RESULTS.slice():[]}
})
}
function movableIds(transitions,cards,column){return (cards||[]).filter((card)=>canMove(transitions,card.column,column)).map((card)=>card.id)}
function applyMoved(cards,result){
const moved=new Map(((result&&Array.isArray(result.moved))?result.moved:[]).map((item)=>[Number(item.id),item]))
return (cards||[]).map((card)=>{
const item=moved.get(card.id)
if(!item)return card
return normCard(Object.assign({},card,{column:item.to,status:item.status,accepted:item.status==="accepted",retest_status:item.retest_status,retest_date:item.retest_date,updated_at:item.updated_at,last_move:item.last_move,moves:item.moves}))
})
}
function moveSummary(result){
const moved=result&&Array.isArray(result.moved)?result.moved.length:0
const skipped=result&&Array.isArray(result.skipped)?result.skipped.length:0
const label=COLUMN_LABELS[normColumn(result&&result.column)]||""
const head=moved+" finding"+(moved===1?"":"s")+" moved to "+label
return skipped?head+", "+skipped+" left in place":head
}
function targetOptions(cards){
const seen=new Map()
;(cards||[]).forEach((card)=>card.targets.forEach((name)=>{const key=name.toLowerCase();if(!seen.has(key))seen.set(key,name)}))
return Array.from(seen.values()).sort(compareText)
}
function reportOptions(reports,project){
return (Array.isArray(reports)?reports:[]).filter((report)=>report&&Number(report.id)>0&&(!project||(report.project&&report.project.uid===project))).map((report)=>({id:Number(report.id),title:text(report.title)||"Untitled report"}))
}
function toggleSelected(selected,id){const next=new Set(selected);if(next.has(id))next.delete(id);else next.add(id);return next}
function keepSelected(selected,cards){const ids=new Set((cards||[]).map((card)=>card.id));return new Set(Array.from(selected||[]).filter((id)=>ids.has(id)))}
function cvssLabel(card){return card&&card.cvss_score!==null&&card.cvss_score!==undefined?card.cvss_score.toFixed(1):""}
function moveNote(card,now){
if(!card||!card.last_move||!card.last_move.to)return ""
const age=ageLabel(card.last_move.at,now)
const what=card.last_move.action==="merge"?"Merged "+card.last_move.count+" duplicate"+(card.last_move.count===1?"":"s"):"Moved to "+COLUMN_LABELS[card.last_move.to]
return what+(card.last_move.by?" by "+card.last_move.by:"")+(age?(age==="now"?" just now":" "+age+" ago"):"")
}
function stepFocus(columns,columnId,index,key){
const order=columns.filter((column)=>column.shown>0).map((column)=>column.id)
const at=order.indexOf(columnId)
if(at<0)return order.length?{column:order[0],index:0}:null
const shown=(id)=>columns.find((column)=>column.id===id).shown
if(key==="ArrowDown")return {column:columnId,index:Math.min(index+1,shown(columnId)-1)}
if(key==="ArrowUp")return {column:columnId,index:Math.max(index-1,0)}
if(key==="Home")return {column:columnId,index:0}
if(key==="End")return {column:columnId,index:shown(columnId)-1}
const next=order[Math.max(0,Math.min(order.length-1,at+(key==="ArrowRight"?1:key==="ArrowLeft"?-1:0)))]
return {column:next,index:Math.min(index,shown(next)-1)}
}
return {COLUMNS,COLUMN_LABELS,SEVERITIES,SEVERITY_LABELS,RETEST_LABELS,SORTS,SORT_LABELS,REOPEN_RESULTS,PAGE_SIZE,normColumn,normSort,normFilters,filtersActive,parseTime,ageLabel,normCard,normCards,filterCards,sortCards,groupCards,buildColumns,countLabel,normTransitions,canMove,moveChoices,movableIds,applyMoved,moveSummary,targetOptions,reportOptions,toggleSelected,keepSelected,cvssLabel,moveNote,stepFocus}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=FindingsBoardCore
