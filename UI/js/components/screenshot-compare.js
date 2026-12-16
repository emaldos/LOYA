const LoyaScreenshotCompare=(()=>{
const GRID_SIZES=[8,16,32]
const UID_PATTERN=/^[A-Za-z0-9_.:-]{1,80}$/
function element(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text)
Object.keys(attributes||{}).forEach((name)=>{if(attributes[name]!==undefined&&attributes[name]!==null)node.setAttribute(name,String(attributes[name]))})
return node
}
function scCleanCompare(raw){
const value=raw&&typeof raw==="object"&&!Array.isArray(raw)?raw:{}
const grid=Math.floor(Number(value.grid))
if(GRID_SIZES.indexOf(grid)<0)return null
const currentUid=String(value.current_uid||""),previousUid=String(value.previous_uid||"")
if(!UID_PATTERN.test(currentUid)||!UID_PATTERN.test(previousUid))return null
const total=grid*grid
const cells=Array.from(new Set((Array.isArray(value.cells)?value.cells:[]).filter((cell)=>Number.isInteger(cell)&&cell>=0&&cell<total))).sort((left,right)=>left-right)
const ratio=Math.max(0,Math.min(1,Number(value.ratio)||0))
return {grid,currentUid,previousUid,cells,ratio}
}
function scPercent(ratio){return Math.round(ratio*100)+"% of the page changed"}
function scSafeImage(dataUrl){return typeof dataUrl==="string"&&/^data:image\/(png|jpeg|gif|webp|bmp);base64,[A-Za-z0-9+/=]+$/.test(dataUrl)?dataUrl:""}
function call(method,args){return typeof bridgeCall==="function"?Promise.resolve(bridgeCall(method,args||[])):Promise.reject(new Error("bridge missing"))}
function overlay(compare,highlight){
const layer=element("div","sc-grid sc-grid-"+compare.grid,"",{"aria-hidden":"true"})
const changed=new Set(compare.cells)
for(let index=0;index<compare.grid*compare.grid;index++)layer.appendChild(element("span",highlight&&changed.has(index)?"sc-cell is-changed":"sc-cell"))
return layer
}
function figure(label,uid,compare,highlight){
const box=element("figure","sc-figure")
box.appendChild(element("figcaption","sc-caption",label))
const frame=element("div","sc-frame")
const image=element("img","sc-image","",{alt:label+" screenshot"})
frame.appendChild(image)
frame.appendChild(overlay(compare,highlight))
box.appendChild(frame)
const status=element("p","sc-status","Loading")
box.appendChild(status)
call("evidence.image_data",[uid]).then((dataUrl)=>{
const safe=scSafeImage(dataUrl)
if(!safe){status.textContent="The screenshot is no longer in evidence.";frame.classList.add("is-empty");return}
image.src=safe
status.textContent=""
status.classList.add("is-hidden")
}).catch(()=>{status.textContent="The screenshot could not be loaded.";frame.classList.add("is-empty")})
return box
}
function build(compare){
const view=element("div","sc-view")
view.appendChild(element("p","sc-summary",scPercent(compare.ratio)+", "+compare.cells.length+" of "+compare.grid*compare.grid+" cells"))
const pair=element("div","sc-pair")
pair.appendChild(figure("Before",compare.previousUid,compare,false))
pair.appendChild(figure("After",compare.currentUid,compare,true))
view.appendChild(pair)
return view
}
function attach(side,holder,raw){
const compare=scCleanCompare(raw)
if(!compare||!side||!holder)return null
const button=element("button","sc-toggle","Compare",{type:"button","aria-expanded":"false",title:"Show the two screenshots side by side"})
let view=null
button.addEventListener("click",(event)=>{
event.preventDefault()
event.stopPropagation()
if(view){view.remove();view=null;button.setAttribute("aria-expanded","false");return}
view=build(compare)
holder.appendChild(view)
button.setAttribute("aria-expanded","true")
})
side.appendChild(button)
return button
}
return {scCleanCompare,scPercent,scSafeImage,attach,build}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaScreenshotCompare
