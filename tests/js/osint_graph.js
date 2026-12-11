const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const C=require(path.join(ROOT,"UI","js","pages","osint_core.js"))
const G=require(path.join(ROOT,"UI","js","components","osint-graph-core.js"))
const {HostGraphLayout}=require(path.join(ROOT,"UI","js","components","host-graph-layout.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const HOSTILE='<img src=x onerror="alert(1)">'
const ref=(number)=>"rec:employees:r_"+String(number).padStart(12,"0")
const raw={root:"tgt:t1",total_nodes:9,counts:{person:2,domain:1,subdomain:1,nonsense:"x"},truncated:false,cluster:false,layout:{key:"osint:w:t1",storable:true,pins:{[ref(1)]:[10.04,-20.06],"tgt:t1":[0,0],"bad id":[1,2],[ref(2)]:[1,"x"],[ref(3)]:[1e9,0],[ref(4)]:[true,1]}},
nodes:[
{id:"tgt:t1",type:"organization",label:"Example Corp",confidence:"unrated",review:false,sources:["manual"],loot:2},
{id:ref(1),type:"person",label:"Jane Example",confidence:"high",review:false,sources:["theharvester"],personal:true},
{id:ref(2),type:"employee",label:"John Sample",confidence:"nonsense",review:true,sources:[],personal:true},
{id:"val:company.business_emails:v_000000000001",type:"email",label:"info@example.com",confidence:"confirmed",personal:true},
{id:"rec:domains:r_000000000009",type:"domain",label:HOSTILE},
{id:ref(1),type:"person",label:"duplicate"},
{id:"",type:"person",label:"no id"},
{id:"cluster:person",type:"person",label:"spoofed group"},
null,"text"
],
edges:[
{id:1,from:ref(1),to:"tgt:t1",relation:"works_for",origin:"structural",label:"works for",confidence:"high"},
{id:1,from:ref(2),to:"tgt:t1",relation:"works_for",origin:"structural",label:"works for"},
{from:ref(1),to:"val:company.business_emails:v_000000000001",relation:"has_email",origin:"stored",note:HOSTILE},
{from:ref(1),to:ref(2),relation:"related_to",origin:"derived",rule:"same_email_domain"},
{from:ref(1),to:ref(2),relation:"related_to",origin:"derived",rule:"same_email_domain"},
{from:ref(1),to:ref(1),relation:"same_as",origin:"stored"},
{from:ref(1),to:"rec:gone:r_000000000000",relation:"mentions",origin:"stored"},
{from:ref(2),to:"rec:domains:r_000000000009",relation:"mentions",origin:"weird"},
null
]}
const byRef=new Map(C.oscNormalizeView({entities:[{ref:ref(1),type:"person",label:"Jane Example"},{ref:"rec:domains:r_000000000009",type:"domain",label:HOSTILE,personal:true}]}).entities.map((entity)=>[entity.ref,entity]))
const graph=G.ogcNormalize(raw,byRef,false)
const node=(id)=>graph.nodes.find((item)=>item.id===id)
eq("normalize: bad, duplicate and spoofed cluster nodes are dropped",graph.nodes.map((item)=>item.id),["tgt:t1",ref(1),ref(2),"val:company.business_emails:v_000000000001","rec:domains:r_000000000009"])
eq("normalize: type aliases and unknown confidence",[node(ref(2)).type,node(ref(2)).confidence,node(ref(2)).review],["person","unrated",true])
eq("normalize: self loops and edges to missing nodes are dropped",graph.edges.length,6)
check("normalize: every edge id is unique",new Set(graph.edges.map((edge)=>edge.id)).size===graph.edges.length,JSON.stringify(graph.edges.map((edge)=>edge.id)))
eq("normalize: unknown origin falls back to stored",graph.edges[graph.edges.length-1].origin,"stored")
eq("normalize: the root is marked and loot kept",[node("tgt:t1").root,node("tgt:t1").loot,node(ref(1)).root],[true,2,false])
eq("normalize: degree counts every link",[node(ref(1)).degree,node("tgt:t1").degree],[4,2])
eq("normalize: total and counts",[graph.total,graph.counts],[9,{person:2,domain:2}])
eq("masking: personal labels are masked by default",[node(ref(1)).text,node(ref(2)).text,node("val:company.business_emails:v_000000000001").text,node("tgt:t1").text],["J. E.","J. S.","i***@example.com","Example Corp"])
check("masking: the view's personal flag wins for a known entity",node("rec:domains:r_000000000009").text!==HOSTILE&&node("rec:domains:r_000000000009").label===HOSTILE,node("rec:domains:r_000000000009").text)
G.ogcRelabel(graph,byRef,true)
eq("masking: reveal shows the full labels",[node(ref(1)).text,node("val:company.business_emails:v_000000000001").text],["Jane Example","info@example.com"])
G.ogcRelabel(graph,byRef,false)
eq("masking: masking again hides them",node(ref(1)).text,"J. E.")
eq("masking: a value the backend already masked is left alone",G.ogcDisplay({id:"x",type:"email",label:"j***@example.com",masked:true},null,false),"j***@example.com")
eq("masking: an empty label falls back to the type",G.ogcDisplay({id:"x",type:"domain",label:""},null,false),"Domain")
eq("pins: only clean refs with finite numbers survive",graph.pins,{[ref(1)]:[10,-20.1],"tgt:t1":[0,0]})
eq("pins: unknown ids can be filtered",G.ogcCleanPins({[ref(1)]:[1,2],[ref(7)]:[3,4]},new Set([ref(1)])),{[ref(1)]:[1,2]})
eq("pins: nothing and junk give an empty map",[G.ogcCleanPins(null),G.ogcCleanPins("x"),G.ogcCleanPins({[ref(1)]:[1]}),G.ogcCleanPins({[ref(1)]:[null,1]})],[{},{},{},{}])
const many={};for(let index=0;index<G.OGC_PINS_MAX+50;index++)many[ref(index)]=[index,index]
eq("pins: capped",Object.keys(G.ogcCleanPins(many)).length,G.OGC_PINS_MAX)
eq("pins: equality",[G.ogcPinsEqual({a:[1,2]},{a:[1,2]}),G.ogcPinsEqual({a:[1,2]},{a:[1,3]}),G.ogcPinsEqual({a:[1,2]},{}),G.ogcPinsEqual(null,{})],[true,false,false,true])
eq("normalize: nothing at all gives a safe empty graph",[G.ogcNormalize(null).nodes,G.ogcNormalize("x").edges,G.ogcNormalize({}).storable,G.ogcNormalize({layout:{storable:false}}).storable,G.ogcNormalize({root:"tgt:zz"}).root],[[],[],true,false,""])
eq("request: masked by default, the cap is clamped",[G.ogcRequest({}),G.ogcRequest({reveal:true,maxNodes:999999}),G.ogcRequest({reveal:"yes",maxNodes:-4})],[{reveal:false,max_nodes:600},{reveal:true,max_nodes:5000},{reveal:false,max_nodes:1}])
const visible=G.ogcVisible(graph,{hideDerived:true})
eq("visible: derived links can be hidden",[visible.nodes.length,visible.edges.length,visible.edges.some((edge)=>edge.origin==="derived")],[5,4,false])
const narrowed=G.ogcVisible(graph,{allowed:new Set([ref(1)])})
eq("visible: view filters hide nodes but never the root",narrowed.nodes.map((item)=>item.id),["tgt:t1",ref(1)])
eq("visible: edges to hidden nodes go too",narrowed.edges.length,1)
eq("visible: path nodes are kept through a filter",G.ogcVisible(graph,{allowed:new Set(),keep:new Set([ref(2)])}).nodes.map((item)=>item.id),["tgt:t1",ref(2)])
const bends=G.ogcBends(graph.edges)
const twins=graph.edges.filter((edge)=>edge.origin==="derived")
eq("bends: parallel links bend apart, single links stay straight",[bends[twins[0].id],bends[twins[1].id],bends[graph.edges[0].id]],[-0.5,0.5,0])
eq("bends: the control point of a straight link is its middle",G.ogcControl([0,0],[10,0],0),[5,0])
eq("bends: a bent link moves off the line",G.ogcControl([0,0],[10,0],1,20),[5,20])
const big={root:"tgt:t1",cluster:true,total_nodes:900,truncated:true,nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp"}],edges:[]}
for(let index=0;index<300;index++){big.nodes.push({id:"rec:domains:r_"+String(index).padStart(12,"0"),type:"domain",label:"h"+index+".example.com"});big.edges.push({from:"tgt:t1",to:"rec:domains:r_"+String(index).padStart(12,"0"),relation:"owns_domain",origin:"structural"})}
for(let index=0;index<40;index++){big.nodes.push({id:ref(index),type:"person",label:"Person "+index,review:index===3});big.edges.push({from:ref(index),to:"tgt:t1",relation:"works_for",origin:"structural"});big.edges.push({from:ref(index),to:"rec:domains:r_"+String(index).padStart(12,"0"),relation:"mentions",origin:"stored"})}
for(let index=0;index<3;index++)big.nodes.push({id:"rec:hosts:r_"+String(index).padStart(12,"0"),type:"host",label:"192.0.2."+index})
const bigGraph=G.ogcNormalize(big,null,false)
eq("fold: only large types of a large graph fold by themselves, and a choice wins",[Array.from(G.ogcFoldTypes(bigGraph.nodes)).sort(),Array.from(G.ogcFoldTypes(graph.nodes)),Array.from(G.ogcFoldTypes(bigGraph.nodes,new Map([["domain",false],["host",true]]))).sort(),Array.from(G.ogcFoldTypes(graph.nodes,new Map([["person",true],["email",true]])))],[["domain"],[],["host"],["person"]])
const grouped=G.ogcClusterize(bigGraph.nodes,bigGraph.edges,{fold:new Set(["domain","person"])})
eq("cluster: big types fold into one node each, small types and the root stay",grouped.nodes.map((item)=>item.id).sort(),["cluster:domain","cluster:person","rec:hosts:r_000000000000","rec:hosts:r_000000000001","rec:hosts:r_000000000002","tgt:t1"])
const domainGroup=grouped.nodes.find((item)=>item.id==="cluster:domain"),personGroup=grouped.nodes.find((item)=>item.id==="cluster:person")
eq("cluster: a group knows its size and label",[domainGroup.count,domainGroup.text,domainGroup.cluster,personGroup.review],[300,"300 Domains",true,true])
eq("cluster: links between groups are bundled with a count",grouped.edges.map((edge)=>[edge.source,edge.target,edge.count,edge.origin]).sort(),[["cluster:person","cluster:domain",40,"cluster"],["cluster:person","tgt:t1",40,"cluster"],["tgt:t1","cluster:domain",300,"cluster"]].sort())
check("cluster: a group is bigger than a single node",G.ogcRadius(domainGroup)>G.ogcRadius(bigGraph.nodes[1])&&G.ogcRadius(domainGroup)<=40)
const opened=G.ogcClusterize(bigGraph.nodes,bigGraph.edges,{fold:new Set(["domain"]),keep:new Set(["rec:domains:r_000000000005"])})
eq("cluster: an opened type and kept nodes stay single",[opened.nodes.filter((item)=>item.type==="person"&&!item.cluster).length,opened.nodes.some((item)=>item.id==="rec:domains:r_000000000005"),opened.nodes.find((item)=>item.id==="cluster:domain").count],[40,true,299])
eq("cluster: nothing to fold leaves the graph alone",G.ogcClusterize(graph.nodes,graph.edges,{}).clustered,false)
eq("cluster: ids",[G.ogcClusterId("person"),G.ogcClusterType("cluster:person"),G.ogcClusterType(ref(1))],["cluster:person","person",""])
const kinds=C.OSC_TYPES.map((type)=>type.id)
check("kinds: every entity type has a shape",kinds.every((type)=>Object.prototype.hasOwnProperty.call(G.OGC_KINDS,type)),kinds.filter((type)=>!G.OGC_KINDS[type]).join(","))
eq("kinds: one calm shape, the type is told by icon and color",Array.from(new Set(Object.keys(G.OGC_KINDS).filter((type)=>type!=="cluster").map((type)=>G.ogcKind(type).shape))),["circle"])
check("kinds: every kind has a fallback glyph and the host data types are known",Object.keys(G.OGC_KINDS).every((type)=>G.OGC_KINDS[type].glyph.length>10)&&["service","segment","credential","finding"].every((type)=>Object.prototype.hasOwnProperty.call(G.OGC_KINDS,type)&&C.OSC_TYPES.some((entry)=>entry.id===type)))
eq("kinds: an unknown type is drawn as other",G.ogcKind("satellite"),G.OGC_KINDS.other)
eq("kinds: an inherited name is not a kind",G.ogcKind("constructor"),G.OGC_KINDS.other)
eq("shape: circles, a group has a second ring",[G.ogcShape("circle",10),G.ogcShape("cluster",20),G.ogcShape("nonsense",0)],[{kind:"circle",radius:10},{kind:"circle",radius:20,rings:2},{kind:"circle",radius:10}])
check("shape: every radius is a finite number",Object.keys(G.OGC_KINDS).every((type)=>isFinite(G.ogcReach({type}))&&G.ogcReach({type})>=10))
check("shape: the profile itself is the biggest single node",G.ogcReach({type:"person",root:true})===G.OGC_ROOT_RADIUS&&G.ogcReach({type:"person"})===14&&G.ogcReach({type:"service"})<G.ogcReach({type:"host"}))
const positions={a:[0,0],b:[100,0],c:[100,100]}
const hitNodes=[{id:"a",type:"person"},{id:"b",type:"domain"},{id:"c",type:"host"}]
eq("hit: a point on a node finds it, a far point finds nothing",[G.ogcHitNode(hitNodes,positions,3,4,0).id,G.ogcHitNode(hitNodes,positions,50,50,0),G.ogcHitNode(hitNodes,positions,100,113,3).id],["a",null,"c"])
const hitEdges=[{id:"e1",source:"a",target:"b"},{id:"e2",source:"b",target:"c"}]
eq("hit: a point near a link finds it",[G.ogcHitEdge(hitEdges,positions,{},50,3,5).id,G.ogcHitEdge(hitEdges,positions,{},103,50,5).id,G.ogcHitEdge(hitEdges,positions,{},50,50,5)],["e1","e2",null])
eq("hit: distance to a segment clamps at its ends",[G.ogcSegmentDistance(-3,4,[0,0],[10,0]),G.ogcSegmentDistance(5,2,[0,0],[10,0]),G.ogcSegmentDistance(1,1,[0,0],[0,0])].map((value)=>Math.round(value*100)/100),[5,2,1.41])
const found=G.ogcPath({status:"found",hops:2,paths:[{refs:[ref(1),"tgt:t1",ref(2)],edges:["1","2"]},{refs:[ref(1),ref(2)],edges:["3"]},{refs:[]},null],nodes:[{id:ref(1)}]})
eq("path: found",[found.status,found.tone,found.paths.length,found.hops,found.message],["found","ok",2,2,"2 connections found, 2 hops."])
eq("path: no match and limit reached use the old idea's words",[G.ogcPath({status:"no_match",paths:[]}).message,G.ogcPath({status:"limit_reached",paths:[]}).tone,G.ogcPath({status:"limit_reached"}).status],["No connection found within the hop limit.","warn","limit_reached"])
eq("path: junk and a found answer without paths count as no match",[G.ogcPath(null).status,G.ogcPath({status:HOSTILE}).status,G.ogcPath({status:"found",paths:[]}).status,G.ogcPath({status:"constructor"}).status],["no_match","no_match","no_match","no_match"])
eq("path: the same start and end",G.ogcPath({status:"found",paths:[{refs:[ref(1)],edges:[]}]}).message,"Start and end are the same entity.")
const marks=G.ogcPathMarks(found.paths[0])
eq("path: marks hold the nodes and the steps in both directions",[Array.from(marks.nodes).length,marks.steps.length,marks.pairs.has(G.ogcPairKey("tgt:t1",ref(1))),marks.pairs.has(G.ogcPairKey(ref(1),"tgt:t1")),marks.pairs.has(G.ogcPairKey(ref(1),ref(2)))],[3,2,true,true,false])
eq("path: no path gives empty marks",[G.ogcPathMarks(null).nodes.size,G.ogcPathMarks({}).steps.length],[0,0])
const names=new Map(graph.nodes.map((item)=>[item.id,item]))
eq("path: the trail uses masked labels and hides unknown entities",G.ogcPathText({refs:[ref(1),"tgt:t1","rec:gone:r_000000000000"]},names),"J. E. > Example Corp > Hidden entity")
eq("path: every relation picked sends no filter",[G.ogcRelations(C.OSC_RELATIONS),G.ogcRelations(["works_for","nonsense","has_email"]),G.ogcRelations([]),G.ogcRelations(["works_on"],["works_on","affects"]),G.ogcRelations(["works_on","affects"],["works_on","affects"])],[[],["works_for","has_email"],[],["works_on"],[]])
const walk=G.ogcFindPaths(graph,"val:company.business_emails:v_000000000001",ref(2),4,[],true)
eq("path: found on the loaded graph, shortest first, both directions",[walk.status,walk.hops,walk.paths.map((item)=>item.refs.length),walk.paths[0].refs[0],walk.paths[0].refs[2],walk.paths[0].edges.length],["found",2,[3],"val:company.business_emails:v_000000000001",ref(2),2])
eq("path: hop limit, link types and the derived switch are honored",[G.ogcFindPaths(graph,"val:company.business_emails:v_000000000001",ref(2),1,[],true).status,G.ogcFindPaths(graph,ref(1),ref(2),4,["works_for"],true).hops,G.ogcFindPaths(graph,ref(1),ref(2),4,[],true).hops,G.ogcFindPaths(graph,ref(1),ref(2),4,[],false).hops,G.ogcFindPaths(graph,ref(1),ref(2),4,["has_email"],true).status],["no_match",2,1,2,"no_match"])
eq("path: the same node, unknown nodes and the answer shape",[G.ogcFindPaths(graph,ref(1),ref(1),4).paths[0].refs,G.ogcFindPaths(graph,ref(1),"rec:gone:r_000000000000",4).status,G.ogcPath(walk).message],[[ref(1)],"no_match","1 connection found, 2 hops."])
eq("path: link types offered are the ones in the graph, host links after the OSINT ones",[G.ogcRelationsOf(graph),G.ogcRelationsOf({edges:[{relation:"works_on"},{relation:"has_email"},{relation:"zzz"}]}),G.ogcRelationLabel("works_on"),G.ogcRelationLabel("runs_service"),G.ogcRelationLabel("has_email")],[["works_for","has_email","mentions","related_to"],["has_email","works_on","zzz"],"works on","runs","has email"])
eq("describe: a node in words, masked",G.ogcDescribe(node(ref(2)),{pinned:true}),"Person J. S., confidence unrated, needs review, 4 links, pinned")
eq("describe: the root and loot",G.ogcDescribe(node("tgt:t1")),"Organization Example Corp, the profile itself, confidence unrated, 2 credentials in Loot, 2 links")
eq("describe: a group",G.ogcDescribe(domainGroup),"Group of 300 Domains. Press Enter to open the group.")
eq("describe: a link in words, masked",G.ogcEdgeText(graph.edges[0],names),"J. E. works for Example Corp. From the profile, confidence high")
eq("describe: a derived link names its rule",G.ogcEdgeText(twins[0],names),"J. E. related to J. S.. Derived (same email domain)")
check("describe: a hostile note stays plain text",G.ogcEdgeText(graph.edges[2],names).endsWith(HOSTILE))
eq("notice: truncated, folded and a failed host part",G.ogcNotice(Object.assign({},bigGraph,{warning:"That workspace does not exist."}),grouped).map((note)=>note.id),["truncated","cluster","warning"])
eq("notice: a small graph has none, a focused part of a big one is not called cut off",[G.ogcNotice(graph,{clustered:false}),graph.total>graph.nodes.length],[[],true])
eq("labels: fewer labels when zoomed out",[G.ogcLabelBudget(0.2,900),G.ogcLabelBudget(0.5,900),G.ogcLabelBudget(0.8,900),G.ogcLabelBudget(1.5,900),G.ogcLabelBudget(1.5,12)],[0,36,140,420,12])
check("labels: the root comes first, then people, then the rest",G.ogcLabelPriority(node("tgt:t1"))<G.ogcLabelPriority(node(ref(1)))&&G.ogcLabelPriority(node(ref(1)))<G.ogcLabelPriority(node("rec:domains:r_000000000009")))
const zoomed=G.ogcZoomAt({x:0,y:0,scale:1},2,100,50)
eq("zoom: the point under the cursor stays put",[zoomed.scale,G.ogcToWorld(zoomed,100,50),G.ogcToWorld({x:0,y:0,scale:1},100,50)],[2,[100,50],[100,50]])
eq("zoom: clamped",[G.ogcZoomAt({x:0,y:0,scale:1},1000,0,0).scale,G.ogcZoomAt({x:0,y:0,scale:1},0.0001,0,0).scale],[4,0.05])
eq("zoom: world and screen are inverse",G.ogcToScreen({x:10,y:20,scale:2},G.ogcToWorld({x:10,y:20,scale:2},110,220)),[110,220])
const started=Date.now()
const heavy={root:"tgt:t1",nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp"}],edges:[]}
for(let index=0;index<599;index++){heavy.nodes.push({id:"rec:domains:r_"+String(index).padStart(12,"0"),type:["domain","host","person","email"][index%4],label:"n"+index});heavy.edges.push({from:index%7?"rec:domains:r_"+String(Math.floor(index/7)).padStart(12,"0"):"tgt:t1",to:"rec:domains:r_"+String(index).padStart(12,"0"),relation:"related_to",origin:"structural"})}
const heavyGraph=G.ogcNormalize(heavy,null,false)
const placed=G.ogcGroupLayout(heavyGraph.nodes,{aspect:1.6})
const places=placed.positions
const boxes=placed.groups
const apart=(first,second)=>Math.abs(first.x-second.x)>=first.halfWidth+second.halfWidth+G.OGC_GROUP_GAP-1||Math.abs(first.y-second.y)>=first.halfHeight+second.halfHeight+G.OGC_GROUP_GAP-1
check("layout: 600 nodes are placed in one group per type around the profile",Object.keys(places).length===600&&Object.keys(places).every((id)=>isFinite(places[id][0])&&isFinite(places[id][1]))&&places["tgt:t1"][0]===0&&places["tgt:t1"][1]===0&&boxes.map((group)=>group.type).join()==="person,email,domain,host"&&boxes.reduce((sum,group)=>sum+group.count,0)===599)
check("layout: groups never overlap each other or the profile",boxes.every((group,position)=>boxes.slice(position+1).every((other)=>apart(group,other))&&(Math.abs(group.x)>=group.halfWidth+G.OGC_ROOT_HALF_WIDTH-1||Math.abs(group.y)>=group.halfHeight+G.OGC_ROOT_HALF_HEIGHT-1)))
check("layout: the room under the profile holds its label and a group title, so the two never meet",G.OGC_ROOT_HALF_HEIGHT>=G.OGC_ROOT_RADIUS+44+22&&G.OGC_ROOT_HALF_WIDTH>G.OGC_ROOT_CLEARANCE&&/ogvClearOfTitles\(textX-half,textY-12,textX\+half,textY\+4\)/.test(read("UI","js","components","osint-graph.js"))&&/OGC_ROOT_HALF_WIDTH\*2\*ogv\.view\.scale/.test(read("UI","js","components","osint-graph.js")))
check("layout: every node sits inside its group and no two nodes share a place",boxes.every((group)=>group.members.every((id)=>Math.abs(places[id][0]-group.x)<=group.halfWidth&&Math.abs(places[id][1]-group.y)<=group.halfHeight))&&new Set(Object.keys(places).map((id)=>places[id].join())).size===600)
eq("layout: the same input gives the same picture, a pin wins, the shape follows the window",[JSON.stringify(G.ogcGroupLayout(heavyGraph.nodes,{aspect:1.6}).positions)===JSON.stringify(places),G.ogcGroupLayout(heavyGraph.nodes,{aspect:1.6,pins:{"rec:domains:r_000000000003":[9,8],"rec:gone:r_000000000000":[1,1]}}).positions["rec:domains:r_000000000003"],G.ogcGroupLayout(graph.nodes,{aspect:3}).groups.length,G.ogcGroupLayout([],{}).groups],[true,[9,8],3,[]])
const slots=G.ogcBlobSlots(7,1.6)
eq("layout: slots keep the label room between neighbours",[slots.length,G.ogcBlobSlots(1),G.ogcBlobSlots(0),slots.every((slot,position)=>slots.every((other,index)=>index===position||Math.abs(slot[0]-other[0])>=G.OGC_CELL_X-1||Math.abs(slot[1]-other[1])>=G.OGC_CELL_Y-1))],[7,[[0,0]],[],true])
const folded=G.ogcGroupLayout(grouped.nodes,{aspect:1.6}).groups
eq("layout: a folded group is one bubble that knows its size",folded.filter((group)=>group.folded).map((group)=>[group.type,group.count,group.members.length]),[["person",40,1],["domain",300,1]])
eq("layout: a group title is hit above its box only",[G.ogcHitGroup(boxes,boxes[0].x-boxes[0].halfWidth+20,boxes[0].y-boxes[0].halfHeight-8,1).type,G.ogcHitGroup(boxes,boxes[0].x,boxes[0].y,1),G.ogcGroupTitle({label:"Hosts",count:7})],["person",null,"Hosts  7"])
for(let round=0;round<200;round++){G.ogcHitNode(heavyGraph.nodes,places,round*3,round*2,3);G.ogcHitEdge(heavyGraph.edges,places,null,round*3,round*2,5)}
check("layout: placing 600 nodes and 200 hover checks stay fast",Date.now()-started<4000,String(Date.now()-started)+" ms")
const viewSource=read("UI","js","components","osint-graph.js"),coreSource=read("UI","js","components","osint-graph-core.js")
;["innerHTML","outerHTML","insertAdjacentHTML","document.write","eval(","new Function","http://","https://","fetch(","XMLHttpRequest","localStorage"].forEach((word)=>check("source: the graph never uses "+word,viewSource.indexOf(word)<0&&coreSource.indexOf(word)<0))
check("source: the graph registers itself as the graph pane",/registerPane\("graph"/.test(viewSource))
check("source: only custom properties are set as inline style",(viewSource.match(/\.style\.[a-zA-Z]+/g)||[]).every((use)=>use===".style.setProperty")&&(viewSource.match(/setProperty\("([^"]+)"/g)||[]).every((use)=>use.indexOf('"--osg-')>0))
check("source: pins are saved through the bridge, paths are found on the loaded graph, nothing is fetched by the pane",/"layout_save"/.test(viewSource)&&/ogcFindPaths\(ogv\.graph,path\.start,path\.end,path\.hops/.test(viewSource)&&!/context\.call\("(graph|paths|target_graph)"/.test(viewSource))
check("source: icons are the local type icons, tinted on the canvas",/const OGV_ICON_BASE="\.\.\/\.\.\/Assets\/icons\/osint\/"/.test(viewSource)&&/image\.src=OGV_ICON_BASE\+name\+"\.svg"/.test(viewSource)&&C.OSC_TYPES.every((type)=>fs.existsSync(path.join(ROOT,"Assets","icons","osint",type.icon+".svg"))))
const css=read("UI","css","pages","osint.css")
check("css: every kind has an ink rule",Object.keys(G.OGC_KINDS).filter((kind)=>kind!=="cluster").every((kind)=>css.indexOf(".osg-ink-"+kind+"{")>=0),Object.keys(G.OGC_KINDS).filter((kind)=>css.indexOf(".osg-ink-"+kind+"{")<0).join(","))
check("css: one rule per line and no blank lines in the graph and timeline rules",css.split("\n").filter((line)=>/^\.(osg|otl|icon-osg)/.test(line)).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&css.indexOf("\n\n")<0)
const flagged=G.ogcNormalize({root:"tgt:t1",nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp"},{id:ref(7),type:"person",label:"Jane Example"},{id:ref(8),type:"person",label:"John Sample",personal:true},{id:ref(9),type:"domain",label:"Mail Example",personal:"yes"}],edges:[{id:1,from:ref(7),to:"tgt:t1",relation:"works_for",origin:"structural"},{id:2,from:ref(8),to:"tgt:t1",relation:"related_to",origin:"derived"},{id:3,from:ref(9),to:"tgt:t1",relation:"related_to",origin:"stored"}]},null,false)
eq("personal: only the flag of the service masks a node, the type alone does not",flagged.nodes.map((item)=>[item.personal,item.text]),[[false,"Example Corp"],[false,"Jane Example"],[true,"J. S."],[false,"Mail Example"]])
eq("origins: a filter keeps only the links of those origins",[G.ogcVisible(flagged,{origins:["stored"]}).edges.map((edge)=>edge.origin),G.ogcVisible(flagged,{origins:[]}).edges.length,G.ogcVisible(flagged,{origins:["derived","structural"],hideDerived:true}).edges.map((edge)=>edge.origin)],[["stored"],3,["structural"]])
const graphSource=read("UI","js","components","osint-graph.js")
check("source: no helper of the graph shares a name with another script of the page",(()=>{const names=(text)=>Array.from(text.matchAll(/^function ([A-Za-z0-9_]+)\(/gm)).map((match)=>match[1]);const mine=new Set(names(coreSource).concat(names(graphSource)));return ["osint_glue_core.js","osint_glue.js","osint_core.js","osint_view.js","osint_table.js","osint_detail.js","osint_timeline_core.js","osint_timeline.js"].every((name)=>names(read("UI","js","pages",name)).every((other)=>!mine.has(other)))})())
const mergedRaw={root:"tgt:t1",total_nodes:7,nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp",origin:"osint"},{id:"rec:hosts:r_000000000001",type:"host",label:"192.0.2.10",origin:"both",detail:{kind:"host",owned:true,admin:true,service_count:2,finding_count:1,severity:"high",ips:["192.0.2.10"],names:[HOSTILE],junk:{a:1}}},{id:"loot:7",type:"credential",label:"a***",origin:"host",personal:true,masked:true,sources:["loot"],detail:{kind:"credential",loot_kind:"Password",verified:true,loot_id:7}},{id:"hg:s:0123456789ab",type:"service",label:"443/tcp https",origin:"host",detail:{kind:"service",port:443,protocol:"tcp",status:"open",sub:"nginx"}},{id:"hg:g:0123456789ab",type:"segment",label:"DMZ",origin:"host",detail:{kind:"segment",cidrs:["192.0.2.0/24"]}},{id:"fnd:report:3",type:"finding",label:HOSTILE,origin:"host",detail:{kind:"finding",severity:"critical",status:"open",source:"report"}},{id:"loot:7",type:"credential",label:"twice",origin:"host"}],edges:[{id:"works_on|loot:7|rec:hosts:r_000000000001",from:"loot:7",to:"rec:hosts:r_000000000001",relation:"works_on",origin:"host",label:"works on as admin",admin:true,note:"smb 445"},{id:"has_service|a|b",from:"rec:hosts:r_000000000001",to:"hg:s:0123456789ab",relation:"runs_service",origin:"host",label:"runs"},{from:"fnd:report:3",to:"rec:hosts:r_000000000001",relation:"affects",origin:"host",label:"affects"},{from:"tgt:t1",to:"rec:hosts:r_000000000001",relation:"related_to",origin:"structural"}]}
const mergedGraph=G.ogcNormalize(mergedRaw,null,false)
const mergedNode=(id)=>mergedGraph.nodes.find((item)=>item.id===id)
eq("merged: host data joins the graph with its own link origin",[mergedGraph.nodes.length,mergedGraph.edges.map((edge)=>edge.origin),mergedGraph.edges[0].admin,mergedGraph.edges[0].label,mergedNode("loot:7").part,mergedNode("rec:hosts:r_000000000001").part,mergedNode("tgt:t1").part],[6,["host","host","host","structural"],true,"works on as admin","host","both","osint"])
eq("merged: owned hosts, severity and a masked credential",[mergedNode("rec:hosts:r_000000000001").owned,mergedNode("rec:hosts:r_000000000001").severity,mergedNode("fnd:report:3").severity,mergedNode("loot:7").text,mergedNode("fnd:report:3").text===HOSTILE,mergedNode("rec:hosts:r_000000000001").detail.junk],[true,"high","critical","a***",true,undefined])
eq("merged: facts for the tooltip",[G.ogcFacts(mergedNode("rec:hosts:r_000000000001"),{pinned:true}),G.ogcFacts(mergedNode("loot:7")),G.ogcFacts({cluster:true})],[["Unrated confidence","owned, admin access","high severity","2 services","1 finding","4 links","pinned"],["1 link"],["Click to open the group"]])
const extras=G.ogcExtraEntities(mergedRaw,new Map([["tgt:t1",{}],["rec:hosts:r_000000000001",{}]]))
eq("merged: items the OSINT view does not hold become table rows once",extras.map((entity)=>[entity.ref,entity.type,entity.extra,entity.personal,entity.masked]),[["loot:7","credential",true,true,true],["hg:s:0123456789ab","service",true,false,false],["hg:g:0123456789ab","segment",true,false,false],["fnd:report:3","finding",true,false,false]])
eq("merged: rows carry plain fields for the table and the drawer",[extras[0].fields,extras[1].fields,extras[2].fields,extras[3].fields,extras[0].sources],[{kind:"Password",verified:"Yes"},{product:"nginx",status:"open",port:"443/tcp"},{ranges:["192.0.2.0/24"]},{severity:"critical",status:"open",source:"Report"},["loot"]])
eq("merged: a host known to both sides keeps its OSINT row and gains the host facts",[Array.from(G.ogcHostDetails(mergedRaw).keys()),G.ogcHostDetails(mergedRaw).get("rec:hosts:r_000000000001").owned,G.ogcExtraEntities(null).length,G.ogcDetail("x"),G.ogcDetail({owned:"yes",port:true,ips:"192.0.2.1"})],[["rec:hosts:r_000000000001"],true,0,null,{ips:["192.0.2.1"]}])
eq("merged: services can be hidden, neighbours are found, kept nodes stay",[G.ogcVisible(mergedGraph,{hideServices:true}).nodes.some((item)=>item.type==="service"),G.ogcVisible(mergedGraph,{hideServices:true}).edges.length,G.ogcVisible(mergedGraph,{hideServices:true,keep:new Set(["hg:s:0123456789ab"])}).nodes.length,Array.from(G.ogcNeighbours(mergedGraph.edges,"rec:hosts:r_000000000001")).sort(),G.ogcNeighbours(mergedGraph.edges,"").size],[false,3,6,["fnd:report:3","hg:s:0123456789ab","loot:7","tgt:t1"],0])
eq("merged: a path crosses loot, hosts and the profile",[G.ogcFindPaths(mergedGraph,"loot:7","tgt:t1",4,[],true).paths[0].refs,G.ogcFindPaths(mergedGraph,"loot:7","hg:s:0123456789ab",4,["works_on"],true).status],[["loot:7","rec:hosts:r_000000000001","tgt:t1"],"no_match"])
check("source: hover lights the neighbours, search dims the rest, a click opens the shared drawer",/const near=ogcNeighbours\(ogv\.shown\.edges,center\)/.test(graphSource)&&/matches\.has\(id\)\|\|id===rootId\?1:0\.24/.test(graphSource)&&/context\.openDetail\(id\)/.test(graphSource)&&/findNext:ogvFindNext/.test(graphSource)&&!/info\.personal/.test(read("UI","js","components","osint-graph-core.js")))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
