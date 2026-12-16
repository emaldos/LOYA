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
vm.runInContext(TERMINAL+"\n"+PROJECT+"\n;this.T=termState;this.CAST_RE=TERM_CAST_TOOL_RE",context,{filename:"terminal.js"})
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
const CAST={cast:true,tool:"nmap",tool_label:"Nmap",mode:"review",target_id:"t1",target_name:"web01 <b>",import_id:"i_1",counts:{ports_new:12},text:"12 ports added, review",unchecked:true,held:0,skipped_scope:0,source:{kind:"file",name:"out.xml"}}
const NMAP_OUT="Nmap scan report for 10.0.0.5\nPORT   STATE SERVICE\n22/tcp open  ssh\n"
function bound(tab){tab.project={uid:"pj_0123456789abcdef",name:"Acme",color:"blue",targetId:"t1",targetName:"web01",state:"ok"};return tab}
function nmapTab(sessionId,command){
const tab=makeTab(sessionId,40,command||"sudo nmap -sV -oX out.xml 10.0.0.5")
tab.buffer="$ "+tab.activeJob.command+"\n"+NMAP_OUT
return tab
}
async function finish(run,tab,exitCode){
run.context.termResolveJob(tab,{jobId:tab.activeJob.jobId,exitCode:exitCode||0,cwd:"/home/kali/scans"})
await flush();await flush()
}
async function main(){
const run=load({"terminal.cast_job":()=>Object.assign({},CAST),"profiles.import_undo":{undone:{ports:12}}})
run.context.tgtImpOpen=()=>{}
const tab=bound(nmapTab("s1"))
run.context.T.tabs=[tab];run.context.T.open=true;run.context.T.panes=[{sessionId:"s1"}]
await finish(run,tab)
const sent=run.named("terminal.cast_job")[0]
check("a known tool in a bound tab is cast",!!sent)
eq("the cast sends the job, the folder and the shell",sent&&[sent.args[0],sent.args[2],sent.args[3]],["job-s1","/home/kali/scans","bash"])
check("the screen text goes without the echoed command",!!sent&&sent.args[1].indexOf("Nmap scan report for 10.0.0.5")===0&&sent.args[1].indexOf("sudo nmap")<0,sent&&sent.args[1])
const castAt=run.calls.findIndex((call)=>call.name==="terminal.cast_job"),finishAt=run.calls.findIndex((call)=>call.name==="terminal.job_finish")
check("the cast runs after the job end is recorded",finishAt>=0&&castAt>finishAt)
const record=tab.jobHistory[0]
eq("the job keeps the cast",record.cast&&record.cast.import_id,"i_1")
const chip=run.context.termJobCastChipHtml(record)
check("the chip shows the summary with Undo",chip.indexOf(">12 ports added, review</span>")>0&&chip.indexOf('data-job-cast-undo="job-s1"')>0&&chip.indexOf(">Undo</span>")>0,chip)
check("the chip names the file and the review and escapes the profile name",chip.indexOf("from the file out.xml")>0&&chip.indexOf("wait unchecked for your review")>0&&chip.indexOf("web01 &lt;b&gt;")>0&&chip.indexOf("<b>")<0,chip)
eq("the import chip gives way to the cast chip",run.context.termJobImportChipHtml(record,tab,"done"),"")
check("the block header carries the cast chip",run.context.termJobBlockOpenHtml(record,tab).indexOf("term-job-block-cast")>0)
eq("the toast points at the profile",run.toasts[0]&&[run.toasts[0].message,run.toasts[0].place.kind,run.toasts[0].place.id],["Nmap to web01 <b>: 12 ports added, review","target","t1"])
const undone=await run.context.termCastUndo("job-s1")
await flush()
eq("undo goes through the profile import undo",run.named("profiles.import_undo")[0].args,["t1","i_1"])
check("undo is audited",run.named("terminal.cast_undone").length===1&&undone===true)
check("the chip says undone",run.context.termJobCastChipHtml(record).indexOf("Cast undone")>0)
check("the import chip is back after undo",run.context.termJobImportChipHtml(record,tab,"done").indexOf("Import nmap output")>0)
eq("a second undo does nothing",await run.context.termCastUndo("job-s1"),false)
const failing=load({"terminal.cast_job":()=>Object.assign({},CAST),"profiles.import_undo":()=>{throw new Error("conflict")}})
const failingTab=bound(nmapTab("s1"))
failing.context.T.tabs=[failingTab]
await finish(failing,failingTab)
eq("a failed undo keeps the cast",await failing.context.termCastUndo("job-s1"),false)
check("a failed undo says why and keeps the chip",failing.toasts.some((toast)=>toast.kind==="error"&&toast.message==="conflict")&&failing.context.termJobCastChipHtml(failingTab.jobHistory[0]).indexOf("Undo")>0)
const blocked=load({"terminal.cast_job":{cast:false,reason:"blocked",message:"No authorization recorded for this target.",tool:"nmap"}})
blocked.context.tgtImpOpen=()=>{}
const blockedTab=bound(nmapTab("s1"))
blocked.context.T.tabs=[blockedTab]
await finish(blocked,blockedTab)
const blockedChip=blocked.context.termJobCastChipHtml(blockedTab.jobHistory[0])
check("a refused cast shows why and has no undo",blockedChip.indexOf("Not sent to the profile")>0&&blockedChip.indexOf("No authorization recorded")>0&&blockedChip.indexOf("Undo")<0,blockedChip)
check("a refused cast keeps the import chip",blocked.context.termJobImportChipHtml(blockedTab.jobHistory[0],blockedTab,"done").indexOf("Import nmap output")>0)
eq("a refused cast shows no toast",blocked.toasts.length,0)
const off=load({"terminal.cast_job":{cast:false,reason:"off",tool:"nmap"}})
off.context.tgtImpOpen=()=>{}
const offTab=bound(nmapTab("s1"))
off.context.T.tabs=[offTab]
await finish(off,offTab)
check("Off leaves the job as today",!offTab.jobHistory[0].cast&&off.context.termJobCastChipHtml(offTab.jobHistory[0])===""&&off.context.termJobImportChipHtml(offTab.jobHistory[0],offTab,"done").indexOf("Import nmap output")>0)
const quiet=load({"terminal.cast_job":()=>Object.assign({},CAST)})
const unbound=nmapTab("s1"),stopped=bound(nmapTab("s2")),failedJob=bound(nmapTab("s3")),otherTool=bound(nmapTab("s4","cat nmap.txt")),emulator=bound(nmapTab("s5")),elevated=bound(nmapTab("s6"))
stopped.activeJob.interrupted=true;emulator.emulator=true;elevated.elevated=true
quiet.context.T.tabs=[unbound,stopped,failedJob,otherTool,emulator,elevated]
await finish(quiet,unbound)
await finish(quiet,stopped,130)
await finish(quiet,failedJob,1)
await finish(quiet,otherTool)
await finish(quiet,emulator)
await finish(quiet,elevated)
eq("no cast without a profile, for stopped or failed jobs, other programs, full terminal mode or elevated tabs",quiet.named("terminal.cast_job").length,0)
const tools=["nmap -sV x","sudo masscan -p1-100 x","nuclei -u x","ffuf -u x/FUZZ","cat h | httpx -json","naabu -host x","subfinder -d x","amass enum -d x","assetfinder x","dnsx -l x","dnsrecon -d x","asnmap -d x","C:\\Tools\\nmap.exe x"]
eq("every cast tool is recognised",tools.map((line)=>run.context.CAST_RE.test(line)),tools.map(()=>true))
eq("other commands are not",["ls nmapdir","echo done","sqlmap -u x","mynmap x"].map((line)=>run.context.CAST_RE.test(line)),[false,false,false,false])
const settingsHtml=read("UI","pages","settings.html"),settingsJs=read("UI","js","pages","settings.js")
check("settings: the cast table lives under Extensions",/data-tab-panel="extensions"[\s\S]*id="setTermCastTable"/.test(settingsHtml))
check("settings: modes load and save through the terminal bridge",settingsJs.indexOf('bridgeCall("terminal.cast_settings")')>=0&&settingsJs.indexOf('bridgeCall("terminal.cast_set_mode",[tool,mode])')>=0)
const sandbox={document:{getElementById:()=>null}}
vm.createContext(sandbox)
vm.runInContext(settingsJs.slice(settingsJs.indexOf("function setTermCastEscape"),settingsJs.indexOf("function setApplyTermCast"))+";this.row=setTermCastRowHtml",sandbox)
const row=sandbox.row({id:"nmap",label:"Nmap <x>",mode:"apply"},[{id:"off",label:"Off"},{id:"review",label:"Review"},{id:"apply",label:"Apply"}])
check("settings: a row offers the three modes with the saved one chosen and escapes the label",row.indexOf('data-cast-tool="nmap"')>0&&row.indexOf('<option value="apply" selected>Apply</option>')>0&&row.indexOf('<option value="review">Review</option>')>0&&row.indexOf("Nmap &lt;x&gt;")>0,row)
console.log("terminal_notify_cast: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
