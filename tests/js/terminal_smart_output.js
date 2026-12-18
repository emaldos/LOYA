const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const MENU=read("UI","js","components","terminal-menu.js")
const PROJECT=read("UI","js","components","terminal-project.js")
const CSS=read("UI","css","terminal.css")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
function load(answers,guard){
const calls=[],toasts=[],menus=[],copied=[]
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,Uint8Array,
document:{hidden:false,hasFocus:()=>true,getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},createElement:()=>({classList:{toggle(){},add(){},remove(){}},setAttribute(){},addEventListener(){},style:{}}),body:{appendChild(){}},documentElement:{classList:{contains:()=>false}},readyState:"complete"},
window:{},navigator:{clipboard:{writeText:(text)=>{copied.push(text);return Promise.resolve()}}},requestAnimationFrame:()=>0,showToast:(text,kind,place)=>toasts.push({text,kind:kind||"",place:place||null}),showStatusIsland(){},appConfirm:()=>Promise.resolve(false),openModal(){},closeModal(){},
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});const answer=answers&&answers[name];if(answer instanceof Error)return Promise.reject(answer);return Promise.resolve(typeof answer==="function"?answer(args||[]):answer===undefined?null:answer)}}
if(guard)context.ScopeGuard=guard
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+PROJECT+"\n"+MENU+"\n;this.T=termState;this.MAX_CHARS=TERM_SMART_MAX_CHARS;this.MAX_HITS=TERM_SMART_MAX_HITS",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession"])context[name]=()=>{}
context.termOpenMenu=(items,x,y)=>menus.push({items,x,y})
const named=(name)=>calls.filter((call)=>call.name===name)
return {context,calls,named,toasts,menus,copied}
}
const BINDING={uid:"pj_0123456789abcdef",name:"Acme",color:"blue",targetId:"t1",targetName:"web01",state:"ok"}
function tabOf(sessionId,extra){return Object.assign({sessionId,shellId:"bash",label:"bash "+sessionId,autoName:true,buffer:"",history:[],jobHistory:[],cwd:"/tmp",profileId:""},extra||{})}
const kinds=(hits)=>hits.map((hit)=>hit.kind+":"+hit.value)
async function main(){
const run=load()
const C=run.context
const sample="host 10.0.0.5 and fe80::1ff:fe23:4567:890a at www.example.com has CVE-2024-3094, see https://example.org/a?b=1 hash d41d8cd98f00b204e9800998ecf8427e\nPermission denied: connection refused, Error 2"
eq("IPv4, IPv6, domain, CVE, URL, hash and error words are found in order",kinds(C.termSmartHits(sample)),["ip:10.0.0.5","ipv6:fe80::1ff:fe23:4567:890a","domain:www.example.com","cve:CVE-2024-3094","url:https://example.org/a?b=1","md5:d41d8cd98f00b204e9800998ecf8427e","error:denied","error:refused","error:Error"])
eq("an error word inside a URL or a domain is not marked twice",kinds(C.termSmartHits("GET http://example.com/error/failed and failed.example.com")),["url:http://example.com/error/failed","domain:failed.example.com"])
eq("words that only contain an error word are left alone",kinds(C.termSmartHits("terrors refusedly undenied errorless")),[])
eq("sha1 and sha256 are told apart",kinds(C.termSmartHits("a".repeat(40)+" "+"b".repeat(64))),["sha1:"+"a".repeat(40),"sha256:"+"b".repeat(64)])
const html=C.termEscapeAndHighlight("10.0.0.5 <b> failed CVE-2021-44228")
eq("the rendered line marks each kind and escapes the rest",html,'<span class="term-ioc" data-kind="ip" data-value="10.0.0.5">10.0.0.5</span> &lt;b&gt; <span class="term-err-word">failed</span> <span class="term-ioc" data-kind="cve" data-value="CVE-2021-44228">CVE-2021-44228</span>')
check("an error word is not clickable",!/term-ioc[^>]*>failed/.test(html))
eq("plain text is only escaped",C.termEscapeAndHighlight("a < b"),"a &lt; b")
const line="10.0.0.1 failed to answer\n"
const big=line.repeat(Math.ceil(C.MAX_CHARS*3/line.length))
const start=C.termSmartScanStart(big)
check("a large chunk is only scanned near its end",start>0&&big.length-start<=C.MAX_CHARS&&big.length-start>C.MAX_CHARS-line.length*2,String(start))
check("the scan starts on a line start",big[start-1]==="\n")
eq("a small chunk is scanned whole",C.termSmartScanStart(line.repeat(10)),0)
const bigHtml=C.termEscapeAndHighlight(big)
const spans=(bigHtml.match(/<span class="term-(?:ioc|err-word)"/g)||[]).length
check("the highlights of one chunk are capped",spans>0&&spans<=C.MAX_HITS,String(spans))
check("the older part of a large chunk is plain text",bigHtml.slice(0,start).indexOf("<span")===-1)
check("the newest lines keep their highlights",/<span class="term-err-word">failed<\/span> to answer\n$/.test(bigHtml))
eq("no text is lost by the cap",bigHtml.replace(/<[^>]+>/g,""),big)
check("the cap leaves the search highlight alone",/if\(hits\)return termSearchHitHtml\(raw,hits\)\n\}\nconst scanStart=/.test(TERMINAL))
check("the render path works without the smart helpers",/typeof termSmartScanStart==="function"\?termSmartScanStart\(raw\):0/.test(TERMINAL)&&/typeof termSmartHits==="function"\?termSmartHits\(raw\):termScanIocs\(raw\)/.test(TERMINAL))
eq("an IPv4 address becomes a host record",C.termSmartBatch("ip","10.0.0.5").records,{hosts:[{match:{ipv4_addresses:"10.0.0.5"},fields:{ipv4_addresses:["10.0.0.5"]}}]})
eq("an IPv6 address becomes a host record",C.termSmartBatch("ipv6","fe80::1").records,{hosts:[{match:{ipv6_addresses:"fe80::1"},fields:{ipv6_addresses:["fe80::1"]}}]})
eq("a host:port adds the host only",C.termSmartBatch("hostport","10.0.0.5:8443").records.hosts[0].match,{ipv4_addresses:"10.0.0.5"})
eq("a domain becomes a domain value",[C.termSmartBatch("domain","WWW.Example.com").fields,C.termSmartBatch("domain","x.com").source],[{"online.domains":["www.example.com"]},"manual"])
eq("other kinds cannot be added",[C.termSmartBatch("cve","CVE-2024-1"),C.termSmartBatch("url","http://x.com"),C.termSmartBatch("md5","a".repeat(32))],[null,null,null])
const ids=(items)=>items.map((item)=>item.sep?"-":item.id+(item.disabled?"(off)":""))
eq("an IP offers add, copy, save and the last job",ids(C.termSmartItems("ip","10.0.0.5",{targetId:"t1",targetName:"web01",targetSource:"tab",hasLastJob:true})),["add_target","copy","save_target","-","copy_last_job"])
eq("the add row names the target",C.termSmartItems("domain","x.com",{targetId:"t1",targetName:"web01"})[0].label,"Add to web01")
eq("without a target the add row is off and says why",[ids(C.termSmartItems("ip","10.0.0.5",{}))[0],C.termSmartItems("ip","10.0.0.5",{})[0].title],["add_target(off)","Bind this tab to a project with a profile, or set a live target"])
eq("a CVE opens in Library",[ids(C.termSmartItems("cve","cve-2024-3094",{canCve:true})),C.termSmartItems("cve","cve-2024-3094",{canCve:true})[0].label],[["open_cve","copy","save_target","-","copy_last_job(off)"],"Open CVE-2024-3094 in Library"])
eq("a URL opens as a link",ids(C.termSmartItems("url","https://x.com",{canOpenUrl:true,hasLastJob:true})),["open_url","copy","save_target","-","copy_last_job"])
eq("a hash can be copied or saved",ids(C.termSmartItems("sha256","a".repeat(64),{hasLastJob:true})),["copy","save_target","-","copy_last_job"])
const jobTab=tabOf("s1",{buffer:"$ id\nuid=0(root)\n$ whoami\n\u001b[32mroot\u001b[0m   \n$ sleep 9\nrunning",jobHistory:[{jobId:"j1",command:"id",startIdx:0,endIdx:17},{jobId:"j2",command:"whoami",startIdx:17,endIdx:42},{jobId:"j3",command:"sleep 9",startIdx:42,endIdx:null}]})
eq("the last finished job is the one copied",[C.termSmartLastJob(jobTab).jobId,C.termSmartLastJobText(jobTab)],["j2","root"])
eq("a session with no finished job has nothing to copy",[C.termSmartLastJob(tabOf("s2")),C.termSmartLastJobText(tabOf("s2"))],[null,""])
await C.termSmartCopyLastJob(jobTab)
await flush()
eq("the copy holds the clean output of that job",[run.copied,run.toasts[run.toasts.length-1].text],[["root"],"Copied the output of the last job"])
await C.termSmartCopyLastJob(tabOf("s2"))
eq("an empty session says so",run.toasts[run.toasts.length-1],{text:"No finished job in this session yet",kind:"error",place:null})
const bound=tabOf("s1",{project:BINDING})
eq("a bound tab adds to its own profile",await C.termSmartTarget(bound),{id:"t1",name:"web01",source:"tab",projectUid:BINDING.uid})
eq("no live target lookup for a bound tab",run.named("search.live_target").length,0)
const liveRun=load({"search.live_target":{target_id:"t9",name:"Live box"}})
eq("an unbound tab adds to the live target",await liveRun.context.termSmartTarget(tabOf("s1")),{id:"t9",name:"Live box",source:"live",projectUid:""})
const noneRun=load({"search.live_target":{target_id:"",name:""}})
eq("no bound profile and no live target means no target",await noneRun.context.termSmartTarget(tabOf("s1")),null)
const gates=[]
const allow={gate:(texts,context,pathName)=>{gates.push({texts,context,pathName});return Promise.resolve(true)}}
const added=load({"profiles.ingest_preview":{plan_id:"p1",counts:{values_new:0,records_new:1,invalid:0},invalid:[]},"profiles.ingest_apply":{ok:true}},allow)
const target={id:"t1",name:"web01",source:"tab",projectUid:BINDING.uid}
eq("an allowed IP is added",await added.context.termSmartAddToTarget(bound,"hostport","10.0.0.5:22",target),true)
eq("the scope is checked for the host with the tab's project and target",gates,[{texts:["10.0.0.5"],context:{project_uid:BINDING.uid,target_id:"t1",path:"terminal"},pathName:"terminal"}])
eq("the add goes through the profile import preview and apply",added.calls.map((call)=>call.name),["profiles.ingest_preview","profiles.ingest_apply"])
eq("the preview gets the target and the batch",[added.named("profiles.ingest_preview")[0].args[0],added.named("profiles.ingest_preview")[0].args[1].records.hosts[0].match,added.named("profiles.ingest_apply")[0].args],["t1",{ipv4_addresses:"10.0.0.5"},["p1"]])
eq("the user is told where it went",added.toasts,[{text:"Added 10.0.0.5 to web01",kind:"",place:{kind:"target",id:"t1",name:"web01"}}])
const denied=load({"profiles.ingest_preview":{plan_id:"p1",counts:{records_new:1},invalid:[]}},{gate:()=>Promise.resolve(false)})
eq("an out of scope host is not added",await denied.context.termSmartAddToTarget(bound,"ip","8.8.8.8",target),false)
eq("nothing reaches the profile when the scope says no",[denied.calls.length,denied.toasts[0].kind],[0,"error"])
const known=load({"profiles.ingest_preview":{plan_id:"p2",counts:{values_new:0,records_new:0,invalid:0},invalid:[]}},allow)
eq("a value the profile already has is not added again",[await known.context.termSmartAddToTarget(bound,"domain","x.com",target),known.named("profiles.ingest_apply").length,known.toasts[0].text],[false,0,"x.com is already in web01"])
const invalid=load({"profiles.ingest_preview":{plan_id:"p3",counts:{invalid:1},invalid:[{value:"x",error:"Not a domain"}]}},allow)
eq("a value the profile refuses is not applied",[await invalid.context.termSmartAddToTarget(bound,"domain","x.com",target),invalid.named("profiles.ingest_apply").length,invalid.toasts[0].text],[false,0,"x.com was not added: Not a domain"])
const refused=load({"profiles.ingest_preview":new Error("This profile is archived. Unarchive it before you import into it.")},allow)
eq("a profile rule that refuses the import is shown",[await refused.context.termSmartAddToTarget(bound,"ip","10.0.0.5",target),refused.toasts[0].text],[false,"This profile is archived. Unarchive it before you import into it."])
const lone=load({},allow)
eq("no target means nothing is sent",[await lone.context.termSmartAddToTarget(bound,"ip","10.0.0.5",null),lone.calls.length],[false,0])
eq("an elevated session never adds to a target",[await lone.context.termSmartAddToTarget(tabOf("s3",{elevated:true}),"ip","10.0.0.5",target),lone.calls.length],[false,0])
eq("only hosts can be added",[await lone.context.termSmartAddToTarget(bound,"cve","CVE-2024-3094",target),lone.calls.length],[false,0])
const menuRun=load({"search.live_target":{target_id:"t9",name:"Live box"}})
const M=menuRun.context
M.T.tabs=[tabOf("s1")]
M.T.activeId="s1"
M.T.panes=[]
const anchor={dataset:{kind:"ip",value:"10.0.0.5"},closest:()=>null,getBoundingClientRect:()=>({left:5,bottom:9})}
const shown=await M.termSmartOpenMenu(anchor,"ip","10.0.0.5",{clientX:40,clientY:50})
eq("a click on an IP opens the menu at the pointer",[menuRun.menus.length,menuRun.menus[0].x,menuRun.menus[0].y,ids(shown)],[1,40,50,["add_target","copy","save_target","-","copy_last_job(off)"]])
eq("the menu names the live target",shown[0].label,"Add to Live box")
check("every row can run",shown.filter((item)=>!item.sep).every((item)=>typeof item.fn==="function"))
await M.termSmartOpenMenu(anchor,"cve","CVE-2024-3094",{clientX:1,clientY:2})
eq("a CVE click does not look up a target",menuRun.named("search.live_target").length,1)
const opened=[]
M.cveOpenDetail=(id)=>{opened.push(id);return Promise.resolve(null)}
await M.termSmartRun("open_cve",M.T.tabs[0],"cve","CVE-2024-3094",null,anchor)
eq("the CVE row opens the Intel lookup",opened,["CVE-2024-3094"])
await M.termSmartRun("open_url",M.T.tabs[0],"url","https://example.org/a).",null,anchor)
eq("the link row opens the link without the closing punctuation",menuRun.named("notes.open_url")[0].args,["https://example.org/a"])
await M.termSmartRun("copy",M.T.tabs[0],"ip","10.0.0.5",null,anchor)
await flush()
eq("the copy row copies the value",menuRun.copied,["10.0.0.5"])
const clicks=[]
M.termSmartOpenMenu=(el,kind,value)=>clicks.push([kind,value])
M.termHandleOutputClick({target:{closest:(selector)=>selector===".term-ioc"?anchor:null},stopPropagation(){}})
eq("the output click opens the smart menu",clicks,[["ip","10.0.0.5"]])
const base={hasSession:true,hasOutput:true,layout:"single",mode:"right",fontSize:12,closedCount:0}
const rowIds=(context)=>M.termCtxBuildItems(context).map((item)=>item.id).filter(Boolean)
check("the right-click menu offers the last job",rowIds(Object.assign({hasLastJob:true},base)).indexOf("copy_last_job")===2)
check("the last job row is off when there is none",M.termCtxBuildItems(Object.assign({hasLastJob:false},base)).find((item)=>item.id==="copy_last_job").disabled===true)
check("full terminal tabs have no job to copy",rowIds(Object.assign({hasLastJob:true,emulator:true},base)).indexOf("copy_last_job")===-1)
const addRow=M.termCtxBuildItems(Object.assign({target:"10.0.0.5",targetKind:"ip",canAddTarget:true},base)).find((item)=>item.id==="add_target")
eq("a right-click on an IP offers the add",[addRow.label,addRow.kind,addRow.value],["Add 10.0.0.5 to the target","ip","10.0.0.5"])
check("a right-click on a CVE or with no session to add from has no add row",rowIds(Object.assign({target:"CVE-2024-3094",targetKind:"cve",canAddTarget:true},base)).indexOf("add_target")===-1&&rowIds(Object.assign({target:"10.0.0.5",targetKind:"ip",canAddTarget:false},base)).indexOf("add_target")===-1)
check("the menu context never offers the add for an elevated tab",/canAddTarget:typeof termSmartAddFromMenu==="function"&&!!tab&&!tab\.elevated/.test(MENU))
check("css marks error words and the kinds of value",/\.term-err-word\{[^}]*color:var\(--danger\)/.test(CSS)&&/\.term-ioc\[data-kind="cve"\]\{/.test(CSS)&&/\.term-ioc\[data-kind="ip"\]/.test(CSS))
console.log("terminal_smart_output: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
