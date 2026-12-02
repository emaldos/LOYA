const elementsTabState={rows:[],filters:{search:"",origin:"",modified:false,manual:false,unused:false},page:0,size:20,keyPattern:false,suggestions:[],dismissed:{},showAllSuggestions:false,catalog:null,catalogRequest:null,panel:null,toolbar:null,pager:null,stepTimers:{},sizeRequest:null,observer:null,refreshCount:0,loaded:false,loadError:""}
const ELEMENTS_TAB_FILTERS=[{id:"builtin",group:"origin",label:"Built-in",help:"Elements that ship with LOYA"},{id:"mine",group:"origin",label:"Mine",help:"Elements you added or set up"},{id:"found",group:"origin",label:"Found",help:"Elements seen in commands and never set up"},{id:"modified",group:"flag",label:"Modified",help:"Built-in elements whose settings differ from the default"},{id:"manual",group:"flag",label:"Manual",help:"Only elements added by hand"},{id:"unused",group:"flag",label:"Unused",help:"Only elements no command uses"}]
let elementsTabUidCounter=0
function elementsTabUid(prefix){elementsTabUidCounter+=1;return (prefix||"pfEl")+elementsTabUidCounter}
function elementsTabError(error,fallback){return error&&error.message?error.message:fallback}
function elementsTabRowByName(name){return elementsTabState.rows.find((row)=>LoyaElementsCore.sameName(row.key,name))||null}
function elementsTabFind(selector){return elementsTabState.panel?elementsTabState.panel.querySelector(selector):null}
function elementsTabCard(options){
if(typeof LoyaProfileCard==="undefined"||!LoyaProfileCard.open){showToast("Cards are not available yet","error");return null}
return LoyaProfileCard.open(Object.assign({size:"sm",closeOnBackdrop:true},options))
}
function elementsTabToolbarHtml(){
const chips=ELEMENTS_TAB_FILTERS.map((filter)=>`<button type="button" class="tgt-chip pf-el-chip" data-filter="${filter.id}" aria-pressed="false" title="${filter.help}">${filter.label}</button>`).join("")
return `<div class="tgt-search pf-el-search"><i class="icon icon-search" aria-hidden="true"></i><input type="text" class="pf-el-search-input" placeholder="Search elements..." autocomplete="off" spellcheck="false" aria-label="Search elements"><button type="button" class="tgt-search-clear" data-act="clear-search" aria-label="Clear search" hidden><i class="icon icon-close"></i></button></div><div class="tgt-chips pf-el-chips" role="group" aria-label="Filter elements">${chips}</div><div class="tgt-actions pf-el-actions"><button type="button" class="tgt-merge-btn pf-el-tools-btn" data-act="tools" aria-haspopup="menu" aria-expanded="false"><i class="icon icon-settings"></i><span>Tools</span><i class="icon icon-arrow-down tgt-caret"></i></button><button type="button" class="tgt-new-btn pf-el-add-btn" data-act="add"><i class="icon icon-add"></i><span>Add Element</span></button></div>`
}
function elementsTabPanelHtml(){
return `<div class="pf-el-adopt" data-role="adopt" role="region" aria-label="Suggestions" hidden></div><div class="data-scroll pf-el-scroll"><table class="pf-el-table"><thead><tr><th class="pf-el-c-name">Element</th><th class="pf-el-c-type">Type</th><th class="pf-el-c-selection">Selection</th><th class="pf-el-c-from">Values from</th><th class="pf-el-c-links" title="Commands and note blocks that use this element">Links</th><th class="pf-el-c-priority" title="Lower numbers are listed first in forms and pickers">Priority</th><th class="pf-el-c-origin">Origin</th><th class="pf-el-c-actions">Actions</th></tr></thead><tbody data-role="rows"></tbody></table><div class="pf-el-empty" data-role="empty" hidden></div></div><div class="data-bar pf-el-bar" data-role="pager"></div>`
}
function elementsTabInit(panelElement,toolbarElement){
if(!panelElement||!toolbarElement)return Promise.resolve(false)
elementsTabState.panel=panelElement
elementsTabState.toolbar=toolbarElement
elementsTabState.pager=null
panelElement.classList.add("pf-el-panel")
toolbarElement.classList.add("pf-el-toolbar")
toolbarElement.innerHTML=elementsTabToolbarHtml()
panelElement.innerHTML=elementsTabPanelHtml()
elementsTabBindToolbar()
elementsTabBindTable()
elementsTabObserveSize()
const sizes=bridgeCall("targets.get_page_sizes").then((sizes)=>{const size=parseInt(sizes&&sizes.elements,10);if(LoyaPager.DEFAULT_SIZES.includes(size))elementsTabState.size=size}).catch(()=>{})
const pattern=bridgeCall("targets.key_pattern").then((value)=>{elementsTabState.keyPattern=!!value}).catch(()=>{})
return Promise.all([sizes,pattern]).then(()=>elementsTabRefresh()).then(()=>true)
}
function elementsTabBindToolbar(){
const toolbar=elementsTabState.toolbar
const input=toolbar.querySelector(".pf-el-search-input")
const clear=toolbar.querySelector('[data-act="clear-search"]')
const apply=()=>{elementsTabState.filters.search=input.value;clear.hidden=!input.value;elementsTabGoToPage(0)}
input.addEventListener("input",apply)
input.addEventListener("keydown",(event)=>{if(event.key==="Escape"&&input.value){event.stopPropagation();input.value="";apply()}})
clear.addEventListener("click",()=>{input.value="";apply();input.focus()})
toolbar.addEventListener("click",(event)=>{
const chip=event.target.closest("[data-filter]")
if(chip){elementsTabToggleFilter(chip.dataset.filter);return}
const action=event.target.closest("[data-act]")
if(!action)return
if(action.dataset.act==="tools")elementsTabToggleToolsMenu(action)
else if(action.dataset.act==="add")elementsTabOpenAddCard()
})
}
function elementsTabToggleFilter(id){
const filters=elementsTabState.filters
const spec=ELEMENTS_TAB_FILTERS.find((filter)=>filter.id===id)
if(!spec)return
if(spec.group==="origin")filters.origin=filters.origin===id?"":id
else{
filters[id]=!filters[id]
if(id==="manual"&&filters.manual)filters.unused=false
if(id==="unused"&&filters.unused)filters.manual=false
}
elementsTabSyncChips()
elementsTabGoToPage(0)
}
function elementsTabSyncChips(){
const filters=elementsTabState.filters
if(!elementsTabState.toolbar)return
elementsTabState.toolbar.querySelectorAll("[data-filter]").forEach((chip)=>{
const id=chip.dataset.filter
const spec=ELEMENTS_TAB_FILTERS.find((filter)=>filter.id===id)
const on=spec.group==="origin"?filters.origin===id:!!filters[id]
chip.classList.toggle("active",on)
chip.setAttribute("aria-pressed",on?"true":"false")
})
}
function elementsTabClearFilters(){
elementsTabState.filters=LoyaElementsCore.emptyFilters()
const toolbar=elementsTabState.toolbar
if(toolbar){
const input=toolbar.querySelector(".pf-el-search-input")
if(input)input.value=""
const clear=toolbar.querySelector('[data-act="clear-search"]')
if(clear)clear.hidden=true
}
elementsTabSyncChips()
elementsTabGoToPage(0)
}
function elementsTabObserveSize(){
const panel=elementsTabState.panel
if(elementsTabState.observer)elementsTabState.observer.disconnect()
const apply=(width)=>{if(width>0)panel.setAttribute("data-pf-size",LoyaElementsCore.sizeClass(width))}
if(typeof ResizeObserver==="undefined"){apply(panel.clientWidth||1200);return}
elementsTabState.observer=new ResizeObserver((entries)=>entries.forEach((entry)=>apply(entry.contentRect.width)))
elementsTabState.observer.observe(panel)
}
function elementsTabCatalog(){
if(elementsTabState.catalog)return Promise.resolve(elementsTabState.catalog)
if(!elementsTabState.catalogRequest)elementsTabState.catalogRequest=bridgeCall("profiles.catalog").then((catalog)=>{elementsTabState.catalog=catalog||null;return elementsTabState.catalog}).catch(()=>{elementsTabState.catalogRequest=null;return null})
return elementsTabState.catalogRequest
}
function elementsTabRefresh(){
elementsTabState.refreshCount+=1
const count=elementsTabState.refreshCount
const keys=bridgeCall("targets.keys")
const suggestions=bridgeCall("targets.adopt_suggestions").catch(()=>[])
return Promise.all([keys,suggestions,elementsTabCatalog()]).then(([rows,found])=>{
if(count!==elementsTabState.refreshCount)return
elementsTabState.rows=Array.isArray(rows)?rows:[]
elementsTabState.suggestions=Array.isArray(found)?found:[]
elementsTabState.loaded=true
elementsTabState.loadError=""
elementsTabRender()
}).catch((error)=>{
if(count!==elementsTabState.refreshCount)return
elementsTabState.loadError=elementsTabError(error,"Could not load the elements")
elementsTabRender()
})
}
function elementsTabChanged(kind){
if(typeof tgtKeysChanged==="function")return new Promise((resolve)=>resolve(tgtKeysChanged(kind))).catch(()=>elementsTabRefresh())
document.dispatchEvent(new CustomEvent("loya:target-keys-changed",{detail:{kind}}))
return elementsTabRefresh()
}
function elementsTabFiltered(){return LoyaElementsCore.filterRows(elementsTabState.rows,elementsTabState.filters)}
function elementsTabEmptyHtml(icon,title,text,buttonLabel,action){
const button=buttonLabel?`<button type="button" class="tgt-new-btn" data-empty-act="${action}">${action==="add"?'<i class="icon icon-add"></i>':""}<span>${buttonLabel}</span></button>`:""
return `<i class="icon ${icon} pf-el-empty-icon" aria-hidden="true"></i><div class="pf-el-empty-title">${title}</div><div class="pf-el-empty-text">${text}</div>${button}`
}
function elementsTabRender(){
const panel=elementsTabState.panel
if(!panel)return
const body=elementsTabFind('[data-role="rows"]')
const empty=elementsTabFind('[data-role="empty"]')
const table=body.closest("table")
const list=elementsTabFiltered()
const total=elementsTabState.rows.length
const core=LoyaElementsCore
elementsTabRenderAdopt()
empty.hidden=list.length>0
table.hidden=list.length===0
if(!list.length){
if(elementsTabState.loadError)empty.innerHTML=elementsTabEmptyHtml("icon-info","Could not load the elements",core.escapeHtml(elementsTabState.loadError),"Try again","retry")
else if(!elementsTabState.loaded)empty.innerHTML=elementsTabEmptyHtml("icon-list","Loading elements...","","","")
else if(total&&core.filtersActive(elementsTabState.filters))empty.innerHTML=elementsTabEmptyHtml("icon-search","No elements match these filters","Clear the search or turn the filters off.","Clear filters","clear")
else empty.innerHTML=elementsTabEmptyHtml("icon-list","No elements yet","Elements are the {placeholders} commands use, such as {IPv4} or {URL}. They are also found automatically in your commands.","Add Element","add")
}
const view=LoyaPager.slice(list,elementsTabState.page,elementsTabState.size)
elementsTabState.page=view.page
const host=elementsTabFind('[data-role="pager"]')
if(host&&(!elementsTabState.pager||elementsTabState.pager.element!==host))elementsTabState.pager=LoyaPager.create(host,{size:elementsTabState.size,onPage:(page)=>elementsTabGoToPage(page),onSize:(size)=>elementsTabSetPageSize(size)})
if(elementsTabState.pager)elementsTabState.pager.update({page:view.page,pages:view.pages,label:total?core.countLabel(list.length,total,"element"):"",size:elementsTabState.size})
body.innerHTML=view.rows.map(elementsTabRowHtml).join("")
body.querySelectorAll('[data-role="name"]').forEach(elementsTabFitName)
}
function elementsTabFitName(input){input.style.setProperty("--pf-el-chars",String(Math.max(3,Math.min(48,input.value.length+1))))}
function elementsTabRowHtml(row){
const core=LoyaElementsCore
const name=core.escapeHtml(row.key)
const builtin=core.isBuiltin(row)
const origin=core.originOf(row)
const links=row.links|0
const from=core.valuesFrom(row,elementsTabState.catalog)
const typeText=core.escapeHtml(core.typeLabel(row))
const multi=!!row.multi
const modified=core.isModified(row)
const badges=`<span class="pf-el-badge pf-el-badge-${origin}">${core.originLabel(origin)}</span>${modified?'<span class="pf-el-badge pf-el-badge-modified">Modified</span>':""}${row.hidden?'<span class="pf-el-badge pf-el-badge-hidden"><i class="icon icon-eye-off" aria-hidden="true"></i>Hidden</span>':""}${row.manual&&builtin?'<span class="pf-el-badge pf-el-badge-manual">Manual</span>':""}`
const nameCell=`<div class="pf-el-name-cell"><span class="pf-el-brace">{</span><input type="text" class="pf-el-name-input" data-role="name" value="${name}" aria-label="Rename element {${name}}" spellcheck="false" autocomplete="off"><span class="pf-el-brace">}</span>${builtin?'<i class="icon icon-lock pf-el-lock" aria-hidden="true"></i>':""}${core.isSecret(row)?'<span class="pf-el-tag">secret</span>':""}<span class="pf-el-edit-hint">Enter to save, Esc to cancel</span></div><div class="pf-el-sub"><span>${typeText}</span><span>${core.originLabel(origin)}</span>${modified?"<span>Modified</span>":""}</div>`
const selection=`<div class="pf-el-seg" role="radiogroup" aria-label="Selection of {${name}}"><button type="button" role="radio" class="pf-el-seg-btn${multi?"":" is-on"}" aria-checked="${multi?"false":"true"}" data-act="multi" data-multi="0" tabindex="${multi?"-1":"0"}">Single</button><button type="button" role="radio" class="pf-el-seg-btn${multi?" is-on":""}" aria-checked="${multi?"true":"false"}" data-act="multi" data-multi="1" tabindex="${multi?"0":"-1"}">Multi</button></div>`
const priority=`<div class="pf-el-stepper"><button type="button" class="pf-el-step" data-act="step" data-step="-1" aria-label="Lower priority number" tabindex="-1">&minus;</button><input type="text" inputmode="numeric" class="pf-el-priority" data-role="priority" value="${row.priority|0}" aria-label="Priority of {${name}}"><button type="button" class="pf-el-step" data-act="step" data-step="1" aria-label="Higher priority number" tabindex="-1">+</button></div>`
const actions=`<div class="pf-el-row-actions"><button type="button" class="pf-el-icon-btn" data-act="edit" aria-label="Edit {${name}}"><i class="icon icon-edit"></i></button>${builtin&&modified?`<button type="button" class="pf-el-icon-btn" data-act="reset" aria-label="Reset {${name}} to default"><i class="icon icon-refresh"></i></button>`:""}${builtin?"":`<button type="button" class="pf-el-icon-btn danger" data-act="delete" aria-label="${links?`Remove {${name}}, used in ${links} place${links===1?"":"s"}`:`Remove {${name}}`}"><i class="icon icon-trash"></i></button>`}</div>`
return `<tr class="pf-el-row${row.hidden?" is-hidden-element":""}" data-row-id="${name}"><td class="pf-el-c-name">${nameCell}</td><td class="pf-el-c-type"><span class="pf-el-type">${typeText}</span></td><td class="pf-el-c-selection">${selection}</td><td class="pf-el-c-from"><button type="button" class="pf-el-from pf-el-from-${from.kind}" data-act="edit">${core.escapeHtml(from.text)}</button></td><td class="pf-el-c-links"><button type="button" class="pf-el-links${links?"":" is-zero"}" data-act="usage" aria-label="Show where {${name}} is used">${links} ${links===1?"use":"uses"}</button></td><td class="pf-el-c-priority">${priority}</td><td class="pf-el-c-origin"><div class="pf-el-badges">${badges}</div></td><td class="pf-el-c-actions">${actions}</td></tr>`
}
function elementsTabBindTable(){
const panel=elementsTabState.panel
const body=elementsTabFind('[data-role="rows"]')
const rowOf=(target)=>{const tr=target.closest("tr");return tr?elementsTabRowByName(tr.dataset.rowId):null}
body.addEventListener("click",(event)=>{
const row=rowOf(event.target)
if(!row)return
const action=event.target.closest("[data-act]")
if(!action){
if(!event.target.closest("input,button,select,textarea,label,a"))elementsTabOpenEditor(row.key)
return
}
const act=action.dataset.act
if(act==="edit")elementsTabOpenEditor(row.key)
else if(act==="usage")elementsTabOpenUsageCard(row.key)
else if(act==="delete")elementsTabRemove(row,event.shiftKey)
else if(act==="reset")elementsTabResetElement(row.key)
else if(act==="multi")elementsTabSetMulti(row,action.dataset.multi==="1")
else if(act==="step")elementsTabStepPriority(row,action.closest("tr").querySelector('[data-role="priority"]'),parseInt(action.dataset.step,10))
})
body.addEventListener("keydown",(event)=>{
const row=rowOf(event.target)
if(!row)return
const role=event.target.dataset?event.target.dataset.role:""
if(role==="name"){
if(event.key==="Enter"){event.preventDefault();event.target.blur()}
else if(event.key==="Escape"){event.preventDefault();event.stopPropagation();event.target.value=row.key;elementsTabFitName(event.target);event.target.blur()}
}else if(role==="priority"){
if(event.key==="ArrowUp"){event.preventDefault();elementsTabStepPriority(row,event.target,1)}
else if(event.key==="ArrowDown"){event.preventDefault();elementsTabStepPriority(row,event.target,-1)}
else if(event.key==="Enter"){event.preventDefault();event.target.blur()}
}else if(event.target.dataset&&event.target.dataset.act==="multi"&&(event.key==="ArrowLeft"||event.key==="ArrowRight")){
event.preventDefault()
const want=event.key==="ArrowRight"
const other=event.target.closest(".pf-el-seg").querySelector(`[data-multi="${want?"1":"0"}"]`)
if(other){other.focus();elementsTabSetMulti(row,want)}
}
})
body.addEventListener("input",(event)=>{if(event.target.dataset&&event.target.dataset.role==="name")elementsTabFitName(event.target)})
body.addEventListener("change",(event)=>{
const row=rowOf(event.target)
if(!row||!event.target.dataset)return
if(event.target.dataset.role==="name")elementsTabRename(row.key,event.target.value,event.target)
else if(event.target.dataset.role==="priority"){clearTimeout(elementsTabState.stepTimers[row.key]);elementsTabSetPriority(row.key,event.target.value,event.target,row.priority)}
})
body.addEventListener("focusin",(event)=>{if(event.target.dataset&&event.target.dataset.role==="name"){const tr=event.target.closest("tr");if(tr)tr.classList.add("is-editing")}})
body.addEventListener("focusout",(event)=>{if(event.target.dataset&&event.target.dataset.role==="name"){const tr=event.target.closest("tr");if(tr)tr.classList.remove("is-editing")}})
panel.addEventListener("click",(event)=>{
const button=event.target.closest("[data-empty-act]")
if(!button)return
const act=button.dataset.emptyAct
if(act==="add")elementsTabOpenAddCard()
else if(act==="clear")elementsTabClearFilters()
else if(act==="retry")elementsTabRefresh()
})
elementsTabFind('[data-role="adopt"]').addEventListener("click",elementsTabAdoptClick)
}
function elementsTabStepPriority(row,input,delta){
if(!input)return
const current=parseInt(input.value,10)
input.value=String(Math.max(0,Math.min(65535,(isNaN(current)?row.priority|0:current)+delta)))
clearTimeout(elementsTabState.stepTimers[row.key])
elementsTabState.stepTimers[row.key]=setTimeout(()=>{if(String(input.value)!==String(row.priority))elementsTabSetPriority(row.key,input.value,input,row.priority)},450)
}
function elementsTabGoToPage(page){
elementsTabState.page=page
elementsTabRender()
const scroller=elementsTabFind(".pf-el-scroll")
if(scroller)scroller.scrollTop=0
}
function elementsTabSetPageSize(size){
const request=elementsTabState.sizeRequest={size}
const before=elementsTabState.size
elementsTabState.size=size
elementsTabGoToPage(0)
return bridgeCall("targets.set_page_size",["elements",size]).then(()=>{
if(elementsTabState.sizeRequest!==request)return bridgeCall("targets.set_page_size",["elements",elementsTabState.sizeRequest.size])
}).catch((error)=>{
showToast(elementsTabError(error,"Could not save the setting"),"error")
if(elementsTabState.sizeRequest===request){elementsTabState.size=before;elementsTabGoToPage(0)}
})
}
function elementsTabShowKey(name){
const core=LoyaElementsCore
const matches=(row)=>core.sameName(row.key,name)
const hit=elementsTabState.rows.find(matches)
if(!hit||!elementsTabState.panel)return false
if(!elementsTabFiltered().some(matches))elementsTabClearFilters()
const page=core.pageOf(elementsTabFiltered(),matches,elementsTabState.size)
if(page<0)return false
if(page!==elementsTabState.page)elementsTabGoToPage(page)
const body=elementsTabFind('[data-role="rows"]')
const tr=Array.from(body.children).find((item)=>core.sameName(item.dataset.rowId,hit.key))
if(!tr)return false
tr.scrollIntoView({block:"nearest"})
tr.classList.add("is-found")
setTimeout(()=>tr.classList.remove("is-found"),1600)
return true
}
function elementsTabRenderAdopt(){
const host=elementsTabFind('[data-role="adopt"]')
if(!host)return
const core=LoyaElementsCore
const list=core.visibleSuggestions(elementsTabState.suggestions,elementsTabState.dismissed)
host.hidden=!list.length
if(!list.length){host.innerHTML="";return}
const shown=elementsTabState.showAllSuggestions?list:list.slice(0,2)
const items=shown.map((suggestion)=>{
const name=core.escapeHtml(suggestion.name)
const builtinName=core.escapeHtml(suggestion.builtin_name||suggestion.builtin_id)
const key=core.escapeHtml(core.suggestionKey(suggestion))
const merge=core.adoptAction(suggestion,elementsTabState.rows)==="merge"
const text=merge?`{${name}} and the built-in {${builtinName}} are both used by commands. Merge them into {${name}}: commands and notes that use {${builtinName}} are rewritten.`:`{${name}} looks like the built-in {${builtinName}}. Use {${name}} as the ${builtinName} element: profiles fill it from their fields and no command changes.`
return `<div class="pf-el-adopt-item" data-key="${key}"><i class="icon icon-info pf-el-adopt-icon" aria-hidden="true"></i><p class="pf-el-adopt-text">${text}</p><div class="pf-el-adopt-actions"><button type="button" class="pf-el-button pf-el-button-primary" data-adopt-act="${merge?"merge":"adopt"}">${merge?`Merge into {${name}}`:`Use {${name}} as ${builtinName}`}</button><button type="button" class="pf-el-button" data-adopt-act="dismiss">Not now</button></div></div>`
}).join("")
const more=list.length>2?`<button type="button" class="pf-el-link" data-adopt-act="more">${elementsTabState.showAllSuggestions?"Show fewer":"Show "+(list.length-2)+" more"}</button>`:""
host.innerHTML=items+more
}
function elementsTabAdoptClick(event){
const button=event.target.closest("[data-adopt-act]")
if(!button)return
const act=button.dataset.adoptAct
if(act==="more"){elementsTabState.showAllSuggestions=!elementsTabState.showAllSuggestions;elementsTabRenderAdopt();return}
const item=button.closest("[data-key]")
const suggestion=item&&elementsTabState.suggestions.find((entry)=>LoyaElementsCore.suggestionKey(entry)===item.dataset.key)
if(!suggestion)return
if(act==="dismiss"){elementsTabState.dismissed[LoyaElementsCore.suggestionKey(suggestion)]=true;elementsTabRenderAdopt();return}
if(act==="adopt")elementsTabAdopt(suggestion)
else if(act==="merge")elementsTabMergeSuggestion(suggestion)
}
