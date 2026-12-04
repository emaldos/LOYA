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
check("export has no script and links only to its own symbols",!/<script|<foreignObject/i.test(svg)&&(svg.match(/href="[^"]*"/g)||[]).every((link)=>/^href="#hg-icon-[a-z]+"$/.test(link)))
check("icons differ per kind",new Set(["host","service","credential","finding","segment","domain","cluster"].map((kind)=>HostGraphLayout.ICONS[kind].body)).size===7)
check("steps text numbers the steps",HostGraphLayout.stepsText({steps:[{text:"a found on b"},{text:"a works on c"}]})==="1. a found on b\n2. a works on c")
check("label text keeps the 32 character truncation",HostGraphLayout.labelText("x".repeat(40))==="x".repeat(31)+"..."&&HostGraphLayout.labelText("short")==="short"&&HostGraphLayout.labelText(null)==="")
check("estimated label width grows with text and font",HostGraphLayout.estimateTextWidth("web01.demo.example.com",11)>HostGraphLayout.estimateTextWidth("web01",11)&&HostGraphLayout.estimateTextWidth("WWW",11)>HostGraphLayout.estimateTextWidth("iii",11)&&Math.abs(HostGraphLayout.estimateTextWidth("abc",22)-2*HostGraphLayout.estimateTextWidth("abc",11))<1e-9)
check("label priority puts owned hosts, hosts, findings by severity, credentials, segments, domains in order",[{kind:"host",owned:true},{kind:"host"},{kind:"finding",severity:"critical"},{kind:"finding",severity:"low"},{kind:"credential"},{kind:"segment"},{kind:"domain"}].map(HostGraphLayout.labelPriority).every((value,position,all)=>position===0||value>all[position-1]))
function overlapping(placed){
const boxes=Object.values(placed).filter((spot)=>!spot.hidden).map((spot)=>spot.box)
for(let first=0;first<boxes.length;first++)for(let second=first+1;second<boxes.length;second++){const a=boxes[first],b=boxes[second];if(a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom)return true}
return false
}
const crowdNodes=[{id:"d:1",kind:"domain"},{id:"s:1",kind:"segment"},{id:"c:1",kind:"credential"},{id:"f:low",kind:"finding",severity:"low"},{id:"f:crit",kind:"finding",severity:"critical"},{id:"h:2",kind:"host"},{id:"h:1",kind:"host",owned:true}]
const crowd=crowdNodes.map((node,position)=>({id:node.id,x:position*0.5,y:0,radius:HostGraphLayout.labelRadius(node),width:90,priority:HostGraphLayout.labelPriority(node)}))
const crowdPlaced=HostGraphLayout.placeLabels(crowd,{fontSize:11})
const crowdShown=crowdNodes.map((node)=>node.id).filter((id)=>!crowdPlaced[id].hidden)
check("crowded labels never overlap",!overlapping(crowdPlaced))
check("crowded labels keep the highest priority ones",crowdShown.sort().join(",")==="f:crit,f:low,h:1,h:2"&&crowdPlaced["h:1"].place==="below")
check("labels that do not fit are hidden, lowest priority first",crowdPlaced["d:1"].hidden&&crowdPlaced["s:1"].hidden&&crowdPlaced["c:1"].hidden)
const hovered=HostGraphLayout.placeLabels(crowd,{fontSize:11,forced:["d:1"]})
check("a hidden label shows on hover or select",crowdPlaced["d:1"].hidden&&!hovered["d:1"].hidden&&!overlapping(hovered))
const selected=HostGraphLayout.placeLabels(crowd,{fontSize:11,forced:["s:1",null]})
check("a selected label takes its spot and others make room",!selected["s:1"].hidden&&!overlapping(selected)&&Object.values(selected).filter((spot)=>!spot.hidden).length===4)
const apart=HostGraphLayout.placeLabels([{id:"a",x:0,y:0,radius:7,text:"alpha"},{id:"b",x:400,y:0,radius:7,text:"beta"}],{fontSize:11})
check("labels with room stay below their node",apart.a.place==="below"&&apart.b.place==="below"&&apart.a.anchor==="middle"&&apart.a.y>7)
const pair=HostGraphLayout.placeLabels([{id:"top",x:0,y:0,radius:7,width:100,priority:1},{id:"under",x:0,y:22,radius:7,width:100,priority:10}],{fontSize:11})
check("a label moves around its node before it hides",!pair.top.hidden&&!pair.under.hidden&&pair.under.place!=="above"&&!overlapping(pair))
const kinds=["host","finding","credential","segment","domain","service"]
const bigItems=big.nodes.map((node,position)=>{const kind=kinds[position%kinds.length];const shaped={kind,severity:["critical","high","medium","low","info"][position%5],owned:position%17===0};return {id:node.id,x:bigLayout[node.id][0]*0.4,y:bigLayout[node.id][1]*0.4,radius:HostGraphLayout.labelRadius(shaped),text:HostGraphLayout.labelText("Label for node number "+position+" on the network"),priority:HostGraphLayout.labelPriority(shaped)}})
const placeStarted=process.hrtime.bigint()
const bigPlaced=HostGraphLayout.placeLabels(bigItems,{fontSize:11})
const placeElapsed=Number(process.hrtime.bigint()-placeStarted)/1e6
const bigShown=Object.values(bigPlaced).filter((spot)=>!spot.hidden).length
check("2000 labels are placed in under 200 ms ("+placeElapsed.toFixed(1)+" ms, "+bigShown+" shown)",placeElapsed<200&&Object.keys(bigPlaced).length===2000&&bigShown>0)
check("2000 placed labels never overlap",!overlapping(bigPlaced))
const tiers=Array.from(new Set(bigItems.map((item)=>item.priority))).sort((left,right)=>left-right)
check("lower priority labels never push out higher priority ones",tiers.every((tier)=>{
const prefix=HostGraphLayout.placeLabels(bigItems.filter((item)=>item.priority<=tier),{fontSize:11,obstacles:bigItems})
return Object.keys(prefix).every((id)=>prefix[id].hidden===bigPlaced[id].hidden&&prefix[id].place===bigPlaced[id].place)
}))
check("dense graph shows owned hosts first and domains last",bigItems.filter((item)=>item.priority===0&&!bigPlaced[item.id].hidden).length>bigItems.filter((item)=>item.priority===40&&!bigPlaced[item.id].hidden).length)
const crowdSvg=HostGraphLayout.exportSvg({nodes:crowdNodes.map((node)=>Object.assign({label:"Label "+node.id},node)),edges:[],positions:Object.fromEntries(crowd.map((item)=>[item.id,[item.x,item.y]]))})
check("export draws only labels that fit",(crowdSvg.match(/<text /g)||[]).length===1+crowdShown.length)
const longLabel="Username enumeration on the customer login portal page"
const framed=HostGraphLayout.exportSvg({nodes:[{id:"f:1",kind:"finding",label:longLabel},{id:"h:1",kind:"host",label:"a"}],edges:[],positions:{"f:1":[0,0],"h:1":[0,200]}})
const framedWidth=Number(/width="([0-9.]+)"/.exec(framed)[1])
check("export frame is wide enough for the labels, not just the nodes",framedWidth>=HostGraphLayout.estimateTextWidth(longLabel,11)+2*32)
console.log(failed?"FAIL "+failed+" of "+(passed+failed):"ok "+passed+" checks")
process.exit(failed?1:0)
