const OSC_TYPES=[
{id:"organization",label:"Organization",plural:"Organizations",icon:"organization",personal:false,keys:["legal_name","domains","headquarters","websites"]},
{id:"target",label:"Target",plural:"Targets",icon:"scope",personal:false,keys:["domains","websites"]},
{id:"person",label:"Person",plural:"People",icon:"person",personal:true,keys:["job_title","work_emails","department","work_phones"]},
{id:"email",label:"Email",plural:"Emails",icon:"email",personal:true,keys:[]},
{id:"username",label:"Username",plural:"Usernames",icon:"username",personal:true,keys:["account_type","directory","platform"]},
{id:"account",label:"Account",plural:"Accounts",icon:"account",personal:true,keys:["platform","handle","verification_status","account_type"]},
{id:"phone",label:"Phone",plural:"Phones",icon:"phone",personal:true,keys:[]},
{id:"domain",label:"Domain",plural:"Domains",icon:"domain",personal:false,keys:["registrar","expiry_date","name_servers"]},
{id:"host",label:"Host",plural:"Hosts",icon:"host",personal:false,keys:["ipv4_addresses","hostnames","ipv6_addresses"]},
{id:"service",label:"Service",plural:"Services",icon:"service",personal:false,keys:["product","status"]},
{id:"segment",label:"Segment",plural:"Segments",icon:"segment",personal:false,keys:["ranges"]},
{id:"asn",label:"ASN",plural:"ASNs",icon:"asn",personal:false,keys:["holder","country","ranges","registry"]},
{id:"certificate",label:"Certificate",plural:"Certificates",icon:"certificate",personal:false,keys:["issuer","valid_until","subject_alternative_names"]},
{id:"document",label:"Document",plural:"Documents",icon:"document",personal:false,keys:["document_type","publisher","authors","software"]},
{id:"image",label:"Image",plural:"Images",icon:"image",personal:false,keys:["document_type","software","camera"]},
{id:"breach",label:"Breach",plural:"Breaches",icon:"breach",personal:false,keys:["breach_date","data_classes","verification"]},
{id:"credential",label:"Credential",plural:"Credentials",icon:"credential",personal:true,keys:["kind","hash_type","verified"]},
{id:"finding",label:"Finding",plural:"Findings",icon:"finding",personal:false,keys:["severity","status"]},
{id:"text",label:"Text",plural:"To sort",icon:"text",personal:false,keys:[]}
]
const OSC_TYPE_ALIASES={org:"organization",company:"organization",employee:"person",people:"person",mail:"email",email_address:"email",handle:"username",user:"username",social_account:"account",social:"account",profile:"account",tel:"phone",phone_number:"phone",subdomain:"domain",hostname:"host",ip:"host",ip_address:"host",netblock:"asn",cert:"certificate",doc:"document",photo:"image",leak:"breach",loot:"credential"}
const OSC_OTHER={id:"other",label:"Other",plural:"Other",icon:"other",personal:false,keys:[]}
const OSC_CONFIDENCE=[{id:"unrated",label:"Unrated",rank:0},{id:"low",label:"Low",rank:1},{id:"medium",label:"Medium",rank:2},{id:"high",label:"High",rank:3},{id:"confirmed",label:"Confirmed",rank:4}]
const OSC_RELATIONS=["works_for","member_of","has_email","has_phone","has_account","uses_username","owns_domain","registered_to","resolves_to","announced_by","issued_for","authored","appears_in","mentions","located_at","same_as","related_to"]
const OSC_SYMMETRIC=["same_as","related_to"]
const OSC_ORIGINS=[{id:"structural",label:"From the profile"},{id:"stored",label:"Saved link"},{id:"derived",label:"Derived"},{id:"host",label:"Hosts and loot"}]
const OSC_SEEN=[{id:"any",label:"Any time",hours:0},{id:"24h",label:"Last 24 hours",hours:24},{id:"7d",label:"Last 7 days",hours:168},{id:"30d",label:"Last 30 days",hours:720}]
const OSC_REVIEW=[{id:"all",label:"All"},{id:"needs",label:"Needs review"},{id:"checked",label:"Checked"}]
const OSC_MODES=[{id:"graph",label:"Graph",icon:"graph",builtIn:false},{id:"table",label:"Table",icon:"table",builtIn:true}]
const OSC_COLUMNS=[{id:"type",label:"Type",locked:false,shown:true},{id:"label",label:"Name",locked:true,shown:true},{id:"key",label:"Key field",locked:false,shown:true},{id:"sources",label:"Sources",locked:false,shown:true},{id:"confidence",label:"Confidence",locked:false,shown:true},{id:"first_seen",label:"First seen",locked:false,shown:false},{id:"last_seen",label:"Last seen",locked:false,shown:true},{id:"review",label:"Review",locked:false,shown:true}]
const OSC_SOURCE_LABELS={manual:"Manual",theharvester:"theHarvester",amass:"Amass",subfinder:"subfinder",dnsx:"dnsx",crtsh:"crt.sh",holehe:"holehe",sherlock:"Sherlock",maigret:"Maigret",spiderfoot:"SpiderFoot","recon-ng":"recon-ng",recon_ng:"recon-ng",assetfinder:"assetfinder",review:"Review",quick_add:"Quick add",exiftool:"ExifTool",metagoofil:"metagoofil",whois:"whois",dnsrecon:"DNSRecon",asnmap:"asnmap",h8mail:"h8mail",nmap:"Nmap",osint:"OSINT",ai:"AI",chain:"Chain",mcp:"MCP",import:"Import",loot:"Loot",profile:"Profile",scan:"Scan",findings:"Findings"}
const OSC_MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
const OSC_CARD_STEP=48
const OSC_NOTICE="Collect public-source data only for an engagement you are authorized to test. Store work contact data only. Do not profile private individuals. You are responsible for following the law and the rules of engagement where you and the target are."
function oscText(value){return value===undefined||value===null?"":String(value)}
function oscList(value){if(Array.isArray(value))return value;if(value===undefined||value===null||value==="")return [];return [value]}
function oscPlain(value){if(value&&typeof value==="object"&&!Array.isArray(value)){if(value.value!==undefined)return oscPlain(value.value);if(value.label!==undefined)return oscText(value.label);if(value.name!==undefined)return oscText(value.name);try{return JSON.stringify(value)}catch(_){return ""}}return oscText(value)}
function oscValues(value){return oscList(value).map(oscPlain).filter((text)=>text!=="")}
function oscTypeId(value){const id=oscText(value).trim().toLowerCase().replace(/[\s-]+/g,"_");if(OSC_TYPES.some((type)=>type.id===id))return id;if(Object.prototype.hasOwnProperty.call(OSC_TYPE_ALIASES,id))return OSC_TYPE_ALIASES[id];return id||"other"}
function oscType(id){const wanted=oscTypeId(id);return OSC_TYPES.find((type)=>type.id===wanted)||Object.assign({},OSC_OTHER,wanted&&wanted!=="other"?{id:wanted,label:oscFieldLabel(wanted),plural:oscFieldLabel(wanted)}:{})}
function oscConfidence(value){const id=oscText(value).trim().toLowerCase();return OSC_CONFIDENCE.find((level)=>level.id===id)||OSC_CONFIDENCE[0]}
function oscFieldLabel(key){const text=oscText(key).replace(/[_.]+/g," ").trim();if(!text)return "";if(/^(asn|ip|url|dns|spf|dmarc|os|id)$/i.test(text))return text.toUpperCase();return text.charAt(0).toUpperCase()+text.slice(1)}
function oscSourceLabel(source){const key=oscText(source).trim();return OSC_SOURCE_LABELS[key.toLowerCase()]||key||"Manual"}
function oscSourceClass(source){const key=oscText(source).trim().toLowerCase();if(!key||key==="manual")return "pf-src-manual";if(key==="osint"||key==="ai")return "pf-src-osint";if(key==="chain"||key==="mcp")return "pf-src-run";if(key==="import")return "pf-src-import";return "pf-src-tool"}
function oscTime(value){if(typeof value==="number")return value>1e11?value:value*1000;const text=oscText(value).trim();if(!text)return 0;const parsed=Date.parse(text);return isNaN(parsed)?0:parsed}
function oscNormalizeEntity(raw){
const source=raw&&typeof raw==="object"?raw:{}
const type=oscTypeId(source.type||source.kind)
const fields=source.fields&&typeof source.fields==="object"&&!Array.isArray(source.fields)?source.fields:{}
const sources=oscValues(source.sources!==undefined?source.sources:source.source)
const info=oscType(type)
return {ref:oscText(source.ref),type,label:oscText(source.label!==undefined?source.label:source.name),fields,sources:sources.length?sources:["manual"],confidence:oscConfidence(source.confidence).id,first_seen:oscText(source.first_seen),last_seen:oscText(source.last_seen||source.first_seen),review:source.review===true||source.unchecked===true,personal:source.personal===undefined?info.personal:source.personal===true,masked:source.masked===true,import_id:oscText(source.import_id),loot:Math.max(0,Number(source.loot)||0),section:oscText(source.section),path:oscText(source.path),root:oscText(source.ref).indexOf("tgt:")===0,completeness:oscCompleteness(source.completeness),missing:oscValues(source.missing).slice(0,24).map((text)=>text.slice(0,80)),thumbnail:source.thumbnail===true,handle:oscText(source.handle).slice(0,120),tags:oscValues(source.tags).slice(0,12).map((text)=>text.slice(0,60)),to_sort:source.to_sort===true||type==="text"}
}
function oscCompleteness(value){if(value===undefined||value===null||value===""||typeof value==="boolean")return -1;const number=Number(value);return isFinite(number)?Math.max(0,Math.min(100,Math.round(number))):-1}
function oscHandleText(entity,reveal){const handle=oscText(entity&&entity.handle);if(!handle)return "";return entity.personal&&reveal!==true?oscMaskHandle(handle):handle}
function oscNormalizeLink(raw){
const source=raw&&typeof raw==="object"?raw:{}
const origin=oscText(source.origin).toLowerCase()
return {id:source.id===undefined||source.id===null?"":source.id,from:oscText(source.from!==undefined?source.from:source.from_ref),to:oscText(source.to!==undefined?source.to:source.to_ref),relation:oscText(source.relation)||"related_to",origin:OSC_ORIGINS.some((item)=>item.id===origin)?origin:"stored",confidence:oscConfidence(source.confidence).id,rule:oscText(source.rule),note:oscText(source.note),other:source.other&&typeof source.other==="object"?{ref:oscText(source.other.ref),type:oscTypeId(source.other.type),label:oscText(source.other.label)}:null}
}
function oscLinkOrigins(entities,links){
const byRef=new Map()
;(entities||[]).forEach((entity)=>{entity.origins=[];byRef.set(entity.ref,entity)})
;(links||[]).forEach((link)=>{[link.from,link.to].forEach((ref)=>{const entity=byRef.get(ref);if(entity&&entity.origins.indexOf(link.origin)<0)entity.origins.push(link.origin)})})
return entities
}
function oscCount(value){if(Array.isArray(value))return value.length;const number=Number(value);return isFinite(number)&&number>0?Math.floor(number):0}
function oscNormalizeView(raw){
const source=raw&&typeof raw==="object"?raw:{}
const target=source.target&&typeof source.target==="object"?source.target:{}
const authorization=source.authorization&&typeof source.authorization==="object"?source.authorization:{}
const scope=source.scope&&typeof source.scope==="object"?source.scope:{}
const review=source.review&&typeof source.review==="object"?source.review:{}
const notice=source.notice&&typeof source.notice==="object"?source.notice:{}
const seen=new Set()
const entities=oscList(source.entities).map(oscNormalizeEntity).filter((entity)=>{if(!entity.ref||seen.has(entity.ref))return false;seen.add(entity.ref);return true})
const links=oscList(source.links).map(oscNormalizeLink).filter((link)=>link.from&&link.to)
oscLinkOrigins(entities,links)
return {target:{id:oscText(target.id),name:oscText(target.name),kind:oscText(target.kind),archived:target.archived===true,revision:Math.max(1,Math.floor(Number(target.revision)||1))},authorization:{state:oscText(authorization.state).toLowerCase(),project_uid:oscText(authorization.project_uid),project_name:oscText(authorization.project_name||authorization.project),reference:oscText(authorization.reference),valid_until:oscText(authorization.valid_until),project_end_date:oscText(authorization.project_end_date),retention_date:oscText(authorization.retention_date)},scope:{status:oscText(scope.status).toLowerCase()||"no_scope"},counts:source.counts&&typeof source.counts==="object"?source.counts:{},entities,links,review:{held:oscCount(review.held),unchecked:review.unchecked===undefined?entities.filter((entity)=>entity.review).length:oscCount(review.unchecked)},truncated:source.truncated===true,notice:{known:notice.acknowledged!==undefined||source.notice_acknowledged!==undefined,acknowledged:notice.acknowledged===true||source.notice_acknowledged===true}}
}
function oscAuthorization(authorization,now){
const record=authorization&&typeof authorization==="object"?authorization:{state:authorization}
const state=oscText(record.state).toLowerCase()
const until=oscTime(record.valid_until&&/^\d{4}-\d{2}-\d{2}$/.test(record.valid_until)?record.valid_until+"T23:59:59":record.valid_until)
const project=record.project_name||""
if(state==="project_ended"||state==="ended")return {state:"ended",tone:"bad",label:"Project ended",detail:project?"The linked project has ended: "+project:"The linked project has ended"}
if(state==="project_missing")return {state:"missing",tone:"bad",label:"Project missing",detail:"The project of this authorization no longer exists"}
if(state==="expired"||(state==="authorized"&&until&&until<(now||Date.now())))return {state:"expired",tone:"bad",label:"Authorization expired",detail:record.valid_until?"Valid until "+oscFormatDate(record.valid_until,now,true):""}
if(state==="authorized")return {state:"authorized",tone:"ok",label:"Authorized"+(project?": "+project:"")+(record.valid_until?" until "+oscFormatDate(record.valid_until,now,true):""),detail:[record.reference?"Reference "+record.reference:"",record.retention_date?"Keep the data until "+oscFormatDate(record.retention_date,now,true):""].filter(Boolean).join(". ")}
return {state:"none",tone:"warn",label:"Not authorized",detail:"No authorization recorded for this target"}
}
function oscScope(scope){
const status=oscText(scope&&scope.status).toLowerCase()
if(status==="in_scope")return {status,tone:"ok",label:"In scope"}
if(status==="out_of_scope"||status==="blocked"||status==="excluded")return {status:"out_of_scope",tone:"bad",label:"Out of scope"}
return {status:"no_scope",tone:"dim",label:"No scope set"}
}
function oscAccess(view,options,now){
const settings=options||{}
const authorization=oscAuthorization(view&&view.authorization,now)
const scope=oscScope(view&&view.scope)
const archived=settings.readOnly===true||!!(view&&view.target&&view.target.archived)
const blocks=[]
if(archived)blocks.push({id:"archived",tone:"dim",icon:"archive",title:"This profile is archived",text:"The OSINT view is read only.",action:"",actionLabel:""})
if(authorization.state==="none")blocks.push({id:"authorization",tone:"warn",icon:"osint-unauthorized",title:"Record who authorized OSINT on this target before collecting",text:"Viewing stays possible. Adding, importing, linking and keeping results wait until an authorization is recorded.",action:"authorize",actionLabel:"Record authorization"})
if(authorization.state==="expired")blocks.push({id:"authorization",tone:"bad",icon:"osint-unauthorized",title:"The authorization for this target has expired",text:"Record a new one before collecting more data.",action:"authorize",actionLabel:"Record authorization"})
if(authorization.state==="ended")blocks.push({id:"authorization",tone:"bad",icon:"osint-unauthorized",title:"The project for this target has ended",text:"Collecting is stopped. Check the retention date and erase the OSINT data when it is no longer needed.",action:"authorize",actionLabel:"Record authorization"})
if(authorization.state==="missing")blocks.push({id:"authorization",tone:"bad",icon:"osint-unauthorized",title:"The project of this authorization no longer exists",text:"Record a new authorization before collecting more data.",action:"authorize",actionLabel:"Record authorization"})
if(scope.status==="out_of_scope")blocks.push({id:"scope",tone:"bad",icon:"osint-scope",title:"This target is outside the engagement scope",text:"Collecting is stopped. Change the scope rules if this target belongs to the engagement.",action:"scope",actionLabel:"Open scope"})
const canManage=!archived
const canWrite=canManage&&authorization.state==="authorized"
return {authorization,scope,archived,canManage,canWrite,canCollect:canWrite&&scope.status!=="out_of_scope",blocks}
}
function oscManageReason(access){
if(!access)return "The view is loading"
if(access.archived)return "This profile is archived"
return ""
}
function oscWriteReason(access){
const manage=oscManageReason(access)
if(manage)return manage
if(access.authorization.state!=="authorized")return "Record an authorization first"
return ""
}
function oscCollectReason(access){
const write=oscWriteReason(access)
if(write)return write
if(access.scope.status==="out_of_scope")return "This target is out of scope"
return ""
}
function oscMaskEmail(value){const text=oscText(value),at=text.lastIndexOf("@");if(at<1)return oscMaskHandle(text);return text.charAt(0)+"***"+text.slice(at)}
function oscMaskName(value){const parts=oscText(value).trim().split(/\s+/).filter(Boolean);if(!parts.length)return "";return parts.map((part)=>part.charAt(0).toUpperCase()+".").join(" ")}
function oscMaskPhone(value){
const text=oscText(value)
const digits=text.replace(/\D/g,"").length
if(digits<4)return text.replace(/\d/g,"*")
let left=2
return text.split("").reverse().map((character)=>{if(/\d/.test(character)&&left>0){left--;return "*"}return character}).reverse().join("")
}
function oscMaskHandle(value){const text=oscText(value);if(!text)return "";const lead=text.charAt(0)==="@"?2:1;return text.slice(0,lead)+"*".repeat(Math.max(3,Math.min(8,text.length-lead)))}
function oscMaskUrl(value){const text=oscText(value);const found=/^([a-z][a-z0-9+.-]*:\/\/[^/?#]+)(.*)$/i.exec(text);if(!found)return oscMaskHandle(text);return found[2]&&found[2]!=="/"?found[1]+"/***":found[1]}
function oscFieldKind(key){
const name=oscText(key).toLowerCase()
if(/e-?mail|mailbox/.test(name))return "email"
if(/phone|mobile|tel\b|fax/.test(name))return "phone"
if(/handle|username|account_name|login|user_id|nick/.test(name))return "handle"
if(/^(full|preferred|first|last|display|real|given|family)_name$|^name$|author|owner|contact|registrant|manager|affected|employee/.test(name))return "name"
if(/profile_url|profiles$|profile_link/.test(name))return "url"
return ""
}
function oscLabelKind(type){return {person:"name",email:"email",phone:"phone",username:"handle",account:"handle",credential:"handle"}[oscTypeId(type)]||""}
function oscMask(kind,value){
if(kind==="email")return oscMaskEmail(value)
if(kind==="phone")return oscMaskPhone(value)
if(kind==="name")return oscMaskName(value)
if(kind==="handle")return oscMaskHandle(value)
if(kind==="url")return oscMaskUrl(value)
return oscText(value)
}
function oscGuessKind(value){
const text=oscText(value).trim()
if(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text))return "email"
if(/^\+?[\d\s()-]{7,24}$/.test(text)&&text.replace(/\D/g,"").length>=7&&(text.charAt(0)==="+"||/[\s(]/.test(text))&&!/^\d{4}-\d{2}-\d{2}/.test(text))return "phone"
return ""
}
function oscDisplayLabel(entity,reveal){
if(!entity)return ""
if(entity.masked)return entity.label||"Hidden value"
if(reveal||!entity.personal)return entity.label
const kind=oscLabelKind(entity.type)||oscGuessKind(entity.label)||"handle"
if(entity.type==="account"){const cut=entity.label.lastIndexOf(" on ");if(cut>0)return oscMaskHandle(entity.label.slice(0,cut))+entity.label.slice(cut);const colon=entity.label.indexOf(":");if(colon>0&&entity.label.indexOf("://")<0)return entity.label.slice(0,colon+1)+oscMaskHandle(entity.label.slice(colon+1));return oscGuessKind(entity.label)?oscMask(oscGuessKind(entity.label),entity.label):/^[a-z][a-z0-9+.-]*:\/\//i.test(entity.label)?oscMaskUrl(entity.label):oscMaskHandle(entity.label)}
return oscMask(kind,entity.label)
}
function oscDisplayValues(entity,key,value,reveal){
const values=oscValues(value)
if(reveal||(entity&&entity.masked))return values
const kind=key==="value"&&entity&&entity.personal?oscLabelKind(entity.type):oscFieldKind(key)
return values.map((text)=>{const use=kind||(entity&&entity.personal?oscGuessKind(text):"")||oscGuessKind(text);return use?oscMask(use,text):text})
}
function oscSummary(values,limit){const cap=limit||1;const shown=values.slice(0,cap).join(", ");return values.length>cap?shown+" +"+(values.length-cap):shown}
function oscDisplayField(entity,key,value,reveal,limit){return oscSummary(oscDisplayValues(entity,key,value,reveal),limit||2)}
function oscKeyFields(entity,reveal,limit){
const out=[],cap=limit||2
if(!entity)return out
const fields=entity.fields||{}
const wanted=oscType(entity.type).keys.concat(Object.keys(fields))
const taken=new Set()
for(let index=0;index<wanted.length&&out.length<cap;index++){
const key=wanted[index]
if(taken.has(key)||key==="value")continue
taken.add(key)
if(oscValues(fields[key]).join()===entity.label)continue
const text=oscDisplayField(entity,key,fields[key],reveal,1)
if(text)out.push({key,label:oscFieldLabel(key),value:text})
}
return out
}
function oscAllFields(entity,reveal){
if(!entity)return []
const fields=entity.fields||{}
const order=oscType(entity.type).keys.filter((key)=>Object.prototype.hasOwnProperty.call(fields,key)).concat(Object.keys(fields).filter((key)=>oscType(entity.type).keys.indexOf(key)<0).sort())
return order.filter((key)=>!(key==="value"&&oscValues(fields[key]).join()===entity.label)).map((key)=>({key,label:oscFieldLabel(key),values:oscDisplayValues(entity,key,fields[key],reveal),personal:!!oscFieldKind(key)})).filter((row)=>row.values.length)
}
function oscFormatDate(value,now,withYear){
const time=oscTime(value)
if(!time)return ""
const date=new Date(time),current=new Date(now||Date.now())
const text=date.getDate()+" "+OSC_MONTHS[date.getMonth()]
return withYear||date.getFullYear()!==current.getFullYear()?text+" "+date.getFullYear():text
}
function oscFormatDateTime(value){
const time=oscTime(value)
if(!time)return ""
const date=new Date(time)
return date.getDate()+" "+OSC_MONTHS[date.getMonth()]+" "+date.getFullYear()+", "+String(date.getHours()).padStart(2,"0")+":"+String(date.getMinutes()).padStart(2,"0")
}
function oscSeenText(entity,now){
if(!entity)return ""
const first=oscFormatDate(entity.first_seen,now),last=oscFormatDate(entity.last_seen,now)
if(first&&last&&first!==last)return "First seen "+first+", last seen "+last
if(first||last)return "Seen "+(first||last)
return "Not dated"
}
function oscHasData(entities){return (entities||[]).some((entity)=>!entity.root)}
function oscEmptyFilters(){return {type:"",types:[],sources:[],confidence:[],origins:[],review:"all",seen:"any",text:""}}
function oscNormalizeFilters(filters){
const source=filters&&typeof filters==="object"?filters:{}
const levels=OSC_CONFIDENCE.map((level)=>level.id)
return {type:source.type?oscTypeId(source.type):"",types:oscList(source.types).filter((value)=>oscText(value).trim()).map(oscTypeId).filter((value,position,list)=>value&&list.indexOf(value)===position),sources:oscList(source.sources).map(oscText).filter(Boolean),confidence:oscList(source.confidence).map((value)=>oscText(value).toLowerCase()).filter((value)=>levels.indexOf(value)>=0),origins:oscList(source.origins).map((value)=>oscText(value).toLowerCase()).filter((value,position,list)=>OSC_ORIGINS.some((item)=>item.id===value)&&list.indexOf(value)===position),review:OSC_REVIEW.some((item)=>item.id===source.review)?source.review:"all",seen:OSC_SEEN.some((item)=>item.id===source.seen)?source.seen:"any",text:oscText(source.text).slice(0,200)}
}
function oscActiveFilterCount(filters){const state=oscNormalizeFilters(filters);return (state.type?1:0)+state.types.length+state.sources.length+state.confidence.length+state.origins.length+(state.review!=="all"?1:0)+(state.seen!=="any"?1:0)+(state.text.trim()?1:0)}
function oscHaystack(entity){
if(entity._hay!==undefined)return entity._hay
const parts=[entity.label,oscType(entity.type).label,entity.ref].concat(entity.sources.map(oscSourceLabel))
Object.keys(entity.fields||{}).forEach((key)=>oscValues(entity.fields[key]).forEach((text)=>parts.push(text)))
const hay=parts.join("\n").toLowerCase()
Object.defineProperty(entity,"_hay",{value:hay,enumerable:false,writable:true})
return hay
}
function oscMatches(entity,filters,now,skip){
const ignore=skip||""
if(ignore!=="type"&&filters.type&&entity.type!==filters.type)return false
if(ignore!=="type"&&filters.types&&filters.types.length&&filters.types.indexOf(entity.type)<0)return false
if(ignore!=="sources"&&filters.sources.length&&!entity.sources.some((source)=>filters.sources.indexOf(source)>=0))return false
if(ignore!=="confidence"&&filters.confidence.length&&filters.confidence.indexOf(entity.confidence)<0)return false
if(ignore!=="origins"&&filters.origins&&filters.origins.length&&!(entity.origins||[]).some((origin)=>filters.origins.indexOf(origin)>=0))return false
if(ignore!=="review"&&filters.review==="needs"&&!entity.review)return false
if(ignore!=="review"&&filters.review==="checked"&&entity.review)return false
if(filters.seen!=="any"){const hours=OSC_SEEN.find((item)=>item.id===filters.seen).hours;const seen=oscTime(entity.last_seen||entity.first_seen);if(!seen||seen<(now||Date.now())-hours*3600000)return false}
const words=filters.text.trim().toLowerCase().split(/\s+/).filter(Boolean)
if(words.length){const hay=oscHaystack(entity);if(!words.every((word)=>hay.indexOf(word)>=0))return false}
return true
}
function oscFilter(entities,filters,now){const state=oscNormalizeFilters(filters);return (entities||[]).filter((entity)=>oscMatches(entity,state,now,""))}
function oscCounts(entities){const counts={};(entities||[]).forEach((entity)=>{counts[entity.type]=(counts[entity.type]||0)+1});return counts}
function oscTypeOrder(types){
const known=OSC_TYPES.map((type)=>type.id)
return types.slice().sort((first,second)=>{const a=known.indexOf(first),b=known.indexOf(second);if(a>=0&&b>=0)return a-b;if(a>=0)return -1;if(b>=0)return 1;return first.localeCompare(second)})
}
function oscTypeRows(entities,filters,now){
const state=oscNormalizeFilters(filters)
const counts=oscCounts((entities||[]).filter((entity)=>oscMatches(entity,state,now,"type")))
const all=oscCounts(entities)
const rows=oscTypeOrder(Object.keys(all)).map((id)=>{const info=oscType(id);return {id,label:info.plural,icon:info.icon,count:counts[id]||0,total:all[id]}})
return [{id:"",label:"All",icon:"radar",count:rows.reduce((sum,row)=>sum+row.count,0),total:(entities||[]).length}].concat(rows)
}
function oscFacets(entities,filters,now){
const state=oscNormalizeFilters(filters)
const sources={},confidence={},origins={},review={all:0,needs:0,checked:0}
;(entities||[]).forEach((entity)=>{
if(oscMatches(entity,state,now,"sources"))entity.sources.forEach((source)=>{sources[source]=(sources[source]||0)+1})
if(oscMatches(entity,state,now,"confidence"))confidence[entity.confidence]=(confidence[entity.confidence]||0)+1
if(oscMatches(entity,state,now,"origins"))(entity.origins||[]).forEach((origin)=>{origins[origin]=(origins[origin]||0)+1})
if(oscMatches(entity,state,now,"review")){review.all++;if(entity.review)review.needs++;else review.checked++}
})
return {sources:Object.keys(sources).sort((first,second)=>sources[second]-sources[first]||oscSourceLabel(first).localeCompare(oscSourceLabel(second))).map((id)=>({id,label:oscSourceLabel(id),count:sources[id]})),confidence:OSC_CONFIDENCE.map((level)=>({id:level.id,label:level.label,count:confidence[level.id]||0})),origins:OSC_ORIGINS.map((item)=>({id:item.id,label:item.label,count:origins[item.id]||0})),review:OSC_REVIEW.map((item)=>({id:item.id,label:item.label,count:review[item.id]}))}
}
function oscNatural(first,second){return oscText(first).localeCompare(oscText(second),undefined,{numeric:true,sensitivity:"base"})}
function oscSortValue(entity,key){
if(key==="type")return oscType(entity.type).label
if(key==="key"){const fields=oscKeyFields(entity,true,1);return fields.length?fields[0].value:""}
if(key==="sources")return entity.sources.map(oscSourceLabel).join(", ")
return entity.label
}
function oscSort(entities,key,direction){
const column=OSC_COLUMNS.some((item)=>item.id===key)?key:"label"
const sign=direction==="desc"?-1:1
const typeRank=(entity)=>{const position=OSC_TYPES.findIndex((type)=>type.id===entity.type);return position<0?OSC_TYPES.length:position}
return (entities||[]).slice().sort((first,second)=>{
let result=0
if(column==="confidence")result=oscConfidence(first.confidence).rank-oscConfidence(second.confidence).rank
else if(column==="first_seen"||column==="last_seen")result=oscTime(first[column])-oscTime(second[column])
else if(column==="review")result=(first.review?1:0)-(second.review?1:0)
else if(column==="type")result=typeRank(first)-typeRank(second)||oscNatural(first.type,second.type)
else result=oscNatural(oscSortValue(first,column),oscSortValue(second,column))
return result*sign||oscNatural(first.label,second.label)||oscNatural(first.ref,second.ref)
})
}
function oscGroup(entities){
const buckets=new Map()
;(entities||[]).forEach((entity)=>{if(!buckets.has(entity.type))buckets.set(entity.type,[]);buckets.get(entity.type).push(entity)})
return oscTypeOrder(Array.from(buckets.keys())).map((id)=>{const info=oscType(id);return {type:id,label:info.plural,icon:info.icon,items:oscSort(buckets.get(id),"label","asc"),review:buckets.get(id).filter((entity)=>entity.review).length}})
}
function oscGroupSlice(group,shown){const limit=Math.max(OSC_CARD_STEP,Number(shown)||OSC_CARD_STEP);return {items:group.items.slice(0,limit),more:Math.max(0,group.items.length-limit)}}
function oscSelect(selected,ordered,ref,mode,anchor){
const next=new Set(mode==="single"?[]:selected)
if(mode==="range"&&anchor&&ordered.indexOf(anchor)>=0&&ordered.indexOf(ref)>=0){
const from=ordered.indexOf(anchor),to=ordered.indexOf(ref)
ordered.slice(Math.min(from,to),Math.max(from,to)+1).forEach((item)=>next.add(item))
return next
}
if(mode==="toggle"){if(next.has(ref))next.delete(ref);else next.add(ref);return next}
next.add(ref)
return next
}
function oscPrune(selected,entities){const known=new Set((entities||[]).map((entity)=>entity.ref));return new Set(Array.from(selected||[]).filter((ref)=>known.has(ref)))}
function oscRelationLabel(relation){return oscText(relation).replace(/_/g," ")||"related to"}
function oscOriginLabel(origin){const found=OSC_ORIGINS.find((item)=>item.id===origin);return found?found.label:oscText(origin)}
function oscLinksFor(ref,links,byRef){
const groups=new Map()
;(links||[]).forEach((link)=>{
const outgoing=link.from===ref,incoming=link.to===ref
if(!outgoing&&!incoming)return
const symmetric=OSC_SYMMETRIC.indexOf(link.relation)>=0
const direction=symmetric?"both":outgoing?"out":"in"
const otherRef=outgoing?link.to:link.from
const key=link.relation+"|"+direction
if(!groups.has(key))groups.set(key,{relation:link.relation,direction,label:direction==="in"?"is target of \""+oscRelationLabel(link.relation)+"\"":oscRelationLabel(link.relation),items:[]})
groups.get(key).items.push({link,ref:otherRef,entity:byRef&&byRef.get?byRef.get(otherRef)||null:null,other:link.other&&link.other.ref===otherRef?link.other:null})
})
return Array.from(groups.values()).sort((first,second)=>OSC_RELATIONS.indexOf(first.relation)-OSC_RELATIONS.indexOf(second.relation)||first.direction.localeCompare(second.direction))
}
function oscOwners(links){
const owners=new Map()
;(links||[]).forEach((link)=>{if(link.origin==="structural"&&["has_email","has_phone","uses_username","has_account"].indexOf(link.relation)>=0&&!owners.has(link.to))owners.set(link.to,link.from)})
return owners
}
function oscOwnerField(entity,owners,byRef,reveal){
if(!entity||!owners||!owners.has(entity.ref))return null
const owner=byRef&&byRef.get?byRef.get(owners.get(entity.ref)):null
if(!owner)return null
return {key:"owner",label:owner.root?"Mailbox of":"Belongs to",value:oscDisplayLabel(owner,reveal)||oscType(owner.type).label}
}
function oscRefParts(ref){
const text=oscText(ref)
const cut=text.indexOf(":")
if(cut<1)return {kind:"",section:"",field:"",id:text}
const kind=text.slice(0,cut),rest=text.slice(cut+1)
if(kind==="rec"||kind==="val"){const last=rest.lastIndexOf(":");if(last<1)return {kind,section:"",field:"",id:rest};const path=rest.slice(0,last);const dot=path.indexOf(".");return {kind,section:dot>=0?path.slice(0,dot):path,field:dot>=0?path.slice(dot+1):"",id:rest.slice(last+1)}}
return {kind,section:"",field:"",id:rest}
}
function oscNormalizeColumns(saved){
const wanted=Array.isArray(saved)?saved.map(oscText):null
return OSC_COLUMNS.map((column)=>Object.assign({},column,{shown:column.locked||(wanted?wanted.indexOf(column.id)>=0:column.shown)}))
}
function oscNormalizeDetail(raw,fallback){
const source=raw&&typeof raw==="object"?raw:{}
const body=source.entity&&typeof source.entity==="object"?source.entity:source.ref?source:null
const entity=body?oscNormalizeEntity(body):fallback||null
const imports=oscList(source.imports).map((row)=>{const item=row&&typeof row==="object"?row:{};return {id:oscText(item.id),source:oscText(item.source)||"manual",label:oscText(item.label),format:oscText(item.format),imported_at:oscText(item.imported_at),by:oscText(item.by),evidence_uid:oscText(item.evidence_uid),undone:item.undone===true}}).sort((first,second)=>oscTime(second.imported_at)-oscTime(first.imported_at))
const history=oscList(source.history!==undefined?source.history:body&&body.history).map((row)=>{const item=row&&typeof row==="object"?row:{};return {at:oscText(item.at),change:oscText(item.change)||"changed",path:oscText(item.path),old_value:oscText(item.old_value),new_value:oscText(item.new_value),source:oscText(item.source),by:oscText(item.by)}}).sort((first,second)=>oscTime(second.at)-oscTime(first.at))
const links=source.links===undefined?null:oscList(source.links).map(oscNormalizeLink).filter((link)=>link.from&&link.to)
return {entity,imports,history,links}
}
function oscHistoryText(row,entity,reveal){
const field=oscFieldLabel(oscText(row.path).split(".").pop())
const show=(value)=>{if(!value)return "";const kind=reveal||(entity&&entity.masked)?"":oscFieldKind(oscText(row.path).split(".").pop())||oscGuessKind(value);return kind?oscMask(kind,value):value}
const before=show(row.old_value),after=show(row.new_value)
if(row.change==="added")return (field||"Value")+" added"+(after?": "+after:"")
if(row.change==="removed")return (field||"Value")+" removed"+(before?": "+before:"")
if(row.change==="stale")return (field||"Value")+" marked stale"
return (field||"Value")+" changed"+(before||after?": "+(before||"empty")+" to "+(after||"empty"):"")
}
function oscPickCandidates(entities,query,exclude,type,limit){
const words=oscText(query).trim().toLowerCase().split(/\s+/).filter(Boolean)
const skip=new Set(oscList(exclude))
const out=[]
for(let index=0;index<(entities||[]).length&&out.length<(limit||30);index++){
const entity=entities[index]
if(skip.has(entity.ref)||(type&&entity.type!==type))continue
if(words.length){const hay=oscHaystack(entity);if(!words.every((word)=>hay.indexOf(word)>=0))continue}
out.push(entity)
}
return out
}
function oscPlural(count,one,many){return count+" "+(count===1?one:many||one+"s")}
function oscErrorText(error,fallback){
let text=error&&typeof error==="object"?oscText(error.message||error.error):oscText(error)
text=text.replace(/^(ValueError|Exception|Error|RuntimeError|PermissionError):\s*/,"").trim()
if(!text||/^\s*Traceback/.test(text)||text.length>300)return fallback||"Something went wrong"
return text
}
function oscDataRow(item,now){
const source=item&&typeof item==="object"?item:{}
const counts=source.counts&&typeof source.counts==="object"?source.counts:{}
const types=oscTypeOrder(Object.keys(counts)).filter((id)=>oscCount(counts[id])>0).map((id)=>({id,label:oscType(id).plural,icon:oscType(id).icon,count:oscCount(counts[id])}))
const review=source.review&&typeof source.review==="object"?source.review:{}
const total=source.total===undefined?types.reduce((sum,type)=>sum+type.count,0):oscCount(source.total)
return {id:oscText(source.target_id!==undefined?source.target_id:source.id),name:oscText(source.name),kind:oscText(source.kind),total,types,held:oscCount(review.held),unchecked:oscCount(review.unchecked),review:oscCount(review.held)+oscCount(review.unchecked),authorization:oscAuthorization(source.authorization,now),retention:oscText(source.retention_date),monitors:{total:oscCount(source.monitors&&source.monitors.total),enabled:Math.min(oscCount(source.monitors&&source.monitors.total),oscCount(source.monitors&&source.monitors.enabled))}}
}
function oscDataRows(overview,query,now){
const source=overview&&typeof overview==="object"?overview:{}
const words=oscText(query).trim().toLowerCase().split(/\s+/).filter(Boolean)
const rows=oscList(source.items).map((item)=>oscDataRow(item,now)).filter((row)=>row.id&&words.every((word)=>(row.name+" "+row.kind).toLowerCase().indexOf(word)>=0)).sort((first,second)=>second.review-first.review||(second.authorization.state==="authorized"?1:0)-(first.authorization.state==="authorized"?1:0)||second.total-first.total||oscNatural(first.name,second.name))
return {rows,entities:rows.reduce((sum,row)=>sum+row.total,0),review:rows.reduce((sum,row)=>sum+row.review,0)}
}
function oscRemoveValue(document,path,valueId){
const fields=document&&document.fields
if(!fields||!Object.prototype.hasOwnProperty.call(fields,path)||!valueId)return false
const value=fields[path]
if(Array.isArray(value)){const kept=value.filter((entry)=>!(entry&&typeof entry==="object"&&entry.id===valueId));if(kept.length===value.length)return false;if(kept.length)fields[path]=kept;else delete fields[path];return true}
if(value&&typeof value==="object"&&value.id===valueId){delete fields[path];return true}
return false
}
const OSC_MONITOR_DEMO="osint-domain-watch"
const OSC_TOOL_ELEMENTS={domain:{element:"Domain",pattern:/^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$/},email:{element:"Email",pattern:/^[A-Za-z0-9._%+-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$/},username:{element:"Username",pattern:/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/}}
function oscToolSubject(entity){
if(!entity||typeof entity!=="object")return null
const type=entity.type==="account"?"username":entity.type
const spec=OSC_TOOL_ELEMENTS[type]
if(!spec)return null
const raw=entity.type==="account"?oscValues(entity.fields&&entity.fields.handle)[0]||"":entity.label
const value=oscText(raw).trim().replace(/^@/,"")
return {type,element:spec.element,value,safe:spec.pattern.test(value)}
}
function oscToolSubjects(view){
const out=[],seen=new Set()
;((view&&view.entities)||[]).forEach((entity)=>{
if(entity.type!=="domain"||out.length>=20)return
const subject=oscToolSubject(entity)
if(!subject||!subject.safe||seen.has(subject.value.toLowerCase()))return
seen.add(subject.value.toLowerCase())
out.push(subject)
})
return out.sort((first,second)=>first.value.split(".").length-second.value.split(".").length||first.value.localeCompare(second.value))
}
function oscElements(){return typeof LoyaElements!=="undefined"&&LoyaElements?LoyaElements:typeof require==="function"?require("../components/elements.js"):null}
function oscToolElements(template){
const helper=oscElements(),found=[]
if(!helper)return found
helper.parse(oscText(template)).forEach((span)=>{const key=oscText(span.key).trim().toLowerCase();if(key&&(span.kind==="element"||span.kind==="forced")&&found.indexOf(key)<0)found.push(key)})
return found
}
function oscToolsFor(tools,subject){
if(!subject)return []
const wanted=subject.element.toLowerCase()
return oscList(tools).filter((tool)=>tool&&typeof tool==="object"&&!tool.hidden&&tool.kind!=="gui"&&(tool.category==="osint"||!!tool.touches||!!tool.integration)&&oscToolElements(tool.arguments).indexOf(wanted)>=0).map((tool)=>({id:oscText(tool.id),name:oscText(tool.name)||oscText(tool.alias),alias:oscText(tool.alias),installed:tool.installed!==false&&tool.available!==false,touches:oscText(tool.touches),arguments:oscText(tool.arguments)})).sort((first,second)=>first.name.localeCompare(second.name))
}
function oscToolArguments(template,subject){
if(!subject||!subject.safe)return {ok:false,arguments:"",error:"This value has characters that are not safe on a command line. Run the tool from the Tools tab and type the value yourself."}
const wanted=subject.element.toLowerCase(),helper=oscElements()
let used=false
const text=helper?helper.fill(oscText(template),(key)=>{if(oscText(key).trim().toLowerCase()!==wanted)return undefined;used=true;return subject.value}):""
return used?{ok:true,arguments:text,error:""}:{ok:false,arguments:"",error:"This tool takes no "+subject.element.toLowerCase()+"."}
}
function oscMonitorText(monitors){
const total=oscCount(monitors&&monitors.total),enabled=Math.min(total,oscCount(monitors&&monitors.enabled))
if(!total)return "None"
return enabled===total?String(total):enabled+" of "+total+" on"
}
function oscDeletePlan(refs){
const plan={records:[],values:[],unsupported:[]}
oscList(refs).forEach((ref)=>{const parts=oscRefParts(ref);if(parts.kind==="rec"&&parts.section&&parts.id)plan.records.push({ref,section:parts.section,id:parts.id});else if(parts.kind==="val"&&parts.section&&parts.field&&parts.id)plan.values.push({ref,path:parts.section+"."+parts.field,id:parts.id});else if(parts.kind==="txt"&&/^[0-9]{1,12}$/.test(parts.id))plan.records.push({ref,section:"text",id:parts.id});else plan.unsupported.push(ref)})
return plan
}
const LoyaOsintCore={OSC_TYPES,OSC_CONFIDENCE,OSC_RELATIONS,OSC_SYMMETRIC,OSC_ORIGINS,OSC_SEEN,OSC_REVIEW,OSC_MODES,OSC_COLUMNS,OSC_CARD_STEP,OSC_NOTICE,oscText,oscList,oscValues,oscCompleteness,oscHandleText,oscTypeId,oscType,oscConfidence,oscFieldLabel,oscSourceLabel,oscSourceClass,oscTime,oscNormalizeEntity,oscNormalizeLink,oscNormalizeView,oscLinkOrigins,OSC_MONITOR_DEMO,OSC_TOOL_ELEMENTS,oscToolSubject,oscToolSubjects,oscToolElements,oscToolsFor,oscToolArguments,oscMonitorText,oscAuthorization,oscScope,oscAccess,oscManageReason,oscWriteReason,oscCollectReason,oscMaskEmail,oscMaskName,oscMaskPhone,oscMaskHandle,oscMaskUrl,oscFieldKind,oscMask,oscGuessKind,oscDisplayLabel,oscDisplayValues,oscDisplayField,oscKeyFields,oscAllFields,oscFormatDate,oscFormatDateTime,oscSeenText,oscHasData,oscEmptyFilters,oscNormalizeFilters,oscActiveFilterCount,oscFilter,oscCounts,oscTypeRows,oscFacets,oscSort,oscGroup,oscGroupSlice,oscSelect,oscPrune,oscRelationLabel,oscOriginLabel,oscLinksFor,oscOwners,oscOwnerField,oscRefParts,oscNormalizeColumns,oscNormalizeDetail,oscHistoryText,oscPickCandidates,oscPlural,oscErrorText,oscDataRow,oscDataRows,oscSummary,oscRemoveValue,oscDeletePlan}
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintCore
