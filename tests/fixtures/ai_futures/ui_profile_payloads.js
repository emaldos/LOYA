const fs=require("fs")
const path=require("path")
const UI=path.resolve(__dirname,"..","..","..","UI","js","components")
const A=require(path.join(UI,"ai-futures.js"))
const P=require(path.join(UI,"ai-futures-profiles.js"))
const catalog=JSON.parse(fs.readFileSync(process.argv[2],"utf8"))
const folder=process.argv[3]
const uid="0000000000000000"
const form=A.aifDefaultForm(catalog)
form.dataset_name="UI test profile"
form.output.folder=folder
const settings=A.aifSettingsPayload(form,catalog)
const withoutFolder=A.aifSettingsPayload(Object.assign(A.aifDefaultForm(catalog),{dataset_name:"UI test profile"}),catalog)
const stored=Object.assign({},settings,{dataset_key:"profile-"+uid,base_version:null})
const full=P.aifpOverrides({version:"",incremental:false,base:"",mode:"folder",folder:""})
const incremental=P.aifpOverrides({version:"1.1.0",incremental:true,base:"1.0.0",mode:"zip",folder})
const output={create:P.aifpProfileSaveCall(null,"  UI   test profile ",settings),save:P.aifpProfileSaveCall(uid,"UI test profile",P.aifpSaveSettings(withoutFolder,folder)),full,incremental,fullStart:P.aifpStartFromProfileCall(uid,full,{}),incrementalStart:P.aifpStartFromProfileCall(uid,incremental,{}),repeat:P.aifpHistoryRepeatCall("aif-0000000000000000",P.aifpOverrides({incremental:false,mode:"folder"}),{}),history:P.aifpHistoryListCall({dataset_key:"profile-"+uid,state:"done",limit:200,offset:0}),historyAll:P.aifpHistoryListCall({}),forget:P.aifpHistoryForgetCall("aif-0000000000000000"),forgetDataset:P.aifpHistoryForgetDatasetCall("profile-"+uid),remove:P.aifpProfileDeleteCall(uid,true),effectiveFull:P.aifpEffectiveSettings(stored,full,folder,"1.0.0"),effectiveIncremental:P.aifpEffectiveSettings(stored,incremental,folder,"1.1.0")}
process.stdout.write(JSON.stringify(output))
