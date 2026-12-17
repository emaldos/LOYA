const APPEARANCE_PRESET_THEMES={dark:{"--bg":"#05060a","--text":"#eaf6ff","--text-dim":"#9fb3c8","--glass-bg":"rgba(255,255,255,0.06)"},light:{"--bg":"#e8edf6","--text":"#12172a","--text-dim":"#4f596a","--glass-bg":"rgba(255,255,255,0.66)"},royal:{"--bg":"#0a0805","--text":"#f7f1e3","--text-dim":"#b8ac8e","--glass-bg":"rgba(255,223,158,0.05)"}}
const APPEARANCE_PRESET_LABELS={theme:{dark:"Dark",light:"Light",royal:"Royal",system:"Match System"},style:{glass:"Glass",classic:"Classic"},motion:{system:"Follow system",reduce:"Reduce",full:"Full"},background:{calm:"Calm",aurora:"Aurora",constellation:"Constellation",grid:"Grid horizon",matrix:"Matrix rain",noise:"Noise gradient",none:"None"}}
const APPEARANCE_PRESETS=[
{id:"midnight-ops",name:"Midnight Ops",hint:"Dark glass with a slow constellation for long nights on an engagement",theme:"dark",style:"glass",accent:{a:"#3b82f6",b:"#a855f7"},background:{style:"constellation",intensity:55,speed:40,pointer:true},motion:"full"},
{id:"daylight-report",name:"Daylight Report",hint:"Light and flat with nothing moving, made for writing and screen sharing",theme:"light",style:"classic",accent:{a:"#6366f1",b:"#8b5cf6"},background:{style:"none",intensity:40,speed:50,pointer:false},motion:"system"},
{id:"royal-focus",name:"Royal Focus",hint:"Gold and silver on glass over a still noise gradient",theme:"royal",style:"glass",accent:{a:"#d4af37",b:"#c0c0c0"},background:{style:"noise",intensity:50,speed:30,pointer:false},motion:"full"},
{id:"kali-calm",name:"Kali Calm",hint:"Dark teal with the calm background and reduced motion, light on any desktop",theme:"dark",style:"glass",accent:{a:"#14b8a6",b:"#06b6d4"},background:{style:"calm",intensity:60,speed:50,pointer:false},motion:"reduce"},
{id:"aurora-night",name:"Aurora Night",hint:"Dark glass under slow indigo and violet ribbons",theme:"dark",style:"glass",accent:{a:"#6366f1",b:"#8b5cf6"},background:{style:"aurora",intensity:60,speed:45,pointer:false},motion:"full"},
{id:"grid-runner",name:"Grid Runner",hint:"Dark glass with a rose grid that drifts to the horizon",theme:"dark",style:"glass",accent:{a:"#f43f5e",b:"#ec4899"},background:{style:"grid",intensity:55,speed:45,pointer:false},motion:"full"}
]
const APPEARANCE_PRESET_STEPS=[["theme","theme.set"],["style","theme.set_style"],["accent","theme.set_accent"],["background","theme.set_background"],["motion","theme.set_motion"]]
const appearancePresetState={look:null,previous:null,previousName:"",busy:false,bound:false,timer:0}
function appearancePresetHex(value,fallback){
const text=String(value||"").trim().toLowerCase()
return /^#[0-9a-f]{6}$/.test(text)?text:fallback
}
function appearancePresetLevel(value,fallback){
const number=Number(value)
return Number.isFinite(number)?Math.max(0,Math.min(100,Math.round(number))):fallback
}
function appearancePresetLook(raw){
const source=raw&&typeof raw==="object"?raw:{}
const accent=source.accent&&typeof source.accent==="object"?source.accent:{}
const background=source.background&&typeof source.background==="object"?source.background:{}
const pick=(group,value,fallback)=>Object.prototype.hasOwnProperty.call(APPEARANCE_PRESET_LABELS[group],String(value))?String(value):fallback
return {theme:pick("theme",source.theme,"dark"),style:pick("style",source.style,"glass"),accent:{a:appearancePresetHex(accent.a,"#3b82f6"),b:appearancePresetHex(accent.b,"#a855f7")},background:{style:pick("background",background.style,"calm"),intensity:appearancePresetLevel(background.intensity,60),speed:appearancePresetLevel(background.speed,50),pointer:background.pointer!==false},motion:pick("motion",source.motion,"system")}
}
function appearancePresetSame(first,second){
return JSON.stringify(appearancePresetLook(first))===JSON.stringify(appearancePresetLook(second))
}
function appearancePresetActive(look,presets){
const found=look?(presets||APPEARANCE_PRESETS).find((preset)=>appearancePresetSame(preset,look)):null
return found?found.id:""
}
function appearancePresetCalls(look){
const value=appearancePresetLook(look)
return APPEARANCE_PRESET_STEPS.map((step)=>[step[1],step[0]==="accent"?[value.accent.a,value.accent.b]:[value[step[0]]]])
}
function appearancePresetSummary(look){
const value=appearancePresetLook(look)
return [APPEARANCE_PRESET_LABELS.theme[value.theme],APPEARANCE_PRESET_LABELS.style[value.style],value.background.style==="none"?"no background":APPEARANCE_PRESET_LABELS.background[value.background.style]+" background","Motion: "+APPEARANCE_PRESET_LABELS.motion[value.motion]].join(", ")
}
function appearancePresetReader(look){
const value=appearancePresetLook(look)
const theme=APPEARANCE_PRESET_THEMES[value.theme]||APPEARANCE_PRESET_THEMES.dark
const tokens=Object.assign({},theme,{"--accent-a":value.accent.a,"--accent-b":value.accent.b,"--bg-blob-a":value.accent.a+"88","--bg-blob-b":value.accent.b+"88"})
return (name)=>tokens[name]||""
}
function appearancePresetRead(){
return Promise.all([bridgeCall("theme.get"),bridgeCall("theme.style"),bridgeCall("theme.accent"),bridgeCall("theme.background"),bridgeCall("theme.motion")]).then(([theme,style,accent,background,motion])=>appearancePresetLook({theme:theme&&theme.mode,style:style&&style.style,accent:accent,background:background,motion:motion&&motion.motion}))
}
function appearancePresetWrite(look){
return appearancePresetCalls(look).reduce((chain,call)=>chain.then(()=>bridgeCall(call[0],call[1])),Promise.resolve())
}
function appearancePresetShowLive(){
const steps=[]
if(typeof themeApplyAll==="function")steps.push(themeApplyAll())
return Promise.all(steps).then(()=>bridgeCall("theme.background")).then((background)=>{
if(typeof window!=="undefined"&&window.backgroundEngine&&background)window.backgroundEngine.apply(background)
if(typeof setLoadAppearance==="function")return setLoadAppearance()
return appearancePresetsLoad()
})
}
function appearancePresetStatus(text){
const line=document.getElementById("setPresetStatus")
if(line)line.textContent=text||""
}
function appearancePresetShowUndo(){
const button=document.getElementById("setPresetUndo")
if(!button)return
button.classList.toggle("hidden",!appearancePresetState.previous)
button.disabled=appearancePresetState.busy
}
function appearancePresetMark(){
const grid=document.getElementById("setPresetGrid")
if(!grid)return
const active=appearancePresetActive(appearancePresetState.look)
grid.querySelectorAll(".set-preset-cell").forEach((cell)=>{
const on=cell.getAttribute("data-preset")===active
cell.classList.toggle("active",on)
cell.setAttribute("aria-pressed",on?"true":"false")
cell.disabled=appearancePresetState.busy
})
appearancePresetShowUndo()
}
function appearancePresetFail(error){
appearancePresetState.busy=false
appearancePresetMark()
if(typeof showToast==="function")showToast(error&&error.message?error.message:"Failed to change the look","error")
return appearancePresetShowLive().catch(()=>{})
}
function appearancePresetApply(id){
const preset=APPEARANCE_PRESETS.find((item)=>item.id===id)
if(!preset||appearancePresetState.busy)return Promise.resolve(false)
appearancePresetState.busy=true
appearancePresetMark()
return appearancePresetRead().then((before)=>{
if(appearancePresetSame(before,preset)){
appearancePresetState.busy=false
appearancePresetState.look=before
appearancePresetMark()
appearancePresetStatus(preset.name+" is already on.")
return false
}
return appearancePresetWrite(preset).catch((error)=>appearancePresetWrite(before).catch(()=>{}).then(()=>{throw error})).then(()=>{
appearancePresetState.previous=before
appearancePresetState.previousName=preset.name
appearancePresetState.busy=false
return appearancePresetShowLive()
}).then(()=>{
appearancePresetStatus(preset.name+" is on: "+appearancePresetSummary(preset)+".")
if(typeof showToast==="function")showToast("Look changed to "+preset.name,"success",{kind:"page",page:"settings"},{key:"appearance-preset",action:{label:"Undo",onClick:()=>{appearancePresetUndo()}}})
return true
})
}).catch(appearancePresetFail)
}
function appearancePresetUndo(){
const before=appearancePresetState.previous
if(!before||appearancePresetState.busy)return Promise.resolve(false)
appearancePresetState.busy=true
appearancePresetMark()
return appearancePresetWrite(before).then(()=>{
appearancePresetState.previous=null
appearancePresetState.busy=false
return appearancePresetShowLive()
}).then(()=>{
appearancePresetStatus("Your look from before "+appearancePresetState.previousName+" is back.")
return true
}).catch(appearancePresetFail)
}
function appearancePresetPaint(){
const grid=document.getElementById("setPresetGrid")
if(!grid||typeof backgroundPaintThumbnail!=="function"||typeof backgroundPalette!=="function")return
grid.querySelectorAll(".set-preset-thumb").forEach((canvas)=>{
const preset=APPEARANCE_PRESETS.find((item)=>item.id===canvas.getAttribute("data-preset"))
if(preset)backgroundPaintThumbnail(canvas,preset.background.style,backgroundPalette(appearancePresetReader(preset)),document)
})
}
function appearancePresetCell(preset){
const cell=document.createElement("button")
cell.type="button"
cell.className="set-preset-cell"
cell.setAttribute("data-preset",preset.id)
cell.setAttribute("data-preset-theme",preset.theme)
cell.setAttribute("data-preset-style",preset.style)
cell.setAttribute("aria-pressed","false")
cell.title=preset.hint+". "+appearancePresetSummary(preset)
const stage=document.createElement("span")
stage.className="set-preset-stage"
const canvas=document.createElement("canvas")
canvas.className="set-preset-thumb"
canvas.width=320
canvas.height=180
canvas.setAttribute("data-preset",preset.id)
canvas.setAttribute("aria-hidden","true")
const mock=document.createElement("span")
mock.className="set-preset-mock"
mock.setAttribute("aria-hidden","true")
;["bar","card","line","line short","dock"].forEach((part)=>{
const piece=document.createElement("span")
piece.className="set-preset-"+part.split(" ").join(" set-preset-")
mock.appendChild(piece)
})
stage.append(canvas,mock)
const theme=APPEARANCE_PRESET_THEMES[preset.theme]||APPEARANCE_PRESET_THEMES.dark
;[["--preset-bg",theme["--bg"]],["--preset-text",theme["--text"]],["--preset-glass",theme["--glass-bg"]],["--preset-a",preset.accent.a],["--preset-b",preset.accent.b]].forEach((pair)=>cell.style.setProperty(pair[0],pair[1]))
const name=document.createElement("span")
name.className="set-preset-name"
name.textContent=preset.name
const hint=document.createElement("span")
hint.className="set-preset-hint"
hint.textContent=preset.hint
cell.append(stage,name,hint)
cell.addEventListener("click",()=>appearancePresetApply(preset.id))
return cell
}
function appearancePresetRefreshSoon(){
if(appearancePresetState.timer)clearTimeout(appearancePresetState.timer)
appearancePresetState.timer=setTimeout(()=>{
appearancePresetState.timer=0
if(!appearancePresetState.busy)appearancePresetRead().then((look)=>{appearancePresetState.look=look;appearancePresetMark()}).catch(()=>{})
},500)
}
function appearancePresetsBind(){
const grid=document.getElementById("setPresetGrid")
if(!grid||appearancePresetState.bound)return !!grid
appearancePresetState.bound=true
APPEARANCE_PRESETS.forEach((preset)=>grid.appendChild(appearancePresetCell(preset)))
const undo=document.getElementById("setPresetUndo")
if(undo)undo.addEventListener("click",()=>appearancePresetUndo())
const tint=document.getElementById("setPageTintToggle")
if(tint)tint.addEventListener("change",()=>{if(typeof pageTintSet==="function")pageTintSet(tint.checked)})
const panel=grid.closest(".set-panel")
if(panel){
panel.addEventListener("change",appearancePresetRefreshSoon)
panel.addEventListener("click",(event)=>{if(event.target.closest&&event.target.closest(".set-accent-cell,.set-background-cell"))appearancePresetRefreshSoon()})
}
return true
}
function appearancePresetsLoad(){
if(!appearancePresetsBind())return Promise.resolve(null)
appearancePresetPaint()
const tint=document.getElementById("setPageTintToggle")
if(tint)tint.checked=typeof pageTintEnabled==="function"?pageTintEnabled():false
return appearancePresetRead().then((look)=>{
appearancePresetState.look=look
appearancePresetMark()
return look
}).catch(()=>null)
}
if(typeof module!=="undefined"&&module.exports)module.exports={APPEARANCE_PRESETS,APPEARANCE_PRESET_LABELS,appearancePresetLook,appearancePresetSame,appearancePresetActive,appearancePresetCalls,appearancePresetSummary,appearancePresetReader,appearancePresetApply,appearancePresetUndo,appearancePresetsLoad,appearancePresetState}
