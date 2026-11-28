const AIFD_FRAGMENT_URL="../pages/ai-futures-drafting.html"
const AIFD_RECORD_LIMIT=5
const AIFD_PER_RECORD_LIMIT=3
const AIFD_DEFAULT_PER_RECORD=2
const AIFD_SOURCE_PAGE=50
const AIFD_KINDS=["sft","dpo"]
const AIFD_DECISIONS=["approved","rejected","pending"]
const AIFD_BRIDGE_METHODS=["drafting_status","drafting_preview","drafting_run","drafting_list","drafting_discard","review_queue","decide"]
const AIFD_KIND_LABELS={sft:"Question and answer",dpo:"Preference pair"}
const AIFD_FIELD_LABELS={question:"Question",answer:"Answer",prompt:"Prompt",chosen:"Better answer",rejected:"Worse answer"}
const AIFD_STATUS_LABELS={pending:"Waiting for review",approved:"Approved",rejected:"Rejected",quarantined:"Quarantined"}
const AIFD_REASON_LABELS={output_empty:"the reply was empty",output_too_large:"the reply was too large",output_not_json:"the reply was not JSON",output_not_object:"the reply was not a JSON object",output_unknown_field:"the reply had fields that were not asked for",drafts_missing:"the reply had no drafts list",drafts_not_list:"the drafts were not a list",item_not_object:"a draft was not an object",unknown_field:"a draft had fields that were not asked for",field_missing:"a draft missed a field",field_not_text:"a draft field was not text",field_empty:"a draft field was empty",field_too_long:"a draft field was too long",record_unknown:"a draft named a record that was not sent",too_many_drafts:"more drafts than asked for",chosen_equals_rejected:"the better and the worse answer were the same",duplicate_draft:"a draft repeated another one",store_full:"the draft store is full",record_missing:"not found any more",record_not_approved:"not approved for this dataset",record_not_accepted:"held back by the sanitizer",record_is_draft:"is a draft itself"}
let aifdState={root:null,body:null,token:0,loading:null,status:null,sources:{items:[],selected:new Set()},preview:null,request:null,drafts:{items:[],selected:new Set()},busy:false}
function aifdEsc(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function aifdText(value){return String(value===undefined||value===null?"":value)}
function aifdList(value){return Array.isArray(value)?value:[]}
function aifdClone(value){return value===undefined?undefined:JSON.parse(JSON.stringify(value))}
function aifdNumber(value){const number=Number(value);return isFinite(number)?number.toLocaleString("en-US"):aifdText(value)}
function aifdCode(code){return aifdText(code).replace(/[_.]+/g," ").trim()}
function aifdCall(method,args){return {method:"aiFutures."+method,args:args||[]}}
function aifdIds(ids,limit){const out=[];aifdList(ids).forEach((id)=>{if(typeof id==="string"&&id&&!out.includes(id))out.push(id)});return out.slice(0,limit||AIFD_RECORD_LIMIT)}
function aifdPerRecord(value,limit){const number=parseInt(aifdText(value).trim(),10);const high=limit||AIFD_PER_RECORD_LIMIT;return number>=1&&number<=high?number:Math.min(AIFD_DEFAULT_PER_RECORD,high)}
function aifdKind(value){return AIFD_KINDS.includes(value)?value:"sft"}
function aifdRequest(settings,ids,kind,perRecord,limits){const values=limits||{};return {settings:aifdClone(settings),ids:aifdIds(ids,values.record_limit),kind:aifdKind(kind),perRecord:aifdPerRecord(perRecord,values.per_record_limit)}}
function aifdStatusCall(){return aifdCall("drafting_status",[])}
function aifdApprovedCall(settings,offset){return aifdCall("review_queue",[aifdClone(settings),AIFD_SOURCE_PAGE,Math.max(0,parseInt(offset,10)||0),"approved"])}
function aifdPreviewCall(request){return aifdCall("drafting_preview",[aifdClone(request.settings),request.ids.slice(),request.kind,request.perRecord])}
function aifdRunCall(request,digest,consent){return aifdCall("drafting_run",[aifdClone(request.settings),request.ids.slice(),request.kind,request.perRecord,aifdText(digest),consent===true])}
function aifdListCall(settings){return aifdCall("drafting_list",[aifdClone(settings)])}
function aifdDiscardCall(datasetKey,ids){const chosen=aifdIds(ids,1000);return aifdCall("drafting_discard",[aifdText(datasetKey)||"adhoc",chosen.length?chosen:null])}
function aifdDecideCall(settings,ids,decision){return aifdCall("decide",[aifdClone(settings),aifdIds(ids,1000),AIFD_DECISIONS.includes(decision)?decision:"pending"])}
function aifdReasonText(code){return AIFD_REASON_LABELS[code]||aifdCode(code)}
function aifdStatusLine(status){
const state=status||{}
if(!state.available)return "AI drafting is off: "+aifdText(state.reason||"no AI provider is ready.")+" Everything else in AI Futures works without it."
return "Ready to draft with "+aifdText(state.provider)+(state.model?" ("+aifdText(state.model)+")":"")+(state.local?", on this machine.":". The provider is not on this machine.")
}
function aifdDraftable(items){return aifdList(items).filter((item)=>item&&item.record_type!=="generated_example"&&item.review_status==="approved"&&item.decision==="accept")}
function aifdSourcesHtml(items,selected,limit){
const rows=aifdDraftable(items)
const chosen=selected instanceof Set?selected:new Set(aifdList(selected))
if(!rows.length)return `<p class="aif-empty">No approved records here yet. Approve records in the review queue above first, then load them again.</p>`
const full=chosen.size>=(limit||AIFD_RECORD_LIMIT)
return `<table class="aif-table"><caption>${aifdEsc("Approved records, choose up to "+(limit||AIFD_RECORD_LIMIT))}</caption><thead><tr><th scope="col">Use</th><th scope="col">Type</th><th scope="col">Text</th></tr></thead><tbody>${rows.map((item)=>`<tr><td><input type="checkbox" data-aifd-source="${aifdEsc(item.id)}" aria-label="${aifdEsc("Draft from "+(item.title||aifdCode(item.record_type)))}"${chosen.has(item.id)?" checked":full?" disabled":""}></td><td>${aifdEsc(aifdCode(item.record_type))}</td><td class="aif-text-cell"><strong>${aifdEsc(item.title||"Untitled")}</strong><span class="aif-excerpt">${aifdEsc(item.excerpt||"")}</span></td></tr>`).join("")}</tbody></table>`
}
function aifdConsentHtml(preview){
const shown=preview||{}
const records=aifdList(shown.records)
const skipped=aifdList(shown.skipped)
const where=shown.local?"It stays on this machine.":"It leaves this machine and goes to "+aifdText(shown.destination)+"."
const facts=[["Provider",aifdText(shown.provider)+(shown.model?" ("+aifdText(shown.model)+")":"")],["Destination",aifdText(shown.destination)+". "+where],["Draft",aifdText(shown.kind_label||AIFD_KIND_LABELS[shown.kind]||shown.kind)+", at most "+aifdNumber(shown.per_record)+" per record"],["Size",aifdNumber(shown.prompt_chars)+" characters"],["Secrets",shown.redacted?aifdNumber(shown.redacted)+" more replaced with a redaction marker before sending":"None found in the sanitized text"]]
const note=shown.note?`<p class="aif-line warn">${aifdEsc(shown.note)}</p>`:""
const list=`<ul class="aif-reasons">${records.map((item)=>`<li>${aifdEsc(item.label+": "+aifdCode(item.record_type)+", "+(item.title||"Untitled")+", "+aifdNumber(item.chars)+" characters")}</li>`).join("")}</ul>`
const left=skipped.length?`<p class="aif-line warn">${aifdEsc("Left out: "+skipped.map((item)=>aifdText(item.id)+" ("+aifdReasonText(item.reason)+")").join(", ")+".")}</p>`:""
return `<dl class="aif-facts">${facts.map((pair)=>`<dt>${aifdEsc(pair[0])}</dt><dd>${aifdEsc(pair[1])}</dd>`).join("")}</dl>${note}<div class="aif-label">Records sent, sanitized</div>${list}${left}<p class="set-info">The provider gets this text only: no tools, no other records, no settings and no secrets. Nothing is sent until you agree below, and the agreement covers this one run.</p>`
}
function aifdRunLine(result){
const done=result||{}
const rejected=done.rejected&&typeof done.rejected==="object"?Object.keys(done.rejected):[]
const created=Number(done.created)||0
const base=created?aifdNumber(created)+(created===1?" draft is":" drafts are")+" waiting for your review.":"No draft could be used."
return base+(rejected.length?" Rejected: "+rejected.map((code)=>aifdReasonText(code)+" ("+aifdNumber(done.rejected[code])+")").join(", ")+".":"")
}
function aifdFieldsHtml(item){
if(item.decision&&item.decision!=="accept")return `<span class="aif-hidden-text">Hidden because the draft was not accepted: ${aifdEsc(aifdList(item.reasons).map(aifdCode).join(", "))}.</span>`
const fields=item.fields&&typeof item.fields==="object"?item.fields:{}
const names=Object.keys(AIFD_FIELD_LABELS).filter((name)=>typeof fields[name]==="string")
if(!names.length)return `<strong>${aifdEsc(item.title||"Untitled")}</strong><span class="aif-excerpt">${aifdEsc(item.excerpt||"")}</span>`
return `<dl class="aif-facts">${names.map((name)=>`<dt>${aifdEsc(AIFD_FIELD_LABELS[name])}</dt><dd class="aifd-field">${aifdEsc(fields[name])}</dd>`).join("")}</dl>`
}
function aifdDraftsHtml(items,selected){
const rows=aifdList(items)
const chosen=selected instanceof Set?selected:new Set(aifdList(selected))
if(!rows.length)return `<p class="aif-empty">No drafts in this dataset.</p>`
return `<table class="aif-table"><caption>Drafts, sanitized like every record</caption><thead><tr><th scope="col">Select</th><th scope="col">Kind</th><th scope="col">Status</th><th scope="col">Draft</th></tr></thead><tbody>${rows.map((item)=>`<tr><td><input type="checkbox" data-aifd-draft="${aifdEsc(item.id)}" aria-label="${aifdEsc("Select the draft "+(item.title||item.id))}"${chosen.has(item.id)?" checked":""}></td><td>${aifdEsc(AIFD_KIND_LABELS[item.kind]||aifdCode(item.kind))}<span class="aif-excerpt">${aifdEsc("From "+aifdText(item.parent_id))}</span></td><td>${aifdEsc(AIFD_STATUS_LABELS[item.review_status]||aifdCode(item.review_status))}${item.stale?`<span class="aif-badge warn">Changed since approval</span>`:""}</td><td class="aif-text-cell">${aifdFieldsHtml(item)}</td></tr>`).join("")}</tbody></table>`
}
function aifdDecideLine(result,decision){const done=result||{};const verb=decision==="approved"?"approved":decision==="rejected"?"rejected":"moved back to waiting";return aifdNumber(done.updated||0)+((done.updated||0)===1?" draft ":" drafts ")+verb+"."}
function aifdEl(id){return typeof document!=="undefined"?document.getElementById(id):null}
function aifdSetText(id,text,kind){const el=aifdEl(id);if(!el)return;el.textContent=aifdText(text);el.classList.toggle("error",kind==="error");el.classList.toggle("ok",kind==="ok")}
function aifdSetHtml(id,html){const el=aifdEl(id);if(el)el.innerHTML=html}
function aifdShow(id,on){const el=aifdEl(id);if(el)el.classList.toggle("hidden",!on)}
function aifdDisable(id,on){const el=aifdEl(id);if(el)el.disabled=!!on}
function aifdMessage(error,fallback){return error&&error.message?String(error.message):fallback}
function aifdInvoke(spec){return bridgeCall(spec.method,spec.args)}
function aifdSettings(){return typeof aifGetSettings==="function"?aifGetSettings():null}
function aifdLimits(){const state=aifdState.status||{};return {record_limit:state.record_limit||AIFD_RECORD_LIMIT,per_record_limit:state.per_record_limit||AIFD_PER_RECORD_LIMIT}}
function aifdAvailable(){return !!(aifdState.status&&aifdState.status.available)}
function aifdSyncButtons(){
const available=aifdAvailable()
aifdDisable("aifdPreviewBtn",aifdState.busy||!available||!aifdState.sources.selected.size)
const consent=aifdEl("aifdConsent")
aifdDisable("aifdRunBtn",aifdState.busy||!available||!aifdState.preview||!(consent&&consent.checked))
const none=!aifdState.drafts.selected.size
;["aifdApproveBtn","aifdRejectBtn","aifdPendingBtn","aifdDiscardBtn"].forEach((id)=>aifdDisable(id,none))
}
function aifdClearPreview(){
aifdState.preview=null;aifdState.request=null
const consent=aifdEl("aifdConsent");if(consent)consent.checked=false
aifdShow("aifdConsentBox",false)
aifdSetHtml("aifdConsentInfo","");aifdSetText("aifdSystem","");aifdSetText("aifdPrompt","")
aifdSyncButtons()
}
function aifdRenderSources(){aifdSetHtml("aifdSources",aifdSourcesHtml(aifdState.sources.items,aifdState.sources.selected,aifdLimits().record_limit));aifdSyncButtons()}
function aifdRenderDrafts(){aifdSetHtml("aifdDrafts",aifdDraftsHtml(aifdState.drafts.items,aifdState.drafts.selected));aifdSyncButtons()}
function aifdLoadStatus(){
return aifdInvoke(aifdStatusCall()).then((status)=>{
aifdState.status=status||{}
aifdSetText("aifdStatus",aifdStatusLine(aifdState.status),aifdState.status.available?"ok":"")
const per=aifdEl("aifdPerRecord");if(per)per.max=String(aifdLimits().per_record_limit)
aifdSyncButtons()
}).catch((error)=>{aifdState.status={available:false};aifdSetText("aifdStatus",aifdMessage(error,"AI drafting is not available."),"error");aifdSyncButtons()})
}
function aifdLoadSources(){
const settings=aifdSettings()
if(!settings)return Promise.resolve()
aifdSetText("aifdRunStatus","Loading approved records...")
return aifdInvoke(aifdApprovedCall(settings,0)).then((page)=>{
aifdState.sources.items=aifdDraftable(page&&page.items)
aifdState.sources.selected=new Set(Array.from(aifdState.sources.selected).filter((id)=>aifdState.sources.items.some((item)=>item.id===id)))
aifdClearPreview()
aifdRenderSources()
aifdSetText("aifdRunStatus",aifdState.sources.items.length?aifdNumber(aifdState.sources.items.length)+" approved records can be drafted from.":"No approved records yet.")
}).catch((error)=>aifdSetText("aifdRunStatus",aifdMessage(error,"The approved records could not be loaded."),"error"))
}
function aifdLoadDrafts(){
const settings=aifdSettings()
if(!settings)return Promise.resolve()
return aifdInvoke(aifdListCall(settings)).then((result)=>{
aifdState.drafts.items=aifdList(result&&result.items)
aifdState.drafts.selected=new Set(Array.from(aifdState.drafts.selected).filter((id)=>aifdState.drafts.items.some((item)=>item.id===id)))
aifdRenderDrafts()
aifdSetText("aifdDraftStatus",aifdState.drafts.items.length?aifdNumber(aifdState.drafts.items.length)+(aifdState.drafts.items.length===1?" draft in this dataset.":" drafts in this dataset."):"")
}).catch((error)=>aifdSetText("aifdDraftStatus",aifdMessage(error,"The drafts could not be loaded."),"error"))
}
function aifdDoPreview(){
const settings=aifdSettings()
if(!settings||!aifdState.sources.selected.size||!aifdAvailable())return
const read=(id)=>{const el=aifdEl(id);return el?el.value:""}
const request=aifdRequest(settings,Array.from(aifdState.sources.selected),read("aifdKind"),read("aifdPerRecord"),aifdLimits())
aifdClearPreview()
aifdState.busy=true;aifdSyncButtons()
aifdSetText("aifdRunStatus","Building the text that would be sent. Nothing is sent yet.")
aifdInvoke(aifdPreviewCall(request)).then((preview)=>{
aifdState.preview=preview||{};aifdState.request=request
aifdSetHtml("aifdConsentInfo",aifdConsentHtml(aifdState.preview))
aifdSetText("aifdSystem",aifdState.preview.system)
aifdSetText("aifdPrompt",aifdState.preview.prompt)
aifdSetText("aifdConsentLabel","Send exactly this text to "+aifdText(aifdState.preview.provider)+" at "+aifdText(aifdState.preview.destination)+" for this one run")
aifdShow("aifdConsentBox",true)
aifdSetText("aifdRunStatus","Read what will be sent, then agree to it to draft.")
const box=aifdEl("aifdConsentBox");if(box&&box.focus){box.setAttribute("tabindex","-1");box.focus()}
}).catch((error)=>aifdSetText("aifdRunStatus",aifdMessage(error,"The text to send could not be built."),"error")).then(()=>{aifdState.busy=false;aifdSyncButtons()})
}
function aifdDoRun(){
const consent=aifdEl("aifdConsent")
if(!aifdState.preview||!aifdState.request||!consent||!consent.checked)return
const spec=aifdRunCall(aifdState.request,aifdState.preview.digest,true)
aifdClearPreview()
aifdState.busy=true;aifdSyncButtons()
aifdSetText("aifdRunStatus","Waiting for the provider. Its reply is checked before anything is kept.")
aifdInvoke(spec).then((result)=>{
aifdSetText("aifdRunStatus",aifdRunLine(result),result&&result.created?"ok":"error")
return aifdLoadDrafts()
}).catch((error)=>aifdSetText("aifdRunStatus",aifdMessage(error,"Nothing was drafted."),"error")).then(()=>{aifdState.busy=false;aifdSyncButtons()})
}
function aifdDoDecide(decision){
const settings=aifdSettings()
const ids=Array.from(aifdState.drafts.selected)
if(!settings||!ids.length)return
aifdInvoke(aifdDecideCall(settings,ids,decision)).then((result)=>{
aifdState.drafts.selected=new Set()
return aifdLoadDrafts().then(()=>aifdSetText("aifdDraftStatus",aifdDecideLine(result,decision),"ok"))
}).then(()=>{if(typeof aifLoadCounts==="function")aifLoadCounts()}).catch((error)=>aifdSetText("aifdDraftStatus",aifdMessage(error,"The decision was not saved."),"error"))
}
function aifdDoDiscard(){
const settings=aifdSettings()
const ids=Array.from(aifdState.drafts.selected)
if(!settings||!ids.length)return
const ask=typeof appConfirm==="function"?appConfirm("Discard "+ids.length+(ids.length===1?" draft":" drafts")+"? Their review decisions are forgotten too.",{danger:true,okLabel:"Discard"}):Promise.resolve(false)
ask.then((yes)=>{
if(!yes)return null
return aifdInvoke(aifdDiscardCall(settings.dataset_key,ids)).then((result)=>{
aifdState.drafts.selected=new Set()
return aifdLoadDrafts().then(()=>aifdSetText("aifdDraftStatus",aifdNumber((result&&result.discarded)||0)+" drafts discarded.","ok"))
})
}).catch((error)=>aifdSetText("aifdDraftStatus",aifdMessage(error,"The drafts were not discarded."),"error"))
}
const AIFD_ACTIONS={aifdLoadBtn:()=>aifdLoadSources(),aifdPreviewBtn:()=>aifdDoPreview(),aifdRunBtn:()=>aifdDoRun(),aifdCancelBtn:()=>{aifdClearPreview();aifdSetText("aifdRunStatus","Nothing was sent.")},aifdListBtn:()=>aifdLoadDrafts(),aifdApproveBtn:()=>aifdDoDecide("approved"),aifdRejectBtn:()=>aifdDoDecide("rejected"),aifdPendingBtn:()=>aifdDoDecide("pending"),aifdDiscardBtn:()=>aifdDoDiscard()}
function aifdOnClick(event){
const button=event.target&&event.target.closest?event.target.closest("button[id]"):null
if(!button||button.disabled||!aifdState.root||!aifdState.root.contains(button))return
const action=AIFD_ACTIONS[button.id]
if(action)action()
}
function aifdOnChange(event){
const el=event.target
if(!el||!el.dataset)return
if(el.dataset.aifdSource){if(el.checked)aifdState.sources.selected.add(el.dataset.aifdSource);else aifdState.sources.selected.delete(el.dataset.aifdSource);aifdClearPreview();aifdRenderSources();return}
if(el.dataset.aifdDraft){if(el.checked)aifdState.drafts.selected.add(el.dataset.aifdDraft);else aifdState.drafts.selected.delete(el.dataset.aifdDraft);aifdSyncButtons();return}
if(el.id==="aifdKind"||el.id==="aifdPerRecord"){aifdClearPreview();return}
if(el.id==="aifdConsent")aifdSyncButtons()
}
function aifdOnInput(event){if(event.target&&event.target.id==="aifdPerRecord"&&aifdState.preview)aifdClearPreview()}
function aifdReset(){aifdState.sources={items:[],selected:new Set()};aifdState.drafts={items:[],selected:new Set()};aifdClearPreview();aifdRenderSources();aifdRenderDrafts()}
function aifdMount(root){
const slot=root&&root.querySelector?root.querySelector('[data-aif-slot="drafting"]'):null
const body=slot?slot.querySelector("#aifDraftingBody"):null
if(!slot||!body)return Promise.resolve(null)
if(body.querySelector("#aifdApp")&&aifdState.body===body)return Promise.all([aifdLoadStatus(),aifdLoadDrafts()])
if(aifdState.loading&&aifdState.body===body)return aifdState.loading
const token=++aifdState.token
aifdState.body=body
aifdState.loading=fetch(AIFD_FRAGMENT_URL).then((response)=>response.text()).then((html)=>{
if(token!==aifdState.token)return null
body.innerHTML=html
aifdState.root=body
body.addEventListener("click",aifdOnClick)
body.addEventListener("change",aifdOnChange)
body.addEventListener("input",aifdOnInput)
slot.classList.remove("hidden")
aifdReset()
return Promise.all([aifdLoadStatus(),aifdLoadDrafts()])
}).catch(()=>{if(token===aifdState.token)body.textContent="AI drafting could not be loaded."}).then((value)=>{aifdState.loading=null;return value})
return aifdState.loading
}
function aifdOnScopeChange(){if(!aifdState.root)return;aifdReset();aifdLoadDrafts()}
if(typeof document!=="undefined"&&document.addEventListener){document.addEventListener("loya:ai-futures-ready",(event)=>{const root=event&&event.detail&&event.detail.root;if(root)aifdMount(root)});document.addEventListener("loya:ai-futures-scope",aifdOnScopeChange)}
if(typeof module!=="undefined"&&module.exports)module.exports={AIFD_BRIDGE_METHODS,AIFD_RECORD_LIMIT,AIFD_PER_RECORD_LIMIT,AIFD_REASON_LABELS,aifdEsc,aifdIds,aifdPerRecord,aifdKind,aifdRequest,aifdStatusCall,aifdApprovedCall,aifdPreviewCall,aifdRunCall,aifdListCall,aifdDiscardCall,aifdDecideCall,aifdReasonText,aifdStatusLine,aifdDraftable,aifdSourcesHtml,aifdConsentHtml,aifdRunLine,aifdFieldsHtml,aifdDraftsHtml,aifdDecideLine}
