function elementsTabOpenEditor(name){
const core=LoyaElementsCore
const row=elementsTabRowByName(name)
return Promise.all([bridgeCall("targets.element_config",[row?row.key:name]),elementsTabCatalog()]).then(([config])=>{
const source=Object.assign({},config||{})
if(!source.name)source.name=row?row.key:core.stripBraces(name)
const modifiedValue=source.modified!==undefined?source.modified:row?row.modified:undefined
const editor={name:source.name,original:source,builtin:!!(source.builtin_id||(row&&row.builtin_id)),draft:core.cleanDefault(core.draftFromConfig(source)),feedOptions:[],feedSearch:"",choiceSearch:"",choicePage:0,revealed:{},statuses:core.PORT_STATUSES.slice(),modifiedKnown:modifiedValue!==undefined,modified:modifiedValue===true,secret:core.isSecret(source)||core.isSecret(row),collect:!!source.collect_choices,radioName:elementsTabUid("pfElDefault"),card:null,body:null,saving:false}
return Promise.all([elementsTabLoadFeedOptions(editor),elementsTabLoadStatuses(editor)]).then(()=>elementsTabEditorOpenCard(editor))
}).catch((error)=>{showToast(elementsTabError(error,"Could not open the element"),"error");return null})
}
function elementsTabLoadFeedOptions(editor){
return bridgeCall("targets.element_feed_options",[editor.draft.value_type]).then((options)=>{editor.feedOptions=LoyaElementsCore.filterFeedOptions(LoyaElementsCore.normalizeFeedOptions(options,elementsTabState.catalog),editor.draft.value_type,elementsTabState.catalog)}).catch(()=>{editor.feedOptions=[]})
}
function elementsTabLoadStatuses(editor){
if(editor.draft.value_type!=="port")return Promise.resolve()
return bridgeCall("profiles.port_statuses").then((statuses)=>{if(Array.isArray(statuses)&&statuses.length)editor.statuses=statuses.map((status)=>({id:String(status.id),label:String(status.label||status.id)}))}).catch(()=>{})
}
function elementsTabEditorDirty(editor){
const core=LoyaElementsCore
return core.stripBraces(editor.draft.name)!==editor.name||Object.keys(core.buildPatch(editor.original,editor.draft,editor.builtin)).length>0
}
function elementsTabEditorOpenCard(editor){
const body=document.createElement("div")
body.className="pf-el-ed"
editor.body=body
body.innerHTML=`<section class="pf-el-block" data-block="identity"></section><section class="pf-el-block" data-block="selection"></section><section class="pf-el-block" data-block="feeds"></section><section class="pf-el-block" data-block="statuses"></section><section class="pf-el-block" data-block="choices"></section><section class="pf-el-block" data-block="visibility"></section><section class="pf-el-block" data-block="preview"></section><p class="pf-el-error" data-role="error" role="alert" hidden></p>`
elementsTabEditorRenderAll(editor)
elementsTabEditorBind(editor)
const actions=(editor.builtin?[{id:"reset",label:"Reset to default",icon:"refresh",kind:"ghost",disabled:editor.modifiedKnown&&!editor.modified}]:[]).concat([{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save",kind:"primary"}])
editor.card=elementsTabCard({title:"Edit element",icon:"edit",subtitle:"{"+editor.name+"}",size:"lg",className:"pf-el-card pf-el-editor",body,closeOnBackdrop:false,initialFocus:'[data-ed-field="name"]',actions,onAction:(id,card)=>elementsTabEditorAction(editor,id,card),onBeforeClose:(reason)=>reason==="action"||!elementsTabEditorDirty(editor)?true:appConfirm("Discard your changes to this element?",{okLabel:"Discard",cancelLabel:"Keep editing",danger:true}).then((yes)=>!!yes)})
return editor.card?editor:null
}
function elementsTabEditorAction(editor,id,card){
if(id==="save")return elementsTabEditorSave(editor)
if(id==="reset")return elementsTabResetElement(editor.name).then((config)=>{if(config){card.close("action");return elementsTabOpenEditor(editor.name)}return null})
if(id==="cancel"){
const ask=elementsTabEditorDirty(editor)?appConfirm("Discard your changes to this element?",{okLabel:"Discard",cancelLabel:"Keep editing",danger:true}):Promise.resolve(true)
return ask.then((yes)=>{if(yes)card.close("action");return !!yes})
}
return null
}
function elementsTabEditorBlock(editor,name){return editor.body.querySelector(`[data-block="${name}"]`)}
function elementsTabEditorRenderAll(editor){
elementsTabEditorRenderIdentity(editor)
elementsTabEditorRenderSelection(editor)
elementsTabEditorRenderFeeds(editor)
elementsTabEditorRenderStatuses(editor)
elementsTabEditorRenderChoices(editor)
elementsTabEditorRenderVisibility(editor)
elementsTabEditorRenderPreview(editor)
}
function elementsTabEditorRenderIdentity(editor){
const core=LoyaElementsCore
const source=editor.original
const draft=editor.draft
const nameId=elementsTabUid("pfElEdName")
const typeId=elementsTabUid("pfElEdType")
const badges=[editor.builtin?'<span class="pf-el-badge pf-el-badge-builtin"><i class="icon icon-lock" aria-hidden="true"></i>Built-in</span>':'<span class="pf-el-badge pf-el-badge-mine">Mine</span>',editor.modified?'<span class="pf-el-badge pf-el-badge-modified">Modified</span>':"",draft.hidden?'<span class="pf-el-badge pf-el-badge-hidden">Hidden</span>':"",editor.secret?'<span class="pf-el-badge pf-el-badge-secret">Secret</span>':""].join("")
const description=source.description||source.meaning?`<p class="pf-el-desc">${core.escapeHtml(source.description||source.meaning)}</p>`:""
const typeControl=editor.builtin?`<span class="pf-el-type pf-el-type-locked"><i class="icon icon-lock" aria-hidden="true"></i>${core.escapeHtml(core.typeLabel({value_type:draft.value_type,builtin_id:source.builtin_id}))}</span>`:`<select class="pf-el-select" id="${typeId}" data-ed-field="value_type">${core.VALUE_TYPES.map((type)=>`<option value="${type.id}"${type.id===draft.value_type?" selected":""}>${type.label}</option>`).join("")}</select>`
elementsTabEditorBlock(editor,"identity").innerHTML=`<div class="pf-el-ed-badges">${badges}</div><div class="pf-el-grid"><div class="pf-el-field"><label class="pf-el-label" for="${nameId}">Name</label><div class="pf-el-name-box"><span class="pf-el-brace">{</span><input type="text" class="pf-el-input pf-el-mono" id="${nameId}" data-ed-field="name" value="${core.escapeHtml(draft.name)}" autocomplete="off" spellcheck="false"><span class="pf-el-brace">}</span></div></div><div class="pf-el-field"><${editor.builtin?"span":`label for="${typeId}"`} class="pf-el-label">Type</${editor.builtin?"span":"label"}>${typeControl}</div></div>${editor.builtin?'<p class="pf-el-note"><i class="icon icon-lock" aria-hidden="true"></i>Built-in element. A new name keeps its settings; commands and notes are rewritten.</p>':""}${description}<p class="pf-el-note" data-role="rule">${core.escapeHtml(core.valueTypeInfo(draft.value_type).rule)}</p>${editor.secret?'<p class="pf-el-note"><i class="icon icon-eye-off" aria-hidden="true"></i>Secret element: values are masked everywhere. Real credentials stay in Loot.</p>':""}`
}
function elementsTabSegmentHtml(label,act,options,current){
return `<div class="pf-el-seg pf-el-seg-wide" role="radiogroup" aria-label="${label}">${options.map((option)=>`<button type="button" role="radio" class="pf-el-seg-btn${option.value===current?" is-on":""}" aria-checked="${option.value===current?"true":"false"}" tabindex="${option.value===current?"0":"-1"}" data-ed-act="${act}" data-value="${option.value}">${option.label}</button>`).join("")}</div>`
}
function elementsTabEditorRenderSelection(editor){
const core=LoyaElementsCore
const draft=editor.draft
const separatorId=elementsTabUid("pfElEdSeparator")
const choice=core.separatorChoice(draft.separator)
const options=core.SEPARATORS.map((item)=>`<option value="${item.id}"${item.id===choice?" selected":""}>${item.label}</option>`).join("")
const error=draft.multi?core.separatorError(draft.separator):""
elementsTabEditorBlock(editor,"selection").innerHTML=`<h3 class="pf-el-block-title">Selection</h3>${elementsTabSegmentHtml("Selection","multi",[{value:"0",label:"Single value"},{value:"1",label:"Multiple values"}],draft.multi?"1":"0")}<div class="pf-el-multi" data-role="multi-options"${draft.multi?"":" hidden"}><div class="pf-el-field-row"><label class="pf-el-label" for="${separatorId}">Join with</label><select class="pf-el-select" id="${separatorId}" data-ed-field="separator_choice">${options}</select><input type="text" class="pf-el-input pf-el-mono pf-el-sep-input" data-ed-field="separator_custom" maxlength="8" value="${core.escapeHtml(choice==="custom"?draft.separator:"")}" aria-label="Custom separator text" autocomplete="off" spellcheck="false"${choice==="custom"?"":" hidden"}></div><p class="pf-el-error" data-role="separator-error"${error?"":" hidden"}>${core.escapeHtml(error)}</p>${elementsTabSegmentHtml("How runs use several values","mode",[{value:"join",label:"Run once with all values"},{value:"each",label:"Run once per value"}],draft.multi_mode)}<p class="pf-el-note">Run once per value works for single commands and one loop element in action chains. Flow chains and AI runs always join.</p></div>`
}
function elementsTabEditorRenderFeeds(editor){
const core=LoyaElementsCore
const draft=editor.draft
const known=new Set(editor.feedOptions.map((option)=>option.path))
const extra=draft.feeds.filter((path)=>!known.has(path)).map((path)=>({path,label:core.feedLabel(path,elementsTabState.catalog),group:"Set now"}))
const all=extra.concat(editor.feedOptions)
const query=editor.feedSearch.trim().toLowerCase()
const shown=query?all.filter((option)=>(option.label+" "+option.group+" "+option.path).toLowerCase().includes(query)):all
const groups=core.groupFeedOptions(shown).map((group)=>`<div class="pf-el-feed-group" role="group" aria-label="${core.escapeHtml(group.label)}"><div class="pf-el-feed-group-title">${core.escapeHtml(group.label)}</div>${group.options.map((option)=>`<label class="pf-el-check"><input type="checkbox" data-ed-field="feed" value="${core.escapeHtml(option.path)}"${draft.feeds.includes(option.path)?" checked":""}><span>${core.escapeHtml(option.label)}</span></label>`).join("")}</div>`).join("")
const search=all.length>10?`<div class="pf-el-mini-search"><i class="icon icon-search" aria-hidden="true"></i><input type="text" class="pf-el-input" data-ed-field="feed_search" value="${core.escapeHtml(editor.feedSearch)}" placeholder="Find a field..." aria-label="Find a profile field" autocomplete="off" spellcheck="false"></div>`:""
const list=all.length?(shown.length?`<div class="pf-el-feeds">${groups}</div>`:'<p class="pf-el-muted">No field matches.</p>'):'<p class="pf-el-muted">No profile field fits this type. Values come from the choices below or are typed at run time.</p>'
elementsTabEditorBlock(editor,"feeds").innerHTML=`<h3 class="pf-el-block-title">Profile fields it reads <span class="pf-el-count">${draft.feeds.length} selected</span></h3><p class="pf-el-note">Each profile offers the values of these fields for {${core.escapeHtml(core.stripBraces(draft.name)||editor.name)}}, in this order.</p>${search}${list}`
}
function elementsTabEditorRenderStatuses(editor){
const block=elementsTabEditorBlock(editor,"statuses")
const draft=editor.draft
block.hidden=draft.value_type!=="port"
if(block.hidden){block.innerHTML="";return}
const core=LoyaElementsCore
block.innerHTML=`<h3 class="pf-el-block-title">Port statuses that count</h3><div class="pf-el-check-row">${editor.statuses.map((status)=>`<label class="pf-el-check"><input type="checkbox" data-ed-field="status" value="${core.escapeHtml(status.id)}"${draft.port_statuses.includes(status.id)?" checked":""}><span>${core.escapeHtml(status.label)}</span></label>`).join("")}</div><p class="pf-el-note">${draft.port_statuses.length?"Only ports with these statuses are offered.":"None ticked: open ports are offered."}</p>`
}
function elementsTabEditorChoiceRowHtml(editor,index,error){
const core=LoyaElementsCore
const choice=editor.draft.choices[index]
const secret=editor.secret
const masked=secret&&!editor.revealed[choice.id||index]
const position=index+1
const value=core.escapeHtml(choice.value)
const tools=`${secret?`<button type="button" class="pf-el-icon-btn" data-ed-act="choice-reveal" aria-pressed="${masked?"false":"true"}" aria-label="${masked?"Show":"Hide"} choice ${position}"><i class="icon ${masked?"icon-eye":"icon-eye-off"}"></i></button>`:""}<button type="button" class="pf-el-icon-btn" data-ed-act="choice-up" aria-label="Move choice ${position} up"${index===0?" disabled":""}><i class="icon icon-arrow-up"></i></button><button type="button" class="pf-el-icon-btn" data-ed-act="choice-down" aria-label="Move choice ${position} down"${index===editor.draft.choices.length-1?" disabled":""}><i class="icon icon-arrow-down"></i></button><button type="button" class="pf-el-icon-btn" data-ed-act="choice-hide" aria-pressed="${choice.hidden?"true":"false"}" aria-label="${choice.hidden?"Show":"Hide"} choice ${position} in pickers"><i class="icon ${choice.hidden?"icon-eye-off":"icon-eye"}"></i></button>${choice.builtin?'<span class="pf-el-choice-lock"><i class="icon icon-lock" aria-hidden="true"></i><span class="pf-el-sr">Built-in choice</span></span>':`<button type="button" class="pf-el-icon-btn danger" data-ed-act="choice-remove" aria-label="Remove choice ${position}"><i class="icon icon-trash"></i></button>`}`
return `<div class="pf-el-choice${choice.hidden?" is-hidden-choice":""}${error?" has-warning":""}" role="listitem" data-index="${index}"><i class="icon icon-grip pf-el-grip" aria-hidden="true"></i><div class="pf-el-choice-main"><input type="${masked?"password":"text"}" class="pf-el-input pf-el-mono" data-choice-field="value" value="${value}" aria-label="Choice ${position} value" autocomplete="${secret?"new-password":"off"}" spellcheck="false"><input type="text" class="pf-el-input" data-choice-field="label" value="${core.escapeHtml(choice.label)}" placeholder="Label (optional)" aria-label="Choice ${position} label" autocomplete="off" spellcheck="false"><p class="pf-el-choice-warn" data-role="warn"${error?"":" hidden"}><i class="icon icon-info" aria-hidden="true"></i><span>${core.escapeHtml(error||"")}</span></p></div><label class="pf-el-default"><input type="radio" name="${editor.radioName}" data-ed-field="default" value="${index}"${choice.id&&choice.id===editor.draft.default_choice?" checked":""}${choice.hidden?" disabled":""}><span>Default</span></label><div class="pf-el-choice-tools">${tools}</div></div>`
}
function elementsTabEditorRenderChoices(editor){
const core=LoyaElementsCore
const draft=editor.draft
const query=editor.choiceSearch.trim().toLowerCase()
const indexes=draft.choices.map((choice,index)=>index).filter((index)=>!query||(draft.choices[index].value+" "+draft.choices[index].label).toLowerCase().includes(query))
const view=LoyaPager.slice(indexes,editor.choicePage,50)
editor.choicePage=view.page
const errors=core.draftErrors(draft)
const rows=view.rows.map((index)=>elementsTabEditorChoiceRowHtml(editor,index,errors.choices[index])).join("")
const search=draft.choices.length>=10?`<div class="pf-el-mini-search"><i class="icon icon-search" aria-hidden="true"></i><input type="text" class="pf-el-input" data-ed-field="choice_search" value="${core.escapeHtml(editor.choiceSearch)}" placeholder="Find a choice..." aria-label="Find a choice" autocomplete="off" spellcheck="false"></div>`:""
const first=view.rows.length?view.page*50+1:0
const pager=view.pages>1?`<div class="pf-el-choice-pager"><button type="button" class="pf-el-button" data-ed-act="choice-page" data-value="-1"${view.page===0?" disabled":""}>Previous</button><span>Rows ${first} to ${first+view.rows.length-1} of ${indexes.length}</span><button type="button" class="pf-el-button" data-ed-act="choice-page" data-value="1"${view.page>=view.pages-1?" disabled":""}>Next</button></div>`:""
const empty=draft.choices.length?(rows?"":'<p class="pf-el-muted">No choice matches.</p>'):'<p class="pf-el-muted">No choices yet. Choices are offered in the run picker for every profile.</p>'
const collect=editor.collect?'<p class="pf-el-note">Values typed in the run picker with Remember ticked are added here too.</p>':""
const clear=draft.default_choice?'<button type="button" class="pf-el-link" data-ed-act="clear-default">No default choice</button>':""
const tooMany=errors.tooMany?`<p class="pf-el-error">${core.escapeHtml(errors.tooMany)}</p>`:""
elementsTabEditorBlock(editor,"choices").innerHTML=`<div class="pf-el-block-head"><h3 class="pf-el-block-title">Choices <span class="pf-el-count">${draft.choices.length}</span></h3><div class="pf-el-choice-actions"><button type="button" class="pf-el-button" data-ed-act="choice-add"><i class="icon icon-add" aria-hidden="true"></i><span>Add choice</span></button><button type="button" class="pf-el-button" data-ed-act="choice-paste"><i class="icon icon-paste" aria-hidden="true"></i><span>Paste many</span></button><button type="button" class="pf-el-button" data-ed-act="choice-file"><i class="icon icon-file" aria-hidden="true"></i><span>Add from file</span></button><input type="file" class="pf-el-file" data-role="choice-file" accept="${ELEMENTS_TAB_CHOICE_FILE_ACCEPT}" tabindex="-1" aria-hidden="true" hidden><button type="button" class="pf-el-button" data-ed-act="choice-sort"${draft.choices.length>1?"":" disabled"}>A to Z</button>${clear}</div></div>${collect}${search}<div class="pf-el-choices" role="list" aria-label="Choices">${rows}</div>${empty}${pager}${tooMany}`
}
function elementsTabEditorRenderVisibility(editor){
const block=elementsTabEditorBlock(editor,"visibility")
block.hidden=!editor.builtin
if(!editor.builtin){block.innerHTML="";return}
block.innerHTML=`<label class="pf-el-switch"><input type="checkbox" role="switch" data-ed-field="hidden"${editor.draft.hidden?" checked":""}><span class="pf-el-switch-track" aria-hidden="true"></span><span class="pf-el-switch-text"><b>Hidden</b><small>Not registered in new workspaces, not offered in pickers or form chips. Commands that use it still fill.</small></span></label>`
}
function elementsTabEditorRenderPreview(editor){
const core=LoyaElementsCore
const name=core.stripBraces(editor.draft.name)||editor.name
const preview=core.previewOf(name,editor.draft,editor.secret)
elementsTabEditorBlock(editor,"preview").innerHTML=`<h3 class="pf-el-block-title">Preview</h3><div class="pf-el-preview"><code class="pf-el-preview-template">${core.escapeHtml(preview.template)}</code>${preview.lines.map((line)=>`<code class="pf-el-preview-line">${core.escapeHtml(line)}</code>`).join("")}</div>${preview.sampled?'<p class="pf-el-note">Sample values. Profile values and choices replace them at run time.</p>':""}`
}
function elementsTabEditorChoiceChanged(editor){
LoyaElementsCore.cleanDefault(editor.draft)
elementsTabEditorRenderChoices(editor)
elementsTabEditorRenderPreview(editor)
}
function elementsTabEditorFocusChoice(editor,index,field){
const input=editor.body.querySelector(`[data-index="${index}"] [data-choice-field="${field||"value"}"]`)
if(input)input.focus()
}
function elementsTabEditorShowChoice(editor,index){
editor.choiceSearch=""
editor.choicePage=Math.floor(index/50)
elementsTabEditorChoiceChanged(editor)
}
function elementsTabEditorBind(editor){
const body=editor.body
const core=LoyaElementsCore
const draft=editor.draft
body.addEventListener("click",(event)=>{
const button=event.target.closest("[data-ed-act]")
if(!button||button.disabled)return
const act=button.dataset.edAct
const holder=button.closest("[data-index]")
const index=holder?parseInt(holder.dataset.index,10):-1
if(act==="multi"){draft.multi=button.dataset.value==="1";elementsTabEditorRenderSelection(editor);elementsTabEditorRenderPreview(editor);elementsTabEditorFocusSegment(editor,"multi")}
else if(act==="mode"){draft.multi_mode=button.dataset.value==="each"?"each":"join";elementsTabEditorRenderSelection(editor);elementsTabEditorRenderPreview(editor);elementsTabEditorFocusSegment(editor,"mode")}
else if(act==="choice-add"){
if(draft.choices.length>=core.CHOICES_MAX){showToast("Keep at most "+core.CHOICES_MAX+" choices","error");return}
draft.choices.push({id:core.newChoiceId(),value:"",label:"",hidden:false,builtin:false})
elementsTabEditorShowChoice(editor,draft.choices.length-1)
elementsTabEditorFocusChoice(editor,draft.choices.length-1)
}
else if(act==="choice-paste")elementsTabOpenPasteCard(editor)
else if(act==="choice-file"){const picker=body.querySelector('[data-role="choice-file"]');if(picker){picker.value="";picker.click()}}
else if(act==="choice-sort"){draft.choices=core.sortChoices(draft.choices);elementsTabEditorChoiceChanged(editor)}
else if(act==="clear-default"){draft.default_choice="";elementsTabEditorChoiceChanged(editor)}
else if(act==="choice-page"){editor.choicePage+=parseInt(button.dataset.value,10);elementsTabEditorRenderChoices(editor)}
else if(act==="choice-up"||act==="choice-down"){const delta=act==="choice-up"?-1:1;draft.choices=core.moveChoice(draft.choices,index,delta);elementsTabEditorShowChoice(editor,index+delta);const moved=body.querySelector(`[data-index="${index+delta}"] [data-ed-act="${act}"]`);if(moved&&!moved.disabled)moved.focus();else elementsTabEditorFocusChoice(editor,index+delta)}
else if(act==="choice-remove"){draft.choices=core.removeChoice(draft.choices,index);elementsTabEditorChoiceChanged(editor)}
else if(act==="choice-hide"){draft.choices=core.toggleChoiceHidden(draft.choices,index);elementsTabEditorChoiceChanged(editor);const again=body.querySelector(`[data-index="${index}"] [data-ed-act="choice-hide"]`);if(again)again.focus()}
else if(act==="choice-reveal"){const key=draft.choices[index].id||index;editor.revealed[key]=!editor.revealed[key];elementsTabEditorRenderChoices(editor)}
})
body.addEventListener("input",(event)=>{
const target=event.target
const field=target.dataset?target.dataset.edField:""
if(field==="name"){draft.name=target.value;elementsTabEditorRenderPreview(editor);return}
if(field==="separator_custom"){draft.separator=target.value;elementsTabEditorSeparatorError(editor);elementsTabEditorRenderPreview(editor);return}
if(field==="feed_search"){editor.feedSearch=target.value;elementsTabEditorRenderFeeds(editor);elementsTabEditorRefocus(editor,'[data-ed-field="feed_search"]');return}
if(field==="choice_search"){editor.choiceSearch=target.value;editor.choicePage=0;elementsTabEditorRenderChoices(editor);elementsTabEditorRefocus(editor,'[data-ed-field="choice_search"]');return}
const choiceField=target.dataset?target.dataset.choiceField:""
if(!choiceField)return
const holder=target.closest("[data-index]")
const index=parseInt(holder.dataset.index,10)
draft.choices[index][choiceField]=target.value
if(choiceField==="value")elementsTabEditorChoiceWarning(editor,holder,index)
elementsTabEditorRenderPreview(editor)
})
body.addEventListener("change",(event)=>{
const target=event.target
if(target.dataset&&target.dataset.role==="choice-file"){const file=target.files&&target.files[0];target.value="";elementsTabAddChoicesFromFile(editor,file);return}
const field=target.dataset?target.dataset.edField:""
if(field==="value_type")elementsTabEditorSetType(editor,target.value)
else if(field==="separator_choice"){
draft.separator=target.value==="custom"?"":core.separatorFrom(target.value,"")
elementsTabEditorRenderSelection(editor)
elementsTabEditorRenderPreview(editor)
if(target.value==="custom")elementsTabEditorRefocus(editor,'[data-ed-field="separator_custom"]')
}
else if(field==="feed"){
if(target.checked&&!draft.feeds.includes(target.value))draft.feeds.push(target.value)
if(!target.checked)draft.feeds=draft.feeds.filter((path)=>path!==target.value)
const count=elementsTabEditorBlock(editor,"feeds").querySelector(".pf-el-count")
if(count)count.textContent=draft.feeds.length+" selected"
}
else if(field==="status"){
if(target.checked&&!draft.port_statuses.includes(target.value))draft.port_statuses.push(target.value)
if(!target.checked)draft.port_statuses=draft.port_statuses.filter((status)=>status!==target.value)
elementsTabEditorRenderStatuses(editor)
}
else if(field==="default"){const choice=draft.choices[parseInt(target.value,10)];draft.default_choice=choice?choice.id:"";elementsTabEditorChoiceChanged(editor)}
else if(field==="hidden"){draft.hidden=!!target.checked;elementsTabEditorRenderIdentity(editor)}
})
body.addEventListener("keydown",(event)=>{
if(event.altKey&&(event.key==="ArrowUp"||event.key==="ArrowDown")){
const holder=event.target.closest("[data-index]")
if(!holder)return
event.preventDefault()
const index=parseInt(holder.dataset.index,10)
const delta=event.key==="ArrowUp"?-1:1
if(index+delta<0||index+delta>=draft.choices.length)return
const field=event.target.dataset&&event.target.dataset.choiceField
draft.choices=core.moveChoice(draft.choices,index,delta)
elementsTabEditorShowChoice(editor,index+delta)
elementsTabEditorFocusChoice(editor,index+delta,field)
return
}
const segment=event.target.closest(".pf-el-seg")
if(segment&&(event.key==="ArrowLeft"||event.key==="ArrowRight")){
const buttons=Array.from(segment.querySelectorAll("[data-ed-act]"))
const index=buttons.indexOf(event.target)
const next=buttons[event.key==="ArrowRight"?Math.min(buttons.length-1,index+1):Math.max(0,index-1)]
if(next&&next!==event.target){event.preventDefault();next.click()}
}
})
}
function elementsTabEditorFocusSegment(editor,act){
const button=editor.body.querySelector(`[data-ed-act="${act}"].is-on`)
if(button)button.focus()
}
function elementsTabEditorRefocus(editor,selector){
const input=editor.body.querySelector(selector)
if(!input)return
input.focus()
if(typeof input.setSelectionRange==="function"){const end=input.value.length;input.setSelectionRange(end,end)}
}
function elementsTabEditorSeparatorError(editor){
const line=editor.body.querySelector('[data-role="separator-error"]')
if(!line)return
const error=editor.draft.multi?LoyaElementsCore.separatorError(editor.draft.separator):""
line.textContent=error
line.hidden=!error
}
function elementsTabEditorChoiceWarning(editor,holder,index){
const errors=LoyaElementsCore.draftErrors(editor.draft)
const error=errors.choices[index]||""
holder.classList.toggle("has-warning",!!error)
const warn=holder.querySelector('[data-role="warn"]')
if(!warn)return
warn.hidden=!error
const text=warn.querySelector("span")
if(text)text.textContent=error
}
function elementsTabEditorSetType(editor,valueType){
const core=LoyaElementsCore
editor.draft.value_type=core.valueTypeInfo(valueType).id
editor.secret=editor.draft.value_type==="secret"||editor.original.secret===true
return Promise.all([elementsTabLoadFeedOptions(editor),elementsTabLoadStatuses(editor)]).then(()=>{
const allowed=new Set(editor.feedOptions.map((option)=>option.path))
const before=editor.draft.feeds.length
editor.draft.feeds=editor.draft.feeds.filter((path)=>allowed.has(path))
elementsTabEditorRenderAll(editor)
if(before!==editor.draft.feeds.length)showToast("Profile fields that do not fit the new type were unticked")
})
}
function elementsTabEditorSave(editor){
if(editor.saving)return Promise.resolve(false)
const core=LoyaElementsCore
const draft=editor.draft
const nameInput=editor.body.querySelector('[data-ed-field="name"]')
if(nameInput)draft.name=nameInput.value
const newName=core.stripBraces(draft.name)
const fail=(message)=>{elementsTabShowError(editor.body,message);return false}
if(!newName)return Promise.resolve(fail("Enter a name for the element."))
const errors=core.draftErrors(draft)
if(errors.count){elementsTabEditorRenderSelection(editor);elementsTabEditorRenderChoices(editor);return Promise.resolve(fail(errors.separator||errors.tooMany||"Fix or remove the marked choices first."))}
const patch=core.buildPatch(editor.original,draft,editor.builtin)
const renamed=newName!==editor.name
if(!renamed&&!Object.keys(patch).length){editor.card.close("action");return Promise.resolve(true)}
const merge=renamed&&elementsTabState.rows.some((row)=>core.sameName(row.key,newName)&&!core.sameName(row.key,editor.name))
const questions=[]
if(renamed)questions.push(()=>appConfirm(`Rename {${editor.name}} to {${newName}}? Commands and notes are rewritten.${merge?" This merges the two elements.":""}`,{okLabel:merge?"Merge":"Rename"}))
if(patch.multi===false)questions.push(()=>appConfirm(`Switch {${newName}} to a single value? Profiles that picked more than one default value keep only the first one.`,{okLabel:"Switch"}))
const ask=questions.reduce((chain,question)=>chain.then((yes)=>yes?question():false),Promise.resolve(true))
return ask.then((yes)=>{
if(!yes)return false
editor.saving=true
elementsTabShowError(editor.body,"")
if(editor.card.setBusy)editor.card.setBusy(true)
const rename=renamed?bridgeCall("targets.rename_key",[editor.name,newName]).then(()=>{editor.name=newName}):Promise.resolve()
return rename.then(()=>Object.keys(patch).length?bridgeCall("targets.set_element_config",[newName,patch]):null).then(()=>{
editor.card.close("action")
showToast(`Saved {${newName}}`)
return elementsTabChanged(renamed?"rename":"config").then(()=>{elementsTabShowKey(newName);return true})
}).catch((error)=>fail(elementsTabError(error,"Save failed"))).then((result)=>{editor.saving=false;if(editor.card.setBusy)editor.card.setBusy(false);return result})
})
}
const ELEMENTS_TAB_CHOICE_FILE_ACCEPT=".txt,.lst,.list,text/plain",ELEMENTS_TAB_CHOICE_FILE_MAX=5*1024*1024
function elementsTabAddChoicesFromFile(editor,file){
if(!file||file.size>ELEMENTS_TAB_CHOICE_FILE_MAX){if(file)showToast("The file is larger than 5 MB","error");return Promise.resolve(false)}
return (typeof file.text==="function"?Promise.resolve(file.text()):new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||""));reader.onerror=()=>reject(new Error("Could not read the file"));reader.readAsText(file)})).then((text)=>{
const card=elementsTabOpenPasteCard(editor,String(text||""))
return card?elementsTabPasteChoices(editor,card,card.body):false
}).catch((error)=>{showToast(elementsTabError(error,"Could not read the file"),"error");return false})
}
function elementsTabOpenPasteCard(editor,text){
const core=LoyaElementsCore,textId=elementsTabUid("pfElPaste")
const body=elementsTabNode("pf-el-form",`<label class="pf-el-label" for="${textId}">One value per line</label><textarea class="pf-el-textarea pf-el-mono" id="${textId}" data-role="text" rows="8" spellcheck="false"></textarea><p class="pf-el-note">${core.escapeHtml(core.valueTypeInfo(editor.draft.value_type).rule)}. Duplicates are skipped.</p><p class="pf-el-error" data-role="error" role="alert" hidden></p>`)
if(text)body.querySelector('[data-role="text"]').value=text
return elementsTabCard({title:"Paste choices",icon:"paste",size:"sm",className:"pf-el-card",body,initialFocus:'[data-role="text"]',actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"add",label:"Add choices",kind:"primary"}],onAction:(id,card)=>{if(id==="cancel")card.close("action");else elementsTabPasteChoices(editor,card,body)}})
}
function elementsTabPasteChoices(editor,card,body){
const core=LoyaElementsCore
const area=body.querySelector('[data-role="text"]')
const text=area.value
if(!core.splitPasted(text).length){elementsTabShowError(body,"Paste at least one value.");return Promise.resolve(false)}
const fieldType=core.listFieldType(editor.draft.value_type)
const parsed=fieldType?bridgeCall("profiles.parse_list",[fieldType,text]).then(core.normalizeParseResult).catch(()=>null):Promise.resolve(null)
return parsed.then((result)=>{
const values=result?result.valid:core.splitPasted(text)
const outcome=core.addChoices(editor.draft.choices,values,editor.draft.value_type)
editor.draft.choices=outcome.choices
const invalid=(result?result.invalid:[]).concat(outcome.invalid)
const skipped=outcome.duplicates.length+(result?result.duplicates.length:0)
if(outcome.added.length)elementsTabEditorShowChoice(editor,editor.draft.choices.length-1)
const summary=`Added ${outcome.added.length} choice${outcome.added.length===1?"":"s"}${skipped?`, ${skipped} already listed`:""}`
if(!invalid.length&&!outcome.over.length){card.close("action");showToast(summary);return true}
area.value=invalid.map((item)=>item.value).concat(outcome.over).join("\n")
const reasons=invalid.length?`${invalid.length} not valid (${invalid[0].reason})`:""
const over=outcome.over.length?`${outcome.over.length} over the limit of ${core.CHOICES_MAX}`:""
elementsTabShowError(body,`${summary}. Left here: ${[reasons,over].filter(Boolean).join(", ")}.`)
return false
})
}
