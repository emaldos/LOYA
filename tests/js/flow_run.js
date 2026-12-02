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
const SUB={node:"s1",title:"Call child",playbook_id:9,name:"Child",needs_review:false,error:""}
const withSub=Object.assign({},PLAIN,{subchains:[SUB,{node:"s2",title:"Broken",playbook_id:null,name:"",needs_review:false,error:"No chain is picked."}],actions:[{node:"h1",title:"Fetch",type:"http",summary:"GET https://api.example/x?key=tok-123"},{node:"w1",title:"Write",type:"file_write",summary:"Write a file"}]})
const subModel=P.flowRunPlanModel(withSub,{subchainCommands:{s1:3}})
eq("plan: sub-chain commands are counted in the summary",subModel.summary,"4 commands (3 in sub-chains), 1 HTTP request")
eq("plan: HTTP nodes are listed with their URL",subModel.http,[{node:"h1",title:"Fetch",summary:"GET https://api.example/x?key=tok-123"}])
const subHtml=P.flowRunConfirmHtml(subModel,{})
check("confirm: the sub-chain is shown with its command count",subHtml.includes("Runs the chain 'Child', 3 commands")&&subHtml.includes("No chain is picked."),subHtml)
check("confirm: the HTTP request URL is listed",subHtml.includes("GET https://api.example/x?key=tok-123"),subHtml)
eq("plan: an uncounted sub-chain is said so",P.flowRunPlanModel(withSub,{}).summary,"1 command, plus sub-chain commands not counted, 1 HTTP request")
const secretPlan=Object.assign({},PLAIN,{target:{name:"lab",values:{password:"Pw-77",ipv4:"10.0.0.5"},target_id:"t1"},commands:[{node:"n5",title:"Login",text:"login {Password}",resolved:"login Pw-77",shown:"login "+box.LoyaElements.MASK,missing:[]}],actions:[{node:"h2",title:"Post",type:"http",summary:"POST https://x.test/?p=Pw-77"}]})
const secretHtml=P.flowRunConfirmHtml(P.flowRunPlanModel(secretPlan,{}),{})
check("confirm: without the picker secret values stay dots in commands and URLs",!secretHtml.includes("Pw-77")&&secretHtml.includes("POST https://x.test/?p="+box.LoyaElements.MASK),secretHtml)
box.LoyaValuePicker.secretHtml=(text,secrets)=>"[reveal "+secrets.join("|")+"]"
const revealHtml=P.flowRunConfirmHtml(P.flowRunPlanModel(secretPlan,{secrets:["extra-1"]}),{})
check("confirm: with the picker each secret gets the reveal renderer",(revealHtml.match(/\[reveal Pw-77\]/g)||[]).length===2&&!revealHtml.includes("login Pw-77"),revealHtml)
eq("plan: picker secrets join the secret named values",P.flowRunPlanSecrets(secretPlan,["extra-1"]).sort(),["Pw-77","extra-1"])
eq("confirm: a server mask that the client cannot match stays as the server sent it",P.flowRunSecretHtml("login Pw-77 other","login "+box.LoyaElements.MASK+" "+box.LoyaElements.MASK,["Pw-77"]),"login "+box.LoyaElements.MASK+" "+box.LoyaElements.MASK)
delete box.LoyaValuePicker.secretHtml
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
calls.length=0;pickerCalls.length=0
const childPlans={9:{commands:[{node:"c1"},{node:"c2"}],subchains:[{node:"g1",title:"Grandchild",playbook_id:11,name:"Grand",error:""}]},11:{commands:[{node:"d1"}],subchains:[]}}
handlers["flows.plan"]=(args)=>args[0]===5?JSON.parse(JSON.stringify(Object.assign({},PLAIN,{subchains:[SUB]}))):JSON.parse(JSON.stringify(childPlans[args[0]]))
started=run.confirmAndRun(5,{name:"Recon"});await settle()
check("sub-chains: the confirm counts the commands of nested sub-chains",dialog().innerHTML.includes("4 commands (3 in sub-chains)")&&dialog().innerHTML.includes("Runs the chain 'Child', 3 commands"),dialog().innerHTML)
eq("sub-chains: each child plan is loaded once",calls.filter((call)=>call[0]==="flows.plan").map((call)=>call[1][0]),[5,9,11])
choose("cancel");await settle()
await started
eq("sub-chains: a loop of chains is not followed twice",await P.flowRunSubchainCommands({subchains:[{node:"a",playbook_id:1}]},(id)=>({commands:[{}],subchains:[{node:"b",playbook_id:1}]})),{a:null})
console.log("")
console.log("flow_run: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
