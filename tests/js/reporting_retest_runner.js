const path=require("path")
const fs=require("fs")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const source=read("UI","js","pages","reporting_retest_runner.js")
const css=read("UI","css","pages","reporting_retest_runner.css")
const html=read("UI","windows","main.html")
const page=read("UI","js","pages","reporting.js")
const runner=require(path.join(ROOT,"UI","js","pages","reporting_retest_runner.js"))
const pure=runner._pure
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const PLAN={report_id:5,is_retest:true,counts:{command:1,chain:1,manual:1},items:[
{finding_id:11,number:"F-01",title:"Old <Tomcat>",origin:"command",command:"nmap -sV 10.0.0.5",label:"nmap -sV 10.0.0.5",reason:""},
{finding_id:12,number:"F-02",title:"Open share",origin:"chain",chain_id:7,chain_name:"Share sweep",label:"Run the chain Share sweep again",reason:""},
{finding_id:13,number:"F-03",title:"Weak policy",origin:"manual",label:"Manual retest",reason:"No terminal command or chain run is linked to this finding."}]}
check("public surface",typeof runner.mount==="function"&&typeof runner.forget==="function")
check("runnable",pure.runnable(PLAN.items[0])&&pure.runnable(PLAN.items[1])&&!pure.runnable(PLAN.items[2])&&!pure.runnable(null))
check("picked skips manual, unchecked and busy rows",pure.picked(PLAN,{}).length===2&&pure.picked(PLAN,{11:{phase:"idle",checked:false}}).length===1&&pure.picked(PLAN,{12:{phase:"running",checked:true}}).length===1)
check("summary text",pure.summaryText(PLAN)==="1 command and 1 chain can run again, 1 manual."&&/no findings/.test(pure.summaryText({items:[]})))
check("the closed panel only offers the button",pure.panelHtml(null,{}).includes('data-rrr-action="open"')&&!pure.panelHtml(null,{}).includes("rrr-list"))
const panel=pure.panelHtml(PLAN,{})
check("panel lists every finding with its origin",panel.includes("rrr-origin-command")&&panel.includes("rrr-origin-chain")&&panel.includes("rrr-origin-manual")&&panel.includes(">Manual<"))
check("panel escapes titles",!panel.includes("<Tomcat>")&&panel.includes("Old &lt;Tomcat&gt;"))
check("a manual row has no run button and a disabled box",/data-finding="13"[^>]*disabled/.test(panel)&&!/data-rrr-action="run-one" data-finding="13"/.test(panel)&&panel.includes("No terminal command"))
check("the confirm list shows what will run",pure.confirmHtml(PLAN.items.slice(0,2)).includes("nmap -sV 10.0.0.5")&&pure.confirmHtml(PLAN.items.slice(0,2)).includes("Chain: Share sweep")&&pure.confirmHtml(PLAN.items).includes("scope check"))
const proposed=pure.rowHtml(PLAN.items[0],{phase:"proposed",runKey:"rt1",result:{proposal:"fixed",proposal_label:"Fixed",why:"Most is gone",summary:"1 added, 2 removed",removed:["<b>gone"],added:["new"]}})
check("a proposal offers the three results with the proposed one marked",proposed.includes("Proposed: Fixed")&&/rpg-btn-primary" data-rrr-action="confirm" data-result="fixed"/.test(proposed)&&proposed.includes('data-result="not_fixed"')&&proposed.includes('data-result="partially_fixed"')&&!proposed.includes("<b>gone"))
function fakeRoot(){
const listeners={}
return {innerHTML:"",className:"",addEventListener:(name,call)=>{listeners[name]=call},listeners}
}
function harness(overrides){
runner.forget()
const calls=[];const scheduled=[];const confirmed=[]
const answers=Object.assign({"reports.retest_plan":()=>JSON.parse(JSON.stringify(PLAN)),"reports.retest_start":(finding)=>({run_key:"rt"+finding,kind:"command",finding_id:finding}),"reports.retest_chain_request":()=>({chain_id:7,chain_name:"Share sweep"}),"reports.retest_chain_started":(finding,runId)=>({run_key:runId,kind:"chain",finding_id:finding}),"reports.retest_status":()=>({finished:true,waiting_approval:false}),"reports.retest_collect":(key)=>({run_key:key,proposal:"not_fixed",proposal_label:"Still open",why:"same",summary:"No changes",added:[],removed:[]}),"reports.retest_confirm":(finding,result)=>({id:finding,retest_status:result})},overrides&&overrides.answers)
const tools=Object.assign({
bridge:(name,parameters)=>{calls.push([name].concat(parameters||[]));try{return Promise.resolve(answers[name].apply(null,parameters||[]))}catch(error){return Promise.reject(error)}},
confirm:()=>Promise.resolve(true),
guard:(pathName,call)=>call(),
runChain:()=>Promise.resolve({started:true,flow:true,run_id:"run-9"}),
schedule:(call)=>{scheduled.push(call)},
toast:()=>{}
},overrides&&overrides.tools)
const root=fakeRoot()
const mounted=runner.mount({appendChild:()=>{}},{report:{id:5},root:root,tools:tools,onConfirmed:(finding)=>confirmed.push(finding)})
return {mounted,calls,scheduled,confirmed,root,names:()=>calls.map((call)=>call[0])}
}
const flush=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function main(){
check("mount without host or report",runner.mount(null,{})===null&&runner.mount({},{})===null)
let h=harness()
check("mounting calls nothing",h.calls.length===0&&h.root.innerHTML.includes("Run retest")&&h.root.className==="rrr-root")
await h.mounted.act("open")
check("open loads the plan and runs nothing",h.names().join()==="reports.retest_plan"&&h.root.innerHTML.includes("rrr-list"))
h=harness({tools:{confirm:()=>Promise.resolve(false)}})
await h.mounted.act("open")
const declined=await h.mounted.act("run-picked")
check("declining the list starts nothing",declined===false&&h.names().join()==="reports.retest_plan")
h=harness()
await h.mounted.act("open")
await h.mounted.act("run-picked")
check("confirmed runs start with the confirmation flag",h.calls.some((call)=>call[0]==="reports.retest_start"&&call[1]===11&&call[2]===true)&&h.calls.some((call)=>call[0]==="reports.retest_chain_request"&&call[2]===true)&&h.calls.some((call)=>call[0]==="reports.retest_chain_started"&&call[2]==="run-9"))
check("the manual finding is never started",!h.calls.some((call)=>/retest_start|chain_request/.test(call[0])&&call[1]===13))
check("each run is polled",h.scheduled.length===2&&h.root.innerHTML.includes("Running"))
for(const call of h.scheduled.splice(0))call()
await flush();await flush()
check("a finished run is collected and proposed, not confirmed",h.names().includes("reports.retest_collect")&&!h.names().includes("reports.retest_confirm")&&h.root.innerHTML.includes("Proposed: Still open"))
await h.mounted.act("confirm","11","fixed")
check("the operator confirms the status",h.calls.some((call)=>call[0]==="reports.retest_confirm"&&call[1]===11&&call[2]==="fixed"&&call[3]==="rt11")&&h.confirmed.length===1&&h.root.innerHTML.includes("Confirmed: Fixed"))
h=harness({tools:{guard:()=>Promise.resolve(null),runChain:()=>Promise.resolve({started:false,reason:"cancelled"})}})
await h.mounted.act("open")
await h.mounted.act("run-picked")
check("a declined scope dialog or chain dialog leaves the row not started",h.scheduled.length===0&&(h.root.innerHTML.match(/Not started/g)||[]).length===2&&!h.names().includes("reports.retest_chain_started"))
h=harness({answers:{"reports.retest_start":()=>{throw new Error("Blocked by the scope")}}})
await h.mounted.act("open")
await h.mounted.act("run-one","11")
check("a refused start shows the error on the row",h.root.innerHTML.includes("Blocked by the scope")&&h.scheduled.length===0)
h=harness({answers:{"reports.retest_status":()=>({finished:false,waiting_approval:true})}})
await h.mounted.act("open")
await h.mounted.act("run-one","12")
h.scheduled.shift()()
await flush()
check("a chain waiting for approval says so and keeps polling",h.root.innerHTML.includes("Waiting for your approval")&&h.scheduled.length===1&&!h.names().includes("reports.retest_collect"))
h=harness({tools:{runChain:()=>Promise.resolve({started:true})}})
await h.mounted.act("open")
await h.mounted.act("run-one","12")
check("a step list chain is not tracked",h.root.innerHTML.includes("Record the result by hand")&&h.scheduled.length===0)
check("reporting page mounts the runner in the Retest results section",page.includes('if(window.ReportRetestRunner&&rpgHas("reports.retest_plan"))ReportRetestRunner.mount(host,'))
check("main.html loads the module before reporting.js",html.indexOf("reporting_retest_runner.js")>0&&html.indexOf("reporting_retest_runner.js")<html.indexOf("../js/pages/reporting.js\""))
check("main.html keeps glass.css last",html.indexOf("reporting_retest_runner.css")>0&&(html.match(/<link rel="stylesheet" href="[^"]+">/g)||[]).pop().includes("/glass.css"))
check("no remote assets",!/https?:|@import/.test(css)&&!/https?:/.test(source))
check("one rule per line, no blank lines",css.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\n\s*\n/.test(source+css))
const classes=Array.from(new Set((source.match(/rrr-[a-z_-]+/g)||[]))).filter((name)=>!/-$/.test(name))
check("every class the module uses is styled",classes.every((name)=>css.includes("."+name)),classes.filter((name)=>!css.includes("."+name)).join(" "))
console.log("reporting_retest_runner: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main()
