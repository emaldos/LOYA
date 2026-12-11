const OGC_NODES_DEFAULT=600
const OGC_NODES_MAX=5000
const OGC_EDGES_MAX=20000
const OGC_CLUSTER_THRESHOLD=600
const OGC_CLUSTER_MEMBERS=8
const OGC_EXPAND_STEP=50
const OGC_HOPS_MAX=6
const OGC_DEPTH_MAX=6
const OGC_PINS_MAX=2000
const OGC_COORDINATE_MAX=1000000
const OGC_LABEL_LENGTH=28
const OGC_CLUSTER_PREFIX="cluster:"
const OGC_REF_PATTERN=/^(?:rec:[a-z_]{1,40}:r_[0-9a-f]{12}|val:[a-z_]{1,40}\.[a-z0-9_]{1,60}:v_[0-9a-f]{12}|tgt:[A-Za-z0-9_.-]{1,120}|loot:[0-9]{1,12}|ev:[A-Za-z0-9_.-]{1,80}|fnd:[A-Za-z0-9_.:-]{1,120}|note:[0-9]{1,12})$/
const OGC_KINDS={
organization:{shape:"square",radius:15,priority:0,glyph:"M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3"},
target:{shape:"square",radius:15,priority:0,glyph:"M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8"},
person:{shape:"circle",radius:12,priority:1,glyph:"M12 4a4 4 0 1 0 0 8a4 4 0 1 0 0-8M4 21a8 8 0 0 1 16 0"},
email:{shape:"rounded",radius:11,priority:3,glyph:"M3 6h18v12H3zM3 7l9 6l9-6"},
account:{shape:"hexagon",radius:12,priority:3,glyph:"M12 7a3 3 0 1 0 0 6a3 3 0 1 0 0-6M6.5 19a5.5 5.5 0 0 1 11 0"},
username:{shape:"pill",radius:10,priority:4,glyph:"M16 12a4 4 0 1 0-8 0a4 4 0 1 0 8 0v1.5a2.5 2.5 0 0 0 5 0V12a9 9 0 1 0-4 7.5"},
phone:{shape:"circle",radius:10,priority:4,glyph:"M6 3h3l2 5l-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3A15 15 0 0 1 3 6a3 3 0 0 1 3-3"},
domain:{shape:"diamond",radius:13,priority:2,glyph:"M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3a13 13 0 0 0 0 18a13 13 0 0 0 0-18"},
host:{shape:"circle",radius:11,priority:3,glyph:"M4 4h16v6H4zM4 14h16v6H4zM7 7h.01M7 17h.01"},
asn:{shape:"octagon",radius:12,priority:4,glyph:"M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6M12 3v6M12 15v6M3 12h6M15 12h6"},
certificate:{shape:"shield",radius:12,priority:5,glyph:"M7 11l4 4l6-7"},
document:{shape:"page",radius:12,priority:5,glyph:"M7 7h10M7 12h10M7 17h6"},
image:{shape:"folded",radius:12,priority:5,glyph:"M4 19l6-7l4 4l2-2l4 5M9 7h.01"},
breach:{shape:"triangle",radius:14,priority:1,glyph:"M12 8v7M12 19h.01"},
credential:{shape:"hexagon",radius:11,priority:4,glyph:"M8 11a4 4 0 1 0 0 8a4 4 0 1 0 0-8M11 13l9-9M16 8l3 3"},
finding:{shape:"star",radius:14,priority:1,glyph:""},
other:{shape:"circle",radius:9,priority:6,glyph:""},
cluster:{shape:"cluster",radius:20,priority:0,glyph:"M12 4l8 4l-8 4l-8-4zM4 12l8 4l8-4M4 16l8 4l8-4"}
}
const OGC_ORIGIN_STYLES={structural:{width:1,dash:[],alpha:0.5},stored:{width:1.8,dash:[],alpha:0.85},derived:{width:1.2,dash:[5,4],alpha:0.6},cluster:{width:1.4,dash:[2,3],alpha:0.55}}
const OGC_PATH_MESSAGES={found:"",no_match:"No connection found within the hop limit.",limit_reached:"The search stopped at its limit before it found a connection. Lower the hop limit or pick fewer relations."}
function ogcCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("../pages/osint_core.js")}
function ogcLayout(){return typeof HostGraphLayout!=="undefined"?HostGraphLayout:require("./host-graph-layout.js").HostGraphLayout}
function ogcText(value){return value===undefined||value===null?"":String(value)}
function ogcKind(type){return Object.prototype.hasOwnProperty.call(OGC_KINDS,type)?OGC_KINDS[type]:OGC_KINDS.other}
function ogcRadius(node){
if(node&&node.cluster)return Math.min(34,OGC_KINDS.cluster.radius+Math.sqrt(Number(node.count)||1)*0.9)
return ogcKind(node&&node.type).radius
}
function ogcRound(value){return Math.round(value*100)/100}
function ogcRegular(sides,radius,turn){
const points=[]
for(let side=0;side<sides;side++){const angle=turn+side*Math.PI*2/sides;points.push([ogcRound(Math.cos(angle)*radius),ogcRound(Math.sin(angle)*radius)])}
return points
}
function ogcShape(shape,radius){
const size=Number(radius)||10
if(shape==="circle")return {kind:"circle",radius:size}
if(shape==="cluster")return {kind:"circle",radius:size,rings:2}
if(shape==="square")return {kind:"round",width:size*1.8,height:size*1.8,corner:size*0.2}
if(shape==="rounded")return {kind:"round",width:size*2,height:size*1.7,corner:size*0.55}
if(shape==="pill")return {kind:"round",width:size*2.8,height:size*1.6,corner:size*0.8}
if(shape==="hexagon")return {kind:"polygon",points:ogcRegular(6,size*1.1,0)}
if(shape==="octagon")return {kind:"polygon",points:ogcRegular(8,size*1.08,Math.PI/8)}
if(shape==="diamond")return {kind:"polygon",points:ogcRegular(4,size*1.2,0)}
if(shape==="triangle")return {kind:"polygon",points:[[0,ogcRound(-size*1.15)],[ogcRound(size*1.1),ogcRound(size*0.8)],[ogcRound(-size*1.1),ogcRound(size*0.8)]]}
if(shape==="shield")return {kind:"polygon",points:[[-0.9,-1],[0.9,-1],[0.9,0.15],[0,1.1],[-0.9,0.15]].map((point)=>[ogcRound(point[0]*size),ogcRound(point[1]*size)])}
if(shape==="page")return {kind:"polygon",points:[[-0.8,-1.05],[0.8,-1.05],[0.8,1.05],[-0.8,1.05]].map((point)=>[ogcRound(point[0]*size),ogcRound(point[1]*size)])}
if(shape==="folded")return {kind:"polygon",points:[[-0.8,-1.05],[0.3,-1.05],[0.8,-0.55],[0.8,1.05],[-0.8,1.05]].map((point)=>[ogcRound(point[0]*size),ogcRound(point[1]*size)]),fold:[[0.3,-1.05],[0.3,-0.55],[0.8,-0.55]].map((point)=>[ogcRound(point[0]*size),ogcRound(point[1]*size)])}
if(shape==="star"){
const points=[]
for(let tip=0;tip<10;tip++){const angle=-Math.PI/2+tip*Math.PI/5,reach=tip%2?size*0.55:size*1.2;points.push([ogcRound(Math.cos(angle)*reach),ogcRound(Math.sin(angle)*reach)])}
return {kind:"polygon",points}
}
return {kind:"circle",radius:size}
}
function ogcShapeOf(node){return ogcShape(node&&node.cluster?"cluster":ogcKind(node&&node.type).shape,ogcRadius(node))}
function ogcReach(node){
const shape=ogcShapeOf(node)
if(shape.kind==="round")return Math.max(shape.width,shape.height)/2
if(shape.kind==="polygon")return shape.points.reduce((most,point)=>Math.max(most,Math.sqrt(point[0]*point[0]+point[1]*point[1])),0)
return shape.radius
}
function ogcDisplay(node,byRef,reveal){
const core=ogcCore()
if(node.cluster)return node.label
const known=byRef&&typeof byRef.get==="function"?byRef.get(node.id):null
const info=core.oscType(node.type)
return core.oscDisplayLabel({type:node.type,label:node.label,personal:known?known.personal:node.personal===true,masked:known?known.masked:node.masked===true},reveal===true)||info.label
}
function ogcNormalize(raw,byRef,reveal){
const core=ogcCore()
const source=raw&&typeof raw==="object"?raw:{}
const root=ogcText(source.root)
const seen=new Set(),nodes=[]
core.oscList(source.nodes).forEach((item)=>{
if(!item||typeof item!=="object"||nodes.length>=OGC_NODES_MAX)return
const id=ogcText(item.id)
if(!id||seen.has(id)||id.indexOf(OGC_CLUSTER_PREFIX)===0)return
seen.add(id)
const type=core.oscTypeId(item.type)
const node={id,type,label:ogcText(item.label),text:"",confidence:core.oscConfidence(item.confidence).id,review:item.review===true,sources:core.oscValues(item.sources),loot:Math.max(0,Number(item.loot)||0),root:id===root,cluster:false,count:1,degree:0}
node.personal=item.personal===true
if(item.masked===true)node.masked=true
node.text=ogcDisplay(node,byRef,reveal)
nodes.push(node)
})
const used=new Set(),edges=[]
core.oscList(source.edges).forEach((item)=>{
if(!item||typeof item!=="object"||edges.length>=OGC_EDGES_MAX)return
const from=ogcText(item.from!==undefined?item.from:item.source),to=ogcText(item.to!==undefined?item.to:item.target)
if(!from||!to||from===to||!seen.has(from)||!seen.has(to))return
const relation=ogcText(item.relation)||"related_to"
const origin=core.OSC_ORIGINS.some((entry)=>entry.id===item.origin)?item.origin:"stored"
const linkId=item.id===undefined||item.id===null?"":ogcText(item.id)
let id=linkId?origin+":"+linkId:origin+":"+relation+":"+from+">"+to
if(used.has(id)){let extra=2;while(used.has(id+"#"+extra))extra++;id=id+"#"+extra}
used.add(id)
edges.push({id,linkId,source:from,target:to,relation,label:ogcText(item.label)||core.oscRelationLabel(relation),origin,confidence:core.oscConfidence(item.confidence).id,rule:ogcText(item.rule),note:ogcText(item.note),count:1})
})
const layout=source.layout&&typeof source.layout==="object"?source.layout:{}
const counts={}
if(source.counts&&typeof source.counts==="object")Object.keys(source.counts).forEach((key)=>{const count=Number(source.counts[key]);if(isFinite(count)&&count>0)counts[core.oscTypeId(key)]=(counts[core.oscTypeId(key)]||0)+Math.floor(count)})
const graph={nodes,edges,root:seen.has(root)?root:"",total:Math.max(nodes.length,Number(source.total_nodes)||0),counts,truncated:source.truncated===true,cluster:source.cluster===true,pins:ogcCleanPins(layout.pins),storable:layout.storable!==false,key:ogcText(layout.key)}
const paging=source.expand&&typeof source.expand==="object"?source.expand:null
if(paging){
const whole=(value)=>Math.max(0,Math.floor(Number(value)||0))
graph.expand={ref:ogcText(paging.ref),offset:whole(paging.offset),count:whole(paging.count),total:whole(paging.total),next:paging.next_offset===null||paging.next_offset===undefined?0:whole(paging.next_offset)}
}
ogcDegrees(graph)
return graph
}
function ogcDegrees(graph){
const byId=new Map(graph.nodes.map((node)=>[node.id,node]))
graph.nodes.forEach((node)=>{node.degree=0})
graph.edges.forEach((edge)=>{const from=byId.get(edge.source),to=byId.get(edge.target);if(from)from.degree+=edge.count||1;if(to)to.degree+=edge.count||1})
return graph
}
function ogcRelabel(graph,byRef,reveal){graph.nodes.forEach((node)=>{node.text=ogcDisplay(node,byRef,reveal)});return graph}
function ogcCleanPins(pins,known){
const out={}
if(!pins||typeof pins!=="object")return out
let kept=0
Object.keys(pins).forEach((id)=>{
if(kept>=OGC_PINS_MAX||!OGC_REF_PATTERN.test(id)||(known&&!known.has(id)))return
const point=pins[id]
if(!Array.isArray(point)||point.length!==2)return
const x=Number(point[0]),y=Number(point[1])
if(typeof point[0]==="boolean"||typeof point[1]==="boolean"||point[0]===null||point[1]===null||!isFinite(x)||!isFinite(y)||Math.abs(x)>OGC_COORDINATE_MAX||Math.abs(y)>OGC_COORDINATE_MAX)return
out[id]=[Math.round(x*10)/10,Math.round(y*10)/10]
kept++
})
return out
}
function ogcPinsEqual(first,second){
const left=Object.keys(first||{}).sort(),right=Object.keys(second||{}).sort()
if(left.length!==right.length)return false
return left.every((id,position)=>id===right[position]&&first[id][0]===second[id][0]&&first[id][1]===second[id][1])
}
function ogcMerge(base,extra){
const ids=new Set(base.nodes.map((node)=>node.id)),edgeIds=new Set(base.edges.map((edge)=>edge.id))
const pairs=new Set(base.edges.map((edge)=>edge.origin+"|"+edge.relation+"|"+edge.source+"|"+edge.target))
let added=0
extra.nodes.forEach((node)=>{if(ids.has(node.id)||base.nodes.length>=OGC_NODES_MAX)return;ids.add(node.id);base.nodes.push(node);added++})
extra.edges.forEach((edge)=>{
const pair=edge.origin+"|"+edge.relation+"|"+edge.source+"|"+edge.target
if(edgeIds.has(edge.id)||pairs.has(pair)||!ids.has(edge.source)||!ids.has(edge.target)||base.edges.length>=OGC_EDGES_MAX)return
edgeIds.add(edge.id);pairs.add(pair);base.edges.push(edge)
})
ogcDegrees(base)
return added
}
function ogcOptions(settings){
const core=ogcCore()
const state=settings||{}
const options={include_derived:state.hideDerived!==true,max_nodes:Math.max(1,Math.min(OGC_NODES_MAX,Math.floor(Number(state.maxNodes)||OGC_NODES_DEFAULT)))}
const type=core.oscTypeId(state.type||"")
if(state.type&&core.OSC_TYPES.some((entry)=>entry.id===type)&&type!=="credential")options.types=[type]
if(state.expand){options.expand=ogcText(state.expand);const offset=Math.floor(Number(state.expandOffset)||0);if(offset>0)options.expand_offset=offset}
else if(state.focus){options.focus=ogcText(state.focus);options.depth=Math.max(1,Math.min(OGC_DEPTH_MAX,Math.floor(Number(state.depth)||2)))}
return options
}
function ogcVisible(graph,settings){
const state=settings||{}
const allowed=state.allowed instanceof Set?state.allowed:null
const keep=state.keep instanceof Set?state.keep:new Set()
const nodes=graph.nodes.filter((node)=>!allowed||node.root||node.cluster||allowed.has(node.id)||keep.has(node.id))
const shown=new Set(nodes.map((node)=>node.id))
const origins=Array.isArray(state.origins)&&state.origins.length?state.origins:null
const edges=graph.edges.filter((edge)=>shown.has(edge.source)&&shown.has(edge.target)&&!(state.hideDerived===true&&edge.origin==="derived")&&(!origins||origins.indexOf(edge.origin)>=0))
return {nodes,edges}
}
function ogcShouldCluster(graph,count){return graph.cluster===true||(count===undefined?graph.nodes.length:count)>OGC_CLUSTER_THRESHOLD}
function ogcClusterId(type){return OGC_CLUSTER_PREFIX+type}
function ogcClusterType(id){const text=ogcText(id);return text.indexOf(OGC_CLUSTER_PREFIX)===0?text.slice(OGC_CLUSTER_PREFIX.length):""}
function ogcClusterize(nodes,edges,settings){
const core=ogcCore()
const state=settings||{}
const open=state.open instanceof Set?state.open:new Set()
const keep=state.keep instanceof Set?state.keep:new Set()
const groups=new Map()
nodes.forEach((node)=>{if(node.root||keep.has(node.id)||open.has(node.type))return;if(!groups.has(node.type))groups.set(node.type,[]);groups.get(node.type).push(node)})
const folded=new Map(),clusters=[]
groups.forEach((members,type)=>{
if(members.length<OGC_CLUSTER_MEMBERS)return
const info=core.oscType(type)
const id=ogcClusterId(type)
members.forEach((node)=>folded.set(node.id,id))
clusters.push({id,type,label:members.length+" "+info.plural,text:members.length+" "+info.plural,confidence:"unrated",review:members.some((node)=>node.review),sources:[],loot:0,root:false,cluster:true,count:members.length,degree:0})
})
if(!clusters.length)return {nodes,edges,clustered:false,types:[]}
const outNodes=nodes.filter((node)=>!folded.has(node.id)).concat(clusters)
const merged=new Map(),outEdges=[]
edges.forEach((edge)=>{
const from=folded.get(edge.source)||edge.source,to=folded.get(edge.target)||edge.target
if(from===to)return
if(from===edge.source&&to===edge.target){outEdges.push(edge);return}
const key=from<to?from+"|"+to:to+"|"+from
const found=merged.get(key)
if(found){found.count+=1;found.label=found.count+" links";if(found.relations.indexOf(edge.relation)<0)found.relations.push(edge.relation);return}
const bundle={id:"cluster:"+key,linkId:"",source:from,target:to,relation:edge.relation,relations:[edge.relation],label:edge.label,origin:"cluster",confidence:"unrated",rule:"",note:"",count:1}
merged.set(key,bundle);outEdges.push(bundle)
})
const result={nodes:outNodes,edges:outEdges,clustered:true,types:clusters.map((cluster)=>cluster.type)}
ogcDegrees(result)
return result
}
function ogcBends(edges){
const groups=new Map()
edges.forEach((edge)=>{const key=edge.source<edge.target?edge.source+"|"+edge.target:edge.target+"|"+edge.source;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(edge)})
const out={}
groups.forEach((members)=>{
members.forEach((edge,position)=>{
const offset=position-(members.length-1)/2
out[edge.id]=members.length===1?0:(edge.source<edge.target?offset:-offset)
})
})
return out
}
function ogcControl(from,to,bend,gap){
const middleX=(from[0]+to[0])/2,middleY=(from[1]+to[1])/2
if(!bend)return [middleX,middleY]
const deltaX=to[0]-from[0],deltaY=to[1]-from[1]
const length=Math.sqrt(deltaX*deltaX+deltaY*deltaY)||1
const push=bend*(gap||22)
return [middleX-deltaY/length*push,middleY+deltaX/length*push]
}
function ogcSegmentDistance(pointX,pointY,from,to){
const deltaX=to[0]-from[0],deltaY=to[1]-from[1]
const squared=deltaX*deltaX+deltaY*deltaY
let share=squared?((pointX-from[0])*deltaX+(pointY-from[1])*deltaY)/squared:0
share=Math.max(0,Math.min(1,share))
const nearX=from[0]+deltaX*share-pointX,nearY=from[1]+deltaY*share-pointY
return Math.sqrt(nearX*nearX+nearY*nearY)
}
function ogcHitNode(nodes,positions,pointX,pointY,slack){
let best=null,bestDistance=Infinity
for(let index=nodes.length-1;index>=0;index--){
const node=nodes[index],point=positions[node.id]
if(!point)continue
const deltaX=point[0]-pointX,deltaY=point[1]-pointY
const distance=Math.sqrt(deltaX*deltaX+deltaY*deltaY)
if(distance<=ogcReach(node)+(slack||0)&&distance<bestDistance){best=node;bestDistance=distance}
}
return best
}
function ogcHitEdge(edges,positions,bends,pointX,pointY,slack){
let best=null,bestDistance=slack||4
for(let index=0;index<edges.length;index++){
const edge=edges[index],from=positions[edge.source],to=positions[edge.target]
if(!from||!to)continue
const bend=bends?bends[edge.id]||0:0
let distance
if(bend){const control=ogcControl(from,to,bend*0.5);distance=Math.min(ogcSegmentDistance(pointX,pointY,from,control),ogcSegmentDistance(pointX,pointY,control,to))}
else distance=ogcSegmentDistance(pointX,pointY,from,to)
if(distance<bestDistance){best=edge;bestDistance=distance}
}
return best
}
function ogcShelve(nodes,positions,fixed,gap){
const step=Number(gap)||64
const loose=[]
let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity
nodes.forEach((node)=>{
const point=positions[node.id]
if(!point)return
if(!node.degree&&!node.root&&!(fixed&&fixed[node.id])){loose.push(node);return}
minX=Math.min(minX,point[0]);minY=Math.min(minY,point[1]);maxX=Math.max(maxX,point[0]);maxY=Math.max(maxY,point[1])
})
if(!loose.length)return 0
if(minX===Infinity){minX=0;minY=0;maxX=0;maxY=0}
const columns=Math.max(1,Math.min(loose.length,Math.max(Math.ceil(Math.sqrt(loose.length*2)),Math.floor((maxX-minX)/step)+1)))
const startX=(minX+maxX)/2-(columns-1)*step/2,startY=maxY+step*1.2
loose.forEach((node,position)=>{positions[node.id]=[Math.round((startX+(position%columns)*step)*100)/100,Math.round((startY+Math.floor(position/columns)*step)*100)/100]})
return loose.length
}
function ogcLabelBudget(scale,count){
if(scale<0.3)return 0
if(scale<0.55)return Math.min(count,40)
if(scale<0.9)return Math.min(count,160)
return Math.min(count,420)
}
function ogcEdgeLabelsShown(scale,count){return scale>=0.95&&count<=400}
function ogcLabelPriority(node){return (node.root?0:node.cluster?1:10)+ogcKind(node.type).priority*10-Math.min(9,node.degree||0)}
function ogcLabelText(node){return ogcLayout().labelText(node.text,OGC_LABEL_LENGTH)}
function ogcPath(raw){
const core=ogcCore()
const source=raw&&typeof raw==="object"?raw:{}
const status=Object.prototype.hasOwnProperty.call(OGC_PATH_MESSAGES,source.status)?source.status:"no_match"
const paths=core.oscList(source.paths).map((path)=>({refs:core.oscList(path&&path.refs).map(ogcText).filter(Boolean),edges:core.oscList(path&&path.edges).map(ogcText)})).filter((path)=>path.refs.length>0)
const found=status==="found"&&paths.length>0
const hops=found?Math.max(0,paths[0].refs.length-1):0
const message=found?(hops===0?"Start and end are the same entity.":core.oscPlural(paths.length,"connection")+" found, "+core.oscPlural(hops,"hop")+"."):OGC_PATH_MESSAGES[status==="found"?"no_match":status]
return {status:found?"found":status==="found"?"no_match":status,tone:found?"ok":status==="limit_reached"?"warn":"dim",message,paths:found?paths:[],hops,nodes:core.oscList(source.nodes)}
}
function ogcPairKey(first,second){return first<second?first+"|"+second:second+"|"+first}
function ogcPathMarks(path){
const marks={nodes:new Set(),pairs:new Set(),steps:[]}
if(!path||!Array.isArray(path.refs))return marks
path.refs.forEach((ref,position)=>{marks.nodes.add(ref);if(position>0){marks.pairs.add(ogcPairKey(path.refs[position-1],ref));marks.steps.push([path.refs[position-1],ref])}})
return marks
}
function ogcPathText(path,byId){
if(!path)return ""
return path.refs.map((ref)=>{const node=byId&&byId.get(ref);return node?node.text:"Hidden entity"}).join(" > ")
}
function ogcRelations(selected){
const core=ogcCore()
const wanted=new Set(core.oscList(selected).map(ogcText))
const list=core.OSC_RELATIONS.filter((relation)=>wanted.has(relation))
return list.length===core.OSC_RELATIONS.length?[]:list
}
function ogcDescribe(node,settings){
const core=ogcCore()
if(!node)return ""
const state=settings||{}
if(node.cluster)return "Group of "+node.text+". Press Enter to open the group."
const parts=[core.oscType(node.type).label+" "+node.text]
if(node.root)parts.push("the profile itself")
parts.push("confidence "+core.oscConfidence(node.confidence).label.toLowerCase())
if(node.review)parts.push("needs review")
if(node.loot)parts.push(core.oscPlural(node.loot,"credential")+" in Loot")
parts.push(core.oscPlural(node.degree||0,"link"))
if(state.pinned)parts.push("pinned")
if(state.onPath)parts.push("on the path")
return parts.join(", ")
}
function ogcEdgeText(edge,byId){
const core=ogcCore()
if(!edge)return ""
const from=byId&&byId.get(edge.source),to=byId&&byId.get(edge.target)
const names=(from?from.text:"Hidden entity")+" "+(edge.origin==="cluster"&&edge.count>1?"has "+edge.count+" links with":edge.label)+" "+(to?to.text:"Hidden entity")
if(edge.origin==="cluster")return names
return names+". "+core.oscOriginLabel(edge.origin)+(edge.rule?" ("+edge.rule.replace(/_/g," ")+")":"")+(edge.confidence!=="unrated"?", confidence "+core.oscConfidence(edge.confidence).label.toLowerCase():"")+(edge.note?". "+edge.note:"")
}
function ogcLegend(nodes){
const core=ogcCore()
const counts={}
nodes.forEach((node)=>{counts[node.type]=(counts[node.type]||0)+(node.cluster?node.count:1)})
const order=core.OSC_TYPES.map((type)=>type.id)
return Object.keys(counts).sort((first,second)=>{const left=order.indexOf(first),right=order.indexOf(second);return (left<0?99:left)-(right<0?99:right)||(first<second?-1:1)}).map((type)=>({type,label:core.oscType(type).plural,count:counts[type],shape:ogcKind(type).shape}))
}
function ogcNotice(graph,shown){
const core=ogcCore()
const notes=[]
if(graph.truncated)notes.push({id:"truncated",text:"Showing "+graph.nodes.length+" of "+core.oscPlural(graph.total,"entity","entities")+". Filter by type, focus on one entity or load more."})
if(shown&&shown.clustered)notes.push({id:"cluster",text:"Large profile: types with many entities are shown as groups. Double click a group to open it."})
if(!graph.storable)notes.push({id:"layout",text:"Pinned positions are not saved while encryption at rest is off."})
return notes
}
function ogcZoomAt(view,factor,pointX,pointY){
const scale=Math.max(0.05,Math.min(4,view.scale*factor))
const ratio=scale/view.scale
return {scale,x:pointX-(pointX-view.x)*ratio,y:pointY-(pointY-view.y)*ratio}
}
function ogcToWorld(view,pointX,pointY){return [(pointX-view.x)/view.scale,(pointY-view.y)/view.scale]}
function ogcToScreen(view,point){return [point[0]*view.scale+view.x,point[1]*view.scale+view.y]}
const LoyaOsintGraphCore={OGC_NODES_DEFAULT,OGC_NODES_MAX,OGC_EDGES_MAX,OGC_CLUSTER_THRESHOLD,OGC_CLUSTER_MEMBERS,OGC_EXPAND_STEP,OGC_HOPS_MAX,OGC_DEPTH_MAX,OGC_PINS_MAX,OGC_KINDS,OGC_ORIGIN_STYLES,OGC_PATH_MESSAGES,OGC_REF_PATTERN,ogcKind,ogcRadius,ogcShape,ogcShapeOf,ogcReach,ogcDisplay,ogcNormalize,ogcDegrees,ogcRelabel,ogcCleanPins,ogcPinsEqual,ogcMerge,ogcOptions,ogcVisible,ogcShouldCluster,ogcClusterId,ogcClusterType,ogcClusterize,ogcBends,ogcControl,ogcSegmentDistance,ogcHitNode,ogcHitEdge,ogcShelve,ogcLabelBudget,ogcEdgeLabelsShown,ogcLabelPriority,ogcLabelText,ogcPath,ogcPairKey,ogcPathMarks,ogcPathText,ogcRelations,ogcDescribe,ogcEdgeText,ogcLegend,ogcNotice,ogcZoomAt,ogcToWorld,ogcToScreen}
if(typeof window!=="undefined")window.LoyaOsintGraphCore=LoyaOsintGraphCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintGraphCore
