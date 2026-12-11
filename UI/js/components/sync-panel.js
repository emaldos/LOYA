const LoyaSyncPanel=(()=>{
const TRANSPORT_TEXT={folder:"Shared folder",git:"Git working copy"}
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function button(text,className,run,title){
const node=el("button","sync-button"+(className?" "+className:""),text)
node.type="button"
if(title)node.title=title
node.addEventListener("click",run)
return node
}
const PERSONAL_CONFIRM_TEXT="SHARE PERSONAL DATA"
function call(name,args){return bridgeCall("sync."+name,args||[])}
function say(text,type){if(typeof showToast==="function")showToast(text,type||"info")}
function errorText(error,fallback){return error&&error.message?error.message:fallback}
function when(value){
if(!value)return "never"
const moment=new Date(value)
return isNaN(moment.getTime())?String(value):moment.toLocaleString()
}
function field(label,input,hint){
const box=el("label","sync-field")
box.append(el("span","sync-field-label",label),input)
if(hint)box.append(el("small","sync-muted",hint))
return box
}
function input(type,placeholder,value){
const node=el("input","sync-input")
node.type=type
node.autocomplete="off"
node.spellcheck=false
if(placeholder)node.placeholder=placeholder
if(value)node.value=value
return node
}
function check(label){
const box=el("label","sync-check")
const checkbox=el("input")
checkbox.type="checkbox"
box.append(checkbox,el("span","",label))
return {box,input:checkbox}
}
function transportSelect(gitReady){
const select=el("select","sync-input")
Object.keys(TRANSPORT_TEXT).forEach((key)=>{const option=el("option","",TRANSPORT_TEXT[key]+(key==="git"&&!gitReady?" (git not found)":""));option.value=key;option.disabled=key==="git"&&!gitReady;select.append(option)})
return select
}
function optInFields(confirmText){
const loot=check("Share Loot of the linked profiles")
const secrets=check("Share secret element values")
const confirm=input("text","Type "+confirmText)
const confirmField=field("Confirm",confirm,"Loot and secret values travel only inside the encrypted bundles. Type "+confirmText+" to allow it.")
confirmField.classList.add("sync-hidden")
const sync=()=>confirmField.classList.toggle("sync-hidden",!(loot.input.checked||secrets.input.checked))
loot.input.addEventListener("change",sync)
secrets.input.addEventListener("change",sync)
const personal=personalFields(false)
const box=el("div","sync-optin")
box.append(el("span","sync-field-label","Sensitive data (off by default)"),loot.box,secrets.box,confirmField,personal.box)
return {box,values:()=>Object.assign({loot:loot.input.checked,secrets:secrets.input.checked,confirm:confirm.value},personal.values())}
}
function personalFields(current){
const personal=check("Share OSINT personal data (employees, social accounts, identities, breaches)")
personal.input.checked=!!current
const confirm=input("text","Type "+PERSONAL_CONFIRM_TEXT)
const confirmField=field("Confirm",confirm,"Without it, linked profiles travel without their personal sections, emails and OSINT names and handles in notes and reports are masked, and OSINT Loot and email or username scope rules stay on this device. Type "+PERSONAL_CONFIRM_TEXT+" to allow it.")
const sync=()=>confirmField.classList.toggle("sync-hidden",!(personal.input.checked&&!current))
sync()
personal.input.addEventListener("change",sync)
const box=el("div","sync-optin-personal")
box.append(personal.box,confirmField)
return {box,input:personal.input,values:()=>personal.input.checked?{personal:true,confirm_personal:confirm.value}:{personal:false}}
}
function personalSetting(space,reload){
const include=space.include||{}
const box=el("div","sync-optin")
const fields=personalFields(include.personal)
const save=button("Save","",()=>{
const patch=fields.values()
if(patch.personal===!!include.personal)return
save.disabled=true
call("settings",[space.id,patch]).then(()=>{say(patch.personal?"OSINT personal data is shared in this space.":"OSINT personal data is no longer shared in this space.","success");reload()}).catch((error)=>{save.disabled=false;say(errorText(error,"The setting could not be saved."),"error")})
})
box.append(el("span","sync-field-label","OSINT personal data"),fields.box,save)
return box
}
function encryptionNotice(container){container.append(el("div","sync-problem","Team sync needs encryption at rest. Turn it on in Settings, Security, then come back."))}
function shareForm(container,project,info,done){
const form=el("form","sync-form")
form.append(el("p","sync-muted","Share this project with your team through encrypted bundles in a folder you choose: a network share, a Syncthing or Nextcloud folder, a USB stick, or a git working copy you own. LOYA NG runs no server and sends nothing anywhere else."))
const folder=input("text","Full path, for example D:\\Team\\Acme")
const transport=transportSelect(info.git)
const passphrase=input("password","At least 12 characters")
const repeat=input("password","Type it again")
const label=input("text","",info.default_label||"")
const optIn=optInFields(info.confirm_text||"SHARE SECRETS")
form.append(field("Sync folder",folder),field("Exchange through",transport,"Git mode runs your own git on Sync now: pull, commit, push. LOYA NG never stores git credentials."),field("Team passphrase",passphrase,"Share it with your team out of band. It is never stored, only the key made from it."),field("Repeat the passphrase",repeat),field("This device's name",label,"Shown to the others in the device list."),optIn.box)
const status=el("div","sync-muted")
const submit=button("Share project","sync-primary",()=>{})
submit.type="submit"
const actions=el("div","sync-actions")
actions.append(submit)
form.append(status,actions)
form.addEventListener("submit",(event)=>{
event.preventDefault()
if(passphrase.value!==repeat.value){status.textContent="The two passphrases do not match.";return}
submit.disabled=true;status.textContent="Making the space key and the first bundle..."
call("create",[project.id,folder.value,passphrase.value,Object.assign({transport:transport.value,device_label:label.value,passphrase_confirm:repeat.value},optIn.values())]).then((result)=>{
passphrase.value="";repeat.value=""
say("Team sync is on for "+project.name+".","success")
done(result)
}).catch((error)=>{submit.disabled=false;status.textContent=errorText(error,"The project could not be shared.")})
})
container.append(form)
}
function deviceList(space,reload){
const list=el("ul","sync-devices")
;(space.devices||[]).forEach((device)=>{
const row=el("li","sync-device"+(device.revoked?" sync-device-revoked":""))
row.append(el("span","sync-device-name",(device.label||device.device_id)+(device.self?" (this device)":"")),el("span","sync-muted",device.revoked?"Removed":"Bundle "+(device.last_seq||0)+", "+when(device.last_seen_at)))
if(!device.self&&!device.revoked)row.append(button("Remove","sync-danger",()=>{
const ask=typeof appConfirm==="function"?appConfirm("Remove "+(device.label||"this device")+" from the space? Its bundles are ignored from now on. Change the passphrase too, so it cannot read new bundles.",{okLabel:"Remove",danger:true}):Promise.resolve(true)
ask.then((ok)=>{if(ok)call("revoke",[space.id,device.device_id]).then(()=>{say("Device removed. Change the passphrase next.","success");reload()}).catch((error)=>say(errorText(error,"The device could not be removed."),"error"))})
}))
list.append(row)
})
return list
}
function rotateForm(space,reload){
const box=el("details","sync-rotate")
box.append(el("summary","","Change the team passphrase"))
const passphrase=input("password","New passphrase, at least 12 characters")
const repeat=input("password","Type it again")
const go=button("Change passphrase","sync-primary",()=>{
if(passphrase.value!==repeat.value){say("The two passphrases do not match.","error");return}
go.disabled=true
call("rotate",[space.id,passphrase.value]).then(()=>{passphrase.value="";repeat.value="";say("Passphrase changed. The others join again with the new one.","success");reload()}).catch((error)=>{go.disabled=false;say(errorText(error,"The passphrase could not be changed."),"error")})
})
box.append(el("p","sync-muted","Starts a new key epoch: removed devices cannot read anything new. Everyone else joins once more with the new passphrase."),field("New passphrase",passphrase),field("Repeat",repeat),go)
return box
}
function statusView(container,space,reload){
const head=el("div","sync-status")
const chip=el("span","sync-chip "+(space.needs_passphrase?"sync-chip-warn":space.conflicts?"sync-chip-warn":"sync-chip-ok"),space.needs_passphrase?"New passphrase needed":space.conflicts?space.conflicts+" conflict"+(space.conflicts===1?"":"s"):"In sync")
head.append(chip,el("span","sync-muted",TRANSPORT_TEXT[space.transport]+": "+space.folder),el("span","sync-muted","Last sync "+when(space.last_sync_at)))
container.append(head)
if(!space.reachable)container.append(el("div","sync-problem","The sync folder cannot be reached right now."))
if(space.needs_passphrase)container.append(el("div","sync-problem","The team passphrase was changed on another device. Join again in Settings, Import and export, Team sync, with the new passphrase."))
;(space.waiting||[]).forEach((item)=>container.append(el("div","sync-muted","Waiting for "+(item.label||item.device_id)+" bundle "+item.next+".")))
const actions=el("div","sync-actions")
const now=button("Sync now","sync-primary",()=>{
now.disabled=true
call("sync_now",[space.id]).then((result)=>{const run=(result&&result.last_run)||{};const imported=(run.imported&&run.imported.applied)||0;const exported=(run.exported&&run.exported.changes)||0;say("Synced: "+imported+" in, "+exported+" out."+(result.conflicts?" "+result.conflicts+" conflict(s) to review.":""),result.conflicts?"warning":"success");reload()}).catch((error)=>{now.disabled=false;say(errorText(error,"Sync failed."),"error")})
})
const leave=button("Leave the space","sync-danger",()=>{
const ask=typeof appConfirm==="function"?appConfirm("Stop syncing this project on this device? The project stays here and the sync folder is left as it is.",{okLabel:"Leave",danger:true}):Promise.resolve(true)
ask.then((ok)=>{if(ok)call("leave",[space.id]).then(()=>{say("This device left the space.","success");reload()}).catch((error)=>say(errorText(error,"Leaving failed."),"error"))})
})
actions.append(now,leave)
container.append(actions)
const include=space.include||{}
container.append(el("p","sync-muted","Shared: project fields, tasks, timeline, links, linked profiles, notes and reports, scope, tags, time and element values. Loot "+(include.loot?"on":"off")+", secret values "+(include.secrets?"on":"off")+", OSINT personal data "+(include.personal?"on":"off")+". Never shared: Secrets, audit, settings, AI keys, schedules."))
container.append(personalSetting(space,reload))
container.append(el("h4","sync-subtitle","Devices"),deviceList(space,reload),rotateForm(space,reload))
if(typeof LoyaSyncConflicts!=="undefined")LoyaSyncConflicts.render(container,space.id,reload)
}
function mountProjectTab(container,project){
if(!container||!project)return ()=>{}
const host=el("div","sync-panel")
container.append(host)
let alive=true
const reload=()=>{
if(!alive)return Promise.resolve()
host.textContent=""
host.append(el("div","sync-muted","Loading..."))
return Promise.all([call("available"),call("for_project",[project.id])]).then(([info,summary])=>{
if(!alive)return
host.textContent=""
host.append(el("h3","sync-title","Team sync"))
if(!info||!info.encryption){encryptionNotice(host);return}
if(!summary){shareForm(host,project,info,()=>reload());return}
return call("status",[summary.id]).then((space)=>{if(alive)statusView(host,space,reload)})
}).catch((error)=>{if(!alive)return;host.textContent="";host.append(el("div","sync-problem",errorText(error,"Team sync could not be loaded.")))})
}
reload()
return ()=>{alive=false;host.remove()}
}
function joinForm(container,info,done){
const form=el("form","sync-form")
const folder=input("text","The folder that holds loya-sync")
const transport=transportSelect(info.git)
const passphrase=input("password","Team passphrase")
const label=input("text","",info.default_label||"")
const optIn=optInFields(info.confirm_text||"SHARE SECRETS")
const status=el("div","sync-muted")
const submit=button("Join","sync-primary",()=>{})
submit.type="submit"
const actions=el("div","sync-actions")
actions.append(submit)
form.append(field("Sync folder",folder),field("Exchange through",transport),field("Team passphrase",passphrase,"Also used here after the team changed the passphrase."),field("This device's name",label),optIn.box,status,actions)
form.addEventListener("submit",(event)=>{
event.preventDefault()
submit.disabled=true;status.textContent="Opening the space..."
call("join",[folder.value,passphrase.value,Object.assign({transport:transport.value,device_label:label.value},optIn.values())]).then((result)=>{
passphrase.value=""
submit.disabled=false;status.textContent=""
say("Joined the space for "+((result&&result.project_name)||"the project")+".","success")
done(result)
}).catch((error)=>{submit.disabled=false;status.textContent=errorText(error,"Joining failed.")})
})
container.append(form)
}
function spaceRow(space,reload){
const row=el("li","sync-space")
row.append(el("strong","",space.project_name||"Project not here yet"),el("span","sync-muted",TRANSPORT_TEXT[space.transport]+", "+space.folder),el("span","sync-muted","Last sync "+when(space.last_sync_at)+(space.conflicts?", "+space.conflicts+" conflict(s)":"")))
const now=button("Sync now","",()=>{now.disabled=true;call("sync_now",[space.id]).then(()=>{say("Synced "+(space.project_name||"the space")+".","success");reload()}).catch((error)=>{now.disabled=false;say(errorText(error,"Sync failed."),"error")})})
row.append(now)
return row
}
function mountSettingsCard(container){
const host=el("div","sync-panel")
container.append(host)
let alive=true
const reload=()=>{
if(!alive)return
host.textContent=""
Promise.all([call("available"),call("spaces")]).then(([info,spaces])=>{
if(!alive)return
host.textContent=""
host.append(el("p","sync-muted","Share one project at a time with your team through encrypted bundles in a folder or a git working copy you own. Start sharing from a project's Team sync tab; join a space here."))
if(!info||!info.encryption){encryptionNotice(host);return}
const list=el("ul","sync-spaces")
;(spaces||[]).forEach((space)=>list.append(spaceRow(space,reload)))
host.append(el("h4","sync-subtitle",(spaces||[]).length?"Spaces on this device":"No spaces on this device yet"),list,el("h4","sync-subtitle","Join a space"))
joinForm(host,info,reload)
}).catch((error)=>{if(!alive)return;host.textContent="";host.append(el("div","sync-problem",errorText(error,"Team sync could not be loaded.")))})
}
reload()
return ()=>{alive=false;host.remove()}
}
function runAction(project){
if(!project)return Promise.resolve(null)
return call("for_project",[project.id]).then((space)=>{
if(!space){say("This project is not shared yet. Open its Team sync tab to start.","info");return null}
return call("sync_now",[space.id]).then((result)=>{say("Synced "+project.name+"."+(result&&result.conflicts?" "+result.conflicts+" conflict(s) to review.":""),result&&result.conflicts?"warning":"success");return result})
}).catch((error)=>{say(errorText(error,"Sync failed."),"error");return null})
}
function register(registry){
if(!registry||typeof registry.register!=="function")return false
registry.register("projects.tabs",{id:"team-sync",label:"Team sync",icon:"icon-users",order:80,mount:mountProjectTab})
registry.register("projects.actions",{id:"team-sync",label:"Sync",icon:"icon-refresh",order:80,run:runAction})
registry.register("settings.cards",{id:"team-sync",section:"importexport",title:"Team sync",order:50,mount:mountSettingsCard})
return true
}
if(typeof window!=="undefined")register(window.LoyaExtensions)
return {mountProjectTab,mountSettingsCard,runAction,register}
})()
if(typeof window!=="undefined")window.LoyaSyncPanel=LoyaSyncPanel
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaSyncPanel}
