const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const COMMANDS=read("UI","js","pages","commands.js")
const SNIPPETS=read("UI","js","pages","snippets.js")
const MINI=read("UI","js","windows","mini.js")
const SETTINGS=read("UI","js","pages","settings.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const turn=async()=>{for(let count=0;count<12;count++)await new Promise((resolve)=>setImmediate(resolve))}
function backend(mode){
const server={favorites:[],favorites_only:false,fill_live:true,page_size:20,run:{command_click_action:"copy",snippet_click_action:"copy",command_run_confirm:"risky",snippet_run_confirm:"risky",run_destination:"active",confirm_multiline_paste:true,use_conpty:false,full_terminal_default:false},rows:[],waiting:[],calls:[],fail:new Map(),toasts:[],hang:new Map(),held:[],timers:[]}
const stars=()=>({favorites:server.favorites.slice(),favorites_only:server.favorites_only})
const methods={
"search.favorites":stars,
"search.set_favorites":(list,only)=>{server.favorites=list.slice();server.favorites_only=only;return true},
"search.set_favorite":(key,on)=>{server.favorites=server.favorites.filter((item)=>item!==key).concat(on?[key]:[]);return stars()},
"search.set_favorites_only":(on)=>{server.favorites_only=on;return stars()},
"save_settings":(values)=>{Object.assign(server,JSON.parse(JSON.stringify(values)));return true},
"search.live_target":()=>({name:"",map:{}}),
"commands.stamp":()=>"s","commands.history":()=>({}),"commands.list":()=>server.rows.slice(),
"commands.get_fill_live":()=>server.fill_live,"commands.set_fill_live":(on)=>{server.fill_live=on;return on},
"commands.get_page_size":()=>server.page_size,"commands.set_page_size":(size)=>{server.page_size=size;return size},
"terminal.get_settings":()=>Object.assign({},server.run),"terminal.set_run_behaviour":(values)=>{Object.assign(server.run,values);return Object.assign({},server.run)}
}
const perform=(name,args)=>{
const broken=server.fail.get(name)
if(broken==="refused")throw new Error("refused")
const answer=methods[name](...args)
if(broken==="lost answer")throw new Error("lost answer")
return answer
}
server.bridgeCall=(name,args)=>{
server.calls.push(name)
const copied=JSON.parse(JSON.stringify(args||[]))
return new Promise((resolve,reject)=>{
const work=()=>{try{return {answer:perform(name,copied)}}catch(error){return {error}}}
const early=mode==="at call"?work():null
if(server.hang.get(name)>0){
server.hang.set(name,server.hang.get(name)-1)
server.held.push(()=>{const outcome=early||work();if(outcome.error)reject(outcome.error);else resolve(outcome.answer)})
return
}
server.waiting.push(()=>{const outcome=early||work();if(outcome.error)reject(outcome.error);else resolve(outcome.answer)})
})
}
server.setTimeout=(run,delay)=>{server.timers.push({run,delay,live:true});return server.timers.length}
server.clearTimeout=(id)=>{if(server.timers[id-1])server.timers[id-1].live=false}
server.passTime=async()=>{
await turn()
server.timers.filter((timer)=>timer.live).forEach((timer)=>{timer.live=false;timer.run()})
await server.settle()
}
server.settle=async()=>{
await turn()
while(server.waiting.length){server.waiting.pop()();await turn()}
}
return server
}
function commandsPage(mode){
const server=backend(mode)
const sandbox={console,document:{getElementById:()=>null,addEventListener(){}},window:{},setTimeout:server.setTimeout,clearTimeout:server.clearTimeout,showToast:(text,kind)=>server.toasts.push(kind),bridgeCall:server.bridgeCall,archSyncToggle:()=>false}
sandbox.LoyaPager=require("../../UI/js/components/pager.js")
sandbox.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(sandbox)
vm.runInContext(SNIPPETS,sandbox)
vm.runInContext(COMMANDS,sandbox)
vm.runInContext("cmdsRenderTable=()=>{};cmdsRenderCategoryFilter=()=>{};cmdsPopulateHistoryLists=()=>{}",sandbox)
const run=(text)=>vm.runInContext(text,sandbox)
return {server,run,star:(id)=>{run('cmdsToggleFavorite({src:"Commands",id:'+id+'})')},filter:()=>{run('typeof cmdsToggleFavoritesOnly==="function"?cmdsToggleFavoritesOnly():cmdsSetFavoritesOnly(!cmdsState.favoritesOnly)')},shown:()=>run("cmdsState.favorites.slice().sort().join()"),stored:()=>server.favorites.slice().sort().join()}
}
function miniPage(){
const server=backend("at release")
const from=MINI.includes("const MINI_SAVE_WAIT_MS")?MINI.indexOf("const MINI_SAVE_WAIT_MS"):MINI.indexOf("let miniFavoriteQueue")
const start=from>=0?from:MINI.indexOf("function miniToggleFavorite(")
const sandbox={miniState:{favorites:[],favoritesOnly:false},miniFavKey:(n)=>n.src+":"+n.id,miniRenderCmds(){},bridgeCall:server.bridgeCall,showToast:(text,kind)=>server.toasts.push(kind),console:{error(){}},setTimeout:server.setTimeout,clearTimeout:server.clearTimeout}
sandbox.miniIsFav=(n)=>sandbox.miniState.favorites.includes(sandbox.miniFavKey(n))
sandbox.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(sandbox)
vm.runInContext(MINI.slice(start,MINI.indexOf("function miniCmdMeta(")),sandbox)
return {server,sandbox,star:(id)=>vm.runInContext('miniToggleFavorite({src:"Commands",id:'+id+'})',sandbox),shown:()=>sandbox.miniState.favorites.slice().sort().join(),stored:()=>server.favorites.slice().sort().join()}
}
function settingsPage(){
const server=backend("at release")
const ids={}
;["setCmdClickAction","setCmdRunConfirm","setRunDestination","setTermPasteConfirm","setTermConpty","setTermFullDefault"].forEach((id)=>{ids[id]={id,value:"",checked:false}})
const sandbox={document:{getElementById:(id)=>ids[id]||null},setTimeout:server.setTimeout,clearTimeout:server.clearTimeout,CMDS_SAVE_WAIT_MS:8000,bridgeCall:server.bridgeCall,termApplied:[],setStatus(){}}
sandbox.termApplyRunBehaviour=(stored)=>sandbox.termApplied.push(stored)
sandbox.cmdsStricterConfirm=(first,second)=>["always","risky","never"].find((mode)=>mode===first||mode===second)||"risky"
sandbox.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(sandbox)
if(COMMANDS.includes("function cmdsSettled("))vm.runInContext(COMMANDS.slice(COMMANDS.indexOf("function cmdsSettled("),COMMANDS.indexOf("function cmdsQueued(")),sandbox)
vm.runInContext(SETTINGS.slice(SETTINGS.indexOf("const SET_RUN_BEHAVIOUR_FIELDS"),SETTINGS.indexOf("function setApplyTerminalSuggest(")),sandbox)
sandbox.setApplyRunBehaviour(server.run)
return {server,sandbox,ids,pick:(id,value)=>{if(typeof value==="boolean")ids[id].checked=value;else ids[id].value=value;sandbox.setDoSaveRunBehaviour({target:ids[id]})}}
}
(async()=>{
for(const mode of ["at call","at release"]){
let page=commandsPage(mode)
page.star(1);page.star(2)
await page.server.settle()
check("commands, "+mode+": two stars clicked quickly are both stored",page.stored()==="Commands:1,Commands:2",page.stored())
check("commands, "+mode+": and both are on the screen",page.shown()===page.stored(),page.shown())
page=commandsPage(mode)
page.star(1);page.star(1)
await page.server.settle()
check("commands, "+mode+": a star clicked twice quickly ends where it started",page.stored()===""&&page.shown()==="",page.stored()+" | "+page.shown())
page=commandsPage(mode)
page.star(1);page.filter()
await page.server.settle()
check("commands, "+mode+": a star and the filter clicked quickly are both stored",page.stored()==="Commands:1"&&page.server.favorites_only===true&&page.run("cmdsState.favoritesOnly")===true,page.stored()+" "+page.server.favorites_only)
page=commandsPage(mode)
page.filter();page.filter()
await page.server.settle()
check("commands, "+mode+": the filter clicked twice quickly ends off, stored and shown",page.server.favorites_only===false&&page.run("cmdsState.favoritesOnly")===false,page.server.favorites_only+" "+page.run("cmdsState.favoritesOnly"))
for(const broken of ["refused","lost answer"]){
page=commandsPage(mode)
page.server.favorites=["Commands:5"]
page.server.fail.set("search.set_favorite",broken);page.server.fail.set("search.set_favorites",broken)
page.star(1)
await page.server.settle()
check("commands, "+mode+": the star shows what is stored when the call is "+broken,page.shown()===page.stored()&&page.server.toasts.join()==="error",page.shown()+" | "+page.stored())
page=commandsPage(mode)
page.server.fail.set("search.set_favorites_only",broken);page.server.fail.set("search.set_favorites",broken)
page.filter()
await page.server.settle()
check("commands, "+mode+": the filter shows what is stored when the call is "+broken,page.run("cmdsState.favoritesOnly")===page.server.favorites_only,page.run("cmdsState.favoritesOnly")+" | "+page.server.favorites_only)
page=commandsPage(mode)
page.server.fail.set("commands.set_fill_live",broken);page.server.fail.set("commands.set_page_size",broken)
page.run("cmdsSetFillLive(false);cmdsSetPageSize(50)")
await page.server.settle()
check("commands, "+mode+": fill and page size show what is stored when the call is "+broken,page.run("cmdsState.fillLive")===page.server.fill_live&&page.run("cmdsState.pageSize")===page.server.page_size,page.run("cmdsState.fillLive+' '+cmdsState.pageSize"))
}
page=commandsPage(mode)
page.run("cmdsSetFillLive(false);cmdsSetFillLive(true)")
await page.server.settle()
check("commands, "+mode+": fill toggled twice quickly stores the last click",page.server.fill_live===true&&page.run("cmdsState.fillLive")===true,String(page.server.fill_live))
page=commandsPage(mode)
page.run("cmdsSetPageSize(50);cmdsSetPageSize(100)")
await page.server.settle()
check("commands, "+mode+": two page sizes picked quickly store the last one",page.server.page_size===100&&page.run("cmdsState.pageSize")===100,String(page.server.page_size))
page=commandsPage(mode)
page.run("cmdsRefresh()")
await turn()
page.server.waiting.shift()()
await turn()
page.star(1)
await page.server.settle()
check("commands, "+mode+": a list reload that started before a click never hides the new star",page.shown()==="Commands:1"&&page.stored()==="Commands:1",page.shown()+" | "+page.stored())
}
let page=commandsPage("at call")
page.server.favorites=["CommandsNotes:8"];page.server.favorites_only=true
page.star(9)
await page.server.settle()
check("commands: starring keeps stars made elsewhere and the saved filter",page.stored()==="Commands:9,CommandsNotes:8"&&page.server.favorites_only===true,page.stored())
page=commandsPage("at call")
page.server.rows=[{id:1,src:"Commands"}]
const older=page.run("cmdsRefresh()")
await turn();page.server.waiting.shift()();await turn()
const held=page.server.waiting.splice(0)
page.server.rows=[{id:1,src:"Commands"},{id:2,src:"Commands"}]
const newer=page.run("cmdsRefresh()")
held.filter((release,index)=>index!==0).forEach((release)=>release())
await page.server.settle()
await newer
held[0]()
await older
check("commands: an older list answer never replaces a newer one",page.run("cmdsState.rows.length")===2,String(page.run("cmdsState.rows.length")))
page=commandsPage("at release")
if(page.run('typeof cmdsReadSetting')==="function"){
page.server.fill_live=false
page.run('cmdsReadSetting("fill_live",(on)=>{cmdsState.fillLive=on})')
page.run("cmdsSetFillLive(true)")
await page.server.settle()
}
check("commands: the saved fill state read at start never undoes a click",page.run("cmdsState.fillLive")===true&&page.server.calls.includes("commands.set_fill_live")&&page.server.fill_live===true)
page=commandsPage("at release")
page.server.fill_live=false;page.server.favorites_only=true
page.run('cmdsReadSetting("fill_live",(on)=>{cmdsState.fillLive=on});cmdsOpenQuickRun()')
await page.server.settle()
check("commands: the saved fill state read at start never undoes the Quick Run entry",page.run("cmdsState.fillLive===true&&cmdsState.favoritesOnly===true"),page.run("cmdsState.fillLive+' '+cmdsState.favoritesOnly"))
for(const name of ["search.set_favorite","search.favorites","commands.history","search.live_target","commands.set_fill_live","commands.set_page_size","commands.stamp"]){
page=commandsPage("at release")
page.server.rows=[{id:1,src:"Commands"}]
page.server.hang.set(name,1)
page.star(1);page.run("cmdsSetFillLive(false);cmdsSetPageSize(50)")
await page.server.settle()
page.run("cmdsRefresh()")
await page.server.settle()
if(name==="commands.stamp")await page.server.passTime()
check("commands: the rows show while "+name+" never answers",page.run("cmdsState.rows.length")===1,String(page.run("cmdsState.rows.length")))
}
page=commandsPage("at release")
page.server.hang.set("search.set_favorite",1)
page.star(1)
await page.server.settle()
page.star(2)
await page.server.settle()
check("commands: a later save waits for the one before it",page.stored()==="",page.stored())
await page.server.passTime()
check("commands: but not forever",page.stored()==="Commands:2"&&page.shown()==="Commands:2",page.stored()+" | "+page.shown())
page.server.held.forEach((release)=>release())
await page.server.settle()
check("commands: a late answer changes nothing back and what it wrote is shown",page.stored()==="Commands:1,Commands:2"&&page.shown()===page.stored(),page.stored()+" | "+page.shown())
page=commandsPage("at release")
page.server.hang.set("search.set_favorite",1)
page.star(1)
await page.server.settle()
page.star(1)
await page.server.passTime()
page.server.held.forEach((release)=>release())
await page.server.settle()
check("commands: a late star never wins over a newer click on the same star",page.stored()===""&&page.shown()==="",page.stored()+" | "+page.shown())
page=commandsPage("at call")
page.server.hang.set("search.favorites",1)
page.run("cmdsRefresh()")
await page.server.settle()
page.star(3)
await page.server.passTime()
page.server.held.forEach((release)=>release())
await page.server.settle()
check("commands: a late read never hides a newer star",page.shown()==="Commands:3",page.shown())
page=commandsPage("at release")
page.server.hang.set("search.set_favorites_only",1)
page.filter()
await page.server.settle()
page.filter()
await page.server.passTime()
page.server.held.forEach((release)=>release())
await page.server.settle()
check("commands: a late filter never wins over a newer click",page.server.favorites_only===false&&page.run("cmdsState.favoritesOnly")===false,page.server.favorites_only+" "+page.run("cmdsState.favoritesOnly"))
for(const [name,first,second,read] of [["fill_live","cmdsSetFillLive(false)","cmdsSetFillLive(true)","fillLive"],["page_size","cmdsSetPageSize(50)","cmdsSetPageSize(100)","pageSize"]]){
page=commandsPage("at release")
page.server.hang.set("commands.set_"+name,1)
page.run(first)
await page.server.settle()
page.run(second)
await page.server.passTime()
check("commands: "+name+" is saved although an earlier save hangs",page.server[name]===page.run("cmdsState."+read),page.server[name]+" "+page.run("cmdsState."+read))
page.server.held.forEach((release)=>release())
await page.server.settle()
check("commands: a late save of "+name+" never wins",page.server[name]===page.run("cmdsState."+read)&&[true,100].includes(page.server[name]),page.server[name]+" "+page.run("cmdsState."+read))
}
let mini=miniPage()
mini.star(1);mini.star(2)
await mini.server.settle()
check("mini: two stars clicked quickly are both stored and shown",mini.stored()==="Commands:1,Commands:2"&&mini.shown()===mini.stored(),mini.stored())
mini=miniPage()
mini.server.favorites=["Commands:9"]
mini.star(1)
await mini.server.settle()
check("mini: a star made elsewhere meanwhile is kept",mini.stored()==="Commands:1,Commands:9"&&mini.shown()===mini.stored(),mini.stored())
mini=miniPage()
mini.star(1);mini.star(1)
await mini.server.settle()
check("mini: a star clicked twice quickly ends where it started",mini.stored()===""&&mini.shown()==="",mini.stored())
for(const broken of ["refused","lost answer"]){
mini=miniPage()
;["search.set_favorite","save_settings"].forEach((name)=>mini.server.fail.set(name,broken))
mini.star(1)
await mini.server.settle()
check("mini: the star shows what is stored when the call is "+broken,mini.shown()===mini.stored()&&mini.server.toasts.join()==="error",mini.shown()+" | "+mini.stored())
}
mini=miniPage()
const hasFilter=typeof mini.sandbox.miniToggleFavoritesOnly==="function"
if(hasFilter){mini.sandbox.miniToggleFavoritesOnly();mini.star(1);mini.sandbox.miniToggleFavoritesOnly();mini.sandbox.miniToggleFavoritesOnly();await mini.server.settle()}
check("mini: the filter and a star clicked quickly are both stored and shown",hasFilter&&mini.server.favorites_only===true&&mini.sandbox.miniState.favoritesOnly===true&&mini.stored()==="Commands:1")
check("mini: the filter button uses the same call",MINI.includes('document.getElementById("miniCmdFavBtn").addEventListener("click",miniToggleFavoritesOnly)')&&!/save_settings",\[\{favorites/.test(MINI))
mini=miniPage()
mini.server.hang.set("search.set_favorite",1)
mini.star(1)
await mini.server.settle()
mini.star(2)
await mini.server.passTime()
check("mini: a hanging save does not block later ones forever",mini.stored()==="Commands:2"&&mini.shown()==="Commands:2",mini.stored()+" | "+mini.shown())
mini.server.held.forEach((release)=>release())
await mini.server.settle()
check("mini: what a late answer wrote is shown",mini.stored()==="Commands:1,Commands:2"&&mini.shown()===mini.stored(),mini.stored()+" | "+mini.shown())
mini=miniPage()
mini.server.hang.set("search.set_favorite",1)
mini.star(1)
await mini.server.settle()
mini.star(1)
await mini.server.passTime()
mini.server.held.forEach((release)=>release())
await mini.server.settle()
check("mini: a late star never wins over a newer click on the same star",mini.stored()===""&&mini.shown()==="",mini.stored()+" | "+mini.shown())
let settings=settingsPage()
settings.server.hang.set("terminal.set_run_behaviour",1)
settings.pick("setCmdRunConfirm","always")
await settings.server.settle()
settings.pick("setRunDestination","new");settings.pick("setCmdRunConfirm","never")
await settings.server.passTime();await settings.server.passTime()
check("settings: a hanging save does not block later ones forever",settings.server.run.run_destination==="new"&&settings.server.run.command_run_confirm==="never",JSON.stringify(settings.server.run))
settings.server.held.forEach((release)=>release())
await settings.server.settle();await settings.server.passTime()
check("settings: a late save never wins over a newer change of the same setting",settings.server.run.command_run_confirm==="never"&&settings.ids.setCmdRunConfirm.value==="never"&&settings.sandbox.termApplied.slice(-1)[0].command_run_confirm==="never",settings.server.run.command_run_confirm+" "+settings.ids.setCmdRunConfirm.value)
settings=settingsPage()
settings.server.hang.set("terminal.set_run_behaviour",1)
settings.pick("setTermPasteConfirm",false)
await settings.server.settle()
settings.pick("setRunDestination","new")
await settings.server.passTime()
settings.server.held.forEach((release)=>release())
await settings.server.settle()
check("settings: a late save of another setting is kept and shown",settings.server.run.confirm_multiline_paste===false&&settings.ids.setTermPasteConfirm.checked===false&&settings.server.run.run_destination==="new"&&settings.ids.setRunDestination.value==="new",JSON.stringify(settings.server.run))
settings=settingsPage()
settings.pick("setCmdRunConfirm","always")
settings.pick("setCmdRunConfirm","never")
settings.pick("setCmdRunConfirm","always")
settings.pick("setCmdRunConfirm","risky")
await settings.server.settle()
check("settings: quick changes of one setting store the last one",settings.server.run.command_run_confirm==="risky"&&settings.server.run.snippet_run_confirm==="risky"&&settings.ids.setCmdRunConfirm.value==="risky",settings.server.run.command_run_confirm)
settings=settingsPage()
settings.pick("setCmdRunConfirm","always")
settings.pick("setRunDestination","new")
await settings.server.settle()
check("settings: two different settings changed quickly are both stored and shown",settings.server.run.command_run_confirm==="always"&&settings.server.run.run_destination==="new"&&settings.ids.setRunDestination.value==="new",JSON.stringify(settings.server.run))
settings=settingsPage()
settings.server.run.command_click_action="ask"
settings.pick("setTermPasteConfirm",false)
await settings.server.settle()
check("settings: a change writes only its own setting, so one changed elsewhere is kept",settings.server.run.command_click_action==="ask"&&settings.server.run.confirm_multiline_paste===false&&settings.ids.setCmdClickAction.value==="ask",settings.server.run.command_click_action)
for(const broken of ["refused","lost answer"]){
settings=settingsPage()
settings.server.fail.set("terminal.set_run_behaviour",broken)
settings.pick("setCmdClickAction","run");settings.pick("setTermConpty",true)
await settings.server.settle()
check("settings: the form and the terminal have what is stored when the call is "+broken,settings.ids.setCmdClickAction.value===settings.server.run.command_click_action&&settings.ids.setTermConpty.checked===settings.server.run.use_conpty&&(settings.sandbox.termApplied.slice(-1)[0]||{command_click_action:"copy"}).command_click_action===settings.server.run.command_click_action,settings.ids.setCmdClickAction.value+" | "+settings.server.run.command_click_action)
}
settings=settingsPage()
settings.server.fail.set("terminal.set_run_behaviour","refused");settings.server.fail.set("terminal.get_settings","refused")
settings.pick("setCmdClickAction","run")
await settings.server.settle()
check("settings: the form goes back to the last known values when nothing answers",settings.ids.setCmdClickAction.value==="copy",settings.ids.setCmdClickAction.value)
check("files: LF only and no dashes",[COMMANDS,MINI.slice(MINI.indexOf("let miniFavoriteQueue"),MINI.indexOf("function miniCmdMeta(")),fs.readFileSync(__filename,"utf8")].every((text)=>!text.includes("\r")&&!/[\u2013\u2014]/.test(text)))
console.log("favorites: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL: "+(error&&error.stack));process.exit(1)})
