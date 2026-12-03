const fs=require("fs"),path=require("path")
const ROOT=path.join(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra?"  ->  "+extra:""))}}
const files=[]
const walk=(folder)=>fs.readdirSync(folder,{withFileTypes:true}).forEach((entry)=>{const full=path.join(folder,entry.name);if(entry.isDirectory())walk(full);else if(full.endsWith(".js"))files.push(full)})
walk(path.join(ROOT,"UI","js"))
const joins=[]
files.forEach((file)=>{
const lines=fs.readFileSync(file,"utf8").split("\n")
lines.forEach((line,index)=>{
if(!index||!/^[(\[`]/.test(line))return
const previous=lines[index-1].trimEnd()
if(!previous||previous.trimStart().startsWith("//"))return
if(/[;{}(,\[:=&|?+\-*\/!<>]$/.test(previous)||/^\s*(return|else|do)\b/.test(previous))return
joins.push(path.relative(ROOT,file)+":"+(index+1))
})
})
check("no line starts with ( [ or ` right after a statement: without semicolons the two lines become one call",joins.length===0,joins.join(", "))
const settings=fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-settings.js"),"utf8")
check("Turn on shows what it is doing while it starts",settings.includes('card.setStatus("Starting Team chat: checking TLS'))
check("Turn on runs the enable call after the optional VPN bind",/const bound=vpnInput\?chat\.call\("settings_set"[^\n]*\nbound\.then\(\(\)=>chat\.call\("enable"/.test(settings))
const css=fs.readFileSync(path.join(ROOT,"UI","css","team-chat.css"),"utf8")
check("chat settings use a fixed two column layout",css.includes('grid-template-areas: "device view" "network messages" "network history" "peers peers"'))
check("every chat settings section has its area",["device","view","network","messages","history","peers"].every((name)=>settings.includes("tchat-set-area-"+name)))
const settingsCss=fs.readFileSync(path.join(ROOT,"UI","css","pages","settings.css"),"utf8")
check("narrow windows stack the chat settings in one column",settingsCss.includes("@media (max-width:900px){.set-panel .tchat-set-grid{grid-template-columns:minmax(0,1fr)"))
console.log((failed?"FAIL":"PASS")+" no_accidental_call_join: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
