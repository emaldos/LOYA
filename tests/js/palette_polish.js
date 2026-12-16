const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","palette.js")
const CSS=read("UI","css","palette.css")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
function sandbox(stored){
const store=Object.assign({},stored||{})
const calls=[]
const elements={paletteInput:{value:""},paletteOverlay:{classList:{add(){},remove(){}}}}
const context={calls,store,console,Promise,setTimeout,clearTimeout,Set,JSON,
document:{getElementById:(id)=>elements[id]||null,addEventListener(){}},
localStorage:{getItem:(key)=>Object.prototype.hasOwnProperty.call(store,key)?store[key]:null,setItem:(key,value)=>{store[key]=String(value)}},
bridgeCall:(name,args)=>{calls.push(["bridge",name,args]);return Promise.resolve([])},
goToPage:(page)=>{calls.push(["page",page]);return Promise.resolve()},
notesOpen:(id)=>calls.push(["note",id]),notesOpenNewNote:()=>calls.push(["new note"]),
toolsPaletteActions:()=>[{id:"tool-launch-b_nmap",label:"Launch Nmap",keys:"Ctrl+Alt+1",run(){}}],
openSettingsTab:(tab,options)=>calls.push(["settings",tab,options&&options.focus]),
showToast(){}}
context.window={}
vm.createContext(context)
vm.runInContext(SOURCE,context)
return context
}
const context=sandbox()
const ids=vm.runInContext("PALETTE_ACTIONS.map((action)=>action.id)",context)
const kept=["nav-dashboard","nav-notes","nav-reporting","new-report","report-autogen","report-evidence","report-library","report-timeline","report-add-section","report-undo","report-redo","nav-chains","new-chain","nav-cve","nav-intel-resources","nav-intel-os","nav-intel-cheats","nav-intel-utilities","nav-targets","targets-new-profile","targets-elements","targets-loot","targets-import-profiles","nav-tools","tools-detect","tools-add","nav-projects","projects-new","terminal-bind-project","nav-commands","nav-snippets","nav-settings","nav-archive","new-note","toggle-theme","open-terminal","open-ai","term-new-session","term-reopen-closed","term-sessions","term-jobs","term-search","term-iocs","term-rerun-last","term-kill-jobs","term-clear"]
check("every action from before is still there",kept.every((id)=>ids.includes(id)),kept.filter((id)=>!ids.includes(id)))
check("action ids are unique",new Set(ids).size===ids.length)
check("the two appearance actions are new",ids.includes("appearance-presets")&&ids.includes("appearance-background"))
vm.runInContext('PALETTE_ACTIONS.find((action)=>action.id==="appearance-background").run()',context)
eq("Change background opens the Appearance tab at the background grid",context.calls.filter((call)=>call[0]==="settings"),[["settings","appearance","#setBackgroundGrid"]])
const mixed=[{id:"nav-notes",label:"Go to Notes",__action:true},{kind:"note",id:1,title:"A"},{kind:"target",id:"t1",title:"B"},{kind:"note",id:2,title:"C"},{kind:"mystery",id:3,title:"D"},{kind:"target",id:"t2",title:"E"}]
eq("results are grouped by kind in the order the kinds first appear",context.paletteGroupItems(mixed).map((item)=>item.id),["nav-notes",1,2,"t1","t2",3])
eq("each group has a heading",["action","note","target","record","finding","other","recent"].map((key)=>context.paletteGroupLabel(key)),["Actions","Notes","Profiles","Records","Findings","Other","Recent"])
eq("at most 50 rows are kept",context.paletteGroupItems(Array.from({length:80},(unused,index)=>({kind:"note",id:index}))).length,50)
eq("the matched letters are marked and the rest is escaped",context.paletteMarkHtml('<b>Nmap "sweep"',"nmap"),'&lt;b&gt;<mark class="palette-hit">Nmap</mark> &quot;sweep&quot;')
eq("no match and no query leave plain escaped text",[context.paletteMarkHtml("a<b","zz"),context.paletteMarkHtml("a<b","")],["a&lt;b","a&lt;b"])
eq("a hostile query cannot inject markup",context.paletteMarkHtml("x<img src=1>y","<img"),'x<mark class="palette-hit">&lt;img</mark> src=1&gt;y')
eq("actions get an icon by what they do",["new-note","nav-settings","nav-notes","term-clear","open-ai","toggle-theme","report-undo","tool-launch-b_nmap","tools-add","something-else"].map((id)=>context.paletteActionIcon({id})),["icon-add","icon-settings","icon-arrow-right","icon-command-line","icon-brain","icon-color","icon-report","icon-play","icon-wrench","icon-star-filled"])
eq("shortcut hints come from the action or the known keys",[context.paletteActionKeys({id:"new-note"}),context.paletteActionKeys({id:"tool-launch-b_nmap",keys:"Ctrl+Alt+1"}),context.paletteActionKeys({id:"nav-notes"})],["Alt+N","Ctrl+Alt+1",""])
const actionRow=context.paletteRowHtml({id:"new-note",label:"New Note",__action:true},"note")
check("an action row shows its icon, its keys and the Action chip",actionRow.includes('icon-add')&&actionRow.includes("<kbd>Alt</kbd><kbd>N</kbd>")&&actionRow.includes('<span class="palette-item-kind">Action</span>')&&actionRow.includes('<mark class="palette-hit">Note</mark>'))
const noteRow=context.paletteRowHtml({kind:"note",id:1,title:'" onmouseover="x',preview:"<script>"},"")
check("a result row is escaped and has no keys",!noteRow.includes("<script>")&&!noteRow.includes('" onmouseover="x')&&!noteRow.includes("<kbd>")&&noteRow.includes('<span class="palette-item-kind">Note</span>'))
eq("with nothing opened yet the start list is the quick actions",context.paletteHomeItems().map((item)=>item.id),["new-note","open-terminal","open-ai","appearance-presets","appearance-background","toggle-theme"])
context.paletteOpenResult({kind:"note",id:7,title:"Kerberoast plan",preview:"AD"})
context.paletteOpenResult({id:"open-terminal",label:"Open Terminal",__action:true,run(){context.calls.push(["terminal"])}})
context.paletteOpenResult({kind:"note",id:7,title:"Kerberoast plan",preview:"AD"})
const home=context.paletteHomeItems()
eq("opened items come first as Recent, newest first and once each",home.slice(0,2).map((item)=>[context.paletteGroupKey(item),item.id]),[["recent",7],["recent","open-terminal"]])
check("a recent action is not repeated under Actions",home.filter((item)=>item.id==="open-terminal").length===1)
check("a recent action still runs the real action",home[1].__action===true&&typeof home[1].run==="function")
check("recent items are saved",JSON.parse(context.store["loya.palette.recent"]).length===2)
for(let index=0;index<12;index+=1)context.paletteRecentRemember({kind:"note",id:100+index,title:"n"+index})
eq("only the last six are remembered",JSON.parse(context.store["loya.palette.recent"]).length,6)
const restored=sandbox({"loya.palette.recent":JSON.stringify([{kind:"note",id:3,title:"Saved"},{kind:"nope",id:1},{action:"gone-action"},"junk",{action:"nav-notes"}])})
eq("saved recents are read back, unknown kinds and removed actions are dropped",restored.paletteHomeItems().filter((item)=>restored.paletteGroupKey(item)==="recent").map((item)=>item.id),[3,"nav-notes"])
const broken=sandbox({"loya.palette.recent":"{not json"})
eq("a damaged save is ignored",broken.paletteHomeItems().length,6)
const bare=sandbox()
vm.runInContext("localStorage=undefined",bare)
bare.paletteRecentRemember({kind:"note",id:1,title:"x"})
eq("without localStorage (WebKitGTK private mode) recents still work for the session",bare.paletteHomeItems()[0].id,1)
check("the box stays solid, with no backdrop blur",/\.palette-box\{[^}]*backdrop-filter:none;-webkit-backdrop-filter:none\}/.test(CSS))
check("the palette opens with a short scale and fade on transform and opacity only",/@keyframes palette-open\{from\{opacity:0;transform:translate3d\(0,-8px,0\) scale\(0\.97\)\}to\{opacity:1;transform:none\}\}/.test(CSS)&&/\.palette-overlay:not\(\.hidden\) \.palette-box\{animation:palette-open 170ms/.test(CSS))
check("WebKitGTK gets the fade without the scale",/html\.engine-webkit \.palette-overlay:not\(\.hidden\) \.palette-box\{animation-name:palette-veil\}/.test(CSS))
check("every result kind has a chip color",["note","command","target","record","project","report","finding","chain","tool","loot"].every((kind)=>CSS.includes('.palette-item[data-kind="'+kind+'"]{--palette-kind:#')))
const main=read("UI","windows","main.html")
check("the footer for the key hints and the count is in the page",main.includes('<div class="palette-footer"><span class="palette-hints" id="paletteHints"></span><span class="palette-count" id="paletteCount" aria-live="polite"></span></div>'))
check("the palette source has no em or en dash",!/[\u2013\u2014]/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
