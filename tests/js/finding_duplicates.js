const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const D=require(path.join(ROOT,"UI","js","pages","finding_duplicates_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const HOSTILE='<img src=x onerror="alert(1)">'
const data={groups:[
{score:95,reasons:[{label:"Same title",points:60},{label:HOSTILE,points:1},{points:5},null],suggested_keep:2,findings:[
{id:1,report_id:10,report_title:"Web",report_status:"draft",title:"[nuclei] SQL injection",severity:"high",cvss_score:7.5,has_vector:false,targets:["web01:443"],found_by:["nuclei"],evidence_count:1,excerpt:"one",description_length:3,cves:["CVE-2024-1"]},
{id:2,report_id:10,report_title:"Web",report_status:"draft",title:"SQL injection",severity:"critical",cvss_score:9.8,has_vector:true,targets:["web01","WEB01:443"],found_by:["burp"],evidence_count:2,excerpt:"two",description_length:900},
{id:3,report_id:11,report_title:"Old",report_status:"final",title:HOSTILE,severity:HOSTILE,cvss_score:"9",targets:[HOSTILE,7],found_by:"x",evidence_count:-1,description_length:2000},
{id:3,title:"repeated id"},{id:0,title:"no id"},"text"]},
{score:300,suggested_keep:99,findings:[{id:7,title:"A"},{id:8,title:"B"}]},
{score:60,findings:[{id:9,title:"alone"}]},
{score:95,findings:[{id:2},{id:1},{id:3}]},
"text",null]}
const groups=D.normGroups(data)
eq("groups: bad groups, single findings and repeats are dropped",groups.map((group)=>group.key),["1-2-3","7-8"])
eq("groups: a hostile finding falls back to safe values",[groups[0].findings[2].severity,groups[0].findings[2].cvss_score,groups[0].findings[2].targets,groups[0].findings[2].found_by,groups[0].findings[2].evidence_count,groups[0].findings[2].title],["info",null,[HOSTILE],[],0,HOSTILE])
eq("groups: reasons keep labels as text, score is clamped, keep falls back",[groups[0].reasons,groups[1].score,groups[1].suggested_keep],[["Same title",HOSTILE],100,7])
eq("labels: score words",[D.scoreLabel(95),D.scoreLabel(70),D.scoreLabel(55)],["Very likely","Likely","Possible"])
eq("labels: group summary",D.summary(groups[0]),"3 findings, very likely the same (95%)")
const plan=D.defaultPlan(groups[0])
eq("plan: defaults keep the suggestion, the worst severity, the best score and the longest text",[plan.keep,Array.from(plan.include),plan.title,plan.severity,plan.cvss,plan.description,plan.append],[2,[1,2,3],2,2,2,3,true])
const without=D.toggleInclude(groups[0],plan,3)
eq("plan: leaving a finding out moves the choices off it",[Array.from(without.include),without.description,without.keep],[[1,2],2,2])
const withoutKeep=D.toggleInclude(groups[0],plan,2)
eq("plan: leaving the kept one out picks another to keep",[withoutKeep.keep,withoutKeep.title,withoutKeep.severity,withoutKeep.cvss],[1,1,1,1])
eq("plan: a tampered plan is repaired",(()=>{const fixed=D.fixPlan(groups[0],{keep:99,include:new Set([1,2,99]),title:99,severity:HOSTILE,cvss:null,description:3});return [fixed.keep,Array.from(fixed.include),fixed.title,fixed.severity,fixed.cvss,fixed.description,fixed.append]})(),[1,[1,2],1,2,2,2,true])
eq("plan: merging needs two findings",[D.canMerge(plan),D.canMerge(D.toggleInclude(groups[0],without,1)),D.request(groups[0],D.toggleInclude(groups[0],without,1))],[true,false,null])
eq("plan: the request names ids and choices only",D.request(groups[0],plan),{keep_id:2,merge_ids:[1,3],choices:{title:2,severity:2,cvss:2,description:3,append_descriptions:true}})
eq("plan: a Final report needs a confirmation only while its finding is in",[D.needsFinalConfirm(groups[0],plan),D.needsFinalConfirm(groups[0],without)],[true,false])
eq("preview: targets and sources are joined without repeats",D.preview(groups[0],without),{title:"SQL injection",severity:"critical",cvss_score:9.8,targets:["web01:443","web01"],found_by:["nuclei","burp"],evidence_count:3,removed:1})
eq("preview: nothing to show for one finding",D.preview(groups[0],D.toggleInclude(groups[0],without,1)),null)
eq("options: labels say where a value comes from",[D.optionLabel(groups[0].findings[0],"title"),D.optionLabel(groups[0].findings[1],"severity"),D.optionLabel(groups[0].findings[1],"cvss"),D.optionLabel(groups[0].findings[2],"cvss"),D.optionLabel(groups[0].findings[1],"description")],["[nuclei] SQL injection","Critical (from SQL injection)","9.8 with vector (from SQL injection)","No score (from "+HOSTILE+")","SQL injection (900 characters)"])
eq("password: rules",[D.passwordProblem("short"),D.passwordProblem("aaaaaaaaaaaa"),D.passwordProblem(" correct horse 42"),D.passwordProblem("correct horse 42","correct horse 43"),D.passwordProblem("correct horse 42","correct horse 42"),D.passwordProblem(null),D.passwordProblem("x".repeat(300))],["Use at least 10 characters.","Use more different characters.","Remove the space at the start or the end.","The two passwords do not match.","","Use at least 10 characters.","Use at most 256 characters."])
const scopes=D.statusScopes([{id:10,title:"Web"},{id:"x"},null,{id:11,title:""}],[{uid:"p1",name:"ACME"},{uid:""},null])
eq("status file: scopes list projects then reports",scopes.map((scope)=>[scope.value,scope.label,scope.scope]),[["project:p1","Project: ACME",{project_uid:"p1"}],["report:10","Report: Web",{report_id:10}],["report:11","Report: Untitled report",{report_id:11}]])
eq("status file: the board filter picks the scope",[D.preferredScope(scopes,{report:11,project:"p1"}),D.preferredScope(scopes,{project:"p1"}),D.preferredScope(scopes,{project:"gone"}),D.preferredScope([],{})],["report:11","project:p1","project:p1",""])
const sources=["finding_duplicates.js","finding_duplicates_core.js","findings_status_file.js"].map((name)=>read("UI","js","pages",name))
check("views: no HTML is built from strings",sources.every((source)=>!/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(source)))
check("views: no inline style and no network",sources.every((source)=>!/\.style\.|setAttribute\("style"|fetch\(|XMLHttpRequest|WebSocket|https?:\/\//.test(source)))
check("views: merging and exporting go through the validated bridge calls",/reports\.merge_findings/.test(sources[0])&&/reportsIO.export_status_file/.test(sources[2])&&!/finding_delete|finding_update/.test(sources.join("")))
check("status dialog: the password is not kept or logged",!/localStorage|sessionStorage|console\.|bridgeCall\("settings/.test(sources[2])&&/password\.value="";repeat\.value=""/.test(sources[2]))
check("files: no blank lines, no comments, no long dashes",sources.every((source)=>!/\n\s*\n/.test(source)&&!/^\s*\/\//m.test(source)&&!/\/\*/.test(source)&&!/[–—]/.test(source)))
console.log("finding duplicates: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
