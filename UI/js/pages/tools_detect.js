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
const TOOLS_OUTPUT_COUNT_PARTS=[["records_new","new record","new records"],["records_updated","updated record","updated records"],["ports_new","new port","new ports"],["ports_updated","updated port","updated ports"],["values_new","new value","new values"],["invalid","skipped entry","skipped entries"]]
const TOOLS_OUTPUT_ROWS_MAX=60
function toolsOutputCountsText(counts){
const parts=TOOLS_OUTPUT_COUNT_PARTS.filter((part)=>(Number(counts&&counts[part[0]])||0)>0).map((part)=>{const value=Number(counts[part[0]])||0;return value+" "+(value===1?part[1]:part[2])})
return parts.length?parts.join(", ")+".":"Nothing new for this profile."
}
function toolsOutputHasChanges(counts){return TOOLS_OUTPUT_COUNT_PARTS.some((part)=>part[0]!=="invalid"&&(Number(counts&&counts[part[0]])||0)>0)}
function toolsOutputOsintNotes(plan){
if(!plan)return []
const notes=[]
const held=Number(plan.osint&&plan.osint.held!==undefined?plan.osint.held:plan.held_count)||0
const credentials=Number(plan.osint&&plan.osint.credentials!==undefined?plan.osint.credentials:plan.credential_count)||0
const shots=Number(plan.screenshot_count)||0
if(held)notes.push(toolsDetectPlural(held,"result")+" held for your review (personal, out of scope or in conflict).")
if(credentials)notes.push(toolsDetectPlural(credentials,"credential")+(credentials===1?" goes":" go")+" to Loot, never into the profile.")
if(shots)notes.push(toolsDetectPlural(shots,"screenshot")+" will be attached as sealed evidence.")
if(plan.raw_kept)notes.push("The raw output is kept as sealed evidence, with secrets removed.")
if(plan.osint_review)notes.push("New results wait unchecked in the OSINT review of the profile.")
return notes
}
function toolsOutputPreviewHtml(plan){
const counts=plan&&plan.counts||{}
const rows=(plan&&plan.rows||[]).slice(0,TOOLS_OUTPUT_ROWS_MAX)
const notes=toolsOutputOsintNotes(plan)
const head='<p class="tl-out-summary" role="status">'+toolsDetectEscape(String(plan&&plan.format_label||"Output")+": "+toolsDetectPlural(Number(plan&&plan.host_count)||0,"host")+", "+toolsDetectPlural(Number(plan&&plan.port_count)||0,"port")+". "+toolsOutputCountsText(counts))+'</p>'+(notes.length?'<ul class="tl-out-notes">'+notes.map((note)=>'<li>'+toolsDetectEscape(note)+'</li>').join("")+'</ul>':"")
if(!rows.length)return head
return head+'<table class="tl-out-table"><caption class="tl-out-caption">Changes for '+toolsDetectEscape(plan.target_name||"the profile")+'</caption><thead><tr><th scope="col">Change</th><th scope="col">Where</th><th scope="col">Value</th></tr></thead><tbody>'+rows.map((row)=>'<tr><td>'+toolsDetectEscape(String(row.action||row.change||row.kind||""))+'</td><td>'+toolsDetectEscape(String(row.label||row.path||row.section||row.field||""))+'</td><td class="tl-out-value">'+toolsDetectEscape(row.value!==undefined?String(row.value):String(row.display||row.title||""))+'</td></tr>').join("")+'</tbody></table>'+((plan.rows||[]).length>rows.length?'<p class="tl-det-note">'+toolsDetectEscape("+"+((plan.rows||[]).length-rows.length)+" more")+'</p>':"")
}
function toolsOutputTargetsHtml(targets,chosen){
if(!targets.length)return '<option value="">No profile yet, add one on the Profiles page</option>'
return targets.map((target)=>'<option value="'+toolsDetectEscape(target.id)+'"'+(target.id===chosen?" selected":"")+'>'+toolsDetectEscape((target.name||target.id)+(String(target.status||"").toLowerCase()==="live"?" (live)":""))+'</option>').join("")
}
function toolsOutputBodyHtml(tool,spec){
const formats=(spec&&spec.formats||[]).join(", ")
return '<div class="tl-out">'
+'<p class="tl-field-hint">'+toolsDetectEscape("Paste what "+(tool&&tool.name||"the tool")+" printed, or choose its output file. Hosts, ports and services go into the profile through the normal import, with a preview first."+(formats?" Formats: "+formats+".":""))+'</p>'
+'<div class="tl-field"><label class="tl-field-label" for="tlOutTarget">Profile</label><select class="tl-input tl-select" id="tlOutTarget" data-out="target"></select></div>'
+toolsOutputInputHtml(spec)
+'<div class="tl-field"><label class="tl-field-label" for="tlOutText">Output</label><textarea class="tl-input tl-textarea tl-out-text" id="tlOutText" data-out="text" rows="8" spellcheck="false" autocomplete="off" placeholder="Nmap scan report for ..."></textarea></div>'
+'<div class="tl-out-preview" data-out="preview" aria-live="polite"></div>'
+'</div>'
}
function toolsOutputInputKind(spec){const inputs=spec&&Array.isArray(spec.inputs)?spec.inputs:[];return inputs.indexOf("email")>=0?"email":inputs.indexOf("username")>=0?"username":""}
function toolsOutputInputHtml(spec){
const kind=toolsOutputInputKind(spec)
if(!kind)return ""
return '<div class="tl-field"><label class="tl-field-label" for="tlOutInput">'+(kind==="email"?"Email the tool checked":"Username the tool checked")+'</label><input type="'+(kind==="email"?"email":"text")+'" class="tl-input is-mono" id="tlOutInput" data-out="input" autocomplete="off" spellcheck="false" placeholder="'+(kind==="email"?"name@example.com":"jexample")+'"><span class="tl-field-hint">Only needed when the output does not name it.</span></div>'
}
function toolsOutputOptions(spec,input){const kind=toolsOutputInputKind(spec);const value=input?String(input.value||"").trim():"";const options={};if(kind&&value)options[kind]=value;return options}
function toolsOutputLiveTarget(targets){const live=targets.find((target)=>String(target.status||"").toLowerCase()==="live");return live?live.id:(targets[0]?targets[0].id:"")}
function toolsOpenOutputImport(tool,spec){
if(!tool||typeof LoyaProfileCard==="undefined")return null
const body=document.createElement("div")
body.innerHTML=toolsOutputBodyHtml(tool,spec)
const select=body.querySelector('[data-out="target"]'),area=body.querySelector('[data-out="text"]'),preview=body.querySelector('[data-out="preview"]'),input=body.querySelector('[data-out="input"]')
let plan=null
const error=(value,fallback)=>typeof toolsErrorText==="function"?toolsErrorText(value,fallback):fallback
const reset=()=>{if(!plan)return;plan=null;preview.innerHTML="";card.setAction("import",{disabled:true});card.setStatus("")}
const show=(result)=>{
if(!result||result.cancelled)return
plan=result
if(result.file)card.setSubtitle(String(result.file))
preview.innerHTML=toolsOutputPreviewHtml(result)
card.setAction("import",{disabled:!toolsOutputHasChanges(result.counts)})
card.setStatus(toolsOutputHasChanges(result.counts)?"Check the changes, then import.":"Nothing new to import.")
}
const run=(fromFile)=>{
if(!select.value){card.setStatus("Choose the profile first.","error");select.focus();return}
if(!fromFile&&!area.value.trim()){card.setStatus("Paste the output first, or choose a file.","error");area.focus();return}
card.setBusy(true)
card.setStatus(fromFile==="folder"?"Choose the report folder...":fromFile?"Choose the output file...":"Reading the output...")
bridgeCall("tools.output_preview",[tool.id,select.value,fromFile?"":area.value,fromFile==="folder"?"folder":!!fromFile,toolsOutputOptions(spec,input)]).then((result)=>{card.setBusy(false);if(result&&result.cancelled){card.setStatus("");return}show(result)}).catch((failure)=>{card.setBusy(false);plan=null;preview.innerHTML="";card.setAction("import",{disabled:true});card.setStatus(error(failure,"Could not read the output."),"error")})
}
const card=LoyaProfileCard.open({
title:"Import "+(tool.name||"tool")+" output",icon:"upload",size:"lg",className:"tl-ed tl-out-card",body,initialFocus:'[data-out="text"]',
actions:[{id:"cancel",label:"Cancel"}].concat(spec&&spec.reads_folder?[{id:"folder",label:"Choose report folder...",icon:"folder"}]:[]).concat([{id:"file",label:"Choose file...",icon:"folder"},{id:"preview",label:"Preview",icon:"search"},{id:"import",label:"Import into profile",kind:"primary",icon:"upload",disabled:true}]),
onAction:(actionId)=>{
if(actionId==="folder"){run("folder");return}
if(actionId==="file"){run(true);return}
if(actionId==="preview"){run(false);return}
if(actionId!=="import"||!plan)return
card.setBusy(true)
card.setStatus("Importing...")
const done=plan
bridgeCall("tools.output_apply",[plan.plan_id,{},tool.id].concat(plan.screenshots_token?[plan.screenshots_token]:[])).then((summary)=>{
card.setBusy(false)
card.close("saved")
const shots=summary&&summary.screenshots&&summary.screenshots.saved?" "+toolsDetectPlural(summary.screenshots.saved,"screenshot")+" attached as evidence.":""
const message="Imported into "+(done.target_name||"the profile")+": "+toolsOutputCountsText(summary&&summary.counts||done.counts)+shots
const review=done.osint_review&&typeof LoyaToolsOsint!=="undefined"&&LoyaToolsOsint?{action:{label:"Review in OSINT",onClick:()=>LoyaToolsOsint.openReview(done.target_id)}}:null
if(review&&typeof showToast==="function")showToast(message,"success",undefined,review)
else if(typeof toolsSay==="function")toolsSay(message,"success")
}).catch((failure)=>{card.setBusy(false);card.setStatus(error(failure,"Could not import the output."),"error")})
}
})
select.addEventListener("change",reset)
area.addEventListener("input",reset)
if(input)input.addEventListener("input",reset)
bridgeCall("tools.output_targets").then((list)=>{
const targets=(Array.isArray(list)?list:[]).filter((target)=>target&&target.id)
select.innerHTML=toolsOutputTargetsHtml(targets,toolsOutputLiveTarget(targets))
}).catch(()=>{select.innerHTML=toolsOutputTargetsHtml([],"")})
return card
}
if(typeof module!=="undefined"&&module.exports)module.exports={toolsOutputOsintNotes,toolsOutputInputKind,toolsOutputInputHtml,toolsOutputOptions,toolsOutputCountsText,toolsOutputHasChanges,toolsOutputPreviewHtml,toolsOutputTargetsHtml,toolsOutputBodyHtml,toolsOutputLiveTarget,TOOLS_KALI_MENU_CATEGORIES,TOOLS_DETECT_BUSY_TEXT,toolsGuessCategory,toolsMenuKind,toolsDetectSummary,toolsMissingTools,toolsInstallAllCommand,toolsDetectItems,toolsDetectResultHtml,toolsImportSummary,toolsImportBodyHtml,toolsSettingsHtml}
