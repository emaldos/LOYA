const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting_findings.js"),"utf8")
function grab(name){
const start=source.indexOf("function "+name+"(")
if(start<0)throw new Error("missing "+name)
const next=source.indexOf("\nfunction ",start+1)
const nextConst=source.indexOf("\nconst EPSS_TITLE",start+1)
const end=[next,nextConst].filter((x)=>x>0).sort((a,b)=>a-b)[0]
return source.slice(start,end)
}
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
const lib=new Function([grab("arr"),grab("findingEpss"),grab("epssText"),grab("epssMatches")].join("\n")+"\nreturn {findingEpss,epssText,epssMatches}")()
eq("highest EPSS of the CVEs",lib.findingEpss({cves:[{epss:0.2},{epss:0.975},{epss:null},{epss:"0.99"},{epss:7}]}),0.975)
eq("no CVE means no EPSS",[lib.findingEpss({}),lib.findingEpss({cves:[{id:"CVE-2024-1"}]})],[null,null])
eq("EPSS as a percentage",[lib.epssText(0.975),lib.epssText(0.0123),lib.epssText(1),lib.epssText(null)],["97.5%","1.23%","100.0%",""])
const high={cves:[{epss:0.6}]},low={cves:[{epss:0.05}]},none={cves:[]}
eq("filter any",[high,low,none].map((f)=>lib.epssMatches(f,"")),[true,true,true])
eq("filter 10% or more",[high,low,none].map((f)=>lib.epssMatches(f,"0.1")),[true,false,false])
eq("filter 50% or more",[high,low,none].map((f)=>lib.epssMatches(f,"0.5")),[true,false,false])
eq("filter no score",[high,low,none].map((f)=>lib.epssMatches(f,"none")),[false,false,true])
check("the list filters by EPSS",/if\(!epssMatches\(f,st\.epssFilter\)\)return false/.test(source)&&/st\.epssFilter\|\|/.test(source))
check("the list can sort by EPSS",/\{label:"Sort by EPSS",fn:\(\)=>sortBy\("epss"\)\}/.test(source))
check("rows show the EPSS badge",/rpt-fi-epss/.test(source))
check("refresh goes through the bridge only",/call\("findings_epss_refresh",\[reportId,ids\]\)/.test(source)&&!/api\.first\.org/.test(source)&&!/fetch\(/.test(source))
console.log("reporting_epss: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
