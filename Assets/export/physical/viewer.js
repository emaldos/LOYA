(function(){
"use strict"
const SVG_NS="http://www.w3.org/2000/svg"
const TONES=["accent","blue","green","amber","red","violet","teal","grey"]
const PITCH=0.62
const data=JSON.parse(document.getElementById("physical-map-data").textContent)
const plan=document.getElementById("plan")
const root=document.getElementById("planRoot")
const defs=document.getElementById("planDefs")
const cardBox=document.getElementById("card")
const state={floor:0,view:"plan",scale:1,panX:0,panY:0,yaw:35,selected:"",drag:null}
function node(name,attributes,parent){
const element=document.createElementNS(SVG_NS,name)
Object.keys(attributes||{}).forEach((key)=>element.setAttribute(key,String(attributes[key])))
if(parent)parent.appendChild(element)
return element
}
function html(name,className,text,parent){
const element=document.createElement(name)
if(className)element.className=className
if(text!==undefined&&text!==null)element.textContent=String(text)
if(parent)parent.appendChild(element)
return element
}
function clear(element){while(element.firstChild)element.removeChild(element.firstChild)}
function floorNow(){return data.floors[state.floor]||{name:"",width_m:10,depth_m:10,height_m:3,items:[]}}
function toneOf(item){return TONES.indexOf(item.color)>=0?item.color:TONES.indexOf(item.tone)>=0?item.tone:"accent"}
function isImage(value){return typeof value==="string"&&/^data:image\/(png|jpeg|webp);base64,/.test(value)}
function initials(text){
const words=String(text||"").trim().split(/\s+/).filter(Boolean)
return (words.length>1?words[0][0]+words[1][0]:String(text||"").slice(0,2)).toUpperCase()
}
function project(x,y,z){
if(state.view!=="model")return [x,y]
const floor=floorNow(),centerX=floor.width_m/2,centerY=floor.depth_m/2,angle=state.yaw*Math.PI/180
const dx=x-centerX,dy=y-centerY
const turnedX=dx*Math.cos(angle)-dy*Math.sin(angle),turnedY=dx*Math.sin(angle)+dy*Math.cos(angle)
return [centerX+turnedX,centerY+turnedY*PITCH-(z||0)*0.8]
}
function depthOf(x,y){
if(state.view!=="model")return 0
const floor=floorNow(),angle=state.yaw*Math.PI/180
return (x-floor.width_m/2)*Math.sin(angle)+(y-floor.depth_m/2)*Math.cos(angle)
}
function points(list){return list.map((point)=>point[0].toFixed(3)+","+point[1].toFixed(3)).join(" ")}
function corners(item){
const centerX=item.x+item.w/2,centerY=item.y+item.h/2,angle=(item.rotation||0)*Math.PI/180
return [[-item.w/2,-item.h/2],[item.w/2,-item.h/2],[item.w/2,item.h/2],[-item.w/2,item.h/2]].map((corner)=>[centerX+corner[0]*Math.cos(angle)-corner[1]*Math.sin(angle),centerY+corner[0]*Math.sin(angle)+corner[1]*Math.cos(angle)])
}
function heightOf(item,floor){
if(item.kind==="wall")return floor.height_m
if(item.kind==="room"||item.kind==="zone")return 0
if(item.kind==="furniture")return item.type==="cabinet"?1.6:item.type==="plant"?1.2:0.75
if(item.kind==="device")return item.type==="rack"||item.type==="server"?1.8:0.4
if(item.kind==="entry")return item.type==="stairs"?0.4:2.1
return 0
}
function prism(group,base,bottom,top,flatClass){
if(state.view!=="model"||top<=bottom){
node("polygon",{class:flatClass,points:points(base.map((point)=>project(point[0],point[1],bottom)))},group)
return
}
const sides=[]
for(let index=0;index<base.length;index+=1){
const first=base[index],second=base[(index+1)%base.length]
sides.push({depth:depthOf((first[0]+second[0])/2,(first[1]+second[1])/2),shape:[project(first[0],first[1],bottom),project(second[0],second[1],bottom),project(second[0],second[1],top),project(first[0],first[1],top)]})
}
sides.sort((first,second)=>first.depth-second.depth).forEach((side)=>node("polygon",{class:"shape-side",points:points(side.shape)},group))
node("polygon",{class:"shape-top",points:points(base.map((point)=>project(point[0],point[1],top)))},group)
}
function lineBase(item,thickness){
const length=Math.hypot(item.u-item.x,item.v-item.y)||1,normalX=-(item.v-item.y)/length*thickness/2,normalY=(item.u-item.x)/length*thickness/2
return [[item.x+normalX,item.y+normalY],[item.u+normalX,item.v+normalY],[item.u-normalX,item.v-normalY],[item.x-normalX,item.y-normalY]]
}
function label(group,text,x,y,z,className){
if(!text)return
const at=project(x,y,z)
node("text",{class:className||"text",x:at[0].toFixed(3),y:at[1].toFixed(3)},group).textContent=String(text).slice(0,28)
}
function drawBox(group,item,floor){
const base=corners(item),bottom=item.z||0,top=bottom+heightOf(item,floor),area=item.kind==="room"||item.kind==="zone"
prism(group,base,bottom,top,area?"shape-fill":"shape-solid")
if(item.kind==="zone")label(group,item.name||item.label,item.x+item.w-0.25,item.y+item.h-0.3,top,"text-zone")
else if(area)label(group,item.name||item.label,item.x+0.25,item.y+0.35,top,"text-room")
else label(group,item.name,item.x+item.w/2,item.y+item.h+0.28,bottom,"text-dim text-more")
}
function drawLine(group,item,floor){
const start=project(item.x,item.y,item.z||0),end=project(item.u,item.v,item.z||0)
if(item.kind==="wall"){
const thickness=item.w>0?item.w:0.2
if(state.view==="model"){prism(group,lineBase(item,thickness),item.z||0,(item.z||0)+floor.height_m,"shape-solid");return}
node("line",{class:"wall-line","stroke-width":thickness,x1:start[0],y1:start[1],x2:end[0],y2:end[1]},group)
return
}
if(item.kind==="measure"){
node("line",{class:"measure-line",x1:start[0],y1:start[1],x2:end[0],y2:end[1]},group)
label(group,Math.hypot(item.u-item.x,item.v-item.y).toFixed(2)+" m",(item.x+item.u)/2,(item.y+item.v)/2-0.3,item.z||0,"text-dim")
return
}
node("line",{class:item.kind==="door"?"door-line":"window-line","stroke-width":0.16,x1:start[0],y1:start[1],x2:end[0],y2:end[1]},group)
}
function sightBlocks(floor){
const blocks=[]
floor.items.forEach((wall)=>{
if(wall.kind!=="wall")return
const dx=wall.u-wall.x,dy=wall.v-wall.y,length=Math.hypot(dx,dy)
if(length<0.01)return
const ux=dx/length,uy=dy/length,cuts=[]
floor.items.forEach((gap)=>{
if(gap.kind!=="door"&&gap.kind!=="window")return
const first=(gap.x-wall.x)*ux+(gap.y-wall.y)*uy,second=(gap.u-wall.x)*ux+(gap.v-wall.y)*uy
if(Math.max(Math.abs((gap.x-wall.x)*uy-(gap.y-wall.y)*ux),Math.abs((gap.u-wall.x)*uy-(gap.v-wall.y)*ux))>0.35)return
const from=Math.max(0,Math.min(first,second)),to=Math.min(length,Math.max(first,second))
if(to-from>0.1)cuts.push([from,to])
})
cuts.sort((first,second)=>first[0]-second[0])
let at=0
cuts.concat([[length,length]]).forEach((cut)=>{
if(cut[0]>at+0.01)blocks.push([wall.x+ux*at,wall.y+uy*at,wall.x+ux*cut[0],wall.y+uy*cut[0]])
at=Math.max(at,cut[1])
})
})
return blocks
}
function sightReach(x,y,angle,blocks,limit){
const dx=Math.cos(angle),dy=Math.sin(angle)
let nearest=limit
blocks.forEach((block)=>{
const sx=block[2]-block[0],sy=block[3]-block[1],cross=dx*sy-dy*sx
if(Math.abs(cross)<1e-9)return
const ox=block[0]-x,oy=block[1]-y,along=(ox*sy-oy*sx)/cross,across=(ox*dy-oy*dx)/cross
if(along>=0&&across>=0&&across<=1&&along<nearest)nearest=along
})
return nearest
}
function drawCone(item,blocks){
const reach=item.range||8,view=Math.min(360,item.fov||90),steps=Math.max(8,Math.round(view/4)),from=(item.rotation||0)-view/2,shape=view>=360?[]:[project(item.x,item.y,0)]
for(let step=0;step<=steps;step+=1){
const angle=(from+view*step/steps)*Math.PI/180,far=sightReach(item.x,item.y,angle,blocks,reach)
shape.push(project(item.x+Math.cos(angle)*far,item.y+Math.sin(angle)*far,0))
}
node("polygon",{class:"cone tone-"+toneOf(item),points:points(shape),"clip-path":"url(#floorClip)"},root)
}
function drawCamera(group,item){
const at=project(item.x,item.y,item.z||0),angle=(item.rotation||0)*Math.PI/180,tip=project(item.x+Math.cos(angle)*0.45,item.y+Math.sin(angle)*0.45,item.z||0)
node("line",{class:"camera-aim",x1:at[0],y1:at[1],x2:tip[0],y2:tip[1]},group)
node("circle",{class:"pin-dot",cx:at[0],cy:at[1],r:0.2},group)
label(group,item.name,item.x,item.y-0.42,item.z||0,"text-dim text-more")
}
function drawPin(group,item,index){
const lift=state.view==="model"?1.7:0,foot=project(item.x,item.y,0),head=project(item.x,item.y,lift),radius=0.38
if(lift)node("line",{class:"pin-stem",x1:foot[0],y1:foot[1],x2:head[0],y2:head[1]},group)
node("circle",{class:"pin-ring",cx:head[0],cy:head[1],r:radius},group)
const photo=item.card&&item.card.photo
if(isImage(photo)){
const clipId="pinClip"+state.floor+"x"+index
node("circle",{cx:head[0],cy:head[1],r:radius-0.05},node("clipPath",{id:clipId},defs))
node("image",{href:photo,x:head[0]-radius,y:head[1]-radius,width:radius*2,height:radius*2,preserveAspectRatio:"xMidYMid slice","clip-path":"url(#"+clipId+")"},group)
}else node("text",{class:"text-pin",x:head[0],y:head[1]},group).textContent=initials(item.card?item.card.title:item.name)
const up=project(item.x,item.y,lift)
node("text",{class:"text-name",x:up[0].toFixed(3),y:(up[1]-0.62).toFixed(3)},group).textContent=String((item.card?item.card.title:item.name)||"").slice(0,28)
}
function drawNote(group,item){
const at=project(item.x,item.y,item.z||0)
if(item.kind==="note")node("rect",{class:"shape-solid",x:at[0]-0.22,y:at[1]-0.22,width:0.44,height:0.44,rx:0.08},group)
label(group,item.name||(item.kind==="note"?"":item.label),item.x,item.y+(item.kind==="note"?0.5:0),item.z||0,"text")
}
function drawItem(item,index,floor){
const group=node("g",{class:"item kind-"+item.kind+" tone-"+toneOf(item)+(item.source==="ai"?" from-ai":"")+(state.selected===item.uid?" selected":""),tabindex:0,role:"button","aria-label":(item.card?item.card.title:item.name||item.label)+", "+item.label,"data-uid":item.uid},root)
if(/^#[0-9a-f]{6}$/i.test(item.color||""))group.setAttribute("color",item.color)
if(item.shape==="box")drawBox(group,item,floor)
else if(item.shape==="line")drawLine(group,item,floor)
else if(item.kind==="camera")drawCamera(group,item)
else if(item.kind==="pin")drawPin(group,item,index)
else drawNote(group,item)
}
function order(item){
const layer={zone:0,room:1,measure:2,window:3,door:3,wall:4,furniture:5,entry:5,device:6,camera:7,label:8,note:8,pin:9}[item.kind]||5
if(state.view!=="model"||layer<2)return layer*1000
const middleX=item.shape==="line"?(item.x+item.u)/2:item.shape==="box"?item.x+item.w/2:item.x,middleY=item.shape==="line"?(item.y+item.v)/2:item.shape==="box"?item.y+item.h/2:item.y
return 2000+depthOf(middleX,middleY)
}
function gridLine(parent,fromX,fromY,toX,toY){
const from=project(fromX,fromY,0),to=project(toX,toY,0)
node("line",{class:"grid",x1:from[0],y1:from[1],x2:to[0],y2:to[1]},parent)
}
function floorOutline(floor){
const given=Array.isArray(floor.outline)?floor.outline.filter((point)=>Array.isArray(point)&&point.length===2&&isFinite(point[0])&&isFinite(point[1])):[]
return given.length>=3?given.map((point)=>[Number(point[0]),Number(point[1])]):[[0,0],[floor.width_m,0],[floor.width_m,floor.depth_m],[0,floor.depth_m]]
}
function drawFloor(){
const floor=floorNow()
clear(root)
clear(defs)
const outline=floorOutline(floor)
const outlinePoints=points(outline.map((point)=>project(point[0],point[1],0)))
node("polygon",{points:outlinePoints},node("clipPath",{id:"floorClip"},defs))
node("polygon",{class:"floor",points:outlinePoints},root)
if(state.view==="plan"&&isImage(floor.background))node("image",{class:"backdrop",href:floor.background,x:0,y:0,width:floor.width_m,height:floor.depth_m,preserveAspectRatio:"none"},root)
const grid=node("g",{"clip-path":"url(#floorClip)"},root)
for(let x=1;x<floor.width_m;x+=1)gridLine(grid,x,0,x,floor.depth_m)
for(let y=1;y<floor.depth_m;y+=1)gridLine(grid,0,y,floor.width_m,y)
const sorted=floor.items.map((item,index)=>({item,index})).sort((first,second)=>order(first.item)-order(second.item))
const areas=sorted.filter((entry)=>entry.item.kind==="zone"||entry.item.kind==="room")
areas.forEach((entry)=>drawItem(entry.item,entry.index,floor))
const blocks=sightBlocks(floor)
floor.items.forEach((item)=>{if(item.kind==="camera")drawCone(item,blocks)})
sorted.filter((entry)=>areas.indexOf(entry)<0).forEach((entry)=>drawItem(entry.item,entry.index,floor))
applyView()
}
function applyView(){root.setAttribute("transform","translate("+state.panX.toFixed(2)+" "+state.panY.toFixed(2)+") scale("+state.scale.toFixed(4)+")")}
function fit(){
const floor=floorNow(),box=plan.getBoundingClientRect(),width=box.width||800,height=box.height||600,margin=state.view==="model"?floor.height_m+2:1
state.scale=Math.max(1,Math.min(width/(floor.width_m+margin*2),height/(floor.depth_m+margin*2)))
state.panX=(width-floor.width_m*state.scale)/2
state.panY=(height-floor.depth_m*state.scale)/2
applyView()
}
function zoom(factor,atX,atY){
const box=plan.getBoundingClientRect(),x=atX===undefined?box.width/2:atX,y=atY===undefined?box.height/2:atY,next=Math.max(2,Math.min(600,state.scale*factor)),ratio=next/state.scale
state.panX=x-(x-state.panX)*ratio
state.panY=y-(y-state.panY)*ratio
state.scale=next
applyView()
}
function section(title,parent){html("h3","",title,parent)}
function showCard(item){
state.selected=item?item.uid:""
Array.prototype.forEach.call(root.querySelectorAll(".item"),(element)=>element.classList.toggle("selected",element.getAttribute("data-uid")===state.selected))
clear(cardBox)
if(!item||!item.card){cardBox.hidden=true;return}
const card=item.card,head=html("div","card-head","",cardBox)
if(isImage(card.photo)){const photo=html("img","card-photo","",head);photo.src=card.photo;photo.alt=""}
const names=html("div","","",head)
html("h2","card-title",card.title,names)
html("p","card-subtitle",card.subtitle+(item.source==="ai"?" (AI suggested)":""),names)
const close=html("button","card-close","Close",head)
close.type="button"
close.addEventListener("click",()=>showCard(null))
if(card.fields.length){
section("Details",cardBox)
const list=html("dl","","",cardBox)
card.fields.forEach((field)=>{html("dt","",field.label,list);html("dd","",field.value,list)})
}
if(card.missing.length){
section("Missing",cardBox)
const chips=html("ul","chips","",cardBox)
card.missing.forEach((name)=>html("li","chip",name,chips))
}
if(card.links.length){
section("Linked",cardBox)
const chips=html("ul","chips","",cardBox)
card.links.forEach((link)=>html("li","chip chip-link",link.kind+": "+link.label,chips))
}
if(card.findings.length){
section("Findings",cardBox)
const list=html("dl","","",cardBox)
card.findings.forEach((finding)=>{html("dt","",finding.severity||"Finding",list);html("dd","",finding.title,list)})
}
if(card.notes){section("Notes",cardBox);html("p","card-notes",card.notes,cardBox)}
cardBox.hidden=false
}
function itemByUid(uid){return floorNow().items.filter((item)=>item.uid===uid)[0]||null}
function drawList(){
const list=document.getElementById("itemList"),floor=floorNow()
clear(list)
floor.items.filter((item)=>item.card&&["pin","device","camera","entry"].indexOf(item.kind)>=0).forEach((item)=>{
const button=html("button","",item.card.title+" ("+item.label+")",html("li","","",list))
button.type="button"
button.addEventListener("click",()=>showCard(item))
})
document.getElementById("listTitle").textContent=list.firstChild?"Items on this floor":"No pins, devices, cameras or entries on this floor"
}
function drawLegend(){
const legend=document.getElementById("legend"),seen={}
clear(legend)
floorNow().items.forEach((item)=>{
if(seen[item.label])return
seen[item.label]=true
const entry=html("span","legend-entry tone-"+toneOf(item),"",legend)
html("span","legend-swatch","",entry)
html("span","",item.label,entry)
})
}
function drawTabs(){
const tabs=document.getElementById("floorTabs")
clear(tabs)
data.floors.forEach((floor,index)=>{
const button=html("button",index===state.floor?"active":"",floor.name,tabs)
button.type="button"
button.setAttribute("aria-pressed",index===state.floor?"true":"false")
button.addEventListener("click",()=>{state.floor=index;showCard(null);refresh(true)})
})
}
function refresh(refit){
drawTabs()
drawFloor()
drawLegend()
drawList()
if(refit)fit()
}
function setView(view){
state.view=view
document.getElementById("viewPlan").classList.toggle("active",view==="plan")
document.getElementById("viewModel").classList.toggle("active",view==="model")
document.getElementById("viewPlan").setAttribute("aria-pressed",view==="plan"?"true":"false")
document.getElementById("viewModel").setAttribute("aria-pressed",view==="model"?"true":"false")
document.getElementById("turnTools").hidden=view!=="model"
refresh(true)
}
function turn(step){state.yaw=(state.yaw+step+360)%360;drawFloor()}
function pick(target){
let element=target
while(element&&element!==plan){
if(element.getAttribute&&element.getAttribute("data-uid"))return itemByUid(element.getAttribute("data-uid"))
element=element.parentNode
}
return null
}
document.getElementById("mapName").textContent=data.map.name
document.getElementById("mapMeta").textContent=[data.map.target,data.map.project,"Exported "+String(data.map.exported_at||"").slice(0,10)].filter(Boolean).join(" · ")
document.getElementById("notice").textContent=data.map.masked?"Personal data is masked in this export.":""
document.getElementById("viewPlan").addEventListener("click",()=>setView("plan"))
document.getElementById("viewModel").addEventListener("click",()=>setView("model"))
document.getElementById("zoomIn").addEventListener("click",()=>zoom(1.25))
document.getElementById("zoomOut").addEventListener("click",()=>zoom(0.8))
document.getElementById("zoomFit").addEventListener("click",fit)
document.getElementById("turnLeft").addEventListener("click",()=>turn(-15))
document.getElementById("turnRight").addEventListener("click",()=>turn(15))
document.getElementById("themeToggle").addEventListener("click",()=>{
const page=document.documentElement
page.setAttribute("data-theme",page.getAttribute("data-theme")==="light"?(data.map.theme==="royal"?"royal":"dark"):"light")
})
plan.addEventListener("wheel",(event)=>{
event.preventDefault()
const box=plan.getBoundingClientRect()
zoom(event.deltaY<0?1.12:0.89,event.clientX-box.left,event.clientY-box.top)
},{passive:false})
plan.addEventListener("pointerdown",(event)=>{state.drag={x:event.clientX,y:event.clientY,panX:state.panX,panY:state.panY,moved:false,target:event.target}})
window.addEventListener("pointermove",(event)=>{
if(!state.drag)return
const dx=event.clientX-state.drag.x,dy=event.clientY-state.drag.y
if(Math.abs(dx)+Math.abs(dy)>4){state.drag.moved=true;plan.classList.add("dragging")}
if(!state.drag.moved)return
state.panX=state.drag.panX+dx
state.panY=state.drag.panY+dy
applyView()
})
window.addEventListener("pointerup",()=>{
if(!state.drag)return
const drag=state.drag
state.drag=null
plan.classList.remove("dragging")
if(!drag.moved)showCard(pick(drag.target))
})
plan.addEventListener("keydown",(event)=>{
if(event.key==="Enter"||event.key===" "){const found=pick(event.target);if(found){event.preventDefault();showCard(found)}}
else if(event.key==="Escape")showCard(null)
else if(event.key==="+"||event.key==="=")zoom(1.25)
else if(event.key==="-")zoom(0.8)
else if(event.key==="0")fit()
else if(event.key==="ArrowLeft"&&state.view==="model")turn(-15)
else if(event.key==="ArrowRight"&&state.view==="model")turn(15)
})
window.addEventListener("resize",fit)
if(/model/.test(window.location.hash))setView("model")
else refresh(true)
})()
