const OGS_DETECT_DELAY=220
const OGS_FRESH_TIME=1600
const OGS_FITS_MAX=3000
const OGS_FRAMES_MAX=40
const OGS_FRAME_TITLE_MAX=60
const ogsFrames=new Map()
const ogs={picked:[],history:ogsHistory(),composer:null,link:null,box:null,carded:new Set(),cardedNext:new Set(),lod:null,cards:new Map(),fits:new Map(),thumbs:new Map(),thumbQueue:[],thumbBusy:0,pair:null,pairToken:0,pairSpot:"",composerSpot:"",dropDepth:0,dropNode:"",dropCount:0,fresh:null,busy:false,webkit:false,pendingImage:null,frameCounter:0,frameShown:[],frameBoxes:[]}
function ogsHas(method){return typeof bridgeResolve==="function"&&!!bridgeResolve("osint."+method)}
function ogsCall(method,payload){return ogv.context?ogv.context.call(method,[payload]):Promise.reject(new Error("The graph is closed"))}
function ogsToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function ogsAccess(){return ogv.context&&ogv.context.access?ogv.context.access:null}
function ogsWriteReason(){const access=ogsAccess();return access?oscWriteReason(access):"The OSINT view is not ready"}
function ogsCreateReason(){return ogsWriteReason()||(ogsHas("node_create")?"":"Creating nodes from the graph is not available in this build")}
function ogsEntity(id){return ogv.context&&ogv.context.byRef?ogv.context.byRef.get(id)||null:null}
function ogsReveal(){return !!(ogv.context&&ogv.context.reveal===true)}
function ogsNodeName(id){const node=ogv.byId.get(id);return node?node.text||oscType(node.type).label:"this item"}
function ogsIsPicked(id){return ogs.picked.indexOf(id)>=0}
function ogsMount(){
const dom=ogv.dom
if(!dom)return
ogs.webkit=document.documentElement.classList.contains("engine-webkit")
ogsResetState()
dom.anchor=ogvElement("i","osg-anchor","",{"aria-hidden":"true"})
dom.pairbar=ogvElement("div","osg-pairbar is-hidden","",{role:"toolbar","aria-label":"Selected items"})
dom.composer=ogvElement("div","osg-composer is-hidden","",{role:"dialog","aria-label":"New node"})
dom.drop=ogvElement("div","osg-drop is-hidden","",{"aria-hidden":"true"})
const dropBox=ogvElement("div","osg-drop-box")
dom.dropTitle=ogvElement("strong","osg-drop-title","Drop to add it to the graph")
dom.dropText=ogvElement("span","osg-drop-text","Images become Image nodes, tool output opens the import preview, other files become Document nodes.")
dropBox.append(osvIcon("osg-drop","osg-drop-icon"),dom.dropTitle,dom.dropText)
dom.drop.appendChild(dropBox)
dom.filePick=ogvElement("input","osg-file","",{type:"file",accept:"image/png,image/jpeg,image/gif,image/webp,image/bmp",tabindex:"-1","aria-hidden":"true"})
dom.stage.append(dom.anchor,dom.pairbar,dom.composer,dom.drop,dom.filePick)
dom.bar.insertBefore(ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),dom.bar.firstChild)
dom.bar.insertBefore(ogvToolButton("node","New node","osg-node-add","New node (N). Right click the graph to place it under the pointer."),dom.bar.firstChild)
dom.bar.append(ogvElement("i","osg-bar-sep","",{"aria-hidden":"true"}),ogvToolButton("undo","","osg-undo","Undo (Ctrl+Z)"),ogvToolButton("redo","","osg-redo","Redo (Ctrl+Y)"))
dom.canvas.setAttribute("aria-label",dom.canvas.getAttribute("aria-label")+" N adds a node, the menu key opens the actions, Shift and Space adds the item to the selection, K links from the item, Ctrl+Z undoes and Ctrl+Y redoes.")
dom.canvas.addEventListener("contextmenu",ogsContextMenu)
dom.stage.addEventListener("dragenter",ogsDragEnter)
dom.stage.addEventListener("dragover",ogsDragOver)
dom.stage.addEventListener("dragleave",ogsDragLeave)
dom.stage.addEventListener("drop",ogsDrop)
dom.filePick.addEventListener("change",ogsFilePicked)
}
function ogsResetState(){
ogs.picked=[];ogs.history=ogsHistory();ogs.composer=null;ogs.link=null;ogs.box=null;ogs.carded=new Set();ogs.cardedNext=new Set();ogs.cards=new Map();ogs.fits=new Map();ogs.thumbs=new Map();ogs.thumbQueue=[];ogs.pair=null;ogs.pairToken++;ogs.pairSpot="";ogs.composerSpot="";ogs.dropDepth=0;ogs.dropNode="";ogs.fresh=null;ogs.busy=false;ogs.pendingImage=null;ogs.frameShown=[];ogs.frameBoxes=[]
}
function ogsUnmount(){
if(ogs.composer)clearTimeout(ogs.composer.timer)
ogsResetState()
}
function ogsTargetChanged(){
if(ogs.composer)clearTimeout(ogs.composer.timer)
ogsResetState()
if(ogv.dom&&ogv.dom.composer){ogsComposerRender();ogsPairRender()}
}
function ogsPrune(){
const kept=ogs.picked.filter((id)=>ogvEntityId(id))
if(kept.length!==ogs.picked.length){ogs.picked=kept;ogs.pair=null;ogsPairRender()}
if(ogs.link&&!ogvEntityId(ogs.link.from))ogsLinkCancel(true)
if(ogs.composer&&ogs.composer.source&&!ogvEntityId(ogs.composer.source))ogsComposerClose(false)
}
function ogsTool(id){
if(id==="node")ogsComposerOpen({point:ogsDefaultPoint()})
else if(id==="undo")ogsUndo()
else if(id==="redo")ogsRedo()
}
function ogsSyncBar(set){
const ready=!!ogv.graph,reason=ready?ogsCreateReason():""
set("node",{disabled:!ready||!!reason})
const add=ogv.dom.bar.querySelector('[data-tool="node"]')
if(add)add.title=reason||"New node (N). Right click the graph to place it under the pointer."
set("undo",{disabled:!ogs.history.canUndo()||ogs.busy})
set("redo",{disabled:!ogs.history.canRedo()||ogs.busy})
}
function ogsDefaultPoint(){
const point=ogv.hoverPoint
if(point&&point[0]>=0&&point[1]>=0&&point[0]<=ogv.size.width&&point[1]<=ogv.size.height)return [point[0],point[1]]
return [ogv.size.width/2,ogv.size.height/2]
}
function ogsPlaceAnchor(point){
const anchor=ogv.dom.anchor
anchor.style.setProperty("--osg-anchor-x",String(Math.round(point[0])))
anchor.style.setProperty("--osg-anchor-y",String(Math.round(point[1])))
return anchor
}
function ogsContextMenu(event){
event.preventDefault()
if(!ogv.graph||ogv.dom.stage.classList.contains("is-covered"))return
const point=ogvPoint(event)
const hit=ogvHit(point)
const framed=hit.node?null:ogsFrameAt(point)
if(framed){ogvHideTip();ogsFrameMenu(point,framed.frame);return}
ogsMenuAt(point,hit)
}
function ogsMenuAt(point,hit){
ogvHideTip()
if(ogs.link)ogsLinkCancel(true)
const anchor=ogsPlaceAnchor(point)
const world=ogcToWorld(ogv.view,point[0],point[1])
const create=ogsCreateReason(),write=ogsWriteReason()
const back=()=>{try{ogv.dom.canvas.focus()}catch(_){}}
if(hit.node&&hit.node.cluster){osvMenu(anchor,[{title:hit.node.text},{id:"open",label:"Open the group",icon:"osg-expand"}],"Group actions",()=>{ogvToggleGroup(hit.node.type);back()});return}
if(hit.node){
const id=hit.node.id
if(ogs.picked.length>1&&ogsIsPicked(id))ogsSyncPicked()
else{ogsClearPicks(true);ogvSelect(id,false)}
const many=ogs.picked.length>1
const extra={items:many?[]:[{id:"studio-focus",label:"Focus on this item",icon:"oso-focus",hint:"F"},{id:"studio-link",label:"Link from here",icon:"osg-node-link",hint:"K",disabled:!!write,reason:write},{id:"studio-linked",label:"New linked node",icon:"osg-node-linked",disabled:!!create,reason:create},{id:"studio-image",label:"Attach an image...",icon:"osint-image",disabled:!!write||!ogsHas("image_attach"),reason:write||"Storing images is not available in this build"}],pick:(picked)=>{
if(picked==="studio-focus"&&typeof ogoFocusCycle==="function")ogoFocusCycle(id)
else if(picked==="studio-link")ogsLinkStart(id,false)
else if(picked==="studio-linked")ogsComposerOpen({source:id})
else if(picked==="studio-image")ogsPickImage({ref:id})
}}
if(ogsEntity(id)&&typeof osvEntityMenu==="function"&&typeof osvMenuWith==="function"){osvMenuWith(extra,()=>osvEntityMenu(anchor,id));return}
osvMenu(anchor,[{title:hit.node.text}].concat(extra.items),"Item actions",extra.pick)
return
}
const frames=ogsFrameList().slice(0,8)
const frameItems=frames.length?[{separator:true}].concat(frames.map((frame)=>({id:"frame:"+frame.id,label:"Frame: "+HostGraphLayout.labelText(frame.title,28)+"...",icon:"osg-frame"}))):[]
osvMenu(anchor,[{title:"Graph"},{id:"new",label:"New node here",icon:"osg-node-add",hint:"N",disabled:!!create,reason:create},{id:"image",label:"Add an image here...",icon:"osint-image",disabled:!!write||!ogsHas("image_attach"),reason:write||"Storing images is not available in this build"},{separator:true},{id:"all",label:"Select all",icon:"osg-select-box",hint:"Ctrl+A"},{id:"fit",label:"Fit the graph",icon:"maximize",hint:"0"},{separator:true},{id:"undo",label:"Undo"+(ogs.history.canUndo()?" "+ogsEntryLabel(ogs.history.peekUndo()):""),icon:"osg-undo",hint:"Ctrl+Z",disabled:!ogs.history.canUndo()},{id:"redo",label:"Redo"+(ogs.history.canRedo()?" "+ogsEntryLabel(ogs.history.peekRedo()):""),icon:"osg-redo",hint:"Ctrl+Y",disabled:!ogs.history.canRedo()}].concat(typeof ogoMenuItems==="function"?ogoMenuItems():[]).concat(frameItems),"Graph actions",(picked)=>{
const framed=picked.indexOf("frame:")===0?frames.find((frame)=>"frame:"+frame.id===picked):null
if(framed){setTimeout(()=>ogsFrameMenu(point,framed),0);return}
if(picked==="new")ogsComposerOpen({point,world})
else if(picked==="image")ogsPickImage({world})
else if(picked==="all"){ogsPickAll();back()}
else if(picked==="fit"){ogvFit(true);back()}
else if(picked==="undo"){ogsUndo();back()}
else if(picked==="redo"){ogsRedo();back()}
else if(typeof ogoMenuPick==="function"&&ogoMenuPick(picked))back()
})
}
function ogsMenuFromKeyboard(){
const id=ogv.focused&&ogv.byId.has(ogv.focused)?ogv.focused:""
const spot=id&&ogv.positions[id]?ogcToScreen(ogv.view,ogv.positions[id]):[ogv.size.width/2,ogv.size.height/2]
const point=[Math.max(8,Math.min(ogv.size.width-8,spot[0])),Math.max(8,Math.min(ogv.size.height-8,spot[1]))]
ogsMenuAt(point,{node:id?ogv.byId.get(id):null,edge:null,group:null})
}
function ogsComposerOpen(settings){
const options=settings||{}
const reason=ogsCreateReason()
if(reason){ogsToast(reason,"error");return false}
if(!ogv.graph)return false
if(ogs.composer&&!settings){try{ogs.composer.dom.input.focus()}catch(_){}return true}
const source=options.source&&ogvEntityId(options.source)?options.source:""
let world=options.world
if(source&&ogv.positions[source])world=ogsNextTo(ogv.positions[source],ogv.positions,OGC_CELL_X,OGC_CELL_Y)
else if(!world){const point=options.point||ogsDefaultPoint();world=ogcToWorld(ogv.view,point[0],point[1])}
world=ogsFreeSpot(world,ogv.positions,OGC_CELL_X,OGC_CELL_Y)
if(ogs.composer)clearTimeout(ogs.composer.timer)
const sourceNode=source?ogv.byId.get(source):null
const types=source?ogsLinkedTypes(null,sourceNode.type):ogsNewTypes()
const wanted=options.type&&/^[a-z_]{1,40}$/.test(options.type)?options.type:""
if(wanted&&!types.some((item)=>item.key===wanted))types.unshift(ogsTypeInfo(wanted))
ogs.composer={world,source,types,type:wanted||(source?types[0].key:"text"),typeTouched:!!wanted,relation:"",relations:[],detect:null,timer:0,token:0,busy:false,added:0,dom:null}
ogs.composerSpot=""
ogsComposerRender()
if(source){
ogsComposerRelations()
if(ogsHas("linked_types")){
const state=ogs.composer
ogsCall("linked_types",{type:sourceNode.type}).then((answer)=>{
if(ogs.composer!==state)return
const list=ogsLinkedTypes(answer,sourceNode.type)
if(!list.length)return
if(wanted&&!list.some((item)=>item.key===wanted))list.unshift(ogsTypeInfo(wanted))
state.types=list
if(!state.typeTouched)state.type=list[0].key
const held=state.dom.input.value
ogsComposerRender()
ogs.composer.dom.input.value=held
ogsComposerRelations()
}).catch(()=>{})
}
}
ogvQueue()
return true
}
function ogsComposerType(){const state=ogs.composer;return state.types.find((item)=>item.key===state.type)||ogsTypeInfo(state.type)}
function ogsComposerRender(){
const box=ogv.dom.composer,state=ogs.composer
osvClear(box)
box.classList.toggle("is-hidden",!state)
if(!state)return
const linked=!!state.source
box.setAttribute("aria-label",linked?"New node linked to "+ogsNodeName(state.source):"New node")
const head=ogvElement("div","osg-composer-head")
head.appendChild(ogvElement("span","osg-composer-title",linked?"New node linked to "+ogsNodeName(state.source):"New node"))
const close=osvButton("pf-icon-button osg-composer-close","","close",{"aria-label":"Close",title:"Close (Esc)"})
close.addEventListener("click",()=>ogsComposerClose(true))
head.appendChild(close)
const row=ogvElement("div","osg-composer-row")
const icon=ogvElement("span","osg-composer-icon")
const input=ogvElement("input","osg-composer-input","",{type:"text",maxlength:String(OGS_VALUE_MAX),autocomplete:"off",spellcheck:"false","aria-label":"Value of the new node","aria-describedby":"osgComposerHint"})
const add=osvButton("pf-button pf-button-primary osg-composer-add","Add","",{title:"Add the node (Enter)"})
row.append(icon,input,add)
const relation=ogvElement("label","osg-composer-relation"+(linked?"":" is-hidden"))
const select=ogvElement("select","pf-select osg-composer-select","",{"aria-label":"Relation to "+(linked?ogsNodeName(state.source):"the item")})
relation.append(ogvElement("span","osg-composer-label",linked?ogsNodeName(state.source):""),select,ogvElement("span","osg-composer-label","the new node"))
const types=ogvElement("div","osg-composer-types","",{role:"radiogroup","aria-label":"Type of the new node"})
state.types.forEach((info)=>{
const chip=osvButton("osg-type-chip",info.label,"osint-"+info.icon,{role:"radio","aria-checked":"false","data-type":info.key,tabindex:"-1"})
chip.firstChild.classList.add("osg-ink-"+info.type)
types.appendChild(chip)
})
const hint=ogvElement("div","osg-composer-hint","",{id:"osgComposerHint",role:"status"})
const hintText=ogvElement("span","osg-composer-hint-text")
const use=osvButton("pf-link osg-composer-use is-hidden","","")
hint.append(hintText,use)
box.append(head,row,relation,types,hint)
state.dom={input,icon,add,select,relation,types,hint,hintText,use}
input.addEventListener("input",()=>{state.error="";ogsComposerDetectSoon();ogsComposerSync()})
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"){event.preventDefault();event.stopPropagation();ogsComposerSubmit(event.ctrlKey||event.metaKey)}
else if(event.key==="Escape"){event.preventDefault();event.stopPropagation();ogsComposerClose(true)}
else if(event.key==="ArrowDown"){event.preventDefault();const chip=types.querySelector('[aria-checked="true"]')||types.firstChild;if(chip)chip.focus()}
})
add.addEventListener("click",()=>ogsComposerSubmit(false))
use.addEventListener("click",()=>ogsComposerSubmit(true))
select.addEventListener("change",()=>{state.relation=select.value;state.reversed=ogsRelationReversed(state.relations,select.value);ogsComposerSync()})
types.addEventListener("click",(event)=>{const chip=event.target.closest("[data-type]");if(!chip)return;ogsComposerPick(chip.dataset.type);if(state.type==="image")ogsComposerSubmit(false);else input.focus()})
types.addEventListener("keydown",(event)=>{
const chips=Array.from(types.querySelectorAll("[data-type]")),position=chips.indexOf(document.activeElement)
if(event.key==="Escape"){event.preventDefault();event.stopPropagation();ogsComposerClose(true);return}
if(position<0)return
const step=event.key==="ArrowRight"||event.key==="ArrowDown"?1:event.key==="ArrowLeft"||event.key==="ArrowUp"?-1:0
if(step){event.preventDefault();const next=chips[(position+step+chips.length)%chips.length];ogsComposerPick(next.dataset.type);next.focus();return}
if(event.key==="Enter"||event.key===" "){event.preventDefault();event.stopPropagation();ogsComposerPick(chips[position].dataset.type);if(state.type==="image")ogsComposerSubmit(false);else input.focus()}
})
box.addEventListener("pointerdown",(event)=>event.stopPropagation())
ogsComposerSync()
try{input.focus()}catch(_){}
}
function ogsComposerPick(key){
const state=ogs.composer
if(!state||!state.types.some((item)=>item.key===key))return
state.type=key
state.typeTouched=true
state.error=""
ogsComposerSync()
if(state.source)ogsComposerRelations()
}
function ogsComposerSync(){
const state=ogs.composer
if(!state||!state.dom)return
const dom=state.dom,info=ogsComposerType()
osvClear(dom.icon)
const icon=osvIcon("osint-"+info.icon)
icon.classList.add("osg-ink-"+info.type)
dom.icon.appendChild(icon)
Array.from(dom.types.children).forEach((chip)=>{const on=chip.dataset.type===state.type;chip.setAttribute("aria-checked",String(on));chip.classList.toggle("is-on",on);chip.tabIndex=on?0:-1})
const image=state.type==="image"
dom.input.placeholder=image?"Press Enter to choose the image file":state.type==="text"?"Type anything and press Enter":"Type the "+info.label.toLowerCase()+" and press Enter"
dom.input.disabled=state.busy
dom.add.disabled=state.busy
dom.add.lastChild.textContent=image?"Choose...":"Add"
osvClear(dom.select)
state.relations.forEach((item)=>dom.select.appendChild(ogvElement("option","",item.label,{value:item.key})))
if(state.relation)dom.select.value=state.relation
const detect=state.detect&&state.detect.key!==state.type&&!image?state.detect:null
dom.use.classList.toggle("is-hidden",!detect)
dom.hint.classList.toggle("is-error",!!state.error)
if(state.error)dom.hintText.textContent=state.error
else if(detect){
const found=ogsTypeInfo(detect.key)
dom.hintText.textContent="Looks like "+(detect.label||found.label.toLowerCase())+(detect.confidence==="sure"?"":" ("+detect.confidence+")")+"."
dom.use.lastChild?dom.use.lastChild.textContent="Add as "+found.label+" (Ctrl+Enter)":dom.use.appendChild(ogvElement("span","","Add as "+found.label+" (Ctrl+Enter)"))
}else dom.hintText.textContent=state.busy?"Adding...":state.added?"Added. Type the next one, or press Esc.":state.type==="text"?"A text node is marked to sort. Give it a type later.":"Enter adds it. Arrow down picks the type."
}
function ogsComposerRelations(){
const state=ogs.composer
if(!state||!state.source)return
const sourceNode=ogv.byId.get(state.source)
if(!sourceNode)return
const toType=ogsComposerType().type
const apply=(raw)=>{
if(ogs.composer!==state||ogsComposerType().type!==toType)return
const found=ogsRelations(raw,sourceNode.type,toType)
state.relations=found.relations
state.relation=found.suggested
state.reversed=found.reversed
ogsComposerSync()
}
apply(null)
if(ogsHas("relations_for"))ogsCall("relations_for",{from_type:sourceNode.type,to_type:toType}).then(apply).catch(()=>{})
}
function ogsComposerDetectSoon(){
const state=ogs.composer
if(!state)return
clearTimeout(state.timer)
const value=ogsCleanValue(state.dom.input.value)
if(!value||!ogsHas("detect")){state.detect=null;return}
const token=++state.token
state.timer=setTimeout(()=>{
ogsCall("detect",{value}).then((answer)=>{
if(ogs.composer!==state||state.token!==token)return
const best=ogsDetectBest(answer)
state.detect=best&&state.types.concat(ogsNewTypes()).some((item)=>item.key===best.key||item.type===best.type)?best:null
ogsComposerSync()
}).catch(()=>{})
},OGS_DETECT_DELAY)
}
function ogsComposerSubmit(useDetected){
const state=ogs.composer
if(!state||state.busy)return
let type=state.type,value=ogsCleanValue(state.dom.input.value)
if(useDetected&&state.detect){type=state.detect.key;if(state.detect.normalized)value=state.detect.normalized}
if(type==="image"){ogsPickImage({world:state.world,source:state.source,relation:state.relation,reversed:state.reversed,name:value});return}
if(!value){state.error="Type something first";ogsComposerSync();state.dom.input.focus();return}
state.busy=true
state.error=""
ogsComposerSync()
ogsCreateNode({type,value,world:state.world,source:state.source,relation:state.relation,reversed:state.reversed}).then((done)=>{
if(ogs.composer!==state)return
state.busy=false
if(done){
state.added++
state.detect=null
state.dom.input.value=""
state.world=ogsFreeSpot([state.world[0],state.world[1]+OGC_CELL_Y],ogv.target,OGC_CELL_X,OGC_CELL_Y)
ogs.composerSpot=""
}
ogsComposerSync()
try{state.dom.input.focus()}catch(_){}
ogvQueue()
})
}
function ogsComposerClose(focus){
const state=ogs.composer
if(!state)return false
clearTimeout(state.timer)
ogs.composer=null
ogsComposerRender()
ogvQueue()
if(focus)try{ogv.dom.canvas.focus()}catch(_){}
return true
}
function ogsPlace(ref,position){
const spot=[Math.round(position[0]*10)/10,Math.round(position[1]*10)/10]
ogv.pins[ref]=spot
ogv.positions[ref]=spot.slice()
ogv.target[ref]=spot.slice()
ogv.box=null
ogvSavePinsSoon()
}
function ogsLinkAdd(from,to,relation){
const context=ogv.context
return context.call("link_add",[context.targetId,from,to,relation||"related_to","unrated",""]).then((link)=>({id:link&&link.id!==undefined&&link.id!==null?link.id:"",from,to,relation:relation||"related_to"}))
}
function ogsCreateNode(spec){
const context=ogv.context
if(!context)return Promise.resolve(false)
const targetId=context.targetId
const position=ogsFreeSpot(spec.world,ogv.positions,OGC_CELL_X,OGC_CELL_Y)
const focused=typeof oglFocused==="function"&&oglFocused()
const payload=ogsCreatePayload(targetId,ogsTypeInfo(spec.type).type,spec.value,focused?null:position,spec.source?{to_ref:spec.source,relation:spec.relation,reversed:spec.reversed}:null)
const label=ogsTypeInfo(spec.type).label
return ogsCall("node_create",payload).then((answer)=>{
if(!ogv.context||ogv.context.targetId!==targetId)return false
const ref=ogsAnswerRef(answer)
if(!ref)return ogsNoEntity(answer,"The node could not be created")
if(!focused)ogsPlace(ref,position)
ogs.history.push({kind:"create",refs:[ref],payload,position})
ogs.fresh={id:ref,until:ogvNow()+OGS_FRESH_TIME}
const applied=answer.applied&&answer.applied.length?". "+oscText(answer.applied[0].text):""
ogvSay(label+" added"+(spec.source&&answer.link?" and linked to "+ogsNodeName(spec.source):"")+applied)
if(spec.source&&!answer.link)ogsToast("The node was added, but it could not be linked","error")
return context.reload(true).then(()=>true)
}).catch((error)=>{ogsToast(oscErrorText(error,"The node could not be created"),"error");return false})
}
function ogsAnswerRef(answer){const entity=answer&&answer.ok!==false&&answer.entity&&typeof answer.entity==="object"?answer.entity:null;return entity?oscText(entity.ref):""}
function ogsNoEntity(answer,fallback){
const message=oscText(answer&&answer.message)
if(answer&&answer.ok!==false&&(answer.held===true||answer.secret)){ogsToast(message||(answer.held?"Held for review. Open Review to keep it with a reason.":"That looks like a secret. It went to Loot."),"info");if(ogv.context)return ogv.context.reload(true).then(()=>true);return true}
ogsToast(message||oscErrorText(answer&&answer.error,fallback),message?"info":"error")
return false
}
function ogsReadBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const text=String(reader.result||"");resolve(text.slice(text.indexOf(",")+1))};reader.onerror=()=>reject(new Error("The file could not be read"));reader.readAsDataURL(file)})}
function ogsPickImage(spec){
const reason=ogsWriteReason()
if(reason){ogsToast(reason,"error");return}
if(!ogsHas("image_attach")){ogsToast("Storing images is not available in this build","error");return}
ogs.pendingImage=spec||{}
const input=ogv.dom.filePick
input.value=""
input.click()
}
function ogsFilePicked(){
const input=ogv.dom&&ogv.dom.filePick,spec=ogs.pendingImage
ogs.pendingImage=null
const file=input&&input.files&&input.files[0]
if(!file||!spec)return
const found=ogsClassifyFile(file)
if(found.kind!=="image"){ogsToast("Choose a PNG, JPEG, GIF, WebP or BMP image","error");return}
if(found.error){ogsToast(found.error,"error");return}
const context=ogv.context
ogvSay("Adding "+file.name+"...")
ogsAttachImage(file,spec).then((done)=>{if(done&&ogv.context)return ogv.context.reload(true);return null}).then(()=>{if(ogs.composer&&spec.source){ogs.composer.added++;ogsComposerSync()}})
}
function ogsAttachImage(file,spec){
const context=ogv.context
if(!context)return Promise.resolve(false)
const targetId=context.targetId
const attachTo=spec.ref&&ogvEntityId(spec.ref)?spec.ref:""
const position=attachTo?null:ogsFreeSpot(spec.world||ogcToWorld(ogv.view,ogv.size.width/2,ogv.size.height/2),ogv.positions,OGC_CELL_X,OGC_CELL_Y)
if(typeof bridgeCall!=="function")return Promise.resolve(false)
return ogsReadBase64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>{
const payload={target_id:targetId,staged_id:upload&&upload.path?upload.path:"",name:ogsCleanValue(spec.name)||file.name}
if(attachTo)payload.ref=attachTo
return ogsCall("image_attach",payload)
}).then((answer)=>{
if(!ogv.context||ogv.context.targetId!==targetId)return false
if(answer&&answer.held===true){ogsToast(oscText(answer.message)||file.name+" is held for review. Open Review to keep it with a reason.","info");return true}
const ref=ogsAnswerRef(answer)
if(!answer||answer.ok===false){ogsToast(oscText(answer&&answer.message)||oscErrorText(answer&&answer.error,file.name+" could not be stored"),"error");return false}
if(attachTo){ogs.thumbs.delete(attachTo);ogs.cards.delete(attachTo);ogvSay("Image attached to "+ogsNodeName(attachTo));return true}
if(!ref)return true
ogsPlace(ref,position)
const entry={kind:"create",refs:[ref],payload:null,position}
ogs.fresh={id:ref,until:ogvNow()+OGS_FRESH_TIME}
ogvSay("Image "+file.name+" added")
if(!spec.source||!ogvEntityId(spec.source)){ogs.history.push(entry);return true}
const from=spec.reversed?ref:spec.source,to=spec.reversed?spec.source:ref
return ogsLinkAdd(from,to,spec.relation||"appears_in").then(()=>{ogs.history.push(entry);return true}).catch(()=>{ogs.history.push(entry);ogsToast("The image was added, but it could not be linked","error");return true})
}).catch((error)=>{ogsToast(oscErrorText(error,file.name+" could not be stored"),"error");return false})
}
function ogsDropActive(event){return typeof loyaDropHasFiles==="function"&&loyaDropHasFiles(event)&&!!ogv.graph&&!document.getElementById("appModalBackdrop")&&!(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())}
function ogsDropShow(event){
const dom=ogv.dom
const point=ogvPoint(event)
const hit=dom.stage.classList.contains("is-covered")?{node:null}:ogvHit(point)
const nodeId=hit.node&&!hit.node.cluster?hit.node.id:""
const count=event.dataTransfer&&event.dataTransfer.items?event.dataTransfer.items.length:1
const reason=ogsWriteReason()
if(nodeId!==ogs.dropNode||count!==ogs.dropCount||dom.drop.classList.contains("is-hidden")){
ogs.dropNode=nodeId
ogs.dropCount=count
dom.dropTitle.textContent=reason?"Nothing can be added here":ogsDropHint(count,nodeId?ogsNodeName(nodeId):"")
dom.dropText.textContent=reason||(nodeId?"An image is stored with this item. Other files become Document nodes linked to it.":"Images become Image nodes, tool output opens the import preview, other files become Document nodes.")
dom.drop.classList.toggle("is-node",!!nodeId)
dom.drop.classList.toggle("is-blocked",!!reason)
dom.drop.classList.remove("is-hidden")
ogvQueue()
}
return reason
}
function ogsDropHide(){
ogs.dropDepth=0
ogs.dropNode=""
if(ogv.dom){ogv.dom.drop.classList.add("is-hidden");ogvQueue()}
}
function ogsDragEnter(event){
if(!ogsDropActive(event))return
event.preventDefault()
event.stopPropagation()
ogs.dropDepth++
ogsDropShow(event)
}
function ogsDragOver(event){
if(!ogsDropActive(event))return
event.preventDefault()
event.stopPropagation()
const reason=ogsDropShow(event)
if(event.dataTransfer)event.dataTransfer.dropEffect=reason?"none":"copy"
}
function ogsDragLeave(event){
if(!ogs.dropDepth&&ogv.dom&&ogv.dom.drop.classList.contains("is-hidden"))return
event.stopPropagation()
ogs.dropDepth=Math.max(0,ogs.dropDepth-1)
if(!ogs.dropDepth)ogsDropHide()
}
function ogsDrop(event){
if(!ogsDropActive(event))return
event.preventDefault()
event.stopPropagation()
const point=ogvPoint(event)
const hit=ogv.dom.stage.classList.contains("is-covered")?{node:null}:ogvHit(point)
const nodeId=hit.node&&!hit.node.cluster?hit.node.id:""
const world=ogcToWorld(ogv.view,point[0],point[1])
ogsDropHide()
loyaDroppedFiles(event).then((files)=>ogsDropFiles(files,world,nodeId)).catch((error)=>ogsToast(oscErrorText(error,"The dropped file could not be read"),"error"))
}
function ogsDropFiles(files,world,nodeId){
const list=Array.from(files||[])
if(!list.length)return Promise.resolve(false)
const reason=ogsWriteReason()
if(reason){ogsToast(reason,"error");return Promise.resolve(false)}
const context=ogv.context
const plan=ogsDropPlan(list)
if(plan.errors.length)ogsToast(plan.errors.slice(0,2).join(". ")+(plan.errors.length>2?", and "+(plan.errors.length-2)+" more":""),"error")
if(plan.extra)ogsToast("Only the first "+OGS_DROP_FILES_MAX+" files were taken","info")
if(plan.toolsSkipped)ogsToast("One tool output file is imported at a time. Drop the others afterwards.","info")
const attachTo=nodeId&&ogvEntityId(nodeId)?nodeId:""
const start=world||ogcToWorld(ogv.view,ogv.size.width/2,ogv.size.height/2)
const taken=Object.assign({},ogv.positions)
const spot=()=>{const free=ogsFreeSpot(start,taken,OGC_CELL_X,OGC_CELL_Y);taken["drop:"+Object.keys(taken).length]=free;return free}
let chain=Promise.resolve(),changed=false,first=true
if(plan.images.length&&!ogsHas("image_attach"))ogsToast("Storing images is not available in this build","error")
else plan.images.forEach((file)=>{
const onNode=attachTo&&first
first=false
chain=chain.then(()=>ogsAttachImage(file,onNode?{ref:attachTo}:attachTo?{world:spot(),source:attachTo,relation:"appears_in",reversed:false}:{world:spot()})).then((done)=>{changed=changed||done})
})
if(plan.documents.length&&!ogsHas("node_create"))ogsToast("Creating nodes from the graph is not available in this build","error")
else plan.documents.forEach((file)=>{chain=chain.then(()=>ogsCreateDocument(file,spot(),attachTo)).then((done)=>{changed=changed||done})})
if(plan.images.length+plan.documents.length>0)ogvSay("Adding "+oscPlural(plan.images.length+plan.documents.length,"file")+"...")
return chain.then(()=>{
if(changed&&ogv.context)ogv.context.reload(true)
if(plan.documents.length&&changed)ogsToast(oscPlural(plan.documents.length,"Document node")+" added by name. The file itself is not stored.","info")
if(plan.tool&&ogv.context&&typeof ogv.context.importFile==="function")ogv.context.importFile(plan.tool)
return changed
})
}
function ogsCreateDocument(file,position,attachTo){
const context=ogv.context
if(!context)return Promise.resolve(false)
const payload=ogsCreatePayload(context.targetId,"document",file.name,position,attachTo?{to_ref:attachTo,relation:"appears_in",reversed:false}:null)
const extension=ogsExtension(file.name)
if(extension)payload.fields={document_type:extension}
return ogsCall("node_create",payload).then((answer)=>{
const ref=ogsAnswerRef(answer)
if(!ref){ogsToast(oscText(answer&&answer.message)||file.name+" could not be added",answer&&answer.held?"info":"error");return !!(answer&&answer.held)}
ogsPlace(ref,position)
ogs.history.push({kind:"create",refs:[ref],payload,position})
ogs.fresh={id:ref,until:ogvNow()+OGS_FRESH_TIME}
return true
}).catch((error)=>{ogsToast(oscErrorText(error,file.name+" could not be added"),"error");return false})
}
function ogsFrameList(){
const key=ogv.targetId||""
if(!ogsFrames.has(key))ogsFrames.set(key,[])
return ogsFrames.get(key)
}
function ogsFrameTitle(list){
let number=list.length+1
while(list.some((frame)=>frame.title==="Group "+number))number++
return "Group "+number
}
function ogsFrameBox(frame){
let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity,count=0
frame.members.forEach((id)=>{
const point=ogv.positions[id]
if(!point||!ogv.byId.has(id))return
count++
minX=Math.min(minX,point[0]);maxX=Math.max(maxX,point[0]);minY=Math.min(minY,point[1]);maxY=Math.max(maxY,point[1])
})
if(!count)return null
const padX=OGS_CARD_WIDTH/2+10,padY=OGS_CARD_HEIGHT/2+12
return {left:minX-padX,top:minY-padY-8,width:maxX-minX+padX*2,height:maxY-minY+padY*2+8,count}
}
function ogsFrameAdd(){
const members=ogs.picked.filter((id)=>ogvEntityId(id))
if(members.length<2)return null
const list=ogsFrameList()
if(list.length>=OGS_FRAMES_MAX){ogsToast("A graph holds at most "+OGS_FRAMES_MAX+" frames","error");return null}
const frame={id:"frame"+(++ogs.frameCounter),title:ogsFrameTitle(list),members}
list.push(frame)
ogs.history.push({kind:"frame",frame,added:true})
ogvSay("Frame added around "+oscPlural(members.length,"item")+". Right click its title to rename or remove it.")
ogvSyncBar()
ogvQueue()
return frame
}
function ogsFrameRemove(frame,record){
const list=ogsFrameList(),position=list.indexOf(frame)
if(position<0)return false
list.splice(position,1)
if(record!==false){ogs.history.push({kind:"frame",frame,added:false});ogvSay("Frame removed");ogvSyncBar()}
ogvQueue()
return true
}
function ogsFrameAt(point){return (ogs.frameBoxes||[]).find((box)=>point[0]>=box.left&&point[0]<=box.right&&point[1]>=box.top&&point[1]<=box.bottom)||null}
function ogsFrameMenu(point,frame){
const anchor=ogsPlaceAnchor(point)
osvMenu(anchor,[{title:frame.title},{id:"select",label:"Select its items",icon:"osg-select-box"},{id:"rename",label:"Rename...",icon:"edit"},{separator:true},{id:"remove",label:"Remove the frame",icon:"trash",danger:true}],"Frame actions",(picked)=>{
if(picked==="select")ogsFramePick(frame)
else if(picked==="remove")ogsFrameRemove(frame)
else if(picked==="rename")setTimeout(()=>ogsFrameRename(anchor,frame),0)
})
}
function ogsFramePick(frame){
ogs.picked=frame.members.filter((id)=>ogvEntityId(id))
ogsPicksChanged()
}
function ogsFrameRename(anchor,frame){
if(typeof LoyaProfileValues==="undefined")return
const body=ogvElement("div","osg-frame-form")
const input=ogvElement("input","osg-composer-input","",{type:"text",maxlength:String(OGS_FRAME_TITLE_MAX),"aria-label":"Name of the frame",autocomplete:"off",spellcheck:"false"})
input.value=frame.title
body.append(ogvElement("span","osg-composer-title","Name of the frame"),input)
const pop=LoyaProfileValues.openPopover(anchor,body,{role:"dialog",label:"Rename the frame",className:"pf-menu-pop",initialFocus:"input"})
input.select()
input.addEventListener("keydown",(event)=>{
if(event.key!=="Enter")return
event.preventDefault()
const title=ogsCleanValue(input.value).slice(0,OGS_FRAME_TITLE_MAX)
if(title)frame.title=title
pop.close()
ogvQueue()
try{ogv.dom.canvas.focus()}catch(_){}
})
}
function ogsDrawFrames(context2d,scale){
const list=ogsFrameList()
ogs.frameShown=[]
if(!list.length)return
const colors=ogv.colors
list.forEach((frame)=>{
const box=ogsFrameBox(frame)
if(!box)return
ogvRoundRect(context2d,box.left,box.top,box.width,box.height,16)
context2d.fillStyle=colors.select
context2d.globalAlpha=0.05
context2d.fill()
context2d.globalAlpha=0.75
context2d.strokeStyle=colors.select
context2d.lineWidth=1.4/Math.min(1,scale)
context2d.setLineDash([7/Math.min(1,scale),5/Math.min(1,scale)])
context2d.stroke()
context2d.setLineDash([])
ogs.frameShown.push({frame,box})
})
context2d.globalAlpha=1
}
function ogsDrawFrameTitles(context2d){
const colors=ogv.colors
ogs.frameBoxes=[]
;(ogs.frameShown||[]).forEach((shown)=>{
const point=ogcToScreen(ogv.view,[shown.box.left,shown.box.top])
if(point[0]>ogv.size.width||point[1]>ogv.size.height+20||point[1]<-4)return
const label=HostGraphLayout.labelText(shown.frame.title,36)
context2d.font="700 11px "+ogv.font
context2d.textAlign="left"
context2d.textBaseline="middle"
const width=context2d.measureText(label).width+16
const left=point[0]+12,top=point[1]-10
ogvRoundRect(context2d,left,top,width,20,10)
context2d.fillStyle=colors.panel
context2d.fill()
context2d.strokeStyle=colors.select
context2d.lineWidth=1.2
context2d.stroke()
context2d.fillStyle=colors.text
context2d.fillText(label,left+8,top+10.5)
ogs.frameBoxes.push({frame:shown.frame,left,top,right:left+width,bottom:top+20})
})
}
function ogsSyncPicked(){if(ogv.context&&typeof ogv.context.selectMany==="function")try{ogv.context.selectMany(ogs.picked.slice())}catch(_){}}
function ogsPicksChanged(announce){
ogs.pair=null
ogs.pairSpot=""
ogsSyncPicked()
ogsPairRender()
ogv.labelsDirty=true
ogvSyncBar()
ogvQueue()
if(announce!==false)ogvSay(ogs.picked.length?oscPlural(ogs.picked.length,"item")+" selected"+(ogs.picked.length===2?". Press Enter to link them.":""):"Selection cleared")
}
function ogsTogglePick(id){
if(!ogvEntityId(id))return false
if(!ogs.picked.length&&ogv.selected&&ogv.selected!==id&&ogvEntityId(ogv.selected))ogs.picked=[ogv.selected]
const position=ogs.picked.indexOf(id)
if(position>=0)ogs.picked.splice(position,1)
else ogs.picked.push(id)
ogv.focused=id
ogsPicksChanged()
return true
}
function ogsClearPicks(silent){
if(!ogs.picked.length)return false
ogs.picked=[]
ogs.pair=null
ogsPairRender()
ogv.labelsDirty=true
if(!silent){ogsSyncPicked();ogvQueue()}
return true
}
function ogsPickAll(){
ogs.picked=ogv.shown.nodes.filter((node)=>!node.cluster&&!node.root).map((node)=>node.id)
ogsPicksChanged()
}
function ogsPairState(){
if(ogs.picked.length<2)return null
const key=ogs.picked.join("|")
if(ogs.pair&&ogs.pair.key===key)return ogs.pair
const first=ogv.byId.get(ogs.picked[0]),second=ogv.byId.get(ogs.picked[1])
const found=ogsRelations(null,first.type,second.type)
const state={key,relations:found.relations,relation:found.suggested,reversed:found.reversed,busy:false}
ogs.pair=state
if(ogsHas("relations_for")){
const token=++ogs.pairToken
ogsCall("relations_for",{from_type:first.type,to_type:second.type}).then((answer)=>{
if(ogs.pair!==state||token!==ogs.pairToken)return
const better=ogsRelations(answer,first.type,second.type)
if(!better.fromBackend)return
state.relations=better.relations
state.relation=better.suggested
state.reversed=better.reversed
ogsPairRender()
}).catch(()=>{})
}
return state
}
function ogsPairRender(){
const dom=ogv.dom
if(!dom||!dom.pairbar)return
const bar=dom.pairbar
const held=document.activeElement&&bar.contains(document.activeElement)?document.activeElement.dataset.pair:""
osvClear(bar)
const state=ogsPairState()
bar.classList.toggle("is-hidden",!state)
if(!state)return
const count=ogs.picked.length,two=count===2
const reason=ogsWriteReason()
const from=two&&state.reversed?ogs.picked[1]:ogs.picked[0],to=two&&state.reversed?ogs.picked[0]:ogs.picked[1]
const flipped=!two&&state.reversed
bar.setAttribute("aria-label",two?"Link these two items":count+" selected items")
const row=ogvElement("div","osg-pair-row")
row.appendChild(ogvElement("span","osg-pair-title",ogsPairText(count)))
const select=ogvElement("select","pf-select osg-pair-select","",{"aria-label":"Relation","data-pair":"relation",disabled:!!reason})
state.relations.forEach((item)=>select.appendChild(ogvElement("option","",item.label,{value:item.key})))
select.value=state.relation
select.addEventListener("change",()=>{state.relation=select.value;state.reversed=ogsRelationReversed(state.relations,select.value);ogsPairRender()})
if(two){
row.append(ogvElement("span","osg-pair-end",HostGraphLayout.labelText(ogsNodeName(from),22)),select,ogvElement("span","osg-pair-end",HostGraphLayout.labelText(ogsNodeName(to),22)))
const swap=osvButton("pf-icon-button osg-pair-swap","","osg-swap",{"aria-label":"Swap the direction",title:"Swap the direction","data-pair":"swap",disabled:!!reason||OSC_SYMMETRIC.indexOf(state.relation)>=0})
swap.addEventListener("click",()=>{state.reversed=!state.reversed;ogsPairRender()})
row.appendChild(swap)
}else if(flipped)row.append(ogvElement("span","osg-pair-end","each of the others"),select,ogvElement("span","osg-pair-end",HostGraphLayout.labelText(ogsNodeName(from),18)))
else row.append(ogvElement("span","osg-pair-end",HostGraphLayout.labelText(ogsNodeName(from),18)),select,ogvElement("span","osg-pair-end","each of the others"))
const link=osvButton("pf-button pf-button-primary osg-pair-link",two?"Link":"Link all to the first","osg-node-link",{"data-pair":"link",disabled:!!reason||state.busy,title:reason||(two?"Link them (Enter)":"Link every selected item to the first one (Enter)")})
link.appendChild(ogvElement("kbd","osv-kbd","Enter"))
link.addEventListener("click",()=>ogsPairAccept())
row.appendChild(link)
const tools=ogvElement("div","osg-pair-tools","",{role:"group","aria-label":"Arrange"})
OGS_ALIGN_MODES.forEach((mode)=>{
if(count<(mode.least||2))return
const button=osvButton("pf-icon-button osg-pair-align","",mode.icon,{"aria-label":mode.label,title:mode.label,"data-pair":mode.id})
button.addEventListener("click",()=>ogsAlignPicked(mode.id))
tools.appendChild(button)
})
const frame=osvButton("pf-icon-button osg-pair-align","","osg-frame",{"aria-label":"Put a frame around the selection",title:"Put a frame around the selection","data-pair":"frame"})
frame.addEventListener("click",()=>ogsFrameAdd())
tools.appendChild(frame)
const close=osvButton("pf-icon-button osg-pair-close","","close",{"aria-label":"Clear the selection",title:"Clear the selection (Esc)","data-pair":"close"})
close.addEventListener("click",()=>{ogsClearPicks(false);ogvSay("Selection cleared");try{dom.canvas.focus()}catch(_){}})
bar.append(row,tools,close)
bar.onkeydown=(event)=>{if(event.key==="Enter"&&event.target.tagName!=="BUTTON"){event.preventDefault();event.stopPropagation();ogsPairAccept()}}
bar.onpointerdown=(event)=>event.stopPropagation()
ogs.pairWidth=bar.offsetWidth||440
ogs.pairSpot=""
if(held){const again=bar.querySelector('[data-pair="'+held+'"]');if(again&&!again.disabled)again.focus()}
}
function ogsPairAccept(){
const state=ogsPairState()
if(!state||state.busy)return false
const reason=ogsWriteReason()
if(reason){ogsToast(reason,"error");return false}
const context=ogv.context
const relation=state.relation
const two=ogs.picked.length===2
const pairs=two?[state.reversed?[ogs.picked[1],ogs.picked[0]]:[ogs.picked[0],ogs.picked[1]]]:ogs.picked.slice(1).map((id)=>state.reversed?[id,ogs.picked[0]]:[ogs.picked[0],id])
state.busy=true
ogsPairRender()
return ogsLinkMany(pairs,relation).then((made)=>{
if(ogs.pair===state)state.busy=false
if(made.links.length){
ogs.history.push({kind:"links",links:made.links})
ogvSay(made.links.length===1?"Linked: "+ogsNodeName(made.links[0].from)+" "+oscRelationLabel(relation)+" "+ogsNodeName(made.links[0].to):made.links.length+" links added")
ogsClearPicks(false)
if(ogv.context)ogv.context.reload(true)
}else ogsPairRender()
if(made.error)ogsToast(oscErrorText(made.error,"The link could not be added"),"error")
try{if(ogv.dom)ogv.dom.canvas.focus()}catch(_){}
return made.links.length>0
})
}
function ogsLinkMany(pairs,relation){
const links=[]
let chain=Promise.resolve(),failure=null
pairs.forEach((pair)=>{chain=chain.then(()=>ogsLinkAdd(pair[0],pair[1],relation)).then((link)=>{links.push(link)}).catch((error)=>{failure=failure||error})})
return chain.then(()=>({links,error:failure}))
}
function ogsSnapshot(ids){
const out={}
ids.forEach((id)=>{if(ogv.positions[id])out[id]={position:ogv.positions[id].slice(),pin:ogv.pins[id]?ogv.pins[id].slice():null}})
return out
}
function ogsApplySnapshot(snapshot){
let released=false
Object.keys(snapshot).forEach((id)=>{
const item=snapshot[id]
if(item.pin){ogv.pins[id]=item.pin.slice();ogv.positions[id]=item.position.slice();ogv.target[id]=item.position.slice()}
else{delete ogv.pins[id];released=true}
})
ogv.box=null
ogv.labelsDirty=true
ogvSavePinsSoon()
if(released)ogvLayout()
ogvSyncBar()
ogvQueue()
}
function ogsDragGroup(id){return ogs.picked.length>1&&ogsIsPicked(id)?ogs.picked.filter((item)=>ogv.positions[item]):[id]}
function ogsMoveStart(ids){return ogsSnapshot(ids)}
function ogsMoveEnd(before,ids,label){
if(!before)return
ogs.history.push({kind:"move",label:label||(ids.length>1?"move of "+ids.length+" items":"move"),before,after:ogsSnapshot(ids)})
ogs.pairSpot=""
ogvSyncBar()
}
function ogsAlignPicked(mode){
const ids=ogs.picked.filter((id)=>ogv.positions[id])
const next=ogsAlign(ids,ogv.positions,mode)
const moved=Object.keys(next)
if(!moved.length)return
const before=ogsSnapshot(moved)
moved.forEach((id)=>{ogv.positions[id]=next[id];ogv.target[id]=next[id].slice();ogv.pins[id]=next[id].slice()})
ogv.move=null
ogv.box=null
ogv.labelsDirty=true
ogvSavePinsSoon()
const info=OGS_ALIGN_MODES.find((item)=>item.id===mode)
ogsMoveEnd(before,moved,info?info.label.toLowerCase():"align")
ogvSay((info?info.label:"Aligned")+", "+oscPlural(moved.length,"item"))
ogvQueue()
}
function ogsUndo(){return ogsStep(false)}
function ogsRedo(){return ogsStep(true)}
function ogsStep(forward){
if(ogs.busy)return Promise.resolve(false)
const entry=forward?ogs.history.takeRedo():ogs.history.takeUndo()
if(!entry){ogvSay(forward?"Nothing to redo":"Nothing to undo");return Promise.resolve(false)}
ogs.busy=true
ogvSyncBar()
const context=ogv.context
return Promise.resolve().then(()=>forward?ogsReapply(entry):ogsRevert(entry)).then((done)=>{
ogs.busy=false
if(done){if(forward)ogs.history.putDone(entry);else ogs.history.putUndone(entry);ogvSay((forward?"Redone: ":"Undone: ")+ogsEntryLabel(entry))}
else if(forward)ogs.history.putUndone(entry)
else ogs.history.putDone(entry)
ogvSyncBar()
if(done&&entry.kind!=="move"&&entry.kind!=="organize"&&entry.kind!=="frame"&&ogv.context)ogv.context.reload(true)
return done
}).catch((error)=>{
ogs.busy=false
if(forward)ogs.history.putUndone(entry);else ogs.history.putDone(entry)
ogvSyncBar()
ogsToast(oscErrorText(error,forward?"The step could not be redone":"The step could not be undone"),"error")
return false
})
}
function ogsFrameStep(entry,add){
const list=ogsFrameList()
if(add){if(list.indexOf(entry.frame)<0)list.push(entry.frame)}
else ogsFrameRemove(entry.frame,false)
ogvQueue()
return true
}
function ogsRevert(entry){
const context=ogv.context
if(entry.kind==="reference"&&typeof ogbHistory==="function")return ogbHistory(entry,false)
if(entry.kind==="move"){ogsApplySnapshot(entry.before);return true}
if(entry.kind==="organize")return ogoApply(entry,false)
if(entry.kind==="frame")return ogsFrameStep(entry,!entry.added)
const reason=ogsWriteReason()
if(reason)throw new Error(reason)
if(entry.kind==="links")return ogsRemoveLinks(entry.links)
if(entry.kind==="create"){
const manage=oscManageReason(ogsAccess())
if(manage)throw new Error(manage)
return context.call("delete",[context.targetId,entry.refs,context.view&&context.view.target?context.view.target.revision:null]).then((answer)=>{
if(!answer||!(Number(answer.deleted)>0))throw new Error("The node changed meanwhile. Refresh and delete it by hand.")
entry.refs.forEach((ref)=>{delete ogv.pins[ref]})
ogvSavePinsSoon()
return true
})
}
return false
}
function ogsRemoveLinks(links){
const context=ogv.context
let chain=Promise.resolve()
links.forEach((link)=>{if(link.id!=="")chain=chain.then(()=>context.call("link_remove",[context.targetId,Number(link.id)]))})
return chain.then(()=>true)
}
function ogsReapply(entry){
if(entry.kind==="reference"&&typeof ogbHistory==="function")return ogbHistory(entry,true)
if(entry.kind==="move"){ogsApplySnapshot(entry.after);return true}
if(entry.kind==="organize")return ogoApply(entry,true)
if(entry.kind==="frame")return ogsFrameStep(entry,entry.added)
const reason=ogsWriteReason()
if(reason)throw new Error(reason)
if(entry.kind==="links")return ogsLinkMany(entry.links.map((link)=>[link.from,link.to]),entry.links[0].relation).then((made)=>{if(made.error&&!made.links.length)throw made.error;entry.links=made.links;return true})
if(entry.kind==="create"){
if(!entry.payload)throw new Error("An image cannot be added again by redo. Drop the file again.")
return ogsCall("node_create",entry.payload).then((answer)=>{
const ref=ogsAnswerRef(answer)
if(!ref)throw new Error(oscText(answer&&answer.message)||"The node could not be created again")
entry.refs=[ref]
ogsPlace(ref,entry.position)
return true
})
}
return false
}
function ogsLinkStart(id,dragging,pointer){
const from=ogvEntityId(id)
if(!from)return false
const reason=ogsWriteReason()
if(reason){ogsToast(reason,"error");return false}
ogs.link={from,point:null,over:"",drag:!!dragging,pointer:pointer===undefined?-1:pointer}
if(ogv.dom)ogv.dom.canvas.classList.add("is-linking")
ogvSay("Link from "+ogsNodeName(from)+": click the other item, or move with the arrow keys and press Enter. Esc cancels.")
try{if(ogv.dom)ogv.dom.canvas.focus()}catch(_){}
ogvQueue()
return true
}
function ogsLinkCancel(silent){
if(!ogs.link)return false
ogs.link=null
if(ogv.dom)ogv.dom.canvas.classList.remove("is-linking")
if(!silent)ogvSay("Linking cancelled")
ogvQueue()
return true
}
function ogsLinkComplete(id){
const link=ogs.link
const to=ogvEntityId(id)
if(!link||!to||to===link.from)return false
ogs.link=null
if(ogv.dom)ogv.dom.canvas.classList.remove("is-linking")
ogs.picked=[link.from,to]
ogsPicksChanged(false)
ogvSay("Pick the relation, then press Enter to link "+ogsNodeName(link.from)+" and "+ogsNodeName(to))
const select=ogv.dom?ogv.dom.pairbar.querySelector(".osg-pair-select"):null
if(select&&!select.disabled)try{select.focus()}catch(_){}
return true
}
function ogsPointerDown(event,point,hit){
if(ogs.composer&&!ogs.composer.busy&&!ogs.composer.dom.input.value)ogsComposerClose(false)
const nodeId=hit.node&&!hit.node.cluster?hit.node.id:""
if(ogs.link&&!ogs.link.drag){
if(nodeId&&nodeId!==ogs.link.from)ogsLinkComplete(nodeId)
else ogsLinkCancel(false)
return true
}
const framed=hit.node?null:ogsFrameAt(point)
if(framed){ogsFramePick(framed.frame);return true}
if(event.altKey&&nodeId&&!ogv.path.on){
if(ogsLinkStart(nodeId,true,event.pointerId)){ogs.link.point=point;try{ogv.dom.canvas.setPointerCapture(event.pointerId)}catch(_){}}
return true
}
if(event.shiftKey&&!hit.node&&!hit.group&&!ogv.path.on){
ogs.box={x1:point[0],y1:point[1],x2:point[0],y2:point[1],pointer:event.pointerId,add:event.ctrlKey||event.metaKey}
try{ogv.dom.canvas.setPointerCapture(event.pointerId)}catch(_){}
ogvHideTip()
return true
}
return false
}
function ogsPointerMove(event,point){
if(ogs.box&&ogs.box.pointer===event.pointerId){ogs.box.x2=point[0];ogs.box.y2=point[1];ogvQueue();return true}
if(ogs.link){
ogs.link.point=point
const hit=ogvHit(point)
ogs.link.over=hit.node&&!hit.node.cluster&&hit.node.id!==ogs.link.from?hit.node.id:""
ogvHideTip()
ogv.dom.canvas.classList.toggle("is-pointing",!!ogs.link.over)
ogvQueue()
return true
}
return false
}
function ogsPointerUp(event){
if(ogs.box&&ogs.box.pointer===event.pointerId){
const box=ogs.box
ogs.box=null
try{ogv.dom.canvas.releasePointerCapture(event.pointerId)}catch(_){}
if(event.type!=="pointercancel"&&Math.abs(box.x2-box.x1)+Math.abs(box.y2-box.y1)>6){
const found=ogsBoxPick(ogv.shown.nodes,ogv.positions,ogv.view,box).filter((id)=>!ogv.byId.get(id).root)
ogs.picked=box.add?ogs.picked.concat(found.filter((id)=>!ogsIsPicked(id))):found
ogsPicksChanged()
}
ogvQueue()
return true
}
if(ogs.link&&ogs.link.drag&&ogs.link.pointer===event.pointerId){
try{ogv.dom.canvas.releasePointerCapture(event.pointerId)}catch(_){}
const hit=event.type==="pointercancel"?{node:null}:ogvHit(ogvPoint(event))
if(hit.node&&!hit.node.cluster&&hit.node.id!==ogs.link.from)ogsLinkComplete(hit.node.id)
else ogsLinkCancel(true)
return true
}
return false
}
function ogsClick(id,event){
if(event&&(event.ctrlKey||event.metaKey)&&ogvEntityId(id)&&!ogv.path.on){ogsTogglePick(id);return true}
if(ogs.picked.length)ogsClearPicks(false)
return false
}
function ogsKeydown(event){
if(!ogv.graph)return false
const key=event.key,command=event.ctrlKey||event.metaKey
const take=()=>{event.preventDefault();event.stopPropagation()}
if(command&&!event.altKey){
if(key==="z"||key==="Z"){take();if(event.shiftKey)ogsRedo();else ogsUndo();return true}
if(key==="y"||key==="Y"){take();ogsRedo();return true}
if(key==="a"||key==="A"){take();ogsPickAll();return true}
return false
}
if(event.altKey)return false
const focused=ogvEntityId(ogv.focused)
if(key==="n"||key==="N"){take();ogsTool("node");return true}
if(key==="ContextMenu"||(key==="F10"&&event.shiftKey)){take();ogsMenuFromKeyboard();return true}
if(key==="Enter"&&ogs.link){take();if(focused&&focused!==ogs.link.from)ogsLinkComplete(focused);return true}
if(key==="Enter"&&ogs.picked.length>=2){take();ogsPairAccept();return true}
if(key===" "&&event.shiftKey&&focused){take();ogsTogglePick(focused);return true}
if((key==="k"||key==="K")&&focused){take();ogsLinkStart(focused,false);return true}
if(key==="Delete"){
const refs=ogs.picked.length?ogs.picked.slice():focused?[focused]:[]
if(!refs.length||typeof osvDelete!=="function")return false
take()
osvDelete(refs)
return true
}
return false
}
function ogsEscape(){
if(ogs.composer){ogsComposerClose(true);return true}
if(ogs.box){ogs.box=null;ogvQueue();return true}
if(ogs.link){ogsLinkCancel(false);return true}
if(ogs.picked.length){ogsClearPicks(false);ogvSay("Selection cleared");return true}
return false
}
function ogsFrameStart(scale,count){
ogs.lod=ogsLod(scale,count,ogs.webkit)
ogs.cardedNext=new Set()
return ogs.lod
}
function ogsFrameEnd(){
ogs.carded=ogs.cardedNext
}
function ogsCardOf(node){
const entity=ogsEntity(node.id),reveal=ogsReveal()
const held=ogs.cards.get(node.id)
if(held&&held.entity===entity&&held.text===node.text&&held.reveal===reveal&&held.degree===node.degree)return held.card
const card=ogsCard(node,entity,reveal)
ogs.cards.set(node.id,{entity,text:node.text,reveal,degree:node.degree,card})
return card
}
function ogsFitText(context2d,text,width,font){
const key=font+"|"+width+"|"+text
const held=ogs.fits.get(key)
if(held!==undefined)return held
context2d.font=font
let out=text
if(context2d.measureText(out).width>width){
let low=1,high=text.length
while(low<high){const middle=Math.ceil((low+high)/2);if(context2d.measureText(text.slice(0,middle)+"\u2026").width<=width)low=middle;else high=middle-1}
out=text.slice(0,low).replace(/\s+$/,"")+"\u2026"
}
if(ogs.fits.size>OGS_FITS_MAX)ogs.fits=new Map()
ogs.fits.set(key,out)
return out
}
function ogsThumb(id){
let entry=ogs.thumbs.get(id)
if(entry)return entry.ready?entry.image:null
if(!ogsHas("thumbnail"))return null
if(ogs.thumbs.size>=OGS_THUMBS_MAX){const oldest=ogs.thumbs.keys().next().value;ogs.thumbs.delete(oldest)}
entry={ready:false,image:null}
ogs.thumbs.set(id,entry)
ogs.thumbQueue.push(id)
ogsThumbPump()
return null
}
function ogsThumbPump(){
const most=ogs.webkit?2:4
while(ogs.thumbBusy<most&&ogs.thumbQueue.length){
const id=ogs.thumbQueue.shift(),entry=ogs.thumbs.get(id)
if(!entry||!ogv.context)continue
ogs.thumbBusy++
const done=()=>{ogs.thumbBusy=Math.max(0,ogs.thumbBusy-1);ogsThumbPump()}
ogsCall("thumbnail",{ref:id,target_id:ogv.context.targetId}).then((answer)=>{
const uri=ogsDataUri(answer&&answer.data_uri)
if(!uri||typeof Image==="undefined"){done();return}
const image=new Image()
image.onload=()=>{entry.image=image;entry.ready=true;ogvQueue();done()}
image.onerror=done
image.src=uri
}).catch(done)
}
}
function ogsCoverImage(context2d,image,centerX,centerY,radius){
const wide=image.naturalWidth||image.width||1,tall=image.naturalHeight||image.height||1
const side=Math.min(wide,tall)
context2d.save()
context2d.beginPath()
context2d.arc(centerX,centerY,radius,0,Math.PI*2)
context2d.clip()
context2d.drawImage(image,(wide-side)/2,(tall-side)/2,side,side,centerX-radius,centerY-radius,radius*2,radius*2)
context2d.restore()
}
function ogsThumbFor(node){
const entity=ogsEntity(node.id)
if(!entity||entity.thumbnail!==true||(entity.personal===true&&!ogsReveal()))return null
return ogsThumb(node.id)
}
function ogsDrawThumb(context2d,node,reach){
const image=ogsThumbFor(node)
if(!image)return false
ogsCoverImage(context2d,image,0,0,Math.max(2,reach-1.6))
return true
}
function ogsDrawRing(context2d,node,reach,alpha){
const entity=ogsEntity(node.id)
const ring=entity?ogsRing(entity.completeness):null
if(!ring)return false
ogsRingArc(context2d,0,0,reach+2.8,ring,alpha,1.7)
return true
}
function ogsRingArc(context2d,centerX,centerY,radius,ring,alpha,lineWidth){
const colors=ogv.colors
context2d.lineWidth=lineWidth
context2d.beginPath()
context2d.arc(centerX,centerY,radius,0,Math.PI*2)
context2d.strokeStyle=colors.dim
context2d.globalAlpha=alpha*0.22
context2d.stroke()
if(ring.share>0){
context2d.beginPath()
context2d.arc(centerX,centerY,radius,ring.start,ring.end)
context2d.strokeStyle=ring.tone==="ok"?colors.select:ring.tone==="warn"?colors.warn:colors.danger
context2d.globalAlpha=alpha
context2d.stroke()
}
context2d.globalAlpha=alpha
}
function ogsDrawCard(context2d,node,point,color,alpha,marks,matches,focusShown,lite){
const colors=ogv.colors,font=ogv.font
const card=ogsCardOf(node)
const width=OGS_CARD_WIDTH,height=OGS_CARD_HEIGHT
const left=point[0]-width/2,top=point[1]-height/2,centerX=point[0]
const picked=ogsIsPicked(node.id),selected=node.id===ogv.selected,hovered=node.id===ogv.hover
ogs.cardedNext.add(node.id)
context2d.globalAlpha=alpha
ogvRoundRect(context2d,left,top,width,height,10)
context2d.fillStyle=colors.panel
context2d.fill()
context2d.fillStyle=color
context2d.globalAlpha=alpha*(hovered||selected||picked?0.16:0.09)
context2d.fill()
context2d.globalAlpha=alpha
context2d.strokeStyle=selected||picked?colors.select:hovered?colors.text:color
context2d.lineWidth=selected||picked?2:1.1
if(card.toSort||node.confidence==="low")context2d.setLineDash([3.5,3])
context2d.stroke()
context2d.setLineDash([])
const outline=(ink,gap,lineWidth,dash)=>{ogvRoundRect(context2d,left-gap,top-gap,width+gap*2,height+gap*2,10+gap);context2d.strokeStyle=ink;context2d.lineWidth=lineWidth;context2d.setLineDash(dash?[4,3]:[]);context2d.stroke();context2d.setLineDash([])}
context2d.textAlign="center"
context2d.textBaseline="alphabetic"
if(node.type==="text"){
const lines=ogsWrap(card.title,24,3)
const fontName="600 8.6px "+font
context2d.font=fontName
context2d.fillStyle=colors.text
const startY=top+25-(lines.length-1)*5
lines.forEach((line,position)=>context2d.fillText(ogsFitText(context2d,line,width-12,fontName),centerX,startY+position*10.4))
context2d.font="700 6.4px "+font
context2d.fillStyle=colors.warn
context2d.fillText("TO SORT",centerX,top+height-6)
}else{
const avatarY=top+16,radius=10.5
const image=card.thumbnail&&!lite?ogsThumb(node.id):null
if(image){
ogsCoverImage(context2d,image,centerX,avatarY,radius)
context2d.beginPath();context2d.arc(centerX,avatarY,radius,0,Math.PI*2);context2d.strokeStyle=color;context2d.lineWidth=1;context2d.stroke()
}else{
context2d.beginPath();context2d.arc(centerX,avatarY,radius,0,Math.PI*2);context2d.fillStyle=color;context2d.globalAlpha=alpha*0.18;context2d.fill();context2d.globalAlpha=alpha
const tint=ogvTinted(node.type,color)
if(tint)context2d.drawImage(tint,centerX-6.5,avatarY-6.5,13,13)
}
const ring=ogsRing(card.completeness)
if(ring)ogsRingArc(context2d,centerX,avatarY,radius+2.4,ring,alpha,1.5)
const nameFont="600 8.8px "+font
context2d.font=nameFont
context2d.fillStyle=colors.text
context2d.fillText(ogsFitText(context2d,card.title,width-10,nameFont),centerX,top+38.5)
const subFont="7.4px "+font
context2d.font=subFont
context2d.fillStyle=colors.dim
context2d.fillText(ogsFitText(context2d,card.sub,width-12,subFont),centerX,top+47.5)
if(card.meta){
const metaFont="7px "+font
context2d.font=metaFont
context2d.fillStyle=card.tags.length?colors.accent:colors.dim
context2d.globalAlpha=alpha*(card.tags.length?1:0.82)
context2d.fillText(ogsFitText(context2d,card.meta,width-12,metaFont),centerX,top+56)
context2d.globalAlpha=alpha
}
}
const dot=(x,y,fill,size)=>{context2d.beginPath();context2d.arc(x,y,size,0,Math.PI*2);context2d.fillStyle=fill;context2d.fill();context2d.strokeStyle=colors.panel;context2d.lineWidth=1.2;context2d.stroke()}
if(node.review)dot(left+width-8,top+8,colors.warn,3.4)
if(ogv.pins[node.id])dot(left+8,top+8,colors.text,2.6)
if(node.severity)dot(left+width-8,top+height-8,node.severity==="critical"||node.severity==="high"?colors.danger:node.severity==="medium"?colors.warn:colors.dim,3.2)
else if(node.loot)dot(left+width-8,top+height-8,colors.danger,3)
if(node.owned)outline(colors.danger,2.2,1.6,false)
if(matches&&matches.has(node.id))outline(colors.select,3.4,1.4,false)
if(marks.nodes.has(node.id)||node.id===ogv.path.start||node.id===ogv.path.end)outline(colors.path,3.6,2.2,false)
if(ogs.link&&(ogs.link.over===node.id||ogs.link.from===node.id))outline(colors.select,4,2,false)
if(ogs.dropNode===node.id)outline(colors.select,4,2.4,false)
if(ogs.fresh&&ogs.fresh.id===node.id)outline(colors.select,5,2,false)
if(focusShown&&node.id===ogv.focused)outline(colors.text,6,1.4,true)
}
function ogsNodeMarks(ring,node,colors){
if(ogsIsPicked(node.id)&&node.id!==ogv.selected)ring(colors.select,7,2.4,false)
if(ogs.link&&(ogs.link.over===node.id||ogs.link.from===node.id))ring(colors.select,8.5,2.2,false)
if(ogs.dropNode===node.id)ring(colors.select,9,2.6,false)
if(ogs.fresh&&ogs.fresh.id===node.id)ring(colors.select,9,2,false)
}
function ogsDrawOverlay(context2d){
const colors=ogv.colors
ogsDrawFrameTitles(context2d)
if(ogs.box){
const box=ogs.box
const left=Math.min(box.x1,box.x2),top=Math.min(box.y1,box.y2),width=Math.abs(box.x2-box.x1),height=Math.abs(box.y2-box.y1)
context2d.fillStyle=colors.select
context2d.globalAlpha=0.1
context2d.fillRect(left,top,width,height)
context2d.globalAlpha=0.9
context2d.strokeStyle=colors.select
context2d.lineWidth=1.2
context2d.setLineDash([5,4])
context2d.strokeRect(left+0.5,top+0.5,width,height)
context2d.setLineDash([])
context2d.globalAlpha=1
}
if(ogs.link&&ogv.positions[ogs.link.from]){
const from=ogcToScreen(ogv.view,ogv.positions[ogs.link.from])
const overId=ogs.link.over||(ogs.link.point?"":ogv.focused!==ogs.link.from&&ogvEntityId(ogv.focused)?ogv.focused:"")
const to=overId&&ogv.positions[overId]?ogcToScreen(ogv.view,ogv.positions[overId]):ogs.link.point
if(to){
context2d.beginPath()
context2d.moveTo(from[0],from[1])
context2d.lineTo(to[0],to[1])
context2d.strokeStyle=colors.select
context2d.lineWidth=2
context2d.setLineDash(overId?[]:[6,5])
context2d.stroke()
context2d.setLineDash([])
const angle=Math.atan2(to[1]-from[1],to[0]-from[0])
context2d.beginPath()
context2d.moveTo(to[0],to[1])
context2d.lineTo(to[0]-Math.cos(angle-0.42)*10,to[1]-Math.sin(angle-0.42)*10)
context2d.lineTo(to[0]-Math.cos(angle+0.42)*10,to[1]-Math.sin(angle+0.42)*10)
context2d.closePath()
context2d.fillStyle=colors.select
context2d.fill()
}
}
if(ogs.composer){
const spot=ogcToScreen(ogv.view,ogs.composer.world)
context2d.beginPath()
context2d.arc(spot[0],spot[1],7,0,Math.PI*2)
context2d.strokeStyle=colors.select
context2d.lineWidth=1.6
context2d.setLineDash([3,3])
context2d.stroke()
context2d.setLineDash([])
if(ogs.composer.source&&ogv.positions[ogs.composer.source]){
const from=ogcToScreen(ogv.view,ogv.positions[ogs.composer.source])
context2d.beginPath();context2d.moveTo(from[0],from[1]);context2d.lineTo(spot[0],spot[1]);context2d.globalAlpha=0.7;context2d.setLineDash([5,4]);context2d.stroke();context2d.setLineDash([]);context2d.globalAlpha=1
}
}
}
function ogsAfterDraw(){
const dom=ogv.dom
if(!dom||!dom.pairbar)return
const width=ogv.size.width,height=ogv.size.height
if(ogs.picked.length>=2){
let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity
ogs.picked.forEach((id)=>{const point=ogv.positions[id];if(!point)return;const screen=ogcToScreen(ogv.view,point);minX=Math.min(minX,screen[0]);maxX=Math.max(maxX,screen[0]);minY=Math.min(minY,screen[1]);maxY=Math.max(maxY,screen[1])})
if(minX!==Infinity){
const two=ogs.picked.length===2
const reach=(ogs.lod&&ogs.lod.level==="card"?OGS_CARD_HEIGHT/2:16)*ogv.view.scale
let x=(minX+maxX)/2,y=two?(minY+maxY)/2+(maxY-minY<90?reach+26:0):minY-reach-58
if(y<52)y=maxY+reach+18
const half=Math.min(width/2,(ogs.pairWidth||440)/2+8)
x=Math.max(half,Math.min(width-half,x))
y=Math.max(50,Math.min(height-96,y))
const spot=Math.round(x)+","+Math.round(y)
if(spot!==ogs.pairSpot){ogs.pairSpot=spot;dom.pairbar.style.setProperty("--osg-pair-x",String(Math.round(x)));dom.pairbar.style.setProperty("--osg-pair-y",String(Math.round(y)))}
}
}
if(ogs.composer){
const screen=ogcToScreen(ogv.view,ogs.composer.world)
const x=Math.max(8,Math.min(width-328,screen[0]+16)),y=Math.max(46,Math.min(height-230,screen[1]+14))
const spot=Math.round(x)+","+Math.round(y)
if(spot!==ogs.composerSpot){ogs.composerSpot=spot;dom.composer.style.setProperty("--osg-composer-x",String(Math.round(x)));dom.composer.style.setProperty("--osg-composer-y",String(Math.round(y)))}
}
if(ogs.fresh){
if(ogvNow()>ogs.fresh.until){ogs.fresh=null;ogvQueue()}
else setTimeout(ogvQueue,OGS_FRESH_TIME/4)
}
}
function ogsHitCard(world){
if(!ogs.carded.size)return null
const id=ogsCardHit(ogs.carded,ogv.positions,world[0],world[1])
return id?ogv.byId.get(id)||null:null
}
function ogsHoverCard(tip,node){
tip.classList.remove("osg-tip-rich")
if(node.cluster)return false
const entity=ogsEntity(node.id)
if(!entity)return false
const reveal=ogsReveal()
const card=ogsCardOf(node)
tip.classList.add("osg-tip-rich")
const head=ogvElement("div","osg-hover-head")
const image=card.thumbnail?ogsThumb(node.id):null
if(image)head.appendChild(ogvElement("img","osg-hover-thumb","",{src:image.src,alt:""}))
else{const plate=ogvElement("span","osg-hover-plate");const icon=osvIcon("osint-"+oscType(node.type).icon);icon.classList.add("osg-ink-"+node.type);plate.appendChild(icon);head.appendChild(plate)}
const names=ogvElement("div","osg-hover-names")
names.append(ogvElement("span","osg-tip-kind",card.typeLabel),ogvElement("span","osg-tip-name",node.text))
if(card.handle||card.platform)names.appendChild(ogvElement("span","osg-hover-handle",[card.handle,card.platform].filter(Boolean).join(" \u00b7 ")))
head.appendChild(names)
tip.appendChild(head)
if(card.tags.length){const tags=ogvElement("div","osg-hover-tags");card.tags.slice(0,8).forEach((tag)=>tags.appendChild(ogvElement("span","osg-hover-tag",tag)));tip.appendChild(tags)}
const fields=oscKeyFields(entity,reveal,4)
if(fields.length){const list=ogvElement("dl","osg-hover-fields");fields.forEach((field)=>{list.append(ogvElement("dt","",field.label),ogvElement("dd","",HostGraphLayout.labelText(field.value,60)))});tip.appendChild(list)}
tip.appendChild(ogvElement("span","osg-tip-facts",ogcFacts(node,{pinned:!!ogv.pins[node.id]}).join(", ")))
if(card.completeness>=0){
const meter=ogvElement("div","osg-hover-meter")
const bar=ogvElement("i","osg-hover-bar is-"+ogsRing(card.completeness).tone)
bar.style.setProperty("--osg-meter",String(card.completeness))
meter.append(ogvElement("span","osg-hover-meter-label",card.completeness+"% complete"),bar)
tip.appendChild(meter)
if(card.missing.length)tip.appendChild(ogvElement("span","osg-hover-missing","Missing: "+card.missing.slice(0,6).join(", ")+(card.missing.length>6?" and "+(card.missing.length-6)+" more":"")))
}
if(card.toSort)tip.appendChild(ogvElement("span","osg-hover-sort","To sort: give it a type when you know what it is."))
return true
}
const LoyaOsintStudio={state:ogs,openComposer:ogsComposerOpen,closeComposer:ogsComposerClose,dropFiles:ogsDropFiles,togglePick:ogsTogglePick,addFrame:ogsFrameAdd,pickAll:ogsPickAll,clearPicks:()=>ogsClearPicks(false),acceptPair:ogsPairAccept,align:ogsAlignPicked,undo:ogsUndo,redo:ogsRedo,linkFrom:(id)=>ogsLinkStart(id,false),menuAt:ogsMenuAt,escape:ogsEscape}
if(typeof window!=="undefined")window.LoyaOsintStudio=LoyaOsintStudio
