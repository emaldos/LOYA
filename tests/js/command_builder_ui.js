const fs=require("fs")
const path=require("path")
const vm=require("vm")
const {FakeElement,settle}=require("./fake_dom.js")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),actual)}
class BuilderElement extends FakeElement{
replaceChildren(...nodes){
this.textContent=""
nodes.forEach((node)=>this.appendChild(node))
}
}
const body=new BuilderElement("body")
const store={}
const calls=[]
const toasts=[]
const staged=[]
const copied=[]
const modal={opened:0,closed:0}
let live={map:{IPv4:"10.10.11.23",Domain:"corp.example",Port:"8443",URL:"https://corp.example:8443",Password:"hunter2"},names:["IPv4","Domain","Port","URL","Password"]}
let createFails=false
globalThis.document={body,createElement:(tag)=>new BuilderElement(tag)}
globalThis.Option=function(text,value){const option=new BuilderElement("option");option.textContent=text;option.value=value;return option}
globalThis.localStorage={getItem:(key)=>Object.hasOwn(store,key)?store[key]:null,setItem:(key,value)=>{store[key]=String(value)}}
globalThis.showToast=(text,type)=>toasts.push([text,type])
globalThis.bridgeCall=(name,args)=>{
calls.push([name,args])
if(name==="search.live_target")return Promise.resolve(live)
if(name==="commands.create")return createFails?Promise.reject(new Error("Read only mode")):Promise.resolve(7)
return Promise.resolve(null)
}
globalThis.termStageCommand=(text)=>{staged.push(text);return Promise.resolve(null)}
Object.defineProperty(globalThis,"navigator",{value:{clipboard:{writeText:(text)=>{copied.push(text);return Promise.resolve()}}},configurable:true})
globalThis.openModal=(card)=>{modal.opened+=1;body.appendChild(card)}
globalThis.closeModal=()=>{modal.closed+=1}
const builder=require("../../UI/js/components/command-builder.js")
const data=require("../../UI/js/components/command-builder-data.js")
const typeInto=(root,fieldName,value)=>{
const input=root.querySelector('[data-cb-field="'+fieldName+'"]')
input.value=value
input.dispatch("input")
}
const commandOf=(root)=>root.querySelector(".cb-command").textContent
async function main(){
eq("toolFor: CLI cards match by binary or alias, GUI cards never",[{binary:"nmap",kind:"cli"},{binary:"/usr/bin/hydra",kind:"cli"},{binary:"netcat-wrapper",alias:"nc",kind:"cli"},{binary:"tcpdump",kind:"cli"},{binary:"wireshark",kind:"gui"},{binary:"nmap",kind:"gui"},{binary:"msfconsole",kind:"cli"},null].map((tool)=>builder.toolFor(tool)),["nmap","hydra","netcat","tcpdump-tshark","","","",""])
const builtinTools=JSON.parse(read("Cores","Services","tools","builtin_tools.json")).tools
eq("toolFor: the built-in cards that get a Build command action",builtinTools.filter((tool)=>builder.toolFor(tool)).map((tool)=>tool.id),["b_nmap","b_nikto","b_gobuster","b_ffuf","b_sqlmap","b_hydra","b_john","b_hashcat","b_tcpdump"])
eq("draft: eight fields for commands.create",builder.commandDraft("nmap","nmap -sS {IPv4}"),["Nmap: nmap -sS {IPv4}","Command builder","Nmap","nmap -sS {IPv4}","builder,nmap",data.toolsById.nmap.summary,"other","normal"])
eq("draft: loud tools are marked noisy, long titles are cut, empty commands refused",[builder.commandDraft("hydra","hydra x")[7],builder.commandDraft("curl","curl "+"a".repeat(90))[0].length,builder.commandDraft("curl"," "),builder.commandDraft("nope","x")],["noisy",66,null,null])
const host=new BuilderElement("div")
const controller=builder.mount(host,{toolId:"nmap"})
const root=controller.root
check("mount: the form shows before the live target answers",root.querySelectorAll("[data-cb-tool]").length===13&&commandOf(root)==="nmap -sS <target>")
await controller.ready
await settle()
eq("live: the target field fills from {IPv4}",commandOf(root),"nmap -sS 10.10.11.23")
const chip=root.querySelector('[data-cb-element="target"]')
check("live: the element chip is linked and named",chip.textContent==="{IPv4}"&&chip.classList.contains("is-linked")&&chip.getAttribute("aria-pressed")==="true")
check("live: the status names the elements used",root.querySelector(".cb-live-status").textContent==="Filled from the live target: {IPv4}")
check("live: only search.live_target was read",calls.every((call)=>call[0]==="search.live_target"))
check("live: a secret value is never placed in the page",!root.textContent.includes("hunter2")&&root.querySelectorAll("input").every((input)=>input.value!=="hunter2"))
eq("parts: every part of the command has a note",root.querySelectorAll(".cb-part").map((row)=>row.querySelector(".cb-part-code").textContent),["nmap","-sS","10.10.11.23"])
check("parts: notes are shown",root.querySelectorAll(".cb-part-note").every((note)=>note.textContent.length>5))
eq("warnings: the root warning shows",root.querySelectorAll(".cb-warning").map((row)=>row.textContent),["This scan type needs root or administrator rights (raw packets). Without them Nmap cannot run it."])
check("help: field help is on the page, linked to its input",root.querySelectorAll(".cb-help").length===4&&root.querySelector('[data-cb-field="target"]').getAttribute("aria-describedby")===root.querySelector(".cb-help").id)
typeInto(root,"target","it's here")
eq("quote: Bash",commandOf(root),"nmap -sS 'it'\\''s here'")
check("live: an edited field is no longer linked",!chip.classList.contains("is-linked"))
root.querySelector('[data-cb-shell="powershell"]').click()
eq("quote: PowerShell",commandOf(root),"nmap -sS 'it''s here'")
eq("state: the shell and tool are remembered, the values are not",JSON.parse(store["loya.commandBuilder"]),{shell:"powershell",tool:"nmap"})
root.querySelector('[data-cb-shell="bash"]').click()
await controller.refresh()
eq("live: a refresh keeps what the user typed",commandOf(root),"nmap -sS 'it'\\''s here'")
root.querySelector('[data-cb-element="target"]').click()
eq("live: the chip puts the live value back",commandOf(root),"nmap -sS 10.10.11.23")
const scan=root.querySelector('[data-cb-field="scanType"]')
scan.value="-sT"
scan.dispatch("change")
const versionBox=root.querySelectorAll("input").find((input)=>input.type==="checkbox")
versionBox.checked=true
versionBox.dispatch("change")
eq("form: selects and checkboxes rebuild the command",commandOf(root),"nmap -sT -sV 10.10.11.23")
check("warnings: the box hides when there is none",root.querySelector(".cb-warnings").hidden===true)
await controller.copy()
eq("copy: the built command goes to the clipboard",copied,["nmap -sT -sV 10.10.11.23"])
const before=calls.length
root.querySelector('[data-cb-act="terminal"]').click()
await settle()
eq("terminal: the command is staged on the input line",staged,["nmap -sT -sV 10.10.11.23"])
check("terminal: nothing is run and no bridge call is made",calls.length===before)
check("terminal: the view never calls a run function",!/termRun|termDispatchRun|terminal\.run|termSend|\.run_command|runInNewTab/.test(read("UI","js","components","command-builder.js")))
await controller.save()
const created=calls.filter((call)=>call[0]==="commands.create")
eq("save: commands.create gets the element form",created.map((call)=>call[1]),[["Nmap: nmap -sT -sV {IPv4}","Command builder","Nmap","nmap -sT -sV {IPv4}","builder,nmap",data.toolsById.nmap.summary,"other","normal"]])
check("save: the toast names the kept element",toasts[toasts.length-1][0]==="Added to your commands: Nmap: nmap -sT -sV {IPv4} (keeps {IPv4})")
typeInto(root,"target","10.9.9.9")
await controller.save()
eq("save: a typed value is saved as typed",calls.filter((call)=>call[0]==="commands.create")[1][1][3],"nmap -sT -sV 10.9.9.9")
createFails=true
eq("save: a refused save reports the reason",[await controller.save(),toasts[toasts.length-1]],[false,["Read only mode","error"]])
createFails=false
root.querySelector('[data-cb-tool="openssl"]').click()
eq("switch: another tool fills from its own elements",[commandOf(root),root.querySelector(".cb-live-status").textContent,root.querySelector(".cb-tool-title").textContent],["openssl s_client -connect corp.example:8443 -servername corp.example","Filled from the live target: {Domain}, {Port}","OpenSSL"])
root.querySelector('[data-cb-tool="nmap"]').click()
eq("switch: coming back keeps the earlier input for this session",commandOf(root),"nmap -sT -sV 10.9.9.9")
root.querySelector('[data-cb-tool="hashcat"]').click()
check("switch: an offline tool has no element chip",root.querySelectorAll(".cb-element").length===0&&commandOf(root)==="hashcat -m 0 -a 0 <hashes> <wordlist>")
live={map:{},names:[]}
const emptyHost=new BuilderElement("div")
const emptyController=builder.mount(emptyHost,{toolId:"netcat"})
await emptyController.ready
check("no live target: chips are disabled and placeholders stay",emptyController.root.querySelectorAll(".cb-element").every((button)=>button.disabled)&&commandOf(emptyController.root)==="nc -lvnp <port>"&&emptyController.root.querySelector(".cb-live-status").textContent==="")
await emptyController.refresh()
eq("no live target: asking says so",emptyController.root.querySelector(".cb-live-status").textContent,"No live target value fits this tool")
const savedBridge=globalThis.bridgeCall
globalThis.bridgeCall=()=>Promise.reject(new Error("locked"))
const lockedController=builder.mount(new BuilderElement("div"),{toolId:"curl"})
await lockedController.ready
eq("bridge error: the form still works",commandOf(lockedController.root),"curl <url>")
globalThis.bridgeCall=savedBridge
check("mount: the stored tool is used when none is asked for",builder.mount(new BuilderElement("div"),{}).getState().toolId==="hashcat")
check("mount: an unknown tool falls back",builder.mount(new BuilderElement("div"),{toolId:"nope"}).getState().toolId==="hashcat")
check("page: no reverse shell tool, and the page says why",!root.querySelectorAll("[data-cb-tool]").some((button)=>/shell|payload/i.test(button.textContent))&&root.querySelector(".cb-footnote").textContent.includes("no reverse shell"))
const opened=builder.open("hydra")
check("modal: opens on the asked tool",modal.opened===1&&opened.getState().toolId==="hydra"&&body.querySelector(".cb-modal").getAttribute("role")==="dialog")
await opened.ready
opened.root.querySelector('[data-cb-act="terminal"]').click()
await settle()
check("modal: closes when the command is sent to the terminal",modal.closed===1&&/^hydra /.test(staged[staged.length-1]))
const pageSource=read("UI","js","pages","tools.js")
const pageCalls=[]
const context=vm.createContext({console,Promise,setTimeout,LoyaCommandBuilder:{toolFor:builder.toolFor,open:(toolId)=>pageCalls.push(toolId)}})
vm.runInContext(pageSource,context)
const menuIds=(tool)=>vm.runInContext("toolsCardMenuItems("+JSON.stringify(tool)+",{readOnly:false}).map((item)=>item.sep?'-':item.id).join(' ')",context)
check("tools page: a matching card gets Build command after Copy command",menuIds({id:"b_nmap",binary:"nmap",kind:"cli",builtin:true}).startsWith("launch new-tab stage copy build - edit"))
check("tools page: other cards do not",!menuIds({id:"b_wireshark",binary:"wireshark",kind:"gui",builtin:true}).includes("build")&&!menuIds({id:"b_amass",binary:"amass",kind:"cli",builtin:true}).includes("build"))
check("tools page: the item label",vm.runInContext("toolsCardMenuItems({id:'x',binary:'ffuf',kind:'cli'},{readOnly:true}).find((item)=>item.id==='build').label",context)==="Build command")
await vm.runInContext("toolsPageAct('build',{id:'b_hydra',binary:'hydra',kind:'cli'})",context)
eq("tools page: the action opens the builder on that tool",pageCalls,["hydra"])
const bare=vm.createContext({console,Promise,setTimeout})
vm.runInContext(pageSource,bare)
check("tools page: without the builder script the menu is unchanged",!vm.runInContext("toolsCardMenuItems({id:'b_nmap',binary:'nmap',kind:'cli',builtin:true},{readOnly:false}).some((item)=>item.id==='build')",bare))
const utilities=read("UI","js","pages","intel_utilities.js")
check("utilities: the Command builder entry mounts the builder",/\{identifier:"builder",[^\n]*label:"Command builder",[^\n]*build:buildCommandBuilder\}/.test(utilities)&&utilities.includes("LoyaCommandBuilder.mount(panel,{})"))
check("utilities: coming back to the tab reads the live target again",utilities.includes("else if(entry.hooks&&entry.hooks.enter)entry.hooks.enter()")&&utilities.includes("return{enter:()=>controller.sync()}"))
}
main().catch((error)=>{failed++;console.log("FAIL: runner crashed - "+(error&&error.stack||error))}).finally(()=>{
console.log("command_builder_ui: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
