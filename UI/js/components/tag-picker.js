(function(root){
const tags=root.LoyaTags||(typeof require==="function"?require("./tag-chips.js").LoyaTags:null)
if(!tags)return
const CATALOG_TTL=8000
const SUGGEST_MAX=8
const catalogState={at:0,promise:null}
function catalog(force){
if(!force&&catalogState.promise&&Date.now()-catalogState.at<CATALOG_TTL)return catalogState.promise
if(typeof bridgeCall!=="function")return Promise.resolve([])
catalogState.at=Date.now()
catalogState.promise=bridgeCall("tags.catalog").then((rows)=>Array.isArray(rows)?rows:[]).catch(()=>[])
return catalogState.promise
}
function forgetCatalog(){catalogState.at=0;catalogState.promise=null}
function suggestions(rows,query,taken,kind){
const needle=tags.keyOf(query)
const have=new Set((taken||[]).map((tag)=>tags.keyOf(tag)))
return (rows||[]).filter((row)=>row&&row.tag&&!have.has(tags.keyOf(row.tag))&&(!needle||tags.keyOf(row.tag).indexOf(needle)>=0)).sort((first,second)=>{
const firstStarts=tags.keyOf(first.tag).indexOf(needle)===0?0:1
const secondStarts=tags.keyOf(second.tag).indexOf(needle)===0?0:1
const firstKind=kind&&first.counts?Number(first.counts[kind]||0):0
const secondKind=kind&&second.counts?Number(second.counts[kind]||0):0
return firstStarts-secondStarts||secondKind-firstKind||Number(second.total||0)-Number(first.total||0)||String(first.tag).localeCompare(String(second.tag))
}).slice(0,SUGGEST_MAX).map((row)=>row.tag)
}
function filterOptions(rows,kind,selected){
const picked=new Set((selected||[]).map((tag)=>tags.keyOf(tag)))
return (rows||[]).filter((row)=>row&&row.tag&&(picked.has(tags.keyOf(row.tag))||!kind||Number((row.counts||{})[kind]||0)>0)).map((row)=>({tag:row.tag,count:kind?Number((row.counts||{})[kind]||0):Number(row.total||0)})).sort((first,second)=>second.count-first.count||first.tag.localeCompare(second.tag))
}
function filterLabel(filter){
const list=tags.split(filter&&filter.tags)
if(!list.length)return "Tags"
return list.length===1?"#"+list[0]:"#"+list[0]+" +"+(list.length-1)+(filter.match==="all"?" (all)":"")
}
function editorChipsHtml(list){
return list.map((tag)=>'<span class="tg-chip tg-chip-edit" data-tg-tag="'+tags.escapeHtml(tag)+'"><span class="tg-chip-dot" aria-hidden="true"></span><span class="tg-chip-text">'+tags.escapeHtml(tag)+'</span><button type="button" class="tg-chip-remove" data-tg-remove="'+tags.escapeHtml(tag)+'" aria-label="Remove tag '+tags.escapeHtml(tag)+'"><i class="icon icon-close"></i></button></span>').join("")
}
function editor(container,kind,ref,onChange,options){
const opts=options||{}
if(!container)return null
let current=tags.split(opts.tags||[])
let busy=false
let active=-1
let shown=[]
container.innerHTML='<div class="tg-editor" role="group" aria-label="Tags"><div class="tg-editor-row"><span class="tg-editor-chips"></span><input type="text" class="tg-editor-input" maxlength="'+tags.LABEL_MAX+'" placeholder="'+tags.escapeHtml(opts.placeholder||"Add a tag")+'" aria-label="Add a tag" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="false" aria-autocomplete="list"></div><div class="tg-suggest hidden" role="listbox"></div><div class="tg-editor-status" aria-live="polite"></div></div>'
const box=container.querySelector(".tg-editor")
const chipsEl=box.querySelector(".tg-editor-chips")
const input=box.querySelector(".tg-editor-input")
const suggest=box.querySelector(".tg-suggest")
const status=box.querySelector(".tg-editor-status")
function render(){chipsEl.innerHTML=editorChipsHtml(current);tags.paint(chipsEl)}
function setStatus(text,isError){status.textContent=text||"";status.classList.toggle("tg-error",!!isError)}
function closeSuggest(){suggest.classList.add("hidden");suggest.innerHTML="";input.setAttribute("aria-expanded","false");active=-1;shown=[]}
function showSuggest(){
catalog().then((rows)=>{
if(document.activeElement!==input){closeSuggest();return}
shown=suggestions(rows,input.value,current,kind)
if(!shown.length){closeSuggest();return}
suggest.innerHTML=shown.map((tag,index)=>'<button type="button" class="tg-suggest-item'+(index===active?" active":"")+'" role="option" data-tg-pick="'+tags.escapeHtml(tag)+'" aria-selected="'+(index===active?"true":"false")+'">'+tags.chipHtml(tag,{open:false})+"</button>").join("")
tags.paint(suggest)
suggest.classList.remove("hidden")
input.setAttribute("aria-expanded","true")
})
}
function save(next){
if(busy)return Promise.resolve(current)
const list=tags.split(next)
if(opts.save===false||!ref){current=list;render();if(typeof onChange==="function")onChange(current.slice());return Promise.resolve(current)}
busy=true
setStatus("Saving...")
return bridgeCall("tags.set",[kind,ref,list]).then((result)=>{
current=tags.split(result&&result.tags||list)
render()
setStatus("")
forgetCatalog()
tags.changed({kind,ref,tags:current.slice()})
if(typeof onChange==="function")onChange(current.slice())
return current
}).catch((error)=>{setStatus(error&&error.message?error.message:"The tags could not be saved.",true);return current}).then((value)=>{busy=false;return value})
}
function add(text){
const parts=tags.split(text)
if(!parts.length)return Promise.resolve(current)
input.value=""
closeSuggest()
return save(current.concat(parts))
}
function remove(tag){return save(current.filter((item)=>tags.keyOf(item)!==tags.keyOf(tag)))}
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"||event.key===","||(event.key==="Tab"&&input.value.trim())){
event.preventDefault()
if(active>=0&&shown[active])add(shown[active])
else add(input.value)
return
}
if(event.key==="Backspace"&&!input.value&&current.length){event.preventDefault();remove(current[current.length-1]);return}
if(event.key==="ArrowDown"||event.key==="ArrowUp"){
if(!shown.length)return
event.preventDefault()
active=(active+(event.key==="ArrowDown"?1:-1)+shown.length)%shown.length
showSuggest()
return
}
if(event.key==="Escape"&&!suggest.classList.contains("hidden")){event.preventDefault();event.stopPropagation();closeSuggest()}
})
input.addEventListener("input",()=>{active=-1;showSuggest()})
input.addEventListener("focus",showSuggest)
input.addEventListener("blur",()=>setTimeout(closeSuggest,150))
suggest.addEventListener("mousedown",(event)=>{const pick=event.target.closest("[data-tg-pick]");if(pick){event.preventDefault();add(pick.getAttribute("data-tg-pick"))}})
chipsEl.addEventListener("click",(event)=>{const button=event.target.closest("[data-tg-remove]");if(button){event.preventDefault();event.stopPropagation();remove(button.getAttribute("data-tg-remove"))}})
render()
if(!opts.tags&&ref&&typeof bridgeCall==="function"){
bridgeCall("tags.of",[kind,[ref]]).then((map)=>{current=tags.split(map&&map[String(ref)]||[]);render()}).catch(()=>{})
}
return {element:box,get:()=>current.slice(),set:(list)=>{current=tags.split(list);render()},save,focus:()=>input.focus()}
}
function filterBar(container,kind,onChange,options){
const opts=options||{}
if(!container)return null
let filter={tags:tags.split(opts.tags||[]),match:opts.match==="all"?"all":"any"}
let open=false
let query=""
const wrap=document.createElement("span")
wrap.className="tg-filter"
wrap.innerHTML='<button type="button" class="tg-filter-btn" aria-haspopup="dialog" aria-expanded="false" title="Filter by tag"><i class="icon tg-icon-hash" aria-hidden="true"></i><span class="tg-filter-label">Tags</span></button><div class="tg-filter-panel hidden" role="dialog" aria-label="Filter by tag"><div class="tg-filter-head"><input type="text" class="tg-filter-search" placeholder="Find a tag" aria-label="Find a tag" autocomplete="off" spellcheck="false"><span class="tg-filter-match" role="radiogroup" aria-label="Match"><button type="button" role="radio" data-tg-match="any">Any</button><button type="button" role="radio" data-tg-match="all">All</button></span></div><div class="tg-filter-list" role="group" aria-label="Tags"></div><div class="tg-filter-foot"><button type="button" class="tg-filter-clear">Clear</button><button type="button" class="tg-filter-done">Done</button></div></div>'
container.appendChild(wrap)
const button=wrap.querySelector(".tg-filter-btn")
const panel=wrap.querySelector(".tg-filter-panel")
const list=wrap.querySelector(".tg-filter-list")
const search=wrap.querySelector(".tg-filter-search")
function syncButton(){
const count=filter.tags.length
wrap.classList.toggle("tg-filter-on",count>0)
wrap.querySelector(".tg-filter-label").textContent=filterLabel(filter)
button.setAttribute("aria-pressed",count?"true":"false")
wrap.querySelectorAll("[data-tg-match]").forEach((item)=>{const on=item.getAttribute("data-tg-match")===filter.match;item.classList.toggle("active",on);item.setAttribute("aria-checked",on?"true":"false")})
}
function emit(){syncButton();if(typeof onChange==="function")onChange({tags:filter.tags.slice(),match:filter.match})}
function renderList(){
catalog().then((rows)=>{
const needle=tags.keyOf(query)
const options=filterOptions(rows,kind,filter.tags).filter((item)=>!needle||tags.keyOf(item.tag).indexOf(needle)>=0)
const picked=new Set(filter.tags.map((tag)=>tags.keyOf(tag)))
list.innerHTML=options.length?options.map((item)=>'<label class="tg-filter-option"><input type="checkbox" data-tg-filter="'+tags.escapeHtml(item.tag)+'"'+(picked.has(tags.keyOf(item.tag))?" checked":"")+">"+tags.chipHtml(item.tag,{open:false})+'<span class="tg-filter-count">'+item.count+"</span></label>").join(""):'<div class="tg-filter-empty">'+(needle?"No tag matches.":"No tags here yet.")+"</div>"
tags.paint(list)
})
}
function setOpen(value){
open=!!value
panel.classList.toggle("hidden",!open)
button.setAttribute("aria-expanded",open?"true":"false")
if(open){forgetCatalog();renderList();setTimeout(()=>search.focus(),0);document.addEventListener("mousedown",outside,true)}
else document.removeEventListener("mousedown",outside,true)
}
function outside(event){if(!wrap.contains(event.target))setOpen(false)}
button.addEventListener("click",()=>setOpen(!open))
search.addEventListener("input",()=>{query=search.value;renderList()})
panel.addEventListener("keydown",(event)=>{if(event.key==="Escape"){event.preventDefault();event.stopPropagation();setOpen(false);button.focus()}})
list.addEventListener("change",(event)=>{
const box=event.target.closest("[data-tg-filter]")
if(!box)return
const tag=box.getAttribute("data-tg-filter")
filter.tags=box.checked?tags.split(filter.tags.concat([tag])):filter.tags.filter((item)=>tags.keyOf(item)!==tags.keyOf(tag))
emit()
})
wrap.querySelectorAll("[data-tg-match]").forEach((item)=>item.addEventListener("click",()=>{filter.match=item.getAttribute("data-tg-match")==="all"?"all":"any";emit()}))
wrap.querySelector(".tg-filter-clear").addEventListener("click",()=>{filter.tags=[];renderList();emit()})
wrap.querySelector(".tg-filter-done").addEventListener("click",()=>{setOpen(false);button.focus()})
syncButton()
return {element:wrap,get:()=>({tags:filter.tags.slice(),match:filter.match}),set:(next)=>{filter={tags:tags.split(next&&next.tags||[]),match:next&&next.match==="all"?"all":"any"};syncButton();if(open)renderList()},clear:()=>{filter.tags=[];syncButton();if(open)renderList()},refresh:()=>{forgetCatalog();if(open)renderList()},close:()=>setOpen(false)}
}
Object.assign(tags,{catalog,forgetCatalog,suggestions,filterOptions,filterLabel,editor,filterBar})
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTags:tags}
})(typeof window!=="undefined"?window:globalThis)
