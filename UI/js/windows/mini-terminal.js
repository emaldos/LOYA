const MINI_TERM_POLL_MIN_MS=100
const MINI_TERM_POLL_MAX_MS=500
const MINI_TERM_POLL_BACKOFF=1.5
const MINI_TERM_BUFFER_MAX=60000
const MINI_TERM_BUFFER_KEEP=45000
const MINI_TERM_STOP_WAIT_MS=1500
const MINI_TERM_SCREEN_RE=/\x1b\[\?(?:1049|1047|47)([hl])/g
let miniTerm={wired:false,options:null,ready:null,timer:null,ticket:0,busy:false,delay:MINI_TERM_POLL_MIN_MS,away:false,jobs:{},stopTimer:null}
function miniTermEl(id){
return document.getElementById(id)
}
function miniTermError(err,fallback){
const message=err&&err.message?err.message:fallback
if(/locked/i.test(message)){miniLock();return}
showToast(message,"error")
}
function miniTermTab(){
return termFindTab(termState.activeId)||null
}
function miniTermShellLabel(shellId){
const shell=termState.shells.find((entry)=>entry.id===shellId)
return shell?shell.label:shellId
}
function miniTermTabLabel(tab){
const project=typeof termBindingFor==="function"?termBindingFor(tab):null
return miniTermTagPrefix(tab)+(tab.label||miniTermShellLabel(tab.shellId))+(project?" ["+project.name+"]":"")+(tab.dead?" (ended)":"")
}
function miniTermTagOf(tab){return tab&&typeof termSessionTag==="function"?termSessionTag(tab):"local"}
function miniTermTagPrefix(tab){
const tag=miniTermTagOf(tab)
return tag==="local"||typeof TERM_TAG_LABELS==="undefined"||!termTagValid(tab.tag)?"":TERM_TAG_LABELS[tag]+": "
}
function miniTermApplyTag(tab,info){
const tag=info?String(info.tag||""):""
if(typeof termTagValid==="function"&&termTagValid(tag))tab.tag=tag
else delete tab.tag
}
function miniTermRenderTag(){
const tag=miniTermTagOf(miniTermTab())
;[miniTermEl("miniTermSession"),miniTermEl("miniTermOutput")].forEach((element)=>{
if(!element||!element.classList)return
;["lab","client"].forEach((name)=>element.classList.toggle("term-tag-"+name,name===tag))
})
const select=miniTermEl("miniTermSession")
if(select)select.title=tag==="local"||typeof TERM_TAG_NOTES==="undefined"?"Session":TERM_TAG_NOTES[tag]
}
function miniTermProjectOf(info){return typeof termProjectFromInfo==="function"?termProjectFromInfo(info):undefined}
function miniTermApplyProject(tab,info){
const project=miniTermProjectOf(info)
if(!project){delete tab.project;return}
const before=tab.project&&tab.project.uid===project.uid?tab.project:null
tab.project=before?Object.assign({},before,{name:project.name,color:project.color,targetId:project.targetId,targetName:project.targetName}):project
}
function miniTermRenderProject(){
const chip=miniTermEl("miniTermProject")
if(!chip)return
const project=typeof termBindingFor==="function"?termBindingFor(miniTermTab()):null
chip.className="pj-pane-chip mini-term-project"+(project?" pj-color-"+project.color:" hidden")
chip.textContent=project?project.name+" / "+(project.targetName||"no target"):""
chip.title=project?"Project "+project.name+". Commands here fill from "+(project.targetName||"the project's target")+", not the live target.":""
}
function miniTermNewState(info){
return {sessionId:info.session_id,shellId:info.shell_id,label:info.label||"",backend:info.backend||"",raw:!!info.raw,cursor:0,fullScreen:false,buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,cols:info.cols||0,rows:info.rows||0}
}
function miniTermAdd(info){
let tab=termFindTab(info.session_id)
if(tab){
tab.label=info.label||tab.label
tab.backend=info.backend||tab.backend
tab.raw=!!info.raw
miniTermApplyProject(tab,info)
miniTermApplyTag(tab,info)
return tab
}
tab=miniTermNewState(info)
miniTermApplyProject(tab,info)
miniTermApplyTag(tab,info)
termState.tabs.push(tab)
return tab
}
function miniTermLoad(){
if(miniTerm.ready)return miniTerm.ready
miniTerm.ready=Promise.all([bridgeCall("miniTerminal.options"),bridgeCall("miniTerminal.sessions")]).then(([options,sessions])=>{
if(miniState.locked)return null
miniTerm.options=options||{}
termState.shells=miniTerm.options.shells||[]
termState.platform=miniTerm.options.platform||""
termState.commandClickAction=miniTerm.options.command_click_action||"copy"
termState.commandRunConfirm=termStricterConfirm(miniTerm.options.command_run_confirm,miniTerm.options.snippet_run_confirm)
termState.runDestination=miniTerm.options.run_destination||"active"
termState.confirmMultilinePaste=miniTerm.options.confirm_multiline_paste!==false
miniTermRenderShells()
miniTermMerge(sessions)
if(!miniTermTab()&&termState.tabs.length)miniTermSelect(termState.tabs[termState.tabs.length-1].sessionId)
miniTermRender()
return true
}).catch((err)=>{miniTerm.ready=null;if(/locked/i.test(String(err&&err.message||err)))miniLock();else console.error("mini terminal load failed",err);return null})
return miniTerm.ready
}
function miniTermMerge(sessions){
const live=(sessions||[]).map((info)=>miniTermAdd(info).sessionId)
termState.tabs=termState.tabs.filter((tab)=>live.indexOf(tab.sessionId)>=0||tab.sessionId===termState.activeId)
miniTermRenderSessions()
}
function miniTermRefreshSessions(){
if(miniState.locked)return Promise.resolve()
return bridgeCall("miniTerminal.sessions").then((sessions)=>{
if(miniState.locked)return
miniTermMerge(sessions)
if(!miniTermTab()&&termState.tabs.length)miniTermSelect(termState.tabs[0].sessionId)
}).catch(()=>{})
}
function miniTermFillSelect(select,entries,value){
const signature=JSON.stringify([entries,value])
if(select.dataset.signature===signature)return
select.dataset.signature=signature
select.textContent=""
entries.forEach(([id,label])=>{
const option=document.createElement("option")
option.value=id
option.textContent=label
select.appendChild(option)
})
select.value=value
}
function miniTermRenderShells(){
const select=miniTermEl("miniTermShell")
const ids=termState.shells.map((shell)=>shell.id)
miniTermFillSelect(select,termState.shells.map((shell)=>[shell.id,shell.label]),ids.indexOf(select.value)>=0?select.value:ids[0]||"")
}
function miniTermRenderSessions(){
const entries=termState.tabs.map((tab)=>[tab.sessionId,miniTermTabLabel(tab)])
miniTermFillSelect(miniTermEl("miniTermSession"),entries.length?entries:[["","No session"]],miniTermTab()?termState.activeId:entries.length?entries[0][0]:"")
miniTermRenderProject()
miniTermRenderTag()
}
function miniTermSelect(sessionId){
if(termState.activeId===sessionId){miniTermSync();return}
miniTermStop()
termState.activeId=sessionId
miniTermRenderSessions()
miniTermRender()
miniTermSync()
}
function miniTermGrid(){
const out=miniTermEl("miniTermOutput")
if(!out||!out.clientWidth)return {cols:0,rows:0}
return termGridForBox({width:out.clientWidth-20,height:out.clientHeight-16},termMeasureCell(out))||{cols:0,rows:0}
}
function miniTermCreate(){
const grid=miniTermGrid()
return bridgeCall("miniTerminal.create",[miniTermEl("miniTermShell").value||"",grid.cols,grid.rows]).then((info)=>{
if(miniState.locked)throw new Error("LOYA NG is locked.")
const tab=miniTermAdd(info)
miniTermSelect(tab.sessionId)
miniTermName(tab)
return tab
})
}
function miniTermName(tab){
return bridgeCall("miniTerminal.session_name",[tab.sessionId]).then((name)=>{
if(miniState.locked||!name||!name.label||!termFindTab(tab.sessionId))return
tab.label=name.label
miniTermRenderSessions()
}).catch(()=>{})
}
function miniTermUsable(tab){
return !!tab&&!tab.dead&&!tab.raw&&!tab.fullScreen
}
function miniTermEnsure(destination){
return miniTermLoad().then(()=>{
if(miniState.locked)throw new Error("LOYA NG is locked.")
const tab=miniTermTab()
if(destination!=="new"&&miniTermUsable(tab))return tab
return miniTermCreate()
})
}
function miniTermWanted(){
const tab=miniTermTab()
return miniState.tab==="terminal"&&!miniState.locked&&!miniState.collapsed&&!miniTerm.away&&!document.hidden&&!!tab&&!tab.dead
}
function miniTermStop(){
if(miniTerm.timer)clearTimeout(miniTerm.timer)
miniTerm.timer=null
miniTerm.busy=false
miniTerm.ticket++
}
function miniTermSync(){
if(!miniTermWanted()){miniTermStop();return}
if(miniTerm.timer||miniTerm.busy)return
miniTerm.delay=MINI_TERM_POLL_MIN_MS
miniTermTick()
}
function miniTermWake(){
miniTerm.delay=MINI_TERM_POLL_MIN_MS
if(miniTerm.timer){clearTimeout(miniTerm.timer);miniTerm.timer=null}
miniTermSync()
}
function miniTermSchedule(){
if(!miniTermWanted()||miniTerm.timer)return
miniTerm.timer=setTimeout(miniTermTick,miniTerm.delay)
}
function miniTermTick(){
miniTerm.timer=null
if(!miniTermWanted()||miniTerm.busy)return Promise.resolve(false)
const tab=miniTermTab()
const ticket=miniTerm.ticket
miniTerm.busy=true
return bridgeCall("miniTerminal.output",[tab.sessionId,tab.cursor]).then((result)=>{
if(ticket!==miniTerm.ticket||miniState.locked)return false
miniTerm.busy=false
miniTermReceive(tab,result||{})
miniTerm.delay=result&&result.text?MINI_TERM_POLL_MIN_MS:Math.min(MINI_TERM_POLL_MAX_MS,Math.round(miniTerm.delay*MINI_TERM_POLL_BACKOFF))
miniTermSchedule()
return true
}).catch((err)=>{
if(ticket!==miniTerm.ticket)return false
miniTerm.busy=false
miniTerm.delay=MINI_TERM_POLL_MAX_MS
if(/locked/i.test(String(err&&err.message||err)))miniLock()
else miniTermSchedule()
return false
})
}
function miniTermReceive(tab,result){
if(result.reset){
termResetTabOutput(tab)
tab.fullScreen=false
}
tab.cursor=result.cursor||0
tab.raw=!!result.raw
if(result.cols)tab.cols=result.cols
if(result.text)miniTermAppend(tab,result.text)
const ended=!result.alive&&!tab.dead
if(ended)miniTermHandleEnd(tab)
else miniTermSettle(tab)
if(tab!==miniTermTab())return
if(result.text||result.reset||ended)miniTermRender()
else miniTermRenderStatus()
}
function miniTermSettle(tab){
const job=termQuietJob(tab)
if(!job)return Promise.resolve(false)
job.settling=true
return bridgeCall("miniTerminal.settle",[tab.sessionId,job.jobId]).then((row)=>{
job.settling=false
if(!row||tab.activeJob!==job||miniState.locked)return false
if(row.exit_code!==null&&row.exit_code!==undefined){miniTermResolve(tab,{jobId:job.jobId,exitCode:row.exit_code,cwd:row.cwd||""})}
else{
delete miniTerm.jobs[job.jobId]
tab.activeJob=null
tab.continuation=null
tab.lastExitCode=null
tab.noExitCode=true
}
if(tab===miniTermTab())miniTermRenderStatus()
return true
}).catch(()=>{job.settling=false;return false})
}
function miniTermHandleEnd(tab){
tab.dead=true
tab.fullScreen=false
if(tab.activeJob)delete miniTerm.jobs[tab.activeJob.jobId]
tab.activeJob=null
tab.continuation=null
tab.visible=(tab.buffer?tab.buffer+"\n":"")+"[process exited]\n"
tab.pendingRaw=""
tab.buffer=tab.visible
miniTermRenderSessions()
}
function miniTermNoteScreen(tab,text){
MINI_TERM_SCREEN_RE.lastIndex=0
let match
while((match=MINI_TERM_SCREEN_RE.exec(text))!==null)tab.fullScreen=match[1]==="h"
}
function miniTermAppend(tab,text){
termNoteConsole(tab,(tab.pendingRaw||"").slice(-16)+text)
termNoteJobPrompt(tab)
const incoming=(tab.pendingRaw||"")+text
miniTermNoteScreen(tab,incoming)
const clearEnd=termLastClearEnd(incoming)
if(clearEnd>=0){
const results=termExtractJobResults(incoming.slice(0,clearEnd))
termResetTabOutput(tab)
results.forEach((result)=>miniTermResolve(tab,result))
tab.pendingRaw=incoming.slice(clearEnd)
}else tab.pendingRaw=incoming
termReopenRepaintedLine(tab)
const lastBreak=tab.pendingRaw.lastIndexOf("\n")
let complete=""
if(lastBreak>=0){complete=tab.pendingRaw.slice(0,lastBreak+1);tab.pendingRaw=tab.pendingRaw.slice(lastBreak+1)}
else if(tab.pendingRaw.length>MINI_TERM_BUFFER_KEEP){complete=tab.pendingRaw;tab.pendingRaw=""}
const results=complete?termExtractJobResults(complete):[]
if(complete)tab.visible=(tab.visible||"")+termCleanComplete(tab,complete)
if(complete.indexOf("\x1b[")>=0)tab.visible=termApplyRedraw(tab.visible)
results.forEach((result)=>miniTermResolve(tab,result))
miniTermCheckPrompt(tab)
termReopenRepaintedLine(tab)
miniTermTrim(tab)
tab.buffer=(tab.visible||"")+termPendingVisible(tab)
}
function miniTermTrim(tab){
if(tab.visible.length<=MINI_TERM_BUFFER_MAX)return
const from=tab.visible.length-MINI_TERM_BUFFER_KEEP
const line=tab.visible.indexOf("\n",from)
const cut=line>=0?line+1:from
tab.visible=tab.visible.slice(cut)
if(tab.activeJob)tab.activeJob.startIdx=Math.max(0,tab.activeJob.startIdx-cut)
}
function miniTermCheckPrompt(tab){
const job=tab.activeJob
if(!job||!job.promptPlain||!job.echoLines||termShellFamily(tab.shellId)!=="posix")return
if(termEmulateLine(tab.pendingRaw||"",tab.cols).plain.trimEnd()!==job.promptPlain)return
let exitCode=130
if(!job.interrupted){
const since=String(tab.visible||"").slice(Math.max(0,job.startIdx||0)).replace(TERM_ANSI_SGR_RE,"").replace(TERM_ANSI_OTHER_RE,"")
const refused=TERM_SHELL_DIAG_RE.exec(since)
if(!refused)return
exitCode=/^-?zsh$/i.test(refused[1])?1:2
}
miniTermResolve(tab,{jobId:job.jobId,exitCode,cwd:tab.cwd||""})
}
function miniTermResolve(tab,result){
tab.noExitCode=false
tab.lastExitCode=result.exitCode
if(result.cwd)tab.cwd=result.cwd
const job=tab.activeJob
const bytes=job&&job.jobId===result.jobId?Math.max(0,(tab.visible||"").length-(job.startIdx||0)):0
if(job&&job.jobId===result.jobId){tab.activeJob=null;tab.continuation=null}
if(!miniTerm.jobs[result.jobId])return
delete miniTerm.jobs[result.jobId]
bridgeCall("miniTerminal.finish",[result.jobId,result.exitCode,result.cwd||"",bytes]).catch(()=>{})
}
function miniTermRender(){
const out=miniTermEl("miniTermOutput")
const tab=miniTermTab()
const follow=out.scrollHeight-out.scrollTop-out.clientHeight<24
out.innerHTML=tab&&!miniState.locked?termAnsiToHtml(tab.buffer):""
if(follow)out.scrollTop=out.scrollHeight
miniTermRenderStatus()
}
function miniTermRenderStatus(){
const tab=miniTermTab()
const full=!!tab&&!tab.dead&&(tab.raw||tab.fullScreen)
miniTermEl("miniTermNotice").classList.toggle("hidden",!full)
miniTermEl("miniTermDot").classList.toggle("active",!!tab&&!!tab.activeJob)
miniTermEl("miniTermState").textContent=!tab?"No session":tab.dead?"Ended":tab.activeJob?"Running":termExitLabel(tab.lastExitCode)||(tab.noExitCode?"No exit code":"Ready")
miniTermEl("miniTermCwd").textContent=tab?tab.cwd||miniTermTabLabel(tab):""
miniTermEl("miniTermStopBtn").disabled=!tab||tab.dead||full
miniTermEl("miniTermOpenBtn").disabled=!tab||tab.dead
miniTermEl("miniTermInput").disabled=full
miniTermEl("miniTermRunBtn").disabled=full
}
function miniTermResetOutput(tab){
termResetKeepPrompt(tab)
}
function miniTermClear(){
const tab=miniTermTab()
if(!tab)return
miniTermResetOutput(tab)
miniTermRender()
}
function miniTermSend(tab,jobId,command,line,source){
miniTerm.jobs[jobId]=true
return bridgeCall("miniTerminal.run",[tab.sessionId,jobId,command,line,source||"terminal"]).then(()=>{miniTermWake();return tab.sessionId}).catch((err)=>{
delete miniTerm.jobs[jobId]
if(tab.activeJob&&tab.activeJob.jobId===jobId){tab.activeJob=null;tab.continuation=null}
throw err
})
}
function miniTermSubmitTo(tab,text,source){
miniNoteActivity()
if(!text.trim())return bridgeCall("miniTerminal.press",[tab.sessionId,"enter"]).then(()=>{miniTermWake();return tab.sessionId})
termRecordCommandHistory(tab,text)
const open=tab.continuation&&tab.activeJob&&tab.activeJob.jobId===tab.continuation.jobId?tab.continuation:null
const jobId=open?open.jobId:termNewJobId()
const whole=open?open.text+"\n"+text:text
if(open)tab.activeJob.command=whole
else{
tab.noExitCode=false
tab.continuation=null
if(termIsClearCommand(text))miniTermResetOutput(tab)
tab.activeJob={jobId,command:text,startIdx:(tab.visible||"").length,startedAt:Date.now(),exitCode:null,endedAt:null,endIdx:null}
}
const payload=termJobPayload(tab,whole,jobId)
const line=termConsoleKeys(tab,open?payload.slice(whole.length-text.length):payload)+termSubmitNewline(tab.shellId,tab)
miniTermRenderStatus()
return miniTermSend(tab,jobId,whole,line,source)
}
function miniTermSubmit(){
const input=miniTermEl("miniTermInput")
const text=input.value
if(input.disabled||miniState.locked)return Promise.resolve(null)
input.value=""
miniTermFitInput()
return miniTermEnsure("active").then((tab)=>miniTermSubmitTo(tab,text,"terminal")).catch((err)=>{
if(!input.value&&!miniState.locked){input.value=text;miniTermFitInput()}
miniTermError(err,"The command was not sent.")
return null
})
}
function miniTermRunText(text,meta){
const destination=(meta&&meta.destination)||termState.runDestination||"active"
miniSwitchTab("terminal")
return miniTermEnsure(destination).then((tab)=>miniTermSubmitTo(tab,text,(meta&&meta.source)||"command"))
}
function miniTermDestinationLabel(destination){
if(destination==="new")return "a new terminal session"
const tab=miniTermTab()
return miniTermUsable(tab)?miniTermTabLabel(tab):"a new terminal session"
}
function miniTermDispatch(text,meta){
if(miniState.locked||!text.trim())return Promise.resolve(null)
return miniTermLoad().then((ready)=>{
if(ready===null||miniState.locked)return null
const risks=termCommandRisks(text,meta)
const destination=(meta&&meta.destination)||termState.runDestination
if(!termShouldConfirmRun(termState.commandRunConfirm,risks))return miniTermRunText(text,meta)
return appConfirm(risks.length?"Run this command?":"Run this command in the terminal?",{okLabel:"Run",cancelLabel:"Cancel",wide:true,danger:risks.length>0,bodyHtml:termRunConfirmHtml(text,risks,miniTermDestinationLabel(destination))}).then((ok)=>ok&&!miniState.locked?miniTermRunText(text,meta):null)
}).catch((err)=>{miniTermError(err,"The command was not sent.");return null})
}
function miniTermStage(text){
miniSwitchTab("terminal")
const input=miniTermEl("miniTermInput")
input.value=text
miniTermFitInput()
input.focus()
return miniTermLoad()
}
function miniTermPress(key){
const tab=miniTermTab()
if(!tab||tab.dead)return Promise.resolve(false)
if(key==="interrupt"&&tab.activeJob)tab.activeJob.interrupted=true
if(key==="interrupt"&&tab.activeJob&&tab.continuation&&tab.continuation.jobId===tab.activeJob.jobId){if(termShellFamily(tab.shellId)==="powershell"){delete miniTerm.jobs[tab.activeJob.jobId];tab.activeJob=null}tab.continuation=null}
return bridgeCall("miniTerminal.press",[tab.sessionId,key]).then((ok)=>{miniTermWake();return ok}).catch((err)=>{miniTermError(err,"The key was not sent.");return false})
}
function miniTermStopCommand(){
const tab=miniTermTab()
if(!tab||tab.dead)return Promise.resolve(false)
const jobId=tab.activeJob?tab.activeJob.jobId:""
return miniTermPress("interrupt").then((sent)=>{
if(!jobId)return sent
if(miniTerm.stopTimer)clearTimeout(miniTerm.stopTimer)
miniTerm.stopTimer=setTimeout(()=>{miniTerm.stopTimer=null;miniTermOfferEnd(tab,jobId)},MINI_TERM_STOP_WAIT_MS)
return sent
})
}
function miniTermOfferEnd(tab,jobId){
if(miniState.locked||tab.dead||!tab.activeJob||tab.activeJob.jobId!==jobId)return Promise.resolve(false)
return appConfirm("The command is still running.",{okLabel:"End session",cancelLabel:"Keep running",danger:true,bodyHtml:'<p>This shell did not react to Ctrl+C. Ending its session stops the command.</p><pre class="term-run-preview">'+termEscapeHtml(tab.activeJob.command)+"</pre>"}).then((ok)=>{
if(!ok||miniState.locked)return false
return bridgeCall("miniTerminal.end",[tab.sessionId]).then(()=>{miniTermWake();return true})
}).catch((err)=>{miniTermError(err,"The session was not ended.");return false})
}
function miniTermOpenInMain(){
const tab=miniTermTab()
if(!tab)return Promise.resolve(false)
return miniQuickSaveNow().catch(()=>{}).then(()=>bridgeCall("miniTerminal.open_in_main",[tab.sessionId])).then((ok)=>{
if(ok)miniTermAway()
else showToast("Could not open the main window.","error")
return ok
}).catch((err)=>{miniTermError(err,"Could not open the main window.");return false})
}
function miniTermAway(){
miniTerm.away=true
miniTermSync()
}
function miniTermBack(){
if(!miniTerm.away||document.hidden)return
miniTerm.away=false
miniTerm.ready=null
miniTermShown()
}
function miniTermRecall(direction){
const tab=miniTermTab()
const input=miniTermEl("miniTermInput")
if(!tab||!tab.history.length)return
if(direction<0)tab.historyIdx=tab.historyIdx===null?tab.history.length-1:Math.max(0,tab.historyIdx-1)
else{
if(tab.historyIdx===null)return
tab.historyIdx=tab.historyIdx>=tab.history.length-1?null:tab.historyIdx+1
}
input.value=tab.historyIdx===null?"":tab.history[tab.historyIdx]
input.setSelectionRange(input.value.length,input.value.length)
miniTermFitInput()
}
function miniTermFitInput(){
const input=miniTermEl("miniTermInput")
input.rows=Math.max(1,Math.min(4,input.value.split("\n").length))
}
function miniTermSelectionText(){
const selection=window.getSelection?window.getSelection():null
const out=miniTermEl("miniTermOutput")
return selection&&!selection.isCollapsed&&out.contains(selection.anchorNode)?String(selection):""
}
function miniTermKeydown(e){
const input=miniTermEl("miniTermInput")
if(e.isComposing)return
if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();miniTermSubmit();return}
if(e.key==="Escape"){e.preventDefault();input.value="";miniTermFitInput();const tab=miniTermTab();if(tab)tab.historyIdx=null;return}
if(e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.shiftKey){
const key=String(e.key).toLowerCase()
if(key==="c"&&input.selectionStart===input.selectionEnd){
e.preventDefault()
const selected=miniTermSelectionText()
if(selected)miniCopy(selected)
else{input.value="";miniTermFitInput();miniTermPress("interrupt")}
return
}
if(key==="l"){e.preventDefault();miniTermClear();return}
if(key==="d"){e.preventDefault();miniTermPress("eof");return}
if(key==="z"&&!input.value){e.preventDefault();miniTermPress("suspend")}
return
}
if(e.altKey||e.metaKey||e.shiftKey)return
if(e.key==="ArrowUp"&&termHistoryCanRecall(input.value,input.selectionStart,input.selectionEnd,-1)){e.preventDefault();miniTermRecall(-1)}
else if(e.key==="ArrowDown"&&termHistoryCanRecall(input.value,input.selectionStart,input.selectionEnd,1)){e.preventDefault();miniTermRecall(1)}
}
function miniTermInsert(text){
const input=miniTermEl("miniTermInput")
const start=input.selectionStart
input.value=input.value.slice(0,start)+text+input.value.slice(input.selectionEnd)
input.setSelectionRange(start+text.length,start+text.length)
miniTermFitInput()
input.focus()
}
function miniTermPaste(e){
const data=e.clipboardData
const text=data?data.getData("text"):""
if(!text||!termState.confirmMultilinePaste||!/[\r\n]/.test(text.trim()))return Promise.resolve(false)
e.preventDefault()
const count=text.split(/\r?\n/).length
return appConfirm("Paste "+count+" lines into the terminal?",{okLabel:"Paste",cancelLabel:"Cancel",wide:true,danger:true,bodyHtml:termPastePreviewHtml(text)}).then((ok)=>{
if(ok&&!miniState.locked)miniTermInsert(text)
return ok
})
}
function miniTermLock(){
miniTermStop()
if(miniTerm.stopTimer)clearTimeout(miniTerm.stopTimer)
miniTerm.stopTimer=null
miniTerm.ready=null
miniTerm.options=null
termState.tabs=[]
termState.activeId=null
miniTermEl("miniTermOutput").innerHTML=""
miniTermEl("miniTermInput").value=""
miniTermEl("miniTermCwd").textContent=""
miniTermRenderSessions()
document.querySelectorAll(".confirm-overlay .confirm-cancel").forEach((button)=>button.click())
}
function miniTermShown(){
if(miniState.tab!=="terminal"){miniTermSync();return Promise.resolve()}
return miniTermLoad().then(()=>{
miniTermRender()
miniTermSync()
})
}
function miniTermLiveTick(){
if(miniState.tab!=="terminal"||miniState.collapsed||miniTerm.away||document.hidden)return
if(!miniTerm.ready){miniTermShown();return}
miniTermRefreshSessions()
}
function miniTermWire(){
if(miniTerm.wired)return
miniTerm.wired=true
miniTermEl("miniTermSession").addEventListener("change",(e)=>{if(e.target.value)miniTermSelect(e.target.value)})
miniTermEl("miniTermNewBtn").addEventListener("click",()=>miniTermLoad().then(()=>miniTermCreate()).then(()=>miniTermEl("miniTermInput").focus()).catch((err)=>miniTermError(err,"Could not start a session.")))
miniTermEl("miniTermStopBtn").addEventListener("click",miniTermStopCommand)
miniTermEl("miniTermClearBtn").addEventListener("click",miniTermClear)
miniTermEl("miniTermOpenBtn").addEventListener("click",miniTermOpenInMain)
miniTermEl("miniTermNoticeBtn").addEventListener("click",miniTermOpenInMain)
miniTermEl("miniTermRunBtn").addEventListener("click",miniTermSubmit)
const input=miniTermEl("miniTermInput")
input.addEventListener("keydown",miniTermKeydown)
input.addEventListener("paste",miniTermPaste)
input.addEventListener("input",miniTermFitInput)
miniTermEl("miniTermOutput").addEventListener("keydown",(e)=>{
if(!e.ctrlKey||e.altKey||e.metaKey||e.shiftKey||String(e.key).toLowerCase()!=="c")return
e.preventDefault()
const selected=miniTermSelectionText()
if(selected)miniCopy(selected)
else miniTermPress("interrupt")
})
;["mousemove","mousedown","keydown"].forEach((name)=>document.addEventListener(name,miniTermBack,{passive:true,capture:true}))
window.addEventListener("focus",miniTermBack)
document.addEventListener("visibilitychange",()=>{miniTermBack();miniTermSync()})
}
