const fs=require("fs")
const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const read=(name)=>fs.readFileSync(path.join(ROOT,"UI",name),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
const calls=[],present={}
let page="commands",locked=false,confirmOpen=false,notes={7:{id:7}},shown=true,loot=true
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
bridgeCall:(name,args)=>notes[args[0]]?Promise.resolve(notes[args[0]]):Promise.reject(new Error("no such note")),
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
const main=read("windows/main.html")
check("main window loads the files in order",main.indexOf("components/toast.js")>0&&main.indexOf("components/notifications.js")>main.indexOf("components/toast.js")&&main.includes("css/notifications.css"))
const used=["pages/notes.js","pages/notes_pro.js","pages/profiles_list.js","pages/dashboard.js","pages/targets_import.js","pages/targets_loot.js","components/archive-ui.js","components/terminal.js","components/action-chains.js","components/ai.js"].filter((name)=>!/\{kind:"(note|target|loot|jobs|page|ai)"/.test(read("js/"+name)))
check("the pages say where their notifications lead",used.length===0,used)
console.log("notifications: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
