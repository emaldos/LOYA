const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const turn=async()=>{for(let count=0;count<40;count++)await new Promise((resolve)=>setImmediate(resolve))}
const model=require("../../UI/js/components/tools-model.js")
const page=require("../../UI/js/pages/tools.js")
const detect=require("../../UI/js/pages/tools_detect.js")
const editor=require("../../UI/js/pages/tools_editor.js")
const miniHtml=read("UI","windows","mini.html"),miniJs=read("UI","js","windows","mini.js"),miniCss=read("UI","css","windows","mini.css"),miniTools=read("UI","js","components","tools-mini.js")
const toolsHtml=read("UI","pages","tools.html"),toolsCss=read("UI","css","pages","tools.css"),editorCss=read("UI","css","pages","tools_editor.css")
const tool=(id,name,alias,extra)=>Object.assign({id,name,alias,binary:alias,kind:"cli",target:"kali",category:"recon",favorite:false,hidden:false,installed:null,hotkey:"",description:"",arguments:"",shell_id:"wsl:kali-linux",available:true},extra||{})
eq("grid: right walks into the next group",page.toolsGridMove([3,2],[3,3],0,2,"ArrowRight"),{group:1,index:0})
eq("grid: left walks back into the previous group",page.toolsGridMove([3,2],[3,3],1,0,"ArrowLeft"),{group:0,index:2})
eq("grid: down keeps the column",page.toolsGridMove([6,4],[3,3],0,1,"ArrowDown"),{group:0,index:4})
eq("grid: down from the last row goes to the next group, same column",page.toolsGridMove([6,4],[3,3],0,4,"ArrowDown"),{group:1,index:1})
eq("grid: down into a short last row takes its last card",page.toolsGridMove([5,4],[3,3],0,2,"ArrowDown"),{group:0,index:4})
eq("grid: up from the first row lands on the last row above",page.toolsGridMove([5,4],[3,3],1,2,"ArrowUp"),{group:0,index:4})
eq("grid: home and end",[page.toolsGridMove([5,4],[3,3],1,2,"Home"),page.toolsGridMove([5,4],[3,3],0,0,"End")],[{group:0,index:0},{group:1,index:3}])
eq("grid: edges stay put",[page.toolsGridMove([2],[3],0,0,"ArrowUp"),page.toolsGridMove([2],[3],0,1,"ArrowRight"),page.toolsGridMove([2],[3],0,1,"ArrowDown")],[{group:0,index:0},{group:0,index:1},{group:0,index:1}])
eq("grid: other keys",page.toolsGridMove([2],[3],0,0,"x"),null)
const spokenState={environment:{platform:"windows",kali:{available:true}}}
eq("card: spoken label has kind, alias, favourite, hot key and badges",page.toolsCardSpoken(tool("b_x","Nmap","nmap",{favorite:true,hotkey:"Alt+Shift+N",installed:false}),spokenState),"Nmap, CLI tool, @nmap, favourite, hot key Alt+Shift+N, Not installed")
const cardHtml=page.toolsCardHtml(tool("b_x","<b>Nmap</b>","nmap",{hotkey:"Alt+Shift+N"}),Object.assign({},page.toolsPageState,{categories:page.toolsNormalizeCategories(null)}))
check("card: buttons name the tool and icons are hidden",cardHtml.includes('aria-label="Launch &lt;b&gt;Nmap&lt;/b&gt;"')&&cardHtml.includes('aria-label="Edit &lt;b&gt;Nmap&lt;/b&gt;"')&&cardHtml.includes('aria-label="More actions for &lt;b&gt;Nmap&lt;/b&gt;"')&&cardHtml.includes('aria-label="Favourite &lt;b&gt;Nmap&lt;/b&gt;"')&&!/<i class="icon[^"]*"><\/i>/.test(cardHtml),cardHtml)
check("card: help and key shortcut",cardHtml.includes('aria-describedby="toolsCardHelp"')&&cardHtml.includes('aria-keyshortcuts="Alt+Shift+N"'))
check("page: live status and help text exist, list is not a live region",toolsHtml.includes('id="toolsLiveStatus" role="status" aria-live="polite"')&&toolsHtml.includes('id="toolsCardHelp"')&&!/id="toolsList"[^>]*aria-live/.test(toolsHtml))
check("page: sr-only rule is one line",/^\.tl-sr-only\{[^\n}]*clip:rect\(0 0 0 0\)[^\n}]*\}$/m.test(toolsCss))
const liveState=Object.assign({},page.toolsPageState,{tools:[tool("a","A","a"),tool("b","B","b",{category:"web"})],categories:page.toolsNormalizeCategories(null),loading:false,settings:{show_hidden:false},query:"",kind:"",installedOnly:false,favoritesOnly:false,category:""})
eq("live: all shown",page.toolsLiveText(liveState),"2 tools shown")
eq("live: filtered",page.toolsLiveText(Object.assign({},liveState,{category:"web"})),"1 tool of 2 shown")
eq("chips: aria label carries the count",/aria-label="Recon, 1 tool"/.test(page.toolsCatsHtml(liveState)),true)
eq("badge: GUI root needs a confirm",page.toolsPageBadges(tool("g","G","g",{kind:"gui",needs_root:true}),spokenState).find((badge)=>badge.tone==="root").title,"Starts as root only after you confirm.")
eq("distro: check",[editor.toolsCheckDistro("",""),editor.toolsCheckDistro("Ubuntu-24.04","kali"),editor.toolsCheckDistro("a b","kali"),editor.toolsCheckDistro("a b","windows")],["","","Use a WSL distro name like kali-linux or Ubuntu-24.04.",""])
check("distro: form key and preset",editor.TOOLS_FORM_KEYS.includes("distro")&&editor.TOOLS_NEW_PRESET.distro==="")
eq("distro: default and windows tools store no distro",[editor.toolsFormFromTool(tool("x","X","x",{distro:"kali-linux"}),null).distro,editor.toolsFormFromTool(tool("x","X","x",{target:"windows",distro:"Ubuntu"}),null).distro],["",""])
const windowsEnvironment={platform:"windows"},linuxEnvironment={platform:"linux"}
check("distro: field shown on Windows only",editor.toolsEditorBodyHtml(editor.toolsFormFromTool(null,null),{environment:windowsEnvironment,categories:[],icons:[]}).includes('data-field="distro"')&&!editor.toolsEditorBodyHtml(editor.toolsFormFromTool(null,null),{environment:linuxEnvironment,categories:[],icons:[]}).includes('data-field="distro"'))
eq("distro: preview names the distro",editor.toolsPreviewDestination({kind:"cli",target:"kali",distro:"Ubuntu-24.04",terminal_mode:"line"},windowsEnvironment),"runs in Ubuntu-24.04 (WSL), new tab")
const options=["a","b","c"].map((value,index)=>({value,hidden:index===1,closest:()=>({querySelectorAll:()=>options})}))
eq("radios: arrows skip hidden options and wrap",[editor.toolsSegKeyTarget(options[0],"ArrowRight").value,editor.toolsSegKeyTarget(options[0],"ArrowLeft").value,editor.toolsSegKeyTarget(options[2],"Home").value,editor.toolsSegKeyTarget(options[0],"Tab")],["c","c","a",null])
const editorSource=read("UI","js","pages","tools_editor.js")
check("radios: only the chosen option is in the tab order",/tabindex="'\+\(option\.value===value\?"0":"-1"\)/.test(editorSource))
check("recorder: message is a status tied to the input",editorSource.includes('aria-describedby="\'+id+\'"')&&editorSource.includes('role="status" aria-live="polite"'))
check("focus: editor and hot key card return focus to the card",(editorSource.match(/onClose:\(\)=>\{if\(typeof toolsReturnFocus==="function"\)toolsReturnFocus\(/g)||[]).length===2)
eq("output: counts text",detect.toolsOutputCountsText({records_new:1,ports_new:2,invalid:0}),"1 new record, 2 new ports.")
eq("output: nothing new",[detect.toolsOutputCountsText({}),detect.toolsOutputHasChanges({invalid:3}),detect.toolsOutputHasChanges({ports_updated:1})],["Nothing new for this profile.",false,true])
const previewHtml=detect.toolsOutputPreviewHtml({format_label:"nmap (normal)",host_count:1,port_count:2,counts:{ports_new:2},target_name:"<ACME>",rows:[{action:"new",label:"Port",value:"<22/tcp>"}]})
check("output: preview escapes and has a captioned table",previewHtml.includes("&lt;ACME&gt;")&&previewHtml.includes("&lt;22/tcp&gt;")&&previewHtml.includes("<caption")&&previewHtml.includes('scope="col"'))
eq("output: live profile is chosen first",detect.toolsOutputLiveTarget([{id:"a",status:"not_used"},{id:"b",status:"live"}]),"b")
check("output: targets list escapes and marks live",detect.toolsOutputTargetsHtml([{id:"a\"",name:"<x>",status:"live"}],"a\"").includes("&lt;x&gt; (live)"))
check("output: CSS rules are one line and tl- classes",/^\.tl-out-table td\{[^\n]*\}$/m.test(editorCss)&&!/\.out-/.test(editorCss.replace(/\.tl-out/g,"")))
check("mini html: tools tab, page and scripts in order",miniHtml.includes('data-tab="tools"')&&miniHtml.includes('data-page="tools"')&&miniHtml.includes('id="miniToolTableBody"')&&miniHtml.indexOf("components/tools-model.js")<miniHtml.indexOf("components/tools-mini.js")&&miniHtml.indexOf("mini-terminal.js")<miniHtml.indexOf("components/tools-mini.js")&&miniHtml.indexOf("components/tools-mini.js")<miniHtml.indexOf("windows/mini.js"))
check("mini html: no inline style or script",!/\sstyle=|<style|<script>/.test(miniHtml))
check("mini js: wires tools and refreshes on the tab",miniJs.includes('if(typeof miniToolsWire==="function")miniToolsWire()')&&miniJs.includes('if(tab==="tools"&&typeof miniToolsShown==="function")miniToolsShown()'))
check("mini css: tool rules are one line",miniCss.split("\n").filter((line)=>line.startsWith(".mini-tool")).every((line)=>/^[^{]+\{[^}]*\}$/.test(line))&&!/\n\s*\n/.test(miniCss))
function miniWorld(bridge,tabExtra){
const log={bridge:[],dispatched:[],staged:[],created:[],toasts:[],history:[],confirms:[],switched:[]}
const select={value:"",options:[{value:"wsl:kali-linux"},{value:"pwsh"}]}
const input={id:"miniTermInput",value:""}
const body={innerHTML:"",addEventListener(){}}
const elements={miniToolTableBody:body,miniTermShell:select,miniToolStatus:{textContent:""},miniToolFavBtn:{classList:{toggle(){}},setAttribute(){},addEventListener(){}},miniToolSearch:{addEventListener(){}}}
const tabs=[Object.assign({sessionId:"s1",shellId:"wsl:kali-linux",raw:false,fullScreen:false,activeJob:null,history:[]},tabExtra||{})]
const context={console,setTimeout,Promise,JSON,Object,Array,String,Error,
document:{getElementById:(id)=>elements[id]||null,addEventListener:()=>{}},
termState:{platform:"windows",shells:[]},
LoyaElements:require("../../UI/js/components/elements.js"),
LoyaValuePicker:{resolveForRun:()=>Promise.resolve({map:{ipv4:"10.0.0.5"},names:["IPv4"]})},
bridgeCall:(name,args)=>{log.bridge.push([name,args]);const answer=bridge[name];return Promise.resolve().then(()=>typeof answer==="function"?answer(args):answer)},
miniTermTab:()=>tabs[tabs.length-1],
miniTermLoad:()=>Promise.resolve(true),
miniTermCreate:()=>{log.created.push(select.value);tabs.push({sessionId:"n"+tabs.length,shellId:select.value,history:[]});return Promise.resolve(tabs[tabs.length-1])},
miniTermDispatch:(text,meta)=>{log.dispatched.push([text,meta.source]);return Promise.resolve("ok")},
miniTermStage:(text)=>{log.staged.push(text);return Promise.resolve()},
miniTermFitInput:()=>{},
miniSwitchTab:(tab)=>log.switched.push(tab),
termRecordCommandHistory:(tab,text)=>log.history.push(text),
showToast:(message,kind)=>log.toasts.push([message,kind||""]),
appConfirm:(message,options)=>{log.confirms.push([message,options.okLabel]);return Promise.resolve(true)},
miniCopy:(text)=>{log.copied=text}}
vm.createContext(context)
vm.runInContext(read("UI","js","components","tools-model.js"),context)
vm.runInContext(miniTools,context)
return {log,input,select,run:(code)=>vm.runInContext(code,context),context}
}
const miniOverview={environment:{platform:"windows"},tools:[tool("b_nmap","Nmap","nmap",{arguments:"-sV {IPv4}",favorite:true}),tool("b_burp","Burp","burp",{kind:"gui"}),tool("b_hide","Hidden","hide",{hidden:true}),tool("t_u","Ubuntu tool","utool",{shell_id:"wsl:Ubuntu"})]}
const key=(input,extra)=>Object.assign({key:"Enter",shiftKey:false,isComposing:false,target:input,prevented:false,stopped:false,preventDefault(){this.prevented=true},stopImmediatePropagation(){this.stopped=true}},extra||{})
async function main(){
let w=miniWorld({"tools.overview":miniOverview,"tools.prepare_cli":(args)=>({tool_id:args[0],shell_id:"wsl:kali-linux",line:"nmap "+(args[1]===null?"-sV {IPv4}":args[1]),cwd:"",unresolved:args[1]===null?["IPv4"]:[]})})
await w.run("miniToolsLoad(true)")
eq("mini: list hides hidden tools, favourites first",w.run("miniToolsVisible(miniTools.tools,'',false).map((one)=>one.id)"),["b_nmap","b_burp","t_u"])
eq("mini: search by @alias",w.run("miniToolsVisible(miniTools.tools,'@bur',false).map((one)=>one.id)"),["b_burp"])
eq("mini: favourites only",w.run("miniToolsVisible(miniTools.tools,'',true).map((one)=>one.id)"),["b_nmap"])
check("mini: rows escape and name the tool",w.run("miniToolsRowHtml({id:'x',name:'<b>',alias:'a',kind:'gui'})").includes('aria-label="&lt;b&gt;, GUI app, @a"'))
w.input.value="@nmap"
let event=key(w.input)
w.run("miniToolsAtKeydown")(event)
await turn()
eq("mini @: a hit is handled and runs in the current Kali session",[event.prevented,event.stopped,w.input.value,w.log.history,w.log.created,w.log.dispatched],[true,true,"",["@nmap"],[],[["nmap -sV 10.0.0.5","tool"]]])
w.input.value="@@nmap -x"
event=key(w.input)
w.run("miniToolsAtKeydown")(event)
eq("mini @@: escape is sent unchanged by the shell",[event.prevented,w.input.value],[false,"@nmap -x"])
w.input.value="@nothere"
event=key(w.input)
w.run("miniToolsAtKeydown")(event)
eq("mini @: unknown alias goes to the shell",[event.prevented,w.input.value],[false,"@nothere"])
w.input.value="@nmap"
event=key(w.input,{shiftKey:true})
w.run("miniToolsAtKeydown")(event)
eq("mini @: shift enter is ignored",event.prevented,false)
w=miniWorld({"tools.overview":miniOverview,"tools.prepare_cli":(args)=>({tool_id:args[0],shell_id:"wsl:kali-linux",line:"nmap -p 1",cwd:"",unresolved:[]})},{shellId:"pwsh"})
await w.run("miniToolsLoad(true)")
w.input.value="@nmap -p 1"
w.run("miniToolsAtKeydown")(key(w.input))
await turn()
eq("mini @: a PowerShell session gets a new Kali session",[w.log.bridge.find((call)=>call[0]==="tools.prepare_cli")[1],w.log.created,w.log.dispatched],[["b_nmap","-p 1","wsl:kali-linux"],["wsl:kali-linux"],[["nmap -p 1","tool"]]])
w=miniWorld({"tools.overview":miniOverview},{raw:true})
await w.run("miniToolsLoad(true)")
w.input.value="@nmap"
event=key(w.input)
w.run("miniToolsAtKeydown")(event)
eq("mini @: raw sessions never expand",event.prevented,false)
let calls=0
w=miniWorld({"tools.overview":miniOverview,"tools.launch_gui":(args)=>{calls++;if(!args[3])throw new Error("tool_error: "+JSON.stringify({code:"needs_root_gui",message:"Burp needs root.",confirm:"root"}));return {started:true,as_root:true}}})
await w.run("miniToolsLoad(true)")
await w.run("miniToolsLaunch(miniToolsFind('b_burp'))")
await turn()
eq("mini gui: root confirm relaunches as root",[calls,w.log.confirms[0][1],w.log.toasts.slice(-1)[0][0]],[2,"Start as root","Started Burp as root (GUI)"])
w=miniWorld({"tools.overview":miniOverview,"tools.launch_gui":()=>{throw new Error("tool_error: "+JSON.stringify({code:"not_installed",message:"Burp is not installed in Kali.",install_command:"sudo apt install burpsuite"}))}})
await w.run("miniToolsLoad(true)")
await w.run("miniToolsLaunch(miniToolsFind('b_burp'))")
await turn()
eq("mini gui: not installed offers the install command",[w.log.confirms[0],w.log.copied],[["Burp is not installed in Kali.","Copy install command"],"sudo apt install burpsuite"])
w=miniWorld({"tools.overview":()=>{throw new Error("No such bridge namespace: tools")}})
await w.run("miniToolsLoad(true)")
check("mini: a missing bridge shows a plain message",w.run("miniTools.error")==="Tools are not available in this window.")
const launchContext={console,setTimeout,Promise,JSON,Object,Array,String,Error,document:{addEventListener(){},createElement:()=>({className:"",textContent:"",appendChild(){}})},termState:{platform:"windows",shells:[]},log:[],cards:[],
bridgeCall:(name,args)=>{launchContext.log.push([name,args]);if(name==="tools.overview")return Promise.resolve({environment:{platform:"windows"},tools:[tool("b_nmap","Nmap","nmap",{integration:{key:"nmap",version:1,config:{}}}),tool("b_other","Other","other"),tool("b_new","New","new",{integration:{key:"nmap",version:2}})]});if(name==="tools.integrations")return Promise.resolve([{key:"nmap",label:"Nmap output",version:1,formats:["nmap"],parses_output:true},{key:"quiet",version:1,parses_output:false}]);if(name==="tools.expand_at")return Promise.resolve(args[0].startsWith("@nmap")?{line:"nmap -x",shell_id:"wsl:kali-linux"}:null);return Promise.resolve(null)},
LoyaProfileCard:{open:(options)=>{launchContext.cards.push(options);return {close(){}}}},
appConfirm:()=>Promise.resolve(true)}
vm.createContext(launchContext)
;["tools-model.js","tools-launch.js","tools-terminal.js"].forEach((name)=>vm.runInContext(read("UI","js","components",name),launchContext))
await vm.runInContext("LoyaTools.load()",launchContext)
await turn()
eq("integrations: backend parsers register one card action for matching slots",vm.runInContext("[LoyaTools.integrations().map((spec)=>spec.key),LoyaTools.cardActions('b_nmap').map((action)=>action.label),LoyaTools.cardActions('b_other').length,LoyaTools.cardActions('b_new').length]",launchContext),[["nmap"],["Import output into a profile"],0,0])
vm.runInContext("LoyaTools.showError(new Error('tool_error: '+JSON.stringify({code:'needs_root_gui',message:'m',staged:'sudo burpsuite',confirm:'root'})),'b_nmap')",launchContext)
eq("error card: root confirm action",launchContext.cards[0].actions.map((action)=>action.id),["copy","root","type","cancel"])
eq("chain step: @alias expands through the bridge",await vm.runInContext("Promise.all([toolsChainStepLine('@nmap -x','wsl:kali-linux'),toolsChainStepLine('echo hi',''),toolsChainStepLine('@a\\nb','')])",launchContext),[{line:"nmap -x",shell_id:"wsl:kali-linux"},null,null])
eq("chain step: plain lines never reach the bridge",launchContext.log.filter((call)=>call[0]==="tools.expand_at").length,1)
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: crashed -> "+(error&&error.stack||error));process.exit(1)})
