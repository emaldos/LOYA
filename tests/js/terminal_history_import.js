const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","terminal.js")
const EMU=read("UI","js","components","terminal-emu.js")
const CSS=read("UI","css","terminal.css")
const PROJECT=read("UI","js","components","terminal-project.js")
const SECRET="Hunter2secretValue"
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function loadTerminal(answers){
const calls=[],opened=[],toasts=[]
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,File,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
LoyaElements:{MASK:"[hidden]",isSecret:()=>false,keys:()=>[],plain:(text)=>text},
bridgeCall:(name,args)=>{calls.push({name,args});return Promise.resolve((answers||{})[name]===undefined?null:answers[name])},
showToast:(message,type)=>toasts.push({message,type}),showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
context.tgtImpOpen=(file,options)=>opened.push({file,options})
return {context,calls,opened,toasts,state:context.__termState}
}
function fakeTab(state,shellId,extra){
const tab=Object.assign({sessionId:"s1",shellId,label:"T",buffer:"",history:[],jobHistory:[],listings:[],pendingRaw:"",activeJob:null},extra||{})
state.tabs.push(tab)
return tab
}
function stubRun(context){
context.termRunTargetSession=()=>Promise.resolve("s1")
context.termActivateTab=()=>{}
context.termFocusInput=()=>{}
context.termWakePolling=()=>{}
}
async function main(){
const guard=loadTerminal()
guard.context.termRememberSecrets([SECRET,"ab"])
check("a remembered secret puts a space before a posix line",guard.context.termHistoryGuard("bash","login "+SECRET,"login "+SECRET+" ;printf x")===" login "+SECRET+" ;printf x")
check("PowerShell lines get the space too",guard.context.termHistoryGuard("powershell","login "+SECRET,"login "+SECRET)===" login "+SECRET)
check("cmd has no history file and keeps its line",guard.context.termHistoryGuard("cmd","login "+SECRET,"login "+SECRET)==="login "+SECRET)
check("a line without a secret is unchanged",guard.context.termHistoryGuard("bash","echo ab","echo ab")==="echo ab")
check("a line that already starts with a space is not doubled",guard.context.termHistoryGuard("zsh","x "+SECRET," x "+SECRET)===" x "+SECRET)
const run=loadTerminal()
stubRun(run.context)
fakeTab(run.state,"bash")
await run.context.termRunCommandText("sshpass -p "+SECRET+" ssh admin@10.0.0.5",{resolution:{secretValues:[SECRET],map:{}},source:"snippet"})
const write=run.calls.find((call)=>call.name==="terminal.write")
check("a filled run with a secret is sent with a leading space",!!write&&write.args[1].startsWith(" sshpass -p "+SECRET),JSON.stringify(write))
await run.context.termRunCommandText("echo plain",{source:"snippet"})
const plain=run.calls.filter((call)=>call.name==="terminal.write").pop()
check("a plain run is sent as before",plain.args[1].startsWith("echo plain"),JSON.stringify(plain))
await run.context.termRunCommandText("sshpass -p "+SECRET+" ssh admin@10.0.0.6",{source:"terminal"})
const again=run.calls.filter((call)=>call.name==="terminal.write").pop()
check("a recalled line with a secret seen before still gets the space",again.args[1].startsWith(" sshpass"),JSON.stringify(again))
const emulator=loadTerminal()
stubRun(emulator.context)
fakeTab(emulator.state,"zsh",{emulator:true})
await emulator.context.termRunCommandText("login "+SECRET,{resolution:{secretValues:[SECRET],map:{}}})
const typed=emulator.calls.find((call)=>call.name==="terminal.write")
check("full terminal mode types the space too",!!typed&&typed.args[1]===" login "+SECRET+"\r",JSON.stringify(typed))
const ai=loadTerminal()
const body=ai.context.termAiRequestBodyHtml({command:"sshpass -p "+SECRET+" ssh admin@10.0.0.5",reason:"uses "+SECRET,secret_values:[SECRET],client:"AI"})
check("the AI run card masks the secrets Python listed",body.indexOf(SECRET)<0&&body.indexOf("[hidden]")>=0,body)
check("an AI request without a list still renders",ai.context.termAiRequestBodyHtml({command:"echo <b>"}).indexOf("echo &lt;b&gt;")>=0)
const detect=loadTerminal()
const kind=(command,text)=>detect.context.termScanOutputKind(command,text)
check("nmap normal output is found",kind("","Starting Nmap\nNmap scan report for 10.0.0.5\nPORT   STATE SERVICE\n22/tcp open  ssh")==="nmap")
check("nmap XML is found",kind("",'<?xml version="1.0"?><nmaprun scanner="nmap">')==="nmap")
check("masscan XML is told apart",kind("",'<?xml version="1.0"?><nmaprun scanner="masscan">')==="masscan")
check("nmap grepable output is found",kind("","Host: 10.0.0.5 ()\tPorts: 22/open/tcp//ssh///")==="nmap")
check("masscan lines are found",kind("","Discovered open port 443/tcp on 10.0.0.9")==="masscan")
check("nuclei JSON lines are found",kind("",'{"template-id":"x","matched-at":"http://a"}')==="nuclei")
check("httpx JSON lines are found",kind("",'{"url":"http://a","status_code":200,"title":"t"}')==="httpx")
check("ffuf JSON is found",kind("",'{"commandline":"ffuf -u x","results":[]}')==="ffuf")
check("the tool name decides for plain lists",kind("subfinder -d example.com","a.example.com\nb.example.com")==="subfinder"&&kind("sudo nmap -sV 10.0.0.5","weird")==="nmap")
check("other output is not offered",kind("ls -la","total 8\ndrwxr-xr-x 2 user user 4096 a")==="")
const cleaned=detect.context.termImportText("nmap -sV 10.0.0.5","$ nmap -sV 10.0.0.5\r\n\x1b[32mNmap scan report for 10.0.0.5\x1b[0m\r\n22/tcp open ssh\r\n__LOYA_JOB__jab|0|/home__END__\r\n")
check("the import text drops the echo, colours and the job marker",cleaned==="Nmap scan report for 10.0.0.5\n22/tcp open ssh",JSON.stringify(cleaned))
const imp=loadTerminal({"search.live_target":{target_id:"live7"},"terminal.batch_output":"Nmap scan report for 10.0.0.5\n22/tcp open ssh\n","profiles.list":[{id:"p1",name:"P"}]})
imp.context.tgtState={profiles:[]}
await imp.context.termImportJob({job_key:"jbg1",command:"nmap 10.0.0.5",session_id:"batch:1",state:"done",profile:{target_id:"p42",name:"Web"}})
check("a background job imports into its own profile",imp.opened.length===1&&imp.opened[0].options.targetId==="p42"&&imp.opened[0].options.destination==="profile",JSON.stringify(imp.opened.map((entry)=>entry.options)))
check("the job output is handed over as a file",imp.opened[0]&&(await imp.opened[0].file.text()).indexOf("Nmap scan report")===0&&imp.opened[0].file.name==="nmap-jbg1.txt")
check("the full background output is asked for",imp.calls.some((call)=>call.name==="terminal.batch_output"&&call.args[1]===true))
check("the profile list is loaded for the dialog when it is empty",imp.context.tgtState.profiles.length===1)
await imp.context.termImportJob({job_key:"jbg2",command:"nmap 10.0.0.6",session_id:"batch:2",state:"done"})
check("a job without a profile goes to the live profile",imp.opened[1]&&imp.opened[1].options.targetId==="live7")
const bound=loadTerminal()
const boundTab=fakeTab(bound.state,"bash",{project:{uid:"u1",targetId:"proj9",state:"ok"},buffer:"$ nmap 10.0.0.7\nNmap scan report for 10.0.0.7\n",jobHistory:[{jobId:"jb1",command:"nmap 10.0.0.7",startIdx:0,endIdx:44,exitCode:0}]})
bound.context.termBindingFor=(tab)=>tab&&tab.project
await bound.context.termImportBlock("jb1")
check("a job block in a bound tab imports into the project's profile",bound.opened.length===1&&bound.opened[0].options.targetId==="proj9",JSON.stringify(bound.opened.map((entry)=>entry.options)))
const chip=bound.context.termJobImportChipHtml(boundTab.jobHistory[0],boundTab,"done")
check("a finished block with scan output shows the import chip",chip.indexOf('data-job-import="jb1"')>=0&&chip.indexOf("Import nmap output")>=0,chip)
check("a running block shows no chip",bound.context.termJobImportChipHtml({jobId:"x",command:"nmap",startIdx:0,endIdx:null},boundTab,"running")==="")
const empty=loadTerminal()
delete empty.context.tgtImpOpen
await empty.context.termImportOutput("nmap","Nmap scan report for x",{},null)
check("without the import page the operator is told",empty.toasts.some((toast)=>/main window/.test(toast.message)))
check("the Jobs drawer menu offers the import",/label:"Import output to profile",icon:"flow-scan"/.test(SOURCE))
check("the chip click opens the import",/term-job-block-import[\s\S]{0,200}termImportBlock\(/.test(SOURCE))
const focusLog=[]
let active=null
const tabElement={focus(){active=tabElement;focusLog.push("tab")}}
const projectContext={console,Promise,String,Object,Array,
document:{get activeElement(){return active},querySelector:(selector)=>selector==='.terminal-tab[data-id="s9"]'?tabElement:null,getElementById:()=>null,createElement:()=>({innerHTML:"",querySelector:()=>null,addEventListener(){}})},
bridgeCall:()=>Promise.resolve({projects:[{uid:"u1",name:"P",targets:[]}]}),
LoyaProfileCard:{open:(options)=>{focusLog.push(active===tabElement?"opened from the tab":"opened from elsewhere");return {close(){}}}}}
vm.createContext(projectContext)
vm.runInContext(PROJECT,projectContext,{filename:"terminal-project.js"})
active={removedMenuItem:true}
projectContext.termOpenBindCard({sessionId:"s9",label:"T"})
await new Promise((resolve)=>setTimeout(resolve,20))
check("the bind card opens with the tab focused so focus returns there",focusLog.join(",")==="tab,opened from the tab",focusLog.join(","))
const pure=EMU.slice(EMU.indexOf("// ---- emu pure start"),EMU.indexOf("// ---- emu pure end"))
const P=new Function(pure+";return{termEmuOutgoing}")()
check("full terminal pwsh on Linux drops the emulator's cursor answers",P.termEmuOutgoing({shellId:"pwsh"},"a\x1b[20;1Rb","linux")==="ab")
check("other shells keep the emulator's cursor answers",P.termEmuOutgoing({shellId:"bash"},"\x1b[20;1R","linux")==="\x1b[20;1R"&&P.termEmuOutgoing({shellId:"pwsh"},"\x1b[20;1R","windows")==="\x1b[20;1R"&&P.termEmuOutgoing({shellId:"pwsh",rawInput:true},"\x1b[20;1R","linux")==="\x1b[20;1R")
check("termEmuSend filters before writing",/function termEmuSend\(tab,data\)\{\ndata=termEmuOutgoing\(/.test(EMU))
check("the new session button stays visible at the end of the tab strip",/\.terminal-tab-new\{position:sticky;right:0;/.test(CSS))
check("tabs in the strip shrink instead of pushing the button out",/\.terminal-panel-tabs-row \.terminal-tab\{flex:0 1 auto;min-width:72px\}/.test(CSS))
check("the import chip has a style",/\.term-job-block-import\{/.test(CSS))
check("terminal.css stays WebKitGTK safe",!/:has\(|color-mix\(|@container/.test(CSS))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed  ->  "+(error&&error.stack||error));process.exit(1)})
