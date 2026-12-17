const OOC_FOOT=54
const OOC_ROW_STEP=92
const OOC_RING_GAP=112
const OOC_FIRST_RING=190
const OOC_CHILD_SHARE=0.6
const OOC_RING_GROW=320
const OOC_CHILD_SPAN=Math.PI*0.8
const OOC_CHAIN_MAX=400
const OOC_HALO_GAP=140
const OOC_FOLD_PREFIX="fold:"
const OOC_FOLD_MIN=2
const OOC_BAND_PREFIX="band:"
const OOC_BAND_MIN=4
const OOC_BUSY_LINKS=150
const OOC_HUBS_MAX=120
const OOC_HUB_DEGREE=3
const OOC_LOD_HIDE=0.3
const OOC_LOD_SHOW=0.52
const OOC_FOCUS_HOPS=2
const OOC_HERO_MIN=3
const OOC_HERO_MAX=12
const OOC_TIER_RADIUS={1:36,2:22}
const OOC_ROOT_RADIUS=40
const OOC_PILL_SHARES=[0.5,0.4,0.6,0.3,0.7,0.22,0.78]
const OOC_SUMMARY_LINES=4
const OOC_SUMMARY_MAX=220
const OOC_LEAD_TYPES=["person","organization","target"]
function oocText(value){return value===undefined||value===null?"":String(value)}
function oocCompare(first,second){return first<second?-1:first>second?1:0}
function oocRound(value){return Math.round(value*10)/10}
function oocPlural(count,word,many){return count+" "+(count===1?word:many||word+"s")}
function oocRootLink(edge,root){return !!root&&!!edge&&edge.origin==="structural"&&(edge.source===root||edge.target===root)}
function oocFoot(radius){const size=Number(radius)||14;return size<20?OOC_FOOT:size+44}
function oocAround(nodes,edges,root){
const around=new Map()
;(nodes||[]).forEach((node)=>around.set(node.id,new Map()))
;(edges||[]).forEach((edge)=>{
if(!around.has(edge.source)||!around.has(edge.target)||edge.source===edge.target)return
const soft=oocRootLink(edge,root),weight=Math.max(1,Number(edge.count)||1)
;[[edge.source,edge.target],[edge.target,edge.source]].forEach((pair)=>{
const found=around.get(pair[0]).get(pair[1])
if(found){found.weight+=weight;found.soft=found.soft&&soft}
else around.get(pair[0]).set(pair[1],{weight,soft})
})
})
return around
}
function oocTree(nodes,edges,settings){
const state=settings||{}
const list=nodes||[]
const byId=new Map(list.map((node)=>[node.id,node]))
const root=byId.has(state.root)?state.root:""
const around=oocAround(list,edges,root)
const degree=(id)=>around.get(id).size
const order=Array.isArray(state.order)?state.order:[]
const typeRank=(id)=>{const position=order.indexOf(byId.get(id).type);return position<0?order.length:position}
const strongest=(first,second)=>degree(second)-degree(first)||oocCompare(first,second)
const stronger=(first,second)=>degree(first)>degree(second)||(degree(first)===degree(second)&&first<second)
const ids=list.map((node)=>node.id).sort(strongest)
const centre=byId.has(state.centre)?state.centre:root||ids[0]||""
const parent=new Map(),depth=new Map(),children=new Map(ids.map((id)=>[id,[]])),loose=new Set()
if(!centre)return {centre:"",root,parent,depth,children,loose,around,order:[],deepest:0}
const attach=(id,to)=>{parent.set(id,to);depth.set(id,to===""?0:depth.get(to)+1);if(to!=="")children.get(to).push(id)}
const grow=(start)=>{
let front=start
while(front.length){
const next=[]
front.forEach((id)=>Array.from(around.get(id).keys()).sort(strongest).forEach((other)=>{if(parent.has(other))return;attach(other,id);next.push(other)}))
front=next
}
}
attach(centre,"")
const near=Array.from(around.get(centre).keys()).sort(strongest)
const nearSet=new Set(near)
const hang=new Map()
if(centre===root&&state.hang!==false)near.forEach((id)=>{
if(!around.get(centre).get(id).soft||around.get(id).size>3||OOC_LEAD_TYPES.indexOf(byId.get(id).type)>=0)return
let best=""
around.get(id).forEach((link,other)=>{if(other===centre||!nearSet.has(other)||!stronger(other,id))return;if(!best||stronger(other,best))best=other})
if(best)hang.set(id,best)
})
near.forEach((id)=>attach(id,hang.get(id)||centre))
grow(near)
ids.forEach((id)=>{if(parent.has(id))return;loose.add(id);attach(id,centre);grow([id])})
const cross=new Map()
;(edges||[]).forEach((edge)=>{
let first=edge.source,second=edge.target
if(!parent.has(first)||!parent.has(second)||first===second||parent.get(first)===second||parent.get(second)===first)return
while(depth.get(first)>depth.get(second))first=parent.get(first)
while(depth.get(second)>depth.get(first))second=parent.get(second)
if(first===second)return
while(parent.get(first)!==parent.get(second)){first=parent.get(first);second=parent.get(second)}
const host=parent.get(first)
if(!cross.has(host))cross.set(host,new Map())
const table=cross.get(host)
;[[first,second],[second,first]].forEach((pair)=>{if(!table.has(pair[0]))table.set(pair[0],new Map());table.get(pair[0]).set(pair[1],(table.get(pair[0]).get(pair[1])||0)+1)})
})
const sibling=(first,second)=>(loose.has(first)?1:0)-(loose.has(second)?1:0)||typeRank(first)-typeRank(second)||degree(second)-degree(first)||oocCompare(first,second)
children.forEach((kids,id)=>{
kids.sort(sibling)
const table=cross.get(id)
if(!table||kids.length<3||kids.length>OOC_CHAIN_MAX)return
const out=[]
let start=0
while(start<kids.length){
let end=start+1
while(end<kids.length&&byId.get(kids[end]).type===byId.get(kids[start]).type&&loose.has(kids[end])===loose.has(kids[start]))end++
const left=kids.slice(start,end),run=[left.shift()]
while(left.length){
const links=table.get(run[run.length-1])
let pick=0,best=0
if(links)left.forEach((other,position)=>{const weight=links.get(other)||0;if(weight>best){best=weight;pick=position}})
run.push(left.splice(pick,1)[0])
}
run.forEach((item)=>out.push(item))
start=end
}
children.set(id,out)
})
const walk=[centre]
let deepest=0
for(let index=0;index<walk.length;index++){const id=walk[index];deepest=Math.max(deepest,depth.get(id));children.get(id).forEach((child)=>walk.push(child))}
return {centre,root,parent,depth,children,loose,around,order:walk,deepest}
}
function oocRadial(nodes,edges,settings){
const state=settings||{}
const list=nodes||[]
const byId=new Map(list.map((node)=>[node.id,node]))
const tree=oocTree(list,edges,state)
const empty={positions:{},groups:[],rings:[],sectors:[],centre:"",parents:{},depths:{},outer:0}
if(!tree.centre)return empty
const radius=typeof state.radius==="function"?state.radius:(node)=>Number(node&&node.radius)||14
const foot=new Map(list.map((node)=>[node.id,oocFoot(radius(node))]))
const weight=new Map(),size=new Map()
for(let index=tree.order.length-1;index>=0;index--){
const id=tree.order[index],kids=tree.children.get(id)
weight.set(id,Math.max(foot.get(id)*2,kids.reduce((sum,child)=>sum+weight.get(child),0)*OOC_CHILD_SHARE))
size.set(id,1+kids.reduce((sum,child)=>sum+size.get(child),0))
}
const from=new Map(),to=new Map(),angle=new Map()
from.set(tree.centre,-Math.PI/2);to.set(tree.centre,Math.PI*1.5);angle.set(tree.centre,0)
const levels=[]
tree.order.forEach((id)=>{
const level=tree.depth.get(id)
;(levels[level]||(levels[level]=[])).push(id)
const kids=tree.children.get(id)
if(!kids.length)return
let start=from.get(id),span=to.get(id)-from.get(id)
if(level>0&&span>OOC_CHILD_SPAN){start+=(span-OOC_CHILD_SPAN)/2;span=OOC_CHILD_SPAN}
const total=kids.reduce((sum,child)=>sum+weight.get(child),0)||1
kids.forEach((child)=>{const share=span*weight.get(child)/total;from.set(child,start);to.set(child,start+share);angle.set(child,start+share/2);start+=share})
})
const positions={},rings=[]
positions[tree.centre]=[0,0]
let outer=foot.get(tree.centre)
for(let level=1;level<levels.length;level++){
const members=levels[level].slice().sort((first,second)=>angle.get(first)-angle.get(second)||oocCompare(first,second))
const largest=members.reduce((most,id)=>Math.max(most,foot.get(id)),0)
let need=0
members.forEach((id,position)=>{if(members.length<2)return;const other=members[(position+1)%members.length];const gap=position+1<members.length?angle.get(other)-angle.get(id):angle.get(other)+Math.PI*2-angle.get(id);need=Math.max(need,(foot.get(id)+foot.get(other))/Math.max(1e-6,2*Math.sin(Math.min(Math.PI,gap)/2))*1.02)})
const least=Math.max(level===1?OOC_FIRST_RING:0,outer+(level===1?56:OOC_RING_GAP)+(largest-OOC_FOOT))
const base=Math.max(least,Math.min(need,least+OOC_RING_GROW))
const step=Math.max(OOC_ROW_STEP,largest*1.7)
const rows=[]
members.forEach((id)=>{
const turn=angle.get(id),reach=foot.get(id)
for(let row=0;;row++){
const distance=base+row*step,half=Math.asin(Math.min(1,reach/distance))
const held=rows[row]
if(held&&(turn-half<held.last-1e-9||turn+half>held.first+Math.PI*2+1e-9))continue
if(held)held.last=turn+half;else rows[row]={first:turn-half,last:turn+half}
positions[id]=[oocRound(Math.cos(turn)*distance),oocRound(Math.sin(turn)*distance)]
break
}
})
const far=base+(rows.length-1)*step
rings.push({depth:level,radius:oocRound(base),outer:oocRound(far),rows:rows.length})
outer=far+largest
}
const sectors=[]
tree.children.get(tree.centre).forEach((id)=>{
const type=tree.loose.has(id)?"":byId.get(id).type
const last=sectors[sectors.length-1]
if(last&&last.type===type){last.to=to.get(id);last.count+=size.get(id);last.members.push(id)}
else sectors.push({type,from:from.get(id),to:to.get(id),count:size.get(id),members:[id]})
})
const parents={},depths={}
tree.order.forEach((id)=>{parents[id]=tree.parent.get(id);depths[id]=tree.depth.get(id)})
return {positions,groups:[],rings,sectors,centre:tree.centre,parents,depths,outer:oocRound(outer)}
}
function oocWithPins(layout,pins){
const positions=Object.assign({},layout.positions)
Object.keys(pins||{}).forEach((id)=>{const point=pins[id];if(positions[id]&&Array.isArray(point)&&isFinite(point[0])&&isFinite(point[1]))positions[id]=[Number(point[0]),Number(point[1])]})
return Object.assign({},layout,{positions})
}
function oocHalo(inner,base,settings){
const positions=Object.assign({},inner.positions)
const push=inner.outer+(Number(settings&&settings.gap)||OOC_HALO_GAP)
Object.keys(base||{}).sort().forEach((id)=>{
if(positions[id])return
const point=base[id],reach=Math.hypot(point[0],point[1])
const unit=reach>1?[point[0]/reach,point[1]/reach]:[1,0]
positions[id]=[oocRound(unit[0]*(push+reach)),oocRound(unit[1]*(push+reach))]
})
return Object.assign({},inner,{positions})
}
function oocOverlaps(positions,nodes,settings){
const state=settings||{}
const radius=typeof state.radius==="function"?state.radius:(node)=>Number(node&&node.radius)||14
const pad=state.pad===undefined?20:Number(state.pad)
const items=(nodes||[]).filter((node)=>positions[node.id]).map((node)=>({id:node.id,x:positions[node.id][0],y:positions[node.id][1],reach:radius(node)}))
const cell=Math.max(40,items.reduce((most,item)=>Math.max(most,item.reach),0)*2+pad)
const grid=new Map()
const found=[]
items.forEach((item)=>{
const column=Math.floor(item.x/cell),row=Math.floor(item.y/cell)
for(let stepX=-1;stepX<=1;stepX++)for(let stepY=-1;stepY<=1;stepY++){
const bucket=grid.get((column+stepX)+":"+(row+stepY))
if(bucket)bucket.forEach((other)=>{if(Math.hypot(item.x-other.x,item.y-other.y)<item.reach+other.reach+pad)found.push([other.id,item.id])})
}
const key=column+":"+row
if(!grid.has(key))grid.set(key,[])
grid.get(key).push(item)
})
return found
}
function oocLeafFold(nodes,edges,settings){
const state=settings||{}
const list=nodes||[],links=edges||[]
const byId=new Map(list.map((node)=>[node.id,node]))
const root=byId.has(state.root)?state.root:""
const keep=state.keep instanceof Set?state.keep:new Set()
const open=state.open instanceof Set?state.open:new Set()
const least=Math.max(2,Number(state.min)||OOC_FOLD_MIN)
const plural=typeof state.plural==="function"?state.plural:(type)=>type+"s"
const near=new Map()
links.forEach((edge)=>{
if(!byId.has(edge.source)||!byId.has(edge.target)||edge.source===edge.target||oocRootLink(edge,root))return
;[[edge.source,edge.target],[edge.target,edge.source]].forEach((pair)=>{if(!near.has(pair[0]))near.set(pair[0],new Set());near.get(pair[0]).add(pair[1])})
})
const single=(id)=>{const found=near.get(id);return found&&found.size===1?found.values().next().value:""}
const groups=new Map()
list.forEach((node)=>{
if(node.root||node.cluster||node.id===root)return
const host=single(node.id)
if(!host||host===root||byId.get(host).cluster||single(host)===node.id)return
const key=OOC_FOLD_PREFIX+host+"|"+node.type
if(!groups.has(key))groups.set(key,{id:key,parent:host,type:node.type,members:[]})
groups.get(key).members.push(node)
})
const folded=new Map(),badges=[],possible=[]
groups.forEach((group)=>{
if(group.members.length<least)return
possible.push(group.id)
if(open.has(group.id)||group.members.some((node)=>keep.has(node.id)))return
group.members.forEach((node)=>folded.set(node.id,group.id))
const count=group.members.length,label="+"+count+" "+(count===1?group.type:plural(group.type)).toLowerCase()
badges.push({id:group.id,type:group.type,label,text:label,confidence:"unrated",review:group.members.some((node)=>node.review),sources:[],loot:0,root:false,cluster:true,fold:true,parent:group.parent,count,members:group.members.map((node)=>node.id),degree:1,part:"osint",detail:null,owned:false,severity:""})
})
if(!badges.length)return {nodes:list,edges:links,folded,badges,possible,count:0}
const merged=new Map(),outEdges=[]
links.forEach((edge)=>{
const first=folded.get(edge.source),second=folded.get(edge.target)
if(!first&&!second){outEdges.push(edge);return}
const badge=first||second,other=first?edge.target:edge.source
if(oocRootLink(edge,root)||folded.has(other))return
const found=merged.get(badge)
if(found){found.count+=1;found.label=found.count+" links";if(found.relations.indexOf(edge.relation)<0)found.relations.push(edge.relation);return}
const bundle={id:"link:"+badge,linkId:"",source:other,target:badge,relation:edge.relation,relations:[edge.relation],label:edge.label,category:edge.category,origin:"cluster",fold:true,confidence:"unrated",rule:"",note:"",count:1}
merged.set(badge,bundle);outEdges.push(bundle)
})
return {nodes:list.filter((node)=>!folded.has(node.id)).concat(badges),edges:outEdges,folded,badges,possible,count:folded.size}
}
function oocBundles(edges,groupOf,settings){
const state=settings||{}
const least=Math.max(2,Number(state.min)||OOC_BAND_MIN)
const root=oocText(state.root)
const pairs=new Map()
;(edges||[]).forEach((edge)=>{
if(edge.origin==="cluster"||oocRootLink(edge,root)||edge.source===root||edge.target===root)return
const first=oocText(groupOf(edge.source)),second=oocText(groupOf(edge.target))
if(!first||!second||first===second)return
const low=first<second?first:second,high=first<second?second:first
const key=JSON.stringify([low,high])
if(!pairs.has(key))pairs.set(key,{id:OOC_BAND_PREFIX+key,first:low,second:high,count:0,edges:[],relations:{},firstEnds:[],secondEnds:[]})
const band=pairs.get(key),weight=Math.max(1,Number(edge.count)||1)
band.count+=weight
band.edges.push(edge)
band.relations[edge.relation]=(band.relations[edge.relation]||0)+weight
band.firstEnds.push(first===low?edge.source:edge.target)
band.secondEnds.push(first===low?edge.target:edge.source)
})
const bands=Array.from(pairs.values()).filter((band)=>band.count>=least).sort((first,second)=>oocCompare(first.id,second.id))
const banded=new Map()
bands.forEach((band)=>band.edges.forEach((edge)=>banded.set(edge.id,band.id)))
return {bands,banded,count:bands.reduce((sum,band)=>sum+band.count,0)}
}
function oocBandLine(band,positions){
const middle=(ids)=>{let x=0,y=0,count=0;ids.forEach((id)=>{const point=positions[id];if(point){x+=point[0];y+=point[1];count++}});return count?[x/count,y/count]:null}
const from=middle(band.firstEnds),to=middle(band.secondEnds)
if(!from||!to)return null
return {from,to,width:oocRound(2.5+Math.min(8,Math.sqrt(band.count)*1.5))}
}
function oocBandText(band,names,relationLabel){
const label=typeof relationLabel==="function"?relationLabel:(relation)=>oocText(relation).replace(/_/g," ")
const parts=Object.keys(band.relations).sort((first,second)=>band.relations[second]-band.relations[first]||oocCompare(first,second)).slice(0,4).map((relation)=>label(relation)+" "+band.relations[relation])
return oocPlural(band.count,"link")+" between "+(names&&names[band.first]||"one group")+" and "+(names&&names[band.second]||"another")+(parts.length?": "+parts.join(", "):"")
}
function oocBranches(parents,depths,centre){
const branch={},sizes={}
Object.keys(parents||{}).forEach((id)=>{
if(id===centre)return
const trail=[]
let current=id
while(current&&current!==centre&&branch[current]===undefined&&depths[current]>1){trail.push(current);current=parents[current]}
const found=!current||current===centre?"":branch[current]!==undefined?branch[current]:current
if(current&&current!==centre)branch[current]=found
trail.forEach((item)=>{branch[item]=found})
})
Object.keys(branch).forEach((id)=>{if(branch[id])sizes[branch[id]]=(sizes[branch[id]]||0)+1})
Object.keys(branch).forEach((id)=>{if(!(sizes[branch[id]]>=2))branch[id]=""})
return branch
}
function oocFocus(edges,start,hops,root){
const reach=new Map()
if(!start)return reach
const around=new Map()
;(edges||[]).forEach((edge)=>{
;[[edge.source,edge.target],[edge.target,edge.source]].forEach((pair)=>{if(!around.has(pair[0]))around.set(pair[0],[]);around.get(pair[0]).push(pair[1])})
})
reach.set(start,0)
let front=[start]
const limit=Math.max(1,Math.min(OOC_FOCUS_HOPS,Math.floor(Number(hops)||1)))
for(let hop=1;hop<=limit&&front.length;hop++){
const next=[]
front.forEach((id)=>{if(id===root&&id!==start)return;(around.get(id)||[]).forEach((other)=>{if(reach.has(other))return;reach.set(other,hop);next.push(other)})})
front=next
}
return reach
}
function oocFocusNext(current,id){
if(!id)return null
if(!current||current.id!==id)return {id,hops:1}
return current.hops<OOC_FOCUS_HOPS?{id,hops:current.hops+1}:null
}
function oocHubDegree(nodes){
const degrees=(nodes||[]).filter((node)=>!node.root&&!node.cluster).map((node)=>Number(node.degree)||0).sort((first,second)=>second-first)
return Math.max(OOC_HUB_DEGREE,degrees.length>OOC_HUBS_MAX?degrees[OOC_HUBS_MAX-1]+1:0)
}
function oocSmall(node,hubDegree){return !!node&&!node.root&&!node.cluster&&(Number(node.tier)||3)>2&&(Number(node.degree)||0)<(Number(hubDegree)||OOC_HUB_DEGREE)}
function oocFade(scale){
const share=Math.max(0,Math.min(1,((Number(scale)||0)-OOC_LOD_HIDE)/(OOC_LOD_SHOW-OOC_LOD_HIDE)))
return oocRound(share*share*(3-2*share)*100)/100
}
function oocGuard(links,overrides,limit){
const given=overrides||{}
const busy=(Number(links)||0)>(Number(limit)||OOC_BUSY_LINKS)
const pick=(value)=>value===true||value===false?value:busy
return {busy,fold:pick(given.fold),bundle:pick(given.bundle),lod:pick(given.lod)}
}
function oocCrowdText(state){
const info=state||{}
if(!info.busy)return ""
const parts=[]
if(info.folded>0)parts.push("folded "+oocPlural(info.folded,"item"))
if(info.bundled>0)parts.push("bundled "+oocPlural(info.bundled,"link"))
if(!parts.length)return info.tidy?"Busy graph: small items appear as you zoom in":"Busy graph: everything shown"
return "Busy graph: "+parts.join(", ")
}
function oocTiers(nodes,settings){
const state=settings||{}
const photo=typeof state.photo==="function"?state.photo:()=>false
const list=(nodes||[]).filter((node)=>!node.cluster)
const score=new Map()
list.forEach((node)=>score.set(node.id,(OOC_LEAD_TYPES.indexOf(node.type)>=0?3:0)+(photo(node)?3:0)+Math.min(6,Number(node.degree)||0)))
const cap=Math.max(OOC_HERO_MIN,Math.min(OOC_HERO_MAX,Math.round(list.length/10)))
const heroes=new Set(list.filter((node)=>!node.root&&node.id!==state.focus&&score.get(node.id)>=7).sort((first,second)=>score.get(second.id)-score.get(first.id)||oocCompare(first.id,second.id)).slice(0,cap).map((node)=>node.id))
const tiers=new Map()
list.forEach((node)=>tiers.set(node.id,node.root||node.id===state.focus||node.id===state.centre||heroes.has(node.id)?1:score.get(node.id)>=4?2:3))
return tiers
}
function oocTierRadius(node){
if(!node||node.cluster)return 0
if(node.tier===1)return node.root?OOC_ROOT_RADIUS:OOC_TIER_RADIUS[1]
return node.tier===2?OOC_TIER_RADIUS[2]:0
}
function oocSpin(id){
let sum=0
const text=oocText(id)
for(let index=0;index<text.length;index++)sum=(sum*31+text.charCodeAt(index))%6283
return sum/1000
}
function oocSpaced(text){return oocText(text).toUpperCase().split("").join(" ")}
function oocPills(items,obstacles,settings){
const state=settings||{}
const gap=state.gap===undefined?3:Number(state.gap)
const taken=(obstacles||[]).map((box)=>({left:box.left,top:box.top,right:box.right,bottom:box.bottom,owner:box.owner,label:box.label===true}))
const hit=(box,item)=>taken.some((other)=>(!other.owner||(other.owner!==item.source&&other.owner!==item.target)||other.label)&&box.left<other.right+gap&&box.right>other.left-gap&&box.top<other.bottom+gap&&box.bottom>other.top-gap)
const out={}
;(items||[]).slice().sort((first,second)=>(second.forced?1:0)-(first.forced?1:0)||(Number(first.priority)||0)-(Number(second.priority)||0)||oocCompare(oocText(first.id),oocText(second.id))).forEach((item)=>{
const half=item.width/2,tall=item.height/2
let placed=null
for(let index=0;index<item.spots.length&&!placed;index++){
const spot=item.spots[index]
const box={left:spot[0]-half,top:spot[1]-tall,right:spot[0]+half,bottom:spot[1]+tall}
if(!hit(box,item))placed={x:spot[0],y:spot[1],box}
}
if(!placed&&item.forced&&item.spots.length){const spot=item.spots[0];placed={x:spot[0],y:spot[1],box:{left:spot[0]-half,top:spot[1]-tall,right:spot[0]+half,bottom:spot[1]+tall}}}
if(placed){taken.push(placed.box);out[item.id]={x:placed.x,y:placed.y}}
else out[item.id]={hidden:true}
})
return out
}
function oocCurvePoint(from,control,to,share){
const rest=1-share
return [rest*rest*from[0]+2*rest*share*control[0]+share*share*to[0],rest*rest*from[1]+2*rest*share*control[1]+share*share*to[1]]
}
function oocClick(input){
const state=input||{}
if(state.target==="node"){
if(state.fold)return state.double?"none":"unfold"
if(state.cluster)return state.double?"none":"group"
if(state.pathArmed||(state.pathOn&&state.shift))return state.double?"none":"path-set"
if(state.ctrl)return state.double?"none":"pick"
return state.shift||state.double?"open":"highlight"
}
if(state.target==="edge")return state.shift||state.double?"link-open":"link-highlight"
if(state.target==="band")return state.double?"none":"band"
if(state.target==="group")return state.double?"none":"group"
return state.double?"zoom":"clear"
}
function oocKey(input){
const state=input||{}
if(state.key!=="Enter")return "none"
if(state.cluster)return state.fold?"unfold":"group"
return state.shift?"open":"highlight"
}
function oocSummary(input){
const state=input||{}
const clean=(value)=>oocText(value).replace(/\s+/g," ").trim()
const told=clean(state.description)||clean(state.note)
if(told)return told.length>OOC_SUMMARY_MAX?told.slice(0,OOC_SUMMARY_MAX-1).replace(/\s+$/,"")+"…":told
const lines=[]
const kind=clean(state.kind)
const facts=(state.facts||[]).map(clean).filter(Boolean).slice(0,OOC_SUMMARY_LINES-1)
if(kind)lines.push(kind+(clean(state.sub)?", "+clean(state.sub):"")+".")
facts.forEach((fact)=>lines.push(fact.replace(/[.]$/,"")+"."))
const links=Number(state.links)||0
lines.push(links?oocPlural(links,"link")+" in this view"+(state.near&&state.near.length?": "+state.near.slice(0,3).map(clean).join(", ")+(state.near.length>3?" and "+(state.near.length-3)+" more":""):"")+".":"No links in this view yet.")
return lines.slice(0,OOC_SUMMARY_LINES).join(" ")
}
function oocLinkTitle(from,label,to){return (oocText(from)||"Hidden item")+" "+(oocText(label)||"related to")+" "+(oocText(to)||"Hidden item")}
function oocPopSide(point,size,box,reach){
const gap=(Number(reach)||0)+14
const fits=(spot)=>spot[1]>=8&&spot[2]>=8&&spot[1]+box.width<=size.width-8&&spot[2]+box.height<=size.height-8
const middle=Math.max(8,Math.min(size.height-box.height-8,point[1]-box.height/2)),centre=Math.max(8,Math.min(size.width-box.width-8,point[0]-box.width/2))
const tries=[["right",point[0]+gap,middle],["left",point[0]-gap-box.width,middle],["below",centre,point[1]+gap],["above",centre,point[1]-gap-box.height]]
const found=tries.find(fits)||["right",Math.max(8,Math.min(size.width-box.width-8,point[0]+gap)),middle]
return {side:found[0],left:Math.round(found[1]),top:Math.round(found[2])}
}
function oocArrangement(positions,pins){
const copy=(source)=>{const out={};Object.keys(source||{}).sort().forEach((id)=>{const point=source[id];if(Array.isArray(point)&&isFinite(point[0])&&isFinite(point[1]))out[id]=[oocRound(Number(point[0])),oocRound(Number(point[1]))]});return out}
return {positions:copy(positions),pins:copy(pins)}
}
function oocSame(first,second){return JSON.stringify(first||null)===JSON.stringify(second||null)}
function oocOrganizeEntry(before,after,settings){
const state=settings||{}
if(!before||!after||oocSame(before,after))return null
return {kind:"organize",label:"auto organize",scope:oocText(state.scope)||"all",count:Number(state.count)||Object.keys(after.positions).length,before,after}
}
function oocOrganizeText(count,reason){return count>0?"Organized "+oocPlural(count,"item")+"."+(reason?" Not saved: "+reason+".":" Ctrl+Z to undo."):"Nothing to organize"}
const LoyaOsintOrganizeCore={OOC_FOOT,OOC_ROW_STEP,OOC_RING_GAP,OOC_FIRST_RING,OOC_FOLD_PREFIX,OOC_FOLD_MIN,OOC_BAND_PREFIX,OOC_BAND_MIN,OOC_BUSY_LINKS,OOC_HUB_DEGREE,OOC_LOD_HIDE,OOC_LOD_SHOW,OOC_FOCUS_HOPS,OOC_TIER_RADIUS,OOC_ROOT_RADIUS,OOC_PILL_SHARES,oocFoot,oocRootLink,oocTree,oocRadial,oocWithPins,oocHalo,oocOverlaps,oocLeafFold,oocBundles,oocBandLine,oocBandText,oocBranches,oocFocus,oocFocusNext,oocHubDegree,oocSmall,oocFade,oocGuard,oocCrowdText,oocTiers,oocTierRadius,oocSpin,oocSpaced,oocPills,oocCurvePoint,oocClick,oocKey,oocSummary,oocLinkTitle,oocPopSide,oocArrangement,oocSame,oocOrganizeEntry,oocOrganizeText}
if(typeof window!=="undefined")window.LoyaOsintOrganizeCore=LoyaOsintOrganizeCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintOrganizeCore
