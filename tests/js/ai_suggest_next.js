const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","ai.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const helperStart=source.indexOf("const AI_PROFILE_EXAMPLES_MAX")
const helperEnd=source.indexOf("function aiEscapeHtml")
const flowStart=source.indexOf("function aiLiveProfileSummary(")
const flowEnd=source.indexOf("function aiResolveArg(")
check("ai: the profile summary helpers are in ai.js",helperStart>0&&helperEnd>helperStart&&flowStart>0&&flowEnd>flowStart)
const calls=[]
let answers={}
const bridgeCall=(name,args)=>{calls.push([name,args||[]]);const answer=answers[name];return answer instanceof Error?Promise.reject(answer):Promise.resolve(typeof answer==="function"?answer(...(args||[])):answer)}
const api=new Function("bridgeCall",source.slice(helperStart,helperEnd)+source.slice(flowStart,flowEnd)+";return {aiProfileElementNames,aiProfileSummaryText,aiLiveProfileSummary,AI_PROFILE_EXAMPLES_MAX}")(bridgeCall)
const view={id:"t1",name:"ACME",kind:"web_application",counts:{hosts:3,ports_open:1,employees:12,domains:0,values:40},elements:[{name:"IPv4",secret:false,candidate_count:1},{name:"Host_Name",secret:false,candidate_count:7},{name:"Password",secret:true,candidate_count:2},{name:"Empty",secret:false,candidate_count:0}]}
const own=(values)=>values.map((value,index)=>({id:"c"+index,value,origin:"field"}))
const run={elements:[{name:"IPv4",secret:false,candidates:own(["10.0.0.5"]).concat([{id:"x",value:"10.9.9.9",origin:"choice"}])},{name:"Host_Name",secret:false,candidates:own(["a","b","b","c","d","e","f","g\nh"]).concat([{id:"l",value:"loot-host",origin:"loot"}])},{name:"Password",secret:true,candidates:own(["hunter2"])}]}
check("element names: non secret elements with values only",JSON.stringify(api.aiProfileElementNames(view))==='["IPv4","Host_Name"]'&&JSON.stringify(api.aiProfileElementNames(null))==="[]")
const text=api.aiProfileSummaryText(view,run)
check("summary: name, kind and counts",text.startsWith('Live profile "ACME" (kind: web application)\nCounts: 3 hosts, 1 open port, 12 employees, 40 values'),text)
check("summary: single value element shows its value",text.includes("- IPv4: 10.0.0.5")&&!text.includes("10.9.9.9"),text)
check("summary: multi value element shows the count and up to 5 examples",text.includes("- Host_Name (7 values), for example: a, b, c, d, e")&&!text.includes("loot-host")&&!text.includes("e, f"),text)
check("summary: secrets are never sent, the name only",!text.includes("hunter2")&&text.includes("- Secret elements with values (values not shared): Password"),text)
const leaky=api.aiProfileSummaryText({name:"B",kind:"host",counts:{},elements:[{name:"Token",secret:true,candidate_count:1}]},{elements:[{name:"token",secret:false,candidates:own(["abc123"])},{name:"Key",candidates:[{value:"s3cr3t",origin:"field",secret:true}]}]})
check("summary: a secret element or value slipping through the run result is still left out",!leaky.includes("abc123")&&!leaky.includes("s3cr3t")&&leaky.includes("Counts: nothing recorded yet"),leaky)
check("summary: empty profile",api.aiProfileSummaryText({name:"C",kind:"host",counts:{},elements:[]},null).endsWith("Elements: none filled yet"))
;(async()=>{
answers={"profiles.list":[{id:"t0",name:"Other",status:"not_used"},{id:"t1",name:"ACME",status:"live"}],"profiles.get":view,"profiles.run_candidates":run}
const summary=await api.aiLiveProfileSummary("ACME")
check("flow: live profile, then profiles.get, then run_candidates for the non secret elements",summary===text&&JSON.stringify(calls.map((call)=>call[0]))==='["profiles.list","profiles.get","profiles.run_candidates"]'&&JSON.stringify(calls[1][1])==='["t1"]'&&JSON.stringify(calls[2][1])==='[["{IPv4} {Host_Name}"],"t1"]',JSON.stringify(calls))
calls.length=0
answers["profiles.run_candidates"]=new Error("boom")
const partial=await api.aiLiveProfileSummary("ACME")
check("flow: a failing run_candidates still sends kind and counts",partial.includes("Counts: 3 hosts")&&partial.includes("Secret elements")&&!partial.includes("10.0.0.5"),partial)
answers={"profiles.list":[{id:"t2",name:"Named",status:"not_used"}],"profiles.get":{id:"t2",name:"Named",kind:"host",counts:{},elements:[]}}
calls.length=0
check("flow: falls back to the profile with the live name",(await api.aiLiveProfileSummary("Named")).startsWith('Live profile "Named"')&&!calls.some((call)=>call[0]==="profiles.run_candidates"))
answers={"profiles.list":new Error("down")}
check("flow: a bridge failure gives an empty summary",(await api.aiLiveProfileSummary("x"))==="")
answers={"profiles.list":[]}
check("flow: no live profile gives an empty summary",(await api.aiLiveProfileSummary("x"))==="")
const branchStart=source.indexOf('if(name==="suggest-next"){')
const branch=source.slice(branchStart,source.indexOf('if(name==="run"){',branchStart))
check("suggest-next: sends the profile summary, not the raw live map",branch.includes("aiLiveProfileSummary(t.name)")&&!/t\.values/.test(branch))
check("style: no em or en dash in the new helpers",!new RegExp("["+String.fromCharCode(8211,8212)+"]").test(source.slice(helperStart,helperEnd)+source.slice(flowStart,flowEnd)))
console.log("ai_suggest_next: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})()
