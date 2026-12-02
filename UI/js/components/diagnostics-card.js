const LoyaDiagnostics=(()=>{
const NOTICE_DELAY_MS=6000
const NOTICE_TEXT="LOYA closed without a clean exit last time. Settings > Update > Diagnostics has the details."
function el(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null)node.textContent=String(text)
return node
}
function call(name,args){return bridgeCall(name,args||[])}
function toast(text,type,place){if(typeof showToast==="function")showToast(text,type,place)}
function recordRows(record){
const rows=[]
const add=(label,value)=>{if(value!==undefined&&value!==null&&value!==""&&!(Array.isArray(value)&&!value.length))rows.push([label,Array.isArray(value)?value.join(", "):String(value)])}
record=record||{}
add("Version",record.app_version)
add("Python",record.python)
add("System",[record.os,record.os_build].filter(Boolean).join(" "))
add("pywebview",[record.pywebview,record.gui].filter(Boolean).join(" "))
add("GTK",record.gtk)
add("WebKitGTK",record.webkitgtk)
add("WebView2",record.webview2)
add("Session",[record.session_type,record.desktop].filter(Boolean).join(" "))
if(record.wayland||record.x11)add("Wayland / X11",(record.wayland||"?")+" / "+(record.x11||"?"))
add("Monitors",record.monitors)
add("Scale",record.scales)
if(record.memory_total_mb)add("Memory",record.memory_available_mb+" MB free of "+record.memory_total_mb+" MB")
add("cgroup limit",record.cgroup_limit_mb?record.cgroup_limit_mb+" MB":"")
add("Swap",record.swap_total_mb?record.swap_free_mb+" MB free of "+record.swap_total_mb+" MB":"")
add("LOYA memory",record.rss_mb?record.rss_mb+" MB":"")
return rows
}
function exitLines(last){
if(!last)return ["No unexplained exit recorded."]
const lines=["Last unexplained exit: "+(last.summary||last.started_at||"")]
if(last.memory_hint)lines.push(last.memory_hint)
const kernel=last.kernel||{}
if((kernel.lines||[]).length)lines.push("Kernel: "+kernel.lines[kernel.lines.length-1])
else if(kernel.note)lines.push("Kernel log: "+kernel.note)
if((last.gtk_tail||[]).length)lines.push("Last GTK message: "+last.gtk_tail[last.gtk_tail.length-1])
if(last.crash_tail)lines.push("A native stack is in crash.log.")
return lines
}
function copyText(text){
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text)
return Promise.reject(new Error("The clipboard is not available."))
}
function mount(container){
const card=el("div","diag-card")
const table=el("dl","diag-rows")
const exit=el("div","diag-exit")
const web=el("div","diag-web hidden")
const actions=el("div","diag-actions")
const copy=el("button","diag-button","Copy diagnostics");copy.type="button"
const open=el("button","diag-button","Open logs folder");open.type="button"
actions.append(copy,open)
card.append(el("p","diag-muted","What LOYA saw at its last start, and why it last closed without a clean exit. Copy diagnostics gives text for a bug report with your home folder and secrets removed."),table,exit,web,actions)
container.append(card)
copy.addEventListener("click",()=>{copy.disabled=true;call("diagnostics.copy_text",[]).then(copyText).then(()=>toast("Diagnostics copied","success")).catch((error)=>toast(error&&error.message?error.message:"Diagnostics could not be copied.","error")).then(()=>{copy.disabled=false})})
open.addEventListener("click",()=>call("diagnostics.open_logs",[]).catch((error)=>toast(error&&error.message?error.message:"The logs folder could not be opened.","error")))
call("diagnostics.summary",[]).then((summary)=>{
table.textContent=""
recordRows(summary.start_record).forEach(([label,value])=>{const row=el("div","diag-row");row.append(el("dt","",label),el("dd","",value));table.append(row)})
exit.textContent=""
exitLines(summary.last_unexplained).forEach((line)=>exit.append(el("div","diag-line",line)))
if(summary.web_process){web.textContent="Page process: "+summary.web_process.text+" ("+new Date(summary.web_process.at).toLocaleString()+"). The page was reloaded.";web.classList.remove("hidden")}
if(summary.notice)call("diagnostics.dismiss_notice",[]).catch(()=>{})
}).catch((error)=>{exit.textContent=error&&error.message?error.message:"Diagnostics could not be read."})
return ()=>card.remove()
}
function checkNotice(){
if(typeof bridgeResolve!=="function"||!bridgeResolve("diagnostics.summary"))return Promise.resolve(false)
return call("diagnostics.summary",[]).then((summary)=>{
if(!summary||!summary.notice)return false
toast(NOTICE_TEXT+(summary.notice.oom?" The system stopped it for memory.":summary.notice.memory_hint?" Memory was high.":""),"error",{kind:"page",page:"settings"})
return call("diagnostics.dismiss_notice",[]).then(()=>true)
}).catch(()=>false)
}
function register(){
if(typeof LoyaExtensions==="undefined")return false
LoyaExtensions.register("settings.cards",{id:"diagnostics",section:"update",title:"Diagnostics",order:90,mount})
return true
}
register()
return {mount,checkNotice,recordRows,exitLines,register,NOTICE_TEXT,NOTICE_DELAY_MS}
})()
if(typeof window!=="undefined"){window.LoyaDiagnostics=LoyaDiagnostics;if(typeof window.addEventListener==="function")window.addEventListener("load",()=>setTimeout(()=>LoyaDiagnostics.checkNotice(),LoyaDiagnostics.NOTICE_DELAY_MS))}
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaDiagnostics}
