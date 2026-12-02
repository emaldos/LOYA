const fs=require("fs")
const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const read=(name)=>fs.readFileSync(path.join(ROOT,"UI",name),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
const calls=[],present={}
let page="commands",locked=false,confirmOpen=false,notes={7:{id:7}},shown=true,loot=true,bridgeReady=true,pollAnswer={notices:[]}
const polls=[]
function element(tag){
const el={tag,children:[],listeners:{},dataset:{},attributes:{},className:"",title:"",disabled:false,textContent:"",
classList:{add(){},remove(){},toggle(){},contains(){return false}},
append(...items){el.children.push(...items)},appendChild(item){el.children.push(item)},setAttribute(name,value){el.attributes[name]=value},
addEventListener(type,run){(el.listeners[type]=el.listeners[type]||[]).push(run)},focus(){},remove(){el.removed=true},
querySelector(selector){return el.parts[selector]=el.parts[selector]||Object.assign(element("part"),{firstElementChild:element("i")})},parts:{}}
return el
}
const body=element("body")
const document={
body,activeElement:null,contains:()=>true,createElement:element,addEventListener(){},removeEventListener(){},
getElementById(id){
if(id==="lockOverlay")return {classList:{contains:()=>!locked}}
return present[id]||null
},
querySelector(selector){
if(selector===".page.active")return {dataset:{page}}
if(selector.includes(".confirm-overlay"))return confirmOpen?element("div"):null
return null
}
}
const world={document,window:{innerWidth:1200,Reporting:{open:(id)=>calls.push("report "+id)}},navigator:{},setTimeout:()=>0,clearTimeout(){},requestAnimationFrame(){},
bridgeCall:(name,args)=>{if(name==="alerts.poll"){polls.push(args);return pollAnswer instanceof Error?Promise.reject(pollAnswer):Promise.resolve(pollAnswer)}return notes[args[0]]?Promise.resolve(notes[args[0]]):Promise.reject(new Error("no such note"))},
bridgeResolve:(name)=>bridgeReady&&name==="alerts.poll"?{fn:()=>null}:null,
LoyaProjects:{open:(id,tab)=>{calls.push("project "+id+(tab?" "+tab:""));return Promise.resolve()}},
chainsSetTab:(tab)=>calls.push("chains tab "+tab),chhOpenRun:(id)=>{calls.push("run "+id);return Promise.resolve()},
goToPage:(name)=>{calls.push("page "+name);return Promise.resolve()},notesOpen:(id)=>calls.push("note "+id),
tgtSwitchTab:(tab)=>calls.push("tab "+tab),tgtRefreshTargets:()=>Promise.resolve(),tgtShowTarget:(id)=>{calls.push("target "+id);return shown},tgtShowTargetNamed:(name)=>{calls.push("named "+name);return shown},
tgtLootRefresh:()=>Promise.resolve(),tgtLootShowItem:(id)=>{calls.push("loot "+id);return loot},
termState:{jobsOpen:false},termPaletteAction:(run)=>run(),termToggleJobsDrawer:()=>calls.push("jobs"),aiState:{open:false},aiOpenPanel:()=>calls.push("ai"),confirmTrapKey(){}}
const names=Object.keys(world)
const T=new Function(...names,read("js/components/toast.js")+"\n"+read("js/components/notifications.js")+"\nreturn {showToast,toastAddHistory,toastActivate,toastRowHtml,toastRemove,toastCanGo,LoyaNotify,list:()=>toastHistory,clear:()=>{toastHistory=[]}}")(...names.map((name)=>world[name]))
const cards=()=>body.children.filter((el)=>String(el.className).includes("ntf-overlay"))
const lastCard=()=>{const overlay=cards().pop();return overlay?overlay.children[0]:null}
const cardText=(part)=>lastCard().querySelector(".ntf-"+part).textContent
const wait=()=>new Promise((resolve)=>setImmediate(()=>setImmediate(()=>setImmediate(resolve))))
async function activate(entry){calls.length=0;T.toastActivate(entry);await wait();return calls.join(", ")}
async function main(){
const plain=T.toastAddHistory("Copied command","")
check("the page is kept with the entry",plain.page==="commands"&&plain.type==="info")
let before=cards().length
check("a click on an entry without a place goes nowhere",await activate(plain)==="")
check("and opens its card",cards().length===before+1&&cardText("message")==="Copied command")
T.LoyaNotify.close()
check("same text again within seconds is counted, not repeated",T.toastAddHistory("Copied command","").count===2&&T.list().length===1)
check("another kind is its own entry",T.toastAddHistory("Copied command","error")!==plain&&T.list().length===2)
const places=[[{kind:"note",id:7,name:"Recon"},"page notes, note 7",'Open note "Recon"'],[{kind:"target",id:"t1",name:"web"},"page targets, tab targets, target t1",'Open target "web"'],[{kind:"target",name:"db"},"page targets, tab targets, named db",'Open target "db"'],[{kind:"loot",id:3},"page targets, tab loot, loot 3","Open the loot list"],[{kind:"loot"},"page targets, tab loot","Open the loot list"],[{kind:"jobs"},"jobs","Open the jobs"],[{kind:"ai"},"ai","Open the AI chat"],[{kind:"report",id:4},"report 4","Open the report"],[{kind:"page",page:"archive"},"page archive","Go to Archive"]]
for(const [place,went,label] of places){
const entry=T.toastAddHistory("event "+label+went,"",null,place)
before=cards().length
const got=await activate(entry)
check("a click goes to "+went,got===went,got)
check("without a card: "+went,cards().length===before)
check("label: "+label,T.LoyaNotify.label(place)===label,T.LoyaNotify.label(place))
check("the row shows the label",T.toastRowHtml(entry).includes(label.replace(/"/g,"&quot;"))&&T.toastRowHtml(entry).includes("data-info"))
}
let ran=0
const custom=T.toastAddHistory("CVE","",()=>{ran++})
await activate(custom)
check("an entry with its own action runs it",ran===1)
for(const place of [null,undefined,"note",{},{kind:"constructor"},{kind:"__proto__"},{kind:"note"},{kind:"target"},{kind:"report"},{kind:"page",page:"constructor"},{kind:"page",page:"nothing"}])check("not a place: "+JSON.stringify(place),!T.LoyaNotify.known(place)&&T.LoyaNotify.label(place)==="")
notes={}
const gone=T.toastAddHistory("Saved Old","",null,{kind:"note",id:9,name:"Old"})
check("a note that is gone is not opened",await activate(gone)==="")
check("its card says so",cardText("problem")==="This note is not there any more.")
T.LoyaNotify.close()
shown=false
await activate(T.toastAddHistory("Added x","",null,{kind:"target",name:"x"}))
check("a target that is gone says so",cardText("problem")==="This target is not there any more.")
T.LoyaNotify.close()
shown=true;loot=false
await activate(T.toastAddHistory("Loot","",null,{kind:"loot",id:99}))
check("loot that is gone says so",cardText("problem")==="This loot item is not there any more.")
T.LoyaNotify.close()
loot=true
const jobs=T.toastAddHistory("All jobs finished again","success",null,{kind:"jobs"})
locked=true;before=cards().length
check("nothing opens while locked",await activate(jobs)===""&&await activate(plain)===""&&cards().length===before)
locked=false;confirmOpen=true
check("nothing opens over a question",await activate(jobs)===""&&await activate(plain)===""&&cards().length===before)
confirmOpen=false;present.appModalBackdrop=element("div")
check("an open card is not closed behind the user's back",await activate(jobs)===""&&cardText("problem").startsWith("Another card is open"))
delete present.appModalBackdrop
T.LoyaNotify.close()
const hostile=T.toastAddHistory('<img src=x onerror="alert(1)">',"",null,{kind:"note",id:1,name:'"><script>x</script>'})
const html=T.toastRowHtml(hostile)
check("text from the app is escaped in the list",!html.includes("<img")&&!html.includes("<script>"))
T.LoyaNotify.card(hostile)
check("and only ever text in the card",cardText("message")===hostile.message&&!/<img|<script/.test(lastCard().innerHTML))
T.LoyaNotify.close()
T.toastRemove(hostile)
check("an entry can be removed",!T.list().includes(hostile))
T.clear()
for(let index=0;index<70;index++)T.toastAddHistory("n"+index,"")
check("the list keeps the newest 50",T.list().length===50&&T.list()[0].message==="n69")
for(const [place,went,label] of [[{kind:"project",id:4,name:"ACME"},"project 4",'Open project "ACME"'],[{kind:"project",id:5,name:"Globex",tab:"overview"},"project 5 overview",'Open project "Globex"'],[{kind:"chain_run",id:"r1",name:"Recon"},"page chains, chains tab history, run r1","Open the chain run"]]){
const entry=T.toastAddHistory("event "+went,"",null,place)
check("a reminder click goes to "+went,await activate(entry)===went)
check("reminder label: "+label,T.LoyaNotify.label(place)===label,T.LoyaNotify.label(place))
}
check("not a place: a project without an id",!T.LoyaNotify.known({kind:"project"})&&!T.LoyaNotify.known({kind:"chain_run"}))
T.clear()
pollAnswer={notices:[{kind:"project",message:"Project 'ACME' ends tomorrow (2026-12-03)",place:{kind:"project",id:4,name:"ACME"}},{kind:"job",message:"Job failed (exit 1) after 5m 0s: nmap",place:{kind:"jobs"},level:"error"},{kind:"chain",message:"",place:{kind:"jobs"}}]}
const shownNotices=await T.LoyaNotify.pollAlerts()
check("alerts: the poll says whether the window has focus",polls.length===1&&polls[0][0]===true,JSON.stringify(polls))
check("alerts: each notice with text becomes a notification",shownNotices.length===2&&T.list().length===2,JSON.stringify(T.list().map((entry)=>entry.message)))
check("alerts: a reminder opens its project",T.list().some((entry)=>entry.message.startsWith("Project 'ACME'")&&entry.place&&entry.place.kind==="project"&&entry.place.id===4))
check("alerts: a failed job is shown as a problem",T.list().some((entry)=>entry.message.startsWith("Job failed")&&entry.type==="error"))
locked=true
check("alerts: nothing is asked while locked",(await T.LoyaNotify.pollAlerts()).length===0&&polls.length===1)
locked=false;bridgeReady=false
check("alerts: nothing is asked without the bridge method",(await T.LoyaNotify.pollAlerts()).length===0&&polls.length===1)
bridgeReady=true;pollAnswer=new Error("locked")
check("alerts: a refused poll is quiet",(await T.LoyaNotify.pollAlerts()).length===0)
T.clear()
const main=read("windows/main.html")
check("main window loads the files in order",main.indexOf("components/toast.js")>0&&main.indexOf("components/notifications.js")>main.indexOf("components/toast.js")&&main.includes("css/notifications.css"))
const used=["pages/notes.js","pages/notes_pro.js","pages/profiles_list.js","pages/dashboard.js","pages/targets_import.js","pages/targets_loot.js","components/archive-ui.js","components/terminal.js","components/action-chains.js","components/ai.js"].filter((name)=>!/\{kind:"(note|target|loot|jobs|page|ai)"/.test(read("js/"+name)))
check("the pages say where their notifications lead",used.length===0,used)
console.log("notifications: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
