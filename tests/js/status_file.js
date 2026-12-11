const fs=require("fs")
const vm=require("vm")
const crypto=require("crypto")
const [,,file,password,expectFile]=process.argv
if(!file){console.log("status_file: 0 passed, 0 failed (needs the file made by tests/test_status_file.py)");process.exit(0)}
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const page=fs.readFileSync(file,"utf8")
const expect=JSON.parse(fs.readFileSync(expectFile,"utf8"))
const scripts=[...page.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)]
const style=/<style>([\s\S]*?)<\/style>/.exec(page)[1]
const dataText=scripts.find((match)=>/application\/json/.test(match[1]))[2]
const code=scripts.find((match)=>!/application\/json/.test(match[1]))[2]
const policy=/http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(page)[1]
const hash=(text)=>"sha256-"+crypto.createHash("sha256").update(text,"utf8").digest("base64")
check("policy: nothing loads from outside and only the two inline blocks may run",/default-src 'none'/.test(policy)&&policy.indexOf("'"+hash(code)+"'")>=0&&policy.indexOf("'"+hash(style)+"'")>=0&&!/unsafe/.test(policy),policy)
check("file: one script, one style, no outside resource",scripts.length===2&&!/<link|<img|<iframe|src=|href=|url\(|@import|https?:\/\//i.test(page))
check("viewer: no HTML from strings, no storage, no network",!/innerHTML|outerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage|fetch\(|XMLHttpRequest|WebSocket|eval\(|Function\(/.test(code))
expect.hidden.forEach((secret)=>check("file: plain text does not hold "+JSON.stringify(secret).slice(0,30),page.indexOf(secret)<0))
class FakeNode{
constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.listeners={};this.hidden=false;this.value="";this.own="";this.className="";this.disabled=false}
get textContent(){return this.own+this.children.map((child)=>child.textContent).join("")}
set textContent(value){this.own=String(value);this.children=[]}
appendChild(child){child.parent=this;this.children.push(child);return child}
append(...nodes){nodes.forEach((node)=>this.appendChild(node instanceof FakeNode?node:Object.assign(new FakeNode("#text"),{own:String(node)})))}
setAttribute(name,value){this.attributes[name]=String(value)}
addEventListener(name,handler){this.listeners[name]=handler}
focus(){}
all(){return this.children.reduce((list,child)=>list.concat(child,child.all()),[])}
simple(part){return part[0]==="."?this.className.split(" ").indexOf(part.slice(1))>=0:this.tagName===part}
inside(part){for(let node=this.parent;node;node=node.parent)if(node.simple(part))return true;return false}
matches(selector){return selector.split(",").some((choice)=>{const parts=choice.trim().split(/[\s+>]+/);return this.simple(parts[parts.length-1])&&(choice.indexOf("+")>=0||parts.slice(0,-1).every((part)=>this.inside(part)))})}
querySelectorAll(selector){return this.all().filter((node)=>node.matches(selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
}
const ids={lockView:new FakeNode("main"),statusView:new FakeNode("main"),lockForm:new FakeNode("form"),lockPassword:new FakeNode("input"),lockButton:new FakeNode("button"),lockMessage:new FakeNode("p"),statusData:Object.assign(new FakeNode("script"),{own:dataText})}
ids.statusView.hidden=true
const document={getElementById:(id)=>ids[id],createElement:(tag)=>new FakeNode(tag)}
const context={document,window:{crypto:crypto.webcrypto,print(){}},crypto:crypto.webcrypto,atob,TextEncoder,TextDecoder,Uint8Array,JSON,Number,Math,Object,Array,String,Error,Promise,isFinite,Node:FakeNode}
vm.runInNewContext(code,context)
const submit=async(value)=>{ids.lockPassword.value=value;await ids.lockForm.listeners.submit({preventDefault(){}})}
;(async()=>{
await submit(password+"x")
check("wrong password: stays locked with a message and shows nothing",ids.statusView.hidden===true&&ids.statusView.children.length===0&&/Wrong password/.test(ids.lockMessage.textContent),ids.lockMessage.textContent)
check("wrong password: the field is cleared",ids.lockPassword.value==="")
const tampered=JSON.parse(dataText)
tampered.data=tampered.data.slice(0,-8)+(tampered.data.slice(-8,-7)==="A"?"B":"A")+tampered.data.slice(-7)
ids.statusData.own=JSON.stringify(tampered)
await submit(password)
check("tampered data: refused",ids.statusView.hidden===true&&/Wrong password, or the file is damaged/.test(ids.lockMessage.textContent))
ids.statusData.own=dataText
await submit(password)
const shown=ids.statusView.textContent
check("right password: the status opens",ids.statusView.hidden===false&&ids.lockView.hidden===true&&ids.lockMessage.textContent==="",ids.lockMessage.textContent)
expect.shown.forEach((value)=>check("opened: shows "+JSON.stringify(value).slice(0,40),shown.indexOf(value)>=0))
expect.never.forEach((value)=>check("opened: never shows "+JSON.stringify(value).slice(0,40),shown.indexOf(value)<0))
check("opened: hostile text stays text",ids.statusView.all().every((node)=>["img","script","iframe","a"].indexOf(node.tagName)<0))
check("opened: one row per finding",ids.statusView.querySelectorAll("tr").filter((row)=>row.dataset.search!==undefined).length===expect.rows,String(ids.statusView.querySelectorAll("tr").length))
const search=ids.statusView.querySelector(".search")
search.value=expect.search.query
search.listeners.input()
check("opened: search hides the other rows",ids.statusView.querySelectorAll("tr").filter((row)=>row.dataset.search!==undefined&&!row.hidden).length===expect.search.rows)
const lock=ids.statusView.querySelectorAll(".tool").find((node)=>node.textContent==="Lock")
lock.listeners.click()
check("lock: clears the page again",ids.statusView.hidden===true&&ids.statusView.children.length===0&&ids.lockView.hidden===false)
const direct=JSON.parse(dataText)
const key=crypto.pbkdf2Sync(password,Buffer.from(direct.salt,"base64"),direct.iterations,32,"sha256")
const sealed=Buffer.from(direct.data,"base64")
const decipher=crypto.createDecipheriv("aes-256-gcm",key,Buffer.from(direct.iv,"base64"))
decipher.setAAD(Buffer.from(direct.aad,"base64"))
decipher.setAuthTag(sealed.subarray(sealed.length-16))
const plain=JSON.parse(Buffer.concat([decipher.update(sealed.subarray(0,sealed.length-16)),decipher.final()]).toString("utf8"))
check("envelope: AES-256-GCM with PBKDF2-SHA256, a high count, fresh salt and IV",direct.iterations>=600000&&Buffer.from(direct.salt,"base64").length===16&&Buffer.from(direct.iv,"base64").length===12&&plain.total===expect.rows)
console.log("status file: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("  FAIL  runner  ->  "+(error&&error.stack||error));console.log("status file: "+passed+" passed, 1 failed");process.exit(1)})
