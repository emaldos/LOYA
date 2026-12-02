const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const JS=(...parts)=>fs.readFileSync(path.join(ROOT,"UI","js",...parts),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const turn=async()=>{for(let count=0;count<20;count++)await new Promise((resolve)=>setImmediate(resolve))}
function element(){
const node={value:"",innerHTML:"",textContent:"",className:"",dataset:{},style:{},handlers:{},parts:{},classList:{add(){},remove(){},toggle(){},contains:()=>false},
addEventListener(type,handler){node.handlers[type]=handler},appendChild(){},setAttribute(){},focus(){},closest:()=>null,
querySelector(selector){if(!node.parts[selector])node.parts[selector]=element();return node.parts[selector]},querySelectorAll:()=>[]}
return node
}
const candidate=(id,value)=>({id,value,origin:"own"})
const single=(name,value)=>({name,lower:name.toLowerCase(),state:"single",candidates:[candidate(name+"1",value)],default_ids:[]})
const choose=(name,values)=>({name,lower:name.toLowerCase(),state:"choose",candidates:values.map((value,index)=>candidate(name+index,value)),default_ids:[]})
const profile=(id,name,elements)=>({profile:{target_id:id,name,live:true},profiles:[],names:[],elements,needs_card:elements.some((item)=>item.state==="choose")})
const TARGETS=[{id:"t1",name:"web",status:"live",values:{IPv4:"10.0.0.9"}},{id:"t2",name:"db",status:"live",values:{IPv4:"10.0.0.7"}}]
function world(options){
const opts=options||{}
const log={calls:[],batch:[],records:[],confirms:[],toasts:[],picks:[],pickConfigs:[],runs:[],chains:[],jobs:[],writes:[],modal:null}
const context={console,Promise,JSON,Math,Date,Set,Map,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,
window:{addEventListener(){}},navigator:{},
document:{hidden:true,readyState:"loading",getElementById:()=>element(),createElement:element,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:element()},
showToast:(message)=>log.toasts.push(message),showStatusIsland(){},openModal:(el)=>{log.modal=el},closeModal(){},
appConfirm:(title,config)=>{log.confirms.push({title,body:config.bodyHtml});return Promise.resolve(!!opts.confirm)},
bridgeCall:(name,args)=>{
log.calls.push(name)
if(name==="targets.targets")return Promise.resolve(TARGETS)
if(name==="search.live_target")return Promise.resolve({names:[]})
if(name==="profiles.run_candidates_many"){if(opts.noMany)return Promise.reject(new Error("bridge method missing: profiles.run_candidates_many"));const out={};args[1].forEach((id)=>{if(opts.data[id])out[id]=opts.data[id]});return Promise.resolve(out)}
if(name==="profiles.run_candidates")return Promise.resolve(opts.data[args[1]]||null)
if(name==="terminal.batch_start"){log.batch.push(args[1]);return Promise.resolve({concurrency:2})}
if(name==="terminal.chain_start"){log.chains.push(args);return Promise.resolve({chain_id:"c1"})}
if(name==="terminal.job_start"){log.jobs.push(args);return Promise.resolve(true)}
if(name==="terminal.write"){log.writes.push(args);return Promise.resolve(true)}
if(name==="commands.record_run"){log.records.push(args);return Promise.resolve(true)}
return Promise.resolve(null)
},
LoyaValuePicker:{resolveForRun:(texts,config)=>{log.picks.push(config.targetId);log.pickConfigs.push(config);const data=opts.data[config.targetId];if(!data||opts.cancel)return Promise.resolve(null);const selections={};data.elements.forEach((item)=>{selections[item.lower]={ids:[item.candidates[item.candidates.length-1].id]}});return Promise.resolve(context.LoyaValuePickerModel.buildResolution(data,selections,{mode:"command",allowEach:false}))}}}
vm.createContext(context)
vm.runInContext(JS("components","elements.js")+"\n"+JS("components","value-picker-model.js")+"\n"+JS("components","terminal.js")+"\n;this.LoyaValuePickerModel=LoyaValuePickerModel;this.LoyaElements=LoyaElements;this.T=termState",context)
context.termToggleJobsDrawer=()=>{}
context.termRefreshJobs=()=>{}
context.termStartJobsWatch=()=>{}
context.termFindTab=()=>null
context.realRunCommandText=context.termRunCommandText
context.termRunCommandText=(text)=>{log.runs.push(text);return Promise.resolve("s")}
context.T.snippetRunConfirm=opts.snippetRunConfirm||"risky"
return {context,log}
}
const META={noise_level:"normal",record:{id:7,src:"CommandsNotes"}}
async function fanout(test,template){
const opened=test.context.termOpenFanoutModal(template,META)
await opened
await turn()
return test.log.modal
}
async function main(){
const data={t1:profile("t1","web",[single("IPv4","10.0.0.5")]),t2:profile("t2","db",[choose("IPv4",["10.0.0.7","10.0.0.8"])])}
const many=world({data})
const modal=await fanout(many,"nmap {IPv4}")
check("candidates come from one call for all profiles",many.log.calls.filter((name)=>name==="profiles.run_candidates_many").length===1&&!many.log.calls.includes("profiles.run_candidates"),JSON.stringify(many.log.calls))
const rows=modal.parts["#termFanoutList"].innerHTML||modal.innerHTML
check("a profile with several values shows N values, choose",rows.includes("2 values, choose")&&rows.includes('data-choose="t2"'),rows)
check("a resolved profile has no choose button",!rows.includes('data-choose="t1"'),rows)
check("the resolved row shows its own value, not the projection",rows.includes("nmap 10.0.0.5"),rows)
modal.parts["#termFanoutRun"].handlers.click()
await turn()
eq("the picker opens for the profile that needs a choice, with its id",many.log.picks,["t2"])
check("the picker for a row has no Target dropdown, the row already names the target",many.log.pickConfigs.length===1&&many.log.pickConfigs[0].lockTarget===true,JSON.stringify(many.log.pickConfigs))
eq("each profile runs with its resolved value",many.log.batch,[[{label:"web",command:"nmap 10.0.0.5",stored_command:"nmap 10.0.0.5",profile:{target_id:"t1",name:"web"}},{label:"db",command:"nmap 10.0.0.8",stored_command:"nmap 10.0.0.8",profile:{target_id:"t2",name:"db"}}]])
eq("each run is recorded with its profile",many.log.records.map((args)=>[args[0],args[1],args[2],args[3].target_id,args[3].map]),[[7,"CommandsNotes","nmap 10.0.0.5","t1",{ipv4:"10.0.0.5"}],[7,"CommandsNotes","nmap 10.0.0.8","t2",{ipv4:"10.0.0.8"}]])
eq("no question when nothing is risky",many.log.confirms.length,0)
const fallback=world({data,noMany:true})
const fallbackModal=await fanout(fallback,"nmap {IPv4}")
check("without run_candidates_many each profile is loaded on its own",fallback.log.calls.filter((name)=>name==="profiles.run_candidates").length===2,JSON.stringify(fallback.log.calls))
check("the fallback rows still ask for a choice",(fallbackModal.parts["#termFanoutList"].innerHTML||fallbackModal.innerHTML).includes("2 values, choose"))
const cancelled=world({data,cancel:true})
const cancelledModal=await fanout(cancelled,"nmap {IPv4}")
cancelledModal.parts["#termFanoutRun"].handlers.click()
await turn()
check("a cancelled picker runs nothing",cancelled.log.batch.length===0&&cancelled.log.records.length===0&&cancelled.log.toasts.includes("Run cancelled"),JSON.stringify(cancelled.log))
const chooser=world({data})
const chooserModal=await fanout(chooser,"nmap {IPv4}")
const list=chooserModal.parts["#termFanoutList"]
let prevented=false
list.handlers.click({target:{closest:()=>({dataset:{choose:"t2"}})},preventDefault:()=>{prevented=true}})
await turn()
check("the choose button opens the picker for its row",prevented&&JSON.stringify(chooser.log.picks)==='["t2"]',JSON.stringify(chooser.log.picks))
check("after a choice the row shows the picked value",list.innerHTML.includes("nmap 10.0.0.8")&&!list.innerHTML.includes("values, choose"),list.innerHTML)
chooserModal.parts["#termFanoutRun"].handlers.click()
await turn()
eq("a row chosen before Run is not asked again",chooser.log.picks,["t2"])
const legacy=world({data:{}})
const legacyModal=await fanout(legacy,"nmap {IPv4}")
legacyModal.parts["#termFanoutRun"].handlers.click()
await turn()
eq("without profile data the old projection still fills",legacy.log.batch,[[{label:"web",command:"nmap 10.0.0.9",stored_command:"nmap 10.0.0.9",profile:{target_id:"t1",name:"web"}},{label:"db",command:"nmap 10.0.0.7",stored_command:"nmap 10.0.0.7",profile:{target_id:"t2",name:"db"}}]])
const hostile={t1:profile("t1","web",[single("SSID","home;reboot")]),t2:profile("t2","db",[single("SSID","office")])}
const unsafe=world({data:hostile,snippetRunConfirm:"never"})
const unsafeModal=await fanout(unsafe,"connect {SSID}")
unsafeModal.parts["#termFanoutRun"].handlers.click()
await turn()
check("an unsafe value forces the question even when confirms are off",unsafe.log.confirms.length===1&&unsafe.log.batch.length===0,JSON.stringify(unsafe.log.confirms))
check("the question names the profile, the element and the value",unsafe.log.confirms.length===1&&unsafe.log.confirms[0].body.includes("web: Value with shell characters from {SSID}: &quot;home;reboot&quot;."),unsafe.log.confirms[0]&&unsafe.log.confirms[0].body)
check("the safe profile is not flagged",unsafe.log.confirms.length===1&&!unsafe.log.confirms[0].body.includes("db: Value"),unsafe.log.confirms[0]&&unsafe.log.confirms[0].body)
const terminal=world({data:{}})
const risks=(text,meta)=>JSON.parse(JSON.stringify(terminal.context.termCommandRisks(text,meta)))
eq("a typed command without elements stays as before",risks("echo a;b",{}),[])
const resolution={map:{ssid:"a|b"},selections:{SSID:{values:["a|b"]}},secretValues:[],names:[]}
eq("a filled value with shell characters is flagged with its element",risks("connect a|b",{resolution}),["Value with shell characters from {SSID}: \"a|b\"."])
eq("a secret value is never shown",risks("login x",{resolution:{map:{password:"p$ss"},selections:{Password:{values:["p$ss"]}},secretValues:["p$ss"]}}),["Value with shell characters from {Password}: "+terminal.context.LoyaElements.MASK+"."])
eq("a value map is checked too",risks("ping -x",{values:{IPv4:"-x"}}),["Value with shell characters from {IPv4}: \"-x\"."])
eq("safe values add nothing",risks("ping 10.0.0.5",{resolution:{map:{ipv4:"10.0.0.5"},selections:{IPv4:{values:["10.0.0.5"]}}}}),[])
check("an unsafe value forces the confirm in every mode",terminal.context.termShouldConfirmRun("never",terminal.context.termCommandRisks("connect a|b",{resolution})))
check("other risks still follow the mode",!terminal.context.termShouldConfirmRun("never",["Requests elevated privileges."]))
await terminal.context.termDispatchRun("connect a|b",{confirmMode:"never",resolution})
check("a single run with an unsafe value asks first and runs nothing when declined",terminal.log.confirms.length===1&&terminal.log.runs.length===0&&terminal.log.confirms[0].body.includes("{SSID}"),JSON.stringify(terminal.log))
await terminal.context.termDispatchRun("echo a;b",{confirmMode:"never"})
eq("a typed command still runs without a question",terminal.log.runs,["echo a;b"])
const each=world({data:{},confirm:false})
const eachResolution={map:{host:"a"},each:{element:"host",values:["a","b`id`"]},selections:{Host:{values:["a","b`id`"]}},secretValues:[]}
await each.context.termRunEach([{label:"T [a]",command:"ping a",value:"a"},{label:"T [b`id`]",command:"ping b`id`",value:"b`id`"}],"T",{confirmMode:"never"})
check("a run per value with an unsafe value asks first",each.log.confirms.length===1&&each.log.confirms[0].body.includes("Value with shell characters from {value}"),JSON.stringify(each.log.confirms))
await each.context.termRunEach([{label:"T [b`id`]",command:"ping b`id`",value:"b`id`"}],"T",{confirmMode:"never",resolution:eachResolution})
check("with the resolution the element is named once",each.log.confirms.length===2&&each.log.confirms[1].body.includes("Value with shell characters from {Host}")&&!each.log.confirms[1].body.includes("{value}"),each.log.confirms[1]&&each.log.confirms[1].body)
check("nothing started while declined",!each.log.calls.includes("terminal.chain_start"))
const secretData={t1:profile("t1","web",[single("Password","S3cret!")]),t2:profile("t2","db",[single("Password","Hunter2!")])}
const secret=world({data:secretData,snippetRunConfirm:"always"})
const secretModal=await fanout(secret,"sudo login {Password}")
const secretRows=secretModal.parts["#termFanoutList"].innerHTML||secretModal.innerHTML
check("fan out rows never show a secret value",!secretRows.includes("S3cret!")&&!secretRows.includes("Hunter2!")&&secretRows.includes(secret.context.LoyaElements.MASK),secretRows)
secretModal.parts["#termFanoutRun"].handlers.click()
await turn()
check("the fan out confirm shows secret values as dots",secret.log.confirms.length===1&&!secret.log.confirms[0].body.includes("S3cret!")&&secret.log.confirms[0].body.includes(secret.context.LoyaElements.MASK),secret.log.confirms[0]&&secret.log.confirms[0].body)
const reveal=world({data:secretData,snippetRunConfirm:"always"})
const revealed=[]
reveal.context.LoyaValuePicker.secretHtml=(text,secrets)=>{revealed.push(secrets.slice());return "[secret html]"}
const revealModal=await fanout(reveal,"sudo login {Password}")
revealModal.parts["#termFanoutRun"].handlers.click()
await turn()
check("the fan out confirm hands each row its secrets for the reveal buttons",reveal.log.confirms.length===1&&reveal.log.confirms[0].body.includes("[secret html]")&&revealed.some((list)=>list.includes("S3cret!"))&&revealed.some((list)=>list.includes("Hunter2!")),JSON.stringify(revealed))
const singleRun=world({data:{}})
const singleSeen=[]
singleRun.context.LoyaValuePicker.secretHtml=(text,secrets)=>{singleSeen.push(secrets.slice());return "[secret html]"}
await singleRun.context.termDispatchRun("login pw9",{confirmMode:"always",resolution:{map:{password:"pw9"},selections:{},secretValues:["pw9"]}})
check("a single run confirm shows its secrets through the reveal renderer",singleRun.log.confirms.length===1&&singleRun.log.confirms[0].body.includes("[secret html]")&&JSON.stringify(singleSeen)==='[["pw9"]]',JSON.stringify(singleSeen))
const eachSecret=world({data:{},confirm:false})
await eachSecret.context.termRunEach([{label:"T",command:"login aa1",value:"aa1"},{label:"T",command:"login bb2",value:"bb2"}],"T",{confirmMode:"always",resolution:{map:{password:"aa1"},each:{element:"password",values:["aa1","bb2"]},selections:{},secretValues:["aa1","bb2"]}})
check("a run per value confirm hides every secret value",eachSecret.log.confirms.length===1&&!eachSecret.log.confirms[0].body.includes("aa1")&&!eachSecret.log.confirms[0].body.includes("bb2"),eachSecret.log.confirms[0]&&eachSecret.log.confirms[0].body)
const storedFanout=world({data:secretData,snippetRunConfirm:"always",confirm:true})
const storedModal=await fanout(storedFanout,"sudo login {Password}")
storedModal.parts["#termFanoutRun"].handlers.click()
await turn()
eq("fan out items store the command with the secret element left open",storedFanout.log.batch.map((items)=>items.map((item)=>[item.command,item.stored_command])),[[["sudo login S3cret!","sudo login {Password}"],["sudo login Hunter2!","sudo login {Password}"]]])
const legacySecret=world({data:{},confirm:true,snippetRunConfirm:"always"})
legacySecret.context.termConfirmFanout("login {Password} {IPv4}",[{target:{id:"t9",name:"box",values:{Password:"Pa55word",IPv4:"10.0.0.1"}},resolution:null}],2,{},[],"")
await turn()
eq("fan out without profile data still leaves a secret named element open",legacySecret.log.batch.map((items)=>items.map((item)=>item.stored_command)),[["login {Password} 10.0.0.1"]])
const eachStored=world({data:{},confirm:true})
await eachStored.context.termRunEach([{label:"T",command:"login aa1 10.0.0.1",value:"aa1"},{label:"T",command:"login bb2 10.0.0.1",value:"bb2"}],"T",{confirmMode:"never",resolution:{map:{password:"aa1",ipv4:"10.0.0.1"},each:{element:"password",values:["aa1","bb2"]},selections:{Password:{values:["aa1","bb2"]}},secretValues:["aa1","bb2"],names:["Password","IPv4"]}})
eq("a run per value stores each item with the secret element left open",eachStored.log.chains.map((args)=>args[1].map((item)=>[item.command,item.stored_command])),[[["login aa1 10.0.0.1","login {Password} 10.0.0.1"],["login bb2 10.0.0.1","login {Password} 10.0.0.1"]]])
await eachStored.context.termRunEach([{label:"T [a]",command:"ping a",value:"a"},{label:"T [b]",command:"ping b",value:"b"}],"T",{confirmMode:"never",resolution:{map:{host:"a",token:"tk-999"},each:{element:"host",values:["a","b"]},selections:{},secretValues:[]}})
eq("a plain loop value stays filled in the stored text",eachStored.log.chains[1][1].map((item)=>item.stored_command),["ping a","ping b"])
const typedSecret=eachStored.context.termStoredCommand("curl -H 'X: tk-999' {URL}",{map:{token:"tk-999"},selections:{},secretValues:[],names:["Token"]})
eq("a secret named value typed in the text is replaced with its element",typedSecret,"curl -H 'X: {Token}' {URL}")
eq("no resolution keeps the text",eachStored.context.termStoredCommand("id",null),"id")
const singleWorld=world({data:{}})
const runTab={sessionId:"s1",shellId:"bash",buffer:"",history:[]}
for(const name of ["termActivateTab","termFocusInput","termRecordCommandHistory","termSupersedeActiveJob","termRecordJobOffset","termWakePolling"])singleWorld.context[name]=()=>{}
singleWorld.context.termRunTargetSession=()=>Promise.resolve("s1")
singleWorld.context.termFindTab=()=>runTab
singleWorld.context.termJobPayload=(tab,text)=>text
singleWorld.context.termSubmitNewline=()=>"\n"
await singleWorld.context.realRunCommandText("login bob pw9 10.0.0.1",{resolution:{map:{user:"bob",password:"pw9",ipv4:"10.0.0.1"},selections:{},secretValues:["pw9"],names:["User","Password","IPv4"]}})
await turn()
eq("a single run through the picker sends the stored text to job_start",singleWorld.log.jobs.map((args)=>[args[2],args[4]]),[["login bob pw9 10.0.0.1","login bob {Password} 10.0.0.1"]])
await singleWorld.context.realRunCommandText("whoami",{source:"terminal"})
await turn()
eq("a run without the picker sends only four arguments",singleWorld.log.jobs[1].length,4)
console.log("terminal_fanout: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL "+(error&&error.stack||error));process.exit(1)})
