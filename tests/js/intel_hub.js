const fs=require("fs")
const path=require("path")
const Core=require("../../UI/js/pages/intel_core.js")
const ROOT=path.resolve(__dirname,"..","..")
function read(...parts){return fs.readFileSync(path.join(ROOT,...parts),"utf8")}
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,left,right){check(name,JSON.stringify(left)===JSON.stringify(right),JSON.stringify(left)+" != "+JSON.stringify(right))}
const MAIN=read("UI","windows","main.html"),APP=read("UI","js","app.js"),HUB=read("UI","pages","intel.html"),PAGE=read("UI","js","pages","intel.js"),CORE=read("UI","js","pages","intel_core.js"),CSS=read("UI","css","pages","intel.css"),CVE=read("UI","js","pages","cve.js")
const EVIL='"><img src=x onerror=alert(1)>\'<script>x</script>'
eq("esc: quotes, tags and empty values",[Core.esc(EVIL).includes("<"),Core.esc(EVIL).includes('"'),Core.esc(EVIL).includes("'"),Core.esc(null),Core.esc(7)],[false,false,false,"","7"])
eq("safeUrl: https and http with a host are kept",[Core.safeUrl(" https://attack.mitre.org/ "),Core.safeUrl("http://10.0.0.5:8080/a?b=1#c")],["https://attack.mitre.org/","http://10.0.0.5:8080/a?b=1#c"])
for(const bad of ["javascript:alert(1)","JaVaScRiPt:alert(1)","data:text/html,x","//evil.example/x","/relative","file:///etc/passwd","https://","https:// evil.example","https://user:pw@evil.example/","https://a.example/\"onclick=\"x","https://a.example/<b>","https://a.example/`x`","ftp://a.example/","https://a.example/"+"a".repeat(2100)])check("safeUrl: refused "+bad.slice(0,40),Core.safeUrl(bad)==="")
eq("hostOf",[Core.hostOf("https://www.kali.org/tools/nmap/"),Core.hostOf("nope")],["kali.org",""])
eq("attackUrl: techniques and sub techniques only",[Core.attackUrl("T1003"),Core.attackUrl("t1003.002"),Core.attackUrl("AML.T0051"),Core.attackUrl("T1003/../x"),Core.attackUrl("")],["https://attack.mitre.org/techniques/T1003/","https://attack.mitre.org/techniques/T1003/002/","","",""])
eq("letterOf",[Core.letterOf("zero trust"),Core.letterOf("2FA"),Core.letterOf("")],["Z","#","#"])
eq("queryWords: lower case, at most 12",[Core.queryWords("  SSH  Keys "),Core.queryWords("a b c d e f g h i j k l m n").length],[["ssh","keys"],12])
const SAMPLE=[{id:"a",name:"Alpha",category:"One",tags:["x","y"],risk:"High"},{id:"b",name:"Beta",category:"Two",tags:["y"],risk:"Low"},{id:"c",name:"Gamma ssh",category:"One",tags:[],risk:"High",page:"ssh-only-in-page"}]
eq("filter: every word must match, page is not searched",Core.filterItems(SAMPLE,{query:"ssh"}).map((item)=>item.id),["c"])
eq("filter: equals on a text field and on a list field",[Core.filterItems(SAMPLE,{equals:{category:"One"}}).length,Core.filterItems(SAMPLE,{equals:{tags:"y"}}).map((item)=>item.id),Core.filterItems(SAMPLE,{equals:{category:""}}).length],[2,["a","b"],3])
eq("filter: tests get the context",Core.filterItems(SAMPLE,{tests:[(item,context)=>context.favourites.has(item.id)]},{favourites:new Set(["b"])}).map((item)=>item.id),["b"])
eq("distinct: first seen order with counts",Core.distinct(SAMPLE,"tags"),[{value:"x",count:1},{value:"y",count:2}])
eq("countLabel",[Core.countLabel(1,1,"site"),Core.countLabel(3,10,"entry"),Core.countLabel(10,10,"path")],["1 site","3 of 10 entries","10 paths"])
eq("tabs: Home first, then the ten tabs in the roadmap order",Core.TABS.map((tab)=>tab.label),["Home","CVE","Resources","OS paths","Cheat sheets","Ports","Tools index","Utilities","AI security","Playbooks","Glossary"])
check("tabs: every view of every tab is defined",Core.TABS.every((tab)=>(tab.views||[]).every((view)=>Core.VIEWS[view]&&Core.VIEWS[view].pack)))
Core.TABS.forEach((tab)=>{
check("hub: tab button "+tab.id,HUB.includes('data-intel-tab="'+tab.id+'" id="intelTab-'+tab.id+'" role="tab"')&&HUB.includes("<span>"+tab.label+"</span>"))
check("hub: panel "+tab.id,HUB.includes('data-intel-panel="'+tab.id+'" id="intelPanel-'+tab.id+'" role="tabpanel" aria-labelledby="intelTab-'+tab.id+'"'))
})
check("hub: only the Home tab starts active and focusable",(HUB.match(/class="intel-tab active"/g)||[]).length===1&&(HUB.match(/tabindex="0"/g)||[]).length===1&&HUB.includes('class="intel-tab active" data-intel-tab="home"'))
check("hub: no inline style or script",!/\sstyle=|<script|<style/.test(HUB))
const context={favourites:new Set(["evil"]),terminal:true,commands:true,checked:new Set(["evil"])}
const evilItem={id:"evil",name:EVIL,category:EVIL,tags:[EVIL],pricing:EVIL,description:EVIL,url:"https://ok.example/"+"a",os:EVIL,path:EVIL,contents:EVIL,why:EVIL,risk:EVIL,attack:[EVIL,"T1003"],task:EVIL,command:EVIL,notes:EVIL,item:EVIL,artifact:EVIL,windows:EVIL,macos:EVIL,linux:EVIL,shell:EVIL,section:EVIL,purpose:EVIL,example:EVIL,bash:EVIL,powershell:EVIL,cmd:EVIL,log:EVIL,meaning:EVIL,kind:EVIL,filter:EVIL,shows:EVIL,provider:EVIL,title:EVIL,find:EVIL,fix:EVIL,records:EVIL,retention:EVIL,port:EVIL,protocols:[EVIL],service:EVIL,c2:true,text:EVIL,ids:[EVIL],term:EVIL,definition:EVIL,own:true}
function clean(html){return !/<(img|script)/i.test(html)&&!/"\s*on[a-z]+=/i.test(html.replace(/&quot;/g,""))&&!/onerror=alert\(1\)>/.test(html.replace(/&gt;/g,""))}
Object.keys(Core.VIEWS).filter((id)=>Core.VIEWS[id].row).forEach((id)=>{
const html=Core.rowsHtml(id,[evilItem,evilItem],0,2,context)
check("rows: hostile text is escaped in "+id,clean(html)&&html.length>40,html.slice(0,200))
check("rows: no ids in the markup of "+id,!/\sid="/.test(html))
})
const evilPlaybook={id:"p",title:EVIL,summary:EVIL,audience:EVIL,phases:{contain:[{id:"s",text:EVIL,commands:[{shell:EVIL,code:EVIL}]}],investigate:[],recover:[{id:"t",text:"ok",commands:[]}],report:[]}}
check("playbook: hostile text is escaped",clean(Core.playbookHtml(evilPlaybook,context))&&clean(Core.playbookListHtml([evilPlaybook],"p")))
eq("playbook: steps are counted and empty phases are skipped",[Core.playbookSteps(evilPlaybook),(Core.playbookHtml(evilPlaybook,context).match(/class="intel-phase /g)||[]).length],[2,2])
check("playbook: text export lists the phases and commands",Core.playbookText({title:"T",summary:"S",phases:{contain:[{text:"Unplug",commands:[{shell:"bash",code:"ip link"}]}]}})==="T\nS\n\nContain\n1. Unplug\n   [Bash] ip link")
check("rows: a group title is written once per group",(Core.rowsHtml("cheatsheets",[{section:"A",command:"x"},{section:"A",command:"y"},{section:"B",command:"z"}],0,3,context).match(/class="intel-group"/g)||[]).length===2)
check("rows: the terminal button needs the terminal helper",Core.rowsHtml("os_triage",[{task:"t",command:"c"}],0,1,{terminal:false,commands:false}).indexOf('data-intel-act="terminal"')<0&&Core.rowsHtml("os_triage",[{task:"t",command:"c"}],0,1,context).includes('data-intel-act="terminal"'))
check("rows: only an own site can be edited or deleted",!Core.rowsHtml("resources",[{id:"a",name:"n",url:"https://a.example/",tags:[]}],0,1,context).includes("editsite")&&Core.rowsHtml("resources",[{id:"own-1",name:"n",url:"https://a.example/",tags:[],own:true}],0,1,context).includes('data-intel-act="deletesite"'))
check("rows: paging renders only the asked range",(Core.rowsHtml("glossary",Array.from({length:500},(unused,index)=>({term:"t"+index,definition:"d"})),80,160,context).match(/intel-row-term/g)||[]).length===80)
eq("commandDraft: cheat sheet",Core.commandDraft("cheatsheets",{command:"man",shell:"bash",section:"Help",purpose:"Read",example:"man 5 sshd_config"},"example"),["man (Bash)","Cheat sheets","Help","man 5 sshd_config","intel,bash","Read","other","normal"])
eq("commandDraft: triage, cloud and none",[Core.commandDraft("os_triage",{task:"Users",os:"Kali Linux",command:"who",notes:""},"command")[0],Core.commandDraft("cloud",{provider:"AWS",command:"sts get-caller-identity",example:"aws sts get-caller-identity"},"example")[3],Core.commandDraft("glossary",{command:"x"},"command"),Core.commandDraft("cloud",{provider:"AWS"},"example")],["Users (Kali Linux)","aws sts get-caller-identity",null,null])
eq("siteDraft: errors",[Core.siteDraft({name:"",url:"https://a.example"}).error,Core.siteDraft({name:"A",url:"javascript:alert(1)"}).error,Core.siteDraft({name:"A",url:"https://a.example",tags:"1,2,3,4,5,6,7,8,9,10,11"}).error],["Give the site a name.","The address must start with https:// or http:// and name a host.","Use at most 10 tags."])
eq("siteDraft: cleaned site",Core.siteDraft({id:"own-1",name:"  My   site ",url:" https://a.example/x ",category:" Lab ",tags:"a, b ,,",description:" d "}).site,{name:"My site",url:"https://a.example/x",category:"Lab",tags:["a","b"],description:"d",id:"own-1"})
eq("ownSiteItem",[Core.ownSiteItem({id:"own-1",name:"n",url:"https://a.example/",category:"Lab",tags:["t"]}).category,Core.ownSiteItem({id:"own-1",name:"n",url:"u",category:"Lab",tags:["t"]}).tags,Core.ownSiteItem({id:"own-1",name:"n",url:"u"}).own],["My sites",["t","Lab"],true])
const packsFolder=path.join(ROOT,"Assets","knowledge")
if(fs.existsSync(packsFolder)){
Object.keys(Core.VIEWS).forEach((id)=>{
const file=path.join(packsFolder,Core.VIEWS[id].pack+".json")
if(!fs.existsSync(file))return
const items=JSON.parse(fs.readFileSync(file,"utf8")).items
const view=Core.VIEWS[id]
if(view.prepare)items.forEach(view.prepare)
if(view.row){
const started=Date.now()
const html=Core.rowsHtml(id,items,0,items.length,context)
check("pack "+id+": every row renders",html.length>items.length*20&&!html.includes("undefined")&&Date.now()-started<2000,String(html.indexOf("undefined")))
}else check("pack "+id+": playbooks render",items.every((playbook)=>Core.playbookHtml(playbook,context).includes("intel-phase")&&Core.playbookSteps(playbook)>0))
;[view.chip&&view.chip.field,view.group].concat((view.selects||[]).map((select)=>select.field)).filter(Boolean).forEach((field)=>check("pack "+id+": field "+field+" has values",Core.distinct(items,field).length>0))
check("pack "+id+": search finds the first item",Core.filterItems(items,{query:String(items[0][Object.keys(items[0]).find((key)=>key!=="id"&&typeof items[0][key]==="string")]).split(/\s+/)[0]}).length>0)
})
}
check("main: the dock button says Library on the cve page key",/<button class="nav-btn" data-page="cve"[^>]*><i class="icon icon-shield"><\/i><span>Library<\/span><\/button>/.test(MAIN)&&MAIN.includes('<section class="page" data-page="cve"></section>'))
check("main: the dock still has ten page buttons",(MAIN.match(/<button class="nav-btn" data-page="/g)||[]).length===10)
const order=["pages/cve.js","pages/intel_core.js","pages/intel_util_core.js","pages/intel_utilities.js","pages/intel.js","js/app.js"].map((name)=>MAIN.indexOf(name))
check("main: scripts load in order before app.js",order.every((position,index)=>position>0&&(index===0||position>order[index-1])))
const links=MAIN.match(/<link rel="stylesheet"[^>]*>/g)||[]
check("main: intel css is linked and glass.css stays last",links[links.length-1].includes("glass.css")&&links.some((link)=>link.includes("pages/intel.css"))&&links.some((link)=>link.includes("pages/intel-utilities.css")))
check("app: cve stays the page key and intel is an alias",APP.includes("cve:initCve")&&APP.includes('intel:()=>goToPage("cve")'))
check("cve: the page mounts inside the hub and falls back to the page",CVE.includes('typeof intelMountHub==="function"?intelMountHub():null')&&CVE.includes("const page=hub||document.querySelector('.page[data-page=\"cve\"]')"))
check("cve: switching a CVE tab brings the CVE hub tab forward",CVE.includes('if(typeof intelShowCve==="function")intelShowCve()'))
check("page: links are confirmed and opened by the app's own opener",PAGE.includes('appConfirm("Open this link in your browser?"')&&PAGE.includes('bridgeCall("notes.open_url",[safe])')&&!/window\.open|location\.href|location\.assign/.test(PAGE))
check("page: no network calls besides the local page file",(PAGE.match(/fetch\(/g)||[]).length===1&&PAGE.includes('fetch("../pages/intel.html")')&&!/XMLHttpRequest|WebSocket|https?:\/\//.test(PAGE.replace('placeholder="https://"',"")))
check("page: a missing pack shows the empty state",PAGE.includes('"Not installed yet"')&&PAGE.includes("entry.error=intelErr(error,\"missing\")"))
check("page: commands go to the input line only",PAGE.includes("termStageCommand(String(text))")&&!/terminal\.run|termRunCommand\(/.test(PAGE))
;[["intel.js",PAGE],["intel_core.js",CORE],["intel.css",CSS],["intel.html",HUB]].forEach(([name,text])=>{
check(name+": no blank lines",!/\n\s*\n/.test(text)&&!text.startsWith("\n"))
check(name+": no em or en dash",!/[\u2013\u2014]/.test(text))
check(name+": LF line endings",!text.includes("\r"))
})
check("js: no comment lines",![PAGE,CORE].some((text)=>text.split("\n").some((line)=>/^\s*(\/\/|\/\*)/.test(line))))
const decls=CSS.replace(/\{[^}]*\}/g,"{}")
check("css: every class is prefixed intel-",(decls.match(/\.[a-zA-Z][\w-]*/g)||[]).every((name)=>/^\.(intel-|hidden$|icon$|set-input$|cve-page$|active$|done$)/.test(name)),(decls.match(/\.[a-zA-Z][\w-]*/g)||[]).filter((name)=>!/^\.(intel-|hidden$|icon$|set-input$|cve-page$|active$|done$)/.test(name)).join(" "))
check("css: no standard scrollbar properties (WebKitGTK)",!/scrollbar-(width|color)/.test(CSS))
check("css: no comments, one rule per line",!CSS.includes("/*")&&CSS.split("\n").filter(Boolean).every((line)=>/^@media [^{]+\{$/.test(line)||line==="}"||(line.match(/\{/g)||[]).length===1))
check("css: reduced motion switches the transitions off",CSS.includes('html[data-motion="reduce"] .intel-card:hover{transform:none}')&&/html\[data-motion="reduce"\][^{]*\{transition:none\}/.test(CSS))
check("css: only theme tokens besides the local severity colours",!/#[0-9a-fA-F]{3,8}/.test(CSS.split("\n").slice(2).join("\n")))
check("mount: the active tab is drawn as soon as the hub mounts, Home needs no second click",/intelState\.ready=true\nintelShowTab\(intelState\.tab\)\n/.test(PAGE))
check("tabs: the tab bar is centred and still scrolls when the window is narrow",/\.intel-tabs\{[^}]*margin:0 auto[^}]*overflow-x:auto/.test(CSS))
console.log("intel_hub: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
