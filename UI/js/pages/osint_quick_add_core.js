const OQC_KINDS={person:"person",people:"person",employee:"person",org:"organization",organization:"organization",company:"organization",email:"email",mail:"email",username:"username",user:"username",handle:"username",account:"account",social:"account",phone:"phone",tel:"phone",domain:"domain",subdomain:"domain",host:"host",ip:"host",asn:"asn",as:"asn",doc:"document",document:"document",breach:"breach",leak:"breach"}
const OQC_PRIMARY=["person","org","email","username","account","phone","domain","host","asn","document","breach"]
const OQC_WIRE={person:"person",organization:"org",email:"email",username:"username",account:"account",phone:"phone",domain:"domain",host:"host",asn:"asn",document:"document",breach:"breach"}
const OQC_RELATIONS=["works_for","member_of","has_email","has_phone","has_account","uses_username","owns_domain","registered_to","resolves_to","announced_by","issued_for","authored","appears_in","mentions","located_at","same_as","related_to"]
const OQC_PERSONAL_MAIL=["gmail.com","googlemail.com","yahoo.com","ymail.com","hotmail.com","outlook.com","live.com","msn.com","icloud.com","me.com","aol.com","proton.me","protonmail.com","tutanota.com","tuta.io","fastmail.com","hey.com","gmx.com","gmx.net","gmx.de","web.de","mail.com","mail.ru","yandex.ru","yandex.com","qq.com","163.com","126.com","zoho.com"]
const OQC_EXAMPLES=["email jane.example@example.com","person \"Jane Example\" has_email email jane.example@example.com","domain shop.example.com resolves_to host 192.0.2.10","account github:jexample","asn AS64500"]
const OQC_LINE_MAX=500
const OQC_MAX_VALUE=300
function oqcCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("./osint_core.js")}
function oqcText(value){return value===undefined||value===null?"":String(value)}
function oqcTokenize(line){
const text=oqcText(line)
const tokens=[]
let position=0
while(position<text.length){
const character=text.charAt(position)
if(/\s/.test(character)){position++;continue}
if(character==="\""||character==="'"){
const end=text.indexOf(character,position+1)
if(end<0)return {tokens,error:"Close the quote that starts at character "+(position+1)}
tokens.push({text:text.slice(position+1,end),quoted:true})
position=end+1
continue
}
let end=position
while(end<text.length&&!/\s/.test(text.charAt(end)))end++
tokens.push({text:text.slice(position,end),quoted:false})
position=end
}
return {tokens,error:""}
}
function oqcKind(token){if(!token||token.quoted)return "";const key=token.text.toLowerCase();return Object.prototype.hasOwnProperty.call(OQC_KINDS,key)?OQC_KINDS[key]:""}
function oqcRelation(token){if(!token||token.quoted)return "";const key=token.text.toLowerCase().replace(/-/g,"_");return OQC_RELATIONS.indexOf(key)>=0?key:""}
function oqcIsIp(value){
const text=oqcText(value)
if(/^\d{1,3}(\.\d{1,3}){3}$/.test(text))return text.split(".").every((part)=>Number(part)<=255)
return /^[0-9a-f:]+$/i.test(text)&&text.indexOf(":")>=0&&text.split(":").length>2&&text.split(":").length<=8
}
function oqcIsHostname(value){const text=oqcText(value);return text.length<=253&&/^(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z]{2,63}$/i.test(text)}
function oqcCheck(type,value){
const text=oqcText(value).trim()
if(!text)return {ok:false,message:"Type a value after the kind",note:""}
if(text.length>OQC_MAX_VALUE)return {ok:false,message:"A value is at most "+OQC_MAX_VALUE+" characters",note:""}
if(/[\u0000-\u001f\u007f]/.test(text))return {ok:false,message:"A value cannot hold control characters",note:""}
if(type==="email"){
if(!/^[^\s@"<>()]+@[^\s@"<>()]+\.[^\s@"<>()]{2,}$/.test(text))return {ok:false,message:"This does not look like an email address",note:""}
const domain=text.slice(text.lastIndexOf("@")+1).toLowerCase()
if(OQC_PERSONAL_MAIL.indexOf(domain)>=0)return {ok:true,message:"",note:"Personal mailbox: it is held for review, not stored"}
return {ok:true,message:"",note:""}
}
if(type==="domain")return oqcIsHostname(text)?{ok:true,message:"",note:""}:{ok:false,message:"This does not look like a domain name",note:""}
if(type==="host")return oqcIsIp(text)||oqcIsHostname(text)||/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/i.test(text)?{ok:true,message:"",note:""}:{ok:false,message:"A host is an IP address or a host name",note:""}
if(type==="phone"){const digits=text.replace(/\D/g,"").length;return /^\+?[\d\s().-]+$/.test(text)&&digits>=5&&digits<=15?{ok:true,message:"",note:""}:{ok:false,message:"A phone number has 5 to 15 digits",note:""}}
if(type==="asn")return /^(AS)?\d{1,10}$/i.test(text)?{ok:true,message:"",note:""}:{ok:false,message:"An ASN looks like AS64500",note:""}
if(type==="username")return /\s/.test(text)?{ok:false,message:"A username has no spaces",note:""}:{ok:true,message:"",note:""}
if(type==="person")return {ok:true,message:"",note:"Work data only: no private address, birth date or personal accounts"}
if(type==="account")return {ok:true,message:"",note:/[:/]/.test(text)?"":"Tip: write platform:handle, like github:jexample, or paste the profile address"}
return {ok:true,message:"",note:""}
}
function oqcCanonical(type,value){
const text=oqcText(value).trim()
if(type==="email"||type==="domain")return text.toLowerCase()
if(type==="asn")return "AS"+text.replace(/^as/i,"")
if(type==="username")return text.replace(/^@/,"")
return text
}
function oqcReadPart(tokens,start){
const type=oqcKind(tokens[start])
if(!type)return {ok:false,error:tokens[start]?"\""+tokens[start].text+"\" is not a kind. Start with one of: "+OQC_PRIMARY.join(", "):"Start with a kind: "+OQC_PRIMARY.join(", "),next:start}
const words=[]
let position=start+1
while(position<tokens.length){
const token=tokens[position]
if(token.quoted){if(words.length)break;words.push(token.text);position++;break}
if(oqcRelation(token)&&words.length)break
words.push(token.text)
position++
}
return {ok:true,error:"",type,value:oqcCanonical(type,words.join(" ")),next:position}
}
function oqcParse(line){
const text=oqcText(line)
if(!text.trim())return {state:"empty",ok:false,error:"",parts:[],relation:""}
if(text.length>OQC_LINE_MAX||/[\r\n]/.test(text))return {state:"invalid",ok:false,error:"Quick add takes one line of at most "+OQC_LINE_MAX+" characters",parts:[],relation:""}
const read=oqcTokenize(text)
if(read.error)return {state:"invalid",ok:false,error:read.error,parts:[],relation:""}
const first=oqcReadPart(read.tokens,0)
if(!first.ok)return {state:"invalid",ok:false,error:first.error,parts:[],relation:""}
const parts=[{type:first.type,value:first.value}]
let relation=""
if(first.next<read.tokens.length){
relation=oqcRelation(read.tokens[first.next])
if(!relation)return {state:"invalid",ok:false,error:"\""+read.tokens[first.next].text+"\" is not a relation. Put a value with spaces in quotes, or use one of: "+OQC_RELATIONS.slice(0,6).join(", ")+"...",parts,relation:""}
const second=oqcReadPart(read.tokens,first.next+1)
if(!second.ok)return {state:"invalid",ok:false,error:first.next+1<read.tokens.length?second.error:"After \""+relation+"\" type a kind and a value",parts,relation}
parts.push({type:second.type,value:second.value})
if(second.next<read.tokens.length)return {state:"invalid",ok:false,error:"One line holds at most two items and one relation. Put a value with spaces in quotes.",parts,relation}
}
for(let index=0;index<parts.length;index++){const check=oqcCheck(parts[index].type,parts[index].value);if(!check.ok)return {state:"invalid",ok:false,error:check.message,parts,relation}}
return {state:"ready",ok:true,error:"",parts,relation}
}
function oqcPreview(line){
const core=oqcCore()
const parsed=oqcParse(line)
const items=parsed.parts.map((part)=>{const check=oqcCheck(part.type,part.value);const info=core.oscType(part.type);return {type:part.type,typeLabel:info.label,icon:info.icon,value:part.value,personal:info.personal,note:check.ok?check.note:"",held:check.ok&&/held for review/.test(check.note)}})
return {state:parsed.state,ok:parsed.ok,message:parsed.error,items,relation:parsed.relation?{id:parsed.relation,label:core.oscRelationLabel(parsed.relation)}:null}
}
function oqcSuggest(line){
const text=oqcText(line)
const read=oqcTokenize(text)
const tokens=read.tokens
const typingNew=/\s$/.test(text)||!text
if(!tokens.length)return {kind:"kind",items:OQC_PRIMARY.slice()}
if(tokens.length===1&&!typingNew&&!tokens[0].quoted){const start=tokens[0].text.toLowerCase();if(oqcKind(tokens[0])&&OQC_PRIMARY.indexOf(start)>=0)return {kind:"",items:[]};return {kind:"kind",items:OQC_PRIMARY.filter((name)=>name.indexOf(start)===0)}}
const parsed=oqcParse(text)
if(parsed.ok&&parsed.parts.length===1&&typingNew)return {kind:"relation",items:OQC_RELATIONS.slice()}
const last=tokens[tokens.length-1]
if(!typingNew&&!last.quoted&&tokens.length>2&&parsed.parts.length===1){const start=last.text.toLowerCase();const hits=OQC_RELATIONS.filter((name)=>name.indexOf(start)===0&&name!==start);if(hits.length)return {kind:"relation",items:hits}}
if(parsed.relation&&parsed.parts.length===1&&typingNew)return {kind:"kind",items:OQC_PRIMARY.slice()}
return {kind:"",items:[]}
}
function oqcApplySuggestion(line,word){
const text=oqcText(line)
if(!text||/\s$/.test(text))return text+word+" "
const cut=text.search(/\S+$/)
return text.slice(0,cut<0?text.length:cut)+word+" "
}
function oqcQuote(value){return "\""+oqcText(value).replace(/\\/g,"\\\\").replace(/"/g,"\\\"")+"\""}
function oqcWireLine(line){
const parsed=oqcParse(line)
if(!parsed.ok)return ""
const words=[]
parsed.parts.forEach((part,index)=>{if(index===1)words.push(parsed.relation);words.push(OQC_WIRE[part.type]||part.type,oqcQuote(part.value))})
const wire=words.join(" ")
return wire.length>OQC_LINE_MAX?"":wire
}
function oqcNormalizeServer(raw){
const core=oqcCore()
const source=raw&&typeof raw==="object"?raw:{}
const list=(value)=>core.oscList(value).filter((item)=>item&&typeof item==="object")
const error=oqcText(source.error||(source.ok===false?source.message:""))
const parsed=source.parsed&&typeof source.parsed==="object"?source.parsed:{}
const entities=[parsed.subject,parsed.object].filter((item)=>item&&typeof item==="object"&&item.value!==undefined).map((item)=>{const type=core.oscTypeId(item.type);return {type,typeLabel:core.oscType(type).label,icon:core.oscType(type).icon,value:oqcText(item.value),personal:core.oscType(type).personal}})
const held=list(source.held).map((item)=>({reason:oqcText(item.reason)||"personal",text:oqcText(item.reason_text),value:oqcText(item.label||item.value)}))
const link=source.link&&typeof source.link==="object"&&source.link.relation?{relation:oqcText(source.link.relation),label:core.oscRelationLabel(source.link.relation)}:null
const counts=source.counts&&typeof source.counts==="object"?source.counts:{}
const number=(key)=>Math.max(0,Number(counts[key])||0)
return {ok:!error,error,entities,held,link,writable:source.writable!==false,saved:source.saved===true,added:number("added")+number("new")+number("created"),updated:number("updated")+number("merged")+number("existing"),importId:oqcText(source.import_id)}
}
function oqcResultText(result){
const core=oqcCore()
if(!result||!result.ok)return result&&result.error?result.error:"Nothing was added"
const parts=[]
const stored=Math.max(0,result.entities.length-result.held.length)
if(result.added||result.updated){if(result.added)parts.push(core.oscPlural(result.added,"value")+" added");if(result.updated)parts.push(core.oscPlural(result.updated,"value")+" already known")}
else if(stored)parts.push(core.oscPlural(stored,"item")+" added")
if(result.link&&result.saved)parts.push("linked with \""+result.link.label+"\"")
if(result.held.length)parts.push(core.oscPlural(result.held.length,"item")+" held for review")
return parts.length?parts.join(", "):"Added"
}
const OQC_PASTE_TYPES=["email","phone","domain","host","account","username","asn"]
const OQC_PASTE_MAX=500
const OQC_PASTE_TEXT_MAX=1000000
function oqcPasteItems(raw){
const core=oqcCore()
const source=raw&&typeof raw==="object"?raw:{}
const seen=new Set(),items=[]
core.oscList(source.items).forEach((entry)=>{
if(!entry||typeof entry!=="object")return
const type=core.oscTypeId(entry.type),value=oqcText(entry.value).trim()
if(OQC_PASTE_TYPES.indexOf(type)<0||!value||value.length>OQC_MAX_VALUE||/[\r\n\0]/.test(value))return
const key=type+":"+value.toLowerCase()
if(seen.has(key))return
seen.add(key)
const info=core.oscType(type)
items.push({key,type,typeLabel:info.label,icon:info.icon,value,line:OQC_WIRE[type]+" "+oqcQuote(value),held:entry.personal===true})
})
return {items,truncated:source.truncated===true}
}
function oqcPasteGroups(items){
const core=oqcCore()
return core.OSC_TYPES.map((type)=>({type:type.id,label:type.plural,icon:type.icon,items:(items||[]).filter((item)=>item.type===type.id)})).filter((group)=>group.items.length)
}
function oqcPasteDefault(items){return new Set((items||[]).filter((item)=>!item.held).slice(0,OQC_PASTE_MAX).map((item)=>item.key))}
function oqcPasteLines(items,picked){
const wanted=picked instanceof Set?picked:new Set(picked||[])
return (items||[]).filter((item)=>wanted.has(item.key)).slice(0,OQC_PASTE_MAX).map((item)=>item.line)
}
function oqcPasteResultText(raw){
const core=oqcCore()
const source=raw&&typeof raw==="object"?raw:{}
const counts=source.counts&&typeof source.counts==="object"?source.counts:{},osint=source.osint&&typeof source.osint==="object"?source.osint:{}
const number=(from,key)=>Math.max(0,Math.floor(Number(from[key])||0))
const added=number(counts,"values_new")+number(counts,"records_new"),known=number(counts,"values_dup")+number(counts,"records_updated"),held=number(osint,"held")
const parts=[]
if(added)parts.push(core.oscPlural(added,"item")+" added, waiting in Review as unchecked")
if(known)parts.push(known+" already known")
if(held)parts.push(core.oscPlural(held,"item")+" held for review")
return parts.length?parts.join(", "):"Nothing new was added"
}
const LoyaOsintQuickAddCore={OQC_PASTE_TYPES,OQC_PASTE_MAX,OQC_PASTE_TEXT_MAX,oqcPasteItems,oqcPasteGroups,oqcPasteDefault,oqcPasteLines,oqcPasteResultText,OQC_KINDS,OQC_PRIMARY,OQC_RELATIONS,OQC_PERSONAL_MAIL,OQC_EXAMPLES,OQC_MAX_VALUE,OQC_LINE_MAX,OQC_WIRE,oqcQuote,oqcWireLine,oqcTokenize,oqcKind,oqcRelation,oqcIsIp,oqcIsHostname,oqcCheck,oqcCanonical,oqcParse,oqcPreview,oqcSuggest,oqcApplySuggestion,oqcNormalizeServer,oqcResultText}
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintQuickAddCore
