const LoyaCommandBuilder=(()=>{
"use strict"
const data=typeof LoyaCommandBuilderData!=="undefined"?LoyaCommandBuilderData:require("./command-builder-data.js")
const storageKey="loya.commandBuilder"
const noisyTools=["hydra","nikto"]
const authorizationText="Only scan or attack systems you own or are authorized, in writing, to test. These commands send real traffic."
const shellsText="There is no reverse shell, bind shell or payload generator here, on purpose."
let identifierCounter=0
const nextIdentifier=prefix=>"cb-"+prefix+"-"+(identifierCounter+=1)
const readState=()=>{
try{
const parsed=typeof LoyaPrefs!=="undefined"?LoyaPrefs.get(storageKey,{}):JSON.parse(localStorage.getItem(storageKey)||"{}")
return parsed&&typeof parsed==="object"?parsed:{}
}catch(error){return{}}
}
const writeState=state=>{
if(typeof LoyaPrefs!=="undefined"){
LoyaPrefs.set(storageKey,{shell:state.shell,tool:state.toolId})
return
}
try{localStorage.setItem(storageKey,JSON.stringify({shell:state.shell,tool:state.toolId}))}catch(error){return}
}
const notify=(text,type)=>{
if(typeof showToast==="function")showToast(text,type)
}
const errorText=(error,fallback)=>error&&error.message?error.message:fallback
const escapeHtml=value=>String(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
const toolFor=tool=>{
if(!tool||tool.kind==="gui")return ""
const found=data.toolForBinary(tool.binary)||data.toolForBinary(tool.alias)
return found?found.id:""
}
const defaultValues=tool=>{
const values={}
tool.fields.forEach(field=>{
values[field.name]=field.type==="checkbox"?field.default===true:typeof field.default==="string"?field.default:""
})
return values
}
const commandDraft=(toolId,command)=>{
const tool=data.toolsById[toolId]
const text=String(command||"").trim()
if(!tool||!text)return null
const title=tool.name+": "+(text.length>60?text.slice(0,57)+"...":text)
return[title,"Command builder",tool.name,text,"builder,"+tool.id,tool.summary,"other",noisyTools.includes(tool.id)?"noisy":"normal"]
}
const applyLive=(tool,values,touched,liveMap)=>{
const defaults=data.liveDefaults(tool.id,liveMap)
Object.keys(defaults).forEach(fieldName=>{
if(!touched[fieldName])values[fieldName]=defaults[fieldName].value
})
return defaults
}
const liveSummary=defaults=>{
const names=Array.from(new Set(Object.values(defaults).map(entry=>"{"+entry.name+"}")))
return names.length?"Filled from the live target: "+names.join(", "):"No live target value fits this tool"
}
const create=(tagName,className,text)=>{
const element=document.createElement(tagName)
if(className)element.className=className
if(text!==undefined)element.textContent=text
return element
}
const createIcon=iconName=>{
const icon=create("i","icon icon-"+iconName)
icon.setAttribute("aria-hidden","true")
return icon
}
const createButton=(label,className,iconName,onClick)=>{
const button=create("button",className)
button.type="button"
if(iconName)button.append(createIcon(iconName))
button.append(create("span","",label))
button.addEventListener("click",onClick)
return button
}
const loadLive=()=>{
if(typeof bridgeCall!=="function")return Promise.resolve({})
return Promise.resolve().then(()=>bridgeCall("search.live_target")).then(live=>(live&&live.map)||{}).catch(()=>({}))
}
const openDocs=tool=>{
const asked=typeof appConfirm==="function"?appConfirm("Open this link in your browser?",{bodyHtml:'<div class="intel-confirm-url">'+escapeHtml(tool.docsUrl)+"</div>",okLabel:"Open"}):Promise.resolve(true)
return Promise.resolve(asked).then(agreed=>{
if(!agreed||typeof bridgeCall!=="function")return null
return bridgeCall("notes.open_url",[tool.docsUrl]).catch(error=>notify(errorText(error,"Could not open the link"),"error"))
})
}
const mount=(container,options)=>{
const settings=options||{}
const stored=readState()
const state={shell:stored.shell==="powershell"?"powershell":"bash",toolId:data.toolsById[settings.toolId]?settings.toolId:data.toolsById[stored.tool]?stored.tool:data.tools[0].id,values:{},touched:{},live:{},defaults:{},built:null,liveLoaded:false,liveAnnounced:false}
const root=create("div","cb-root")
const toolBar=create("div","cb-tools")
toolBar.setAttribute("role","group")
toolBar.setAttribute("aria-label","Tool")
const toolButtons=data.tools.map(tool=>{
const button=create("button","cb-tool",tool.name)
button.type="button"
button.dataset.cbTool=tool.id
button.addEventListener("click",()=>selectTool(tool.id))
toolBar.append(button)
return button
})
const shellGroup=create("div","cb-shell")
shellGroup.setAttribute("role","group")
shellGroup.setAttribute("aria-label","Shell quoting style")
const shellButtons=[["bash","Bash"],["powershell","PowerShell"]].map(([shell,label])=>{
const button=create("button","set-btn cb-shell-button",label)
button.type="button"
button.dataset.cbShell=shell
button.addEventListener("click",()=>{
state.shell=shell
writeState(state)
paintChoices()
update()
})
shellGroup.append(button)
return button
})
const liveStatus=create("span","cb-live-status")
liveStatus.setAttribute("role","status")
const liveButton=createButton("Fill from live target","set-btn cb-live-button","target",()=>refreshLive(true))
const optionBar=create("div","cb-options")
optionBar.append(create("span","cb-label","Quoting"),shellGroup,liveButton,liveStatus)
const notice=create("p","cb-notice",authorizationText)
const head=create("div","cb-tool-head")
const title=create("h3","cb-tool-title")
const summary=create("p","cb-tool-summary")
const docsButton=createButton("Docs","cb-link","link",()=>openDocs(data.toolsById[state.toolId]))
head.append(title,docsButton,summary)
const form=create("form","cb-form")
form.noValidate=true
form.addEventListener("submit",event=>event.preventDefault())
const formCard=create("section","cb-card glass-panel")
formCard.append(head,form)
const commandLabel=create("span","cb-label","Command")
commandLabel.id=nextIdentifier("label")
const commandLine=create("pre","cb-command")
commandLine.tabIndex=0
commandLine.setAttribute("role","group")
commandLine.setAttribute("aria-labelledby",commandLabel.id)
const copyButton=createButton("Copy","set-btn cb-action","copy",()=>copyCommand())
copyButton.dataset.cbAct="copy"
const stageButton=createButton("Send to terminal","set-btn primary cb-action","terminal-out",()=>stageCommand())
stageButton.dataset.cbAct="terminal"
stageButton.title="Places the command on the terminal input line. It does not run until you press Enter."
const saveButton=createButton("Save to my commands","set-btn cb-action","save",()=>saveCommand())
saveButton.dataset.cbAct="save"
const actions=create("div","cb-actions")
actions.append(copyButton,stageButton,saveButton)
const partsLabel=create("span","cb-label","What each part means")
partsLabel.id=nextIdentifier("label")
const partsList=create("dl","cb-parts")
partsList.setAttribute("aria-labelledby",partsLabel.id)
const warningsBox=create("div","cb-warnings")
warningsBox.setAttribute("role","status")
const resultCard=create("section","cb-card cb-result glass-panel")
resultCard.append(commandLabel,commandLine,actions,warningsBox,partsLabel,partsList)
const body=create("div","cb-body")
body.append(formCard,resultCard)
const footer=create("p","cb-footnote",shellsText)
root.append(toolBar,optionBar,notice,body,footer)
let inputs=[]
const currentTool=()=>data.toolsById[state.toolId]
const valuesOf=toolId=>{
if(!state.values[toolId]){
state.values[toolId]=defaultValues(data.toolsById[toolId])
state.touched[toolId]={}
}
return state.values[toolId]
}
const paintChoices=()=>{
toolButtons.forEach(button=>{
const isActive=button.dataset.cbTool===state.toolId
button.classList.toggle("is-active",isActive)
button.setAttribute("aria-pressed",String(isActive))
})
shellButtons.forEach(button=>{
const isActive=button.dataset.cbShell===state.shell
button.classList.toggle("primary",isActive)
button.setAttribute("aria-pressed",String(isActive))
})
}
const paintElementButtons=()=>{
const values=valuesOf(state.toolId)
inputs.forEach(({field,elementButton})=>{
if(!elementButton)return
const found=state.defaults[field.name]
const isLinked=Boolean(found)&&String(values[field.name]).trim()===found.value
elementButton.textContent="{"+(found?found.name:field.elements[0])+"}"
elementButton.disabled=!found
elementButton.classList.toggle("is-linked",isLinked)
elementButton.setAttribute("aria-pressed",String(isLinked))
elementButton.title=found?(isLinked?"Filled from the live target":"Fill from the live target: "+found.value):"The live target has no "+field.elements.map(name=>"{"+name+"}").join(" or ")
})
}
const update=()=>{
const tool=currentTool()
const values=valuesOf(tool.id)
let built
try{built=data.build(tool.id,values,state.shell)}catch(error){built={command:"",parts:[],warnings:[errorText(error,"This command could not be built")]}}
state.built=built
commandLine.textContent=built.command
partsList.replaceChildren(...built.parts.map(part=>{
const row=create("div","cb-part")
row.append(create("dt","cb-part-code",part.code),create("dd","cb-part-note",part.note))
return row
}))
warningsBox.replaceChildren(...built.warnings.map(warning=>{
const row=create("p","cb-warning")
row.append(createIcon("warning"),create("span","",warning))
return row
}))
warningsBox.hidden=!built.warnings.length
;[copyButton,stageButton,saveButton].forEach(button=>{
button.disabled=!built.command
})
paintElementButtons()
}
const buildField=(tool,field,values,touched)=>{
const identifier=nextIdentifier("field")
if(field.type==="checkbox"){
const input=create("input")
input.type="checkbox"
input.id=identifier
input.checked=values[field.name]===true
const label=create("label","set-check cb-check")
label.htmlFor=identifier
label.append(input,create("span","",field.label))
input.addEventListener("change",()=>{
values[field.name]=input.checked
update()
})
return{field,input,wrapper:label,elementButton:null}
}
const wrapper=create("div","cb-field")
const labelRow=create("div","cb-label-row")
const label=create("label","cb-label",field.label)
label.htmlFor=identifier
labelRow.append(label)
let input
let elementButton=null
if(field.type==="select"){
input=create("select","set-select cb-select")
field.options.forEach(([value,text])=>input.append(new Option(text,value)))
input.value=values[field.name]
}else{
input=create("input","set-input cb-input")
input.type="text"
input.autocomplete="off"
input.spellcheck=false
if(field.placeholder)input.placeholder=field.placeholder
if(field.type==="number")input.inputMode="numeric"
input.value=values[field.name]
}
input.id=identifier
input.dataset.cbField=field.name
if(field.elements){
elementButton=create("button","cb-element")
elementButton.type="button"
elementButton.dataset.cbElement=field.name
elementButton.addEventListener("click",()=>{
const found=state.defaults[field.name]
if(!found)return
touched[field.name]=false
values[field.name]=found.value
input.value=found.value
update()
})
labelRow.append(elementButton)
}
wrapper.append(labelRow,input)
if(field.help){
const help=create("p","cb-help",field.help)
help.id=nextIdentifier("help")
input.setAttribute("aria-describedby",help.id)
wrapper.append(help)
}
const onEdit=()=>{
values[field.name]=input.value
touched[field.name]=true
update()
}
input.addEventListener("input",onEdit)
input.addEventListener("change",onEdit)
return{field,input,wrapper,elementButton}
}
const renderForm=()=>{
const tool=currentTool()
const values=valuesOf(tool.id)
const touched=state.touched[tool.id]
state.defaults=applyLive(tool,values,touched,state.live)
liveStatus.textContent=state.liveLoaded&&(state.liveAnnounced||Object.keys(state.defaults).length)?liveSummary(state.defaults):""
title.textContent=tool.name
summary.textContent=tool.summary
docsButton.title=tool.docsLabel+": "+tool.docsUrl
docsButton.hidden=typeof bridgeCall!=="function"
const grid=create("div","cb-grid")
const checks=create("div","cb-checks")
inputs=tool.fields.map(field=>{
const built=buildField(tool,field,values,touched)
;(field.type==="checkbox"?checks:grid).append(built.wrapper)
return built
})
form.replaceChildren(grid)
if(checks.children.length){
const group=create("fieldset","cb-check-group")
group.append(create("legend","cb-label","Options"),checks)
form.append(group)
}
paintChoices()
update()
}
const selectTool=toolId=>{
if(!data.toolsById[toolId])return
state.toolId=toolId
writeState(state)
renderForm()
}
const refreshLive=shouldAnnounce=>loadLive().then(liveMap=>{
state.live=liveMap
state.liveLoaded=true
state.liveAnnounced=state.liveAnnounced||shouldAnnounce
renderForm()
return state.defaults
})
const copyCommand=()=>{
const text=state.built?state.built.command:""
if(!text)return Promise.resolve(false)
if(typeof navigator==="undefined"||!navigator.clipboard){
notify("Clipboard is not available","error")
return Promise.resolve(false)
}
return navigator.clipboard.writeText(text).then(()=>{
notify("Copied","success")
return true
}).catch(()=>{
notify("Copy failed, select the text and copy it by hand","error")
return false
})
}
const stageCommand=()=>{
const text=state.built?state.built.command:""
if(!text)return Promise.resolve(false)
if(typeof termStageCommand!=="function"){
notify("The terminal is not available here","error")
return Promise.resolve(false)
}
if(typeof settings.onStage==="function")settings.onStage()
return Promise.resolve().then(()=>termStageCommand(text)).then(()=>true).catch(error=>{
notify(errorText(error,"Could not reach the terminal"),"error")
return false
})
}
const saveCommand=()=>{
if(typeof bridgeCall!=="function"){
notify("Commands are not available here","error")
return Promise.resolve(false)
}
const template=data.buildTemplate(state.toolId,valuesOf(state.toolId),state.shell,state.defaults)
const draft=commandDraft(state.toolId,template.command)
if(!draft)return Promise.resolve(false)
return bridgeCall("commands.create",draft).then(()=>{
notify("Added to your commands: "+draft[0]+(template.elements.length?" (keeps "+template.elements.join(", ")+")":""),"success")
return true
}).catch(error=>{
notify(errorText(error,"Could not add the command"),"error")
return false
})
}
container.append(root)
renderForm()
const ready=refreshLive(false)
return{root,ready,select:selectTool,refresh:()=>refreshLive(true),sync:()=>refreshLive(false),getState:()=>state,copy:copyCommand,stage:stageCommand,save:saveCommand}
}
const open=toolId=>{
if(typeof openModal!=="function"||typeof document==="undefined")return null
const card=create("div","cb-modal glass-panel")
card.setAttribute("role","dialog")
card.setAttribute("aria-modal","true")
card.setAttribute("aria-label","Command builder")
const head=create("div","cb-modal-head")
const closeButton=create("button","cb-modal-close")
closeButton.type="button"
closeButton.setAttribute("aria-label","Close")
closeButton.append(createIcon("close"))
closeButton.addEventListener("click",()=>closeModal())
head.append(createIcon("command-line"),create("h2","cb-modal-title","Command builder"),closeButton)
const body=create("div","cb-modal-body")
card.append(head,body)
openModal(card)
const controller=mount(body,{toolId,onStage:()=>closeModal(true)})
closeButton.focus()
return controller
}
return{mount,open,toolFor,commandDraft,defaultValues,applyLive,liveSummary}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaCommandBuilder
