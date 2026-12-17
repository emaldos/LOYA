const OBC_TOP=""
const OBC_ALL="all"
const OBC_BUILTIN_FOLDER="builtin:connections"
const OBC_BUILTIN_PREFIX="cat:"
const OBC_NETWORK="cat:network"
const OBC_CANVAS="canvas"
const OBC_NAME_MAX=80
const OBC_QUERY_MAX=80
const OBC_ITEMS_MAX=2000
const OBC_PINS_MAX=4000
const OBC_COORDINATE_MAX=1000000
const OBC_COLUMNS=2
const OBC_PAGE=50
const OBC_SAVE_DELAY=700
const OBC_SEARCH_DELAY=220
const OBC_REF_PATTERN=/^(?:rec:[a-z_]{1,40}:r_[0-9a-f]{12}|val:[a-z_]{1,40}\.[a-z0-9_]{1,60}:v_[0-9a-f]{12}|tgt:[A-Za-z0-9_.-]{1,120}|loot:[0-9]{1,12}|ev:[A-Za-z0-9_.-]{1,80}|fnd:[A-Za-z0-9_.:-]{1,120}|note:[0-9]{1,12}|txt:[0-9]{1,12}|hg:[a-z]:[0-9a-f]{12}|phys:pi_[0-9a-f]{16})$/
const OBC_KINDS=[{id:"hosts",label:"Hosts and devices",icon:"osint-host"},{id:"services",label:"Ports and services",icon:"osint-service"},{id:"subnets",label:"Subnets",icon:"osint-segment"},{id:"domains",label:"Domains and subdomains",icon:"osint-domain"},{id:"accounts",label:"Accounts",icon:"osint-account"},{id:"findings",label:"Findings",icon:"osint-finding"},{id:"loot",label:"Loot, names only",icon:"osint-credential"},{id:"physical",label:"Physical Map items",icon:"physical"},{id:"osint",label:"Other OSINT items",icon:"osint-graph"}]
const OBC_RELATIONS={"host>service":"runs_service","host>segment":"in_segment","finding>host":"affects","finding>service":"found_on","person>host":"works_on","host>domain":"in_domain","domain>host":"resolves_to","person>account":"has_account","person>email":"has_email","person>phone":"has_phone","person>username":"uses_username","organization>domain":"owns_domain","person>organization":"works_for","person>physical":"located_at","organization>physical":"located_at","host>physical":"located_at"}
const OBC_RELATION_LABELS={runs_service:"runs",in_segment:"in segment",affects:"affects",found_on:"found on",works_on:"works on",in_domain:"in domain",resolves_to:"resolves to",has_account:"has account",has_email:"has email",has_phone:"has phone",uses_username:"uses username",owns_domain:"owns domain",works_for:"works for",located_at:"located at",related_to:"related to"}
const OBC_RISK_INK={critical:"danger",high:"danger",medium:"warn"}
function obcText(value){return value===undefined||value===null?"":String(value)}
function obcList(value){return Array.isArray(value)?value:[]}
function obcCount(value){const number=Math.floor(Number(value));return isFinite(number)&&number>0?number:0}
function obcPlural(count,one,many){return count+" "+(count===1?one:many||one+"s")}
function obcIsBuiltin(uid){const text=obcText(uid);return text===OBC_BUILTIN_FOLDER||text.indexOf(OBC_BUILTIN_PREFIX)===0}
function obcCategoryOf(uid){const text=obcText(uid);return text.indexOf(OBC_BUILTIN_PREFIX)===0?text.slice(OBC_BUILTIN_PREFIX.length):""}
function obcFolder(raw){
const source=raw&&typeof raw==="object"?raw:{}
const uid=obcText(source.uid)
return {uid,name:obcText(source.name)||"Folder",parent:obcText(source.parent_uid),depth:Math.max(1,obcCount(source.depth)||1),position:Number(source.position)||0,folders:obcCount(source.folders),layers:obcCount(source.layers),total:obcCount(source.layers_total),builtin:source.builtin===true||obcIsBuiltin(uid),readonly:source.readonly===true||obcIsBuiltin(uid),path:obcList(source.path).map(obcText)}
}
function obcLayer(raw){
const source=raw&&typeof raw==="object"?raw:{}
const uid=obcText(source.uid)
return {uid,name:obcText(source.name)||"Layer",folder:obcText(source.folder_uid),position:Number(source.position)||0,mode:source.view_mode==="3d"?"3d":"2d",category:obcText(source.category),items:Array.isArray(source.items)?source.items.length:obcCount(source.items),links:Array.isArray(source.links)?source.links.length:obcCount(source.links),note:obcText(source.note),hint:obcText(source.hint),builtin:source.builtin===true||obcIsBuiltin(uid),readonly:source.readonly===true||obcIsBuiltin(uid),path:obcList(source.path).map(obcText)}
}
function obcLibrary(raw){
const source=raw&&typeof raw==="object"?raw:{}
const seen=new Set()
const folders=obcList(source.folders).map(obcFolder).filter((folder)=>{if(!folder.uid||seen.has(folder.uid))return false;seen.add(folder.uid);return true})
const taken=new Set()
const layers=obcList(source.layers).map(obcLayer).filter((layer)=>{if(!layer.uid||taken.has(layer.uid))return false;taken.add(layer.uid);return true})
const limits=source.limits&&typeof source.limits==="object"?source.limits:{}
return {folders,layers,limits:{depth:obcCount(limits.depth)||6,layers:obcCount(limits.layers)||500,folders:obcCount(limits.folders)||200,name:obcCount(limits.name)||OBC_NAME_MAX,items:obcCount(limits.items)||OBC_ITEMS_MAX},scan:source.show_scan_data===true}
}
function obcOrder(first,second){return (first.builtin?0:1)-(second.builtin?0:1)||first.position-second.position||first.name.localeCompare(second.name)}
function obcFolderOf(library,uid){return library?library.folders.find((folder)=>folder.uid===uid)||null:null}
function obcLayerOf(library,uid){return library?library.layers.find((layer)=>layer.uid===uid)||null:null}
function obcChildren(library,folderUid){
const parent=obcText(folderUid)
if(!library)return {folders:[],layers:[]}
return {folders:library.folders.filter((folder)=>folder.parent===parent).sort(obcOrder),layers:library.layers.filter((layer)=>layer.folder===parent).sort(obcOrder)}
}
function obcPath(library,folderUid){
const path=[]
let uid=obcText(folderUid),guard=0
while(uid&&guard++<12){
const folder=obcFolderOf(library,uid)
if(!folder)break
path.unshift({uid:folder.uid,name:folder.name})
uid=folder.parent
}
return [{uid:OBC_TOP,name:"All"}].concat(path)
}
function obcPathText(names){return ["All"].concat(obcList(names).map(obcText).filter(Boolean)).join(" / ")}
function obcDescendants(library,uid){
const found=new Set([uid])
let grew=true,guard=0
while(grew&&guard++<12){grew=false;library.folders.forEach((folder)=>{if(found.has(folder.parent)&&!found.has(folder.uid)){found.add(folder.uid);grew=true}})}
return found
}
function obcHeight(library,uid){
const below=library.folders.filter((folder)=>folder.parent===uid)
return 1+below.reduce((most,folder)=>Math.max(most,obcHeight(library,folder.uid)),0)
}
function obcMoveTargets(library,kind,uid){
if(!library)return []
const moving=kind==="folder"?obcFolderOf(library,uid):obcLayerOf(library,uid)
if(!moving||moving.builtin)return []
const blocked=kind==="folder"?obcDescendants(library,uid):new Set()
const height=kind==="folder"?obcHeight(library,uid):0
const current=kind==="folder"?moving.parent:moving.folder
const out=current===OBC_TOP?[]:[{uid:OBC_TOP,label:"All (top level)"}]
library.folders.filter((folder)=>!folder.builtin&&!blocked.has(folder.uid)&&folder.uid!==current&&folder.depth+height<=library.limits.depth).map((folder)=>({uid:folder.uid,label:obcPath(library,folder.uid).slice(1).map((step)=>step.name).join(" / ")})).sort((first,second)=>first.label.localeCompare(second.label)).forEach((row)=>out.push(row))
return out
}
function obcCleanName(value){return obcText(value).replace(/[\u0000-\u001f\u007f]+/g," ").replace(/\s+/g," ").trim()}
function obcNameError(value,siblings,skip,limit){
const name=obcCleanName(value),cap=obcCount(limit)||OBC_NAME_MAX
if(!name||name.length>cap)return "A name has 1 to "+cap+" characters."
if(obcList(siblings).some((row)=>row.uid!==skip&&row.name.toLowerCase()===name.toLowerCase()))return "That name is already used here."
return ""
}
function obcFreeName(base,siblings){
const taken=new Set(obcList(siblings).map((row)=>row.name.toLowerCase()))
const stem=obcCleanName(base)||"Layer"
if(!taken.has(stem.toLowerCase()))return stem
let number=2
while(taken.has((stem+" "+number).toLowerCase())&&number<1000)number++
return stem+" "+number
}
function obcFolderMeta(folder){return folder.folders?obcPlural(folder.total,"layer")+", "+obcPlural(folder.folders,"folder"):obcPlural(folder.total,"layer")}
function obcLayerMeta(layer,count){return layer.builtin?obcPlural(obcCount(count),"link"):obcPlural(layer.items,"item")}
function obcModeMark(layer){return layer.mode==="3d"?"3D":"2D"}
function obcSearchRows(raw,query){
const source=raw&&typeof raw==="object"?raw:{}
const rows=[]
obcList(source.folders).forEach((item)=>{const folder=obcFolder(item);if(folder.uid)rows.push({kind:"folder",uid:folder.uid,name:folder.name,where:obcPathText(folder.path),builtin:folder.builtin,row:folder})})
obcList(source.layers).forEach((item)=>{const layer=obcLayer(item);if(layer.uid)rows.push({kind:"layer",uid:layer.uid,name:layer.name,where:obcPathText(layer.path),builtin:layer.builtin,row:layer})})
return {query:obcText(source.query||query),rows}
}
function obcLocalSearch(library,query){
const wanted=obcText(query).trim().toLowerCase().slice(0,OBC_QUERY_MAX)
if(!library||!wanted)return {query:wanted,rows:[]}
const names=(uid)=>obcPath(library,uid).slice(1).map((step)=>step.name)
const rows=[]
library.folders.filter((folder)=>folder.name.toLowerCase().indexOf(wanted)>=0).sort(obcOrder).forEach((folder)=>rows.push({kind:"folder",uid:folder.uid,name:folder.name,where:obcPathText(names(folder.parent)),builtin:folder.builtin,row:folder}))
library.layers.filter((layer)=>layer.name.toLowerCase().indexOf(wanted)>=0).sort(obcOrder).forEach((layer)=>rows.push({kind:"layer",uid:layer.uid,name:layer.name,where:obcPathText(names(layer.folder)),builtin:layer.builtin,row:layer}))
return {query:wanted,rows}
}
function obcGridStep(index,key,count,columns){
const total=obcCount(count),wide=Math.max(1,obcCount(columns)||1)
if(!total)return -1
const at=Math.max(0,Math.min(total-1,Number(index)||0))
if(key==="Home")return 0
if(key==="End")return total-1
if(key==="ArrowRight")return Math.min(total-1,at+1)
if(key==="ArrowLeft")return Math.max(0,at-1)
if(key==="ArrowDown")return at+wide<total?at+wide:at
if(key==="ArrowUp")return at-wide>=0?at-wide:at
return at
}
function obcCleanPins(pins){
const out={}
if(!pins||typeof pins!=="object")return out
let kept=0
Object.keys(pins).forEach((id)=>{
const point=pins[id]
if(kept>=OBC_PINS_MAX||!OBC_REF_PATTERN.test(id)||!Array.isArray(point)||point.length<2||point.length>3)return
const values=point.map(Number)
if(point.some((value)=>value===null||typeof value==="boolean")||values.some((value)=>!isFinite(value)||Math.abs(value)>OBC_COORDINATE_MAX))return
out[id]=values.map((value)=>Math.round(value*10)/10)
kept++
})
return out
}
function obcPinsFlat(pins){
const out={}
const clean=obcCleanPins(pins)
Object.keys(clean).forEach((id)=>{out[id]=clean[id].slice(0,2)})
return out
}
function obcFilters(raw){
const source=raw&&typeof raw==="object"?raw:{}
return {hide_derived:source.hide_derived===true,hide_services:source.hide_services===true,boxes:source.boxes===true}
}
function obcSavePayload(targetId,uid,state){
const info=state||{}
const payload={target_id:obcText(targetId),uid:obcText(uid)}
if(info.pins!==undefined)payload.pins=obcCleanPins(info.pins)
if(info.filters!==undefined)payload.filters=obcFilters(info.filters)
if(info.mode!==undefined)payload.view_mode=info.mode==="3d"?"3d":"2d"
if(info.category!==undefined)payload.category=info.category===OBC_ALL?"":obcText(info.category)
return payload
}
function obcNewLayer(targetId,name,folderUid,state){
const info=state||{}
const items=[]
const seen=new Set()
obcList(info.items).forEach((id)=>{const ref=obcText(id);if(items.length<OBC_ITEMS_MAX&&OBC_REF_PATTERN.test(ref)&&!seen.has(ref)){seen.add(ref);items.push(ref)}})
const pins=obcCleanPins(info.pins)
Object.keys(pins).forEach((id)=>{if(!seen.has(id))delete pins[id]})
const folder=obcText(folderUid)
return {target_id:obcText(targetId),name:obcCleanName(name),folder_uid:obcIsBuiltin(folder)?OBC_TOP:folder,items,pins,filters:obcFilters(info.filters),view_mode:info.mode==="3d"?"3d":"2d",category:!info.category||info.category===OBC_ALL?"":obcText(info.category)}
}
function obcSource(payload,options){
const source=payload&&typeof payload==="object"?payload:{}
const settings=options||{}
const layer=source.layer&&typeof source.layer==="object"?source.layer:{}
const flags={}
const nodes=obcList(source.nodes).filter((node)=>node&&typeof node==="object"&&node.id).map((node)=>{
const id=obcText(node.id)
const network=node.network&&typeof node.network==="object"?node.network:null
flags[id]={reference:node.reference===true,missing:node.missing===true,network}
return Object.assign({},node,{origin:node.origin==="host"||node.origin==="both"?node.origin:"osint"})
})
const layerLinks=new Set()
const edges=obcList(source.edges).filter((edge)=>edge&&typeof edge==="object").map((edge)=>{
const id=obcText(edge.id)
if(edge.origin==="layer"){layerLinks.add(id);return Object.assign({},edge,{origin:"stored"})}
if(edge.origin==="physical")return Object.assign({},edge,{origin:"host"})
return edge
})
return {raw:{root:settings.keepRoot===false?"":obcText(source.root),nodes,edges,total_nodes:nodes.length,layout:{pins:obcPinsFlat(layer.pins),storable:settings.storable!==false,key:obcText(layer.uid)}},flags,layerLinks,notes:obcList(source.notes).map(obcText).filter(Boolean),missing:obcList(source.missing).map(obcText)}
}
function obcNetworkSource(view,rootNode){
const source=view&&typeof view==="object"?view:{}
const nodes=obcList(source.nodes).filter((node)=>node&&node.id&&node.network)
const shown=new Set(nodes.map((node)=>obcText(node.id)))
const edges=obcList(source.edges).filter((edge)=>edge&&shown.has(obcText(edge.from))&&shown.has(obcText(edge.to)))
const root=rootNode&&rootNode.id&&nodes.length&&!shown.has(obcText(rootNode.id))?rootNode:null
const extra=[]
if(root){
const grouped=new Set()
edges.forEach((edge)=>{if(edge.relation==="in_segment")grouped.add(obcText(edge.from))})
nodes.forEach((node)=>{
const role=node.network.role
if(role==="subnet"||(role==="device"&&!grouped.has(obcText(node.id))))extra.push({id:"scope|"+obcText(node.id),from:obcText(root.id),to:obcText(node.id),relation:"related_to",label:"in scope",origin:"structural",confidence:"unrated",category:"network"})
})
}
const prepared=obcSource({layer:{uid:OBC_NETWORK,pins:{}},nodes:root?[root].concat(nodes):nodes,edges:extra.concat(edges),root:root?obcText(root.id):""})
return prepared
}
function obcLayerDiff(layer,current){
const stored=layer&&typeof layer==="object"?layer:{}
const now=current||{}
const patch={}
const mode=now.mode==="3d"?"3d":"2d"
if(mode!==(stored.view_mode==="3d"?"3d":"2d"))patch.mode=mode
const category=!now.category||now.category===OBC_ALL?"":obcText(now.category)
if(category!==obcText(stored.category))patch.category=category
const filters=obcFilters(now.filters)
if(JSON.stringify(filters)!==JSON.stringify(obcFilters(stored.filters)))patch.filters=filters
return Object.keys(patch).length?patch:null
}
function obcDeviceTitle(node){
const network=node&&node.network
const name=network?obcText(network.hostname)||obcText(obcList(network.names)[0]):""
return name||obcText(node&&(node.label||node.text))
}
function obcDeviceSub(network){
if(!network||typeof network!=="object")return ""
if(network.role==="device"){
const parts=[obcText(network.ip)||obcText(obcList(network.ips)[0]),obcText(network.os)].filter(Boolean)
return parts.join(" · ")
}
if(network.role==="port")return [obcText(network.version),network.stale===true?"stale":""].filter(Boolean).join(" · ")
if(network.role==="subnet")return obcPlural(obcList(network.members).length,"device")
return ""
}
function obcRiskInk(network){return network&&network.role==="port"?OBC_RISK_INK[obcText(network.risk)]||"":""}
function obcDecorate(graph,prepared){
if(!graph||!prepared)return graph
graph.nodes.forEach((node)=>{
const flag=prepared.flags[node.id]
if(!flag)return
if(flag.reference)node.reference=true
if(flag.missing){node.missing=true;node.ink="dim";node.text="(no longer in the profile)"}
if(flag.network){
node.network=flag.network
const ink=obcRiskInk(flag.network)
if(ink)node.ink=ink
if(flag.network.role==="device"&&!node.masked){const title=obcDeviceTitle(node);if(title)node.text=title}
if(flag.network.role==="port"&&flag.network.finding===true)node.flagged=true
}
})
graph.edges.forEach((edge)=>{if(prepared.layerLinks.has(edge.linkId)){edge.layerLink=true}})
return graph
}
function obcNetworkTier(node,most){
const network=node&&node.network
if(!network||network.role!=="device")return network?3:0
const ports=obcCount(network.ports)
return (ports>0&&ports>=obcCount(most))||network.owned===true||obcCount(network.findings)>0?1:2
}
function obcSubnetRings(nodes,positions,reachOf){
const rings=[]
const spots=positions||{}
obcList(nodes).forEach((node)=>{
const network=node&&node.network
if(!network||network.role!=="subnet")return
const ids=[node.id].concat(obcList(network.members)).filter((id)=>Array.isArray(spots[id]))
if(ids.length<2)return
let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity
ids.forEach((id)=>{left=Math.min(left,spots[id][0]);right=Math.max(right,spots[id][0]);top=Math.min(top,spots[id][1]);bottom=Math.max(bottom,spots[id][1])})
const x=(left+right)/2,y=(top+bottom)/2
let radius=0
ids.forEach((id)=>{const reach=typeof reachOf==="function"?Number(reachOf(id))||0:14;radius=Math.max(radius,Math.hypot(spots[id][0]-x,spots[id][1]-y)+reach)})
rings.push({id:node.id,label:obcText(node.text||node.label),count:ids.length-1,x:Math.round(x*10)/10,y:Math.round(y*10)/10,radius:Math.round((radius+26)*10)/10})
})
return rings
}
function obcNetworkStatus(view){
const source=view&&typeof view==="object"?view:{}
const counts=source.counts&&typeof source.counts==="object"?source.counts:{},available=source.available&&typeof source.available==="object"?source.available:{}
const devices=obcCount(counts.devices),ports=obcCount(counts.ports),subnets=obcCount(counts.subnets)
if(!devices&&!ports&&!subnets){
const waiting=obcCount(available.devices)
if(source.show_scan_data===true||!waiting)return "No scan data in this profile yet. Import an nmap scan or add hosts to the profile."
return obcPlural(waiting,"device")+" in the scan data. Turn Show scan data on, or drag hosts from your data."
}
const parts=[obcPlural(devices,"device"),obcPlural(ports,"port"),obcPlural(subnets,"subnet")]
if(obcCount(counts.findings))parts.push(obcPlural(obcCount(counts.findings),"port")+" with a finding")
return parts.join(", ")
}
function obcMatches(answer){
const source=answer&&typeof answer==="object"?answer:{}
const found=new Set()
obcList(source.items).forEach((item)=>{if(item&&item.ref)found.add(obcText(item.ref))})
obcList(source.links).forEach((link)=>{if(!link)return;if(link.from)found.add(obcText(link.from));if(link.to)found.add(obcText(link.to))})
return found
}
function obcGraphMatches(nodes,edges,query){
const wanted=obcText(query).trim().toLowerCase().slice(0,OBC_QUERY_MAX)
const found=new Set()
if(!wanted)return found
obcList(nodes).forEach((node)=>{if(node&&!node.cluster&&(obcText(node.text)+" "+obcText(node.label)+" "+obcText(node.type)+" "+obcDeviceSub(node.network)).toLowerCase().indexOf(wanted)>=0)found.add(node.id)})
obcList(edges).forEach((edge)=>{if(edge&&edge.origin!=="cluster"&&(obcText(edge.label)+" "+obcText(edge.relation).replace(/_/g," ")+" "+obcText(edge.note)).toLowerCase().indexOf(wanted)>=0){found.add(edge.source);found.add(edge.target)}})
return found
}
function obcRecord(raw){
const source=raw&&typeof raw==="object"?raw:{}
const link=(value)=>value&&typeof value==="object"&&value.ref?{target_id:obcText(value.target_id),ref:obcText(value.ref)}:null
return {ref:obcText(source.ref),kind:obcText(source.kind),type:obcText(source.type)||"other",label:obcText(source.label)||obcText(source.ref),sub:obcText(source.sub),personal:source.personal===true,masked:source.masked===true,onLayer:source.on_layer===true,parent:obcText(source.parent),children:obcCount(source.children),hostRef:link(source.host_ref),personRef:link(source.person_ref),accountRef:link(source.account_ref),detail:source.detail&&typeof source.detail==="object"?source.detail:{}}
}
function obcDataGroups(raw){
const source=raw&&typeof raw==="object"?raw:{}
const given=new Map(obcList(source.kinds).filter((kind)=>kind&&kind.id).map((kind)=>[obcText(kind.id),kind]))
const groups=OBC_KINDS.map((kind)=>{
const found=given.get(kind.id)||{}
const records=obcList(found.records).map(obcRecord).filter((record)=>record.ref)
const next=found.next_offset===null||found.next_offset===undefined?null:obcCount(found.next_offset)
return {id:kind.id,label:obcText(found.label)||kind.label,icon:kind.icon,total:Math.max(obcCount(found.total),records.length),records,next}
})
return {groups,total:groups.reduce((sum,group)=>sum+group.total,0),masked:source.masked===true,note:obcText(source.note)}
}
function obcDataMerge(group,raw){
const page=obcDataGroups({kinds:[Object.assign({},raw&&typeof raw==="object"?raw:{},{id:group.id})]}).groups.find((item)=>item.id===group.id)
const seen=new Set(group.records.map((record)=>record.ref))
return Object.assign({},group,{records:group.records.concat(page.records.filter((record)=>!seen.has(record.ref))),next:page.next,total:Math.max(group.total,page.total)})
}
function obcDataRequest(targetId,layerUid,state){
const info=state||{}
const request={target_id:obcText(targetId),layer_uid:obcText(layerUid)||OBC_CANVAS,reveal:info.reveal===true,limit:OBC_PAGE}
const query=obcText(info.query).trim().slice(0,OBC_QUERY_MAX)
if(query)request.query=query
if(info.kind){request.kind=obcText(info.kind);request.offset=obcCount(info.offset)}
return request
}
function obcRelationFor(fromType,toType){return OBC_RELATIONS[obcText(fromType)+">"+obcText(toType)]||"related_to"}
function obcRelationLabel(relation){return OBC_RELATION_LABELS[relation]||obcText(relation).replace(/_/g," ")}
function obcDropPlan(record,hit,layerUid){
if(!record||!record.ref)return null
const node=hit&&hit.node&&!hit.node.cluster&&!hit.node.missing&&hit.node.id!==record.ref?hit.node:null
const plan={ref:record.ref,layer_uid:obcText(layerUid)||OBC_CANVAS,ask:record.kind==="hosts"&&record.children>0,children:record.children,link_to:"",relation:"",relationLabel:""}
if(node){plan.link_to=node.id;plan.relation=obcRelationFor(node.type,record.type);plan.relationLabel=obcRelationLabel(plan.relation)}
return plan
}
function obcAddRequest(targetId,plan,world,withChildren,reveal){
const request={target_id:obcText(targetId),layer_uid:plan.layer_uid,ref:plan.ref,with_children:withChildren===true,reveal:reveal===true}
if(Array.isArray(world)&&isFinite(world[0])&&isFinite(world[1]))request.position={x:Math.round(world[0]*10)/10,y:Math.round(world[1]*10)/10}
if(plan.link_to){request.link_to=plan.link_to;request.relation=plan.relation}
return request
}
function obcAddedText(answer,label){
const source=answer&&typeof answer==="object"?answer:{}
const added=obcList(source.added).length,already=obcList(source.already).length,children=obcList(source.children).length
const name=obcText(label)||"The record"
if(!added&&already)return name+" is already on this layer"+(source.link?", the link was added":"")
return name+" added as a reference"+(children?" with "+obcPlural(children,"port"):"")+(source.link?", linked":"")
}
function obcLayerUidFor(open){return open&&open.kind==="saved"?open.uid:OBC_CANVAS}
const LoyaOsintLibraryCore={OBC_TOP,OBC_ALL,OBC_BUILTIN_FOLDER,OBC_BUILTIN_PREFIX,OBC_NETWORK,OBC_CANVAS,OBC_NAME_MAX,OBC_ITEMS_MAX,OBC_COLUMNS,OBC_PAGE,OBC_SAVE_DELAY,OBC_SEARCH_DELAY,OBC_REF_PATTERN,OBC_KINDS,OBC_RELATIONS,obcText,obcPlural,obcIsBuiltin,obcCategoryOf,obcFolder,obcLayer,obcLibrary,obcFolderOf,obcLayerOf,obcChildren,obcPath,obcPathText,obcDescendants,obcMoveTargets,obcCleanName,obcNameError,obcFreeName,obcFolderMeta,obcLayerMeta,obcModeMark,obcSearchRows,obcLocalSearch,obcGridStep,obcCleanPins,obcPinsFlat,obcFilters,obcSavePayload,obcNewLayer,obcSource,obcNetworkSource,obcLayerDiff,obcDeviceTitle,obcDeviceSub,obcRiskInk,obcDecorate,obcNetworkTier,obcSubnetRings,obcNetworkStatus,obcMatches,obcGraphMatches,obcRecord,obcDataGroups,obcDataMerge,obcDataRequest,obcRelationFor,obcRelationLabel,obcDropPlan,obcAddRequest,obcAddedText,obcLayerUidFor}
if(typeof window!=="undefined")window.LoyaOsintLibraryCore=LoyaOsintLibraryCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintLibraryCore
