const HistoryChainCore=(function(){
const KINDS=["diagram","chain"]
const SCOPES=["session","all"]
const NAME_MAX=120
const STEPS_MAX=60
const TAGS_MAX=50
const TAG_MAX=60
function text(value){return value===undefined||value===null?"":String(value)}
function normKind(value){const kind=text(value).toLowerCase();return KINDS.indexOf(kind)>=0?kind:KINDS[0]}
function normScope(value){const scope=text(value).toLowerCase();return SCOPES.indexOf(scope)>=0?scope:SCOPES[0]}
function dayEdge(value,endOfDay){
const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(text(value).trim())
if(!match)return ""
const date=endOfDay?new Date(Number(match[1]),Number(match[2])-1,Number(match[3]),23,59,59,999):new Date(Number(match[1]),Number(match[2])-1,Number(match[3]),0,0,0,0)
return isNaN(date.getTime())?"":date.toISOString()
}
function historyFilters(view,sessionId){
const filters={success_only:view.successOnly!==false,limit:500}
if(normScope(view.scope)==="session"&&text(sessionId))filters.session_id=text(sessionId)
if(text(view.projectUid))filters.project_uid=text(view.projectUid)
if(text(view.targetId))filters.target_id=text(view.targetId)
const from=dayEdge(view.dateFrom,false),to=dayEdge(view.dateTo,true)
if(from)filters.date_from=from
if(to)filters.date_to=to
if(text(view.query).trim())filters.query=text(view.query).trim().slice(0,200)
return filters
}
function rangeError(view){
const from=dayEdge(view.dateFrom,false),to=dayEdge(view.dateTo,true)
return from&&to&&from>to?"The start of the time range is after its end.":""
}
function togglePick(keys,key,limit){
const list=Array.isArray(keys)?keys.slice():[]
const at=list.indexOf(key)
if(at>=0){list.splice(at,1);return list}
if(list.length>=(limit||STEPS_MAX))return list
list.push(key)
return list
}
function chronological(keys,items){
const started={}
;(items||[]).forEach((item,index)=>{started[item.job_key]={at:text(item.started_at),index:index}})
return (keys||[]).slice().sort((one,other)=>{
const first=started[one]||{at:"",index:0},second=started[other]||{at:"",index:0}
if(first.at!==second.at)return first.at<second.at?-1:1
return second.index-first.index
})
}
function moveKey(keys,from,to){
const list=Array.isArray(keys)?keys.slice():[]
if(from<0||from>=list.length||to<0||to>=list.length||from===to)return list
const moved=list.splice(from,1)[0]
list.splice(to,0,moved)
return list
}
function defaultAccepted(replacements){
return (replacements||[]).filter((item)=>item.suggested).map((item)=>item.index)
}
function toggleAccepted(accepted,index){
const list=Array.isArray(accepted)?accepted.slice():[]
const at=list.indexOf(index)
if(at>=0)list.splice(at,1)
else list.push(index)
return list.sort((one,other)=>one-other)
}
function chosenName(item,choices){
const wanted=choices?text(choices[item.index]):""
return wanted&&item.options.indexOf(wanted)>=0?wanted:item.placeholder
}
function segments(source,replacements,accepted,choices){
const body=text(source)
const picked=Array.isArray(accepted)?accepted:defaultAccepted(replacements)
const out=[]
let cursor=0
;(replacements||[]).slice().sort((one,other)=>one.start-other.start).forEach((item)=>{
if(item.start<cursor||item.end>body.length||item.end<=item.start)return
if(item.start>cursor)out.push({type:"text",text:body.slice(cursor,item.start)})
const on=picked.indexOf(item.index)>=0
const name=chosenName(item,choices)
out.push({type:"swap",index:item.index,accepted:on,value:body.slice(item.start,item.end),name:name,options:item.options.slice(),suggested:!!item.suggested,text:on?"{"+name+"}":body.slice(item.start,item.end)})
cursor=item.end
})
if(cursor<body.length)out.push({type:"text",text:body.slice(cursor)})
return out
}
function finalText(source,replacements,accepted,choices){
return segments(source,replacements,accepted,choices).map((part)=>part.text).join("")
}
function parseTags(value){
const seen={},out=[]
text(value).split(/[,;\r\n]+/).forEach((raw)=>{
const label=raw.replace(/[\x00-\x1f\x7f]+/g," ").replace(/\s+/g," ").trim().replace(/^#+/,"").trim().slice(0,TAG_MAX).trim()
if(!label||seen[label.toLowerCase()]||out.length>=TAGS_MAX)return
seen[label.toLowerCase()]=true
out.push(label)
})
return out
}
function suggestName(steps,now){
const first=steps&&steps[0]?text(steps[0].text).trim().split(/\s+/)[0]:""
const tool=first.replace(/^.*[\/]/,"").replace(/[^A-Za-z0-9_.-]/g,"").slice(0,24)
const date=now instanceof Date?now:new Date()
const stamp=date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0")+"-"+String(date.getDate()).padStart(2,"0")
return (tool?tool+" workflow ":"Workflow ")+stamp
}
function formError(form,order){
const name=text(form.name).trim()
if(!name)return "Give the chain a name."
if(name.length>NAME_MAX)return "The chain name can hold up to "+NAME_MAX+" characters."
if(!order||!order.length)return "Pick at least one command."
if(order.length>STEPS_MAX)return "Pick at most "+STEPS_MAX+" commands."
return ""
}
function buildRequest(form,order,stepsByKey){
const accepted={},choices={}
;(order||[]).forEach((key)=>{
const step=stepsByKey[key]
if(!step)return
accepted[key]=(Array.isArray(step.accepted)?step.accepted:defaultAccepted(step.replacements)).slice()
const own={}
;(step.replacements||[]).forEach((item)=>{
const name=chosenName(item,step.choices)
if(name!==item.placeholder)own[String(item.index)]=name
})
if(Object.keys(own).length)choices[key]=own
})
const kind=normKind(form.kind)
return {name:text(form.name).trim(),kind:kind,job_keys:(order||[]).slice(),target_id:text(form.targetId),project_uid:text(form.projectUid),link_project:!!text(form.projectUid),stop_on_fail:kind==="diagram"?form.stopOnFail!==false:true,tags:parseTags(form.tags),accepted:accepted,choices:choices}
}
function stateLabel(item){
const code=item.exit_code
if(item.state==="done"&&code===0)return "ok"
if(code!==null&&code!==undefined&&code!=="")return "exit "+code
return text(item.state)||"unknown"
}
function timeLabel(value){
const date=new Date(text(value))
if(!text(value)||isNaN(date.getTime()))return ""
const pad=(number)=>String(number).padStart(2,"0")
return date.getFullYear()+"-"+pad(date.getMonth()+1)+"-"+pad(date.getDate())+" "+pad(date.getHours())+":"+pad(date.getMinutes())
}
function countLabel(picked,shown,total){
const base=picked+" picked, "+shown+" shown"
return total>shown?base+" of "+total:base
}
return {KINDS,SCOPES,NAME_MAX,STEPS_MAX,normKind,normScope,dayEdge,historyFilters,rangeError,togglePick,chronological,moveKey,defaultAccepted,toggleAccepted,chosenName,segments,finalText,parseTags,suggestName,formError,buildRequest,stateLabel,timeLabel,countLabel}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=HistoryChainCore
