const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const S=require(path.join(ROOT,"UI","js","pages","osint_summary_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const HOSTILE='<img src=x onerror="alert(1)">'
const raw={items:[
{id:1,ref:"txt:1",kind:"retype",text:"192.168.1.40 looks like an IPv4 address in a private range (RFC 1918). Make it a Host?",masked_text:"192.168.1.40 looks like an IPv4 address in a private range (RFC 1918). Make it a Host?",confidence:"sure",proposed:{type:"host",value:"192.168.1.40"}},
{id:2,ref:"txt:2",kind:"retype",text:"jane@example.com looks like an email address at example.com. Make it an Email?",masked_text:"j***@example.com looks like an email address at example.com. Make it an Email?",confidence:"sure",proposed:{type:"email"}},
{id:3,ref:"txt:3",kind:"link",text:"This note mentions host web01. Link them?",confidence:"sure",proposed:{to_ref:"rec:hosts:r_000000000001",relation:"mentions",type:"host"}},
{id:4,ref:"val:company.business_emails:v_000000000001",kind:"merge",text:"This matches email jane@example.com. Merge them?",masked_text:"This matches email j***@example.com. Merge them?",confidence:"sure",proposed:{into_ref:"val:employees.work_emails:v_000000000002",type:"email"}},
{id:4,ref:"txt:9",kind:"merge",text:"duplicate id"},
{id:5,ref:"txt:5",kind:HOSTILE,text:"unknown kind"},
{id:"x",ref:"txt:6",kind:"link",text:"bad id"},
{id:7,ref:"",kind:"link",text:"no ref"},
{id:8,ref:"txt:8",kind:"link",text:""},
null,"text",42
],settings:{apply_sure_suggestions:true},writable:true}
const found=S.osmNormalizeSuggestions(raw)
eq("suggestions: only well formed rows are kept, once each",found.items.map((item)=>[item.id,item.ref,item.kind]),[[1,"txt:1","retype"],[2,"txt:2","retype"],[3,"txt:3","link"],[4,"val:company.business_emails:v_000000000001","merge"]])
eq("suggestions: totals and flags",[found.total,found.applySure,found.writable],[4,true,true])
eq("suggestions: a broken answer is an empty list",[S.osmNormalizeSuggestions(null).items,S.osmNormalizeSuggestions({items:"x"}).total,S.osmNormalizeSuggestions({}).applySure,S.osmNormalizeSuggestions({settings:{apply_sure_suggestions:"yes"}}).applySure,S.osmNormalizeSuggestions({writable:"true"}).writable],[[],0,false,false,false])
eq("suggestions: personal values stay masked until revealed",[S.osmSuggestionText(found.items[1],false),S.osmSuggestionText(found.items[1],true),S.osmSuggestionText(found.items[3],false)],["j***@example.com looks like an email address at example.com. Make it an Email?","jane@example.com looks like an email address at example.com. Make it an Email?","This matches email j***@example.com. Merge them?"])
eq("suggestions: without a masked text the text is shown",[S.osmSuggestionText(found.items[2],false),S.osmSuggestionText(null,true)],["This note mentions host web01. Link them?",""])
eq("suggestions: the proposal is read by name only",[found.items[0].proposed,found.items[2].proposed,found.items[3].proposed.intoRef],[{type:"host",toRef:"",intoRef:"",relation:""},{type:"host",toRef:"rec:hosts:r_000000000001",intoRef:"",relation:"mentions"},"val:employees.work_emails:v_000000000002"])
eq("suggestions: an entity sees its own, the profile sees all",[S.osmSuggestionsFor(found.items,"txt:1",false).map((item)=>item.id),S.osmSuggestionsFor(found.items,"txt:404",false).length,S.osmSuggestionsFor(found.items,"tgt:abc",true).length,S.osmSuggestionsFor(null,"txt:1",true)],[[1],0,4,[]])
eq("suggestions: the accept button says what happens",found.items.map(S.osmAcceptLabel).concat([S.osmAcceptLabel(null),S.osmAcceptLabel({kind:"retype",proposed:{type:"username"}}),S.osmAcceptLabel({kind:"retype",proposed:{}})]),["Make it a Host","Make it an Email","Link them","Merge","Accept","Make it a Username","Make it"])
eq("suggestions: hostile text stays plain text",[S.osmNormalizeSuggestion({id:1,ref:"txt:1",kind:"link",text:HOSTILE}).text,S.osmNormalizeSuggestion({id:1,ref:"txt:1",kind:"link",text:"x".repeat(900)}).text.length,S.osmNormalizeSuggestion({id:1,ref:"txt:1",kind:"link",text:"t",confidence:HOSTILE}).confidence],[HOSTILE,400,"sure"])
eq("decide: the toast says what happened",[S.osmDecisionToast({status:"dismissed"},found.items[0]),S.osmDecisionToast({status:"accepted",held:true,message:"Held."},found.items[1]),S.osmDecisionToast({status:"accepted",held:false},found.items[0]).text,S.osmDecisionToast({status:"accepted"},found.items[2]).text,S.osmDecisionToast({status:"accepted"},found.items[3]).text,S.osmDecisionToast(null,null).text],[{text:"Suggestion dismissed. It will not come back.",kind:"info"},{text:"Held.",kind:"info"},"Type changed","Linked","Merged","Type changed"])
eq("completeness: tone bands",[-1,0,39,40,74,75,100,"x",null,true].map(S.osmTone),["none","low","low","mid","mid","high","high","none","none","none"])
eq("completeness: percent is clamped",[S.osmPercent(140),S.osmPercent(-5),S.osmPercent("33"),S.osmPercent(33.6),S.osmPercent(""),S.osmPercent(undefined)],[100,-1,33,34,-1,-1])
eq("completeness: the line under the bar",[S.osmCompletenessText({completeness:33,missing:["Work emails","Work phone numbers"]}),S.osmCompletenessText({completeness:80,missing:["Registrar"]}),S.osmCompletenessText({completeness:100,missing:[]}),S.osmCompletenessText({completeness:0,missing:["Type"],to_sort:true}),S.osmCompletenessText({completeness:-1}),S.osmCompletenessText(null)],["33% complete, 2 key fields missing","80% complete, 1 key field missing","All key fields are filled","To sort: this note has no type yet","",""])
const summary=S.osmNormalizeSummary({target_id:"abc",total:4,counts:{person:1,host:2,text:1,[HOSTILE]:9,domain:0},completeness:{overall:47,by_type:{person:33,host:40},profile:17,profile_missing:["Legal name"]},to_sort:1,unchecked:0,held:2,suggestions:1,missing_top:[{type:"host",label:"Operating system",count:2},{type:"",label:"x",count:1},{type:"person",label:"",count:1},null],least_complete:[{ref:"rec:employees:r_000000000001",type:"person",label:"Jane Example",personal:true,completeness:33,missing:["Work emails"]},{ref:"",type:"host"}],settings:{apply_sure_suggestions:false},writable:true})
eq("summary: rows by count, hostile types dropped",summary.rows,[{type:"host",count:2,completeness:40},{type:"person",count:1,completeness:33},{type:"text",count:1,completeness:-1}])
eq("summary: numbers and flags",[summary.total,summary.overall,summary.profile,summary.profileMissing,summary.toSort,summary.held,summary.suggestions,summary.unchecked,summary.applySure,summary.writable],[4,47,17,["Legal name"],1,2,1,0,false,true])
eq("summary: missing and least complete are cleaned",[summary.missing,summary.least.map((row)=>[row.ref,row.type,row.completeness,row.missing])],[[{type:"host",label:"Operating system",count:2}],[["rec:employees:r_000000000001","person",33,["Work emails"]]]])
eq("summary: what waits for the operator",[S.osmWaiting(summary),S.osmWaiting({toSort:2,suggestions:3,held:1,unchecked:1}),S.osmWaiting(null)],[["1 note to sort","1 suggestion waiting","2 items held for review"],["2 notes to sort","3 suggestions waiting","1 item held for review","1 result to check"],[]])
eq("summary: a broken answer is empty",[S.osmNormalizeSummary(null).total,S.osmNormalizeSummary("x").rows,S.osmNormalizeSummary({counts:[1,2]}).rows,S.osmNormalizeSummary({}).overall],[0,[],[],-1])
eq("labels: types in one and many",[S.osmTypeLabel("person"),S.osmTypeLabel("person",true),S.osmTypeLabel("text",true),S.osmTypeLabel("custom_kind"),S.osmTypeLabel(HOSTILE),S.osmTypeLabel("")],["Person","People","Text notes","Custom kind","Other","Other"])
const pages=["osint_summary_core.js","osint_summary.js","osint_detail.js"].map((name)=>[name,fs.readFileSync(path.join(ROOT,"UI","js","pages",name),"utf8")])
pages.forEach(([name,text])=>{
;["innerHTML","outerHTML","insertAdjacentHTML","document.write","eval("].forEach((word)=>check(name+" never uses "+word,text.indexOf(word)<0))
check(name+" has no blank lines or dashes",!/\n\s*\n/.test(text)&&!/[\u2013\u2014]/.test(text))
check(name+" has LF line endings",text.indexOf("\r")<0)
})
const panel=pages[1][1],detail=pages[2][1]
check("panel: every call is one of the contract calls",(panel.match(/osvCall\("([a-z_]+)"/g)||[]).every((call)=>["suggestions","summary","suggestion_decide","settings_save"].indexOf(call.slice(9,-1))>=0))
check("panel: calls are guarded by a feature check",panel.indexOf('ossAvailable("suggestions")')>0&&panel.indexOf('ossAvailable("summary")')>0)
check("panel: accept and dismiss are both offered",panel.indexOf('ossDecide(item,"accept")')>0&&panel.indexOf('ossDecide(item,"dismiss")')>0)
check("detail: the entity menu keeps its signature",/\nfunction osvEntityMenu\(anchor,ref\)\{/.test(detail))
check("detail: the drawer asks for the studio sections and never breaks without them",detail.indexOf("osvDetailStudio(side,ref,entity,reason)")>0&&detail.indexOf('typeof ossDetailSections==="function"')>0)
const vm=require("vm")
function fakeNode(tag){
const node={tag,className:"",textContent:"",children:[],attributes:{},listeners:{},checked:false,parent:null}
node.classList={add:(name)=>{node.className=(node.className+" "+name).trim()}}
node.appendChild=(child)=>{child.parent=node;node.children.push(child);return child}
node.setAttribute=(name,value)=>{node.attributes[name]=String(value)}
node.addEventListener=(name,handler)=>{node.listeners[name]=handler}
return node
}
function walk(node,found){found.push(node);node.children.forEach((child)=>walk(child,found));return found}
function texts(node){return walk(node,[]).map((item)=>item.textContent).filter(Boolean)}
function byClass(node,name){return walk(node,[]).filter((item)=>(" "+item.className+" ").indexOf(" "+name+" ")>=0)}
const calls=[],toasts=[]
let renders=0,reloads=0,side=null,answers={}
const sandbox={console,Promise,Set,Math,Number,String,Array,Object,JSON,isFinite}
sandbox.osvState={view:{},targetId:"abc",detailRef:"tgt:abc",reveal:false,byRef:new Map([["tgt:abc",{}],["txt:1",{}],["txt:2",{}],["rec:employees:r_000000000001",{}]])}
sandbox.osvEl=(tag,className,text,attributes)=>{const node=fakeNode(tag);node.className=className||"";if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text);Object.keys(attributes||{}).forEach((key)=>{if(attributes[key]!==false&&attributes[key]!==undefined&&attributes[key]!==null)node.setAttribute(key,attributes[key]===true?"":attributes[key])});return node}
sandbox.osvIcon=(name)=>sandbox.osvEl("i","icon icon-"+name)
sandbox.osvButton=(className,label,icon,attributes)=>{const button=sandbox.osvEl("button",className,"",attributes);if(icon)button.appendChild(sandbox.osvIcon(icon));if(label)button.appendChild(sandbox.osvEl("span","",label));return button}
sandbox.osvDetailSection=(title,count)=>{const section=sandbox.osvEl("section","osv-detail-section");section.appendChild(sandbox.osvEl("h4","osv-detail-title",title+(count===undefined||count===null?"":" "+count)));return section}
sandbox.osvEntityChip=(ref)=>sandbox.osvEl("button","osv-entity-chip",ref,{"data-open":ref})
sandbox.osvCall=(method,args)=>{calls.push([method,args]);const answer=answers[method];return answer instanceof Error?Promise.reject(answer):Promise.resolve(answer)}
sandbox.osvToast=(text,kind)=>toasts.push([text,kind])
sandbox.osvFail=(error,fallback)=>toasts.push([fallback,"error"])
sandbox.osvReload=()=>{reloads++;sandbox.osvState.view={};sandbox.osvDetailRender();return Promise.resolve(true)}
sandbox.osvDetailOpen=(ref)=>{sandbox.osvState.detailRef=ref}
sandbox.oscText=(value)=>value===undefined||value===null?"":String(value)
sandbox.oscPlural=(count,word)=>count+" "+word+(count===1?"":"s")
sandbox.oscErrorText=(error,fallback)=>fallback
sandbox.bridgeResolve=(name)=>name!=="osint.missing"
const paint=(entity)=>{side=fakeNode("aside");sandbox.ossDetailSections(side,sandbox.osvState.detailRef,entity,sandbox.reason||"")}
let shown={root:true,completeness:17,missing:[]}
sandbox.osvDetailRender=()=>{renders++;paint(shown)}
vm.createContext(sandbox)
vm.runInContext(pages[0][1]+"\n"+pages[1][1],sandbox)
const settle=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function panelChecks(){
answers={suggestions:raw,summary:{target_id:"abc",total:4,counts:{person:1,host:2,text:1},completeness:{overall:47,by_type:{person:33,host:40}},to_sort:1,held:2,suggestions:4,missing_top:[{type:"host",label:"Operating system",count:2}],least_complete:[{ref:"rec:employees:r_000000000001",type:"person",label:"Jane Example",completeness:33,missing:["Work emails"]}],settings:{apply_sure_suggestions:true}},suggestion_decide:{ok:true,status:"accepted",held:false,kind:"retype",entity:{ref:"txt:2"}},settings_save:{settings:{apply_sure_suggestions:false}}}
paint(shown)
eq("panel: the first paint shows skeletons and asks once",[byClass(side,"pf-skeleton").length,calls.map((call)=>call[0])],[2,["suggestions","summary"]])
await settle()
eq("panel: both calls carry the target",calls.map((call)=>call[1]),[[{target_id:"abc"}],[{target_id:"abc"}]])
eq("panel: the profile shows every suggestion, masked",[byClass(side,"oss-suggestion").length,byClass(side,"oss-suggestion-text").map((node)=>node.textContent)[1]],[4,"j***@example.com looks like an email address at example.com. Make it an Email?"])
check("panel: the summary shows counts, what waits and what is missing",["47% of the key fields are filled across 4 items","Hosts","People","Text notes","1 note to sort","2 items held for review","Operating system (hosts: 2)"].every((text)=>texts(side).indexOf(text)>=0),JSON.stringify(texts(side)))
eq("panel: the switch mirrors the setting",byClass(side,"oss-apply")[0].children[0].checked,true)
const before=calls.length
paint(shown);paint(shown)
eq("panel: repainting does not ask again",calls.length,before)
sandbox.osvState.reveal=true
paint(shown)
eq("panel: reveal shows the full text",byClass(side,"oss-suggestion-text").map((node)=>node.textContent)[1],"jane@example.com looks like an email address at example.com. Make it an Email?")
sandbox.osvState.reveal=false
sandbox.osvState.detailRef="txt:1"
shown={root:false,to_sort:true,completeness:0,missing:["Type"]}
paint(shown)
eq("panel: a note sees its own suggestion and the to sort line",[byClass(side,"oss-suggestion").length,byClass(side,"oss-accept")[0].children[1].textContent,texts(side).indexOf("To sort: this note has no type yet")>=0,byClass(side,"oss-apply").length],[1,"Make it a Host",true,0])
sandbox.osvState.detailRef="rec:employees:r_000000000001"
shown={root:false,completeness:33,missing:["Work emails","Work phone numbers"]}
paint(shown)
eq("panel: an entity without suggestions shows its completeness only",[byClass(side,"oss-suggestion").length,byClass(side,"oss-bar")[0].attributes.value,byClass(side,"oss-missing-item").map((node)=>node.textContent)],[0,"33",["Work emails","Work phone numbers"]])
sandbox.osvState.detailRef="txt:1"
shown={root:false,to_sort:true,completeness:0,missing:["Type"]}
sandbox.reason="Record an authorization first"
paint(shown)
eq("panel: without write access accept is off with the reason, dismiss stays",[byClass(side,"oss-accept")[0].attributes.disabled,byClass(side,"oss-accept")[0].attributes.title,byClass(side,"oss-dismiss")[0].attributes.disabled],["","Record an authorization first",undefined])
sandbox.reason=""
paint(shown)
byClass(side,"oss-accept")[0].listeners.click()
await settle();await settle()
eq("panel: accept calls decide, reloads and opens the new entity",[calls[calls.length-2],reloads,sandbox.osvState.detailRef,toasts[toasts.length-1]],[["suggestion_decide",[{id:1,action:"accept",target_id:"abc"}]],1,"txt:2",["Type changed","success"]])
eq("panel: a new view asks for fresh suggestions",calls[calls.length-1][0],"suggestions")
answers.suggestion_decide={ok:true,status:"dismissed"}
await settle()
sandbox.osvState.detailRef="txt:2"
paint(shown)
byClass(side,"oss-dismiss")[0].listeners.click()
await settle();await settle()
eq("panel: dismiss says it will not come back",[calls.filter((call)=>call[0]==="suggestion_decide").pop()[1][0].action,toasts[toasts.length-1][0]],["dismiss","Suggestion dismissed. It will not come back."])
answers.suggestion_decide=new Error("gone")
await settle()
paint(shown)
byClass(side,"oss-accept")[0].listeners.click()
await settle();await settle()
eq("panel: a failed decision is reported and the panel recovers",[toasts[toasts.length-1],byClass(side,"oss-accept").length>0],[["The suggestion could not be applied","error"],true])
sandbox.osvState.detailRef="tgt:abc"
shown={root:true,completeness:17,missing:[]}
paint(shown)
await settle();await settle()
const input=byClass(side,"oss-apply")[0].children[0]
input.checked=false
input.listeners.change()
await settle()
eq("panel: the switch saves the setting",[calls.filter((call)=>call[0]==="settings_save").pop()[1],byClass(side,"oss-apply")[0].children[0].checked],[[{apply_sure_suggestions:false}],false])
answers.suggestions=new Error("locked")
sandbox.osvState.view={}
paint(shown)
await settle();await settle()
check("panel: a failed load shows a plain message and does not loop",texts(side).indexOf("The suggestions could not be loaded")>=0&&calls.filter((call)=>call[0]==="suggestions").length<12)
}
const css=fs.readFileSync(path.join(ROOT,"UI","css","pages","osint_summary.css"),"utf8")
check("css: one rule per line, no remote assets",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&css.indexOf("http")<0&&css.indexOf("\r")<0)
panelChecks().catch((error)=>{failed++;console.log("  FAIL  panel checks crashed  ->  "+(error&&error.stack||error))}).then(()=>{
console.log(failed?"osint_suggestions: "+failed+" failed, "+passed+" passed":"osint_suggestions: all "+passed+" checks passed")
process.exit(failed?1:0)
})
