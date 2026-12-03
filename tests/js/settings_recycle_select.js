const path=require("path"),fs=require("fs"),vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":"  ->  "+JSON.stringify(extra)))}}
const html=read("UI","pages","settings.html")
const source=read("UI","js","pages","settings.js")
check("html: Select all button sits before Restore Selected",/<button type="button" class="set-btn" id="setRbSelectAllBtn">Select all<\/button><button type="button" class="set-btn primary" id="setRbRestoreBtn">/.test(html))
check("html: header checkbox with a label",/<th class="set-col-check"><input type="checkbox" id="setRbSelectAllBox" aria-label="[^"]+"><\/th>/.test(html))
check("js: button and header box are wired to the toggle",source.includes('getElementById("setRbSelectAllBtn").addEventListener("click",setRbToggleAll)')&&source.includes('getElementById("setRbSelectAllBox").addEventListener("change",setRbToggleAll)'))
const pick=(name)=>{const start=source.indexOf("function "+name+"(");const next=source.indexOf("\nfunction ",start+1);return source.slice(start,next)}
const elements={}
const element=(id)=>elements[id]||(elements[id]={id,textContent:"",disabled:false,checked:false,indeterminate:false})
let renders=0
const sandbox={setState:{rb:[],rbSelected:new Set(),rbSearch:""},document:{getElementById:element},setRenderRb:()=>{renders++;sandbox.setRbSyncSelectAll()},setFilteredRb:()=>sandbox.setState.rb.filter((it)=>!sandbox.setState.rbSearch||it.label.includes(sandbox.setState.rbSearch))}
vm.createContext(sandbox)
vm.runInContext(pick("setRbSyncSelectAll")+"\n"+pick("setRbToggleAll")+"\nthis.setRbSyncSelectAll=setRbSyncSelectAll;this.setRbToggleAll=setRbToggleAll",sandbox)
sandbox.setRbSyncSelectAll()
check("empty bin: Select all and the header box are disabled",element("setRbSelectAllBtn").disabled&&element("setRbSelectAllBox").disabled)
check("empty bin: Restore and Delete are disabled",element("setRbRestoreBtn").disabled&&element("setRbDeleteBtn").disabled)
sandbox.setState.rb=[{id:1,label:"alpha"},{id:2,label:"beta"},{id:3,label:"alpine"}]
sandbox.setRbToggleAll()
check("select all picks every shown item",[...sandbox.setState.rbSelected].sort().join(",")==="1,2,3")
check("button turns into Clear selection",element("setRbSelectAllBtn").textContent==="Clear selection")
check("header box is checked",element("setRbSelectAllBox").checked&&!element("setRbSelectAllBox").indeterminate)
check("Restore and Delete show the count",element("setRbRestoreBtn").textContent==="Restore Selected (3)"&&element("setRbDeleteBtn").textContent==="Delete Permanently (3)",[element("setRbRestoreBtn").textContent,element("setRbDeleteBtn").textContent])
sandbox.setRbToggleAll()
check("second click clears the selection",sandbox.setState.rbSelected.size===0&&element("setRbSelectAllBtn").textContent==="Select all")
sandbox.setState.rbSearch="alp"
sandbox.setRbToggleAll()
check("select all follows the search filter",[...sandbox.setState.rbSelected].sort().join(",")==="1,3")
sandbox.setState.rbSearch=""
sandbox.setRbSyncSelectAll()
check("a partial selection marks the header box indeterminate",element("setRbSelectAllBox").indeterminate&&!element("setRbSelectAllBox").checked)
check("refresh drops selections that left the bin",/setState\.rbSelected=new Set\(Array\.from\(setState\.rbSelected\)\.filter\(\(id\)=>liveIds\.has\(id\)\)\)/.test(source))
check("permanent delete keeps its confirm with the count",/appConfirm\(`Permanently delete \$\{ids\.length\} Recycle Bin item\(s\)\? This cannot be undone\.`/.test(source))
console.log((failed?"FAIL":"PASS")+" settings_recycle_select: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
