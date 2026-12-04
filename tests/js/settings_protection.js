const path=require("path"),fs=require("fs"),vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":"  ->  "+JSON.stringify(extra)))}}
const html=read("UI","pages","settings.html")
const source=read("UI","js","pages","settings.js")
const security=html.split('data-tab-panel="security"')[1].split('data-tab-panel="teamchat"')[0]
check("html: one Protection choice with three levels",/id="setProtectionChoice" role="radiogroup"/.test(security)&&["off","pin","encrypted"].every((level)=>security.includes('name="setProtectionLevel" value="'+level+'"')))
check("html: the old switches are gone",!/id="setLockToggle"|id="setEncToggle"|id="setPinStatus"|id="setEncStatus"/.test(html))
check("html: PIN + encryption is marked recommended",/Password \+ encryption<span class="set-protection-badge">Recommended<\/span>/.test(security))
check("html: PIN lock says plainly what it does not stop",/stops someone at your screen, not someone who copies the files/.test(security))
check("html: each level has one plain line",(security.match(/class="set-protection-text"/g)||[]).length===3)
check("html: one Change PIN button and an auto-lock row",/id="setPinBtn">Change password</.test(security)&&/id="setAutoLockRow"/.test(security))
check("js: every radio is wired to the change flow",source.includes(`document.querySelectorAll('input[name="setProtectionLevel"]').forEach((radio)=>radio.addEventListener("change",setDoChangeProtection))`))
const pick=(name)=>{const start=source.indexOf("function "+name+"(");if(start<0)throw new Error("missing "+name);const next=source.indexOf("\nfunction ",start+1);return source.slice(start,next>0?next:undefined).split("\nconst SET_RUN_BEHAVIOUR_FIELDS")[0]}
const levelsLine=source.split("\n").find((line)=>line.startsWith("const SET_PROTECTION_LEVELS="))
function makeClassList(){const names=new Set();return {names,add:(n)=>names.add(n),remove:(n)=>names.delete(n),toggle:(n,on)=>{if(on===undefined)on=!names.has(n);if(on)names.add(n);else names.delete(n)},contains:(n)=>names.has(n)}}
function makeWorld(){
const elements={}
const element=(id)=>elements[id]||(elements[id]={id,textContent:"",value:"",classList:makeClassList()})
const radios=["off","pin","encrypted"].map((value)=>({value,checked:false,disabled:false}))
const options=["off","pin","encrypted"].map((level)=>({dataset:{level},classList:makeClassList()}))
const world={statuses:[],prompts:[],answers:[],calls:[],status:{pin_set:false,enc_enabled:false,protection_level:"off",crypto_available:true,enc_min_pin:10,auto_lock_minutes:5,audit_expiry:{}},results:{}}
const sandbox={setState:{},console,Promise,
document:{getElementById:element,querySelectorAll:(selector)=>selector.includes("setProtectionLevel")?radios:selector===".set-protection-option"?options:[],querySelector:(selector)=>selector.includes(":checked")?radios.find((r)=>r.checked)||null:null},
setStatus:(id,text,error)=>world.statuses.push([id,text,!!error]),
setApplyAuditExpiry:()=>{},setLoadAuditLog:()=>{},
setPromptPin:(title,message,confirm,skip,minLength)=>{world.prompts.push({title,message,confirm:!!confirm,minLength:minLength||0});const next=world.answers.shift();return Promise.resolve(next===undefined?null:next)},
bridgeCall:(method,args)=>{world.calls.push([method,args||[]]);if(method==="security.status")return Promise.resolve(Object.assign({},world.status));const result=world.results[method];if(result instanceof Error)return Promise.reject(result);return Promise.resolve(result===undefined?"ok":result)}}
vm.createContext(sandbox)
const names=["setProtectionLevelOf","setProtectionShowsAutoLock","setProtectionStateText","setApplyProtection","setLoadSecurity","setProtectionPlan","setProtectionAsk","setProtectionChosen","setProtectionSnapBack","setDoChangeProtection","setDoSetPin"]
vm.runInContext(levelsLine+"\n"+names.map(pick).join("\n")+"\n"+names.map((n)=>"this."+n+"="+n).join(";"),sandbox)
world.sandbox=sandbox;world.radios=radios;world.element=element;world.options=options
world.choose=(level)=>{radios.forEach((r)=>{r.checked=r.value===level})}
world.checked=()=>{const on=radios.find((r)=>r.checked);return on?on.value:null}
return world
}
const base=makeWorld().sandbox
check("level: nothing set is Off",base.setProtectionLevelOf({pin_set:false,enc_enabled:false})==="off")
check("level: PIN set without encryption is PIN lock",base.setProtectionLevelOf({pin_set:true,enc_enabled:false,app_lock_enabled:false})==="pin")
check("level: PIN set with encryption on is PIN + encryption",base.setProtectionLevelOf({pin_set:true,enc_enabled:true,app_lock_enabled:false})==="encrypted")
check("level: the backend level wins when it is known",base.setProtectionLevelOf({protection_level:"pin",pin_set:true,enc_enabled:false})==="pin"&&base.setProtectionLevelOf({protection_level:"bogus",pin_set:true,enc_enabled:true})==="encrypted")
check("level: no status means Off",base.setProtectionLevelOf(null)==="off")
check("auto-lock shows only for the PIN levels",!base.setProtectionShowsAutoLock("off")&&base.setProtectionShowsAutoLock("pin")&&base.setProtectionShowsAutoLock("encrypted"))
async function settle(){for(let i=0;i<30;i++)await new Promise((resolve)=>setImmediate(resolve))}
async function main(){
let w=makeWorld()
w.status=Object.assign(w.status,{pin_set:true,enc_enabled:true,protection_level:"encrypted",enc_file_exists:true})
await w.sandbox.setLoadSecurity()
check("load: the real level is checked",w.checked()==="encrypted"&&w.sandbox.setState.protectionLevel==="encrypted")
check("load: auto-lock row and Change PIN show for a PIN level",!w.element("setAutoLockRow").classList.contains("hidden")&&!w.element("setPinBtn").classList.contains("hidden"))
check("load: the chosen card is highlighted",w.options.find((o)=>o.dataset.level==="encrypted").classList.contains("active")&&!w.options.find((o)=>o.dataset.level==="off").classList.contains("active"))
check("load: state line names the encryption",/SQLCipher/.test(w.element("setProtectionState").textContent))
w.status=Object.assign(w.status,{pin_set:false,enc_enabled:false,protection_level:"off"})
await w.sandbox.setLoadSecurity()
check("load Off: auto-lock row and Change PIN are hidden",w.element("setAutoLockRow").classList.contains("hidden")&&w.element("setPinBtn").classList.contains("hidden"))
const plan=base.setProtectionPlan
check("plan: Off to PIN lock asks for a new PIN of 4 with confirm",plan("off","pin",10).ask==="new"&&plan("off","pin",10).minLength===4)
check("plan: Off to encryption asks for a new password of 10 and says it is asked at every start",plan("off","encrypted",10).ask==="new"&&plan("off","encrypted",10).minLength===10&&/every start/.test(plan("off","encrypted",10).message))
check("plan: PIN lock to encryption asks for the current PIN and upgrades a short one",plan("pin","encrypted",10).ask==="current"&&plan("pin","encrypted",10).upgradeBelow===10)
check("plan: encryption to PIN lock asks for the PIN and mentions the backup",plan("encrypted","pin",10).ask==="current"&&/backup/.test(plan("encrypted","pin",10).message)&&/decrypts/.test(plan("encrypted","pin",10).message))
check("plan: any PIN level to Off asks for the current PIN and says the PIN goes",["pin","encrypted"].every((from)=>plan(from,"off",10).ask==="current"&&/removes/.test(plan(from,"off",10).message)))
check("plan: no change needs no plan",plan("pin","pin",10)===null)
async function run(from,to,status,answers,result){
const world=makeWorld()
world.status=Object.assign(world.status,status)
await world.sandbox.setLoadSecurity()
world.answers=answers.slice()
if(result!==undefined)world.results["security.set_protection"]=result
world.choose(to)
const done=await world.sandbox.setDoChangeProtection()
await settle()
world.done=done
world.sent=world.calls.filter((c)=>c[0]==="security.set_protection").map((c)=>c[1])
return world
}
const offStatus={pin_set:false,enc_enabled:false,protection_level:"off"}
const pinStatus={pin_set:true,enc_enabled:false,protection_level:"pin"}
const encStatus={pin_set:true,enc_enabled:true,protection_level:"encrypted",enc_file_exists:true}
w=await run("off","encrypted",offStatus,["4821937650"])
check("Off to encryption: one confirm prompt with a 10 minimum",w.prompts.length===1&&w.prompts[0].confirm&&w.prompts[0].minLength===10,w.prompts)
check("Off to encryption: one backend call with the new PIN",JSON.stringify(w.sent)===JSON.stringify([["encrypted",null,"4821937650"]]),w.sent)
check("Off to encryption: working text shows first",w.statuses.some((s)=>s[1]==="Encrypting the database..."))
w=await run("off","pin",offStatus,["4821"])
check("Off to PIN lock: confirm prompt with a 4 minimum",w.prompts.length===1&&w.prompts[0].confirm&&w.prompts[0].minLength===4)
check("Off to PIN lock: backend gets the new PIN",JSON.stringify(w.sent)===JSON.stringify([["pin",null,"4821"]]))
w=await run("pin","encrypted",pinStatus,["4821937650"])
check("PIN lock to encryption: asks for the current PIN only",w.prompts.length===1&&!w.prompts[0].confirm&&JSON.stringify(w.sent)===JSON.stringify([["encrypted","4821937650",null]]),[w.prompts,w.sent])
w=await run("pin","encrypted",pinStatus,["4821","4821937650"])
check("PIN lock to encryption with a short PIN: asks for a longer new one",w.prompts.length===2&&w.prompts[1].confirm&&w.prompts[1].minLength===10&&JSON.stringify(w.sent)===JSON.stringify([["encrypted","4821","4821937650"]]),[w.prompts,w.sent])
w=await run("encrypted","pin",encStatus,["4821937650"])
check("encryption to PIN lock: asks for the PIN, then decrypts",w.prompts.length===1&&w.prompts[0].title==="Turn off encryption"&&JSON.stringify(w.sent)===JSON.stringify([["pin","4821937650",null]]))
w=await run("encrypted","off",encStatus,["4821937650"])
check("encryption to Off: one prompt, one call",w.prompts.length===1&&w.prompts[0].title==="Turn protection off"&&JSON.stringify(w.sent)===JSON.stringify([["off","4821937650",null]]))
w=await run("pin","off",pinStatus,["4821"])
check("PIN lock to Off: asks for the current PIN",w.prompts.length===1&&!w.prompts[0].confirm&&JSON.stringify(w.sent)===JSON.stringify([["off","4821",null]]))
w=await run("pin","off",pinStatus,[])
check("cancel: nothing is sent and the choice snaps back",w.sent.length===0&&w.checked()==="pin"&&w.done===false)
w=await run("pin","encrypted",pinStatus,["4821937650"],new Error("Wrong password."))
check("wrong PIN: the choice snaps back to the real level",w.checked()==="pin"&&w.sandbox.setState.protectionLevel==="pin")
check("wrong PIN: the error shows",w.statuses.some((s)=>s[2]&&s[1]==="Wrong password."),w.statuses)
check("wrong PIN: the radios are usable again",w.radios.every((r)=>!r.disabled)&&!w.sandbox.setState.protectionBusy)
w=await run("pin","encrypted",pinStatus,["4821937650"],new Error("sqlcipher3 is not installed, so the database cannot be encrypted."))
check("sqlcipher missing: snaps back and shows why",w.checked()==="pin"&&w.statuses.some((s)=>s[2]&&/sqlcipher3/.test(s[1])))
w=await run("off","pin",Object.assign({},offStatus,{crypto_available:false}),["4821"])
check("cryptography missing: no prompt, no call, snaps back to Off with the error",w.prompts.length===0&&w.sent.length===0&&w.checked()==="off"&&w.statuses.some((s)=>s[2]&&/cryptography/.test(s[1])))
w=makeWorld()
w.status=Object.assign(w.status,encStatus)
w.answers=["4821937650","123456"]
await w.sandbox.setDoSetPin()
await settle()
const pinCall=w.calls.find((c)=>c[0]==="security.set_pin")
check("Change PIN: current then new with the encryption minimum",w.prompts.length===2&&w.prompts[0].title==="Change password"&&w.prompts[1].minLength===10&&pinCall&&JSON.stringify(pinCall[1])===JSON.stringify(["123456","4821937650"]),[w.prompts,pinCall])
const focused=[],flashes=new Set(),flashed=[]
const group={closest:()=>null,querySelector:(selector)=>selector==="input:checked"?checkedRadio:null,classList:{add:(n)=>{flashes.add(n);flashed.push(n)},remove:(n)=>flashes.delete(n)},scrollIntoView(){this.scrolled=true},focus(){focused.push("group")}}
const checkedRadio={focus(){focused.push("radio")}}
const queried=[]
const linkBox={goToPage:()=>Promise.resolve(),setSwitchTab:()=>{},setTimeout:(run)=>run,document:{querySelector:(selector)=>{queried.push(selector);if(/data-tab=/.test(selector))return {};return selector==="#setProtectionChoice"?group:null}}}
vm.createContext(linkBox)
vm.runInContext(pick("openSettingsTab")+"\nthis.openSettingsTab=openSettingsTab",linkBox)
const opened=await linkBox.openSettingsTab("security",{focus:"#setEncToggle"})
check("deep link: setEncToggle maps to the Protection control",opened===true&&queried.includes("#setProtectionChoice")&&!queried.includes("#setEncToggle"),queried)
check("deep link: the chosen level gets focus and the group is highlighted",focused.join()==="radio"&&group.scrolled&&flashed.includes("set-target-flash"))
console.log((failed?"FAIL":"PASS")+" settings_protection: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL settings_protection: "+(error&&error.stack||error));process.exit(1)})
