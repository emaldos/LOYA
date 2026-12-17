const TERM_LISTENER_POLL_MS=1200
const termListenerState={cursor:0,timer:null}
function termListenerGrid(){
const pane=typeof termFocusedPane==="function"?termFocusedPane():null
const grid=typeof termCurrentGrid==="function"?termCurrentGrid(pane):null
return {cols:grid?grid.cols:0,rows:grid?grid.rows:0}
}
function termListenerAdoptSession(res){
if(typeof termShowPanelOnly==="function")termShowPanelOnly()
const grid=termListenerGrid()
termAddSessionTab(res.session_id,"proc",undefined,{autoLabel:res.label,cols:grid.cols,rows:grid.rows})
const tab=typeof termFindTab==="function"?termFindTab(res.session_id):null
if(tab)tab.listener={listenerId:res.listener_id,port:res.port,tool:res.tool,toolLabel:res.tool_label,projectUid:res.project_uid||""}
return tab
}
function termListenerMenuItems(tab){
if(!tab||!tab.listener)return []
return [{label:"Reverse shell upgrade…",icon:"command-line",title:"Insert the PTY upgrade commands into this session",fn:()=>LoyaTermListeners.shellUpgrade(tab.sessionId)}]
}
function termListenerPollStart(){
if(termListenerState.timer)return
termListenerState.timer=setInterval(termListenerPollTick,TERM_LISTENER_POLL_MS)
}
function termListenerPollStop(){
if(!termListenerState.timer)return
clearInterval(termListenerState.timer)
termListenerState.timer=null
}
function termListenerPollTick(){
if(typeof bridgeResolve==="function"&&!bridgeResolve("terminal.listener_poll")){termListenerPollStop();return}
bridgeCall("terminal.listener_poll",[termListenerState.cursor]).then((res)=>{
if(!res)return
termListenerState.cursor=res.cursor||termListenerState.cursor
;(res.events||[]).forEach(termListenerShowEvent)
bridgeCall("terminal.listener_list").then((list)=>{if(!Array.isArray(list)||!list.some((item)=>!item.ended))termListenerPollStop()}).catch(()=>{})
}).catch(()=>{})
}
function termListenerShowEvent(event){
const open=()=>{if(typeof termActivateTab==="function"&&termFindTab(event.session_id)){if(!termState.open&&typeof termOpenPanel==="function")termOpenPanel();termActivateTab(event.session_id)}}
showToast(event.message,event.out_of_scope?"error":"success",{kind:"jobs"},{action:{label:"Open",onClick:open}})
if(event.out_of_scope&&typeof showStatusIsland==="function")showStatusIsland("Listener connection out of scope: "+event.ip)
}
const LoyaTermListeners={
open(){return this.openStart()},
openStart(){
return bridgeCall("terminal.listener_tools").then((tools)=>{
if(!tools||!tools.available){showToast((tools&&tools.message)||"No listener tool is installed.","error");return null}
const options=tools.tools.filter((tool)=>tool.available).map((tool)=>'<option value="'+termEscapeHtml(tool.id)+'"'+(tool.id===tools.default?" selected":"")+'>'+termEscapeHtml(tool.label)+" ("+termEscapeHtml(tool.binary)+")</option>").join("")
const binding=typeof termActiveBinding==="function"?termActiveBinding():null
const scopeNote=binding?'<div class="term-listener-scope">Connections are checked against <strong>'+termEscapeHtml(binding.name||"this project")+'</strong> and logged to its timeline.</div>':'<div class="term-listener-scope term-listener-scope-none">No project is bound to the active session, so connections are logged to the audit log only.</div>'
const el=document.createElement("div")
el.className="term-fanout-modal term-listener-modal glass-panel"
el.innerHTML='<div class="term-fanout-title">Start a listener</div><div class="term-fanout-note">Opens a named session running the listener. You are notified when a connection arrives.</div><div class="term-listener-row"><label class="term-listener-field"><span>Port</span><input type="number" id="termListenerPort" min="1" max="65535" value="4444" inputmode="numeric"></label><label class="term-listener-field"><span>Tool</span><select id="termListenerTool">'+options+'</select></label></div>'+scopeNote+'<div class="term-fanout-actions"><button type="button" id="termListenerCancel">Cancel</button><button type="button" class="term-fanout-run" id="termListenerGo">Start listener</button></div>'
openModal(el)
el.querySelector("#termListenerCancel").addEventListener("click",()=>closeModal())
const go=el.querySelector("#termListenerGo")
const submit=()=>{
const port=parseInt(el.querySelector("#termListenerPort").value,10)
if(!(port>0&&port<65536)){showToast("Enter a port between 1 and 65535.","error");return}
go.disabled=true
this.start(port,el.querySelector("#termListenerTool").value,binding).then((tab)=>{if(tab)closeModal();else go.disabled=false}).catch((err)=>{go.disabled=false;showToast(err&&err.message?err.message:"Could not start the listener","error")})
}
go.addEventListener("click",submit)
el.querySelector("#termListenerPort").addEventListener("keydown",(e)=>{if(e.key==="Enter"){e.preventDefault();submit()}})
return el
}).catch((err)=>{showToast(err&&err.message?err.message:"Listeners are not available here.","error");return null})
},
start(port,tool,binding){
const uid=binding&&binding.uid?binding.uid:""
const target=binding&&binding.targetId?binding.targetId:""
return bridgeCall("terminal.listener_start",[port,tool||"",uid,target]).then((res)=>{
if(!res)return null
const tab=termListenerAdoptSession(res)
termListenerPollStart()
showToast(res.tool_label+" listening on port "+res.port,undefined,{kind:"jobs"})
return tab
})
},
shellUpgrade(sessionId){
const tab=typeof termFindTab==="function"?termFindTab(sessionId):null
const grid=termListenerGrid()
return bridgeCall("terminal.listener_shell_upgrade",[grid.rows,grid.cols,""]).then((steps)=>{
if(!Array.isArray(steps))return null
const rows=steps.map((step,index)=>{
const where=step.on==="remote"?'<span class="term-upg-where term-upg-remote">remote</span>':'<span class="term-upg-where term-upg-local">local</span>'
const body=step.text?'<code>'+termEscapeHtml(step.text)+'</code><button type="button" class="term-upg-insert" data-step="'+index+'">Insert</button>':'<span class="term-upg-key">Press Ctrl+Z</span>'
return '<li class="term-upg-step">'+where+'<div class="term-upg-body">'+body+'<div class="term-upg-note">'+termEscapeHtml(step.note||"")+'</div></div></li>'
}).join("")
const el=document.createElement("div")
el.className="term-fanout-modal term-upgrade-modal glass-panel"
el.innerHTML='<div class="term-fanout-title">Reverse shell upgrade</div><div class="term-fanout-note">Each line is placed in the input for you to review. Nothing runs on the remote host until you press Enter.</div><ol class="term-upg-list">'+rows+'</ol><div class="term-fanout-actions"><button type="button" id="termUpgDone">Close</button></div>'
openModal(el)
el.querySelector("#termUpgDone").addEventListener("click",()=>closeModal())
Array.prototype.forEach.call(el.querySelectorAll(".term-upg-insert"),(btn)=>btn.addEventListener("click",()=>{
if(tab&&typeof termActivateTab==="function")termActivateTab(tab.sessionId)
termListenerInsertInput(steps[Number(btn.dataset.step)].text)
}))
return el
}).catch((err)=>{showToast(err&&err.message?err.message:"Could not load the upgrade steps","error");return null})
}
}
function termListenerInsertInput(text){
const input=document.getElementById("terminalInput")
if(!input){showToast("Open the terminal input first.","error");return}
input.value=text
if(typeof termAutoGrowInput==="function")termAutoGrowInput(input)
input.focus()
input.setSelectionRange(input.value.length,input.value.length)
showStatusIsland("Ready in the input. Press Enter to send.")
}
const LoyaTermTmux={
open(){
return bridgeCall("terminal.tmux_state").then((state)=>{
if(!state)return null
const info=state.info||{}
const el=document.createElement("div")
el.className="term-fanout-modal term-tmux-modal glass-panel"
el.innerHTML='<div class="term-fanout-title">Persistent sessions</div>'+termTmuxBody(state)+'<div class="term-fanout-actions"><button type="button" id="termTmuxClose">Close</button>'+(info.available&&state.enabled?'<button type="button" class="term-fanout-run" id="termTmuxNew">New persistent session</button>':"")+'</div>'
openModal(el)
el.querySelector("#termTmuxClose").addEventListener("click",()=>closeModal())
const add=el.querySelector("#termTmuxNew")
if(add)add.addEventListener("click",()=>{add.disabled=true;LoyaTermTmux.startNew().then((tab)=>{if(tab)closeModal();else add.disabled=false}).catch((err)=>{add.disabled=false;showToast(err&&err.message?err.message:"Could not start the session","error")})})
Array.prototype.forEach.call(el.querySelectorAll("[data-tmux-reattach]"),(btn)=>btn.addEventListener("click",()=>LoyaTermTmux.reattach(btn.dataset.tmuxReattach).then(()=>closeModal()).catch((err)=>showToast(err&&err.message?err.message:"Could not reattach","error"))))
Array.prototype.forEach.call(el.querySelectorAll("[data-tmux-kill]"),(btn)=>btn.addEventListener("click",()=>LoyaTermTmux.kill(btn.dataset.tmuxKill).then(()=>LoyaTermTmux.refresh(el,btn.dataset.tmuxKill)).catch((err)=>showToast(err&&err.message?err.message:"Could not stop the session","error"))))
return el
}).catch((err)=>{showToast(err&&err.message?err.message:"Persistent sessions are not available here.","error");return null})
},
refresh(el,killedName){
return bridgeCall("terminal.tmux_state").then((state)=>{
const list=el.querySelector(".term-tmux-list")
if(list&&state)list.outerHTML=termTmuxListHtml(state.sessions||[])
})
},
reattach(name){
return bridgeCall("terminal.tmux_reattach",[name]).then((res)=>{termListenerAdoptSession({session_id:res.session_id,label:res.name,tool:"tmux",tool_label:"tmux"});showToast("Reattached "+name,undefined,{kind:"jobs"});return res})
},
kill(name){return bridgeCall("terminal.tmux_kill",[name]).then((ok)=>{showToast(ok?"Stopped "+name:"Could not stop "+name,ok?undefined:"error");return ok})},
startNew(){
return bridgeCall("terminal.tmux_start",[""]).then((res)=>{if(!res)return null;termListenerAdoptSession({session_id:res.session_id,label:res.label,tool:"tmux",tool_label:"tmux"});showToast("Persistent session started",undefined,{kind:"jobs"});return res})
}
}
function termTmuxBody(state){
const info=state.info||{}
if(!info.supported)return '<div class="term-fanout-note term-tmux-reason">'+termEscapeHtml(info.reason||"Persistent sessions are not supported here.")+'</div>'
if(!info.available)return '<div class="term-fanout-note term-tmux-reason">'+termEscapeHtml(info.reason||"tmux is not installed.")+'</div>'
const head=state.enabled?'<div class="term-fanout-note">Sessions keep running when LOYA closes. Only LOYA sessions are shown.</div>':'<div class="term-fanout-note term-tmux-off">Persistent sessions are off. Turn them on in Settings to start new ones. Existing LOYA sessions can still be reattached or stopped.</div>'
return head+termTmuxListHtml(state.sessions||[])
}
function termTmuxListHtml(sessions){
if(!sessions.length)return '<div class="term-tmux-list term-tmux-empty">No LOYA persistent sessions are running.</div>'
return '<ul class="term-tmux-list">'+sessions.map((session)=>'<li class="term-tmux-item"><span class="term-tmux-name">'+termEscapeHtml(session.name)+'</span><span class="term-tmux-meta">'+session.windows+" window"+(session.windows===1?"":"s")+(session.attached?" · attached":"")+'</span><span class="term-tmux-actions"><button type="button" data-tmux-reattach="'+termEscapeHtml(session.name)+'">Reattach</button><button type="button" class="term-tmux-kill" data-tmux-kill="'+termEscapeHtml(session.name)+'">Stop</button></span></li>').join("")+'</ul>'
}
