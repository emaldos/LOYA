const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","flow-triggers.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
class FakeElement{
constructor(tag){this.tagName=tag;this.children=[];this.className="";this.listeners={};this.disabled=false;this.title="";this.type="";this.parent=null;this.own=""}
get textContent(){return this.own+this.children.map((child)=>child.textContent).join(" ")}
set textContent(value){this.own=String(value);this.children=[]}
get isConnected(){let node=this;while(node.parent)node=node.parent;return node.root===true}
append(...nodes){nodes.forEach((node)=>{node.parent=this;this.children.push(node)})}
addEventListener(name,run){this.listeners[name]=run}
click(){if(!this.disabled&&this.listeners.click)this.listeners.click({stopPropagation(){}})}
all(){return this.children.reduce((list,child)=>list.concat([child],child.all()),[])}
byClass(name){return this.all().filter((node)=>(" "+node.className+" ").indexOf(" "+name+" ")>=0)}
button(text){return this.all().filter((node)=>node.tagName==="button"&&node.own===text)[0]}
}
global.document={createElement:(tag)=>new FakeElement(tag)}
const calls=[],toasts=[],opened=[]
let confirmAnswer=true,answers={}
global.appConfirm=(text,options)=>{calls.push(["confirm",text,options]);return Promise.resolve(confirmAnswer)}
global.LoyaScheduleEditor={open:(preset,onSaved,options)=>opened.push({preset,onSaved,options})}
const {LoyaFlowTriggers:T}=require(path.join(ROOT,"UI","js","components","flow-triggers.js"))
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
const APPROVED="2026-12-01T10:00:00+00:00"
const row=(extra)=>Object.assign({id:5,name:"Nightly",kind:"diagram",chain_id:7,enabled:true,state:"ok",spec:{type:"daily",time:"02:00",entry_node:"n4"},spec_text:"Daily at 02:00",target_ids:["t1","t2"],next_run_at:"2026-12-12T02:00:00+00:00",approval:{approved_at:APPROVED,expires_at:"2026-12-31T10:00:00+00:00",expired:false},last_log:null},extra||{})
async function main(){
check("no innerHTML, no HTML strings and no run source in the component",!/innerHTML|insertAdjacentHTML|outerHTML|source\s*:/.test(SOURCE))
check("the component only uses existing schedule and flow endpoints",JSON.stringify(Array.from(new Set(SOURCE.match(/"(schedules|flows)\.[a-z_]+"/g))).sort())===JSON.stringify(['"flows.diff_baselines"','"flows.forget_baseline"','"schedules.delete"','"schedules.enable"','"schedules.list"','"schedules.run_now"','"schedules.settings"']))
eq("stamp reads ISO times with microseconds and numbers",[T.stamp("2026-12-01T10:00:00.123456+00:00"),T.stamp(42),T.stamp(""),T.stamp("junk")],[Date.UTC(2026,11,1,10,0,0,123),42,0,0])
eq("linked rows: only chain rows of this trigger",T.linkedRows([row(),row({id:6,spec:{type:"daily",entry_node:"n9"}}),row({id:7,spec:{type:"daily"}}),row({id:8,kind:"rescan"}),null],"n4").map((item)=>item.id),[5])
eq("the server approval state decides; an older row without it falls back to the stored state",[T.approvalCode(row({approval_state:{ok:true,code:"ok",message:""}})),T.approvalCode(row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})),T.approvalCode(row({approval_state:{ok:false,code:"expired",message:"x"}})),T.approvalCode(row({state:"needs_approval"})),T.approvalCode(row({approval:{expired:true}})),T.approvalCode(row()),T.approvalCode(row({state:"ok",approval_state:{ok:false,code:"weird"}}))],["ok","needs_approval","expired","needs_approval","expired","ok","needs_approval"])
eq("row states",[T.rowState(row()).key,T.rowState(row({enabled:false})).key,T.rowState(row({running:true})).key,T.rowState(row({waiting:true})).key,T.rowState(row({state:"needs_approval"})).key,T.rowState(row({approval:{approved_at:APPROVED,expired:true}})).key,T.rowState(row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})).key,T.rowState(row({state:"error"})).key,T.rowState(row({state:"needs_approval",approval_state:{ok:true,code:"ok",message:""}})).key],["ok","off","running","waiting","needs_approval","expired","needs_approval","error","ok"])
eq("only a refused or expired approval asks for approval",[T.rowState(row()).needsApproval,T.rowState(row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})).needsApproval,T.rowState(row({state:"expired"})).needsApproval,T.rowState(row({enabled:false})).needsApproval],[false,true,true,false])
eq("node summary: unsaved, loading, none",[T.nodeSummary([row()],"n4",{saved:false,loaded:true}),T.nodeSummary(null,"n4",{saved:true,loaded:false}),T.nodeSummary([],"n4",{saved:true,loaded:true})],[{text:"Save the diagram first",tone:"off"},null,{text:"No schedule yet",tone:"off"}])
eq("node summary: one, many, off, needs approval, global off",[T.nodeSummary([row()],"n4",{saved:true,loaded:true}),T.nodeSummary([row(),row({id:6})],"n4",{saved:true,loaded:true}),T.nodeSummary([row({enabled:false})],"n4",{saved:true,loaded:true}),T.nodeSummary([row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})],"n4",{saved:true,loaded:true}),T.nodeSummary([row()],"n4",{saved:true,loaded:true,globalOff:true})],[{text:"Daily at 02:00",tone:"ok"},{text:"2 schedules",tone:"ok"},{text:"Daily at 02:00 (off)",tone:"off"},{text:"Needs approval",tone:"warn"},{text:"Daily at 02:00 (scheduled runs are off)",tone:"off"}])
eq("the preset of a new schedule links the trigger and never names a source",T.presetFor({id:7,name:"Recon"},{id:"n4",title:"Nightly"}),{kind:"chain",chain_id:7,chain_name:"Recon",entry_node:"n4",entry_title:"Nightly",name:"Recon (Nightly)"})
check("the preset name fits the 120 character limit",T.presetFor({id:7,name:"x".repeat(200)},{id:"n4",title:""}).name.length===120)
eq("approval and run texts",[T.approvalText(row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})),T.approvalText(row({state:"needs_approval"})),T.approvalText(row()).indexOf("Valid until "),T.lastRunText(row()),T.lastRunText(row({last_log:{state:"failed",started_at:"",message:"boom"}})),T.nextRunText(row({enabled:false}))],["The chain changed after it was approved. Check and approve the schedule again.","Needs a new approval",0,"Never","Failed: boom","Off"])
eq("orphans: schedules whose trigger is not a Schedule node in the saved diagram",[T.orphanRows([row(),row({id:6,spec:{type:"daily",entry_node:"n9"}}),row({id:7,spec:{type:"daily"}}),row({id:8,kind:"rescan",spec:{entry_node:"zz"}})],{n4:"schedule",n9:"wait"}).map((item)=>item.id),T.orphanWarning([]),T.orphanWarning([row()])],[[6],"","1 schedule of this chain has no Schedule trigger in the saved diagram and will not run: 'Nightly'. Put the trigger back, or delete it in Schedules."])
eq("delete question: only for triggers with schedules",[T.deleteQuestion([{id:"n9",type:"schedule"}],[row()]),T.deleteQuestion([{id:"n4",type:"wait"}],[row()]),T.deleteQuestion([{id:"n4",type:"schedule",title:"Nightly"}],[row(),row({id:6})]).detail,T.deleteQuestion([{id:"n4",type:"schedule",title:"Nightly"}],[row()]).extraLabel],[null,null,"2 schedules start here; they will stop working once the diagram is saved without the trigger: 'Nightly', 'Nightly'.","Delete it and 1 schedule"])
eq("baseline text",[T.baselineText(null),T.baselineText({targets:0}),T.baselineText({targets:1,updated_at:""}),T.baselineText({targets:3,updated_at:""})],["No baseline yet: the first real run stores one.","No baseline yet: the first real run stores one.","Baseline: stored for 1 target.","Baseline: stored for 3 targets."])
let chain={id:7,name:"Recon",saved:true,dirty:false,savedTypes:{n4:"schedule",n6:"diff"}},updates=0
answers={"schedules.list":[row({name:"<img src=x onerror=1>"})],"schedules.settings":{enabled:false},"flows.diff_baselines":{n6:{targets:2,updated_at:""}},"flows.forget_baseline":{removed:2},"schedules.run_now":{started:true},"schedules.enable":{},"schedules.delete":{}}
const bridge=(name,args)=>{calls.push([name,args]);return name in answers?Promise.resolve(answers[name]):Promise.reject(new Error("no "+name))}
const triggers=T.create({chain:()=>chain,bridge,toast:(text,kind)=>toasts.push([text,kind]),onUpdate:()=>{updates++}})
const host=new FakeElement("div");host.root=true
const slot=new FakeElement("div");host.append(slot)
const node={id:"n4",type:"schedule",title:"Nightly",config:{}}
const early=[triggers.summaryFor(node),triggers.summaryFor(node),triggers.summaryFor({id:"n1",type:"start"})]
await tick();await tick()
eq("summary before the list arrives falls back to the default and asks for the list once",[early,calls.filter((call)=>call[0]==="schedules.list").length],[[null,null,null],1])
eq("the list is asked for this chain only",calls.filter((call)=>call[0]==="schedules.list")[0][1],[{chain_id:7}])
await tick();await tick()
eq("summary after the list: global off wins over the timetable",[triggers.summaryFor(node),updates>0],[{text:"Daily at 02:00 (scheduled runs are off)",tone:"off"},true])
triggers.extras(node,slot)
check("a hostile schedule name stays text",slot.byClass("ft-card-name")[0].own==="<img src=x onerror=1>"&&slot.all().every((item)=>item.tagName!=="img"))
global.openSettingsTab=(tab,options)=>{calls.push(["settings",tab,options])}
check("the panel says scheduled runs are off and where to turn them on",slot.byClass("ft-notice-warn").some((item)=>/Settings > Extensions > Scheduled runs/.test(item.textContent)))
slot.button("Open Settings").click()
eq("Open Settings only navigates, it never changes a setting",[calls.filter((call)=>call[0]==="settings").map((call)=>call[1]),calls.some((call)=>call[0]==="schedules.set_settings")],[["extensions"],false])
eq("an approved row has no approve button; run now is live",[!!slot.button("Check and approve"),slot.button("Run now").disabled,slot.button("Disable").disabled],[false,false,false])
slot.button("New schedule").click()
eq("New schedule opens the existing editor with the trigger preset",[opened.length,opened[0].preset.kind,opened[0].preset.chain_id,opened[0].preset.entry_node,opened[0].preset.name,"id" in opened[0].preset],[1,"chain",7,"n4","Recon (Nightly)",false])
slot.button("Edit").click()
eq("Edit hands the stored row over, trigger included",[opened[1].preset.id,opened[1].preset.spec.entry_node,opened[1].preset.entry_title,!!opened[1].options.check],[5,"n4","Nightly",false])
slot.button("Run now").click();await tick();await tick()
eq("Run now calls the scheduler endpoint with the id only",calls.filter((call)=>call[0]==="schedules.run_now").map((call)=>call[1]),[[5]])
slot.button("Disable").click();await tick();await tick()
eq("Disable calls schedules.enable(id,false)",calls.filter((call)=>call[0]==="schedules.enable").map((call)=>call[1]),[[5,false]])
confirmAnswer=false;slot.button("Delete").click();await tick();await tick()
check("Delete asks first and does nothing on cancel",calls.some((call)=>call[0]==="confirm"&&call[2].danger===true)&&!calls.some((call)=>call[0]==="schedules.delete"))
confirmAnswer=true;slot.button("Delete").click();await tick();await tick();await tick()
eq("Delete after the confirmation",calls.filter((call)=>call[0]==="schedules.delete").map((call)=>call[1]),[[5]])
answers["schedules.list"]=[row({approval_state:{ok:false,code:"needs_approval",message:"The chain changed after it was approved. Check and approve the schedule again."}})]
chain=Object.assign({},chain,{dirty:true})
await triggers.loadSchedules(true)
eq("delete: a trigger with schedules asks, a node without them does not",[triggers.confirmDelete([{id:"n2",type:"command"}]),triggers.confirmDelete([{id:"n9",type:"schedule"}]),typeof triggers.confirmDelete([{id:"n4",type:"schedule",title:"Nightly"}]).then],[null,null,"function"])
confirmAnswer=false
eq("delete: keeping the trigger deletes nothing",[await triggers.confirmDelete([{id:"n4",type:"schedule",title:"Nightly"}]),calls.filter((call)=>call[0]==="schedules.delete").length],[false,1])
confirmAnswer=true
eq("delete: the trigger only",[await triggers.confirmDelete([{id:"n4",type:"schedule",title:"Nightly"}]),calls.filter((call)=>call[0]==="schedules.delete").length,/1 schedule starts here; it will stop working/.test(calls.filter((call)=>call[0]==="confirm").pop()[1])],[true,1,true])
confirmAnswer="extra"
eq("delete: the trigger and its schedules, through schedules.delete",[await triggers.confirmDelete([{id:"n4",type:"schedule",title:"Nightly"}]),calls.filter((call)=>call[0]==="schedules.delete").map((call)=>call[1])],[true,[[5],[5]]])
confirmAnswer=true
chain=Object.assign({},chain,{savedTypes:{n6:"diff"}})
eq("save: a diagram saved without the trigger warns about its schedules",[/1 schedule of this chain has no Schedule trigger/.test(await triggers.afterSave()),toasts.some((item)=>/has no Schedule trigger/.test(item[0]))],[true,true])
chain=Object.assign({},chain,{savedTypes:{n4:"schedule",n6:"diff"}})
eq("save: nothing to warn about when every trigger is still there",await triggers.afterSave(),"")
triggers.repaint()
eq("a changed diagram: needs approval with the server reason, run now locked, one click to check and approve",[slot.byClass("ft-chip")[0].own,slot.button("Run now").disabled,!!slot.button("Check and approve"),slot.byClass("ft-notice-info").length,slot.byClass("ft-kv-warn")[0].textContent.indexOf("The chain changed after it was approved")>=0],["Needs approval",true,true,1,true])
slot.button("Check and approve").click()
eq("Check and approve opens the editor on that row and asks it to check the plan",[opened[opened.length-1].preset.id,opened[opened.length-1].options.check],[5,true])
chain=Object.assign({},chain,{savedTypes:{n6:"diff"}})
triggers.extras(node,slot)
eq("an unsaved trigger: save first, nothing to open",[slot.byClass("ft-notice-info")[0].own.indexOf("Save the diagram first"),slot.button("New schedule").disabled,triggers.summaryFor(node)],[0,true,{text:"Save the diagram first",tone:"off"}])
const diffNode={id:"n6",type:"diff",title:"Port changes",config:{mode:"previous"}}
triggers.extras(diffNode,slot)
await tick();await tick()
eq("diff: the stored baseline is shown and can be forgotten",[slot.byClass("ft-baseline")[0].own,slot.button("Forget baseline").disabled],["Baseline: stored for 2 targets.",false])
confirmAnswer=false;slot.button("Forget baseline").click();await tick();await tick()
check("diff: forgetting asks first",!calls.some((call)=>call[0]==="flows.forget_baseline"))
confirmAnswer=true;answers["flows.diff_baselines"]={};slot.button("Forget baseline").click();await tick();await tick();await tick();await tick()
eq("diff: forget names the chain and the node, then the panel reads again",[calls.filter((call)=>call[0]==="flows.forget_baseline").map((call)=>call[1]),slot.byClass("ft-baseline")[0].own,slot.button("Forget baseline").disabled],[[[7,"n6"]],"No baseline yet: the first real run stores one.",true])
triggers.extras({id:"n6",type:"diff",title:"x",config:{mode:"values"}},slot)
eq("diff: comparing two values has no baseline panel",slot.children.length,0)
triggers.extras({id:"n2",type:"command",title:"x",config:{}},slot)
eq("other node types get nothing",slot.children.length,0)
const before=calls.length
triggers.destroy();triggers.extras(node,slot);await triggers.loadSchedules(true)
eq("a destroyed panel draws and asks nothing",calls.length,before)
console.log("")
console.log("flow_triggers: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
