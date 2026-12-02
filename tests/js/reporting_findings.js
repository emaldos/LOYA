const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" != "+JSON.stringify(want))
const ctx={console,document:{addEventListener(){}},ReportCore:{escapeHtml:(text)=>String(text)},ReportWidgets:{el:()=>null}}
ctx.window=ctx
vm.createContext(ctx)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting_findings.js"),"utf8"),ctx)
const F=ctx.ReportFindings
check("the page script loads and exposes the picker helper",F&&typeof F.pickEntries==="function"&&typeof F.mount==="function")
const target={id:7,name:"ACME",values:{Wordlist:"/w.txt",IPv4:"10.0.0.5",Password:"x",Domain:"acme.example"}}
eq("without profile candidates: name, addresses first, secrets never",F.pickEntries(target,null).map((entry)=>[entry.key,entry.value]),[["Target name only",""],["IPv4","10.0.0.5"],["Domain","acme.example"],["Wordlist","/w.txt"]])
const assets=[{key:"IPv4",value:"10.0.0.5",record_title:""},{key:"IPv4",value:"10.0.0.6",record_title:"web01"},{key:"Subdomain",value:"shop.acme.example",record_title:""},{key:"Token",value:"leak",record_title:""}]
eq("with profile candidates: every address once, then the rest of the projection",F.pickEntries(target,assets).map((entry)=>[entry.key,entry.value]),[["Target name only",""],["IPv4","10.0.0.5"],["IPv4 (web01)","10.0.0.6"],["Subdomain","shop.acme.example"],["Domain","acme.example"],["Wordlist","/w.txt"]])
eq("entries carry the target",F.pickEntries(target,assets).every((entry)=>entry.target_id==="7"&&entry.name==="ACME"),true)
const src=fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting_findings.js"),"utf8")
check("the picker asks the profiles bridge for candidates and falls back on error",/bridgeCall\("profiles\.asset_candidates",\[workspace,ids\]\)\.catch\(\(\)=>\(\{\}\)\)/.test(src))
check("findings list has a tag filter bar of kind finding",src.indexOf('LoyaTags.filterBar(tagSlot,"finding",')>=0&&src.indexOf("if(tagFilterOn()&&!LoyaTags.matches(arr(f.tags),st.tagFilter))return false")>=0)
check("an active tag filter counts as a filter",/function filtersActive\(\)\{return !!\([^\n]*tagFilterOn\(\)/.test(src))
console.log("reporting_findings: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
