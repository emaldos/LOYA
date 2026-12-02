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
check("the closer line carries the end marker of the same job",writes[2]==="'@ | Set-Content out.txt"+context.termJobEpilogue("pwsh",jobId)+context.termSubmitNewline("pwsh"),JSON.stringify(writes[2]))
check("the lines stay one job with the whole command",tab.activeJob&&tab.activeJob.jobId===jobId&&tab.activeJob.command==="$body = @'\nline one\n'@ | Set-Content out.txt")
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
