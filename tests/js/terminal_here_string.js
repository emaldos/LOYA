const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const writes=[]
const input={value:"",selectionStart:0,selectionEnd:0,setSelectionRange(){},focus(){}}
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:(id)=>id==="terminalInput"?input:null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall:(name,args)=>{if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)},showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRecordJobStart","termRecordJobOffset","termInvalidateRender"])context[name]=()=>{}
const open=(text)=>context.termPowerShellLineState(text).open
check("a line ending in @\" opens a here-string",open("$body = @\""))
check("a line ending in @' opens a here-string",open("$body = @'"))
check("trailing spaces after the opener still open it",open("$body = @'  "))
check("the closer at the start of a line closes it",!open("$body = @\"\nline one\n\"@"))
check("a closer with a pipe after it closes it",!open("@'\ntext\n'@ | Set-Content a.txt"))
check("lines inside stay open",open("$body = @\"\nline one\nline two"))
check("an indented closer does not close it",open("$x = @'\n  '@"))
check("the other quote's closer does not close it",open("$x = @'\n\"@"))
check("an opener inside a string is not a here-string",!open("Write-Output 'mail@'")&&!open("Write-Output \"a@\""))
check("an opener inside a comment is not a here-string",!open("ls # see @'"))
check("a plain command is not open",!open("Get-ChildItem C:\\"))
check("a second here-string after the first is tracked",open("$a = @'\nx\n'@\n$b = @\"\ny"))
check("CRLF input is read per line",!open("$a = @'\r\nx\r\n'@"))
check("termLineIsOpen covers PowerShell and POSIX",context.termLineIsOpen("pwsh","$a = @'")&&context.termLineIsOpen("bash","echo 'x")&&!context.termLineIsOpen("cmd","$a = @'"))
const tab={sessionId:"s1",shellId:"pwsh",history:[],historyIdx:null,buffer:"",visible:"",pendingRaw:"",jobHistory:[],listings:[]}
const epilogue=context.termJobEpilogue("pwsh","jx")
check("the opener line goes without the marker",context.termJobPayload(tab,"$body = @\"","jx")==="$body = @\"")
check("an open here-string keeps the job waiting for more lines",!!tab.continuation&&tab.continuation.jobId==="jx")
check("a closed here-string gets the marker after the closer",context.termJobPayload(tab,"$body = @\"\nhi\n\"@","jx")==="$body = @\"\nhi\n\"@"+epilogue)
check("closing clears the continuation",tab.continuation===null)
check("a plain PowerShell line still gets its marker",context.termJobPayload(tab,"Get-Date","jy")==="Get-Date"+context.termJobEpilogue("pwsh","jy"))
context.__termState.tabs=[tab]
context.__termState.activeId="s1"
tab.continuation=null
tab.activeJob=null
writes.length=0
context.termSubmitCommand("$body = @'")
const jobId=tab.activeJob&&tab.activeJob.jobId
context.termSubmitCommand("line one")
context.termSubmitCommand("'@ | Set-Content out.txt")
check("three writes for the three lines",writes.length===3,JSON.stringify(writes))
check("the opener and the body line are sent bare",writes[0]==="$body = @'"+context.termSubmitNewline("pwsh")&&writes[1]==="line one"+context.termSubmitNewline("pwsh"),JSON.stringify(writes))
check("the closer line carries the end marker of the same job and one empty line that ends the block",writes[2]==="'@ | Set-Content out.txt"+context.termJobEpilogue("pwsh",jobId)+context.termSubmitNewline("pwsh")+context.termSubmitNewline("pwsh"),JSON.stringify(writes[2]))
check("the lines stay one job with the whole command",tab.activeJob&&tab.activeJob.jobId===jobId&&tab.activeJob.command==="$body = @'\nline one\n'@ | Set-Content out.txt")
const calls=[]
context.bridgeCall=(name,args)=>{calls.push([name,args]);if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)}
for(const name of ["termCloseJobOffset","termFinalizeCapture"])context[name]=()=>{}
const islands=[]
context.showStatusIsland=(text)=>islands.push(text)
tab.continuation=null
tab.activeJob=null
tab.pendingRaw=""
writes.length=0
context.termSubmitCommand("$t=@'")
const openJob=tab.activeJob
check("an open here-string tells the user the shell waits and Ctrl+C cancels",islands.some((text)=>/Ctrl\+C cancels/.test(text)),JSON.stringify(islands))
tab.buffer="PS /home/kali> $t=@'\n"
let settled=0
for(let tick=0;tick<40;tick++){if(context.termQuietJob(tab))settled++}
check("a job waiting for the rest of a here-string is never sent to settle",settled===0,String(settled))
context.termSubmitCommand("first line")
context.termSubmitCommand("second line")
for(let tick=0;tick<40;tick++){if(context.termQuietJob(tab))settled++}
check("more body lines still never settle the job",settled===0&&tab.activeJob===openJob)
check("body lines carry no marker text",writes.slice(0,3).every((line)=>line.indexOf("__LOYA_JOB__")<0),JSON.stringify(writes))
context.termSubmitCommand("'@")
check("the closer carries the one marker of the same job",writes[3]==="'@"+context.termJobEpilogue("pwsh",openJob.jobId)+context.termSubmitNewline("pwsh")+context.termSubmitNewline("pwsh"),JSON.stringify(writes[3]))
check("after the closer the job can settle again",tab.continuation===null)
tab.activeJob=null
tab.continuation=null
tab.pendingRaw=">> "
writes.length=0
calls.length=0
context.termSubmitCommand("Write-Output \"len=$($u.Length)\"")
check("a line typed while PowerShell shows the >> prompt goes bare",writes.length===1&&writes[0]==="Write-Output \"len=$($u.Length)\""+context.termSubmitNewline("pwsh"),JSON.stringify(writes))
check("no job starts while PowerShell waits for more lines",tab.activeJob===null&&!calls.some(([name])=>name==="terminal.job_start"))
tab.pendingRaw="\x1b[32m>> \x1b[0m"
check("a coloured >> prompt is seen as waiting",context.termShellWaitsForMore(tab))
tab.pendingRaw="PS /home/kali> "
check("a normal prompt is not waiting",!context.termShellWaitsForMore(tab))
check("a bash tab with a > prompt is left to its own state",!context.termShellWaitsForMore({shellId:"bash",pendingRaw:"> "}))
writes.length=0
context.termSubmitCommand("Get-Date")
check("at a normal prompt the line gets its marker again",writes.length===1&&writes[0].indexOf("__LOYA_JOB__")>0)
tab.activeJob=null
tab.continuation=null
tab.pendingRaw=""
calls.length=0
context.termSubmitCommand("$t=@'")
const cancelled=tab.activeJob
context.termSendControl("\x03")
check("Ctrl+C during a here-string ends the waiting job",tab.activeJob===null&&tab.continuation===null)
check("Ctrl+C marks that job stopped, not orphaned",calls.some(([name,args])=>name==="terminal.job_mark"&&args[0]===cancelled.jobId&&args[1]==="killed"),JSON.stringify(calls))
check("Ctrl+C still reaches the shell",calls.some(([name,args])=>name==="terminal.write"&&args[1]==="\x03"))
tab.activeJob=null
tab.continuation=null
tab.pendingRaw=""
writes.length=0
context.termSubmitCommand("$t=@'\nline one\n'@")
check("a pasted here-string is one write with one marker and the closing empty line",writes.length===1&&writes[0].split("__LOYA_JOB__").length===2&&writes[0].endsWith(context.termSubmitNewline("pwsh")+context.termSubmitNewline("pwsh")),JSON.stringify(writes))
writes.length=0
context.termSubmitCommand("Get-Date")
check("a one line command gets no extra empty line",writes.length===1&&!writes[0].endsWith(context.termSubmitNewline("pwsh")+context.termSubmitNewline("pwsh")),JSON.stringify(writes))
check("no empty line for a bash multi line command",context.termPowerShellBlockEnd({shellId:"bash"},"a\nb")==="")
check("no empty line while the here-string is still open",context.termPowerShellBlockEnd(tab,"$t=@'\nmore")==="")
context.__termState.platform="linux"
const shortMarker=context.termJobEpilogue("pwsh","jab12")
check("pwsh on Linux uses the short marker function",shortMarker===" ;__lj jab12 $?",shortMarker)
check("Windows PowerShell keeps the full marker",context.termJobEpilogue("powershell","jab12").indexOf("$LoyaOk")>=0)
check("the echo of the short marker is hidden",context.termStripJobMarkers("PS /home/kali> Get-Date ;__lj jab12 $?\r\n","pwsh")==="PS /home/kali> Get-Date\r\n",JSON.stringify(context.termStripJobMarkers("PS /home/kali> Get-Date ;__lj jab12 $?\r\n","pwsh")))
check("the result line of the short marker is hidden",context.termStripJobMarkers("__LOYA_JOB__jab12|0|/home/kali__END__","pwsh")==="")
const partials=[" ;"," ;__l"," ;__lj ja"," ;__lj jab12 $"].map((tail)=>context.termStripPartialMarker("PS /home/kali> Get-Date"+tail,"pwsh"))
check("a short marker echo that is still streaming is hidden",partials.every((text)=>text==="PS /home/kali> Get-Date"),JSON.stringify(partials))
context.__termState.platform=""
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
