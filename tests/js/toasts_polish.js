const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","toast.js")
const CSS=read("UI","css","notifications.css")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
function element(tag){
const node={tag,id:"",className:"",title:"",textContent:"",innerHTML:"",type:"",attributes:{},children:[],listeners:{},removed:false,classes:new Set(),properties:{},
style:{setProperty(name,value){node.properties[name]=value}},
setAttribute(name,value){node.attributes[name]=String(value)},
classList:{add:(name)=>node.classes.add(name),remove:(name)=>node.classes.delete(name)},
addEventListener(type,handler){(node.listeners[type]=node.listeners[type]||[]).push(handler)},
appendChild(child){node.children.push(child);child.parent=node;return child},
remove(){node.removed=true}}
return node
}
function harness(){
const timers=[],nodes={}
const document={getElementById:(id)=>nodes[id]||null,createElement:(tag)=>element(tag),body:{appendChild(node){if(node.id)nodes[node.id]=node}},querySelector:()=>null}
const api=new Function("document","setTimeout","clearTimeout","requestAnimationFrame",SOURCE+"\n;return{showToast,toastKind,toastStackOverflow,toastHistoryGroups,toastHistoryCounts,toastDayLabel,toastRenderHistory,toastRowHtml,TOAST_STACK_MAX,history:()=>toastHistory,open:()=>toastOpen}")(document,(handler,ms)=>{timers.push([handler,ms]);return timers.length},()=>{},(handler)=>handler())
return {api,nodes,timers,toasts:()=>nodes.toastHost.children}
}
const kinds=harness()
eq("every type maps to one of four kinds",["error","success","warning","warn","info",undefined,"item","ERROR"].map((type)=>kinds.api.toastKind(type)),["error","success","warning","warning","info","info","info","error"])
;[["Saved","success"],["Heads up","warning"],["Broke","error"],["Plain"]].forEach((args)=>kinds.api.showToast(...args))
eq("the toast carries its kind as a class",kinds.toasts().map((toast)=>toast.className.split(" ").filter((name)=>name.indexOf("toast-kind-")===0)[0]),["toast-kind-success","toast-kind-warning","toast-kind-error","toast-kind-info"])
check("an error keeps its old class and is announced as an alert",/\btoast-error\b/.test(kinds.toasts()[2].className)&&kinds.toasts()[2].attributes.role==="alert"&&kinds.toasts()[0].attributes.role==="status")
eq("the time left is handed to the progress line",[kinds.toasts()[0].properties["--toast-ms"],kinds.toasts()[2].properties["--toast-ms"]],["2500ms","5000ms"])
eq("the stack limit is three",kinds.api.TOAST_STACK_MAX,3)
eq("the fourth toast closes the oldest, the newest three stay",[kinds.toasts().map((toast)=>toast.classes.has("show")),kinds.api.open().length],[[false,true,true,true],3])
eq("the overflow helper names the oldest ones",[kinds.api.toastStackOverflow([1,2,3,4,5],3),kinds.api.toastStackOverflow([1,2],3)],[[1,2],[]])
const hover=harness()
hover.api.showToast("Hover me","info")
const hovered=hover.toasts()[0]
hovered.listeners.mouseenter.forEach((handler)=>handler())
hovered.listeners.mouseleave.forEach((handler)=>handler())
check("leaving the toast restarts the line for the short resume time",hovered.classes.has("toast-line-a")&&!hovered.classes.has("toast-line-b")&&hover.timers.some((timer)=>timer[1]===1600))
hovered.listeners.mouseleave.forEach((handler)=>handler())
check("leaving again restarts it again",hovered.classes.has("toast-line-b")&&!hovered.classes.has("toast-line-a"))
const job=harness()
job.api.showToast("Scanning, 10%","info",undefined,{key:"scan"})
job.api.showToast("Something else","info")
job.api.showToast("Scanning, 40%","info",undefined,{key:"scan"})
job.api.showToast("Scan done","success",undefined,{key:"scan"})
eq("a long job keeps one toast that is replaced in place",[job.api.open().length,job.toasts().filter((toast)=>!toast.removed).map((toast)=>toast.children[0].textContent)],[2,["Something else","Scan done"]])
check("the replacement shows at once, without the entrance wait",job.toasts()[3].classes.has("show"))
eq("and one entry in the bell with the last text and kind",job.api.history().map((entry)=>[entry.message,entry.type,entry.count]),[["Scan done","success",1],["Something else","info",1]])
const groups=harness()
const now=new Date(2026,11,17,15,0,0).getTime(),day=86400000
const entries=[{id:1,message:"a",type:"error",ts:now-1000},{id:2,message:"b",type:"success",ts:now-3600000},{id:3,message:"c",type:"info",ts:now-day},{id:4,message:"d",type:"warning",ts:now-day-60000},{id:5,message:"e",type:"error",ts:now-4*day}]
eq("the center groups by day, newest first",groups.api.toastHistoryGroups(entries,"all",now).map((group)=>[group.label,group.entries.map((entry)=>entry.id)]).map((row,index)=>index<2?row:[typeof row[0],row[1]]),[["Today",[1,2]],["Yesterday",[3,4]],["string",[5]]])
eq("a filter keeps one kind",groups.api.toastHistoryGroups(entries,"error",now).map((group)=>group.entries.map((entry)=>entry.id)),[[1],[5]])
eq("the counts feed the filter chips",groups.api.toastHistoryCounts(entries),{all:5,error:2,warning:1,success:1,info:1})
check("an older day gets a readable date, not Today",!/Today|Yesterday/.test(groups.api.toastDayLabel(now-4*day,now))&&groups.api.toastDayLabel(now-4*day,now).length>3)
groups.api.showToast("First","error")
groups.api.showToast("<img src=x onerror=1>","success")
const pop={innerHTML:""}
groups.api.toastRenderHistory(pop)
check("the popover has the day heading, the filters and the rows",pop.innerHTML.includes('<div class="toast-history-day"><span>Today</span><span class="toast-history-day-count">2</span></div>')&&pop.innerHTML.includes('data-filter="all"')&&pop.innerHTML.includes('data-filter="error"')&&pop.innerHTML.includes('data-filter="success"')&&(pop.innerHTML.match(/class="toast-history-row/g)||[]).length===2)
check("a kind with nothing in it gets no chip",!pop.innerHTML.includes('data-filter="warning"')&&!pop.innerHTML.includes('data-filter="info"'))
check("rows carry their kind and stay escaped",pop.innerHTML.includes('data-kind="error"')&&pop.innerHTML.includes('data-kind="success"')&&!pop.innerHTML.includes("<img"))
check("Clear all is still there",pop.innerHTML.includes("data-clear"))
check("unread rows keep the full frame and get no side line",CSS.includes(".toast-history-row.unread{border-color:var(--accent-a)}")&&!/toast-history-row[^{]*\{[^}]*(inset 3px|border-left)/.test(CSS))
check("the icon and the line are drawn without extra elements",/\.toast-text::after\{[^}]*mask:url\(\.\.\/\.\.\/Assets\/icons\/info\.svg\)/.test(CSS)&&/\.toast-close::after\{[^}]*transform-origin:0 50%;[^}]*animation:toast-line var\(--toast-ms,2500ms\) linear both\}/.test(CSS))
check("the line is a transform scale",/@keyframes toast-line\{from\{transform:scaleX\(1\)\}to\{transform:scaleX\(0\)\}\}/.test(CSS))
check("hovering pauses the line",/\.toast:hover \.toast-close::after\{animation-play-state:paused\}/.test(CSS))
check("Motion: Reduce hides the line",/html\[data-motion="reduce"\] \.toast-close::after\{display:none\}/.test(CSS))
check("no blur on WebKitGTK toasts",/html\.engine-webkit \.toast\{backdrop-filter:none;-webkit-backdrop-filter:none;/.test(CSS))
check("each kind has its color from the status language",/\.toast-kind-success\{--toast-kind:var\(--state-done\)\}/.test(CSS)&&/\.toast-kind-warning\{--toast-kind:var\(--state-held\)\}/.test(CSS)&&/\.toast-kind-error\{--toast-kind:var\(--state-failed\)\}/.test(CSS))
;["info","check","warning","close"].forEach((name)=>check("the "+name+" icon is a local file",fs.existsSync(path.join(ROOT,"Assets","icons",name+".svg"))))
check("the toast source has no em or en dash",!/[\u2013\u2014]/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
