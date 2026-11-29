const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const JS=(...parts)=>fs.readFileSync(path.join(ROOT,"UI","js",...parts),"utf8")
const CSS=(...parts)=>fs.readFileSync(path.join(ROOT,"UI","css",...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail).slice(0,300)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
const turn=async()=>{for(let count=0;count<12;count++)await new Promise((resolve)=>setImmediate(resolve))}
const between=(text,from,to)=>{const start=text.indexOf(from);return text.slice(start,text.indexOf(to,start+1))}
const guarded=async(name,work)=>{try{await work()}catch(error){check(name,false,String(error&&error.message||error))}}
const SECRET="Winter2026!",DOTS="••••••"
const MAP={ipv4:"10.0.0.5",username:"jane",password:SECRET,"ntlm hash":"aad3b"}
const COMMAND="login {Username}:{Password}@{IPv4} {!Password} # {NTLM Hash}"
const REAL="login jane:"+SECRET+"@10.0.0.5 {Password} # aad3b",SHOWN="login jane:"+DOTS+"@10.0.0.5 {Password} # "+DOTS
const ROW={id:1,src:"CommandsNotes",title:"T",noise_level:"normal",command:COMMAND,category:"",sub:"",description:"",tags:""}
function node(){
const listeners={},made={}
return {value:"",innerHTML:"",textContent:"",title:"",dataset:{},style:{},children:[],childNodes:[],classList:{add(){},remove(){},toggle(){},contains:()=>false},attributes:{},firstElementChild:{className:""},
addEventListener(name,fn){(listeners[name]=listeners[name]||[]).push(fn)},fire(name,event){(listeners[name]||[]).forEach((fn)=>fn(Object.assign({preventDefault(){},stopPropagation(){}},event||{})))},
querySelector(selector){return made[selector]||(made[selector]=node())},querySelectorAll:()=>[],appendChild(child){this.children.push(child);return child},setAttribute(name,value){this.attributes[name]=value},focus(){}}
}
function page(files,extra){
const log={copied:[],runs:[],stage:[],records:[],chain:[],asked:[],notices:[]},byId={}
const sandbox=Object.assign({console,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},window:{addEventListener(){},innerWidth:1200,innerHeight:800},navigator:{clipboard:{writeText:(text)=>{log.copied.push(text);return Promise.resolve()}}},
document:{hidden:false,readyState:"loading",getElementById:(id)=>byId[id]||(byId[id]=node()),querySelector:()=>null,querySelectorAll:()=>[],createElement:node,addEventListener(){},removeEventListener(){},body:node()},
showToast(){},showStatusIsland(){},openModal(){},closeModal(){},openContextMenu:(items)=>{log.menu=items},appConfirm:(title,options)=>{log.asked.push(options.bodyHtml);return Promise.resolve(true)},
notesCmdTypeBadgeHtml:()=>"",archChipHtml:()=>"",archMenuItem:()=>({label:"a",fn(){}}),
bridgeCall:(name,args)=>{
if(name==="search.live_target"||name==="ai.live_target")return Promise.resolve({name:"box",map:Object.assign({},MAP),values:Object.assign({},MAP)})
if(name==="commands.runs")return Promise.resolve([{text:REAL,ran_at:"",target_snapshot:MAP},{text:"old "+SECRET,ran_at:"",target_snapshot:MAP}])
if(name==="terminal.chain_start"){log.chain.push(args[1].map((item)=>item.command));return Promise.resolve({chain_id:"c"})}
if(name==="commands.record_run"){log.records.push(args[2]);return Promise.resolve(true)}
return Promise.resolve({})
}},extra||{})
vm.createContext(sandbox)
sandbox.__log=log
vm.runInContext(JS("components","elements.js")+"\n"+files.join("\n"),sandbox)
return {sandbox,log,byId,run:(code)=>vm.runInContext(code,sandbox)}
}
const row=JSON.stringify(ROW),TERMINAL=JS("components","terminal.js")
const clean=(html)=>!html.includes(SECRET)&&!html.includes("aad3b")&&html.includes(DOTS)
;(async()=>{
const commands=()=>{
const world=page([TERMINAL,JS("pages","snippets.js"),JS("pages","commands.js")])
world.run("cmdsState.liveMap="+JSON.stringify(MAP)+";cmdsState.fillLive=true;termDispatchRun=(text)=>{__log.runs.push(text);return Promise.resolve('s')};termStageCommand=(text)=>{__log.stage.push(text);return Promise.resolve(null)}")
return world
}
await guarded("rule",async()=>{
const E=page([]).run("LoyaElements")
eq("what is shown: dots for secrets, the rest filled, marks as ever",E.shown(COMMAND,MAP),SHOWN)
eq("an empty secret stays an element",E.shown("{Password}",{password:""}),"{Password}")
eq("secret values inside a finished text",E.hide(REAL,MAP),SHOWN)
check("the dots are never the value of the map",E.maskValues(MAP)!==MAP&&MAP.password===SECRET)
})
await guarded("table",async()=>{
const world=commands(),html=world.run("cmdsRowHtml("+row+")")
check("Commands table: cell and tooltip show dots",clean(html)&&html.split(DOTS).length===5,html)
const tr=world.run("cmdsRenderRow("+row+")")
tr.querySelector(".cmds-copy-btn").fire("click");tr.querySelector(".cmds-go-btn").fire("click",{ctrlKey:false})
await turn()
eq("its copy button copies the real text",world.log.copied[0],REAL)
world.run("cmdsRunInTerminal("+row+")");await turn()
check("run sends and records the real text",world.log.runs.includes(REAL)&&world.log.records.includes(REAL)&&!world.log.runs.some((text)=>text.includes(DOTS)),world.log.runs)
world.run("cmdsState.fillLive=false")
check("fill off shows the names, not dots",world.run("cmdsRowHtml("+row+")").includes("{Username}:{Password}@{IPv4}"))
})
await guarded("card",async()=>{
const world=commands()
let card=null
world.sandbox.document.createElement=()=>card||(card=node())
world.sandbox.document.getElementById=(id)=>id==="cmdsCard"?card:node()
world.run("cmdsOpenCard("+row+")");await turn()
const part=(id)=>card.querySelector("#"+id)
part("cmdsCardFill").checked=true;part("cmdsCardFill").fire("change")
eq("command card shows dots",part("cmdsCardCode").textContent,SHOWN)
check("the runs in the card too, also one of an older text",clean(part("cmdsCardRuns").innerHTML)&&part("cmdsCardRuns").innerHTML.includes("old "+DOTS),part("cmdsCardRuns").innerHTML)
part("cmdsCardCode").textContent="changed in the page"
part("cmdsCardCopy").fire("click")
eq("Copy of the card takes the row, not what the page shows",world.log.copied,[REAL])
part("cmdsCardInsert").fire("click");await turn()
eq("Type without running too",world.log.stage,[REAL])
check("noise starts with a capital letter in the card",card.innerHTML.includes("<dd>Normal</dd>"))
})
await guarded("mini",async()=>{
const world=page([TERMINAL,JS("windows","mini.js")])
world.run("miniUpdateStatus=()=>{};miniTermDispatch=(text)=>{__log.runs.push(text);return Promise.resolve(null)};miniState.liveMap="+JSON.stringify(MAP)+";miniState.cmds=[Object.assign("+row+",{raw:{}})];miniRenderCmds()")
const tr=world.byId.miniCmdTableBody.children[0]
check("mini: cell and tooltip show dots",clean(tr.innerHTML)&&tr.innerHTML.split(DOTS).length===5,tr.innerHTML)
tr.innerHTML=""
world.run("miniRunCommand(miniState.cmds[0],'copy');miniRunCommand(miniState.cmds[0],'run')");await turn()
eq("mini: copy and run take the real text",[world.log.copied,world.log.runs],[[REAL],[REAL]])
})
await guarded("dashboard",async()=>{
const world=page([JS("components","card.js"),between(JS("pages","dashboard.js"),"function dashRunCommand","function dashOpenCommand"),"let termState={commandRunConfirm:'risky'};function dashRefresh(){};function dashErr(){};termDispatchRun=(text)=>{__log.runs.push(text);return Promise.resolve(null)}"])
const item=Object.assign({},ROW,{resolved:REAL,shown:SHOWN})
const html=world.run("renderCommandList(["+JSON.stringify(item)+"],'most_used_commands','')")
check("dashboard rows show dots in text and tooltip",clean(html),html)
check("without a shown text a row never falls back to the real one",!world.run("renderCommandList(["+JSON.stringify(Object.assign({},item,{shown:undefined}))+"],'x','')").includes(SECRET))
world.run("dashRunCommand("+JSON.stringify(item)+",false)");await turn()
eq("dashboard run sends the real text",world.log.runs,[REAL])
const live=world.run("renderLive({targets:[{name:'box',live:true}],target:{name:'box',values:"+JSON.stringify([{key:"IPv4",value:"10.0.0.5"},{key:"Password",value:SECRET}])+",value_count:2}})")
check("Live Target card shows dots, also in the tooltip, and keeps its copy button",!live.includes(SECRET)&&live.includes(DOTS)&&live.includes("10.0.0.5")&&(live.match(/data-act="copy-value"/g)||[]).length===2,live)
check("its copy reads the data",/if\(act==="copy-value"\)\{\nconst t=dashLiveTarget\(\)\nconst v=t&&t\.values\[parseInt\(el\.dataset\.idx,10\)\]\nif\(v\)dashCopy\(v\.value,/.test(JS("pages","dashboard.js")))
const jobs=world.run("renderJobs({items:[{state:'done',command:"+JSON.stringify(REAL)+",shown:"+JSON.stringify(SHOWN)+"}]})")
check("recent jobs show dots",clean(jobs),jobs)
})
await guarded("terminal",async()=>{
const world=page([TERMINAL])
const html=world.run("termFanoutRowsHtml("+JSON.stringify(COMMAND)+",[{id:'1',name:'one',values:{IPv4:'10.0.0.5',Username:'jane',Password:"+JSON.stringify(SECRET)+",'NTLM Hash':'aad3b'}}],{})")
check("Run against targets: the rows show dots",clean(html),html)
eq("and run the real text",world.run("termResolveForTarget("+JSON.stringify(COMMAND)+",{values:"+JSON.stringify(MAP)+"})"),REAL)
check("the question before a run shows the real text, as before",world.run("termRunConfirmHtml("+JSON.stringify(REAL)+",[],'x')").includes(SECRET))
const chains=page([TERMINAL,JS("components","action-chains.js")])
chains.run("termAskChainPolicy=(name,count,body)=>{__log.asked.push(body);return Promise.resolve('stop')};acTrackRun=()=>null;termRefreshJobs=()=>{};termStartJobsWatch=()=>{};acConfirmAndStart({name:'C'},[{label:'a',command:"+JSON.stringify(COMMAND)+",noise_level:'normal'}],{name:'box',values:"+JSON.stringify(MAP)+"},-1)");await turn()
check("the plan of a linear chain shows dots",chains.log.asked.length===1&&clean(chains.log.asked[0]),chains.log.asked)
eq("and the chain runs the real text",chains.log.chain,[[REAL]])
})
await guarded("flow",async()=>{
const badge="var liveBadge={target:{values:"+JSON.stringify(MAP)+"}};"+between(JS("components","live-target-badge.js"),"function liveBadgeHide","function liveBadgeIsSecret")
const world=page([JS("components","flow-rules.js"),TERMINAL,JS("components","flow-run.js"),badge])
const plan={target:{name:"box"},commands:[{node:"n2",title:"Scan",text:COMMAND,resolved:REAL,shown:SHOWN,missing:[],lookalikes:[]},{node:"n3",title:"Old",text:COMMAND,resolved:REAL,missing:[],lookalikes:[]}],warnings:[],errors:[],missing:[]}
const html=world.run("flowRunConfirmHtml(flowRunPlanModel("+JSON.stringify(plan)+",{}),{})")
check("the plan of a diagram shows dots",clean(html),html)
check("a destructive text is still found in the real text",world.run("flowRunPlanModel("+JSON.stringify({commands:[{node:"n",text:"{Password}",resolved:"rm -rf / ",shown:DOTS}]})+",{})").commands[0].destructive===true)
eq("a dry run report shows dots",world.run("flowRunDryReport({nodes:{a:{state:'planned',output:{resolved:["+JSON.stringify(REAL)+"]}}}},{nodes:[{id:'a',type:'command',config:{}}],edges:[]})")[0].lines[0].text,SHOWN)
check("the run details and the history too",/v\.resolved\.map\(\(c\)=>"\$ "\+E\(flowRunHide\(c\)\)\)/.test(JS("components","flow-run.js"))&&/n\.resolved\.map\(\(text\)=>typeof liveBadgeHide==="function"\?liveBadgeHide\(text\):text\)/.test(JS("pages","chains_history.js")))
check("the copy of a node output reads the data",/if\(sec\.kind==="list"\)return sec\.value\.join/.test(JS("components","flow-fields.js")))
})
await guarded("ai",async()=>{
const ai=JS("components","ai.js")
check("/target and /run show no secret values",/const shown=LoyaElements\.maskValues\(t\.values\)\nconst values=Object\.keys\(shown\)/.test(ai)&&!/aiNotice\("Typed into the terminal \(not run\): "\+cmd\)/.test(ai))
check("the form uses the same rule",/const isSecret=\(key\)=>elements\(\)\.isSecret\(key\)/.test(JS("components","command-editor.js")))
})
const notes=CSS("pages","notes.css")
check("block heads: the title takes the room and sits next to the handle",!/\.cmd-card-head\{[^}]*space-between/.test(notes)&&/\.cmd-card-title\{flex:1 1 0;[^}]*text-align:left/.test(notes))
check("badge and category have their own fixed columns, also without a category",/\.cmd-card-meta\{flex:0 0 min\(150px,20%\)/.test(notes)&&/\.cmd-card-head>\.cmd-card-type\{[^}]*width:92px/.test(notes)&&/\.cmd-card-type\+\.cmd-card-actions\{margin-left:calc\(min\(150px,20%\) \+ 10px\)\}/.test(notes))
check("the {} sign in the form's footer has room around it",/\.cmdform-hint \.cmd-card-el\{margin:0 4px/.test(CSS("command-form.css")))
console.log("secret_display: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})()
