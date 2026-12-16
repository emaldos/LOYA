const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL_SOURCE=read("UI","js","components","terminal.js")
const MINI_SOURCE=TERMINAL_SOURCE+"\n"+read("UI","js","windows","mini-terminal.js")
const FIXTURES=path.join(ROOT,"tests","fixtures","terminal")
const MARKER_RE=/LOYA_JOB|__END__|printf|%s\|/
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
function plain(text){return String(text).replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]/g,"").replace(/\r/g,"")}
function element(id){
return {id,value:"",textContent:"",innerHTML:"",dataset:{},style:{},scrollTop:0,scrollHeight:0,clientHeight:0,clientWidth:0,disabled:false,classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(){},setAttribute(){},focus(){}}
}
function loadMain(shellId,cols){
const writes=[]
const context={console,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(TERMINAL_SOURCE+"\n;this.T=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide"])context[name]=()=>{}
context.T.platform="linux"
const tab={sessionId:"s1",shellId,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols,rows:30}
context.T.tabs=[tab]
context.T.activeId="s1"
return {context,tab,writes,append:(text)=>context.termAppend("s1",text),control:(key)=>context.termSendControl(key),submit:(jobId,command)=>{context.termNewJobId=()=>jobId;context.termSubmitCommand(command)}}
}
function loadMini(shellId,cols){
const writes=[]
const elements={}
const get=(id)=>elements[id]=elements[id]||element(id)
const context={console,Promise,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},
document:{hidden:false,getElementById:get,createElement:()=>element("new"),querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:element("body")},
window:{addEventListener(){}},navigator:{},requestAnimationFrame:()=>0,showToast(){},appConfirm:()=>Promise.resolve(true),
bridgeCall:(name,args)=>{if(name==="miniTerminal.run")writes.push(args[3]);return Promise.resolve(true)},miniState:{locked:false,tab:"terminal",collapsed:false},miniNoteActivity(){},miniLock(){}}
vm.createContext(context)
vm.runInContext(MINI_SOURCE+"\n;this.T=termState",context,{filename:"mini-terminal-page.js"})
context.T.platform="linux"
const tab=context.miniTermNewState({session_id:"s1",shell_id:shellId,cols,rows:20})
context.T.tabs.push(tab)
context.T.activeId="s1"
return {context,tab,writes,append:(text)=>context.miniTermAppend(tab,text),control:()=>{if(tab.activeJob)tab.activeJob.interrupted=true},submit:(jobId,command)=>{context.termNewJobId=()=>jobId;context.miniTermSubmitTo(tab,command,"terminal")}}
}
const VIEWS={main:loadMain,mini:loadMini}
for(const name of ["zsh_skel","zsh_skel_narrow","bash_skel"]){
const fixture=JSON.parse(fs.readFileSync(path.join(FIXTURES,name+".json"),"utf8"))
for(const [view,load] of Object.entries(VIEWS)){
const run=load(fixture.shell,fixture.cols)
const leaks=[]
const backgroundLines=[]
let current=null
fixture.events.forEach((event)=>{
if(event.out!==undefined){
run.append(event.out)
const shown=plain(run.tab.buffer)
if(MARKER_RE.test(shown))leaks.push({command:current&&current.submit,shown:shown.slice(-160)})
if(current&&/&$/.test(current.submit)&&run.tab.activeJob&&!run.tab.activeJob.echoDone)backgroundLines.push(shown.split("\n").pop())
return
}
if(event.control!==undefined){run.control(event.control);return}
current=event
run.submit(event.jobId,event.submit)
})
check(name+" ("+view+"): no marker text shows at any point of the recording",leaks.length===0,JSON.stringify(leaks[0]))
if(fixture.events.some((event)=>event.submit==="sleep 0.1 &")){
const typed="└─$ sleep 0.1 &"
check(name+" ("+view+"): the background command line was seen while its echo arrived",backgroundLines.length>5,String(backgroundLines.length))
const wrong=backgroundLines.find((line)=>typed.indexOf(line.trimEnd())!==0)
check(name+" ("+view+"): the line only ever shows the typed background command",wrong===undefined,JSON.stringify(wrong))
check(name+" ("+view+"): the whole background command is shown before its output",backgroundLines.some((line)=>line.trimEnd()===typed),JSON.stringify(backgroundLines[backgroundLines.length-1]))
}
}
}
const BASH_PROMPT="user@kali:~$ "
const CASES=[
{name:"a background command",command:"sleep 1 &",output:"[1] 4242\r\n"},
{name:"a background command with no space before the ampersand",command:"sleep 1&",output:"[1] 4242\r\n"},
{name:"a command ending in an empty line",command:"echo one\n",typed:"echo one",output:"one\r\n"}
]
for(const [view,load] of Object.entries(VIEWS)){
for(const entry of CASES){
const probe=load("bash",120)
probe.append(BASH_PROMPT)
probe.submit("jbg1",entry.command)
const sent=probe.writes[0]
const bare=sent.indexOf(" printf '__LOYA_JOB__")>=0&&sent.indexOf(";printf")<0
check(view+": "+entry.name+" is sent with a marker that has no semicolon",bare,JSON.stringify(sent))
const echoed=sent.replace(/\n$/,"").split("\n").join("\r\n> ")
const stream=echoed+"\r\n"+entry.output+"__LOYA_JOB__jbg1|0|/home/user__END__\r\n"+BASH_PROMPT
let worst=""
for(let split=1;split<stream.length&&!worst;split++){
const run=load("bash",120)
run.append(BASH_PROMPT)
run.submit("jbg1",entry.command)
run.append(stream.slice(0,split))
if(MARKER_RE.test(plain(run.tab.buffer)))worst="first part, split at "+split+": "+JSON.stringify(plain(run.tab.buffer))
run.append(stream.slice(split))
if(MARKER_RE.test(plain(run.tab.buffer)))worst="whole, split at "+split+": "+JSON.stringify(plain(run.tab.buffer))
if(run.tab.activeJob!==null||run.tab.lastExitCode!==0)worst="job not finished, split at "+split
}
check(view+": "+entry.name+" never shows marker text when split at any byte",worst==="",worst)
}
const steady=load("bash",120)
steady.append(BASH_PROMPT)
steady.submit("jbg2","sleep 1 &")
steady.append("sleep 1 & printf '__LOYA_JOB__%s|%s|%s__END__\\n' 'jbg2' \"$?\" \"$PWD\"\r\n[1] 4242\r\nloading pr")
check(view+": output after the echo keeps a word that looks like the marker start",plain(steady.tab.buffer).split("\n").pop()==="loading pr",JSON.stringify(plain(steady.tab.buffer)))
const plainJob=load("bash",120)
plainJob.append(BASH_PROMPT)
plainJob.submit("jbg3","echo pr")
plainJob.append("echo pr")
check(view+": a command without an ampersand keeps its last word while its echo arrives",plain(plainJob.tab.buffer)===BASH_PROMPT+"echo pr",JSON.stringify(plain(plainJob.tab.buffer)))
}
console.log("terminal_marker_background: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
