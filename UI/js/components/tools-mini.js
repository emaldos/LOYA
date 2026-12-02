const MINI_TOOLS_HINT="Enter launches. Type @alias in the Terminal tab to run a tool there."
const miniTools={tools:[],environment:null,loaded:null,query:"",favoritesOnly:false,wired:false,launching:{},error:""}
function miniToolsText(value){return value===undefined||value===null?"":String(value)}
function miniToolsEscape(value){return miniToolsText(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function miniToolsCall(name,args){return bridgeCall("tools."+name,args||[])}
function miniToolsMessage(error,fallback){
const parsed=typeof toolsErrorOf==="function"?toolsErrorOf(error):null
if(parsed&&parsed.message)return parsed.message
const text=error&&error.message?String(error.message):miniToolsText(error)
return text.replace(/^Error:\s*/,"")||fallback
}
function miniToolsToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function miniToolsStatus(text){const status=document.getElementById("miniToolStatus");if(status)status.textContent=text||MINI_TOOLS_HINT}
function miniToolsLoad(force){
if(miniTools.loaded&&!force)return miniTools.loaded
miniTools.loaded=miniToolsCall("overview").then((overview)=>{
miniTools.tools=Array.isArray(overview&&overview.tools)?overview.tools:[]
miniTools.environment=overview&&overview.environment||null
miniTools.error=""
miniToolsRender()
return overview
}).catch((error)=>{
miniTools.loaded=null
miniTools.error=/locked/i.test(miniToolsMessage(error,""))?"LOYA NG is locked.":"Tools are not available in this window."
miniToolsRender()
return null
})
return miniTools.loaded
}
function miniToolsVisible(tools,query,favoritesOnly){
const words=miniToolsText(query).toLowerCase().replace(/^\s*@/,"").split(/\s+/).filter(Boolean)
return (Array.isArray(tools)?tools:[]).filter((tool)=>{
if(!tool||tool.hidden)return false
if(favoritesOnly&&!tool.favorite)return false
const text=[tool.name,tool.alias,"@"+miniToolsText(tool.alias),tool.binary,tool.description,tool.category].map((value)=>miniToolsText(value).toLowerCase()).join(" ")
return words.every((word)=>text.includes(word))
}).sort((first,second)=>typeof toolsCompareByName==="function"?toolsCompareByName(first,second):miniToolsText(first.name).localeCompare(miniToolsText(second.name)))
}
function miniToolsRowHtml(tool){
const gui=tool.kind==="gui"
const state=tool.installed===false?"not installed":tool.available===false?"unavailable":""
const spoken=[tool.name,gui?"GUI app":"CLI tool","@"+miniToolsText(tool.alias)].concat(state?[state]:[]).join(", ")
return '<tr class="mini-tool-row'+(state?" is-off":"")+'" tabindex="0" data-tool-id="'+miniToolsEscape(tool.id)+'" aria-label="'+miniToolsEscape(spoken)+'" title="'+miniToolsEscape(state?tool.unavailable_reason||tool.install_command||state:"Launch "+tool.name)+'">'
+'<td class="mini-tool-fav">'+(tool.favorite?'<i class="icon icon-star-filled" aria-hidden="true"></i>':"")+'</td>'
+'<td class="mini-tool-name"><span class="mini-tool-title">'+miniToolsEscape(tool.name)+'</span><span class="mini-tool-alias">@'+miniToolsEscape(tool.alias)+'</span></td>'
+'<td class="mini-tool-kind'+(gui?" is-gui":"")+'">'+(gui?"GUI":"CLI")+'</td>'
+'<td class="mini-tool-go"><button type="button" class="mini-fav-toggle" data-tool-launch tabindex="-1" aria-label="Launch '+miniToolsEscape(tool.name)+'"><i class="icon icon-play" aria-hidden="true"></i></button></td></tr>'
}
function miniToolsRender(){
const body=document.getElementById("miniToolTableBody")
if(!body)return
const rows=miniToolsVisible(miniTools.tools,miniTools.query,miniTools.favoritesOnly)
if(miniTools.error)body.innerHTML='<tr class="mini-empty-row"><td colspan="4">'+miniToolsEscape(miniTools.error)+'</td></tr>'
else if(!rows.length)body.innerHTML='<tr class="mini-empty-row"><td colspan="4">'+miniToolsEscape(miniTools.tools.length?"No tool matches your search.":"No tools yet. Add them on the Tools page of the main window.")+'</td></tr>'
else body.innerHTML=rows.map(miniToolsRowHtml).join("")
const favorite=document.getElementById("miniToolFavBtn")
if(favorite){favorite.classList.toggle("active",miniTools.favoritesOnly);favorite.setAttribute("aria-pressed",miniTools.favoritesOnly?"true":"false")}
}
function miniToolsFind(toolId){return miniTools.tools.find((tool)=>tool&&tool.id===toolId)||null}
function miniToolsTerminalEnvironment(){
const platform=miniToolsText(miniTools.environment&&miniTools.environment.platform)||(typeof termState!=="undefined"&&termState?miniToolsText(termState.platform):"")
return {platform,shells:typeof termState!=="undefined"&&termState&&Array.isArray(termState.shells)?termState.shells:[]}
}
function miniToolsTab(){
const tab=typeof miniTermTab==="function"?miniTermTab():null
return tab?Object.assign({},tab,{rawInput:!!tab.raw,emulator:!!tab.fullScreen,busy:!!tab.activeJob}):null
}
function miniToolsFill(line,tool,keys){
if(!keys.length)return Promise.resolve({text:line,open:[],resolution:{map:{},names:[]}})
const picker=typeof LoyaValuePicker!=="undefined"&&LoyaValuePicker&&typeof LoyaValuePicker.resolveForRun==="function"?LoyaValuePicker:null
const ask=picker?picker.resolveForRun([line],{title:miniToolsText(tool.name),subtitle:"@"+miniToolsText(tool.alias),mode:"command",allowEach:false,runLabel:"Launch"}):Promise.resolve({map:{},names:[]})
return Promise.resolve(ask).then((resolution)=>{
if(!resolution)return null
const filled=LoyaElements.resolve(line,resolution.map||{},resolution.names||[])
return {text:filled.text,open:filled.open||[],resolution}
})
}
function miniToolsPosixQuote(text){return "'"+miniToolsText(text).replace(/'/g,"'\\''")+"'"}
function miniToolsSession(shellId){
if(!shellId)return Promise.resolve(miniTermTab())
return miniTermLoad().then(()=>{
const select=document.getElementById("miniTermShell")
const known=select&&Array.from(select.options).some((option)=>option.value===shellId)
if(!known)throw new Error("The shell "+shellId+" is not available on this computer.")
select.value=shellId
return miniTermCreate()
})
}
function miniToolsLaunchCli(tool,options){
const destination=toolsTerminalPlan(tool,options.via==="at"?miniToolsTab():null,miniToolsTerminalEnvironment())
const override=options.arguments===undefined?null:options.arguments
return miniToolsCall("prepare_cli",[tool.id,override,destination.shellId]).then((cli)=>miniToolsFill(miniToolsText(cli.line),tool,Array.isArray(cli.unresolved)?cli.unresolved:[]).then((filled)=>{
if(!filled)return null
const shellId=destination.destination==="current"?"":miniToolsText(cli.shell_id)||destination.shellId
const text=(cli.cwd&&typeof toolsShellFamily==="function"&&toolsShellFamily(shellId||destination.shellId)==="posix"?"cd -- "+miniToolsPosixQuote(cli.cwd)+" && ":"")+filled.text
if(typeof miniSwitchTab==="function")miniSwitchTab("terminal")
return miniToolsSession(shellId).then(()=>{
if(filled.open.length){miniTermStage(text);miniToolsToast("Fill "+filled.open.map((span)=>"{"+span.key+"}").join(" ")+", then press Enter");return {staged:true}}
return miniTermDispatch(text,{destination:"active",source:"tool"}).then((result)=>result?{started:true}:null)
})
}))
}
function miniToolsLaunchGui(tool,options){
const override=options.arguments===undefined?null:options.arguments
const template=override===null?miniToolsText(tool.arguments):miniToolsText(override)
const keys=typeof LoyaElements!=="undefined"&&LoyaElements?LoyaElements.keys(template):[]
return miniToolsFill(template,tool,keys).then((filled)=>{
if(!filled)return null
const guard=typeof ScopeGuard!=="undefined"?ScopeGuard:null
const found=guard&&typeof guard.context==="function"?guard.context({resolution:filled.resolution||{}},"tools"):null
const send=()=>miniToolsCall("launch_gui",[tool.id,filled.resolution.map||{},override,!!options.asRoot].concat(found?[{project_uid:found.project_uid,target_id:found.target_id}]:[]))
return (guard?guard.guardCall("tools",send).catch((error)=>{throw guard.parseError(error)?new Error(guard.cleanMessage(error)):error}):send()).then((result)=>{
if(result===null)return null
miniToolsToast("Started "+tool.name+(result&&result.as_root?" as root":"")+" (GUI)")
return Object.assign({started:true},result||{})
})
})
}
function miniToolsShowError(error,tool){
const parsed=typeof toolsErrorOf==="function"?toolsErrorOf(error):null
if(!parsed){if(!(error&&error.cancelled))miniToolsToast(miniToolsMessage(error,"Could not start the tool."),"error");return Promise.resolve(null)}
if(parsed.code==="needs_root_gui"&&parsed.confirm==="root")return appConfirm("Start "+tool.name+" as root?",{okLabel:"Start as root",cancelLabel:"Cancel",danger:true,bodyHtml:"<p>"+miniToolsEscape(parsed.message)+"</p>"}).then((yes)=>yes?miniToolsLaunch(tool,{via:"list",asRoot:true}):null)
const command=parsed.install_command||parsed.staged
if(!command){miniToolsToast(parsed.message,"error");return Promise.resolve(null)}
return appConfirm(parsed.message,{okLabel:parsed.install_command?"Copy install command":"Copy command",cancelLabel:"Close",bodyHtml:'<pre class="term-run-preview">'+miniToolsEscape(command)+"</pre>"}).then((yes)=>{if(yes&&typeof miniCopy==="function")miniCopy(command);return null})
}
function miniToolsLaunch(tool,options){
const opts=Object.assign({via:"list",arguments:undefined,asRoot:false},options||{})
if(!tool||miniTools.launching[tool.id])return Promise.resolve(null)
miniTools.launching[tool.id]=true
const done=(result)=>{delete miniTools.launching[tool.id];return result}
return Promise.resolve().then(()=>tool.kind==="gui"?miniToolsLaunchGui(tool,opts):miniToolsLaunchCli(tool,opts)).catch((error)=>{delete miniTools.launching[tool.id];return miniToolsShowError(error,tool)}).then(done)
}
function miniToolsAtKeydown(event){
if(event.key!=="Enter"||event.shiftKey||event.isComposing||!event.target||event.target.id!=="miniTermInput")return
const input=event.target
const value=input.value
if(!/^\s*@/.test(value)||/[\r\n]/.test(value))return
const tab=miniToolsTab()
if(tab&&(tab.rawInput||tab.emulator))return
const hit=toolsParseAtLine(value,miniTools.tools)
if(!hit){if(!miniTools.tools.length)miniToolsLoad(true);return}
if(hit.escape){input.value=hit.text;return}
event.preventDefault()
event.stopImmediatePropagation()
input.value=""
if(typeof miniTermFitInput==="function")miniTermFitInput()
const live=typeof miniTermTab==="function"?miniTermTab():null
if(live&&typeof termRecordCommandHistory==="function")termRecordCommandHistory(live,value)
miniToolsLaunch(hit.tool,{via:"at",arguments:hit.args===null?undefined:hit.args})
}
function miniToolsRowKeydown(event){
const row=event.target.closest?event.target.closest(".mini-tool-row"):null
if(!row)return
if(event.key==="Enter"||event.key===" "){event.preventDefault();miniToolsLaunch(miniToolsFind(row.dataset.toolId));return}
if(typeof miniRowArrowNav==="function")miniRowArrowNav(event,row)
}
function miniToolsSearchKeydown(event){
if(event.key==="Enter"){const first=miniToolsVisible(miniTools.tools,miniTools.query,miniTools.favoritesOnly)[0];if(first){event.preventDefault();miniToolsLaunch(first)}return}
if(typeof miniSearchKeyNav==="function")miniSearchKeyNav(event)
}
function miniToolsShown(){miniToolsLoad(true)}
function miniToolsWire(){
if(miniTools.wired||!document.getElementById("miniToolTableBody"))return
miniTools.wired=true
const search=document.getElementById("miniToolSearch")
search.addEventListener("input",()=>{miniTools.query=search.value;miniToolsRender()})
search.addEventListener("keydown",miniToolsSearchKeydown)
document.getElementById("miniToolFavBtn").addEventListener("click",()=>{miniTools.favoritesOnly=!miniTools.favoritesOnly;miniToolsRender()})
const body=document.getElementById("miniToolTableBody")
body.addEventListener("click",(event)=>{const row=event.target.closest(".mini-tool-row");if(row)miniToolsLaunch(miniToolsFind(row.dataset.toolId))})
body.addEventListener("keydown",miniToolsRowKeydown)
document.addEventListener("keydown",miniToolsAtKeydown,true)
miniToolsStatus("")
miniToolsLoad(false)
}
if(typeof module!=="undefined"&&module.exports)module.exports={MINI_TOOLS_HINT,miniTools,miniToolsVisible,miniToolsRowHtml,miniToolsPosixQuote,miniToolsAtKeydown,miniToolsLaunch,miniToolsRender,miniToolsLoad,miniToolsShowError}
