const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
const L=require(path.join(ROOT,"UI","js","pages","profiles_list.js"))
const X=require(path.join(ROOT,"UI","js","pages","profiles_transfer.js"))
const D=require(path.join(ROOT,"UI","js","pages","targets_data.js"))
const S=require(path.join(ROOT,"UI","js","pages","targets.js"))
const I=require(path.join(ROOT,"UI","js","pages","targets_import.js"))
const catalog={kinds:[{id:"organization",label:"Organization",sections:["a","b","c"]},{id:"host",label:"Host",sections:["a","b"]},{id:"network",label:"Network",sections:[]}]}
check("tabs: old names forward to the new tabs",JSON.stringify(["targets","loot","elements","data","profiles","nope"].map(S.tgtNormalizeTab))===JSON.stringify([{tab:"profiles",area:""},{tab:"workspace",area:"loot"},{tab:"elements",area:""},{tab:"workspace",area:""},{tab:"profiles",area:""},{tab:"profiles",area:""}]))
check("count label",S.tgtCountLabel(3,3,"profile")==="3 profiles"&&S.tgtCountLabel(1,3,"profile")==="1 of 3")
check("page of a row",S.tgtPageOf([1,2,3,4,5],(n)=>n===5,2)===2&&S.tgtPageOf([1],(n)=>n===9,2)===-1)
check("kinds come from the catalog, with a fallback",L.profilesKinds(catalog).map((k)=>k.id).join()==="organization,host,network"&&L.profilesKinds(null).map((k)=>k.id).join()==="organization,host,web_application,network,custom"&&L.profilesKinds(catalog)[0].sections===3)
check("kind label",L.profilesKindLabel("network",catalog)==="Network"&&L.profilesKindLabel("web_application",null)==="Web application"&&L.profilesKindLabel("odd_kind",catalog)==="odd kind")
check("default kind for a new profile is host",L.PROFILES_DEFAULT_KIND==="host")
check("headline: IPv4 first, then domain, then URL",JSON.stringify(L.profilesHeadline({headline:{ipv4:"",domain:"acme.test",url:"https://acme.test"}}))==='{"key":"domain","value":"acme.test"}'&&L.profilesHeadline({}).value==="")
check("counts text: three parts at most, singular and plural",L.profilesCountsText({hosts:1,ports_open:14,domains:2,findings:3})==="1 host, 14 open ports, 2 domains"&&L.profilesCountsText({values:1})==="1 value"&&L.profilesCountsText({})==="Empty")
const now=Date.parse("2026-12-02T12:00:00Z")
check("relative time",L.profilesRelativeTime("2026-12-02T11:59:30Z",now)==="just now"&&L.profilesRelativeTime("2026-12-02T11:00:00Z",now)==="1h ago"&&L.profilesRelativeTime("2026-11-29T12:00:00Z",now)==="3d ago"&&L.profilesRelativeTime("2026-01-01T00:00:00Z",now)==="2026-01-01"&&L.profilesRelativeTime("",now)==="")
const summaries=[
{id:"t1",name:"web01",kind:"host",status:"live",engagement_status:"in_progress",archived:false,updated:"2026-12-02T10:00:00Z",headline:{ipv4:"10.0.0.5",domain:"",url:""},counts:{hosts:0,ports_open:3,values:4}},
{id:"t2",name:"Acme <Corp>",kind:"organization",status:"not_used",engagement_status:"not_started",archived:false,updated:"2026-11-01T10:00:00Z",headline:{ipv4:"",domain:"acme.test",url:""},counts:{employees:12}},
{id:"t3",name:"lab",kind:"network",status:"not_used",engagement_status:"reported",archived:true,updated:"",headline:{},counts:{}}]
check("filter: search name, kind and headline values, sorted by name",L.profilesFilter(summaries,"acme",{},catalog).map((s)=>s.id).join()==="t2"&&L.profilesFilter(summaries,"10.0.0",{},catalog).map((s)=>s.id).join()==="t1"&&L.profilesFilter(summaries,"network",{},catalog).map((s)=>s.id).join()==="t3"&&L.profilesFilter(summaries,"",{},catalog).map((s)=>s.id).join()==="t2,t3,t1")
check("filter: live only and engagement combine",L.profilesFilter(summaries,"",{liveOnly:true},catalog).map((s)=>s.id).join()==="t1"&&L.profilesFilter(summaries,"",{engagement:"reported"},catalog).map((s)=>s.id).join()==="t3"&&L.profilesFilter(summaries,"",{liveOnly:true,engagement:"reported"},catalog).length===0)
const sortIds=(sort)=>L.profilesFilter(summaries,"",{},catalog,sort).map((s)=>s.id).join()
check("sort: name both ways",sortIds({key:"name",direction:"asc"})==="t2,t3,t1"&&sortIds({key:"name",direction:"desc"})==="t1,t3,t2")
check("sort: status puts live first, then name",sortIds({key:"status",direction:"asc"})==="t1,t2,t3"&&sortIds({key:"status",direction:"desc"})==="t2,t3,t1")
check("sort: engagement follows the work order",sortIds({key:"engagement",direction:"asc"})==="t2,t1,t3"&&sortIds({key:"engagement",direction:"desc"})==="t3,t1,t2")
check("sort: updated newest first, no date last",sortIds({key:"updated",direction:"desc"})==="t1,t2,t3"&&sortIds({key:"updated",direction:"asc"})==="t3,t2,t1")
check("sort: a new column starts on its own direction, the same column flips",JSON.stringify([L.profilesNextSort({key:"name",direction:"asc"},"updated"),L.profilesNextSort({key:"updated",direction:"desc"},"updated"),L.profilesNextSort({key:"name",direction:"asc"},"name"),L.profilesNextSort({key:"name",direction:"desc"},"holds")])==='[{"key":"updated","direction":"desc"},{"key":"updated","direction":"asc"},{"key":"name","direction":"desc"},{"key":"name","direction":"desc"}]')
check("sort: header buttons are real buttons with the active direction",L.profilesSortButtonHtml(L.PROFILES_SORT_COLUMNS[0],{key:"name",direction:"asc"}).startsWith('<button type="button" class="pf-sort is-active is-asc" data-sort="name">Profile')&&L.profilesSortButtonHtml(L.PROFILES_SORT_COLUMNS[3],{key:"name",direction:"asc"}).includes('class="pf-sort" data-sort="updated">Updated'))
const fakeNode=(className)=>{const node={className,parent:null,after(node){const list=this.parent.kids;list.splice(list.indexOf(this)+1,0,node);node.parent=this.parent},remove(){const list=this.parent.kids;list.splice(list.indexOf(this),1);this.parent=null},contains:()=>false,setAttribute(){}};node.classList={contains:(name)=>node.className.split(" ").includes(name)};return node}
const toolbarNode={kids:[],get children(){return this.kids},get firstElementChild(){return this.kids[0]},insertBefore(node,before){if(node.parent)node.remove();this.kids.splice(this.kids.indexOf(before),0,node);node.parent=this},appendChild(node){if(node.parent)node.remove();this.kids.push(node);node.parent=this}}
;["tgt-profile-btn","tgt-search","tgt-chips","tgt-arch-slot","tgt-actions"].forEach((name)=>toolbarNode.appendChild(fakeNode(name)))
const pageNode={querySelector:()=>toolbarNode}
global.document={activeElement:null,createElement:()=>fakeNode("")}
L.profilesArrangeToolbar(pageNode,true)
const tightOrder=toolbarNode.kids.map((node)=>node.className).join()
L.profilesArrangeToolbar(pageNode,false)
check("narrow toolbar: the DOM order matches the rows, so Tab follows what you see",tightOrder==="tgt-actions,pf-tight-break,tgt-profile-btn,tgt-search,tgt-chips,tgt-arch-slot"&&toolbarNode.kids.map((node)=>node.className).join()==="tgt-profile-btn,tgt-search,tgt-chips,tgt-arch-slot,tgt-actions",tightOrder)
check("narrow toolbar: no CSS order in the profiles toolbar",!/(^|[\s;{])order:/m.test(read("UI","css","pages","profiles.css")))
delete global.document
check("errors: field errors from the bridge message",L.profilesErrorText(new Error('Invalid profile errors: [{"path":"name","message":"A profile with this name exists in this workspace."}]'),"x")==="A profile with this name exists in this workspace."&&L.profilesErrorText(new Error("conflict: This profile changed in another window. Reload it."),"x")==="This profile changed in another window. Reload it."&&L.profilesErrorText(null,"fallback")==="fallback")
check("selection keeps list order",L.profilesSelectedIds(new Set(["t3","t1"]),summaries).join()==="t1,t3")
check("list label",L.profilesListLabel(3,3,0)==="3 profiles"&&L.profilesListLabel(1,3,0)==="1 of 3"&&L.profilesListLabel(3,3,2)==="2 selected"&&L.profilesListLabel(0,0,0)==="")
const row=L.profilesRowHtml(summaries[1],catalog,new Set(["t2"]),now)
check("row: escaped name, kind tag, headline, counts, checked pick",row.includes("Acme &lt;Corp&gt;")&&!row.includes("<Corp>")&&row.includes('<span class="pf-kind-tag">Organization</span>')&&row.includes("acme.test")&&row.includes("12 employees")&&/class="pf-list-pick"[^>]*checked/.test(row)&&row.includes('data-row-id="t2"'))
const liveRow=L.profilesRowHtml(summaries[0],catalog,new Set(),now)
check("row: live badge, engagement selected, actions",liveRow.includes("tgt-row-live")&&liveRow.includes(">Live<")&&/<option value="in_progress" selected>/.test(liveRow)&&['data-row-act="edit"','data-row-act="export"','data-row-act="more"'].every((part)=>liveRow.includes(part)))
check("row: archived chip",L.profilesRowHtml(summaries[2],catalog,new Set(),now).includes("arch-chip")&&L.profilesRowHtml(summaries[2],catalog,new Set(),now).includes("tgt-row-archived"))
check("export: what text",X.profilesExportWhatText([],[],5)==="All 5 profiles of this workspace"&&X.profilesExportWhatText(["t1"],["web01"],5)==="web01"&&X.profilesExportWhatText(["a","b"],[],5)==="2 profiles")
const plan={plan_id:"p9",new:[{name:"n1",kind:"host",counts:{values:3}}],dups:[{index:0,incoming:{name:"web01"},existing:"web01",match:"name"},{index:2,incoming:{name:"b",kind:"host",counts:{values:2,hosts:1}},existing:{name:"b",counts:{ports:3},archived:true},match:"id"}],elements:{new:["IP"],changed:[]},warnings:["3 invalid IP values will be skipped"]}
check("import: decisions default to Merge, unknown picks ignored",JSON.stringify(X.profilesImportDecisions(plan,{2:"Replace",0:"Boom"}))==='{"0":"Merge","2":"Replace"}')
check("import: count skips Skip",X.profilesImportCount(plan,{0:"Skip",2:"Copy"})===2&&X.profilesImportCount(plan,{0:"Merge",2:"Merge"})===3)
check("import: names from objects or strings",X.profilesImportName({name:"x"})==="x"&&X.profilesImportName("y")==="y"&&X.profilesImportName(null)==="")
check("import: counts text in a fixed order with plurals",X.profilesImportCountsText({records:9,employees:0,ports:2,hosts:1,values:5,sections:4})==="4 sections filled, 5 values, 1 host, 2 ports"&&X.profilesImportCountsText({sections:1,employees:1})==="1 section filled, 1 employee"&&X.profilesImportCountsText({})==="empty")
check("import: match text names the existing profile, its counts and archive state",X.profilesImportMatchText(plan.dups[1])==='Matches "b" by id, which has 3 ports (archived)'&&X.profilesImportMatchText(plan.dups[0])==='Matches "web01" by name')
check("import: kept secret names only",X.profilesImportKeptText({secrets_kept:["ACME","web01"]})==="Kept the secret values of: ACME, web01"&&X.profilesImportKeptText({secrets_kept:[]})===""&&X.profilesImportKeptText(null)==="")
check("export: options for JSON and CSV carry the secret choice",JSON.stringify(X.profilesExportOptions("csv",true,true,""))==='{"include_secret_values":true,"include_element_config":false,"format":"csv","pin":null}'&&JSON.stringify(X.profilesExportOptions("json",true,false,"1234"))==='{"include_secret_values":false,"include_element_config":true,"format":"json","pin":"1234"}')
const exportHtml=X.profilesExportBodyHtml("All",true)
check("export: secret values choice is its own row, off by default, with a warning",/<input type="checkbox" id="pfExportSecrets">/.test(exportHtml)&&exportHtml.includes("Include secret values")&&exportHtml.includes(".csv table")&&exportHtml.includes("written in clear text")&&/id="pfExportSecretsWarn"/.test(exportHtml)&&exportHtml.indexOf("pfExportSecrets")>exportHtml.indexOf("pfExportElements"))
check("import: result text",X.profilesImportResultText({added:2,merged:1,replaced:0,copied:0,skipped:3})==="2 added, 1 merged, 3 skipped"&&X.profilesImportResultText({})==="Nothing changed")
check("data: registry has Loot first",D.TGT_DATA_AREAS.length>=1&&D.TGT_DATA_AREAS[0].id==="loot"&&D.TGT_DATA_AREAS[0].label==="Loot"&&D.TGT_DATA_AREAS[0].icon==="key"&&["mount","refresh"].every((key)=>typeof D.TGT_DATA_AREAS[0][key]==="function"))
const nav=D.tgtDataNavHtml([{id:"loot",label:"Loot",icon:"key"},{id:"scans",label:"Sc<a>ns",icon:"flow-scan"}],"loot",{loot:48,scans:null})
check("data: pills with counts, active and escaped",nav.includes('data-data-area-id="loot"')&&/is-active" data-data-area-id="loot" aria-pressed="true"/.test(nav)&&nav.includes('<span class="pf-data-count">48</span>')&&nav.includes("Sc&lt;a&gt;ns")&&(nav.match(/pf-data-count/g)||[]).length===1)
check("data: unknown area falls back to the first",D.tgtDataAreaById([{id:"a"},{id:"b"}],"zz").id==="a"&&D.tgtDataAreaById([],"a")===null)
check("data: a failing count does not break the nav",JSON.stringify(D.tgtDataCounts([{id:"a",count:()=>{throw new Error("x")}},{id:"b",count:()=>3},{id:"c"}]))==='{"a":null,"b":3,"c":null}')
check("import route: profile files are told apart from scans",I.tgtImpLooksLikeProfiles("a.json",'{"format":"loya-profiles","version":2}')&&I.tgtImpLooksLikeProfiles("old.json",'[{"id":"1","name":"x","values":{"IPv4":"1.2.3.4"}}]')&&!I.tgtImpLooksLikeProfiles("ffuf.json",'{"commandline":"ffuf","results":[]}')&&!I.tgtImpLooksLikeProfiles("masscan.json",'[{"ip":"1.2.3.4","ports":[{"port":80}]}]')&&I.tgtImpLooksLikeProfiles("t.csv","name,status,IPv4\r\nweb,live,1.2.3.4")&&!I.tgtImpLooksLikeProfiles("emails.csv","full_name,work_email")&&!I.tgtImpLooksLikeProfiles("scan.xml","<nmaprun>"))
class FakeElement{
constructor(id){
this.id=id||""
this.children=[]
this.dataset={}
this.style={setProperty(){}}
this.value=""
this.checked=false
this.disabled=false
this.textContent=""
this.scrollTop=0
this.listeners={}
this.names=new Set()
this.parts={}
this.classList={add:(name)=>this.names.add(name),remove:(name)=>this.names.delete(name),contains:(name)=>this.names.has(name),toggle:(name,on)=>{const want=on===undefined?!this.names.has(name):!!on;if(want)this.names.add(name);else this.names.delete(name);return want}}
}
set innerHTML(html){this.html=String(html);this.children=Array.from(this.html.matchAll(/data-row-id="([^"]*)"/g)).map((match)=>{const child=new FakeElement();child.dataset.rowId=match[1];return child})}
get innerHTML(){return this.html||""}
append(...nodes){this.children.push(...nodes)}
appendChild(node){this.children.push(node);return node}
setAttribute(name,value){this[name]=value}
addEventListener(name,handler){(this.listeners[name]=this.listeners[name]||[]).push(handler)}
closest(selector){if(selector===".data-scroll"||selector==="table")return this.scroller=this.scroller||new FakeElement();return null}
querySelector(selector){return this.parts[selector]=this.parts[selector]||new FakeElement(selector)}
querySelectorAll(selector){return this.lists&&this.lists[selector]||[]}
getBoundingClientRect(){return {left:10,right:110,top:10,bottom:40,width:100,height:30}}
scrollIntoView(){this.shown=true}
focus(){this.focused=true}
select(){}
remove(){this.removed=true}
}
const elements={}
const calls=[],toasts=[],opened=[],cards=[],menus=[],events=[]
const byId=(id)=>elements[id]=elements[id]||new FakeElement(id)
const tabs=["profiles","elements"].map((tab)=>{const el=new FakeElement();el.dataset.tab=tab;return el})
const panels=["profiles","profiles","elements","elements","workspace","workspace"].map((tab)=>{const el=new FakeElement();el.dataset.tabPanel=tab;return el})
let security={enc_enabled:true}
let livePayload=null
const recorded=(name,answer)=>(...args)=>{calls.push([name,args]);return Promise.resolve(typeof answer==="function"?answer(...args):answer)}
const api={
profiles:{list:recorded("profiles.list",()=>summaries.map((s)=>Object.assign({},s))),catalog:recorded("profiles.catalog",catalog),set_live:recorded("profiles.set_live",(id)=>{livePayload=id;return summaries.map((s)=>Object.assign({},s,{status:s.id===id&&s.status!=="live"?"live":"not_used"}))}),set_engagement_status:recorded("profiles.set_engagement_status",()=>summaries),delete:recorded("profiles.delete",true),create:recorded("profiles.create",(payload)=>({id:"t9",name:payload.name,kind:payload.kind})),export:recorded("profiles.export",{path:"D:/x/profiles.json",count:1}),import_preview:recorded("profiles.import_preview",plan),import_apply:recorded("profiles.import_apply",{added:1,merged:0,replaced:1,copied:0,skipped:0,secrets_kept:["b <x>"]})},
targets:{list_workspaces:recorded("targets.list_workspaces",[{id:"default",name:"Default",active:false},{id:"w2",name:"Client A",active:true}]),get_page_sizes:recorded("targets.get_page_sizes",{targets:20,loot:20}),set_page_size:recorded("targets.set_page_size",true)},
loot:{list:recorded("loot.list",[])},
security:{status:recorded("security.status",()=>security)}}
const makeCard=(options)=>{
const card={options,closed:"",busy:false,actions:{},body:new FakeElement("cardBody"),close(reason){card.closed=reason||"api"},setBusy(flag){card.busy=!!flag},setAction(id,patch){card.actions[id]=Object.assign(card.actions[id]||{},patch)},setTitle(){}}
card.body.innerHTML=typeof options.body==="string"?options.body:""
const kinds=Array.from(card.body.innerHTML.matchAll(/data-kind="([^"]+)"/g)).map((match)=>{const button=new FakeElement();button.dataset.kind=match[1];if(/is-on/.test(card.body.innerHTML.split('data-kind="'+match[1]+'"')[0].split("<button").pop()))button.names.add("is-on");return button})
card.body.lists={".pf-create-kind":kinds,'input[name="pfExportFormat"]':[],".pf-io-decision":[]}
cards.push(card)
return card}
const context=vm.createContext({console,Promise,Date,JSON,Math,Object,Array,String,Set,Map,Error,Number,setTimeout:()=>0,clearTimeout(){},CustomEvent:class{constructor(name,init){this.type=name;this.detail=init&&init.detail}},navigator:{userAgent:"Chrome/120"},
window:{pywebview:{api},addEventListener(){},innerWidth:1400,innerHeight:900},
document:{getElementById:byId,createElement:()=>new FakeElement(),querySelector:(selector)=>byId("query:"+selector),querySelectorAll:(selector)=>selector===".tgt-tab"?tabs:selector===".tgt-panel"?panels:[],addEventListener(){},removeEventListener(){},dispatchEvent:(event)=>events.push(event.type+":"+(event.detail&&event.detail.kind||event.detail&&event.detail.id||"")),body:new FakeElement("body")},
showToast:(message,type,place)=>toasts.push([message,type||"",place||null]),appConfirm:(message)=>{calls.push(["confirm",[message]]);return Promise.resolve(true)},
archIncluded:()=>false,archSyncToggle:()=>false,archWireToggle(){},archArchive:()=>Promise.resolve(true),archUnarchive:()=>Promise.resolve(true),archChipHtml:()=>"",
openContextMenu:(items)=>menus.push(items.filter((item)=>!item.sep).map((item)=>item.label)),openModal(){},closeModal(){},
profilesOpenForm:(targetId,options)=>{opened.push([targetId,options]);return {targetId}},
elementsTabRefresh:()=>{calls.push(["elementsTabRefresh",[]]);return Promise.resolve()},elementsTabShowKey:(name)=>name==="IPv4",elementsTabInit:(panel,toolbar)=>calls.push(["elementsTabInit",[panel.id,toolbar.id]]),
LoyaProfileCard:{open:makeCard,top:()=>null,closeAll(){}}})
const files=[["UI","js","components","pager.js"],["UI","js","bridge.js"],["UI","js","pages","targets_data.js"],["UI","js","pages","targets.js"],["UI","js","pages","targets_import.js"],["UI","js","pages","targets_loot.js"],["UI","js","pages","profiles_list.js"],["UI","js","pages","profiles_transfer.js"]]
vm.runInContext(files.map((parts)=>read(...parts)).join("\n")+"\nglobalThis.state=tgtState;globalThis.importState=profilesImportState",context)
const {state}=context
const wait=()=>new Promise((resolve)=>setImmediate(()=>setImmediate(()=>setImmediate(resolve))))
const callNames=()=>calls.map((call)=>call[0])
const lastCall=(name)=>calls.filter((call)=>call[0]===name).pop()
async function main(){
context.profilesInitList()
await context.profilesRefresh()
check("refresh: profiles.list with the archive flag, catalog once",JSON.stringify(lastCall("profiles.list")[1])==="[false]"&&callNames().filter((name)=>name==="profiles.catalog").length===1&&state.catalog===catalog)
check("refresh: old readers still see tgtState.targets",state.targets===state.profiles&&state.targets.length===3&&state.profileName==="Default")
check("render: one row per profile, sorted by name",elements.tgtTableBody.children.map((child)=>child.dataset.rowId).join()==="t2,t3,t1")
check("render: pager label",elements.tgtPager.children[0].textContent==="3 profiles")
await context.profilesRefresh()
check("refresh again: catalog is cached",callNames().filter((name)=>name==="profiles.catalog").length===1)
state.search="web"
context.tgtGoToTablePage("targets",0)
check("search: filtered rows and label",elements.tgtTableBody.children.map((child)=>child.dataset.rowId).join()==="t1"&&elements.tgtPager.children[0].textContent==="1 of 3")
check("show target: clears the search and marks the row",context.profilesShowTarget("t2")===true&&state.search===""&&elements.tgtTableBody.children.find((child)=>child.dataset.rowId==="t2").names.has("is-found"))
check("show target by name and unknown id",context.tgtShowTargetNamed(" ACME <corp> ")===true&&context.tgtShowTarget("gone")===false)
state.selected.add("t3")
context.profilesRender()
check("selection: label and export button count",elements.tgtPager.children[0].textContent==="1 selected"&&byId("pfExportBtn").querySelector("span").textContent==="Export 1")
state.selected.clear()
await context.profilesToggleLive(state.profiles.find((s)=>s.id==="t2"))
check("live: profiles.set_live and a toast that leads to the profile",livePayload==="t2"&&toasts.some((toast)=>toast[0]==="Live profile: Acme <Corp>"&&toast[2]&&toast[2].kind==="target"&&toast[2].id==="t2")&&events.includes("loya:live-target-changed:t2"))
await context.profilesToggleLive({id:"t3",name:"lab",archived:true,status:"not_used"})
check("live: archived profile is refused",livePayload==="t2"&&toasts[toasts.length-1][1]==="error")
await context.profilesSetEngagement(summaries[0],"compromised")
check("engagement: profiles.set_engagement_status",JSON.stringify(lastCall("profiles.set_engagement_status")[1])==='["t1","compromised"]')
await context.profilesDelete(summaries[1],false)
check("delete: confirm, then profiles.delete",callNames().includes("confirm")&&JSON.stringify(lastCall("profiles.delete")[1])==='["t2"]')
context.profilesRowMenu(summaries[0],0,0)
check("row menu items",menus[0].join("|")==="Open|Stop live|Export|Import scan into this profile|Open loot of this profile|Archive|Delete")
context.tgtSwitchTab("targets")
check("alias: targets opens Profiles",state.tab==="profiles"&&panels.filter((panel)=>panel.names.has("active")).every((panel)=>panel.dataset.tabPanel==="profiles")&&tabs[0].names.has("active"))
calls.length=0
context.tgtSwitchTab("loot")
await wait()
check("alias: loot opens the workspace data with Loot mounted and loaded",state.tab==="workspace"&&state.dataArea==="loot"&&callNames().includes("loot.list")&&byId("query:[data-data-area=\"loot\"]").dataset.wired==="1"&&tabs[0].names.has("active")&&panels.filter((panel)=>panel.names.has("active")).every((panel)=>panel.dataset.tabPanel==="workspace"))
context.tgtSwitchTab("elements")
check("elements tab",state.tab==="elements")
opened.length=0
context.tgtOpenTargetForm({id:"t1",name:"web01"})
context.tgtOpenTargetForm(null)
check("alias: tgtOpenTargetForm forwards to profilesOpenForm",opened.length===2&&opened[0][0]==="t1"&&opened[1][0]===""&&state.tab==="profiles")
calls.length=0
await context.tgtRefreshKeys()
check("alias: keys go to the Elements tab",callNames().includes("elementsTabRefresh")&&context.tgtShowKey("IPv4")===true&&context.tgtShowKey("Nope")===false)
calls.length=0
await context.tgtRefreshAll()
check("refresh all: profiles and elements",callNames().includes("profiles.list")&&callNames().includes("elementsTabRefresh"))
await context.tgtSyncWorkspaceLabel()
check("workspace label from targets.list_workspaces",state.workspaceName==="Client A"&&byId("tgtWorkspaceBtnLabel").textContent==="Client A"&&state.profileName==="Client A")
calls.length=0
const createCard=await context.profilesOpenCreate()
check("create card: shell contract",createCard.options.title==="New profile"&&createCard.options.size==="sm"&&createCard.options.actions.map((a)=>a.id).join()==="cancel,create"&&createCard.options.initialFocus==="#pfCreateName")
check("create card: host is the default kind",createCard.body.lists[".pf-create-kind"].find((b)=>b.names.has("is-on")).dataset.kind==="host")
createCard.body.querySelector("#pfCreateName").value="web01"
createCard.options.onAction("create",createCard)
check("create card: duplicate name is refused inline",!callNames().includes("profiles.create")&&createCard.body.querySelector("#pfCreateError").textContent==="A profile with this name exists in this workspace.")
createCard.body.querySelector("#pfCreateName").value="  New box "
createCard.body.querySelector("#pfCreateEngagement").value="in_progress"
opened.length=0
createCard.options.onAction("create",createCard)
await wait()
check("create card: profiles.create payload",JSON.stringify(lastCall("profiles.create")[1])==='[{"name":"New box","kind":"host","engagement_status":"in_progress","document":null}]')
check("create card: closes and opens the editor on Overview",createCard.closed==="action"&&opened.length===1&&opened[0][0]==="t9"&&opened[0][1].section==="overview"&&typeof opened[0][1].onSaved==="function")
calls.length=0
const exportCard=await context.profilesOpenExport(["t1"])
check("export card: one profile",exportCard.options.title==="Export profile"&&exportCard.body.innerHTML.includes("web01")&&/class="pf-io-row" id="pfExportPinRow"/.test(exportCard.body.innerHTML))
exportCard.body.querySelector('input[name="pfExportFormat"]:checked').value="json"
exportCard.body.querySelector("#pfExportElements").checked=true
exportCard.options.onAction("export",exportCard)
check("export card: the PIN is asked when encryption at rest is on",!callNames().includes("profiles.export")&&exportCard.body.querySelector("#pfExportError").textContent!=="")
exportCard.body.querySelector("#pfExportPin").value="2468"
exportCard.options.onAction("export",exportCard)
await wait()
check("export card: profiles.export payload",JSON.stringify(lastCall("profiles.export")[1])==='[["t1"],{"include_secret_values":false,"include_element_config":true,"format":"json","pin":"2468"}]'&&exportCard.closed==="action")
security={enc_enabled:false}
const allCard=await context.profilesOpenExport([])
allCard.body.querySelector('input[name="pfExportFormat"]:checked').value="csv"
allCard.body.querySelector("#pfExportSecrets").checked=true
allCard.options.onAction("export",allCard)
await wait()
check("export card: all profiles as CSV without PIN",JSON.stringify(lastCall("profiles.export")[1])==='[[],{"include_secret_values":true,"include_element_config":false,"format":"csv","pin":null}]')
calls.length=0
const importCard=await context.profilesOpenImport(null)
check("import card: starts on the file step",importCard.options.size==="lg"&&importCard.body.innerHTML.includes("1 File")&&importCard.actions.next.disabled===true)
await context.profilesImportPreview("D:/staged/a.json")
check("import card: preview from the staged file",JSON.stringify(lastCall("profiles.import_preview")[1])==='["D:/staged/a.json"]'&&importCard.body.innerHTML.includes("New profiles")&&importCard.body.innerHTML.includes("Already in this workspace")&&importCard.actions.next.label==="Import 3 profiles")
check("import card: review shows counts and the match",importCard.body.innerHTML.includes("3 values")&&importCard.body.innerHTML.includes("No match in this workspace")&&importCard.body.innerHTML.includes("2 values, 1 host")&&importCard.body.innerHTML.includes("Matches &quot;b&quot; by id, which has 3 ports (archived)"))
context.importState.choices[2]="Replace"
await context.profilesImportApply()
check("import card: Replace asks first, then profiles.import_apply",callNames().indexOf("confirm")>=0&&callNames().indexOf("confirm")<callNames().indexOf("profiles.import_apply")&&JSON.stringify(lastCall("profiles.import_apply")[1])==='["p9",{"0":"Merge","2":"Replace"}]'&&importCard.body.innerHTML.includes("1 added, 1 replaced")&&importCard.actions.next.label==="Done")
check("import card: done step names the profiles whose secrets were kept",importCard.body.innerHTML.includes("Kept the secret values of: b &lt;x&gt;"))
const page=read("UI","pages","targets.html"),main=read("UI","windows","main.html")
check("page: two tabs in order, no Data tab",JSON.stringify([...page.matchAll(/class="tgt-tab[^"]*" data-tab="(\w+)"/g)].map((match)=>match[1]))==='["profiles","elements"]'&&!page.includes("<span>Data</span>")&&page.includes('id="tgtWorkspaceDataBtn"')&&page.includes('id="pfDataBackBtn"')&&page.includes("<span>Elements</span>")&&!page.includes("Set Elements"))
check("page: toolbar has workspace, search, archive, import, export, new profile",["tgtWorkspaceBtn","pfListSearch","tgtArchToggle","pfImportBtn","pfExportBtn","pfNewBtn"].every((id)=>page.includes('id="'+id+'"'))&&page.includes("<span>New profile</span>")&&page.includes(">Workspace<"))
check("page: elements and data mount points, loot inside Data",page.includes('id="elementsTabPanel"')&&page.includes('id="elementsTabToolbar"')&&page.includes('id="pfDataNav"')&&page.includes('id="pfDataBody"')&&page.indexOf('id="lootTableBody"')>page.indexOf('id="pfDataBody"')&&page.includes('aria-label="Filter by profile"'))
check("page: no inline style or script",!/style=|<style|<script/.test(page))
const order=["js/components/elements.js","js/components/value-picker.js","js/components/profile-card.js","js/components/profile-values.js","js/pages/elements_tab_core.js","js/pages/elements_tab.js","js/pages/elements_tab_tools.js","js/pages/elements_tab_editor.js","js/pages/targets_data.js","js/pages/targets.js","js/pages/targets_import.js","js/pages/targets_loot.js","js/pages/profiles_list.js","js/pages/profiles_transfer.js","js/pages/profiles_form_state.js","js/pages/profiles_ports.js","js/pages/profiles_ports_picker.js","js/pages/profiles_form.js"].map((name)=>main.indexOf('src="../'+name+'"'))
check("main.html: scripts present and in order",order.every((index,position)=>index>0&&(position===0||index>order[position-1])),order)
check("main.html: stylesheets before glass.css",["css/profile-card.css","css/pages/profiles.css","css/pages/profiles_form.css","css/pages/profiles_ports.css","css/pages/profiles_icons.css","css/pages/profiles_data.css","css/pages/profiles_transfer.css","css/pages/elements_tab.css","css/pages/elements_tab_editor.css","css/value-picker.css"].every((name)=>main.indexOf('href="../'+name+'"')>0&&main.indexOf('href="../'+name+'"')<main.indexOf("css/glass.css")))
const own=[["UI","js","pages","targets.js"],["UI","js","pages","targets_data.js"],["UI","js","pages","profiles_list.js"],["UI","js","pages","profiles_transfer.js"],["UI","js","pages","targets_import.js"],["UI","css","pages","profiles.css"],["UI","css","pages","profiles_data.css"],["UI","css","pages","profiles_transfer.css"],["UI","pages","targets.html"]].map((parts)=>[parts.join("/"),read(...parts)])
check("style: no em or en dash, no comments, no storage, no direct pywebview",own.every(([,text])=>!/[\u2013\u2014]/.test(text)&&!/^\s*\/\//m.test(text)&&!/\/\*/.test(text)&&!/localStorage|sessionStorage|pywebview/.test(text)),own.filter(([,text])=>/[\u2013\u2014]|^\s*\/\/|\/\*|localStorage|sessionStorage|pywebview/m.test(text)).map(([name])=>name))
check("style: no blank lines and LF endings",own.every(([,text])=>!/\n\s*\n/.test(text)&&!text.includes("\r")))
check("style: new CSS uses theme variables only",own.filter(([name])=>name.endsWith(".css")).every(([,text])=>!/#[0-9a-f]{3,8}\b|rgba?\(/i.test(text)))
const shell=read("UI","js","pages","targets.js")
check("shell: the element table code left targets.js",!/keysTableBody|tgtRenderKeys|tgtOpenAddKeyModal|tgtOpenAuditModal|tgtOpenMergePopover|targets\.upsert_target/.test(shell))
check("shell: new cards use LoyaProfileCard, not openModal",!/openModal/.test(read("UI","js","pages","profiles_list.js"))&&!/openModal/.test(read("UI","js","pages","profiles_transfer.js")))
console.log("profiles_list: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
