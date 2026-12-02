const TERM_MINI_SETTLE_MS=1500
let termMiniQueue=Promise.resolve()
function termMiniNeedsWorkspace(){
const workspace=termState.workspace
return !termState.tabs.length&&!termState.workspaceRestored&&!!workspace&&Array.isArray(workspace.panes)&&workspace.panes.some(Boolean)
}
function termMiniAddTab(info){
if(termFindTab(info.session_id))return
const previous=termState.activeId
termAddSessionTab(info.session_id,info.shell_id,undefined,{cols:info.cols||0,rows:info.rows||0,name:info.auto?"":info.label||"",autoLabel:info.auto?info.label:""})
const tab=termFindTab(info.session_id)
if(tab&&info.project_uid&&!tab.project&&typeof termProjectFromInfo==="function"){tab.project=termProjectFromInfo(info);termRenderTabs()}
if(tab&&tab.label!==info.label)bridgeCall("terminal.rename",[info.session_id,tab.label]).catch(()=>{})
if(previous&&termFindTab(previous))termActivateTab(previous)
}
function termMiniEnqueue(step){
termMiniQueue=termMiniQueue.then(step).catch((err)=>console.error("mini terminal hand over failed",err))
return termMiniQueue
}
function termMiniEnsure(info){
if(termFindTab(info.session_id))return Promise.resolve()
const ready=termMiniNeedsWorkspace()?Promise.resolve(termRestoreWorkspaceOrNew()):Promise.resolve()
return ready.then(()=>termMiniAddTab(info))
}
function termMiniAdopt(info){
return termMiniEnqueue(()=>termMiniEnsure(info))
}
function termMiniBeginJob(info,job){
const tab=termFindTab(info.session_id)
if(!tab||tab.emulator)return
termRecordCommandHistory(tab,job.command)
const open=typeof termLineIsOpen==="function"?termLineIsOpen(tab.shellId,job.command):termShellFamily(tab.shellId)==="posix"&&termPosixLineState(job.command).open
if(termShellFamily(tab.shellId)==="cmd")termCmdJobLine(tab,job.command,job.job_key)
const continuation=open?{jobId:job.job_key,text:job.command}:null
if(tab.activeJob&&tab.activeJob.jobId===job.job_key){
tab.continuation=continuation
tab.activeJob.command=job.command
const record=(tab.jobHistory||[]).find((entry)=>entry.jobId===job.job_key)
if(record)record.command=job.command
termInvalidateRender(tab)
return
}
termSupersedeActiveJob(tab)
tab.continuation=continuation
if(termIsClearCommand(job.command))termResetTabOutput(tab)
tab.activeJob={jobId:job.job_key,command:job.command,startIdx:tab.buffer.length,startedAt:Date.now(),exitCode:null,endedAt:null,endIdx:null}
termRecordJobOffset(tab,tab.activeJob)
termRenderTabs()
if(tab.sessionId===termState.activeId)termUpdateStatusBar()
termStartPolling()
termWakePolling()
setTimeout(()=>termMiniSettleJob(tab,job.job_key),TERM_MINI_SETTLE_MS)
}
function termMiniSettleJob(tab,jobKey){
const waiting=()=>!!tab.activeJob&&tab.activeJob.jobId===jobKey
if(!waiting())return Promise.resolve(false)
return bridgeCall("terminal.job_get",[jobKey]).then((row)=>{
if(!row||row.exit_code===null||row.exit_code===undefined||!waiting())return false
termResolveJob(tab,{jobId:jobKey,exitCode:row.exit_code,cwd:row.cwd||""})
return true
}).catch(()=>false)
}
function termMiniJobStarted(info,job){
return termMiniEnqueue(()=>termMiniEnsure(info).then(()=>termMiniBeginJob(info,job)))
}
function termMiniInterrupted(info){
const tab=termFindTab(info.session_id)
if(tab&&tab.activeJob)tab.activeJob.interrupted=true
if(tab&&typeof termCancelContinuation==="function")termCancelContinuation(tab)
}
function termMiniEnded(info){
return termMiniEnqueue(()=>{if(termFindTab(info.session_id))termCloseTab(info.session_id,true)})
}
function termMiniReveal(info){
return termMiniEnqueue(()=>termMiniEnsure(info).then(()=>{
if(!termState.open)termOpenPanel()
else termStartPolling()
termActivateTab(info.session_id)
}))
}
