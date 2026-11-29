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
check("pager: the saved page size is still read and written",JS.includes('bridgeCall("commands.get_page_size")')&&JS.includes('bridgeCall("commands.set_page_size",[size])'))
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
vm.createContext(sandbox)
vm.runInContext(read("UI","js","pages","snippets.js"),sandbox)
vm.runInContext(JS,sandbox)
const EVIL='"><img src=x onerror=alert(1)>'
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
console.log("commands_page: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
