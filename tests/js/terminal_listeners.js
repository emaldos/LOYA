const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const LISTENERS=read("UI","js","components","terminal-listeners.js")
const TERMINAL=read("UI","js","components","terminal.js")
const MAIN=read("UI","windows","main.html")
const SETTINGS_HTML=read("UI","pages","settings.html")
const SETTINGS_JS=read("UI","js","pages","settings.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
function load(){
const toasts=[],calls=[]
const context={console,Promise,setInterval:()=>1,clearInterval(){},setTimeout:(fn)=>fn(),
termEscapeHtml:(value)=>String(value==null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"),
showToast:(message,level,ctx,opts)=>toasts.push({message,level,opts}),showStatusIsland(){},
openModal(){},closeModal(){},bridgeResolve:()=>true,
bridgeCall:(name,args)=>{calls.push({name,args:args||[]});return Promise.resolve(null)},
termFindTab:()=>null,termActivateTab(){},termFocusedPane:()=>null,termCurrentGrid:()=>({cols:80,rows:24}),
termShowPanelOnly(){},termAddSessionTab(){},termActiveBinding:()=>null,termState:{open:true},document:{getElementById:()=>null}}
vm.createContext(context)
vm.runInContext(LISTENERS+"\n;this.L=LoyaTermListeners;this.TX=LoyaTermTmux;this.menu=termListenerMenuItems;this.body=termTmuxBody;this.listHtml=termTmuxListHtml;this.showEvent=termListenerShowEvent",context,{filename:"terminal-listeners.js"})
return {context,toasts,calls}
}
function main(){
const run=load()
const C=run.context
eq("no listener menu item for a plain tab",C.menu({sessionId:"s1"}),[])
const items=C.menu({sessionId:"s1",listener:{port:4444,tool:"nc"}})
check("a listener tab offers a shell upgrade item",items.length===1&&/upgrade/i.test(items[0].label),JSON.stringify(items))
const sessions=[{name:"loya_lab_a1",windows:2,created:"1",attached:true},{name:"loya_pivot_b2",windows:1,created:"2",attached:false}]
const html=C.listHtml(sessions)
check("the tmux list shows both LOYA sessions",html.indexOf("loya_lab_a1")>0&&html.indexOf("loya_pivot_b2")>0)
check("each session has reattach and stop buttons",/data-tmux-reattach="loya_lab_a1"/.test(html)&&/data-tmux-kill="loya_pivot_b2"/.test(html))
check("an attached session is marked",html.indexOf("attached")>0)
check("an empty tmux list is explained",C.listHtml([]).indexOf("No LOYA persistent sessions")>0)
check("an unsupported platform shows the reason",C.body({enabled:false,info:{supported:false,available:false,reason:"Need WSL"},sessions:[]}).indexOf("Need WSL")>0)
check("when off the body explains it is off but still lists",C.body({enabled:false,info:{supported:true,available:true,reason:""},sessions:sessions}).indexOf("off")>0)
C.showEvent({message:"Connection from 10.0.0.5 on listener port 4444",out_of_scope:false,ip:"10.0.0.5",session_id:"s1"})
C.showEvent({message:"Out of scope connection from 8.8.8.8 on listener port 4444",out_of_scope:true,ip:"8.8.8.8",session_id:"s1"})
eq("a connection toast is success and out of scope is an error",run.toasts.map((t)=>t.level),["success","error"])
check("a connection toast offers Open",run.toasts[0].opts&&run.toasts[0].opts.action&&run.toasts[0].opts.action.label==="Open")
check("the new session menu offers Start listener",TERMINAL.indexOf('{label:"Start listener..."')>0&&TERMINAL.indexOf("LoyaTermListeners.openStart()")>0)
check("the new session menu offers Persistent sessions",TERMINAL.indexOf('{label:"Persistent sessions..."')>0&&TERMINAL.indexOf("LoyaTermTmux.open()")>0)
check("the tab menu carries the listener items",/\.\.\.\(typeof termListenerMenuItems==="function"\?termListenerMenuItems\(tab\):\[\]\),/.test(TERMINAL))
check("main.html loads the component and its css",MAIN.indexOf("terminal-listeners.js")>0&&MAIN.indexOf("terminal-listeners.css")>0)
check("settings has the tmux switch",SETTINGS_HTML.indexOf('id="setTermTmux"')>0&&SETTINGS_HTML.indexOf("setTermTmuxBox")>0)
check("settings wires the tmux switch",SETTINGS_JS.indexOf("terminal.tmux_set_enabled")>0&&SETTINGS_JS.indexOf("setWireTmux()")>0)
console.log("terminal_listeners: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main()
