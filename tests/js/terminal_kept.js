const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const CSS=fs.readFileSync(path.join(ROOT,"UI","css","terminal.css"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const calls=[]
const toasts=[]
let reapFails=false
let report={finished:[],running:[]}
const context={console,setTimeout,clearTimeout,setInterval:()=>1,clearInterval(){},Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{calls.push(name);if(name==="terminal.jobs_reap")return reapFails?Promise.reject(new Error("LOYA NG is locked.")):Promise.resolve(0);if(name==="terminal.kept_jobs_report")return Promise.resolve(report);return Promise.resolve([])},
showToast:(text,kind)=>toasts.push({text,kind}),showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termUpdateStatusBar","termSuggestHide","termStartPolling","termStopPolling"])context[name]=()=>{}
let watched=0
context.termStartJobsWatch=()=>{watched++}
const api=(name)=>context[name]||(()=>{throw new Error(name+" is missing")})
const safe=(fn)=>{try{return fn()}catch(error){return "error: "+error.message}}
const text=(value)=>safe(()=>api("termKeptReportText")(value))
eq("nothing to report gives no text",text({finished:[],running:[]}),"")
eq("a missing report gives no text",text(null),"")
eq("one finished job",text({finished:[{job_key:"a",state:"done"}],running:[]}),"1 job finished while LOYA was closed. See the Jobs drawer.")
eq("finished jobs with failures",text({finished:[{state:"done"},{state:"failed"},{state:"killed"}],running:[]}),"3 jobs finished while LOYA was closed (2 failed). See the Jobs drawer.")
eq("lost and still running jobs",text({finished:[{state:"orphaned"}],running:[{state:"running"},{state:"running"}]}),"1 lost, 2 still running and picked up again. See the Jobs drawer.")
const row=safe(()=>api("termJobRowHtml")({state:"running",exit_code:null,job_key:"k1",session_id:"batch:cmd",source:"batch",command:"nmap",kept:true}))
check("a kept job row carries the tag",String(row).indexOf(">Kept from last session<")>=0,row)
const plainRow=safe(()=>api("termJobRowHtml")({state:"running",exit_code:null,job_key:"k2",session_id:"batch:cmd",source:"batch",command:"nmap",kept:false}))
check("a normal job row has no tag",String(plainRow).indexOf("Kept from last session")<0)
check("the tag has a one line CSS rule",/^\.terminal-job-kept\{[^\n]*\}$/m.test(CSS))
async function flows(){
reapFails=true
calls.length=0
await api("termReapKeptJobs")()
check("a reap refused by the lock reports nothing",toasts.length===0&&calls.indexOf("terminal.kept_jobs_report")<0,JSON.stringify(calls))
check("a refused reap is not counted as done",!context.__termState.keptChecked)
reapFails=false
report={finished:[{job_key:"a",state:"failed",exit_code:2}],running:[{job_key:"b",state:"running"}]}
calls.length=0
api("termSetLockPaused")(false)
await new Promise((resolve)=>setImmediate(resolve))
await new Promise((resolve)=>setImmediate(resolve))
check("unlocking runs the reap that the lock refused",calls.indexOf("terminal.jobs_reap")>=0&&calls.indexOf("terminal.kept_jobs_report")>=0,JSON.stringify(calls))
eq("the start toast names what happened",toasts.map((t)=>t.text),["1 job finished while LOYA was closed (1 failed), 1 still running and picked up again. See the Jobs drawer."])
eq("a failure makes it an error toast",toasts[0]&&toasts[0].kind,"error")
check("jobs still running are watched",watched===1)
check("the reap is now marked done",context.__termState.keptChecked===true)
calls.length=0
api("termSetLockPaused")(false)
await new Promise((resolve)=>setImmediate(resolve))
check("a later unlock does not reap again",calls.indexOf("terminal.jobs_reap")<0,JSON.stringify(calls))
check("init uses the same reap",/function initTerminal\(\)\{[\s\S]*?\ntermReapKeptJobs\(\)\n/.test(SOURCE))
}
flows().then(()=>{
console.log("terminal_kept: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
}).catch((error)=>{console.log("terminal_kept crashed: "+error.stack);process.exit(1)})
