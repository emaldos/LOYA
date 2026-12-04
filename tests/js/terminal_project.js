const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
let lastCheck="start"
function check(name,ok,detail){lastCheck=name;if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
process.on("beforeExit",()=>{console.log("FAIL: stalled after "+lastCheck);process.exit(1)})
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const turn=async()=>{for(let count=0;count<30;count++)await new Promise((resolve)=>setImmediate(resolve))}
function fakeNode(tag){
const node={tagName:String(tag||"").toUpperCase(),html:"",className:"",dataset:{},children:[],listeners:{},textContent:"",title:""}
Object.defineProperty(node,"innerHTML",{get:()=>node.html,set:(value)=>{node.html=String(value)}})
node.addEventListener=(type,listener)=>{node.listeners[type]=listener}
node.querySelector=()=>null
node.querySelectorAll=()=>[]
node.setAttribute=()=>{}
node.insertBefore=(child)=>{node.children.push(child);return child}
node.appendChild=(child)=>{node.children.push(child);return child}
node.remove=()=>{node.removed=true}
node.firstChild=null
return node
}
const filterBar=fakeNode("div")
filterBar.querySelector=(selector)=>filterBar.children.find((child)=>!child.removed&&selector==='[data-state="project"]'&&child.dataset.state==="project")||null
global.document={createElement:fakeNode,getElementById:(id)=>id==="terminalJobsFilters"?filterBar:null,querySelector:()=>null,addEventListener(){},dispatchEvent(){}}
global.CustomEvent=class{constructor(type){this.type=type}}
global.window={}
const calls=[],toasts=[],islands=[],cards=[]
let handlers={}
global.bridgeCall=(name,args)=>{calls.push([name,args||[]]);const handler=handlers[name];if(!handler)return Promise.reject(new Error("no handler "+name));try{return Promise.resolve(handler(...(args||[])))}catch(error){return Promise.reject(error)}}
global.showToast=(text,kind)=>toasts.push([text,kind||""])
global.showStatusIsland=(text)=>islands.push(text)
global.termEscapeHtml=(value)=>String(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
global.LoyaProfileCard={open(options){
const card={options,closed:"",busy:false,close(reason){if(card.closed)return;card.closed=reason;if(options.onClose)options.onClose(reason)},setBusy(flag){card.busy=!!flag},setAction(){},setTitle(){},foot:fakeNode("div"),act(id){return options.onAction(id,card)}}
cards.push(card)
return card
},top:()=>cards[cards.length-1]||null,closeAll(){}}
global.termState={tabs:[],activeId:null,runDestination:"active",jobsFilter:"all",jobsOpen:false}
vm.runInThisContext(fs.readFileSync(path.join(ROOT,"UI","js","components","terminal-project.js"),"utf8"),{filename:"terminal-project.js"})
global.LoyaElements=require("../../UI/js/components/elements.js")
global.LoyaValuePickerModel=require("../../UI/js/components/value-picker-model.js")
const Picker=require("../../UI/js/components/value-picker.js")
const UID="pj_0123456789abcdef",OTHER="pj_fedcba9876543210"
const PROFILES=[{target_id:"t1",name:"web01",live:false},{target_id:"t2",name:"api01",live:false},{target_id:"t9",name:"Live box",live:true}]
const IPV4={name:"IPv4",lower:"ipv4",builtin_id:"ipv4",value_type:"ipv4",multi:false,default_ids:[],candidates:[{id:"c_a",value:"10.0.0.5",origin:"field",source:"manual"}]}
const candidates=(targetId)=>({profile:PROFILES.find((profile)=>profile.target_id===(targetId||"t9"))||PROFILES[2],profiles:PROFILES,names:["IPv4"],elements:[JSON.parse(JSON.stringify(IPV4))],needs_card:false})
const state=(name,extra)=>Object.assign({state:name,project:{id:4,uid:UID,name:"Acme <ext>",color:"green",scope_note:"No DoS. 10.0.0.0/24 only.",workspace_id:"w2",workspace_name:"Client B"},target:{target_id:"t1",name:"web01"},targets:[{target_id:"t1",name:"web01",live:false,state:"ok"},{target_id:"t2",name:"api01",live:false,state:"ok"}],report:{uid:"r1",id:3,title:"Acme report",status:"draft"}},extra||{})
let states=[]
function reset(){
calls.length=0;toasts.length=0;islands.length=0;cards.length=0
states=[]
handlers={
"profiles.run_candidates":(texts,targetId)=>candidates(targetId),
"search.live_target":()=>({name:"",map:{},names:[]}),
"terminal.session_bind":(sessionId,uid,targetId)=>({session_id:sessionId,project_uid:uid,target_id:targetId||"t1",target_name:"web01",project_name:"Acme <ext>",project_color:"green"}),
"terminal.session_unbind":(sessionId)=>({session_id:sessionId,project_uid:"",target_id:""}),
"projects.binding_state":()=>states.length>1?states.shift():states[0]||state("ok"),
"targets.switch_workspace":()=>true,
"projects.list":()=>[{uid:OTHER,name:"Beta internal",color:"violet"}]
}
const tab={sessionId:"s1",shellId:"pwsh",label:"PS 1",history:[],buffer:""}
termState.tabs=[tab]
termState.activeId="s1"
termState.runDestination="active"
termState.jobsFilter="all"
return tab
}
const named=(name)=>calls.filter((call)=>call[0]===name)
async function main(){
const chipRule=(fs.readFileSync(path.join(ROOT,"UI","css","terminal-project.css"),"utf8").match(/^\.pj-tab-chip,\.pj-pane-chip,\.pj-job-chip\{[^}]*\}/m)||[""])[0]
check("css: project chips are block boxes so a long name ends in an ellipsis (a flex box clips it without one)",/display:inline-block/.test(chipRule)&&/text-overflow:ellipsis/.test(chipRule)&&!/display:inline-flex/.test(chipRule),chipRule)
let tab=reset()
eq("an unbound tab has no binding",termActiveBinding(),null)
eq("an unbound tab has no chip",termProjectChipHtml(tab),"")
eq("an unbound tab offers only Bind to project",termProjectMenuItems(tab).map((item)=>item.label),["Bind to project..."])
eq("an unbound tab adds no persisted fields",termProjectEntryFields(tab),{})
eq("an unbound tab adds no open options",termProjectOpenOptions(tab),{})
eq("an unbound run carries no project uid",termProjectRunUid(),"")
eq("an unbound tab does not pre-tick fan out targets",termProjectFanoutTargets(),null)
eq("an unbound tab shows no scope line",termProjectScopeHtml(),"")
eq("an unbound tab keeps the live suggest map",termProjectSuggestMap(["x"]),null)
eq("an unbound tab keeps the live loot target",termProjectLootTargetId(tab,[{id:"t1"}]),"")
let resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
eq("unbound: the picker asks for the live target as today",named("profiles.run_candidates").map((call)=>call[1][1]),[""])
check("unbound: no binding check is made",named("projects.binding_state").length===0)
check("unbound: the resolution has no project uid and the live target",resolution&&resolution.projectUid===undefined&&resolution.targetId==="t9",JSON.stringify(resolution))
const listened=[]
LoyaProjectTerminal.onChange((rows)=>listened.push(rows))
tab=reset()
const bound=await termBindTab(tab,UID,"t1")
eq("bind sends the session, project and target",named("terminal.session_bind")[0][1],["s1",UID,"t1"])
check("bind mirrors the binding on the tab",bound.uid===UID&&bound.name==="Acme <ext>"&&bound.color==="green"&&bound.targetId==="t1"&&bound.targetName==="web01"&&bound.reportTitle==="Acme report"&&bound.state==="ok",JSON.stringify(bound))
check("listeners hear about the change",listened.length===1&&listened[0][0].projectUid===UID)
const chip=termProjectChipHtml(tab)
check("the chip escapes the project name",chip.indexOf("Acme &lt;ext&gt;")>=0&&chip.indexOf("<ext>")<0,chip)
check("the chip carries the colour class",chip.indexOf("pj-tab-chip pj-color-green")>=0,chip)
check("the chip title says where values come from",chip.indexOf("Commands here fill from web01, not the live target.")>=0,chip)
termBindingFor(tab).name="A very long project name indeed"
check("the chip shortens long names",termProjectChipHtml(tab).indexOf("A very long proje…")>=0,termProjectChipHtml(tab))
tab.project.name="Acme <ext>"
eq("a bound tab menu",termProjectMenuItems(tab).map((item)=>item.label),["Target: web01...","New session in this project","Unbind from project"])
eq("a bound tab persists its binding",termProjectEntryFields(tab),{project_uid:UID,project_target_id:"t1"})
eq("a duplicate keeps the binding",termProjectOpenOptions(tab),{project:{uid:UID,targetId:"t1"}})
eq("an entry with a binding reopens bound",termProjectOpenOptions({project_uid:UID,project_target_id:"t2"}),{project:{uid:UID,targetId:"t2"}})
eq("runs from a bound tab carry the project uid",termProjectRunUid(),UID)
eq("a picker resolution uid wins",termProjectRunUid({resolution:{projectUid:OTHER}}),OTHER)
eq("fan out pre-ticks the project's targets",termProjectFanoutTargets(),["t1","t2"])
eq("loot defaults to the bound target",termProjectLootTargetId(tab,[{id:"t1"},{id:"t9"}]),"t1")
check("the scope line is escaped",termProjectScopeHtml().indexOf("Scope for Acme &lt;ext&gt;: No DoS. 10.0.0.0/24 only.")>=0,termProjectScopeHtml())
termState.runDestination="new"
eq("no scope line when the run goes to a new tab",termProjectScopeHtml(),"")
termState.runDestination="active"
calls.length=0
resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
eq("bound: the picker resolves against the bound target",named("profiles.run_candidates").map((call)=>call[1][1]),["t1"])
check("bound: the binding is checked first",named("projects.binding_state").length===1)
check("bound: the resolution carries the project uid",resolution&&resolution.projectUid===UID&&resolution.targetId==="t1",JSON.stringify(resolution))
calls.length=0
resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan",targetId:"t2"})
check("a caller that names a target is left alone",named("projects.binding_state").length===0&&resolution.projectUid===undefined)
calls.length=0
resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan",destination:"new"})
check("a run into a new tab is left alone",named("projects.binding_state").length===0&&resolution.targetId==="t9")
calls.length=0
const copying=Picker.copyWithValues("nmap {IPv4}",{})
await turn()
check("copy is left alone",named("projects.binding_state").length===0&&named("profiles.run_candidates").map((call)=>call[1][1]).join()==="")
if(cards.length)cards[cards.length-1].act("cancel")
await copying
calls.length=0;cards.length=0
const forced=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan",force:true})
await turn()
check("the card opens for a forced bound run",cards.length===1)
const body=cards[0]&&cards[0].options.body.innerHTML
check("the card lists only the project's targets",body.indexOf('value="t1"')>=0&&body.indexOf('value="t2"')>=0&&body.indexOf('value="t9"')<0,body)
check("the card hides Make it live",/<label class="pf-val-check hidden"><input type="checkbox" data-role="live"/.test(body),body)
check("the card subtitle names the project",cards[0].options.subtitle==="Project Acme <ext>",cards[0].options.subtitle)
cards[0].act("run")
resolution=await forced
check("the forced run still carries the project uid",resolution&&resolution.projectUid===UID)
tab=reset()
await termBindTab(tab,UID,"t1")
states=[state("other_workspace")]
calls.length=0
let pending=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
check("another workspace asks first",cards.length===1&&cards[0].options.title==="Project in another workspace")
check("the card names the project and workspace",cards[0].options.body.indexOf("Acme &lt;ext&gt; in workspace Client B")>=0,cards[0].options.body)
cards[0].act("once")
resolution=await pending
check("use the live target once",resolution&&resolution.targetId==="t9"&&resolution.projectUid===undefined,JSON.stringify(resolution))
cards.length=0
pending=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
cards[0].act("cancel")
eq("cancel stops the run",await pending,null)
cards.length=0
states=[state("other_workspace"),state("ok")]
calls.length=0
pending=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
cards[0].act("switch")
resolution=await pending
eq("switch workspace switches to the project's workspace",named("targets.switch_workspace").map((call)=>call[1]),[["w2"]])
check("after the switch the run uses the bound target",resolution&&resolution.targetId==="t1"&&resolution.projectUid===UID,JSON.stringify(resolution))
tab=reset()
await termBindTab(tab,UID,"t1")
states=[state("target_missing",{target:null,targets:[{target_id:"t1",name:"web01",state:"missing"},{target_id:"t2",name:"api01",state:"ok"}]})]
calls.length=0;cards.length=0
pending=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
check("a missing target opens the picker on a remaining target",cards.length===1&&named("profiles.run_candidates").map((call)=>call[1][1]).join()==="t2")
check("the user is told the target is gone",toasts.some(([text])=>/gone from project/.test(text)))
check("only the remaining targets are offered",cards[0].options.body.innerHTML.indexOf('value="t1"')<0&&cards[0].options.body.innerHTML.indexOf('value="t2"')>=0)
cards[0].act("run")
await pending
check("the bound tab shows a warning chip",termProjectChipHtml(tab).indexOf("pj-chip-warn")>=0)
states=[state("target_missing",{target:null,targets:[{target_id:"t1",name:"web01",state:"missing"}]})]
calls.length=0;toasts.length=0;cards.length=0
resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
check("no targets left falls back to the live target",resolution&&resolution.targetId==="t9"&&cards.length===0)
check("no targets left is announced",toasts.some(([text])=>text==="Project Acme <ext> has no targets left."),JSON.stringify(toasts))
tab=reset()
await termBindTab(tab,UID,"t1")
states=[state("deleted")]
calls.length=0;toasts.length=0
resolution=await Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
check("a deleted project unbinds the tab",!tab.project&&termActiveBinding()===null)
check("the unbind reaches the session",named("terminal.session_unbind").length===1)
check("the user is told",toasts.some(([text])=>text==="Project Acme <ext> was deleted. This tab is no longer bound."),JSON.stringify(toasts))
check("the run continues on the live target",resolution&&resolution.targetId==="t9"&&resolution.projectUid===undefined)
tab=reset()
await termBindTab(tab,UID,"t1")
eq("a job of the active project shows no chip",termProjectJobChipHtml({project_uid:UID}),"")
eq("a job without a project shows no chip",termProjectJobChipHtml({project_uid:""}),"")
termProjectJobChipHtml({project_uid:OTHER})
await turn()
check("a job of another project shows its chip",termProjectJobChipHtml({project_uid:OTHER}).indexOf(">Beta internal<")>=0&&termProjectJobChipHtml({project_uid:OTHER}).indexOf("pj-color-violet")>=0)
check("a job of a deleted project says so",termProjectJobChipHtml({project_uid:"pj_aaaaaaaaaaaaaaaa"}).indexOf("Deleted project")>=0)
check("the This project filter keeps the project's jobs",termProjectJobFilter({project_uid:UID})&&!termProjectJobFilter({project_uid:OTHER}))
termProjectJobsFilterSync()
check("a bound tab adds the This project filter",filterBar.children.some((child)=>!child.removed&&child.dataset.state==="project"&&child.textContent==="This project"))
await termUnbindTab(tab)
termState.jobsFilter="project"
termProjectJobsFilterSync()
check("unbinding removes the filter and resets it",!filterBar.querySelector('[data-state="project"]')&&termState.jobsFilter==="all")
const info=termProjectFromInfo({project_uid:UID,project_name:"Acme",project_color:"teal",project_target_id:"t2",project_target_name:"api01"})
check("mini info becomes a binding",info.uid===UID&&info.name==="Acme"&&info.color==="teal"&&info.targetId==="t2"&&info.targetName==="api01")
eq("mini info without a project is unbound",termProjectFromInfo({project_uid:""}),undefined)
check("a bad colour falls back to blue",termProjectFromInfo({project_uid:UID,project_color:"#ff0000"}).color==="blue")
tab=reset()
calls.length=0
await termProjectAttach("s1",{uid:UID,targetId:"t2"})
check("restore binds the new session",tab.project&&tab.project.uid===UID&&named("terminal.session_bind")[0][1][2]==="t2")
tab=reset()
handlers["terminal.session_bind"]=()=>{throw new Error("That project no longer exists.")}
toasts.length=0
await termProjectAttach("s1",{uid:UID,targetId:"t1"})
check("restore of a deleted project is skipped silently",!tab.project&&toasts.length===0)
tab=reset()
let drawerOpened=0
global.termToggleJobsDrawer=()=>{drawerOpened++;termState.jobsOpen=true}
termState.open=true
termState.jobsOpen=false
check("showJobsFor opens the Jobs drawer filtered by the project",LoyaProjectTerminal.showJobsFor(OTHER)===true&&drawerOpened===1&&termState.jobsFilter==="project"&&termState.jobsProjectUid===OTHER)
check("the filter then keeps only that project's jobs, even from an unbound tab",termProjectJobFilter({project_uid:OTHER})&&!termProjectJobFilter({project_uid:UID})&&!termProjectJobFilter({project_uid:""}))
termProjectJobsFilterSync()
check("the This project filter shows for the pinned project",!!filterBar.querySelector('[data-state="project"]'))
termState.jobsFilter="all"
termProjectJobsFilterSync()
check("leaving the filter drops the pinned project",termState.jobsProjectUid===""&&!filterBar.querySelector('[data-state="project"]'))
eq("bindings have the shape the Projects page reads",(await termBindTab(tab,UID,"t1"))&&LoyaProjectTerminal.bindings(),[{sessionId:"s1",label:"PS 1",projectUid:UID,projectName:"Acme <ext>",color:"green",targetId:"t1",targetName:"web01",state:"ok"}])
console.log("")
console.log("terminal_project: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: crashed "+(error&&error.stack||error));process.exit(1)})
