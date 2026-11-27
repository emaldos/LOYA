const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const input={value:"",selectionStart:0,selectionEnd:0,setSelectionRange(start,end){this.selectionStart=start;this.selectionEnd=end},focus(){}}
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:(id)=>id==="terminalInput"?input:null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall:()=>Promise.resolve(null),showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho"])context[name]=()=>{}
const api=(name)=>context[name]||(()=>{throw new Error(name+" is missing")})
const safe=(fn)=>{try{return fn()}catch(error){return "error: "+error.message}}
const loop="for i in 1 2\ndo echo $i\ndone"
eq("summary of a one line command",safe(()=>api("termCommandSummary")("nmap -sV 10.0.0.5")),{first:"nmap -sV 10.0.0.5",extra:0})
eq("summary of a three line command",safe(()=>api("termCommandSummary")(loop)),{first:"for i in 1 2",extra:2})
eq("summary ignores trailing newlines and CRLF",safe(()=>api("termCommandSummary")("a\r\nb\r\n\r\n")),{first:"a",extra:1})
eq("summary html escapes and adds the badge",safe(()=>api("termCommandSummaryHtml")("echo <x>\nls")),"echo &lt;x&gt;<span class=\"term-cmd-more\">+1 line</span>")
eq("summary html has no badge for one line",safe(()=>api("termCommandSummaryHtml")("ls -la")),"ls -la")
const canRecall=(value,start,end,direction)=>safe(()=>api("termHistoryCanRecall")(value,start,end,direction))
check("a single line input recalls in both directions",canRecall("ls",1,1,-1)===true&&canRecall("ls",1,1,1)===true)
check("Up recalls from the first line of a multi line input",canRecall("a\nb",1,1,-1)===true)
check("Down does not recall from the first line",canRecall("a\nb",1,1,1)===false)
check("Up does not recall from the last line",canRecall("a\nb",3,3,-1)===false)
check("Down recalls from the last line",canRecall("a\nb",3,3,1)===true)
check("a middle line recalls in neither direction",canRecall("a\nb\nc",3,3,-1)===false&&canRecall("a\nb\nc",3,3,1)===false)
check("a selection recalls only when it starts on the first line or ends on the last",canRecall("a\nb",0,3,-1)===true&&canRecall("a\nb",0,3,1)===true&&canRecall("a\nb\nc",1,3,1)===false)
const tab={sessionId:"s1",shellId:"shell",history:["whoami",loop],historyIdx:null,buffer:"",visible:"",pendingRaw:"",jobHistory:[],listings:[]}
context.__termState.tabs=[tab]
context.__termState.activeId="s1"
safe(()=>api("termRecallHistory")(-1))
eq("Up recalls a multi line command whole",input.value,loop)
safe(()=>api("termRecallHistory")(-1))
eq("Up again goes to the older entry",input.value,"whoami")
safe(()=>api("termRecallHistory")(1))
eq("Down brings the multi line command back whole",input.value,loop)
const extract=(reply)=>safe(()=>api("termExtractCommand")(reply))
eq("the whole fenced block is kept, comments dropped","\n"+extract("Try this:\n```bash\n# scan the host\nnmap -sV {IPv4}\nnmap -p- {IPv4}\n```\nThen look."),"\nnmap -sV {IPv4}\nnmap -p- {IPv4}")
eq("prompt markers are stripped from each line",extract("```\n$ cd /tmp\n$ ls\n```"),"cd /tmp\nls")
eq("indentation inside a loop is kept",extract("```sh\nfor h in a b\ndo\n  ping -c1 $h\ndone\n```"),"for h in a b\ndo\n  ping -c1 $h\ndone")
eq("a one line block is still one line",extract("```\nwhoami\n```"),"whoami")
eq("no fenced block gives nothing",extract("just text"),"")
const row=(job)=>safe(()=>api("termJobRowHtml")(Object.assign({state:"done",exit_code:0,job_key:"k1",session_id:"s1",source:"terminal",started_at:null,ended_at:null},job)))
const multiRow=row({command:loop})
check("a multi line job row shows the first line",multiRow.indexOf(">for i in 1 2<")>=0,multiRow)
check("a multi line job row has an expandable +N lines badge",/class="term-cmd-more terminal-job-expand" data-action="expand"[^>]*>\+2 lines</.test(multiRow),multiRow)
check("a multi line job row carries the whole command for expanding",multiRow.indexOf('<span class="terminal-job-cmd-full">for i in 1 2\ndo echo $i\ndone</span>')>=0,multiRow)
check("the job row tooltip has the whole command",multiRow.indexOf('title="for i in 1 2\ndo echo $i\ndone"')>=0,multiRow)
const singleRow=row({command:"whoami"})
check("a one line job row has no badge and no expanded copy",singleRow.indexOf("term-cmd-more")<0&&singleRow.indexOf("terminal-job-cmd-full")<0,singleRow)
const batchRow=row({command:"echo a\necho b",label:"sweep",source:"batch"})
check("a batch row keeps its label and gets the badge",batchRow.indexOf(">sweep  |  echo a<")>=0&&batchRow.indexOf("+1 line")>=0,batchRow)
check("job row html is escaped",row({command:"echo <b>\n<i>"}).indexOf("<b>")<0)
const block=safe(()=>api("termJobBlockOpenHtml")({jobId:"j1",command:loop,startedAt:1,endedAt:2,exitCode:0,folded:false}))
check("a job block shows the first line with the badge",block.indexOf('<span class="term-job-block-cmd" title="for i in 1 2\ndo echo $i\ndone">for i in 1 2<span class="term-cmd-more">+2 lines</span></span>')>=0,block)
check("the Jobs menu offers to edit a command before running it",/label:"Edit before running"[^\n]*termStageCommand\(job\.command/.test(SOURCE))
check("the suggest list no longer cuts multi line commands to \" ...\"",SOURCE.indexOf('indexOf("\\n")!==-1?" ...":""')<0)
check("arrow keys no longer ignore history whenever the input has a newline",SOURCE.indexOf('if(input.value.includes("\\n"))return')<0)
console.log("terminal_multiline: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
