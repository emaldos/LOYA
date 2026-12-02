// Action chain callers and pre-run checks (UI/js/components/action-chains.js) - pure helpers only.
const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const chains=fs.readFileSync(path.join(ROOT,"UI","js","components","action-chains.js"),"utf8")
const terminal=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const sandbox={module:{exports:{}},document:{addEventListener(){}},setTimeout(){},console}
vm.createContext(sandbox)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","elements.js"),"utf8")+";this.LoyaElements=LoyaElements",sandbox)
vm.runInContext(chains,sandbox)
const ac=sandbox.module.exports
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
const callers=[{id:1,caller:"recon",name:"Recon basics",steps:3},{id:2,caller:"web-quick",name:"DEMO External web quick wins",steps:3},{id:3,caller:"recon-full",name:"Full recon",steps:7}]
// "/" trigger rules
check("trigger: / at position 0",ac.acIsSlashTrigger("/")&&ac.acIsSlashTrigger("/rec"))
check("trigger: not with a leading space",!ac.acIsSlashTrigger(" /rec"))
check("trigger: not once the line has a space",!ac.acIsSlashTrigger("/recon now")&&!ac.acIsSlashTrigger("ls /usr"))
check("trigger: not mid-line",!ac.acIsSlashTrigger("cat /etc/passwd"))
// suggestions
eq("match: bare / lists all, shortest prefix first",ac.acMatchCallers(callers,"/").map((c)=>c.caller),["recon","web-quick","recon-full"])
eq("match: prefix",ac.acMatchCallers(callers,"/rec").map((c)=>c.caller),["recon","recon-full"])
eq("match: by name after prefix hits",ac.acMatchCallers(callers,"/demo").map((c)=>c.caller),["web-quick"])
eq("match: paths never match",ac.acMatchCallers(callers,"/usr/bin/id"),[])
eq("match: case-insensitive query",ac.acMatchCallers(callers,"/REC").map((c)=>c.caller),["recon","recon-full"])
// Enter: only an exact caller is intercepted
eq("exact: /recon",ac.acExactCaller(callers,"/recon").id,1)
eq("exact: trailing blanks ok",ac.acExactCaller(callers,"/recon  ").id,1)
eq("exact: prefix is not enough",ac.acExactCaller(callers,"/reco"),null)
eq("exact: absolute command goes to the shell",ac.acExactCaller(callers,"/usr/bin/id"),null)
eq("exact: arguments go to the shell",ac.acExactCaller(callers,"/recon -v"),null)
eq("exact: leading space goes to the shell",ac.acExactCaller(callers," /recon"),null)
eq("exact: case must match",ac.acExactCaller(callers,"/Recon"),null)
// caller validation
eq("validate: ok",ac.acCallerError("new-one",callers,null),"")
check("validate: reserved",/built-in/.test(ac.acCallerError("help",callers,null))&&/built-in/.test(ac.acCallerError("/summarize-note",callers,null)))
check("validate: duplicate",/already used/.test(ac.acCallerError("recon",callers,null)))
eq("validate: own caller is not a clash",ac.acCallerError("recon",callers,1),"")
check("validate: bad chars and length",/only use/.test(ac.acCallerError("a b",[],null))&&/at most/.test(ac.acCallerError("x".repeat(33),[],null))&&/required/.test(ac.acCallerError("",[],null)))
eq("validate: uppercase is normalized",ac.acCallerError("WebScan",[],null),"")
eq("slugify",ac.acSlugifyCaller("DEMO External web quick wins!"),"demo-external-web-quick-wins")
eq("slugify: accents and trim",ac.acSlugifyCaller("  Énum  SMB / LDAP "),"enum-smb-ldap")
check("slugify: max 32",ac.acSlugifyCaller("a".repeat(50)).length===32)
const aiSource=fs.readFileSync(path.join(ROOT,"UI","js","components","ai.js"),"utf8")
const aiList=aiSource.slice(aiSource.indexOf("const AI_SLASH_COMMANDS"),aiSource.indexOf("\n]",aiSource.indexOf("const AI_SLASH_COMMANDS")))
const aiNames=[...aiList.matchAll(/name:"([^"]+)"/g)].map((m)=>m[1])
eq("reserved list matches the AI panel's built-in commands",ac.AC_RESERVED_CALLERS.slice().sort(),aiNames.slice().sort())
// missing elements per step and the stop step
const steps=[{label:"id",command:"id"},{label:"wait",command:"sleep 3; echo ok"},{label:"web",command:"curl http://{IPv4}:{Port}/ ${HOME}"},{label:"user",command:"echo {Username} {ipv4}"}]
const values={IPv4:"10.0.0.5",Port:"",Domain:"corp.local"}
eq("missing: grouped per step, empty value counts as missing, ${VAR} ignored",ac.acMissingByStep(steps,values).map((r)=>[r.index,r.missing]),[[2,["Port"]],[3,["Username"]]])
eq("missing: first blocked step",ac.acFirstBlockedStep(steps,values),2)
eq("missing: none when all filled",ac.acFirstBlockedStep(steps,{IPv4:"1",Port:"80",Username:"bob"}),-1)
eq("missing: keys are case-insensitive",ac.acMissingByStep([{command:"x {USERNAME}"}],{username:"a"}),[])
eq("missing: duplicate keys reported once",ac.acMissingByStep([{command:"{A} {a} {A}"}],{})[0].missing,["A"])
eq("resolve: fills known keys, keeps unknown and ${VAR}",ac.acResolveCommand("curl {IPv4}:{Port} ${IPv4}",values),"curl 10.0.0.5:{Port} ${IPv4}")
const items=ac.acBuildChainItems(steps,values,2)
eq("items: steps before the stop run",items.slice(0,2).map((i)=>i.skip_reason||""),["",""])
eq("items: the stop step says what is missing",items[2].skip_reason,"Missing {Port}")
check("items: later steps say where it stopped and their own gaps",/^Stopped before step 3/.test(items[3].skip_reason)&&/\{Username\}/.test(items[3].skip_reason))
eq("items: no stop means no skip reasons",ac.acBuildChainItems(steps,values,-1).filter((i)=>i.skip_reason).length,0)
eq("items: commands are resolved",items[3].command,"echo {Username} 10.0.0.5")
// progress model
const sum=ac.acRunSummary({steps:[{state:"done"},{state:"running"},{state:"pending"},{state:"skipped"}]})
eq("summary: running",[sum.total,sum.settled,sum.running,sum.active,sum.percent,sum.state],[4,2,1,true,50,"running"])
eq("summary: stopped",ac.acRunSummary({steps:[{state:"done"},{state:"skipped"}]}).state,"stopped")
eq("summary: failed",ac.acRunSummary({steps:[{state:"done"},{state:"failed"},{state:"skipped"}]}).state,"failed")
check("time: microsecond ISO parses",!isNaN(ac.acParseTime("2026-11-23T10:00:00.123456+00:00")))
eq("duration format",[ac.acFormatDuration(4200),ac.acFormatDuration(65000),ac.acFormatDuration(3725000)],["4s","1m 05s","1h 02m"])
// terminal wiring
check("terminal: Enter checks for an exact caller before sending",/acTerminalExactCaller\(input\.value\)[\s\S]{0,200}loyaRunChainByCaller[\s\S]{0,90}termSendLine\(\)/.test(terminal))
check("terminal: chain suggestions only when / starts the line",/acTerminalSlashActive\(input\.value,input\.selectionEnd\)/.test(terminal))
check("terminal: accepting a chain suggestion runs it",/entry\.chainCaller&&typeof loyaRunChainByCaller==="function"/.test(terminal))
const html=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
check("main.html loads action-chains.js after terminal.js and before ai.js",html.indexOf("components/terminal.js")<html.indexOf("components/action-chains.js")&&html.indexOf("components/action-chains.js")<html.indexOf("components/ai.js"))
check("public API exists",/function loyaChainCallers\(\)/.test(chains)&&/function loyaRunChainByCaller\(caller,opts\)/.test(chains))
const Model=require(path.join(ROOT,"UI","js","components","value-picker-model.js"))
const loopSteps=[{label:"Scan",command:"nmap {IPv4}"},{label:"Web",command:"curl {URL}"},{label:"Last",command:"echo {Tenant}"}]
const plain=ac.acRunPlan(steps,{map:ac.acValueMap(values)},Model.expandSteps)
eq("plan: one value per element gives the same items as before",[plain.items,plain.stopAt,plain.loop],[ac.acBuildChainItems(steps,values,2),2,false])
const looped=ac.acRunPlan(loopSteps,{map:{ipv4:"1.1.1.1",url:"http://a"},each:{element:"ipv4",values:["1.1.1.1","2.2.2.2"]},selections:{IPv4:{ids:[],values:["1.1.1.1","2.2.2.2"],mode:"each"}}},Model.expandSteps)
eq("plan: a loop runs the steps value by value",looped.items.map((item)=>item.label+"="+item.command),["Scan [1.1.1.1]=nmap 1.1.1.1","Web [1.1.1.1]=curl http://a","Last [1.1.1.1]=echo {Tenant}","Scan [2.2.2.2]=nmap 2.2.2.2","Web [2.2.2.2]=curl http://a","Last [2.2.2.2]=echo {Tenant}"])
eq("plan: a loop stops at the first item with an open element",[looped.stopAt,looped.items.map((item)=>item.skip_reason||""),looped.steps],[2,["","","Missing {Tenant}","Stopped before step 3","Stopped before step 3","Stopped before step 3 - also missing {Tenant}"],[0,1,2,0,1,2]])
eq("plan: the loop element keeps its name",ac.acLoopName({each:{element:"ipv4"},selections:{IPv4:{}}}),"IPv4")
eq("legacy: the old live map when the picker is not loaded",ac.acLegacyResolution({name:"box",target_id:"t1",map:{ipv4:"1"},names:["IPv4"]}),{targetId:"t1",targetName:"box",map:{ipv4:"1"},each:null,selections:{},names:["IPv4"],secretValues:[]})
check("the old target and missing dialogs are gone",!/acAskForTarget|acAskMissing|acOpenFillForm|acMissingBodyHtml|tgtOpenTargetForm/.test(chains))
check("the run card offers Run with values...",/data-ac="again-values" title="Run with values\.\.\."/.test(chains)&&/what==="again-values"\)acRunChainWithValues\(/.test(chains))
const secretResolution={map:{user:"bob",password:"Hunter2!",ipv4:"1.1.1.1",note:"see Hunter2!",tenant:"contoso-x"},secretValues:["Hunter2!","contoso-x"],selections:{Tenant:{ids:["c1"],values:["contoso-x"],mode:"join"},User:{ids:[],values:["bob"],mode:"join"}},names:["User","Password","IPv4","Note","Tenant"]}
eq("stored: secret elements stay as {Element}, others are filled",ac.acStoredCommand("login -u {User} -p {Password} {IPv4}",secretResolution),"login -u bob -p {Password} 1.1.1.1")
eq("stored: a secret picked for a plain named element stays open",ac.acStoredCommand("az login --tenant {Tenant}",secretResolution),"az login --tenant {Tenant}")
eq("stored: a plain element holding a secret stays open",ac.acStoredCommand("echo {Note}",secretResolution),"echo {Note}")
eq("stored: a secret typed in the step text is replaced too",ac.acStoredCommand("echo Hunter2! {User}",secretResolution),"echo {Password} bob")
const secretLoop={map:{word:"alpha1",ipv4:"1.1.1.1"},each:{element:"word",values:["alpha1","beta22"]},secretValues:["alpha1","beta22"],selections:{Word:{ids:[],values:["alpha1","beta22"],mode:"each"}},names:["Word"]}
eq("stored: a secret loop element stays open for every value",[ac.acStoredCommand("try {Word} {IPv4}",secretLoop,"beta22"),ac.acStoredCommand("try {Word} {IPv4}",secretLoop,"alpha1")],["try {Word} 1.1.1.1","try {Word} 1.1.1.1"])
const plainLoop={map:{ipv4:"1.1.1.1",password:"Hunter2!"},each:{element:"ipv4",values:["1.1.1.1","2.2.2.2"]},secretValues:["Hunter2!"],selections:{},names:["IPv4"]}
eq("stored: a plain loop element is filled with its own value",ac.acStoredCommand("hydra -p {Password} {IPv4}",plainLoop,"2.2.2.2"),"hydra -p {Password} 2.2.2.2")
const storedPlan=ac.acRunPlan(loopSteps,plainLoop,Model.expandSteps)
const storedItems=ac.acStoredItems(storedPlan.items,loopSteps,storedPlan,plainLoop)
eq("stored: loop items carry the value index as their group",storedItems.map((item)=>item.group),[0,0,0,1,1,1])
eq("stored: loop items carry the unresolved text per value",storedItems.map((item)=>item.stored_command),["nmap 1.1.1.1","curl {URL}","echo {Tenant}","nmap 2.2.2.2","curl {URL}","echo {Tenant}"])
const flatPlan=ac.acRunPlan(loopSteps,{map:{ipv4:"1.1.1.1",url:"http://a",tenant:"t"}},Model.expandSteps)
const flatItems=ac.acStoredItems(flatPlan.items,loopSteps,flatPlan,{map:{ipv4:"1.1.1.1",url:"http://a",tenant:"t"}})
eq("stored: a chain without a loop has no groups and stores the filled text",[flatItems.map((item)=>item.group),flatItems.map((item)=>item.stored_command)],[[undefined,undefined,undefined],["nmap 1.1.1.1","curl http://a","echo t"]])
eq("masked: values hide secret keys and values that hold a secret",ac.acMaskedValues(secretResolution),{user:"bob",password:"••••••",ipv4:"1.1.1.1",note:"••••••",tenant:"••••••"})
eq("masked: selections hide secret values and keep ids",ac.acMaskedSelections(secretResolution),{Tenant:{ids:["c1"],values:["••••••"],mode:"join"},User:{ids:[],values:["bob"],mode:"join"}})
eq("profile: carries the playbook id, masked values and selections",ac.acRunProfile({id:7},{name:"ACME"},Object.assign({targetId:"t1"},plainLoop)),{target_id:"t1",name:"ACME",playbook_id:7,values:{ipv4:"1.1.1.1",password:"••••••"},selections:{}})
eq("profile: no target still sends the history fields",ac.acRunProfile({id:3},{},{map:{}}),{target_id:"",name:"",playbook_id:3,values:{},selections:{}})
const run=(answer,options,stepList,extras)=>{
const log={picker:[],bridge:[],asked:[],toasts:[]}
const box={module:{exports:{}},console,setTimeout(){},Promise,
document:{addEventListener(){},getElementById:()=>null},
bridgeCall:(name,args)=>{log.bridge.push([name,args||[]]);if(name==="playbooks.get")return Promise.resolve({name:"Recon",caller:"recon"});if(name==="playbooks.commands")return Promise.resolve((stepList||loopSteps).map((step)=>Object.assign({noise_level:"normal"},step)));if(name==="search.live_target")return Promise.resolve({name:"old",target_id:"t0",map:{ipv4:"9.9.9.9"},names:["IPv4"]});if(name==="terminal.chain_start")return Promise.resolve({chain_id:"chain1"});return Promise.resolve(null)},
showToast:(text,kind)=>log.toasts.push([text,kind]),
termAskChainPolicy:(title,count,body)=>{log.asked.push([title,count,body]);return Promise.resolve("stop")}}
Object.assign(box,extras||{})
if(answer!==undefined)box.LoyaValuePicker={resolveForRun:(texts,opts)=>{log.picker.push([texts,opts]);return Promise.resolve(typeof answer==="function"?answer():answer)},expandSteps:Model.expandSteps,Model:Model}
vm.createContext(box)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","elements.js"),"utf8")+";this.LoyaElements=LoyaElements",box)
vm.runInContext(chains,box)
box.acTrackRun=()=>null
return box.acRunChain(7,Object.assign({linear:true},options||{})).then((result)=>({result,log}))
}
const asyncTests=(async()=>{
let got=await run(null)
eq("run: the picker gets every step text in chain mode",[got.log.picker[0][0],got.log.picker[0][1].mode,got.log.picker[0][1].title,got.log.picker[0][1].subtitle,got.log.picker[0][1].force],[["nmap {IPv4}","curl {URL}","echo {Tenant}"],"action_chain","Recon","/recon",false])
eq("run: cancelling the card runs nothing",[got.result,got.log.bridge.some((call)=>call[0]==="terminal.chain_start"),got.log.asked.length],[{started:false,reason:"cancelled"},false,0])
got=await run(null,{chooseValues:true})
eq("run with values: the card is forced",got.log.picker[0][1].force,true)
got=await run({targetId:"t1",targetName:"ACME",map:{ipv4:"1.1.1.1",url:"http://a",tenant:"contoso"},each:null,selections:{},names:["IPv4","URL","Tenant"],secretValues:[]})
const sent=got.log.bridge.find((call)=>call[0]==="terminal.chain_start")
eq("run: one value per element runs every step once, as before",[sent[1][1].map((item)=>item.command),got.result.target,got.result.target_id,got.log.bridge.some((call)=>call[0]==="search.live_target")],[["nmap 1.1.1.1","curl http://a","echo contoso"],"ACME","t1",false])
check("run: the confirmation names the profile",got.log.asked[0][2].includes("Target <b>ACME</b>"),got.log.asked[0][2])
got=await run({targetId:"t1",targetName:"ACME",map:{ipv4:"1.1.1.1",url:"http://a",password:"Hunter2!"},each:{element:"ipv4",values:["1.1.1.1","2.2.2.2"]},selections:{IPv4:{ids:[],values:["1.1.1.1","2.2.2.2"],mode:"each"}},names:["IPv4"],secretValues:["Hunter2!"]})
const loopSent=got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1]
eq("run: a loop element sends one item per value and step, stopping at the open element",[loopSent.length,loopSent[3].label,loopSent[3].command,loopSent.map((item)=>!!item.skip_reason),got.log.asked[0][1]],[6,"Scan [2.2.2.2]","nmap 2.2.2.2",[false,false,true,true,true,true],2])
eq("run: loop items send their value group and stored text",[loopSent[0].group,loopSent[3].group,loopSent[3].stored_command,loopSent.some((item)=>/Hunter2/.test(JSON.stringify(item.stored_command)))],[0,1,"nmap 2.2.2.2",false])
const loopProfile=got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][5]
eq("run: the profile carries the playbook id and masked values",[loopProfile.target_id,loopProfile.name,loopProfile.playbook_id,loopProfile.values.password,loopProfile.selections.IPv4.values],["t1","ACME",7,"••••••",["1.1.1.1","2.2.2.2"]])
check("run: the confirmation explains the loop",got.log.asked[0][2].includes("once for each of 2 values of {IPv4}: 6 items"),got.log.asked[0][2])
got=await run({targetId:"t1",targetName:"ACME",map:{user:"bob",password:"Hunter2!"},each:null,selections:{},names:["User","Password"],secretValues:["Hunter2!"]},{},[{label:"Login",command:"login {User} {Password}"}])
const secretSent=got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1]
eq("run: a chain without a loop stores the step with secrets left open",[secretSent[1][0].command,secretSent[1][0].stored_command,secretSent[1][0].group,secretSent.length,JSON.stringify(secretSent[5]).indexOf("Hunter2")],["login bob Hunter2!","login bob {Password}",undefined,7,-1])
got=await run(undefined)
eq("run: without the picker the old live map is used",[got.log.bridge.filter((call)=>call[0]==="search.live_target").length>0,got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1][0].command],[true,"nmap 9.9.9.9"])
const toolLines=[]
const toolsChainStepLine=(text,shellId)=>{toolLines.push(text);return Promise.resolve(/^@nmap/.test(text)?{line:text.replace(/^@nmap/,"nmap -sV"),shell_id:shellId}:null)}
const toolAnswer={targetId:"t1",targetName:"ACME",map:{ipv4:"1.1.1.1",password:"Hunter2!"},each:null,selections:{},names:["IPv4","Password"],secretValues:["Hunter2!"]}
const toolSteps=[{label:"Scan",command:"@nmap {IPv4}"},{label:"Login",command:"@nmap -p {Password} {IPv4}"},{label:"Echo",command:"echo {IPv4}"}]
got=await run(toolAnswer,{},toolSteps,{toolsChainStepLine})
const toolSent=got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1]
eq("tools: a user written @alias step is expanded before the run",toolSent.map((item)=>item.command),["nmap -sV 1.1.1.1","nmap -sV -p Hunter2! 1.1.1.1","echo 1.1.1.1"])
eq("tools: the stored text is expanded from the masked text",toolSent.map((item)=>item.stored_command),["nmap -sV 1.1.1.1","nmap -sV -p {Password} 1.1.1.1","echo 1.1.1.1"])
toolLines.length=0
got=await run(toolAnswer,{},toolSteps,{toolsChainStepLine,chainsFlowState:{meta:{"7":{aiMade:true}}}})
eq("tools: steps of an AI made chain stay as written",[got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1].map((item)=>item.command),toolLines.length],[["@nmap 1.1.1.1","@nmap -p Hunter2! 1.1.1.1","echo 1.1.1.1"],0])
got=await run(toolAnswer,{aiMade:true},toolSteps,{toolsChainStepLine})
eq("tools: an AI made run context stays as written",got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1][0].command,"@nmap 1.1.1.1")
got=await run(toolAnswer,{},toolSteps,{toolsChainStepLine:()=>Promise.reject(new Error("@burp is a GUI tool. A step can only run CLI tools."))})
eq("tools: a refused expansion starts nothing and says why",[got.log.bridge.some((call)=>call[0]==="terminal.chain_start"),got.log.toasts[0]],[false,["@burp is a GUI tool. A step can only run CLI tools.","error"]])
got=await run(toolAnswer,{},toolSteps)
eq("tools: without the Tools page the steps run as written",got.log.bridge.find((call)=>call[0]==="terminal.chain_start")[1][1][0].command,"@nmap 1.1.1.1")
})()
asyncTests.then(()=>{
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
},(error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
