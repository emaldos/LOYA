const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","running-tasks.js"),"utf8")
const CSS=fs.readFileSync(path.join(ROOT,"UI","css","running-tasks.css"),"utf8")
const HTML=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const calls=[]
let answer=[]
const context={console,setTimeout,clearTimeout,setInterval:()=>1,clearInterval(){},Promise,Date,
document:{activeElement:null,createElement:()=>{throw new Error("no DOM in this test")},addEventListener(){},removeEventListener(){},contains:()=>false,body:{appendChild(){}}},
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});return Promise.resolve(name==="window.running_tasks"?answer:true)},
showToast(){}}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__rtkState=rtkState",context,{filename:"running-tasks.js"})
const api=(name)=>context[name]||(()=>{throw new Error(name+" is missing")})
const safe=(fn)=>{try{return fn()}catch(error){return "error: "+error.message}}
const tasks=[
{id:"job:b1",name:"nmap -p- 10.0.0.5",kind:"batch",started:"2026-01-01T00:00:00+00:00",can_keep:true,target:""},
{id:"job:t1",name:"python3",kind:"terminal",started:"2026-01-01T00:00:00+00:00",can_keep:false,target:"",detail:"PowerShell 1"},
{id:"chain:c1",name:"Recon",kind:"chain",started:"2026-01-01T00:00:00+00:00",can_keep:true,target:"",detail:"step 2 of 4"},
{id:"flow:r1",name:"Web sweep",kind:"flow",started:"2026-01-01T00:00:00+00:00",can_keep:false,target:"acme.local"},
{id:"agent:a1",name:"Claude agent",kind:"agent",started:"2026-01-01T00:00:00+00:00",can_keep:false,target:""}]
const defaults=safe(()=>api("rtkMergeChoices")(tasks,{}))
eq("tasks that can keep running default to Keep, the rest to Stop",defaults,{"job:b1":"keep","job:t1":"stop","chain:c1":"keep","flow:r1":"stop","agent:a1":"stop"})
const toggled=safe(()=>api("rtkSetChoice")(tasks,defaults,"job:b1","stop"))
eq("Stop on a keepable task",toggled["job:b1"],"stop")
eq("toggling does not touch the other rows",toggled["chain:c1"],"keep")
const refused=safe(()=>api("rtkSetChoice")(tasks,defaults,"job:t1","keep"))
eq("a Stop only task can never be set to Keep",refused["job:t1"],"stop")
eq("an unknown id changes nothing",safe(()=>api("rtkSetChoice")(tasks,defaults,"job:none","stop")),defaults)
eq("a bad choice changes nothing",safe(()=>api("rtkSetChoice")(tasks,defaults,"job:b1","pause")),defaults)
const allStop=safe(()=>api("rtkSetAll")(tasks,defaults,"stop"))
check("Stop all stops every task",Object.values(allStop).every((choice)=>choice==="stop"))
const allKeep=safe(()=>api("rtkSetAll")(tasks,allStop,"keep"))
eq("Keep all keeps only what can be kept",allKeep,{"job:b1":"keep","job:t1":"stop","chain:c1":"keep","flow:r1":"stop","agent:a1":"stop"})
eq("the payload lists every task once",safe(()=>api("rtkPayload")(tasks,toggled)),{keep:["chain:c1"],stop:["job:b1","job:t1","flow:r1","agent:a1"]})
eq("a forged keep for a Stop only task is sent as stop",safe(()=>api("rtkPayload")(tasks,Object.assign({},defaults,{"flow:r1":"keep"}))).keep,["job:b1","chain:c1"])
const merged=safe(()=>api("rtkMergeChoices")(tasks.slice(0,2).concat([{id:"job:new",name:"new",kind:"batch",can_keep:true}]),toggled))
eq("a refresh keeps earlier choices and gives new tasks their default",merged,{"job:b1":"stop","job:t1":"stop","job:new":"keep"})
eq("a refresh drops a Keep that can no longer be kept",safe(()=>api("rtkMergeChoices")([{id:"job:b1",kind:"batch",can_keep:false}],{"job:b1":"keep"})),{"job:b1":"stop"})
eq("search by name",safe(()=>api("rtkFilterTasks")(tasks,"NMAP")).map((t)=>t.id),["job:b1"])
eq("search by kind label",safe(()=>api("rtkFilterTasks")(tasks,"chain diagram")).map((t)=>t.id),["flow:r1"])
eq("search by target",safe(()=>api("rtkFilterTasks")(tasks,"acme")).map((t)=>t.id),["flow:r1"])
eq("search words must all match",safe(()=>api("rtkFilterTasks")(tasks,"recon step")).map((t)=>t.id),["chain:c1"])
eq("an empty search shows everything",safe(()=>api("rtkFilterTasks")(tasks,"  ")).length,5)
const start=Date.parse("2026-01-01T00:00:00+00:00")
eq("elapsed in seconds",safe(()=>api("rtkElapsed")("2026-01-01T00:00:00+00:00",start+42000)),"42s")
eq("elapsed in minutes",safe(()=>api("rtkElapsed")("2026-01-01T00:00:00+00:00",start+125000)),"2m 5s")
eq("elapsed in hours",safe(()=>api("rtkElapsed")("2026-01-01T00:00:00+00:00",start+3725000)),"1h 2m")
eq("no start time gives no elapsed time",safe(()=>api("rtkElapsed")("",start)),"")
const keepRow=safe(()=>api("rtkRowHtml")(tasks[0],"keep",start+5000))
check("a keepable row has Stop and Keep running",keepRow.indexOf('data-choice="stop"')>=0&&keepRow.indexOf('data-choice="keep"')>=0,keepRow)
check("the chosen button is active",/rtk-keep active/.test(keepRow)&&!/rtk-stop active/.test(keepRow),keepRow)
check("a row shows kind and running time",keepRow.indexOf("Background job - 5s")>=0,keepRow)
const stopRow=safe(()=>api("rtkRowHtml")(tasks[1],"stop",start))
check("a Stop only row has no Keep running button",stopRow.indexOf('data-choice="keep"')<0&&stopRow.indexOf("Stops on close")>=0,stopRow)
check("row html is escaped",safe(()=>api("rtkRowHtml")({id:"x\"",name:"<b>",kind:"batch",can_keep:true},"keep")).indexOf("<b>")<0)
const many=[]
for(let i=0;i<50;i++)many.push({id:"job:k"+i,name:"scan "+i,kind:"batch",can_keep:i%2===0,started:""})
const manyChoices=safe(()=>api("rtkMergeChoices")(many,{}))
const listHtml=safe(()=>api("rtkListHtml")(many,manyChoices,"",start))
eq("50 tasks give 50 rows",(listHtml.match(/class="rtk-row"/g)||[]).length,50)
eq("a filter with no match says so",safe(()=>api("rtkListHtml")(many,manyChoices,"zzz",start)).indexOf("No running task matches")>=0,true)
eq("the summary counts both sides",safe(()=>api("rtkSummary")(many,manyChoices)),"25 kept running, 25 stopped when LOYA closes")
const rule=(selector)=>{const match=CSS.split("\n").find((line)=>line.indexOf(selector+"{")===0);return match||""}
check("the list has a fixed height and scrolls inside the card",/height:min\(calc\(46vh\*var\(--ui-vu\)\),420px\)/.test(rule(".rtk-list"))&&/overflow-y:auto/.test(rule(".rtk-list")),rule(".rtk-list"))
check("the card has a fixed size so it never grows",/(^|;|\{)height:min\(/.test(rule(".rtk-box"))&&/width:min\(/.test(rule(".rtk-box")),rule(".rtk-box"))
check("every CSS rule is one line",CSS.split("\n").filter(Boolean).every((line)=>/\}$/.test(line)))
check("main.html loads the stylesheet",HTML.indexOf('<link rel="stylesheet" href="../css/running-tasks.css">')>=0)
check("main.html loads the script after confirm-dialog.js",HTML.indexOf("running-tasks.js")>HTML.indexOf("confirm-dialog.js")&&HTML.indexOf('<script src="../js/components/running-tasks.js"></script>')>=0)
async function flows(){
answer=[]
calls.length=0
await api("runningTasksOpen")()
check("with nothing running the card is not shown and LOYA closes",calls.some((call)=>call.name==="window.close_with_tasks"&&JSON.stringify(call.args[0])==='{"keep":[],"stop":[]}'),JSON.stringify(calls))
context.__rtkState.tasks=tasks
context.__rtkState.choices=defaults
context.__rtkState.overlay=null
calls.length=0
await api("rtkConfirmClose")()
const sent=calls.find((call)=>call.name==="window.close_with_tasks")
eq("Close LOYA sends the choices",sent&&sent.args[0],{keep:["job:b1","chain:c1"],stop:["job:t1","flow:r1","agent:a1"]})
}
flows().then(()=>{
console.log("running_tasks: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
}).catch((error)=>{console.log("running_tasks crashed: "+error.stack);process.exit(1)})
