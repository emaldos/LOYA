const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const A=require(path.join(ROOT,"UI","js","components","ai-futures.js"))
const SRC=read("UI","js","components","ai-futures.js")
const CSS=read("UI","css","ai-futures.css")
const FRAGMENT=read("UI","pages","ai-futures.html")
const SETTINGS_HTML=read("UI","pages","settings.html")
const SETTINGS_JS=read("UI","js","pages","settings.js")
const MAIN_HTML=read("UI","windows","main.html")
const BRIDGE_SRC=read("UI","js","bridge.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function clone(value){return JSON.parse(JSON.stringify(value))}
const XSS='"><img src=x onerror="alert(1)"><script>alert(2)</script>'
const CATALOG={contract_version:"1.0",format:"loya-ai-dataset",format_version:1,sources:[{key:"db:Notes",classification:"eligible",opt_in:false,reason:"Notes are the user's own knowledge.",record_types:["note"],origin:"user",licenses:["user-content"],children:["db:NoteTargets"]},{key:"db:NotesHistory",classification:"review",opt_in:true,reason:"Older note revisions.",record_types:["note_revision"],origin:"user",licenses:["user-content"],children:[]},{key:"db:Commands",classification:"eligible",opt_in:false,reason:"Commands.",record_types:["command"],origin:"user",licenses:["user-content"],children:[]},{key:"db:CommandsNotes",classification:"eligible",opt_in:false,reason:"Command library.",record_types:["command"],origin:"user",licenses:["user-content"],children:[]},{key:"db:Playbooks",classification:"review",opt_in:true,reason:"Chains.",record_types:["chain"],origin:"user",licenses:["user-content"],children:["db:PlaybookSteps","db:ChainGraphs"]},{key:"db:FindingLibrary",classification:"eligible",opt_in:false,reason:"Findings library.",record_types:["finding_template"],origin:"user",licenses:["user-content"],children:[]},{key:"db:CveRecords",classification:"eligible",opt_in:false,reason:"CVE Intel.",record_types:["cve"],origin:"public",licenses:["cve-terms","nvd-terms"],children:["db:CveKev"]}],profiles:[{id:"rag",label:"RAG knowledge",folder:"knowledge/",formats:["md","json","jsonl"],optional_formats:[],record_types:["note"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"sft",label:"Supervised fine tuning",folder:"training/sft/",formats:["jsonl"],optional_formats:[],record_types:["note"],needs_expected_answers:true,installed:true,frameworks:[{id:"alpaca",label:"Alpaca"},{id:"sharegpt",label:"ShareGPT"}]},{id:"cpt",label:"Continued pretraining",folder:"training/cpt/",formats:["jsonl","txt"],optional_formats:[{format:"parquet",available:false}],record_types:["note"],needs_expected_answers:false,installed:true,frameworks:[{id:"text_only",label:"Text only"}]},{id:"dpo",label:"Preference pairs",folder:"training/dpo/",formats:["jsonl"],optional_formats:[],record_types:["finding"],needs_expected_answers:true,installed:true,frameworks:[{id:"trl_conversational_preference",label:"TRL"}]},{id:"tool",label:"Tool intelligence",folder:"tools/",formats:["jsonl","json"],optional_formats:[],record_types:["command"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"evidence",label:"Evidence analysis",folder:"evidence/",formats:["jsonl"],optional_formats:[],record_types:["evidence"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"methodology",label:"Methodology intelligence",folder:"methodology/",formats:["json"],optional_formats:[{format:"yaml",available:true}],record_types:["chain"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"vulnerability",label:"Vulnerability knowledge",folder:"vulnerabilities/",formats:["jsonl"],optional_formats:[{format:"parquet",available:false}],record_types:["cve"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"reporting",label:"Reporting intelligence",folder:"reporting/",formats:["md","jsonl"],optional_formats:[],record_types:["report"],needs_expected_answers:false,installed:true,frameworks:[]},{id:"evaluation",label:"Evaluation",folder:"evaluation/",formats:["jsonl"],optional_formats:[],record_types:["note"],needs_expected_answers:true,installed:true,frameworks:[]},{id:"complete",label:"Complete dataset",folder:"",formats:["jsonl","json","md","txt"],optional_formats:[{format:"parquet",available:false},{format:"yaml",available:true}],record_types:[],needs_expected_answers:false,installed:true,frameworks:[]}],output_modes:["folder","zip","encrypted"],cve_scopes:["all","selected","referenced"],licenses:[{id:"user-content",name:"Content written in this LOYA install"},{id:"cve-terms",name:"CVE Terms of Use"},{id:"nvd-terms",name:"NVD Terms of Use"}],defaults:{dataset_key:"adhoc",dataset_name:"LOYA dataset",dataset_version:"1.0.0",split:{seed:42,ratios:[0.8,0.1,0.1]},chunk:{tokens:800,overlap:100},limits:{max_records:500000,max_rows:300000,max_memory_mb:512},output:{mode:"folder"}},limit_bounds:{max_records:[1,5000000],max_rows:[1,3000000],max_memory_mb:[16,8192]},encryption_at_rest:false,excluded:[{key:"db:TargetLoot",reason:"Collected credentials and hashes. Never part of any dataset, preview or log."},{key:"db:Secrets",reason:"Stored API keys and agent credentials."}]}
const TOP_KEYS=["dataset_key","dataset_name","dataset_version","base_version","profiles","sources","include_review","options","split","chunk","include_utilities","output","limits"]
const GLOBAL_OPTIONS=["optional_formats","cve_scope","cve_ids","cve_products","cve_published_from","cve_published_to","excluded_licenses","evidence_max_chars","include_watchlist"]
const PROFILE_OPTIONS={rag:["chunk_mode","markdown_files"],sft:["include_system","system_prompt","frameworks"],cpt:["text_format","min_tokens","txt","parquet","frameworks"],dpo:["frameworks"]}
function unknownKeys(value,allowed){return Object.keys(value||{}).filter((key)=>!allowed.includes(key)).sort()}
function strictSettings(settings){
if(!settings||typeof settings!=="object"||Array.isArray(settings))throw new Error("settings must be an object")
const top=unknownKeys(settings,TOP_KEYS);if(top.length)throw new Error("Unknown export settings: "+top.join(", "))
const options=settings.options||{}
const badOptions=unknownKeys(options,GLOBAL_OPTIONS.concat(Object.keys(PROFILE_OPTIONS)));if(badOptions.length)throw new Error("Unknown export options: "+badOptions.join(", "))
Object.keys(PROFILE_OPTIONS).forEach((profileId)=>{if(options[profileId]!==undefined){const bad=unknownKeys(options[profileId],PROFILE_OPTIONS[profileId]);if(bad.length)throw new Error("Unknown "+profileId+" options: "+bad.join(", "))}})
if(options.optional_formats!==undefined&&(typeof options.optional_formats!=="object"||Array.isArray(options.optional_formats)))throw new Error("optional_formats per profile")
if(unknownKeys(settings.split,["seed","ratios"]).length)throw new Error("split keys")
if(unknownKeys(settings.chunk,["tokens","overlap"]).length)throw new Error("chunk keys")
if(unknownKeys(settings.output,["mode","folder"]).length)throw new Error("output keys")
if(unknownKeys(settings.limits,["max_records","max_rows","max_memory_mb"]).length)throw new Error("Unknown export limits")
if(!Array.isArray(settings.profiles)||!settings.profiles.every((item)=>typeof item==="string"))throw new Error("profiles must be a list of ids")
if(!Array.isArray(settings.sources)||!settings.sources.every((item)=>typeof item==="string"))throw new Error("sources must be a list of keys")
if(typeof settings.include_review!=="boolean"||typeof settings.include_utilities!=="boolean")throw new Error("flags must be booleans")
if(!Array.isArray(settings.split.ratios)||settings.split.ratios.length!==3||Math.abs(settings.split.ratios.reduce((a,b)=>a+b,0)-1)>1e-6)throw new Error("Split ratios are three numbers that add up to 1.")
if(!Number.isInteger(settings.split.seed)||!Number.isInteger(settings.chunk.tokens)||!Number.isInteger(settings.chunk.overlap))throw new Error("whole numbers")
Object.values(settings.limits).forEach((value)=>{if(!Number.isInteger(value))throw new Error("limits are whole numbers")})
const review=settings.sources.filter((key)=>{const entry=CATALOG.sources.find((source)=>source.key===key);return entry&&entry.opt_in})
if(review.length&&settings.include_review!==true)throw new Error(review[0]+" needs explicit selection and review.")
return settings
}
function makeFakeBridge(state){
const calls=[]
const record=(name,args)=>calls.push({name,args:clone(args)})
const api={
catalog(){record("catalog",[]);return CATALOG},
validate(settings){record("validate",[settings]);strictSettings(settings);return {valid:true,errors:[],warnings:[],needs_pin:!!state.needsPin&&settings.output.mode!=="encrypted",needs_password:settings.output.mode==="encrypted",settings:{},package_name:"loya-dataset-v1.0.0"}},
preview(settings,sampleSize){record("preview",[settings,sampleSize]);strictSettings(settings);if(!Number.isInteger(sampleSize))throw new Error("The preview size must be a whole number.");return {sampled:1,truncated:false,decisions:{accept:1},statuses:{pending:1},reasons:{},estimates:{"db:Notes":3},records:[{id:"rec-1",record_type:"note",source_key:"db:Notes",review_status:"pending",decision:"accept",reasons:[],title:"Nmap",excerpt:"Scan"}],profiles:["rag"]}},
review_queue(settings,limit,offset,status){record("review_queue",[settings,limit,offset,status]);strictSettings(settings);return {items:[],total:0,offset,limit,truncated:false,dataset_key:settings.dataset_key}},
decide(settings,recordIds,decision){record("decide",[settings,recordIds,decision]);strictSettings(settings);if(!["approved","rejected","pending"].includes(decision))throw new Error("bad decision");return {updated:recordIds.length,missing:[],refused:0,truncated:false}},
approve_source(settings,sourceKey){record("approve_source",[settings,sourceKey]);strictSettings(settings);return {approved:3,source_key:sourceKey}},
review_counts(datasetKey){record("review_counts",[datasetKey]);return {approved:1,rejected:0,quarantined:0}},
forget_reviews(datasetKey){record("forget_reviews",[datasetKey]);return {forgotten:1}},
pick_output_folder(){record("pick_output_folder",[]);return {path:state.folder,name:"out"}},
start(settings,pin,password){record("start",[settings,pin,password]);strictSettings(settings);if(settings.output.folder!==state.folder)throw new Error("Choose the output folder for the dataset package again.");return {job_id:"aif-1",state:"starting",active:true,percent:0}},
poll(jobId){record("poll",jobId===undefined?[]:[jobId]);return {job_id:"aif-1",state:"done",active:false,percent:100,result:null}},
cancel(jobId){record("cancel",[jobId]);return {cancelled:true,state:"cancelling"}},
pick_package(kind){record("pick_package",[kind]);return {path:"/tmp/pkg",name:"pkg",kind}},
validate_package(pathValue){record("validate_package",[pathValue]);return {valid:true,exit_code:0,checked_files:3,checked_rows:9,problems:0,warnings:0,issues:[]}},
}
const fakeWindow={pywebview:{api:{aiFutures:api}},addEventListener(){}}
const bridgeCall=new Function("window",BRIDGE_SRC+";return bridgeCall")(fakeWindow)
return {calls,bridgeCall,invoke:(spec)=>bridgeCall(spec.method,spec.args)}
}
const form=()=>A.aifDefaultForm(CATALOG)
const payload=(value)=>A.aifSettingsPayload(value,CATALOG)
const base=payload(form())
eq("default payload is exactly what S35 takes",base,{dataset_key:"adhoc",dataset_name:"LOYA dataset",dataset_version:"1.0.0",profiles:["rag"],sources:["db:Notes","db:NoteTargets","db:Commands","db:CommandsNotes"],include_review:false,options:{cve_scope:"all",rag:{chunk_mode:"heading",markdown_files:true}},split:{seed:42,ratios:[0.8,0.1,0.1]},chunk:{tokens:800,overlap:100},include_utilities:false,output:{mode:"folder"},limits:{max_records:500000,max_rows:300000,max_memory_mb:512}})
check("default payload passes the strict bridge",(()=>{try{strictSettings(base);return true}catch(error){return false}})())
check("payload never carries UI only keys",!("purpose" in base)&&!("frameworks" in base)&&!("cve" in base)&&!("base_version" in base))
eq("default form keeps the catalog defaults",[form().split.train,form().split.validation,form().split.test,form().split.seed,form().chunk.tokens],["80","10","10","42","800"])
const scenarios=[]
const addScenario=(name,change)=>{const value=form();change(value);scenarios.push([name,value])}
addScenario("pentester",(value)=>A.aifApplyPurpose(value,"pentester",CATALOG))
addScenario("fine tuning with a system message and layouts",(value)=>{A.aifApplyPurpose(value,"finetune",CATALOG);value.sft.include_system=true;value.sft.system_prompt="You are a careful tester.";A.aifToggleNested(value,"frameworks","sft","alpaca",true);A.aifToggleNested(value,"frameworks","dpo","trl_conversational_preference",true)})
addScenario("pretraining with parquet and plain text",(value)=>{A.aifApplyPurpose(value,"pretrain",CATALOG);value.cpt.text_format="plain";value.cpt.min_tokens="16";value.cpt.txt=false;A.aifToggleNested(value,"optional_formats","cpt","parquet",true);A.aifToggleNested(value,"frameworks","cpt","text_only",true)})
addScenario("complete with every option",(value)=>{A.aifApplyPurpose(value,"complete",CATALOG);A.aifSetIncludeReview(value,true,CATALOG);A.aifToggleSource(value,"db:Playbooks",true,CATALOG);A.aifToggleSource(value,"db:CveRecords",true,CATALOG);value.cve.scope="referenced";value.cve.watchlist=true;value.cve.products="apache tomcat, openssl";value.cve.from="2020-01-01";value.cve.to="2024-12-31";A.aifToggleLicense(value,"nvd-terms",true);value.evidence_max_chars="5000";A.aifToggleNested(value,"optional_formats","methodology","yaml",true);value.include_utilities=true;value.limits.max_rows="1000";value.output.mode="zip";value.chunk.mode="token"})
addScenario("selected CVEs, encrypted",(value)=>{A.aifToggleProfile(value,"vulnerability",true);A.aifToggleSource(value,"db:CveRecords",true,CATALOG);value.cve.scope="selected";value.cve.ids="cve-2024-1234 CVE-2023-4567";value.output.mode="encrypted";value.dataset_key="client.a:2026";value.base_version="1.0.0";value.dataset_version="1.1.0"})
scenarios.forEach(([name,value])=>{
const settings=payload(value)
let error=null
try{strictSettings(settings)}catch(caught){error=caught}
check("scenario passes the strict bridge: "+name,!error,error&&error.message)
check("scenario keys are contract keys: "+name,Object.keys(settings).every((key)=>A.AIF_SETTINGS_KEYS.includes(key)))
check("scenario passes the client checks: "+name,A.aifCheckForm(value,CATALOG,{}).length===0,JSON.stringify(A.aifCheckForm(value,CATALOG,{})))
})
const full=payload(scenarios[3][1])
eq("complete keeps the profile id",full.profiles,["complete"])
eq("complete options cover every expanded profile",Object.keys(full.options).sort(),["cpt","cve_products","cve_published_from","cve_published_to","cve_scope","evidence_max_chars","excluded_licenses","include_watchlist","optional_formats","rag","sft"])
eq("optional formats are per profile",full.options.optional_formats,{methodology:["yaml"]})
eq("products keep their spaces",full.options.cve_products,["apache tomcat","openssl"])
eq("review sources follow their parent",full.sources,["db:Notes","db:NoteTargets","db:Commands","db:CommandsNotes","db:Playbooks","db:PlaybookSteps","db:ChainGraphs","db:CveRecords","db:CveKev"])
eq("evidence limit is a number",full.options.evidence_max_chars,5000)
eq("limits are numbers",full.limits,{max_records:500000,max_rows:1000,max_memory_mb:512})
const cpt=payload(scenarios[2][1])
eq("cpt options",cpt.options.cpt,{text_format:"plain",txt:false,min_tokens:16,parquet:true,frameworks:["text_only"]})
eq("cpt parquet is also an optional format",cpt.options.optional_formats,{cpt:["parquet"]})
check("cpt only has no rag options",!("rag" in cpt.options))
const sft=payload(scenarios[1][1])
eq("sft options",sft.options.sft,{include_system:true,system_prompt:"You are a careful tester.",frameworks:["alpaca"]})
eq("dpo frameworks",sft.options.dpo,{frameworks:["trl_conversational_preference"]})
const cve=payload(scenarios[4][1])
eq("selected CVE ids are upper case",cve.options.cve_ids,["CVE-2024-1234","CVE-2023-4567"])
eq("encrypted output without a folder",cve.output,{mode:"encrypted"})
eq("base version only when set",cve.base_version,"1.0.0")
check("watchlist only with the referenced scope",!("include_watchlist" in cve.options))
const unknown=payload(Object.assign(form(),{sources:["db:Notes","db:TargetLoot","db:NoteTargets"],profiles:["rag","bogus"]}))
eq("unknown sources never leave the page",unknown.sources,["db:Notes","db:NoteTargets"])
eq("unknown profiles never leave the page",unknown.profiles,["rag"])
let value=form()
A.aifToggleSource(value,"db:Notes",false,CATALOG)
eq("unchecking a parent drops its children",value.sources,["db:Commands","db:CommandsNotes"])
A.aifToggleSource(value,"db:NoteTargets",true,CATALOG)
eq("a child without its parent is ignored",value.sources,["db:Commands","db:CommandsNotes"])
A.aifToggleSource(value,"db:Notes",true,CATALOG)
eq("checking a parent adds its children",value.sources,["db:Notes","db:NoteTargets","db:Commands","db:CommandsNotes"])
A.aifToggleSource(value,"db:NotesHistory",true,CATALOG)
check("a review source needs the opt in",!value.sources.includes("db:NotesHistory"))
A.aifSetIncludeReview(value,true,CATALOG)
A.aifToggleSource(value,"db:NotesHistory",true,CATALOG)
check("a review source is added after the opt in",value.sources.includes("db:NotesHistory"))
A.aifSetIncludeReview(value,false,CATALOG)
check("turning the opt in off drops review sources",!value.sources.includes("db:NotesHistory"))
value=form();value.sources=[]
A.aifSelectEligible(value,CATALOG)
eq("select eligible adds eligible sources and children only",value.sources,["db:Notes","db:NoteTargets","db:Commands","db:CommandsNotes","db:FindingLibrary","db:CveRecords","db:CveKev"])
value=form()
A.aifApplyPurpose(value,"pentester",CATALOG)
eq("purpose picks profiles",value.profiles,["tool","methodology","vulnerability","evidence","reporting"])
A.aifToggleProfile(value,"rag",true)
eq("changing profiles makes the purpose custom",value.purpose,"custom")
A.aifToggleProfile(value,"complete",true)
eq("complete is exclusive",value.profiles,["complete"])
A.aifToggleProfile(value,"rag",true)
eq("another profile replaces complete",value.profiles,["rag"])
eq("rag alone is the assistant purpose",value.purpose,"assistant")
eq("purpose for no match",A.aifPurposeFor(["rag","sft"]),"custom")
eq("complete expands",A.aifExpandProfiles(["complete"],CATALOG),["rag","sft","cpt","dpo","tool","evidence","methodology","vulnerability","reporting","evaluation"])
scenarios.forEach(([name,source])=>{
const sent=payload(source)
const back=payload(A.aifFormFromSettings(sent,CATALOG))
eq("saved settings round trip: "+name,back,sent)
})
const listFormats=A.aifFormFromSettings({profiles:["complete"],sources:["db:Notes"],options:{optional_formats:["parquet","yaml"]}},CATALOG)
eq("a list of optional formats spreads per profile",listFormats.optional_formats,{cpt:["parquet"],methodology:["yaml"],vulnerability:["parquet"]})
check("a saved folder is never restored",A.aifFormFromSettings({output:{mode:"zip",folder:"/elsewhere"}},CATALOG).output.folder==="")
const fields=(problems)=>problems.map((item)=>item.field)
value=form();value.profiles=[];value.sources=[]
eq("missing profiles and sources",fields(A.aifCheckForm(value,CATALOG,{})),["profiles","sources"])
value=form();value.dataset_version="1.0";value.dataset_key=" bad key "
eq("bad version and scope",fields(A.aifCheckForm(value,CATALOG,{})),["dataset","scope"])
value=form();value.split.train="70"
eq("ratios must add up",A.aifCheckForm(value,CATALOG,{}).map((item)=>item.message),["Train, validation and test must add up to 100%."])
value=form();value.split.test="";value.split.seed="x"
eq("empty ratio and bad seed",fields(A.aifCheckForm(value,CATALOG,{})),["split","split"])
value=form();value.chunk.tokens="10"
eq("chunk size range",fields(A.aifCheckForm(value,CATALOG,{})),["chunk"])
value=form();value.chunk.overlap="500"
eq("overlap at most half",A.aifCheckForm(value,CATALOG,{}).map((item)=>item.message),["Chunk overlap must be between 0 and half the chunk size."])
value=form();A.aifApplyPurpose(value,"pentester",CATALOG);value.chunk.tokens="10"
eq("chunking is only checked for rag",A.aifCheckForm(value,CATALOG,{}),[])
value=form();value.cve.scope="selected"
eq("selected scope needs ids",A.aifCheckForm(value,CATALOG,{}).map((item)=>item.message),["Choose at least one CVE for the selected CVE scope."])
value.cve.ids="CVE-1"
eq("ids need the CVE form",A.aifCheckForm(value,CATALOG,{}).map((item)=>item.message),["Selected CVEs look like CVE-2024-1234."])
value=form();value.cve.from="2024-05-01";value.cve.to="2024-01-01"
eq("date order",A.aifCheckForm(value,CATALOG,{}).map((item)=>item.message),["The CVE date range starts after it ends."])
value=form();value.evidence_max_chars="10";value.limits.max_memory_mb="4"
eq("evidence and limit bounds",fields(A.aifCheckForm(value,CATALOG,{})),["evidence","limits"])
value=form()
eq("start needs a folder",A.aifCheckForm(value,CATALOG,{start:true}).map((item)=>item.field),["output"])
value.output.folder="/out";value.output.mode="encrypted"
eq("encrypted needs a password",A.aifCheckForm(value,CATALOG,{start:true}).map((item)=>item.message),["Set a password for the encrypted package."])
eq("short password",A.aifCheckForm(value,CATALOG,{start:true,password:"short",confirm:"short"}).map((item)=>item.message),["The export password must be at least 8 characters."])
eq("password mismatch",A.aifCheckForm(value,CATALOG,{start:true,password:"long enough",confirm:"long enougH"}).map((item)=>item.message),["The two passwords do not match."])
eq("matching password",A.aifCheckForm(value,CATALOG,{start:true,password:"long enough",confirm:"long enough"}),[])
value.output.mode="zip"
eq("pin when encryption at rest",A.aifCheckForm(value,CATALOG,{start:true,needsPin:true}).map((item)=>item.field),["pin"])
eq("pin given",A.aifCheckForm(value,CATALOG,{start:true,needsPin:true,pin:"1234"}),[])
const serverMessages={"Choose at least one source to export.":"sources","Choose at least one export profile.":"profiles","AI Futures never reads db:TargetLoot: Collected credentials.":"sources","db:NoteTargets is read with db:Notes, so select that source too.":"sources","db:NotesHistory needs explicit selection and review. Turn on review sources to use it.":"sources","The rag profile is not installed.":"profiles","No selected source feeds the RAG knowledge profile.":"profiles","Command cards inside notes are exported only when Commands is selected too.":"sources","parquet output needs an optional package that is not installed, so it is skipped.":"formats","The RAG knowledge profile has no optional format parquet.":"formats","The alpaca layout does not belong to the cpt profile.":"formats","Encryption at rest is on, so a readable package needs your LOYA password.":"pin","Wrong password. The unencrypted export was not written.":"pin","The export password must be at least 8 characters.":"password","Choose the folder the dataset package is written to.":"output","The output folder does not exist. Choose it again.":"output","Choose an output folder outside the LOYA data folder.":"output","Choose the output folder for the dataset package again.":"output","Choose a folder, a ZIP file or an encrypted package.":"output","A dataset key is 1 to 128 letters, digits, dots, dashes, colons or underscores.":"scope","Choose at least one CVE for the selected CVE scope.":"cve","Selected CVEs look like CVE-2024-1234.":"cve","cve_published_from must be a date like 2024-01-31.":"cve","The CVE date range starts after it ends.":"cve","Unknown licenses: x":"licenses","The evidence text limit must be between 200 and 1000000.":"evidence","The split seed must be a whole number.":"split","Split ratios are three numbers of zero or more for train, validation and test that add up to 1.":"split","Chunk size must be between 64 and 32768 estimated tokens.":"chunk","Chunk overlap must be between 0 and half the chunk size.":"chunk","Choose heading, token or none for RAG chunking.":"chunk","max_rows must be between 1 and 3000000.":"limits","Unknown export limits: x":"limits","The minimum CPT text length must be between 0 and 100000.":"training","Choose markdown or plain text for the CPT corpus.":"training","A dataset version looks like 1.0.0.":"dataset","A base version looks like 1.0.0.":"dataset","Unknown export settings: purpose":"general","LOYA is locked. Unlock it to continue.":"general"}
Object.keys(serverMessages).forEach((message)=>eq("message goes next to its field: "+message,A.aifFieldFor(message),serverMessages[message]))
const merged=A.aifMergeProblems([{field:"sources",message:"Choose at least one source to export."}],["Choose at least one source to export.","Unknown export settings: x"],["No selected source feeds the RAG knowledge profile.","Encryption at rest is on, so a readable package needs your LOYA password."])
eq("server and client problems merge without repeats",merged.errors.map((item)=>item.field),["sources","general"])
eq("warnings keep their fields",merged.warnings.map((item)=>item.field),["profiles","pin"])
const grouped=A.aifProblemsByField(merged)
check("grouped by field",grouped.sources.errors.length===1&&grouped.profiles.warnings.length===1&&grouped.general.errors.length===1)
eq("first invalid field follows the page order",A.aifFirstInvalidField(merged),"sources")
eq("validation line",[A.aifValidationLine(merged),A.aifValidationLine({errors:[],warnings:[{field:"pin",message:"x"}]}),A.aifValidationLine({errors:[],warnings:[]})],["2 settings need a fix before export.","Ready to export, with 1 note.","Settings look good."])
check("validation list is escaped",!/<img/.test(A.aifValidationHtml({errors:[{field:"sources",message:XSS}],warnings:[]})))
eq("pin follows encryption at rest and mode",[A.aifNeedsPin(form(),CATALOG,null),A.aifNeedsPin(form(),Object.assign({},CATALOG,{encryption_at_rest:true}),null),A.aifNeedsPin(Object.assign(form(),{output:{mode:"encrypted",folder:""}}),Object.assign({},CATALOG,{encryption_at_rest:true}),{needs_pin:true}),A.aifNeedsPin(form(),CATALOG,{needs_pin:true})],[false,true,false,true])
eq("only S35 bridge methods are called",Array.from(new Set((SRC.match(/aifCall\("([a-z_]+)"/g)||[]).map((match)=>match.slice(9,-1)))).sort(),A.AIF_BRIDGE_METHODS.slice().sort())
eq("bridge calls go through one place",(SRC.match(/bridgeCall\(/g)||[]).length,1)
eq("the methods match the S35 contract",A.AIF_BRIDGE_METHODS,["catalog","validate","preview","review_queue","decide","approve_source","review_counts","forget_reviews","pick_output_folder","start","poll","cancel","pick_package","validate_package"])
const startSource=SRC.slice(SRC.indexOf("function aifDoStart"),SRC.indexOf("function aifStopPolling"))
check("secrets are cleared before the start call",startSource.indexOf("aifClearSecrets()")>0&&startSource.indexOf("aifClearSecrets()")<startSource.indexOf("aifInvoke(spec)"))
check("secrets are never logged or stored",!/console\.|localStorage|sessionStorage/.test(SRC))
check("no inline styles in rendered markup",!/style=|\.style\./.test(SRC))
async function bridgeFlow(){
const state={folder:"C:/datasets/out",needsPin:false}
const fake=makeFakeBridge(state)
const current=form()
const catalog=await fake.invoke(A.aifCatalogCall())
check("catalog through bridgeCall",catalog===CATALOG)
const checked=await fake.invoke(A.aifValidateCall(current,CATALOG))
check("validate is accepted",checked.valid===true&&checked.package_name==="loya-dataset-v1.0.0")
await fake.invoke(A.aifPreviewCall(current,CATALOG,"35"))
await fake.invoke(A.aifPreviewCall(current,CATALOG,"999"))
await fake.invoke(A.aifReviewQueueCall(current,CATALOG,"approved",50,50))
await fake.invoke(A.aifReviewQueueCall(current,CATALOG,"weird",0))
await fake.invoke(A.aifDecideCall(current,CATALOG,["rec-1","rec-1","rec-2"],"approved"))
await fake.invoke(A.aifApproveSourceCall(current,CATALOG,"db:Notes"))
await fake.invoke(A.aifReviewCountsCall(current))
await fake.invoke(A.aifForgetCall(current))
const picked=await fake.invoke(A.aifPickFolderCall())
current.output.folder=picked.path
await fake.invoke(A.aifStartCall(current,CATALOG,{pin:"1234",password:"ignored password",needsPin:false}))
current.output.mode="encrypted"
await fake.invoke(A.aifStartCall(current,CATALOG,{pin:"1234",password:"long password",needsPin:true}))
current.output.mode="folder"
await fake.invoke(A.aifStartCall(current,CATALOG,{pin:"1234",needsPin:true}))
await fake.invoke(A.aifPollCall("aif-1"))
await fake.invoke(A.aifPollCall(null))
await fake.invoke(A.aifCancelCall("aif-1"))
await fake.invoke(A.aifPickPackageCall("zip"))
await fake.invoke(A.aifPickPackageCall("anything"))
await fake.invoke(A.aifValidatePackageCall("/tmp/pkg"))
const byName=(name)=>fake.calls.filter((call)=>call.name===name)
eq("preview sample sizes",byName("preview").map((call)=>call.args[1]),[35,20])
eq("review queue arguments",byName("review_queue").map((call)=>call.args.slice(1)),[[50,50,"approved"],[50,0,"pending"]])
eq("decide arguments",byName("decide")[0].args.slice(1),[["rec-1","rec-2"],"approved"])
eq("approve source arguments",byName("approve_source")[0].args[1],"db:Notes")
eq("review counts and forget use the review scope",[byName("review_counts")[0].args,byName("forget_reviews")[0].args],[["adhoc"],["adhoc"]])
const starts=byName("start")
eq("start sends the picked folder",starts[0].args[0].output,{mode:"folder",folder:"C:/datasets/out"})
eq("readable start without pin need sends no secrets",starts[0].args.slice(1),[null,null])
eq("encrypted start sends only the password",starts[1].args.slice(1),[null,"long password"])
eq("readable start with encryption at rest sends only the pin",starts[2].args.slice(1),["1234",null])
eq("poll with and without a job id",byName("poll").map((call)=>call.args),[["aif-1"],[]])
eq("cancel argument",byName("cancel")[0].args,["aif-1"])
eq("package kinds",byName("pick_package").map((call)=>call.args[0]),["zip","folder"])
eq("validate package argument",byName("validate_package")[0].args,["/tmp/pkg"])
const settingsCalls=fake.calls.filter((call)=>["validate","preview","review_queue","decide","approve_source","start"].includes(call.name))
check("every settings object only uses contract keys",settingsCalls.every((call)=>Object.keys(call.args[0]).every((key)=>TOP_KEYS.includes(key))))
let refused=null
try{await fake.invoke({method:"aiFutures.validate",args:[Object.assign({},base,{purpose:"assistant"})]})}catch(error){refused=error}
check("the fake bridge refuses unknown keys like S35",refused&&/Unknown export settings: purpose/.test(refused.message))
let wrongFolder=null
current.output.folder="C:/elsewhere"
try{await fake.invoke(A.aifStartCall(current,CATALOG,{}))}catch(error){wrongFolder=error}
check("a folder that was not picked is refused",wrongFolder&&/output folder/.test(wrongFolder.message))
}
const purposes=A.aifPurposeListHtml("assistant")
eq("one radio per purpose",(purposes.match(/type="radio" name="aifPurpose"/g)||[]).length,A.AIF_PURPOSES.length)
check("selected purpose is checked",/data-aif-purpose="assistant" aria-describedby="aifPurposeHint0" checked/.test(purposes))
const profilesHtml=A.aifProfileListHtml(CATALOG)
check("profiles are labelled checkboxes",(profilesHtml.match(/<label class="aif-choice"><input type="checkbox" data-aif-list="profiles"/g)||[]).length===CATALOG.profiles.length)
check("profiles say when answers are needed",/Needs expected answers/.test(profilesHtml))
const eligibleHtml=A.aifSourceListHtml(CATALOG,"eligible")
const reviewHtml=A.aifSourceListHtml(CATALOG,"review")
check("eligible list has eligible sources only",eligibleHtml.includes('value="db:Notes"')&&!eligibleHtml.includes('value="db:NotesHistory"'))
check("review list has review sources and children",reviewHtml.includes('value="db:Playbooks"')&&reviewHtml.includes('data-aif-parent="db:Playbooks"'))
check("sources show their reason and license",eligibleHtml.includes("Notes are the user&#39;s own knowledge.")&&eligibleHtml.includes("Content written in this LOYA install"))
const excludedHtml=A.aifExcludedHtml(CATALOG.excluded)
check("excluded sources list their reasons",excludedHtml.includes("db:TargetLoot")&&excludedHtml.includes("Collected credentials and hashes."))
const formatsHtml=A.aifFormatListHtml(CATALOG)
check("unavailable formats are disabled with the missing package",/data-aif-format="cpt:parquet" aria-describedby="aifFormat0Hint" disabled/.test(formatsHtml)&&formatsHtml.includes("pyarrow"))
check("available formats are enabled",/data-aif-format="methodology:yaml" aria-describedby="aifFormat1Hint">/.test(formatsHtml))
check("complete has no own format boxes",!formatsHtml.includes('data-aif-profile="complete"'))
check("frameworks are listed per profile",A.aifFrameworkListHtml(CATALOG).includes('data-aif-framework="sft:alpaca"'))
const hostile=JSON.parse(JSON.stringify(CATALOG))
hostile.sources[0].reason=XSS;hostile.sources[0].record_types=[XSS];hostile.licenses[0].name=XSS;hostile.profiles[0].label=XSS;hostile.excluded[0].reason=XSS;hostile.profiles[2].frameworks[0].label=XSS
const noRaw=(name,html)=>check(name,!/<img|<script/i.test(html),html.slice(0,160))
noRaw("source list escapes",A.aifSourceListHtml(hostile,"eligible"))
noRaw("profile list escapes",A.aifProfileListHtml(hostile))
noRaw("excluded list escapes",A.aifExcludedHtml(hostile.excluded))
noRaw("license list escapes",A.aifLicenseListHtml(hostile))
noRaw("framework list escapes",A.aifFrameworkListHtml(hostile))
const preview={sampled:2,truncated:true,decisions:{accept:1,quarantine:1},statuses:{pending:1,quarantined:1},reasons:{secret_detected:1},estimates:{"db:Notes":4,"db:Commands":null},records:[{id:"a",record_type:"note",source_key:"db:Notes",review_status:"pending",decision:"accept",reasons:[],title:XSS,excerpt:XSS},{id:"b",record_type:"note",source_key:"db:Notes",review_status:"quarantined",decision:"quarantine",reasons:["secret_detected"]}]}
const summary=A.aifPreviewSummaryHtml(preview)
check("preview summary counts",summary.includes("Accepted: 1")&&summary.includes("Quarantined: 1")&&summary.includes("secret detected: 1")&&summary.includes("Unknown")&&summary.includes("stopped early"))
const recordsHtml=A.aifPreviewRecordsHtml(preview.records)
noRaw("preview records escape",recordsHtml)
check("held back records show no text",recordsHtml.includes("Hidden because the record was not accepted."))
const queueHtml=A.aifReviewListHtml([{id:"a",record_type:"note",source_key:"db:Notes",review_status:"approved",decision:"accept",title:XSS,excerpt:"x",stale:true},{id:"b",record_type:"command",source_key:"db:Commands",review_status:"pending",decision:"accept",title:"",excerpt:""}],new Set(["a"]))
noRaw("review queue escapes",queueHtml)
check("every review checkbox is labelled",(queueHtml.match(/data-aif-review="[^"]+" aria-label="Select [^"]+"/g)||[]).length===2)
check("select all is labelled and unchecked",/id="aifReviewAll" aria-label="Select every record on this page">/.test(queueHtml))
check("stale approvals are marked",queueHtml.includes("Changed since approval"))
check("empty queue says so",/Nothing to show here/.test(A.aifReviewListHtml([],new Set())))
eq("queue lines",[A.aifQueueLine({total:0,status:"pending"}),A.aifQueueLine({total:1,status:"approved"}),A.aifQueueLine({total:3,status:"all",truncated:true})],["No records waiting for review.","1 record approved.","3 records in the queue. The queue stopped early, so load it again after deciding these."])
eq("paging",[A.aifPageInfo({total:120,offset:50}).text,A.aifPageInfo({total:120,offset:50}).hasNext,A.aifPageInfo({total:0,offset:0}).hasPrevious],["Page 2 of 3",true,false])
eq("decide line",A.aifDecideLine({updated:2,missing:["x"],refused:1},"rejected"),"2 records rejected. 1 could not be found any more. 1 could not be changed because they were quarantined or excluded.")
eq("counts line",A.aifCountsLine({approved:3,rejected:1,quarantined:0},"adhoc"),"Review scope adhoc: 3 approved, 1 rejected, 0 quarantined.")
check("catalog line",/5 eligible sources, 2 sources that need review and 11 profiles/.test(A.aifCatalogLine(CATALOG)))
const running=A.aifProgressInfo({job_id:"j",state:"running",stage:"write",done:1200,total:5000,percent:87.4,message:""})
eq("progress info",[running.percent,running.active,running.text,running.announce],[87,true,"Running, Writing files, 1,200 of 5,000 records, 87%","Running, Writing files, 80%"])
eq("progress announcements change by tens only",A.aifProgressInfo({state:"running",stage:"write",percent:81}).announce,running.announce)
eq("progress clamps",[A.aifProgressInfo({percent:250}).percent,A.aifProgressInfo({percent:-3}).percent,A.aifProgressInfo({percent:"x"}).percent],[100,0,0])
eq("finished jobs announce their message",A.aifProgressInfo({state:"cancelled",percent:40,message:"The export was cancelled and its partial files were removed."}).announce,"The export was cancelled and its partial files were removed.")
const done={job_id:"j",state:"done",percent:100,message:"The dataset package is ready.",result:{name:"loya-dataset-v1.0.0",path:"C:/out/loya-dataset-v1.0.0",mode:"folder",encrypted:false,files:12,counts:{source:10,approved:7,exported:30,skipped:2,quarantined:1,duplicate:0},manifest_sha256:"ab".repeat(32),dataset_name:"LOYA dataset",dataset_version:"1.0.0",profiles:["rag"],splits:{train:24,validation:3,test:3},token_estimates:9000,issues:2,review:{pending:2,rejected:0},validation:{valid:false,exit_code:1,checked_files:12,checked_rows:30,problems:1,warnings:0,issues:[{category:"schema",code:"bad_row",path:"knowledge/x.jsonl",line:3,message:XSS}]}}}
const resultHtml=A.aifResultHtml(done)
noRaw("result escapes validator messages",resultHtml)
check("result shows the counts",["Read","Approved","Exported rows","Skipped","Quarantined","Duplicates"].every((label)=>resultHtml.includes(label))&&resultHtml.includes("<td>30</td>"))
check("result shows splits and tokens",resultHtml.includes("train 24, validation 3, test 3")&&resultHtml.includes("9,000"))
check("result shows the validator outcome",resultHtml.includes("Validator outcome")&&resultHtml.includes("did not pass the check")&&resultHtml.includes("bad_row"))
check("result explains left out records",resultHtml.includes("2 records still wait for review"))
check("readable result can be checked again",resultHtml.includes('id="aifResultCheckBtn"'))
const encrypted=JSON.parse(JSON.stringify(done));encrypted.result.encrypted=true;encrypted.result.mode="encrypted";encrypted.result.validation=null
const encryptedHtml=A.aifResultHtml(encrypted)
check("encrypted result explains the check",encryptedHtml.includes("Encrypted packages are not checked here")&&!encryptedHtml.includes("aifResultCheckBtn"))
check("failed result shows the message",A.aifResultHtml({state:"failed",message:"The export failed (OSError). Its partial files were removed."}).includes("aif-result-head error"))
check("locked result",A.aifResultHtml({state:"locked",message:"LOYA was locked"}).includes("Stopped by the app lock"))
const report=A.aifPackageReportHtml({valid:true,exit_code:0,checked_files:3,checked_rows:9,problems:0,warnings:0,issues:[]},"pkg")
check("package report passes",report.includes("pkg passed the check.")&&report.includes("A valid schema does not mean the content is technically correct."))
const ids=(FRAGMENT.match(/\sid="([^"]+)"/g)||[]).map((match)=>match.slice(5,-1))
eq("fragment ids are unique",ids.filter((id,index)=>ids.indexOf(id)!==index),[])
check("fragment has no inline style or script",!/style=|<style|<script|on[a-z]+="/i.test(FRAGMENT))
check("fragment uses only local icons",!/https?:|\/\//.test(FRAGMENT.replace(/<!--[\s\S]*?-->/g,"")))
const controls=FRAGMENT.match(/<(input|select|textarea)\b[^>]*>/g)||[]
const unlabelled=controls.filter((tag)=>{const id=(tag.match(/\sid="([^"]+)"/)||[])[1];if(/aria-label=/.test(tag))return false;if(id&&FRAGMENT.includes('for="'+id+'"'))return false;const at=FRAGMENT.indexOf(tag);const before=FRAGMENT.slice(0,at);return before.lastIndexOf("<label")<=before.lastIndexOf("</label>")})
eq("every control has a label",unlabelled,[])
check("buttons are typed",(FRAGMENT.match(/<button\b/g)||[]).length===(FRAGMENT.match(/<button type="button"/g)||[]).length)
check("no positive tabindex",!/tabindex="[1-9]/.test(FRAGMENT))
check("progress is a labelled progress element",/<label class="aif-label" for="aifProgress"/.test(FRAGMENT)&&/<progress class="aif-progress" id="aifProgress" max="100"/.test(FRAGMENT))
check("progress has a polite live region",/id="aifProgressAnnounce" role="status" aria-live="polite"/.test(FRAGMENT))
;["aifCatalogStatus","aifPreviewStatus","aifReviewStatus","aifValidateStatus","aifPackageStatus","aifReviewCounts"].forEach((id)=>check("live status "+id,new RegExp('id="'+id+'" role="status" aria-live="polite"').test(FRAGMENT)))
check("slot for saved profiles and history",/id="aifProfilesSlot" data-aif-slot="profiles"/.test(FRAGMENT)&&FRAGMENT.includes('id="aifProfilesBody"'))
check("slot for AI drafting",/id="aifDraftingSlot" data-aif-slot="drafting"/.test(FRAGMENT)&&FRAGMENT.includes('id="aifDraftingBody"'))
check("advanced settings are expandable",/<details class="aif-details aif-advanced" id="aifAdvanced">/.test(FRAGMENT))
check("output modes say ZIP is not encrypted",/A ZIP is not encrypted/.test(FRAGMENT)&&/\.loyaai/.test(FRAGMENT))
const order=["aifPurposeBox","aifSourceBox","aifAdvancedBox","aifReviewBox","aifDraftingSlot","aifExportBox","aifPackageBox"].map((id)=>FRAGMENT.indexOf('id="'+id+'"'))
check("sections follow the journey",order.every((at,index)=>at>0&&(index===0||at>order[index-1])),JSON.stringify(order))
const fieldPaths=(FRAGMENT.match(/data-aif-field="([^"]+)"/g)||[]).map((match)=>match.slice(16,-1))
const defaults=form()
eq("every bound field exists in the form",fieldPaths.filter((pathValue)=>A.aifGetField(defaults,pathValue)===undefined),[])
const messages=(FRAGMENT.match(/data-aif-msg="([^"]+)"/g)||[]).map((match)=>match.slice(14,-1))
eq("every field has a message slot",A.AIF_FIELDS.filter((field)=>field!=="general"&&!messages.includes(field)),[])
const scriptIds=Array.from(new Set((SRC.match(/aif(?:El|SetText|SetHtml|Show|SetBusy)\("([A-Za-z]+)"/g)||[]).map((match)=>match.slice(match.indexOf('"')+1,-1))))
const renderedIds=["aifReviewAll"]
eq("every id the script uses exists",scriptIds.filter((id)=>!ids.includes(id)&&!renderedIds.includes(id)),[])
const ieStart=SETTINGS_HTML.indexOf('data-tab-panel="importexport"')
const ieEnd=SETTINGS_HTML.indexOf('data-tab-panel=',ieStart+10)
const iePanel=SETTINGS_HTML.slice(ieStart,ieEnd)
check("the sub-tab is named exactly AI Futures",/<button type="button" class="set-subtab" role="tab" id="setIeTabAiFutures" aria-selected="false" aria-controls="setIePanelAiFutures" tabindex="-1" data-ie-tab="aifutures">AI Futures<\/button>/.test(iePanel))
check("the work data tab stays first and active",iePanel.indexOf('data-ie-tab="work"')<iePanel.indexOf('data-ie-tab="aifutures"')&&/class="set-subtab active"[^>]*data-ie-tab="work"/.test(iePanel))
check("the sub-tabs are a tablist",/<div class="set-subtabs" role="tablist" aria-label="Import and export">/.test(iePanel))
check("the panel holds the AI Futures root",/<div class="set-subpanel" id="setIePanelAiFutures" data-ie-panel="aifutures" role="tabpanel" aria-labelledby="setIeTabAiFutures"><div class="aif-root" id="setAiFuturesRoot"><\/div><\/div>/.test(iePanel))
check("the existing import and export controls stay in the work panel",iePanel.indexOf('id="setIePanelWork"')<iePanel.indexOf('id="setIeOpenExportBtn"')&&iePanel.indexOf('id="setIeRptDefaults"')<iePanel.indexOf('id="setIePanelAiFutures"'))
const mainIndex=(name)=>MAIN_HTML.indexOf(name)
check("main window loads the stylesheet",mainIndex('<link rel="stylesheet" href="../css/ai-futures.css">')>0)
check("main window loads the script before settings and app",mainIndex('<script src="../js/components/ai-futures.js"></script>')>0&&mainIndex('<script src="../js/components/ai-futures.js"></script>')<mainIndex('<script src="../js/pages/settings.js"></script>')&&mainIndex('<script src="../js/pages/settings.js"></script>')<mainIndex('<script src="../js/app.js"></script>'))
function settingsFunction(name){
const start=SETTINGS_JS.indexOf("\nfunction "+name+"(")
if(start<0)throw new Error("missing "+name)
const end=SETTINGS_JS.indexOf("\nfunction ",start+1)
return SETTINGS_JS.slice(start,end<0?undefined:end)
}
function fakeElement(dataset){
const classes=new Set(dataset.active?["active"]:[])
const attributes={}
return {dataset,focused:false,classList:{toggle(name,on){if(on)classes.add(name);else classes.delete(name)},contains(name){return classes.has(name)}},setAttribute(name,value){attributes[name]=value},getAttribute(name){return attributes[name]},focus(){this.focused=true}}
}
const tabs=[fakeElement({ieTab:"work",active:true}),fakeElement({ieTab:"aifutures"})]
const panels=[fakeElement({iePanel:"work",active:true}),fakeElement({iePanel:"aifutures"})]
const mounted=[]
const environment={setState:{ieTab:"work"},document:{querySelectorAll:(selector)=>selector.includes("data-ie-tab")?tabs:selector.includes("data-ie-panel")?panels:[],getElementById:(id)=>({id,setTagTableBody:true})},aifMount:(root)=>{mounted.push(root.id);return Promise.resolve()},cveMountSettings:undefined,setRefreshTags:()=>Promise.resolve(),setRefreshRb:()=>Promise.resolve(),setRefreshRbRetention:()=>{},setRefreshArchive:()=>{},setRefreshBackups:()=>Promise.resolve(),setRefreshBackupPassword:()=>Promise.resolve(),setLoadUpdate:()=>{}}
const names=Object.keys(environment)
const nav=new Function(...names,settingsFunction("setSwitchIeTab")+settingsFunction("setSubtabKeyIndex")+settingsFunction("setOnIeSubtabKey")+settingsFunction("setRefreshTabData")+";return {setSwitchIeTab,setSubtabKeyIndex,setOnIeSubtabKey,setRefreshTabData}")(...names.map((name)=>environment[name]))
nav.setSwitchIeTab("aifutures")
check("switching selects the AI Futures tab",tabs[1].classList.contains("active")&&tabs[1].getAttribute("aria-selected")==="true"&&tabs[1].getAttribute("tabindex")==="0"&&!tabs[0].classList.contains("active")&&tabs[0].getAttribute("tabindex")==="-1")
check("switching shows the AI Futures panel",panels[1].classList.contains("active")&&!panels[0].classList.contains("active"))
eq("the state remembers the sub-tab",environment.setState.ieTab,"aifutures")
nav.setRefreshTabData("importexport")
eq("showing the tab mounts AI Futures",mounted,["setAiFuturesRoot"])
nav.setSwitchIeTab("anything")
eq("unknown sub-tabs fall back to work data",environment.setState.ieTab,"work")
nav.setRefreshTabData("importexport")
eq("the work tab mounts nothing",mounted.length,1)
eq("arrow keys move between tabs",[nav.setSubtabKeyIndex("ArrowRight",0,2),nav.setSubtabKeyIndex("ArrowRight",1,2),nav.setSubtabKeyIndex("ArrowLeft",0,2),nav.setSubtabKeyIndex("Home",1,2),nav.setSubtabKeyIndex("End",0,2),nav.setSubtabKeyIndex("Enter",0,2),nav.setSubtabKeyIndex("ArrowRight",0,0)],[1,0,1,0,1,-1,-1])
let prevented=false
nav.setOnIeSubtabKey({key:"ArrowRight",currentTarget:tabs[0],preventDefault(){prevented=true}})
check("the arrow key switches, focuses and mounts",prevented&&tabs[1].focused&&environment.setState.ieTab==="aifutures"&&mounted.length===2)
prevented=false
nav.setOnIeSubtabKey({key:"a",currentTarget:tabs[1],preventDefault(){prevented=true}})
check("other keys are left alone",!prevented)
check("settings switches the sub-tab with the main tab",/if\(tab==="importexport"\)setSwitchIeTab\(sub\|\|setState\.ieTab\|\|"work"\)/.test(SETTINGS_JS))
check("settings wires click and keyboard on the sub-tabs",/\.set-subtab\[data-ie-tab\]"\)\.forEach\(\(b\)=>\{b\.addEventListener\("click"[\s\S]{0,120}b\.addEventListener\("keydown",setOnIeSubtabKey\)/.test(SETTINGS_JS))
const cssLines=CSS.split("\n").filter((line)=>line.length)
check("css has no blank lines",!/\n\n/.test(CSS)&&CSS.endsWith("\n"))
eq("each css rule is one line",cssLines.filter((line)=>!/^[^{}]+\{[^{}]*\}$/.test(line)),[])
eq("css uses theme tokens only",cssLines.filter((line)=>/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|(?<![\w-])(white|black)(?![\w-])/i.test(line)),[])
eq("viewport units follow the zoom",cssLines.filter((line)=>/(?<![\w.#-])\d*\.?\d+v[hw](?![\w-])/.test(line)&&!/\d+v[hw]\*var\(--ui-vu\)/.test(line)),[])
check("css has no remote resources",!/url\(|@import/.test(CSS))
check("focus is visible in every theme",/:focus-visible\{outline:2px solid var\(--accent-a\)/.test(CSS))
check("css styles only its own classes",cssLines.every((line)=>/^\.aif/.test(line)))
const dashFree=(name,text)=>check("no em or en dash in "+name,!/[\u2013\u2014]/.test(text))
dashFree("script",SRC);dashFree("css",CSS);dashFree("fragment",FRAGMENT)
check("no blank lines in the script",!/\n\s*\n/.test(SRC))
check("no blank lines in the fragment",!/\n\s*\n/.test(FRAGMENT))
check("no comments in the script",!/^\s*(\/\/|\/\*)/m.test(SRC))
bridgeFlow().then(()=>{
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}).catch((error)=>{console.log("FAIL: bridge flow threw "+(error&&error.stack||error));process.exit(1)})
