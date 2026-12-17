const OGC_NODES_DEFAULT=600
const OGC_NODES_MAX=5000
const OGC_EDGES_MAX=20000
const OGC_HOPS_MAX=6
const OGC_PINS_MAX=2000
const OGC_COORDINATE_MAX=1000000
const OGC_CLUSTER_PREFIX="cluster:"
const OGC_REF_PATTERN=/^(?:rec:[a-z_]{1,40}:r_[0-9a-f]{12}|val:[a-z_]{1,40}\.[a-z0-9_]{1,60}:v_[0-9a-f]{12}|tgt:[A-Za-z0-9_.-]{1,120}|loot:[0-9]{1,12}|ev:[A-Za-z0-9_.-]{1,80}|fnd:[A-Za-z0-9_.:-]{1,120}|note:[0-9]{1,12}|txt:[0-9]{1,12}|hg:[a-z]:[0-9a-f]{12}|phys:pi_[0-9a-f]{16})$/
const OGC_KINDS={
organization:{shape:"circle",radius:18,priority:0,glyph:"M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3"},
target:{shape:"circle",radius:18,priority:0,glyph:"M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8"},
person:{shape:"circle",radius:14,priority:1,glyph:"M12 4a4 4 0 1 0 0 8a4 4 0 1 0 0-8M4 21a8 8 0 0 1 16 0"},
email:{shape:"circle",radius:13,priority:3,glyph:"M3 6h18v12H3zM3 7l9 6l9-6"},
account:{shape:"circle",radius:13,priority:3,glyph:"M12 7a3 3 0 1 0 0 6a3 3 0 1 0 0-6M6.5 19a5.5 5.5 0 0 1 11 0"},
username:{shape:"circle",radius:13,priority:4,glyph:"M16 12a4 4 0 1 0-8 0a4 4 0 1 0 8 0v1.5a2.5 2.5 0 0 0 5 0V12a9 9 0 1 0-4 7.5"},
phone:{shape:"circle",radius:13,priority:4,glyph:"M6 3h3l2 5l-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3A15 15 0 0 1 3 6a3 3 0 0 1 3-3"},
domain:{shape:"circle",radius:13,priority:2,glyph:"M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3a13 13 0 0 0 0 18a13 13 0 0 0 0-18"},
host:{shape:"circle",radius:14,priority:2,glyph:"M4 4h16v6H4zM4 14h16v6H4zM7 7h.01M7 17h.01"},
service:{shape:"circle",radius:11,priority:6,glyph:"M9 3v5M15 3v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v3"},
segment:{shape:"circle",radius:13,priority:4,glyph:"M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4"},
asn:{shape:"circle",radius:13,priority:4,glyph:"M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6M12 3v6M12 15v6M3 12h6M15 12h6"},
certificate:{shape:"circle",radius:13,priority:5,glyph:"M12 3l7 3v5c0 5-3 8-7 10c-4-2-7-5-7-10V6zM9 12l2 2l4-4"},
document:{shape:"circle",radius:13,priority:5,glyph:"M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"},
image:{shape:"circle",radius:13,priority:5,glyph:"M4 5h16v14H4zM4 16l5-5l4 4l3-3l4 4M9 9h.01"},
breach:{shape:"circle",radius:14,priority:1,glyph:"M12 3l10 18H2zM12 10v5M12 18h.01"},
credential:{shape:"circle",radius:13,priority:3,glyph:"M8 11a4 4 0 1 0 0 8a4 4 0 1 0 0-8M11 13l9-9M16 8l3 3"},
finding:{shape:"circle",radius:14,priority:1,glyph:"M9 8a3 3 0 0 1 6 0v1H9zM7 11h10v4a5 5 0 0 1-10 0zM3 13h4M17 13h4M5 7l3 3M19 7l-3 3M5 20l3-3M19 20l-3-3"},
text:{shape:"circle",radius:12,priority:5,glyph:"M5 6h14M12 6v13M9 19h6"},
other:{shape:"circle",radius:11,priority:6,glyph:"M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8"},
cluster:{shape:"cluster",radius:22,priority:0,glyph:"M12 4l8 4l-8 4l-8-4zM4 12l8 4l8-4M4 16l8 4l8-4"}
}
const OGC_ROOT_RADIUS=24
const OGC_HERO_ROOT_RADIUS=40
const OGC_HERO_RADIUS=36
const OGC_MEDIUM_RADIUS=22
const OGC_ORIGIN_STYLES={structural:{width:1,dash:[],alpha:0.24},stored:{width:1.6,dash:[],alpha:0.7},derived:{width:1.1,dash:[4,5],alpha:0.36},host:{width:1.4,dash:[],alpha:0.62},cluster:{width:1.2,dash:[2,4],alpha:0.4}}
const OGC_HOST_RELATIONS={runs_service:"runs",affects:"affects",found_on:"found on",works_on:"works on",in_segment:"in segment",in_domain:"in domain"}
const OGC_PARTS=["osint","host","both"]
const OGC_FOLD_TOTAL=160
const OGC_FOLD_MEMBERS=40
const OGC_CELL_X=108
const OGC_CELL_Y=66
const OGC_GROUP_GAP=34
const OGC_GROUP_PAD_X=54
const OGC_GROUP_PAD_Y=34
const OGC_GROUP_LIFT=6
const OGC_ROOT_CLEARANCE=78
const OGC_ROOT_HALF_WIDTH=110
const OGC_ROOT_HALF_HEIGHT=100
const OGC_TITLE_HEIGHT=22
const OGC_STRETCHES=[1,1.25,1.5,1.8,2.2,2.7,3.3,4]
const OGC_VISIT_MAX=20000
const OGC_PATHS_MAX=10
const OGC_DETAIL_KEYS=["kind","sub","os","status","severity","source","protocol","loot_kind","hash_type","profile"]
const OGC_PATH_MESSAGES={found:"",no_match:"No connection found within the hop limit.",limit_reached:"The search stopped at its limit before it found a connection. Lower the hop limit or pick fewer relations."}
function ogcCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("../pages/osint_core.js")}
function ogcLayout(){return typeof HostGraphLayout!=="undefined"?HostGraphLayout:require("./host-graph-layout.js").HostGraphLayout}
function ogcString(value){return value===undefined||value===null?"":String(value)}
function ogcKind(type){return Object.prototype.hasOwnProperty.call(OGC_KINDS,type)?OGC_KINDS[type]:OGC_KINDS.other}
function ogcRadius(node){
if(node&&node.fold)return 13+Math.min(5,Math.sqrt(Number(node.count)||1))
if(node&&!node.cluster&&node.tier===1)return node.root?OGC_HERO_ROOT_RADIUS:OGC_HERO_RADIUS
if(node&&!node.cluster&&node.tier===2)return OGC_MEDIUM_RADIUS
if(node&&node.cluster)return Math.min(40,OGC_KINDS.cluster.radius+Math.sqrt(Number(node.count)||1)*0.9)
if(node&&node.root)return OGC_ROOT_RADIUS
return ogcKind(node&&node.type).radius+(Number(node&&node.boost)||0)
}
function ogcRound(value){return Math.round(value*100)/100}
function ogcShape(shape,radius){
const size=Number(radius)||10
return shape==="cluster"?{kind:"circle",radius:size,rings:2}:{kind:"circle",radius:size}
}
function ogcShapeOf(node){return ogcShape(node&&node.cluster?"cluster":ogcKind(node&&node.type).shape,ogcRadius(node))}
function ogcReach(node){return ogcRadius(node)}
function ogcDisplay(node,byRef,reveal){
const core=ogcCore()
if(node.cluster)return node.label
const known=byRef&&typeof byRef.get==="function"?byRef.get(node.id):null
const info=core.oscType(node.type)
if(known)return core.oscDisplayLabel(known,reveal===true)||info.label
return core.oscDisplayLabel({type:node.type,label:node.label,personal:node.personal===true,masked:node.masked===true},reveal===true)||info.label
}
function ogcNormalize(raw,byRef,reveal){
const core=ogcCore()
const source=raw&&typeof raw==="object"?raw:{}
const root=ogcString(source.root)
const seen=new Set(),nodes=[]
core.oscList(source.nodes).forEach((item)=>{
if(!item||typeof item!=="object"||nodes.length>=OGC_NODES_MAX)return
const id=ogcString(item.id)
if(!id||seen.has(id)||id.indexOf(OGC_CLUSTER_PREFIX)===0)return
seen.add(id)
const type=core.oscTypeId(item.type)
const node={id,type,label:ogcString(item.label),text:"",confidence:core.oscConfidence(item.confidence).id,review:item.review===true,sources:core.oscValues(item.sources),loot:Math.max(0,Number(item.loot)||0),root:id===root,cluster:false,count:1,degree:0,part:OGC_PARTS.indexOf(item.origin)>=0?item.origin:"osint",detail:ogcDetail(item.detail)}
node.owned=!!(node.detail&&node.detail.owned)
node.severity=node.detail?ogcString(node.detail.severity):""
node.personal=item.personal===true
if(item.masked===true)node.masked=true
node.text=ogcDisplay(node,byRef,reveal)
nodes.push(node)
})
const used=new Set(),edges=[]
core.oscList(source.edges).forEach((item)=>{
if(!item||typeof item!=="object"||edges.length>=OGC_EDGES_MAX)return
const from=ogcString(item.from!==undefined?item.from:item.source),to=ogcString(item.to!==undefined?item.to:item.target)
if(!from||!to||from===to||!seen.has(from)||!seen.has(to))return
const relation=ogcString(item.relation)||"related_to"
const origin=core.OSC_ORIGINS.some((entry)=>entry.id===item.origin)?item.origin:"stored"
if(origin==="cluster")return
const linkId=item.id===undefined||item.id===null?"":ogcString(item.id)
let id=linkId?origin+":"+linkId:origin+":"+relation+":"+from+">"+to
if(used.has(id)){let extra=2;while(used.has(id+"#"+extra))extra++;id=id+"#"+extra}
used.add(id)
edges.push({id,linkId,source:from,target:to,relation,label:ogcString(item.label)||core.oscRelationLabel(relation),origin,confidence:core.oscConfidence(item.confidence).id,rule:ogcString(item.rule),note:ogcString(item.note),admin:item.admin===true,category:ogcString(item.category),suggested:item.suggested===true||item.created_by==="ai",count:1})
})
const layout=source.layout&&typeof source.layout==="object"?source.layout:{}
const counts={}
if(source.counts&&typeof source.counts==="object")Object.keys(source.counts).forEach((key)=>{const count=Number(source.counts[key]);if(isFinite(count)&&count>0)counts[core.oscTypeId(key)]=(counts[core.oscTypeId(key)]||0)+Math.floor(count)})
const graph={nodes,edges,root:seen.has(root)?root:"",total:Math.max(nodes.length,Number(source.total_nodes)||0),counts,truncated:source.truncated===true,cluster:source.cluster===true,pins:ogcCleanPins(layout.pins),storable:layout.storable!==false,key:ogcString(layout.key),warning:ogcString(source.warning)}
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
function ogcRequest(settings){
const state=settings||{}
return {reveal:state.reveal===true,max_nodes:Math.max(1,Math.min(OGC_NODES_MAX,Math.floor(Number(state.maxNodes)||OGC_NODES_DEFAULT)))}
}
function ogcVisible(graph,settings){
const state=settings||{}
const allowed=state.allowed instanceof Set?state.allowed:null
const keep=state.keep instanceof Set?state.keep:new Set()
const nodes=graph.nodes.filter((node)=>!allowed||node.root||node.cluster||allowed.has(node.id)||keep.has(node.id))
const shown=new Set(nodes.map((node)=>node.id))
const origins=Array.isArray(state.origins)&&state.origins.length?state.origins:null
const hidden=state.hideServices===true?new Set(nodes.filter((node)=>node.type==="service"&&!keep.has(node.id)).map((node)=>node.id)):null
const kept=hidden?nodes.filter((node)=>!hidden.has(node.id)):nodes
if(hidden)hidden.forEach((id)=>shown.delete(id))
const edges=graph.edges.filter((edge)=>shown.has(edge.source)&&shown.has(edge.target)&&!(state.hideDerived===true&&edge.origin==="derived")&&(!origins||origins.indexOf(edge.origin)>=0))
if(hidden)return {nodes:kept,edges}
return {nodes,edges}
}
function ogcFoldTypes(nodes,overrides){
const counts={}
;(nodes||[]).forEach((node)=>{if(!node.root&&!node.cluster)counts[node.type]=(counts[node.type]||0)+1})
const total=(nodes||[]).length
const fold=new Set()
Object.keys(counts).forEach((type)=>{
const forced=overrides&&typeof overrides.get==="function"?overrides.get(type):undefined
if(forced===true&&counts[type]>=2)fold.add(type)
else if(forced===undefined&&total>OGC_FOLD_TOTAL&&counts[type]>OGC_FOLD_MEMBERS)fold.add(type)
})
return fold
}
function ogcClusterId(type){return OGC_CLUSTER_PREFIX+type}
function ogcClusterType(id){const text=ogcString(id);return text.indexOf(OGC_CLUSTER_PREFIX)===0?text.slice(OGC_CLUSTER_PREFIX.length):""}
function ogcClusterize(nodes,edges,settings){
const core=ogcCore()
const state=settings||{}
const fold=state.fold instanceof Set?state.fold:new Set()
const keep=state.keep instanceof Set?state.keep:new Set()
const groups=new Map()
nodes.forEach((node)=>{if(node.root||node.cluster||keep.has(node.id)||!fold.has(node.type))return;if(!groups.has(node.type))groups.set(node.type,[]);groups.get(node.type).push(node)})
const folded=new Map(),clusters=[]
groups.forEach((members,type)=>{
if(members.length<2)return
const info=core.oscType(type)
const id=ogcClusterId(type)
members.forEach((node)=>folded.set(node.id,id))
clusters.push({id,type,label:members.length+" "+info.plural,text:members.length+" "+info.plural,confidence:"unrated",review:members.some((node)=>node.review),sources:[],loot:0,root:false,cluster:true,count:members.length,degree:0,part:"osint",detail:null,owned:false,severity:""})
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
function ogcLabelBudget(scale,count){
if(scale<0.34)return 0
if(scale<0.55)return Math.min(count,36)
if(scale<0.85)return Math.min(count,140)
return Math.min(count,420)
}
function ogcLabelPriority(node){return (node.root?0:node.cluster?1:10)+ogcKind(node.type).priority*10-Math.min(9,node.degree||0)}
function ogcPath(raw){
const core=ogcCore()
const source=raw&&typeof raw==="object"?raw:{}
const status=Object.prototype.hasOwnProperty.call(OGC_PATH_MESSAGES,source.status)?source.status:"no_match"
const paths=core.oscList(source.paths).map((path)=>({refs:core.oscList(path&&path.refs).map(ogcString).filter(Boolean),edges:core.oscList(path&&path.edges).map(ogcString)})).filter((path)=>path.refs.length>0)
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
function ogcRelationsOf(graph){
const core=ogcCore()
const found=new Set(((graph&&graph.edges)||[]).map((edge)=>edge.relation))
const known=core.OSC_RELATIONS.concat(Object.keys(OGC_HOST_RELATIONS))
return known.filter((relation)=>found.has(relation)).concat(Array.from(found).filter((relation)=>known.indexOf(relation)<0).sort())
}
function ogcRelationLabel(relation){return Object.prototype.hasOwnProperty.call(OGC_HOST_RELATIONS,relation)?OGC_HOST_RELATIONS[relation]:ogcCore().oscRelationLabel(relation)}
function ogcRelations(selected,all){
const core=ogcCore()
const every=Array.isArray(all)?all:core.OSC_RELATIONS
const wanted=new Set(core.oscList(selected).map(ogcString))
const list=every.filter((relation)=>wanted.has(relation))
return list.length===every.length?[]:list
}
function ogcFindPaths(graph,start,end,maxHops,relations,includeDerived){
const from=ogcString(start),to=ogcString(end)
const ids=new Set(((graph&&graph.nodes)||[]).map((node)=>node.id))
if(!ids.has(from)||!ids.has(to))return {status:"no_match",paths:[],hops:0,visited:0}
if(from===to)return {status:"found",paths:[{refs:[from],edges:[]}],hops:0,visited:1}
const hops=Math.max(1,Math.min(OGC_HOPS_MAX,Math.floor(Number(maxHops)||4)))
const wanted=Array.isArray(relations)&&relations.length?new Set(relations.map(ogcString)):null
const adjacency=new Map()
const join=(first,second,edge)=>{if(!adjacency.has(first))adjacency.set(first,[]);adjacency.get(first).push([second,edge.id])}
graph.edges.forEach((edge)=>{
if(edge.origin==="cluster"||(includeDerived===false&&edge.origin==="derived")||(wanted&&!wanted.has(edge.relation)))return
join(edge.source,edge.target,edge);join(edge.target,edge.source,edge)
})
const depth=new Map([[from,0]]),parents=new Map([[from,[]]])
const queue=[from]
let visited=1,limit=false
for(let head=0;head<queue.length&&!limit;head++){
const current=queue[head]
if(depth.get(current)>=hops||(depth.has(to)&&depth.get(current)>=depth.get(to)))continue
const around=adjacency.get(current)||[]
for(let index=0;index<around.length;index++){
const other=around[index][0]
if(!depth.has(other)){
if(visited>=OGC_VISIT_MAX){limit=true;break}
depth.set(other,depth.get(current)+1);parents.set(other,[[current,around[index][1]]]);queue.push(other);visited++
}else if(depth.get(other)===depth.get(current)+1&&parents.get(other).length<OGC_PATHS_MAX&&!parents.get(other).some((pair)=>pair[0]===current))parents.get(other).push([current,around[index][1]])
}
}
if(!depth.has(to))return {status:limit?"limit_reached":"no_match",paths:[],hops:0,visited}
const found=[]
const walk=(ref,refs,edgeIds)=>{
if(found.length>=OGC_PATHS_MAX)return
if(ref===from){found.push({refs:[from].concat(refs),edges:edgeIds});return}
parents.get(ref).forEach((pair)=>walk(pair[0],[ref].concat(refs),[pair[1]].concat(edgeIds)))
}
walk(to,[],[])
return {status:"found",paths:found,hops:depth.get(to),visited}
}
function ogcNeighbours(edges,id){
const near=new Set()
if(!id)return near
;(edges||[]).forEach((edge)=>{if(edge.source===id)near.add(edge.target);else if(edge.target===id)near.add(edge.source)})
return near
}
function ogcDetail(raw){
if(!raw||typeof raw!=="object"||Array.isArray(raw))return null
const core=ogcCore()
const out={}
OGC_DETAIL_KEYS.forEach((key)=>{const text=ogcString(raw[key]).slice(0,200);if(text)out[key]=text})
;["ips","names","profiles","services","cidrs"].forEach((key)=>{const list=core.oscValues(raw[key]).slice(0,40).map((text)=>text.slice(0,200));if(list.length)out[key]=list})
;["owned","admin","verified","stale"].forEach((key)=>{if(raw[key]===true)out[key]=true})
;["service_count","finding_count","port","loot_id"].forEach((key)=>{const number=Number(raw[key]);if(raw[key]!==null&&raw[key]!==undefined&&typeof raw[key]!=="boolean"&&isFinite(number)&&number>=0)out[key]=Math.floor(number)})
return out
}
function ogcExtraFields(type,detail){
const data=detail||{}
const fields={}
const put=(key,value)=>{if(Array.isArray(value)?value.length:value!==undefined&&value!==null&&value!=="")fields[key]=value}
if(type==="host"){put("ipv4_addresses",data.ips);put("hostnames",data.names);put("operating_system",data.os);put("status",data.status);put("services",data.services);put("profiles",data.profiles)}
else if(type==="service"){put("product",data.sub);put("status",data.status);if(data.port!==undefined)put("port",data.port+(data.protocol?"/"+data.protocol:""))}
else if(type==="credential"){put("kind",data.loot_kind);put("hash_type",data.hash_type);put("verified",data.verified?"Yes":"No");put("profile",data.profile)}
else if(type==="finding"){put("severity",data.severity);put("status",data.status);put("source",data.source==="report"?"Report":data.source==="profile"?"Profile":data.source);put("note",data.sub)}
else if(type==="segment"){put("ranges",data.cidrs);put("note",data.sub)}
else put("note",data.sub)
return fields
}
function ogcExtraEntities(raw,known){
const core=ogcCore()
const taken=new Set()
const has=(id)=>taken.has(id)||!!(known&&typeof known.has==="function"&&known.has(id))
const out=[]
core.oscList(raw&&raw.nodes).forEach((item)=>{
if(!item||typeof item!=="object"||item.origin!=="host"||out.length>=OGC_NODES_MAX)return
const id=ogcString(item.id)
if(!id||has(id)||id.indexOf(OGC_CLUSTER_PREFIX)===0)return
taken.add(id)
const type=core.oscTypeId(item.type)
const detail=ogcDetail(item.detail)
out.push({ref:id,type,label:ogcString(item.label),fields:ogcExtraFields(type,detail),sources:core.oscValues(item.sources).length?core.oscValues(item.sources):["profile"],confidence:"unrated",first_seen:"",last_seen:"",review:false,personal:item.personal===true,masked:item.masked===true,import_id:"",loot:0,section:"",path:"",root:false,extra:true,detail})
})
return out
}
function ogcHostDetails(raw){
const core=ogcCore()
const out=new Map()
core.oscList(raw&&raw.nodes).forEach((item)=>{if(item&&typeof item==="object"&&item.origin==="both"){const detail=ogcDetail(item.detail);if(detail)out.set(ogcString(item.id),detail)}})
return out
}
function ogcBlobSlots(count,aspect,grow){
const wanted=Math.max(0,Math.floor(Number(count)||0))
if(!wanted)return []
if(wanted===1)return [[0,0]]
const weight=1+Math.max(1,Math.min(3,Number(aspect)||1.5))*0.3
const reach=Math.ceil(Math.sqrt(wanted))*2+2
const stretch=Math.max(1,Number(grow)||1)
const points=[]
for(let row=-reach;row<=reach;row++)for(let column=-reach;column<=reach;column++){
const x=(column+(row&1?0.5:0))*OGC_CELL_X*stretch,y=row*OGC_CELL_Y*(1+(stretch-1)*2.1)
points.push([x,y,x*x+y*y*weight])
}
points.sort((first,second)=>first[2]-second[2]||first[1]-second[1]||first[0]-second[0])
const picked=points.slice(0,wanted)
let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity
picked.forEach((point)=>{left=Math.min(left,point[0]);right=Math.max(right,point[0]);top=Math.min(top,point[1]);bottom=Math.max(bottom,point[1])})
return picked.map((point)=>[ogcRound(point[0]-(left+right)/2),ogcRound(point[1]-(top+bottom)/2)])
}
function ogcPackGroups(groups,aspect){
const stretch=Math.max(1,Math.min(4,Number(aspect)||1.5))
const total=groups.reduce((sum,group)=>sum+group.halfWidth+group.halfHeight,0)||1
const widest=groups.reduce((most,group)=>Math.max(most,group.halfWidth,group.halfHeight),0)
const ring=Math.max(OGC_ROOT_CLEARANCE+widest,total/Math.PI)*1.4
let angle=-Math.PI/2
groups.forEach((group)=>{const share=(group.halfWidth+group.halfHeight)/total*Math.PI*2;group.x=Math.cos(angle+share/2)*ring*stretch;group.y=Math.sin(angle+share/2)*ring;angle+=share})
const part=(first,second,firstWidth,firstHeight,secondWidth,secondHeight,fixed)=>{
const deltaX=second.x-first.x,deltaY=second.y-first.y
const overlapX=firstWidth+secondWidth-Math.abs(deltaX),overlapY=firstHeight+secondHeight-Math.abs(deltaY)
if(overlapX<=0||overlapY<=0)return
const share=fixed?1:0.5
if(overlapX<overlapY*stretch){const sign=deltaX>=0?1:-1;second.x+=sign*overlapX*share;if(!fixed)first.x-=sign*overlapX*share}
else{const sign=deltaY>=0?1:-1;second.y+=sign*overlapY*share;if(!fixed)first.y-=sign*overlapY*share}
}
const origin={x:0,y:0}
const settle=()=>{
for(let first=0;first<groups.length;first++){
const group=groups[first]
part(origin,group,OGC_ROOT_HALF_WIDTH,OGC_ROOT_HALF_HEIGHT,group.halfWidth,group.halfHeight,true)
for(let second=first+1;second<groups.length;second++){const other=groups[second];part(group,other,group.halfWidth+OGC_GROUP_GAP/2,group.halfHeight+OGC_GROUP_GAP/2,other.halfWidth+OGC_GROUP_GAP/2,other.halfHeight+OGC_GROUP_GAP/2,false)}
}
}
for(let step=0;step<260;step++){
const pull=0.06*(1-step/260)+0.004
groups.forEach((group)=>{group.x*=1-pull/stretch;group.y*=1-pull})
settle();settle()
}
for(let step=0;step<60;step++)settle()
groups.forEach((group)=>{group.x=ogcRound(group.x);group.y=ogcRound(group.y)})
return groups
}
function ogcGroupLayout(nodes,settings){
const core=ogcCore()
const state=settings||{}
const pins=state.pins&&typeof state.pins==="object"?state.pins:{}
const order=core.OSC_TYPES.map((type)=>type.id)
const rank=(type)=>{const position=order.indexOf(type);return position<0?order.length:position}
const byType=new Map()
let root=null
;(nodes||[]).forEach((node)=>{if(node.root){root=node;return}if(!byType.has(node.type))byType.set(node.type,[]);byType.get(node.type).push(node)})
const groups=Array.from(byType.keys()).sort((first,second)=>rank(first)-rank(second)||(first<second?-1:1)).map((type)=>{
const members=byType.get(type).slice().sort((first,second)=>(second.cluster?1:0)-(first.cluster?1:0)||(second.degree||0)-(first.degree||0)||ogcString(first.text||first.label).localeCompare(ogcString(second.text||second.label),undefined,{numeric:true,sensitivity:"base"})||(first.id<second.id?-1:1))
const tier=members.reduce((best,node)=>Math.min(best,node.cluster?3:Number(node.tier)||3),3)
const slots=ogcBlobSlots(members.length,state.aspect,tier===1?1.75:tier===2?1.3:1)
const folded=members.filter((node)=>node.cluster&&!node.fold)
const extra=folded.length?ogcRadius(folded[0])-14:0
const reachX=slots.reduce((most,slot)=>Math.max(most,Math.abs(slot[0])),0),reachY=slots.reduce((most,slot)=>Math.max(most,Math.abs(slot[1])),0)
const count=members.reduce((sum,node)=>sum+(node.cluster?node.count:1),0)
return {type,label:core.oscType(type).plural,count,folded:folded.length>0,foldable:count>=2,members,slots,halfWidth:ogcRound(reachX+OGC_GROUP_PAD_X+extra),halfHeight:ogcRound(reachY+OGC_GROUP_PAD_Y+extra),x:0,y:0}
})
const wanted=Math.max(1,Math.min(3,Number(state.aspect)||1.5))
let best=null,bestScore=-1
OGC_STRETCHES.forEach((stretch)=>{
ogcPackGroups(groups,stretch)
let left=-OGC_ROOT_HALF_WIDTH,right=OGC_ROOT_HALF_WIDTH,top=-OGC_ROOT_CLEARANCE,bottom=OGC_ROOT_CLEARANCE
groups.forEach((group)=>{left=Math.min(left,group.x-group.halfWidth);right=Math.max(right,group.x+group.halfWidth);top=Math.min(top,group.y-group.halfHeight-22);bottom=Math.max(bottom,group.y+group.halfHeight)})
const score=Math.min(wanted/(right-left),1/(bottom-top))
if(score>bestScore*1.02){bestScore=score;best=groups.map((group)=>[group.x,group.y])}
})
if(best)groups.forEach((group,position)=>{group.x=best[position][0];group.y=best[position][1]})
const positions={}
if(root)positions[root.id]=[0,0]
groups.forEach((group)=>{group.members.forEach((node,position)=>{positions[node.id]=[ogcRound(group.x+group.slots[position][0]),ogcRound(group.y+group.slots[position][1]-OGC_GROUP_LIFT)]})})
Object.keys(pins).forEach((id)=>{if(positions[id]&&Array.isArray(pins[id])&&isFinite(pins[id][0])&&isFinite(pins[id][1]))positions[id]=[Number(pins[id][0]),Number(pins[id][1])]})
return {positions,groups:groups.map((group)=>({type:group.type,label:group.label,count:group.count,folded:group.folded,foldable:group.foldable,halfWidth:group.halfWidth,halfHeight:group.halfHeight,x:group.x,y:group.y,members:group.members.map((node)=>node.id)}))}
}
function ogcGroupTitle(group){return group.label+"  "+group.count}
function ogcHitGroup(groups,pointX,pointY,scale){
const zoom=Number(scale)||1
for(let index=0;index<(groups||[]).length;index++){
const group=groups[index]
const width=Math.max(56,ogcGroupTitle(group).length*6.4+26)/zoom,height=20/zoom
const left=group.x-group.halfWidth,top=group.y-group.halfHeight-height
if(pointX>=left&&pointX<=left+width&&pointY>=top&&pointY<=top+height+4/zoom)return group
}
return null
}
function ogcFacts(node,settings){
const core=ogcCore()
const state=settings||{}
if(!node)return []
if(node.cluster)return [node.fold?"Click to unfold these items":"Click to open the group"]
const detail=node.detail||{}
const facts=[]
if(node.part!=="host")facts.push(core.oscConfidence(node.confidence).label+" confidence")
if(node.review)facts.push("needs review")
if(node.owned)facts.push(detail.admin?"owned, admin access":"owned")
if(node.severity)facts.push(node.severity+" severity")
if(detail.sub&&node.part==="host")facts.push(detail.sub)
if(detail.service_count)facts.push(core.oscPlural(detail.service_count,"service"))
if(detail.finding_count)facts.push(core.oscPlural(detail.finding_count,"finding"))
facts.push(core.oscPlural(node.degree||0,"link"))
if(node.loot)facts.push(core.oscPlural(node.loot,"credential")+" in Loot")
if(state.pinned)facts.push("pinned")
return facts
}
function ogcDescribe(node,settings){
const core=ogcCore()
if(!node)return ""
const state=settings||{}
if(node.cluster)return "Group of "+node.text+". Press Enter to open the group."
const parts=[core.oscType(node.type).label+" "+node.text]
if(node.root)parts.push("the profile itself")
if(node.part!=="host")parts.push("confidence "+core.oscConfidence(node.confidence).label.toLowerCase())
if(node.owned)parts.push("owned")
if(node.severity)parts.push(node.severity+" severity")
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
function ogcNotice(graph,shown){
const core=ogcCore()
const notes=[]
if(graph.truncated)notes.push({id:"truncated",text:"Showing "+graph.nodes.length+" of "+core.oscPlural(graph.total,"item")+"."})
if(shown&&shown.clustered)notes.push({id:"cluster",text:"Large groups are folded. Click a group to open it."})
if(graph.warning)notes.push({id:"warning",text:"Hosts, loot and findings could not be added: "+graph.warning})
return notes
}
function ogcZoomAt(view,factor,pointX,pointY){
const scale=Math.max(0.05,Math.min(4,view.scale*factor))
const ratio=scale/view.scale
return {scale,x:pointX-(pointX-view.x)*ratio,y:pointY-(pointY-view.y)*ratio}
}
function ogcToWorld(view,pointX,pointY){return [(pointX-view.x)/view.scale,(pointY-view.y)/view.scale]}
function ogcToScreen(view,point){return [point[0]*view.scale+view.x,point[1]*view.scale+view.y]}
const LoyaOsintGraphCore={OGC_NODES_DEFAULT,OGC_NODES_MAX,OGC_EDGES_MAX,OGC_HOPS_MAX,OGC_PINS_MAX,OGC_KINDS,OGC_ROOT_RADIUS,OGC_ORIGIN_STYLES,OGC_HOST_RELATIONS,OGC_FOLD_TOTAL,OGC_FOLD_MEMBERS,OGC_CELL_X,OGC_CELL_Y,OGC_GROUP_GAP,OGC_ROOT_CLEARANCE,OGC_ROOT_HALF_WIDTH,OGC_ROOT_HALF_HEIGHT,OGC_PATH_MESSAGES,OGC_REF_PATTERN,ogcKind,ogcRadius,ogcShape,ogcShapeOf,ogcReach,ogcDisplay,ogcNormalize,ogcDegrees,ogcRelabel,ogcCleanPins,ogcPinsEqual,ogcRequest,ogcVisible,ogcFoldTypes,ogcClusterId,ogcClusterType,ogcClusterize,ogcBends,ogcControl,ogcSegmentDistance,ogcHitNode,ogcHitEdge,ogcHitGroup,ogcRelationsOf,ogcRelationLabel,ogcFindPaths,ogcNeighbours,ogcDetail,ogcExtraFields,ogcExtraEntities,ogcHostDetails,ogcBlobSlots,ogcPackGroups,ogcGroupLayout,ogcGroupTitle,ogcFacts,ogcLabelBudget,ogcLabelPriority,ogcPath,ogcPairKey,ogcPathMarks,ogcPathText,ogcRelations,ogcDescribe,ogcEdgeText,ogcNotice,ogcZoomAt,ogcToWorld,ogcToScreen}
if(typeof window!=="undefined")window.LoyaOsintGraphCore=LoyaOsintGraphCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintGraphCore
