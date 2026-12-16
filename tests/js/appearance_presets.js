const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","appearance-presets.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
function sandbox(start,failing){
const saved=JSON.parse(JSON.stringify(start))
const calls=[],toasts=[],applied=[]
const readers={"theme.get":()=>({mode:saved.theme,theme:saved.theme}),"theme.style":()=>({style:saved.style}),"theme.accent":()=>({a:saved.accent.a,b:saved.accent.b,presets:[]}),"theme.background":()=>Object.assign({},saved.background),"theme.motion":()=>({motion:saved.motion})}
const writers={"theme.set":(mode)=>{saved.theme=mode},"theme.set_style":(style)=>{saved.style=style},"theme.set_accent":(a,b)=>{saved.accent={a,b}},"theme.set_background":(value)=>{saved.background=Object.assign({},value)},"theme.set_motion":(motion)=>{saved.motion=motion}}
const context={console,Promise,JSON,Object,Number,String,setTimeout,clearTimeout,calls,toasts,applied,saved,
document:{getElementById:()=>null},
bridgeCall:(name,args)=>{
if(readers[name])return Promise.resolve(readers[name]())
calls.push([name,args])
if(failing===name)return Promise.reject(new Error("refused"))
writers[name](...args)
return Promise.resolve(true)
},
themeApplyAll:()=>{applied.push("theme");return Promise.resolve()},
setLoadAppearance:()=>{applied.push("settings");return Promise.resolve()},
showToast:(...args)=>toasts.push(args)}
context.window={backgroundEngine:{apply:(value)=>applied.push(["background",value.style])}}
vm.createContext(context)
vm.runInContext(SOURCE,context)
return context
}
const START={theme:"light",style:"classic",accent:{a:"#22c55e",b:"#84cc16"},background:{style:"matrix",intensity:35,speed:70,pointer:true},motion:"system"}
async function main(){
const context=sandbox(START)
const presets=vm.runInContext("APPEARANCE_PRESETS",context)
const byId=(id)=>presets.find((preset)=>preset.id===id)
check("the four named looks are there",["Midnight Ops","Daylight Report","Royal Focus","Kali Calm"].every((name)=>presets.some((preset)=>preset.name===name)),presets.map((preset)=>preset.name))
check("ids are unique and every look has a hint",new Set(presets.map((preset)=>preset.id)).size===presets.length&&presets.every((preset)=>preset.hint&&!/[.\u2013\u2014]$/.test(preset.hint)))
check("every look is complete and already normal",presets.every((preset)=>JSON.stringify(context.appearancePresetLook(preset))===JSON.stringify({theme:preset.theme,style:preset.style,accent:preset.accent,background:preset.background,motion:preset.motion})))
const tokens=read("Cores","Theme","tokens.py")
check("every look only uses values the backend accepts",presets.every((preset)=>["dark","light","royal","system"].includes(preset.theme)&&["glass","classic"].includes(preset.style)&&["system","reduce","full"].includes(preset.motion)&&tokens.includes('"'+preset.background.style+'"')&&/^#[0-9a-f]{6}$/.test(preset.accent.a)&&/^#[0-9a-f]{6}$/.test(preset.accent.b)))
check("Kali Calm is the light one: calm background and reduced motion",byId("kali-calm").background.style==="calm"&&byId("kali-calm").motion==="reduce")
check("Daylight Report is light with nothing moving",byId("daylight-report").theme==="light"&&byId("daylight-report").background.style==="none")
eq("junk is normalized to safe defaults",context.appearancePresetLook({theme:"neon",style:7,accent:{a:"red",b:"#ABCDEF"},background:{style:"lava",intensity:900,speed:-4,pointer:"yes"},motion:null}),{theme:"dark",style:"glass",accent:{a:"#3b82f6",b:"#abcdef"},background:{style:"calm",intensity:100,speed:0,pointer:true},motion:"system"})
eq("one look is five saves, in a fixed order",context.appearancePresetCalls(byId("royal-focus")),[["theme.set",["royal"]],["theme.set_style",["glass"]],["theme.set_accent",["#d4af37","#c0c0c0"]],["theme.set_background",[{style:"noise",intensity:50,speed:30,pointer:false}]],["theme.set_motion",["full"]]])
eq("the active look is found by its values",[context.appearancePresetActive(byId("kali-calm")),context.appearancePresetActive(Object.assign({},byId("kali-calm"),{motion:"full"})),context.appearancePresetActive(null)],["kali-calm","",""])
eq("the summary reads as a sentence part",[context.appearancePresetSummary(byId("midnight-ops")),context.appearancePresetSummary(byId("daylight-report"))],["Dark, Glass, Constellation background, Motion: Full","Light, Classic, no background, Motion: Follow system"])
const reader=context.appearancePresetReader(byId("royal-focus"))
eq("the preview is painted with the colors of the look, not of the app",[reader("--bg"),reader("--accent-a"),reader("--accent-b"),reader("--nothing")],["#0a0805","#d4af37","#c0c0c0",""])
eq("applying a look saves all five parts",[await context.appearancePresetApply("midnight-ops"),context.calls.map((call)=>call[0])],[true,["theme.set","theme.set_style","theme.set_accent","theme.set_background","theme.set_motion"]])
eq("the saved look is the preset",context.appearancePresetLook(context.saved),context.appearancePresetLook(byId("midnight-ops")))
eq("the live app is refreshed: theme, background engine, settings controls",context.applied,["theme",["background","constellation"],"settings"])
eq("what was there before is kept for Undo",vm.runInContext("appearancePresetState.previous",context),context.appearancePresetLook(START))
check("the toast offers Undo and updates in place",context.toasts.length===1&&context.toasts[0][0]==="Look changed to Midnight Ops"&&context.toasts[0][1]==="success"&&context.toasts[0][3].key==="appearance-preset"&&context.toasts[0][3].action.label==="Undo"&&typeof context.toasts[0][3].action.onClick==="function")
context.calls.length=0
eq("applying the look that is already on saves nothing",[await context.appearancePresetApply("midnight-ops"),context.calls.length,context.toasts.length],[false,0,1])
eq("an unknown look does nothing",[await context.appearancePresetApply("nope"),context.calls.length],[false,0])
eq("Undo puts every part back",[await context.appearancePresetUndo(),context.appearancePresetLook(context.saved)],[true,context.appearancePresetLook(START)])
eq("Undo works once",[vm.runInContext("appearancePresetState.previous",context),await context.appearancePresetUndo()],[null,false])
const failing=sandbox(START,"theme.set_accent")
await failing.appearancePresetApply("kali-calm")
check("a refused save tells the user, frees the buttons and reloads what is really saved",failing.toasts.length===1&&failing.toasts[0][0]==="refused"&&failing.toasts[0][1]==="error"&&vm.runInContext("appearancePresetState.busy",failing)===false&&failing.applied.includes("settings"))
eq("a refused save rolls the parts already saved back",failing.appearancePresetLook(failing.saved),failing.appearancePresetLook(START))
check("after a refused save there is nothing to undo",vm.runInContext("appearancePresetState.previous",failing)===null)
const html=read("UI","pages","settings.html")
check("Looks is the first box of the Appearance tab",/<div class="set-panel" data-tab-panel="appearance">\n<div class="set-box glass-panel" id="setPresetBox">/.test(html)&&html.includes('id="setPresetGrid"')&&html.includes('id="setPresetUndo"')&&html.includes('id="setPageTintToggle"'))
check("the Background box of the other agent is untouched",html.includes('<div class="set-box glass-panel" id="setBackgroundBox">')&&html.includes('id="setBackgroundGrid"')&&html.includes('id="setBackgroundPointer"'))
check("Settings loads the looks with the rest of the Appearance tab",read("UI","js","pages","settings.js").includes('if(typeof appearancePresetsLoad==="function")appearancePresetsLoad()'))
check("the source has no style attribute, no em or en dash",!/style="/.test(SOURCE)&&!/[\u2013\u2014]/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+error.stack);process.exit(1)})
