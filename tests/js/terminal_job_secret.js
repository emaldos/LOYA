const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const DASHBOARD=fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function loadTerminal(){
const events=[]
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:()=>Promise.resolve(null),
showToast:(message,type)=>events.push({kind:"toast",message,type}),showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
context.termStageCommand=(text)=>{events.push({kind:"stage",text});return Promise.resolve(null)}
context.termDispatchRun=(text,meta)=>{events.push({kind:"run",text,meta});return Promise.resolve(null)}
return {context,events}
}
async function main(){
const masked=loadTerminal()
await masked.context.termRerunJob({command:"sshpass -p [redacted] ssh test@10.0.0.11",needs_secret:true},{})
check("a masked job is never run",!masked.events.some((event)=>event.kind==="run"),JSON.stringify(masked.events))
check("a masked job is staged for editing",masked.events.some((event)=>event.kind==="stage"&&event.text==="sshpass -p [redacted] ssh test@10.0.0.11"),JSON.stringify(masked.events))
check("the operator is told to type the secret again",masked.events.some((event)=>event.kind==="toast"&&/type it again/i.test(event.message)),JSON.stringify(masked.events))
const legacy=loadTerminal()
await legacy.context.termRerunJob({command:"mysql -u root --password=[redacted] -e 'select 1'"},{destination:"new"})
check("a masked command without the flag is still caught",!legacy.events.some((event)=>event.kind==="run")&&legacy.events.some((event)=>event.kind==="stage"),JSON.stringify(legacy.events))
const plain=loadTerminal()
await plain.context.termRerunJob({command:"nmap -sV 10.0.0.11",needs_secret:false},{destination:"new"})
const run=plain.events.find((event)=>event.kind==="run")
check("a job without a secret reruns as before",!!run&&run.text==="nmap -sV 10.0.0.11"&&run.meta.destination==="new"&&run.meta.source==="terminal",JSON.stringify(plain.events))
check("the job menu reruns through termRerunJob",/label:"Re-run",icon:"play",fn:\(\)=>termRerunJob\(job/.test(SOURCE)&&/label:"Re-run in new session",icon:"add",fn:\(\)=>termRerunJob\(job/.test(SOURCE))
check("the dashboard reruns through termRerunJob",/termRerunJob\(job,\{\}\)/.test(DASHBOARD)&&!/termDispatchRun\(job\.command/.test(DASHBOARD))
check("no menu runs a stored job command directly",!/termDispatchRun\(job\.command/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  "+error.stack);process.exit(1)})
