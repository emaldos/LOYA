const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const FIXTURES=path.join(ROOT,"tests","fixtures","terminal")
const MARKER_RE=/LOYA_JOB|LoyaOk|__END__|printf|__lj|%s\|/
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
function plain(text){return String(text).replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]/g,"").replace(/\r/g,"")}
function loadTerminal(platform,shellId,cols){
const writes=[]
const context={console,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.T=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide"])context[name]=()=>{}
context.T.platform=platform
const tab={sessionId:"s1",shellId,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols,rows:30}
context.T.tabs=[tab]
context.T.activeId="s1"
return {context,tab,writes}
}
function shownPrompt(run){return run.context.termEmulateLine(run.tab.pendingRaw||"",run.tab.cols).plain.trimEnd()}
function submit(run,jobId,command){
run.context.termNewJobId=()=>jobId
run.context.termSubmitCommand(command)
}
function replayFixture(fixture,clearAt){
const run=loadTerminal("linux",fixture.shell,fixture.cols)
const leaks=[]
const firstLines={}
let submitIndex=0
let promptBeforeClear=""
fixture.events.forEach((event,eventIndex)=>{
if(event.out!==undefined){
run.context.termAppend("s1",event.out)
const shown=plain(run.tab.buffer)
if(MARKER_RE.test(shown))leaks.push({eventIndex,submitIndex:submitIndex-1,shown})
if(submitIndex-1===clearAt)firstLines[clearAt]=shown.split("\n")[0]
return
}
if(event.control!==undefined){run.context.termSendControl(event.control);return}
if(submitIndex===clearAt){
const lastLine=plain(run.tab.buffer).split("\n").pop()
promptBeforeClear=shownPrompt(run)
run.context.termClearOutput()
check(fixture.name+": Clear output before command "+clearAt+" keeps only the prompt line",plain(run.tab.buffer)===lastLine&&shownPrompt(run)===promptBeforeClear&&promptBeforeClear.length>0,JSON.stringify(plain(run.tab.buffer)))
}
submitIndex++
submit(run,event.jobId,event.submit)
if(event.sent!==undefined)check(fixture.name+": the line sent for "+JSON.stringify(event.submit)+" is the recorded one",run.writes[run.writes.length-1]===event.sent,JSON.stringify(run.writes[run.writes.length-1]))
})
return {run,leaks,firstLine:firstLines[clearAt],promptBeforeClear}
}
for(const name of ["zsh_skel_narrow","zsh_skel","bash_skel"]){
const fixture=Object.assign(JSON.parse(fs.readFileSync(path.join(FIXTURES,name+".json"),"utf8")),{name})
const submits=fixture.events.filter((event)=>event.submit!==undefined)
const baseline=replayFixture(fixture,-1)
const baselineLeakEvents=new Set(baseline.leaks.map((leak)=>leak.eventIndex))
submits.forEach((event,clearAt)=>{
const cleared=replayFixture(fixture,clearAt)
const added=cleared.leaks.filter((leak)=>!baselineLeakEvents.has(leak.eventIndex))
check(name+": no marker text after Clear output before "+JSON.stringify(event.submit),added.length===0,added.length?JSON.stringify(added[0].shown.slice(0,200)):"")
const typed=event.submit.split("\n")[0].replace(/\s*#.*$/,"")
if(!/^(?:clear|reset)$/.test(typed))check(name+": the first line after Clear output is the prompt and "+JSON.stringify(typed),cleared.firstLine===cleared.promptBeforeClear+" "+typed,JSON.stringify(cleared.firstLine))
check(name+": no job is left running after Clear output before "+JSON.stringify(event.submit),cleared.run.tab.activeJob===null)
})
}
const POWERSHELL_PROMPT="PS C:\\Users\\tester> "
for(const [name,typed] of [["Clear-Host","Clear-Host"],["cls","cls"],["clear","clear"]]){
const run=loadTerminal("windows","powershell",120)
run.context.termAppend("s1","old line\r\n"+POWERSHELL_PROMPT)
submit(run,"jclr01",typed)
check("typing "+name+" empties the panel but keeps the prompt line",plain(run.tab.buffer)===POWERSHELL_PROMPT&&run.tab.visible==="",JSON.stringify(plain(run.tab.buffer)))
check("typing "+name+" still sends the command",run.writes[run.writes.length-1].indexOf(typed)===0)
run.context.termAppend("s1","\x0c__LOYA_JOB__jclr01|0|C:\\Users\\tester__END__\r\n"+POWERSHELL_PROMPT)
check("after "+name+" the shell's own clear leaves only the new prompt",plain(run.tab.buffer)===POWERSHELL_PROMPT&&run.tab.activeJob===null,JSON.stringify(plain(run.tab.buffer)))
}
const keyed=loadTerminal("linux","bash",120)
keyed.context.termAppend("s1","old line\r\nuser@kali:~$ ")
keyed.context.termClearOutput()
check("Clear output keeps a plain bash prompt",keyed.tab.buffer==="user@kali:~$ "&&keyed.tab.pendingRaw==="user@kali:~$ ",JSON.stringify(keyed.tab.buffer))
keyed.context.termAppend("s1","ls\r\nfile.txt\r\nuser@kali:~$ ")
check("output after Clear output continues on the kept prompt line",plain(keyed.tab.buffer)==="user@kali:~$ ls\nfile.txt\nuser@kali:~$ ",JSON.stringify(plain(keyed.tab.buffer)))
const empty=loadTerminal("linux","bash",120)
empty.context.termAppend("s1","line one\r\nline two\r\n")
empty.context.termClearOutput()
check("Clear output with no pending line empties the panel",empty.tab.buffer===""&&empty.tab.visible===""&&empty.tab.pendingRaw==="")
check("Ctrl+L, the Clear output button, the tab menu and a typed clear all use the same clear",/if\(key==="l"\)\{e\.preventDefault\(\);termClearOutput\(\);return\}/.test(SOURCE)&&/getElementById\("terminalClearBtn"\)\.addEventListener\("click",termClearOutput\)/.test(SOURCE)&&/if\(termIsClearCommand\(val\)\)termClearOutput\(\)/.test(SOURCE)&&/label:"Clear output"[^}]*termClearOutput\(\)/.test(SOURCE))
check("the mini terminal clears through the same prompt keeping reset",/function miniTermResetOutput\(tab\)\{\ntermResetKeepPrompt\(tab\)\n\}/.test(fs.readFileSync(path.join(ROOT,"UI","js","windows","mini-terminal.js"),"utf8")))
console.log("terminal_clear_prompt: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
