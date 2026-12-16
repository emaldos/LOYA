const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const CSS=read("UI","css","status.css")
const REPORTING=read("UI","css","pages","reporting_findings.css")
const MAIN=read("UI","windows","main.html")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const SEVERITIES=["critical","high","medium","low","info"]
const STATES=["running","done","failed","held","review","blocked"]
const THEMES=["dark","light","royal"]
const rules=CSS.split("\n").filter(Boolean)
function block(sheet,theme){
const line=sheet.split("\n").find((text)=>text.indexOf('[data-theme="'+theme+'"]{')!==-1&&text.indexOf("--"+(sheet===CSS?"sev":"rpt-sev")+"-critical:#")!==-1)
return line||""
}
function token(line,name){
const match=new RegExp("--"+name+":(#[0-9a-fA-F]{6})").exec(line)
return match?match[1].toLowerCase():""
}
function luminance(hex){
const parts=[1,3,5].map((at)=>parseInt(hex.slice(at,at+2),16)/255).map((value)=>value<=0.03928?value/12.92:Math.pow((value+0.055)/1.055,2.4))
return 0.2126*parts[0]+0.7152*parts[1]+0.0722*parts[2]
}
function contrast(first,second){
const light=Math.max(luminance(first),luminance(second)),dark=Math.min(luminance(first),luminance(second))
return (light+0.05)/(dark+0.05)
}
const GROUND={dark:"#05060a",light:"#e8edf6",royal:"#0a0805"}
THEMES.forEach((theme)=>{
const own=block(CSS,theme),theirs=block(REPORTING,theme)
check(theme+": every severity has a colour",SEVERITIES.every((name)=>token(own,"sev-"+name)),own.slice(0,120))
check(theme+": every state has a colour",STATES.every((name)=>token(own,"state-"+name)),own.slice(0,120))
check(theme+": the severity colours are the Reporting colours",SEVERITIES.every((name)=>token(own,"sev-"+name)===token(theirs,"rpt-sev-"+name)||(theme==="light"&&name==="medium"&&contrast(token(theirs,"rpt-sev-"+name),GROUND[theme])<3)),SEVERITIES.map((name)=>token(own,"sev-"+name)+"/"+token(theirs,"rpt-sev-"+name)).join(" "))
check(theme+": the five severity colours differ",new Set(SEVERITIES.map((name)=>token(own,"sev-"+name))).size===5)
check(theme+": every mark stands out from the background",SEVERITIES.map((name)=>"sev-"+name).concat(STATES.map((name)=>"state-"+name)).every((name)=>contrast(token(own,name),GROUND[theme])>=3),SEVERITIES.map((name)=>contrast(token(own,"sev-"+name),GROUND[theme]).toFixed(1)).join(" "))
})
const alias=rules.find((line)=>line.indexOf("--rpt-sev-critical:var(--sev-critical)")!==-1)||""
check("Reporting tokens are aliases of the shared tokens",SEVERITIES.every((name)=>alias.indexOf("--rpt-sev-"+name+":var(--sev-"+name+")")!==-1)&&THEMES.every((theme)=>alias.indexOf('[data-theme="'+theme+'"]')!==-1)&&alias.indexOf(":root")===0)
check("Reporting still defines its own fallback values",SEVERITIES.every((name)=>REPORTING.indexOf("--rpt-sev-"+name+":#")!==-1))
const sheets=(MAIN.match(/href="\.\.\/css\/[^"]+"/g)||[]).map((text)=>text.slice(13,-1))
check("status.css loads after the Reporting sheet and before glass.css",sheets.indexOf("status.css")>sheets.indexOf("pages/reporting_findings.css")&&sheets.indexOf("status.css")<sheets.indexOf("glass.css")&&sheets.indexOf("pages/reporting_findings.css")!==-1)
check("status.css loads once",sheets.filter((name)=>name==="status.css").length===1)
function shape(name){
const line=rules.find((text)=>text.indexOf('.sev-pill[data-sev="'+name+'"]::before')===0)||""
return line.slice(line.indexOf("{"))
}
check("every severity has a shape rule",SEVERITIES.every((name)=>shape(name).length>2))
check("the five shapes differ, so severity reads without colour",new Set(SEVERITIES.map(shape)).size===5,SEVERITIES.map(shape).join(" | "))
check("critical is a diamond and high is a triangle",/clip-path:polygon\(50% 0,100% 50%,50% 100%,0 50%\)/.test(shape("critical"))&&/clip-path:polygon\(50% 0,100% 100%,0 100%\)/.test(shape("high")))
check("info is a ring",/background:transparent/.test(shape("info"))&&/box-shadow:inset/.test(shape("info")))
function icon(name){
const line=rules.find((text)=>text.indexOf('.state-pill[data-state="'+name+'"]::before')===0&&text.indexOf("mask-image")!==-1)||""
const match=/mask-image:url\(\.\.\/\.\.\/Assets\/icons\/([a-z-]+\.svg)\)/.exec(line)
return match?match[1]:""
}
check("every state has an icon",STATES.every((name)=>icon(name)),STATES.map(icon).join(","))
check("the six state icons differ",new Set(STATES.map(icon)).size===6,STATES.map(icon).join(","))
check("every state icon is a local file",STATES.every((name)=>fs.existsSync(path.join(ROOT,"Assets","icons",icon(name)))))
check("nothing loads from the network",!/https?:\/\//.test(CSS))
check("pills carry a text label next to the mark",/\.sev-pill,\.state-pill\{[^}]*display:inline-flex[^}]*color:var\(--status-ink\)/.test(CSS))
check("the existing pills get the shared marks",[".rpg-sev-critical i",".dash-pill.sev-critical::before",".mf-severity-high::before",".chh-pill.chh-bad::before",".chh-pill.chh-live::before",".dash-pill.run::before"].every((selector)=>CSS.indexOf(selector)!==-1))
const pulse=rules.find((line)=>line.indexOf("animation:statusPulseOnce")!==-1)||""
check("critical pulses once for 600 ms and never loops",/animation:statusPulseOnce 600ms ease-out 1\}/.test(pulse)&&!/infinite/.test(CSS))
check("the pulse is off under Reduce",pulse.indexOf('html:not([data-motion="reduce"])')===0&&pulse.split(",").every((part)=>part.indexOf('html:not([data-motion="reduce"])')===0))
const frames=rules.find((line)=>line.indexOf("@keyframes statusPulseOnce")===0)||""
check("the pulse animates opacity only",(frames.match(/[a-z-]+(?=:)/g)||[]).every((property)=>property==="opacity")&&frames.length>0)
check("status.css keeps one rule per line",rules.every((line)=>/^(@keyframes [A-Za-z]+\{.*\}|[^{}]+\{[^{}]*\})$/.test(line)),rules.find((line)=>!/^(@keyframes [A-Za-z]+\{.*\}|[^{}]+\{[^{}]*\})$/.test(line)))
check("status.css has no raw viewport units",!/\d(vw|vh)\b/.test(CSS))
check("status.css has no long dash",!/[\u2013\u2014]/.test(CSS))
console.log("status_language: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
