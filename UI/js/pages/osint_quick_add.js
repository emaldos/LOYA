function osvQuickOpen(){
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return}
osvState.quick.open=true
osvQuickRender()
const input=osvState.dom.quick.querySelector(".osv-quick-input")
if(input){input.focus();input.select()}
}
function osvQuickClose(){
const quick=osvState.quick
quick.open=false
clearTimeout(quick.timer)
quick.token++
osvQuickRender()
const add=osvState.dom&&osvState.dom.head.querySelector(".osv-add")
if(add&&!add.disabled)add.focus()
}
function osvQuickRender(){
const box=osvState.dom&&osvState.dom.quick
if(!box)return
const quick=osvState.quick
box.classList.toggle("is-hidden",!quick.open)
if(!quick.open){osvClear(box);return}
if(!box.firstChild){
const row=osvEl("div","osv-quick-row")
row.appendChild(osvIcon("osint-quick-add","osv-quick-icon"))
const input=osvEl("input","osv-quick-input","",{type:"text",placeholder:"email jane.example@example.com",autocomplete:"off",spellcheck:"false",maxlength:"500","aria-label":"Quick add: a kind, then a value","aria-describedby":"osvQuickPreview",role:"combobox","aria-expanded":"false","aria-controls":"osvQuickHints"})
input.value=quick.line
row.appendChild(input)
const add=osvButton("pf-button pf-button-primary osv-quick-go","Add","add",{title:"Add (Enter)"})
const help=osvButton("pf-icon-button osv-quick-help","","info",{"aria-label":"Quick add help",title:"How quick add works"})
const close=osvButton("pf-icon-button osv-quick-close","","close",{"aria-label":"Close quick add",title:"Close (Esc)"})
row.append(add,help,close)
box.appendChild(row)
box.appendChild(osvEl("div","osv-quick-hints","",{id:"osvQuickHints",role:"listbox","aria-label":"Suggestions"}))
box.appendChild(osvEl("div","osv-quick-preview","",{id:"osvQuickPreview","aria-live":"polite"}))
input.addEventListener("input",()=>{quick.line=input.value;quick.server=null;osvQuickPaint();osvQuickAskServer()})
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"){event.preventDefault();event.stopPropagation();osvQuickSubmit();return}
if(event.key==="Tab"&&!event.shiftKey){const hint=box.querySelector(".osv-quick-hint");const suggestion=oqcSuggest(input.value);if(hint&&suggestion.items.length&&suggestion.items.length<=3&&!/\s$/.test(input.value)&&input.value){event.preventDefault();osvQuickApply(suggestion.items[0])}}
})
add.addEventListener("click",()=>osvQuickSubmit())
close.addEventListener("click",()=>osvQuickClose())
help.addEventListener("click",()=>osvQuickHelp(help))
box.querySelector(".osv-quick-hints").addEventListener("click",(event)=>{const hint=event.target.closest("[data-hint]");if(hint)osvQuickApply(hint.dataset.hint)})
}
osvQuickPaint()
}
function osvQuickApply(word){
const box=osvState.dom.quick,input=box.querySelector(".osv-quick-input")
input.value=oqcApplySuggestion(input.value,word)
osvState.quick.line=input.value
osvState.quick.server=null
input.focus()
osvQuickPaint()
osvQuickAskServer()
}
function osvQuickItem(item){
const chip=osvEl("span","osv-quick-item"+(item.held?" is-held":"")+(item.exists?" is-known":""))
chip.appendChild(osvIcon("osint-"+item.icon))
chip.appendChild(osvEl("span","osv-quick-kind",item.typeLabel))
chip.appendChild(osvEl("span","osv-quick-value",item.value))
if(item.exists)chip.appendChild(osvEl("span","osv-quick-tag","already known"))
return chip
}
function osvQuickPaint(){
const box=osvState.dom&&osvState.dom.quick
if(!box||!box.firstChild)return
const quick=osvState.quick
const preview=oqcPreview(quick.line)
const out=box.querySelector(".osv-quick-preview"),hints=box.querySelector(".osv-quick-hints"),input=box.querySelector(".osv-quick-input"),add=box.querySelector(".osv-quick-go")
osvClear(out)
osvClear(hints)
const suggestion=oqcSuggest(quick.line)
if(suggestion.items.length){
hints.appendChild(osvEl("span","osv-quick-hint-title",suggestion.kind==="relation"?"Then, if you want, a relation:":"Kinds:"))
suggestion.items.forEach((word)=>hints.appendChild(osvEl("button","osv-quick-hint",word.replace(/_/g," "),{type:"button",role:"option","data-hint":word,tabindex:"-1"})))
}
input.setAttribute("aria-expanded",String(suggestion.items.length>0))
input.classList.toggle("is-invalid",preview.state==="invalid")
add.disabled=!preview.ok||quick.busy
if(preview.state==="empty"){out.appendChild(osvEl("span","osv-quick-note","Type a kind and a value. Example: person \"Jane Example\" works_for org \"Example Corp\""));return}
const line=osvEl("div","osv-quick-line")
preview.items.forEach((item,index)=>{
if(index===1&&preview.relation)line.appendChild(osvEl("span","osv-quick-relation",preview.relation.label))
line.appendChild(osvQuickItem(item))
})
if(preview.items.length===1&&preview.relation)line.appendChild(osvEl("span","osv-quick-relation",preview.relation.label))
if(line.firstChild)out.appendChild(line)
if(preview.state==="invalid"){out.appendChild(osvEl("span","osv-quick-error",preview.message,{role:"alert"}));return}
preview.items.filter((item)=>item.note).forEach((item)=>out.appendChild(osvEl("span","osv-quick-note"+(item.held?" is-warn":""),item.note)))
if(quick.server&&!quick.server.ok)out.appendChild(osvEl("span","osv-quick-error",quick.server.error,{role:"alert"}))
if(quick.server&&quick.server.ok){
quick.server.held.forEach((item)=>out.appendChild(osvEl("span","osv-quick-note is-warn",item.text||orcReason(item.reason).text)))
if(!quick.server.writable)out.appendChild(osvEl("span","osv-quick-note is-warn","Preview only: "+(oscWriteReason(osvState.access)||"record an authorization first").toLowerCase()))
}
out.appendChild(osvEl("span","osv-quick-note osv-quick-enter","Enter adds it"))
}
function osvQuickAskServer(){
const quick=osvState.quick
clearTimeout(quick.timer)
const token=++quick.token
if(!oqcParse(quick.line).ok)return
const line=oqcWireLine(quick.line)
if(!line)return
quick.timer=setTimeout(()=>{
osvCall("quick_add",[osvState.targetId,line,true]).then((raw)=>{if(token!==quick.token||!quick.open)return;quick.server=oqcNormalizeServer(raw);osvQuickPaint()}).catch((error)=>{
if(token!==quick.token||!quick.open)return
const text=oscErrorText(error,"")
if(!text||/bridge m(ethod m)?issing/.test(text))return
quick.server=oqcNormalizeServer({error:text})
osvQuickPaint()
})
},350)
}
function osvQuickSubmit(){
const quick=osvState.quick
if(quick.busy)return
const parsed=oqcParse(quick.line)
if(!parsed.ok){osvQuickPaint();return}
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return}
quick.busy=true
clearTimeout(quick.timer)
quick.token++
osvQuickPaint()
osvCall("quick_add",[osvState.targetId,oqcWireLine(quick.line),false]).then((raw)=>{
quick.busy=false
const result=oqcNormalizeServer(raw)
if(!result.ok){quick.server=result;osvQuickPaint();return}
osvToast(oqcResultText(result),result.held.length?"warning":undefined)
quick.line=""
quick.server=null
const input=osvState.dom&&osvState.dom.quick.querySelector(".osv-quick-input")
if(input){input.value="";input.focus()}
osvQuickPaint()
osvReload(true)
}).catch((error)=>{quick.busy=false;quick.server=oqcNormalizeServer({error:oscErrorText(error,"The line could not be added")});osvQuickPaint()})
}
function osvPasteOpen(){
const reason=oscWriteReason(osvState.access)
if(reason){osvToast(reason,"error");return null}
if(typeof LoyaProfileCard==="undefined")return null
const targetId=osvState.targetId
const state={items:[],picked:new Set(),truncated:false}
let opened=null
const body=osvEl("div","osv-form osv-paste")
body.appendChild(osvEl("p","osv-form-text","Paste text from a note, a mail or a tool. LOYA finds emails, domains, hosts, phones, accounts, usernames and ASNs in it, and you choose what is added."))
const area=osvEl("textarea","pf-input osv-paste-text","",{rows:"9",maxlength:String(OQC_PASTE_TEXT_MAX),spellcheck:"false",autocomplete:"off","aria-label":"Text to search for entities",placeholder:"Paste text here"})
const found=osvEl("div","osv-paste-found is-hidden","",{role:"group","aria-label":"Found entities"})
const error=osvEl("p","osv-form-error is-hidden","",{role:"alert"})
body.append(area,found,error)
const fail=(text)=>{error.textContent=text||"";error.classList.toggle("is-hidden",!text)}
const textActions=[{id:"cancel",label:"Cancel"},{id:"find",label:"Find entities",kind:"primary"}]
const sync=(card)=>card.setAction("add",{label:state.picked.size?"Add "+state.picked.size:"Add",disabled:!state.picked.size})
const draw=(card)=>{
osvClear(found)
found.appendChild(osvEl("p","osv-form-text",state.items.length?oscPlural(state.items.length,"entity","entities")+" found"+(state.truncated?", the text holds more":"")+". Everything you add lands unchecked. A personal mailbox is held for review instead of stored.":"Nothing that looks like an entity was found in this text."))
oqcPasteGroups(state.items).forEach((group)=>{
const section=osvEl("fieldset","osv-paste-group")
const legend=osvEl("legend","osv-paste-legend")
legend.append(osvIcon("osint-"+group.icon),osvEl("span","",group.label+" ("+group.items.length+")"))
section.appendChild(legend)
group.items.forEach((item)=>{
const row=osvEl("label","osv-paste-row")
const box=osvEl("input","osv-paste-pick","",{type:"checkbox","data-key":item.key})
box.checked=state.picked.has(item.key)
row.append(box,osvEl("span","osv-paste-value",item.value))
if(item.held)row.appendChild(osvEl("span","osv-reason is-warn","Personal mailbox, will be held"))
section.appendChild(row)
})
found.appendChild(section)
})
sync(card)
}
found.addEventListener("change",(event)=>{
const box=event.target.closest(".osv-paste-pick")
if(!box)return
if(box.checked)state.picked.add(box.dataset.key);else state.picked.delete(box.dataset.key)
if(opened)sync(opened)
})
opened=LoyaProfileCard.open({title:"Paste text",subtitle:osvState.view.target.name,icon:"paste",size:"md",body,initialFocus:".osv-paste-text",actions:textActions,onAction:(id,card)=>{
if(id==="back"){found.classList.add("is-hidden");area.classList.remove("is-hidden");fail("");card.setActions(textActions);area.focus();return}
if(id==="find"){
const text=area.value
if(!text.trim()){fail("Paste some text first");area.focus();return}
fail("")
card.setBusy(true)
osvCall("extract",[text]).then((raw)=>{
card.setBusy(false)
const answer=oqcPasteItems(raw)
state.items=answer.items;state.truncated=answer.truncated;state.picked=oqcPasteDefault(answer.items)
area.classList.add("is-hidden")
found.classList.remove("is-hidden")
card.setActions([{id:"cancel",label:"Cancel"},{id:"back",label:"Back to the text"},{id:"add",label:"Add",kind:"primary",disabled:true}])
draw(card)
}).catch((failure)=>{card.setBusy(false);fail(oscErrorText(failure,"The text could not be searched"))})
return}
if(id!=="add")return
const lines=oqcPasteLines(state.items,state.picked)
if(!lines.length){fail("Choose at least one found item");return}
if(osvState.targetId!==targetId){card.close("api");return}
fail("")
card.setBusy(true)
osvCall("paste_commit",[targetId,lines,false]).then((result)=>{
card.close("api")
osvToast(oqcPasteResultText(result),result&&result.osint&&Number(result.osint.held)?"warning":undefined)
osvReload(true)
}).catch((failure)=>{card.setBusy(false);fail(oscErrorText(failure,"The items could not be added"))})
}})
return opened
}
function osvQuickHelp(anchor){
if(typeof LoyaProfileValues==="undefined")return
const body=osvEl("div","osv-quick-helpbox")
body.appendChild(osvEl("p","pf-menu-title","Quick add"))
body.appendChild(osvEl("p","osv-form-text","One line: a kind, a value, and if you want a relation to a second kind and value. Put a value with spaces in quotes."))
const kinds=osvEl("p","osv-form-text")
kinds.appendChild(osvEl("strong","","Kinds: "))
kinds.appendChild(document.createTextNode(OQC_PRIMARY.join(", ")))
body.appendChild(kinds)
const list=osvEl("ul","osv-quick-examples")
OQC_EXAMPLES.forEach((example)=>{const item=osvEl("li");const button=osvEl("button","osv-quick-example",example,{type:"button","data-example":example});item.appendChild(button);list.appendChild(item)})
body.appendChild(list)
body.appendChild(osvEl("p","osv-form-text","Work data only. A personal mailbox or account is held for review instead of stored."))
const pop=LoyaProfileValues.openPopover(anchor,body,{label:"Quick add help",className:"osv-quick-pop",returnFocus:false})
body.addEventListener("click",(event)=>{const button=event.target.closest("[data-example]");if(!button)return;pop.close();const input=osvState.dom.quick.querySelector(".osv-quick-input");input.value=button.dataset.example;osvState.quick.line=input.value;osvState.quick.server=null;input.focus();osvQuickPaint();osvQuickAskServer()})
}
