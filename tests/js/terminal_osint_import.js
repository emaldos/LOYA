const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const OSINT=read("UI","js","components","tools-osint.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const calls=[],toasts=[],opened=[]
const SHERLOCK={id:"b_sherlock",name:"Sherlock",alias:"sherlock",binary:"sherlock",kind:"cli",integration:{key:"sherlock",version:1,config:{}}}
const AMASS={id:"b_amass",name:"Amass",alias:"amass",binary:"amass",kind:"cli",integration:{key:"amass",version:1,config:{}}}
const SPECS=[{key:"sherlock",version:1,touches:"contacts_third_parties",inputs:["username"],contacts:["x"],parses_output:true},{key:"amass",version:1,touches:"passive",inputs:["domain"],contacts:["y"],parses_output:true}]
function bridgeCall(name,args){
calls.push([name,args||[]])
if(name==="tools.osint_overview")return Promise.resolve({providers:[],storage:{},result_toast:{sherlock:true}})
if(name==="terminal.detect_credentials")return Promise.resolve({items:[],count:0})
if(name==="search.live_target")return Promise.resolve({target_id:"t-live"})
return Promise.resolve(null)
}
function fakeElement(){return {className:"",innerHTML:"",textContent:"",children:[],classList:{add(){},remove(){},toggle(){}},appendChild(child){this.children.push(child);return child},setAttribute(){},addEventListener(){},querySelector:()=>null,querySelectorAll:()=>[]}}
class FakeFile{constructor(parts,name,options){this.parts=parts;this.name=name;this.type=(options||{}).type||""}}
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,File:FakeFile,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},createElement:()=>fakeElement(),body:{appendChild(){}},readyState:"complete"},
window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall,showToast:(message,kind,place,options)=>toasts.push({message,kind,options}),showStatusIsland(){},appConfirm:()=>Promise.resolve(false),
openModal(){},closeModal(){},tgtImpOpen:(file,options)=>opened.push({file,options}),tgtState:{profiles:[{id:"t-live",name:"Example Corp"}]},
LoyaTools:{integrations:()=>SPECS,loaded:()=>true,list:()=>[SHERLOCK,AMASS],onChange(){}}}
vm.createContext(context)
vm.runInContext(OSINT+"\n;this.LoyaToolsOsint=LoyaToolsOsint",context,{filename:"tools-osint.js"})
vm.runInContext(TERMINAL+"\n;this.__termState=termState",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession"])context[name]=()=>{}
const api=(name)=>context[name]||(()=>{throw new Error(name+" is missing")})
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
async function main(){
const toolOf=api("termImportToolOf")
eq("new OSINT tools are import sources",["holehe x@example.com","sherlock jexample","maigret jexample -J simple","spiderfoot -s example.com","recon-ng","recon-cli -w ws","exiftool -j a.pdf","metagoofil -d example.com","whois example.com","dnsrecon -d example.com","asnmap -d example.com","h8mail -t x@example.com","sudo whois example.com","/usr/bin/sherlock jexample"].map(toolOf),["holehe","sherlock","maigret","SpiderFoot","recon-ng","recon-ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","whois","sherlock"])
eq("the old tools still map",["nmap -sV x","theHarvester -d example.com","amass enum"].map(toolOf),["nmap","theHarvester","amass"])
eq("other programs are not import sources",["ls -la","cat sherlock.txt","python3 x.py"].map(toolOf),["","",""])
const sherlockOut="[*] Checking username jexample on:\n\n[+] GitHub: https://www.github.com/jexample\n[+] GitLab: https://gitlab.com/jexample\n"
eq("sherlock output is recognised from its command",api("termScanOutputKind")("sherlock jexample --print-found",sherlockOut),"sherlock")
eq("whois output is recognised from its command",api("termScanOutputKind")("whois example.com","Domain Name: EXAMPLE.COM\nRegistrar: Example Registrar\n"),"whois")
const inputsOf=api("termImportInputs")
eq("the checked input is read from the command",["holehe jane@example.com --only-used","sudo /usr/bin/holehe 'jane@example.com'","sherlock jexample --print-found","sherlock -o out.txt --timeout 5 jexample","maigret jexample -J simple","holehe --only-used","holehe not-an-email","sherlock '<b>x</b>'","nmap 10.0.0.5"].map((line)=>inputsOf(line)),[{email:"jane@example.com"},{email:"jane@example.com"},{username:"jexample"},{username:"jexample"},{username:"jexample"},null,null,null,null])
const command="sherlock jexample --print-found"
const output="$ "+command+"\n"+sherlockOut
const tab={sessionId:"s1",shellId:"bash",history:[],historyIdx:null,buffer:"older\n"+output,visible:"",pendingRaw:"",listings:[],jobHistory:[],renderVersion:0,cwd:"/tmp",lastExitCode:null}
tab.jobHistory.push({jobId:"job-1",command,startIdx:6,endIdx:null,startedAt:1,endedAt:null,exitCode:null,folded:false})
tab.activeJob={jobId:"job-1",command,startIdx:6,startedAt:1,exitCode:null,endedAt:null,endIdx:null}
context.__termState.tabs=[tab]
context.__termState.activeId="s1"
await context.LoyaToolsOsint.load(true)
api("termResolveJob")(tab,{jobId:"job-1",exitCode:0,cwd:"/tmp"})
await flush()
const toast=toasts.find((item)=>item.options&&item.options.action)
eq("a finished opted in tool offers the review",toast&&toast.message,"Sherlock found 2 results")
eq("the action is labelled",toast&&toast.options.action.label,"Review in OSINT")
check("the credential scan still runs",calls.some((call)=>call[0]==="terminal.detect_credentials"))
check("nothing is parsed on the server for the toast",!calls.some((call)=>/output_preview|scan_preview|osint\.ingest/.test(call[0])))
eq("nothing is imported before the click",opened.length,0)
const chip=api("termJobImportChipHtml")(tab.jobHistory[0],tab,"done")
check("the job block offers the sherlock import",chip.indexOf("Import sherlock output")>=0,chip)
toast.options.action.onClick()
await flush();await flush()
eq("the review opens the import into one profile with the username it checked",opened.length&&opened[0].options,{destination:"profile",targetId:"t-live",inputs:{username:"jexample"}})
check("the file is named after the tool",opened.length&&/^sherlock-job-1\.txt$/.test(opened[0].file.name),opened.length?opened[0].file.name:"")
check("the import holds the job output, not the echo",opened.length&&String(opened[0].file.parts[0]).indexOf("[+] GitHub")>=0&&String(opened[0].file.parts[0]).indexOf("$ sherlock")<0)
const before=toasts.length
const tab2={sessionId:"s2",shellId:"bash",history:[],buffer:"$ amass enum -d example.com\nwww.example.com\n",visible:"",pendingRaw:"",listings:[],jobHistory:[{jobId:"job-2",command:"amass enum -d example.com",startIdx:0,endIdx:null}],renderVersion:0,cwd:"/tmp",lastExitCode:null,activeJob:{jobId:"job-2",command:"amass enum -d example.com",startIdx:0,endIdx:null}}
context.__termState.tabs.push(tab2)
api("termResolveJob")(tab2,{jobId:"job-2",exitCode:0,cwd:"/tmp"})
await flush()
eq("a tool without the opt in shows no review toast",toasts.slice(before).filter((item)=>item.options&&item.options.action).length,0)
check("terminal.js only gains the import list and one hook line",(TERMINAL.match(/toolsOsint/g)||[]).length===2)
const T=require(path.join(ROOT,"UI","js","pages","targets_import.js"))
const backend=/FORMATS=\(([^)]*)\)/.exec(read("Cores","Services","scan_import.py"))[1].split(",").map((item)=>item.trim().replace(/"/g,""))
eq("the import lists every backend format",T.TGT_IMP_FORMATS.slice(1).map((item)=>item[0]),backend)
const osintFamilies=/OSINT_FAMILIES=\(([^)]*)\)/.exec(read("Cores","Services","scan_import.py"))[1].split(",").map((item)=>item.trim().replace(/"/g,""))
check("every OSINT family is marked as OSINT",osintFamilies.every((family)=>T.TGT_IMP_OSINT_FORMATS.indexOf(family)>=0))
check("person data formats go into one profile only",["sherlock","maigret","holehe_text","h8mail","spiderfoot","recon_ng","exiftool","whois"].every(T.tgtImpProfileOnly)&&!T.tgtImpProfileOnly("gowitness"))
eq("screenshot formats",T.TGT_IMP_SCREEN_FORMATS,["gowitness","aquatone","eyewitness"])
check("OSINT plans keep the raw output only into a profile",T.tgtImpWantsRaw({plan_id:"p",format:"sherlock"},{destination:"profile"})&&!T.tgtImpWantsRaw({plan_id:"p",format:"sherlock"},{destination:"per_host"})&&!T.tgtImpWantsRaw({plan_id:"p",format:"nmap"},{destination:"profile"})&&T.tgtImpWantsRaw({plan_id:"p",format:"nmap",osint:{held:0}},{destination:"profile"}))
check("screenshots are staged for screenshot reports",T.tgtImpWantsShots({plan_id:"p",format:"gowitness"})&&T.tgtImpWantsShots({plan_id:"p",format:"nmap",screenshot_count:2})&&!T.tgtImpWantsShots({plan_id:"p",format:"nmap"}))
eq("ingest notes",T.tgtImpOsintNotes({destination:"profile",format:"h8mail",osint:{held:1,credentials:2},screenshot_count:0,raw_kept:true}),["1 result held for your review (personal, out of scope or in conflict)","2 credentials go to Loot, never into the profile","The raw output is kept as sealed evidence, with secrets removed","New results wait unchecked in the OSINT review of the profile"])
check("ingest notes are escaped",T.tgtImpOsintNotesHtml({destination:"profile",format:"sherlock",osint:{held:1}}).indexOf("<li>1 result held")>=0)
eq("tool CSV files are not list imports",["username,name,url_main,url_user,exists,http_status,response_time_s","target,type,data","﻿Type,Data,Module,Source","name,domain,exists,emailrecovery","full_name,work_email"].map(T.tgtImpLooksLikeToolCsv),[true,true,true,true,false])
const importSource=read("UI","js","pages","targets_import.js")
check("folder import uses the folder dialog bridge",importSource.indexOf('bridgeCall("tools.choose_folder",[])')>=0&&importSource.indexOf("tgtImpState.options.folder=tgtImpState.folder")>=0)
check("screenshots are staged before the apply and attached after it",importSource.indexOf('bridgeCall("tools.screenshots_stage",[plan.plan_id])')>=0&&/scan_apply[\s\S]*tgtImpAttachShots\(label\)/.test(importSource))
check("the raw output is sent once with the plan id",importSource.indexOf("Object.assign({},tgtImpState.options,{raw_output:raw}),plan.plan_id")>=0)
console.log("terminal_osint_import: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
