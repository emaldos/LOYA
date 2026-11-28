const STORAGESET_STEPS=[["prepared","Checks and server"],["backed_up","Encrypted backup and snapshot"],["schema_created","PostgreSQL schema"],["tables_copied","Tables"],["stores_imported","JSON stores"],["links_copied","Note links and id sequences"],["verified","Counts and checksums verified"],["switched","Switched to PostgreSQL"],["confirmed","Confirmed"]]
const STORAGESET_STATES={running:"Running",interrupted:"Interrupted",failed:"Stopped with an error",awaiting_confirmation:"Switched, waiting for your confirmation",confirmed:"Confirmed",rolled_back:"Rolled back to SQLite",moved_back:"Copied back to SQLite for encryption at rest"}
let storageSetState={root:null,status:null,requirements:null,dry:null,message:"",error:false,token:0,timer:null,working:false,misses:0}
function storageSetEsc(value){
return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function storageSetNumber(value){
const number=Number(value)
return isFinite(number)?Math.max(0,Math.round(number)):0
}
function storageSetSize(bytes){
const value=storageSetNumber(bytes)
if(value<1024)return value+" bytes"
const units=["KB","MB","GB","TB"]
let size=value/1024
let unit=0
while(size>=1024&&unit<units.length-1){size/=1024;unit++}
return size.toFixed(1)+" "+units[unit]
}
function storageSetDate(text){
const value=String(text||"")
return value?value.slice(0,16).replace("T"," "):""
}
function storageSetEngineLabel(status){
const current=status||{}
if(current.engine==="postgres")return "PostgreSQL"+(current.server_running?" (embedded server, running)":"")
if(current.configured_engine==="postgres"&&current.fallback)return "SQLite for this session (PostgreSQL did not start)"
return "SQLite"
}
function storageSetStateLabel(state){
return STORAGESET_STATES[state]||""
}
function storageSetPercent(progress){
const current=progress||{}
const total=Number(current.total)
const done=Number(current.done)
if(!isFinite(total)||!isFinite(done)||total<=0)return null
return Math.max(0,Math.min(100,Math.round(done*100/total)))
}
function storageSetStepsHtml(journal,progress){
const current=journal||{}
const reached=STORAGESET_STEPS.findIndex((step)=>step[0]===current.step)
const running=current.state==="running"
const rows=STORAGESET_STEPS.map((step,index)=>{
let kind="pending"
if(index<=reached)kind="done"
else if(index===reached+1&&running)kind="current"
else if(index===reached+1&&(current.state==="failed"||current.state==="interrupted"))kind="stopped"
const detail=kind==="current"&&progress&&progress.detail?' <span class="storageset-dim">'+storageSetEsc(progress.detail)+"</span>":""
return '<li class="storageset-step '+kind+'"><span class="storageset-step-mark" aria-hidden="true"></span><span>'+storageSetEsc(step[1])+detail+"</span></li>"
}).join("")
return '<ol class="storageset-steps">'+rows+"</ol>"
}
function storageSetProgressHtml(status){
const current=status||{}
if(!current.busy)return ""
const percent=storageSetPercent(current.progress)
const progress=current.progress||{}
const label=progress.detail?storageSetEsc(progress.detail)+(percent!==null?" ("+storageSetNumber(progress.done)+" of "+storageSetNumber(progress.total)+" rows)":""):"Working"
if(percent===null)return '<progress class="storageset-progress" aria-label="Move progress"></progress><div class="set-status">'+label+"</div>"
return '<progress class="storageset-progress" aria-label="Move progress" max="100" value="'+percent+'"></progress><div class="set-status">'+label+"</div>"
}
function storageSetRequirementRows(requirements){
const report=requirements||{}
const rows=[]
const driver=report.driver||{}
rows.push({name:"PostgreSQL driver",ok:!!driver.installed,text:driver.installed?"psycopg is installed.":(driver.consent?"Allowed. Restart LOYA NG and the launcher installs it.":"Not installed. LOYA NG installs it at the next start once you allow it."),action:!driver.installed&&!driver.consent?"allow-driver":""})
const binaries=report.binaries||{}
if(binaries.needed!==false)rows.push({name:"Server files",ok:!!binaries.ok,text:binaries.ok?"Found.":String(binaries.message||"Missing.")+(binaries.platform==="windows"?" Run python tools/fetch_postgres.py in the LOYA NG folder.":""),action:""})
const password=report.backup_password||{}
rows.push({name:"Backup password",ok:!!password.remembered||!!report.encrypted,text:password.remembered?"A remembered backup password protects the backup made first.":"Type a backup password below: the move starts with an encrypted backup.",action:""})
const space=report.space||{}
rows.push({name:"Disk space",ok:!space.free||storageSetNumber(space.free)>=storageSetNumber(space.needed),text:storageSetSize(space.free)+" free, about "+storageSetSize(space.needed)+" needed for "+storageSetSize(space.data)+" of data.",action:""})
return rows
}
function storageSetRequirementsHtml(requirements){
const rows=storageSetRequirementRows(requirements).map((row)=>'<li class="storageset-req '+(row.ok?"ok":"missing")+'"><span class="storageset-req-name">'+storageSetEsc(row.name)+'</span><span class="storageset-req-text">'+storageSetEsc(row.text)+"</span>"+(row.action==="allow-driver"?'<button type="button" class="set-btn" data-storage-action="allow-driver">Allow the driver install</button>':"")+"</li>").join("")
return '<ul class="storageset-reqs">'+rows+"</ul>"
}
function storageSetBlockingProblems(requirements){
const problems=(requirements&&requirements.problems)||[]
return problems.filter((problem)=>problem&&problem.blocking&&problem.code!=="backup_password")
}
function storageSetDryRunHtml(report){
if(!report)return ""
if(report.refused)return '<div class="set-status error">'+storageSetEsc(report.refused)+"</div>"
const totals=report.totals||{}
const tableRows=(report.tables||[]).map((entry)=>"<tr><td>"+storageSetEsc(entry.table)+"</td><td>"+storageSetNumber(entry.source_rows)+"</td><td>"+storageSetNumber(entry.copied)+"</td><td"+(entry.orphans?' class="storageset-warn"':"")+">"+storageSetNumber(entry.orphans)+"</td><td"+(entry.replaced?' class="storageset-warn"':"")+">"+storageSetNumber(entry.replaced)+"</td><td>"+storageSetNumber(entry.coerced)+"</td><td>"+storageSetNumber(entry.nul_removed)+"</td></tr>").join("")
const storeRows=(report.stores||[]).map((entry)=>"<tr><td>"+storageSetEsc(entry.source)+"</td><td>"+storageSetEsc(entry.origin)+"</td><td>"+storageSetNumber(entry.items)+"</td><td"+(entry.parked?' class="storageset-warn"':"")+">"+storageSetNumber(entry.parked)+"</td><td>"+storageSetEsc([].concat(entry.skipped?[entry.skipped]:[],entry.reasons||[],entry.notes||[]).join(", "))+"</td></tr>").join("")
const summary=storageSetNumber(totals.rows)+" rows in "+(report.tables||[]).length+" tables and "+(report.stores||[]).length+" JSON stores. "+storageSetNumber(totals.parked)+" rows or store items cannot be copied as they are and are parked in the migration_orphans table; "+storageSetNumber(totals.replaced)+" values are replaced and their original rows are kept there too."
const notCopied=(report.not_copied||[]).length?'<p class="set-info">Tables LOYA NG does not know, left in the SQLite file: '+storageSetEsc(report.not_copied.join(", "))+".</p>":""
return '<p class="set-info storageset-summary">'+storageSetEsc(summary)+"</p>"+notCopied+'<div class="set-table-wrap"><table class="set-table"><thead><tr><th>Table</th><th>Rows</th><th>Copied</th><th>Orphans</th><th>Replaced</th><th>Converted</th><th>NUL removed</th></tr></thead><tbody>'+(tableRows||'<tr><td colspan="7">No tables.</td></tr>')+'</tbody></table></div><div class="set-table-wrap"><table class="set-table"><thead><tr><th>Store</th><th>From</th><th>Items</th><th>Parked</th><th>Notes</th></tr></thead><tbody>'+(storeRows||'<tr><td colspan="5">No JSON stores.</td></tr>')+"</tbody></table></div>"
}
function storageSetVerifyHtml(journal){
const verify=journal&&journal.verify
if(!verify)return ""
const tables=(verify.tables||[]).length
const stores=(verify.stores||[]).length
if(verify.ok)return '<p class="set-info storageset-ok">Verified: '+tables+" tables and "+stores+" JSON stores match their counts and checksums, "+storageSetNumber(verify.foreign_keys)+" foreign keys hold.</p>"
return '<div class="set-status error">Verification failed: '+storageSetEsc((verify.failures||[]).slice(0,5).join("; "))+"</div>"
}
function storageSetActions(status,requirements,dry){
const current=status||{}
const journal=current.journal||{}
const state=journal.state||""
const busy=!!current.busy
const out={dryRun:false,start:false,startEnabled:false,resume:false,rollback:false,confirm:false,deleteArchive:false,openSecurity:false,password:false,accept:false}
if(busy)return out
if(requirements&&requirements.encrypted){out.openSecurity=true;return out}
if(state==="running"||state==="interrupted"||state==="failed"){out.resume=true;out.rollback=true;out.password=!(requirements&&requirements.backup_password&&requirements.backup_password.remembered);return out}
if(state==="awaiting_confirmation"){out.confirm=current.engine==="postgres";out.rollback=true;return out}
if(current.configured_engine==="postgres"){out.deleteArchive=!!(current.archive&&current.archive.present)&&state==="confirmed";return out}
out.dryRun=true
out.start=true
out.password=!(requirements&&requirements.backup_password&&requirements.backup_password.remembered)
const parked=dry&&dry.totals?storageSetNumber(dry.totals.parked):0
out.accept=!!dry&&!dry.refused&&parked>0
out.startEnabled=!!dry&&!dry.refused&&!!requirements&&storageSetBlockingProblems(requirements).length===0
return out
}
function storageSetButtonsHtml(actions){
const buttons=[]
if(actions.openSecurity)buttons.push('<button type="button" class="set-btn" data-storage-action="open-security">Open Security settings</button>')
if(actions.dryRun)buttons.push('<button type="button" class="set-btn" data-storage-action="dry-run">Dry run</button>')
if(actions.start)buttons.push('<button type="button" class="set-btn primary" data-storage-action="start"'+(actions.startEnabled?"":" disabled")+">Start the move</button>")
if(actions.resume)buttons.push('<button type="button" class="set-btn primary" data-storage-action="resume">Resume</button>')
if(actions.confirm)buttons.push('<button type="button" class="set-btn primary" data-storage-action="confirm">Confirm the move</button>')
if(actions.rollback)buttons.push('<button type="button" class="set-btn danger" data-storage-action="rollback">Roll back to SQLite</button>')
if(actions.deleteArchive)buttons.push('<button type="button" class="set-btn danger" data-storage-action="delete-archive">Delete the archived SQLite copy</button>')
return buttons.length?'<div class="set-row storageset-actions">'+buttons.join("")+"</div>":""
}
function storageSetEngineBoxHtml(status,requirements){
const current=status||{}
const journal=current.journal||null
const rows=['<div class="set-row"><span class="storageset-label">Storage engine</span><span class="storageset-value">'+storageSetEsc(storageSetEngineLabel(current))+"</span></div>",'<div class="set-row"><span class="storageset-label">Encryption at rest</span><span class="storageset-value">'+(current.encrypted?"On (SQLCipher)":"Off")+"</span></div>"]
if(journal&&journal.state)rows.push('<div class="set-row"><span class="storageset-label">Last move</span><span class="storageset-value">'+storageSetEsc(storageSetStateLabel(journal.state))+(journal.updated_at?' <span class="storageset-dim">'+storageSetEsc(storageSetDate(journal.updated_at))+"</span>":"")+"</span></div>")
const fallback=current.fallback?'<div class="set-status error">'+storageSetEsc(current.fallback)+"</div>":""
return '<div class="set-box glass-panel storageset-box"><div class="set-box-title">Database</div><p class="set-info">Where LOYA NG keeps notes, commands, reports, chains, targets and the other stores. SQLite is the default; PostgreSQL runs as a private server inside Data/pg that only LOYA NG uses.</p>'+rows.join("")+fallback+"</div>"
}
function storageSetMoveBoxHtml(state){
const status=state.status||{}
const requirements=state.requirements||null
const journal=status.journal||null
const actions=storageSetActions(status,requirements,state.dry)
const parts=['<div class="set-box-title">Move to PostgreSQL</div>']
const jstate=journal&&journal.state
if(requirements&&requirements.encrypted){
const encrypted=(requirements.problems||[]).find((problem)=>problem&&problem.code==="encrypted")
parts.push('<p class="set-info storageset-choice">'+storageSetEsc(encrypted?encrypted.message:"")+"</p>")
}else if(status.configured_engine==="postgres"&&jstate==="confirmed"){
const archive=status.archive||{}
parts.push('<p class="set-info">This install keeps its data in PostgreSQL since '+storageSetEsc(storageSetDate(journal.confirmed_at||journal.switched_at))+"."+(archive.present?" The SQLite file from before the move is archived as "+storageSetEsc(archive.database||"Note_LOYA_V1.db.pre-postgres")+" with its JSON stores in Data/"+storageSetEsc(archive.stores||"pre-postgres-stores")+" ("+storageSetSize(archive.size)+"). It stays until you delete it.":"")+"</p>")
parts.push('<p class="set-info">Turning encryption at rest on in Settings > Security copies the data back to SQLite first, checks every table and store, encrypts it and then empties the PostgreSQL copy.</p>')
}else if(jstate&&jstate!=="rolled_back"&&jstate!=="confirmed"&&jstate!=="moved_back"){
parts.push(storageSetStepsHtml(journal,status.progress))
parts.push(storageSetProgressHtml(status))
if(journal.error)parts.push('<div class="set-status error">'+storageSetEsc(journal.error)+"</div>")
if(jstate==="interrupted")parts.push('<p class="set-info">LOYA NG closed while the move ran. Nothing changed in SQLite: resume the move, or roll it back.</p>')
if(jstate==="awaiting_confirmation"){
parts.push(storageSetVerifyHtml(journal))
parts.push('<p class="set-info storageset-warning">'+storageSetEsc(status.switch_warning||"")+" Confirm once you checked your data. Confirming renames the old SQLite file to Note_LOYA_V1.db.pre-postgres and keeps it until you delete it. Rolling back returns to the untouched SQLite file; changes made on PostgreSQL since the switch are lost.</p>")
if(status.engine!=="postgres")parts.push('<div class="set-status error">PostgreSQL is not running in this session, so the move cannot be confirmed now.</div>')
}
if(journal.backup)parts.push('<p class="set-info">Backup made first: '+storageSetEsc(String(journal.backup).split(/[\\/]/).pop())+"</p>")
}else{
parts.push('<p class="set-info">Copies every table and JSON store from SQLite into PostgreSQL, with an encrypted backup first, counts and checksums per table, and a check of every foreign key. SQLite and the JSON files stay untouched until you confirm; until then you can roll back. Nothing changes if you never start the move.</p>')
if(jstate==="moved_back")parts.push('<p class="set-info">The data was copied back to SQLite on '+storageSetEsc(storageSetDate(journal.moved_back_at))+" so encryption at rest could be turned on.</p>")
if(jstate==="rolled_back")parts.push('<p class="set-info">The last move was rolled back on '+storageSetEsc(storageSetDate(journal.rolled_back_at))+".</p>")
if(requirements)parts.push(storageSetRequirementsHtml(requirements))
storageSetBlockingProblems(requirements).filter((problem)=>problem.code!=="driver"&&problem.code!=="binaries").forEach((problem)=>parts.push('<div class="set-status error">'+storageSetEsc(problem.message)+"</div>"))
parts.push(storageSetDryRunHtml(state.dry))
}
if(actions.password)parts.push('<div class="set-row"><label class="set-label" for="storageSetPassword">Backup password</label><input type="password" id="storageSetPassword" class="set-input" autocomplete="new-password" placeholder="Used for the backup made first"></div>')
if(actions.accept)parts.push('<div class="set-row"><label class="set-check"><input type="checkbox" id="storageSetAccept"><span>Park the '+storageSetNumber(state.dry.totals.parked)+" rows and store items listed above in migration_orphans</span></label></div>")
parts.push(storageSetButtonsHtml(actions))
parts.push('<div class="set-status'+(state.error?" error":"")+'" id="storageSetStatus">'+storageSetEsc(state.message)+"</div>")
return '<div class="set-box glass-panel storageset-box">'+parts.join("")+"</div>"
}
function storageSetHtml(state){
return storageSetEngineBoxHtml(state.status,state.requirements)+storageSetMoveBoxHtml(state)
}
function storageSetMounted(){
return !!(storageSetState.root&&storageSetState.root.isConnected!==false)
}
function storageSetRender(){
if(!storageSetMounted())return
storageSetState.root.innerHTML=storageSetHtml(storageSetState)
}
function storageSetSay(message,error){
storageSetState.message=message||""
storageSetState.error=!!error
const line=storageSetState.root&&storageSetState.root.querySelector("#storageSetStatus")
if(line){line.textContent=storageSetState.message;line.classList.toggle("error",storageSetState.error)}
}
function storageSetErrorText(error){
return error&&error.message?error.message:String(error||"Failed")
}
function storageSetStopPolling(){
if(storageSetState.timer){clearTimeout(storageSetState.timer);storageSetState.timer=null}
}
function storageSetSchedule(){
storageSetStopPolling()
const status=storageSetState.status||{}
const journal=status.journal||{}
if(status.busy||journal.state==="running")storageSetState.timer=setTimeout(storageSetPoll,1000)
}
function storageSetPoll(){
const token=storageSetState.token
bridgeCall("storage.status").then((status)=>{
if(token!==storageSetState.token||!storageSetMounted())return
const wasBusy=storageSetState.status&&storageSetState.status.busy
storageSetState.status=status
storageSetState.misses=0
if(wasBusy&&!status.busy)return storageSetReload()
storageSetRender()
storageSetSchedule()
}).catch(()=>{
if(token!==storageSetState.token||!storageSetMounted())return
storageSetState.misses+=1
if(storageSetState.misses<60)storageSetState.timer=setTimeout(storageSetPoll,1000)
})
}
function storageSetReload(){
const token=storageSetState.token
return Promise.all([bridgeCall("storage.status"),bridgeCall("storage.requirements")]).then(([status,requirements])=>{
if(token!==storageSetState.token||!storageSetMounted())return
storageSetState.status=status
storageSetState.requirements=requirements
storageSetRender()
storageSetSchedule()
}).catch((error)=>{
if(token!==storageSetState.token||!storageSetMounted())return
storageSetRender()
storageSetSay(storageSetErrorText(error),true)
})
}
function storageSetPasswordValue(){
const field=storageSetState.root&&storageSetState.root.querySelector("#storageSetPassword")
return field?field.value:""
}
function storageSetStartOptions(){
const dry=storageSetState.dry
const options={parked_limit:dry&&dry.totals?storageSetNumber(dry.totals.parked):0}
const password=storageSetPasswordValue()
if(password)options.password=password
return options
}
function storageSetRun(label,call){
if(storageSetState.working)return Promise.resolve()
storageSetState.working=true
storageSetSay(label,false)
return call().then(()=>storageSetReload()).catch((error)=>{storageSetSay(storageSetErrorText(error),true)}).finally(()=>{storageSetState.working=false})
}
function storageSetConfirm(message,options){
if(typeof appConfirm==="function")return appConfirm(message,options||{})
return Promise.resolve(typeof window!=="undefined"&&typeof window.confirm==="function"?window.confirm(message):false)
}
function storageSetRollbackText(preview){
const tables=(preview&&preview.tables)||[]
const stores=(preview&&preview.stores)||[]
if(!preview||!preview.switched)return "Roll the move back? Nothing changed in SQLite, so LOYA NG keeps using it as before."
const changes=tables.map((entry)=>entry.table+" ("+storageSetNumber(entry.rows_then)+" to "+storageSetNumber(entry.rows_now)+" rows)").concat(stores)
return "Roll back to SQLite? LOYA NG returns to the SQLite file from before the move. Changes made on PostgreSQL since the switch are lost"+(changes.length?": "+changes.join(", ")+".":" (none found by row counts and store revisions).")
}
function storageSetAction(action){
if(action==="open-security"){if(typeof setSwitchTab==="function")setSwitchTab("security");return Promise.resolve()}
if(action==="allow-driver")return storageSetRun("Saving",()=>bridgeCall("storage.allow_driver_install"))
if(action==="dry-run")return storageSetRun("Checking the data",()=>bridgeCall("storage.dry_run").then((report)=>{storageSetState.dry=report}))
if(action==="start"){
const dry=storageSetState.dry
const accept=storageSetState.root&&storageSetState.root.querySelector("#storageSetAccept")
if(dry&&dry.totals&&storageSetNumber(dry.totals.parked)>0&&!(accept&&accept.checked)){storageSetSay("Tick the box to accept the parked rows first.",true);return Promise.resolve()}
const options=storageSetStartOptions()
const warning=(storageSetState.status&&storageSetState.status.switch_warning)||""
return storageSetConfirm("Move the data to PostgreSQL now?",{okLabel:"Start the move",bodyHtml:'<p class="set-info">'+storageSetEsc("LOYA NG makes an encrypted backup, copies and verifies every table and store, then switches to PostgreSQL. The app pauses for a moment at the switch. "+warning)+"</p>"}).then((ok)=>ok?storageSetRun("Starting the move",()=>bridgeCall("storage.start",[options])):null)
}
if(action==="resume"){
const options={}
const password=storageSetPasswordValue()
if(password)options.password=password
if(storageSetState.dry&&storageSetState.dry.totals)options.parked_limit=storageSetNumber(storageSetState.dry.totals.parked)
return storageSetRun("Resuming the move",()=>bridgeCall("storage.resume",[options]))
}
if(action==="rollback")return bridgeCall("storage.rollback_preview").catch(()=>null).then((preview)=>storageSetConfirm(storageSetRollbackText(preview),{danger:true,okLabel:"Roll back"})).then((ok)=>ok?storageSetRun("Rolling back",()=>bridgeCall("storage.rollback")):null)
if(action==="confirm")return storageSetConfirm("Confirm the move to PostgreSQL? The old SQLite file is renamed to Note_LOYA_V1.db.pre-postgres and its JSON stores move to Data/pre-postgres-stores. Both stay until you delete them here.",{okLabel:"Confirm"}).then((ok)=>ok?storageSetRun("Confirming",()=>bridgeCall("storage.confirm")):null)
if(action==="delete-archive")return storageSetConfirm("Delete the archived SQLite copy from before the move? This cannot be undone; the backup made at the start of the move stays in Backups.",{danger:true,okLabel:"Delete"}).then((ok)=>ok?storageSetRun("Deleting",()=>bridgeCall("storage.delete_archive")):null)
return Promise.resolve()
}
function storageSetBind(root){
if(root.dataset.storageBound==="1")return
root.dataset.storageBound="1"
root.addEventListener("click",(event)=>{
const button=event.target&&event.target.closest?event.target.closest("[data-storage-action]"):null
if(!button||button.disabled||!root.contains(button))return
storageSetAction(button.dataset.storageAction)
})
}
function storageMountSettings(root){
if(!root)return
storageSetStopPolling()
storageSetState.token+=1
storageSetState.root=root
storageSetState.message=""
storageSetState.error=false
storageSetBind(root)
if(!storageSetState.status)root.innerHTML='<div class="set-box glass-panel storageset-box"><div class="set-box-title">Database</div><div class="set-status">Loading</div></div>'
return storageSetReload()
}
if(typeof module!=="undefined"&&module.exports)module.exports={storageSetEsc,storageSetNumber,storageSetSize,storageSetEngineLabel,storageSetStateLabel,storageSetPercent,storageSetStepsHtml,storageSetProgressHtml,storageSetRequirementRows,storageSetRequirementsHtml,storageSetBlockingProblems,storageSetDryRunHtml,storageSetVerifyHtml,storageSetActions,storageSetButtonsHtml,storageSetEngineBoxHtml,storageSetMoveBoxHtml,storageSetHtml,storageSetRollbackText,STORAGESET_STEPS}
