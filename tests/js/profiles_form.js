const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
global.LoyaProfileValues=require(path.join(ROOT,"UI","js","components","profile-values.js"))
const S=require(path.join(ROOT,"UI","js","pages","profiles_form_state.js"))
const P=require(path.join(ROOT,"UI","js","pages","profiles_ports_core.js"))
const catalog={schema:1,groups:[{id:"overview",label:"Overview"},{id:"organization",label:"Organization"},{id:"network",label:"Network"}],option_sets:{review:["Not reviewed","In place"]},kinds:[{id:"host",label:"Host",sections:["overview","network","ports","hosts"]},{id:"organization",label:"Organization",sections:["overview","network","ports","hosts","departments","employees"]}],sections:[
{id:"overview",label:"Overview",group:"overview",repeatable:false,fields:[{id:"description",label:"Description",type:"textarea"},{id:"priority",label:"Priority",type:"select",options:"@review"}]},
{id:"network",label:"Address space",group:"network",repeatable:false,fields:[{id:"ipv4_addresses",label:"IPv4 addresses",type:"ipv4_list",elements:["IPv4"]},{id:"ipv4_ranges",label:"IPv4 ranges (CIDR)",type:"cidr_list",ip_version:4}]},
{id:"ports",label:"Ports and services",group:"network",type:"port_set",repeatable:false,fields:[]},
{id:"hosts",label:"Hosts",group:"network",repeatable:true,record_label:"host",title_field:"host_name",subtitle_fields:["ipv4_addresses"],fields:[{id:"host_name",label:"Host name",type:"text",required:true},{id:"ipv4_addresses",label:"IPv4 addresses",type:"ipv4_list"}]},
{id:"departments",label:"Departments",group:"organization",repeatable:true,record_label:"department",title_field:"department_name",fields:[{id:"department_name",label:"Department name",type:"text"},{id:"parent_department",label:"Parent department",type:"record_ref",ref:"departments"}]},
{id:"employees",label:"Employees",group:"organization",repeatable:true,record_label:"employee",title_field:"full_name",subtitle_fields:["department"],fields:[{id:"full_name",label:"Full name",type:"text"},{id:"department",label:"Department",type:"record_ref",ref:"departments"},{id:"teams",label:"Teams",type:"record_ref_list",ref:"departments"}]}]}
const index=S.pfIndexCatalog(catalog)
eq("catalog: option sets resolve",index.fields.get("overview.priority").options,["Not reviewed","In place"])
eq("catalog: field path and section",[index.fields.get("network.ipv4_ranges").path,index.fields.get("network.ipv4_ranges").section],["network.ipv4_ranges","network"])
eq("kinds: host sections in catalog order",S.pfKindSections(index,"host",false),["overview","network","ports","hosts"])
eq("kinds: show all",S.pfKindSections(index,"host",true).length,6)
eq("kinds: unknown kind shows all",S.pfKindSections(index,"weird",false).length,6)
const entry=(value,source)=>LoyaProfileValues.newEntry(value,source||"manual")
const doc=S.pfNormalizeDocument({fields:{"network.ipv4_addresses":[entry("10.0.0.1","nmap"),entry("10.0.0.2")]}})
eq("document: normalized keys",Object.keys(doc).sort(),["defaults","element_values","extra","fields","imports","ports","records"])
const sales={id:"r_000000000001",fields:{department_name:entry("Sales")},extra:[]},it={id:"r_000000000002",fields:{department_name:entry("IT"),parent_department:entry("r_000000000001")},extra:[]}
const dana={id:"r_000000000003",fields:{full_name:entry("Dana"),department:entry("r_000000000001"),teams:[entry("r_000000000001"),entry("r_000000000002")]},extra:[]}
const web={id:"r_000000000004",fields:{host_name:entry("web01"),ipv4_addresses:[entry("10.0.0.5")]},extra:[]}
doc.records={departments:[sales,it],employees:[dana],hosts:[web]}
doc.ports=[P.ppNewPort({port:443,protocol:"tcp",service:"https"},{hostId:web.id,hostAddress:"10.0.0.5"}),P.ppNewPort({port:22,protocol:"tcp",service:"ssh"},{hostId:""})]
const saved={name:"ACME",kind:"host",engagement:"in_progress",document:S.pfClone(doc)}
const current=S.pfClone(saved)
eq("signature: same state, same signature",S.pfSignature(saved),S.pfSignature(current))
eq("get value of a record field",S.pfEntryValues(S.pfGetValue(current.document,"employees","full_name",dana.id)),["Dana"])
S.pfSetValue(current.document,"overview","description",S.pfScalarEntry(undefined,"Main target"))
S.pfSetValue(current.document,"employees","full_name",S.pfScalarEntry(S.pfGetValue(current.document,"employees","full_name",dana.id),"Dana W"),dana.id)
current.name="ACME Corp"
const changes=S.pfChanges(saved,current,index)
eq("changes: labels",changes.map((change)=>change.label),["Profile name","Overview, Description","Employees, Dana W"])
check("signature changes when dirty",S.pfSignature(saved)!==S.pfSignature(current))
const keptId=S.pfGetValue(current.document,"employees","full_name",dana.id)
eq("scalar edit keeps the entry id and adds manual",[keptId.id===dana.fields.full_name.id,keptId.source],[true,"manual"])
eq("scalar entry unchanged value is the same object",S.pfScalarEntry(keptId,"Dana W")===keptId,true)
S.pfSetValue(current.document,"overview","description",undefined)
check("clearing a value removes the key",!("overview.description" in current.document.fields))
eq("references: to Sales",S.pfReferences(current.document,index,"departments",sales.id).map((ref)=>[ref.section,ref.recordTitle,ref.field]),[["departments","IT","parent_department"],["employees","Dana W","department"],["employees","Dana W","teams"]])
eq("references: host lists its ports",S.pfReferences(current.document,index,"hosts",web.id).map((ref)=>ref.ports),[1])
const removed=S.pfRemoveRecord(current.document,index,"departments",sales.id)
eq("remove record: position",removed.position,0)
check("remove record: single ref cleared",S.pfGetValue(current.document,"employees","department",dana.id)===undefined)
eq("remove record: list ref filtered",S.pfEntryValues(S.pfGetValue(current.document,"employees","teams",dana.id)),["r_000000000002"])
check("remove record: parent ref cleared",S.pfGetValue(current.document,"departments","parent_department",it.id)===undefined)
S.pfRemoveRecord(current.document,index,"hosts",web.id)
eq("remove host: ports stay without host",current.document.ports.map((port)=>[port.port,port.host_id]),[[443,""],[22,""]])
check("remove host: empty section key dropped",!("hosts" in current.document.records))
const all=S.pfChanges(saved,current,index)
check("changes: removed records and ports listed",all.some((change)=>change.removed&&/Sales/.test(change.label))&&all.some((change)=>/443\/tcp/.test(change.label)))
const reapplied=S.pfClone(saved)
all.forEach((change)=>S.pfApplyChange(reapplied,current,change))
eq("apply change: every change reapplied gives the same state",S.pfSignature(reapplied),S.pfSignature(current))
const copy=S.pfDuplicateRecord(web,index.sections.get("hosts"))
check("duplicate: new ids",copy.id!==web.id&&copy.fields.ipv4_addresses[0].id!==web.fields.ipv4_addresses[0].id&&/^r_[0-9a-f]{12}$/.test(copy.id))
eq("duplicate: title marked",copy.fields.host_name.value,"web01 (copy)")
eq("duplicate: original untouched",web.fields.host_name.value,"web01")
check("new record is empty",S.pfRecordIsEmpty(S.pfNewRecord())&&!S.pfRecordIsEmpty(web))
eq("record title fallback",S.pfRecordTitle({fields:{}},index.sections.get("hosts")),"Untitled host")
eq("subtitles show first value and count",S.pfRecordSubtitles(doc,index,index.sections.get("hosts"),{fields:{ipv4_addresses:[entry("10.0.0.1"),entry("10.0.0.2")]}}),["10.0.0.1 +1"])
eq("display of refs uses titles",S.pfDisplayValue(doc,index,index.fields.get("employees.teams"),dana.fields.teams),["Sales","IT"])
eq("stats: list section",S.pfSectionStats(doc,index,"network"),{count:1,filled:1,started:true,imported:true})
eq("stats: records",S.pfSectionStats(doc,index,"departments").count,2)
eq("stats: ports",S.pfSectionStats(doc,index,"ports").count,2)
eq("coverage text",S.pfCoverage(doc,index,["overview","network","ports","hosts"]).text,"3 of 4 sections started")
const elementRows=[{name:"IPv4",lower:"ipv4",candidate_count:3},{name:"Tenant",lower:"tenant",candidate_count:0},{name:"Share",lower:"share",candidate_count:0}]
const elementDoc={element_values:{share:[entry("data")]}}
eq("command values: rows with values and without",[S.pfElementGroups(elementRows,elementDoc).filled.map((row)=>row.name),S.pfElementGroups(elementRows,elementDoc).empty.map((row)=>row.name)],[["IPv4","Share"],["Tenant"]])
eq("command values: no rows means nothing is empty",S.pfElementGroups([],elementDoc),{filled:[],empty:[]})
eq("command values: own values match without case",S.pfElementOwnValues(elementDoc,"SHARE").length,1)
eq("command values: a click inside an open row keeps it open",S.pfElementClick({open:"ipv4",showEmpty:true},{head:"ipv4",inBody:true}),{open:"ipv4",showEmpty:true})
eq("command values: the head opens, closes and switches",[S.pfElementClick({open:""},{head:"ipv4"}).open,S.pfElementClick({open:"ipv4"},{head:"ipv4"}).open,S.pfElementClick({open:"ipv4"},{head:"tenant"}).open],["ipv4","","tenant"])
eq("command values: the group toggle leaves the open row",S.pfElementClick({open:"ipv4",showEmpty:false},{group:true}),{open:"ipv4",showEmpty:true})
eq("command values: a click on nothing changes nothing",S.pfElementClick({open:"tenant",showEmpty:true},null),{open:"tenant",showEmpty:true})
eq("counts",[S.pfCounts(doc).hosts,S.pfCounts(doc).ports_open,S.pfCounts(doc).employees,S.pfCounts(doc).addresses],[1,2,1,2])
eq("payload shape",Object.keys(S.pfPayload(saved)).sort(),["document","engagement_status","kind","name"])
check("conflict detected",S.pfIsConflict(new Error("conflict: This profile changed in another window. Reload it.")))
check("other errors are not conflicts",!S.pfIsConflict(new Error("Name exists")))
const errors=S.pfParseErrors(new Error('Fix 2 fields errors:[{"path":"network.ipv4_addresses","record_id":"","index":3,"message":"Not a valid IPv4 address"},{"path":"hosts.host_name","record_id":"r_1","message":"Enter a value"}]'))
eq("errors parsed",errors.length,2)
const map=S.pfErrorMap(errors)
eq("error map keys and index text",[map.get("network.ipv4_addresses"),map.get("r_1|hosts.host_name")],["Value 4: Not a valid IPv4 address","Enter a value"])
eq("error sections",[S.pfErrorSection({path:"hosts.host_name"}),S.pfErrorSection({path:"name"}),S.pfErrorSection({path:"element:IPv4"}),S.pfErrorSection({path:"ports.3"})],["hosts","",S.PF_ELEMENTS_SECTION,"ports"])
check("errors without json are null",S.pfParseErrors(new Error("boom"))===null)
S.pfDraftSave("t1",{state:saved,revision:4})
eq("drafts live in memory",[S.pfDraftGet("t1").revision,S.pfDraftGet("t1").state.name],[4,"ACME"])
S.pfDraftDrop("t1")
check("draft dropped",S.pfDraftGet("t1")===null)
const finder=S.pfFinderEntries(doc,index,["overview","network","hosts","departments","employees"])
eq("finder: subnet finds the CIDR field",S.pfFinderSearch(finder,"subnet").map((hit)=>hit.label),["IPv4 ranges (CIDR)"])
eq("finder: label match first",S.pfFinderSearch(finder,"ipv4")[0].label,"IPv4 addresses")
const byValue=S.pfFinderSearch(finder,"10.0.0.5")
eq("finder: value finds the record",[byValue[0].sectionId,byValue[0].recordId,byValue[0].snippet],["hosts",web.id,"10.0.0.5"])
eq("finder: match counts per section",S.pfSectionMatchCounts(S.pfFinderSearch(finder,"department")),{departments:5,employees:1})
eq("size classes",[S.pfSizeClasses(1300,800),S.pfSizeClasses(1000,800),S.pfSizeClasses(800,800),S.pfSizeClasses(600,500)],[["is-wide"],[],["is-narrow"],["is-narrow","is-compact","is-short"]])
eq("textarea rows",[S.pfTextareaRows(""),S.pfTextareaRows("a\nb\nc\nd\ne"),S.pfTextareaRows("x\n".repeat(40))],[3,5,12])
check("expiry fields",S.pfIsExpiryField({id:"license_expiry"})&&S.pfIsExpiryField({id:"valid_until"})&&!S.pfIsExpiryField({id:"start_date"}))
check("past dates",S.pfIsPast("2000-01-01")&&!S.pfIsPast("2999-01-01"))
const quick=P.ppParseQuick("22, 80,443\n8000-8002; 53/udp, 3389/tcp rdp, 22 25, 70000, abc")
eq("quick: ports",quick.items.map((item)=>P.ppLabel(item)+(item.service?" "+item.service:"")),["22/tcp","80/tcp","443/tcp","8000/tcp","8001/tcp","8002/tcp","53/udp","3389/tcp rdp","25/tcp"])
eq("quick: invalid parts",quick.invalid,["70000","abc"])
eq("quick: range size",quick.rangeSize,3)
const ports=[P.ppNewPort({port:22,protocol:"tcp",service:"ssh"},{hostId:"r_h"}),P.ppNewPort({port:80,protocol:"tcp",service:"http",status:"closed"},{hostId:"r_h"})]
eq("selection counts",P.ppSelectionCounts(ports,[{port:22,protocol:"tcp",status:"open"},{port:80,protocol:"tcp",status:"open"},{port:443,protocol:"tcp",status:"open"}],"r_h"),{added:1,updated:1})
const applied=P.ppApplySelection(ports,[{port:22,protocol:"tcp",status:"open"},{port:80,protocol:"tcp",status:"open"},{port:443,protocol:"tcp",status:"filtered",service:"https"}],{hostId:"r_h",hostAddress:"10.0.0.5"})
eq("apply selection: counts",[applied.added,applied.updated,applied.ports.length],[1,1,3])
eq("apply selection: status change is manual",[applied.ports[1].status,applied.ports[1].manual_fields],["open",["service","status"]])
eq("apply selection: new port shape",[applied.ports[2].host_id,applied.ports[2].host_address,applied.ports[2].status,applied.ports[2].source,/^p_[0-9a-f]{12}$/.test(applied.ports[2].id)],["r_h","10.0.0.5","filtered","manual",true])
eq("apply selection: input untouched",ports[1].status,"closed")
eq("apply selection: other host gets its own entry",P.ppApplySelection(ports,[{port:22,protocol:"tcp"}],{hostId:""}).added,1)
eq("status classes",[P.ppStatusClass(P.ppStatuses([]),"open"),P.ppStatusClass(P.ppStatuses([]),"open|filtered"),P.ppStatusClass(P.ppStatuses([{id:"tested",label:"Tested"},{id:"exploited",label:"Exploited"}]),"exploited"),P.ppStatusClass([],"nope")],["pf-status-open","pf-status-filtered","pf-status-slot1","pf-status-unknown"])
eq("statuses: built-ins first and locked",P.ppStatuses([{id:"tested",label:"Tested",in_use:true}]).map((status)=>[status.id,status.builtin]).slice(-2),[["closed|filtered",true],["tested",false]])
eq("status ids",[P.ppStatusIdFrom("Tested OK!"),P.ppStatusIdValid("tested_ok"),P.ppStatusIdValid("Bad Id")],["tested_ok",true,false])
eq("copy as list",P.ppCopyList([{port:443},{port:22},{port:443},{port:80}]),"22,80,443")
eq("custom port checks",[P.ppValidateCustom({port:"70000",protocol:"tcp",service:"x"}),P.ppValidateCustom({port:"9443",protocol:"tcp",service:""}),P.ppValidateCustom({port:"9443",protocol:"tcp",service:"admin"},[{port:9443,protocol:"tcp"}]),P.ppValidateCustom({port:"9443",protocol:"udp",service:"admin"})],["Port must be 0 to 65535","Enter a service name","9443/tcp is already selected",""])
const known=[{port:22,protocol:"tcp",service:"ssh",builtin:true},{port:80,protocol:"tcp",service:"http",builtin:true},{port:53,protocol:"udp",service:"domain",builtin:true},{port:8081,protocol:"tcp",service:"admin-panel",builtin:false},{port:80,protocol:"tcp",service:"web",builtin:false}]
eq("known: user entry overrides the service",P.ppServiceFor(known,80,"tcp"),"web")
eq("known: groups",[P.ppGroupOf(known[0]),P.ppGroupOf(known[2]),P.ppGroupOf(known[3]),P.ppGroupOf({service:"mysql"})],["remote","infra","mine","database"])
eq("known: filter by protocol and query",P.ppFilterKnown(known,{protocol:"udp"}).map(P.ppLabel),["53/udp"])
eq("known: search by service",P.ppFilterKnown(known,{query:"adm"}).map(P.ppLabel),["8081/tcp"])
eq("ports: filter and sort",P.ppSortPorts(P.ppFilterPorts(applied.ports,{status:"open"}),"port","desc").map((port)=>port.port),[80,22])
eq("ports: count by status",P.ppCountByStatus(applied.ports),{open:2,filtered:1})
const PortsView=require(path.join(ROOT,"UI","js","pages","profiles_ports.js"))
const stalePort={id:"p_000000000001",port:8080,protocol:"tcp",status:"open",stale:true,stale_since:"2026-11-30T10:11:12+00:00"}
eq("ports: stale badge carries the date",PortsView.pfPortsStaleHtml(stalePort),'<span class="pf-tag pf-port-stale" title="Not seen in a rescan since 2026-11-30 10:11" aria-label="Stale. Not seen in a rescan since 2026-11-30 10:11">Stale</span>')
eq("ports: stale badge without a date and none for seen ports",[PortsView.pfPortsStaleTitle({stale:true}),PortsView.pfPortsStaleHtml({stale:false}),PortsView.pfPortsStaleHtml(null)],["Not seen in the last rescan","",""])
eq("ports: stale filter",[PortsView.pfPortsStaleOnly([stalePort,{id:"p_2",stale:false},{id:"p_3"}],true).map((port)=>port.id),PortsView.pfPortsStaleOnly([stalePort,{id:"p_3"}],false).length],[["p_000000000001"],2])
check("ports: stale chip shows only with stale ports or when on",PortsView.pfPortsStaleChipHtml(0,false)===""&&/data-stale aria-pressed="true"[^>]*>.*Stale 0</.test(PortsView.pfPortsStaleChipHtml(0,true))&&/pf-chip pf-chip-stale" data-stale aria-pressed="false"/.test(PortsView.pfPortsStaleChipHtml(3,false)))
const big=[]
for(let port=1;port<=500;port++)big.push({port,protocol:"tcp",status:"open"})
const bigApplied=P.ppApplySelection([],big,{hostId:"r_h"})
eq("500 ports apply",bigApplied.added,500)
eq("500 ports page of 50",LoyaPagerSlice(bigApplied.ports,3,50),[151,200])
function LoyaPagerSlice(list,page,size){const rows=list.slice(page*size,page*size+size);return [rows[0].port,rows[rows.length-1].port]}
const doc2={listeners:{},body:null,activeElement:null}
class Element{
constructor(tag){this.tagName=tag.toUpperCase();this.attributes={};this.children=[];this.parentNode=null;this.listeners={};this.text="";this.style={};this.disabled=false
this.classList={list:()=>(this.attributes.class||"").split(/\s+/).filter(Boolean),contains:(name)=>this.classList.list().includes(name),add:(...names)=>names.forEach((name)=>this.classList.toggle(name,true)),remove:(...names)=>names.forEach((name)=>this.classList.toggle(name,false)),toggle:(name,on)=>{const rest=this.classList.list().filter((item)=>item!==name),want=on===undefined?!this.classList.contains(name):!!on;this.attributes.class=rest.concat(want?[name]:[]).join(" ");return want}}}
get className(){return this.attributes.class||""}
set className(value){this.attributes.class=value}
get id(){return this.attributes.id||""}
get textContent(){return this.text+this.children.map((child)=>child.textContent).join("")}
set textContent(value){this.children.forEach((child)=>{child.parentNode=null});this.children=[];this.text=String(value)}
get dataset(){const out={};Object.keys(this.attributes).filter((key)=>key.indexOf("data-")===0).forEach((key)=>{out[key.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=this.attributes[key]});return out}
set innerHTML(html){this.children.forEach((child)=>{child.parentNode=null});this.children=[];this.text="";let at=this
for(const match of html.matchAll(/<(\/?)([a-z0-9]+)((?:\s+[a-z-]+(?:="[^"]*")?)*)\s*>|([^<]+)/g)){
if(match[4]){at.text+=match[4];continue}
if(match[1]){at=at.parentNode||this;continue}
const el=new Element(match[2])
for(const attr of (match[3]||"").matchAll(/([a-z-]+)(?:="([^"]*)")?/g))el.attributes[attr[1]]=attr[2]===undefined?"":attr[2]
if("disabled" in el.attributes)el.disabled=true
at.appendChild(el)
if(!/^(input|img|br)$/.test(match[2]))at=el
}}
setAttribute(name,value){this.attributes[name]=String(value)}
getAttribute(name){return name in this.attributes?this.attributes[name]:null}
appendChild(el){if(el.parentNode)el.remove();el.parentNode=this;this.children.push(el);return el}
append(...list){list.forEach((el)=>this.appendChild(el))}
remove(){if(!this.parentNode)return;this.parentNode.children=this.parentNode.children.filter((child)=>child!==this);this.parentNode=null}
contains(el){while(el&&el!==this)el=el.parentNode;return el===this}
all(){return this.children.flatMap((child)=>[child].concat(child.all()))}
matchesOne(selector){
let rest=selector.trim(),nots=[]
rest=rest.replace(/:not\(([^)]*)\)/g,(_,inner)=>{nots.push(inner);return ""})
const tag=/^[a-z]+/.exec(rest)
if(tag&&this.tagName!==tag[0].toUpperCase())return false
for(const cls of rest.matchAll(/\.([a-z0-9_-]+)/gi))if(!this.classList.contains(cls[1]))return false
for(const attr of rest.matchAll(/\[([a-z-]+)(?:="([^"]*)")?\]/g)){if(attr[1]==="disabled"){if(!this.disabled)return false;continue}if(!(attr[1] in this.attributes))return false;if(attr[2]!==undefined&&this.attributes[attr[1]]!==attr[2])return false}
return nots.every((inner)=>!this.matchesOne(inner))
}
matches(selector){return selector.split(",").some((part)=>this.matchesOne(part))}
querySelectorAll(selector){return this.all().filter((el)=>el.matches(selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
closest(selector){let el=this;while(el&&el.matches){if(el.matches(selector))return el;el=el.parentNode}return null}
addEventListener(type,fn){(this.listeners[type]=this.listeners[type]||[]).push(fn)}
removeEventListener(type,fn){this.listeners[type]=(this.listeners[type]||[]).filter((item)=>item!==fn)}
fire(type,extra){const event=Object.assign({type,target:this,defaultPrevented:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){}},extra||{});let el=this;while(el){(el.listeners[type]||[]).slice().forEach((fn)=>fn(event));el=el.parentNode}return event}
focus(){doc2.activeElement=this}
getBoundingClientRect(){return {width:700,height:400}}
}
doc2.body=new Element("body")
const content=new Element("div")
content.setAttribute("id","content")
doc2.body.appendChild(content)
doc2.createElement=(tag)=>new Element(tag)
doc2.getElementById=(id)=>doc2.body.all().find((el)=>el.id===id)||null
doc2.querySelector=(selector)=>doc2.body.querySelector(selector)
doc2.contains=(el)=>doc2.body.contains(el)
doc2.addEventListener=(type,fn)=>{(doc2.listeners[type]=doc2.listeners[type]||[]).push(fn)}
doc2.removeEventListener=(type,fn)=>{doc2.listeners[type]=(doc2.listeners[type]||[]).filter((item)=>item!==fn)}
doc2.key=(key,shift)=>{const event={key,shiftKey:!!shift,defaultPrevented:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){}};(doc2.listeners.keydown||[]).slice().forEach((fn)=>fn(event));return event}
global.document=doc2
const Card=require(path.join(ROOT,"UI","js","components","profile-card.js"))
const closed=[]
const opener=new Element("button")
doc2.body.appendChild(opener)
opener.focus()
const first=Card.open({title:"Ports for web01",icon:"plug",size:"xl",body:'<input type="text" class="one"><button type="button" class="two">Two</button>',actions:[{id:"cancel",label:"Cancel"},{id:"apply",label:"Add",kind:"primary",disabled:true}],onClose:(reason)=>closed.push(["first",reason])})
eq("card: mounted in #content",first.layer.parentNode===content,true)
eq("card: size, z-index and body flag",[first.root.classList.contains("pf-card-xl"),first.layer.style.zIndex,doc2.body.classList.contains("pf-card-open")],[true,"130",true])
eq("card: title and labelled by",[first.root.querySelector(".pf-card-title").textContent,first.root.getAttribute("aria-labelledby")===first.root.querySelector(".pf-card-title").id],["Ports for web01",true])
check("card: subtitle hidden when empty",first.root.querySelector(".pf-card-sub").classList.contains("is-hidden"))
check("card: focus starts in the body",doc2.activeElement===first.root.querySelector(".one"))
check("card: disabled action rendered",first.foot.querySelector('[data-action="apply"]').disabled)
first.setAction("apply",{disabled:false,label:"Add 3 ports"})
eq("card: setAction updates",[first.foot.querySelector('[data-action="apply"]').disabled,first.foot.querySelector('[data-action="apply"]').textContent],[false,"Add 3 ports"])
first.setBusy(true)
check("card: busy disables actions",first.foot.querySelectorAll("button").every((button)=>button.disabled))
first.setBusy(false)
let guard=false
const actions=[]
const second=Card.open({title:"Statuses",subtitle:"Shared",size:"sm",body:"<p>Hi</p>",actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Save"}],onAction:(id,card)=>actions.push([id,card===second]),onBeforeClose:()=>guard,onClose:(reason)=>closed.push(["second",reason])})
eq("card: stacks with a higher z-index",[second.layer.style.zIndex,Card.top()===second,Card.count()],["132",true,2])
check("card: subtitle shown",!second.root.querySelector(".pf-card-sub").classList.contains("is-hidden")&&second.root.querySelector(".pf-card-sub").textContent==="Shared")
check("card: only the top layer is marked",second.layer.classList.contains("is-top")&&!first.layer.classList.contains("is-top"))
first.layer.querySelector(".pf-card-scrim").fire("mousedown")
eq("card: backdrop of a lower card does nothing",Card.count(),2)
const blocked=doc2.key("Escape")
check("card: escape handled",blocked.defaultPrevented)
setTimeout(()=>{
eq("card: onBeforeClose false keeps it open",Card.count(),2)
second.foot.querySelector('[data-action="save"]').fire("click")
eq("card: onAction gets id and card",actions,[["save",true]])
guard=Promise.resolve(true)
doc2.key("Escape")
setTimeout(()=>{
eq("card: escape closes only the top",[Card.count(),Card.top()===first,closed],[1,true,[["second","escape"]]])
const items=first.root.querySelectorAll("button,input").filter((el)=>!el.disabled)
items[items.length-1].focus()
const tab=doc2.key("Tab")
check("card: tab wraps to the first control",tab.defaultPrevented&&doc2.activeElement===items[0])
first.foot.querySelector('[data-action="cancel"]').fire("click")
eq("card: cancel closes with action",closed[1],["first","action"])
check("card: focus returns to the opener",doc2.activeElement===opener)
eq("card: stack empty, flag and listener gone",[Card.count(),doc2.body.classList.contains("pf-card-open"),(doc2.listeners.keydown||[]).length],[0,false,0])
const a=Card.open({title:"A"}),b=Card.open({title:"B"})
Card.closeAll("api")
eq("card: closeAll",[Card.count(),a.isOpen(),b.isOpen()],[0,false,false])
content.remove()
const loose=Card.open({title:"Mini"})
eq("card: falls back to body without #content",loose.layer.parentNode===doc2.body,true)
loose.close("api")
statics()
},0)
},0)
function statics(){
const mine=["UI/js/components/profile-card.js","UI/js/components/profile-values.js"].concat(fs.readdirSync(path.join(ROOT,"UI","js","pages")).filter((name)=>/^profiles_(form|ports)/.test(name)).map((name)=>"UI/js/pages/"+name))
const css=["UI/css/profile-card.css","UI/css/pages/profiles_icons.css"].concat(fs.readdirSync(path.join(ROOT,"UI","css","pages")).filter((name)=>/^profiles_(form|ports)/.test(name)).map((name)=>"UI/css/pages/"+name))
mine.concat(css).forEach((file)=>{
const text=read(...file.split("/"))
check(file+": no blank lines",!/\n[ \t]*\n/.test(text))
check(file+": no em or en dash",!/[–—]/.test(text))
check(file+": LF line endings",text.indexOf("\r")<0)
check(file+": no comments",file.endsWith(".css")?text.indexOf("/*")<0:!/^\s*\/\//m.test(text))
})
mine.forEach((file)=>{const text=read(...file.split("/"));check(file+": no inline style attribute",!/\sstyle="/.test(text));check(file+": no localStorage or sessionStorage",!/localStorage|sessionStorage/.test(text))})
css.forEach((file)=>{const text=read(...file.split("/"));check(file+": WebKitGTK safe",!/:has\(|@container|color-mix\(|subgrid|content-visibility/.test(text));check(file+": no colour literals",!/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/.test(text));check(file+": one rule per line",text.split("\n").filter(Boolean).every((line)=>/\}$/.test(line)))})
const allCss=fs.readdirSync(path.join(ROOT,"UI","css")).filter((name)=>name.endsWith(".css")).map((name)=>read("UI","css",name)).concat(fs.readdirSync(path.join(ROOT,"UI","css","pages")).filter((name)=>name.endsWith(".css")).map((name)=>read("UI","css","pages",name))).join("\n")
const icons=new Set()
mine.forEach((file)=>{const text=read(...file.split("/"));for(const match of text.matchAll(/icon-([a-z0-9-]+)\b/g))if(!/-$/.test(match[1]))icons.add(match[1]);for(const match of text.matchAll(/icon:"([a-z0-9-]+)"/g))icons.add(match[1]);for(const match of text.matchAll(/\["[a-z_]+","([a-z0-9-]+)","[A-Z]/g))icons.add(match[1]);for(const match of text.matchAll(/items\.push\(\["[a-z]+","([a-z0-9-]+)"/g))icons.add(match[1])})
const shell=read("UI","js","pages","profiles_form_shell.js"),table=/const PF_SECTION_ICONS=(\{[^}]*\})/.exec(shell)
Object.values(JSON.parse(table[1].replace(/([a-z_]+):/g,'"$1":'))).forEach((name)=>icons.add(name))
;["icon-trigger-icon","icon","icon-ui"].forEach((name)=>icons.delete(name))
const missing=Array.from(icons).filter((name)=>!["button"].includes(name)&&allCss.indexOf(".icon-"+name+"{")<0)
eq("icons: every icon used has a CSS rule",missing,[])
const iconCss=read("UI","css","pages","profiles_icons.css")
const files=Array.from(iconCss.matchAll(/url\(\.\.\/\.\.\/\.\.\/Assets\/icons\/([a-z0-9-]+)\.svg\)/g)).map((match)=>match[1])
eq("icons: 24 new icons declared",new Set(files).size,24)
files.forEach((name)=>{const svg=read("Assets","icons",name+".svg");check("icon file "+name,/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" viewBox="0 0 24 24"/.test(svg)&&/currentColor/.test(svg)&&!/https?:\/\/(?!www\.w3\.org)/.test(svg))})
const form=read("UI","js","pages","profiles_form.js")
check("globals: profilesOpenForm and the page guard",/function profilesOpenForm\(targetId,options\)/.test(form)&&/function profilesFormBeforePage\(key\)/.test(form))
check("globals: profilesShowTarget left to the list package",!/function profilesShowTarget\(/.test(mine.map((file)=>read(...file.split("/"))).join("\n")))
check("bridge: save sends the revision",/profiles\.save",\[pfEd\.targetId,payload,pfEd\.revision\]/.test(form))
check("bridge: file import stages then parses",/importExport\.stage_upload/.test(read("UI","js","pages","profiles_form_bulk.js"))&&/profiles\.parse_list/.test(read("UI","js","pages","profiles_form_bulk.js")))
const Sections=require(path.join(ROOT,"UI","js","pages","profiles_form_sections.js"))
eq("overview: the Open ports tile skips stale and closed ports",Sections.pfSectionsOpenPorts({ports:[{port:22,status:"open"},{port:80,status:"open",stale:true,stale_since:"2026-01-01"},{port:443,status:"closed"},{port:8080,status:"open",stale:false}]}),2)
eq("overview: source counts say one record, two ports, nothing for zero",[Sections.pfSectionsCountText(1,"record","records"),Sections.pfSectionsCountText(2,"port","ports"),Sections.pfSectionsCountText(0,"value","values")],["1 record","2 ports",""])
check("overview: last sources use the count text",/pfSectionsCountText\(counts\.records,"record","records"\)/.test(read("UI","js","pages","profiles_form_sections.js"))&&!/counts\.records\+" records"/.test(read("UI","js","pages","profiles_form_sections.js")))
const staleDoc=S.pfNormalizeDocument({ports:[{id:"p1",port:22,protocol:"tcp",status:"open"},{id:"p2",port:80,protocol:"tcp",status:"open",stale:true},{id:"p3",port:443,protocol:"tcp",status:"closed"}]})
eq("counts agree: the rail skips stale ports like the list and the tile",[S.pfSectionStats(staleDoc,index,"ports").count,S.pfSectionStats(staleDoc,index,"ports").stale,S.pfSectionStats(staleDoc,index,"ports").started,S.pfCounts(staleDoc).ports_open,S.pfCounts(staleDoc).ports,Sections.pfSectionsOpenPorts(staleDoc)],[2,1,true,1,2,1])
const onlyStale=S.pfNormalizeDocument({ports:[{id:"p9",port:80,protocol:"tcp",status:"open",stale:true}]})
eq("a section of stale ports only still shows as started",[S.pfSectionStats(onlyStale,index,"ports").count,S.pfSectionStats(onlyStale,index,"ports").started],[0,true])
const bulkId="i_0123456789ab"
const importDoc=S.pfNormalizeDocument({fields:{"network.ipv4_addresses":[Object.assign(entry("10.0.0.7","list_import"),{import_id:bulkId}),entry("10.0.0.8")]},records:{hosts:[{id:"r_00000000000a",import_id:bulkId,fields:{host_name:entry("new01")},extra:[]},{id:"r_00000000000b",import_id:"",fields:{host_name:entry("old01"),ipv4_addresses:[Object.assign(entry("10.0.0.9"),{import_id:bulkId})]},extra:[]}]},ports:[{id:"p1",port:22,protocol:"tcp",host_id:"r_00000000000a",import_id:bulkId},{id:"p2",port:80,protocol:"tcp",import_id:""}],imports:[S.pfBulkImportEntry({id:bulkId,source:"list_import",count:1,label:"Bulk add to IPv4 addresses"})]})
const items=S.pfImportItems(importDoc,bulkId)
eq("import items: values, records and ports of one import",items.map((item)=>item.kind+":"+item.path),["value:network.ipv4_addresses","record:hosts","value:hosts.ipv4_addresses","port:ports"])
eq("import counts",S.pfImportCounts(items),{values:2,records:1,ports:1,stale:0})
eq("bulk entry shape",[importDoc.imports[0].format,importDoc.imports[0].by,importDoc.imports[0].counts.values,importDoc.imports[0].label],["bulk","operator",1,"Bulk add to IPv4 addresses"])
const undone=S.pfUndoImportLocal(importDoc,index,bulkId)
eq("local undo removes what the import added",[undone,importDoc.fields["network.ipv4_addresses"].map((item)=>item.value),importDoc.records.hosts.map((record)=>record.id),importDoc.records.hosts[0].fields.ipv4_addresses,importDoc.ports.map((port)=>port.id),importDoc.imports.length],[{values:2,records:1,ports:1,stale:0},["10.0.0.8"],["r_00000000000b"],undefined,["p2"],0])
eq("no import id, nothing found",S.pfImportItems(importDoc,""),[])
const calls=[]
global.bridgeCall=(name,args)=>{calls.push([name,args]);if(name==="profiles.draft_get")return Promise.resolve(args[0]==="t2"?{data:{state:{name:"Stored"},revision:7,at:5}}:null);return Promise.resolve({stored:true})}
S.pfDraftSave("t3",{state:{name:"Kept"},revision:2})
eq("drafts are sent to the backend",calls[0],["profiles.draft_save",["t3",Object.assign({at:calls[0][1][1].at},{state:{name:"Kept"},revision:2}),2]])
S.pfDraftDrop("t3")
eq("dropping a draft drops the stored copy",calls[1],["profiles.draft_drop",["t3"]])
Promise.all([S.pfDraftLoad("t2"),S.pfDraftLoad("t4")]).then(([stored,none])=>{
eq("a stored draft comes back after a restart",[stored.state.name,stored.revision,S.pfDraftGet("t2").state.name,none],["Stored",7,"Stored",null])
global.bridgeCall=()=>Promise.reject(new Error("locked"))
return S.pfDraftLoad("t5").then((value)=>check("a locked store gives no draft and no error",value===null))
}).then(()=>{
delete global.bridgeCall
const cardSource=read("UI","js","components","profile-card.js")
check("card size class waits for a frame and the frame is cancelled on close",/observer=new ResizeObserver\(\(\)=>\{if\(sizeFrame\)return;if\(typeof requestAnimationFrame==="function"\)sizeFrame=requestAnimationFrame\(sizeNow\)/.test(cardSource)&&cardSource.includes("cancelAnimationFrame(sizeFrame)"))
check("drafts never touch browser storage",!/localStorage|sessionStorage/.test(read("UI","js","pages","profiles_form_state.js")+read("UI","js","pages","profiles_form.js")))
global.pfEsc=LoyaProfileValues.escape
const html=Sections.pfImportDetailHtml({source:"nmap",format:"nmap-xml",by:"operator",imported_at:"2026-11-30T10:00:00+00:00",counts:{values:3,records:1,ports:2,skipped:1}},{values:1,records:1,ports:0,stale:0},[{kind:"record",label:"Hosts",value:"<web01>",path:"hosts"},{kind:"value",label:"Network, IPv4 addresses",value:"10.0.0.5",path:"network.ipv4_addresses"}],3,"")
check("import detail: counts at import and now",html.includes("At import")&&html.includes("3 values, 1 record, 2 ports, 1 skipped")&&html.includes("1 value, 1 record, 0 ports"))
check("import detail: rows escaped and the overflow is named",html.includes("&lt;web01&gt;")&&!html.includes("<web01>")&&html.includes("Showing 2 of 3 rows."))
check("import detail: undone note",Sections.pfImportDetailHtml({undone_at:"2026-12-01T00:00:00+00:00",counts:{}},{},[],0,"").includes("Undone on"))
check("import row: undone tag and a details button",Sections.pfSectionsImportRowHtml({id:"i_1",source:"nmap",label:"scan.xml",undone_at:"x",counts:{}}).includes('data-import="i_1"')&&Sections.pfSectionsImportRowHtml({id:"i_1",source:"nmap",label:"scan.xml",undone_at:"x",counts:{}}).includes("Undone"))
eq("undo text",Sections.pfSectionsUndoText({remaining:{values:2,records:1,ports:0,stale:1}}),"2 values, 1 record, 1 stale mark")
console.log((failed?"FAIL":"PASS")+" profiles_form: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
}
