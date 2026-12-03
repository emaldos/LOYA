const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const toastSource=fs.readFileSync(path.join(ROOT,"UI","js","components","toast.js"),"utf8")
const evidenceSource=fs.readFileSync(path.join(ROOT,"UI","js","components","report-evidence.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function element(tag){
const node={tag,id:"",className:"",title:"",textContent:"",innerHTML:"",type:"",attributes:{},children:[],listeners:{},removed:false,classes:new Set(),
setAttribute(name,value){node.attributes[name]=String(value)},
classList:{add:(name)=>node.classes.add(name),remove:(name)=>node.classes.delete(name)},
addEventListener(type,handler){(node.listeners[type]=node.listeners[type]||[]).push(handler)},
appendChild(child){node.children.push(child);child.parent=node;return child},
remove(){node.removed=true}}
return node
}
function toastHarness(){
const timers=[],nodes={}
const document={getElementById:(id)=>nodes[id]||null,createElement:(tag)=>element(tag),body:{appendChild(node){if(node.id)nodes[node.id]=node}},querySelector:()=>null}
const api=new Function("document","setTimeout","clearTimeout","requestAnimationFrame",toastSource+"\n;return{showToast,toastHistory:()=>toastHistory}")(document,(handler,ms)=>{timers.push([handler,ms]);return timers.length},()=>{},(handler)=>handler())
return {api,nodes,timers}
}
const plain=toastHarness()
plain.api.showToast("Saved","info")
const plainToast=plain.nodes.toastHost.children[0]
const plainClose=plainToast.children.find((child)=>child.className==="toast-close")
check("a plain toast keeps its text and only the close button",plainToast.children[0].className==="toast-text"&&plainToast.children[0].textContent==="Saved"&&plainToast.children.length===2&&!!plainClose&&!/toast-with-action/.test(plainToast.className))
check("a plain toast closes after the short time",plain.timers.some((timer)=>timer[1]===2500))
check("the close button has a label and is a button",plainClose.type==="button"&&plainClose.attributes["aria-label"]==="Close notification")
let plainActivated=0
plainToast.listeners.click.push(()=>{plainActivated++})
let closeStopped=false
plainClose.listeners.click.forEach((handler)=>handler({stopPropagation(){closeStopped=true}}))
check("the X closes the toast without opening it",closeStopped&&plainActivated===0&&!plainToast.classes.has("show"))
check("a hovered toast still closes: a hard limit timer runs from the start",plain.timers.some((timer)=>timer[1]===12000))
const stuck=toastHarness()
stuck.api.showToast("Stuck under the pointer","info")
const stuckToast=stuck.nodes.toastHost.children[0]
stuckToast.listeners.mouseenter.forEach((handler)=>handler())
stuck.timers.filter((timer)=>timer[1]===12000).forEach((timer)=>timer[0]())
check("a toast under a pointer that never leaves closes at the limit",!stuckToast.classes.has("show"))
const failedToast=toastHarness()
failedToast.api.showToast("Save failed","error")
check("an error toast stays a little longer",failedToast.timers.some((timer)=>timer[1]===5000))
const withAction=toastHarness()
let acted=0,activated=0
withAction.api.showToast("Saved to evidence","info",undefined,{action:{label:"New finding from this",onClick:()=>{acted++}}})
const actionToast=withAction.nodes.toastHost.children[0]
const button=actionToast.children.find((child)=>child.className==="toast-action")
check("an action toast has a text and a button",actionToast.children[0].textContent==="Saved to evidence"&&button&&button.textContent==="New finding from this"&&button.type==="button",JSON.stringify(actionToast.children.map((child)=>child.className)))
check("an action toast is marked for its layout",/toast-with-action/.test(actionToast.className))
check("an action toast stays longer",withAction.timers.some((timer)=>timer[1]===8000))
actionToast.listeners.click.push(()=>{activated++})
let stopped=false
button.listeners.click.forEach((handler)=>handler({stopPropagation(){stopped=true}}))
check("the button runs its action and stops the toast click",acted===1&&stopped&&activated===0)
check("the toast still lands in the history",withAction.api.toastHistory().length===1&&withAction.api.toastHistory()[0].message==="Saved to evidence")
const broken=toastHarness()
broken.api.showToast("Saved","info",undefined,{action:{label:"Nothing"}})
check("an action without a handler is ignored",!broken.nodes.toastHost.children[0].children.some((child)=>child.className==="toast-action"))
function functionSource(name){
const start=evidenceSource.indexOf("\nfunction "+name+"(")
if(start<0)throw new Error("missing "+name)
const end=evidenceSource.indexOf("\nfunction ",start+1)
return evidenceSource.slice(start,end<0?undefined:end)
}
async function evidenceTests(){
const shown=[],findings=[]
const environment={
showToast:(...args)=>shown.push(args),
revProjectState:()=>Promise.resolve({report:{id:4,title:"Acme"}}),
revSavedMessage:()=>"Saved to Acme",
revNewFinding:(ev)=>{findings.push(ev);return Promise.resolve(null)}
}
const names=Object.keys(environment)
const module=new Function(...names,functionSource("revFindingAction")+"\n"+functionSource("revSavedToast")+"\n;return{revSavedToast}")(...names.map((name)=>environment[name]))
const evidence={id:"ev1",project_uid:""}
await module.revSavedToast(evidence,{offerFinding:true})
const action=shown[0][3]&&shown[0][3].action
check("a saved terminal job offers a new finding",action&&action.label==="New finding from this"&&shown[0][2].kind==="report",JSON.stringify(shown[0]))
action.onClick()
check("the action makes a finding from that evidence",findings.length===1&&findings[0]===evidence)
await module.revSavedToast(evidence)
check("other saves show no button",shown[1][3]===undefined)
check("revSaveJob asks for the finding button",/revSavedToast\(ev,\{offerFinding:true\}\)/.test(functionSource("revSaveJob")))
const componentsCss=fs.readFileSync(path.join(ROOT,"UI","css","components.css"),"utf8")
const notificationsCss=fs.readFileSync(path.join(ROOT,"UI","css","notifications.css"),"utf8")
check("toasts sit at the top, below the title bar, not above the dock",/\.toast-host\{position:fixed;top:64px;/.test(componentsCss)&&!/\.toast-host\{[^}]*bottom:/.test(componentsCss))
check("unread notifications get a full frame, no side line",notificationsCss.includes(".toast-history-row.unread{border-color:var(--accent-a)}")&&!/toast-history-row[^{]*\{[^}]*inset 3px/.test(notificationsCss)&&!/toast-history-row[^{]*\{[^}]*border-left/.test(notificationsCss))
console.log(`${passed} passed, ${failed} failed`)
process.exit(failed?1:0)
}
evidenceTests()
