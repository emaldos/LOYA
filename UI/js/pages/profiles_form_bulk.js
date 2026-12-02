const PF_BULK_MAX_BYTES=5*1024*1024
const PF_BULK_SOURCES=[["manual","Manual"],["list_import","List import"],["osint","OSINT"]]
function pfBulkEsc(value){return LoyaProfileValues.escape(value)}
function pfBulkItemValue(item){return item&&typeof item==="object"?(item.value!==undefined?item.value:item.normalized):item}
function pfBulkItemInput(item){return item&&typeof item==="object"?(item.input!==undefined?item.input:item.raw!==undefined?item.raw:item.text!==undefined?item.text:item.value):item}
function pfBulkRowsFromServer(type,result,existing){
const keys=new Set((existing||[]).map((entry)=>LoyaProfileValues.dedupeKey(type,entry&&typeof entry==="object"?entry.value:entry)))
const rows=[],warnings=new Map((result.warnings||[]).map((item)=>[String(item&&item.value),String(item&&item.warning||"")]))
const lineOf=(item)=>item&&typeof item==="object"&&item.line?Number(item.line):0
;(result.valid||[]).forEach((item)=>{const value=pfBulkItemValue(item),key=LoyaProfileValues.dedupeKey(type,value);if(keys.has(key)){rows.push({line:lineOf(item),input:String(pfBulkItemInput(item)),value,kind:"duplicate",reason:"field"});return}keys.add(key);rows.push({line:lineOf(item),input:String(pfBulkItemInput(item)),value,kind:"new",warning:(item&&item.warning)||warnings.get(String(value))||""})})
;(result.duplicates||[]).forEach((item)=>rows.push({line:lineOf(item),input:String(pfBulkItemInput(item)),value:pfBulkItemValue(item),kind:"duplicate",reason:(item&&item.reason)||"input"}))
;(result.invalid||[]).forEach((item)=>rows.push({line:lineOf(item),input:String(pfBulkItemInput(item)),kind:"invalid",error:String((item&&(item.error||item.reason||item.message))||"Not valid")}))
if(rows.every((row)=>row.line))rows.sort((a,b)=>a.line-b.line)
else rows.forEach((row,index)=>{row.line=index+1})
return rows
}
function pfBulkRowsFromClient(result){return result.valid.map((item)=>({line:item.line,input:item.input,value:item.value,kind:"new",warning:item.warning})).concat(result.duplicates.map((item)=>({line:item.line,input:item.input,value:item.value,kind:"duplicate",reason:item.reason})),result.invalid.map((item)=>({line:item.line,input:item.input,kind:"invalid",error:item.error}))).sort((a,b)=>a.line-b.line)}
function pfBulkReadBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const text=String(reader.result||"");resolve(text.slice(text.indexOf(",")+1))};reader.onerror=()=>reject(new Error("Could not read the file"));reader.readAsDataURL(file)})}
function pfBulkReadText(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||""));reader.onerror=()=>reject(new Error("Could not read the file"));reader.readAsText(file)})}
function profilesBulkOpen(spec,existing,options){
const settings=options||{},type=spec.type||"list",field=spec.field||spec
const lowerDefault=["domain_list","hostname_list"].indexOf(type)>=0
const state={tab:settings.file?"file":"paste",rows:[],filter:"all",page:0,lowercase:lowerDefault,source:settings.file?"list_import":"manual",busy:false,fileName:"",fileText:"",staged:"",csv:false,token:0}
const body=document.createElement("div")
body.className="pf-bulk"
body.innerHTML='<div class="pf-segment pf-bulk-tabs" role="tablist" aria-label="How to add"><button type="button" role="tab" data-tab="paste">Paste text</button><button type="button" role="tab" data-tab="file">Import file</button></div><div class="pf-bulk-paste" role="tabpanel"><textarea class="pf-textarea is-mono rows-10 pf-bulk-text" spellcheck="false" aria-label="Values to add" placeholder="'+(type==="list"?"One value per line.":"One value per line. Commas and semicolons also split.")+'"></textarea></div><div class="pf-bulk-file is-hidden" role="tabpanel"><div class="pf-list-drop pf-bulk-drop"><i class="icon icon-flow-file-in"></i><span>Drop a .txt, .lst or .csv file here (up to 5 MB). A CSV uses its first column.</span><button type="button" class="pf-button pf-bulk-choose">Choose file</button><input type="file" class="pf-hidden-file" accept=".txt,.lst,.list,.csv" tabindex="-1" aria-hidden="true"></div><p class="pf-bulk-file-name"></p></div><div class="pf-bulk-options"><label class="pf-switch"><input type="checkbox" class="pf-bulk-lower"><span class="pf-switch-track" aria-hidden="true"></span><span>Lowercase</span></label><label class="pf-switch is-locked"><input type="checkbox" checked disabled><span class="pf-switch-track" aria-hidden="true"></span><span>Skip duplicates</span></label><label class="pf-bulk-source"><span>Source</span><select class="pf-select pf-bulk-source-select">'+PF_BULK_SOURCES.map((item)=>'<option value="'+item[0]+'">'+item[1]+'</option>').join("")+'</select></label></div><div class="pf-bulk-preview"><div class="pf-bulk-counters" role="group" aria-label="Filter the preview"></div><p class="pf-bulk-progress" aria-live="polite"></p><div class="pf-table-wrap"><table class="pf-table pf-bulk-table"><thead><tr><th class="pf-col-num">#</th><th>Value</th><th>Result</th><th class="pf-col-act"></th></tr></thead><tbody></tbody></table></div><div class="pf-bulk-pager"></div></div>'
const text=body.querySelector(".pf-bulk-text"),fileInput=body.querySelector(".pf-hidden-file")
text.value=settings.text||""
body.querySelector(".pf-bulk-lower").checked=state.lowercase
body.querySelector(".pf-bulk-source-select").value=state.source
const card=LoyaProfileCard.open({title:"Add to "+(spec.label||"list"),subtitle:spec.title||"",icon:"add",size:"lg",className:"pf-bulk-card",body,initialFocus:state.tab==="paste"?".pf-bulk-text":".pf-bulk-choose",actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"add",label:"Add values",kind:"primary",disabled:true}],onAction:(id)=>{if(id==="add")confirm()},beforeClose:(reason)=>reason==="action"||reason==="api"||!state.rows.length||(typeof appConfirm!=="function"?true:appConfirm("Close without adding the values?",{okLabel:"Close"}))})
let pager=null,timer=0
const counts=()=>{const out={all:state.rows.length,new:0,duplicate:0,invalid:0};state.rows.forEach((row)=>{out[row.kind]++});return out}
function renderTabs(){body.querySelectorAll("[data-tab]").forEach((button)=>{const on=button.dataset.tab===state.tab;button.setAttribute("aria-selected",String(on));button.classList.toggle("is-on",on)});body.querySelector(".pf-bulk-paste").classList.toggle("is-hidden",state.tab!=="paste");body.querySelector(".pf-bulk-file").classList.toggle("is-hidden",state.tab!=="file")}
function renderPreview(){
const total=counts()
body.querySelector(".pf-bulk-counters").innerHTML=[["all","All"],["new","New"],["duplicate","Duplicate"],["invalid","Invalid"]].map((item)=>'<button type="button" class="pf-chip'+(state.filter===item[0]?" is-on":"")+(item[0]==="invalid"&&total.invalid?" is-bad":"")+'" data-filter="'+item[0]+'" aria-pressed="'+(state.filter===item[0])+'">'+item[1]+' '+LoyaProfileValues.formatCount(total[item[0]])+'</button>').join("")
const shown=state.rows.filter((row)=>state.filter==="all"||row.kind===state.filter)
const slice=LoyaPager.slice(shown,state.page,50)
state.page=slice.page
body.querySelector(".pf-bulk-table tbody").innerHTML=slice.rows.length?slice.rows.map((row)=>{const index=state.rows.indexOf(row);return '<tr class="pf-bulk-row is-'+row.kind+'" data-row="'+index+'"><td class="pf-col-num">'+row.line+'</td><td class="pf-bulk-value">'+pfBulkEsc(row.kind==="invalid"?row.input:row.value)+'</td><td class="pf-bulk-result">'+(row.kind==="new"?(row.warning?'<span class="pf-bulk-warn">new, '+pfBulkEsc(row.warning)+'</span>':"new"):row.kind==="duplicate"?'<span class="pf-tag">duplicate</span>'+(row.reason==="field"?" already in the field":" repeated"):'<span class="pf-bulk-error">'+pfBulkEsc(row.error)+'</span>')+'</td><td class="pf-col-act">'+(row.kind==="invalid"?'<button type="button" class="pf-icon-button" data-fix="'+index+'" aria-label="Fix this value"><i class="icon icon-edit"></i></button>':"")+'</td></tr>'}).join(""):'<tr><td colspan="4" class="pf-bulk-empty">'+(state.rows.length?"Nothing in this filter":"The preview shows here")+'</td></tr>'
const pagerBox=body.querySelector(".pf-bulk-pager")
pagerBox.classList.toggle("is-hidden",shown.length<=50)
if(shown.length>50){if(!pager)pager=LoyaPager.create(pagerBox,{onPage:(page)=>{state.page=page;renderPreview()}});pager.update({page:slice.page,pages:slice.pages,label:LoyaProfileValues.plural(shown.length,"row")})}
const skipped=total.duplicate+total.invalid
card.setStatus(state.rows.length?LoyaProfileValues.plural(total.new,"value")+" will be added"+(skipped?", "+LoyaProfileValues.formatCount(skipped)+" skipped":""):"")
card.setAction("add",{label:total.new?"Add "+LoyaProfileValues.plural(total.new,"value"):"Add values",disabled:!total.new||state.busy})
}
function progress(message){body.querySelector(".pf-bulk-progress").textContent=message||""}
function parseClient(value,csv){
const token=++state.token
const lines=value.split(/\r\n|\r|\n/).length
if(lines>2000)progress("Checking 0 of "+LoyaProfileValues.formatCount(lines)+" lines...")
return LoyaProfileValues.parseBulkAsync(type,value,existing,field,{csv,lowercase:state.lowercase},(done,all)=>{if(token===state.token)progress("Checking "+LoyaProfileValues.formatCount(done)+" of "+LoyaProfileValues.formatCount(all)+"...")}).then((result)=>{if(token!==state.token)return;state.rows=pfBulkRowsFromClient(result);state.page=0;progress("");renderPreview()})
}
function parseServer(value,staged){
const token=++state.token
progress("Checking...")
const sent=state.lowercase&&value?value.toLowerCase():value
return bridgeCall("profiles.parse_list",[type,sent||"",staged||""]).then((result)=>{if(token!==state.token)return;state.rows=pfBulkRowsFromServer(type,result||{},existing);state.page=0;progress("");renderPreview()})
}
function parse(){
state.busy=false
if(state.tab==="paste"){
const value=text.value
if(!value.trim()){state.rows=[];progress("");renderPreview();return}
const useServer=typeof bridgeCall==="function"&&typeof window!=="undefined"&&window.pywebview&&window.pywebview.api&&window.pywebview.api.profiles
;(useServer?parseServer(value,""):Promise.reject(new Error("bridge missing"))).catch(()=>parseClient(value,false))
return
}
if(state.staged)parseServer("",state.staged).catch(()=>{if(state.fileText)parseClient(state.fileText,state.csv);else progress("Could not check the file")})
else if(state.fileText)parseClient(state.fileText,state.csv)
}
function loadFile(file){
if(!file)return
state.tab="file"
renderTabs()
if(file.size>PF_BULK_MAX_BYTES){progress("The file is larger than 5 MB");return}
state.fileName=file.name
state.csv=/\.csv$/i.test(file.name)
state.staged=""
state.fileText=""
body.querySelector(".pf-bulk-file-name").textContent=file.name+", "+LoyaProfileValues.formatCount(file.size)+" bytes"
state.source="list_import"
body.querySelector(".pf-bulk-source-select").value=state.source
progress("Reading the file...")
const viaBridge=typeof bridgeCall==="function"&&window.pywebview&&window.pywebview.api&&window.pywebview.api.importExport
const staged=viaBridge?pfBulkReadBase64(file).then((b64)=>bridgeCall("importExport.stage_upload",[file.name,b64])).then((upload)=>{state.staged=upload&&upload.path?upload.path:""}).catch(()=>{state.staged=""}):Promise.resolve()
staged.then(()=>state.staged?null:pfBulkReadText(file).then((content)=>{state.fileText=content})).then(parse).catch((error)=>progress(error&&error.message?error.message:"Could not read the file"))
}
function confirm(){
const values=state.rows.filter((row)=>row.kind==="new").map((row)=>row.value)
if(!values.length)return
if(typeof settings.onAdd==="function")settings.onAdd(values,state.source)
card.close("action")
}
function fix(index){
const row=state.rows[index],cell=body.querySelector('[data-row="'+index+'"] .pf-bulk-value')
if(!row||!cell)return
cell.innerHTML='<input type="text" class="pf-input is-mono pf-bulk-fix" spellcheck="false" aria-label="Fixed value">'
const input=cell.querySelector("input")
input.value=row.input
input.focus()
input.select()
input.addEventListener("keydown",(event)=>{
if(event.key==="Escape"){event.preventDefault();event.stopPropagation();renderPreview();return}
if(event.key!=="Enter")return
event.preventDefault()
const result=LoyaProfileValues.normalize(type,state.lowercase?input.value.toLowerCase():input.value,field)
row.input=input.value
if(!result.ok){row.error=result.error;renderPreview();return}
const key=LoyaProfileValues.dedupeKey(type,result.value)
const taken=(existing||[]).some((entry)=>LoyaProfileValues.dedupeKey(type,entry.value)===key)||state.rows.some((other)=>other!==row&&other.kind==="new"&&LoyaProfileValues.dedupeKey(type,other.value)===key)
Object.assign(row,{value:result.value,kind:taken?"duplicate":"new",reason:"input",warning:result.warning,error:""})
renderPreview()
})
}
body.addEventListener("click",(event)=>{
const tab=event.target.closest("[data-tab]")
if(tab){state.tab=tab.dataset.tab;renderTabs();if(state.tab==="paste")text.focus();return}
const chip=event.target.closest("[data-filter]")
if(chip){state.filter=chip.dataset.filter;state.page=0;renderPreview();return}
const fixButton=event.target.closest("[data-fix]")
if(fixButton){fix(Number(fixButton.dataset.fix));return}
if(event.target.closest(".pf-bulk-choose"))fileInput.click()
})
fileInput.addEventListener("change",()=>{const file=fileInput.files&&fileInput.files[0];fileInput.value="";loadFile(file)})
text.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(parse,350)})
text.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)){event.preventDefault();confirm()}})
body.querySelector(".pf-bulk-lower").addEventListener("change",(event)=>{state.lowercase=event.target.checked;parse()})
body.querySelector(".pf-bulk-source-select").addEventListener("change",(event)=>{state.source=event.target.value})
const drop=body.querySelector(".pf-bulk-drop")
const hasFiles=(event)=>typeof loyaDropHasFiles==="function"?loyaDropHasFiles(event):!!(event.dataTransfer&&Array.prototype.indexOf.call(event.dataTransfer.types||[],"Files")>=0)
body.addEventListener("dragover",(event)=>{if(hasFiles(event)){event.preventDefault();drop.classList.add("is-drop")}})
body.addEventListener("dragleave",(event)=>{if(!body.contains(event.relatedTarget))drop.classList.remove("is-drop")})
body.addEventListener("drop",(event)=>{if(!hasFiles(event))return;event.preventDefault();drop.classList.remove("is-drop");const files=typeof loyaDroppedFiles==="function"?loyaDroppedFiles(event):Promise.resolve(Array.from(event.dataTransfer.files||[]));files.then((list)=>{if(list&&list[0])loadFile(list[0])}).catch(()=>{})})
card.root.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)&&!event.target.closest(".pf-bulk-text")){event.preventDefault();confirm()}})
renderTabs()
renderPreview()
if(settings.file)loadFile(settings.file)
else if(text.value.trim())parse()
return card
}
function profilesListCardOpen(spec,entries,options){
const settings=options||{},type=spec.type||"list"
let list=(entries||[]).slice()
const state={query:"",source:"all",sort:"az",page:0,size:50,selected:new Set()}
const body=document.createElement("div")
body.className="pf-listcard"
body.innerHTML='<div class="pf-listcard-tools"><div class="pf-search"><i class="icon icon-search"></i><input type="text" class="pf-listcard-search" aria-label="Search values" placeholder="Search values..." spellcheck="false" autocomplete="off"></div><select class="pf-select pf-listcard-sort" aria-label="Sort"><option value="az">A to Z</option><option value="newest">Newest</option><option value="source">Source</option></select></div><div class="pf-listcard-sources" role="group" aria-label="Filter by source"></div><div class="pf-table-wrap"><table class="pf-table pf-listcard-table"><thead><tr><th class="pf-col-check"><input type="checkbox" class="pf-listcard-all" aria-label="Select all on this page"></th><th>Value</th><th>Source</th><th class="pf-col-act"></th></tr></thead><tbody></tbody></table></div><div class="pf-listcard-pager"></div>'
const card=LoyaProfileCard.open({title:spec.label||"Values",subtitle:spec.title||"",icon:"list",size:"lg",className:"pf-listcard-card",body,initialFocus:".pf-listcard-search",actions:[{id:"copy",label:"Copy all",icon:"copy",kind:"ghost"},{id:"remove",label:"Remove selected",icon:"trash",kind:"danger",disabled:true,hidden:!!settings.readOnly},{id:"cancel",label:"Close",kind:"primary"}],onAction:(id)=>{if(id==="copy")LoyaProfileValues.copyValue(list.map((entry)=>entry.value).join("\n"));if(id==="remove")removeSelected()}})
let pager=null
const sourceKey=(entry)=>LoyaProfileValues.sourceInfo(entry).label
function visible(){
const query=state.query.trim().toLowerCase()
const rows=list.filter((entry)=>(state.source==="all"||sourceKey(entry)===state.source)&&(!query||String(entry.value).toLowerCase().indexOf(query)>=0))
if(state.sort==="az")rows.sort((a,b)=>String(a.value).localeCompare(String(b.value),undefined,{numeric:true}))
if(state.sort==="newest")rows.sort((a,b)=>String(b.added_at||"").localeCompare(String(a.added_at||"")))
if(state.sort==="source")rows.sort((a,b)=>sourceKey(a).localeCompare(sourceKey(b))||String(a.value).localeCompare(String(b.value)))
return rows
}
function render(){
const sources={}
list.forEach((entry)=>{const key=sourceKey(entry);sources[key]=(sources[key]||0)+1})
body.querySelector(".pf-listcard-sources").innerHTML=[["all","All",list.length]].concat(Object.keys(sources).sort().map((key)=>[key,key,sources[key]])).map((item)=>'<button type="button" class="pf-chip'+(state.source===item[0]?" is-on":"")+'" data-source="'+pfBulkEsc(item[0])+'" aria-pressed="'+(state.source===item[0])+'">'+pfBulkEsc(item[1])+' '+LoyaProfileValues.formatCount(item[2])+'</button>').join("")
const rows=visible(),slice=LoyaPager.slice(rows,state.page,state.size)
state.page=slice.page
body.querySelector("tbody").innerHTML=slice.rows.length?slice.rows.map((entry)=>'<tr data-id="'+pfBulkEsc(entry.id)+'"><td class="pf-col-check"><input type="checkbox" aria-label="Select '+pfBulkEsc(entry.value)+'"'+(state.selected.has(entry.id)?" checked":"")+(settings.readOnly?" disabled":"")+'></td><td class="pf-listcard-value">'+pfBulkEsc(entry.masked?"Hidden value":entry.value)+'</td><td>'+LoyaProfileValues.sourceBadgeHtml(entry)+'</td><td class="pf-col-act">'+(settings.readOnly?"":'<button type="button" class="pf-icon-button is-danger" data-remove aria-label="Remove"><i class="icon icon-trash"></i></button>')+'</td></tr>').join(""):'<tr><td colspan="4" class="pf-bulk-empty">No values match</td></tr>'
const all=body.querySelector(".pf-listcard-all")
all.checked=slice.rows.length>0&&slice.rows.every((entry)=>state.selected.has(entry.id))
all.disabled=!!settings.readOnly
const pagerBox=body.querySelector(".pf-listcard-pager")
pagerBox.classList.toggle("is-hidden",rows.length<=state.size)
if(rows.length>state.size){if(!pager)pager=LoyaPager.create(pagerBox,{onPage:(page)=>{state.page=page;render()}});pager.update({page:slice.page,pages:slice.pages,label:LoyaProfileValues.plural(rows.length,"value")})}
card.setStatus(LoyaProfileValues.plural(list.length,"value")+(state.selected.size?", "+LoyaProfileValues.formatCount(state.selected.size)+" selected":""))
card.setAction("remove",{disabled:!state.selected.size,label:state.selected.size?"Remove "+LoyaProfileValues.formatCount(state.selected.size):"Remove selected"})
}
function commit(next){list=next;state.selected=new Set(Array.from(state.selected).filter((id)=>list.some((entry)=>entry.id===id)));if(typeof settings.onChange==="function")settings.onChange(list.slice());render()}
function removeSelected(){if(!state.selected.size)return;commit(list.filter((entry)=>!state.selected.has(entry.id)))}
body.querySelector(".pf-listcard-search").addEventListener("input",(event)=>{state.query=event.target.value;state.page=0;render()})
body.querySelector(".pf-listcard-sort").addEventListener("change",(event)=>{state.sort=event.target.value;render()})
body.addEventListener("click",(event)=>{
const chip=event.target.closest("[data-source]")
if(chip){state.source=chip.dataset.source;state.page=0;render();return}
const row=event.target.closest("tr[data-id]")
if(!row)return
const entry=list.find((item)=>item.id===row.dataset.id)
if(event.target.closest("[data-remove]")){commit(list.filter((item)=>item.id!==row.dataset.id));return}
const badge=event.target.closest("[data-src]")
if(badge&&entry)LoyaProfileValues.sourcePopover(badge,entry,{onRemove:settings.readOnly?null:()=>commit(list.filter((item)=>item.id!==entry.id))})
})
body.addEventListener("change",(event)=>{
if(event.target.classList.contains("pf-listcard-all")){const rows=LoyaPager.slice(visible(),state.page,state.size).rows;rows.forEach((entry)=>{if(event.target.checked)state.selected.add(entry.id);else state.selected.delete(entry.id)});render();return}
const row=event.target.closest("tr[data-id]")
if(!row)return
if(event.target.checked)state.selected.add(row.dataset.id)
else state.selected.delete(row.dataset.id)
render()
})
render()
return card
}
