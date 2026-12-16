const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
const Cast=require(path.join(ROOT,"UI","js","pages","tools_cast.js"))
const choices=[{id:"off",label:"Off"},{id:"review",label:"Review"},{id:"apply",label:"Apply"}]
const settingsOf=(modes)=>({modes,default:"review",choices,tools:Object.keys(modes).map((id)=>({id,label:id==="nmap"?"Nmap":id,mode:modes[id]}))})
const nmap={id:"b_nmap",name:"Nmap",alias:"nmap",kind:"cli",binary:"nmap"}
const windowsNmap={id:"t_1",name:"Nmap for Windows",alias:"wnmap",kind:"cli",binary:"C:\\Program Files\\Nmap\\nmap.exe"}
const burp={id:"b_burp",name:"Burp Suite",alias:"burp",kind:"gui",binary:"burpsuite"}
const curl={id:"b_curl",name:"curl",alias:"curl",kind:"cli",binary:"curl"}
eq("program name: path, extension and arguments are dropped",[Cast.programName("C:\\Tools\\Nmap\\NMAP.EXE"),Cast.programName("/usr/bin/ffuf -u x"),Cast.programName("dnsrecon.py"),Cast.programName("")],["nmap","ffuf","dnsrecon",""])
eq("before the settings load no card has the control",[Cast.castId(nmap),Cast.chipHtml(nmap),Cast.menuItems(nmap)],["","",[]])
Cast.apply(settingsOf({nmap:"review",ffuf:"off",masscan:"apply"}))
eq("castable: by binary or alias, never a GUI tool or another program",[Cast.castId(nmap),Cast.castId(windowsNmap),Cast.castId(burp),Cast.castId(curl),Cast.castId({id:"x",kind:"cli",binary:"wrapper.sh",alias:"ffuf"}),Cast.castId({id:"y",kind:"gui",binary:"nmap"})],["nmap","nmap","","","ffuf",""])
eq("mode per tool comes from the terminal_cast setting",[Cast.modeOf(nmap),Cast.modeOf({kind:"cli",binary:"ffuf"}),Cast.modeOf({kind:"cli",binary:"masscan"}),Cast.modeOf(curl)],["review","off","apply",""])
const chip=Cast.chipHtml(nmap)
check("chip: a button on the card with the mode, wired to the cast action",chip.includes('class="tl-cast is-review"')&&chip.includes('data-tool-action="cast"')&&chip.includes('data-cast-tool="nmap"')&&chip.includes("<span>Cast: Review</span>")&&chip.includes('aria-haspopup="menu"')&&chip.includes('aria-label="Cast to profile for Nmap: Review"'),chip)
check("chip: says what the mode does",Cast.chipTitle(nmap).includes("unchecked")&&Cast.chipTitle(nmap).includes("every Nmap run"))
eq("no chip for a tool without a live cast",Cast.chipHtml(curl),"")
eq("card menu: one Cast to profile item with the mode",Cast.menuItems(nmap),[{id:"cast",label:"Cast to profile: Review",icon:"download"}])
eq("mode menu: Off, Review, Apply with the current one marked",Cast.modeItems(nmap).map((item)=>[item.id,item.label,item.current]),[["off","Off",false],["review","Review",true],["apply","Apply",false]])
eq("spoken text for the card label",[Cast.spoken(nmap),Cast.spoken(curl)],["cast to profile review",""])
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
async function settle(){for(let index=0;index<6;index++)await tick()}
async function run(){
const calls=[],toasts=[]
let renders=0,stored={nmap:"review",ffuf:"off",masscan:"apply"},failSave=null
global.toolsPageState={ready:true}
global.toolsPageRender=()=>{renders++}
global.showToast=(message,kind)=>toasts.push([message,kind||""])
global.bridgeResolve=(name)=>name==="terminal.cast_settings"
global.bridgeCall=(name,args)=>{
calls.push([name,args||[]])
if(name==="terminal.cast_settings")return Promise.resolve(settingsOf(stored))
if(name==="terminal.cast_set_mode"){if(failSave)return Promise.reject(failSave);stored=Object.assign({},stored,{[args[0]]:args[1]});return Promise.resolve(settingsOf(stored))}
return Promise.reject(new Error("unknown "+name))
}
await Cast.load(true)
eq("load: reads the same settings the Settings table uses and redraws the cards",[calls,renders],[[["terminal.cast_settings",[]]],1])
eq("set mode: saved through terminal.cast_set_mode by cast tool id",[await Cast.setMode(windowsNmap,"apply"),calls[1]],[true,["terminal.cast_set_mode",["nmap","apply"]]])
eq("set mode: every card of that tool follows, the page redraws, a toast says so",[Cast.modeOf(nmap),Cast.modeOf(windowsNmap),renders,toasts[0]],["apply","apply",2,["Nmap cast to profile: Apply",""]])
check("chip follows the new mode",Cast.chipHtml(nmap).includes("is-apply")&&Cast.chipHtml(nmap).includes("Cast: Apply"))
eq("set mode: the same mode saves nothing",[await Cast.setMode(nmap,"apply"),calls.length],[true,2])
eq("set mode: unknown modes and tools are refused here",[await Cast.setMode(nmap,"always"),await Cast.setMode(curl,"off"),calls.length],[false,false,2])
failSave=new Error("Error: The cast mode must be Off, Review or Apply.")
eq("set mode: a refused save shows the error and reloads",[await Cast.setMode(nmap,"off"),toasts[toasts.length-1],calls[calls.length-1][0],Cast.modeOf(nmap)],[false,["The cast mode must be Off, Review or Apply.","error"],"terminal.cast_settings","apply"])
global.bridgeResolve=()=>null
const before=calls.length
await Cast.load(true)
eq("load: skipped when the bridge has no cast methods",calls.length,before)
await settle()
const T=require(path.join(ROOT,"UI","js","pages","tools.js"))
global.LoyaToolsCast=Cast
const state={categories:[],environment:null,readOnly:false,selectedId:""}
const card=T.toolsCardHtml(nmap,state)
check("tools page: the chip sits in the card meta row",/<div class="tl-card-meta">.*<button type="button" class="tl-cast is-apply"[^>]*>.*<\/button><\/div>/.test(card),card)
check("tools page: no chip on a tool without a cast",!T.toolsCardHtml(curl,state).includes("tl-cast"))
const menu=T.toolsCardMenuItems(nmap,state).map((item)=>item.sep?"-":item.id)
check("tools page: the card menu has Cast to profile before the first separator and keeps Build command placement",menu.indexOf("cast")>0&&menu.indexOf("cast")<menu.indexOf("-")&&menu.indexOf("copy")<menu.indexOf("cast"),menu)
check("tools page: no cast item for other tools",!T.toolsCardMenuItems(curl,state).some((item)=>item.id==="cast"))
const pageJs=read("UI","js","pages","tools.js"),html=read("UI","windows","main.html"),css=read("UI","css","pages","tools_cast.css"),source=read("UI","js","pages","tools_cast.js")
check("tools page: the Build command item is still there",pageJs.includes('if(toolsBuilderFor(tool))items.push({id:"build",label:"Build command",icon:"command-line"})')&&pageJs.includes('if(actionId==="build")'))
check("tools page: the cast action opens the mode menu",pageJs.includes('if(actionId==="cast"){if(typeof LoyaToolsCast!=="undefined")LoyaToolsCast.openMenu(tool);return Promise.resolve(null)}'))
check("main.html: script loaded once before app.js, sheet after tools_osint.css and before glass.css",html.split('<script src="../js/pages/tools_cast.js"></script>').length===2&&html.indexOf("js/pages/tools_cast.js")<html.indexOf('src="../js/app.js"')&&html.includes('href="../css/pages/tools_osint.css">\n<link rel="stylesheet" href="../css/pages/tools_cast.css">\n')&&html.indexOf("css/pages/tools_cast.css")<html.indexOf("css/glass.css"))
check("css: no raw viewport units, one rule per line, no comments",!/\d(vw|vh)\b/.test(css)&&!css.includes("/*")&&css.trim().split("\n").every((line)=>/^(@media[^{]+\{)?[^{}]+\{[^{}]*\}\}?$/.test(line)))
check("source: no dashes, comments or blank lines",!/[\u2013\u2014]/.test(source+css)&&!/^\s*$/m.test(source.trimEnd())&&!/^\s*\/\//m.test(source))
check("source: only the existing bridge methods are used",(source.match(/"terminal\.[a-z_]+"/g)||[]).every((name)=>['"terminal.cast_settings"','"terminal.cast_set_mode"'].includes(name)))
console.log("tools_cast_control: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
run().catch((error)=>{console.log("FAIL "+(error&&error.stack||error));process.exit(1)})
