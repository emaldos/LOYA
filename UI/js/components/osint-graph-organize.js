const OGO_BAND_LINKS=14
const OGO_FADED=0.14
const OGO_POP_WIDTH=268
const ogo={crowd:{fold:null,bundle:null,lod:null},open:new Set(),guard:{busy:false,fold:false,bundle:false,lod:false},folded:new Map(),foldCount:0,links:0,bands:null,bandLines:null,bandShown:"",hoverBand:"",layout:null,branch:null,hubDegree:OOC_HUB_DEGREE,focus:null,reach:null,boxes:false,pop:null,popSize:null,fade:1}
function ogoReset(){
ogv.edgeLit="";ogo.fade=1
ogo.crowd={fold:null,bundle:null,lod:null};ogo.open=new Set();ogo.guard={busy:false,fold:false,bundle:false,lod:false};ogo.folded=new Map();ogo.foldCount=0;ogo.links=0;ogo.bands=null;ogo.bandLines=null;ogo.bandShown="";ogo.hoverBand="";ogo.layout=null;ogo.branch=null;ogo.focus=null;ogo.reach=null;ogo.pop=null;ogo.popSize=null
}
function ogoMount(){
const dom=ogv.dom
if(!dom||!dom.switch)return
ogoReset()
dom.organize=osvButton("osl-view oso-organize","Organize","oso-organize",{title:"Auto organize: tidy every item around the target (Shift+O)"})
dom.switch.insertBefore(dom.organize,dom.switch.querySelector(".osl-sep"))
dom.organize.addEventListener("click",()=>ogoOrganize())
dom.crowd=ogvElement("div","oso-crowd is-hidden","",{role:"status"})
dom.crowdText=ogvElement("span","oso-crowd-text","")
dom.crowdButton=osvButton("oso-crowd-button","Show everything","",{title:"Unfold, unbundle and show small items at every zoom"})
dom.crowd.append(dom.crowdText,dom.crowdButton)
dom.crowdButton.addEventListener("click",ogoCrowdToggle)
dom.pop=ogvElement("div","oso-pop is-hidden","",{role:"dialog","aria-label":"Summary"})
dom.stage.append(dom.crowd,dom.pop)
dom.bar.append(ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),ogvToolButton("organize","Auto organize","oso-organize","Tidy every item around the target (Shift+O). Ctrl+Z puts it back."),ogvToolButton("focus","Focus on the selection","oso-focus","Show the selected item with its neighbours, F again for two hops (F)"),ogvToolButton("fold-leaves","Fold single links","oso-fold","Fold items with one link into a badge on their parent"),ogvToolButton("bundle","Bundle links","oso-bundle","Draw many links between two groups as one band"),ogvToolButton("lod","Zoom detail","oso-detail","Small items appear as you zoom in"),ogvToolButton("boxes","Group boxes","oso-boxes","Lay the items out in boxes by type instead of rings around the target"))
dom.canvas.setAttribute("aria-label",dom.canvas.getAttribute("aria-label").replace("Enter opens the details","Enter shows a summary, Shift and Enter opens the details")+" Shift and O organizes the graph, F focuses on the item.")
}
function ogoUnmount(){ogoReset()}
function ogoTargetChanged(){
ogoReset()
if(ogv.dom&&ogv.dom.pop){ogoPopRender();ogoCrowdRender()}
}
function ogoFlat(){return typeof ogl==="undefined"||ogl.mode==="2d"}
function ogoScope(){return ogo.focus?"focus:"+ogo.focus.id:typeof oglFocused==="function"&&oglFocused()?"layer:"+ogl.layer:"all"}
function ogoCentre(){return ogo.focus&&ogv.byId.has(ogo.focus.id)?ogo.focus.id:ogv.graph?ogv.graph.root:""}
function ogoFold(layered){
ogo.links=layered.edges.reduce((sum,edge)=>sum+(edge.count||1),0)
ogo.guard=oocGuard(ogo.links,ogo.crowd)
ogo.folded=new Map();ogo.foldCount=0
const network=typeof ogbNetworkOpen==="function"&&ogbNetworkOpen()
if((!ogo.guard.fold&&!network)||!ogoFlat()||!ogv.graph)return layered
const keep=new Set(ogvKeep())
if(ogv.selected)keep.add(ogv.selected)
if(ogo.focus)keep.add(ogo.focus.id)
if(typeof ogs!=="undefined")ogs.picked.forEach((id)=>keep.add(id))
const matches=ogv.context&&ogv.context.matches
if(matches)matches.forEach((id)=>keep.add(id))
const result=oocLeafFold(layered.nodes,layered.edges,{root:ogv.graph.root,keep,open:ogo.open,plural:(type)=>network&&type==="service"?"ports":oscType(type).plural})
ogo.folded=result.folded
ogo.foldCount=result.count
return {nodes:result.nodes,edges:result.edges}
}
function ogoPhoto(node){
if(typeof ogsEntity!=="function")return false
const entity=ogsEntity(node.id)
return !!entity&&entity.thumbnail===true&&!(entity.personal===true&&!ogsReveal())
}
function ogoShown(){
if(ogo.focus&&!ogvEntityId(ogo.focus.id))ogo.focus=null
if(ogv.edgeLit&&!ogv.shown.edges.some((edge)=>edge.id===ogv.edgeLit))ogv.edgeLit=""
const tiers=oocTiers(ogv.shown.nodes,{focus:ogo.focus?ogo.focus.id:"",centre:ogoCentre(),photo:ogoPhoto})
ogv.shown.nodes.forEach((node)=>{node.tier=node.cluster?3:tiers.get(node.id)||3})
ogo.hubDegree=oocHubDegree(ogv.shown.nodes)
ogv.shown.nodes.forEach((node)=>{node.small=oocSmall(node,ogo.hubDegree)})
ogo.reach=ogo.focus?oocFocus(ogv.shown.edges,ogo.focus.id,ogo.focus.hops,ogv.graph.root):null
if(ogo.pop&&!(ogo.pop.kind==="node"?ogv.byId.has(ogo.pop.id):ogv.shown.edges.some((edge)=>edge.id===ogo.pop.id)))ogoPopClose()
}
function ogoLayout(nodes,edges,centre){return oocRadial(nodes,edges,{root:ogv.graph?ogv.graph.root:"",centre:centre||"",order:OSC_TYPES.map((type)=>type.id),radius:ogcReach})}
function ogoLayoutFor(){
ogo.layout=null
if(!ogv.graph)return null
const scope=ogoScope()
if(ogo.boxes&&scope==="all")return null
if(ogo.focus&&ogo.reach){
const inner=ogoLayout(ogv.shown.nodes.filter((node)=>ogo.reach.has(node.id)),ogv.shown.edges.filter((edge)=>ogo.reach.has(edge.source)&&ogo.reach.has(edge.target)),ogo.focus.id)
ogo.layout=oocHalo(inner,ogoLayout(ogv.shown.nodes,ogv.shown.edges,ogv.graph.root).positions)
return ogo.layout
}
const layout=ogoLayout(ogv.shown.nodes,ogv.shown.edges,ogoCentre())
ogo.layout=layout
return scope==="all"?oocWithPins(layout,ogv.pins):layout
}
function ogoLaidOut(){
ogo.bands=null;ogo.bandLines=null;ogo.branch=null
if(ogo.guard.bundle&&ogoFlat()&&ogv.graph){
let groupOf=(id)=>{const node=ogv.byId.get(id);return node&&!node.root&&!node.cluster?node.type:""}
if(ogo.layout){const branch=oocBranches(ogo.layout.parents,ogo.layout.depths,ogo.layout.centre);ogo.branch=branch;groupOf=(id)=>branch[id]||""}
const bands=oocBundles(ogv.shown.edges,groupOf,{root:ogv.graph.root})
if(bands.bands.length)ogo.bands=bands
}
if(ogo.bandShown&&!(ogo.bands&&ogo.bands.bands.some((band)=>band.id===ogo.bandShown)))ogo.bandShown=""
ogoCrowdRender()
}
function ogoBandName(key){
if(ogo.branch){const node=ogv.byId.get(key);return node?"the items of "+node.text:"a group"}
return oscType(key).plural
}
function ogoBandLines(){
if(!ogo.bands)return []
if(ogo.bandLines&&!ogv.move&&!ogv.drag)return ogo.bandLines
ogo.bandLines=ogo.bands.bands.map((band)=>{const line=oocBandLine(band,ogv.positions);return line?Object.assign(line,{band}):null}).filter(Boolean)
return ogo.bandLines
}
function ogoBandOf(id){return ogo.bands?ogo.bands.bands.find((band)=>band.id===id)||null:null}
function ogoBandText(band){const names={};names[band.first]=ogoBandName(band.first);names[band.second]=ogoBandName(band.second);return oocBandText(band,names,ogcRelationLabel)}
function ogoEdgeMark(edge){
if(ogo.bands){const band=ogo.bands.banded.get(edge.id);if(band&&band!==ogo.hoverBand&&band!==ogo.bandShown&&edge.id!==ogv.edgeSelected&&edge.id!==ogv.edgeLit&&edge.id!==ogv.hoverEdge)return "skip"}
if(ogo.reach&&!(ogo.reach.has(edge.source)&&ogo.reach.has(edge.target)))return "out"
if(ogo.fade<1){const from=ogv.byId.get(edge.source),to=ogv.byId.get(edge.target);if((from&&from.small)||(to&&to.small))return ogo.fade<=0.02?"skip":"lod"}
return ""
}
function ogoDimmer(scale){
const fade=ogo.guard.lod&&ogoFlat()?oocFade(scale):1
ogo.fade=fade
if(!ogo.reach&&fade>=1)return null
const strong=new Set([ogv.selected,ogv.hover,ogv.focused,ogv.path?ogv.path.start:"",ogv.path?ogv.path.end:""])
const matches=ogv.context&&ogv.context.matches
return (id)=>{
if(ogo.reach&&!ogo.reach.has(id))return OGO_FADED
if(fade>=1||strong.has(id)||(matches&&matches.has(id)))return 1
const node=ogv.byId.get(id)
return node&&node.small?fade:1
}
}
function ogoBoxSkip(id){return !!ogo.reach&&!ogo.reach.has(id)}
function ogoHitNodes(){
const dim=ogoDimmer(ogv.view.scale)
return dim?ogv.shown.nodes.filter((node)=>dim(node.id)>0.05):ogv.shown.nodes
}
function ogoHitBand(world){
const lines=ogoBandLines()
for(let index=lines.length-1;index>=0;index--){
const line=lines[index]
if(ogcSegmentDistance(world[0],world[1],line.from,line.to)<=line.width/2+4/ogv.view.scale)return line.band
}
return null
}
function ogoDrawBands(context2d,thin,quiet){
const lines=ogoBandLines()
if(!lines.length)return
context2d.save()
context2d.setLineDash([])
context2d.lineCap="round"
lines.forEach((line)=>{
const open=line.band.id===ogo.hoverBand||line.band.id===ogo.bandShown
const ink=typeof oglInk==="function"?oglInk(olcLayerOf(line.band.edges[0])):ogv.colors.edge
const faded=ogo.reach&&!(line.band.firstEnds.some((id)=>ogo.reach.has(id))&&line.band.secondEnds.some((id)=>ogo.reach.has(id)))
context2d.beginPath()
context2d.moveTo(line.from[0],line.from[1])
context2d.lineTo(line.to[0],line.to[1])
context2d.strokeStyle=ink
context2d.globalAlpha=(open?0.16:0.34)*quiet*(faded?0.3:1)
context2d.lineWidth=line.width*thin
context2d.stroke()
context2d.globalAlpha=(open?0.3:0.8)*quiet*(faded?0.3:1)
context2d.lineWidth=1*thin
context2d.stroke()
})
context2d.restore()
}
function ogoDrawBandCounts(context2d){
const lines=ogoBandLines()
if(!lines.length||ogv.view.scale<0.18)return
const view=ogv.view,colors=ogv.colors
context2d.font="700 10px "+(ogv.mono||ogv.font)
context2d.textAlign="center"
context2d.textBaseline="middle"
lines.forEach((line)=>{
const point=ogcToScreen(view,[(line.from[0]+line.to[0])/2,(line.from[1]+line.to[1])/2])
if(point[0]<-20||point[1]<-20||point[0]>ogv.size.width+20||point[1]>ogv.size.height+20)return
const text=String(line.band.count),width=context2d.measureText(text).width+12
const ink=typeof oglInk==="function"?oglInk(olcLayerOf(line.band.edges[0])):colors.edge
context2d.globalAlpha=0.95
context2d.fillStyle=colors.background
ogvRoundRect(context2d,point[0]-width/2,point[1]-8,width,16,8)
context2d.fill()
context2d.strokeStyle=ink
context2d.lineWidth=1
context2d.stroke()
context2d.fillStyle=colors.text
context2d.fillText(text,point[0],point[1]+0.5)
})
context2d.globalAlpha=1
}
function ogoBandOpen(id){
const band=ogoBandOf(id),box=ogv.dom.edge
if(!band)return
ogo.bandShown=id
ogoPopClose()
ogv.edgeSelected=""
osvClear(box)
box.classList.remove("is-hidden")
box.appendChild(ogvElement("div","oso-band-title",ogoBandText(band)))
const list=ogvElement("div","oso-band-list")
band.edges.slice(0,OGO_BAND_LINKS).forEach((edge)=>{
const row=osvButton("oso-band-link",ogcEdgeText(edge,ogv.byId),"")
row.addEventListener("click",()=>{ogo.bandShown="";ogv.edgeLit="";ogv.edgeSelected=edge.id;ogvEdgeCard();ogvQueue()})
list.appendChild(row)
})
box.appendChild(list)
if(band.edges.length>OGO_BAND_LINKS)box.appendChild(ogvElement("div","osg-edge-facts","and "+(band.edges.length-OGO_BAND_LINKS)+" more, hover the band to see them all"))
const close=osvButton("osg-edge-close","","close",{"aria-label":"Close the bundle",title:"Close"})
close.addEventListener("click",()=>{ogo.bandShown="";box.classList.add("is-hidden");ogvQueue()})
box.appendChild(close)
ogvSay(ogoBandText(band))
ogvQueue()
}
function ogoCrowdRender(){
const dom=ogv.dom
if(!dom||!dom.crowd)return
const tidy=ogo.guard.fold||ogo.guard.bundle||ogo.guard.lod
const text=ogoFlat()&&ogv.graph?oocCrowdText({busy:ogo.guard.busy,folded:ogo.foldCount,bundled:ogo.bands?ogo.bands.count:0,tidy}):""
dom.crowd.classList.toggle("is-hidden",!text)
dom.crowdText.textContent=text
const label=dom.crowdButton.querySelector("span:not(.icon)")
if(label)label.textContent=tidy?"Show everything":"Tidy up"
dom.crowdButton.title=tidy?"Unfold, unbundle and show small items at every zoom":"Fold single links, bundle links and hide small items when zoomed out"
}
function ogoCrowdToggle(){
const tidy=ogo.guard.fold||ogo.guard.bundle||ogo.guard.lod
ogo.crowd=tidy?{fold:false,bundle:false,lod:false}:{fold:null,bundle:null,lod:null}
ogo.open=new Set()
if(tidy)ogvLargeTypes().forEach((type)=>ogv.fold.set(type,false));else ogv.fold=new Map()
ogvRebuild()
ogvSay(tidy?"Everything shown":oocCrowdText({busy:ogo.guard.busy,folded:ogo.foldCount,bundled:ogo.bands?ogo.bands.count:0,tidy:true}))
try{ogv.dom.canvas.focus()}catch(_){}
}
function ogoUnfold(id){
const node=ogv.byId.get(id)
if(!node||!node.fold)return
ogo.open.add(id)
const parent=node.parent
ogvRebuild()
if(ogv.byId.has(parent))ogvSetFocus(parent,false)
ogvSay("Unfolded "+node.text.replace(/^\+/,"")+". Fold single links in Tools folds them again.")
}
function ogoSetFocus(next){
ogo.focus=next
ogoPopClose()
ogv.userMoved=false
ogvRebuild()
ogvFit(false,false)
const name=next&&ogv.byId.has(next.id)?ogv.byId.get(next.id).text:""
ogvSay(next?"Focus: "+name+", "+oocPlural(next.hops,"hop")+", "+oocPlural(ogo.reach?ogo.reach.size:1,"item")+". "+(next.hops<OOC_FOCUS_HOPS?"F again for two hops, Esc for everything.":"F or Esc for everything."):"Focus off, everything shown")
}
function ogoFocusCycle(id){
const wanted=ogvEntityId(id||"")||ogvEntityId(ogv.selected)||ogvEntityId(ogv.focused)||(ogo.focus?ogo.focus.id:"")
if(!wanted){ogvSay("Select an item first, then press F to focus on it");return false}
ogoSetFocus(oocFocusNext(ogo.focus,wanted))
return true
}
function ogoFocusKey(){
if(!ogo.focus&&!ogvEntityId(ogv.selected))return false
return ogoFocusCycle(ogvEntityId(ogv.selected)||ogo.focus.id)
}
function ogoSaveReason(){
if(!ogv.graph)return "the graph is not ready"
if(!ogv.graph.storable)return "this layout is kept for this session only"
const access=typeof ogsAccess==="function"?ogsAccess():null
const manage=typeof oscManageReason==="function"?oscManageReason(access):""
return manage||""
}
function ogoOrganize(){
if(!ogv.graph||ogv.shown.nodes.length<2){ogvSay(oocOrganizeText(0));return false}
const scope=ogoScope()
const before=oocArrangement(ogv.target,ogv.pins)
if(scope==="all")ogv.pins={}
ogv.userMoved=false
ogvLayout()
ogvFit(false,false)
const count=ogv.shown.nodes.length
const entry=oocOrganizeEntry(before,oocArrangement(ogv.target,ogv.pins),{scope,count})
try{ogv.dom.canvas.focus()}catch(_){}
if(!entry){ogvSay("Already organized, nothing moved");return false}
if(typeof ogs!=="undefined")ogs.history.push(entry)
const reason=scope==="all"?ogoSaveReason():""
if(scope==="all"&&!reason)ogvSavePinsSoon()
if(typeof ogl!=="undefined"&&ogl.planes){ogl.base=null;oglPlanesFeed()}
const text=oocOrganizeText(count,reason)
ogvSay(text)
if(typeof showToast==="function")showToast(text,reason?"warning":"success")
ogvSyncBar()
return true
}
function ogoApply(entry,forward){
const state=forward?entry.after:entry.before
if(entry.scope==="all"){
ogv.pins={}
Object.keys(state.pins).forEach((id)=>{ogv.pins[id]=state.pins[id].slice()})
if(!ogoSaveReason())ogvSavePinsSoon()
ogvLayout()
if(typeof ogl!=="undefined"&&ogl.planes){ogl.base=null;oglPlanesFeed()}
ogvSyncBar()
return true
}
if(ogoScope()!==entry.scope)return true
const target={}
Object.keys(ogv.target).forEach((id)=>{target[id]=(state.positions[id]||ogv.target[id]).slice()})
if(ogvReducedMotion()){ogv.move=null;ogv.positions=Object.assign({},target)}
else ogv.move={from:ogv.positions,start:ogvNow()}
ogv.target=target
ogv.box=null
ogv.labelsDirty=true
ogvQueue()
return true
}
function ogoTool(id){
if(id==="organize"){ogoOrganize();return}
if(id==="focus"){ogoFocusCycle();return}
if(id==="boxes"){ogo.boxes=!ogo.boxes;ogv.userMoved=false;ogvRebuild();ogvFit(false,false);ogvSay(ogo.boxes?"Group boxes: items sit in boxes by type":"Rings around the target");return}
const names={"fold-leaves":["fold","Single links folded into badges","Single links unfolded"],bundle:["bundle","Links between groups bundled","Links drawn one by one"],lod:["lod","Small items appear as you zoom in","Every item shown at every zoom"]}
const found=names[id]
if(!found)return
ogo.crowd[found[0]]=!ogo.guard[found[0]]
if(found[0]==="fold")ogo.open=new Set()
ogvRebuild()
ogvSay(ogo.guard[found[0]]?found[1]:found[2])
}
function ogoSyncBar(set){
const dom=ogv.dom
if(!dom||!dom.organize)return
const ready=!!ogv.graph,flat=ogoFlat()
set("organize",{disabled:!ready})
set("focus",{disabled:!ready||!flat,on:!!ogo.focus})
set("fold-leaves",{disabled:!ready||!flat,on:ogo.guard.fold})
set("bundle",{disabled:!ready||!flat,on:ogo.guard.bundle})
set("lod",{disabled:!ready||!flat,on:ogo.guard.lod})
set("boxes",{disabled:!ready||!flat,on:ogo.boxes})
dom.organize.disabled=!ready
if(!ogv.status&&ready&&flat&&!(ogv.context&&ogv.context.matches)&&ogo.focus&&ogv.byId.has(ogo.focus.id))dom.status.textContent="Focus: "+ogv.byId.get(ogo.focus.id).text+", "+oocPlural(ogo.focus.hops,"hop")+". Esc for everything."
}
function ogoMenuItems(){return [{separator:true},{id:"organize",label:"Auto organize",icon:"oso-organize",hint:"Shift+O"}].concat(ogo.open.size?[{id:"refold",label:"Fold the opened groups again",icon:"oso-fold"}]:[])}
function ogoMenuPick(id){
if(id==="organize"){ogoOrganize();return true}
if(id==="refold"){ogo.open=new Set();ogvRebuild();ogvSay("Folded again");return true}
return false
}
function ogoEscape(){
if(ogo.pop){ogoPopClose();ogvQueue();return true}
if(ogo.bandShown){ogo.bandShown="";ogv.dom.edge.classList.add("is-hidden");ogvQueue();return true}
if(ogo.focus){ogoSetFocus(null);return true}
if(ogv.edgeLit){ogv.edgeLit="";ogvQueue();return true}
return false
}
function ogoNodeAction(node,event){
return oocClick({target:"node",fold:!!node.fold,cluster:!!node.cluster,pathArmed:!!(ogv.path.on&&ogv.path.armed),pathOn:!!ogv.path.on,shift:!!(event&&event.shiftKey),ctrl:!!(event&&(event.ctrlKey||event.metaKey)),double:!!(event&&event.type==="dblclick")})
}
function ogoEdgeClick(id,event){
const action=oocClick({target:"edge",shift:!!(event&&event.shiftKey),double:!!(event&&event.type==="dblclick")})
ogo.bandShown=""
if(action==="link-open"){ogoPopClose();ogv.edgeLit="";ogv.edgeSelected=id;ogvEdgeCard();ogvQueue();return}
if(ogv.edgeSelected){ogv.edgeSelected="";ogvEdgeCard()}
ogv.edgeLit=id
ogoPopOpen("edge",id)
ogvQueue()
}
function ogoClear(){
ogoPopClose()
if(ogo.bandShown){ogo.bandShown="";ogv.dom.edge.classList.add("is-hidden")}
ogv.edgeLit=""
}
function ogoPopOpen(kind,id){
ogo.pop={kind,id}
ogo.popSize=null
ogoPopRender()
}
function ogoPopClose(){
if(!ogo.pop)return
ogo.pop=null
ogoPopRender()
}
function ogoNodeSummary(node){
const entity=typeof ogsEntity==="function"?ogsEntity(node.id):null
const fields=entity&&entity.fields?entity.fields:{}
const hidden=!!entity&&entity.personal===true&&!ogsReveal()
const card=typeof ogsCardOf==="function"?ogsCardOf(node):null
const near=[]
ogv.shown.edges.forEach((edge)=>{const other=edge.source===node.id?edge.target:edge.target===node.id?edge.source:"";const found=other&&ogv.byId.get(other);if(found&&!found.root&&near.indexOf(found.text)<0)near.push(found.text)})
return oocSummary({description:hidden?"":fields.description||fields.summary||fields.bio,note:hidden?"":fields.notes||fields.note,kind:oscType(node.type).label,sub:card&&card.sub&&card.sub!==oscType(node.type).label&&card.sub!==node.text?card.sub:"",facts:ogcFacts(node,{pinned:!!ogv.pins[node.id]}).filter((fact)=>!/ links?$/.test(fact)),links:node.degree||0,near})
}
function ogoPopRender(){
const dom=ogv.dom
if(!dom||!dom.pop)return
const box=dom.pop,pop=ogo.pop
osvClear(box)
box.className="oso-pop"+(pop?"":" is-hidden")
if(!pop)return
let title="",text="",hint=""
if(pop.kind==="node"){
const node=ogv.byId.get(pop.id)
if(!node){ogo.pop=null;box.classList.add("is-hidden");return}
box.classList.add("osg-ink-"+node.type)
title=node.text
text=ogoNodeSummary(node)
hint="Double click or Shift and click for the full card"
}else{
const edge=ogv.shown.edges.find((item)=>item.id===pop.id)
if(!edge){ogo.pop=null;box.classList.add("is-hidden");return}
const from=ogv.byId.get(edge.source),to=ogv.byId.get(edge.target)
box.classList.add("is-link","osl-layer-"+(typeof olcLayerOf==="function"?olcLayerOf(edge):"other"))
title=oocLinkTitle(from&&from.text,edge.origin==="cluster"&&edge.count>1?"has "+edge.count+" links with":edge.label,to&&to.text)
text=oocSummary({note:edge.note,kind:oscOriginLabel(edge.origin),facts:[edge.rule?"Rule: "+edge.rule.replace(/_/g," "):"",edge.confidence&&edge.confidence!=="unrated"?oscConfidence(edge.confidence).label+" confidence":"","No explanation written yet"],links:0}).replace(/ No links in this view yet\.$/,"")
hint="Double click or Shift and click for the link card"
}
const close=osvButton("oso-pop-close","","close",{"aria-label":"Close the summary",title:"Close (Esc)"})
close.addEventListener("click",()=>{ogoPopClose();ogvQueue();try{ogv.dom.canvas.focus()}catch(_){}})
box.append(ogvElement("strong","oso-pop-title",title),ogvElement("p","oso-pop-text",text),ogvElement("span","oso-pop-hint",hint),close)
ogvQueue()
}
function ogoPopPlace(){
const dom=ogv.dom,pop=ogo.pop
if(!dom||!dom.pop||!pop)return
const box=dom.pop
if(!ogoFlat()){box.classList.add("is-docked");return}
box.classList.remove("is-docked")
let point=null,reach=0
if(pop.kind==="node"){
const node=ogv.byId.get(pop.id),spot=ogv.positions[pop.id]
if(node&&spot){point=ogcToScreen(ogv.view,spot);reach=(ogcReach(node)+(typeof ogkLift==="function"?ogkLift(node):0))*ogv.view.scale}
}else{
const edge=ogv.shown.edges.find((item)=>item.id===pop.id)
const from=edge&&ogv.positions[edge.source],to=edge&&ogv.positions[edge.target]
if(from&&to){const start=ogcToScreen(ogv.view,from),end=ogcToScreen(ogv.view,to);point=[(start[0]+end[0])/2,(start[1]+end[1])/2];reach=6}
}
if(!point)return
if(!ogo.popSize)ogo.popSize={width:box.offsetWidth||OGO_POP_WIDTH,height:box.offsetHeight||110}
const spot=oocPopSide(point,ogv.size,ogo.popSize,reach)
box.style.setProperty("--oso-pop-x",String(spot.left))
box.style.setProperty("--oso-pop-y",String(spot.top))
}
const LoyaOsintOrganize={state:ogo,organize:ogoOrganize,focus:ogoFocusCycle,tool:ogoTool,unfold:ogoUnfold,escape:ogoEscape,openBand:ogoBandOpen,pop:ogoPopOpen}
if(typeof window!=="undefined")window.LoyaOsintOrganize=LoyaOsintOrganize
