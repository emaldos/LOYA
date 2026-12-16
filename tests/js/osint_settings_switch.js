const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","osint-settings.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
class FakeElement{
constructor(tag){this.tagName=tag;this.children=[];this.className="";this.listeners={};this.disabled=false;this.type="";this.value="";this.checked=false;this.own="";this.attributes={};this.id="";this.htmlFor="";this.classList={add(){},remove(){},toggle(){}}}
get textContent(){return this.own+this.children.map((child)=>child.textContent).join(" ")}
set textContent(value){this.own=String(value);this.children=[]}
append(...nodes){nodes.forEach((node)=>this.children.push(node))}
remove(){}
setAttribute(name,value){this.attributes[name]=value}
addEventListener(name,run){this.listeners[name]=run}
click(){if(!this.disabled&&this.listeners.click)this.listeners.click({})}
all(){return this.children.reduce((list,child)=>list.concat([child],child.all()),[])}
button(text){return this.all().filter((node)=>node.tagName==="button"&&node.own===text)[0]}
}
global.document={createElement:(tag)=>new FakeElement(tag)}
const calls=[],confirms=[]
let stored={held_days:14,retention_days_after_project:90,report_personal:"masked",ai_personal:"never",keep_gps:false,review_tool_results:"always",apply_sure_suggestions:false}
global.appConfirm=(text)=>{confirms.push(text);return Promise.resolve(true)}
global.bridgeCall=(name,args)=>{
calls.push([name,args])
if(name==="osint.settings_get")return Promise.resolve({settings:Object.assign({},stored)})
if(name==="osint.settings_save"){stored=Object.assign({},stored,args[0]);return Promise.resolve({settings:Object.assign({},stored)})}
return Promise.reject(new Error("unknown "+name))
}
global.LoyaExtensions={register:()=>{}}
const loaded=new Function("module",SOURCE+"\nreturn LoyaOsintSettings")({exports:{}})
const current=Object.assign({},stored)
const inputs={held_days:{value:"14"},retention_days_after_project:{value:"90"},report_personal:{value:"masked"},ai_personal:{value:"never"},review_tool_results:{value:"always"},keep_gps:{checked:false},apply_sure_suggestions:{checked:false}}
eq("no change, no patch",loaded.readPatch(inputs,current),{})
inputs.apply_sure_suggestions.checked=true
eq("the switch alone makes the patch",loaded.readPatch(inputs,current),{apply_sure_suggestions:true})
eq("turning it on asks nothing: it is not a privacy risk",loaded.risky({apply_sure_suggestions:true},current),[])
eq("a missing input (older callers) is ignored",loaded.readPatch(Object.assign({},inputs,{apply_sure_suggestions:undefined}),current),{})
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function run(){
const container=new FakeElement("div")
loaded.mount(container)
await tick();await tick()
const all=container.all()
const box=all.find((node)=>node.id==="ospSetting_apply_sure_suggestions")
check("the card has the switch as a checkbox",!!box&&box.type==="checkbox")
check("it is labelled Apply sure suggestions on new notes",all.some((node)=>node.tagName==="span"&&node.own==="Apply sure suggestions on new notes"))
const hint=all.find((node)=>node.id==="ospSetting_apply_sure_suggestions_hint")
check("a hint explains it and is tied to the checkbox",!!hint&&hint.own.includes("text note")&&box.attributes["aria-describedby"]===hint.id)
eq("it shows the stored value",box.checked,false)
check("the GPS switch is still there",!!all.find((node)=>node.id==="ospSetting_keep_gps"))
const save=container.button("Save")
box.checked=true
container.children[0].listeners.change({})
check("save enabled after the switch changes",!save.disabled)
save.click()
await tick();await tick();await tick()
eq("one save with the studio key only, through osint.settings_save",calls.filter((call)=>call[0]==="osint.settings_save").map((call)=>call[1][0]),[{apply_sure_suggestions:true}])
eq("no confirmation",confirms.length,0)
eq("the switch stays on and save is idle again",[box.checked,save.disabled],[true,true])
check("no innerHTML in the component",SOURCE.indexOf("innerHTML")<0)
console.log("osint_settings_switch: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
run().catch((error)=>{console.log("FAIL "+(error&&error.stack||error));process.exit(1)})
