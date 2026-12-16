const BACKGROUND_SETTINGS_LABELS={calm:"Calm",aurora:"Aurora",constellation:"Constellation",grid:"Grid horizon",matrix:"Matrix rain",noise:"Noise gradient",none:"None"}
const BACKGROUND_SETTINGS_HINTS={calm:"The classic look: two soft glows that never move",aurora:"Slow ribbons of the accent colors",constellation:"Linked dots that drift and can reach for the pointer",grid:"A perspective grid that drifts to a glowing horizon",matrix:"Thin faint columns of falling characters",noise:"A soft gradient with still film grain",none:"A flat color, nothing is drawn"}
const backgroundSettingsState={value:{style:"calm",intensity:60,speed:50,pointer:true},saved:{style:"calm",intensity:60,speed:50,pointer:true},bound:false,listening:false}
function backgroundSettingsEngine(){
return typeof window!=="undefined"&&window.backgroundEngine?window.backgroundEngine:null
}
function backgroundSettingsPalette(){
const engine=backgroundSettingsEngine()
if(engine)return engine.palette()
const computed=window.getComputedStyle(document.documentElement)
return backgroundPalette((name)=>computed.getPropertyValue(name))
}
function backgroundSettingsPaintThumbnails(){
const grid=document.getElementById("setBackgroundGrid")
if(!grid)return
const palette=backgroundSettingsPalette()
grid.querySelectorAll(".set-background-thumb").forEach((canvas)=>backgroundPaintThumbnail(canvas,canvas.getAttribute("data-style"),palette,document))
}
function backgroundSettingsShowStatus(){
const line=document.getElementById("setBackgroundStatus")
const engine=backgroundSettingsEngine()
if(line)line.textContent=engine?backgroundStatusText(engine.status()):""
}
function backgroundSettingsShow(value){
const state=backgroundNormalize(value)
backgroundSettingsState.value=state
const grid=document.getElementById("setBackgroundGrid")
if(grid)grid.querySelectorAll(".set-background-cell").forEach((cell)=>{
const active=cell.getAttribute("data-style")===state.style
cell.classList.toggle("active",active)
cell.setAttribute("aria-checked",active?"true":"false")
})
const intensity=document.getElementById("setBackgroundIntensity")
const speed=document.getElementById("setBackgroundSpeed")
const pointer=document.getElementById("setBackgroundPointer")
if(intensity)intensity.value=String(state.intensity)
if(speed)speed.value=String(state.speed)
if(pointer)pointer.checked=state.pointer
const intensityValue=document.getElementById("setBackgroundIntensityValue")
const speedValue=document.getElementById("setBackgroundSpeedValue")
if(intensityValue)intensityValue.textContent=String(state.intensity)
if(speedValue)speedValue.textContent=String(state.speed)
backgroundSettingsShowStatus()
return state
}
function backgroundSettingsPreview(change){
const value=backgroundNormalize(Object.assign({},backgroundSettingsState.value,change||{}))
const engine=backgroundSettingsEngine()
if(engine)engine.apply(value)
return backgroundSettingsShow(value)
}
function backgroundSettingsSave(change){
const value=backgroundSettingsPreview(change)
return bridgeCall("theme.set_background",[value]).then((saved)=>{
backgroundSettingsState.saved=backgroundNormalize(saved)
return backgroundSettingsState.saved
}).catch((error)=>{
backgroundSettingsPreview(backgroundSettingsState.saved)
if(typeof showToast==="function")showToast(error&&error.message?error.message:"Failed to save the background","error")
return backgroundSettingsState.saved
})
}
function backgroundSettingsRender(){
const grid=document.getElementById("setBackgroundGrid")
if(!grid||grid.querySelector(".set-background-cell"))return
BACKGROUND_STYLES.forEach((style)=>{
const cell=document.createElement("button")
cell.type="button"
cell.className="set-background-cell"
cell.setAttribute("role","radio")
cell.setAttribute("data-style",style)
cell.setAttribute("aria-checked","false")
cell.title=BACKGROUND_SETTINGS_HINTS[style]
const canvas=document.createElement("canvas")
canvas.className="set-background-thumb"
canvas.width=320
canvas.height=180
canvas.setAttribute("data-style",style)
canvas.setAttribute("aria-hidden","true")
const label=document.createElement("span")
label.textContent=BACKGROUND_SETTINGS_LABELS[style]
cell.appendChild(canvas)
cell.appendChild(label)
cell.addEventListener("click",()=>backgroundSettingsSave({style:style}))
cell.addEventListener("pointerenter",()=>{const engine=backgroundSettingsEngine();if(engine)engine.setPreview(canvas,style)})
cell.addEventListener("pointerleave",()=>{const engine=backgroundSettingsEngine();if(engine)engine.clearPreview()})
grid.appendChild(cell)
})
}
function backgroundSettingsBind(){
if(backgroundSettingsState.bound)return
const intensity=document.getElementById("setBackgroundIntensity")
const speed=document.getElementById("setBackgroundSpeed")
const pointer=document.getElementById("setBackgroundPointer")
if(!intensity||!speed||!pointer)return
backgroundSettingsState.bound=true
backgroundSettingsRender()
intensity.addEventListener("input",()=>backgroundSettingsPreview({intensity:Number(intensity.value)}))
intensity.addEventListener("change",()=>backgroundSettingsSave({intensity:Number(intensity.value)}))
speed.addEventListener("input",()=>backgroundSettingsPreview({speed:Number(speed.value)}))
speed.addEventListener("change",()=>backgroundSettingsSave({speed:Number(speed.value)}))
pointer.addEventListener("change",()=>backgroundSettingsSave({pointer:pointer.checked===true}))
const engine=backgroundSettingsEngine()
if(engine&&!backgroundSettingsState.listening){
backgroundSettingsState.listening=true
engine.onChange(()=>{backgroundSettingsShowStatus();if(document.getElementById("setBackgroundGrid")&&document.getElementById("setBackgroundGrid").offsetParent!==null)backgroundSettingsPaintThumbnails()})
}
}
function backgroundSettingsLoad(){
backgroundSettingsBind()
const engine=backgroundSettingsEngine()
const fallback=engine?engine.status().settings:backgroundSettingsState.value
return bridgeCall("theme.background").catch(()=>fallback).then((saved)=>{
backgroundSettingsState.saved=backgroundNormalize(saved)
backgroundSettingsShow(backgroundSettingsState.saved)
backgroundSettingsPaintThumbnails()
return backgroundSettingsState.saved
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={BACKGROUND_SETTINGS_LABELS,BACKGROUND_SETTINGS_HINTS,backgroundSettingsState,backgroundSettingsShow,backgroundSettingsPreview,backgroundSettingsSave,backgroundSettingsRender,backgroundSettingsBind,backgroundSettingsLoad,backgroundSettingsPaintThumbnails}
