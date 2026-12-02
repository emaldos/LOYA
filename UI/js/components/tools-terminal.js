function toolsTerminalRuntime(){return typeof LoyaTools!=="undefined"&&LoyaTools?LoyaTools:null}
function toolsTerminalHasTools(){
const runtime=toolsTerminalRuntime()
if(!runtime)return false
if(!runtime.loaded()){runtime.load(false).catch(()=>null);return false}
return runtime.list().some((tool)=>tool&&!tool.hidden)
}
function toolsTerminalActiveTab(){return typeof termFindTab==="function"&&typeof termState!=="undefined"&&termState?termFindTab(termState.activeId):null}
function toolsTerminalAtActive(value,caret){
if(!toolsAtActive(value,caret)||!toolsTerminalHasTools())return false
const tab=toolsTerminalActiveTab()
return !(tab&&(tab.rawInput||tab.emulator))
}
function toolsTerminalReady(){
const runtime=toolsTerminalRuntime()
return runtime?runtime.load(false).catch(()=>null):Promise.resolve(null)
}
function toolsTerminalSuggestItems(value){
const runtime=toolsTerminalRuntime()
if(!runtime)return []
const categories=runtime.categories()
return toolsSuggestMatches(value,runtime.list()).map((tool)=>({command:"@"+tool.alias,title:tool.name,category:toolsCategoryInfo(tool.category,categories).label,toolAlias:tool.alias,toolId:tool.id,toolTags:[tool.kind==="gui"?"gui":"cli"].concat(tool.installed===false?["not installed"]:[]),family:"any"}))
}
function toolsTerminalAccept(entry){
const runtime=toolsTerminalRuntime()
const tool=runtime?runtime.byAlias(entry&&entry.toolAlias):null
if(typeof termSuggestHide==="function")termSuggestHide()
if(typeof termSuggest!=="undefined"&&termSuggest)termSuggest.pendingValue=null
const alias=tool?tool.alias:String((entry&&entry.toolAlias)||"")
const stored=tool?String(tool.arguments||"").trim():""
termApplyStagedCommand("@"+alias+" "+stored,null,[])
}
function toolsTerminalKeepAtLast(tab,original){
if(!tab||!Array.isArray(tab.history)||tab.history[tab.history.length-1]===original)return
const at=tab.history.lastIndexOf(original)
if(at>=0)tab.history.splice(at,1)
termRecordCommandHistory(tab,original)
}
function toolsTerminalEnter(value,tab){
if(!tab||tab.rawInput||tab.emulator||tab.continuation||!toolsTerminalHasTools())return false
const runtime=toolsTerminalRuntime()
const hit=toolsParseAtLine(value,runtime.list())
if(!hit)return false
const original=String(value)
if(hit.escape){
const input=document.getElementById("terminalInput")
input.value=hit.text
termSendLine()
if(Array.isArray(tab.history)&&tab.history[tab.history.length-1]===hit.text)tab.history[tab.history.length-1]=original
return true
}
termRecordCommandHistory(tab,original)
Promise.resolve(runtime.launch(hit.tool,{via:"at",arguments:hit.args,tab})).then(()=>toolsTerminalKeepAtLast(tab,original))
return true
}
function toolsChainStepLine(text,shellId){
const value=String(text||"")
if(!/^\s*@[A-Za-z0-9]/.test(value)||/[\r\n]/.test(value)||typeof bridgeCall!=="function")return Promise.resolve(null)
return bridgeCall("tools.expand_at",[value,String(shellId||"")]).then((plan)=>plan&&plan.line?plan:null)
}
