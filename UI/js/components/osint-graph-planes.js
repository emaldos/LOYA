const OSP_SVG="http://www.w3.org/2000/svg"
const OSP_DRAG_SLACK=4
const OSP_SUB_CAP=70
let ospCounter=0
function ospCore(){return typeof LoyaOsintLayersCore!=="undefined"?LoyaOsintLayersCore:require("./osint-graph-layers-core.js")}
function ospNode(tag,className,attributes){
const node=document.createElementNS(OSP_SVG,tag)
if(className)node.setAttribute("class",className)
if(attributes)Object.keys(attributes).forEach((name)=>{if(attributes[name]!==false&&attributes[name]!==undefined&&attributes[name]!==null)node.setAttribute(name,String(attributes[name]))})
return node
}
function ospArc(radius,share){
const part=Math.max(0,Math.min(0.999,share))
const angle=-Math.PI/2+Math.PI*2*part
return "M0 "+(-radius)+"A"+radius+" "+radius+" 0 "+(part>0.5?1:0)+" 1 "+(Math.round(Math.cos(angle)*radius*100)/100)+" "+(Math.round(Math.sin(angle)*radius*100)/100)
}
function ospCreate(host,settings){
const core=ospCore()
const options=settings||{}
const uid=++ospCounter
const view={data:{nodes:[],edges:[],positions:{}},camera:core.olcCamera(options.camera),flat:options.flat===true,layers:[],hidden:new Set(),selected:"",edge:"",scene:null,pools:{level:new Map(),node:new Map(),edge:new Map(),pill:new Map(),riser:new Map(),plane:new Map(),label:new Map()},drag:null,frame:0,size:{width:0,height:0},observer:null,dead:false}
const svg=ospNode("svg","osp"+(options.className?" "+options.className:""),{tabindex:"0",role:"application","aria-label":options.label||"Connection layers. Drag or use the arrow keys to turn the view, plus and minus zoom, 0 resets."})
const defs=ospNode("defs")
const risers=ospNode("g","osp-risers")
const levels=ospNode("g","osp-levels")
const labels=ospNode("g","osp-plane-labels")
svg.append(defs,risers,levels,labels)
host.appendChild(svg)
const call=(name,value,extra)=>{if(typeof options[name]==="function")try{return options[name](value,extra)}catch(_){return undefined}return undefined}
const motion=()=>typeof options.motion==="function"?options.motion()!==false:true
function measure(){
const rect=host.getBoundingClientRect()
const width=Math.floor(rect.width)||Number(options.width)||0,height=Math.floor(rect.height)||Number(options.height)||0
if(width<2||height<2)return false
view.size={width,height}
svg.setAttribute("viewBox","0 0 "+width+" "+height)
return true
}
function queue(){
if(view.frame||view.dead)return
view.frame=requestAnimationFrame(()=>{view.frame=0;render()})
}
function level(id){
let group=view.pools.level.get(id)
if(group)return group
group=ospNode("g","osp-level",{"data-layer":id})
group.append(ospNode("polygon","osp-plane osp-layer-"+id),ospNode("path","osp-grid osp-layer-"+id),ospNode("g","osp-edges"),ospNode("g","osp-pills"),ospNode("g","osp-nodes"))
view.pools.level.set(id,group)
return group
}
function sweep(pool,used){pool.forEach((element,key)=>{if(!used.has(key)){element.remove();pool.delete(key)}})}
function buildNode(item,size){
const node=item.node
const group=ospNode("g","osp-node osp-type-"+node.type,{"data-id":item.id})
group.append(ospNode("circle","osp-glow",{r:Math.round(size*2.3)}),ospNode("circle","osp-halo",{r:size+5}),ospNode("circle","osp-disc",{r:size}))
const photo=call("photo",node)||""
const glyph=call("glyph",node.type)||""
if(photo){
const clip=ospNode("clipPath","",{id:"osp-clip-"+uid+"-"+view.pools.node.size})
clip.appendChild(ospNode("circle","",{r:size-1.5}))
defs.appendChild(clip)
group.appendChild(ospNode("image","osp-photo",{href:photo,x:-(size-1.5),y:-(size-1.5),width:(size-1.5)*2,height:(size-1.5)*2,preserveAspectRatio:"xMidYMid slice","clip-path":"url(#"+clip.getAttribute("id")+")"}))
group.appendChild(ospNode("circle","osp-badge",{cx:Math.round(size*0.74),cy:Math.round(size*0.74),r:6.5}))
if(glyph)group.appendChild(ospNode("path","osp-badge-glyph",{d:glyph,transform:"translate("+(Math.round(size*0.74)-4.2)+" "+(Math.round(size*0.74)-4.2)+") scale(0.35)"}))
}else if(glyph){const side=size*1.12;group.appendChild(ospNode("path","osp-glyph",{d:glyph,transform:"translate("+(-side/2)+" "+(-side/2)+") scale("+(Math.round(side/24*1000)/1000)+")"}))}
const complete=Number(node.completeness)
if(isFinite(complete)&&complete>=0&&node.completeness!==null&&node.completeness!==undefined&&node.completeness!=="")group.appendChild(ospNode("path","osp-arc is-"+(complete>=80?"ok":complete>=40?"warn":"low"),{d:ospArc(size+2.6,complete/100)}))
if(node.review)group.appendChild(ospNode("circle","osp-lock",{cx:-Math.round(size*0.74),cy:-Math.round(size*0.74),r:4}))
const title=ospNode("text","osp-title",{y:size+15,"text-anchor":"middle"})
const sub=ospNode("text","osp-sub",{y:size+27,"text-anchor":"middle"})
const detail=ospNode("text","osp-detail",{y:size+39,"text-anchor":"middle"})
group.append(title,sub,detail)
group.appendChild(ospNode("title"))
return group
}
function render(){
if(view.dead||!measure())return
const scene=core.olcScene(view.data,{camera:view.camera,width:view.size.width,height:view.size.height,layers:view.layers,hidden:Array.from(view.hidden),flat:view.flat,cap:options.cap})
view.scene=scene
svg.classList.toggle("is-flat",view.flat)
svg.classList.toggle("is-picked",!!view.selected||!!view.edge)
const near=new Set()
if(view.selected){near.add(view.selected);view.data.edges.forEach((edge)=>{if(edge.source===view.selected)near.add(edge.target);else if(edge.target===view.selected)near.add(edge.source)})}
if(view.edge){const found=view.data.edges.find((edge)=>edge.id===view.edge);if(found){near.add(found.source);near.add(found.target)}}
const usedLevels=new Set(),usedNodes=new Set(),usedEdges=new Set(),usedPills=new Set(),usedRisers=new Set(),usedLabels=new Set()
const order=scene.flat?[{id:scene.nodes.length?scene.nodes[0].layer:core.OLC_ALL}]:scene.planes.slice().reverse()
const planeIds=scene.flat?Array.from(new Set(scene.nodes.map((item)=>item.layer).concat(scene.edges.map((item)=>item.plane)))):order.map((plane)=>plane.id)
planeIds.forEach((id,position)=>{const group=level(id);usedLevels.add(id);if(levels.children[position]!==group)levels.insertBefore(group,levels.children[position]||null)})
scene.planes.forEach((plane)=>{
const group=level(plane.id)
group.classList.toggle("is-off",plane.off)
group.children[0].setAttribute("points",plane.points)
group.children[1].setAttribute("d",plane.grid)
let label=view.pools.label.get(plane.id)
if(!label){
label=ospNode("g","osp-plane-label osp-layer-"+plane.id,{role:"button",tabindex:"0","data-plane":plane.id})
label.append(ospNode("rect","",{y:-10,height:20,rx:10}),ospNode("circle","osp-plane-dot",{cx:-0,cy:0,r:3.5}),ospNode("text","",{y:3.6,"text-anchor":"end"}))
view.pools.label.set(plane.id,label)
labels.appendChild(label)
}
usedLabels.add(plane.id)
const text=plane.label.toUpperCase()+"  "+plane.count
const wide=text.length*6.1+30
label.children[0].setAttribute("x",String(-wide))
label.children[0].setAttribute("width",String(wide))
label.children[1].setAttribute("cx",String(-wide+12))
label.children[2].setAttribute("x","-10")
label.children[2].textContent=text
label.setAttribute("transform","translate("+plane.labelAt[0]+" "+plane.labelAt[1]+")")
label.setAttribute("aria-pressed",String(!plane.off))
label.setAttribute("aria-label",plane.label+" layer, "+plane.count+" links, "+(plane.off?"hidden":"shown"))
label.classList.toggle("is-off",plane.off)
})
if(scene.flat)planeIds.forEach((id)=>{const group=level(id);group.classList.remove("is-off");group.children[0].setAttribute("points","");group.children[1].setAttribute("d","")})
const pills=scene.edges.length<=(view.layers.length===1?core.OLC_PILL_EDGES:scene.flat?36:26)
const dots=motion()&&scene.edges.length<=core.OLC_DOT_EDGES&&options.dots!==false
scene.edges.forEach((item)=>{
usedEdges.add(item.key)
let path=view.pools.edge.get(item.key)
if(!path){
path=ospNode("g","osp-edge osp-layer-"+item.layer+(item.dashed?" is-dashed":""),{"data-edge":item.id})
path.append(ospNode("path","osp-edge-hit"),ospNode("path","osp-edge-line"))
view.pools.edge.set(item.key,path)
level(item.plane).children[2].appendChild(path)
}
path.children[0].setAttribute("d",item.path)
path.children[1].setAttribute("d",item.path)
const lit=!near.size||(near.has(item.edge.source)&&near.has(item.edge.target)&&(view.edge?view.edge===item.id:true))
path.classList.toggle("is-dim",!lit)
path.classList.toggle("is-selected",view.edge===item.id)
const dot=path.children[2]
if(dots&&!dot){const made=ospNode("circle","osp-dot",{r:2.3});const move=ospNode("animateMotion","",{dur:(2.2+(view.pools.edge.size%7)*0.23)+"s",repeatCount:"indefinite",path:item.path});made.appendChild(move);path.appendChild(made)}
else if(dots&&dot)dot.firstChild.setAttribute("path",item.path)
else if(dot)dot.remove()
const label=core.olcTrim(item.edge.label,22)
if(pills&&label||view.edge===item.id&&label){
usedPills.add(item.key)
let pill=view.pools.pill.get(item.key)
if(!pill){
pill=ospNode("g","osp-pill osp-layer-"+item.layer,{"data-edge":item.id})
const wide=label.length*5.6+14
pill.append(ospNode("rect","",{x:-wide/2,y:-8,width:wide,height:16,rx:8}),ospNode("text","",{y:3.3,"text-anchor":"middle"}))
pill.children[1].textContent=label
view.pools.pill.set(item.key,pill)
level(item.plane).children[3].appendChild(pill)
}
pill.setAttribute("transform","translate("+item.middle[0]+" "+item.middle[1]+")")
pill.classList.toggle("is-dim",!lit)
}
})
const few=scene.nodes.length<=(scene.flat?core.OLC_LABEL_CAP:72)
const subs=scene.flat&&scene.nodes.length<=OSP_SUB_CAP
scene.nodes.forEach((item)=>{
usedNodes.add(item.key)
const size=Math.round(core.olcNodeSize(item.node)*(scene.flat?1:0.82))
let group=view.pools.node.get(item.key)
if(!group){group=buildNode(item,size);view.pools.node.set(item.key,group);level(item.layer).children[4].appendChild(group)}
group.setAttribute("transform","translate("+item.x+" "+item.y+")")
const chosen=item.id===view.selected
const lit=!near.size||near.has(item.id)
group.classList.toggle("is-root",item.node.root===true)
group.classList.toggle("is-review",item.node.review===true)
group.classList.toggle("is-suggested",item.node.suggested===true)
group.classList.toggle("is-selected",chosen)
group.classList.toggle("is-dim",!lit)
const named=few||chosen||item.node.root===true||(near.size>0&&near.has(item.id))
const texts=group.querySelectorAll("text")
const title=named?core.olcTrim(call("title",item.node)||item.node.text||item.node.label,chosen?40:22):""
if(texts[0].textContent!==title)texts[0].textContent=title
const sub=named&&(subs||chosen)?core.olcTrim(call("sub",item.node)||"",26):""
if(texts[1].textContent!==sub)texts[1].textContent=sub
const focusLayer=scene.flat?(view.layers.length===1?view.layers[0]:""):item.layer
const detail=named&&(chosen||(subs&&focusLayer&&(!scene.flat||view.layers.length===1)))?core.olcTrim(call("detail",item.node,focusLayer)||"",30):""
if(texts[2].textContent!==detail)texts[2].textContent=detail
const tip=group.lastChild
const full=(call("title",item.node)||item.node.text||item.node.label||"")
if(tip.textContent!==full)tip.textContent=full
})
scene.risers.forEach((item)=>{
usedRisers.add(item.key)
let path=view.pools.riser.get(item.key)
if(!path){path=ospNode("path","osp-riser");view.pools.riser.set(item.key,path);risers.appendChild(path)}
path.setAttribute("d",item.path)
path.classList.toggle("is-lit",near.has(item.id))
})
sweep(view.pools.node,usedNodes);sweep(view.pools.edge,usedEdges);sweep(view.pools.pill,usedPills);sweep(view.pools.riser,usedRisers);sweep(view.pools.label,usedLabels);sweep(view.pools.level,usedLevels)
call("onRender",scene)
}
function point(event){const rect=svg.getBoundingClientRect();return [(event.clientX-rect.left)*view.size.width/Math.max(1,rect.width),(event.clientY-rect.top)*view.size.height/Math.max(1,rect.height)]}
function pickFrom(target){
const plane=target.closest?target.closest("[data-plane]"):null
if(plane)return {plane:plane.getAttribute("data-plane")}
const node=target.closest?target.closest("[data-id]"):null
if(node)return {node:node.getAttribute("data-id")}
const edge=target.closest?target.closest("[data-edge]"):null
if(edge)return {edge:edge.getAttribute("data-edge")}
return {}
}
function onDown(event){
if(event.button!==0)return
const spot=point(event)
view.drag={pointer:event.pointerId,startX:spot[0],startY:spot[1],lastX:spot[0],lastY:spot[1],moved:false,hit:pickFrom(event.target)}
try{svg.setPointerCapture(event.pointerId)}catch(_){}
}
function onMove(event){
const drag=view.drag
if(!drag||drag.pointer!==event.pointerId)return
const spot=point(event)
if(!drag.moved&&Math.abs(spot[0]-drag.startX)+Math.abs(spot[1]-drag.startY)<OSP_DRAG_SLACK)return
drag.moved=true
svg.classList.add("is-grabbing")
const deltaX=spot[0]-drag.lastX,deltaY=spot[1]-drag.lastY
drag.lastX=spot[0];drag.lastY=spot[1]
if(view.flat||event.shiftKey)view.camera=core.olcCamera(Object.assign({},view.camera,{panX:view.camera.panX+deltaX,panY:view.camera.panY+deltaY}))
else view.camera=core.olcRotate(view.camera,deltaX,deltaY)
call("onCamera",view.camera)
queue()
}
function onUp(event){
const drag=view.drag
if(!drag||drag.pointer!==event.pointerId)return
view.drag=null
svg.classList.remove("is-grabbing")
try{svg.releasePointerCapture(event.pointerId)}catch(_){}
if(drag.moved||event.type==="pointercancel")return
if(drag.hit.plane){toggle(drag.hit.plane);return}
if(drag.hit.node){select(drag.hit.node,true,{open:event.shiftKey===true});return}
if(drag.hit.edge){selectEdge(drag.hit.edge,true,{open:event.shiftKey===true});return}
if(view.selected||view.edge){view.selected="";view.edge="";queue();call("onPick","");call("onEdge",null)}
}
function onWheel(event){
event.preventDefault()
const amount=event.deltaMode===1?event.deltaY*16:event.deltaY
zoom(Math.exp(-Math.max(-240,Math.min(240,amount))*0.0016))
}
function zoom(factor){view.camera=core.olcCamera(Object.assign({},view.camera,{zoom:view.camera.zoom*factor}));call("onCamera",view.camera);queue()}
function onKey(event){
if(event.ctrlKey||event.metaKey||event.altKey)return
const key=event.key
const take=()=>{event.preventDefault();event.stopPropagation()}
const target=event.target
if((key==="Enter"||key===" ")&&target&&target.getAttribute&&target.getAttribute("data-plane")){take();toggle(target.getAttribute("data-plane"));return}
const turn={ArrowLeft:[-14,0],ArrowRight:[14,0],ArrowUp:[0,-14],ArrowDown:[0,14]}[key]
if(turn){take();if(view.flat||event.shiftKey)view.camera=core.olcCamera(Object.assign({},view.camera,{panX:view.camera.panX-turn[0]*3,panY:view.camera.panY-turn[1]*3}));else view.camera=core.olcRotate(view.camera,turn[0],turn[1]);call("onCamera",view.camera);queue();return}
if(key==="+"||key==="="){take();zoom(1.25);return}
if(key==="-"||key==="_"){take();zoom(0.8);return}
if(key==="0"||key==="f"||key==="F"){take();reset();return}
if(key==="Escape"&&(view.selected||view.edge)){take();view.selected="";view.edge="";queue();call("onPick","");call("onEdge",null)}
}
function toggle(id){
if(view.hidden.has(id))view.hidden.delete(id);else view.hidden.add(id)
queue()
call("onLayer",id,!view.hidden.has(id))
}
function select(id,tell,info){
view.selected=id&&view.data.nodes.some((node)=>node.id===id)?id:""
view.edge=""
queue()
if(tell)call("onPick",view.selected,info||{open:false})
}
function selectEdge(id,tell,info){
const found=view.data.edges.find((edge)=>edge.id===id)||null
view.edge=found?id:""
view.selected=""
queue()
if(tell)call("onEdge",found,info||{open:false})
}
function onDouble(event){
const hit=pickFrom(event.target)
if(hit.node)select(hit.node,true,{open:true})
else if(hit.edge)selectEdge(hit.edge,true,{open:true})
}
function reset(){view.camera=core.olcCamera(options.camera);view.hidden=new Set();call("onCamera",view.camera);queue()}
function clear(){Object.keys(view.pools).forEach((name)=>{view.pools[name].forEach((element)=>element.remove());view.pools[name]=new Map()});while(defs.firstChild)defs.removeChild(defs.firstChild)}
svg.addEventListener("pointerdown",onDown)
svg.addEventListener("dblclick",onDouble)
svg.addEventListener("pointermove",onMove)
svg.addEventListener("pointerup",onUp)
svg.addEventListener("pointercancel",onUp)
svg.addEventListener("wheel",onWheel,{passive:false})
svg.addEventListener("keydown",onKey)
if(typeof ResizeObserver!=="undefined"){view.observer=new ResizeObserver(queue);view.observer.observe(host)}
return {
element:svg,
state:view,
setData(data){view.data={nodes:(data&&data.nodes)||[],edges:(data&&data.edges)||[],positions:(data&&data.positions)||{}};clear();if(view.selected&&!view.data.nodes.some((node)=>node.id===view.selected))view.selected="";queue()},
setLayers(list){view.layers=Array.isArray(list)?list.slice():[];queue()},
setFlat(flat){if(view.flat===!!flat)return;view.flat=!!flat;view.camera=core.olcCamera(options.camera);clear();queue()},
setCamera(camera){view.camera=core.olcCamera(camera);queue()},
camera(){return Object.assign({},view.camera)},
zoom,
select:(id)=>select(id,false),
selectEdge:(id)=>selectEdge(id,false),
toggleLayer:toggle,
reset,
refresh(){clear();queue()},
renderNow:render,
destroy(){view.dead=true;if(view.frame)cancelAnimationFrame(view.frame);if(view.observer)view.observer.disconnect();svg.remove()}
}
}
const LoyaOsintPlanes={create:ospCreate,arc:ospArc}
if(typeof window!=="undefined")window.LoyaOsintPlanes=LoyaOsintPlanes
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintPlanes
