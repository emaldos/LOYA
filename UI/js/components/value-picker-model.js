const LoyaValuePickerModel=(function(){
const elementsApi=()=>typeof LoyaElements!=="undefined"?LoyaElements:require("./elements.js")
const MASK="••••••"
const STATES=["missing","single","default","choose"]
const EACH_LIMIT=64
const CHAIN_ITEM_LIMIT=500
const SEARCH_FROM=8
const PAGE_SIZE=50
const HOST_ELEMENTS=["ipv4","ipv6","host","dc_ip"]
const PORT_ELEMENTS=["port","ports"]
const SOURCE_LABELS={manual:"Manual",migrated:"Migrated",import:"Import",nmap:"nmap",masscan:"masscan",nuclei:"nuclei",ffuf:"ffuf",osint:"OSINT",list_import:"List",ai:"AI",chain:"Chain",api:"API",loot:"Loot",choice:"Choice",httpx:"httpx",subfinder:"subfinder",amass:"amass",assetfinder:"assetfinder",dnsx:"dnsx",naabu:"naabu",theharvester:"theHarvester",crtsh:"crt.sh",holehe:"holehe"}
const UNSAFE_VALUE=/[\x00-\x1f\x7f;&|`$<>()'"]|^\s*-/
const URL_SCHEMES=["http","https","ftp","ftps","ws","wss","ssh","smb","ldap","ldaps","rdp"]
const asText=(value)=>value===undefined||value===null?"":String(value)
const lowerOf=(element)=>asText(element&&(element.lower||element.name)).toLowerCase()
const elementsOf=(data)=>(data&&data.elements)||[]
const candidatesOf=(element)=>(element&&element.candidates)||[]
const ownOf=(element)=>candidatesOf(element).filter((candidate)=>candidate.origin!=="choice")
const choicesOf=(element)=>candidatesOf(element).filter((candidate)=>candidate.origin==="choice")
const isChain=(options)=>!!options&&(options.mode==="action_chain"||options.mode==="flow")
const isSecret=(element,candidate)=>!!((element&&element.secret)||(candidate&&candidate.secret))
function isUnsafeValue(value){return value!==undefined&&value!==null&&UNSAFE_VALUE.test(String(value))}
function listMode(element,selection){return !!(element&&element.multi)||!!(selection&&selection.mode==="each")}
function lastUsedIds(element){
const known=new Set(candidatesOf(element).map((candidate)=>candidate.id))
return (Array.isArray(element&&element.last_ids)?element.last_ids:[]).filter((id)=>known.has(id))
}
function pinnedIds(element){
const known=new Set(candidatesOf(element).map((candidate)=>candidate.id))
const pins=((element&&element.default_ids)||[]).filter((id)=>known.has(id))
return pins.length?pins:candidatesOf(element).filter((candidate)=>candidate.is_default).map((candidate)=>candidate.id)
}
function computeState(element){
const own=ownOf(element),offered=choicesOf(element),pins=pinnedIds(element)
if(!own.length&&!offered.length)return "missing"
if(own.length===1)return "single"
if(!own.length)return offered.some((candidate)=>candidate.id===element.default_choice||pins.includes(candidate.id))?"single":"choose"
return pins.some((id)=>own.some((candidate)=>candidate.id===id))?"default":"choose"
}
function elementState(element){return STATES.includes(element&&element.state)?element.state:computeState(element)}
function hasProfile(data){return !!(data&&data.profile&&data.profile.target_id)}
function stateOf(runCandidates,options){
const opts=options||{}
const elements=elementsOf(runCandidates).map((element)=>({name:element.name,lower:lowerOf(element),state:elementState(element)}))
const profile=hasProfile(runCandidates)
const choose=elements.filter((element)=>element.state==="choose").length
const missing=elements.filter((element)=>element.state==="missing").length
const needsCard=elements.length>0&&(!!opts.force||(profile&&choose>0)||(isChain(opts)&&(missing>0||!profile)))
return {needsCard,hasProfile:profile,elements,counts:{choose,missing,filled:elements.length-choose-missing}}
}
function modeOf(element){return element&&element.multi&&element.multi_mode==="each"?"each":"join"}
function saveDefault(element,remembered){
const lower=lowerOf(element)
return !!remembered&&Object.prototype.hasOwnProperty.call(remembered,lower)?!!remembered[lower]:false
}
function initialIds(element,state){
if(state==="choose"){const last=lastUsedIds(element);return element.multi?last:last.slice(0,1)}
if(state!=="single"&&state!=="default")return []
const pins=pinnedIds(element)
if(pins.length)return element.multi?pins.slice():pins.slice(0,1)
const first=ownOf(element)[0]||choicesOf(element)[0]
return first?[first.id]:[]
}
function initialSelections(runCandidates,options){
const opts=options||{}
const out={}
let eachTaken=opts.allowEach===false||opts.mode==="flow"
elementsOf(runCandidates).forEach((element)=>{
const state=elementState(element)
const mode=modeOf(element)==="each"&&!eachTaken?"each":"join"
if(mode==="each")eachTaken=true
out[lowerOf(element)]={ids:initialIds(element,state),typed:[],newIds:[],mode,save:saveDefault(element,opts.saved),remember:false,pin:state==="choose"&&!!opts.pin}
})
return out
}
function separatorOf(element){
const separator=asText(element&&element.separator)
return separator?separator.replace(/\\n/g,"\n").replace(/\\t/g,"\t"):" "
}
function valuesOf(element,selection){
const chosen=selection||{}
const byId=new Map(candidatesOf(element).map((candidate)=>[candidate.id,candidate]))
const picked=[],typed=[]
;(chosen.ids||[]).forEach((id)=>{const candidate=byId.get(id);const value=candidate?asText(candidate.value):"";if(value!==""&&!picked.includes(value))picked.push(value)})
;(chosen.typed||[]).forEach((raw)=>{const value=asText(raw).trim();if(value&&!typed.includes(value)&&!picked.includes(value))typed.push(value)})
if(!listMode(element,chosen))return typed.length?[typed[0]]:picked.slice(0,1)
return picked.concat(typed)
}
function buildResolution(data,selections,options){
const opts=options||{}
const allowEach=opts.allowEach!==false&&opts.mode!=="flow"
const map={},chosen={},secretValues=[],unsafe=[]
let each=null
elementsOf(data).forEach((element)=>{
const lower=lowerOf(element),selection=(selections||{})[lower]||{}
const values=valuesOf(element,selection)
const loop=listMode(element,selection)&&allowEach&&selection.mode==="each"&&!each&&values.length>1
if(values.some(isUnsafeValue))unsafe.push(element.name)
chosen[element.name]={ids:(selection.ids||[]).concat(selection.newIds||[]),values:values.slice(),mode:loop?"each":"join"}
if(isSecret(element))values.forEach((value)=>secretValues.push(value))
if(!values.length)return
if(loop){each={element:lower,values:values.slice()};map[lower]=values[0];return}
map[lower]=element.multi?values.join(separatorOf(element)):values[0]
})
const profile=(data&&data.profile)||{}
return {targetId:asText(profile.target_id),targetName:asText(profile.name),map,each,selections:chosen,names:((data&&data.names)||[]).slice(),secretValues,unsafe}
}
function defaultResolution(data,options){return buildResolution(data,initialSelections(data,options),options)}
function legacyResolution(live){
const found=live||{}
const map=Object.assign({},found.map||{})
return {targetId:asText(found.target_id),targetName:asText(found.name),map,each:null,selections:{},names:(found.names||[]).slice(),secretValues:[],unsafe:Object.keys(map).filter((key)=>isUnsafeValue(map[key]))}
}
function hideSecrets(text,resolution){
const secrets=((resolution&&resolution.secretValues)||[]).map((value)=>asText(value).trim()).filter(Boolean).sort((a,b)=>b.length-a.length)
return secrets.reduce((out,secret)=>out.split(secret).join(MASK),asText(text))
}
function expand(text,resolution){
const found=resolution||{},map=found.map||{},names=found.names||[]
const fill=(values)=>elementsApi().resolve(asText(text),values,names)
const each=found.each
if(!each||!each.values||each.values.length<2){const filled=fill(map);return [{text:filled.text,value:"",missing:filled.missing}]}
return each.values.slice(0,EACH_LIMIT).map((value)=>{const filled=fill(Object.assign({},map,{[each.element]:value}));return {text:filled.text,value,missing:filled.missing}})
}
function shownValue(value,resolution){return ((resolution&&resolution.secretValues)||[]).includes(value)?MASK:asText(value)}
function runItems(text,resolution,title){
const label=asText(title)||"Command"
return expand(text,resolution).map((item)=>({label:item.value===""?label:label+" ["+shownValue(item.value,resolution)+"]",command:item.text,shown:hideSecrets(item.text,resolution),value:item.value,unresolved:item.missing}))
}
function expandSteps(steps,resolution){
const list=steps||[],found=resolution||{},each=found.each
const fill=(command,values)=>elementsApi().resolve(asText(command),values,found.names||[]).text
if(!each||!each.values||each.values.length<2)return list.map((step,index)=>Object.assign({},step,{command:fill(step.command,found.map||{}),step:index+1,value:""}))
const limit=Math.max(1,Math.floor(CHAIN_ITEM_LIMIT/Math.max(1,list.length)))
const out=[]
each.values.slice(0,limit).forEach((value)=>{
const values=Object.assign({},found.map||{},{[each.element]:value})
list.forEach((step,index)=>out.push(Object.assign({},step,{label:asText(step.label||"Step "+(index+1))+" ["+shownValue(value,found)+"]",command:fill(step.command,values),step:index+1,value})))
})
return out
}
function eachLimit(options,stepCount){return isChain(options)?Math.max(1,Math.floor(CHAIN_ITEM_LIMIT/Math.max(1,stepCount||1))):EACH_LIMIT}
function keysOf(text){return elementsApi().keys(asText(text)).map((key)=>key.toLowerCase())}
function writtenName(texts,lower,fallback){
for(const text of texts||[]){const found=elementsApi().keys(asText(text)).find((key)=>key.toLowerCase()===lower);if(found)return found}
return asText(fallback)||lower
}
function stepsUsing(texts,lower){
const out=[]
;(texts||[]).forEach((text,index)=>{if(keysOf(text).includes(lower))out.push(index+1)})
return out
}
function maskedResolution(resolution){
const found=resolution||{},map={}
Object.keys(found.map||{}).forEach((key)=>{map[key]=hideSecrets(found.map[key],found)})
const each=found.each?{element:found.each.element,values:found.each.values.map((value)=>shownValue(value,found))}:null
return Object.assign({},found,{map:elementsApi().maskValues(map),each})
}
function previewLines(texts,resolution){
const shown=maskedResolution(resolution)
return (texts||[]).map((text,index)=>{const filled=elementsApi().resolve(asText(text),shown.map,shown.names||[]);return {number:index+1,text:filled.text,missing:filled.missing}})
}
function previewRuns(text,resolution){return expand(text,maskedResolution(resolution))}
function secretsOf(resolution){
const found=resolution||{},map=found.map||{},api=elementsApi()
const named=Object.keys(map).filter((key)=>api.isSecret(key)).map((key)=>map[key])
const eachValues=found.each&&api.isSecret(found.each.element)?found.each.values||[]:[]
return Array.from(new Set((found.secretValues||[]).concat(named,eachValues).map((value)=>asText(value).trim()).filter(Boolean))).sort((a,b)=>b.length-a.length)
}
function secretSegments(text,secrets){
const source=asText(text),list=(secrets||[]).map((value)=>asText(value).trim()).filter(Boolean).sort((a,b)=>b.length-a.length)
const out=[]
let at=0
while(at<source.length){
let nextIndex=-1,nextSecret=""
list.forEach((secret)=>{const index=source.indexOf(secret,at);if(index!==-1&&(nextIndex===-1||index<nextIndex)){nextIndex=index;nextSecret=secret}})
if(nextIndex===-1){out.push({text:source.slice(at),secret:false});break}
if(nextIndex>at)out.push({text:source.slice(at,nextIndex),secret:false})
out.push({text:nextSecret,secret:true})
at=nextIndex+nextSecret.length
}
return out
}
function filledLines(texts,resolution){
const found=resolution||{}
return (texts||[]).map((text,index)=>{const filled=elementsApi().resolve(asText(text),found.map||{},found.names||[]);return {number:index+1,text:filled.text,missing:filled.missing}})
}
function stopStep(texts,resolution){
const lines=previewLines(texts,resolution)
const first=lines.find((line)=>line.missing.length)
return first?first.number:0
}
function unsafeOf(data,selections){
const out=[]
elementsOf(data).forEach((element)=>{
const lower=lowerOf(element),values=valuesOf(element,(selections||{})[lower]||{}).filter(isUnsafeValue)
if(values.length)out.push({lower,name:element.name,values,secret:isSecret(element)})
})
return out
}
function unsafeSignature(data,selections){
const found=unsafeOf(data,selections)
return found.length?JSON.stringify(found.map((item)=>[item.lower,item.values])):""
}
function unsafeNames(resolution){
const found=resolution||{},selections=found.selections||{}
const names=Object.keys(selections).filter((name)=>(selections[name].values||[]).some(isUnsafeValue))
if(names.length||Object.keys(selections).length)return names
return Object.keys(found.map||{}).filter((key)=>isUnsafeValue(found.map[key]))
}
function problems(data,selections,options,texts,confirmed){
const opts=options||{},out=[]
if(isChain(opts)&&!hasProfile(data))out.push({lower:"",message:"Choose a profile to run against.",blocking:true})
const limit=eachLimit(opts,(texts||[]).length)
elementsOf(data).forEach((element)=>{
const lower=lowerOf(element),selection=(selections||{})[lower]||{},values=valuesOf(element,selection),state=elementState(element)
if(state==="choose"&&!values.length)out.push({lower,name:element.name,message:"Choose a value for {"+element.name+"}",blocking:true})
else if(!values.length)out.push({lower,name:element.name,message:"{"+element.name+"} has no value",blocking:false})
if(listMode(element,selection)&&selection.mode==="each"&&values.length>limit)out.push({lower,name:element.name,message:"At most "+limit+" values can run one per value for {"+element.name+"}",blocking:true})
})
const signature=opts.purpose==="defaults"?"":unsafeSignature(data,selections)
if(signature&&signature!==confirmed)out.push({lower:"",name:"",message:"Check the values with shell characters, then confirm them",blocking:true,unsafe:true})
return out
}
function statusText(data,selections,options,texts,confirmed){
const found=problems(data,selections,options,texts,confirmed)
const blocking=found.filter((problem)=>problem.blocking)
const needed=blocking.filter((problem)=>!problem.unsafe)
if(needed.length>1)return needed.length+" elements still need a value"
if(blocking.length)return (needed[0]||blocking[0]).message
const open=found.filter((problem)=>!problem.blocking)
if(!open.length)return ""
if(isChain(options)){const stop=stopStep(texts,buildResolution(data,selections,options));return stop?"The chain stops before step "+stop:""}
return open.length===1?"{"+open[0].name+"} stays open":open.length+" elements stay open"
}
function summaryText(data){
const counts=stateOf(data).counts
const parts=[]
if(counts.choose)parts.push(counts.choose+(counts.choose===1?" element needs":" elements need")+" a choice")
if(counts.filled)parts.push(counts.filled+(counts.filled===1?" is":" are")+" filled")
if(counts.missing)parts.push(counts.missing+(counts.missing===1?" has":" have")+" no value")
return parts.join(", ")
}
function chosenRecordIds(data,selections){
const ids=new Set()
elementsOf(data).forEach((element)=>{
if(!HOST_ELEMENTS.includes(element.builtin_id||lowerOf(element)))return
const chosen=((selections||{})[lowerOf(element)]||{}).ids||[]
candidatesOf(element).forEach((candidate)=>{if(chosen.includes(candidate.id)&&candidate.record_id)ids.add(candidate.record_id)})
})
return ids
}
function orderCandidates(element,recordIds){
const list=candidatesOf(element).map((candidate)=>({candidate,onHost:!!(recordIds&&candidate.host_id&&recordIds.has(candidate.host_id))}))
if(!PORT_ELEMENTS.includes(element.builtin_id||lowerOf(element))||!recordIds||!recordIds.size)return list
return list.filter((row)=>row.onHost).concat(list.filter((row)=>!row.onHost))
}
function displayOf(element,candidate){
const value=asText(candidate.value),display=asText(candidate.display)
if(!isSecret(element,candidate))return value
return display&&display!==value&&!display.includes(value)?display:MASK
}
function contextOf(element,candidate){
if(isSecret(element,candidate))return asText(candidate.record_title)
const display=asText(candidate.display)
return asText(candidate.record_title)||(display&&display!==asText(candidate.value)?display:"")
}
function sourceOf(candidate){
if(candidate&&candidate.origin==="project")return asText(candidate.project_name)?"Project value ("+asText(candidate.project_name)+")":"Project value"
const source=asText(candidate.source||candidate.origin)
return SOURCE_LABELS[source]||source
}
function filterCandidates(element,rows,query){
const needle=asText(query).trim().toLowerCase()
if(!needle)return rows
return rows.filter((row)=>{
const candidate=row.candidate
const words=[contextOf(element,candidate),sourceOf(candidate)]
if(!isSecret(element,candidate))words.push(asText(candidate.value),asText(candidate.display))
else words.push(displayOf(element,candidate))
return words.join(" ").toLowerCase().includes(needle)
})
}
function pageOf(rows,page){
const pages=Math.max(1,Math.ceil(rows.length/PAGE_SIZE))
const current=Math.min(Math.max(0,page||0),pages-1)
return {rows:rows.slice(current*PAGE_SIZE,current*PAGE_SIZE+PAGE_SIZE),page:current,pages}
}
const IPV4=/^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/
function ipv6(text){
if(!/^[0-9a-f:.]+$/i.test(text)||text.includes("%")||!text.includes(":"))return false
const halves=text.split("::")
if(halves.length>2)return false
const groups=halves.map((half)=>half?half.split(":"):[])
const flat=groups[0].concat(groups[1]||[])
const last=flat[flat.length-1]||""
const v4=last.includes(".")
if(v4&&!IPV4.test(last))return false
const hex=v4?flat.slice(0,-1):flat
if(!hex.every((group)=>/^[0-9a-f]{1,4}$/i.test(group)))return false
const size=hex.length+(v4?2:0)
return halves.length===2?size<8:size===8
}
function hostname(text,needDot){
let value=text.toLowerCase().replace(/\.$/,"")
const wild=needDot&&value.startsWith("*.")
if(wild)value=value.slice(2)
if(!value||value.length>253)return ""
const labels=value.split(".")
if(!labels.every((label)=>/^[a-z0-9_-]{1,63}$/.test(label)))return ""
if(needDot&&labels.length<2)return ""
return (wild?"*.":"")+value
}
function validateValue(valueType,raw){
const text=asText(raw).trim()
if(!text)return {value:"",error:"Enter a value"}
const type=asText(valueType)||"text"
const bad=(message)=>({value:"",error:message})
if(type!=="secret"&&/[\r\n]/.test(text))return bad("Use one line")
if(type==="ipv4")return IPV4.test(text)?{value:text,error:""}:bad("Not an IPv4 address")
if(type==="ipv6")return ipv6(text)?{value:text.toLowerCase(),error:""}:bad("Not an IPv6 address")
if(type==="ip")return IPV4.test(text)?{value:text,error:""}:ipv6(text)?{value:text.toLowerCase(),error:""}:bad("Not an IP address")
if(type==="cidr"){
const parts=text.split("/")
if(parts.length!==2||!/^\d{1,3}$/.test(parts[1]))return bad("Not a CIDR range")
const prefix=Number(parts[1])
if(IPV4.test(parts[0])&&prefix<=32)return {value:text,error:""}
if(ipv6(parts[0])&&prefix<=128)return {value:text.toLowerCase(),error:""}
return bad("Not a CIDR range")
}
if(type==="hostname"){const value=hostname(text,false);return value?{value,error:""}:bad("Not a host name")}
if(type==="domain"){const value=hostname(text,true);return value?{value,error:""}:bad("Not a domain")}
if(type==="url"){
const match=/^([a-z][a-z0-9+.-]*):\/\/([^\s/?#]+)(.*)$/i.exec(text)
if(!match||!URL_SCHEMES.includes(match[1].toLowerCase())||text.length>2048||/\s/.test(text))return bad("Not a URL (scheme://host)")
return {value:match[1].toLowerCase()+"://"+match[2].toLowerCase()+match[3],error:""}
}
if(type==="email"){
const at=text.lastIndexOf("@")
if(at<1||text.length>254||/\s/.test(text)||!/^[^@]+\.[^@]+$/.test(text.slice(at+1)))return bad("Not an email address")
return {value:text.slice(0,at)+"@"+text.slice(at+1).toLowerCase(),error:""}
}
if(type==="port"){
const match=/^(\d{1,5})(?:-(\d{1,5}))?$/.exec(text)
const low=match?Number(match[1]):0,high=match&&match[2]?Number(match[2]):low
if(!match||low<1||high>65535||high<low)return bad("Not a port (1 to 65535, or a range a-b)")
return {value:match[2]?low+"-"+high:String(low),error:""}
}
if(type==="interface")return /^[A-Za-z0-9_.:-]{1,32}$/.test(text)?{value:text,error:""}:bad("Not an interface name")
if(type==="path")return text.length<=1000?{value:text,error:""}:bad("At most 1000 characters")
if(type==="secret")return asText(raw).length<=65536?{value:asText(raw),error:""}:bad("Too long")
return text.length<=2000?{value:text,error:""}:bad("At most 2000 characters")
}
function typeLabel(valueType){
const labels={ipv4:"IPv4",ipv6:"IPv6",ip:"IP",cidr:"CIDR",hostname:"Host",domain:"Domain",url:"URL",email:"Email",port:"Port",interface:"Interface",path:"Path",text:"Text",secret:"Secret"}
return labels[valueType]||"Text"
}
return {MASK,STATES,UNSAFE_VALUE,isUnsafeValue,listMode,lastUsedIds,unsafeOf,unsafeSignature,unsafeNames,EACH_LIMIT,CHAIN_ITEM_LIMIT,SEARCH_FROM,PAGE_SIZE,lowerOf,ownOf,choicesOf,pinnedIds,computeState,elementState,hasProfile,stateOf,modeOf,saveDefault,initialIds,initialSelections,separatorOf,valuesOf,buildResolution,defaultResolution,legacyResolution,hideSecrets,expand,runItems,expandSteps,eachLimit,stepsUsing,maskedResolution,previewLines,previewRuns,secretsOf,secretSegments,filledLines,writtenName,stopStep,problems,statusText,summaryText,chosenRecordIds,orderCandidates,displayOf,contextOf,sourceOf,filterCandidates,pageOf,validateValue,typeLabel,isSecret}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaValuePickerModel
