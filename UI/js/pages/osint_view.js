const osvState={root:null,host:null,dom:null,targetId:"",options:{},view:null,access:null,loading:false,error:"",mode:"graph",merged:null,items:[],links:[],shown:[],matches:null,maxNodes:1500,filters:oscEmptyFilters(),filtered:[],byRef:new Map(),selected:new Set(),anchor:"",focusRef:"",detailRef:"",detail:null,detailToken:0,reveal:false,shown:{},sort:{key:"label",direction:"asc"},page:0,pageSize:50,columns:oscNormalizeColumns(null),nodes:new Map(),review:{open:false,tab:"held",held:[],heldLoaded:false,selected:new Set(),loading:false,error:"",busy:false,reveal:false},quick:{open:false,line:"",server:null,token:0,timer:0,busy:false},railOpen:false,changed:false,observer:null,token:0,paneHosts:{},paneMounted:{},searchTimer:0}
const osvNoticeSeen=new Set()
const osvPanes={}
function osvEl(tag,className,text,attributes){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text)
if(attributes)Object.keys(attributes).forEach((key)=>{const value=attributes[key];if(value===false||value===null||value===undefined)return;node.setAttribute(key,value===true?"":String(value))})
return node
}
function osvIcon(name,extra){return osvEl("i","icon icon-"+String(name).replace(/[^a-z0-9-]/gi,"")+(extra?" "+extra:""),"",{"aria-hidden":"true"})}
function osvButton(className,label,icon,attributes){
const button=osvEl("button",className,"",Object.assign({type:"button"},attributes||{}))
if(icon)button.appendChild(osvIcon(icon))
if(label)button.appendChild(osvEl("span","",label))
return button
}
function osvClear(node){while(node&&node.firstChild)node.removeChild(node.firstChild)}
function osvCall(method,args){return typeof bridgeCall==="function"?bridgeCall("osint."+method,args||[]):Promise.reject(new Error("bridge missing"))}
function osvToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function osvFail(error,fallback){osvToast(oscErrorText(error,fallback),"error")}
function osvKeyFields(entity,limit){
const fields=oscKeyFields(entity,osvState.reveal,limit)
if(fields.length>=limit)return fields
const owner=oscOwnerField(entity,osvState.owners,osvState.byRef,osvState.reveal)
return owner?fields.concat([owner]):fields
}
function osvTypeIcon(type){return "osint-"+oscType(type).icon}
function osvConfidenceDot(level,withLabel){
const info=oscConfidence(level)
const box=osvEl("span","osv-conf is-"+info.id,"",{title:"Confidence: "+info.label})
box.appendChild(osvEl("span","osv-conf-dot","",{"aria-hidden":"true"}))
box.appendChild(withLabel?osvEl("span","osv-conf-text",info.label):osvEl("span","osv-sr","Confidence: "+info.label))
return box
}
function osvSourceBadges(sources,limit){
const box=osvEl("span","osv-sources")
const cap=limit||2
sources.slice(0,cap).forEach((source)=>{const badge=osvEl("span","osv-source "+oscSourceClass(source));badge.appendChild(osvEl("span","pf-src-dot","",{"aria-hidden":"true"}));badge.appendChild(osvEl("span","osv-source-text",oscSourceLabel(source)));box.appendChild(badge)})
if(sources.length>cap)box.appendChild(osvEl("span","osv-source osv-source-more","+"+(sources.length-cap),{title:sources.slice(cap).map(oscSourceLabel).join(", ")}))
return box
}
function osvEmpty(icon,title,text,buttons){
const box=osvEl("div","tgt-empty osv-empty")
if(typeof EmptyState!=="undefined"&&EmptyState.kindForIcon(icon))EmptyState.decorate(box,EmptyState.kindForIcon(icon))
box.appendChild(osvIcon(icon,"tgt-empty-icon"))
box.appendChild(osvEl("div","tgt-empty-title",title))
if(text)box.appendChild(osvEl("div","tgt-empty-sub",text))
const row=osvEl("div","osv-empty-actions")
;(buttons||[]).forEach((item)=>{const button=osvButton("pf-button"+(item.primary?" pf-button-primary":""),item.label,item.icon,{disabled:item.disabled?true:false,title:item.title||false});button.addEventListener("click",item.run);row.appendChild(button)})
if(row.firstChild)box.appendChild(row)
return box
}
let osvMenuExtra=null
function osvMenuWith(extra,run){
osvMenuExtra=extra&&Array.isArray(extra.items)&&extra.items.length?extra:null
try{return run()}finally{osvMenuExtra=null}
}
function osvMenu(anchor,sourceItems,label,onPick){
if(typeof LoyaProfileValues==="undefined")return null
const extra=osvMenuExtra
osvMenuExtra=null
let items=sourceItems
if(extra){const at=Math.max(sourceItems.findIndex((item)=>item.id==="open"),sourceItems.findIndex((item)=>item.title&&!item.id))+1;items=sourceItems.slice(0,at).concat(extra.items,[{separator:true}],sourceItems.slice(at))}
const menu=osvEl("div","pf-menu osv-menu")
items.forEach((item)=>{
if(item.separator){menu.appendChild(osvEl("div","osv-menu-sep","",{role:"separator"}));return}
if(item.title&&!item.id){menu.appendChild(osvEl("p","pf-menu-title",item.title));return}
const button=osvButton("pf-menu-item"+(item.danger?" is-danger":"")+(item.checked?" is-checked":""),item.label,item.icon,{role:item.checked===undefined?"menuitem":item.radio?"menuitemradio":"menuitemcheckbox","aria-checked":item.checked===undefined?false:String(!!item.checked),"data-id":item.id,disabled:item.disabled?true:false,title:item.reason||false})
if(item.hint)button.appendChild(osvEl("kbd","osv-kbd",item.hint))
menu.appendChild(button)
})
const pop=LoyaProfileValues.openPopover(anchor,menu,{role:"menu",label,className:"pf-menu-pop"})
menu.addEventListener("click",(event)=>{const button=event.target.closest("[data-id]");if(!button||button.disabled)return;pop.close();if(extra&&extra.items.some((item)=>item.id===button.dataset.id)){extra.pick(button.dataset.id);return}onPick(button.dataset.id)})
menu.addEventListener("keydown",(event)=>{
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp"&&event.key!=="Home"&&event.key!=="End")return
event.preventDefault()
const list=Array.from(menu.querySelectorAll("button:not([disabled])")),position=list.indexOf(document.activeElement)
const next=event.key==="Home"?list[0]:event.key==="End"?list[list.length-1]:list[(position+(event.key==="ArrowDown"?1:-1)+list.length)%list.length]
if(next)next.focus()
})
return pop
}
function osvWorkspaceId(){return String(osvState.options.workspaceId||"")}
function osvResetState(){
osvState.view=null
osvState.merged=null
osvState.items=[]
osvState.links=[]
osvState.shown=[]
osvState.matches=null
osvState.maxNodes=1500
osvState.access=null
osvState.error=""
osvState.filters=oscEmptyFilters()
osvState.filtered=[]
osvState.byRef=new Map()
osvState.selected=new Set()
osvState.anchor=""
osvState.focusRef=""
osvState.detailRef=""
osvState.detail=null
osvState.reveal=false
osvState.shown={}
osvState.page=0
osvState.review={open:false,tab:"held",held:[],heldLoaded:false,selected:new Set(),loading:false,error:"",busy:false,reveal:false}
osvState.quick={open:false,line:"",server:null,token:0,timer:0,busy:false}
osvState.railOpen=false
}
function osvMount(host,options){
const settings=options||{}
const targetId=String(settings.targetId||"")
const same=!!osvState.view&&osvState.targetId===targetId
osvUnmount(true)
if(!same)osvResetState()
osvState.host=host
osvState.options=settings
osvState.targetId=targetId
if(OSC_MODES.some((mode)=>mode.id===settings.mode))osvState.mode=settings.mode
osvBuild()
window.addEventListener("keydown",osvKeydown,true)
document.addEventListener("loya:profiles-changed",osvOnProfilesChanged)
if(typeof ResizeObserver==="function"){osvState.observer=new ResizeObserver(osvResize);osvState.observer.observe(osvState.root)}
osvResize()
if(same)osvRenderAll()
else osvRenderLoading()
return osvLoad()
}
function osvUnmount(keep){
clearTimeout(osvState.searchTimer)
clearTimeout(osvState.quick.timer)
window.removeEventListener("keydown",osvKeydown,true)
document.removeEventListener("loya:profiles-changed",osvOnProfilesChanged)
if(osvState.observer)osvState.observer.disconnect()
osvState.observer=null
Object.keys(osvState.paneMounted).forEach((id)=>{const pane=osvPanes[id];if(pane&&typeof pane.unmount==="function")try{pane.unmount(osvState.paneHosts[id])}catch(_){}})
osvState.paneMounted={}
osvState.paneHosts={}
if(osvState.root)osvState.root.remove()
osvState.root=null
osvState.dom=null
osvState.nodes=new Map()
osvState.token++
if(!keep){osvState.targetId="";osvResetState()}
}
function osvIsMounted(){return !!osvState.root&&document.contains(osvState.root)}
function osvBuild(){
const root=osvEl("div","osv","",{role:"region","aria-label":"OSINT view"})
const dom={head:osvEl("header","osv-head"),banners:osvEl("div","osv-banners"),quick:osvEl("div","osv-quick is-hidden"),main:osvEl("div","osv-main"),notice:osvEl("footer","osv-notice")}
dom.notice.appendChild(osvIcon("info"))
dom.notice.appendChild(osvEl("span","",OSC_NOTICE))
dom.rail=osvEl("aside","osv-rail","",{"aria-label":"Filters"})
dom.center=osvEl("section","osv-center","",{"aria-label":"Entities"})
dom.side=osvEl("aside","osv-side is-hidden","",{"aria-label":"Entity details"})
dom.drawer=osvEl("aside","osv-drawer is-hidden","",{"aria-label":"Review",role:"dialog"})
dom.tabbar=osvEl("div","osv-tabbar")
dom.tabs=osvEl("div","osv-tabs","",{role:"tablist","aria-label":"OSINT views"})
dom.result=osvEl("span","osv-result","",{"aria-live":"polite"})
dom.tools=osvEl("div","osv-tools")
dom.tabbar.append(dom.result,dom.tools)
dom.bulk=osvEl("div","osv-bulk is-hidden","",{role:"toolbar","aria-label":"Actions for the selection"})
dom.panes=osvEl("div","osv-panes")
dom.center.append(dom.tabbar,dom.bulk,dom.panes)
dom.main.append(dom.rail,dom.center,dom.side,dom.drawer)
root.append(dom.head,dom.banners,dom.quick,dom.main,dom.notice)
osvState.root=root
osvState.dom=dom
osvState.host.appendChild(root)
osvBindDrop(root)
}
function osvDropActive(event){return typeof loyaDropHasFiles==="function"&&loyaDropHasFiles(event)&&!document.getElementById("appModalBackdrop")&&!(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())}
function osvBindDrop(root){
let depth=0
root.addEventListener("dragenter",(event)=>{if(!osvDropActive(event))return;event.preventDefault();event.stopPropagation();depth++;root.classList.add("osv-drop-active")})
root.addEventListener("dragover",(event)=>{if(!osvDropActive(event))return;event.preventDefault();event.stopPropagation();if(event.dataTransfer)event.dataTransfer.dropEffect=osvState.view?"copy":"none"})
root.addEventListener("dragleave",(event)=>{if(!depth)return;event.stopPropagation();depth=Math.max(0,depth-1);if(!depth)root.classList.remove("osv-drop-active")})
root.addEventListener("drop",(event)=>{
depth=0
root.classList.remove("osv-drop-active")
if(!osvDropActive(event))return
event.preventDefault()
event.stopPropagation()
if(!osvState.view||typeof loyaDroppedFiles!=="function")return
loyaDroppedFiles(event).then((files)=>osvDropFiles(files)).catch((error)=>osvFail(error,"The dropped file could not be read"))
})
}
function osvDropFiles(files){
const list=Array.from(files||[])
if(!list.length)return false
if(typeof LoyaOsintStudio!=="undefined"&&typeof LoyaOsintGraph!=="undefined"&&LoyaOsintGraph.state.context&&LoyaOsintGraph.state.graph){LoyaOsintStudio.dropFiles(list,null,"");return true}
if(list.length>1)osvToast("Importing the first file only. Drop one file at a time.","info")
osvImportOpen(list[0])
return true
}
function osvResize(){
if(!osvState.root)return
const width=osvState.root.getBoundingClientRect().width,height=osvState.root.getBoundingClientRect().height
osvState.root.classList.toggle("is-narrow",width>0&&width<1100)
osvState.root.classList.toggle("is-sheet",width>0&&width<860)
osvState.root.classList.toggle("is-short",height>0&&height<480)
const compact=height>0&&(height<620||(typeof window!=="undefined"&&window.innerHeight>0&&window.innerHeight<760))
const was=osvState.root.classList.contains("is-compact")
osvState.root.classList.toggle("is-compact",compact)
if(was!==compact&&osvState.view&&osvState.dom)osvRenderHead()
}
function osvRenderLoading(){
const dom=osvState.dom
if(!dom)return
osvClear(dom.head)
osvClear(dom.banners)
osvClear(dom.rail)
osvClear(dom.panes)
osvClear(dom.tabs)
osvClear(dom.tools)
dom.result.textContent=""
dom.tabbar.classList.add("is-hidden")
dom.head.appendChild(osvEl("div","osv-loading-text","Opening OSINT..."))
const box=osvEl("div","osv-skeleton-stage","",{"aria-hidden":"true"})
for(let index=0;index<7;index++)box.appendChild(osvEl("div","pf-skeleton osv-skeleton-dot"))
dom.panes.appendChild(box)
}
function osvRenderError(){
const dom=osvState.dom
if(!dom)return
osvClear(dom.head)
osvClear(dom.banners)
osvClear(dom.rail)
osvClear(dom.tabs)
osvClear(dom.tools)
osvClear(dom.panes)
dom.result.textContent=""
dom.bulk.classList.add("is-hidden")
dom.tabbar.classList.add("is-hidden")
dom.panes.appendChild(osvEmpty("warning","Could not open OSINT",osvState.error,[{label:"Try again",icon:"refresh",primary:true,run:()=>{osvRenderLoading();osvLoad()}},{label:"Back to the form",icon:"arrow-left",run:()=>osvGoForm("")}]))
}
function osvLoad(){
if(!osvState.targetId)return Promise.resolve(false)
const token=++osvState.token
osvState.loading=true
const reveal=osvState.reveal
const merged=osvCall("target_graph",[osvState.targetId,ogcRequest({reveal,maxNodes:osvState.maxNodes})]).catch(()=>null)
return Promise.all([osvCall("view",[osvState.targetId,{}]),merged]).then((answers)=>{
if(token!==osvState.token||!osvState.dom)return false
osvState.loading=false
osvState.error=""
osvState.view=oscNormalizeView(answers[0])
if(!osvState.view.target.name)osvState.view.target.name=String(osvState.options.name||"")
if(!osvState.view.target.kind)osvState.view.target.kind=String(osvState.options.kind||"")
osvState.access=oscAccess(osvState.view,{readOnly:osvState.options.readOnly===true},Date.now())
osvAdopt(answers[1],reveal)
osvState.owners=oscOwners(osvState.view.links)
osvState.selected=oscPrune(osvState.selected,osvState.items)
if(osvState.detailRef&&!osvState.byRef.has(osvState.detailRef)){osvState.detailRef="";osvState.detail=null}
osvRenderAll()
osvNoticeCheck()
if(osvState.review.open&&typeof osvReviewLoad==="function")osvReviewLoad()
if(osvState.detailRef&&typeof osvDetailLoad==="function")osvDetailLoad()
if(typeof osvState.options.onCount==="function")osvState.options.onCount(Math.max(osvState.items.length,oscCount(osvState.merged&&osvState.merged.total_nodes)))
if(reveal!==osvState.reveal)osvLoad()
return true
}).catch((error)=>{
if(token!==osvState.token||!osvState.dom)return false
osvState.loading=false
const text=oscErrorText(error,"The OSINT view could not be loaded.")
osvState.error=/bridge m(ethod m)?issing/.test(text)?"The OSINT service is not available in this build.":text
if(osvState.view)osvToast(osvState.error,"error")
else osvRenderError()
return false
})
}
function osvAdopt(merged,reveal){
const view=osvState.view
const raw=merged&&typeof merged==="object"?merged:null
const known=new Map(view.entities.map((entity)=>[entity.ref,entity]))
const extras=raw?ogcExtraEntities(raw,known):[]
if(raw)ogcHostDetails(raw).forEach((detail,ref)=>{const entity=known.get(ref);if(entity)entity.host=detail})
osvState.merged=raw?Object.assign({},raw,{revealed:reveal===true}):{nodes:view.entities.map((entity)=>({id:entity.ref,type:entity.type,label:entity.label,confidence:entity.confidence,review:entity.review,sources:entity.sources,loot:entity.loot,personal:entity.personal})),edges:view.links,root:(view.entities.find((entity)=>entity.root)||{}).ref||"",total_nodes:view.entities.length,layout:{pins:{},storable:false},warning:"the service did not answer",revealed:true}
osvState.items=view.entities.concat(extras)
osvState.links=raw?oscList(raw.edges).map(oscNormalizeLink).filter((link)=>link.from&&link.to):view.links
oscLinkOrigins(osvState.items,osvState.links)
osvState.byRef=new Map(osvState.items.map((entity)=>[entity.ref,entity]))
}
function osvCompute(){
const now=Date.now(),filters=osvState.filters
osvState.filtered=oscFilter(osvState.items,filters,now)
const text=filters.text.trim()
osvState.shown=text?oscFilter(osvState.items,Object.assign({},filters,{text:""}),now):osvState.filtered
osvState.matches=text?new Set(osvState.filtered.map((entity)=>entity.ref)):null
}
function osvReal(refs){return refs.filter((ref)=>{const entity=osvState.byRef.get(ref);return entity&&!entity.extra})}
function osvReload(changed){
if(changed)osvState.changed=true
return osvLoad()
}
function osvTakeChanged(){const changed=osvState.changed;osvState.changed=false;return changed}
function osvOnProfilesChanged(event){
const detail=event&&event.detail||{}
if(!osvIsMounted()||osvState.loading)return
if(detail.targetId&&String(detail.targetId)!==osvState.targetId)return
osvLoad()
}
function osvRenderAll(){
if(!osvState.dom||!osvState.view)return
osvCompute()
osvRenderHead()
osvRenderBanners()
osvRenderRail()
osvRenderTabs()
osvRenderBulk()
osvRenderPane()
if(typeof osvQuickRender==="function")osvQuickRender()
if(typeof osvDetailRender==="function")osvDetailRender()
if(typeof osvReviewRender==="function")osvReviewRender()
}
function osvApplyFilters(keepPage){
if(!osvState.view)return
osvCompute()
osvState.selected=oscPrune(osvState.selected,osvState.filtered)
if(!keepPage)osvState.page=0
osvRenderCounts()
osvRenderRail()
osvRenderFilterButton()
osvRenderBulk()
osvRenderPane()
}
function osvSetFilter(patch){
osvState.filters=oscNormalizeFilters(Object.assign({},osvState.filters,patch))
osvApplyFilters(false)
}
function osvClearFilters(){
osvState.filters=oscEmptyFilters()
const input=osvState.dom&&osvState.dom.head.querySelector(".osv-search input")
if(input)input.value=""
osvSyncSearchClear()
osvApplyFilters(false)
}
function osvToggleIn(list,value){const next=list.slice(),position=next.indexOf(value);if(position>=0)next.splice(position,1);else next.push(value);return next}
function osvBadge(tone,icon,label,title){
const badge=osvEl("span","osv-badge is-"+tone,"",{title:title||false})
badge.appendChild(osvIcon(icon))
badge.appendChild(osvEl("span","osv-badge-text",label))
return badge
}
function osvRenderHead(){
const dom=osvState.dom,view=osvState.view,access=osvState.access
osvClear(dom.head)
const status=osvEl("div","osv-status")
const authorization=access.authorization
const compact=true
osvState.root.classList.add("is-studio")
osvState.root.classList.toggle("is-graph",osvState.mode==="graph")
const badge=osvBadge(authorization.tone,authorization.state==="authorized"?"osint-authorized":"osint-unauthorized",authorization.label,compact?authorization.label+(authorization.detail?". "+authorization.detail:"")+(access.canManage?". Click to change.":""):authorization.detail)
badge.classList.add("osv-authorization")
badge.addEventListener("click",()=>{if(access.canManage)osvAuthorizeOpen()})
status.appendChild(badge)
const authorize=osvButton("pf-link osv-authorize",authorization.state==="authorized"?"Change":"Record authorization","",{disabled:access.canManage?false:true,title:access.canManage?false:oscManageReason(access)})
authorize.addEventListener("click",()=>osvAuthorizeOpen())
status.appendChild(authorize)
status.appendChild(osvBadge(access.scope.tone,"osint-scope",access.scope.label,access.scope.status==="no_scope"?"No scope rules cover this target":""))
status.appendChild(osvEl("span","osv-spacer"))
const reveal=osvButton("pf-chip osv-reveal"+(osvState.reveal?" is-on":""),osvState.reveal?"Personal data shown":"Personal data masked",osvState.reveal?"osint-reveal":"osint-masked",{"aria-pressed":String(osvState.reveal),title:osvState.reveal?"Mask names, emails, phones and handles again":"Show names, emails, phones and handles in full on this screen"})
reveal.addEventListener("click",()=>{osvState.reveal=!osvState.reveal;osvRenderAll();const again=osvState.dom.head.querySelector(".osv-reveal");if(again)again.focus();osvLoad()})
status.appendChild(reveal)
const waiting=view.review.held+view.review.unchecked
const review=osvButton("pf-button osv-review-button"+(waiting?" has-items":""),"Review","osint-review",{"aria-haspopup":"dialog","aria-expanded":String(osvState.review.open),title:"Review held and unchecked results (R)"})
review.appendChild(osvEl("span","osv-review-count",String(waiting),{"aria-label":oscPlural(waiting,"item")+" waiting"}))
review.addEventListener("click",()=>osvReviewToggle())
status.appendChild(review)
const refresh=osvButton("pf-icon-button osv-refresh","","refresh",{"aria-label":"Refresh",title:"Refresh"})
refresh.addEventListener("click",()=>osvLoad().then((done)=>{if(done)osvToast("OSINT refreshed")}))
status.appendChild(refresh)
const notice=osvButton("pf-icon-button osv-notice-button","","info",{"aria-label":"Rules for collecting public-source data","aria-haspopup":"dialog",title:OSC_NOTICE})
notice.addEventListener("click",()=>{if(typeof LoyaProfileValues==="undefined")return;const body=osvEl("div","osv-notice-pop");body.appendChild(osvEl("p","osv-notice-pop-text",OSC_NOTICE));LoyaProfileValues.openPopover(notice,body,{role:"dialog",label:"Rules for collecting public-source data",className:"pf-menu-pop"})})
status.appendChild(notice)
if(compact)status.classList.add("is-inline")
else dom.head.appendChild(status)
const actions=osvEl("div","osv-actions")
actions.appendChild(dom.tabs)
const writeReason=oscWriteReason(access),collectReason=oscCollectReason(access)
const add=osvButton("pf-button pf-button-primary osv-add","Add","add",{"aria-haspopup":"menu",disabled:writeReason?true:false,title:writeReason||"Add an entity (A)"})
add.addEventListener("click",()=>osvMenu(add,[{id:"quick",label:"Quick add",icon:"osint-quick-add",hint:"A"},{id:"paste",label:"Paste text...",icon:"paste"},{id:"form",label:"Add in the profile form",icon:"edit"}],"Add",(id)=>{if(id==="quick")osvQuickOpen();else if(id==="paste"){if(typeof osvPasteOpen==="function")osvPasteOpen()}else osvGoForm("employees")}))
actions.appendChild(add)
const importButton=osvButton("pf-button osv-import","Import output","upload",{disabled:collectReason||typeof tgtImpOpen!=="function"?true:false,title:collectReason||"Import the output of an OSINT tool into this profile"})
importButton.addEventListener("click",()=>osvImportOpen())
actions.appendChild(importButton)
const runTool=osvButton("pf-button osv-run-tool","Run tool","play",{"aria-haspopup":"menu",disabled:collectReason?true:false,title:collectReason||"Stage an OSINT tool in the terminal for a domain of this profile"})
runTool.addEventListener("click",()=>osvRunToolOpen(runTool,null))
actions.appendChild(runTool)
const monitor=osvButton("pf-button osv-monitor","Monitor","monitor",{"aria-haspopup":"menu",title:"Schedules that feed this profile"})
monitor.addEventListener("click",()=>osvMonitorOpen(monitor))
actions.appendChild(monitor)
const exportButton=osvButton("pf-button osv-export","Export","download",{"aria-haspopup":"menu",disabled:oscHasData(view.entities)?false:true})
exportButton.addEventListener("click",()=>osvMenu(exportButton,[{title:"Copy as CSV"},{id:"masked",label:"Personal data masked",icon:"osint-masked"},{id:"full",label:"Personal data in full...",icon:"osint-reveal"}],"Export",(id)=>osvExport(id)))
actions.appendChild(exportButton)
const more=osvButton("pf-button osv-more-button","More","dots",{"aria-label":"More actions","aria-haspopup":"menu",title:"Add, import, run a tool, monitor, export, filters, history"})
more.addEventListener("click",()=>{
const manage=oscManageReason(access),hasData=oscHasData(view.entities),graph=osvState.mode==="graph"&&typeof LoyaOsintLayers!=="undefined",demo=typeof LoyaOsintLayers!=="undefined"?LoyaOsintLayers.demoItems():[]
osvMenu(more,[{title:"Add"},{id:"quick",label:"Quick add",icon:"osint-quick-add",hint:"A",disabled:!!writeReason,reason:writeReason},{id:"paste",label:"Paste text...",icon:"paste",disabled:!!writeReason,reason:writeReason},{id:"form",label:"Add in the profile form",icon:"edit",disabled:!!writeReason,reason:writeReason},{id:"import",label:"Import output...",icon:"upload",disabled:!!collectReason||typeof tgtImpOpen!=="function",reason:collectReason},{separator:true},{title:"Collect"},{id:"run",label:"Run tool...",icon:"play",disabled:!!collectReason,reason:collectReason},{id:"monitor",label:"Monitor...",icon:"monitor"},{separator:true},{title:"Export"},{id:"masked",label:"Copy as CSV, personal data masked",icon:"osint-masked",disabled:!hasData},{id:"full",label:"Copy as CSV, personal data in full...",icon:"osint-reveal",disabled:!hasData},{id:"html",label:"Graph as HTML...",icon:"download",disabled:!hasData||!graph},{id:"pdf",label:"Graph as PDF...",icon:"download",disabled:!hasData||!graph},{separator:true},{id:"filters",label:"Filters",icon:"osint-filter"},{id:"history",label:"History",icon:"clock",disabled:typeof LoyaOsintTimeline==="undefined"},{id:"refresh",label:"Refresh",icon:"refresh"}].concat(demo.length?[{separator:true}].concat(demo):[]).concat([{separator:true},{id:"erase",label:"Erase OSINT data...",icon:"trash",danger:true,disabled:!!manage,reason:manage}]),"More actions",(id)=>{
if(id==="quick")osvQuickOpen()
else if(id==="paste"){if(typeof osvPasteOpen==="function")osvPasteOpen()}
else if(id==="form")osvGoForm("employees")
else if(id==="import")osvImportOpen()
else if(id==="run")osvRunToolOpen(more,null)
else if(id==="monitor")osvMonitorOpen(more)
else if(id==="masked"||id==="full")osvExport(id)
else if(id==="html"||id==="pdf")LoyaOsintLayers.exportOpen(id)
else if(id==="demo-load"||id==="demo-remove")LoyaOsintLayers.demoRun(id)
else if(id==="filters")osvRailToggle(true)
else if(id==="refresh")osvLoad().then((done)=>{if(done)osvToast("OSINT refreshed")})
else if(id==="erase")osvEraseOpen()
else if(id==="history")osvHistoryOpen()
})
})
actions.appendChild(more)
if(compact)actions.appendChild(status)
dom.head.appendChild(actions)
const narrow=osvEl("div","osv-narrow")
dom.counts=osvEl("div","osv-counts","",{role:"group","aria-label":"Types"})
narrow.appendChild(dom.counts)
dom.filterButton=osvButton("pf-chip osv-filter-button","Filters","osint-filter",{"aria-haspopup":"true","aria-expanded":String(osvState.railOpen)})
dom.filterButton.addEventListener("click",()=>osvRailToggle())
narrow.appendChild(dom.filterButton)
const search=osvEl("div","pf-search osv-search","",{role:"search"})
search.appendChild(osvIcon("search"))
const input=osvEl("input","","",{type:"text",placeholder:osvSearchHint(),"aria-label":osvState.mode==="graph"?"Find in the graph":"Filter the table",autocomplete:"off",spellcheck:"false",maxlength:"200"})
input.value=osvState.filters.text
input.addEventListener("input",()=>{osvSyncSearchClear();clearTimeout(osvState.searchTimer);osvState.searchTimer=setTimeout(()=>osvSetFilter({text:input.value}),140)})
input.addEventListener("keydown",(event)=>{if(event.key==="Escape"&&input.value){event.preventDefault();event.stopPropagation();input.value="";osvSyncSearchClear();osvSetFilter({text:""})}else if(event.key==="Enter"&&osvState.mode==="graph"){event.preventDefault();clearTimeout(osvState.searchTimer);if(osvState.filters.text!==input.value)osvSetFilter({text:input.value});if(typeof LoyaOsintGraph!=="undefined")LoyaOsintGraph.findNext(event.shiftKey?-1:1)}else if(event.key==="ArrowDown"||event.key==="Enter"){event.preventDefault();osvFocusFirst()}})
search.appendChild(input)
const clear=osvButton("pf-icon-button osv-search-clear is-hidden","","close",{"aria-label":"Clear the filter text"})
clear.addEventListener("click",()=>{input.value="";osvSyncSearchClear();osvSetFilter({text:""});input.focus()})
search.appendChild(clear)
narrow.appendChild(search)
dom.head.appendChild(narrow)
osvRenderCounts()
osvSyncSearchClear()
osvRenderFilterButton()
}
function osvSyncSearchClear(){
const box=osvState.dom&&osvState.dom.head.querySelector(".osv-search")
if(!box)return
box.querySelector(".osv-search-clear").classList.toggle("is-hidden",!box.querySelector("input").value)
}
function osvRenderFilterButton(){
const button=osvState.dom&&osvState.dom.filterButton
if(!button)return
const count=oscActiveFilterCount(osvState.filters)
button.lastChild.textContent=count?"Filters ("+count+")":"Filters"
button.classList.toggle("is-on",count>0)
button.setAttribute("aria-expanded",String(osvState.railOpen))
}
function osvSearchHint(){return osvState.mode==="graph"?"Find in the graph...  ( / )":"Filter the table...  ( / )"}
function osvSyncSearchMode(){
const input=osvState.dom&&osvState.dom.head.querySelector(".osv-search input")
if(!input)return
input.placeholder=osvSearchHint()
input.setAttribute("aria-label",osvState.mode==="graph"?"Find in the graph":"Filter the table")
}
function osvRenderCounts(){
const box=osvState.dom&&osvState.dom.counts
if(!box||!osvState.view)return
osvClear(box)
const rows=oscTypeRows(osvState.items,osvState.filters,Date.now())
const chosen=osvState.filters.types
rows.forEach((row)=>{
const on=row.id?chosen.indexOf(row.id)>=0:!chosen.length
const chip=osvButton("pf-chip osv-count"+(on?" is-on":"")+(row.id&&!row.count?" is-empty":""),row.label,row.id?"osint-"+row.icon:"osint-radar",{"aria-pressed":String(on),"data-type":row.id,title:row.id?(on?"Hide ":"Show only ")+row.label.toLowerCase()+". Click more types to combine them.":"Show every type"})
if(row.id)chip.firstChild.classList.add("osg-ink-"+row.id)
chip.appendChild(osvEl("span","osv-count-number",String(row.id?row.total:row.total)))
box.appendChild(chip)
})
box.onclick=(event)=>{const chip=event.target.closest("[data-type]");if(!chip)return;const type=chip.dataset.type;osvSetFilter({type:"",types:type?osvToggleIn(osvState.filters.types,type):[]});const again=osvState.dom.counts.querySelector('[data-type="'+type+'"]');if(again)again.focus()}
}
function osvRenderBanners(){
const dom=osvState.dom
osvClear(dom.banners)
osvState.access.blocks.forEach((block)=>{
const banner=osvEl("div","osv-banner is-"+block.tone,"",{role:block.tone==="bad"?"alert":"status"})
banner.appendChild(osvIcon(block.icon))
const text=osvEl("div","osv-banner-text")
text.appendChild(osvEl("strong","",block.title))
text.appendChild(osvEl("span","",block.text))
banner.appendChild(text)
if(block.action){
const disabled=block.action==="authorize"&&!osvState.access.canManage
const button=osvButton("pf-button"+(block.tone==="bad"||block.action==="authorize"?" pf-button-primary":""),block.actionLabel,"",{"data-block":block.action,disabled:disabled?true:false,title:disabled?oscManageReason(osvState.access):false})
banner.appendChild(button)
}
dom.banners.appendChild(banner)
})
dom.banners.classList.toggle("is-hidden",!osvState.access.blocks.length)
dom.banners.onclick=(event)=>{
const button=event.target.closest("[data-block]")
if(!button||button.disabled)return
if(button.dataset.block==="authorize")osvAuthorizeOpen()
if(button.dataset.block==="scope")osvGoForm("scope")
}
}
function osvOpenSecurity(){
if(typeof openSettingsTab==="function"){openSettingsTab("security",{focus:"#setEncToggle"});return}
if(typeof goToPage==="function")goToPage("settings")
}
function osvGoForm(section){if(typeof osvState.options.onForm==="function")osvState.options.onForm(section||"")}
function osvRailSection(title){
const section=osvEl("div","osv-rail-section","",{role:"group","aria-label":title})
section.appendChild(osvEl("div","osv-rail-title",title))
return section
}
function osvRailItem(label,count,on,attributes,lead){
const button=osvEl("button","osv-rail-item"+(on?" is-on":"")+(count===0&&!on?" is-empty":""),"",Object.assign({type:"button","aria-pressed":String(!!on)},attributes))
if(lead)button.appendChild(lead)
button.appendChild(osvEl("span","osv-rail-label",label))
if(count!==null&&count!==undefined)button.appendChild(osvEl("span","osv-rail-count",String(count)))
return button
}
function osvRenderRail(){
const rail=osvState.dom&&osvState.dom.rail
if(!rail||!osvState.view)return
const keep=rail.scrollTop
const focused=document.activeElement&&rail.contains(document.activeElement)?[document.activeElement.dataset.filter,document.activeElement.dataset.value]:null
osvClear(rail)
const now=Date.now(),filters=osvState.filters
const head=osvEl("div","osv-rail-head")
head.appendChild(osvEl("span","osv-rail-heading","Filters"))
const close=osvButton("pf-icon-button osv-rail-close","","close",{"aria-label":"Close filters"})
close.addEventListener("click",()=>osvRailToggle(false))
head.appendChild(close)
rail.appendChild(head)
const facets=oscFacets(osvState.items,filters,now)
if(facets.sources.length){
const kinds=osvRailSection("Type")
oscTypeRows(osvState.items,filters,now).filter((row)=>row.id).forEach((row)=>{const lead=osvIcon("osint-"+row.icon);lead.classList.add("osg-ink-"+row.id);kinds.appendChild(osvRailItem(row.label,row.total,filters.types.indexOf(row.id)>=0,{"data-filter":"types","data-value":row.id},lead))})
if(kinds.children.length>1)rail.appendChild(kinds)
const sources=osvRailSection("Source")
facets.sources.forEach((row)=>{const lead=osvEl("span","pf-src-dot "+oscSourceClass(row.id),"",{"aria-hidden":"true"});sources.appendChild(osvRailItem(row.label,row.count,filters.sources.indexOf(row.id)>=0,{"data-filter":"sources","data-value":row.id},lead))})
rail.appendChild(sources)
}
const confidence=osvRailSection("Confidence")
facets.confidence.forEach((row)=>{const lead=osvEl("span","osv-conf is-"+row.id);lead.appendChild(osvEl("span","osv-conf-dot","",{"aria-hidden":"true"}));confidence.appendChild(osvRailItem(row.label,row.count,filters.confidence.indexOf(row.id)>=0,{"data-filter":"confidence","data-value":row.id},lead))})
rail.appendChild(confidence)
if(facets.origins.some((row)=>row.count)||filters.origins.length){
const origins=osvRailSection("Origin of links")
facets.origins.forEach((row)=>{const lead=osvEl("i","osg-line osg-line-"+row.id,"",{"aria-hidden":"true"});origins.appendChild(osvRailItem(row.label,row.count,filters.origins.indexOf(row.id)>=0,{"data-filter":"origins","data-value":row.id,title:"Items that have a link of this kind. The graph shows only these links."},lead))})
rail.appendChild(origins)
}
const review=osvRailSection("Review state")
facets.review.forEach((row)=>review.appendChild(osvRailItem(row.label,row.count,filters.review===row.id,{"data-filter":"review","data-value":row.id})))
rail.appendChild(review)
const seen=osvRailSection("Seen")
OSC_SEEN.forEach((row)=>seen.appendChild(osvRailItem(row.label,null,filters.seen===row.id,{"data-filter":"seen","data-value":row.id})))
rail.appendChild(seen)
const active=oscActiveFilterCount(filters)
const foot=osvEl("div","osv-rail-foot")
const clear=osvButton("pf-link osv-rail-clear",active?"Clear filters ("+active+")":"Clear filters","",{disabled:active?false:true})
clear.addEventListener("click",()=>osvClearFilters())
foot.appendChild(clear)
rail.appendChild(foot)
rail.onclick=(event)=>{
const item=event.target.closest("[data-filter]")
if(!item)return
const kind=item.dataset.filter,value=item.dataset.value
if(kind==="types")osvSetFilter({type:"",types:osvToggleIn(osvState.filters.types,value)})
else if(kind==="sources")osvSetFilter({sources:osvToggleIn(osvState.filters.sources,value)})
else if(kind==="confidence")osvSetFilter({confidence:osvToggleIn(osvState.filters.confidence,value)})
else if(kind==="origins")osvSetFilter({origins:osvToggleIn(osvState.filters.origins,value)})
else if(kind==="review")osvSetFilter({review:value})
else if(kind==="seen")osvSetFilter({seen:value})
}
rail.onkeydown=(event)=>{
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return
const items=Array.from(rail.querySelectorAll(".osv-rail-item")),position=items.indexOf(document.activeElement)
if(position<0)return
event.preventDefault()
items[Math.max(0,Math.min(items.length-1,position+(event.key==="ArrowDown"?1:-1)))].focus()
}
rail.scrollTop=keep
if(focused){const again=Array.from(rail.querySelectorAll("[data-filter]")).find((item)=>item.dataset.filter===focused[0]&&item.dataset.value===focused[1]);if(again)again.focus()}
}
function osvRailToggle(force){
osvState.railOpen=force===undefined?!osvState.railOpen:!!force
if(!osvState.root)return
osvState.root.classList.toggle("is-rail-open",osvState.railOpen)
osvRenderFilterButton()
if(osvState.railOpen){const first=osvState.dom.rail.querySelector(".osv-rail-item.is-on,.osv-rail-item");if(first)first.focus()}
else if(osvState.dom.filterButton)osvState.dom.filterButton.focus()
}
function osvModes(){return OSC_MODES.filter((mode)=>mode.builtIn||osvPanes[mode.id])}
function osvRenderTabs(){
const dom=osvState.dom
osvClear(dom.tabs)
const modes=osvModes()
if(!modes.some((mode)=>mode.id===osvState.mode))osvState.mode=modes.length?modes[0].id:"table"
modes.forEach((mode)=>{
const on=mode.id===osvState.mode
const key=OSC_MODES.findIndex((item)=>item.id===mode.id)+1
const tab=osvButton("osv-tab"+(on?" is-on":""),mode.label,"osint-"+mode.icon,{role:"tab","aria-selected":String(on),tabindex:on?"0":"-1","data-mode":mode.id,id:"osvTab-"+mode.id,"aria-controls":"osvPane-"+mode.id,title:mode.label+" ("+key+")"})
dom.tabs.appendChild(tab)
})
dom.tabs.onclick=(event)=>{const tab=event.target.closest("[data-mode]");if(tab)osvSetMode(tab.dataset.mode,true)}
dom.tabs.onkeydown=(event)=>{
if(event.key!=="ArrowRight"&&event.key!=="ArrowLeft"&&event.key!=="Home"&&event.key!=="End")return
event.preventDefault()
const list=osvModes().map((mode)=>mode.id),position=list.indexOf(osvState.mode)
const next=event.key==="Home"?list[0]:event.key==="End"?list[list.length-1]:list[(position+(event.key==="ArrowRight"?1:-1)+list.length)%list.length]
osvSetMode(next,true)
}
}
function osvSetMode(mode,focus){
if(!osvModes().some((item)=>item.id===mode))return false
const changed=osvState.mode!==mode
osvState.mode=mode
if(changed&&!osvState.detailRef)osvState.selected=new Set()
osvRenderTabs()
if(changed&&osvState.view)osvRenderHead()
osvSyncSearchMode()
osvRenderBulk()
osvRenderPane()
if(changed&&typeof osvState.options.onMode==="function")osvState.options.onMode(mode)
if(focus){const tab=osvState.dom.tabs.querySelector('[data-mode="'+mode+'"]');if(tab)tab.focus()}
return true
}
function osvPaneContext(){
const narrowed=oscActiveFilterCount(Object.assign({},osvState.filters,{text:""}))>0
return {targetId:osvState.targetId,view:osvState.view,merged:osvState.merged,byRef:osvState.byRef,entities:osvState.filtered,allowed:narrowed?new Set(osvState.shown.map((entity)=>entity.ref)):null,matches:osvState.matches,filters:osvState.filters,reveal:osvState.reveal,access:osvState.access,selected:Array.from(osvState.selected),maxNodes:osvState.maxNodes,call:osvCall,reload:osvReload,loadMore:(count)=>{osvState.maxNodes=count;return osvLoad()},clearFilters:()=>osvClearFilters(),openDetail:(ref)=>osvDetailOpen(ref),closeDetail:()=>{if(osvState.detailRef)osvDetailClose()},select:(ref)=>osvSelectOnly(ref),selectMany:(refs)=>osvSelectMany(refs),importFile:(file)=>osvImportOpen(file),element:osvEl,icon:osvIcon}
}
function osvRenderPane(){
const dom=osvState.dom
if(!dom||!osvState.view)return
osvState.nodes=new Map()
const mode=osvState.mode,total=osvState.items.length,shown=osvState.filtered.length
dom.tabbar.classList.toggle("is-hidden",mode!=="table")
dom.result.textContent=total?(shown===total?oscPlural(total,"item"):shown+" of "+oscPlural(total,"item"))+(osvState.view.truncated?", the profile holds more than are shown":""):""
osvClear(dom.tools)
Array.from(dom.panes.children).forEach((child)=>{if(!child.dataset.pane||!osvPanes[child.dataset.pane])child.remove();else child.classList.add("is-hidden")})
const empty=!oscHasData(osvState.items)&&!oscActiveFilterCount(osvState.filters)
if(mode==="table"||empty){
const pane=osvEl("div","osv-pane osv-pane-"+mode,"",{role:"tabpanel",id:"osvPane-"+mode,"aria-labelledby":"osvTab-"+mode})
dom.panes.appendChild(pane)
if(empty){dom.tabbar.classList.add("is-hidden");pane.appendChild(osvEmptyNoData());return}
if(!shown){pane.appendChild(osvEmpty("osint-filter","Nothing matches these filters","Change or clear the filters to see the "+oscPlural(total,"item")+" of this target.",[{label:"Clear filters",primary:true,run:()=>{osvClearFilters();osvFocusSearch()}}]));return}
if(typeof osvTableRender==="function")osvTableRender(pane,dom.tools)
return
}
const spec=osvPanes[mode]
let host=osvState.paneHosts[mode]
if(!host||!dom.panes.contains(host)){
host=osvEl("div","osv-pane osv-pane-"+mode,"",{role:"tabpanel",id:"osvPane-"+mode,"aria-labelledby":"osvTab-"+mode,"data-pane":mode})
dom.panes.appendChild(host)
osvState.paneHosts[mode]=host
osvState.paneMounted[mode]=false
}
host.classList.remove("is-hidden")
try{
if(!osvState.paneMounted[mode]){osvState.paneMounted[mode]=true;if(typeof spec.mount==="function")spec.mount(host,osvPaneContext(),dom.tools)}
if(typeof spec.refresh==="function")spec.refresh(host,osvPaneContext(),dom.tools)
}catch(error){
if(typeof console!=="undefined")console.warn("OSINT pane "+mode+" failed",error)
osvClear(host)
host.appendChild(osvEmpty("warning","This view could not be shown","",[]))
}
}
function osvEmptyNoData(){
const view=osvState.view,access=osvState.access
const name=view.target.name||"this target"
const writeReason=oscWriteReason(access),collectReason=oscCollectReason(access)
const hint=view.target.kind==="host"?" This profile is a host. OSINT fits an organization best: change the type in the profile header if this target is a company.":""
const box=osvEmpty("osint-graph","Nothing to map for "+name+" yet","People, emails, domains, hosts, loot and findings of this target appear here as one graph."+hint,[{label:"Quick add",icon:"osint-quick-add",primary:true,disabled:!!writeReason,title:writeReason||"Type what you know, one line at a time (A)",run:()=>osvQuickOpen()},{label:"Import output",icon:"upload",disabled:!!collectReason||typeof tgtImpOpen!=="function",title:collectReason||"Import the output of a tool you ran",run:osvImportOpen},{label:"Run tool",icon:"play",disabled:!!collectReason,title:collectReason||"Stage an OSINT tool in the terminal",run:()=>{const button=osvState.dom.panes.querySelector(".osv-empty-actions .osv-empty-run");osvRunToolOpen(button||osvState.dom.head,null)}}].concat(typeof LoyaOsintLayers!=="undefined"&&LoyaOsintLayers.demoItems().some((item)=>item.id==="demo-load")?[{label:"Load demo",icon:"osint-graph",title:"Add the fictional profile Demo: Northwind Labs to see how a filled graph looks",run:()=>LoyaOsintLayers.demoRun("demo-load")}]:[]))
const runButton=box.querySelectorAll(".osv-empty-actions button")[2]
if(runButton)runButton.classList.add("osv-empty-run")
const steps=osvEl("ol","osv-empty-steps")
;[["Quick add","type a name, an email or a domain and press Enter"],["Import output","load the result file of theHarvester, subfinder, Nmap and other tools"],["Run tool","stage a tool in the terminal, then import what it found"]].forEach((pair)=>{const item=osvEl("li","osv-empty-step");item.append(osvEl("strong","",pair[0]),osvEl("span","",pair[1]));steps.appendChild(item)})
box.insertBefore(steps,box.querySelector(".osv-empty-actions"))
return box
}
function osvRegisterNode(ref,node){osvState.nodes.set(ref,node)}
function osvSyncSelection(){
osvState.nodes.forEach((node,ref)=>{
const on=osvState.selected.has(ref)
node.classList.toggle("is-selected",on)
node.setAttribute("aria-selected",String(on))
node.classList.toggle("is-open",ref===osvState.detailRef)
const box=node.querySelector(".osv-pick")
if(box)box.checked=on
})
osvRenderBulk()
if(typeof osvTableSyncHead==="function")osvTableSyncHead()
}
function osvOrderedRefs(){
if(osvState.mode==="table"&&typeof osvTableRefs==="function")return osvTableRefs()
return Array.from(osvState.nodes.keys())
}
function osvPick(ref,mode){
osvState.selected=oscSelect(osvState.selected,osvOrderedRefs(),ref,mode,osvState.anchor)
if(mode!=="range")osvState.anchor=ref
osvState.focusRef=ref
osvSyncSelection()
}
function osvSelectOnly(ref){
if(!osvState.byRef.has(ref))return
osvState.selected=new Set([ref])
osvState.anchor=ref
osvState.focusRef=ref
osvSyncSelection()
}
function osvSelectMany(refs){
const list=(refs||[]).filter((ref)=>osvState.byRef.has(ref))
osvState.selected=new Set(list)
osvState.anchor=list.length?list[list.length-1]:""
osvSyncSelection()
}
function osvActivate(ref,event){
if(event&&(event.ctrlKey||event.metaKey)){osvPick(ref,"toggle");return}
if(event&&event.shiftKey){osvPick(ref,"range");return}
osvPick(ref,"single")
osvDetailOpen(ref)
}
function osvClearSelection(){
osvState.selected=new Set()
osvSyncSelection()
}
function osvSelectAll(){
osvState.selected=new Set(osvState.filtered.filter((entity)=>!entity.root).map((entity)=>entity.ref))
osvSyncSelection()
}
function osvFocusRef(ref){
const node=osvState.nodes.get(ref)
if(!node)return false
osvState.nodes.forEach((other)=>{other.tabIndex=other===node?0:-1})
osvState.focusRef=ref
node.focus()
return true
}
function osvFocusFirst(){
const first=osvState.focusRef&&osvState.nodes.has(osvState.focusRef)?osvState.focusRef:osvState.nodes.keys().next().value
if(first)osvFocusRef(first)
}
function osvFocusSearch(){
const input=osvState.dom&&osvState.dom.head.querySelector(".osv-search input")
if(input){input.focus();input.select()}
}
function osvRenderBulk(){
const bar=osvState.dom&&osvState.dom.bulk
if(!bar||!osvState.view)return
const refs=Array.from(osvState.selected)
bar.classList.toggle("is-hidden",!refs.length||osvState.mode!=="table")
if(bar.classList.contains("is-hidden")){osvClear(bar);return}
const held=document.activeElement&&bar.contains(document.activeElement)?document.activeElement.dataset.bulk:""
osvClear(bar)
const reason=oscWriteReason(osvState.access),manage=oscManageReason(osvState.access)
const real=osvReal(refs)
const needs=real.filter((ref)=>osvState.byRef.get(ref).review).length
const none=real.length?"":"Loot, services and report findings are changed where they live, not here"
bar.appendChild(osvEl("span","osv-bulk-count",refs.length+" selected"))
const make=(id,label,icon,extra,disabled,title)=>{const button=osvButton("pf-button "+(extra||""),label,icon,{"data-bulk":id,disabled:disabled?true:false,title:title||false});bar.appendChild(button);return button}
make("keep",needs?"Keep ("+needs+")":"Keep","check","",!!reason||!needs,reason||(needs?"Mark the selected results as checked":"Nothing in the selection needs review"))
make("confidence",real.length&&real.length<refs.length?"Set confidence ("+real.length+")":"Set confidence","gauge","",!!reason||!real.length,reason||none)
make("delete",real.length&&real.length<refs.length?"Delete ("+real.length+")":"Delete","trash","pf-button-danger",!!manage||!real.length,manage||none)
bar.appendChild(osvEl("span","osv-spacer"))
if(refs.length<osvState.filtered.length)make("all","Select all "+osvState.filtered.length,"","pf-button-ghost",false,"")
make("clear","Clear selection","close","pf-button-ghost",false,"")
bar.onclick=(event)=>{
const button=event.target.closest("[data-bulk]")
if(!button||button.disabled)return
const id=button.dataset.bulk,picked=osvReal(Array.from(osvState.selected))
if(id==="keep")osvKeep(picked.filter((ref)=>osvState.byRef.get(ref).review))
if(id==="confidence")osvConfidenceMenu(button,picked)
if(id==="delete")osvDelete(picked)
if(id==="all")osvSelectAll()
if(id==="clear")osvClearSelection()
}
if(held){const again=bar.querySelector('[data-bulk="'+held+'"]');if(again&&!again.disabled)again.focus()}
}
function osvHistoryOpen(){
if(typeof LoyaProfileCard==="undefined"||typeof LoyaOsintTimeline==="undefined"||!osvState.view)return null
const body=osvEl("div","osv-history-card")
const context=Object.assign(osvPaneContext(),{openDetail:(ref)=>{card.close("api");return osvDetailOpen(ref)},select:(ref)=>osvSelectOnly(ref)})
const card=LoyaProfileCard.open({title:"History",subtitle:osvState.view.target.name,icon:"clock",size:"lg",body,actions:[{id:"close",label:"Close",kind:"primary"}],onAction:(id,opened)=>{opened.close("api")},onClose:()=>LoyaOsintTimeline.unmount()})
LoyaOsintTimeline.mount(body,context)
LoyaOsintTimeline.refresh(body,context)
return card
}
function osvImportOpen(file){
const reason=oscCollectReason(osvState.access)
if(reason){osvToast(reason,"error");return}
if(typeof tgtImpOpen!=="function")return
tgtImpOpen(typeof File!=="undefined"&&file instanceof File?file:null,{destination:"profile",targetId:osvState.targetId})
const popover=document.getElementById("tgtPopover")
if(!popover||typeof MutationObserver!=="function")return
const parent=popover.parentNode
const watcher=new MutationObserver(()=>{if(document.contains(popover))return;watcher.disconnect();if(osvIsMounted())osvReload(true)})
watcher.observe(parent,{childList:true})
}
function osvExport(mode){
const run=()=>osvCall("export_csv",[osvState.targetId,mode]).then((result)=>{
const text=result&&typeof result==="object"?result.text:null
if(typeof text!=="string"||!text){osvToast("There is nothing to export","error");return}
if(typeof navigator==="undefined"||!navigator.clipboard||!navigator.clipboard.writeText){osvToast("The clipboard is not available in this window","error");return}
const rows=Number(result.rows)
return navigator.clipboard.writeText(text).then(()=>osvToast((isFinite(rows)?oscPlural(rows,"row"):"The rows")+" copied as CSV, personal data "+(mode==="full"?"in full":"masked")))
}).catch((error)=>osvFail(error,"The export failed"))
if(mode!=="full"){run();return}
const body=osvEl("div","osv-confirm")
body.appendChild(osvEl("p","pf-confirm-text","The clipboard will hold names, email addresses, phone numbers and handles in full. It leaves the encrypted database, so you are responsible for where it goes."))
body.appendChild(osvEl("p","pf-confirm-text","The export is written to the audit log."))
osvConfirm("Copy personal data in full?",body,"Copy in full",true).then((yes)=>{if(yes)run()})
}
function osvEraseOpen(){
const reason=oscManageReason(osvState.access)
if(reason){osvToast(reason,"error");return}
if(typeof LoyaProfileCard==="undefined")return
const name=osvState.view.target.name
const body=osvEl("div","osv-form")
body.appendChild(osvEl("p","osv-form-text","This removes every OSINT value and record of this profile for good: people, emails, accounts, domains found by tools, links, history, held results, the raw tool output kept as evidence, the credentials OSINT imports sent to Loot, the recorded authorization and the scope override entries of this profile. It does not go to the Recycle Bin."))
body.appendChild(osvEl("p","osv-form-text","Backups made before today still hold the data until they are rotated."))
const input=osvEl("input","pf-input","",{type:"text",autocomplete:"off",spellcheck:"false",maxlength:"300"})
body.appendChild(osvField("Type the profile name to confirm",input,name))
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
body.appendChild(error)
LoyaProfileCard.open({title:"Erase OSINT data",subtitle:name,icon:"trash",size:"sm",body,actions:[{id:"cancel",label:"Cancel"},{id:"erase",label:"Erase",kind:"danger"}],onAction:(id,card)=>{
if(id!=="erase")return
if(input.value.trim()!==name.trim()){error.textContent="The name does not match";error.classList.remove("is-hidden");input.focus();return}
card.setBusy(true)
osvCall("erase",[osvState.targetId,input.value]).then((result)=>{card.close("api");osvToast(result&&result.note?"OSINT data erased. "+oscErrorText(result.note,""):"OSINT data erased");osvState.selected=new Set();osvState.detailRef="";osvState.detail=null;osvReload(true)}).catch((failure)=>{card.setBusy(false);error.textContent=oscErrorText(failure,"The data could not be erased");error.classList.remove("is-hidden")})
}})
}
function osvToolsApi(){return typeof LoyaTools!=="undefined"&&LoyaTools&&typeof LoyaTools.launch==="function"?LoyaTools:null}
function osvRunToolOpen(anchor,ref){
const reason=oscCollectReason(osvState.access)
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
const api=osvToolsApi()
if(!api){osvToast("The Tools library is not ready yet","error");return Promise.resolve(false)}
const entity=ref?osvState.byRef.get(ref):null
const subjects=entity?[oscToolSubject(entity)].filter(Boolean):oscToolSubjects(osvState.view)
if(!subjects.length){osvToast(entity?"No OSINT tool takes this kind of entity":"Add a domain to this profile first","error");return Promise.resolve(false)}
if(entity&&!subjects[0].safe){osvToast(oscToolArguments("",subjects[0]).error,"error");return Promise.resolve(false)}
const targetId=osvState.targetId
return Promise.resolve(typeof api.load==="function"?api.load(false):null).then(()=>{
if(osvState.targetId!==targetId||!document.contains(anchor))return false
const subject=subjects[0]
const tools=oscToolsFor(api.list(),subject)
if(!tools.length){osvToast("No OSINT tool in the Tools library takes a "+subject.element.toLowerCase(),"error");return false}
const shown=entity?oscDisplayLabel(entity,osvState.reveal)||subject.element:subject.value
const items=[{title:"Run on "+shown}].concat(tools.map((tool)=>({id:tool.id,label:tool.name,icon:"play",disabled:!tool.installed,reason:tool.installed?"":"Not installed. Open the Tools tab to set it up."})))
if(!entity&&subjects.length>1)items.push({separator:true},{title:"Other domains: open the entity and use Run tool there"})
osvMenu(anchor,items,"Run tool",(id)=>osvRunTool(id,subject))
return true
}).catch((error)=>{osvFail(error,"The Tools library could not be loaded");return false})
}
function osvRunTool(toolId,subject){
const api=osvToolsApi()
const reason=oscCollectReason(osvState.access)
if(!api||reason){osvToast(reason||"The Tools library is not ready yet","error");return Promise.resolve(null)}
const tool=oscToolsFor(api.list(),subject).find((item)=>item.id===toolId)
if(!tool)return Promise.resolve(null)
const filled=oscToolArguments(tool.arguments,subject)
if(!filled.ok){osvToast(filled.error,"error");return Promise.resolve(null)}
return Promise.resolve(api.launch(tool.id,{via:"osint",arguments:filled.arguments,stage:true})).then((result)=>{if(result&&result.staged)osvToast(tool.name+" is staged in the terminal. Check the line, then press Enter.");return result})
}
function osvMonitorOpen(anchor){
const targetId=osvState.targetId
return osvCall("monitors",[targetId]).then((raw)=>{
if(osvState.targetId!==targetId||!document.contains(anchor))return false
const rows=oscList(raw&&raw.items).filter((row)=>row&&typeof row==="object").slice(0,12)
const items=[{title:rows.length?"Schedules that feed this profile":"No schedule feeds this profile yet"}]
rows.forEach((row)=>items.push({title:oscText(row.name)+(row.enabled?"":" (off)")+(row.when?", "+oscText(row.when):"")}))
const total=oscCount(raw&&raw.total)
if(total>rows.length)items.push({title:"and "+(total-rows.length)+" more"})
const reason=oscCollectReason(osvState.access)
items.push({separator:true},{id:"new",label:"New monitor chain...",icon:"chain",disabled:!!reason,reason},{id:"chains",label:"Open Chains",icon:"chain"})
osvMenu(anchor,items,"Monitor",(id)=>{if(id==="new")osvMonitorNew();else if(typeof goToPage==="function")goToPage("chains")})
return true
}).catch((error)=>{osvFail(error,"The monitors could not be loaded");return false})
}
function osvMonitorNew(){
const reason=oscCollectReason(osvState.access)
if(reason){osvToast(reason,"error");return Promise.resolve(false)}
if(typeof bridgeCall!=="function"||typeof goToPage!=="function")return Promise.resolve(false)
const name=("OSINT watch: "+(osvState.view.target.name||"profile")).slice(0,120)
const body=osvEl("div","osv-confirm")
body.appendChild(osvEl("p","pf-confirm-text","A copy of the built-in chain \"OSINT domain watch\" is added to your chains as \""+name+"\" and opens in the chain editor. It lists the subdomains of {Domain} and sends new names to the OSINT review of the live profile."))
body.appendChild(osvEl("p","pf-confirm-text","Nothing runs now. To watch on a timetable, set this profile live, add a time on the Schedule trigger and approve the schedule yourself."))
return osvConfirm("Create a monitor chain?",body,"Create chain",false).then((yes)=>{
if(!yes)return false
return bridgeCall("flows.create_from_demo",[OSC_MONITOR_DEMO,name]).then((result)=>{
const chainId=result&&result.playbook_id
if(typeof acInvalidateCallers==="function")acInvalidateCallers()
return Promise.resolve(goToPage("chains")).then(()=>typeof chainsRefreshList==="function"?chainsRefreshList():null).then(()=>typeof chainsFlowRefreshIndex==="function"?chainsFlowRefreshIndex():null).then(()=>{if(typeof chainsOpenChain==="function")return chainsOpenChain(chainId);return null}).then(()=>{osvToast("Monitor chain created. Review it, then add a timetable on its Schedule trigger.");return true})
}).catch((error)=>{osvFail(error,"The monitor chain could not be created");return false})
})
}
function osvConfirm(message,bodyNode,okLabel,danger){
if(typeof appConfirm!=="function")return Promise.resolve(false)
const pending=appConfirm(message,{okLabel:okLabel||"OK",danger:!!danger,bodyHtml:bodyNode?'<div class="osv-confirm-slot"></div>':""})
if(bodyNode){const slots=document.querySelectorAll(".confirm-overlay .osv-confirm-slot");if(slots.length)slots[slots.length-1].appendChild(bodyNode)}
return pending
}
function osvField(label,control,hint){
const row=osvEl("label","osv-field")
row.appendChild(osvEl("span","osv-field-label",label))
row.appendChild(control)
if(hint)row.appendChild(osvEl("span","osv-field-hint",hint))
return row
}
function osvAuthorizeOpen(){
const reason=oscManageReason(osvState.access)
if(reason){osvToast(reason,"error");return}
if(typeof LoyaProfileCard==="undefined")return
const current=osvState.view.authorization
const body=osvEl("div","osv-form")
body.appendChild(osvEl("p","osv-form-text","Record who allowed public-source collection on this target. Imports and tool results are refused without it. Recording and changing it is written to the audit log."))
const project=osvEl("select","pf-select","",{"aria-label":"Project",disabled:true})
project.appendChild(osvEl("option","","Loading projects...",{value:""}))
const reference=osvEl("input","pf-input","",{type:"text",maxlength:"120",placeholder:"For example SOW-2026-014",autocomplete:"off",spellcheck:"false"})
reference.value=current.reference
const until=osvEl("input","pf-input","",{type:"date"})
until.value=/^\d{4}-\d{2}-\d{2}/.test(current.valid_until)?current.valid_until.slice(0,10):""
const today=new Date()
until.min=today.getFullYear()+"-"+String(today.getMonth()+1).padStart(2,"0")+"-"+String(today.getDate()).padStart(2,"0")
body.appendChild(osvField("Project",project,"The engagement this target belongs to"))
body.appendChild(osvField("Authorization reference",reference,"The document that allows the test: statement of work, contract or ticket"))
body.appendChild(osvField("Valid until",until,"Collection stops after this date. At most five years ahead."))
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
body.appendChild(error)
const card=LoyaProfileCard.open({title:"Record authorization",subtitle:osvState.view.target.name,icon:"osint-authorized",size:"sm",body,actions:(current.project_uid?[{id:"clear",label:"Remove the authorization",kind:"link"}]:[]).concat([{id:"cancel",label:"Cancel"},{id:"save",label:"Record",kind:"primary"}]),onAction:(id,opened)=>{
if(id==="clear"){osvConfirm("Remove the authorization?",null,"Remove",true).then((yes)=>{if(!yes)return;opened.setBusy(true);osvCall("authorize",[osvState.targetId,"","",""]).then(()=>{opened.close("api");osvToast("Authorization removed");osvReload(true)}).catch((failure)=>{opened.setBusy(false);error.textContent=oscErrorText(failure,"The authorization could not be removed");error.classList.remove("is-hidden")})});return}
if(id!=="save")return
const problem=!project.value?"Choose the project":!reference.value.trim()?"Type the authorization reference":!until.value?"Choose the date the authorization ends":until.value<until.min?"The end date is in the past":""
error.textContent=problem
error.classList.toggle("is-hidden",!problem)
if(problem)return
opened.setBusy(true)
osvCall("authorize",[osvState.targetId,project.value,reference.value.trim(),until.value]).then(()=>{opened.close("api");osvToast("Authorization recorded");osvReload(true)}).catch((failure)=>{opened.setBusy(false);error.textContent=oscErrorText(failure,"The authorization could not be recorded");error.classList.remove("is-hidden")})
}})
const load=typeof bridgeCall==="function"?bridgeCall("projects.list",[false,false]):Promise.reject(new Error("bridge missing"))
load.then((rows)=>{
if(!card.isOpen())return
osvClear(project)
const list=(Array.isArray(rows)?rows:[]).filter((row)=>row&&row.uid&&!row.archived)
project.appendChild(osvEl("option","",list.length?"Choose a project":"No project in this workspace yet",{value:""}))
list.forEach((row)=>project.appendChild(osvEl("option","",String(row.name||row.uid),{value:String(row.uid)})))
project.disabled=!list.length
if(current.project_uid&&list.some((row)=>String(row.uid)===current.project_uid))project.value=current.project_uid
if(!list.length){error.textContent="Create a project for this engagement first, then record the authorization.";error.classList.remove("is-hidden")}
}).catch((failure)=>{if(!card.isOpen())return;osvClear(project);project.appendChild(osvEl("option","","Projects could not be loaded",{value:""}));error.textContent=oscErrorText(failure,"Projects could not be loaded");error.classList.remove("is-hidden")})
}
function osvNoticeCheck(){
const view=osvState.view
if(!view||view.notice.acknowledged||typeof LoyaProfileCard==="undefined")return
const key=osvWorkspaceId()||"default"
if(osvNoticeSeen.has(key)||osvState.noticeOpen)return
osvState.noticeOpen=true
const body=osvEl("div","osv-form")
body.appendChild(osvEl("p","osv-notice-lead",OSC_NOTICE))
const list=osvEl("ul","osv-notice-list")
;["Encryption at rest is required. Without it this view is read only.","Collecting needs a recorded authorization for the target.","Every tool result waits for your review before it counts as checked.","Personal mailboxes, personal accounts and locations are held, not stored, unless you keep them with a reason.","Names, emails, phones and handles are masked on screen and in exports until you choose otherwise."].forEach((line)=>list.appendChild(osvEl("li","",line)))
body.appendChild(list)
body.appendChild(osvEl("p","osv-form-text","Your confirmation is written to the audit log once per workspace."))
let confirmed=false
LoyaProfileCard.open({title:"Before you use the OSINT view",icon:"osint-radar",size:"md",closeOnBackdrop:false,body,actions:[{id:"back",label:"Back to the form"},{id:"ack",label:"I understand",kind:"primary"}],initialFocus:'[data-action="ack"]',onAction:(id,card)=>{
if(id==="ack"){confirmed=true;osvNoticeSeen.add(key);osvCall("notice_ack",[osvWorkspaceId()]).catch(()=>{});card.close("api");return}
card.close("api")
},onClose:()=>{osvState.noticeOpen=false;if(!confirmed)osvGoForm("")}})
}
function osvModalOpen(){
return !!(document.querySelector(".confirm-overlay,.pf-popover")||(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())||document.getElementById("appModalBackdrop")||document.getElementById("tgtPopover"))
}
function osvEscape(){
if(typeof ogsEscape==="function"&&osvState.mode==="graph"&&ogsEscape())return true
if(typeof oglEscape==="function"&&osvState.mode==="graph"&&oglEscape())return true
if(typeof ogoEscape==="function"&&osvState.mode==="graph"&&ogoEscape())return true
if(osvState.quick.open&&typeof osvQuickClose==="function"){osvQuickClose();return true}
if(osvState.review.open){osvReviewToggle(false);return true}
if(osvState.railOpen){osvRailToggle(false);return true}
if(osvState.detailRef){osvDetailClose();return true}
if(osvState.selected.size){osvClearSelection();return true}
if(oscActiveFilterCount(osvState.filters)){osvClearFilters();return true}
return false
}
function osvKeydown(event){
if(!osvIsMounted()||osvState.root.offsetParent===null||!osvState.view)return
if(osvModalOpen())return
const active=document.activeElement
const typing=!!active&&(/^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName)||active.isContentEditable)
const key=event.key,command=event.ctrlKey||event.metaKey
const take=()=>{event.preventDefault();event.stopPropagation()}
if(command&&!event.shiftKey&&(key==="f"||key==="F")){take();osvFocusSearch();return}
if(command&&!event.shiftKey&&(key==="s"||key==="S")){take();return}
if(event.altKey&&!command&&(key==="ArrowDown"||key==="ArrowUp"||/^[1-8]$/.test(key))){event.stopPropagation();return}
if(key==="F2"){event.stopPropagation();return}
if(key==="Escape"){if(event.defaultPrevented)return;osvEscape();take();return}
if(command&&(key==="a"||key==="A")&&!typing&&osvState.mode==="table"){take();osvSelectAll();return}
if(typing||command||event.altKey)return
if(key==="/"){take();osvFocusSearch();return}
if(/^[1-2]$/.test(key)){const mode=OSC_MODES[Number(key)-1];if(mode&&osvSetMode(mode.id,true))take();return}
if(key==="g"||key==="G"){if(osvSetMode("graph",true))take();return}
if(key==="t"||key==="T"){if(osvSetMode("table",true))take();return}
if(key==="a"||key==="A"){take();osvQuickOpen();return}
if(key==="r"||key==="R"){take();osvReviewToggle();return}
if(key==="n"||key==="N"){if(osvState.mode==="graph"&&typeof LoyaOsintStudio!=="undefined"&&LoyaOsintStudio.openComposer()){take()}return}
if(key==="Delete"&&osvState.mode==="table"&&osvReal(Array.from(osvState.selected)).length&&!oscManageReason(osvState.access)){take();osvDelete(osvReal(Array.from(osvState.selected)))}
}
function osvRegisterPane(id,spec){
if(!OSC_MODES.some((mode)=>mode.id===id&&!mode.builtIn)||!spec||typeof spec!=="object")return false
osvPanes[id]=spec
if(osvIsMounted()&&osvState.view){osvRenderTabs();if(osvState.mode===id)osvRenderPane()}
return true
}
const LoyaOsintView={mount:osvMount,unmount:()=>osvUnmount(false),hide:()=>osvUnmount(true),refresh:()=>osvLoad(),registerPane:osvRegisterPane,takeChanged:osvTakeChanged,isMounted:osvIsMounted,setMode:(mode)=>osvSetMode(mode,false),mode:()=>osvState.mode,openHistory:osvHistoryOpen,openDetail:(ref)=>osvDetailOpen(ref),state:osvState,element:osvEl,icon:osvIcon}
if(typeof window!=="undefined")window.LoyaOsintView=LoyaOsintView
