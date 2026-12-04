const HostGraphLayout=(()=>{
const DEFAULTS={spacing:70,gravity:0.04,iterations:0,pinned:null}
const SEVERITY_RANK={critical:0,high:1,medium:2,low:3,info:4}
const KIND_ORDER=["cluster","host","service","credential","finding","segment","domain"]
const DIRECTIONS={left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]}
const LABEL_LIMIT=32
const LABEL_PLACES=["below","above","right","left"]
const NARROW_CHARACTERS=".,:;'|!ilIj()[]{}"
const SLIM_CHARACTERS="frt-/\""
const WIDE_CHARACTERS="mwMW@%"
const ICON_ATTRIBUTES='viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
const ICONS={
host:{file:"server",body:'<rect width="20" height="8" x="2" y="2" rx="2" ry="2"/><rect width="20" height="8" x="2" y="14" rx="2" ry="2"/><line x1="6" x2="6.01" y1="6" y2="6"/><line x1="6" x2="6.01" y1="18" y2="18"/>'},
service:{file:"plug",body:'<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>'},
credential:{file:"key",body:'<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9"/><path d="M16 7l3 3"/><path d="M19 4l2 2"/>'},
finding:{file:"bug",body:'<rect x="8" y="7" width="8" height="13" rx="4"/><path d="M9.5 7a2.5 2.5 0 0 1 5 0"/><path d="M4 13h4"/><path d="M16 13h4"/><path d="M5 7l3 2.5"/><path d="M19 7l-3 2.5"/><path d="M5 20l3-2.5"/><path d="M19 20l-3-2.5"/><path d="M12 11v9"/>'},
segment:{file:"network",body:'<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4"/><path d="M6 16v-4h12v4"/>'},
domain:{file:"globe",body:'<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>'},
cluster:{file:"layers",body:'<path d="M12 3l9 4.5-9 4.5-9-4.5z"/><path d="M3 12l9 4.5 9-4.5"/><path d="M3 16.5l9 4.5 9-4.5"/>'},
owned:{file:"crown",body:'<path d="M3 7l4.5 4.5L12 4l4.5 7.5L21 7l-2 10H5z" fill="currentColor"/><path d="M5 21h14"/>'}
}
const SYMBOL_NAMES=KIND_ORDER.concat(["owned"])
const EXPORT_PREFIX="hg-"
const GLYPH_SCALE=1.4
const RING_GAP=3.5
const RING_WIDTH=3
const GLYPH_DARK="#0f172a"
const GLYPH_LIGHT="#ffffff"
function hashText(text){
let hash=2166136261
const value=String(text)
for(let index=0;index<value.length;index++){hash^=value.charCodeAt(index);hash=Math.imul(hash,16777619)}
return hash>>>0
}
function iterationsFor(count){
if(count<=1)return 0
return Math.max(60,Math.min(300,Math.round(300*Math.sqrt(400/Math.max(400,count)))))
}
function create(nodes,edges,options){
const settings=Object.assign({},DEFAULTS,options||{})
const ids=Array.from(new Set((nodes||[]).map((node)=>String(node.id)))).sort()
const count=ids.length
const index=new Map(ids.map((id,position)=>[id,position]))
const spacing=Number(settings.spacing)||70
const x=new Float64Array(count),y=new Float64Array(count),moveX=new Float64Array(count),moveY=new Float64Array(count)
const fixed=new Uint8Array(count)
const spread=spacing*Math.sqrt(Math.max(1,count))*0.45
ids.forEach((id,position)=>{
const angle=hashText(id)/4294967296*Math.PI*2
const distance=spread*Math.sqrt(hashText(id+"#")/4294967296)
x[position]=Math.cos(angle)*distance
y[position]=Math.sin(angle)*distance
})
const pinned=settings.pinned&&typeof settings.pinned==="object"?settings.pinned:{}
Object.keys(pinned).forEach((id)=>{
const position=index.get(id),point=pinned[id]
if(position===undefined||!Array.isArray(point)||!isFinite(point[0])||!isFinite(point[1]))return
x[position]=Number(point[0]);y[position]=Number(point[1]);fixed[position]=1
})
const pairs=new Set()
;(edges||[]).forEach((edge)=>{
const first=index.get(String(edge.source)),second=index.get(String(edge.target))
if(first===undefined||second===undefined||first===second)return
pairs.add(first<second?first*count+second:second*count+first)
})
const keys=Array.from(pairs).sort((left,right)=>left-right)
const sources=Int32Array.from(keys.map((key)=>Math.floor(key/count))),targets=Int32Array.from(keys.map((key)=>key%count))
const degree=new Float64Array(count)
for(let link=0;link<sources.length;link++){degree[sources[link]]++;degree[targets[link]]++}
const total=settings.iterations>0?Math.floor(settings.iterations):iterationsFor(count)
const cell=spacing*2.5
const gravity=Number(settings.gravity)||0
const startHeat=spacing+spread*0.08,endHeat=spacing*0.02
let done=0
function iterate(){
moveX.fill(0);moveY.fill(0)
const grid=new Map()
const cellX=new Int32Array(count),cellY=new Int32Array(count)
for(let node=0;node<count;node++){
cellX[node]=Math.floor(x[node]/cell);cellY[node]=Math.floor(y[node]/cell)
const key=cellX[node]*1000003+cellY[node]
const bucket=grid.get(key)
if(bucket)bucket.push(node);else grid.set(key,[node])
}
const squared=spacing*spacing
for(let node=0;node<count;node++){
for(let offsetX=-1;offsetX<=1;offsetX++){
for(let offsetY=-1;offsetY<=1;offsetY++){
const bucket=grid.get((cellX[node]+offsetX)*1000003+cellY[node]+offsetY)
if(!bucket)continue
for(let item=0;item<bucket.length;item++){
const other=bucket[item]
if(other<=node)continue
let deltaX=x[node]-x[other],deltaY=y[node]-y[other]
let distance=Math.sqrt(deltaX*deltaX+deltaY*deltaY)
if(distance<0.01){deltaX=((node*7+other*3)%11-5)*0.01||0.01;deltaY=((node*3+other*7)%13-6)*0.01||0.01;distance=Math.sqrt(deltaX*deltaX+deltaY*deltaY)}
if(distance>=cell)continue
const force=squared/distance
moveX[node]+=deltaX/distance*force;moveY[node]+=deltaY/distance*force
moveX[other]-=deltaX/distance*force;moveY[other]-=deltaY/distance*force
}
}
}
}
for(let link=0;link<sources.length;link++){
const first=sources[link],second=targets[link]
const deltaX=x[first]-x[second],deltaY=y[first]-y[second]
const distance=Math.sqrt(deltaX*deltaX+deltaY*deltaY)||0.01
const force=distance*distance/spacing
const shareFirst=1/Math.max(1,Math.sqrt(degree[first])),shareSecond=1/Math.max(1,Math.sqrt(degree[second]))
moveX[first]-=deltaX/distance*force*shareFirst;moveY[first]-=deltaY/distance*force*shareFirst
moveX[second]+=deltaX/distance*force*shareSecond;moveY[second]+=deltaY/distance*force*shareSecond
}
const heat=total>1?startHeat+(endHeat-startHeat)*(done/(total-1)):endHeat
for(let node=0;node<count;node++){
if(fixed[node])continue
moveX[node]-=x[node]*gravity*spacing/Math.max(spacing,spread)*4
moveY[node]-=y[node]*gravity*spacing/Math.max(spacing,spread)*4
const length=Math.sqrt(moveX[node]*moveX[node]+moveY[node]*moveY[node])
if(length<1e-9)continue
const limited=Math.min(length,heat)
x[node]+=moveX[node]/length*limited;y[node]+=moveY[node]/length*limited
}
done++
}
function step(budget){
const wanted=Number.isFinite(budget)?Math.max(0,Math.floor(budget)):total
const end=Math.min(total,done+wanted)
while(done<end)iterate()
return done>=total
}
function positions(){
const out={}
for(let node=0;node<count;node++)out[ids[node]]=[Math.round(x[node]*100)/100,Math.round(y[node]*100)/100]
return out
}
function position(id){const node=index.get(String(id));return node===undefined?null:[x[node],y[node]]}
function setPosition(id,pointX,pointY,pin){
const node=index.get(String(id))
if(node===undefined||!isFinite(pointX)||!isFinite(pointY))return false
x[node]=pointX;y[node]=pointY
if(pin!==undefined)fixed[node]=pin?1:0
return true
}
function isPinned(id){const node=index.get(String(id));return node!==undefined&&fixed[node]===1}
function pins(){const out={};for(let node=0;node<count;node++)if(fixed[node])out[ids[node]]=[Math.round(x[node]*10)/10,Math.round(y[node]*10)/10];return out}
return {ids,total,step,positions,position,setPosition,isPinned,pins,get done(){return done},get finished(){return done>=total}}
}
function run(nodes,edges,options){const layout=create(nodes,edges,options);layout.step(Infinity);return layout.positions()}
function bounds(positions,ids){
let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity
;(ids||Object.keys(positions||{})).forEach((id)=>{
const point=positions[id]
if(!point)return
minX=Math.min(minX,point[0]);minY=Math.min(minY,point[1]);maxX=Math.max(maxX,point[0]);maxY=Math.max(maxY,point[1])
})
if(minX===Infinity)return {minX:0,minY:0,maxX:0,maxY:0,width:0,height:0}
return {minX,minY,maxX,maxY,width:maxX-minX,height:maxY-minY}
}
function fit(box,width,height,padding){
const pad=padding===undefined?40:padding
const usableWidth=Math.max(1,width-pad*2),usableHeight=Math.max(1,height-pad*2)
const scale=Math.max(0.05,Math.min(2.5,Math.min(usableWidth/Math.max(1,box.width),usableHeight/Math.max(1,box.height))))
return {scale,x:width/2-(box.minX+box.width/2)*scale,y:height/2-(box.minY+box.height/2)*scale}
}
function neighbours(edges){
const map=new Map()
;(edges||[]).forEach((edge)=>{
const source=String(edge.source),target=String(edge.target)
if(!map.has(source))map.set(source,new Set())
if(!map.has(target))map.set(target,new Set())
map.get(source).add(target);map.get(target).add(source)
})
return map
}
function pick(fromId,direction,positions,candidates){
const vector=DIRECTIONS[direction]
const origin=positions&&positions[fromId]
if(!vector||!origin)return null
let best=null,bestScore=Infinity
Array.from(candidates||[]).sort().forEach((id)=>{
if(id===fromId)return
const point=positions[id]
if(!point)return
const deltaX=point[0]-origin[0],deltaY=point[1]-origin[1]
const distance=Math.sqrt(deltaX*deltaX+deltaY*deltaY)
if(distance<1e-6)return
const alignment=(deltaX*vector[0]+deltaY*vector[1])/distance
if(alignment<=0.2)return
const score=distance*(2-alignment)
if(score<bestScore){bestScore=score;best=id}
})
return best
}
function severityRank(value){const rank=SEVERITY_RANK[String(value||"").toLowerCase()];return rank===undefined?5:rank}
function visible(graph,filters){
const settings=filters||{}
const kinds=settings.kinds instanceof Set?settings.kinds:new Set(settings.kinds||KIND_ORDER)
const limit=settings.minSeverity?severityRank(settings.minSeverity):5
const nodes=(graph&&graph.nodes||[]).filter((node)=>{
if(!kinds.has(node.kind))return false
if(node.kind==="finding"&&severityRank(node.severity)>limit)return false
return true
})
const shown=new Set(nodes.map((node)=>node.id))
const edges=(graph&&graph.edges||[]).filter((edge)=>shown.has(edge.source)&&shown.has(edge.target))
return {nodes,edges}
}
function symbolId(prefix,name){return String(prefix||"")+"icon-"+name}
function symbolsMarkup(prefix){return SYMBOL_NAMES.map((name)=>'<symbol id="'+symbolId(prefix,name)+'" '+ICON_ATTRIBUTES+">"+ICONS[name].body+"</symbol>").join("")}
function iconName(kind){return ICONS[kind]&&kind!=="owned"?kind:"host"}
function nodeRadius(node){
const kind=node&&node.kind
if(kind==="cluster")return 15+Math.min(10,Math.sqrt(Number(node.count)||1)*1.2)
if(kind==="host")return 11+Math.min(5,Math.sqrt(Number(node.service_count)||0))
if(kind==="service")return 8
return 9.5
}
function sizeOf(node){return nodeRadius(node)*2}
function rounded(value){return Math.round(value*100)/100}
function glyphBox(radius,centreX,centreY){const size=rounded(radius*GLYPH_SCALE);return {x:rounded((centreX||0)-size/2),y:rounded((centreY||0)-size/2),size}}
function ringRadius(radius){return rounded(radius+RING_GAP)}
function ownedMark(radius){
const offset=rounded(ringRadius(radius)*Math.SQRT1_2),size=rounded(Math.max(5.5,radius*0.5))
return {x:offset,y:-offset,radius:size,glyph:glyphBox(size,offset,-offset)}
}
function colorChannels(value){
const text=String(value||"").trim()
const hex=/^#([0-9a-fA-F]{3,8})$/.exec(text)
if(hex){
let digits=hex[1]
if(digits.length===3||digits.length===4)digits=digits.split("").map((digit)=>digit+digit).join("")
if(digits.length!==6&&digits.length!==8)return null
return [0,2,4].map((start)=>parseInt(digits.slice(start,start+2),16))
}
const functional=/^rgba?\(\s*([0-9.]+)[\s,]+([0-9.]+)[\s,]+([0-9.]+)/i.exec(text)
return functional?[functional[1],functional[2],functional[3]].map((channel)=>Math.max(0,Math.min(255,Number(channel)))):null
}
function luminance(channels){
const linear=channels.map((channel)=>{const value=channel/255;return value<=0.04045?value/12.92:Math.pow((value+0.055)/1.055,2.4)})
return 0.2126*linear[0]+0.7152*linear[1]+0.0722*linear[2]
}
function contrastColor(value){
const channels=colorChannels(value)
if(!channels)return GLYPH_LIGHT
const fill=luminance(channels),dark=luminance(colorChannels(GLYPH_DARK))
return 1.05/(fill+0.05)>=(fill+0.05)/(dark+0.05)?GLYPH_LIGHT:GLYPH_DARK
}
function labelText(label,limit){
const most=limit||LABEL_LIMIT
const text=String(label===undefined||label===null?"":label)
return text.length>most?text.slice(0,most-1)+"...":text
}
function estimateTextWidth(text,fontSize){
const size=Number(fontSize)||11
let units=0
for(const character of String(text||"")){
if(character===" ")units+=0.28
else if(NARROW_CHARACTERS.indexOf(character)>=0)units+=0.27
else if(SLIM_CHARACTERS.indexOf(character)>=0)units+=0.37
else if(WIDE_CHARACTERS.indexOf(character)>=0)units+=0.86
else if(/[0-9]/.test(character))units+=0.56
else if(/[A-Z]/.test(character))units+=0.64
else units+=0.52
}
return units*size
}
function labelPriority(node){
const kind=node&&node.kind
if(kind==="host"||kind==="cluster")return node.owned?0:1
if(kind==="finding")return 10+severityRank(node.severity)
if(kind==="credential")return 20
if(kind==="service")return 25
if(kind==="segment")return 30
if(kind==="domain")return 40
return 50
}
function labelRadius(node){
const radius=nodeRadius(node||{})
return radius+(node&&node.owned?RING_GAP+RING_WIDTH/2:0)
}
function overlaps(first,second,padding){return first.left<second.right+padding&&second.left<first.right+padding&&first.top<second.bottom+padding&&second.top<first.bottom+padding}
function boxGrid(cell,padding){
const cells=new Map()
function visit(box,callback){
const startX=Math.floor((box.left-padding)/cell),endX=Math.floor((box.right+padding)/cell),startY=Math.floor((box.top-padding)/cell),endY=Math.floor((box.bottom+padding)/cell)
for(let column=startX;column<=endX;column++)for(let row=startY;row<=endY;row++)if(callback(column*1000003+row))return true
return false
}
function add(box){visit(box,(key)=>{const bucket=cells.get(key);if(bucket)bucket.push(box);else cells.set(key,[box]);return false})}
function hits(box,skipId){
return visit(box,(key)=>{
const bucket=cells.get(key)
if(!bucket)return false
for(let item=0;item<bucket.length;item++)if(bucket[item].id!==skipId&&overlaps(box,bucket[item],padding))return true
return false
})
}
return {add,hits}
}
function labelSpot(item,place,fontSize,gap){
const radius=item.radius,width=item.width,height=item.height
let left=-width/2,top=radius+gap,anchor="middle",textX=0
if(place==="above")top=-radius-gap-height
else if(place==="right"){left=radius+gap*1.5;top=-height/2;anchor="start";textX=left}
else if(place==="left"){left=-radius-gap*1.5-width;top=-height/2;anchor="end";textX=-radius-gap*1.5}
return {id:item.id,place,anchor,x:textX,y:top+fontSize*0.92,left:item.x+left,top:item.y+top,right:item.x+left+width,bottom:item.y+top+height}
}
function placeLabels(items,options){
const settings=options||{}
const fontSize=Number(settings.fontSize)||11
const gap=settings.gap===undefined?fontSize*0.27:Number(settings.gap)
const padding=settings.padding===undefined?fontSize*0.15:Number(settings.padding)
const height=fontSize*1.2
const forced=new Set((settings.forced||[]).filter((id)=>id!==null&&id!==undefined).map(String))
const list=[]
;(items||[]).forEach((item)=>{
if(!item||!isFinite(item.x)||!isFinite(item.y))return
const id=String(item.id)
list.push({id,x:Number(item.x),y:Number(item.y),radius:Number(item.radius)||0,width:Math.max(1,Number(item.width)||estimateTextWidth(item.text,fontSize)),height,priority:Number(item.priority)||0,forced:forced.has(id)?1:0})
})
list.sort((left,right)=>(right.forced-left.forced)||(left.priority-right.priority)||(left.id<right.id?-1:left.id>right.id?1:0))
const cell=Math.max(16,height*3)
const labels=boxGrid(cell,padding),shapes=boxGrid(cell,0)
;(settings.obstacles||list).forEach((shape)=>{
if(!shape||!isFinite(shape.x)||!isFinite(shape.y))return
const radius=Number(shape.radius)||0
shapes.add({id:String(shape.id),left:shape.x-radius,top:shape.y-radius,right:shape.x+radius,bottom:shape.y+radius})
})
const result={}
list.forEach((item)=>{
let chosen=null,fallback=null
for(let place=0;place<LABEL_PLACES.length;place++){
const spot=labelSpot(item,LABEL_PLACES[place],fontSize,gap)
if(labels.hits(spot,null))continue
if(!shapes.hits(spot,item.id)){chosen=spot;break}
if(!fallback)fallback=spot
}
chosen=chosen||fallback
if(!chosen&&item.forced)chosen=labelSpot(item,"below",fontSize,gap)
if(chosen){labels.add(chosen);result[item.id]={hidden:false,place:chosen.place,anchor:chosen.anchor,x:chosen.x,y:chosen.y,box:{left:chosen.left,top:chosen.top,right:chosen.right,bottom:chosen.bottom}}}
else{const spot=labelSpot(item,"below",fontSize,gap);result[item.id]={hidden:true,place:"below",anchor:spot.anchor,x:spot.x,y:spot.y,box:null}}
})
return result
}
function escapeXml(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function safeColor(value,fallback){
const text=String(value||"").trim()
return /^(#[0-9a-fA-F]{3,8}|rgba?\([0-9.,\s%]+\)|hsla?\([0-9.,\s%deg]+\)|[a-zA-Z]{3,20})$/.test(text)?text:fallback
}
function contentBounds(nodes,positions,placed){
let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity
nodes.forEach((node)=>{
const point=positions[node.id],reach=labelRadius(node)+(node.owned?4:0),spot=placed[String(node.id)]
minX=Math.min(minX,point[0]-reach);minY=Math.min(minY,point[1]-reach);maxX=Math.max(maxX,point[0]+reach);maxY=Math.max(maxY,point[1]+reach)
if(spot&&spot.box){minX=Math.min(minX,spot.box.left);minY=Math.min(minY,spot.box.top);maxX=Math.max(maxX,spot.box.right);maxY=Math.max(maxY,spot.box.bottom)}
})
if(minX===Infinity)return {minX:0,minY:0,maxX:0,maxY:0,width:0,height:0}
return {minX,minY,maxX,maxY,width:maxX-minX,height:maxY-minY}
}
function useMarkup(id,box,glyphColor){return '<use href="#'+id+'" xlink:href="#'+id+'" x="'+box.x+'" y="'+box.y+'" width="'+box.size+'" height="'+box.size+'" color="'+glyphColor+'"/>'}
function exportSvg(input){
const graph=input||{}
const positions=graph.positions||{}
const palette=graph.palette||{}
const nodes=(graph.nodes||[]).filter((node)=>positions[node.id])
const ids=nodes.map((node)=>node.id)
const placed=placeLabels(nodes.map((node)=>({id:node.id,x:positions[node.id][0],y:positions[node.id][1],radius:labelRadius(node),text:labelText(node.label,60),priority:labelPriority(node)})),{fontSize:11})
const box=contentBounds(nodes,positions,placed)
const pad=32
const width=Math.max(200,Math.ceil(box.width+pad*2)),height=Math.max(160,Math.ceil(box.height+pad*2+28))
const offsetX=pad-box.minX,offsetY=pad+28-box.minY
const color=(name,fallback)=>safeColor(palette[name],fallback)
const parts=['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+" "+height+'" font-family="Segoe UI, Ubuntu, Cantarell, sans-serif" font-size="11">']
parts.push("<defs>"+symbolsMarkup(EXPORT_PREFIX)+"</defs>")
parts.push('<rect width="100%" height="100%" fill="'+color("background","#ffffff")+'"/>')
parts.push('<text x="'+pad+'" y="24" font-size="14" font-weight="600" fill="'+color("text","#111111")+'">'+escapeXml(graph.title||"Host graph")+"</text>")
const shown=new Set(ids)
;(graph.edges||[]).forEach((edge)=>{
if(!shown.has(edge.source)||!shown.has(edge.target))return
const from=positions[edge.source],to=positions[edge.target]
const dash=edge.kind==="found_on"?' stroke-dasharray="2 4"':edge.kind==="works_on"?' stroke-dasharray="7 4"':""
const strokeColor=edge.kind==="works_on"?color("credential","#b7791f"):color("edge","#8892a0")
parts.push('<line x1="'+(from[0]+offsetX).toFixed(1)+'" y1="'+(from[1]+offsetY).toFixed(1)+'" x2="'+(to[0]+offsetX).toFixed(1)+'" y2="'+(to[1]+offsetY).toFixed(1)+'" stroke="'+strokeColor+'" stroke-width="'+(edge.admin?2.4:1.2)+'"'+dash+"/>")
})
nodes.forEach((node)=>{
const point=positions[node.id]
const fill=node.kind==="finding"?color("severity_"+String(node.severity||"info"),color("finding","#d33")):color(node.kind,"#3b82f6")
const owned=color("owned","#e11d48"),background=color("background","#ffffff")
const radius=nodeRadius(node)
let body=node.owned?'<circle r="'+ringRadius(radius)+'" fill="none" stroke="'+owned+'" stroke-width="'+RING_WIDTH+'"/>':""
body+='<circle r="'+rounded(radius)+'" fill="'+fill+'" stroke="'+background+'" stroke-width="1.5"/>'+useMarkup(symbolId(EXPORT_PREFIX,iconName(node.kind)),glyphBox(radius),contrastColor(fill))
if(node.owned){const mark=ownedMark(radius);body+='<circle cx="'+mark.x+'" cy="'+mark.y+'" r="'+mark.radius+'" fill="'+owned+'" stroke="'+background+'" stroke-width="1"/>'+useMarkup(symbolId(EXPORT_PREFIX,"owned"),mark.glyph,contrastColor(owned))}
const spot=placed[String(node.id)]
const label=spot&&!spot.hidden?'<text x="'+spot.x.toFixed(1)+'" y="'+spot.y.toFixed(1)+'" text-anchor="'+spot.anchor+'" fill="'+color("text","#111111")+'">'+escapeXml(labelText(node.label,60))+"</text>":""
parts.push('<g transform="translate('+(point[0]+offsetX).toFixed(1)+" "+(point[1]+offsetY).toFixed(1)+')">'+body+label+"</g>")
})
parts.push("</svg>")
return parts.join("")
}
function stepsText(path){return (path&&path.steps||[]).map((step,position)=>(position+1)+". "+String(step.text||"")).join("\n")}
return {DEFAULTS,KIND_ORDER,LABEL_LIMIT,ICONS,ICON_ATTRIBUTES,SYMBOL_NAMES,EXPORT_PREFIX,hashText,iterationsFor,create,run,bounds,fit,neighbours,pick,severityRank,visible,symbolId,symbolsMarkup,iconName,nodeRadius,sizeOf,glyphBox,ringRadius,ownedMark,colorChannels,contrastColor,labelText,estimateTextWidth,labelPriority,labelRadius,placeLabels,escapeXml,safeColor,exportSvg,stepsText}
})()
if(typeof window!=="undefined")window.HostGraphLayout=HostGraphLayout
if(typeof module!=="undefined"&&module.exports)module.exports={HostGraphLayout}
