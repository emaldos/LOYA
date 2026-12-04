const path=require("path"),fs=require("fs"),vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":"  ->  "+JSON.stringify(extra)))}}
const strength=require(path.join(ROOT,"UI","js","components","password-strength.js"))
const level=(text,leaked)=>strength.passwordStrength(text,leaked).level
check("digits only is weak, even when long",level("123456")==="weak"&&level("12345678901234567890")==="weak")
check("short mixed is weak",level("Ab3$xyz")==="weak")
check("10 with mixed classes is okay",level("blue-otter7")==="okay"&&level("Tr0ub4dor&")==="okay")
check("10 letters only is weak",level("abcdefghij")==="weak")
check("14 or more is strong",level("correct horse battery")==="strong"&&level("abcdefghijklmn")==="strong")
check("a leaked password is always weak",level("correct horse battery",true)==="weak")
check("empty is weak",level("")==="weak")
check("labels and advice",strength.passwordStrength("blue-otter7").label==="Okay"&&/14 or more/.test(strength.passwordStrength("blue-otter7").advice)&&/Digits only/.test(strength.passwordStrength("4821937650").advice))
check("leak warning text",strength.PASSWORD_LEAK_WARNING==="This password is in the rockyou list of leaked passwords. Attackers try it first; pick something stronger.")
function makeElement(){return {textContent:"",dataset:{},classList:{names:new Set(["hidden"]),toggle(name,on){if(on)this.names.add(name);else this.names.delete(name)},contains(name){return this.names.has(name)}}}}
function makeDialog(){
const elements={setPinStrength:makeElement(),setPinStrengthText:makeElement(),setPinLeak:makeElement()}
const listeners={}
const input={value:"",addEventListener:(type,fn)=>{listeners[type]=fn}}
return {elements,input,root:{querySelector:(selector)=>elements[selector.slice(1)]},type:(value)=>{input.value=value;listeners.input()}}
}
async function settle(){for(let i=0;i<20;i++)await new Promise((resolve)=>setImmediate(resolve))}
async function main(){
const markup=strength.passwordHintMarkup("setPin")
check("markup has the meter, the text and a hidden leak line",/id="setPinStrength"/.test(markup)&&/id="setPinStrengthText"/.test(markup)&&/id="setPinLeak"/.test(markup)&&/set-password-leak hidden/.test(markup))
let dialog=makeDialog()
const lookups=[]
const leakedWords=new Set(["password","iloveyou"])
const lookup=(value)=>{lookups.push(value.length);return Promise.resolve({in_list:leakedWords.has(value),source:"built-in"})}
let watcher=strength.passwordHintWatch(dialog.input,dialog.root,"setPin",{lookup,delayMs:30})
dialog.type("p");dialog.type("pa");dialog.type("password")
check("no lookup on every key",lookups.length===0)
check("strength updates while typing",dialog.elements.setPinStrength.dataset.level==="weak"&&/^Weak\./.test(dialog.elements.setPinStrengthText.textContent))
await new Promise((resolve)=>setTimeout(resolve,80))
await settle()
check("one lookup after the pause",lookups.length===1,lookups)
check("a hit shows the warning and makes the hint weak",!dialog.elements.setPinLeak.classList.contains("hidden")&&dialog.elements.setPinLeak.textContent===strength.PASSWORD_LEAK_WARNING&&dialog.elements.setPinStrength.dataset.level==="weak")
check("the hit is known as shown",watcher.isLeakShown()===true)
dialog.type("correct horse battery")
check("typing again hides the warning at once",dialog.elements.setPinLeak.classList.contains("hidden")&&watcher.isLeakShown()===false)
const leaked=await watcher.check()
check("check on submit runs the lookup for the current value",leaked===false&&lookups.length===2&&dialog.elements.setPinStrength.dataset.level==="strong")
await watcher.check()
check("an unchanged value is not looked up again",lookups.length===2)
watcher.stop()
dialog=makeDialog()
watcher=strength.passwordHintWatch(dialog.input,dialog.root,"setPin",{lookup:()=>Promise.reject(new Error("offline")),delayMs:1000})
dialog.type("iloveyou")
check("a failed lookup never blocks",(await watcher.check())===false)
watcher.stop()
const settings=read("UI","js","pages","settings.js")
const promptSource=settings.slice(settings.indexOf("function setPromptPin("),settings.indexOf("const SET_PROTECTION_LEVELS="))
check("set and change dialogs: the hint shows only for a new password",/needConfirm&&typeof passwordHintMarkup==="function"\?passwordHintMarkup\("setPin"\)/.test(promptSource)&&/passwordHintWatch\(input1,pop,"setPin"\)/.test(promptSource))
check("a leak hit asks for Use anyway, it never blocks",/okButton\.textContent="Use anyway"/.test(promptSource)&&/leakAcknowledged\|\|watcher\.isLeakShown\(\)/.test(promptSource))
check("new password inputs are password fields",(promptSource.match(/type="password"/g)||[]).length===2)
const main=read("UI","windows","main.html")
check("main.html loads password-strength.js before settings.js",main.indexOf("components/password-strength.js")>0&&main.indexOf("components/password-strength.js")<main.indexOf("pages/settings.js"))
const html=read("UI","pages","settings.html")
check("settings: leaked password list field",/Leaked password list \(optional\)/.test(html)&&/id="setLeakListPickBtn"/.test(html)&&/id="setLeakListClearBtn"/.test(html))
check("settings: no PIN left in the Security tab",!/\bPIN\b/.test(html.split('data-tab-panel="security"')[1].split('data-tab-panel="teamchat"')[0]))
const lockSource=read("UI","js","components","lock-screen.js")
const toasts=[],opened=[],calls=[]
let answer=true
const box={console,Promise,showToast:(message,type,place,options)=>toasts.push({message,type,options}),openSettingsTab:(tab,options)=>{opened.push([tab,options]);return Promise.resolve(true)},bridgeCall:(name)=>{calls.push(name);return Promise.resolve(answer)},document:{getElementById:()=>null}}
vm.createContext(box)
vm.runInContext(lockSource+"\nthis.lockShowShortPasswordWarning=lockShowShortPasswordWarning",box)
const shown=await box.lockShowShortPasswordWarning()
check("short password: one toast with the owner's text",shown===true&&toasts.length===1&&toasts[0].message==="Your password is short. Anyone who copies your Data folder could guess it. Change it in Settings > Security.")
check("short password: the button is Change password and deep links to Security",toasts[0].options.action.label==="Change password"&&(toasts[0].options.action.onClick(),opened.length===1&&opened[0][0]==="security"&&opened[0][1].focus==="#setPinBtn"))
check("short password: asks the bridge once",calls.join()==="security.short_password_warning")
answer=false
check("not short: no toast",(await box.lockShowShortPasswordWarning())===false&&toasts.length===1)
check("lock screen: the warning runs only after a successful unlock",/bridgeCall\("security\.unlock",\[pin\]\)\.then\(\(\)=>\{finish\(\);lockShowShortPasswordWarning\(\)\}\)/.test(lockSource))
check("lock screen: says password",/input\.placeholder="Enter password"/.test(lockSource)&&!/\bPIN\b/.test(lockSource.split("\n").filter((line)=>!line.startsWith("//")).join("\n")))
console.log((failed?"FAIL":"PASS")+" password_strength: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main()
