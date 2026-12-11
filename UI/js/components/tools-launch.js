const LoyaTools=(function(){
const MUTATING=["save","delete","set_hidden","reset_builtin","set_favorite","set_hotkey","duplicate","set_settings","detect","add_detected","import_apply"]
const ERROR_TITLES={not_installed:"Not installed",kali_missing:"Kali Linux is not set up",gui_unsupported:"GUI apps are not available",needs_root_gui:"Needs root"}
const state={overview:null,tools:[],loading:null,listeners:[],integrations:{},launching:{},backend:null}
function text(value){return value===undefined||value===null?"":String(value)}
function call(name,args){return bridgeCall("tools."+name,args||[])}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function status(message){if(typeof showStatusIsland==="function")showStatusIsland(message)}
function messageOf(error){return error&&error.message?String(error.message):text(error)||"Something went wrong"}
function notify(){state.listeners.slice().forEach((listener)=>{try{listener(state.overview)}catch(error){console.error("tools listener failed",error)}})}
function apply(overview){
state.overview=overview&&typeof overview==="object"?overview:null
state.tools=state.overview&&Array.isArray(state.overview.tools)?state.overview.tools:[]
notify()
return state.overview
}
function load(force){
if(state.loading)return force?state.loading.catch(()=>null).then(()=>load(true)):state.loading
if(!force&&state.overview)return Promise.resolve(state.overview)
if(typeof bridgeCall!=="function")return Promise.resolve(state.overview)
state.loading=call("overview").then((overview)=>{state.loading=null;syncBackendIntegrations();return apply(overview)},(error)=>{state.loading=null;throw error})
return state.loading
}
function outputAction(spec){
return (tool)=>{
const slot=tool&&tool.integration
if(!slot||slot.key!==spec.key||(Number(slot.version)||1)>(Number(spec.version)||1))return []
return [{id:"import-output",label:"Import output into a profile",icon:"upload",run:(view)=>typeof toolsOpenOutputImport==="function"?toolsOpenOutputImport(view||tool,spec):toast("The output import is not available here.","error")}]
}
}
function syncBackendIntegrations(){
if(state.backend)return state.backend
state.backend=Promise.resolve(call("integrations")).then((list)=>{
;(Array.isArray(list)?list:[]).forEach((spec)=>{if(spec&&spec.parses_output&&/^[a-z0-9][a-z0-9_.-]{0,63}$/.test(text(spec.key))&&!state.integrations[spec.key])registerIntegration(spec.key,{label:text(spec.label),version:Number(spec.version)||1,formats:Array.isArray(spec.formats)?spec.formats.slice():[],backend:true,parses_output:true,touches:text(spec.touches),inputs:Array.isArray(spec.inputs)?spec.inputs.slice():[],contacts:Array.isArray(spec.contacts)?spec.contacts.slice():[],sends:text(spec.sends),providers:Array.isArray(spec.providers)?spec.providers.slice():[],key_flag:text(spec.key_flag),key_note:text(spec.key_note),reads_folder:!!spec.reads_folder,cardActions:outputAction(spec)})})
return list
}).catch(()=>{state.backend=null;return []})
return state.backend
}
function loaded(){return !!state.overview}
function list(){return state.tools}
function byId(id){return state.tools.find((tool)=>tool&&tool.id===id)||null}
function byAlias(alias){
const wanted=text(alias).replace(/^@/,"").toLowerCase()
return wanted?state.tools.find((tool)=>tool&&!tool.hidden&&text(tool.alias).toLowerCase()===wanted)||null:null
}
function settings(){return Object.assign({hotkeys_enabled:true,confirm_mode:"risky",show_hidden:false},(state.overview&&state.overview.settings)||{})}
function environment(){return (state.overview&&state.overview.environment)||{}}
function categories(){return (state.overview&&state.overview.categories)||[]}
function onChange(listener){
if(typeof listener!=="function")return ()=>{}
state.listeners.push(listener)
return ()=>{state.listeners=state.listeners.filter((item)=>item!==listener)}
}
function mutate(name,args){
return call(name,args).then((result)=>{
if(MUTATING.includes(name))return load(true).catch(()=>null).then(()=>result)
return result
})
}
function resolveTool(tool){
if(!tool)return null
if(typeof tool==="string")return byId(tool)||byAlias(tool)
return (tool.id&&byId(tool.id))||tool
}
function terminalEnvironment(){
const platform=text(environment().platform)||(typeof termState!=="undefined"&&termState?text(termState.platform):"")
const shells=typeof termState!=="undefined"&&termState&&Array.isArray(termState.shells)?termState.shells:[]
return {platform,shells}
}
function kaliShell(tool){
const kali=environment().kali||{}
if(tool&&tool.target!=="windows"&&tool.shell_id)return tool.shell_id
if(kali.shell_id)return kali.shell_id
return terminalEnvironment().platform==="windows"?TOOLS_KALI_SHELL:"shell"
}
function picker(){return typeof LoyaValuePicker!=="undefined"&&LoyaValuePicker&&typeof LoyaValuePicker.resolveForRun==="function"?LoyaValuePicker:null}
function fill(line,tool,keys){
if(!keys.length)return Promise.resolve({text:line,open:[],ignored:[],resolution:{map:{},names:[]}})
const found=picker()
const ask=found?found.resolveForRun([line],{title:text(tool.name),subtitle:"@"+text(tool.alias),mode:"command",allowEach:false,runLabel:"Launch"}):bridgeCall("search.live_target").then((live)=>({map:(live&&live.map)||{},names:(live&&live.names)||[]})).catch(()=>({map:{},names:[]}))
return Promise.resolve(ask).then((resolution)=>{
if(!resolution)return null
const filled=LoyaElements.resolve(line,resolution.map||{},resolution.names||[])
return {text:filled.text,open:filled.open||[],ignored:filled.ignored||[],resolution}
})
}
function openDestination(destination,name,cli){
if(destination.destination==="current"&&destination.sessionId){termActivateTab(destination.sessionId);return Promise.resolve(destination.sessionId)}
return termOpenForRun().then(()=>termNewTab(destination.shellId,{name:text(cli&&cli.name)||text(name),cwd:text(cli&&cli.cwd),plain:true,emulator:!!(cli&&cli.terminal_mode==="full")})).then((sessionId)=>{termActivateTab(sessionId);return sessionId})
}
function stageLine(sessionId,filled){
const tab=termFindTab(sessionId)
if(tab&&tab.emulator)return termStageCommand(filled.text).then(()=>({started:false,staged:true}))
termApplyStagedCommand(filled.text,filled.open,filled.ignored)
if(filled.open.length)status("Fill "+filled.open.map((span)=>"{"+span.key+"}").join(" ")+", then press Enter")
return Promise.resolve({started:false,staged:true})
}
function osint(){return typeof LoyaToolsOsint!=="undefined"&&LoyaToolsOsint?LoyaToolsOsint:null}
function runLine(line,extra){return termDispatchRun(line,Object.assign({destination:"active",source:"tool",confirmMode:settings().confirm_mode||"risky"},extra||{}))}
function runTarget(filled){
const resolution=(filled&&filled.resolution)||{}
const bound=typeof termActiveBinding==="function"?termActiveBinding():null
const targetId=text(resolution.targetId||(bound&&bound.targetId)||"")
return {targetId,targetName:text(resolution.targetName||(bound&&bound.targetName)||"")}
}
function thirdParty(tool,filled){
const helper=osint()
return helper?helper.confirmThirdParty(tool,runTarget(filled)):Promise.resolve(true)
}
function launchCli(tool,options){
const tab=options.via==="at"&&options.tab?options.tab:null
const destination=toolsTerminalPlan(tool,tab,terminalEnvironment())
const argumentsText=options.arguments===undefined?null:options.arguments
return call("prepare_cli",[tool.id,argumentsText,destination.shellId]).then((cli)=>{
const keys=Array.isArray(cli&&cli.unresolved)?cli.unresolved:[]
const drop=()=>{const helper=osint();if(helper)helper.release(cli);return null}
const skipped=cli&&cli.osint_keys&&typeof cli.osint_keys.skipped==="string"?cli.osint_keys.skipped:""
if(skipped)toast(skipped,"error")
return fill(text(cli.line),tool,keys).then((filled)=>{
if(!filled)return drop()
return thirdParty(tool,filled).then((allowed)=>{
if(!allowed)return drop()
const target=Object.assign({},destination,{shellId:destination.destination==="current"?destination.shellId:text(cli.shell_id)||destination.shellId})
const helper=osint()
const inputs=helper?helper.scopeInputs(tool):null
return openDestination(target,tool.name,cli).then((sessionId)=>{
if(options.stage||filled.open.length)return stageLine(sessionId,filled)
return runLine(filled.text,inputs?{scopeInputs:inputs}:null).then((result)=>result?{started:true}:result===null?drop():null)
})
})
},(error)=>{drop();throw error})
})
}
function printNotice(tab,line,kind){if(tab&&typeof termPrintNotice==="function")termPrintNotice(tab.sessionId,[line],kind)}
function launchGui(tool,options){
const override=options.arguments===undefined?null:options.arguments
const template=override===null?text(tool.arguments):text(override)
const keys=typeof LoyaElements!=="undefined"&&LoyaElements?LoyaElements.keys(template):[]
const guard=typeof ScopeGuard!=="undefined"?ScopeGuard:null
const scopeContext=(resolution)=>{if(!guard||typeof guard.context!=="function")return null;const found=guard.context({resolution:resolution||{}},"tools");return {project_uid:found.project_uid,target_id:found.target_id}}
const send=(values,resolution)=>{const context=scopeContext(resolution);return call("launch_gui",[tool.id,values||{},override,!!options.asRoot].concat(context?[context]:[]))}
const start=(values,resolution)=>(guard?guard.guardCall("tools",()=>send(values,resolution)).catch((error)=>{throw guard.parseError(error)?new Error(guard.cleanMessage(error)):error}):send(values)).then((result)=>{
if(result===null)return null
const line="Started "+text(tool.name)+(result&&result.as_root?" as root":"")+" (GUI)"
if(options.via==="at"&&options.tab)printNotice(options.tab,line,"info")
else toast(line)
return Object.assign({started:true},result||{})
})
const pick=()=>fill(template,tool,keys).then((filled)=>filled?start(filled.resolution.map||{},filled.resolution):null)
if(!keys.length||tool.available===false)return start({}).catch((error)=>{const parsed=toolsErrorOf(error);if(parsed&&parsed.code==="unresolved"&&keys.length)return pick();throw error})
return pick()
}
function launch(tool,options){
const opts=Object.assign({via:"card",arguments:null,tab:null,stage:false,asRoot:false},options||{})
const view=resolveTool(tool)
if(!view||!view.id)return Promise.resolve(null)
if(state.launching[view.id])return Promise.resolve(null)
state.launching[view.id]=true
const finish=(result)=>{delete state.launching[view.id];return result}
return Promise.resolve().then(()=>view.kind==="gui"?launchGui(view,opts):launchCli(view,opts)).catch((error)=>{
if(error&&error.cancelled)return null
if(opts.via==="at"&&opts.tab)printNotice(opts.tab,(toolsErrorOf(error)||{}).message||messageOf(error),"error")
showError(error,view)
return null
}).then(finish,(error)=>{finish(null);throw error})
}
function runInNewTab(tool){
const view=resolveTool(tool)
return launch(view,{via:"card"})
}
function stage(tool){
const view=resolveTool(tool)
if(view&&view.kind==="gui"){toast("A GUI tool opens in its own window. Use Launch.");return Promise.resolve(null)}
return launch(view,{via:"card",stage:true})
}
function commandOf(tool){
const view=resolveTool(tool)||{}
const binary=text(view.binary)
const quoted=/\s/.test(binary)?'"'+binary+'"':binary
return quoted+(text(view.arguments).trim()?" "+text(view.arguments).trim():"")
}
function copyText(value,done){
if(typeof navigator==="undefined"||!navigator.clipboard)return Promise.resolve(false)
return navigator.clipboard.writeText(value).then(()=>{toast(done);return true}).catch(()=>{toast("Copy failed","error");return false})
}
function copyCommand(tool){return copyText(commandOf(tool),"Copied command")}
function openKaliSettings(){
const go=typeof goToPage==="function"?goToPage("settings"):null
return Promise.resolve(go).then(()=>{if(typeof setSwitchTab==="function")setSwitchTab("extensions")}).then(()=>{const box=document.getElementById("tshKaliBox");if(box&&box.scrollIntoView)box.scrollIntoView({block:"start"})})
}
function typeInKali(line,tool){
const destination={destination:"new",shellId:kaliShell(tool)}
return openDestination(destination,"Kali",null).then(()=>termStageCommand(line)).catch((error)=>{if(!(error&&error.cancelled))toast(messageOf(error),"error")})
}
function openInTerminal(line,tool){
const destination=toolsTerminalPlan(Object.assign({},tool,{kind:"cli"}),null,terminalEnvironment())
return openDestination(destination,tool&&tool.name,null).then(()=>runLine(line)).catch((error)=>{if(!(error&&error.cancelled))toast(messageOf(error),"error")})
}
function errorActions(parsed,tool){
const command=parsed.install_command||parsed.staged
const linux=terminalEnvironment().platform==="linux"
const out=[]
if(command)out.push({id:"copy",label:parsed.code==="not_installed"?"Copy install command":"Copy command",icon:"copy",kind:"ghost"})
if(parsed.code==="needs_root_gui"&&parsed.confirm==="root"&&tool)out.push({id:"root",label:"Start as root",icon:"shield",kind:"ghost"})
if(command&&(parsed.code==="not_installed"||parsed.code==="needs_root_gui"))out.push({id:"type",label:"Type it in a Kali terminal",icon:"command-line",kind:"ghost"})
if(!linux&&(parsed.code==="kali_missing"||parsed.code==="gui_unsupported"))out.push({id:"settings",label:"Open Kali Linux on WSL settings",icon:"settings",kind:"ghost"})
if(parsed.code==="exited"&&tool)out.push({id:"terminal",label:"Open in terminal",icon:"command-line",kind:"ghost"})
out.push({id:"cancel",label:"Close",kind:"primary"})
return out
}
function errorBody(parsed){
const body=document.createElement("div")
body.className="tl-err-body"
const message=document.createElement("p")
message.className="tl-err-msg"
message.textContent=parsed.message
body.appendChild(message)
const command=parsed.install_command||parsed.staged
if(command){const pre=document.createElement("pre");pre.className="tl-err-cmd";pre.textContent=command;body.appendChild(pre)}
return body
}
function showError(error,tool){
const parsed=toolsErrorOf(error)
const view=resolveTool(tool)
if(!parsed||typeof LoyaProfileCard==="undefined"||!LoyaProfileCard){toast(parsed?parsed.message:messageOf(error),"error");return null}
const command=parsed.install_command||parsed.staged
return LoyaProfileCard.open({title:ERROR_TITLES[parsed.code]||"Could not start",icon:"wrench",subtitle:view?text(view.name):"",size:"sm",className:"tl-err",body:errorBody(parsed),actions:errorActions(parsed,view),onAction:(id,card)=>{
if(id==="cancel")return true
card.close("action")
if(id==="copy")copyText(command,"Copied command")
if(id==="type")typeInKali(command,view)
if(id==="settings")openKaliSettings()
if(id==="terminal")openInTerminal(parsed.staged||commandOf(Object.assign({},view,{arguments:""})),view)
if(id==="root")confirmRoot(view)
return true
}})
}
function confirmRoot(tool){
if(!tool)return Promise.resolve(null)
const ask=typeof appConfirm==="function"?appConfirm("Start "+text(tool.name)+" as root?",{okLabel:"Start as root",cancelLabel:"Cancel",danger:true,bodyHtml:"<p>The program gets full control of "+(terminalEnvironment().platform==="linux"?"this computer. Your system asks for your password.":"the Kali Linux system in WSL.")+"</p>"}):Promise.resolve(false)
return Promise.resolve(ask).then((yes)=>yes?launch(tool,{via:"card",asRoot:true}):null)
}
function registerIntegration(key,spec){
const name=text(key)
if(!/^[a-z0-9][a-z0-9_.-]{0,63}$/.test(name))throw new Error("Integration key must be lowercase letters, digits, dot, dash or underscore.")
state.integrations[name]=Object.assign({},spec||{},{key:name})
notify()
return state.integrations[name]
}
function integrations(){return Object.keys(state.integrations).map((key)=>state.integrations[key])}
function cardActions(tool){
const view=resolveTool(tool)
const out=[]
integrations().forEach((spec)=>{if(typeof spec.cardActions!=="function")return;try{(spec.cardActions(view)||[]).forEach((action)=>{if(action&&action.id&&typeof action.run==="function")out.push(action)})}catch(error){console.error("tool integration failed",error)}})
return out
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("loya:tools-changed",()=>{load(true).catch(()=>null)})
return {load,loaded,list,byId,byAlias,settings,environment,categories,onChange,call:mutate,launch,runInNewTab,stage,copyCommand,commandOf,showError,errorOf:toolsErrorOf,openKaliSettings,registerIntegration,integrations,cardActions,syncBackendIntegrations,confirmRoot}
})()
function toolsPaletteActions(){
if(typeof LoyaTools==="undefined"||!LoyaTools)return []
if(!LoyaTools.loaded())LoyaTools.load(false).catch(()=>null)
const categories=LoyaTools.categories()
return LoyaTools.list().filter((tool)=>tool&&!tool.hidden).map((tool)=>({id:"tool-launch-"+tool.id,label:"Launch "+tool.name,keywords:["tool","@"+tool.alias,tool.alias,tool.binary,toolsCategoryInfo(tool.category,categories).label].join(" "),run:()=>LoyaTools.launch(tool,{via:"palette"})}))
}
