const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const CSS=fs.readFileSync(path.join(ROOT,"UI","css","terminal.css"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const SECRET="FakeExamplePw2"
const HASH="$6$fakesalt$"+"F".repeat(86)
const FINDS=[{kind:"password",username:"fakeroot",secret:SECRET,masked:"F********",length:14,hash_type:"",hashcat_mode:null,confidence:"",found_as:"password flag"},{kind:"hash",username:"fakeroot",secret:HASH,masked:"$6$f...FFFF",length:HASH.length,hash_type:"sha512crypt",hashcat_mode:1800,confidence:"high",found_as:"password hash"}]
const TARGETS=[{id:"t-one",name:"fake-web",status:"not_used"},{id:"t-live",name:"fake-dc",status:"live"}]
const calls=[]
const toasts=[]
let modal=null,closed=0
let detectReply={items:FINDS,count:2}
function bridgeCall(pathName,args){
calls.push({path:pathName,args:args||[]})
if(pathName==="terminal.detect_credentials")return Promise.resolve(detectReply)
if(pathName==="targets.targets")return Promise.resolve(TARGETS)
if(pathName==="loot.add_detected")return Promise.resolve({added:args[0].length,duplicates:0,items:[]})
return Promise.resolve(null)
}
function fakeElement(){
const parts={}
const el={className:"",innerHTML:"",boxes:null,classList:{add(){}},
querySelector(selector){
if(selector==="#termLootTarget"){const selected=/<option value="([^"]*)" selected>/.exec(el.innerHTML);return {value:el.targetValue!==undefined?el.targetValue:(selected?selected[1]:"")}}
if(!parts[selector])parts[selector]={disabled:false,listeners:{},addEventListener(type,fn){this.listeners[type]=fn},click(){if(this.listeners.click)this.listeners.click()}}
return parts[selector]
},
querySelectorAll(){
if(!el.boxes){el.boxes=[];const rx=/data-loot-index="(\d+)"/g;let found;while((found=rx.exec(el.innerHTML)))el.boxes.push({checked:true,dataset:{lootIndex:found[1]}})}
return el.boxes
}}
return el
}
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},createElement:()=>fakeElement(),body:{appendChild(){}}},
window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall,showToast:(text,kind)=>toasts.push([text,kind||""]),showStatusIsland(){},appConfirm:()=>Promise.resolve(false),
openModal:(el)=>{modal=el},closeModal:()=>{closed++}}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState",context,{filename:"terminal.js"})
let renders=0
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho"])context[name]=()=>{}
context.termRenderSession=()=>{renders++}
const api=(name)=>context[name]||(()=>{throw new Error(name+" is missing")})
const safe=(fn)=>{try{return fn()}catch(error){return "error: "+error.message}}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
function closest(map){return (selector)=>map[selector]||null}
async function main(){
eq("no finds, no chip",safe(()=>api("termJobLootChipHtml")({jobId:"j0"})),"")
eq("an empty find list, no chip",safe(()=>api("termJobLootChipHtml")({jobId:"j0",lootFinds:[]})),"")
const chipTwo=safe(()=>api("termJobLootChipHtml")({jobId:"j1",lootFinds:FINDS}))
check("two finds offer to save them",chipTwo.indexOf(">Found 2 credentials: save to loot?</span>")>=0&&chipTwo.indexOf('data-job-loot="j1"')>=0,chipTwo)
check("one find uses the singular",safe(()=>api("termJobLootChipHtml")({jobId:"j1",lootFinds:FINDS.slice(0,1)})).indexOf(">Found 1 credential: save to loot?<")>=0)
check("a saved job says so",safe(()=>api("termJobLootChipHtml")({jobId:"j1",lootFinds:FINDS,lootSaved:2})).indexOf('class="term-job-block-loot saved"')>=0)
check("the chip escapes the job id",safe(()=>api("termJobLootChipHtml")({jobId:'x"><b>',lootFinds:FINDS})).indexOf("<b>")<0)
const blockHtml=safe(()=>api("termJobBlockOpenHtml")({jobId:"j1",command:"mysql",startedAt:1,endedAt:2,exitCode:0,folded:false,lootFinds:FINDS}))
check("the finished job block carries the chip",blockHtml.indexOf("term-job-block-loot")>=0,blockHtml)
check("the job block never carries a secret",blockHtml.indexOf(SECRET)<0&&blockHtml.indexOf(HASH)<0)
check("a block without finds has no chip",safe(()=>api("termJobBlockOpenHtml")({jobId:"j2",command:"ls",startedAt:1,endedAt:2,exitCode:0,folded:false})).indexOf("term-job-block-loot")<0)
const command="mysql -u fakeroot -p "+SECRET
const output="$ "+command+"\nfakeroot:"+HASH+":19000:0:99999:7:::\n"
const tab={sessionId:"s1",shellId:"bash",history:[],historyIdx:null,buffer:"older output\n"+output,visible:"",pendingRaw:"",listings:[],jobHistory:[],renderVersion:0,cwd:"/tmp",lastExitCode:null}
const job={jobId:"job-1",command,startIdx:13,startedAt:1}
tab.jobHistory.push({jobId:"job-1",command,startIdx:13,endIdx:null,startedAt:1,endedAt:null,exitCode:null,folded:false})
tab.activeJob=job
context.__termState.tabs=[tab]
context.__termState.activeId="s1"
safe(()=>api("termResolveJob")(tab,{jobId:"job-1",exitCode:0,cwd:"/tmp"}))
const detectCall=calls.find((c)=>c.path==="terminal.detect_credentials")
check("a finished job is scanned for credentials",!!detectCall,JSON.stringify(calls.map((c)=>c.path)))
eq("the scan gets this job's output and command",detectCall?detectCall.args:null,[output,command])
await flush()
const record=tab.jobHistory[0]
eq("the finds are kept on the job record",record.lootFinds&&record.lootFinds.length,2)
check("the job block is redrawn with the chip",renders>0&&tab.renderVersion>0)
check("nothing is saved without the click",!calls.some((c)=>c.path.indexOf("loot.")===0))
const finishCall=calls.find((c)=>c.path==="terminal.job_finish")
check("the job row update carries no secret",!!finishCall&&JSON.stringify(finishCall.args).indexOf(SECRET)<0,JSON.stringify(finishCall))
calls.length=0
detectReply={items:[],count:0}
const quietTab={sessionId:"s2",shellId:"bash",history:[],buffer:"ls\nfile\n",listings:[],jobHistory:[{jobId:"job-2",command:"ls",startIdx:0,endIdx:null,startedAt:1,endedAt:null,exitCode:null,folded:false}],renderVersion:0,cwd:"/tmp",activeJob:{jobId:"job-2",command:"ls",startIdx:0,startedAt:1}}
context.__termState.tabs=[tab,quietTab]
safe(()=>api("termResolveJob")(quietTab,{jobId:"job-2",exitCode:0,cwd:"/tmp"}))
await flush()
check("a job with nothing found gets no finds",!quietTab.jobHistory[0].lootFinds)
calls.length=0
safe(()=>api("termResolveJob")(tab,{jobId:"job-late",exitCode:0,cwd:"/tmp"}))
check("a late marker for another job does not scan",!calls.some((c)=>c.path==="terminal.detect_credentials"))
let toggled=0
context.termToggleJobBlock=()=>{toggled++}
const chipEl={dataset:{jobLoot:"job-1"}}
safe(()=>api("termHandleOutputClick")({target:{closest:closest({".term-job-block-loot":chipEl,".term-job-block-head":{closest:()=>({dataset:{jobBlock:"job-1"}})}})},stopPropagation(){}}))
await flush();await flush()
eq("clicking the chip does not fold the block",toggled,0)
check("clicking the chip opens the review",!!modal&&/term-loot-modal/.test(modal.className))
check("the review lists the targets",calls.some((c)=>c.path==="targets.targets"))
const html=modal?modal.innerHTML:""
check("the live target is preselected",html.indexOf('<option value="t-live" selected>fake-dc (live)</option>')>=0,html)
check("an engagement wide choice is offered",html.indexOf('<option value="">No target (whole engagement)</option>')>=0)
check("the review shows masked values",html.indexOf("F********")>=0&&html.indexOf("$6$f...FFFF")>=0)
check("the review never shows the secret",html.indexOf(SECRET)<0&&html.indexOf(HASH)<0)
check("the review shows the hash type guess",html.indexOf("sha512crypt (hashcat 1800)")>=0)
check("every row has an include toggle, on by default",(html.match(/<input type="checkbox" data-loot-index="\d+" checked>/g)||[]).length===2)
check("nothing is saved by opening the review",!calls.some((c)=>c.path.indexOf("loot.")===0))
modal.querySelector("#termLootCancel").click()
check("cancel closes and saves nothing",closed===1&&!calls.some((c)=>c.path.indexOf("loot.")===0))
modal.querySelectorAll("#termLootList input[type=checkbox]")[0].checked=false
modal.querySelector("#termLootSave").click()
await flush()
const saveCall=calls.find((c)=>c.path==="loot.add_detected")
check("save sends the included items only",!!saveCall&&saveCall.args[0].length===1,JSON.stringify(saveCall))
eq("save sends the value, kind and hash type",saveCall?saveCall.args[0][0]:null,{kind:"hash",username:"fakeroot",secret:HASH,hash_type:"sha512crypt",hashcat_mode:1800})
eq("save goes to the chosen target with the command",saveCall?saveCall.args.slice(1):null,["t-live",command])
eq("the chip then says it was saved",tab.jobHistory[0].lootSaved,1)
check("a toast confirms the save",toasts.some((t)=>t[0]==="Saved 1 to loot"),JSON.stringify(toasts))
check("the modal closes after saving",closed===2)
calls.length=0;modal=null
await api("termOpenLootReview")("job-1")
modal.targetValue=""
modal.querySelectorAll().forEach((box)=>{box.checked=false})
modal.querySelector("#termLootSave").click()
await flush()
check("saving with nothing selected saves nothing",!calls.some((c)=>c.path==="loot.add_detected")&&toasts.some((t)=>t[0]==="Nothing selected"))
modal.querySelectorAll()[1].checked=true
modal.querySelector("#termLootSave").click()
await flush()
const engagementSave=calls.find((c)=>c.path==="loot.add_detected")
eq("no target saves for the whole engagement",engagementSave?engagementSave.args[1]:null,"")
check("the CSS styles the chip and the review rows",/^\.term-job-block-loot\{[^\n]*\}$/m.test(CSS)&&/^\.term-loot-row\{[^\n]*\}$/m.test(CSS))
check("the review list height is zoom aware",/^\.term-loot-list\{max-height:calc\(46vh\*var\(--ui-vu\)\)\}$/m.test(CSS))
console.log("terminal_loot: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
}
main().catch((error)=>{console.log("  FAIL  "+error.stack);process.exit(1)})
