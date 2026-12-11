const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","osint-settings.js"),"utf8")
const SYNC=fs.readFileSync(path.join(ROOT,"UI","js","components","sync-panel.js"),"utf8")
const ROOMS=fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-rooms.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
class FakeElement{
constructor(tag){this.tagName=tag;this.children=[];this.className="";this.listeners={};this.disabled=false;this.hidden=false;this.type="";this.value="";this.checked=false;this.own="";this.attributes={};this.id="";this.htmlFor="";this.classList={add(){},remove(){},toggle(){}}}
get textContent(){return this.own+this.children.map((child)=>child.textContent).join(" ")}
set textContent(value){this.own=String(value);this.children=[]}
set innerHTML(value){throw new Error("innerHTML is not allowed")}
append(...nodes){nodes.forEach((node)=>this.children.push(node))}
remove(){}
setAttribute(name,value){this.attributes[name]=value}
addEventListener(name,run){this.listeners[name]=run}
click(){if(!this.disabled&&this.listeners.click)this.listeners.click({})}
all(){return this.children.reduce((list,child)=>list.concat([child],child.all()),[])}
button(text){return this.all().filter((node)=>node.tagName==="button"&&node.own===text)[0]}
}
global.document={createElement:(tag)=>new FakeElement(tag)}
const calls=[]
let stored={held_days:14,retention_days_after_project:90,report_personal:"masked",ai_personal:"never",keep_gps:false,review_tool_results:"always"}
let confirmAnswer=true
const confirms=[]
global.appConfirm=(text)=>{confirms.push(text);return Promise.resolve(confirmAnswer)}
global.bridgeCall=(name,args)=>{
calls.push([name,args])
if(name==="osint.settings_get")return Promise.resolve({settings:Object.assign({},stored),encryption:false})
if(name==="osint.settings_save"){stored=Object.assign({},stored,args[0]);return Promise.resolve({settings:Object.assign({},stored),encryption:true})}
return Promise.reject(new Error("unknown "+name))
}
const registered=[]
global.LoyaExtensions={register:(point,spec)=>registered.push([point,spec])}
const loaded=new Function("module",SOURCE+"\nreturn LoyaOsintSettings")({exports:{}})
eq("registers one settings card in Security",registered.map((item)=>[item[0],item[1].id,item[1].section,item[1].title]),[["settings.cards","osint-privacy","security","OSINT and privacy"]])
const current={held_days:14,retention_days_after_project:90,report_personal:"masked",ai_personal:"never",keep_gps:false,review_tool_results:"always"}
const inputs={held_days:{value:"14"},retention_days_after_project:{value:"90"},report_personal:{value:"masked"},ai_personal:{value:"never"},review_tool_results:{value:"always"},keep_gps:{checked:false}}
eq("no change, no patch",loaded.readPatch(inputs,current),{})
inputs.held_days.value="30";inputs.ai_personal.value="local_only";inputs.keep_gps.checked=true
eq("changed fields only",loaded.readPatch(inputs,current),{held_days:30,ai_personal:"local_only",keep_gps:true})
inputs.held_days.value="3.5"
eq("a bad number goes to the server to be refused",loaded.readPatch(inputs,current).held_days,"3.5")
eq("risky choices ask",loaded.risky({ai_personal:"local_only",keep_gps:true,report_personal:"full",held_days:3},current).sort(),["ai_personal","keep_gps","report_personal"])
eq("lowering risk never asks",loaded.risky({ai_personal:"never",keep_gps:false},Object.assign({},current,{ai_personal:"local_only",keep_gps:true})),[])
const container=new FakeElement("div")
loaded.mount(container)
setTimeout(()=>{
const all=container.all()
const warning=all.find((node)=>node.className.indexOf("osp-warning")>=0)
check("encryption off is shown",warning&&!warning.hidden&&warning.own.indexOf("read only")>=0,warning&&warning.own)
const select=all.find((node)=>node.id==="ospSetting_ai_personal")
eq("the AI select shows the stored mode",select.value,"never")
const save=container.button("Save")
check("save starts disabled",save.disabled)
select.value="local_only"
container.children[0].listeners.change({})
check("save enabled after a change",!save.disabled)
confirmAnswer=false
save.click()
setTimeout(()=>{
eq("a declined risk saves nothing",calls.filter((call)=>call[0]==="osint.settings_save").length,0)
eq("the select is put back",select.value,"never")
select.value="local_only";container.children[0].listeners.change({})
confirmAnswer=true
save.click()
setTimeout(()=>{
const saves=calls.filter((call)=>call[0]==="osint.settings_save")
eq("one save with the change",saves.map((call)=>call[1][0]),[{ai_personal:"local_only"}])
eq("one confirmation each time",confirms.length,2)
check("no innerHTML in the component",SOURCE.indexOf("innerHTML")<0)
check("sync panel asks for the typed phrase",SYNC.indexOf("confirm_personal:confirm.value")>=0&&SYNC.indexOf("SHARE PERSONAL DATA")>=0)
check("team chat rooms ask for the typed phrase",ROOMS.indexOf('patch.confirm_personal="SHARE PERSONAL DATA"')>=0&&ROOMS.indexOf('word:"SHARE PERSONAL DATA"')>=0)
console.log(failed?"FAILED "+failed+" of "+(passed+failed):"OK "+passed+" checks")
process.exit(failed?1:0)
},10)
},10)
},10)
