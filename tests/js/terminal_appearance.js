const fs=require("fs")
const path=require("path")
const vm=require("vm")
const {makeDocument}=require("./fake_dom.js")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const MENU=read("UI","js","components","terminal-menu.js")
const SETTINGS=read("UI","js","pages","settings.js")
const HTML=read("UI","pages","settings.html")
const CSS=read("UI","css","terminal.css")
const SERVICE=read("Cores","Services","terminal_service.py")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
function load(answer){
const calls=[],fits=[],fontApplies=[],statuses=[]
const document=makeDocument()
document.hidden=false
document.hasFocus=()=>true
document.readyState="complete"
document.documentElement={classList:{contains:()=>false}}
const add=(tag,id,parent)=>{
const el=document.createElement(tag)
el.setAttribute("id",id)
const vars={}
el.style={setProperty:(name,value)=>{vars[name]=value},vars}
el.insertAdjacentHTML=(where,html)=>{const found=/value="([^"]*)">([^<]*)</.exec(html);const option=document.createElement("option");option.value=found[1];option.ownText=found[2];el.appendChild(option)}
let html=""
Object.defineProperty(el,"innerHTML",{get:()=>html,set:(value)=>{
html=String(value)
el.children=[]
const rx=/<option value="([^"]*)">([^<]*)<\/option>/g
let found
while((found=rx.exec(html))!==null){const option=document.createElement("option");option.value=found[1];option.ownText=found[2];el.appendChild(option)}
}})
;(parent||document.body).appendChild(el)
return el
}
const panel=add("aside","terminalPanel")
const ids=["setTermFontFamily","setTermFontSize","setTermLineHeight","setTermCursorStyle","setTermColorScheme"]
const fields={}
ids.forEach((id)=>{fields[id]=add("select",id)})
const reset=add("button","setTermAppearanceReset")
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,Uint8Array,document,
window:{},navigator:{},requestAnimationFrame:()=>0,showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false),openModal(){},closeModal(){},
getComputedStyle:()=>({getPropertyValue:(name)=>name==="--text"?"#101010":name==="--ansi-red"?"#aa0000":""}),
termEmuTheme:(readVar)=>({foreground:readVar("--text")||"#eeeeee",red:readVar("--ansi-red")||"#ff0000"}),
termEmuFit:(tab)=>fits.push(tab.sessionId),termEmuApplyFont:()=>fontApplies.push(1),
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});if(answer instanceof Error)return Promise.reject(answer);return Promise.resolve(typeof answer==="function"?answer(args||[]):answer)}}
vm.createContext(context)
const settingsPart=SETTINGS.slice(SETTINGS.indexOf("const SET_TERM_LOOK_IDS="),SETTINGS.indexOf("function setLoadExtensions(){"))
vm.runInContext(TERMINAL+"\n"+MENU+"\nfunction setStatus(id,message,bad){SET_STATUS.push([id,message,!!bad])}\n"+settingsPart+"\n;this.T=termState;this.FONTS=TERM_APPEARANCE_FONTS;this.CURSORS=TERM_APPEARANCE_CURSORS;this.SCHEMES=TERM_APPEARANCE_SCHEMES;this.DEFAULTS=TERM_APPEARANCE_DEFAULTS;this.HEIGHTS=TERM_APPEARANCE_LINE_HEIGHTS",Object.assign(context,{SET_STATUS:statuses}),{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession","termScheduleSizeSync"])context[name]=()=>{}
const named=(name)=>calls.filter((call)=>call.name===name)
return {context,calls,named,fits,fontApplies,statuses,panel,fields,reset,document}
}
const pyTuple=(name)=>{const found=new RegExp("^"+name+"=\\(([^)]*)\\)","m").exec(SERVICE);return found?found[1].split(",").map((part)=>part.trim().replace(/"/g,"")).filter(Boolean):[]}
async function main(){
const run=load()
const C=run.context
eq("the defaults follow the app",C.termAppearanceClean(null),{font_family:"app",line_height:145,cursor_style:"block",color_scheme:"app"})
eq("known choices are kept",C.termAppearanceClean({font_family:"consolas",line_height:"160",cursor_style:"bar",color_scheme:"solarized"}),{font_family:"consolas",line_height:160,cursor_style:"bar",color_scheme:"solarized"})
eq("unknown choices fall back",C.termAppearanceClean({font_family:"https://fonts.example/x.woff",line_height:900,cursor_style:"beam",color_scheme:"neon"}),C.DEFAULTS)
eq("the choices offered match what the backend stores",[C.FONTS.map((entry)=>entry.id),C.CURSORS.map((entry)=>entry.id),C.SCHEMES.map((entry)=>entry.id)],[pyTuple("APPEARANCE_FONTS"),pyTuple("APPEARANCE_CURSORS"),pyTuple("APPEARANCE_SCHEMES")])
check("there are at least four built in schemes beside the app theme",C.SCHEMES.length>=5&&C.SCHEMES[0].id==="app")
const look=C.termAppearanceApply({font_family:"cascadia",line_height:130,cursor_style:"underline",color_scheme:"midnight"})
eq("applying marks the panel for the stylesheet",[run.panel.dataset.termFont,run.panel.dataset.termCursor,run.panel.dataset.termScheme,run.panel.style.vars["--term-line-height"]],["cascadia","underline","midnight","1.3"])
eq("the choice is kept in the terminal state",[C.T.appearance,look],[look,{font_family:"cascadia",line_height:130,cursor_style:"underline",color_scheme:"midnight"}])
check("full terminal tabs are told about the font",run.fontApplies.length===1)
const emuTab={sessionId:"e1",emu:{term:{options:{}}}}
C.T.tabs=[{sessionId:"s1"},emuTab]
C.termAppearanceSyncEmulators()
eq("a full terminal tab takes the cursor, line height and colors",[emuTab.emu.term.options.cursorStyle,emuTab.emu.term.options.lineHeight,emuTab.emu.term.options.theme,run.fits],["underline",1,{foreground:"#101010",red:"#aa0000"},["e1"]])
C.termAppearanceSyncEmulators()
eq("an unchanged look is not applied twice",run.fits,["e1"])
emuTab.emu.term.options.theme={foreground:"#ffffff"}
C.termAppearanceSyncEmulators()
eq("a theme switch that repainted the emulator is corrected",[emuTab.emu.term.options.theme.foreground,run.fits.length],["#101010",2])
C.termAppearanceApply({line_height:180,cursor_style:"bar"})
eq("a change reaches open emulators at once",[emuTab.emu.term.options.cursorStyle,emuTab.emu.term.options.lineHeight],["bar",1.37])
eq("the default line height keeps the emulator's own spacing",C.termAppearanceEmuLineHeight(145),1.1)
check("the look is applied at start and kept on new emulators",/if\(typeof termAppearanceApply==="function"\)termAppearanceApply\(settings\.appearance\)/.test(TERMINAL)&&/if\(typeof termAppearanceSyncEmulators==="function"\)termAppearanceSyncEmulators\(\)/.test(TERMINAL))
const fontRule=(id)=>new RegExp('#terminalPanel\\[data-term-font="'+id+'"\\]\\{--term-font-family:([^}]*)\\}').exec(CSS)
C.FONTS.filter((entry)=>entry.id!=="app").forEach((entry)=>{
const rule=fontRule(entry.id)
check("font "+entry.id+" has a local stack that ends in monospace",!!rule&&/,monospace$/.test(rule[1])&&!/url\(|https?:/.test(rule[1]),rule?rule[1]:"no rule")
})
check("no web fonts are loaded",!/@font-face|@import|https?:\/\//.test(CSS))
check("the output uses the chosen font and line height",/#terminalPanel \.terminal-output\{font-family:var\(--term-font-family,var\(--font-mono\)\)\}/.test(CSS)&&/#terminalPanel \.terminal-output:not\(\.term-emu\)\{line-height:var\(--term-line-height,1\.45\)\}/.test(CSS))
C.SCHEMES.filter((entry)=>entry.id!=="app").forEach((entry)=>{
const rule=new RegExp('#terminalPanel\\[data-term-scheme="'+entry.id+'"\\] \\.terminal-pane\\{([^}]*)\\}').exec(CSS)
const body=rule?rule[1]:""
check("scheme "+entry.id+" sets text, background and all 16 colors",!!rule&&/--text:#/.test(body)&&/--bg:#/.test(body)&&/background:#/.test(body)&&(body.match(/--ansi-(?:br)?(?:black|red|green|yellow|blue|magenta|cyan|white):#/g)||[]).length===16)
})
check("the app scheme adds no rule, so the theme tokens stay in charge",!/data-term-scheme="app"/.test(CSS))
check("bar and underline cursors are styled",/#terminalPanel\[data-term-cursor="bar"\] \.term-cursor\{[^}]*width:2px/.test(CSS)&&/#terminalPanel\[data-term-cursor="underline"\] \.term-cursor\{[^}]*height:2px/.test(CSS))
const mine=CSS.slice(CSS.indexOf(".term-err-word{"),CSS.indexOf(".term-ctx-menu"))
check("no raw viewport units in the new rules",mine.length>1000&&!/\d(?:vw|vh)\b/.test(mine))
check("every new rule is on one line",mine.split("\n").filter(Boolean).every((ruleLine)=>/^[^{}]+\{[^{}]*\}$/.test(ruleLine)))
const box=HTML.slice(HTML.indexOf('id="setTermAppearanceBox"'),HTML.indexOf('<div id="setTermShellsRoot">'))
check("Settings has a Terminal Appearance box with the five choices",/Terminal Appearance/.test(box)&&["setTermFontFamily","setTermFontSize","setTermLineHeight","setTermCursorStyle","setTermColorScheme","setTermAppearanceReset","setTermAppearanceStatus"].every((id)=>box.indexOf('id="'+id+'"')!==-1))
check("each choice has a label",(box.match(/<label class="set-label" for="setTerm/g)||[]).length===5)
check("the box has no inline style or script",!/style=|<script/.test(box))
C.setWireTerminalAppearance()
eq("the selects list the choices",[run.fields.setTermFontFamily.children.map((option)=>option.value),run.fields.setTermCursorStyle.children.map((option)=>option.value),run.fields.setTermColorScheme.children.map((option)=>option.ownText),run.fields.setTermFontSize.children.length,run.fields.setTermLineHeight.children.map((option)=>option.value)],[C.FONTS.map((entry)=>entry.id),["block","bar","underline"],C.SCHEMES.map((entry)=>entry.label),14,C.HEIGHTS.map(String)])
C.setApplyTerminalAppearance({font_size:14,appearance:{font_family:"dejavu",line_height:150,cursor_style:"bar",color_scheme:"paper"}})
eq("stored settings fill the form",[run.fields.setTermFontFamily.value,run.fields.setTermFontSize.value,run.fields.setTermLineHeight.value,run.fields.setTermCursorStyle.value,run.fields.setTermColorScheme.value],["dejavu","14","150","bar","paper"])
check("a stored line height outside the list is still shown",run.fields.setTermLineHeight.children.some((option)=>option.value==="150"))
const saving=load((args)=>Object.assign({font_size:args[0].font_size},{appearance:args[0].appearance}))
const S=saving.context
S.setWireTerminalAppearance()
S.setApplyTerminalAppearance({font_size:12,appearance:{}})
saving.fields.setTermColorScheme.value="phosphor"
saving.fields.setTermFontSize.value="16"
saving.fields.setTermCursorStyle.listeners.change[0]()
eq("a change shows in the terminal before the save answers",[saving.panel.dataset.termScheme,S.T.fontSize,saving.panel.style.vars["--term-font-size"]],["phosphor",16,"16px"])
await flush()
eq("a change is saved through the terminal settings",saving.named("terminal.set_panel_layout").map((call)=>call.args),[[{font_size:16,appearance:{font_family:"app",line_height:145,cursor_style:"block",color_scheme:"phosphor"}}]])
eq("the save is confirmed",saving.statuses,[["setTermAppearanceStatus","Saved.",false]])
check("every select saves on change",["setTermFontFamily","setTermFontSize","setTermLineHeight","setTermCursorStyle","setTermColorScheme"].every((id)=>(saving.fields[id].listeners.change||[]).length===1))
saving.reset.listeners.click[0]()
await flush()
eq("reset goes back to the defaults",[saving.named("terminal.set_panel_layout")[1].args,saving.panel.dataset.termScheme,saving.fields.setTermFontSize.value,saving.fields.setTermColorScheme.value],[[{font_size:12,appearance:S.DEFAULTS}],"app","12","app"])
const failing=load(new Error("Settings are locked"))
failing.context.setWireTerminalAppearance()
failing.context.setApplyTerminalAppearance({font_size:12,appearance:{}})
await failing.context.setSaveTerminalAppearance()
eq("a failed save is reported",failing.statuses,[["setTermAppearanceStatus","Settings are locked",true]])
check("the settings page loads and wires the box",/setApplyTerminalSuggest\(s\)\nsetApplyTerminalAppearance\(s\)/.test(SETTINGS)&&/\nsetWireTerminalAppearance\(\)\n/.test(SETTINGS))
console.log("terminal_appearance: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
