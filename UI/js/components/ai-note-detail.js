const NOTE_DETAIL_FALLBACK=[
{id:"summary",label:"Summary",words:"80 to 200 words",sections:"1 to 3 sections"},
{id:"medium",label:"Medium",words:"300 to 600 words",sections:"3 to 5 sections"},
{id:"detailed",label:"Detailed",words:"900 to 1800 words",sections:"6 to 10 sections"},
{id:"index",label:"Index",words:"40 to 400 words",sections:"2 to 12 sections"}]
const NOTE_DETAIL_AREAS_MAX=12
const NOTE_DETAIL_AREA_NAME_MAX=60
const NOTE_DETAIL_WRITE_RX=/\b(write|create|make|draft|generate|rewrite|redo|expand|shorten|build|prepare)\b[^.?!\n]{0,80}\bnotes?\b/i
function noteDetailIntent(text){
const value=String(text||"").trim()
if(!value||value.charAt(0)==="/"||/^Note size:/m.test(value))return false
return NOTE_DETAIL_WRITE_RX.test(value)
}
function noteDetailAreas(text){
const value=String(text===undefined||text===null?"":text).trim()
if(!value)return {ok:true,count:0,names:[]}
if(/^\d{1,4}$/.test(value)){
const count=parseInt(value,10)
return count>=1&&count<=NOTE_DETAIL_AREAS_MAX?{ok:true,count,names:[]}:{ok:false,error:"Use a number from 1 to "+NOTE_DETAIL_AREAS_MAX+"."}
}
const names=[]
value.split(/[,;\n]/).map((name)=>name.replace(/\s+/g," ").trim()).filter(Boolean).forEach((name)=>{
if(!names.some((known)=>known.toLowerCase()===name.toLowerCase()))names.push(name)
})
if(names.length>NOTE_DETAIL_AREAS_MAX)return {ok:false,error:"Name at most "+NOTE_DETAIL_AREAS_MAX+" areas."}
if(names.some((name)=>name.length>NOTE_DETAIL_AREA_NAME_MAX))return {ok:false,error:"An area name is at most "+NOTE_DETAIL_AREA_NAME_MAX+" characters."}
return {ok:true,count:names.length,names}
}
function noteDetailView(id,details){
const list=details&&details.length?details:NOTE_DETAIL_FALLBACK
return list.find((detail)=>detail.id===id)||list.find((detail)=>detail.id==="medium")||list[0]
}
function noteDetailChipText(choice,details){
const picked=choice||{}
const parts=["Note size: "+noteDetailView(picked.detail,details).label]
if(picked.areas)parts.push("areas: "+picked.areas)
if(picked.ask_first)parts.push("asks first")
if(!picked.skip_picker)parts.push("asks every time")
return parts.join(", ")
}
function noteDetailJoin(prompt,text,lead){
if(!text)return String(prompt)
return String(prompt)+"\n\n"+(lead?lead+"\n":"")+text
}
const noteDetailState={details:null,choice:null,open:false}
function noteDetailElement(tag,cls,text){
const el=document.createElement(tag)
if(cls)el.className=cls
if(text!==undefined)el.textContent=text
return el
}
function noteDetailLoad(){
if(noteDetailState.choice)return Promise.resolve(noteDetailState)
return bridgeCall("extAgents.note_detail_state",[]).then((state)=>{
noteDetailState.details=state.details
noteDetailState.choice=state.choice
return noteDetailState
})
}
function noteDetailPick(options){
const settings=options||{}
if(noteDetailState.open)return Promise.resolve(null)
noteDetailState.open=true
const current=noteDetailState.choice||{detail:"medium",areas:"",ask_first:false,skip_picker:false}
const details=noteDetailState.details&&noteDetailState.details.length?noteDetailState.details:NOTE_DETAIL_FALLBACK
return new Promise((resolve)=>{
const before=document.activeElement
const overlay=noteDetailElement("div","confirm-overlay note-detail-overlay")
const box=noteDetailElement("div","confirm-box confirm-box-wide glass-panel note-detail-box")
const titleId="noteDetailTitle"+Date.now().toString(36)
box.setAttribute("role","dialog")
box.setAttribute("aria-modal","true")
box.setAttribute("aria-labelledby",titleId)
const title=noteDetailElement("div","confirm-message note-detail-title",settings.title||"How large should the note be?")
title.id=titleId
box.appendChild(title)
const group=noteDetailElement("div","note-detail-options")
group.setAttribute("role","radiogroup")
group.setAttribute("aria-labelledby",titleId)
const radios=details.map((detail)=>{
const label=noteDetailElement("label","note-detail-option")
const radio=noteDetailElement("input","note-detail-radio")
radio.type="radio"
radio.name=titleId
radio.value=detail.id
radio.checked=detail.id===noteDetailView(current.detail,details).id
label.appendChild(radio)
label.appendChild(noteDetailElement("span","note-detail-option-label",detail.label))
label.appendChild(noteDetailElement("span","note-detail-option-hint",detail.id==="index"?"an outline with sections and links":detail.words+", "+detail.sections))
group.appendChild(label)
return radio
})
box.appendChild(group)
const field=noteDetailElement("label","note-detail-field")
field.appendChild(noteDetailElement("span","note-detail-field-label","Areas to cover (optional)"))
const areas=noteDetailElement("input","set-input note-detail-areas")
areas.type="text"
areas.maxLength=NOTE_DETAIL_AREAS_MAX*(NOTE_DETAIL_AREA_NAME_MAX+2)
areas.placeholder="A number such as 4, or names: Recon, Web, Privilege escalation"
areas.value=current.areas||""
field.appendChild(areas)
box.appendChild(field)
const error=noteDetailElement("div","note-detail-error")
error.setAttribute("role","alert")
box.appendChild(error)
const check=(text,checked)=>{
const label=noteDetailElement("label","note-detail-check")
const input=noteDetailElement("input","note-detail-check-box")
input.type="checkbox"
input.checked=!!checked
label.appendChild(input)
label.appendChild(noteDetailElement("span","",text))
box.appendChild(label)
return input
}
const askFirst=check("Ask me first: the AI asks a few short questions before it writes",current.ask_first)
const skip=check("Use this choice without asking next time. The Note size button under the chat changes it.",current.skip_picker)
const actions=noteDetailElement("div","confirm-actions")
const cancelButton=noteDetailElement("button","confirm-cancel","Cancel")
cancelButton.type="button"
const okButton=noteDetailElement("button","confirm-ok",settings.okLabel||"Write the note")
okButton.type="button"
actions.appendChild(cancelButton)
actions.appendChild(okButton)
box.appendChild(actions)
overlay.appendChild(box)
const close=(value)=>{
document.removeEventListener("keydown",onKey,true)
overlay.remove()
noteDetailState.open=false
if(before&&before.focus)try{before.focus()}catch(error){}
resolve(value)
}
const cancel=()=>close(null)
const accept=()=>{
const parsed=noteDetailAreas(areas.value)
if(!parsed.ok){error.textContent=parsed.error;areas.focus();return}
const picked=radios.find((radio)=>radio.checked)
close({detail:picked?picked.value:"medium",areas:parsed.names.length?parsed.names.join(", "):parsed.count?String(parsed.count):"",ask_first:askFirst.checked,skip_picker:skip.checked})
}
function onKey(event){
if(event.key==="Enter"&&event.target===areas){event.preventDefault();accept();return}
if(typeof confirmTrapKey==="function")confirmTrapKey(event,box,cancel)
else if(event.key==="Escape"){event.preventDefault();cancel()}
}
document.addEventListener("keydown",onKey,true)
cancelButton.addEventListener("click",cancel)
okButton.addEventListener("click",accept)
overlay.addEventListener("mousedown",(event)=>{if(event.target===overlay)cancel()})
document.body.appendChild(overlay)
const first=radios.find((radio)=>radio.checked)||radios[0]
if(first)first.focus()
})
}
function noteDetailInstructions(options){
const settings=options||{}
return noteDetailLoad().then((state)=>settings.always||!state.choice.skip_picker?noteDetailPick(settings):state.choice).then((choice)=>{
if(!choice)return null
return bridgeCall("extAgents.note_detail_prompt",[choice,true,settings.saving!==false]).then((result)=>{
noteDetailState.choice=result.choice
noteDetailRenderChip()
return result.text
})
})
}
function noteDetailApply(prompt,options){
return noteDetailInstructions(options).then((text)=>text===null?null:noteDetailJoin(prompt,text,options&&options.lead),(error)=>{
if(typeof showStatusIsland==="function")showStatusIsland("Note size was not added: "+(error&&error.message?error.message:"it could not be read"),"error")
return String(prompt)
})
}
function noteDetailRenderChip(){
const chip=document.getElementById("aiNoteDetailChip")
if(!chip)return
chip.textContent=noteDetailChipText(noteDetailState.choice,noteDetailState.details)
}
function noteDetailEdit(){
return noteDetailLoad().then(()=>noteDetailPick({title:"Note size for notes the AI writes",okLabel:"Save"})).then((choice)=>{
if(!choice)return null
return bridgeCall("extAgents.note_detail_save",[choice]).then((saved)=>{
noteDetailState.choice=saved
noteDetailRenderChip()
if(typeof showStatusIsland==="function")showStatusIsland("Note size saved","success")
})
}).catch((error)=>{if(typeof showStatusIsland==="function")showStatusIsland(error&&error.message?error.message:"Note size could not be saved","error")})
}
function noteDetailMountChip(){
const row=document.querySelector("#aiPanel .ai-chat-input-row")
if(!row||document.getElementById("aiNoteDetailChip"))return
const holder=noteDetailElement("div","ai-note-detail-row")
const chip=noteDetailElement("button","ai-note-detail-chip","Note size")
chip.type="button"
chip.id="aiNoteDetailChip"
chip.title="How large the AI writes a note, which areas it covers and whether it asks first"
chip.addEventListener("click",noteDetailEdit)
holder.appendChild(chip)
row.parentNode.insertBefore(holder,row)
noteDetailLoad().then(noteDetailRenderChip).catch(()=>{})
}
