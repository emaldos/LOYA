const fs=require("fs")
const path=require("path")
const vm=require("vm")
const childProcess=require("child_process")
const ROOT=process.env.LOYA_HOSTILE_ROOT||path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SIZE=Number(process.env.LOYA_HOSTILE_BYTES||1024*1024)
const KILL_MS=Number(process.env.LOYA_HOSTILE_KILL_MS||400000)
const ESC="\x1b"
function element(){
const el={children:[],dataset:{},style:{},value:"",textContent:"",innerHTML:"",disabled:false,scrollTop:0,scrollHeight:0,clientHeight:0,clientWidth:0,classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(){},setAttribute(){},insertAdjacentHTML(){},querySelector:()=>null,querySelectorAll:()=>[],contains:()=>false,focus(){},remove(){}}
return el
}
function loadPage(files){
const context={console,Promise,JSON,Math,Date,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,getComputedStyle:()=>({}),
document:{readyState:"loading",hidden:true,getElementById:()=>element(),createElement:()=>element(),querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:element()},
window:{addEventListener(){},getSelection:()=>null},navigator:{},bridgeCall:()=>Promise.resolve(null),showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(files.map((file)=>read(...file)).join("\n")+"\n;this.T=termState;this.M=typeof miniState==='undefined'?null:miniState",context)
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termUpdateStatusBar","termRefreshJobs","termSaveWorkspaceSoon","termScanJobCredentials"])context[name]=()=>{}
context.T.platform="windows"
return context
}
const page=loadPage([["UI","js","components","terminal.js"],["UI","js","components","terminal-menu.js"],["UI","js","components","terminal-emu.js"],["UI","js","windows","mini-terminal.js"],["UI","js","windows","mini.js"]])
function newTab(shell,job){
return {sessionId:"s",shellId:shell,label:"t",buffer:"",dead:false,raw:false,cursor:0,history:[],listings:[],pendingCapture:null,visible:"",pendingRaw:"",activeJob:job?{jobId:"ja",command:"x",startIdx:0,startedAt:1,exitCode:null,endedAt:null,endIdx:null}:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedLen:0,ansiClasses:[],cols:120,rows:30}
}
const fill=(unit,size)=>unit.repeat(Math.max(1,Math.floor(size/unit.length)))
const markers=["code","loop","zero-level","zero-strict","clear-level"].map((kind)=>page.termCmdMarkerText?page.termCmdMarkerText(kind).split("{K}").join("__LOYA_JOB__a"):"&call echo __LOYA_JOB__a")
const units={
"set echo":"&set __LOYA_JOB__a=1&","set echo open":"set __LOYA_JOB__a=1","set echo key":"&set __LOYA_JOB__","ampersands":"&","spaces":" ","tabs":"\t","new lines":"\n","carriage returns":"\r","crlf":"\r\n","space and new line":" \n",
"dcs":ESC+"P","osc":ESC+"]","csi":ESC+"[","csi digits":ESC+"[1","apc":ESC+"_","string end missing":ESC+"Pa"+ESC+"]b","digits after csi":"1","escapes":ESC,"up":ESC+"[A","up return":ESC+"[A\r","return up":"\r"+ESC+"[A","sgr":ESC+"[0m","up sgr":ESC+"[A"+ESC+"[0m","down":ESC+"[B","far down":ESC+"[99999999B","right":ESC+"[999C","insert":ESC+"[99999999@x","insert chars":"a\b"+ESC+"[@","delete chars":ESC+"[999P","wrapped row":"s\r\n"+ESC+"[1;1He","wrapped amp":"&\r\n"+ESC+"[1;1H&","clear":ESC+"[2J","form feed":"\f",
"token":"__LOYA_JOB__","token key":"__LOYA_JOB__a","result open":"__LOYA_JOB__a|0|","result half":"__LOYA_JOB__a|","result digits":"__LOYA_JOB__a|-1","result end":"__LOYA_JOB__a|0|x__END_","end":"__END__","done open":"__LOYA_JOB__a__DONE_","done":"\n__LOYA_JOB__a__DONE__","done after csi":ESC+"[m__LOYA_JOB__a__DONE_",
"posix echo":" ;printf '__LOYA_JOB__","posix echo open":" ;printf '","powershell echo":" ;$LoyaOk=$?;Write-Output \"__LOYA_JOB__","powershell echo open":";$LoyaOk=$?;",
"dots":"a.","dashes":"a-","at":"a@","at dots":"a@a.","colons":"a:","hex colons":"f:","ipv4":"10.0.0.1 ","digits dots":"1.","urls":"http://a","url head":"http","unc":"\\\\a\\","unc head":"\\\\","domains":"a.com ","mails":"a@a.com ","hashes":"d41d8cd98f00b204e9800998ecf8427e ","percent":"%","long word":"a","mixed word":"a1_-.","cves":"CVE-2024-","back space":"a\b","space return":" \r","wide":"你","combining":"á","sh":"\nsh: ","zsh":"\nzsh: line 1","more":"More?","prompt":">","dashes table":"- ","table dashes":"-","table gap":"a  1  ","ls row":"-rw-r--r-- 1 a a ","nmap row":"1/tcp open ","tcp row":"TCP a ","ps row":"PID ",
"line":"a line of plain output\r\n"
}
markers.forEach((text,index)=>{units["marker "+index]=text;units["marker cut "+index]=text.slice(0,-1);units["marker line cut "+index]="\n&&"+text.slice(0,-3)})
function chunksOf(text,count){
const out=[],size=Math.ceil(text.length/count)
for(let at=0;at<text.length;at+=size)out.push(text.slice(at,at+size))
return out
}
const posixUnits=["set echo","spaces","space and new line","carriage returns","return up","up return","dcs","string end missing","far down","insert","posix echo","posix echo open","new lines","sh","wide","token key","insert chars"]
const steps={
append:(shell,job,count)=>(text)=>{
const tab=newTab(shell,job)
page.T.tabs=[tab];page.T.activeId="s"
chunksOf(text,count).forEach((chunk)=>page.termAppend("s",chunk))
page.termAppend("s","\nafter> ")
page.termAnsiRenderChunk(tab.buffer,[])
page.termCheckPendingCapture(tab)
page.termAppend("s",text+"\nafter> ")
},
mini:(shell,job,count)=>(text)=>{
const tab=newTab(shell,job)
page.T.tabs=[tab];page.T.activeId="s"
chunksOf(text,count).forEach((chunk)=>page.miniTermReceive(tab,{text:chunk,cursor:1,reset:false,alive:true,raw:false,cols:120}))
page.miniTermReceive(tab,{text:"\nafter> ",cursor:1,reset:false,alive:true,raw:false,cols:120})
},
tools:()=>(text)=>{
for(const shell of ["cmd","powershell","bash"]){page.termStripJobMarkers(text,shell);page.termStripPartialMarker(text.slice(0,200000),shell)}
for(const shell of ["cmd","powershell","bash"])page.termStripJobMarkers(text+"\nafter>",shell)
page.termExtractJobResults(text)
page.termApplyRedraw(text.slice(0,464000))
page.termLastClearEnd(text)
page.termEmuStripMarkers(text)
page.termCtxStripAnsi(text)
for(const check of ["termCheckPromptReturn","miniTermCheckPrompt"]){
const tab=newTab("bash",true)
Object.assign(tab.activeJob,{promptPlain:"$",echoLines:1})
Object.assign(tab,{visible:text.slice(0,464000),pendingRaw:"$"})
page[check](tab)
}
page.termElevationFailureText({buffer:text.slice(0,464000)})
for(const kind of ["powershell","dir","ls","nmap","process","connection"])page.termParseListing(kind,true,text.slice(0,464000))
page.termCollectIocs&&page.termCollectIocs({buffer:text.slice(0,464000)})
}
}
const groups={}
for(const [shell,job,count] of [["cmd",false,1],["cmd",true,64],["powershell",true,1],["bash",true,1],["bash",false,64]])groups["main "+shell+(job?" job":"")+" x"+count]=steps.append(shell,job,count)
for(const [shell,job,count] of [["cmd",true,1],["powershell",false,64],["bash",true,64]])groups["mini "+shell+(job?" job":"")+" x"+count]=steps.mini(shell,job,count)
groups["main cmd small chunks"]=(text)=>{
const tab=newTab("cmd",true)
page.T.tabs=[tab]
chunksOf(text.slice(0,65536),1024).forEach((chunk)=>page.termAppend("s",chunk))
}
groups.tools=steps.tools()
function runGroup(name){
for(const unit of / bash /.test(" "+name+" ")?posixUnits:Object.keys(units)){
process.stdout.write("start "+unit+"\n")
const started=Date.now()
groups[name](fill(units[unit],SIZE))
if(process.env.LOYA_HOSTILE_TIMES)process.stdout.write("took "+unit+" "+(Date.now()-started)+"\n")
}
process.stdout.write("finished\n")
}
if(process.argv[2]==="--group"){runGroup(process.argv[3]);process.exit(0)}
if(process.argv[2]==="--one"){groups[process.argv[3]](fill(units[process.argv[4]],SIZE));process.exit(0)}
let passed=0,failed=0
const only=process.argv[2]||""
const names=Object.keys(groups).filter((name)=>!only||name===only)
const waiting=names.slice()
function start(){
const name=waiting.shift()
if(!name)return Promise.resolve()
return new Promise((resolve)=>{
const child=childProcess.spawn(process.execPath,[__filename,"--group",name],{stdio:["ignore","pipe","pipe"],env:process.env})
let output=""
let timer=setTimeout(()=>child.kill("SIGKILL"),KILL_MS)
child.stdout.on("data",(data)=>{output+=data;clearTimeout(timer);timer=setTimeout(()=>child.kill("SIGKILL"),KILL_MS)})
child.stderr.on("data",(data)=>{output+=data})
child.on("close",()=>{
clearTimeout(timer)
if(/^finished$/m.test(output))passed++
else{failed++;const last=output.trim().split("\n").filter((line)=>/^start /.test(line)).pop();console.log("  FAIL  "+name+" did not get through: "+(last||"").slice(6)+(/Error/.test(output)?"  ->  "+output.slice(-600):""))}
resolve()
})
}).then(start)
}
Promise.all(Array.from({length:Math.max(1,Math.min(4,require("os").cpus().length))},start)).then(()=>{
console.log("terminal_hostile: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
