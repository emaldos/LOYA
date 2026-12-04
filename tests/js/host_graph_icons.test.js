const fs=require("fs")
const path=require("path")
const ROOT=path.join(__dirname,"..","..")
global.HostGraphLayout=require(path.join(ROOT,"UI","js","components","host-graph-layout.js")).HostGraphLayout
const {HostGraph}=require(path.join(ROOT,"UI","js","components","host-graph.js"))
const CSS=fs.readFileSync(path.join(ROOT,"UI","css","host-graph.css"),"utf8")
const COMPONENTS=fs.readFileSync(path.join(ROOT,"UI","css","components.css"),"utf8")
const KINDS=["host","service","credential","finding","segment","domain","cluster"]
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
function count(text,part){return text.split(part).length-1}
function links(text){return (text.match(/href="[^"]*"/g)||[]).map((link)=>link.slice(6,-1))}
function fakeElement(tag){return {tag,attributes:{},children:[],textContent:"",setAttribute(name,value){this.attributes[name]=value},appendChild(child){this.children.push(child);return child}}}
global.document={createElementNS:(namespace,tag)=>namespace==="http://www.w3.org/2000/svg"?fakeElement(tag):null}
const symbols=HostGraphLayout.symbolsMarkup("p-")
check("one symbol per kind plus the owned mark, each defined once",count(symbols,"<symbol ")===KINDS.length+1&&KINDS.concat(["owned"]).every((name)=>count(symbols,'id="p-icon-'+name+'"')===1))
check("symbols draw in the app icon style",count(symbols,HostGraphLayout.ICON_ATTRIBUTES)===KINDS.length+1&&!/<script|href=/i.test(symbols))
check("icons have meaning per kind",KINDS.map((kind)=>HostGraphLayout.ICONS[kind].file).join(",")==="server,plug,key,bug,network,globe,layers"&&HostGraphLayout.ICONS.owned.file==="crown")
const missing=[],different=[]
HostGraphLayout.SYMBOL_NAMES.forEach((name)=>{
const icon=HostGraphLayout.ICONS[name],file=path.join(ROOT,"Assets","icons",icon.file+".svg")
if(!fs.existsSync(file)){missing.push(icon.file);return}
const text=fs.readFileSync(file,"utf8")
if(text.trimEnd()!=='<svg xmlns="http://www.w3.org/2000/svg" '+HostGraphLayout.ICON_ATTRIBUTES+">"+icon.body+"</svg>"||text.indexOf("\r")>=0)different.push(icon.file)
})
check("every graph icon is a local file in Assets/icons",missing.length===0)
check("every symbol matches its icon file, 24 grid, stroke 2, round caps, LF",different.length===0)
const twins=HostGraphLayout.SYMBOL_NAMES.map((name)=>HostGraphLayout.ICONS[name].file).filter((file)=>COMPONENTS.indexOf(".icon-"+file+"{")>=0)
check("icons with a components.css class keep the -webkit- mask twin",twins.every((file)=>COMPONENTS.indexOf(".icon-"+file+"{-webkit-mask-image:url(../../Assets/icons/"+file+".svg);mask-image:url(../../Assets/icons/"+file+".svg)}")>=0))
const page=HostGraph.template("hg9","Acme")
const graphSvg=page.slice(page.indexOf('<svg class="hg-svg"'),page.indexOf("</svg>",page.indexOf('<svg class="hg-svg"')))
check("the graph svg defines the symbols in one defs block",count(page,"<defs")===1&&graphSvg.indexOf("<defs data-hg-defs>")>0&&graphSvg.indexOf("<defs")<graphSvg.indexOf("hg-viewport"))
check("each symbol is defined once in the view",KINDS.concat(["owned"]).every((name)=>count(page,'id="hg9-icon-'+name+'"')===1))
const defined=new Set((page.match(/id="hg9-icon-[a-z]+"/g)||[]).map((id)=>id.slice(4,-1)))
check("every icon link in the view points at a defined symbol",links(page).length>0&&links(page).every((link)=>link[0]==="#"&&defined.has(link.slice(1))))
const legendStart=page.indexOf('<ul class="hg-legend" data-hg-legend>')
const legend=page.slice(legendStart,page.indexOf("</section>",legendStart))
check("the legend uses the same symbols as the nodes",KINDS.every((kind)=>legend.indexOf('href="#hg9-icon-'+kind+'"')>0)&&legend.indexOf('href="#hg9-icon-owned"')>0&&legend.indexOf("hg-ring-shape")>0)
check("the toolbar kind filters use the same badges",KINDS.every((kind)=>count(page,'href="#hg9-icon-'+kind+'"')>=2))
check("no plain shapes are left",page.indexOf('<path class="hg-shape"')<0&&typeof HostGraphLayout.shapePath==="undefined")
check("edge legend has short rows that fit",legend.indexOf("<span>Works on</span>")>0&&legend.indexOf("<span>Works on as admin (thick)</span>")>0&&legend.indexOf("hg-line-admin")>0&&legend.indexOf("(thick: admin)")<0)
function tags(element){return [element.tag].concat(...element.children.map(tags))}
const drawn=KINDS.map((kind,position)=>HostGraph.nodeElement({id:kind+":1",kind,label:kind,severity:"high"},"hg9",position,kind))
check("nodes draw a badge and a use of their kind symbol",drawn.every((item,position)=>{const children=item.group.children;const glyph=children.find((child)=>child.tag==="use");return children[0].tag==="circle"&&children[0].attributes.class==="hg-shape"&&glyph&&glyph.attributes.href==="#hg9-icon-"+KINDS[position]&&glyph.attributes.class==="hg-glyph"}))
check("nodes never inline icon paths",drawn.every((item)=>tags(item.group).every((tag)=>["g","circle","use","text","title"].indexOf(tag)>=0)))
const owned=HostGraph.nodeElement({id:"h:1",kind:"host",label:"web01",owned:true,service_count:9},"hg9",0,"web01")
const ownedClasses=owned.group.children.map((child)=>child.attributes.class||child.tag)
check("owned nodes keep the red ring and add the crown badge",owned.group.attributes.class.indexOf("is-owned")>0&&ownedClasses.join(",")==="hg-ring-shape,hg-shape,hg-glyph,hg-owned-dot,hg-owned-glyph,hg-label,title"&&owned.group.children[4].attributes.href==="#hg9-icon-owned")
check("the label sits below the badge",Number(owned.label.attributes.y)>HostGraphLayout.ringRadius(HostGraphLayout.nodeRadius({kind:"host",service_count:9})))
const sizes=[{kind:"host"},{kind:"host",service_count:40},{kind:"service"},{kind:"credential"},{kind:"finding"},{kind:"segment"},{kind:"domain"},{kind:"cluster",count:300}]
check("label radius follows the new badge radius and the owned ring",sizes.every((node)=>HostGraphLayout.labelRadius(node)===HostGraphLayout.nodeRadius(node)&&HostGraphLayout.labelRadius(Object.assign({owned:true},node))>=HostGraphLayout.ringRadius(HostGraphLayout.nodeRadius(node))+1.5))
check("the icon fits inside its round badge",sizes.every((node)=>{const radius=HostGraphLayout.nodeRadius(node),box=HostGraphLayout.glyphBox(radius);return box.size*Math.SQRT1_2<=radius&&Math.abs(box.x+box.size/2)<0.01}))
check("badges are big enough to read",sizes.every((node)=>HostGraphLayout.nodeRadius(node)>=8))
const crowd=[]
for(let index=0;index<2000;index++)crowd.push({id:"h:"+index,kind:KINDS[index%KINDS.length],label:"node "+index,owned:index%50===0,severity:"medium"})
const started=process.hrtime.bigint()
const crowdDrawn=crowd.map((node,position)=>HostGraph.nodeElement(node,"hg9",position,node.label))
const elapsed=Number(process.hrtime.bigint()-started)/1e6
const crowdTags=[].concat(...crowdDrawn.map((item)=>tags(item.group)))
check("2000 nodes build fast with one use each and no symbol copies ("+elapsed.toFixed(1)+" ms)",elapsed<500&&crowdTags.filter((tag)=>tag==="use").length===2000+40&&crowdTags.indexOf("symbol")<0&&crowdTags.indexOf("path")<0)
const positions={}
crowd.forEach((node,index)=>{positions[node.id]=[index%50*40,Math.floor(index/50)*40]})
const exported=HostGraphLayout.exportSvg({title:"Crowd",nodes:crowd,edges:[],positions,palette:{background:"#05060a",host:"#3b82f6",credential:"#facc15",owned:"#ef4444"}})
const exportedIds=new Set((exported.match(/<symbol id="[^"]+"/g)||[]).map((part)=>part.slice(12,-1)))
check("the export carries the defs once, before the nodes",count(exported,"<defs>")===1&&exported.indexOf("<defs>")<exported.indexOf("<g ")&&exportedIds.size===KINDS.length+1&&count(exported,"<symbol ")===KINDS.length+1)
check("every exported node uses a symbol defined in the file",count(exported,"<use ")===2000+40&&links(exported).every((link)=>link[0]==="#"&&exportedIds.has(link.slice(1))))
check("the export keeps xlink for older viewers",exported.indexOf('xmlns:xlink="http://www.w3.org/1999/xlink"')>0&&count(exported,"xlink:href=")===2000+40)
check("exported glyphs get a contrasting colour",exported.indexOf('color="#0f172a"')>0&&exported.indexOf('color="#ffffff"')>0)
check("glyph colour picks the stronger contrast",HostGraphLayout.contrastColor("#facc15")==="#0f172a"&&HostGraphLayout.contrastColor("#1d4ed8")==="#ffffff"&&HostGraphLayout.contrastColor("rgb(250, 204, 21)")==="#0f172a"&&HostGraphLayout.contrastColor("#fc0")==="#0f172a"&&HostGraphLayout.contrastColor("bogus")==="#ffffff")
check("css colours each kind glyph and keeps focus and hover on the badge",KINDS.slice(1).every((kind)=>CSS.indexOf(".hg-kind-"+kind+" .hg-glyph { color: var(--hg-on-"+kind+"); }")>=0)&&CSS.indexOf(".hg-node.is-focus .hg-shape {")>=0&&CSS.indexOf(".hg-node:hover .hg-shape {")>=0)
check("css hides glyphs only when zoomed far out",CSS.indexOf(".hg-glyphs-off .hg-glyph, .hg-glyphs-off .hg-owned-glyph { display: none; }")>=0)
check("css has one rule per line and no blank lines",CSS.trimEnd().split("\n").every((line)=>line.trim().length>0&&count(line,"{")===count(line,"}")))
console.log(failed?"FAIL "+failed+" of "+(passed+failed):"ok "+passed+" checks")
process.exit(failed?1:0)
