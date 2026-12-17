const OGB_WIDTH=236
const OGB_RAIL=46
const OGB_DRAG_SLACK=5
const OGB_STORE_KEY="loya.osint.library.collapsed"
const ogb={collapsed:false,forced:false,folder:OBC_TOP,library:null,loading:false,error:"",query:"",results:null,searchTimer:0,searchToken:0,open:null,token:0,loadToken:0,removeCount:-1,counts:[],edit:null,drag:null,dragJust:false,canvas:null,find:null,applying:false,busy:false,data:null}
function ogbEmptyData(){return {query:"",groups:null,loading:false,error:"",note:"",opened:new Set(["hosts"]),token:0,timer:0,drag:null,box:null,list:null}}
function ogbHas(method){return typeof bridgeResolve==="function"&&!!bridgeResolve("osint."+method)}
function ogbToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function ogbFail(error,fallback){ogbToast(oscErrorText(error,fallback),"error")}
function ogbCall(method,payload){const context=ogv.context;return context?context.call(method,[payload]):Promise.reject(new Error("The OSINT view is not ready"))}
function ogbTarget(){return ogv.context?String(ogv.context.targetId):""}
function ogbReveal(){return !!(ogv.context&&ogv.context.reveal===true)}
function ogbWriteReason(){return typeof ogsWriteReason==="function"?ogsWriteReason():"The OSINT view is not ready"}
function ogbSmall(){return !!(ogv.dom&&ogv.dom.root.classList.contains("is-small"))}
function ogbIsCollapsed(){return ogbSmall()?!ogb.forced:ogb.collapsed}
function ogbInset(){
if(!ogv.dom||!ogv.dom.library||ogbSmall())return 0
return (ogb.collapsed?OGB_RAIL:OGB_WIDTH)+24
}
function ogbNetworkOpen(){return !!(ogb.open&&ogb.open.kind==="network")}
function ogbSavePins(){return !!(ogb.open&&ogb.open.kind==="saved")}
function ogbActiveUid(){return ogb.open?ogb.open.uid:typeof ogl!=="undefined"&&ogl.layer!==OLC_ALL?OBC_BUILTIN_PREFIX+ogl.layer:OBC_ALL}
function ogbMount(){
const dom=ogv.dom
if(!dom||!dom.library)return
ogb.data=ogbEmptyData()
try{ogb.collapsed=window.localStorage.getItem(OGB_STORE_KEY)==="1"}catch(_){ogb.collapsed=false}
ogb.forced=false
dom.root.classList.add("has-library")
const box=dom.library
osvClear(box)
dom.libraryRail=ogvElement("div","osb-rail","",{role:"toolbar","aria-label":"Library","aria-orientation":"vertical"})
dom.libraryExpand=osvButton("osb-rail-button","","layers",{"aria-label":"Open the library",title:"Open the library of folders and layers","data-act":"expand"})
dom.libraryRailAdd=osvButton("osb-rail-button","","osg-node-add",{"aria-label":"Add to the graph",title:"Node types and your data to drag onto the graph (B)","data-act":"add"})
dom.libraryRailAll=osvButton("osb-rail-button","","osint-graph",{"aria-label":"Whole graph",title:"Whole graph: everything of this target","data-act":"all"})
dom.libraryRail.append(dom.libraryExpand,dom.libraryRailAdd,dom.libraryRailAll)
dom.libraryPanel=ogvElement("div","osb-panel")
const head=ogvElement("div","osb-head")
const collapse=osvButton("pf-icon-button osb-collapse","","arrow-left",{"aria-label":"Collapse the library",title:"Collapse the library to a rail","data-act":"collapse"})
head.append(osvIcon("layers"),ogvElement("strong","osb-title","Library"),dom.paletteToggle,collapse)
const search=ogvElement("div","pf-search osb-search","",{role:"search"})
dom.librarySearch=ogvElement("input","","",{type:"text",placeholder:"Find a folder or layer...","aria-label":"Find a folder or layer by name",autocomplete:"off",spellcheck:"false",maxlength:String(OBC_NAME_MAX)})
search.append(osvIcon("search"),dom.librarySearch)
const actions=ogvElement("div","osb-actions")
dom.libraryNewFolder=osvButton("osb-action","New folder","folder",{"data-act":"new-folder"})
dom.libraryNewLayer=osvButton("osb-action","New layer","layers",{"data-act":"new-layer","aria-haspopup":"menu"})
actions.append(dom.libraryNewFolder,dom.libraryNewLayer)
dom.libraryPath=ogvElement("nav","osb-path","",{"aria-label":"Folder path"})
dom.libraryBody=ogvElement("div","osb-body","",{tabindex:"-1"})
dom.libraryOpen=ogvElement("div","osb-open","",{role:"group","aria-label":"Open layer"})
dom.libraryPanel.append(head,search,actions,dom.libraryPath,dom.libraryBody,dom.libraryOpen)
dom.libraryGhost=ogvElement("div","osb-ghost is-hidden","",{"aria-hidden":"true"})
box.append(dom.libraryRail,dom.libraryPanel,dom.libraryGhost)
box.addEventListener("click",ogbClick)
box.addEventListener("contextmenu",ogbContextMenu)
box.addEventListener("keydown",ogbKeydown)
box.addEventListener("pointerdown",ogbRowDown)
box.addEventListener("pointermove",ogbRowMove)
box.addEventListener("pointerup",ogbRowUp)
box.addEventListener("pointercancel",ogbRowCancel)
dom.librarySearch.addEventListener("input",ogbSearchInput)
dom.palette.addEventListener("pointerdown",ogbRecordDown)
dom.palette.addEventListener("pointermove",ogbRecordMove)
dom.palette.addEventListener("pointerup",ogbRecordUp)
dom.palette.addEventListener("pointercancel",ogbRecordCancel)
dom.palette.addEventListener("click",ogbDataClick)
ogbRender()
if(ogv.context&&ogv.context.targetId)ogbLoad()
}
function ogbUnmount(){
clearTimeout(ogb.searchTimer)
if(ogb.data)clearTimeout(ogb.data.timer)
if(ogbSavePins()){ogbFlushPins();ogbRestoreCanvas()}
ogb.token++;ogb.loadToken++;ogb.searchToken++
ogb.open=null;ogb.library=null;ogb.folder=OBC_TOP;ogb.query="";ogb.results=null;ogb.edit=null;ogb.drag=null;ogb.canvas=null;ogb.find=null;ogb.counts=[];ogb.busy=false;ogb.loading=false;ogb.error="";ogb.data=null
}
function ogbTargetChanged(){
ogb.token++;ogb.loadToken++;ogb.searchToken++
if(ogb.canvas){ogv.settings.hideDerived=ogb.canvas.hideDerived;ogv.settings.hideServices=ogb.canvas.hideServices;if(typeof ogo!=="undefined")ogo.boxes=ogb.canvas.boxes}
ogb.open=null;ogb.library=null;ogb.folder=OBC_TOP;ogb.query="";ogb.results=null;ogb.edit=null;ogb.canvas=null;ogb.find=null;ogb.busy=false;ogb.error=""
if(ogv.dom&&ogv.dom.library){
ogb.data=ogbEmptyData()
if(ogv.dom.librarySearch)ogv.dom.librarySearch.value=""
ogbRender()
ogbLoad()
}
}
function ogbLoad(){
const target=ogbTarget()
if(!target||!ogbHas("library")){ogb.library=obcLibrary({});ogb.error=ogbHas("library")?"":"The library is not available in this build.";ogbRender();return Promise.resolve(false)}
const token=++ogb.loadToken
ogb.loading=!ogb.library
return ogbCall("library",{target_id:target}).then((answer)=>{
if(token!==ogb.loadToken||!ogv.dom)return false
ogb.loading=false;ogb.error=""
ogb.library=obcLibrary(answer)
if(ogb.folder&&!obcFolderOf(ogb.library,ogb.folder))ogb.folder=OBC_TOP
if(ogbSavePins()&&!obcLayerOf(ogb.library,ogb.open.uid)){ogbShowAll();return true}
ogbRender()
return true
}).catch((error)=>{
if(token!==ogb.loadToken||!ogv.dom)return false
ogb.loading=false
ogb.error=oscErrorText(error,"The library could not be loaded.")
ogbRender()
return false
})
}
function ogbRender(){
const dom=ogv.dom
if(!dom||!dom.libraryPanel)return
dom.library.classList.toggle("is-collapsed",ogbIsCollapsed())
dom.root.classList.toggle("is-library-open",!ogbIsCollapsed())
const reason=ogbWriteReason()
const ready=!!ogb.library&&ogbHas("layer_save")
;[dom.libraryNewFolder,dom.libraryNewLayer].forEach((button)=>{button.disabled=!ready||!!reason;button.title=reason||(button===dom.libraryNewFolder?"Make a folder here":"Save what is shown as a named layer, or start an empty one")})
ogbRenderPath()
ogbRenderBody()
ogbRenderOpen()
}
function ogbRenderPath(){
const dom=ogv.dom
osvClear(dom.libraryPath)
if(ogb.query.trim()){dom.libraryPath.appendChild(ogvElement("span","osb-path-note","Search results"));return}
const path=obcPath(ogb.library,ogb.folder)
path.forEach((step,position)=>{
if(position)dom.libraryPath.appendChild(ogvElement("span","osb-path-sep","/",{"aria-hidden":"true"}))
const last=position===path.length-1
const crumb=osvButton("osb-crumb"+(last?" is-last":""),step.name,"",{"data-crumb":step.uid,"data-drop-folder":step.uid,"aria-current":last?"location":false,title:last?step.name:"Back to "+step.name})
dom.libraryPath.appendChild(crumb)
})
}
function ogbCountOf(layer){
const row=ogb.counts.find((item)=>item.id===layer.category)
return row?row.count:0
}
function ogbLayerRow(layer,where){
const active=ogbActiveUid()===layer.uid
const row=ogvElement("div","osb-row"+(active?" is-on":"")+(layer.builtin?" is-builtin osl-layer-"+layer.category:""),"",{role:"listitem","data-layer-uid":layer.uid})
if(ogb.edit&&ogb.edit.kind==="layer"&&ogb.edit.mode==="rename"&&ogb.edit.uid===layer.uid){row.append(osvIcon("layers"),ogbEditor(layer.name));return row}
const open=ogvElement("button","osb-row-open","",{type:"button","data-open-layer":layer.uid,"aria-current":active?"true":false,title:layer.builtin?layer.name+": "+(layer.hint||olcLayerInfo(layer.category).hint):layer.name+(layer.note?". "+layer.note:"")})
const text=ogvElement("span","osb-row-text")
text.append(ogvElement("span","osb-row-name",layer.name),ogvElement("span","osb-row-meta",where||obcLayerMeta(layer,ogbCountOf(layer))))
open.append(layer.builtin?ogvElement("i","osl-chip-plane","",{"aria-hidden":"true"}):osvIcon("layers"),text)
if(!layer.builtin)open.appendChild(ogvElement("span","osb-mode",obcModeMark(layer),{title:layer.mode==="3d"?"Opens as 3D planes":"Opens as a flat graph"}))
row.appendChild(open)
if(!layer.builtin)row.appendChild(osvButton("osb-more","","dots",{"aria-label":"Actions for the layer "+layer.name,"aria-haspopup":"menu",title:"Rename, duplicate, move or delete","data-more":"layer"}))
return row
}
function ogbFolderTile(folder,where){
const tile=ogvElement("div","osb-folder"+(folder.builtin?" is-builtin":""),"",{role:"listitem","data-folder-uid":folder.uid,"data-drop-folder":folder.builtin?false:folder.uid})
if(ogb.edit&&ogb.edit.kind==="folder"&&ogb.edit.mode==="rename"&&ogb.edit.uid===folder.uid){tile.append(osvIcon("folder"),ogbEditor(folder.name));return tile}
const open=ogvElement("button","osb-folder-open","",{type:"button","data-open-folder":folder.uid,title:folder.name+(folder.builtin?": the built in connection categories, read only":"")})
open.append(osvIcon(folder.builtin?"lock":"folder"),ogvElement("span","osb-folder-name",folder.name),ogvElement("span","osb-folder-meta",where||obcFolderMeta(folder)))
tile.appendChild(open)
if(!folder.builtin)tile.appendChild(osvButton("osb-more","","dots",{"aria-label":"Actions for the folder "+folder.name,"aria-haspopup":"menu",title:"Rename, move or delete","data-more":"folder"}))
return tile
}
function ogbEditor(value){
const input=ogvElement("input","pf-input osb-edit","",{type:"text",maxlength:String(ogb.library?ogb.library.limits.name:OBC_NAME_MAX),"aria-label":ogb.edit.kind==="folder"?"Folder name":"Layer name",autocomplete:"off",spellcheck:"false"})
input.value=value
let done=false
const finish=(save)=>{if(done)return;done=true;if(save)ogbEditCommit(input.value);else ogbEditCancel()}
input.addEventListener("keydown",(event)=>{
event.stopPropagation()
if(event.key==="Enter"){event.preventDefault();finish(true)}
else if(event.key==="Escape"){event.preventDefault();finish(false)}
})
input.addEventListener("blur",()=>finish(input.value.trim()!==""&&(ogb.edit&&ogb.edit.mode==="new"||input.value.trim()!==value)))
setTimeout(()=>{try{input.focus();input.select()}catch(_){}},0)
return input
}
function ogbRenderBody(){
const dom=ogv.dom
const body=dom.libraryBody
const held=document.activeElement&&body.contains(document.activeElement)?document.activeElement:null
if(ogb.edit&&held&&held.classList.contains("osb-edit"))return
const heldKey=held?(held.dataset.openLayer?"l:"+held.dataset.openLayer:held.dataset.openFolder?"f:"+held.dataset.openFolder:""):""
osvClear(body)
if(ogb.loading){body.appendChild(ogvElement("p","osb-note","Loading the library..."));return}
if(ogb.error){body.appendChild(ogvElement("p","osb-note is-error",ogb.error,{role:"alert"}));return}
if(!ogb.library)return
const query=ogb.query.trim()
if(query){
const found=ogb.results&&ogb.results.query===query.toLowerCase()?ogb.results:obcLocalSearch(ogb.library,query)
if(!found.rows.length){body.appendChild(ogvElement("p","osb-note","No folder or layer is named like that."));return}
const folders=found.rows.filter((row)=>row.kind==="folder"),layers=found.rows.filter((row)=>row.kind==="layer")
if(folders.length){const grid=ogvElement("div","osb-grid","",{role:"list","aria-label":"Folders found"});folders.forEach((row)=>grid.appendChild(ogbFolderTile(row.row,row.where)));body.appendChild(grid)}
if(layers.length){const list=ogvElement("div","osb-list","",{role:"list","aria-label":"Layers found"});layers.forEach((row)=>list.appendChild(ogbLayerRow(row.row,row.where)));body.appendChild(list)}
}else{
const inside=obcChildren(ogb.library,ogb.folder)
if(ogb.folder===OBC_TOP){
const active=ogbActiveUid()===OBC_ALL
const all=ogvElement("div","osb-row is-all"+(active?" is-on":""),"",{"data-layer-uid":OBC_ALL})
const open=ogvElement("button","osb-row-open","",{type:"button","data-open-layer":OBC_ALL,"aria-current":active?"true":false,title:"Everything of this target on one canvas"})
const text=ogvElement("span","osb-row-text")
text.append(ogvElement("span","osb-row-name","Whole graph"),ogvElement("span","osb-row-meta","Everything of this target"))
open.append(osvIcon("osint-graph"),text)
all.appendChild(open)
body.appendChild(all)
}
const creatingFolder=ogb.edit&&ogb.edit.kind==="folder"&&ogb.edit.mode==="new"
if(inside.folders.length||creatingFolder){
const grid=ogvElement("div","osb-grid","",{role:"list","aria-label":"Folders"})
inside.folders.forEach((folder)=>grid.appendChild(ogbFolderTile(folder)))
if(creatingFolder){const tile=ogvElement("div","osb-folder is-new","",{role:"listitem"});tile.append(osvIcon("folder"),ogbEditor(ogb.edit.name));grid.appendChild(tile)}
body.appendChild(grid)
}
const creatingLayer=ogb.edit&&ogb.edit.kind==="layer"&&ogb.edit.mode==="new"
if(inside.layers.length||creatingLayer){
const list=ogvElement("div","osb-list","",{role:"list","aria-label":"Layers"})
if(creatingLayer){const row=ogvElement("div","osb-row is-new","",{role:"listitem"});row.append(osvIcon("layers"),ogbEditor(ogb.edit.name));list.appendChild(row)}
inside.layers.forEach((layer)=>list.appendChild(ogbLayerRow(layer)))
body.appendChild(list)
}
if(!inside.folders.length&&!inside.layers.length&&!ogb.edit)body.appendChild(ogvElement("p","osb-note",ogb.folder===OBC_TOP?"No folders or layers yet. New layer saves what is shown as a named diagram.":"This folder is empty. Use New layer, or drag a layer onto it."))
}
if(heldKey){const again=body.querySelector(heldKey.charAt(0)==="l"?'[data-open-layer="'+heldKey.slice(2)+'"]':'[data-open-folder="'+heldKey.slice(2)+'"]');if(again)try{again.focus()}catch(_){}}
}
function ogbOpenName(){
if(!ogb.open)return typeof ogl!=="undefined"&&ogl.layer!==OLC_ALL?olcLayerInfo(ogl.layer).label+" layer":"Whole graph"
if(ogb.open.kind==="network")return "Network layer"
return ogb.open.layer.name
}
function ogbRenderOpen(){
const dom=ogv.dom
if(!dom||!dom.libraryOpen)return
const box=dom.libraryOpen
osvClear(box)
const open=ogb.open
const title=ogvElement("div","osb-open-title")
title.append(osvIcon(open&&open.kind==="saved"?"layers":"osint-graph"),ogvElement("strong","",ogbOpenName()))
box.appendChild(title)
if(dom.libraryRailAll){dom.libraryRailAll.classList.toggle("is-on",ogbActiveUid()===OBC_ALL)}
if(!open){
if(typeof ogl!=="undefined"&&ogl.layer!==OLC_ALL)box.appendChild(ogvElement("p","osb-open-note",olcLayerInfo(ogl.layer).hint))
return
}
if(open.kind==="network"){
const label=ogvElement("label","osb-switch","",{title:"Fill this layer from the scan data of the profile and keep it in sync with nmap imports and live casts"})
const input=ogvElement("input","","",{type:"checkbox",role:"switch","aria-label":"Show scan data"})
input.checked=open.view.show_scan_data===true
input.disabled=ogb.busy||!!ogbWriteReason()
input.addEventListener("change",()=>ogbOpenNetwork(input.checked))
label.append(input,ogvElement("span","osb-switch-track","",{"aria-hidden":"true"}),ogvElement("span","osb-switch-text","Show scan data"))
box.append(label,ogvElement("p","osb-open-note",obcNetworkStatus(open.view),{role:"status"}))
return
}
open.notes.forEach((note)=>box.appendChild(ogvElement("p","osb-open-note is-warning",note)))
const count=ogbRemovable().length
ogb.removeCount=count
const reason=ogbWriteReason()
const remove=osvButton("osb-action osb-remove",count>1?"Remove "+count+" from the layer":"Remove from the layer","close",{"data-act":"remove",disabled:!count||!!reason||ogb.busy?true:false,title:reason||(count?"Take the selected items off this layer. The records stay in the profile.":"Select an item on the graph first")})
box.appendChild(remove)
}
function ogbRemovable(){
if(!ogbSavePins()||!ogv.graph)return []
const picked=typeof ogs!=="undefined"&&ogs.picked.length?ogs.picked.slice():ogv.selected?[ogv.selected]:[]
return picked.filter((id)=>{const node=ogv.byId.get(id);return !!node&&!node.cluster})
}
function ogbCounts(counts){
if(!ogb.open||!ogb.counts.length)ogb.counts=counts||[]
const dom=ogv.dom
if(!dom||!dom.libraryBody)return
dom.libraryBody.querySelectorAll(".osb-row.is-builtin").forEach((row)=>{
const layer=ogb.library?obcLayerOf(ogb.library,row.dataset.layerUid):null
const meta=row.querySelector(".osb-row-meta")
if(layer&&meta&&!ogb.query.trim())meta.textContent=obcLayerMeta(layer,ogbCountOf(layer))
})
ogbMark()
}
function ogbMark(){
const dom=ogv.dom
if(!dom||!dom.libraryBody)return
const active=ogbActiveUid()
dom.libraryBody.querySelectorAll("[data-layer-uid]").forEach((row)=>{
const on=row.dataset.layerUid===active
row.classList.toggle("is-on",on)
const open=row.querySelector(".osb-row-open")
if(open){if(on)open.setAttribute("aria-current","true");else open.removeAttribute("aria-current")}
})
ogbRenderOpen()
}
function ogbSyncBar(){
const dom=ogv.dom
if(!dom||!dom.library)return
const collapsed=ogbIsCollapsed()
if(dom.library.classList.contains("is-collapsed")!==collapsed){dom.library.classList.toggle("is-collapsed",collapsed);dom.root.classList.toggle("is-library-open",!collapsed)}
if(dom.libraryRailAdd){dom.libraryRailAdd.disabled=dom.paletteToggle.disabled;dom.libraryRailAdd.classList.toggle("is-on",typeof ogl!=="undefined"&&ogl.palette)}
if(ogbSavePins()&&ogbRemovable().length!==ogb.removeCount)ogbRenderOpen()
if(ogbSavePins()&&!ogb.applying&&ogv.graph&&!ogv.saveTimer&&!ogbWriteReason()&&!(typeof ogoSaveReason==="function"&&ogoSaveReason())&&obcLayerDiff(ogb.open.layer,ogbCurrent()))ogvSavePinsSoon()
}
function ogbPaletteChanged(){ogbSyncBar();if(ogv.dom&&typeof ogl!=="undefined"){ogv.dom.root.classList.toggle("has-palette",ogl.palette)}}
function ogbSetCollapsed(collapsed){
if(ogbSmall())ogb.forced=!collapsed
else{ogb.collapsed=collapsed;try{window.localStorage.setItem(OGB_STORE_KEY,collapsed?"1":"0")}catch(_){}}
ogbRender()
const dom=ogv.dom
try{(collapsed?dom.libraryExpand:dom.librarySearch).focus()}catch(_){}
if(!ogv.userMoved)ogvFit(false,false)
ogvSay(collapsed?"Library collapsed":"Library opened")
}
function ogbClick(event){
if(ogb.dragJust){ogb.dragJust=false;return}
const act=event.target.closest("[data-act]")
if(act&&!act.disabled){
const id=act.dataset.act
if(id==="expand")ogbSetCollapsed(false)
else if(id==="collapse")ogbSetCollapsed(true)
else if(id==="add")oglPalette()
else if(id==="all")ogbOpen(OBC_ALL)
else if(id==="new-folder")ogbNewFolder()
else if(id==="new-layer")ogbNewLayerMenu(act)
else if(id==="remove")ogbRemoveSelected()
return
}
const crumb=event.target.closest("[data-crumb]")
if(crumb){ogbGoFolder(crumb.dataset.crumb);return}
const more=event.target.closest("[data-more]")
if(more){ogbMenu(more,more.dataset.more,more.dataset.more==="folder"?more.closest("[data-folder-uid]").dataset.folderUid:more.closest("[data-layer-uid]").dataset.layerUid);return}
const folder=event.target.closest("[data-open-folder]")
if(folder){ogbGoFolder(folder.dataset.openFolder);return}
const layer=event.target.closest("[data-open-layer]")
if(layer)ogbOpen(layer.dataset.openLayer)
}
function ogbContextMenu(event){
const folder=event.target.closest(".osb-folder[data-folder-uid]"),layer=event.target.closest(".osb-row[data-layer-uid]")
if(!folder&&!layer)return
event.preventDefault()
if(folder&&!obcIsBuiltin(folder.dataset.folderUid))ogbMenu(folder.querySelector(".osb-more")||folder,"folder",folder.dataset.folderUid)
else if(layer&&layer.dataset.layerUid!==OBC_ALL&&!obcIsBuiltin(layer.dataset.layerUid))ogbMenu(layer.querySelector(".osb-more")||layer,"layer",layer.dataset.layerUid)
}
function ogbKeydown(event){
if(event.target.closest("input"))return
const key=event.key
const folder=event.target.closest("[data-open-folder]"),layer=event.target.closest("[data-open-layer]")
if(!folder&&!layer)return
const holder=folder?folder.closest("[data-folder-uid]"):layer.closest("[data-layer-uid]")
const uid=folder?folder.dataset.openFolder:layer.dataset.openLayer
if(["ArrowDown","ArrowUp","ArrowLeft","ArrowRight","Home","End"].indexOf(key)>=0){
const list=Array.from(ogv.dom.libraryBody.querySelectorAll(folder?"[data-open-folder]":"[data-open-layer]"))
const at=list.indexOf(folder||layer)
const next=obcGridStep(at,key,list.length,folder?OBC_COLUMNS:1)
event.preventDefault();event.stopPropagation()
if(next===at&&(key==="ArrowDown"||key==="ArrowUp")){
const other=Array.from(ogv.dom.libraryBody.querySelectorAll(folder?"[data-open-layer]":"[data-open-folder]"))
const jump=folder&&key==="ArrowDown"?other[0]:!folder&&key==="ArrowUp"?other[other.length-1]:null
if(jump)jump.focus()
return
}
if(list[next])list[next].focus()
return
}
if(uid===OBC_ALL||obcIsBuiltin(uid))return
if(key==="F2"){event.preventDefault();event.stopPropagation();ogbRename(folder?"folder":"layer",uid)}
else if(key==="Delete"){event.preventDefault();event.stopPropagation();ogbDelete(folder?"folder":"layer",uid)}
else if(key==="ContextMenu"||(key==="F10"&&event.shiftKey)){event.preventDefault();event.stopPropagation();ogbMenu(holder.querySelector(".osb-more")||holder,folder?"folder":"layer",uid)}
}
function ogbGoFolder(uid){
ogb.folder=uid&&obcFolderOf(ogb.library,uid)?uid:OBC_TOP
ogb.edit=null
if(ogb.query){ogb.query="";ogb.results=null;ogv.dom.librarySearch.value=""}
ogbRender()
const first=ogv.dom.libraryBody.querySelector("[data-open-folder],[data-open-layer]")
if(first)try{first.focus()}catch(_){}
ogvSay(obcPath(ogb.library,ogb.folder).map((step)=>step.name).join(", "))
}
function ogbSearchInput(){
const dom=ogv.dom
ogb.query=dom.librarySearch.value
ogb.edit=null
clearTimeout(ogb.searchTimer)
const query=ogb.query.trim()
if(!query){ogb.results=null;ogb.searchToken++;ogbRender();return}
ogbRender()
if(!ogbHas("library_search"))return
ogb.searchTimer=setTimeout(()=>{
const token=++ogb.searchToken
ogbCall("library_search",{target_id:ogbTarget(),query}).then((answer)=>{
if(token!==ogb.searchToken||!ogv.dom||ogb.query.trim()!==query)return
ogb.results=obcSearchRows(answer,query)
ogb.results.query=query.toLowerCase()
ogbRender()
}).catch(()=>{})
},OBC_SEARCH_DELAY)
}
function ogbMenu(anchor,kind,uid){
const row=kind==="folder"?obcFolderOf(ogb.library,uid):obcLayerOf(ogb.library,uid)
if(!row||row.builtin)return
const reason=ogbWriteReason()
const targets=obcMoveTargets(ogb.library,kind,uid)
const items=kind==="folder"?[{id:"open",label:"Open",icon:"folder"},{separator:true},{id:"rename",label:"Rename",icon:"edit",hint:"F2",disabled:!!reason,reason},{id:"subfolder",label:"New folder inside",icon:"add",disabled:!!reason||row.depth>=ogb.library.limits.depth,reason:reason||(row.depth>=ogb.library.limits.depth?"Folders go "+ogb.library.limits.depth+" levels deep at most":"")},{id:"move",label:"Move to folder...",icon:"arrow-right",disabled:!!reason||!targets.length,reason:reason||(targets.length?"":"There is no other folder to move it to")},{separator:true},{id:"delete",label:"Delete",icon:"trash",danger:true,hint:"Del",disabled:!!reason,reason}]:[{id:"open",label:"Open",icon:"layers"},{separator:true},{id:"rename",label:"Rename",icon:"edit",hint:"F2",disabled:!!reason,reason},{id:"duplicate",label:"Duplicate",icon:"copy",disabled:!!reason,reason},{id:"move",label:"Move to folder...",icon:"arrow-right",disabled:!!reason||!targets.length,reason:reason||(targets.length?"":"Make a folder first")},{separator:true},{id:"delete",label:"Delete",icon:"trash",danger:true,hint:"Del",disabled:!!reason,reason}]
osvMenu(anchor,items,(kind==="folder"?"Folder ":"Layer ")+row.name,(id)=>{
if(id==="open"){if(kind==="folder")ogbGoFolder(uid);else ogbOpen(uid)}
else if(id==="rename")ogbRename(kind,uid)
else if(id==="subfolder"){ogb.folder=uid;ogbNewFolder()}
else if(id==="duplicate")ogbDuplicate(uid)
else if(id==="move")ogbMoveMenu(anchor,kind,uid)
else if(id==="delete")ogbDelete(kind,uid)
})
}
function ogbMoveMenu(anchor,kind,uid){
const targets=obcMoveTargets(ogb.library,kind,uid)
if(!targets.length)return
const holder=ogv.dom.libraryBody.querySelector(kind==="folder"?'[data-folder-uid="'+uid+'"]':'[data-layer-uid="'+uid+'"]')
const from=holder?holder.querySelector(".osb-more")||holder:anchor
osvMenu(document.contains(from)?from:ogv.dom.libraryPath,[{title:"Move to"}].concat(targets.map((target,position)=>({id:"to:"+position,label:target.label,icon:"folder"}))),"Move to folder",(id)=>{
const target=targets[Number(id.slice(3))]
if(target)ogbMove(kind,uid,target.uid)
})
}
function ogbRename(kind,uid){
if(ogbWriteReason()){ogbToast(ogbWriteReason(),"error");return}
ogb.edit={kind,mode:"rename",uid}
if(ogb.query){ogb.query="";ogb.results=null;ogv.dom.librarySearch.value="";const row=kind==="folder"?obcFolderOf(ogb.library,uid):obcLayerOf(ogb.library,uid);if(row)ogb.folder=kind==="folder"?row.parent:row.folder}
ogbRender()
}
function ogbNewFolder(){
if(ogbWriteReason()){ogbToast(ogbWriteReason(),"error");return}
if(obcIsBuiltin(ogb.folder))ogb.folder=OBC_TOP
const parent=obcFolderOf(ogb.library,ogb.folder)
if(parent&&parent.depth>=ogb.library.limits.depth){ogbToast("Folders go "+ogb.library.limits.depth+" levels deep at most","error");return}
if(ogb.query){ogb.query="";ogb.results=null;ogv.dom.librarySearch.value=""}
ogb.edit={kind:"folder",mode:"new",parent:ogb.folder,name:obcFreeName("New folder",obcChildren(ogb.library,ogb.folder).folders)}
ogbRender()
}
function ogbShownItems(){
const items=[]
if(!ogv.graph)return items
const picked=typeof ogs!=="undefined"&&ogs.picked.length>1?new Set(ogs.picked):null
ogv.shown.nodes.forEach((node)=>{
if(node.cluster){if(node.fold&&Array.isArray(node.members)&&!picked)node.members.forEach((id)=>items.push(id));return}
if(node.missing||(picked&&!picked.has(node.id)))return
items.push(node.id)
})
return items
}
function ogbNewLayerMenu(anchor){
if(ogbWriteReason()){ogbToast(ogbWriteReason(),"error");return}
const picked=typeof ogs!=="undefined"&&ogs.picked.length>1?ogs.picked.length:0
const shown=ogbShownItems().length
osvMenu(anchor,[{title:"New layer"},{id:"view",label:picked?"From the "+picked+" selected items":"From what is shown now",icon:"layers",disabled:!shown,reason:shown?"":"Nothing is shown on the graph"},{id:"empty",label:"Empty layer",icon:"add"}],"New layer",(id)=>ogbNewLayer(id==="view"))
}
function ogbNewLayer(fromView){
if(obcIsBuiltin(ogb.folder))ogb.folder=OBC_TOP
if(ogb.query){ogb.query="";ogb.results=null;ogv.dom.librarySearch.value=""}
ogb.edit={kind:"layer",mode:"new",folder:ogb.folder,fromView:!!fromView,name:obcFreeName(fromView&&ogb.open&&ogb.open.kind==="saved"?ogb.open.layer.name+" view":fromView&&typeof ogl!=="undefined"&&ogl.layer!==OLC_ALL?olcLayerInfo(ogl.layer).label+" view":"New layer",obcChildren(ogb.library,ogb.folder).layers)}
ogbRender()
}
function ogbCurrent(){return {mode:typeof ogl!=="undefined"?ogl.mode:"2d",category:typeof ogl!=="undefined"?ogl.layer:OBC_ALL,filters:{hide_derived:ogv.settings.hideDerived===true,hide_services:ogv.settings.hideServices===true,boxes:typeof ogo!=="undefined"&&ogo.boxes===true}}}
function ogbEditCancel(){
if(!ogb.edit)return
ogb.edit=null
ogbRender()
}
function ogbEditCommit(value){
const edit=ogb.edit
if(!edit)return
const target=ogbTarget()
const folderUid=edit.mode==="new"?(edit.kind==="folder"?edit.parent:edit.folder):(edit.kind==="folder"?(obcFolderOf(ogb.library,edit.uid)||{}).parent:(obcLayerOf(ogb.library,edit.uid)||{}).folder)
const inside=obcChildren(ogb.library,folderUid||OBC_TOP)
const problem=obcNameError(value,edit.kind==="folder"?inside.folders:inside.layers,edit.uid||"",ogb.library.limits.name)
if(problem){ogbToast(problem,"error");ogb.edit=null;ogbRender();return}
const name=obcCleanName(value)
ogb.edit=null
let call=null
if(edit.kind==="folder")call=ogbCall("folder_save",edit.mode==="new"?{target_id:target,name,parent_uid:edit.parent}:{target_id:target,uid:edit.uid,name})
else if(edit.mode==="rename")call=ogbCall("layer_save",{target_id:target,uid:edit.uid,name})
else{
const current=ogbCurrent()
const items=edit.fromView?ogbShownItems():[]
const pins={}
if(edit.fromView)items.forEach((id)=>{const spot=ogv.target[id]||ogv.positions[id];if(spot)pins[id]=[spot[0],spot[1]]})
call=ogbCall("layer_save",obcNewLayer(target,name,edit.folder,{items,pins,filters:current.filters,mode:current.mode,category:edit.fromView?current.category:OBC_ALL}))
}
ogbRender()
call.then((answer)=>{
if(!ogv.dom)return
if(edit.kind==="layer"&&edit.mode==="rename"&&ogbSavePins()&&ogb.open.uid===edit.uid)ogb.open.layer.name=name
ogvSay(edit.mode==="new"?(edit.kind==="folder"?"Folder ":"Layer ")+name+" made":"Renamed to "+name)
return ogbLoad().then(()=>{if(edit.kind==="layer"&&edit.mode==="new"&&answer&&answer.layer&&answer.layer.uid)return ogbOpenSaved(answer.layer.uid)})
}).catch((error)=>{ogbFail(error,"The name could not be saved");ogbRender()})
}
function ogbDuplicate(uid){
ogbCall("layer_duplicate",{target_id:ogbTarget(),uid}).then((answer)=>{ogvSay("Layer duplicated"+(answer&&answer.layer?" as "+answer.layer.name:""));return ogbLoad()}).catch((error)=>ogbFail(error,"The layer could not be duplicated"))
}
function ogbMove(kind,uid,folderUid){
const call=kind==="folder"?ogbCall("folder_move",{target_id:ogbTarget(),uid,parent_uid:folderUid}):ogbCall("layer_move",{target_id:ogbTarget(),uid,folder_uid:folderUid})
return call.then(()=>{const folder=obcFolderOf(ogb.library,folderUid);ogvSay("Moved to "+(folder?folder.name:"the top level"));return ogbLoad()}).catch((error)=>{ogbFail(error,"It could not be moved");return false})
}
function ogbDelete(kind,uid){
const reason=ogbWriteReason()
if(reason){ogbToast(reason,"error");return Promise.resolve(false)}
const row=kind==="folder"?obcFolderOf(ogb.library,uid):obcLayerOf(ogb.library,uid)
if(!row||row.builtin)return Promise.resolve(false)
const full=kind==="folder"&&(row.total>0||row.folders>0)
const message=kind==="folder"?(full?"Delete the folder "+row.name+" with everything in it ("+obcFolderMeta(row)+")? The items of the profile stay.":"Delete the empty folder "+row.name+"?"):"Delete the layer "+row.name+"? The items of the profile stay."
const ask=typeof appConfirm==="function"?appConfirm(message,{okLabel:"Delete",danger:true}):Promise.resolve(true)
return Promise.resolve(ask).then((yes)=>{
if(!yes)return false
const call=kind==="folder"?ogbCall("folder_delete",{target_id:ogbTarget(),uid,force:full}):ogbCall("layer_delete",{target_id:ogbTarget(),uid})
return call.then(()=>{
ogvSay((kind==="folder"?"Folder ":"Layer ")+row.name+" deleted")
if(kind==="layer"&&ogbSavePins()&&ogb.open.uid===uid){ogb.open.gone=true;ogbShowAll()}
if(kind==="folder"&&obcDescendants(ogb.library,uid).has(ogb.folder))ogb.folder=row.parent
return ogbLoad()
}).catch((error)=>{ogbFail(error,"It could not be deleted");return false})
})
}
function ogbRowDown(event){
if(event.button!==0||event.pointerType==="touch"||ogb.edit)return
const row=event.target.closest(".osb-row[data-layer-uid]")
if(!row||event.target.closest(".osb-more")||row.dataset.layerUid===OBC_ALL||obcIsBuiltin(row.dataset.layerUid)||ogbWriteReason())return
ogb.drag={uid:row.dataset.layerUid,pointer:event.pointerId,startX:event.clientX,startY:event.clientY,moved:false,row,over:null}
}
function ogbRowMove(event){
const drag=ogb.drag
if(!drag||drag.pointer!==event.pointerId)return
const dom=ogv.dom
if(!drag.moved){
if(Math.abs(event.clientX-drag.startX)+Math.abs(event.clientY-drag.startY)<OGB_DRAG_SLACK)return
drag.moved=true
try{drag.row.setPointerCapture(event.pointerId)}catch(_){}
const layer=obcLayerOf(ogb.library,drag.uid)
osvClear(dom.libraryGhost)
dom.libraryGhost.append(osvIcon("layers"),ogvElement("span","",layer?layer.name:"Layer"))
dom.libraryGhost.classList.remove("is-hidden")
dom.library.classList.add("is-dragging")
drag.row.classList.add("is-moving")
}
const rect=dom.library.getBoundingClientRect()
dom.libraryGhost.style.setProperty("--osb-ghost-x",String(Math.round(event.clientX-rect.left)))
dom.libraryGhost.style.setProperty("--osb-ghost-y",String(Math.round(event.clientY-rect.top)))
const under=document.elementFromPoint(event.clientX,event.clientY)
const target=under&&under.closest?under.closest("[data-drop-folder]"):null
const layer=obcLayerOf(ogb.library,drag.uid)
const valid=target&&dom.library.contains(target)&&layer&&target.dataset.dropFolder!==layer.folder?target:null
if(drag.over&&drag.over!==valid)drag.over.classList.remove("is-drop")
if(valid)valid.classList.add("is-drop")
drag.over=valid
}
function ogbRowUp(event){
const drag=ogb.drag
if(!drag||drag.pointer!==event.pointerId)return
const over=drag.over,moved=drag.moved
ogbRowCancel()
if(!moved)return
ogb.dragJust=true
setTimeout(()=>{ogb.dragJust=false},0)
if(over)ogbMove("layer",drag.uid,over.dataset.dropFolder)
else ogvSay("Drop the layer on a folder or on the path to move it")
}
function ogbRowCancel(){
const drag=ogb.drag
ogb.drag=null
const dom=ogv.dom
if(!drag||!dom)return
if(drag.moved)try{drag.row.releasePointerCapture(drag.pointer)}catch(_){}
if(drag.over)drag.over.classList.remove("is-drop")
drag.row.classList.remove("is-moving")
dom.libraryGhost.classList.add("is-hidden")
dom.library.classList.remove("is-dragging")
}
function ogbStashCanvas(){
if(ogb.canvas)return
ogb.canvas={pins:ogv.pins,savedPins:ogv.savedPins,hideDerived:ogv.settings.hideDerived,hideServices:ogv.settings.hideServices,boxes:typeof ogo!=="undefined"?ogo.boxes:false}
}
function ogbRestoreCanvas(){
const held=ogb.canvas
ogb.canvas=null
if(!held)return
ogv.pins=held.pins;ogv.savedPins=held.savedPins
ogv.settings.hideDerived=held.hideDerived;ogv.settings.hideServices=held.hideServices
if(typeof ogo!=="undefined")ogo.boxes=held.boxes
}
function ogbCloseSource(){
const open=ogb.open
if(!open)return false
if(open.kind==="saved"){if(!open.gone)ogbFlushPins();ogbRestoreCanvas()}
ogb.open=null
ogb.find=null
ogb.token++
return true
}
function ogbFresh(){
if(typeof ogs!=="undefined"){ogs.history.clear();if(typeof ogsClearPicks==="function")ogsClearPicks(false)}
if(typeof ogoTargetChanged==="function")ogoTargetChanged()
if(ogbSavePins()&&typeof ogo!=="undefined")ogo.boxes=obcFilters(ogb.open.layer.filters).boxes
ogv.fold=new Map()
ogv.path=ogvEmptyPath()
ogvPathRender()
ogv.selected="";ogv.focused="";ogv.edgeSelected=""
if(ogv.context&&typeof ogv.context.closeDetail==="function")ogv.context.closeDetail()
}
function ogbRegraph(fit){
if(!ogv.dom||!ogv.context)return
ogv.mergedRef=null
if(fit!==false)ogv.userMoved=false
ogvRefresh(ogv.host,ogv.context)
if(fit!==false)ogvFit(false,false)
ogbMark()
if(ogb.data&&ogb.data.box&&typeof ogl!=="undefined"&&ogl.palette&&ogl.paletteTab==="data")ogbDataLoad()
}
function ogbShowAll(){
ogbCloseSource()
ogl.layer=OLC_ALL;ogl.note=null
ogbFresh()
ogbRegraph()
ogvSay("Whole graph")
}
function ogbCategory(id){
const closed=ogbCloseSource()
ogl.layer=id;ogl.note=null
if(closed){ogbFresh();ogbRegraph()}
else{ogv.userMoved=false;ogv.edgeSelected="";ogvRebuild();ogvFit(false,false);ogbMark()}
if(id!==OLC_ALL&&ogl.layer!==id){ogbToast("There are no "+olcLayerInfo(id).label.toLowerCase()+" links in this graph yet","info");return}
ogvSay(id===OLC_ALL?"Every layer":olcLayerInfo(id).label+" layer: "+olcLayerInfo(id).hint)
}
function ogbRoute(next){
if(ogbSavePins())return false
if(next==="network"&&ogbHas("network_view")){ogbOpenNetwork();return true}
if(ogbNetworkOpen()){ogbCategory(next);return true}
return false
}
function ogbLayerChanged(){
ogbMark()
if(ogbSavePins()&&!ogb.applying)ogvSavePinsSoon()
}
function ogbOpen(uid){
if(ogb.busy)return Promise.resolve(false)
if(uid===OBC_ALL){ogbShowAll();return Promise.resolve(true)}
if(uid===OBC_NETWORK&&ogbHas("network_view"))return ogbOpenNetwork()
const category=obcCategoryOf(uid)
if(category){ogbCategory(category);return Promise.resolve(true)}
return ogbOpenSaved(uid)
}
function ogbRootNode(){
const merged=ogv.context?ogv.context.merged:null
if(!merged||!Array.isArray(merged.nodes))return null
return merged.nodes.find((node)=>node&&node.id===merged.root)||null
}
function ogbOpenNetwork(sync){
const context=ogv.context
if(!context)return Promise.resolve(false)
if(sync!==undefined&&ogbWriteReason()){ogbToast(ogbWriteReason(),"error");ogbRenderOpen();return Promise.resolve(false)}
const token=++ogb.token
const request={target_id:ogbTarget(),layer_uid:OBC_CANVAS,reveal:ogbReveal()}
if(sync!==undefined)request.sync=sync===true
ogb.busy=true
return ogbCall("network_view",request).then((answer)=>{
ogb.busy=false
if(token!==ogb.token||!ogv.dom||!ogv.context)return false
const view=answer&&typeof answer==="object"?answer:{}
const same=ogbNetworkOpen()&&ogb.open.signature===String(view.signature||"")&&ogb.open.view.show_scan_data===view.show_scan_data&&ogb.open.reveal===ogbReveal()
const first=!ogbNetworkOpen()
if(first)ogbCloseSource()
ogb.token=token
ogb.open={uid:OBC_NETWORK,kind:"network",view,prepared:obcNetworkSource(view,ogbRootNode()),mergedRef:ogv.context.merged,signature:String(view.signature||""),reveal:ogbReveal(),notes:[]}
ogl.layer="network";ogl.note=null
if(first)ogbFresh()
if(!same)ogbRegraph(first||sync!==undefined)
else ogbMark()
if(first||sync!==undefined)ogvSay("Network layer: "+obcNetworkStatus(view))
return true
}).catch((error)=>{
ogb.busy=false
if(token!==ogb.token)return false
ogbFail(error,"The network layer could not be loaded")
ogbRenderOpen()
return false
})
}
function ogbOpenSaved(uid,quiet){
const context=ogv.context
if(!context||!ogbHas("layer_get"))return Promise.resolve(false)
const again=ogbSavePins()&&ogb.open.uid===uid
const token=++ogb.token
ogb.busy=!again
const flushed=again?Promise.resolve(ogbFlushPins()):Promise.resolve(false)
return flushed.then(()=>ogbCall("layer_get",{layer_uid:uid,target_id:ogbTarget(),reveal:ogbReveal()})).then((answer)=>{
ogb.busy=false
if(token!==ogb.token||!ogv.dom||!ogv.context)return false
const layer=answer&&answer.layer&&typeof answer.layer==="object"?answer.layer:{uid,name:"Layer"}
const prepared=obcSource(answer)
if(!again){ogbCloseSource();ogvFlushPins();ogbStashCanvas()}
ogb.token=token
const dirty=again&&!ogcPinsEqual(obcPinsFlat(ogv.pins),ogv.savedPins)
ogb.open={uid,kind:"saved",layer,prepared,mergedRef:ogv.context.merged,reveal:ogbReveal(),notes:prepared.notes,missing:prepared.missing}
if(!dirty){ogv.pins=Object.assign({},prepared.raw.layout.pins);ogv.savedPins=Object.assign({},prepared.raw.layout.pins)}
ogb.applying=true
if(!again){
const filters=obcFilters(layer.filters)
ogv.settings.hideDerived=filters.hide_derived;ogv.settings.hideServices=filters.hide_services
ogl.layer=layer.category||OLC_ALL;ogl.note=null
ogbFresh()
}
ogbRegraph(!again)
if(!again&&(layer.view_mode==="3d"?"3d":"2d")!==ogl.mode)oglSetMode(layer.view_mode==="3d"?"3d":"2d")
ogb.applying=false
if(!again&&!quiet)ogvSay("Layer "+layer.name+": "+oscPlural(prepared.raw.nodes.length,"item")+(prepared.missing.length?", "+oscPlural(prepared.missing.length,"item")+" no longer in the profile":""))
return true
}).catch((error)=>{
ogb.busy=false
if(token!==ogb.token)return false
ogbFail(error,"The layer could not be opened")
return false
})
}
function ogbRefetch(){
if(ogbNetworkOpen())return ogbOpenNetwork()
if(ogbSavePins())return ogbOpenSaved(ogb.open.uid,true)
return Promise.resolve(false)
}
function ogbGraph(context){
const open=ogb.open
if(!open||!open.prepared)return null
const graph=ogcNormalize(open.prepared.raw,context.byRef,context.reveal)
obcDecorate(graph,open.prepared)
return graph
}
function ogbGraphReady(context){
const open=ogb.open
if(!open||!context.merged||open.mergedRef===context.merged)return
open.mergedRef=context.merged
setTimeout(()=>{if(ogb.open===open&&ogv.dom)ogbRefetch()},0)
}
function ogbContext(context){
const open=ogb.open
const text=context.filters&&typeof context.filters.text==="string"?context.filters.text.trim():""
if(!open||!text||!ogv.graph){ogb.find=null;return}
const key=open.uid+"|"+text+"|"+(context.reveal===true?"1":"0")
if(ogb.find&&ogb.find.key===key&&ogb.find.graph===ogv.graph){context.matches=ogb.find.matches;return}
const held=ogb.find&&ogb.find.key===key&&ogb.find.server?ogb.find.matches:null
const find={key,graph:ogv.graph,matches:held||obcGraphMatches(ogv.graph.nodes,ogv.graph.edges,text),server:!!held}
ogb.find=find
context.matches=find.matches
if(held||open.kind!=="saved"||!ogbHas("layer_search"))return
ogbCall("layer_search",{layer_uid:open.uid,query:text.slice(0,OBC_QUERY_MAX),target_id:ogbTarget(),reveal:context.reveal===true}).then((answer)=>{
if(ogb.find!==find||!ogv.dom||!ogv.context)return
find.matches=obcMatches(answer);find.server=true
ogvRefresh(ogv.host,ogv.context)
}).catch(()=>{})
}
function ogbEmpty(){
const open=ogb.open
if(!open)return null
if(open.kind==="network")return {title:"No network items to show",text:obcNetworkStatus(open.view),action:open.view.show_scan_data===true||ogbWriteReason()?null:{label:"Show scan data",primary:true,run:()=>ogbOpenNetwork(true)}}
if(open.prepared.raw.nodes.length)return null
return {title:"This layer is empty",text:"Open Add and drag records from your data onto the canvas. They are added as references, never as copies.",action:ogbHas("data_sources")?{label:"From your data",primary:true,run:()=>{ogl.paletteTab="data";oglPalette(true)}}:null}
}
function ogbShown(){
if(!ogb.open)return
let most=0
ogv.shown.nodes.forEach((node)=>{if(node.network&&node.network.role==="device")most=Math.max(most,Number(node.network.ports)||0)})
ogv.shown.nodes.forEach((node)=>{
if(node.cluster||!node.network)return
const tier=obcNetworkTier(node,most)
if(tier)node.tier=node.network.role==="device"?Math.min(node.tier||3,tier):3
})
}
function ogbSubOf(node){
if(node.missing)return "removed from the profile"
return obcDeviceSub(node.network)
}
function ogbNodeMarks(context2d,node,reach,scale,alpha){
const colors=ogv.colors
if(node.missing){
context2d.globalAlpha=alpha*0.55
context2d.fillStyle=colors.background
context2d.beginPath();context2d.arc(0,0,reach,0,Math.PI*2);context2d.fill()
context2d.globalAlpha=alpha
context2d.strokeStyle=colors.dim
context2d.lineWidth=1.2
context2d.setLineDash([3,3])
context2d.beginPath();context2d.arc(0,0,reach+2,0,Math.PI*2);context2d.stroke()
context2d.setLineDash([])
}
if(reach*scale<7)return
const offset=reach*0.74
if(node.flagged){
context2d.beginPath();context2d.arc(offset,-offset,4.2,0,Math.PI*2)
context2d.fillStyle=colors.danger;context2d.fill()
context2d.strokeStyle=colors.panel;context2d.lineWidth=1.4;context2d.stroke()
}
if(node.reference&&!node.missing){
const size=Math.max(4.6,Math.min(7,reach*0.3))
context2d.beginPath();context2d.arc(-offset,offset,size,0,Math.PI*2)
context2d.fillStyle=colors.panel;context2d.fill()
context2d.strokeStyle=colors.accent||colors.text;context2d.lineWidth=1;context2d.stroke()
context2d.lineWidth=1.1
const link=size*0.34
context2d.beginPath();context2d.ellipse(-offset-link*0.75,offset+link*0.3,link,link*0.62,-0.6,0,Math.PI*2);context2d.stroke()
context2d.beginPath();context2d.ellipse(-offset+link*0.75,offset-link*0.3,link,link*0.62,-0.6,0,Math.PI*2);context2d.stroke()
}
}
function ogbDrawRings(context2d,scale,quiet){
if(!ogb.open||!ogv.graph||(typeof ogl!=="undefined"&&ogl.mode!=="2d"))return
const rings=obcSubnetRings(ogv.shown.nodes,ogv.positions,(id)=>{const node=ogv.byId.get(id);return node?ogcReach(node):14})
if(!rings.length)return
const ink=ogv.colors["layer-network"]||ogv.colors.accent||ogv.colors.edge
const thin=1/Math.min(1,Math.max(0.3,scale))
context2d.save()
rings.forEach((ring)=>{
context2d.beginPath();context2d.arc(ring.x,ring.y,ring.radius,0,Math.PI*2)
context2d.globalAlpha=0.05*quiet;context2d.fillStyle=ink;context2d.fill()
context2d.globalAlpha=0.5*quiet;context2d.strokeStyle=ink;context2d.lineWidth=1.2*thin;context2d.setLineDash([7*thin,6*thin]);context2d.stroke()
context2d.setLineDash([])
if(scale>=0.35){
context2d.globalAlpha=0.85*quiet
context2d.font="600 "+Math.round(10.5*thin*10)/10+"px "+(ogv.mono||ogv.font)
context2d.textAlign="center";context2d.textBaseline="bottom"
context2d.fillStyle=ink
context2d.fillText(ring.label+"  "+oscPlural(ring.count,"device"),ring.x,ring.y-ring.radius-4*thin)
}
})
context2d.restore()
}
function ogbFlushPins(){
const open=ogb.open,context=ogv.context
if(!open||open.kind!=="saved"||open.gone||!context||!ogv.graph)return Promise.resolve(false)
if(ogbWriteReason())return Promise.resolve(false)
const patch=obcLayerDiff(open.layer,ogbCurrent())||{}
const pins=obcPinsFlat(ogv.pins)
if(!ogcPinsEqual(pins,ogv.savedPins)){patch.pins=pins;ogv.savedPins=pins}
if(!Object.keys(patch).length)return Promise.resolve(false)
if(patch.mode!==undefined)open.layer.view_mode=patch.mode
if(patch.category!==undefined)open.layer.category=patch.category
if(patch.filters!==undefined)open.layer.filters=patch.filters
if(patch.pins!==undefined)open.layer.pins=patch.pins
const summary=ogb.library?obcLayerOf(ogb.library,open.uid):null
if(summary){summary.mode=open.layer.view_mode==="3d"?"3d":"2d";summary.category=open.layer.category||"";const mark=ogv.dom&&ogv.dom.libraryBody?ogv.dom.libraryBody.querySelector('[data-layer-uid="'+open.uid+'"] .osb-mode'):null;if(mark)mark.textContent=obcModeMark(summary)}
return context.call("layer_save",[obcSavePayload(context.targetId,open.uid,patch)]).then(()=>true).catch((error)=>{
if(ogb.open===open)ogv.savedPins={}
ogbFail(error,"The layer could not be saved")
return false
})
}
function ogbRemoveSelected(){
const open=ogb.open
const refs=ogbRemovable()
if(!ogbSavePins()||!refs.length||ogb.busy)return Promise.resolve(false)
const reason=ogbWriteReason()
if(reason){ogbToast(reason,"error");return Promise.resolve(false)}
ogb.busy=true
return Promise.resolve(ogbFlushPins()).then(()=>{
const before={items:(open.layer.items||[]).slice(),pins:obcPinsFlat(ogv.pins),extra_links:(open.layer.extra_links||[]).map((link)=>Object.assign({},link))}
return ogbCall("reference_remove",{target_id:ogbTarget(),layer_uid:open.uid,refs}).then((answer)=>{
ogb.busy=false
const removed=answer&&Array.isArray(answer.removed)?answer.removed:[]
if(!removed.length){ogvSay("Nothing was removed");return false}
if(typeof ogs!=="undefined"){ogsClearPicks(false);ogs.history.push({kind:"reference",mode:"remove",label:"removal from the layer",layer_uid:open.uid,refs:removed,before})}
removed.forEach((ref)=>{delete ogv.pins[ref]})
ogv.savedPins=obcPinsFlat(ogv.pins)
ogvSay(oscPlural(removed.length,"item")+" taken off the layer. Ctrl+Z puts "+(removed.length===1?"it":"them")+" back.")
return ogbAfterChange()
})
}).catch((error)=>{ogb.busy=false;ogbFail(error,"The items could not be removed");return false})
}
function ogbAfterChange(){
ogbLoad()
if(ogbSavePins())ogv.savedPins=obcPinsFlat(ogv.pins)
return ogv.context?Promise.resolve(ogv.context.reload(true)).then(()=>true):Promise.resolve(true)
}
function ogbAdoptPins(pins){
const clean=obcPinsFlat(pins)
Object.keys(clean).forEach((ref)=>{ogv.pins[ref]=clean[ref].slice();ogv.savedPins[ref]=clean[ref].slice()})
}
function ogbHistory(entry,forward){
const reason=ogbWriteReason()
if(reason)throw new Error(reason)
if(entry.layer_uid!==obcLayerUidFor(ogb.open))throw new Error("Open the layer this step belongs to first.")
const target=ogbTarget()
const adding=(entry.mode==="add")===forward
if(entry.mode==="add"&&adding)return ogbCall("reference_add",entry.request).then((answer)=>{entry.refs=answer&&Array.isArray(answer.added)?answer.added:entry.refs;ogbAdoptPins(answer?answer.pins:null);ogbLoad();return true})
if(entry.mode==="remove"&&adding)return ogbCall("layer_save",{target_id:target,uid:entry.layer_uid,items:entry.before.items,pins:entry.before.pins,extra_links:entry.before.extra_links}).then(()=>{ogv.pins=Object.assign({},entry.before.pins);ogv.savedPins=Object.assign({},entry.before.pins);ogbLoad();return true})
return ogbCall("reference_remove",{target_id:target,layer_uid:entry.layer_uid,refs:entry.refs}).then(()=>{entry.refs.forEach((ref)=>{delete ogv.pins[ref];delete ogv.savedPins[ref]});ogbLoad();return true})
}
function ogbEscape(){
if(ogb.data&&ogb.data.drag){ogbRecordCancel();return true}
if(ogb.drag){ogbRowCancel();return true}
if(ogb.edit){ogbEditCancel();return true}
return false
}
function ogbDataLayer(){return obcLayerUidFor(ogb.open)}
function ogbRenderData(box){
const data=ogb.data
const search=ogvElement("div","pf-search osl-palette-search","",{role:"search"})
const input=ogvElement("input","","",{type:"text",placeholder:"Find a record...","aria-label":"Find a record of this target",autocomplete:"off",spellcheck:"false",maxlength:String(OBC_QUERY_MAX)})
input.value=data.query
search.append(osvIcon("search"),input)
data.list=ogvElement("div","osb-data","",{role:"list","aria-label":"Records of this target"})
data.box=box
input.addEventListener("input",()=>{data.query=input.value;clearTimeout(data.timer);data.timer=setTimeout(()=>ogbDataLoad(),OBC_SEARCH_DELAY)})
box.append(search,data.list,ogvElement("p","osl-palette-hint","Drag a record onto the graph to add it as a reference to the real record, never a copy. Drop it on an item to add it linked."))
ogbDataFill()
ogbDataLoad()
}
function ogbDataLoad(){
const data=ogb.data
if(!data||!ogv.context||!ogbHas("data_sources"))return Promise.resolve(false)
const token=++data.token
data.loading=!data.groups
if(data.loading)ogbDataFill()
return ogbCall("data_sources",obcDataRequest(ogbTarget(),ogbDataLayer(),{reveal:ogbReveal(),query:data.query})).then((answer)=>{
if(!ogb.data||token!==data.token)return false
const found=obcDataGroups(answer)
data.loading=false;data.error="";data.groups=found.groups;data.note=found.note
if(data.query.trim())found.groups.forEach((group)=>{if(group.records.length)data.opened.add(group.id)})
ogbDataFill()
return true
}).catch((error)=>{
if(!ogb.data||token!==data.token)return false
data.loading=false;data.error=oscErrorText(error,"The records could not be loaded.")
ogbDataFill()
return false
})
}
function ogbDataMore(id){
const data=ogb.data
const group=data&&data.groups?data.groups.find((item)=>item.id===id):null
if(!group||group.next===null)return
const token=data.token
ogbCall("data_sources",obcDataRequest(ogbTarget(),ogbDataLayer(),{reveal:ogbReveal(),query:data.query,kind:id,offset:group.next})).then((answer)=>{
if(!ogb.data||token!==data.token)return
const page=answer&&Array.isArray(answer.kinds)?answer.kinds.find((kind)=>kind&&kind.id===id):null
data.groups=data.groups.map((item)=>item.id===id?obcDataMerge(item,page||{next_offset:null}):item)
ogbDataFill(id)
}).catch((error)=>ogbFail(error,"More records could not be loaded"))
}
function ogbRecordOf(ref){
const data=ogb.data
if(!data||!data.groups)return null
for(let index=0;index<data.groups.length;index++){const found=data.groups[index].records.find((record)=>record.ref===ref);if(found)return found}
return null
}
function ogbDataFill(focusGroup){
const data=ogb.data
if(!data||!data.list||!document.contains(data.list))return
const list=data.list
const top=list.scrollTop
osvClear(list)
if(data.loading){list.appendChild(ogvElement("p","osl-palette-empty","Loading the records..."));return}
if(data.error){list.appendChild(ogvElement("p","osl-palette-empty",data.error,{role:"alert"}));return}
if(!data.groups)return
const reason=ogbWriteReason()
const filled=data.groups.filter((group)=>group.total>0)
if(!filled.length){list.appendChild(ogvElement("p","osl-palette-empty",data.query.trim()?"No record matches.":data.note||"This target has no records yet. Import a scan or add items to the profile."));return}
filled.forEach((group)=>{
const open=data.opened.has(group.id)
const section=ogvElement("div","osb-group"+(open?" is-open":""),"",{role:"listitem"})
const head=ogvElement("button","osb-group-head","",{type:"button","data-group":group.id,"aria-expanded":String(open)})
head.append(osvIcon(group.icon==="physical"?"phys-map":group.icon),ogvElement("span","osb-group-label",group.label),ogvElement("span","osb-group-count",String(group.total)),osvIcon(open?"arrow-up":"arrow-down"))
section.appendChild(head)
if(open){
const rows=ogvElement("div","osb-records")
group.records.forEach((record)=>{
const row=ogvElement("button","osb-record"+(record.onLayer?" is-placed":""),"",{type:"button","data-ref":record.ref,"aria-disabled":reason?"true":"false",title:reason||(record.onLayer?"Already on this layer. Drag it to place it again or to link it.":"Drag onto the graph, or press Enter to add it")})
const plate=ogvElement("span","osl-tile-plate osg-ink-"+oscType(record.type).id)
plate.appendChild(osvIcon("osint-"+oscType(record.type).icon))
const text=ogvElement("span","osb-record-text")
text.append(ogvElement("span","osb-record-label",record.label),ogvElement("span","osb-record-sub",record.sub))
row.append(plate,text)
if(record.onLayer)row.appendChild(osvIcon("check","osb-record-mark"))
rows.appendChild(row)
})
if(group.next!==null)rows.appendChild(osvButton("osb-data-more","Show more ("+(group.total-group.records.length)+")","",{"data-more-group":group.id}))
section.appendChild(rows)
}
list.appendChild(section)
})
list.scrollTop=top
if(focusGroup){const again=list.querySelector('[data-more-group="'+focusGroup+'"]')||list.querySelector('[data-group="'+focusGroup+'"]');if(again)try{again.focus()}catch(_){}}
}
function ogbDataClick(event){
const data=ogb.data
if(!data)return
const head=event.target.closest("[data-group]")
if(head){const id=head.dataset.group;if(data.opened.has(id))data.opened.delete(id);else data.opened.add(id);ogbDataFill(id);return}
const more=event.target.closest("[data-more-group]")
if(more){ogbDataMore(more.dataset.moreGroup);return}
const row=event.target.closest(".osb-record")
if(row&&event.detail===0)ogbDropRecord(ogbRecordOf(row.dataset.ref),null)
}
function ogbRecordDown(event){
const row=event.target.closest(".osb-record")
if(!row||event.button!==0||!ogb.data)return
ogb.data.drag={ref:row.dataset.ref,pointer:event.pointerId,startX:event.clientX,startY:event.clientY,moved:false,row}
try{row.setPointerCapture(event.pointerId)}catch(_){}
}
function ogbRecordMove(event){
const drag=ogb.data?ogb.data.drag:null
if(!drag||drag.pointer!==event.pointerId)return
if(!drag.moved&&Math.abs(event.clientX-drag.startX)+Math.abs(event.clientY-drag.startY)<OGB_DRAG_SLACK)return
const dom=ogv.dom
const record=ogbRecordOf(drag.ref)
if(!drag.moved){
if(ogbWriteReason()){ogbToast(ogbWriteReason(),"error");ogbRecordCancel();return}
if(!record){ogbRecordCancel();return}
drag.moved=true
osvClear(dom.ghost)
dom.ghost.append(osvIcon("osint-"+oscType(record.type).icon),ogvElement("span","",record.label))
dom.ghost.classList.remove("is-hidden")
dom.stage.classList.add("is-dropping")
}
const point=oglStagePoint(event)
dom.ghost.style.setProperty("--osg-ghost-x",String(Math.round(point[0])))
dom.ghost.style.setProperty("--osg-ghost-y",String(Math.round(point[1])))
const hit=ogv.graph&&ogv.shown.nodes.length&&ogl.mode==="2d"?ogvHit(point):{node:null}
const over=hit.node&&!hit.node.cluster&&!hit.node.missing&&hit.node.id!==drag.ref?hit.node.id:""
dom.ghost.classList.toggle("is-linking",!!over)
if(over!==ogv.hover){ogv.hover=over;ogv.labelsDirty=true;ogvQueue()}
}
function ogbRecordUp(event){
const drag=ogb.data?ogb.data.drag:null
if(!drag||drag.pointer!==event.pointerId)return
const moved=drag.moved
const point=moved?oglStagePoint(event):null
const record=ogbRecordOf(drag.ref)
ogbRecordCancel()
if(!moved){ogbDropRecord(record,null);return}
const under=document.elementFromPoint(event.clientX,event.clientY)
const dom=ogv.dom
if(under&&(dom.palette.contains(under)||dom.library.contains(under))){ogvSay("Drop the record on the graph");return}
ogbDropRecord(record,point)
}
function ogbRecordCancel(){
const data=ogb.data
const drag=data?data.drag:null
if(data)data.drag=null
if(!ogv.dom||!drag)return
try{drag.row.releasePointerCapture(drag.pointer)}catch(_){}
ogv.dom.ghost.classList.add("is-hidden")
ogv.dom.stage.classList.remove("is-dropping")
if(ogv.hover){ogv.hover="";ogv.labelsDirty=true;ogvQueue()}
}
function ogbDropRecord(record,point){
if(!record||ogb.busy)return Promise.resolve(false)
const reason=ogbWriteReason()
if(reason){ogbToast(reason,"error");return Promise.resolve(false)}
if(!ogv.graph&&!ogb.open)return Promise.resolve(false)
if(typeof ogl!=="undefined"&&ogl.mode!=="2d"){ogbToast("Switch to 2D to add records","info");return Promise.resolve(false)}
const spot=point||[ogv.size.width/2+(ogbInset()?ogbInset()/2:0),ogv.size.height/2]
const hit=point&&ogv.shown.nodes.length?ogvHit(spot):null
const plan=obcDropPlan(record,hit,ogbDataLayer())
if(!plan)return Promise.resolve(false)
const world=ogcToWorld(ogv.view,spot[0],spot[1])
const ask=plan.ask&&typeof appConfirm==="function"?appConfirm("Add "+record.label+" with its "+oscPlural(plan.children,"port")+"?",{okLabel:"With its ports",extraLabel:"Host only",cancelLabel:"Cancel"}):Promise.resolve("extra")
return Promise.resolve(ask).then((choice)=>{
if(choice===false)return false
const request=obcAddRequest(ogbTarget(),plan,world,choice===true,ogbReveal())
ogb.busy=true
return Promise.resolve(ogbSavePins()?ogbFlushPins():ogvFlushPins()).then(()=>ogbCall("reference_add",request)).then((answer)=>{
ogb.busy=false
const added=answer&&Array.isArray(answer.added)?answer.added:[]
ogbAdoptPins(answer?answer.pins:null)
if(added.length&&typeof ogs!=="undefined")ogs.history.push({kind:"reference",mode:"add",label:"reference to "+record.label,layer_uid:plan.layer_uid,refs:added,request})
const text=obcAddedText(answer,record.label)+(plan.link_to&&answer&&answer.link?" ("+plan.relationLabel+")":"")
ogvSay(text)
ogbToast(text,"success")
ogbDataLoad()
return ogbAfterChange()
}).catch((error)=>{ogb.busy=false;ogbFail(error,"The record could not be added");return false})
})
}
const LoyaOsintLibrary={state:ogb,open:ogbOpen,load:ogbLoad,goFolder:ogbGoFolder,setCollapsed:ogbSetCollapsed,newFolder:ogbNewFolder,newLayer:ogbNewLayer,drop:ogbDropRecord,removeSelected:ogbRemoveSelected,inset:ogbInset}
if(typeof window!=="undefined")window.LoyaOsintLibrary=LoyaOsintLibrary
