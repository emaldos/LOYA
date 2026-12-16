const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const C=require(path.join(ROOT,"UI","js","pages","osint_core.js"))
const R=require(path.join(ROOT,"UI","js","pages","osint_review_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const HOSTILE='<img src=x onerror="alert(1)">'
const NOW=Date.parse("2026-12-10T12:00:00Z")
const rows=[
{id:11,import_id:"imp1",source:"sherlock",reason:"personal",reason_text:"Personal data: not stored unless you keep it",kind:"record",type:"account",label:"jexample",detail:"Forum account of jexample",created_at:"2026-12-09T10:00:00Z",expires_at:"2026-12-23T10:00:00Z",keepable:true},
{id:12,import_id:"imp1",source:"sherlock",reason:"low_confidence",reason_text:"Weak result: not stored unless you keep it",kind:"record",type:"account",label:"jexample2",detail:"",created_at:"2026-12-09T10:00:00Z",expires_at:"2026-12-11T10:00:00Z",keepable:true},
{id:13,import_id:"imp2",source:"theharvester",reason:"personal",kind:"value",type:"email",label:"jane.private@gmail.com",created_at:"2026-12-10T09:00:00Z",expires_at:"2026-12-10T11:00:00Z",keepable:true},
{id:14,import_id:"imp2",source:"theharvester",reason:"out_of_scope",kind:"record",type:"domain",label:"other.example.org",detail:"Not under example.com",created_at:"2026-12-10T09:00:00Z",expires_at:"",keepable:true},
{id:15,import_id:"",source:"manual",reason:"conflict",kind:"record",type:"domain",label:"example.com",detail:"Registrar: New Registrar",created_at:"2026-12-01T00:00:00Z",keepable:false},
{id:16,import_id:"imp3",source:HOSTILE,reason:HOSTILE,kind:HOSTILE,payload:"{broken json",created_at:"bad"}
]
const held=rows.map(R.orcNormalizeHeld)
eq("held: keys, kinds and reasons are normalized",held.map((item)=>[item.key,item.kind,item.reason]).slice(0,5),[["held:11","account","personal"],["held:12","account","low_confidence"],["held:13","email","personal"],["held:14","domain","out_of_scope"],["held:15","domain","conflict"]])
eq("held: the label comes from the payload, text or json",held.map((item)=>item.label),["jexample","jexample2","jane.private@gmail.com","other.example.org","example.com","{broken json"])
eq("held: a broken or hostile row is still a plain item",[held[5].reason,R.orcReason(held[5].reason).tone,held[5].payload,R.orcNormalizeHeld(null).key,R.orcNormalizeHeld(null).label,R.orcNormalizeHeld(null).keepable],[HOSTILE.toLowerCase(),"dim",{value:"{broken json"},"held:","",true])
eq("held: personal items are masked until revealed",[R.orcItemLabel(held[0],false),R.orcItemLabel(held[0],true),R.orcItemLabel(held[2],false),R.orcItemLabel(held[3],false)],["j*******","jexample","j***@gmail.com","other.example.org"])
eq("held: an item the backend masked stays as it came",R.orcItemLabel(Object.assign({},held[2],{masked:true,label:"j***@gmail.com"}),true),"j***@gmail.com")
eq("held: the detail of a personal item waits for reveal, others show",[R.orcItemDetail(held[0],false),R.orcItemDetail(held[0],true),R.orcItemDetail(held[3],false),R.orcItemDetail(held[1],false),R.orcItemDetail(null,true)],["","Forum account of jexample","Not under example.com","",""])
eq("held: the reason text of the service wins, with a fallback",[R.orcItemWhy(held[0]),R.orcItemWhy(held[2]),R.orcItemWhy(held[4])],["Personal data: not stored unless you keep it","Personal data: not stored unless you keep it","Would replace a value the profile already holds"])
eq("held: an old payload row still gives a label",[R.orcNormalizeHeld({id:1,kind:"email",payload:"a@example.com"}).label,R.orcNormalizeHeld({id:2,kind:"social_account",payload:JSON.stringify({handle:"h1",platform:"Forum"})}).label,R.orcNormalizeHeld({id:2,kind:"social_account",payload:JSON.stringify({handle:"h1"})}).kind],["a@example.com","h1","account"])
eq("reasons: plain words and which ones need a reason to keep",["personal","out_of_scope","low_confidence","conflict","unchecked"].map((id)=>[R.orcReason(id).label,R.orcReason(id).needsReason]),[["Personal data",true],["Out of scope",true],["Low confidence",false],["Conflict",false],["Unchecked",false]])
const groups=R.orcGroups(held,NOW)
eq("groups: one per import, newest first, manual results apart",groups.map((group)=>[group.key,group.label,group.items.length,group.when]),[["import:imp2","theHarvester import",2,"10 Dec"],["import:imp1","Sherlock import",2,"9 Dec"],["source:manual","Manual results",1,"1 Dec"],["import:imp3",HOSTILE+" import",1,""]])
eq("groups: reason counts per import",groups[0].reasons.map((reason)=>[reason.id,reason.count]),[["out_of_scope",1],["personal",1]])
let selected=new Set()
eq("select: nothing picked",groups.map((group)=>R.orcGroupState(group,selected)),["none","none","none","none"])
selected=R.orcSetMany(selected,["held:11"],true)
eq("select: one of two is some",R.orcGroupState(groups[1],selected),"some")
selected=R.orcSetMany(selected,R.orcKeys(groups[1].items),true)
eq("select: the whole import is all",[R.orcGroupState(groups[1],selected),Array.from(selected)],["all",["held:11","held:12"]])
selected=R.orcSetMany(selected,["held:11"],false)
eq("select: unpick one",Array.from(selected),["held:12"])
eq("select: prune drops decided items",Array.from(R.orcPrune(new Set(["held:12","held:99"]),held)),["held:12"])
eq("decide: nothing selected is refused",[R.orcDecision(held,[],"keep","").ok,R.orcDecision(held,[],"keep","").error],[false,"Select at least one item"])
eq("decide: an unknown action is refused",R.orcDecision(held,["held:12"],"destroy","").ok,false)
eq("decide: keeping low confidence needs no reason",R.orcDecision(held,["held:12"],"keep",""),{ok:true,error:"",ids:[12],action:"keep",reason:"",count:1,needsReason:false,personal:0,outOfScope:0,blocked:0})
eq("decide: keeping personal data needs a reason category",[R.orcDecision(held,["held:11","held:12"],"keep","").ok,R.orcDecision(held,["held:11","held:12"],"keep","").needsReason,R.orcDecision(held,["held:11"],"keep","because I say so").ok,R.orcDecision(held,["held:11"],"keep",HOSTILE).ok],[false,true,false,false])
eq("decide: with a category the ids and counts go out, never a value",R.orcDecision(held,["held:11","held:13","held:14","held:12"],"keep","client_confirmed"),{ok:true,error:"",ids:[11,12,13,14],action:"keep",reason:"client_confirmed",count:4,needsReason:true,personal:2,outOfScope:1,blocked:0})
eq("decide: what cannot be stored is left out of a keep and counted, a skip takes it",[R.orcDecision(held,["held:12","held:15"],"keep","").ids,R.orcDecision(held,["held:12","held:15"],"keep","").blocked,R.orcDecision(held,["held:15"],"keep","").error,R.orcDecision(held,["held:15"],"skip","").ids],[[12],1,"These results cannot be stored, only skipped",[15]])
eq("decide: skipping never needs a reason and sends none",R.orcDecision(held,["held:11","held:14"],"skip","client_confirmed"),{ok:true,error:"",ids:[11,14],action:"skip",reason:"",count:2,needsReason:false,personal:1,outOfScope:1,blocked:0})
eq("decide: keys that are not in the list are ignored",R.orcDecision(held,["held:999","ref:x","held:12"],"skip","").ids,[12])
check("decide: the decision holds no personal value",JSON.stringify(R.orcDecision(held,R.orcKeys(held),"keep","work_contact")).indexOf("gmail")<0&&JSON.stringify(R.orcDecision(held,R.orcKeys(held),"keep","work_contact")).indexOf("jexample")<0)
eq("decide: confirm text names counts only",[R.orcConfirmText(R.orcDecision(held,["held:11","held:13","held:14"],"keep","work_contact")),R.orcConfirmText(R.orcDecision(held,["held:12"],"keep","")),R.orcConfirmText(null)],["You are keeping 2 items with personal data and 1 item outside the scope. The reason category and the count are written to the audit log, never the values.","",""])
eq("expiry: days left, today, none",[R.orcExpiryText(held[0],NOW),R.orcExpiryText(held[1],NOW),R.orcExpiryText(held[2],NOW),R.orcExpiryText(held[3],NOW)],["Expires in 13 days","Expires in 1 day","Expires today",""])
eq("done text",[R.orcDoneText("keep",1),R.orcDoneText("skip",3),R.orcDoneText("merge",2)],["1 item kept","3 items skipped","2 items merged"])
eq("result text: the counts of the service, with what went wrong",[R.orcResultText({kept:3,skipped:0,merged:0,not_keepable:1,missing:2,imports:["i1"]},"keep",6),R.orcResultText({kept:0,skipped:4},"skip",4),R.orcResultText({},"skip",4),R.orcResultText(null,"keep",1),R.orcResultText({kept:HOSTILE},"keep",2)],["3 kept, 1 could not be stored, 2 already gone","4 skipped","4 items skipped","1 item kept","2 items kept"])
eq("keep reasons: the ids the service accepts, in plain words",[R.ORC_KEEP_REASONS.map((item)=>item.id),R.orcKeepReasons(["other","work_contact","unknown"]).map((item)=>item.id),R.orcKeepReasons(null).length,R.orcKeepReasons(["x"]).length],[["work_contact","public_role","client_confirmed","engagement_need","other"],["work_contact","other"],5,5])
const entities=[{ref:"rec:employees:r_2",type:"person",label:"John Sample",sources:["theharvester"],review:true,import_id:"imp1",last_seen:"2026-12-10T08:00:00Z"},{ref:"rec:domains:r_4",type:"domain",label:"shop9.example.com",sources:["amass"],review:true},{ref:"rec:domains:r_3",type:"domain",label:"shop10.example.com",sources:["subfinder"],review:false}].map(C.oscNormalizeEntity)
const unchecked=R.orcFromEntities(entities)
eq("unchecked: only the entities that need review, keyed by ref",unchecked.map((item)=>[item.key,item.id,item.reason,item.tab]),[["ref:rec:employees:r_2","rec:employees:r_2","unchecked","unchecked"],["ref:rec:domains:r_4","rec:domains:r_4","unchecked","unchecked"]])
eq("unchecked: a person is masked, a domain is not",unchecked.map((item)=>R.orcItemLabel(item,false)),["J. S.","shop9.example.com"])
eq("unchecked: grouped per import like the held list",R.orcGroups(unchecked,NOW).map((group)=>[group.key,group.label]),[["import:imp1","theHarvester import"],["source:amass","Amass results"]])
eq("unchecked: keep and skip send the refs",[R.orcDecision(unchecked,R.orcKeys(unchecked),"keep","").ids,R.orcDecision(unchecked,["ref:rec:domains:r_4"],"skip","").ids,R.orcNeedsReason(unchecked,"keep")],[["rec:employees:r_2","rec:domains:r_4"],["rec:domains:r_4"],false])
eq("unchecked: empty input",[R.orcFromEntities(null),R.orcGroups([],NOW),R.orcKeys(null)],[[],[],[]])
const big=Array.from({length:3000},(_,index)=>R.orcNormalizeHeld({id:index,import_id:"imp"+(index%20),source:"spiderfoot",reason:index%2?"personal":"low_confidence",kind:"email",payload:"user"+index+"@example.com",created_at:"2026-12-09T10:00:00Z"}))
const bigGroups=R.orcGroups(big,NOW)
const all=R.orcDecision(big,R.orcKeys(big),"skip","")
eq("scale: 3000 held items make 20 groups and one decision",[bigGroups.length,all.ids.length],[20,3000])
const SPEED_BUDGET_FACTOR=3
function referenceWork(){const buckets=new Map();for(let index=0;index<3000;index++){const item={key:"held:"+index,label:("User"+index+"@Example.com").toLowerCase(),group:"imp"+(index%20),when:new Date(Date.UTC(2026,11,9,10)).toISOString()};if(!buckets.has(item.group))buckets.set(item.group,[]);buckets.get(item.group).push(item)}return JSON.stringify(Array.from(buckets.keys()).sort().map((key)=>buckets.get(key).map((item)=>item.key)))}
function bestMilliseconds(work,runs){let best=Infinity;for(let run=0;run<runs;run++){const start=process.hrtime.bigint();work();best=Math.min(best,Number(process.hrtime.bigint()-start)/1e6)}return best}
function speedAgainstReference(work){let reference=Infinity,measured=Infinity;for(let round=0;round<3;round++){reference=Math.min(reference,bestMilliseconds(referenceWork,3));measured=Math.min(measured,bestMilliseconds(work,3))}return {reference:reference,measured:measured,ratio:measured/reference,fast:measured<=reference*SPEED_BUDGET_FACTOR}}
const groupAndDecide=()=>{R.orcGroups(big,NOW);R.orcDecision(big,R.orcKeys(big),"skip","")}
const speed=speedAgainstReference(groupAndDecide)
check("scale: 3000 held items group and decide within "+SPEED_BUDGET_FACTOR+" times a reference workload timed on this machine",speed.fast,speed.measured.toFixed(2)+" ms against a reference of "+speed.reference.toFixed(2)+" ms (ratio "+speed.ratio.toFixed(2)+")")
const quadraticGrouping=()=>{groupAndDecide();big.map((item)=>big.filter((other)=>other.import_id===item.import_id).length)}
const slowed=speedAgainstReference(quadraticGrouping)
check("scale: the relative budget still catches a grouping that scans every item for every item",!slowed.fast,slowed.measured.toFixed(2)+" ms against a reference of "+slowed.reference.toFixed(2)+" ms (ratio "+slowed.ratio.toFixed(2)+")")
eq("retype: only a held value or record that can be kept and is no conflict",held.slice(0,5).map(R.orcCanRetype).concat([R.orcCanRetype(null),R.orcCanRetype(Object.assign({},held[0],{heldKind:"gps"})),R.orcCanRetype(R.orcFromEntities([{ref:"rec:domains:r_1",type:"domain",label:"x",review:true,sources:[]}])[0])]),[true,true,true,true,false,false,false,false])
eq("retype: every other type is offered, never the current one",[R.orcRetypeTypes(held[2]).map((type)=>type.id),R.orcRetypeTypes(held[4]),R.orcRetypeTypes(held[3])[0]],[["person","phone","domain","host","account","username","asn","document","breach"],[],{id:"person",label:"Person",icon:"person"}])
const people=C.oscNormalizeView({entities:[{ref:"tgt:t1",type:"organization",label:"Example Corp"},{ref:"rec:employees:r_1",type:"person",label:"Jane Example"},{ref:"rec:employees:r_2",type:"person",label:"John Sample",review:true},{ref:"val:company.business_emails:v_1",type:"email",label:"info@example.com",review:true},{ref:"val:employees.work_emails:v_2",type:"email",label:"jane@example.com"},{ref:"rec:domains:r_3",type:"domain",label:"example.com"},{ref:"rec:social_accounts:r_4",type:"account",label:"jexample on GitHub"}]}).entities
const waiting=R.orcFromEntities(people)
eq("merge: a held email goes into a person, a held record into a record of its type",[R.orcMergeTargets(held[2],people),R.orcMergeTargets(held[3],people),R.orcMergeTargets(held[0],people),R.orcMergeTargets(held[4],people),R.orcMergeTargets(null,people)],[["rec:employees:r_1","rec:employees:r_2"],["rec:domains:r_3"],["rec:social_accounts:r_4"],[],[]])
eq("merge: an unchecked result merges into another of its kind, never into itself or the root",[R.orcMergeTargets(waiting.find((item)=>item.ref==="rec:employees:r_2"),people),R.orcMergeTargets(waiting.find((item)=>item.ref==="val:company.business_emails:v_1"),people)],[["rec:employees:r_1"],["val:employees.work_emails:v_2"]])
eq("merge: keeping personal or out of scope data by merging needs the reason too",[R.orcNeedsReason([held[2]],"merge"),R.orcNeedsReason([held[3]],"merge"),R.orcNeedsReason([held[1]],"merge"),R.orcNeedsReason([held[2]],"skip"),R.orcDecision(held,["held:13"],"merge","").ok,R.orcDecision(held,["held:13"],"merge","work_contact").reason],[true,true,false,false,false,"work_contact"])
const reviewSource=require("fs").readFileSync(path.join(ROOT,"UI","js","pages","osint_review.js"),"utf8")
check("source: merge into and change type go through the service and write with textContent only",/osvCall\("review_decide",\[osvState\.targetId,\[item\.id\],"merge",keepReason,into\]\)/.test(reviewSource)&&/osvCall\("review_retype",\[osvState\.targetId,item\.id,type\]\)/.test(reviewSource)&&!/innerHTML|insertAdjacentHTML/.test(reviewSource))
console.log("osint review: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
