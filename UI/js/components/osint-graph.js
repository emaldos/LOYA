const OGV_INKS=["background","text","dim","edge","stored","derived","path","select","warn","danger","accent"]
const OGV_FONT_SIZE=11
const OGV_DRAW_LIVE_MAX=1500
const OGV_SAVE_DELAY=700
const OGV_SETTLE_DELAY=140
const ogv={host:null,context:null,dom:null,graph:null,shown:{nodes:[],edges:[],clustered:false,types:[]},byId:new Map(),layout:null,positions:{},bends:{},view:{x:0,y:0,scale:1},size:{width:0,height:0,ratio:1},colors:{},shapes:new Map(),glyphs:new Map(),font:"sans-serif",settings:{hideDerived:false,labels:"always",maxNodes:OGC_NODES_DEFAULT,focus:"",depth:2},openTypes:new Set(),pins:{},savedPins:{},selected:"",focused:"",hover:"",hoverEdge:"",edgeSelected:"",path:null,drag:null,token:0,frame:0,layoutFrame:0,saveTimer:0,movedAt:0,labels:{},labelsDirty:true,signature:"",viewRef:null,observer:null,themeWatcher:null,fitted:false,loading:false,error:"",status:"",box:null,expandOffsets:{graph:null,next:{}}}
function ogvEmptyPath(){return {on:false,start:"",end:"",armed:"",hops:4,relations:new Set(OSC_RELATIONS),relationsOpen:false,result:null,index:0,busy:false,token:0,error:""}}
function ogvElement(tag,className,text,attributes){return osvEl(tag,className,text,attributes)}
function ogvToolButton(id,label,icon,title){return osvButton("pf-button osg-tool",label,icon,{"data-tool":id,title:title||label,"aria-label":title||label})}
function ogvReducedMotion(){return document.documentElement.getAttribute("data-motion")==="reduce"}
function ogvMount(host,context){
ogvUnmount()
ogv.host=host
ogv.context=context
ogv.path=ogvEmptyPath()
ogv.settings={hideDerived:false,labels:"always",maxNodes:OGC_NODES_DEFAULT,focus:"",depth:2}
ogv.openTypes=new Set()
ogv.pins={}
ogv.savedPins={}
ogv.selected="";ogv.focused="";ogv.hover="";ogv.hoverEdge="";ogv.edgeSelected=""
ogv.graph=null;ogv.viewRef=null;ogv.signature="";ogv.fitted=false;ogv.error="";ogv.status=""
const root=ogvElement("div","osg")
const dom={root,bar:ogvElement("div","osg-bar","",{role:"toolbar","aria-label":"Graph tools"}),pathbar:ogvElement("div","osg-pathbar is-hidden","",{role:"group","aria-label":"Find a path"}),notices:ogvElement("div","osg-notices is-hidden"),stage:ogvElement("div","osg-stage"),canvas:ogvElement("canvas","osg-canvas","",{tabindex:"0",role:"application","aria-label":"OSINT graph. Arrow keys move between entities, Enter opens the details, Shift and arrow keys move the view.","aria-describedby":"osgLive"}),minimap:ogvElement("canvas","osg-minimap","",{width:"160",height:"110","aria-hidden":"true"}),tip:ogvElement("div","osg-tip is-hidden","",{role:"tooltip"}),edge:ogvElement("div","osg-edge is-hidden","",{role:"status"}),legend:ogvElement("div","osg-legend","",{"aria-label":"Legend"}),cover:ogvElement("div","osg-cover is-hidden"),live:ogvElement("div","osv-sr","",{id:"osgLive","aria-live":"polite"}),probes:ogvElement("div","osg-probes","",{"aria-hidden":"true"})}
OGV_INKS.concat(Object.keys(OGC_KINDS).filter((name)=>name!=="cluster")).forEach((name)=>dom.probes.appendChild(ogvElement("i","osg-ink-"+name,"",{"data-ink":name})))
dom.stage.append(dom.canvas,dom.minimap,dom.legend,dom.edge,dom.tip,dom.cover,dom.probes)
root.append(dom.bar,dom.pathbar,dom.notices,dom.stage,dom.live)
ogv.dom=dom
ogvBuildBar()
host.appendChild(root)
dom.canvas.addEventListener("pointerdown",ogvPointerDown)
dom.canvas.addEventListener("pointermove",ogvPointerMove)
dom.canvas.addEventListener("pointerup",ogvPointerUp)
dom.canvas.addEventListener("pointercancel",ogvPointerUp)
dom.canvas.addEventListener("pointerleave",ogvPointerLeave)
dom.canvas.addEventListener("dblclick",ogvDoubleClick)
dom.canvas.addEventListener("wheel",ogvWheel,{passive:false})
dom.canvas.addEventListener("keydown",ogvKeydown)
dom.canvas.addEventListener("focus",()=>{if(!ogv.focused&&ogv.shown.nodes.length)ogvSetFocus(ogv.selected&&ogv.byId.has(ogv.selected)?ogv.selected:ogv.graph&&ogv.byId.has(ogv.graph.root)?ogv.graph.root:ogv.shown.nodes[0].id,false);ogvQueue()})
dom.canvas.addEventListener("blur",ogvQueue)
dom.minimap.addEventListener("pointerdown",ogvMinimapPointer)
dom.minimap.addEventListener("pointermove",(event)=>{if(event.buttons&1)ogvMinimapPointer(event)})
if(typeof ResizeObserver!=="undefined"){ogv.observer=new ResizeObserver(ogvResize);ogv.observer.observe(dom.stage)}
if(typeof MutationObserver!=="undefined"){ogv.themeWatcher=new MutationObserver(()=>{ogvReadColors();ogvQueue()});ogv.themeWatcher.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme","class","style","data-zoom"]})}
ogvReadColors()
}
function ogvUnmount(){
if(!ogv.dom)return
ogvFlushPins()
if(ogv.frame)cancelAnimationFrame(ogv.frame)
if(ogv.layoutFrame)cancelAnimationFrame(ogv.layoutFrame)
if(ogv.observer)ogv.observer.disconnect()
if(ogv.themeWatcher)ogv.themeWatcher.disconnect()
if(ogv.dom.root.parentNode)ogv.dom.root.parentNode.removeChild(ogv.dom.root)
ogv.token++
ogv.frame=0;ogv.layoutFrame=0;ogv.observer=null;ogv.themeWatcher=null;ogv.dom=null;ogv.host=null;ogv.context=null;ogv.graph=null;ogv.layout=null;ogv.positions={};ogv.viewRef=null;ogv.drag=null
ogv.shown={nodes:[],edges:[],clustered:false,types:[]}
ogv.byId=new Map()
}
function ogvBuildBar(){
const bar=ogv.dom.bar
const group=(label)=>{const box=ogvElement("div","osg-group","",{role:"group","aria-label":label});bar.appendChild(box);return box}
const view=group("View")
view.append(ogvToolButton("fit","","maximize","Fit the graph (0)"),ogvToolButton("zoom-out","","osg-zoom-out","Zoom out (-)"),ogvToolButton("zoom-in","","osg-zoom-in","Zoom in (+)"))
const explore=group("Explore")
explore.append(ogvToolButton("expand","Expand","osg-expand","Add up to "+OGC_EXPAND_STEP+" neighbours of the selected entity, press again for the next "+OGC_EXPAND_STEP+" (X)"),ogvToolButton("focus","Focus","target","Show only what is near the selected entity"))
const depth=ogvElement("select","pf-select osg-depth","",{"aria-label":"Focus depth",title:"How many links away from the focused entity"})
for(let level=1;level<=OGC_DEPTH_MAX;level++)depth.appendChild(ogvElement("option","",level===1?"1 link away":level+" links away",{value:String(level)}))
depth.value=String(ogv.settings.depth)
depth.addEventListener("change",()=>{ogv.settings.depth=Number(depth.value)||2;if(ogv.settings.focus)ogvLoad()})
explore.appendChild(depth)
explore.appendChild(ogvToolButton("all","Show all","close","Leave the focus and show the whole profile"))
const pin=group("Layout")
pin.append(ogvToolButton("pin","Pin","pin","Pin or release the selected entity (P). Dragging an entity pins it."),ogvToolButton("unpin","Release all","","Release every pinned entity"))
const show=group("Display")
show.append(ogvToolButton("derived","Derived","osg-derived","Show or hide derived links (D)"),ogvToolButton("labels","Labels","osg-labels","Labels always or only on hover (L)"))
const path=group("Path")
path.appendChild(ogvToolButton("path","Find path","osg-path","Find how two entities connect"))
bar.appendChild(ogvElement("span","osv-spacer"))
ogv.dom.status=ogvElement("span","osg-status","",{role:"status"})
bar.appendChild(ogv.dom.status)
ogv.dom.depth=depth
bar.addEventListener("click",(event)=>{const button=event.target.closest("[data-tool]");if(button&&!button.disabled)ogvTool(button.dataset.tool)})
}
function ogvTool(id){
if(id==="fit")ogvFit(true)
else if(id==="zoom-in")ogvZoom(1.3)
else if(id==="zoom-out")ogvZoom(1/1.3)
else if(id==="expand")ogvExpand(ogv.selected||ogv.focused)
else if(id==="focus")ogvFocusOn(ogv.selected||ogv.focused)
else if(id==="all"){ogv.settings.focus="";ogv.fitted=false;ogvLoad()}
else if(id==="pin")ogvTogglePin(ogv.selected||ogv.focused)
else if(id==="unpin")ogvReleaseAll()
else if(id==="derived"){ogv.settings.hideDerived=!ogv.settings.hideDerived;ogvRebuild(true);ogvSay(ogv.settings.hideDerived?"Derived links hidden":"Derived links shown");if(ogv.path&&ogv.path.start&&ogv.path.end&&ogv.path.result)ogvPathFind()}
else if(id==="labels"){ogv.settings.labels=ogv.settings.labels==="always"?"hover":"always";ogv.labelsDirty=true;ogvSyncBar();ogvQueue();ogvSay(ogv.settings.labels==="always"?"Labels always shown":"Labels on hover only")}
else if(id==="path")ogvPathToggle()
}
function ogvEntityId(id){return id&&ogv.byId.has(id)&&!ogv.byId.get(id).cluster?id:""}
function ogvSyncBar(){
const dom=ogv.dom
if(!dom)return
const chosen=ogvEntityId(ogv.selected||ogv.focused)
const set=(tool,settings)=>{
const button=dom.bar.querySelector('[data-tool="'+tool+'"]')
if(!button)return
if(settings.disabled!==undefined)button.disabled=settings.disabled
if(settings.on!==undefined){button.classList.toggle("is-on",settings.on);button.setAttribute("aria-pressed",String(settings.on))}
if(settings.hidden!==undefined)button.classList.toggle("is-hidden",settings.hidden)
if(settings.label!==undefined){const span=button.querySelector("span");if(span)span.textContent=settings.label}
}
const ready=!!ogv.graph&&!ogv.loading
set("fit",{disabled:!ready});set("zoom-in",{disabled:!ready});set("zoom-out",{disabled:!ready})
set("expand",{disabled:!ready||!chosen})
set("focus",{disabled:!ready||!chosen,on:!!ogv.settings.focus})
set("all",{hidden:!ogv.settings.focus})
dom.depth.classList.toggle("is-hidden",!ogv.settings.focus)
set("pin",{disabled:!ready||!chosen,on:!!chosen&&!!ogv.pins[chosen],label:chosen&&ogv.pins[chosen]?"Release":"Pin"})
set("unpin",{disabled:!Object.keys(ogv.pins).length,hidden:!Object.keys(ogv.pins).length})
set("derived",{on:!ogv.settings.hideDerived,disabled:!ready})
set("labels",{on:ogv.settings.labels==="always",label:ogv.settings.labels==="always"?"Labels":"Labels on hover"})
set("path",{on:ogv.path.on,disabled:!ready})
dom.status.textContent=ogv.status||(ready?oscPlural(ogv.shown.nodes.length,"node")+", "+oscPlural(ogv.shown.edges.length,"link"):"")
}
function ogvSay(text){
ogv.status=text||""
if(ogv.dom){ogv.dom.live.textContent=text||"";ogvSyncBar()}
}
function ogvReadColors(){
if(!ogv.dom)return
const colors={}
Array.from(ogv.dom.probes.children).forEach((probe)=>{colors[probe.dataset.ink]=getComputedStyle(probe).color||"#888888"})
ogv.colors=colors
ogv.font=getComputedStyle(ogv.dom.root).fontFamily||"sans-serif"
ogv.labelsDirty=true
}
function ogvSignature(context){return String(context.targetId)+"|"+String(context.filters&&context.filters.type||"")}
function ogvAllowed(){
const context=ogv.context
if(!context||!context.view||!oscActiveFilterCount(context.filters))return null
return new Set((context.entities||[]).map((entity)=>entity.ref))
}
function ogvByRef(){
const map=new Map()
const view=ogv.context&&ogv.context.view
if(view)view.entities.forEach((entity)=>map.set(entity.ref,entity))
return map
}
function ogvRefresh(host,context){
if(!ogv.dom||ogv.host!==host)ogvMount(host,context)
const before=ogv.context
ogv.context=context
const signature=ogvSignature(context)
if(context.view!==ogv.viewRef||signature!==ogv.signature){
if(String(context.targetId)!==ogv.signature.split("|")[0]){ogv.settings.focus="";ogv.openTypes=new Set();ogv.path=ogvEmptyPath();ogv.selected="";ogv.focused="";ogv.fitted=false;ogv.pins={};ogv.savedPins={};ogvPathRender()}
if(signature!==ogv.signature)ogv.fitted=false
ogv.viewRef=context.view
ogv.signature=signature
ogvLoad()
return
}
if(!ogv.graph)return
if(!before||before.reveal!==context.reveal){ogcRelabel(ogv.graph,ogvByRef(),context.reveal);ogv.labelsDirty=true;ogvPathRender();ogvEdgeCard()}
ogvRebuild(true)
ogvResize()
}
function ogvCover(kind,title,text,action){
const cover=ogv.dom.cover
osvClear(cover)
cover.classList.toggle("is-hidden",!kind)
ogv.dom.canvas.classList.toggle("is-hidden",kind==="empty"||kind==="error")
ogv.dom.minimap.classList.toggle("is-off",!!kind)
ogv.dom.legend.classList.toggle("is-hidden",!!kind)
if(!kind)return
if(kind==="loading"){cover.appendChild(ogvElement("p","osv-loading-text","Loading the graph..."));return}
cover.appendChild(osvEmpty(kind==="error"?"warning":"osint-graph",title,text,action?[action]:[]))
}
function ogvLoad(){
const context=ogv.context
if(!context||!ogv.dom)return Promise.resolve(false)
const token=++ogv.token
ogv.loading=true
ogv.error=""
if(!ogv.graph)ogvCover("loading")
ogvSyncBar()
const options=ogcOptions({hideDerived:false,maxNodes:ogv.settings.maxNodes,type:context.filters&&context.filters.type,focus:ogv.settings.focus,depth:ogv.settings.depth})
return context.call("graph",[context.targetId,options]).then((raw)=>{
if(token!==ogv.token||!ogv.dom)return false
ogv.loading=false
ogv.graph=ogcNormalize(raw,ogvByRef(),ogv.context.reveal)
ogv.pins=Object.assign({},ogv.graph.pins)
ogv.savedPins=Object.assign({},ogv.graph.pins)
ogv.status=""
if(ogv.path.result&&ogv.path.result.status==="found")ogvPathAdopt()
ogvRebuild(ogv.fitted)
return true
}).catch((error)=>{
if(token!==ogv.token||!ogv.dom)return false
ogv.loading=false
if(ogv.settings.focus){ogv.settings.focus="";return ogvLoad()}
ogv.graph=null
ogv.error=oscErrorText(error,"The graph could not be loaded")
ogvCover("error","The graph could not be loaded",ogv.error,{label:"Try again",icon:"refresh",primary:true,run:()=>ogvLoad()})
ogvSyncBar()
return false
})
}
function ogvKeep(){
const keep=new Set()
if(ogv.path.start)keep.add(ogv.path.start)
if(ogv.path.end)keep.add(ogv.path.end)
const current=ogvCurrentPath()
if(current)current.refs.forEach((ref)=>keep.add(ref))
if(ogv.settings.focus)keep.add(ogv.settings.focus)
return keep
}
function ogvRebuild(keepPlaces){
const dom=ogv.dom,graph=ogv.graph
if(!dom||!graph)return
const keep=ogvKeep()
const visible=ogcVisible(graph,{allowed:ogvAllowed(),keep,hideDerived:ogv.settings.hideDerived,origins:ogv.context&&ogv.context.filters?ogv.context.filters.origins:null})
const shown=ogcShouldCluster(graph,visible.nodes.length)?ogcClusterize(visible.nodes,visible.edges,{open:ogv.openTypes,keep}):{nodes:visible.nodes,edges:visible.edges,clustered:false,types:[]}
if(!shown.clustered)ogcDegrees(shown)
const order=Object.keys(OGC_KINDS)
shown.nodes=shown.nodes.slice().sort((first,second)=>(first.cluster?1:0)-(second.cluster?1:0)||order.indexOf(first.type)-order.indexOf(second.type))
const sameNodes=keepPlaces&&ogv.layout&&shown.nodes.length===ogv.shown.nodes.length&&shown.nodes.every((node)=>ogv.byId.has(node.id))
const sameEdges=sameNodes&&shown.edges.length===ogv.shown.edges.length
ogv.shown=shown
ogv.byId=new Map(shown.nodes.map((node)=>[node.id,node]))
ogv.bends=ogcBends(shown.edges)
if(ogv.selected&&!ogv.byId.has(ogv.selected))ogv.selected=""
if(ogv.focused&&!ogv.byId.has(ogv.focused))ogv.focused=""
if(ogv.edgeSelected&&!shown.edges.some((edge)=>edge.id===ogv.edgeSelected))ogv.edgeSelected=""
ogv.hover="";ogv.hoverEdge=""
ogv.labelsDirty=true
ogvRenderNotices()
ogvRenderLegend()
ogvEdgeCard()
if(!shown.nodes.length){ogvCover("empty","Nothing to draw","No entity matches the filters of this view.",null);ogvSyncBar();return}
ogvCover("")
ogvSyncBar()
if(sameNodes&&sameEdges){ogvQueue();return}
ogvStartLayout(keepPlaces&&!!ogv.layout)
}
function ogvStartLayout(incremental){
if(ogv.layoutFrame){cancelAnimationFrame(ogv.layoutFrame);ogv.layoutFrame=0}
const nodes=ogv.shown.nodes,edges=ogv.shown.edges
const previous=ogv.positions
const pinned={}
const fresh=nodes.filter((node)=>!previous[node.id]).length
const hasOld=incremental&&fresh<nodes.length&&fresh<=Math.max(40,nodes.length*0.3)
nodes.forEach((node)=>{if(ogv.pins[node.id])pinned[node.id]=ogv.pins[node.id];else if(hasOld&&previous[node.id])pinned[node.id]=previous[node.id]})
const layout=HostGraphLayout.create(nodes,edges,{pinned,spacing:nodes.length>1500?56:66,gravity:0.08})
if(hasOld){
const near=HostGraphLayout.neighbours(edges)
nodes.forEach((node)=>{
if(pinned[node.id])return
const around=Array.from(near.get(node.id)||[]).map((id)=>pinned[id]).filter(Boolean)
if(!around.length)return
const spread=40+HostGraphLayout.hashText(node.id)%60,angle=HostGraphLayout.hashText(node.id+"@")/4294967296*Math.PI*2
layout.setPosition(node.id,around[0][0]+Math.cos(angle)*spread,around[0][1]+Math.sin(angle)*spread)
})
}
ogv.layout=layout
const order=nodes.slice().sort((first,second)=>(first.type<second.type?-1:first.type>second.type?1:0)||(first.id<second.id?-1:1))
const read=()=>{const positions=layout.positions();ogcShelve(order,positions,pinned,64);return positions}
if(!hasOld)ogv.userMoved=false
const finish=()=>{
ogv.layoutFrame=0
nodes.forEach((node)=>{if(!ogv.pins[node.id])layout.setPosition(node.id,layout.position(node.id)[0],layout.position(node.id)[1],false)})
ogv.positions=read()
nodes.forEach((node)=>layout.setPosition(node.id,ogv.positions[node.id][0],ogv.positions[node.id][1]))
ogv.box=null
ogv.labelsDirty=true
if(!ogv.fitted||(!hasOld&&!ogv.userMoved))ogvFit(false)
ogvQueue()
}
const live=!ogvReducedMotion()&&nodes.length<=OGV_DRAW_LIVE_MAX&&!hasOld
if(!live){
const run=()=>{
const started=performance.now()
while(!layout.finished&&performance.now()-started<24)layout.step(4)
if(ogv.layout!==layout)return
if(layout.finished){finish();return}
ogv.layoutFrame=requestAnimationFrame(run)
}
if(!hasOld)ogv.positions=read()
run()
return
}
let first=true
const tick=()=>{
if(ogv.layout!==layout)return
const started=performance.now()
while(!layout.finished&&performance.now()-started<9)layout.step(2)
ogv.positions=read()
ogv.box=null
if(first){first=false;ogvFit(false)}
else if(!ogv.drag&&!ogv.userMoved)ogvFit(false)
if(layout.finished){finish();return}
ogvDraw()
ogv.layoutFrame=requestAnimationFrame(tick)
}
tick()
}
function ogvBox(){
if(!ogv.box)ogv.box=HostGraphLayout.bounds(ogv.positions,ogv.shown.nodes.map((node)=>node.id))
return ogv.box
}
function ogvFit(announce){
if(!ogv.size.width||!ogv.size.height||!ogv.shown.nodes.length)return
const reserve=ogv.dom.root.classList.contains("is-small")?0:Math.min(110,ogv.dom.legend.offsetHeight+30)
const box=ogvBox(),height=Math.max(80,ogv.size.height-reserve)
const fit=HostGraphLayout.fit(box,ogv.size.width,height,Math.max(18,Math.min(48,height*0.12)))
const scale=Math.min(fit.scale,1.5)
ogv.view={scale,x:ogv.size.width/2-(box.minX+box.width/2)*scale,y:height/2-(box.minY+box.height/2)*scale}
ogv.fitted=true
ogv.labelsDirty=true
if(announce){ogv.userMoved=false;ogvQueue()}
}
function ogvZoom(factor,pointX,pointY){
ogv.view=ogcZoomAt(ogv.view,factor,pointX===undefined?ogv.size.width/2:pointX,pointY===undefined?ogv.size.height/2:pointY)
ogvMoved()
}
function ogvMoved(){
ogv.userMoved=true
ogv.movedAt=performance.now()
ogv.labelsDirty=true
ogvHideTip()
ogvQueue()
}
function ogvResize(){
const dom=ogv.dom
if(!dom)return
const rect=dom.stage.getBoundingClientRect()
const width=Math.floor(rect.width),height=Math.floor(rect.height)
if(width<2||height<2)return
const ratio=Math.max(1,Math.min(2,window.devicePixelRatio||1))
if(width===ogv.size.width&&height===ogv.size.height&&ratio===ogv.size.ratio)return
const had=ogv.size.width>0
if(had){ogv.view.x+=(width-ogv.size.width)/2;ogv.view.y+=(height-ogv.size.height)/2}
ogv.size={width,height,ratio}
dom.canvas.setAttribute("width",String(Math.round(width*ratio)))
dom.canvas.setAttribute("height",String(Math.round(height*ratio)))
dom.root.classList.toggle("is-small",width<560||height<300)
ogv.labelsDirty=true
if(!had||!ogv.fitted)ogvFit(false)
ogvDraw()
}
function ogvQueue(){
if(ogv.frame||!ogv.dom)return
ogv.frame=requestAnimationFrame(()=>{ogv.frame=0;ogvDraw()})
}
function ogvShapePath(node){
const kind=node.cluster?"cluster":ogcKind(node.type).shape,radius=ogcRadius(node)
const key=kind+":"+radius
let path=ogv.shapes.get(key)
if(path)return path
const shape=ogcShape(kind,radius)
path=new Path2D()
if(shape.kind==="circle")path.arc(0,0,shape.radius,0,Math.PI*2)
else if(shape.kind==="round"){
const halfWidth=shape.width/2,halfHeight=shape.height/2,corner=Math.min(shape.corner,halfWidth,halfHeight)
path.moveTo(-halfWidth+corner,-halfHeight)
path.arcTo(halfWidth,-halfHeight,halfWidth,halfHeight,corner)
path.arcTo(halfWidth,halfHeight,-halfWidth,halfHeight,corner)
path.arcTo(-halfWidth,halfHeight,-halfWidth,-halfHeight,corner)
path.arcTo(-halfWidth,-halfHeight,halfWidth,-halfHeight,corner)
path.closePath()
}else{
shape.points.forEach((point,position)=>{if(position)path.lineTo(point[0],point[1]);else path.moveTo(point[0],point[1])})
path.closePath()
if(shape.fold){path.moveTo(shape.fold[0][0],shape.fold[0][1]);path.lineTo(shape.fold[1][0],shape.fold[1][1]);path.lineTo(shape.fold[2][0],shape.fold[2][1])}
}
ogv.shapes.set(key,path)
return path
}
function ogvGlyph(type){
if(ogv.glyphs.has(type))return ogv.glyphs.get(type)
const data=ogcKind(type).glyph
let path=null
if(data)try{path=new Path2D(data)}catch(_){path=null}
ogv.glyphs.set(type,path)
return path
}
function ogvCurrentPath(){
const result=ogv.path&&ogv.path.result
return result&&result.status==="found"&&result.paths.length?result.paths[Math.min(ogv.path.index,result.paths.length-1)]:null
}
function ogvInside(point,left,top,right,bottom,margin){return point[0]>=left-margin&&point[0]<=right+margin&&point[1]>=top-margin&&point[1]<=bottom+margin}
function ogvDraw(){
const dom=ogv.dom
if(!dom||!ogv.size.width||!ogv.graph||dom.canvas.classList.contains("is-hidden"))return
const context2d=dom.canvas.getContext("2d")
if(!context2d)return
const view=ogv.view,scale=view.scale,ratio=ogv.size.ratio,colors=ogv.colors,positions=ogv.positions
const width=ogv.size.width,height=ogv.size.height
context2d.setTransform(ratio,0,0,ratio,0,0)
context2d.clearRect(0,0,width,height)
const corner=ogcToWorld(view,0,0),far=ogcToWorld(view,width,height)
const left=corner[0],top=corner[1],right=far[0],bottom=far[1]
const marks=ogcPathMarks(ogvCurrentPath())
const pathing=marks.nodes.size>0
const nodes=ogv.shown.nodes,edges=ogv.shown.edges
context2d.save()
context2d.translate(view.x,view.y)
context2d.scale(scale,scale)
context2d.lineCap="round"
context2d.lineJoin="round"
const visibleEdges=[]
const groups={structural:[],stored:[],derived:[],cluster:[]}
for(let index=0;index<edges.length;index++){
const edge=edges[index],from=positions[edge.source],to=positions[edge.target]
if(!from||!to)continue
if((from[0]<left&&to[0]<left)||(from[0]>right&&to[0]>right)||(from[1]<top&&to[1]<top)||(from[1]>bottom&&to[1]>bottom))continue
visibleEdges.push(edge)
;(groups[edge.origin]||groups.stored).push(edge)
}
const trace=(edge)=>{
const from=positions[edge.source],to=positions[edge.target],bend=ogv.bends[edge.id]||0
context2d.moveTo(from[0],from[1])
if(bend){const control=ogcControl(from,to,bend);context2d.quadraticCurveTo(control[0],control[1],to[0],to[1])}else context2d.lineTo(to[0],to[1])
}
Object.keys(groups).forEach((origin)=>{
const list=groups[origin]
if(!list.length)return
const style=OGC_ORIGIN_STYLES[origin]
context2d.beginPath()
list.forEach(trace)
context2d.globalAlpha=style.alpha*(pathing?0.3:1)
context2d.strokeStyle=origin==="stored"?colors.stored:origin==="derived"?colors.derived:colors.edge
context2d.lineWidth=style.width/scale
context2d.setLineDash(style.dash.map((part)=>part/scale))
context2d.stroke()
})
context2d.setLineDash([])
context2d.globalAlpha=1
if(scale>=0.55&&visibleEdges.length<=1500){
context2d.fillStyle=colors.edge
context2d.globalAlpha=pathing?0.3:0.75
context2d.beginPath()
visibleEdges.forEach((edge)=>{
if(edge.origin==="cluster"||OSC_SYMMETRIC.indexOf(edge.relation)>=0)return
const from=positions[edge.source],to=positions[edge.target],bend=ogv.bends[edge.id]||0
const back=bend?ogcControl(from,to,bend):from
const deltaX=to[0]-back[0],deltaY=to[1]-back[1],length=Math.sqrt(deltaX*deltaX+deltaY*deltaY)
if(length<1)return
const unitX=deltaX/length,unitY=deltaY/length,reach=ogcReach(ogv.byId.get(edge.target))+2.5,size=5.5
const tipX=to[0]-unitX*reach,tipY=to[1]-unitY*reach
context2d.moveTo(tipX,tipY)
context2d.lineTo(tipX-unitX*size-unitY*size*0.5,tipY-unitY*size+unitX*size*0.5)
context2d.lineTo(tipX-unitX*size+unitY*size*0.5,tipY-unitY*size-unitX*size*0.5)
context2d.closePath()
})
context2d.fill()
context2d.globalAlpha=1
}
if(pathing){
context2d.beginPath()
marks.steps.forEach((step)=>{const from=positions[step[0]],to=positions[step[1]];if(from&&to){context2d.moveTo(from[0],from[1]);context2d.lineTo(to[0],to[1])}})
context2d.strokeStyle=colors.path
context2d.lineWidth=3.5/scale
context2d.stroke()
}
;[ogv.hoverEdge,ogv.edgeSelected].forEach((id)=>{
const edge=id&&edges.find((item)=>item.id===id)
if(!edge||!positions[edge.source]||!positions[edge.target])return
context2d.beginPath()
trace(edge)
context2d.strokeStyle=id===ogv.edgeSelected?colors.select:colors.text
context2d.lineWidth=2.6/scale
context2d.stroke()
})
const hairline=1.5/scale
const focusShown=document.activeElement===dom.canvas
const drawn=[]
let lastType=""
for(let index=0;index<nodes.length;index++){
const node=nodes[index],point=positions[node.id]
if(!point)continue
const reach=ogcReach(node)
if(point[0]+reach<left||point[0]-reach>right||point[1]+reach<top||point[1]-reach>bottom)continue
drawn.push(node)
const key=node.type
if(key!==lastType){context2d.fillStyle=colors[key]||colors.other;lastType=key}
context2d.globalAlpha=pathing&&!marks.nodes.has(node.id)?0.35:1
if(reach*scale<3.2){context2d.fillRect(point[0]-reach,point[1]-reach,reach*2,reach*2);continue}
context2d.translate(point[0],point[1])
const path=ogvShapePath(node)
context2d.fill(path)
context2d.strokeStyle=colors.background
context2d.lineWidth=hairline
context2d.stroke(path)
if(node.cluster){context2d.beginPath();context2d.arc(0,0,reach+4,0,Math.PI*2);context2d.strokeStyle=colors[node.type]||colors.other;context2d.lineWidth=2;context2d.stroke();lastType=""}
if(reach*scale>=9){
const glyph=ogvGlyph(node.cluster?"cluster":node.type)
if(glyph){
const size=ogcRadius(node)*(node.cluster?1.0:1.15)/24
context2d.save()
context2d.scale(size,size)
context2d.translate(-12,-12)
context2d.strokeStyle=HostGraphLayout.contrastColor(colors[key]||colors.other)
context2d.lineWidth=2.2
context2d.stroke(glyph)
context2d.restore()
}
}
if(reach*scale>=6&&!node.cluster){
const rank=oscConfidence(node.confidence).rank
if(rank>0){context2d.beginPath();context2d.arc(0,0,reach+3,-Math.PI/2,-Math.PI/2+Math.PI*2*rank/4);context2d.strokeStyle=colors.text;context2d.globalAlpha*=0.8;context2d.lineWidth=1.8;context2d.stroke();context2d.globalAlpha=pathing&&!marks.nodes.has(node.id)?0.35:1}
const offset=reach*0.78
if(node.review){context2d.beginPath();context2d.arc(offset,-offset,3.6,0,Math.PI*2);context2d.fillStyle=colors.warn;context2d.fill();context2d.strokeStyle=colors.background;context2d.lineWidth=1;context2d.stroke();lastType=""}
if(node.loot){context2d.beginPath();context2d.rect(offset-3,offset-3,6,6);context2d.fillStyle=colors.danger;context2d.fill();context2d.strokeStyle=colors.background;context2d.lineWidth=1;context2d.stroke();lastType=""}
if(ogv.pins[node.id]){context2d.beginPath();context2d.arc(-offset,-offset,2.8,0,Math.PI*2);context2d.fillStyle=colors.text;context2d.fill();context2d.strokeStyle=colors.background;context2d.lineWidth=1;context2d.stroke();lastType=""}
}
const ring=(color,gap,lineWidth,dash)=>{context2d.beginPath();context2d.arc(0,0,reach+gap,0,Math.PI*2);context2d.strokeStyle=color;context2d.lineWidth=lineWidth/scale;context2d.setLineDash(dash?[4/scale,3/scale]:[]);context2d.stroke();context2d.setLineDash([])}
if(node.root)ring(colors.accent,6,1.6,false)
if(marks.nodes.has(node.id)||node.id===ogv.path.start||node.id===ogv.path.end)ring(colors.path,6,2.6,false)
if(node.id===ogv.selected)ring(colors.select,8,2.6,false)
if(node.id===ogv.hover)ring(colors.text,5,1.6,false)
if(focusShown&&node.id===ogv.focused)ring(colors.text,11,1.8,true)
context2d.translate(-point[0],-point[1])
}
context2d.globalAlpha=1
context2d.restore()
ogvDrawEdgeLabels(context2d,visibleEdges,marks)
ogvDrawLabels(context2d,drawn,marks)
ogvDrawMinimap()
}
function ogvDrawEdgeLabels(context2d,edges,marks){
const view=ogv.view,colors=ogv.colors,positions=ogv.positions
const always=ogv.settings.labels==="always"&&ogcEdgeLabelsShown(view.scale,edges.length)
context2d.font="10px "+ogv.font
context2d.textAlign="center"
context2d.textBaseline="middle"
edges.forEach((edge)=>{
const special=edge.id===ogv.hoverEdge||edge.id===ogv.edgeSelected||(marks.pairs.has(ogcPairKey(edge.source,edge.target))&&view.scale>=0.5)
if(!always&&!special)return
const from=ogcToScreen(view,positions[edge.source]),to=ogcToScreen(view,positions[edge.target])
const length=Math.sqrt((to[0]-from[0])*(to[0]-from[0])+(to[1]-from[1])*(to[1]-from[1]))
const text=HostGraphLayout.labelText(edge.origin==="cluster"&&edge.count>1?edge.count+" links":edge.label,24)
const textWidth=context2d.measureText(text).width+10
if(!special&&length<textWidth+34)return
const control=ogcControl(from,to,(ogv.bends[edge.id]||0)*0.5,22*view.scale)
let angle=Math.atan2(to[1]-from[1],to[0]-from[0])
if(angle>Math.PI/2)angle-=Math.PI
if(angle<-Math.PI/2)angle+=Math.PI
context2d.save()
context2d.translate(control[0],control[1])
context2d.rotate(angle)
context2d.fillStyle=colors.background
context2d.globalAlpha=0.9
context2d.fillRect(-textWidth/2,-7,textWidth,14)
context2d.globalAlpha=1
context2d.fillStyle=special?colors.text:colors.dim
context2d.fillText(text,0,0.5)
context2d.restore()
})
}
function ogvForcedLabels(marks){
const forced=new Set([ogv.selected,ogv.hover,ogv.path.start,ogv.path.end])
if(document.activeElement===ogv.dom.canvas)forced.add(ogv.focused)
marks.nodes.forEach((id)=>forced.add(id))
if(ogv.graph&&ogv.graph.root)forced.add(ogv.graph.root)
forced.delete("")
return forced
}
function ogvPlaceLabels(drawn,marks){
const view=ogv.view
const forced=ogvForcedLabels(marks)
const budget=ogv.settings.labels==="always"?ogcLabelBudget(view.scale,drawn.length):0
let wanted=drawn.filter((node)=>forced.has(node.id))
if(budget>0){
const rest=drawn.filter((node)=>!forced.has(node.id)).sort((first,second)=>ogcLabelPriority(first)-ogcLabelPriority(second))
wanted=wanted.concat(rest.slice(0,Math.max(0,budget-wanted.length)))
}
const items=wanted.map((node)=>{const point=ogcToScreen(view,ogv.positions[node.id]);return {id:node.id,x:point[0],y:point[1],radius:ogcReach(node)*view.scale+2,text:ogcLabelText(node),priority:ogcLabelPriority(node)}})
const obstacles=drawn.length<=1200?drawn.map((node)=>{const point=ogcToScreen(view,ogv.positions[node.id]);return {id:node.id,x:point[0],y:point[1],radius:ogcReach(node)*view.scale}}):items
const placed=HostGraphLayout.placeLabels(items,{fontSize:OGV_FONT_SIZE,forced:Array.from(forced),obstacles})
const labels={}
items.forEach((item)=>{const spot=placed[item.id];if(spot&&!spot.hidden)labels[item.id]={x:spot.x,y:spot.y,anchor:spot.anchor,text:item.text}})
ogv.labels=labels
ogv.labelsDirty=false
}
function ogvDrawLabels(context2d,drawn,marks){
const settled=performance.now()-ogv.movedAt>OGV_SETTLE_DELAY&&!ogv.drag
if(ogv.labelsDirty&&(settled||!Object.keys(ogv.labels).length))ogvPlaceLabels(drawn,marks)
else if(ogv.labelsDirty)setTimeout(ogvQueue,OGV_SETTLE_DELAY)
const view=ogv.view,colors=ogv.colors
context2d.font=OGV_FONT_SIZE+"px "+ogv.font
context2d.textBaseline="alphabetic"
context2d.lineJoin="round"
context2d.lineWidth=3
context2d.strokeStyle=colors.background
const pathing=marks.nodes.size>0
drawn.forEach((node)=>{
const label=ogv.labels[node.id]
if(!label)return
const point=ogcToScreen(view,ogv.positions[node.id])
context2d.textAlign=label.anchor==="start"?"left":label.anchor==="end"?"right":"center"
context2d.globalAlpha=pathing&&!marks.nodes.has(node.id)?0.45:1
context2d.strokeText(label.text,point[0]+label.x,point[1]+label.y)
context2d.fillStyle=node.id===ogv.selected||marks.nodes.has(node.id)?colors.text:node.cluster||node.root?colors.text:colors.dim
context2d.fillText(label.text,point[0]+label.x,point[1]+label.y)
})
context2d.globalAlpha=1
;[[ogv.path.start,"Start"],[ogv.path.end,"End"]].forEach((pair)=>{
const node=pair[0]&&ogv.byId.get(pair[0])
if(!node||!ogv.positions[node.id])return
const point=ogcToScreen(view,ogv.positions[node.id])
const lift=ogcReach(node)*view.scale+12
context2d.font="700 10px "+ogv.font
context2d.textAlign="center"
context2d.strokeText(pair[1],point[0],point[1]-lift)
context2d.fillStyle=colors.path
context2d.fillText(pair[1],point[0],point[1]-lift)
})
}
function ogvMinimapFrame(){
const canvas=ogv.dom.minimap,box=ogvBox()
const width=Number(canvas.getAttribute("width")),height=Number(canvas.getAttribute("height"))
const fit=HostGraphLayout.fit(box,width,height,8)
return {width,height,fit}
}
function ogvDrawMinimap(){
const canvas=ogv.dom.minimap
if(ogv.dom.root.classList.contains("is-small")||canvas.classList.contains("is-off"))return
const context2d=canvas.getContext("2d")
if(!context2d)return
const frame=ogvMinimapFrame(),fit=frame.fit,colors=ogv.colors
context2d.setTransform(1,0,0,1,0,0)
context2d.clearRect(0,0,frame.width,frame.height)
let lastType=""
ogv.shown.nodes.forEach((node)=>{
const point=ogv.positions[node.id]
if(!point)return
const key=node.type
if(key!==lastType){context2d.fillStyle=colors[key]||colors.other;lastType=key}
const size=node.cluster||node.root?4:2
context2d.fillRect(point[0]*fit.scale+fit.x-size/2,point[1]*fit.scale+fit.y-size/2,size,size)
})
const corner=ogcToWorld(ogv.view,0,0),far=ogcToWorld(ogv.view,ogv.size.width,ogv.size.height)
context2d.strokeStyle=colors.select
context2d.lineWidth=1.2
context2d.strokeRect(corner[0]*fit.scale+fit.x,corner[1]*fit.scale+fit.y,(far[0]-corner[0])*fit.scale,(far[1]-corner[1])*fit.scale)
}
function ogvMinimapPointer(event){
if(!ogv.shown.nodes.length)return
event.preventDefault()
const rect=ogv.dom.minimap.getBoundingClientRect(),frame=ogvMinimapFrame()
const pointX=(event.clientX-rect.left)*frame.width/Math.max(1,rect.width),pointY=(event.clientY-rect.top)*frame.height/Math.max(1,rect.height)
const worldX=(pointX-frame.fit.x)/frame.fit.scale,worldY=(pointY-frame.fit.y)/frame.fit.scale
ogv.view.x=ogv.size.width/2-worldX*ogv.view.scale
ogv.view.y=ogv.size.height/2-worldY*ogv.view.scale
ogvMoved()
}
function ogvPoint(event){
const rect=ogv.dom.canvas.getBoundingClientRect()
return [(event.clientX-rect.left)*ogv.size.width/Math.max(1,rect.width),(event.clientY-rect.top)*ogv.size.height/Math.max(1,rect.height)]
}
function ogvHit(point){
const world=ogcToWorld(ogv.view,point[0],point[1])
const node=ogcHitNode(ogv.shown.nodes,ogv.positions,world[0],world[1],3/ogv.view.scale)
if(node)return {node,edge:null}
if(ogv.shown.edges.length>6000&&ogv.view.scale<0.4)return {node:null,edge:null}
return {node:null,edge:ogcHitEdge(ogv.shown.edges,ogv.positions,ogv.bends,world[0],world[1],5/ogv.view.scale)}
}
function ogvPointerDown(event){
if(event.button!==0||!ogv.graph)return
const point=ogvPoint(event),hit=ogvHit(point)
ogv.drag={pointer:event.pointerId,startX:point[0],startY:point[1],lastX:point[0],lastY:point[1],node:hit.node?hit.node.id:"",edge:hit.edge?hit.edge.id:"",moved:false}
try{ogv.dom.canvas.setPointerCapture(event.pointerId)}catch(_){}
ogvHideTip()
}
function ogvPointerMove(event){
if(!ogv.graph)return
const point=ogvPoint(event),drag=ogv.drag
if(drag&&drag.pointer===event.pointerId){
const deltaX=point[0]-drag.lastX,deltaY=point[1]-drag.lastY
if(!drag.moved&&Math.abs(point[0]-drag.startX)+Math.abs(point[1]-drag.startY)<5)return
drag.moved=true
drag.lastX=point[0];drag.lastY=point[1]
ogv.dom.canvas.classList.add("is-grabbing")
if(drag.node){
const world=ogcToWorld(ogv.view,point[0],point[1])
ogv.positions[drag.node]=[world[0],world[1]]
if(ogv.layout)ogv.layout.setPosition(drag.node,world[0],world[1],true)
ogv.box=null
ogv.movedAt=performance.now()
ogv.labelsDirty=true
ogvQueue()
}else{ogv.view.x+=deltaX;ogv.view.y+=deltaY;ogvMoved()}
return
}
ogv.hoverPoint=point
if(ogv.hoverFrame)return
ogv.hoverFrame=requestAnimationFrame(ogvHoverNow)
}
function ogvHoverNow(){
ogv.hoverFrame=0
if(!ogv.dom||!ogv.graph||ogv.drag||!ogv.hoverPoint)return
const point=ogv.hoverPoint
const hit=ogvHit(point)
const nodeId=hit.node?hit.node.id:"",edgeId=hit.edge?hit.edge.id:""
if(nodeId===ogv.hover&&edgeId===ogv.hoverEdge){if(nodeId||edgeId)ogvPlaceTip(point);return}
ogv.hover=nodeId;ogv.hoverEdge=edgeId
ogv.labelsDirty=true
ogv.dom.canvas.classList.toggle("is-pointing",!!(nodeId||edgeId))
if(nodeId||edgeId)ogvShowTip(hit,point);else ogvHideTip()
ogvQueue()
}
function ogvPointerUp(event){
const drag=ogv.drag
if(!drag||drag.pointer!==event.pointerId)return
ogv.drag=null
ogv.dom.canvas.classList.remove("is-grabbing")
try{ogv.dom.canvas.releasePointerCapture(event.pointerId)}catch(_){}
if(event.type==="pointercancel")return
if(drag.moved){
if(drag.node&&ogvEntityId(drag.node)){ogv.pins[drag.node]=ogv.positions[drag.node].map((value)=>Math.round(value*10)/10);ogvSavePinsSoon();ogvSyncBar()}
ogv.labelsDirty=true
ogvQueue()
return
}
if(drag.node)ogvActivateNode(drag.node,event)
else if(drag.edge){ogv.edgeSelected=drag.edge;ogvEdgeCard();ogvQueue()}
else if(ogv.edgeSelected){ogv.edgeSelected="";ogvEdgeCard();ogvQueue()}
}
function ogvPointerLeave(){
ogv.hoverPoint=null
if(ogv.drag)return
if(ogv.hover||ogv.hoverEdge){ogv.hover="";ogv.hoverEdge="";ogv.labelsDirty=true;ogvQueue()}
ogv.dom.canvas.classList.remove("is-pointing")
ogvHideTip()
}
function ogvDoubleClick(event){
const hit=ogvHit(ogvPoint(event))
if(!hit.node)return
event.preventDefault()
if(hit.node.cluster)ogvOpenCluster(hit.node.type)
else ogvExpand(hit.node.id)
}
function ogvWheel(event){
if(!ogv.graph)return
event.preventDefault()
const point=ogvPoint(event)
const amount=event.deltaMode===1?event.deltaY*16:event.deltaY
ogvZoom(Math.exp(-Math.max(-240,Math.min(240,amount))*0.0016),point[0],point[1])
}
function ogvShowTip(hit,point){
const tip=ogv.dom.tip
osvClear(tip)
if(hit.node){
const node=hit.node
tip.appendChild(ogvElement("span","osg-tip-kind",node.cluster?"Group":oscType(node.type).label))
tip.appendChild(ogvElement("span","osg-tip-name",node.text))
const facts=node.cluster?["Double click to open"]:[oscConfidence(node.confidence).label+" confidence",node.review?"needs review":"",oscPlural(node.degree||0,"link"),node.loot?oscPlural(node.loot,"credential")+" in Loot":"",ogv.pins[node.id]?"pinned":""].filter(Boolean)
tip.appendChild(ogvElement("span","osg-tip-facts",facts.join(", ")))
}else if(hit.edge)tip.appendChild(ogvElement("span","osg-tip-name",ogcEdgeText(hit.edge,ogv.byId)))
tip.classList.remove("is-hidden")
ogvPlaceTip(point)
}
function ogvPlaceTip(point){
const tip=ogv.dom.tip
const flipX=point[0]>ogv.size.width-260,flipY=point[1]>ogv.size.height-90
tip.classList.toggle("is-left",flipX)
tip.classList.toggle("is-up",flipY)
tip.style.setProperty("--osg-tip-x",String(Math.round(point[0])))
tip.style.setProperty("--osg-tip-y",String(Math.round(point[1])))
}
function ogvHideTip(){if(ogv.dom)ogv.dom.tip.classList.add("is-hidden")}
function ogvEdgeCard(){
const box=ogv.dom.edge
osvClear(box)
const edge=ogv.edgeSelected&&ogv.shown.edges.find((item)=>item.id===ogv.edgeSelected)
box.classList.toggle("is-hidden",!edge)
if(!edge)return
const from=ogv.byId.get(edge.source),to=ogv.byId.get(edge.target)
const line=ogvElement("div","osg-edge-line")
const end=(node)=>{const button=osvButton("osg-edge-end",node?node.text:"Hidden entity",node&&!node.cluster?"osint-"+oscType(node.type).icon:"");if(node)button.addEventListener("click",()=>{ogvSelect(node.id,true);ogvCenterOn(node.id)});else button.disabled=true;return button}
line.append(end(from),ogvElement("span","osg-edge-relation",edge.origin==="cluster"?oscPlural(edge.count,"link"):edge.label),end(to))
box.appendChild(line)
if(edge.origin!=="cluster"){
const facts=[oscOriginLabel(edge.origin),edge.rule?edge.rule.replace(/_/g," "):"",edge.confidence!=="unrated"?oscConfidence(edge.confidence).label+" confidence":""].filter(Boolean)
box.appendChild(ogvElement("div","osg-edge-facts osg-origin-"+edge.origin,facts.join(", ")))
if(edge.note)box.appendChild(ogvElement("div","osg-edge-note",edge.note))
}
const close=osvButton("osg-edge-close","","close",{"aria-label":"Close the link details",title:"Close"})
close.addEventListener("click",()=>{ogv.edgeSelected="";ogvEdgeCard();ogvQueue()})
box.appendChild(close)
}
function ogvSetFocus(id,announce){
if(!id||!ogv.byId.has(id))return
ogv.focused=id
ogv.labelsDirty=true
if(announce){ogv.dom.live.textContent=ogcDescribe(ogv.byId.get(id),{pinned:!!ogv.pins[id],onPath:ogcPathMarks(ogvCurrentPath()).nodes.has(id)});ogvReveal(id)}
ogvSyncBar()
ogvQueue()
}
function ogvReveal(id){
const point=ogv.positions[id]
if(!point)return
const screen=ogcToScreen(ogv.view,point),margin=60
let shiftX=0,shiftY=0
if(screen[0]<margin)shiftX=margin-screen[0];else if(screen[0]>ogv.size.width-margin)shiftX=ogv.size.width-margin-screen[0]
if(screen[1]<margin)shiftY=margin-screen[1];else if(screen[1]>ogv.size.height-margin)shiftY=ogv.size.height-margin-screen[1]
if(shiftX||shiftY){ogv.view.x+=shiftX;ogv.view.y+=shiftY;ogv.userMoved=true;ogv.labelsDirty=true}
}
function ogvCenterOn(id){
const point=ogv.positions[id]
if(!point)return
ogv.view.x=ogv.size.width/2-point[0]*ogv.view.scale
ogv.view.y=ogv.size.height/2-point[1]*ogv.view.scale
ogvMoved()
}
function ogvSelect(id,open){
const node=ogv.byId.get(id)
if(!node)return
ogv.selected=id
ogv.focused=id
ogv.labelsDirty=true
ogvSyncBar()
ogvQueue()
if(node.cluster)return
const context=ogv.context
if(context&&typeof context.select==="function")try{context.select(id)}catch(_){}
if(open&&context&&typeof context.openDetail==="function"){let opened=false;try{opened=context.openDetail(id)}catch(_){opened=false}if(opened===false)ogvSay("No detail card for "+node.text)}
}
function ogvActivateNode(id,event){
const node=ogv.byId.get(id)
if(!node)return
if(node.cluster){ogv.selected=id;ogv.focused=id;ogvSay(ogcDescribe(node));ogvQueue();return}
if(ogv.path.on&&ogv.path.armed){ogvPathSet(ogv.path.armed,id);return}
if(ogv.path.on&&event&&event.shiftKey){ogvPathSet(ogv.path.start?"end":"start",id);return}
ogvSelect(id,true)
}
function ogvKeydown(event){
if(!ogv.graph||event.ctrlKey||event.metaKey||event.altKey)return
const key=event.key
const take=()=>{event.preventDefault();event.stopPropagation()}
const directions={ArrowLeft:"left",ArrowRight:"right",ArrowUp:"up",ArrowDown:"down"}
if(directions[key]){
take()
if(event.shiftKey){const step=70;ogv.view.x+=key==="ArrowLeft"?step:key==="ArrowRight"?-step:0;ogv.view.y+=key==="ArrowUp"?step:key==="ArrowDown"?-step:0;ogvMoved();return}
if(!ogv.focused){if(ogv.shown.nodes.length)ogvSetFocus(ogv.byId.has(ogv.graph.root)?ogv.graph.root:ogv.shown.nodes[0].id,true);return}
const next=HostGraphLayout.pick(ogv.focused,directions[key],ogv.positions,ogv.shown.nodes.map((node)=>node.id))
if(next)ogvSetFocus(next,true)
return
}
const focused=ogv.focused&&ogv.byId.get(ogv.focused)
if(key==="Enter"){if(!focused)return;take();if(focused.cluster)ogvOpenCluster(focused.type);else ogvActivateNode(focused.id,null);return}
if(key===" "){if(!focused)return;take();if(ogv.path.on&&ogv.path.armed&&!focused.cluster)ogvPathSet(ogv.path.armed,focused.id);else ogvSelect(focused.id,false);return}
if(key==="+"||key==="="){take();ogvZoom(1.3);return}
if(key==="-"||key==="_"){take();ogvZoom(1/1.3);return}
if(key==="0"||key==="f"||key==="F"){take();ogvFit(true);return}
if(key==="Home"){take();if(ogv.byId.has(ogv.graph.root)){ogvSetFocus(ogv.graph.root,true);ogvCenterOn(ogv.graph.root)}return}
if(key==="p"||key==="P"){take();ogvTogglePin(ogv.focused);return}
if(key==="x"||key==="X"){take();if(focused&&focused.cluster)ogvOpenCluster(focused.type);else ogvExpand(ogv.focused);return}
if(key==="d"||key==="D"){take();ogvTool("derived");return}
if(key==="l"||key==="L"){take();ogvTool("labels");return}
if((key==="s"||key==="S"||key==="e"||key==="E")&&focused&&!focused.cluster){take();if(!ogv.path.on)ogvPathToggle(true);ogvPathSet(key==="s"||key==="S"?"start":"end",focused.id)}
}
function ogvOpenCluster(type){
if(!type)return
ogv.openTypes.add(type)
ogvRebuild(true)
ogvSay(oscType(type).plural+" opened")
}
function ogvExpand(id){
const ref=ogvEntityId(id)
const context=ogv.context
if(!ref||!context||ogv.loading)return Promise.resolve(false)
const token=ogv.token
ogvSay("Loading neighbours...")
if(ogv.expandOffsets.graph!==ogv.graph)ogv.expandOffsets={graph:ogv.graph,next:{}}
return context.call("graph",[context.targetId,ogcOptions({expand:ref,expandOffset:ogv.expandOffsets.next[ref]||0,hideDerived:false})]).then((raw)=>{
if(token!==ogv.token||!ogv.graph)return false
const extra=ogcNormalize(raw,ogvByRef(),ogv.context.reveal)
const added=ogcMerge(ogv.graph,extra)
const paging=extra.expand||{offset:0,count:0,total:0,next:0}
if(ogv.expandOffsets.graph===ogv.graph)ogv.expandOffsets.next[ref]=paging.next
const more=paging.next?", "+paging.next+" of "+paging.total+" loaded, Expand again for more":""
ogv.graph.nodes.forEach((node)=>{node.root=node.id===ogv.graph.root})
if(added&&ogv.shown.clustered)extra.nodes.forEach((node)=>ogv.openTypes.add(node.type))
ogvRebuild(true)
ogvSay(added?oscPlural(added,"neighbour")+" added"+more:paging.next?"Those neighbours are already shown"+more:"No more neighbours to add")
return true
}).catch((error)=>{ogvSay(oscErrorText(error,"The neighbours could not be loaded"));return false})
}
function ogvFocusOn(id){
const ref=ogvEntityId(id)
if(!ref)return
if(ogv.settings.focus===ref){ogv.settings.focus="";ogv.fitted=false;ogvLoad();return}
ogv.settings.focus=ref
ogv.fitted=false
ogvLoad()
}
function ogvTogglePin(id){
const ref=ogvEntityId(id)
if(!ref||!ogv.positions[ref])return
if(ogv.pins[ref]){delete ogv.pins[ref];if(ogv.layout)ogv.layout.setPosition(ref,ogv.positions[ref][0],ogv.positions[ref][1],false);ogvSay("Released")}
else{ogv.pins[ref]=ogv.positions[ref].map((value)=>Math.round(value*10)/10);if(ogv.layout)ogv.layout.setPosition(ref,ogv.positions[ref][0],ogv.positions[ref][1],true);ogvSay(ogv.graph.storable?"Pinned":"Pinned for this session")}
ogvSavePinsSoon()
ogvQueue()
}
function ogvReleaseAll(){
Object.keys(ogv.pins).forEach((id)=>{if(ogv.layout&&ogv.positions[id])ogv.layout.setPosition(id,ogv.positions[id][0],ogv.positions[id][1],false)})
ogv.pins={}
ogvSavePinsSoon()
ogvSay("Every pin released")
ogvQueue()
}
function ogvSavePinsSoon(){
if(ogv.saveTimer)clearTimeout(ogv.saveTimer)
ogv.saveTimer=setTimeout(ogvFlushPins,OGV_SAVE_DELAY)
}
function ogvFlushPins(){
if(ogv.saveTimer){clearTimeout(ogv.saveTimer);ogv.saveTimer=0}
const context=ogv.context,graph=ogv.graph
if(!context||!graph||!graph.storable)return Promise.resolve(false)
const pins=ogcCleanPins(ogv.pins)
if(ogcPinsEqual(pins,ogv.savedPins))return Promise.resolve(false)
const targetId=context.targetId
ogv.savedPins=pins
return context.call("layout_save",[targetId,pins]).then((answer)=>{if(answer&&answer.saved===false&&ogv.graph===graph){graph.storable=false;ogvRenderNotices()}return true}).catch(()=>{if(ogv.graph===graph){ogv.savedPins={};ogvSay("The layout could not be saved")}return false})
}
function ogvRenderNotices(){
const box=ogv.dom.notices
osvClear(box)
const notes=ogcNotice(ogv.graph,ogv.shown)
if(ogv.settings.focus){const node=ogv.graph.nodes.find((item)=>item.id===ogv.settings.focus);notes.unshift({id:"focus",text:"Focused on "+(node?node.text:"one entity")+", "+oscPlural(ogv.settings.depth,"link")+" away."})}
box.classList.toggle("is-hidden",!notes.length)
notes.forEach((note)=>{
const row=ogvElement("div","osg-notice osg-notice-"+note.id)
row.appendChild(osvIcon("info"))
row.appendChild(ogvElement("span","osg-notice-text",note.text))
if(note.id==="truncated"&&ogv.settings.maxNodes<OGC_NODES_MAX&&!ogv.settings.focus){const more=osvButton("pf-button","Load up to "+OGC_NODES_MAX,"");more.addEventListener("click",()=>{ogv.settings.maxNodes=OGC_NODES_MAX;ogv.fitted=false;ogvLoad()});row.appendChild(more)}
if(note.id==="cluster"&&ogv.openTypes.size){const again=osvButton("pf-button","Group again","");again.addEventListener("click",()=>{ogv.openTypes=new Set();ogvRebuild(true)});row.appendChild(again)}
if(note.id==="focus"){const all=osvButton("pf-button","Show all","");all.addEventListener("click",()=>ogvTool("all"));row.appendChild(all)}
box.appendChild(row)
})
}
function ogvRenderLegend(){
const box=ogv.dom.legend
osvClear(box)
const list=ogvElement("ul","osg-legend-list")
ogcLegend(ogv.shown.nodes).forEach((entry)=>{
const item=ogvElement("li","osg-legend-item")
const mark=osvIcon("osint-"+oscType(entry.type).icon,"osg-ink-"+entry.type)
item.append(mark,ogvElement("span","osg-legend-label",entry.label),ogvElement("span","osg-legend-count",String(entry.count)))
list.appendChild(item)
})
box.appendChild(list)
const lines=ogvElement("ul","osg-legend-list osg-legend-lines")
;[["structural","From the profile"],["stored","Saved link"],["derived","Derived"]].forEach((pair)=>{if(pair[0]==="derived"&&ogv.settings.hideDerived)return;const item=ogvElement("li","osg-legend-item");item.append(ogvElement("i","osg-line osg-line-"+pair[0]),ogvElement("span","osg-legend-label",pair[1]));lines.appendChild(item)})
;[["review","Needs review"],["loot","Credential in Loot"],["pinned","Pinned"]].forEach((pair)=>{const item=ogvElement("li","osg-legend-item");item.append(ogvElement("i","osg-dot osg-dot-"+pair[0]),ogvElement("span","osg-legend-label",pair[1]));lines.appendChild(item)})
box.appendChild(lines)
}
function ogvPathToggle(force){
ogv.path.on=force===true?true:!ogv.path.on
if(ogv.path.on){
const chosen=ogvEntityId(ogv.selected||ogv.focused)
if(!ogv.path.start&&chosen)ogv.path.start=chosen
ogv.path.armed=ogv.path.start?(ogv.path.end?"":"end"):"start"
}else{ogv.path.armed="";ogv.path.result=null;ogv.path.start="";ogv.path.end="";ogv.path.index=0;if(ogv.graph)ogvRebuild(true)}
ogvPathRender()
ogvSyncBar()
ogvQueue()
}
function ogvNodeText(id){
if(!id)return ""
const node=ogv.byId.get(id)||(ogv.graph&&ogv.graph.nodes.find((item)=>item.id===id))
return node?node.text:"Hidden entity"
}
function ogvPathSet(slot,id){
const ref=ogvEntityId(id)
if(!ref)return
ogv.path[slot]=ref
ogv.path.result=null
ogv.path.index=0
ogv.path.armed=slot==="start"&&!ogv.path.end?"end":slot==="end"&&!ogv.path.start?"start":""
ogvPathRender()
ogv.labelsDirty=true
ogvQueue()
ogvSay((slot==="start"?"Start: ":"End: ")+ogvNodeText(ref))
if(ogv.path.start&&ogv.path.end)ogvPathFind()
}
function ogvPathRender(){
const dom=ogv.dom
if(!dom)return
const path=ogv.path,bar=dom.pathbar
osvClear(bar)
bar.classList.toggle("is-hidden",!path.on)
if(!path.on)return
const slot=(name,label)=>{
const button=osvButton("pf-chip osg-slot"+(path.armed===name?" is-on":""),path[name]?label+": "+ogvNodeText(path[name]):path.armed===name?label+": click an entity":label+": pick","",{"aria-pressed":String(path.armed===name),title:"Click, then click an entity in the graph. With the graph focused, "+(name==="start"?"S":"E")+" sets it from the keyboard."})
button.addEventListener("click",()=>{path.armed=path.armed===name?"":name;ogvPathRender()})
return button
}
const row=ogvElement("div","osg-path-row")
row.append(slot("start","Start"),slot("end","End"))
const swap=osvButton("pf-button osg-path-swap","Swap","",{disabled:!path.start&&!path.end,title:"Swap start and end"})
swap.addEventListener("click",()=>{const start=path.start;path.start=path.end;path.end=start;path.result=null;ogvPathRender();if(path.start&&path.end)ogvPathFind();else ogvQueue()})
const hops=ogvElement("select","pf-select osg-hops","",{"aria-label":"Hop limit",title:"The longest connection to look for"})
for(let count=1;count<=OGC_HOPS_MAX;count++)hops.appendChild(ogvElement("option","",count===1?"1 hop":count+" hops",{value:String(count)}))
hops.value=String(path.hops)
hops.addEventListener("change",()=>{path.hops=Number(hops.value)||4;path.result=null;if(path.start&&path.end)ogvPathFind();else ogvPathRender()})
const allRelations=path.relations.size===OSC_RELATIONS.length
const relations=osvButton("pf-chip osg-relations"+(path.relationsOpen?" is-on":""),allRelations?"All relations":oscPlural(path.relations.size,"relation"),"osint-filter",{"aria-expanded":String(path.relationsOpen),title:"Choose which relations a connection may use"})
relations.addEventListener("click",()=>{path.relationsOpen=!path.relationsOpen;ogvPathRender();const again=dom.pathbar.querySelector(".osg-relations");if(again)again.focus()})
const find=osvButton("pf-button pf-button-primary osg-find",path.busy?"Searching...":"Find","osg-path",{disabled:!path.start||!path.end||path.busy||!path.relations.size})
find.addEventListener("click",()=>ogvPathFind())
const clear=osvButton("pf-button osg-path-clear","Clear","",{disabled:!path.start&&!path.end&&!path.result})
clear.addEventListener("click",()=>{path.start="";path.end="";path.result=null;path.index=0;path.armed="start";ogvRebuild(true);ogvPathRender();ogvQueue()})
row.append(swap,hops,relations,find,clear)
bar.appendChild(row)
if(path.relationsOpen){
const picker=ogvElement("div","osg-relation-list","",{role:"group","aria-label":"Relations"})
const every=osvButton("pf-chip"+(allRelations?" is-on":""),"All","",{"aria-pressed":String(allRelations)})
every.addEventListener("click",()=>{path.relations=new Set(allRelations?[]:OSC_RELATIONS);path.result=null;ogvPathRender()})
picker.appendChild(every)
OSC_RELATIONS.forEach((relation)=>{
const on=path.relations.has(relation)
const chip=osvButton("pf-chip"+(on?" is-on":""),oscRelationLabel(relation),"",{"aria-pressed":String(on),"data-relation":relation})
chip.addEventListener("click",()=>{if(on)path.relations.delete(relation);else path.relations.add(relation);path.result=null;ogvPathRender();const again=dom.pathbar.querySelector('[data-relation="'+relation+'"]');if(again)again.focus()})
picker.appendChild(chip)
})
bar.appendChild(picker)
}
const result=path.result
const message=ogvElement("div","osg-path-result"+(result?" is-"+result.tone:""),"",{role:"status"})
if(path.error)message.appendChild(ogvElement("span","osg-path-message",path.error))
else if(result){
message.appendChild(ogvElement("span","osg-path-message",result.message))
if(result.status==="found"){
const current=ogvCurrentPath()
if(result.paths.length>1){
const previous=osvButton("pf-button osg-path-step","Previous","")
previous.addEventListener("click",()=>ogvPathStep(-1))
const next=osvButton("pf-button osg-path-step","Next","")
next.addEventListener("click",()=>ogvPathStep(1))
message.append(previous,ogvElement("span","osg-path-count",(path.index+1)+" of "+result.paths.length),next)
}
const trail=ogvElement("ol","osg-path-trail")
current.refs.forEach((ref)=>{const item=ogvElement("li","osg-path-stop");const stop=osvButton("osg-path-node",ogvNodeText(ref),"");stop.addEventListener("click",()=>{if(ogv.byId.has(ref)){ogvSelect(ref,true);ogvCenterOn(ref)}});item.appendChild(stop);trail.appendChild(item)})
message.appendChild(trail)
}
}else message.appendChild(ogvElement("span","osg-path-message",!path.start||!path.end?"Pick a start and an end entity. Click a slot, then click an entity in the graph.":"Ready to search."))
bar.appendChild(message)
}
function ogvPathStep(step){
const result=ogv.path.result
if(!result||!result.paths.length)return
ogv.path.index=(ogv.path.index+step+result.paths.length)%result.paths.length
ogvRebuild(true)
ogvPathRender()
ogv.labelsDirty=true
ogvQueue()
ogvSay("Connection "+(ogv.path.index+1)+" of "+result.paths.length+": "+ogcPathText(ogvCurrentPath(),ogv.byId))
}
function ogvPathAdopt(){
const result=ogv.path.result
if(!result||!ogv.graph)return
const extra=ogcNormalize({nodes:result.nodes,edges:[],root:ogv.graph.root},ogvByRef(),ogv.context.reveal)
ogcMerge(ogv.graph,extra)
}
function ogvPathFind(){
const path=ogv.path,context=ogv.context
if(!context||!path.start||!path.end)return Promise.resolve(false)
const token=++path.token
path.busy=true
path.error=""
ogvPathRender()
return context.call("paths",[context.targetId,path.start,path.end,path.hops,ogcRelations(Array.from(path.relations)),ogv.settings.hideDerived!==true]).then((raw)=>{
if(token!==path.token||ogv.path!==path||!ogv.dom)return false
path.busy=false
path.result=ogcPath(raw)
path.index=0
if(path.result.status==="found")ogvPathAdopt()
ogvRebuild(true)
ogvPathRender()
ogv.labelsDirty=true
ogvQueue()
ogvSay(path.result.message+(path.result.status==="found"?" "+ogcPathText(ogvCurrentPath(),ogv.byId):""))
return true
}).catch((error)=>{
if(token!==path.token||ogv.path!==path||!ogv.dom)return false
path.busy=false
path.result=null
path.error=oscErrorText(error,"The search failed")
ogvPathRender()
ogvQueue()
return false
})
}
const LoyaOsintGraph={mount:ogvMount,refresh:ogvRefresh,unmount:ogvUnmount,state:ogv,fit:()=>ogvFit(true),expand:ogvExpand,focusOn:ogvFocusOn,findPath:ogvPathFind,setPath:ogvPathSet,togglePath:ogvPathToggle,tool:ogvTool,flush:ogvFlushPins,screenOf:(id)=>ogv.positions[id]?ogcToScreen(ogv.view,ogv.positions[id]):null}
if(typeof window!=="undefined"){
window.LoyaOsintGraph=LoyaOsintGraph
if(typeof LoyaOsintView!=="undefined")LoyaOsintView.registerPane("graph",{mount:ogvMount,refresh:ogvRefresh,unmount:ogvUnmount})
}
