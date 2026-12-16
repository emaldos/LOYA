const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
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
global.document={createElement:(tag)=>new FakeElement(tag),hasFocus:()=>false,hidden:false,getElementById:()=>null}
const calls=[],opened=[]
global.appConfirm=()=>Promise.resolve(true)
global.bridgeCall=(name,args)=>{calls.push([name,args]);return Promise.resolve(null)}
global.bridgeResolve=()=>null
const sandbox={module:{exports:{}},console}
sandbox.LoyaElements=require(path.join(ROOT,"UI","js","components","elements.js"))
vm.createContext(sandbox)
vm.runInContext(read("UI","js","components","flow-catalog.js")+"\n"+read("UI","js","components","flow-model.js"),sandbox)
const M=sandbox.module.exports
const {LoyaScheduleEditor:Editor}=require(path.join(ROOT,"UI","js","components","run-schedule-editor.js"))
const {LoyaSchedules:Schedules}=require(path.join(ROOT,"UI","js","components","run-schedules.js"))
global.LoyaScheduleEditor={open:(preset,onSaved,options)=>opened.push({preset,onSaved,options})}
const {LoyaFlowTriggers:T}=require(path.join(ROOT,"UI","js","components","flow-triggers.js"))
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
const row=(extra)=>Object.assign({id:9,name:"On new port",kind:"diagram",chain_id:7,enabled:true,state:"ok",spec:{type:"event",entry_node:"e1"},spec_text:"When its event happens",target_ids:["t1"],next_run_at:"",approval:{approved_at:"2026-12-01T10:00:00+00:00",expires_at:"2026-12-31T10:00:00+00:00"},approval_state:{ok:true,code:"ok",message:""},last_log:null},extra||{})
async function main(){
const spec=M.FLOW_NODE_TYPES.event_trigger
check("the catalog has the Event trigger next to the Schedule trigger",!!spec&&spec.category==="input"&&spec.category===M.FLOW_NODE_TYPES.schedule.category&&spec.icon==="flow-event"&&spec.input===false)
eq("it is an entry node with one out port",[M.flowIsEntryType("event_trigger"),M.flowIsRootType("event_trigger"),M.FLOW_ENTRY_TYPES.slice(),spec.ports],[true,true,["schedule","event_trigger"],["out"]])
const eventField=spec.fields.filter((field)=>field.key==="event")[0]
eq("the event kinds of the node match the labels of the model",eventField.options.map((option)=>[option.value,option.label]),Object.keys(M.FLOW_EVENT_LABELS).map((key)=>[key,M.FLOW_EVENT_LABELS[key]]))
eq("the inspector fields are the filters and the limits",spec.fields.map((field)=>field.key),["event","ports","status","severity","expiring_days","max_per_hour","cooldown_minutes"])
eq("the filters show only for their event",[spec.fields[1].show_if,spec.fields[2].show_if,spec.fields[3].show_if,spec.fields[4].show_if],[{event:["port_opened","port_closed"]},{event:["finding_status"]},{event:["finding_status"]},{event:["certificate"]}])
eq("the limits are bounded",[spec.fields[5].min,spec.fields[5].max,spec.fields[6].min,spec.fields[6].max,spec.defaults.max_per_hour,spec.defaults.cooldown_minutes],[1,20,0,1440,4,10])
eq("node summary on the canvas",[M.flowNodeSummary({type:"event_trigger",config:{event:"port_opened",ports:"22, 443"}}),M.flowNodeSummary({type:"event_trigger",config:{event:"finding_status",status:"fixed",ports:"22"}}),M.flowNodeSummary({type:"event_trigger",config:{event:"held_item"}}),M.flowNodeSummary({type:"event_trigger",config:{}})],["On: Port opened (22, 443)","On: Finding status changed to fixed","On: New held OSINT item","On: Port opened"])
check("the editor has the icon and the stylesheet has the local icon file",read("UI","js","components","flow-editor.js").indexOf('"flow-event":')>=0&&read("UI","css","chains-icons.css").indexOf("Assets/icons/flow-event.svg")>=0&&fs.existsSync(path.join(ROOT,"Assets","icons","flow-event.svg")))
check("a step run skips the trigger like the Schedule trigger",/FLOW_RUN_STEP_SKIP=\["start","schedule","event_trigger","comment"\]/.test(read("UI","js","components","flow-run.js")))
eq("the editor sends an event spec with no timetable",[Editor.specFromForm({type:"event",time:"02:00",minutes:5}),Editor.specText({type:"event"}),Editor.specProblem({type:"event"})],[{type:"event"},"When its event happens",""])
const payload=Editor.payloadFromForm({name:"On new port",kind:"chain",chain_id:"7",entry_node:"e1",target_ids:["t1"],type:"event"})
eq("the payload carries the trigger and the event spec",[payload.entry_node,payload.spec,Editor.formProblem({name:"On new port",kind:"chain",chain_id:"7",entry_node:"e1",target_ids:["t1"],type:"event"})],["e1",{type:"event"},""])
eq("an event preset is told from a schedule preset",[Editor.isEvent({entry_type:"event_trigger"}),Editor.isEvent({spec:{type:"event"}}),Editor.isEvent({spec:{type:"daily"}}),Editor.isEvent(null)],[true,true,false,false])
eq("the trigger line names the Event trigger",[Editor.entryText("Port watch","e1",true),Editor.entryText("","e1",true),Editor.entryText("","n4")],["Starts at: Event trigger \"Port watch\" (e1)","Starts at: Event trigger e1","Starts at: Schedule trigger n4"])
check("the list says which rows start at an Event trigger",Schedules.rowSummary(row()).indexOf("starts at Event trigger e1")>=0&&Schedules.rowSummary(row()).indexOf("When its event happens")>=0)
eq("the preset of a new event run links the trigger and carries the event spec",T.presetFor({id:7,name:"Recon"},{id:"e1",type:"event_trigger",title:""}),{kind:"chain",chain_id:7,chain_name:"Recon",entry_node:"e1",entry_title:"Event trigger",entry_type:"event_trigger",spec:{type:"event"},name:"Recon (Event trigger)"})
eq("orphans: an event run needs an Event trigger, a schedule needs a Schedule trigger",T.orphanRows([row(),row({id:10,spec:{type:"daily",entry_node:"e1"}}),row({id:11,spec:{type:"event",entry_node:"n4"}}),row({id:12,spec:{type:"daily",entry_node:"n4"}})],{e1:"event_trigger",n4:"schedule"}).map((item)=>item.id),[10,11])
eq("node summary: none, one, global off",[T.nodeSummary([],"e1",{saved:true,loaded:true,event:true}),T.nodeSummary([row()],"e1",{saved:true,loaded:true,event:true}),T.nodeSummary([row()],"e1",{saved:true,loaded:true,event:true,globalOff:true})],[{text:"No event run yet",tone:"off"},{text:"When its event happens",tone:"ok"},{text:"When its event happens (event triggers are off)",tone:"off"}])
eq("an event row has no next time",[T.nextRunText(row()),T.nextRunText(row({enabled:false}))],["When its event happens","Off"])
const question=T.deleteQuestion([{id:"e1",type:"event_trigger",title:"Port watch"}],[row()])
check("deleting an Event trigger with runs asks first",!!question&&question.message==="Delete the Event trigger \"Port watch\"?"&&question.rows.length===1)
let chain={id:7,name:"Recon",saved:true,dirty:false,savedTypes:{e1:"event_trigger"}}
const answers={"schedules.list":[row()],"schedules.settings":{enabled:true,event_triggers:false}}
const bridge=(name,args)=>{calls.push([name,args]);return name in answers?Promise.resolve(answers[name]):Promise.reject(new Error("no "+name))}
const triggers=T.create({chain:()=>chain,bridge,toast:()=>{}})
const host=new FakeElement("div");host.root=true
const slot=new FakeElement("div");host.append(slot)
const node={id:"e1",type:"event_trigger",title:"Port watch",config:{event:"port_opened"}}
triggers.summaryFor(node)
await tick();await tick();await tick()
eq("summary: the event kill switch decides, not the scheduled runs switch",triggers.summaryFor(node),{text:"When its event happens (event triggers are off)",tone:"off"})
triggers.extras(node,slot)
check("the inspector panel shows the event runs and the kill switch notice",slot.textContent.indexOf("Event runs")>=0&&slot.textContent.indexOf("Event triggers are off")>=0&&slot.byClass("ft-card").length===1&&slot.textContent.indexOf("never out of scope")>=0)
slot.button("New event run").click()
eq("New event run opens the shared approval editor with the event preset",[opened.length,opened[0].preset.entry_type,opened[0].preset.spec],[1,"event_trigger",{type:"event"}])
answers["schedules.settings"]={enabled:false,event_triggers:true}
await triggers.loadSchedules(true)
eq("with the kill switch on the trigger is live even when scheduled runs are off",[triggers.summaryFor(node),slot.textContent.indexOf("Event triggers are off")],[{text:"When its event happens",tone:"ok"},-1])
check("the settings card has the kill switch and saves it alone",/line\(events,"Event triggers"/.test(read("UI","js","components","run-schedules.js"))&&/save\(\{event_triggers:events\.checked\}\)/.test(read("UI","js","components","run-schedules.js")))
console.log("")
console.log("flow_event_trigger: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
