const MFC_KINDS=[{id:"port",label:"Port",plural:"Ports",icon:"icon-network"},{id:"subdomain",label:"Subdomain",plural:"Subdomains",icon:"icon-globe"},{id:"domain",label:"Domain",plural:"Domains",icon:"icon-globe"},{id:"host",label:"Host",plural:"Hosts",icon:"icon-target"},{id:"certificate",label:"Certificate",plural:"Certificates",icon:"icon-certificate"},{id:"account",label:"Account",plural:"Accounts",icon:"icon-user"},{id:"email",label:"Email",plural:"Emails",icon:"icon-user"},{id:"person",label:"Person",plural:"People",icon:"icon-user"},{id:"leak",label:"Leak",plural:"Leaks",icon:"icon-lock"},{id:"header",label:"Header",plural:"Headers",icon:"icon-list"},{id:"document",label:"Document",plural:"Documents",icon:"icon-file"},{id:"screenshot",label:"Screenshot",plural:"Screenshots",icon:"icon-image"},{id:"other",label:"Other",plural:"Other",icon:"icon-info"}]
const MFC_SEVERITIES=[{id:"high",label:"High"},{id:"medium",label:"Medium"},{id:"low",label:"Low"}]
const MFC_SOURCES=[{id:"osint",label:"OSINT history"},{id:"chain",label:"Chain diff"},{id:"schedule",label:"Scheduled run"},{id:"profile",label:"Profile ports"},{id:"screenshot",label:"Screenshot compare"}]
const MFC_CHANGES={added:"New",removed:"Removed",changed:"Changed"}
const MFC_PAGE=50
const MFC_MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
function mfcText(value,limit){return String(value===undefined||value===null?"":value).replace(/\s+/g," ").trim().slice(0,limit||300)}
function mfcKind(id){return MFC_KINDS.find((kind)=>kind.id===id)||MFC_KINDS[MFC_KINDS.length-1]}
function mfcSource(id){return MFC_SOURCES.find((source)=>source.id===id)||{id:"",label:"Other"}}
function mfcSeverity(id){return MFC_SEVERITIES.find((severity)=>severity.id===id)||MFC_SEVERITIES[2]}
function mfcNormalize(raw){
const item=raw&&typeof raw==="object"?raw:{}
const change=Object.prototype.hasOwnProperty.call(MFC_CHANGES,item.change)?item.change:"changed"
const count=Number.isFinite(Number(item.count))&&Number(item.count)>0?Math.floor(Number(item.count)):1
return {id:mfcText(item.id,200),at:mfcText(item.at,40),kind:mfcKind(item.kind).id,change,severity:mfcSeverity(item.severity).id,label:mfcText(item.label)||"(no value)",detail:mfcText(item.detail),oldValue:mfcText(item.old_value),newValue:mfcText(item.new_value),source:mfcSource(item.source).id,origin:mfcText(item.origin,120),targetId:mfcText(item.target_id,120),targetName:mfcText(item.target_name,200),ref:mfcText(item.ref,200),masked:item.masked===true,count,compare:item.compare&&typeof item.compare==="object"&&!Array.isArray(item.compare)?item.compare:null}
}
function mfcTime(at){
const stamp=Date.parse(String(at||""))
return Number.isFinite(stamp)?stamp:0
}
function mfcPad(number){return (number<10?"0":"")+number}
function mfcDayKey(stamp){
if(!stamp)return ""
const date=new Date(stamp)
return date.getFullYear()+"-"+mfcPad(date.getMonth()+1)+"-"+mfcPad(date.getDate())
}
function mfcDayLabel(stamp,now){
if(!stamp)return "No date"
const key=mfcDayKey(stamp),today=mfcDayKey(now||Date.now()),yesterday=mfcDayKey((now||Date.now())-86400000)
if(key===today)return "Today"
if(key===yesterday)return "Yesterday"
const date=new Date(stamp)
return date.getDate()+" "+MFC_MONTHS[date.getMonth()]+(date.getFullYear()===new Date(now||Date.now()).getFullYear()?"":" "+date.getFullYear())
}
function mfcClock(stamp){
if(!stamp)return ""
const date=new Date(stamp)
return mfcPad(date.getHours())+":"+mfcPad(date.getMinutes())
}
function mfcGroupDays(items,now){
const groups=[]
;(items||[]).forEach((item)=>{
const stamp=mfcTime(item.at),key=mfcDayKey(stamp)
let group=groups.length&&groups[groups.length-1].key===key?groups[groups.length-1]:null
if(!group){group={key,label:mfcDayLabel(stamp,now),items:[]};groups.push(group)}
group.items.push(item)
})
return groups
}
function mfcTitle(item){
if(item.count>1)return item.label
return MFC_CHANGES[item.change]+" "+mfcKind(item.kind).label.toLowerCase()
}
function mfcMeta(item){
const parts=[]
if(item.detail)parts.push(item.detail)
if(item.change==="changed"&&item.oldValue&&item.newValue&&item.detail.indexOf(item.oldValue)<0)parts.push("was "+item.oldValue+", now "+item.newValue)
return parts.join(". ")
}
function mfcOrigin(item){
const parts=[mfcSource(item.source).label]
if(item.origin)parts.push(item.origin)
if(item.targetName)parts.push(item.targetName)
return parts.join(" / ")
}
function mfcCleanList(values,allowed){
const known=allowed.map((entry)=>entry.id)
return (Array.isArray(values)?values:[values]).map((value)=>mfcText(value,40).toLowerCase()).filter((value,index,list)=>value&&known.indexOf(value)>=0&&list.indexOf(value)===index)
}
function mfcDate(value){
const text=mfcText(value,10)
return /^\d{4}-\d{2}-\d{2}$/.test(text)?text:""
}
function mfcFilterPayload(state,offset){
const source=state||{},out={limit:MFC_PAGE,offset:Math.max(0,Math.floor(Number(offset)||0))}
const severities=mfcCleanList(source.severity?[source.severity]:[],MFC_SEVERITIES)
const kinds=mfcCleanList(source.kind?[source.kind]:[],MFC_KINDS)
const sources=mfcCleanList(source.source?[source.source]:[],MFC_SOURCES)
if(severities.length)out.severities=severities
if(kinds.length)out.kinds=kinds
if(sources.length)out.sources=sources
if(/^[A-Za-z0-9_.-]{1,120}$/.test(String(source.targetId||"")))out.target_id=String(source.targetId)
if(mfcDate(source.since))out.since=mfcDate(source.since)
if(mfcDate(source.until))out.until=mfcDate(source.until)
const query=mfcText(source.query,120)
if(query)out.query=query
return out
}
function mfcFiltersActive(state){
const payload=mfcFilterPayload(state,0)
return Object.keys(payload).filter((key)=>key!=="limit"&&key!=="offset").length
}
function mfcPlural(count,word,plural){return count+" "+(count===1?word:plural||word+"s")}
function mfcCountsText(result){
const total=Number(result&&result.total)||0
if(!total)return "No changes"
const severity=result.counts&&result.counts.severity||{}
const parts=MFC_SEVERITIES.map((level)=>Number(severity[level.id])||0?(Number(severity[level.id])+" "+level.label.toLowerCase()):"").filter(Boolean)
return mfcPlural(total,"change")+(parts.length?": "+parts.join(", "):"")
}
function mfcEmptyText(result,active){
if(active)return "No change matches these filters."
if(result&&result.project)return "Nothing changed yet. Changes show up here after OSINT imports, chain runs with a Compare / Diff node and scheduled runs of this project."
return "Nothing changed yet in this workspace. Changes show up here after OSINT imports, chain runs with a Compare / Diff node and scheduled runs."
}
function mfcCleanSummary(raw){
const summary=raw&&typeof raw==="object"?raw:{}
const severity=summary.severity&&typeof summary.severity==="object"?summary.severity:{}
const count=(key)=>Math.max(0,Math.floor(Number(severity[key])||0))
return {total:Math.max(0,Math.floor(Number(summary.total)||0)),days:Math.max(1,Math.floor(Number(summary.days)||7)),high:count("high"),medium:count("medium"),low:count("low"),profiles:Math.max(0,Math.floor(Number(summary.profiles)||0)),items:(Array.isArray(summary.items)?summary.items:[]).slice(0,6).map(mfcNormalize),notes:(Array.isArray(summary.notes)?summary.notes:[]).map((note)=>mfcText(note,200)).filter(Boolean).slice(0,3)}
}
function mfcEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function mfcBadgeHtml(raw){
const summary=mfcCleanSummary(raw)
if(!summary.high)return ""
return '<span class="dash-pill bad">'+mfcEscape(summary.high)+" high</span>"
}
function mfcShortDay(stamp,now){
const label=mfcDayLabel(stamp,now)
return label==="Today"?mfcClock(stamp):label
}
function mfcCardHtml(raw,now){
const summary=mfcCleanSummary(raw)
const open='<button type="button" class="mf-card-open" data-monitor-act="open">Open changes</button>'
if(!summary.total)return '<div class="mf-card"><p class="mf-card-empty">'+mfcEscape("No changes in the last "+mfcPlural(summary.days,"day")+".")+"</p>"+open+"</div>"
const levels=MFC_SEVERITIES.map((level)=>'<span class="mf-card-level mf-level-'+level.id+'"><span class="mf-dot mf-dot-'+level.id+'" aria-hidden="true"></span>'+mfcEscape(summary[level.id]+" "+level.label.toLowerCase())+"</span>").join("")
const rows=summary.items.map((item)=>'<li class="mf-card-row"><span class="mf-dot mf-dot-'+item.severity+'" aria-hidden="true"></span><span class="mf-card-text"><span class="mf-card-title">'+mfcEscape(mfcTitle(item))+'</span><span class="mf-card-label">'+mfcEscape(item.count>1?item.targetName:item.label)+'</span></span><span class="mf-card-when">'+mfcEscape(mfcShortDay(mfcTime(item.at),now))+"</span></li>").join("")
return '<div class="mf-card"><div class="mf-card-head" role="status"><span class="mf-card-total">'+mfcEscape(mfcPlural(summary.total,"change"))+'</span><span class="mf-card-span">'+mfcEscape("last "+mfcPlural(summary.days,"day"))+'</span></div><div class="mf-card-levels">'+levels+'</div><ul class="mf-card-list">'+rows+"</ul>"+open+"</div>"
}
if(typeof module!=="undefined"&&module.exports)module.exports={MFC_KINDS,MFC_SEVERITIES,MFC_SOURCES,MFC_CHANGES,MFC_PAGE,mfcText,mfcKind,mfcSource,mfcSeverity,mfcNormalize,mfcTime,mfcDayKey,mfcDayLabel,mfcClock,mfcGroupDays,mfcTitle,mfcMeta,mfcOrigin,mfcFilterPayload,mfcFiltersActive,mfcPlural,mfcCountsText,mfcEmptyText,mfcCleanSummary,mfcEscape,mfcBadgeHtml,mfcCardHtml}
