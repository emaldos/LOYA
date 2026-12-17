const fs=require("fs"),path=require("path"),vm=require("vm")
const root=path.join(__dirname,"..","..")
const Scheduler=require(path.join(root,"UI","js","bridge-scheduler.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+detail:""))}}
function fakeClock(){
const clock={time:1000,timers:[],nextId:1}
clock.now=()=>clock.time
clock.setTimer=(callback,milliseconds)=>{const id=clock.nextId++;clock.timers.push({id,at:clock.time+milliseconds,callback});return id}
clock.clearTimer=(id)=>{clock.timers=clock.timers.filter((timer)=>timer.id!==id)}
clock.advance=(milliseconds)=>{const target=clock.time+milliseconds;for(;;){clock.timers.sort((a,b)=>a.at-b.at);const due=clock.timers[0];if(!due||due.at>target)break;clock.timers.shift();clock.time=due.at;due.callback()}clock.time=target}
return clock
}
function deferredRunner(){
const runner={calls:[],pending:[]}
runner.run=(callPath,args)=>{runner.calls.push(callPath+" "+JSON.stringify(args));return new Promise((resolve,reject)=>runner.pending.push({callPath,resolve,reject}))}
runner.finish=(index,value)=>{const item=runner.pending.splice(index||0,1)[0];item.resolve(value===undefined?item.callPath:value)}
runner.fail=(index,error)=>{const item=runner.pending.splice(index||0,1)[0];item.reject(error)}
return runner
}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
function make(profile,extra){
const clock=fakeClock()
let hidden=false
const scheduler=Scheduler.create(Object.assign({profile,now:clock.now,setTimer:clock.setTimer,clearTimer:clock.clearTimer,isHidden:()=>hidden},extra||{}))
return {clock,scheduler,setHidden:(value)=>{hidden=value}}
}
async function main(){
check("notes.list is a read",Scheduler.isReadPath("notes.list"))
check("tags.of is a read",Scheduler.isReadPath("tags.of"))
check("security.is_locked is a read",Scheduler.isReadPath("security.is_locked"))
check("known poll methods are reads",["ai.pending_approvals","window.running_tasks","commands.stamp","terminal.jobs_list"].every(Scheduler.isReadPath))
check("chain status is not held",!Scheduler.isReadPath("terminal.chain_status"))
check("notes.save is not a read",!Scheduler.isReadPath("notes.save"))
check("reports.finding_add is not a read",!Scheduler.isReadPath("reports.finding_add"))
check("importExport.take_dropped is not a read",!Scheduler.isReadPath("importExport.take_dropped"))
check("terminal.batch_output is not a read",!Scheduler.isReadPath("terminal.batch_output"))
check("theme.set_accent is not a read",!Scheduler.isReadPath("theme.set_accent"))
check("WebKitGTK user agent picks the webkitgtk profile",Scheduler.detectProfile("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15")==="webkitgtk")
check("WebView2 user agent keeps the default profile",Scheduler.detectProfile("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")==="default")
check("Chromium on Linux keeps the default profile",Scheduler.detectProfile("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")==="default")
{
const {scheduler}=make("webkitgtk")
const runner=deferredRunner()
const first=scheduler.call("notes.list",[],runner.run)
const second=scheduler.call("notes.list",[],runner.run)
const other=scheduler.call("notes.list",[{archived:true}],runner.run)
await flush()
check("identical in flight reads run once",runner.calls.length===2,runner.calls.join("|"))
runner.finish(0,["a"]);runner.finish(0,["b"])
const results=await Promise.all([first,second,other])
check("joined callers get the same result",results[0][0]===results[1][0]&&results[0][0]==="a"&&results[2][0]==="b",JSON.stringify(results))
check("joined callers get their own copy",results[0]!==results[1]&&JSON.stringify(results[0])===JSON.stringify(results[1]))
check("coalesced counter",scheduler.stats().coalesced===1,JSON.stringify(scheduler.stats()))
}
{
const {scheduler}=make("default")
const runner=deferredRunner()
scheduler.call("notes.save",[1,"x"],runner.run)
scheduler.call("notes.save",[1,"x"],runner.run)
await flush()
check("identical writes are never coalesced",runner.calls.length===2)
}
{
const {scheduler}=make("default")
const runner=deferredRunner()
const before=scheduler.call("notes.get",[7],runner.run)
await flush()
const write=scheduler.call("notes.save",[7,"new"],runner.run)
await flush()
const during=scheduler.call("notes.get",[7],runner.run)
await flush()
check("a read issued after a write started does not join the older read",runner.calls.length===3,runner.calls.join("|"))
runner.finish(0,"old");runner.finish(0,true)
await flush()
const after=scheduler.call("notes.get",[7],runner.run)
await flush()
check("a read issued after a write finished does not join a read that started during the write",runner.calls.length===4,runner.calls.join("|"))
runner.finish(0,"new");runner.finish(0,"new")
check("results",(await before)==="old"&&(await during)==="new"&&(await after)==="new")
await write
}
{
const {scheduler,clock}=make("webkitgtk",{config:{maxActive:2}})
const runner=deferredRunner()
const calls=[1,2,3,4,5].map((n)=>scheduler.call("notes.save",[n],runner.run))
await flush()
check("concurrency is capped",runner.calls.length===2&&scheduler.stats().queued===3,runner.calls.length)
runner.finish(0)
await flush()
check("a finished call lets the next one start",runner.calls.length===3)
clock.advance(1500)
await flush()
check("a slow call gives its slot back after slotReleaseMs",runner.calls.length===5&&scheduler.stats().released===2,JSON.stringify(scheduler.stats()))
while(runner.pending.length)runner.finish(0)
await Promise.all(calls)
check("slots never go negative",scheduler.stats().active===0,scheduler.stats().active)
}
{
const {scheduler}=make("default")
const runner=deferredRunner()
for(let n=0;n<30;n++)scheduler.call("notes.save",[n],runner.run)
await flush()
check("the default profile does not cap concurrency",runner.calls.length===30)
}
{
const {scheduler,clock,setHidden}=make("webkitgtk")
const runner=deferredRunner()
scheduler.call("notifications.status",[],runner.run)
await flush();runner.finish(0)
await flush()
setHidden(true)
clock.advance(2000)
const polled=scheduler.call("notifications.status",[],runner.run)
const again=scheduler.call("notifications.status",[],runner.run)
await flush()
check("a repeated read is held while the window is hidden",runner.calls.length===1&&scheduler.stats().deferredNow===1,JSON.stringify(scheduler.stats()))
clock.advance(8000)
await flush()
check("a held read runs after the hidden spacing",runner.calls.length===2)
runner.finish(0,"fresh")
check("held callers share one result",(await polled)==="fresh"&&(await again)==="fresh")
clock.advance(1000)
scheduler.call("notifications.status",[],runner.run)
await flush()
check("held again while still hidden",runner.calls.length===2)
setHidden(false)
scheduler.onVisibilityChange()
await flush()
check("showing the window runs held reads at once",runner.calls.length===3)
runner.finish(0)
}
{
const {scheduler,clock,setHidden}=make("default")
const runner=deferredRunner()
scheduler.call("notifications.status",[],runner.run)
await flush();runner.finish(0)
await flush()
setHidden(true)
clock.advance(100)
scheduler.call("notifications.status",[],runner.run)
await flush()
check("the default profile does not hold reads while hidden",runner.calls.length===2)
runner.finish(0)
}
{
const {scheduler,clock}=make("webkitgtk")
const runner=deferredRunner()
scheduler.call("dashboard.stats",[],runner.run)
await flush()
clock.advance(3000)
runner.finish(0)
await flush()
clock.advance(500)
scheduler.call("dashboard.stats",[],runner.run)
await flush()
check("a slow read backs off before it runs again",runner.calls.length===1&&scheduler.stats().slow===1,JSON.stringify(scheduler.stats()))
clock.advance(2500)
await flush()
check("the backed off read runs after twice its duration",runner.calls.length===2)
runner.finish(0)
scheduler.call("dashboard.stats",[true],runner.run)
await flush()
check("other arguments are not backed off",runner.calls.length===3)
runner.finish(0)
}
{
const {scheduler}=make("webkitgtk")
const runner=deferredRunner()
const first=scheduler.call("cve.lookup",["CVE-1"],runner.run)
const second=scheduler.call("cve.lookup",["CVE-1"],runner.run)
await flush()
runner.fail(0,new Error("offline"))
const outcomes=await Promise.all([first.then(()=>"ok",(error)=>error.message),second.then(()=>"ok",(error)=>error.message)])
check("an error reaches every joined caller",outcomes[0]==="offline"&&outcomes[1]==="offline",outcomes.join(","))
const thrown=await scheduler.call("notes.save",[],()=>{throw new Error("sync")}).then(()=>"ok",(error)=>error.message)
check("a run that throws rejects",thrown==="sync")
check("the scheduler is idle after errors",scheduler.stats().active===0&&scheduler.stats().queued===0)
}
{
const {scheduler}=make("webkitgtk",{config:{keyStatsLimit:3}})
const runner=deferredRunner()
for(let n=0;n<10;n++){scheduler.call("notes.get",[n],runner.run);await flush();runner.finish(0)}
check("per call stats stay bounded",true)
}
{
const source=fs.readFileSync(path.join(root,"UI","js","bridge.js"),"utf8")
const calls=[]
const api={notes:{list:(...args)=>{calls.push(args);return Promise.resolve(["n"])}}}
const plain={window:{pywebview:{api},addEventListener(){}},document:undefined,navigator:undefined,Promise}
vm.createContext(plain)
vm.runInContext(source,plain)
const value=await vm.runInContext("bridgeCall('notes.list',[1])",plain)
check("bridge.js works without the scheduler",value[0]==="n"&&calls.length===1)
const routed=[]
const withScheduler={window:{pywebview:{api},addEventListener(){}},Promise,BridgeScheduler:{call:(callPath,args,run)=>{routed.push(callPath);return run(callPath,args)}}}
vm.createContext(withScheduler)
vm.runInContext(source,withScheduler)
const viaScheduler=await vm.runInContext("bridgeCall('notes.list')",withScheduler)
check("bridge.js routes calls through the scheduler when it is loaded",routed[0]==="notes.list"&&viaScheduler[0]==="n")
}
{
const windows=["main","mini","capture"]
windows.forEach((name)=>{
const html=fs.readFileSync(path.join(root,"UI","windows",name+".html"),"utf8")
const scheduler=html.indexOf("js/bridge-scheduler.js"),bridge=html.indexOf("js/bridge.js")
check(name+".html loads the bridge scheduler before bridge.js",scheduler>0&&scheduler<bridge)
})
}
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
