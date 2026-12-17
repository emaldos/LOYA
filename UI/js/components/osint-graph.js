const OGV_INKS=["background","panel","text","dim","edge","stored","derived","hostlink","path","select","warn","danger","accent","glow","layer-identity","layer-infrastructure","layer-organisation","layer-location","layer-evidence","layer-network","layer-other"]
const OGV_FONT_SIZE=11
const OGV_SAVE_DELAY=700
const OGV_SETTLE_DELAY=140
const OGV_MOVE_TIME=340
const OGV_VIEW_TIME=260
const OGV_ICON_BASE="../../Assets/icons/osint/"
const OGV_ICON_SIZE=64
const OGV_LABEL_SHORT=18
const OGV_LABEL_LONG=44
const OGV_LIT_LABELS=18
const OGV_LIFT_MAX=40
const ogv={host:null,context:null,dom:null,graph:null,mergedRef:null,targetId:"",shown:{nodes:[],edges:[],clustered:false,types:[]},byId:new Map(),groups:[],positions:{},target:{},move:null,viewMove:null,bends:{},view:{x:0,y:0,scale:1},size:{width:0,height:0,ratio:1},colors:{},images:new Map(),tints:new Map(),glyphs:new Map(),font:"sans-serif",settings:{hideDerived:false,hideServices:false,labels:"always",legend:null},fold:new Map(),pins:{},savedPins:{},pinsFor:"",selected:"",focused:"",hover:"",hoverEdge:"",hoverGroup:"",edgeSelected:"",path:null,drag:null,frame:0,saveTimer:0,movedAt:0,labels:{},labelsDirty:true,observer:null,themeWatcher:null,fitted:false,userMoved:false,layoutAspect:0,status:"",box:null,findIndex:-1,hoverPoint:null,hoverFrame:0}
function ogvEmptyPath(){return {on:false,start:"",end:"",armed:"",hops:4,excluded:new Set(),relationsOpen:false,result:null,index:0,error:""}}
function ogvElement(tag,className,text,attributes){return osvEl(tag,className,text,attributes)}
function ogvToolButton(id,label,icon,title){return osvButton("osg-tool",label,icon,{"data-tool":id,title:title||label,"aria-label":title||label})}
function ogvReducedMotion(){return document.documentElement.getAttribute("data-motion")==="reduce"}
function ogvNow(){return typeof performance!=="undefined"?performance.now():Date.now()}
function ogvMount(host,context){
ogvUnmount()
ogv.host=host
ogv.context=context
ogv.path=ogvEmptyPath()
ogv.fold=new Map()
ogv.pins={};ogv.savedPins={};ogv.pinsFor=""
ogv.selected="";ogv.focused="";ogv.hover="";ogv.hoverEdge="";ogv.hoverGroup="";ogv.edgeSelected=""
ogv.graph=null;ogv.mergedRef=null;ogv.targetId="";ogv.fitted=false;ogv.userMoved=false;ogv.status="";ogv.positions={};ogv.target={};ogv.move=null;ogv.viewMove=null;ogv.groups=[];ogv.findIndex=-1
const root=ogvElement("div","osg")
const dom={root,notices:ogvElement("div","osg-notices is-hidden"),pathbar:ogvElement("div","osg-pathbar is-hidden","",{role:"group","aria-label":"Find a path"}),stage:ogvElement("div","osg-stage"),canvas:ogvElement("canvas","osg-canvas","",{tabindex:"0",role:"application","aria-label":"Graph of this target. Arrow keys move between items, Enter opens the details, Shift and arrow keys move the view.","aria-describedby":"osgLive"}),bar:ogvElement("div","osg-bar","",{role:"toolbar","aria-label":"Graph tools"}),status:ogvElement("div","osg-status","",{role:"status"}),zoom:ogvElement("div","osg-zoom","",{role:"group","aria-label":"Zoom"}),legendButton:osvButton("osg-tool osg-legend-toggle","Legend","info",{"aria-expanded":"false",title:"Show or hide the legend"}),legend:ogvElement("div","osg-legend is-hidden","",{"aria-label":"Legend"}),minimap:ogvElement("canvas","osg-minimap","",{width:"168",height:"112","aria-hidden":"true"}),tip:ogvElement("div","osg-tip is-hidden","",{role:"tooltip"}),edge:ogvElement("div","osg-edge is-hidden","",{role:"status"}),cover:ogvElement("div","osg-cover is-hidden"),live:ogvElement("div","osv-sr","",{id:"osgLive","aria-live":"polite"}),probes:ogvElement("div","osg-probes","",{"aria-hidden":"true"})}
OGV_INKS.concat(Object.keys(OGC_KINDS).filter((name)=>name!=="cluster")).forEach((name)=>dom.probes.appendChild(ogvElement("i","osg-ink-"+name,"",{"data-ink":name})))
dom.zoomText=ogvElement("span","osg-zoom-text","100%",{"aria-hidden":"true"})
dom.zoom.append(ogvToolButton("zoom-out","","osg-zoom-out","Zoom out (-)"),dom.zoomText,ogvToolButton("zoom-in","","osg-zoom-in","Zoom in (+)"),ogvToolButton("fit","Fit","maximize","Fit the graph (0)"))
dom.stage.append(dom.canvas,dom.bar,dom.status,dom.zoom,dom.legendButton,dom.legend,dom.minimap,dom.edge,dom.tip,dom.cover,dom.probes)
root.append(dom.notices,dom.pathbar,dom.stage,dom.live)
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
dom.zoom.addEventListener("click",(event)=>{const button=event.target.closest("[data-tool]");if(button&&!button.disabled)ogvTool(button.dataset.tool)})
dom.legendButton.addEventListener("click",()=>{ogv.settings.legend=dom.legend.classList.contains("is-hidden");ogvRenderLegend()})
dom.minimap.addEventListener("pointerdown",ogvMinimapPointer)
dom.minimap.addEventListener("pointermove",(event)=>{if(event.buttons&1)ogvMinimapPointer(event)})
if(typeof ResizeObserver!=="undefined"){ogv.observer=new ResizeObserver(ogvResize);ogv.observer.observe(dom.stage)}
if(typeof MutationObserver!=="undefined"){ogv.themeWatcher=new MutationObserver(()=>{ogvReadColors();ogvQueue()});ogv.themeWatcher.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme","class","style","data-zoom"]})}
ogvReadColors()
if(typeof ogsMount==="function")ogsMount()
if(typeof oglMount==="function")oglMount()
if(typeof ogoMount==="function")ogoMount()
}
function ogvUnmount(){
if(!ogv.dom)return
if(typeof ogoUnmount==="function")ogoUnmount()
if(typeof oglUnmount==="function")oglUnmount()
if(typeof ogsUnmount==="function")ogsUnmount()
ogvFlushPins()
if(ogv.frame)cancelAnimationFrame(ogv.frame)
if(ogv.hoverFrame)cancelAnimationFrame(ogv.hoverFrame)
if(ogv.observer)ogv.observer.disconnect()
if(ogv.themeWatcher)ogv.themeWatcher.disconnect()
if(ogv.dom.root.parentNode)ogv.dom.root.parentNode.removeChild(ogv.dom.root)
ogv.frame=0;ogv.hoverFrame=0;ogv.observer=null;ogv.themeWatcher=null;ogv.dom=null;ogv.host=null;ogv.context=null;ogv.graph=null;ogv.mergedRef=null;ogv.positions={};ogv.target={};ogv.move=null;ogv.viewMove=null;ogv.drag=null;ogv.groups=[]
ogv.size={width:0,height:0,ratio:1}
ogv.shown={nodes:[],edges:[],clustered:false,types:[]}
ogv.byId=new Map()
}
function ogvBuildBar(){
const bar=ogv.dom.bar
bar.append(ogvToolButton("path","Find path","osg-path","Find how two items connect"),ogvToolButton("labels","Labels","osg-labels","Labels always or only on hover (L)"),ogvToolButton("derived","Derived","osg-derived","Show or hide derived links (D)"),ogvToolButton("services","Services","osint-service","Show or hide the services of hosts"),ogvToolButton("groups","Open all","osg-expand","Open or fold every large group"),ogvToolButton("pin","Pin","pin","Pin or release the selected item (P). Dragging an item pins it."),ogvToolButton("unpin","Release all","","Release every pinned item"))
bar.addEventListener("click",(event)=>{const button=event.target.closest("[data-tool]");if(button&&!button.disabled)ogvTool(button.dataset.tool)})
}
function ogvTool(id){
if(typeof oglToolFirst==="function"&&oglToolFirst(id))return
if(id==="fit")ogvFit(true)
else if(id==="zoom-in")ogvZoom(1.35,undefined,undefined,true)
else if(id==="zoom-out")ogvZoom(1/1.35,undefined,undefined,true)
else if(id==="pin")ogvTogglePin(ogv.selected||ogv.focused)
else if(id==="unpin")ogvReleaseAll()
else if(id==="derived"){ogv.settings.hideDerived=!ogv.settings.hideDerived;ogvRebuild();ogvSay(ogv.settings.hideDerived?"Derived links hidden":"Derived links shown");if(ogv.path.start&&ogv.path.end&&ogv.path.result)ogvPathFind()}
else if(id==="services"){ogv.settings.hideServices=!ogv.settings.hideServices;ogvRebuild();ogvSay(ogv.settings.hideServices?"Services hidden":"Services shown")}
else if(id==="labels"){ogv.settings.labels=ogv.settings.labels==="always"?"hover":"always";ogv.labelsDirty=true;ogvSyncBar();ogvQueue();ogvSay(ogv.settings.labels==="always"?"Labels always shown":"Labels on hover only")}
else if(id==="groups")ogvToggleGroups()
else if(id==="path")ogvPathToggle()
else{if(typeof ogsTool==="function")ogsTool(id);if(typeof oglTool==="function")oglTool(id);if(typeof ogoTool==="function")ogoTool(id)}
}
function ogvEntityId(id){return id&&ogv.byId.has(id)&&!ogv.byId.get(id).cluster?id:""}
function ogvSyncBar(){
const dom=ogv.dom
if(!dom)return
const chosen=ogvEntityId(ogv.selected||ogv.focused)
const set=(tool,settings)=>{
const button=dom.root.querySelector('[data-tool="'+tool+'"]')
if(!button)return
if(settings.disabled!==undefined)button.disabled=settings.disabled
if(settings.on!==undefined){button.classList.toggle("is-on",settings.on);button.setAttribute("aria-pressed",String(settings.on))}
if(settings.hidden!==undefined)button.classList.toggle("is-hidden",settings.hidden)
if(settings.label!==undefined){const span=button.querySelector("span");if(span)span.textContent=settings.label}
}
const ready=!!ogv.graph
const large=ready?ogvLargeTypes():[]
const folded=ogv.shown.types.length>0
set("fit",{disabled:!ready});set("zoom-in",{disabled:!ready});set("zoom-out",{disabled:!ready})
set("pin",{hidden:!chosen,on:!!chosen&&!!ogv.pins[chosen],label:chosen&&ogv.pins[chosen]?"Release":"Pin"})
set("unpin",{hidden:!Object.keys(ogv.pins).length})
set("derived",{on:!ogv.settings.hideDerived,disabled:!ready,hidden:!ready||!ogv.graph.edges.some((edge)=>edge.origin==="derived")})
set("services",{on:!ogv.settings.hideServices,hidden:!ready||!ogv.graph.nodes.some((node)=>node.type==="service")})
set("groups",{hidden:!large.length,label:folded?"Open all":"Fold large"})
set("labels",{on:ogv.settings.labels==="always",disabled:!ready})
set("path",{on:ogv.path.on,disabled:!ready})
if(typeof ogsSyncBar==="function")ogsSyncBar(set)
if(dom.zoomText)dom.zoomText.textContent=Math.round(ogv.view.scale*100)+"%"
const matches=ogv.context&&ogv.context.matches
const found=matches?ogv.shown.nodes.filter((node)=>!node.cluster&&matches.has(node.id)).length:0
dom.status.textContent=ogv.status||(ready?(matches?(found?oscPlural(found,"match","matches")+", Enter for the next":"No match in the graph"):oscPlural(ogv.shown.nodes.reduce((sum,node)=>sum+(node.cluster?node.count:1),0),"node")+", "+oscPlural(ogv.shown.edges.reduce((sum,edge)=>sum+(edge.count||1),0),"link")):"")
if(typeof oglSyncBar==="function")oglSyncBar(set)
if(typeof ogoSyncBar==="function")ogoSyncBar(set)
}
function ogvSay(text){
ogv.status=text||""
if(ogv.dom){ogv.dom.live.textContent=text||"";ogvSyncBar()}
if(text){clearTimeout(ogv.statusTimer);ogv.statusTimer=setTimeout(()=>{ogv.status="";ogvSyncBar()},3200)}
}
function ogvReadColors(){
if(!ogv.dom)return
const colors={}
Array.from(ogv.dom.probes.children).forEach((probe)=>{colors[probe.dataset.ink]=getComputedStyle(probe).color||"#888888"})
ogv.colors=colors
ogv.tints=new Map()
ogv.font=getComputedStyle(ogv.dom.root).fontFamily||"sans-serif"
ogv.mono=getComputedStyle(ogv.dom.root).getPropertyValue("--font-mono").trim()||"monospace"
ogv.labelsDirty=true
}
function ogvRefresh(host,context){
if(!ogv.dom||ogv.host!==host)ogvMount(host,context)
const before=ogv.context
ogv.context=context
const target=String(context.targetId)
if(target!==ogv.targetId){ogv.targetId=target;ogv.fold=new Map();ogv.path=ogvEmptyPath();ogv.selected="";ogv.focused="";ogv.edgeSelected="";ogv.fitted=false;ogv.userMoved=false;ogv.pins={};ogv.savedPins={};ogv.pinsFor="";ogv.positions={};ogv.mergedRef=null;ogv.graph=null;ogvPathRender();if(typeof ogsTargetChanged==="function")ogsTargetChanged();if(typeof oglTargetChanged==="function")oglTargetChanged();if(typeof ogoTargetChanged==="function")ogoTargetChanged()}
if(context.merged!==ogv.mergedRef){
ogv.mergedRef=context.merged
ogv.graph=context.merged?(typeof ogbGraph==="function"&&ogbGraph(context))||ogcNormalize(context.merged,context.byRef,context.reveal):null
if(typeof ogbGraphReady==="function")ogbGraphReady(context)
if(ogv.graph&&ogv.pinsFor!==target){ogv.pins=Object.assign({},ogv.graph.pins);ogv.savedPins=Object.assign({},ogv.graph.pins);ogv.pinsFor=target}
}else if(ogv.graph&&(!before||before.reveal!==context.reveal||before.byRef!==context.byRef)){ogcRelabel(ogv.graph,context.byRef,context.reveal);ogvPathRender();ogvEdgeCard()}
if(typeof ogbContext==="function")ogbContext(context)
if(!before||before.matches!==context.matches)ogv.findIndex=-1
ogvResize()
ogvRebuild()
}
function ogvCover(kind,title,text,action){
const cover=ogv.dom.cover
osvClear(cover)
cover.classList.toggle("is-hidden",!kind)
ogv.dom.stage.classList.toggle("is-covered",!!kind)
if(!kind)return
if(kind==="loading"){cover.appendChild(ogvElement("p","osv-loading-text","Loading the graph..."));return}
cover.appendChild(osvEmpty(kind==="error"?"warning":"osint-filter",title,text,action?[action]:[]))
}
function ogvKeep(){
const keep=new Set()
if(ogv.path.start)keep.add(ogv.path.start)
if(ogv.path.end)keep.add(ogv.path.end)
const current=ogvCurrentPath()
if(current)current.refs.forEach((ref)=>keep.add(ref))
return keep
}
function ogvLargeTypes(){
const counts={}
ogv.graph.nodes.forEach((node)=>{if(!node.root)counts[node.type]=(counts[node.type]||0)+1})
return Object.keys(counts).filter((type)=>counts[type]>OGC_FOLD_MEMBERS)
}
function ogvToggleGroups(){
const open=ogv.shown.types.length>0
ogvLargeTypes().forEach((type)=>ogv.fold.set(type,!open))
ogvRebuild()
ogvSay(open?"Every group opened":"Large groups folded")
}
function ogvToggleGroup(type){
const group=ogv.groups.find((item)=>item.type===type)||(ogv.groups.length?null:{foldable:true,folded:ogv.byId.has(ogcClusterId(type))})
if(!group||!group.foldable)return
ogv.fold.set(type,!group.folded)
ogvRebuild()
ogvSay(oscType(type).plural+(group.folded?" opened":" folded"))
}
function ogvAspect(){
const width=ogv.size.width||1200,height=Math.max(120,(ogv.size.height||700)-56)
return Math.max(1,Math.min(3,width/height))
}
function ogvRebuild(){
const dom=ogv.dom,graph=ogv.graph,context=ogv.context
if(!dom||!context)return
if(!graph){ogvCover("loading");ogvSyncBar();return}
const keep=ogvKeep()
const visible=ogcVisible(graph,{allowed:context.allowed||null,keep,hideDerived:ogv.settings.hideDerived,hideServices:ogv.settings.hideServices,origins:context.filters?context.filters.origins:null})
const layered=typeof oglFilter==="function"?oglFilter(visible):visible
const tidy=typeof ogoFold==="function"?ogoFold(layered):layered
const fold=ogcFoldTypes(tidy.nodes,ogv.fold)
const lift=new Set(keep)
if(context.matches&&fold.size){let lifted=0;tidy.nodes.forEach((node)=>{if(lifted<OGV_LIFT_MAX&&fold.has(node.type)&&context.matches.has(node.id)){lift.add(node.id);lifted++}})}
if(ogv.selected)lift.add(ogv.selected)
const shown=fold.size?ogcClusterize(tidy.nodes,tidy.edges,{fold,keep:lift}):{nodes:tidy.nodes,edges:tidy.edges,clustered:false,types:[]}
if(!shown.clustered)ogcDegrees(shown)
if(typeof oglDecorate==="function")oglDecorate(shown)
ogv.shown=shown
ogv.byId=new Map(shown.nodes.map((node)=>[node.id,node]))
ogv.bends=ogcBends(shown.edges)
if(typeof oglBends==="function")oglBends(shown.edges,ogv.bends)
if(typeof ogoShown==="function")ogoShown()
if(typeof ogbShown==="function")ogbShown()
if(ogv.selected&&!ogv.byId.has(ogv.selected))ogv.selected=""
if(ogv.focused&&!ogv.byId.has(ogv.focused))ogv.focused=""
if(ogv.edgeSelected&&!shown.edges.some((edge)=>edge.id===ogv.edgeSelected))ogv.edgeSelected=""
if(typeof ogsPrune==="function")ogsPrune()
ogv.hover="";ogv.hoverEdge="";ogv.hoverGroup=""
ogv.labelsDirty=true
ogvRenderNotices()
ogvRenderLegend()
ogvEdgeCard()
const only=shown.nodes.length===1&&shown.nodes[0].root
if(!shown.nodes.length||(only&&context.allowed)){
ogv.groups=[];ogv.target={};ogv.positions={}
const emptyLayer=typeof ogbEmpty==="function"?ogbEmpty():null
if(emptyLayer)ogvCover("empty",emptyLayer.title,emptyLayer.text,emptyLayer.action)
else ogvCover("empty","Nothing matches these filters","Change or clear the filters to see the graph again.",typeof context.clearFilters==="function"?{label:"Clear filters",primary:true,run:()=>context.clearFilters()}:null)
ogvSyncBar();ogvQueue();return
}
ogvCover("")
ogvSyncBar()
ogvLayout()
}
function ogvLayout(){
const layout=(typeof ogoLayoutFor==="function"?ogoLayoutFor():null)||(typeof oglLayoutFor==="function"?oglLayoutFor():null)||ogcGroupLayout(ogv.shown.nodes,{pins:ogv.pins,aspect:ogvAspect()})
ogv.layoutAspect=ogvAspect()
const before=ogv.positions
const known=Object.keys(before).length>0
const centers={}
layout.groups.forEach((group)=>group.members.forEach((id)=>{centers[id]=[group.x,group.y]}))
const from={}
let moved=false
Object.keys(layout.positions).forEach((id)=>{
const old=before[id]||(known?centers[id]||[0,0]:layout.positions[id])
from[id]=old
if(Math.abs(old[0]-layout.positions[id][0])>0.5||Math.abs(old[1]-layout.positions[id][1])>0.5)moved=true
})
ogv.groups=layout.groups
ogv.target=layout.positions
ogv.box=null
if(typeof ogoLaidOut==="function")ogoLaidOut()
const animate=moved&&known&&!ogvReducedMotion()&&ogv.shown.nodes.length<=1500&&ogv.size.width>0
if(animate){ogv.move={from,start:ogvNow()};ogv.positions=from}
else{ogv.move=null;ogv.positions=Object.assign({},layout.positions)}
if(!ogv.fitted||!ogv.userMoved)ogvFit(false,!ogv.fitted)
ogvQueue()
}
function ogvBox(){
if(ogv.box)return ogv.box
let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity
const grow=(left,top,right,bottom)=>{minX=Math.min(minX,left);minY=Math.min(minY,top);maxX=Math.max(maxX,right);maxY=Math.max(maxY,bottom)}
ogv.groups.forEach((group)=>grow(group.x-group.halfWidth,group.y-group.halfHeight-22,group.x+group.halfWidth,group.y+group.halfHeight))
ogv.shown.nodes.forEach((node)=>{const point=typeof ogoBoxSkip==="function"&&ogoBoxSkip(node.id)?null:ogv.target[node.id];if(point){const reach=ogcReach(node)+22;grow(point[0]-reach-30,point[1]-reach,point[0]+reach+30,point[1]+reach+8)}})
if(minX===Infinity){minX=-100;minY=-100;maxX=100;maxY=100}
ogv.box={minX,minY,maxX,maxY,width:maxX-minX,height:maxY-minY}
return ogv.box
}
function ogvFit(announce,instant){
if(!ogv.size.width||!ogv.size.height||!ogv.shown.nodes.length)return
const small=ogv.dom.root.classList.contains("is-small")
const studio=typeof oglFocused==="function"
const top=small?8:studio?54:46,bottom=small?8:studio?50:14,edge=studio&&!small?74:16
const side=typeof ogbInset==="function"?Math.max(edge,ogbInset()):edge
const box=ogvBox(),width=Math.max(60,ogv.size.width-side-edge),height=Math.max(60,ogv.size.height-top-bottom)
const scale=Math.max(0.05,Math.min(width/Math.max(1,box.width),height/Math.max(1,box.height),1.3))
const view={scale,x:side+width/2-(box.minX+box.width/2)*scale,y:top+height/2-(box.minY+box.height/2)*scale}
ogv.fitted=true
ogv.labelsDirty=true
if(announce)ogv.userMoved=false
ogvViewTo(view,instant===true)
}
function ogvViewTo(view,instant){
if(instant||ogvReducedMotion()||!ogv.fitted){ogv.viewMove=null;ogv.view=view;ogv.labelsDirty=true;ogvQueue();return}
ogv.viewMove={from:Object.assign({},ogv.view),to:view,start:ogvNow()}
ogvQueue()
}
function ogvZoom(factor,pointX,pointY,smooth){
const base=ogv.viewMove?ogv.viewMove.to:ogv.view
const next=ogcZoomAt(base,factor,pointX===undefined?ogv.size.width/2:pointX,pointY===undefined?ogv.size.height/2:pointY)
ogv.userMoved=true
ogvHideTip()
if(smooth){ogvViewTo(next,false);return}
ogv.viewMove=null
ogv.view=next
ogvMoved()
}
function ogvMoved(){
ogv.userMoved=true
ogv.movedAt=ogvNow()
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
dom.root.classList.toggle("is-small",width<620||height<300)
dom.root.classList.toggle("is-tight",width<900||height<420)
ogv.labelsDirty=true
ogvRenderLegend()
if(ogv.graph&&ogv.shown.nodes.length&&!Object.keys(ogv.pins).length&&!ogv.userMoved&&Math.abs(ogvAspect()-ogv.layoutAspect)>0.3){ogv.positions={};ogvLayout();ogvFit(false,true)}
else if(!had||!ogv.fitted||!ogv.userMoved)ogvFit(false,true)
ogvDraw()
}
function ogvQueue(){
if(ogv.frame||!ogv.dom)return
ogv.frame=requestAnimationFrame(()=>{ogv.frame=0;ogvDraw()})
}
function ogvEase(share){return 1-Math.pow(1-Math.max(0,Math.min(1,share)),3)}
function ogvAdvance(){
let busy=false
const now=ogvNow()
if(ogv.move){
const share=(now-ogv.move.start)/OGV_MOVE_TIME,eased=ogvEase(share),positions={}
Object.keys(ogv.target).forEach((id)=>{const from=ogv.move.from[id]||ogv.target[id],to=ogv.target[id];positions[id]=[from[0]+(to[0]-from[0])*eased,from[1]+(to[1]-from[1])*eased]})
ogv.positions=positions
if(share>=1){ogv.move=null;ogv.positions=Object.assign({},ogv.target)}else busy=true
ogv.labelsDirty=true
ogv.movedAt=now
}
if(ogv.viewMove){
const share=(now-ogv.viewMove.start)/OGV_VIEW_TIME,eased=ogvEase(share),from=ogv.viewMove.from,to=ogv.viewMove.to
ogv.view={scale:from.scale+(to.scale-from.scale)*eased,x:from.x+(to.x-from.x)*eased,y:from.y+(to.y-from.y)*eased}
if(share>=1){ogv.view=to;ogv.viewMove=null}else busy=true
ogv.labelsDirty=true
ogv.movedAt=now
}
return busy
}
function ogvIconImage(name){
let entry=ogv.images.get(name)
if(entry)return entry
entry={image:null,ready:false}
ogv.images.set(name,entry)
if(typeof Image==="undefined")return entry
const image=new Image()
image.onload=()=>{entry.ready=true;ogvQueue()}
image.onerror=()=>{entry.ready=false}
image.src=OGV_ICON_BASE+name+".svg"
entry.image=image
return entry
}
function ogvTinted(type,color){
const name=String(oscType(type).icon||"other").replace(/[^a-z0-9-]/gi,"")
const key=name+"|"+color
if(ogv.tints.has(key))return ogv.tints.get(key)
const entry=ogvIconImage(name)
if(!entry.ready)return null
let canvas=null
try{
canvas=document.createElement("canvas")
canvas.setAttribute("width",String(OGV_ICON_SIZE));canvas.setAttribute("height",String(OGV_ICON_SIZE))
const context2d=canvas.getContext("2d")
context2d.drawImage(entry.image,0,0,OGV_ICON_SIZE,OGV_ICON_SIZE)
context2d.globalCompositeOperation="source-in"
context2d.fillStyle=color
context2d.fillRect(0,0,OGV_ICON_SIZE,OGV_ICON_SIZE)
}catch(_){canvas=null}
ogv.tints.set(key,canvas)
return canvas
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
function ogvRoundRect(context2d,left,top,width,height,corner){
const radius=Math.min(corner,width/2,height/2)
context2d.beginPath()
context2d.moveTo(left+radius,top)
context2d.arcTo(left+width,top,left+width,top+height,radius)
context2d.arcTo(left+width,top+height,left,top+height,radius)
context2d.arcTo(left,top+height,left,top,radius)
context2d.arcTo(left,top,left+width,top,radius)
context2d.closePath()
}
function ogvLit(marks){
const center=ogv.hover||ogv.selected
if(!center||!ogv.byId.has(center)){const edge=ogv.edgeLit?ogv.shown.edges.find((item)=>item.id===ogv.edgeLit):null;return edge?{center:"",near:new Set([edge.source,edge.target])}:null}
const near=ogcNeighbours(ogv.shown.edges,center)
near.add(center)
return {center,near}
}
function ogvEdgeColor(edge){
const colors=ogv.colors
if(typeof oglEdgeInk==="function")return oglEdgeInk(edge)
return edge.origin==="stored"?colors.stored:edge.origin==="derived"?colors.derived:edge.origin==="host"?(edge.admin?colors.danger:colors.hostlink):colors.edge
}
function ogvDraw(){
const dom=ogv.dom
if(!dom||!ogv.size.width)return
const context2d=dom.canvas.getContext("2d")
if(!context2d)return
const busy=ogvAdvance()
if(typeof ogkFrameStart==="function")ogkFrameStart()
const view=ogv.view,scale=view.scale,ratio=ogv.size.ratio,colors=ogv.colors,positions=ogv.positions
const width=ogv.size.width,height=ogv.size.height
context2d.setTransform(ratio,0,0,ratio,0,0)
context2d.clearRect(0,0,width,height)
if(!ogv.graph||!ogv.shown.nodes.length||dom.stage.classList.contains("is-covered")){ogvDrawMinimap();return}
const corner=ogcToWorld(view,0,0),far=ogcToWorld(view,width,height)
const left=corner[0],top=corner[1],right=far[0],bottom=far[1]
const marks=ogcPathMarks(ogvCurrentPath())
const pathing=marks.nodes.size>0
const lit=pathing?null:ogvLit()
const matches=ogv.context&&ogv.context.matches&&!pathing&&!lit?ogv.context.matches:null
const nodes=ogv.shown.nodes,edges=ogv.shown.edges
const rootId=ogv.graph.root,rootPoint=positions[rootId]
const dim=typeof ogoDimmer==="function"?ogoDimmer(scale):null
const crowd=typeof ogoEdgeMark==="function"
const plainStrength=(id)=>pathing?(marks.nodes.has(id)?1:0.28):lit?(lit.near.has(id)?1:0.2):matches?(matches.has(id)||id===rootId?1:0.24):1
const strength=dim?(id)=>plainStrength(id)*dim(id):plainStrength
context2d.save()
context2d.translate(view.x,view.y)
context2d.scale(scale,scale)
context2d.lineCap="round"
context2d.lineJoin="round"
const quiet=pathing||lit||matches?0.45:1
const layeredDraw=typeof oglBatchKey==="function"
const focusedLayer=typeof oglFocused==="function"&&oglFocused()
if(typeof oglDrawBackdrop==="function")oglDrawBackdrop(context2d,scale,quiet)
ogv.groups.forEach((group)=>{
const color=colors[group.type]||colors.other
if(rootPoint&&ogv.byId.has(rootId)){
const deltaX=rootPoint[0]-group.x,deltaY=rootPoint[1]-group.y
const share=Math.min(group.halfWidth/Math.max(1,Math.abs(deltaX)),group.halfHeight/Math.max(1,Math.abs(deltaY)))
const length=Math.sqrt(deltaX*deltaX+deltaY*deltaY)||1
if(share<1&&length>OGC_ROOT_RADIUS+10){
context2d.beginPath()
context2d.moveTo(group.x+deltaX*share,group.y+deltaY*share)
context2d.lineTo(rootPoint[0]-deltaX/length*(OGC_ROOT_RADIUS+7),rootPoint[1]-deltaY/length*(OGC_ROOT_RADIUS+7))
context2d.strokeStyle=color
context2d.globalAlpha=0.34*quiet
context2d.lineWidth=1.4/Math.min(1,scale)
context2d.stroke()
}
}
if(typeof ogkDrawGroup==="function"){ogkDrawGroup(context2d,group,color,group.type===ogv.hoverGroup,quiet,scale);return}
ogvRoundRect(context2d,group.x-group.halfWidth,group.y-group.halfHeight,group.halfWidth*2,group.halfHeight*2,22)
context2d.fillStyle=color
context2d.globalAlpha=(group.type===ogv.hoverGroup?0.11:layeredDraw?0.04:0.06)*(quiet<1?0.7:1)
context2d.fill()
context2d.strokeStyle=color
context2d.globalAlpha=(group.type===ogv.hoverGroup?0.6:layeredDraw?0.14:0.3)*quiet
context2d.lineWidth=1/Math.min(1,scale)
context2d.stroke()
})
context2d.globalAlpha=1
if(typeof ogsDrawFrames==="function")ogsDrawFrames(context2d,scale)
const visibleEdges=[],litEdges=[]
const batches={structural:[],stored:[],derived:[],host:[],admin:[],cluster:[]}
for(let index=0;index<edges.length;index++){
const edge=edges[index],from=positions[edge.source],to=positions[edge.target]
if(!from||!to)continue
if((from[0]<left&&to[0]<left)||(from[0]>right&&to[0]>right)||(from[1]<top&&to[1]<top)||(from[1]>bottom&&to[1]>bottom))continue
const touches=lit&&(edge.source===lit.center||edge.target===lit.center)
if(touches){litEdges.push(edge);visibleEdges.push(edge);continue}
if(!focusedLayer&&edge.origin==="structural"&&(edge.source===rootId||edge.target===rootId))continue
const mark=crowd?ogoEdgeMark(edge):""
if(mark==="skip")continue
if(mark){const key=mark==="out"?"~out":(layeredDraw?oglBatchKey(edge):edge.origin)+"~";(batches[key]||(batches[key]=[])).push(edge);continue}
visibleEdges.push(edge)
if(layeredDraw){const key=oglBatchKey(edge);(batches[key]||(batches[key]=[])).push(edge)}
else (edge.origin==="host"&&edge.admin?batches.admin:batches[edge.origin]||batches.stored).push(edge)
}
const trace=(edge)=>{
const from=positions[edge.source],to=positions[edge.target],bend=ogv.bends[edge.id]||0
context2d.moveTo(from[0],from[1])
if(bend){const control=ogcControl(from,to,bend);context2d.quadraticCurveTo(control[0],control[1],to[0],to[1])}else context2d.lineTo(to[0],to[1])
}
const thin=1/Math.min(1,Math.max(0.35,scale))
Object.keys(batches).forEach((name)=>{
const list=batches[name]
if(!list.length)return
const soft=name!=="~out"&&name.charAt(name.length-1)==="~",kind=soft?name.slice(0,-1):name
const style=name==="~out"?{color:colors.edge,width:1,dash:[],alpha:0.09}:layeredDraw&&kind.indexOf("|")>0?oglBatchStyle(kind):Object.assign({color:kind==="admin"?colors.danger:kind==="stored"?colors.stored:kind==="derived"?colors.derived:kind==="host"?colors.hostlink:colors.edge},OGC_ORIGIN_STYLES[kind==="admin"?"host":kind]||OGC_ORIGIN_STYLES.stored,kind==="admin"?{width:2}:null)
if(soft)style.alpha*=ogo.fade
context2d.beginPath()
list.forEach(trace)
context2d.globalAlpha=style.alpha*(pathing?0.25:lit?0.16:matches?0.3:1)
context2d.strokeStyle=style.color
context2d.lineWidth=style.width*thin
context2d.setLineDash(style.dash.map((part)=>part*thin))
context2d.stroke()
})
context2d.setLineDash([])
if(crowd)ogoDrawBands(context2d,thin,quiet)
litEdges.forEach((edge)=>{
const style=layeredDraw?oglBatchStyle(oglBatchKey(edge)):OGC_ORIGIN_STYLES[edge.origin]||OGC_ORIGIN_STYLES.stored
context2d.beginPath()
trace(edge)
context2d.globalAlpha=0.95
context2d.strokeStyle=ogvEdgeColor(edge)
context2d.lineWidth=2*thin
context2d.setLineDash(style.dash.map((part)=>part*thin))
context2d.stroke()
})
context2d.setLineDash([])
context2d.globalAlpha=1
if(pathing){
context2d.beginPath()
marks.steps.forEach((step)=>{const from=positions[step[0]],to=positions[step[1]];if(from&&to){context2d.moveTo(from[0],from[1]);context2d.lineTo(to[0],to[1])}})
context2d.strokeStyle=colors.path
context2d.lineWidth=3.4*thin
context2d.stroke()
}
;[ogv.hoverEdge,ogv.edgeSelected,ogv.edgeLit].forEach((id)=>{
const edge=id&&edges.find((item)=>item.id===id)
if(!edge||!positions[edge.source]||!positions[edge.target])return
context2d.beginPath()
trace(edge)
context2d.strokeStyle=id===ogv.edgeSelected||id===ogv.edgeLit?colors.select:colors.text
context2d.lineWidth=2.4*thin
context2d.stroke()
})
const dotting=typeof oglDrawDots==="function"&&oglDrawDots(context2d,litEdges,visibleEdges,positions,thin,pathing)
const focusShown=document.activeElement===dom.canvas
const drawn=[]
const glowing=typeof oglDrawGlow==="function"&&nodes.length<=OLC_GLOW_NODES
const detail=typeof ogsFrameStart==="function"?ogsFrameStart(scale,nodes.length):null
const cards=detail&&detail.level==="card"&&typeof ogkDrawNode!=="function"?detail.cap:0
let carded=0
for(let index=0;index<nodes.length;index++){
const node=nodes[index],point=positions[node.id]
if(!point)continue
const reach=ogcReach(node),spread=cards?OGS_CARD_WIDTH/2+8:reach+8
if(point[0]+spread<left||point[0]-spread>right||point[1]+spread<top||point[1]-spread>bottom)continue
const alpha=strength(node.id)
if(alpha<0.03)continue
drawn.push(node)
const color=(node.ink&&colors[node.ink])||colors[node.type]||colors.other
context2d.globalAlpha=alpha
if(cards&&!node.cluster&&!node.root){carded++;ogsDrawCard(context2d,node,point,color,alpha,marks,matches,focusShown,carded>cards);continue}
if(reach*scale<2.6){context2d.fillStyle=color;context2d.fillRect(point[0]-reach,point[1]-reach,reach*2,reach*2);continue}
context2d.translate(point[0],point[1])
const framed=typeof ogkDrawNode==="function"&&reach*scale>=OGK_FRAME_SCALE&&(!node.cluster||node.fold)
const lift=framed?ogkLift(node):0
if(framed&&node.fold)ogkDrawFold(context2d,node,reach,color,alpha,scale)
else if(framed)ogkDrawNode(context2d,node,reach,color,alpha,scale,detail)
else{
if(glowing&&reach*scale>=6)oglDrawGlow(context2d,node,reach,color,alpha)
context2d.beginPath()
context2d.arc(0,0,reach,0,Math.PI*2)
context2d.fillStyle=colors.panel
context2d.fill()
context2d.fillStyle=color
context2d.globalAlpha=alpha*(node.cluster?0.3:node.root?0.26:0.16)
context2d.fill()
context2d.globalAlpha=alpha
context2d.strokeStyle=color
context2d.lineWidth=node.root?2.4:1.6
if(node.confidence==="low"&&!node.cluster)context2d.setLineDash([3.5,3])
context2d.stroke()
context2d.setLineDash([])
if(node.cluster){
context2d.beginPath();context2d.arc(0,0,reach+4.5,0,Math.PI*2);context2d.globalAlpha=alpha*0.45;context2d.lineWidth=1.4;context2d.stroke();context2d.globalAlpha=alpha
if(reach*scale>=9){context2d.font="700 "+Math.round(reach*0.62)+"px "+ogv.font;context2d.textAlign="center";context2d.textBaseline="middle";context2d.fillStyle=colors.text;context2d.fillText(String(node.count),0,1)}
}else if(reach*scale>=4.6){
const size=reach*1.12
const tint=ogvTinted(node.type,color)
if(detail&&detail.thumbs&&reach*scale>=7&&ogsDrawThumb(context2d,node,reach)){if(typeof oglDrawBadge==="function"&&reach*scale>=11)oglDrawBadge(context2d,node,reach,color)}
else if(tint)context2d.drawImage(tint,-size/2,-size/2,size,size)
else{
const glyph=ogvGlyph(node.type)
if(glyph){context2d.save();context2d.scale(size/24,size/24);context2d.translate(-12,-12);context2d.strokeStyle=color;context2d.lineWidth=2;context2d.stroke(glyph);context2d.restore()}
}
}
}
if(reach*scale>=5&&!node.cluster){
const offset=reach*0.74
const dot=(x,y,fill,size)=>{context2d.beginPath();context2d.arc(x,y,size,0,Math.PI*2);context2d.fillStyle=fill;context2d.fill();context2d.strokeStyle=colors.panel;context2d.lineWidth=1.4;context2d.stroke()}
if(node.review)dot(offset,-offset,colors.warn,4)
if(node.severity)dot(framed?-offset:offset,offset,node.severity==="critical"||node.severity==="high"?colors.danger:node.severity==="medium"?colors.warn:colors.dim,4)
else if(node.loot&&!node.root)dot(framed?-offset:offset,offset,colors.danger,3.4)
if(ogv.pins[node.id])dot(-offset,-offset,colors.text,3)
if(detail&&reach*scale>=8&&!framed)ogsDrawRing(context2d,node,reach,alpha)
}
const ring=(ink,gap,lineWidth,dash)=>{context2d.beginPath();context2d.arc(0,0,reach+gap+lift,0,Math.PI*2);context2d.strokeStyle=ink;context2d.lineWidth=lineWidth*thin;context2d.setLineDash(dash?[4*thin,3*thin]:[]);context2d.stroke();context2d.setLineDash([])}
if(node.owned)ring(colors.danger,3.5,1.8,false)
if(matches&&matches.has(node.id))ring(colors.select,5.5,1.6,false)
if(marks.nodes.has(node.id)||node.id===ogv.path.start||node.id===ogv.path.end)ring(colors.path,6,2.4,false)
if(node.id===ogv.selected)ring(colors.select,7,2.4,false)
if(node.id===ogv.hover&&node.id!==ogv.selected)ring(colors.text,5,1.4,false)
if(detail)ogsNodeMarks(ring,node,colors)
if(typeof ogbNodeMarks==="function"&&(node.reference||node.missing||node.flagged))ogbNodeMarks(context2d,node,reach+lift,scale,alpha)
if(focusShown&&node.id===ogv.focused)ring(colors.text,10.5,1.6,true)
context2d.translate(-point[0],-point[1])
}
context2d.globalAlpha=1
context2d.restore()
if(detail)ogsFrameEnd()
ogv.drawnNow=drawn
ogvDrawGroupTitles(context2d,quiet)
if(typeof ogkDrawSectors==="function")ogkDrawSectors(context2d,quiet)
ogvDrawLabels(context2d,drawn,marks,lit,strength)
ogvDrawEdgeLabels(context2d,litEdges,marks,visibleEdges)
if(crowd){ogoDrawBandCounts(context2d);ogoPopPlace()}
if(detail){ogsDrawOverlay(context2d);ogsAfterDraw()}
ogvDrawMinimap()
if(busy)ogvQueue()
else{
if(dotting&&typeof oglDotsSoon==="function")oglDotsSoon()
if(typeof ogkSpinSoon==="function")ogkSpinSoon()
}
}
function ogvDrawGroupTitles(context2d,quiet){
const view=ogv.view,colors=ogv.colors
context2d.textAlign="left"
context2d.textBaseline="alphabetic"
ogv.titleBoxes=[]
ogv.groups.forEach((group)=>{
const point=ogcToScreen(view,[group.x-group.halfWidth,group.y-group.halfHeight])
if(point[0]>ogv.size.width||point[1]<4||point[1]>ogv.size.height+20)return
const hot=group.type===ogv.hoverGroup
if(typeof ogkDrawGroupTab==="function"){const tab=ogkDrawGroupTab(context2d,group,point,hot,quiet,group.halfWidth*2*view.scale);if(tab)ogv.titleBoxes.push(tab);return}
context2d.globalAlpha=(hot?1:0.92)*(quiet<1?0.6:1)
context2d.font="700 11px "+ogv.font
const label=group.label
const labelWidth=context2d.measureText(label).width
const room=group.halfWidth*2*view.scale
if(labelWidth+14>room&&!hot)return
context2d.lineWidth=3
context2d.strokeStyle=colors.background
context2d.strokeText(label,point[0]+10,point[1]-6)
context2d.fillStyle=colors[group.type]||colors.other
context2d.fillText(label,point[0]+10,point[1]-6)
context2d.font="600 11px "+ogv.font
const count=labelWidth+44>room&&!hot?"":String(group.count)+(group.folded?"  folded":hot&&group.foldable?"  fold":"")
context2d.strokeText(count,point[0]+16+labelWidth,point[1]-6)
context2d.fillStyle=colors.dim
context2d.fillText(count,point[0]+16+labelWidth,point[1]-6)
ogv.titleBoxes.push({left:point[0]+6,top:point[1]-20,right:point[0]+20+labelWidth+(count?context2d.measureText(count).width:0),bottom:point[1]})
})
context2d.globalAlpha=1
}
function ogvDrawEdgeLabels(context2d,litEdges,marks,visibleEdges){
const view=ogv.view,colors=ogv.colors,positions=ogv.positions
const special=ogv.shown.edges.filter((edge)=>edge.id===ogv.hoverEdge||edge.id===ogv.edgeSelected||edge.id===ogv.edgeLit)
const lead=special.concat(litEdges.length<=OGV_LIT_LABELS&&view.scale>=0.45?litEdges.filter((edge)=>special.indexOf(edge)<0):[])
const list=lead.concat(typeof oglPillEdges==="function"&&!litEdges.length?oglPillEdges(visibleEdges||[],view.scale).filter((edge)=>lead.indexOf(edge)<0):[])
if(!list.length)return
if(typeof ogkDrawPills==="function"){ogkDrawPills(context2d,list,special,litEdges);return}
context2d.font="10px "+ogv.font
context2d.textAlign="center"
context2d.textBaseline="middle"
list.forEach((edge)=>{
if(!positions[edge.source]||!positions[edge.target])return
const from=ogcToScreen(view,positions[edge.source]),to=ogcToScreen(view,positions[edge.target])
const length=Math.sqrt((to[0]-from[0])*(to[0]-from[0])+(to[1]-from[1])*(to[1]-from[1]))
const text=HostGraphLayout.labelText(edge.origin==="cluster"&&edge.count>1?edge.count+" links":edge.label,24)
const textWidth=context2d.measureText(text).width+10
if(special.indexOf(edge)<0&&length<textWidth+40)return
const control=ogcControl(from,to,(ogv.bends[edge.id]||0)*0.5,22*view.scale)
const flat=typeof oglEdgeInk==="function"
let angle=flat?0:Math.atan2(to[1]-from[1],to[0]-from[0])
if(angle>Math.PI/2)angle-=Math.PI
if(angle<-Math.PI/2)angle+=Math.PI
context2d.save()
context2d.translate(control[0],control[1])
context2d.rotate(angle)
context2d.fillStyle=colors.panel
context2d.globalAlpha=0.94
ogvRoundRect(context2d,-textWidth/2,-8,textWidth,16,8)
context2d.fill()
if(flat){context2d.strokeStyle=oglEdgeInk(edge);context2d.lineWidth=1;context2d.globalAlpha=special.indexOf(edge)>=0?1:0.7;context2d.stroke()}
context2d.globalAlpha=1
context2d.fillStyle=colors.text
context2d.fillText(text,0,0.5)
context2d.restore()
})
}
function ogvForcedLabels(marks,lit){
const forced=new Set([ogv.selected,ogv.hover,ogv.path.start,ogv.path.end])
if(document.activeElement===ogv.dom.canvas)forced.add(ogv.focused)
marks.nodes.forEach((id)=>forced.add(id))
if(lit&&lit.near.size<=OGV_LIT_LABELS+1)lit.near.forEach((id)=>forced.add(id))
if(ogv.graph&&ogv.graph.root)forced.add(ogv.graph.root)
forced.delete("")
return forced
}
function ogvFontSize(){return ogv.view.scale<0.62?10:OGV_FONT_SIZE}
function ogvClearOfTitles(left,top,right,bottom){return !(ogv.titleBoxes||[]).some((box)=>left<box.right&&right>box.left&&top<box.bottom&&bottom>box.top)}
function ogvLabelOf(node,long){
if(node.root&&!long)return HostGraphLayout.labelText(node.text,Math.max(8,Math.min(OGV_LABEL_LONG,Math.floor(OGC_ROOT_HALF_WIDTH*2*ogv.view.scale/6.8))))
return HostGraphLayout.labelText(node.text,long?OGV_LABEL_LONG:Math.max(8,Math.min(OGV_LABEL_SHORT,Math.floor((OGC_CELL_X*ogv.view.scale-6)/(ogvFontSize()*0.56)))))
}
function ogvPlaceLabels(drawn,marks,lit){
const view=ogv.view
const forced=ogvForcedLabels(marks,lit)
const carded=typeof ogs!=="undefined"?ogs.carded:null
const plain=drawn.filter((node)=>!node.cluster&&!(carded&&carded.has(node.id))&&!(typeof ogkTitled==="function"&&ogkTitled(node)))
const budget=ogv.settings.labels==="always"?ogcLabelBudget(view.scale,plain.length):0
let wanted=plain.filter((node)=>forced.has(node.id))
if(budget>0){
const rest=plain.filter((node)=>!forced.has(node.id)).sort((first,second)=>ogcLabelPriority(first)-ogcLabelPriority(second))
wanted=wanted.concat(rest.slice(0,Math.max(0,budget-wanted.length)))
}
const long=new Set([ogv.selected,ogv.hover])
const items=wanted.map((node)=>{const point=ogcToScreen(view,ogv.positions[node.id]);return {id:node.id,x:point[0],y:point[1],radius:ogcReach(node)*view.scale+2,text:ogvLabelOf(node,long.has(node.id)),priority:ogcLabelPriority(node)}})
const obstacles=(drawn.length<=1200?drawn.map((node)=>{const point=ogcToScreen(view,ogv.positions[node.id]);return {id:node.id,x:point[0],y:point[1],radius:ogcReach(node)*view.scale}}):items).concat(typeof ogkTitleObstacles==="function"?ogkTitleObstacles(drawn):[])
const placed=HostGraphLayout.placeLabels(items,{fontSize:ogvFontSize(),forced:Array.from(forced),obstacles})
const labels={}
items.forEach((item)=>{const spot=placed[item.id];if(spot&&!spot.hidden)labels[item.id]={x:spot.x,y:spot.y,anchor:spot.anchor,text:item.text}})
ogv.labels=labels
ogv.labelsDirty=false
}
function ogvDrawLabels(context2d,drawn,marks,lit,strength){
if(typeof ogkDrawTitles==="function")ogkDrawTitles(context2d,drawn,strength)
const settled=ogvNow()-ogv.movedAt>OGV_SETTLE_DELAY&&!ogv.drag
if(ogv.labelsDirty&&(settled||!Object.keys(ogv.labels).length))ogvPlaceLabels(drawn,marks,lit)
else if(ogv.labelsDirty)setTimeout(ogvQueue,OGV_SETTLE_DELAY)
const view=ogv.view,colors=ogv.colors
const carded=typeof ogs!=="undefined"?ogs.carded:null
context2d.textBaseline="alphabetic"
context2d.lineJoin="round"
context2d.lineWidth=3
context2d.strokeStyle=colors.background
drawn.forEach((node)=>{
const label=ogv.labels[node.id]
if(!label||!ogv.positions[node.id]||(carded&&carded.has(node.id)))return
const point=ogcToScreen(view,ogv.positions[node.id])
const strong=node.id===ogv.selected||node.id===ogv.hover||node.root||marks.nodes.has(node.id)
context2d.font=(strong?"600 ":"")+ogvFontSize()+"px "+ogv.font
context2d.textAlign=label.anchor==="start"?"left":label.anchor==="end"?"right":"center"
context2d.globalAlpha=Math.max(0.3,strength(node.id))*(strong?1:0.86)
let textX=point[0]+label.x,textY=point[1]+label.y
if(node.root){
const half=context2d.measureText(label.text).width/2+3
context2d.textAlign="center"
textX=point[0]
textY=point[1]+ogcReach(node)*view.scale+15
if(!ogvClearOfTitles(textX-half,textY-12,textX+half,textY+4)){
textY=point[1]-ogcReach(node)*view.scale-8
if(!ogvClearOfTitles(textX-half,textY-12,textX+half,textY+4))return
}
}
context2d.strokeText(label.text,textX,textY)
context2d.fillStyle=colors.text
context2d.fillText(label.text,textX,textY)
if(typeof oglDrawSub==="function")oglDrawSub(context2d,node,textX,textY,strong)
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
const scale=Math.min((width-12)/Math.max(1,box.width),(height-12)/Math.max(1,box.height))
return {width,height,fit:{scale,x:width/2-(box.minX+box.width/2)*scale,y:height/2-(box.minY+box.height/2)*scale}}
}
function ogvDrawMinimap(){
const canvas=ogv.dom.minimap
const off=ogv.dom.root.classList.contains("is-small")||ogv.dom.stage.classList.contains("is-covered")||!ogv.shown.nodes.length
canvas.classList.toggle("is-off",off)
if(off)return
const context2d=canvas.getContext("2d")
if(!context2d)return
const frame=ogvMinimapFrame(),fit=frame.fit,colors=ogv.colors
context2d.setTransform(1,0,0,1,0,0)
context2d.clearRect(0,0,frame.width,frame.height)
ogv.groups.forEach((group)=>{
context2d.fillStyle=colors[group.type]||colors.other
context2d.globalAlpha=0.28
ogvRoundRect(context2d,(group.x-group.halfWidth)*fit.scale+fit.x,(group.y-group.halfHeight)*fit.scale+fit.y,group.halfWidth*2*fit.scale,group.halfHeight*2*fit.scale,3)
context2d.fill()
})
context2d.globalAlpha=1
if(ogv.shown.nodes.length<=400)ogv.shown.nodes.forEach((node)=>{
const point=ogv.target[node.id]
if(!point)return
context2d.fillStyle=colors[node.type]||colors.other
const size=node.cluster||node.root?4:2
context2d.fillRect(point[0]*fit.scale+fit.x-size/2,point[1]*fit.scale+fit.y-size/2,size,size)
})
const corner=ogcToWorld(ogv.view,0,0),far=ogcToWorld(ogv.view,ogv.size.width,ogv.size.height)
context2d.strokeStyle=colors.select
context2d.lineWidth=1.2
const frameLeft=Math.max(1,corner[0]*fit.scale+fit.x),frameTop=Math.max(1,corner[1]*fit.scale+fit.y)
const frameRight=Math.min(frame.width-1,far[0]*fit.scale+fit.x),frameBottom=Math.min(frame.height-1,far[1]*fit.scale+fit.y)
if(frameRight>frameLeft&&frameBottom>frameTop)context2d.strokeRect(frameLeft,frameTop,frameRight-frameLeft,frameBottom-frameTop)
}
function ogvMinimapPointer(event){
if(!ogv.shown.nodes.length)return
event.preventDefault()
const rect=ogv.dom.minimap.getBoundingClientRect(),frame=ogvMinimapFrame()
const pointX=(event.clientX-rect.left)*frame.width/Math.max(1,rect.width),pointY=(event.clientY-rect.top)*frame.height/Math.max(1,rect.height)
const worldX=(pointX-frame.fit.x)/frame.fit.scale,worldY=(pointY-frame.fit.y)/frame.fit.scale
ogv.viewMove=null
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
const node=(typeof ogsHitCard==="function"?ogsHitCard(world):null)||ogcHitNode(typeof ogoHitNodes==="function"?ogoHitNodes():ogv.shown.nodes,ogv.positions,world[0],world[1],3/ogv.view.scale)
if(node)return {node,edge:null,group:null}
const group=ogcHitGroup(ogv.groups,world[0],world[1],ogv.view.scale)
if(group)return {node:null,edge:null,group}
if(ogv.shown.edges.length>6000&&ogv.view.scale<0.4)return {node:null,edge:null,group:null}
const rootId=ogv.graph.root,center=ogv.hover||ogv.selected
const focusedLayer=typeof oglFocused==="function"&&oglFocused()
const edges=ogv.shown.edges.filter((edge)=>focusedLayer||!(edge.origin==="structural"&&(edge.source===rootId||edge.target===rootId))||edge.source===center||edge.target===center).filter((edge)=>!(typeof ogoEdgeMark==="function"&&ogoEdgeMark(edge)==="skip"))
const edge=ogcHitEdge(edges,ogv.positions,ogv.bends,world[0],world[1],5/ogv.view.scale)
return {node:null,group:null,edge,band:!edge&&typeof ogoHitBand==="function"?ogoHitBand(world):null}
}
function ogvPointerDown(event){
if(event.button!==0||!ogv.graph)return
const point=ogvPoint(event),hit=ogvHit(point)
if(typeof ogsPointerDown==="function"&&ogsPointerDown(event,point,hit))return
ogv.viewMove=null
ogv.drag={pointer:event.pointerId,startX:point[0],startY:point[1],lastX:point[0],lastY:point[1],node:hit.node?hit.node.id:"",edge:hit.edge?hit.edge.id:"",group:hit.group?hit.group.type:"",band:hit.band?hit.band.id:"",moved:false}
try{ogv.dom.canvas.setPointerCapture(event.pointerId)}catch(_){}
ogvHideTip()
}
function ogvPointerMove(event){
if(!ogv.graph)return
const point=ogvPoint(event),drag=ogv.drag
if(typeof ogsPointerMove==="function"&&ogsPointerMove(event,point))return
if(drag&&drag.pointer===event.pointerId){
const deltaX=point[0]-drag.lastX,deltaY=point[1]-drag.lastY
if(!drag.moved&&Math.abs(point[0]-drag.startX)+Math.abs(point[1]-drag.startY)<5)return
drag.moved=true
drag.lastX=point[0];drag.lastY=point[1]
ogv.dom.canvas.classList.add("is-grabbing")
if(drag.node&&ogvEntityId(drag.node)){
const world=ogcToWorld(ogv.view,point[0],point[1])
ogv.move=null
if(!drag.ids){drag.ids=typeof ogsDragGroup==="function"?ogsDragGroup(drag.node):[drag.node];drag.before=typeof ogsMoveStart==="function"?ogsMoveStart(drag.ids):null}
const shiftX=world[0]-ogv.positions[drag.node][0],shiftY=world[1]-ogv.positions[drag.node][1]
drag.ids.forEach((id)=>{if(id===drag.node||!ogv.positions[id])return;ogv.positions[id]=[ogv.positions[id][0]+shiftX,ogv.positions[id][1]+shiftY];ogv.target[id]=ogv.positions[id].slice()})
ogv.positions[drag.node]=[world[0],world[1]]
ogv.target[drag.node]=[world[0],world[1]]
ogv.box=null
ogv.movedAt=ogvNow()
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
if(!ogv.dom||!ogv.graph||ogv.drag||!ogv.hoverPoint||!ogv.shown.nodes.length)return
const point=ogv.hoverPoint
const hit=ogvHit(point)
const nodeId=hit.node?hit.node.id:"",edgeId=hit.edge?hit.edge.id:"",groupId=hit.group&&hit.group.foldable?hit.group.type:"",bandId=hit.band?hit.band.id:""
const banding=typeof ogo!=="undefined"
if(nodeId===ogv.hover&&edgeId===ogv.hoverEdge&&groupId===ogv.hoverGroup&&(!banding||bandId===ogo.hoverBand)){if(nodeId||edgeId||bandId)ogvPlaceTip(point);return}
ogv.hover=nodeId;ogv.hoverEdge=edgeId;ogv.hoverGroup=groupId
if(banding)ogo.hoverBand=bandId
ogv.labelsDirty=true
ogv.dom.canvas.classList.toggle("is-pointing",!!(nodeId||edgeId||groupId||bandId))
if(nodeId||edgeId||bandId)ogvShowTip(hit,point);else ogvHideTip()
ogvQueue()
}
function ogvPointerUp(event){
if(typeof ogsPointerUp==="function"&&ogsPointerUp(event))return
const drag=ogv.drag
if(!drag||drag.pointer!==event.pointerId)return
ogv.drag=null
ogv.dom.canvas.classList.remove("is-grabbing")
try{ogv.dom.canvas.releasePointerCapture(event.pointerId)}catch(_){}
if(event.type==="pointercancel")return
if(drag.moved){
if(drag.node&&ogvEntityId(drag.node)&&((typeof oglFocused==="function"&&oglFocused())||(typeof ogo!=="undefined"&&ogo.focus))){}
else if(drag.node&&ogvEntityId(drag.node)){(drag.ids||[drag.node]).forEach((id)=>{if(ogv.positions[id])ogv.pins[id]=ogv.positions[id].map((value)=>Math.round(value*10)/10)});ogvSavePinsSoon();if(drag.before&&typeof ogsMoveEnd==="function")ogsMoveEnd(drag.before,drag.ids);ogvSyncBar()}
ogv.labelsDirty=true
ogvQueue()
return
}
if(drag.node){if(!(typeof ogsClick==="function"&&ogsClick(drag.node,event)))ogvActivateNode(drag.node,event)}
else if(drag.group)ogvToggleGroup(drag.group)
else if(drag.edge){if(typeof ogoEdgeClick==="function")ogoEdgeClick(drag.edge,event);else{ogv.edgeSelected=drag.edge;ogvEdgeCard();ogvQueue()}}
else if(drag.band&&typeof ogoBandOpen==="function")ogoBandOpen(drag.band)
else{
if(typeof ogoClear==="function")ogoClear()
if(typeof ogsClearPicks==="function")ogsClearPicks(false)
if(ogv.edgeSelected){ogv.edgeSelected="";ogvEdgeCard()}
if(ogv.selected&&!ogv.path.on){ogv.selected="";ogv.labelsDirty=true;ogvSyncBar();if(ogv.context&&typeof ogv.context.closeDetail==="function")ogv.context.closeDetail()}
ogvQueue()
}
}
function ogvPointerLeave(){
ogv.hoverPoint=null
if(ogv.drag)return
if(typeof ogo!=="undefined"&&ogo.hoverBand){ogo.hoverBand="";ogvQueue()}
if(ogv.hover||ogv.hoverEdge||ogv.hoverGroup){ogv.hover="";ogv.hoverEdge="";ogv.hoverGroup="";ogv.labelsDirty=true;ogvQueue()}
ogv.dom.canvas.classList.remove("is-pointing")
ogvHideTip()
}
function ogvDoubleClick(event){
const point=ogvPoint(event),hit=ogvHit(point)
event.preventDefault()
if(hit.node){if(typeof ogoNodeAction==="function")ogvActivateNode(hit.node.id,event);else if(!hit.node.cluster)ogvCenterOn(hit.node.id,1);return}
if(hit.edge&&typeof ogoEdgeClick==="function"){ogoEdgeClick(hit.edge.id,event);return}
if(!hit.group&&!hit.band&&!hit.edge)ogvZoom(1.6,point[0],point[1],true)
}
function ogvWheel(event){
if(!ogv.graph)return
event.preventDefault()
const point=ogvPoint(event)
const amount=event.deltaMode===1?event.deltaY*16:event.deltaY
ogvZoom(Math.exp(-Math.max(-240,Math.min(240,amount))*0.0016),point[0],point[1],false)
}
function ogvShowTip(hit,point){
const tip=ogv.dom.tip
osvClear(tip)
if(hit.node&&typeof ogsHoverCard==="function"&&ogsHoverCard(tip,hit.node)){}
else if(hit.node){
const node=hit.node
tip.appendChild(ogvElement("span","osg-tip-kind",node.fold?"Folded":node.cluster?"Group":oscType(node.type).label))
tip.appendChild(ogvElement("span","osg-tip-name",node.text))
tip.appendChild(ogvElement("span","osg-tip-facts",ogcFacts(node,{pinned:!!ogv.pins[node.id]}).join(", ")))
}else if(hit.edge)tip.appendChild(ogvElement("span","osg-tip-name",ogcEdgeText(hit.edge,ogv.byId)))
else if(hit.band)tip.appendChild(ogvElement("span","osg-tip-name",ogoBandText(hit.band)+". Click to list them."))
tip.classList.remove("is-hidden")
ogvPlaceTip(point)
}
function ogvPlaceTip(point){
const tip=ogv.dom.tip
const rich=tip.classList.contains("osg-tip-rich")
const flipX=point[0]>ogv.size.width-(rich?330:260),flipY=point[1]>ogv.size.height-(rich?250:90)
tip.classList.toggle("is-left",flipX)
tip.classList.toggle("is-up",flipY)
tip.style.setProperty("--osg-tip-x",String(Math.round(point[0])))
tip.style.setProperty("--osg-tip-y",String(Math.round(point[1])))
}
function ogvHideTip(){if(ogv.dom)ogv.dom.tip.classList.add("is-hidden")}
function ogvEdgeCard(){
const box=ogv.dom.edge
osvClear(box)
const edge=ogv.edgeSelected&&(ogv.shown.edges.find((item)=>item.id===ogv.edgeSelected)||(typeof oglEdgeFind==="function"?oglEdgeFind(ogv.edgeSelected):null))
box.classList.toggle("is-hidden",!edge)
if(!edge)return
const from=ogv.byId.get(edge.source),to=ogv.byId.get(edge.target)
const line=ogvElement("div","osg-edge-line")
const end=(node)=>{const button=osvButton("osg-edge-end",node?node.text:"Hidden item",node&&!node.cluster?"osint-"+oscType(node.type).icon:"");if(node)button.addEventListener("click",()=>{ogvSelect(node.id,true);ogvCenterOn(node.id)});else button.disabled=true;return button}
line.append(end(from),ogvElement("span","osg-edge-relation",edge.origin==="cluster"?oscPlural(edge.count,"link"):edge.label),end(to))
box.appendChild(line)
if(edge.origin!=="cluster"){
const facts=[oscOriginLabel(edge.origin),edge.rule?edge.rule.replace(/_/g," "):"",edge.confidence!=="unrated"?oscConfidence(edge.confidence).label+" confidence":""].filter(Boolean)
box.appendChild(ogvElement("div","osg-edge-facts osg-origin-"+edge.origin,facts.join(", ")))
if(edge.note&&typeof oglEdgeCard!=="function")box.appendChild(ogvElement("div","osg-edge-note",edge.note))
}
if(typeof oglEdgeCard==="function")oglEdgeCard(box,edge)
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
function ogvCenterOn(id,least){
const point=ogv.target[id]||ogv.positions[id]
if(!point)return
const scale=Math.max(ogv.view.scale,Number(least)||0)
ogv.userMoved=true
ogvHideTip()
ogvViewTo({scale,x:ogv.size.width/2-point[0]*scale,y:ogv.size.height/2-point[1]*scale},false)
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
if(open&&context&&typeof context.openDetail==="function"){let opened=false;try{opened=context.openDetail(id)}catch(_){opened=false}if(opened===false)ogvSay("No details for "+node.text)}
}
function ogvActivateNode(id,event){
const node=ogv.byId.get(id)
if(!node)return
if(typeof ogoNodeAction==="function"){
const action=ogoNodeAction(node,event)
if(action==="unfold")ogoUnfold(id)
else if(action==="group")ogvToggleGroup(node.type)
else if(action==="path-set")ogvPathSet(ogv.path.armed||(ogv.path.start?"end":"start"),id)
else if(action==="open"){ogoClear();ogvSelect(id,true)}
else if(action==="highlight"){ogoClear();ogvSelect(id,false);ogoPopOpen("node",id)}
return
}
if(node.cluster){ogvToggleGroup(node.type);return}
if(ogv.path.on&&ogv.path.armed){ogvPathSet(ogv.path.armed,id);return}
if(ogv.path.on&&event&&event.shiftKey){ogvPathSet(ogv.path.start?"end":"start",id);return}
ogvSelect(id,true)
}
function ogvFindNext(step){
const context=ogv.context
if(!context||!ogv.graph)return false
const matches=context.matches
if(!matches||!matches.size){ogvSay(matches?"No match in the graph":"Type a name to find it in the graph");return false}
const list=ogv.shown.nodes.filter((node)=>!node.cluster&&matches.has(node.id)).sort((first,second)=>(first.root?1:0)-(second.root?1:0)||oscNatural(first.text,second.text))
if(!list.length){ogvSay("The matches are inside folded groups or hidden by the filters");return false}
ogv.findIndex=(ogv.findIndex+(step<0?-1:1)+list.length*2)%list.length
const node=list[ogv.findIndex]
ogvSelect(node.id,false)
ogvCenterOn(node.id,0.9)
ogvSay((ogv.findIndex+1)+" of "+list.length+": "+node.text)
return true
}
function ogvKeydown(event){
if(typeof ogsKeydown==="function"&&ogsKeydown(event))return
if(!ogv.graph||event.ctrlKey||event.metaKey||event.altKey)return
const key=event.key
const take=()=>{event.preventDefault();event.stopPropagation()}
const directions={ArrowLeft:"left",ArrowRight:"right",ArrowUp:"up",ArrowDown:"down"}
if(directions[key]){
take()
if(event.shiftKey){const step=70;ogv.viewMove=null;ogv.view.x+=key==="ArrowLeft"?step:key==="ArrowRight"?-step:0;ogv.view.y+=key==="ArrowUp"?step:key==="ArrowDown"?-step:0;ogvMoved();return}
if(!ogv.focused){if(ogv.shown.nodes.length)ogvSetFocus(ogv.byId.has(ogv.graph.root)?ogv.graph.root:ogv.shown.nodes[0].id,true);return}
const next=HostGraphLayout.pick(ogv.focused,directions[key],ogv.positions,ogv.shown.nodes.map((node)=>node.id))
if(next)ogvSetFocus(next,true)
return
}
const focused=ogv.focused&&ogv.byId.get(ogv.focused)
if(key==="Enter"){if(!focused)return;take();ogvActivateNode(focused.id,event);return}
if(key===" "){if(!focused)return;take();if(ogv.path.on&&ogv.path.armed&&!focused.cluster)ogvPathSet(ogv.path.armed,focused.id);else ogvSelect(focused.id,false);return}
if(key==="+"||key==="="){take();ogvZoom(1.35,undefined,undefined,true);return}
if(key==="-"||key==="_"){take();ogvZoom(1/1.35,undefined,undefined,true);return}
if(key==="0"){take();ogvFit(true);return}
if(key==="f"||key==="F"){take();if(!(typeof ogoFocusKey==="function"&&ogoFocusKey()))ogvFit(true);return}
if((key==="o"||key==="O")&&event.shiftKey&&typeof ogoOrganize==="function"){take();ogoOrganize();return}
if(key==="Home"){take();if(ogv.byId.has(ogv.graph.root)){ogvSetFocus(ogv.graph.root,true);ogvCenterOn(ogv.graph.root)}return}
if(key==="p"||key==="P"){take();ogvTogglePin(ogv.focused);return}
if(key==="d"||key==="D"){take();ogvTool("derived");return}
if(key==="l"||key==="L"){take();ogvTool("labels");return}
if((key==="s"||key==="S"||key==="e"||key==="E")&&focused&&!focused.cluster){take();if(!ogv.path.on)ogvPathToggle(true);ogvPathSet(key==="s"||key==="S"?"start":"end",focused.id)}
}
function ogvTogglePin(id){
const ref=ogvEntityId(id)
if(!ref||!ogv.positions[ref])return
if((typeof oglFocused==="function"&&oglFocused())||(typeof ogo!=="undefined"&&ogo.focus)){ogvSay("Pins belong to the All layer");return}
if(ogv.pins[ref]){delete ogv.pins[ref];ogvSay("Released");ogvSavePinsSoon();ogvLayout();ogvSyncBar();return}
ogv.pins[ref]=ogv.positions[ref].map((value)=>Math.round(value*10)/10)
ogvSay(ogv.graph.storable&&OGC_REF_PATTERN.test(ref)?"Pinned":"Pinned for this session")
ogvSavePinsSoon()
ogvSyncBar()
ogvQueue()
}
function ogvReleaseAll(){
ogv.pins={}
ogvSavePinsSoon()
ogvSay("Every pin released")
ogvLayout()
ogvSyncBar()
}
function ogvSavePinsSoon(){
if(ogv.saveTimer)clearTimeout(ogv.saveTimer)
ogv.saveTimer=setTimeout(ogvFlushPins,OGV_SAVE_DELAY)
}
function ogvFlushPins(){
if(ogv.saveTimer){clearTimeout(ogv.saveTimer);ogv.saveTimer=0}
const context=ogv.context,graph=ogv.graph
if(!context||!graph||!graph.storable)return Promise.resolve(false)
if(typeof ogoSaveReason==="function"&&ogoSaveReason())return Promise.resolve(false)
if(typeof ogbSavePins==="function"&&ogbSavePins())return ogbFlushPins()
const pins=ogcCleanPins(ogv.pins)
if(ogcPinsEqual(pins,ogv.savedPins))return Promise.resolve(false)
const targetId=context.targetId
ogv.savedPins=pins
return context.call("layout_save",[targetId,pins]).then((answer)=>{if(answer&&answer.saved===false&&ogv.graph===graph){graph.storable=false;ogvRenderNotices()}return true}).catch(()=>{if(ogv.graph===graph){ogv.savedPins={};ogvSay("The layout could not be saved")}return false})
}
function ogvRenderNotices(){
const box=ogv.dom.notices
osvClear(box)
const notes=ogcNotice(ogv.graph,ogv.shown).filter((note)=>note.id!=="cluster")
box.classList.toggle("is-hidden",!notes.length)
notes.forEach((note)=>{
const row=ogvElement("div","osg-notice osg-notice-"+note.id)
row.appendChild(osvIcon("info"))
row.appendChild(ogvElement("span","osg-notice-text",note.text))
if(note.id==="truncated"&&ogv.context&&ogv.context.maxNodes<OGC_NODES_MAX&&typeof ogv.context.loadMore==="function"){const more=osvButton("pf-button","Load up to "+OGC_NODES_MAX,"");more.addEventListener("click",()=>{ogv.fitted=false;ogv.context.loadMore(OGC_NODES_MAX)});row.appendChild(more)}
box.appendChild(row)
})
}
function ogvRenderLegend(){
const dom=ogv.dom
if(!dom)return
const box=dom.legend
osvClear(box)
const open=ogv.settings.legend===null?ogv.size.width>=1500&&ogv.size.height>=700:ogv.settings.legend
box.classList.toggle("is-hidden",!open||!ogv.graph)
dom.legendButton.setAttribute("aria-expanded",String(!!open))
dom.legendButton.classList.toggle("is-on",!!open)
if(!open||!ogv.graph)return
const origins=new Set(ogv.graph.edges.map((edge)=>edge.origin))
const lines=ogvElement("ul","osg-legend-list")
;[["structural","From the profile"],["stored","Saved link"],["derived","Derived"],["host","Hosts and loot"]].forEach((pair)=>{if(!origins.has(pair[0])||(pair[0]==="derived"&&ogv.settings.hideDerived))return;const item=ogvElement("li","osg-legend-item");item.append(ogvElement("i","osg-line osg-line-"+pair[0]),ogvElement("span","osg-legend-label",pair[1]));lines.appendChild(item)})
if(ogv.graph.edges.some((edge)=>edge.admin)){const item=ogvElement("li","osg-legend-item");item.append(ogvElement("i","osg-line osg-line-admin"),ogvElement("span","osg-legend-label","Works as admin"));lines.appendChild(item)}
if(lines.firstChild)box.appendChild(lines)
const marks=ogvElement("ul","osg-legend-list")
const nodes=ogv.graph.nodes
;[["review","Needs review",nodes.some((node)=>node.review)],["owned","Owned host",nodes.some((node)=>node.owned)],["severity","Finding severity",nodes.some((node)=>node.severity)],["low","Low confidence",nodes.some((node)=>node.confidence==="low")],["pinned","Pinned",Object.keys(ogv.pins).length>0],["folded","Folded group",ogv.shown.types.length>0]].forEach((entry)=>{if(!entry[2])return;const item=ogvElement("li","osg-legend-item");item.append(ogvElement("i","osg-dot osg-dot-"+entry[0]),ogvElement("span","osg-legend-label",entry[1]));marks.appendChild(item)})
if(marks.firstChild)box.appendChild(marks)
box.appendChild(ogvElement("p","osg-legend-hint","Click an item to light up its links and read a summary. Double click or Shift click opens the full card. Click empty space to clear. Drag to pin. Right click for actions. Ctrl click two items to link them. Shift drag selects a box. Shift+O organizes, F focuses on the selection. Drop files to add them."))
}
function ogvPathToggle(force){
ogv.path.on=force===true?true:!ogv.path.on
if(ogv.path.on){
const chosen=ogvEntityId(ogv.selected||ogv.focused)
if(!ogv.path.start&&chosen)ogv.path.start=chosen
ogv.path.armed=ogv.path.start?(ogv.path.end?"":"end"):"start"
}else{ogv.path.armed="";ogv.path.result=null;ogv.path.start="";ogv.path.end="";ogv.path.index=0;if(ogv.graph)ogvRebuild()}
ogvPathRender()
ogvSyncBar()
ogvQueue()
}
function ogvNodeText(id){
if(!id)return ""
const node=ogv.byId.get(id)||(ogv.graph&&ogv.graph.nodes.find((item)=>item.id===id))
return node?node.text:"Hidden item"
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
function ogvPathRelations(){return ogv.graph?ogcRelationsOf(ogv.graph):[]}
function ogvPathRender(){
const dom=ogv.dom
if(!dom)return
const path=ogv.path,bar=dom.pathbar
osvClear(bar)
bar.classList.toggle("is-hidden",!path.on)
if(!path.on)return
const every=ogvPathRelations(),allowed=every.filter((relation)=>!path.excluded.has(relation))
const slot=(name,label)=>{
const button=osvButton("pf-chip osg-slot"+(path.armed===name?" is-on":""),path[name]?label+": "+ogvNodeText(path[name]):path.armed===name?label+": click an item":label+": pick","",{"aria-pressed":String(path.armed===name),title:"Click, then click an item in the graph. With the graph focused, "+(name==="start"?"S":"E")+" sets it from the keyboard."})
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
const allRelations=allowed.length===every.length
const relations=osvButton("pf-chip osg-relations"+(path.relationsOpen?" is-on":""),allRelations?"All link types":oscPlural(allowed.length,"link type"),"osint-filter",{"aria-expanded":String(path.relationsOpen),title:"Choose which link types a connection may use"})
relations.addEventListener("click",()=>{path.relationsOpen=!path.relationsOpen;ogvPathRender();const again=dom.pathbar.querySelector(".osg-relations");if(again)again.focus()})
const find=osvButton("pf-button pf-button-primary osg-find","Find","osg-path",{disabled:!path.start||!path.end||!allowed.length})
find.addEventListener("click",()=>ogvPathFind())
const clear=osvButton("pf-button osg-path-clear","Clear","",{disabled:!path.start&&!path.end&&!path.result})
clear.addEventListener("click",()=>{path.start="";path.end="";path.result=null;path.index=0;path.armed="start";ogvRebuild();ogvPathRender();ogvQueue()})
const done=osvButton("pf-icon-button osg-path-done","","close",{"aria-label":"Close path finding",title:"Close path finding"})
done.addEventListener("click",()=>ogvPathToggle())
row.append(swap,hops,relations,find,clear,ogvElement("span","osv-spacer"),done)
bar.appendChild(row)
if(path.relationsOpen){
const picker=ogvElement("div","osg-relation-list","",{role:"group","aria-label":"Link types"})
const all=osvButton("pf-chip"+(allRelations?" is-on":""),"All","",{"aria-pressed":String(allRelations)})
all.addEventListener("click",()=>{path.excluded=new Set(allRelations?every:[]);path.result=null;ogvPathRender()})
picker.appendChild(all)
every.forEach((relation)=>{
const on=!path.excluded.has(relation)
const chip=osvButton("pf-chip"+(on?" is-on":""),ogcRelationLabel(relation),"",{"aria-pressed":String(on),"data-relation":relation})
chip.addEventListener("click",()=>{if(on)path.excluded.add(relation);else path.excluded.delete(relation);path.result=null;ogvPathRender();const again=dom.pathbar.querySelector('[data-relation="'+relation+'"]');if(again)again.focus()})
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
}else message.appendChild(ogvElement("span","osg-path-message",!path.start||!path.end?"Pick a start and an end. Click a slot, then click an item in the graph.":"Ready to search."))
bar.appendChild(message)
}
function ogvPathStep(step){
const result=ogv.path.result
if(!result||!result.paths.length)return
ogv.path.index=(ogv.path.index+step+result.paths.length)%result.paths.length
ogvRebuild()
ogvPathRender()
ogv.labelsDirty=true
ogvQueue()
ogvSay("Connection "+(ogv.path.index+1)+" of "+result.paths.length+": "+ogcPathText(ogvCurrentPath(),ogv.byId))
}
function ogvPathFind(){
const path=ogv.path
if(!ogv.graph||!path.start||!path.end)return false
const every=ogvPathRelations()
path.error=""
path.result=ogcPath(ogcFindPaths(ogv.graph,path.start,path.end,path.hops,ogcRelations(every.filter((relation)=>!path.excluded.has(relation)),every),ogv.settings.hideDerived!==true))
path.index=0
ogvRebuild()
ogvPathRender()
ogv.labelsDirty=true
ogvQueue()
ogvSay(path.result.message+(path.result.status==="found"?" "+ogcPathText(ogvCurrentPath(),ogv.byId):""))
return path.result.status==="found"
}
const LoyaOsintGraph={mount:ogvMount,refresh:ogvRefresh,unmount:ogvUnmount,state:ogv,fit:()=>ogvFit(true),findNext:ogvFindNext,findPath:ogvPathFind,setPath:ogvPathSet,togglePath:ogvPathToggle,toggleGroup:ogvToggleGroup,select:ogvSelect,tool:ogvTool,flush:ogvFlushPins,screenOf:(id)=>ogv.positions[id]?ogcToScreen(ogv.view,ogv.positions[id]):null}
if(typeof window!=="undefined"){
window.LoyaOsintGraph=LoyaOsintGraph
if(typeof LoyaOsintView!=="undefined")LoyaOsintView.registerPane("graph",{mount:ogvMount,refresh:ogvRefresh,unmount:ogvUnmount})
}
