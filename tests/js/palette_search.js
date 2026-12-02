const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","palette.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
function sandbox(){
const calls=[]
const elements={paletteInput:{value:"acme"},toolsSearch:{value:"",dispatchEvent:(event)=>calls.push(["toolsSearch input",event.type])},paletteOverlay:{classList:{add(){},remove(){}}}}
const context={calls,console,Promise,setTimeout,clearTimeout,Set,Event:function(type){this.type=type},
document:{getElementById:(id)=>elements[id]||null,addEventListener(){}},
bridgeCall:(name,args)=>{calls.push(["bridge",name,args]);return Promise.resolve([])},
goToPage:(page)=>{calls.push(["page",page]);return Promise.resolve()},
notesOpen:(id)=>calls.push(["note",id]),
cmdsOpenCommand:(id,src)=>calls.push(["command",id,src]),
tgtRevealTarget:(id)=>{calls.push(["target",id]);return Promise.resolve()},
profilesOpenFormFor:(id,options)=>{calls.push(["record",id,options.section]);return Promise.resolve()},
projectsSelect:(id,tab)=>{calls.push(["project",id,tab]);return Promise.resolve()},
loyaOpenChain:(id)=>{calls.push(["chain",id]);return Promise.resolve()},
tgtSwitchTab:(tab)=>calls.push(["tab",tab]),
tgtLootRefresh:()=>Promise.resolve(calls.push(["loot refresh"])),
tgtLootShowItem:(id)=>calls.push(["loot",id]),
showToast(){}}
const report={id:7,sections:[{id:3,kind:"custom"},{id:4,kind:"findings"}]}
context.window={Reporting:{open:(id)=>{calls.push(["report",id]);return Promise.resolve()},current:()=>report,openEntry:(key)=>{calls.push(["entry",key]);return Promise.resolve()}}}
context.Reporting=context.window.Reporting
context.rpgS={findings:{openFinding:(id)=>calls.push(["finding",id])}}
vm.createContext(context)
vm.runInContext(SOURCE,context)
return context
}
const flush=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function main(){
const context=sandbox()
const kinds=["note","command","target","record","project","report","finding","chain","tool","loot"]
eq("every search kind has a label",kinds.map((kind)=>context.paletteKindLabel(kind)),["Note","Command","Profile","Record","Project","Report","Finding","Chain","Tool","Loot"])
check("every search kind has its own icon",kinds.every((kind)=>context.paletteKindIcon(kind)!=="icon-star")&&new Set(kinds.map((kind)=>context.paletteKindIcon(kind))).size===kinds.length)
eq("an unknown kind is an action",[context.paletteKindLabel("other"),context.paletteKindIcon("other")],["Action","icon-star"])
const actions=[{id:"tool-launch-b_nmap",label:"Launch Nmap",__action:true},{id:"nav-tools",label:"Go to Tools",__action:true}]
const rows=[{kind:"tool",id:"b_nmap",title:"Nmap"},{kind:"tool",id:"b_ffuf",title:"ffuf"},{kind:"project",id:1,title:"Acme"}]
eq("a tool that already has a Launch action is not listed twice",context.paletteMergeResults(actions,rows).map((row)=>row.id),["tool-launch-b_nmap","nav-tools","b_ffuf",1])
const items=[{kind:"note",id:1},{kind:"command",id:2,src:"Commands"},{kind:"target",id:"t1"},{kind:"record",id:"t1",section:"hosts",record_id:"r_1"},{kind:"project",id:5},{kind:"report",id:7},{kind:"finding",id:9,report_id:7},{kind:"chain",id:11},{kind:"tool",id:"b_ffuf",title:"ffuf"},{kind:"loot",id:13}]
for(const item of items){context.paletteOpenResult(item);await flush();await flush();await flush()}
const seen=context.calls.filter((call)=>call[0]!=="bridge")
const has=(...wanted)=>seen.some((call)=>JSON.stringify(call)===JSON.stringify(wanted))
check("a note opens in Notes",has("page","notes")&&has("note",1))
check("a command opens in Commands",has("page","commands")&&has("command",2,"Commands"))
check("a profile is revealed on Targets",has("target","t1"))
check("a record opens its profile at its section",has("record","t1","hosts"))
check("a project opens on its overview",has("page","projects")&&has("project",5,"overview"))
check("a report opens in Reporting",has("report",7))
check("a finding opens its report on the findings section",has("entry","sec:4")&&has("finding",9))
check("a chain opens in Chains",has("chain",11))
check("a tool filters the Tools page by its name",has("page","tools")&&has("toolsSearch input","input"))
check("a loot item opens the Loot tab and shows the row",has("tab","loot")&&has("loot refresh")&&has("loot",13))
check("every result records the query",context.calls.filter((call)=>call[0]==="bridge"&&call[1]==="search.record_recent_query").length===items.length)
check("the empty text names the new kinds",/profiles, projects, reports, chains, tools/.test(vm.runInContext("PALETTE_EMPTY_TEXT",context)))
check("the palette source has no em or en dash",!/[\u2013\u2014]/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+error.stack);process.exit(1)})
