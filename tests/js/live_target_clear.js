const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function functionSource(file,name){
const lines=fs.readFileSync(path.join(ROOT,...file),"utf8").split(/\r?\n/)
const start=lines.findIndex((line)=>line.startsWith("function "+name+"("))
if(start<0)throw new Error(name+" not found")
const end=lines.findIndex((line,index)=>index>start&&line==="}")
return lines.slice(start,end+1).join("\n")
}
const wait=()=>new Promise((resolve)=>setImmediate(()=>setImmediate(resolve)))
async function main(){
const calls=[],toasts=[],events=[]
const listContext=vm.createContext({Promise,Array,String,calls,
bridgeCall:(name,args)=>{calls.push([name,args]);return Promise.resolve([{id:"t1",status:name==="profiles.set_live"?"live":"not_used"}])},
archIncluded:()=>false,profilesRefresh:()=>Promise.resolve(),profilesRender(){},tgtState:{profiles:[]},tgtErr:(error,fallback)=>fallback,
showToast:(message,type)=>toasts.push([message,type||""]),
CustomEvent:class{constructor(name,init){this.type=name;this.detail=init&&init.detail}},
document:{dispatchEvent:(event)=>events.push([event.type,event.detail.id])}})
vm.runInContext(functionSource(["UI","js","pages","profiles_list.js"],"profilesToggleLive"),listContext)
await listContext.profilesToggleLive({id:"t1",name:"web01",status:"not_used"})
check("profiles list: a profile that is not live is set live",JSON.stringify(calls)===JSON.stringify([["profiles.set_live",["t1"]]]),JSON.stringify(calls))
check("profiles list: the switch event carries the id",JSON.stringify(events)===JSON.stringify([["loya:live-target-changed","t1"]]))
calls.length=0;events.length=0;toasts.length=0
await listContext.profilesToggleLive({id:"t1",name:"web01",status:"live"})
check("profiles list: the live profile is cleared by its own call",JSON.stringify(calls)===JSON.stringify([["profiles.clear_live",[]]]),JSON.stringify(calls))
check("profiles list: the clear event carries no id and the toast says so",JSON.stringify(events)===JSON.stringify([["loya:live-target-changed",""]])&&toasts[0][0]==="No profile is live now")
check("profiles list: the list of the answer is shown",listContext.tgtState.profiles[0].status==="not_used")
const miniCalls=[]
const miniState={locked:false,targets:[]}
const miniContext=vm.createContext({Promise,miniState,
bridgeCall:(name,args)=>{miniCalls.push([name,args]);return Promise.resolve([{id:"t1",status:name==="set_live_target"?"live":"not_used"}])},
miniRenderTargets(){},miniRefreshLiveTarget(){},showToast(){}})
vm.runInContext(functionSource(["UI","js","windows","mini.js"],"miniSetLiveTarget"),miniContext)
miniContext.miniSetLiveTarget("t1",false)
await wait()
check("mini: a target that is not live is set live",JSON.stringify(miniCalls)===JSON.stringify([["set_live_target",["t1"]]])&&miniState.targets[0].status==="live",JSON.stringify(miniCalls))
miniCalls.length=0
miniContext.miniSetLiveTarget("t1",true)
await wait()
check("mini: the live target is cleared by its own call",JSON.stringify(miniCalls)===JSON.stringify([["clear_live_target",[]]])&&miniState.targets[0].status==="not_used",JSON.stringify(miniCalls))
miniCalls.length=0;miniState.locked=true
miniContext.miniSetLiveTarget("t1",true)
await wait()
check("mini: nothing is called while locked",miniCalls.length===0)
const miniSource=fs.readFileSync(path.join(ROOT,"UI","js","windows","mini.js"),"utf8")
check("mini: both the click and the key pass the live state",(miniSource.match(/miniSetLiveTarget\(t\.id,isLive\)/g)||[]).length===2)
}
main().then(()=>{
console.log("live_target_clear: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
