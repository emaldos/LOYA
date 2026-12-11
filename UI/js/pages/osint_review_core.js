const ORC_REASONS={
personal:{label:"Personal data",text:"Personal data: not stored unless you keep it",tone:"warn",needsReason:true},
out_of_scope:{label:"Out of scope",text:"Outside the profile's domains: not stored unless you keep it",tone:"bad",needsReason:true},
low_confidence:{label:"Low confidence",text:"Weak result: not stored unless you keep it",tone:"dim",needsReason:false},
conflict:{label:"Conflict",text:"Would replace a value the profile already holds",tone:"warn",needsReason:false},
unchecked:{label:"Unchecked",text:"Stored from a tool result and not confirmed yet",tone:"dim",needsReason:false}
}
const ORC_KEEP_REASONS=[{id:"work_contact",label:"Work contact of the organization"},{id:"public_role",label:"Public role, published by the organization"},{id:"client_confirmed",label:"Confirmed by the client"},{id:"engagement_need",label:"Needed for this engagement"},{id:"other",label:"Other documented reason"}]
const ORC_TABS=[{id:"held",label:"Held"},{id:"unchecked",label:"Unchecked"}]
const ORC_ACTIONS=["keep","skip","merge"]
const ORC_RETYPE_TYPES=["person","email","phone","domain","host","account","username","asn","document","breach"]
const ORC_RETYPE_KINDS=["value","record"]
const ORC_MERGE_OWNERS={email:["person"],phone:["person"]}
const ORC_LABEL_KEYS=["label","value","address","email","handle","username","name","full_name","domain","domain_name","number","title","url","profile_url"]
function orcCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("./osint_core.js")}
function orcText(value){return value===undefined||value===null?"":String(value)}
function orcReason(reason){const key=orcText(reason).toLowerCase();return Object.prototype.hasOwnProperty.call(ORC_REASONS,key)?Object.assign({id:key},ORC_REASONS[key]):{id:key||"other",label:key?orcCore().oscFieldLabel(key):"Held",text:"Waiting for your decision",tone:"dim",needsReason:false}}
function orcPayload(value){
if(value&&typeof value==="object"&&!Array.isArray(value))return value
const text=orcText(value)
if(!text)return {}
try{const parsed=JSON.parse(text);if(parsed&&typeof parsed==="object"&&!Array.isArray(parsed))return parsed}catch(_){}
return {value:text}
}
function orcPayloadLabel(payload){
for(let index=0;index<ORC_LABEL_KEYS.length;index++){const value=payload[ORC_LABEL_KEYS[index]];if(typeof value==="string"&&value.trim())return value.trim();if(typeof value==="number")return String(value)}
const fields=payload.fields&&typeof payload.fields==="object"?payload.fields:null
if(fields)return orcPayloadLabel(fields)
return ""
}
function orcNormalizeHeld(raw){
const source=raw&&typeof raw==="object"?raw:{}
const payload=orcPayload(source.payload)
const core=orcCore()
const kind=core.oscTypeId(source.type||payload.type||source.kind||payload.kind)
return {key:"held:"+orcText(source.id),id:source.id,tab:"held",heldKind:orcText(source.kind).toLowerCase(),ref:"",import_id:orcText(source.import_id),source:orcText(source.source)||"manual",reason:orcReason(source.reason).id,reasonText:orcText(source.reason_text),kind,label:orcText(source.label)||orcPayloadLabel(payload),detail:orcText(source.detail||payload.detail),payload,created_at:orcText(source.created_at),expires_at:orcText(source.expires_at),masked:source.masked===true,keepable:source.keepable!==false}
}
function orcFromEntities(entities){
return (entities||[]).filter((entity)=>entity&&entity.review).map((entity)=>({key:"ref:"+entity.ref,id:entity.ref,tab:"unchecked",ref:entity.ref,import_id:orcText(entity.import_id),source:entity.sources[0]||"manual",reason:"unchecked",kind:entity.type,label:entity.label,reasonText:"",detail:"",payload:{},created_at:entity.last_seen||entity.first_seen,expires_at:"",masked:entity.masked===true,personal:entity.personal===true,keepable:true}))
}
function orcItemLabel(item,reveal){
const core=orcCore()
if(!item)return ""
if(item.masked)return item.label||"Hidden value"
if(!item.label)return core.oscType(item.kind).label
const personal=item.tab==="held"?item.reason==="personal"||core.oscType(item.kind).personal:item.personal!==false&&core.oscType(item.kind).personal
return core.oscDisplayLabel({label:item.label,type:item.kind,personal,masked:false},reveal)
}
function orcItemWhy(item){return item&&item.reasonText?item.reasonText:orcReason(item&&item.reason).text}
function orcItemDetail(item,reveal){
if(!item||!item.detail||item.detail===item.label)return ""
if(item.masked||reveal)return item.detail
return item.reason==="personal"||orcCore().oscType(item.kind).personal?"":item.detail
}
function orcGroups(items,now){
const core=orcCore()
const groups=new Map()
;(items||[]).forEach((item)=>{
const key=item.import_id?"import:"+item.import_id:"source:"+item.source
if(!groups.has(key))groups.set(key,{key,import_id:item.import_id,source:item.source,items:[],newest:0})
const group=groups.get(key)
group.items.push(item)
group.newest=Math.max(group.newest,core.oscTime(item.created_at))
})
return Array.from(groups.values()).sort((first,second)=>second.newest-first.newest||first.key.localeCompare(second.key)).map((group)=>Object.assign(group,{label:core.oscSourceLabel(group.source)+(group.import_id?" import":" results"),when:group.newest?core.oscFormatDate(group.newest,now):"",reasons:orcReasonCounts(group.items)}))
}
function orcReasonCounts(items){
const counts={}
;(items||[]).forEach((item)=>{counts[item.reason]=(counts[item.reason]||0)+1})
return Object.keys(counts).sort().map((id)=>({id,label:orcReason(id).label,tone:orcReason(id).tone,count:counts[id]}))
}
function orcKeys(items){return (items||[]).map((item)=>item.key)}
function orcSetMany(selected,keys,on){const next=new Set(selected);(keys||[]).forEach((key)=>{if(on)next.add(key);else next.delete(key)});return next}
function orcGroupState(group,selected){
const total=group.items.length,picked=group.items.filter((item)=>selected.has(item.key)).length
return picked===0?"none":picked===total?"all":"some"
}
function orcPrune(selected,items){const known=new Set(orcKeys(items));return new Set(Array.from(selected||[]).filter((key)=>known.has(key)))}
function orcNeedsReason(items,action){return (action==="keep"||action==="merge")&&(items||[]).some((item)=>orcReason(item.reason).needsReason)}
function orcCanRetype(item){return !!item&&item.tab==="held"&&item.keepable!==false&&item.reason!=="conflict"&&ORC_RETYPE_KINDS.indexOf(item.heldKind)>=0}
function orcRetypeTypes(item){
const core=orcCore()
if(!orcCanRetype(item))return []
return ORC_RETYPE_TYPES.filter((type)=>type!==item.kind).map((type)=>({id:type,label:core.oscType(type).label,icon:core.oscType(type).icon}))
}
function orcMergeTypes(item){
if(!item||item.keepable===false)return []
if(item.tab==="held")return (ORC_MERGE_OWNERS[item.kind]||[]).concat([item.kind])
return [item.kind]
}
function orcMergeTargets(item,entities){
const core=orcCore()
const types=orcMergeTypes(item)
if(!types.length)return []
const own=item.ref?core.oscRefParts(item.ref):null
return (entities||[]).filter((entity)=>{
if(!entity||entity.root||entity.ref===item.ref||types.indexOf(entity.type)<0)return false
const parts=core.oscRefParts(entity.ref)
if(!own)return parts.kind==="rec"
return parts.kind===own.kind&&(own.kind!=="rec"||parts.section===own.section)
}).map((entity)=>entity.ref)
}
function orcDecision(items,keys,action,reasonId){
const wanted=new Set(keys||[])
const chosen=(items||[]).filter((item)=>wanted.has(item.key))
const blocked=action==="skip"?0:chosen.filter((item)=>item.keepable===false).length
const picked=action==="skip"?chosen:chosen.filter((item)=>item.keepable!==false)
if(ORC_ACTIONS.indexOf(action)<0)return {ok:false,error:"Unknown action",ids:[],action,reason:"",count:0}
if(!chosen.length)return {ok:false,error:"Select at least one item",ids:[],action,reason:"",count:0}
if(!picked.length)return {ok:false,error:"These results cannot be stored, only skipped",ids:[],action,reason:"",count:0}
const needsReason=orcNeedsReason(picked,action)
const reason=ORC_KEEP_REASONS.some((item)=>item.id===reasonId)?reasonId:""
if(needsReason&&!reason)return {ok:false,error:"Choose why this data is kept",ids:[],action,reason:"",count:picked.length,needsReason:true}
return {ok:true,error:"",ids:picked.map((item)=>item.id),action,reason:needsReason?reason:"",count:picked.length,needsReason,personal:picked.filter((item)=>item.reason==="personal").length,outOfScope:picked.filter((item)=>item.reason==="out_of_scope").length,blocked}
}
function orcResultText(result,action,count){
const source=result&&typeof result==="object"?result:null
if(!source)return orcDoneText(action,count)
const number=(key)=>Math.max(0,Number(source[key])||0)
const parts=[]
if(number("kept"))parts.push(number("kept")+" kept")
if(number("skipped"))parts.push(number("skipped")+" skipped")
if(number("merged"))parts.push(number("merged")+" merged")
if(number("not_keepable"))parts.push(number("not_keepable")+" could not be stored")
if(number("missing"))parts.push(number("missing")+" already gone")
return parts.length?parts.join(", "):orcDoneText(action,count)
}
function orcKeepReasons(allowed){
const list=Array.isArray(allowed)?allowed.map(orcText):null
const kept=list?ORC_KEEP_REASONS.filter((item)=>list.indexOf(item.id)>=0):ORC_KEEP_REASONS
return kept.length?kept:ORC_KEEP_REASONS
}
function orcExpiryText(item,now){
const core=orcCore()
const until=core.oscTime(item&&item.expires_at)
if(!until)return ""
const left=until-(now||Date.now())
if(left<=0)return "Expires today"
const days=Math.ceil(left/86400000)
return days===1?"Expires in 1 day":"Expires in "+days+" days"
}
function orcDoneText(action,count){const noun=count===1?"1 item":count+" items";return action==="keep"?noun+" kept":action==="skip"?noun+" skipped":noun+" merged"}
function orcConfirmText(decision){
if(!decision||!decision.ok)return ""
const parts=[]
if(decision.personal)parts.push(decision.personal===1?"1 item with personal data":decision.personal+" items with personal data")
if(decision.outOfScope)parts.push(decision.outOfScope===1?"1 item outside the scope":decision.outOfScope+" items outside the scope")
return parts.length?"You are keeping "+parts.join(" and ")+". The reason category and the count are written to the audit log, never the values.":""
}
const LoyaOsintReviewCore={ORC_REASONS,ORC_KEEP_REASONS,ORC_TABS,ORC_ACTIONS,ORC_RETYPE_TYPES,orcCanRetype,orcRetypeTypes,orcMergeTypes,orcMergeTargets,orcReason,orcPayload,orcPayloadLabel,orcNormalizeHeld,orcFromEntities,orcItemLabel,orcItemWhy,orcItemDetail,orcGroups,orcReasonCounts,orcKeys,orcSetMany,orcGroupState,orcPrune,orcNeedsReason,orcDecision,orcResultText,orcKeepReasons,orcExpiryText,orcDoneText,orcConfirmText}
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintReviewCore
