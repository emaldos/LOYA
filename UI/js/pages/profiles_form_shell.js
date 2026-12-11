const PF_SECTION_ICONS={overview:"info",company:"building",online:"globe",social_accounts:"users",locations:"map-pin",departments:"users",employees:"user",vendors:"truck",network:"network",segments:"network",hosts:"server",ports:"plug",domains:"globe",certificates:"certificate",wireless:"wifi",ot_systems:"sliders",applications:"app-window",repositories:"git-branch",cloud:"cloud",identity:"id-badge",identity_policy:"id-badge",mail_comms:"chat",data_holdings:"database",backups:"database",documents:"file",physical_systems:"door",scope:"scope",controls:"shield",findings:"bug",evidence:"clipboard-check",incidents:"warning",research:"brain",__elements:"commands",__extra:"list"}
const pfShellViews=new Map()
const pfShellViewState={hosts:new Map(),cleanups:new Map(),counts:new Map(),countToken:0}
function pfEsc(value){return LoyaProfileValues.escape(value)}
function pfShellIcon(sectionId){return PF_SECTION_ICONS[sectionId]||"list"}
function pfShellRenderLoading(){
if(!pfEd.root)return
pfShellDisposeViews()
pfEd.root.innerHTML='<header class="pf-ed-head"><button type="button" class="pf-button pf-ed-back"><i class="icon icon-arrow-left"></i><span>Profiles</span></button><span class="pf-ed-loading-title">Opening profile...</span></header><div class="pf-ed-main"><nav class="pf-ed-rail" aria-hidden="true">'+'<div class="pf-skeleton"></div>'.repeat(8)+'</nav><div class="pf-ed-body"><div class="pf-ed-content">'+'<div class="pf-skeleton pf-skeleton-row"></div>'.repeat(6)+'</div></div></div>'
pfEd.root.querySelector(".pf-ed-back").addEventListener("click",pfFormClose)
}
function pfShellRenderError(message,id,settings){
if(!pfEd.root){pfFormMount()}
pfShellDisposeViews()
pfEd.root.innerHTML='<div class="pf-ed-state"><i class="icon icon-warning"></i><h2>Could not open the profile</h2><p></p><div class="pf-ed-state-actions"><button type="button" class="pf-button pf-ed-back"><i class="icon icon-arrow-left"></i><span>Profiles</span></button><button type="button" class="pf-button pf-button-primary pf-ed-retry">Try again</button></div></div>'
pfEd.root.querySelector("p").textContent=message
pfEd.root.querySelector(".pf-ed-back").addEventListener("click",pfFormClose)
pfEd.root.querySelector(".pf-ed-retry").addEventListener("click",()=>pfFormLoad(id,settings))
}
function pfShellChangeText(){const count=pfChanges(pfEd.saved,pfEd.current,pfEd.index).length+pfEd.invalid.size;return count===1?"1 unsaved change":count+" unsaved changes"}
function pfShellRender(){
if(!pfEd.root||!pfEd.current)return
const kinds=pfEd.index.kinds.length?pfEd.index.kinds:[{id:PF_DEFAULT_KIND,label:"Host"}]
pfShellDisposeViews()
pfEd.root.innerHTML='<header class="pf-ed-head"><button type="button" class="pf-button pf-ed-back" aria-label="Back to profiles"><i class="icon icon-arrow-left"></i><span>Profiles</span></button><div class="pf-segment pf-ed-view" role="tablist" aria-label="Views of this target"></div><div class="pf-ed-title-wrap"><input type="text" class="pf-ed-title" aria-label="Profile name" placeholder="Profile name" maxlength="200" autocomplete="off" spellcheck="false"><p class="pf-ed-title-error" role="alert"></p></div><select class="pf-select pf-ed-kind" aria-label="Profile type">'+kinds.map((kind)=>'<option value="'+pfEsc(kind.id)+'">'+pfEsc(kind.label)+'</option>').join("")+'</select><select class="pf-select pf-ed-engagement" aria-label="Engagement status">'+PF_ENGAGEMENT.map((item)=>'<option value="'+item[0]+'">'+item[1]+'</option>').join("")+'</select><button type="button" class="pf-ed-live"></button><span class="pf-ed-coverage"></span><button type="button" class="pf-button pf-ed-section-switch" aria-haspopup="true"><i class="icon icon-list"></i><span class="pf-ed-section-name"></span></button><div class="pf-ed-finder pf-search" role="search"><button type="button" class="pf-icon-button pf-ed-finder-toggle" aria-label="Find a field"><i class="icon icon-search"></i></button><i class="icon icon-search pf-ed-finder-icon"></i><input type="text" class="pf-ed-finder-input" placeholder="Find a field..." aria-label="Find a field" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="false" aria-controls="pfEdResults"><div class="pf-ed-results is-hidden" id="pfEdResults" role="listbox"></div></div><button type="button" class="pf-chip pf-ed-only-filled" aria-pressed="false">Only filled</button><button type="button" class="pf-icon-button pf-ed-more" aria-label="More actions" aria-haspopup="menu"><i class="icon icon-dots"></i></button></header><div class="pf-ed-banners"></div><div class="pf-ed-main"><nav class="pf-ed-rail" aria-label="Profile sections"></nav><div class="pf-ed-body"><div class="pf-ed-content"></div></div><aside class="pf-ed-aside is-hidden" aria-label="Your unsaved changes"></aside></div><div class="pf-ed-osint is-hidden"></div><div class="pf-ed-views is-hidden"></div><footer class="pf-ed-bar"><span class="pf-ed-bar-dot" aria-hidden="true"></span><span class="pf-ed-bar-text" aria-live="polite"></span><button type="button" class="pf-link pf-ed-bar-link"></button><span class="pf-ed-bar-hint">Ctrl+S to save</span><button type="button" class="pf-button pf-ed-discard">Discard</button><button type="button" class="pf-button pf-button-primary pf-ed-save"><i class="icon icon-save"></i><span>Save</span></button></footer>'
const root=pfEd.root
const title=root.querySelector(".pf-ed-title")
title.value=pfEd.current.name
title.disabled=pfEd.readOnly
title.addEventListener("input",()=>{pfEd.current.name=title.value;pfShellTitleError("");pfFormChanged()})
title.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();const first=root.querySelector(".pf-ed-content input,.pf-ed-content textarea,.pf-ed-content button");if(first)first.focus()}})
const kind=root.querySelector(".pf-ed-kind")
if(!kinds.some((item)=>item.id===pfEd.current.kind)){const option=document.createElement("option");option.value=pfEd.current.kind;option.textContent=pfKindLabel(pfEd.index,pfEd.current.kind);kind.appendChild(option)}
kind.value=pfEd.current.kind
kind.disabled=pfEd.readOnly
kind.addEventListener("change",()=>{pfEd.current.kind=kind.value;if(pfFormSectionList().indexOf(pfEd.section)<0)pfEd.extraSections.add(pfEd.section);pfFormChanged();pfShellRenderBody()})
const engagement=root.querySelector(".pf-ed-engagement")
engagement.value=pfEd.current.engagement
engagement.disabled=pfEd.readOnly
engagement.addEventListener("change",()=>{pfEd.current.engagement=engagement.value;pfFormChanged()})
root.querySelector(".pf-ed-back").addEventListener("click",()=>pfFormLeave())
root.querySelector(".pf-ed-live").addEventListener("click",()=>{if(!pfEd.view||pfEd.view.status!=="live")pfFormSetLive()})
root.querySelector(".pf-ed-section-switch").addEventListener("click",()=>{pfEd.railOpen=!pfEd.railOpen;root.classList.toggle("is-rail-open",pfEd.railOpen);if(pfEd.railOpen){const item=root.querySelector(".pf-rail-item.is-active");if(item)item.focus()}})
root.querySelector(".pf-ed-only-filled").addEventListener("click",(event)=>{pfEd.onlyFilled=!pfEd.onlyFilled;event.currentTarget.setAttribute("aria-pressed",String(pfEd.onlyFilled));event.currentTarget.classList.toggle("is-on",pfEd.onlyFilled);pfShellRenderBody()})
root.querySelector(".pf-ed-only-filled").classList.toggle("is-on",pfEd.onlyFilled)
root.querySelector(".pf-ed-only-filled").setAttribute("aria-pressed",String(pfEd.onlyFilled))
root.querySelector(".pf-ed-more").addEventListener("click",(event)=>pfShellMoreMenu(event.currentTarget))
root.querySelector(".pf-ed-save").addEventListener("click",()=>pfFormSave())
root.querySelector(".pf-ed-discard").addEventListener("click",()=>pfFormDiscard())
root.querySelector(".pf-ed-bar-link").addEventListener("click",pfShellBarLink)
root.querySelector(".pf-ed-view").addEventListener("click",(event)=>{const button=event.target.closest("[data-view]");if(button)pfShellSetView(button.dataset.view)})
root.querySelector(".pf-ed-view").addEventListener("keydown",(event)=>{
const next=pfShellViewStep(pfShellViewSpecs().map((view)=>view.id),pfShellViewMode(),event.key)
if(!next)return
event.preventDefault()
pfShellSetView(next)
const active=root.querySelector(".pf-ed-view .is-on")
if(active)active.focus()
})
if(pfEd.options.view){pfShellViews.set(pfShellWorkspace(),String(pfEd.options.view));delete pfEd.options.view}
pfShellRenderViewSwitch()
pfShellWireFinder()
pfShellWireRail()
pfShellRenderLive()
pfShellRenderCoverage()
pfShellRenderHeadSection()
pfShellRenderBanners()
pfShellRenderRail()
pfShellRenderBody()
pfShellRenderAside()
pfShellRenderBar()
pfFormResize()
pfShellApplyView()
pfShellRenderViewCounts()
}
function pfShellWorkspace(){const list=typeof tgtState!=="undefined"&&tgtState&&Array.isArray(tgtState.workspaces)?tgtState.workspaces:[];const active=list.find((workspace)=>workspace&&workspace.active);return active?String(active.id):""}
const PF_VIEW_FORM={id:"form",label:"Form",icon:"edit",order:0,spec:null}
const PF_VIEW_OSINT={id:"osint",label:"OSINT",icon:"radar",order:30,spec:null}
function pfShellViewOrder(extra,withOsint){
const rest=(extra||[]).filter((view)=>view.id!=="form"&&view.id!=="osint").concat(withOsint?[PF_VIEW_OSINT]:[])
return [PF_VIEW_FORM].concat(rest.sort((first,second)=>first.order-second.order||first.id.localeCompare(second.id)))
}
function pfShellViewSpecs(){return pfShellViewOrder(typeof tgtProfileViews==="function"?tgtProfileViews():[],typeof LoyaOsintView!=="undefined")}
function pfShellViewStep(ids,current,key){
if(!ids.length)return ""
const position=Math.max(0,ids.indexOf(current))
if(key==="ArrowRight")return ids[(position+1)%ids.length]
if(key==="ArrowLeft")return ids[(position-1+ids.length)%ids.length]
if(key==="Home")return ids[0]
if(key==="End")return ids[ids.length-1]
return ""
}
function pfShellCountText(value){
if(value===null||value===undefined||value==="")return ""
const number=Number(value)
if(!isFinite(number)||number<0)return ""
return number>999?"999+":String(Math.round(number))
}
const PF_OSINT_SUBVIEWS=["graph","table"]
const pfShellOsintSub=new Map()
function pfShellHashFor(targetId,mode,sub){return "#targets/profile/"+encodeURIComponent(String(targetId))+"/"+encodeURIComponent(String(mode||"form"))+(mode==="osint"&&sub&&sub!==PF_OSINT_SUBVIEWS[0]&&PF_OSINT_SUBVIEWS.indexOf(sub)>=0?"/"+sub:"")}
function pfShellParseHash(hash){
const match=/^#targets\/profile\/([^/]+)(?:\/([a-z0-9_-]+))?(?:\/([a-z0-9_-]+))?$/i.exec(String(hash||""))
if(!match)return null
const named=(match[2]||"form").toLowerCase(),part=(match[3]||"").toLowerCase()
const view=named==="graph"&&!pfShellViewSpecs().some((item)=>item.id==="graph")?"osint":named
if(part&&view!=="osint")return null
const sub=view==="osint"?(named==="graph"?"graph":PF_OSINT_SUBVIEWS.indexOf(part)>=0?part:PF_OSINT_SUBVIEWS[0]):""
try{return {targetId:decodeURIComponent(match[1]),view,sub}}catch(_){return null}
}
function pfShellWriteHash(mode){
if(typeof history==="undefined"||typeof location==="undefined"||typeof history.replaceState!=="function")return
const wanted=mode&&pfEd.open&&pfEd.targetId&&!pfEd.isNew?pfShellHashFor(pfEd.targetId,mode,pfShellOsintSub.get(pfShellWorkspace())):""
const current=String(location.hash||"")
if(current===wanted||(!wanted&&!pfShellParseHash(current)))return
try{history.replaceState(history.state,"",wanted||String(location.pathname||"")+String(location.search||""))}catch(_){}
}
function pfShellOnHash(){
const wanted=typeof location!=="undefined"?pfShellParseHash(location.hash):null
if(!wanted||typeof profilesOpenForm!=="function")return
if(wanted.sub)pfShellOsintSub.set(pfShellWorkspace(),wanted.sub)
if(pfEd.open&&!pfEd.isNew&&pfEd.targetId===wanted.targetId){if(pfShellViewMode()!==wanted.view)pfShellSetView(wanted.view);else if(wanted.view==="osint"&&typeof LoyaOsintView!=="undefined"&&LoyaOsintView.isMounted()&&LoyaOsintView.mode()!==wanted.sub)LoyaOsintView.setMode(wanted.sub);return}
profilesOpenForm(wanted.targetId,{view:wanted.view})
}
function pfShellViewMode(){
const stored=pfShellViews.get(pfShellWorkspace())||"form"
const wanted=stored==="graph"&&!pfShellViewSpecs().some((view)=>view.id==="graph")?"osint":stored
if(wanted==="form"||pfEd.isNew)return "form"
return pfShellViewSpecs().some((view)=>view.id===wanted)?wanted:"form"
}
function pfShellViewContext(viewId){return {target_id:pfEd.targetId,target_name:pfFormTargetName(),kind:pfEd.current?pfEd.current.kind:"",read_only:!!pfEd.readOnly,workspace_id:pfShellWorkspace(),targets:()=>typeof tgtState!=="undefined"&&tgtState?tgtState.targets||[]:[],show:(id,section)=>pfShellSetView(id,section),refreshCounts:()=>pfShellRenderViewCounts(viewId)}}
function pfShellDisposeViews(){
const state=pfShellViewState
state.cleanups.forEach((cleanup)=>{try{cleanup()}catch(_){}})
state.cleanups.clear()
state.hosts.clear()
state.counts.clear()
state.countToken++
}
function pfShellRenderViewSwitch(){
const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-view")
if(!box)return
const mode=pfShellViewMode()
box.replaceChildren()
pfShellViewSpecs().forEach((view,position)=>{
const button=document.createElement("button")
button.type="button"
button.setAttribute("role","tab")
button.dataset.view=view.id
button.dataset.viewLabel=view.label
button.title=view.id==="form"?"The profile form (Alt+Shift+1)":pfEd.isNew?"Save the profile first":view.label+" of this target (Alt+Shift+"+(position+1)+")"
const icon=document.createElement("i")
icon.className="icon icon-"+view.icon
icon.setAttribute("aria-hidden","true")
const label=document.createElement("span")
label.className="pf-ed-view-label"
label.textContent=view.label
const count=document.createElement("span")
count.className="pf-ed-view-count"
count.dataset.viewCount=view.id
button.append(icon,label,count)
const on=view.id===mode
button.classList.toggle("is-on",on)
button.setAttribute("aria-selected",String(on))
button.tabIndex=on?0:-1
box.appendChild(button)
})
pfShellPaintViewCounts()
}
function pfShellPaintViewCounts(){
const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-view")
if(!box)return
box.querySelectorAll("[data-view-count]").forEach((badge)=>{
const text=pfShellCountText(pfShellViewState.counts.get(badge.dataset.viewCount))
badge.textContent=text
badge.classList.toggle("is-zero",text==="0")
const button=badge.closest("[data-view]")
if(button)button.setAttribute("aria-label",button.dataset.viewLabel+(text?", "+text:""))
})
}
function pfShellOsintCount(context){
if(typeof osvCall!=="function")return null
return osvCall("target_graph",[context.target_id,{max_nodes:1}]).then((graph)=>{const total=Number(graph&&graph.total_nodes);return isFinite(total)&&total>0?Math.floor(total):0})
}
function pfShellRenderViewCounts(onlyId){
const state=pfShellViewState
if(!pfEd.root||!pfEd.current||pfEd.isNew||!pfEd.targetId){pfShellPaintViewCounts();return Promise.resolve()}
const token=state.countToken,target=pfEd.targetId
return Promise.all(pfShellViewSpecs().filter((view)=>view.id!=="form"&&(!onlyId||view.id===onlyId)).map((view)=>{
const context=pfShellViewContext(view.id)
let value=null
try{value=view.id==="osint"?pfShellOsintCount(context):view.spec&&typeof view.spec.count==="function"?view.spec.count(context):null}catch(_){value=null}
return Promise.resolve(value).catch(()=>null).then((result)=>{
if(token!==state.countToken||pfEd.targetId!==target)return
state.counts.set(view.id,result)
pfShellPaintViewCounts()
})
}))
}
function pfShellSetView(mode,section){
const view=pfShellViewSpecs().find((item)=>item.id===mode)||pfShellViewSpecs().find((item)=>mode==="graph"&&item.id==="osint")||PF_VIEW_FORM
const wanted=view.id
if(wanted!=="form"&&pfEd.isNew){pfFormNotify("Save the profile first, the "+view.label+" view works on a saved profile","error");return}
if(wanted==="osint"&&(pfFormDirty()||pfEd.invalid.size)){pfFormNotify("Save your changes first, the OSINT view works on the saved profile","error");return}
pfShellViews.set(pfShellWorkspace(),wanted)
if(wanted==="form"&&typeof LoyaOsintView!=="undefined"&&LoyaOsintView.takeChanged()){LoyaOsintView.hide();pfFormLoad(pfEd.targetId,Object.assign({},pfEd.options,{section:section||pfEd.section}));return}
pfShellApplyView()
if(wanted==="form"&&section)pfFormGoSection(section)
}
function pfShellShowExtraView(view){
const state=pfShellViewState,box=pfEd.root.querySelector(".pf-ed-views"),context=pfShellViewContext(view.id)
let host=state.hosts.get(view.id)
if(!host||host.parentNode!==box){
host=document.createElement("section")
host.className="pf-ed-view-host"
host.dataset.viewHost=view.id
host.setAttribute("role","tabpanel")
host.setAttribute("aria-label",view.label+" of this target")
box.appendChild(host)
state.hosts.set(view.id,host)
try{
const cleanup=view.spec.mount(host,context)
if(typeof cleanup==="function")state.cleanups.set(view.id,cleanup)
}catch(error){
if(typeof console!=="undefined")console.warn("Profile view "+view.id+" failed",error)
host.textContent="This view could not be shown."
}
}
state.hosts.forEach((other,id)=>other.classList.toggle("is-hidden",id!==view.id))
if(typeof view.spec.refresh!=="function")return
try{Promise.resolve(view.spec.refresh(host,context)).catch((error)=>{if(typeof console!=="undefined")console.warn("Profile view "+view.id+" refresh failed",error)})}
catch(error){if(typeof console!=="undefined")console.warn("Profile view "+view.id+" refresh failed",error)}
}
function pfShellApplyView(){
const root=pfEd.root
if(!root||!pfEd.current)return
const available=typeof LoyaOsintView!=="undefined",mode=pfShellViewMode(),specs=pfShellViewSpecs()
const host=root.querySelector(".pf-ed-osint"),box=root.querySelector(".pf-ed-view"),extraHost=root.querySelector(".pf-ed-views")
if(!host||!box||!extraHost)return
const extra=mode!=="form"&&mode!=="osint"
box.classList.toggle("is-hidden",specs.length<2)
root.classList.toggle("is-osint",mode==="osint")
root.classList.toggle("is-view",extra)
root.dataset.view=mode
box.querySelectorAll("[data-view]").forEach((button)=>{const on=button.dataset.view===mode;button.classList.toggle("is-on",on);button.setAttribute("aria-selected",String(on));button.tabIndex=on?0:-1})
host.classList.toggle("is-hidden",mode!=="osint")
extraHost.classList.toggle("is-hidden",!extra)
root.querySelector(".pf-ed-title").disabled=pfEd.readOnly||mode!=="form"
if(available){
if(mode==="osint")LoyaOsintView.mount(host,{targetId:pfEd.targetId,name:pfFormTargetName(),kind:pfEd.current.kind,readOnly:pfEd.readOnly,workspaceId:pfShellWorkspace(),mode:pfShellOsintSub.get(pfShellWorkspace())||PF_OSINT_SUBVIEWS[0],onMode:(sub)=>{pfShellOsintSub.set(pfShellWorkspace(),sub);pfShellWriteHash("osint")},onView:(id)=>pfShellSetView(id),onCount:(total)=>{pfShellViewState.counts.set("osint",total);pfShellPaintViewCounts()},onForm:(section)=>pfShellSetView("form",section)})
else if(LoyaOsintView.isMounted())LoyaOsintView.hide()
}
if(extra)pfShellShowExtraView(specs.find((view)=>view.id===mode))
pfShellWriteHash(mode)
}
if(typeof window!=="undefined"&&typeof window.addEventListener==="function")window.addEventListener("hashchange",pfShellOnHash)
function pfShellRenderLive(){
const button=pfEd.root&&pfEd.root.querySelector(".pf-ed-live")
if(!button)return
const live=!!(pfEd.view&&pfEd.view.status==="live")
button.className="pf-ed-live"+(live?" is-live":"")+(pfEd.isNew?" is-hidden":"")
button.innerHTML='<span class="pf-ed-live-dot" aria-hidden="true"></span><span>'+(live?"Live":"Set live")+'</span>'
button.disabled=pfEd.readOnly
button.setAttribute("aria-pressed",String(live))
}
function pfShellRenderCoverage(){const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-coverage");if(box)box.textContent=pfCoverage(pfFormDoc(),pfEd.index,pfFormVisibleSections()).text}
function pfShellRenderHeadSection(){const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-section-name");if(!box)return;const group=pfFormRailOrder().find((item)=>item.sections.indexOf(pfEd.section)>=0);box.textContent=(group&&group.group.label?group.group.label+" / ":"")+pfFormSectionLabel(pfEd.section)}
function pfShellTitleError(message){const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-title-error");if(!box)return;box.textContent=message||"";pfEd.root.querySelector(".pf-ed-title-wrap").classList.toggle("is-invalid",!!message);if(message)pfEd.root.querySelector(".pf-ed-title").focus()}
function pfShellRenderBanners(){
const box=pfEd.root&&pfEd.root.querySelector(".pf-ed-banners")
if(!box)return
const parts=[]
if(pfEd.readOnly)parts.push('<div class="pf-ed-banner is-archived"><i class="icon icon-archive"></i><span>This profile is archived and read only.</span><button type="button" class="pf-button" data-banner="unarchive">Unarchive</button></div>')
if(pfEd.conflict&&pfEd.conflict.stage==="stale")parts.push('<div class="pf-ed-banner is-conflict" role="alert"><i class="icon icon-warning"></i><span>This profile changed in another window. Reload it, your changes stay beside it so you can apply them again.</span><button type="button" class="pf-button pf-button-primary" data-banner="reload"><i class="icon icon-refresh"></i><span>Reload</span></button></div>')
if(pfEd.draftNotice){const time=new Date(pfEd.draftNotice.at);parts.push('<div class="pf-ed-banner is-draft"><i class="icon icon-history"></i><span>Draft from '+String(time.getHours()).padStart(2,"0")+":"+String(time.getMinutes()).padStart(2,"0")+' restored'+(pfEd.draftNotice.stale?". The profile changed since, saving may ask you to reload":"")+'.</span><button type="button" class="pf-button" data-banner="keep">Keep</button><button type="button" class="pf-button" data-banner="drop">Discard draft</button></div>')}
box.innerHTML=parts.join("")
box.classList.toggle("is-hidden",!parts.length)
box.onclick=(event)=>{
const button=event.target.closest("[data-banner]")
if(!button)return
const act=button.dataset.banner
if(act==="unarchive")pfFormArchive(false)
if(act==="reload")pfFormReloadAfterConflict()
if(act==="keep"){pfEd.draftNotice=null;pfShellRenderBanners()}
if(act==="drop")pfFormRevert()
}
}
function pfShellRenderRail(){
const rail=pfEd.root&&pfEd.root.querySelector(".pf-ed-rail")
if(!rail||!pfEd.index)return
const profileDocument=pfFormDoc(),matches=pfEd.finderQuery?pfSectionMatchCounts(pfEd.finderResults):null
const groups=pfFormRailOrder()
const hidden=pfEd.index.order.filter((id)=>groups.every((item)=>item.sections.indexOf(id)<0))
rail.innerHTML=groups.map((item,position)=>'<div class="pf-rail-group" role="presentation"><span class="pf-rail-group-label">'+pfEsc(item.group.label)+'</span><span class="pf-rail-group-key">Alt+'+(position+1)+'</span></div>'+item.sections.map((id)=>{
const stats=pfSectionStats(profileDocument,pfEd.index,id),problem=pfEd.errorSections.has(id),active=id===pfEd.section
const badge=matches?(matches[id]||""):problem?"!":stats.count?LoyaProfileValues.formatCount(stats.count):""
const classes=["pf-rail-item",active?"is-active":"",stats.started?"is-started":"",problem?"has-problem":"",stats.imported?"is-imported":"",matches&&!matches[id]?"is-dim":""].filter(Boolean).join(" ")
return '<button type="button" class="'+classes+'" data-section="'+pfEsc(id)+'" tabindex="'+(active?0:-1)+'"'+(active?' aria-current="true"':"")+'><i class="icon icon-'+pfShellIcon(id)+'"></i><span class="pf-rail-label">'+pfEsc(pfFormSectionLabel(id))+'</span>'+(badge?'<span class="pf-rail-badge">'+pfEsc(badge)+'</span>':"")+(problem?'<i class="icon icon-warning pf-rail-problem" aria-label="Has problems"></i>':'<span class="pf-rail-dot" aria-hidden="true"></span>')+'</button>'}).join("")).join("")+'<div class="pf-rail-foot">'+(hidden.length?'<button type="button" class="pf-link pf-rail-add"><i class="icon icon-add"></i><span>Add section ('+hidden.length+')</span></button>':"")+'<label class="pf-switch"><input type="checkbox" class="pf-rail-all"'+(pfEd.showAll?" checked":"")+'><span class="pf-switch-track" aria-hidden="true"></span><span>Show all sections</span></label></div>'
}
function pfShellWireRail(){
const rail=pfEd.root.querySelector(".pf-ed-rail")
rail.addEventListener("click",(event)=>{
const item=event.target.closest(".pf-rail-item")
if(item){pfFormGoSection(item.dataset.section);return}
const add=event.target.closest(".pf-rail-add")
if(add)pfShellAddSectionMenu(add)
})
rail.addEventListener("change",(event)=>{if(event.target.classList.contains("pf-rail-all")){pfEd.showAll=event.target.checked;pfShellRenderRail();pfShellRenderCoverage()}})
rail.addEventListener("keydown",(event)=>{
const item=event.target.closest(".pf-rail-item")
if(!item||(event.key!=="ArrowDown"&&event.key!=="ArrowUp"&&event.key!=="Home"&&event.key!=="End"))return
if(event.altKey)return
event.preventDefault()
const items=Array.from(rail.querySelectorAll(".pf-rail-item")),position=items.indexOf(item)
const next=event.key==="Home"?items[0]:event.key==="End"?items[items.length-1]:items[Math.max(0,Math.min(items.length-1,position+(event.key==="ArrowDown"?1:-1)))]
items.forEach((element)=>element.tabIndex=element===next?0:-1)
next.focus()
})
}
function pfShellAddSectionMenu(anchor){
const groups=pfFormRailOrder(),hidden=pfEd.index.order.filter((id)=>groups.every((item)=>item.sections.indexOf(id)<0))
const menu=document.createElement("div")
menu.className="pf-menu"
menu.innerHTML=hidden.map((id)=>'<button type="button" class="pf-menu-item" data-section="'+pfEsc(id)+'" role="menuitem"><i class="icon icon-'+pfShellIcon(id)+'"></i><span>'+pfEsc(pfFormSectionLabel(id))+'</span></button>').join("")
const pop=LoyaProfileValues.openPopover(anchor,menu,{role:"menu",label:"Add section",className:"pf-menu-pop"})
menu.addEventListener("click",(event)=>{const item=event.target.closest("[data-section]");if(!item)return;pop.close();pfEd.extraSections.add(item.dataset.section);pfFormGoSection(item.dataset.section)})
}
function pfShellMoreMenu(anchor){
const live=pfEd.view&&pfEd.view.status==="live",items=[]
if(!pfEd.isNew&&!live&&!pfEd.readOnly)items.push(["live","target","Set live"])
if(!pfEd.isNew&&typeof profilesOpenExport==="function")items.push(["export","upload","Export"])
if(!pfEd.isNew&&!pfEd.readOnly&&pfFormCanImportScan())items.push(["scan","flow-scan","Import scan into this profile"])
if(!pfEd.isNew&&!pfEd.readOnly&&typeof tgtImpOpenList==="function")items.push(["list","list","Import a list into this profile"])
if(!pfEd.isNew&&typeof archArchive==="function")items.push(pfEd.readOnly?["unarchive","restore","Unarchive"]:["archive","archive","Archive"])
items.push(["all","list",pfEd.showAll?"Show sections of this type only":"Show all sections"])
if(!pfEd.isNew)items.push(["delete","trash","Delete"])
const menu=document.createElement("div")
menu.className="pf-menu"
menu.innerHTML=items.map((item)=>'<button type="button" class="pf-menu-item'+(item[0]==="delete"?" is-danger":"")+'" data-act="'+item[0]+'" role="menuitem"><i class="icon icon-'+item[1]+'"></i><span>'+pfEsc(item[2])+'</span></button>').join("")
const pop=LoyaProfileValues.openPopover(anchor,menu,{role:"menu",label:"More actions",className:"pf-menu-pop"})
menu.addEventListener("click",(event)=>{
const button=event.target.closest("[data-act]")
if(!button)return
pop.close()
const act=button.dataset.act
if(act==="live")pfFormSetLive()
if(act==="export")profilesOpenExport([pfEd.targetId])
if(act==="scan")pfFormImportScan()
if(act==="list")pfFormImportList()
if(act==="archive")pfFormArchive(true)
if(act==="unarchive")pfFormArchive(false)
if(act==="all"){pfEd.showAll=!pfEd.showAll;pfShellRenderRail();pfShellRenderCoverage()}
if(act==="delete")pfFormDelete()
})
}
function pfShellRenderBody(){
const content=pfEd.root&&pfEd.root.querySelector(".pf-ed-content")
if(!content||!pfEd.index)return
const id=pfEd.section,section=pfEd.index.sections.get(id)
const list=pfFormSectionList(),position=list.indexOf(id),previous=list[position-1],next=list[position+1]
const oldSection=content.querySelector(".pf-sec"),oldScroll=content.querySelector(".pf-sec-scroll")
const keepScroll=oldSection&&oldScroll&&oldSection.dataset.section===id?oldScroll.scrollTop:0
const problems=Array.from(pfEd.errors.keys()).concat(Array.from(pfEd.invalid.keys())).filter((key)=>{const path=key.indexOf("|")>=0?key.slice(key.indexOf("|")+1):key;return pfErrorSection({path})===id||path.split(".")[0]===id}).length
content.innerHTML='<section class="pf-sec" data-section="'+pfEsc(id)+'" aria-labelledby="pfSecTitle"><div class="pf-sec-head"><i class="icon icon-'+pfShellIcon(id)+' pf-sec-icon"></i><div class="pf-sec-titles"><h2 id="pfSecTitle">'+pfEsc(pfFormSectionLabel(id))+'</h2>'+(section&&section.description?'<p>'+pfEsc(section.description)+'</p>':"")+'</div><div class="pf-sec-actions"></div></div>'+'<div class="pf-sec-scroll">'+(problems?'<p class="pf-sec-problem" role="alert"><i class="icon icon-warning"></i><span>'+(problems===1?"1 field needs attention":problems+" fields need attention")+'</span></p>':"")+'<div class="pf-sec-body"></div><div class="pf-sec-nav">'+(previous?'<button type="button" class="pf-button pf-sec-prev" data-section="'+pfEsc(previous)+'"><i class="icon icon-arrow-left"></i><span>'+pfEsc(pfFormSectionLabel(previous))+'</span></button>':"<span></span>")+(next?'<button type="button" class="pf-button pf-sec-next" data-section="'+pfEsc(next)+'"><span>'+pfEsc(pfFormSectionLabel(next))+'</span><i class="icon icon-arrow-right"></i></button>':"")+'</div></div></section>'
const body=content.querySelector(".pf-sec-body"),actions=content.querySelector(".pf-sec-actions")
content.querySelectorAll(".pf-sec-nav [data-section]").forEach((button)=>button.addEventListener("click",()=>pfFormGoSection(button.dataset.section)))
if(id==="overview"&&typeof pfSectionsRenderOverview==="function")pfSectionsRenderOverview(body,section,actions)
else if(id===PF_ELEMENTS_SECTION)pfSectionsRenderElements(body,actions)
else if(id===PF_EXTRA_SECTION)pfSectionsRenderExtra(body,actions)
else if(id==="ports"||(section&&section.type==="port_set"))pfPortsRender(body,{hostId:null,actions})
else if(section&&section.repeatable)pfRecordsRender(body,section,actions)
else if(section)pfFieldsRenderGrid(body,section,"")
if(keepScroll)content.querySelector(".pf-sec-scroll").scrollTop=keepScroll
pfShellApplyFound()
}
function pfShellApplyFound(){
if(!pfEd.found.length||!pfEd.root)return
const paths=pfEd.found
pfEd.found=[]
let first=null
paths.forEach((path)=>pfEd.root.querySelectorAll('.pf-field[data-field="'+path+'"]').forEach((element)=>{element.classList.add("is-found");if(!first)first=element;setTimeout(()=>element.classList.remove("is-found"),1600)}))
if(first){if(first.scrollIntoView)first.scrollIntoView({block:"center"});const control=first.querySelector("input,textarea,button");if(control)control.focus()}
}
function pfShellRenderBar(){
const bar=pfEd.root&&pfEd.root.querySelector(".pf-ed-bar")
if(!bar||!pfEd.current)return
const dirty=pfFormDirty()||pfEd.invalid.size>0,invalid=pfEd.invalid.size,serverErrors=pfEd.errors.size
let state="clean",text="All changes saved",link=""
if(pfEd.readOnly){state="clean";text="Archived, read only"}
else if(pfEd.saving){state="saving";text="Saving..."}
else if(pfEd.conflict&&pfEd.conflict.stage==="stale"){state="failed";text="This profile changed in another window";link="Reload"}
else if(pfEd.saveError&&!serverErrors){state="failed";text=pfEd.saveError;link="Try again"}
else if(invalid||serverErrors){state="invalid";text=(invalid+serverErrors)===1?"1 field needs attention":(invalid+serverErrors)+" fields need attention";link="Show"}
else if(dirty){state="dirty";text=pfShellChangeText();link="Review"}
else if(pfEd.isNew){state="dirty";text="New profile, not saved yet"}
else if(pfEd.savedAt){const time=new Date(pfEd.savedAt);text="All changes saved at "+String(time.getHours()).padStart(2,"0")+":"+String(time.getMinutes()).padStart(2,"0")}
bar.className="pf-ed-bar is-"+state
bar.querySelector(".pf-ed-bar-text").textContent=text
const linkButton=bar.querySelector(".pf-ed-bar-link")
linkButton.textContent=link
linkButton.classList.toggle("is-hidden",!link)
const save=bar.querySelector(".pf-ed-save"),discard=bar.querySelector(".pf-ed-discard")
save.disabled=pfEd.readOnly||pfEd.saving||invalid>0||(!dirty&&!pfEd.isNew)||!!(pfEd.conflict&&pfEd.conflict.stage==="stale")
discard.disabled=pfEd.readOnly||pfEd.saving||!dirty
discard.classList.toggle("is-hidden",!dirty&&!pfEd.isNew)
}
function pfShellBarLink(event){
const label=event.currentTarget.textContent
if(label==="Reload")pfFormReloadAfterConflict()
else if(label==="Try again")pfFormSave()
else if(label==="Show")pfShellJumpToProblem()
else if(label==="Review")pfShellReview(event.currentTarget)
}
function pfShellReview(anchor){
const changes=pfChanges(pfEd.saved,pfEd.current,pfEd.index)
const menu=document.createElement("div")
menu.className="pf-menu pf-review"
menu.innerHTML='<p class="pf-menu-title">'+pfEsc(pfShellChangeText())+'</p>'+changes.slice(0,60).map((change,index)=>'<button type="button" class="pf-menu-item" data-index="'+index+'"><i class="icon icon-'+(change.removed?"trash":"edit")+'"></i><span>'+pfEsc(change.label)+'</span></button>').join("")+(changes.length>60?'<p class="pf-menu-note">and '+(changes.length-60)+' more</p>':"")
const pop=LoyaProfileValues.openPopover(anchor,menu,{role:"menu",label:"Unsaved changes",className:"pf-menu-pop"})
menu.addEventListener("click",(event)=>{const button=event.target.closest("[data-index]");if(!button)return;pop.close();pfShellJumpToChange(changes[Number(button.dataset.index)])})
}
function pfShellJumpToChange(change){
if(!change)return
if(!change.section){const title=pfEd.root.querySelector(".pf-ed-title");if(change.key==="name"&&title)title.focus();else{const box=pfEd.root.querySelector(change.key==="kind"?".pf-ed-kind":".pf-ed-engagement");const trigger=box&&box.nextElementSibling;if(trigger&&trigger.focus)trigger.focus()}return}
if(change.recordId){pfEd.recordsUi[change.section]=Object.assign({},pfEd.recordsUi[change.section]||{},{openId:change.recordId})}
if(change.field&&!change.recordId)pfEd.found=[change.key]
pfFormGoSection(change.section,pfShellApplyFound)
}
function pfShellJumpToProblem(){
const keys=Array.from(pfEd.invalid.keys()).concat(Array.from(pfEd.errors.keys()))
if(!keys.length)return
const key=keys[0],recordId=key.indexOf("|")>=0?key.slice(0,key.indexOf("|")):"",path=key.indexOf("|")>=0?key.slice(key.indexOf("|")+1):key
if(path==="name"){pfShellTitleError(pfEd.errors.get(key)||"Enter a profile name");return}
const section=pfErrorSection({path})||path.split(".")[0]
if(recordId)pfEd.recordsUi[section]=Object.assign({},pfEd.recordsUi[section]||{},{openId:recordId,page:0,query:""})
pfEd.found=[path]
pfFormGoSection(section,pfShellApplyFound)
}
function pfShellRenderAside(){
const aside=pfEd.root&&pfEd.root.querySelector(".pf-ed-aside")
if(!aside)return
const conflict=pfEd.conflict
if(!conflict||conflict.stage!=="review"){aside.classList.add("is-hidden");aside.innerHTML="";return}
const mine=conflict.mine.document
const valueOf=(change)=>{if(change.removed)return "removed";const field=pfEd.index.fields.get(change.key);if(field)return pfSummaryText(pfDisplayValue(mine,pfEd.index,field,mine.fields[change.key]),3)||"cleared";if(change.key==="name")return conflict.mine.name;if(change.key==="kind")return pfKindLabel(pfEd.index,conflict.mine.kind);if(change.key==="engagement")return conflict.mine.engagement.replace(/_/g," ");return ""}
aside.classList.remove("is-hidden")
aside.innerHTML='<div class="pf-aside-head"><i class="icon icon-history"></i><h3>Your unsaved changes</h3></div><p class="pf-aside-text">The profile was reloaded. Your changes are kept here, read only. Apply the ones you still want, then save.</p><ul class="pf-aside-list">'+conflict.changes.map((change)=>'<li class="pf-aside-row"><div class="pf-aside-label">'+pfEsc(change.label)+'</div><div class="pf-aside-value">'+pfEsc(valueOf(change))+'</div><button type="button" class="pf-button" data-apply="'+pfEsc(change.key)+'">Apply</button></li>').join("")+'</ul><div class="pf-aside-foot"><button type="button" class="pf-button" data-aside="dismiss">Dismiss</button><button type="button" class="pf-button pf-button-primary" data-aside="all">Apply all</button></div>'
aside.onclick=(event)=>{
const apply=event.target.closest("[data-apply]")
if(apply){pfFormApplyConflictChange(apply.dataset.apply);return}
const act=event.target.closest("[data-aside]")
if(!act)return
if(act.dataset.aside==="all")pfFormApplyConflictChange("")
else{pfEd.conflict=null;pfShellRenderAside()}
}
}
function pfShellFocusFinder(){
const finder=pfEd.root&&pfEd.root.querySelector(".pf-ed-finder")
if(!finder||pfShellViewMode()!=="form")return
finder.classList.add("is-expanded")
const input=finder.querySelector("input")
input.focus()
input.select()
}
function pfShellCloseFinder(){
const results=pfEd.root&&pfEd.root.querySelector(".pf-ed-results")
if(!results||results.classList.contains("is-hidden"))return false
results.classList.add("is-hidden")
pfEd.root.querySelector(".pf-ed-finder-input").setAttribute("aria-expanded","false")
return true
}
function pfShellWireFinder(){
const finder=pfEd.root.querySelector(".pf-ed-finder"),input=finder.querySelector("input"),results=finder.querySelector(".pf-ed-results")
input.value=pfEd.finderQuery
const run=()=>{
pfEd.finderQuery=input.value
if(!pfEd.finderEntries)pfEd.finderEntries=pfFinderEntries(pfFormDoc(),pfEd.index,pfFormVisibleSections())
pfEd.finderResults=pfFinderSearch(pfEd.finderEntries,input.value,60)
pfEd.finderActive=pfEd.finderResults.length?0:-1
pfShellRenderResults()
pfShellRenderRail()
}
input.addEventListener("input",run)
input.addEventListener("focus",()=>{if(input.value)run()})
input.addEventListener("keydown",(event)=>{
if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();if(!pfEd.finderResults.length)return;pfEd.finderActive=(pfEd.finderActive+(event.key==="ArrowDown"?1:-1)+pfEd.finderResults.length)%pfEd.finderResults.length;pfShellRenderResults()}
else if(event.key==="Enter"){event.preventDefault();const hit=pfEd.finderResults[pfEd.finderActive];if(hit)pfShellJump(hit)}
else if(event.key==="Escape"){if(pfShellCloseFinder()){event.preventDefault();event.stopPropagation()}else if(input.value){event.preventDefault();event.stopPropagation();input.value="";run()}}
})
input.addEventListener("blur",()=>setTimeout(()=>{if(!finder.contains(document.activeElement)){pfShellCloseFinder();finder.classList.remove("is-expanded")}},150))
finder.querySelector(".pf-ed-finder-toggle").addEventListener("click",pfShellFocusFinder)
results.addEventListener("mousedown",(event)=>event.preventDefault())
results.addEventListener("click",(event)=>{const row=event.target.closest("[data-hit]");if(row)pfShellJump(pfEd.finderResults[Number(row.dataset.hit)])})
}
function pfShellRenderResults(){
const results=pfEd.root.querySelector(".pf-ed-results"),input=pfEd.root.querySelector(".pf-ed-finder-input")
if(!pfEd.finderQuery.trim()){results.classList.add("is-hidden");input.setAttribute("aria-expanded","false");return}
let last=""
results.innerHTML=pfEd.finderResults.length?pfEd.finderResults.map((hit,index)=>{const head=hit.sectionLabel!==last?'<div class="pf-result-group" role="presentation">'+pfEsc(hit.sectionLabel)+'</div>':"";last=hit.sectionLabel;return head+'<button type="button" class="pf-result'+(index===pfEd.finderActive?" is-active":"")+'" role="option" aria-selected="'+(index===pfEd.finderActive)+'" data-hit="'+index+'" tabindex="-1"><span class="pf-result-label">'+pfEsc(hit.label)+'</span><span class="pf-result-snippet">'+pfEsc(hit.snippet)+'</span></button>'}).join(""):'<p class="pf-result-none">No field or value matches</p>'
results.classList.remove("is-hidden")
input.setAttribute("aria-expanded","true")
const active=results.querySelector(".pf-result.is-active")
if(active&&active.scrollIntoView)active.scrollIntoView({block:"nearest"})
}
function pfShellJump(hit){
if(!hit)return
pfShellCloseFinder()
if(hit.recordId)pfEd.recordsUi[hit.sectionId]=Object.assign({},pfEd.recordsUi[hit.sectionId]||{},{openId:hit.recordId,query:"",page:-1})
if(hit.fieldId&&!hit.recordId)pfEd.found=[hit.sectionId+"."+hit.fieldId]
pfFormGoSection(hit.sectionId,()=>{
pfShellApplyFound()
if(hit.recordId){const row=pfEd.root.querySelector('.pf-rec-row[data-record="'+hit.recordId+'"]');if(row){row.classList.add("is-found");setTimeout(()=>row.classList.remove("is-found"),1600);if(row.scrollIntoView)row.scrollIntoView({block:"nearest"})}}
})
}
