const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const JS=(...parts)=>read("UI","js",...parts)
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const guarded=async(name,work)=>{try{await work()}catch(error){check(name,false,String(error&&error.message||error))}}
const turn=async()=>{for(let count=0;count<12;count++)await new Promise((resolve)=>setImmediate(resolve))}
const MARKED="awk '{!print}' {File} {=u} ${!arr} {\"ip\":\"{IPv4}\"}"
const MAP={file:"/tmp/x",ipv4:"10.0.0.5",print:"never"}
const FILLED="awk '{print}' /tmp/x {u} ${!arr} {\"ip\":\"10.0.0.5\"}"
const SENT="awk '{print}' {File} {u} ${!arr} {\"ip\":\"{IPv4}\"}"
const between=(text,from,to)=>{const start=text.indexOf(from);return text.slice(start,text.indexOf(to,start))}
function element(){
return {value:"",selection:null,innerHTML:"",textContent:"",dataset:{},style:{},children:[],classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(child){this.children.push(child)},setAttribute(){},focus(){},setSelectionRange(start,end){this.selection=[start,end]},querySelector(){return element()},querySelectorAll:()=>[]}
}
function page(files,extra){
const log={runs:[],stage:[],copied:[],toasts:[],chain:[],batch:[],records:[]}
const input=element()
const sandbox=Object.assign({console,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},window:{addEventListener(){},innerWidth:1200,innerHeight:800},navigator:{clipboard:{writeText:(text)=>{log.copied.push(text);return Promise.resolve()}}},
document:{hidden:false,readyState:"loading",getElementById:(id)=>id==="terminalInput"?input:element(),querySelector:()=>null,querySelectorAll:()=>[],createElement:element,addEventListener(){},body:element()},
showToast:(text)=>log.toasts.push(text),showStatusIsland(){},openModal(){},closeModal(){},openContextMenu:(items)=>{log.menu=items},appConfirm:()=>Promise.resolve(true),
bridgeCall:(name,args)=>{
if(name==="search.live_target")return Promise.resolve({name:"box",map:Object.assign({},MAP)})
if(name==="terminal.chain_start"){log.chain.push(args[1].map((item)=>item.command));return Promise.resolve({})}
if(name==="terminal.batch_start"){log.batch.push(args[1].map((item)=>item.command));return Promise.resolve({concurrency:1})}
if(name==="commands.record_run"){log.records.push(args[2]);return Promise.resolve(true)}
if(name==="playbooks.commands")return Promise.resolve([{label:"one",command:MARKED,noise_level:"normal"}])
return Promise.resolve({})
}},extra||{})
vm.createContext(sandbox)
vm.runInContext((fs.existsSync(path.join(ROOT,"UI","js","components","elements.js"))?JS("components","elements.js"):"")+"\n"+files.join("\n"),sandbox)
return {sandbox,log,input,run:(code)=>vm.runInContext(code,sandbox)}
}
const TERMINAL=JS("components","terminal.js"),COMMANDS=JS("pages","commands.js"),SNIPPETS=JS("pages","snippets.js")
const row='({id:1,src:"CommandsNotes",title:"T",noise_level:"normal",command:'+JSON.stringify(MARKED)+'})'
;(async()=>{
const commands=()=>{
const world=page([TERMINAL,SNIPPETS,COMMANDS],{termStricterConfirm:undefined})
world.run("cmdsRenderTable=()=>{};cmdsRenderCategoryFilter=()=>{};termDispatchRun=(text,meta)=>{__log.runs.push([text,meta&&meta.unresolved]);return Promise.resolve('s')};termStageCommand=(text)=>{__log.stage.push(text);return Promise.resolve(null)}",Object.assign(world.sandbox,{__log:world.log}))
return world
}
await guarded("commands: run",async()=>{
const world=commands()
world.run("cmdsRunInTerminal("+row+")")
await turn()
eq("commands: a run sends the filled text and knows what is missing",world.log.runs,[[FILLED,["u"]]])
eq("commands: the run history keeps the text that was sent",world.log.records,[FILLED])
})
await guarded("commands: other actions",async()=>{
const world=commands()
world.run("cmdsRunButton("+row+",{ctrlKey:true})");await turn()
eq("commands: Ctrl copies the filled text",world.log.copied,[FILLED])
world.run("cmdsRunButton("+row+",{shiftKey:true})");await turn()
eq("commands: Shift types the filled text",world.log.stage,[FILLED])
world.run("cmdsRunButton("+row+",{altKey:true})");await turn()
eq("commands: Alt copies the raw text with its marks",world.log.copied[1],MARKED)
world.run("cmdsState.liveMap="+JSON.stringify(MAP)+";cmdsState.fillLive=true;cmdsCopyCommand("+row+")")
eq("commands: Copy with fill on",world.log.copied[2],FILLED)
world.run("cmdsState.fillLive=false;cmdsCopyCommand("+row+")")
eq("commands: Copy with fill off never holds a mark",world.log.copied[3],SENT)
eq("commands: the list shows no marks with fill off",world.run("cmdsShownCommand("+row+")"),SENT)
})
await guarded("terminal: risks",async()=>{
const world=page([TERMINAL])
const unresolved=(text,meta)=>world.run("termCommandRisks("+JSON.stringify(text)+","+JSON.stringify(meta||{})+")").filter((risk)=>/Unresolved/.test(risk))
eq("terminal: an ignored word or a value with braces is no risk when the caller knows what is missing",unresolved("echo {print} {x}",{unresolved:[]}),[])
eq("terminal: the missing element is named",unresolved("echo {u}",{unresolved:["u"]}),["Unresolved placeholder: {u}"])
eq("terminal: a typed line is read with the same rule",[unresolved("echo {IPv4}").length,unresolved("awk '{ if(x) {print} }' {{a}} @{u} %{http_code} ${b}").length,unresolved("curl -d '{\"ip\":\"{IPv4}\"}'").length],[1,0,1])
eq("terminal: Tab jumps over ignored words",world.run("termPlaceholderSpans('a {!x} {y} {=z}')").map((span)=>span[2]),["y","z"])
})
await guarded("terminal: targets",async()=>{
const world=page([TERMINAL])
eq("terminal: run against targets fills each one",world.run("termResolveForTarget("+JSON.stringify(MARKED)+",{values:"+JSON.stringify({FILE:"/tmp/x",IPv4:"10.0.0.5",print:"never",u:""})+"})"),FILLED)
const html=world.run("termFanoutRowsHtml('echo {!a} {IPv4}',[{id:'1',name:'one',values:{IPv4:'{Nope}'}},{id:'2',name:'two',values:{}}],{})")
check("terminal: a row is unresolved only when an element has no value",/<label class="term-fanout-row">/.test(html)&&/<label class="term-fanout-row unresolved">/.test(html)&&html.split(" unresolved\"").length===2,html)
check("terminal: the rows show no marks",!html.includes("{!")&&html.includes("echo {a} {Nope}"))
})
await guarded("terminal: suggestions",async()=>{
const world=page([TERMINAL])
world.run("termFindTab=()=>null;termUpdateLiveEcho=()=>{};termSuggestHide=()=>{};termSuggestAccept({command:'x {!a} {IPv4} {Port}'})")
await turn()
eq("terminal: an accepted suggestion is filled, without marks, with the first missing element selected",[world.input.value,world.input.selection],["x {a} 10.0.0.5 {Port}",[15,21]])
})
await guarded("terminal: Tab",async()=>{
const world=page([TERMINAL])
world.run("termFindTab=()=>null;termUpdateLiveEcho=()=>{};termSuggestHide=()=>{};termEnsureActiveSession=()=>Promise.resolve('s');termSubmitCommand=()=>{};termSuggestAccept({command:'x {!a} {Port} {!a} {=b}'})")
await turn()
const jump=()=>{world.input.selectionStart=world.input.selection[0];world.input.selectionEnd=world.input.selection[1];world.run("termJumpPlaceholder(1)");return world.input.value.slice(world.input.selection[0],world.input.selection[1])}
eq("terminal: Tab skips words that are ignored in the saved command",[jump(),jump(),jump()],["{b}","{Port}","{b}"])
world.run("termSendLine()")
world.input.value="y {a}"
world.input.selection=[0,0]
eq("terminal: after the line was sent the same word is a normal one",jump(),"{a}")
world.run("termPerformClickAction('insert','z {a} {Port}',{ignored:['a']})")
await turn()
world.input.selection=[0,0]
eq("terminal: the same for a command that was typed without running",jump(),"{Port}")
world.run("termClearStagedInput()")
world.input.value="{a}"
world.input.selection=[0,0]
eq("terminal: clearing the line forgets the ignored words",jump(),"{a}")
eq("terminal: an ignored word that is also a missing element still stops",world.run("LoyaElements.resolve('{!a} {a}',{}).ignored"),[])
})
await guarded("targets: page size",async()=>{
const TARGETS=JS("pages","targets.js")
const world=page(["let tgtState={sizes:{targets:20,elements:20,loot:20}};function tgtGoToTablePage(tab,page){__pages.push([tab,page])}",between(TARGETS,TARGETS.includes("const tgtSizeRequests")?"const tgtSizeRequests":"function tgtSetPageSize","function tgtPageRows")],{__pages:[]})
const server={targets:20,elements:20,loot:20},waiting=[]
let broken=""
world.sandbox.bridgeCall=(name,args)=>new Promise((resolve,reject)=>waiting.push(()=>{
if(name==="targets.get_page_sizes")return resolve(Object.assign({},server))
if(broken==="refused")return reject(new Error("Save failed."))
server[args[0]]=args[1]
if(broken==="lost answer")return reject(new Error("lost"))
resolve(args[1])
}))
const settle=async()=>{await turn();while(waiting.length){waiting.pop()();await turn()}}
const shown=()=>world.run("JSON.stringify(tgtState.sizes)")
for(broken of ["refused","lost answer"]){
world.log.toasts.length=0
world.run("tgtSetPageSize('loot',50)")
await settle()
eq("targets: a failed page size shows what is stored and says so ("+broken+")",[shown()===JSON.stringify(server),world.log.toasts.length],[true,1])
}
broken=""
world.run("tgtSetPageSize('targets',50);tgtSetPageSize('targets',100);tgtSetPageSize('elements',10)")
await settle()
eq("targets: two sizes picked quickly store the last one",[server.targets,server.elements,shown()===JSON.stringify(server)],[100,10,true])
})
await guarded("terminal: playbook",async()=>{
const world=page([TERMINAL])
world.run("termRefreshJobs=()=>{};termStartJobsWatch=()=>{};termToggleJobsDrawer=()=>{};termRunPlaybook(1,'Chain')")
await turn()
eq("terminal: a chain started from the terminal sends no marks",world.log.chain,[[SENT]])
})
await guarded("action chains",async()=>{
const world=page([TERMINAL,JS("components","action-chains.js")])
const values={FILE:"/tmp/x",IPv4:"10.0.0.5",print:"never"}
eq("chains: items are filled without marks",world.run("acBuildChainItems([{label:'a',command:"+JSON.stringify(MARKED)+"}],"+JSON.stringify(values)+",-1)").map((item)=>item.command),[FILLED])
eq("chains: what is missing",world.run("acMissingByStep([{command:"+JSON.stringify(MARKED)+"}],"+JSON.stringify(values)+")").map((item)=>item.missing),[["u"]])
})
await guarded("mini",async()=>{
const MINI=JS("windows","mini.js")
const world=page([TERMINAL,MINI])
world.run("miniTermDispatch=(text,meta)=>{__log.runs.push([text,meta.unresolved]);return Promise.resolve('s')};miniTermStage=(text)=>{__log.stage.push(text)};miniState.liveMap="+JSON.stringify(MAP),Object.assign(world.sandbox,{__log:world.log}))
world.run("miniRunCommand("+row+",'run')");world.run("miniRunCommand("+row+",'insert')");await turn()
eq("mini: a run sends the filled text and knows what is missing",world.log.runs,[[FILLED,["u"]]])
eq("mini: typing without running",world.log.stage,[FILLED])
const items=world.run("miniRunItems("+row+")")
items.find((item)=>item.label==="Copy Command").fn();items.find((item)=>item.label==="Copy Raw Command").fn()
eq("mini: copy and raw copy",world.log.copied,[FILLED,MARKED])
eq("mini: without a live target no marks are shown",world.run("miniState.liveMap={};miniResolveCommand("+JSON.stringify(MARKED)+")"),SENT)
})
await guarded("looks like an element",async()=>{
const NAMES=["IPv4"],LOOKS="nmap { IPv4 } {IPv4} { Nope } {{IPv4}} ${IPv4}",WARNING="Looks like an element but is sent as text: { IPv4 }. Use Element in the command to fill it."
const withNames=(world)=>{const old=world.sandbox.bridgeCall;world.sandbox.bridgeCall=(name,args)=>name==="search.live_target"?Promise.resolve({name:"box",map:Object.assign({},MAP),names:NAMES}):name==="playbooks.commands"?Promise.resolve([{label:"one",command:LOOKS,noise_level:"normal"}]):name==="targets.targets"?Promise.resolve([{id:"1",name:"box",status:"live",values:{IPv4:"10.0.0.5"}}]):old(name,args);return world}
const looksRow=(command)=>'({id:1,src:"CommandsNotes",title:"T",noise_level:"normal",command:'+JSON.stringify(command)+'})'
const bodies=(world)=>{const seen=[];world.sandbox.appConfirm=(title,options)=>{seen.push(String(options&&options.bodyHtml||""));return Promise.resolve(false)};return seen}
const terminal=withNames(page([TERMINAL]))
eq("terminal: the risk is named",terminal.run("termCommandRisks('nmap { IPv4 }',{unresolved:[],lookalikes:['{ IPv4 }']})"),[WARNING])
eq("terminal: no risk without one",terminal.run("termCommandRisks('nmap { IPv4 }',{unresolved:[],lookalikes:[]})"),[])
const list=commands()
withNames(list)
list.run("termDispatchRun=(text,meta)=>{__log.runs.push([text,termCommandRisks(text,meta)]);return Promise.resolve('s')}",Object.assign(list.sandbox,{__log:list.log}))
list.run("cmdsRunInTerminal("+looksRow(LOOKS)+");cmdsRunInTerminal("+looksRow("nmap {{ IPv4 }} { Nope } {IPv4}")+")")
await turn()
eq("commands: a run shows it and sends the text as it is",list.log.runs,[[LOOKS.replace(" {IPv4} "," 10.0.0.5 "),[WARNING]],["nmap {{ IPv4 }} { Nope } 10.0.0.5",[]]])
list.run("termPerformClickAction=(action,text,meta)=>{__log.stage.push(meta.lookalikes)};cmdsRunButton("+looksRow(LOOKS)+",{ctrlKey:true})")
await turn()
eq("commands: the other actions know it too",list.log.stage,[["{ IPv4 }"]])
const mini=page([TERMINAL,JS("windows","mini.js")])
withNames(mini)
mini.run("miniUpdateStatus=()=>{};miniRenderCmds=()=>{};miniTermDispatch=(text,meta)=>{__log.runs.push(termCommandRisks(text,meta));return Promise.resolve(null)}",Object.assign(mini.sandbox,{__log:mini.log}))
mini.run("miniRefreshLiveTarget()")
await turn()
mini.run("miniRunCommand("+looksRow(LOOKS)+",'run')")
await turn()
eq("mini: a run shows it",mini.log.runs,[[WARNING]])
check("mini: the names leave the window when it locks",/miniState\.liveMap=\{\};miniState\.liveNames=\[\]/.test(JS("windows","mini.js")))
const dash=page([between(JS("pages","dashboard.js"),"function dashRunCommand","function dashOpenCommand"),"let termState={commandRunConfirm:'risky'};function dashRefresh(){};function dashErr(){}"])
dash.run("termDispatchRun=(text,meta)=>{__log.runs.push(meta.lookalikes);return Promise.resolve(null)};dashRunCommand({id:1,src:'Commands',command:'x',resolved:'x',missing:[],lookalikes:['{ IPv4 }']},false)",Object.assign(dash.sandbox,{__log:dash.log}))
await turn()
eq("dashboard: a run shows it",dash.log.runs,[["{ IPv4 }"]])
const chain=withNames(page([TERMINAL]))
const chainBodies=bodies(chain)
chain.run("termRunPlaybook(1,'Chain')")
await turn()
check("terminal: a chain shows it",chainBodies.length===1&&chainBodies[0].includes(WARNING)&&chainBodies[0].includes("1 of 1 steps were flagged risky"),chainBodies[0])
const actions=withNames(page([TERMINAL,JS("components","action-chains.js")]))
const actionBodies=bodies(actions)
actions.run("acConfirmAndStart({name:'Chain'},[{label:'a',command:"+JSON.stringify(LOOKS)+",noise_level:'normal'}],{name:'box',values:{IPv4:'10.0.0.5'}},-1)")
await turn()
check("chains: the confirmation shows it",actionBodies.length===1&&actionBodies[0].includes(WARNING),actionBodies[0])
const flowRun=page([JS("components","flow-rules.js"),TERMINAL,JS("components","flow-run.js")])
const plan={target:{name:"box"},commands:[{node:"n2",title:"Scan",text:LOOKS,resolved:LOOKS,missing:[],lookalikes:["{ <b> }"]}],warnings:[],errors:[],missing:[]}
const model=flowRun.run("flowRunConfirmHtml(flowRunPlanModel("+JSON.stringify(plan)+",{}),{})")
check("flow: the plan shows it, escaped",model.includes("Looks like an element but is sent as text: { &lt;b&gt; }. Use Element in the command to fill it.")&&!model.includes("<b> }"),model.slice(0,300))
eq("flow: it does not block",flowRun.run("flowRunCanStart(flowRunPlanModel("+JSON.stringify(plan)+",{}),true)"),true)
})
await guarded("literals",async()=>{
const LITERAL="a {!!x} {!=y} {!z} {IPv4}"
const list=commands()
list.run("cmdsRunInTerminal("+'({id:1,src:"CommandsNotes",command:'+JSON.stringify(LITERAL)+'})'+")")
await turn()
eq("commands: a literal is sent with one mark less, once",list.log.runs.map((run)=>run[0]),["a {!x} {=y} {z} 10.0.0.5"])
const NOTES=JS("pages","notes.js")
const world=page([between(NOTES,"function notesCmdCodeHtml","function notesRenderCmdCardEmbed"),"function notesEscapeHtml(s){return String(s)}"])
eq("notes: a card shows the text of a literal",world.run("notesCmdCodeHtml("+JSON.stringify(LITERAL)+")"),'a <span class="cmd-card-literal">{!x}</span> <span class="cmd-card-literal">{=y}</span> <span class="cmd-card-ignored">{z}</span> {IPv4}')
check("notes: Copy never reads the drawn text again",NOTES.includes("if(code)notesCopyCommand(LoyaCommandText.storedOf(code))"))
check("notes: a literal is not underlined as an element",NOTES.includes('closest(".cmd-card-el,.cmd-card-literal")?[]'))
const terminal=page([TERMINAL])
terminal.run("termFindTab=()=>({buffer:'',jobHistory:[]});termAiTail=()=>'';termAiRedact=()=>Promise.resolve({text:'',found:[]});termAiRedactionNote=()=>'';termAiAsk=()=>Promise.resolve('Try:\\n```bash\\necho {!print} {=x} {!!lit}\\n```');termStageCommand=(text,words)=>{__log.stage.push([text,words]);return Promise.resolve(null)};termAiSuggestNext()",Object.assign(terminal.sandbox,{__log:terminal.log}))
await turn()
eq("terminal: a suggestion of the AI is typed without marks",terminal.log.stage,[["echo {print} {x} {!lit}",["print"]]])
})
await guarded("flow",async()=>{
const world=page([JS("components","flow-rules.js")])
eq("flow: the chips list elements and forced ones once",world.run("flowPlaceholders("+JSON.stringify(MARKED+" {file} {{x}}")+")"),["File","u","IPv4"])
const model=page([JS("components","flow-model.js")])
eq("flow: the node on the diagram shows no marks",model.run("flowNodeSummary({type:'command',config:{commands:[{text:'echo {!a} {=b}'}]}})"),"echo {a} {b}")
})
await guarded("notes",async()=>{
const NOTES=JS("pages","notes.js")
const world=page([between(NOTES,"function notesDecodeCmdToken","function notesHandleLinkClick"),NOTES.includes("function notesCmdCodeHtml")?between(NOTES,"function notesCmdCodeHtml","function notesRenderCmdCardEmbed"):"","function notesEscapeHtml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}"],{atob:(text)=>Buffer.from(text,"base64").toString("binary"),TextDecoder,Uint8Array})
const token=Buffer.from(JSON.stringify({command:MARKED})).toString("base64url")
eq("notes: a command link copies what it shows, without marks",world.run("notesCmdLinkCopyText('cmd:"+token+"',"+JSON.stringify(SENT)+",'')"),SENT)
eq("notes: a card copies the text without marks",world.run("notesCmdLinkCopyText('cmd:"+token+"','','cmdcard:"+token+"')"),SENT)
eq("notes: a link that shows something else is refused",world.run("notesCmdLinkCopyText('cmd:"+token+"','ls','')"),null)
eq("notes: a card in the editor shows names, tells ignored and forced apart, and stays escaped",world.run("notesCmdCodeHtml('<b> {!a} {c} {=d}')"),'&lt;b&gt; <span class="cmd-card-ignored">{a}</span> {c} <span class="cmd-card-forced">{d}</span>')
})
await guarded("dashboard and ai",async()=>{
const DASH=JS("pages","dashboard.js"),AI=JS("components","ai.js")
const world=page([between(DASH,"function dashRunCommand","function dashOpenCommand"),"let termState={commandRunConfirm:'risky'};function dashRefresh(){};function dashErr(){}"])
world.run("termDispatchRun=(text,meta)=>{__log.runs.push([text,meta.unresolved]);return Promise.resolve('s')};dashRunCommand({id:1,src:'Commands',command:"+JSON.stringify(MARKED)+",resolved:"+JSON.stringify(FILLED)+",missing:['u']},false);dashRunCommand({id:1,src:'Commands',command:"+JSON.stringify(MARKED)+"},false)",Object.assign(world.sandbox,{__log:world.log}))
await turn()
eq("dashboard: a run sends the filled text and knows what is missing",world.log.runs[0],[FILLED,["u"]])
eq("dashboard: without a filled text it still sends no marks",world.log.runs[1][0],SENT)
check("chains: the AI chain card and the run panel show no marks",JS("components","ai-chain-card.js").includes("aiChainText(LoyaElements.plain(aiChainIsObj(c)?c.text:c),160)")&&JS("components","flow-run.js").includes("LoyaElements.plain(c&&c.text)"))
check("ai: text from a reply is typed without marks",AI.includes("const plain=LoyaElements.plain(command)")&&AI.includes("aiFillForTerminal(plain,")&&AI.includes(".catch(()=>LoyaElements.plain(raw))"))
check("chains page: copy and text of a step",JS("pages","chains.js").includes("writeText(LoyaElements.plain(cmd.command))")&&JS("pages","chains.js").includes("chainsEscapeHtml(LoyaElements.plain(cmd.command))"))
check("notes editor: the copy entries of a card",JS("pages","notes_editor.js").includes("if(d)notesCopyCommand(d.command)")&&JS("pages","notes.js").includes("if(data)notesCopyCommand(data.command)")&&JS("pages","notes.js").includes('LoyaCommandText.filled(stored||"").then((text)=>notesProCopy(text,'))
global.LoyaElements=require("../../UI/js/components/elements.js")
const core=require("../../UI/js/pages/reporting_core.js")
const FIGURE='<figure class="rpt-cmd" data-type="bash"><figcaption>T</figcaption><pre>'+MARKED.replace(/"/g,"&quot;")+"</pre></figure>"
check("reports: a command block is stored with its marks",JS("pages","reporting_widgets.js").includes("pre.textContent=d.command;f.appendChild")&&core.sanitizeHtml(FIGURE).includes("{!print}")&&core.sanitizeHtml(FIGURE).includes("{=u}"))
check("reports: the source view keeps the marks and reads them back",core.markdownToHtml(core.htmlToMarkdown(FIGURE)).includes("{!print}"))
check("reports: the read only view shows no marks",/function render\(container,html\)\{[\s\S]{0,200}RC\.shownHtml\(RC\.sanitizeHtml\(html\|\|""\)\)/.test(JS("pages","reporting_widgets.js")))
eq("reports: shown text has no marks",core.htmlToText(FIGURE),"T\n"+SENT)
const URL_COMMAND='curl "http://h/?a=1&lt=2&copy=3&reg=4&#64=9&notit;" &lt; {x}'
const escaped=(value)=>value.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
const URL_FIGURE='<figure class="rpt-cmd" data-type="bash"><figcaption>T</figcaption><pre>'+escaped(URL_COMMAND)+"</pre></figure>"
eq("reports: a query string with & is shown as it is stored",core.htmlToText(URL_FIGURE),"T\n"+URL_COMMAND)
eq("reports: saving it twice changes nothing",core.sanitizeHtml(core.sanitizeHtml(URL_FIGURE)),core.sanitizeHtml(URL_FIGURE))
eq("reports: the source view keeps it",core.htmlToText(core.markdownToHtml(core.htmlToMarkdown(URL_FIGURE))).includes(URL_COMMAND),true)
eq("reports: only a whole entity is decoded",core.shownHtml('<figure class="rpt-cmd"><pre>a&copy=1&lt=2&#64=3 &lt; &#64; {!x}</pre></figure>'),'<figure class="rpt-cmd"><pre>a&amp;copy=1&amp;lt=2&amp;#64=3 &lt; @ {x}</pre></figure>')
const urlWorld=commands()
urlWorld.run("cmdsRunInTerminal("+'({id:1,src:"CommandsNotes",command:'+JSON.stringify(URL_COMMAND+" {IPv4}")+'})'+")")
await turn()
eq("commands: a run sends it as it is stored",urlWorld.log.runs.map((run)=>run[0]),[URL_COMMAND+" 10.0.0.5"])
eq("reports: only command blocks are touched",core.shownHtml("<p>{!a}</p><pre>{!b}</pre>"+'<figure class="rpt-cmd"><pre>{!c} &lt;b&gt;</pre></figure><p>{=d}</p>'),"<p>{!a}</p><pre>{!b}</pre>"+'<figure class="rpt-cmd"><pre>{c} &lt;b&gt;</pre></figure><p>{=d}</p>')
})
check("files: LF only",!fs.readFileSync(__filename,"utf8").includes("\r"))
console.log("elements_users: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})()
