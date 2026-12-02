const LoyaProfileValues=(()=>{
const URL_SCHEMES=["http","https","ftp","ftps","ws","wss","ssh","smb","ldap","ldaps","rdp"]
const ITEM_TYPES={list:"item",ipv4_list:"ipv4",ipv6_list:"ipv6",ip_list:"ip",cidr_list:"cidr",hostname_list:"hostname",domain_list:"domain",url_list:"url",email_list:"email",phone_list:"phone",mac_list:"mac"}
const ITEM_ALIASES={ipv4:"ipv4",ipv6:"ipv6",ip:"ip",cidr:"cidr",hostname:"hostname",domain:"domain",phone:"phone",mac:"mac"}
const LIST_TYPES=Object.keys(ITEM_TYPES)
const FIELD_TYPES=["text","textarea","number","date","url","email","select","multi_select"].concat(LIST_TYPES,["record_ref","record_ref_list"])
const ORDINALS=["first","second","third","fourth"]
const TOOL_SOURCES=["nmap","masscan","nuclei","ffuf","httpx","subfinder","amass","assetfinder","dnsx","naabu","theharvester","crtsh","holehe"]
const SOURCE_LABELS={manual:"Manual",migrated:"Migrated",import:"Import",list_import:"List import",osint:"OSINT",ai:"AI",chain:"Chain",api:"API",nmap:"nmap",masscan:"masscan",nuclei:"nuclei",ffuf:"ffuf",httpx:"httpx",subfinder:"subfinder",amass:"amass",assetfinder:"assetfinder",dnsx:"dnsx",naabu:"naabu",theharvester:"theHarvester",crtsh:"crt.sh",holehe:"holehe"}
const DNS_TYPES=["A","AAAA","CNAME","MX","NS","TXT","SRV","CAA","PTR","SOA"]
const CHIP_LIMIT=12
function ok(value,warning){return {ok:true,value,error:"",warning:warning||""}}
function bad(error){return {ok:false,value:null,error,warning:""}}
function text(raw){return raw===undefined||raw===null?"":String(raw)}
function escape(value){return text(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function formatCount(count){return String(count).replace(/\B(?=(\d{3})+(?!\d))/g," ")}
function plural(count,word){return formatCount(count)+" "+word+(count===1?"":"s")}
function isListType(type){return Object.prototype.hasOwnProperty.call(ITEM_TYPES,type)}
function itemType(type){return ITEM_TYPES[type]||ITEM_ALIASES[type]||type}
function parseIPv4(value){
const parts=value.split(".")
if(parts.length!==4)return null
const octets=[]
for(const part of parts){if(!/^\d{1,3}$/.test(part)||(part.length>1&&part[0]==="0")||Number(part)>255)return null;octets.push(Number(part))}
return octets
}
function ipv4Problem(value){
if(value.indexOf(":")>=0)return "This is an IPv6 address, the field takes IPv4"
const parts=value.split(".")
if(parts.length!==4)return "An IPv4 address has four parts like 10.0.0.1"
for(let index=0;index<4;index++){
const part=parts[index]
if(!/^\d+$/.test(part))return part?"\""+part+"\" is not a number in the "+ORDINALS[index]+" part":"The "+ORDINALS[index]+" part is empty"
if(part.length>1&&part[0]==="0")return "Leading zeros are not allowed in the "+ORDINALS[index]+" part"
if(Number(part)>255)return part+" is above 255 in the "+ORDINALS[index]+" part"
}
return ""
}
function parseIPv6(value){
if(!value||/[^0-9a-fA-F:.]/.test(value))return null
let body=value,tail=[]
if(value.indexOf(".")>=0){
const lastColon=value.lastIndexOf(":")
if(lastColon<0)return null
const octets=parseIPv4(value.slice(lastColon+1))
if(!octets)return null
tail=[(octets[0]<<8)|octets[1],(octets[2]<<8)|octets[3]]
body=value.slice(0,lastColon)
if(body.endsWith(":"))body+=":"
}
const halves=body.split("::")
if(halves.length>2)return null
const groupsOf=(part)=>part===""?[]:part.split(":")
let groups
if(halves.length===2){
const head=groupsOf(halves[0]),rest=groupsOf(halves[1])
if(head.length+rest.length+tail.length>7)return null
groups=head.concat(new Array(8-tail.length-head.length-rest.length).fill("0"),rest)
}else{
groups=groupsOf(body)
if(groups.length+tail.length!==8)return null
}
const numbers=[]
for(const group of groups){if(!/^[0-9a-fA-F]{1,4}$/.test(group))return null;numbers.push(parseInt(group,16))}
return numbers.concat(tail)
}
function formatIPv6(numbers){
if(numbers.slice(0,5).every((part)=>part===0)&&numbers[5]===0xffff)return "::ffff:"+[numbers[6]>>8,numbers[6]&255,numbers[7]>>8,numbers[7]&255].join(".")
let bestStart=-1,bestLength=0,runStart=-1
for(let index=0;index<=8;index++){
if(index<8&&numbers[index]===0){if(runStart<0)runStart=index;continue}
if(runStart>=0&&index-runStart>bestLength){bestStart=runStart;bestLength=index-runStart}
runStart=-1
}
const hex=numbers.map((part)=>part.toString(16))
if(bestLength<2)return hex.join(":")
return hex.slice(0,bestStart).join(":")+"::"+hex.slice(bestStart+bestLength).join(":")
}
function ipv6Problem(value){
if(value.indexOf("%")>=0)return "Zone ids like %eth0 are not allowed"
if(/^\d{1,3}(\.\d{1,3}){3}$/.test(value))return "This is an IPv4 address, the field takes IPv6"
if((value.match(/::/g)||[]).length>1)return "\"::\" can appear only once in an IPv6 address"
const wrong=value.split(/[:.]/).find((part)=>part&&!/^[0-9a-fA-F]{1,4}$/.test(part))
if(wrong!==undefined)return "\""+wrong+"\" is not valid in an IPv6 address"
return "An IPv6 address has eight groups like 2001:db8::1"
}
function normalizeIPv4(value){const octets=parseIPv4(value);return octets?ok(octets.join(".")):bad(ipv4Problem(value))}
function normalizeIPv6(value){if(value.indexOf("%")>=0)return bad(ipv6Problem(value));const numbers=parseIPv6(value);return numbers?ok(formatIPv6(numbers)):bad(ipv6Problem(value))}
function normalizeIP(value){if(value.indexOf(":")>=0)return normalizeIPv6(value);return normalizeIPv4(value)}
function maskPrefix(octets){
const bits=octets.map((part)=>part.toString(2).padStart(8,"0")).join("")
if(/^1*0*$/.test(bits))return bits.indexOf("0")<0?32:bits.indexOf("0")
if(/^0*1*$/.test(bits))return bits.indexOf("1")<0?32:bits.indexOf("1")
return -1
}
function normalizeCidr(value,field){
const slash=value.indexOf("/")
if(slash<0)return bad(parseIPv4(value)||parseIPv6(value)?"This is a single address, use the address field":"A range looks like 10.0.0.0/24")
if(value.indexOf("/",slash+1)>=0)return bad("A range has one slash, like 10.0.0.0/24")
const address=value.slice(0,slash),prefixText=value.slice(slash+1)
const want=field&&(field.version||field.family||field.ip_version)
const wantVersion=want===4||want==="4"||want==="v4"||want==="ipv4"?4:want===6||want==="6"||want==="v6"||want==="ipv6"?6:0
const v4=parseIPv4(address)
if(v4){
if(wantVersion===6)return bad("This field takes IPv6 ranges")
let prefix
if(/^\d+$/.test(prefixText))prefix=Number(prefixText)
else{const mask=parseIPv4(prefixText);prefix=mask?maskPrefix(mask):-1;if(prefix<0)return bad("The mask after the slash is not valid")}
if(prefix>32)return bad("Prefix must be 0 to 32")
const number=((v4[0]<<24)|(v4[1]<<16)|(v4[2]<<8)|v4[3])>>>0
const mask=prefix===0?0:(0xffffffff<<(32-prefix))>>>0
const network=(number&mask)>>>0
const canonical=[network>>>24,(network>>>16)&255,(network>>>8)&255,network&255].join(".")+"/"+prefix
return ok(canonical,network!==number?"Host bits cleared, saved as "+canonical:"")
}
const v6=address.indexOf("%")>=0?null:parseIPv6(address)
if(!v6)return bad(address.indexOf(":")>=0?ipv6Problem(address):ipv4Problem(address))
if(wantVersion===4)return bad("This field takes IPv4 ranges")
if(!/^\d+$/.test(prefixText))return bad("Prefix must be 0 to 128")
const prefix=Number(prefixText)
if(prefix>128)return bad("Prefix must be 0 to 128")
const network=v6.map((part,index)=>{const bits=Math.max(0,Math.min(16,prefix-16*index));return bits===0?0:part&((0xffff<<(16-bits))&0xffff)})
const canonical=formatIPv6(network)+"/"+prefix
return ok(canonical,network.some((part,index)=>part!==v6[index])?"Host bits cleared, saved as "+canonical:"")
}
function hostnameProblem(value){
if(!value)return "Enter a host name"
if(value.length>253)return "A host name is at most 253 characters"
if(!/^[a-z0-9_.-]+$/.test(value))return "A host name has only letters, digits, hyphens, underscores and dots"
if(value.split(".").some((label)=>label.length<1||label.length>63))return "Each part of a host name is 1 to 63 characters"
return ""
}
function normalizeHostname(value){
const ascii=toAscii(value)
if(ascii===null)return bad("Use the punycode form (xn--) for international names")
let name=ascii.toLowerCase()
if(name.endsWith("."))name=name.slice(0,-1)
const problem=hostnameProblem(name)
return problem?bad(problem):ok(name)
}
function toAscii(value){
if(/^[\x00-\x7f]*$/.test(value))return value
try{if(typeof URL==="function")return new URL("http://"+value).hostname}catch(_){}
return null
}
function normalizeDomain(value){
const ascii=toAscii(value)
if(ascii===null)return bad("Use the punycode form (xn--) for international names")
let name=ascii.toLowerCase()
if(name.endsWith("."))name=name.slice(0,-1)
const wildcard=name.startsWith("*.")
const rest=wildcard?name.slice(2):name
const problem=hostnameProblem(rest)
if(problem)return bad(problem.replace("host name","domain"))
if(rest.indexOf(".")<0)return bad("A domain has at least one dot, like example.com")
return ok(name)
}
function normalizeUrl(value){
if(value.length>2048)return bad("A URL is at most 2048 characters")
if(/\s/.test(value))return bad("A URL has no spaces")
const match=/^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^/?#]*)(.*)$/.exec(value)
if(!match)return bad("A URL starts with a scheme like https://")
const scheme=match[1].toLowerCase()
if(URL_SCHEMES.indexOf(scheme)<0)return bad("The scheme "+scheme+" is not allowed")
const authority=match[2],at=authority.lastIndexOf("@")
const user=at>=0?authority.slice(0,at+1):"",hostPort=at>=0?authority.slice(at+1):authority
let host=hostPort,port=""
if(hostPort.startsWith("[")){const end=hostPort.indexOf("]");if(end<0)return bad("The host of this URL is not valid");host=hostPort.slice(0,end+1);port=hostPort.slice(end+1)}
else{const colon=hostPort.lastIndexOf(":");if(colon>=0){host=hostPort.slice(0,colon);port=hostPort.slice(colon)}}
if(!host)return bad("A URL needs a host after ://")
return ok(scheme+"://"+user+hostPort.toLowerCase()+match[3])
}
function normalizeEmail(value){
if(value.length>254)return bad("An email address is at most 254 characters")
const at=value.lastIndexOf("@")
if(at<1||at===value.length-1)return bad("An email address looks like name@example.com")
const local=value.slice(0,at),ascii=toAscii(value.slice(at+1)),domain=ascii===null?"":ascii.toLowerCase().replace(/\.$/,"")
if(/[\s@]/.test(local))return bad("An email address has no spaces and one @")
if(hostnameProblem(domain)||domain.indexOf(".")<0)return bad("The domain after @ is not valid")
return ok(local+"@"+domain)
}
function normalizePhone(value){
const collapsed=value.replace(/\s+/g," ")
if(!/^[0-9+().x \-]+$/.test(collapsed))return bad("A phone number has only digits, spaces and + ( ) - . x")
if(collapsed.length<3||collapsed.length>40)return bad("A phone number is 3 to 40 characters")
if((collapsed.match(/\d/g)||[]).length<3)return bad("A phone number has at least 3 digits")
return ok(collapsed)
}
function normalizeMac(value){
const lower=value.toLowerCase()
if(/^[0-9a-f]{2}([:-])[0-9a-f]{2}(\1[0-9a-f]{2}){4}$/.test(lower))return ok(lower.replace(/-/g,":"))
if(/^[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}$/.test(lower)){const hex=lower.replace(/\./g,"");return ok(hex.match(/../g).join(":"))}
return bad("A MAC address looks like aa:bb:cc:dd:ee:ff")
}
function normalizeDate(value){
const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
if(!match)return bad("Use the date format YYYY-MM-DD")
const year=Number(match[1]),month=Number(match[2]),day=Number(match[3])
const date=new Date(Date.UTC(2000,month-1,day))
date.setUTCFullYear(year)
if(year<1||month<1||month>12||date.getUTCMonth()!==month-1||date.getUTCDate()!==day)return bad("This date does not exist")
return ok(value)
}
function normalizeNumber(raw,field){
const value=typeof raw==="number"?raw:text(raw).trim()
if(typeof raw==="boolean"||(typeof value==="number"?!Number.isInteger(value):!/^-?\d+$/.test(value)))return bad("Enter a whole number")
const number=typeof value==="number"?value:parseInt(value,10)
const min=field&&field.min!==undefined&&field.min!==null?Number(field.min):0
const max=field&&field.max!==undefined&&field.max!==null?Number(field.max):1000000000
if(number<min)return bad("The smallest value is "+min)
if(number>max)return bad("The largest value is "+max)
return ok(number)
}
function optionList(field){return field&&Array.isArray(field.options)?field.options.map(text):[]}
function matchOption(options,value){
const exact=options.find((option)=>option===value)
if(exact!==undefined)return exact
const lower=value.toLowerCase()
return options.find((option)=>option.toLowerCase()===lower)
}
function applyFormat(result,field){
if(!result.ok||!field)return result
const value=String(result.value),format=field.format
if(format==="asn"){if(!/^as\d{1,10}$/i.test(value))return bad("Use AS followed by digits, like AS13335");return ok(value.toUpperCase())}
if(format==="dns_record"){const match=/^([A-Za-z]+)\s+(\S.*)$/.exec(value);if(!match||DNS_TYPES.indexOf(match[1].toUpperCase())<0)return bad("A DNS record looks like TYPE value, TYPE one of "+DNS_TYPES.join(", "));return ok(match[1].toUpperCase()+" "+match[2])}
if(format==="sha256"){if(!/^(?:[0-9a-f]{2}:?){31}[0-9a-f]{2}$/i.test(value))return bad("Use 64 hex characters, colons allowed");return ok(value.toLowerCase())}
if(format==="hex"){if(!/^[0-9a-f]+$/i.test(value))return bad("Use hex characters only");return ok(value.toLowerCase())}
if(format==="domain")return normalizeDomain(value)
if(format==="report_link"&&!/^report:[^/\s]+\/finding:\S+$/.test(value))return bad("Use report:<report id>/finding:<finding id>")
if(format==="evidence_link"&&!/^evidence:\S+$/.test(value))return bad("Use evidence:<evidence id>")
if(field.pattern){let pattern=null;try{pattern=new RegExp(field.pattern)}catch(_){}if(pattern&&!pattern.test(value))return bad(field.pattern_message||"This value does not match the expected format")}
return result
}
function normalizeItem(kind,raw,field){
if(kind==="item"){
const value=text(raw).trim()
if(/[\r\n]/.test(value))return bad("One value per line")
const max=field&&field.max?Number(field.max):500
if(!value)return bad("Enter a value")
if(value.length>max)return bad("A value is at most "+max+" characters")
return applyFormat(ok(value),field)
}
const value=text(raw).trim()
if(!value)return bad("Enter a value")
if(kind==="ipv4")return normalizeIPv4(value)
if(kind==="ipv6")return normalizeIPv6(value)
if(kind==="ip")return normalizeIP(value)
if(kind==="cidr")return normalizeCidr(value,field)
if(kind==="hostname")return normalizeHostname(value)
if(kind==="domain")return normalizeDomain(value)
if(kind==="url")return normalizeUrl(value)
if(kind==="email")return normalizeEmail(value)
if(kind==="phone")return normalizePhone(value)
if(kind==="mac")return normalizeMac(value)
return bad("Unknown value type")
}
function normalizeElement(valueType,raw){
if(valueType==="secret"){const value=text(raw).replace(/^[\r\n]+|[\r\n]+$/g,"");if(!value.trim())return bad("Enter a value");if(value.length>65536)return bad("Use at most 65536 characters");return ok(value)}
if(valueType==="port"){const value=text(raw).trim(),match=/^(\d{1,5})(?:-(\d{1,5}))?$/.exec(value);if(!match)return bad("Use a port number from 1 to 65535");const low=Number(match[1]),high=match[2]===undefined?low:Number(match[2]);if(low<1||low>65535||high<1||high>65535||high<low)return bad("Use a port number from 1 to 65535");return ok(match[2]===undefined?String(low):low+"-"+high)}
if(valueType==="interface"){const value=text(raw).trim();return /^[A-Za-z0-9_.:-]{1,32}$/.test(value)?ok(value):bad("Use letters, digits and _ . : - only, up to 32 characters")}
if(valueType==="path"||valueType==="text")return normalizeItem("item",raw,{max:valueType==="path"?1000:2000})
if(["ipv4","ipv6","ip","cidr","hostname","domain","url","email"].indexOf(valueType)>=0)return normalizeItem(valueType,raw)
return bad("Unknown value type")
}
function normalize(type,raw,field){
if(isListType(type)||ITEM_ALIASES[type])return normalizeItem(itemType(type),raw,field)
if(type==="text"){
const value=text(raw).replace(/\r\n|\r|\n/g," ").trim()
const max=field&&field.max?Number(field.max):300
if(!value)return bad("Enter a value")
if(value.length>max)return bad("At most "+max+" characters")
return applyFormat(ok(value),field)
}
if(type==="textarea"){
const value=text(raw).replace(/\r\n|\r/g,"\n").replace(/\s+$/,"")
const max=field&&field.max?Number(field.max):20000
if(!value.trim())return bad("Enter a value")
if(value.length>max)return bad("At most "+max+" characters")
return ok(value)
}
if(type==="number")return normalizeNumber(raw,field)
if(type==="date")return normalizeDate(text(raw).trim())
if(type==="url"||type==="email")return normalizeItem(type,raw,field)
if(type==="select"){
const value=text(raw).trim()
if(!value)return bad("Choose a value")
const options=optionList(field)
if(!options.length)return ok(value)
const option=matchOption(options,value)
return option===undefined?bad("Choose one of the listed options"):ok(option)
}
if(type==="multi_select"&&!Array.isArray(raw))return normalize("select",raw,field)
if(type==="multi_select"){
const values=Array.isArray(raw)?raw.map((item)=>text(item).trim()):text(raw).split(",").map((item)=>item.trim())
const options=optionList(field),out=[]
for(const value of values.filter(Boolean)){
const option=options.length?matchOption(options,value):value
if(option===undefined)return bad("\""+value+"\" is not one of the listed options")
if(out.indexOf(option)<0)out.push(option)
}
return ok(out)
}
if(type==="record_ref"){
const value=text(raw).trim()
if(!/^r_[0-9a-f]{12}$/.test(value))return bad("Not a record id")
const known=field&&field.record_ids
if(known&&(known instanceof Set?!known.has(value):known.indexOf(value)<0))return bad("This record does not exist")
return ok(value)
}
if(type==="record_ref_list"&&!Array.isArray(raw))return normalize("record_ref",raw,field)
if(type==="record_ref_list"){
const values=(Array.isArray(raw)?raw:[raw]).map((item)=>text(item).trim()).filter(Boolean)
const out=[]
for(const value of values){const single=normalize("record_ref",value,field);if(!single.ok)return single;if(out.indexOf(value)<0)out.push(value)}
return ok(out)
}
return bad("Unknown field type "+type)
}
function dedupeKey(type,value){
const kind=itemType(type),raw=text(value).trim()
if(kind==="phone")return raw.replace(/\D/g,"")
if(kind==="item"||type==="text")return raw.toLowerCase()
if(kind==="hostname"||kind==="domain"||kind==="email")return raw.toLowerCase().replace(/\.$/,"")
if(kind==="ipv4"||kind==="ipv6"||kind==="ip"||kind==="cidr"||kind==="mac"||kind==="url"){const result=normalizeItem(kind,raw);return result.ok?String(result.value):raw.toLowerCase()}
return raw
}
function csvFirstColumn(line){
if(line.startsWith("\"")){let out="",index=1;while(index<line.length){const char=line[index];if(char==="\""){if(line[index+1]==="\""){out+="\"";index+=2;continue}break}out+=char;index++}return out}
const comma=line.indexOf(",")
return comma<0?line:line.slice(0,comma)
}
function splitBulk(type,value,options){
const source=text(value)
if(options&&options.csv)return source.split(/\r\n|\r|\n/).map((line)=>csvFirstColumn(line).trim()).filter(Boolean)
const kind=itemType(type)
const pattern=kind==="item"?/\r\n|\r|\n/:kind==="phone"?/[\r\n,;]+/:/[\s,;]+/
return source.split(pattern).map((item)=>item.trim()).filter(Boolean)
}
function maxItems(type,field){
if(field&&field.max_items)return Number(field.max_items)
if(type==="list"||type==="multi_select"||type==="record_ref_list")return 2000
return 10000
}
function existingKeys(type,existing){
const keys=new Set()
;(existing||[]).forEach((entry)=>{const value=entry&&typeof entry==="object"?entry.value:entry;if(value!==undefined&&value!==null&&value!=="")keys.add(dedupeKey(type,value))})
return keys
}
function newState(type,existing,field){return {type,field,keys:existingKeys(type,existing),fieldKeys:existingKeys(type,existing),limit:maxItems(type,field)-(existing||[]).length,valid:[],invalid:[],duplicates:[]}}
function parseItem(state,item,line,options){
let raw=item
if(options&&options.lowercase)raw=raw.toLowerCase()
const result=normalize(state.type,raw,state.field)
if(!result.ok){state.invalid.push({line,input:item,error:result.error});return}
const key=dedupeKey(state.type,result.value)
if(state.keys.has(key)){state.duplicates.push({line,input:item,value:result.value,reason:state.fieldKeys.has(key)?"field":"input"});return}
if(state.valid.length>=state.limit){state.invalid.push({line,input:item,error:"The field holds at most "+formatCount(maxItems(state.type,state.field))+" values"});return}
state.keys.add(key)
state.valid.push({line,input:item,value:result.value,warning:result.warning})
}
function bulkItems(type,value,options,field){
let items=splitBulk(type,value,options)
if(options&&options.csv&&items.length&&!normalize(type,items[0],field).ok)items=items.slice(1)
return items
}
function finish(state,total){return {valid:state.valid,invalid:state.invalid,duplicates:state.duplicates,total}}
function parseBulk(type,value,existing,field,options){
const state=newState(type,existing,field),items=bulkItems(type,value,options,field)
items.forEach((item,index)=>parseItem(state,item,index+1,options))
return finish(state,items.length)
}
function parseBulkAsync(type,value,existing,field,options,onProgress){
const items=bulkItems(type,value,options,field)
const state=newState(type,existing,field)
if(items.length<=2000){items.forEach((item,index)=>parseItem(state,item,index+1,options));return Promise.resolve(finish(state,items.length))}
return new Promise((resolve)=>{
let index=0
const step=()=>{
const end=Math.min(items.length,index+500)
for(;index<end;index++)parseItem(state,items[index],index+1,options)
if(typeof onProgress==="function")onProgress(index,items.length)
if(index<items.length)setTimeout(step,0)
else resolve(finish(state,items.length))
}
step()
})
}
function randomHex(length){
const bytes=new Uint8Array(Math.ceil(length/2))
if(typeof crypto!=="undefined"&&crypto.getRandomValues)crypto.getRandomValues(bytes)
else for(let index=0;index<bytes.length;index++)bytes[index]=Math.floor(Math.random()*256)
return Array.from(bytes,(byte)=>byte.toString(16).padStart(2,"0")).join("").slice(0,length)
}
function newId(prefix){return prefix+"_"+randomHex(12)}
function nowIso(){return new Date().toISOString().replace(/\.\d{3}Z$/,"+00:00")}
function newEntry(value,source,extra){const at=nowIso(),from=source||"manual";return Object.assign({id:newId("v"),value,source:from,added_at:at,last_seen_at:at,seen_by:[from],import_id:"",note:""},extra||{})}
function touchEntry(entry,value,source){const from=source||"manual",seen=(entry.seen_by||[entry.source||from]).slice();if(seen.indexOf(from)<0)seen.push(from);seen.sort();return Object.assign({},entry,{value,source:from,seen_by:seen,last_seen_at:nowIso()})}
function sourceInfo(entry){
const source=entry&&entry.source?String(entry.source):"manual"
const seen=entry&&Array.isArray(entry.seen_by)?entry.seen_by:[source]
if(seen.length>1)return {key:"mixed",cls:"pf-src-mixed",label:seen.length+" sources"}
const label=SOURCE_LABELS[source]||source
if(source==="manual")return {key:source,cls:"pf-src-manual",label}
if(TOOL_SOURCES.indexOf(source)>=0)return {key:source,cls:"pf-src-tool",label}
if(source==="osint"||source==="ai")return {key:source,cls:"pf-src-osint",label}
if(source==="chain")return {key:source,cls:"pf-src-run",label:"Command"}
return {key:source,cls:"pf-src-import",label}
}
function sourceBadgeHtml(entry,options){
const info=sourceInfo(entry)
if(options&&options.dotOnly)return '<span class="pf-src-dot '+info.cls+'" aria-hidden="true"></span>'
return '<button type="button" class="pf-src '+info.cls+'" data-src aria-label="Source: '+escape(info.label)+'"><span class="pf-src-dot"></span><span class="pf-src-text">'+escape(info.label)+'</span></button>'
}
function isImported(entry){return !!entry&&!!entry.source&&entry.source!=="manual"&&!(entry.seen_by||[]).includes("manual")}
function chipTag(type,value){
const kind=itemType(type),raw=text(value)
if(kind==="cidr"){const prefix=Number(raw.split("/")[1]);if(raw.indexOf(":")>=0)return "/"+prefix;const hosts=prefix>=31?Math.pow(2,32-prefix):Math.pow(2,32-prefix)-2;return "/"+prefix+" . "+formatCount(hosts)+" hosts"}
if(kind==="ip"||kind==="ipv4"||kind==="ipv6")return raw.indexOf(":")>=0?"v6":"v4"
return ""
}
function formatDate(iso){const value=text(iso);if(!value)return "";return value.replace("T"," ").replace(/(:\d{2})(\.\d+)?(\+00:00|Z)$/,"$1").slice(0,16)}
let popover=null
function closePopover(){
if(!popover)return
const current=popover
popover=null
current.root.remove()
window.removeEventListener("keydown",current.onKey,true)
document.removeEventListener("mousedown",current.onDown,true)
if(typeof current.onClose==="function")current.onClose()
if(current.anchor&&document.contains(current.anchor)&&current.returnFocus!==false)try{current.anchor.focus()}catch(_){}
}
function placePopover(root,anchor){
const rect=anchor.getBoundingClientRect(),height=root.offsetHeight,width=root.offsetWidth
let top=rect.bottom+6
if(top+height>window.innerHeight-8&&rect.top-height-6>8)top=rect.top-height-6
root.style.top=Math.round(Math.max(8,Math.min(top,window.innerHeight-height-8)))+"px"
root.style.left=Math.round(Math.max(8,Math.min(rect.left,window.innerWidth-width-8)))+"px"
}
function openPopover(anchor,content,options){
closePopover()
const settings=options||{}
const root=document.createElement("div")
root.className="pf-popover glass-panel"+(settings.className?" "+settings.className:"")
root.setAttribute("role",settings.role||"dialog")
if(settings.label)root.setAttribute("aria-label",settings.label)
if(typeof content==="string")root.innerHTML=content
else root.appendChild(content)
document.body.appendChild(root)
placePopover(root,anchor)
const onKey=(event)=>{if(event.key==="Escape"){event.preventDefault();event.stopImmediatePropagation();closePopover()}}
const onDown=(event)=>{if(!root.contains(event.target)&&!anchor.contains(event.target))closePopover()}
popover={root,anchor,onKey,onDown,onClose:settings.onClose,returnFocus:settings.returnFocus}
window.addEventListener("keydown",onKey,true)
setTimeout(()=>{if(popover&&popover.root===root)document.addEventListener("mousedown",onDown,true)},0)
const first=root.querySelector(settings.initialFocus||"input,button")
if(first&&settings.focus!==false)try{first.focus()}catch(_){}
return {root,close:closePopover,place:()=>placePopover(root,anchor)}
}
function copyValue(value){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text(value)).then(()=>notify("Copied")).catch(()=>notify("Could not copy","error"))
notify("Could not copy","error")
return Promise.resolve()
}
function notify(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function sourcePopover(anchor,entry,options){
const settings=options||{},info=sourceInfo(entry)
const seen=(entry.seen_by||[entry.source||"manual"]).map((source)=>SOURCE_LABELS[source]||source).join(", ")
const rows=[["Source",info.label],["Seen by",seen],["Added",formatDate(entry.added_at)],["Last seen",formatDate(entry.last_seen_at)],["Import",entry.import_id||""],["Note",entry.note||""]].concat(settings.rows||[]).filter((row)=>row[1])
const value=entry.masked?"Hidden value":text(entry.value)
const html='<div class="pf-src-pop-head">'+sourceBadgeHtml(entry,{dotOnly:true})+'<span class="pf-src-pop-value">'+escape(value)+'</span></div>'+(entry.unchecked?'<p class="pf-src-pop-warn"><i class="icon icon-warning"></i><span>Kept as it was before 3.0.0, not validated</span></p>':"")+'<dl class="pf-src-pop-rows">'+rows.map((row)=>'<dt>'+escape(row[0])+'</dt><dd>'+escape(row[1])+'</dd>').join("")+'</dl><div class="pf-src-pop-actions">'+(entry.masked?"":'<button type="button" class="pf-button" data-act="copy"><i class="icon icon-copy"></i><span>Copy</span></button>')+(settings.onEdit?'<button type="button" class="pf-button" data-act="edit"><i class="icon icon-edit"></i><span>Edit</span></button>':"")+(settings.onRevert?'<button type="button" class="pf-button" data-act="revert"><i class="icon icon-history"></i><span>'+escape(settings.revertLabel||"Revert")+'</span></button>':"")+(settings.onRemove?'<button type="button" class="pf-button pf-button-danger" data-act="remove"><i class="icon icon-trash"></i><span>Remove</span></button>':"")+'</div>'
const pop=openPopover(anchor,html,{className:"pf-src-popover",label:"Source of this value"})
pop.root.addEventListener("click",(event)=>{
const button=event.target.closest("[data-act]")
if(!button)return
const act=button.dataset.act
if(act==="copy"){copyValue(entry.value);return}
closePopover()
if(act==="edit")settings.onEdit()
if(act==="revert")settings.onRevert()
if(act==="remove")settings.onRemove()
})
return pop
}
function elementChipsHtml(names){return (names||[]).map((name)=>'<span class="pf-elchip">{'+escape(name)+'}</span>').join("")}
function mountBulkField(host,spec,entries,onChange){
const settings=Object.assign({source:"manual"},spec||{})
const type=settings.type||"list"
const inputId="pfBulk"+randomHex(8)
let list=(entries||[]).slice(),editing=null
const root=document.createElement("div")
root.className="pf-field pf-multi is-wide"
root.dataset.field=settings.path||settings.id||""
root.dataset.kind="multi"
root.innerHTML='<div class="pf-field-head"><label class="pf-field-label" for="'+inputId+'">'+escape(settings.label||"Values")+'</label>'+elementChipsHtml(settings.elements)+'<span class="pf-multi-count"></span></div><div class="pf-multi-entry"><input type="text" class="pf-input pf-multi-input" id="'+inputId+'" autocomplete="off" spellcheck="false" placeholder="'+escape(settings.placeholder||"Type a value and press Enter, or drop a text file")+'"><button type="button" class="pf-button pf-multi-add">Add</button><button type="button" class="pf-button pf-multi-text"><i class="icon icon-paste"></i><span>Add text</span></button><button type="button" class="pf-button pf-multi-file"><i class="icon icon-flow-file-in"></i><span>Import file</span></button><button type="button" class="pf-link pf-multi-view">View all</button><input type="file" class="pf-hidden-file" accept=".txt,.lst,.list,.csv" tabindex="-1" aria-hidden="true"></div><ul class="pf-vchips" role="list"></ul><div class="pf-list-drop">Drop a text file here, or use Add text or Import file</div><p class="pf-field-message" role="alert"></p>'
host.replaceChildren(root)
const input=root.querySelector(".pf-multi-input"),chips=root.querySelector(".pf-vchips"),message=root.querySelector(".pf-field-message"),fileInput=root.querySelector(".pf-hidden-file")
function setMessage(value,kind){message.textContent=value||"";root.classList.toggle("is-invalid",kind==="error"&&!!value);root.classList.toggle("has-warning",kind==="warning"&&!!value)}
function commit(next,meta){list=next;render();if(typeof onChange==="function")onChange(list.slice(),meta||{})}
function keyIndex(){const map=new Map();list.forEach((entry,index)=>map.set(dedupeKey(type,entry.value),index));return map}
function flash(index){const chip=chips.querySelector('[data-index="'+index+'"]');if(!chip)return;chip.classList.add("is-found");setTimeout(()=>chip.classList.remove("is-found"),1600)}
function render(){
const disabled=!!settings.disabled
root.classList.toggle("is-filled",list.length>0)
root.classList.toggle("is-disabled",disabled)
root.querySelector(".pf-multi-count").textContent=list.length?plural(list.length,"value"):""
root.querySelector(".pf-multi-entry").classList.toggle("is-hidden",disabled)
root.querySelector(".pf-multi-view").classList.toggle("is-hidden",list.length===0)
root.querySelector(".pf-list-drop").classList.toggle("is-hidden",list.length>0||disabled)
const shown=list.slice(0,CHIP_LIMIT)
chips.innerHTML=shown.map((entry,index)=>{const tag=chipTag(type,entry.value);return '<li class="pf-vchip'+(isImported(entry)?" is-imported":"")+'" data-index="'+index+'" tabindex="-1">'+sourceBadgeHtml(entry,{dotOnly:true})+'<span class="pf-vchip-text">'+escape(entry.masked?"Hidden value":entry.value)+'</span>'+(tag?'<span class="pf-vchip-tag">'+escape(tag)+'</span>':"")+(disabled?"":'<button type="button" class="pf-vchip-remove" tabindex="-1" aria-label="Remove '+escape(entry.value)+'"><i class="icon icon-close"></i></button>')+'</li>'}).join("")+(list.length>CHIP_LIMIT?'<li class="pf-vchip-more-item"><button type="button" class="pf-vchip-more">+'+formatCount(list.length-CHIP_LIMIT)+' more</button></li>':"")
chips.classList.toggle("is-hidden",list.length===0)
}
function addValues(rawValues,source){
const state=newState(type,list,settings.field||settings)
rawValues.forEach((item,index)=>parseItem(state,item,index+1))
const added=state.valid.map((item)=>newEntry(item.value,source||settings.source))
if(added.length)commit(list.concat(added),{added})
return state
}
function addFromInput(){
const raw=input.value
if(!raw.trim())return
const parts=splitBulk(type,raw)
if(parts.length>5){openBulk({text:raw});return}
if(parts.length===1){
const result=normalize(type,parts[0],settings.field||settings)
if(!result.ok){setMessage(result.error,"error");return}
const existing=keyIndex().get(dedupeKey(type,result.value))
if(existing!==undefined){flash(existing);setMessage("Already in the list","warning");return}
input.value=""
commit(list.concat([newEntry(result.value,settings.source)]),{added:[result.value]})
setMessage(result.warning,"warning")
return
}
const state=addValues(parts)
input.value=state.invalid.map((item)=>item.input).join(", ")
const problems=[]
if(state.invalid.length)problems.push(state.invalid[0].error)
if(state.duplicates.length)problems.push(plural(state.duplicates.length,"duplicate")+" skipped")
setMessage(problems.join(". "),state.invalid.length?"error":problems.length?"warning":"")
if(state.valid.length)notify(plural(state.valid.length,"value")+" added")
}
function openBulk(options){
if(typeof profilesBulkOpen!=="function"){notify("Bulk add is not available here","error");return}
profilesBulkOpen(Object.assign({},settings,{type}),list,Object.assign({},options||{},{onAdd:(values,source)=>{const from=source||settings.source||"manual",importId=newId("i"),added=values.map((value)=>newEntry(value,from,{import_id:importId}));commit(list.concat(added),{added,bulk:{id:importId,source:from,count:added.length,label:"Bulk add to "+(settings.label||"list")}});input.value="";setMessage("")}}))
}
function openList(){
if(typeof profilesListCardOpen!=="function")return
profilesListCardOpen(Object.assign({},settings,{type}),list,{readOnly:!!settings.disabled,onChange:(next)=>commit(next,{removed:true})})
}
function removeAt(index){const removed=list[index];commit(list.filter((_,position)=>position!==index),{removed:[removed]});const next=chips.querySelector('[data-index="'+Math.min(index,list.length-1)+'"]');(next||input).focus()}
function editAt(index){
const chip=chips.querySelector('[data-index="'+index+'"]')
if(!chip||settings.disabled)return
editing=index
const entry=list[index]
chip.classList.add("is-editing")
chip.innerHTML='<input type="text" class="pf-vchip-edit" aria-label="Edit value" spellcheck="false">'
const box=chip.querySelector("input")
box.value=text(entry.value)
box.focus()
box.select()
const done=(save)=>{
if(editing!==index)return
editing=null
if(!save){render();chips.querySelector('[data-index="'+index+'"]').focus();return}
const result=normalize(type,box.value,settings.field||settings)
if(!result.ok){editing=index;setMessage(result.error,"error");box.focus();return}
const duplicate=keyIndex().get(dedupeKey(type,result.value))
if(duplicate!==undefined&&duplicate!==index){editing=index;setMessage("Already in the list","warning");return}
setMessage(result.warning,"warning")
if(result.value===entry.value){render();return}
const next=list.slice()
next[index]=touchEntry(entry,result.value,"manual")
commit(next,{edited:[next[index]]})
}
box.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();event.stopPropagation();done(true)}else if(event.key==="Escape"){event.preventDefault();event.stopPropagation();done(false)}})
box.addEventListener("blur",()=>done(true))
}
function chipPopover(chip){
const index=Number(chip.dataset.index),entry=list[index]
if(!entry)return
sourcePopover(chip,entry,{onRemove:settings.disabled?null:()=>removeAt(index),onEdit:settings.disabled||entry.masked?null:()=>editAt(index)})
}
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"){event.preventDefault();addFromInput();return}
if(event.key==="Backspace"&&!input.value){const last=chips.querySelectorAll(".pf-vchip");if(last.length){event.preventDefault();last[last.length-1].focus()}}
})
input.addEventListener("input",()=>{if(root.classList.contains("is-invalid"))setMessage("")})
input.addEventListener("paste",(event)=>{
const pasted=event.clipboardData?event.clipboardData.getData("text"):""
if(!pasted||splitBulk(type,pasted).length<2)return
event.preventDefault()
input.value=(input.value?input.value+"\n":"")+pasted
addFromInput()
})
root.querySelector(".pf-multi-add").addEventListener("click",addFromInput)
root.querySelector(".pf-multi-text").addEventListener("click",()=>openBulk({text:input.value}))
root.querySelector(".pf-multi-file").addEventListener("click",()=>fileInput.click())
root.querySelector(".pf-multi-view").addEventListener("click",openList)
fileInput.addEventListener("change",()=>{const file=fileInput.files&&fileInput.files[0];fileInput.value="";if(file)openBulk({file})})
chips.addEventListener("click",(event)=>{
if(event.target.closest(".pf-vchip-more")){openList();return}
const chip=event.target.closest(".pf-vchip")
if(!chip||chip.classList.contains("is-editing"))return
if(event.target.closest(".pf-vchip-remove")){removeAt(Number(chip.dataset.index));return}
chipPopover(chip)
})
chips.addEventListener("dblclick",(event)=>{const chip=event.target.closest(".pf-vchip");if(chip&&!chip.classList.contains("is-editing"))editAt(Number(chip.dataset.index))})
chips.addEventListener("keydown",(event)=>{
const chip=event.target.closest(".pf-vchip")
if(!chip||chip.classList.contains("is-editing"))return
const index=Number(chip.dataset.index),all=chips.querySelectorAll(".pf-vchip")
if(event.key==="Delete"||event.key==="Backspace"){event.preventDefault();if(!settings.disabled)removeAt(index)}
else if(event.key==="ArrowLeft"&&index>0){event.preventDefault();all[index-1].focus()}
else if(event.key==="ArrowRight"){event.preventDefault();(all[index+1]||input).focus()}
else if(event.key==="F2"){event.preventDefault();editAt(index)}
else if(event.key==="Enter"){event.preventDefault();chipPopover(chip)}
})
const hasFiles=(event)=>typeof loyaDropHasFiles==="function"?loyaDropHasFiles(event):!!(event.dataTransfer&&Array.prototype.indexOf.call(event.dataTransfer.types||[],"Files")>=0)
root.addEventListener("dragover",(event)=>{if(settings.disabled||!hasFiles(event))return;event.preventDefault();root.classList.add("is-drop")})
root.addEventListener("dragleave",(event)=>{if(!root.contains(event.relatedTarget))root.classList.remove("is-drop")})
root.addEventListener("drop",(event)=>{if(settings.disabled||!hasFiles(event))return;event.preventDefault();root.classList.remove("is-drop");const files=typeof loyaDroppedFiles==="function"?loyaDroppedFiles(event):Promise.resolve(Array.from(event.dataTransfer.files||[]));files.then((list)=>{if(list&&list[0])openBulk({file:list[0]})}).catch(()=>{})})
render()
return {element:root,update:(next)=>{list=(next||[]).slice();render()},entries:()=>list.slice(),focus:()=>input.focus(),setMessage,setDisabled:(flag)=>{settings.disabled=!!flag;render()},flash:(value)=>{const index=keyIndex().get(dedupeKey(type,value));if(index!==undefined)flash(index)}}
}
return {normalize,normalizeElement,dedupeKey,splitBulk,parseBulk,parseBulkAsync,isListType,itemType,newId,newEntry,touchEntry,nowIso,sourceInfo,sourceBadgeHtml,isImported,chipTag,formatCount,formatDate,plural,escape,maxItems,mountBulkField,sourcePopover,openPopover,closePopover,copyValue,elementChipsHtml,FIELD_TYPES,LIST_TYPES,URL_SCHEMES,CHIP_LIMIT}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaProfileValues
