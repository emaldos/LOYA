const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
process.env.TZ="UTC"
const C=require(path.join(ROOT,"UI","js","pages","osint_core.js"))
const T=require(path.join(ROOT,"UI","js","pages","osint_timeline_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const HOSTILE='<img src=x onerror="alert(1)">'
const NOW=Date.parse("2026-12-10T12:00:00Z")
const PERSON="rec:employees:r_000000000001",EMAIL="val:employees.work_emails:v_000000000002",DOMAIN="rec:domains:r_000000000003"
const raw={truncated:true,items:[
{kind:"import",at:"2026-12-10T08:00:00Z",title:"theharvester run",source:"theHarvester",import_id:"imp1",by:"operator",counts:{values_new:3,values_dup:2,records_new:4,records_updated:1,invalid:0,warnings:1,odd:"x",flag:true},osint:{held:2,credentials:1},evidence_uid:"ev_abc",undone:false,types:{email:1,employee:1,person:1,satellite:4,domain:0},added:{email:1}},
{kind:"change",at:"2026-12-10T08:00:01Z",title:"Job title",ref:PERSON,exists:true,type:"person",label:"Jane Example",path:"employees.job_title",change:"changed",old_value:"Analyst",new_value:"IT Manager",source:"theharvester",import_id:"imp1",by:"operator",id:7},
{kind:"change",at:"2026-12-10T08:00:02Z",title:"Work emails",ref:EMAIL,exists:true,type:"email",label:"jane.example@example.com",path:"employees.work_emails",change:"added",old_value:"",new_value:"jane.example@example.com",source:"theharvester",import_id:"imp1",by:"operator",id:8},
{kind:"change",at:"2026-12-09T23:30:00Z",title:"Registrar",ref:DOMAIN,exists:false,type:"domain",label:"",path:"domains.registrar",change:"removed",old_value:HOSTILE,new_value:"",source:"manual",import_id:"",by:"operator",id:6},
{kind:"import",at:"2026-12-01T10:00:00Z",title:"",source:"subfinder",import_id:"imp0",by:"",counts:{},osint:{},evidence_uid:"",undone:true},
{kind:"change",at:"2026-11-02T10:00:00Z",title:"Phone",ref:PERSON,exists:true,type:"employee",label:"Jane Example",path:"employees.work_phones",change:"weird",old_value:"+1 555 0100",new_value:"+1 555 0111",source:"Manual",import_id:"",by:"operator",id:2},
{kind:"change",at:"not a date",ref:PERSON},
{kind:"mystery",at:"2026-12-10T08:00:00Z"},
null,"text"
]}
const answer=T.otcNormalize(raw)
const items=answer.items
eq("normalize: junk rows are dropped and the rest is newest first",[items.length,answer.truncated,items.map((item)=>item.kind+":"+item.at.slice(0,10))],[6,true,["change:2026-12-10","change:2026-12-10","import:2026-12-10","change:2026-12-09","import:2026-12-01","change:2026-11-02"]])
const first=items.find((item)=>item.kind==="import"&&item.importId==="imp1"),undone=items.find((item)=>item.importId==="imp0"&&item.kind==="import")
eq("normalize: import counts keep positive numbers only",[first.counts,first.osint,first.evidence,first.undone,first.source],[{values_new:3,values_dup:2,records_new:4,records_updated:1,warnings:1},{held:2,credentials:1},"ev_abc",false,"theharvester"])
eq("normalize: an import without a label is named after its source, undo state is kept",[undone.title,undone.undone,undone.evidence],["subfinder import",true,""])
const phone=items[items.length-1]
eq("normalize: unknown change kinds and type aliases",[phone.change,phone.type,phone.source],["changed","person","manual"])
check("normalize: keys are unique",new Set(items.map((item)=>item.key)).size===items.length)
eq("normalize: nothing at all gives an empty list",[T.otcNormalize(null),T.otcNormalize({items:"x"}).items],[{items:[],truncated:false},[]])
eq("filters: empty",T.otcEmptyFilters(),{kind:"all",types:[],sources:[],range:"any",since:"",until:""})
eq("filters: junk is cleaned",T.otcNormalizeFilters({kind:"nonsense",types:["people","satellite","person"],sources:["TheHarvester","<x>","theharvester"],range:"custom",since:"2026-12-09",until:"2026-12-01"}),{kind:"all",types:["person"],sources:["theharvester"],range:"custom",since:"2026-12-01",until:"2026-12-09"})
eq("filters: dates only count for the custom range",T.otcNormalizeFilters({range:"7",since:"2026-12-01"}).since,"")
eq("filters: active count",[T.otcActiveCount(T.otcEmptyFilters()),T.otcActiveCount({kind:"import",types:["person"],sources:["manual","amass"],range:"7"}),T.otcActiveCount({range:"custom"}),T.otcActiveCount({range:"custom",since:"2026-12-01"})],[0,5,0,1])
eq("filter: by kind",[T.otcFilter(items,{kind:"import"},NOW).length,T.otcFilter(items,{kind:"change"},NOW).length],[2,4])
eq("filter: a type filter keeps the changes of that type and the imports that touched it",T.otcFilter(items,{types:["person"]},NOW).map((item)=>item.kind==="import"?"import:"+item.importId:item.path),["employees.job_title","import:imp1","employees.work_phones"])
eq("filter: an import that touched no chosen type is left out",[T.otcFilter(items,{types:["domain"]},NOW).map((item)=>item.kind),T.otcFilter(items,{types:["email"],kind:"import"},NOW).map((item)=>item.importId)],[["change"],["imp1"]])
eq("normalize: the per type counts of an import are whole, known and merged by alias",[first.types,first.added,undone.types,undone.added,T.otcTypeCounts(null),T.otcTypeCounts([1,2])],[{email:1,person:2},{email:1},{},{},{},{}])
eq("filter: by source",T.otcFilter(items,{sources:["manual"]},NOW).length,2)
eq("filter: last 24 hours and last 7 days",[T.otcFilter(items,{range:"1"},NOW).length,T.otcFilter(items,{range:"7"},NOW).length,T.otcFilter(items,{range:"30"},NOW).length],[4,4,5])
eq("filter: a custom range takes whole days on both ends",[T.otcFilter(items,{range:"custom",since:"2026-12-01",until:"2026-12-09"},NOW).length,T.otcFilter(items,{range:"custom",until:"2026-11-30"},NOW).length,T.otcFilter(items,{range:"custom",since:"2026-12-10"},NOW).length],[2,1,3])
eq("query: no filter asks for everything",T.otcQuery(T.otcEmptyFilters(),NOW),{since:"",until:"",types:[],sources:[]})
eq("query: the service gets a day of margin, the exact cut is made here",T.otcQuery({range:"custom",since:"2026-12-05",until:"2026-12-09",types:["person","credential"],sources:["manual"]},NOW),{since:"2026-12-04",until:"2026-12-10",types:["person"],sources:["manual"]})
eq("query: a relative range",T.otcQuery({range:"7"},NOW),{since:"2026-12-02",until:"",types:[],sources:[]})
check("query: dates are plain days the service accepts",/^\d{4}-\d{2}-\d{2}$/.test(T.otcQuery({range:"30"},NOW).since))
const groups=T.otcGroup(items,NOW)
eq("group: one group per day, newest first",groups.map((group)=>[group.day,group.items.length,group.imports,group.changes]),[["2026-12-10",3,1,2],["2026-12-09",1,0,1],["2026-12-01",1,1,0],["2026-11-02",1,0,1]])
eq("group: day labels",groups.map((group)=>group.label),["Today, 10 Dec 2026","Yesterday, 9 Dec 2026","Tuesday, 1 Dec 2026","Monday, 2 Nov 2026"])
eq("group: summary",[T.otcGroupSummary(groups[0]),T.otcGroupSummary(groups[1]),T.otcGroupSummary(groups[2])],["1 import, 2 changes","1 change","1 import"])
eq("group: nothing gives no groups",T.otcGroup([],NOW),[])
eq("time: hours and minutes",T.otcTimeText(Date.parse("2026-12-10T08:05:00Z")),"08:05")
eq("import: without per type counts the row text names what is new",T.otcImportText(Object.assign({},first,{added:{}})),"3 new values, 4 new records, 1 updated record, 2 held for review")
eq("import: every count in the details",T.otcCountParts(first),["3 new values","4 new records","1 updated record","2 already known","1 warning","2 held for review","1 credential sent to Loot"])
eq("import: an empty import",[T.otcImportText(undone),T.otcCountParts(undone)],["Nothing new",[]])
eq("import: the stored count names of the import log",T.otcImportText({counts:{values:3,records:1,ports:0,skipped:2},osint:{}}),"3 values, 1 record")
eq("import: the row text prefers what the service says was added per type",[T.otcImportText(first),T.otcImportText({importId:"x",counts:{},osint:{},added:{domain:12,person:1,host:4}})],["1 email added, 2 held for review, 1 credential sent to Loot","1 person, 12 domains, 4 hosts added"])
eq("import: the touched types read as a short list",[T.otcTypeParts(first.types),T.otcTypeParts({}),T.otcTypeParts(null)],[["2 people","1 email"],[],[]])
check("import: the client no longer counts types from the loaded changes",T.otcImportTypes===undefined)
const byRef=new Map(C.oscNormalizeView({entities:[{ref:PERSON,type:"person",label:"Jane Example"},{ref:EMAIL,type:"email",label:"jane.example@example.com"}]}).entities.map((entity)=>[entity.ref,entity]))
const job=items.find((item)=>item.path==="employees.job_title"),mail=items.find((item)=>item.path==="employees.work_emails"),gone=items.find((item)=>!item.exists&&item.kind==="change")
eq("subject: personal labels are masked by default",[T.otcSubject(job,byRef,false),T.otcSubject(mail,byRef,false),T.otcSubject(job,null,false)],["J. E.","j***@example.com","J. E."])
eq("subject: reveal shows them",[T.otcSubject(job,byRef,true),T.otcSubject(mail,byRef,true)],["Jane Example","jane.example@example.com"])
eq("subject: an entity that is gone",[T.otcSubject(gone,byRef,false),T.otcSubject(first,byRef,false)],["Removed domain",""])
eq("text: a change in plain words",T.otcChangeText(job,byRef,false),"Job title changed: Analyst to IT Manager")
eq("text: personal values are masked by default",[T.otcChangeText(mail,byRef,false),T.otcChangeText(phone,byRef,false)],["Work emails added: j***@example.com","Work phones changed: +1 555 01** to +1 555 01**"])
eq("text: reveal shows them",[T.otcChangeText(mail,byRef,true),T.otcChangeText(phone,byRef,true)],["Work emails added: jane.example@example.com","Work phones changed: +1 555 0100 to +1 555 0111"])
check("text: a value that equals a personal label is masked even in an unknown field",T.otcChangeText({kind:"change",ref:"x",type:"username",label:"jexample",path:"misc.thing",change:"added",oldValue:"",newValue:"jexample"},null,false).indexOf("jexample")<0)
check("text: a hostile value stays plain text",T.otcChangeText(gone,byRef,false)==="Registrar removed: "+HOSTILE)
const facets=T.otcFacets(items)
eq("facets: sources and types with counts",[facets.sources.map((entry)=>[entry.id,entry.label,entry.count]),facets.types.map((entry)=>[entry.id,entry.count])],[[["manual","Manual",2],["subfinder","subfinder",1],["theharvester","theHarvester",3]],[["person",2],["email",1],["domain",1]]])
eq("toggle: adds and removes",[T.otcToggle([],"a"),T.otcToggle(["a","b"],"a"),T.otcToggle(null,"a")],[["a"],["b"],["a"]])
eq("result: text",[T.otcResultText(3,3,false),T.otcResultText(150,900,true),T.otcResultText(0,0,false),T.otcResultText(1,1,false)],["3 entries","150 of 900 entries, older entries are not loaded","","1 entry"])
const many={items:[]};for(let index=0;index<T.OTC_ITEMS_MAX+100;index++)many.items.push({kind:"change",at:new Date(NOW-index*60000).toISOString(),ref:PERSON,exists:true,type:"person",label:"Jane Example",path:"employees.job_title",change:"changed",id:index})
const started=Date.now()
const big=T.otcNormalize(many)
const bigGroups=T.otcGroup(T.otcFilter(big.items,{range:"7"},NOW),NOW)
check("big: the list is capped and grouping stays fast",big.items.length===T.OTC_ITEMS_MAX&&bigGroups.length>=2&&Date.now()-started<1500,big.items.length+" "+bigGroups.length+" "+(Date.now()-started))
const viewSource=read("UI","js","pages","osint_timeline.js"),coreSource=read("UI","js","pages","osint_timeline_core.js")
;["innerHTML","outerHTML","insertAdjacentHTML","document.write","eval(","new Function","http://","https://","fetch(","XMLHttpRequest","localStorage",".style."].forEach((word)=>check("source: the timeline never uses "+word,viewSource.indexOf(word)<0&&coreSource.indexOf(word)<0))
check("source: the timeline registers itself as the timeline pane",/registerPane\("timeline"/.test(viewSource))
check("source: the timeline reads through the bridge and its only write is the import undo",/"timeline"/.test(viewSource)&&!/layout_save|link_add|review_decide|erase|profiles\.save/.test(viewSource))
check("source: undo asks first, reads the profile again and sends that revision",/osvConfirm\("Undo the import/.test(viewSource)&&/Promise\.all\(\[bridgeCall\("profiles\.get",\[targetId\]\),bridgeCall\("profiles\.import_detail",\[targetId,item\.importId\]\)\]\)/.test(viewSource)&&/bridgeCall\("profiles\.import_undo",\[targetId,item\.importId,revision\]\)/.test(viewSource)&&viewSource.indexOf("osvConfirm(\"Undo the import")<viewSource.indexOf("profiles.import_undo"))
check("source: the raw output opens in the evidence viewer by its uid",/ReportEvidence\.openItem\(item\.evidence\)/.test(viewSource)&&/function revOpenItem\(uid\)/.test(read("UI","js","components","report-evidence.js"))&&/openItem:revOpenItem/.test(read("UI","js","components","report-evidence.js")))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
