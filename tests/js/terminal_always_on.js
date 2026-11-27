const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const mainHtml=read("UI","windows","main.html")
const settingsHtml=read("UI","pages","settings.html")
const terminalJs=read("UI","js","components","terminal.js")
const button=(/<button[^>]*id="dockTerminalBtn"[^>]*>/.exec(mainHtml)||[""])[0]
check("the Terminal button exists in the bottom bar",!!button)
check("the Terminal button is never hidden in the markup",!/\bhidden\b/.test(button),button)
check("Settings has no Terminal on/off checkbox",!/id="setTermToggle"/.test(settingsHtml)&&!/Enable Terminal extension/.test(settingsHtml))
check("termState has no enabled flag",!/let termState=\{[^\n]*\benabled:/.test(terminalJs))
check("terminal.js no longer hides the button",!/dockTerminalBtn"\)[^\n]*classList\.toggle\("hidden"/.test(terminalJs)&&!/function termApplyEnabled/.test(terminalJs))
const uiFiles=[]
const walk=(dir)=>fs.readdirSync(dir,{withFileTypes:true}).forEach((entry)=>{const full=path.join(dir,entry.name);if(entry.isDirectory())walk(full);else if(entry.name.endsWith(".js"))uiFiles.push(full)})
walk(path.join(ROOT,"UI","js"))
const gated=uiFiles.filter((file)=>/termState\.enabled|Enable the [Tt]erminal|Turn on the Terminal|termRefreshEnabled/.test(fs.readFileSync(file,"utf8"))).map((file)=>path.relative(ROOT,file))
check("no UI script gates a feature on the Terminal switch",gated.length===0,gated.join(", "))
const flowService=read("Cores","Services","flow_service.py")
check("chain diagrams are not blocked by the Terminal switch",!/TERMINAL_DISABLED|_terminal_enabled/.test(flowService))
console.log("terminal_always_on: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
