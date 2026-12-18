const PhysicalView=(()=>{
const core=PhysicalCore
const TOOLS=[["select","Select and move","phys-cursor","V"],["room","Room","phys-room","R"],["wall","Wall","phys-wall","W"],["door","Door","phys-door","D"],["window","Window","phys-window","N"],["zone","Zone","phys-zone","Z"],["label","Label","phys-label","T"],["measure","Measure","phys-measure","M"],["outline","Floor shape","phys-outline","O"]]
const TOOL_HINTS={select:"Click an item to open its card. Drag to move, drag on empty space to select several.",room:"Drag to draw a room with its walls. Hold Shift for an open area without walls.",wall:"Drag to draw a wall. Hold Shift for a straight line.",door:"Click a wall to place a door, or drag along the wall for a wider one. With a door selected, F flips the side it opens to and Shift+F flips the hinge.",window:"Click a wall to place a window, or drag along the wall.",zone:"Drag to mark a zone, for example a restricted area.",label:"Click to place a text label.",measure:"Drag to measure a distance."}
const VIEWS=[["plan","Plan","phys-plan","Flat floor plan"],["model","Model","phys-model","Overhead 3D model"],["walk","Walk","phys-walk","First person 3D walk"]]
const MODES=[["cursor","Cursor","phys-cursor","The mouse points and clicks"],["control","Control","phys-control","WASD and arrows move"]]
const GRID=0.5
const PAN_KEYS={KeyW:[0,1],ArrowUp:[0,1],KeyS:[0,-1],ArrowDown:[0,-1],KeyA:[1,0],ArrowLeft:[1,0],KeyD:[-1,0],ArrowRight:[-1,0]}
const DATA_URI=/^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+\/=]+$/
const views=new Set()
const remembered=new Map()
let kindsCache=null
let counter=0
function el(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text)
if(attributes)Object.keys(attributes).forEach((key)=>{const value=attributes[key];if(value===false||value===null||value===undefined)return;node.setAttribute(key,value===true?"":String(value))})
return node
}
function icon(name){return el("i","icon icon-"+name,"",{"aria-hidden":"true"})}
function button(className,label,iconName,attributes){
const node=el("button",className,"",Object.assign({type:"button"},attributes||{}))
if(iconName)node.appendChild(icon(iconName))
if(label)node.appendChild(el("span","",label))
return node
}
function call(method,payload){return typeof bridgeCall==="function"?bridgeCall("physical."+method,[payload||{}]):Promise.reject(new Error("bridge missing"))}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function reduced(){return document.documentElement.getAttribute("data-motion")==="reduce"}
function readBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]||"");reader.onerror=()=>reject(new Error("The file could not be read"));reader.readAsDataURL(file)})}
function createView(host,context){
const uid="phm"+(++counter)
const scope={target_id:context&&context.target_id?String(context.target_id):"",workspace_id:context&&context.workspace_id?String(context.workspace_id):""}
const scopeKey=scope.workspace_id+"/"+scope.target_id
const view={uid,status:"loading",message:"",kinds:[],maps:[],map:null,floors:[],floorIndex:0,items:[],histories:new Map(),mode:"cursor",dim:"plan",tool:"select",snap:true,camera:null,userMoved:false,selected:new Set(),hover:"",drag:null,preview:null,placing:null,clipboard:[],card:null,tab:"objects",source:"objects",data:{query:"",groups:null,loading:false,error:"",note:"",opened:new Set(["hosts"]),token:0,timer:0,refocus:false},query:"",thumbs:new Map(),thumbAsked:new Set(),backdrop:"",readOnly:!!(context&&context.read_only),saving:0,queue:Promise.resolve(),frame:0,panFrame:0,panKeys:new Set(),token:0,destroyed:false,walk:null,walkNote:"",shape:null,shapeDraft:null,shapeActive:-1,towerFloor:-1,demo:[],entities:null,pointer:null,you:null,hint:""}
const root=el("div","phm","",{"data-view":"plan","data-mode":"cursor"})
const dom={}
host.textContent=""
host.classList.add("phm-host")
host.appendChild(root)
function build(){
const bar=el("header","phm-bar")
const title=el("div","phm-title")
title.appendChild(icon("phys-map"))
dom.mapPick=button("phm-map-pick","","",{"aria-haspopup":"menu",title:"Choose a map"})
dom.mapName=el("span","phm-map-name","Physical Map")
dom.mapPick.appendChild(dom.mapName)
dom.mapPick.appendChild(icon("phm-dots"))
title.appendChild(dom.mapPick)
dom.crumb=el("span","phm-crumb")
title.appendChild(dom.crumb)
bar.appendChild(title)
dom.views=el("div","phm-switch","",{role:"tablist","aria-label":"View"})
VIEWS.forEach((entry)=>{const node=button("phm-switch-button",entry[1],entry[2],{role:"tab","data-dim":entry[0],title:entry[3]});dom.views.appendChild(node)})
bar.appendChild(dom.views)
dom.modes=el("div","phm-switch","",{role:"group","aria-label":"Mouse and keyboard mode"})
MODES.forEach((entry)=>{const node=button("phm-switch-button",entry[1],entry[2],{"data-mode":entry[0],title:entry[3],"aria-pressed":"false"});dom.modes.appendChild(node)})
bar.appendChild(dom.modes)
bar.appendChild(el("span","phm-spacer"))
dom.saved=el("span","phm-saved","",{role:"status","aria-live":"polite"})
bar.appendChild(dom.saved)
dom.undo=button("phm-icon-button","","phm-undo",{title:"Undo (Ctrl+Z)","aria-label":"Undo"})
dom.redo=button("phm-icon-button","","phm-redo",{title:"Redo (Ctrl+Y)","aria-label":"Redo"})
bar.appendChild(dom.undo)
bar.appendChild(dom.redo)
dom.dockToggle=button("phm-icon-button","","phys-palette",{title:"Objects and details panel","aria-label":"Objects and details panel","aria-pressed":"true"})
bar.appendChild(dom.dockToggle)
dom.project=button("phm-button phm-project","Project","phys-project",{"aria-haspopup":"menu"})
bar.appendChild(dom.project)
root.appendChild(bar)
const body=el("div","phm-body")
const rail=el("nav","phm-rail","",{"aria-label":"Drawing tools and floors"})
dom.tools=el("div","phm-tools","",{role:"toolbar","aria-label":"Drawing tools","aria-orientation":"vertical"})
TOOLS.forEach((entry)=>dom.tools.appendChild(button("phm-tool","",entry[2],{"data-tool":entry[0],title:entry[1]+" ("+entry[3]+")","aria-label":entry[1],"aria-pressed":"false"})))
dom.snap=button("phm-tool phm-tool-snap","","phys-snap",{title:"Snap to the grid and to wall ends (S)","aria-label":"Snap","aria-pressed":"true"})
dom.tools.appendChild(dom.snap)
rail.appendChild(dom.tools)
dom.tower=el("div","phm-tower","",{role:"group","aria-label":"Floors"})
rail.appendChild(dom.tower)
body.appendChild(rail)
dom.stage=el("div","phm-stage")
dom.svg=document.createElementNS("http://www.w3.org/2000/svg","svg")
dom.svg.setAttribute("class","phm-plan")
dom.svg.setAttribute("tabindex","0")
dom.svg.setAttribute("role","application")
dom.svg.setAttribute("aria-label","Floor plan editor. Use the list On this floor in the side panel to reach every item with the keyboard.")
dom.svg.innerHTML="<defs>"+PhysicalPlan.defs(uid)+'</defs><rect class="phm-backdrop-dots" width="100%" height="100%" fill="url(#'+uid+'-dots)"/><g class="phm-scene"></g>'
dom.scene=dom.svg.querySelector(".phm-scene")
dom.stage.appendChild(dom.svg)
dom.walkHost=el("div","phm-walk is-hidden")
dom.stage.appendChild(dom.walkHost)
dom.banner=el("div","phm-banner is-hidden","",{role:"status"})
dom.stage.appendChild(dom.banner)
dom.hint=el("div","phm-hint","",{role:"status","aria-live":"polite"})
dom.stage.appendChild(dom.hint)
dom.zoom=el("div","phm-zoom","",{role:"group","aria-label":"Zoom"})
dom.zoomOut=button("phm-icon-button","","phm-zoom-out",{title:"Zoom out (-)","aria-label":"Zoom out"})
dom.fit=button("phm-icon-button","","phys-fit",{title:"Fit the floor (0)","aria-label":"Fit the floor"})
dom.zoomIn=button("phm-icon-button","","phm-zoom-in",{title:"Zoom in (+)","aria-label":"Zoom in"})
dom.turnLeft=button("phm-icon-button phm-orbit","","phys-rotate",{title:"Turn the model (Q)","aria-label":"Turn the model left"})
dom.turnRight=button("phm-icon-button phm-orbit phm-orbit-right","","phys-rotate",{title:"Turn the model (E)","aria-label":"Turn the model right"})
;[dom.turnLeft,dom.zoomOut,dom.fit,dom.zoomIn,dom.turnRight].forEach((node)=>dom.zoom.appendChild(node))
dom.stage.appendChild(dom.zoom)
dom.state=el("div","phm-state is-hidden")
dom.stage.appendChild(dom.state)
body.appendChild(dom.stage)
dom.dock=el("aside","phm-dock","",{"aria-label":"Objects and details"})
dom.tabs=el("div","phm-tabs","",{role:"tablist","aria-label":"Side panel"})
;[["objects","Objects"],["items","On this floor"],["details","Details"]].forEach((entry)=>dom.tabs.appendChild(button("phm-tab",entry[1],"",{role:"tab","data-tab":entry[0]})))
dom.dock.appendChild(dom.tabs)
dom.panel=el("div","phm-panel","",{role:"tabpanel"})
dom.dock.appendChild(dom.panel)
body.appendChild(dom.dock)
root.appendChild(body)
dom.status=el("footer","phm-status")
;["coords","scale","snapText","selection","count","source"].forEach((name)=>{dom[name]=el("span","phm-status-cell phm-status-"+name);dom.status.appendChild(dom[name])})
root.appendChild(dom.status)
dom.menu=el("div","phm-menu is-hidden","",{role:"menu"})
root.appendChild(dom.menu)
}
function floor(){return view.floors[view.floorIndex]||null}
function history(){const current=floor();if(!current)return core.historyCreate();if(!view.histories.has(current.uid))view.histories.set(current.uid,core.historyCreate(200));return view.histories.get(current.uid)}
function editable(){return !view.readOnly&&view.status==="ready"&&!!floor()}
function spec(item){return core.kindSpec(view.kinds,item)}
function itemByUid(itemUid){return view.items.find((item)=>item.uid===itemUid)||null}
function setHint(text){view.hint=text||"";dom.hint.textContent=view.hint;dom.hint.classList.toggle("is-hidden",!view.hint)}
function defaultHint(){
if(view.status!=="ready")return ""
if(view.dim==="walk")return view.mode==="control"?PhysicalWalk.WALK_HINT:"Choose Control to walk. Drag or hold the right mouse button to look around, click a pin or an object to open its card."
if(view.placing)return "Click on the floor to place the "+view.placing.label.toLowerCase()+". Esc cancels."
if(view.mode==="control")return view.dim==="model"?"WASD or arrows move the view, Q and E turn the model, drag to orbit.":"WASD or arrows move the view, drag to pan, the wheel zooms."
if(view.readOnly)return "This profile is read only. Click an item to open its card."
if(view.tool==="outline")return shapeHint()
return TOOL_HINTS[view.tool]||""
}
function stageSize(){const box=dom.stage.getBoundingClientRect();return {width:Math.max(200,box.width),height:Math.max(160,box.height)}}
function fit(){
const current=floor()
if(!current)return
const size=stageSize()
const next=core.viewCreate(current,size.width,size.height,view.dim==="model"?"model":"plan")
if(view.camera&&view.camera.mode==="model"&&next.mode==="model"){next.yaw=view.camera.yaw;next.pitch=view.camera.pitch}
view.camera=next
view.userMoved=false
paint()
}
function paint(){
if(view.frame||view.destroyed)return
view.frame=requestAnimationFrame(()=>{view.frame=0;paintNow()})
}
function paintNow(){
if(view.destroyed||view.status!=="ready"||!floor()||!view.camera||view.dim==="walk")return
dom.scene.innerHTML=PhysicalPlan.render({camera:view.camera,floor:shapeFloor(),outline:shapeScene(),items:view.items,kinds:view.kinds,selected:view.selected,hover:view.hover,preview:view.preview,prefix:uid,thumbs:view.thumbs,backdrop:view.backdrop,handles:editable()&&view.mode==="cursor"&&view.tool==="select",you:view.you})
syncStatus()
}
function syncStatus(){
const current=floor()
dom.coords.textContent=view.pointer?"X "+view.pointer.x.toFixed(2)+"  Y "+view.pointer.y.toFixed(2)+" m":""
dom.scale.textContent=view.camera&&view.dim!=="walk"?"1 m = "+Math.round(view.camera.scale)+" px":view.you&&view.you.zone?view.you.zone:""
dom.snapText.textContent=view.snap?"Snap "+GRID+" m":"Snap off"
dom.selection.textContent=view.selected.size?view.selected.size+" selected":""
dom.count.textContent=current?view.items.length+" of "+core.LIMITS.items+" items":""
const state=core.historyState(history())
dom.undo.disabled=!editable()||!state.undo
dom.redo.disabled=!editable()||!state.redo
dom.saved.textContent=view.saving?"Saving...":""
}
function syncChrome(){
root.dataset.view=view.dim
root.dataset.mode=view.mode
root.classList.toggle("is-readonly",view.readOnly)
root.classList.toggle("is-placing",!!view.placing)
root.dataset.tool=view.tool
dom.views.querySelectorAll("[data-dim]").forEach((node)=>{const on=node.dataset.dim===view.dim;node.classList.toggle("is-on",on);node.setAttribute("aria-selected",String(on));node.tabIndex=on?0:-1})
dom.modes.querySelectorAll("[data-mode]").forEach((node)=>{const on=node.dataset.mode===view.mode;node.classList.toggle("is-on",on);node.setAttribute("aria-pressed",String(on))})
const drawing=editable()&&view.dim!=="walk"&&view.mode==="cursor"
dom.tools.querySelectorAll("[data-tool]").forEach((node)=>{const on=node.dataset.tool===view.tool;node.classList.toggle("is-on",on&&drawing);node.setAttribute("aria-pressed",String(on&&drawing));node.disabled=!drawing&&node.dataset.tool!=="select"})
dom.snap.classList.toggle("is-on",view.snap)
dom.snap.setAttribute("aria-pressed",String(view.snap))
const current=floor()
dom.mapName.textContent=view.map?view.map.name:"Physical Map"
dom.crumb.textContent=current?"F"+core.floorCode(view.floorIndex)+" / "+current.name+" / "+current.width_m+" x "+current.depth_m+" m":""
dom.svg.classList.toggle("is-hidden",view.dim==="walk")
dom.walkHost.classList.toggle("is-hidden",view.dim!=="walk")
dom.zoom.classList.toggle("is-hidden",view.dim==="walk")
dom.turnLeft.classList.toggle("is-hidden",view.dim!=="model")
dom.turnRight.classList.toggle("is-hidden",view.dim!=="model")
dom.banner.textContent=view.walkNote
dom.banner.classList.toggle("is-hidden",!view.walkNote)
dom.dock.classList.toggle("is-hidden",root.classList.contains("is-dock-closed"))
dom.source.textContent=view.readOnly?"Read only":view.map&&isDemo(view.map)?"Demo data":""
setHint(defaultHint())
renderTower()
renderDock()
syncStatus()
}
function isDemo(map){return !!map&&(view.demo.indexOf(map.uid)>=0||map.demo===true)}
function renderTower(){
dom.tower.textContent=""
dom.tower.appendChild(el("span","phm-tower-label","Floors"))
const stack=el("div","phm-tower-stack")
view.floors.map((entry,index)=>({entry,index})).reverse().forEach((found)=>{
const node=button("phm-slab-button"+(found.index===view.floorIndex?" is-on":""),"","",{title:found.entry.name+" ("+found.entry.width_m+" x "+found.entry.depth_m+" m)","aria-label":"Floor "+(found.index+1)+": "+found.entry.name,"aria-pressed":String(found.index===view.floorIndex),"data-floor":String(found.index)})
node.appendChild(el("span","phm-slab-shape","",{"aria-hidden":"true"}))
node.appendChild(el("span","phm-slab-code",core.floorCode(found.index)))
stack.appendChild(node)
})
const scroll=dom.towerStack?dom.towerStack.scrollTop:0
dom.towerStack=stack
dom.tower.appendChild(stack)
stack.scrollTop=scroll
const active=stack.querySelector(".is-on")
if(active&&view.towerFloor!==view.floorIndex){
view.towerFloor=view.floorIndex
if(active.offsetTop<stack.scrollTop)stack.scrollTop=active.offsetTop
else if(active.offsetTop+active.offsetHeight>stack.scrollTop+stack.clientHeight)stack.scrollTop=active.offsetTop+active.offsetHeight-stack.clientHeight
}
if(!view.readOnly&&view.map){
const add=button("phm-tool","","phm-add",{title:"Add a floor","aria-label":"Add a floor","data-floor-action":"add"})
add.disabled=view.floors.length>=core.LIMITS.floors
const edit=button("phm-tool","","phm-settings",{title:"Floor settings","aria-label":"Floor settings","data-floor-action":"edit"})
edit.disabled=!floor()
dom.tower.appendChild(add)
dom.tower.appendChild(edit)
}
}
function renderDock(){
if(view.tab==="details"&&!view.card)view.tab="objects"
dom.tabs.querySelectorAll("[data-tab]").forEach((node)=>{const on=node.dataset.tab===view.tab;node.classList.toggle("is-on",on);node.setAttribute("aria-selected",String(on));node.tabIndex=on?0:-1;if(node.dataset.tab==="details")node.disabled=!view.card})
dom.panel.textContent=""
dom.panel.className="phm-panel phm-panel-"+view.tab
if(view.tab==="objects")renderPalette()
else if(view.tab==="items")renderList()
else renderCard()
}
function renderPalette(){
if(dataReady()){
const sources=el("div","phm-sources","",{role:"tablist","aria-label":"What to place"})
;[["objects","Objects"],["data","From your data"]].forEach((entry)=>{const on=view.source===entry[0];const node=button("phm-source"+(on?" is-on":""),entry[1],"",{role:"tab","aria-selected":String(on),tabindex:on?"0":"-1","data-source":entry[0]});sources.appendChild(node)})
const pick=(id,focus)=>{if(id===view.source)return;view.source=id;if(id==="data"&&!view.data.groups)dataLoad();renderDock();if(focus){const again=dom.panel.querySelector(".phm-source.is-on");if(again)again.focus()}}
sources.addEventListener("click",(event)=>{const node=event.target.closest("[data-source]");if(node)pick(node.dataset.source,false)})
sources.addEventListener("keydown",(event)=>{if(event.key!=="ArrowLeft"&&event.key!=="ArrowRight")return;event.preventDefault();event.stopPropagation();pick(view.source==="objects"?"data":"objects",true)})
dom.panel.appendChild(sources)
}else view.source="objects"
if(view.source==="data"){renderData();return}
const search=el("input","phm-input phm-search","",{type:"search",placeholder:"Find an object...","aria-label":"Find an object",autocomplete:"off",spellcheck:"false",maxlength:"60"})
search.value=view.query
dom.panel.appendChild(search)
const list=el("div","phm-palette")
dom.panel.appendChild(list)
const fill=()=>{
list.textContent=""
if(view.readOnly){list.appendChild(el("p","phm-card-note","This profile is read only, so nothing can be added."));return}
const groups=core.paletteGroups(view.kinds,view.query)
if(!groups.length){list.appendChild(el("p","phm-card-note","No object matches."));return}
list.appendChild(el("p","phm-card-note","Drag an object onto the floor, or click it and then click the floor."))
groups.forEach((group)=>{
list.appendChild(el("h4","phm-card-label",group.name))
const grid=el("div","phm-tiles")
group.tiles.forEach((tile)=>{
const node=button("phm-tile"+(view.placing&&view.placing.kind===tile.kind&&view.placing.type===tile.type?" is-on":""),tile.label,core.iconClass(tile.icon),{draggable:"true","data-kind":tile.kind,"data-type":tile.type,title:"Drag "+tile.label+" onto the floor"})
grid.appendChild(node)
})
list.appendChild(grid)
})
}
fill()
search.addEventListener("input",()=>{view.query=search.value;fill()})
}
function dataReady(){return typeof bridgeResolve==="function"&&!!bridgeResolve("physical.data_sources")}
function dataLoad(){
const data=view.data
if(!view.map||!dataReady())return Promise.resolve(false)
const token=++data.token
data.loading=!data.groups
return call("data_sources",core.dataRequest(view.map.uid,{query:data.query})).then((result)=>{
if(view.destroyed||token!==data.token)return false
const found=core.dataGroups(result)
data.loading=false;data.error="";data.groups=found.groups;data.note=found.note
if(data.query.trim())found.groups.forEach((group)=>{if(group.records.length)data.opened.add(group.id)})
if(view.tab==="objects"&&view.source==="data")renderDock()
return true
}).catch((error)=>{
if(view.destroyed||token!==data.token)return false
data.loading=false;data.error=core.errorText(error,"The records could not be loaded")
if(view.tab==="objects"&&view.source==="data")renderDock()
return false
})
}
function dataMore(group){
const data=view.data
const token=data.token
call("data_sources",core.dataRequest(view.map.uid,{query:data.query,kind:group.id,offset:group.next})).then((result)=>{
if(view.destroyed||token!==data.token)return
const page=result&&Array.isArray(result.kinds)?result.kinds.find((entry)=>entry&&entry.id===group.id):null
data.groups=data.groups.map((entry)=>entry.id===group.id?core.dataMerge(entry,page||{next_offset:null}):entry)
if(view.tab==="objects"&&view.source==="data")renderDock()
}).catch((error)=>toast(core.errorText(error,"More records could not be loaded"),"error"))
}
function dataRecordOf(ref){
const groups=view.data.groups||[]
for(let index=0;index<groups.length;index++){const found=groups[index].records.find((record)=>record.ref===ref);if(found)return found}
return null
}
function renderData(){
const data=view.data
const search=el("input","phm-input phm-search","",{type:"search",placeholder:"Find a record...","aria-label":"Find a record of this target",autocomplete:"off",spellcheck:"false",maxlength:"80"})
search.value=data.query
dom.panel.appendChild(search)
const list=el("div","phm-palette phm-data")
dom.panel.appendChild(list)
search.addEventListener("input",()=>{data.query=search.value;clearTimeout(data.timer);data.timer=setTimeout(()=>{data.refocus=true;dataLoad()},220)})
if(data.refocus){data.refocus=false;setTimeout(()=>{try{search.focus();search.setSelectionRange(search.value.length,search.value.length)}catch(_){}},0)}
if(view.readOnly){list.appendChild(el("p","phm-card-note","This profile is read only, so nothing can be added."));return}
if(data.loading||(!data.groups&&!data.error)){list.appendChild(el("p","phm-card-note","Loading the records...",{role:"status"}));if(!data.groups&&!data.loading)dataLoad();return}
if(data.error){list.appendChild(el("p","phm-card-note is-warning",data.error,{role:"alert"}));return}
const filled=data.groups.filter((group)=>group.total>0)
if(!filled.length){list.appendChild(el("p","phm-card-note",data.query.trim()?"No record matches.":data.note||"The target of this map has no records yet."));return}
list.appendChild(el("p","phm-card-note","Drag a host onto the floor to place the real device. Its card then shows the scan data."))
filled.forEach((group)=>{
const open=data.opened.has(group.id)
const head=button("phm-data-group"+(open?" is-open":""),group.label,group.icon,{"aria-expanded":String(open)})
head.appendChild(el("span","phm-data-count",String(group.total)))
head.addEventListener("click",()=>{if(open)data.opened.delete(group.id);else data.opened.add(group.id);renderDock()})
list.appendChild(head)
if(!open)return
const rows=el("div","phm-data-rows")
group.records.forEach((record)=>{
const reason=core.dataReason(record)
const on=view.placing&&view.placing.recordRef===record.ref
const node=el("button","phm-tile phm-record"+(on?" is-on":"")+(reason?" is-fixed":""),"",{type:"button",draggable:reason?"false":"true","data-record":record.ref,"aria-disabled":reason?"true":"false",title:reason||"Drag "+record.label+" onto the floor, or click it and then click the floor"})
const text=el("span","phm-record-text")
text.append(el("span","phm-record-label",record.label),el("span","phm-record-sub",record.sub))
node.append(icon(group.icon),text)
rows.appendChild(node)
})
if(group.next!==null){const more=button("phm-data-more","Show more ("+(group.total-group.records.length)+")","");more.addEventListener("click",()=>dataMore(group));rows.appendChild(more)}
list.appendChild(rows)
})
}
function renderList(){
const list=el("div","phm-list")
if(!view.items.length){list.appendChild(el("p","phm-card-note","Nothing on this floor yet."));dom.panel.appendChild(list);return}
const groups=new Map()
core.sortForPaint(view.items).reverse().forEach((item)=>{const name=(spec(item)||{}).kindLabel||item.kind;if(!groups.has(name))groups.set(name,[]);groups.get(name).push(item)})
groups.forEach((items,name)=>{
list.appendChild(el("h4","phm-card-label",name+" ("+items.length+")"))
items.slice(0,300).forEach((item)=>{
const found=spec(item),status=core.itemStatus(item,found)
const node=button("phm-list-row"+(view.selected.has(item.uid)?" is-on":""),core.itemTitle(item,found).slice(0,48),core.iconClass(found?found.icon:core.KIND_ICONS[item.kind]),{"data-uid":item.uid})
if(["pin","device","camera","entry"].indexOf(item.kind)>=0)node.appendChild(el("span","phm-list-status is-"+status,status==="finding"?"Finding":status==="missing"?"Missing data":"Known"))
list.appendChild(node)
})
})
dom.panel.appendChild(list)
}
function cardApi(){
const item=itemByUid(view.card.uid)
if(!item)return null
const found=spec(item)
return {item,spec:found,kinds:view.kinds,card:view.card.data,loading:view.card.loading,error:view.card.error,editing:view.card.editing,focusField:view.card.focusField,readOnly:!editable(),canPhoto:item.kind==="pin"||item.kind==="device"||item.kind==="camera"||item.kind==="entry",types:core.kindTypes(view.kinds,item.kind),entities:view.entities,items:view.items,
onSwing:(what)=>flipDoor(item.uid,what),
onClose:()=>closeCard(),
onEdit:(field)=>{view.card.editing=true;view.card.focusField=field||"";loadEntities();renderDock()},
onCancel:()=>{view.card.editing=false;renderDock();dom.svg.focus()},
onSave:(next)=>{view.card.editing=false;commit(view.items,view.items.map((entry)=>entry.uid===next.uid?next:entry)).then(()=>loadCard(next.uid));renderDock()},
onDelete:()=>removeItems([item.uid]),
onAccept:()=>{const next=core.clone(item);next.source="operator";commit(view.items,view.items.map((entry)=>entry.uid===next.uid?next:entry));renderDock()},
onPhoto:(file)=>attachPhoto(item,file),
onPhotoRemove:()=>call("photo_remove",{item_uid:item.uid}).then(()=>{view.thumbs.delete(item.uid);view.thumbAsked.delete(item.uid);return reloadItems()}).then(()=>loadCard(item.uid)).catch((error)=>toast(core.errorText(error,"The photo could not be removed"),"error")),
onLink:(link)=>openLink(link),
onFocus:()=>focusItem(item)}
}
function renderCard(){
const box=el("div","phm-card")
dom.panel.appendChild(box)
const api=view.card?cardApi():null
if(!api){box.appendChild(el("p","phm-card-note","Click an item on the map to see what is known about it."));return}
PhysicalCard.render(box,api)
}
function openCard(itemUid,editing){
const item=itemByUid(itemUid)
if(!item)return
view.selected=new Set([itemUid])
view.card={uid:itemUid,data:null,loading:false,error:"",editing:!!editing&&editable(),focusField:""}
view.tab="details"
root.classList.remove("is-dock-closed")
dom.dockToggle.setAttribute("aria-pressed","true")
if(view.card.editing)loadEntities()
syncChrome()
paint()
loadCard(itemUid)
}
function closeCard(){view.card=null;view.tab="objects";renderDock();if(view.dim!=="walk")dom.svg.focus()}
function loadCard(itemUid){
if(!view.card||view.card.uid!==itemUid)return Promise.resolve()
const item=itemByUid(itemUid)
if(!item)return Promise.resolve()
view.card.loading=true
const token=++view.token
return view.queue.then(()=>call("item_card",{uid:itemUid})).then((card)=>{
if(!view.card||view.card.uid!==itemUid||view.destroyed)return
view.card.loading=false
view.card.error=""
view.card.data=core.normalizeCard(card,itemByUid(itemUid)||item,spec(item))
if(view.card.data.photo&&DATA_URI.test(view.card.data.photo)&&!view.thumbs.has(itemUid)){view.thumbs.set(itemUid,view.card.data.photo);paint()}
if(token===view.token&&view.tab==="details"&&!view.card.editing)renderDock()
}).catch((error)=>{
if(!view.card||view.card.uid!==itemUid||view.destroyed)return
view.card.loading=false
view.card.data=null
view.card.error=core.unavailable(error)?"":core.errorText(error,"Linked data could not be loaded")
if(view.tab==="details"&&!view.card.editing)renderDock()
})
}
function loadEntities(){
const targetId=view.map&&view.map.target_id?String(view.map.target_id):scope.target_id
if(view.entities||!targetId||typeof bridgeCall!=="function")return
view.entities={person:[],host:[],account:[],loading:true}
bridgeCall("osint.view",[targetId]).then((result)=>{
const list=result&&Array.isArray(result.entities)?result.entities:[]
const pick=(types)=>list.filter((entity)=>entity&&entity.ref&&types.indexOf(entity.type)>=0).slice(0,400).map((entity)=>({ref:String(entity.ref),label:String(entity.label||entity.ref).slice(0,80),target_id:targetId}))
view.entities={person:pick(["person"]),host:pick(["host","target","organization"]),account:pick(["account","username","email"])}
if(view.card&&view.card.editing&&!dom.panel.contains(document.activeElement))renderDock()
}).catch(()=>{view.entities={person:[],host:[],account:[]}})
}
function openLink(link){
const targetId=link.target_id||(view.map&&view.map.target_id)||scope.target_id
if(link.kind==="finding"){if(typeof goToPage==="function")goToPage("reporting");return}
if(!targetId||typeof profilesOpenForm!=="function"){toast("This link has no profile to open","error");return}
const open=()=>profilesOpenForm(String(targetId),{view:link.kind==="host"?"form":"osint"})
if(context&&typeof context.show==="function"&&String(targetId)===scope.target_id){context.show(link.kind==="host"?"form":"osint");return}
if(typeof goToPage==="function")Promise.resolve(goToPage("targets")).then(open)
else open()
}
function focusItem(item){
if(view.dim==="walk"){setDim("plan")}
const centre=core.itemCenter(item),size=stageSize(),spot=core.viewProject(view.camera,centre.x,centre.y,0)
view.camera=Object.assign({},view.camera,{offsetX:view.camera.offsetX+size.width/2-spot.x,offsetY:view.camera.offsetY+size.height/2-spot.y})
view.userMoved=true
view.selected=new Set([item.uid])
paint()
}
function attachPhoto(item,file){
if(file.size>12*1024*1024){toast("That picture is larger than 12 MB","error");return}
readBase64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>call("photo_attach",{item_uid:item.uid,staged_id:upload&&upload.path?upload.path:""})).then((result)=>{
const picture=result&&(result.thumbnail||result.data_uri)
if(picture&&DATA_URI.test(picture))view.thumbs.set(item.uid,picture)
else{view.thumbs.delete(item.uid);view.thumbAsked.delete(item.uid)}
toast("Photo attached")
return reloadItems()
}).then(()=>loadCard(item.uid)).catch((error)=>toast(core.errorText(error,"The photo could not be attached"),"error"))
}
function loadThumbs(){
view.items.forEach((item)=>{
const photo=core.itemData(item).photo
if(!photo||view.thumbs.has(item.uid)||view.thumbAsked.has(item.uid))return
view.thumbAsked.add(item.uid)
call("thumbnail",{ref:photo}).then((result)=>{
const picture=result&&result.data_uri
if(view.destroyed||!picture||!DATA_URI.test(picture))return
view.thumbs.set(item.uid,picture)
paint()
if(view.walk&&view.dim==="walk")view.walk.rebuild()
}).catch(()=>{})
})
}
function showState(kind,title,text,actions){
view.status=kind
dom.state.textContent=""
dom.state.classList.remove("is-hidden")
root.classList.add("is-blocked")
const box=el("div","phm-state-box")
const art=el("div","phm-state-art","",{"aria-hidden":"true"})
art.appendChild(icon(kind==="loading"?"phm-refresh":kind==="empty"?"phys-map":"phys-missing"))
box.appendChild(art)
box.appendChild(el("h3","phm-state-title",title))
if(text)box.appendChild(el("p","phm-state-text",text))
const row=el("div","phm-state-actions")
;(actions||[]).forEach((action)=>{const node=button("phm-button"+(action.primary?" is-primary":""),action.label,action.icon||"");node.addEventListener("click",action.run);row.appendChild(node)})
if(row.firstChild)box.appendChild(row)
dom.state.appendChild(box)
syncChrome()
}
function hideState(){view.status="ready";dom.state.classList.add("is-hidden");root.classList.remove("is-blocked")}
function failState(error,fallback){
if(core.unavailable(error))showState("unavailable","The Physical Map service is not ready","This build does not answer the map service yet. Nothing is lost, try again after the next start.",[{label:"Try again",primary:true,icon:"phm-refresh",run:()=>load()}])
else showState("error","The map could not be loaded",core.errorText(error,fallback),[{label:"Try again",primary:true,icon:"phm-refresh",run:()=>load()}])
}
function loadDemoState(){return call("demo_state",{}).then((result)=>{view.demo=result&&Array.isArray(result.maps)?result.maps.map(String):[]}).catch(()=>{view.demo=[]})}
function load(wantedUid){
const token=++view.token
if(view.status!=="ready")showState("loading","Loading the map...","",[])
const kinds=kindsCache?Promise.resolve(kindsCache):call("kinds",{}).then((result)=>{kindsCache=core.normalizeKinds(result);return kindsCache})
return Promise.all([kinds,call("maps",scope.target_id?{target_id:scope.target_id}:{}),loadDemoState()]).then((results)=>{
if(view.destroyed||token!==view.token)return
view.kinds=results[0]
view.maps=results[1]&&Array.isArray(results[1].maps)?results[1].maps:[]
if(!view.maps.length){
view.map=null
view.floors=[]
view.items=[]
const actions=view.readOnly?[]:[{label:"New map",primary:true,icon:"phm-add",run:()=>newMap()},{label:"Load demo map",icon:"phys-model",run:()=>demoCreate()},{label:"Import JSON",icon:"phm-upload",run:()=>importJson()}]
showState("empty",scope.target_id?"No physical map for this profile yet":"No physical maps in this workspace yet","Draw the floors of a site, drop desks, devices and cameras on them, and pin the people you know. The demo map shows how a finished one looks.",actions)
return
}
const wanted=wantedUid||remembered.get(scopeKey)||(view.map&&view.map.uid)
const chosen=view.maps.find((map)=>map.uid===wanted)||view.maps[0]
return loadMap(chosen.uid)
}).catch((error)=>{if(!view.destroyed&&token===view.token)failState(error,"The maps could not be listed")})
}
function loadMap(mapUid,floorUid){
return call("map",{uid:mapUid}).then((result)=>{
if(view.destroyed)return
if(!view.map||!result.map||view.map.uid!==result.map.uid){view.data.groups=null;view.data.error="";view.data.token++}
view.map=result.map
view.floors=(Array.isArray(result.floors)?result.floors:[]).slice().sort((first,second)=>core.finite(first.position,0)-core.finite(second.position,0))
remembered.set(scopeKey,mapUid)
view.entities=null
const wanted=floorUid||(floor()&&floor().uid)
const index=view.floors.findIndex((entry)=>entry.uid===wanted)
view.floorIndex=index>=0?index:0
if(!view.floors.length){
hideState()
view.items=[]
showState("empty","This map has no floors yet","Add the first floor to start drawing.",view.readOnly?[]:[{label:"Add a floor",primary:true,icon:"phm-add",run:()=>floorDialog(null)}])
return
}
return loadFloor(true)
}).catch((error)=>{if(!view.destroyed)failState(error,"The map could not be opened")})
}
function loadFloor(refit){
const current=floor()
if(!current)return Promise.resolve()
return call("items",{floor_uid:current.uid}).then((result)=>{
if(view.destroyed||floor()!==current)return
view.items=result&&Array.isArray(result.items)?result.items:[]
view.selected=new Set(Array.from(view.selected).filter((itemUid)=>itemByUid(itemUid)))
if(view.card&&!itemByUid(view.card.uid))view.card=null
view.backdrop=""
hideState()
if(refit||!view.camera)fit()
syncChrome()
paint()
loadThumbs()
if(current.background)call("floor_background_get",{floor_uid:current.uid}).then((answer)=>{if(floor()===current&&answer&&DATA_URI.test(String(answer.data_uri||""))){view.backdrop=answer.data_uri;paint()}}).catch(()=>{})
if(view.walk&&view.dim==="walk")view.walk.rebuild()
}).catch((error)=>{if(!view.destroyed)failState(error,"The floor could not be loaded")})
}
function reloadItems(){return loadFloor(false)}
function send(ops){
if(!ops.length)return Promise.resolve(true)
const current=floor()
view.saving++
syncStatus()
const run=()=>call("items_batch",{floor_uid:current.uid,ops}).then((result)=>{
const saved=result&&Array.isArray(result.items)?result.items:[]
if(floor()===current&&saved.length){const byUid=new Map(saved.filter((item)=>item&&item.uid).map((item)=>[item.uid,item]));view.items=view.items.map((item)=>byUid.has(item.uid)?byUid.get(item.uid):item)}
return true
})
const done=view.queue.then(run)
view.queue=done.catch(()=>false)
return done.then((ok)=>{view.saving--;syncStatus();return ok},(error)=>{view.saving--;syncStatus();throw error})
}
function commit(before,after){
if(!editable())return Promise.resolve(false)
const diff=core.diffOps(before,after)
view.items=after
if(!diff.forward.length){paint();return Promise.resolve(false)}
const record=history()
core.historyPush(record,diff.forward,diff.inverse)
paint()
renderDockSoon()
return send(diff.forward).then(()=>{paint();loadThumbs();if(view.walk&&view.dim==="walk")view.walk.rebuild();return true}).catch((error)=>{
toast(core.errorText(error,"The change could not be saved"),"error")
record.undo.pop()
return reloadItems().then(()=>false)
})
}
let dockTimer=0
function renderDockSoon(){if(dockTimer)return;dockTimer=setTimeout(()=>{dockTimer=0;if(view.destroyed)return;if(view.tab==="items"||(view.tab==="details"&&view.card&&!view.card.editing))renderDock();renderTowerCount()},60)}
function renderTowerCount(){syncStatus()}
function replay(ops){
if(!ops||!editable())return
view.items=core.applyOps(view.items,ops)
view.selected=new Set(Array.from(view.selected).filter((itemUid)=>itemByUid(itemUid)))
if(view.card&&!itemByUid(view.card.uid)){view.card=null;view.tab="objects"}
paint()
renderDockSoon()
send(ops).then(()=>{paint();if(view.walk&&view.dim==="walk")view.walk.rebuild()}).catch((error)=>{toast(core.errorText(error,"The change could not be saved"),"error");reloadItems()})
}
function undo(){replay(core.historyUndo(history()))}
function redo(){replay(core.historyRedo(history()))}
function removeItems(uids){
if(!uids.length||!editable())return
const gone=new Set(uids)
view.selected=new Set()
if(view.card&&gone.has(view.card.uid)){view.card=null;view.tab="objects"}
commit(view.items,view.items.filter((item)=>!gone.has(item.uid)))
renderDock()
}
function addItem(item,openIt){
if(view.items.length>=core.LIMITS.items){toast("This floor already holds "+core.LIMITS.items+" items","error");return}
view.selected=new Set([item.uid])
commit(view.items,view.items.concat([item])).then((ok)=>{if(ok&&openIt)openCard(item.uid,openIt==="edit")})
}
function newItem(kind,geometry,data){return Object.assign({uid:core.newUid(),kind,x:0,y:0,w:0,h:0,u:0,v:0,rotation:0,z:0,data:data||{},source:"operator"},geometry)}
function setTool(tool){
view.tool=tool;view.placing=null;view.preview=null;view.drag=null
shapeReset()
if(tool!=="select")view.mode="cursor"
if(tool==="outline"){view.selected=new Set();if(view.dim==="model"){setDim("plan");return}}
syncChrome()
paint()
}
function setMode(mode){
view.mode=mode
view.panKeys.clear()
if(view.walk)view.walk.modeChanged()
syncChrome()
if(view.dim==="walk"&&view.walk)view.walk.focus()
else dom.svg.focus()
}
function ensureWalk(){
if(view.walk)return view.walk.ready
if(typeof PhysicalWalk==="undefined"||!PhysicalWalk.supported())return false
view.walk=PhysicalWalk.create({host:dom.walkHost,getFloor:floor,getItems:()=>view.items,getKinds:()=>view.kinds,getMode:()=>view.mode,thumbs:view.thumbs,reduced,
onInspect:(item)=>{if(view.walk)view.walk.release();openCard(item.uid)},
onExit:()=>{if(view.mode!=="cursor")setMode("cursor")},
onHint:(text)=>setHint(text),
onMove:(you)=>{view.you=you;view.pointer={x:you.x,y:you.y};syncStatus()},
onFloorStep:(step)=>{const next=view.floorIndex+step;if(next<0||next>=view.floors.length){setHint(step>0?"There is no floor above this one":"There is no floor below this one");return}switchFloor(next,true)},
onFail:(message)=>{view.walkNote=message;view.dim="model";view.mode="cursor";fit();syncChrome()}})
return view.walk.ready
}
function setDim(dim){
if(view.status!=="ready")return
view.walkNote=""
if(dim==="walk"){
if(!ensureWalk()){view.walkNote="The 3D walk needs WebGL, which this system does not offer. The Model view is shown instead.";dim="model"}
}
const before=view.dim
view.dim=dim
view.drag=null
view.preview=null
if(dim==="walk"){view.placing=null;syncChrome();if(!view.walk.start()){view.walkNote="The 3D walk could not start. The Model view is shown instead.";view.dim="model";fit();syncChrome()}else view.walk.focus();return}
if(view.walk){view.walk.stop()}
view.you=null
if(before!==dim||!view.camera)fit()
syncChrome()
paint()
}
function switchFloor(index,keepWalk){
if(index===view.floorIndex||!view.floors[index])return
view.floorIndex=index
view.selected=new Set()
view.card=null
view.items=[]
view.thumbAsked=new Set()
shapeReset()
loadFloor(!keepWalk)
}
function shapeOn(){return view.tool==="outline"&&editable()&&view.mode==="cursor"&&view.dim==="plan"}
function shapeScene(){
if(!shapeOn())return null
if(view.shape)return {drawing:true,points:view.shape.points,cursor:view.shape.cursor}
return {drawing:false,points:view.shapeDraft||core.floorOutline(floor()),active:view.shapeActive}
}
function shapeFloor(){return view.shapeDraft&&shapeOn()?Object.assign({},floor(),{outline:core.outlineData(view.shapeDraft)}):floor()}
function shapeReset(){view.shape=null;view.shapeDraft=null;view.shapeActive=-1}
function startShape(){if(view.dim!=="plan")setDim("plan");if(view.mode!=="cursor")setMode("cursor");setTool("outline");setHint(shapeHint());try{dom.svg.focus()}catch(_){}}
function shapeHint(){
if(view.shape&&view.shape.points.length)return view.shape.points.length<3?"Click the next corner. Shift keeps 0, 45 and 90 degree lines, Backspace removes the last corner, Esc cancels.":"Click the first corner, press Enter or double click to close the shape. Backspace removes the last corner, Esc cancels."
return "Drag a corner to move it, click a dot on an edge to add a corner, double click a corner to remove it. Click on empty space to draw a new shape corner by corner."
}
function shapePoint(point,event,from){
let at=core.clampToFloor(snapPoint(point,event),floor())
if(event&&event.shiftKey&&from)at=core.clampToFloor(core.constrainAngle(from,at),floor())
return {x:core.round2(at.x),y:core.round2(at.y)}
}
function shapeSave(points){
const current=floor(),problem=core.outlineProblem(points,current)
if(problem){toast(problem,"error");paint();return Promise.resolve(false)}
const before=current.outline
current.outline=core.outlineData(points)
view.saving++
paint()
return call("floor_save",{uid:current.uid,outline:current.outline}).then((result)=>{
view.saving--
if(result&&result.floor&&Array.isArray(result.floor.outline))current.outline=result.floor.outline
syncChrome()
paint()
if(view.walk&&view.dim==="walk")view.walk.rebuild()
return true
}).catch((error)=>{
view.saving--
current.outline=before
toast(core.errorText(error,"The floor shape could not be saved"),"error")
syncChrome()
paint()
return false
})
}
function shapeClose(){
if(!view.shape)return
const points=view.shape.points,problem=core.outlineProblem(points,floor())
if(problem){setHint(problem);return}
shapeReset()
shapeSave(points).then((ok)=>{if(ok)setHint("Floor shape saved. "+shapeHint())})
}
function shapeClear(){
const current=floor()
if(!current)return
shapeReset()
call("floor_save",{uid:current.uid,outline:[]}).then(()=>{current.outline=[];syncChrome();paint();if(view.walk&&view.dim==="walk")view.walk.rebuild();toast("The floor is a rectangle again")}).catch((error)=>toast(core.errorText(error,"The floor shape could not be reset"),"error"))
}
function shapeRemove(index){
const points=core.floorOutline(floor())
if(points.length<=3){setHint("A floor shape needs at least 3 corners.");return}
view.shapeActive=-1
shapeSave(core.outlineRemove(points,index))
}
function shapeDown(event,spot,point,capture){
const vertex=event.target.getAttribute?event.target.getAttribute("data-outline-vertex"):null,edge=event.target.getAttribute?event.target.getAttribute("data-outline-edge"):null
if(!view.shape&&vertex!==null){
view.shapeActive=Number(vertex)
view.drag={type:"shape",index:Number(vertex),points:core.floorOutline(floor()),x:spot.x,y:spot.y,moved:0}
capture()
paint()
return
}
if(!view.shape&&edge!==null){
const points=core.floorOutline(floor()),index=Number(edge),here=points[index],next=points[(index+1)%points.length]
if(points.length>=core.OUTLINE_MAX){setHint("A floor shape holds at most "+core.OUTLINE_MAX+" corners.");return}
const grown=core.outlineInsert(points,index,{x:(here.x+next.x)/2,y:(here.y+next.y)/2})
view.shapeActive=index+1
view.shapeDraft=grown
view.drag={type:"shape",index:index+1,points:grown,x:spot.x,y:spot.y,moved:0,added:true}
capture()
paint()
return
}
const shape=view.shape||{points:[],cursor:null}
const last=shape.points[shape.points.length-1]||null
const at=shapePoint(point,event,last)
if(shape.points.length>=3){
const first=core.viewProject(view.camera,shape.points[0].x,shape.points[0].y,0)
if(Math.hypot(first.x-spot.x,first.y-spot.y)<=12){view.shape=shape;shapeClose();return}
}
if(!shape.points.length&&!core.inFloorShape(point,{width_m:floor().width_m,depth_m:floor().depth_m},0.5))return
if(last&&last.x===at.x&&last.y===at.y)return
if(shape.points.length>=core.OUTLINE_MAX){setHint("A floor shape holds at most "+core.OUTLINE_MAX+" corners.");return}
shape.points=shape.points.concat([at])
shape.cursor=at
view.shape=shape
setHint(shapeHint())
paint()
}
function flipDoor(itemUid,what){
const item=itemByUid(itemUid)
if(!item||item.kind!=="door"||!editable())return
const next=core.clone(item)
next.data=Object.assign({},core.itemData(item))
if(what==="side"||what==="hinge")next.data.swing=core.doorSwingFlip(item,view.items,what)
else if(core.DOOR_SWINGS.indexOf(what)>=0)next.data.swing=what
else delete next.data.swing
commit(view.items,view.items.map((entry)=>entry.uid===next.uid?next:entry))
setHint(next.data.swing?core.DOOR_SWING_LABELS[next.data.swing]:"The door opens the default way again")
}
function stagePoint(event){const box=dom.svg.getBoundingClientRect();return {x:event.clientX-box.left,y:event.clientY-box.top}}
function floorPoint(event){const spot=stagePoint(event);return core.viewUnproject(view.camera,spot.x,spot.y)}
function snapPoint(point,event,skip){
if(!view.snap||(event&&event.altKey))return {x:core.round2(point.x),y:core.round2(point.y)}
const ends=core.wallEnds(skip?view.items.filter((item)=>!skip.has(item.uid)):view.items)
return core.snapPoint(point,{grid:GRID,ends,tolerance:Math.max(0.2,10/view.camera.scale)})
}
function inFloor(point){return core.inFloorShape(point,floor(),0.01)}
function keepInside(items,before){
const current=floor()
const outside=items.some((item)=>{const bounds=core.itemBounds(item);return bounds.x1<-0.001||bounds.y1<-0.001||bounds.x2>current.width_m+0.001||bounds.y2>current.depth_m+0.001})
return outside?before:items
}
function onPointerDown(event){
if(view.status!=="ready"||!view.camera)return
closeMenu()
dom.svg.focus()
const spot=stagePoint(event),point=floorPoint(event)
const target=event.target.closest?event.target.closest("[data-uid]"):null
const handle=event.target.getAttribute?event.target.getAttribute("data-handle"):null
const itemUid=target?target.getAttribute("data-uid"):""
const capture=()=>{try{dom.svg.setPointerCapture(event.pointerId)}catch(_){}}
if(event.button===1||event.button===2){event.preventDefault();view.drag={type:"pan",x:spot.x,y:spot.y,moved:0};capture();return}
if(event.button!==0)return
const draws=editable()&&view.mode==="cursor"
if(draws&&view.placing){if(inFloor(point))place(view.placing,point,event.shiftKey);else setHint("Place it inside the floor.");return}
if(draws&&view.tool==="outline"){if(view.dim==="plan")shapeDown(event,spot,point,capture);return}
if(!draws||view.tool==="select"){
if(draws&&handle&&view.selected.size===1){view.drag={type:"handle",handle,uid:Array.from(view.selected)[0],before:view.items,moved:0};capture();return}
if(itemUid){
if(event.shiftKey&&draws){if(view.selected.has(itemUid))view.selected.delete(itemUid);else view.selected.add(itemUid);paint();syncStatus();return}
if(!view.selected.has(itemUid))view.selected=new Set([itemUid])
view.drag=draws?{type:"move",uid:itemUid,start:point,before:view.items,x:spot.x,y:spot.y,moved:0}:{type:view.dim==="model"?"orbit":"pan",uid:itemUid,x:spot.x,y:spot.y,moved:0}
capture()
paint()
return
}
if(view.dim==="model"&&!(draws&&event.shiftKey)){view.drag={type:"orbit",x:spot.x,y:spot.y,moved:0};capture();return}
if(!draws){view.drag={type:"pan",x:spot.x,y:spot.y,moved:0};capture();return}
view.drag={type:"marquee",x:spot.x,y:spot.y,moved:0}
capture()
return
}
if(view.tool==="label"){if(inFloor(point)){const at=snapPoint(point,event);addItem(newItem("label",{x:at.x,y:at.y},{name:"Label"}),"edit")}return}
if(view.tool==="room"||view.tool==="zone"){view.drag={type:"box",kind:view.tool,start:core.clampToFloor(snapPoint(point,event),floor()),moved:0};capture();return}
if(view.tool==="door"||view.tool==="window"){
const wall=core.nearestWall(view.items,point,Math.max(0.6,14/view.camera.scale))
if(wall){view.drag={type:"opening",kind:view.tool,wall,start:{x:wall.x,y:wall.y},end:{x:wall.x,y:wall.y},moved:0};capture();return}
setHint("Click on a wall or on the edge of a room to place a "+view.tool+".")
return
}
view.drag={type:"line",kind:view.tool,start:core.clampToFloor(snapPoint(point,event),floor()),moved:0}
capture()
}
function onPointerMove(event){
if(view.status!=="ready"||!view.camera)return
const spot=stagePoint(event),point=floorPoint(event)
view.pointer=point
const drag=view.drag
if(!drag){
const target=event.target.closest?event.target.closest("[data-uid]"):null,hovered=target?target.getAttribute("data-uid"):""
if(view.placing){const at=snapPoint(point,event);view.preview={shape:"point",x:at.x,y:at.y,label:view.placing.label};paint();return}
if(view.shape&&shapeOn()){view.shape.cursor=shapePoint(point,event,view.shape.points[view.shape.points.length-1]||null);paint();return}
if(hovered!==view.hover){view.hover=hovered;paint()}
else syncStatus()
return
}
const deltaX=spot.x-drag.x,deltaY=spot.y-drag.y
if(drag.x!==undefined&&drag.type!=="move"&&drag.type!=="marquee"){drag.moved+=Math.abs(deltaX)+Math.abs(deltaY);drag.x=spot.x;drag.y=spot.y}
if(drag.type==="pan"){view.camera=Object.assign({},view.camera,{offsetX:view.camera.offsetX+deltaX,offsetY:view.camera.offsetY+deltaY});view.userMoved=true;paint();return}
if(drag.type==="orbit"){view.camera=core.viewOrbit(view.camera,deltaX*0.008,deltaY*0.006);view.userMoved=true;paint();return}
if(drag.type==="shape"){
if(drag.moved<4&&!drag.added)return
const at=shapePoint(point,event,drag.points[(drag.index+drag.points.length-1)%drag.points.length])
view.shapeDraft=core.outlineMove(drag.points,drag.index,at)
setHint("Corner at "+at.x.toFixed(2)+", "+at.y.toFixed(2)+" m")
paint()
return
}
if(drag.type==="marquee"){drag.moved=Math.abs(deltaX)+Math.abs(deltaY);view.preview={shape:"marquee",x1:drag.x,y1:drag.y,x2:spot.x,y2:spot.y};paint();return}
if(drag.type==="move"){
drag.moved=Math.max(drag.moved,Math.abs(deltaX)+Math.abs(deltaY))
if(drag.moved<4)return
const anchor=drag.before.find((item)=>item.uid===drag.uid)
const wanted=snapPoint({x:anchor.x+point.x-drag.start.x,y:anchor.y+point.y-drag.start.y},event,view.selected)
const moveX=wanted.x-anchor.x,moveY=wanted.y-anchor.y
view.items=keepInside(drag.before.map((item)=>view.selected.has(item.uid)?core.moveItem(item,moveX,moveY):item),view.items)
setHint("Moved "+moveX.toFixed(2)+" m, "+moveY.toFixed(2)+" m")
paint()
return
}
if(drag.type==="handle"){
drag.moved=1
const item=drag.before.find((entry)=>entry.uid===drag.uid)
if(!item)return
let next=core.clone(item)
if(drag.handle==="rotate"){next.rotation=core.rotationTo(item,point,event.shiftKey?1:item.kind==="camera"?5:15);setHint("Turned to "+next.rotation+" degrees")}
else if(drag.handle==="start"||drag.handle==="end"){
const fixed=drag.handle==="start"?{x:item.u,y:item.v}:{x:item.x,y:item.y}
let at=core.clampToFloor(snapPoint(point,event,new Set([item.uid])),floor())
if(event.shiftKey)at=core.constrainAxis(fixed,at)
if(drag.handle==="start"){next.x=at.x;next.y=at.y}else{next.u=at.x;next.v=at.y}
setHint(core.lengthText(core.segmentLength(next)))
}else{next=core.resizeBox(item,drag.handle,core.clampToFloor(snapPoint(point,event,new Set([item.uid])),floor()),0.2);setHint(next.w+" x "+next.h+" m")}
view.items=keepInside(drag.before.map((entry)=>entry.uid===next.uid?next:entry),view.items)
paint()
return
}
if(drag.type==="box"){
const end=core.clampToFloor(snapPoint(point,event),floor()),box=core.rectFromDrag(drag.start,end,0)
drag.box=box
view.preview={shape:"box",kind:drag.kind,x:box.x,y:box.y,w:box.w,h:box.h,label:box.w.toFixed(1)+" x "+box.h.toFixed(1)+" m"}
paint()
return
}
if(drag.type==="line"){
let end=core.clampToFloor(snapPoint(point,event),floor())
if(event.shiftKey)end=core.constrainAxis(drag.start,end)
drag.end=end
view.preview={shape:"line",kind:drag.kind,x:drag.start.x,y:drag.start.y,u:end.x,v:end.y,label:core.lengthText(Math.hypot(end.x-drag.start.x,end.y-drag.start.y))}
paint()
return
}
if(drag.type==="opening"){
drag.end=core.projectOnWall(drag.wall.segment,point)
view.preview={shape:"line",kind:drag.kind,x:drag.start.x,y:drag.start.y,u:drag.end.x,v:drag.end.y,label:core.lengthText(Math.hypot(drag.end.x-drag.start.x,drag.end.y-drag.start.y))}
paint()
}
}
function onPointerUp(event){
const drag=view.drag
view.drag=null
view.preview=null
if(!drag){return}
try{dom.svg.releasePointerCapture(event.pointerId)}catch(_){}
if(drag.type==="pan"||drag.type==="orbit"){if(drag.moved<5&&drag.uid)openCard(drag.uid);else if(drag.moved<5&&event.button===0&&view.selected.size){view.selected=new Set();paint();syncStatus()}return}
if(drag.type==="shape"){
const draft=view.shapeDraft
view.shapeDraft=null
if(!draft||(drag.moved<4&&!drag.added)){paint();return}
shapeSave(draft).then(()=>setHint(defaultHint()))
return
}
if(drag.type==="marquee"){
if(drag.moved<5){view.selected=new Set();if(view.card){view.card=null;view.tab="objects";renderDock()}paint();syncStatus();return}
const spot=stagePoint(event)
view.selected=new Set(core.boxSelect(view.items,core.viewUnproject(view.camera,drag.x,drag.y),core.viewUnproject(view.camera,spot.x,spot.y)))
paint()
syncStatus()
return
}
if(drag.type==="move"){
if(drag.moved<4){openCard(drag.uid);return}
const after=view.items
view.items=drag.before
commit(drag.before,after)
setHint(defaultHint())
return
}
if(drag.type==="handle"){const after=view.items;view.items=drag.before;commit(drag.before,after).then(()=>{if(view.card)loadCard(view.card.uid)});setHint(defaultHint());return}
if(drag.type==="box"){
const box=drag.box
if(!box||box.w<0.5||box.h<0.5){paint();setHint("Drag a larger area, at least 0.5 m each way.");return}
const count=view.items.filter((item)=>item.kind===drag.kind).length+1
const made=newItem(drag.kind,box,drag.kind==="zone"?{type:"restricted",name:"Zone "+count}:{name:"Room "+count})
const walls=drag.kind==="room"&&!event.shiftKey?core.roomWalls(made,view.items):[]
if(view.items.length+walls.length+1>core.LIMITS.items){toast("This floor already holds "+core.LIMITS.items+" items","error");paint();return}
view.selected=new Set([made.uid])
commit(view.items,view.items.concat([made],walls)).then((ok)=>{if(ok)openCard(made.uid,true)})
return
}
if(drag.type==="line"){
if(!drag.end||Math.hypot(drag.end.x-drag.start.x,drag.end.y-drag.start.y)<0.2){paint();return}
addItem(newItem(drag.kind,{x:drag.start.x,y:drag.start.y,u:drag.end.x,v:drag.end.y}),false)
return
}
if(drag.type==="opening"){
const length=Math.hypot(drag.end.x-drag.start.x,drag.end.y-drag.start.y)
const found=view.kinds.find((entry)=>entry.kind===drag.kind)
const geometry=length<0.3?core.openingAt(drag.wall,found&&found.w?found.w:drag.kind==="door"?0.9:1.2):{x:drag.start.x,y:drag.start.y,u:drag.end.x,v:drag.end.y}
addItem(newItem(drag.kind,geometry),false)
}
}
function place(tile,point,keep){
const item=core.paletteDrop(tile,point,floor(),{snap:view.snap,grid:GRID})
if(tile.recordData)Object.assign(item.data,core.clone(tile.recordData))
if(!keep){view.placing=null;view.preview=null}
addItem(item,keep?false:"edit")
syncChrome()
}
function onWheel(event){
if(view.status!=="ready"||!view.camera||view.dim==="walk")return
event.preventDefault()
const spot=stagePoint(event)
view.camera=core.viewZoom(view.camera,event.deltaY<0?1.12:1/1.12,spot.x,spot.y)
view.userMoved=true
paint()
}
function zoomBy(factor){const size=stageSize();view.camera=core.viewZoom(view.camera,factor,size.width/2,size.height/2);view.userMoved=true;paint()}
function orbitBy(amount){view.camera=core.viewOrbit(view.camera,amount,0);view.userMoved=true;paint()}
function panLoop(){
view.panFrame=0
if(!view.panKeys.size||view.destroyed||view.dim==="walk")return
let moveX=0,moveY=0
view.panKeys.forEach((code)=>{const step=PAN_KEYS[code];if(step){moveX+=step[0];moveY+=step[1]}})
if(view.panKeys.has("KeyQ"))view.camera=core.viewOrbit(view.camera,-0.03,0)
if(view.panKeys.has("KeyE"))view.camera=core.viewOrbit(view.camera,0.03,0)
view.camera=Object.assign({},view.camera,{offsetX:view.camera.offsetX+moveX*9,offsetY:view.camera.offsetY+moveY*9})
view.userMoved=true
paint()
view.panFrame=requestAnimationFrame(panLoop)
}
function nudge(deltaX,deltaY){
if(!view.selected.size||!editable())return
const after=keepInside(view.items.map((item)=>view.selected.has(item.uid)?core.moveItem(item,deltaX,deltaY):item),view.items)
commit(view.items,after)
}
function copySelection(){view.clipboard=view.items.filter((item)=>view.selected.has(item.uid)).map(core.clone);if(view.clipboard.length)setHint(view.clipboard.length+" copied. Ctrl+V pastes.")}
function paste(){
if(!view.clipboard.length||!editable())return
if(view.items.length+view.clipboard.length>core.LIMITS.items){toast("This floor would hold more than "+core.LIMITS.items+" items","error");return}
const copies=core.pasteItems(view.clipboard,GRID)
const after=keepInside(view.items.concat(copies),null)
if(!after){toast("The copy would land outside the floor","error");return}
view.selected=new Set(copies.map((item)=>item.uid))
view.clipboard=copies.map(core.clone)
commit(view.items,after)
}
function cycle(step){
const order=core.sortForPaint(view.items)
if(!order.length)return
const current=order.findIndex((item)=>view.selected.has(item.uid))
const next=order[(current+step+order.length)%order.length]
view.selected=new Set([next.uid])
paint()
setHint(core.itemTitle(next,spec(next))+". Enter opens the card.")
}
function onKeyDown(event){
if(view.status!=="ready"||view.dim==="walk")return
const key=event.key,command=event.ctrlKey||event.metaKey
if(command){
const letter=key.toLowerCase()
if(letter==="z"){event.preventDefault();event.stopPropagation();if(event.shiftKey)redo();else undo();return}
if(letter==="y"){event.preventDefault();event.stopPropagation();redo();return}
if(letter==="c"){event.preventDefault();copySelection();return}
if(letter==="v"){event.preventDefault();paste();return}
if(letter==="d"){event.preventDefault();copySelection();paste();return}
if(letter==="a"){event.preventDefault();view.selected=new Set(view.items.map((item)=>item.uid));paint();syncStatus();return}
return
}
if(event.altKey)return
if(view.tool==="outline"&&shapeOn()){
if(key==="Escape"&&(view.shape||view.shapeDraft)){event.preventDefault();view.drag=null;shapeReset();setHint(shapeHint());paint();return}
if(key==="Enter"){event.preventDefault();if(view.shape&&view.shape.points.length>=3)shapeClose();return}
if(key==="Backspace"||key==="Delete"){
event.preventDefault()
if(view.shape){view.shape.points=view.shape.points.slice(0,-1);if(!view.shape.points.length)view.shape=null;setHint(shapeHint());paint()}
else if(view.shapeActive>=0)shapeRemove(view.shapeActive)
return
}
}
if(key==="Escape"){
if(view.drag||view.placing||view.preview){if(view.drag&&view.drag.before)view.items=view.drag.before;view.drag=null;view.placing=null;view.preview=null;syncChrome();paint();event.preventDefault();return}
if(view.tool!=="select"){setTool("select");event.preventDefault();return}
if(view.mode==="control"){setMode("cursor");event.preventDefault();return}
if(view.selected.size){view.selected=new Set();paint();syncStatus();event.preventDefault()}
return
}
if(key==="0"){event.preventDefault();fit();return}
if(key==="+"||key==="="){event.preventDefault();zoomBy(1.2);return}
if(key==="-"){event.preventDefault();zoomBy(1/1.2);return}
if(key==="]"||key==="["){event.preventDefault();cycle(key==="]"?1:-1);return}
if(key==="Enter"&&view.selected.size===1){event.preventDefault();openCard(Array.from(view.selected)[0]);return}
if(view.mode==="control"){
if(PAN_KEYS[event.code]||event.code==="KeyQ"||event.code==="KeyE"){event.preventDefault();if(event.code==="KeyQ"||event.code==="KeyE"){if(view.dim!=="model")return}view.panKeys.add(event.code);if(!view.panFrame)view.panFrame=requestAnimationFrame(panLoop)}
return
}
if(view.dim==="model"&&(event.code==="KeyQ"||event.code==="KeyE")){event.preventDefault();orbitBy(event.code==="KeyQ"?-0.12:0.12);return}
if((key==="Delete"||key==="Backspace")&&view.selected.size){event.preventDefault();removeItems(Array.from(view.selected));return}
if(key.indexOf("Arrow")===0){
event.preventDefault()
const step=event.shiftKey?0.1:GRID
nudge(key==="ArrowLeft"?-step:key==="ArrowRight"?step:0,key==="ArrowUp"?-step:key==="ArrowDown"?step:0)
return
}
if(!editable())return
const letter=key.toUpperCase()
if(letter==="S"){event.preventDefault();view.snap=!view.snap;syncChrome();return}
if(letter==="F"&&view.selected.size===1&&(itemByUid(Array.from(view.selected)[0])||{}).kind==="door"){event.preventDefault();flipDoor(Array.from(view.selected)[0],event.shiftKey?"hinge":"side");return}
const tool=TOOLS.find((entry)=>entry[3]===letter)
if(tool){event.preventDefault();setTool(tool[0])}
}
function onKeyUp(event){view.panKeys.delete(event.code)}
function tileFrom(node){if(node.dataset.record)return core.dataDrop(dataRecordOf(node.dataset.record),view.kinds);return view.kinds.find((entry)=>entry.kind===node.dataset.kind&&entry.type===node.dataset.type)||null}
function onDragStart(event){
const node=event.target.closest?event.target.closest(".phm-tile"):null
if(!node||!editable())return
view.dragTile=tileFrom(node)
if(!view.dragTile){event.preventDefault();return}
if(event.dataTransfer){event.dataTransfer.effectAllowed="copy";event.dataTransfer.setData("text/plain","loya-physical:"+view.dragTile.kind+"/"+view.dragTile.type)}
}
function onDragOver(event){
if(!view.dragTile||view.dim==="walk"||view.status!=="ready")return
event.preventDefault()
if(event.dataTransfer)event.dataTransfer.dropEffect="copy"
const at=snapPoint(floorPoint(event),event)
view.preview={shape:"point",x:at.x,y:at.y,label:view.dragTile.label}
view.pointer=at
paint()
}
function onDrop(event){
const tile=view.dragTile
view.dragTile=null
view.preview=null
if(!tile||view.dim==="walk")return
event.preventDefault()
const point=floorPoint(event)
if(!inFloor(point)){paint();setHint("Drop the object inside the floor.");return}
if(view.mode!=="cursor")view.mode="cursor"
place(tile,point,false)
}
function openMenu(anchor,entries,label){
closeMenu()
dom.menu.textContent=""
dom.menu.setAttribute("aria-label",label)
entries.forEach((entry)=>{
if(entry==="-"){dom.menu.appendChild(el("div","phm-menu-line","",{role:"separator"}));return}
const node=button("phm-menu-item"+(entry.on?" is-on":"")+(entry.danger?" is-danger":""),entry.label,entry.icon||"",{role:"menuitem",disabled:entry.disabled||false})
if(entry.note)node.appendChild(el("span","phm-menu-note",entry.note))
node.addEventListener("click",()=>{closeMenu();entry.run()})
dom.menu.appendChild(node)
})
const box=anchor.getBoundingClientRect(),frame=root.getBoundingClientRect()
dom.menu.classList.remove("is-hidden")
const width=dom.menu.offsetWidth
dom.menu.style.left=Math.max(8,Math.min(frame.width-width-8,box.left-frame.left+box.width-width))+"px"
dom.menu.style.top=(box.bottom-frame.top+6)+"px"
view.menuAnchor=anchor
anchor.setAttribute("aria-expanded","true")
const first=dom.menu.querySelector("button:not(:disabled)")
if(first)first.focus()
}
function closeMenu(){
if(dom.menu.classList.contains("is-hidden"))return
dom.menu.classList.add("is-hidden")
if(view.menuAnchor){view.menuAnchor.setAttribute("aria-expanded","false");view.menuAnchor=null}
}
function onMenuKey(event){
const items=Array.from(dom.menu.querySelectorAll("button:not(:disabled)")),position=items.indexOf(document.activeElement)
if(event.key==="Escape"){event.preventDefault();event.stopPropagation();const anchor=view.menuAnchor;closeMenu();if(anchor)anchor.focus();return}
if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();const next=items[(position+(event.key==="ArrowDown"?1:-1)+items.length)%items.length];if(next)next.focus()}
}
function mapsMenu(){
const entries=view.maps.map((map)=>({label:map.name,on:view.map&&map.uid===view.map.uid,note:(map.floors||0)+" floors, "+(map.items||0)+" items",icon:"phys-map",run:()=>{view.histories.clear();view.camera=null;loadMap(map.uid)}}))
if(!view.readOnly){entries.push("-");entries.push({label:"New map",icon:"phm-add",run:()=>newMap()})}
openMenu(dom.mapPick,entries,"Maps")
}
function projectMenu(){
const has=!!view.map,write=!view.readOnly
const entries=[]
if(write)entries.push({label:"New map",icon:"phm-add",run:()=>newMap()})
if(write&&has)entries.push({label:"Rename map",icon:"phm-edit",run:()=>renameMap()})
if(write&&has)entries.push({label:"Floor settings",icon:"phm-settings",disabled:!floor(),run:()=>floorDialog(floor())})
if(write&&has)entries.push({label:"Add a floor",icon:"phys-floors",run:()=>floorDialog(null)})
if(entries.length)entries.push("-")
entries.push({label:"Export HTML",icon:"phm-download",disabled:!has,note:"A viewer in one file",run:()=>exportDialog("html")})
entries.push({label:"Export PDF",icon:"phm-report",disabled:!has,note:"Floors and tables",run:()=>exportDialog("pdf")})
entries.push({label:"Export JSON",icon:"phm-file",disabled:!has,note:"Backup of the map",run:()=>exportDialog("json")})
if(write)entries.push({label:"Import JSON",icon:"phm-upload",run:()=>importJson()})
if(write){entries.push("-");if(view.demo.length)entries.push({label:"Remove demo",icon:"phm-trash",run:()=>demoRemove()});else entries.push({label:"Load demo map",icon:"phys-model",note:"Fictional office",run:()=>demoCreate()})}
if(write&&has){entries.push("-");entries.push({label:"Delete this map",icon:"phm-trash",danger:true,run:()=>deleteMap()})}
openMenu(dom.project,entries,"Project")
}
function dialog(options){
return new Promise((resolve)=>{
const before=document.activeElement
const overlay=el("div","phm-dialog")
const form=el("form","phm-dialog-box","",{role:"dialog","aria-modal":"true","aria-label":options.title,novalidate:true})
form.appendChild(el("h3","phm-dialog-title",options.title))
if(options.text)form.appendChild(el("p","phm-dialog-text",options.text))
const controls={}
options.fields.forEach((field,index)=>{
const id=uid+"Dialog"+index
if(field.type==="checkbox"){
const line=el("label","phm-check-row","",{for:id})
const box=el("input","phm-check","",{type:"checkbox",id})
box.checked=!!field.value
line.appendChild(box)
line.appendChild(el("span","",field.label))
form.appendChild(line)
if(field.hint)form.appendChild(el("p","phm-form-hint",field.hint))
controls[field.id]=box
return
}
const row=el("div","phm-form-row")
row.appendChild(el("label","phm-form-label",field.label,{for:id}))
const input=el("input","phm-input","",{id,type:field.type||"text",min:field.min,max:field.max,step:field.step,maxlength:field.maxlength,autocomplete:"off",spellcheck:"false"})
input.value=field.value===undefined?"":String(field.value)
row.appendChild(input)
if(field.hint)row.appendChild(el("span","phm-form-hint",field.hint))
form.appendChild(row)
controls[field.id]=input
})
const error=el("p","phm-dialog-error","",{role:"alert"})
form.appendChild(error)
const actions=el("div","phm-dialog-actions")
const cancel=button("phm-button",options.cancelLabel||"Cancel","")
const ok=button("phm-button is-primary"+(options.danger?" is-danger":""),options.okLabel||"Save","",{type:"submit"})
;(options.extra||[]).forEach((extra)=>{const node=button("phm-button"+(extra.danger?" is-danger":""),extra.label,"");node.addEventListener("click",()=>close({extra:extra.id}));actions.appendChild(node)})
actions.appendChild(el("span","phm-spacer"))
actions.appendChild(cancel)
actions.appendChild(ok)
form.appendChild(actions)
overlay.appendChild(form)
root.appendChild(overlay)
function close(result){overlay.remove();try{if(before&&document.contains(before))before.focus()}catch(_){}resolve(result)}
cancel.addEventListener("click",()=>close(null))
overlay.addEventListener("pointerdown",(event)=>{if(event.target===overlay)close(null)})
form.addEventListener("keydown",(event)=>{
event.stopPropagation()
if(event.key==="Escape"){event.preventDefault();close(null);return}
if(event.key!=="Tab")return
const focusable=Array.from(form.querySelectorAll("input,button")).filter((node)=>!node.disabled)
const first=focusable[0],last=focusable[focusable.length-1]
if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
})
form.addEventListener("submit",(event)=>{
event.preventDefault()
const values={}
Object.keys(controls).forEach((key)=>{values[key]=controls[key].type==="checkbox"?controls[key].checked:controls[key].value.trim()})
const problem=typeof options.check==="function"?options.check(values):""
if(problem){error.textContent=problem;return}
close(values)
})
const first=form.querySelector("input")||ok
setTimeout(()=>{try{first.focus();if(first.select&&first.type!=="checkbox")first.select()}catch(_){}},0)
})
}
function floorFields(source){
const base=core.floorClean(source||{},view.floors.length)
return [{id:"name",label:"Floor name",value:source?source.name:"Floor "+(view.floors.length+1),maxlength:60},{id:"width_m",label:"Width in meters",type:"number",min:core.LIMITS.sizeMin,max:core.LIMITS.sizeMax,step:"0.5",value:base.width_m},{id:"depth_m",label:"Depth in meters",type:"number",min:core.LIMITS.sizeMin,max:core.LIMITS.sizeMax,step:"0.5",value:base.depth_m},{id:"height_m",label:"Ceiling height in meters",type:"number",min:core.LIMITS.heightMin,max:core.LIMITS.heightMax,step:"0.1",value:base.height_m}].concat(source?[]:[{id:"draw_shape",label:"Draw the floor shape myself",type:"checkbox",value:false,hint:"For floors that are not a rectangle. Width and depth set the drawing area, then you click the corners one by one."}])
}
function floorCheck(values){
if(!values.name)return "Give the floor a name."
const width=Number(values.width_m),depth=Number(values.depth_m),height=Number(values.height_m)
if(!(width>=core.LIMITS.sizeMin&&width<=core.LIMITS.sizeMax&&depth>=core.LIMITS.sizeMin&&depth<=core.LIMITS.sizeMax))return "Width and depth must be between "+core.LIMITS.sizeMin+" and "+core.LIMITS.sizeMax+" meters."
if(!(height>=core.LIMITS.heightMin&&height<=core.LIMITS.heightMax))return "The ceiling height must be between "+core.LIMITS.heightMin+" and "+core.LIMITS.heightMax+" meters."
return ""
}
function newMap(){
dialog({title:"New map",text:"A map holds the floors of one site.",okLabel:"Create",fields:[{id:"map",label:"Map name",value:context&&context.target_name?context.target_name+" site":"New site",maxlength:120}].concat(floorFields(null).map((field)=>field.id==="name"?Object.assign({},field,{label:"First floor name",value:"Ground floor"}):field)),check:(values)=>!values.map?"Give the map a name.":floorCheck(values)}).then((values)=>{
if(!values)return
const payload={name:values.map,floor:{name:values.name,width_m:Number(values.width_m),depth_m:Number(values.depth_m),height_m:Number(values.height_m)}}
if(scope.target_id)payload.target_id=scope.target_id
call("map_save",payload).then((result)=>{view.histories.clear();view.camera=null;hideState();return load(result&&result.map?result.map.uid:"")}).then(()=>refreshCounts()).catch((error)=>toast(core.errorText(error,"The map could not be created"),"error"))
})
}
function renameMap(){
dialog({title:"Rename map",fields:[{id:"name",label:"Map name",value:view.map.name,maxlength:120}],check:(values)=>values.name?"":"Give the map a name."}).then((values)=>{
if(!values)return
call("map_save",{uid:view.map.uid,name:values.name}).then(()=>load(view.map.uid)).catch((error)=>toast(core.errorText(error,"The map could not be renamed"),"error"))
})
}
function deleteMap(){
const ask=typeof appConfirm==="function"?appConfirm('Delete the map "'+view.map.name+'" with all its floors and items?',{okLabel:"Delete",danger:true}):Promise.resolve(true)
ask.then((yes)=>{
if(!yes)return
call("map_delete",{uid:view.map.uid}).then(()=>{remembered.delete(scopeKey);view.map=null;view.histories.clear();view.camera=null;toast("Map deleted");return load()}).then(()=>refreshCounts()).catch((error)=>toast(core.errorText(error,"The map could not be deleted"),"error"))
})
}
function floorDialog(existing){
const extra=existing?[{id:"delete",label:"Delete floor",danger:true}]:[]
if(existing&&view.floorIndex<view.floors.length-1)extra.push({id:"up",label:"Move up"})
if(existing&&view.floorIndex>0)extra.push({id:"down",label:"Move down"})
if(existing)extra.push({id:existing.background?"clear":"trace",label:existing.background?"Remove plan image":"Trace a plan image"})
if(existing)extra.push({id:"shape",label:core.floorHasOutline(existing)?"Edit floor shape":"Draw floor shape"})
if(existing&&core.floorHasOutline(existing))extra.push({id:"rectangle",label:"Back to a rectangle"})
dialog({title:existing?"Floor settings":"Add a floor",okLabel:existing?"Save":"Add",fields:floorFields(existing),check:floorCheck,extra}).then((values)=>{
if(!values)return
if(values.extra==="delete"){deleteFloor(existing);return}
if(values.extra==="up"||values.extra==="down"){moveFloor(values.extra==="up"?1:-1);return}
if(values.extra==="trace"){traceImage(existing);return}
if(values.extra==="shape"){startShape();return}
if(values.extra==="rectangle"){shapeClear();return}
if(values.extra==="clear"){call("floor_background",{floor_uid:existing.uid,clear:true}).then(()=>loadMap(view.map.uid,existing.uid)).catch((error)=>toast(core.errorText(error,"The plan image could not be removed"),"error"));return}
const payload={map_uid:view.map.uid,name:values.name,width_m:Number(values.width_m),depth_m:Number(values.depth_m),height_m:Number(values.height_m)}
if(existing)payload.uid=existing.uid
call("floor_save",payload).then((result)=>{view.camera=null;hideState();return loadMap(view.map.uid,result&&result.floor?result.floor.uid:existing&&existing.uid)}).then(()=>{if(!existing&&values.draw_shape)startShape()}).catch((error)=>toast(core.errorText(error,"The floor could not be saved"),"error"))
})
}
function deleteFloor(existing){
const ask=typeof appConfirm==="function"?appConfirm('Delete the floor "'+existing.name+'" and everything on it?',{okLabel:"Delete",danger:true}):Promise.resolve(true)
ask.then((yes)=>{if(yes)call("floor_delete",{uid:existing.uid}).then(()=>{view.histories.delete(existing.uid);view.floorIndex=Math.max(0,view.floorIndex-1);view.camera=null;return loadMap(view.map.uid)}).catch((error)=>toast(core.errorText(error,"The floor could not be deleted"),"error"))})
}
function moveFloor(step){
const order=view.floors.map((entry)=>entry.uid),from=view.floorIndex,to=from+step
if(to<0||to>=order.length)return
const moved=order.splice(from,1)[0]
order.splice(to,0,moved)
call("floors_reorder",{map_uid:view.map.uid,order}).then(()=>loadMap(view.map.uid,moved)).catch((error)=>toast(core.errorText(error,"The floors could not be reordered"),"error"))
}
function traceImage(existing){
const input=el("input","phm-file","",{type:"file",accept:"image/png,image/jpeg,image/webp"})
input.addEventListener("change",()=>{
const file=input.files&&input.files[0]
if(!file)return
readBase64(file).then((encoded)=>bridgeCall("importExport.stage_upload",[file.name,encoded])).then((upload)=>call("floor_background",{floor_uid:existing.uid,staged_id:upload&&upload.path?upload.path:""})).then(()=>loadMap(view.map.uid,existing.uid)).catch((error)=>toast(core.errorText(error,"The plan image could not be stored"),"error"))
})
input.click()
}
function exportDialog(kind){
const names={html:"Export HTML",pdf:"Export PDF",json:"Export JSON"}
dialog({title:names[kind],text:kind==="json"?"A backup of this map. Tick both boxes for a full backup.":"Personal values are masked unless you choose otherwise.",okLabel:"Export",fields:[{id:"include_photos",type:"checkbox",label:"Include photos",value:false},{id:"unmask",type:"checkbox",label:"Show personal data unmasked",value:false,hint:"Names, emails, phones and photos of people. Photos of people need both boxes."}]}).then((values)=>{
if(!values)return
setHint("Exporting...")
call("export_"+kind,{map_uid:view.map.uid,include_photos:!!values.include_photos,unmask:!!values.unmask}).then((result)=>{
setHint(defaultHint())
if(!result||result.cancelled||result.ok===false)return
toast("Exported"+(result.path?" to "+result.path:"")+(result.masked?" (personal data masked)":""))
}).catch((error)=>{setHint(defaultHint());toast(core.errorText(error,"The export failed"),"error")})
})
}
function importJson(){
const payload={}
if(scope.target_id)payload.target_id=scope.target_id
call("import_json",payload).then((result)=>{
if(!result||result.cancelled||result.ok===false)return
toast("Map imported"+(result.dropped_refs?" ("+result.dropped_refs+" links to missing data were dropped)":""))
view.histories.clear()
view.camera=null
hideState()
return load(result.map&&result.map.uid?result.map.uid:"")
}).then(()=>refreshCounts()).catch((error)=>toast(core.errorText(error,"The import failed"),"error"))
}
function demoCreate(){
call("demo_create",scope.target_id?{target_id:scope.target_id}:{}).then((result)=>{
toast("Demo map loaded. Remove it from the Project menu when you are done.")
view.histories.clear()
view.camera=null
hideState()
return load(result&&result.map?result.map.uid:"")
}).then(()=>refreshCounts()).catch((error)=>toast(core.unavailable(error)?"The demo map is not available in this build":core.errorText(error,"The demo map could not be loaded"),"error"))
}
function demoRemove(){
call("demo_remove",{}).then(()=>{toast("Demo map removed");view.histories.clear();view.camera=null;view.map=null;remembered.delete(scopeKey);return load()}).then(()=>refreshCounts()).catch((error)=>toast(core.errorText(error,"The demo map could not be removed"),"error"))
}
function refreshCounts(){if(context&&typeof context.refreshCounts==="function")context.refreshCounts();if(context&&typeof context.refreshNav==="function")context.refreshNav()}
function wire(){
dom.mapPick.addEventListener("click",()=>{if(view.maps.length||!view.readOnly)mapsMenu()})
dom.project.addEventListener("click",()=>projectMenu())
dom.menu.addEventListener("keydown",onMenuKey)
dom.views.addEventListener("click",(event)=>{const node=event.target.closest("[data-dim]");if(node)setDim(node.dataset.dim)})
dom.views.addEventListener("keydown",(event)=>{
if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft")return
event.preventDefault()
const order=VIEWS.map((entry)=>entry[0]),next=order[(order.indexOf(view.dim)+(event.key==="ArrowRight"?1:-1)+order.length)%order.length]
setDim(next)
const node=dom.views.querySelector('[data-dim="'+view.dim+'"]')
if(node)node.focus()
})
dom.modes.addEventListener("click",(event)=>{const node=event.target.closest("[data-mode]");if(node&&view.status==="ready"){if(node.dataset.mode==="control"){view.tool="select";view.placing=null}setMode(node.dataset.mode)}})
dom.tools.addEventListener("click",(event)=>{
const node=event.target.closest("[data-tool]")
if(node){setTool(node.dataset.tool);dom.svg.focus();return}
if(event.target.closest(".phm-tool-snap")){view.snap=!view.snap;syncChrome()}
})
let towerDrag=null,towerMoved=false
dom.tower.addEventListener("pointerdown",(event)=>{towerMoved=false;towerDrag=dom.towerStack&&dom.towerStack.contains(event.target)&&event.pointerType!=="touch"?{y:event.clientY,top:dom.towerStack.scrollTop}:null})
dom.tower.addEventListener("pointermove",(event)=>{
if(!towerDrag||!dom.towerStack)return
const moved=event.clientY-towerDrag.y
if(!towerMoved&&Math.abs(moved)<5)return
towerMoved=true
dom.towerStack.classList.add("is-dragging")
dom.towerStack.scrollTop=towerDrag.top-moved
})
const towerEnd=()=>{towerDrag=null;if(dom.towerStack)dom.towerStack.classList.remove("is-dragging")}
dom.tower.addEventListener("pointerup",towerEnd)
dom.tower.addEventListener("pointerleave",towerEnd)
dom.tower.addEventListener("pointercancel",towerEnd)
dom.tower.addEventListener("click",(event)=>{
if(towerMoved){towerMoved=false;return}
const slab=event.target.closest("[data-floor]")
if(slab){switchFloor(Number(slab.dataset.floor),view.dim==="walk");return}
const action=event.target.closest("[data-floor-action]")
if(action)floorDialog(action.dataset.floorAction==="edit"?floor():null)
})
dom.undo.addEventListener("click",undo)
dom.redo.addEventListener("click",redo)
dom.dockToggle.addEventListener("click",()=>{const closed=root.classList.toggle("is-dock-closed");dom.dockToggle.setAttribute("aria-pressed",String(!closed));syncChrome();if(!view.userMoved)fit()})
dom.tabs.addEventListener("click",(event)=>{const node=event.target.closest("[data-tab]");if(node&&!node.disabled){view.tab=node.dataset.tab;renderDock()}})
dom.panel.addEventListener("click",(event)=>{
const tile=event.target.closest(".phm-tile")
if(tile&&editable()){
const found=tileFrom(tile)
if(!found)return
if(view.dim==="walk"&&view.walk){const you=view.walk.state;place(found,{x:you.position.x+Math.cos(you.yaw)*1.6,y:you.position.y+Math.sin(you.yaw)*1.6},false);return}
view.placing=view.placing&&view.placing.kind===found.kind&&view.placing.type===found.type&&(view.placing.recordRef||"")===(found.recordRef||"")?null:found
view.tool="select"
view.mode="cursor"
syncChrome()
return
}
const row=event.target.closest(".phm-list-row")
if(row)openCard(row.dataset.uid)
})
dom.panel.addEventListener("dragstart",onDragStart)
dom.panel.addEventListener("dragend",()=>{view.dragTile=null;if(view.preview&&view.preview.shape==="point"&&!view.placing){view.preview=null;paint()}})
dom.stage.addEventListener("dragover",onDragOver)
dom.stage.addEventListener("drop",onDrop)
dom.svg.addEventListener("pointerdown",onPointerDown)
dom.svg.addEventListener("pointermove",onPointerMove)
dom.svg.addEventListener("pointerup",onPointerUp)
dom.svg.addEventListener("pointercancel",onPointerUp)
dom.svg.addEventListener("pointerleave",()=>{if(!view.drag&&view.hover){view.hover="";paint()}})
dom.svg.addEventListener("dblclick",(event)=>{
if(view.tool==="outline"&&shapeOn()){
const vertex=event.target.getAttribute?event.target.getAttribute("data-outline-vertex"):null
if(view.shape){if(view.shape.points.length>=3)shapeClose()}
else if(vertex!==null)shapeRemove(Number(vertex))
return
}
const target=event.target.closest("[data-uid]")
if(target&&editable())openCard(target.getAttribute("data-uid"),true)
})
dom.svg.addEventListener("contextmenu",(event)=>event.preventDefault())
dom.svg.addEventListener("wheel",onWheel,{passive:false})
dom.svg.addEventListener("keydown",onKeyDown)
dom.svg.addEventListener("keyup",onKeyUp)
dom.svg.addEventListener("blur",()=>view.panKeys.clear())
dom.zoomIn.addEventListener("click",()=>zoomBy(1.25))
dom.zoomOut.addEventListener("click",()=>zoomBy(1/1.25))
dom.fit.addEventListener("click",fit)
dom.turnLeft.addEventListener("click",()=>orbitBy(-0.2))
dom.turnRight.addEventListener("click",()=>orbitBy(0.2))
root.addEventListener("pointerdown",(event)=>{if(!dom.menu.contains(event.target)&&event.target!==view.menuAnchor&&!(view.menuAnchor&&view.menuAnchor.contains(event.target)))closeMenu()})
}
build()
wire()
let resizeWatcher=null
if(typeof ResizeObserver!=="undefined"){
let lastWidth=0,lastHeight=0
resizeWatcher=new ResizeObserver(()=>{
const size=stageSize()
if(Math.abs(size.width-lastWidth)<2&&Math.abs(size.height-lastHeight)<2)return
lastWidth=size.width
lastHeight=size.height
if(view.status==="ready"&&view.dim!=="walk"){if(!view.userMoved)fit();else paint()}
})
resizeWatcher.observe(dom.stage)
}
let themeWatcher=null
if(typeof MutationObserver!=="undefined"){
themeWatcher=new MutationObserver(()=>{if(view.walk&&view.dim==="walk")view.walk.rebuild()})
themeWatcher.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme","data-style","style"]})
}
syncChrome()
load()
return {view,reload:()=>load(),setDim,setMode,openCard,
destroy(){
view.destroyed=true
if(view.frame)cancelAnimationFrame(view.frame)
if(view.panFrame)cancelAnimationFrame(view.panFrame)
clearTimeout(dockTimer)
if(resizeWatcher)resizeWatcher.disconnect()
if(themeWatcher)themeWatcher.disconnect()
if(view.walk)view.walk.destroy()
host.classList.remove("phm-host")
host.textContent=""
}}
}
function mount(host,context){
if(!host||typeof PhysicalCore==="undefined"||typeof PhysicalPlan==="undefined")return ()=>{}
const instance=createView(host,context||{})
views.add(instance)
return ()=>{views.delete(instance);instance.destroy()}
}
function refresh(){views.forEach((instance)=>instance.reload())}
function register(){
if(typeof LoyaExtensions==="undefined"||!LoyaExtensions||typeof LoyaExtensions.register!=="function")return false
LoyaExtensions.register("targets.profile_views",{id:"physical",label:"Physical Map",icon:"phys-map",order:31,mount:(host,context)=>mount(host,context)})
LoyaExtensions.register("targets.workspace_views",{id:"physical",label:"Physical Map",icon:"phys-map",order:31,mount:(host,context)=>mount(host,context)})
return true
}
function open(){
if(typeof goToPage!=="function")return Promise.resolve(false)
return Promise.resolve(goToPage("targets")).then(()=>{
if(typeof tgtSwitchTab==="function")tgtSwitchTab("loot")
return typeof tgtDataShow==="function"?tgtDataShow("physical"):false
})
}
register()
return {mount,refresh,register,open,views,TOOLS,VIEWS,MODES}
})()
if(typeof window!=="undefined")window.PhysicalView=PhysicalView
