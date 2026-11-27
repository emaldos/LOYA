const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
class FakeClassList{
constructor(node){this.node=node}
list(){return String(this.node.className||"").split(/\s+/).filter(Boolean)}
contains(c){return this.list().indexOf(c)>=0}
add(c){if(!this.contains(c))this.node.className=this.list().concat([c]).join(" ")}
remove(c){this.node.className=this.list().filter((x)=>x!==c).join(" ")}
toggle(c,force){const on=force===undefined?!this.contains(c):!!force;if(on)this.add(c);else this.remove(c);return on}
}
class FakeNode{
constructor(tag){this.tagName=String(tag).toUpperCase();this.className="";this.children=[];this.parent=null;this.attrs={};this.listeners={};this.dataset={};this.textValue="";this.value="";this.classList=new FakeClassList(this)}
get textContent(){return this.textValue+this.children.map((c)=>c.textContent).join("")}
set textContent(v){this.textValue=String(v);this.children=[]}
appendChild(c){c.parent=this;this.children.push(c);return c}
remove(){if(this.parent)this.parent.children=this.parent.children.filter((c)=>c!==this)}
setAttribute(k,v){this.attrs[k]=String(v)}
getAttribute(k){return this.attrs[k]}
addEventListener(type,fn){(this.listeners[type]=this.listeners[type]||[]).push(fn)}
fire(type){(this.listeners[type]||[]).forEach((fn)=>fn({target:this,preventDefault(){}}))}
all(){return this.children.reduce((acc,c)=>acc.concat([c],c.all()),[])}
find(fn){return this.all().find(fn)}
}
const document={createElement:(tag)=>new FakeNode(tag),createElementNS:(ns,tag)=>new FakeNode(tag),addEventListener(){},body:new FakeNode("body")}
const context={document:document,window:{},console:console,setTimeout:setTimeout,clearTimeout:clearTimeout,navigator:{},module:undefined}
context.window=context
vm.createContext(context)
for(const name of ["reporting_cvss4_data.js","reporting_core.js","reporting_widgets.js"])vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages",name),"utf8"),context,{filename:name})
const RW=vm.runInContext("ReportWidgets",context)
function mount(vector){
const host=new FakeNode("div")
const changes=[]
const calc=RW.cvssCalculator(host,{vector:vector,onChange:(v)=>changes.push(v)})
const root=calc.el
const input=root.find((n)=>n.classList.contains("rpt-cvss-vector"))
const versionButton=(v)=>root.find((n)=>n.classList.contains("rpt-cvss-switch-opt")&&n.textContent==="CVSS "+v)
const option=(key,value)=>root.children.find((n)=>n.classList.contains(root.dataset.version==="4.0"?"rpt-cvss4":"rpt-cvss-grid")).find((n)=>n.classList.contains("rpt-cvss-opt")&&n.title.indexOf("("+key+":"+value+")")>=0)
const panel=(cls)=>root.children.find((n)=>n.classList.contains(cls))
return {calc,root,input,versionButton,option,panel,changes}
}
const V4="CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"
const V31="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
let w=mount(V4)
eq("a 4.0 vector opens the 4.0 panel",[w.root.dataset.version,w.panel("rpt-cvss4").classList.contains("hidden"),w.panel("rpt-cvss-grid").classList.contains("hidden")],["4.0",false,true])
eq("4.0 score and severity",[w.calc.getValue().score,w.calc.getValue().severity,w.calc.getValue().vector],[9.3,"critical",V4])
check("4.0 version button is active",w.versionButton("4.0").classList.contains("active")&&!w.versionButton("3.1").classList.contains("active"))
check("4.0 groups are shown",w.root.find((n)=>n.classList.contains("rpt-cvss4-title")&&n.textContent==="Exploitability")!==undefined)
check("threat and environmental metrics start hidden for a base vector",w.root.find((n)=>n.classList.contains("rpt-cvss4-extras")).classList.contains("hidden"))
w.option("E","U").fire("click")
eq("choosing E:U rescores and emits",[w.changes.length,w.changes[0].vector,w.changes[0].score,w.changes[0].version],[1,V4+"/E:U",vm.runInContext("ReportCore.cvssScore("+JSON.stringify(V4+"/E:U")+")",context),"4.0"])
check("the nomenclature follows the metrics",w.root.find((n)=>n.classList.contains("rpt-cvss-nom")).textContent==="CVSS-BT")
w.option("E","X").fire("click")
eq("Not defined removes the metric",w.changes[1].vector,V4)
w.versionButton("3.1").fire("click")
eq("switching to an empty 3.1 keeps the finding's 4.0 vector",[w.changes.length,w.input.value,w.root.dataset.version],[2,"","3.1"])
w.input.value=V31
w.input.fire("input")
eq("pasting a 3.1 vector scores it",[w.changes[2].vector,w.changes[2].score,w.changes[2].version],[V31,9.8,"3.1"])
w.input.value="CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:A/MAV:L"
w.input.fire("input")
eq("pasting a 4.0 vector switches the version",[w.root.dataset.version,w.changes[3].vector,w.changes[3].score],["4.0","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:A/MAV:L",vm.runInContext("ReportCore.cvssScore('CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:A/MAV:L')",context)])
check("environmental metrics open when the vector has them",!w.root.find((n)=>n.classList.contains("rpt-cvss4-extras")).classList.contains("hidden"))
w.input.value="AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"
w.input.fire("input")
eq("a 4.0 vector without prefix gets a hint",w.root.find((n)=>n.classList.contains("rpt-cvss-error")).textContent,"Add the CVSS:4.0/ prefix to score a CVSS 4.0 vector.")
w.input.value="CVSS:4.0/AC:L/AV:N/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"
w.input.fire("input")
check("an out of order 4.0 vector is refused",/out of order/.test(w.root.find((n)=>n.classList.contains("rpt-cvss-error")).textContent)&&w.changes.length===4)
w=mount(V31)
eq("a 3.1 vector opens the 3.1 calculator unchanged",[w.root.dataset.version,w.calc.getValue().score,w.calc.getValue().vector],["3.1",9.8,V31])
w.versionButton("4.0").fire("click")
;["AV:N","AC:L","AT:N","PR:N","UI:N","VC:H","VI:H","VA:H","SC:N","SI:N"].forEach((p)=>w.option(p.split(":")[0],p.split(":")[1]).fire("click"))
eq("an incomplete 4.0 vector is not emitted",w.changes.length,0)
w.option("SA","N").fire("click")
eq("the last base metric completes the 4.0 vector",[w.changes.length,w.changes[0].vector,w.changes[0].score],[1,V4,9.3])
w=mount("")
eq("an empty finding starts on 3.1, not scored",[w.root.dataset.version,w.calc.getValue().vector],["3.1",""])
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting_findings.js"),"utf8")
check("the findings editor section is called CVSS",/section\("CVSS","rpt-sec-collapsible"\)/.test(source)&&!/section\("CVSS 3\.1"/.test(source))
check("the editor no longer says a vector must be CVSS 3.1",!/Not a valid CVSS 3\.1 vector/.test(source)&&!/"CVSS 3\.1 vector"/.test(source))
console.log("reporting_cvss_widget: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
