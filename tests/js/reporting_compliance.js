const path=require("path")
const fs=require("fs")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const source=read("UI","js","pages","reporting_compliance.js")
const css=read("UI","css","pages","reporting_compliance.css")
const html=read("UI","windows","main.html")
const page=read("UI","js","pages","reporting.js")
const compliance=require(path.join(ROOT,"UI","js","pages","reporting_compliance.js"))
const pure=compliance._pure
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const same=(left,right)=>JSON.stringify(left)===JSON.stringify(right)
const frameworkIds=compliance.FRAMEWORKS.map((framework)=>framework.id)
check("public surface",typeof compliance.mount==="function"&&same(frameworkIds,["pci_dss","iso_27001","nist_csf","owasp_asvs"]))
const tableLabels={}
for(const name of ["pci_dss_4_0.json","iso_27001_2022.json","nist_csf_2_0.json","owasp_asvs_4_0_3.json"]){const table=JSON.parse(read("Assets","compliance",name));tableLabels[table.id]=(table.name+" "+table.version).trim()}
check("labels match the offline tables",compliance.FRAMEWORKS.every((framework)=>tableLabels[framework.id]===framework.label),JSON.stringify(tableLabels))
check("all frameworks by default",same(pure.chosen({}),frameworkIds)&&same(pure.chosen(null),frameworkIds)&&same(pure.chosen({options:{frameworks:"x"}}),frameworkIds))
check("chosen keeps the table order and drops unknown ids",same(pure.chosen({options:{frameworks:["owasp_asvs","bogus","PCI_DSS"]}}),["pci_dss","owasp_asvs"]))
check("an empty choice stays empty",same(pure.chosen({options:{frameworks:[]}}),[]))
check("toggle on and off",same(pure.toggled(["nist_csf"],"pci_dss",true),["pci_dss","nist_csf"])&&same(pure.toggled(["pci_dss","nist_csf"],"pci_dss",false),["nist_csf"]))
check("cwe parsing matches the service",same(pure.parseCwes("CWE-79, cwe 89, CWE-079"),["CWE-79","CWE-89"])&&same(pure.parseCwes("22"),["CWE-22"])&&same(pure.parseCwes(null),[])&&same(pure.parseCwes(["CWE-20"]),["CWE-20"]))
check("basis text",pure.basisText({cwe:"CWE-798"})==="CWE-798"&&pure.basisText({owasp:"A01:2021"})==="OWASP category"&&pure.basisText({title:"x"})==="Category from the title, if clear")
check("summary counts",same(pure.summary([{cwe:"CWE-79"},{cwe:""},null,{cwe:"89"}]),{total:3,withCwe:2,withoutCwe:1}))
check("summary text",pure.summaryText([{cwe:"CWE-79"}])==="1 of 1 finding have a CWE."&&/not mapped/.test(pure.summaryText([{cwe:"CWE-79"},{}]))&&/No findings yet/.test(pure.summaryText([])))
check("preview html escapes",pure.previewHtml({frameworks:[{label:"<b>",controls:[{id:"6.2.4",title:"<x>",findings:["F-01"]}]}]}).indexOf("<b>")===-1&&pure.previewHtml({frameworks:[{label:"L",controls:[]}]}).includes("No finding maps")&&pure.previewHtml(null)==="")
check("escape",pure.escapeHtml(`<a href="x">'&`)==="&lt;a href=&quot;x&quot;&gt;&#39;&amp;")
check("reporting page offers the section",/kind:"compliance_mapping",label:"Compliance mapping",auto:true/.test(page)&&page.includes("ReportCompliance.mount(host")&&page.includes("compliance_mapping:\"Generated on export"))
check("main.html loads the module before reporting.js",html.indexOf("reporting_compliance.js")>0&&html.indexOf("reporting_compliance.js")<html.indexOf("../js/pages/reporting.js\""))
check("main.html keeps glass.css last",html.indexOf("reporting_compliance.css")>0&&(html.match(/<link rel="stylesheet" href="[^"]+">/g)||[]).pop().includes("/glass.css"))
check("stylesheet uses the local icon only",css.includes("../../../Assets/icons/shield.svg")&&!/https?:|@import/.test(css)&&fs.existsSync(path.join(ROOT,"Assets","icons","shield.svg")))
check("one rule per line, no blank lines",css.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\n\s*\n/.test(source+css))
const classes=Array.from(new Set((source.match(/rpc-[a-z-]+/g)||[]))).filter((name)=>!/-$/.test(name))
check("every class the module uses is styled",classes.every((name)=>css.includes("."+name)),classes.filter((name)=>!css.includes("."+name)).join(" "))
function fakeHost(){
const listeners=[]
const note={classList:{toggle:()=>{}},textContent:""}
const host={innerHTML:"",querySelector:(selector)=>selector===".rpc-note"?note:(selector===".rpc-preview"?host.preview:null),querySelectorAll:()=>listeners,preview:{innerHTML:""}}
return {host,listeners,note}
}
const fake=fakeHost()
const changes=[]
const mounted=compliance.mount(fake.host,{section:{options:{frameworks:["nist_csf"]}},report:{findings:[{title:"<script>",cwe:"CWE-79"}]},numberOf:(index)=>"F-0"+(index+1),onChange:(list)=>changes.push(list)})
check("mount renders the choice and escapes titles",fake.host.innerHTML.includes("data-framework=\"nist_csf\" checked")&&!fake.host.innerHTML.includes("<script>")&&fake.host.innerHTML.includes("F-01")&&same(mounted.chosen(),["nist_csf"]))
check("mount without host",compliance.mount(null,{})===null)
console.log("reporting_compliance: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
