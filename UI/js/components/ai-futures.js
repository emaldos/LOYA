const AIF_FRAGMENT_URL="../pages/ai-futures.html"
const AIF_POLL_MS=1500
const AIF_VALIDATE_DELAY_MS=500
const AIF_REVIEW_PAGE=50
const AIF_PREVIEW_DEFAULT=20
const AIF_PREVIEW_LIMIT=200
const AIF_PASSWORD_MIN=8
const AIF_SEED_MAX=2147483647
const AIF_CHUNK_MIN=64
const AIF_CHUNK_MAX=32768
const AIF_TEXT_LIMIT=4000
const AIF_DEFAULT_SOURCES=["db:Notes","db:NoteTargets","db:Commands","db:CommandsNotes"]
const AIF_SETTINGS_KEYS=["dataset_key","dataset_name","dataset_version","base_version","profiles","sources","include_review","options","split","chunk","include_utilities","output","limits"]
const AIF_BRIDGE_METHODS=["catalog","validate","preview","review_queue","decide","approve_source","review_counts","forget_reviews","pick_output_folder","start","poll","cancel","pick_package","validate_package"]
const AIF_ACTIVE_STATES=["starting","running","cancelling"]
const AIF_OUTPUT_MODES=["folder","zip","encrypted"]
const AIF_CVE_SCOPES=["all","selected","referenced"]
const AIF_CHUNK_MODES=["heading","token","none"]
const AIF_LIMIT_NAMES=["max_records","max_rows","max_memory_mb"]
const AIF_COUNT_KEYS=["source","approved","exported","skipped","quarantined","duplicate"]
const AIF_SPLITS=["train","validation","test"]
const AIF_VERSION_PATTERN=/^\d+\.\d+\.\d+$/
const AIF_DATASET_KEY_PATTERN=/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/
const AIF_CVE_PATTERN=/^CVE-\d{4}-\d{4,19}$/i
const AIF_DATE_PATTERN=/^\d{4}-\d{2}-\d{2}$/
const AIF_PURPOSES=[{id:"assistant",label:"AI assistant knowledge (RAG)",hint:"Searchable documents and chunks for retrieval augmented generation.",profiles:["rag"]},{id:"pentester",label:"AI penetration tester",hint:"Tool, methodology, vulnerability, evidence and reporting knowledge.",profiles:["tool","methodology","vulnerability","evidence","reporting"]},{id:"finetune",label:"Fine tuning",hint:"Conversations and preference pairs. A row needs a defensible expected answer.",profiles:["sft","dpo"]},{id:"pretrain",label:"Continued pretraining",hint:"A clean text corpus.",profiles:["cpt"]},{id:"evaluate",label:"Evaluation benchmark",hint:"Questions with expected answers, kept out of training.",profiles:["evaluation"]},{id:"complete",label:"Complete dataset",hint:"Every profile in one package.",profiles:["complete"]},{id:"custom",label:"Choose profiles myself",hint:"Any mix of the profiles below.",profiles:null}]
const AIF_SOURCE_LABELS={"db:Notes":"Notes","db:NoteTargets":"Note to target links, as pseudonyms","db:NotesHistory":"Note revisions","db:Commands":"Commands in notes","db:CommandsNotes":"Command library","db:CommandsHistory":"Command revisions","db:CommandsNotesHistory":"Command library revisions","db:Playbooks":"Action chains","db:PlaybookSteps":"Chain steps","db:ChainGraphs":"Chain diagrams","db:Reports":"Reports","db:ReportSections":"Report sections","db:ReportFindings":"Report findings","db:ReportTargets":"Report targets, as pseudonyms","db:ReportFindingTargets":"Finding to target links, as pseudonyms","db:FindingLibrary":"Findings library","db:ReportTemplates":"Report templates","db:ReportVersions":"Report versions","db:ReportEvidence":"Evidence","db:ReportAssets":"Evidence files","db:CveRecords":"CVE Intel records","db:CveKev":"Known exploited flags (CISA KEV)","cveindex:cve":"Offline CVE index","derived:Targets.json#services":"Target services, as pseudonyms","derived:Targes.json#services":"Target services from the old store, as pseudonyms","derived:Profiles/*/Targets.json#services":"Target services in profiles, as pseudonyms","doc:target_values.json":"Target element definitions","doc:Profiles/*/target_values.json":"Target element definitions in profiles","doc:notes_templates.json":"Note templates","doc:QuicSpace.json":"Quick Space","doc:ai_sessions/*.json":"AI chats","dir:Attachments":"Text from attachments","dir:NoteImages":"Text from note images","asset:attack/attack-enterprise.json":"MITRE ATT&CK techniques","builtin:report_templates.BUILTIN":"Built in report templates","builtin:report_templates.LIBRARY":"Built in findings library","builtin:ai_element_rules.ELEMENT_MEANINGS":"Built in element meanings","builtin:flow_demos.DEMOS":"Built in chain examples"}
const AIF_STAGE_LABELS={read:"Reading sources",classify:"Classifying records",sanitize:"Sanitizing",review:"Checking approvals",convert:"Converting",split:"Splitting",quality:"Quality checks",write:"Writing files",finalize:"Finishing the package"}
const AIF_STATE_LABELS={idle:"Idle",starting:"Starting",running:"Running",cancelling:"Cancelling",done:"Finished",cancelled:"Cancelled",locked:"Stopped by the app lock",failed:"Failed"}
const AIF_MODE_LABELS={folder:"Folder",zip:"ZIP file",encrypted:"Encrypted package"}
const AIF_DECISION_LABELS={accept:"Accepted",quarantine:"Quarantined",reject:"Rejected"}
const AIF_STATUS_LABELS={pending:"Waiting for review",approved:"Approved",rejected:"Rejected",quarantined:"Quarantined"}
const AIF_COUNT_LABELS={source:"Read",approved:"Approved",exported:"Exported rows",skipped:"Skipped",quarantined:"Quarantined",duplicate:"Duplicates"}
const AIF_CHANGE_KEYS=["added","changed","unchanged","deleted"]
const AIF_CHANGE_LABELS={added:"Added",changed:"Changed",unchanged:"Unchanged",deleted:"Deleted"}
const AIF_LIMIT_LABELS={max_records:"Records read at most",max_rows:"Rows held at most",max_memory_mb:"Memory for held rows"}
const AIF_FORMAT_PACKAGES={parquet:"pyarrow",yaml:"PyYAML"}
const AIF_FIELDS=["profiles","sources","dataset","scope","split","chunk","cve","formats","training","licenses","evidence","limits","output","pin","password","general"]
const AIF_FIELD_NAMES={profiles:"Profiles",sources:"Sources",dataset:"Dataset",scope:"Review scope",split:"Splits",chunk:"RAG chunking",cve:"CVE scope",formats:"Formats and layouts",training:"Training text",licenses:"Licenses",evidence:"Evidence",limits:"Limits",output:"Output",pin:"LOYA password",password:"Password",general:"Settings"}
const AIF_FIELD_FOCUS={output:"aifPickFolderBtn",pin:"aifPin",password:"aifPassword",dataset:"aifDatasetVersion",scope:"aifDatasetKey"}
const AIF_FIELD_RULES=[[/\bPIN\b|\bLOYA password\b|unencrypted export was not written/,"pin"],[/password/i,"password"],[/output folder|folder the dataset|LOYA data folder|a ZIP file or an encrypted/i,"output"],[/dataset key|review scope/i,"scope"],[/CVE|cve_/,"cve"],[/licen[cs]e/i,"licenses"],[/evidence text/i,"evidence"],[/optional (format|package)|parquet|yaml|layout|framework/i,"formats"],[/split/i,"split"],[/chunk/i,"chunk"],[/max_records|max_rows|max_memory|export limits|at most/i,"limits"],[/system (prompt|message)|CPT|markdown or plain|SFT/i,"training"],[/dataset version|base version|dataset name|package name/i,"dataset"],[/Command cards/i,"sources"],[/profile/i,"profiles"],[/source|never reads|review/i,"sources"]]
let aifState={root:null,mounted:false,token:0,catalog:null,form:null,folderName:"",validation:null,validateTimer:null,validateToken:0,job:null,pollTimer:null,finishedJob:null,focusOnFinish:false,announced:"",review:{status:"pending",offset:0,total:0,truncated:false,items:[],selected:new Set(),token:0}}
function aifEsc(value){
return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function aifText(value){return String(value===undefined||value===null?"":value)}
function aifList(value){return Array.isArray(value)?value:[]}
function aifUnique(list){const out=[];aifList(list).forEach((item)=>{if(item!==""&&item!==null&&item!==undefined&&!out.includes(item))out.push(item)});return out}
function aifSplitList(text){return aifUnique(aifText(text).split(/[,;\s]+/).map((item)=>item.trim()).filter(Boolean))}
function aifSplitPhrases(text){return aifUnique(aifText(text).split(/[,;\n]+/).map((item)=>item.trim()).filter(Boolean))}
function aifWholeOrText(value){const text=aifText(value).trim();return /^-?\d+$/.test(text)?parseInt(text,10):text}
function aifIsWhole(value,low,high){const text=aifText(value).trim();if(!/^-?\d+$/.test(text))return false;const number=parseInt(text,10);return number>=low&&number<=high}
function aifRatio(value){const text=aifText(value).trim();const number=Number(text);return text!==""&&isFinite(number)?Math.round(number*10000)/1000000:text}
function aifPercentText(ratio){const number=Number(ratio);return isFinite(number)?String(Math.round(number*1000)/10):""}
function aifCodeText(code){return aifText(code).replace(/[_.]+/g," ").trim()}
function aifNumberText(value){const number=Number(value);return isFinite(number)?number.toLocaleString("en-US"):aifText(value)}
function aifSourceLabel(key){return AIF_SOURCE_LABELS[key]||aifText(key)}
function aifCatalogSources(catalog){return aifList(catalog&&catalog.sources)}
function aifCatalogProfiles(catalog){return aifList(catalog&&catalog.profiles)}
function aifSourceKeys(catalog){const keys=[];aifCatalogSources(catalog).forEach((source)=>{keys.push(source.key);aifList(source.children).forEach((child)=>keys.push(child))});return keys}
function aifParentOf(catalog,key){return aifCatalogSources(catalog).find((source)=>aifList(source.children).includes(key))||null}
function aifSourceEntry(catalog,key){return aifCatalogSources(catalog).find((source)=>source.key===key)||null}
function aifExpandProfiles(profiles,catalog){
const chosen=aifUnique(profiles)
if(!chosen.includes("complete"))return chosen
const all=aifCatalogProfiles(catalog).filter((profile)=>profile.id!=="complete"&&profile.installed!==false).map((profile)=>profile.id)
return aifUnique(chosen.filter((id)=>id!=="complete").concat(all))
}
function aifOrderProfiles(profiles,catalog){
const chosen=aifUnique(profiles)
const known=aifCatalogProfiles(catalog).map((profile)=>profile.id)
return known.length?known.filter((id)=>chosen.includes(id)):chosen
}
function aifOrderSources(list,catalog,includeReview){
const chosen=aifUnique(list)
const out=[]
aifCatalogSources(catalog).forEach((source)=>{
if(!chosen.includes(source.key)||(source.opt_in&&!includeReview))return
out.push(source.key)
aifList(source.children).forEach((child)=>{if(chosen.includes(child))out.push(child)})
})
return out
}
function aifPurposeFor(profiles){
const wanted=aifUnique(profiles).slice().sort().join(",")
const match=AIF_PURPOSES.find((purpose)=>purpose.profiles&&purpose.profiles.slice().sort().join(",")===wanted)
return match?match.id:"custom"
}
function aifDefaultForm(catalog){
const defaults=(catalog&&catalog.defaults)||{}
const split=defaults.split||{}
const ratios=aifList(split.ratios).length===3?split.ratios:[0.8,0.1,0.1]
const chunk=defaults.chunk||{}
const limits=defaults.limits||{}
const keys=aifSourceKeys(catalog)
const pick=(value,fallback)=>aifText(value===undefined||value===null?fallback:value)
return {purpose:"assistant",profiles:["rag"],sources:AIF_DEFAULT_SOURCES.filter((key)=>keys.includes(key)),include_review:false,dataset_key:pick(defaults.dataset_key,"adhoc"),dataset_name:pick(defaults.dataset_name,"LOYA dataset"),dataset_version:pick(defaults.dataset_version,"1.0.0"),base_version:"",split:{train:aifPercentText(ratios[0]),validation:aifPercentText(ratios[1]),test:aifPercentText(ratios[2]),seed:pick(split.seed,42)},chunk:{tokens:pick(chunk.tokens,800),overlap:pick(chunk.overlap,100),mode:"heading",markdown_files:true},cve:{scope:"all",ids:"",products:"",from:"",to:"",watchlist:false},excluded_licenses:[],evidence_max_chars:"",optional_formats:{},frameworks:{},sft:{include_system:false,system_prompt:""},cpt:{text_format:"markdown",min_tokens:"",txt:true},include_utilities:false,limits:{max_records:pick(limits.max_records,500000),max_rows:pick(limits.max_rows,300000),max_memory_mb:pick(limits.max_memory_mb,512)},output:{mode:AIF_OUTPUT_MODES.includes(defaults.output&&defaults.output.mode)?defaults.output.mode:"folder",folder:""}}
}
function aifGetField(form,path){return aifText(path).split(".").reduce((value,part)=>value&&typeof value==="object"?value[part]:undefined,form)}
function aifSetField(form,path,value){
const parts=aifText(path).split(".")
let target=form
parts.slice(0,-1).forEach((part)=>{if(!target[part]||typeof target[part]!=="object")target[part]={};target=target[part]})
target[parts[parts.length-1]]=value
return form
}
function aifApplyPurpose(form,purposeId,catalog){
const purpose=AIF_PURPOSES.find((item)=>item.id===purposeId)
if(!purpose)return form
form.purpose=purpose.id
if(purpose.profiles){
const installed=aifCatalogProfiles(catalog).filter((profile)=>profile.installed!==false).map((profile)=>profile.id)
form.profiles=installed.length?purpose.profiles.filter((id)=>installed.includes(id)):purpose.profiles.slice()
}
return form
}
function aifToggleProfile(form,profileId,checked){
let list=aifList(form.profiles).filter((item)=>item!==profileId)
if(checked)list=profileId==="complete"?["complete"]:list.filter((item)=>item!=="complete").concat([profileId])
form.profiles=list
form.purpose=aifPurposeFor(list)
return form
}
function aifToggleSource(form,key,checked,catalog){
const parent=aifSourceEntry(catalog,key)
let list=aifList(form.sources).filter((item)=>item!==key)
if(parent){
if(checked&&(!parent.opt_in||form.include_review)){list.push(key);aifList(parent.children).forEach((child)=>{if(!list.includes(child))list.push(child)})}
if(!checked)list=list.filter((item)=>!aifList(parent.children).includes(item))
}else{
const owner=aifParentOf(catalog,key)
if(checked&&owner&&list.includes(owner.key))list.push(key)
}
form.sources=aifOrderSources(list,catalog,form.include_review)
return form
}
function aifSetIncludeReview(form,on,catalog){
form.include_review=!!on
form.sources=aifOrderSources(form.sources,catalog,form.include_review)
return form
}
function aifSelectEligible(form,catalog){
const list=aifList(form.sources).slice()
aifCatalogSources(catalog).forEach((source)=>{if(source.classification!=="eligible")return;list.push(source.key);aifList(source.children).forEach((child)=>list.push(child))})
form.sources=aifOrderSources(list,catalog,form.include_review)
return form
}
function aifToggleLicense(form,licenseId,checked){
const list=aifList(form.excluded_licenses).filter((item)=>item!==licenseId)
if(checked)list.push(licenseId)
form.excluded_licenses=list
return form
}
function aifToggleNested(form,name,profileId,value,checked){
if(!form[name]||typeof form[name]!=="object")form[name]={}
const list=aifList(form[name][profileId]).filter((item)=>item!==value)
if(checked)list.push(value)
if(list.length)form[name][profileId]=list
else delete form[name][profileId]
return form
}
function aifSettingsPayload(form,catalog){
const source=form||{}
const expanded=aifExpandProfiles(source.profiles,catalog)
const has=(profileId)=>expanded.includes(profileId)
const cve=source.cve||{}
const options={cve_scope:AIF_CVE_SCOPES.includes(cve.scope)?cve.scope:"all"}
if(options.cve_scope==="selected"){const ids=aifSplitList(cve.ids).map((item)=>item.toUpperCase());if(ids.length)options.cve_ids=ids}
const products=aifSplitPhrases(cve.products)
if(products.length)options.cve_products=products
if(aifText(cve.from).trim())options.cve_published_from=aifText(cve.from).trim()
if(aifText(cve.to).trim())options.cve_published_to=aifText(cve.to).trim()
if(cve.watchlist&&options.cve_scope==="referenced")options.include_watchlist=true
const licenses=aifUnique(source.excluded_licenses)
if(licenses.length)options.excluded_licenses=licenses
if(aifText(source.evidence_max_chars).trim())options.evidence_max_chars=aifWholeOrText(source.evidence_max_chars)
const chosenFormats=source.optional_formats||{}
const formatOrder=aifCatalogProfiles(catalog).map((profile)=>profile.id).concat(Object.keys(chosenFormats))
const formats={}
aifUnique(formatOrder).forEach((profileId)=>{if(profileId==="complete"||!has(profileId))return;const chosen=aifUnique(chosenFormats[profileId]);if(chosen.length)formats[profileId]=chosen})
if(Object.keys(formats).length)options.optional_formats=formats
const frameworks=(profileId)=>aifUnique((source.frameworks||{})[profileId])
if(has("rag")){const chunk=source.chunk||{};options.rag={chunk_mode:AIF_CHUNK_MODES.includes(chunk.mode)?chunk.mode:"heading",markdown_files:chunk.markdown_files!==false}}
if(has("sft")){const sft=source.sft||{};const value={include_system:!!sft.include_system};if(sft.include_system&&aifText(sft.system_prompt).trim())value.system_prompt=aifText(sft.system_prompt);if(frameworks("sft").length)value.frameworks=frameworks("sft");options.sft=value}
if(has("cpt")){const cpt=source.cpt||{};const value={text_format:cpt.text_format==="plain"?"plain":"markdown",txt:cpt.txt!==false};if(aifText(cpt.min_tokens).trim())value.min_tokens=aifWholeOrText(cpt.min_tokens);if(aifList(formats.cpt).includes("parquet"))value.parquet=true;if(frameworks("cpt").length)value.frameworks=frameworks("cpt");options.cpt=value}
if(has("dpo")&&frameworks("dpo").length)options.dpo={frameworks:frameworks("dpo")}
const split=source.split||{}
const chunk=source.chunk||{}
const limits=source.limits||{}
const output={mode:AIF_OUTPUT_MODES.includes(source.output&&source.output.mode)?source.output.mode:"folder"}
if(source.output&&aifText(source.output.folder))output.folder=aifText(source.output.folder)
const payload={dataset_key:aifText(source.dataset_key).trim()||"adhoc",dataset_name:aifText(source.dataset_name).trim()||"LOYA dataset",dataset_version:aifText(source.dataset_version).trim()}
if(aifText(source.base_version).trim())payload.base_version=aifText(source.base_version).trim()
payload.profiles=aifOrderProfiles(source.profiles,catalog)
payload.sources=aifOrderSources(source.sources,catalog,!!source.include_review)
payload.include_review=!!source.include_review
payload.options=options
payload.split={seed:aifWholeOrText(split.seed),ratios:[aifRatio(split.train),aifRatio(split.validation),aifRatio(split.test)]}
payload.chunk={tokens:aifWholeOrText(chunk.tokens),overlap:aifWholeOrText(chunk.overlap)}
payload.include_utilities=!!source.include_utilities
payload.output=output
payload.limits={}
AIF_LIMIT_NAMES.forEach((name)=>{payload.limits[name]=aifWholeOrText(limits[name])})
return payload
}
function aifFormFromSettings(config,catalog){
const settings=config&&typeof config==="object"?config:{}
const form=aifDefaultForm(catalog)
const options=settings.options&&typeof settings.options==="object"?settings.options:{}
;["dataset_key","dataset_name","dataset_version","base_version"].forEach((name)=>{if(settings[name]!==undefined&&settings[name]!==null)form[name]=aifText(settings[name])})
if(Array.isArray(settings.profiles))form.profiles=aifOrderProfiles(settings.profiles,catalog)
form.purpose=aifPurposeFor(form.profiles)
form.include_review=settings.include_review===true
if(Array.isArray(settings.sources))form.sources=aifOrderSources(settings.sources,catalog,form.include_review)
const split=settings.split&&typeof settings.split==="object"?settings.split:{}
if(split.seed!==undefined)form.split.seed=aifText(split.seed)
if(aifList(split.ratios).length===3){form.split.train=aifPercentText(split.ratios[0]);form.split.validation=aifPercentText(split.ratios[1]);form.split.test=aifPercentText(split.ratios[2])}
const chunk=settings.chunk&&typeof settings.chunk==="object"?settings.chunk:{}
if(chunk.tokens!==undefined)form.chunk.tokens=aifText(chunk.tokens)
if(chunk.overlap!==undefined)form.chunk.overlap=aifText(chunk.overlap)
const rag=options.rag||{}
if(AIF_CHUNK_MODES.includes(rag.chunk_mode))form.chunk.mode=rag.chunk_mode
if(rag.markdown_files!==undefined)form.chunk.markdown_files=rag.markdown_files!==false
if(AIF_CVE_SCOPES.includes(options.cve_scope))form.cve.scope=options.cve_scope
form.cve.ids=aifList(options.cve_ids).join(", ")
form.cve.products=aifList(options.cve_products).join(", ")
form.cve.from=aifText(options.cve_published_from)
form.cve.to=aifText(options.cve_published_to)
form.cve.watchlist=options.include_watchlist===true
form.excluded_licenses=aifUnique(options.excluded_licenses)
form.evidence_max_chars=aifText(options.evidence_max_chars)
const formats=options.optional_formats
if(Array.isArray(formats))aifCatalogProfiles(catalog).forEach((profile)=>{const chosen=aifList(profile.optional_formats).map((item)=>item.format).filter((item)=>formats.includes(item));if(chosen.length&&profile.id!=="complete")form.optional_formats[profile.id]=chosen})
else if(formats&&typeof formats==="object")Object.keys(formats).forEach((profileId)=>{const chosen=aifUnique(formats[profileId]);if(chosen.length)form.optional_formats[profileId]=chosen})
;["sft","cpt","dpo"].forEach((profileId)=>{const chosen=aifUnique((options[profileId]||{}).frameworks);if(chosen.length)form.frameworks[profileId]=chosen})
const sft=options.sft||{}
form.sft.include_system=sft.include_system===true
form.sft.system_prompt=aifText(sft.system_prompt)
const cpt=options.cpt||{}
if(cpt.text_format==="plain"||cpt.text_format==="markdown")form.cpt.text_format=cpt.text_format
form.cpt.min_tokens=aifText(cpt.min_tokens)
if(cpt.txt!==undefined)form.cpt.txt=cpt.txt!==false
if(cpt.parquet===true&&!aifList(form.optional_formats.cpt).includes("parquet"))form.optional_formats.cpt=aifList(form.optional_formats.cpt).concat(["parquet"])
form.include_utilities=settings.include_utilities===true
const limits=settings.limits&&typeof settings.limits==="object"?settings.limits:{}
AIF_LIMIT_NAMES.forEach((name)=>{if(limits[name]!==undefined&&limits[name]!==null&&limits[name]!=="")form.limits[name]=aifText(limits[name])})
const output=settings.output&&typeof settings.output==="object"?settings.output:{}
if(AIF_OUTPUT_MODES.includes(output.mode))form.output.mode=output.mode
return form
}
function aifFieldFor(message){
const text=aifText(message)
const rule=AIF_FIELD_RULES.find((item)=>item[0].test(text))
return rule?rule[1]:"general"
}
function aifCheckForm(form,catalog,context){
const settings=form||{}
const check=context||{}
const problems=[]
const add=(field,message)=>problems.push({field,message})
const expanded=aifExpandProfiles(settings.profiles,catalog)
if(!aifList(settings.profiles).length)add("profiles","Choose at least one export profile.")
if(!aifOrderSources(settings.sources,catalog,!!settings.include_review).length)add("sources","Choose at least one source to export.")
const version=aifText(settings.dataset_version).trim()
if(version&&!AIF_VERSION_PATTERN.test(version))add("dataset","A dataset version looks like 1.0.0.")
if(!AIF_DATASET_KEY_PATTERN.test(aifText(settings.dataset_key).trim()))add("scope","A review scope is 1 to 128 letters, digits, dots, dashes, colons or underscores.")
const split=settings.split||{}
const parts=[split.train,split.validation,split.test].map((value)=>aifText(value).trim())
if(parts.some((value)=>value===""||!isFinite(Number(value))||Number(value)<0))add("split","Train, validation and test are percentages of zero or more.")
else if(Math.abs(parts.reduce((total,value)=>total+Number(value),0)-100)>0.01)add("split","Train, validation and test must add up to 100%.")
if(!aifIsWhole(split.seed,0,AIF_SEED_MAX))add("split","The split seed is a whole number from 0 to "+AIF_SEED_MAX+".")
if(expanded.includes("rag")){
const chunk=settings.chunk||{}
if(!aifIsWhole(chunk.tokens,AIF_CHUNK_MIN,AIF_CHUNK_MAX))add("chunk","Chunk size must be between "+AIF_CHUNK_MIN+" and "+AIF_CHUNK_MAX+" estimated tokens.")
else if(!aifIsWhole(chunk.overlap,0,Math.floor(parseInt(aifText(chunk.tokens).trim(),10)/2)))add("chunk","Chunk overlap must be between 0 and half the chunk size.")
}
const cve=settings.cve||{}
if(cve.scope==="selected"){
const ids=aifSplitList(cve.ids)
if(!ids.length)add("cve","Choose at least one CVE for the selected CVE scope.")
else if(ids.some((id)=>!AIF_CVE_PATTERN.test(id)))add("cve","Selected CVEs look like CVE-2024-1234.")
}
const from=aifText(cve.from).trim()
const to=aifText(cve.to).trim()
if((from&&!AIF_DATE_PATTERN.test(from))||(to&&!AIF_DATE_PATTERN.test(to)))add("cve","CVE dates look like 2024-01-31.")
else if(from&&to&&from>to)add("cve","The CVE date range starts after it ends.")
if(aifText(settings.evidence_max_chars).trim()&&!aifIsWhole(settings.evidence_max_chars,200,1000000))add("evidence","The evidence text limit must be between 200 and 1000000 characters.")
const cpt=settings.cpt||{}
if(expanded.includes("cpt")&&aifText(cpt.min_tokens).trim()&&!aifIsWhole(cpt.min_tokens,0,100000))add("training","The shortest CPT text is a whole number from 0 to 100000 tokens.")
const sft=settings.sft||{}
if(expanded.includes("sft")&&sft.include_system&&aifText(sft.system_prompt).length>AIF_TEXT_LIMIT)add("training","The system message is longer than "+AIF_TEXT_LIMIT+" characters.")
const bounds=(catalog&&catalog.limit_bounds)||{}
const limits=settings.limits||{}
AIF_LIMIT_NAMES.forEach((name)=>{const range=aifList(bounds[name]).length===2?bounds[name]:[1,Number.MAX_SAFE_INTEGER];if(!aifIsWhole(limits[name],range[0],range[1]))add("limits",AIF_LIMIT_LABELS[name]+" must be a whole number from "+range[0]+" to "+range[1]+".")})
if(check.start){
const output=settings.output||{}
if(!aifText(output.folder))add("output","Choose the folder the dataset package is written to.")
if(output.mode==="encrypted"){
const password=aifText(check.password)
if(!password)add("password","Set a password for the encrypted package.")
else if(password.length<AIF_PASSWORD_MIN)add("password","The export password must be at least "+AIF_PASSWORD_MIN+" characters.")
else if(password!==aifText(check.confirm))add("password","The two passwords do not match.")
}else if(check.needsPin&&!aifText(check.pin))add("pin","Encryption at rest is on, so a readable package needs your LOYA password.")
}
return problems
}
function aifMergeProblems(clientErrors,serverErrors,serverWarnings){
const errors=[]
const warnings=[]
const seen=new Set()
aifList(clientErrors).concat(aifList(serverErrors).map((message)=>({field:aifFieldFor(message),message:aifText(message)}))).forEach((item)=>{if(!item||!item.message||seen.has(item.message))return;seen.add(item.message);errors.push(item)})
aifList(serverWarnings).forEach((message)=>{const text=aifText(message);if(!text||seen.has(text))return;seen.add(text);warnings.push({field:aifFieldFor(text),message:text})})
return {errors,warnings}
}
function aifProblemsByField(problems){
const out={}
AIF_FIELDS.forEach((field)=>{out[field]={errors:[],warnings:[]}})
aifList(problems&&problems.errors).forEach((item)=>{(out[item.field]||out.general).errors.push(item.message)})
aifList(problems&&problems.warnings).forEach((item)=>{(out[item.field]||out.general).warnings.push(item.message)})
return out
}
function aifFirstInvalidField(problems){
const grouped=aifProblemsByField(problems)
return AIF_FIELDS.find((field)=>field!=="general"&&grouped[field].errors.length)||null
}
function aifValidationHtml(problems){
const errors=aifList(problems&&problems.errors)
const warnings=aifList(problems&&problems.warnings)
if(!errors.length&&!warnings.length)return ""
const item=(entry,kind)=>`<li class="aif-problem ${kind}"><strong>${aifEsc(AIF_FIELD_NAMES[entry.field]||AIF_FIELD_NAMES.general)}:</strong> ${aifEsc(entry.message)}</li>`
return `<ul class="aif-problems">${errors.map((entry)=>item(entry,"error")).join("")}${warnings.map((entry)=>item(entry,"warn")).join("")}</ul>`
}
function aifValidationLine(problems){
const errors=aifList(problems&&problems.errors).length
const warnings=aifList(problems&&problems.warnings).length
if(errors)return errors+(errors===1?" setting needs":" settings need")+" a fix before export."
if(warnings)return "Ready to export, with "+warnings+(warnings===1?" note.":" notes.")
return "Settings look good."
}
function aifCall(method,args){return {method:"aiFutures."+method,args:args||[]}}
function aifCatalogCall(){return aifCall("catalog",[])}
function aifValidateCall(form,catalog){return aifCall("validate",[aifSettingsPayload(form,catalog)])}
function aifPreviewCall(form,catalog,sampleSize){return aifCall("preview",[aifSettingsPayload(form,catalog),aifIsWhole(sampleSize,1,AIF_PREVIEW_LIMIT)?parseInt(aifText(sampleSize).trim(),10):AIF_PREVIEW_DEFAULT])}
function aifReviewQueueCall(form,catalog,status,offset,limit){return aifCall("review_queue",[aifSettingsPayload(form,catalog),limit||AIF_REVIEW_PAGE,offset||0,["pending","approved","all"].includes(status)?status:"pending"])}
function aifDecideCall(form,catalog,recordIds,decision){return aifCall("decide",[aifSettingsPayload(form,catalog),aifUnique(recordIds),decision])}
function aifApproveSourceCall(form,catalog,sourceKey){return aifCall("approve_source",[aifSettingsPayload(form,catalog),sourceKey])}
function aifReviewCountsCall(form){return aifCall("review_counts",[aifText(form&&form.dataset_key).trim()||"adhoc"])}
function aifForgetCall(form){return aifCall("forget_reviews",[aifText(form&&form.dataset_key).trim()||"adhoc"])}
function aifPickFolderCall(){return aifCall("pick_output_folder",[])}
function aifStartCall(form,catalog,secrets){
const values=secrets||{}
const payload=aifSettingsPayload(form,catalog)
const encrypted=payload.output.mode==="encrypted"
return aifCall("start",[payload,!encrypted&&values.needsPin&&values.pin?aifText(values.pin):null,encrypted&&values.password?aifText(values.password):null])
}
function aifPollCall(jobId){return aifCall("poll",jobId?[jobId]:[])}
function aifCancelCall(jobId){return aifCall("cancel",[jobId])}
function aifPickPackageCall(kind){return aifCall("pick_package",[kind==="zip"?"zip":"folder"])}
function aifValidatePackageCall(path){return aifCall("validate_package",[path])}
function aifNeedsPin(form,catalog,validation){
const mode=form&&form.output?form.output.mode:"folder"
if(mode==="encrypted")return false
return !!(catalog&&catalog.encryption_at_rest)||!!(validation&&validation.needs_pin)
}
function aifProgressInfo(poll){
const job=poll||{}
const percent=Math.max(0,Math.min(100,Math.round(Number(job.percent)||0)))
const stage=AIF_STAGE_LABELS[job.stage]||aifCodeText(job.stage)
const done=Number(job.done)||0
const counted=done>0?(job.total?aifNumberText(done)+" of "+aifNumberText(job.total)+" records":aifNumberText(done)+" records"):""
const state=AIF_STATE_LABELS[job.state]||aifCodeText(job.state)
const text=[state,AIF_ACTIVE_STATES.includes(job.state)?stage:"",AIF_ACTIVE_STATES.includes(job.state)?counted:"",percent+"%"].filter(Boolean).join(", ")+(job.message?". "+job.message:"")
const announce=AIF_ACTIVE_STATES.includes(job.state)?[state,stage,Math.floor(percent/10)*10+"%"].filter(Boolean).join(", "):(job.message||state)
return {percent,text,announce,active:AIF_ACTIVE_STATES.includes(job.state)}
}
function aifPurposeListHtml(selected){
return AIF_PURPOSES.map((purpose,index)=>`<label class="aif-purpose"><input type="radio" name="aifPurpose" value="${aifEsc(purpose.id)}" data-aif-purpose="${aifEsc(purpose.id)}" aria-describedby="aifPurposeHint${index}"${purpose.id===selected?" checked":""}><span class="aif-choice-text"><strong>${aifEsc(purpose.label)}</strong><span class="aif-hint" id="aifPurposeHint${index}">${aifEsc(purpose.hint)}</span></span></label>`).join("")
}
function aifProfileListHtml(catalog){
const profiles=aifCatalogProfiles(catalog)
if(!profiles.length)return `<p class="aif-empty">No export profiles are installed.</p>`
return profiles.map((profile,index)=>{
const notes=[profile.folder?"Writes to "+profile.folder+".":"","Formats: "+aifList(profile.formats).join(", ")+".",profile.needs_expected_answers?"Needs expected answers: no answer, no row.":"",profile.installed===false?"Not installed.":""].filter(Boolean).join(" ")
return `<label class="aif-choice"><input type="checkbox" data-aif-list="profiles" value="${aifEsc(profile.id)}" aria-describedby="aifProfileHint${index}"${profile.installed===false?" disabled":""}><span class="aif-choice-text"><strong>${aifEsc(profile.label||profile.id)}</strong><span class="aif-hint" id="aifProfileHint${index}">${aifEsc(notes)}</span></span></label>`
}).join("")
}
function aifLicenseNames(catalog){const names={};aifList(catalog&&catalog.licenses).forEach((license)=>{names[license.id]=license.name||license.id});return names}
function aifSourceListHtml(catalog,classification){
const names=aifLicenseNames(catalog)
const sources=aifCatalogSources(catalog).filter((source)=>source.classification===classification)
if(!sources.length)return `<p class="aif-empty">No sources in this group.</p>`
return sources.map((source,index)=>{
const id="aifSource"+classification+index
const meta=["Records: "+(aifList(source.record_types).map(aifCodeText).join(", ")||"none")+".","License: "+(aifList(source.licenses).map((item)=>names[item]||item).join(", ")||"not set")+"."].join(" ")
const children=aifList(source.children).map((child)=>`<label class="aif-choice aif-child"><input type="checkbox" data-aif-list="sources" value="${aifEsc(child)}" data-aif-parent="${aifEsc(source.key)}"><span class="aif-choice-text"><strong>${aifEsc(aifSourceLabel(child))}</strong><code class="aif-code">${aifEsc(child)}</code></span></label>`).join("")
return `<div class="aif-source"><label class="aif-choice"><input type="checkbox" data-aif-list="sources" value="${aifEsc(source.key)}" aria-describedby="${id}Reason ${id}Meta"><span class="aif-choice-text"><strong>${aifEsc(aifSourceLabel(source.key))}</strong><code class="aif-code">${aifEsc(source.key)}</code></span></label><p class="aif-hint" id="${id}Reason">${aifEsc(source.reason)}</p><p class="aif-meta" id="${id}Meta">${aifEsc(meta)}</p>${children?`<div class="aif-children">${children}</div>`:""}</div>`
}).join("")
}
function aifExcludedHtml(list){
const entries=aifList(list)
if(!entries.length)return `<li class="aif-empty">The source list could not be read.</li>`
return entries.map((entry)=>`<li class="aif-excluded-item"><code class="aif-code">${aifEsc(entry.key)}</code><span class="aif-hint">${aifEsc(entry.reason)}</span></li>`).join("")
}
function aifFormatListHtml(catalog){
const items=[]
aifCatalogProfiles(catalog).forEach((profile)=>{
if(profile.id==="complete")return
aifList(profile.optional_formats).forEach((entry)=>{
const id="aifFormat"+items.length
const available=entry.available!==false
const hint=available?"Optional, written next to the standard files.":"Needs the optional "+(AIF_FORMAT_PACKAGES[entry.format]||entry.format)+" package, which is not installed here."
items.push(`<label class="aif-choice${available?"":" aif-unavailable"}" data-aif-profile="${aifEsc(profile.id)}"><input type="checkbox" data-aif-format="${aifEsc(profile.id+":"+entry.format)}" aria-describedby="${id}Hint"${available?"":" disabled"}><span class="aif-choice-text"><strong>${aifEsc(aifText(entry.format).toUpperCase()+" for "+(profile.label||profile.id))}</strong><span class="aif-hint" id="${id}Hint">${aifEsc(hint)}</span></span></label>`)
})
})
return items.join("")||`<p class="aif-empty">No profile offers optional formats.</p>`
}
function aifFrameworkListHtml(catalog){
const items=[]
aifCatalogProfiles(catalog).forEach((profile)=>{
aifList(profile.frameworks).forEach((framework)=>{
const id="aifFramework"+items.length
items.push(`<label class="aif-choice" data-aif-profile="${aifEsc(profile.id)}"><input type="checkbox" data-aif-framework="${aifEsc(profile.id+":"+framework.id)}" aria-describedby="${id}Hint"><span class="aif-choice-text"><strong>${aifEsc((profile.label||profile.id)+" layout")}</strong><span class="aif-hint" id="${id}Hint">${aifEsc(framework.label||framework.id)}</span></span></label>`)
})
})
return items.join("")
}
function aifLicenseListHtml(catalog){
const licenses=aifList(catalog&&catalog.licenses)
if(!licenses.length)return `<p class="aif-empty">No licenses are listed.</p>`
return licenses.map((license)=>`<label class="set-check"><input type="checkbox" data-aif-list="excluded_licenses" value="${aifEsc(license.id)}"><span>${aifEsc(license.name||license.id)}</span></label>`).join("")
}
function aifChipsHtml(counts,labels,title){
const keys=Object.keys(counts||{})
if(!keys.length)return ""
return `<div class="aif-chips" role="group" aria-label="${aifEsc(title)}"><span class="aif-chips-title">${aifEsc(title)}</span>${keys.map((key)=>`<span class="aif-chip">${aifEsc(labels[key]||aifCodeText(key))}: ${aifEsc(aifNumberText(counts[key]))}</span>`).join("")}</div>`
}
function aifPreviewSummaryHtml(result){
const preview=result||{}
const reasons=preview.reasons||{}
const estimates=preview.estimates||{}
const reasonKeys=Object.keys(reasons)
const estimateKeys=Object.keys(estimates)
const line=`<p class="aif-line">Sampled ${aifEsc(aifNumberText(preview.sampled||0))} records${preview.truncated?", stopped early to stay quick":""}.</p>`
const reasonHtml=reasonKeys.length?`<div class="aif-subtitle">Why records were held back</div><ul class="aif-reasons">${reasonKeys.map((key)=>`<li>${aifEsc(aifCodeText(key))}: ${aifEsc(aifNumberText(reasons[key]))}</li>`).join("")}</ul>`:""
const estimateHtml=estimateKeys.length?`<table class="aif-table"><caption>Records per source</caption><thead><tr><th scope="col">Source</th><th scope="col">Records</th></tr></thead><tbody>${estimateKeys.map((key)=>`<tr><td>${aifEsc(aifSourceLabel(key))}</td><td>${estimates[key]===null||estimates[key]===undefined?"Unknown":aifEsc(aifNumberText(estimates[key]))}</td></tr>`).join("")}</tbody></table>`:""
return line+aifChipsHtml(preview.decisions,AIF_DECISION_LABELS,"Decisions")+aifChipsHtml(preview.statuses,AIF_STATUS_LABELS,"Review status")+reasonHtml+estimateHtml
}
function aifRecordTextHtml(record){
if(record.decision&&record.decision!=="accept")return `<span class="aif-hidden-text">Hidden because the record was not accepted.</span>`
return `<strong>${aifEsc(record.title||"Untitled")}</strong><span class="aif-excerpt">${aifEsc(record.excerpt||"")}</span>`
}
function aifPreviewRecordsHtml(records){
const rows=aifList(records)
if(!rows.length)return ""
return `<table class="aif-table"><caption>Sample records, sanitized</caption><thead><tr><th scope="col">Type</th><th scope="col">Source</th><th scope="col">Decision</th><th scope="col">Text</th><th scope="col">Reasons</th></tr></thead><tbody>${rows.map((record)=>`<tr><td>${aifEsc(aifCodeText(record.record_type))}</td><td>${aifEsc(aifSourceLabel(record.source_key))}</td><td>${aifEsc(AIF_DECISION_LABELS[record.decision]||aifCodeText(record.decision))}<span class="aif-excerpt">${aifEsc(AIF_STATUS_LABELS[record.review_status]||aifCodeText(record.review_status))}</span></td><td class="aif-text-cell">${aifRecordTextHtml(record)}</td><td>${aifEsc(aifList(record.reasons).map(aifCodeText).join(", "))}</td></tr>`).join("")}</tbody></table>`
}
function aifReviewListHtml(items,selected){
const rows=aifList(items)
const chosen=selected instanceof Set?selected:new Set(aifList(selected))
if(!rows.length)return `<p class="aif-empty">Nothing to show here. Run a preview or load the queue.</p>`
const all=rows.every((item)=>chosen.has(item.id))
return `<table class="aif-table"><caption>Records in the review queue</caption><thead><tr><th scope="col"><input type="checkbox" id="aifReviewAll" aria-label="Select every record on this page"${all?" checked":""}></th><th scope="col">Type</th><th scope="col">Source</th><th scope="col">Status</th><th scope="col">Text</th></tr></thead><tbody>${rows.map((item)=>`<tr><td><input type="checkbox" data-aif-review="${aifEsc(item.id)}" aria-label="${aifEsc("Select "+(item.title||aifCodeText(item.record_type)))}"${chosen.has(item.id)?" checked":""}></td><td>${aifEsc(aifCodeText(item.record_type))}</td><td>${aifEsc(aifSourceLabel(item.source_key))}</td><td>${aifEsc(AIF_STATUS_LABELS[item.review_status]||aifCodeText(item.review_status))}${item.stale?`<span class="aif-badge warn">Changed since approval</span>`:""}</td><td class="aif-text-cell">${aifRecordTextHtml(item)}</td></tr>`).join("")}</tbody></table>`
}
function aifQueueLine(review){
const total=Number(review&&review.total)||0
const status=review&&review.status
const what=status==="approved"?"approved":status==="all"?"in the queue":"waiting for review"
const base=total?aifNumberText(total)+(total===1?" record ":" records ")+what+".":"No records "+what+"."
return base+(review&&review.truncated?" The queue stopped early, so load it again after deciding these.":"")
}
function aifPageInfo(review){
const total=Number(review&&review.total)||0
const offset=Number(review&&review.offset)||0
const pages=Math.max(1,Math.ceil(total/AIF_REVIEW_PAGE))
const page=Math.min(pages,Math.floor(offset/AIF_REVIEW_PAGE)+1)
return {page,pages,hasPrevious:offset>0,hasNext:offset+AIF_REVIEW_PAGE<total,text:"Page "+page+" of "+pages}
}
function aifDecideLine(result,decision){
const done=result||{}
const verb=decision==="approved"?"approved":decision==="rejected"?"rejected":"moved back to waiting"
const parts=[aifNumberText(done.updated||0)+((done.updated||0)===1?" record ":" records ")+verb+"."]
if(aifList(done.missing).length)parts.push(aifList(done.missing).length+" could not be found any more.")
if(done.refused)parts.push(done.refused+" could not be changed because they were quarantined or excluded.")
return parts.join(" ")
}
function aifCountsLine(counts,datasetKey){
const values=counts||{}
return "Review scope "+aifText(datasetKey||"adhoc")+": "+aifNumberText(values.approved||0)+" approved, "+aifNumberText(values.rejected||0)+" rejected, "+aifNumberText(values.quarantined||0)+" quarantined."
}
function aifCatalogLine(catalog){
const sources=aifCatalogSources(catalog)
const eligible=sources.filter((source)=>source.classification==="eligible").length
const review=sources.filter((source)=>source.classification==="review").length
const profiles=aifCatalogProfiles(catalog).length
return eligible+" eligible sources, "+review+" sources that need review and "+profiles+" profiles. Package format "+aifText(catalog&&catalog.format)+" version "+aifText(catalog&&catalog.format_version)+"."+(catalog&&catalog.encryption_at_rest?" Encryption at rest is on.":"")
}
function aifFactsHtml(pairs){return `<dl class="aif-facts">${pairs.filter((pair)=>pair[1]!==""&&pair[1]!==null&&pair[1]!==undefined).map((pair)=>`<dt>${aifEsc(pair[0])}</dt><dd>${pair[2]?pair[1]:aifEsc(pair[1])}</dd>`).join("")}</dl>`}
function aifIssuesHtml(issues){
const rows=aifList(issues)
if(!rows.length)return ""
return `<table class="aif-table"><caption>First problems and warnings</caption><thead><tr><th scope="col">Kind</th><th scope="col">Code</th><th scope="col">File</th><th scope="col">Line</th><th scope="col">Message</th></tr></thead><tbody>${rows.map((issue)=>`<tr><td>${aifEsc(aifCodeText(issue.category))}</td><td>${aifEsc(issue.code)}</td><td>${aifEsc(issue.path)}</td><td>${aifEsc(issue.line)}</td><td>${aifEsc(issue.message)}</td></tr>`).join("")}</tbody></table>`
}
function aifPackageReportHtml(report,name){
const check=report||{}
const problems=Number(check.problems)||0
const head=check.valid?`<div class="aif-result-head ok"><strong>${aifEsc((name||"The package")+" passed the check.")}</strong></div>`:`<div class="aif-result-head error"><strong>${aifEsc((name||"The package")+" did not pass the check.")}</strong><span>${aifEsc(problems+(problems===1?" problem was found.":" problems were found."))}</span></div>`
return head+aifFactsHtml([["Files checked",aifNumberText(check.checked_files||0)],["Rows checked",aifNumberText(check.checked_rows||0)],["Problems",aifNumberText(problems)],["Warnings",aifNumberText(check.warnings||0)],["Exit code",aifText(check.exit_code)]])+aifIssuesHtml(check.issues)+`<p class="set-info">A valid schema does not mean the content is technically correct.</p>`
}
function aifCountsTableHtml(counts){
const values=counts||{}
return `<table class="aif-table"><caption>Record counts</caption><thead><tr>${AIF_COUNT_KEYS.map((key)=>`<th scope="col">${aifEsc(AIF_COUNT_LABELS[key])}</th>`).join("")}</tr></thead><tbody><tr>${AIF_COUNT_KEYS.map((key)=>`<td>${aifEsc(aifNumberText(values[key]||0))}</td>`).join("")}</tr></tbody></table>`
}
function aifChangesHtml(changes){
if(!changes||typeof changes!=="object")return `<p class="set-info">Full export: no base version, so there is no change list.</p>`
return `<table class="aif-table"><caption>${aifEsc("Changes since version "+aifText(changes.base_version))}</caption><thead><tr>${AIF_CHANGE_KEYS.map((key)=>`<th scope="col">${aifEsc(AIF_CHANGE_LABELS[key])}</th>`).join("")}</tr></thead><tbody><tr>${AIF_CHANGE_KEYS.map((key)=>`<td>${aifEsc(aifNumberText(changes[key]||0))}</td>`).join("")}</tr></tbody></table>`
}
function aifResultHtml(poll){
const job=poll||{}
const result=job.result
if(job.state!=="done"||!result){
const kind=job.state==="failed"?"error":"warn"
return `<div class="aif-result-head ${kind}"><strong>${aifEsc(AIF_STATE_LABELS[job.state]||aifCodeText(job.state))}</strong><span>${aifEsc(job.message||"")}</span></div>`
}
const splits=result.splits||{}
const review=result.review||{}
const splitText=AIF_SPLITS.some((name)=>splits[name]!==undefined)?AIF_SPLITS.map((name)=>name+" "+aifNumberText(splits[name]||0)).join(", "):""
const reviewNote=(review.pending||review.rejected)?`<p class="aif-line warn">${aifEsc(aifNumberText(review.pending||0)+" records still wait for review and "+aifNumberText(review.rejected||0)+" were rejected, so they were left out.")}</p>`:""
const validation=result.validation
const validationHtml=result.encrypted?`<p class="set-info">Encrypted packages are not checked here. Decrypt a copy with your password to check it with the validator.</p>`:validation?`<div class="aif-subtitle">Validator outcome</div>`+aifPackageReportHtml(validation,result.name):""
const facts=aifFactsHtml([["Package",aifText(result.name)],["Written as",AIF_MODE_LABELS[result.mode]||aifText(result.mode)],["Location",`<code class="aif-code">${aifEsc(result.path)}</code>`,true],["Dataset",aifText(result.dataset_name)+" "+aifText(result.dataset_version)],["Profiles",aifList(result.profiles).join(", ")],["Files",aifNumberText(result.files||0)],["Split rows",splitText],["Estimated tokens",result.token_estimates===undefined||result.token_estimates===null?"":aifNumberText(result.token_estimates)],["Issues logged",aifNumberText(result.issues||0)],["Manifest SHA-256",`<code class="aif-code">${aifEsc(result.manifest_sha256)}</code>`,true]])
const again=result.encrypted?"":`<div class="set-row"><button type="button" class="set-btn" id="aifResultCheckBtn">Check this package again</button></div>`
return `<div class="aif-result-head ok"><strong>${aifEsc(job.message||"The dataset package is ready.")}</strong></div>`+facts+aifCountsTableHtml(result.counts)+aifChangesHtml(result.changes)+reviewNote+validationHtml+again
}
function aifEl(id){return typeof document!=="undefined"?document.getElementById(id):null}
function aifSetText(id,text,kind){const el=aifEl(id);if(!el)return;el.textContent=aifText(text);el.classList.toggle("error",kind==="error");el.classList.toggle("ok",kind==="ok")}
function aifSetHtml(id,html){const el=aifEl(id);if(el)el.innerHTML=html}
function aifShow(id,on){const el=aifEl(id);if(el)el.classList.toggle("hidden",!on)}
function aifSetBusy(id,on){const el=aifEl(id);if(!el)return;el.disabled=!!on;el.setAttribute("aria-busy",on?"true":"false")}
function aifMessage(error,fallback){return error&&error.message?String(error.message):fallback}
function aifInvoke(spec){return bridgeCall(spec.method,spec.args)}
function aifAll(selector){return aifState.root?Array.from(aifState.root.querySelectorAll(selector)):[]}
function aifRenderCatalog(){
const catalog=aifState.catalog||{}
aifSetHtml("aifPurposeList",aifPurposeListHtml(aifState.form.purpose))
aifSetHtml("aifProfileList",aifProfileListHtml(catalog))
aifSetHtml("aifSourceEligible",aifSourceListHtml(catalog,"eligible"))
aifSetHtml("aifSourceReview",aifSourceListHtml(catalog,"review"))
aifSetHtml("aifSourceExcluded",aifExcludedHtml(catalog.excluded))
aifSetText("aifExcludedCount",aifList(catalog.excluded).length)
aifSetHtml("aifFormatList",aifFormatListHtml(catalog))
aifSetHtml("aifFrameworkList",aifFrameworkListHtml(catalog))
aifSetHtml("aifLicenseList",aifLicenseListHtml(catalog))
const bounds=catalog.limit_bounds||{}
;[["aifMaxRecords","max_records"],["aifMaxRows","max_rows"],["aifMaxMemory","max_memory_mb"]].forEach((pair)=>{const el=aifEl(pair[0]);const range=aifList(bounds[pair[1]]);if(el&&range.length===2){el.min=String(range[0]);el.max=String(range[1])}})
}
function aifSyncValues(){
const form=aifState.form
aifAll("[data-aif-field]").forEach((el)=>{
const value=aifGetField(form,el.dataset.aifField)
if(el.type==="checkbox")el.checked=!!value
else if(el.type==="radio")el.checked=el.value===value
else el.value=aifText(value)
})
}
function aifSyncApproveSources(){
const select=aifEl("aifApproveSourceSelect")
if(!select)return
const form=aifState.form
const keys=aifList(form.sources).filter((key)=>{const entry=aifSourceEntry(aifState.catalog,key);return entry&&entry.classification==="eligible"})
const wanted=keys.length?keys.map((key)=>`<option value="${aifEsc(key)}">${aifEsc(aifSourceLabel(key))}</option>`).join(""):`<option value="">Select an eligible source first</option>`
if(select.dataset.options!==keys.join("|")){const previous=select.value;select.innerHTML=wanted;select.dataset.options=keys.join("|");if(keys.includes(previous))select.value=previous}
select.disabled=!keys.length
const button=aifEl("aifApproveSourceBtn")
if(button)button.disabled=!keys.length
}
function aifSync(){
const form=aifState.form
const catalog=aifState.catalog
if(!form||!aifState.root)return
const expanded=aifExpandProfiles(form.profiles,catalog)
aifAll("[data-aif-purpose]").forEach((el)=>{el.checked=el.dataset.aifPurpose===form.purpose})
aifAll('[data-aif-list="profiles"]').forEach((el)=>{el.checked=form.profiles.includes(el.value)})
aifAll('[data-aif-list="sources"]').forEach((el)=>{
const parentKey=el.dataset.aifParent||""
const entry=aifSourceEntry(catalog,parentKey||el.value)
el.checked=form.sources.includes(el.value)
el.disabled=!!(entry&&entry.opt_in&&!form.include_review)||(parentKey?!form.sources.includes(parentKey):false)
})
aifAll('[data-aif-list="excluded_licenses"]').forEach((el)=>{el.checked=aifList(form.excluded_licenses).includes(el.value)})
aifAll("[data-aif-format]").forEach((el)=>{const parts=el.dataset.aifFormat.split(":");el.checked=aifList((form.optional_formats||{})[parts[0]]).includes(parts[1])})
aifAll("[data-aif-framework]").forEach((el)=>{const parts=el.dataset.aifFramework.split(":");el.checked=aifList((form.frameworks||{})[parts[0]]).includes(parts[1])})
aifAll("[data-aif-profile]").forEach((el)=>el.classList.toggle("hidden",!expanded.includes(el.dataset.aifProfile)))
const rag=expanded.includes("rag")
const training=expanded.includes("sft")||expanded.includes("cpt")
aifShow("aifCveIdsRow",form.cve.scope==="selected")
aifShow("aifCveWatchlistRow",form.cve.scope==="referenced")
aifShow("aifSftOptions",expanded.includes("sft"))
aifShow("aifSftPromptRow",expanded.includes("sft")&&!!form.sft.include_system)
aifShow("aifCptOptions",expanded.includes("cpt"))
aifSetText("aifChunkNote",rag?"Used by the RAG knowledge profile. Token counts are estimates.":"Choose the RAG knowledge profile to use chunking.")
aifSetText("aifTrainingNote",training?"Used by the fine tuning and continued pretraining profiles.":"Choose the fine tuning or continued pretraining profile to use these.")
aifShow("aifPasswordRow",form.output.mode==="encrypted")
aifShow("aifPinRow",aifNeedsPin(form,catalog,aifState.validation))
aifSetText("aifFolderName",form.output.folder?aifState.folderName||form.output.folder:"No folder chosen")
aifSyncApproveSources()
}
function aifShowProblems(problems,announce){
const grouped=aifProblemsByField(problems)
aifAll("[data-aif-msg]").forEach((el)=>{
const entry=grouped[el.dataset.aifMsg]||{errors:[],warnings:[]}
el.textContent=entry.errors.concat(entry.warnings).join(" ")
el.classList.toggle("error",entry.errors.length>0)
el.classList.toggle("warn",!entry.errors.length&&entry.warnings.length>0)
})
AIF_FIELDS.forEach((field)=>{
const invalid=grouped[field].errors.length>0
aifAll('[data-aif-group="'+field+'"]').forEach((group)=>{
group.classList.toggle("aif-invalid",invalid)
group.querySelectorAll("input,select,textarea").forEach((input)=>{if(invalid)input.setAttribute("aria-invalid","true");else input.removeAttribute("aria-invalid")})
})
})
aifSetHtml("aifValidation",aifValidationHtml(problems))
if(announce)aifSetText("aifValidateStatus",aifValidationLine(problems),aifList(problems&&problems.errors).length?"error":"ok")
}
function aifFocusField(field){
const focusable="input:not([disabled]),select:not([disabled]),textarea:not([disabled])"
const direct=aifEl(AIF_FIELD_FOCUS[field]||"")
const group=aifAll('[data-aif-group="'+field+'"]').find((item)=>item.querySelector(focusable))
const target=direct&&!direct.disabled&&!direct.closest(".hidden")?direct:group?group.querySelector(focusable):null
if(!target)return
const advanced=aifEl("aifAdvanced")
if(advanced&&advanced.contains(target))advanced.open=true
target.focus()
}
function aifScheduleValidate(){
if(aifState.validateTimer)clearTimeout(aifState.validateTimer)
aifState.validateTimer=setTimeout(()=>{aifState.validateTimer=null;aifRunValidate(false)},AIF_VALIDATE_DELAY_MS)
}
function aifRunValidate(announce){
const form=aifState.form
if(!form)return Promise.resolve(null)
const token=++aifState.validateToken
const client=aifCheckForm(form,aifState.catalog,{})
if(announce)aifSetBusy("aifValidateBtn",true)
return aifInvoke(aifValidateCall(form,aifState.catalog)).then((check)=>{
if(token!==aifState.validateToken)return check
aifState.validation=check||{}
const problems=aifMergeProblems(client,aifList(check&&check.errors),aifList(check&&check.warnings))
aifShowProblems(problems,announce)
aifSetText("aifPackageName",check&&check.package_name?"Package name: "+check.package_name:"")
aifSync()
if(announce){const field=aifFirstInvalidField(problems);if(field)aifFocusField(field)}
return check
}).catch((error)=>{
if(token!==aifState.validateToken)return null
aifShowProblems(aifMergeProblems(client,[aifMessage(error,"The settings could not be checked.")],[]),announce)
return null
}).then((check)=>{if(announce)aifSetBusy("aifValidateBtn",false);return check})
}
function aifBlockedByForm(){
const problems=aifMergeProblems(aifCheckForm(aifState.form,aifState.catalog,{}),[],[])
if(!problems.errors.length)return false
aifShowProblems(problems,true)
const field=aifFirstInvalidField(problems)
if(field)aifFocusField(field)
return true
}
function aifDoPreview(){
if(!aifState.form||aifBlockedByForm())return
const sample=aifEl("aifSampleSize")
aifSetBusy("aifPreviewBtn",true)
aifSetText("aifPreviewStatus","Reading a sanitized sample of the selected sources...")
aifInvoke(aifPreviewCall(aifState.form,aifState.catalog,sample?sample.value:AIF_PREVIEW_DEFAULT)).then((result)=>{
aifSetHtml("aifPreviewSummary",aifPreviewSummaryHtml(result))
aifSetHtml("aifPreviewRecords",aifPreviewRecordsHtml(result&&result.records))
aifSetText("aifPreviewStatus","Preview ready with "+aifNumberText((result&&result.sampled)||0)+" sampled records.","ok")
aifState.review.offset=0
return aifLoadQueue()
}).catch((error)=>aifSetText("aifPreviewStatus",aifMessage(error,"The preview failed."),"error")).then(()=>aifSetBusy("aifPreviewBtn",false))
}
function aifRenderQueue(){
const review=aifState.review
aifSetHtml("aifReviewList",aifReviewListHtml(review.items,review.selected))
const info=aifPageInfo(review)
aifSetText("aifReviewPage",info.text)
const previous=aifEl("aifReviewPrevBtn");if(previous)previous.disabled=!info.hasPrevious
const next=aifEl("aifReviewNextBtn");if(next)next.disabled=!info.hasNext
aifSyncDecisionButtons()
}
function aifSyncDecisionButtons(){
const none=!aifState.review.selected.size
;["aifApproveBtn","aifRejectBtn","aifPendingBtn"].forEach((id)=>{const el=aifEl(id);if(el)el.disabled=none})
const all=aifEl("aifReviewAll")
if(all)all.checked=aifState.review.items.length>0&&aifState.review.items.every((item)=>aifState.review.selected.has(item.id))
}
function aifLoadQueue(){
const review=aifState.review
if(!aifState.form)return Promise.resolve()
const token=++review.token
aifSetText("aifReviewStatus","Loading the review queue...")
return aifInvoke(aifReviewQueueCall(aifState.form,aifState.catalog,review.status,review.offset,AIF_REVIEW_PAGE)).then((page)=>{
if(token!==review.token)return
review.items=aifList(page&&page.items)
review.total=Number(page&&page.total)||0
review.truncated=!!(page&&page.truncated)
review.selected=new Set(Array.from(review.selected).filter((id)=>review.items.some((item)=>item.id===id)))
aifRenderQueue()
aifSetText("aifReviewStatus",aifQueueLine(review))
}).catch((error)=>{if(token===review.token)aifSetText("aifReviewStatus",aifMessage(error,"The review queue could not be loaded."),"error")})
}
function aifLoadCounts(){
if(!aifState.form)return Promise.resolve()
const key=aifText(aifState.form.dataset_key).trim()||"adhoc"
return aifInvoke(aifReviewCountsCall(aifState.form)).then((counts)=>aifSetText("aifReviewCounts",aifCountsLine(counts,key))).catch((error)=>aifSetText("aifReviewCounts",aifMessage(error,"Review counts could not be read."),"error"))
}
function aifPage(step){
const review=aifState.review
review.offset=Math.max(0,review.offset+step*AIF_REVIEW_PAGE)
aifLoadQueue()
}
function aifDoDecide(decision){
const ids=Array.from(aifState.review.selected)
if(!ids.length)return
let line=""
aifSetText("aifReviewStatus","Saving the review decision...")
aifInvoke(aifDecideCall(aifState.form,aifState.catalog,ids,decision)).then((result)=>{
line=aifDecideLine(result,decision)
aifState.review.selected=new Set()
aifLoadCounts()
return aifLoadQueue()
}).then(()=>{if(line)aifSetText("aifReviewStatus",line+" "+aifQueueLine(aifState.review),"ok")}).catch((error)=>aifSetText("aifReviewStatus",aifMessage(error,"The decision was not saved."),"error"))
}
function aifDoApproveSource(){
const select=aifEl("aifApproveSourceSelect")
const key=select?select.value:""
if(!key)return
aifSetBusy("aifApproveSourceBtn",true)
aifSetText("aifReviewStatus","Approving "+aifSourceLabel(key)+"...")
let line=""
aifInvoke(aifApproveSourceCall(aifState.form,aifState.catalog,key)).then((result)=>{
line="Approved "+aifNumberText((result&&result.approved)||0)+" records from "+aifSourceLabel(key)+"."
aifLoadCounts()
return aifLoadQueue()
}).then(()=>{if(line)aifSetText("aifReviewStatus",line,"ok")}).catch((error)=>aifSetText("aifReviewStatus",aifMessage(error,"The source was not approved."),"error")).then(()=>{aifSetBusy("aifApproveSourceBtn",false);aifSyncApproveSources()})
}
function aifDoForget(){
const key=aifText(aifState.form&&aifState.form.dataset_key).trim()||"adhoc"
const ask=typeof appConfirm==="function"?appConfirm("Forget every review decision in the review scope "+key+"? Every record will need approval again before it can be exported.",{danger:true,okLabel:"Forget decisions"}):Promise.resolve(false)
ask.then((yes)=>{
if(!yes)return null
return aifInvoke(aifForgetCall(aifState.form)).then((result)=>{
aifState.review.selected=new Set()
aifLoadCounts()
return aifLoadQueue().then(()=>aifSetText("aifReviewStatus",aifNumberText((result&&result.forgotten)||0)+" review decisions forgotten.","ok"))
})
}).catch((error)=>aifSetText("aifReviewStatus",aifMessage(error,"The review decisions were not forgotten."),"error"))
}
function aifDoPickFolder(){
aifInvoke(aifPickFolderCall()).then((picked)=>{
if(!picked||!picked.path)return
aifState.form.output.folder=aifText(picked.path)
aifState.folderName=aifText(picked.path)
aifSync()
aifScheduleValidate()
}).catch((error)=>aifShowProblems(aifMergeProblems([],[aifMessage(error,"The folder could not be chosen.")],[]),true))
}
function aifReadSecret(id){const el=aifEl(id);return el?el.value:""}
function aifClearSecrets(){["aifPin","aifPassword","aifPasswordConfirm"].forEach((id)=>{const el=aifEl(id);if(el)el.value=""})}
function aifSetJobUi(active){
aifShow("aifStartBtn",!active)
aifShow("aifCancelBtn",active)
const start=aifEl("aifStartBtn");if(start)start.disabled=!!active
const cancel=aifEl("aifCancelBtn");if(cancel)cancel.disabled=!active
}
function aifDoStart(){
const form=aifState.form
if(!form)return
const secrets={pin:aifReadSecret("aifPin"),password:aifReadSecret("aifPassword"),confirm:aifReadSecret("aifPasswordConfirm"),needsPin:aifNeedsPin(form,aifState.catalog,aifState.validation)}
const problems=aifMergeProblems(aifCheckForm(form,aifState.catalog,Object.assign({start:true},secrets)),[],[])
if(problems.errors.length){aifShowProblems(problems,true);aifSync();const field=aifFirstInvalidField(problems);if(field)aifFocusField(field);return}
aifSetBusy("aifStartBtn",true)
aifSetText("aifValidateStatus","Checking the settings before the export starts...")
aifInvoke(aifValidateCall(form,aifState.catalog)).then((check)=>{
aifState.validation=check||{}
const merged=aifMergeProblems([],aifList(check&&check.errors),aifList(check&&check.warnings))
aifShowProblems(merged,true)
if(!check||!check.valid){aifSetBusy("aifStartBtn",false);aifSync();const field=aifFirstInvalidField(merged);if(field)aifFocusField(field);return null}
if(check.needs_pin&&!secrets.pin){const pinProblem=aifMergeProblems([{field:"pin",message:"Encryption at rest is on, so a readable package needs your LOYA password."}],[],[]);aifShowProblems(pinProblem,true);aifSetBusy("aifStartBtn",false);aifSync();aifFocusField("pin");return null}
const spec=aifStartCall(form,aifState.catalog,Object.assign({},secrets,{needsPin:!!check.needs_pin}))
aifClearSecrets()
aifState.focusOnFinish=true
aifSetHtml("aifResult","")
return aifInvoke(spec).then((poll)=>{aifSetBusy("aifStartBtn",false);aifTrackJob(poll)})
}).catch((error)=>{
aifSetBusy("aifStartBtn",false)
aifClearSecrets()
const failed=aifMergeProblems([],[aifMessage(error,"The export could not start.")],[])
aifShowProblems(failed,true)
aifSync()
const field=aifFirstInvalidField(failed)
if(field)aifFocusField(field)
})
}
function aifStopPolling(){if(aifState.pollTimer){clearTimeout(aifState.pollTimer);aifState.pollTimer=null}}
function aifRenderProgress(poll){
const info=aifProgressInfo(poll)
aifShow("aifProgressBox",!!(poll&&poll.job_id))
const bar=aifEl("aifProgress")
if(bar){bar.value=info.percent;bar.setAttribute("aria-valuetext",info.percent+"%")}
aifSetText("aifProgressText",info.text,poll&&poll.state==="failed"?"error":"")
if(info.announce!==aifState.announced){aifState.announced=info.announce;aifSetText("aifProgressAnnounce",info.announce)}
return info
}
function aifTrackJob(poll){
const job=poll||{}
aifStopPolling()
aifState.job=job
const info=aifRenderProgress(job)
aifSetJobUi(info.active)
if(info.active){const token=aifState.token;aifState.pollTimer=setTimeout(()=>aifPollOnce(token),AIF_POLL_MS);return}
if(job.job_id&&aifState.finishedJob!==job.job_id)aifFinishJob(job)
}
function aifPollOnce(token){
aifState.pollTimer=null
if(token!==aifState.token||!aifState.job||!aifState.job.job_id)return
aifInvoke(aifPollCall(aifState.job.job_id)).then((poll)=>{if(token===aifState.token)aifTrackJob(poll)}).catch((error)=>{
if(token!==aifState.token)return
aifSetText("aifProgressText",aifMessage(error,"The export progress could not be read."),"error")
aifSetText("aifProgressAnnounce",aifMessage(error,"The export progress could not be read."))
aifSetJobUi(false)
})
}
function aifFinishJob(poll){
aifState.finishedJob=poll.job_id
aifSetHtml("aifResult",aifResultHtml(poll))
if(aifState.focusOnFinish){const result=aifEl("aifResult");if(result)result.focus()}
aifState.focusOnFinish=false
aifLoadCounts()
if(typeof document!=="undefined"&&typeof CustomEvent==="function")document.dispatchEvent(new CustomEvent("loya:ai-futures-job",{detail:poll}))
}
function aifDoCancel(){
const job=aifState.job
if(!job||!job.job_id)return
aifSetBusy("aifCancelBtn",true)
aifSetText("aifProgressText","Cancelling the export...")
aifInvoke(aifCancelCall(job.job_id)).catch((error)=>{aifSetText("aifProgressText",aifMessage(error,"The export could not be cancelled."),"error");aifSetBusy("aifCancelBtn",false)})
}
function aifReattach(){
const token=aifState.token
return aifInvoke(aifPollCall(null)).then((poll)=>{if(token===aifState.token&&poll&&poll.job_id&&poll.state!=="idle")aifTrackJob(poll)}).catch(()=>{})
}
function aifCheckPath(path,name){
aifSetText("aifPackageStatus","Checking "+name+"...")
return aifInvoke(aifValidatePackageCall(path)).then((report)=>{
aifSetHtml("aifPackageResult",aifPackageReportHtml(report,name))
aifSetText("aifPackageStatus",report&&report.valid?name+" passed the check.":name+" did not pass the check.",report&&report.valid?"ok":"error")
const result=aifEl("aifPackageResult")
if(result)result.focus()
})
}
function aifDoCheckPackage(kind){
aifInvoke(aifPickPackageCall(kind)).then((picked)=>{
if(!picked||!picked.path)return null
return aifCheckPath(picked.path,aifText(picked.name||picked.path))
}).catch((error)=>aifSetText("aifPackageStatus",aifMessage(error,"The package could not be checked."),"error"))
}
function aifDoCheckResult(){
const result=aifState.job&&aifState.job.result
if(!result||!result.path||result.encrypted)return
aifCheckPath(result.path,aifText(result.name||result.path)).catch((error)=>aifSetText("aifPackageStatus",aifMessage(error,"The package could not be checked."),"error"))
}
function aifChanged(){aifSync();aifScheduleValidate()}
const AIF_ACTIONS={aifRetryBtn:()=>aifRefresh(),aifSelectEligibleBtn:()=>{aifSelectEligible(aifState.form,aifState.catalog);aifChanged()},aifClearSourcesBtn:()=>{aifState.form.sources=[];aifChanged()},aifPreviewBtn:()=>aifDoPreview(),aifReviewLoadBtn:()=>{aifState.review.offset=0;aifLoadQueue()},aifApproveBtn:()=>aifDoDecide("approved"),aifRejectBtn:()=>aifDoDecide("rejected"),aifPendingBtn:()=>aifDoDecide("pending"),aifReviewPrevBtn:()=>aifPage(-1),aifReviewNextBtn:()=>aifPage(1),aifApproveSourceBtn:()=>aifDoApproveSource(),aifForgetBtn:()=>aifDoForget(),aifPickFolderBtn:()=>aifDoPickFolder(),aifValidateBtn:()=>aifRunValidate(true),aifStartBtn:()=>aifDoStart(),aifCancelBtn:()=>aifDoCancel(),aifCheckFolderBtn:()=>aifDoCheckPackage("folder"),aifCheckZipBtn:()=>aifDoCheckPackage("zip"),aifResultCheckBtn:()=>aifDoCheckResult()}
function aifOnClick(event){
const button=event.target&&event.target.closest?event.target.closest("button[id]"):null
if(!button||button.disabled||!aifState.root||!aifState.root.contains(button))return
const action=AIF_ACTIONS[button.id]
if(action&&(aifState.form||button.id==="aifRetryBtn"))action()
}
function aifOnChange(event){
const el=event.target
const form=aifState.form
const catalog=aifState.catalog
if(!el||!form||!el.dataset)return
const data=el.dataset
if("aifReview" in data){if(el.checked)aifState.review.selected.add(data.aifReview);else aifState.review.selected.delete(data.aifReview);aifSyncDecisionButtons();return}
if(el.id==="aifReviewAll"){aifState.review.items.forEach((item)=>{if(el.checked)aifState.review.selected.add(item.id);else aifState.review.selected.delete(item.id)});aifRenderQueue();const all=aifEl("aifReviewAll");if(all)all.focus();return}
if(el.id==="aifReviewFilter"){aifState.review.status=el.value;aifState.review.offset=0;aifState.review.selected=new Set();aifLoadQueue();return}
if(data.aifPurpose){if(el.checked)aifApplyPurpose(form,data.aifPurpose,catalog)}
else if(data.aifList==="sources")aifToggleSource(form,el.value,el.checked,catalog)
else if(data.aifList==="profiles")aifToggleProfile(form,el.value,el.checked)
else if(data.aifList==="excluded_licenses")aifToggleLicense(form,el.value,el.checked)
else if(data.aifFormat){const parts=data.aifFormat.split(":");aifToggleNested(form,"optional_formats",parts[0],parts[1],el.checked)}
else if(data.aifFramework){const parts=data.aifFramework.split(":");aifToggleNested(form,"frameworks",parts[0],parts[1],el.checked)}
else if(data.aifField==="include_review")aifSetIncludeReview(form,el.checked,catalog)
else if(data.aifField){if(el.type==="radio"&&!el.checked)return;aifSetField(form,data.aifField,el.type==="checkbox"?el.checked:el.value)}
else return
if(data.aifField==="dataset_key"){aifLoadCounts();aifState.review.selected=new Set();aifScopeChanged()}
aifChanged()
}
function aifOnInput(event){
const el=event.target
if(!el||!el.dataset||!el.dataset.aifField||el.type==="checkbox"||el.type==="radio"||!aifState.form)return
aifSetField(aifState.form,el.dataset.aifField,el.value)
aifScheduleValidate()
}
function aifOnKeydown(event){
if(event.key==="Enter"&&event.target&&event.target.id==="aifSampleSize"){event.preventDefault();aifDoPreview()}
}
function aifWire(root){
root.addEventListener("click",aifOnClick)
root.addEventListener("change",aifOnChange)
root.addEventListener("input",aifOnInput)
root.addEventListener("keydown",aifOnKeydown)
}
function aifRefresh(){
const token=aifState.token
aifSetText("aifCatalogStatus","Loading sources and profiles...")
aifShow("aifRetryRow",false)
return aifInvoke(aifCatalogCall()).then((catalog)=>{
if(token!==aifState.token)return
const first=!aifState.catalog
aifState.catalog=catalog||{}
if(!aifState.form)aifState.form=aifDefaultForm(aifState.catalog)
else aifState.form.sources=aifOrderSources(aifState.form.sources,aifState.catalog,aifState.form.include_review)
aifRenderCatalog()
aifSyncValues()
aifSync()
aifShow("aifBody",true)
aifSetText("aifCatalogStatus",aifCatalogLine(aifState.catalog))
aifLoadCounts()
aifScheduleValidate()
aifReattach()
if(typeof document!=="undefined"&&typeof CustomEvent==="function")document.dispatchEvent(new CustomEvent("loya:ai-futures-ready",{detail:{root:aifState.root,first}}))
}).catch((error)=>{
if(token!==aifState.token)return
aifSetText("aifCatalogStatus",aifMessage(error,"AI Futures could not be loaded."),"error")
aifShow("aifRetryRow",true)
})
}
function aifMount(root){
if(!root)return Promise.resolve()
if(aifState.root===root&&aifState.mounted&&root.querySelector("#aifApp"))return aifRefresh()
const token=++aifState.token
aifStopPolling()
aifState.root=root
aifState.mounted=false
return fetch(AIF_FRAGMENT_URL).then((response)=>response.text()).then((html)=>{
if(token!==aifState.token)return null
root.innerHTML=html
aifWire(root)
aifState.mounted=true
return aifRefresh()
}).catch(()=>{if(token===aifState.token)root.textContent="AI Futures could not be loaded."})
}
function aifGetSettings(){return aifState.form?aifSettingsPayload(aifState.form,aifState.catalog):null}
function aifApplySettings(config){
if(!aifState.catalog||!aifState.root)return false
const folder=aifState.form?aifState.form.output.folder:""
aifState.form=aifFormFromSettings(config,aifState.catalog)
aifState.form.output.folder=folder
aifState.review.selected=new Set();aifState.review.offset=0;aifState.review.items=[];aifState.review.total=0
aifRenderQueue()
aifSetText("aifReviewStatus","Review scope "+(aifText(aifState.form.dataset_key).trim()||"adhoc")+". Load the queue to see its records.")
aifScopeChanged()
aifSyncValues()
aifSync()
aifScheduleValidate()
aifLoadCounts()
return true
}
function aifScopeChanged(){if(typeof document!=="undefined"&&typeof CustomEvent==="function")document.dispatchEvent(new CustomEvent("loya:ai-futures-scope",{detail:{dataset_key:aifText(aifState.form&&aifState.form.dataset_key).trim()||"adhoc"}}))}
function aifSlot(name){return aifState.root?aifState.root.querySelector('[data-aif-slot="'+name+'"]'):null}
if(typeof module!=="undefined"&&module.exports)module.exports={AIF_SETTINGS_KEYS,AIF_BRIDGE_METHODS,AIF_PURPOSES,AIF_FIELDS,AIF_POLL_MS,AIF_SOURCE_LABELS,aifEsc,aifSplitList,aifWholeOrText,aifRatio,aifPercentText,aifExpandProfiles,aifOrderSources,aifOrderProfiles,aifPurposeFor,aifDefaultForm,aifGetField,aifSetField,aifApplyPurpose,aifToggleProfile,aifToggleSource,aifSetIncludeReview,aifSelectEligible,aifToggleLicense,aifToggleNested,aifSettingsPayload,aifFormFromSettings,aifFieldFor,aifCheckForm,aifMergeProblems,aifProblemsByField,aifFirstInvalidField,aifValidationHtml,aifValidationLine,aifCall,aifCatalogCall,aifValidateCall,aifPreviewCall,aifReviewQueueCall,aifDecideCall,aifApproveSourceCall,aifReviewCountsCall,aifForgetCall,aifPickFolderCall,aifStartCall,aifPollCall,aifCancelCall,aifPickPackageCall,aifValidatePackageCall,aifNeedsPin,aifProgressInfo,aifPurposeListHtml,aifProfileListHtml,aifSourceListHtml,aifExcludedHtml,aifFormatListHtml,aifFrameworkListHtml,aifLicenseListHtml,aifPreviewSummaryHtml,aifPreviewRecordsHtml,aifReviewListHtml,aifQueueLine,aifPageInfo,aifDecideLine,aifCountsLine,aifCatalogLine,aifPackageReportHtml,aifChangesHtml,aifResultHtml}
