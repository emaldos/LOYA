const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","pages","chain_packs.js")
const HTML=read("UI","pages","chains.html")
const MAIN=read("UI","windows","main.html")
const CSS=read("UI","css","pages","chain_packs.css")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function equal(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const sandbox={module:{exports:{}},console}
vm.createContext(sandbox)
vm.runInContext(SOURCE,sandbox)
const packs=sandbox.module.exports
equal("escape",packs.cpkEscape('<b onclick="x">&\''),"&lt;b onclick=&quot;x&quot;&gt;&amp;&#39;")
const known={fingerprint_text:"AB12 CD34",known:true,message:""}
const unknown={fingerprint_text:"FFEE 0011",known:false,message:"This pack was signed with a key this install does not know."}
check("key: known shows the fingerprint and no accept box",packs.cpkKeyHtml(known).includes("AB12 CD34")&&!packs.cpkKeyHtml(known).includes("cpk-accept-key"))
check("key: unknown shows the fingerprint and asks the user",packs.cpkKeyHtml(unknown).includes("FFEE 0011")&&packs.cpkKeyHtml(unknown).includes("cpk-accept-key")&&packs.cpkKeyHtml(unknown).includes("cpk-key-unknown"))
const preview={name:"<img src=x>",author:"Tester",created_at:"2026-12-17T00:00:00Z",app_version:"3.1.0",key:unknown,digest:"d1",chains:[{name:"Recon <script>",nodes:3,scripts:1,raw:["x"],conflict:true}],tools:{added:[{name:"Scanner",alias:"packscan-2",kind:"cli",renamed_from:"packscan"}],reused:[],skipped:[{name:"Bad",reason:"not valid"}]},elements:{added:[],reused:[{name:"port"}],skipped:[]},review_note:"Every chain is imported as needs review. Nothing runs during the import."}
const card=packs.cpkPreviewHtml(preview)
check("preview: names are escaped",!card.includes("<img src=x>")&&!card.includes("<script>")&&card.includes("&lt;script&gt;"))
check("preview: tools need an explicit checkbox",card.includes("cpk-include-tools")&&!/cpk-include-tools"[^>]*checked/.test(card))
check("preview: no element checkbox when nothing is new",!card.includes("cpk-include-elements"))
check("preview: renamed tools say so",card.includes("renamed from packscan"))
check("preview: script, raw and conflict notes",card.includes("1 script node")&&card.includes("${raw:...}")&&card.includes("imported as a copy"))
check("preview: skipped entries are listed",card.includes("Skipped: Bad (not valid)"))
check("preview: review note",card.includes("needs review"))
equal("options default to nothing extra",JSON.parse(JSON.stringify(packs.cpkOptions(preview,{}))),{digest:"d1",include_tools:false,include_elements:false,accept_unknown_key:false})
equal("options follow the checkboxes",JSON.parse(JSON.stringify(packs.cpkOptions(preview,{tools:true,elements:true,acceptKey:true}))),{digest:"d1",include_tools:true,include_elements:true,accept_unknown_key:true})
check("unknown key blocks import until accepted",!packs.cpkCanImport(preview,{})&&packs.cpkCanImport(preview,{acceptKey:true}))
check("known key imports without the accept box",packs.cpkCanImport(Object.assign({},preview,{key:known}),{}))
equal("result text",packs.cpkResultText({chains:[{name:"a"},{name:"b"}],tools:1,elements:["x"]}),"2 chains imported for review, 1 tool added, 1 element added")
const body=packs.cpkExportBody([{playbook_id:4,name:"A <b>"},{playbook_id:5,name:"B"}],"5")
check("export body: escaped names, preselected chain, name and author fields",body.includes("A &lt;b&gt;")&&/value="5" checked/.test(body)&&!/value="4" checked/.test(body)&&body.includes("cpk-pack-name")&&body.includes("cpk-pack-author"))
check("html: pack buttons on the chains toolbar",HTML.includes('id="chainsExportPackBtn"')&&HTML.includes('id="chainsImportPackBtn"'))
check("main: script tag after chains_history.js",MAIN.indexOf("chains_history.js")>0&&MAIN.indexOf("chain_packs.js")>MAIN.indexOf("chains_history.js"))
const sheets=MAIN.split("\n").filter((line)=>line.startsWith("<link rel=\"stylesheet\""))
check("main: glass.css stays last",sheets[sheets.length-1].includes("glass.css"))
check("main: pack sheet before the flow and chains sheets",MAIN.indexOf("chain_packs.css")>0&&MAIN.indexOf("chain_packs.css")<MAIN.indexOf("flow-editor.css"))
check("css: one rule per line and no blank lines",CSS.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\n\n/.test(CSS))
check("source: no inline styles",!/style=/.test(SOURCE))
let opened=""
sandbox.bridgeCall=(name)=>{opened=name;return Promise.resolve({ok:false})}
packs.cpkClick({target:{closest:()=>({id:"chainsImportPackBtn"})}})
equal("click: import button opens the pack picker",opened,"packs.import_pick")
packs.cpkClick({target:{closest:()=>null}})
setTimeout(()=>{console.log("chain_packs: "+passed+" passed, "+failed+" failed");process.exit(failed?1:0)},10)
