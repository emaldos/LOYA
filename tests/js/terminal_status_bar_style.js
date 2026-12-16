const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const CSS=fs.readFileSync(path.join(ROOT,"UI","css","terminal.css"),"utf8")
const HTML=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+detail))}
function declarations(selector){
const line=CSS.split("\n").find((entry)=>entry.startsWith(selector+"{"))
const out={}
if(!line)return out
line.slice(selector.length+1,line.lastIndexOf("}")).split(";").forEach((part)=>{const at=part.indexOf(":");if(at>0)out[part.slice(0,at).trim()]=part.slice(at+1).trim()})
return out
}
function pixels(value){return /px$/.test(String(value))?parseFloat(value):NaN}
const bar=declarations(".terminal-status-bar")
const folder=declarations(".terminal-status-cwd")
check("the status bar markup has the folder and the exit pill",/class="terminal-status-bar">.*id="terminalStatusCwd".*id="terminalStatusExit"/.test(HTML))
check("the folder text is cut with an ellipsis, so it hides overflow",folder.overflow==="hidden"&&folder["text-overflow"]==="ellipsis")
const lineHeight=parseFloat(folder["line-height"])
check("the folder text has its own line height",/^\d+(\.\d+)?$/.test(folder["line-height"]||""),folder["line-height"])
check("the line box leaves room below the baseline for an underscore",lineHeight>=1.4,String(lineHeight))
const fontSize=pixels(bar["font-size"])
const folderMargin=String(folder.margin||"0").split(/\s+/).map((value)=>parseFloat(value)||0)
const folderBox=fontSize*lineHeight+2*folderMargin[0]
check("the status bar font size is known",fontSize>0,bar["font-size"])
check("the folder line takes no more room than a normal text line, so the bar keeps its height",folderBox<=fontSize*1.2,folderBox+" vs "+fontSize*1.2)
check("the folder line only gives back the room it added",folderBox>=fontSize&&(folderMargin[1]||0)===0,String(folderBox))
check("the bar has no fixed height that could clip the line",!("height" in bar)&&!("max-height" in bar))
check("the status bar rules stay one per line",CSS.split("\n").filter((line)=>line.startsWith(".terminal-status-")).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
console.log("terminal_status_bar_style: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
