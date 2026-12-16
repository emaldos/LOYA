const fs=require("fs")
const path=require("path")
const vm=require("vm")
const {FakeElement,makeDocument}=require("./fake_dom.js")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const PROJECT=read("UI","js","components","terminal-project.js")
const CSS=read("UI","css","terminal.css")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
function node(document,tag,id,className,parent){
const el=document.createElement(tag)
if(id)el.setAttribute("id",id)
el.className=className||""
el.style={setProperty(){}}
el.insertBefore=function(child,before){
if(child.parentNode)child.parentNode.removeChild(child)
child.parentNode=this
const index=before?this.children.indexOf(before):-1
if(index>=0)this.children.splice(index,0,child);else this.children.push(child)
return child
}
;(parent||document.body).appendChild(el)
return el
}
function load(guard){
const calls=[],toasts=[],islands=[]
const document=makeDocument()
const created=document.createElement
document.createElement=(tag)=>{
const el=created(tag)
el.style={setProperty(){}}
Object.defineProperty(el,"id",{get:()=>el.getAttribute("id")||"",set:(value)=>el.setAttribute("id",value)})
let html=""
Object.defineProperty(el,"innerHTML",{get:()=>html,set:(value)=>{
html=String(value)
el.children=[]
if(html.indexOf("terminal-broadcast-text")!==-1){
const text=created("span");text.className="terminal-broadcast-text";el.appendChild(text)
const stop=created("button");stop.className="terminal-broadcast-stop";el.appendChild(stop)
}
}})
return el
}
document.hidden=false
document.hasFocus=()=>true
document.readyState="complete"
document.documentElement={classList:{contains:()=>false}}
const panel=node(document,"aside","terminalPanel","terminal-panel")
const panesEl=node(document,"div","terminalPanes","terminal-panes",panel)
const input=node(document,"textarea","terminalInput","terminal-input",panel)
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,Uint8Array,document,
window:{},navigator:{},requestAnimationFrame:()=>0,showToast:(text,kind)=>toasts.push({text,kind:kind||""}),showStatusIsland:(text)=>islands.push(text),appConfirm:()=>Promise.resolve(false),openModal(){},closeModal(){},
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});return Promise.resolve(null)}}
if(guard)context.ScopeGuard=guard
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+PROJECT+"\n;this.T=termState;this.B=termBroadcast;this.SOURCE_LABEL=TERM_JOB_SOURCE_LABEL;this.SOURCE_ICON=TERM_JOB_SOURCE_ICON",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession","termScheduleSizeSync","termFocusInput","termClearOutput","termInvalidateRender"])context[name]=()=>{}
const named=(name)=>calls.filter((call)=>call.name===name)
function pane(sessionId){
const el=node(document,"div","","terminal-pane",panesEl)
const head=node(document,"div","","terminal-pane-head",el)
node(document,"span","","terminal-pane-cwd",head)
return {el,head,out:node(document,"div","","terminal-output",el),sessionId}
}
return {context,calls,named,toasts,islands,document,panel,panesEl,input,pane}
}
function tabOf(sessionId,extra){return Object.assign({sessionId,shellId:"bash",label:"bash "+sessionId,autoName:true,buffer:"",history:[],historyIdx:null,listings:[],jobHistory:[],activeJob:null,pendingCapture:null,cwd:"/tmp",profileId:"",visible:"",pendingRaw:""},extra||{})}
function setup(guard){
const run=load(guard)
const C=run.context
C.T.tabs=[tabOf("s1"),tabOf("s2"),tabOf("s3",{elevated:true}),tabOf("s4",{emulator:true}),tabOf("s5",{rawInput:true}),tabOf("s6")]
C.T.panes=["s1","s2","s3","s4","s5"].map((id)=>run.pane(id))
C.T.layout="grid"
C.T.activeId="s1"
C.T.focusPane=0
return run
}
function type(run,text){
run.input.value=text
run.context.termSendLine()
return flush().then(flush).then(flush)
}
const writesTo=(run)=>run.named("terminal.write").map((call)=>call.args[0])
const jobSources=(run)=>run.named("terminal.job_start").map((call)=>call.args[1]+":"+call.args[3]+":"+call.args[2])
async function main(){
const run=setup()
const C=run.context
const P=C.T.panes
eq("broadcast input is off by default",[C.B.ids,C.termBroadcastOn(),C.termBroadcastTargets(C.T.tabs[0])],[[],false,[]])
await type(run,"id")
eq("with broadcast off a typed line goes to the focused session only",[writesTo(run),jobSources(run)],[["s1"],["s1:terminal:id"]])
eq("the pane menu offers the broadcast rows",C.termBroadcastMenuItems(P[0]).map((item)=>item.label+(item.disabled?" (off)":"")),["Add to broadcast input","Broadcast input to all panes"])
eq("an elevated session cannot be added and says why",[C.termBroadcastMenuItems(P[2])[0].disabled,C.termBroadcastMenuItems(P[2])[0].title],[true,"Elevated sessions never take broadcast input"])
eq("a full terminal tab cannot be added",[C.termBroadcastMenuItems(P[3])[0].disabled,C.termBroadcastMenuItems(P[3])[0].title,C.termBroadcastMenuItems(P[4])[0].disabled],[true,"Full terminal tabs never take broadcast input",true])
eq("an empty pane has no broadcast rows",C.termBroadcastMenuItems({sessionId:null}),[])
check("the real pane menu carries the rows",C.termPaneMenuItems(P[0]).some((item)=>item.label==="Add to broadcast input"))
C.termBroadcastMenuItems(P[0])[0].fn()
eq("one pane alone does not start a broadcast",[C.B.ids,C.termBroadcastOn(),run.islands],[["s1"],false,[]])
eq("the lone pane shows it is waiting",[P[0].el.classList.contains("term-broadcast"),P[0].head.querySelector(".terminal-pane-broadcast").textContent,P[0].head.querySelector(".terminal-pane-broadcast").classList.contains("waiting")],[true,"Broadcast (add a pane)",true])
check("no banner while it is off",!run.document.getElementById("terminalBroadcastBanner")&&!run.panel.classList.contains("term-broadcast-on"))
run.calls.length=0
await type(run,"pwd")
eq("a single selected pane still types into itself only",[writesTo(run),jobSources(run)],[["s1"],["s1:terminal:pwd"]])
C.termBroadcastMenuItems(P[1])[0].fn()
eq("a second pane turns it on and says so",[C.B.ids,C.termBroadcastOn(),run.islands],[["s1","s2"],true,["Broadcast input is on for 2 panes"]])
const banner=run.document.getElementById("terminalBroadcastBanner")
eq("a banner names the panes while it is on",[!!banner,banner&&banner.classList.contains("hidden"),banner&&banner.querySelector(".terminal-broadcast-text").textContent,banner&&banner.getAttribute("role")],[true,false,"Broadcast input is ON: each line you type runs in 2 panes (bash s1, bash s2)","status"])
check("the banner sits above the panes",run.panel.children.indexOf(banner)===run.panel.children.indexOf(run.panesEl)-1)
check("the panel and both panes are marked",run.panel.classList.contains("term-broadcast-on")&&P[0].el.classList.contains("term-broadcast")&&P[1].el.classList.contains("term-broadcast")&&!P[2].el.classList.contains("term-broadcast"))
eq("the chips say Broadcast",[P[0].head.querySelector(".terminal-pane-broadcast").textContent,P[1].head.querySelector(".terminal-pane-broadcast").classList.contains("waiting")],["Broadcast",false])
eq("a selected pane can be removed again",C.termBroadcastMenuItems(P[0]).map((item)=>item.label),["Remove from broadcast input","Broadcast input to all panes","Stop broadcast input"])
run.calls.length=0
run.islands.length=0
await type(run,"whoami")
eq("a typed line goes to every selected pane",writesTo(run),["s1","s2"])
eq("each pane gets its own job marked as a broadcast",jobSources(run),["s1:broadcast:whoami","s2:broadcast:whoami"])
check("the two jobs have their own ids",run.named("terminal.job_start")[0].args[0]!==run.named("terminal.job_start")[1].args[0])
eq("each pane keeps the line in its own history and job blocks",[C.T.tabs[0].history.slice(-1),C.T.tabs[1].history,C.T.tabs[1].jobHistory.map((job)=>job.command)],[["whoami"],["whoami"],["whoami"]])
eq("the focused session is unchanged after the send",[C.T.activeId,run.input.value],["s1",""])
eq("the user is told how many panes took it",run.islands,["Broadcast sent to 2 panes"])
eq("the job list names the source",[C.SOURCE_LABEL.broadcast,typeof C.SOURCE_ICON.broadcast],["Broadcast input","string"])
run.calls.length=0
await type(run,"   ")
eq("an empty line is not broadcast",writesTo(run),["s1"])
run.calls.length=0
C.T.activeId="s6"
await type(run,"hostname")
eq("typing in a session outside the broadcast stays there",[writesTo(run),jobSources(run)],[["s6"],["s6:terminal:hostname"]])
C.T.activeId="s3"
run.calls.length=0
await type(run,"id")
eq("typing in an elevated session is never broadcast",writesTo(run),["s3"])
C.T.activeId="s1"
eq("an elevated pane refuses to join",[C.termBroadcastSetPane(P[2],true),run.toasts.slice(-1)[0]],[false,{text:"Elevated sessions never take broadcast input",kind:"error"}])
C.B.ids=["s1","s2","s3","s4","s5"]
eq("an elevated or full terminal session is never a target, even if listed",C.termBroadcastTargets(C.T.tabs[0]).map((tab)=>tab.sessionId),["s1","s2"])
run.calls.length=0
await type(run,"uname")
eq("and it never receives the line",writesTo(run),["s1","s2"])
C.termBroadcastRender()
eq("the list is cleaned on the next draw",C.B.ids,["s1","s2"])
C.termBroadcastAll()
eq("all panes means every plain session on screen",C.B.ids,["s1","s2"])
C.T.tabs[1].elevated=true
run.calls.length=0
run.islands.length=0
await type(run,"date")
eq("a session that became elevated drops out at once",[writesTo(run),jobSources(run)],[["s1"],["s1:terminal:date"]])
C.T.tabs[1].elevated=false
C.B.ids=["s1","s2"]
C.T.tabs[1].emulator=true
C.termBroadcastRender()
eq("a tab switched to full terminal mode leaves the broadcast and it turns off",[C.B.ids,C.termBroadcastOn(),banner.classList.contains("hidden"),run.panel.classList.contains("term-broadcast-on")],[["s1"],false,true,false])
C.T.tabs[1].emulator=false
C.B.ids=["s1","s2"]
P[1].sessionId="s6"
eq("a session no longer on screen is not a target",C.termBroadcastTargets(C.T.tabs[0]),[])
P[1].sessionId="s2"
C.T.tabs[1].dead=true
eq("an ended session is not a target",C.termBroadcastTargets(C.T.tabs[0]),[])
C.T.tabs[1].dead=false
C.termBroadcastRender()
run.islands.length=0
banner.querySelector(".terminal-broadcast-stop").listeners.click[0]()
eq("the banner button turns it off",[C.B.ids,C.termBroadcastOn(),banner.classList.contains("hidden"),run.islands,!!P[0].head.querySelector(".terminal-pane-broadcast"),P[0].el.classList.contains("term-broadcast")],[[],false,true,["Broadcast input is off"],false,false])
run.calls.length=0
await type(run,"ls")
eq("after turning it off a line goes to one session again",writesTo(run),["s1"])
const asked=[]
const gated=setup({gateTyped:(tab,line)=>{asked.push(tab.sessionId+":"+line);return Promise.resolve(tab.sessionId!=="s2")}})
const G=gated.context
G.B.ids=["s1","s2"]
G.T.panes[2].sessionId="s6"
G.B.ids.push("s6")
await type(gated,"nmap 10.0.0.5")
eq("the scope check runs for every pane",asked,["s1:nmap 10.0.0.5","s2:nmap 10.0.0.5","s6:nmap 10.0.0.5"])
eq("a pane whose scope check says no is skipped",[writesTo(gated),gated.islands.slice(-1)],[["s1","s6"],["Broadcast sent to 2 of 3 panes"]])
const clearRun=setup()
const K=clearRun.context
const cleared=[]
K.termClearOutput=()=>cleared.push(K.T.activeId)
K.B.ids=["s1","s2"]
await type(clearRun,"clear")
eq("a broadcast clear clears each pane",[cleared,K.T.activeId],[["s1","s2"],"s1"])
check("the submit path still writes to the focused session by default",/function termSubmitCommand\(val,source\)\{\nif\(!termState\.activeId\)return\nconst tab=termFindTab\(termState\.activeId\)/.test(TERMINAL))
check("control keys are never broadcast",!/termBroadcast/.test(TERMINAL.slice(TERMINAL.indexOf("function termSendControl("),TERMINAL.indexOf("function termOutputSelectionText("))))
check("broadcast choices are not saved with the workspace",!/termBroadcast/.test(TERMINAL.slice(TERMINAL.indexOf("function termSaveLayout"),TERMINAL.indexOf("function termApplyRunBehaviour"))))
check("css: the banner is loud and hides when off",/\.terminal-broadcast-banner\{[^}]*background:var\(--danger\)/.test(CSS)&&/\.terminal-broadcast-banner\.hidden\{display:none\}/.test(CSS)&&/\.terminal-pane\.term-broadcast\{[^}]*outline:2px solid var\(--danger\)/.test(CSS))
console.log("terminal_broadcast: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
