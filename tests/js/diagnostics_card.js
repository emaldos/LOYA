const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const {LoyaExtensions}=require(path.join(ROOT,"UI","js","components","extension-points.js"))
global.LoyaExtensions=LoyaExtensions
const toasts=[],calls=[]
let summary={notice:{summary:"started x",oom:true},start_record:{},last_unexplained:null}
global.showToast=(message,type,place)=>toasts.push({message,type,place})
global.bridgeResolve=(name)=>name==="diagnostics.summary"?{fn:()=>null}:null
global.bridgeCall=(name,args)=>{calls.push(name);return Promise.resolve(name==="diagnostics.summary"?summary:true)}
const {LoyaDiagnostics:Diagnostics}=require(path.join(ROOT,"UI","js","components","diagnostics-card.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
async function main(){
check("card registered in the Update section",LoyaExtensions.list("settings.cards").some((spec)=>spec.id==="diagnostics"&&spec.section==="update"&&spec.title==="Diagnostics"&&typeof spec.mount==="function"))
const rows=Diagnostics.recordRows({app_version:"3.0.0",python:"3.13.1",os:"Linux 6.8",gtk:"3.24.41",webkitgtk:"2.46.1",session_type:"wayland",desktop:"GNOME",wayland:"yes",x11:"no",monitors:2,scales:[1,2],memory_total_mb:16000,memory_available_mb:8000,cgroup_limit_mb:null,swap_total_mb:0,rss_mb:320,webview2:""})
const labels=rows.map((row)=>row[0])
check("record rows skip empty values",!labels.includes("WebView2")&&!labels.includes("cgroup limit")&&!labels.includes("Swap"))
check("record rows show versions and displays",labels.includes("WebKitGTK")&&rows.find((row)=>row[0]==="Scale")[1]==="1, 2"&&rows.find((row)=>row[0]==="Wayland / X11")[1]==="yes / no")
check("no exit text",Diagnostics.exitLines(null)[0]==="No unexplained exit recorded.")
const lines=Diagnostics.exitLines({summary:"started 09:00, killed for memory (kernel log)",memory_hint:"The last heartbeat used 900 MB",kernel:{lines:["Out of memory: Killed process 4242"]},gtk_tail:["CRITICAL Gtk: x"],crash_tail:"stack"})
check("exit lines name kernel, memory, gtk and crash",lines.length===5&&/Kernel: Out of memory/.test(lines[2])&&/GTK/.test(lines[3])&&/crash.log/.test(lines[4]))
check("kernel note when nothing matched",Diagnostics.exitLines({summary:"x",kernel:{lines:[],note:"dmesg is not readable without root"}})[1]==="Kernel log: dmesg is not readable without root")
check("notice shown once and dismissed",await Diagnostics.checkNotice()===true&&toasts.length===1&&toasts[0].type==="error"&&/memory/.test(toasts[0].message)&&calls.includes("diagnostics.dismiss_notice"))
summary={notice:null}
check("no notice, no toast",await Diagnostics.checkNotice()===false&&toasts.length===1)
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","diagnostics-card.js"),"utf8")
check("style: no blank lines, comments or long dashes",!/\n\s*\n/.test(source)&&!/(^|[^:])\/\/|\/\*/.test(source)&&!new RegExp("["+String.fromCharCode(8211,8212)+"]").test(source)&&!source.includes("innerHTML"))
const css=fs.readFileSync(path.join(ROOT,"UI","css","diagnostics.css"),"utf8")
check("css one rule per line and WebKitGTK safe",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)&&line.startsWith(".diag-"))&&!/:has\(|color-mix|@container/.test(css))
console.log((failed?"FAIL":"PASS")+" diagnostics_card: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
}
main()
