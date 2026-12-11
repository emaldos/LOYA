const TOOLS_OSINT_TOUCH_LABELS={local:"Local only",passive:"Public sources",contacts_target:"Contacts the target",contacts_third_parties:"Contacts third parties"}
const TOOLS_OSINT_CONFIRM_TOUCHES=["contacts_third_parties"]
const TOOLS_OSINT_JSON_LINE=/^{"/
const TOOLS_OSINT_FOUND_LINE=/^\[\+\]\s+\S/
const TOOLS_OSINT_NAME_LINE=/^(?:[A-Za-z0-9_%+.-]+@)?(?:[A-Za-z0-9_-]+\.)+[A-Za-z]{2,63}\.?$/
const TOOLS_OSINT_STORE_TEXT={keyring:"Saved in the OS keyring",encrypted:"Saved in the encrypted database",session:"Kept for this session only"}
function toolsOsintText(value){return value===undefined||value===null?"":String(value)}
function toolsOsintTouchLabel(touches){return TOOLS_OSINT_TOUCH_LABELS[toolsOsintText(touches)]||""}
function toolsOsintNeedsConfirmFor(touches){return TOOLS_OSINT_CONFIRM_TOUCHES.indexOf(toolsOsintText(touches))>=0}
function toolsOsintBadgeFor(touches){
if(!toolsOsintNeedsConfirmFor(touches))return null
return {tone:"third",label:"contacts third parties",title:"Sends what you search for to many third-party websites. LOYA asks before the first run per profile."}
}
function toolsOsintSpecFor(tool,specs){
const slot=tool&&tool.integration
if(!slot||!slot.key)return null
return (Array.isArray(specs)?specs:[]).find((spec)=>spec&&spec.key===slot.key&&(Number(slot.version)||1)<=(Number(spec.version)||1))||null
}
function toolsOsintTouchesFor(tool,spec){const value=toolsOsintText(spec&&spec.touches?spec.touches:tool&&tool.touches);return TOOLS_OSINT_TOUCH_LABELS[value]?value:""}
function toolsOsintProgram(binary){return toolsOsintText(binary).split(/[\\/]/).pop().toLowerCase().replace(/\.(?:exe|py)$/,"")}
function toolsOsintScopeInputsFor(tool,spec){
const kinds=(spec&&Array.isArray(spec.inputs)?spec.inputs:[]).filter((kind)=>kind==="username"||kind==="email")
return kinds.length?{kinds:kinds.slice(),program:toolsOsintProgram(tool&&tool.binary)}:null
}
function toolsOsintCommandTool(command,tools){
const words=toolsOsintText(command).trim().replace(/^cd\s+[^&;]*&&\s*/,"").replace(/^export\s+[^;]*;\s*/,"").replace(/^(?:sudo|doas)\s+(?:-\S+\s+)*/,"").replace(/^proxychains4?\s+(?:-q\s+|-f\s+\S+\s+)*/,"").split(/\s+/)
const name=toolsOsintProgram(words[0]||"")
if(!name)return null
return (Array.isArray(tools)?tools:[]).find((tool)=>tool&&!tool.hidden&&tool.kind!=="gui"&&tool.integration&&toolsOsintProgram(tool.binary)===name)||null
}
function toolsOsintResultCount(key,output){
const lines=toolsOsintText(output).replace(/\x1b\[[0-9;?]*[A-Za-z]/g,"").split(/\r?\n/).map((line)=>line.trim()).filter(Boolean)
const found=lines.filter((line)=>TOOLS_OSINT_FOUND_LINE.test(line)).length
if(found||["sherlock","maigret","holehe"].indexOf(toolsOsintText(key))>=0)return found
const json=lines.filter((line)=>TOOLS_OSINT_JSON_LINE.test(line)).length
if(json)return json
return lines.filter((line)=>TOOLS_OSINT_NAME_LINE.test(line)).length
}
function toolsOsintKeyStateText(state){
if(!state||!state.set)return state&&state.stored_but_locked?"Saved, unlock LOYA NG to use it":"Not set"
return (TOOLS_OSINT_STORE_TEXT[state.store]||"Saved")+(state.masked?", "+state.masked:"")
}
function toolsOsintResultMessage(name,count){return toolsOsintText(name||"The tool")+" found "+count+" result"+(count===1?"":"s")}
function toolsOsintEl(tag,className,content){
const node=document.createElement(tag)
if(className)node.className=className
if(content!==undefined&&content!==null)node.textContent=String(content)
return node
}
function toolsOsintList(className,items){
const list=toolsOsintEl("ul",className)
;(items||[]).forEach((item)=>list.appendChild(toolsOsintEl("li","",item)))
return list
}
function toolsOsintPrivacyRowNode(row){
const item=toolsOsintEl("section","tl-osint-row")
const head=toolsOsintEl("div","tl-osint-row-head")
head.appendChild(toolsOsintEl("strong","tl-osint-row-name",row.tool||row.label||row.key))
const chip=toolsOsintEl("span","tl-badge tl-osint-touch is-"+toolsOsintText(row.touches).replace(/[^a-z_]/g,""),row.touches_label||toolsOsintTouchLabel(row.touches))
head.appendChild(chip)
if(row.confirm)head.appendChild(toolsOsintEl("span","tl-osint-row-note","Asks before the first run per profile"))
item.appendChild(head)
item.appendChild(toolsOsintEl("p","tl-osint-row-label","Contacts"))
item.appendChild(toolsOsintList("tl-osint-row-list",row.contacts))
if(row.sends)item.appendChild(toolsOsintEl("p","tl-osint-row-sends","Sends: "+row.sends))
const providers=(row.providers||[]).map((provider)=>provider.label+" ("+provider.host+")")
if(providers.length)item.appendChild(toolsOsintEl("p","tl-osint-row-keys","Keys you add here go only to: "+providers.join(", ")+". They reach the tool in a private config file ("+row.key_flag+"), never on the command line."))
else if(row.key_note)item.appendChild(toolsOsintEl("p","tl-osint-row-keys",row.key_note))
return item
}
function toolsOsintPrivacyNode(info){
const box=toolsOsintEl("div","tl-osint-privacy")
box.appendChild(toolsOsintList("tl-osint-never",(info&&info.never)||[]))
;((info&&info.rows)||[]).forEach((row)=>box.appendChild(toolsOsintPrivacyRowNode(row)))
return box
}
const LoyaToolsOsint=(function(){
const state={overview:null,loading:null,sessionAcks:new Set(),toast:{}}
function call(name,args){return typeof bridgeCall==="function"?Promise.resolve(bridgeCall("tools."+name,args||[])):Promise.reject(new Error("The bridge is not ready."))}
function say(message,kind,options){if(typeof showToast==="function")showToast(message,kind,undefined,options)}
function messageOf(error){return error&&error.message?String(error.message):toolsOsintText(error)||"Something went wrong"}
function runtime(){return typeof LoyaTools!=="undefined"&&LoyaTools?LoyaTools:null}
function specs(){const api=runtime();return api&&typeof api.integrations==="function"?api.integrations():[]}
function specOf(tool){return toolsOsintSpecFor(tool,specs())}
function touchesOf(tool){return toolsOsintTouchesFor(tool,specOf(tool))}
function badge(tool){return toolsOsintBadgeFor(touchesOf(tool))}
function scopeInputs(tool){return toolsOsintScopeInputsFor(tool,specOf(tool))}
function load(force){
if(state.loading)return state.loading
if(state.overview&&!force)return Promise.resolve(state.overview)
state.loading=call("osint_overview").then((overview)=>{state.loading=null;state.overview=overview&&typeof overview==="object"?overview:null;state.toast=Object.assign({},state.overview&&state.overview.result_toast||{});return state.overview},(error)=>{state.loading=null;throw error})
return state.loading
}
function confirmBody(tool,info,targetName){
const body=toolsOsintEl("div","tl-osint-confirm")
body.appendChild(toolsOsintEl("p","tl-osint-confirm-lead",toolsOsintText(tool.name)+" contacts these places:"))
body.appendChild(toolsOsintList("tl-osint-row-list",info.contacts||[]))
if(info.sends)body.appendChild(toolsOsintEl("p","tl-osint-row-sends","Sends: "+info.sends))
body.appendChild(toolsOsintEl("p","tl-osint-confirm-note",info.remembered?"Run it only for an authorized engagement. LOYA asks once for "+(targetName||"this profile")+".":"No profile is chosen, so LOYA asks again next time LOYA NG starts."))
return body
}
function ask(tool,info,targetName){
if(typeof LoyaProfileCard==="undefined"||!LoyaProfileCard){
if(typeof appConfirm!=="function")return Promise.resolve(false)
return Promise.resolve(appConfirm(toolsOsintText(tool.name)+" contacts third parties. Run it?",{okLabel:"Run",cancelLabel:"Cancel"})).then((yes)=>yes===true)
}
return new Promise((resolve)=>{
let answered=false
const finish=(value)=>{if(answered)return;answered=true;resolve(value)}
LoyaProfileCard.open({title:"Contacts third parties",icon:"globe",subtitle:toolsOsintText(tool.name),size:"sm",className:"tl-osint-confirm-card",body:confirmBody(tool,info,targetName),actions:[{id:"cancel",label:"Cancel"},{id:"run",label:"Run "+toolsOsintText(tool.name),kind:"primary"}],onAction:(id,card)=>{if(id==="run"){finish(true);card.close("action")}return true},onClose:()=>finish(false)})
})
}
function confirmThirdParty(tool,context){
const touches=touchesOf(tool)
if(!toolsOsintNeedsConfirmFor(touches))return Promise.resolve(true)
const targetId=toolsOsintText(context&&context.targetId)
const sessionKey=toolsOsintText(tool.id)+"|"
if(!targetId&&state.sessionAcks.has(sessionKey))return Promise.resolve(true)
const fallback={needed:true,remembered:!!targetId,contacts:(specOf(tool)||{}).contacts||[],sends:(specOf(tool)||{}).sends||""}
return call("osint_ack_state",[tool.id,targetId]).catch(()=>fallback).then((info)=>{
if(info&&info.needed===false)return true
return ask(tool,info||fallback,toolsOsintText(context&&context.targetName)).then((yes)=>{
if(!yes)return false
if(!targetId)state.sessionAcks.add(sessionKey)
return call("osint_acknowledge",[tool.id,targetId]).catch(()=>null).then(()=>true)
})
})
}
function release(plan){const token=plan&&plan.osint_keys&&plan.osint_keys.token;return token?call("osint_release",[token]).catch(()=>null):Promise.resolve(null)}
function jobOutput(tab,job){
if(!tab||!job)return ""
const buffer=toolsOsintText(tab.buffer)
const start=Number(job.startIdx)
if(!Number.isFinite(start))return ""
const end=job.endIdx===null||job.endIdx===undefined?buffer.length:Number(job.endIdx)
return buffer.slice(start,end)
}
function reviewJob(job){
if(typeof termImportJob!=="function"){say("Open LOYA's main window to review the results","error");return null}
return termImportJob({job_key:job.jobId||job.job_key,command:job.command,session_id:job.sessionId||job.session_id,state:"done"}).catch((error)=>say(messageOf(error),"error"))
}
function jobEnded(tab,job,result){
if(!job||!result||Number(result.exitCode)!==0)return null
const api=runtime()
if(!api||!api.loaded())return null
const tool=toolsOsintCommandTool(job.command,api.list())
const spec=tool?specOf(tool):null
if(!spec||!state.toast[spec.key])return null
const count=toolsOsintResultCount(spec.key,jobOutput(tab,job))
if(!count)return null
const message=toolsOsintResultMessage(tool.name,count)
const record=Object.assign({},job,{sessionId:tab&&tab.sessionId})
say(message,undefined,{action:{label:"Review in OSINT",onClick:()=>reviewJob(record)}})
return {count,message,key:spec.key}
}
function providerRow(provider,onSaved){
const row=toolsOsintEl("div","tl-osint-key")
const head=toolsOsintEl("div","tl-osint-key-head")
head.appendChild(toolsOsintEl("strong","tl-osint-key-name",provider.label))
head.appendChild(toolsOsintEl("span","tl-osint-key-host",provider.host))
const status=toolsOsintEl("span","tl-osint-key-state",toolsOsintKeyStateText(provider.state))
status.setAttribute("role","status")
head.appendChild(status)
row.appendChild(head)
const fields=toolsOsintEl("div","tl-osint-key-fields")
const inputs={}
;(provider.fields||[]).forEach((field)=>{
const label=toolsOsintEl("label","tl-osint-key-field")
label.appendChild(toolsOsintEl("span","tl-field-label",field.label))
const input=toolsOsintEl("input","tl-input is-mono")
input.type="password"
input.autocomplete="off"
input.spellcheck=false
input.setAttribute("aria-label",provider.label+" "+field.label)
label.appendChild(input)
inputs[field.id]=input
fields.appendChild(label)
})
const save=toolsOsintEl("button","tl-btn","Save")
save.type="button"
const remove=toolsOsintEl("button","tl-btn","Remove")
remove.type="button"
remove.disabled=!(provider.state&&(provider.state.set||provider.state.stored_but_locked))
fields.appendChild(save)
fields.appendChild(remove)
row.appendChild(fields)
const done=(next)=>{Object.keys(inputs).forEach((id)=>{inputs[id].value=""});status.textContent=toolsOsintKeyStateText(next);remove.disabled=!(next&&(next.set||next.stored_but_locked));provider.state=next;if(typeof onSaved==="function")onSaved(provider)}
save.addEventListener("click",()=>{
const values={}
Object.keys(inputs).forEach((id)=>{values[id]=inputs[id].value.trim()})
if(Object.keys(values).some((id)=>!values[id])){status.textContent="Fill every field first";return}
save.disabled=true
call("osint_key_set",[provider.id,values]).then((next)=>{save.disabled=false;done(next)}).catch((error)=>{save.disabled=false;status.textContent=messageOf(error)})
})
remove.addEventListener("click",()=>{
remove.disabled=true
call("osint_key_clear",[provider.id]).then(done).catch((error)=>{remove.disabled=false;status.textContent=messageOf(error)})
})
return row
}
function storageNote(storage){
if(storage&&storage.keyring)return "Keys go to the OS keyring. LOYA NG never shows a key again after you save it."
if(storage&&storage.encrypted)return "Keys go to the encrypted database. LOYA NG never shows a key again after you save it."
return "No OS keyring and no encryption at rest: keys are kept for this session only."
}
function keysNode(overview,providerIds){
const box=toolsOsintEl("div","tl-osint-keys")
box.appendChild(toolsOsintEl("p","tl-field-hint",storageNote(overview&&overview.storage)))
const wanted=Array.isArray(providerIds)?providerIds:null
;((overview&&overview.providers)||[]).filter((provider)=>!wanted||wanted.indexOf(provider.id)>=0).forEach((provider)=>box.appendChild(providerRow(provider)))
return box
}
function openKeys(tool){
if(typeof LoyaProfileCard==="undefined"||!LoyaProfileCard)return Promise.resolve(null)
return load(true).then((overview)=>{
const spec=tool?specOf(tool):null
const ids=spec&&Array.isArray(spec.providers)&&spec.providers.length?spec.providers:null
const body=keysNode(overview,ids)
body.appendChild(toolsOsintEl("p","tl-field-hint","Keys reach amass, subfinder and h8mail in a private config file that is removed when the job ends. theHarvester, SpiderFoot, recon-ng and asnmap keep their keys in their own settings."))
return LoyaProfileCard.open({title:"OSINT API keys",icon:"key",subtitle:tool?toolsOsintText(tool.name):"",size:"md",className:"tl-ed tl-osint-keys-card",body,actions:[{id:"cancel",label:"Close",kind:"primary"}]})
}).catch((error)=>{say(messageOf(error),"error");return null})
}
function openPrivacy(){
if(typeof LoyaProfileCard==="undefined"||!LoyaProfileCard)return Promise.resolve(null)
return call("osint_privacy").then((info)=>LoyaProfileCard.open({title:"What OSINT tools contact",icon:"shield",size:"lg",className:"tl-ed tl-osint-privacy-card",body:toolsOsintPrivacyNode(info),actions:[{id:"keys",label:"API keys",icon:"key"},{id:"cancel",label:"Close",kind:"primary"}],onAction:(id,card)=>{if(id==="keys"){card.close("action");openKeys(null)}return true}})).catch((error)=>{say(messageOf(error),"error");return null})
}
function mountEditor(body,tool){
const spec=tool?specOf(tool):null
const touches=toolsOsintTouchesFor(tool,spec)
if(!body||!spec||!touches)return null
const section=toolsOsintEl("section","tl-osint-ed")
section.setAttribute("aria-label","OSINT")
const head=toolsOsintEl("div","tl-osint-ed-head")
head.appendChild(toolsOsintEl("span","tl-field-label","OSINT"))
head.appendChild(toolsOsintEl("span","tl-badge tl-osint-touch is-"+touches,toolsOsintTouchLabel(touches)))
section.appendChild(head)
if((spec.contacts||[]).length)section.appendChild(toolsOsintList("tl-osint-row-list",spec.contacts))
if(spec.parses_output){
const toggle=toolsOsintEl("label","tl-check")
const box=toolsOsintEl("input","")
box.type="checkbox"
box.checked=!!state.toast[spec.key]
toggle.appendChild(box)
toggle.appendChild(toolsOsintEl("span","","When a run ends well, offer to review the results"))
box.addEventListener("change",()=>{
box.disabled=true
call("osint_set_result_toast",[tool.id,box.checked]).then((next)=>{box.disabled=false;state.toast=Object.assign({},next||{})}).catch((error)=>{box.disabled=false;box.checked=!box.checked;say(messageOf(error),"error")})
})
section.appendChild(toggle)
}
const keys=toolsOsintEl("div","tl-osint-ed-keys")
section.appendChild(keys)
if(Array.isArray(spec.providers)&&spec.providers.length)load(true).then((overview)=>{keys.appendChild(keysNode(overview,spec.providers))}).catch(()=>{keys.appendChild(toolsOsintEl("p","tl-field-hint","The key settings could not be loaded."))})
else if(spec.key_note)keys.appendChild(toolsOsintEl("p","tl-field-hint",spec.key_note))
body.appendChild(section)
if(!state.overview)load(false).then(()=>{const box=section.querySelector('input[type="checkbox"]');if(box)box.checked=!!state.toast[spec.key]}).catch(()=>null)
return section
}
function openReview(targetId){
const id=toolsOsintText(targetId)
if(!id)return Promise.resolve(null)
const go=typeof goToPage==="function"?goToPage("targets"):null
return Promise.resolve(go).then(()=>typeof profilesOpenFormFor==="function"?profilesOpenFormFor(id,{view:"osint"}):null).then(()=>{if(typeof osvReviewToggle==="function")setTimeout(()=>{try{osvReviewToggle(true)}catch(_){}},300)})
}
function watchTools(){const api=runtime();if(api&&typeof api.onChange==="function")api.onChange(()=>{if(!state.overview&&!state.loading)load(false).catch(()=>null)})}
if(typeof document!=="undefined"&&document.addEventListener){if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",watchTools);else watchTools()}
return {load,specOf,touchesOf,badge,scopeInputs,confirmThirdParty,release,jobEnded,openKeys,openPrivacy,mountEditor,openReview,state}
})()
function toolsOsintJobEnded(tab,job,result){try{return LoyaToolsOsint.jobEnded(tab,job,result)}catch(error){return null}}
if(typeof module!=="undefined"&&module.exports)module.exports={TOOLS_OSINT_TOUCH_LABELS,TOOLS_OSINT_CONFIRM_TOUCHES,toolsOsintTouchLabel,toolsOsintNeedsConfirmFor,toolsOsintBadgeFor,toolsOsintSpecFor,toolsOsintTouchesFor,toolsOsintProgram,toolsOsintScopeInputsFor,toolsOsintCommandTool,toolsOsintResultCount,toolsOsintKeyStateText,toolsOsintResultMessage,toolsOsintPrivacyRowNode,toolsOsintPrivacyNode,toolsOsintJobEnded,LoyaToolsOsint}
