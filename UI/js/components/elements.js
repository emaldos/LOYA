const LoyaElements=(()=>{
const NAME="[A-Za-z_](?:[A-Za-z0-9_ /]{0,62}[A-Za-z0-9_/])?"
const WHOLE_NAME=new RegExp("^"+NAME+"$")
const GIT_REFS=new Set(["upstream","u","push"])
const CURL_VARIABLES=new Set("certs conn_id content_type errormsg exitcode filename_effective ftp_entry_path header_json http_code http_connect http_version json local_ip local_port method num_certs num_connects num_headers num_redirects num_retries onerror proxy_ssl_verify_result proxy_used redirect_url referer remote_ip remote_port response_code scheme size_download size_header size_request size_upload speed_download speed_upload ssl_verify_result stderr stdout time_appconnect time_connect time_namelookup time_posttransfer time_pretransfer time_queue time_redirect time_starttransfer time_total tls_earlydata url urlnum xfer_id".split(" "))
const KINDS={"!":"ignored","=":"forced"}
const REASON_LENGTH=40
const asText=(value)=>value===undefined||value===null?"":String(value)
const trimSpaces=(text)=>{let from=0,to=text.length;while(from<to&&text[from]===" ")from++;while(to>from&&text[to-1]===" ")to--;return text.slice(from,to)}
const isWord=(character)=>/^[A-Za-z0-9]$/.test(character)
function braces(text){
const finder=new RegExp("\\{([!=])("+NAME+")\\}|[{}\"]","g")
const found=[],doubles=[],marks=new Set()
let match,last=-2
while((match=finder.exec(text))){
found.push({at:match.index,mark:match[1]||"",key:match[2]||"",end:match.index+match[0].length})
if(match[1])marks.add(match.index)
if(match[0]==="}"){
if(match.index===last+1)doubles.push(last)
last=match.index
}
}
const tokens=[],stack=[],closes=new Set(),opened=new Set()
let resume=0,inside=0,single=0,nextDouble=0
found.forEach((token)=>{
const at=token.at,character=text[at]
if(at<resume)return
const afterDollar=character==="{"&&at>0&&text[at-1]==="$"
if(afterDollar){
if(single!==-1&&single<at)single=text.indexOf("}",at)
if(single!==-1){resume=single+1;return}
}
if(token.mark){if(!afterDollar)tokens.push(token);return}
if(at<inside)return
if(character==="{"){
if(!afterDollar&&text[at+1]==="{"&&!marks.has(at+1)){
while(nextDouble<doubles.length&&doubles[nextDouble]<at+2)nextDouble++
if(nextDouble<doubles.length){inside=doubles[nextDouble]+2;return}
}
stack.push(at)
}else if(character==="}"&&stack.length){
opened.add(stack.pop())
closes.add(at)
}
tokens.push(token)
})
return {tokens,closes,opened}
}
function isElement(text,start,end,name,outer,quotes){
const before=start>0?text[start-1]:""
if(before==="@"&&GIT_REFS.has(name))return false
if(before==="%"&&CURL_VARIABLES.has(name))return false
if(!outer.length)return true
const after=text.slice(end,end+1)
if(isWord(before)&&after!==""&&"}{ ".includes(after))return false
return (quotes-outer[outer.length-1])%2===1||(before!==""&&":,[=/".includes(before))
}
function parse(value){
const text=asText(value)
if(!text.includes("{"))return []
const found=braces(text)
const spans=[],outer=[],name=new RegExp("\\{("+NAME+")\\}","y")
let quotes=0,resume=0
found.tokens.forEach((token)=>{
const at=token.at
if(at<resume)return
if(token.mark){spans.push({start:at,end:token.end,key:token.key,kind:KINDS[token.mark]});return}
const character=text[at]
if(character==='"'){quotes++;return}
if(character==="}"){if(found.closes.has(at)&&outer.length)outer.pop();return}
name.lastIndex=at
const match=name.exec(text)
if(match&&!(at>0&&text[at-1]==="$")){
resume=at+match[0].length
if(isElement(text,at,resume,match[1],outer,quotes))spans.push({start:at,end:resume,key:match[1],kind:"element"})
}else if(found.opened.has(at))outer.push(quotes)
})
return spans
}
function fill(value,lookup){
const text=asText(value)
let out="",last=0
parse(text).forEach((span)=>{
const filled=span.kind==="ignored"?undefined:lookup(span.key)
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
if(span.kind==="element")return put("!")
const unmarked=put("")
const element=kindsAt(unmarked,[start])[0]==="element"
if(span.kind==="ignored")return element?unmarked:put("=")
return element?put("!"):unmarked
}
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
const name=trimSpaces(inner[0]==="!"||inner[0]==="="?inner.slice(1):inner)
if(!WHOLE_NAME.test(name))refused.push({start:pair.start,inner,reason:"Not a name: "+(inner.length>REASON_LENGTH?inner.slice(0,REASON_LENGTH)+"...":inner||"{}")})
else if(pair.start>0&&text[pair.start-1]==="$")refused.push({start:pair.start,inner,reason:"After $ it belongs to the shell: "+name})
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
function keys(value){return parse(value).filter((span)=>span.kind!=="ignored").map((span)=>span.key)}
function missing(value,lookup){return Array.from(new Set(keys(value))).filter((key)=>{const found=lookup(key);return found===undefined||found===null})}
return {parse,fill,plain,toggle,force,keys,missing}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaElements
