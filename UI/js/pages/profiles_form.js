const pfEd={open:false,loading:false,targetId:"",isNew:false,view:null,index:null,saved:null,current:null,revision:0,section:"overview",showAll:false,extraSections:new Set(),onlyFilled:false,invalid:new Map(),errors:new Map(),errorSections:new Set(),options:{},root:null,host:null,readOnly:false,saving:false,saveError:"",savedAt:0,draftTimer:0,draftNotice:null,conflict:null,observer:null,finderEntries:null,finderResults:[],finderActive:-1,finderQuery:"",recordsUi:{},railOpen:false,signature:"",found:[]}
let pfCatalogCache=null
function pfFormCall(path,args){return typeof bridgeCall==="function"?bridgeCall(path,args||[]):Promise.reject(new Error("bridge missing"))}
function pfFormNotify(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function pfFormCatalog(){
if(pfCatalogCache)return Promise.resolve(pfCatalogCache)
if(typeof tgtState!=="undefined"&&tgtState&&tgtState.catalog){pfCatalogCache=tgtState.catalog;return Promise.resolve(pfCatalogCache)}
return pfFormCall("profiles.catalog").then((catalog)=>{pfCatalogCache=catalog;return catalog})
}
function pfFormDoc(){return pfEd.current?pfEd.current.document:pfEmptyDocument()}
function pfFormSavedDoc(){return pfEd.saved?pfEd.saved.document:pfEmptyDocument()}
function pfFormKey(){return pfEd.isNew?"new":pfEd.targetId}
function pfFormDirty(){return !!pfEd.current&&pfSignature(pfEd.current)!==pfEd.signature}
function pfFormTargetName(){return (pfEd.current&&pfEd.current.name.trim())||"New profile"}
function pfFormVisibleSections(){
if(!pfEd.index)return []
const visible=pfKindSections(pfEd.index,pfEd.current.kind,pfEd.showAll)
return pfEd.index.order.filter((id)=>visible.indexOf(id)>=0||pfEd.extraSections.has(id)||pfSectionStats(pfFormDoc(),pfEd.index,id).started)
}
function pfFormRailOrder(){
const visible=pfFormVisibleSections(),groups=pfEd.index.groups.length?pfEd.index.groups:[{id:"",label:"Sections"}]
const out=groups.map((group)=>({group,sections:visible.filter((id)=>{const section=pfEd.index.sections.get(id);return !group.id||(section&&section.group===group.id)})}))
const placed=new Set(out.flatMap((item)=>item.sections))
const loose=visible.filter((id)=>!placed.has(id))
if(loose.length)out[out.length-1].sections=out[out.length-1].sections.concat(loose)
const first=out.find((item)=>item.group.id==="overview")||out[0]
const after=first.sections.indexOf("overview")
first.sections.splice(after>=0?after+1:0,0,PF_ELEMENTS_SECTION)
out[out.length-1].sections.push(PF_EXTRA_SECTION)
return out.filter((item)=>item.sections.length)
}
function pfFormSectionList(){return pfFormRailOrder().flatMap((item)=>item.sections)}
function pfFormSectionLabel(id){if(id===PF_ELEMENTS_SECTION)return "Command values";if(id===PF_EXTRA_SECTION)return "Additional fields";const section=pfEd.index&&pfEd.index.sections.get(id);return section?section.label:id}
function pfFormApplyView(view){
const document=pfNormalizeDocument(view&&view.document)
pfEd.view=view
pfEd.targetId=view&&view.id?String(view.id):""
pfEd.isNew=!pfEd.targetId
pfEd.revision=view&&view.revision!==undefined?view.revision:0
pfEd.readOnly=!!(view&&view.archived)
pfEd.saved={name:String((view&&view.name)||""),kind:(view&&view.kind)||PF_DEFAULT_KIND,engagement:(view&&view.engagement_status)||"not_started",document}
pfEd.current=pfClone(pfEd.saved)
pfEd.signature=pfSignature(pfEd.saved)
pfEd.invalid=new Map()
pfEd.errors=new Map()
pfEd.errorSections=new Set()
pfEd.finderEntries=null
if(typeof pfElementsUi!=="undefined"){pfElementsUi.candidates={};pfElementsUi.reveal={}}
}
function pfFormFocusSection(names){
const wanted=(names||[]).map((name)=>String(name).toLowerCase())
if(!wanted.length||!pfEd.index)return ""
const fields=Array.from(pfEd.index.fields.values()).filter((field)=>(field.elements||[]).some((name)=>wanted.indexOf(String(name).toLowerCase())>=0))
pfEd.found=fields.map((field)=>field.path)
if(fields.length)return fields[0].section
const elements=((pfEd.view&&pfEd.view.elements)||[]).filter((element)=>wanted.indexOf(String(element.lower||element.name).toLowerCase())>=0)
return elements.length?PF_ELEMENTS_SECTION:""
}
function pfFormHost(){return document.querySelector('.page[data-page="targets"]')||document.getElementById("content")||document.body}
function pfFormShowPage(){
const page=document.querySelector('.page[data-page="targets"]')
if(!page||page.classList.contains("active")||typeof goToPage!=="function")return Promise.resolve()
return Promise.resolve(goToPage("targets"))
}
function profilesOpenForm(targetId,options){
const id=targetId===undefined||targetId===null?"":String(targetId)
const settings=options||{}
if(pfEd.open&&!pfEd.isNew&&id&&pfEd.targetId===id){
if(pfFormDirty()||pfEd.invalid.size){pfFormApplyOptions(settings);return pfFormShowPage().then(()=>true)}
return pfFormLoad(id,Object.assign({section:pfEd.section,onSaved:pfEd.options.onSaved},settings))
}
if(pfEd.open)return pfFormAsk(true).then((answer)=>answer===false?false:pfFormLoad(id,settings))
return pfFormLoad(id,settings)
}
function profilesFormIsOpen(){return pfEd.open}
function pfFormApplyOptions(settings){
pfEd.options=Object.assign({},pfEd.options,settings)
const focus=pfFormFocusSection(settings.focusElements)
const section=settings.section||focus
if(section)pfFormGoSection(section)
}
function pfFormLoad(id,settings){
pfEd.options=Object.assign({},settings)
pfEd.loading=true
return pfFormShowPage().then(()=>{
pfFormMount()
pfShellRenderLoading()
return Promise.all([pfFormCatalog(),id?pfFormCall("profiles.get",[id]):Promise.resolve(null),pfDraftLoad(id||"new")])
}).then(([catalog,view,draft])=>{
pfEd.index=pfIndexCatalog(catalog)
pfEd.showAll=false
pfEd.extraSections=new Set()
pfEd.recordsUi={}
pfEd.conflict=null
pfEd.saveError=""
pfEd.draftNotice=null
pfEd.found=[]
if(view)pfFormApplyView(view)
else{
pfFormApplyView(null)
pfEd.current.name=String(settings.name||"")
pfEd.current.kind=settings.kind||PF_DEFAULT_KIND
pfEd.current.engagement=settings.engagement_status||"not_started"
if(settings.document)pfEd.current.document=pfNormalizeDocument(settings.document)
pfEd.saved=pfClone(pfEd.current)
pfEd.signature=pfSignature(pfEd.saved)
}
if(draft&&draft.state&&pfSignature(draft.state)!==pfEd.signature){pfEd.current=pfNormalizeDraft(draft.state);pfEd.draftNotice={at:draft.at,stale:!pfEd.isNew&&draft.revision!==pfEd.revision}}
else if(draft)pfDraftDrop(pfFormKey())
const sections=pfFormSectionList()
const focus=pfFormFocusSection(settings.focusElements)
const wanted=settings.section||focus||"overview"
pfEd.section=sections.indexOf(wanted)>=0?wanted:(sections[0]||"overview")
pfEd.loading=false
pfEd.open=true
pfShellRender()
if(pfEd.isNew&&!pfEd.current.name){const title=pfEd.root&&pfEd.root.querySelector(".pf-ed-title");if(title)title.focus()}
return true
}).catch((error)=>{pfEd.loading=false;pfShellRenderError(pfErrorMessage(error)||"Could not open the profile.",id,settings);return false})
}
function pfFormMount(){
const host=pfFormHost()
if(pfEd.root&&pfEd.root.parentNode===host)return
if(pfEd.root)pfEd.root.remove()
pfEd.host=host
const root=document.createElement("div")
root.className="pf-ed"
root.setAttribute("role","region")
root.setAttribute("aria-label","Profile editor")
host.appendChild(root)
host.classList.add("pf-editing")
pfEd.root=root
pfEd.open=true
document.addEventListener("keydown",pfFormKeydown,true)
window.addEventListener("blur",pfFormFlushDraft)
if(typeof ResizeObserver==="function"){pfEd.observer=new ResizeObserver(pfFormResize);pfEd.observer.observe(root)}
}
function pfFormResize(){
if(!pfEd.root)return
const rect=pfEd.root.getBoundingClientRect()
const wanted=pfSizeClasses(rect.width,rect.height)
;["is-wide","is-narrow","is-compact","is-short"].forEach((name)=>pfEd.root.classList.toggle(name,wanted.indexOf(name)>=0))
if(wanted.indexOf("is-narrow")<0&&pfEd.railOpen){pfEd.railOpen=false;pfEd.root.classList.remove("is-rail-open")}
if(typeof pfPortsFitAll==="function")pfPortsFitAll()
}
function pfFormClose(){
clearTimeout(pfEd.draftTimer)
if(typeof LoyaProfileValues!=="undefined")LoyaProfileValues.closePopover()
if(pfEd.observer)pfEd.observer.disconnect()
pfEd.observer=null
document.removeEventListener("keydown",pfFormKeydown,true)
window.removeEventListener("blur",pfFormFlushDraft)
if(typeof pfShellDisposeViews==="function")pfShellDisposeViews()
if(pfEd.root)pfEd.root.remove()
if(pfEd.host)pfEd.host.classList.remove("pf-editing")
pfEd.root=null
pfEd.open=false
pfEd.current=null
pfEd.saved=null
pfEd.conflict=null
if(typeof pfShellWriteHash==="function")pfShellWriteHash("")
if(typeof profilesRefresh==="function")try{profilesRefresh()}catch(_){}
const back=document.querySelector(".tgt-page .tgt-new-btn")
if(back&&typeof back.focus==="function")back.focus()
}
function pfFormChanged(info){
pfEd.finderEntries=null
if(info&&info.path){pfEd.errors.delete(pfErrorKey(info.path,info.recordId));pfFormRecomputeErrorSections()}
clearTimeout(pfEd.draftTimer)
if(pfFormDirty())pfEd.draftTimer=setTimeout(pfFormFlushDraft,1500)
else pfDraftDrop(pfFormKey())
pfShellRenderBar()
pfShellRenderRail()
pfShellRenderCoverage()
}
function pfFormFlushDraft(){if(pfEd.open&&pfEd.current&&pfFormDirty())pfDraftSave(pfFormKey(),{state:pfEd.current,revision:pfEd.revision,targetId:pfEd.targetId})}
function pfNormalizeDraft(state){const copy=pfClone(state);copy.name=pfText(copy.name);copy.kind=copy.kind||PF_DEFAULT_KIND;copy.engagement=copy.engagement||"not_started";copy.document=pfNormalizeDocument(copy.document);return copy}
function pfFormLogBulk(bulk){if(!bulk||!bulk.id||!pfEd.current)return;const doc=pfFormDoc();if((doc.imports||[]).some((item)=>item&&item.id===bulk.id))return;doc.imports=(doc.imports||[]).concat([pfBulkImportEntry(bulk)])}
function pfFormRecomputeErrorSections(){
pfEd.errorSections=new Set()
pfEd.errors.forEach((message,key)=>{const path=key.indexOf("|")>=0?key.slice(key.indexOf("|")+1):key;const section=pfErrorSection({path});if(section)pfEd.errorSections.add(section)})
pfEd.invalid.forEach((message,key)=>{const path=key.indexOf("|")>=0?key.slice(key.indexOf("|")+1):key;pfEd.errorSections.add(path.split(".")[0])})
}
function pfFormSetInvalid(path,recordId,message){
const key=pfErrorKey(path,recordId)
if(message)pfEd.invalid.set(key,message)
else pfEd.invalid.delete(key)
pfFormRecomputeErrorSections()
pfShellRenderBar()
pfShellRenderRail()
}
function pfFormNameProblem(){
const name=pfEd.current.name.trim()
if(!name)return "Enter a profile name"
if(name.length>200)return "A profile name is at most 200 characters"
const rows=typeof tgtState!=="undefined"&&tgtState&&Array.isArray(tgtState.profiles)?tgtState.profiles:[]
if(rows.some((row)=>String(row.id)!==pfEd.targetId&&String(row.name||"").trim().toLowerCase()===name.toLowerCase()))return "A profile with this name exists in this workspace"
return ""
}
function pfFormSave(){
if(!pfEd.open||pfEd.saving||pfEd.readOnly||pfEd.conflict&&pfEd.conflict.stage==="stale")return Promise.resolve(false)
const active=document.activeElement
if(active&&pfEd.root&&pfEd.root.contains(active)&&/^(INPUT|TEXTAREA)$/.test(active.tagName)&&typeof active.blur==="function"){active.blur();if(typeof active.focus==="function")active.focus()}
const nameProblem=pfFormNameProblem()
if(nameProblem){pfShellTitleError(nameProblem);return Promise.resolve(false)}
if(pfEd.invalid.size){pfShellJumpToProblem();return Promise.resolve(false)}
pfEd.saving=true
pfEd.saveError=""
pfShellRenderBar()
const payload=pfPayload(pfEd.current)
const wasNew=pfEd.isNew
const call=wasNew?pfFormCall("profiles.create",[payload]):pfFormCall("profiles.save",[pfEd.targetId,payload,pfEd.revision])
return call.then((view)=>{
pfEd.saving=false
pfDraftDrop(wasNew?"new":pfEd.targetId)
clearTimeout(pfEd.draftTimer)
pfEd.draftNotice=null
pfFormApplyView(view)
pfEd.savedAt=Date.now()
pfShellRender()
pfFormNotify(wasNew?"Profile created":"Profile saved")
document.dispatchEvent(new CustomEvent("loya:profiles-changed",{detail:{targetId:pfEd.targetId,created:wasNew}}))
if(typeof profilesRefresh==="function")try{profilesRefresh()}catch(_){}
if(typeof pfEd.options.onSaved==="function")try{pfEd.options.onSaved(view)}catch(_){}
return true
}).catch((error)=>{
pfEd.saving=false
if(pfIsConflict(error)){pfFormConflict();return false}
const errors=pfParseErrors(error)
if(errors&&errors.length){
pfEd.errors=pfErrorMap(errors)
pfFormRecomputeErrorSections()
const nameError=errors.find((item)=>item.path==="name")
if(nameError)pfShellTitleError(nameError.message)
pfEd.saveError=errors.length===1?"1 field needs attention":errors.length+" fields need attention"
pfShellRender()
pfShellJumpToProblem()
return false
}
const message=pfErrorMessage(error)
if(/name/i.test(message)&&/exist/i.test(message))pfShellTitleError(message)
pfEd.saveError=message||"Could not save the profile"
pfShellRenderBar()
return false
})
}
function pfFormConflict(){
pfEd.conflict={stage:"stale",mine:pfClone(pfEd.current),base:pfClone(pfEd.saved),changes:[]}
pfShellRender()
}
function pfFormReloadAfterConflict(){
if(!pfEd.conflict)return Promise.resolve(false)
return pfFormCall("profiles.get",[pfEd.targetId]).then((view)=>{
const conflict=pfEd.conflict
pfFormApplyView(view)
conflict.stage="review"
conflict.changes=pfChanges(conflict.base,conflict.mine,pfEd.index)
pfEd.conflict=conflict.changes.length?conflict:null
pfShellRender()
return true
}).catch((error)=>{pfFormNotify(pfErrorMessage(error)||"Could not reload the profile","error");return false})
}
function pfFormApplyConflictChange(key){
const conflict=pfEd.conflict
if(!conflict)return
const list=key?conflict.changes.filter((change)=>change.key===key):conflict.changes.slice()
list.forEach((change)=>pfApplyChange(pfEd.current,conflict.mine,change))
conflict.changes=conflict.changes.filter((change)=>list.indexOf(change)<0)
if(!conflict.changes.length)pfEd.conflict=null
pfEd.finderEntries=null
pfShellRender()
pfFormChanged()
}
function pfFormDiscard(){
if(!pfFormDirty()&&!pfEd.invalid.size)return Promise.resolve(true)
return appConfirm("Discard "+pfShellChangeText()+"?",{okLabel:"Discard",danger:true}).then((yes)=>{if(!yes)return false;pfFormRevert();return true})
}
function pfFormRevert(){
pfEd.current=pfClone(pfEd.saved)
pfEd.invalid=new Map()
pfEd.errors=new Map()
pfEd.errorSections=new Set()
pfEd.saveError=""
pfEd.draftNotice=null
pfEd.finderEntries=null
pfDraftDrop(pfFormKey())
clearTimeout(pfEd.draftTimer)
pfShellRender()
}
function pfFormAsk(closing){
if(!pfEd.open)return Promise.resolve("clean")
if(!pfFormDirty()&&!pfEd.invalid.size){if(closing)pfFormClose();return Promise.resolve("clean")}
const prompt=typeof appConfirm==="function"?appConfirm("Save changes to \""+pfFormTargetName()+"\"?",{okLabel:"Save",extraLabel:"Discard",cancelLabel:"Keep editing",bodyHtml:'<p class="pf-confirm-text">'+LoyaProfileValues.escape(pfShellChangeText())+' will be lost if you discard them.</p>'}):Promise.resolve(false)
return prompt.then((answer)=>{
if(answer===true)return pfFormSave().then((saved)=>{if(!saved)return false;if(closing)pfFormClose();return "saved"})
if(answer==="extra"){pfDraftDrop(pfFormKey());if(closing)pfFormClose();else pfFormRevert();return "discarded"}
return false
})
}
function pfFormLeave(){return pfFormAsk(true).then((answer)=>answer!==false)}
function profilesFormBeforePage(key){
if(!pfEd.open||key==="targets")return null
if(!pfFormDirty()&&!pfEd.invalid.size)return null
return pfFormAsk(false).then((answer)=>answer!==false)
}
function pfFormGoSection(sectionId,after){
if(!pfEd.open)return
const list=pfFormSectionList()
if(list.indexOf(sectionId)<0){if(pfEd.index.sections.has(sectionId))pfEd.extraSections.add(sectionId);else return}
pfEd.section=sectionId
pfEd.railOpen=false
if(pfEd.root)pfEd.root.classList.remove("is-rail-open")
pfShellRenderRail()
pfShellRenderBody()
pfShellRenderHeadSection()
const body=pfEd.root&&pfEd.root.querySelector(".pf-ed-body")
if(body)body.scrollTop=0
const scroller=pfEd.root&&pfEd.root.querySelector(".pf-sec-scroll")
if(scroller)scroller.scrollTop=0
if(typeof after==="function")after()
}
function pfFormStep(delta){const list=pfFormSectionList(),position=list.indexOf(pfEd.section);const next=list[position+delta];if(next)pfFormGoSection(next,()=>{const item=pfEd.root.querySelector('.pf-rail-item[data-section="'+next+'"]');if(item)item.focus()})}
function pfFormKeydown(event){
if(!pfEd.open||!pfEd.root||pfEd.loading)return
const page=pfEd.host
if(page&&page.classList.contains("page")&&!page.classList.contains("active"))return
if(document.querySelector(".confirm-overlay")||(typeof LoyaProfileCard!=="undefined"&&LoyaProfileCard.top())||document.getElementById("appModalBackdrop"))return
const active=document.activeElement
const typing=active&&(/^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName)||active.isContentEditable)
const key=event.key
if((event.ctrlKey||event.metaKey)&&!event.shiftKey&&(key==="s"||key==="S")){event.preventDefault();event.stopPropagation();pfFormSave();return}
if(event.altKey&&event.shiftKey&&!event.ctrlKey&&!event.metaKey&&/^Digit[1-9]$/.test(event.code||"")){
const view=pfShellViewSpecs()[Number(event.code.slice(5))-1]
if(view){event.preventDefault();event.stopPropagation();pfShellSetView(view.id);const tab=pfEd.root&&pfEd.root.querySelector(".pf-ed-view .is-on");if(tab&&!typing)tab.focus()}
return
}
if(pfEd.root.classList.contains("is-view")){
if(key!=="Escape"||event.defaultPrevented||(active&&active.closest&&active.closest(".pf-ed-views")))return
event.preventDefault()
pfFormLeave()
return
}
if((event.ctrlKey||event.metaKey)&&(key==="f"||key==="F")){event.preventDefault();event.stopPropagation();pfShellFocusFinder();return}
if(key==="/"&&!typing&&!event.ctrlKey&&!event.altKey){event.preventDefault();pfShellFocusFinder();return}
if(event.altKey&&!event.ctrlKey&&(key==="ArrowDown"||key==="ArrowUp")){event.preventDefault();pfFormStep(key==="ArrowDown"?1:-1);return}
if(event.altKey&&!event.ctrlKey&&/^[1-8]$/.test(key)){const group=pfFormRailOrder()[Number(key)-1];if(group){event.preventDefault();pfFormGoSection(group.sections[0])}return}
if(key==="F2"&&!(active&&active.closest&&active.closest(".pf-vchips"))){event.preventDefault();const title=pfEd.root.querySelector(".pf-ed-title");if(title){title.focus();title.select()}return}
if(key==="Escape"&&!event.defaultPrevented){
if(pfShellCloseFinder())return
if(pfEd.railOpen){pfEd.railOpen=false;pfEd.root.classList.remove("is-rail-open");event.preventDefault();return}
if(active&&active.closest&&active.closest(".pf-rec-open")&&typing)return
event.preventDefault()
pfFormLeave()
}
}
function pfFormCanImportScan(){return typeof tgtImpOpen==="function"&&!pfEd.isNew&&!pfEd.readOnly}
function pfFormImportScan(){if(!pfFormCanImportScan())return;if(pfFormDirty()){pfFormNotify("Save your changes first, the import writes to the saved profile","error");return}tgtImpOpen(null,{destination:"profile",targetId:pfEd.targetId})}
function pfFormImportList(){if(typeof tgtImpOpenList!=="function"||pfEd.isNew||pfEd.readOnly)return;if(pfFormDirty()){pfFormNotify("Save your changes first, the import writes to the saved profile","error");return}tgtImpOpenList(pfEd.targetId)}
function pfFormSetLive(){
if(!pfEd.targetId)return
if(pfFormDirty()){pfFormNotify("Save your changes first","error");return}
pfFormCall("profiles.set_live",[pfEd.targetId]).then(()=>{if(typeof document!=="undefined"&&typeof CustomEvent!=="undefined")document.dispatchEvent(new CustomEvent("loya:live-target-changed",{detail:{id:pfEd.targetId}}));return pfFormCall("profiles.get",[pfEd.targetId])}).then((view)=>{pfFormApplyView(view);pfShellRender();pfFormNotify("\""+pfFormTargetName()+"\" is live");if(typeof profilesRefresh==="function")try{profilesRefresh()}catch(_){}}).catch((error)=>pfFormNotify(pfErrorMessage(error)||"Could not set the profile live","error"))
}
function pfFormDelete(){
if(!pfEd.targetId)return
appConfirm("Delete \""+pfFormTargetName()+"\"?",{okLabel:"Delete",danger:true,bodyHtml:'<p class="pf-confirm-text">The profile moves to the Recycle Bin.</p>'}).then((yes)=>{
if(!yes)return
pfFormCall("profiles.delete",[pfEd.targetId]).then(()=>{pfDraftDrop(pfEd.targetId);pfEd.signature=pfSignature(pfEd.current);pfEd.invalid=new Map();pfFormClose();pfFormNotify("Profile moved to the Recycle Bin")}).catch((error)=>pfFormNotify(pfErrorMessage(error)||"Could not delete the profile","error"))
})
}
function pfFormArchive(on){
if(!pfEd.targetId)return
if(on&&pfFormDirty()){pfFormNotify("Save your changes first","error");return}
const item={id:pfEd.targetId,name:pfFormTargetName()}
const run=on?(typeof archArchive==="function"?archArchive("targets",[item]):Promise.resolve(null)):(typeof archUnarchive==="function"?archUnarchive("targets",[item]):Promise.resolve(null))
run.then((result)=>{if(!result)return;return pfFormCall("profiles.get",[pfEd.targetId]).then((view)=>{pfFormApplyView(view);pfShellRender()})}).catch(()=>{})
}
if(typeof module!=="undefined"&&module.exports)module.exports={pfEd,profilesOpenForm,profilesFormBeforePage,profilesFormIsOpen,pfFormRailOrder,pfFormSectionList,pfFormDirty,pfFormSave,pfFormAsk}
