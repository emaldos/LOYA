const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","terminal.js")+"\n"+read("UI","js","windows","mini-terminal.js")+"\n;this.T=termState"
const FIXTURES=path.join(ROOT,"tests","fixtures","terminal")
const MARKER_RE=/LOYA_JOB|LoyaOk|__END__|printf|__lj|%s\|/
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
function plain(text){return String(text).replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]/g,"").replace(/\r/g,"")}
function shownPrompt(run){return run.context.termEmulateLine(run.tab.pendingRaw||"",run.tab.cols).plain.trimEnd()}
function element(id){
return {id,value:"",textContent:"",innerHTML:"",dataset:{},style:{},scrollTop:0,scrollHeight:0,clientHeight:0,clientWidth:0,disabled:false,classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(){},setAttribute(){},focus(){}}
}
function loadMini(platform,shellId,cols){
const elements={}
const get=(id)=>elements[id]=elements[id]||element(id)
const context={console,Promise,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},
document:{hidden:false,getElementById:get,createElement:()=>element("new"),querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:element("body")},
window:{addEventListener(){}},navigator:{},requestAnimationFrame:()=>0,showToast(){},appConfirm:()=>Promise.resolve(true),
bridgeCall:()=>Promise.resolve(true),miniState:{locked:false,tab:"terminal",collapsed:false},miniNoteActivity(){},miniLock(){}}
vm.createContext(context)
vm.runInContext(SOURCE,context,{filename:"mini-terminal-page.js"})
context.T.platform=platform
const tab=context.miniTermNewState({session_id:"s1",shell_id:shellId,cols,rows:20})
context.T.tabs.push(tab)
context.T.activeId="s1"
return {context,tab}
}
function submit(run,jobId,command){
run.context.termNewJobId=()=>jobId
run.context.miniTermSubmitTo(run.tab,command,"terminal")
}
function replayFixture(fixture,clearAt){
const run=loadMini("linux",fixture.shell,fixture.cols)
const leaks=[]
const firstLines={}
let submitIndex=0
let promptBeforeClear=""
fixture.events.forEach((event,eventIndex)=>{
if(event.out!==undefined){
run.context.miniTermAppend(run.tab,event.out)
const shown=plain(run.tab.buffer)
if(MARKER_RE.test(shown))leaks.push({eventIndex,submitIndex:submitIndex-1,shown})
if(submitIndex-1===clearAt)firstLines[clearAt]=shown.split("\n")[0]
return
}
if(event.control!==undefined){if(run.tab.activeJob)run.tab.activeJob.interrupted=true;return}
if(submitIndex===clearAt){
const lastLine=plain(run.tab.buffer).split("\n").pop()
promptBeforeClear=shownPrompt(run)
run.context.miniTermClear()
check(fixture.name+": Clear before command "+clearAt+" keeps only the prompt line",plain(run.tab.buffer)===lastLine&&shownPrompt(run)===promptBeforeClear&&promptBeforeClear.length>0,JSON.stringify(plain(run.tab.buffer)))
}
submitIndex++
submit(run,event.jobId,event.submit)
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
check(name+": no marker text after Clear before "+JSON.stringify(event.submit),added.length===0,added.length?JSON.stringify(added[0].shown.slice(0,200)):"")
const typed=event.submit.split("\n")[0].replace(/\s*#.*$/,"")
if(!/^(?:clear|reset)$/.test(typed))check(name+": the first line after Clear is the prompt and "+JSON.stringify(typed),cleared.firstLine===cleared.promptBeforeClear+" "+typed,JSON.stringify(cleared.firstLine))
check(name+": no job is left running after Clear before "+JSON.stringify(event.submit),cleared.run.tab.activeJob===null)
})
}
const narrow=Object.assign(JSON.parse(fs.readFileSync(path.join(FIXTURES,"zsh_skel_narrow.json"),"utf8")),{name:"zsh_skel_narrow"})
const narrowLeaks=replayFixture(narrow,0).leaks
check("zsh at 40 columns: the wrapped echo after Clear never shows the marker",narrowLeaks.length===0,narrowLeaks.length?JSON.stringify(narrowLeaks[0].shown.slice(0,200)):"")
const POWERSHELL_PROMPT="PS C:\\Users\\tester> "
function powerShellEcho(jobId,command,output){
return command+' ;$LoyaOk=$?;Write-Output "__LOYA_JOB__'+jobId+'|$(if($LoyaOk){0}elseif($LASTEXITCODE){$LASTEXITCODE}else{1})|$($PWD.Path)__END__"\r\n'+output+"\r\n__LOYA_JOB__"+jobId+"|0|C:\\Users\\tester__END__\r\n"+POWERSHELL_PROMPT
}
for(const chunkSize of [0,1,7,64]){
const run=loadMini("windows","powershell",80)
const feed=(text)=>{
const leaks=[]
const size=chunkSize||text.length
for(let at=0;at<text.length;at+=size){
run.context.miniTermAppend(run.tab,text.slice(at,at+size))
if(MARKER_RE.test(plain(run.tab.buffer)))leaks.push(plain(run.tab.buffer))
}
return leaks
}
feed(POWERSHELL_PROMPT)
submit(run,"jps01","echo one")
feed(powerShellEcho("jps01","echo one","one"))
run.context.miniTermClear()
check("powershell (chunks of "+chunkSize+"): Clear keeps the prompt line",plain(run.tab.buffer)===POWERSHELL_PROMPT,JSON.stringify(plain(run.tab.buffer)))
submit(run,"jps02","echo two")
const leaks=feed(powerShellEcho("jps02","echo two","two"))
check("powershell (chunks of "+chunkSize+"): no marker text after Clear",leaks.length===0,JSON.stringify(leaks[0]))
check("powershell (chunks of "+chunkSize+"): the prompt and the command show after Clear",plain(run.tab.buffer)===POWERSHELL_PROMPT+"echo two\ntwo\n"+POWERSHELL_PROMPT,JSON.stringify(plain(run.tab.buffer)))
check("powershell (chunks of "+chunkSize+"): the job after Clear finishes",run.tab.activeJob===null&&run.tab.lastExitCode===0)
}
const typedClear=loadMini("windows","powershell",80)
typedClear.context.miniTermAppend(typedClear.tab,"old line\r\n"+POWERSHELL_PROMPT)
submit(typedClear,"jps03","Clear-Host")
check("a typed clear command empties the panel but keeps the prompt line",plain(typedClear.tab.buffer)===POWERSHELL_PROMPT,JSON.stringify(plain(typedClear.tab.buffer)))
check("a typed clear command starts its job at the top of the panel",!!typedClear.tab.activeJob&&typedClear.tab.activeJob.startIdx===0)
typedClear.context.miniTermAppend(typedClear.tab,'Clear-Host ;$LoyaOk=$?;Write-Output "__LOYA_JOB__jps03|0|x__END__"\r\n\x0c__LOYA_JOB__jps03|0|C:\\Users\\tester__END__\r\n'+POWERSHELL_PROMPT)
check("the shell's own clear still leaves only the new prompt",plain(typedClear.tab.buffer)===POWERSHELL_PROMPT&&typedClear.tab.activeJob===null,JSON.stringify(plain(typedClear.tab.buffer)))
const emptyClear=loadMini("windows","powershell",80)
emptyClear.context.miniTermAppend(emptyClear.tab,"line one\r\nline two\r\n")
emptyClear.context.miniTermClear()
check("Clear with no pending line empties the panel",emptyClear.tab.buffer===""&&emptyClear.tab.visible===""&&emptyClear.tab.pendingRaw==="")
console.log("mini_terminal_clear: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
