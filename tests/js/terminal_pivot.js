const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const calls=[]
const answers={}
global.window={}
global.document={addEventListener(){},getElementById(){return null}}
global.bridgeCall=(method,args)=>{
calls.push([method,args])
const answer=answers[method]
if(answer instanceof Error)return Promise.reject(answer)
return Promise.resolve(typeof answer==="function"?answer(args):answer)
}
const bound={sessionId:"s1",shellId:"bash",project:{uid:"pj_0123456789abcdef",name:"Acme",state:"ok"}}
const plain={sessionId:"s2",shellId:"bash"}
const elevated={sessionId:"s3",shellId:"bash",elevated:true,project:{uid:"pj_0123456789abcdef",name:"Acme",state:"ok"}}
global.termState={tabs:[bound,plain,elevated],activeId:"s1",runDestination:"active"}
global.termBindingFor=(tab)=>tab&&tab.project&&tab.project.uid&&tab.project.state!=="deleted"?tab.project:null
global.termProjectFind=(sessionId)=>termState.tabs.find((tab)=>tab.sessionId===sessionId)||null
const toasts=[],notices=[]
global.showToast=(text,kind)=>{toasts.push([text,kind])}
global.termPrintNotice=(sessionId,lines,kind)=>{notices.push([sessionId,lines,kind]);return true}
global.termProjectEscape=(value)=>String(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/"/g,"&quot;")
const pivot=require(path.join(ROOT,"UI","js","components","terminal-pivot.js"))
const PREFIX="proxychains4 -q -f /data/run/pivot/pivot_1_0123456789abcdef.conf "
async function main(){
answers["pivot.wrap_session_command"]=(args)=>({command:PREFIX+args[1],wrapped:true})
check("a bound tab gets the prefix",await pivot.termPivotWrap("nmap 192.0.2.9",{})===PREFIX+"nmap 192.0.2.9")
check("the session, the text and the use are sent",JSON.stringify(calls[0])===JSON.stringify(["pivot.wrap_session_command",["s1","nmap 192.0.2.9","terminal"]]))
await pivot.termPivotWrap("nmap 192.0.2.9",{source:"tool"})
check("a tool launch is its own use",calls[1][1][2]==="tools")
calls.length=0
check("a new session is not wrapped",await pivot.termPivotWrap("nmap 192.0.2.9",{destination:"new"})==="nmap 192.0.2.9")
termState.activeId="s2"
check("an unbound tab is not wrapped",await pivot.termPivotWrap("nmap 192.0.2.9",{})==="nmap 192.0.2.9")
termState.activeId="s3"
check("an elevated tab is not wrapped",await pivot.termPivotWrap("nmap 192.0.2.9",{})==="nmap 192.0.2.9")
termState.activeId="s1"
bound.pivotOff=true
check("a tab with the pivot switched off is not wrapped",await pivot.termPivotWrap("nmap 192.0.2.9",{})==="nmap 192.0.2.9")
check("none of those asked the bridge",calls.length===0)
check("no notice without a known pivot",toasts.length===0&&notices.length===0)
const ENV_PIVOT={projectUid:"pj_0123456789abcdef",label:"via pivot 127.0.0.1:1080",endpoint:"127.0.0.1:1080",mode:"env",prefix:"export ALL_PROXY=socks5h://127.0.0.1:1080; ",error:""}
bound.pivot=Object.assign({},ENV_PIVOT)
bound.pivotOff=false
termState.activeId="s1"
check("a new session runs the line unchanged",await pivot.termPivotWrap("nmap 192.0.2.9",{destination:"new"})==="nmap 192.0.2.9")
check("a new session says the pivot is not applied",toasts.length===1&&/new tab/.test(toasts[0][0])&&/127\.0\.0\.1:1080/.test(toasts[0][0]))
elevated.pivot=Object.assign({},ENV_PIVOT)
termState.activeId="s3"
check("an elevated tab runs the line unchanged",await pivot.termPivotWrap("nmap 192.0.2.9",{})==="nmap 192.0.2.9")
check("an elevated tab says the pivot is not applied",toasts.length===2&&/[Ee]levated/.test(toasts[1][0]))
check("still no bridge call for those",calls.length===0)
check("an elevated chip says the pivot is not used",pivot.termPivotText(elevated,elevated.pivot)==="no pivot (elevated)"&&/do not use the project pivot/.test(pivot.termPivotTitle(elevated,elevated.pivot))&&pivot.termPivotMenuItems(elevated).length===0)
termState.activeId="s1"
pivot.termPivotTypedNotice(bound,"nmap 192.0.2.9")
check("a typed line gets one notice in the terminal",notices.length===1&&notices[0][0]==="s1"&&/type/.test(notices[0][1][0])&&/127\.0\.0\.1:1080/.test(notices[0][1][0]))
pivot.termPivotTypedNotice(bound,"nmap 192.0.2.10")
check("only once per tab",notices.length===1)
plain.pivot=undefined
pivot.termPivotTypedNotice(plain,"nmap 192.0.2.9")
const other={sessionId:"s4",shellId:"bash",project:{uid:"pj_0123456789abcdef",name:"Acme",state:"ok"},pivot:Object.assign({},ENV_PIVOT)}
pivot.termPivotTypedNotice(other,"proxychains4 -q nmap 192.0.2.9")
pivot.termPivotTypedNotice(other,ENV_PIVOT.prefix+"curl x")
other.pivotOff=true
pivot.termPivotTypedNotice(other,"nmap 192.0.2.9")
check("no notice for an unbound tab, a line with its own prefix or a tab with the pivot off",notices.length===1)
pivot.termPivotTypedNotice(elevated,"nmap 192.0.2.9")
check("an elevated tab gets its own typed notice",notices.length===2&&/[Ee]levated/.test(notices[1][1][0]))
answers["pivot.wrap_session_command"]=(args)=>({command:ENV_PIVOT.prefix+args[1],wrapped:true,notice:"nmap ignores the proxy variables, so it goes out directly, not through the pivot 127.0.0.1:1080."})
check("an env mode line still runs wrapped",await pivot.termPivotWrap("nmap 192.0.2.9",{})===ENV_PIVOT.prefix+"nmap 192.0.2.9")
check("and the tools that ignore the variables are named",toasts.length===3&&/^nmap ignores/.test(toasts[2][0])&&toasts[2][1]==="error")
answers["pivot.wrap_session_command"]=(args)=>({command:ENV_PIVOT.prefix+args[1],wrapped:true,notice:""})
await pivot.termPivotWrap("curl x",{})
check("no toast without a notice",toasts.length===3)
bound.pivot=undefined
elevated.pivot=undefined
calls.length=0
bound.pivotOff=false
answers["pivot.wrap_session_command"]=new Error("bridge method missing: pivot.wrap_session_command")
check("a build without the bridge runs the command unchanged",await pivot.termPivotWrap("nmap 192.0.2.9",{})==="nmap 192.0.2.9")
answers["pivot.wrap_session_command"]=new Error("PivotError: The project pivot 127.0.0.1:1080 cannot be used here. This pivot has a login.")
let message=""
try{await pivot.termPivotWrap("nmap 192.0.2.9",{})}catch(error){message=error.message}
check("a pivot that cannot apply stops the run",message==="The project pivot 127.0.0.1:1080 cannot be used here. This pivot has a login.")
answers["pivot.session_plan"]={active:true,label:"via pivot 127.0.0.1:1080",endpoint:"127.0.0.1:1080",mode:"env",prefix:"export ALL_PROXY=socks5h://127.0.0.1:1080; ",error:""}
await pivot.termPivotLoad(bound)
check("the plan is kept on the tab",bound.pivot&&bound.pivot.label==="via pivot 127.0.0.1:1080"&&bound.pivot.projectUid===bound.project.uid)
check("the badge names the endpoint",pivot.termPivotText(bound,bound.pivot)==="via pivot 127.0.0.1:1080")
check("the badge is in the tab chip",pivot.termPivotChipHtml(bound).indexOf(">via pivot 127.0.0.1:1080</span>")>0&&pivot.termPivotChipHtml(bound).indexOf('class="pivot-chip"')>0)
check("the title says typed lines and scope are unchanged",/Lines you type yourself are not changed\. Scope checks are unchanged\./.test(pivot.termPivotTitle(bound,bound.pivot)))
const items=pivot.termPivotMenuItems(bound)
check("the menu offers the switch",items.length>=1&&items[0].label==="Stop using the pivot here")
items[0].fn()
check("the switch turns the pivot off for the tab",bound.pivotOff===true&&pivot.termPivotText(bound,bound.pivot)==="pivot off"&&pivot.termPivotChipHtml(bound).indexOf("pivot-chip-off")>0)
check("the menu offers it back",pivot.termPivotMenuItems(bound)[0].label==="Use the pivot here (127.0.0.1:1080)")
bound.pivotOff=false
answers["pivot.session_plan"]={active:true,label:"via pivot 127.0.0.1:1080",endpoint:"127.0.0.1:1080",mode:"env",prefix:"",error:"This pivot has a login."}
await pivot.termPivotLoad(bound)
check("an unusable pivot is shown as unavailable",pivot.termPivotText(bound,bound.pivot)==="pivot unavailable"&&pivot.termPivotChipHtml(bound).indexOf("pivot-chip-error")>0)
answers["pivot.session_plan"]={active:false}
await pivot.termPivotLoad(bound)
check("no pivot, no badge",bound.pivot===null&&pivot.termPivotChipHtml(bound)===""&&pivot.termPivotMenuItems(bound).length===0)
check("an unbound tab has no badge",pivot.termPivotChipHtml(plain)==="")
const terminal=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const hook=terminal.indexOf("termPivotWrap(text,meta)")
check("the run path wraps after the scope check and before the confirm",hook>terminal.indexOf('guard.check([text],guard.context(meta,"terminal"))')&&hook<terminal.indexOf("termRunConfirmHtml(text,risks,termRunDestinationLabel()")&&hook>0)
check("a typed line asks for the pivot notice before it is sent",/const tab=termFindTab\(termState\.activeId\)\nif\(tab&&typeof termPivotTypedNotice==="function"\)termPivotTypedNotice\(tab,val\)\nif\(!guard\|\|!tab\|\|!val\.trim\(\)\)\{termSubmitCommand\(val\);return\}/.test(terminal))
check("a blocked scope is not wrapped",terminal.indexOf('(guard&&guard.blocked(scope))?scope:termPivotWrap(text,meta)')>0)
const css=fs.readFileSync(path.join(ROOT,"UI","css","pivot.css"),"utf8")
check("the stylesheet has one rule per line",css.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
check("the icon is local",/url\(\.\.\/\.\.\/Assets\/icons\/network\.svg\)/.test(css)&&fs.existsSync(path.join(ROOT,"Assets","icons","network.svg"))&&!/https?:/.test(css))
for(const name of ["terminal-pivot.js","pivot-profile.js"]){
const source=fs.readFileSync(path.join(ROOT,"UI","js","components",name),"utf8")
check(name+" has no inline style and no blank line",!/\.style\.|style=|\n\n/.test(source))
}
console.log((failed?"FAIL":"PASS")+" terminal_pivot: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
}
main()
