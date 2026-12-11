const fs=require("fs"),path=require("path"),vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
const OUT={status:"out_of_scope",enforcement:"warn",fingerprint:"f1",scope_label:"project Acme",items:[{host:"203.0.113.9",kind:"ip",verdict:"not_included",rule:"",rule_label:""},{host:"<b>x.example.com</b>",kind:"hostname",verdict:"excluded",rule:"r",rule_label:"profile web"},{host:"192.0.2.9",kind:"ip",verdict:"in",rule:"r2",rule_label:"profile web"}],window:{ok:true,message:""},project:{uid:"pj_0123456789abcdef",id:4,name:"Acme"}}
const WINDOW={status:"outside_window",enforcement:"warn",fingerprint:"f2",scope_label:"project Acme",items:[],window:{ok:false,message:"Now is outside every test window: mon-fri 09:00-18:00 +01:00."}}
const BLOCKED=Object.assign({},OUT,{status:"blocked",enforcement:"block",fingerprint:"f3"})
const NONE={status:"no_scope",enforcement:"warn",fingerprint:"f4",items:[],window:{ok:true}}
const IN={status:"in_scope",enforcement:"warn",fingerprint:"f5",scope_label:"project Acme",items:[{host:"192.0.2.9",kind:"ip",verdict:"in"}],window:{ok:true}}
function world(options){
const opts=options||{}
const log={bridge:[],confirms:[],toasts:[],opened:[],runs:[]}
const listeners={}
const sandbox={console,Promise,JSON,Object,Array,String,Number,Date,Set,Math,RegExp,Error,setTimeout,clearTimeout,
document:{addEventListener(type,fn){listeners[type]=fn}},
bridgeResolve:(name)=>opts.missing&&opts.missing.includes(name)?null:{fn:()=>null},
bridgeCall:(name,args)=>{log.bridge.push([name,args]);const answer=(opts.bridge||{})[name];if(typeof answer==="function")return Promise.resolve().then(()=>answer(args));return Promise.resolve(answer===undefined?null:answer)},
appConfirm:(title,cfg)=>{log.confirms.push({title,cfg});if(opts.typeReason&&listeners.input)listeners.input({target:{classList:{contains:(name)=>name==="sg-reason"},value:opts.typeReason}});return Promise.resolve(opts.answer===undefined?true:opts.answer)},
showToast:(message,kind)=>log.toasts.push([message,kind]),
LoyaProjects:{open:(id,tab)=>{log.opened.push([id,tab]);return Promise.resolve()}},
goToPage:(page)=>log.opened.push(["page",page])}
sandbox.window=sandbox
vm.createContext(sandbox)
vm.runInContext(read("UI","js","components","scope-guard.js"),sandbox)
return {sandbox,log,guard:sandbox.ScopeGuard}
}
function fn(source,name){
const start=source.indexOf("\nfunction "+name+"(")
const end=source.indexOf("\nfunction ",start+1)
return source.slice(start+1,end)
}
async function main(){
let w=world({bridge:{"scope.check":OUT}})
check("check calls the bridge with the texts and the context",JSON.stringify(await w.guard.check(["nmap 203.0.113.9",""],{project_uid:"p"}))===JSON.stringify(OUT)&&w.log.bridge[0][0]==="scope.check"&&w.log.bridge[0][1][0].length===1)
w=world({missing:["scope.check"]})
check("no scope API means no check and no call",await w.guard.check(["nmap x"],{})===null&&w.log.bridge.length===0)
w=world({})
check("states",w.guard.needsConfirm(OUT)&&w.guard.needsConfirm(WINDOW)&&w.guard.needsConfirm(BLOCKED)&&!w.guard.needsConfirm(NONE)&&!w.guard.needsConfirm(IN)&&!w.guard.needsConfirm(null))
check("picker preview line counts the hosts out of scope",w.guard.previewText(OUT)==="2 hosts out of scope"&&w.guard.previewText(WINDOW)==="Outside the test window"&&w.guard.previewText(BLOCKED)==="2 hosts out of scope, blocked"&&w.guard.previewText(NONE)===""&&/In scope of project Acme/.test(w.guard.previewText(IN)),[w.guard.previewText(OUT),w.guard.previewText(WINDOW)])
check("preview html uses sg classes",/class="sg-preview sg-warn"/.test(w.guard.previewHtml(OUT))&&/sg-ok/.test(w.guard.previewHtml(IN))&&w.guard.previewHtml(NONE)==="")
const html=w.guard.confirmHtml(OUT)
check("confirm lists only the hosts out of scope, escaped, with a reason field",html.includes("203.0.113.9")&&html.includes("&lt;b&gt;x.example.com&lt;/b&gt;")&&!html.includes("<b>x")&&!html.includes("192.0.2.9")&&html.includes('class="sg-reason"')&&html.includes("not in scope")&&html.includes("excluded"))
check("blocked confirm has no reason field",!w.guard.confirmHtml(BLOCKED).includes("sg-reason")&&w.guard.confirmHtml(BLOCKED).includes("blocked"))
check("window message shown",w.guard.confirmHtml(WINDOW).includes("outside every test window"))
check("no scope line is muted and silent when off",w.guard.noScopeHtml(NONE).includes("No scope set")&&w.guard.noScopeHtml(Object.assign({},NONE,{enforcement:"off"}))==="")
w=world({bridge:{"scope.override":{token:"t1",logged:true}},typeReason:"client said yes"})
let result=await w.guard.overrideFlow(OUT,"chain")
check("override flow asks, then logs with the typed reason",result.ok===true&&result.token==="t1"&&w.log.confirms.length===1&&w.log.confirms[0].cfg.okLabel==="Run anyway"&&JSON.stringify(w.log.bridge[0])===JSON.stringify(["scope.override",["f1","chain","client said yes"]]),w.log.bridge)
w=world({answer:false})
result=await w.guard.overrideFlow(OUT,"chain")
check("cancel logs nothing",result.ok===false&&w.log.bridge.length===0)
w=world({answer:true})
result=await w.guard.overrideFlow(BLOCKED,"chain")
check("block offers Open scope only and never overrides",result.ok===false&&w.log.confirms[0].cfg.okLabel==="Open scope"&&w.log.bridge.length===0&&JSON.stringify(w.log.opened[0])===JSON.stringify([4,"scope"]))
w=world({})
result=await w.guard.overrideFlow(NONE,"chain")
check("no scope is silent",result.ok===true&&w.log.confirms.length===0)
const error=new Error("1 host is out of scope of project Acme: 203.0.113.9. ["+"scope_check:"+JSON.stringify(OUT)+"]")
check("server errors are parsed and cleaned",JSON.stringify(w.guard.parseError(error))===JSON.stringify(OUT)&&w.guard.cleanMessage(error)==="1 host is out of scope of project Acme: 203.0.113.9."&&w.guard.parseError(new Error("other"))===null)
let calls=0
w=world({bridge:{"scope.override":{token:"t9"}}})
result=await w.guard.guardCall("batch",()=>{calls++;if(calls===1)return Promise.reject(error);return Promise.resolve({ok:1})})
check("guardCall asks once and retries once",calls===2&&result.ok===1&&w.log.bridge[0][0]==="scope.override")
calls=0
w=world({answer:false})
result=await w.guard.guardCall("batch",()=>{calls++;return Promise.reject(error)})
check("guardCall returns null when the operator cancels",calls===1&&result===null)
let thrown=null
try{await world({}).guard.guardCall("batch",()=>Promise.reject(new Error("plain")))}catch(caught){thrown=caught}
check("other errors pass through",thrown&&thrown.message==="plain")
w=world({bridge:{"scope.defaults":{enforcement:"warn",check_typed:false},"scope.check":OUT},answer:false})
w.sandbox.termBindingFor=(tab)=>tab&&tab.project?tab.project:null
check("typed lines of an unbound tab are not checked when the setting is off",await w.guard.gateTyped({sessionId:"s"},"nmap 203.0.113.9")===true&&!w.log.bridge.some((call)=>call[0]==="scope.check"))
check("typed lines of a bound tab are checked",await w.guard.gateTyped({sessionId:"s",project:{uid:"pj_0123456789abcdef",targetId:"t1"}},"nmap 203.0.113.9")===false&&w.log.bridge.some((call)=>call[0]==="scope.check"&&call[1][1].project_uid==="pj_0123456789abcdef"&&call[1][1].path==="typed"))
check("full terminal mode is never checked",await w.guard.typedWanted({emulator:true,project:{uid:"x"}})===false)
const terminal=read("UI","js","components","terminal.js")
function dispatchWorld(evaluation,answer,mode){
const t=world({bridge:{"scope.check":evaluation,"scope.override":{token:"t"}},answer})
Object.assign(t.sandbox,{termCommandRisks:()=>[],termShouldConfirmRun:(m,risks)=>m==="always"||risks.length>0,termRunCommandText:(text)=>{t.log.runs.push(text);return Promise.resolve("s1")},termRunConfirmHtml:()=>"<pre>cmd</pre>",termRunDestinationLabel:()=>"BASH 1",termSecretsOf:()=>[],termProjectRunUid:()=>"pj_0123456789abcdef",termActiveBinding:()=>null})
vm.runInContext(fn(terminal,"termScopeGuard")+"\n"+fn(terminal,"termDispatchRun"),t.sandbox)
t.mode=mode||"never"
return t
}
let d=dispatchWorld(OUT,true)
await d.sandbox.termDispatchRun("nmap 203.0.113.9",{confirmMode:"never"})
check("termDispatchRun: out of scope forces the confirm even when confirms are off",d.log.confirms.length===1&&d.log.confirms[0].cfg.okLabel==="Run anyway"&&d.log.runs.length===1&&d.log.bridge.some((call)=>call[0]==="scope.override"&&call[1][1]==="terminal"))
d=dispatchWorld(OUT,false)
await d.sandbox.termDispatchRun("nmap 203.0.113.9",{confirmMode:"never"})
check("termDispatchRun: cancel runs nothing and logs nothing",d.log.runs.length===0&&!d.log.bridge.some((call)=>call[0]==="scope.override"))
d=dispatchWorld(NONE,true)
await d.sandbox.termDispatchRun("nmap 203.0.113.9",{confirmMode:"never"})
check("termDispatchRun: no scope stays silent",d.log.confirms.length===0&&d.log.runs.length===1)
d=dispatchWorld(BLOCKED,true)
await d.sandbox.termDispatchRun("nmap 203.0.113.9",{confirmMode:"never"})
check("termDispatchRun: block never runs",d.log.runs.length===0&&d.log.confirms[0].cfg.okLabel==="Open scope")
d=dispatchWorld(NONE,true)
await d.sandbox.termDispatchRun("nmap 203.0.113.9",{confirmMode:"always"})
check("termDispatchRun: the normal confirm shows the muted no scope line",d.log.confirms.length===1&&d.log.confirms[0].cfg.bodyHtml.includes("No scope set"))
d=dispatchWorld(OUT,true)
await d.sandbox.termDispatchRun("nmap x",{confirmMode:"never",resolution:{targetId:"t9",secretValues:["s3cret"]}})
const sent=d.log.bridge.find((call)=>call[0]==="scope.check")
check("termDispatchRun: the check carries the project, the picked profile and the secrets",sent&&sent[1][1].project_uid==="pj_0123456789abcdef"&&sent[1][1].target_id==="t9"&&sent[1][1].secrets[0]==="s3cret"&&sent[1][1].path==="terminal")
const picker=read("UI","js","components","value-picker.js")
check("picker: shows the scope line under the preview and checks the filled text",picker.includes('data-role="scope"')&&picker.includes("guard.previewHtml(evaluation)")&&picker.includes('path:"picker"')&&picker.includes("drawScope(view,resolution)"))
check("picker and terminal pass the project to run_candidates with a fallback",picker.includes('call("profiles.run_candidates",[texts,targetId||"",projectUid])')&&read("UI","js","components","terminal-project.js").includes('bridgeCall("profiles.run_candidates",[texts,targetId||"",projectUid])'))
global.ScopeGuard=world({}).guard
const flow=require(path.join(ROOT,"UI","js","components","flow-run.js"))
check("diagram: out of scope needs the allow box, block never runs",flow.flowRunScopeAllows(OUT,false)===false&&flow.flowRunScopeAllows(OUT,true)===true&&flow.flowRunScopeAllows(BLOCKED,true)===false&&flow.flowRunScopeAllows(NONE,false)===true&&flow.flowRunScopeAllows(null,false)===true)
check("diagram: the confirm shows the hosts and the allow box",flow.flowRunScopeHtml(OUT).includes("Allow out of scope hosts for this run")&&flow.flowRunScopeHtml(OUT).includes("203.0.113.9")&&!flow.flowRunScopeHtml(BLOCKED).includes("data-fr=\"scope\"")&&flow.flowRunScopeHtml(null)==="")
const {LoyaExtensions}=require(path.join(ROOT,"UI","js","components","extension-points.js"))
global.LoyaExtensions=LoyaExtensions
const {LoyaScopeEditor:Editor}=require(path.join(ROOT,"UI","js","components","scope-editor.js"))
check("editor registered as a project tab and a settings card",LoyaExtensions.list("projects.tabs").some((spec)=>spec.id==="scope"&&spec.label==="Scope"&&typeof spec.mount==="function")&&LoyaExtensions.list("settings.cards").some((spec)=>spec.id==="scope-checks"&&spec.section==="extensions"&&spec.title==="Scope checks"))
const view={readOnly:false,data:{settings:{enforcement:""},defaults:{enforcement:"warn"},effective:{sources:[{kind:"project",name:"Acme"},{kind:"profile",name:"web01"}],dates:[{label:"project Acme",start:"2026-12-01",end:"2026-12-20"}]},overrides:[{ts:"2026-12-02T10:00:00+00:00",path:"chain",hosts:["203.0.113.9"],reason:"<i>ok</i>"}]},rules:[{mode:"exclude",type:"domain",value:"\"><script>",note:""}],windows:[{days:["mon","tue","wed","thu","fri","sat","sun"],start_time:"09:00",end_time:"18:00",tz:"+01:00",valid_from:"",valid_to:""}],warnings:["Window 1: Time zone Europe/Paris is not supported"]}
const editor=Editor.editorHtml(view)
check("editor: rules, windows, sources, warnings and overrides are drawn escaped",editor.includes("Also from linked profiles: web01")&&editor.includes("daily")&&editor.includes("&quot;&gt;&lt;script&gt;")&&!editor.includes("<script>")&&editor.includes("&lt;i&gt;ok&lt;/i&gt;")&&editor.includes("Europe/Paris")&&editor.includes("Default (warn and ask)"))
check("editor: email and username rule types are offered",editor.includes('<option value="email">Email</option>')&&editor.includes('<option value="username">Username</option>'))
check("editor: read only when archived",!Editor.editorHtml(Object.assign({},view,{readOnly:true})).includes('data-act="save"'))
check("editor: payload drops empty rules",JSON.stringify(Editor.payloadOf({rules:[{value:""},{value:"192.0.2.1"}],windows:[],enforcement:"block"}))==='{"rules":[{"value":"192.0.2.1"}],"windows":[],"settings":{"enforcement":"block"}}')
check("editor: days text survives a redraw before saving",Editor.daysText(["mon","tue"])==="mon,tue"&&Editor.daysText("mon-fri")==="mon-fri"&&Editor.readDays("")==="mon,tue,wed,thu,fri,sat,sun")
const files=[["UI","js","components","scope-guard.js"],["UI","js","components","scope-editor.js"]]
for(const parts of files){const source=read(...parts);check("style "+parts[parts.length-1]+": no blank lines, comments or long dashes",!/\n\s*\n/.test(source)&&!/(^|[^:"'])\/\/(?!\S*["'])|\/\*/.test(source)&&!/[\u2013\u2014]/.test(source))}
const css=read("UI","css","scope.css")
check("css one rule per line, sg and se prefixes, WebKitGTK safe",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)&&/^\.(sg|se)-/.test(line))&&!/:has\(|color-mix|@container/.test(css))
console.log((failed?"FAIL":"PASS")+" scope_guard: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
}
main().catch((error)=>{console.log("FAIL scope_guard: "+(error&&error.stack||error));process.exitCode=1})
