const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const {LoyaExtensions}=require(path.join(ROOT,"UI","js","components","extension-points.js"))
global.LoyaExtensions=LoyaExtensions
const toasts=[],calls=[]
let noticeAnswer={notices:[]}
global.showToast=(message,type,place)=>toasts.push({message,type,place})
global.bridgeResolve=(name)=>name==="schedules.notices"?{fn:()=>null}:null
global.bridgeCall=(name,args)=>{calls.push([name,args]);return name==="schedules.notices"?Promise.resolve(noticeAnswer):Promise.resolve(null)}
global.document={hasFocus:()=>false,hidden:false,getElementById:()=>null}
const {LoyaScheduleEditor:Editor}=require(path.join(ROOT,"UI","js","components","run-schedule-editor.js"))
const {LoyaSchedules:Schedules}=require(path.join(ROOT,"UI","js","components","run-schedules.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
async function main(){
check("daily spec from the form",JSON.stringify(Editor.specFromForm({type:"daily",time:"02:00"}))==='{"type":"daily","time":"02:00"}')
check("weekly spec keeps valid days in order",JSON.stringify(Editor.specFromForm({type:"weekly",days:[4,0,9],time:"08:00"}).days)==="[0,4]")
check("interval spec is a number",Editor.specFromForm({type:"interval",minutes:"90"}).minutes===90)
check("once spec keeps the local time",Editor.specFromForm({type:"once",at:"2026-12-24T09:30"}).at==="2026-12-24T09:30")
check("spec text daily",Editor.specText({type:"daily",time:"02:00"})==="Daily at 02:00")
check("spec text weekly",Editor.specText({type:"weekly",days:[0,4],time:"08:00"})==="Weekly on Mon, Fri at 08:00")
check("spec text hours and days",Editor.specText({type:"interval",minutes:120})==="Every 2 hours"&&Editor.specText({type:"interval",minutes:1440})==="Every 1 day"&&Editor.specText({type:"interval",minutes:45})==="Every 45 minutes")
check("spec text once",Editor.specText({type:"once",at:"2026-12-24T09:30"})==="Once at 2026-12-24 09:30")
check("interval under 15 minutes is refused",Editor.specProblem({type:"interval",minutes:10})!=="")
check("weekly needs a day",Editor.specProblem({type:"weekly",days:[],time:"08:00"})==="Pick at least one day.")
const chainPayload=Editor.payloadFromForm({name:" Nightly ",kind:"chain",chain_id:"7",target_ids:["t1"],type:"daily",time:"02:00",project_uid:"pj_0123456789abcdef"})
check("chain payload",chainPayload.name==="Nightly"&&chainPayload.chain_id===7&&chainPayload.kind==="chain"&&chainPayload.project_uid==="pj_0123456789abcdef"&&!("command_id" in chainPayload))
const entryPayload=Editor.payloadFromForm({name:"Night",kind:"chain",chain_id:"7",entry_node:"n4",target_ids:["t1"],type:"daily",time:"02:00"})
check("a chain payload carries its Schedule trigger",entryPayload.entry_node==="n4"&&!("entry_node" in entryPayload.spec))
check("a bad trigger id or a rescan never carries one",!("entry_node" in Editor.payloadFromForm({name:"x",kind:"chain",chain_id:1,entry_node:"a b<script>",type:"daily",time:"02:00"}))&&!("entry_node" in Editor.payloadFromForm({name:"x",kind:"rescan",command:"CommandsNotes:1",entry_node:"n4",type:"daily",time:"02:00"})))
check("the trigger is read from the preset or from its spec",Editor.entryNodeOf({entry_node:"n2"})==="n2"&&Editor.entryNodeOf({spec:{type:"daily",entry_node:"n9"}})==="n9"&&Editor.entryNodeOf({spec:{entry_node:"../x"}})===""&&Editor.entryNodeOf(null)==="")
check("the trigger line names the title and the id",Editor.entryText("Nightly sweep","n4")==="Starts at: Schedule trigger \"Nightly sweep\" (n4)"&&Editor.entryText("","n4")==="Starts at: Schedule trigger n4")
check("the list says which rows start at a Schedule trigger",Schedules.rowSummary({kind:"diagram",spec_text:"Daily at 02:00",target_ids:["t1"],spec:{type:"daily",entry_node:"n4"}}).indexOf("starts at Schedule trigger n4")>=0&&Schedules.rowSummary({kind:"diagram",spec_text:"Daily at 02:00",target_ids:["t1"],spec:{type:"daily"}}).indexOf("Schedule trigger")<0)
const scanPayload=Editor.payloadFromForm({name:"Scan",kind:"rescan",command:"CommandsNotes:12",target_ids:["t1"],type:"interval",minutes:60})
check("rescan payload splits the command key",scanPayload.command_src==="CommandsNotes"&&scanPayload.command_id===12&&!("chain_id" in scanPayload))
check("form problems in order",Editor.formProblem({kind:"chain"})==="Give the schedule a name."&&Editor.formProblem({name:"x",kind:"chain"})==="Choose the Action Chain."&&Editor.formProblem({name:"x",kind:"chain",chain_id:1})==="Pick at least one profile."&&Editor.formProblem({name:"x",kind:"chain",chain_id:1,target_ids:["a"],type:"daily",time:"02:00"})==="")
const plan={name:"Nightly",blocking:[],typed_name_required:true,risks:{destructive:true,block_enforcement:false,out_of_scope:["db01"],unsafe_values:[],outside_window:[],secrets_used:["password"],new_values:[],approval_steps:0,noise:"noisy",scope_checked:true}}
const lines=Editor.riskLines(plan)
check("risk lines name destructive, scope, secrets and noise",lines[0].level==="high"&&/Destructive/.test(lines[0].text)&&lines.some((line)=>/db01/.test(line.text))&&lines.some((line)=>/\{password\}/.test(line.text))&&lines.some((line)=>line.text==="Noise level: noisy"&&line.level==="medium"))
check("risk lines never carry values",!JSON.stringify(lines).includes("192.0.2"))
check("approval needs the tick",!Editor.approvalReady(plan,false,"Nightly"))
check("risky approval needs the exact name",!Editor.approvalReady(plan,true,"nightly")&&Editor.approvalReady(plan,true," Nightly "))
check("plain approval needs only the tick",Editor.approvalReady({name:"a",blocking:[],typed_name_required:false},true,""))
check("blocking plan cannot be approved",!Editor.approvalReady({name:"a",blocking:["No profile can run"],typed_name_required:false},true,""))
check("apply mode says why the schedule is risky",Editor.riskLines({risks:{profile_apply:2}}).some((line)=>line.level==="high"&&/Add to profile/.test(line.text)&&/2 nodes/.test(line.text))&&Editor.riskLines({risks:{profile_apply:1}}).some((line)=>/1 node /.test(line.text))&&!Editor.riskLines({risks:{profile_apply:0}}).length)
check("not scope checked shows a low line",Editor.riskLines({risks:{scope_checked:false}}).some((line)=>line.level==="low"))
check("toolbar registered",LoyaExtensions.list("chains.toolbar").some((spec)=>spec.id==="schedules"&&spec.label==="Schedules"&&typeof spec.run==="function"))
check("row action registered",LoyaExtensions.list("chains.row_actions").some((spec)=>spec.id==="schedule"&&spec.label==="Schedule..."&&typeof spec.run==="function"))
check("project tab registered",LoyaExtensions.list("projects.tabs").some((spec)=>spec.id==="schedules"&&typeof spec.mount==="function"))
check("settings card registered in Extensions",LoyaExtensions.list("settings.cards").some((spec)=>spec.id==="scheduled-runs"&&spec.section==="extensions"&&spec.title==="Scheduled runs"))
check("state text",Schedules.stateText({state:"ok",enabled:true,approval:{expired:false}})==="Approved"&&Schedules.stateText({state:"ok",approval:{expired:true}})==="Approval expired"&&Schedules.stateText({running:true})==="Running"&&Schedules.stateText({state:"needs_approval",approval:{}})==="Needs approval")
check("row summary",Schedules.rowSummary({kind:"rescan",spec_text:"Daily at 02:00",target_ids:["a"],enabled:false,last_log:{state:"partial"}})==="Rescan | Daily at 02:00 | 1 profile | last: Partly done")
noticeAnswer={notices:[{message:"Scheduled run 'Nightly' finished: 2 done",level:"success",place:{kind:"page",page:"chains"}},{message:"",level:"info"}]}
const shown=await Schedules.pollNotices()
check("notices polled with focus state",calls.some(([name,args])=>name==="schedules.notices"&&args[0]===false))
check("notices become toasts",shown.length===1&&toasts.length===1&&toasts[0].type==="success"&&toasts[0].place.page==="chains")
global.bridgeResolve=()=>null
check("no poll without the bridge method",(await Schedules.pollNotices()).length===0)
for(const name of ["run-schedules.js","run-schedule-editor.js"]){
const source=fs.readFileSync(path.join(ROOT,"UI","js","components",name),"utf8")
check(name+" style: no blank lines, comments or long dashes",!/\n\s*\n/.test(source)&&!/(^|[^:])\/\/|\/\*/.test(source)&&!new RegExp("["+String.fromCharCode(8211,8212)+"]").test(source)&&!source.includes("\r"))
check(name+" never uses innerHTML",!source.includes("innerHTML"))
}
const css=fs.readFileSync(path.join(ROOT,"UI","css","run-schedules.css"),"utf8")
check("css one rule per line and WebKitGTK safe",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/:has\(|color-mix|@container/.test(css)&&css.split("\n").filter(Boolean).every((line)=>line.startsWith(".rs-")))
console.log((failed?"FAIL":"PASS")+" run_schedules: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
}
main()
