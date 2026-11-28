const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const A=require(path.join(ROOT,"UI","js","components","ai-futures.js"))
const D=require(path.join(ROOT,"UI","js","components","ai-futures-drafting.js"))
const SRC=read("UI","js","components","ai-futures-drafting.js")
const MAIN_SRC=read("UI","js","components","ai-futures.js")
const FRAGMENT=read("UI","pages","ai-futures-drafting.html")
const MAIN_FRAGMENT=read("UI","pages","ai-futures.html")
const MAIN_HTML=read("UI","windows","main.html")
const BRIDGE_SRC=read("UI","js","bridge.js")
const GENERATION=read("Cores","Services","ai_futures","generation.py")
const BRIDGE_PY=read("Cores","Bridge","ai_futures_api.py")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function clone(value){return JSON.parse(JSON.stringify(value))}
const XSS='"><img src=x onerror="alert(1)"><script>alert(2)</script>'
const CATALOG={sources:[{key:"db:Notes",classification:"eligible",opt_in:false,reason:"Notes.",record_types:["note"],licenses:["user-content"],children:["db:NoteTargets"]}],profiles:[{id:"sft",label:"Supervised fine tuning",installed:true,optional_formats:[],frameworks:[]}],licenses:[],defaults:{dataset_key:"adhoc",dataset_name:"LOYA dataset",dataset_version:"1.0.0",split:{seed:42,ratios:[0.8,0.1,0.1]},chunk:{tokens:800,overlap:100},limits:{max_records:500000,max_rows:300000,max_memory_mb:512},output:{mode:"folder"}},limit_bounds:{max_records:[1,5000000],max_rows:[1,3000000],max_memory_mb:[16,8192]}}
const TOP_KEYS=["dataset_key","dataset_name","dataset_version","base_version","profiles","sources","include_review","options","split","chunk","include_utilities","output","limits"]
const SETTINGS=Object.assign(A.aifSettingsPayload(A.aifApplyPurpose(A.aifDefaultForm(CATALOG),"finetune",CATALOG),CATALOG),{dataset_key:"profile-0123456789abcdef"})
const ID=(n)=>"note:"+String(n).padStart(24,"0")
const DRAFT=(n)=>"generated_example:"+String(n).padStart(24,"a")
const DIGEST="d".repeat(64)
function unknownKeys(value,allowed){return Object.keys(value||{}).filter((key)=>!allowed.includes(key)).sort()}
function strictSettings(settings){
if(!settings||typeof settings!=="object"||Array.isArray(settings))throw new Error("settings must be an object")
const top=unknownKeys(settings,TOP_KEYS);if(top.length)throw new Error("Unknown export settings: "+top.join(", "))
return settings
}
function strictDraftArgs(settings,ids,kind,perRecord){
strictSettings(settings)
if(!Array.isArray(ids)||!ids.length)throw new Error("Choose at least one approved record to draft from.")
if(ids.length>5)throw new Error("Draft from at most 5 records in one run.")
if(!ids.every((id)=>/^[a-z_]+:[0-9a-f]{24}$/.test(id)))throw new Error("Choose records by their AI Futures record ids.")
if(!["sft","dpo"].includes(kind))throw new Error("Draft question and answer pairs (sft) or preference pairs (dpo).")
if(!Number.isInteger(perRecord)||perRecord<1||perRecord>3)throw new Error("Drafts per record must be between 1 and 3.")
}
function makeFakeBridge(state){
const calls=[]
const record=(name,args)=>calls.push({name,args:clone(args)})
const api={
drafting_status(){record("drafting_status",[]);return state.status},
review_queue(settings,limit,offset,status){record("review_queue",[settings,limit,offset,status]);strictSettings(settings);if(status!=="approved")throw new Error("drafting loads approved records only");return {items:[{id:ID(1),record_type:"note",source_key:"db:Notes",review_status:"approved",decision:"accept",title:"SMB",excerpt:"Signing"},{id:DRAFT(1),record_type:"generated_example",source_key:"db:Notes",review_status:"approved",decision:"accept",title:"AI draft",excerpt:"x"}],total:2,offset,limit,truncated:false,dataset_key:settings.dataset_key}},
drafting_preview(settings,ids,kind,perRecord){record("drafting_preview",[settings,ids,kind,perRecord]);strictDraftArgs(settings,ids,kind,perRecord);return {dataset_key:settings.dataset_key,kind,kind_label:"Question and answer pairs",per_record:perRecord,records:ids.map((id,index)=>({label:"R"+(index+1),id,record_type:"note",source_key:"db:Notes",title:"SMB",chars:120})),skipped:[],system:"rules",prompt:"=== DATA ===",prompt_chars:40,redacted:0,digest:DIGEST,storage:"session",provider:"Anthropic API",model:"test-model",destination:"api.example.test",local:false,note:"The data is sent over the internet to api.example.test."}},
drafting_run(settings,ids,kind,perRecord,digest,consent){record("drafting_run",[settings,ids,kind,perRecord,digest,consent]);strictDraftArgs(settings,ids,kind,perRecord);if(!/^[0-9a-f]{64}$/.test(digest))throw new Error("Review what will be sent first (Show what will be sent).");if(consent!==true)throw new Error("Drafting needs your consent for this run. Review what will be sent and agree to it first.");if(digest!==DIGEST)throw new Error("The data changed since you reviewed it.");return {dataset_key:settings.dataset_key,kind,created:1,rejected:{unknown_field:1},skipped:[],drafts:[{id:DRAFT(2),kind,parent_id:ids[0],source_key:"db:Notes",review_status:"pending"}],storage:"session"}},
drafting_list(settings){record("drafting_list",[settings]);strictSettings(settings);return {items:[],total:0,dataset_key:settings.dataset_key,storage:"session"}},
drafting_discard(datasetKey,ids){record("drafting_discard",[datasetKey,ids]);if(typeof datasetKey!=="string")throw new Error("dataset key");if(ids!==null&&!Array.isArray(ids))throw new Error("ids");return {discarded:ids?ids.length:0,dataset_key:datasetKey}},
decide(settings,ids,decision){record("decide",[settings,ids,decision]);strictSettings(settings);if(!["approved","rejected","pending"].includes(decision))throw new Error("bad decision");return {updated:ids.length,missing:[],refused:0,truncated:false}},
}
const fakeWindow={pywebview:{api:{aiFutures:api}},addEventListener(){}}
const bridgeCall=new Function("window",BRIDGE_SRC+";return bridgeCall")(fakeWindow)
return {calls,invoke:(spec)=>bridgeCall(spec.method,spec.args)}
}
const request=D.aifdRequest(SETTINGS,[ID(1),ID(1),ID(2),ID(3),ID(4),ID(5),ID(6),"",null],"dpo","3",{record_limit:5,per_record_limit:3})
eq("the request keeps five unique records",request.ids,[ID(1),ID(2),ID(3),ID(4),ID(5)])
eq("the request kind and count",[request.kind,request.perRecord],["dpo",3])
eq("unknown kinds fall back to question and answer pairs",[D.aifdKind("chat"),D.aifdKind("dpo")],["sft","dpo"])
eq("drafts per record stay in range",[D.aifdPerRecord("0"),D.aifdPerRecord("4"),D.aifdPerRecord("x"),D.aifdPerRecord(" 1 "),D.aifdPerRecord("3",2)],[2,2,2,1,2])
eq("the preview payload",D.aifdPreviewCall(request),{method:"aiFutures.drafting_preview",args:[SETTINGS,[ID(1),ID(2),ID(3),ID(4),ID(5)],"dpo",3]})
eq("the run payload carries the digest and an explicit consent",D.aifdRunCall(request,DIGEST,true).args.slice(1),[[ID(1),ID(2),ID(3),ID(4),ID(5)],"dpo",3,DIGEST,true])
eq("only a real true is consent",[D.aifdRunCall(request,DIGEST,"yes").args[5],D.aifdRunCall(request,DIGEST,1).args[5],D.aifdRunCall(request,DIGEST).args[5]],[false,false,false])
eq("the list payload",D.aifdListCall(SETTINGS).args,[SETTINGS])
eq("discard payloads",[D.aifdDiscardCall("profile-0123456789abcdef",[DRAFT(1),DRAFT(1)]).args,D.aifdDiscardCall("",[]).args],[["profile-0123456789abcdef",[DRAFT(1)]],["adhoc",null]])
eq("decide payloads",[D.aifdDecideCall(SETTINGS,[DRAFT(1)],"approved").args.slice(1),D.aifdDecideCall(SETTINGS,[DRAFT(1)],"bogus").args[2]],[[[DRAFT(1)],"approved"],"pending"])
eq("approved records come from the review queue",D.aifdApprovedCall(SETTINGS,-3).args.slice(1),[50,0,"approved"])
check("the request copies the settings",(()=>{const copy=D.aifdRequest(SETTINGS,[ID(1)],"sft",2);copy.settings.dataset_key="changed";return SETTINGS.dataset_key==="profile-0123456789abcdef"})())
eq("only drafting and review methods are called",Array.from(new Set((SRC.match(/aifdCall\("([a-z_]+)"/g)||[]).map((match)=>match.slice(10,-1)))).sort(),D.AIFD_BRIDGE_METHODS.slice().sort())
eq("bridge calls go through one place",(SRC.match(/bridgeCall\(/g)||[]).length,1)
const pythonMethods=(BRIDGE_PY.match(/def (drafting_[a-z_]+)\(/g)||[]).map((match)=>match.slice(4,-1))
eq("the page uses every drafting bridge method",pythonMethods.sort(),D.AIFD_BRIDGE_METHODS.filter((name)=>name.startsWith("drafting_")).sort())
const codeBlock=GENERATION.slice(GENERATION.indexOf("OUTPUT_EMPTY="),GENERATION.indexOf("OUTPUT_LIMIT="))
const codes=(codeBlock.match(/="([a-z_]+)"/g)||[]).map((match)=>match.slice(2,-1))
check("the service has reason codes",codes.length>=20,String(codes.length))
eq("every reason code of the service has a readable label",codes.filter((code)=>!D.AIFD_REASON_LABELS[code]),[])
eq("no label without a reason code",Object.keys(D.AIFD_REASON_LABELS).filter((code)=>!codes.includes(code)),[])
eq("run lines",[D.aifdRunLine({created:2,rejected:{}}),D.aifdRunLine({created:0,rejected:{output_not_json:1}}),D.aifdRunLine({created:1,rejected:{unknown_field:2,too_many_drafts:1}})],["2 drafts are waiting for your review.","No draft could be used. Rejected: the reply was not JSON (1).","1 draft is waiting for your review. Rejected: a draft had fields that were not asked for (2), more drafts than asked for (1)."])
eq("status lines",[D.aifdStatusLine({available:false,reason:"The AI assistant is turned off."}),D.aifdStatusLine({available:true,provider:"Ollama",model:"llama3",local:true}),D.aifdStatusLine({available:true,provider:"Anthropic API",model:"",local:false})],["AI drafting is off: The AI assistant is turned off. Everything else in AI Futures works without it.","Ready to draft with Ollama (llama3), on this machine.","Ready to draft with Anthropic API. The provider is not on this machine."])
const noRaw=(name,html)=>check(name,!/<img|<script/i.test(html),html.slice(0,200))
const sources=[{id:ID(1),record_type:"note",review_status:"approved",decision:"accept",title:XSS,excerpt:XSS},{id:ID(2),record_type:"note",review_status:"pending",decision:"accept",title:"Waiting"},{id:DRAFT(1),record_type:"generated_example",review_status:"approved",decision:"accept",title:"Draft"},{id:ID(3),record_type:"command",review_status:"approved",decision:"accept",title:"nmap"}]
eq("only approved non draft records can be drafted from",D.aifdDraftable(sources).map((item)=>item.id),[ID(1),ID(3)])
const sourcesHtml=D.aifdSourcesHtml(sources,new Set([ID(1)]),1)
noRaw("approved records escape",sourcesHtml)
check("the limit disables further records",/data-aifd-source="note:000000000000000000000003"[^>]*disabled/.test(sourcesHtml)&&/data-aifd-source="note:000000000000000000000001"[^>]*checked/.test(sourcesHtml))
check("record checkboxes are labelled",(sourcesHtml.match(/data-aifd-source="[^"]+" aria-label="Draft from [^"]+"/g)||[]).length===2)
check("no approved records say what to do",/Approve records in the review queue/.test(D.aifdSourcesHtml([],new Set(),5)))
const preview={kind:"sft",kind_label:"Question and answer pairs",per_record:2,records:[{label:"R1",id:ID(1),record_type:"note",title:XSS,chars:120}],skipped:[{id:ID(2),reason:"record_not_approved"}],prompt_chars:900,redacted:1,provider:"Anthropic API",model:"test-model",destination:"api.example.test",local:false,note:XSS}
const consentHtml=D.aifdConsentHtml(preview)
noRaw("the consent box escapes",consentHtml)
check("the consent box names provider, destination and size",consentHtml.includes("Anthropic API (test-model)")&&consentHtml.includes("It leaves this machine and goes to api.example.test.")&&consentHtml.includes("900 characters"))
check("the consent box lists the records and what was left out",consentHtml.includes("R1: note,")&&consentHtml.includes("not approved for this dataset"))
check("the consent box reports redactions and the tool boundary",consentHtml.includes("1 more replaced with a redaction marker")&&consentHtml.includes("no tools"))
check("a local provider stays on this machine",D.aifdConsentHtml(Object.assign({},preview,{local:true,note:""})).includes("It stays on this machine."))
const drafts=[{id:DRAFT(1),kind:"sft",parent_id:ID(1),review_status:"pending",decision:"accept",reasons:["ai_draft"],fields:{question:XSS,answer:"Signing stops relay."},stale:true},{id:DRAFT(2),kind:"dpo",parent_id:ID(1),review_status:"approved",decision:"accept",fields:{prompt:"Why?",chosen:"Good",rejected:"Bad"}},{id:DRAFT(3),kind:"sft",parent_id:ID(1),review_status:"quarantined",decision:"quarantine",reasons:["residual_secret"],fields:{question:"hidden secret",answer:"x"}}]
const draftsHtml=D.aifdDraftsHtml(drafts,new Set([DRAFT(2)]))
noRaw("drafts escape",draftsHtml)
check("drafts show every field with a label",["Question","Answer","Prompt","Better answer","Worse answer"].every((label)=>draftsHtml.includes("<dt>"+label+"</dt>")))
check("held back drafts show no text",draftsHtml.includes("Hidden because the draft was not accepted: residual secret.")&&!draftsHtml.includes("hidden secret"))
check("draft status and stale marker",draftsHtml.includes("Waiting for review")&&draftsHtml.includes("Approved")&&draftsHtml.includes("Changed since approval"))
check("draft checkboxes are labelled",(draftsHtml.match(/data-aifd-draft="[^"]+" aria-label="Select the draft [^"]+"/g)||[]).length===3)
check("no drafts say so",/No drafts in this dataset/.test(D.aifdDraftsHtml([],new Set())))
eq("decide lines",[D.aifdDecideLine({updated:1},"approved"),D.aifdDecideLine({updated:2},"rejected")],["1 draft approved.","2 drafts rejected."])
async function bridgeFlow(){
const state={status:{available:true,provider:"Anthropic API",model:"test-model",local:false,record_limit:5,per_record_limit:3}}
const fake=makeFakeBridge(state)
const status=await fake.invoke(D.aifdStatusCall())
check("status comes through bridgeCall",status.available===true)
const page=await fake.invoke(D.aifdApprovedCall(SETTINGS,0))
eq("drafts are never offered as a source",D.aifdDraftable(page.items).map((item)=>item.id),[ID(1)])
const sent=D.aifdRequest(SETTINGS,[ID(1)],"sft","2",state.status)
const shown=await fake.invoke(D.aifdPreviewCall(sent))
const result=await fake.invoke(D.aifdRunCall(sent,shown.digest,true))
eq("the run result",[result.created,result.drafts[0].review_status],[1,"pending"])
await fake.invoke(D.aifdListCall(SETTINGS))
await fake.invoke(D.aifdDecideCall(SETTINGS,[DRAFT(2)],"approved"))
await fake.invoke(D.aifdDiscardCall(SETTINGS.dataset_key,[DRAFT(2)]))
const byName=(name)=>fake.calls.filter((call)=>call.name===name)
eq("preview and run send the same request",byName("drafting_preview")[0].args,byName("drafting_run")[0].args.slice(0,4))
eq("the run sends the digest and consent",byName("drafting_run")[0].args.slice(4),[DIGEST,true])
eq("decide and discard arguments",[byName("decide")[0].args.slice(1),byName("drafting_discard")[0].args],[[[DRAFT(2)],"approved"],["profile-0123456789abcdef",[DRAFT(2)]]])
const refused=async(spec,pattern,name)=>{let error=null;try{await fake.invoke(spec)}catch(caught){error=caught}check(name,!!error&&pattern.test(error.message),error&&error.message)}
await refused(D.aifdRunCall(sent,shown.digest,false),/consent/,"a run without consent is refused")
await refused(D.aifdRunCall(sent,"",true),/Review what will be sent/,"a run without a preview is refused")
await refused({method:"aiFutures.drafting_preview",args:[Object.assign({},SETTINGS,{drafts:true}),[ID(1)],"sft",2]},/Unknown export settings: drafts/,"unknown settings are refused")
await refused({method:"aiFutures.drafting_preview",args:[SETTINGS,[ID(1)],"sft","2"]},/Drafts per record/,"a count given as text is refused like the service")
}
const ids=(FRAGMENT.match(/\sid="([^"]+)"/g)||[]).map((match)=>match.slice(5,-1))
eq("fragment ids are unique",ids.filter((id,index)=>ids.indexOf(id)!==index),[])
check("fragment ids do not clash with the main page",ids.every((id)=>/^aifd/.test(id))&&ids.every((id)=>!MAIN_FRAGMENT.includes('id="'+id+'"')))
check("fragment has no inline style or script",!/style=|<style|<script|on[a-z]+="/i.test(FRAGMENT))
check("fragment uses only local icons",!/https?:|\/\//.test(FRAGMENT))
;(FRAGMENT.match(/icon-([a-z-]+)/g)||[]).forEach((match)=>check("icon exists: "+match,fs.existsSync(path.join(ROOT,"Assets","icons",match.slice(5)+".svg"))&&read("UI","css","components.css").includes("."+match+"{")))
const controls=FRAGMENT.match(/<(input|select|textarea)\b[^>]*>/g)||[]
const unlabelled=controls.filter((tag)=>{const id=(tag.match(/\sid="([^"]+)"/)||[])[1];if(/aria-label=/.test(tag))return false;if(id&&FRAGMENT.includes('for="'+id+'"'))return false;const at=FRAGMENT.indexOf(tag);const before=FRAGMENT.slice(0,at);return before.lastIndexOf("<label")<=before.lastIndexOf("</label>")})
eq("every control has a label",unlabelled,[])
check("buttons are typed",(FRAGMENT.match(/<button\b/g)||[]).length===(FRAGMENT.match(/<button type="button"/g)||[]).length)
;["aifdStatus","aifdRunStatus","aifdDraftStatus"].forEach((id)=>check("live status "+id,new RegExp('id="'+id+'" role="status" aria-live="polite"').test(FRAGMENT)))
check("the run button starts disabled",/id="aifdRunBtn" disabled/.test(FRAGMENT)&&/id="aifdPreviewBtn" disabled/.test(FRAGMENT))
check("the consent box is hidden until a preview",/class="aif-secret hidden" id="aifdConsentBox"/.test(FRAGMENT)&&/<input type="checkbox" id="aifdConsent">/.test(FRAGMENT))
check("the fragment says drafts live for the session only",/Locking or closing LOYA throws away every draft/.test(FRAGMENT))
const scriptIds=Array.from(new Set((SRC.match(/aifd(?:El|SetText|SetHtml|Show|Disable)\("([A-Za-z]+)"/g)||[]).map((match)=>match.slice(match.indexOf('"')+1,-1))))
check("the script uses the fragment ids",scriptIds.length>12,String(scriptIds.length))
eq("every id the script uses exists",scriptIds.filter((id)=>!ids.includes(id)),[])
const actions=(SRC.match(/^const AIFD_ACTIONS=\{.*\}$/m)||[""])[0].match(/[{,](aifd[A-Za-z]+):\(\)=>/g)||[]
check("every action button exists",actions.length>=9&&actions.every((match)=>ids.includes(match.slice(1,-5))),JSON.stringify(actions))
const runSource=SRC.slice(SRC.indexOf("function aifdDoRun"),SRC.indexOf("function aifdDoDecide"))
check("a run needs the ticked consent and a preview",/if\(!aifdState\.preview\|\|!aifdState\.request\|\|!consent\|\|!consent\.checked\)return/.test(runSource))
check("a run sends the request that was previewed",runSource.includes("aifdRunCall(aifdState.request,aifdState.preview.digest,true)"))
check("consent is cleared before the call, so it covers one run",runSource.indexOf("aifdClearPreview()")>0&&runSource.indexOf("aifdClearPreview()")<runSource.indexOf("aifdInvoke(spec)"))
check("changing the choice drops the preview",/el\.dataset\.aifdSource\)\{[^}]*aifdClearPreview\(\)/.test(SRC)&&/el\.id==="aifdKind"\|\|el\.id==="aifdPerRecord"\)\{aifdClearPreview\(\)/.test(SRC))
check("the clear step unticks the consent",/function aifdClearPreview\(\)\{\naifdState\.preview=null;aifdState\.request=null\nconst consent=aifdEl\("aifdConsent"\);if\(consent\)consent\.checked=false/.test(SRC))
check("the drafts follow the review scope",/addEventListener\("loya:ai-futures-scope",aifdOnScopeChange\)/.test(SRC)&&/new CustomEvent\("loya:ai-futures-scope"/.test(MAIN_SRC))
check("nothing is logged or stored in the browser",!/console\.|localStorage|sessionStorage/.test(SRC))
check("no inline styles in rendered markup",!/style=|\.style\./.test(SRC))
check("no tool or MCP call from the page",!/mcp|tool_/i.test(SRC.replace(/no tools/g,"")))
const mainIndex=(name)=>MAIN_HTML.indexOf(name)
check("main window loads the drafting script after AI Futures and before settings",mainIndex('<script src="../js/components/ai-futures-drafting.js"></script>')>mainIndex('<script src="../js/components/ai-futures.js"></script>')&&mainIndex('<script src="../js/components/ai-futures-drafting.js"></script>')<mainIndex('<script src="../js/pages/settings.js"></script>'))
eq("main window loads it once",MAIN_HTML.split('<script src="../js/components/ai-futures-drafting.js"></script>').length,2)
const dashFree=(name,text)=>check("no em or en dash in "+name,!/[\u2013\u2014]/.test(text))
dashFree("script",SRC);dashFree("fragment",FRAGMENT)
check("no blank lines in the script",!/\n\s*\n/.test(SRC))
check("no blank lines in the fragment",!/\n\s*\n/.test(FRAGMENT))
check("no comments in the script",!/^\s*(\/\/|\/\*)/m.test(SRC))
check("no carriage returns",!/\r/.test(SRC)&&!/\r/.test(FRAGMENT))
bridgeFlow().then(()=>{
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}).catch((error)=>{console.log("FAIL: bridge flow threw "+(error&&error.stack||error));process.exit(1)})
