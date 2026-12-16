const fs=require("fs")
const path=require("path")
const rootDirectory=path.join(__dirname,"..","..")
const sourcePath=path.join(rootDirectory,"UI","js","components","session-replay.js")
const replay=require(sourcePath)
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),actual)}
const frames=[{time:0,kind:"cmd",text:"$ id\n"},{time:0.333,kind:"out",text:"uid=1000(kali)\n"},{time:0.667,kind:"exit",text:"[exit 0, 0.4s]\n"},{time:12,kind:"mark",text:"-- lunch --\n"},{time:30,kind:"cmd",text:"$ false\n"},{time:31,kind:"exit",text:"[exit 1]\n"}]
const recording={frames,markers:[{time:0,end:0.667,command:"id",code:0,frame:0},{time:30,end:31,command:"false",code:1,frame:4}]}
eq("clock minutes and seconds",[replay.clock(0),replay.clock(9.9),replay.clock(75),replay.clock(3723)],["0:00","0:09","1:15","1:02:03"])
eq("clock never goes negative",[replay.clock(-4),replay.clock(undefined),replay.clock("x")],["0:00","0:00","0:00"])
eq("speeds run from half to eight times",replay.speeds,[0.5,1,2,4,8])
eq("speed labels",replay.speeds.map(replay.speedLabel),["0.5x","1x","2x","4x","8x"])
eq("next speed stays inside the list",[replay.nextSpeed(1,1),replay.nextSpeed(8,1),replay.nextSpeed(0.5,-1),replay.nextSpeed(3,1)],[2,8,0.5,2])
eq("idle limit is two seconds",replay.idleLimit,2)
const real=replay.plan(frames,false)
eq("plan without skipping keeps real times",real.times,[0,0.333,0.667,12,30,31])
eq("plan total has a short tail",real.total,31.5)
eq("plan without skipping skips nothing",real.skipped,0)
const fast=replay.plan(frames,true)
eq("plan caps gaps over two seconds",fast.times,[0,0.333,0.667,2.667,4.667,5.667])
eq("plan reports the skipped time",fast.skipped,25.333)
eq("plan total follows the capped times",fast.total,6.167)
eq("plan keeps gaps of two seconds or less",replay.plan([{time:0},{time:2},{time:3.5}],true).times,[0,2,3.5])
eq("plan never goes backwards",replay.plan([{time:5},{time:3},{time:6}],false).times,[5,5,6])
eq("plan of nothing",replay.plan([],true),{times:[],total:0.5,skipped:0})
eq("count at a time",[replay.countAt(real.times,-1),replay.countAt(real.times,0),replay.countAt(real.times,0.5),replay.countAt(real.times,12),replay.countAt(real.times,99)],[0,1,2,4,6])
eq("map a real time into the capped plan",[replay.mapTime(frames,fast,0.667),replay.mapTime(frames,fast,31),replay.mapTime(frames,fast,5)],[0.667,5.667,2.667])
eq("map before the first frame",replay.mapTime([{time:4}],replay.plan([{time:4}],false),1),0)
const markers=replay.markerView(recording,real)
eq("marker states follow the exit code",markers.map((marker)=>marker.state),["ok","fail"])
eq("marker positions are percentages of the plan",markers.map((marker)=>[marker.left,marker.width]),[[0,2.12],[95.24,3.17]])
check("marker label names the command and exit",markers[1].label==="false (exit 1, at 0:30)",markers[1].label)
const cappedMarkers=replay.markerView(recording,fast)
eq("markers move with the capped plan",cappedMarkers.map((marker)=>marker.time),[0,4.667])
eq("an open command and a missing code",replay.markerView({frames,markers:[{time:0,end:null,command:"sleep",code:null,frame:0},{time:30,end:31,command:"x",code:null,frame:4},{time:0,end:1,command:"gone",code:0,frame:99}]},real).map((marker)=>marker.state),["open","unknown"])
const hits=replay.search(frames,"EXIT")
eq("search is case blind and finds each occurrence",hits,[{frame:2,start:1,length:4},{frame:5,start:1,length:4}])
eq("search finds two hits in one frame",replay.search([{text:"aXa aXa"}],"axa").map((hit)=>hit.start),[0,4])
eq("an empty query finds nothing",replay.search(frames,""),[])
eq("pieces split text around hits",replay.pieces("[exit 1]\n",[{frame:5,start:1,length:4}]).map((piece)=>[piece.text,!!piece.hit]),[["[",false],["exit",true],[" 1]\n",false]])
eq("pieces of text without hits",replay.pieces("plain",[]).map((piece)=>piece.text),["plain"])
eq("transcript joins every frame",replay.transcript(frames),"$ id\nuid=1000(kali)\n[exit 0, 0.4s]\n-- lunch --\n$ false\n[exit 1]\n")
eq("step advances by speed and stops at the end",[replay.step(1,500,2,10),replay.step(9.9,1000,8,10),replay.step(3,-50,1,10)],[2,10,3])
const source=fs.readFileSync(sourcePath,"utf8")
check("the player makes no network request",!/fetch\(|XMLHttpRequest|WebSocket|https?:\/\/|importScripts/.test(source))
check("the player reads the replay and exports through the evidence bridge",source.includes('bridgeCall("evidence.replay"')&&source.includes('bridgeCall("evidence.export_cast"'))
check("the player writes text nodes, never markup",!/innerHTML|insertAdjacentHTML|outerHTML/.test(source))
check("the player slows its timer for reduced motion",source.includes('getAttribute("data-motion")==="reduce"'))
check("the source has no comments or blank lines",!/^\s*$/m.test(source.trimEnd())&&!/^\s*\/\//m.test(source))
const viewer=fs.readFileSync(path.join(rootDirectory,"UI","js","components","report-evidence.js"),"utf8")
check("the evidence viewer offers Replay and Export .cast on stopped recordings",viewer.includes('if(!live&&ev.kind==="recording"&&window.SessionReplay){')&&viewer.includes('revButton("Replay"')&&viewer.includes('revButton("Export .cast"'))
const page=fs.readFileSync(path.join(rootDirectory,"UI","windows","main.html"),"utf8")
const links=page.match(/<link rel="stylesheet" href="[^"]+">/g)||[]
check("the page loads the player script after the evidence viewer",page.indexOf("js/components/session-replay.js")>page.indexOf("js/components/report-evidence.js")&&page.indexOf("js/components/report-evidence.js")>0)
check("the page loads the player sheet",links.some((link)=>link.includes("css/session-replay.css")))
check("glass.css stays the last sheet",links[links.length-1].includes("css/glass.css"),links[links.length-1])
const sheet=fs.readFileSync(path.join(rootDirectory,"UI","css","session-replay.css"),"utf8")
check("the sheet has one rule per line and no remote url",sheet.trimEnd().split("\n").every((line)=>/^(@media [^{]+\{)?[^{}]+\{[^{}]+\}\}?$/.test(line))&&!/url\(|@import/.test(sheet))
check("the sheet honours Motion: Reduce",sheet.includes('html[data-motion="reduce"]'))
class StubNode{
constructor(tag){this.tagName=String(tag).toUpperCase();this.childNodes=[];this.parentNode=null;this.attributes={};this.listeners={};this.className="";this.ownText="";this.value="";this.type="";this.disabled=false;this.checked=false;this.scrollTop=0;this.scrollHeight=500;this.scrolled=0;const owner=this;this.style={values:{},setProperty(name,value){this.values[name]=value}};this.classList={toggle(name,on){const list=owner.className.split(" ").filter((item)=>item&&item!==name);if(on)list.push(name);owner.className=list.join(" ")},contains(name){return owner.className.split(" ").includes(name)}}}
get textContent(){return this.ownText+this.childNodes.map((child)=>child.textContent).join("")}
set textContent(value){this.childNodes.forEach((child)=>{child.parentNode=null});this.childNodes=[];this.ownText=String(value)}
get lastChild(){return this.childNodes[this.childNodes.length-1]||null}
appendChild(child){if(child.tagName==="#FRAGMENT"){child.childNodes.splice(0).forEach((inner)=>this.appendChild(inner));return child}child.parentNode=this;this.childNodes.push(child);return child}
removeChild(child){this.childNodes.splice(this.childNodes.indexOf(child),1);child.parentNode=null;return child}
remove(){if(this.parentNode)this.parentNode.removeChild(this)}
setAttribute(name,value){this.attributes[name]=String(value)}
getAttribute(name){return name in this.attributes?this.attributes[name]:null}
addEventListener(name,handler){(this.listeners[name]=this.listeners[name]||[]).push(handler)}
fire(name,event){(this.listeners[name]||[]).forEach((handler)=>handler(event||{target:this}))}
focus(){stubDocument.activeElement=this}
contains(node){for(let current=node;current;current=current.parentNode)if(current===this)return true;return false}
scrollIntoView(){this.scrolled++}
find(className){const found=[];const walk=(node)=>{if(node.className&&node.className.split(" ").includes(className))found.push(node);node.childNodes.forEach(walk)};walk(this);return found}
querySelector(selector){return this.find(selector.replace(/^\./,""))[0]||null}
}
const stubDocument={body:new StubNode("body"),documentElement:new StubNode("html"),activeElement:null,createElement:(tag)=>new StubNode(tag),createTextNode:(text)=>{const node=new StubNode("#text");node.ownText=String(text);return node},createDocumentFragment:()=>new StubNode("#fragment"),querySelector:(selector)=>stubDocument.body.querySelector(selector),contains:(node)=>stubDocument.body.contains(node)}
const windowListeners={}
const toasts=[]
const bridgeCalls=[]
const copied=[]
let timerCallback=null
let clockNow=0
const sandbox={document:stubDocument,navigator:{clipboard:{writeText:(text)=>{copied.push(text);return Promise.resolve()}}},performance:{now:()=>clockNow},setInterval:(callback)=>{timerCallback=callback;return 1},clearInterval:()=>{timerCallback=null},showToast:(message,type)=>toasts.push([message,type]),bridgeCall:(name,args)=>{bridgeCalls.push([name,args]);return Promise.resolve(name==="evidence.replay"?Object.assign({id:7,title:"Session recording - bash 1",started_at:"2026-11-23T10:00:00+00:00",shell:"bash",target:"web01",redacted:true},recording):{path:"C:/out/session.cast",count:8})},addEventListener:(name,handler)=>{windowListeners[name]=handler},removeEventListener:(name)=>{delete windowListeners[name]}}
sandbox.window=sandbox
require("vm").runInNewContext(source,sandbox,{filename:sourcePath})
async function domChecks(){
const opener=new StubNode("button")
stubDocument.body.appendChild(opener)
opener.focus()
const handle=await sandbox.SessionReplay.open(7)
eq("open asks the bridge for the replay",bridgeCalls[0],["evidence.replay",[7]])
const card=handle.element
const screen=card.find("srp-screen")[0],range=card.find("srp-range")[0],play=card.find("srp-play")[0],clock=card.find("srp-clock")[0]
eq("the dialog is modal and labelled",[card.getAttribute("role"),card.getAttribute("aria-modal")],["dialog","true"])
eq("the first frame shows at the start",screen.textContent,"$ id\n")
eq("the clock starts with idle gaps skipped",clock.textContent,"0:00 / 0:06")
check("the info line says secrets are redacted",card.find("srp-info")[0].textContent.includes("secrets redacted"))
eq("job markers are drawn with their state",card.find("srp-marker").map((marker)=>marker.className),["srp-marker srp-marker-ok","srp-marker srp-marker-fail"])
check("a marker is placed by percent",card.find("srp-marker")[1].style.values.left==="75.68%",card.find("srp-marker")[1].style.values)
eq("focus moves to the play button",stubDocument.activeElement===play,true)
play.fire("click")
eq("play starts the timer",[play.textContent,typeof timerCallback],["Pause","function"])
clockNow=1000
timerCallback()
eq("one second in shows the first command and its result",screen.textContent,"$ id\nuid=1000(kali)\n[exit 0, 0.4s]\n")
card.find("srp-speed")[4].fire("click")
eq("the chosen speed is marked",card.find("srp-speed").map((button)=>button.getAttribute("aria-pressed")),["false","false","false","false","true"])
clockNow=2000
timerCallback()
eq("eight times speed reaches the end and stops",[screen.textContent===replay.transcript(frames),play.textContent,timerCallback],[true,"Replay",null])
range.value="0"
range.fire("input")
eq("scrubbing back removes later frames",screen.textContent,"$ id\n")
const idleBox=card.find("srp-idle-box")[0]
idleBox.checked=false
idleBox.fire("change")
eq("turning skip idle off restores the real length",[clock.textContent,range.max],["0:00 / 0:31","31500"])
card.find("srp-marker")[1].fire("click")
eq("a marker jumps to its command",[screen.textContent.endsWith("$ false\n"),clock.textContent],[true,"0:30 / 0:31"])
range.value="0"
range.fire("input")
const search=card.find("srp-search-input")[0]
search.value="exit"
search.fire("input")
eq("search jumps to the first match and counts",[card.find("srp-search-count")[0].textContent,card.find("srp-hit").length,card.find("srp-hit-current").length,card.find("srp-hit-current")[0].scrolled],["1 of 2",1,1,1])
card.find("srp-small")[1].fire("click")
eq("next goes to the second match",[card.find("srp-search-count")[0].textContent,card.find("srp-hit").length,screen.textContent===replay.transcript(frames)],["2 of 2",2,true])
search.value="nothing here"
search.fire("input")
eq("no match is said plainly",[card.find("srp-search-count")[0].textContent,card.find("srp-hit").length],["No matches",0])
card.find("rpt-ev-btn").find((button)=>button.textContent==="Copy transcript").fire("click")
await Promise.resolve()
eq("copy takes the whole transcript",copied,[replay.transcript(frames)])
card.find("rpt-ev-btn").find((button)=>button.textContent==="Export .cast").fire("click")
await Promise.resolve();await Promise.resolve();await Promise.resolve()
eq("export goes through the bridge with the evidence id",bridgeCalls[bridgeCalls.length-1],["evidence.export_cast",[7]])
check("export tells where the file went",toasts.some((toast)=>toast[0]==="Exported the recording to C:/out/session.cast"),toasts)
let stopped=0
windowListeners.keydown({key:" ",target:screen,preventDefault(){}})
eq("space plays",play.textContent,"Pause")
windowListeners.keydown({key:"Escape",target:screen,preventDefault(){},stopPropagation(){stopped++}})
eq("escape closes the player, stops the timer and keeps the event from the viewer below",[stubDocument.body.find("srp-overlay").length,timerCallback,stopped,"keydown" in windowListeners],[0,null,1,false])
eq("focus returns to the opener",stubDocument.activeElement===opener,true)
}
domChecks().catch((error)=>{failed++;console.log("FAIL: dom checks threw - "+(error&&error.stack||error))}).then(()=>{
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
