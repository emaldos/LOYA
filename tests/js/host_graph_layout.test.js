const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const {HostGraphLayout}=require(path.join(ROOT,"UI","js","components","host-graph-layout.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
function graphOf(count,seed){
const nodes=[],edges=[]
for(let index=0;index<count;index++){
nodes.push({id:"h:ip:10.0."+Math.floor(index/250)+"."+(index%250+1),kind:"host",label:"host"+index})
if(index>0)edges.push({source:nodes[index].id,target:nodes[Math.floor((index*seed)%index)].id,kind:"works_on"})
}
return {nodes,edges}
}
const small=graphOf(60,7)
const first=HostGraphLayout.run(small.nodes,small.edges)
const second=HostGraphLayout.run(small.nodes.slice().reverse(),small.edges.slice().reverse())
check("same input gives the same layout",JSON.stringify(first)===JSON.stringify(HostGraphLayout.run(small.nodes,small.edges)))
check("node order does not change the layout",JSON.stringify(first)===JSON.stringify(second))
check("every node has a finite position",small.nodes.every((node)=>first[node.id]&&isFinite(first[node.id][0])&&isFinite(first[node.id][1])))
const distinct=new Set(Object.values(first).map((point)=>point.join(",")))
check("nodes do not collapse into one point",distinct.size===small.nodes.length)
const layout=HostGraphLayout.create(small.nodes,small.edges)
let frames=0
while(!layout.step(7))frames++
check("stepping in frames ends with the same layout",JSON.stringify(layout.positions())===JSON.stringify(first)&&frames>0)
check("iterations are bounded",layout.done===layout.total&&layout.total<=300&&HostGraphLayout.iterationsFor(2000)<layout.total)
const pinned=HostGraphLayout.run(small.nodes,small.edges,{pinned:{[small.nodes[3].id]:[500,-250]}})
check("pinned node keeps its place",pinned[small.nodes[3].id][0]===500&&pinned[small.nodes[3].id][1]===-250)
const big=graphOf(2000,13)
const started=Date.now()
const bigLayout=HostGraphLayout.run(big.nodes,big.edges)
const elapsed=Date.now()-started
check("2000 nodes lay out in bounded time ("+elapsed+" ms)",elapsed<8000&&Object.keys(bigLayout).length===2000)
const box=HostGraphLayout.bounds(bigLayout)
check("2000 node layout stays compact",box.width<40000&&box.height<40000&&box.width>100)
const near=HostGraphLayout.neighbours([{source:"a",target:"b"},{source:"a",target:"c"},{source:"d",target:"a"}])
check("neighbours are both ways",near.get("a").size===3&&near.get("b").has("a"))
const positions={a:[0,0],b:[100,5],c:[-100,0],d:[0,80],e:[30,-90]}
check("arrow right picks the node to the right",HostGraphLayout.pick("a","right",positions,["b","c","d","e"])==="b")
check("arrow left picks the node to the left",HostGraphLayout.pick("a","left",positions,["b","c","d","e"])==="c")
check("arrow down picks the node below",HostGraphLayout.pick("a","down",positions,["b","c","d","e"])==="d")
check("arrow up picks the node above",HostGraphLayout.pick("a","up",positions,["b","c","d","e"])==="e")
check("no node in that direction gives null",HostGraphLayout.pick("a","up",positions,["b","c","d"])===null)
const graph={nodes:[{id:"h:1",kind:"host"},{id:"f:1",kind:"finding",severity:"low"},{id:"f:2",kind:"finding",severity:"critical"},{id:"c:1",kind:"credential"}],edges:[{source:"f:1",target:"h:1"},{source:"f:2",target:"h:1"},{source:"c:1",target:"h:1"}]}
const filtered=HostGraphLayout.visible(graph,{kinds:["host","finding"],minSeverity:"high"})
check("filter by kind and severity",filtered.nodes.map((node)=>node.id).join(",")==="h:1,f:2"&&filtered.edges.length===1)
const fitted=HostGraphLayout.fit({minX:-100,minY:-50,width:200,height:100},800,600,40)
check("fit centres the box",Math.abs(fitted.x-400)<1e-6&&Math.abs(fitted.y-300)<1e-6&&fitted.scale>0)
const svg=HostGraphLayout.exportSvg({title:"Acme <graph>",nodes:[{id:"h:1",kind:"host",label:"web<01>",owned:true},{id:"c:1",kind:"credential",label:"admin\" onload=\"x"}],edges:[{source:"c:1",target:"h:1",kind:"works_on",admin:true}],positions:{"h:1":[0,0],"c:1":[100,40]},palette:{background:"#101010",text:"url(javascript:alert(1))",host:"#3b82f6"}})
check("export is a standalone svg",svg.indexOf("<svg xmlns=\"http://www.w3.org/2000/svg\"")===0&&svg.endsWith("</svg>"))
check("export escapes labels",svg.indexOf("web&lt;01&gt;")>0&&svg.indexOf("Acme &lt;graph&gt;")>0&&svg.indexOf("admin&quot; onload")>0&&svg.indexOf("<01>")<0)
check("export ignores unsafe colours",svg.indexOf("javascript")<0&&svg.indexOf("#101010")>0)
check("export has no script or links",!/<script|href=|<foreignObject/i.test(svg))
check("shapes differ per kind",new Set(["host","service","credential","finding","segment","domain","cluster"].map((kind)=>HostGraphLayout.shapePath(kind,12))).size===7)
check("steps text numbers the steps",HostGraphLayout.stepsText({steps:[{text:"a found on b"},{text:"a works on c"}]})==="1. a found on b\n2. a works on c")
console.log(failed?"FAIL "+failed+" of "+(passed+failed):"ok "+passed+" checks")
process.exit(failed?1:0)
