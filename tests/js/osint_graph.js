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
eq("options: defaults",G.ogcOptions({}),{include_derived:true,max_nodes:600})
eq("options: type filter, focus and depth are clamped",G.ogcOptions({type:"people",focus:ref(1),depth:99,maxNodes:999999,hideDerived:true}),{include_derived:false,max_nodes:5000,types:["person"],focus:ref(1),depth:6})
eq("options: expand wins over focus and unknown types are not sent",G.ogcOptions({type:"satellite",expand:ref(2),focus:ref(1)}),{include_derived:true,max_nodes:600,expand:ref(2)})
eq("options: credential is not a graph type of the service",G.ogcOptions({type:"credential"}).types,undefined)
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
eq("cluster: the service flag or the size asks for groups",[G.ogcShouldCluster(bigGraph),G.ogcShouldCluster(graph),G.ogcShouldCluster(graph,601)],[true,false,true])
const grouped=G.ogcClusterize(bigGraph.nodes,bigGraph.edges,{})
eq("cluster: big types fold into one node each, small types and the root stay",grouped.nodes.map((item)=>item.id).sort(),["cluster:domain","cluster:person","rec:hosts:r_000000000000","rec:hosts:r_000000000001","rec:hosts:r_000000000002","tgt:t1"])
const domainGroup=grouped.nodes.find((item)=>item.id==="cluster:domain"),personGroup=grouped.nodes.find((item)=>item.id==="cluster:person")
eq("cluster: a group knows its size and label",[domainGroup.count,domainGroup.text,domainGroup.cluster,personGroup.review],[300,"300 Domains",true,true])
eq("cluster: links between groups are bundled with a count",grouped.edges.map((edge)=>[edge.source,edge.target,edge.count,edge.origin]).sort(),[["cluster:person","cluster:domain",40,"cluster"],["cluster:person","tgt:t1",40,"cluster"],["tgt:t1","cluster:domain",300,"cluster"]].sort())
check("cluster: a group is bigger than a single node",G.ogcRadius(domainGroup)>G.ogcRadius(bigGraph.nodes[1])&&G.ogcRadius(domainGroup)<=34)
const opened=G.ogcClusterize(bigGraph.nodes,bigGraph.edges,{open:new Set(["person"]),keep:new Set(["rec:domains:r_000000000005"])})
eq("cluster: an opened type and kept nodes stay single",[opened.nodes.filter((item)=>item.type==="person"&&!item.cluster).length,opened.nodes.some((item)=>item.id==="rec:domains:r_000000000005"),opened.nodes.find((item)=>item.id==="cluster:domain").count],[40,true,299])
eq("cluster: nothing to fold leaves the graph alone",G.ogcClusterize(graph.nodes,graph.edges,{}).clustered,false)
eq("cluster: ids",[G.ogcClusterId("person"),G.ogcClusterType("cluster:person"),G.ogcClusterType(ref(1))],["cluster:person","person",""])
const extra=G.ogcNormalize({root:"tgt:t1",nodes:[{id:ref(1),type:"person",label:"Jane Example"},{id:ref(5),type:"person",label:"New Person"}],edges:[{from:ref(1),to:ref(5),relation:"related_to",origin:"stored",id:44},{id:1,from:ref(1),to:"tgt:t1",relation:"works_for",origin:"structural"}]},null,false)
const base=G.ogcNormalize(raw,byRef,false)
eq("merge: only new nodes and links are added",[G.ogcMerge(base,extra),base.nodes.length,base.edges.length],[1,6,7])
eq("merge: merging again adds nothing",[G.ogcMerge(base,extra),base.nodes.length,base.edges.length],[0,6,7])
const kinds=C.OSC_TYPES.map((type)=>type.id)
check("kinds: every entity type has a shape",kinds.every((type)=>Object.prototype.hasOwnProperty.call(G.OGC_KINDS,type)),kinds.filter((type)=>!G.OGC_KINDS[type]).join(","))
eq("kinds: the shapes of the design",["organization","person","email","account","username","phone","domain","host","asn","certificate","document","image","breach","finding"].map((type)=>G.ogcKind(type).shape),["square","circle","rounded","hexagon","pill","circle","diamond","circle","octagon","shield","page","folded","triangle","star"])
eq("kinds: an unknown type is drawn as other",G.ogcKind("satellite"),G.OGC_KINDS.other)
eq("kinds: an inherited name is not a kind",G.ogcKind("constructor"),G.OGC_KINDS.other)
eq("shape: polygons have the right corner counts",["hexagon","octagon","diamond","triangle","star","shield","page","folded"].map((shape)=>G.ogcShape(shape,10).points.length),[6,8,4,3,10,5,4,5])
eq("shape: circle, pill and square",[G.ogcShape("circle",10),G.ogcShape("pill",10).kind,G.ogcShape("square",10).width,G.ogcShape("nonsense",10).kind],[{kind:"circle",radius:10},"round",18,"circle"])
check("shape: every point is a finite number",Object.keys(G.OGC_KINDS).every((type)=>{const shape=G.ogcShapeOf({type});return shape.kind!=="polygon"||shape.points.every((point)=>isFinite(point[0])&&isFinite(point[1]))}))
check("shape: reach covers the outline",G.ogcReach({type:"username"})>=14&&G.ogcReach({type:"person"})===12&&G.ogcReach({type:"finding"})>14)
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
eq("path: every relation picked sends no filter",[G.ogcRelations(C.OSC_RELATIONS),G.ogcRelations(["works_for","nonsense","has_email"]),G.ogcRelations([])],[[],["works_for","has_email"],[]])
eq("describe: a node in words, masked",G.ogcDescribe(node(ref(2)),{pinned:true}),"Person J. S., confidence unrated, needs review, 4 links, pinned")
eq("describe: the root and loot",G.ogcDescribe(node("tgt:t1")),"Organization Example Corp, the profile itself, confidence unrated, 2 credentials in Loot, 2 links")
eq("describe: a group",G.ogcDescribe(domainGroup),"Group of 300 Domains. Press Enter to open the group.")
eq("describe: a link in words, masked",G.ogcEdgeText(graph.edges[0],names),"J. E. works for Example Corp. From the profile, confidence high")
eq("describe: a derived link names its rule",G.ogcEdgeText(twins[0],names),"J. E. related to J. S.. Derived (same email domain)")
check("describe: a hostile note stays plain text",G.ogcEdgeText(graph.edges[2],names).endsWith(HOSTILE))
eq("legend: types in the order of the view with counts",G.ogcLegend(graph.nodes).map((entry)=>[entry.type,entry.count]),[["organization",1],["person",2],["email",1],["domain",1]])
eq("legend: a group counts its members",G.ogcLegend(grouped.nodes).find((entry)=>entry.type==="domain").count,300)
eq("notice: truncated, grouped and not storable",G.ogcNotice(Object.assign({},bigGraph,{storable:false}),grouped).map((note)=>note.id),["truncated","cluster","layout"])
eq("notice: a small graph has none, a focused part of a big one is not called cut off",[G.ogcNotice(graph,{clustered:false}),graph.total>graph.nodes.length],[[],true])
eq("labels: fewer labels when zoomed out",[G.ogcLabelBudget(0.2,900),G.ogcLabelBudget(0.5,900),G.ogcLabelBudget(0.8,900),G.ogcLabelBudget(1.5,900),G.ogcLabelBudget(1.5,12)],[0,40,160,420,12])
eq("labels: link labels hide when zoomed out or crowded",[G.ogcEdgeLabelsShown(1,100),G.ogcEdgeLabelsShown(0.6,100),G.ogcEdgeLabelsShown(1.2,900)],[true,false,false])
check("labels: the root comes first, then people, then the rest",G.ogcLabelPriority(node("tgt:t1"))<G.ogcLabelPriority(node(ref(1)))&&G.ogcLabelPriority(node(ref(1)))<G.ogcLabelPriority(node("rec:domains:r_000000000009")))
check("labels: long labels are cut",G.ogcLabelText({text:"x".repeat(80)}).length<=30&&G.ogcLabelText({text:"x".repeat(80)}).endsWith("..."))
const zoomed=G.ogcZoomAt({x:0,y:0,scale:1},2,100,50)
eq("zoom: the point under the cursor stays put",[zoomed.scale,G.ogcToWorld(zoomed,100,50),G.ogcToWorld({x:0,y:0,scale:1},100,50)],[2,[100,50],[100,50]])
eq("zoom: clamped",[G.ogcZoomAt({x:0,y:0,scale:1},1000,0,0).scale,G.ogcZoomAt({x:0,y:0,scale:1},0.0001,0,0).scale],[4,0.05])
eq("zoom: world and screen are inverse",G.ogcToScreen({x:10,y:20,scale:2},G.ogcToWorld({x:10,y:20,scale:2},110,220)),[110,220])
const shelf={a:[0,0],b:[200,0],c:[900,900],d:[-700,300],e:[5,5]}
const shelved=G.ogcShelve([{id:"a",degree:2},{id:"b",degree:1},{id:"c",degree:0},{id:"d",degree:0},{id:"e",degree:0}],shelf,{e:[5,5]},64)
eq("shelve: unlinked nodes line up under the linked ones, pinned ones stay",[shelved,shelf.c,shelf.d,shelf.e,shelf.a],[2,[68,81.8],[132,81.8],[5,5],[0,0]])
eq("shelve: the root and an all linked graph are left alone",[G.ogcShelve([{id:"a",degree:0,root:true},{id:"b",degree:1}],{a:[1,1],b:[2,2]},null,64),G.ogcShelve([],{},null,64)],[0,0])
const started=Date.now()
const heavy={root:"tgt:t1",nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp"}],edges:[]}
for(let index=0;index<599;index++){heavy.nodes.push({id:"rec:domains:r_"+String(index).padStart(12,"0"),type:["domain","host","person","email"][index%4],label:"n"+index});heavy.edges.push({from:index%7?"rec:domains:r_"+String(Math.floor(index/7)).padStart(12,"0"):"tgt:t1",to:"rec:domains:r_"+String(index).padStart(12,"0"),relation:"related_to",origin:"structural"})}
const heavyGraph=G.ogcNormalize(heavy,null,false)
const layout=HostGraphLayout.create(heavyGraph.nodes,heavyGraph.edges,{pinned:{"tgt:t1":[0,0]}})
layout.step(Infinity)
const places=layout.positions()
check("layout: 600 nodes are placed by the shared host graph layout",Object.keys(places).length===600&&Object.keys(places).every((id)=>isFinite(places[id][0])&&isFinite(places[id][1]))&&places["tgt:t1"][0]===0)
for(let round=0;round<200;round++){G.ogcHitNode(heavyGraph.nodes,places,round*3,round*2,3);G.ogcHitEdge(heavyGraph.edges,places,null,round*3,round*2,5)}
check("layout: placing 600 nodes and 200 hover checks stay fast",Date.now()-started<4000,String(Date.now()-started)+" ms")
const viewSource=read("UI","js","components","osint-graph.js"),coreSource=read("UI","js","components","osint-graph-core.js")
;["innerHTML","outerHTML","insertAdjacentHTML","document.write","eval(","new Function","http://","https://","fetch(","XMLHttpRequest","localStorage"].forEach((word)=>check("source: the graph never uses "+word,viewSource.indexOf(word)<0&&coreSource.indexOf(word)<0))
check("source: the graph registers itself as the graph pane",/registerPane\("graph"/.test(viewSource))
check("source: only custom properties are set as inline style",(viewSource.match(/\.style\.[a-zA-Z]+/g)||[]).every((use)=>use===".style.setProperty")&&(viewSource.match(/setProperty\("([^"]+)"/g)||[]).every((use)=>use.indexOf('"--osg-')>0))
check("source: the layout is saved through the bridge",/layout_save/.test(viewSource)&&/"paths"/.test(viewSource)&&/"graph"/.test(viewSource))
const css=read("UI","css","pages","osint.css")
check("css: every kind has an ink rule",Object.keys(G.OGC_KINDS).filter((kind)=>kind!=="cluster").every((kind)=>css.indexOf(".osg-ink-"+kind+"{")>=0),Object.keys(G.OGC_KINDS).filter((kind)=>css.indexOf(".osg-ink-"+kind+"{")<0).join(","))
check("css: one rule per line and no blank lines in the graph and timeline rules",css.split("\n").filter((line)=>/^\.(osg|otl|icon-osg)/.test(line)).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&css.indexOf("\n\n")<0)
const flagged=G.ogcNormalize({root:"tgt:t1",nodes:[{id:"tgt:t1",type:"organization",label:"Example Corp"},{id:ref(7),type:"person",label:"Jane Example"},{id:ref(8),type:"person",label:"John Sample",personal:true},{id:ref(9),type:"domain",label:"Mail Example",personal:"yes"}],edges:[{id:1,from:ref(7),to:"tgt:t1",relation:"works_for",origin:"structural"},{id:2,from:ref(8),to:"tgt:t1",relation:"related_to",origin:"derived"},{id:3,from:ref(9),to:"tgt:t1",relation:"related_to",origin:"stored"}],expand:{ref:"tgt:t1",offset:50,count:3,total:120,next_offset:53}},null,false)
eq("personal: only the flag of the service masks a node, the type alone does not",flagged.nodes.map((item)=>[item.personal,item.text]),[[false,"Example Corp"],[false,"Jane Example"],[true,"J. S."],[false,"Mail Example"]])
eq("expand: the paging of the service is kept",flagged.expand,{ref:"tgt:t1",offset:50,count:3,total:120,next:53})
eq("expand: the last page has no next offset and a plain graph has no paging",[G.ogcNormalize({nodes:[],edges:[],expand:{ref:"tgt:t1",offset:100,count:20,total:120,next_offset:null}},null,false).expand.next,G.ogcNormalize({nodes:[],edges:[]},null,false).expand],[0,undefined])
eq("expand: the offset goes to the service only past the first page",[G.ogcOptions({expand:ref(1)}).expand_offset,G.ogcOptions({expand:ref(1),expandOffset:50}).expand_offset,G.ogcOptions({expand:ref(1),expandOffset:-3}).expand_offset,G.ogcOptions({focus:ref(1),expandOffset:50}).expand_offset],[undefined,50,undefined,undefined])
eq("origins: a filter keeps only the links of those origins",[G.ogcVisible(flagged,{origins:["stored"]}).edges.map((edge)=>edge.origin),G.ogcVisible(flagged,{origins:[]}).edges.length,G.ogcVisible(flagged,{origins:["derived","structural"],hideDerived:true}).edges.map((edge)=>edge.origin)],[["stored"],3,["structural"]])
const graphSource=read("UI","js","components","osint-graph.js")
check("source: expand pages with the offset the service gave and paths follow the derived switch",/expandOffset:ogv\.expandOffsets\.next\[ref\]\|\|0/.test(graphSource)&&/ogv\.expandOffsets\.next\[ref\]=paging\.next/.test(graphSource)&&/ogcRelations\(Array\.from\(path\.relations\)\),ogv\.settings\.hideDerived!==true\]/.test(graphSource)&&!/info\.personal/.test(read("UI","js","components","osint-graph-core.js")))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
