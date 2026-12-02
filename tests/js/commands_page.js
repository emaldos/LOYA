const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" -> "+detail:""))}}
const HTML=read("UI","pages","commands.html")
const JS=read("UI","js","pages","commands.js")
const CSS=read("UI","css","pages","commands.css")
const PAGER_CSS=read("UI","css","pager.css")
const rule=(css,selector)=>{const line=css.split("\n").find((text)=>text.startsWith(selector+"{"));return line||""}
check("bars: the card is a data-card",/<div class="cmds-table-wrap data-card glass-panel" id="cmdsTableWrap">/.test(HTML))
check("bars: only the scroller holds the table and the empty message",/<div class="data-scroll" id="cmdsTableScroll">\n<table class="cmds-table">[\s\S]*<\/table>\n<div class="cmds-empty-msg hidden" id="cmdsEmptyMsg">[^<]*<\/div>\n<\/div>\n<div class="data-bar" id="cmdsPager"><\/div>/.test(HTML))
check("bars: the card never scrolls itself, so no row can pass behind the bar",!/overflow/.test(rule(CSS,".cmds-table-wrap"))&&!/padding/.test(rule(CSS,".cmds-table-wrap")),rule(CSS,".cmds-table-wrap"))
check("bars: the header and the footer have no see-through background of their own",!/background|backdrop-filter|position/.test(rule(CSS,".cmds-table th"))&&!CSS.includes(".cmds-footer"),rule(CSS,".cmds-table th"))
check("bars: no rounded header corner lets a row show through",!/\.cmds-table th:(first|last)-child\{border-top/.test(CSS))
check("bars: the shared bars are opaque",/--bar-solid:linear-gradient\(var\(--glass-bg\),var\(--glass-bg\)\),var\(--bg\)/.test(PAGER_CSS)&&/\.data-scroll thead th\{[^}]*position:sticky[^}]*background:var\(--bar-solid\)/.test(PAGER_CSS)&&/\.data-bar\{[^}]*background:var\(--bar-solid\)/.test(PAGER_CSS))
check("bars: the card keeps a size that does not depend on its rows",/flex:1 1 0;min-height:\d+px/.test(rule(CSS,".cmds-table-wrap"))&&/\.page\[data-page="commands"\]\.active\{display:flex;flex-direction:column\}/.test(CSS))
check("pager: the old pager is gone",!/cmdsPagePrev|cmdsPageNext|cmdsPageLabel|cmdsPageSlice|CMDS_PAGE_SIZES|cmds-page-btn|cmds-pager|cmds-per-page/.test(HTML+JS+CSS))
check("pager: built with LoyaPager",JS.includes('LoyaPager.create(document.getElementById("cmdsPager")')&&JS.includes("LoyaPager.slice(list,cmdsState.page,cmdsState.pageSize)"))
check("pager: the saved page size is still read and written",JS.includes('cmdsReadSetting("page_size"')&&JS.includes('cmdsSaveSetting("page_size",size')&&JS.includes('bridgeCall("commands.set_"+name,[value])'))
const vm=require("vm")
const timers=[]
const log=[]
const sandbox={console,
document:{addEventListener(){},getElementById:()=>null,querySelector:()=>({classList:{contains:()=>true}}),hidden:false},
setTimeout:(run)=>{timers.push(run);return timers.length},clearTimeout:(id)=>{if(id)timers[id-1]=null},
termState:{commandClickAction:"copy",snippetClickAction:"copy",commandRunConfirm:"risky",snippetRunConfirm:"always"},
termResolveClickAction:(base,event)=>event.ctrlKey?"run":event.shiftKey?"insert":base,
notesCmdTypeBadgeHtml:(type)=>"<b>"+sandbox.cmdsEscapeHtml(type)+"</b>",
archChipHtml:(row)=>row.archived?"<i>Archived</i>":"",
archMenuItem:(area,item)=>({label:item.archived?"Unarchive":"Archive",icon:"archive",fn(){}}),
showToast(){},bridgeCall:()=>Promise.resolve([])}
sandbox.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(sandbox)
vm.runInContext(read("UI","js","pages","snippets.js"),sandbox)
vm.runInContext(read("UI","js","components","terminal.js").split("\n").find((line)=>line.startsWith("function termStricterConfirm(")),sandbox)
vm.runInContext(JS,sandbox)
const EVIL='"><img src=x onerror=alert(1)>'
{
const opened=[]
sandbox.LoyaCommandForm={open:(options)=>{opened.push(options);return Promise.resolve(null)}}
vm.runInContext('cmdsState.history={last_note:"Previous title",last_category:"Recon",last_subcategory:"DNS"}',sandbox)
vm.runInContext("cmdsOpenForm(null)",sandbox)
const fresh=opened[0]||{values:{}}
check("new command: the title of the last command is not filled in",fresh.title==="New command"&&fresh.values.cmd_note_title==="",JSON.stringify(fresh.values))
check("new command: only the category defaults are kept",fresh.values.category==="Recon"&&fresh.values.sub_category==="DNS"&&!fresh.values.command&&!fresh.values.description&&!fresh.values.tags,JSON.stringify(fresh.values))
vm.runInContext("cmdsOpenForm({id:3,src:'CommandsNotes',title:'Kept',command:'id'})",sandbox)
check("edit command: the title of the command is kept",(opened[1]||{values:{}}).values.cmd_note_title==="Kept")
}
check("recently run: the profile of a run is shown",JSON.stringify(sandbox.cmdsRunWhere({profile:"web01",project:""}))===JSON.stringify({text:"web01",title:"Profile: web01"}))
check("recently run: the project is named beside the profile",sandbox.cmdsRunWhere({profile:"web01",project:"ACME"}).text==="web01 in ACME"&&sandbox.cmdsRunWhere({profile:"web01",project:"ACME"}).title==="Profile: web01, project: ACME")
check("recently run: a run without a profile says so",sandbox.cmdsRunWhere({}).text==="No profile"&&sandbox.cmdsRunWhere(null).title==="Run without a profile")
check("recently run: a long name is cut, the title keeps it whole",sandbox.cmdsRunWhere({profile:"x".repeat(40)}).text.length===28&&sandbox.cmdsRunWhere({profile:"x".repeat(40)}).title==="Profile: "+"x".repeat(40))
check("recently run: the profile column is escaped",/cmds-card-run-profile" title="\$\{cmdsEscapeHtml\(where\.title\)\}">\$\{cmdsEscapeHtml\(where\.text\)\}/.test(JS))
const EVIL_ROW={id:7,src:"Commands",title:EVIL,command_type:EVIL,noise_level:"noisy",category:EVIL,sub:EVIL,note_name:EVIL,group_name:EVIL,description:EVIL,tags:EVIL+",web",command:EVIL+" {IP}",archived:false}
const SAFE_ROW={id:8,src:"CommandsNotes",title:"Scan",command_type:"bash",noise_level:"normal",category:"Recon",sub:"Web",note_name:"Scan",group_name:"",description:"Finds ports",tags:"web,tcp",command:"nmap {IP}"}
const card=sandbox.cmdsCardHtml?sandbox.cmdsCardHtml(EVIL_ROW):""
check("table: no Tags column",!/>Tags</.test(HTML)&&!/cmds-cell-tags|cmds-tag"/.test(sandbox.cmdsRowHtml?sandbox.cmdsRowHtml(SAFE_ROW):"cmds-cell-tags"))
check("table: as many cells as headers",(sandbox.cmdsRowHtml?sandbox.cmdsRowHtml(SAFE_ROW):"").split("<td").length-1===HTML.split(/<th[ >]/).length-1)
check("table: search by tag still works",sandbox.cmdsFilterRows([SAFE_ROW,EVIL_ROW],{search:"tcp"}).length===1)
check("table: user text in a row is escaped",!!sandbox.cmdsRowHtml&&!sandbox.cmdsRowHtml(EVIL_ROW).includes("<img"))
check("card: user text is escaped",card!==""&&!card.includes("<img"))
check("card: the fields are in a grid of two columns",/class="cmds-card-grid"/.test(card)&&/\.cmds-card-grid\{[^}]*grid-template-columns:minmax\(0,1fr\) minmax\(0,1fr\)/.test(CSS))
check("card: one column when the card is narrow",/@container cmds-card \(max-width:520px\)\{\.cmds-card-grid\{grid-template-columns:minmax\(0,1fr\)\}\}/.test(CSS))
const order=["cmds-card-grid",">Command<",">Description<",">Tags<",'id="cmdsCardLinks"','id="cmdsCardRuns"','id="cmdsCardEdit"'].map((text)=>card.indexOf(text))
check("card: fields, command, description, tags and the rest come in that order",order.every((at,index)=>at>=0&&(index===0||at>order[index-1])),order.join())
check("card: every field of the old panel and the dates are there",["Shell","Noise","Category","Sub Category","Type","Linked note","Used in","Group","Size","Last run","Created","Updated"].every((label)=>card.includes("<dt>"+label+"</dt>")))
check("card: every action is there",["cmdsCardClose","cmdsCardFill","cmdsCardCopy","cmdsCardRun","cmdsCardInsert","cmdsCardFanout","cmdsCardEdit","cmdsCardRelated","cmdsCardArchive","cmdsCardDelete"].every((id)=>card.includes('id="'+id+'"')))
check("card: a standalone command has no related note button",!!sandbox.cmdsCardHtml&&!sandbox.cmdsCardHtml(SAFE_ROW).includes("cmdsCardRelated"))
check("card: a long command and a long card scroll inside",/\.cmds-card-code\{[^}]*max-height:calc\(34vh\*var\(--ui-vu\)\);overflow:auto/.test(CSS)&&/\.cmds-card-body\{[^}]*min-height:0;overflow:auto/.test(CSS))
check("card: never bigger than the page area it is centred in",/max-width:100%;max-height:100%/.test(rule(CSS,".cmds-card")))
check("menu: a long menu opened near the bottom stays on the screen",(()=>{let top=null,count=0;sandbox.openContextMenu=(items,x,y)=>{top=y;count=items.length};sandbox.window={innerHeight:800,innerWidth:1280};sandbox.cmdsOpenContextMenu(EVIL_ROW,10,790);return top!==null&&top+count*36<=800})())
check("card: the right side panel is gone",!/cmdsInfoPanel|cmdsInfoOverlay|cmdsOpenInfoPanel|cmds-panel-overlay|cmds-info-panel/.test(JS+CSS+read("UI","js","pages","dashboard.js")))
check("card: opened as a modal that closes by X, Escape or outside and gives the focus back",/openModal\(card,\{onBeforeClose:\(\)=>\{setTimeout\(\(\)=>cmdsFocusRow\(key\),0\);return true\}\}\)/.test(JS)&&JS.includes('part("cmdsCardClose").addEventListener("click",()=>closeModal())')&&JS.includes('card.setAttribute("aria-modal","true")'))
vm.runInContext("cmdsOpenCard=function(row){__log.push('card:'+row.id)};cmdsOpenForm=function(row){__log.push('form:'+row.id)}",Object.assign(sandbox,{__log:log}))
const runTimers=()=>timers.splice(0).forEach((run)=>run&&run())
sandbox.cmdsHandleRowClick(SAFE_ROW,{detail:1})
runTimers()
check("click: one click opens the card",log.join()==="card:8",log.join())
log.length=0
sandbox.cmdsHandleRowClick(SAFE_ROW,{detail:1})
sandbox.cmdsHandleRowClick(SAFE_ROW,{detail:2})
runTimers()
check("click: the second click of a double click never opens the card",log.length===0,log.join())
sandbox.document.querySelector=()=>({classList:{contains:()=>false}})
sandbox.cmdsHandleRowClick(SAFE_ROW,{detail:1})
runTimers()
check("click: nothing opens when the page was left in the meantime",log.length===0,log.join())
sandbox.document.querySelector=()=>({classList:{contains:()=>true}})
log.length=0
const keyTarget={}
let prevented=0
if(sandbox.cmdsRowKeydown)sandbox.cmdsRowKeydown(SAFE_ROW,keyTarget,{target:keyTarget,key:"Enter",preventDefault(){prevented++}})
check("keys: Enter on a row opens the card at once",log.join()==="card:8"&&prevented===1,log.join())
check("files: LF only and no dashes",[HTML,JS,CSS,fs.readFileSync(__filename,"utf8")].every((text)=>!text.includes("\r")&&!/[\u2013\u2014]/.test(text)))
const MAIN=read("UI","windows","main.html")
const APP=read("UI","js","app.js")
const SNIPPETS=read("UI","js","pages","snippets.js")
const SETTINGS=read("UI","js","pages","settings.js")
check("quick run: no nav button and no page of its own",!/data-page="snippets"/.test(MAIN)&&!MAIN.includes("pages/snippets.css")&&!fs.existsSync(path.join(ROOT,"UI","pages","snippets.html"))&&!fs.existsSync(path.join(ROOT,"UI","css","pages","snippets.css")))
check("quick run: the helpers other files use are still loaded",MAIN.includes("pages/snippets.js")&&["snipEscapeHtml","snipFavKey","snipSortRows","snipShowInNote"].every((name)=>SNIPPETS.includes("function "+name+"(")))
check("quick run: nothing in the interface names the old page",["UI/windows/main.html","UI/pages/commands.html","UI/js/components/palette.js","UI/js/components/card.js","UI/js/components/shortcuts.js"].every((file)=>!/Quick Run|Snippets page/.test(read(...file.split("/")))))
const visits=[]
const appSandbox={pagesLoaded:{},ensurePageLoaded:()=>Promise.resolve("loaded"),CustomEvent:class{constructor(type,init){this.type=type;this.detail=init.detail}},document:{querySelectorAll:()=>[],dispatchEvent:(event)=>visits.push(event.detail.page)},cmdsOpenQuickRun:()=>{visits.push("quick run state");return Promise.resolve()}}
appSandbox.LoyaElements=require("../../UI/js/components/elements.js")
vm.createContext(appSandbox)
const aliasAt=APP.indexOf("const PAGE_ALIASES"),goAt=APP.indexOf("function goToPage")
vm.runInContext((aliasAt>=0?APP.slice(aliasAt,APP.indexOf("const pagesLoaded")):"")+APP.slice(goAt,APP.indexOf("function initTitlebarVersion")),appSandbox)
const run=(text)=>vm.runInContext(text,sandbox)
run('cmdsRenderTable=function(){};cmdsState.rows=[];cmdsState.liveMap={ip:"10.0.0.5"};cmdsState.liveName="DC01";cmdsState.fillLive=true;cmdsState.favorites=["CommandsNotes:8"]')
check("fill: the row shows the command filled in",sandbox.cmdsRowHtml(SAFE_ROW).includes("nmap 10.0.0.5"))
run("cmdsState.fillLive=false")
check("fill: with the toggle off the row shows the placeholders",sandbox.cmdsRowHtml(SAFE_ROW).includes("nmap {IP}"))
run("cmdsState.fillLive=true")
check("fill: a value from the live target is escaped in the row",(()=>{run("cmdsState.liveMap={ip:'<img src=x>'}");const html=sandbox.cmdsRowHtml(SAFE_ROW);run('cmdsState.liveMap={ip:"10.0.0.5"}');return !html.includes("<img")})())
check("fill: unknown keys and shell variables stay",run('cmdsShownCommand({command:"  a {IP} {X} ${IP} "})')==="a 10.0.0.5 {X} ${IP}")
check("row: star, copy and run on every row",["cmds-fav-toggle active","cmds-copy-btn","cmds-go-btn"].every((name)=>sandbox.cmdsRowHtml(SAFE_ROW).includes(name))&&!sandbox.cmdsRowHtml(EVIL_ROW).includes("cmds-fav-toggle active"))
check("list: favorites only",run('cmdsFilterRows([{id:8,src:"CommandsNotes"},{id:8,src:"Commands"}],{favoritesOnly:true,favorites:["CommandsNotes:8"]})').map((row)=>row.src).join()==="CommandsNotes")
check("list: the Quick Run search by group works",run('cmdsFilterRows([{id:1,group_name:"Internal"},{id:2}],{search:"internal"})').length===1)
const sorted=(mode)=>run('cmdsFilterRows([{id:1,src:"a",title:"b"},{id:3,src:"a",title:"c"},{id:2,src:"a",title:"a"}],{sortMode:"'+mode+'",favorites:["a:3"]})').map((row)=>row.id).join()
check("list: the four Quick Run sorts",sorted("A -> Z")==="2,1,3"&&sorted("Z -> A")==="3,1,2"&&sorted("Newest")==="3,2,1"&&sorted("Fav First")==="3,2,1",[sorted("A -> Z"),sorted("Z -> A"),sorted("Newest"),sorted("Fav First")].join(" "))
check("list: the total says what is hidden and what fills the commands",run('[cmdsTotalLabel(3,{rows:[1,2,3],fillLive:true,liveName:"DC01"}),cmdsTotalLabel(1,{rows:[1,2,3],fillLive:true,liveName:""}),cmdsTotalLabel(3,{rows:[1,2,3],fillLive:false})]').join("|")==="Total: 3, filled for DC01|Total: 1 of 3, no live target|Total: 3")
check("menu and card: every Quick Run action is there",["Copy Command","Copy Raw Command","Copy Title","Run in Terminal","Run against targets...","Add Favorite","Remove Favorite","Open Related Note"].every((label)=>JS.includes(label))&&["cmdsCardFav","cmdsCardCopyRaw"].every((id)=>sandbox.cmdsCardHtml(SAFE_ROW).includes('id="'+id+'"')))
check("runs: the stricter of the two old confirm settings wins",run('[["never","always"],["risky","never"],["never","never"],["always","risky"],[undefined,undefined]].map((pair)=>cmdsStricterConfirm(pair[0],pair[1]))').join()==="always,risky,never,always,risky")
check("settings: one click setting and one confirm setting, saved under both old keys",!/setSnipClickAction|setSnipRunConfirm/.test(SETTINGS+read("UI","pages","settings.html"))&&SETTINGS.includes('if(field==="command_run_confirm")values.snippet_run_confirm=el.value')&&SETTINGS.includes('if(field==="command_click_action")values.snippet_click_action=el.value'))
check("refresh: an AI change to the favorites reloads the list",/"loya:ai-data-changed",\(e\)=>\{if\(e\.detail&&e\.detail\.kind==="quickrun"/.test(JS))
check("refresh: a new live target refills the list",/"loya:live-target-changed",\(\)=>\{if\(cmdsPageActive\(\)\)cmdsRefreshLive\(\)\}/.test(JS))
const saved={favorites:["Commands:1","CommandsNotes:8"],favorites_only:true}
const writes=[]
sandbox.bridgeCall=(name,args)=>{
if(name==="search.set_favorite"){writes.push([name,args]);saved.favorites=saved.favorites.filter((item)=>item!==args[0]).concat(args[1]?[args[0]]:[])}
return Promise.resolve({favorites:saved.favorites.slice(),favorites_only:saved.favorites_only})
}
const finish=()=>{
console.log("commands_page: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
Promise.resolve()
.then(()=>run('cmdsState.favorites=["CommandsNotes:8"];cmdsToggleFavorite({id:9,src:"Commands"})'))
.then(()=>check("favorites: starring keeps stars made elsewhere and the saved filter",JSON.stringify(writes)===JSON.stringify([["search.set_favorite",["Commands:9",true]]])&&run("cmdsState.favorites.join()+cmdsState.favoritesSaved")==="Commands:1,CommandsNotes:8,Commands:9true",JSON.stringify(writes)))
.then(()=>run('cmdsToggleFavorite({id:8,src:"CommandsNotes"})'))
.then(()=>check("favorites: unstarring removes only that command",run("cmdsState.favorites.join()")==="Commands:1,Commands:9"&&JSON.stringify(writes.pop()[1])==='["CommandsNotes:8",false]'))
.then(()=>run('cmdsRefresh=()=>Promise.resolve();cmdsState.fillLive=false;cmdsState.favoritesOnly=false;cmdsState.favoritesSaved=true;cmdsOpenQuickRun()'))
.then(()=>check("entry: the Quick Run state fills the commands and brings back the saved favorites filter",run("cmdsState.fillLive===true&&cmdsState.favoritesOnly===true")))
.then(()=>vm.runInContext('goToPage("snippets")',appSandbox))
.then(()=>check("entry: an old link to Quick Run opens Commands in that state",visits.join()==="commands,quick run state",visits.join()))
.then(()=>{visits.length=0;return vm.runInContext('goToPage("constructor")',appSandbox)})
.then(()=>check("entry: only known old names are redirected",visits.join()==="constructor",visits.join()))
.then(()=>{
const runs=[],records=[],fanouts=[],eaches=[]
sandbox.bridgeCall=(name,args)=>{if(name==="commands.record_run")records.push(args);return Promise.resolve(true)}
sandbox.termDispatchRun=(text,meta)=>{runs.push([text,meta]);return Promise.resolve("s1")}
sandbox.termRunEach=(items,title,meta)=>{eaches.push([items.map((item)=>item.command),meta]);return Promise.resolve({chain_id:"c1"})}
sandbox.termOpenFanoutModal=(template,meta)=>{fanouts.push([template,meta]);return Promise.resolve(null)}
sandbox.__answer={targetId:"t1",targetName:"web01",map:{ipv4:"10.0.0.7"},names:["IPv4"],each:null,secretValues:[]}
sandbox.LoyaValuePicker={resolveForRun:()=>Promise.resolve(sandbox.__answer),runItems:require("../../UI/js/components/value-picker-model.js").runItems}
const row='({id:4,src:"CommandsNotes",title:"Scan",noise_level:"normal",command:"nmap {IPv4}"})'
run("cmdsRunInTerminal("+row+")")
return new Promise((resolve)=>setImmediate(resolve)).then(()=>new Promise((resolve)=>setImmediate(resolve))).then(()=>{
check("runs: a picker run sends the resolution to the terminal",runs.length===1&&runs[0][0]==="nmap 10.0.0.7"&&runs[0][1].resolution===sandbox.__answer,JSON.stringify(runs))
check("runs: a picker run records its profile with the map",JSON.stringify(records)===JSON.stringify([[4,"CommandsNotes","nmap 10.0.0.7",{target_id:"t1",map:{ipv4:"10.0.0.7"}}]]),JSON.stringify(records))
records.length=0
sandbox.__answer={targetId:"t1",targetName:"web01",map:{ipv4:"10.0.0.5"},names:["IPv4"],each:{element:"ipv4",values:["10.0.0.5","10.0.0.6"]},secretValues:[]}
run("cmdsRunInTerminal("+row+")")
return new Promise((resolve)=>setTimeout(resolve,5))
}).then(()=>{
check("runs: each runs send the resolution to the terminal",eaches.length===1&&eaches[0][1].resolution===sandbox.__answer&&eaches[0][0].join()==="nmap 10.0.0.5,nmap 10.0.0.6",JSON.stringify(eaches))
check("runs: every value of an each run records its profile",JSON.stringify(records.map((args)=>args[3]))===JSON.stringify([{target_id:"t1",map:{ipv4:"10.0.0.5"}},{target_id:"t1",map:{ipv4:"10.0.0.6"}}]),JSON.stringify(records))
check("run against targets: the fanout records the command",JSON.stringify(run('cmdsFanoutMeta('+row+')'))===JSON.stringify({noise_level:"normal",title:"Scan",record:{id:4,src:"CommandsNotes"}})&&(JS.match(/termOpenFanoutModal\(row\.command\|\|"",cmdsFanoutMeta\(row\)\)/g)||[]).length===2)
})
})
.catch((err)=>check("the asynchronous checks finished",false,err&&err.stack))
.then(finish)
