const HostGraph=(()=>{
const NS="http://www.w3.org/2000/svg"
const KINDS=[["host","Hosts"],["service","Services"],["credential","Credentials"],["finding","Findings"],["segment","Segments"],["domain","Domains"],["principal","AD objects"],["cluster","Clusters"]]
const KIND_NAMES={host:"Host",service:"Service",credential:"Credential",finding:"Finding",segment:"Segment",domain:"Domain",principal:"AD object",cluster:"Cluster of hosts"}
const EDGE_NAMES={has_service:["has service","service of"],affects:["affects","affected by"],found_on:["found on","holds"],works_on:["works on","accepts"],in_segment:["in segment","holds"],in_domain:["in domain","holds"],member_of:["member of","has member"],admin_to:["local admin on","has local admin"],has_session:["has a session of","has a session on"],controls:["has rights on","is controlled by"],logs_in_as:["is the account","has the credential"]}
const PATH_EDGES=["found_on","works_on","member_of","admin_to","has_session","controls","logs_in_as"]
const SEVERITY_OPTIONS=[["","All findings"],["critical","Critical only"],["high","High or worse"],["medium","Medium or worse"],["low","Low or worse"]]
const PALETTE_NAMES=["background","text","edge","host","service","credential","finding","segment","domain","cluster","owned","severity_critical","severity_high","severity_medium","severity_low","severity_info"]
const LIVE_LIMIT=800
const ALWAYS_LABEL_LIMIT=250
const FRAME_BUDGET=14
const NEAR_SHOWN=12
const GLYPH_NAMES=["host","service","credential","finding","segment","domain","cluster","owned","severity_critical","severity_high","severity_medium","severity_low","severity_info"]
const GLYPH_ZOOM=0.4
const PROBE_COLOR="#010203"
let counter=0
const targetCounts=new Map()
function esc(text){return HostGraphLayout.escapeXml(text)}
function call(method,args){return bridgeCall("graph."+method,args||[])}
function toast(message,isError){if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
function errorText(error,fallback){return error&&error.message?error.message:fallback}
function icon(name){return '<i class="icon hg-icon hg-icon-'+name+'" aria-hidden="true"></i>'}
function button(action,label,iconName,iconOnly,extra){return '<button type="button" class="hg-btn'+(iconOnly?" hg-btn-icon":"")+(extra?" "+extra:"")+'" data-hg-act="'+action+'" title="'+esc(label)+'"'+(iconOnly?' aria-label="'+esc(label)+'"':"")+">"+(iconName?icon(iconName):"")+(iconOnly?"":"<span>"+esc(label)+"</span>")+"</button>"}
function iconHref(uid,name){return "#"+HostGraphLayout.symbolId(uid+"-",name)}
function useTag(className,href,box){return '<use class="'+className+'" href="'+href+'" x="'+box.x+'" y="'+box.y+'" width="'+box.size+'" height="'+box.size+'"/>'}
function swatch(uid,kind){return '<svg class="hg-swatch hg-kind-'+kind+'" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false"><circle class="hg-shape" r="11"/>'+useTag("hg-glyph",iconHref(uid,HostGraphLayout.iconName(kind)),HostGraphLayout.glyphBox(11))+"</svg>"}
function ownedSwatch(uid){
const radius=9,mark=HostGraphLayout.ownedMark(radius)
return '<svg class="hg-swatch hg-swatch-owned hg-kind-host" viewBox="-15 -15 30 30" aria-hidden="true" focusable="false"><circle class="hg-ring-shape" r="'+HostGraphLayout.ringRadius(radius)+'"/><circle class="hg-shape" r="'+radius+'"/>'+useTag("hg-glyph",iconHref(uid,"host"),HostGraphLayout.glyphBox(radius))+'<circle class="hg-owned-dot" cx="'+mark.x+'" cy="'+mark.y+'" r="'+mark.radius+'"/>'+useTag("hg-owned-glyph",iconHref(uid,"owned"),mark.glyph)+"</svg>"
}
function plural(count,word){return count+" "+word+(count===1?"":"s")}
function nodeClass(node){
let name="hg-node hg-kind-"+node.kind
if(node.owned)name+=" is-owned"
if(node.kind==="finding")name+=" hg-sev-"+(node.severity||"info")
if((node.kind==="host"||node.kind==="cluster")&&node.severity)name+=" hg-has-"+node.severity
if(node.stale)name+=" is-stale"
return name
}
function svgElement(tag,attributes){
const element=document.createElementNS(NS,tag)
Object.keys(attributes).forEach((name)=>element.setAttribute(name,String(attributes[name])))
return element
}
function glyphElement(className,href,box){return svgElement("use",{class:className,href,x:box.x,y:box.y,width:box.size,height:box.size})}
function nodeElement(node,uid,position,spoken){
const group=svgElement("g",{class:nodeClass(node),id:uid+"-n"+position,role:"img","aria-label":spoken,"data-id":node.id})
const radius=HostGraphLayout.nodeRadius(node)
if(node.owned)group.appendChild(svgElement("circle",{class:"hg-ring-shape",r:HostGraphLayout.ringRadius(radius)}))
group.appendChild(svgElement("circle",{class:"hg-shape",r:Math.round(radius*100)/100}))
group.appendChild(glyphElement("hg-glyph",iconHref(uid,HostGraphLayout.iconName(node.kind)),HostGraphLayout.glyphBox(radius)))
if(node.owned){
const mark=HostGraphLayout.ownedMark(radius)
group.appendChild(svgElement("circle",{class:"hg-owned-dot",cx:mark.x,cy:mark.y,r:mark.radius}))
group.appendChild(glyphElement("hg-owned-glyph",iconHref(uid,"owned"),mark.glyph))
}
const label=svgElement("text",{class:"hg-label",y:Math.round(radius+13),"text-anchor":"middle"})
label.textContent=HostGraphLayout.labelText(node.label)
group.appendChild(label)
const title=svgElement("title",{})
title.textContent=[node.label,node.sub].filter(Boolean).join(" | ")
group.appendChild(title)
return {group,label}
}
function template(uid,scopeLabel){
const kinds=KINDS.map(([kind,label])=>'<label class="hg-kind"><input type="checkbox" data-hg-kind="'+kind+'" checked>'+swatch(uid,kind)+"<span>"+label+"</span></label>").join("")
const severities=SEVERITY_OPTIONS.map(([value,label])=>'<option value="'+value+'">'+esc(label)+"</option>").join("")
const legend=KINDS.map(([kind,label])=>'<li class="hg-legend-item">'+swatch(uid,kind)+"<span>"+esc(label)+"</span></li>").join("")
const lines='<li class="hg-legend-item"><span class="hg-line hg-line-found"></span><span>Found on</span></li><li class="hg-legend-item"><span class="hg-line hg-line-works"></span><span>Works on</span></li><li class="hg-legend-item"><span class="hg-line hg-line-works hg-line-admin"></span><span>Works on as admin (thick)</span></li><li class="hg-legend-item">'+ownedSwatch(uid)+"<span>Owned</span></li>"
return '<div class="hg-root" data-hg-root>'
+'<div class="hg-toolbar" role="toolbar" aria-label="Graph tools">'
+'<fieldset class="hg-kinds"><legend class="hg-sr">Kinds to show</legend>'+kinds+"</fieldset>"
+'<label class="hg-field"><span class="hg-sr">Findings to show</span><select class="hg-select" data-hg-severity>'+severities+"</select></label>"
+'<label class="hg-kind"><input type="checkbox" data-hg-services><span>Service nodes</span></label>'
+'<input type="search" class="hg-search" data-hg-search placeholder="Find a host, user or finding" aria-label="Find a node by name, address or user">'
+'<span class="hg-gap"></span>'
+'<div class="hg-group" role="group" aria-label="View">'+button("zoom-in","Zoom in","zoom-in",true)+button("zoom-out","Zoom out","zoom-out",true)+button("fit","Fit to view","maximize",true)+button("reset-layout","Reset pinned positions","restore",true)+button("reload","Build the graph again","refresh",true)+"</div>"
+'<div class="hg-group" role="group" aria-label="Export">'+button("export-svg","SVG","download")+button("export-png","PNG","image")+button("report","Add to report","report")+"</div>"
+"</div>"
+'<div class="hg-info" data-hg-info aria-live="polite"></div>'
+'<div class="hg-body">'
+'<div class="hg-stage" data-hg-stage tabindex="0" role="application" aria-roledescription="graph" aria-label="'+esc("Host and attack path graph"+(scopeLabel?" of "+scopeLabel:""))+'" aria-describedby="'+uid+'-help">'
+'<svg class="hg-svg" data-hg-svg xmlns="http://www.w3.org/2000/svg"><defs data-hg-defs>'+HostGraphLayout.symbolsMarkup(uid+"-")+'</defs><g class="hg-viewport" data-hg-viewport><g class="hg-edges" data-hg-edges></g><g class="hg-nodes" data-hg-nodes></g></g></svg>'
+'<div class="hg-overlay" data-hg-overlay>Loading the graph...</div>'
+'<p class="hg-sr" id="'+uid+'-help">Arrow keys move to the connected node in that direction, Enter opens the item, Escape clears the focus. Plus and minus zoom, 0 fits the graph, P pins or unpins the focused node.</p>'
+"</div>"
+'<aside class="hg-side" aria-label="Graph details">'
+'<section class="hg-card" data-hg-details aria-live="polite"><h3 class="hg-card-title">Details</h3><p class="hg-muted">Pick a node with a click, or focus the graph and use the arrow keys.</p></section>'
+'<section class="hg-card"><h3 class="hg-card-title">Attack paths</h3>'
+'<dl class="hg-ends"><dt>From</dt><dd><span data-hg-start>Anything we own</span> <button type="button" class="hg-link" data-hg-act="start-owned" hidden>Anything we own</button></dd><dt>To</dt><dd data-hg-end>Pick a host or credential, then Use as end</dd></dl>'
+button("find-paths","Find paths","search",false,"hg-btn-primary")
+'<div class="hg-path-list" data-hg-path-list></div></section>'
+'<section class="hg-card" data-hg-report hidden><h3 class="hg-card-title">Add to report as figure</h3>'
+'<label class="hg-form-row"><span>Title</span><input type="text" class="hg-input" data-hg-report-title maxlength="200"></label>'
+'<label class="hg-form-row"><span>Attach to finding</span><select class="hg-select" data-hg-report-finding></select></label>'
+'<div class="hg-form-actions">'+button("report-save","Save figure","save",false,"hg-btn-primary")+button("report-cancel","Cancel","",false)+"</div></section>"
+'<section class="hg-card"><h3 class="hg-card-title">Legend</h3><ul class="hg-legend" data-hg-legend>'+legend+'</ul><ul class="hg-legend hg-legend-lines">'+lines+"</ul></section>"
+"</aside></div>"
+'<div class="hg-sr" aria-live="polite" data-hg-live></div>'
+"</div>"
}
function openRef(ref){
if(!ref)return
const openers=typeof PALETTE_OPENERS!=="undefined"?PALETTE_OPENERS:null
if(!openers)return
try{
if(ref.kind==="record"&&openers.record)return Promise.resolve(openers.record({id:ref.target_id,section:ref.section})).catch(()=>{})
if(ref.kind==="target"&&openers.target)return Promise.resolve(openers.target({id:ref.id})).catch(()=>{})
if(ref.kind==="loot"&&openers.loot)return Promise.resolve(openers.loot({id:ref.id})).catch(()=>{})
if(ref.kind==="finding"&&openers.finding)return Promise.resolve(openers.finding({id:ref.id,report_id:ref.report_id})).catch(()=>{})
}catch(_){}
}
function speech(node,state){
const near=state.neighbours.get(node.id)
const parts=[KIND_NAMES[node.kind]||node.kind,node.label]
if(node.sub)parts.push(node.sub)
if(node.kind==="finding"&&node.severity)parts.push(node.severity+" severity")
if(node.owned)parts.push("owned")
parts.push(plural(near?near.size:0,"connection"))
return parts.join(", ")
}
function createView(container,context){
const uid="hg"+(++counter)
const state={uid,container,context:context||{},graph:null,layout:null,positions:{},byId:new Map(),nodeEls:new Map(),edgeEls:[],edgesByNode:new Map(),neighbours:new Map(),clusterOf:new Map(),filters:{kinds:new Set(KINDS.map((item)=>item[0])),minSeverity:""},servicesShown:false,expand:[],transform:{x:0,y:0,scale:1},userMoved:false,focus:null,pathStart:"",pathEnd:"",paths:[],activePath:-1,frame:0,saveTimer:0,searchTimer:0,pins:{},drag:null,destroyed:false,loading:false,labelFrame:0,labelKey:"",labelMode:"none",labelSize:11,labelEls:new Map(),labelWidths:new Map(),labelDrawn:new Map(),labelPlacement:{},hover:null,measure:undefined,glyphFrame:0}
container.innerHTML=template(uid,state.context.project_name||"")
const root=container.querySelector("[data-hg-root]")
const stage=root.querySelector("[data-hg-stage]"),svg=root.querySelector("[data-hg-svg]"),viewport=root.querySelector("[data-hg-viewport]")
const edgeLayer=root.querySelector("[data-hg-edges]"),nodeLayer=root.querySelector("[data-hg-nodes]")
const overlay=root.querySelector("[data-hg-overlay]"),info=root.querySelector("[data-hg-info]"),details=root.querySelector("[data-hg-details]"),live=root.querySelector("[data-hg-live]")
const pathList=root.querySelector("[data-hg-path-list]"),reportCard=root.querySelector("[data-hg-report]")
function scope(){
const wanted={workspace_id:String(state.context.workspace_id||""),project_uid:String(state.context.project_uid||""),collapse:!state.servicesShown,expand:state.expand.slice()}
if(state.context.target_id)wanted.target_id=String(state.context.target_id)
return wanted
}
function say(text){live.textContent="";live.textContent=text}
function showOverlay(text){overlay.textContent=text;overlay.hidden=!text}
function applyTransform(){
const t=state.transform
viewport.setAttribute("transform","translate("+t.x.toFixed(2)+" "+t.y.toFixed(2)+") scale("+t.scale.toFixed(4)+")")
const count=state.graph?state.graph.nodes.length:0
const labelsAll=(count<=ALWAYS_LABEL_LIMIT&&t.scale>=0.85)||t.scale>=1.4
const labelsHosts=(count<=ALWAYS_LABEL_LIMIT&&t.scale>=0.45)||t.scale>=0.75
state.labelSize=Number((11/Math.max(0.6,Math.min(1.6,t.scale))).toFixed(2))
state.labelMode=labelsAll?"all":labelsHosts?"hosts":"none"
svg.style.setProperty("--hg-label-size",state.labelSize.toFixed(2)+"px")
svg.classList.toggle("hg-labels-all",labelsAll)
svg.classList.toggle("hg-labels-hosts",labelsHosts)
svg.classList.toggle("hg-glyphs-off",t.scale<GLYPH_ZOOM)
const labelKey=state.labelSize+"|"+state.labelMode
if(labelKey!==state.labelKey){state.labelKey=labelKey;refreshLabels()}
}
function refreshLabels(){
if(state.labelFrame||state.destroyed)return
state.labelFrame=requestAnimationFrame(()=>{state.labelFrame=0;layoutLabels()})
}
function measureContext(){
if(state.measure!==undefined)return state.measure
let context2d=null
try{context2d=document.createElement("canvas").getContext("2d");if(context2d)context2d.font="11px "+(getComputedStyle(svg).fontFamily||"sans-serif")}catch(_){context2d=null}
state.measure=context2d
return context2d
}
function labelWidth(id){
if(state.labelWidths.has(id))return state.labelWidths.get(id)
const text=state.labelEls.get(id)?state.labelEls.get(id).textContent:""
const context2d=measureContext()
let width=0
try{width=context2d?context2d.measureText(text).width:0}catch(_){width=0}
if(!(width>0))width=HostGraphLayout.estimateTextWidth(text,11)
state.labelWidths.set(id,width)
return width
}
function shownByMode(node){return state.labelMode==="all"||(state.labelMode==="hosts"&&(node.kind==="host"||node.kind==="cluster"))}
function layoutLabels(){
if(!state.graph||state.destroyed)return
const size=state.labelSize||11,ratio=size/11
const forced=[state.focus,state.hover].filter(Boolean)
const items=[],obstacles=[]
state.nodeEls.forEach((element,id)=>{
if(element.classList.contains("is-hidden"))return
const node=state.byId.get(id),point=state.positions[id]
if(!node||!point)return
const radius=HostGraphLayout.labelRadius(node)
obstacles.push({id,x:point[0],y:point[1],radius})
const boosted=element.classList.contains("is-near")||element.classList.contains("is-path")
if(!boosted&&forced.indexOf(id)<0&&!shownByMode(node))return
items.push({id,x:point[0],y:point[1],radius,width:labelWidth(id)*ratio,priority:HostGraphLayout.labelPriority(node)-(boosted?100:0)})
})
const placed=HostGraphLayout.placeLabels(items,{fontSize:size,forced,obstacles})
state.labelPlacement=placed
state.labelEls.forEach((label,id)=>{
let spot=placed[id]
if(!spot){const node=state.byId.get(id);spot={hidden:false,anchor:"middle",x:0,y:HostGraphLayout.labelRadius(node)+size*0.27+size*0.92}}
const drawn=spot.x.toFixed(1)+"|"+spot.y.toFixed(1)+"|"+spot.anchor+"|"+(spot.hidden?1:0)
if(state.labelDrawn.get(id)===drawn)return
state.labelDrawn.set(id,drawn)
label.setAttribute("x",spot.x.toFixed(1))
label.setAttribute("y",spot.y.toFixed(1))
label.setAttribute("text-anchor",spot.anchor)
state.nodeEls.get(id).classList.toggle("is-label-hidden",!!spot.hidden)
})
}
function onHover(event){
const element=event.target&&event.target.closest?event.target.closest(".hg-node"):null
const id=element?element.getAttribute("data-id"):null
if(id&&id===state.hover)return
const spot=id?state.labelPlacement[id]:null
const wanted=id&&(!spot||spot.hidden)?id:null
if(wanted===state.hover)return
state.hover=wanted
refreshLabels()
}
function onLeave(){if(state.hover){state.hover=null;refreshLabels()}}
function size(){const box=stage.getBoundingClientRect();return {width:Math.max(200,box.width),height:Math.max(200,box.height)}}
function visibleIds(){return Array.from(state.nodeEls.keys()).filter((id)=>!state.nodeEls.get(id).classList.contains("is-hidden"))}
function fitView(){
const ids=visibleIds()
if(!ids.length)return
const box=HostGraphLayout.bounds(state.positions,ids),area=size()
state.transform=HostGraphLayout.fit(box,area.width,area.height,50)
applyTransform()
}
function zoomAt(pointX,pointY,factor){
const t=state.transform
const scale=Math.max(0.05,Math.min(6,t.scale*factor))
const ratio=scale/t.scale
state.transform={scale,x:pointX-(pointX-t.x)*ratio,y:pointY-(pointY-t.y)*ratio}
state.userMoved=true
applyTransform()
}
function zoomCentre(factor){const area=size();zoomAt(area.width/2,area.height/2,factor)}
function centreOn(id){
const point=state.positions[id]
if(!point)return
const area=size(),t=state.transform
const screenX=point[0]*t.scale+t.x,screenY=point[1]*t.scale+t.y
if(screenX>40&&screenX<area.width-40&&screenY>40&&screenY<area.height-40)return
state.transform={scale:t.scale,x:area.width/2-point[0]*t.scale,y:area.height/2-point[1]*t.scale}
applyTransform()
}
function placeNode(id){
const element=state.nodeEls.get(id),point=state.positions[id]
if(element&&point)element.setAttribute("transform","translate("+point[0].toFixed(1)+" "+point[1].toFixed(1)+")")
}
function placeEdge(item){
const from=state.positions[item.edge.source],to=state.positions[item.edge.target]
if(!from||!to)return
item.element.setAttribute("x1",from[0].toFixed(1));item.element.setAttribute("y1",from[1].toFixed(1))
item.element.setAttribute("x2",to[0].toFixed(1));item.element.setAttribute("y2",to[1].toFixed(1))
}
function placeAll(){state.nodeEls.forEach((_element,id)=>placeNode(id));state.edgeEls.forEach(placeEdge);refreshLabels()}
function placeAround(id){placeNode(id);(state.edgesByNode.get(id)||[]).forEach((position)=>placeEdge(state.edgeEls[position]));refreshLabels()}
function drawGraph(){
paintGlyphs()
nodeLayer.textContent="";edgeLayer.textContent=""
state.nodeEls=new Map();state.edgeEls=[];state.edgesByNode=new Map();state.byId=new Map();state.clusterOf=new Map()
state.labelEls=new Map();state.labelWidths=new Map();state.labelDrawn=new Map();state.labelPlacement={};state.hover=null
const graph=state.graph
state.neighbours=HostGraphLayout.neighbours(graph.edges)
graph.nodes.forEach((node)=>{
state.byId.set(node.id,node)
if(node.kind==="cluster")(node.members||[]).forEach((member)=>state.clusterOf.set(member,node.id))
})
const edgeFragment=document.createDocumentFragment()
graph.edges.forEach((edge)=>{
const line=document.createElementNS(NS,"line")
line.setAttribute("class","hg-edge hg-edge-"+edge.kind+(edge.admin?" is-admin":""))
const position=state.edgeEls.length
state.edgeEls.push({edge,element:line})
;[edge.source,edge.target].forEach((id)=>{if(!state.edgesByNode.has(id))state.edgesByNode.set(id,[]);state.edgesByNode.get(id).push(position)})
edgeFragment.appendChild(line)
})
const nodeFragment=document.createDocumentFragment()
graph.nodes.forEach((node,position)=>{
const {group,label}=nodeElement(node,uid,position,speech(node,state))
state.labelEls.set(node.id,label)
state.nodeEls.set(node.id,group)
nodeFragment.appendChild(group)
})
edgeLayer.appendChild(edgeFragment)
nodeLayer.appendChild(nodeFragment)
applyFilters(false)
}
function applyFilters(announce){
if(!state.graph)return
const shown=HostGraphLayout.visible(state.graph,state.filters)
const ids=new Set(shown.nodes.map((node)=>node.id))
state.nodeEls.forEach((element,id)=>element.classList.toggle("is-hidden",!ids.has(id)))
state.edgeEls.forEach((item)=>item.element.classList.toggle("is-hidden",!(ids.has(item.edge.source)&&ids.has(item.edge.target))))
if(state.focus&&!ids.has(state.focus))setFocus(null)
refreshLabels()
if(announce)say(plural(ids.size,"node")+" shown")
}
function infoText(){
const graph=state.graph
if(!graph)return ""
const counts=graph.counts||{}
const parts=[]
;[["cluster","cluster"],["host","host"],["service","service"],["credential","credential"],["finding","finding"],["segment","segment"],["domain","domain"]].forEach(([kind,word])=>{if(counts[kind])parts.push(plural(counts[kind],word))})
let text=parts.length?parts.join(", "):"Nothing to draw yet"
if((graph.owned||[]).length)text+=". "+plural(graph.owned.length,"host")+" owned"
if(graph.clustered)text+=". Hosts are grouped by /24 because the graph has more than "+graph.limits.cluster_threshold+" nodes: focus a cluster and press Enter to open it up"
if(graph.truncated){const left=Object.keys(graph.dropped||{}).map((kind)=>plural(graph.dropped[kind],kind)).join(", ");text+=". Showing the first "+graph.limits.max_nodes+" nodes, left out: "+left}
if(state.context.target_id&&parts.length)text+=". Only this target and what it connects to directly"
return text+"."
}
function startLayout(){
if(state.frame)cancelAnimationFrame(state.frame)
const graph=state.graph
state.layout=HostGraphLayout.create(graph.nodes,graph.edges,{pinned:state.pins})
state.positions=state.layout.positions()
const liveDraw=graph.nodes.length<=LIVE_LIMIT
const drawEvery=graph.nodes.length>300?3:1
let fittedEarly=false,frames=0
if(liveDraw){placeAll();if(!state.userMoved)fitView()}
const tick=()=>{
state.frame=0
if(state.destroyed||!state.layout)return
const started=performance.now()
let finished=state.layout.finished
while(!finished&&performance.now()-started<FRAME_BUDGET)finished=state.layout.step(1)
state.positions=state.layout.positions()
frames++
if((liveDraw&&frames%drawEvery===0)||finished)placeAll()
if(!liveDraw&&!finished)showOverlay("Arranging "+plural(graph.nodes.length,"node")+": "+Math.round(state.layout.done/Math.max(1,state.layout.total)*100)+"%")
if(liveDraw&&!fittedEarly&&!state.userMoved&&state.layout.done>=Math.min(state.layout.total,40)){fittedEarly=true;fitView()}
if(finished){
showOverlay("")
if(!state.userMoved)fitView()
if(state.focus)centreOn(state.focus)
return
}
state.frame=requestAnimationFrame(tick)
}
state.frame=requestAnimationFrame(tick)
}
function load(){
if(state.loading)return
state.loading=true
showOverlay("Loading the graph...")
const pinsReady=Object.keys(state.pins).length?Promise.resolve(null):call("layout_get",[scope()]).then((result)=>{state.pins=result&&result.pins&&typeof result.pins==="object"?result.pins:{}}).catch(()=>{})
return pinsReady.then(()=>call("build",[scope()])).then((graph)=>{
state.loading=false
if(state.destroyed)return
state.graph=graph&&Array.isArray(graph.nodes)?graph:{nodes:[],edges:[],counts:{},owned:[],limits:{}}
info.textContent=infoText()
drawGraph()
renderReportFindings()
if(state.context.target_id){targetCounts.set(String(state.context.target_id),state.graph.nodes.length);if(typeof state.context.refreshCounts==="function")state.context.refreshCounts()}
if(!state.graph.nodes.length){showOverlay(state.context.target_id?"Nothing to draw for this target yet: add hosts, ports, findings or Loot to this profile.":"Nothing to draw yet: add hosts, ports, findings or Loot to the profiles"+(state.context.project_uid?" linked to this project.":" of this workspace."));return}
if(state.focus&&!state.byId.has(state.focus))state.focus=null
startLayout()
if(state.focus)setFocus(state.focus,false)
}).catch((error)=>{
state.loading=false
if(state.destroyed)return
showOverlay(errorText(error,"The graph could not be built"))
})
}
function connections(id){
const out=[]
;(state.edgesByNode.get(id)||[]).forEach((position)=>{
const edge=state.edgeEls[position].edge
const outgoing=edge.source===id
const other=state.byId.get(outgoing?edge.target:edge.source)
if(!other)return
const words=EDGE_NAMES[edge.kind]||[edge.kind,edge.kind]
let text=outgoing?words[0]:words[1]
if(edge.kind==="works_on"&&edge.admin)text+=" as admin"
out.push({node:other,text,edge})
})
return out
}
function row(label,value){return value?'<div class="hg-row"><span class="hg-row-label">'+esc(label)+'</span><span class="hg-row-value">'+esc(value)+"</span></div>":""}
function renderDetails(){
const node=state.focus?state.byId.get(state.focus):null
if(!node){details.innerHTML='<h3 class="hg-card-title">Details</h3><p class="hg-muted">Pick a node with a click, or focus the graph and use the arrow keys.</p>';return}
let body='<h3 class="hg-card-title">'+esc(KIND_NAMES[node.kind]||node.kind)+'</h3><div class="hg-detail-head">'+swatch(uid,node.kind)+'<strong class="hg-detail-name">'+esc(node.label)+"</strong></div>"
if(node.owned)body+='<span class="hg-badge hg-badge-owned">Owned'+(node.admin?", admin login":"")+"</span>"
if(node.kind==="finding")body+='<span class="hg-badge hg-sev-badge hg-sev-'+esc(node.severity||"info")+'">'+esc(node.severity||"info")+"</span>"
if(node.sub)body+='<p class="hg-muted hg-sub">'+esc(node.sub)+"</p>"
if(node.kind==="host"){
body+=row("Addresses",(node.ips||[]).join(", "))+row("Names",(node.names||[]).join(", "))+row("System",node.os)+row("Status",node.status)+row("Profiles",(node.profiles||[]).map((item)=>item.name).join(", "))
if(node.services&&node.services.length)body+='<div class="hg-row-label">Services ('+node.service_count+')</div><ul class="hg-services">'+node.services.map((item)=>"<li><code>"+esc(item.port+"/"+item.protocol)+"</code> "+esc([item.service,item.product].filter(Boolean).join(", "))+(item.stale?' <span class="hg-muted">(stale)</span>':"")+"</li>").join("")+"</ul>"
}
if(node.kind==="credential")body+=row("Kind",node.kind_label)+row("Hash type",node.hash_type)+row("Saved on",node.profile)+row("Verified",node.verified?"Yes":"")
if(node.kind==="finding")body+=row("Status",node.status)
if(node.kind==="principal")body+=row("Logon name",node.account)+row("SID",node.sid)+row("Saved on",node.profile)+row("Members",node.folded_members?String(node.folded_members)+" (folded)":"")
if(node.kind==="cluster")body+=row("Hosts",String(node.count))+row("Owned",node.owned_count?String(node.owned_count):"")+row("Findings",node.finding_count?String(node.finding_count):"")
if(node.kind==="segment")body+=row("Ranges",(node.cidrs||[]).join(", "))
const near=connections(node.id)
if(near.length){
body+='<div class="hg-row-label">Connections ('+near.length+')</div><ul class="hg-near">'+near.slice(0,NEAR_SHOWN).map((item)=>'<li><span class="hg-muted">'+esc(item.text)+'</span> <button type="button" class="hg-link" data-hg-go="'+esc(item.node.id)+'">'+esc(item.node.label)+"</button></li>").join("")+"</ul>"
if(near.length>NEAR_SHOWN)body+='<p class="hg-muted">and '+(near.length-NEAR_SHOWN)+" more</p>"
}
const actions=[]
if(node.kind==="cluster")actions.push(button("expand","Open up this cluster","expand"))
else if(node.ref||node.kind==="service")actions.push(button("open","Open","eye"))
actions.push(button("pin",state.layout&&state.layout.isPinned(node.id)?"Unpin":"Pin","pin"))
if(node.kind==="host"||node.kind==="credential"||node.kind==="principal"){actions.push(button("use-start","Use as start","",false));actions.push(button("use-end","Use as end","",false))}
body+='<div class="hg-actions">'+actions.join("")+"</div>"
details.innerHTML=body
}
function setFocus(id,announce){
if(state.focus&&state.nodeEls.get(state.focus))state.nodeEls.get(state.focus).classList.remove("is-focus")
state.nodeEls.forEach((element)=>element.classList.remove("is-near"))
state.edgeEls.forEach((item)=>item.element.classList.remove("is-near"))
state.focus=id&&state.byId.has(id)?id:null
svg.classList.toggle("hg-focusing",!!state.focus&&state.activePath<0)
if(state.focus){
const element=state.nodeEls.get(state.focus)
element.classList.add("is-focus")
;(state.edgesByNode.get(state.focus)||[]).forEach((position)=>state.edgeEls[position].element.classList.add("is-near"))
;(state.neighbours.get(state.focus)||new Set()).forEach((other)=>{const near=state.nodeEls.get(other);if(near)near.classList.add("is-near")})
stage.setAttribute("aria-activedescendant",element.id)
centreOn(state.focus)
if(announce!==false)say(speech(state.byId.get(state.focus),state))
}else stage.removeAttribute("aria-activedescendant")
refreshLabels()
renderDetails()
}
function firstNode(){
const ids=visibleIds()
const owned=ids.find((id)=>state.byId.get(id).owned)
return owned||ids.find((id)=>{const kind=state.byId.get(id).kind;return kind==="host"||kind==="cluster"})||ids[0]||null
}
function move(direction){
if(!state.focus){setFocus(firstNode());return}
const shown=new Set(visibleIds())
const near=Array.from(state.neighbours.get(state.focus)||[]).filter((id)=>shown.has(id))
const next=HostGraphLayout.pick(state.focus,direction,state.positions,near)||HostGraphLayout.pick(state.focus,direction,state.positions,shown)
if(next)setFocus(next)
else say("Nothing further "+({left:"to the left",right:"to the right",up:"up",down:"down"}[direction]))
}
function openNode(node){
if(!node)return
if(node.kind==="cluster"){expandCluster(node.id);return}
if(node.kind==="service"){openNode(state.byId.get(node.host));return}
openRef(node.ref)
}
function expandCluster(id){
if(state.expand.indexOf(id)<0)state.expand.push(id)
const node=state.byId.get(id)
state.focus=node&&node.members&&node.members.length?node.members[0]:null
say("Opening "+(node?node.label:"the cluster"))
load()
}
function togglePin(id){
if(!state.layout||!id)return
const pinned=state.layout.isPinned(id)
const point=state.positions[id]
if(!point)return
state.layout.setPosition(id,point[0],point[1],!pinned)
if(pinned)delete state.pins[id];else state.pins[id]=[Math.round(point[0]*10)/10,Math.round(point[1]*10)/10]
savePins()
say(pinned?"Unpinned":"Pinned")
renderDetails()
}
function savePins(){
clearTimeout(state.saveTimer)
state.saveTimer=setTimeout(()=>{call("layout_save",[scope(),state.pins]).then((result)=>{if(result&&result.saved===false&&!state.pinNotice){state.pinNotice=true;toast(result.message||"Pinned positions are kept for this session only")}}).catch(()=>{})},600)
}
function resetLayout(){
state.pins={}
savePins()
state.userMoved=false
if(state.graph&&state.graph.nodes.length)startLayout()
say("Pinned positions cleared")
}
function pathEndLabel(id){const node=state.byId.get(id);return node?node.label:id}
function renderEnds(){
root.querySelector("[data-hg-start]").textContent=state.pathStart?pathEndLabel(state.pathStart):"Anything we own"
root.querySelector('[data-hg-act="start-owned"]').hidden=!state.pathStart
root.querySelector("[data-hg-end]").textContent=state.pathEnd?pathEndLabel(state.pathEnd):"Pick a host or credential, then Use as end"
}
function shownId(id){return state.byId.has(id)?id:state.clusterOf.get(id)||null}
function highlightPath(position){
state.nodeEls.forEach((element)=>element.classList.remove("is-path"))
state.edgeEls.forEach((item)=>item.element.classList.remove("is-path"))
state.activePath=position
const path=state.paths[position]
svg.classList.toggle("hg-pathing",!!path)
svg.classList.toggle("hg-focusing",!path&&!!state.focus)
pathList.querySelectorAll("[data-hg-path]").forEach((element)=>element.classList.toggle("is-active",Number(element.getAttribute("data-hg-path"))===position))
refreshLabels()
if(!path)return
const ids=path.nodes.map(shownId)
ids.forEach((id)=>{if(id&&state.nodeEls.get(id))state.nodeEls.get(id).classList.add("is-path")})
const pairs=new Set()
for(let index=1;index<ids.length;index++)if(ids[index-1]&&ids[index]){pairs.add(ids[index-1]+"|"+ids[index]);pairs.add(ids[index]+"|"+ids[index-1])}
state.edgeEls.forEach((item)=>{if(pairs.has(item.edge.source+"|"+item.edge.target)&&PATH_EDGES.indexOf(item.edge.kind)>=0)item.element.classList.add("is-path")})
if(ids[0])centreOn(ids[0])
say("Path "+(position+1)+": "+path.text)
}
function renderPaths(result){
const paths=result&&result.paths||[]
state.paths=paths
if(!paths.length){pathList.innerHTML='<p class="hg-muted">'+esc(result&&result.message||"No path found.")+"</p>";highlightPath(-1);return}
pathList.innerHTML='<p class="hg-muted">'+plural(paths.length,"shortest path")+" from "+esc(result.start.label)+" to "+esc(result.end.label)+"</p>"+paths.map((path,position)=>'<div class="hg-path" data-hg-path="'+position+'"><button type="button" class="hg-btn hg-path-show" data-hg-act="show-path" data-hg-index="'+position+'">Show path '+(position+1)+" ("+plural(path.length,"step")+')</button><ol class="hg-steps">'+path.steps.map((step)=>'<li class="hg-step hg-step-'+esc(step.kind)+'">'+esc(step.text)+"</li>").join("")+"</ol></div>").join("")
highlightPath(0)
}
function findPaths(){
if(!state.pathEnd){toast("Pick a host or credential and choose Use as end first",true);return}
pathList.innerHTML='<p class="hg-muted">Looking for paths...</p>'
call("paths",[scope(),state.pathStart||"owned",state.pathEnd,5]).then(renderPaths).catch((error)=>{pathList.innerHTML='<p class="hg-muted">'+esc(errorText(error,"No path found."))+"</p>";highlightPath(-1)})
}
function palette(){
const style=getComputedStyle(root)
const out={}
PALETTE_NAMES.forEach((name)=>{out[name]=normalColor(style.getPropertyValue("--hg-"+name.replace(/_/g,"-")).trim())})
return out
}
function normalColor(value){
const context2d=measureContext()
if(!context2d||!value)return value
try{
context2d.fillStyle=PROBE_COLOR
context2d.fillStyle=value
const normal=String(context2d.fillStyle)
return normal===PROBE_COLOR&&value.toLowerCase()!==PROBE_COLOR?value:normal
}catch(_){return value}
}
function paintGlyphs(){
if(state.destroyed)return
const colours=palette()
GLYPH_NAMES.forEach((name)=>root.style.setProperty("--hg-on-"+name.replace(/_/g,"-"),HostGraphLayout.contrastColor(colours[name])))
}
function queueGlyphs(){
if(state.glyphFrame||state.destroyed)return
state.glyphFrame=requestAnimationFrame(()=>{state.glyphFrame=0;paintGlyphs()})
}
function exportText(){
const shown=HostGraphLayout.visible(state.graph,state.filters)
const title=state.context.project_name?"Host graph: "+state.context.project_name:"Host graph"
return HostGraphLayout.exportSvg({title,nodes:shown.nodes,edges:shown.edges,positions:state.positions,palette:palette()})
}
function pngData(){
return new Promise((resolve,reject)=>{
const text=exportText()
const image=new Image()
image.onload=()=>{
try{
const scale=Math.max(0.25,Math.min(2,4096/Math.max(image.width,image.height)))
const canvas=document.createElement("canvas")
canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale))
const context2d=canvas.getContext("2d")
context2d.scale(scale,scale)
context2d.drawImage(image,0,0)
resolve(canvas.toDataURL("image/png"))
}catch(error){reject(new Error("This picture cannot be drawn by the browser engine"))}
}
image.onerror=()=>reject(new Error("This picture cannot be drawn by the browser engine"))
image.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(text)
})
}
function ready(){if(!state.graph||!state.graph.nodes.length||!state.layout){toast("Build the graph first",true);return false}return true}
function exportFile(format){
if(!ready())return
const data=format==="svg"?Promise.resolve(exportText()):pngData()
data.then((payload)=>call("export_file",[format,payload])).then((result)=>{if(result&&result.path)toast("Saved "+format.toUpperCase()+" to "+result.path)}).catch((error)=>toast(errorText(error,"The export failed"),true))
}
function renderReportFindings(){
const select=root.querySelector("[data-hg-report-finding]")
const findings=(state.graph&&state.graph.nodes||[]).filter((node)=>node.kind==="finding"&&node.ref&&node.ref.kind==="finding")
select.innerHTML='<option value="">Evidence only, no finding</option>'+findings.map((node)=>'<option value="'+esc(node.ref.id)+'">'+esc(node.label+" ("+(node.sub||"").replace(/^Report: /,"")+")")+"</option>").join("")
const focused=state.focus&&state.byId.get(state.focus)
if(focused&&focused.kind==="finding"&&focused.ref&&focused.ref.kind==="finding")select.value=String(focused.ref.id)
}
function openReportForm(){
if(!ready())return
renderReportFindings()
root.querySelector("[data-hg-report-title]").value=state.context.project_name?"Attack graph: "+state.context.project_name:"Attack graph"
reportCard.hidden=false
root.querySelector("[data-hg-report-title]").focus()
}
function saveFigure(){
const title=root.querySelector("[data-hg-report-title]").value.trim()||"Attack graph"
const findingId=root.querySelector("[data-hg-report-finding]").value
const saveButton=root.querySelector('[data-hg-act="report-save"]')
saveButton.disabled=true
pngData().then((png)=>bridgeCall("evidence.save_image",["host-graph.png",png,title,String(state.context.project_uid||"")])).then((evidence)=>{
if(!findingId)return {evidence,linked:false}
return bridgeCall("evidence.link_finding",[evidence.id,Number(findingId),title]).then(()=>({evidence,linked:true}))
}).then((result)=>{
saveButton.disabled=false
reportCard.hidden=true
toast(result.linked?"Figure saved and attached to the finding":"Figure saved to Evidence")
}).catch((error)=>{saveButton.disabled=false;toast(errorText(error,"The figure could not be saved"),true)})
}
function act(action,target){
const node=state.focus?state.byId.get(state.focus):null
if(action==="zoom-in")zoomCentre(1.25)
else if(action==="zoom-out")zoomCentre(0.8)
else if(action==="fit"){state.userMoved=false;fitView()}
else if(action==="reload")load()
else if(action==="reset-layout")resetLayout()
else if(action==="export-svg")exportFile("svg")
else if(action==="export-png")exportFile("png")
else if(action==="report")openReportForm()
else if(action==="report-save")saveFigure()
else if(action==="report-cancel")reportCard.hidden=true
else if(action==="open")openNode(node)
else if(action==="expand"&&node)expandCluster(node.id)
else if(action==="pin"&&node)togglePin(node.id)
else if(action==="use-start"&&node){state.pathStart=node.id;renderEnds()}
else if(action==="use-end"&&node){state.pathEnd=node.id;renderEnds()}
else if(action==="start-owned"){state.pathStart="";renderEnds()}
else if(action==="find-paths")findPaths()
else if(action==="show-path")highlightPath(Number(target.getAttribute("data-hg-index")))
}
function onClick(event){
const go=event.target.closest("[data-hg-go]")
if(go){setFocus(go.getAttribute("data-hg-go"));stage.focus();return}
const actionButton=event.target.closest("[data-hg-act]")
if(actionButton&&root.contains(actionButton))act(actionButton.getAttribute("data-hg-act"),actionButton)
}
function onChange(event){
const target=event.target
if(target.hasAttribute("data-hg-kind")){
const kind=target.getAttribute("data-hg-kind")
if(target.checked)state.filters.kinds.add(kind);else state.filters.kinds.delete(kind)
applyFilters(true)
}else if(target.hasAttribute("data-hg-severity")){state.filters.minSeverity=target.value;applyFilters(true)}
else if(target.hasAttribute("data-hg-services")){state.servicesShown=target.checked;if(state.servicesShown)state.filters.kinds.add("service");load()}
}
function matches(query){
const text=query.trim().toLowerCase()
if(!text||!state.graph)return []
const shown=new Set(visibleIds())
return state.graph.nodes.filter((node)=>shown.has(node.id)&&[node.label,node.sub].concat(node.ips||[],node.names||[]).join(" ").toLowerCase().indexOf(text)>=0)
}
function search(focusFirst){
const found=matches(root.querySelector("[data-hg-search]").value)
if(!root.querySelector("[data-hg-search]").value.trim())return
if(!found.length){say("No node matches");return}
if(focusFirst)setFocus(found[0].id,false)
say(plural(found.length,"match")+(focusFirst?", "+speech(found[0],state):""))
}
function onSearchKey(event){
if(event.key==="Enter"){event.preventDefault();search(true);if(state.focus)stage.focus()}
}
function onSearchInput(){clearTimeout(state.searchTimer);state.searchTimer=setTimeout(()=>search(true),350)}
function onKey(event){
if(event.target!==stage)return
const keys={ArrowLeft:"left",ArrowRight:"right",ArrowUp:"up",ArrowDown:"down"}
if(keys[event.key]){event.preventDefault();move(keys[event.key]);return}
if(event.key==="Enter"){if(state.focus){event.preventDefault();openNode(state.byId.get(state.focus))}return}
if(event.key==="Escape"){if(state.focus||state.activePath>=0){event.preventDefault();event.stopPropagation();highlightPath(-1);setFocus(null);say("Focus cleared")}return}
if(event.key==="+"||event.key==="="){event.preventDefault();zoomCentre(1.25);return}
if(event.key==="-"||event.key==="_"){event.preventDefault();zoomCentre(0.8);return}
if(event.key==="0"){event.preventDefault();state.userMoved=false;fitView();return}
if((event.key==="p"||event.key==="P")&&state.focus){event.preventDefault();togglePin(state.focus)}
}
function graphPoint(event){
const box=stage.getBoundingClientRect(),t=state.transform
return [(event.clientX-box.left-t.x)/t.scale,(event.clientY-box.top-t.y)/t.scale]
}
function onPointerDown(event){
if(event.button!==0||!state.graph)return
const nodeElement=event.target.closest?event.target.closest(".hg-node"):null
state.drag={id:nodeElement?nodeElement.getAttribute("data-id"):null,startX:event.clientX,startY:event.clientY,origin:Object.assign({},state.transform),moved:false,pointer:event.pointerId}
try{stage.setPointerCapture(event.pointerId)}catch(_){}
}
function onPointerMove(event){
const drag=state.drag
if(!drag||drag.pointer!==event.pointerId)return
const deltaX=event.clientX-drag.startX,deltaY=event.clientY-drag.startY
if(!drag.moved&&Math.sqrt(deltaX*deltaX+deltaY*deltaY)<4)return
drag.moved=true
if(drag.id&&state.layout){
const point=graphPoint(event)
state.layout.setPosition(drag.id,point[0],point[1],true)
state.positions[drag.id]=point
placeAround(drag.id)
}else{
state.transform={scale:drag.origin.scale,x:drag.origin.x+deltaX,y:drag.origin.y+deltaY}
state.userMoved=true
applyTransform()
}
}
function onPointerUp(event){
const drag=state.drag
state.drag=null
if(!drag||drag.pointer!==event.pointerId)return
try{stage.releasePointerCapture(event.pointerId)}catch(_){}
if(drag.id&&!drag.moved){setFocus(drag.id);stage.focus();return}
if(drag.id&&drag.moved){const point=state.positions[drag.id];state.pins[drag.id]=[Math.round(point[0]*10)/10,Math.round(point[1]*10)/10];savePins();if(state.focus===drag.id)renderDetails()}
}
function onDoubleClick(event){
const nodeElement=event.target.closest?event.target.closest(".hg-node"):null
if(nodeElement)openNode(state.byId.get(nodeElement.getAttribute("data-id")))
}
function onWheel(event){
if(!state.graph)return
event.preventDefault()
const box=stage.getBoundingClientRect()
zoomAt(event.clientX-box.left,event.clientY-box.top,Math.exp(-Math.max(-300,Math.min(300,event.deltaY))*0.0015))
}
root.addEventListener("click",onClick)
root.addEventListener("change",onChange)
root.querySelector("[data-hg-search]").addEventListener("keydown",onSearchKey)
root.querySelector("[data-hg-search]").addEventListener("input",onSearchInput)
stage.addEventListener("keydown",onKey)
stage.addEventListener("pointerdown",onPointerDown)
stage.addEventListener("pointermove",onPointerMove)
stage.addEventListener("pointerup",onPointerUp)
stage.addEventListener("pointercancel",onPointerUp)
stage.addEventListener("dblclick",onDoubleClick)
stage.addEventListener("pointerover",onHover)
stage.addEventListener("pointerleave",onLeave)
stage.addEventListener("wheel",onWheel,{passive:false})
let resizeWatcher=null
if(typeof ResizeObserver!=="undefined"){
let lastWidth=0,lastHeight=0
resizeWatcher=new ResizeObserver(()=>{
const area=size()
if(Math.abs(area.width-lastWidth)<2&&Math.abs(area.height-lastHeight)<2)return
lastWidth=area.width;lastHeight=area.height
if(!state.userMoved&&state.layout)fitView()
})
resizeWatcher.observe(stage)
}
let themeWatcher=null
if(typeof MutationObserver!=="undefined"){
themeWatcher=new MutationObserver(queueGlyphs)
themeWatcher.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme","style"]})
}
paintGlyphs()
renderEnds()
load()
return {
state,
reload:load,
focus:(id)=>setFocus(id),
destroy(){
state.destroyed=true
if(state.frame)cancelAnimationFrame(state.frame)
if(state.labelFrame)cancelAnimationFrame(state.labelFrame)
if(state.glyphFrame)cancelAnimationFrame(state.glyphFrame)
if(resizeWatcher)resizeWatcher.disconnect()
if(themeWatcher)themeWatcher.disconnect()
clearTimeout(state.saveTimer);clearTimeout(state.searchTimer)
container.innerHTML=""
}
}
}
const views=new Set()
function mount(container,context){
if(!container||typeof HostGraphLayout==="undefined")return ()=>{}
const view=createView(container,context)
views.add(view)
return ()=>{views.delete(view);view.destroy()}
}
function workspaceContext(context){return {workspace_id:context&&context.workspace_id?String(context.workspace_id):""}}
function targetContext(context){return {workspace_id:context&&context.workspace_id?String(context.workspace_id):"",target_id:context&&context.target_id?String(context.target_id):"",target_name:context&&context.target_name?String(context.target_name):"",refreshCounts:context&&typeof context.refreshCounts==="function"?context.refreshCounts:null}}
function targetCount(context){const id=context&&context.target_id?String(context.target_id):"";return targetCounts.has(id)?targetCounts.get(id):null}
function projectContext(project){return {project_uid:project&&project.uid?String(project.uid):"",workspace_id:project&&project.workspace_id?String(project.workspace_id):"",project_name:project&&project.name?String(project.name):""}}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("targets.workspace_views",{id:"graph",label:"Graph",icon:"network",order:40,mount:(container,context)=>mount(container,workspaceContext(context))})
LoyaExtensions.register("projects.tabs",{id:"graph",label:"Graph",icon:"icon-network",order:60,mount:(container,project)=>mount(container,projectContext(project))})
return true
}
register()
return {mount,register,views,workspaceContext,targetContext,targetCount,projectContext,template,nodeElement}
})()
if(typeof window!=="undefined")window.HostGraph=HostGraph
if(typeof module!=="undefined"&&module.exports)module.exports={HostGraph}
