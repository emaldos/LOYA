const LoyaElementsCore=(()=>{
const MASK="••••••"
const CHOICES_MAX=500
const CHOICE_LENGTH_MAX=1000
const VALUE_TYPES=[{id:"text",label:"Text",rule:"Any single line, up to 2000 characters"},{id:"ipv4",label:"IPv4",rule:"Must be a valid IPv4 address"},{id:"ipv6",label:"IPv6",rule:"Must be a valid IPv6 address"},{id:"ip",label:"IP address",rule:"Must be a valid IPv4 or IPv6 address"},{id:"cidr",label:"CIDR",rule:"Must be a network in CIDR form, such as 10.0.0.0/24"},{id:"hostname",label:"Hostname",rule:"Letters, digits, hyphens and underscores in dot separated labels, up to 253 characters"},{id:"domain",label:"Domain",rule:"A domain name with at least one dot, such as acme.example"},{id:"url",label:"URL",rule:"Must start with a scheme and a host, such as https://acme.example"},{id:"email",label:"Email",rule:"Must be an address like name@acme.example"},{id:"port",label:"Port",rule:"A port number from 1 to 65535"},{id:"interface",label:"Interface",rule:"An interface name such as eth0 or tun0"},{id:"path",label:"File path",rule:"A single line path, up to 1000 characters"},{id:"secret",label:"Secret",rule:"Any value up to 65536 characters, masked everywhere"}]
const ORIGINS=[{id:"builtin",label:"Built-in"},{id:"mine",label:"Mine"},{id:"found",label:"Found"}]
const SEPARATORS=[{id:"comma",label:"Comma",value:","},{id:"space",label:"Space",value:" "},{id:"newline",label:"New line",value:"\n"},{id:"custom",label:"Custom text",value:null}]
const PORT_STATUSES=[{id:"open",label:"Open"},{id:"filtered",label:"Filtered"},{id:"closed",label:"Closed"},{id:"unknown",label:"Unknown"},{id:"open|filtered",label:"Open or filtered"},{id:"closed|filtered",label:"Closed or filtered"}]
const LIST_FIELD_TYPES={ipv4:"ipv4_list",ipv6:"ipv6_list",ip:"ip_list",cidr:"cidr_list",hostname:"hostname_list",domain:"domain_list",url:"url_list",email:"email_list"}
const LOOT_LABELS={username:"Usernames",password:"Passwords",hash:"Hashes",nt_hash:"NT hashes",token:"Tokens"}
const URL_SCHEMES=["http","https","ftp","ftps","ws","wss","ssh","smb","ldap","ldaps","rdp"]
const SAMPLES={text:["sample"],ipv4:["10.0.0.5","10.0.0.6","10.0.0.7"],ipv6:["fe80::1","fe80::2"],ip:["10.0.0.5","fe80::1"],cidr:["10.0.0.0/24","10.0.1.0/24"],hostname:["web01","dc01"],domain:["acme.example","corp.example"],url:["https://acme.example/","https://portal.acme.example/"],email:["it@acme.example","hr@acme.example"],port:["443","80","8080"],interface:["eth0","tun0"],path:["/usr/share/wordlists/rockyou.txt","/usr/share/seclists/common.txt"],secret:["secret-one","secret-two"]}
const TEMPLATES={text:"echo {X}",ipv4:"nmap -sV {X}",ipv6:"nmap -6 -sV {X}",ip:"nmap -sV {X}",cidr:"nmap -sn {X}",hostname:"nmap -sV {X}",domain:"dig any {X}",url:"curl -sk {X}",email:"swaks --to {X}",port:"nc -nv 10.0.0.5 {X}",interface:"tcpdump -i {X}",path:"gobuster dir -u https://acme.example -w {X}",secret:"login --password {X}"}
const IPV4_PATTERN=/^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/
function escapeHtml(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function stripBraces(name){
let text=String(name||"").trim()
if(text.length>=2&&text.startsWith("{")&&text.endsWith("}"))text=text.slice(1,-1).trim()
return text
}
function sameName(first,second){return String(first||"").toLowerCase()===String(second||"").toLowerCase()}
function valueTypeInfo(id){return VALUE_TYPES.find((type)=>type.id===id)||VALUE_TYPES[0]}
function typeLabel(row){
const type=(row&&row.value_type)||"text"
if(type==="path"&&/list$/.test(String((row&&row.builtin_id)||"")))return "Word list"
return valueTypeInfo(type).label
}
function isSecret(row){return !!row&&(row.secret===true||row.value_type==="secret")}
function isIpv6(text){
if(!/^[0-9a-f:.]+$/i.test(text)||text.indexOf(":")<0||text.split("::").length>2)return false
let body=text
const lastColon=body.lastIndexOf(":")
const tail=body.slice(lastColon+1)
if(tail.indexOf(".")>=0){
if(!IPV4_PATTERN.test(tail))return false
body=body.slice(0,lastColon+1)+"0:0"
}
const halves=body.split("::")
const groupsOf=(part)=>part?part.split(":"):[]
const groups=groupsOf(halves[0]).concat(halves.length>1?groupsOf(halves[1]):[])
if(!groups.every((group)=>/^[0-9a-f]{1,4}$/i.test(group)))return false
return halves.length>1?groups.length<8:groups.length===8
}
function isHostname(text){
const name=text.endsWith(".")?text.slice(0,-1):text
if(!name||name.length>253)return false
return name.split(".").every((label)=>/^[a-z0-9_-]{1,63}$/i.test(label))
}
function isPort(text,allowRange){
const match=/^(\d{1,5})(?:-(\d{1,5}))?$/.exec(text)
if(!match||(match[2]!==undefined&&!allowRange))return false
const first=parseInt(match[1],10)
const last=match[2]===undefined?first:parseInt(match[2],10)
return first>=1&&first<=65535&&last>=1&&last<=65535&&first<=last
}
function validateValue(valueType,raw,allowRange){
const text=String(raw===undefined||raw===null?"":raw)
const value=valueType==="secret"?text:text.trim()
const result=(error)=>({value,error:error||""})
if(!value.trim())return result("Enter a value")
if(valueType==="secret")return result(value.length>65536?"Use at most 65536 characters":"")
if(/[\r\n]/.test(value))return result("Use a single line")
if(valueType==="ipv4")return result(IPV4_PATTERN.test(value)?"":"Not a valid IPv4 address")
if(valueType==="ipv6")return result(isIpv6(value)?"":"Not a valid IPv6 address")
if(valueType==="ip")return result(IPV4_PATTERN.test(value)||isIpv6(value)?"":"Not a valid IPv4 or IPv6 address")
if(valueType==="cidr"){
const parts=value.split("/")
if(parts.length!==2||!/^\d{1,3}$/.test(parts[1]))return result("Use the form address/prefix, such as 10.0.0.0/24")
const prefix=parseInt(parts[1],10)
if(IPV4_PATTERN.test(parts[0]))return result(prefix<=32?"":"An IPv4 prefix is 0 to 32")
if(isIpv6(parts[0]))return result(prefix<=128?"":"An IPv6 prefix is 0 to 128")
return result("Not a valid network address")
}
if(valueType==="hostname")return result(isHostname(value)?"":"Not a valid hostname")
if(valueType==="domain"){
const name=value.startsWith("*.")?value.slice(2):value
return result(isHostname(name)&&name.replace(/\.$/,"").indexOf(".")>0?"":"Not a valid domain, it needs at least one dot")
}
if(valueType==="url"){
const match=/^([a-z][a-z0-9+.-]*):\/\/([^\s/?#]+)/i.exec(value)
if(value.length>2048)return result("Use at most 2048 characters")
return result(match&&URL_SCHEMES.includes(match[1].toLowerCase())?"":"Start with a scheme and a host, such as https://acme.example")
}
if(valueType==="email")return result(value.length<=254&&/^[^\s@]+@[^\s@]+$/.test(value)?"":"Not a valid email address")
if(valueType==="port")return result(isPort(value,allowRange)?"":allowRange?"Use a port from 1 to 65535 or a range like 8000-8100":"Use a port from 1 to 65535")
if(valueType==="interface")return result(/^[A-Za-z0-9_.:-]{1,32}$/.test(value)?"":"Use up to 32 letters, digits, dots, colons, hyphens or underscores")
if(valueType==="path")return result(value.length<=1000?"":"Use at most 1000 characters")
return result(value.length<=2000?"":"Use at most 2000 characters")
}
function isBuiltin(row){return !!(row&&row.builtin_id)}
function isConfigured(row){return !!row&&(!!(row.feeds&&row.feeds.length)||(row.choices_count|0)>0||!!row.multi||(row.value_type||"text")!=="text")}
function originOf(row){
if(isBuiltin(row))return "builtin"
return row&&(row.manual||isConfigured(row))?"mine":"found"
}
function originLabel(origin){const hit=ORIGINS.find((item)=>item.id===origin);return hit?hit.label:""}
function isModified(row){return isBuiltin(row)&&row.modified===true}
function isUnused(row){return !!row&&(row.links|0)===0&&!row.manual}
function emptyFilters(){return {search:"",origin:"",modified:false,manual:false,unused:false}}
function filtersActive(filters){return !!(String(filters.search||"").trim()||filters.origin||filters.modified||filters.manual||filters.unused)}
function filterRows(rows,filters){
const query=stripBraces(filters.search).toLowerCase()
return (rows||[]).filter((row)=>{
if(query&&!String(row.key||"").toLowerCase().includes(query))return false
if(filters.origin&&originOf(row)!==filters.origin)return false
if(filters.modified&&!isModified(row))return false
if(filters.manual&&!row.manual)return false
if(filters.unused&&!isUnused(row))return false
return true
})
}
function countLabel(shown,total,noun){
if(shown===total)return total+" "+noun+(total===1?"":"s")
return shown+" of "+total
}
function pageOf(list,matches,size){
const index=list.findIndex(matches)
return index<0?-1:Math.floor(index/Math.max(1,size))
}
function humanize(text){
const words=String(text||"").replace(/_/g," ").trim()
return words?words.charAt(0).toUpperCase()+words.slice(1):""
}
function findSection(catalog,sectionId){return ((catalog&&catalog.sections)||[]).find((section)=>section.id===sectionId)||null}
function findField(section,fieldId){return section?(section.fields||[]).find((field)=>field.id===fieldId)||null:null}
function feedParts(path,catalog){
const text=String(path||"")
if(text==="ports")return {group:"Ports and services",field:"Ports",filter:""}
if(text.indexOf("loot:")===0){const kind=text.slice(5);return {group:"Loot",field:LOOT_LABELS[kind]||humanize(kind),filter:""}}
const query=text.indexOf("?")
const base=query<0?text:text.slice(0,query)
const filter=query<0?"":text.slice(query+1)
const dot=base.indexOf(".")
const sectionId=dot<0?base:base.slice(0,dot)
const fieldId=dot<0?"":base.slice(dot+1)
const section=findSection(catalog,sectionId)
const field=findField(section,fieldId)
let filterText=""
if(filter){
const equals=filter.indexOf("=")
const filterField=findField(section,equals<0?filter:filter.slice(0,equals))
filterText=(filterField?filterField.label:humanize(equals<0?filter:filter.slice(0,equals)))+": "+(equals<0?"":filter.slice(equals+1))
}
return {group:section?section.label:humanize(sectionId),field:field?field.label:humanize(fieldId),filter:filterText}
}
function feedLabel(path,catalog){
const parts=feedParts(path,catalog)
return (parts.group&&parts.field?parts.group+", "+parts.field:parts.group||parts.field)+(parts.filter?" ("+parts.filter+")":"")
}
function normalizeFeedOptions(options,catalog){
const seen=new Set()
const list=[]
;(options||[]).forEach((option)=>{
const path=typeof option==="string"?option:option&&String(option.path||option.id||"")
if(!path||seen.has(path))return
seen.add(path)
const parts=feedParts(path,catalog)
const label=typeof option==="object"&&option.label?String(option.label):parts.field
const group=typeof option==="object"&&option.section_label?String(option.section_label):parts.group
list.push({path,label:label+(parts.filter?" ("+parts.filter+")":""),group})
})
return list
}
const FEED_FIELD_TYPES={ipv4:["ipv4_list","ip_list"],ipv6:["ipv6_list","ip_list"],ip:["ipv4_list","ipv6_list","ip_list"],cidr:["cidr_list"],hostname:["hostname_list","domain_list"],domain:["domain_list"],url:["url","url_list"],email:["email","email_list"],text:["text","list"],path:[],interface:[],port:[],secret:[]}
const FEED_TEXT_FORMATS=["","domain"]
function feedFits(path,valueType,catalog){
const text=String(path||""),type=String(valueType||"text")
if(text==="ports")return type==="port"
if(text.indexOf("loot:")===0)return type==="text"?text==="loot:username":type==="secret"&&["loot:password","loot:hash","loot:nt_hash","loot:token"].indexOf(text)>=0
const base=text.indexOf("?")<0?text:text.slice(0,text.indexOf("?"))
const dot=base.indexOf(".")
const field=findField(findSection(catalog,dot<0?base:base.slice(0,dot)),dot<0?"":base.slice(dot+1))
if(!field)return false
const format=String(field.format||"")
if(type==="domain"&&field.type==="text"&&format==="domain")return true
const wanted=FEED_FIELD_TYPES[type]||FEED_FIELD_TYPES.text
if(wanted.indexOf(field.type)<0)return false
return type!=="text"||FEED_TEXT_FORMATS.indexOf(format)>=0
}
function filterFeedOptions(options,valueType,catalog){if(!catalog||!(catalog.sections||[]).length)return (options||[]).slice();return (options||[]).filter((option)=>feedFits(option&&option.path,valueType,catalog))}
function groupFeedOptions(options){
const groups=[]
options.forEach((option)=>{
let group=groups.find((item)=>item.label===option.group)
if(!group){group={label:option.group,options:[]};groups.push(group)}
group.options.push(option)
})
return groups
}
function valuesFrom(row,catalog){
const feeds=(row&&row.feeds)||[]
const choices=(row&&row.choices_count)|0
if(feeds.length){
const more=feeds.length>1?" +"+(feeds.length-1):""
return {kind:"field",text:feedLabel(feeds[0],catalog)+more+(choices?", choices ("+choices+")":""),all:feeds.map((feed)=>feedLabel(feed,catalog))}
}
if(choices)return {kind:"choices",text:"Choices ("+choices+")",all:[]}
return {kind:"typed",text:"Typed at run",all:[]}
}
function separatorChoice(separator){
if(separator==="\\n")return "newline"
const hit=SEPARATORS.find((item)=>item.value===separator)
return hit?hit.id:"custom"
}
function separatorFrom(choice,custom){
const hit=SEPARATORS.find((item)=>item.id===choice)
return hit&&hit.value!==null?hit.value:String(custom||"")
}
function separatorError(separator){
if(!separator)return "Enter 1 to 8 characters to join the values with"
if(separator.length>8)return "Use at most 8 characters"
return ""
}
function newChoiceId(){
const bytes=[]
const source=typeof crypto!=="undefined"&&crypto.getRandomValues?crypto.getRandomValues(new Uint8Array(6)):null
for(let index=0;index<6;index++)bytes.push(source?source[index]:Math.floor(Math.random()*256))
return "c_"+bytes.map((byte)=>byte.toString(16).padStart(2,"0")).join("")
}
function choiceKey(value,valueType){return valueType==="secret"||valueType==="path"?String(value):String(value).trim().toLowerCase()}
function draftFromConfig(config){
const source=config||{}
return {
name:String(source.name||""),
value_type:String(source.value_type||"text"),
multi:!!source.multi,
multi_mode:source.multi_mode==="each"?"each":"join",
separator:source.separator===undefined||source.separator===null?" ":source.separator==="\\n"?"\n":String(source.separator),
choices:(source.choices||[]).map((choice)=>({id:String(choice.id||""),value:String(choice.value===undefined||choice.value===null?"":choice.value),label:String(choice.label||""),hidden:!!choice.hidden,builtin:!!choice.builtin})),
default_choice:String(source.default_choice||""),
feeds:(source.feeds||[]).map(String),
port_statuses:(source.port_statuses||[]).map(String),
hidden:!!source.hidden
}
}
function addChoices(choices,values,valueType){
const list=choices.slice()
const seen=new Set(list.map((choice)=>choiceKey(choice.value,valueType)))
const outcome={added:[],duplicates:[],invalid:[],over:[]}
;(values||[]).forEach((raw)=>{
const check=validateValue(valueType,raw,false)
const error=check.error||(check.value.length>CHOICE_LENGTH_MAX?"Use at most "+CHOICE_LENGTH_MAX+" characters":"")
if(error){outcome.invalid.push({value:String(raw),reason:error});return}
const key=choiceKey(check.value,valueType)
if(seen.has(key)){outcome.duplicates.push(check.value);return}
if(list.length>=CHOICES_MAX){outcome.over.push(check.value);return}
seen.add(key)
const choice={id:newChoiceId(),value:check.value,label:"",hidden:false,builtin:false}
list.push(choice)
outcome.added.push(choice)
})
outcome.choices=list
return outcome
}
function moveChoice(choices,index,delta){
const target=index+delta
if(index<0||index>=choices.length||target<0||target>=choices.length)return choices.slice()
const list=choices.slice()
const moved=list.splice(index,1)[0]
list.splice(target,0,moved)
return list
}
function removeChoice(choices,index){
if(!choices[index]||choices[index].builtin)return choices.slice()
return choices.filter((choice,position)=>position!==index)
}
function toggleChoiceHidden(choices,index){return choices.map((choice,position)=>position===index?Object.assign({},choice,{hidden:!choice.hidden}):choice)}
function sortChoices(choices){return choices.slice().sort((first,second)=>String(first.value).toLowerCase().localeCompare(String(second.value).toLowerCase()))}
function splitPasted(text){return String(text||"").split(/\r?\n/).map((line)=>line.trim()).filter(Boolean)}
function cleanDefault(draft){
const chosen=draft.choices.find((choice)=>choice.id&&choice.id===draft.default_choice)
if(!chosen||chosen.hidden)draft.default_choice=""
return draft
}
function choicesForSave(choices){
return choices.map((choice)=>{
const saved={value:choice.value,label:choice.label}
if(choice.id)saved.id=choice.id
if(choice.hidden)saved.hidden=true
return saved
})
}
function buildPatch(original,draft,builtin){
const before=draftFromConfig(original)
const patch={}
const differs=(first,second)=>JSON.stringify(first)!==JSON.stringify(second)
if(before.multi!==draft.multi)patch.multi=draft.multi
if(before.multi_mode!==draft.multi_mode)patch.multi_mode=draft.multi_mode
if(before.separator!==draft.separator)patch.separator=draft.separator
if(differs(choicesForSave(before.choices),choicesForSave(draft.choices)))patch.choices=choicesForSave(draft.choices)
if(before.default_choice!==draft.default_choice)patch.default_choice=draft.default_choice
if(differs(before.feeds,draft.feeds))patch.feeds=draft.feeds.slice()
if(differs(before.port_statuses,draft.port_statuses))patch.port_statuses=draft.port_statuses.slice()
if(!builtin&&before.value_type!==draft.value_type)patch.value_type=draft.value_type
if(builtin&&before.hidden!==draft.hidden)patch.hidden=draft.hidden
return patch
}
function draftErrors(draft){
const errors={separator:"",choices:{},count:0}
if(draft.multi)errors.separator=separatorError(draft.separator)
draft.choices.forEach((choice,index)=>{
const check=validateValue(draft.value_type,choice.value,false)
const error=check.error||(choice.value.length>CHOICE_LENGTH_MAX?"Use at most "+CHOICE_LENGTH_MAX+" characters":"")
if(error)errors.choices[index]=error
})
if(draft.choices.length>CHOICES_MAX)errors.tooMany="Keep at most "+CHOICES_MAX+" choices"
errors.count=(errors.separator?1:0)+Object.keys(errors.choices).length+(errors.tooMany?1:0)
return errors
}
function previewOf(name,draft,secret){
const visible=draft.choices.filter((choice)=>!choice.hidden&&choice.value.trim())
const preferred=visible.find((choice)=>choice.id&&choice.id===draft.default_choice)
const ordered=preferred?[preferred].concat(visible.filter((choice)=>choice!==preferred)):visible
let values=ordered.map((choice)=>choice.value)
const sampled=!values.length
if(sampled)values=(SAMPLES[draft.value_type]||SAMPLES.text).slice()
values=values.slice(0,draft.multi?3:1)
const shown=values.map((value)=>secret||draft.value_type==="secret"?MASK:value)
const template=TEMPLATES[draft.value_type]||TEMPLATES.text
const fill=(text)=>template.split("{X}").join(text)
const lines=!draft.multi?[fill(shown[0])]:draft.multi_mode==="each"?shown.map(fill):[fill(shown.join(draft.separator))]
return {template:fill("{"+name+"}"),lines,sampled}
}
function adoptAction(suggestion,rows){
const builtinRow=(rows||[]).find((row)=>row.builtin_id&&row.builtin_id===suggestion.builtin_id)||(rows||[]).find((row)=>sameName(row.key,suggestion.builtin_name))
return builtinRow&&(builtinRow.links|0)>0?"merge":"adopt"
}
function suggestionKey(suggestion){return String(suggestion.name||"").toLowerCase()+"|"+String(suggestion.builtin_id||"")}
function visibleSuggestions(suggestions,dismissed){return (suggestions||[]).filter((suggestion)=>suggestion&&suggestion.name&&suggestion.builtin_id&&!(dismissed||{})[suggestionKey(suggestion)])}
function listFieldType(valueType){return LIST_FIELD_TYPES[valueType]||""}
function normalizeParseResult(result){
const source=result||{}
const valueOf=(item)=>item&&typeof item==="object"?String(item.value!==undefined&&item.value!==null?item.value:item.input||""):String(item)
return {
valid:(source.valid||[]).map(valueOf),
invalid:(source.invalid||[]).map((item)=>({value:valueOf(item),reason:item&&typeof item==="object"?String(item.reason||item.error||"Not valid"):"Not valid"})),
duplicates:(source.duplicates||[]).map(valueOf)
}
}
function sizeClass(width){
if(width>=1100)return "xl"
if(width>=900)return "lg"
if(width>=720)return "md"
if(width>=560)return "sm"
return "xs"
}
const api={MASK,CHOICES_MAX,CHOICE_LENGTH_MAX,VALUE_TYPES,ORIGINS,SEPARATORS,PORT_STATUSES,escapeHtml,stripBraces,sameName,valueTypeInfo,typeLabel,isSecret,isIpv6,validateValue,isBuiltin,isConfigured,originOf,originLabel,isModified,isUnused,emptyFilters,filtersActive,filterRows,countLabel,pageOf,feedLabel,normalizeFeedOptions,feedFits,filterFeedOptions,groupFeedOptions,valuesFrom,separatorChoice,separatorFrom,separatorError,newChoiceId,draftFromConfig,addChoices,moveChoice,removeChoice,toggleChoiceHidden,sortChoices,splitPasted,cleanDefault,choicesForSave,buildPatch,draftErrors,previewOf,adoptAction,suggestionKey,visibleSuggestions,listFieldType,normalizeParseResult,sizeClass}
return api
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaElementsCore
