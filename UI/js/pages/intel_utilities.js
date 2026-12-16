const IntelUtilities=(()=>{
"use strict"
const core=globalThis.IntelUtilCore
const storageKey="loya.intel.utility"
const recipeStorageKey="loya.intel.utility.recipe"
let mountedRoot=null
let identifierCounter=0
const nextIdentifier=prefix=>"iu-"+prefix+"-"+(identifierCounter+=1)
const readStored=key=>{
if(typeof LoyaPrefs!=="undefined"){
const value=LoyaPrefs.get(key,null)
return value===null||typeof value==="string"?value:JSON.stringify(value)
}
try{return localStorage.getItem(key)}catch(error){return null}
}
const writeStored=(key,value)=>{
if(typeof LoyaPrefs!=="undefined"){
LoyaPrefs.set(key,key===recipeStorageKey?JSON.parse(value):value)
return
}
try{localStorage.setItem(key,value)}catch(error){return}
}
const notify=(text,type)=>{
if(typeof showToast==="function")showToast(text,type)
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
const createButton=(label,className,onClick)=>{
const button=create("button",className||"set-btn",label)
button.type="button"
if(onClick)button.addEventListener("click",onClick)
return button
}
const createIconButton=(iconName,label,onClick)=>{
const button=create("button","iu-icon-button")
button.type="button"
button.title=label
button.setAttribute("aria-label",label)
button.append(createIcon(iconName))
button.addEventListener("click",onClick)
return button
}
const debounce=(action,delayMilliseconds)=>{
let timer=0
return(...parameters)=>{
clearTimeout(timer)
timer=setTimeout(()=>action(...parameters),delayMilliseconds)
}
}
const copyText=async text=>{
if(!text){
notify("Nothing to copy yet","info")
return
}
try{
await navigator.clipboard.writeText(text)
notify("Copied","success")
}catch(error){
notify("Copy failed, select the text and copy it by hand","error")
}
}
const createInput=(placeholder,label)=>{
const input=create("input","set-input iu-input")
input.type="text"
input.autocomplete="off"
input.spellcheck=false
if(placeholder)input.placeholder=placeholder
if(label)input.setAttribute("aria-label",label)
return input
}
const createTextarea=(placeholder,rowCount,label)=>{
const textarea=create("textarea","set-input iu-textarea")
textarea.rows=rowCount||4
textarea.autocomplete="off"
textarea.spellcheck=false
if(placeholder)textarea.placeholder=placeholder
if(label)textarea.setAttribute("aria-label",label)
return textarea
}
const createSelect=(choices,label)=>{
const select=create("select","set-select iu-select")
choices.forEach(([value,text])=>select.append(new Option(text,value)))
if(label)select.setAttribute("aria-label",label)
return select
}
const createField=(labelText,control,className)=>{
const field=create("div","iu-field"+(className?" "+className:""))
const label=create("label","iu-label",labelText)
if(!control.id)control.id=nextIdentifier("field")
label.htmlFor=control.id
field.append(label,control)
return field
}
const createRow=(...children)=>{
const row=create("div","iu-controls")
row.append(...children)
return row
}
const createCard=(titleText,...children)=>{
const card=create("section","iu-card glass-panel")
if(titleText)card.append(create("h3","iu-card-title",titleText))
card.append(...children)
return card
}
const createNote=(text,kind)=>{
const note=create("p","iu-note",text)
note.dataset.kind=kind||"info"
return note
}
const createMessage=()=>{
const message=create("p","iu-message")
message.setAttribute("role","status")
message.hidden=true
return message
}
const showMessage=(message,text,kind)=>{
message.textContent=text||""
message.hidden=!text
message.dataset.kind=kind||"info"
}
const createOutput=(labelText,options)=>{
const settings=options||{}
const block=create("div","iu-output")
const head=create("div","iu-output-head")
const label=create("span","iu-label",labelText)
label.id=nextIdentifier("label")
const body=create(settings.tagName||"pre","iu-output-body"+(settings.className?" "+settings.className:""))
body.tabIndex=0
body.setAttribute("role","group")
body.setAttribute("aria-labelledby",label.id)
body.dataset.empty=settings.emptyText||"Nothing yet"
let copyValue=""
const copyButton=create("button","iu-copy")
copyButton.type="button"
copyButton.setAttribute("aria-label","Copy "+labelText)
copyButton.append(createIcon("copy"),create("span","","Copy"))
copyButton.addEventListener("click",()=>copyText(copyValue))
head.append(label,copyButton)
block.append(head,body)
const setCopy=text=>{
copyValue=text||""
copyButton.disabled=!copyValue
}
const setText=text=>{
body.textContent=text||""
setCopy(text)
}
const setNodes=(nodes,copyValueText)=>{
body.replaceChildren(...nodes)
setCopy(copyValueText)
}
const setRows=rows=>setNodes(rows.map(([term,value])=>{
const row=create("div","iu-row")
row.append(create("span","iu-term",term),create("span","iu-value",value))
return row
}),rows.map(([term,value])=>term+": "+value).join("\n"))
setCopy("")
return{block,body,setText,setNodes,setRows,setCopy,getText:()=>copyValue,clear:()=>setNodes([],"")}
}
const createChoice=(choices,label,onChange)=>{
const group=create("div","iu-choice")
group.setAttribute("role","group")
group.setAttribute("aria-label",label)
let current=choices[0][0]
const buttons=choices.map(([value,text])=>{
const button=createButton(text,"set-btn iu-choice-button",()=>{
select(value)
onChange(value)
})
button.dataset.value=value
return button
})
const select=value=>{
current=value
buttons.forEach(button=>{
const isActive=button.dataset.value===value
button.classList.toggle("primary",isActive)
button.setAttribute("aria-pressed",String(isActive))
})
}
group.append(...buttons)
select(current)
return{group,select,getValue:()=>current}
}
const buildCodec=panel=>{
const input=createTextarea("Text to encode, or encoded text to decode",6)
const format=createSelect([["base64","Base64"],["base64url","Base64URL"],["url","URL encoding"],["html","HTML entities"],["hex","Hex"],["binary","Binary"]])
const message=createMessage()
const output=createOutput("Output")
const run=()=>{
if(!input.value){
output.setText("")
showMessage(message,"")
return
}
try{
const result=core.runCodec(format.value,direction.getValue(),input.value)
output.setText(result.text)
showMessage(message,result.notice,result.notice?"warning":"info")
}catch(error){
output.setText("")
showMessage(message,error.message,"error")
}
}
const direction=createChoice([["encode","Encode"],["decode","Decode"]],"Direction",run)
const swapButton=createButton("Swap input and output","set-btn",()=>{
if(!output.getText())return
input.value=output.getText()
direction.select(direction.getValue()==="encode"?"decode":"encode")
run()
input.focus()
})
const clearButton=createButton("Clear","set-btn",()=>{
input.value=""
run()
input.focus()
})
input.addEventListener("input",debounce(run,80))
format.addEventListener("change",run)
panel.append(createCard("",createField("Input",input),createRow(createField("Format",format,"iu-field-inline"),direction.group,swapButton,clearButton),message),createCard("",output.block))
}
const buildHashGenerator=panel=>{
const input=createTextarea("Text to hash",5)
const message=createMessage()
const algorithms=["MD5",...core.shaAlgorithms]
const outputs=Object.fromEntries(algorithms.map(algorithm=>[algorithm,createOutput(algorithm,{className:"iu-output-line"})]))
let latestRequest=0
const update=async()=>{
latestRequest+=1
const requestNumber=latestRequest
if(!input.value){
algorithms.forEach(algorithm=>outputs[algorithm].setText(""))
showMessage(message,"")
return
}
const bytes=core.encodeText(input.value)
outputs.MD5.setText(core.md5(bytes))
if(!core.isSubtleCryptoAvailable()){
core.shaAlgorithms.forEach(algorithm=>outputs[algorithm].setText(""))
showMessage(message,"SHA hashes need the Web Crypto API (crypto.subtle), which this window does not offer. MD5 still works.","warning")
return
}
try{
const digests=await core.computeShaDigests(bytes)
if(requestNumber!==latestRequest)return
core.shaAlgorithms.forEach(algorithm=>outputs[algorithm].setText(digests[algorithm]))
showMessage(message,"")
}catch(error){
if(requestNumber!==latestRequest)return
showMessage(message,"The SHA hashes could not be calculated: "+error.message,"error")
}
}
const clearButton=createButton("Clear","set-btn",()=>{
input.value=""
update()
input.focus()
})
input.addEventListener("input",debounce(update,80))
panel.append(createCard("",createField("Text to hash",input),createRow(clearButton),message),createCard("Digests",...algorithms.map(algorithm=>outputs[algorithm].block)),createNote("MD5 and SHA-1 are broken for collision resistance. Never use any fast hash on its own to store passwords: use Argon2id, scrypt or bcrypt.","warning"))
}
const buildHashIdentifier=panel=>{
const input=createInput("5f4dcc3b5aa765d61d8327deb882cf99")
const message=createMessage()
const output=createOutput("Likely types",{tagName:"div",className:"iu-output-rich",emptyText:"Paste a hash to see the likely types"})
const update=()=>{
output.clear()
if(!input.value.trim()){
showMessage(message,"")
return
}
const result=core.identifyHash(input.value)
showMessage(message,result.problem||"",result.problem?"error":"info")
const summary=create("p","iu-summary",result.summary)
if(!result.candidates.length){
output.setNodes([summary],result.summary)
return
}
const list=create("ol","iu-candidates")
result.candidates.forEach(candidate=>{
const item=create("li","iu-candidate")
const head=create("div","iu-candidate-head")
head.append(create("span","iu-candidate-name",candidate.name))
if(candidate.mode!==undefined)head.append(create("span","iu-badge","hashcat -m "+candidate.mode))
item.append(head)
if(candidate.note)item.append(create("span","iu-candidate-note",candidate.note))
list.append(item)
})
output.setNodes([summary,list],[result.summary,...result.candidates.map(candidate=>candidate.name+(candidate.mode!==undefined?" (hashcat -m "+candidate.mode+")":"")+(candidate.note?": "+candidate.note:""))].join("\n"))
}
const clearButton=createButton("Clear","set-btn",()=>{
input.value=""
update()
input.focus()
})
input.addEventListener("input",update)
panel.append(createCard("",createRow(createField("Hash",input,"iu-field-grow"),clearButton),message),createCard("",output.block))
}
const buildJwtDecoder=panel=>{
const input=createTextarea("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",5)
const message=createMessage()
const headerOutput=createOutput("Header")
const payloadOutput=createOutput("Payload")
const claimsOutput=createOutput("Claims",{tagName:"div",className:"iu-rows"})
const update=()=>{
headerOutput.clear()
payloadOutput.clear()
claimsOutput.clear()
if(!input.value.trim()){
showMessage(message,"")
return
}
try{
const result=core.decodeJwt(input.value)
headerOutput.setText(JSON.stringify(result.header,null,2))
payloadOutput.setText(JSON.stringify(result.payload,null,2))
claimsOutput.setRows(result.rows)
showMessage(message,[...result.warnings,result.status].join(" "),result.warnings.length?"error":result.statusKind)
}catch(error){
showMessage(message,error.message,"error")
}
}
const clearButton=createButton("Clear","set-btn",()=>{
input.value=""
update()
input.focus()
})
input.addEventListener("input",debounce(update,80))
const grid=create("div","iu-grid")
grid.append(createCard("",headerOutput.block),createCard("",payloadOutput.block))
panel.append(createCard("",createField("Token",input),createRow(clearButton),message),grid,createCard("",claimsOutput.block),createNote("The signature is not verified. Decoding only reads the token, and anyone can create a token with any claims. Never trust a token because it decodes.","warning"))
}
const buildSubnetCalculator=panel=>{
const addressInput=createInput("10.10.10.0/24")
const maskInput=createInput("255.255.255.0 or 24")
const message=createMessage()
const output=createOutput("Subnet",{tagName:"div",className:"iu-rows",emptyText:"Enter an address with a prefix or netmask"})
const update=()=>{
output.clear()
if(!addressInput.value.trim()&&!maskInput.value.trim()){
showMessage(message,"")
return
}
try{
const parsed=core.parseSubnetInput(addressInput.value,maskInput.value)
output.setRows(core.describeSubnet(core.calculateSubnet(parsed.address,parsed.prefix)))
showMessage(message,parsed.notice,parsed.notice?"warning":"info")
}catch(error){
showMessage(message,error.message,"error")
}
}
const clearButton=createButton("Clear","set-btn",()=>{
addressInput.value=""
maskInput.value=""
update()
addressInput.focus()
})
addressInput.addEventListener("input",update)
maskInput.addEventListener("input",update)
panel.append(createCard("",createRow(createField("IPv4 address or CIDR",addressInput,"iu-field-grow"),createField("Netmask or prefix (optional)",maskInput,"iu-field-grow"),clearButton),message),createCard("",output.block))
}
const buildTimestampConverter=panel=>{
const valueInput=createInput("1795703400")
const typeSelect=createSelect([["auto","Detect automatically"],["seconds","Unix seconds"],["milliseconds","Unix milliseconds"],["filetime","Windows FILETIME"]])
const dateInput=createInput("2026-11-26 14:30:00Z")
const zoneSelect=createSelect([["utc","UTC"],["local","Local time"]])
const message=createMessage()
const output=createOutput("Result",{tagName:"div",className:"iu-rows",emptyText:"Enter a timestamp or a date, or press Now"})
const convertTimestamp=()=>{
output.clear()
if(!valueInput.value.trim()){
showMessage(message,"")
return
}
try{
const parsed=core.parseTimestamp(valueInput.value,typeSelect.value)
output.setRows(core.describeDate(parsed.milliseconds,Date.now(),parsed.fileTime))
showMessage(message,"Read as "+core.timestampTypeLabels[parsed.resolvedType]+".")
}catch(error){
showMessage(message,error.message,"error")
}
}
const convertDate=()=>{
output.clear()
if(!dateInput.value.trim()){
showMessage(message,"")
return
}
try{
const milliseconds=core.parseDateText(dateInput.value,zoneSelect.value)
output.setRows(core.describeDate(milliseconds))
showMessage(message,"Read as "+(/(Z|UTC|GMT|[+-]\d{2}:?\d{2})$/i.test(dateInput.value.trim())?"the time zone given in the input":zoneSelect.value==="local"?"local time":"UTC")+".")
}catch(error){
showMessage(message,error.message,"error")
}
}
const nowButton=createButton("Now","set-btn primary",()=>{
const nowMilliseconds=Date.now()
const nowValues={auto:String(Math.floor(nowMilliseconds/1000)),seconds:String(Math.floor(nowMilliseconds/1000)),milliseconds:String(nowMilliseconds),filetime:((BigInt(nowMilliseconds)+core.fileTimeEpochOffsetMilliseconds)*10000n).toString()}
valueInput.value=nowValues[typeSelect.value]||nowValues.auto
dateInput.value=new Date(nowMilliseconds).toISOString()
convertTimestamp()
})
const clearButton=createButton("Clear","set-btn",()=>{
valueInput.value=""
dateInput.value=""
output.clear()
showMessage(message,"")
valueInput.focus()
})
valueInput.addEventListener("input",convertTimestamp)
typeSelect.addEventListener("change",convertTimestamp)
dateInput.addEventListener("input",convertDate)
zoneSelect.addEventListener("change",convertDate)
const grid=create("div","iu-grid")
grid.append(createCard("Timestamp to date",createRow(createField("Timestamp",valueInput,"iu-field-grow"),createField("Timestamp type",typeSelect)),createRow(nowButton,clearButton)),createCard("Date to timestamp",createRow(createField("Date and time (ISO 8601)",dateInput,"iu-field-grow"),createField("Time zone when none is given",zoneSelect))))
panel.append(grid,message,createCard("",output.block))
}
const buildRecipeDecoder=panel=>{
const input=createTextarea("SGVsbG8gV29ybGQ=",5)
const operationSelect=createSelect(core.recipeOperations.map(operation=>[operation.identifier,operation.label]))
const hintList=create("div","iu-hints")
const stepList=create("ol","iu-steps")
const message=createMessage()
const output=createOutput("Final output")
let steps=[]
let runNumber=0
try{
const stored=JSON.parse(readStored(recipeStorageKey)||"[]")
if(Array.isArray(stored))steps=stored.filter(identifier=>typeof identifier==="string"&&core.recipeOperationsByIdentifier[identifier])
}catch(error){
steps=[]
}
const renderHints=bytes=>{
if(!input.value){
hintList.replaceChildren(create("p","iu-hint-text","Paste something above and likely encodings are suggested here."))
return
}
const hints=core.detectEncodings(bytes).slice(0,4)
if(!hints.length){
hintList.replaceChildren(create("p","iu-hint-text",steps.length?"The current output does not look encoded any further.":"No known encoding recognized. Pick an operation yourself."))
return
}
hintList.replaceChildren(...hints.map(hint=>{
const row=create("div","iu-hint")
if(hint.identifier)row.append(createButton("Add "+core.recipeOperationsByIdentifier[hint.identifier].label,"set-btn iu-hint-button",()=>{
steps.push(hint.identifier)
update()
}))
row.append(create("span","iu-hint-text",hint.reason.replace("Use the JWT Decoder on this page to read it.","Use the JWT decoder tool to read it.")))
return row
}))
}
const renderSteps=results=>{
stepList.replaceChildren(...results.map((result,index)=>{
const item=create("li","iu-step")
const header=create("div","iu-step-head")
const actions=create("div","iu-step-actions")
const move=offset=>()=>{
[steps[index],steps[index+offset]]=[steps[index+offset],steps[index]]
update()
}
const moveUp=createIconButton("arrow-up","Move step "+(index+1)+" up",move(-1))
const moveDown=createIconButton("arrow-down","Move step "+(index+1)+" down",move(1))
const remove=createIconButton("trash","Remove step "+(index+1),()=>{
steps.splice(index,1)
update()
})
moveUp.disabled=index===0
moveDown.disabled=index===results.length-1
actions.append(moveUp,moveDown,remove)
const detail=result.bytes?result.bytes.length.toLocaleString("en-US")+" bytes"+(result.isBinary?", binary shown as hex":""):result.isSkipped?"skipped":"failed"
header.append(create("span","iu-step-number",String(index+1)),create("span","iu-step-name",result.label),create("span","iu-step-detail",detail),actions)
item.append(header)
if(result.error){
const problem=create("p","iu-message",result.error)
problem.dataset.kind="error"
item.append(problem)
}else if(result.isSkipped)item.append(create("p","iu-hint-text","Not run because an earlier step failed."))
else{
const preview=create("pre","iu-step-output",result.text.length>20000?result.text.slice(0,20000)+"\n...":result.text)
preview.tabIndex=0
preview.setAttribute("role","group")
preview.setAttribute("aria-label","Output of step "+(index+1))
item.append(preview)
}
return item
}))
}
const update=async()=>{
runNumber+=1
const currentRun=runNumber
writeStored(recipeStorageKey,JSON.stringify(steps))
const{results,finalBytes}=await core.runRecipe(input.value,steps)
if(currentRun!==runNumber)return
renderSteps(results)
const lastResult=[...results].reverse().find(result=>result.bytes)
const lastGood=finalBytes||(lastResult?lastResult.bytes:core.encodeText(input.value))
const described=finalBytes?core.describeBytes(finalBytes):{text:"",isBinary:false}
output.setText(steps.length?described.text:"")
const failedIndex=results.findIndex(result=>result.error)
if(failedIndex>=0)showMessage(message,"Step "+(failedIndex+1)+" ("+results[failedIndex].label+") failed: "+results[failedIndex].error,"error")
else if(steps.length&&described.isBinary)showMessage(message,"The final output is binary, so it is shown as hex. It may be compressed or encrypted data, or one more decoding step may be needed.","warning")
else showMessage(message,steps.length?"":"No steps yet. Add an operation, or use a suggestion from auto detect.")
renderHints(lastGood)
}
const addButton=createButton("Add step","set-btn primary",()=>{
steps.push(operationSelect.value)
update()
})
const resetButton=createButton("Remove all steps","set-btn",()=>{
steps=[]
update()
})
const clearButton=createButton("Clear input","set-btn",()=>{
input.value=""
update()
input.focus()
})
input.addEventListener("input",debounce(update,120))
const hintBlock=create("div","iu-field")
hintBlock.append(create("span","iu-label","Auto detect"),hintList)
panel.append(createCard("",createField("Input",input),hintBlock,createRow(createField("Operation",operationSelect,"iu-field-inline"),addButton,resetButton,clearButton),message),stepList,createCard("",output.block),createNote("Only the list of steps is remembered. The input and output are never saved. Gunzip stops at 8 MB of unpacked data."))
update()
}
const createRegexRunner=()=>{
let worker=null
let workerUrl=""
let isWorkerBroken=false
let pending=null
let requestCounter=0
const timedOutResult=()=>({matches:[],isTruncated:false,hasTimedOut:true,isRepeating:true,groupCount:0})
const startWorker=()=>{
if(isWorkerBroken||typeof Worker!=="function"||typeof Blob!=="function")return null
try{
if(!workerUrl)workerUrl=URL.createObjectURL(new Blob([core.regexWorkerSource],{type:"text/javascript"}))
return new Worker(workerUrl)
}catch(error){
isWorkerBroken=true
return null
}
}
const stopWorker=()=>{
if(worker)worker.terminate()
worker=null
}
const cancel=()=>{
if(!pending)return
clearTimeout(pending.timer)
pending.resolve(null)
pending=null
stopWorker()
}
const runDirect=(pattern,flags,text)=>new Promise((resolve,reject)=>{
try{
resolve(core.findRegexMatches(pattern,flags,text,core.regexMatchLimit,core.regexTimeBudgetMilliseconds))
}catch(error){
reject(error)
}
})
const run=(pattern,flags,text)=>{
cancel()
try{
new RegExp(pattern,/^[dgimsuvy]*$/.test(flags)&&new Set(flags).size===flags.length?flags:"")
}catch(error){
return runDirect(pattern,flags,"")
}
if(!worker)worker=startWorker()
if(!worker)return runDirect(pattern,flags,text)
return new Promise((resolve,reject)=>{
requestCounter+=1
const identifier=requestCounter
const activeWorker=worker
const finish=action=>{
if(!pending||pending.identifier!==identifier)return
clearTimeout(pending.timer)
pending=null
action()
}
const timer=setTimeout(()=>finish(()=>{
stopWorker()
resolve(timedOutResult())
}),core.regexTimeBudgetMilliseconds+250)
pending={identifier,timer,resolve}
activeWorker.onmessage=event=>{
if(!event.data||event.data.identifier!==identifier)return
finish(()=>{
if(event.data.error!==undefined)reject(new Error(event.data.error))
else resolve(event.data.result)
})
}
activeWorker.onerror=event=>{
if(event&&typeof event.preventDefault==="function")event.preventDefault()
finish(()=>{
isWorkerBroken=true
stopWorker()
runDirect(pattern,flags,text).then(resolve,reject)
})
}
activeWorker.postMessage({identifier,pattern,flags,text,limit:core.regexMatchLimit,timeBudgetMilliseconds:core.regexTimeBudgetMilliseconds})
})
}
return{run,cancel}
}
const buildRegexTester=panel=>{
const presetSelect=createSelect([["","Custom pattern"],...core.regexPresets.map(preset=>[preset.identifier,preset.label])])
const flagsInput=createInput("g, i, m, s, u")
flagsInput.value="g"
flagsInput.maxLength=8
const patternInput=createInput("\\b(\\d{1,3}\\.){3}\\d{1,3}\\b")
const textInput=createTextarea("Text to search",6)
const message=createMessage()
const highlight=createOutput("Highlighted matches",{emptyText:"The test text appears here with every match marked"})
const tableBody=create("tbody")
const table=create("table","iu-table")
const tableHead=create("thead")
const headRow=create("tr")
;["Match","Position","Text","Groups"].forEach(title=>{
const cell=create("th","",title)
cell.scope="col"
headRow.append(cell)
})
tableHead.append(headRow)
table.append(tableHead,tableBody)
const matchesOutput=createOutput("Matches and capture groups",{tagName:"div",className:"iu-table-wrap",emptyText:"No matches yet"})
const runner=createRegexRunner()
let updateNumber=0
const renderResult=(result,text)=>{
highlight.setNodes(core.buildHighlightSegments(text,result.matches).map(segment=>{
if(!segment.matchNumber)return document.createTextNode(segment.text)
const mark=create("mark",segment.matchNumber%2?"iu-match":"iu-match iu-match-alternate",segment.text)
mark.title="Match "+segment.matchNumber
return mark
}),text)
const isCardPreset=presetSelect.value==="card"
tableBody.replaceChildren(...result.matches.slice(0,200).map((match,index)=>{
const row=create("tr")
const groupCell=create("td")
const groupLines=match.groups.map((group,groupIndex)=>{
const groupName=match.namedGroups?Object.keys(match.namedGroups).find(name=>match.namedGroups[name]===group&&group!==undefined):undefined
return[(groupIndex+1)+(groupName?" ("+groupName+")":""),group===undefined?"did not take part":group===""?"empty":group,group===undefined||group===""]
})
if(isCardPreset)groupLines.push(["Luhn check",core.passesLuhn(match.text)?"passes, could be a real card number":"fails, not a valid card number",false])
if(!groupLines.length)groupCell.append(create("span","iu-dim","No capture groups"))
groupLines.forEach(([label,value,isPlaceholder])=>{
const line=create("div","iu-group")
line.append(create("span","iu-group-label",label),create(isPlaceholder?"span":"code",isPlaceholder?"iu-dim":"iu-code",value))
groupCell.append(line)
})
const textCell=create("td")
textCell.append(match.text===""?create("span","iu-dim","empty match"):create("code","iu-code",match.text))
row.append(create("td","",String(index+1)),create("td","",match.index+" to "+match.end),textCell,groupCell)
return row
}))
const count=result.matches.length
if(count)matchesOutput.setNodes([table],result.matches.map(match=>match.text).join("\n"))
else matchesOutput.clear()
const notes=[]
if(result.isTruncated)notes.push("Stopped at the first "+count+" matches.")
if(result.hasTimedOut)notes.push("Stopped because matching took too long. The pattern may backtrack badly on this text.")
if(count>200)notes.push("The table shows the first 200.")
if(!result.isRepeating&&count)notes.push("Without the g flag only the first match is found.")
showMessage(message,((count===0?(result.hasTimedOut?"":"No match."):count+(count===1?" match":" matches")+(result.groupCount?", "+result.groupCount+" capture group"+(result.groupCount===1?"":"s"):"")+".")+(notes.length?" "+notes.join(" "):"")).trim(),count===0?"warning":notes.length&&(result.isTruncated||result.hasTimedOut)?"warning":"success")
}
const update=async()=>{
updateNumber+=1
const currentUpdate=updateNumber
const pattern=patternInput.value
const text=textInput.value
if(!pattern){
runner.cancel()
matchesOutput.clear()
highlight.setText(text)
showMessage(message,"Enter a pattern, or pick a preset to load one with sample text.")
return
}
try{
const result=await runner.run(pattern,flagsInput.value.trim(),text)
if(currentUpdate!==updateNumber||result===null)return
renderResult(result,text)
}catch(error){
if(currentUpdate!==updateNumber)return
matchesOutput.clear()
highlight.setText(text)
showMessage(message,error.message,"error")
}
}
const scheduleUpdate=debounce(update,140)
presetSelect.addEventListener("change",()=>{
const preset=core.regexPresets.find(candidate=>candidate.identifier===presetSelect.value)
if(!preset)return
patternInput.value=preset.pattern
flagsInput.value=preset.flags
textInput.value=preset.sample
update()
})
;[patternInput,flagsInput,textInput].forEach(element=>element.addEventListener("input",scheduleUpdate))
patternInput.addEventListener("input",()=>{
const preset=core.regexPresets.find(candidate=>candidate.identifier===presetSelect.value)
if(preset&&preset.pattern!==patternInput.value)presetSelect.value=""
})
const clearButton=createButton("Clear","set-btn",()=>{
presetSelect.value=""
patternInput.value=""
flagsInput.value="g"
textInput.value=""
update()
patternInput.focus()
})
panel.append(createCard("",createRow(createField("Preset",presetSelect),createField("Pattern",patternInput,"iu-field-grow"),createField("Flags",flagsInput,"iu-field-narrow")),createField("Test text",textInput),createRow(clearButton),message),createCard("",highlight.block),createCard("",matchesOutput.block),createNote("Presets match by shape only. A 32 character hex string is not always an MD5 hash, and a 16 digit number is not always a card, so the card preset adds a Luhn check to each match. Matching stops after "+core.regexMatchLimit.toLocaleString("en-US")+" matches or "+(core.regexTimeBudgetMilliseconds/1000)+" seconds."))
update()
return{leave:()=>runner.cancel()}
}
const buildCidrTools=panel=>{
const expansionLimit=4096
const expandInput=createInput("10.10.10.0/28 or 10.10.10.5-10.10.10.20")
const expandMode=createSelect([["all","Every address"],["hosts","Usable hosts only (IPv4)"]])
const expandMessage=createMessage()
const expandOutput=createOutput("Addresses (at most 4,096 are listed)")
const updateExpand=()=>{
expandOutput.setText("")
if(!expandInput.value.trim()){
showMessage(expandMessage,"")
return
}
try{
const result=core.expandNetwork(expandInput.value,expansionLimit,expandMode.value==="hosts")
expandOutput.setText(result.addresses.join("\n"))
const notes=[core.formatNetwork(result.network)+" holds "+core.formatCount(result.total)+(result.isTrimmed?" usable host":" address")+(result.total===1n?"":"es")+"."]
if(result.network.isNormalized)notes.push("The address had host bits set, so the network was read as "+core.formatNetwork(result.network)+".")
if(result.isTruncated)notes.push("Only the first "+core.formatCount(expansionLimit)+" are listed to keep the page responsive.")
showMessage(expandMessage,notes.join(" ").replace("usable hostes","usable hosts"),result.isTruncated?"warning":"success")
}catch(error){
showMessage(expandMessage,error.message,"error")
}
}
expandInput.addEventListener("input",debounce(updateExpand,120))
expandMode.addEventListener("change",updateExpand)
const containsAddress=createInput("10.10.14.7 or 2001:db8::1")
const containsNetworks=createTextarea("10.10.0.0/16",4)
const containsMessage=createMessage()
const containsOutput=createOutput("Result for each network",{tagName:"div",className:"iu-rows"})
const updateContains=()=>{
containsOutput.clear()
if(!containsAddress.value.trim()&&!containsNetworks.value.trim()){
showMessage(containsMessage,"")
return
}
try{
const result=core.checkContainment(containsAddress.value,containsNetworks.value)
containsOutput.setRows(result.rows.map(row=>[row.entry,row.detail]))
Array.from(containsOutput.body.children).forEach((rowElement,index)=>{
rowElement.dataset.status=result.rows[index].status
})
showMessage(containsMessage,result.address+" is inside "+result.insideCount+" of "+result.rows.length+" network"+(result.rows.length===1?"":"s")+".",result.insideCount?"success":"warning")
}catch(error){
showMessage(containsMessage,error.message,"error")
}
}
containsAddress.addEventListener("input",debounce(updateContains,120))
containsNetworks.addEventListener("input",debounce(updateContains,120))
const mergeInput=createTextarea("192.168.0.0/24",5)
const mergeMessage=createMessage()
const mergeOutput=createOutput("Smallest list of networks that covers the same addresses")
const updateMerge=()=>{
mergeOutput.setText("")
const result=core.summarizeNetworks(mergeInput.value)
if(!result.inputCount&&!result.errors.length){
showMessage(mergeMessage,"")
return
}
mergeOutput.setText(result.blocks.join("\n"))
const summary=result.inputCount+" entr"+(result.inputCount===1?"y":"ies")+" merged into "+result.blocks.length+" network"+(result.blocks.length===1?"":"s")+" covering "+core.formatCount(result.addressCount)+" address"+(result.addressCount===1n?"":"es")+"."
showMessage(mergeMessage,result.errors.length?summary+" Skipped "+result.errors.length+" line"+(result.errors.length===1?"":"s")+": "+result.errors.join(" "):summary,result.errors.length?"warning":"success")
}
mergeInput.addEventListener("input",debounce(updateMerge,120))
const createClearButton=action=>createButton("Clear","set-btn",action)
const grid=create("div","iu-grid")
grid.append(createCard("Check whether an address is inside a network",createField("IP address",containsAddress),createField("Networks, one per line",containsNetworks),createRow(createClearButton(()=>{
containsAddress.value=""
containsNetworks.value=""
updateContains()
containsAddress.focus()
})),containsMessage,containsOutput.block),createCard("Merge and summarize a list",createField("Networks, addresses or ranges, one per line",mergeInput),createRow(createClearButton(()=>{
mergeInput.value=""
updateMerge()
mergeInput.focus()
})),mergeMessage,mergeOutput.block))
panel.append(createCard("Expand a network or range into a list",createRow(createField("CIDR or range",expandInput,"iu-field-grow"),createField("List",expandMode),createClearButton(()=>{
expandInput.value=""
updateExpand()
expandInput.focus()
})),expandMessage,expandOutput.block),grid)
}
const buildPasswordStrength=panel=>{
const input=createInput("")
input.type="password"
input.maxLength=256
input.setAttribute("autocapitalize","off")
input.setAttribute("autocorrect","off")
const toggle=createButton("Show","set-btn",()=>{
const isHidden=input.type==="password"
input.type=isHidden?"text":"password"
toggle.textContent=isHidden?"Hide":"Show"
toggle.setAttribute("aria-pressed",String(isHidden))
})
toggle.setAttribute("aria-pressed","false")
toggle.setAttribute("aria-label","Show or hide the password")
const meter=create("div","iu-meter")
meter.setAttribute("role","img")
const segments=[0,1,2,3,4].map(()=>create("span","iu-meter-segment"))
meter.append(...segments)
const rating=create("p","iu-rating")
rating.setAttribute("role","status")
const details=createOutput("Details",{tagName:"div",className:"iu-rows",emptyText:"Type a password to see the details"})
const crackTimes=createOutput("Estimated time to crack, on average",{tagName:"div",className:"iu-rows",emptyText:"Type a password to see the estimate"})
const findings=create("ul","iu-findings")
const update=()=>{
const analysis=core.analyzePassword(input.value)
segments.forEach((segment,index)=>segment.classList.toggle("iu-filled",Boolean(analysis)&&index<=analysis.level))
meter.dataset.level=analysis?String(analysis.level):""
meter.setAttribute("aria-label",analysis?"Strength: "+analysis.rating:"Strength: nothing typed yet")
if(!analysis){
rating.textContent="Type a password to check it. It stays in this window and is never saved, logged or sent."
rating.dataset.level=""
details.clear()
crackTimes.clear()
findings.replaceChildren()
return
}
rating.textContent=analysis.rating+": about "+Math.round(analysis.estimatedBits)+" bits of entropy after pattern checks."
rating.dataset.level=String(analysis.level)
details.setRows([["Length",analysis.length+" characters"],["Character classes",analysis.classes.join(", ")],["Character pool",analysis.poolSize+" possible characters"],["Entropy if fully random",Math.round(analysis.naiveBits)+" bits"],["Estimated entropy",Math.round(analysis.estimatedBits)+" bits"],["Rating",analysis.rating]])
crackTimes.setRows(analysis.crackTimes)
findings.replaceChildren(...analysis.findings.map(finding=>{
const item=create("li","iu-finding",finding.text)
item.dataset.kind=finding.kind
return item
}))
}
const forget=()=>{
input.value=""
input.type="password"
toggle.textContent="Show"
toggle.setAttribute("aria-pressed","false")
update()
}
const clearButton=createButton("Clear","set-btn",()=>{
forget()
input.focus()
})
input.addEventListener("input",update)
window.addEventListener("pagehide",forget)
const grid=create("div","iu-grid")
grid.append(createCard("",details.block),createCard("",crackTimes.block))
panel.append(createCard("",createRow(createField("Password",input,"iu-field-grow"),toggle,clearButton),meter,rating,findings),grid,createNote("The entropy figure is an estimate. It starts from length and character variety, then lowers the result for a small built in list of the most common passwords, keyboard walks, sequences, repeats and years. It cannot know about reuse, leaked passwords or personal details such as names and birthdays, so a good rating is not a guarantee."))
update()
return{leave:forget}
}
const buildDefang=panel=>{
const input=createTextarea("http://malicious.example.com/login.php",6)
const bracketScheme=create("input")
bracketScheme.type="checkbox"
const bracketLabel=create("label","set-check")
bracketLabel.append(bracketScheme,create("span","","Also write :// as [://]"))
const message=createMessage()
const output=createOutput("Output")
const run=()=>{
if(!input.value.trim()){
output.setText("")
showMessage(message,"")
return
}
if(direction.getValue()==="defang"){
const count=core.countIndicators(input.value)
output.setText(core.defangText(input.value,bracketScheme.checked))
showMessage(message,count?"Defanged "+count+" indicator"+(count===1?"":"s")+". Safe to paste into a report, ticket or chat.":"Nothing that looks like a URL, domain, IP address or email address was found.",count?"success":"warning")
return
}
const refanged=core.refangText(input.value)
output.setText(refanged)
showMessage(message,refanged===input.value?"Nothing was defanged in this text.":"Refanged. These are live indicators again: do not click or open them outside an isolated lab.","warning")
}
const direction=createChoice([["defang","Defang"],["refang","Refang"]],"Direction",run)
const swapButton=createButton("Swap input and output","set-btn",()=>{
if(!output.getText())return
input.value=output.getText()
direction.select(direction.getValue()==="defang"?"refang":"defang")
run()
input.focus()
})
const clearButton=createButton("Clear","set-btn",()=>{
input.value=""
run()
input.focus()
})
input.addEventListener("input",debounce(run,80))
bracketScheme.addEventListener("change",run)
panel.append(createCard("",createField("Input",input),createRow(direction.group,bracketLabel,swapButton,clearButton),message),createCard("",output.block),createNote("Anything shaped like a domain is defanged, so a file name such as report.pdf in running text is changed too. Check the output before you send it."))
}
const buildCommandBuilder=panel=>{
if(typeof LoyaCommandBuilder==="undefined"){
panel.append(createNote("The command builder is not loaded.","error"))
return null
}
const controller=LoyaCommandBuilder.mount(panel,{})
return{enter:()=>controller.sync()}
}
const tools=[
{identifier:"codec",keywords:"base64 base64url url html hex binary",label:"Encode and decode",icon:"commands",help:"Convert text to and from Base64, Base64URL, URL encoding, HTML entities, hex and binary, always as UTF-8.",build:buildCodec},
{identifier:"hash",keywords:"md5 sha1 sha256 sha384 sha512 digest checksum",label:"Hash generator",icon:"key",help:"MD5, SHA-1, SHA-256, SHA-384 and SHA-512 of the text you type, calculated as you type.",build:buildHashGenerator},
{identifier:"identify",keywords:"hashcat type ntlm bcrypt",label:"Hash identifier",icon:"search",help:"Paste a hash to see the likely types from its length, character set and prefix, with the hashcat mode where one is well known.",build:buildHashIdentifier},
{identifier:"jwt",keywords:"token json bearer claims",label:"JWT decoder",icon:"file",help:"Paste a JSON Web Token to read its header, payload and time claims as UTC dates.",build:buildJwtDecoder},
{identifier:"subnet",keywords:"ipv4 netmask broadcast hosts network",label:"Subnet calculator",icon:"table",help:"Enter an IPv4 address in CIDR notation such as 10.10.10.0/24, or an address with a netmask such as 192.168.1.77 255.255.255.192.",build:buildSubnetCalculator},
{identifier:"timestamp",keywords:"unix epoch filetime date time",label:"Timestamp converter",icon:"clock",help:"Convert Unix seconds, Unix milliseconds and Windows FILETIME to dates, and dates back to timestamps.",build:buildTimestampConverter},
{identifier:"recipe",keywords:"cyberchef chain gunzip rot13 base32 auto detect",label:"Recipe decoder",icon:"chain",help:"Chain decoding steps and see the result after each one, with auto detect suggesting the next step.",build:buildRecipeDecoder},
{identifier:"regex",keywords:"pattern expression match",label:"Regex tester",icon:"marker",help:"Test a JavaScript regular expression against sample text, with highlighted matches and every capture group listed.",build:buildRegexTester},
{identifier:"cidr",keywords:"ipv6 range scope expand contains merge summarize",label:"CIDR tools",icon:"target",help:"Turn scopes into target lists, check whether an address is in scope and shrink long allow lists, for IPv4 and IPv6.",build:buildCidrTools},
{identifier:"password",keywords:"entropy crack passphrase",label:"Password strength",icon:"keyboard",help:"See how long a password would hold up against guessing: it is checked in this window only and never saved, logged or sent.",build:buildPasswordStrength},
{identifier:"defang",keywords:"ioc indicator url domain hxxp",label:"Defang and refang",icon:"link",help:"Make URLs, domains, IP addresses and email addresses unclickable for reports and tickets, or turn defanged indicators back into their real form.",build:buildDefang},
{identifier:"builder",keywords:"nmap gobuster ffuf hydra hashcat john sqlmap nikto curl openssl tcpdump tshark ssh netcat flags command line",label:"Command builder",icon:"command-line",help:"Pick a tool, fill a short form and get a command line with every flag explained. Values are quoted for Bash or PowerShell and noisy or risky options carry a warning.",build:buildCommandBuilder}
]
const mount=rootElement=>{
if(!rootElement||mountedRoot===rootElement||rootElement.querySelector(":scope > .iu-root"))return
mountedRoot=rootElement
const root=create("div","iu-root")
const rail=create("nav","iu-rail glass-panel")
rail.setAttribute("aria-label","Utilities")
const filterWrap=create("div","iu-filter")
const filterInput=create("input","set-input iu-filter-input")
filterInput.type="search"
filterInput.autocomplete="off"
filterInput.spellcheck=false
filterInput.placeholder="Filter tools"
filterInput.setAttribute("aria-label","Filter tools")
filterWrap.append(createIcon("search"),filterInput)
const tabList=create("div","iu-tabs")
tabList.setAttribute("role","tablist")
tabList.setAttribute("aria-label","Offline tools")
tabList.setAttribute("aria-orientation","vertical")
const emptyFilter=create("p","iu-filter-empty","No tool matches.")
emptyFilter.hidden=true
const main=create("div","iu-main")
const entries=tools.map(tool=>{
const tab=create("button","iu-tab")
tab.type="button"
tab.id=nextIdentifier("tab")
tab.setAttribute("role","tab")
tab.setAttribute("aria-selected","false")
tab.tabIndex=-1
tab.append(createIcon(tool.icon),create("span","iu-tab-label",tool.label))
const panel=create("section","iu-panel")
panel.id=nextIdentifier("panel")
panel.setAttribute("role","tabpanel")
panel.setAttribute("aria-labelledby",tab.id)
panel.hidden=true
tab.setAttribute("aria-controls",panel.id)
tabList.append(tab)
main.append(panel)
return{tool,tab,panel,isBuilt:false,hooks:null}
})
let activeEntry=null
const activate=(entry,shouldFocus)=>{
if(activeEntry===entry){
if(shouldFocus)entry.tab.focus()
return
}
if(activeEntry&&activeEntry.hooks&&activeEntry.hooks.leave)activeEntry.hooks.leave()
entries.forEach(candidate=>{
const isActive=candidate===entry
candidate.tab.classList.toggle("iu-active",isActive)
candidate.tab.setAttribute("aria-selected",String(isActive))
candidate.tab.tabIndex=isActive?0:-1
candidate.panel.hidden=!isActive
})
if(!entry.isBuilt){
entry.isBuilt=true
const head=create("header","iu-head")
head.append(create("h2","iu-title",entry.tool.label),create("p","iu-help",entry.tool.help))
entry.panel.append(head)
try{
entry.hooks=entry.tool.build(entry.panel)||null
}catch(error){
entry.panel.append(createNote("This tool could not start: "+error.message,"error"))
}
}else if(entry.hooks&&entry.hooks.enter)entry.hooks.enter()
activeEntry=entry
main.scrollTop=0
writeStored(storageKey,entry.tool.identifier)
if(typeof entry.tab.scrollIntoView==="function")entry.tab.scrollIntoView({block:"nearest",inline:"nearest"})
if(shouldFocus)entry.tab.focus()
}
const visibleEntries=()=>entries.filter(entry=>!entry.tab.hidden)
const moveFocus=(fromEntry,offset)=>{
const visible=visibleEntries()
if(!visible.length)return
const index=visible.indexOf(fromEntry)
const target=offset==="first"?visible[0]:offset==="last"?visible[visible.length-1]:visible[(index+offset+visible.length)%visible.length]
entries.forEach(entry=>{
entry.tab.tabIndex=entry===target?0:-1
})
target.tab.focus()
}
entries.forEach(entry=>{
entry.tab.addEventListener("click",()=>activate(entry,false))
entry.tab.addEventListener("keydown",event=>{
const moves={ArrowDown:1,ArrowRight:1,ArrowUp:-1,ArrowLeft:-1,Home:"first",End:"last"}
if(Object.hasOwn(moves,event.key)){
event.preventDefault()
moveFocus(entry,moves[event.key])
}else if(event.key==="Enter"||event.key===" "){
event.preventDefault()
activate(entry,true)
}
})
})
tabList.addEventListener("focusout",event=>{
if(tabList.contains(event.relatedTarget))return
const visible=visibleEntries()
const home=activeEntry&&!activeEntry.tab.hidden?activeEntry:visible[0]
entries.forEach(entry=>{
entry.tab.tabIndex=entry===home?0:-1
})
})
filterInput.addEventListener("input",()=>{
const query=filterInput.value.trim().toLowerCase()
entries.forEach(entry=>{
entry.tab.hidden=Boolean(query)&&!(entry.tool.label+" "+entry.tool.keywords).toLowerCase().includes(query)
})
const visible=visibleEntries()
emptyFilter.hidden=visible.length>0
const home=activeEntry&&!activeEntry.tab.hidden?activeEntry:visible[0]
entries.forEach(entry=>{
entry.tab.tabIndex=entry===home?0:-1
})
})
filterInput.addEventListener("keydown",event=>{
const visible=visibleEntries()
if(!visible.length)return
if(event.key==="ArrowDown"){
event.preventDefault()
moveFocus(null,"first")
}else if(event.key==="Enter"){
event.preventDefault()
activate(visible[0],false)
}
})
rail.append(filterWrap,tabList,emptyFilter)
root.append(rail,main)
rootElement.append(root)
const storedIdentifier=readStored(storageKey)
activate(entries.find(entry=>entry.tool.identifier===storedIdentifier)||entries[0],false)
}
return{mount}
})()
