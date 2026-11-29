const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","terminal.js")
const MENU=read("UI","js","components","terminal-menu.js")
const HTML=read("UI","windows","main.html")
let passed=0,failed=0,finished=false
process.on("exit",()=>{if(!finished){console.log("  FAIL  the run stopped before the end: something waits for an answer");process.exitCode=1}})
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function same(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const flush=()=>new Promise((resolve)=>setImmediate(resolve))
async function settle(){for(let i=0;i<6;i++)await flush()}
function element(tag){
const classes=new Set()
const el={tagName:String(tag||"div").toUpperCase(),children:[],parent:null,style:{},dataset:{},attributes:{},listeners:{},textContent:"",title:"",value:"",options:[],
get className(){return Array.from(classes).join(" ")},set className(value){classes.clear();String(value).split(/\s+/).filter(Boolean).forEach((name)=>classes.add(name))},
classList:{add:(name)=>classes.add(name),remove:(name)=>classes.delete(name),contains:(name)=>classes.has(name),toggle(name,on){const want=on===undefined?!classes.has(name):!!on;if(want)classes.add(name);else classes.delete(name);return want}},
setAttribute(name,value){el.attributes[name]=value},removeAttribute(name){delete el.attributes[name]},
addEventListener(type,fn){(el.listeners[type]=el.listeners[type]||[]).push(fn)},removeEventListener(){},
appendChild(child){child.parent=el;el.children.push(child);return child},
remove(){if(el.parent)el.parent.children=el.parent.children.filter((child)=>child!==el);el.parent=null},
contains(other){for(let node=other;node;node=node.parent)if(node===el)return true;return false},
querySelector(selector){const name=selector.slice(1);for(const child of el.children){if(child.classList.contains(name))return child;const hit=child.querySelector(selector);if(hit)return hit}return null},
querySelectorAll:()=>[],getBoundingClientRect:()=>({left:0,top:0,width:0,height:0,right:0,bottom:0}),focus(){el.owner.focused=el},fire(type,event){(el.listeners[type]||[]).forEach((fn)=>fn(event||{}))}}
return el
}
function load(layout,sessions){
const calls=[],toasts=[],islands=[],documentListeners={},doc={focused:null}
let created=0
const make=(tag)=>{const el=element(tag);el.owner=doc;return el}
const nodes={terminalPanes:make("div"),terminalShellSelect:make("select"),terminalPanel:make("div"),terminalInput:make("textarea")}
nodes.terminalPanel.appendChild(nodes.terminalPanes)
nodes.terminalShellSelect.value="cmd"
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,
document:{getElementById:(id)=>nodes[id]||null,querySelector:()=>null,querySelectorAll:()=>[],createElement:make,addEventListener:(type,fn)=>{(documentListeners[type]=documentListeners[type]||new Set()).add(fn)},removeEventListener:(type,fn)=>{if(documentListeners[type])documentListeners[type].delete(fn)},body:make("body")},
window:{},navigator:{},requestAnimationFrame:()=>0,
bridgeCall:(name,args)=>{
calls.push({name,args:args||[]})
if(name==="terminal.create")return Promise.resolve("n"+(++created))
if(name==="terminal.session_name")return Promise.resolve({label:(args[1]?"CLAUDE":"CMD")+args[0].slice(1),auto:true})
if(name==="terminal.launch_elevated")return Promise.resolve({kind:"session",session_id:"e1"})
if(name==="terminal.create_task")return Promise.resolve({session_id:"t1",shell_id:"cmd",label:"Install PowerShell"})
if(name==="terminal.closed_pop")return Promise.resolve({entry:null})
return Promise.resolve(null)
},
showToast:(message,kind)=>toasts.push(message),showStatusIsland:(message)=>islands.push(message),appConfirm:()=>Promise.resolve(true),openContextMenu(){},closeContextMenu(){}}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.__termState=termState;this.__side=()=>termSide",context,{filename:"terminal.js"})
for(const name of ["termRenderTabs","termRenderPane","termRenderAllPanes","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termStartPolling","termUpdateStatusBar","termSuggestHide","termScheduleSizeSync","termApplyPaneLayout","termMarkFocusedPane","termUpdateSplitButton","termRenderShellSelect","termFocusInput"])context[name]=()=>{}
context.termCurrentGrid=()=>null
context.termTabs=0
const state=context.__termState
const pane=(sessionId)=>({el:make("div"),out:make("div"),head:make("div"),sessionId,renderedTabId:null,followOutput:true,pendingOutput:0})
state.layout=layout
state.open=true
state.shells=[{id:"cmd",label:"CMD",default:true},{id:"pwsh",label:"PowerShell"}]
state.tabs=sessions.filter(Boolean).map((id)=>({sessionId:id,shellId:"cmd",label:id.toUpperCase(),autoName:true,buffer:"",history:[],cwd:"",staged:""}))
state.panes=sessions.slice(0,{single:1,cols2:2,rows2:2,top1bottom2:3,left2right1:3,grid4:4}[layout]).map(pane)
state.focusPane=0
state.activeId=state.panes[0].sessionId
const key=(name,extra)=>{
const event=Object.assign({key:name,code:"",target:doc.focused||nodes.terminalInput,stopped:false,prevented:false,preventDefault(){event.prevented=true},stopPropagation(){},stopImmediatePropagation(){event.stopped=true}},extra||{})
Array.from(documentListeners.keydown||[]).forEach((fn)=>fn(event))
return event
}
const press=(target)=>Array.from(documentListeners.mousedown||[]).forEach((fn)=>fn({target}))
const shown=()=>state.panes.map((p)=>p.sessionId)
const named=(name)=>calls.filter((call)=>call.name===name)
return {context,state,calls,toasts,islands,nodes,doc,key,press,shown,named,make,side:()=>context.__side(),asking:()=>!!context.__side()}
}
async function main(){
const one=load("single",["a"])
await one.context.termNewTab()
same("one side: nothing is asked",[one.asking(),one.named("terminal.create").length],[false,1])
check("the tab takes the name from the backend",one.state.tabs[1].label==="CMD1"&&one.state.tabs[1].autoName===true,JSON.stringify(one.state.tabs[1].label))
same("an automatic name sends no label and no rename",[one.named("terminal.create")[0].args[6],one.named("terminal.rename").length],["",0])
await one.context.termNewTab("cmd",{name:"recon"})
check("a given name is the users name",one.state.tabs[2].label==="recon"&&one.state.tabs[2].autoName===false)
await one.context.termNewTab("cmd",{name:"Claude Code",rawInput:true})
check("a CLI tab gets a short name from its program",one.state.tabs[3].label==="CLAUDE3",one.state.tabs[3].label)
one.context.termSetTabLabel(one.state.tabs[1],"CMD1")
check("closing the rename box without a change keeps the automatic name",one.state.tabs[1].autoName===true&&!one.named("terminal.rename").some((call)=>call.args[1]==="CMD1"))
one.context.termSetTabLabel(one.state.tabs[1],"loot")
check("a rename makes it the users name",one.state.tabs[1].autoName===false&&one.named("terminal.rename").some((call)=>call.args[1]==="loot"))
const two=load("cols2",["a","b"])
two.context.termNewTab().catch(()=>{})
await settle()
check("two sides: the chooser is open and nothing was created",!!two.side()&&!two.named("terminal.create").length)
same("it shows each side with its session",two.side().buttons.map((b)=>b.querySelector(".term-side-number").textContent+" "+b.querySelector(".term-side-name").textContent),["1 A","2 B"])
two.key("2")
await settle()
same("key 2 opens it on side 2 and the old session stays a tab",[two.shown(),two.state.tabs.map((t)=>t.sessionId),two.state.focusPane,two.state.activeId],[["a","n1"],["a","b","n1"],1,"n1"])
check("the chooser is gone",!two.side()&&!two.nodes.terminalPanes.children.length)
const cancel=load("cols2",["a","b"])
let error=null
cancel.context.termNewTab().catch((err)=>{error=err})
await settle()
const escape=cancel.key("Escape")
await settle()
same("Escape creates nothing",[cancel.named("terminal.create").length,cancel.asking(),cancel.shown()],[0,false,["a","b"]])
check("a cancelled choice says so and the key goes no further",!!error&&error.cancelled===true&&escape.prevented&&escape.stopped)
cancel.context.termNewTabFailed(error)
check("a cancelled choice shows no error",!cancel.toasts.length,cancel.toasts.join())
cancel.context.termNewTab().catch(()=>{})
await settle()
cancel.press(cancel.make("div"))
await settle()
same("a click elsewhere cancels too",[cancel.named("terminal.create").length,cancel.asking()],[0,false])
cancel.context.termNewTab().catch(()=>{})
await settle()
cancel.context.termSetLockPaused(true)
await settle()
same("locking cancels it",[cancel.named("terminal.create").length,cancel.asking()],[0,false])
cancel.context.termNewTab().catch(()=>{})
await settle()
check("nothing is asked or created while locked",!cancel.side()&&!cancel.named("terminal.create").length)
cancel.context.termSetLockPaused(false)
cancel.context.termNewTab().catch(()=>{})
await settle()
const letter=cancel.key("x")
check("other keys never reach the shell while it asks",letter.prevented&&letter.stopped&&!!cancel.side())
const outside=cancel.make("input")
const typed=cancel.key("2",{target:outside})
check("typing in a box outside the terminal is left alone",!typed.prevented&&!!cancel.side())
cancel.context.termNewTab().catch(()=>{})
await settle()
check("a second request replaces the first question",!!cancel.side()&&cancel.nodes.terminalPanes.children.length===1)
cancel.key("Enter")
await settle()
same("only the last request opens a session",cancel.named("terminal.create").length,1)
const grid=load("grid4",["a","b","c","d"])
grid.context.termNewTab().catch(()=>{})
await settle()
grid.key("ArrowRight");grid.key("ArrowDown")
check("the arrows move between the sides",grid.side().index===3,String(grid.side().index))
grid.key("Tab");grid.key("ArrowLeft")
check("Tab goes around and an arrow with no neighbour stays",grid.side().index===0)
grid.key("5")
check("a number with no side does nothing",!!grid.side())
grid.key("ArrowDown")
grid.key("Enter")
await settle()
same("Enter opens it on the marked side",grid.shown(),["a","b","n1","d"])
const click=load("rows2",["a",null])
click.context.termNewTab().catch(()=>{})
await settle()
check("an empty side is marked first",click.side().index===1)
click.side().buttons[0].fire("click")
await settle()
same("a click on a side opens it there",click.shown(),["n1",null])
const auto=load("cols2",["a","b"])
await auto.context.termRunTargetSession({destination:"new",source:"ai"})
same("an AI run is never asked and goes to the active side",[auto.asking(),auto.named("terminal.create").length,auto.shown()],[false,1,["n1","b"]])
await auto.context.termOpenTaskSession("pwsh_install",{})
check("a task session is never asked",!auto.side()&&auto.state.tabs.some((t)=>t.sessionId==="t1"&&t.label==="Install PowerShell"))
let ran="unset"
auto.context.termRunCommandText("id",{destination:"new"}).then((id)=>{ran=id})
await settle()
check("a run by the user in a new session asks",!!auto.side())
auto.key("Escape")
await settle()
check("cancelling that run runs nothing",ran===null&&!auto.named("terminal.write").length,String(ran))
auto.context.termDoElevate()
await settle()
check("the elevated button asks before it elevates",!!auto.side()&&!auto.named("terminal.launch_elevated").length)
auto.key("Escape")
await settle()
check("cancelling never elevates",!auto.named("terminal.launch_elevated").length)
const closed=load("cols2",["a","b"])
closed.state.closed=[{id:"c1",name:"CMD4",auto:true,shell_id:"cmd"},{id:"c2",name:"recon",auto:false,shell_id:"cmd"}]
closed.context.termReopenClosed("c1")
await settle()
check("reopening a closed session asks first",!!closed.side())
closed.key("Escape")
await settle()
same("cancelling keeps it in the list",[closed.state.closed.map((x)=>x.id),closed.named("terminal.closed_pop").length,closed.named("terminal.create").length],[["c1","c2"],0,0])
closed.context.termReopenClosed("c1")
await settle()
closed.key("2")
await settle()
same("an automatic name is given again",[closed.named("terminal.create")[0].args[6],closed.state.tabs[2].label,closed.shown()],["","CMD1",["a","n1"]])
closed.context.termReopenClosed("c2")
await settle()
closed.key("1")
await settle()
same("a users name comes back",[closed.named("terminal.create")[1].args[6],closed.state.tabs[3].label,closed.shown()],["recon","recon",["n2","n1"]])
closed.state.saved=[{id:"s1",name:"PS1",shell_id:"pwsh"}]
closed.context.termOpenSavedSession("s1")
await settle()
check("a saved session asks",!!closed.side())
closed.key("1")
await settle()
check("a saved name never changes",closed.state.tabs[4].label==="PS1"&&closed.state.tabs[4].autoName===false)
const restore=load("cols2",[null,null])
restore.state.workspace={layout:"cols2",panes:[{name:"CMD7",auto:true,shell_id:"cmd"},{name:"recon",auto:false,shell_id:"cmd"}]}
await restore.context.termRestoreWorkspaceOrNew()
same("a restart asks nothing, renumbers automatic names and keeps the users",[restore.asking(),restore.named("terminal.create").map((call)=>call.args[6]),restore.state.tabs.map((t)=>t.label)],[false,["","recon"],["CMD1","recon"]])
same("each session goes back to its side",restore.shown(),["n1","n2"])
for(const [layout,count] of [["cols2",2],["rows2",2],["top1bottom2",3],["left2right1",3],["grid4",4]]){
for(let index=0;index<count;index++){
const ids=["a","b","c","d"].slice(0,count)
const view=load(layout,ids)
view.state.panes.forEach((pane,i)=>{view.nodes.terminalPanes.appendChild(pane.el);pane.out.textContent="output of "+ids[i]})
const gone=view.state.panes[index]
view.state.focusPane=index
view.state.activeId=ids[index]
view.nodes.terminalInput.value="typed"
check(layout+" "+index+": it closes",view.context.termClosePane(index)===true)
same(layout+" "+index+": the others stay and the layout has one side less",[view.shown().slice().sort(),view.context.termLayoutPaneCount(view.state.layout)],[ids.filter((id)=>id!==ids[index]),count-1])
check(layout+" "+index+": the session is kept and never closed",view.state.tabs.length===count&&!view.named("terminal.close").length&&!view.named("terminal.closed_remember").length)
check(layout+" "+index+": its side is removed and the others keep their output",gone.el.parent===null&&view.state.panes.every((pane)=>pane.out.textContent==="output of "+pane.sessionId))
check(layout+" "+index+": the focus moves to a side that is there",view.state.activeId===view.state.panes[view.state.focusPane].sessionId&&view.state.activeId!==ids[index])
check(layout+" "+index+": half typed text stays with its session",view.state.tabs[index].staged==="typed"&&view.nodes.terminalInput.value==="")
check(layout+" "+index+": the message says where the session is",view.islands.some((text)=>text.indexOf(ids[index].toUpperCase()+" is still open in the session list")>=0))
}
}
const keep=load("grid4",["a","b","c","d"])
keep.state.focusPane=3
keep.state.activeId="d"
keep.context.termClosePane(0)
same("closing another side keeps the focus where it was",[keep.state.activeId,keep.state.panes[keep.state.focusPane].sessionId],["d","d"])
const only=load("single",["a"])
same("a single side has nothing to close",[only.context.termClosePane(0),only.shown()],[false,["a"]])
const half=load("cols2",["a",null])
half.context.termClosePane(0)
same("the last side is never left empty while a session is open",[half.state.layout,half.shown(),half.state.activeId],["single",["a"],"a"])
const asked=load("cols2",["a","b"])
asked.context.termNewTab().catch(()=>{})
await settle()
asked.context.termClosePane(1)
await settle()
same("closing a side cancels an open question",[asked.asking(),asked.named("terminal.create").length],[false,0])
const menu=load("cols2",["a","b"])
let opened=null
menu.context.termCtxOpenItems=(items,x,y,fromKeyboard)=>{opened={items,fromKeyboard}}
menu.context.termOpenPaneMenu(menu.state.panes[1],1,2,true)
check("the header menu starts with Close this side and says what happens",opened.items[0].label==="Close this side"&&opened.items[1].disabled&&opened.items[1].label==="B stays open in the session list"&&opened.items[0].title===opened.items[1].label&&opened.fromKeyboard)
opened.items[0].fn()
same("it closes the side it was opened on",menu.shown(),["a"])
const here=load("cols2",["a","b"])
here.context.termCtxOpenItems=(items)=>{opened={items}}
here.context.termOpenPaneSwitcher(here.state.panes[1],here.make("button"))
check("the session button of a side has Close this side too",opened.items.some((item)=>item.label==="Close this side"))
opened.items.find((item)=>item.label==="New session here").fn()
await settle()
same("New session here already names the side, so it does not ask",[here.asking(),here.shown()],[false,["a","n1"]])
check("a right click and the menu key on the header open it",/pane\.head\.addEventListener\("contextmenu"[\s\S]{0,400}termOpenPaneMenu/.test(SOURCE)&&/e\.key==="ContextMenu"\|\|\(e\.shiftKey&&e\.key==="F10"\)/.test(SOURCE))
const ctx=new Function(MENU.slice(0,MENU.indexOf("// ---- DOM"))+";return termCtxBuildItems")()
const session=(layout)=>ctx({selection:"",hasSession:true,hasOutput:true,layout,mode:"right",fontSize:12,canSplit:true}).find((item)=>item.id==="session").submenu.map((item)=>item.id)
check("the output menu offers it only with more than one side",session("cols2").includes("close_side")&&!session("single").includes("close_side"))
const left=/<div class="terminal-panel-actions-left">([\s\S]*?)<\/div>/.exec(HTML)[1]
same("sessions and split sit right after Clear",Array.from(left.matchAll(/id="(terminal\w+Btn)"/g)).map((match)=>match[1]),["terminalElevateBtn","terminalClearBtn","terminalSessionsBtn","terminalSplitBtn"])
check("they are in the markup once",HTML.split('id="terminalSessionsBtn"').length===2&&HTML.split('id="terminalSplitBtn"').length===2)
console.log("terminal_sides: "+passed+" passed, "+failed+" failed")
finished=true
if(failed)process.exit(1)
}
main().catch((err)=>{finished=true;console.log("  FAIL  "+(err&&err.stack||err));process.exit(1)})
