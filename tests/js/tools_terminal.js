const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const turn=async()=>{for(let count=0;count<40;count++)await new Promise((resolve)=>setImmediate(resolve))}
const terminal=read("UI","js","components","terminal.js")
check("hook: suggestions ask toolsTerminalAtActive",terminal.includes('typeof toolsTerminalAtActive==="function"&&toolsTerminalAtActive(input.value,input.selectionEnd)'))
check("hook: suggestion items from toolsTerminalSuggestItems",terminal.includes("at?toolsTerminalSuggestItems(input.value):[]"))
check("hook: suggestions on input treat @ like /",terminal.includes("if(!slash&&!at&&!termSuggest.enabled&&!termSuggest.open)return"))
check("hook: accept is guarded",terminal.includes('if(entry&&entry.toolAlias&&typeof toolsTerminalAccept==="function"){toolsTerminalAccept(entry);return}'))
check("hook: Enter is guarded",terminal.includes('const toolHit=typeof toolsTerminalEnter==="function"?toolsTerminalEnter(input.value,termFindTab(termState.activeId)):null')&&terminal.includes("if(toolHit){termClearStagedInput();return}"))
check("hook: tool source icon",/TERM_JOB_SOURCE_ICON=\{[^}]*tool:"wrench"/.test(terminal))
check("hook: tool source label",/TERM_JOB_SOURCE_LABEL=\{[^}]*tool:"Tools"/.test(terminal))
check("hook: Enter checks tools before sending the line",/toolsTerminalEnter\(input\.value[\s\S]{0,700}termSendLine\(\)/.test(terminal))
const palette=read("UI","js","components","palette.js")
check("palette: static tools actions",['id:"nav-tools"','id:"tools-detect"','id:"tools-add"'].every((part)=>palette.includes(part)))
check("palette: tool launch actions are searched",palette.includes('typeof toolsPaletteActions==="function"?toolsPaletteActions():[]'))
function world(options){
const log={bridge:[],tabs:[],activate:[],runs:[],staged:[],applied:[],notices:[],toasts:[],cards:[],sent:[],history:[],picker:[],status:[]}
const opts=Object.assign({picker:{map:{ipv4:"10.0.0.5"},names:["IPv4"]},bridge:{}},options||{})
const input={value:""}
const context={console,setTimeout,clearTimeout,Promise,JSON,Object,Array,String,Date,Error,
document:{getElementById:(id)=>id==="terminalInput"?input:null,addEventListener:()=>{},createElement:()=>({className:"",textContent:"",appendChild(){}})},
termState:{platform:"windows",shells:[{id:"wsl:kali-linux"},{id:"pwsh"},{id:"cmd"}],activeId:"s1",tabs:[]},
termSuggest:{pendingValue:"x"},
LoyaElements:require("../../UI/js/components/elements.js"),
LoyaValuePicker:{resolveForRun:(texts,pickerOptions)=>{log.picker.push([texts,pickerOptions]);return Promise.resolve(opts.picker)}},
LoyaProfileCard:{open:(cardOptions)=>{log.cards.push(cardOptions);return {close(){}}}},
bridgeCall:(name,args)=>{log.bridge.push([name,args]);const answer=opts.bridge[name];if(typeof answer==="function")return Promise.resolve().then(()=>answer(args));return Promise.resolve(answer)},
termFindTab:(id)=>context.termState.tabs.find((tab)=>tab.sessionId===id),
termOpenForRun:()=>Promise.resolve(),
termNewTab:(shellId,tabOptions)=>{log.tabs.push([shellId,tabOptions]);const id="new"+log.tabs.length;context.termState.tabs.push({sessionId:id,shellId,emulator:!!tabOptions.emulator,history:[]});return Promise.resolve(id)},
termActivateTab:(id)=>{log.activate.push(id);context.termState.activeId=id},
termDispatchRun:(text,meta)=>{log.runs.push([text,meta]);return Promise.resolve("ok")},
termStageCommand:(text)=>{log.staged.push(text);return Promise.resolve(null)},
termApplyStagedCommand:(text,open,words)=>{log.applied.push([text,(open||[]).map((span)=>span.key),words])},
termPrintNotice:(id,lines,kind)=>{log.notices.push([id,lines,kind])},
termSendLine:()=>{log.sent.push(input.value);const tab=context.termState.tabs.find((one)=>one.sessionId===context.termState.activeId);if(tab)tab.history.push(input.value);input.value=""},
termRecordCommandHistory:(tab,text)=>{log.history.push(text);tab.history.push(text)},
termSuggestHide:()=>{},
showToast:(message,kind)=>log.toasts.push([message,kind||""]),
showStatusIsland:(message)=>log.status.push(message),
navigator:{clipboard:{writeText:(text)=>{log.copied=text;return Promise.resolve()}}}}
vm.createContext(context)
;["tools-model.js","tools-launch.js","tools-terminal.js"].forEach((name)=>vm.runInContext(read("UI","js","components",name),context,{filename:name}))
context.termState.tabs.push({sessionId:"s1",shellId:"wsl:kali-linux",history:[]},{sessionId:"s2",shellId:"pwsh",history:[]},{sessionId:"s3",shellId:"wsl:kali-linux",rawInput:true,history:[]})
const run=(code)=>vm.runInContext(code,context)
return {context,log,input,run}
}
const overview={settings:{hotkeys_enabled:true,confirm_mode:"always",show_hidden:false},environment:{platform:"windows",kali:{available:true,shell_id:"wsl:kali-linux"}},categories:[["recon","Recon","crosshair"],["web","Web","globe"],["other","Other","app-window"]],tools:[
{id:"b_nmap",name:"Nmap",alias:"nmap",kind:"cli",target:"kali",binary:"nmap",arguments:"-sV -Pn {IPv4}",category:"recon",shell_id:"wsl:kali-linux",terminal_mode:"line",favorite:true,installed:true,available:true},
{id:"b_burpsuite",name:"Burp Suite",alias:"burp",kind:"gui",target:"kali",binary:"burpsuite",arguments:"{URL}",category:"web",shell_id:"wsl:kali-linux",installed:false,available:true},
{id:"b_hydra",name:"Hydra",alias:"hydra",kind:"cli",target:"kali",binary:"hydra",arguments:"",category:"other",shell_id:"wsl:kali-linux",terminal_mode:"full",available:true},
{id:"b_kismet",name:"Kismet",alias:"kismet",kind:"cli",target:"kali",binary:"kismet",arguments:"",category:"other",hidden:true}]}
const cliPlan=(line,unresolved,extra)=>Object.assign({tool_id:"b_nmap",shell_id:"wsl:kali-linux",shell_label:"Kali Linux",line,cwd:"",name:"Nmap",terminal_mode:"line",unresolved},extra||{})
async function main(){
let w=world({bridge:{"tools.overview":overview}})
eq("enter: nothing before the cache loads",w.run("toolsTerminalEnter('@nmap',termFindTab('s1'))"),false)
await w.run("LoyaTools.load()")
check("load: cache filled",w.run("LoyaTools.loaded()&&LoyaTools.list().length===4"))
eq("byAlias: visible only",w.run("[LoyaTools.byAlias('@NMAP')&&LoyaTools.byAlias('@NMAP').id,LoyaTools.byAlias('kismet')]"),["b_nmap",null])
w.run("globalThis.__launches=[];LoyaTools.launch=(tool,options)=>{__launches.push([tool.id,options.via,options.arguments,options.tab&&options.tab.sessionId]);return Promise.resolve({started:true})}")
eq("enter: hit is handled",w.run("toolsTerminalEnter('@nmap -p 80 {IPv4}',termFindTab('s1'))"),true)
eq("enter: hit calls launch with via at and the argument override",w.run("__launches"),[["b_nmap","at","-p 80 {IPv4}","s1"]])
eq("enter: hit records the typed line in history",w.log.history,["@nmap -p 80 {IPv4}"])
w.run("LoyaTools.launch=(tool,options)=>{options.tab.history.push('nmap -p 80 127.0.0.1');return Promise.resolve({started:true})}")
w.run("toolsTerminalEnter('@nmap -p 80 {IPv4}',termFindTab('s1'))")
await new Promise((resolve)=>setTimeout(resolve,0))
eq("enter: Up recalls the typed @ line before the expanded one",w.run("termFindTab('s1').history.slice(-2)"),["nmap -p 80 127.0.0.1","@nmap -p 80 {IPv4}"])
w.run("termFindTab('s1').history.length=0;LoyaTools.launch=(tool,options)=>{__launches.push([tool.id,options.via,options.arguments,options.tab&&options.tab.sessionId]);return Promise.resolve({started:true})}")
eq("enter: miss returns false",w.run("toolsTerminalEnter('@nothere',termFindTab('s1'))"),false)
eq("enter: plain command returns false",w.run("toolsTerminalEnter('ls -la',termFindTab('s1'))"),false)
eq("enter: PowerShell array returns false",w.run("toolsTerminalEnter('@(1,2)',termFindTab('s2'))"),false)
eq("enter: raw input tab is left alone",w.run("toolsTerminalEnter('@nmap',termFindTab('s3'))"),false)
eq("enter: hidden tool returns false",w.run("toolsTerminalEnter('@kismet',termFindTab('s1'))"),false)
w.run("termFindTab('s1').continuation={jobId:'j'}")
eq("enter: an open shell continuation is left alone",w.run("toolsTerminalEnter('@nmap',termFindTab('s1'))"),false)
w.run("delete termFindTab('s1').continuation")
w.input.value="@@nmap -x"
eq("enter: escape is handled",w.run("toolsTerminalEnter('@@nmap -x',termFindTab('s1'))"),true)
eq("enter: escape sends the unescaped text",w.log.sent,["@nmap -x"])
eq("enter: escape keeps the typed line for Up",w.run("termFindTab('s1').history.slice(-1)[0]"),"@@nmap -x")
eq("enter: escape never launches",w.run("__launches.length"),1)
check("at active: bare @",w.run("toolsTerminalAtActive('@',1)"))
check("at active: not in a raw input tab",w.run("termState.activeId='s3';const result=toolsTerminalAtActive('@',1);termState.activeId='s1';!result"))
const items=w.run("toolsTerminalSuggestItems('@')")
eq("suggest: items use the terminal markup fields",items.map((item)=>[item.command,item.title,item.category,item.toolAlias,item.family,item.toolTags]),[["@nmap","Nmap","Recon","nmap","any",["cli"]],["@burp","Burp Suite","Web","burp","any",["gui","not installed"]],["@hydra","Hydra","Other","hydra","any",["cli"]]])
w.run("toolsTerminalAccept({toolAlias:'nmap'})")
eq("accept: stages @alias plus stored arguments",w.log.applied.slice(-1)[0],["@nmap -sV -Pn {IPv4}",[],[]])
eq("accept: clears the pending suggestion",w.run("termSuggest.pendingValue"),null)
w.run("toolsTerminalAccept({toolAlias:'hydra'})")
eq("accept: no arguments leaves a space",w.log.applied.slice(-1)[0][0],"@hydra ")
const actions=w.run("toolsPaletteActions()")
eq("palette: one action per visible tool",actions.map((action)=>action.label),["Launch Nmap","Launch Burp Suite","Launch Hydra"])
check("palette: keywords hold alias, binary and category",/@nmap/.test(actions[0].keywords)&&/Recon/.test(actions[0].keywords))
w=world({bridge:{"tools.overview":overview,"tools.prepare_cli":()=>cliPlan("nmap -sV -Pn {IPv4}",["IPv4"])}})
await w.run("LoyaTools.load()")
let result=await w.run("LoyaTools.launch('b_nmap',{via:'card'})")
eq("cli: prepare_cli asked with the tool shell",w.log.bridge.find((call)=>call[0]==="tools.prepare_cli")[1],["b_nmap",null,"wsl:kali-linux"])
eq("cli: value picker asked for the line",[w.log.picker[0][0],w.log.picker[0][1].mode,w.log.picker[0][1].subtitle,w.log.picker[0][1].runLabel,w.log.picker[0][1].allowEach],[["nmap -sV -Pn {IPv4}"],"command","@nmap","Launch",false])
eq("cli: card opens a new tab",w.log.tabs,[["wsl:kali-linux",{name:"Nmap",cwd:"",plain:true,emulator:false}]])
eq("cli: runs through the risk confirm with source tool",w.log.runs,[["nmap -sV -Pn 10.0.0.5",{destination:"active",source:"tool",confirmMode:"always"}]])
eq("cli: result",result,{started:true})
eq("cli: no key note when nothing was skipped",w.log.toasts.filter((one)=>/API keys/.test(one[0])),[])
w=world({bridge:{"tools.overview":overview,"tools.prepare_cli":()=>cliPlan("subfinder -d x",[],{osint_keys:{skipped:"Your API keys were not passed: <b>only</b> Kali tabs get them."}})}})
await w.run("LoyaTools.load()")
await w.run("LoyaTools.launch('b_nmap',{via:'card'})")
eq("cli: a key that could not be passed is said once, as plain text",w.log.toasts.filter((one)=>/API keys/.test(one[0])),[["Your API keys were not passed: <b>only</b> Kali tabs get them.","error"]])
eq("cli: the line still runs without the key",w.log.runs.map((one)=>one[0]),["subfinder -d x"])
w=world({bridge:{"tools.overview":overview,"tools.prepare_cli":(args)=>cliPlan("nmap "+args[1],["IPv4"],{shell_id:args[2]})}})
await w.run("LoyaTools.load()")
await w.run("LoyaTools.launch('b_nmap',{via:'at',arguments:'-p 80 {IPv4}',tab:termFindTab('s1')})")
eq("at: compatible tab gets the line",[w.log.tabs.length,w.log.activate,w.log.runs.map((run)=>run[0])],[0,["s1"],["nmap -p 80 {IPv4}".replace("{IPv4}","10.0.0.5")]])
eq("at: prepare_cli gets the override and the tab shell",w.log.bridge.find((call)=>call[0]==="tools.prepare_cli")[1],["b_nmap","-p 80 {IPv4}","wsl:kali-linux"])
await w.run("LoyaTools.launch('b_nmap',{via:'at',arguments:null,tab:termFindTab('s2')})")
eq("at: PowerShell tab opens a Kali tab",w.log.tabs.map((tab)=>tab[0]),["wsl:kali-linux"])
w=world({picker:null,bridge:{"tools.overview":overview,"tools.prepare_cli":()=>cliPlan("nmap {IPv4}",["IPv4"])}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_nmap',{via:'hotkey'})")
eq("cli: cancel in the picker stops everything",[result,w.log.tabs.length,w.log.runs.length],[null,0,0])
w=world({picker:{map:{},names:[]},bridge:{"tools.overview":overview,"tools.prepare_cli":()=>cliPlan("nmap {IPv4}",["IPv4"])}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_nmap',{via:'hotkey'})")
eq("cli: open placeholders are staged, not run",[w.log.runs.length,w.log.applied[0][0],w.log.applied[0][1],result.staged],[0,"nmap {IPv4}",["IPv4"],true])
check("cli: staged status asks to fill",w.log.status.includes("Fill {IPv4}, then press Enter"))
w=world({bridge:{"tools.overview":overview,"tools.prepare_cli":()=>cliPlan("hydra",[],{name:"Hydra",terminal_mode:"full"})}})
await w.run("LoyaTools.load()")
await w.run("LoyaTools.launch('b_hydra',{via:'palette'})")
eq("cli: full mode opens an emulator tab, no picker without placeholders",[w.log.tabs[0][1].emulator,w.log.picker.length,w.log.runs[0][0]],[true,0,"hydra"])
await w.run("LoyaTools.stage('b_hydra')")
eq("stage: types the line without running",[w.log.runs.length,w.log.staged],[1,["hydra"]])
const missing={code:"not_installed",message:"Nmap is not installed in Kali.",install_command:"sudo apt install nmap",staged:""}
w=world({bridge:{"tools.overview":overview,"tools.prepare_cli":()=>{throw new Error("tool_error: "+JSON.stringify(missing))}}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_nmap',{via:'at',tab:termFindTab('s1')})")
eq("error: launch resolves to null",result,null)
eq("error: card title and actions",[w.log.cards[0].title,w.log.cards[0].className,w.log.cards[0].actions.map((action)=>action.id)],["Not installed","tl-err",["copy","type","cancel"]])
eq("error: at prints the message in red",w.log.notices,[["s1",["Nmap is not installed in Kali."],"error"]])
eq("error: no tab opened",w.log.tabs.length,0)
w.run("LoyaTools.showError(new Error('plain failure'))")
eq("error: plain errors become a toast",w.log.toasts.slice(-1)[0],["plain failure","error"])
eq("error: errorOf is exposed",w.run("LoyaTools.errorOf('tool_error: {\"code\":\"exited\",\"message\":\"m\"}').code"),"exited")
w=world({picker:{map:{url:"http://a b;c"},names:["URL"]},bridge:{"tools.overview":overview,"tools.launch_gui":(args)=>({started:true,pid:42,preview:"x"})}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_burpsuite',{via:'at',arguments:'{URL} --x',tab:termFindTab('s1')})")
eq("gui: sends the values map and the override, never filled text",w.log.bridge.find((call)=>call[0]==="tools.launch_gui")[1],["b_burpsuite",{url:"http://a b;c"},"{URL} --x",false])
eq("gui: at prints a started notice",w.log.notices,[["s1",["Started Burp Suite (GUI)"],"info"]])
eq("gui: no terminal tab and no run",[w.log.tabs.length,w.log.runs.length,result.started,result.pid],[0,0,true,42])
const offline=JSON.parse(JSON.stringify(overview))
offline.tools[1].available=false
const kaliMissing={code:"kali_missing",message:"Kali Linux is not installed in WSL.",install_command:"",staged:""}
w=world({bridge:{"tools.overview":offline,"tools.launch_gui":()=>{throw new Error("tool_error: "+JSON.stringify(kaliMissing))}}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_burpsuite',{via:'card'})")
eq("gui: unavailable tool shows the fix before any picker",[result,w.log.picker.length,w.log.cards[0].title,w.log.cards[0].actions.map((action)=>action.id)],[null,0,"Kali Linux is not set up",["settings","cancel"]])
let attempts=0
w=world({bridge:{"tools.overview":offline,"tools.launch_gui":(args)=>{attempts++;if(attempts===1)throw new Error("tool_error: "+JSON.stringify({code:"unresolved",message:"Fill {URL}"}));return {started:true,pid:7,preview:"x"}}}})
await w.run("LoyaTools.load()")
result=await w.run("LoyaTools.launch('b_burpsuite',{via:'card'})")
eq("gui: a stale unavailable flag falls back to the picker",[attempts,w.log.picker.length,result.started,w.log.toasts.slice(-1)[0][0]],[2,1,true,"Started Burp Suite (GUI)"])
w=world({bridge:{"tools.overview":overview}})
await w.run("LoyaTools.load()")
await w.run("LoyaTools.copyCommand('b_nmap')")
eq("copy: binary plus stored arguments with placeholders",w.log.copied,"nmap -sV -Pn {IPv4}")
w=world({bridge:{"tools.overview":overview,"tools.set_favorite":{id:"b_nmap"}}})
await w.run("LoyaTools.load()")
w.run("globalThis.__changes=0;LoyaTools.onChange(()=>{__changes++})")
await w.run("LoyaTools.call('set_favorite',['b_nmap',false])")
eq("call: a change reloads the cache and notifies",[w.log.bridge.filter((call)=>call[0]==="tools.overview").length,w.run("__changes")],[2,1])
w.run("LoyaTools.registerIntegration('demo',{cardActions:(tool)=>[{id:'x',label:'X '+tool.name,run(){}}]})")
eq("integrations: registered actions per tool",w.run("[LoyaTools.integrations().length,LoyaTools.cardActions('b_nmap').map((action)=>action.label)]"),[1,["X Nmap"]])
let threw=false
try{w.run("LoyaTools.registerIntegration('Bad Key',{})")}catch(_){threw=true}
check("integrations: bad key refused",threw)
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: crashed "+(error&&error.stack||error));process.exit(1)})
