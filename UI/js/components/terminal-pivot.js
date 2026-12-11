const TERM_PIVOT_EVENT="loya:pivot-changed"
const TERM_PIVOT_MISSING=/bridge method missing/i
function termPivotTabs(){return typeof termState!=="undefined"&&Array.isArray(termState.tabs)?termState.tabs:[]}
function termPivotBound(tab){return !!tab&&typeof termBindingFor==="function"&&!!termBindingFor(tab)}
function termPivotApplies(tab){return termPivotBound(tab)&&!tab.elevated}
function termPivotCached(tab){return termPivotBound(tab)&&tab.pivot&&tab.pivot.projectUid===tab.project.uid&&!tab.pivot.error?tab.pivot:null}
function termPivotToast(text){if(text&&typeof showToast==="function")showToast(text,"error")}
function termPivotOwnPrefix(line,pivot){const text=String(line||"").trim();return /^(?:sudo\s+(?:-\S+\s+)*)?proxychains4?(?:\s|$)/.test(text)||(!!pivot.prefix&&text.indexOf(pivot.prefix.trim())===0)}
function termPivotTypedNotice(tab,line){
const pivot=termPivotCached(tab)
if(!pivot||tab.pivotOff||tab.pivotTypedNoticed||!String(line||"").trim()||termPivotOwnPrefix(line,pivot))return false
tab.pivotTypedNoticed=true
const text=tab.elevated?"Elevated tabs do not use the project pivot "+pivot.endpoint+": this line goes out directly.":"Lines you type yourself do not use the project pivot "+pivot.endpoint+": this line goes out directly. Use Type the pivot prefix in the tab menu, or run it from LOYA NG."
if(typeof termPrintNotice==="function"&&termPrintNotice(tab.sessionId,[text],"error"))return true
termPivotToast(text)
return true
}
function termPivotMessage(error){return String(error&&error.message!==undefined?error.message:error||"").replace(/^(?:[A-Za-z]*Error:\s*)+/,"")}
function termPivotUse(meta){return meta&&meta.source==="tool"?"tools":"terminal"}
function termPivotRender(){
if(typeof termProjectRender==="function")termProjectRender()
if(typeof document!=="undefined"&&document.getElementById("terminalTabs")&&typeof termRenderPaneHeads==="function")termRenderPaneHeads()
}
function termPivotLoad(tab){
if(!termPivotBound(tab)){
if(tab&&tab.pivot){delete tab.pivot;termPivotRender()}
return Promise.resolve(null)
}
const uid=tab.project.uid
return bridgeCall("pivot.session_plan",[tab.sessionId]).then((plan)=>{
if(!tab.project||tab.project.uid!==uid)return null
tab.pivot=plan&&plan.active?{projectUid:uid,label:String(plan.label||""),endpoint:String(plan.endpoint||""),mode:String(plan.mode||""),prefix:String(plan.prefix||""),error:String(plan.error||"")}:null
termPivotRender()
return tab.pivot
}).catch(()=>null)
}
function termPivotRefresh(){return Promise.all(termPivotTabs().map((tab)=>termPivotLoad(tab)))}
function termPivotState(tab){
if(!termPivotBound(tab))return null
if(tab.pivot===undefined){tab.pivot=null;termPivotLoad(tab)}
return tab.pivot&&tab.pivot.projectUid===tab.project.uid?tab.pivot:null
}
function termPivotTitle(tab,pivot){
if(tab.elevated)return "Elevated tabs do not use the project pivot "+pivot.endpoint+". Commands here go out directly."
if(pivot.error)return "The project pivot cannot be used in this session. "+pivot.error
if(tab.pivotOff)return "The project pivot "+pivot.endpoint+" is off for this session. Commands run directly."
const how=pivot.mode==="proxychains"?"Commands run from LOYA NG start with the proxychains4 prefix.":"Commands run from LOYA NG start with the proxy variables (ALL_PROXY, HTTPS_PROXY, HTTP_PROXY). Tools that ignore them are not routed."
return how+" Lines you type yourself are not changed. Scope checks are unchanged."
}
function termPivotText(tab,pivot){
if(tab.elevated)return "no pivot (elevated)"
if(pivot.error)return "pivot unavailable"
return tab.pivotOff?"pivot off":pivot.label
}
function termPivotClass(tab,pivot){return "pivot-chip"+(pivot.error?" pivot-chip-error":"")+(tab.pivotOff?" pivot-chip-off":"")}
function termPivotPaneChip(head,tab){
if(!head||typeof head.querySelector!=="function")return
let chip=head.querySelector(".pivot-chip")
const pivot=termPivotState(tab)
if(!pivot){if(chip)chip.remove();return}
if(!chip){
chip=document.createElement("span")
const cwd=head.querySelector(".terminal-pane-cwd")
if(cwd)head.insertBefore(chip,cwd)
else head.appendChild(chip)
}
chip.className=termPivotClass(tab,pivot)
chip.textContent=termPivotText(tab,pivot)
chip.title=termPivotTitle(tab,pivot)
}
function termPivotChipHtml(tab){
const pivot=termPivotState(tab)
if(!pivot||typeof termProjectEscape!=="function")return ""
return '<span class="'+termPivotClass(tab,pivot)+'" title="'+termProjectEscape(termPivotTitle(tab,pivot))+'">'+termProjectEscape(termPivotText(tab,pivot))+"</span>"
}
function termPivotMenuItems(tab){
const pivot=termPivotState(tab)
if(!pivot||tab.elevated)return []
const items=[{label:tab.pivotOff?"Use the pivot here ("+pivot.endpoint+")":"Stop using the pivot here",icon:"link",fn:()=>{tab.pivotOff=!tab.pivotOff;termPivotRender();if(typeof showStatusIsland==="function")showStatusIsland(tab.pivotOff?"Pivot off for this session":"Commands here run "+pivot.label)}}]
if(pivot.prefix&&!pivot.error&&typeof termStageCommand==="function")items.push({label:"Type the pivot prefix",icon:"edit",fn:()=>termStageCommand(pivot.prefix)})
return items
}
function termPivotWrap(text,meta){
if(typeof termState==="undefined"||typeof termProjectFind!=="function")return Promise.resolve(text)
const destination=(meta&&meta.destination)||termState.runDestination||"active"
const active=termProjectFind(termState.activeId)
const known=termPivotCached(active)
if(destination==="new"){if(known&&!active.elevated&&!active.pivotOff)termPivotToast("This command runs in a new tab, so the project pivot "+known.endpoint+" is not applied: it goes out directly.");return Promise.resolve(text)}
const tab=active
if(termPivotBound(tab)&&tab.elevated){if(known)termPivotToast("Elevated tabs do not use the project pivot "+known.endpoint+": this command goes out directly.");return Promise.resolve(text)}
if(!termPivotApplies(tab)||tab.pivotOff)return Promise.resolve(text)
return bridgeCall("pivot.wrap_session_command",[tab.sessionId,text,termPivotUse(meta)]).then((result)=>{
if(result&&typeof result.notice==="string"&&result.notice)termPivotToast(result.notice)
return result&&typeof result.command==="string"?result.command:text
},(error)=>{
if(TERM_PIVOT_MISSING.test(termPivotMessage(error)))return text
throw new Error(termPivotMessage(error)||"The project pivot could not be applied.")
})
}
if(typeof window!=="undefined"){
window.LoyaTerminalPivot={wrap:termPivotWrap,typedNotice:termPivotTypedNotice,refresh:termPivotRefresh,paneChip:termPivotPaneChip,chipHtml:termPivotChipHtml,menuItems:termPivotMenuItems}
if(typeof LoyaProjectTerminal!=="undefined"&&LoyaProjectTerminal&&typeof LoyaProjectTerminal.onChange==="function")LoyaProjectTerminal.onChange(()=>{termPivotRefresh()})
}
if(typeof document!=="undefined"&&typeof document.addEventListener==="function")document.addEventListener(TERM_PIVOT_EVENT,()=>{termPivotRefresh()})
if(typeof module!=="undefined"&&module.exports)module.exports={termPivotWrap,termPivotTypedNotice,termPivotLoad,termPivotRefresh,termPivotState,termPivotText,termPivotTitle,termPivotPaneChip,termPivotChipHtml,termPivotMenuItems,termPivotUse}
