const LoyaElements=(()=>{
const NAME="[A-Za-z_](?:[A-Za-z0-9_ /]{0,62}[A-Za-z0-9_/])?"
const WHOLE_NAME=new RegExp("^"+NAME+"$")
const GIT_REFS=new Set(["upstream","u","push"])
const CURL_VARIABLES=new Set("certs conn_id content_type errormsg exitcode filename_effective ftp_entry_path header_json http_code http_connect http_version json local_ip local_port method num_certs num_connects num_headers num_redirects num_retries onerror proxy_ssl_verify_result proxy_used redirect_url referer remote_ip remote_port response_code scheme size_download size_header size_request size_upload speed_download speed_upload ssl_verify_result stderr stdout time_appconnect time_connect time_namelookup time_posttransfer time_pretransfer time_queue time_redirect time_starttransfer time_total tls_earlydata url urlnum xfer_id".split(" "))
const KINDS={"!":"ignored","=":"forced"}
const REASON_LENGTH=40
const LOOKALIKE=new Set(["space","git","curl","graphql","inside"])
const REASONS={
dollar:"A $ is right before it, so it belongs to the shell.",
shell:"It is inside ${ }, which belongs to the shell.",
double:"It is inside {{ }}, which belongs to a template.",
not_name:"It is not a name: a name starts with a letter or _, has only letters, digits, _, spaces and /, and at most 64 characters.",
space:"It has a space right inside the braces.",
literal:"It is text: {!!name} is sent as {!name}, and {!=name} as {=name}.",
comment:"It is a comment of a template such as {{!name}}.",
git:"It is a git revision such as @{upstream}.",
curl:"It is a variable of curl --write-out such as %{http_code}.",
graphql:"It is inside other braces right after a word, like a field in GraphQL.",
inside:"It is inside other braces, but not in a string and not right after : , [ = or /.",
holds:"It holds other braces."
}
const asText=(value)=>value===undefined||value===null?"":String(value)
const trimSpaces=(text)=>{let from=0,to=text.length;while(from<to&&text[from]===" ")from++;while(to>from&&text[to-1]===" ")to--;return text.slice(from,to)}
const isWord=(character)=>/^[A-Za-z0-9]$/.test(character)
function isComment(text,at,end){
if(at===0||text[at-1]!=="{"||text[end]!=="}")return false
let first=at
while(first>0&&text[first-1]==="{")first--
return (at-first)%2===1
}
function braces(text){
const finder=new RegExp("\\{(!*[!=])("+NAME+")\\}|[{}\"]","g")
const found=[],doubles=[],marks=new Set()
let match,last=-2
while((match=finder.exec(text))){
const end=match.index+match[0].length
if(match[1]==="!"&&isComment(text,match.index,end)){found.push({at:match.index,mark:"",key:"",end:match.index+1},{at:end-1,mark:"",key:"",end});if(end-1===last+1)doubles.push(last);last=end-1;continue}
found.push({at:match.index,mark:match[1]||"",key:match[2]||"",end})
if(match[1])marks.add(match.index)
if(match[0]==="}"){
if(match.index===last+1)doubles.push(last)
last=match.index
}
}
const tokens=[],stack=[],closes=new Set(),opened=new Set(),shells=[],templates=[]
let resume=0,inside=0,single=0,nextDouble=0
found.forEach((token)=>{
const at=token.at,character=text[at]
if(at<resume)return
const afterDollar=character==="{"&&at>0&&text[at-1]==="$"
if(afterDollar){
if(single!==-1&&single<at)single=text.indexOf("}",at)
if(single!==-1){resume=single+1;shells.push([at,resume]);return}
}
if(token.mark){if(!afterDollar)tokens.push(token);return}
if(at<inside)return
if(character==="{"){
if(!afterDollar&&text[at+1]==="{"&&!marks.has(at+1)){
while(nextDouble<doubles.length&&doubles[nextDouble]<at+2)nextDouble++
if(nextDouble<doubles.length){inside=doubles[nextDouble]+2;templates.push([at,inside]);return}
}
stack.push(at)
}else if(character==="}"&&stack.length){
opened.add(stack.pop())
closes.add(at)
}
tokens.push(token)
})
return {tokens,closes,opened,shells,templates}
}
function refusedFor(text,start,end,name,outer,quotes){
const before=start>0?text[start-1]:""
if(before==="@"&&GIT_REFS.has(name))return "git"
if(before==="%"&&CURL_VARIABLES.has(name))return "curl"
if(["%header","%output"].includes(text.slice(Math.max(0,start-7),start)))return "curl"
if(!outer.length)return ""
const after=text.slice(end,end+1)
if(isWord(before)&&after!==""&&"}{ ".includes(after))return "graphql"
if((quotes-outer[outer.length-1])%2===1||(before!==""&&":,[=/".includes(before)))return ""
let place=start
while(place>0&&" \t\r\n".includes(text[place-1]))place--
return place>0&&text[place-1]===":"?"":"inside"
}
function scan(text){
const found=braces(text)
const spans=[],plain=new Map(),outer=[],name=new RegExp("\\{("+NAME+")\\}","y")
let quotes=0,resume=0
found.tokens.forEach((token)=>{
const at=token.at
if(at<resume)return
if(token.mark){spans.push(token.mark.length>1?{start:at,end:token.end,key:token.mark.slice(1)+token.key,kind:"literal"}:{start:at,end:token.end,key:token.key,kind:KINDS[token.mark]});return}
const character=text[at]
if(character==='"'){quotes++;return}
if(character==="}"){if(found.closes.has(at)&&outer.length)outer.pop();return}
name.lastIndex=at
const match=name.exec(text)
if(match&&!(at>0&&text[at-1]==="$")){
resume=at+match[0].length
const refused=refusedFor(text,at,resume,match[1],outer,quotes)
if(refused)plain.set(at,refused)
else spans.push({start:at,end:resume,key:match[1],kind:"element"})
}else if(found.opened.has(at))outer.push(quotes)
})
return {spans,plain,shells:found.shells,templates:found.templates}
}
function tokens(value){
const text=asText(value)
return text.includes("{")?scan(text).spans:[]
}
function parse(value){return tokens(value).filter((span)=>span.kind!=="literal")}
function literal(value){
const text=asText(value)
let out="",last=0
tokens(text).forEach((span)=>{
if(span.kind==="element")return
out+=text.slice(last,span.start+1)+"!"
last=span.start+1
})
return out+text.slice(last)
}
function fill(value,lookup){
const text=asText(value)
let out="",last=0
tokens(text).forEach((span)=>{
const filled=span.kind==="element"||span.kind==="forced"?lookup(span.key):undefined
out+=text.slice(last,span.start)+(filled===undefined||filled===null?"{"+span.key+"}":String(filled))
last=span.end
})
return out+text.slice(last)
}
function plain(value){return fill(value,()=>undefined)}
function written(text,edits){
let out="",last=0
const starts=edits.map((edit)=>{
out+=text.slice(last,edit.start)
const at=out.length
out+=edit.replacement
last=edit.end
return at
})
return {text:out+text.slice(last),starts}
}
function kindsAt(text,starts){
const found=new Map(parse(text).map((span)=>[span.start,span.kind]))
return starts.map((start)=>found.get(start)||"plain")
}
function toggle(value,start){
const text=asText(value)
const span=parse(text).find((item)=>item.start===start)
if(!span)return text
const put=(mark)=>text.slice(0,start)+"{"+mark+span.key+"}"+text.slice(span.end)
if(span.kind==="element")return kindsAt(put("!"),[start])[0]==="ignored"?put("!"):text
const unmarked=put("")
const element=kindsAt(unmarked,[start])[0]==="element"
if(span.kind==="ignored")return element?unmarked:put("=")
return element?put("!"):unmarked
}
const marksOf=(inner)=>/^(?:!*[!=]|)/.exec(inner)[0]
const bareName=(inner)=>trimSpaces(inner.slice(marksOf(inner).length))
function bracePairs(text){
const pairs=[],stack=[],finder=/[{}]/g
let match
while((match=finder.exec(text))){
if(match[0]==="{")stack.push({start:match.index,leaf:true})
else if(stack.length){
const open=stack.pop()
pairs.push({start:open.start,end:match.index+1,leaf:open.leaf})
if(stack.length)stack[stack.length-1].leaf=false
}
}
return pairs.sort((a,b)=>a.start-b.start)
}
function force(value,start,end){
const text=asText(value)
const low=Math.min(start,end),high=Math.max(start,end)
const pairs=bracePairs(text)
let first=low,last=high
pairs.forEach((pair)=>{
if(low!==high&&((low<=pair.start&&pair.start<high)||(low<pair.end&&pair.end<=high))){first=Math.min(first,pair.start);last=Math.max(last,pair.end)}
})
const kinds=new Map(parse(text).map((span)=>[span.start,span.kind]))
const refused=[]
let chosen=[]
pairs.forEach((pair)=>{
const kind=kinds.get(pair.start)
if(low===high||!pair.leaf||pair.start<first||pair.end>last||kind==="element"||kind==="forced")return
const inner=text.slice(pair.start+1,pair.end-1)
const name=bareName(inner)
if(!WHOLE_NAME.test(name))refused.push({start:pair.start,inner,reason:"Not a name: "+(inner.length>REASON_LENGTH?inner.slice(0,REASON_LENGTH)+"...":inner||"{}")})
else if(pair.start>0&&text[pair.start-1]==="$")refused.push({start:pair.start,inner,reason:"After $ it belongs to the shell: "+name})
else if(marksOf(inner)==="!"&&kind!=="ignored"&&text.slice(Math.max(0,pair.start-2),pair.start)!=="${"&&isComment(text,pair.start,pair.end))refused.push({start:pair.start,inner,reason:"A comment of a template: "+name})
else chosen.push({start:pair.start,end:pair.end,name,mark:"",inner})
})
const build=()=>written(text,chosen.map((item)=>({start:item.start,end:item.end,replacement:"{"+item.mark+item.name+"}"})))
let result=build()
for(let round=0;round<4;round++){
const now=kindsAt(result.text,result.starts)
const wrong=new Set(chosen.filter((item,index)=>now[index]!=="element"&&now[index]!=="forced"))
if(!wrong.size)break
chosen=chosen.filter((item)=>{
if(!wrong.has(item))return true
if(!item.mark){item.mark="=";return true}
refused.push({start:item.start,inner:item.inner,reason:"Inside ${ } it belongs to the shell: "+item.name})
return false
})
result=build()
}
return {text:result.text,count:chosen.length,refused:refused.sort((a,b)=>a.start-b.start).map((item)=>({name:trimSpaces(item.inner),reason:item.reason}))}
}
function regionFinder(regions){
let place=0
return (at)=>{
while(place<regions.length&&regions[place][1]<=at)place++
return place<regions.length&&regions[place][0]<=at
}
}
function explain(value){
const text=asText(value)
if(!text.includes("{"))return []
const found=scan(text)
const kinds=new Map(found.spans.map((span)=>[span.start,span.kind]))
const counts=new Map(),inShell=regionFinder(found.shells),inTemplate=regionFinder(found.templates)
return bracePairs(text).map((pair)=>{
const inner=text.slice(pair.start+1,pair.end-1)
const key=pair.leaf?bareName(inner):""
const token=kinds.get(pair.start)||"plain"
const kind=token==="literal"?"plain":token
const shell=inShell(pair.start),template=inTemplate(pair.start)
let code=""
if(token==="literal")code="literal"
else if(kind==="plain"){
if(pair.start>0&&text[pair.start-1]==="$")code="dollar"
else if(shell)code="shell"
else if(!pair.leaf)code="holds"
else if(!WHOLE_NAME.test(key))code="not_name"
else if(marksOf(inner)==="!"&&isComment(text,pair.start,pair.end))code="comment"
else if(found.plain.has(pair.start))code=found.plain.get(pair.start)
else if(template)code="double"
else code="space"
}
if(pair.leaf)counts.set(key,(counts.get(key)||0)+1)
return {start:pair.start,end:pair.end,key,number:pair.leaf?counts.get(key):0,kind,code,reason:REASONS[code]||""}
})
}
function valueMap(values){
const map=new Map()
Object.keys(values||{}).forEach((key)=>{
const value=values[key]
if(value!==undefined&&value!==null&&String(value)!=="")map.set(key.toLowerCase(),String(value))
})
return map
}
function lookalikes(value,known){
const text=asText(value)
const names=new Set(Array.from(known||[]).map((name)=>asText(name).trim().toLowerCase()))
if(!names.size||!text.includes("{"))return []
return Array.from(new Set(explain(text).filter((item)=>LOOKALIKE.has(item.code)&&names.has(item.key.toLowerCase())).map((item)=>text.slice(item.start,item.end))))
}
function lookalikeText(found){
return found&&found.length?"Looks like an element but is sent as text: "+found.join(", ")+". Use Element in the command to fill it.":""
}
function resolve(value,values,known){
const text=asText(value),map=valueMap(values),missing=[],open=[],words=[]
let out="",last=0
tokens(text).forEach((span)=>{
const element=span.kind==="element"||span.kind==="forced"
out+=text.slice(last,span.start)
if(span.kind==="ignored"&&!words.includes(span.key))words.push(span.key)
const found=element?map.get(span.key.toLowerCase()):undefined
if(found===undefined){
if(element){
open.push({start:out.length,end:out.length+span.key.length+2,key:span.key})
if(!missing.includes(span.key))missing.push(span.key)
}
out+="{"+span.key+"}"
}else out+=found
last=span.end
})
return {text:out+text.slice(last),missing,open,ignored:words.filter((word)=>!missing.includes(word)),lookalikes:lookalikes(text,known)}
}
const SECRET=/pass|pwd|secret|token|hash|ntlm|key|cred|cookie|session|private|otp|pin|bearer/i
const MASK="••••••"
const isSecret=(key)=>SECRET.test(asText(key))
function maskValues(values){
const out={}
Object.keys(values||{}).forEach((key)=>{const value=values[key];out[key]=isSecret(key)&&asText(value).trim()!==""?MASK:value})
return out
}
function shown(value,values){return resolve(value,maskValues(values)).text}
function hide(value,values){
const secrets=Object.keys(values||{}).filter(isSecret).map((key)=>asText(values[key]).trim()).filter(Boolean)
return secrets.sort((a,b)=>b.length-a.length).reduce((text,secret)=>text.split(secret).join(MASK),asText(value))
}
function keys(value){return parse(value).filter((span)=>span.kind!=="ignored").map((span)=>span.key)}
function missing(value,lookup){return Array.from(new Set(keys(value))).filter((key)=>{const found=lookup(key);return found===undefined||found===null})}
return {parse,tokens,fill,plain,literal,toggle,force,explain,resolve,keys,missing,lookalikes,lookalikeText,REASONS,MASK,isSecret,maskValues,shown,hide}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaElements
