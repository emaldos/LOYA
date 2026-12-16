const INTEL_HARDENING_KEY="loya.intel.hardening"
const INTEL_PACK_PAGE=500
let intelState={mounting:null,ready:false,tab:"cve",tabs:{},views:{},packs:{},shared:{},user:{favourites:{},sites:[]},userLoading:null,checked:null,searchTimer:null,observer:null,editingSite:""}
function intelE(value){return IntelCore.esc(value)}
function intelToast(message,type){if(typeof showToast==="function")showToast(message,type)}
function intelErr(error,fallback){return error&&error.message?String(error.message):fallback}
function intelPage(){return document.querySelector(".intel-page")}
function intelPanel(tabId){const page=intelPage();return page?page.querySelector('[data-intel-panel="'+tabId+'"]'):null}
function intelTabInfo(tabId){return IntelCore.TABS.find((tab)=>tab.id===tabId)||null}
function intelTabState(tabId){
if(!intelState.tabs[tabId]){const info=intelTabInfo(tabId);intelState.tabs[tabId]={view:info&&info.views?info.views[0]:"",built:false}}
return intelState.tabs[tabId]
}
function intelViewState(viewId){
if(!intelState.views[viewId])intelState.views[viewId]={query:"",chip:null,selects:{},toggles:{},filtered:[],shown:0,playbook:""}
return intelState.views[viewId]
}
function intelChecked(){
if(intelState.checked)return intelState.checked
let saved=[]
if(typeof LoyaPrefs!=="undefined")saved=LoyaPrefs.get(INTEL_HARDENING_KEY,[])
else try{saved=JSON.parse(localStorage.getItem(INTEL_HARDENING_KEY)||"[]")}catch(error){saved=[]}
intelState.checked=new Set(Array.isArray(saved)?saved.filter((entry)=>typeof entry==="string").slice(0,2000):[])
return intelState.checked
}
function intelSaveChecked(){if(typeof LoyaPrefs!=="undefined"){LoyaPrefs.set(INTEL_HARDENING_KEY,Array.from(intelChecked()));return}try{localStorage.setItem(INTEL_HARDENING_KEY,JSON.stringify(Array.from(intelChecked())))}catch(error){return}}
function intelContext(){
return {favourites:new Set((intelState.user.favourites&&intelState.user.favourites.resources)||[]),terminal:typeof termStageCommand==="function",commands:typeof bridgeCall==="function",checked:intelChecked()}
}
function intelCopy(text,done){
if(!navigator.clipboard){intelToast("Clipboard is not available","error");return}
navigator.clipboard.writeText(String(text)).then(()=>intelToast(done||"Copied")).catch(()=>intelToast("Could not copy","error"))
}
function intelOpenLink(url){
const safe=IntelCore.safeUrl(url)
if(!safe){intelToast("Only http and https links can be opened","error");return Promise.resolve(false)}
const asked=typeof appConfirm==="function"?appConfirm("Open this link in your browser?",{bodyHtml:'<div class="intel-confirm-url">'+intelE(safe)+"</div>",okLabel:"Open"}):Promise.resolve(true)
return Promise.resolve(asked).then((agreed)=>{
if(!agreed)return false
return bridgeCall("notes.open_url",[safe]).then(()=>true).catch((error)=>{intelToast(intelErr(error,"Could not open the link"),"error");return false})
})
}
function intelSendToTerminal(text){
if(typeof termStageCommand!=="function"){intelToast("The terminal is not available here","error");return}
Promise.resolve(termStageCommand(String(text))).catch((error)=>intelToast(intelErr(error,"Could not reach the terminal"),"error"))
}
function intelAddCommand(viewId,item,field){
const draft=IntelCore.commandDraft(viewId,item,field)
if(!draft){intelToast("This row has no command to save","error");return}
bridgeCall("commands.create",draft).then(()=>intelToast("Added to your commands: "+draft[0])).catch((error)=>intelToast(intelErr(error,"Could not add the command"),"error"))
}
function intelLoadUser(){
if(intelState.userLoading)return intelState.userLoading
intelState.userLoading=bridgeCall("knowledge.user").then((user)=>{intelState.user={favourites:(user&&user.favourites)||{},sites:(user&&Array.isArray(user.sites))?user.sites:[]}}).catch(()=>{intelState.user={favourites:{},sites:[]}})
return intelState.userLoading
}
function intelTakeUser(user){
intelState.user={favourites:(user&&user.favourites)||{},sites:(user&&Array.isArray(user.sites))?user.sites:[]}
}
function intelFetchPack(name){
const items=[]
function next(offset){
return bridgeCall("knowledge.pack",[{pack:name,offset,limit:INTEL_PACK_PAGE}]).then((reply)=>{
const got=(reply&&Array.isArray(reply.items))?reply.items:[]
got.forEach((item)=>items.push(item))
const total=reply&&typeof reply.total==="number"?reply.total:items.length
if(!got.length||items.length>=total)return {items,reviewed:(reply&&reply.reviewed)||"",title:(reply&&reply.title)||""}
return next(items.length)
})
}
return next(0)
}
function intelLoadPack(name){
if(intelState.packs[name])return intelState.packs[name].promise
const entry={items:null,error:"",reviewed:"",promise:null}
intelState.packs[name]=entry
const wanted=name==="resources"?intelLoadUser():Promise.resolve()
entry.promise=wanted.then(()=>intelFetchPack(name)).then((loaded)=>{entry.items=loaded.items;entry.reviewed=loaded.reviewed}).catch((error)=>{entry.items=null;entry.error=intelErr(error,"missing")}).then(()=>entry)
return entry.promise
}
function intelItems(viewId){
const view=IntelCore.VIEWS[viewId]
const entry=intelState.packs[view.pack]
if(!entry||!entry.items)return []
if(view.prepare&&!entry.prepared){entry.items.forEach(view.prepare);entry.prepared=true}
if(viewId==="resources")return intelState.user.sites.map(IntelCore.ownSiteItem).concat(entry.items)
return entry.items
}
function intelChipValues(viewId){
const view=IntelCore.VIEWS[viewId]
return view.chip?IntelCore.distinct(intelItems(viewId),view.chip.field):[]
}
function intelChipValue(viewId){
const view=IntelCore.VIEWS[viewId]
if(!view.chip)return ""
const state=intelViewState(viewId)
const values=intelChipValues(viewId).map((entry)=>entry.value)
let value=view.chip.shared?intelState.shared[view.chip.shared]:state.chip
if(value===""&&view.chip.all)return ""
if(values.indexOf(value)<0)value=view.chip.all?"":(values[0]||"")
return value
}
function intelFilter(viewId){
const view=IntelCore.VIEWS[viewId]
const state=intelViewState(viewId)
const equals=Object.assign({},state.selects)
if(view.chip)equals[view.chip.field]=intelChipValue(viewId)
const tests=(view.toggles||[]).filter((toggle)=>state.toggles[toggle.id]).map((toggle)=>toggle.test)
return {query:state.query,equals,tests}
}
function intelSelectOptions(viewId,select){
const view=IntelCore.VIEWS[viewId]
let items=intelItems(viewId)
if(select.scoped&&view.chip){const chip=intelChipValue(viewId);if(chip)items=IntelCore.filterItems(items,{equals:{[view.chip.field]:chip}})}
let values=IntelCore.distinct(items,select.field)
if(select.sorted)values=values.slice().sort((left,right)=>left.value.localeCompare(right.value))
if(select.order)values=values.slice().sort((left,right)=>select.order.indexOf(left.value)-select.order.indexOf(right.value))
return values
}
function intelControlsHtml(tabId){
const info=intelTabInfo(tabId)
const viewId=intelTabState(tabId).view
const view=IntelCore.VIEWS[viewId]
const state=intelViewState(viewId)
const subtabs=info.views.length>1?`<div class="intel-subtabs" role="tablist" aria-label="${intelE(info.label)} views">${info.views.map((id)=>`<button type="button" class="intel-subtab${id===viewId?" active":""}" role="tab" aria-selected="${id===viewId?"true":"false"}" data-intel-view="${id}">${intelE(IntelCore.VIEWS[id].label)}</button>`).join("")}</div>`:""
const chipValue=intelChipValue(viewId)
const chips=view.chip?`<div class="intel-switch${view.chip.compact?" intel-switch-compact":""}" role="group" aria-label="Filter">${view.chip.all?`<button type="button" class="intel-switch-btn${chipValue===""?" active":""}" aria-pressed="${chipValue===""?"true":"false"}" data-intel-chip="">All</button>`:""}${intelChipValues(viewId).map((entry)=>`<button type="button" class="intel-switch-btn${entry.value===chipValue?" active":""}" aria-pressed="${entry.value===chipValue?"true":"false"}" data-intel-chip="${intelE(entry.value)}">${intelE(IntelCore.labelOf(entry.value))}${view.chip.compact?"":`<span class="intel-count">${entry.count}</span>`}</button>`).join("")}</div>`:""
const selects=(view.selects||[]).map((select)=>`<select class="set-select intel-select" data-intel-select="${intelE(select.field)}" aria-label="${intelE(select.label)}"><option value="">${intelE(select.label)}</option>${intelSelectOptions(viewId,select).map((entry)=>`<option value="${intelE(entry.value)}"${state.selects[select.field]===entry.value?" selected":""}>${intelE(IntelCore.labelOf(entry.value))} (${entry.count})</option>`).join("")}</select>`).join("")
const toggles=(view.toggles||[]).map((toggle)=>`<button type="button" class="intel-toggle${state.toggles[toggle.id]?" active":""}" aria-pressed="${state.toggles[toggle.id]?"true":"false"}" data-intel-toggle="${intelE(toggle.id)}">${toggle.id==="favourites"?'<i class="icon icon-star"></i>':""}<span>${intelE(toggle.label)}</span></button>`).join("")
const extra=viewId==="resources"?'<button type="button" class="set-btn intel-add-site" data-intel-act="addsite"><i class="icon icon-add"></i><span>Add your own site</span></button>':viewId==="os_hardening"?'<button type="button" class="set-btn" data-intel-act="resetchecks">Clear ticks</button>':""
return `${subtabs||chips?`<div class="intel-bar-row">${subtabs}${chips}</div>`:""}<div class="intel-bar-row"><label class="intel-search"><i class="icon icon-search"></i><input type="search" class="intel-search-input" data-intel-search value="${intelE(state.query)}" placeholder="${intelE(view.placeholder)}" aria-label="${intelE(view.placeholder)}" autocomplete="off" spellcheck="false"></label>${selects}${toggles}<span class="intel-spacer"></span><span class="intel-count-label" data-intel-count aria-live="polite"></span>${extra}</div>${viewId==="resources"?intelSiteFormHtml():""}`
}
function intelSiteFormHtml(){
return '<form class="intel-site-form hidden" data-intel-site-form novalidate><input type="hidden" name="id"><label class="intel-field"><span>Name</span><input type="text" class="set-input" name="name" maxlength="120" autocomplete="off" spellcheck="false" required></label><label class="intel-field intel-field-wide"><span>Address</span><input type="text" class="set-input" name="url" maxlength="2000" placeholder="https://" autocomplete="off" spellcheck="false" required></label><label class="intel-field"><span>Category</span><input type="text" class="set-input" name="category" maxlength="60" autocomplete="off"></label><label class="intel-field"><span>Tags, comma separated</span><input type="text" class="set-input" name="tags" maxlength="400" autocomplete="off"></label><label class="intel-field intel-field-full"><span>Description</span><input type="text" class="set-input" name="description" maxlength="500" autocomplete="off"></label><div class="intel-site-actions"><span class="intel-form-error" data-intel-site-error role="alert"></span><button type="button" class="set-btn" data-intel-act="cancelsite">Cancel</button><button type="submit" class="set-btn primary">Save site</button></div></form>'
}
function intelEmptyHtml(icon,title,text){return `<div class="intel-empty"><i class="icon icon-${icon}"></i><div class="intel-empty-title">${intelE(title)}</div><div class="intel-empty-text">${intelE(text)}</div></div>`}
function intelBuildTab(tabId){
const panel=intelPanel(tabId)
const info=intelTabInfo(tabId)
if(!panel||!info||!info.views)return
const tabState=intelTabState(tabId)
if(!tabState.built){
panel.innerHTML='<div class="intel-bar glass-panel" data-intel-bar></div><div class="intel-list glass-panel" data-intel-list></div>'
tabState.built=true
}
panel.querySelector("[data-intel-bar]").innerHTML=intelControlsHtml(tabId)
intelRenderList(tabId)
}
function intelShowView(tabId){
const viewId=intelTabState(tabId).view
const view=IntelCore.VIEWS[viewId]
intelBuildTab(tabId)
const entry=intelState.packs[view.pack]
if(entry&&(entry.items||entry.error))return Promise.resolve()
return intelLoadPack(view.pack).then(()=>{if(intelTabState(tabId).view===viewId)intelBuildTab(tabId)})
}
function intelRenderList(tabId){
const panel=intelPanel(tabId)
if(!panel)return
const viewId=intelTabState(tabId).view
const view=IntelCore.VIEWS[viewId]
const state=intelViewState(viewId)
const list=panel.querySelector("[data-intel-list]")
const count=panel.querySelector("[data-intel-count]")
const entry=intelState.packs[view.pack]
list.className="intel-list glass-panel"
list.setAttribute("aria-label",view.label)
if(!entry||(!entry.items&&!entry.error)){list.innerHTML=intelEmptyHtml("refresh","Loading "+view.label.toLowerCase(),"Reading the knowledge pack from this computer.");if(count)count.textContent="";return}
if(!entry.items){list.innerHTML=intelEmptyHtml("database","Not installed yet","The “"+view.label+"” knowledge pack is not in this build yet. Nothing is fetched from the network; it will show up here once the pack is installed.");if(count)count.textContent="";return}
const context=intelContext()
state.filtered=IntelCore.filterItems(intelItems(viewId),intelFilter(viewId),context)
if(count)count.textContent=IntelCore.countLabel(state.filtered.length,intelItems(viewId).length,view.noun)+(view.progress?" · "+state.filtered.filter((item)=>context.checked.has(item.id)).length+" done":"")+(entry.reviewed?" · reviewed "+entry.reviewed:"")
if(view.layout==="playbook"){intelRenderPlaybooks(list,state,context);return}
if(!state.filtered.length){list.innerHTML=intelEmptyHtml("search","Nothing matches","Try fewer words or clear a filter.");return}
state.shown=Math.min(IntelCore.PAGE_SIZE,state.filtered.length)
const head=view.columns?`<div class="intel-row intel-row-${view.layout} intel-row-head" aria-hidden="true">${view.columns.map((column)=>`<div class="intel-cell">${intelE(column)}</div>`).join("")}</div>`:""
list.innerHTML=`${head}<div class="intel-scroll" data-intel-scroll tabindex="0" role="region" aria-label="${intelE(view.label)}"><div class="intel-body intel-layout-${view.layout}" data-intel-body>${IntelCore.rowsHtml(viewId,state.filtered,0,state.shown,context)}</div>${state.shown<state.filtered.length?intelMoreHtml(state):""}</div>`
intelWatchMore(tabId)
}
function intelMoreHtml(state){return `<div class="intel-more" data-intel-more><button type="button" class="set-btn" data-intel-act="more">Show more (${state.filtered.length-state.shown} left)</button></div>`}
function intelShowMore(tabId){
const panel=intelPanel(tabId)
const viewId=intelTabState(tabId).view
const state=intelViewState(viewId)
const body=panel?panel.querySelector("[data-intel-body]"):null
if(!body||state.shown>=state.filtered.length)return
const next=Math.min(state.shown+IntelCore.PAGE_SIZE,state.filtered.length)
body.insertAdjacentHTML("beforeend",IntelCore.rowsHtml(viewId,state.filtered,state.shown,next,intelContext()))
state.shown=next
const more=panel.querySelector("[data-intel-more]")
if(more){
if(state.shown>=state.filtered.length)more.remove()
else more.outerHTML=intelMoreHtml(state)
}
intelWatchMore(tabId)
}
function intelWatchMore(tabId){
if(intelState.observer){intelState.observer.disconnect();intelState.observer=null}
const panel=intelPanel(tabId)
const more=panel?panel.querySelector("[data-intel-more]"):null
if(!more||typeof IntersectionObserver==="undefined")return
intelState.observer=new IntersectionObserver((entries)=>{if(entries.some((entry)=>entry.isIntersecting))intelShowMore(tabId)},{root:panel.querySelector("[data-intel-scroll]"),rootMargin:"600px 0px"})
intelState.observer.observe(more)
}
function intelRenderPlaybooks(list,state,context){
list.classList.add("intel-list-split")
if(!state.filtered.length){list.innerHTML=intelEmptyHtml("search","Nothing matches","Try fewer words.");return}
if(!state.filtered.some((playbook)=>playbook.id===state.playbook))state.playbook=state.filtered[0].id
const playbook=state.filtered.find((entry)=>entry.id===state.playbook)
list.innerHTML=`<div class="intel-master" role="listbox" aria-label="Playbooks">${IntelCore.playbookListHtml(state.filtered,state.playbook)}</div><div class="intel-detail" tabindex="0">${IntelCore.playbookHtml(playbook,context)}</div>`
if(typeof intelPlaybookChecklistButton==="function")intelPlaybookChecklistButton(list)
}
function intelShowTab(tabId,focusTab){
const page=intelPage()
const info=intelTabInfo(tabId)
if(!page||!info)return Promise.resolve()
intelState.tab=tabId
page.querySelectorAll(".intel-tab").forEach((button)=>{
const active=button.dataset.intelTab===tabId
button.classList.toggle("active",active)
button.setAttribute("aria-selected",active?"true":"false")
button.tabIndex=active?0:-1
if(active&&focusTab)button.focus()
if(active&&typeof button.scrollIntoView==="function")button.scrollIntoView({block:"nearest",inline:"nearest"})
})
page.querySelectorAll(".intel-panel").forEach((panel)=>panel.classList.toggle("hidden",panel.dataset.intelPanel!==tabId))
if(tabId!=="cve"&&typeof cveCardDismiss==="function")cveCardDismiss()
if(tabId==="utilities"){
const panel=intelPanel(tabId)
if(typeof IntelUtilities!=="undefined"&&IntelUtilities&&typeof IntelUtilities.mount==="function")IntelUtilities.mount(panel)
else if(!panel.firstChild)panel.innerHTML='<div class="intel-list glass-panel">'+intelEmptyHtml("hash","Utilities are not available","The offline tools did not load in this build.")+"</div>"
return Promise.resolve()
}
if(info.views)return intelShowView(tabId)
return Promise.resolve()
}
function intelShowCve(){if(intelState.ready&&intelState.tab!=="cve")intelShowTab("cve")}
function intelOpen(tabId,options){
const wanted=options||{}
const go=typeof goToPage==="function"?Promise.resolve(goToPage("cve")):Promise.resolve()
return go.then(()=>{
if(!intelState.ready||!intelTabInfo(tabId))return null
const info=intelTabInfo(tabId)
if(info.views){
const viewId=wanted.view&&info.views.indexOf(wanted.view)>=0?wanted.view:intelTabState(tabId).view
intelTabState(tabId).view=viewId
const view=IntelCore.VIEWS[viewId]
const state=intelViewState(viewId)
if(typeof wanted.query==="string")state.query=wanted.query.slice(0,200)
if(typeof wanted.chip==="string"&&view.chip){if(view.chip.shared)intelState.shared[view.chip.shared]=wanted.chip;else state.chip=wanted.chip}
}
return intelShowTab(tabId)
})
}
function intelRowItem(tabId,element){
const state=intelViewState(intelTabState(tabId).view)
const index=parseInt(element.dataset.intelRow,10)
return Number.isInteger(index)?state.filtered[index]||null:null
}
function intelSiteForm(){const page=intelPage();return page?page.querySelector("[data-intel-site-form]"):null}
function intelOpenSiteForm(item){
const form=intelSiteForm()
if(!form)return
form.reset()
form.elements.id.value=item?item.id:""
if(item){form.elements.name.value=item.name;form.elements.url.value=item.url;form.elements.category.value=item.ownCategory||"";form.elements.tags.value=(item.ownTags||[]).join(", ");form.elements.description.value=item.description||""}
form.querySelector("[data-intel-site-error]").textContent=""
form.classList.remove("hidden")
form.elements.name.focus()
}
function intelCloseSiteForm(){const form=intelSiteForm();if(form){form.reset();form.classList.add("hidden")}}
function intelSubmitSite(form){
const draft=IntelCore.siteDraft({id:form.elements.id.value,name:form.elements.name.value,url:form.elements.url.value,category:form.elements.category.value,tags:form.elements.tags.value,description:form.elements.description.value})
const errorBox=form.querySelector("[data-intel-site-error]")
if(draft.error){errorBox.textContent=draft.error;return}
bridgeCall("knowledge.site_save",[draft.site]).then((user)=>{
intelTakeUser(user)
intelCloseSiteForm()
intelToast("Site saved")
intelBuildTab("resources")
}).catch((error)=>{errorBox.textContent=intelErr(error,"The site could not be saved.")})
}
function intelDeleteSite(item){
const asked=typeof appConfirm==="function"?appConfirm("Delete “"+item.name+"” from your sites?",{okLabel:"Delete",danger:true}):Promise.resolve(true)
Promise.resolve(asked).then((agreed)=>{
if(!agreed)return null
return bridgeCall("knowledge.site_delete",[{id:item.id}]).then((user)=>{intelTakeUser(user);intelToast("Site deleted");intelBuildTab("resources")})
}).catch((error)=>intelToast(intelErr(error,"The site could not be deleted"),"error"))
}
function intelToggleFavourite(tabId,item,button){
const on=!intelContext().favourites.has(item.id)
bridgeCall("knowledge.favourite",[{pack:"resources",id:item.id,on}]).then((user)=>{
intelTakeUser(user)
if(intelViewState("resources").toggles.favourites){intelRenderList(tabId);return}
button.classList.toggle("active",on)
button.setAttribute("aria-pressed",on?"true":"false")
button.title=on?"Remove from favourites":"Add to favourites"
button.setAttribute("aria-label",button.title)
const icon=button.querySelector(".icon")
if(icon)icon.className="icon icon-"+(on?"star-filled":"star")
}).catch((error)=>intelToast(intelErr(error,"Favourites could not be saved"),"error"))
}
function intelAct(tabId,element){
const name=element.dataset.intelAct
if(name==="more"){intelShowMore(tabId);return}
if(name==="addsite"){intelOpenSiteForm(null);return}
if(name==="cancelsite"){intelCloseSiteForm();return}
if(name==="resetchecks"){
const state=intelViewState("os_hardening")
state.filtered.forEach((item)=>intelChecked().delete(item.id))
intelSaveChecked()
intelRenderList(tabId)
return
}
if(name==="copyplaybook"){
const state=intelViewState("playbooks")
const playbook=state.filtered.find((entry)=>entry.id===state.playbook)
if(playbook)intelCopy(IntelCore.playbookText(playbook),"Playbook copied")
return
}
if(name==="playbookchecklist"){
const state=intelViewState("playbooks")
if(typeof intelPlaybookChecklistUse==="function")intelPlaybookChecklistUse(state.filtered.find((entry)=>entry.id===state.playbook))
return
}
const item=element.dataset.intelRow!==undefined?intelRowItem(tabId,element):null
const field=element.dataset.intelField||""
const value=element.dataset.intelValue!==undefined?element.dataset.intelValue:(item&&field?item[field]:"")
if(name==="copy"){if(value!==""&&value!==undefined&&value!==null)intelCopy(value);return}
if(name==="open"){intelOpenLink(value);return}
if(name==="terminal"){intelSendToTerminal(value);return}
if(!item)return
if(name==="addcmd")intelAddCommand(intelTabState(tabId).view,item,field)
else if(name==="favourite")intelToggleFavourite(tabId,item,element)
else if(name==="editsite")intelOpenSiteForm(item)
else if(name==="deletesite")intelDeleteSite(item)
}
function intelOnClick(event){
const tab=event.target.closest(".intel-tab[data-intel-tab]")
if(tab){intelShowTab(tab.dataset.intelTab);return}
const tabId=intelState.tab
if(tabId==="cve"||tabId==="utilities")return
const viewButton=event.target.closest("[data-intel-view]")
if(viewButton){intelTabState(tabId).view=viewButton.dataset.intelView;intelShowView(tabId).then(()=>{const active=intelPanel(tabId).querySelector(".intel-subtab.active");if(active)active.focus()});return}
const viewId=intelTabState(tabId).view
const view=IntelCore.VIEWS[viewId]
const state=intelViewState(viewId)
const chip=event.target.closest("[data-intel-chip]")
if(chip&&view.chip){
if(view.chip.shared)intelState.shared[view.chip.shared]=chip.dataset.intelChip
else state.chip=chip.dataset.intelChip
;(view.selects||[]).forEach((select)=>{if(select.scoped)delete state.selects[select.field]})
const value=chip.dataset.intelChip
intelBuildTab(tabId)
const again=Array.from(intelPanel(tabId).querySelectorAll("[data-intel-chip]")).find((button)=>button.dataset.intelChip===value)
if(again)again.focus()
return
}
const toggle=event.target.closest("[data-intel-toggle]")
if(toggle){
state.toggles[toggle.dataset.intelToggle]=!state.toggles[toggle.dataset.intelToggle]
toggle.classList.toggle("active",!!state.toggles[toggle.dataset.intelToggle])
toggle.setAttribute("aria-pressed",state.toggles[toggle.dataset.intelToggle]?"true":"false")
intelRenderList(tabId)
return
}
const playbook=event.target.closest("[data-intel-playbook]")
if(playbook){
state.playbook=playbook.dataset.intelPlaybook
intelRenderList(tabId)
const active=intelPanel(tabId).querySelector(".intel-master-item.active")
if(active)active.focus()
return
}
const act=event.target.closest("[data-intel-act]")
if(act)intelAct(tabId,act)
}
function intelOnChange(event){
const tabId=intelState.tab
if(tabId==="cve"||tabId==="utilities")return
const viewId=intelTabState(tabId).view
const state=intelViewState(viewId)
const select=event.target.closest("[data-intel-select]")
if(select){
if(select.value)state.selects[select.dataset.intelSelect]=select.value
else delete state.selects[select.dataset.intelSelect]
intelRenderList(tabId)
return
}
const check=event.target.closest("[data-intel-check]")
if(check){
const item=state.filtered[parseInt(check.dataset.intelCheck,10)]
if(!item)return
if(check.checked)intelChecked().add(item.id)
else intelChecked().delete(item.id)
intelSaveChecked()
const row=check.closest(".intel-row-check")
if(row)row.classList.toggle("done",check.checked)
const count=intelPanel(tabId).querySelector("[data-intel-count]")
if(count)count.textContent=count.textContent.replace(/\d+ done/,state.filtered.filter((entry)=>intelChecked().has(entry.id)).length+" done")
}
}
function intelOnInput(event){
const search=event.target.closest("[data-intel-search]")
if(!search)return
const tabId=intelState.tab
const state=intelViewState(intelTabState(tabId).view)
state.query=search.value.slice(0,200)
if(intelState.searchTimer)clearTimeout(intelState.searchTimer)
intelState.searchTimer=setTimeout(()=>intelRenderList(tabId),110)
}
function intelMoveFocus(buttons,current,key){
const index=buttons.indexOf(current)
if(index<0)return null
if(key==="Home")return buttons[0]
if(key==="End")return buttons[buttons.length-1]
const forward=key==="ArrowRight"||key==="ArrowDown"
return buttons[(index+(forward?1:buttons.length-1))%buttons.length]
}
function intelOnKeydown(event){
const keys=["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End"]
const target=event.target
if(target.classList&&target.classList.contains("intel-tab")&&keys.indexOf(event.key)>=0&&event.key!=="ArrowUp"&&event.key!=="ArrowDown"){
const next=intelMoveFocus(Array.from(intelPage().querySelectorAll(".intel-tab")),target,event.key)
if(next){event.preventDefault();intelShowTab(next.dataset.intelTab,true)}
return
}
if(target.classList&&(target.classList.contains("intel-subtab")||target.classList.contains("intel-switch-btn"))&&(event.key==="ArrowLeft"||event.key==="ArrowRight"||event.key==="Home"||event.key==="End")){
const next=intelMoveFocus(Array.from(target.parentElement.children),target,event.key)
if(next){event.preventDefault();next.focus()}
return
}
if(target.classList&&target.classList.contains("intel-master-item")&&(event.key==="ArrowUp"||event.key==="ArrowDown"||event.key==="Home"||event.key==="End")){
const next=intelMoveFocus(Array.from(target.parentElement.children),target,event.key)
if(next){event.preventDefault();next.click()}
return
}
if(event.key==="Escape"&&target.matches&&target.matches("[data-intel-search]")&&target.value){
event.preventDefault()
target.value=""
target.dispatchEvent(new Event("input",{bubbles:true}))
return
}
if(event.key==="/"&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!(target.matches&&target.matches("input,textarea,select,[contenteditable]"))){
const panel=intelPanel(intelState.tab)
const search=panel?panel.querySelector("[data-intel-search]"):null
if(search){event.preventDefault();search.focus();search.select()}
}
}
function intelOnSubmit(event){
const form=event.target.closest("[data-intel-site-form]")
if(!form)return
event.preventDefault()
intelSubmitSite(form)
}
function intelMountHub(){
if(intelState.mounting)return intelState.mounting
intelState.mounting=fetch("../pages/intel.html").then((response)=>response.text()).then((html)=>{
const section=document.querySelector('.page[data-page="cve"]')
if(!section||html.indexOf("intel-page")<0)return null
section.innerHTML=html
const page=intelPage()
page.addEventListener("click",intelOnClick)
page.addEventListener("change",intelOnChange)
page.addEventListener("input",intelOnInput)
page.addEventListener("keydown",intelOnKeydown)
page.addEventListener("submit",intelOnSubmit)
intelState.ready=true
return intelPanel("cve")
}).catch(()=>null)
return intelState.mounting
}
