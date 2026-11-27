const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const api=require(path.join(ROOT,"UI","js","pages","reporting.js"))
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
const counts=(f,s,meta)=>({meta:meta,findings:Object.assign({added:0,removed:0,changed:0,unchanged:0},f),sections:Object.assign({added:0,removed:0,changed:0,unchanged:0},s)})
eq("no differences",api.rpgCmpSummary({same:true,counts:counts({},{},0)}),"No differences")
eq("counts at the top",api.rpgCmpSummary({same:false,counts:counts({changed:3,added:1},{changed:1},2)}),"3 findings changed, 1 added; 1 section changed; 2 details changed")
eq("singular and only added",api.rpgCmpSummary({same:false,counts:counts({added:1},{removed:2},0)}),"1 finding added; 2 sections removed")
eq("word diff highlights",api.rpgCmpDiffHtml([{type:"equal",text:"ran over"},{type:"delete",text:"two"},{type:"insert",text:"three"},{type:"equal",text:"weeks"}]),'ran over <del class="rpg-cmp-del">two</del> <ins class="rpg-cmp-ins">three</ins> weeks')
eq("diff text is escaped",api.rpgCmpDiffHtml([{type:"insert",text:"<img src=x onerror=alert(1)>"}]),'<ins class="rpg-cmp-ins">&lt;img src=x onerror=alert(1)&gt;</ins>')
const result={same:false,counts:counts({changed:1,added:1,unchanged:4},{removed:1,unchanged:2},1),
meta:[{field:"client",label:"Client",before:"ACME",after:"ACME Corp",diff:[{type:"delete",text:"ACME"},{type:"insert",text:"ACME Corp"}]}],
sections:[{state:"unchanged",title:"Scope",changes:[],diff:[]},{state:"removed",title:"Temporary <notes>",before_title:"Temporary <notes>",changes:[],hidden:[false,false],diff:[{type:"delete",text:"Remove"}]}],
findings:[{state:"changed",title:"SQL injection",severity:["high","critical"],fields:[{field:"status",label:"Status",before:"open",after:"fixed",diff:[]}]},{state:"added",title:"Open redirect",severity:["","low"],fields:[]},{state:"unchanged",title:"Hidden from the view",severity:["low","low"],fields:[]}]}
const html=api.rpgCmpHtml(result)
check("summary line first",html.indexOf('<div class="rpg-cmp-totals">1 finding changed, 1 added; 1 section removed; 1 detail changed</div>')===0)
check("groups are collapsible",(html.match(/<details class="rpg-cmp-group" open>/g)||[]).length===3)
check("changed findings start open, added collapsed",/<details class="rpg-cmp-item" open><summary><span class="rpg-cmp-state rpg-cmp-changed">Changed<\/span><span class="rpg-cmp-title">SQL injection<\/span><span class="rpg-cmp-sev">Critical<\/span>/.test(html)&&/<details class="rpg-cmp-item"><summary><span class="rpg-cmp-state rpg-cmp-added">Added/.test(html))
check("a value change without a word diff shows before and after",html.indexOf('<del class="rpg-cmp-del">open</del> &rarr; <ins class="rpg-cmp-ins">fixed</ins>')>0)
check("unchanged items are only counted",html.indexOf("Hidden from the view")<0&&html.indexOf("Scope")<0&&/4 unchanged/.test(html)&&/2 unchanged/.test(html))
check("titles are escaped",html.indexOf("Temporary &lt;notes&gt;")>0&&html.indexOf("<notes>")<0)
check("report details group shows the client change",/Report details/.test(html)&&/ACME Corp/.test(html))
eq("picker options",api.rpgCmpOptions([{id:7,label:"Sent <x>",created_at:"2026-11-20T10:11:12+00:00"}],true),'<option value="current">Current report</option><option value="7">Sent &lt;x&gt; (2026-11-20 10:11 UTC)</option>')
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting.js"),"utf8")
check("the versions dialog has a Compare button",/rpgFootBtn\(m,"Compare versions","",\(\)=>rpgOpenCompare\(\)\)/.test(source))
check("compare goes through bridgeCall",/bridgeCall\("reports\.version_compare",\[rep\.id,sides\[0\],sides\[1\]\]\)/.test(source))
console.log("reporting_compare: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
