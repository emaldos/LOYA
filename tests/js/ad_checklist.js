const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const M=require("../../UI/js/components/ad-checklist.js")
const C=M.AdChecklistCore
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const proof={text:"BloodHound import on 2026-12-17 into ACME holds the users, groups and computers (4 users).",format:"bloodhound"}
function task(extra){return Object.assign({id:7,key:"ad-05",title:"Collect users, groups, computers and GPOs with the given account",phase:"recon",done:false,tick:"",proof:null,proof_current:false,provable:true,builder:[],intel:["bloodhound.py"],chain_words:["bloodhound"],chains:[]},extra||{})}
function view(tasks,extra){return Object.assign({project_id:3,applied:true,archived:false,linked_targets:true,tasks,done:tasks.filter((item)=>item.done).length,auto:tasks.filter((item)=>item.done&&item.tick==="auto").length,ticked:[]},extra||{})}
const empty=C.viewHtml({applied:false,archived:false,tasks:[]})
check("a project without the AD checklist offers to add it",empty.includes('data-adc-act="apply"')&&empty.includes("no Active Directory checklist"))
check("an archived project without the checklist offers nothing",!C.viewHtml({applied:false,archived:true,tasks:[]}).includes('data-adc-act="apply"'))
const groups=C.groups([task({key:"ad-30",phase:"clean_up"}),task({key:"ad-01",phase:"pre_engagement"}),task({key:"ad-05"}),task({key:"x",phase:"custom_phase"})])
check("steps group by phase in the checklist order",JSON.stringify(groups.map((group)=>group.phase))===JSON.stringify(["pre_engagement","recon","clean_up","custom_phase"]),JSON.stringify(groups.map((group)=>group.phase)))
const plain=C.rowHtml(task(),false)
check("a step links to the Intel tool entry",plain.includes('data-adc-act="intel"')&&plain.includes('data-query="bloodhound.py"'))
check("a step with chain words and no chain offers a chain pack",plain.includes('data-adc-act="pack"'))
check("a provable step without proof says an import ticks it",plain.includes("import ticks it"))
const builder=C.rowHtml(task({key:"ad-16",builder:["hashcat","john"],intel:[],chains:[{id:12,name:"Crack the roast",caller:"crack",linked:true}]}),false)
check("builder tools open the command builder",builder.includes('data-adc-act="builder"')&&builder.includes('data-tool="hashcat"')&&builder.includes('data-tool="john"'))
check("a matching chain opens by id and shows its caller",builder.includes('data-adc-act="chain"')&&builder.includes('data-chain="12"')&&builder.includes("/crack")&&builder.includes("Linked chain: Crack the roast"))
check("a step with a chain does not offer a chain pack",!builder.includes('data-adc-act="pack"'))
const auto=C.rowHtml(task({done:true,tick:"auto",proof,proof_current:true}),false)
check("an auto ticked step shows the proof and an untick button",auto.includes("Ticked by an import")&&auto.includes("holds the users")&&auto.includes('data-adc-act="untick"')&&auto.includes('data-key="ad-05"')&&auto.includes(" checked")&&auto.includes(">auto<"))
const dismissed=C.rowHtml(task({done:false,tick:"dismissed",proof}),false)
check("an unticked step says imports leave it alone and can allow them again",dismissed.includes("imports leave it alone")&&dismissed.includes('data-adc-act="allow"')&&!dismissed.includes('data-adc-act="untick"'))
const manual=C.rowHtml(task({done:true,tick:"",proof,proof_current:true}),false)
check("a step ticked by hand shows the proof without an untick button",manual.includes("Proof from an import")&&!manual.includes('data-adc-act="untick"')&&!manual.includes(">auto<"))
const archived=C.rowHtml(task({done:true,tick:"auto",proof}),true)
check("an archived project shows no change buttons and a disabled box",archived.includes(" disabled")&&!archived.includes('data-adc-act="untick"')&&!archived.includes('data-adc-act="pack"'))
const hostile=C.rowHtml(task({title:'<img src=x onerror="alert(1)">',proof:{text:"<script>x</script>"},tick:"auto",done:true,intel:['"><b>']}),false)
check("titles, proof and tool names are escaped",!hostile.includes("<img")&&!hostile.includes("<script>")&&!hostile.includes('"><b>')&&hostile.includes("&lt;img"))
const full=C.viewHtml(view([task({done:true,tick:"auto",proof}),task({key:"ad-06",id:8}),task({key:"ad-01",id:9,phase:"pre_engagement",intel:[],chain_words:[],provable:false})]))
check("the summary counts done and auto ticked steps",full.includes("1 of 3 steps done, 1 ticked by imports"),full.slice(0,300))
check("the view offers a manual check for imports",full.includes('data-adc-act="refresh"'))
check("a step without links shows no link row",C.rowHtml(task({intel:[],chain_words:[],builder:[]}),false).indexOf("adc-links")<0)
check("the note shows when no target is linked",C.viewHtml(view([task()],{linked_targets:false})).includes("No target is linked"))
check("the toast names the project",C.toastText({ticked:2,projects:[{project_id:3,project_name:"ACME AD"}]})==="AD checklist: 2 steps ticked by this import in ACME AD")
check("the toast counts several projects",C.toastText({ticked:3,projects:[{project_name:"A"},{project_name:"B"}]})==="AD checklist: 3 steps ticked by this import in 2 projects")
check("no toast when nothing was ticked",C.toastText({ticked:0,projects:[]})==="")
const calls=[],toasts=[]
global.bridgeCall=(method,args)=>{calls.push([method,args]);return Promise.resolve({ticked:1,projects:[{project_id:3,project_name:"ACME AD",ticked:[{key:"ad-05"}]}]})}
global.showToast=(message,type,place,options)=>{toasts.push({message,type,options})}
const registered=[]
global.LoyaExtensions={register:(point,spec)=>{registered.push([point,spec])}}
check("the tab registers on the projects tabs point",M.adChecklistRegister()===true&&registered.length===1&&registered[0][0]==="projects.tabs"&&registered[0][1].id==="adchecklist"&&registered[0][1].label==="AD checklist"&&typeof registered[0][1].mount==="function")
const css=fs.readFileSync(path.join(ROOT,"UI","css","ad-checklist.css"),"utf8")
check("the stylesheet has one rule per line and no blank lines",css.split("\n").filter((line)=>line.trim()).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\n\s*\n/.test(css))
const html=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
check("main.html loads the script and the stylesheet before glass.css",html.includes('<script src="../js/components/ad-checklist.js"></script>')&&html.indexOf("../css/ad-checklist.css")>0&&html.indexOf("../css/ad-checklist.css")<html.indexOf("../css/glass.css"))
Promise.resolve().then(()=>M.adChecklistOnImport({detail:{kind:"profile"}})).then(()=>{
check("a non import change does not sync",calls.length===0)
return M.adChecklistOnImport({detail:{kind:"import"}})
}).then((result)=>{
check("an import syncs the active workspace",calls.length===1&&calls[0][0]==="adChecklist.sync_workspace"&&JSON.stringify(calls[0][1])==='[""]')
check("an import that ticks steps shows a toast with an open action",toasts.length===1&&toasts[0].message.includes("1 step ticked")&&toasts[0].options&&toasts[0].options.action&&toasts[0].options.action.label==="Open checklist")
check("the sync result is returned",result&&result.ticked===1)
global.bridgeCall=()=>Promise.reject(new Error("bridge down"))
return M.adChecklistOnImport({detail:{kind:"import"}})
}).then((result)=>{
check("a failed sync stays quiet",result===null&&toasts.length===1)
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
