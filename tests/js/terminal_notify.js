const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const PROJECT=read("UI","js","components","terminal-project.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function fakeElement(){return {className:"",innerHTML:"",textContent:"",children:[],dataset:{},classList:{add(){},remove(){},toggle(){}},appendChild(child){this.children.push(child);return child},setAttribute(){},addEventListener(){},querySelector:()=>null,querySelectorAll:()=>[]}}
function load(answers){
const calls=[],toasts=[],jumps=[],history=[]
const page={hidden:false,focused:true}
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,
document:{get hidden(){return page.hidden},hasFocus:()=>page.focused,getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},createElement:()=>fakeElement(),body:{appendChild(){}},readyState:"complete"},
window:{},navigator:{},requestAnimationFrame:()=>0,showStatusIsland(){},appConfirm:()=>Promise.resolve(false),openModal(){},closeModal(){},
toastHistory:history,
showToast:(message,kind,place,options)=>{toasts.push({message,kind,place,options});history.unshift({message,type:kind||"info",place,onClick:null})},
bridgeResolve:(name)=>!(answers&&answers.missing&&answers.missing.indexOf(name)>=0),
bridgeCall:(name,args)=>{
calls.push({name,args:args||[]})
const answer=answers&&answers[name]
if(typeof answer==="function"){try{return Promise.resolve(answer(...(args||[])))}catch(error){return Promise.reject(error)}}
if(answer!==undefined)return Promise.resolve(answer)
if(name==="terminal.detect_credentials")return Promise.resolve({items:[],count:0})
return Promise.resolve(null)
}}
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+PROJECT+"\n;this.T=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession","termOpenPanel"])context[name]=()=>{}
context.termJumpToJob=(sessionId,jobKey)=>jumps.push([sessionId,jobKey])
const named=(name)=>calls.filter((call)=>call.name===name)
return {context,calls,named,toasts,jumps,history,page}
}
function makeTab(sessionId,seconds,command){
const now=Date.now()
const tab={sessionId,shellId:"bash",label:"bash 1",history:[],historyIdx:null,buffer:"$ "+command+"\nout\n",visible:"",pendingRaw:"",listings:[],jobHistory:[],renderVersion:0,cwd:"/tmp",lastExitCode:null}
tab.jobHistory.push({jobId:"job-"+sessionId,command,startIdx:0,endIdx:null,startedAt:now-seconds*1000,endedAt:null,exitCode:null,folded:false})
tab.activeJob={jobId:"job-"+sessionId,command,startIdx:0,startedAt:now-seconds*1000,exitCode:null,endedAt:null,endIdx:null}
return tab
}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
const NOTICE={notify:true,message:"Job finished (exit 0) after 1m 35s: nmap -sV 10.0.0.5",level:"success",os_sent:true,job_key:"job-s1",session_id:"s1"}
async function finish(run,tab,exitCode){
run.context.termResolveJob(tab,{jobId:tab.activeJob.jobId,exitCode:exitCode||0,cwd:"/tmp"})
await flush();await flush()
}
async function main(){
const hiddenRun=load({"terminal.job_done_notify":NOTICE})
const hiddenTab=makeTab("s1",95,"nmap -sV 10.0.0.5")
hiddenRun.context.T.tabs=[hiddenTab]
hiddenRun.context.T.open=false
await finish(hiddenRun,hiddenTab)
const sent=hiddenRun.named("terminal.job_done_notify")[0]
eq("a long job whose panel is closed is reported as hidden",sent&&sent.args,["job-s1",true,false])
const finishAt=hiddenRun.calls.findIndex((call)=>call.name==="terminal.job_finish"),notifyAt=hiddenRun.calls.findIndex((call)=>call.name==="terminal.job_done_notify")
check("the notice is asked for after the job end is recorded",finishAt>=0&&notifyAt>finishAt)
eq("the toast carries the message from the server",hiddenRun.toasts[0]&&[hiddenRun.toasts[0].message,hiddenRun.toasts[0].kind,hiddenRun.toasts[0].place.kind],[NOTICE.message,"success","jobs"])
eq("the toast offers to open the job",hiddenRun.toasts[0].options.action.label,"Open job")
hiddenRun.toasts[0].options.action.onClick()
eq("the action opens the terminal at that job",hiddenRun.jumps,[["s1","job-s1"]])
check("the bell entry opens the same job",typeof hiddenRun.history[0].onClick==="function")
hiddenRun.history[0].onClick()
eq("the bell entry jumps to the job",hiddenRun.jumps.length,2)
const paneRun=load({"terminal.job_done_notify":{notify:false,reason:"visible"}})
const shown=makeTab("s1",95,"nmap a"),other=makeTab("s2",95,"nmap b")
paneRun.context.T.tabs=[shown,other]
paneRun.context.T.open=true
paneRun.context.T.panes=[{sessionId:"s1"}]
await finish(paneRun,shown)
await finish(paneRun,other)
eq("a visible focused pane is not hidden",paneRun.named("terminal.job_done_notify")[0].args,["job-s1",false,false])
eq("a session that is in no pane is hidden",paneRun.named("terminal.job_done_notify")[1].args,["job-s2",true,false])
eq("no toast when the server says no",paneRun.toasts.length,0)
const blurRun=load({"terminal.job_done_notify":NOTICE})
const blurTab=makeTab("s1",95,"nmap a")
blurRun.context.T.tabs=[blurTab];blurRun.context.T.open=true;blurRun.context.T.panes=[{sessionId:"s1"}]
blurRun.page.focused=false
await finish(blurRun,blurTab)
eq("an unfocused window counts as hidden",blurRun.named("terminal.job_done_notify")[0].args[1],true)
const tabbedRun=load({"terminal.job_done_notify":NOTICE})
const tabbedTab=makeTab("s1",95,"nmap a")
tabbedRun.context.T.tabs=[tabbedTab];tabbedRun.context.T.open=true;tabbedRun.context.T.panes=[{sessionId:"s1"}]
tabbedRun.page.hidden=true
await finish(tabbedRun,tabbedTab)
eq("a hidden window counts as hidden",tabbedRun.named("terminal.job_done_notify")[0].args[1],true)
const shortRun=load({"terminal.job_done_notify":NOTICE})
const shortTab=makeTab("s1",2,"ls")
shortRun.context.T.tabs=[shortTab];shortRun.context.T.open=false
await finish(shortRun,shortTab)
eq("a short job never asks the server",shortRun.named("terminal.job_done_notify").length,0)
const stopRun=load({"terminal.job_done_notify":{notify:false,reason:"cancelled"}})
const stopTab=makeTab("s1",95,"nmap a")
stopTab.activeJob.interrupted=true
stopRun.context.T.tabs=[stopTab];stopRun.context.T.open=false
await finish(stopRun,stopTab,130)
eq("a job the user stopped is sent as cancelled",stopRun.named("terminal.job_done_notify")[0].args,["job-s1",true,true])
eq("a job the user stopped shows nothing",stopRun.toasts.length,0)
const failRun=load({"terminal.job_done_notify":Object.assign({},NOTICE,{level:"error",message:"Job failed (exit 2) after 40s: nmap a"})})
const failTab=makeTab("s1",40,"nmap a")
failRun.context.T.tabs=[failTab];failRun.context.T.open=false
await finish(failRun,failTab,2)
eq("a failed job is an error toast",failRun.toasts[0]&&failRun.toasts[0].kind,"error")
const oldRun=load({missing:["terminal.job_done_notify","terminal.cast_job"]})
const oldTab=makeTab("s1",95,"nmap a")
oldRun.context.T.tabs=[oldTab];oldRun.context.T.open=false
await finish(oldRun,oldTab)
eq("a bridge without the method is left alone",oldRun.named("terminal.job_done_notify").length,0)
const settingsHtml=read("UI","pages","settings.html"),settingsJs=read("UI","js","pages","settings.js")
check("settings: the threshold lives under Extensions with a default of 30",/data-tab-panel="extensions"[\s\S]*id="setTermDoneToggle"[\s\S]*id="setTermDoneThreshold"[^>]*value="30"/.test(settingsHtml))
check("settings: the box loads and saves through the terminal bridge",settingsJs.indexOf('bridgeCall("terminal.done_notify_settings")')>=0&&settingsJs.indexOf('bridgeCall("terminal.done_notify_save",[patch])')>=0)
console.log("terminal_notify: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
