const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const HTML=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function loadTerminal(){
const calls=[]
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});return Promise.resolve(null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termActivateTab","termFocusInput"])context[name]=()=>{}
context.__termState.platform="linux"
return {context,state:context.__termState,calls}
}
function newTab(terminal,shellId){
const tab={sessionId:"s1",shellId,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols:120,rows:30}
terminal.state.tabs=[tab]
terminal.state.activeId="s1"
return tab
}
const named=(terminal,name)=>terminal.calls.filter((call)=>call.name===name)
const safe=(fn)=>{try{return fn()}catch(error){return "error: "+error.message}}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
async function main(){
const one=loadTerminal()
const tab=newTab(one,"bash")
safe(()=>one.context.termSubmitCommand("python3"))
const first=tab.activeJob
check("the first command starts a job",!!first&&!!first.jobId)
safe(()=>one.context.termSubmitCommand("whoami"))
const second=tab.activeJob
check("a second command starts a new job",second&&first&&second.jobId!==first.jobId)
const marks=named(one,"terminal.job_mark")
check("the first job is marked superseded",marks.some((call)=>call.args[0]===first.jobId&&call.args[1]==="superseded"),JSON.stringify(marks))
check("the new job is never marked superseded",!marks.some((call)=>call.args[0]===second.jobId))
const record=(tab.jobHistory||[]).find((entry)=>entry.jobId===first.jobId)
check("the replaced block is closed and flagged",!!record&&record.superseded===true&&record.endIdx!==null,JSON.stringify(record))
check("the replaced block shows as superseded",safe(()=>one.context.termJobBlockState(record))==="superseded")
check("the replaced block says replaced",String(safe(()=>one.context.termJobBlockOpenHtml(record))).indexOf(">replaced<")>=0)
const before=named(one,"terminal.job_finish").length
safe(()=>one.context.termAppend("s1","__LOYA_JOB__"+first.jobId+"|0|/tmp__END__\n"))
const finishes=named(one,"terminal.job_finish").slice(before)
check("a late marker still records the real exit code",finishes.some((call)=>call.args[0]===first.jobId&&call.args[1]===0),JSON.stringify(finishes))
check("the late marker does not end the new job",tab.activeJob&&tab.activeJob.jobId===second.jobId)
check("the late marker turns the block into done",record.superseded===false&&safe(()=>one.context.termJobBlockState(record))==="done",JSON.stringify(record))
const two=loadTerminal()
const contTab=newTab(two,"bash")
safe(()=>two.context.termSubmitCommand("echo 'one"))
const open=contTab.activeJob
check("an open quote keeps the shell waiting",!!contTab.continuation&&contTab.continuation.jobId===open.jobId)
safe(()=>two.context.termSubmitCommand("two'"))
check("a continuation line is not a new job",contTab.activeJob===open)
check("a continuation line never supersedes",!named(two,"terminal.job_mark").some((call)=>call.args[1]==="superseded"))
check("a continuation line starts no second job",named(two,"terminal.job_start").length===1)
const three=loadTerminal()
const runTab=newTab(three,"bash")
three.context.termRunTargetSession=()=>Promise.resolve("s1")
safe(()=>three.context.termSubmitCommand("cat"))
const typed=runTab.activeJob
await safe(()=>three.context.termRunCommandText("id",{source:"snippet"}))
check("a run from a snippet supersedes the job in that tab",named(three,"terminal.job_mark").some((call)=>call.args[0]===typed.jobId&&call.args[1]==="superseded"))
check("the run becomes the active job",runTab.activeJob&&runTab.activeJob.jobId!==typed.jobId&&runTab.activeJob.command==="id")
const four=loadTerminal()
const captureTab=newTab(four,"cmd")
safe(()=>four.context.termSubmitCommand("dir"))
const listing=captureTab.activeJob
check("a listing command gets a capture",captureTab.pendingCapture&&captureTab.pendingCapture.jobId===listing.jobId)
safe(()=>four.context.termSubmitCommand("whoami"))
check("the new job has its own capture",captureTab.pendingCapture&&captureTab.pendingCapture.jobId===captureTab.activeJob.jobId)
await flush()
const row=safe(()=>one.context.termJobRowHtml({state:"superseded",exit_code:null,job_key:"k1",session_id:"s1",source:"terminal",command:"python3",started_at:null,ended_at:null}))
check("the drawer shows Replaced",String(row).indexOf(">Replaced<")>=0,row)
check("the drawer dot carries the state",String(row).indexOf('terminal-job-dot superseded')>=0)
one.state.jobs=[{state:"running",session_id:"s1"},{state:"superseded",session_id:"s1"},{state:"failed",session_id:"s1"}]
one.state.jobsFilter="superseded"
check("the Replaced filter shows only replaced jobs",JSON.stringify(safe(()=>one.context.termFilteredJobs()).map((j)=>j.state))==='["superseded"]')
one.state.jobsFilter="failed"
check("a replaced job is not a failure",safe(()=>one.context.termFilteredJobs()).every((j)=>j.state!=="superseded"))
check("the drawer has a Replaced filter button",/data-state="superseded">Replaced</.test(HTML))
console.log("terminal_superseded: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
}
main().catch((error)=>{console.log("terminal_superseded crashed: "+error.stack);process.exit(1)})
