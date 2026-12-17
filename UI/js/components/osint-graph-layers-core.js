const OLC_ALL="all"
const OLC_LAYERS=[{id:"identity",label:"Identity",short:"Identity",hint:"Who is who: people, accounts, handles, emails and phones"},{id:"infrastructure",label:"Infrastructure",short:"Infra",hint:"What runs where: domains, hosts, addresses and certificates"},{id:"organisation",label:"Organisation",short:"Org",hint:"Who belongs to what: works for, member of, owns"},{id:"location",label:"Location",short:"Place",hint:"Where: lives at, seen at, office"},{id:"evidence",label:"Evidence",short:"Evidence",hint:"Where it was found: documents, images, breaches and findings"},{id:"network",label:"Network",short:"Net",hint:"Scan data: devices, their open ports and services, and the subnets they sit in"},{id:"other",label:"Other",short:"Other",hint:"Links with no layer yet"}]
const OLC_RELATION_LAYER={has_email:"identity",has_phone:"identity",has_account:"identity",uses_username:"identity",same_as:"identity",resolves_to:"infrastructure",announced_by:"infrastructure",issued_for:"infrastructure",runs_service:"network",in_segment:"network",in_domain:"infrastructure",works_on:"infrastructure",works_for:"organisation",member_of:"organisation",owns_domain:"organisation",registered_to:"organisation",lives_at:"location",seen_at:"location",located_at:"location",office_at:"location",authored:"evidence",appears_in:"evidence",mentions:"evidence",affects:"evidence",found_on:"evidence",found_in:"evidence",image_of:"evidence",document_of:"evidence",source_of:"evidence"}
const OLC_RING=156
const OLC_ARC=112
const OLC_COMPONENT_GAP=40
const OLC_PITCH_MIN=0.32
const OLC_PITCH_MAX=1.2
const OLC_YAW_MAX=1.25
const OLC_CAMERA={yaw:-0.5,pitch:0.5,zoom:1,panX:0,panY:0}
const OLC_PLANE_GAP=0.4
const OLC_PLANE_REACH=1.16
const OLC_GRID_STEP=0.29
const OLC_SCENE_CAP=260
const OLC_LABEL_CAP=90
const OLC_PILL_EDGES=70
const OLC_DOT_EDGES=90
const OLC_DOT_TIME=2600
const OLC_GLOW_NODES=320
const OLC_SUB_NODES=220
const OLC_CURVE=0.55
const OLC_CURVE_EDGES=1500
function olcText(value){return value===undefined||value===null?"":String(value)}
function olcRound(value){return Math.round(value*100)/100}
function olcLayerIds(){return OLC_LAYERS.map((layer)=>layer.id)}
function olcLayerInfo(id){return OLC_LAYERS.find((layer)=>layer.id===id)||(id===OLC_ALL?{id:OLC_ALL,label:"All",hint:"Every connection"}:OLC_LAYERS[OLC_LAYERS.length-1])}
function olcLayerOf(edge){
const given=olcText(edge&&edge.category)
if(given&&OLC_LAYERS.some((layer)=>layer.id===given))return given
const relation=olcText(edge&&edge.relation).trim().toLowerCase()
return Object.prototype.hasOwnProperty.call(OLC_RELATION_LAYER,relation)?OLC_RELATION_LAYER[relation]:"other"
}
function olcCounts(edges){
const counts={}
let total=0
;(edges||[]).forEach((edge)=>{const layer=olcLayerOf(edge),weight=Math.max(1,Number(edge.count)||1);counts[layer]=(counts[layer]||0)+weight;total+=weight})
return [{id:OLC_ALL,label:"All",short:"All",hint:"Every connection",count:total}].concat(OLC_LAYERS.filter((layer)=>counts[layer.id]>0).map((layer)=>({id:layer.id,label:layer.label,short:layer.short,hint:layer.hint,count:counts[layer.id]})))
}
function olcSplit(nodes,edges,layer){
if(!layer||layer===OLC_ALL)return {nodes:nodes||[],edges:edges||[]}
const kept=(edges||[]).filter((edge)=>olcLayerOf(edge)===layer)
const touched=new Set()
kept.forEach((edge)=>{touched.add(edge.source);touched.add(edge.target)})
return {nodes:(nodes||[]).filter((node)=>touched.has(node.id)),edges:kept}
}
function olcDashed(edge){return !!edge&&(edge.origin==="derived"||edge.suggested===true||edge.confidence==="low")}
function olcAdjacency(nodes,edges){
const around=new Map()
;(nodes||[]).forEach((node)=>around.set(node.id,[]))
;(edges||[]).forEach((edge)=>{if(!around.has(edge.source)||!around.has(edge.target)||edge.source===edge.target)return;around.get(edge.source).push(edge.target);around.get(edge.target).push(edge.source)})
return around
}
function olcFocusLayout(nodes,edges,settings){
const state=settings||{}
const list=(nodes||[]).slice()
const around=olcAdjacency(list,edges)
const degree=(id)=>around.get(id).length
const order=list.map((node)=>node.id).sort((first,second)=>(first===state.root?-1:0)-(second===state.root?-1:0)||degree(second)-degree(first)||(first<second?-1:first>second?1:0))
const seen=new Set(),components=[]
order.forEach((start)=>{
if(seen.has(start))return
const children=new Map([[start,[]]]),levels=[[start]]
seen.add(start)
let front=[start]
while(front.length){
const next=[]
front.forEach((id)=>{
Array.from(new Set(around.get(id))).sort((first,second)=>degree(second)-degree(first)||(first<second?-1:1)).forEach((other)=>{if(seen.has(other))return;seen.add(other);children.get(id).push(other);children.set(other,[]);next.push(other)})
})
if(next.length)levels.push(next)
front=next
}
const weight=new Map()
for(let level=levels.length-1;level>=0;level--)levels[level].forEach((id)=>weight.set(id,Math.max(1,children.get(id).reduce((sum,child)=>sum+weight.get(child),0))))
const radii=[0]
for(let level=1;level<levels.length;level++)radii.push(Math.max(radii[level-1]+OLC_RING,levels[level].length*OLC_ARC/(Math.PI*2)))
const local={}
const place=(id,level,from,to)=>{
const angle=(from+to)/2
local[id]=level===0?[0,0]:[Math.cos(angle)*radii[level],Math.sin(angle)*radii[level]]
let cursor=from
const total=children.get(id).reduce((sum,child)=>sum+weight.get(child),0)||1
children.get(id).forEach((child)=>{const share=(to-from)*weight.get(child)/total;place(child,level+1,cursor,cursor+share);cursor+=share})
}
place(start,0,-Math.PI/2,Math.PI*1.5)
let minX=0,maxX=0,minY=0,maxY=0
Object.keys(local).forEach((id)=>{minX=Math.min(minX,local[id][0]);maxX=Math.max(maxX,local[id][0]);minY=Math.min(minY,local[id][1]);maxY=Math.max(maxY,local[id][1])})
components.push({local,minX,minY,width:maxX-minX+OLC_ARC,height:maxY-minY+OLC_ARC})
})
const aspect=Math.max(1,Math.min(3,Number(state.aspect)||1.5))
const area=components.reduce((sum,component)=>sum+(component.width+OLC_COMPONENT_GAP)*(component.height+OLC_COMPONENT_GAP),0)
const widest=components.reduce((most,component)=>Math.max(most,component.width),0)
const rowWidth=Math.max(widest,Math.sqrt(area*aspect))
const positions={}
let cursorX=0,cursorY=0,rowHeight=0
components.slice().sort((first,second)=>second.height-first.height||second.width-first.width).forEach((component)=>{
if(cursorX>0&&cursorX+component.width>rowWidth){cursorX=0;cursorY+=rowHeight+OLC_COMPONENT_GAP;rowHeight=0}
Object.keys(component.local).forEach((id)=>{positions[id]=[component.local[id][0]-component.minX+cursorX,component.local[id][1]-component.minY+cursorY]})
cursorX+=component.width+OLC_COMPONENT_GAP
rowHeight=Math.max(rowHeight,component.height)
})
let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity
Object.keys(positions).forEach((id)=>{left=Math.min(left,positions[id][0]);right=Math.max(right,positions[id][0]);top=Math.min(top,positions[id][1]);bottom=Math.max(bottom,positions[id][1])})
Object.keys(positions).forEach((id)=>{positions[id]=[olcRound(positions[id][0]-(left+right)/2),olcRound(positions[id][1]-(top+bottom)/2)]})
return {positions,groups:[],components:components.length}
}
function olcDetailLine(node,edges,byId,layer){
if(!node||!layer||layer===OLC_ALL)return ""
const mine=(edges||[]).filter((edge)=>(edge.source===node.id||edge.target===node.id)&&olcLayerOf(edge)===layer)
if(!mine.length)return ""
const name=(id)=>{const found=byId&&typeof byId.get==="function"?byId.get(id):null;return found?olcText(found.text||found.label):"hidden item"}
if(mine.length===1){const edge=mine[0];return edge.source===node.id?olcText(edge.label)+" "+name(edge.target):name(edge.source)+" "+olcText(edge.label)}
const labels=Array.from(new Set(mine.map((edge)=>olcText(edge.label))))
return labels.length===1?mine.length+" x "+labels[0]:mine.length+" "+olcLayerInfo(layer).label.toLowerCase()+" links"
}
function olcPalette(types,counts,query){
const wanted=olcText(query).trim().toLowerCase()
return (types||[]).filter((item)=>item&&item.key&&(!wanted||olcText(item.label).toLowerCase().indexOf(wanted)>=0||olcText(item.key).toLowerCase().indexOf(wanted)>=0)).map((item)=>({key:item.key,type:item.type||item.key,label:olcText(item.label)||item.key,icon:olcText(item.icon)||"other",count:Math.max(0,Number(counts&&counts[item.type||item.key])||0)}))
}
function olcDropPlan(key,point,size,hit){
const type=olcText(key).trim().toLowerCase()
if(!/^[a-z_]{1,40}$/.test(type)||!Array.isArray(point)||!size)return null
if(!isFinite(point[0])||!isFinite(point[1])||point[0]<0||point[1]<0||point[0]>size.width||point[1]>size.height)return null
const node=hit&&hit.node&&!hit.node.cluster?hit.node:null
return {type,point:[point[0],point[1]],source:node?node.id:""}
}
function olcZoomText(scale){return Math.round(Math.max(0,Number(scale)||0)*100)+"%"}
function olcPlural(count,word){return count+" "+word+(count===1?"":"s")}
function olcStatus(state){
const info=state||{}
const parts=[olcPlural(Math.max(0,Number(info.nodes)||0),"node"),olcPlural(Math.max(0,Number(info.links)||0),"link")]
if(info.layer&&info.layer!==OLC_ALL)parts.unshift(olcLayerInfo(info.layer).label+" layer")
if(Number(info.held)>0)parts.push(info.held+" held for review")
if(Number(info.unchecked)>0)parts.push(info.unchecked+" to check")
if(info.capped)parts.push("3D shows the most connected items")
return parts.join(" · ")
}
function olcCamera(raw){
const source=raw&&typeof raw==="object"?raw:{}
const number=(value,fallback)=>{const found=Number(value);return isFinite(found)&&value!==null&&value!==undefined&&typeof value!=="boolean"?found:fallback}
return {yaw:Math.max(-OLC_YAW_MAX,Math.min(OLC_YAW_MAX,number(source.yaw,OLC_CAMERA.yaw))),pitch:Math.max(OLC_PITCH_MIN,Math.min(OLC_PITCH_MAX,number(source.pitch,OLC_CAMERA.pitch))),zoom:Math.max(0.3,Math.min(6,number(source.zoom,1))),panX:number(source.panX,0),panY:number(source.panY,0)}
}
function olcRotate(camera,deltaX,deltaY){return olcCamera({yaw:camera.yaw+deltaX*0.006,pitch:camera.pitch+deltaY*0.005,zoom:camera.zoom,panX:camera.panX,panY:camera.panY})}
function olcProject(point,camera,frame){
const cosine=Math.cos(camera.yaw),sine=Math.sin(camera.yaw)
const across=point[0]*cosine-point[1]*sine,deep=point[0]*sine+point[1]*cosine
const tilt=Math.sin(camera.pitch),lift=Math.cos(camera.pitch)
const height=point[2]||0
return [frame.x+across*frame.scale,frame.y+(deep*tilt-height*lift)*frame.scale,deep*lift+height*tilt]
}
function olcNormalize(positions,ids){
let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity
const list=(ids||Object.keys(positions||{})).filter((id)=>positions&&Array.isArray(positions[id])&&isFinite(positions[id][0])&&isFinite(positions[id][1]))
list.forEach((id)=>{left=Math.min(left,positions[id][0]);right=Math.max(right,positions[id][0]);top=Math.min(top,positions[id][1]);bottom=Math.max(bottom,positions[id][1])})
const points={}
if(!list.length)return {points,ratio:0.62}
const width=Math.max(1,right-left),height=Math.max(1,bottom-top)
const ratio=Math.max(0.5,Math.min(1,height/width))
const half=Math.max(width/2,height/2/ratio)
list.forEach((id)=>{points[id]=[Math.round((positions[id][0]-(left+right)/2)/half*10000)/10000,Math.round((positions[id][1]-(top+bottom)/2)/half*10000)/10000]})
return {points,ratio}
}
function olcCurve(from,to,bend){
const deltaX=to[0]-from[0],deltaY=to[1]-from[1]
const length=Math.sqrt(deltaX*deltaX+deltaY*deltaY)||1
const push=(Number(bend)||0)*Math.min(46,length*0.16)
const control=[(from[0]+to[0])/2-deltaY/length*push,(from[1]+to[1])/2+deltaX/length*push]
return {control,middle:[olcRound(from[0]*0.25+control[0]*0.5+to[0]*0.25),olcRound(from[1]*0.25+control[1]*0.5+to[1]*0.25)],path:"M"+olcRound(from[0])+" "+olcRound(from[1])+"Q"+olcRound(control[0])+" "+olcRound(control[1])+" "+olcRound(to[0])+" "+olcRound(to[1])}
}
function olcAlong(from,control,to,share){
const rest=1-share
return [rest*rest*from[0]+2*rest*share*control[0]+share*share*to[0],rest*rest*from[1]+2*rest*share*control[1]+share*share*to[1]]
}
function olcBendFor(edge){return edge.source<edge.target?OLC_CURVE:-OLC_CURVE}
function olcSceneLayers(edges,active,flat){
if(flat)return [{id:active&&active.length===1?active[0]:OLC_ALL}]
const found=olcCounts(edges).filter((row)=>row.id!==OLC_ALL)
return found.filter((row)=>!active||!active.length||active.indexOf(row.id)>=0)
}
function olcScene(data,settings){
const source=data||{},state=settings||{}
const nodes=source.nodes||[],edges=source.edges||[]
const camera=state.flat?{yaw:0,pitch:Math.PI/2,zoom:olcCamera(state.camera).zoom,panX:olcCamera(state.camera).panX,panY:olcCamera(state.camera).panY}:olcCamera(state.camera)
const width=Math.max(40,Number(state.width)||800),height=Math.max(40,Number(state.height)||500)
const hidden=new Set(state.hidden||[])
const active=Array.isArray(state.layers)?state.layers.filter((id)=>id!==OLC_ALL):[]
const layers=olcSceneLayers(edges,active,state.flat===true)
const byId=new Map(nodes.map((node)=>[node.id,node]))
const flatLayer=state.flat&&layers[0].id!==OLC_ALL?layers[0].id:""
const flatEdges=state.flat?edges.filter((edge)=>!flatLayer||olcLayerOf(edge)===flatLayer):[]
const flatIds=state.flat?(flatLayer?Array.from(new Set(flatEdges.reduce((list,edge)=>list.concat([edge.source,edge.target]),[]))):nodes.map((node)=>node.id)):null
const planeIds=state.flat?null:Array.from(new Set(edges.filter((edge)=>layers.some((layer)=>layer.id===olcLayerOf(edge))&&!hidden.has(olcLayerOf(edge))).reduce((list,edge)=>list.concat([edge.source,edge.target]),[])))
const normal=olcNormalize(source.positions,flatIds||(planeIds.length?planeIds:nodes.map((node)=>node.id)))
const reachX=OLC_PLANE_REACH,reachY=OLC_PLANE_REACH*normal.ratio
const count=layers.length
const heights=layers.map((layer,position)=>state.flat?0:((count-1)/2-position)*OLC_PLANE_GAP)
const unit={x:0,y:0,scale:1}
let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity
heights.forEach((level)=>{[[-reachX,-reachY],[reachX,-reachY],[reachX,reachY],[-reachX,reachY]].forEach((corner)=>{const point=olcProject([corner[0],corner[1],level],camera,unit);left=Math.min(left,point[0]);right=Math.max(right,point[0]);top=Math.min(top,point[1]);bottom=Math.max(bottom,point[1])})})
if(left===Infinity){left=-1;right=1;top=-1;bottom=1}
const padX=state.flat?70:190,padY=state.flat?60:56
const scale=Math.max(8,Math.min((width-padX*2)/Math.max(0.01,right-left),(height-padY*2)/Math.max(0.01,bottom-top)))*camera.zoom
const frame={x:width/2-(left+right)/2*scale+camera.panX+(state.flat?0:36),y:height/2-(top+bottom)/2*scale+camera.panY,scale}
const cap=Math.max(10,Number(state.cap)||OLC_SCENE_CAP)
const share=Math.max(6,Math.floor(cap/Math.max(1,count)))
const scene={planes:[],nodes:[],edges:[],risers:[],frame,capped:false,flat:state.flat===true}
const spots=new Map()
layers.forEach((layer,position)=>{
const level=heights[position]
const mine=state.flat?flatEdges:edges.filter((edge)=>olcLayerOf(edge)===layer.id)
const off=hidden.has(layer.id)
if(!state.flat){
const corners=[[-reachX,-reachY],[reachX,-reachY],[reachX,reachY],[-reachX,reachY]].map((corner)=>olcProject([corner[0],corner[1],level],camera,frame))
let grid=""
for(let step=-reachX+OLC_GRID_STEP;step<reachX-0.01;step+=OLC_GRID_STEP){const from=olcProject([step,-reachY,level],camera,frame),to=olcProject([step,reachY,level],camera,frame);grid+="M"+olcRound(from[0])+" "+olcRound(from[1])+"L"+olcRound(to[0])+" "+olcRound(to[1])}
for(let step=-reachY+OLC_GRID_STEP;step<reachY-0.01;step+=OLC_GRID_STEP){const from=olcProject([-reachX,step,level],camera,frame),to=olcProject([reachX,step,level],camera,frame);grid+="M"+olcRound(from[0])+" "+olcRound(from[1])+"L"+olcRound(to[0])+" "+olcRound(to[1])}
const lowest=corners.reduce((best,corner)=>corner[0]<best[0]?corner:best,corners[0])
scene.planes.push({id:layer.id,label:layer.label,count:layer.count,off,points:corners.map((corner)=>olcRound(corner[0])+","+olcRound(corner[1])).join(" "),grid,labelAt:[olcRound(lowest[0]-12),olcRound(lowest[1])]})
}
if(off)return
const touched=new Map()
if(state.flat)(flatIds||[]).forEach((id)=>touched.set(id,0))
mine.forEach((edge)=>{touched.set(edge.source,(touched.get(edge.source)||0)+1);touched.set(edge.target,(touched.get(edge.target)||0)+1)})
let ids=Array.from(touched.keys()).filter((id)=>byId.has(id)&&normal.points[id])
const limit=state.flat?cap:share
if(ids.length>limit){scene.capped=true;ids=ids.sort((first,second)=>(byId.get(second).root?1:0)-(byId.get(first).root?1:0)||touched.get(second)-touched.get(first)||(first<second?-1:1)).slice(0,limit)}
const shown=new Set(ids)
ids.forEach((id)=>{
const point=olcProject([normal.points[id][0],normal.points[id][1],level],camera,frame)
const node=byId.get(id)
scene.nodes.push({key:id+"@"+layer.id,id,layer:layer.id,x:olcRound(point[0]),y:olcRound(point[1]),depth:point[2],links:touched.get(id)||0,node})
if(!spots.has(id))spots.set(id,[])
spots.get(id).push(point)
})
mine.forEach((edge)=>{
if(!shown.has(edge.source)||!shown.has(edge.target))return
const from=olcProject([normal.points[edge.source][0],normal.points[edge.source][1],level],camera,frame),to=olcProject([normal.points[edge.target][0],normal.points[edge.target][1],level],camera,frame)
const curve=olcCurve(from,to,olcBendFor(edge))
scene.edges.push({key:edge.id+"@"+layer.id,id:edge.id,layer:olcLayerOf(edge),plane:layer.id,path:curve.path,middle:curve.middle,dashed:olcDashed(edge),edge})
})
})
spots.forEach((points,id)=>{for(let index=1;index<points.length;index++)scene.risers.push({key:id+"#"+index,id,path:"M"+olcRound(points[index-1][0])+" "+olcRound(points[index-1][1])+"L"+olcRound(points[index][0])+" "+olcRound(points[index][1])})})
scene.nodes.sort((first,second)=>first.depth-second.depth)
return scene
}
function olcNodeSize(node){
const base=node&&node.root?17:node&&(node.type==="organization"||node.type==="target")?14:11
return base+Math.min(5,Math.sqrt(Math.max(0,Number(node&&node.degree)||0))*1.1)
}
function olcBoost(node){return node&&!node.cluster&&!node.root?Math.min(4,Math.sqrt(Math.max(0,Number(node.degree)||0))*0.9):0}
function olcTrim(text,limit){const value=olcText(text),cap=Math.max(2,Number(limit)||24);return value.length<=cap?value:value.slice(0,cap-1).replace(/\s+$/,"")+"…"}
const LoyaOsintLayersCore={OLC_ALL,OLC_LAYERS,OLC_RELATION_LAYER,OLC_CAMERA,OLC_PITCH_MIN,OLC_PITCH_MAX,OLC_YAW_MAX,OLC_SCENE_CAP,OLC_LABEL_CAP,OLC_PILL_EDGES,OLC_DOT_EDGES,OLC_DOT_TIME,OLC_GLOW_NODES,OLC_SUB_NODES,OLC_CURVE,OLC_CURVE_EDGES,olcLayerIds,olcLayerInfo,olcLayerOf,olcCounts,olcSplit,olcDashed,olcFocusLayout,olcDetailLine,olcPalette,olcDropPlan,olcZoomText,olcStatus,olcCamera,olcRotate,olcProject,olcNormalize,olcCurve,olcAlong,olcBendFor,olcScene,olcNodeSize,olcBoost,olcTrim}
if(typeof window!=="undefined")window.LoyaOsintLayersCore=LoyaOsintLayersCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintLayersCore
