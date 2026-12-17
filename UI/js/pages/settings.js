let setState={tab:"security",ieTab:"work",backups:[],backupSelected:new Set(),rb:[],rbSelected:new Set(),rbType:"",rbSearch:"",extensionCleanup:null}
// Escapes quotes too: the result is also placed inside HTML attributes (title, data-*, value). The old textContent/innerHTML
// trick left " unescaped, so a saved name like  " onmouseover="...  injected a handler with full bridge access.
function setEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function setSwitchTab(tab,sub){
if(tab==="airoles")tab="ai"  // the old "AI Roles" tab is now AI > Roles
setState.tab=tab
document.querySelectorAll(".set-tab").forEach((t)=>t.classList.toggle("active",t.dataset.tab===tab))
document.querySelectorAll(".set-panel").forEach((p)=>p.classList.toggle("active",p.dataset.tabPanel===tab))
if(tab==="ai")setSwitchAiTab(sub||setState.aiTab||"agents")
if(tab==="importexport")setSwitchIeTab(sub||setState.ieTab||"work")
setRefreshTabData(tab)
}
function openSettingsTab(tab,options){
options=options||{}
const go=typeof goToPage==="function"?Promise.resolve(goToPage("settings")):Promise.resolve()
return go.then(()=>{
if(!document.querySelector('.set-tab[data-tab="'+tab+'"]'))return false
setSwitchTab(tab,options.sub)
const focus=options.focus==="#setEncToggle"||options.focus==="#setLockToggle"?"#setProtectionChoice":options.focus
const target=focus?document.querySelector(focus):null
if(!target)return true
const row=target.closest(".set-row")||target
const control=(target.querySelector&&target.querySelector("input:checked"))||target
if(row.scrollIntoView)row.scrollIntoView({block:"center"})
try{control.focus({preventScroll:true})}catch(_){}
row.classList.add("set-target-flash")
setTimeout(()=>row.classList.remove("set-target-flash"),1800)
return true
}).catch(()=>false)
}
function setRefreshTabData(tab){
if(!document.getElementById("setRbTableBody"))return
if(tab==="recycle"){setRefreshRb().catch(()=>{});setRefreshRbRetention();setRefreshArchive()}
else if(tab==="backup"){setRefreshBackups().catch(()=>{});setRefreshBackupPassword().catch(()=>{})}
else if(tab==="update")setLoadUpdate()
else if(tab==="teamchat"&&typeof LoyaTeamChat!=="undefined")LoyaTeamChat.emit("settings-shown",tab)
else if(tab==="cve"&&typeof cveMountSettings==="function")cveMountSettings(document.getElementById("setCveRoot"))
else if(tab==="importexport"&&setState.ieTab==="aifutures"&&typeof aifMount==="function")aifMount(document.getElementById("setAiFuturesRoot"))
}
function setSwitchIeTab(sub){
sub=sub==="aifutures"?"aifutures":"work"
setState.ieTab=sub
document.querySelectorAll(".set-subtab[data-ie-tab]").forEach((b)=>{const on=b.dataset.ieTab===sub;b.classList.toggle("active",on);b.setAttribute("aria-selected",on?"true":"false");b.setAttribute("tabindex",on?"0":"-1")})
document.querySelectorAll(".set-subpanel[data-ie-panel]").forEach((p)=>p.classList.toggle("active",p.dataset.iePanel===sub))
}
function setSubtabKeyIndex(key,index,count){
if(count<1)return -1
if(key==="ArrowRight"||key==="ArrowDown")return (index+1)%count
if(key==="ArrowLeft"||key==="ArrowUp")return (index-1+count)%count
if(key==="Home")return 0
if(key==="End")return count-1
return -1
}
function setOnIeSubtabKey(e){
const tabs=Array.from(document.querySelectorAll(".set-subtab[data-ie-tab]"))
const next=setSubtabKeyIndex(e.key,tabs.indexOf(e.currentTarget),tabs.length)
if(next<0)return
e.preventDefault()
setSwitchIeTab(tabs[next].dataset.ieTab)
tabs[next].focus()
setRefreshTabData("importexport")
}
// Settings > AI: Agents (default: Connections to your own CLI, Claude Agent / OpenAI Codex, AI Assistant) and Roles (AI Roles & Permissions).
function setSwitchAiTab(sub){
sub=sub==="roles"?"roles":"agents"
setState.aiTab=sub
document.querySelectorAll(".set-subtab[data-ai-tab]").forEach((b)=>{const on=b.dataset.aiTab===sub;b.classList.toggle("active",on);b.setAttribute("aria-selected",on?"true":"false")})
document.querySelectorAll(".set-subpanel[data-ai-panel]").forEach((p)=>p.classList.toggle("active",p.dataset.aiPanel===sub))
// The Connections card runs the CLIs (--version, sign-in status): only when the Agents tab is looked at.
if(sub==="agents"&&typeof connMountSettings==="function")connMountSettings(document.getElementById("setExtConnectionsRoot"))
}
function setStatus(id,msg,isError){
const el=document.getElementById(id)
el.textContent=msg||""
el.classList.toggle("error",!!isError)
}
function setClosePopover(){
const p=document.getElementById("setPopover")
if(p)p.remove()
}
function setLoadAppearance(){
return Promise.all([bridgeCall("theme.get"),bridgeCall("theme.accent"),bridgeCall("focusMode.get"),bridgeCall("theme.style").catch(()=>({style:"glass"})),bridgeCall("theme.zoom").catch(()=>({zoom:100})),bridgeCall("theme.motion").catch(()=>({motion:"system"}))]).then(([themeState,accent,focusMode,styleState,zoomState,motionState])=>{
document.getElementById("setThemeModeSelect").value=themeState.mode
document.getElementById("setStyleSelect").value=styleState&&styleState.style==="classic"?"classic":"glass"
setShowZoom(zoomState&&zoomState.zoom)
document.getElementById("setMotionSelect").value=setMotionValue(motionState&&motionState.motion)
setRenderAccentGrid(accent)
if(typeof backgroundSettingsLoad==="function")backgroundSettingsLoad()
if(typeof appearancePresetsLoad==="function")appearancePresetsLoad()
document.getElementById("setFocusModeToggle").checked=!!focusMode.enabled
return bridgeCall("notes.editor_prefs").then((p)=>{
document.getElementById("setNoteSuggestTitle").checked=p.suggest_title===true
document.getElementById("setNoteAutoPairs").checked=p.auto_pairs_off!==true
document.getElementById("setNoteSuggestTags").checked=p.suggest_tags===true
})
}).catch(()=>{})
}
function setDoToggleNoteSuggest(key,el){
bridgeCall("notes.set_editor_pref",[key,el.checked===true]).then((p)=>{if(typeof notesApplyPrefs==="function")notesApplyPrefs(p)}).catch((err)=>{el.checked=!el.checked;showToast(err&&err.message?err.message:"Failed","error")})
}
function setDoToggleFocusMode(){
const enabled=document.getElementById("setFocusModeToggle").checked
bridgeCall("focusMode.set",[enabled]).then((res)=>{focusModeSetEnabled(res.enabled)}).catch((err)=>showToast(err&&err.message?err.message:"Failed","error"))
}
function setRenderAccentGrid(current){
const grid=document.getElementById("setAccentGrid")
grid.innerHTML=""
;(current.presets||[]).forEach((p)=>{
const isActive=p.a.toLowerCase()===current.a.toLowerCase()&&p.b.toLowerCase()===current.b.toLowerCase()
const cell=document.createElement("button")
cell.type="button"
cell.className="set-accent-cell"+(isActive?" active":"")
cell.innerHTML=`<span class="set-accent-swatch" style="background:linear-gradient(135deg,${p.a},${p.b})"></span><span class="set-accent-label">${setEscapeHtml(p.name)}</span>`
cell.addEventListener("click",()=>{
bridgeCall("theme.set_accent",[p.a,p.b]).then((acc)=>{
applyAccentState(acc)
setRenderAccentGrid(acc)
}).catch((err)=>showToast(err&&err.message?err.message:"Failed to set accent color","error"))
})
grid.appendChild(cell)
})
}
function setZoomValue(zoom){
const value=Number(zoom)
return [80,90,100,110,120,130,140,150].indexOf(value)!==-1?String(value):"100"
}
function setMotionValue(motion){
return ["system","reduce","full"].indexOf(motion)!==-1?motion:"system"
}
function setShowZoom(zoom){
const select=document.getElementById("setZoomSelect")
if(select)select.value=setZoomValue(zoom)
}
function setDoChangeZoom(){
const zoom=Number(document.getElementById("setZoomSelect").value)
if(typeof uiZoomSet==="function"){uiZoomSet(zoom);return}
bridgeCall("theme.set_zoom",[zoom]).then((state)=>setShowZoom(state&&state.zoom)).catch((err)=>showToast(err&&err.message?err.message:"Failed to set zoom","error"))
}
function setDoChangeMotion(){
const motion=document.getElementById("setMotionSelect").value
bridgeCall("theme.set_motion",[motion]).then(applyMotionState).catch((err)=>showToast(err&&err.message?err.message:"Failed to set motion","error"))
}
function setDoChangeStyle(){
const style=document.getElementById("setStyleSelect").value
bridgeCall("theme.set_style",[style]).then(applyStyleState).catch((err)=>showToast(err&&err.message?err.message:"Failed to set style","error"))
}
function setDoChangeThemeMode(){
const mode=document.getElementById("setThemeModeSelect").value
bridgeCall("theme.set",[mode]).then(()=>themeApplyAll()).catch((err)=>showToast(err&&err.message?err.message:"Failed to set theme","error"))
}
function setOpenPopover(widthPx){
setClosePopover()
const pop=document.createElement("div")
pop.id="setPopover"
pop.className="set-popover glass-panel"
pop.style.top="70px"
pop.style.left=Math.round((window.innerWidth-(widthPx||420))/2)+"px"
document.body.appendChild(pop)
return pop
}
function setPromptPin(title,message,needConfirm,skipLabel,minLength){
return new Promise((resolve)=>{
const pop=setOpenPopover(340)
const strengthHint=needConfirm&&typeof passwordHintMarkup==="function"?passwordHintMarkup("setPin"):""
pop.innerHTML=`<div class="set-popover-title">${setEscapeHtml(title)}</div>${message?`<p class="set-info">${setEscapeHtml(message)}</p>`:""}<div class="set-popover-field"><label for="setPinInput1">Password</label><input type="password" id="setPinInput1" autocomplete="${needConfirm?"new-password":"current-password"}"></div>${strengthHint}${needConfirm?'<div class="set-popover-field"><label for="setPinInput2">Confirm password</label><input type="password" id="setPinInput2" autocomplete="new-password"></div>':""}<div class="set-popover-error hidden" id="setPinErr"></div><div class="set-popover-actions"><button type="button" id="setPinCancel">Cancel</button>${skipLabel?`<button type="button" id="setPinSkip">${setEscapeHtml(skipLabel)}</button>`:""}<button type="button" class="set-popover-confirm" id="setPinOk">OK</button></div>`
const input1=pop.querySelector("#setPinInput1")
const okButton=pop.querySelector("#setPinOk")
const watcher=strengthHint?passwordHintWatch(input1,pop,"setPin"):null
let leakAcknowledged=false
input1.addEventListener("input",()=>{leakAcknowledged=false;okButton.textContent="OK"})
input1.focus()
function finish(val){if(watcher)watcher.stop();setClosePopover();resolve(val)}
pop.querySelector("#setPinCancel").addEventListener("click",()=>finish(null))
if(skipLabel)pop.querySelector("#setPinSkip").addEventListener("click",()=>finish(""))
pop.addEventListener("keydown",(e)=>{if(e.key==="Enter"){e.preventDefault();pop.querySelector("#setPinOk").click()}else if(e.key==="Escape"){e.preventDefault();finish(null)}})
okButton.addEventListener("click",()=>{
const p1=input1.value
const p2=needConfirm?pop.querySelector("#setPinInput2").value:p1
const errEl=pop.querySelector("#setPinErr")
if(!p1){errEl.textContent="Password is required.";errEl.classList.remove("hidden");return}
if(minLength&&p1.length<minLength){errEl.textContent=`Password should be at least ${minLength} characters.`;errEl.classList.remove("hidden");return}
if(needConfirm&&p1!==p2){errEl.textContent="Passwords do not match.";errEl.classList.remove("hidden");return}
if(!watcher||leakAcknowledged||watcher.isLeakShown()){finish(p1);return}
okButton.disabled=true
watcher.check().then((leaked)=>{
okButton.disabled=false
if(!leaked){finish(p1);return}
leakAcknowledged=true
okButton.textContent="Use anyway"
})
})
})
}
const SET_PROTECTION_LEVELS=["off","pin","encrypted"]
function setProtectionLevelOf(cfg){
if(!cfg)return "off"
if(SET_PROTECTION_LEVELS.includes(cfg.protection_level))return cfg.protection_level
if(cfg.enc_enabled)return "encrypted"
return cfg.pin_set?"pin":"off"
}
function setProtectionShowsAutoLock(level){return level==="pin"||level==="encrypted"}
function setProtectionStateText(cfg){
const level=setProtectionLevelOf(cfg)
if(level==="off")return "No password is set."
if(level==="pin")return "Password set. The database is not encrypted."
return cfg.enc_file_exists?"Password set. Database encrypted (SQLCipher, AES-256).":"Password set. The database is created encrypted."
}
function setApplyProtection(level,cfg){
setState.protectionLevel=level
document.querySelectorAll('input[name="setProtectionLevel"]').forEach((radio)=>{radio.checked=radio.value===level;radio.disabled=!!setState.protectionBusy})
document.querySelectorAll(".set-protection-option").forEach((option)=>option.classList.toggle("active",option.dataset.level===level))
document.getElementById("setAutoLockRow").classList.toggle("hidden",!setProtectionShowsAutoLock(level))
document.getElementById("setPinBtn").classList.toggle("hidden",level==="off")
if(cfg)document.getElementById("setProtectionState").textContent=setProtectionStateText(cfg)
}
function setLeakListText(info){
if(info&&info.list_path)return info.list_path
if(info&&info.full_list)return "Found "+info.full_list
return info&&info.built_in===false?"No list available.":"Built-in list only."
}
function setApplyLeakList(info){
document.getElementById("setLeakListPath").textContent=setLeakListText(info)
document.getElementById("setLeakListClearBtn").classList.toggle("hidden",!(info&&info.list_path))
}
function setLoadLeakList(){
return bridgeCall("security.leak_list_settings").then(setApplyLeakList).catch(()=>{})
}
function setDoPickLeakList(){
return bridgeCall("security.pick_leak_list").then((info)=>{if(info)setApplyLeakList(info)}).catch((err)=>setStatus("setSecStatus",err&&err.message?err.message:"Failed",true))
}
function setDoClearLeakList(){
return bridgeCall("security.clear_leak_list").then(setApplyLeakList).catch((err)=>setStatus("setSecStatus",err&&err.message?err.message:"Failed",true))
}
function setLoadSecurity(){
if(typeof setLoadLeakList==="function")setLoadLeakList()
const loaded=bridgeCall("security.status").then((cfg)=>{
setApplyProtection(setProtectionLevelOf(cfg),cfg)
document.getElementById("setAutoLockSelect").value=String(cfg.auto_lock_minutes||0)
setApplyAuditExpiry(cfg.audit_expiry)
}).catch((err)=>console.error("security status failed",err))
setLoadAuditLog()
return loaded
}
function setDoChangeAutoLock(){
const minutes=parseInt(document.getElementById("setAutoLockSelect").value,10)||0
bridgeCall("security.set_auto_lock_minutes",[minutes]).then(()=>{
setStatus("setSecStatus",minutes?`Auto-lock set to ${minutes} minute(s) of inactivity.`:"Auto-lock disabled.",false)
if(typeof idleRefreshSetting==="function")idleRefreshSetting()
}).catch((err)=>setStatus("setSecStatus",err&&err.message?err.message:"Failed",true))
}
// Audit log expiry: whole numbers 1-999 only (Python validates again).
function setParseAuditExpiryAmount(raw){
const s=String(raw==null?"":raw).trim()
if(!/^[0-9]{1,3}$/.test(s))return null
const n=parseInt(s,10)
return n>=1&&n<=999?n:null
}
function setApplyAuditExpiry(cfg){
if(!cfg)return
const toggle=document.getElementById("setAuditExpiryToggle")
toggle.checked=!!cfg.enabled
document.getElementById("setAuditExpiryAmount").value=String(cfg.amount||90)
document.getElementById("setAuditExpiryUnit").value=cfg.unit||"days"
setSyncAuditExpiryInputs()
}
function setSyncAuditExpiryInputs(){
const on=document.getElementById("setAuditExpiryToggle").checked
document.getElementById("setAuditExpiryAmount").disabled=!on
document.getElementById("setAuditExpiryUnit").disabled=!on
}
function setDoSaveAuditExpiry(){
const enabled=document.getElementById("setAuditExpiryToggle").checked
const raw=document.getElementById("setAuditExpiryAmount").value
const amount=setParseAuditExpiryAmount(raw)
const unit=document.getElementById("setAuditExpiryUnit").value
if(enabled&&amount===null){setStatus("setAuditExpiryStatus","Enter a whole number from 1 to 999.",true);return}
bridgeCall("security.set_audit_expiry",[enabled,amount===null?raw:amount,unit]).then((res)=>{
setApplyAuditExpiry(res)
const pruned=res&&res.pruned?` Removed ${res.pruned} expired entr${res.pruned===1?"y":"ies"}.`:""
setStatus("setAuditExpiryStatus",(res.enabled?`Entries older than ${res.amount} ${res.amount===1?res.unit.replace(/s$/,""):res.unit} are removed.`:"Old entries are kept.")+pruned,false)
setLoadAuditLog()
}).catch((err)=>setStatus("setAuditExpiryStatus",err&&err.message?err.message:"Failed",true))
}
function setFmtAuditWhen(iso){
try{return new Date(iso).toLocaleString()}catch(e){return iso||""}
}
const SET_AUDIT_LABELS={finding_board_move:"Finding moved on the board",finding_merge:"Duplicate findings merged",status_file_export:"Status file exported",osint_authorize:"OSINT authorization",osint_import:"OSINT import",osint_review:"OSINT review decision",osint_link:"OSINT link",osint_erase:"OSINT data erased",osint_export:"OSINT export",osint_ai_read:"OSINT read by AI",osint_notice_ack:"OSINT notice acknowledged",osint_third_party_ack:"Third-party OSINT tool confirmed",osint_keys_used:"OSINT API keys used",closeout_started:"Close-out started",closeout_step:"Close-out step",closeout_item_added:"Close-out item added",closeout_item_state:"Close-out item changed",closeout_item_deleted:"Close-out item deleted",closeout_schedules:"Close-out: schedules paused",closeout_reports:"Close-out: reports finalized",closeout_manifest:"Close-out: evidence manifest",closeout_osint_plan:"Close-out: OSINT erase planned",closeout_osint_erase:"Close-out: OSINT data erased",closeout_rescan:"Close-out: rescan",closeout_archive:"Close-out: project archived",closeout_record:"Close-out record",closeout_completed:"Close-out completed",evidence_manifest_exported:"Evidence manifest exported",evidence_manifest_signed:"Evidence manifest signed",evidence_manifest_verified:"Evidence manifest verified",evidence_manifest_key_created:"Manifest signing key created",evidence_manifest_key_rotated:"Manifest signing key rotated",evidence_manifest_key_lost:"Manifest signing key lost",evidence_manifest_public_key_exported:"Manifest public key exported",quick_capture_note:"Quick capture: note",quick_capture_screenshot:"Quick capture: screenshot",quick_capture_clipboard:"Quick capture: clipboard",quick_capture_hotkey:"Quick capture hot key changed",pivot_set:"Pivot set",pivot_changed:"Pivot changed",pivot_removed:"Pivot removed",pivot_test:"Pivot tested",notify_channel_added:"Alert channel added",notify_channel_changed:"Alert channel changed",notify_channel_enabled:"Alert channel switched",notify_channel_removed:"Alert channel removed",notify_channel_test:"Alert channel tested",notify_channel_tls_off:"Alert channel: TLS check off",chain_from_history:"Chain made from history",chain_profile_ingest:"Chain added results to a profile",terminal_cast:"Terminal live cast into a profile",terminal_cast_undo:"Terminal live cast undone",terminal_cast_mode:"Terminal live cast mode changed",ext_cli_session:"AI CLI session"}
function setAuditLabel(event){const key=String(event===undefined||event===null?"":event);return Object.prototype.hasOwnProperty.call(SET_AUDIT_LABELS,key)?SET_AUDIT_LABELS[key]:key}
function setLoadAuditLog(){
bridgeCall("security.audit_log",[200]).then((rows)=>{
const body=document.getElementById("setAuditTableBody")
body.innerHTML=""
if(!rows.length){
setStatus("setAuditStatus","No audit events recorded yet.",false)
return
}
setStatus("setAuditStatus","",false)
rows.forEach((r)=>{
const tr=document.createElement("tr")
tr.innerHTML=`<td>${setEscapeHtml(setFmtAuditWhen(r.ts))}</td><td title="${setEscapeHtml(r.event)}">${setEscapeHtml(setAuditLabel(r.event))}</td><td>${setEscapeHtml(r.detail||"-")}</td><td>${r.success?"OK":"Failed"}</td>`
if(!r.success)tr.style.color="var(--danger)"
body.appendChild(tr)
})
}).catch((err)=>console.error("audit log load failed",err))
}
function setAuditChainLine(label,part){
if(!part||!part.available)return `${label}: ${(part&&part.reason)||"not checked"}`
const problems=part.problem_count?`, ${part.problem_count} problem${part.problem_count===1?"":"s"}`:""
return `${label}: ${part.chained} chained, ${part.legacy} older${problems}.`
}
function setAuditChainText(result){
result=result||{}
const lines=[result.ok?"The audit log is intact.":"The audit log was changed after it was written.",setAuditChainLine("File",result.file),setAuditChainLine("Encrypted table",result.table)]
const first=[].concat((result.file&&result.file.problems)||[],(result.table&&result.table.problems)||[])[0]
if(!result.ok&&first)lines.push(`First problem: ${first.text}${first.event?` (${first.event}${first.ts?", "+setFmtAuditWhen(first.ts):""})`:""}`)
return lines.join(" ")
}
function setDoVerifyAuditChain(){
setStatus("setAuditVerifyStatus","Checking the audit log...",false)
return bridgeCall("security.verify_audit_chain").then((result)=>{
setStatus("setAuditVerifyStatus",setAuditChainText(result),!(result&&result.ok))
setLoadAuditLog()
}).catch((err)=>setStatus("setAuditVerifyStatus",err&&err.message?err.message:"Failed",true))
}
function setDoSetPin(){
return bridgeCall("security.status").then((cfg)=>{
if(!cfg.pin_set){setStatus("setSecStatus","Pick password lock or password + encryption to set a password.",false);return}
const encrypted=setProtectionLevelOf(cfg)==="encrypted"
const minLength=encrypted?(cfg.enc_min_pin||10):4
return setPromptPin("Change password","Enter your current password.",false).then((current)=>{
if(current===null)return
return setPromptPin("New password",`Enter a new password of at least ${minLength} characters.${encrypted?" Only the key wrap changes, the data stays encrypted as it is.":""}`,true,null,minLength).then((next)=>{
if(next===null)return
return bridgeCall("security.set_pin",[next,current]).then((msg)=>{setStatus("setSecStatus",msg,false);setLoadSecurity()})
})
})
}).catch((err)=>setStatus("setSecStatus",err&&err.message?err.message:"Failed",true))
}
function setProtectionPlan(from,to,encMinPin){
const encMin=encMinPin||10
if(from===to)return null
if(from==="off"&&to==="encrypted")return {ask:"new",title:"Set a password",message:`The password unlocks the encryption key, so LOYA asks for it at every start. At least ${encMin} characters. Without it the data cannot be read, so keep it safe.`,minLength:encMin,working:"Encrypting the database..."}
if(from==="off")return {ask:"new",title:"Set a password",message:"LOYA asks for this password at start and after auto-lock. At least 4 characters.",minLength:4,working:"Setting the password..."}
if(to==="encrypted")return {ask:"current",title:"Turn on encryption",message:"Enter your password. LOYA makes a backup, then encrypts the database with a key wrapped by this password.",upgradeBelow:encMin,working:"Encrypting the database..."}
if(from==="encrypted"&&to==="pin")return {ask:"current",title:"Turn off encryption",message:"Enter your password. LOYA makes an encrypted backup, then decrypts the database. Password lock stays on. Saved API keys are not kept in a plain database: enter them again afterwards.",working:"Decrypting the database..."}
if(from==="encrypted")return {ask:"current",title:"Turn protection off",message:"Enter your password. LOYA makes an encrypted backup, decrypts the database and removes the password. Saved API keys are not kept in a plain database: enter them again afterwards.",working:"Decrypting the database..."}
return {ask:"current",title:"Turn protection off",message:"Enter your password. LOYA removes it and opens without a password.",working:"Removing the password..."}
}
function setProtectionAsk(plan){
if(plan.ask==="new")return setPromptPin(plan.title,plan.message,true,null,plan.minLength).then((newPin)=>newPin===null?null:{pin:null,newPin})
return setPromptPin(plan.title,plan.message,false).then((pin)=>{
if(pin===null)return null
if(!plan.upgradeBelow||pin.length>=plan.upgradeBelow)return {pin,newPin:null}
return setPromptPin("Choose a longer password",`Encryption needs a password of at least ${plan.upgradeBelow} characters. The new password replaces the current one.`,true,null,plan.upgradeBelow).then((newPin)=>newPin===null?null:{pin,newPin})
})
}
function setProtectionChosen(){
const picked=document.querySelector('input[name="setProtectionLevel"]:checked')
return picked?picked.value:null
}
function setProtectionSnapBack(level,message){
setApplyProtection(level)
if(message)setStatus("setSecStatus",message,true)
return setLoadSecurity()
}
function setDoChangeProtection(){
const target=setProtectionChosen()
const before=setState.protectionLevel||"off"
if(!target||target===before||setState.protectionBusy)return Promise.resolve(false)
setState.protectionBusy=true
return bridgeCall("security.status").then((cfg)=>{
const current=setProtectionLevelOf(cfg)
if(target===current){setState.protectionBusy=false;setApplyProtection(current,cfg);return false}
if(target!=="off"&&!cfg.crypto_available)throw new Error("cryptography is not installed, so a password cannot be set.")
const plan=setProtectionPlan(current,target,cfg.enc_min_pin)
return setProtectionAsk(plan).then((answer)=>{
if(!answer){setState.protectionBusy=false;return setProtectionSnapBack(current,null).then(()=>false)}
setApplyProtection(target)
setStatus("setSecStatus",plan.working,false)
return bridgeCall("security.set_protection",[target,answer.pin,answer.newPin]).then((message)=>{
setState.protectionBusy=false
setStatus("setSecStatus",message,false)
if(typeof idleRefreshSetting==="function")idleRefreshSetting()
return setLoadSecurity().then(()=>true)
})
})
}).catch((err)=>{
setState.protectionBusy=false
return setProtectionSnapBack(before,err&&err.message?err.message:"Failed").then(()=>false)
})
}
const SET_RUN_BEHAVIOUR_FIELDS={setCmdClickAction:"command_click_action",setCmdRunConfirm:"command_run_confirm",setRunDestination:"run_destination"}
let setRunBehaviourQueue=Promise.resolve(),setRunBehaviourTurn=0,setRunBehaviourApplied=0,setRunBehaviourStored=null
const setRunBehaviourSent=[]
function setApplyRunBehaviour(s){
setRunBehaviourStored=s
Object.keys(SET_RUN_BEHAVIOUR_FIELDS).forEach((id)=>{
const el=document.getElementById(id)
if(el&&s[SET_RUN_BEHAVIOUR_FIELDS[id]])el.value=s[SET_RUN_BEHAVIOUR_FIELDS[id]]
})
document.getElementById("setCmdRunConfirm").value=cmdsStricterConfirm(s.command_run_confirm,s.snippet_run_confirm)
document.getElementById("setTermPasteConfirm").checked=s.confirm_multiline_paste!==false
const fullDefault=document.getElementById("setTermFullDefault")
if(fullDefault)fullDefault.checked=!!s.full_terminal_default
}
const SET_RUN_BEHAVIOUR_CHECKS={setTermPasteConfirm:"confirm_multiline_paste",setTermConpty:"use_conpty",setTermFullDefault:"full_terminal_default"}
function setRunBehaviourChange(el){
const check=SET_RUN_BEHAVIOUR_CHECKS[el.id]
if(check)return {[check]:el.checked}
const field=SET_RUN_BEHAVIOUR_FIELDS[el.id]
const values={[field]:el.value}
if(field==="command_click_action")values.snippet_click_action=el.value
if(field==="command_run_confirm")values.snippet_run_confirm=el.value
return values
}
function setDoSaveRunBehaviour(event){return setSaveRunBehaviour(setRunBehaviourChange(event.target))}
function setSaveRunBehaviour(values){
const turn=++setRunBehaviourTurn
setRunBehaviourSent.push({turn,values})
const finish=(s,message,bad)=>{
if(turn<setRunBehaviourApplied){
const newer=Object.assign({},...setRunBehaviourSent.filter((sent)=>sent.turn>turn).map((sent)=>sent.values))
const again={}
Object.keys(values).forEach((key)=>{if(key in newer)again[key]=newer[key]})
setSaveRunBehaviour(again)
return
}
setRunBehaviourApplied=turn
if(s){setRunBehaviourStored=s;termApplyRunBehaviour(s)}
if(setRunBehaviourStored&&turn===setRunBehaviourTurn){
document.getElementById("setTermConpty").checked=!!setRunBehaviourStored.use_conpty
setApplyRunBehaviour(setRunBehaviourStored)
}
setStatus("setRunBehaviourStatus",message,bad)
}
const run=setRunBehaviourQueue.then(()=>bridgeCall("terminal.set_run_behaviour",[values]).then((s)=>finish(s,"Saved.",false),(err)=>{
const message=err&&err.message?err.message:"Failed"
return bridgeCall("terminal.get_settings").then((s)=>finish(s,message,true),()=>finish(null,message,true))
}))
setRunBehaviourQueue=setRunBehaviourQueue.then(()=>cmdsSettled(run,CMDS_SAVE_WAIT_MS))
return run
}
function setApplyTerminalSuggest(s){
if(!s)return
const box=document.getElementById("setTermSuggest")
if(box)box.checked=s.suggest_enabled!==false
const wrap=document.getElementById("setTermShortcuts")
if(!wrap||typeof TERM_SHORTCUT_ACTIONS==="undefined")return
wrap.innerHTML=TERM_SHORTCUT_ACTIONS.map((a)=>{
const combo=termShortcutFor(s.shortcuts,a.id)
return '<div class="set-row set-shortcut-row"><span>'+setEscapeHtml(a.label)+'</span><input type="text" readonly class="set-input set-shortcut-input" data-action="'+setEscapeHtml(a.id)+'" data-combo="'+setEscapeHtml(combo)+'" value="'+setEscapeHtml(combo||"Not set")+'"><button type="button" class="set-btn set-shortcut-reset" data-action="'+setEscapeHtml(a.id)+'"'+(combo===a.fallback?" disabled":"")+'>Reset</button></div>'
}).join("")
}
function setSaveTerminalShortcut(action,combo){
const values={}
values[action]=combo
bridgeCall("terminal.set_shortcuts",[values]).then((s)=>{
setApplyTerminalSuggest(s)
termApplySuggestSettings(s)
setStatus("setTermShortcutStatus","Saved.",false)
}).catch((err)=>{
setStatus("setTermShortcutStatus",err&&err.message?err.message:"Failed",true)
bridgeCall("terminal.get_settings").then(setApplyTerminalSuggest).catch(()=>{})
})
}
function setHandleShortcutKeydown(e){
const input=e.target.closest(".set-shortcut-input")
if(!input)return
e.preventDefault()
e.stopPropagation()
if(e.key==="Escape"){input.value=input.dataset.combo||"Not set";input.blur();return}
if((e.key==="Backspace"||e.key==="Delete")&&!e.ctrlKey&&!e.altKey){setSaveTerminalShortcut(input.dataset.action,"");input.blur();return}
const combo=shortcutFromEvent(e)
if(!combo)return
const normal=shortcutNormalize(combo)
if(!normal){setStatus("setTermShortcutStatus",combo+" needs Ctrl or Alt, or use F1-F12.",true);return}
const conflict=shortcutConflict(normal)
if(conflict){setStatus("setTermShortcutStatus",conflict,true);return}
input.value=normal
input.blur()
setSaveTerminalShortcut(input.dataset.action,normal)
}
function setParseEnv(text){
const env={}
String(text||"").split(",").forEach((pair)=>{
const at=pair.indexOf("=")
if(at<1)return
const key=pair.slice(0,at).trim()
if(key)env[key]=pair.slice(at+1).trim()
})
return env
}
function setFormatEnv(env){
return Object.keys(env||{}).map((key)=>key+"="+env[key]).join(", ")
}
function setRenderProfiles(profiles){
const wrap=document.getElementById("setProfileList")
if(!profiles.length){wrap.innerHTML='<div class="set-info">No profiles saved yet.</div>';return}
wrap.innerHTML=profiles.map((p)=>{
const bits=[p.shell_id||"default shell",p.cwd||"",p.startup?"runs: "+p.startup:""].filter(Boolean).join("  |  ")
return '<div class="set-profile-row" data-id="'+setEscapeHtml(p.id)+'"><span class="set-profile-name">'+setEscapeHtml(p.name)+'</span><span class="set-profile-meta">'+setEscapeHtml(bits)+'</span><button type="button" class="set-btn set-profile-edit">Edit</button><button type="button" class="set-btn set-profile-del">Delete</button></div>'
}).join("")
}
function setLoadProfiles(){
return Promise.all([bridgeCall("terminal.profiles"),bridgeCall("terminal.shells")]).then(([profiles,shells])=>{
setProfileCache=profiles
setRenderProfiles(profiles)
const select=document.getElementById("setProfileShell")
select.innerHTML=shells.map((s)=>'<option value="'+setEscapeHtml(s.id)+'">'+setEscapeHtml(s.label)+"</option>").join("")
}).catch((err)=>console.error("profiles load failed",err))
}
function setResetProfileForm(){
document.getElementById("setProfileId").value=""
document.getElementById("setProfileName").value=""
document.getElementById("setProfileCwd").value=""
document.getElementById("setProfileStartup").value=""
document.getElementById("setProfileEnv").value=""
}
function setDoSaveProfile(){
const profile={id:document.getElementById("setProfileId").value||undefined,name:document.getElementById("setProfileName").value,shell_id:document.getElementById("setProfileShell").value,cwd:document.getElementById("setProfileCwd").value,startup:document.getElementById("setProfileStartup").value,env:setParseEnv(document.getElementById("setProfileEnv").value)}
bridgeCall("terminal.profile_save",[profile]).then((profiles)=>{
setProfileCache=profiles
setRenderProfiles(profiles)
setResetProfileForm()
setStatus("setProfileStatus","Profile saved.",false)
termRefreshProfiles()
}).catch((err)=>setStatus("setProfileStatus",err&&err.message?err.message:"Failed",true))
}
let setProfileCache=[]
const SET_TERM_LOOK_IDS=["setTermFontFamily","setTermFontSize","setTermLineHeight","setTermCursorStyle","setTermColorScheme"]
function setTermLineHeightLabel(value){return (value/100).toFixed(2)+(value===TERM_APPEARANCE_DEFAULTS.line_height?" (default)":"")}
function setTermLookOptions(){
const fill=(id,entries)=>{
const el=document.getElementById(id)
if(el&&!el.options.length)el.innerHTML=entries.map((entry)=>'<option value="'+entry.id+'">'+entry.label+"</option>").join("")
}
const sizes=[]
for(let size=TERM_CTX_FONT_MIN;size<=TERM_CTX_FONT_MAX;size++)sizes.push({id:String(size),label:size+" px"+(size===TERM_CTX_FONT_DEFAULT?" (default)":"")})
fill("setTermFontFamily",TERM_APPEARANCE_FONTS)
fill("setTermFontSize",sizes)
fill("setTermLineHeight",TERM_APPEARANCE_LINE_HEIGHTS.map((value)=>({id:String(value),label:setTermLineHeightLabel(value)})))
fill("setTermCursorStyle",TERM_APPEARANCE_CURSORS)
fill("setTermColorScheme",TERM_APPEARANCE_SCHEMES)
}
function setApplyTerminalAppearance(s){
if(!s||!document.getElementById("setTermFontFamily"))return
setTermLookOptions()
const look=termAppearanceClean(s.appearance)
const height=document.getElementById("setTermLineHeight")
if(!Array.prototype.some.call(height.options,(option)=>option.value===String(look.line_height)))height.insertAdjacentHTML("beforeend",'<option value="'+look.line_height+'">'+setTermLineHeightLabel(look.line_height)+"</option>")
document.getElementById("setTermFontFamily").value=look.font_family
document.getElementById("setTermFontSize").value=String(s.font_size||TERM_CTX_FONT_DEFAULT)
height.value=String(look.line_height)
document.getElementById("setTermCursorStyle").value=look.cursor_style
document.getElementById("setTermColorScheme").value=look.color_scheme
}
function setTerminalAppearanceValues(){
const value=(id)=>document.getElementById(id).value
return {font_size:parseInt(value("setTermFontSize"),10)||TERM_CTX_FONT_DEFAULT,appearance:{font_family:value("setTermFontFamily"),line_height:parseInt(value("setTermLineHeight"),10)||TERM_APPEARANCE_DEFAULTS.line_height,cursor_style:value("setTermCursorStyle"),color_scheme:value("setTermColorScheme")}}
}
function setShowTerminalAppearance(s){
termCtxApplyFont(s.font_size,false)
termAppearanceApply(s.appearance)
}
function setSaveTerminalAppearance(values){
const sent=values||setTerminalAppearanceValues()
setShowTerminalAppearance(sent)
return bridgeCall("terminal.set_panel_layout",[sent]).then((s)=>{
setApplyTerminalAppearance(s)
setShowTerminalAppearance(s)
setStatus("setTermAppearanceStatus","Saved.",false)
return s
}).catch((err)=>{
setStatus("setTermAppearanceStatus",err&&err.message?err.message:"Failed",true)
return null
})
}
function setResetTerminalAppearance(){return setSaveTerminalAppearance({font_size:TERM_CTX_FONT_DEFAULT,appearance:Object.assign({},TERM_APPEARANCE_DEFAULTS)})}
function setWireTerminalAppearance(){
if(!document.getElementById("setTermFontFamily"))return
setTermLookOptions()
SET_TERM_LOOK_IDS.forEach((id)=>document.getElementById(id).addEventListener("change",()=>setSaveTerminalAppearance()))
document.getElementById("setTermAppearanceReset").addEventListener("click",setResetTerminalAppearance)
}
function setApplyTmuxState(state){
const box=document.getElementById("setTermTmuxBox")
if(!box||!state)return
const info=state.info||{}
const toggle=document.getElementById("setTermTmux")
const reason=document.getElementById("setTermTmuxReason")
box.classList.toggle("hidden",!info.supported)
toggle.checked=!!state.enabled
toggle.disabled=!info.available
reason.textContent=info.available?"":(info.reason||"")
reason.classList.toggle("hidden",info.available)
}
function setLoadTmux(){
if(!document.getElementById("setTermTmuxBox"))return
bridgeCall("terminal.tmux_state").then(setApplyTmuxState).catch(()=>{})
}
function setWireTmux(){
const toggle=document.getElementById("setTermTmux")
if(!toggle)return
toggle.addEventListener("change",()=>{
const status=document.getElementById("setTermTmuxStatus")
bridgeCall("terminal.tmux_set_enabled",[toggle.checked]).then((s)=>{if(status)status.textContent="Saved.";toggle.checked=!!s.tmux_enabled}).catch((err)=>{if(status)status.textContent=(err&&err.message)||"Could not save.";setLoadTmux()})
})
}
function setLoadExtensions(){
setLoadTmux()
bridgeCall("terminal.get_settings").then((s)=>{
document.getElementById("setTermConptyRow").classList.toggle("hidden",!s.conpty_supported)
document.getElementById("setTermConptyInfo").classList.toggle("hidden",!s.conpty_supported)
document.getElementById("setTermConpty").checked=!!s.use_conpty
setApplyRunBehaviour(s)
setApplyTerminalSuggest(s)
setApplyTerminalAppearance(s)
}).catch((err)=>console.error("terminal settings load failed",err))
setLoadProfiles()
bridgeCall("ai.get_settings").then((s)=>{
document.getElementById("setAiToggle").checked=s.enabled
}).catch((err)=>console.error("ai settings load failed",err))
}
function setDoToggleAi(){
const checked=document.getElementById("setAiToggle").checked
bridgeCall("ai.set_enabled",[checked]).then(()=>{
setStatus("setAiStatus",checked?"AI extension enabled.":"AI extension disabled.",false)
aiRefreshEnabled()
}).catch((err)=>{
setStatus("setAiStatus",err&&err.message?err.message:"Failed",true)
document.getElementById("setAiToggle").checked=!checked
})
}
function setAiStatusPillId(kind){
return {api:"aiStatusApi",ollama:"aiStatusOllama",lmstudio:"aiStatusLmstudio",mcp:"aiStatusMcp"}[kind]
}
function setAiOfflineCardId(kind){
return {api:"aiOfflineCardApi",ollama:"aiOfflineCardOllama",lmstudio:"aiOfflineCardLmstudio",mcp:"aiOfflineCardMcp"}[kind]
}
const AI_OFFLINE_GUIDANCE={
ollama:"Install Ollama from <code>ollama.com</code>, then run <code>ollama serve</code> (or <code>ollama run &lt;model&gt;</code>) and Test again.",
lmstudio:"Install LM Studio, load a model, and enable the local server (Developer tab) on the port configured above.",
api:"Check that the API key is correct and the base URL matches the provider's docs.",
mcp:"Check that the server URL is correct and the MCP server is running and reachable - or click \"Start Local Server\" above to run LOYA NG's own bundled server instead.",
}
function setApplyAiStatus(kind,result){
const status=result&&result.status?result.status:"offline"
const el=document.getElementById(setAiStatusPillId(kind))
if(el){
el.className="ai-status-pill "+status
el.textContent=status==="not_installed"?"Not Installed":status==="online"?"Online":"Offline"
}
const card=document.getElementById(setAiOfflineCardId(kind))
if(!card)return
if(status==="offline"||status==="not_installed"){
const guidance=AI_OFFLINE_GUIDANCE[kind]||""
const err=result&&result.error?`<div class="ai-offline-card-text">Error: ${setEscapeHtml(result.error)}</div>`:""
card.innerHTML=`<i class="icon icon-info"></i><div class="ai-offline-card-body"><div class="ai-offline-card-title">${status==="not_installed"?"Not Installed":"Offline"}</div><div class="ai-offline-card-text">${guidance}</div>${err}</div>`
card.classList.remove("hidden")
}else{
card.classList.add("hidden")
card.innerHTML=""
}
}
function setApplyAiDefaultButtons(defaultKind){
document.querySelectorAll(".ai-default-btn").forEach((btn)=>{
const isDefault=btn.dataset.provider===defaultKind
btn.classList.toggle("active",isDefault)
btn.querySelector(".icon").className="icon "+(isDefault?"icon-star-filled":"icon-star")
})
}
function setPopulateAiModelSelect(kind,models){
const select=document.querySelector(`.ai-model-select[data-provider="${kind}"]`)
if(!select)return
const cur=select.value
select.innerHTML='<option value="">Auto-detect / default</option>'
models.forEach((m)=>{
const opt=document.createElement("option")
opt.value=m.id
opt.textContent=m.label
select.appendChild(opt)
})
if(cur&&!Array.from(select.options).some((o)=>o.value===cur)){
const opt=document.createElement("option")
opt.value=cur
opt.textContent=cur
select.insertBefore(opt,select.options[1]||null)
}
select.value=cur
}
function setLoadAiProviders(){
bridgeCall("ai.providers").then((providers)=>{
Object.keys(providers).forEach((kind)=>{
const cfg=providers[kind]
document.querySelector(`.ai-provider-enable[data-provider="${kind}"]`).checked=!!cfg.enabled
document.querySelectorAll(`.ai-field[data-provider="${kind}"]`).forEach((el)=>{
const field=el.dataset.field
if(field==="api_key"){el.placeholder=cfg.api_key_set?`API key (set: ${cfg.api_key_masked})`:"API key";return}
if(field==="model"&&el.classList.contains("ai-model-select")){
if(cfg.model&&!Array.from(el.options).some((o)=>o.value===cfg.model)){
const opt=document.createElement("option")
opt.value=cfg.model
opt.textContent=cfg.model
el.appendChild(opt)
}
el.value=cfg.model||""
return
}
if(field in cfg)el.value=cfg[field]
})
})
}).catch((err)=>console.error("ai providers load failed",err))
bridgeCall("ai.get_default").then(setApplyAiDefaultButtons).catch((err)=>console.error("ai default load failed",err))
}
function setRefreshAiPanel(){
if(typeof aiPopulateProviderSelect==="function"&&typeof aiState!=="undefined"&&aiState.catalogLoaded)aiPopulateProviderSelect()
}
function setSaveAiField(kind,field,value){
bridgeCall("ai.set_provider",[kind,{[field]:value}]).then(setRefreshAiPanel).catch((err)=>console.error("ai provider save failed",err))
}
function setDoToggleAiProvider(kind,checked){
bridgeCall("ai.set_provider",[kind,{enabled:checked}]).then(()=>{
if(!checked)bridgeCall("ai.get_default").then(setApplyAiDefaultButtons).catch(()=>{})
setRefreshAiPanel()
}).catch((err)=>console.error("ai provider toggle failed",err))
}
function setDoToggleAiDefault(kind){
const btn=document.querySelector(`.ai-default-btn[data-provider="${kind}"]`)
const nextKind=btn.classList.contains("active")?null:kind
bridgeCall("ai.set_default",[nextKind]).then((defaultKind)=>{setApplyAiDefaultButtons(defaultKind);setRefreshAiPanel()}).catch((err)=>setStatus("setAiDetectStatus",err&&err.message?err.message:"Failed",true))
}
function setLoadAiRoles(){
// Settings > AI > Roles: presets, Allow/Ask/Deny per entity and action, session grants and recent AI activity (ai.js aiRolesMount).
if(typeof aiRolesMount==="function")aiRolesMount(document.getElementById("setAiRolesRoot"))
bridgeCall("ai.roles_state").then(setApplyTerminalApprovalState).catch(()=>{})
}
function setApplyTerminalApprovalState(state){
if(!state||!state.auto_approve)return
setApplyTerminalApproval(state.terminal_approval_saved||state.terminal_approval,!!state.auto_approve.enabled)
}
function setApplyTerminalApproval(mode,autoApprove){
const select=document.getElementById("setAiTerminalApproval")
const note=document.getElementById("setAiTerminalApprovalNote")
if(!select)return
if(autoApprove===undefined)autoApprove=select.dataset.autoApprove==="1"
select.dataset.autoApprove=autoApprove?"1":""
select.value=mode==="allow"?"allow":"ask"
select.disabled=!!autoApprove
if(note&&autoApprove){note.textContent="Auto approve AI actions is on, so commands run as soon as the AI asks, whatever is chosen here. Destructive commands and scope warnings still stop for your approval. Your choice here comes back when the switch is turned off.";return}
if(note)note.textContent=select.value==="allow"?"Commands run as soon as the AI asks. Anything matching a destructive pattern still stops for your approval - that fallback is enforced in the backend, not in this page.":"Every command the AI proposes waits for you to approve it, with the command and the AI's stated reason shown before you decide."
}
function setLoadOllamaSuggestions(){
bridgeCall("ai.ollama_suggested_models").then((items)=>{
const list=document.getElementById("aiOllamaSuggestList")
if(!list)return
list.innerHTML=items.map((m)=>`<option value="${setEscapeHtml(m.name)}">${m.cloud?"Cloud model":"Local model"}</option>`).join("")
}).catch(()=>{})
}
function setPollOllamaPull(pullId){
const statusEl=document.getElementById("aiOllamaPullStatus")
bridgeCall("ai.ollama_pull_poll",[pullId]).then((r)=>{
statusEl.classList.remove("error","success")
if(r.error){
statusEl.textContent=r.error
statusEl.classList.add("error")
document.getElementById("aiOllamaPullBtn").disabled=false
return
}
if(!r.done){
const pct=r.total?Math.round(100*(r.completed||0)/r.total):null
statusEl.textContent=(r.status||"Working...")+(pct!==null?` - ${pct}%`:"")
setTimeout(()=>setPollOllamaPull(pullId),500)
return
}
statusEl.textContent="Model pulled successfully."
statusEl.classList.add("success")
document.getElementById("aiOllamaPullBtn").disabled=false
bridgeCall("ai.list_models",["ollama"]).then((models)=>setPopulateAiModelSelect("ollama",models)).catch(()=>{})
}).catch((err)=>{
statusEl.classList.add("error")
statusEl.textContent=err&&err.message?err.message:"Pull failed"
document.getElementById("aiOllamaPullBtn").disabled=false
})
}
function setDoPullOllamaModel(){
const input=document.getElementById("aiOllamaPullInput")
const name=input.value.trim()
const statusEl=document.getElementById("aiOllamaPullStatus")
statusEl.classList.remove("error","success")
if(!name){statusEl.textContent="Enter a model name first.";statusEl.classList.add("error");return}
document.getElementById("aiOllamaPullBtn").disabled=true
statusEl.textContent="Starting..."
bridgeCall("ai.ollama_pull_start",[name]).then((pullId)=>{
setPollOllamaPull(pullId)
}).catch((err)=>{
statusEl.classList.add("error")
statusEl.textContent=err&&err.message?err.message:"Failed to start pull"
document.getElementById("aiOllamaPullBtn").disabled=false
})
}
function setDoTestAiProvider(kind){
const el=document.getElementById(setAiStatusPillId(kind))
if(el){el.className="ai-status-pill";el.textContent="Testing..."}
bridgeCall("ai.test_provider",[kind]).then((r)=>setApplyAiStatus(kind,r)).catch((err)=>{
setApplyAiStatus(kind,{status:"offline"})
setStatus("setAiDetectStatus",err&&err.message?err.message:"Test failed",true)
})
bridgeCall("ai.list_models",[kind]).then((models)=>setPopulateAiModelSelect(kind,models)).catch(()=>{})
}
function setLoadSemanticStatus(){
bridgeCall("ai.semantic_status").then((st)=>{
const pill=document.getElementById("setSemanticModePill")
pill.className="ai-status-pill "+(st.mode==="embedding"?"online":"")
pill.textContent=st.mode==="embedding"?`Embedding (${st.embed_model})`:"Keyword fallback"
setStatus("setSemanticStatus",`${st.doc_count} item(s) indexed`,false)
}).catch(()=>{})
}
function setDoRebuildSemanticIndex(){
const btn=document.getElementById("setSemanticRebuildBtn")
btn.disabled=true
setStatus("setSemanticStatus","Rebuilding...",false)
bridgeCall("ai.semantic_rebuild").then((r)=>{
setStatus("setSemanticStatus",`Rebuilt - ${r.count} item(s) indexed (${r.mode==="embedding"?`embedding: ${r.embed_model}`:"keyword fallback"})`,false)
setLoadSemanticStatus()
}).catch((err)=>setStatus("setSemanticStatus",err&&err.message?err.message:"Rebuild failed",true)).finally(()=>{btn.disabled=false})
}
function setApplyMcpLocalStatus(st){
const startBtn=document.getElementById("setMcpLocalStartBtn")
const stopBtn=document.getElementById("setMcpLocalStopBtn")
const statusEl=document.getElementById("setMcpLocalStatus")
if(!startBtn||!stopBtn||!statusEl)return
startBtn.classList.toggle("hidden",!!st.running)
stopBtn.classList.toggle("hidden",!st.running)
statusEl.textContent=st.running?`Local MCP server running at ${st.url}`:""
}
function setRefreshMcpLocalStatus(){
bridgeCall("ai.mcp_local_status").then(setApplyMcpLocalStatus).catch(()=>{})
}
function setDoStartMcpLocal(){
const btn=document.getElementById("setMcpLocalStartBtn")
btn.disabled=true
bridgeCall("ai.mcp_local_start").then((st)=>{
setApplyMcpLocalStatus(st)
setLoadAiProviders()
setDoTestAiProvider("mcp")
}).catch((err)=>{
setStatus("setMcpLocalStatus",err&&err.message?err.message:"Failed to start local server",true)
}).finally(()=>{btn.disabled=false})
}
function setDoStopMcpLocal(){
const btn=document.getElementById("setMcpLocalStopBtn")
btn.disabled=true
bridgeCall("ai.mcp_local_stop").then((st)=>{
setApplyMcpLocalStatus(st)
setLoadAiProviders()
}).catch((err)=>{
setStatus("setMcpLocalStatus",err&&err.message?err.message:"Failed to stop local server",true)
}).finally(()=>{btn.disabled=false})
}
function setDoDetectAiProviders(){
setStatus("setAiDetectStatus","Detecting...",false)
bridgeCall("ai.detect_all").then((results)=>{
Object.keys(results).forEach((kind)=>setApplyAiStatus(kind,results[kind]))
setStatus("setAiDetectStatus","Detection complete.",false)
}).catch((err)=>setStatus("setAiDetectStatus",err&&err.message?err.message:"Detection failed",true))
}
function setFmtSize(n){
n=n||0
if(n>=1048576)return (n/1048576).toFixed(1)+" MB"
if(n>=1024)return (n/1024).toFixed(1)+" KB"
return n+" B"
}
function setFmtWhen(ts){
if(!ts)return "-"
const d=new Date(ts*1000)
return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")+" "+String(d.getHours()).padStart(2,"0")+":"+String(d.getMinutes()).padStart(2,"0")
}
function setRenderBackups(){
const tbody=document.getElementById("setBkTableBody")
tbody.innerHTML=""
setState.backups.forEach((b)=>{
const tr=document.createElement("tr")
tr.className=setState.backupSelected.has(b.path)?"selected":""
tr.innerHTML=`<td><input type="checkbox" ${setState.backupSelected.has(b.path)?"checked":""}></td><td>${setEscapeHtml(b.name)}</td><td>${setEscapeHtml(setFmtWhen(b.modified))}</td><td>${setEscapeHtml(setFmtSize(b.size))}</td><td><button type="button" class="set-row-x" title="Delete">&times;</button></td>`
tr.querySelector('input[type="checkbox"]').addEventListener("change",(e)=>{
if(e.target.checked)setState.backupSelected.add(b.path)
else setState.backupSelected.delete(b.path)
setRenderBackups()
})
tr.querySelector(".set-row-x").addEventListener("click",()=>{
appConfirm(`Delete backup "${b.name}"?`,{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return
bridgeCall("backup.delete",[[b.path]]).then((res)=>{setStatus("setBkStatus",`Deleted: ${res.ok} | Failed: ${res.bad}`,false);setRefreshBackups()}).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
})
})
tbody.appendChild(tr)
})
}
function setRefreshBackups(){
return bridgeCall("backup.list").then((rows)=>{setState.backups=rows;setRenderBackups()})
}
function setLoadBackupSettings(){
bridgeCall("backup.settings").then((cfg)=>{
document.getElementById("setBkAutoToggle").checked=cfg.auto_enabled
document.getElementById("setBkFreq").value=String(cfg.interval_hours)
document.getElementById("setBkKeep").value=String(cfg.keep)
document.getElementById("setBkOffsiteInput").value=cfg.offsite_dir||""
}).catch(()=>{})
}
function setSaveBackupSettings(){
const cfg={auto_enabled:document.getElementById("setBkAutoToggle").checked,interval_hours:parseInt(document.getElementById("setBkFreq").value,10),keep:parseInt(document.getElementById("setBkKeep").value,10),offsite_dir:document.getElementById("setBkOffsiteInput").value}
bridgeCall("backup.save_settings",[cfg]).then(()=>setStatus("setBkStatus","Auto backup settings saved.",false)).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
}
function setDoBrowseOffsiteDir(){
bridgeCall("backup.pick_offsite_dir").then((dir)=>{
if(!dir)return
document.getElementById("setBkOffsiteInput").value=dir
setSaveBackupSettings()
setStatus("setBkOffsiteStatus","Off-machine backup folder set.",false)
}).catch((err)=>setStatus("setBkOffsiteStatus",err&&err.message?err.message:"Failed",true))
}
function setDoClearOffsiteDir(){
document.getElementById("setBkOffsiteInput").value=""
setSaveBackupSettings()
setStatus("setBkOffsiteStatus","Off-machine backup copy disabled.",false)
}
function setLoadNotifySettings(){
return Promise.all([bridgeCall("notifications.settings"),bridgeCall("notifications.available")]).then(([cfg,avail])=>{
document.getElementById("setNotifyOsToggle").checked=!!cfg.os_enabled
document.getElementById("setNotifyOsToggle").disabled=!avail
document.getElementById("setNotifyTestBtn").disabled=!avail
if(!avail)setStatus("setNotifyStatus","OS notifications aren't available on this system.",true)
}).catch(()=>{})
}
function setSaveNotifySettings(){
const enabled=document.getElementById("setNotifyOsToggle").checked
bridgeCall("notifications.save_settings",[enabled]).then(()=>setStatus("setNotifyStatus",enabled?"OS notifications enabled.":"OS notifications disabled.",false)).catch((err)=>setStatus("setNotifyStatus",err&&err.message?err.message:"Failed",true))
}
function setDoTestNotify(){
setStatus("setNotifyStatus","Sending test notification...",false)
bridgeCall("notifications.send_test").then((ok)=>{setStatus("setNotifyStatus",ok?"Test notification sent.":"Could not send a notification on this system.",!ok)}).catch((err)=>setStatus("setNotifyStatus",err&&err.message?err.message:"Failed",true))
}
function setApplyJobNotify(settings){
settings=settings||{}
const toggle=document.getElementById("setJobNotifyToggle")
const input=document.getElementById("setJobNotifyThreshold")
toggle.checked=settings.enabled!==false
input.value=String(settings.threshold_seconds||120)
input.disabled=!toggle.checked
}
function setApplyTermDone(settings){
if(!settings)return
const toggle=document.getElementById("setTermDoneToggle")
const input=document.getElementById("setTermDoneThreshold")
if(!toggle||!input)return
toggle.checked=settings.enabled!==false
input.value=String(settings.threshold_seconds||30)
input.disabled=!toggle.checked
}
function setLoadTermDoneSettings(){
if(typeof bridgeResolve==="function"&&!bridgeResolve("terminal.done_notify_settings"))return Promise.resolve()
return bridgeCall("terminal.done_notify_settings").then(setApplyTermDone).catch(()=>{})
}
function setDoSaveTermDone(){
const enabled=document.getElementById("setTermDoneToggle").checked
const raw=document.getElementById("setTermDoneThreshold").value.trim()
const seconds=/^[0-9]{1,5}$/.test(raw)?Number(raw):null
if(enabled&&seconds===null){setStatus("setTermDoneStatus","Enter the threshold as a whole number of seconds.",true);return Promise.resolve()}
const patch=seconds===null?{enabled}:{enabled,threshold_seconds:seconds}
return bridgeCall("terminal.done_notify_save",[patch]).then((settings)=>{
setApplyTermDone(settings)
setStatus("setTermDoneStatus",settings&&settings.enabled?`Commands that run longer than ${settings.threshold_seconds} seconds notify you when they end out of sight.`:"Done notifications are off.",false)
}).catch((err)=>setStatus("setTermDoneStatus",err&&err.message?err.message:"Failed",true))
}
function setTermCastEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function setTermCastRowHtml(tool,choices){
const options=choices.map((choice)=>'<option value="'+setTermCastEscape(choice.id)+'"'+(choice.id===tool.mode?" selected":"")+">"+setTermCastEscape(choice.label)+"</option>").join("")
return '<label class="set-cast-row"><span>'+setTermCastEscape(tool.label)+'</span><select class="set-select" data-cast-tool="'+setTermCastEscape(tool.id)+'" aria-label="Cast mode for '+setTermCastEscape(tool.label)+'">'+options+"</select></label>"
}
function setApplyTermCast(settings){
const table=document.getElementById("setTermCastTable")
if(!table||!settings||!Array.isArray(settings.tools))return
table.innerHTML=settings.tools.map((tool)=>setTermCastRowHtml(tool,settings.choices||[])).join("")
}
function setLoadTermCastSettings(){
if(typeof bridgeResolve==="function"&&!bridgeResolve("terminal.cast_settings"))return Promise.resolve()
return bridgeCall("terminal.cast_settings").then(setApplyTermCast).catch(()=>{})
}
function setDoSaveTermCast(select){
const tool=select.dataset.castTool,mode=select.value
return bridgeCall("terminal.cast_set_mode",[tool,mode]).then((settings)=>{
setApplyTermCast(settings)
const saved=((settings&&settings.tools)||[]).find((entry)=>entry.id===tool)
setStatus("setTermCastStatus",saved?`${saved.label} live cast: ${((settings.choices||[]).find((choice)=>choice.id===saved.mode)||{label:saved.mode}).label}.`:"Saved.",false)
}).catch((err)=>{setStatus("setTermCastStatus",err&&err.message?err.message:"Failed",true);return setLoadTermCastSettings()})
}
function setWireTermDoneAndCast(){
const toggle=document.getElementById("setTermDoneToggle")
if(toggle){
toggle.addEventListener("change",()=>{document.getElementById("setTermDoneThreshold").disabled=!toggle.checked;setDoSaveTermDone()})
document.getElementById("setTermDoneSaveBtn").addEventListener("click",setDoSaveTermDone)
document.getElementById("setTermDoneThreshold").addEventListener("keydown",(e)=>{if(e.key==="Enter")setDoSaveTermDone()})
}
const table=document.getElementById("setTermCastTable")
if(table)table.addEventListener("change",(e)=>{const select=e.target.closest("select[data-cast-tool]");if(select)setDoSaveTermCast(select)})
}
function setLoadJobNotifySettings(){
if(typeof bridgeResolve==="function"&&!bridgeResolve("alerts.settings"))return Promise.resolve()
return bridgeCall("alerts.settings").then(setApplyJobNotify).catch(()=>{})
}
function setDoSaveJobNotify(){
const enabled=document.getElementById("setJobNotifyToggle").checked
const raw=document.getElementById("setJobNotifyThreshold").value.trim()
const seconds=/^[0-9]{1,5}$/.test(raw)?Number(raw):null
if(enabled&&seconds===null){setStatus("setJobNotifyStatus","Enter the threshold as a whole number of seconds.",true);return Promise.resolve()}
const patch=seconds===null?{enabled}:{enabled,threshold_seconds:seconds}
return bridgeCall("alerts.save_settings",[patch]).then((settings)=>{
setApplyJobNotify(settings)
setStatus("setJobNotifyStatus",settings&&settings.enabled?`Jobs that run longer than ${settings.threshold_seconds} seconds notify you when they end.`:"Job notifications are off.",false)
}).catch((err)=>setStatus("setJobNotifyStatus",err&&err.message?err.message:"Failed",true))
}
// Backup password (encryption at rest off): every backup is a .loyabak under this password. A rough strength hint as the user
// types; the bridge checks the real rule (minimum length) again before anything is written.
function setPwStrength(pw){
pw=String(pw||"")
let s=0
if(pw.length>=8)s++
if(pw.length>=12)s++
if(/[a-z]/.test(pw)&&/[A-Z]/.test(pw))s++
if(/[0-9]/.test(pw))s++
if(/[^A-Za-z0-9]/.test(pw))s++
const score=Math.min(4,Math.max(0,s-(pw.length<8?1:0)))
return {score,label:["Very weak","Weak","Fair","Good","Strong"][score]}
}
// opts: {needConfirm, minLen, remember (show "Remember for automatic backups"), label}. Resolves {password, remember} or null.
function setPromptBackupPassword(title,message,opts){
opts=opts||{}
const minLen=opts.minLen|0
const label=opts.label||"Password"
return new Promise((resolve)=>{
const pop=setOpenPopover(360)
pop.innerHTML=`<div class="set-popover-title">${setEscapeHtml(title)}</div>${message?`<p class="set-info">${setEscapeHtml(message)}</p>`:""}<div class="set-popover-field"><label>${setEscapeHtml(label)}</label><input type="password" id="setBkPwInput1" autocomplete="new-password"></div>${opts.needConfirm?`<div class="set-popover-field"><label>Confirm ${setEscapeHtml(label.toLowerCase())}</label><input type="password" id="setBkPwInput2" autocomplete="new-password"></div><div class="set-info" id="setBkPwHint">${minLen?`At least ${minLen} characters.`:""}</div>`:""}${opts.remember?'<label class="set-check"><input type="checkbox" id="setBkPwRemember"><span>Remember for automatic backups (saved in the OS keyring)</span></label>':""}<div class="set-popover-error hidden" id="setBkPwErr"></div><div class="set-popover-actions"><button type="button" id="setBkPwCancel">Cancel</button><button type="button" class="set-popover-confirm" id="setBkPwOk">OK</button></div>`
const input1=pop.querySelector("#setBkPwInput1")
input1.focus()
const hint=pop.querySelector("#setBkPwHint")
if(hint)input1.addEventListener("input",()=>{const st=setPwStrength(input1.value);hint.textContent=(minLen&&input1.value.length<minLen?`At least ${minLen} characters. `:"")+(input1.value?"Strength: "+st.label:"")})
function finish(val){setClosePopover();resolve(val)}
pop.querySelector("#setBkPwCancel").addEventListener("click",()=>finish(null))
pop.addEventListener("keydown",(e)=>{if(e.key==="Enter"){e.preventDefault();pop.querySelector("#setBkPwOk").click()}else if(e.key==="Escape"){e.preventDefault();finish(null)}})
pop.querySelector("#setBkPwOk").addEventListener("click",()=>{
const p1=input1.value
const p2=opts.needConfirm?pop.querySelector("#setBkPwInput2").value:p1
const errEl=pop.querySelector("#setBkPwErr")
const fail=(t)=>{errEl.textContent=t;errEl.classList.remove("hidden")}
if(!p1)return fail(label+" is required.")
if(opts.needConfirm&&minLen&&p1.length<minLen)return fail(`Use at least ${minLen} characters.`)
if(opts.needConfirm&&p1!==p2)return fail("The two entries do not match.")
const rem=pop.querySelector("#setBkPwRemember")
finish({password:p1,remember:!!(rem&&rem.checked)})
})
})
}
function setDoBackupNow(){
bridgeCall("backup.password_status").catch(()=>({})).then((st)=>{
st=st||{}
// Encryption at rest on: the backup is sealed with the PIN-wrapped data key. A remembered password: used as it is.
if(st.at_rest||st.remembered)return []
return setPromptBackupPassword("Backup password","Full backups are always encrypted. Choose a password for this backup; you need it to restore.",{needConfirm:true,minLen:st.min_len||8,remember:st.keyring!==false}).then((p)=>p?[p.password,!!p.remember]:null)
}).then((args)=>{
if(!args){setStatus("setBkStatus","Backup cancelled.",false);return}
setStatus("setBkStatus","Creating backup...",false)
return bridgeCall("backup.create",args).then((res)=>{
setStatus("setBkStatus","Created: "+res.name+(res.remember_error?" | "+res.remember_error:""),!!res.remember_error)
showStatusIsland("Backup complete","success")
setRefreshBackups()
setRefreshBackupPassword()
})
}).catch((err)=>{
setStatus("setBkStatus",err&&err.message?err.message:"Failed",true)
showStatusIsland(err&&err.message?err.message:"Backup failed","error")
})
}
// The Backup card: is a password remembered (auto backups need one unless encryption at rest is on), and any skipped-backup notice.
function setRefreshBackupPassword(){
return Promise.all([bridgeCall("backup.password_status").catch(()=>({})),bridgeCall("backup.notice").catch(()=>"")]).then(([st,notice])=>{
st=st||{}
const el=document.getElementById("setBkPwState")
if(el)el.textContent=st.at_rest?"Backups are encrypted with your password (encryption at rest is on).":st.remembered?"A backup password is remembered in the OS keyring for automatic backups.":"No backup password is remembered. Automatic backups need one: make a backup and tick Remember for automatic backups."
const forget=document.getElementById("setBkForgetPwBtn")
if(forget)forget.classList.toggle("hidden",!st.remembered)
const auto=document.getElementById("setBkAutoNotice")
const autoOn=document.getElementById("setBkAutoToggle")
const msg=notice||((autoOn&&autoOn.checked&&!st.at_rest&&!st.remembered)?"Automatic backups are skipped until a backup password is set.":"")
if(auto){auto.textContent=msg;auto.classList.toggle("error",!!msg)}
return st
})
}
function setDoForgetBackupPassword(){
appConfirm("Forget the remembered backup password? Automatic backups stop until you set one again.",{okLabel:"Forget",danger:true}).then((yes)=>{
if(!yes)return
return bridgeCall("backup.forget_password").then(()=>{setStatus("setBkStatus","Backup password forgotten.",false);return setRefreshBackupPassword()})
}).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
}
function setChooseRestoreMode(name,files){
return new Promise((resolve)=>{
const pop=setOpenPopover(340)
pop.innerHTML=`<div class="set-popover-title">Restore from ${setEscapeHtml(name)}</div>${files?`<p class="set-info">Files: ${files|0}</p>`:""}<p class="set-info">Merge keeps existing files and adds what is missing from the backup. Replace swaps the Data folder for the backup contents.</p><div class="set-popover-actions"><button type="button" id="setModeCancel">Cancel</button><button type="button" id="setModeMerge">Merge</button><button type="button" class="set-popover-confirm" id="setModeReplace">Replace</button></div>`
pop.querySelector("#setModeCancel").addEventListener("click",()=>{setClosePopover();resolve("")})
pop.querySelector("#setModeMerge").addEventListener("click",()=>{setClosePopover();resolve("merge")})
pop.querySelector("#setModeReplace").addEventListener("click",()=>{setClosePopover();resolve("replace")})
})
}
// Restore always asks before anything is touched: the backup password ("password" backups), or the PIN ("pin" backups, made with
// encryption at rest on). A backup made under another PIN asks for that PIN; Replace then offers to keep the current PIN (it
// re-wraps the backup's key), and skipping that brings the backup's PIN back after a clear warning. An old plain .zip restores
// after a one-line warning that it was not encrypted.
const SET_BACKUP_PIN_WARNING="This backup uses the password that was set when it was made. After restore, unlock with that password."
const SET_BACKUP_PLAIN_WARNING="This old backup was not encrypted. Restore it anyway? Afterwards, make an encrypted backup and delete this one."
function setBackupPin(inspectFn,path,mode){
return bridgeCall(inspectFn,[path]).then((chk)=>{
chk=chk||{}
const protect=chk.protect||(chk.encrypted?"pin":"none")
if(protect==="password"||chk.needs_password){
return setPromptBackupPassword("Backup password","Enter the password this backup was made with.",{}).then((p)=>p?{pin:null,current_pin:null,password:p.password}:null)
}
if(protect==="none"){
if(!chk.legacy_plain&&!chk.needs_pin)return {pin:null,current_pin:null,password:null}
if(!chk.needs_pin)return appConfirm(SET_BACKUP_PLAIN_WARNING,{okLabel:"Restore anyway"}).then((yes)=>yes?{pin:null,current_pin:null,password:null}:null)
}
const msg=chk.needs_pin?"This encrypted backup was made under a different password. Enter the password that was set when it was made.":"Enter your password to restore this encrypted backup."
return setPromptPin("Backup password",msg,false).then((pin)=>{
if(pin===null)return null
if(mode!=="replace"||!chk.needs_pin)return {pin,current_pin:null,password:null}
return setPromptPin("Keep your current password","Enter your current password to keep using it after the restore. Skip to switch to the backup's password.",false,"Skip").then((cur)=>{
if(cur===null)return null
if(cur)return {pin,current_pin:cur,password:null}
return appConfirm(SET_BACKUP_PIN_WARNING,{okLabel:"Restore anyway",danger:true}).then((yes)=>yes?{pin,current_pin:null,password:null}:null)
})
})
})
}
function setDoRestoreSelected(){
const sel=Array.from(setState.backupSelected)
const pick=sel.length?Promise.resolve({path:sel[0],name:(setState.backups.find((x)=>x.path===sel[0])||{}).name||sel[0]}):bridgeCall("backup.pick_restore")
pick.then((src)=>{
if(!src)return
return setChooseRestoreMode(src.name,src.files).then((mode)=>{
if(!mode)return
return setBackupPin("backup.needs_pin",src.path,mode).then((p)=>{
if(!p){setStatus("setBkStatus","Restore cancelled.",false);return}
setStatus("setBkStatus","Restoring...",false)
return bridgeCall("backup.restore",[src.path,mode,p.pin,p.current_pin,p.password]).then((msg)=>setStatus("setBkStatus",msg,false))
})
})
}).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
}
function setVerifyCredentials(path){
return bridgeCall("backup.needs_pin",[path]).then((check)=>{
check=check||{}
const protect=check.protect||(check.encrypted?"pin":"none")
if(protect==="password"||check.needs_password)return setPromptBackupPassword("Backup password","Enter the password this backup was made with to check it.",{}).then((answer)=>answer?{pin:null,password:answer.password}:null)
if(protect==="none"&&!check.needs_pin)return {pin:null,password:null}
const message=check.needs_pin?"This backup was made under a different password. Enter the password that was set when it was made to check it.":"Enter your password to check this encrypted backup."
return setPromptPin("Backup password",message,false).then((pin)=>pin===null?null:{pin,password:null})
})
}
function setBackupVerifyText(result){
result=result||{}
const name=result.name||"The backup"
const problems=result.problems||[]
if(!result.ok)return `${name} has ${problems.length} problem${problems.length===1?"":"s"}: ${problems.join(" ")}`
const files=result.files||0
const parts=[`${files} file${files===1?"":"s"}`,`database ${String(result.database||"missing").replace(/_/g," ")}`,`key file ${result.key_file||"missing"}`,`settings ${result.settings||"missing"}`]
const notes=(result.notes||[]).length?" "+result.notes.join(" "):""
return `${name} checked, no problems found (${parts.join(", ")}).${notes}`
}
function setDoVerifyBackup(){
const selected=Array.from(setState.backupSelected)
const pick=selected.length?Promise.resolve({path:selected[0],name:(setState.backups.find((backup)=>backup.path===selected[0])||{}).name||selected[0]}):bridgeCall("backup.pick_restore")
return pick.then((source)=>{
if(!source)return
return setVerifyCredentials(source.path).then((credentials)=>{
if(!credentials){setStatus("setBkStatus","Check cancelled.",false);return}
setStatus("setBkStatus",`Checking ${source.name}...`,false)
return bridgeCall("backup.verify",[source.path,credentials.pin,credentials.password]).then((result)=>setStatus("setBkStatus",setBackupVerifyText(result),!(result&&result.ok)))
})
}).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
}
function setDoDeleteSelectedBackups(){
const sel=Array.from(setState.backupSelected)
if(sel.length<2)return
appConfirm(`Delete ${sel.length} selected backups?`,{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return
bridgeCall("backup.delete",[sel]).then((res)=>{setStatus("setBkStatus",`Deleted: ${res.ok} | Failed: ${res.bad}`,false);setState.backupSelected.clear();setRefreshBackups()}).catch((err)=>setStatus("setBkStatus",err&&err.message?err.message:"Failed",true))
})
}
function setExtensionApi(){return typeof LoyaExtensions!=="undefined"&&LoyaExtensions&&typeof LoyaExtensions.list==="function"?LoyaExtensions:null}
function setMountExtensionCard(host,spec,section){
const box=document.createElement("div")
box.className="set-box glass-panel set-ext-card"
box.dataset.extension=String(spec.id)
const title=document.createElement("div")
title.className="set-box-title"
title.textContent=String(spec.title||"")
if(spec.title)box.appendChild(title)
const body=document.createElement("div")
body.className="set-ext-body"
box.appendChild(body)
host.appendChild(box)
try{
const cleanup=spec.mount(body,{section})
if(spec.title&&body.querySelector("h1,h2,h3,h4"))title.remove()
if(!body.childNodes.length)box.remove()
return typeof cleanup==="function"?cleanup:null
}catch(error){
body.innerHTML='<p class="set-info">'+setEscapeHtml((spec.title||spec.id)+" could not be loaded.")+"</p>"
if(typeof console!=="undefined")console.warn("Settings card "+spec.id+" failed",error)
return null
}
}
function setMountExtensionCards(){
const api=setExtensionApi()
if(!api)return
if(typeof setState.extensionCleanup==="function")try{setState.extensionCleanup()}catch(_){}
const cleanups=[]
let specs=[]
try{specs=api.list("settings.cards")||[]}catch(_){specs=[]}
document.querySelectorAll(".set-panel[data-tab-panel]").forEach((panel)=>{
const section=panel.dataset.tabPanel
Array.from(panel.children).filter((child)=>child.classList.contains("set-ext-cards")).forEach((child)=>child.remove())
const chosen=specs.filter((spec)=>spec&&spec.id&&spec.section===section&&typeof spec.mount==="function")
if(!chosen.length)return
const host=document.createElement("div")
host.className="set-ext-cards"
host.dataset.section=section
panel.appendChild(host)
chosen.forEach((spec)=>{const cleanup=setMountExtensionCard(host,spec,section);if(cleanup)cleanups.push(cleanup)})
})
setState.extensionCleanup=()=>cleanups.forEach((cleanup)=>{try{cleanup()}catch(_){}})
}
function setFmtWhenIso(s){
if(!s)return "-"
try{return new Date(s).toISOString().slice(0,19).replace("T"," ")}catch(e){return s}
}
function setDaysLeft(expires){
if(!expires)return "-"
try{
const d=new Date(expires)
const now=new Date()
const days=Math.ceil((d-now)/86400000)
if(days<0)return "Expired"
if(days===0)return "Today"
return days+"d"
}catch(e){return "-"}
}
const RB_TYPE_LABELS={note:"Note",command:"Command",target:"Profile",report:"Report",report_finding:"Report finding",report_evidence:"Report evidence",loot:"Loot",note_group:"Note group",tool:"Tool",project:"Project",osint_entity:"OSINT entity"}
function setFilteredRb(){
const q=setState.rbSearch.trim().toLowerCase()
if(!q)return setState.rb
return setState.rb.filter((it)=>(it.label||"").toLowerCase().includes(q)||(it.source||"").toLowerCase().includes(q)||(RB_TYPE_LABELS[it.entity_type]||it.entity_type||"").toLowerCase().includes(q))
}
function setRenderRb(){
const tbody=document.getElementById("setRbTableBody")
tbody.innerHTML=""
setFilteredRb().forEach((it)=>{
const tr=document.createElement("tr")
tr.className=setState.rbSelected.has(it.id)?"selected":""
tr.innerHTML=`<td><input type="checkbox" ${setState.rbSelected.has(it.id)?"checked":""}></td><td>${setEscapeHtml(RB_TYPE_LABELS[it.entity_type]||it.entity_type)}</td><td>${setEscapeHtml(it.label||"-")}</td><td>${setEscapeHtml(it.source||"-")}</td><td>${setEscapeHtml(setFmtWhenIso(it.deleted_at))}</td><td>${setEscapeHtml(setFmtWhenIso(it.expires_at))}</td><td>${setEscapeHtml(setDaysLeft(it.expires_at))}</td>`
tr.querySelector('input[type="checkbox"]').addEventListener("change",(e)=>{
if(e.target.checked)setState.rbSelected.add(it.id)
else setState.rbSelected.delete(it.id)
setRenderRb()
})
tbody.appendChild(tr)
})
setRbSyncSelectAll()
}
function setRbSyncSelectAll(){
const shown=setFilteredRb()
const picked=shown.filter((it)=>setState.rbSelected.has(it.id)).length
const all=shown.length>0&&picked===shown.length
const button=document.getElementById("setRbSelectAllBtn")
const box=document.getElementById("setRbSelectAllBox")
if(button){button.textContent=all?"Clear selection":"Select all";button.disabled=!shown.length}
if(box){box.checked=all;box.indeterminate=picked>0&&!all;box.disabled=!shown.length}
const count=setState.rbSelected.size
const restore=document.getElementById("setRbRestoreBtn")
const remove=document.getElementById("setRbDeleteBtn")
if(restore){restore.textContent=count?"Restore Selected ("+count+")":"Restore Selected";restore.disabled=!count}
if(remove){remove.textContent=count?"Delete Permanently ("+count+")":"Delete Permanently";remove.disabled=!count}
}
function setRbToggleAll(){
const shown=setFilteredRb()
const all=shown.length>0&&shown.every((it)=>setState.rbSelected.has(it.id))
shown.forEach((it)=>{if(all)setState.rbSelected.delete(it.id);else setState.rbSelected.add(it.id)})
setRenderRb()
}
function setRefreshRb(){
return bridgeCall("recycleBin.list",[setState.rbType]).then((rows)=>{
setState.rb=rows
const liveIds=new Set(rows.map((row)=>row.id))
setState.rbSelected=new Set(Array.from(setState.rbSelected).filter((id)=>liveIds.has(id)))
setRenderRb()
setStatus("setRbStatus",rows.length+" item(s) in Recycle Bin.",false)
})
}
function setRefreshRbRetention(){
return bridgeCall("recycleBin.get_retention_days").then((days)=>{
document.getElementById("setRbRetentionInput").value=days
}).catch(()=>{})
}
function setRefreshArchive(){
return bridgeCall("archive.settings").then((cfg)=>{
document.getElementById("setArchSuggest").checked=!!cfg.suggest_enabled
document.getElementById("setArchDays").value=cfg.suggest_days
}).catch(()=>{})
}
function setSaveArchive(){
const enabled=document.getElementById("setArchSuggest").checked
const days=parseInt(document.getElementById("setArchDays").value,10)
bridgeCall("archive.set_settings",[enabled,days]).then((cfg)=>{
document.getElementById("setArchDays").value=cfg.suggest_days
setStatus("setArchStatus",cfg.suggest_enabled?`Suggestions on: items not used for ${cfg.suggest_days} days.`:"Suggestions are off.",false)
}).catch((err)=>setStatus("setArchStatus",err&&err.message?err.message:"Failed",true))
}
function setSaveRbRetention(){
const val=parseInt(document.getElementById("setRbRetentionInput").value,10)
bridgeCall("recycleBin.set_retention_days",[val]).then((days)=>{
document.getElementById("setRbRetentionInput").value=days
setStatus("setRbRetentionStatus",`Retention set to ${days} day(s).`,false)
}).catch((err)=>setStatus("setRbRetentionStatus",err&&err.message?err.message:"Failed",true))
}
function setRbReport(verb,res){
const failed=(res&&res.failed)||[]
const why=failed.slice(0,5).map((f)=>`${f.label||"#"+f.id}: ${f.error}`).join("; ")
setStatus("setRbStatus",`${verb}: ${(res&&res.ok)||0} | Failed: ${failed.length}`+(why?` - ${why}`+(failed.length>5?" ...":""):""),failed.length>0)
}
function setDoRestoreSelectedRb(){
const ids=Array.from(setState.rbSelected)
if(!ids.length)return
appConfirm(`Restore ${ids.length} item(s) from Recycle Bin?`,{okLabel:"Restore"}).then((yes)=>{
if(!yes)return
bridgeCall("recycleBin.restore_many",[ids]).then((res)=>{
setState.rbSelected.clear()
return setRefreshRb().then(()=>setRbReport("Restored",res))
}).catch((err)=>setStatus("setRbStatus",err&&err.message?err.message:"Failed",true))
})
}
function setDoDeleteSelectedRb(){
const ids=Array.from(setState.rbSelected)
if(!ids.length)return
appConfirm(`Permanently delete ${ids.length} Recycle Bin item(s)? This cannot be undone.`,{okLabel:"Delete",danger:true}).then((yes)=>{
if(!yes)return
bridgeCall("recycleBin.delete_many",[ids]).then((res)=>{
setState.rbSelected.clear()
return setRefreshRb().then(()=>setRbReport("Deleted permanently",res))
}).catch((err)=>setStatus("setRbStatus",err&&err.message?err.message:"Failed",true))
})
}
function setDoRestoreAllRb(){
const ids=setFilteredRb().map((it)=>it.id)
if(!ids.length)return
appConfirm(`Restore all ${ids.length} item(s) currently shown from Recycle Bin?`,{okLabel:"Restore All"}).then((yes)=>{
if(!yes)return
bridgeCall("recycleBin.restore_many",[ids]).then((res)=>setRefreshRb().then(()=>setRbReport("Restored all",res))).catch((err)=>setStatus("setRbStatus",err&&err.message?err.message:"Failed",true))
})
}
function setDoPurgeNow(){
bridgeCall("recycleBin.list",[""]).then((all)=>{
const total=(all||[]).length
if(!total){setStatus("setRbStatus","The Recycle Bin is empty.",false);return}
const hidden=total-setFilteredRb().length
return appConfirm(`Permanently delete ALL ${total} item(s) in the Recycle Bin`+(hidden>0?`, including ${hidden} not shown by the current filter`:"")+`? This cannot be undone.`,{okLabel:"Purge All",danger:true}).then((yes)=>{
if(!yes)return
return bridgeCall("recycleBin.purge_all").then((n)=>{setState.rbSelected.clear();return setRefreshRb().then(()=>setStatus("setRbStatus",`Purged: ${n} item(s).`,false))})
})
}).catch((err)=>setStatus("setRbStatus",err&&err.message?err.message:"Failed",true))
}
const SET_IE_ENTITIES={
all:{label:"Export my work (notes, profiles, projects, reports, diagrams...)",formats:null},
target_values:{label:"Elements",formats:["json","csv"],exportFn:"export_target_values",pickFn:"pick_target_values_import",applyFn:"apply_target_values_import"},
targets:{label:"Profiles",formats:["json","csv"],exportFn:"export_targets",pickFn:"pick_targets_import",applyFn:"apply_targets_import",dupActs:["Skip","Merge","Replace","Copy"],dupHelp:"Merge adds the incoming values to your profile. Replace moves your profile to the Recycle Bin and keeps the incoming one. Copy adds the incoming one as a new profile named (imported). Skip keeps yours."},
notes:{label:"Notes",formats:["json","csv","markdown","json_all","csv_zip","db"],importFormats:["json","csv","json_all","csv_zip","db","markdown_folder","cherrytree"],exportFn:"export_notes",pickFn:"pick_notes_import",applyFn:"apply_notes_import"},
commands:{label:"Commands",formats:["json","csv"],exportFn:"export_commands",pickFn:"pick_commands_import",applyFn:"apply_commands_import"},
}
const SET_IE_FORMAT_LABELS={json:"JSON",csv:"CSV",markdown:"Markdown (ZIP)",markdown_folder:"Markdown folder (Obsidian / Joplin)",cherrytree:"CherryTree (.ctd)",json_all:"JSON - all tables (Notes + Commands)",csv_zip:"CSV ZIP - all tables",db:"SQLite database (.db)"}
const SET_IE_PICK_FORMAT={json_all:"json"}
// Dropped or browsed files: which formats each data type accepts for the file's extension ("all" = a full backup ZIP).
const SET_IE_EXT_FORMATS={json:["json","json_all"],csv:["csv"],zip:["csv_zip"],loyawork:[],db:["db"],sqlite:["db"],ctd:["cherrytree"]}
function setIeFileExt(name){const m=/\.([a-z0-9]+)$/i.exec(String(name||""));return m?m[1].toLowerCase():""}
function setIeDropFormats(what,drop){
const ext=setIeFileExt(drop.name)
if(what==="all")return (ext==="zip"||ext==="loyawork")?["all"]:[]
const cfg=SET_IE_ENTITIES[what];if(!cfg||!cfg.formats)return []
const allowed=cfg.importFormats||cfg.formats.filter((f)=>f!=="markdown")
return (SET_IE_EXT_FORMATS[ext]||[]).filter((f)=>allowed.includes(f))
}
function setIeGuessEntity(name){
const n=String(name||"").toLowerCase()
if(/target.?value|param/.test(n))return "target_values"
if(/target/.test(n))return "targets"
if(/command|cmd/.test(n))return "commands"
return "notes"
}
function setIeEntityOptions(drop){
return Object.keys(SET_IE_ENTITIES).filter((k)=>!drop||setIeDropFormats(k,drop).length).map((k)=>`<option value="${k}">${setEscapeHtml(SET_IE_ENTITIES[k].label)}</option>`).join("")
}
// Export my work: content only (notes, commands, Quick Space, targets and profiles, reports, diagrams), never secrets or
// machine state. Run history is on by default (its run variables are stripped); settings and AI chats are opt-in.
const SET_IE_KIND_LABELS={notes:"Notes",note_versions:"Note versions",attachments:"Attachments",commands:"Commands",command_notes:"Command notes",quick_space:"Quick Space items",target_profiles:"Workspaces",targets:"Profiles",target_values:"Element values",reports:"Reports",report_templates:"Report templates",findings_library:"Findings library",evidence:"Evidence",chains:"Chains / diagrams",chain_runs:"Chain runs",chain_files:"Chain files",tag_colors:"Tag colours",tags:"Tags",notes_meta:"Notes layout",note_templates:"Note templates",command_versions:"Command versions",projects:"Projects",quick_run:"Quick Run favourites",saved_searches:"Saved searches",settings:"Settings",ai_chats:"AI chats"}
function setIeAllOptsHtml(){
return `<div class="set-ie-field set-ie-all-opts hidden" id="setIeExpAllOpts"><p class="set-info">Only your work goes in the file. API keys, password data, CLI connection tokens, the audit log, logs and other machine state never do.</p><label class="set-check"><input type="checkbox" id="setIeExpRunHistory" checked><span>Include chain run history (run variables are removed)</span></label><label class="set-check"><input type="checkbox" id="setIeExpSettings"><span>Include settings (theme, appearance, AI Roles, CVE options; no keys)</span></label><label class="set-check"><input type="checkbox" id="setIeExpAiChats"><span>Include AI chats (they can hold pasted secrets)</span></label><label class="set-check"><input type="checkbox" id="setIeExpOsintPersonal"><span>Include OSINT personal data (employees, social accounts, identities, breaches). Anyone who opens the file can read these names, emails and handles, so keep it off unless the copy stays with you</span></label><label class="set-check"><input type="checkbox" id="setIeExpProtect"><span>Protect the export with a password</span></label><div class="set-ie-pw hidden" id="setIeExpPwWrap"><div class="set-popover-field"><label>Password</label><input type="password" id="setIeExpPw1" autocomplete="new-password"></div><div class="set-popover-field"><label>Confirm password</label><input type="password" id="setIeExpPw2" autocomplete="new-password"></div><div class="set-info" id="setIeExpPwHint"></div></div></div>`
}
// The export options from the dialog, checked; {error} when the password entries are not usable.
function setIeExportAllOpts(root,minLen){
const q=(id)=>root.querySelector("#"+id)
const opts={include_run_history:!!q("setIeExpRunHistory").checked,include_settings:!!q("setIeExpSettings").checked,include_ai_chats:!!q("setIeExpAiChats").checked,include_osint_personal:!!q("setIeExpOsintPersonal").checked,password:null}
if(q("setIeExpProtect").checked){
const p1=q("setIeExpPw1").value,p2=q("setIeExpPw2").value
minLen=minLen|0||8
if(!p1)return {error:"Enter a password, or untick Protect the export with a password."}
if(p1.length<minLen)return {error:`Use at least ${minLen} characters.`}
if(p1!==p2)return {error:"The two passwords do not match."}
opts.password=p1;opts.confirm=p2
}
return opts
}
function setIeDoExportAll(root,statusEl){
bridgeCall("importExport.export_all_info").catch(()=>({})).then((info)=>{
info=info||{}
const opts=setIeExportAllOpts(root,info.min_len)
if(opts.error){statusEl.textContent=opts.error;statusEl.classList.add("error");return}
// Encryption at rest on and no password: the file would be readable by anyone, so the PIN is typed again (and audited).
const pinStep=(!opts.password&&info.at_rest)?setPromptPin("Unprotected export",(info.warning||"This export is not encrypted.")+" Enter your password to continue, or cancel and tick Protect the export with a password.",false):Promise.resolve("")
return pinStep.then((pin)=>{
if(pin===null){statusEl.textContent="Cancelled.";return}
if(pin)opts.pin=pin
return bridgeCall("importExport.export_all",[opts]).then((res)=>{
if(!res){statusEl.textContent="Cancelled.";return}
const n=Object.values(res.counts||{}).reduce((a,b)=>a+(b|0),0)
statusEl.textContent=`Created: ${res.name} (${n} item(s)${res.protected?", password protected":", NOT encrypted"})`
})
})
}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
}
// Import my work: password if the file is protected, then a preview (counts per kind, clashes), then Merge or Replace content.
function setIeImportPreviewHtml(pv){
const counts=pv.counts||{},clashes=pv.clashes||{}
const rows=Object.keys(counts).filter((k)=>counts[k]).map((k)=>{const c=(clashes[k]||[]).length;return `<tr><td>${setEscapeHtml(SET_IE_KIND_LABELS[k]||k)}</td><td>${counts[k]|0}</td><td>${c?c+" already here":""}</td></tr>`}).join("")
const nClash=Object.values(clashes).reduce((a,b)=>a+((b||[]).length),0)
return `<div class="set-popover-title">Import my work</div><p class="set-info">${pv.format==="legacy"?"Old full-data export: only your work is read from it; keys, tokens, logs and machine files in it are ignored.":"LOYA work export"}${pv.app_version?" from LOYA NG "+setEscapeHtml(pv.app_version):""}.</p><div class="set-table-wrap"><table class="set-table" id="setIeImpPreview"><thead><tr><th>Item</th><th>In file</th><th>Clashes</th></tr></thead><tbody>${rows||'<tr><td colspan="3">Nothing to import.</td></tr>'}</tbody></table></div>${(pv.ignored||[]).length?`<p class="set-info">Ignored ${pv.ignored.length} secret or machine file(s).</p>`:""}<div class="set-ie-field"><label class="set-check"><input type="radio" name="setIeImpMode" value="merge" checked><span>Merge: add what is missing</span></label><label class="set-check"><input type="radio" name="setIeImpMode" value="replace"><span>Replace my content with the file's</span></label></div>${nClash?`<div class="set-ie-field" id="setIeImpClashWrap"><div class="set-info">${nClash} item(s) have the same name as one here:</div><label class="set-check"><input type="radio" name="setIeImpClash" value="rename" checked><span>Import as a copy (adds "(imported)")</span></label><label class="set-check"><input type="radio" name="setIeImpClash" value="skip"><span>Skip it, keep mine</span></label></div>`:""}${pv.has_settings?'<label class="set-check"><input type="checkbox" id="setIeImpApplySettings"><span>Apply the settings in this file</span></label>':""}<p class="set-info">Imported chains must be reviewed again before they run. Your keys, password, tokens and settings stay as they are${pv.has_settings?" unless you tick Apply settings":""}.</p><div class="set-popover-actions"><button type="button" id="setIeImpPvCancel">Cancel</button><button type="button" class="set-popover-confirm" id="setIeImpPvOk">Import</button></div>`
}
function setIeChooseImportAll(pv){
return new Promise((resolve)=>{
const pop=setOpenPopover(460)
pop.innerHTML=setIeImportPreviewHtml(pv)
const val=(name,def)=>{const r=pop.querySelector(`input[name="${name}"]:checked`);return r?r.value:def}
pop.querySelector("#setIeImpPvCancel").addEventListener("click",()=>{setClosePopover();resolve(null)})
pop.querySelector("#setIeImpPvOk").addEventListener("click",()=>{
const ap=pop.querySelector("#setIeImpApplySettings")
const opts={mode:val("setIeImpMode","merge"),clash:val("setIeImpClash","rename"),apply_settings:!!(ap&&ap.checked)}
setClosePopover();resolve(opts)
})
})
}
function setIeDoImportAll(drop,statusEl){
bridgeCall("importExport.pick_import_all",drop?[drop.path]:[]).then((src)=>{
if(!src)return
const pw=src.protected?setPromptBackupPassword("Export password","This export is protected with a password. Enter it to continue.",{}).then((p)=>p?p.password:null):Promise.resolve("")
return pw.then((password)=>{
if(password===null){statusEl.textContent="Import cancelled.";return}
statusEl.textContent="Reading..."
return bridgeCall("importExport.preview_import_all",[src.path,password||null,null]).then((pv)=>{
statusEl.textContent=""
return setIeChooseImportAll(pv||{}).then((opts)=>{
if(!opts){statusEl.textContent="Import cancelled.";return}
const sure=opts.mode==="replace"?appConfirm("Replace your notes, commands, profiles, projects, reports and diagrams with the file's content? Your keys, password and settings stay.",{okLabel:"Replace",danger:true}):Promise.resolve(true)
return sure.then((yes)=>{
if(!yes){statusEl.textContent="Import cancelled.";return}
opts.password=password||null
statusEl.textContent="Working..."
return bridgeCall("importExport.apply_import_all",[src.path,opts]).then((res)=>{statusEl.textContent=(res&&res.message)||"Import done."})
})
})
})
})
}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
}
function setOpenExportModal(){
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
el.innerHTML=`<div class="set-ie-modal-title">Export Data</div><div class="set-ie-field"><label>What to export</label><select id="setIeExpWhat" class="set-select">${setIeEntityOptions()}</select></div><div class="set-ie-field" id="setIeExpFormatWrap"><label>Format</label><select id="setIeExpFormat" class="set-select"></select></div>${setIeAllOptsHtml()}<div class="set-status" id="setIeExpStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setIeExpCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setIeExpConfirm">Export</button></div>`
openModal(el)
function refreshFormats(){
const cfg=SET_IE_ENTITIES[document.getElementById("setIeExpWhat").value]
const wrap=document.getElementById("setIeExpFormatWrap")
document.getElementById("setIeExpAllOpts").classList.toggle("hidden",!!cfg.formats)
if(!cfg.formats){wrap.classList.add("hidden");return}
wrap.classList.remove("hidden")
document.getElementById("setIeExpFormat").innerHTML=cfg.formats.map((f)=>`<option value="${f}">${SET_IE_FORMAT_LABELS[f]}</option>`).join("")
}
document.getElementById("setIeExpWhat").addEventListener("change",refreshFormats)
document.getElementById("setIeExpProtect").addEventListener("change",(e)=>document.getElementById("setIeExpPwWrap").classList.toggle("hidden",!e.target.checked))
document.getElementById("setIeExpPw1").addEventListener("input",(e)=>{const v=e.target.value;document.getElementById("setIeExpPwHint").textContent=v?"Strength: "+setPwStrength(v).label:""})
refreshFormats()
document.getElementById("setIeExpCancel").addEventListener("click",closeModal)
document.getElementById("setIeExpConfirm").addEventListener("click",()=>{
const what=document.getElementById("setIeExpWhat").value
const statusEl=document.getElementById("setIeExpStatus")
statusEl.classList.remove("error")
statusEl.textContent="Working..."
if(what==="all"){setIeDoExportAll(el,statusEl);return}
const fmt=document.getElementById("setIeExpFormat").value
// Encryption at rest on: a full plain copy (SQLite DB) is written only after the PIN is typed again, with an explicit warning.
bridgeCall("importExport.export_needs_pin",[what,fmt]).then((chk)=>{
if(!chk||!chk.needs_pin)return [fmt]
return setPromptPin("Unencrypted export",chk.warning+" Enter your password to continue.",false).then((pin)=>pin===null?null:[fmt,pin])
}).then((args)=>{
if(!args){statusEl.textContent="Cancelled.";return}
return bridgeCall(`importExport.${SET_IE_ENTITIES[what].exportFn}`,args).then((path)=>{statusEl.textContent=path?(args.length>1?"Exported (NOT encrypted) to ":"Exported to ")+path:"Cancelled."})
}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
function setOpenReportModal(){
const el=document.createElement("div")
el.className="set-ie-modal set-report-modal glass-panel"
el.innerHTML=`<div class="set-ie-modal-title">Build Report</div>
<div class="set-ie-field">
<label>Notes to include</label>
<div class="set-report-picker-actions"><button type="button" id="setReportSelectAll">Select all</button><button type="button" id="setReportSelectNone">Select none</button></div>
<div class="set-report-notelist" id="setReportNoteList"><div class="set-status">Loading...</div></div>
</div>
<div class="set-ie-field"><label>Report title</label><input type="text" id="setReportTitle" class="set-input" placeholder="LOYA NG Report"></div>
<div class="set-ie-field"><label>Format</label><select id="setReportFormat" class="set-select"><option value="markdown">Markdown</option><option value="html">HTML</option><option value="pdf">PDF</option><option value="docx">Word Document (DOCX)</option></select></div>
<div class="set-report-branding hidden" id="setReportBrandingWrap">
<div class="set-ie-field"><label>Client name (optional)</label><input type="text" id="setReportClient" class="set-input" placeholder="Client name"></div>
<div class="set-ie-field"><label>Date (optional)</label><input type="text" id="setReportDate" class="set-input" placeholder="2026-08-01"></div>
<div class="set-ie-field"><label>Logo (optional)</label><div class="set-report-logo-row"><button type="button" class="set-btn" id="setReportLogoBtn">Choose Logo...</button><span id="setReportLogoName">No logo selected</span></div><input type="file" id="setReportLogoInput" accept="image/*" class="hidden"></div>
</div>
<div class="set-status" id="setReportStatus"></div>
<div class="set-ie-modal-actions"><button type="button" id="setReportCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setReportBuild">Build Report</button></div>`
openModal(el)
let logoDataUrl=""
bridgeCall("notes.list").then((notes)=>{
const list=el.querySelector("#setReportNoteList")
if(!notes||!notes.length){list.innerHTML='<div class="set-status">No notes yet.</div>';return}
list.innerHTML=notes.map((n)=>`<label class="set-report-note-row"><input type="checkbox" class="setReportNoteCk" value="${n.id}"><span class="set-report-note-name">${setEscapeHtml(n.note_name)}</span><span class="set-report-note-group">${setEscapeHtml(n.group_name||"Ungrouped")}</span></label>`).join("")
}).catch(()=>{el.querySelector("#setReportNoteList").innerHTML='<div class="set-status error">Failed to load notes.</div>'})
el.querySelector("#setReportSelectAll").addEventListener("click",()=>{el.querySelectorAll(".setReportNoteCk").forEach((c)=>{c.checked=true})})
el.querySelector("#setReportSelectNone").addEventListener("click",()=>{el.querySelectorAll(".setReportNoteCk").forEach((c)=>{c.checked=false})})
const formatSelect=el.querySelector("#setReportFormat")
const brandingWrap=el.querySelector("#setReportBrandingWrap")
formatSelect.addEventListener("change",()=>{brandingWrap.classList.toggle("hidden",formatSelect.value!=="docx")})
el.querySelector("#setReportLogoBtn").addEventListener("click",()=>el.querySelector("#setReportLogoInput").click())
el.querySelector("#setReportLogoInput").addEventListener("change",(e)=>{
const file=e.target.files[0]
if(!file)return
const reader=new FileReader()
reader.onload=()=>{logoDataUrl=reader.result;el.querySelector("#setReportLogoName").textContent=file.name}
reader.readAsDataURL(file)
})
el.querySelector("#setReportCancel").addEventListener("click",closeModal)
el.querySelector("#setReportBuild").addEventListener("click",()=>{
const ids=Array.from(el.querySelectorAll(".setReportNoteCk:checked")).map((c)=>parseInt(c.value,10))
const statusEl=el.querySelector("#setReportStatus")
statusEl.classList.remove("error")
if(!ids.length){statusEl.textContent="Select at least one note.";statusEl.classList.add("error");return}
const fmt=formatSelect.value
const branding={title:el.querySelector("#setReportTitle").value.trim(),client_name:el.querySelector("#setReportClient").value.trim(),date:el.querySelector("#setReportDate").value.trim(),logo_b64:logoDataUrl}
statusEl.textContent="Working..."
bridgeCall("importExport.build_report",[ids,fmt,branding]).then((path)=>{statusEl.textContent=path?"Report saved to "+path:"Cancelled."}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
function setOpenStatsModal(){
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
el.innerHTML=`<div class="set-ie-modal-title">Report Statistics</div><div class="set-ie-field"><label>Format</label><select id="setStatsFormat" class="set-select"><option value="json">JSON</option><option value="html">HTML</option><option value="pdf">PDF</option><option value="png">PNG</option></select></div><div class="set-status" id="setStatsStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setStatsCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setStatsExport">Export</button></div>`
openModal(el)
el.querySelector("#setStatsCancel").addEventListener("click",closeModal)
el.querySelector("#setStatsExport").addEventListener("click",()=>{
const fmt=el.querySelector("#setStatsFormat").value
const statusEl=el.querySelector("#setStatsStatus")
statusEl.classList.remove("error")
statusEl.textContent="Working..."
if(fmt==="png"){
bridgeCall("dashboard.stats").then((stats)=>bridgeCall("importExport.export_stats_png",[setRenderStatsCanvas(stats)])).then((path)=>{statusEl.textContent=path?"Exported to "+path:"Cancelled."}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
return
}
bridgeCall("importExport.export_stats_report",[fmt]).then((path)=>{statusEl.textContent=path?"Exported to "+path:"Cancelled."}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
const SET_STATS_BAR_PALETTE=["#3b82f6","#8ab5ff","#8cecff","#5eead4","#a78bfa","#f472b6"]
function setFmtBytes(n){
const units=["B","KB","MB","GB"]
let v=n||0,i=0
while(v>=1024&&i<units.length-1){v/=1024;i++}
return i>0?v.toFixed(1)+" "+units[i]:Math.round(v)+" "+units[i]
}
function setRoundRect(ctx,x,y,w,h,r){
ctx.beginPath()
ctx.moveTo(x+r,y)
ctx.arcTo(x+w,y,x+w,y+h,r)
ctx.arcTo(x+w,y+h,x,y+h,r)
ctx.arcTo(x,y+h,x,y,r)
ctx.arcTo(x,y,x+w,y,r)
ctx.closePath()
}
function setTruncText(ctx,text,maxW){
if(ctx.measureText(text).width<=maxW)return text
let t=text
while(t.length>1&&ctx.measureText(t+"...").width>maxW)t=t.slice(0,-1)
return t+"..."
}
function setRenderStatsCanvas(stats){
const W=900
const groups=stats.notes_by_group||{}
const groupEntries=Object.entries(groups).sort((a,b)=>b[1]-a[1])
const backup=stats.backup_status||{}
const activity=stats.time_since_activity||{}
const engagement=stats.active_engagement||{}
const update=stats.update_status||{}
const backupVal=backup.latest_days_ago==null?"Never":(backup.latest_days_ago===0?"Today":backup.latest_days_ago+"d ago")
const cards=[
["Notes",String(stats.notes_count||0),"total notes"],
["Commands",String(stats.commands_count||0),(stats.commands_standalone||0)+" standalone / "+(stats.commands_linked||0)+" linked"],
["Profiles",String(stats.targets_count||0),"saved profiles"],
["Recycle Bin",String(stats.recycle_bin_count||0),"items"],
["Storage Usage",setFmtBytes(stats.storage_usage_bytes||0),"database size"],
["App Version","v"+(stats.app_version||"?"),"installed version"],
["Last Backup",backupVal,(backup.count||0)+" backups"],
["Last Activity",activity.label||"-",activity.what||""],
["Active Workspace",engagement.name||"Default",(engagement.targets_count||0)+" profiles"],
["Update Status",update.label||"-",update.sub||""],
]
const cols=3,cardH=90,cardGap=14
const cardW=(W-64-cardGap*(cols-1))/cols
const cardRows=Math.ceil(cards.length/cols)
const groupRowH=26
const groupsH=groupEntries.length?(60+groupEntries.length*groupRowH+20):0
const H=110+cardRows*(cardH+cardGap)+groupsH+40
const canvas=document.createElement("canvas")
canvas.width=W;canvas.height=H
const ctx=canvas.getContext("2d")
ctx.fillStyle="#0d1117"
ctx.fillRect(0,0,W,H)
ctx.fillStyle="#ffffff"
ctx.font="700 26px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText("LOYA NG - Report Statistics",32,52)
ctx.fillStyle="#9fb3c8"
ctx.font="12px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText("Generated "+new Date().toISOString().slice(0,16).replace("T"," ")+" UTC",32,74)
const gridY=100
cards.forEach((c,i)=>{
const col=i%cols,row=Math.floor(i/cols)
const x=32+col*(cardW+cardGap)
const cy=gridY+row*(cardH+cardGap)
ctx.fillStyle="#141b24"
setRoundRect(ctx,x,cy,cardW,cardH,10);ctx.fill()
ctx.strokeStyle="#263446";ctx.lineWidth=1
setRoundRect(ctx,x,cy,cardW,cardH,10);ctx.stroke()
ctx.fillStyle="#ffffff"
ctx.font="700 22px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText(setTruncText(ctx,c[1],cardW-32),x+16,cy+38)
ctx.fillStyle="#9fb3c8"
ctx.font="11px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText(c[0],x+16,cy+58)
ctx.fillStyle="#8ab5ff"
ctx.fillText(setTruncText(ctx,c[2],cardW-32),x+16,cy+76)
})
let y=gridY+cardRows*(cardH+cardGap)+10
if(groupEntries.length){
ctx.fillStyle="#141b24"
setRoundRect(ctx,32,y,W-64,groupsH-10,10);ctx.fill()
ctx.strokeStyle="#263446";ctx.lineWidth=1
setRoundRect(ctx,32,y,W-64,groupsH-10,10);ctx.stroke()
ctx.fillStyle="#ffffff"
ctx.font="700 15px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText("Notes by Group",52,y+28)
const total=groupEntries.reduce((s,g)=>s+g[1],0)||1
const barX=52+150,barMaxW=W-64-40-150-40
groupEntries.forEach((g,i)=>{
const ry=y+50+i*groupRowH
ctx.fillStyle="#9fb3c8"
ctx.font="12px \"Segoe UI\",system-ui,Cantarell,\"Noto Sans\",Arial,sans-serif"
ctx.fillText(setTruncText(ctx,g[0],140),52,ry+5)
ctx.fillStyle="#08111d"
ctx.fillRect(barX,ry-6,barMaxW,8)
const w=Math.max(2,Math.round(barMaxW*g[1]/total))
ctx.fillStyle=SET_STATS_BAR_PALETTE[i%SET_STATS_BAR_PALETTE.length]
ctx.fillRect(barX,ry-6,w,8)
ctx.fillStyle="#e8eef7"
ctx.textAlign="right"
ctx.fillText(String(g[1]),W-32,ry+5)
ctx.textAlign="left"
})
}
return canvas.toDataURL("image/png")
}
function setOpenImportModal(){
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
openModal(el)
setRenderImportPickStep(el)
}
// Import by drag-and-drop or click-to-browse: the page reads the file and stages a copy through the bridge (no real path is exposed
// to the page on either WebView2 or WebKitGTK), then the normal import dialog continues from that copy.
const SET_IE_UPLOAD_MAX=100*1024*1024
function setIeReadB64(file){return new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>{const s=String(r.result||"");res(s.slice(s.indexOf(",")+1))};r.onerror=()=>rej(new Error("Could not read the file."));r.readAsDataURL(file)})}
function setIeImportFile(file){
const st=document.getElementById("setIeDropStatus")
const say=(t,err)=>{if(st){st.textContent=t;st.classList.toggle("error",!!err)}}
if(!file)return
const ext=setIeFileExt(file.name)
if(!SET_IE_EXT_FORMATS[ext]){say(`"${file.name}" is not an importable file. Use JSON, CSV, ZIP, SQLite DB or CherryTree (.ctd).`,true);return}
if(file.size>SET_IE_UPLOAD_MAX){say("That file is larger than 100 MB.",true);return}
say("Reading "+file.name+"...")
return setIeReadB64(file).then((b64)=>bridgeCall("importExport.stage_upload",[file.name,b64])).then((up)=>((ext==="zip"||ext==="loyawork")?bridgeCall("importExport.sniff_upload",[up.path]).catch(()=>({})):setIeSniffReport(up,file,ext)).then((sn)=>{
say("")
if(sn&&sn.report)return
const drop={path:up.path,name:file.name,guess:(sn&&sn.what)||setIeGuessEntity(file.name),format:(sn&&sn.format)||""}
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
openModal(el)
setRenderImportPickStep(el,drop)
})).catch((err)=>say(err&&err.message?err.message:"Import failed",true))
}
// A report, template or findings-library JSON belongs to the Reporting importer, which has its own confirmation step.
function setIeSniffReport(up,file,ext){
if(ext!=="json"||!window.ReportExport||typeof ReportExport.tryStaged!=="function")return Promise.resolve({})
return ReportExport.tryStaged(up.path,file.name).then((taken)=>({report:!!taken}))
}
// Reports box: the dialogs and the defaults form live in the Reporting module (UI/js/pages/reporting_export.js).
const SET_IE_PAGE_TOOLS=[
{id:"setIePfExportBtn",page:"targets",tab:"profiles",refresh:"profilesRefresh",fn:"profilesOpenExport",args:[[]]},
{id:"setIePfImportBtn",page:"targets",tab:"profiles",refresh:"",fn:"profilesOpenImport",args:[]},
{id:"setIePjOpenBtn",page:"projects",tab:"",refresh:"",fn:"",args:[]},
{id:"setIePjImportBtn",page:"projects",tab:"",refresh:"",fn:"projectsTransferOpenImport",args:[]},
{id:"setIeTlExportBtn",page:"tools",tab:"",refresh:"",fn:"toolsExportLibrary",args:[]},
{id:"setIeTlImportBtn",page:"tools",tab:"",refresh:"",fn:"toolsOpenImport",args:[]}
]
function setIeRunPageTool(entry,scope){
const host=scope||window
setStatus("setIePageIoStatus","",false)
return Promise.resolve(goToPage(entry.page)).then(()=>{
if(entry.tab&&typeof host.tgtSwitchTab==="function")host.tgtSwitchTab(entry.tab)
return entry.refresh&&typeof host[entry.refresh]==="function"?host[entry.refresh]():null
}).then(()=>{
if(!entry.fn)return null
if(typeof host[entry.fn]!=="function")throw new Error("That page is not ready yet, try again")
return host[entry.fn].apply(null,entry.args)
}).catch((err)=>setStatus("setIePageIoStatus",err&&err.message?err.message:"Failed",true))
}
function setIeWirePageTools(){
SET_IE_PAGE_TOOLS.forEach((entry)=>{
const button=document.getElementById(entry.id)
if(button&&!button.dataset.wired){button.dataset.wired="1";button.addEventListener("click",()=>setIeRunPageTool(entry))}
})
}
function setIeWireReports(){
const box=document.getElementById("setIeRptDefaults")
if(!box||box.dataset.wired)return
box.dataset.wired="1"
const RX=window.ReportExport||{}
const exp=(method,args)=>{
setStatus("setIeRptStatus","Working...",false)
bridgeCall("reportsIO."+method,args).then((path)=>setStatus("setIeRptStatus",path?"Exported to "+path:"Cancelled.",false)).catch((err)=>setStatus("setIeRptStatus",err&&err.message?err.message:"Failed",true))
}
document.getElementById("setIeOpenReportingBtn").addEventListener("click",()=>goToPage("reporting"))
document.getElementById("setIeRptExportAllBtn").addEventListener("click",()=>exp("export_many",[[],"json"]))
document.getElementById("setIeRptExportTplBtn").addEventListener("click",()=>exp("export_templates",[[]]))
document.getElementById("setIeRptExportLibBtn").addEventListener("click",()=>exp("export_library",[]))
document.getElementById("setIeRptImportBtn").addEventListener("click",()=>{
if(typeof RX.openImport!=="function"){setStatus("setIeRptStatus","Report import is not available in this build.",true);return}
setStatus("setIeRptStatus","",false)
RX.openImport({})
})
const mount=()=>{if(typeof RX.mountDefaults==="function")RX.mountDefaults(box)}
const tab=document.querySelector('.set-tab[data-tab="importexport"]')
if(tab)tab.addEventListener("click",mount)
mount()
}
function setIeWireDropZone(){
const zone=document.getElementById("setIeDrop"),input=document.getElementById("setIeDropInput")
if(!zone||!input||zone.dataset.wired)return
zone.dataset.wired="1"
const browse=()=>{input.value="";input.click()}
zone.addEventListener("click",(e)=>{if(e.target.closest("#setIeOpenImportBtn"))return;browse()})
zone.addEventListener("keydown",(e)=>{if(e.target!==zone)return;if(e.key==="Enter"||e.key===" "){e.preventDefault();browse()}})
input.addEventListener("change",()=>{if(input.files&&input.files[0])setIeImportFile(input.files[0])})
let depth=0
zone.addEventListener("dragenter",(e)=>{e.preventDefault();depth++;zone.classList.add("drag-over")})
zone.addEventListener("dragover",(e)=>{e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect="copy"})
zone.addEventListener("dragleave",()=>{depth=Math.max(0,depth-1);if(!depth)zone.classList.remove("drag-over")})
zone.addEventListener("drop",(e)=>{
e.preventDefault();depth=0;zone.classList.remove("drag-over")
loyaDroppedFiles(e).then((files)=>{
if(!files.length)return
setIeImportFile(files[0])
if(files.length>1)showToast("Importing the first file only. Drop one file at a time.","info")
}).catch((err)=>showToast(err&&err.message?err.message:"Could not read the dropped file.","error"))
})
}
function setRenderImportPickStep(el,drop){
el.innerHTML=`<div class="set-ie-modal-title">${drop?"Import "+setEscapeHtml(drop.name):"Import Data"}</div><div class="set-ie-field"><label>What to import</label><select id="setIeImpWhat" class="set-select">${setIeEntityOptions(drop)}</select></div><div class="set-ie-field" id="setIeImpFormatWrap"><label>Format</label><select id="setIeImpFormat" class="set-select"></select></div><div class="set-status" id="setIeImpStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setIeImpCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setIeImpConfirm">Choose File...</button></div>`
function refreshConfirmLabel(){
const fmt=document.getElementById("setIeImpFormat").value
document.getElementById("setIeImpConfirm").textContent=drop?"Import":fmt==="markdown_folder"?"Choose Folder...":"Choose File..."
}
function refresh(){
const what=document.getElementById("setIeImpWhat").value
const cfg=SET_IE_ENTITIES[what]
document.getElementById("setIeImpFormatWrap").classList.toggle("hidden",what==="all")
if(cfg.formats)document.getElementById("setIeImpFormat").innerHTML=(drop?setIeDropFormats(what,drop):(cfg.importFormats||cfg.formats.filter((f)=>f!=="markdown"))).map((f)=>`<option value="${f}">${SET_IE_FORMAT_LABELS[f]}</option>`).join("")
refreshConfirmLabel()
}
document.getElementById("setIeImpFormat").addEventListener("change",refreshConfirmLabel)
document.getElementById("setIeImpWhat").addEventListener("change",refresh)
if(drop&&drop.guess&&[...document.getElementById("setIeImpWhat").options].some((o)=>o.value===drop.guess))document.getElementById("setIeImpWhat").value=drop.guess
refresh()
if(drop&&drop.format&&[...document.getElementById("setIeImpFormat").options].some((o)=>o.value===drop.format))document.getElementById("setIeImpFormat").value=drop.format
document.getElementById("setIeImpCancel").addEventListener("click",closeModal)
document.getElementById("setIeImpConfirm").addEventListener("click",()=>{
const what=document.getElementById("setIeImpWhat").value
const statusEl=document.getElementById("setIeImpStatus")
statusEl.classList.remove("error")
if(what==="all"){setIeDoImportAll(drop,statusEl);return}
const fmt=SET_IE_PICK_FORMAT[document.getElementById("setIeImpFormat").value]||document.getElementById("setIeImpFormat").value
const cfg=SET_IE_ENTITIES[what]
bridgeCall(`importExport.${cfg.pickFn}`,drop?[fmt,drop.path]:[fmt]).then((res)=>{
if(!res)return
setRenderImportConfirmStep(el,cfg,fmt,res,drop)
}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
const SET_IE_DUP_ACTS=["Skip","Replace","Overwrite"]
const SET_IE_DUP_HELP="Replace updates the existing item in place. Overwrite moves the existing item to the Recycle Bin and adds the incoming one as new."
const SET_IE_TABLE_LABELS={Notes:"Note",CommandsNotes:"Command"}
function setIeDupActs(cfg){
return cfg&&Array.isArray(cfg.dupActs)&&cfg.dupActs.length?cfg.dupActs:SET_IE_DUP_ACTS
}
function setIeResultText(r){
const optional=[["Merged","merged"],["Copied","copied"],["Overwritten","overwritten"]].filter(([,key])=>r[key]|0).map(([label,key])=>` ${label}:${r[key]|0}`).join("")
return `Added:${r.added|0} Replaced:${r.replaced|0}${optional} Skipped:${r.skipped|0} Failed:${r.bad|0}`+(r.invalid?` | Invalid or repeated rows ignored:${r.invalid|0}`:"")
}
function setRenderImportConfirmStep(el,cfg,fmt,res,drop){
const plan=res.plan||{}
const dups=plan.dups||[]
const actions=setIeDupActs(cfg)
const newCount=(plan.new||[]).length+(plan.new_commands||[]).length
const items=dups.map((d,i)=>{
const kind=SET_IE_TABLE_LABELS[d.table]||""
const detail=JSON.stringify(d.incoming||{})
return `<div class="set-dup-item" data-idx="${i}"><div class="set-dup-item-key">${kind?`<span class="set-dup-kind">${setEscapeHtml(kind)}</span> `:""}${setEscapeHtml(d.key||d.existing_key||"")}</div><div class="set-dup-item-detail">Incoming: ${setEscapeHtml(detail.length>400?detail.slice(0,400)+"...":detail)}</div><div class="set-dup-actions">${actions.map((a)=>`<button type="button" data-act="${a}"${a==="Skip"?' class="active"':""}>${a}</button>`).join("")}</div></div>`
}).join("")
const applyAll=dups.length>1?`<div class="set-ie-field set-dup-all"><label>Apply to all ${dups.length} conflicts</label><select id="setIeDupAll" class="set-select"><option value="">Choose per item</option>${actions.map((a)=>`<option value="${a}">${a} all</option>`).join("")}</select></div>`:""
const invalid=plan.invalid?`<p class="set-info">${plan.invalid|0} invalid or repeated row(s) in the file will be ignored.</p>`:""
el.innerHTML=`<button type="button" class="set-ie-back" id="setIeImpBack">&larr; Back</button><div class="set-ie-modal-title">${setEscapeHtml(cfg.label)} - ${dups.length} conflict(s), ${newCount} new</div>${invalid}<p class="set-info">${setEscapeHtml(cfg.dupHelp||SET_IE_DUP_HELP)}</p>${applyAll}<div class="set-dup-list">${items||'<p class="set-info">No conflicts - everything will be added.</p>'}</div><div class="set-status" id="setIeImpStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setIeImpCancel2">Cancel</button><button type="button" class="set-ie-confirm" id="setIeImpApply">Apply</button></div>`
const decisions={}
dups.forEach((_,i)=>{decisions[i]="Skip"})
function setDecision(itemEl,act){
decisions[parseInt(itemEl.dataset.idx,10)]=act
itemEl.querySelectorAll("button[data-act]").forEach((b)=>b.classList.toggle("active",b.dataset.act===act))
}
el.querySelectorAll(".set-dup-item").forEach((itemEl)=>{
itemEl.querySelectorAll("button[data-act]").forEach((btn)=>{
btn.addEventListener("click",()=>{
setDecision(itemEl,btn.dataset.act)
const all=el.querySelector("#setIeDupAll")
if(all)all.value=""
})
})
})
const allSel=el.querySelector("#setIeDupAll")
if(allSel)allSel.addEventListener("change",()=>{if(allSel.value)el.querySelectorAll(".set-dup-item").forEach((itemEl)=>setDecision(itemEl,allSel.value))})
el.querySelector("#setIeImpBack").addEventListener("click",()=>setRenderImportPickStep(el,drop))
el.querySelector("#setIeImpCancel2").addEventListener("click",closeModal)
const applyBtn=el.querySelector("#setIeImpApply")
applyBtn.addEventListener("click",()=>{
if(applyBtn.dataset.done){closeModal();return}
const statusEl=el.querySelector("#setIeImpStatus")
statusEl.classList.remove("error")
statusEl.textContent="Applying..."
applyBtn.disabled=true
bridgeCall(`importExport.${cfg.applyFn}`,[res.path,fmt,decisions]).then((r)=>{
statusEl.textContent=setIeResultText(r||{})
statusEl.classList.toggle("error",!!(r&&r.bad))
applyBtn.textContent="Done"
applyBtn.dataset.done="1"
applyBtn.disabled=false
}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error");applyBtn.disabled=false})
})
}
const SET_TPL_ENTITIES={
notes:{label:"Notes",formats:["json"]},
commands:{label:"Commands",formats:["json"]},
target_values:{label:"Elements",formats:["json","csv"]},
targets:{label:"Profiles",formats:["json","csv"]},
all:{label:"All (ZIP bundle)",formats:null},
}
const SET_TPL_FORMAT_LABELS={md:"Markdown",json:"JSON",csv:"CSV"}
function setTplEntityOptions(){
return Object.keys(SET_TPL_ENTITIES).map((k)=>`<option value="${k}">${setEscapeHtml(SET_TPL_ENTITIES[k].label)}</option>`).join("")
}
function setOpenTemplatesModal(){
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
el.innerHTML=`<div class="set-ie-modal-title">Templates</div><p class="set-info">Example files showing the exact format LOYA expects for each importable data type.</p><div class="set-ie-field"><label>Which template</label><select id="setTplWhat" class="set-select">${setTplEntityOptions()}</select></div><div class="set-ie-field" id="setTplFormatWrap"><label>Format</label><select id="setTplFormat" class="set-select"></select></div><div class="set-status" id="setTplStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setTplCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setTplConfirm">Export</button></div>`
openModal(el)
function refresh(){
const cfg=SET_TPL_ENTITIES[document.getElementById("setTplWhat").value]
const wrap=document.getElementById("setTplFormatWrap")
if(!cfg.formats){wrap.classList.add("hidden");return}
wrap.classList.remove("hidden")
document.getElementById("setTplFormat").innerHTML=cfg.formats.map((f)=>`<option value="${f}">${SET_TPL_FORMAT_LABELS[f]}</option>`).join("")
}
document.getElementById("setTplWhat").addEventListener("change",refresh)
refresh()
document.getElementById("setTplCancel").addEventListener("click",closeModal)
document.getElementById("setTplConfirm").addEventListener("click",()=>{
const what=document.getElementById("setTplWhat").value
const statusEl=document.getElementById("setTplStatus")
statusEl.classList.remove("error")
statusEl.textContent="Working..."
const call=what==="all"?bridgeCall("templates.export_human_bundle"):bridgeCall("templates.export_human",[what,document.getElementById("setTplFormat").value])
call.then((path)=>{statusEl.textContent=path?"Exported to "+path:"Cancelled."}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
function setOpenAiTemplatesModal(){
const el=document.createElement("div")
el.className="set-ie-modal glass-panel"
el.innerHTML=`<div class="set-ie-modal-title">AI Prompt Templates</div><p class="set-info">AI prompt templates explain LOYA NG's import structure for each data type. Give one to an AI along with your normal notes or data, then ask it to recreate the content in a LOYA-ready import format.</p><div class="set-ie-field"><label>Which AI template</label><select id="setAiTplWhat" class="set-select">${setTplEntityOptions()}</select></div><div class="set-status" id="setAiTplStatus"></div><div class="set-ie-modal-actions"><button type="button" id="setAiTplCancel">Cancel</button><button type="button" class="set-ie-confirm" id="setAiTplConfirm">Export</button></div>`
openModal(el)
document.getElementById("setAiTplCancel").addEventListener("click",closeModal)
document.getElementById("setAiTplConfirm").addEventListener("click",()=>{
const what=document.getElementById("setAiTplWhat").value
const statusEl=document.getElementById("setAiTplStatus")
statusEl.classList.remove("error")
statusEl.textContent="Working..."
const call=what==="all"?bridgeCall("templates.export_ai_bundle"):bridgeCall("templates.export_ai",[what])
call.then((path)=>{statusEl.textContent=path?"Exported to "+path:"Cancelled."}).catch((err)=>{statusEl.textContent=err&&err.message?err.message:"Failed";statusEl.classList.add("error")})
})
}
function setLoadUpdate(){
bridgeCall("update.status").then((st)=>{
document.getElementById("setUpCurVer").textContent=st.current_version
document.getElementById("setUpLatestVer").textContent=st.latest_version
document.getElementById("setUpLastChecked").textContent=st.last_checked
document.getElementById("setUpLastGood").textContent=st.last_good_version
document.getElementById("setUpRepo").textContent=st.source_repo
document.getElementById("setUpManifest").textContent=st.manifest_url
document.getElementById("setUpStatusText").textContent=st.status_text
document.getElementById("setUpSnapshots").textContent=`${st.snapshot_count} snapshot(s) in ${st.snapshot_dir}`
document.getElementById("setUpUpdateBtn").disabled=!st.can_update
const cfg=st.settings||{}
document.getElementById("setUpAutoToggle").checked=!!cfg.auto_enabled
document.getElementById("setUpFreq").value=String(cfg.check_interval_hours||24)
const ch=document.getElementById("setUpChannel")
if(ch){if(cfg.last_channel&&!Array.from(ch.options).some((o)=>o.value===cfg.last_channel))ch.add(new Option(cfg.last_channel,cfg.last_channel));ch.value=cfg.last_channel||"stable"}
const mode=document.getElementById("setUpOnAvailable")
if(mode)mode.value=cfg.on_available||"ask"
}).catch((err)=>console.error("update status failed",err))
}
function setSaveUpdateSettings(){
const cfg={auto_enabled:document.getElementById("setUpAutoToggle").checked,check_interval_hours:parseInt(document.getElementById("setUpFreq").value,10),last_channel:(document.getElementById("setUpChannel")||{}).value||"stable",on_available:(document.getElementById("setUpOnAvailable")||{}).value||"ask"}
bridgeCall("update.save_settings",[cfg]).then(()=>setStatus("setUpFooter","Update settings saved.",false)).catch((err)=>setStatus("setUpFooter",err&&err.message?err.message:"Failed",true))
}
function setDoUpdateCheck(){
setStatus("setUpFooter","Checking official release...",false)
bridgeCall("update.check_now").then((res)=>{
setStatus("setUpFooter",res.update_available?`New authenticated version available: ${res.status.latest_version}.`:"You are already on the latest authenticated version.",false)
setLoadUpdate()
}).catch((err)=>{
setStatus("setUpFooter",err&&err.message?err.message:"Update check failed",true)
setLoadUpdate()
})
}
function setDoUpdateNow(){
// Same flow as the launch notification: release notes, then download -> verify -> backup -> restart with progress.
if(typeof updateNoticeOpenFromSettings!=="function"){setStatus("setUpFooter","The update dialog is not available.",true);return}
updateNoticeOpenFromSettings().then((opened)=>{if(!opened)setStatus("setUpFooter","You are already on the latest authenticated version.",false)}).catch((err)=>setStatus("setUpFooter",err&&err.message?err.message:"Update start failed",true))
}
function setDoOpenLogs(){
bridgeCall("update.open_logs").then(()=>setStatus("setUpFooter","Opened update log.",false)).catch((err)=>setStatus("setUpFooter",err&&err.message?err.message:"Failed",true))
}
function setDoOpenSnapshots(){
bridgeCall("update.open_snapshots").then(()=>setStatus("setUpFooter","Opened code snapshots folder.",false)).catch((err)=>setStatus("setUpFooter",err&&err.message?err.message:"Failed",true))
}
function initSettings(){
return fetch("../pages/settings.html").then((r)=>r.text()).then((html)=>{
document.querySelector('.page[data-page="settings"]').innerHTML=html
document.querySelectorAll(".set-tab").forEach((t)=>t.addEventListener("click",()=>setSwitchTab(t.dataset.tab)))
document.querySelectorAll(".set-subtab[data-ai-tab]").forEach((b)=>b.addEventListener("click",()=>setSwitchAiTab(b.dataset.aiTab)))
document.querySelectorAll(".set-subtab[data-ie-tab]").forEach((b)=>{b.addEventListener("click",()=>{setSwitchIeTab(b.dataset.ieTab);setRefreshTabData("importexport")});b.addEventListener("keydown",setOnIeSubtabKey)})
document.querySelectorAll("[data-goto-ai]").forEach((b)=>b.addEventListener("click",()=>setSwitchTab("ai",b.dataset.gotoAi)))
document.querySelectorAll("[data-goto-tab]").forEach((b)=>b.addEventListener("click",()=>setSwitchTab(b.dataset.gotoTab)))
document.getElementById("setPinBtn").addEventListener("click",setDoSetPin)
document.getElementById("setLeakListPickBtn").addEventListener("click",setDoPickLeakList)
document.getElementById("setLeakListClearBtn").addEventListener("click",setDoClearLeakList)
document.querySelectorAll('input[name="setProtectionLevel"]').forEach((radio)=>radio.addEventListener("change",setDoChangeProtection))
document.getElementById("setAutoLockSelect").addEventListener("change",setDoChangeAutoLock)
document.getElementById("setAuditExpiryToggle").addEventListener("change",()=>{setSyncAuditExpiryInputs();setDoSaveAuditExpiry()})
document.getElementById("setAuditExpirySaveBtn").addEventListener("click",setDoSaveAuditExpiry)
document.getElementById("setAuditExpiryAmount").addEventListener("keydown",(e)=>{if(e.key==="Enter")setDoSaveAuditExpiry()})
document.getElementById("setAuditExpiryAmount").addEventListener("input",(e)=>{const v=e.target.value.replace(/[^0-9]/g,"").slice(0,3);if(v!==e.target.value)e.target.value=v})
document.getElementById("setBkAutoToggle").addEventListener("change",()=>{setSaveBackupSettings();setRefreshBackupPassword()})
document.getElementById("setBkForgetPwBtn").addEventListener("click",setDoForgetBackupPassword)
document.getElementById("setBkFreq").addEventListener("change",setSaveBackupSettings)
document.getElementById("setBkKeep").addEventListener("change",setSaveBackupSettings)
document.getElementById("setBkOffsiteBrowseBtn").addEventListener("click",setDoBrowseOffsiteDir)
document.getElementById("setBkOffsiteClearBtn").addEventListener("click",setDoClearOffsiteDir)
document.getElementById("setNotifyOsToggle").addEventListener("change",setSaveNotifySettings)
document.getElementById("setNotifyTestBtn").addEventListener("click",setDoTestNotify)
document.getElementById("setJobNotifyToggle").addEventListener("change",()=>{document.getElementById("setJobNotifyThreshold").disabled=!document.getElementById("setJobNotifyToggle").checked;setDoSaveJobNotify()})
document.getElementById("setJobNotifySaveBtn").addEventListener("click",setDoSaveJobNotify)
setWireTermDoneAndCast()
document.getElementById("setJobNotifyThreshold").addEventListener("keydown",(e)=>{if(e.key==="Enter")setDoSaveJobNotify()})
document.getElementById("setJobNotifyThreshold").addEventListener("input",(e)=>{const value=e.target.value.replace(/[^0-9]/g,"").slice(0,5);if(value!==e.target.value)e.target.value=value})
document.getElementById("setAuditVerifyBtn").addEventListener("click",setDoVerifyAuditChain)
document.getElementById("setBkVerifyBtn").addEventListener("click",setDoVerifyBackup)
document.getElementById("setBkCreateBtn").addEventListener("click",setDoBackupNow)
document.getElementById("setBkRestoreBtn").addEventListener("click",setDoRestoreSelected)
document.getElementById("setBkDeleteBtn").addEventListener("click",setDoDeleteSelectedBackups)
document.addEventListener("loya:page-shown",(e)=>{if(e.detail&&e.detail.page==="settings"&&!e.detail.first)setRefreshTabData(setState.tab)})
document.getElementById("setRbSearch").addEventListener("input",(e)=>{setState.rbSearch=e.target.value;setRenderRb()})
document.getElementById("setRbType").addEventListener("change",(e)=>{setState.rbType=e.target.value;setRefreshRb()})
document.getElementById("setRbRefreshBtn").addEventListener("click",setRefreshRb)
document.getElementById("setRbRetentionSaveBtn").addEventListener("click",setSaveRbRetention)
document.getElementById("setArchSaveBtn").addEventListener("click",setSaveArchive)
document.getElementById("setArchOpenBtn").addEventListener("click",()=>goToPage("archive"))
document.getElementById("setThemeModeSelect").addEventListener("change",setDoChangeThemeMode)
document.getElementById("setStyleSelect").addEventListener("change",setDoChangeStyle)
document.getElementById("setZoomSelect").addEventListener("change",setDoChangeZoom)
document.getElementById("setMotionSelect").addEventListener("change",setDoChangeMotion)
if(typeof backgroundSettingsBind==="function")backgroundSettingsBind()
document.addEventListener("loya:zoom-changed",(e)=>setShowZoom(e.detail&&e.detail.zoom))
document.getElementById("setReplayTourBtn").addEventListener("click",()=>{startOnboardingTour()})
document.getElementById("setFocusModeToggle").addEventListener("change",setDoToggleFocusMode)
document.getElementById("setNoteSuggestTitle").addEventListener("change",(e)=>setDoToggleNoteSuggest("suggest_title",e.currentTarget))
document.getElementById("setNoteAutoPairs").addEventListener("change",(e)=>{const el=e.currentTarget;bridgeCall("notes.set_editor_pref",["auto_pairs_off",!el.checked]).then((p)=>{if(typeof notesApplyPrefs==="function")notesApplyPrefs(p)}).catch((err)=>{el.checked=!el.checked;showToast(err&&err.message?err.message:"Failed","error")})})
document.getElementById("setNoteSuggestTags").addEventListener("change",(e)=>setDoToggleNoteSuggest("suggest_tags",e.currentTarget))
document.getElementById("setRbSelectAllBtn").addEventListener("click",setRbToggleAll)
document.getElementById("setRbSelectAllBox").addEventListener("change",setRbToggleAll)
document.getElementById("setRbRestoreBtn").addEventListener("click",setDoRestoreSelectedRb)
document.getElementById("setRbDeleteBtn").addEventListener("click",setDoDeleteSelectedRb)
document.getElementById("setRbRestoreAllBtn").addEventListener("click",setDoRestoreAllRb)
document.getElementById("setRbPurgeBtn").addEventListener("click",setDoPurgeNow)
document.getElementById("setIeOpenExportBtn").addEventListener("click",setOpenExportModal)
document.getElementById("setIeOpenImportBtn").addEventListener("click",setOpenImportModal)
setIeWireDropZone()
document.getElementById("setIeOpenReportBtn").addEventListener("click",setOpenReportModal)
document.getElementById("setIeOpenStatsBtn").addEventListener("click",setOpenStatsModal)
setIeWireReports()
setIeWirePageTools()
document.getElementById("setIeOpenTplBtn").addEventListener("click",setOpenTemplatesModal)
document.getElementById("setIeOpenAiTplBtn").addEventListener("click",setOpenAiTemplatesModal)
document.getElementById("setUpAutoToggle").addEventListener("change",setSaveUpdateSettings)
document.getElementById("setUpFreq").addEventListener("change",setSaveUpdateSettings)
document.getElementById("setUpChannel").addEventListener("change",setSaveUpdateSettings)
document.getElementById("setUpCheckBtn").addEventListener("click",setDoUpdateCheck)
document.getElementById("setUpUpdateBtn").addEventListener("click",setDoUpdateNow)
document.getElementById("setUpOnAvailable").addEventListener("change",setSaveUpdateSettings)
document.getElementById("setUpReleaseLink").addEventListener("click",(e)=>{e.preventDefault();bridgeCall("update.open_release_page").catch((err)=>setStatus("setUpFooter",err&&err.message?err.message:"Failed",true))})
document.getElementById("setUpLogsBtn").addEventListener("click",setDoOpenLogs)
document.getElementById("setUpSnapsBtn").addEventListener("click",setDoOpenSnapshots)
document.getElementById("setUpCloseNowBtn").addEventListener("click",()=>bridgeCall("window.close"))
if(typeof flowSettingsMount==="function")flowSettingsMount(document.getElementById("setFlowBox"))
if(typeof notifyChannelsMount==="function")notifyChannelsMount(document.getElementById("setChannelsBox"))
document.getElementById("setProfileSaveBtn").addEventListener("click",setDoSaveProfile)
document.getElementById("setProfileResetBtn").addEventListener("click",setResetProfileForm)
document.getElementById("setProfileList").addEventListener("click",(e)=>{
const row=e.target.closest(".set-profile-row")
if(!row)return
const profile=setProfileCache.find((p)=>p.id===row.dataset.id)
if(!profile)return
if(e.target.closest(".set-profile-del")){
bridgeCall("terminal.profile_delete",[profile.id]).then((profiles)=>{setProfileCache=profiles;setRenderProfiles(profiles);setStatus("setProfileStatus","Profile deleted.",false);termRefreshProfiles()}).catch(()=>{})
return
}
if(e.target.closest(".set-profile-edit")){
document.getElementById("setProfileId").value=profile.id
document.getElementById("setProfileName").value=profile.name
document.getElementById("setProfileShell").value=profile.shell_id||""
document.getElementById("setProfileCwd").value=profile.cwd||""
document.getElementById("setProfileStartup").value=profile.startup||""
document.getElementById("setProfileEnv").value=setFormatEnv(profile.env)
}
})
Object.keys(SET_RUN_BEHAVIOUR_FIELDS).forEach((id)=>document.getElementById(id).addEventListener("change",setDoSaveRunBehaviour))
document.getElementById("setTermPasteConfirm").addEventListener("change",setDoSaveRunBehaviour)
document.getElementById("setTermFullDefault").addEventListener("change",setDoSaveRunBehaviour)
document.getElementById("setTermConpty").addEventListener("change",setDoSaveRunBehaviour)
setWireTerminalAppearance()
setWireTmux()
document.getElementById("setTermSuggest").addEventListener("change",(e)=>termSetSuggestEnabled(e.target.checked,false).then((s)=>setStatus("setTermShortcutStatus",s?"Saved.":"Failed",!s)))
const setShortcutWrap=document.getElementById("setTermShortcuts")
setShortcutWrap.addEventListener("keydown",setHandleShortcutKeydown)
setShortcutWrap.addEventListener("focusin",(e)=>{const input=e.target.closest(".set-shortcut-input");if(input){input.classList.add("recording");input.value="Press keys..."}})
setShortcutWrap.addEventListener("focusout",(e)=>{const input=e.target.closest(".set-shortcut-input");if(input){input.classList.remove("recording");if(input.value==="Press keys...")input.value=input.dataset.combo||"Not set"}})
setShortcutWrap.addEventListener("click",(e)=>{const btn=e.target.closest(".set-shortcut-reset");if(btn)setSaveTerminalShortcut(btn.dataset.action,null)})
document.getElementById("setAiToggle").addEventListener("change",setDoToggleAi)
document.getElementById("setAiDetectBtn").addEventListener("click",setDoDetectAiProviders)
document.querySelectorAll(".ai-provider-enable").forEach((el)=>{
el.addEventListener("change",()=>setDoToggleAiProvider(el.dataset.provider,el.checked))
})
document.querySelectorAll(".ai-field").forEach((el)=>{
const evt=el.tagName==="SELECT"?"change":"blur"
el.addEventListener(evt,()=>{
if(el.dataset.field==="api_key"&&!el.value)return
setSaveAiField(el.dataset.provider,el.dataset.field,el.value)
})
})
document.querySelectorAll(".ai-test-btn").forEach((el)=>{
el.addEventListener("click",()=>setDoTestAiProvider(el.dataset.provider))
})
document.getElementById("aiOllamaPullBtn").addEventListener("click",setDoPullOllamaModel)
setLoadOllamaSuggestions()
document.getElementById("setMcpLocalStartBtn").addEventListener("click",setDoStartMcpLocal)
document.getElementById("setMcpLocalStopBtn").addEventListener("click",setDoStopMcpLocal)
setRefreshMcpLocalStatus()
document.getElementById("setSemanticRebuildBtn").addEventListener("click",setDoRebuildSemanticIndex)
setLoadSemanticStatus()
const setApiProviderKindSelect=document.querySelector('.ai-field[data-provider="api"][data-field="provider_kind"]')
if(setApiProviderKindSelect){
setApiProviderKindSelect.addEventListener("change",()=>{
bridgeCall("ai.list_models",["api"]).then((models)=>setPopulateAiModelSelect("api",models)).catch(()=>{})
})
}
document.querySelectorAll(".ai-default-btn").forEach((el)=>{
el.addEventListener("click",()=>setDoToggleAiDefault(el.dataset.provider))
})
document.getElementById("setAiTerminalApproval").addEventListener("change",(e)=>{
bridgeCall("ai.set_terminal_approval_mode",[e.target.value]).then((mode)=>{
setApplyTerminalApproval(mode)
setStatus("setAiRolesStatus",mode==="allow"?"The AI can now run non-destructive commands without asking.":"The AI must ask before every command.",mode==="allow")
}).catch((err)=>setStatus("setAiRolesStatus",err&&err.message?err.message:"Failed",true))
})
document.addEventListener("loya:ai-auto-approve",(e)=>setApplyTerminalApprovalState(e.detail))
setLoadExtensions()
setLoadAiProviders()
setLoadAiRoles()
if(typeof extAgentsMountSettings==="function")extAgentsMountSettings(document.getElementById("setExtAgentsRoot"))
if(typeof cveMountSettings==="function")cveMountSettings(document.getElementById("setCveRoot"))
if(typeof tshMountSettings==="function")tshMountSettings(document.getElementById("setTermShellsRoot"))
setLoadAppearance()
setLoadSecurity()
setLoadBackupSettings()
setRefreshBackupPassword().catch(()=>{})
setLoadNotifySettings()
setLoadJobNotifySettings()
setLoadTermDoneSettings()
setLoadTermCastSettings()
setLoadUpdate()
setMountExtensionCards()
return Promise.all([setRefreshBackups(),setRefreshRb(),setRefreshRbRetention(),setRefreshArchive()])
}).catch((err)=>console.error("settings init failed",err))
}
