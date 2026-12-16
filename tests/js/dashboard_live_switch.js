const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
async function settle(){for(let index=0;index<12;index++)await tick()}
function build(){
const calls=[],waiting=[],events=[],listeners={}
const page={classList:{contains:()=>true}}
const document={hidden:false,activeElement:null,getElementById:()=>null,querySelector:(selector)=>selector.indexOf('data-page="dashboard"')!==-1?page:null,querySelectorAll:()=>[],addEventListener:(type,handler)=>{(listeners[type]=listeners[type]||[]).push(handler)},removeEventListener:()=>{},dispatchEvent:(event)=>{events.push(event);(listeners[event.type]||[]).forEach((handler)=>handler(event));return true}}
function bridgeCall(name,args){
calls.push({name,args:args||[]})
if(name==="dashboard.stats"||name==="targets.set_live_target"||name==="targets.clear_live_target"||name==="search.live_target")return new Promise((resolve,reject)=>waiting.push({name,args:args||[],resolve,reject}))
return Promise.resolve(name==="dashboard.layouts"?{active:"",layouts:[]}:null)
}
const banners=[]
const ctx={console,document,window:{},bridgeCall,setInterval:()=>1,clearInterval:()=>{},setTimeout,CustomEvent:class{constructor(type,init){this.type=type;this.detail=init&&init.detail}},CSS:{escape:(text)=>text},showToast:()=>{},showStatusIsland:()=>{},closeModal:()=>{},archPlural:()=>"",archEscape:(text)=>text,DashLayouts:{banner:(list)=>banners.push(list),load:()=>Promise.resolve()},DashDetail:{close:()=>{},refresh:()=>{},isOpen:()=>false},DashLooks:{afterRender:()=>{},wire:()=>{}},DashMore:{tick:()=>{},act:()=>{},has:(widget)=>widget==="loot_counts"},Promise,Object,Array,Set,String,Math}
vm.createContext(ctx)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8"),ctx,{filename:"dashboard.js"})
const state=()=>vm.runInContext("dashState",ctx)
const take=(name)=>{const index=waiting.findIndex((item)=>item.name===name);return index===-1?null:waiting.splice(index,1)[0]}
return {ctx,calls,waiting,events,banners,state,take,run:(code)=>vm.runInContext(code,ctx)}
}
const stats=(id,name)=>({live_target:{profile:"Default",targets:[{id:"t1",name:"old",live:id==="t1"},{id:"t2",name:"new",live:id==="t2"}],target:id?{id,name,values:[]}:null},errors:[],new_cards:[],new_layouts:[]})
async function staleResponse(){
const app=build()
app.state().cards=[{id:"a",widget:"live_target",size:"1x1"},{id:"b",widget:"loot_counts",size:"1x1"},{id:"c",widget:"loot_counts",size:"1x1"}]
app.run("dashRefresh()")
await settle()
const first=app.take("dashboard.stats")
check("the stats call is unchanged",JSON.stringify(first.args)===JSON.stringify([]),JSON.stringify(first.args))
check("card stats asks only for the new cards on the dashboard, once each",JSON.stringify(app.calls.filter((call)=>call.name==="dashboard.card_stats").map((call)=>call.args))===JSON.stringify([[["loot_counts"]]]),JSON.stringify(app.calls))
app.run('document.dispatchEvent(new CustomEvent("loya:live-target-changed",{detail:{id:"t2"}}))')
check("the switch event shows the new target at once",app.state().liveSwitch&&app.state().liveSwitch.id==="t2")
first.resolve(stats("t1","old"))
await settle()
check("a response that started before the switch is ignored",app.state().stats===null,JSON.stringify(app.state().stats))
check("the card stays in its switching state meanwhile",app.state().liveSwitch&&app.state().liveSwitch.id==="t2")
const second=app.take("dashboard.stats")
check("a fresh request follows the ignored one",!!second)
second.resolve(stats("t2","new"))
await settle()
check("the fresh response is shown",app.state().stats.live_target.target.id==="t2")
check("the switching state ends with fresh data",app.state().liveSwitch===null)
check("no request is left hanging",!app.take("dashboard.stats")&&app.state().pending===null)
}
async function ownSwitch(){
const app=build()
app.state().cards=[{id:"a",widget:"live_target",size:"1x1"}]
app.state().stats=stats("t1","old")
app.run('dashSwitchLive("t2")')
check("own switch: the card changes before the bridge answers",app.state().liveSwitch.id==="t2"&&app.state().liveSwitch.name==="new")
check("own switch: set live is called",app.calls.some((call)=>call.name==="targets.set_live_target"&&call.args[0]==="t2"))
const early=app.take("search.live_target")
early.resolve({target_id:"t2",name:"new",map:{IPv4:"10.0.0.9",Empty:"",Password:"x"}})
await settle()
check("own switch: values from search.live_target fill the card meanwhile",JSON.stringify(app.state().liveSwitch.values.map((value)=>value.key))===JSON.stringify(["IPv4","Password"]))
const before=app.state().liveSeq
app.take("targets.set_live_target").resolve(true)
await settle()
check("own switch: the event is raised once for other listeners",app.events.filter((event)=>event.type==="loya:live-target-changed").length===1&&app.events[0].detail.id==="t2")
check("own switch: requests in flight during the call are made stale",app.state().liveSeq===before+1)
check("own switch: its own event does not restart the switch",app.state().liveSwitch&&app.state().liveSwitch.values.length===2)
app.take("dashboard.stats").resolve(stats("t2","new"))
await settle()
check("own switch: fresh stats end the switching state",app.state().liveSwitch===null&&app.state().stats.live_target.target.id==="t2")
}
async function clearAndFail(){
const app=build()
app.state().cards=[{id:"a",widget:"live_target",size:"1x1"}]
app.state().stats=stats("t1","old")
app.run('dashSwitchLive("")')
check("clear: uses the clear call",app.calls.some((call)=>call.name==="targets.clear_live_target")&&!app.calls.some((call)=>call.name==="targets.set_live_target"))
check("clear: the card shows the cleared state at once",app.state().liveSwitch.id===""&&!app.calls.some((call)=>call.name==="search.live_target"))
app.take("targets.clear_live_target").reject(new Error("no"))
await settle()
check("a failed switch drops the switching state",app.state().liveSwitch===null)
const retry=app.take("dashboard.stats")
check("a failed switch reloads the real state",!!retry)
retry.resolve(stats("t1","old"))
await settle()
check("after the reload the old target is shown again",app.state().stats.live_target.target.id==="t1"&&app.state().liveSwitch===null)
}
async function otherSources(){
const app=build()
app.state().cards=[{id:"a",widget:"live_target",size:"1x1"}]
app.state().stats=stats("t1","old")
app.run('document.dispatchEvent(new CustomEvent("loya:live-target-changed"))')
check("an event without an id still refreshes",app.state().liveSwitch===null&&!!app.take("dashboard.stats"))
const late=build()
late.state().cards=[{id:"a",widget:"live_target",size:"1x1"}]
late.state().stats=stats("t1","old")
late.run('document.dispatchEvent(new CustomEvent("loya:live-target-changed",{detail:{id:"t2"}}))')
const pending=late.take("dashboard.stats")
pending.reject(new Error("down"))
await settle()
check("a failed refresh does not leave the card switching forever",late.state().liveSwitch===null)
check("the layout is saved with card looks",(()=>{late.state().cards=[{id:"a",widget:"live_target",size:"1x1",look:{accent:"teal"}},{id:"b",widget:"notes_count",size:"1x1",look:{}}];late.run("persistDashLayout()");const call=late.calls.filter((item)=>item.name==="dashboard.save_layout").pop();return JSON.stringify(call.args[0])===JSON.stringify([{id:"a",widget:"live_target",size:"1x1",look:{accent:"teal"}},{id:"b",widget:"notes_count",size:"1x1"}])})())
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8")
check("clearing still uses targets.clear_live_target",source.indexOf('else if(live)call=bridgeCall("targets.clear_live_target",[])')!==-1)
check("the dashboard listens for the live target event",source.indexOf('document.addEventListener("loya:live-target-changed",dashOnLiveChanged)')!==-1)
}
staleResponse().then(ownSwitch).then(clearAndFail).then(otherSources).catch((error)=>check("the checks finished",false,error&&error.stack)).then(()=>{
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
