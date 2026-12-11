const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const MINI_TERMINAL=read("UI","js","windows","mini-terminal.js")
const MINI=read("UI","js","windows","mini.js")
const HAND_OVER=read("UI","js","components","terminal-mini.js")
const PROJECT=read("UI","js","components","terminal-project.js")
const MINI_HTML=read("UI","windows","mini.html")
const MAIN_HTML=read("UI","windows","main.html")
const MINI_CSS=read("UI","css","windows","mini-terminal.css")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
const flush=async()=>{for(let turn=0;turn<12;turn++)await new Promise((resolve)=>setImmediate(resolve))}
function element(id){
const classes=new Set()
const listeners={}
return {id,listeners,children:[],dataset:{},value:"",textContent:"",innerHTML:"",title:"",disabled:false,rows:1,selectionStart:0,selectionEnd:0,scrollTop:0,scrollHeight:0,clientHeight:0,clientWidth:0,style:{},
classList:{add:(name)=>classes.add(name),remove:(name)=>classes.delete(name),contains:(name)=>classes.has(name),toggle:(name,on)=>{const wanted=on===undefined?!classes.has(name):!!on;if(wanted)classes.add(name);else classes.delete(name);return wanted}},
addEventListener(name,handler){(listeners[name]=listeners[name]||[]).push(handler)},appendChild(child){this.children.push(child);return child},setAttribute(){},querySelector:()=>element("child"),querySelectorAll:()=>[],contains:()=>true,focus(){this.focused=true},setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b},getBoundingClientRect:()=>({left:0,top:0,bottom:0,width:0,height:0})}
}
function loadMini(answers,extra){
const els={}
const get=(id)=>els[id]=els[id]||element(id)
get("miniTermNotice").classList.add("hidden")
get("miniLockOverlay").classList.add("hidden")
get("miniQuickSearchBar").classList.add("hidden")
const calls=[],confirms=[],menus=[],toasts=[],copied=[],timers=[]
const documentListeners={}
const context={console,Promise,JSON,Math,Date,RegExp,String,Array,Object,
setTimeout:(fn,delay)=>{timers.push({fn,delay,live:true});return timers.length},
clearTimeout:(id)=>{if(timers[id-1])timers[id-1].live=false},
setInterval:()=>0,clearInterval(){},
document:{readyState:"loading",hidden:false,getElementById:get,createElement:()=>element("new"),querySelector:()=>null,querySelectorAll:()=>[],addEventListener:(name,handler)=>{(documentListeners[name]=documentListeners[name]||[]).push(handler)},body:element("body"),activeElement:null},
window:{addEventListener(){},getSelection:()=>null},
navigator:{clipboard:{writeText:(text)=>{copied.push(text);return Promise.resolve()}}},
requestAnimationFrame:()=>0,getComputedStyle:()=>({}),
showToast:(message,kind)=>toasts.push({message,kind}),
openContextMenu:(items)=>menus.push(items),closeContextMenu(){},
appConfirm:(message,options)=>new Promise((resolve)=>confirms.push({message,options,resolve})),
bridgeCall:(name,args)=>{
calls.push({name,args:args||[]})
const answer=answers&&answers[name]
try{return Promise.resolve(typeof answer==="function"?answer(...(args||[])):answer===undefined?defaults(name,args):answer)}catch(error){return Promise.reject(error)}
}}
function defaults(name){
if(name==="miniTerminal.options")return {platform:"windows",shells:[{id:"powershell",label:"Windows PowerShell"},{id:"cmd",label:"Command Prompt"}],command_click_action:"copy",command_run_confirm:"risky",run_destination:"active",confirm_multiline_paste:true}
if(name==="miniTerminal.sessions")return [{session_id:"s1",shell_id:"powershell",label:"PS1",backend:"pipe",raw:false,cols:80}]
if(name==="miniTerminal.create")return {session_id:"s9",shell_id:"cmd",label:"",cols:80,rows:20,raw:false}
if(name==="miniTerminal.output")return {text:"",cursor:0,reset:false,alive:true,gone:false,raw:false,cols:80}
if(name==="security.is_locked")return false
if(name==="search.live_target")return {name:"",map:{}}
return true
}
context.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+(extra||"")+"\n"+MINI_TERMINAL+"\n"+MINI+"\n;this.T=termState;this.M=miniState;this.W=miniTerm",context,{filename:"mini-page.js"})
context.miniQuickCleanHtml=()=>""
context.miniTermWire()
const named=(name)=>calls.filter((call)=>call.name===name)
const pending=()=>timers.filter((timer)=>timer.live)
return {context,get,calls,named,confirms,menus,toasts,copied,timers,pending,documentListeners}
}
const keyEvent=(key,extra)=>Object.assign({key,ctrlKey:false,altKey:false,metaKey:false,shiftKey:false,isComposing:false,prevented:false,preventDefault(){this.prevented=true}},extra||{})
async function main(){
check("html: the tabs are Commands, Targets, Tools, Quick Space and Terminal",JSON.stringify([...MINI_HTML.matchAll(/class="mini-tab[^>]*data-tab="(\w+)" title="([^"]+)"[^>]*><i class="icon icon-[\w-]+" aria-hidden="true"><\/i><span class="mini-tab-label">([^<]+)</g)].map((m)=>m.slice(1)))===JSON.stringify([["commands","Commands","Commands"],["targets","Targets","Targets"],["tools","Tools","Tools"],["quick","Quick Space","Quick Space"],["terminal","Terminal","Terminal"]]))
check("html: nothing in the mini window is called Quick Run",!/quick\s*run/i.test(MINI_HTML+MINI+MINI_TERMINAL+MINI_CSS))
check("html: terminal.js is loaded before the mini scripts and confirm-dialog before it",MINI_HTML.indexOf("confirm-dialog.js")<MINI_HTML.indexOf("components/terminal.js")&&MINI_HTML.indexOf("components/terminal.js")<MINI_HTML.indexOf("mini-terminal.js")&&MINI_HTML.indexOf("mini-terminal.js\"")<MINI_HTML.indexOf("windows/mini.js"))
check("html: the main window loads the hand over script after the terminal",MAIN_HTML.indexOf("components/terminal.js")<MAIN_HTML.indexOf("components/terminal-mini.js"))
check("html: no inline style or script in the mini page",!/\sstyle="|<script>|\son\w+="/.test(MINI_HTML))
check("html: every icon button of the Terminal tab has a name",[...MINI_HTML.matchAll(/<button[^>]*id="miniTerm\w+Btn"[^>]*>/g)].every((m)=>/aria-label="|NoticeBtn/.test(m[0])))
check("css: one rule per line and no motion",MINI_CSS.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$|^@media [^{}]+\{$|^\}$/.test(line))&&!/transition|animation/.test(MINI_CSS))
const allowed=read("Cores","Bridge","mini_terminal_api.py").match(/MINI_TERMINAL_METHODS=\(([^)]*)\)/)[1].match(/\w+/g)
const used=[...new Set([...MINI_TERMINAL.matchAll(/bridgeCall\("(\w+)\.(\w+)"/g)].map((m)=>m[1]+"."+m[2]))]
check("bridge: the tab calls only the mini terminal and every call is on the allow list",used.every((name)=>name.startsWith("miniTerminal.")&&allowed.indexOf(name.split(".")[1])>=0),used.join(" "))
check("bridge: every allowed method is used",allowed.every((name)=>used.indexOf("miniTerminal."+name)>=0),allowed.join(" "))
check("bridge: the mini page never reaches the main terminal bridge",!/"terminal\.\w+"/.test(MINI_TERMINAL+MINI))
const run=loadMini({"search.live_target":{name:"Box",map:{ip:"10.0.0.5"}}})
run.context.M.liveMap={ip:"10.0.0.5",home:"never"}
const row={id:4,src:"CommandsNotes",title:"scan",command:"nmap -sV {IP} ${HOME}",raw:{noise_level:"low"}}
run.context.miniRunCommand(row,"copy",{})
check("commands: copy fills the live target and leaves shell variables alone",run.copied[0]==="nmap -sV 10.0.0.5 ${HOME}",run.copied[0])
run.context.miniRunCommand(row,"copy",{altKey:true})
check("commands: Alt copies the raw command",run.copied[1]==="nmap -sV {IP} ${HOME}",run.copied[1])
await run.context.miniRunCommand(row,"run")
await flush()
const sent=run.named("miniTerminal.run")[0]
check("commands: run sends the filled command to the shared session",!!sent&&sent.args[0]==="s1"&&sent.args[2]==="nmap -sV 10.0.0.5 ${HOME}"&&sent.args[4]==="command",JSON.stringify(sent))
check("commands: the line carries the job marker and Enter",!!sent&&sent.args[3].startsWith("nmap -sV 10.0.0.5 ${HOME} ;$LoyaOk=$?;")&&sent.args[3].indexOf("__LOYA_JOB__"+sent.args[1]+"|")>0&&sent.args[3].endsWith("__END__\"\r\n"),sent&&sent.args[3])
check("commands: run opens the Terminal tab",run.context.M.tab==="terminal")
check("commands: the run is recorded for the command",run.named("commands.record_run").some((call)=>call.args[0]===4&&call.args[2]==="nmap -sV 10.0.0.5 ${HOME}"))
check("commands: a run counts as activity for the main window",run.named("window.activity").length===1)
const picked=loadMini({"search.live_target":{name:"Box",map:{ip:"10.0.0.5"}}})
picked.context.LoyaValuePicker={resolveForRun:()=>Promise.resolve({targetId:"t1",targetName:"web01",map:{ip:"10.0.0.7"},names:[],each:null}),isUnsafeValue:()=>false}
await picked.context.miniRunCommand(row,"run",{force:true})
await flush()
const pickedRecord=picked.named("commands.record_run")[0]
check("commands: a picker run records the chosen profile with its map",!!pickedRecord&&JSON.stringify(pickedRecord.args[3])===JSON.stringify({target_id:"t1",map:{ip:"10.0.0.7"}})&&pickedRecord.args[2]==="nmap -sV 10.0.0.7 ${HOME}",JSON.stringify(pickedRecord))
check("commands: the mini window leaves last used to the picker",picked.named("profiles.set_last_used").length===0)
await run.context.miniRunCommand(row,"copy",{ctrlKey:true})
await flush()
check("commands: Ctrl click runs",run.named("miniTerminal.run").length===2)
run.context.miniRunCommand(row,"copy",{shiftKey:true})
await flush()
check("commands: Shift click types without running",run.get("miniTermInput").value==="nmap -sV 10.0.0.5 ${HOME}"&&run.named("miniTerminal.run").length===2)
run.context.miniRunCommand(row,"ask",{clientX:3,clientY:4})
check("commands: ask offers run, type and copy",JSON.stringify(run.menus[0].map((item)=>item.label))===JSON.stringify(["Run in Terminal","Type without running","Copy Command","Copy Raw Command"]))
await run.context.miniRunCommand(row,"run",{destination:"new"})
await flush()
check("commands: a run can ask for a new session",run.named("miniTerminal.create").length===1&&run.named("miniTerminal.run")[2].args[0]==="s9")
const risky=loadMini()
risky.context.miniRunCommand({id:1,src:"Commands",command:"rm -rf /tmp/<b>x</b>"},"run")
await flush()
check("confirm: a destructive command waits for the operator",risky.confirms.length===1&&risky.named("miniTerminal.run").length===0&&risky.confirms[0].options.danger===true)
check("confirm: the preview is escaped",risky.confirms[0].options.bodyHtml.indexOf("&lt;b&gt;x&lt;/b&gt;")>=0&&risky.confirms[0].options.bodyHtml.indexOf("<b>x")<0)
risky.confirms[0].resolve(false)
await flush()
check("confirm: Cancel sends nothing",risky.named("miniTerminal.run").length===0)
risky.context.miniRunCommand({id:1,src:"Commands",command:"rm -rf /tmp/x"},"run")
await flush()
risky.confirms[1].resolve(true)
await flush()
check("confirm: Run sends it once",risky.named("miniTerminal.run").length===1)
risky.context.miniRunCommand({id:1,src:"Commands",command:"ping {IP}"},"run")
await flush()
check("confirm: a placeholder without a live value is asked about",risky.confirms.length===3&&risky.confirms[2].options.bodyHtml.indexOf("{IP}")>=0)
risky.context.miniSwitchTab("quick")
risky.context.miniLock()
risky.confirms[2].resolve(true)
await flush()
check("confirm: a confirmation answered after the lock sends nothing",risky.named("miniTerminal.run").length===1&&risky.context.M.tab==="quick")
risky.context.miniRunCommand({id:1,src:"Commands",command:"whoami"},"run")
await flush()
check("lock: no command runs from the Commands tab while locked",risky.named("miniTerminal.run").length===1)
const marked=loadMini()
marked.context.miniRunCommand({id:1,src:"Commands",command:"whoami",raw:{noise_level:"destructive"}},"run")
await flush()
check("confirm: a command marked destructive is asked about",marked.confirms.length===1)
check("html: the mini page loads the project binding after the terminal and its stylesheet",MINI_HTML.indexOf("components/terminal.js")<MINI_HTML.indexOf("components/terminal-project.js")&&MINI_HTML.indexOf("components/terminal-project.js")<MINI_HTML.indexOf("mini-terminal.js")&&MINI_HTML.indexOf("../css/terminal-project.css")>0&&/id="miniTermProject"/.test(MINI_HTML))
const unboundMini=loadMini({},PROJECT)
unboundMini.context.miniSwitchTab("terminal")
await flush()
check("project: an unbound shared session stays unbound in the mini window",!unboundMini.context.T.tabs[0].project&&unboundMini.get("miniTermSession").children[0].textContent==="PS1"&&unboundMini.get("miniTermProject").className.indexOf("hidden")>=0)
const boundMini=loadMini({"miniTerminal.sessions":[{session_id:"s1",shell_id:"powershell",label:"PS1",backend:"pipe",raw:false,cols:80,project_uid:"pj_0123456789abcdef",project_name:"Acme <ext>",project_color:"green",project_target_id:"t1",project_target_name:"web01"}]},PROJECT)
boundMini.context.miniSwitchTab("terminal")
await flush()
const boundTab=boundMini.context.T.tabs[0]
check("project: a bound shared session keeps its binding in the mini window",!!boundTab.project&&boundTab.project.uid==="pj_0123456789abcdef"&&boundTab.project.targetId==="t1")
check("project: the session list names the project",boundMini.get("miniTermSession").children[0].textContent==="PS1 [Acme <ext>]")
check("project: the chip shows the project and target as text",boundMini.get("miniTermProject").textContent==="Acme <ext> / web01"&&boundMini.get("miniTermProject").className==="pj-pane-chip mini-term-project pj-color-green")
check("project: the mini value picker sees the binding of the shown session",!!boundMini.context.termActiveBinding()&&boundMini.context.termActiveBinding().uid==="pj_0123456789abcdef")
const output=loadMini()
output.context.miniSwitchTab("terminal")
await flush()
const tab=output.context.T.tabs[0]
check("sessions: the shared sessions are listed and the last one is shown",output.context.T.activeId==="s1"&&output.get("miniTermSession").children[0].textContent==="PS1")
check("shells: the choice is what the backend offers",output.get("miniTermShell").children.map((option)=>option.value).join()==="powershell,cmd")
const receive=(text,extra)=>output.context.miniTermReceive(tab,Object.assign({text,cursor:(tab.cursor||0)+text.length,reset:false,alive:true,raw:false,cols:80},extra||{}))
receive("<img src=x onerror=alert(1)> \"'&\n\x1b[31m<script>red</script>\x1b[0m\x1b]0;<svg onload=1>\x07\x1b[31;\"><b>m http://a/\"onmouseover=x\n")
const html=output.get("miniTermOutput").innerHTML
check("output: markup in the output is shown as text",html.indexOf("&lt;img src=x onerror=alert(1)&gt;")>=0&&!/<img|<script|<svg|<b>/.test(html),html)
check("output: only span tags with fixed classes or an escaped value are produced",(html.match(/<[^>]*>/g)||[]).every((tag)=>tag==="</span>"||/^<span class="[\w -]+"( data-kind="\w+" data-value="[^"<>]*")?>$/.test(tag)),html)
check("output: colours use the terminal classes",html.indexOf('class="ansi-fg-red"')>=0)
tab.visible="";tab.buffer="";tab.pendingRaw=""
receive("PS C:\\> echo hi ;$LoyaOk=$?;Write-Output \"__LOYA_JOB__jabc|$(if($LoyaOk){0}elseif($LASTEXITCODE){$LASTEXITCODE}else{1})|$($PWD.Path)__END__\"\r\nhi\r\n__LOYA_JOB__jabc|0|C:\\work__END__\r\nPS C:\\work> ")
check("output: the job markers are hidden",tab.buffer.indexOf("LOYA_JOB")<0&&tab.buffer.indexOf("hi")>=0,JSON.stringify(tab.buffer))
check("output: a marker of a job this window did not start reports nothing",output.named("miniTerminal.finish").length===0)
receive("\x1b[2Jfresh\n")
check("output: a clear screen sequence clears the view",tab.buffer.indexOf("hi")<0&&tab.buffer.indexOf("fresh")>=0)
receive("tail\n",{reset:true})
check("output: a restart replaces the view instead of repeating it",tab.buffer==="tail\n",JSON.stringify(tab.buffer))
receive("line of text that is long enough to count\n".repeat(4000))
check("output: the view is capped",tab.buffer.length<=60000)
receive("\x1b[?1049h")
check("full screen: a full screen program offers the main window",!output.get("miniTermNotice").classList.contains("hidden")&&output.get("miniTermInput").disabled===true)
receive("\x1b[?1049l$ ")
check("full screen: the notice goes when it ends",output.get("miniTermNotice").classList.contains("hidden")&&output.get("miniTermInput").disabled===false)
receive("",{raw:true})
check("full screen: a session in full terminal mode offers the main window",!output.get("miniTermNotice").classList.contains("hidden")&&output.get("miniTermInput").disabled===true)
receive("",{raw:false})
await output.context.miniTermOpenInMain()
check("open in main: Quick Space is saved first and the session is handed over",output.named("miniTerminal.open_in_main")[0].args[0]==="s1"&&output.calls.findIndex((call)=>call.name==="quick_space_save")<output.calls.findIndex((call)=>call.name==="miniTerminal.open_in_main"))
check("open in main: polling stops while the window is away",output.context.miniTermWanted()===false)
output.context.miniTermBack()
check("open in main: it starts again when the window is back",output.context.miniTermWanted()===true)
const jobs=loadMini()
jobs.context.miniSwitchTab("terminal")
await flush()
const input=jobs.get("miniTermInput")
const active=jobs.context.T.tabs[0]
input.value="hostname"
input.listeners.keydown[0](keyEvent("Enter"))
await flush()
const job=jobs.named("miniTerminal.run")[0]
check("input: Enter sends the line and empties the box",job.args[2]==="hostname"&&job.args[4]==="terminal"&&input.value==="")
check("input: the running state is shown",jobs.get("miniTermState").textContent==="Running"&&jobs.get("miniTermDot").classList.contains("active"))
jobs.context.miniTermReceive(active,{text:"box\r\n__LOYA_JOB__"+job.args[1]+"|7|C:\\work__END__\r\n",cursor:50,alive:true,cols:80})
await flush()
const finished=jobs.named("miniTerminal.finish")
check("job: its end marker finishes the job row with the exit code and folder",finished.length===1&&finished[0].args[0]===job.args[1]&&finished[0].args[1]===7&&finished[0].args[2]==="C:\\work",JSON.stringify(finished))
check("job: the exit code is shown",jobs.get("miniTermState").textContent==="exit 7")
input.value="whoami"
await jobs.context.miniTermSubmit()
input.value="ipconfig"
await jobs.context.miniTermSubmit()
const up=()=>{const event=keyEvent("ArrowUp");input.listeners.keydown[0](event);return input.value}
check("history: Up walks back",up()==="ipconfig"&&up()==="whoami"&&up()==="hostname"&&up()==="hostname")
input.listeners.keydown[0](keyEvent("ArrowDown"))
check("history: Down walks forward",input.value==="whoami")
input.listeners.keydown[0](keyEvent("ArrowDown"));input.listeners.keydown[0](keyEvent("ArrowDown"))
check("history: Down past the newest empties the box",input.value==="")
input.value="line one\nline two";input.selectionStart=input.selectionEnd=12
const inside=keyEvent("ArrowUp")
input.listeners.keydown[0](inside)
check("history: Up inside a longer text moves the caret instead",input.value==="line one\nline two"&&!inside.prevented)
const shiftEnter=keyEvent("Enter",{shiftKey:true})
input.listeners.keydown[0](shiftEnter)
check("input: Shift+Enter makes a new line",!shiftEnter.prevented)
input.listeners.keydown[0](keyEvent("Escape"))
check("input: Escape empties the box",input.value==="")
await jobs.context.miniTermSubmit()
check("input: an empty line is a plain Enter, not a job",jobs.named("miniTerminal.press").some((call)=>call.args[1]==="enter")&&jobs.named("miniTerminal.run").length===3)
input.listeners.keydown[0](keyEvent("l",{ctrlKey:true}))
check("clear: Ctrl+L empties the view",jobs.get("miniTermOutput").innerHTML===""&&active.buffer==="")
check("clear: the running job is kept",!!active.activeJob)
input.listeners.keydown[0](keyEvent("d",{ctrlKey:true}))
await flush()
check("input: Ctrl+D sends end of file",jobs.named("miniTerminal.press").some((call)=>call.args[1]==="eof"))
jobs.get("miniTermStopBtn").listeners.click[0]()
await flush()
check("stop: it sends Ctrl+C",jobs.named("miniTerminal.press").some((call)=>call.args[1]==="interrupt")&&active.activeJob.interrupted===true)
const stopTimer=jobs.pending().find((timer)=>timer.delay===1500)
check("stop: a command that keeps running is looked at again",!!stopTimer)
stopTimer.fn()
await flush()
check("stop: ending the session is offered, with the command escaped",jobs.confirms.length===1&&jobs.confirms[0].options.okLabel==="End session"&&jobs.named("miniTerminal.end").length===0)
jobs.confirms[0].resolve(true)
await flush()
check("stop: the session ends only after the confirmation",jobs.named("miniTerminal.end").length===1&&jobs.named("miniTerminal.end")[0].args[0]==="s1")
const pasteEvent=(text)=>({clipboardData:{getData:()=>text},prevented:false,preventDefault(){this.prevented=true}})
const single=pasteEvent("whoami")
input.value=""
jobs.context.miniTermPaste(single)
check("paste: one line is pasted as it is",!single.prevented)
const lines=pasteEvent("whoami\n<b>hostname</b>")
jobs.context.miniTermPaste(lines)
check("paste: several lines ask first, with an escaped preview",lines.prevented&&jobs.confirms.length===2&&jobs.confirms[1].message==="Paste 2 lines into the terminal?"&&jobs.confirms[1].options.bodyHtml.indexOf("&lt;b&gt;hostname")>=0)
jobs.confirms[1].resolve(false)
await flush()
check("paste: Cancel pastes nothing",input.value==="")
jobs.context.miniTermPaste(pasteEvent("a\nb"))
jobs.confirms[2].resolve(true)
await flush()
check("paste: Paste puts the lines in the box without running them",input.value==="a\nb"&&jobs.named("miniTerminal.run").length===3)
const poll=loadMini()
poll.context.miniSwitchTab("terminal")
await flush()
check("poll: it runs while the tab is shown",poll.named("miniTerminal.output").length===1&&poll.pending().length===1)
const beat=async()=>{const timer=poll.pending()[0];if(!timer)return false;timer.live=false;timer.fn();await flush();return true}
await beat()
check("poll: it keeps reading from where it was",poll.named("miniTerminal.output").length===2)
const stopped=async(name,off,on)=>{
off()
await flush()
check("poll: it stops when "+name,poll.pending().length===0&&poll.context.miniTermWanted()===false)
const before=poll.named("miniTerminal.output").length
await poll.context.miniTermTick()
check("poll: nothing is read when "+name,poll.named("miniTerminal.output").length===before)
on()
await flush()
check("poll: it starts again after "+name,poll.named("miniTerminal.output").length>before&&poll.pending().length===1,poll.named("miniTerminal.output").length+" "+poll.pending().length)
}
await stopped("another tab is shown",()=>poll.context.miniSwitchTab("quick"),()=>poll.context.miniSwitchTab("terminal"))
await stopped("the window is collapsed",()=>poll.context.miniSetCollapsed(true),()=>poll.context.miniSetCollapsed(false))
const visibility=(hidden)=>{poll.context.document.hidden=hidden;poll.documentListeners.visibilitychange.forEach((handler)=>handler())}
await stopped("the page is hidden",()=>visibility(true),()=>visibility(false))
await stopped("the main window was restored",()=>poll.context.miniTermAway(),()=>poll.context.miniTermBack())
check("poll: an idle terminal is read less often",await (async()=>{for(let turn=0;turn<6;turn++)await beat();return poll.pending()[0].delay===500})())
const slow=loadMini()
let release=null
slow.context.miniSwitchTab("terminal")
await flush()
const held=slow.context.T.tabs[0]
slow.context.bridgeCall=(name,args)=>{slow.calls.push({name,args});return name==="miniTerminal.output"?new Promise((resolve)=>{release=resolve}):Promise.resolve(true)}
const due=slow.pending()[0];due.live=false;due.fn()
slow.context.miniLock()
release({text:"secret after the lock\n",cursor:20,alive:true,cols:80})
await flush()
check("lock: output that arrives after the lock is dropped",slow.get("miniTermOutput").innerHTML===""&&held.buffer.indexOf("secret")<0)
const lock=loadMini()
lock.context.miniSwitchTab("terminal")
await flush()
const lockTab=lock.context.T.tabs[0]
lock.context.miniTermReceive(lockTab,{text:"secret output\n",cursor:14,alive:true,cols:80})
lock.get("miniTermInput").value="half typed secret"
const cancelled=[]
lock.context.document.querySelectorAll=(selector)=>selector===".confirm-overlay .confirm-cancel"?[{click:()=>cancelled.push(1)}]:[]
check("lock: the output was on screen before",lock.get("miniTermOutput").innerHTML.indexOf("secret output")>=0)
lock.context.miniLock()
check("lock: the output on screen is cleared",lock.get("miniTermOutput").innerHTML==="")
check("lock: the text being typed is cleared",lock.get("miniTermInput").value==="")
check("lock: the buffers are dropped",lock.context.T.tabs.length===0&&lock.context.T.activeId===null)
check("lock: an open question is cancelled",cancelled.length===1)
check("lock: polling stops",lock.pending().length===0)
await lock.context.miniTermSubmit()
check("lock: typing Enter sends nothing",lock.named("miniTerminal.run").length===0&&lock.named("miniTerminal.press").length===0)
lock.context.miniUnlock()
await flush()
check("unlock: the sessions are read again from the backend",lock.context.T.activeId==="s1"&&lock.named("miniTerminal.sessions").length===2&&lock.pending().length===1)
const refused=loadMini({"miniTerminal.output":()=>{throw new Error("LOYA NG is locked. Unlock it to continue.")}})
refused.context.miniSwitchTab("terminal")
await flush()
check("lock: a refused read locks the mini window at once",refused.context.M.locked===true&&refused.get("miniTermOutput").innerHTML==="")
const ended=loadMini()
ended.context.miniSwitchTab("terminal")
await flush()
ended.context.miniTermReceive(ended.context.T.tabs[0],{text:"bye\n",cursor:4,alive:false,cols:80})
check("end: a shell that ended is said and no longer read",ended.context.T.tabs[0].buffer.indexOf("[process exited]")>=0&&ended.context.miniTermWanted()===false&&ended.get("miniTermState").textContent==="Ended")
ended.get("miniTermInput").value="whoami"
await ended.context.miniTermSubmit()
check("end: the next command starts a new session",ended.named("miniTerminal.create").length===1&&ended.named("miniTerminal.run")[0].args[0]==="s9")
const strict=loadMini({"miniTerminal.options":{platform:"windows",shells:[{id:"cmd",label:"CMD"}],command_click_action:"copy",command_run_confirm:"risky",snippet_run_confirm:"always",run_destination:"active"}})
strict.context.miniRunCommand({id:1,src:"Commands",command:"whoami"},"run")
await flush()
check("confirm: the stricter of the two saved settings asks even for a plain command",strict.confirms.length===1&&strict.named("miniTerminal.run").length===0)
const settle=loadMini({"miniTerminal.settle":{state:"orphaned",exit_code:null,cwd:""}})
settle.context.miniSwitchTab("terminal")
await flush()
const settleTab=settle.context.T.tabs[0]
settle.get("miniTermInput").value="dir |"
await settle.context.miniTermSubmit()
const quiet=async(page,tab,count)=>{for(let turn=0;turn<count;turn++){page.context.miniTermReceive(tab,{text:"",cursor:tab.cursor,alive:true,cols:80});await flush()}}
await quiet(settle,settleTab,5)
check("settle: a command that just started is not asked about",settle.named("miniTerminal.settle").length===0&&settleTab.activeJob)
settle.context.miniTermReceive(settleTab,{text:"more output\n",cursor:12,alive:true,cols:80})
await quiet(settle,settleTab,5)
check("settle: output starts the quiet time again",settle.named("miniTerminal.settle").length===0)
await quiet(settle,settleTab,2)
check("settle: a quiet command is asked about with its own job",settle.named("miniTerminal.settle").length===1&&settle.named("miniTerminal.settle")[0].args[1]===settle.named("miniTerminal.run")[0].args[1])
check("settle: it ends without an exit code and says so",!settleTab.activeJob&&settle.get("miniTermState").textContent==="No exit code"&&!settle.get("miniTermDot").classList.contains("active"))
check("settle: the mini window never reports it as finished with a code",settle.named("miniTerminal.finish").length===0)
settle.get("miniTermInput").value="whoami"
await settle.context.miniTermSubmit()
check("settle: the next command runs as usual",settle.get("miniTermState").textContent==="Running")
const still=loadMini({"miniTerminal.settle":null})
still.context.miniSwitchTab("terminal")
await flush()
still.get("miniTermInput").value="ping -t x"
await still.context.miniTermSubmit()
await quiet(still,still.context.T.tabs[0],40)
check("settle: a command that still runs stays running",!!still.context.T.tabs[0].activeJob&&still.named("miniTerminal.settle").length>=5&&still.get("miniTermState").textContent==="Running")
const named=loadMini({"miniTerminal.session_name":{label:"CMD1",auto:true}})
named.context.miniSwitchTab("terminal")
await flush()
named.get("miniTermNewBtn").listeners.click[0]()
await flush()
check("names: a new session shows the name the backend gave it",named.context.T.tabs.find((entry)=>entry.sessionId==="s9").label==="CMD1")
const broken=loadMini({"miniTerminal.run":()=>{throw new Error("This session has ended.")}})
broken.context.miniSwitchTab("terminal")
await flush()
broken.get("miniTermInput").value="whoami"
await broken.context.miniTermSubmit()
check("error: a refused command is said and kept in the box",broken.toasts.some((toast)=>toast.message==="This session has ended.")&&broken.get("miniTermInput").value==="whoami"&&!broken.context.T.tabs[0].activeJob)
const posix=loadMini({"miniTerminal.options":{platform:"linux",shells:[{id:"shell",label:"zsh"}]},"miniTerminal.sessions":[{session_id:"p1",shell_id:"shell",label:"",backend:"pty",cols:80}]})
posix.context.miniSwitchTab("terminal")
await flush()
posix.get("miniTermInput").value="echo 'one"
await posix.context.miniTermSubmit()
posix.get("miniTermInput").value="two'"
await posix.context.miniTermSubmit()
const parts=posix.named("miniTerminal.run")
check("posix: an open quote continues the same job",parts.length===2&&parts[0].args[3]==="echo 'one\n"&&parts[1].args[1]===parts[0].args[1]&&parts[1].args[2]==="echo 'one\ntwo'"&&parts[1].args[3].startsWith("two' ;printf '__LOYA_JOB__"),JSON.stringify(parts))
function loadMain(){
const calls=[]
const context={console,Promise,setTimeout:(fn)=>{context.late.push(fn);return 1},clearTimeout(){},setInterval(){},clearInterval(){},late:[],
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});return Promise.resolve(name==="terminal.job_get"?{state:"done",exit_code:0,cwd:""}:null)},
showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
context.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+HAND_OVER+"\n;this.T=termState",context,{filename:"main-page.js"})
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termFocusInput","termScheduleSizeSync"])context[name]=()=>{}
context.termActivateTab=(id)=>{context.T.activeId=id}
context.polls=0
context.termStartPolling=()=>{context.polls++}
context.termWakePolling=()=>{}
context.termOpenPanel=()=>{context.T.open=true;context.opened=(context.opened||0)+1}
context.T.shells=[{id:"cmd",label:"Command Prompt"}]
context.T.panes=[]
return {context,state:context.T,calls,named:(name)=>calls.filter((call)=>call.name===name)}
}
for(const how of ["typed","commands","mini"]){
const end=loadMain()
end.state.shells=[{id:"cmd",label:"CMD"}]
end.state.tabs=[{sessionId:"own",shellId:"cmd",label:"Own",buffer:"",visible:"",pendingRaw:"",history:[],listings:[],jobHistory:[],renderVersion:0,pendingCapture:null}]
end.state.activeId="own"
const own=end.state.tabs[0]
let answer=null
const plain=end.context.bridgeCall
end.context.bridgeCall=(name,args)=>name==="terminal.job_settle"?(end.calls.push({name,args}),Promise.resolve(answer)):plain(name,args)
if(how==="typed")end.context.termSubmitCommand("dir |")
else if(how==="commands"){end.context.termRunTargetSession=()=>Promise.resolve("own");await end.context.termRunCommandText("dir |",{source:"command"})}
else await end.context.termMiniJobStarted({session_id:"own",shell_id:"cmd",label:"",cols:80,rows:20},{job_key:"jm",command:"dir |"})
const ticks=async(count)=>{for(let turn=0;turn<count;turn++){end.context.termCheckPendingCapture(own);await flush()}}
await ticks(80)
check("settle "+how+": a command that still runs is never ended by waiting",!!own.activeJob&&end.named("terminal.job_settle").length>=10&&end.named("terminal.job_mark").every((call)=>call.args[1]!=="orphaned"))
answer={state:"orphaned",exit_code:null,cwd:""}
const jobId=own.activeJob.jobId
await ticks(8)
const record=own.jobHistory.find((entry)=>entry.jobId===jobId)
check("settle "+how+": it ends without an exit code",!own.activeJob&&own.lastExitCode===null&&record.endIdx!==null&&end.context.termJobBlockState(record)==="orphaned"&&/no exit code/.test(end.context.termJobBlockOpenHtml(record)))
check("settle "+how+": and is never stored as finished",end.named("terminal.job_finish").length===0)
}
const info={session_id:"m1",shell_id:"cmd",label:"",cols:80,rows:20,raw:false}
const host=loadMain()
host.state.tabs=[{sessionId:"own",shellId:"cmd",label:"Own",buffer:"",history:[]}]
host.state.activeId="own"
await host.context.termMiniAdopt(info)
const adopted=host.state.tabs.find((entry)=>entry.sessionId==="m1")
check("main: a mini session becomes a tab of the main terminal",!!adopted&&adopted.shellId==="cmd"&&adopted.cols===80)
check("main: the tab the operator was on stays active",host.state.activeId==="own")
check("main: its name is stored on the backend session, so both windows show the same",host.named("terminal.rename").some((call)=>call.args[0]==="m1"&&call.args[1]===adopted.label))
check("main: the panel does not open by itself",!host.context.opened)
await host.context.termMiniAdopt(info)
check("main: the same session is never added twice",host.state.tabs.filter((entry)=>entry.sessionId==="m1").length===1)
await host.context.termMiniJobStarted(info,{job_key:"jmini",command:"whoami"})
check("main: a mini command is the running job of that tab",adopted.activeJob&&adopted.activeJob.jobId==="jmini"&&adopted.activeJob.command==="whoami"&&adopted.history.indexOf("whoami")>=0)
check("main: the job row is written once, by the mini window",host.named("terminal.job_start").length===0)
host.context.termAppend("m1","__LOYA_JOB__jmini|0|C:\\__END__\r\n")
check("main: the main window finishes the job when mini does not read",!adopted.activeJob&&host.named("terminal.job_finish").some((call)=>call.args[0]==="jmini"&&call.args[1]===0))
await host.context.termMiniJobStarted(info,{job_key:"jlate",command:"whoami"})
await host.context.late.pop()()
check("main: a job that ended before it was announced does not stay running",!adopted.activeJob)
await host.context.termMiniJobStarted(info,{job_key:"jgone",command:"whoami"})
const answering=host.context.bridgeCall
host.context.bridgeCall=(name,args)=>name==="terminal.job_get"?Promise.resolve({state:"superseded",exit_code:null,cwd:""}):answering(name,args)
const beforeGone=host.named("terminal.job_finish").length
await host.context.late.pop()()
check("main: a job without an exit code is not finished by the late check",host.named("terminal.job_finish").length===beforeGone&&adopted.activeJob.jobId==="jgone")
host.context.bridgeCall=answering
await host.context.termMiniJobStarted(info,{job_key:"jstop",command:"ping -t x"})
host.context.termMiniInterrupted(info)
check("main: a stop in the mini window marks the job interrupted",adopted.activeJob.interrupted===true)
await host.context.termMiniJobStarted(info,{job_key:"jopen",command:"(echo a"})
check("main: a block opened in the mini window is known in the main window",host.context.termJobPayload(adopted,"echo b","jnext")==="echo b"&&adopted.cmdOpen==="(echo a\necho b")
await host.context.termMiniReveal(info)
check("main: Open in the main window opens the panel on that session",host.context.opened===1&&host.state.activeId==="m1")
let closed=null
host.context.termCloseTab=(id,confirmed)=>{closed=[id,confirmed]}
await host.context.termMiniEnded(info)
check("main: a session ended in the mini window closes its tab without a question",JSON.stringify(closed)===JSON.stringify(["m1",true]))
const autoHost=loadMain()
let passedOptions=null
autoHost.context.termAddSessionTab=(id,shell,prefix,options)=>{passedOptions=options;autoHost.state.tabs.push({sessionId:id,shellId:shell,label:options.name||options.autoLabel})}
await autoHost.context.termMiniAdopt(Object.assign({},info,{label:"CMD3",auto:true}))
check("main: an automatic name stays automatic and is not sent back as a rename",passedOptions.name===""&&passedOptions.autoLabel==="CMD3"&&autoHost.named("terminal.rename").length===0)
await autoHost.context.termMiniAdopt(Object.assign({},info,{session_id:"m2",label:"My shell",auto:false}))
check("main: a chosen name stays a chosen name",passedOptions.name==="My shell"&&passedOptions.autoLabel==="")
const restored=loadMain()
restored.state.workspace={panes:[{shell_id:"cmd",name:"Saved"}]}
restored.context.termRestoreWorkspaceOrNew=()=>{restored.state.workspaceRestored=true;restored.state.tabs.push({sessionId:"saved",shellId:"cmd",label:"Saved",buffer:"",history:[]});restored.state.activeId="saved";return Promise.resolve()}
await Promise.all([restored.context.termMiniAdopt(info),restored.context.termMiniJobStarted(info,{job_key:"jq",command:"dir"})])
check("main: the saved split comes back before the mini session joins it",restored.state.tabs.map((entry)=>entry.sessionId).join()==="saved,m1"&&restored.state.activeId==="saved")
check("main: a job announced meanwhile waits for its tab",restored.state.tabs[1].activeJob.jobId==="jq")
console.log("mini_terminal: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL "+(error&&error.stack||error));process.exit(1)})
