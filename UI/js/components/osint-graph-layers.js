const OGL_DOT_FRAME=42
const OGL_DRAG_SLACK=5
const OGL_NOTE_MAX=1000
const OGL_RINGS=[90,170,260,360]
const ogl={layer:OLC_ALL,mode:"2d",plain:false,minimap:false,palette:false,paletteTab:"types",menu:false,query:"",visible:null,planes:null,base:null,baseFor:null,drag:null,dotTimer:0,note:null,demo:null,demoBusy:false,outside:null,thumbTimer:0}
function oglHas(method){return typeof bridgeResolve==="function"&&!!bridgeResolve("osint."+method)}
function oglToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function oglFocused(){return ogl.layer!==OLC_ALL&&ogl.mode==="2d"}
function oglWriteReason(){return typeof ogsWriteReason==="function"?ogsWriteReason():"The OSINT view is not ready"}
function oglCreateReason(){return typeof ogsCreateReason==="function"?ogsCreateReason():"Creating nodes from the graph is not available in this build"}
function oglMount(){
const dom=ogv.dom
if(!dom)return
dom.root.classList.add("is-studio2")
dom.library=ogvElement("aside","osb","",{"aria-label":"Library of folders and layers"})
dom.paletteToggle=osvButton("osb-add","Add","osg-node-add",{"aria-expanded":"false",title:"Node types and your data to drag onto the graph (B)"})
dom.switch=ogvElement("div","osl-switch","",{role:"group","aria-label":"View"})
dom.view2d=osvButton("osl-view","2D","osl-flat",{"data-view":"2d",title:"Flat graph"})
dom.view3d=osvButton("osl-view","3D","osl-stack",{"data-view":"3d",title:"Layers as stacked planes (3)"})
dom.more=osvButton("osl-view osl-more","Tools","dots",{"aria-haspopup":"menu","aria-expanded":"false",title:"Graph tools"})
dom.switch.append(dom.view2d,dom.view3d,ogvElement("i","osl-sep","",{"aria-hidden":"true"}),dom.more)
dom.palette=ogvElement("aside","osl-palette is-closed","",{"aria-label":"Node types"})
dom.planes=ogvElement("div","osl-planes is-hidden")
dom.ghost=ogvElement("div","osl-ghost is-hidden","",{"aria-hidden":"true"})
dom.stage.append(dom.planes,dom.library,dom.switch,dom.palette,dom.ghost)
dom.bar.classList.add("osl-menu")
dom.bar.setAttribute("aria-orientation","vertical")
;[["undo","Undo"],["redo","Redo"]].forEach((pair)=>{const button=dom.bar.querySelector('[data-tool="'+pair[0]+'"]');if(!button)return;const span=button.querySelector("span:not(.icon)")||button.appendChild(ogvElement("span",""));span.textContent=pair[1]})
dom.bar.append(ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),ogvToolButton("legend","Legend","info","Show or hide the legend"),ogvToolButton("minimap","Minimap","osl-minimap","Show or hide the overview map"),ogvToolButton("plain","Plain background","osl-backdrop","Turn the glow and the rings of the background off or on"),ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),ogvToolButton("filters","Filters","osint-filter","Filter by type, source, confidence and more"),ogvToolButton("list","List view","osint-table","The same items as a table, for reading with a screen reader"),ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),ogvToolButton("export-html","Export as HTML","download","One file that opens in any browser, with layers and the 3D view"),ogvToolButton("export-pdf","Export as PDF","download","The graph, one page per layer and the tables"))
dom.stage.classList.toggle("is-plain",ogl.plain)
dom.root.classList.toggle("has-minimap",ogl.minimap)
dom.paletteToggle.addEventListener("click",()=>oglPalette())
dom.switch.addEventListener("click",oglSwitchClick)
dom.bar.addEventListener("click",()=>oglMenu(false))
dom.palette.addEventListener("pointerdown",oglTileDown)
dom.palette.addEventListener("pointermove",oglTileMove)
dom.palette.addEventListener("pointerup",oglTileUp)
dom.palette.addEventListener("pointercancel",oglTileCancel)
dom.palette.addEventListener("keydown",oglTileKey)
dom.canvas.addEventListener("keydown",oglCanvasKey)
ogl.outside=(event)=>{if(ogl.menu&&ogv.dom&&!ogv.dom.bar.contains(event.target)&&!ogv.dom.more.contains(event.target))oglMenu(false)}
document.addEventListener("pointerdown",ogl.outside,true)
oglRenderPalette()
if(typeof ogbMount==="function")ogbMount()
oglRenderDeck()
oglDemoCheck()
}
function oglUnmount(){
if(typeof ogbUnmount==="function")ogbUnmount()
if(ogl.outside)document.removeEventListener("pointerdown",ogl.outside,true)
ogl.outside=null
clearTimeout(ogl.dotTimer);clearTimeout(ogl.thumbTimer)
ogl.dotTimer=0
oglFlat()
ogl.visible=null;ogl.base=null;ogl.baseFor=null;ogl.drag=null;ogl.note=null;ogl.menu=false;ogl.palette=false;ogl.paletteTab="types"
}
function oglFlat(){
if(ogl.planes){ogl.planes.destroy();ogl.planes=null}
ogl.mode="2d"
if(!ogv.dom||!ogv.dom.planes)return
ogv.dom.stage.classList.remove("is-3d")
ogv.dom.planes.classList.add("is-hidden")
}
function oglTargetChanged(){
ogl.layer=OLC_ALL;ogl.note=null;ogl.base=null;ogl.baseFor=null
if(typeof ogbTargetChanged==="function")ogbTargetChanged()
oglFlat()
}
function oglFilter(visible){
ogl.visible=visible
ogl.base=null
const counts=olcCounts(visible.edges)
if(ogl.layer!==OLC_ALL&&!counts.some((row)=>row.id===ogl.layer))ogl.layer=OLC_ALL
oglRenderDeck(counts)
if(ogl.planes)oglPlanesFeed()
return ogl.mode==="2d"?olcSplit(visible.nodes,visible.edges,ogl.layer):visible
}
function oglDecorate(shown){shown.nodes.forEach((node)=>{node.boost=olcBoost(node)})}
function oglBends(edges,bends){
if(edges.length>OLC_CURVE_EDGES)return
edges.forEach((edge)=>{if(!bends[edge.id])bends[edge.id]=olcBendFor(edge)*2.4})
}
function oglLayoutFor(){return oglFocused()?olcFocusLayout(ogv.shown.nodes,ogv.shown.edges,{aspect:ogvAspect(),root:ogv.graph?ogv.graph.root:""}):null}
function oglSetLayer(id){
const next=id===ogl.layer&&id!==OLC_ALL?OLC_ALL:id
if(next===ogl.layer)return
if(typeof ogbRoute==="function"&&ogbRoute(next))return
ogl.layer=next
ogl.note=null
if(typeof ogbLayerChanged==="function")ogbLayerChanged()
if(ogl.mode==="3d"){if(ogl.planes)ogl.planes.setLayers(next===OLC_ALL?[]:[next]);oglRenderDeck();ogvSyncBar();ogvSay(olcLayerInfo(next).label+" layer");return}
ogv.userMoved=false
ogv.edgeSelected=""
ogvRebuild()
ogvFit(false,false)
ogvSay(next===OLC_ALL?"Every layer":olcLayerInfo(next).label+" layer: "+olcLayerInfo(next).hint)
}
function oglRenderDeck(given){
if(!ogv.dom||!ogv.dom.library||typeof ogbCounts!=="function")return
ogbCounts(given||olcCounts(ogl.visible?ogl.visible.edges:[]))
}
function oglSwitchClick(event){
const view=event.target.closest("[data-view]")
if(view){oglSetMode(view.dataset.view);return}
if(event.target.closest(".osl-more"))oglMenu()
}
function oglMenu(force){
const dom=ogv.dom
if(!dom)return
ogl.menu=force===undefined?!ogl.menu:!!force
dom.bar.classList.toggle("is-open",ogl.menu)
dom.more.setAttribute("aria-expanded",String(ogl.menu))
dom.more.classList.toggle("is-on",ogl.menu)
if(ogl.menu){const first=dom.bar.querySelector("button:not(:disabled):not(.is-hidden)");if(first)first.focus()}
}
function oglPalette(force){
const dom=ogv.dom
if(!dom)return
ogl.palette=force===undefined?!ogl.palette:!!force
dom.palette.classList.toggle("is-closed",!ogl.palette)
dom.paletteToggle.setAttribute("aria-expanded",String(ogl.palette))
dom.paletteToggle.classList.toggle("is-on",ogl.palette)
if(ogl.palette){oglRenderPalette();const input=dom.palette.querySelector("input");if(input)input.focus()}
if(typeof ogbPaletteChanged==="function")ogbPaletteChanged()
}
function oglToolFirst(id){
if(ogl.mode!=="3d"||!ogl.planes)return false
if(id==="fit"){ogl.planes.reset();return true}
if(id==="zoom-in"){ogl.planes.zoom(1.25);return true}
if(id==="zoom-out"){ogl.planes.zoom(0.8);return true}
return false
}
function oglTool(id){
const dom=ogv.dom
if(!dom)return
if(id==="legend"){ogv.settings.legend=dom.legend.classList.contains("is-hidden");ogvRenderLegend();ogvSyncBar()}
else if(id==="minimap"){ogl.minimap=!ogl.minimap;dom.root.classList.toggle("has-minimap",ogl.minimap);ogvSyncBar();ogvQueue()}
else if(id==="plain"){ogl.plain=!ogl.plain;dom.stage.classList.toggle("is-plain",ogl.plain);ogvSyncBar();ogvQueue();ogvSay(ogl.plain?"Plain background":"Themed background")}
else if(id==="filters"){if(typeof osvRailToggle==="function")osvRailToggle(true)}
else if(id==="list"){if(typeof LoyaOsintView!=="undefined")LoyaOsintView.setMode("table")}
else if(id==="export-html")oglExportOpen("html")
else if(id==="export-pdf")oglExportOpen("pdf")
}
function oglSyncBar(set){
const dom=ogv.dom
if(!dom||!dom.view2d)return
const ready=!!ogv.graph
set("legend",{on:!dom.legend.classList.contains("is-hidden"),disabled:!ready})
set("minimap",{on:ogl.minimap,disabled:!ready})
set("plain",{on:ogl.plain})
set("export-html",{disabled:!ready||!oglHas("export_html")})
set("export-pdf",{disabled:!ready||!oglHas("export_pdf")})
;[dom.view2d,dom.view3d].forEach((button)=>{const on=button.dataset.view===ogl.mode;button.classList.toggle("is-on",on);button.setAttribute("aria-pressed",String(on));button.disabled=!ready})
dom.paletteToggle.disabled=!ready||ogl.mode==="3d"
dom.paletteToggle.title=ogl.mode==="3d"?"Switch to 2D to add nodes":oglCreateReason()||"Node types and your data to drag onto the graph (B)"
if(typeof ogbSyncBar==="function")ogbSyncBar()
if(ogl.mode==="3d"&&ogl.planes&&dom.zoomText)dom.zoomText.textContent=olcZoomText(ogl.planes.state.camera.zoom)
if(ogv.status||!ready||(ogv.context&&ogv.context.matches))return
const review=ogv.context&&ogv.context.view&&ogv.context.view.review?ogv.context.view.review:{}
const scene=ogl.mode==="3d"&&ogl.planes?ogl.planes.state.scene:null
dom.status.textContent=olcStatus({nodes:scene?new Set(scene.nodes.map((item)=>item.id)).size:ogv.shown.nodes.reduce((sum,node)=>sum+(node.cluster?node.count:1),0),links:scene?scene.edges.length:ogv.shown.edges.reduce((sum,edge)=>sum+(edge.count||1),0),held:Number(review.held)||0,unchecked:Number(review.unchecked)||0,layer:ogl.layer,capped:!!(scene&&scene.capped)})
}
function oglEscape(){
if(typeof ogbEscape==="function"&&ogbEscape())return true
if(ogl.drag){oglTileCancel();return true}
if(ogl.menu){oglMenu(false);if(ogv.dom)ogv.dom.more.focus();return true}
if(ogl.note){ogl.note=null;ogvEdgeCard();return true}
if(ogl.palette){oglPalette(false);if(ogv.dom)ogv.dom.paletteToggle.focus();return true}
return false
}
function oglCanvasKey(event){
if(event.ctrlKey||event.metaKey||event.altKey||event.defaultPrevented)return
const key=event.key
if(key==="b"||key==="B"){event.preventDefault();event.stopPropagation();oglPalette()}
else if(key==="3"){event.preventDefault();event.stopPropagation();oglSetMode("3d")}
else if(key==="["||key==="]"){
event.preventDefault();event.stopPropagation()
const ids=olcCounts(ogl.visible?ogl.visible.edges:[]).map((row)=>row.id)
const next=ids[(ids.indexOf(ogl.layer)+(key==="]"?1:-1)+ids.length)%ids.length]
if(next){ogl.layer=next===ogl.layer?OLC_ALL:ogl.layer;oglSetLayer(next)}
}
}
function oglInk(layer){return ogv.colors["layer-"+layer]||ogv.colors.edge}
function oglEdgeInk(edge){return edge.origin==="host"&&edge.admin?ogv.colors.danger:edge.origin==="cluster"?ogv.colors.edge:oglInk(olcLayerOf(edge))}
function oglBatchKey(edge){return edge.origin==="cluster"?"cluster":olcLayerOf(edge)+"|"+(olcDashed(edge)?"d":"s")+"|"+(edge.origin==="host"&&edge.admin?"a":edge.origin==="structural"?"f":"n")}
function oglBatchStyle(name){
const parts=name.split("|")
return {color:parts[2]==="a"?ogv.colors.danger:oglInk(parts[0]),width:parts[2]==="a"?2:parts[2]==="f"?1.1:1.5,dash:parts[1]==="d"?[5,5]:[],alpha:parts[2]==="f"?0.42:parts[1]==="d"?0.5:0.68}
}
function oglPillEdges(edges,scale){
if(scale<0.7||!edges.length)return []
if(edges.length<=OLC_PILL_EDGES&&(oglFocused()||scale>=1.45))return edges
return []
}
function oglDrawBackdrop(context2d,scale,quiet){
if(typeof ogbDrawRings==="function")ogbDrawRings(context2d,scale,quiet)
if(typeof ogkDrawBackdrop==="function"&&ogv.graph&&ogkDrawBackdrop(context2d,scale,quiet))return
if(ogl.plain||!ogv.graph)return
const id=ogv.selected&&ogv.positions[ogv.selected]?ogv.selected:ogv.graph.root
const point=ogv.positions[id]
if(!point)return
context2d.save()
context2d.strokeStyle=ogv.colors.glow||ogv.colors.accent
context2d.lineWidth=1/Math.min(1,Math.max(0.3,scale))
OGL_RINGS.forEach((radius,position)=>{context2d.globalAlpha=(0.13-position*0.028)*quiet;context2d.setLineDash(position%2?[3,7]:[]);context2d.beginPath();context2d.arc(point[0],point[1],radius,0,Math.PI*2);context2d.stroke()})
context2d.restore()
}
function oglDrawGlow(context2d,node,reach,color,alpha){
context2d.fillStyle=color
;[[2.25,0.045],[1.8,0.06],[1.42,0.08]].forEach((step)=>{context2d.globalAlpha=alpha*step[1];context2d.beginPath();context2d.arc(0,0,reach*step[0],0,Math.PI*2);context2d.fill()})
const soft=node.review||node.suggested||(node.sources&&node.sources.indexOf("ai")>=0)
context2d.globalAlpha=alpha*(soft?0.75:0.3)
context2d.strokeStyle=node.review?ogv.colors.warn:color
context2d.lineWidth=1
context2d.setLineDash(soft?[3,3.5]:[])
context2d.beginPath()
context2d.arc(0,0,reach+5.6,0,Math.PI*2)
context2d.stroke()
context2d.setLineDash([])
context2d.globalAlpha=alpha
}
function oglDrawBadge(context2d,node,reach,color){
const offset=reach*0.74
context2d.beginPath()
context2d.arc(offset,offset,6,0,Math.PI*2)
context2d.fillStyle=ogv.colors.panel
context2d.fill()
context2d.strokeStyle=color
context2d.lineWidth=1
context2d.stroke()
const tint=ogvTinted(node.type,color)
if(tint)context2d.drawImage(tint,offset-4,offset-4,8,8)
}
function oglSubOf(node){
if(node.cluster||node.root)return ""
if((node.network||node.missing)&&typeof ogbSubOf==="function")return ogbSubOf(node)
if(typeof ogsCardOf!=="function")return ""
const card=ogsCardOf(node)
return card.sub&&!card.toSort&&card.sub!==card.typeLabel&&card.sub!==node.text?card.sub:""
}
function oglDrawSub(context2d,node,textX,textY,strong){
const scale=ogv.view.scale
if(scale<0.82||node.cluster||(ogv.shown.nodes.length>OLC_SUB_NODES&&!strong))return
if(typeof ogs!=="undefined"&&ogs.carded&&ogs.carded.has(node.id))return
const held=context2d.font,alpha=context2d.globalAlpha
let line=textY+12
const sub=oglSubOf(node)
if(sub){
context2d.font="9.5px "+(ogv.mono||"monospace")
context2d.globalAlpha=alpha*0.82
const text=HostGraphLayout.labelText(sub,26)
context2d.strokeText(text,textX,line)
context2d.fillStyle=ogv.colors.dim
context2d.fillText(text,textX,line)
line+=12
}
if(oglFocused()){
const detail=olcDetailLine(node,ogv.shown.edges,ogv.byId,ogl.layer)
if(detail){
context2d.font="600 9.5px "+ogv.font
context2d.globalAlpha=alpha
const text=HostGraphLayout.labelText(detail,30)
context2d.strokeText(text,textX,line)
context2d.fillStyle=oglInk(ogl.layer)
context2d.fillText(text,textX,line)
}
}
context2d.font=held
context2d.globalAlpha=alpha
}
function oglMotion(){return !ogvReducedMotion()&&typeof document!=="undefined"&&!document.hidden&&!!ogv.dom&&ogv.dom.canvas.offsetParent!==null}
function oglDrawDots(context2d,litEdges,visibleEdges,positions,thin,pathing){
if(pathing||!oglMotion()||ogv.drag)return false
const webkit=typeof ogs!=="undefined"&&ogs.webkit
const list=litEdges.length?litEdges:(oglFocused()&&!webkit?visibleEdges:[])
if(!list.length||list.length>(webkit?24:OLC_DOT_EDGES))return false
const now=ogvNow()
context2d.save()
list.forEach((edge,position)=>{
const from=positions[edge.source],to=positions[edge.target]
if(!from||!to)return
const control=ogcControl(from,to,ogv.bends[edge.id]||0)
const spot=olcAlong(from,control,to,((now+position*397)%OLC_DOT_TIME)/OLC_DOT_TIME)
context2d.globalAlpha=0.95
context2d.fillStyle=oglEdgeInk(edge)
context2d.beginPath()
context2d.arc(spot[0],spot[1],2.6*thin,0,Math.PI*2)
context2d.fill()
})
context2d.restore()
return true
}
function oglDotsSoon(){
if(ogl.dotTimer)return
ogl.dotTimer=setTimeout(()=>{ogl.dotTimer=0;if(ogv.dom&&ogl.mode==="2d")ogvQueue()},OGL_DOT_FRAME)
}
function oglEdgeFind(id){return ogl.visible?ogl.visible.edges.find((edge)=>edge.id===id)||null:null}
function oglEdgeCard(box,edge){
if(edge.origin==="cluster")return
const layer=olcLayerOf(edge),info=olcLayerInfo(layer)
box.classList.add("osl-linkcard")
const chips=ogvElement("div","osl-link-chips")
const focus=osvButton("osl-link-layer osl-layer-"+layer,info.label+" layer","",{title:ogl.layer===layer?"Show every layer":"Show only the "+info.label+" layer"})
focus.insertBefore(ogvElement("i","osl-chip-plane","",{"aria-hidden":"true"}),focus.firstChild)
focus.addEventListener("click",()=>oglSetLayer(layer))
chips.appendChild(focus)
const write=oglWriteReason()
if(edge.suggested){
chips.appendChild(ogvElement("span","osl-link-ai","AI suggested",{title:"Drawn dashed until you accept it"}))
if(edge.linkId&&oglHas("link_accept")){
const accept=osvButton("pf-button osl-link-accept","Accept","check",{disabled:write?true:false,title:write||"Keep this link as your own"})
accept.addEventListener("click",()=>oglLinkCall("link_accept",edge,[],"Link accepted"))
chips.appendChild(accept)
}
}
box.appendChild(chips)
const editable=edge.origin==="stored"&&!!edge.linkId&&!edge.layerLink&&oglHas("link_note")
if(edge.layerLink)chips.appendChild(ogvElement("span","osl-link-ai","Layer link",{title:"This link lives only on this layer"}))
if(ogl.note&&ogl.note.id===edge.id&&editable){
const area=ogvElement("textarea","pf-input osl-link-area","",{maxlength:String(OGL_NOTE_MAX),rows:"3","aria-label":"Explanation of this link",placeholder:"How do you know these two are linked?"})
area.value=ogl.note.text
area.addEventListener("input",()=>{if(ogl.note)ogl.note.text=area.value})
area.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)){event.preventDefault();save.click()}})
const row=ogvElement("div","osl-link-actions")
const save=osvButton("pf-button pf-button-primary","Save","")
save.addEventListener("click",()=>{const text=area.value.trim();ogl.note=null;oglLinkCall("link_note",edge,[text],text?"Explanation saved":"Explanation removed")})
const cancel=osvButton("pf-button","Cancel","")
cancel.addEventListener("click",()=>{ogl.note=null;ogvEdgeCard()})
row.append(save,cancel)
box.append(area,row)
setTimeout(()=>{try{area.focus()}catch(_){}},0)
return
}
box.appendChild(ogvElement("p","osl-link-note"+(edge.note?"":" is-empty"),edge.note||(editable?"No explanation yet. Say how you know these two are linked.":"No explanation.")))
if(editable){
const explain=osvButton("pf-button osl-link-explain",edge.note?"Edit the explanation":"Explain the link","edit",{disabled:write?true:false,title:write||false})
explain.addEventListener("click",()=>{ogl.note={id:edge.id,text:edge.note||""};ogvEdgeCard()})
box.appendChild(explain)
}
}
function oglLinkCall(method,edge,extra,done){
const context=ogv.context
const reason=oglWriteReason()
if(reason){oglToast(reason,"error");return Promise.resolve(false)}
if(!context||!edge.linkId)return Promise.resolve(false)
return context.call(method,[{target_id:context.targetId,link_id:Number(edge.linkId),note:extra.length?extra[0]:undefined}].map((payload)=>{if(payload.note===undefined)delete payload.note;return payload})).then(()=>{ogvSay(done);return context.reload(true)}).then(()=>true).catch((error)=>{oglToast(oscErrorText(error,"The link could not be changed"),"error");return false})
}
function oglTypeCounts(){
const counts={}
if(ogv.graph)ogv.graph.nodes.forEach((node)=>{counts[node.type]=(counts[node.type]||0)+1})
return counts
}
function oglRenderPalette(){
const dom=ogv.dom
if(!dom||!dom.palette)return
const box=dom.palette
osvClear(box)
const head=ogvElement("div","osl-palette-head")
const close=osvButton("pf-icon-button osl-palette-close","","close",{"aria-label":"Close the node types",title:"Close"})
close.addEventListener("click",()=>{oglPalette(false);dom.paletteToggle.focus()})
head.append(ogvElement("strong","osl-palette-title","Add to the graph"),close)
const sources=oglHas("data_sources")&&typeof ogbRenderData==="function"
if(!sources)ogl.paletteTab="types"
const tabs=ogvElement("div","osl-palette-tabs"+(sources?"":" is-hidden"),"",{role:"tablist","aria-label":"What to add"})
;[["types","Node types"],["data","From your data"]].forEach((pair)=>{const on=ogl.paletteTab===pair[0];tabs.appendChild(osvButton("osl-palette-tab"+(on?" is-on":""),pair[1],"",{role:"tab","aria-selected":String(on),"data-tab":pair[0],tabindex:on?"0":"-1"}))})
const pickTab=(id,focus)=>{if(id===ogl.paletteTab)return;ogl.paletteTab=id;oglRenderPalette();if(focus){const again=dom.palette.querySelector('.osl-palette-tab.is-on');if(again)again.focus()}}
tabs.addEventListener("click",(event)=>{const tab=event.target.closest("[data-tab]");if(tab)pickTab(tab.dataset.tab,false)})
tabs.addEventListener("keydown",(event)=>{if(event.key!=="ArrowLeft"&&event.key!=="ArrowRight")return;event.preventDefault();event.stopPropagation();pickTab(ogl.paletteTab==="types"?"data":"types",true)})
if(ogl.paletteTab==="data"){box.append(head,tabs);ogbRenderData(box);return}
const search=ogvElement("div","pf-search osl-palette-search","",{role:"search"})
const input=ogvElement("input","","",{type:"text",placeholder:"Find a type...","aria-label":"Find a node type",autocomplete:"off",spellcheck:"false",maxlength:"40"})
input.value=ogl.query
search.append(osvIcon("search"),input)
const tiles=ogvElement("div","osl-tiles","",{role:"list"})
const fill=()=>{
osvClear(tiles)
const reason=oglCreateReason()
const list=olcPalette(typeof ogsNewTypes==="function"?ogsNewTypes():[],oglTypeCounts(),ogl.query)
list.forEach((item)=>{
const tile=ogvElement("button","osl-tile","",{type:"button",role:"listitem","data-key":item.key,"aria-disabled":reason?"true":"false",title:reason||"Drag onto the graph, or press Enter to add a "+item.label.toLowerCase()})
const plate=ogvElement("span","osl-tile-plate osg-ink-"+item.type)
plate.appendChild(osvIcon("osint-"+item.icon))
tile.append(plate,ogvElement("span","osl-tile-label",item.label),ogvElement("span","osl-tile-count",item.count?String(item.count):""))
tiles.appendChild(tile)
})
if(!list.length)tiles.appendChild(ogvElement("p","osl-palette-empty","No type matches."))
}
input.addEventListener("input",()=>{ogl.query=input.value;fill()})
fill()
box.append(head,tabs,search,tiles,ogvElement("p","osl-palette-hint","Drag a type onto the graph to create it there. Drop it on an item to create it already linked."))
}
function oglStagePoint(event){
const rect=ogv.dom.stage.getBoundingClientRect()
return [event.clientX-rect.left,event.clientY-rect.top]
}
function oglTileDown(event){
const tile=event.target.closest(".osl-tile")
if(!tile||event.button!==0)return
ogl.drag={key:tile.dataset.key,label:tile.querySelector(".osl-tile-label").textContent,pointer:event.pointerId,startX:event.clientX,startY:event.clientY,moved:false,tile}
try{tile.setPointerCapture(event.pointerId)}catch(_){}
}
function oglTileMove(event){
const drag=ogl.drag
if(!drag||drag.pointer!==event.pointerId)return
if(!drag.moved&&Math.abs(event.clientX-drag.startX)+Math.abs(event.clientY-drag.startY)<OGL_DRAG_SLACK)return
const dom=ogv.dom
if(!drag.moved){
if(oglCreateReason()){oglToast(oglCreateReason(),"error");oglTileCancel();return}
drag.moved=true
osvClear(dom.ghost)
dom.ghost.append(osvIcon("osint-"+ogsTypeInfo(drag.key).icon),ogvElement("span","",drag.label))
dom.ghost.classList.remove("is-hidden")
dom.stage.classList.add("is-dropping")
}
const point=oglStagePoint(event)
dom.ghost.style.setProperty("--osg-ghost-x",String(Math.round(point[0])))
dom.ghost.style.setProperty("--osg-ghost-y",String(Math.round(point[1])))
const hit=ogv.graph&&ogv.shown.nodes.length?ogvHit(point):{node:null}
const over=hit.node&&!hit.node.cluster?hit.node.id:""
dom.ghost.classList.toggle("is-linking",!!over)
if(over!==ogv.hover){ogv.hover=over;ogv.labelsDirty=true;ogvQueue()}
}
function oglTileUp(event){
const drag=ogl.drag
if(!drag||drag.pointer!==event.pointerId)return
const moved=drag.moved
const point=moved?oglStagePoint(event):null
oglTileCancel()
if(!moved){oglTilePlace(drag.key,null);return}
const inside=!ogv.dom.palette.contains(document.elementFromPoint(event.clientX,event.clientY))
oglTilePlace(drag.key,inside?point:false)
}
function oglTileCancel(){
const drag=ogl.drag
ogl.drag=null
if(!ogv.dom)return
if(drag&&drag.tile)try{drag.tile.releasePointerCapture(drag.pointer)}catch(_){}
ogv.dom.ghost.classList.add("is-hidden")
ogv.dom.stage.classList.remove("is-dropping")
if(ogv.hover){ogv.hover="";ogv.labelsDirty=true;ogvQueue()}
}
function oglTileKey(event){
const tile=event.target.closest?event.target.closest(".osl-tile"):null
if(!tile)return
if(event.key==="Enter"||event.key===" "){event.preventDefault();event.stopPropagation();oglTilePlace(tile.dataset.key,null);return}
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return
event.preventDefault()
const list=Array.from(ogv.dom.palette.querySelectorAll(".osl-tile")),position=list.indexOf(tile)
const next=list[(position+(event.key==="ArrowDown"?1:-1)+list.length)%list.length]
if(next)next.focus()
}
function oglTilePlace(key,point){
if(point===false)return false
const reason=oglCreateReason()
if(reason){oglToast(reason,"error");return false}
if(typeof ogsComposerOpen!=="function"||!ogv.graph)return false
const spot=point||[ogv.size.width/2,ogv.size.height/2]
const plan=olcDropPlan(key,spot,ogv.size,point&&ogv.shown.nodes.length?ogvHit(spot):null)
if(!plan){ogvSay("Drop the type on the graph");return false}
return ogsComposerOpen({point:plan.point,world:ogcToWorld(ogv.view,plan.point[0],plan.point[1]),source:plan.source,type:plan.type})
}
function oglBasePositions(){
if(!ogl.visible||!ogv.graph)return {}
if(ogl.base&&ogl.baseFor===ogl.visible)return ogl.base
const nodes=ogl.visible.nodes.filter((node)=>!node.cluster)
ogl.base=ogl.layer===OLC_ALL&&ogl.mode==="2d"&&!ogv.shown.clustered?Object.assign({},ogv.target):typeof ogoLayout==="function"&&!ogo.boxes?oocWithPins(ogoLayout(nodes,ogl.visible.edges.filter((edge)=>edge.origin!=="cluster"),""),ogv.pins).positions:ogcGroupLayout(nodes,{pins:ogv.pins,aspect:ogvAspect()}).positions
ogl.baseFor=ogl.visible
return ogl.base
}
function oglPlanesFeed(){
if(!ogl.planes||!ogl.visible)return
const edges=ogl.visible.edges.filter((edge)=>edge.origin!=="cluster")
const degree={}
edges.forEach((edge)=>{degree[edge.source]=(degree[edge.source]||0)+1;degree[edge.target]=(degree[edge.target]||0)+1})
ogl.base=null
const nodes=ogl.visible.nodes.filter((node)=>!node.cluster).map((node)=>{const entity=typeof ogsEntity==="function"?ogsEntity(node.id):null;return Object.assign({},node,{degree:degree[node.id]||0,completeness:entity&&typeof entity.completeness==="number"?entity.completeness:null,suggested:!!(node.sources&&node.sources.indexOf("ai")>=0)})})
ogl.planes.setData({nodes,edges,positions:oglBasePositions()})
ogl.planes.setLayers(ogl.layer===OLC_ALL?[]:[ogl.layer])
clearTimeout(ogl.thumbTimer)
ogl.thumbTimer=setTimeout(()=>{if(ogl.planes&&typeof ogs!=="undefined"&&Array.from(ogs.thumbs.values()).some((entry)=>entry.ready))ogl.planes.refresh()},1400)
}
function oglSetMode(mode){
const dom=ogv.dom
if(!dom||!ogv.graph||(mode!=="2d"&&mode!=="3d")||mode===ogl.mode)return
ogl.mode=mode
if(typeof ogbLayerChanged==="function")ogbLayerChanged()
dom.stage.classList.toggle("is-3d",mode==="3d")
dom.planes.classList.toggle("is-hidden",mode!=="3d")
ogvHideTip()
if(mode==="3d"){
oglPalette(false)
if(typeof ogsEscape==="function")while(ogsEscape()){}
ogvRebuild()
ogl.planes=LoyaOsintPlanes.create(dom.planes,{className:"osl-planes-svg",label:"Connection layers as stacked planes. Drag or use the arrow keys to turn them, plus and minus zoom, 0 resets, click a plane name to hide or show it.",glyph:(type)=>ogcKind(type).glyph,title:(node)=>node.text,sub:(node)=>oglSubOf(node),detail:(node,layer)=>olcDetailLine(node,ogl.visible?ogl.visible.edges:[],ogl.planes?new Map(ogl.planes.state.data.nodes.map((item)=>[item.id,item])):null,layer),photo:(node)=>{const image=typeof ogsThumbFor==="function"?ogsThumbFor(node):null;return image?image.src:""},motion:()=>!ogvReducedMotion(),dots:!(typeof ogs!=="undefined"&&ogs.webkit),onPick:oglPlanePick,onEdge:oglPlaneEdge,onLayer:(id,shown)=>ogvSay(olcLayerInfo(id).label+(shown?" plane shown":" plane hidden")),onRender:()=>{if(!ogv.status)ogvSyncBar()}})
oglPlanesFeed()
ogvSay("3D: every layer is a plane. Drag to turn, click a plane name to hide it.")
try{ogl.planes.element.focus()}catch(_){}
}else{
if(ogl.planes){ogl.planes.destroy();ogl.planes=null}
ogv.userMoved=false
ogvRebuild()
ogvFit(false,true)
try{dom.canvas.focus()}catch(_){}
}
ogvSyncBar()
}
function oglPlanePick(id,info){
const context=ogv.context
if(!id){if(typeof ogoClear==="function")ogoClear();if(context&&typeof context.closeDetail==="function")context.closeDetail();return}
if(typeof ogoPopOpen==="function"&&!(info&&info.open)){ogv.edgeSelected="";ogvEdgeCard();ogv.edgeLit="";if(ogv.byId.has(id)){ogv.selected=id;ogoPopOpen("node",id)}if(context&&typeof context.select==="function")try{context.select(id)}catch(_){}return}
if(typeof ogoClear==="function")ogoClear()
ogv.edgeSelected="";ogvEdgeCard()
if(ogv.byId.has(id))ogv.selected=id
if(context&&typeof context.select==="function")try{context.select(id)}catch(_){}
if(context&&typeof context.openDetail==="function")try{context.openDetail(id)}catch(_){}
}
function oglPlaneEdge(edge,info){
ogl.note=null
if(edge&&typeof ogoPopOpen==="function"&&!(info&&info.open)&&ogv.shown.edges.some((item)=>item.id===edge.id)){ogv.edgeSelected="";ogvEdgeCard();ogv.edgeLit=edge.id;ogoPopOpen("edge",edge.id);return}
if(typeof ogoClear==="function")ogoClear()
ogv.edgeSelected=edge?edge.id:""
ogvEdgeCard()
}
function oglExportOpen(kind){
const context=ogv.context
if(!context||!ogv.graph||typeof LoyaProfileCard==="undefined")return false
if(!oglHas("export_"+kind)){oglToast("This export is not available in this build","error");return false}
const body=ogvElement("div","osv-form osl-export")
body.appendChild(ogvElement("p","osv-form-text",kind==="html"?"One file that opens in any browser without a network: the graph with its layers, the 2D and 3D views and the explanation of every link.":"A PDF with the whole graph, one page per layer and the tables of nodes and links with their explanations."))
const option=(label,hint)=>{const row=ogvElement("label","osl-export-option");const box=ogvElement("input","","",{type:"checkbox"});const text=ogvElement("span","osl-export-text");text.append(ogvElement("strong","",label),ogvElement("span","",hint));row.append(box,text);body.appendChild(row);return box}
const photos=option("Include photos","Photos of people are added only together with personal data in full.")
const unmask=option("Personal data in full","Names, emails, phones and handles are masked unless you tick this. The export is written to the audit log.")
const warning=ogvElement("p","osv-form-error is-hidden","The file will hold personal data in clear text. Share it only inside the engagement.",{role:"alert"})
unmask.addEventListener("change",()=>warning.classList.toggle("is-hidden",!unmask.checked))
body.appendChild(warning)
LoyaProfileCard.open({title:kind==="html"?"Export the graph as HTML":"Export the graph as PDF",subtitle:context.view&&context.view.target?context.view.target.name:"",icon:"download",size:"sm",body,actions:[{id:"cancel",label:"Cancel"},{id:"export",label:"Export",kind:"primary"}],onAction:(id,opened)=>{
if(id!=="export"){opened.close("api");return}
opened.setBusy(true)
const positions={}
const base=oglBasePositions()
Object.keys(base).slice(0,5000).forEach((ref)=>{positions[ref]=[Math.round(base[ref][0]*10)/10,Math.round(base[ref][1]*10)/10]})
context.call("export_"+kind,[{target_id:context.targetId,include_photos:photos.checked,unmask:unmask.checked,positions,theme:document.documentElement.getAttribute("data-theme")==="light"?"light":"dark"}]).then((answer)=>{
opened.setBusy(false)
if(!answer)return
opened.close("api")
oglToast("Saved "+oscPlural(Number(answer.nodes)||0,"node")+" to "+oscText(answer.path),"success")
}).catch((error)=>{opened.setBusy(false);oglToast(oscErrorText(error,"The export failed"),"error")})
}})
return true
}
function oglDemoCheck(){
if(!oglHas("demo_status")||typeof bridgeCall!=="function")return Promise.resolve(null)
return bridgeCall("osint.demo_status",[]).then((answer)=>{ogl.demo=answer&&typeof answer==="object"?answer:null;return ogl.demo}).catch(()=>null)
}
function oglDemoItems(){
if(!oglHas("demo_create"))return []
return ogl.demo&&ogl.demo.exists?[{id:"demo-remove",label:"Remove the demo profile",icon:"trash",disabled:ogl.demoBusy}]:[{id:"demo-load",label:"Load demo data",icon:"osint-graph",disabled:ogl.demoBusy}]
}
function oglDemoRun(id){
if(ogl.demoBusy||typeof bridgeCall!=="function")return Promise.resolve(false)
const load=id==="demo-load"
const ask=load||typeof appConfirm!=="function"?Promise.resolve(true):appConfirm("Remove the demo profile Demo: Northwind Labs and everything in it?",{okLabel:"Remove",danger:true})
return Promise.resolve(ask).then((yes)=>{
if(!yes)return false
ogl.demoBusy=true
return bridgeCall(load?"osint.demo_create":"osint.demo_remove",[]).then((answer)=>{
ogl.demoBusy=false
ogl.demo={exists:load,target_id:load&&answer?answer.target_id:"",name:"Demo: Northwind Labs"}
oglToast(load?"Demo: Northwind Labs was added to Targets. It is fictional and you can remove it from More.":"The demo profile was removed","success")
document.dispatchEvent(new CustomEvent("loya:profiles-changed",{detail:{targetId:load&&answer?answer.target_id:"",created:load,demo:true}}))
if(load&&answer&&answer.target_id&&typeof profilesOpenForm==="function")profilesOpenForm(answer.target_id,{view:"osint"})
else if(!load&&typeof LoyaOsintView!=="undefined"&&LoyaOsintView.isMounted()&&LoyaOsintView.state.view&&/^Demo:/.test(LoyaOsintView.state.view.target.name)&&typeof goToPage==="function")goToPage("targets")
return true
}).catch((error)=>{ogl.demoBusy=false;oglToast(oscErrorText(error,load?"The demo could not be loaded":"The demo could not be removed"),"error");return false})
})
}
const LoyaOsintLayers={state:ogl,setLayer:oglSetLayer,setMode:oglSetMode,palette:oglPalette,menu:oglMenu,place:oglTilePlace,exportOpen:oglExportOpen,demoItems:oglDemoItems,demoRun:oglDemoRun,demoCheck:oglDemoCheck,focused:oglFocused,positions:oglBasePositions}
if(typeof window!=="undefined")window.LoyaOsintLayers=LoyaOsintLayers
