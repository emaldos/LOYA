const TOOLS_KALI_MENU_CATEGORIES=[["01-info-gathering","recon"],["03-webapp-analysis","web"],["05-password-attacks","passwords"],["06-wireless-attacks","wireless"],["08-exploitation-tools","exploitation"],["09-sniffing-spoofing","sniffing"],["11-forensics","forensics"],["12-reporting-tools","reporting"]]
const TOOLS_DETECT_BUSY_TEXT="Checking Kali Linux, the first start can take a few seconds."
const TOOLS_CONFIRM_MODES=[["always","Always"],["risky","Only risky commands"],["never","Never"]]
let toolsSettingsPopover=null
function toolsDetectEscape(value){return typeof toolsEscape==="function"?toolsEscape(value):String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function toolsDetectPlural(count,word,plural){return count+" "+(count===1?word:(plural||word+"s"))}
function toolsDetectTools(){return typeof toolsKnownTools==="function"?toolsKnownTools():[]}
function toolsGuessCategory(entry){
if(entry&&entry.category)return String(entry.category)
const list=(entry&&entry.categories||[]).map((value)=>String(value).toLowerCase())
const found=TOOLS_KALI_MENU_CATEGORIES.find((pair)=>list.some((value)=>value.indexOf(pair[0])>=0))
return found?found[1]:"other"
}
function toolsMenuKind(entry){return entry&&(entry.kind==="gui"||entry.kind==="cli")?entry.kind:(entry&&entry.terminal?"cli":"gui")}
function toolsDetectWhere(platform){return platform==="linux"?"this machine":"Kali Linux (WSL)"}
function toolsDetectSummary(result){
const installed=(result.installed||[]).length,total=installed+(result.missing||[]).length
return "Checked "+toolsDetectWhere(result.platform)+" just now. "+installed+" of "+toolsDetectPlural(total,"tool")+" "+(installed===1?"is":"are")+" installed."
}
function toolsMissingTools(result,tools){
const byId={}
;(tools||[]).forEach((tool)=>{byId[tool.id]=tool})
return (result.missing||[]).map((toolId)=>byId[toolId]).filter(Boolean)
}
function toolsInstallAllCommand(missing){
const packages=[]
missing.forEach((tool)=>{const name=String(tool.package||"").trim();if(name&&/^[a-z0-9][a-z0-9+.-]{0,63}$/.test(name)&&packages.indexOf(name)<0)packages.push(name)})
return packages.length?"sudo apt install "+packages.join(" "):""
}
function toolsDetectItems(menu,chosen){return (menu||[]).filter((entry,index)=>chosen.has(index)).map((entry)=>({binary:String(entry.binary||""),name:String(entry.name||entry.binary||""),kind:toolsMenuKind(entry),category:toolsGuessCategory(entry)}))}
function toolsCategoryName(id){
if(typeof toolsPageState!=="undefined"&&typeof toolsCategoryLabel==="function"&&toolsPageState.categories.length)return toolsCategoryLabel(id,toolsPageState.categories)
const found=(typeof TOOLS_CATEGORY_FALLBACK!=="undefined"?TOOLS_CATEGORY_FALLBACK:[]).find((entry)=>entry[0]===id)
return found?found[1]:"Other"
}
function toolsDetectResultHtml(result,tools){
const missing=toolsMissingTools(result,tools)
const command=toolsInstallAllCommand(missing)
const menu=result.menu||[]
const names=missing.map((tool)=>tool.name)
const shown=names.slice(0,12).join(", ")+(names.length>12?" and "+(names.length-12)+" more":"")
let html='<p class="tl-det-summary">'+toolsDetectEscape(toolsDetectSummary(result))+'</p>'
if(missing.length)html+='<div class="tl-det-missing"><span><strong>Missing:</strong> '+toolsDetectEscape(shown)+'</span>'+(command?'<button type="button" class="tl-btn" data-det="copy-missing" title="'+toolsDetectEscape(command)+'"><i class="icon icon-copy"></i><span>Copy install command for all missing</span></button>':"")+'</div>'
if(!menu.length)return html+'<p class="tl-det-note">Nothing new in the Kali menu: every menu tool is already in your list.</p>'
html+='<p class="tl-det-note">Found in the Kali menu, not in your list (choose to add):</p><div class="tl-det-list" role="group" aria-label="Tools found in the Kali menu">'
menu.forEach((entry,index)=>{
const kind=toolsMenuKind(entry)
html+='<label class="tl-det-row"><input type="checkbox" class="tl-det-check" data-index="'+index+'"><span class="tl-det-name">'+toolsDetectEscape(entry.name||entry.binary)+'</span><span class="tl-det-kind tl-kind '+(kind==="gui"?"is-gui":"is-cli")+'">'+(kind==="gui"?"GUI":"CLI")+'</span><span class="tl-det-cat">'+toolsDetectEscape(toolsCategoryName(toolsGuessCategory(entry)))+'</span><span class="tl-det-path" title="'+toolsDetectEscape(entry.path||"")+'">'+toolsDetectEscape(entry.path||entry.binary||"")+'</span></label>'
})
return html+'</div>'
}
function toolsOpenDetect(){
if(typeof LoyaProfileCard==="undefined")return null
const body=document.createElement("div")
body.className="tl-det-body"
const chosen=new Set()
let result=null,running=false
const busyHtml='<p class="tl-det-busy" role="status"><span class="tl-spinner" aria-hidden="true"></span><span>'+TOOLS_DETECT_BUSY_TEXT+'</span></p>'
const addLabel=()=>chosen.size?"Add "+toolsDetectPlural(chosen.size,"tool"):"Add tools"
const card=LoyaProfileCard.open({
title:"Detect installed tools",icon:"refresh",size:"lg",className:"tl-det",body,
actions:[{id:"cancel",label:"Close"}],
onAction:(actionId)=>{
if(actionId==="settings"){card.close("action");if(typeof toolsOpenKaliSettings==="function")toolsOpenKaliSettings();return}
if(actionId==="retry"){run();return}
if(actionId==="add")addChosen()
}
})
const run=()=>{
if(running)return
running=true
chosen.clear()
body.innerHTML=busyHtml
card.setStatus("")
card.setActions([{id:"cancel",label:"Close"}])
bridgeCall("tools.detect").then((answer)=>{
running=false
result=answer||{}
if(typeof toolsAfterWrite==="function")toolsAfterWrite()
if(!card.isOpen())return
if(result.available===false){
body.innerHTML='<p class="tl-det-summary">'+toolsDetectEscape(result.reason||"Kali Linux is not set up.")+'</p>'
card.setActions([{id:"cancel",label:"Close"},{id:"settings",label:"Open Kali Linux on WSL settings",kind:"primary",icon:"settings"}])
return
}
body.innerHTML=toolsDetectResultHtml(result,toolsDetectTools())
const actions=[{id:"cancel",label:"Close"},{id:"retry",label:"Check again",icon:"refresh"}]
if((result.menu||[]).length)actions.push({id:"add",label:addLabel(),kind:"primary",icon:"add",disabled:true})
card.setActions(actions)
}).catch((error)=>{
running=false
if(!card.isOpen())return
body.innerHTML='<p class="tl-det-summary">Detect did not finish.</p>'
card.setStatus(typeof toolsErrorText==="function"?toolsErrorText(error,"Detect failed."):"Detect failed.","error")
card.setActions([{id:"cancel",label:"Close"},{id:"retry",label:"Try again",kind:"primary",icon:"refresh"}])
})
}
const addChosen=()=>{
if(!result||!chosen.size)return
const items=toolsDetectItems(result.menu,chosen)
card.setBusy(true)
bridgeCall("tools.add_detected",[items]).then((answer)=>{
card.setBusy(false)
const added=answer&&answer.added!==undefined?Number(answer.added)||0:items.length
card.close("saved")
if(typeof toolsSay==="function")toolsSay("Added "+toolsDetectPlural(added,"tool"),"success")
if(typeof toolsAfterWrite==="function")toolsAfterWrite()
}).catch((error)=>{card.setBusy(false);card.setStatus(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not add the tools."):"Could not add the tools.","error")})
}
body.addEventListener("change",(event)=>{
const check=event.target.closest(".tl-det-check")
if(!check)return
const index=Number(check.dataset.index)
if(check.checked)chosen.add(index);else chosen.delete(index)
card.setAction("add",{label:addLabel(),disabled:!chosen.size})
})
body.addEventListener("click",(event)=>{
if(!event.target.closest('[data-det="copy-missing"]')||!result)return
const command=toolsInstallAllCommand(toolsMissingTools(result,toolsDetectTools()))
if(command&&typeof toolsCopyText==="function")toolsCopyText(command,"Install command copied")
})
run()
return card
}
function toolsImportSummary(preview){
const path=String(preview.name||preview.path||"")
const file=path?path.split(/[\\/]/).pop():"The file"
const count=Number(preview.count)||0
const parts=[]
const aliases=Number(preview.alias_changes)||0,hotkeys=Number(preview.hotkeys_dropped)||0
if(aliases)parts.push(toolsDetectPlural(aliases,"alias","aliases")+" will get a number")
if(hotkeys)parts.push(toolsDetectPlural(hotkeys,"hot key")+" will be cleared because "+(hotkeys===1?"it is":"they are")+" taken")
return file+" has "+toolsDetectPlural(count,"tool")+"."+(parts.length?" "+parts.join(", ")+".":"")
}
function toolsImportBodyHtml(preview){
const skipped=preview.skipped||[]
let html='<p class="tl-imp-summary">'+toolsDetectEscape(toolsImportSummary(preview))+'</p>'
if(skipped.length)html+='<p class="tl-det-note">'+toolsDetectEscape(toolsDetectPlural(skipped.length,"record")+" will be skipped:")+'</p><ul class="tl-imp-skipped">'+skipped.map((entry)=>'<li><strong>'+toolsDetectEscape(entry&&entry.name||"Unnamed")+'</strong>: '+toolsDetectEscape(entry&&entry.reason||"not valid")+'</li>').join("")+'</ul>'
return html
}
function toolsOpenImport(){
if(typeof toolsPageState!=="undefined"&&toolsPageState.readOnly){if(typeof toolsSay==="function")toolsSay(TOOLS_READ_ONLY_TEXT,"error");return Promise.resolve(null)}
return bridgeCall("tools.import_file").then((preview)=>{
if(!preview||preview.cancelled||!preview.token)return null
return toolsOpenImportCard(preview)
}).catch((error)=>{if(typeof toolsSay==="function")toolsSay(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not read the file."):"Could not read the file.","error");return null})
}
function toolsOpenImportCard(preview){
if(typeof LoyaProfileCard==="undefined")return null
const count=Number(preview.count)||0
const card=LoyaProfileCard.open({
title:"Import tools",icon:"download",size:"md",className:"tl-imp",body:toolsImportBodyHtml(preview),
actions:[{id:"cancel",label:"Cancel"},{id:"import",label:"Import "+toolsDetectPlural(count,"tool"),kind:"primary",icon:"download",disabled:!count}],
onAction:(actionId)=>{
if(actionId!=="import")return
card.setBusy(true)
bridgeCall("tools.import_apply",[preview.token]).then((answer)=>{
card.setBusy(false)
card.close("saved")
const added=answer&&answer.added!==undefined?Number(answer.added)||0:count
if(typeof toolsSay==="function")toolsSay("Imported "+toolsDetectPlural(added,"tool"),"success")
if(typeof toolsAfterWrite==="function")toolsAfterWrite()
}).catch((error)=>{card.setBusy(false);card.setStatus(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not import the tools."):"Could not import the tools.","error")})
}
})
return card
}
function toolsSettingsHtml(settings,hiddenCount){
const mode=settings.confirm_mode||"risky"
const switchRow=(key,label,on)=>'<label class="pf-switch tl-pop-row"><input type="checkbox" data-setting="'+key+'"'+(on?" checked":"")+'><span class="pf-switch-track"></span><span>'+toolsDetectEscape(label)+'</span></label>'
return '<p class="pf-menu-title">Tool settings</p>'
+switchRow("hotkeys_enabled","Tool hot keys",settings.hotkeys_enabled!==false)
+'<div class="tl-pop-field"><span class="tl-pop-label">Ask before running</span><div class="pf-segment tl-pop-seg" role="radiogroup" aria-label="Ask before running">'+TOOLS_CONFIRM_MODES.map((pair)=>'<button type="button" role="radio" data-confirm="'+pair[0]+'" aria-checked="'+(pair[0]===mode?"true":"false")+'" class="'+(pair[0]===mode?"is-on":"")+'">'+toolsDetectEscape(pair[1])+'</button>').join("")+'</div></div>'
+switchRow("show_hidden","Show hidden built-in tools",!!settings.show_hidden)
+'<button type="button" class="tl-btn tl-pop-restore" data-pop="restore-hidden"'+(hiddenCount?"":" disabled")+'><i class="icon icon-restore"></i><span>Restore all hidden built-ins'+(hiddenCount?" ("+hiddenCount+")":"")+'</span></button>'
}
function toolsCloseSettings(){
if(toolsSettingsPopover&&toolsSettingsPopover.root&&document.contains(toolsSettingsPopover.root))toolsSettingsPopover.close()
toolsSettingsPopover=null
}
function toolsSaveSettings(patch){
if(typeof toolsPageState!=="undefined"&&toolsPageState.readOnly){if(typeof toolsSay==="function")toolsSay(TOOLS_READ_ONLY_TEXT,"error");return Promise.resolve(null)}
return bridgeCall("tools.set_settings",[patch]).then((settings)=>{
if(settings&&typeof toolsPageState!=="undefined")toolsPageState.settings=Object.assign({},toolsPageState.settings,settings)
return typeof toolsAfterWrite==="function"?toolsAfterWrite().then(()=>settings):settings
}).catch((error)=>{if(typeof toolsSay==="function")toolsSay(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not save the setting."):"Could not save the setting.","error");return null})
}
function toolsRestoreHidden(){
const hidden=(typeof toolsPageState!=="undefined"?toolsPageState.tools:[]).filter((tool)=>tool.hidden)
if(!hidden.length)return Promise.resolve(0)
return hidden.reduce((chain,tool)=>chain.then((count)=>bridgeCall("tools.set_hidden",[tool.id,false]).then(()=>count+1).catch(()=>count)),Promise.resolve(0)).then((count)=>{
if(typeof toolsSay==="function")toolsSay("Restored "+toolsDetectPlural(count,"built-in tool"),"success")
return (typeof toolsAfterWrite==="function"?toolsAfterWrite():Promise.resolve()).then(()=>count)
})
}
function toolsOpenSettings(anchor){
if(typeof LoyaProfileValues==="undefined"||!anchor)return null
toolsCloseSettings()
const state=typeof toolsPageState!=="undefined"?toolsPageState:{settings:{},tools:[],readOnly:false}
const hiddenCount=state.tools.filter((tool)=>tool.hidden).length
const popover=LoyaProfileValues.openPopover(anchor,toolsSettingsHtml(state.settings||{},hiddenCount),{className:"tl-pop",label:"Tool settings",initialFocus:"input"})
popover.root.id="toolsSettingsPop"
toolsSettingsPopover=popover
if(state.readOnly){popover.root.querySelectorAll("input,button").forEach((element)=>{element.disabled=true;element.title=TOOLS_READ_ONLY_TEXT})}
const rect=anchor.getBoundingClientRect()
popover.root.style.left=Math.round(Math.max(8,Math.min(rect.right-popover.root.offsetWidth,window.innerWidth-popover.root.offsetWidth-8)))+"px"
popover.root.addEventListener("change",(event)=>{
const input=event.target.closest("[data-setting]")
if(!input)return
const patch={}
patch[input.dataset.setting]=input.checked
toolsSaveSettings(patch)
})
popover.root.addEventListener("click",(event)=>{
const mode=event.target.closest("[data-confirm]")
if(mode){
popover.root.querySelectorAll("[data-confirm]").forEach((button)=>{const on=button===mode;button.classList.toggle("is-on",on);button.setAttribute("aria-checked",on?"true":"false")})
toolsSaveSettings({confirm_mode:mode.dataset.confirm})
return
}
if(event.target.closest('[data-pop="restore-hidden"]')){toolsCloseSettings();toolsRestoreHidden()}
})
return popover
}
if(typeof module!=="undefined"&&module.exports)module.exports={TOOLS_KALI_MENU_CATEGORIES,TOOLS_DETECT_BUSY_TEXT,toolsGuessCategory,toolsMenuKind,toolsDetectSummary,toolsMissingTools,toolsInstallAllCommand,toolsDetectItems,toolsDetectResultHtml,toolsImportSummary,toolsImportBodyHtml,toolsSettingsHtml}
