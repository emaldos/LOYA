const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const ESC="\x1b"
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function loadTerminal(){
const writes=[]
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide"])context[name]=()=>{}
context.__termState.platform="linux"
return {context,state:context.__termState,writes}
}
function newTab(terminal,shellId){
const tab={sessionId:"s1",shellId,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols:120,rows:30}
terminal.state.tabs=[tab]
terminal.state.activeId="s1"
return tab
}
function plain(text){return String(text).replace(/\x1b\[[0-9;?]*[A-Za-z]/g,"").replace(/\r/g,"")}
const terminal=loadTerminal()
const lastClearEnd=terminal.context.termLastClearEnd||(()=>-2)
const isClear=terminal.context.termIsClearCommand||(()=>false)
check("no clear sequence gives -1",lastClearEnd("plain text\n"+ESC+"[31mred"+ESC+"[0m")===-1)
check("ESC[2J is a clear",lastClearEnd("a"+ESC+"[2Jb")===5)
check("ESC[3J is a clear",lastClearEnd("a"+ESC+"[3Jb")===5)
check("ESC c is a clear",lastClearEnd("a"+ESC+"cb")===3)
check("form feed (cmd cls over a pipe) is a clear",lastClearEnd("a\x0cb")===2)
check("the last of several clears wins",lastClearEnd(ESC+"[H"+ESC+"[2J"+ESC+"[3Jtail")===11)
check("ESC[J (clear to end of screen) is not a full clear",lastClearEnd("a"+ESC+"[Jb")===-1&&lastClearEnd("a"+ESC+"[0Jb")===-1&&lastClearEnd("a"+ESC+"[1Jb")===-1)
check("typed clear commands are recognised",["clear","cls","Clear-Host","CLEAR-HOST","reset","  clear  ","tput clear","tput   clear"].every(isClear))
check("other commands are not clear commands",!["clear.sh","clearx","cls /q","echo clear","clear && ls","reset --soft",""].some(isClear))
const otherAnsi=vm.runInContext("TERM_ANSI_OTHER_RE",terminal.context)
check("ESC c and form feed are stripped from line view rendering",("a"+ESC+"cb\x0cc").replace(otherAnsi,"")==="abc")
const sequences={"ESC[2J":ESC+"[H"+ESC+"[2J","ESC[3J":ESC+"[3J","ESC c":ESC+"c","form feed":"\x0c"}
for(const [name,sequence] of Object.entries(sequences)){
const whole="old output line\nmore old text"+sequence+"after the clear\n$ "
let allSplitsClear=true
let failure=""
for(let split=1;split<whole.length;split++){
const tab=newTab(terminal,"shell")
terminal.context.termAppend("s1","earlier line\n")
terminal.context.termAppend("s1",whole.slice(0,split))
terminal.context.termAppend("s1",whole.slice(split))
const shown=plain(tab.buffer)
if(/old|earlier/.test(shown)||shown.indexOf("after the clear")<0){allSplitsClear=false;failure="split at "+split+": "+JSON.stringify(shown);break}
}
check(name+" clears the panel when split at every byte position",allSplitsClear,failure)
}
const cmdTab=newTab(terminal,"cmd")
terminal.context.termAppend("s1","C:\\>dir\r\nold listing\r\n")
terminal.context.termNewJobId=()=>"jcls1"
terminal.context.termSubmitCommand("cls")
check("typing cls clears the panel before any output arrives",cmdTab.buffer==="",JSON.stringify(cmdTab.buffer))
check("cls is still sent to the shell",terminal.writes[terminal.writes.length-1].startsWith("cls"))
terminal.context.termAppend("s1","\x0c__LOYA_JOB__jcls1|0|C:\\__END__\r\nC:\\>")
const clsRecord=cmdTab.jobHistory.find((job)=>job.jobId==="jcls1")
check("the cls job still finishes after the shell clears",clsRecord&&clsRecord.exitCode===0&&cmdTab.activeJob===null,JSON.stringify(clsRecord))
check("only the new prompt is left after cls",plain(cmdTab.buffer)==="C:\\>",JSON.stringify(cmdTab.buffer))
const markerTab=newTab(terminal,"cmd")
terminal.context.termNewJobId=()=>"jrun2"
terminal.context.termSubmitCommand("type report.txt")
terminal.context.termAppend("s1","some text\r\n\x0cpage two\r\n__LOYA_JOB__jrun2|3|C:\\__END__\r\nC:\\>")
const markerRecord=markerTab.jobHistory.find((job)=>job.jobId==="jrun2")
check("a job marker after a clear in the same chunk resolves the job",markerRecord&&markerRecord.exitCode===3&&markerTab.activeJob===null,JSON.stringify(markerRecord))
const beforeTab=newTab(terminal,"cmd")
terminal.context.termNewJobId=()=>"jrun3"
terminal.context.termSubmitCommand("echo done")
terminal.context.termAppend("s1","done\r\n__LOYA_JOB__jrun3|0|C:\\__END__\r\n\x0cC:\\>")
check("a job marker before a clear in the same chunk is not lost",beforeTab.activeJob===null&&beforeTab.lastExitCode===0)
const runningTab=newTab(terminal,"cmd")
terminal.context.termNewJobId=()=>"jrun4"
terminal.context.termSubmitCommand("ping -t host")
terminal.context.termAppend("s1","Reply from host\r\n")
terminal.context.termClearOutput()
terminal.context.termAppend("s1","__LOYA_JOB__jrun4|1|C:\\__END__\r\n")
const runningRecord=runningTab.jobHistory.find((job)=>job.jobId==="jrun4")
check("the Clear button during a running job keeps that job's record",runningRecord&&runningRecord.exitCode===1&&runningRecord.startIdx===0,JSON.stringify(runningRecord))
const textTab=newTab(terminal,"shell")
terminal.context.termAppend("s1","keep this\n"+ESC+"[2Kline cleared, panel kept\n")
check("other erase sequences do not clear the panel",plain(textTab.buffer).indexOf("keep this")>=0)
console.log("terminal_clear: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
