const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const TERMINAL=read("UI","js","components","terminal.js")
const PROJECT=read("UI","js","components","terminal-project.js")
const MINI_TERMINAL=read("UI","js","windows","mini-terminal.js")
const CSS=read("UI","css","terminal.css")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function element(id){
const classes=new Set()
const found={}
const self={id,children:[],dataset:{},value:"",textContent:"",innerHTML:"",title:"",className:"",removed:false,
classList:{add:(name)=>classes.add(name),remove:(name)=>classes.delete(name),contains:(name)=>classes.has(name),toggle:(name,on)=>{const wanted=on===undefined?!classes.has(name):!!on;if(wanted)classes.add(name);else classes.delete(name);return wanted}},
classes,addEventListener(){},setAttribute(){},appendChild(child){this.children.push(child);return child},insertBefore(child){this.children.push(child);found[".terminal-pane-tag"]=child;child.remove=()=>{child.removed=true;delete found[".terminal-pane-tag"]};return child},
querySelector:(selector)=>found[selector]||null,querySelectorAll:()=>[],found}
return self
}
function load(extra,answers){
const calls=[],islands=[],els={}
const get=(id)=>els[id]=els[id]||element(id)
const context={console,setTimeout:(fn)=>fn(),clearTimeout,setInterval,clearInterval,Promise,
document:{hidden:false,hasFocus:()=>true,getElementById:(id)=>extra?get(id):null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},createElement:()=>element("new"),body:{appendChild(){}},readyState:"complete"},
window:{},navigator:{},requestAnimationFrame:()=>0,showToast(){},showStatusIsland:(text)=>islands.push(text),appConfirm:()=>Promise.resolve(false),openModal(){},closeModal(){},
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});const answer=answers&&answers[name];return Promise.resolve(answer===undefined?null:answer)}}
vm.createContext(context)
vm.runInContext(TERMINAL+"\n"+PROJECT+"\n"+(extra||"")+"\n;this.T=termState;this.TAGS=TERM_TAGS;this.LABELS=TERM_TAG_LABELS",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderActiveOutput","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termUpdateLiveEcho","termRenderSession"])if(!extra||name!=="termRenderTabs")context[name]=()=>{}
const named=(name)=>calls.filter((call)=>call.name===name)
return {context,calls,named,islands,get}
}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
const BINDING={uid:"pj_0123456789abcdef",name:"Acme",color:"blue",targetId:"t1",targetName:"web01",state:"ok"}
function tabOf(sessionId,extra){return Object.assign({sessionId,shellId:"bash",label:"bash "+sessionId,autoName:true,buffer:"",history:[],jobHistory:[],cwd:"/tmp",profileId:""},extra||{})}
async function main(){
const run=load()
const C=run.context
eq("the three tags",C.TAGS,["local","lab","client"])
eq("a plain session is Local",C.termSessionTag(tabOf("s1")),"local")
eq("a session bound to a project defaults to Client",C.termSessionTag(tabOf("s1",{project:BINDING})),"client")
eq("an explicit tag wins over the binding",C.termSessionTag(tabOf("s1",{project:BINDING,tag:"lab"})),"lab")
eq("a deleted project no longer makes it Client",C.termSessionTag(tabOf("s1",{project:Object.assign({},BINDING,{state:"deleted"})})),"local")
eq("an unknown tag is ignored",[C.termSessionTag(tabOf("s1",{tag:"prod"})),C.termTagEntryFields({tag:"prod"}),C.termTagEntryFields(null)],["local",{},{}])
eq("only an explicit tag is stored",[C.termTagEntryFields(tabOf("s1",{project:BINDING})),C.termTagEntryFields(tabOf("s1",{tag:"client"}))],[{},{tag:"client"}])
eq("tab classes",[C.termTagClass(tabOf("s1")),C.termTagClass(tabOf("s1",{tag:"lab"})),C.termTagClass(tabOf("s1",{tag:"client"}))],[""," term-tag-lab"," term-tag-client"])
check("a Local tab has no marker",C.termTagChipHtml(tabOf("s1"))==="")
check("a Client tab has a marker with a title",/^<span class="terminal-tab-tag term-tag-client" title="Client session: [^"<]+">Client<\/span>$/.test(C.termTagChipHtml(tabOf("s1",{tag:"client"}))),C.termTagChipHtml(tabOf("s1",{tag:"client"})))
check("a Lab tab has a softer marker",C.termTagChipHtml(tabOf("s1",{tag:"lab"})).indexOf('class="terminal-tab-tag term-tag-lab"')>0)
const tab=tabOf("s1")
C.T.tabs=[tab]
const items=C.termTagMenuItems(tab)
eq("the menu offers the three tags and marks the current one",items.map((item)=>item.label),["Mark as Local (current)","Mark as Lab","Mark as Client"])
check("an implied tag can still be made explicit",items[0].disabled===false&&items[0].icon==="check"&&items[1].icon==="shield")
await items[2].fn()
await flush()
eq("choosing a tag sets it on the tab and tells the server",[tab.tag,run.named("terminal.session_tag")[0].args],["client",["s1","client"]])
eq("the user is told",run.islands,["bash s1 is now a Client session"])
check("an explicit current tag is disabled in the menu",C.termTagMenuItems(tab)[2].disabled===true)
eq("a bad tag changes nothing",[await C.termSetSessionTag(tab,"prod"),tab.tag,run.named("terminal.session_tag").length],[false,"client",1])
check("the tab menu and the pane menu both carry the tag items",/function termOpenTabMenu\(tab,x,y\)\{[\s\S]*?\.\.\.termTagMenuItems\(tab\),[\s\S]*?openContextMenu\(items,x,y\)/.test(TERMINAL)&&/function termPaneMenuItems\(pane\)\{[\s\S]*?items\.push\(\.\.\.termTagMenuItems\(tab\)\)[\s\S]*?return items/.test(TERMINAL))
const paneItems=(()=>{C.T.panes=[{sessionId:"s1"}];return C.termPaneMenuItems(C.T.panes[0]).map((item)=>item.label)})()
check("the pane menu lists the tags",paneItems.indexOf("Mark as Lab")>0&&paneItems.indexOf("Mark as Client (current)")>0,paneItems.join("|"))
check("the tab strip uses the class and the marker",TERMINAL.indexOf('el.className="terminal-tab"+termTagClass(t)+')>0&&TERMINAL.indexOf("${termTagChipHtml(t)}<span class=\"terminal-tab-close\"")>0)
const pane={el:element("pane"),head:element("head")}
pane.head.found[".terminal-pane-cwd"]=element("cwd")
C.termApplyPaneTag(pane,tab)
eq("a Client pane gets the frame class and a head marker",[[...pane.el.classes],pane.head.found[".terminal-pane-tag"].className,pane.head.found[".terminal-pane-tag"].textContent],[["term-tag-client"],"terminal-pane-tag term-tag-client","Client"])
tab.tag="lab"
C.termApplyPaneTag(pane,tab)
eq("the frame follows the tag",[[...pane.el.classes],pane.head.found[".terminal-pane-tag"].className],[["term-tag-lab"],"terminal-pane-tag term-tag-lab"])
tab.tag="local"
const marker=pane.head.found[".terminal-pane-tag"]
C.termApplyPaneTag(pane,tab)
eq("a Local pane has no frame and no marker",[[...pane.el.classes],marker.removed],[[],true])
C.termApplyPaneTag(pane,null)
eq("an empty pane has no frame",[...pane.el.classes],[])
check("pane heads apply the tag on every render",/function termRenderPaneHeads\(\)\{[\s\S]*?termApplyPaneTag\(pane,tab\)[\s\S]*?\n\}/.test(TERMINAL))
tab.tag="client"
C.T.panes=[{sessionId:"s1"}];C.T.layout="single"
eq("the workspace keeps the tag",C.termWorkspaceSnapshot(C.T).panes[0].tag,"client")
delete tab.tag
check("the workspace stores no tag for an implied one",!("tag" in C.termWorkspaceSnapshot(C.T).panes[0]))
check("saved, closed and reopened sessions carry the tag",["cwd:tab.cwd||\"\",scrollback},typeof termProjectEntryFields===\"function\"?termProjectEntryFields(tab):{},(typeof termTagEntryFields===\"function\"?termTagEntryFields(tab):{}))","(typeof termTagEntryFields===\"function\"?termTagEntryFields(e):{}),{name:e.auto","(typeof termTagEntryFields===\"function\"?termTagEntryFields(entry):{})))).then((id)=>","Object.assign(payload,(typeof termTagEntryFields===\"function\"?termTagEntryFields(editing?entry:tab):{}))","(typeof termTagEntryFields===\"function\"?termTagEntryFields(d):{}))).catch(()=>{}))","(typeof termTagEntryFields===\"function\"?termTagEntryFields(entry):{}))]).then(termApplySessionsState)"].every((piece)=>TERMINAL.indexOf(piece)>0))
check("a new tab applies the tag it was opened with",TERMINAL.indexOf("if(termTagValid(opts.tag))termSetSessionTag(termFindTab(sessionId),opts.tag,true)")>0)
eq("a saved session row names its tag",/Lab session/.test(C.termSessionRowHtml("saved",{id:"a",name:"box",shell_id:"bash",profile_id:"",cwd:"",startup:"",tag:"lab"})),true)
const mini=load(MINI_TERMINAL)
const M=mini.context
M.T.shells=[{id:"bash",label:"Bash"}]
const explicit=M.miniTermAdd({session_id:"m1",shell_id:"bash",label:"jump",backend:"pipe",raw:false,cols:80,tag:"client"})
const lab=M.miniTermAdd({session_id:"m2",shell_id:"bash",label:"range",backend:"pipe",raw:false,cols:80,tag:"lab"})
const plain=M.miniTermAdd({session_id:"m3",shell_id:"bash",label:"mine",backend:"pipe",raw:false,cols:80,tag:""})
const boundMini=M.miniTermAdd({session_id:"m4",shell_id:"bash",label:"acme",backend:"pipe",raw:false,cols:80,project_uid:"pj_0123456789abcdef",project_name:"Acme",project_color:"blue",project_target_id:"t1",project_target_name:"web01",tag:""})
eq("the mini window reads the tag of a shared session",[explicit.tag,lab.tag,plain.tag,boundMini.tag],["client","lab",undefined,undefined])
eq("the mini session list names the tag",[explicit,lab,plain,boundMini].map((entry)=>M.miniTermTabLabel(entry)),["Client: jump","Lab: range","mine","acme [Acme]"])
M.T.activeId="m1"
M.miniTermRenderSessions()
eq("the mini list and output are framed for a Client session",[[...mini.get("miniTermSession").classes],[...mini.get("miniTermOutput").classes]],[["term-tag-client"],["term-tag-client"]])
M.T.activeId="m4"
M.miniTermRenderSessions()
check("a bound session is framed as Client in the mini window too",mini.get("miniTermOutput").classes.has("term-tag-client"))
M.T.activeId="m2"
M.miniTermRenderSessions()
eq("the frame follows the chosen session",[[...mini.get("miniTermOutput").classes],mini.get("miniTermSession").title],[["term-tag-lab"],"Lab session: a practice or test environment"])
M.T.activeId="m3"
M.miniTermRenderSessions()
eq("a Local session has no frame in the mini window",[[...mini.get("miniTermOutput").classes],mini.get("miniTermSession").title],[[],"Session"])
M.miniTermAdd({session_id:"m1",shell_id:"bash",label:"jump",backend:"pipe",raw:false,cols:80,tag:""})
eq("a tag removed in the main window is dropped on refresh",explicit.tag,undefined)
const rules=CSS.split("\n").filter((line)=>/term-tag-|terminal-tab-tag|terminal-pane-tag|term-job-block-cast|set-cast-/.test(line))
check("css: the tint rules exist for tab, pane and mini window",[".terminal-tab.term-tag-client{",".terminal-tab.term-tag-lab{",".terminal-pane.term-tag-client::after{",".terminal-pane.term-tag-lab::after{",".mini-term-output.term-tag-client{",".mini-term-select.term-tag-client{"].every((start)=>rules.some((line)=>line.indexOf(start)===0)))
check("css: one rule per line",rules.length>=12&&rules.every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
check("css: colors come from theme tokens and nothing moves",rules.every((line)=>!/#[0-9a-fA-F]{3,8}\b|rgb\(|transition|animation/.test(line))&&rules.some((line)=>line.indexOf("var(--danger)")>0))
check("css: the Client frame is stronger than the Lab frame",/\.terminal-pane\.term-tag-client::after\{border:2px solid var\(--danger\)\}/.test(CSS)&&/\.terminal-pane\.term-tag-lab::after\{border:1px dashed /.test(CSS))
check("css: the frame never takes clicks",/\.terminal-pane\.term-tag-client::after,\.terminal-pane\.term-tag-lab::after\{[^}]*pointer-events:none/.test(CSS))
console.log("terminal_tint: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("  FAIL  crashed: "+(error&&error.stack||error));process.exit(1)})
