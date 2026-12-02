const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","settings.js"),"utf8")
const html=fs.readFileSync(path.join(ROOT,"UI","pages","settings.html"),"utf8")
function functionSource(name){
const start=source.indexOf("\nfunction "+name+"(")
if(start<0)throw new Error("missing "+name)
const end=source.indexOf("\nfunction ",start+1)
return source.slice(start,end<0?undefined:end)
}
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
function element(){return {checked:false,value:"",disabled:false}}
function harness(state){
const calls=[],statuses=[],prompts=[]
const elements={setJobNotifyToggle:element(),setJobNotifyThreshold:element()}
const environment={
setState:{backupSelected:new Set(state.selected||[]),backups:[{path:"/b/x.loyabak",name:"x.loyabak"}]},
document:{getElementById:(id)=>elements[id]},
bridgeResolve:()=>true,
bridgeCall:(name,args)=>{calls.push([name,args])
if(name==="backup.needs_pin")return Promise.resolve(state.check||{encrypted:true,protect:"pin",needs_pin:false})
if(name==="backup.pick_restore")return Promise.resolve(state.picked||null)
if(name==="backup.verify")return Promise.resolve(state.verify)
if(name==="security.verify_audit_chain")return Promise.resolve(state.chain)
if(name==="security.audit_log")return Promise.resolve([])
if(name==="alerts.settings")return Promise.resolve({enabled:true,threshold_seconds:300})
if(name==="alerts.save_settings"){if(state.saveError)return Promise.reject(new Error(state.saveError));return Promise.resolve(Object.assign({enabled:true,threshold_seconds:120},args[0]))}
return Promise.resolve(null)},
setPromptPin:(title,message)=>{prompts.push([title,message]);return Promise.resolve(state.pin===undefined?null:state.pin)},
setPromptBackupPassword:(title)=>{prompts.push([title]);return Promise.resolve(state.password?{password:state.password}:null)},
setStatus:(id,message,error)=>statuses.push([id,message,!!error]),
setLoadAuditLog:()=>{},
setFmtAuditWhen:(value)=>value
}
const names=Object.keys(environment)
const code=["setAuditChainLine","setAuditChainText","setDoVerifyAuditChain","setVerifyCredentials","setBackupVerifyText","setDoVerifyBackup","setApplyJobNotify","setLoadJobNotifySettings","setDoSaveJobNotify"].map(functionSource).join("\n")
const module=new Function(...names,code+"\n;return{setDoVerifyAuditChain,setDoVerifyBackup,setLoadJobNotifySettings,setDoSaveJobNotify,setBackupVerifyText}")(...names.map((name)=>environment[name]))
return {module,calls,statuses,prompts,elements}
}
async function settle(){for(let index=0;index<8;index++)await tick()}
async function main(){
for(const id of ["setAuditVerifyBtn","setAuditVerifyStatus","setBkVerifyBtn","setJobNotifyToggle","setJobNotifyThreshold","setJobNotifySaveBtn","setJobNotifyStatus"])check("html has "+id,html.includes(`id="${id}"`))
check("verify button sits next to restore",/id="setBkRestoreBtn">[^<]*<\/button><button type="button" class="set-btn" id="setBkVerifyBtn">/.test(html))
const intact=harness({chain:{ok:true,file:{available:true,chained:4,legacy:1,problem_count:0,problems:[]},table:{available:false,reason:"Encryption at rest is off, so there is no encrypted audit table."}}})
await intact.module.setDoVerifyAuditChain();await settle()
const last=intact.statuses[intact.statuses.length-1]
check("intact chain reads clearly",last[0]==="setAuditVerifyStatus"&&!last[2]&&last[1].startsWith("The audit log is intact.")&&last[1].includes("File: 4 chained, 1 older."),JSON.stringify(last))
const broken=harness({chain:{ok:false,file:{available:true,chained:3,legacy:0,problem_count:1,problems:[{text:"This entry was changed after it was written.",event:"unlock",ts:"t1"}]},table:{available:false,reason:"x"}}})
await broken.module.setDoVerifyAuditChain();await settle()
const brokenLast=broken.statuses[broken.statuses.length-1]
check("broken chain is an error with the first problem",brokenLast[2]&&brokenLast[1].includes("1 problem")&&brokenLast[1].includes("First problem: This entry was changed after it was written. (unlock, t1)"),JSON.stringify(brokenLast))
const selected=harness({selected:["/b/x.loyabak"],pin:"482193",verify:{ok:true,name:"x.loyabak",files:12,database:"ok",key_file:"ok",settings:"ok",problems:[],notes:[]}})
await selected.module.setDoVerifyBackup();await settle()
const verifyCall=selected.calls.find((call)=>call[0]==="backup.verify")
check("selected backup verified with the PIN",verifyCall&&verifyCall[1][0]==="/b/x.loyabak"&&verifyCall[1][1]==="482193"&&verifyCall[1][2]===null,JSON.stringify(selected.calls))
check("PIN prompt says check, not restore",selected.prompts.length===1&&selected.prompts[0][1].includes("check"),JSON.stringify(selected.prompts))
const okStatus=selected.statuses[selected.statuses.length-1]
check("good backup result",!okStatus[2]&&okStatus[1].includes("no problems found")&&okStatus[1].includes("12 files"),JSON.stringify(okStatus))
const picked=harness({picked:{path:"/d/other.loyabak",name:"other.loyabak"},check:{encrypted:true,protect:"password",needs_password:true},password:"long backup password",verify:{ok:false,name:"other.loyabak",problems:["Wrong password."]}})
await picked.module.setDoVerifyBackup();await settle()
const pickedCall=picked.calls.find((call)=>call[0]==="backup.verify")
check("nothing selected picks a file and asks the password",picked.calls[0][0]==="backup.pick_restore"&&pickedCall&&pickedCall[1][2]==="long backup password"&&pickedCall[1][1]===null,JSON.stringify(picked.calls))
const badStatus=picked.statuses[picked.statuses.length-1]
check("bad backup result is an error",badStatus[2]&&badStatus[1]==="other.loyabak has 1 problem: Wrong password.",JSON.stringify(badStatus))
const cancelled=harness({selected:["/b/x.loyabak"]})
await cancelled.module.setDoVerifyBackup();await settle()
check("cancelled PIN prompt never verifies",!cancelled.calls.some((call)=>call[0]==="backup.verify")&&cancelled.statuses.some((status)=>status[1]==="Check cancelled."))
const jobs=harness({})
await jobs.module.setLoadJobNotifySettings();await settle()
check("job settings load",jobs.elements.setJobNotifyToggle.checked===true&&jobs.elements.setJobNotifyThreshold.value==="300")
jobs.elements.setJobNotifyThreshold.value="45"
await jobs.module.setDoSaveJobNotify();await settle()
const saveCall=jobs.calls.find((call)=>call[0]==="alerts.save_settings")
check("job settings save the threshold",saveCall&&saveCall[1][0].enabled===true&&saveCall[1][0].threshold_seconds===45,JSON.stringify(saveCall))
jobs.elements.setJobNotifyThreshold.value="abc"
const before=jobs.calls.length
await jobs.module.setDoSaveJobNotify();await settle()
check("bad threshold is refused before the bridge",jobs.calls.length===before&&jobs.statuses[jobs.statuses.length-1][2])
const refused=harness({saveError:"The threshold must be between 10 seconds and 24 hours."})
refused.elements.setJobNotifyToggle.checked=true;refused.elements.setJobNotifyThreshold.value="5"
await refused.module.setDoSaveJobNotify();await settle()
const refusedStatus=refused.statuses[refused.statuses.length-1]
check("bridge range error is shown",refusedStatus[2]&&refusedStatus[1].includes("between 10 seconds"),JSON.stringify(refusedStatus))
console.log(`${passed} passed, ${failed} failed`)
process.exit(failed?1:0)
}
main()
