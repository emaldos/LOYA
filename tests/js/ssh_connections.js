const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
function read(...parts){return fs.readFileSync(path.join(ROOT,...parts),"utf8")}
const calls=[],toasts=[],tabs=[]
const answers={}
global.window={}
global.bridgeCall=(method,parameters)=>{
calls.push([method,parameters])
const answer=answers[method]
if(answer instanceof Error)return Promise.reject(answer)
return Promise.resolve(typeof answer==="function"?answer(parameters):answer)
}
global.showToast=(text,kind)=>{toasts.push([text,kind])}
const {LoyaSshConnections:ssh}=require(path.join(ROOT,"UI","js","components","ssh-connections.js"))
const {ScopeGuard}=require(path.join(ROOT,"UI","js","components","scope-guard.js"))
const ROW={id:"ssh_0123456789ab",name:"web <01>",host:"192.0.2.10",port:2222,user:"root",key_path:"~/.ssh/id_ed25519",jump:"ops@bastion",use_pivot:true,options:["compression"],project_uid:"pj_0123456789abcdef",project_name:"Acme",target_id:"t-web",password_saved:true,passphrase_saved:true,key_warning:""}
const INFO={keyring:true,ssh:true,options:[{id:"compression",label:"Compression",arguments:["-C"]},{id:"keepalive",label:"Keep alive",arguments:["-o","ServerAliveInterval=30"]}]}
async function main(){
check("the destination shows the user and a port that is not 22",ssh.destinationOf(ROW)==="root@192.0.2.10 port 2222")
check("port 22 is left out",ssh.destinationOf({host:"h",port:22})==="h")
const chips=ssh.chipsOf(ROW).map((chip)=>chip.label)
check("a linked project is tagged Client",chips[0]==="Client: Acme")
check("pivot, jump, key and password chips",chips.join("|")==="Client: Acme|Pivot|via ops@bastion|Key + passphrase|Password saved")
check("a deleted project is flagged",ssh.chipsOf(Object.assign({},ROW,{project_missing:true}))[0].kind==="warn")
check("search matches name, host, user and project",["WEB","192.0.2","root","acme","bastion"].every((needle)=>ssh.matches(ROW,needle))&&!ssh.matches(ROW,"nothing"))
check("visible rows follow the search",ssh.visibleRows([ROW,{id:"b",name:"db",host:"10.0.0.2"}],"db").length===1)
check("a host record gives its first address",ssh.hostOfRecord({fields:{host_name:[{value:"web01"}],ipv4_addresses:[{value:""},{value:"192.0.2.44"}]}})==="192.0.2.44")
check("a host record falls back to the host name",ssh.hostOfRecord({fields:{host_name:{value:"web01.example.com"}}})==="web01.example.com")
check("a record with no host gives nothing",ssh.hostOfRecord({fields:{notes:"x"}})===""&&ssh.hostOfRecord(null)==="")
check("a profile summary gives its address, domain or URL host",ssh.hostOfSummary({headline:{ipv4:"192.0.2.9",domain:"a.example"}})==="192.0.2.9"&&ssh.hostOfSummary({headline:{domain:"a.example"}})==="a.example"&&ssh.hostOfSummary({headline:{url:"https://user@app.example.com:8443/x"}})==="app.example.com"&&ssh.hostOfUrl("http://[2001:db8::1]:80/")==="2001:db8::1")
const payload=ssh.cleanPayload({name:" web ",host:" 192.0.2.10 ",port:"",user:"root",use_pivot:true,project_uid:"",options:["compression",""],password:"",passphrase:"x y",key_path:"k"})
check("the payload is trimmed with the default port",payload.name==="web"&&payload.host==="192.0.2.10"&&payload.port==="22")
check("the pivot needs a project",payload.use_pivot===false)
check("an empty password is not sent, a passphrase is sent as typed",!("password" in payload)&&payload.passphrase==="x y")
check("a valid payload passes",ssh.validate(payload)==="")
check("validation refuses bad input",[{host:""},{host:"-oProxyCommand=x"},{host:"a b"},{host:"h",port:"0"},{host:"h",port:"99999"},{host:"h",user:"-l"},{host:"h",passphrase:"p"},{host:"h",options:["ipv4","ipv6"]},{host:"h",options:["accept_new_host_key","no_host_key_check"]}].every((bad)=>ssh.validate(ssh.cleanPayload(bad))!==""))
check("the command preview has the arguments in order",ssh.previewCommand(ssh.cleanPayload(ROW),INFO)==="ssh -C -p 2222 -i ~/.ssh/id_ed25519 -J ops@bastion -l root 192.0.2.10")
check("the command preview never shows a secret",!ssh.previewCommand(ssh.cleanPayload(Object.assign({},ROW,{password:"S3cret!pw",passphrase:"Phr4se!"})),INFO).match(/S3cret|Phr4se/))
check("a path with a space is quoted in the preview",ssh.previewCommand(ssh.cleanPayload({host:"h",key_path:"C:\\My Keys\\id"}),INFO)==='ssh -i "C:\\My Keys\\id" h')
check("a login that needs a password is a warning, not a failure",ssh.resultView({ok:true,state:"needs_login",message:"The server answered.",elapsed_ms:1200}).kind==="warn")
check("a clean login is ok with the time",JSON.stringify(ssh.resultView({ok:true,state:"connected",message:"Connected.",elapsed_ms:500}))===JSON.stringify({kind:"ok",text:"Connected. (0.5 s)"}))
check("a refused connection is an error",ssh.resultView({ok:false,state:"refused",message:"Refused."}).kind==="error")
const html=ssh.rowHtml(ROW,{selected:true,result:{kind:"ok",text:"Connected."}})
check("the row escapes the name",html.includes("web &lt;01&gt;")&&!html.includes("<01>"))
check("the selected row is the one tab stop",html.includes('tabindex="0"')&&html.includes('aria-selected="true"')&&(html.match(/tabindex="-1"/g)||[]).length===4)
check("the row has connect, test, edit and delete",["connect","test","edit","delete"].every((act)=>html.includes('data-act="'+act+'"')))
check("the test result is shown in the row",html.includes("ssh-result-ok")&&html.includes("Connected."))
check("a busy row disables its buttons",(ssh.rowHtml(ROW,{busy:"connect"}).match(/ disabled/g)||[]).length===4&&ssh.rowHtml(ROW,{busy:"connect"}).includes("Connecting..."))
check("an empty list explains what to do",ssh.listHtml([],{}).includes("No SSH connections yet"))
check("a search with no match says so",ssh.listHtml([ROW],{filter:"zzz"}).includes("No connection matches"))
check("the first row is selected when nothing is",ssh.listHtml([ROW,Object.assign({},ROW,{id:"b"})],{selected:"gone"}).indexOf('aria-selected="true"')<ssh.listHtml([ROW,Object.assign({},ROW,{id:"b"})],{selected:"gone"}).indexOf('data-id="b"'))
check("a missing ssh client and a missing keyring are announced",ssh.noticesHtml({ssh:false,ssh_missing:"No ssh here",keyring:false}).includes("No ssh here")&&ssh.noticesHtml({ssh:false,keyring:false}).includes("nothing is saved")&&ssh.noticesHtml(INFO)==="")
const rows=[{id:"a"},{id:"b"},{id:"c"}]
check("arrow keys move the selection and stop at the ends",ssh.nextSelection(rows,"a",1)==="b"&&ssh.nextSelection(rows,"c",1)==="c"&&ssh.nextSelection(rows,"a",-1)==="a"&&ssh.nextSelection(rows,"b","first")==="a"&&ssh.nextSelection(rows,"b","last")==="c"&&ssh.nextSelection([],"a",1)==="")
check("the one project that has the target is found",ssh.projectsWithTarget([{uid:"p1",targets:[{target_id:"t-web"}]},{uid:"p2",targets:[]}],"t-web").map((project)=>project.uid).join()==="p1")
global.ScopeGuard=ScopeGuard
global.termState={open:true}
global.termFocusedPane=()=>({})
global.termCurrentGrid=()=>({cols:120,rows:40})
global.termEmuAvailable=()=>true
let shown=0
global.termShowPanelOnly=()=>{shown++}
global.termAddSessionTab=(sessionId,shellId,prefix,options)=>{tabs.push({sessionId,shellId,prefix,options})}
answers["ssh.connect"]={session_id:"s9",shell_id:"powershell",label:"SSH web",project_uid:"pj_0123456789abcdef",target_id:"t-web",pivot:"via pivot 127.0.0.1:1080",autofill:["password"]}
const opened=await ssh.connect(ROW)
check("connect sends the id, the grid and the emulator flag",JSON.stringify(calls[calls.length-1])===JSON.stringify(["ssh.connect",["ssh_0123456789ab",120,40,true]]))
check("no secret is sent from the page on connect",!JSON.stringify(calls).match(/password"|passphrase"/))
check("the session becomes a named terminal tab",opened.session_id==="s9"&&shown===1&&tabs.length===1&&tabs[0].sessionId==="s9"&&tabs[0].options.name==="SSH web")
check("the tab is a full terminal bound to the project",tabs[0].options.rawInput===true&&tabs[0].options.emulator===true&&tabs[0].options.project.uid==="pj_0123456789abcdef"&&tabs[0].options.project.targetId==="t-web")
check("the toast names the pivot and the typed password",/via pivot 127\.0\.0\.1:1080/.test(toasts[toasts.length-1][0])&&/typed for you/.test(toasts[toasts.length-1][0]))
answers["ssh.connect"]={session_id:"s10",shell_id:"shell",label:"SSH db",project_uid:"",target_id:"",pivot:"",autofill:[]}
await ssh.connect(ROW)
check("a connection without a project opens an unbound tab",tabs[1].options.project===null)
const evaluation={status:"out_of_scope",enforcement:"warn",items:[{host:"203.0.113.9",verdict:"not_included"}],window:{ok:true},fingerprint:"f1",scope_label:"Acme"}
let attempts=0,confirms=0
answers["ssh.connect"]=()=>{attempts++;if(attempts===1)throw new Error("1 host out of scope [scope_check:"+JSON.stringify(evaluation)+"]");return {session_id:"s11",shell_id:"shell",label:"SSH out",project_uid:"",autofill:[]}}
answers["scope.override"]={token:"tok",logged:true}
global.appConfirm=()=>{confirms++;return Promise.resolve(true)}
const overridden=await ssh.connect(ROW)
check("an out of scope host asks first, then connects after the override",confirms===1&&attempts===2&&overridden.session_id==="s11"&&calls.some((entry)=>entry[0]==="scope.override"&&entry[1][0]==="f1"&&entry[1][1]==="terminal"))
attempts=0;confirms=0
const before=tabs.length
global.appConfirm=()=>{confirms++;return Promise.resolve(false)}
const refused=await ssh.connect(ROW)
check("cancelling the scope question opens nothing",refused===null&&attempts===1&&tabs.length===before)
attempts=0
answers["ssh.connect"]=()=>{attempts++;throw new Error("blocked [scope_check:"+JSON.stringify(Object.assign({},evaluation,{status:"blocked",enforcement:"block"}))+"]")}
const blocked=await ssh.connect(ROW)
check("a blocking scope never connects",blocked===null&&attempts===1&&tabs.length===before)
delete global.termAddSessionTab
const missing=await ssh.connect(ROW)
check("without the terminal nothing is called",missing===null&&toasts[toasts.length-1][1]==="error")
const main=read("UI","windows","main.html")
check("main.html links the stylesheet and loads the script after the terminal and the scope guard",main.includes('href="../css/ssh-connections.css"')&&main.indexOf("components/ssh-connections.js")>main.indexOf("components/terminal.js")&&main.indexOf("components/ssh-connections.js")>main.indexOf("components/scope-guard.js")&&main.indexOf("components/ssh-connections.js")>main.indexOf("components/profile-card.js"))
const terminal=read("UI","js","components","terminal.js")
check("the new session menu and the Sessions drawer open the panel",terminal.includes('label:"SSH connections..."')&&terminal.includes('data-act="ssh"')&&terminal.includes("function termOpenSshConnections()"))
check("a profile row and a host record offer Connect over SSH",read("UI","js","pages","profiles_list.js").includes("LoyaSshConnections.fromSummary(summary)")&&read("UI","js","pages","profiles_form_records.js").includes("LoyaSshConnections.fromRecord("))
const css=read("UI","css","ssh-connections.css")
check("the stylesheet has one rule per line, local icons and no remote address",css.split("\n").filter(Boolean).every((line)=>/^(@|[.:a-z])/i.test(line)&&line.trim().endsWith("}"))&&!/https?:/.test(css)&&css.includes("Assets/icons/check.svg")&&fs.existsSync(path.join(ROOT,"Assets","icons","check.svg")))
check("motion is switched off for reduced motion",css.includes("prefers-reduced-motion:reduce"))
const source=read("UI","js","components","ssh-connections.js")
check("the component has no dash characters that the style forbids",!/[\u2013\u2014]/.test(source+css))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("    FAIL: "+(error&&error.stack||error));process.exit(1)})
