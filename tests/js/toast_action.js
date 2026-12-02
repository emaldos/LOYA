const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const toastSource=fs.readFileSync(path.join(ROOT,"UI","js","components","toast.js"),"utf8")
const evidenceSource=fs.readFileSync(path.join(ROOT,"UI","js","components","report-evidence.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function element(tag){
const node={tag,id:"",className:"",title:"",textContent:"",type:"",children:[],listeners:{},removed:false,classes:new Set(),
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
check("a plain toast keeps its text and has no button",plainToast.textContent==="Saved"&&plainToast.children.length===0&&!/toast-with-action/.test(plainToast.className))
check("a plain toast closes after the short time",plain.timers.some((timer)=>timer[1]===3200))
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
check("an action without a handler is ignored",broken.nodes.toastHost.children[0].children.length===0)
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
console.log(`${passed} passed, ${failed} failed`)
process.exit(failed?1:0)
}
evidenceTests()
