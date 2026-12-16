const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const {FakeElement,makeDocument,settle}=require("./fake_dom.js")
const B=require("../../UI/js/components/background.js")
Object.assign(global,B)
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const page=makeDocument()
function add(tag,id,parent){const node=new FakeElement(tag);node.setAttribute("id",id);(parent||page.body).appendChild(node);return node}
const grid=add("div","setBackgroundGrid")
const intensity=add("input","setBackgroundIntensity")
const speed=add("input","setBackgroundSpeed")
const pointer=add("input","setBackgroundPointer")
const intensityValue=add("span","setBackgroundIntensityValue")
const speedValue=add("span","setBackgroundSpeedValue")
const statusLine=add("p","setBackgroundStatus")
const realCreate=page.createElement
page.createElement=(tag)=>{const node=realCreate(tag);if(tag==="canvas")node.getContext=()=>null;return node}
const calls=[]
const toasts=[]
const applied=[]
const previews=[]
let stored={style:"calm",intensity:60,speed:50,pointer:true}
let failSave=false
const changeListeners=[]
global.document=page
global.window={backgroundEngine:{apply:(value)=>{applied.push(Object.assign({},value))},status:()=>({style:(applied[applied.length-1]||stored).style,state:"running",reason:"",level:0,settings:stored}),palette:()=>B.backgroundPalette(()=>""),setPreview:(canvas,style)=>previews.push("on:"+style),clearPreview:()=>previews.push("off"),onChange:(listener)=>changeListeners.push(listener)},getComputedStyle:()=>({getPropertyValue:()=>""})}
global.bridgeCall=(name,args)=>{
calls.push(name)
if(name==="theme.background")return Promise.resolve(Object.assign({styles:B.BACKGROUND_STYLES},stored))
if(name==="theme.set_background"){
if(failSave)return Promise.reject(new Error("disk is read only"))
stored=Object.assign({},args[0])
return Promise.resolve(Object.assign({styles:B.BACKGROUND_STYLES},stored))
}
return Promise.reject(new Error("unexpected "+name))
}
global.showToast=(message,kind)=>toasts.push(kind+":"+message)
const S=require("../../UI/js/components/background-settings.js")
const cells=()=>grid.querySelectorAll(".set-background-cell")
const active=()=>cells().filter((cell)=>cell.classList.contains("active")).map((cell)=>cell.getAttribute("data-style")).join(",")
async function main(){
stored={style:"grid",intensity:40,speed:70,pointer:false}
await S.backgroundSettingsLoad()
check("one thumbnail per style, in order",cells().map((cell)=>cell.getAttribute("data-style")).join(",")===B.BACKGROUND_STYLES.join(","))
check("every thumbnail has a label and a canvas",cells().every((cell)=>cell.querySelector(".set-background-thumb")&&cell.textContent===S.BACKGROUND_SETTINGS_LABELS[cell.getAttribute("data-style")]&&cell.getAttribute("role")==="radio"))
check("the saved background is shown",active()==="grid"&&intensity.value==="40"&&speed.value==="70"&&pointer.checked===false&&intensityValue.textContent==="40"&&speedValue.textContent==="70")
check("the checked state is announced",cells().filter((cell)=>cell.getAttribute("aria-checked")==="true").length===1)
check("the status line shows the engine state",statusLine.textContent==="Running.")
check("loading reads the setting once",calls.join(",")==="theme.background")
await S.backgroundSettingsLoad()
check("loading twice does not duplicate the thumbnails",cells().length===B.BACKGROUND_STYLES.length)
calls.length=0
cells().find((cell)=>cell.getAttribute("data-style")==="aurora").click()
await settle()
check("a click applies at once and saves once",active()==="aurora"&&applied[applied.length-1].style==="aurora"&&calls.join(",")==="theme.set_background"&&stored.style==="aurora"&&stored.intensity===40)
calls.length=0
applied.length=0
;[45,50,55,60,65].forEach((value)=>{intensity.value=String(value);intensity.dispatch("input")})
await settle()
check("dragging the slider previews live without the bridge",calls.length===0&&applied.length===5&&applied[4].intensity===65&&intensityValue.textContent==="65"&&stored.intensity===40)
intensity.dispatch("change")
await settle()
check("releasing the slider saves once",calls.join(",")==="theme.set_background"&&stored.intensity===65)
calls.length=0
speed.value="0"
speed.dispatch("input")
speed.dispatch("change")
await settle()
check("speed saves the same way",calls.join(",")==="theme.set_background"&&stored.speed===0&&speedValue.textContent==="0")
pointer.checked=true
pointer.dispatch("change")
await settle()
check("the pointer switch saves",stored.pointer===true)
failSave=true
const before=JSON.stringify(stored)
cells().find((cell)=>cell.getAttribute("data-style")==="matrix").click()
await settle()
await settle()
check("a failed save goes back to the saved look and tells the user",active()==="aurora"&&applied[applied.length-1].style==="aurora"&&toasts.length===1&&/read only/.test(toasts[0])&&JSON.stringify(stored)===before)
failSave=false
const gridCell=cells().find((cell)=>cell.getAttribute("data-style")==="grid")
gridCell.dispatch("pointerenter")
gridCell.dispatch("pointerleave")
check("only the hovered thumbnail animates",previews.join(",")==="on:grid,off")
check("the box listens for engine changes once",changeListeners.length===1)
const html=read("UI","pages","settings.html")
const box=html.slice(html.indexOf('id="setBackgroundBox"'),html.indexOf("Accent Color"))
check("the Background box sits in Appearance between Motion and Accent Color",html.indexOf('id="setMotionSelect"')<html.indexOf('id="setBackgroundBox"')&&html.indexOf('id="setBackgroundBox"')<html.indexOf("Accent Color")&&html.indexOf('data-tab-panel="appearance"')<html.indexOf('id="setBackgroundBox"'))
check("the box has the grid, both sliders, the pointer switch and a status line",["setBackgroundGrid","setBackgroundIntensity","setBackgroundSpeed","setBackgroundPointer","setBackgroundStatus"].every((id)=>box.indexOf('id="'+id+'"')>0)&&(box.match(/type="range"/g)||[]).length===2&&/min="0" max="100"/.test(box)&&/React to the pointer/.test(box))
check("no inline style or script in the box",!/style=|<script|<style/.test(box))
const settings=read("UI","js","pages","settings.js")
check("the settings page loads and binds the box",/backgroundSettingsLoad\(\)/.test(settings)&&/backgroundSettingsBind\(\)/.test(settings))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
