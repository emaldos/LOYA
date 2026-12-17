(function(){
const holder=document.getElementById("loya-osint-data"),app=document.getElementById("app")
if(!holder||!app)return
let data=null
try{data=JSON.parse(holder.textContent)}catch(_){data=null}
if(!data||!Array.isArray(data.nodes)||!Array.isArray(data.edges))return
const core=LoyaOsintLayersCore
const make=(tag,className,text,attributes)=>{const node=document.createElement(tag);if(className)node.className=className;if(text)node.textContent=text;if(attributes)Object.keys(attributes).forEach((name)=>node.setAttribute(name,attributes[name]));return node}
const state={layer:core.OLC_ALL,flat:true}
const byId=new Map(data.nodes.map((node)=>[node.id,node]))
const typeLabel=(type)=>type.charAt(0).toUpperCase()+type.slice(1)
const head=make("header","oxv-head")
const names=make("div","oxv-names")
names.append(make("h1","oxv-title",data.title),make("p","oxv-meta","OSINT graph · "+data.generated+" · "+data.nodes.length+" nodes · "+data.edges.length+" links · "+(data.masked?"personal data masked":"personal data in full")))
const chips=make("div","oxv-chips","",{role:"toolbar","aria-label":"Connection layers"})
const views=make("div","oxv-views","",{role:"group","aria-label":"View"})
const flatButton=make("button","oxv-button","2D",{type:"button"}),deepButton=make("button","oxv-button","3D",{type:"button"}),themeButton=make("button","oxv-button","Light",{type:"button",title:"Switch between the dark and the light theme"}),fitButton=make("button","oxv-button","Fit",{type:"button"})
views.append(flatButton,deepButton,fitButton,themeButton)
head.append(names,chips,views)
const stage=make("main","oxv-stage")
const card=make("aside","oxv-card is-hidden","",{"aria-live":"polite"})
const foot=make("footer","oxv-foot","Read only export from LOYA NG. Drag to move, wheel to zoom, click an item or a link for its details. In 3D drag turns the planes and a plane name hides it.")
app.append(head,stage,card,foot)
const planes=LoyaOsintPlanes.create(stage,{flat:true,glyph:(type)=>ogcKind(type).glyph,title:(node)=>node.text,sub:(node)=>node.sub,detail:(node,layer)=>core.olcDetailLine(node,data.edges,byId,layer),photo:(node)=>node.photo||"",motion:()=>!(window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches),onPick:showNode,onEdge:showEdge})
function row(list,label,value){if(!value&&value!==0)return;const line=make("div","oxv-row");line.append(make("span","oxv-row-label",label),make("span","oxv-row-value",String(value)));list.appendChild(line)}
function close(){card.classList.add("is-hidden");while(card.firstChild)card.removeChild(card.firstChild)}
function open(kind,title){
close()
card.classList.remove("is-hidden")
const top=make("div","oxv-card-head")
const shut=make("button","oxv-button oxv-close","Close",{type:"button"})
shut.addEventListener("click",()=>{close();planes.select("")})
const text=make("div","oxv-card-names")
text.append(make("span","oxv-kind",kind),make("strong","oxv-card-title",title))
top.append(text,shut)
card.appendChild(top)
}
function showNode(id){
const node=byId.get(id)
if(!node){close();return}
open(typeLabel(node.type),node.text)
if(node.photo)card.appendChild(make("img","oxv-photo","",{src:node.photo,alt:""}))
const list=make("div","oxv-rows")
row(list,"Detail",node.sub)
if(typeof node.completeness==="number")row(list,"Complete",node.completeness+"%")
row(list,"Links",node.degree)
if(node.review)row(list,"State","Needs review")
if(node.suggested)row(list,"Origin","AI suggested")
card.appendChild(list)
const links=data.edges.filter((edge)=>edge.source===id||edge.target===id)
if(links.length){
card.appendChild(make("h2","oxv-sub","Connections"))
links.slice(0,60).forEach((edge)=>{
const other=byId.get(edge.source===id?edge.target:edge.source)
const item=make("button","oxv-link oxv-layer-"+edge.category,"",{type:"button"})
item.append(make("i","oxv-dot"),make("span","oxv-link-text",(edge.source===id?edge.label+" "+(other?other.text:""):(other?other.text:"")+" "+edge.label)))
if(edge.note)item.appendChild(make("span","oxv-link-note",edge.note))
item.addEventListener("click",()=>{planes.selectEdge(edge.id);showEdge(edge)})
card.appendChild(item)
})
}
}
function showEdge(edge){
if(!edge){close();return}
const from=byId.get(edge.source),to=byId.get(edge.target)
open(core.olcLayerInfo(edge.category).label+" link",(from?from.text:"")+" "+edge.label+" "+(to?to.text:""))
const list=make("div","oxv-rows")
row(list,"Layer",core.olcLayerInfo(edge.category).label)
row(list,"Origin",edge.suggested?"AI suggested":edge.origin==="derived"?"Derived":edge.origin==="structural"?"From the profile":"Saved link")
if(edge.confidence&&edge.confidence!=="unrated")row(list,"Confidence",edge.confidence)
card.appendChild(list)
card.appendChild(make("h2","oxv-sub","Explanation"))
card.appendChild(make("p","oxv-note"+(edge.note?"":" is-empty"),edge.note||"No explanation was written for this link."))
}
function renderChips(){
while(chips.firstChild)chips.removeChild(chips.firstChild)
core.olcCounts(data.edges).forEach((item)=>{
const chip=make("button","oxv-chip oxv-layer-"+item.id+(item.id===state.layer?" is-on":""),"",{type:"button","aria-pressed":String(item.id===state.layer),title:item.hint})
chip.append(make("i","oxv-dot"),make("span","",item.label),make("span","oxv-count",String(item.count)))
chip.addEventListener("click",()=>{state.layer=item.id===state.layer?core.OLC_ALL:item.id;planes.setLayers(state.layer===core.OLC_ALL?[]:[state.layer]);renderChips()})
chips.appendChild(chip)
})
flatButton.classList.toggle("is-on",state.flat)
deepButton.classList.toggle("is-on",!state.flat)
flatButton.setAttribute("aria-pressed",String(state.flat))
deepButton.setAttribute("aria-pressed",String(!state.flat))
}
flatButton.addEventListener("click",()=>{state.flat=true;planes.setFlat(true);renderChips()})
deepButton.addEventListener("click",()=>{state.flat=false;planes.setFlat(false);renderChips()})
fitButton.addEventListener("click",()=>planes.reset())
themeButton.addEventListener("click",()=>{const light=document.documentElement.getAttribute("data-theme")==="light";document.documentElement.setAttribute("data-theme",light?"dark":"light");themeButton.textContent=light?"Light":"Dark"})
themeButton.textContent=document.documentElement.getAttribute("data-theme")==="light"?"Dark":"Light"
planes.setData({nodes:data.nodes,edges:data.edges,positions:data.positions})
renderChips()
})()
