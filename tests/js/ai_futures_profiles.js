const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const A=require(path.join(ROOT,"UI","js","components","ai-futures.js"))
const P=require(path.join(ROOT,"UI","js","components","ai-futures-profiles.js"))
const SRC=read("UI","js","components","ai-futures-profiles.js")
const FRAGMENT=read("UI","pages","ai-futures-profiles.html")
const MAIN_HTML=read("UI","windows","main.html")
const BRIDGE_SRC=read("UI","js","bridge.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function clone(value){return JSON.parse(JSON.stringify(value))}
const XSS='"><img src=x onerror="alert(1)"><script>alert(2)</script>'
const CATALOG={sources:[{key:"db:Notes",classification:"eligible",opt_in:false,reason:"Notes.",record_types:["note"],licenses:["user-content"],children:["db:NoteTargets"]},{key:"db:Commands",classification:"eligible",opt_in:false,reason:"Commands.",record_types:["command"],licenses:["user-content"],children:[]}],profiles:[{id:"rag",label:"RAG knowledge",installed:true,optional_formats:[],frameworks:[]},{id:"sft",label:"Supervised fine tuning",installed:true,optional_formats:[],frameworks:[]}],licenses:[{id:"user-content",name:"User content"}],defaults:{dataset_key:"adhoc",dataset_name:"LOYA dataset",dataset_version:"1.0.0",split:{seed:42,ratios:[0.8,0.1,0.1]},chunk:{tokens:800,overlap:100},limits:{max_records:500000,max_rows:300000,max_memory_mb:512},output:{mode:"folder"}},limit_bounds:{max_records:[1,5000000],max_rows:[1,3000000],max_memory_mb:[16,8192]},encryption_at_rest:false}
const TOP_KEYS=["dataset_key","dataset_name","dataset_version","base_version","profiles","sources","include_review","options","split","chunk","include_utilities","output","limits"]
const UID="0123456789abcdef"
const STORED_FOLDER="C:/datasets/stored"
const PICKED_FOLDER="C:/datasets/picked"
const FORM_SETTINGS=A.aifSettingsPayload(A.aifDefaultForm(CATALOG),CATALOG)
const STORED_SETTINGS=Object.assign(clone(FORM_SETTINGS),{dataset_key:"profile-"+UID,base_version:null,output:{mode:"zip",folder:STORED_FOLDER}})
const SUMMARY={id:UID,name:"Web lab",dataset_key:"profile-"+UID,dataset_name:"Web lab",dataset_version:"1.0.0",profiles:["rag"],sources:["db:Notes","db:NoteTargets"],output_mode:"zip",output_folder:STORED_FOLDER,key_store:"encrypted",pseudonyms_stable:true,key_created_at:"2026-11-28T10:00:00+00:00",created_at:"2026-11-28T10:00:00+00:00",updated_at:"2026-11-28T10:00:00+00:00",last_export:{export_id:"aif-00000000000000a1",dataset_version:"1.0.1",base_version:"1.0.0",state:"done",finished_at:"2026-11-28T11:00:00+00:00"},next_version:"1.0.2",next_base_version:"1.0.1"}
const DETAIL=Object.assign(clone(SUMMARY),{settings:STORED_SETTINGS,valid:true,errors:[]})
const ENTRY={export_id:"aif-00000000000000a1",profile_id:UID,dataset_key:"profile-"+UID,dataset_name:"Web lab",dataset_version:"1.0.1",base_version:"1.0.0",profiles:["rag"],state:"done",counts:{source:12,approved:10,exported:40,skipped:2,quarantined:0,duplicate:1},splits:{train:32,validation:4,test:4},files:9,token_estimate:5000,deletions:1,changes:{base_version:"1.0.0",added:2,changed:1,unchanged:7,deleted:1},manifest_sha256:"ab".repeat(32),output_name:"web-lab-v1.0.1.zip",output_path:"C:/datasets/stored/web-lab-v1.0.1.zip",output_mode:"zip",encrypted:false,message:"The dataset package is ready.",started_at:"2026-11-28T10:59:00+00:00",finished_at:"2026-11-28T11:00:00+00:00"}
function unknownKeys(value,allowed){return Object.keys(value||{}).filter((key)=>!allowed.includes(key)).sort()}
function strictSettings(settings){
if(!settings||typeof settings!=="object"||Array.isArray(settings))throw new Error("settings must be an object")
const top=unknownKeys(settings,TOP_KEYS);if(top.length)throw new Error("Unknown export settings: "+top.join(", "))
if(unknownKeys(settings.output,["mode","folder"]).length)throw new Error("output keys")
if(settings.output&&!["folder","zip","encrypted"].includes(settings.output.mode))throw new Error("Choose a folder, a ZIP file or an encrypted package.")
if(settings.base_version!==undefined&&settings.base_version!==null&&!/^\d+\.\d+\.\d+$/.test(settings.base_version))throw new Error("A base version looks like 1.0.0.")
return settings
}
function strictOverrides(overrides,state){
if(overrides===null||overrides===undefined)return
if(typeof overrides!=="object"||Array.isArray(overrides))throw new Error("overrides must be an object")
const bad=unknownKeys(overrides,P.AIFP_OVERRIDE_KEYS);if(bad.length)throw new Error("Unknown export choices: "+bad.join(", "))
if(overrides.incremental!==undefined&&typeof overrides.incremental!=="boolean")throw new Error("incremental is a boolean")
if(overrides.output!==undefined){if(unknownKeys(overrides.output,["mode","folder"]).length)throw new Error("output keys");if(overrides.output.folder&&!state.picked.includes(overrides.output.folder))throw new Error("Choose the output folder for the dataset package again.")}
if(overrides.dataset_version!==undefined&&!/^\d+\.\d+\.\d+$/.test(overrides.dataset_version))throw new Error("A dataset version looks like 1.0.0.")
}
function makeFakeBridge(state){
const calls=[]
const record=(name,args)=>calls.push({name,args:clone(args)})
const api={
profiles_list(){record("profiles_list",[]);return {profiles:[SUMMARY]}},
profile_get(profileId){record("profile_get",[profileId]);if(profileId!==UID)throw new Error("That export profile no longer exists.");return clone(DETAIL)},
profile_save(profile){record("profile_save",[profile]);if(unknownKeys(profile,["id","name","settings"]).length)throw new Error("unknown profile keys");if(profile.id!==undefined&&!/^[0-9a-f]{16}$/.test(profile.id))throw new Error("That is not an AI Futures export profile id.");if(!profile.name||profile.name.length>80)throw new Error("Give the export profile a name.");strictSettings(profile.settings);const folder=profile.settings.output&&profile.settings.output.folder;if(folder&&!state.picked.includes(folder)&&!(profile.id===UID&&folder===STORED_FOLDER))throw new Error("Choose the output folder for this export profile again.");return Object.assign(clone(DETAIL),{id:profile.id||UID,name:profile.name})},
profile_delete(profileId,forgetData){record("profile_delete",[profileId,forgetData]);if(typeof forgetData!=="boolean")throw new Error("forget_data is a boolean");return {deleted:true,id:profileId,history_forgotten:forgetData?2:0,split_assignments:forgetData?5:0,reviews_forgotten:forgetData?7:0}},
start_from_profile(profileId,overrides,pin,password){record("start_from_profile",[profileId,overrides,pin,password]);strictOverrides(overrides,state);return {job_id:"aif-00000000000000b2",state:"starting",active:true,percent:0}},
history_list(filters){record("history_list",[filters]);if(unknownKeys(filters,P.AIFP_FILTER_KEYS).length)throw new Error("unknown filters");if(filters.state!==undefined&&!["done","cancelled","locked","failed"].includes(filters.state))throw new Error("Show done, cancelled, locked or failed exports.");if(!(filters.limit>=1&&filters.limit<=200)||filters.offset<0)throw new Error("The page size is 1 to 200 and the start is zero or more.");return {items:[ENTRY],total:1,offset:filters.offset,limit:filters.limit}},
history_get(exportId){record("history_get",[exportId]);return Object.assign(clone(ENTRY),{settings:STORED_SETTINGS,records:{total:10,by_split:{train:8,validation:1,test:1}}})},
history_forget(exportId,datasetKey){record("history_forget",[exportId,datasetKey]);if(!!exportId===!!datasetKey)throw new Error("Choose the export or the dataset to forget.");return exportId?{forgotten:1,split_assignments:0}:{forgotten:3,split_assignments:9}},
history_repeat(exportId,overrides,pin,password){record("history_repeat",[exportId,overrides,pin,password]);strictOverrides(overrides,state);return {job_id:"aif-00000000000000b3",state:"starting",active:true,percent:0}},
validate(settings){record("validate",[settings]);strictSettings(settings);return {valid:true,errors:[],warnings:[],needs_pin:!!state.needsPin&&settings.output.mode!=="encrypted",needs_password:settings.output.mode==="encrypted",settings:{},package_name:"web-lab-v1.0.2.zip"}},
pick_output_folder(){record("pick_output_folder",[]);state.picked.push(PICKED_FOLDER);return {path:PICKED_FOLDER,name:"picked"}},
validate_package(pathValue){record("validate_package",[pathValue]);return {valid:true,exit_code:0,checked_files:9,checked_rows:40,problems:0,warnings:0,issues:[]}},
}
const fakeWindow={pywebview:{api:{aiFutures:api}},addEventListener(){}}
const bridgeCall=new Function("window",BRIDGE_SRC+";return bridgeCall")(fakeWindow)
return {calls,invoke:(spec)=>bridgeCall(spec.method,spec.args)}
}
eq("new profile payload has no id and a clean name",P.aifpProfileSaveCall(null,"  Web   lab ",FORM_SETTINGS),{method:"aiFutures.profile_save",args:[{name:"Web lab",settings:FORM_SETTINGS}]})
eq("saved profile payload starts with its id",Object.keys(P.aifpProfileSaveCall(UID,"Web lab",FORM_SETTINGS).args[0]),["id","name","settings"])
const saveSettings=P.aifpSaveSettings(Object.assign(clone(FORM_SETTINGS),{base_version:"1.0.0"}),STORED_FOLDER)
check("saving drops the base version",!("base_version" in saveSettings))
eq("saving keeps the stored folder when none was picked",saveSettings.output,{mode:"folder",folder:STORED_FOLDER})
eq("saving keeps a picked folder",P.aifpSaveSettings(Object.assign(clone(FORM_SETTINGS),{output:{mode:"zip",folder:PICKED_FOLDER}}),STORED_FOLDER).output,{mode:"zip",folder:PICKED_FOLDER})
eq("saving without any folder sends the mode only",P.aifpSaveSettings(FORM_SETTINGS,"").output,{mode:"folder"})
eq("the form settings are not changed by saving",FORM_SETTINGS.output,{mode:"folder"})
eq("incremental overrides",P.aifpOverrides({version:" 1.0.2 ",incremental:true,base:"1.0.1",mode:"zip",folder:""}),{dataset_version:"1.0.2",incremental:true,base_version:"1.0.1",output:{mode:"zip"}})
eq("full overrides never send a base",P.aifpOverrides({version:"",incremental:false,base:"1.0.1",mode:"encrypted",folder:PICKED_FOLDER}),{incremental:false,output:{mode:"encrypted",folder:PICKED_FOLDER}})
eq("unknown modes fall back to folder",P.aifpOverrides({mode:"tar"}).output,{mode:"folder"})
check("overrides only use contract keys",[P.aifpOverrides({version:"2.0.0",incremental:true,base:"1.0.0",mode:"zip",folder:"x"}),P.aifpOverrides({})].every((value)=>Object.keys(value).every((key)=>P.AIFP_OVERRIDE_KEYS.includes(key))))
eq("the override keys match the S37 contract",P.AIFP_OVERRIDE_KEYS,["dataset_version","base_version","incremental","output"])
const effective=P.aifpEffectiveSettings(STORED_SETTINGS,P.aifpOverrides({version:"",incremental:true,base:"1.0.1",mode:"folder"}),STORED_FOLDER,"1.0.2")
eq("effective settings for the check",[effective.dataset_version,effective.base_version,effective.output],["1.0.2","1.0.1",{mode:"folder",folder:STORED_FOLDER}])
check("effective settings pass the strict bridge",(()=>{try{strictSettings(effective);return true}catch(error){return false}})())
eq("a full export is checked without a base",P.aifpEffectiveSettings(STORED_SETTINGS,P.aifpOverrides({version:"3.0.0",incremental:false,mode:"zip",folder:PICKED_FOLDER}),STORED_FOLDER,"1.0.2").base_version,null)
eq("a picked folder wins in the check",P.aifpEffectiveSettings(STORED_SETTINGS,P.aifpOverrides({mode:"zip",folder:PICKED_FOLDER}),STORED_FOLDER,"").output.folder,PICKED_FOLDER)
eq("the stored settings are not changed",STORED_SETTINGS.base_version,null)
eq("export checks",[P.aifpCheckExport({version:"1.0",incremental:false,mode:"folder"},{defaultFolder:STORED_FOLDER}),P.aifpCheckExport({version:"1.0.1",incremental:true,base:"1.0.1",mode:"folder"},{defaultFolder:STORED_FOLDER}),P.aifpCheckExport({incremental:true,base:"",mode:"folder"},{defaultFolder:STORED_FOLDER}),P.aifpCheckExport({mode:"folder"},{}),P.aifpCheckExport({mode:"encrypted",folder:"x"},{password:"short",confirm:"short"}),P.aifpCheckExport({mode:"encrypted",folder:"x"},{password:"long enough",confirm:"long enougH"}),P.aifpCheckExport({mode:"zip",folder:"x"},{needsPin:true}),P.aifpCheckExport({mode:"zip",folder:"x"},{needsPin:true,pin:"1234"}),P.aifpCheckExport({version:"1.0.2",incremental:true,base:"1.0.1",mode:"encrypted"},{defaultFolder:"x",password:"long enough",confirm:"long enough"})],[["A dataset version looks like 1.0.0."],["The new dataset version must be higher than its base version."],["Choose the base version of an incremental export, or export in full."],["Choose the folder the dataset package is written to."],["The export password must be at least 8 characters."],["The two passwords do not match."],["Encryption at rest is on, so a readable package needs your LOYA password."],[],[]])
eq("names are checked like the service",[P.aifpCheckName("  ",[],null),P.aifpCheckName("x".repeat(81),[],null),P.aifpCheckName("web LAB",[SUMMARY],null),P.aifpCheckName("web LAB",[SUMMARY],UID),P.aifpCheckName("Other",[SUMMARY],null)],["Give the export profile a name.","An export profile name has at most 80 characters.","Another export profile already has that name.","",""])
eq("history filters are cleaned",P.aifpHistoryListCall({dataset_key:"profile-"+UID,state:"weird",limit:999,offset:-4,extra:1}).args,[{dataset_key:"profile-"+UID,limit:20,offset:0}])
eq("history filters keep a state and a page",P.aifpHistoryListCall({state:"done",limit:200,offset:40}).args,[{state:"done",limit:200,offset:40}])
eq("forget one export",P.aifpHistoryForgetCall("aif-00000000000000a1").args,["aif-00000000000000a1",null])
eq("forget a dataset",P.aifpHistoryForgetDatasetCall("profile-"+UID).args,[null,"profile-"+UID])
eq("delete keeps the data unless asked",[P.aifpProfileDeleteCall(UID).args,P.aifpProfileDeleteCall(UID,"yes").args,P.aifpProfileDeleteCall(UID,true).args],[[UID,false],[UID,false],[UID,true]])
const zip=P.aifpOverrides({mode:"zip"})
const encrypted=P.aifpOverrides({mode:"encrypted"})
eq("secrets: a readable export sends only the pin when needed",[P.aifpStartFromProfileCall(UID,zip,{pin:"1234",password:"long password",needsPin:true}).args.slice(2),P.aifpStartFromProfileCall(UID,zip,{pin:"1234",needsPin:false}).args.slice(2)],[["1234",null],[null,null]])
eq("secrets: an encrypted export sends only the password",P.aifpHistoryRepeatCall("aif-00000000000000a1",encrypted,{pin:"1234",password:"long password",needsPin:true}).args.slice(2),[null,"long password"])
eq("versions",[P.aifpBumpVersion("1.2.9"),P.aifpBumpVersion("x"),P.aifpCompareVersions("1.10.0","1.9.9")>0,P.aifpDoneVersions([{state:"done",dataset_version:"1.0.0"},{state:"failed",dataset_version:"9.0.0"},{state:"done",dataset_version:"1.10.0"},{state:"done",dataset_version:"1.9.0"},{state:"done",dataset_version:"1.9.0"},{state:"done",dataset_version:"bad"}])],["1.2.10","",true,["1.10.0","1.9.0","1.0.0"]])
const box=P.aifpBoxFor("profile",SUMMARY,DETAIL,[ENTRY,Object.assign(clone(ENTRY),{dataset_version:"1.0.0"})])
eq("a profile export suggests next version and base",[box.version,box.base,box.incremental,box.mode,box.defaultFolder,box.versions],["1.0.2","1.0.1",true,"zip",STORED_FOLDER,["1.0.1","1.0.0"]])
eq("without finished exports the export is full",[P.aifpBoxFor("profile",Object.assign(clone(SUMMARY),{next_base_version:null}),DETAIL,[]).incremental,P.aifpBoxFor("profile",Object.assign(clone(SUMMARY),{next_base_version:null}),DETAIL,[]).base],[false,""])
const repeatBox=P.aifpBoxFor("repeat",Object.assign(clone(ENTRY),{settings:STORED_SETTINGS}),null,[ENTRY])
eq("a repeat suggests the next free version",[repeatBox.version,repeatBox.suggested,repeatBox.base,repeatBox.defaultFolder,repeatBox.id],["","1.0.2","1.0.1",STORED_FOLDER,ENTRY.export_id])
check("the box intro names the finished versions",P.aifpBoxIntro(box).includes("Finished versions: 1.0.1, 1.0.0.")&&P.aifpBoxIntro(P.aifpBoxFor("profile",SUMMARY,DETAIL,[])).includes("this export is full"))
const sessionProfile=Object.assign(clone(SUMMARY),{key_store:"session",pseudonyms_stable:false})
const warnings=P.aifpWarnings(sessionProfile,Object.assign(clone(DETAIL),{key_store:"session",pseudonyms_stable:false,valid:false,errors:["Choose at least one source to export."]}))
eq("warnings for a broken session profile",warnings.map((item)=>item.kind),["error","warn"])
check("the session warning suggests encryption at rest",/encryption at rest/.test(warnings[1].text)&&/change after a lock or a restart/.test(warnings[1].text))
eq("a keyring profile gets a note",P.aifpWarnings(Object.assign(clone(SUMMARY),{key_store:"keyring"}),null).map((item)=>item.kind),["note"])
eq("a stable valid profile has no warnings",P.aifpWarnings(SUMMARY,DETAIL),[])
const noRaw=(name,html)=>check(name,!/<img|<script/i.test(html),html.slice(0,200))
const hostileProfile=Object.assign(clone(sessionProfile),{name:XSS,dataset_name:XSS,output_folder:XSS,profiles:[XSS]})
const profilesHtml=P.aifpProfilesTableHtml([hostileProfile,SUMMARY],{[UID]:Object.assign(clone(DETAIL),{valid:false,errors:[XSS]})},UID)
noRaw("profiles table escapes",profilesHtml)
noRaw("warnings escape",P.aifpWarningsHtml([{kind:"warn",text:XSS}]))
check("profiles table marks the profile in use and its state",profilesHtml.includes("In use")&&profilesHtml.includes("Settings need a fix")&&profilesHtml.includes("Pseudonyms change after a lock"))
check("profile actions are labelled buttons",(profilesHtml.match(/<button type="button" class="set-btn" data-aifp-(use|export)="[^"]+" aria-label="[^"]+">/g)||[]).length===4)
check("profiles table shows next version and base",P.aifpProfilesTableHtml([SUMMARY],{},null).includes("Version 1.0.2 on base 1.0.1")&&P.aifpProfilesTableHtml([SUMMARY],{[UID]:DETAIL},null).includes("Valid"))
check("empty profiles say how to start",/No export profiles yet/.test(P.aifpProfilesTableHtml([],{},null)))
eq("last export text",[P.aifpLastExportText(SUMMARY),P.aifpLastExportText({last_export:null})],["Version 1.0.1 on base 1.0.0, 2026-11-28 11:00","Never exported"])
const historyHtml=P.aifpHistoryTableHtml([ENTRY,Object.assign(clone(ENTRY),{export_id:"aif-00000000000000a2",state:"failed",message:XSS,output_path:null,changes:null,dataset_name:XSS,output_name:null}),Object.assign(clone(ENTRY),{export_id:"aif-00000000000000a3",encrypted:true,output_mode:"encrypted",changes:null,base_version:null})])
noRaw("history table escapes",historyHtml)
;["Name","Version","Base","State","Finished","Counts","Splits","Deletions","Changes","Manifest SHA-256","Output"].forEach((column)=>check("history column "+column,historyHtml.includes('<th scope="col">'+column+"</th>")))
check("history shows counts, splits and changes",historyHtml.includes("12 read, 10 approved, 40 rows, 2 skipped, 0 quarantined, 1 duplicates")&&historyHtml.includes("train 32, validation 4, test 4")&&historyHtml.includes("2 added, 1 changed, 7 unchanged, 1 deleted")&&historyHtml.includes("ab".repeat(32))&&historyHtml.includes("web-lab-v1.0.1.zip"))
eq("only finished readable exports can be validated",(historyHtml.match(/data-aifh-validate="([^"]+)"/g)||[]),['data-aifh-validate="aif-00000000000000a1"'])
eq("every export can be repeated and forgotten",[(historyHtml.match(/data-aifh-repeat=/g)||[]).length,(historyHtml.match(/data-aifh-forget=/g)||[]).length],[3,3])
check("a full export says so",historyHtml.includes("Full export"))
check("empty history says so",/No exports in the history yet/.test(P.aifpHistoryTableHtml([])))
eq("changes text",[P.aifpChangesText(null),P.aifpChangesText({}),P.aifpChangesText({base_version:"1.0.0",added:1})],["Full export","Full export","1 added, 0 changed, 0 unchanged, 0 deleted"])
eq("dataset filter options",P.aifpDatasetOptions([SUMMARY],[{dataset_key:"client.a"}],"","adhoc").map((option)=>option.value),["","adhoc","profile-"+UID,"client.a"])
check("dataset options escape",!/<img/.test(P.aifpOptionsHtml([{value:XSS,label:XSS}],"")))
eq("history paging",[P.aifpPageInfo({total:45,offset:20}).text,P.aifpPageInfo({total:45,offset:20}).hasNext,P.aifpPageInfo({total:0,offset:0}).hasPrevious],["Page 2 of 3",true,false])
const changesHtml=A.aifChangesHtml({base_version:"1.0.0",added:2,changed:1,unchanged:7,deleted:1})
check("the job result lists added, changed, unchanged and deleted",["Added","Changed","Unchanged","Deleted"].every((label)=>changesHtml.includes(label))&&changesHtml.includes("Changes since version 1.0.0")&&changesHtml.includes("<td>7</td>"))
check("a full job result says there is no change list",A.aifChangesHtml(null).includes("Full export"))
check("the job result includes the changes",A.aifResultHtml({job_id:"j",state:"done",result:{name:"x",path:"p",mode:"folder",counts:{},changes:{base_version:"1.0.0",added:1,changed:0,unchanged:0,deleted:3}}}).includes("Changes since version 1.0.0"))
noRaw("the change list escapes",A.aifChangesHtml({base_version:XSS}))
async function bridgeFlow(){
const state={picked:[],needsPin:false}
const fake=makeFakeBridge(state)
const listed=await fake.invoke(P.aifpProfilesListCall())
eq("profiles come through bridgeCall",listed.profiles[0].id,UID)
await fake.invoke(P.aifpProfileGetCall(UID))
await fake.invoke(P.aifpProfileSaveCall(null,"Web lab",FORM_SETTINGS))
await fake.invoke(P.aifpProfileSaveCall(UID,"Web lab",P.aifpSaveSettings(FORM_SETTINGS,STORED_FOLDER)))
await fake.invoke(P.aifpProfileSaveCall(UID,"Renamed",DETAIL.settings))
const picked=await fake.invoke(P.aifpPickFolderCall())
const profileOverrides=P.aifpOverrides({version:"1.0.2",incremental:true,base:"1.0.1",mode:"zip",folder:picked.path})
await fake.invoke(P.aifpValidateCall(P.aifpEffectiveSettings(DETAIL.settings,profileOverrides,STORED_FOLDER,"1.0.2")))
await fake.invoke(P.aifpStartFromProfileCall(UID,profileOverrides,{pin:"1234",needsPin:false}))
await fake.invoke(P.aifpHistoryListCall({dataset_key:"profile-"+UID,state:"done",limit:200,offset:0}))
const entry=await fake.invoke(P.aifpHistoryGetCall(ENTRY.export_id))
await fake.invoke(P.aifpHistoryRepeatCall(entry.export_id,P.aifpOverrides({incremental:false,mode:"encrypted"}),{password:"long password",needsPin:true}))
await fake.invoke(P.aifpValidatePackageCall(ENTRY.output_path))
await fake.invoke(P.aifpHistoryForgetCall(ENTRY.export_id))
await fake.invoke(P.aifpHistoryForgetDatasetCall("profile-"+UID))
const deleted=await fake.invoke(P.aifpProfileDeleteCall(UID,true))
eq("delete and forget reports what was forgotten",[deleted.history_forgotten,deleted.split_assignments,deleted.reviews_forgotten],[2,5,7])
const byName=(name)=>fake.calls.filter((call)=>call.name===name)
eq("profile saves",byName("profile_save").map((call)=>[call.args[0].id||null,call.args[0].name,call.args[0].settings.output]),[[null,"Web lab",{mode:"folder"}],[UID,"Web lab",{mode:"folder",folder:STORED_FOLDER}],[UID,"Renamed",{mode:"zip",folder:STORED_FOLDER}]])
eq("start from profile arguments",byName("start_from_profile")[0].args,[UID,{dataset_version:"1.0.2",incremental:true,base_version:"1.0.1",output:{mode:"zip",folder:PICKED_FOLDER}},null,null])
eq("repeat arguments",byName("history_repeat")[0].args,[ENTRY.export_id,{incremental:false,output:{mode:"encrypted"}},null,"long password"])
eq("history forget arguments",byName("history_forget").map((call)=>call.args),[[ENTRY.export_id,null],[null,"profile-"+UID]])
eq("validate package argument",byName("validate_package")[0].args,[ENTRY.output_path])
check("every settings object only uses contract keys",byName("validate").concat(byName("profile_save")).every((call)=>Object.keys(call.name==="validate"?call.args[0]:call.args[0].settings).every((key)=>TOP_KEYS.includes(key))))
const refused=async(spec,pattern,name)=>{let error=null;try{await fake.invoke(spec)}catch(caught){error=caught}check(name,!!error&&pattern.test(error.message),error&&error.message)}
await refused({method:"aiFutures.start_from_profile",args:[UID,{dataset_version:"1.0.2",purpose:"x"},null,null]},/Unknown export choices: purpose/,"the fake bridge refuses unknown export choices like S37")
await refused(P.aifpStartFromProfileCall(UID,P.aifpOverrides({mode:"zip",folder:"C:/never-picked"}),{}),/output folder/,"a folder that was not picked is refused")
await refused(P.aifpProfileSaveCall(UID,"Web lab",Object.assign(clone(FORM_SETTINGS),{purpose:"assistant"})),/Unknown export settings: purpose/,"the fake bridge refuses unknown settings")
await refused({method:"aiFutures.history_list",args:[{dataset_key:"x",extra:1}]},/unknown filters/,"the fake bridge refuses unknown filters")
await refused({method:"aiFutures.history_forget",args:[null,null]},/Choose the export or the dataset/,"forget needs one target")
}
const ids=(FRAGMENT.match(/\sid="([^"]+)"/g)||[]).map((match)=>match.slice(5,-1))
eq("fragment ids are unique",ids.filter((id,index)=>ids.indexOf(id)!==index),[])
check("fragment ids do not clash with the main page",ids.every((id)=>/^aif[ph]/.test(id)))
check("fragment has no inline style or script",!/style=|<style|<script|on[a-z]+="/i.test(FRAGMENT))
check("fragment uses only local icons",!/https?:|\/\//.test(FRAGMENT))
;(FRAGMENT.match(/icon-([a-z-]+)/g)||[]).forEach((match)=>check("icon exists: "+match,fs.existsSync(path.join(ROOT,"Assets","icons",match.slice(5)+".svg"))&&read("UI","css","components.css").includes("."+match+"{")))
const controls=FRAGMENT.match(/<(input|select|textarea)\b[^>]*>/g)||[]
const unlabelled=controls.filter((tag)=>{const id=(tag.match(/\sid="([^"]+)"/)||[])[1];if(/aria-label=/.test(tag))return false;if(id&&FRAGMENT.includes('for="'+id+'"'))return false;const at=FRAGMENT.indexOf(tag);const before=FRAGMENT.slice(0,at);return before.lastIndexOf("<label")<=before.lastIndexOf("</label>")})
eq("every control has a label",unlabelled,[])
check("buttons are typed",(FRAGMENT.match(/<button\b/g)||[]).length===(FRAGMENT.match(/<button type="button"/g)||[]).length)
;["aifpStatus","aifhStatus","aifpExportMsg"].forEach((id)=>check("live status "+id,new RegExp('id="'+id+'" role="status" aria-live="polite"').test(FRAGMENT)))
check("the export box offers incremental and full",/name="aifpKind" value="incremental"/.test(FRAGMENT)&&/name="aifpKind" value="full"/.test(FRAGMENT))
check("the export box offers every output mode",["folder","zip","encrypted"].every((mode)=>FRAGMENT.includes('name="aifpMode" value="'+mode+'"')))
check("the fragment says to save before review",/Save the profile before you review/.test(FRAGMENT))
const scriptIds=Array.from(new Set((SRC.match(/aifp(?:El|SetText|SetHtml|Show|Busy)\("([A-Za-z]+)"/g)||[]).map((match)=>match.slice(match.indexOf('"')+1,-1))))
check("the script uses many fragment ids",scriptIds.length>20,String(scriptIds.length))
eq("every id the script uses exists",scriptIds.filter((id)=>!ids.includes(id)),[])
const actions=(SRC.match(/^const AIFP_ACTIONS=\{.*\}$/m)||[""])[0].match(/[{,](aif[ph][A-Za-z]+):\(\)=>/g)||[]
check("every action button exists",actions.length>12&&actions.every((match)=>ids.includes(match.slice(1,-5))),JSON.stringify(actions))
eq("only the listed bridge methods are called",Array.from(new Set((SRC.match(/aifpCall\("([a-z_]+)"/g)||[]).map((match)=>match.slice(10,-1)))).sort(),P.AIFP_BRIDGE_METHODS.slice().sort())
eq("bridge calls go through one place",(SRC.match(/bridgeCall\(/g)||[]).length,1)
check("the S37 bridge methods are all used",["profiles_list","profile_get","profile_save","profile_delete","start_from_profile","history_list","history_get","history_forget","history_repeat"].every((name)=>P.AIFP_BRIDGE_METHODS.includes(name)))
const startSource=SRC.slice(SRC.indexOf("function aifpDoStart"),SRC.indexOf("function aifpDoPickFolder"))
check("secrets are cleared before the start call",startSource.indexOf("aifpClearSecrets()")>0&&startSource.indexOf("aifpClearSecrets()")<startSource.indexOf("aifpInvoke(spec)"))
check("secrets are never logged or stored",!/console\.|localStorage|sessionStorage/.test(SRC))
check("no inline styles in rendered markup",!/style=|\.style\./.test(SRC))
check("the history refreshes after every export",/addEventListener\("loya:ai-futures-job",aifpOnJob\)/.test(SRC))
check("the panel mounts when AI Futures is ready",/addEventListener\("loya:ai-futures-ready"/.test(SRC))
check("profile settings drive preview and review through the form",/aifApplySettings\(detail\.settings\)/.test(SRC))
const mainIndex=(name)=>MAIN_HTML.indexOf(name)
check("main window loads the profiles script after AI Futures and before settings",mainIndex('<script src="../js/components/ai-futures-profiles.js"></script>')>mainIndex('<script src="../js/components/ai-futures.js"></script>')&&mainIndex('<script src="../js/components/ai-futures-profiles.js"></script>')<mainIndex('<script src="../js/pages/settings.js"></script>'))
eq("main window loads it once",MAIN_HTML.split('<script src="../js/components/ai-futures-profiles.js"></script>').length,2)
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
