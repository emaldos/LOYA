const OGS_CARD_SCALE=1.15
const OGS_CARD_WIDTH=98
const OGS_CARD_HEIGHT=60
const OGS_CARD_CAP=160
const OGS_CARD_CAP_WEBKIT=60
const OGS_THUMB_SCALE=0.5
const OGS_THUMBS_MAX=320
const OGS_THUMB_BYTES_MAX=400000
const OGS_HISTORY_MAX=60
const OGS_IMAGE_BYTES_MAX=10*1024*1024
const OGS_FILE_BYTES_MAX=50*1024*1024
const OGS_DROP_FILES_MAX=12
const OGS_VALUE_MAX=300
const OGS_IMAGE_EXTENSIONS=["png","jpg","jpeg","gif","webp","bmp"]
const OGS_TOOL_EXTENSIONS=["json","jsonl","ndjson","xml","csv","txt","log","nmap","gnmap"]
const OGS_NEW_TYPES=["text","person","organization","email","username","account","phone","domain","host","asn","certificate","document","image","breach"]
const OGS_LINKED_TYPES={person:["account","email","phone","image","username"],organization:["person","domain","account"],target:["person","domain","account"],domain:["host","email","subdomain"],host:["domain","asn","certificate"],email:["person","account","breach"],account:["person","username","image"],username:["person","account"],phone:["person"],image:["person","document"],document:["person","organization"],breach:["email","account"],asn:["host","organization"],certificate:["domain","host"],text:["person","account","email","domain","host"]}
const OGS_LINKED_DEFAULT=["text","person","account","email","domain","host","document","image"]
const OGS_TYPE_LABELS={subdomain:"Subdomain"}
const OGS_PAIR_RELATIONS={"person>organization":"works_for","person>target":"works_for","person>email":"has_email","person>phone":"has_phone","person>account":"has_account","person>username":"uses_username","person>document":"authored","person>image":"appears_in","organization>domain":"owns_domain","target>domain":"owns_domain","organization>account":"has_account","organization>email":"has_email","organization>phone":"has_phone","domain>organization":"registered_to","domain>person":"registered_to","domain>host":"resolves_to","domain>domain":"related_to","host>asn":"announced_by","certificate>domain":"issued_for","certificate>host":"issued_for","account>username":"uses_username","account>image":"appears_in","email>breach":"appears_in","account>breach":"appears_in","username>breach":"appears_in","document>organization":"mentions","document>person":"mentions","image>document":"appears_in","person>person":"related_to","account>account":"same_as","username>username":"same_as","email>email":"same_as"}
const OGS_ALIGN_MODES=[{id:"left",label:"Align left",icon:"osg-align-left"},{id:"center",label:"Align centers",icon:"osg-align-center"},{id:"right",label:"Align right",icon:"osg-align-right"},{id:"top",label:"Align top",icon:"osg-align-top"},{id:"middle",label:"Align middles",icon:"osg-align-middle"},{id:"bottom",label:"Align bottom",icon:"osg-align-bottom"},{id:"spread-horizontal",label:"Space evenly, left to right",icon:"osg-spread-horizontal",least:3},{id:"spread-vertical",label:"Space evenly, top to bottom",icon:"osg-spread-vertical",least:3}]
function ogsCore(){return typeof LoyaOsintCore!=="undefined"?LoyaOsintCore:require("../pages/osint_core.js")}
function ogsText(value){return value===undefined||value===null?"":String(value)}
function ogsCleanValue(value){return ogsText(value).replace(/[\u0000-\u001f\u007f]+/g," ").replace(/\s+/g," ").trim().slice(0,OGS_VALUE_MAX)}
function ogsTypeInfo(key){
const core=ogsCore()
const id=ogsText(key).trim().toLowerCase()
const info=core.oscType(id)
return {key:id,type:info.id,label:Object.prototype.hasOwnProperty.call(OGS_TYPE_LABELS,id)?OGS_TYPE_LABELS[id]:info.label,icon:info.icon}
}
function ogsNewTypes(){return OGS_NEW_TYPES.map(ogsTypeInfo)}
function ogsLinkedTypes(raw,type){
const core=ogsCore()
const seen=new Set(),out=[]
const add=(key,label)=>{const info=ogsTypeInfo(key);if(!info.key||seen.has(info.key)||!/^[a-z_]{1,40}$/.test(info.key))return;seen.add(info.key);out.push(label?Object.assign(info,{label:ogsText(label).slice(0,40)}):info)}
core.oscList(raw&&raw.types).slice(0,24).forEach((item)=>{if(item&&typeof item==="object")add(item.key,item.label);else add(item,"")})
if(!out.length){const id=core.oscTypeId(type);(Object.prototype.hasOwnProperty.call(OGS_LINKED_TYPES,id)?OGS_LINKED_TYPES[id]:OGS_LINKED_DEFAULT).forEach((key)=>add(key,""))}
return out
}
function ogsPairRelation(fromType,toType){
const core=ogsCore()
const from=core.oscTypeId(fromType),to=core.oscTypeId(toType)
const direct=OGS_PAIR_RELATIONS[from+">"+to]
if(direct)return {suggested:direct,reversed:false}
const back=OGS_PAIR_RELATIONS[to+">"+from]
if(back&&core.OSC_SYMMETRIC.indexOf(back)<0)return {suggested:back,reversed:true}
if(to==="document"||to==="image"||to==="breach")return {suggested:"appears_in",reversed:false}
return {suggested:"related_to",reversed:false}
}
function ogsRelations(raw,fromType,toType){
const core=ogsCore()
const fallback=ogsPairRelation(fromType,toType)
const seen=new Set(),relations=[]
const add=(key,label,reverse)=>{const id=ogsText(key).trim();if(!/^[a-z_]{1,40}$/.test(id)||seen.has(id))return;seen.add(id);relations.push({key:id,label:ogsText(label).slice(0,60)||core.oscRelationLabel(id),reverse:reverse===true&&core.OSC_SYMMETRIC.indexOf(id)<0})}
core.oscList(raw&&raw.relations).slice(0,40).forEach((item)=>{if(item&&typeof item==="object")add(item.key,item.label,item.reverse)})
const answered=relations.length>0
if(!answered){add(fallback.suggested,"",fallback.reversed);core.OSC_RELATIONS.forEach((id)=>add(id,"",false))}
const wanted=ogsText(raw&&raw.suggested)
const suggested=answered&&seen.has(wanted)?wanted:answered?relations[0].key:fallback.suggested
return {relations,suggested,reversed:ogsRelationReversed(relations,suggested),fromBackend:answered}
}
function ogsRelationReversed(relations,key){const found=(relations||[]).find((item)=>item.key===key);return !!(found&&found.reverse)}
function ogsLod(scale,drawn,webkit){
const zoom=Number(scale)||0
if(zoom>=OGS_CARD_SCALE)return {level:"card",cap:webkit?OGS_CARD_CAP_WEBKIT:OGS_CARD_CAP,thumbs:true}
return {level:zoom<0.2?"dot":"node",cap:0,thumbs:zoom>=OGS_THUMB_SCALE&&(drawn||0)<=(webkit?240:600)}
}
function ogsFit(text,limit){
const value=ogsText(text),cap=Math.max(1,Math.floor(Number(limit)||1))
return value.length<=cap?value:value.slice(0,Math.max(1,cap-1)).replace(/\s+$/,"")+"\u2026"
}
function ogsWrap(text,width,lines){
const words=ogsText(text).split(/\s+/).filter(Boolean),cap=Math.max(4,Math.floor(width)),most=Math.max(1,lines||2)
const out=[]
let line=""
for(let index=0;index<words.length;index++){
const word=words[index].length>cap?words[index].slice(0,cap-1)+"\u2026":words[index]
const next=line?line+" "+word:word
if(next.length<=cap){line=next;continue}
out.push(line)
line=word
if(out.length===most-1){const rest=[line].concat(words.slice(index+1)).join(" ");out.push(ogsFit(rest,cap));return out}
}
if(line)out.push(line)
return out.slice(0,most)
}
function ogsCard(node,entity,reveal){
const core=ogsCore()
const known=entity||{}
const info=core.oscType(node.type)
const toSort=known.to_sort===true||node.type==="text"
const handle=core.oscHandleText(known,reveal)
const fields=known.ref?core.oscKeyFields(known,reveal===true,2):[]
const platform=known.fields?core.oscValues(known.fields.platform).join(", "):""
let sub=handle
if(sub&&platform&&platform.toLowerCase()!==sub.toLowerCase())sub+=" \u00b7 "+platform
if(!sub&&fields.length)sub=fields[0].value
if(!sub)sub=toSort?"To sort":info.label
const tags=core.oscList(known.tags).map(ogsText).filter(Boolean).map((tag)=>tag.charAt(0)==="#"?tag:"#"+tag)
const counts=[]
if(node.degree)counts.push(core.oscPlural(node.degree,"link"))
if(node.loot)counts.push(core.oscPlural(node.loot,"credential"))
const completeness=typeof known.completeness==="number"?known.completeness:-1
return {title:node.text||info.label,sub,tags,counts,meta:tags.slice(0,3).join(" ")||counts.join(" \u00b7 "),toSort,completeness,missing:core.oscList(known.missing).map(ogsText),thumbnail:known.thumbnail===true&&!(known.personal===true&&reveal!==true),handle,platform,typeLabel:toSort?"Text, to sort":info.label}
}
function ogsRing(completeness){
const value=Number(completeness)
if(!isFinite(value)||value<0)return null
const share=Math.max(0,Math.min(100,value))/100
return {share,start:-Math.PI/2,end:-Math.PI/2+Math.PI*2*share,tone:share>=0.8?"ok":share>=0.4?"warn":"low"}
}
function ogsCardHit(ids,positions,pointX,pointY){
let best="",bestDistance=Infinity
ids.forEach((id)=>{
const point=positions[id]
if(!point)return
const deltaX=Math.abs(point[0]-pointX),deltaY=Math.abs(point[1]-pointY)
if(deltaX>OGS_CARD_WIDTH/2||deltaY>OGS_CARD_HEIGHT/2)return
const distance=deltaX*deltaX+deltaY*deltaY
if(distance<bestDistance){best=id;bestDistance=distance}
})
return best
}
function ogsBoxPick(nodes,positions,view,box){
const left=Math.min(box.x1,box.x2),right=Math.max(box.x1,box.x2),top=Math.min(box.y1,box.y2),bottom=Math.max(box.y1,box.y2)
const out=[]
;(nodes||[]).forEach((node)=>{
if(node.cluster)return
const point=positions[node.id]
if(!point)return
const x=point[0]*view.scale+view.x,y=point[1]*view.scale+view.y
if(x>=left&&x<=right&&y>=top&&y<=bottom)out.push(node.id)
})
return out
}
function ogsAlign(ids,positions,mode){
const list=(ids||[]).filter((id)=>positions[id])
const out={}
if(list.length<2)return out
const xs=list.map((id)=>positions[id][0]),ys=list.map((id)=>positions[id][1])
const minX=Math.min.apply(null,xs),maxX=Math.max.apply(null,xs),minY=Math.min.apply(null,ys),maxY=Math.max.apply(null,ys)
const round=(value)=>Math.round(value*10)/10
if(mode==="spread-horizontal"||mode==="spread-vertical"){
if(list.length<3)return out
const axis=mode==="spread-horizontal"?0:1
const order=list.slice().sort((first,second)=>positions[first][axis]-positions[second][axis]||(first<second?-1:1))
const low=axis?minY:minX,high=axis?maxY:maxX,step=(high-low)/(order.length-1)
order.forEach((id,position)=>{const point=positions[id].slice();point[axis]=round(low+step*position);out[id]=point})
return out
}
list.forEach((id)=>{
const point=positions[id]
if(mode==="left")out[id]=[round(minX),point[1]]
else if(mode==="right")out[id]=[round(maxX),point[1]]
else if(mode==="center")out[id]=[round((minX+maxX)/2),point[1]]
else if(mode==="top")out[id]=[point[0],round(minY)]
else if(mode==="bottom")out[id]=[point[0],round(maxY)]
else if(mode==="middle")out[id]=[point[0],round((minY+maxY)/2)]
})
return out
}
function ogsFreeSpot(wanted,positions,gapX,gapY){
const stepX=gapX||108,stepY=gapY||66
const taken=Object.keys(positions||{}).map((id)=>positions[id])
const free=(x,y)=>!taken.some((point)=>Math.abs(point[0]-x)<stepX*0.8&&Math.abs(point[1]-y)<stepY*0.8)
if(free(wanted[0],wanted[1]))return [wanted[0],wanted[1]]
for(let ring=1;ring<=6;ring++){
for(let step=0;step<ring*8;step++){
const angle=Math.PI*2*step/(ring*8)
const x=Math.round((wanted[0]+Math.cos(angle)*stepX*ring)*10)/10,y=Math.round((wanted[1]+Math.sin(angle)*stepY*ring)*10)/10
if(free(x,y))return [x,y]
}
}
return [wanted[0]+stepX,wanted[1]+stepY]
}
function ogsNextTo(source,positions,gapX,gapY){
const stepX=gapX||108
return ogsFreeSpot([source[0]+stepX*1.25,source[1]],positions,gapX,gapY)
}
function ogsExtension(name){const found=/\.([a-z0-9]{1,8})$/i.exec(ogsText(name));return found?found[1].toLowerCase():""}
function ogsSizeText(bytes){
const size=Number(bytes)||0
if(size>=1024*1024)return (Math.round(size/1024/1024*10)/10)+" MB"
if(size>=1024)return Math.round(size/1024)+" KB"
return size+" B"
}
function ogsClassifyFile(file){
const name=ogsText(file&&file.name)||"file",size=Number(file&&file.size)||0,mime=ogsText(file&&file.type).toLowerCase()
const extension=ogsExtension(name)
const image=OGS_IMAGE_EXTENSIONS.indexOf(extension)>=0||(!extension&&/^image\/(png|jpeg|gif|webp|bmp)$/.test(mime))
const kind=image?"image":OGS_TOOL_EXTENSIONS.indexOf(extension)>=0?"tool":"document"
let error=""
if(!size)error=name+" is empty"
else if(kind==="image"&&size>OGS_IMAGE_BYTES_MAX)error=name+" is "+ogsSizeText(size)+". Images can be up to "+ogsSizeText(OGS_IMAGE_BYTES_MAX)
else if(kind==="tool"&&size>OGS_FILE_BYTES_MAX)error=name+" is "+ogsSizeText(size)+". Tool output can be up to "+ogsSizeText(OGS_FILE_BYTES_MAX)
return {kind,name,size,extension,error}
}
function ogsDropPlan(files){
const plan={images:[],tool:null,documents:[],errors:[],extra:0,toolsSkipped:0}
;(files||[]).forEach((file,position)=>{
if(position>=OGS_DROP_FILES_MAX){plan.extra++;return}
const found=ogsClassifyFile(file)
if(found.error){plan.errors.push(found.error);return}
if(found.kind==="image")plan.images.push(file)
else if(found.kind==="tool"){if(plan.tool)plan.toolsSkipped++;else plan.tool=file}
else plan.documents.push(file)
})
return plan
}
function ogsDropHint(count,nodeText){
if(nodeText)return "Drop to attach to "+nodeText
return count>1?"Drop "+count+" files to add them to the graph":"Drop to add it to the graph"
}
function ogsDataUri(value){
const text=ogsText(value)
return text.length<=OGS_THUMB_BYTES_MAX&&/^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(text)?text:""
}
function ogsDetectBest(raw){
const core=ogsCore()
const ranks={sure:3,likely:2,maybe:1}
let best=null
core.oscList(raw&&raw.matches).slice(0,12).forEach((item)=>{
if(!item||typeof item!=="object")return
const confidence=Object.prototype.hasOwnProperty.call(ranks,item.confidence)?item.confidence:"maybe"
const key=ogsText(item.type).trim().toLowerCase()
if(!/^[a-z_]{1,40}$/.test(key))return
if(!best||ranks[confidence]>ranks[best.confidence])best={key,type:core.oscTypeId(key),confidence,label:ogsText(item.label).slice(0,80),normalized:ogsCleanValue(item.normalized),reason:ogsText(item.reason).slice(0,160)}
})
return best
}
function ogsHistory(limit){
const cap=limit||OGS_HISTORY_MAX
const state={done:[],undone:[]}
return {
push(entry){if(!entry)return;state.done.push(entry);if(state.done.length>cap)state.done.shift();state.undone=[]},
takeUndo(){return state.done.pop()||null},
takeRedo(){return state.undone.pop()||null},
putUndone(entry){if(entry)state.undone.push(entry)},
putDone(entry){if(entry){state.done.push(entry);if(state.done.length>cap)state.done.shift()}},
canUndo(){return state.done.length>0},
canRedo(){return state.undone.length>0},
peekUndo(){return state.done[state.done.length-1]||null},
peekRedo(){return state.undone[state.undone.length-1]||null},
clear(){state.done=[];state.undone=[]},
size(){return state.done.length}
}
}
function ogsEntryLabel(entry){
if(!entry)return ""
if(entry.kind==="move"||entry.kind==="organize")return entry.label||entry.kind
if(entry.kind==="create")return "new node"
if(entry.kind==="links")return entry.links.length===1?"link":entry.links.length+" links"
if(entry.kind==="frame")return entry.added?"frame":"frame removal"
if(entry.kind==="reference")return entry.label||"reference"
return entry.kind
}
function ogsCreatePayload(targetId,type,value,position,link){
const payload={target_id:ogsText(targetId),type:ogsText(type),value:ogsCleanValue(value),fields:{}}
if(Array.isArray(position)&&isFinite(position[0])&&isFinite(position[1]))payload.position={x:Math.round(position[0]*10)/10,y:Math.round(position[1]*10)/10}
if(link&&link.to_ref)payload.link={to_ref:ogsText(link.to_ref),relation:ogsText(link.relation)||"related_to",direction:link.reversed===true?"out":"in"}
return payload
}
function ogsPairText(count){return count===2?"Link these two?":count+" selected"}
const LoyaOsintStudioCore={OGS_CARD_SCALE,OGS_CARD_WIDTH,OGS_CARD_HEIGHT,OGS_CARD_CAP,OGS_CARD_CAP_WEBKIT,OGS_HISTORY_MAX,OGS_IMAGE_BYTES_MAX,OGS_FILE_BYTES_MAX,OGS_DROP_FILES_MAX,OGS_VALUE_MAX,OGS_NEW_TYPES,OGS_LINKED_TYPES,OGS_ALIGN_MODES,OGS_THUMBS_MAX,ogsCleanValue,ogsTypeInfo,ogsNewTypes,ogsLinkedTypes,ogsPairRelation,ogsRelations,ogsRelationReversed,ogsLod,ogsFit,ogsWrap,ogsCard,ogsRing,ogsCardHit,ogsBoxPick,ogsAlign,ogsFreeSpot,ogsNextTo,ogsExtension,ogsSizeText,ogsClassifyFile,ogsDropPlan,ogsDropHint,ogsDataUri,ogsDetectBest,ogsHistory,ogsEntryLabel,ogsCreatePayload,ogsPairText}
if(typeof window!=="undefined")window.LoyaOsintStudioCore=LoyaOsintStudioCore
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaOsintStudioCore
