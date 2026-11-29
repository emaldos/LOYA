const fs=require("fs")
const path=require("path")
const childProcess=require("child_process")
const ROOT=path.resolve(__dirname,"..","..")
const FILE=path.join(ROOT,"UI","js","components","elements.js")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const CASES=JSON.parse(read("tests","fixtures","element_cases.json"))
const E=require(FILE)
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const MARKS={element:"",forced:"=",ignored:"!"}
check("cases: at least 120",CASES.parse.length>=120,String(CASES.parse.length))
CASES.parse.forEach((item)=>{
const spans=E.parse(item.text)
eq("parse "+item.text,spans.map((span)=>MARKS[span.kind]+span.key),item.spans)
check("offsets "+item.text,spans.every((span)=>item.text.slice(span.start,span.end)==="{"+MARKS[span.kind]+span.key+"}"))
eq("fill "+item.text,E.fill(item.text,(key)=>"<"+key+">"),item.filled)
eq("plain "+item.text,E.plain(item.text),item.sent)
eq("fill without values "+item.text,E.fill(item.text,()=>undefined),item.sent)
eq("a null value is no value "+item.text,E.fill(item.text,()=>null),item.sent)
eq("keys "+item.text,E.keys(item.text),item.spans.filter((span)=>span[0]!=="!").map((span)=>span.replace(/^=/,"")))
spans.forEach((span)=>{
const once=E.toggle(item.text,span.start)
const now=E.parse(once).find((other)=>other.start===span.start)
eq("resolve: a word that is also a missing element is not listed as ignored "+item.text,E.resolve(item.text,{}).ignored.filter((word)=>E.keys(item.text).includes(word)),[])
check("toggle switches "+item.text,span.kind==="ignored"?!!now&&now.kind!=="ignored":!now||now.kind==="ignored",once)
eq("toggle sends the same text without values "+item.text,E.plain(once),item.sent)
})
})
CASES.literal.forEach((item)=>{
eq("literal "+item.text,E.literal(item.text),item.escaped)
eq("plain undoes literal "+item.text,E.plain(item.escaped),item.text)
eq("literal: nothing in it is ignored or forced "+item.text,E.parse(item.escaped).filter((span)=>span.kind!=="element"),[])
})
CASES.lookalikes.forEach((item)=>{
eq("looks like an element "+item.text,E.lookalikes(item.text,item.names),item.found)
eq("resolve tells the same "+item.text,E.resolve(item.text,{},item.names).lookalikes,item.found)
eq("without names nothing looks like one "+item.text,[E.lookalikes(item.text,[]),E.lookalikes(item.text),E.resolve(item.text,{}).lookalikes],[[],[],[]])
})
eq("the warning",[E.lookalikeText(["{ IPv4 }","{u}"]),E.lookalikeText([]),E.lookalikeText()],["Looks like an element but is sent as text: { IPv4 }, {u}. Use Element in the command to fill it.","",""])
CASES.parse.forEach((item)=>{
eq("plain undoes literal "+item.text,E.plain(E.literal(item.text)),item.text)
eq("plain undoes literal twice "+item.text,E.plain(E.plain(E.literal(E.literal(item.text)))),item.text)
const loose=E.tokens(item.text).filter((span)=>span.kind==="literal")
check("a literal loses exactly one character "+item.text,loose.every((span)=>item.text.slice(span.start,span.end)==="{!"+span.key+"}"))
eq("tokens without the literals are parse "+item.text,E.tokens(item.text).filter((span)=>span.kind!=="literal"),E.parse(item.text))
})
eq("resolve: a literal is not missing, not open, not ignored",E.resolve("{!!a} {!=b} {a}",{A:"{!!x}"}),{text:"{!a} {=b} {!!x}",missing:[],open:[],ignored:[],lookalikes:[]})
CASES.toggle.forEach((item)=>eq("toggle "+item.text,E.toggle(item.text,item.start),item.toggled))
CASES.force.forEach((item)=>{
const got=E.force(item.text,item.start,item.end)
eq("force "+item.text+" "+item.start,got,{text:item.forced,count:item.count,refused:item.refused})
eq("force again changes nothing "+item.text,E.force(got.text,0,got.text.length).text,E.force(E.force(got.text,0,got.text.length).text,0,1e9).text)
})
CASES.explain.forEach((item)=>eq("explain "+item.text,E.explain(item.text).map((brace)=>[brace.key,brace.number,brace.kind,brace.code]),item.items))
CASES.parse.forEach((item)=>{
const braces=E.explain(item.text)
eq("explain agrees with parse "+item.text,braces.filter((brace)=>brace.kind!=="plain").map((brace)=>MARKS[brace.kind]+brace.key),item.spans)
check("explain gives a reason for every plain one, and only for those "+item.text,braces.every((brace)=>(brace.kind==="plain")===(brace.reason!=="")&&item.text[brace.start]==="{"&&item.text[brace.end-1]==="}"))
E.parse(item.text).forEach((span)=>{
const before=braces.find((brace)=>brace.start===span.start)
const after=E.explain(E.toggle(item.text,span.start)).find((brace)=>brace.start===span.start)
check("the number of an occurrence survives a toggle "+item.text,before.number===after.number&&before.key===after.key)
})
})
eq("resolve: text, what is missing and where it stands",E.resolve("{a} {!b} {B} {=c} {a}",{A:"1",c:""}),{text:"1 {b} {B} {c} 1",missing:["B","c"],open:[{start:6,end:9,key:"B"},{start:10,end:13,key:"c"}],ignored:["b"],lookalikes:[]})
const HOSTILE_VALUES=["{x}","{!x}","{=x}","}","{","{{","}}","\"","$","{IPv4}"]
CASES.parse.forEach((item)=>HOSTILE_VALUES.forEach((value)=>{
let calls=0
const filled=E.fill(item.text,()=>{calls++;return value})
const parts=E.tokens(item.text),filledIn=(span)=>span.kind==="element"||span.kind==="forced"
let expected="",last=0
parts.forEach((span)=>{expected+=item.text.slice(last,span.start)+(filledIn(span)?value:"{"+span.key+"}");last=span.end})
expected+=item.text.slice(last)
check("a value is never read again: "+value+" in "+item.text,filled===expected&&calls===parts.filter(filledIn).length)
}))
check("an empty value is a value",E.fill("a{IPv4}b",()=>"")==="ab")
check("zero is a value",E.fill("{Port}",()=>0)==="0")
eq("missing: each key once, in order",E.missing("{b} {a} {b} {!c} {=d} {e}",(key)=>key==="e"?"":undefined),["b","a","d"])
eq("no text",[E.parse(undefined),E.parse(null),E.fill(null,()=>"x"),E.plain(undefined),E.toggle(null,0),E.keys(""),E.force(null,0,5)],[[],[],"","","",[],{text:"",count:0,refused:[]}])
eq("a number is text",E.plain(12),"12")
const HOSTILE='const E=require(process.argv[1]);const n=1000000;["{","}","${","{{","}}","{!a","{=a","{a ","{\\"","{a}","{{a}}","{=a}","${a","{{a}","{ {a} }","{a:{b}","{!a}}","{{!a}}","{!!a}","{!!!!!!!!","{!=a}","{a:          {b}}"," ".repeat(999)+"{{b}","{"+"a".repeat(64)].forEach((unit)=>{const text=unit.repeat(Math.floor(n/unit.length));E.parse(text);E.fill(text,()=>"x");E.plain(text);E.literal(text);E.lookalikes(text,["a"]);E.toggle(text,0);E.force(text,0,text.length);E.explain(text)});console.log("done")'
const child=childProcess.spawnSync(process.execPath,["-e",HOSTILE,FILE],{encoding:"utf8",timeout:300000})
check("hostile input of 1 MB finishes",child.stdout.trim()==="done",(child.stderr||String(child.error||"")).slice(0,200))
;[["main.html",read("UI","windows","main.html")],["mini.html",read("UI","windows","mini.html")]].forEach(([name,html])=>{
const scripts=Array.from(html.matchAll(/<script src="([^"]+)"/g),(match)=>match[1])
const at=scripts.indexOf("../js/components/elements.js")
check(name+": elements.js is loaded once, before the scripts that use it",at>=0&&scripts.lastIndexOf("../js/components/elements.js")===at&&scripts.every((src,index)=>index>at||!/terminal|action-chains|card\.js|flow|notes|commands|snippets|mini/.test(src)),scripts.slice(0,at+1).join())
})
check("files: LF only",[read("UI","js","components","elements.js"),read("Cores","elements.py"),read("tests","fixtures","element_cases.json"),fs.readFileSync(__filename,"utf8")].every((text)=>!text.includes("\r")))
console.log("elements: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
