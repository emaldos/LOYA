const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","ai.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const start=source.indexOf("function aiFillForTerminal(")
const end=source.indexOf("function aiSaveReplyToNote(")
check("ai: the value helpers are in ai.js",start>0&&end>start)
const helpers=source.slice(start,end)
const LoyaElements=require("../../UI/js/components/elements.js")
const Picker=require("../../UI/js/components/value-picker-model.js")
function load(picker,liveBadgeHide){return new Function("LoyaValuePicker","LoyaElements","liveBadgeHide",helpers+";return {aiFillForTerminal,aiShownFilled}")(picker,LoyaElements,liveBadgeHide)}
;(async()=>{
const asked=[]
const picker={resolveForRun:(texts,options)=>{asked.push([texts,options]);return Promise.resolve(picker.answer)},hideSecrets:Picker.hideSecrets,answer:null}
const api=load(picker,undefined)
picker.answer={map:{ipv4:"10.0.0.6",password:"Winter1"},names:["IPv4"],secretValues:["Winter1"],each:null}
const filled=await api.aiFillForTerminal("nmap {IPv4} -p {Password} {Port}","/run",()=>Promise.resolve("never"))
eq("ai: a run goes through the value picker without a loop and with its own action label",asked[0],[["nmap {IPv4} -p {Password} {Port}"],{title:"/run",mode:"command",allowEach:false,runLabel:"Use these values"}])
eq("ai: the chosen values fill the command, open elements stay open",filled.text,"nmap 10.0.0.6 -p Winter1 {Port}")
eq("ai: the notice hides the secret values",api.aiShownFilled(filled,"raw"),"nmap 10.0.0.6 -p "+Picker.MASK+" {Port}")
picker.answer=null
eq("ai: a cancelled card stages nothing",await api.aiFillForTerminal("x {IPv4}","AI suggestion",()=>Promise.resolve("never")),null)
const old=load(undefined,(text)=>"hidden:"+text)
const fallback=await old.aiFillForTerminal("x {IPv4}","/run",()=>Promise.resolve("x 10.0.0.9"))
eq("ai: without the picker the old path is kept",[fallback,old.aiShownFilled(fallback,"x {IPv4}")],[{text:"x 10.0.0.9",resolution:null},"hidden:x 10.0.0.9"])
eq("ai: without a badge helper and without the picker the raw command is shown",load(undefined,undefined).aiShownFilled({text:"x secret",resolution:null},"x {Password}"),"x {Password}")
const runBranch=source.slice(source.indexOf('if(name==="run"){'),source.indexOf('if(name==="target"){'))
check("ai: /run stages the picked values, the strict fill is only the fallback",runBranch.includes('aiFillForTerminal(raw,"/run",()=>bridgeCall("ai.resolve_placeholders",[raw])')&&runBranch.includes("termStageCommand(filled.text)"))
const replyBranch=source.slice(source.indexOf("function aiReplyActions("),start)
check("ai: To terminal stages the picked values",replyBranch.includes('aiFillForTerminal(plain,"AI suggestion",()=>Promise.resolve(plain))')&&replyBranch.includes("termStageCommand(filled.text)"))
check("ai: the new code has no blank lines, comments or dashes",!/\n\s*\n/.test(helpers)&&!/^\s*\/\//m.test(helpers)&&![8211,8212].some((code)=>(helpers+fs.readFileSync(__filename,"utf8")).includes(String.fromCharCode(code))))
})().catch((error)=>check("the asynchronous checks finished",false,error&&error.stack)).then(()=>{
console.log("ai_values: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
