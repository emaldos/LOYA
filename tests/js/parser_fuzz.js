const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const LoyaMarkdown=require(path.join(ROOT,"UI","js","components","markdown.js"))
const NotesPro=require(path.join(ROOT,"UI","js","pages","notes_pro_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
let seed=Number(process.env.LOYA_FUZZ_SEED||4004)
function random(){seed=(seed*1103515245+12345)%2147483648;return seed/2147483648}
function pick(list){return list[Math.floor(random()*list.length)]}
const SLOW_MS=5000
const pieces=["[[","]]","|","Note","Fake note","<img src=x onerror=alert(1)>","\"","'","javascript:alert(1)","[x](","(javascript:alert(1))","(https://example.com/a)",")","`","*","_","~~","\n","# ","> ","- ","1. ","&","<script>","</script>","notelink:","‮","<https://example.com>","https://example.com/x","mailto:test@example.com","data:text/html,x","vbscript:x"," ","\t"]
const safeHref=/^(?:https?:|mailto:|notelink:|#)/i
let worst=0
for(let round=0;round<3000;round++){
let text=""
const count=1+Math.floor(random()*30)
for(let index=0;index<count;index++)text+=pick(pieces)
let html=""
const started=Date.now()
try{html=LoyaMarkdown.toHtml(text)}catch(error){check("markdown never throws: "+JSON.stringify(text),false,String(error));continue}
worst=Math.max(worst,Date.now()-started)
const tags=html.match(/<[a-zA-Z][^>]*>/g)||[]
const handler=tags.find((tag)=>/(?:^|[\s"'\/])on[a-z]+\s*=/i.test(tag))
if(handler)check("markdown tags carry no handler: "+JSON.stringify(text),false,handler)
const scriptTag=/<script|<iframe|<object|<embed|<svg/i.test(html)
if(scriptTag)check("markdown emits no script capable element: "+JSON.stringify(text),false,html)
const hrefs=(html.match(/href="([^"]*)"/g)||[]).map((value)=>value.slice(6,-1).replace(/&amp;/g,"&"))
const badHref=hrefs.find((value)=>!safeHref.test(value))
if(badHref)check("markdown links stay on safe schemes: "+JSON.stringify(text),false,badHref)
}
check("random markdown renders quickly",worst<SLOW_MS,worst+" ms")
const longInputs={"open brackets":"[".repeat(200000),"wiki opens":"[[".repeat(100000),"link opens":"[x](".repeat(50000),"code ticks":"`a".repeat(100000),"bold":"**a".repeat(100000),"italic":"_a ".repeat(100000),"strike":"~~a".repeat(100000),"heading spaces":"# a"+" ".repeat(200000)+"x","heading hashes":"# "+"# ".repeat(100000)+"x","list":"- "+" ".repeat(200000)+"x","autolinks":"https://".repeat(50000),"angle links":"<https://".repeat(50000)}
Object.keys(longInputs).forEach((name)=>{
const started=Date.now()
LoyaMarkdown.toHtml(longInputs[name])
const took=Date.now()-started
check("long markdown input is linear: "+name,took<SLOW_MS,took+" ms")
})
const wikiNames=["Fake note","a|b","x]]y","<b>t</b>","‮evil","   ","T1059"]
wikiNames.forEach((name)=>{
const html=LoyaMarkdown.toHtml("see [["+name+"]]")
check("wiki link label is escaped: "+JSON.stringify(name),!/<b>t<\/b>/.test(html)&&!/onerror/i.test(html))
})
const urlCases=["javascript:alert(1)"," javascript:alert(1)","java\u0000script:alert(1)","JaVaScRiPt:alert(1)","vbscript:x","data:text/html,x","file://attacker.example/x","https://example.com/","notelink:abc","mailto:test@example.com"]
urlCases.forEach((value)=>{
const kept=NotesPro.sanUrl(value,"href")
const allowed=/^(?:https?:|mailto:|notelink:)/i.test(value)
check("note href filter: "+JSON.stringify(value),allowed?kept!==null:kept===null,String(kept))
})
console.log("parser_fuzz: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
