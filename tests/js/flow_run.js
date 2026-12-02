const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" != "+JSON.stringify(want))
class FakeEl{
constructor(tag){
this.tagName=String(tag||"div").toUpperCase();this.children=[];this._html="";this._q={};this.dataset={};this.style={};this.listeners={};this.parentNode=null
this.textContent="";this.value="";this.scrollTop=0;this.scrollHeight=0;this.clientHeight=0;this.disabled=false;this.checked=false;this.className=""
const set=new Set()
this.classList={add:(name)=>set.add(name),remove:(name)=>set.delete(name),contains:(name)=>set.has(name),toggle:(name,on)=>{const want=on===undefined?!set.has(name):!!on;if(want)set.add(name);else set.delete(name);return want}}
}
get innerHTML(){return this._html}
set innerHTML(value){this._html=String(value);this._q={}}
insertAdjacentHTML(position,html){this._html+=String(html)}
appendChild(child){child.parentNode=this;this.children.push(child);return child}
removeChild(child){this.children=this.children.filter((item)=>item!==child);child.parentNode=null;return child}
addEventListener(type,listener){(this.listeners[type]=this.listeners[type]||[]).push(listener)}
removeEventListener(type,listener){this.listeners[type]=(this.listeners[type]||[]).filter((item)=>item!==listener)}
dispatch(type,event){(this.listeners[type]||[]).slice().forEach((listener)=>listener(event))}
querySelector(selector){return this._q[selector]||(this._q[selector]=new FakeEl("div"))}
querySelectorAll(){return []}
contains(){return true}
closest(){return null}
focus(){}
getBoundingClientRect(){return {width:340,height:400,left:0,top:0}}
}
const document={body:new FakeEl("body"),activeElement:null,createElement:(tag)=>new FakeEl(tag),addEventListener(){},removeEventListener(){}}
const pickerCalls=[]
let pickerAnswer=null
const box={module:{exports:{}},console,document,Promise,Date,JSON,Math,setTimeout:(listener,ms)=>{if(!ms)listener();return 1},clearTimeout(){},
LoyaValuePicker:{resolveForRun:(texts,options)=>{pickerCalls.push([texts,options]);return Promise.resolve(typeof pickerAnswer==="function"?pickerAnswer():pickerAnswer)}}}
box.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(box)
const MODEL=path.join(ROOT,"UI","js","components","flow-model.js")
;[fs.existsSync(MODEL)?read("UI","js","components","flow-model.js"):"",read("UI","js","components","flow-rules.js"),read("UI","js","components","flow-fields.js"),read("UI","js","components","flow-run.js")].forEach((source)=>{box.module.exports={};vm.runInContext(source,box)})
const P=box.module.exports
const RUN=read("UI","js","components","flow-run.js")
const PLAN={target:{name:"lab-01",values:{ipv4:"10.0.0.5"},target_id:"t1"},commands:[{node:"n2",title:"Ping",text:"ping {IPv4}",resolved:"ping 10.0.0.5",missing:[]},{node:"n3",title:"Dig",text:"dig {Domain}",resolved:"dig {Domain}",missing:[]}],scripts:[],approvals:0,errors:[],warnings:[],missing:[],choose:["Domain"],blocked:"Choose a value for {Domain} first: use Run with values.",fingerprint:"f1"}
const READY=Object.assign({},PLAN,{commands:[PLAN.commands[0],Object.assign({},PLAN.commands[1],{resolved:"dig b.example"})],choose:[],blocked:""})
const PLAIN=Object.assign({},READY,{commands:[PLAN.commands[0]]})
eq("texts: the command lines of the plan",P.flowRunCommandTexts(PLAN),["ping {IPv4}","dig {Domain}"])
eq("wants values: a choice, a missing value or Run with values, never on a broken diagram",[P.flowRunWantsValues(PLAN,false),P.flowRunWantsValues(Object.assign({},PLAIN,{missing:["URL"]}),false),P.flowRunWantsValues(PLAIN,false),P.flowRunWantsValues(PLAIN,true),P.flowRunWantsValues(Object.assign({},PLAN,{errors:[{message:"x"}]}),true),P.flowRunWantsValues(Object.assign({},PLAIN,{commands:[]}),true)],[true,true,false,true,false,false])
eq("chosen: the picker result as flow selections, always joined",P.flowRunChosen({targetId:"t2",selections:{Employee:{ids:["e_1","e_2"],values:["Ann","Bo"],mode:"each"}}}),{selections:{Employee:{ids:["e_1","e_2"],values:["Ann","Bo"],mode:"join"}},target_id:"t2"})
eq("chosen: nothing chosen sends nothing",[P.flowRunChosen({targetId:"",selections:{}}),P.flowRunChosen({targetId:"t3",selections:{}})],[{},{selections:null,target_id:"t3"}])
eq("texts: node and sub-chain texts from the plan come first when present",P.flowRunCommandTexts(Object.assign({},PLAN,{value_texts:["ping {IPv4}","https://{URL}/x",""]})),["ping {IPv4}","https://{URL}/x"])
const needs=P.flowRunPlanModel(Object.assign({},PLAIN,{missing:["URL"],inputs:[{node:"s",title:"Call <child>",kind:"subchain",missing:["URL"]},{node:"h",title:"Fetch",kind:"node",missing:[]}]}),{})
eq("plan: inputs that still need values are kept",needs.inputs,[{node:"s",title:"Call <child>",kind:"subchain",missing:["URL"]}])
check("confirm: inputs are listed and escaped",/Sub-chain node 'Call &lt;child&gt;' needs \{URL\}/.test(P.flowRunConfirmHtml(needs,{})))
check("load: the picker is optional",/typeof LoyaValuePicker!=="undefined"&&LoyaValuePicker&&typeof LoyaValuePicker\.resolveForRun==="function"/.test(RUN))
const calls=[],handlers={}
const bridge=(name,args)=>{calls.push([name,JSON.parse(JSON.stringify(args))]);return handlers[name]?Promise.resolve(handlers[name](args)):Promise.reject(new Error("bridge method missing: "+name))}
const toasts=[]
const run=P.flowRunCreate(new FakeEl("section"),null,{bridge,toast:(text,kind)=>toasts.push([text,kind])})
const settle=async()=>{for(let count=0;count<12;count++)await new Promise((resolve)=>setImmediate(resolve))}
const dialog=()=>document.body.children[document.body.children.length-1]
const choose=(what)=>{const host=dialog();const button=host.querySelector('[data-fr-choice="'+what+'"]');button.dataset.frChoice=what;host.dispatch("click",{target:{closest:(selector)=>selector==="[data-fr-choice]"?button:null}})}
;(async()=>{
let plans=[PLAN,READY]
handlers["flows.plan"]=()=>JSON.parse(JSON.stringify(plans.shift()))
handlers["flows.run"]=()=>({run_id:"r9"})
handlers["flows.run_status"]=()=>({run_id:"r9",state:"done",nodes:{},events:[],seq:0})
pickerAnswer={targetId:"t1",targetName:"lab-01",map:{domain:"b.example"},selections:{IPv4:{ids:["c_a"],values:["10.0.0.5"],mode:"join"},Domain:{ids:["d_2"],values:["b.example"],mode:"join"}}}
let started=run.confirmAndRun(5,{name:"Recon"});await settle()
eq("choose: the picker opens in flow mode with the command lines",[pickerCalls.length,pickerCalls[0][0],pickerCalls[0][1].mode,pickerCalls[0][1].title,pickerCalls[0][1].force],[1,["ping {IPv4}","dig {Domain}"],"flow","Recon",false])
eq("choose: the plan is made again with the chosen values",calls.filter((call)=>call[0]==="flows.plan").map((call)=>call[1]),[[5,null,null],[5,null,null,{IPv4:{ids:["c_a"],values:["10.0.0.5"],mode:"join"},Domain:{ids:["d_2"],values:["b.example"],mode:"join"}},"t1"]])
choose("run");await settle()
const sent=calls.filter((call)=>call[0]==="flows.run")[0][1]
eq("choose: the run carries the selections and the profile",[await started,sent[1].selections.Domain.values,sent[1].target_id,sent[1].confirmed,sent[1].fingerprint],["r9",["b.example"],"t1",true,"f1"])
calls.length=0;pickerCalls.length=0
plans=[PLAN];pickerAnswer=null
eq("choose: cancelling the card runs nothing and plans once",[await run.confirmAndRun(5,{name:"Recon"}),calls.map((call)=>call[0]),pickerCalls.length],[null,["flows.plan"],1])
calls.length=0;pickerCalls.length=0
plans=[PLAIN]
started=run.confirmAndRun(5,{name:"Recon"});await settle()
eq("plain: one value per element skips the picker and plans as before",[pickerCalls.length,calls.filter((call)=>call[0]==="flows.plan").map((call)=>call[1])],[0,[[5,null,null]]])
choose("run");await settle()
eq("plain: the run options are unchanged",calls.filter((call)=>call[0]==="flows.run")[0][1],[5,{mode:"run",from_node:null,source:"manual",confirmed:true,review_ack:false,fingerprint:"f1"}])
await started
calls.length=0;pickerCalls.length=0
plans=[PLAIN,PLAIN]
pickerAnswer={targetId:"t2",targetName:"Beta",map:{},selections:{IPv4:{ids:[],values:["10.9.9.9"],mode:"join"}}}
started=run.confirmAndRun(5,{name:"Recon",chooseValues:true});await settle()
eq("run with values: the card is forced",[pickerCalls.length,pickerCalls[0][1].force],[1,true])
choose("dry");await settle()
const dry=calls.filter((call)=>call[0]==="flows.run")[0][1]
eq("run with values: a dry run from the dialog keeps the chosen values",[dry[1].mode,dry[1].selections,dry[1].target_id],["dry",{IPv4:{ids:[],values:["10.9.9.9"],mode:"join"}},"t2"])
await started
console.log("")
console.log("flow_run: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
