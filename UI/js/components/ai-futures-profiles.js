const AIFP_FRAGMENT_URL="../pages/ai-futures-profiles.html"
const AIFP_NAME_LIMIT=80
const AIFP_HISTORY_PAGE=20
const AIFP_VERSIONS_LIMIT=200
const AIFP_PASSWORD_MIN=8
const AIFP_BRIDGE_METHODS=["profiles_list","profile_get","profile_save","profile_delete","start_from_profile","history_list","history_get","history_forget","history_repeat","validate","pick_output_folder","validate_package"]
const AIFP_OVERRIDE_KEYS=["dataset_version","base_version","incremental","output"]
const AIFP_FILTER_KEYS=["dataset_key","profile_id","state","limit","offset"]
const AIFP_HISTORY_STATES=["done","cancelled","locked","failed"]
const AIFP_OUTPUT_MODES=["folder","zip","encrypted"]
const AIFP_VERSION_PATTERN=/^\d+\.\d+\.\d+$/
const AIFP_STATE_LABELS={done:"Finished",cancelled:"Cancelled",locked:"Stopped by the app lock",failed:"Failed"}
const AIFP_MODE_LABELS={folder:"Folder",zip:"ZIP file",encrypted:"Encrypted package"}
const AIFP_KEY_STORE_LABELS={encrypted:"Kept in the encrypted store",keyring:"Kept in the system keyring",session:"Kept for this session only"}
const AIFP_COUNT_KEYS=["source","approved","exported","skipped","quarantined","duplicate"]
const AIFP_COUNT_LABELS={source:"read",approved:"approved",exported:"rows",skipped:"skipped",quarantined:"quarantined",duplicate:"duplicates"}
const AIFP_CHANGE_KEYS=["added","changed","unchanged","deleted"]
const AIFP_SPLITS=["train","validation","test"]
let aifpState={root:null,body:null,token:0,loading:null,profiles:[],details:{},active:null,history:{items:[],total:0,offset:0,dataset:"",state:"",token:0},box:null,startedJob:null}
function aifpEsc(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function aifpText(value){return String(value===undefined||value===null?"":value)}
function aifpList(value){return Array.isArray(value)?value:[]}
function aifpClone(value){return value===undefined?undefined:JSON.parse(JSON.stringify(value))}
function aifpNumber(value){const number=Number(value);return isFinite(number)?number.toLocaleString("en-US"):aifpText(value)}
function aifpCode(code){return aifpText(code).replace(/[_.]+/g," ").trim()}
function aifpCall(method,args){return {method:"aiFutures."+method,args:args||[]}}
function aifpCleanName(text){return aifpText(text).split(/\s+/).filter(Boolean).join(" ")}
function aifpCheckName(name,profiles,exceptId){
const clean=aifpCleanName(name)
if(!clean)return "Give the export profile a name."
if(clean.length>AIFP_NAME_LIMIT)return "An export profile name has at most "+AIFP_NAME_LIMIT+" characters."
if(aifpList(profiles).some((profile)=>profile.id!==exceptId&&aifpText(profile.name).toLowerCase()===clean.toLowerCase()))return "Another export profile already has that name."
return ""
}
function aifpVersionParts(version){return AIFP_VERSION_PATTERN.test(aifpText(version).trim())?aifpText(version).trim().split(".").map((part)=>parseInt(part,10)):null}
function aifpCompareVersions(left,right){const a=aifpVersionParts(left)||[0,0,0];const b=aifpVersionParts(right)||[0,0,0];for(let index=0;index<3;index++){if(a[index]!==b[index])return a[index]-b[index]}return 0}
function aifpBumpVersion(version){const parts=aifpVersionParts(version);return parts?parts[0]+"."+parts[1]+"."+(parts[2]+1):""}
function aifpDoneVersions(items){const versions=[];aifpList(items).forEach((item)=>{if(item&&item.state==="done"&&aifpVersionParts(item.dataset_version)&&!versions.includes(item.dataset_version))versions.push(item.dataset_version)});return versions.sort((a,b)=>aifpCompareVersions(b,a))}
function aifpSaveSettings(settings,storedFolder){
const out=aifpClone(settings)||{}
delete out.base_version
const output=out.output&&typeof out.output==="object"?out.output:{mode:"folder"}
const folder=aifpText(output.folder)||aifpText(storedFolder)
out.output=folder?{mode:output.mode||"folder",folder}:{mode:output.mode||"folder"}
return out
}
function aifpOverrides(choice){
const value=choice||{}
const out={}
const version=aifpText(value.version).trim()
if(version)out.dataset_version=version
out.incremental=value.incremental===true
if(out.incremental&&aifpText(value.base).trim())out.base_version=aifpText(value.base).trim()
const output={mode:AIFP_OUTPUT_MODES.includes(value.mode)?value.mode:"folder"}
if(aifpText(value.folder))output.folder=aifpText(value.folder)
out.output=output
return out
}
function aifpEffectiveSettings(settings,overrides,defaultFolder,suggestedVersion){
const out=aifpClone(settings)||{}
const value=overrides||{}
out.dataset_version=aifpText(value.dataset_version)||aifpText(suggestedVersion)||aifpText(out.dataset_version)
out.base_version=value.incremental===true&&value.base_version?value.base_version:null
const output=value.output||{}
const folder=aifpText(output.folder)||aifpText(defaultFolder)
out.output=folder?{mode:output.mode||"folder",folder}:{mode:output.mode||"folder"}
return out
}
function aifpCheckExport(choice,context){
const value=choice||{}
const check=context||{}
const problems=[]
const version=aifpText(value.version).trim()
if(version&&!aifpVersionParts(version))problems.push("A dataset version looks like 1.0.0.")
if(value.incremental===true){
if(!aifpText(value.base).trim())problems.push("Choose the base version of an incremental export, or export in full.")
else if(version&&aifpCompareVersions(version,value.base)<=0)problems.push("The new dataset version must be higher than its base version.")
}
if(!aifpText(value.folder)&&!aifpText(check.defaultFolder))problems.push("Choose the folder the dataset package is written to.")
if(value.mode==="encrypted"){
const password=aifpText(check.password)
if(!password)problems.push("Set a password for the encrypted package.")
else if(password.length<AIFP_PASSWORD_MIN)problems.push("The export password must be at least "+AIFP_PASSWORD_MIN+" characters.")
else if(password!==aifpText(check.confirm))problems.push("The two passwords do not match.")
}else if(check.needsPin&&!aifpText(check.pin))problems.push("Encryption at rest is on, so a readable package needs your LOYA password.")
return problems
}
function aifpProfilesListCall(){return aifpCall("profiles_list",[])}
function aifpProfileGetCall(profileId){return aifpCall("profile_get",[aifpText(profileId)])}
function aifpProfileSaveCall(profileId,name,settings){const profile={};if(profileId)profile.id=aifpText(profileId);profile.name=aifpCleanName(name);profile.settings=aifpClone(settings)||{};return aifpCall("profile_save",[profile])}
function aifpProfileDeleteCall(profileId,forgetData){return aifpCall("profile_delete",[aifpText(profileId),forgetData===true])}
function aifpSecrets(overrides,secrets){const values=secrets||{};const encrypted=overrides&&overrides.output&&overrides.output.mode==="encrypted";return [!encrypted&&values.needsPin&&values.pin?aifpText(values.pin):null,encrypted&&values.password?aifpText(values.password):null]}
function aifpStartFromProfileCall(profileId,overrides,secrets){return aifpCall("start_from_profile",[aifpText(profileId),aifpClone(overrides)].concat(aifpSecrets(overrides,secrets)))}
function aifpHistoryRepeatCall(exportId,overrides,secrets){return aifpCall("history_repeat",[aifpText(exportId),aifpClone(overrides)].concat(aifpSecrets(overrides,secrets)))}
function aifpHistoryListCall(filters){
const value=filters||{}
const out={}
if(aifpText(value.dataset_key))out.dataset_key=aifpText(value.dataset_key)
if(aifpText(value.profile_id))out.profile_id=aifpText(value.profile_id)
if(AIFP_HISTORY_STATES.includes(value.state))out.state=value.state
const limit=parseInt(value.limit,10)
out.limit=limit>=1&&limit<=AIFP_VERSIONS_LIMIT?limit:AIFP_HISTORY_PAGE
out.offset=Math.max(0,parseInt(value.offset,10)||0)
return aifpCall("history_list",[out])
}
function aifpHistoryGetCall(exportId){return aifpCall("history_get",[aifpText(exportId)])}
function aifpHistoryForgetCall(exportId){return aifpCall("history_forget",[aifpText(exportId),null])}
function aifpHistoryForgetDatasetCall(datasetKey){return aifpCall("history_forget",[null,aifpText(datasetKey)])}
function aifpValidateCall(settings){return aifpCall("validate",[aifpClone(settings)])}
function aifpPickFolderCall(){return aifpCall("pick_output_folder",[])}
function aifpValidatePackageCall(pathValue){return aifpCall("validate_package",[aifpText(pathValue)])}
function aifpWarnings(summary,detail){
const out=[]
const info=detail||summary||{}
if(detail&&detail.valid===false)aifpList(detail.errors).forEach((message)=>out.push({kind:"error",text:"These settings need a fix before export: "+aifpText(message)}))
if(info.pseudonyms_stable===false)out.push({kind:"warn",text:"The pseudonym key of this profile is kept for this session only, so target pseudonyms change after a lock or a restart. Turn on encryption at rest in Settings > Security so LOYA can keep the key in its encrypted store."})
if(info.key_store==="keyring")out.push({kind:"note",text:"The pseudonym key is kept in the system keyring. Turning on encryption at rest moves it into the encrypted store the next time you save this profile."})
return out
}
function aifpWarningsHtml(warnings){return aifpList(warnings).map((item)=>`<p class="aif-line aifp-${aifpEsc(item.kind)}">${aifpEsc(item.text)}</p>`).join("")}
function aifpLastExportText(summary){
const last=summary&&summary.last_export
if(!last)return "Never exported"
return "Version "+aifpText(last.dataset_version)+(last.base_version?" on base "+aifpText(last.base_version):", full")+(last.finished_at?", "+aifpText(last.finished_at).replace("T"," ").slice(0,16):"")
}
function aifpProfilesTableHtml(profiles,details,activeId){
const rows=aifpList(profiles)
if(!rows.length)return `<p class="aif-empty">No export profiles yet. Set up the dataset below, give it a name and save it as a profile.</p>`
const known=details||{}
return `<table class="aif-table"><caption>Saved export profiles</caption><thead><tr><th scope="col">Name</th><th scope="col">Dataset</th><th scope="col">Last export</th><th scope="col">Next</th><th scope="col">Output</th><th scope="col">Pseudonym key</th><th scope="col">Actions</th></tr></thead><tbody>${rows.map((profile)=>{
const detail=known[profile.id]
const badges=[profile.id===activeId?`<span class="aif-badge">In use</span>`:"",detail&&detail.valid===false?`<span class="aif-badge error">Settings need a fix</span>`:detail&&detail.valid===true?`<span class="aif-badge ok">Valid</span>`:"",profile.pseudonyms_stable===false?`<span class="aif-badge warn">Pseudonyms change after a lock</span>`:""].join("")
const errors=detail&&detail.valid===false?`<span class="aif-excerpt">${aifpEsc(aifpList(detail.errors).join(" "))}</span>`:""
const next=profile.next_version?"Version "+profile.next_version+(profile.next_base_version?" on base "+profile.next_base_version:", full"):""
const output=(AIFP_MODE_LABELS[profile.output_mode]||aifpCode(profile.output_mode))+(profile.output_folder?"":", no folder stored")
return `<tr><td class="aif-text-cell"><strong>${aifpEsc(profile.name)}</strong>${badges}${errors}<span class="aif-excerpt">${aifpEsc(aifpList(profile.profiles).join(", "))}, ${aifpEsc(aifpList(profile.sources).length)} sources</span></td><td>${aifpEsc(profile.dataset_name)}<span class="aif-excerpt">${aifpEsc(profile.dataset_key)}</span></td><td>${aifpEsc(aifpLastExportText(profile))}</td><td>${aifpEsc(next)}</td><td>${aifpEsc(output)}${profile.output_folder?`<span class="aif-excerpt"><code class="aif-code">${aifpEsc(profile.output_folder)}</code></span>`:""}</td><td>${aifpEsc(AIFP_KEY_STORE_LABELS[profile.key_store]||aifpCode(profile.key_store))}</td><td><div class="aifp-actions"><button type="button" class="set-btn" data-aifp-use="${aifpEsc(profile.id)}" aria-label="${aifpEsc("Use the profile "+profile.name)}">Use</button><button type="button" class="set-btn" data-aifp-export="${aifpEsc(profile.id)}" aria-label="${aifpEsc("Export from the profile "+profile.name)}">Export...</button></div></td></tr>`
}).join("")}</tbody></table>`
}
function aifpCountsText(counts){const values=counts||{};const parts=AIFP_COUNT_KEYS.filter((key)=>values[key]!==undefined).map((key)=>aifpNumber(values[key])+" "+AIFP_COUNT_LABELS[key]);return parts.join(", ")}
function aifpSplitsText(splits){const values=splits||{};return AIFP_SPLITS.some((name)=>values[name]!==undefined)?AIFP_SPLITS.map((name)=>name+" "+aifpNumber(values[name]||0)).join(", "):""}
function aifpChangesText(changes){
if(!changes||typeof changes!=="object"||!Object.keys(changes).length)return "Full export"
return AIFP_CHANGE_KEYS.map((key)=>aifpNumber(changes[key]||0)+" "+key).join(", ")
}
function aifpHistoryTableHtml(items){
const rows=aifpList(items)
if(!rows.length)return `<p class="aif-empty">No exports in the history yet.</p>`
return `<table class="aif-table"><caption>Exports, newest first</caption><thead><tr><th scope="col">Name</th><th scope="col">Version</th><th scope="col">Base</th><th scope="col">State</th><th scope="col">Finished</th><th scope="col">Counts</th><th scope="col">Splits</th><th scope="col">Deletions</th><th scope="col">Changes</th><th scope="col">Manifest SHA-256</th><th scope="col">Output</th><th scope="col">Actions</th></tr></thead><tbody>${rows.map((item)=>{
const readable=item.state==="done"&&!item.encrypted&&!!item.output_path
const state=AIFP_STATE_LABELS[item.state]||aifpCode(item.state)
const name=aifpText(item.output_name||item.dataset_name)
return `<tr><td class="aif-text-cell"><strong>${aifpEsc(name)}</strong><span class="aif-excerpt">${aifpEsc(item.dataset_key)}</span></td><td class="aifp-nowrap">${aifpEsc(item.dataset_version)}</td><td class="aifp-nowrap">${aifpEsc(item.base_version||"None")}</td><td>${aifpEsc(state)}${item.message&&item.state!=="done"?`<span class="aif-excerpt">${aifpEsc(item.message)}</span>`:""}</td><td>${aifpEsc(aifpText(item.finished_at).replace("T"," ").slice(0,19))}</td><td>${aifpEsc(aifpCountsText(item.counts))}</td><td>${aifpEsc(aifpSplitsText(item.splits))}</td><td>${aifpEsc(aifpNumber(item.deletions||0))}</td><td>${aifpEsc(item.state==="done"?aifpChangesText(item.changes):"")}</td><td><code class="aif-code">${aifpEsc(item.manifest_sha256||"")}</code></td><td>${aifpEsc(AIFP_MODE_LABELS[item.output_mode]||aifpCode(item.output_mode))}${item.output_path?`<span class="aif-excerpt"><code class="aif-code">${aifpEsc(item.output_path)}</code></span>`:""}</td><td><div class="aifp-actions"><button type="button" class="set-btn" data-aifh-repeat="${aifpEsc(item.export_id)}" aria-label="${aifpEsc("Repeat the export "+name+" "+item.dataset_version)}">Repeat...</button>${readable?`<button type="button" class="set-btn" data-aifh-validate="${aifpEsc(item.export_id)}" aria-label="${aifpEsc("Validate the package "+name)}">Validate</button>`:""}<button type="button" class="set-btn danger" data-aifh-forget="${aifpEsc(item.export_id)}" aria-label="${aifpEsc("Forget the export "+name+" "+item.dataset_version)}">Forget</button></div></td></tr>`
}).join("")}</tbody></table>`
}
function aifpDatasetOptions(profiles,items,selected,currentKey){
const options=[{value:"",label:"All datasets"},{value:"adhoc",label:"Ad hoc exports (adhoc)"}]
aifpList(profiles).forEach((profile)=>options.push({value:profile.dataset_key,label:"Profile: "+aifpText(profile.name)}))
aifpList(items).map((item)=>item.dataset_key).concat([currentKey,selected]).forEach((key)=>{if(key&&!options.some((option)=>option.value===key))options.push({value:key,label:"Review scope: "+key})})
return options
}
function aifpOptionsHtml(options,selected){return aifpList(options).map((option)=>`<option value="${aifpEsc(option.value)}"${option.value===selected?" selected":""}>${aifpEsc(option.label)}</option>`).join("")}
function aifpPageInfo(history){const total=Number(history&&history.total)||0;const offset=Number(history&&history.offset)||0;const pages=Math.max(1,Math.ceil(total/AIFP_HISTORY_PAGE));return {text:"Page "+Math.min(pages,Math.floor(offset/AIFP_HISTORY_PAGE)+1)+" of "+pages,hasPrevious:offset>0,hasNext:offset+AIFP_HISTORY_PAGE<total}}
function aifpBoxFor(kind,source,detail,versions){
const info=source||{}
const settings=(detail&&detail.settings)||(info&&info.settings)||{}
const output=settings.output||{}
const done=aifpDoneVersions(versions)
if(kind==="profile"){
const base=info.next_base_version&&done.includes(info.next_base_version)?info.next_base_version:done[0]||""
return {kind,id:info.id,name:aifpText(info.name),datasetKey:info.dataset_key,settings,version:aifpText(info.next_version),suggested:aifpText(info.next_version),versions:done,base,incremental:!!base,mode:AIFP_OUTPUT_MODES.includes(info.output_mode)?info.output_mode:"folder",defaultFolder:aifpText(info.output_folder||output.folder),folder:"",folderName:""}
}
const base=done[0]||""
return {kind,id:info.export_id,name:aifpText(info.output_name||info.dataset_name),datasetKey:info.dataset_key,settings,version:"",suggested:aifpBumpVersion(done[0]||info.dataset_version)||aifpText(info.dataset_version),versions:done,base,incremental:!!base,mode:AIFP_OUTPUT_MODES.includes(info.output_mode)?info.output_mode:AIFP_OUTPUT_MODES.includes(output.mode)?output.mode:"folder",defaultFolder:aifpText(output.folder),folder:"",folderName:""}
}
function aifpBoxIntro(box){
if(!box)return ""
const what=box.kind==="profile"?"Exports the saved settings of "+box.name+".":"Repeats the export "+box.name+" with its stored settings."
const versions=box.versions.length?" Finished versions: "+box.versions.join(", ")+".":" Nothing of this dataset was exported yet, so this export is full."
return what+versions+" The suggested version is "+(box.suggested||"the next free one")+"."
}
function aifpEl(id){return typeof document!=="undefined"?document.getElementById(id):null}
function aifpSetText(id,text,kind){const el=aifpEl(id);if(!el)return;el.textContent=aifpText(text);el.classList.toggle("error",kind==="error");el.classList.toggle("ok",kind==="ok")}
function aifpSetHtml(id,html){const el=aifpEl(id);if(el)el.innerHTML=html}
function aifpShow(id,on){const el=aifpEl(id);if(el)el.classList.toggle("hidden",!on)}
function aifpBusy(id,on){const el=aifpEl(id);if(!el)return;el.disabled=!!on;el.setAttribute("aria-busy",on?"true":"false")}
function aifpMessage(error,fallback){return error&&error.message?String(error.message):fallback}
function aifpInvoke(spec){return bridgeCall(spec.method,spec.args)}
function aifpCatalog(){return typeof aifState!=="undefined"&&aifState&&aifState.catalog?aifState.catalog:{}}
function aifpFormSettings(){return typeof aifGetSettings==="function"?aifGetSettings():null}
function aifpProfile(profileId){return aifpState.profiles.find((profile)=>profile.id===profileId)||null}
function aifpRenderProfiles(){aifpSetHtml("aifpList",aifpProfilesTableHtml(aifpState.profiles,aifpState.details,aifpState.active));aifpRenderActive();aifpRenderDatasets()}
function aifpRenderActive(){
const detail=aifpState.active?aifpState.details[aifpState.active]:null
aifpShow("aifpActive",!!detail)
if(!detail){aifpShow("aifpRenameRow",false);return}
aifpSetText("aifpActiveText","The form below shows the settings of "+aifpText(detail.name)+". Preview, review and export use its own review scope "+aifpText(detail.dataset_key)+", so approve its records here. Save changes to keep edits in the profile.")
aifpSetHtml("aifpActiveWarnings",aifpWarningsHtml(aifpWarnings(aifpProfile(detail.id),detail)))
}
function aifpRenderDatasets(){
const select=aifpEl("aifhDataset")
if(!select)return
const form=aifpFormSettings()
select.innerHTML=aifpOptionsHtml(aifpDatasetOptions(aifpState.profiles,aifpState.history.items,aifpState.history.dataset,form&&form.dataset_key),aifpState.history.dataset)
select.value=aifpState.history.dataset
const forget=aifpEl("aifhForgetDatasetBtn");if(forget)forget.disabled=!aifpState.history.dataset
}
function aifpLoadProfiles(){
const token=aifpState.token
aifpSetText("aifpStatus","Loading export profiles...")
return aifpInvoke(aifpProfilesListCall()).then((result)=>{
if(token!==aifpState.token)return null
aifpState.profiles=aifpList(result&&result.profiles)
if(aifpState.active&&!aifpProfile(aifpState.active))aifpState.active=null
return Promise.all(aifpState.profiles.map((profile)=>aifpInvoke(aifpProfileGetCall(profile.id)).then((detail)=>{aifpState.details[profile.id]=detail}).catch(()=>{delete aifpState.details[profile.id]}))).then(()=>{
if(token!==aifpState.token)return
aifpRenderProfiles()
const count=aifpState.profiles.length
aifpSetText("aifpStatus",count?count+(count===1?" export profile.":" export profiles."):"No export profiles yet.")
})
}).catch((error)=>{if(token===aifpState.token)aifpSetText("aifpStatus",aifpMessage(error,"The export profiles could not be loaded."),"error")})
}
function aifpLoadHistory(){
const history=aifpState.history
const token=++history.token
aifpSetText("aifhStatus","Loading the export history...")
return aifpInvoke(aifpHistoryListCall({dataset_key:history.dataset,state:history.state,limit:AIFP_HISTORY_PAGE,offset:history.offset})).then((page)=>{
if(token!==history.token)return
history.items=aifpList(page&&page.items)
history.total=Number(page&&page.total)||0
aifpSetHtml("aifhList",aifpHistoryTableHtml(history.items))
const info=aifpPageInfo(history)
aifpSetText("aifhPage",info.text)
const previous=aifpEl("aifhPrevBtn");if(previous)previous.disabled=!info.hasPrevious
const next=aifpEl("aifhNextBtn");if(next)next.disabled=!info.hasNext
aifpRenderDatasets()
aifpSetText("aifhStatus",history.total?aifpNumber(history.total)+(history.total===1?" export in the history.":" exports in the history."):"No exports in the history yet.")
}).catch((error)=>{if(token===history.token)aifpSetText("aifhStatus",aifpMessage(error,"The export history could not be loaded."),"error")})
}
function aifpUse(profileId,announce){
return aifpInvoke(aifpProfileGetCall(profileId)).then((detail)=>{
aifpState.details[profileId]=detail
if(typeof aifApplySettings!=="function"||!aifApplySettings(detail.settings))throw new Error("The dataset form is not ready yet.")
aifpState.active=profileId
aifpRenderProfiles()
if(announce)aifpSetText("aifpStatus","Using "+aifpText(detail.name)+". Its settings are in the form below and its review scope is "+aifpText(detail.dataset_key)+".","ok")
return detail
}).catch((error)=>aifpSetText("aifpStatus",aifpMessage(error,"The profile could not be opened."),"error"))
}
function aifpAfterSave(detail,line){
aifpState.details[detail.id]=detail
aifpState.active=detail.id
if(typeof aifApplySettings==="function")aifApplySettings(detail.settings)
return aifpLoadProfiles().then(()=>aifpSetText("aifpStatus",line,"ok"))
}
function aifpDoCreate(){
const input=aifpEl("aifpNewName")
const name=input?input.value:""
const problem=aifpCheckName(name,aifpState.profiles,null)
const settings=aifpFormSettings()
if(problem||!settings){aifpSetText("aifpStatus",problem||"The dataset form is not ready yet.","error");if(input)input.focus();return}
aifpBusy("aifpCreateBtn",true)
aifpInvoke(aifpProfileSaveCall(null,name,settings)).then((detail)=>{
if(input)input.value=""
return aifpAfterSave(detail,"Saved "+aifpText(detail.name)+". Preview and review now use its own review scope "+aifpText(detail.dataset_key)+", so approve its records there.")
}).catch((error)=>aifpSetText("aifpStatus",aifpMessage(error,"The profile was not saved."),"error")).then(()=>aifpBusy("aifpCreateBtn",false))
}
function aifpDoSave(){
const detail=aifpState.details[aifpState.active]
const settings=aifpFormSettings()
if(!detail||!settings)return
aifpBusy("aifpSaveBtn",true)
aifpInvoke(aifpProfileSaveCall(detail.id,detail.name,aifpSaveSettings(settings,detail.output_folder))).then((saved)=>aifpAfterSave(saved,"Saved the changes to "+aifpText(saved.name)+".")).catch((error)=>aifpSetText("aifpStatus",aifpMessage(error,"The changes were not saved."),"error")).then(()=>aifpBusy("aifpSaveBtn",false))
}
function aifpDoRename(){
const detail=aifpState.details[aifpState.active]
const input=aifpEl("aifpRenameInput")
if(!detail||!input)return
const problem=aifpCheckName(input.value,aifpState.profiles,detail.id)
if(problem){aifpSetText("aifpStatus",problem,"error");input.focus();return}
aifpInvoke(aifpProfileSaveCall(detail.id,input.value,detail.settings)).then((saved)=>{aifpShow("aifpRenameRow",false);return aifpAfterSave(saved,"Renamed to "+aifpText(saved.name)+".")}).catch((error)=>aifpSetText("aifpStatus",aifpMessage(error,"The profile was not renamed."),"error"))
}
function aifpDetach(line){
aifpState.active=null
const settings=aifpFormSettings()
if(settings&&typeof aifApplySettings==="function")aifApplySettings(Object.assign(settings,{dataset_key:"adhoc"}))
aifpRenderProfiles()
if(line)aifpSetText("aifpStatus",line,"ok")
}
function aifpDoDelete(){
const detail=aifpState.details[aifpState.active]
if(!detail)return
const ask=typeof appConfirm==="function"?appConfirm("Delete the export profile "+aifpText(detail.name)+"? Its pseudonym key is deleted too, so a new profile cannot reuse its pseudonyms. Forgetting its data also removes its export history, split assignments and review approvals.",{danger:true,okLabel:"Delete profile",extraLabel:"Delete and forget its data"}):Promise.resolve(false)
ask.then((answer)=>{
if(!answer)return null
return aifpInvoke(aifpProfileDeleteCall(detail.id,answer==="extra")).then((result)=>{
delete aifpState.details[detail.id]
const done=result||{}
const line="Deleted "+aifpText(detail.name)+"."+(answer==="extra"?" Forgot "+aifpNumber(done.history_forgotten||0)+" history entries, "+aifpNumber(done.split_assignments||0)+" split assignments and "+aifpNumber(done.reviews_forgotten||0)+" review decisions.":" Its export history is kept.")
aifpDetach("")
return Promise.all([aifpLoadProfiles(),aifpLoadHistory()]).then(()=>aifpSetText("aifpStatus",line,"ok"))
})
}).catch((error)=>aifpSetText("aifpStatus",aifpMessage(error,"The profile was not deleted."),"error"))
}
function aifpOpenBox(kind,id){
const source=kind==="profile"?aifpInvoke(aifpProfileGetCall(id)).then((detail)=>({info:aifpProfile(id)||detail,detail})):aifpInvoke(aifpHistoryGetCall(id)).then((entry)=>({info:entry,detail:entry}))
aifpSetText("aifpExportMsg","")
return source.then((loaded)=>aifpInvoke(aifpHistoryListCall({dataset_key:loaded.info.dataset_key,state:"done",limit:AIFP_VERSIONS_LIMIT,offset:0})).then((page)=>{
aifpState.box=aifpBoxFor(kind,loaded.info,loaded.detail,page&&page.items)
aifpRenderBox()
aifpShow("aifpExportBox",true)
const first=aifpEl("aifpVersion");if(first)first.focus()
})).catch((error)=>aifpSetText(kind==="profile"?"aifpStatus":"aifhStatus",aifpMessage(error,"The export could not be prepared."),"error"))
}
function aifpNeedsPin(box){return !!box&&box.mode!=="encrypted"&&(!!aifpCatalog().encryption_at_rest||!!box.needsPin)}
function aifpRenderBox(){
const box=aifpState.box
if(!box)return
aifpSetText("aifpExportTitle",box.kind==="profile"?"Export from "+box.name:"Repeat "+box.name)
aifpSetText("aifpExportIntro",aifpBoxIntro(box))
const version=aifpEl("aifpVersion");if(version){version.value=box.version;version.placeholder=box.suggested||"Next free version"}
const base=aifpEl("aifpBase")
if(base){base.innerHTML=box.versions.length?aifpOptionsHtml(box.versions.map((item)=>({value:item,label:item})),box.base):`<option value="">No finished export yet</option>`;base.disabled=!box.incremental}
const incremental=aifpEl("aifpKindIncremental");if(incremental){incremental.disabled=!box.versions.length;incremental.checked=box.incremental}
const full=aifpEl("aifpKindFull");if(full)full.checked=!box.incremental
if(aifpState.root)Array.from(aifpState.root.querySelectorAll('input[name="aifpMode"]')).forEach((el)=>{el.checked=el.value===box.mode})
aifpSetText("aifpFolderName",box.folder?"Chosen now: "+(box.folderName||box.folder):box.defaultFolder?"Stored folder: "+box.defaultFolder:"No folder stored. Choose one.")
aifpShow("aifpPasswordRow",box.mode==="encrypted")
aifpShow("aifpPinRow",aifpNeedsPin(box))
}
function aifpReadBox(){
const box=aifpState.box
const read=(id)=>{const el=aifpEl(id);return el?el.value:""}
return {version:read("aifpVersion"),incremental:box.incremental,base:box.incremental?read("aifpBase"):"",mode:box.mode,folder:box.folder}
}
function aifpClearSecrets(){["aifpPin","aifpPassword","aifpPasswordConfirm"].forEach((id)=>{const el=aifpEl(id);if(el)el.value=""})}
function aifpDoStart(){
const box=aifpState.box
if(!box)return
const choice=aifpReadBox()
const read=(id)=>{const el=aifpEl(id);return el?el.value:""}
const secrets={pin:read("aifpPin"),password:read("aifpPassword"),confirm:read("aifpPasswordConfirm"),needsPin:aifpNeedsPin(box),defaultFolder:box.defaultFolder}
const problems=aifpCheckExport(choice,secrets)
if(problems.length){aifpSetText("aifpExportMsg",problems.join(" "),"error");return}
const overrides=aifpOverrides(choice)
aifpBusy("aifpExportStartBtn",true)
aifpSetText("aifpExportMsg","Checking the settings before the export starts...")
aifpInvoke(aifpValidateCall(aifpEffectiveSettings(box.settings,overrides,box.defaultFolder,box.suggested))).then((check)=>{
if(!check||!check.valid){aifpSetText("aifpExportMsg",aifpList(check&&check.errors).join(" ")||"These settings cannot be exported.","error");return null}
if(check.needs_pin&&!secrets.pin){box.needsPin=true;aifpRenderBox();aifpSetText("aifpExportMsg","Encryption at rest is on, so a readable package needs your LOYA password.","error");const pin=aifpEl("aifpPin");if(pin)pin.focus();return null}
const spec=box.kind==="profile"?aifpStartFromProfileCall(box.id,overrides,Object.assign({},secrets,{needsPin:!!check.needs_pin})):aifpHistoryRepeatCall(box.id,overrides,Object.assign({},secrets,{needsPin:!!check.needs_pin}))
aifpClearSecrets()
return aifpInvoke(spec).then((poll)=>{
aifpState.startedJob=poll&&poll.job_id
aifpSetText("aifpExportMsg","The export started. Its progress and result are shown under 4. Output and export.","ok")
if(typeof aifTrackJob==="function"){if(typeof aifState!=="undefined")aifState.focusOnFinish=false;aifTrackJob(poll)}
})
}).catch((error)=>{aifpClearSecrets();aifpSetText("aifpExportMsg",aifpMessage(error,"The export could not start."),"error")}).then(()=>aifpBusy("aifpExportStartBtn",false))
}
function aifpDoPickFolder(){
aifpInvoke(aifpPickFolderCall()).then((picked)=>{
if(!picked||!picked.path||!aifpState.box)return
aifpState.box.folder=aifpText(picked.path);aifpState.box.folderName=aifpText(picked.path)
aifpRenderBox()
}).catch((error)=>aifpSetText("aifpExportMsg",aifpMessage(error,"The folder could not be chosen."),"error"))
}
function aifpDoValidate(exportId){
const item=aifpState.history.items.find((entry)=>entry.export_id===exportId)
if(!item||!item.output_path)return
const name=aifpText(item.output_name||item.output_path)
aifpSetText("aifhStatus","Checking "+name+"...")
aifpInvoke(aifpValidatePackageCall(item.output_path)).then((report)=>{
aifpSetHtml("aifhResult",typeof aifPackageReportHtml==="function"?aifPackageReportHtml(report,name):aifpEsc(report&&report.valid?name+" passed the check.":name+" did not pass the check."))
aifpSetText("aifhStatus",report&&report.valid?name+" passed the check.":name+" did not pass the check.",report&&report.valid?"ok":"error")
const result=aifpEl("aifhResult");if(result)result.focus()
}).catch((error)=>aifpSetText("aifhStatus",aifpMessage(error,"The package could not be checked."),"error"))
}
function aifpDoForget(exportId){
const item=aifpState.history.items.find((entry)=>entry.export_id===exportId)
if(!item)return
const ask=typeof appConfirm==="function"?appConfirm("Forget the export "+aifpText(item.output_name||item.dataset_name)+" "+aifpText(item.dataset_version)+"? Its record list goes too, so it can no longer be the base of an incremental export. The package files are not touched.",{danger:true,okLabel:"Forget export"}):Promise.resolve(false)
ask.then((yes)=>{
if(!yes)return null
return aifpInvoke(aifpHistoryForgetCall(exportId)).then(()=>Promise.all([aifpLoadHistory(),aifpLoadProfiles()])).then(()=>aifpSetText("aifhStatus","Forgot the export "+aifpText(item.dataset_version)+".","ok"))
}).catch((error)=>aifpSetText("aifhStatus",aifpMessage(error,"The export was not forgotten."),"error"))
}
function aifpDoForgetDataset(){
const key=aifpState.history.dataset
if(!key)return
const ask=typeof appConfirm==="function"?appConfirm("Forget the whole export history of "+key+"? Its record lists and stored split assignments go too, so the next export starts fresh. Package files and review approvals are not touched.",{danger:true,okLabel:"Forget history"}):Promise.resolve(false)
ask.then((yes)=>{
if(!yes)return null
return aifpInvoke(aifpHistoryForgetDatasetCall(key)).then((result)=>{
aifpState.history.offset=0
return Promise.all([aifpLoadHistory(),aifpLoadProfiles()]).then(()=>aifpSetText("aifhStatus","Forgot "+aifpNumber((result&&result.forgotten)||0)+" exports and "+aifpNumber((result&&result.split_assignments)||0)+" split assignments of "+key+".","ok"))
})
}).catch((error)=>aifpSetText("aifhStatus",aifpMessage(error,"The history was not forgotten."),"error"))
}
const AIFP_ACTIONS={aifpCreateBtn:()=>aifpDoCreate(),aifpRefreshBtn:()=>Promise.all([aifpLoadProfiles(),aifpLoadHistory()]),aifpSaveBtn:()=>aifpDoSave(),aifpExportBtn:()=>{if(aifpState.active)aifpOpenBox("profile",aifpState.active)},aifpRenameBtn:()=>{const detail=aifpState.details[aifpState.active];const input=aifpEl("aifpRenameInput");if(input&&detail)input.value=aifpText(detail.name);aifpShow("aifpRenameRow",true);if(input)input.focus()},aifpRenameSaveBtn:()=>aifpDoRename(),aifpRenameCancelBtn:()=>aifpShow("aifpRenameRow",false),aifpDeleteBtn:()=>aifpDoDelete(),aifpDetachBtn:()=>aifpDetach("The form is back on the ad hoc review scope."),aifpPickFolderBtn:()=>aifpDoPickFolder(),aifpExportStartBtn:()=>aifpDoStart(),aifpExportCloseBtn:()=>{aifpClearSecrets();aifpState.box=null;aifpShow("aifpExportBox",false)},aifhRefreshBtn:()=>{aifpState.history.offset=0;aifpLoadHistory()},aifhPrevBtn:()=>{aifpState.history.offset=Math.max(0,aifpState.history.offset-AIFP_HISTORY_PAGE);aifpLoadHistory()},aifhNextBtn:()=>{aifpState.history.offset+=AIFP_HISTORY_PAGE;aifpLoadHistory()},aifhForgetDatasetBtn:()=>aifpDoForgetDataset()}
function aifpOnClick(event){
const button=event.target&&event.target.closest?event.target.closest("button"):null
if(!button||button.disabled||!aifpState.root||!aifpState.root.contains(button))return
const data=button.dataset||{}
if(data.aifpUse){aifpUse(data.aifpUse,true);return}
if(data.aifpExport){aifpOpenBox("profile",data.aifpExport);return}
if(data.aifhRepeat){aifpOpenBox("repeat",data.aifhRepeat);return}
if(data.aifhValidate){aifpDoValidate(data.aifhValidate);return}
if(data.aifhForget){aifpDoForget(data.aifhForget);return}
const action=AIFP_ACTIONS[button.id]
if(action)action()
}
function aifpOnChange(event){
const el=event.target
if(!el)return
const box=aifpState.box
if(el.name==="aifpKind"&&box&&el.checked){box.incremental=el.value==="incremental"&&box.versions.length>0;aifpRenderBox();return}
if(el.name==="aifpMode"&&box&&el.checked){box.mode=el.value;aifpRenderBox();return}
if(el.id==="aifpBase"&&box){box.base=el.value;return}
if(el.id==="aifpVersion"&&box){box.version=el.value;return}
if(el.id==="aifhDataset"){aifpState.history.dataset=el.value;aifpState.history.offset=0;aifpLoadHistory();return}
if(el.id==="aifhState"){aifpState.history.state=el.value;aifpState.history.offset=0;aifpLoadHistory()}
}
function aifpOnKeydown(event){if(event.key==="Enter"&&event.target&&event.target.id==="aifpNewName"){event.preventDefault();aifpDoCreate()}}
function aifpMount(root){
const slot=root&&root.querySelector?root.querySelector('[data-aif-slot="profiles"]'):null
const body=slot?slot.querySelector("#aifProfilesBody"):null
if(!slot||!body)return Promise.resolve(null)
if(body.querySelector("#aifpApp")&&aifpState.body===body)return Promise.all([aifpLoadProfiles(),aifpLoadHistory()])
if(aifpState.loading&&aifpState.body===body)return aifpState.loading
const token=++aifpState.token
aifpState.body=body
aifpState.loading=fetch(AIFP_FRAGMENT_URL).then((response)=>response.text()).then((html)=>{
if(token!==aifpState.token)return null
body.innerHTML=html
aifpState.root=body
body.addEventListener("click",aifpOnClick)
body.addEventListener("change",aifpOnChange)
body.addEventListener("keydown",aifpOnKeydown)
slot.classList.remove("hidden")
aifpState.active=null;aifpState.box=null;aifpState.details={}
return Promise.all([aifpLoadProfiles(),aifpLoadHistory()])
}).catch(()=>{if(token===aifpState.token)body.textContent="Saved profiles and history could not be loaded."}).then((value)=>{aifpState.loading=null;return value})
return aifpState.loading
}
function aifpOnJob(event){
if(!aifpState.root)return
const poll=event&&event.detail
Promise.all([aifpLoadProfiles(),aifpLoadHistory()])
if(poll&&poll.job_id&&poll.job_id===aifpState.startedJob){
const result=poll.result||{}
aifpSetText("aifpExportMsg",poll.state==="done"?"Finished version "+aifpText(result.dataset_version)+". "+aifpChangesText(result.changes)+".":aifpText(poll.message||poll.state),poll.state==="done"?"ok":"error")
aifpState.startedJob=null
}
}
if(typeof document!=="undefined"&&document.addEventListener){document.addEventListener("loya:ai-futures-ready",(event)=>{const root=event&&event.detail&&event.detail.root;if(root)aifpMount(root)});document.addEventListener("loya:ai-futures-job",aifpOnJob)}
if(typeof module!=="undefined"&&module.exports)module.exports={AIFP_BRIDGE_METHODS,AIFP_OVERRIDE_KEYS,AIFP_FILTER_KEYS,AIFP_HISTORY_PAGE,aifpEsc,aifpCleanName,aifpCheckName,aifpVersionParts,aifpCompareVersions,aifpBumpVersion,aifpDoneVersions,aifpSaveSettings,aifpOverrides,aifpEffectiveSettings,aifpCheckExport,aifpProfilesListCall,aifpProfileGetCall,aifpProfileSaveCall,aifpProfileDeleteCall,aifpStartFromProfileCall,aifpHistoryRepeatCall,aifpHistoryListCall,aifpHistoryGetCall,aifpHistoryForgetCall,aifpHistoryForgetDatasetCall,aifpValidateCall,aifpPickFolderCall,aifpValidatePackageCall,aifpWarnings,aifpWarningsHtml,aifpLastExportText,aifpProfilesTableHtml,aifpCountsText,aifpSplitsText,aifpChangesText,aifpHistoryTableHtml,aifpDatasetOptions,aifpOptionsHtml,aifpPageInfo,aifpBoxFor,aifpBoxIntro}
