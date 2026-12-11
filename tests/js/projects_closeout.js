const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
const HOSTILE='<img src=x onerror="alert(1)">'
const calls=[],toasts=[]
function element(){
const listeners={}
return {innerHTML:"",listeners,addEventListener(type,handler){listeners[type]=handler},querySelector:()=>null,querySelectorAll:()=>[]}
}
const cards=[]
const cardApi={open(settings){
const card={settings,body:element(),busy:[],status:[],actions:settings.actions,closed:false,setBusy(flag){this.busy.push(flag)},setStatus(text,kind){this.status.push([text,kind||""])},setActions(list){this.actions=list},close(){this.closed=true;if(settings.onClose)settings.onClose("action")}}
card.body.innerHTML=settings.body
cards.push(card)
return card
}}
let answers={}
const documentStub={addEventListener(){},dispatchEvent(){return true},querySelector:()=>null,querySelectorAll:()=>[],getElementById:()=>null}
const sandbox={console,document:documentStub,window:{},module:{exports:{}},CustomEvent:function(type){this.type=type},setTimeout,setInterval,clearInterval,Promise,Date,LoyaProfileCard:cardApi,showToast:(message,type)=>toasts.push([message,type||""]),bridgeCall:(name,args)=>{calls.push([name,args||[]]);const answer=answers[name];return answer instanceof Error?Promise.reject(answer):Promise.resolve(typeof answer==="function"?answer(args):answer===undefined?null:answer)}}
vm.createContext(sandbox)
const run=(code)=>vm.runInContext(code,sandbox)
;["projects_model","projects_overview","projects_items","projects_timeline","projects_details","projects_transfer","projects","projects_finalize","projects_closeout"].forEach((name)=>vm.runInContext(read("UI","js","pages",name+".js"),sandbox,{filename:name+".js"}))
function steps(statuses){return ["cleanup","schedules","report","manifest","osint","archive"].map((id,index)=>({id,label:"Step "+id,status:statuses[index]||"open",at:statuses[index]&&statuses[index]!=="open"?"2026-12-10T10:00:00+00:00":"",detail:""}))}
function item(id,state,extra){return Object.assign({id,state,category:"account",category_label:"Account",description:"Local account created: useradd pentest",target:"web01",origin:"command",origin_label:"Terminal history",evidence_kind:"job",evidence_ref:"job1",evidence_label:"Terminal job of 2026-11-20",note:""},extra||{})}
function view(extra){return Object.assign({project:{id:7,uid:"pj_1",name:"Acme",archived:false},started:true,step:"",steps:steps([]),items:[item(1,"todo"),item(2,"removed",{note:"userdel"}),item(3,"client_informed",{origin:"manual",origin_label:"Added by hand",evidence_kind:"",evidence_ref:"",evidence_label:""}),item(4,"todo",{origin:"note",origin_label:"Note",evidence_kind:"note",evidence_ref:"12",evidence_label:"Recon",category:"note",category_label:"Note",target:""})],counts:{todo:2,removed:1,client_informed:1,not_applicable:0,total:4},targets:["web01"],schedules:{available:true,enabled:2,total:3,paused:0},reports:[{id:1,uid:"rp_1",title:"Acme external",status:"draft",default:true},{id:2,uid:"rp_2",title:"Old",status:"final",default:false}],manifest:{available:true,message:"",result:{}},osint:{available:true,profiles:[{target_id:"t1",name:"web01",reference:"SOW-1",retention_date:"2027-03-01",planned_date:"",erased_at:""}],message:""},item_states:[{id:"todo",label:"To do"},{id:"removed",label:"Removed"},{id:"client_informed",label:"Client informed"},{id:"not_applicable",label:"Not applicable"}],categories:[{id:"account",label:"Account"},{id:"other",label:"Other"}]},extra||{})}
sandbox.fixture=view()
eq("dates: a plain date stays, a timestamp is shown in local time, junk is empty",[run('projectsCloseoutDay("2027-03-01")'),run('projectsCloseoutDay("2026-12-10T12:00:00+00:00")'),run('projectsCloseoutDay("nope")'),run("projectsCloseoutDay(null)")],["1 Mar 2027","10 Dec 2026","",""])
eq("resume: the saved step wins",run('projectsCloseoutStartStep(Object.assign({},fixture,{step:"osint"}))'),"osint")
sandbox.partial=view({steps:steps(["done","skipped"])})
eq("resume: else the first open step",run("projectsCloseoutStartStep(partial)"),"report")
sandbox.complete=view({steps:steps(["done","done","done","skipped","skipped","done"])})
eq("resume: a finished close-out opens on the last step",run("projectsCloseoutStartStep(complete)"),"archive")
eq("resume: an unknown saved step is ignored",run('projectsCloseoutStartStep(Object.assign({},fixture,{step:"nope"}))'),"cleanup")
eq("resume: no steps, no step",run("projectsCloseoutStartStep({})"),"")
eq("walk: next and back",[run('projectsCloseoutNeighbour(fixture,"cleanup",1)'),run('projectsCloseoutNeighbour(fixture,"report",-1)'),run('projectsCloseoutNeighbour(fixture,"cleanup",-1)'),run('projectsCloseoutNeighbour(fixture,"archive",1)'),run('projectsCloseoutNeighbour(fixture,"nope",1)')],["schedules","schedules","","",""])
eq("progress: counts handled steps",[run("projectsCloseoutProgress(partial)"),run("projectsCloseoutProgress(complete).complete"),run("projectsCloseoutProgress({}).complete")],[{handled:2,total:6,complete:false,text:"2 of 6 steps handled"},true,false])
eq("filter: by state",[run('projectsCloseoutFilterItems(fixture.items,"todo").map((item)=>item.id)'),run('projectsCloseoutFilterItems(fixture.items,"all").length'),run('projectsCloseoutFilterItems(fixture.items,"not_applicable").length'),run('projectsCloseoutFilterItems(null,"todo")')],[[1,4],4,0,[]])
eq("actions: first step has no Back, last has no Next",[run('projectsCloseoutActions(fixture,"cleanup").map((action)=>action.id)'),run('projectsCloseoutActions(fixture,"report").map((action)=>action.id)'),run('projectsCloseoutActions(fixture,"archive").map((action)=>action.id)')],[["cancel","next"],["cancel","back","next"],["cancel","back"]])
const cleanup=run('projectsCloseoutHtml(fixture,"cleanup",{filter:"all"})')
check("cleanup: rail shows six steps and the current one",(cleanup.match(/data-pj-co="go"/g)||[]).length===6&&cleanup.includes('data-step="cleanup" aria-current="step"'))
check("cleanup: every item has a state select and a note",(cleanup.match(/data-pj-co-field="state"/g)||[]).length===4&&(cleanup.match(/data-pj-co-field="note"/g)||[]).length===4)
check("cleanup: the stored state is selected",cleanup.includes('<option value="removed" selected>Removed</option>')&&cleanup.includes('value="userdel"'))
check("cleanup: only hand made items can be deleted",(cleanup.match(/data-pj-co="item-delete"/g)||[]).length===1)
check("cleanup: a note item links to its note",cleanup.includes('data-pj-co="evidence" data-kind="note" data-ref="12"')&&(cleanup.match(/data-pj-co="evidence"/g)||[]).length===1)
check("cleanup: filter counts",cleanup.includes("To do 2")&&cleanup.includes("All 4")&&cleanup.includes("Removed 1"))
check("cleanup: finishing with open items says so",cleanup.includes("Finish with 2 items open")&&!cleanup.includes('data-pj-co="step-skip"'))
check("cleanup: the add form is closed until asked",!cleanup.includes('data-pj-co-form="add"')&&run('projectsCloseoutHtml(fixture,"cleanup",{adding:true})').includes('data-pj-co-form="add"'))
check("cleanup: a filter with no match says so",run('projectsCloseoutHtml(fixture,"cleanup",{filter:"not_applicable"})').includes("No item has this state."))
sandbox.empty=view({items:[],counts:{todo:0,removed:0,client_informed:0,not_applicable:0,total:0}})
check("cleanup: an empty list explains itself and can be marked done",run('projectsCloseoutHtml(empty,"cleanup",{})').includes("Nothing was found in Loot")&&run('projectsCloseoutHtml(empty,"cleanup",{})').includes(">Mark as done<"))
sandbox.hostile=view({project:{id:7,uid:"pj_1",name:HOSTILE,archived:false},items:[item(1,"todo",{description:HOSTILE,target:HOSTILE,note:HOSTILE,category_label:HOSTILE,origin_label:HOSTILE,evidence_label:HOSTILE,evidence_kind:"note",evidence_ref:HOSTILE})],targets:[HOSTILE],reports:[{id:1,uid:HOSTILE,title:HOSTILE,status:"draft",default:true}],osint:{available:true,profiles:[{target_id:HOSTILE,name:HOSTILE,reference:HOSTILE,retention_date:HOSTILE,planned_date:HOSTILE,erased_at:""}],message:HOSTILE},manifest:{available:true,message:HOSTILE,result:{path:HOSTILE,fingerprint:HOSTILE,built_at:"2026-12-10T10:00:00+00:00"}},steps:steps(["done"]).map((entry)=>Object.assign(entry,{label:HOSTILE,detail:HOSTILE}))})
;["cleanup","schedules","report","manifest","osint","archive"].forEach((step)=>{
const html=run('projectsCloseoutHtml(hostile,"'+step+'",{adding:true,erasing:hostile.osint.profiles[0].target_id,archiving:true})')
check("escape: "+step+" never emits a raw tag from data",!html.includes("<img")&&!html.includes('onerror="alert'),html.slice(0,200))
})
const schedules=run('projectsCloseoutHtml(fixture,"schedules",{})')
check("schedules: one click pause with the count",schedules.includes('data-pj-co="pause"')&&schedules.includes("Pause 2 schedules")&&!schedules.includes('data-pj-co="step-done"'))
sandbox.paused=view({schedules:{available:true,enabled:0,total:3,paused:2}})
check("schedules: nothing left to pause",(()=>{const html=run('projectsCloseoutHtml(paused,"schedules",{})');return !html.includes('data-pj-co="pause"')&&html.includes("Every schedule of this project is paused.")&&html.includes("2 schedules paused during this close-out.")&&html.includes('data-pj-co="step-done"')})())
const report=run('projectsCloseoutHtml(fixture,"report",{})')
check("report: reuses the finalize picker for reports that are not final",report.includes('data-report-uid="rp_1"')&&!report.includes('data-report-uid="rp_2"')&&report.includes('data-pj-co="finalize"')&&report.includes("pj-check-list"))
sandbox.finals=view({reports:[{id:2,uid:"rp_2",title:"Old",status:"final",default:false}]})
check("report: all final can be marked done",(()=>{const html=run('projectsCloseoutHtml(finals,"report",{})');return html.includes("Every linked report is final.")&&html.includes('data-pj-co="step-done"')&&!html.includes('data-pj-co="finalize"')})())
sandbox.noManifest=view({manifest:{available:false,message:"The evidence manifest is available after an update.",result:{}}})
check("manifest: missing service shows the update note and only Skip",(()=>{const html=run('projectsCloseoutHtml(noManifest,"manifest",{})');return html.includes("available after an update")&&!html.includes('data-pj-co="manifest"')&&html.includes('data-pj-co="step-skip"')&&!html.includes('data-pj-co="step-done"')})())
check("manifest: available service offers build and sign",run('projectsCloseoutHtml(fixture,"manifest",{})').includes("Build and sign the manifest"))
sandbox.built=view({manifest:{available:true,message:"",result:{built_at:"2026-12-10T10:00:00+00:00",evidence:4,files:0,signed:true,fingerprint:"ab12"}}})
check("manifest: a built manifest lists its facts",(()=>{const html=run('projectsCloseoutHtml(built,"manifest",{})');return html.includes("<dt>Evidence items</dt><dd>4</dd>")&&html.includes("<dt>Files</dt><dd>0</dd>")&&html.includes("Build and sign again")&&html.includes('data-pj-co="step-done"')})())
const osint=run('projectsCloseoutHtml(fixture,"osint",{})')
check("osint: shows the erase date and asks before erasing",osint.includes("Erase by 1 Mar 2027")&&osint.includes('data-pj-co="erase"')&&!osint.includes('data-pj-co-form="erase"')&&!osint.includes('data-pj-co="step-done"'))
check("osint: erase needs the typed name",run('projectsCloseoutHtml(fixture,"osint",{erasing:"t1"})').includes('data-pj-co-form="erase"'))
sandbox.noOsint=view({osint:{available:false,profiles:[],message:"OSINT is not part of this install."}})
check("osint: missing service is skipped",(()=>{const html=run('projectsCloseoutHtml(noOsint,"osint",{})');return html.includes("OSINT is not part of this install.")&&html.includes('data-pj-co="step-skip"')&&!html.includes('data-pj-co="erase"')})())
const archive=run('projectsCloseoutHtml(fixture,"archive",{})')
check("archive: summary tiles and record export",archive.includes("<b>1</b><span>Removed</span>")&&archive.includes('pj-co-tile is-warning"><b>2</b><span>Still open</span>')&&archive.includes('data-pj-co="record"'))
check("archive: nothing is archived without the confirm step",archive.includes('data-pj-co="archive"')&&!archive.includes('data-pj-co="archive-confirm"')&&run('projectsCloseoutHtml(fixture,"archive",{archiving:true})').includes('data-pj-co="archive-confirm"'))
sandbox.archived=view({project:{id:7,uid:"pj_1",name:"Acme",archived:true}})
check("archive: an archived project offers no archive button",(()=>{const html=run('projectsCloseoutHtml(archived,"archive",{archiving:true})');return html.includes("The project is archived.")&&!html.includes('data-pj-co="archive"')&&!html.includes('data-pj-co="archive-confirm"')})())
function click(card,action,data,closest){return card.body.listeners.click({target:{closest:(selector)=>selector==="[data-pj-co]"?{dataset:Object.assign({pjCo:action},data||{}),disabled:false,closest:closest||(()=>null)}:null}})}
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function flows(){
answers={"projects.closeout_open":Object.assign(view({step:"report"}),{added:3})}
const card=await run('projectsCloseoutOpen({id:7,name:"Acme"})')
eq("open: asks the bridge and resumes on the saved step",[calls[0],card.settings.title,card.settings.size,run("projectsCloseoutUi.step")],[["projects.closeout_open",[7]],"Close out engagement","xl","report"])
check("open: says what was collected and keeps the backdrop closed",toasts.some((toast)=>toast[0]==="3 cleanup items collected")&&card.settings.closeOnBackdrop===false)
eq("open: footer shows progress",card.status[card.status.length-1],["0 of 6 steps handled",""])
calls.length=0
eq("nav: Next stays open and saves the step",[card.settings.onAction("next",card),run("projectsCloseoutUi.step"),calls[0]],[false,"manifest",["projects.closeout_set_step",[7,"manifest"]]])
click(card,"go",{step:"cleanup"})
eq("nav: the rail jumps to a step",run("projectsCloseoutUi.step"),"cleanup")
calls.length=0
card.body.listeners.change({target:{closest:(selector)=>selector==="[data-pj-co-field]"?{dataset:{pjCoField:"state"},value:"removed",closest:(inner)=>inner==="[data-item-id]"?{dataset:{itemId:"1"}}:null}:null}})
eq("item: a state change is saved",calls[0],["projects.closeout_item_update",[1,{state:"removed"}]])
calls.length=0
card.body.listeners.change({target:{closest:(selector)=>selector==="[data-pj-co-field]"?{dataset:{pjCoField:"note"},value:"userdel",closest:(inner)=>inner==="[data-item-id]"?{dataset:{itemId:"2"}}:null}:null}})
eq("item: an unchanged note is not saved",calls.length,0)
await tick()
click(card,"step-done")
eq("cleanup: the first click with open items only warns",[calls.length,card.status[card.status.length-1][1]],[0,"warning"])
click(card,"step-done")
eq("cleanup: the second click confirms",calls[0],["projects.closeout_step",[7,"cleanup","done",true]])
await tick();calls.length=0
click(card,"step-done");click(card,"filter",{filter:"todo"});click(card,"step-done")
eq("cleanup: another action resets the confirmation",calls.length,0)
click(card,"go",{step:"archive"});await tick();calls.length=0
click(card,"archive")
eq("archive: the first click only opens the confirmation",[calls.length,run("projectsCloseoutUi.archiving")],[0,true])
click(card,"archive-cancel")
eq("archive: cancel sends nothing",[calls.length,run("projectsCloseoutUi.archiving")],[0,false])
click(card,"archive");click(card,"archive-confirm")
eq("archive: confirm sends a real true",calls[0],["projects.closeout_archive",[7,true]])
await tick();calls.length=0
click(card,"go",{step:"osint"});await tick();calls.length=0
click(card,"erase",{},(selector)=>selector==="[data-target-id]"?{dataset:{targetId:"t1"}}:null)
eq("osint: Erase now only opens the name prompt",[calls.length,run("projectsCloseoutUi.erasing")],[0,"t1"])
card.body.listeners.submit({preventDefault(){},target:{closest:(selector)=>selector==="[data-pj-co-form]"?{dataset:{pjCoForm:"erase"},elements:{confirm:{value:"web01"}}}:null}})
eq("osint: the typed name goes to the service",calls[0],["projects.closeout_osint_erase",[7,"t1","web01"]])
await tick();calls.length=0
answers["projects.closeout_pause_schedules"]=new Error("Schedules are locked")
click(card,"pause");await tick()
eq("errors: a refused action shows in the footer",card.status[card.status.length-1],["Schedules are locked","error"])
card.close()
eq("close: the wizard state is dropped",[run("projectsCloseoutUi.card"),run("projectsCloseoutUi.view")],[null,null])
answers={"projects.closeout_open":new Error("Project not found.")}
eq("open: a failure is a toast, not a card",[await run('projectsCloseoutOpen({id:9,name:"Gone"})'),toasts[toasts.length-1]],[null,["Project not found.","error"]])
}
flows().catch((error)=>{failed++;console.log("FAIL: flows threw - "+(error&&error.stack||error))}).then(()=>{
const HTML=read("UI","windows","main.html")
check("menu: the project menu opens the wizard",read("UI","js","pages","projects.js").includes('{label:"Close out engagement...",icon:"checklist",disabled:typeof projectsCloseoutOpen!=="function",fn:()=>projectsCloseoutOpen(project)}'))
if(HTML.includes("projects_closeout.js"))check("page: the stylesheet is linked with the script",HTML.includes("pages/projects_closeout.css")&&HTML.indexOf("projects_finalize.js")<HTML.indexOf("projects_closeout.js"))
;[["UI","js","pages","projects_closeout.js"],["UI","css","pages","projects_closeout.css"],["Cores","Services","projects","closeout.py"],["Cores","Bridge","mcp_closeout_tools.py"],["tests","test_project_closeout.py"],["tests","js","projects_closeout.js"]].forEach((parts)=>{
const name=parts[parts.length-1],text=read(...parts)
check(name+": LF only",!text.includes("\r"))
check(name+": no blank lines",!/\n[ \t]*\n/.test(text)&&!/^\s*\n/.test(text))
check(name+": no em or en dash",![8211,8212].some((code)=>text.includes(String.fromCharCode(code))))
if(name.endsWith(".css"))check(name+": one rule per line",text.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
if(parts[0]==="UI"&&name.endsWith(".js"))check(name+": no inline style",!/style=/.test(text))
})
console.log("projects_closeout: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
