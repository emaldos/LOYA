const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
global.document={createElement:()=>({})}
const confirms=[]
let confirmAnswer=true
global.appConfirm=(text,options)=>{confirms.push([text,options]);return Promise.resolve(confirmAnswer)}
const {LoyaFlowTriggers:T}=require(path.join(ROOT,"UI","js","components","flow-triggers.js"))
const row=(extra)=>Object.assign({id:5,name:"Nightly",kind:"diagram",chain_id:7,enabled:true,state:"ok",spec:{type:"daily",time:"02:00",entry_node:"n4"},spec_text:"Daily at 02:00"},extra||{})
const chain={id:7,name:"Recon",saved:true,dirty:false,savedTypes:{n4:"schedule",n8:"schedule"}}
const trigger={id:"n4",type:"schedule",title:"Nightly"}
function setup(listAnswer){
const calls=[],toasts=[]
let release=null
const gate=new Promise((resolve)=>{release=resolve})
const bridge=(name,args)=>{
calls.push([name,args])
if(name==="schedules.list")return gate.then(()=>listAnswer instanceof Error?Promise.reject(listAnswer):listAnswer)
if(name==="schedules.settings")return Promise.resolve({enabled:true})
if(name==="schedules.delete")return Promise.resolve(true)
return Promise.reject(new Error("no "+name))
}
return {calls,toasts,release,triggers:T.create({chain:()=>chain,bridge,toast:(text,kind)=>toasts.push([text,kind]),onUpdate:()=>{}})}
}
async function main(){
let world=setup([row()])
confirms.length=0;confirmAnswer=false
world.triggers.loadSchedules(false)
let asked=world.triggers.confirmDelete([trigger])
eq("while the list loads the delete waits, it is not waved through",[asked===null,typeof (asked&&asked.then),confirms.length],[false,"function",0])
world.release()
eq("after the load the usual warning is asked and Keep it keeps the trigger",[await asked,confirms.length,/1 schedule starts here; it will stop working/.test(confirms[0][0]),world.calls.filter((call)=>call[0]==="schedules.list").length],[false,1,true,1])
world=setup([row()])
confirms.length=0;confirmAnswer=true
asked=world.triggers.confirmDelete([trigger])
world.release()
eq("a list that was never asked for is loaded first",[await asked,confirms.length,world.calls.filter((call)=>call[0]==="schedules.list").length],[true,1,1])
world=setup([row()])
confirms.length=0;confirmAnswer="extra"
asked=world.triggers.confirmDelete([trigger])
world.release()
eq("the trigger and its schedules can still be deleted together",[await asked,world.calls.filter((call)=>call[0]==="schedules.delete").map((call)=>call[1])],[true,[[5]]])
world=setup([row({spec:{type:"daily",entry_node:"n8"}})])
confirms.length=0;confirmAnswer=false
asked=world.triggers.confirmDelete([trigger])
world.release()
eq("a trigger without schedules is deleted with no question once the list is known",[await asked,confirms.length],[true,0])
world=setup(new Error("database is locked"))
confirms.length=0;confirmAnswer=false
asked=world.triggers.confirmDelete([trigger])
world.release()
eq("a list that could not be loaded warns that the schedules are unknown",[await asked,confirms.length,/could not be loaded \(database is locked\), so it is not known whether a schedule starts here/.test(confirms[0][0]),/"Nightly"/.test(confirms[0][0]),confirms[0][1].danger,confirms[0][1].okLabel,"extraLabel" in confirms[0][1]],[false,1,true,true,true,"Delete the trigger anyway",false])
world=setup(new Error("database is locked"))
confirms.length=0;confirmAnswer=true
asked=world.triggers.confirmDelete([trigger,{id:"n8",type:"schedule"}])
world.release()
eq("the unknown warning can be accepted and names the count",[await asked,/Delete 2 Schedule triggers\?/.test(confirms[0][0]),world.calls.some((call)=>call[0]==="schedules.delete")],[true,true,false])
world=setup([row()])
confirms.length=0
eq("other nodes and unsaved triggers ask nothing and load nothing",[world.triggers.confirmDelete([{id:"n2",type:"command"}]),world.triggers.confirmDelete([{id:"n9",type:"schedule"}]),world.calls.length,confirms.length],[null,null,0,0])
world=setup([row()])
confirms.length=0;confirmAnswer=true
asked=world.triggers.confirmDelete([trigger])
world.triggers.destroy()
world.release()
eq("a panel destroyed while it waits deletes nothing",[await asked,confirms.length],[false,0])
console.log("flow_triggers_delete_loading: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
