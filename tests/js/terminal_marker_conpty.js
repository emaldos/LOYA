const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL_SOURCE=read("UI","js","components","terminal.js")
const MINI_SOURCE=TERMINAL_SOURCE+"\n"+read("UI","js","windows","mini-terminal.js")
const FIXTURES=path.join(ROOT,"tests","fixtures","terminal")
const MARKER_RE=/LOYA_JOB|LoyaOk|__END__|__lj|\$LASTEXITCODE/
const PROMPT="PS C:\\WINDOWS>"
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
function plain(text){return String(text).replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]/g,"").replace(/\r/g,"")}
function element(id){
return {id,value:"",textContent:"",innerHTML:"",dataset:{},style:{},scrollTop:0,scrollHeight:0,clientHeight:0,clientWidth:0,disabled:false,classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(){},setAttribute(){},focus(){}}
}
function loadMain(platform,shellId,cols){
const writes=[]
const context={console,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{if(name==="terminal.write")writes.push(args[1]);return Promise.resolve(null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(TERMINAL_SOURCE+"\n;this.T=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide"])context[name]=()=>{}
context.T.platform=platform
const tab={sessionId:"s1",shellId,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols,rows:30}
context.T.tabs=[tab]
context.T.activeId="s1"
const exits={}
const resolve=context.termResolveJob
context.termResolveJob=(target,result)=>{exits[result.jobId]=result.exitCode;return resolve(target,result)}
return {context,tab,writes,exits,append:(text)=>context.termAppend("s1",text),submit:(jobId,command)=>{context.termNewJobId=()=>jobId;context.termSubmitCommand(command)}}
}
function loadMini(platform,shellId,cols,backend){
const writes=[]
const elements={}
const get=(id)=>elements[id]=elements[id]||element(id)
const context={console,Promise,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},
document:{hidden:false,getElementById:get,createElement:()=>element("new"),querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:element("body")},
window:{addEventListener(){}},navigator:{},requestAnimationFrame:()=>0,showToast(){},appConfirm:()=>Promise.resolve(true),
bridgeCall:(name,args)=>{if(name==="miniTerminal.run")writes.push(args[3]);return Promise.resolve(true)},miniState:{locked:false,tab:"terminal",collapsed:false},miniNoteActivity(){},miniLock(){}}
vm.createContext(context)
vm.runInContext(MINI_SOURCE+"\n;this.T=termState",context,{filename:"mini-terminal-page.js"})
context.T.platform=platform
const tab=context.miniTermNewState({session_id:"s1",shell_id:shellId,cols,rows:20,backend:backend||""})
context.T.tabs.push(tab)
context.T.activeId="s1"
const exits={}
const resolve=context.miniTermResolve
context.miniTermResolve=(target,result)=>{exits[result.jobId]=result.exitCode;return resolve(target,result)}
return {context,tab,writes,exits,append:(text)=>context.miniTermAppend(tab,text),submit:(jobId,command)=>{context.termNewJobId=()=>jobId;context.miniTermSubmitTo(tab,command,"terminal")}}
}
function replay(fixture,load,chunkSize){
const run=load()
const leaks=[]
const lonePrompts=[]
const sent=[]
fixture.events.forEach((event)=>{
if(event.out===undefined){
const before=run.writes.length
run.submit(event.jobId,event.submit)
sent.push({want:event.sent,got:run.writes.slice(before).join("")})
return
}
const size=chunkSize||event.out.length
for(let at=0;at<event.out.length;at+=size){
run.append(event.out.slice(at,at+size))
const shown=plain(run.tab.buffer)
if(MARKER_RE.test(shown))leaks.push(shown.slice(-200))
}
if(/(?:^|\n)>>\s*$/.test(plain(run.tab.buffer))&&!run.tab.continuation)lonePrompts.push(plain(run.tab.buffer).slice(-80))
})
return {run,leaks,lonePrompts,sent,shown:plain(run.tab.buffer)}
}
const WANT_EXITS={jcq01:0,jcq02:1,jcq03:0,jcq04:0,jcq05:0,jcq06:3,jcq07:0,jcq08:0,jcq09:0}
const WANT_END=PROMPT+" echo after\nafter\n"+PROMPT
for(const name of ["conpty_powershell","conpty_powershell_narrow"]){
const fixture=JSON.parse(fs.readFileSync(path.join(FIXTURES,name+".json"),"utf8"))
const loaders={main:()=>loadMain("windows",fixture.shell,fixture.cols),mini:()=>loadMini("windows",fixture.shell,fixture.cols,fixture.backend)}
for(const [view,load] of Object.entries(loaders)){
const whole=replay(fixture,load,0)
const label=name+" ("+view+")"
check(label+": every line is sent the way it was recorded",whole.sent.every((line)=>line.got===line.want),JSON.stringify(whole.sent.find((line)=>line.got!==line.want)))
check(label+": every line ends with one carriage return and holds no line feed",whole.sent.every((line)=>/[^\r\n]\r$/.test(line.got)&&line.got.indexOf("\n")<0))
check(label+": the marker echo never shows",whole.leaks.length===0,JSON.stringify(whole.leaks[0]))
check(label+": no continuation prompt is left behind a finished command",whole.lonePrompts.length===0,JSON.stringify(whole.lonePrompts[0]))
check(label+": every job ends with its real exit code",JSON.stringify(whole.run.exits)===JSON.stringify(WANT_EXITS)&&whole.run.tab.activeJob===null,JSON.stringify(whole.run.exits))
check(label+": the panel ends with the last command, its output and the prompt",whole.shown.trimEnd()===WANT_END,JSON.stringify(whole.shown))
for(const chunkSize of [1,7,64]){
const chunked=replay(fixture,load,chunkSize)
check(label+" in chunks of "+chunkSize+": the panel ends the same way",chunked.shown.trimEnd()===WANT_END,JSON.stringify(chunked.shown))
check(label+" in chunks of "+chunkSize+": every job ends with its real exit code",JSON.stringify(chunked.run.exits)===JSON.stringify(WANT_EXITS),JSON.stringify(chunked.run.exits))
check(label+" in chunks of "+chunkSize+": the marker echo never shows",chunked.leaks.length===0,JSON.stringify(chunked.leaks[0]))
}
}
}
const wide=JSON.parse(fs.readFileSync(path.join(FIXTURES,"conpty_powershell.json"),"utf8"))
const upToClear=Object.assign({},wide,{events:wide.events.slice(0,wide.events.findIndex((event)=>event.jobId==="jcq08"))})
const transcript=replay(upToClear,()=>loadMain("windows","powershell",120),0).shown
const WANT_LINES=[PROMPT+" echo one","one",PROMPT+" Get-Item C:\\nothing-here-loya","+ Get-Item C:\\nothing-here-loya",PROMPT+" if($true){",">> 'in block'",">> }","in block",PROMPT+" $loyaText=@'",">> first line",">> '@",PROMPT+" echo $loyaText","first line",PROMPT+" cmd /c exit 3",PROMPT+" Write-Output ('long text '*12)"]
let from=0
const missing=WANT_LINES.find((line)=>{const at=transcript.split("\n").map((shown)=>shown.trimEnd()).indexOf(line,from);if(at<0)return true;from=at+1;return false})
check("the wide transcript holds each command once, in order, with its output",missing===undefined,JSON.stringify(missing)+" in "+JSON.stringify(transcript))
check("no command line is shown twice",WANT_LINES.filter((line)=>line.indexOf(PROMPT)===0).every((line)=>transcript.split("\n").filter((shown)=>shown.trimEnd()===line).length===1),JSON.stringify(transcript))
const pipe=loadMain("windows","powershell",120)
pipe.append("PS C:\\Users\\tester> ")
pipe.submit("jpipe1","echo one")
check("PowerShell on pipes still gets CR LF",/__END__"\r\n$/.test(pipe.writes[0]),JSON.stringify(pipe.writes[0]))
pipe.submit("jpipe2","if($true){\n'x'\n}")
check("a block on pipes keeps its line feeds and the closing empty line",pipe.writes[1].indexOf("if($true){\n'x'\n}")===0&&/\r\n\r\n$/.test(pipe.writes[1]),JSON.stringify(pipe.writes[1]))
const seen=loadMain("windows","powershell",120)
seen.append("\x1b[?9001h\x1b[?1004h")
seen.submit("jseen1","echo one")
check("a pseudoconsole is recognised from its first bytes",seen.tab.consoleSeen===true&&/__END__"\r$/.test(seen.writes[0]),JSON.stringify(seen.writes[0]))
seen.submit("jseen2","if($true){\n'x'\n}")
check("a block on a pseudoconsole is typed with Enter between its lines and no extra Enter",seen.writes[1].indexOf("if($true){\r'x'\r} ;")===0&&/[^\r]\r$/.test(seen.writes[1]),JSON.stringify(seen.writes[1]))
const consoleCmd=loadMain("windows","cmd",120)
consoleCmd.append("\x1b[?9001h\x1b[?1004h\x1b[?25lC:\\>\x1b[?25h")
consoleCmd.submit("jcmd1","ver")
check("cmd on a pseudoconsole keeps CR LF",/\r\n$/.test(consoleCmd.writes[0]),JSON.stringify(consoleCmd.writes[0]))
const linuxPwsh=loadMain("linux","pwsh",120)
linuxPwsh.append("\x1b[?25lPS /home/user> \x1b[?25h")
linuxPwsh.submit("jlin1","echo one")
check("PowerShell on Linux is not taken for a Windows pseudoconsole",linuxPwsh.tab.consoleSeen!==true&&/[^\r\n]\r$/.test(linuxPwsh.writes[0]),JSON.stringify(linuxPwsh.writes[0]))
const miniFresh=loadMini("windows","powershell",50,"conpty")
miniFresh.submit("jmini1","echo one")
check("the mini terminal knows the pseudoconsole from the session list before any output",/__END__"\r$/.test(miniFresh.writes[0]),JSON.stringify(miniFresh.writes[0]))
const miniPipe=loadMini("windows","powershell",50,"pipe")
miniPipe.submit("jmini2","echo one")
check("the mini terminal still sends CR LF to a pipe session",/__END__"\r\n$/.test(miniPipe.writes[0]),JSON.stringify(miniPipe.writes[0]))
const colored=loadMain("windows","powershell",120)
colored.append("\x1b[?25lPS C:\\WINDOWS>\x1b[1C\x1b[?25h")
colored.submit("jcol1","echo one")
colored.append("\x1b[?25l\x1b[93me\x1b[?25h\x1b[m\x1b[?25l\x1b[1;14H> \x1b[93mecho \x1b[37mone ;\x1b[92m$LoyaOk\x1b[90m=\x1b[92m$?\x1b[37m;\x1b[93mWrite-Output \x1b[36m\"__LOYA_JOB__jcol1|\x1b[37m$(\x1b[92mif")
check("a half arrived coloured echo shows only the typed command",plain(colored.tab.buffer)===PROMPT+" echo one",JSON.stringify(plain(colored.tab.buffer)))
check("the typed command keeps its colours",/\x1b\[93m/.test(colored.tab.buffer))
console.log("terminal_marker_conpty: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
