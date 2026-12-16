const DashLayouts=(()=>{
const SPANS={"0.25x1":[4,4],"0.25x1.5":[4,6],"0.25x2":[4,8],"1x0.5":[8,4],"1x1":[8,8],"1x1.5":[8,12],"1x2":[8,16],"1x3":[8,24],"0.75x1":[12,8],"0.75x1.5":[12,12],"0.75x2":[12,16],"2x0.5":[16,4],"2x1":[16,8],"2x1.5":[16,12],"2x2":[16,16],"full":[16,24]}
const PREVIEW_ROWS=56
let info={active:"",custom:false,layouts:[],deleted:[],edited:0,new:[]}
function err(error,fallback){return error&&error.message?error.message:fallback}
function place(cards){
const heights=new Array(16).fill(0)
const out=[]
let cursorRow=0,cursorCol=0
cards.forEach((card)=>{
const size=SPANS[card.size]||SPANS["1x1"]
let row=cursorRow,col=cursorCol,found=false
while(!found){
if(col+size[0]>16){col=0;row++;continue}
let free=true
for(let index=col;index<col+size[0];index++)if(heights[index]>row){free=false;break}
if(free)found=true
else col++
}
for(let index=col;index<col+size[0];index++)heights[index]=row+size[1]
out.push({col,row,width:size[0],height:size[1],widget:card.widget})
cursorRow=row;cursorCol=col+size[0]
})
return out
}
function preview(cards){
const boxes=place(cards||[]).filter((box)=>box.row<PREVIEW_ROWS)
const cells=boxes.map((box)=>`<span class="dash-lay-cell" style="grid-column:${box.col+1}/span ${box.width};grid-row:${box.row+1}/span ${Math.min(box.height,PREVIEW_ROWS-box.row)}"></span>`).join("")
return `<span class="dash-lay-preview" aria-hidden="true">${cells}</span>`
}
function currentName(){
const found=info.layouts.find((layout)=>layout.key===info.active)
return found?found.name:"Custom"
}
function syncButton(){
const label=document.getElementById("dashLayoutName")
if(!label)return
label.textContent=currentName()
const found=info.layouts.find((layout)=>layout.key===info.active)
label.classList.toggle("edited",!!(found&&found.edited))
const button=document.getElementById("dashLayoutsBtn")
if(button)button.title="Layouts. In use: "+currentName()+(found&&found.edited?" (edited)":"")
}
function take(result){
if(result&&result.listing)info=result.listing
else if(result&&Array.isArray(result.layouts))info=result
syncButton()
return result
}
function load(){
return bridgeCall("dashboard.layouts").then(take).catch(()=>null)
}
function banner(list){
const box=document.getElementById("dashNewLayouts")
if(!box)return
const items=Array.isArray(list)?list.filter((item)=>item&&typeof item.name==="string"):[]
box.textContent=""
if(!items.length){box.classList.add("hidden");return}
box.classList.remove("hidden")
const icon=document.createElement("i")
icon.className="icon icon-layout-grid"
icon.setAttribute("aria-hidden","true")
const text=document.createElement("span")
text.className="arch-dash-text"
text.textContent="New layouts are available: "+items.map((item)=>item.name).join(", ")+". Your dashboard stays as it is until you pick one."
box.append(icon,text,dashNewCardsButton("Dismiss",false,dismiss),dashNewCardsButton("See layouts",true,()=>{open()}))
}
function dismiss(){
if(dashState.stats)dashState.stats.new_layouts=[]
banner([])
return bridgeCall("dashboard.layouts_dismiss_new",[]).then(take).catch(()=>null)
}
function applied(result,message){
take(result)
dashApplyCards(result.cards)
dashRefresh(true)
if(message)showStatusIsland(message)
}
function apply(key){
return bridgeCall("dashboard.layout_apply",[key]).then((result)=>{
closeModal(true)
applied(result,result.kept?"Layout applied. Your previous dashboard was saved as \""+result.kept+"\"":"Layout applied")
}).catch((error)=>showToast(err(error,"Could not apply the layout"),"error"))
}
function askName(title,value,okLabel){
return new Promise((resolve)=>{
const pop=document.createElement("div")
pop.className="dash-popover glass-panel dash-name-popover"
pop.innerHTML=`<div class="dash-popover-title">${dashEsc(title)}</div><input type="text" id="dashNameInput" class="dash-name-input" maxlength="60" placeholder="Layout name" aria-label="Layout name"><div class="dash-popover-error hidden" id="dashNameErr">Name is required.</div><div class="dash-popover-actions"><button type="button" id="dashNameCancel">Cancel</button><button type="button" class="dash-popover-confirm" id="dashNameOk">${dashEsc(okLabel)}</button></div>`
let done=false
function finish(result){if(done)return;done=true;closeModal(true);resolve(result)}
openModal(pop,{onBeforeClose:()=>{if(!done){done=true;resolve(null)}return true}})
const input=pop.querySelector("#dashNameInput")
input.value=value||""
input.focus()
input.select()
function submit(){
const name=input.value.trim().replace(/\s+/g," ")
if(!name){pop.querySelector("#dashNameErr").classList.remove("hidden");return}
finish(name)
}
pop.querySelector("#dashNameCancel").addEventListener("click",()=>finish(null))
pop.querySelector("#dashNameOk").addEventListener("click",submit)
input.addEventListener("keydown",(event)=>{if(event.key==="Enter")submit()})
})
}
function saveAs(){
return askName("Save as a new layout","","Save").then((name)=>{
if(!name)return open()
if(info.layouts.some((layout)=>layout.source==="user"&&layout.name.toLowerCase()===name.toLowerCase())){
return appConfirm("A layout named \""+name+"\" exists. Replace it with the current dashboard?",{okLabel:"Replace",danger:true}).then((ok)=>ok?store(name):open())
}
return store(name)
})
}
function store(name){
return bridgeCall("dashboard.layout_save_as",[name]).then((result)=>{applied(result,"Layout saved");return open()}).catch((error)=>{showToast(err(error,"Save failed"),"error");return open()})
}
function rename(layout){
return askName("Rename layout",layout.name,"Rename").then((name)=>{
if(!name||name===layout.name)return open()
return bridgeCall("dashboard.layout_rename",[layout.key,name]).then(take).catch((error)=>showToast(err(error,"Rename failed"),"error")).then(()=>open())
})
}
function remove(layout){
const text=layout.source==="default"?"Delete the layout \""+layout.name+"\"? It ships with LOYA NG, so you can bring it back later from Deleted layouts. An update will not add it again.":"Delete your layout \""+layout.name+"\"? This cannot be undone."
return appConfirm(text,{okLabel:"Delete",danger:true}).then((ok)=>{
if(!ok)return null
return bridgeCall("dashboard.layout_delete",[layout.key]).then((result)=>{take(result);draw()}).catch((error)=>showToast(err(error,"Delete failed"),"error"))
})
}
function reset(layout){
const active=layout.key===info.active
return appConfirm("Reset \""+layout.name+"\" to the version that ships with LOYA NG? Your changes to this layout are removed."+(active?" It is in use, so the dashboard changes now.":""),{okLabel:"Reset",danger:true}).then((ok)=>{
if(!ok)return null
return bridgeCall("dashboard.layout_reset",[layout.key]).then((result)=>{applied(result,"Layout reset");draw()}).catch((error)=>showToast(err(error,"Reset failed"),"error"))
})
}
function resetAll(){
return appConfirm("Reset every layout that ships with LOYA NG? Edited ones go back to the shipped version and deleted ones come back. Layouts you made yourself are kept.",{okLabel:"Reset all",danger:true}).then((ok)=>{
if(!ok)return null
return bridgeCall("dashboard.layouts_reset_all",[]).then((result)=>{applied(result,"Layouts reset");draw()}).catch((error)=>showToast(err(error,"Reset failed"),"error"))
})
}
function restore(id){
return bridgeCall("dashboard.layout_restore",[id]).then((result)=>{take(result);draw()}).catch((error)=>showToast(err(error,"Could not bring the layout back"),"error"))
}
function tile(layout){
const active=layout.key===info.active
const pills=[active?'<span class="dash-pill run">In use</span>':"",layout.new?'<span class="dash-pill ok">New</span>':"",layout.edited?'<span class="dash-pill warn" title="You changed this layout. Updates leave it alone.">Edited</span>':"",layout.update?'<span class="dash-pill" title="A newer shipped version exists. Reset the layout to get it.">Update ready</span>':""].join("")
const tools=`<button type="button" class="dash-lay-tool" data-lay-act="rename" title="Rename" aria-label="Rename ${dashEsc(layout.name)}">${dashIcon("edit")}</button>${layout.source==="default"&&layout.edited?`<button type="button" class="dash-lay-tool" data-lay-act="reset" title="Reset to the shipped version" aria-label="Reset ${dashEsc(layout.name)}">${dashIcon("restore")}</button>`:""}<button type="button" class="dash-lay-tool danger" data-lay-act="delete" title="Delete" aria-label="Delete ${dashEsc(layout.name)}">${dashIcon("trash")}</button>`
return `<div class="dash-lay-tile${active?" active":""}" data-key="${dashEsc(layout.key)}"><button type="button" class="dash-lay-apply" data-lay-act="apply" aria-label="Use the layout ${dashEsc(layout.name)}, ${layout.count} cards${active?", in use":""}">${preview(layout.cards)}<span class="dash-lay-text"><span class="dash-lay-name">${dashEsc(layout.name)}</span><span class="dash-lay-desc">${dashEsc(layout.description||(layout.source==="user"?"Your layout":""))}</span></span></button><div class="dash-lay-meta"><span class="dash-lay-pills">${pills}<span class="dash-foot-note">${dashEsc(dashPlural(layout.count,"card"))}</span></span><span class="dash-lay-tools">${tools}</span></div></div>`
}
function html(){
const shippedTiles=info.layouts.filter((layout)=>layout.source==="default").map(tile).join("")
const ownTiles=info.layouts.filter((layout)=>layout.source==="user").map(tile).join("")
const custom=info.custom?`<div class="dash-lay-note">${dashIcon("info")}<span>The dashboard you see is not saved as a layout yet. Picking another layout keeps a copy of it under "My dashboard".</span></div>`:""
const deleted=info.deleted.length?`<div class="dash-lay-section"><div class="dash-popover-title">Deleted layouts</div><div class="dash-lay-deleted">${info.deleted.map((layout)=>`<span class="dash-lay-gone"><span class="dash-lay-gone-name">${dashEsc(layout.name)}</span><button type="button" class="dash-link-btn" data-lay-act="restore" data-id="${dashEsc(layout.id)}">${dashIcon("restore")}<span>Bring back</span></button></span>`).join("")}</div></div>`:""
const canReset=info.edited>0||info.deleted.length>0
return `<div class="dash-lay-head"><div class="dash-lay-titles"><h2 class="dash-lay-title" id="dashLayTitle">Layouts</h2><p class="dash-lay-sub">Pick a layout to use it. Changes you make in Edit Layout are saved to the layout in use, and updates never overwrite them.</p></div><button type="button" class="dash-detail-close" data-lay-act="close" title="Close (Esc)" aria-label="Close">${dashIcon("close")}</button></div>${custom}<div class="dash-lay-section"><div class="dash-popover-title">Shipped with LOYA NG</div><div class="dash-lay-grid">${shippedTiles||'<div class="dash-lay-empty">Every shipped layout is deleted. Bring one back below.</div>'}</div></div><div class="dash-lay-section"><div class="dash-popover-title">Your layouts</div><div class="dash-lay-grid">${ownTiles}<button type="button" class="dash-lay-new" data-lay-act="save-as">${dashIcon("add")}<span>Save the current dashboard as a new layout</span></button></div></div>${deleted}<div class="dash-lay-foot"><span class="dash-foot-note">${canReset?"Reset brings back the shipped versions. Your own layouts are kept.":"Every shipped layout is at its shipped version."}</span><button type="button" class="dash-btn-full" data-lay-act="reset-all"${canReset?"":" disabled"}>${dashIcon("restore")}<span>Reset all to default</span></button></div>`
}
function panel(){return document.getElementById("dashLayoutsPanel")}
function draw(focusKey){
const box=panel()
if(!box)return
const scroll=box.scrollTop
box.innerHTML=html()
box.scrollTop=scroll
const wanted=focusKey?box.querySelector(`.dash-lay-tile[data-key="${CSS.escape(focusKey)}"] .dash-lay-apply`):null
;(wanted||box.querySelector(".dash-lay-tile.active .dash-lay-apply")||box.querySelector("button")).focus()
}
function onClick(event){
const control=event.target.closest("[data-lay-act]")
if(!control)return
const act=control.dataset.layAct
const holder=control.closest(".dash-lay-tile")
const layout=holder?info.layouts.find((item)=>item.key===holder.dataset.key):null
if(act==="close")return closeModal(true)
if(act==="save-as")return saveAs()
if(act==="reset-all")return resetAll()
if(act==="restore")return restore(control.dataset.id)
if(!layout)return undefined
if(act==="apply")return layout.key===info.active?closeModal(true):apply(layout.key)
if(act==="rename")return rename(layout)
if(act==="reset")return reset(layout)
if(act==="delete")return remove(layout)
return undefined
}
function onKey(event){
if(event.key!=="Tab"||document.querySelector(".confirm-overlay"))return
confirmTrapKey(event,panel(),()=>{})
}
function open(){
return bridgeCall("dashboard.layouts").then((listing)=>{
take(listing)
const box=document.createElement("div")
box.id="dashLayoutsPanel"
box.className="dash-popover glass-panel dash-layouts-panel"
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-labelledby","dashLayTitle")
box.addEventListener("click",onClick)
box.addEventListener("keydown",onKey)
openModal(box)
draw()
if((info.new||[]).length)dismiss()
}).catch((error)=>showToast(err(error,"Could not list layouts"),"error"))
}
return {open,load,banner,dismiss,take,place,preview,currentName,info:()=>info}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=DashLayouts
