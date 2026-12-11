const path=require("path")
const ROOT=path.join(__dirname,"..","..")
global.LoyaExtensions=require(path.join(ROOT,"UI","js","components","extension-points.js")).LoyaExtensions
global.HostGraphLayout=require(path.join(ROOT,"UI","js","components","host-graph-layout.js")).HostGraphLayout
const {HostGraph}=require(path.join(ROOT,"UI","js","components","host-graph.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const dataView=LoyaExtensions.list("targets.workspace_views").find((spec)=>spec.id==="graph")
const profileView=LoyaExtensions.list("targets.profile_views").find((spec)=>spec.id==="graph")
const projectTab=LoyaExtensions.list("projects.tabs").find((spec)=>spec.id==="graph")
check("registered as a workspace view named Graph",!!dataView&&dataView.label==="Graph"&&dataView.icon==="network"&&typeof dataView.mount==="function")
check("registered as a per profile view named Graph with a count",!!profileView&&profileView.label==="Graph"&&profileView.order===40&&typeof profileView.mount==="function"&&typeof profileView.count==="function"&&profileView.count({target_id:"t1"})===null)
const refresh=()=>{}
check("target context carries the workspace, the target and the count hook only",JSON.stringify(HostGraph.targetContext({workspace_id:"ws1",target_id:"t1",target_name:"dc01",secret:"x",refreshCounts:refresh}))==='{"workspace_id":"ws1","target_id":"t1","target_name":"dc01"}'&&HostGraph.targetContext({refreshCounts:refresh}).refreshCounts===refresh&&HostGraph.targetContext(null).target_id==="")
const graphSource=require("fs").readFileSync(path.join(ROOT,"UI","js","components","host-graph.js"),"utf8")
check("the target id goes to the server in the scope",graphSource.includes("if(state.context.target_id)wanted.target_id=String(state.context.target_id)")&&graphSource.includes("Nothing to draw for this target yet"))
check("registered as a project tab named Graph",!!projectTab&&projectTab.label==="Graph"&&projectTab.icon==="icon-network"&&typeof projectTab.mount==="function")
const context=HostGraph.projectContext({uid:"pj_0123456789abcdef",workspace_id:"default",name:"Acme",secret:"x"})
check("project context carries uid, workspace and name only",JSON.stringify(context)==='{"project_uid":"pj_0123456789abcdef","workspace_id":"default","project_name":"Acme"}')
check("workspace context",HostGraph.workspaceContext({workspace_id:"ws1"}).workspace_id==="ws1"&&HostGraph.workspaceContext(null).workspace_id==="")
check("mount without a container is a no op",typeof HostGraph.mount(null,{})==="function")
check("register again keeps one entry",HostGraph.register()&&LoyaExtensions.list("projects.tabs").filter((spec)=>spec.id==="graph").length===1)
console.log(failed?"FAIL "+failed+" of "+(passed+failed):"ok "+passed+" checks")
process.exit(failed?1:0)
