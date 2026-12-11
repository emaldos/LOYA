const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","tools-osint.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function fakeNode(tag){
const node={tagName:String(tag).toUpperCase(),className:"",textContent:"",children:[],attributes:{},listeners:{},type:"",value:"",checked:false,disabled:false,
appendChild(child){this.children.push(child);return child},
setAttribute(name,value){this.attributes[name]=String(value)},
addEventListener(type,fn){this.listeners[type]=fn},
querySelector(){return null}}
Object.defineProperty(node,"innerHTML",{set(){throw new Error("innerHTML is not used in tools-osint.js")},get(){return ""}})
return node
}
global.document={createElement:fakeNode,addEventListener(){},readyState:"complete"}
function allText(node){return [node.textContent].concat((node.children||[]).map(allText)).join(" ")}
function find(node,predicate){if(predicate(node))return node;for(const child of node.children||[]){const hit=find(child,predicate);if(hit)return hit}return null}
const O=require(path.join(ROOT,"UI","js","components","tools-osint.js"))
const SPECS=[{key:"sherlock",version:1,touches:"contacts_third_parties",inputs:["username"],contacts:["About 400 social networks"],sends:"The username.",providers:[],parses_output:true},{key:"amass",version:1,touches:"passive",inputs:["domain"],contacts:["Public data sources."],providers:["shodan","censys"],key_flag:"-config",parses_output:true},{key:"holehe",version:1,touches:"contacts_third_parties",inputs:["email"],contacts:["About 120 websites"],parses_output:true}]
const SHERLOCK={id:"b_sherlock",name:"Sherlock",binary:"sherlock",kind:"cli",integration:{key:"sherlock",version:1,config:{}}}
const AMASS={id:"b_amass",name:"Amass",binary:"amass",kind:"cli",integration:{key:"amass",version:1,config:{}}}
const HOLEHE={id:"b_holehe",name:"holehe",binary:"/usr/bin/holehe",kind:"cli",integration:{key:"holehe",version:1,config:{}}}
const NMAP={id:"b_nmap",name:"Nmap",binary:"nmap",kind:"cli",integration:{key:"nmap",version:1,config:{}}}
async function main(){
eq("touch labels",["local","passive","contacts_target","contacts_third_parties","x"].map(O.toolsOsintTouchLabel),["Local only","Public sources","Contacts the target","Contacts third parties",""])
check("only third-party tools ask first",O.toolsOsintNeedsConfirmFor("contacts_third_parties")&&!O.toolsOsintNeedsConfirmFor("passive")&&!O.toolsOsintNeedsConfirmFor("contacts_target"))
eq("the badge says contacts third parties",O.toolsOsintBadgeFor("contacts_third_parties").label,"contacts third parties")
eq("no badge for passive tools",O.toolsOsintBadgeFor("passive"),null)
eq("the spec is found by the tool slot",O.toolsOsintSpecFor(SHERLOCK,SPECS).key,"sherlock")
eq("a newer slot than the spec is not used",O.toolsOsintSpecFor({integration:{key:"sherlock",version:2}},SPECS),null)
eq("touches come from the spec first",O.toolsOsintTouchesFor({touches:"passive"},SPECS[0]),"contacts_third_parties")
eq("touches fall back to the tool record",O.toolsOsintTouchesFor({touches:"passive"},null),"passive")
eq("scope inputs carry the kind and the program",O.toolsOsintScopeInputsFor(HOLEHE,SPECS[2]),{kinds:["email"],program:"holehe"})
eq("domain tools need no identity inputs",O.toolsOsintScopeInputsFor(AMASS,SPECS[1]),null)
eq("commands map to the tool behind them",[O.toolsOsintCommandTool("sherlock jexample --print-found",[SHERLOCK,AMASS]),O.toolsOsintCommandTool("sudo amass enum -d example.com",[SHERLOCK,AMASS]),O.toolsOsintCommandTool("proxychains4 -q -f /tmp/p.conf sherlock jexample",[SHERLOCK]),O.toolsOsintCommandTool("cd -- ~/work && amass enum",[AMASS]),O.toolsOsintCommandTool("ls -la",[SHERLOCK])].map((tool)=>tool?tool.id:null),["b_sherlock","b_amass","b_sherlock","b_amass",null])
eq("hidden or GUI tools are not matched",O.toolsOsintCommandTool("sherlock x",[Object.assign({},SHERLOCK,{hidden:true})]),null)
const sherlockOut="[*] Checking username jexample on:\n\n[+] GitHub: https://www.github.com/jexample\n[+] GitLab: https://gitlab.com/jexample\n[-] Nope: Not Found!\n"
eq("found lines are counted for sherlock",O.toolsOsintResultCount("sherlock",sherlockOut),2)
eq("nothing found is zero",O.toolsOsintResultCount("holehe","[-] instagram.com\n"),0)
eq("JSON lines are counted",O.toolsOsintResultCount("subfinder",'{"host":"a.example.com"}\n{"host":"b.example.com"}\n'),2)
eq("name lists are counted",O.toolsOsintResultCount("amass","www.example.com\nmail.example.com\nnoise here\n"),2)
eq("colour codes do not hide results",O.toolsOsintResultCount("sherlock","\u001b[32m[+] GitHub: https://github.com/x\u001b[0m\n"),1)
eq("key state text never holds a key",[O.toolsOsintKeyStateText({set:true,store:"keyring",masked:"...ABCD"}),O.toolsOsintKeyStateText({set:false}),O.toolsOsintKeyStateText({set:false,stored_but_locked:true}),O.toolsOsintKeyStateText(null)],["Saved in the OS keyring, ...ABCD","Not set","Saved, unlock LOYA NG to use it","Not set"])
eq("result message",[O.toolsOsintResultMessage("Sherlock",23),O.toolsOsintResultMessage("holehe",1)],["Sherlock found 23 results","holehe found 1 result"])
const hostile='<img src=x onerror="alert(1)">'
const row=O.toolsOsintPrivacyRowNode({key:"sherlock",tool:hostile,touches:"contacts_third_parties",touches_label:"Contacts third parties",confirm:true,contacts:[hostile],sends:"The username.",providers:[],key_note:""})
check("privacy rows are built with textContent",allText(row).indexOf(hostile)>=0&&find(row,(node)=>node.className==="tl-osint-row-name").textContent===hostile)
check("privacy rows show the first run note",allText(row).indexOf("Asks before the first run per profile")>=0)
const keyRow=O.toolsOsintPrivacyRowNode({key:"amass",tool:"Amass",touches:"passive",contacts:["x"],providers:[{id:"shodan",label:"Shodan",host:"api.shodan.io"}],key_flag:"-config"})
check("privacy rows list where keys go and the config flag",allText(keyRow).indexOf("Shodan (api.shodan.io)")>=0&&allText(keyRow).indexOf("(-config)")>=0)
const panel=O.toolsOsintPrivacyNode({never:["LOYA NG itself sends nothing for OSINT."],rows:[{key:"a",tool:"A",touches:"local",contacts:["Nothing"]},{key:"b",tool:"B",touches:"passive",contacts:["x"]}]})
eq("the privacy panel has the never list and one row per tool",panel.children.length,3)
const calls=[],toasts=[],cards=[]
let ackReply={needed:true,remembered:true,contacts:["About 400 social networks"],sends:"The username."}
let cardAnswer="run"
global.bridgeCall=(name,args)=>{calls.push([name,args||[]]);if(name==="tools.osint_ack_state")return Promise.resolve(ackReply);if(name==="tools.osint_acknowledge")return Promise.resolve({acknowledged:true});if(name==="tools.osint_overview")return Promise.resolve({providers:[],storage:{keyring:true},result_toast:{sherlock:true}});if(name==="tools.osint_release")return Promise.resolve({released:true});return Promise.resolve(null)}
global.LoyaTools={integrations:()=>SPECS,loaded:()=>true,list:()=>[SHERLOCK,AMASS,HOLEHE,NMAP],onChange(){}}
global.LoyaProfileCard={open(options){cards.push(options);const card={close(reason){if(options.onClose)options.onClose(reason)}};setTimeout(()=>{if(cardAnswer==="run")options.onAction("run",card);else card.close("close")},0);return card}}
global.showToast=(message,kind,place,options)=>toasts.push({message,kind,options})
const L=O.LoyaToolsOsint
eq("the badge comes from the backend spec",L.badge(SHERLOCK).tone,"third")
eq("amass has no badge",L.badge(AMASS),null)
eq("passive tools run without a question",await L.confirmThirdParty(AMASS,{targetId:"t1"}),true)
check("passive tools do not call the bridge",!calls.some((call)=>call[0]==="tools.osint_ack_state"))
eq("sherlock asks on the first run for a profile",await L.confirmThirdParty(SHERLOCK,{targetId:"t1",targetName:"Example Corp"}),true)
eq("one card was shown",cards.length,1)
check("the card names what is contacted",allText(cards[0].body).indexOf("About 400 social networks")>=0&&allText(cards[0].body).indexOf("Example Corp")>=0)
check("the yes is remembered for the profile",calls.some((call)=>call[0]==="tools.osint_acknowledge"&&call[1][0]==="b_sherlock"&&call[1][1]==="t1"))
ackReply={needed:false}
eq("a confirmed profile is not asked again",await L.confirmThirdParty(SHERLOCK,{targetId:"t1"}),true)
eq("still one card",cards.length,1)
ackReply={needed:true,remembered:false,contacts:["About 120 websites"]}
cardAnswer="close"
eq("closing the card stops the run",await L.confirmThirdParty(HOLEHE,{targetId:""}),false)
check("a no is never stored",!calls.some((call)=>call[0]==="tools.osint_acknowledge"&&call[1][0]==="b_holehe"))
cardAnswer="run"
eq("a run without a profile asks",await L.confirmThirdParty(HOLEHE,{targetId:""}),true)
const before=cards.length
eq("and is remembered for the session only",await L.confirmThirdParty(HOLEHE,{targetId:""}),true)
eq("no new card for the same session",cards.length,before)
await L.release({osint_keys:{token:"0123456789abcdef"}})
check("a cancelled launch releases its key file",calls.some((call)=>call[0]==="tools.osint_release"&&call[1][0]==="0123456789abcdef"))
const releases=calls.filter((call)=>call[0]==="tools.osint_release").length
await L.release({line:"x"})
eq("a plan without keys releases nothing",calls.filter((call)=>call[0]==="tools.osint_release").length,releases)
await L.load(true)
const tab={sessionId:"s1",buffer:"$ sherlock jexample\n"+sherlockOut}
const job={jobId:"j1",command:"sherlock jexample --print-found",startIdx:20,endIdx:null}
const ended=L.jobEnded(tab,job,{exitCode:0})
eq("a finished sherlock run offers the review",ended&&ended.message,"Sherlock found 2 results")
check("the toast carries the review action",toasts.length&&toasts[toasts.length-1].options.action.label==="Review in OSINT")
eq("a failed run offers nothing",L.jobEnded(tab,job,{exitCode:1}),null)
eq("a tool without the opt in offers nothing",L.jobEnded({sessionId:"s1",buffer:"www.example.com\n"},{jobId:"j2",command:"amass enum -d example.com",startIdx:0},{exitCode:0}),null)
eq("an empty result offers nothing",L.jobEnded({sessionId:"s1",buffer:"[-] none\n"},{jobId:"j3",command:"sherlock x",startIdx:0},{exitCode:0}),null)
eq("the global hook never throws",O.toolsOsintJobEnded(null,null,null),null)
check("no innerHTML in tools-osint.js",SOURCE.indexOf("innerHTML")<0)
check("no inline style in tools-osint.js",!/\.style\.|style=/.test(SOURCE))
check("no em or en dash",!/[\u2013\u2014]/.test(SOURCE))
check("key inputs are password fields without autocomplete",/input\.type="password"/.test(SOURCE)&&/input\.autocomplete="off"/.test(SOURCE))
check("inputs are cleared after a save",SOURCE.indexOf('inputs[id].value=""')>=0)
const launch=read("UI","js","components","tools-launch.js")
check("launch asks the third-party question before running",/thirdParty\(tool,filled\)\.then\(\(allowed\)=>\{\nif\(!allowed\)return drop\(\)/.test(launch))
check("launch passes the scope inputs to the run",launch.indexOf("runLine(filled.text,inputs?{scopeInputs:inputs}:null)")>=0)
check("launch keeps the spec fields the badge needs",launch.indexOf("touches:text(spec.touches)")>=0&&launch.indexOf("providers:Array.isArray(spec.providers)")>=0)
const page=read("UI","js","pages","tools.js")
check("the tools page shows the badge",page.indexOf("LoyaToolsOsint.badge(tool)")>=0)
check("the tools page opens keys and privacy",page.indexOf("LoyaToolsOsint.openKeys(null)")>=0&&page.indexOf("LoyaToolsOsint.openPrivacy()")>=0)
check("the editor mounts the OSINT section",read("UI","js","pages","tools_editor.js").indexOf("LoyaToolsOsint.mountEditor(body,tool)")>=0)
const css=read("UI","css","pages","tools_osint.css")
check("css: one rule per line, no blank lines",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&css.indexOf("\n\n")<0)
check("css: no WebKitGTK unsafe features",!/:has\(|color-mix|@container/.test(css))
const D=require(path.join(ROOT,"UI","js","pages","tools_detect.js"))
eq("output notes list held, Loot, screenshots and raw output",D.toolsOutputOsintNotes({osint:{held:2,credentials:1},screenshot_count:3,raw_kept:true,osint_review:true}),["2 results held for your review (personal, out of scope or in conflict).","1 credential goes to Loot, never into the profile.","3 screenshots will be attached as sealed evidence.","The raw output is kept as sealed evidence, with secrets removed.","New results wait unchecked in the OSINT review of the profile."])
eq("output input kind follows the spec",[D.toolsOutputInputKind(SPECS[2]),D.toolsOutputInputKind(SPECS[0]),D.toolsOutputInputKind(SPECS[1])],["email","username",""])
eq("output options carry the typed value",D.toolsOutputOptions(SPECS[0],{value:" jexample "}),{username:"jexample"})
check("output input html is escaped and labelled",D.toolsOutputInputHtml(SPECS[2]).indexOf("Email the tool checked")>=0&&D.toolsOutputInputHtml(SPECS[1])==="")
check("output preview html lists the notes escaped",D.toolsOutputPreviewHtml({format_label:"<b>",counts:{},rows:[],osint:{held:1}}).indexOf("&lt;b&gt;")>=0&&D.toolsOutputPreviewHtml({counts:{},rows:[],osint:{held:1}}).indexOf("tl-out-notes")>=0)
console.log("tools_osint: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
