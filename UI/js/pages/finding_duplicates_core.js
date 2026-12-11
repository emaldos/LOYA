const FindingDuplicatesCore=(()=>{
const SEVERITIES=["critical","high","medium","low","info"]
const SEVERITY_LABELS={critical:"Critical",high:"High",medium:"Medium",low:"Low",info:"Info"}
const MERGE_LIMIT=20
const PASSWORD_MIN=10
const PASSWORD_MAX=256
function text(value){return typeof value==="string"?value:""}
function id(value){return Number.isInteger(value)&&value>0?value:0}
function strings(value){return Array.isArray(value)?value.map(text).filter(Boolean):[]}
function normFinding(finding){
const source=finding&&typeof finding==="object"?finding:{}
const severity=SEVERITIES.indexOf(text(source.severity))>=0?source.severity:"info"
return {id:id(source.id),report_id:id(source.report_id),report_title:text(source.report_title)||"Untitled report",report_status:text(source.report_status),title:text(source.title)||"Untitled finding",severity,cvss_score:typeof source.cvss_score==="number"&&isFinite(source.cvss_score)?source.cvss_score:null,has_vector:source.has_vector===true,targets:strings(source.targets),found_by:strings(source.found_by),evidence_count:Math.max(0,Math.floor(Number(source.evidence_count)||0)),excerpt:text(source.excerpt),description_length:Math.max(0,Math.floor(Number(source.description_length)||0)),cves:strings(source.cves),cwe:text(source.cwe)}
}
function normGroup(group){
const source=group&&typeof group==="object"?group:{}
const seen=new Set()
const findings=(Array.isArray(source.findings)?source.findings:[]).map(normFinding).filter((finding)=>{if(!finding.id||seen.has(finding.id))return false;seen.add(finding.id);return true})
const reasons=(Array.isArray(source.reasons)?source.reasons:[]).map((reason)=>text(reason&&reason.label)).filter(Boolean)
const score=Math.max(0,Math.min(100,Math.round(Number(source.score)||0)))
const keep=findings.some((finding)=>finding.id===source.suggested_keep)?source.suggested_keep:findings.length?findings[0].id:0
return {key:findings.map((finding)=>finding.id).sort((first,second)=>first-second).join("-"),score,reasons,suggested_keep:keep,findings}
}
function normGroups(data){
const seen=new Set()
return (data&&Array.isArray(data.groups)?data.groups:[]).map(normGroup).filter((group)=>{if(group.findings.length<2||seen.has(group.key))return false;seen.add(group.key);return true})
}
function scoreLabel(score){return score>=85?"Very likely":score>=70?"Likely":"Possible"}
function severityRank(severity){const index=SEVERITIES.indexOf(severity);return index<0?SEVERITIES.length:index}
function included(group,plan){return group.findings.filter((finding)=>plan.include.has(finding.id))}
function bestSeverity(findings){return findings.slice().sort((first,second)=>severityRank(first.severity)-severityRank(second.severity)||first.id-second.id)[0]}
function bestCvss(findings){return findings.slice().sort((first,second)=>(second.has_vector?1:0)-(first.has_vector?1:0)||(second.cvss_score===null?-1:second.cvss_score)-(first.cvss_score===null?-1:first.cvss_score)||first.id-second.id)[0]}
function bestDescription(findings){return findings.slice().sort((first,second)=>second.description_length-first.description_length||first.id-second.id)[0]}
function defaultPlan(group){
const findings=group.findings.slice(0,MERGE_LIMIT+1)
const include=new Set(findings.map((finding)=>finding.id))
const keep=include.has(group.suggested_keep)?group.suggested_keep:findings[0].id
return {keep,include,title:keep,severity:bestSeverity(findings).id,cvss:bestCvss(findings).id,description:bestDescription(findings).id,append:true}
}
function fixPlan(group,plan){
const valid=new Set(group.findings.map((finding)=>finding.id))
const include=new Set(Array.from(plan.include||[]).filter((value)=>valid.has(value)))
const members=group.findings.filter((finding)=>include.has(finding.id))
if(!members.length)return {keep:0,include,title:0,severity:0,cvss:0,description:0,append:plan.append!==false}
const keep=include.has(plan.keep)?plan.keep:members[0].id
const pick=(value,fallback)=>include.has(value)?value:fallback
return {keep,include,title:pick(plan.title,keep),severity:pick(plan.severity,bestSeverity(members).id),cvss:pick(plan.cvss,bestCvss(members).id),description:pick(plan.description,bestDescription(members).id),append:plan.append!==false}
}
function toggleInclude(group,plan,findingId){
const include=new Set(plan.include)
if(include.has(findingId))include.delete(findingId)
else if(include.size<=MERGE_LIMIT)include.add(findingId)
return fixPlan(group,Object.assign({},plan,{include}))
}
function canMerge(plan){return plan.include.size>=2&&plan.include.has(plan.keep)}
function needsFinalConfirm(group,plan){return included(group,plan).some((finding)=>finding.report_status==="final")}
function request(group,plan){
const clean=fixPlan(group,plan)
if(!canMerge(clean))return null
return {keep_id:clean.keep,merge_ids:Array.from(clean.include).filter((value)=>value!==clean.keep).sort((first,second)=>first-second),choices:{title:clean.title,severity:clean.severity,cvss:clean.cvss,description:clean.description,append_descriptions:clean.append}}
}
function preview(group,plan){
const clean=fixPlan(group,plan)
const members=included(group,clean)
const by=(value)=>members.find((finding)=>finding.id===value)
if(!canMerge(clean))return null
const union=(key)=>{const seen=new Map();members.forEach((finding)=>finding[key].forEach((value)=>{if(!seen.has(value.toLowerCase()))seen.set(value.toLowerCase(),value)}));return Array.from(seen.values())}
const cvss=by(clean.cvss)
return {title:by(clean.title).title,severity:by(clean.severity).severity,cvss_score:cvss.cvss_score,targets:union("targets"),found_by:union("found_by"),evidence_count:members.reduce((sum,finding)=>sum+finding.evidence_count,0),removed:members.length-1}
}
function optionLabel(finding,kind){
if(kind==="severity")return SEVERITY_LABELS[finding.severity]+" (from "+finding.title+")"
if(kind==="cvss")return (finding.cvss_score===null?"No score":finding.cvss_score.toFixed(1)+(finding.has_vector?" with vector":""))+" (from "+finding.title+")"
if(kind==="description")return finding.title+" ("+finding.description_length+" characters)"
return finding.title
}
function summary(group){return group.findings.length+" findings, "+scoreLabel(group.score).toLowerCase()+" the same ("+group.score+"%)"}
function passwordProblem(password,repeat){
const value=typeof password==="string"?password:""
if(value.length<PASSWORD_MIN)return "Use at least "+PASSWORD_MIN+" characters."
if(value.length>PASSWORD_MAX)return "Use at most "+PASSWORD_MAX+" characters."
if(value.trim()!==value)return "Remove the space at the start or the end."
if(new Set(value).size<4)return "Use more different characters."
if(repeat!==undefined&&repeat!==value)return "The two passwords do not match."
return ""
}
function statusScopes(reports,projects){
const out=[]
;(Array.isArray(projects)?projects:[]).forEach((project)=>{if(project&&text(project.uid))out.push({value:"project:"+project.uid,label:"Project: "+(text(project.name)||"Project"),scope:{project_uid:project.uid}})})
;(Array.isArray(reports)?reports:[]).forEach((report)=>{if(report&&id(report.id))out.push({value:"report:"+report.id,label:"Report: "+(text(report.title)||"Untitled report"),scope:{report_id:report.id}})})
return out
}
function preferredScope(scopes,filters){
const source=filters&&typeof filters==="object"?filters:{}
const wanted=id(source.report)?"report:"+source.report:text(source.project)?"project:"+source.project:""
return scopes.some((scope)=>scope.value===wanted)?wanted:scopes.length?scopes[0].value:""
}
return {SEVERITIES,SEVERITY_LABELS,MERGE_LIMIT,PASSWORD_MIN,PASSWORD_MAX,normFinding,normGroup,normGroups,scoreLabel,defaultPlan,fixPlan,toggleInclude,canMerge,needsFinalConfirm,request,preview,optionLabel,summary,passwordProblem,statusScopes,preferredScope,included}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=FindingDuplicatesCore
