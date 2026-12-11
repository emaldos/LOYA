const TOOLS_ALIAS_RX=/^[a-z0-9][a-z0-9_.-]{0,31}$/
const TOOLS_RESERVED_ALIASES=["echo","rem","set","call","if","for","goto","cls","exit","cd","start","help","loya","tools","all"]
const TOOLS_BINARY_NAME_RX=/^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}$/
const TOOLS_PACKAGE_RX=/^[a-z0-9][a-z0-9+.-]{0,63}$/
const TOOLS_WINDOWS_SCRIPT_RX=/\.(bat|cmd|ps1|vbs|js|lnk)$/i
const TOOLS_CONTROL_RX=/[\u0000-\u001f\u007f]/
const TOOLS_HOTKEY_HINT="Try Alt+Shift+letter or Ctrl+Alt+Shift+letter."
const TOOLS_VIEW_ONLY_KEYS=["builtin","modified","hidden","installed","available","unavailable_reason","install_command","shell_id"]
const TOOLS_FORM_KEYS=["name","alias","kind","target","binary","package","arguments","terminal_mode","needs_root","working_dir","distro","hotkey","icon","category","favorite","description","docs_url"]
const TOOLS_NEW_PRESET={name:"",alias:"",kind:"cli",target:"kali",binary:"",package:"",arguments:"",terminal_mode:"line",needs_root:false,working_dir:"",distro:"",hotkey:"",icon:"wrench",category:"custom",favorite:false,description:"",docs_url:""}
const TOOLS_DISTRO_RX=/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
const TOOLS_DEFAULT_DISTRO="kali-linux"
let toolsEditorCounter=0
function toolsEditorEscape(value){return typeof toolsEscape==="function"?toolsEscape(value):String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function toolsKnownTools(){
if(typeof toolsPageState!=="undefined"&&toolsPageState.tools&&toolsPageState.tools.length)return toolsPageState.tools
const api=typeof toolsApi==="function"?toolsApi():null
if(api&&typeof api.list==="function"){try{return api.list()||[]}catch(_){return []}}
return []
}
function toolsKnownEnvironment(){return typeof toolsPageState!=="undefined"&&toolsPageState.environment?toolsPageState.environment:null}
function toolsIsLinux(environment){return !!(environment&&environment.platform==="linux")}
function toolsCheckName(name){
const value=String(name||"").trim()
if(!value)return "Give the tool a name."
if(value.length>60)return "Keep the name under 60 characters."
return TOOLS_CONTROL_RX.test(value)?"The name has a control character.":""
}
function toolsCheckAlias(alias,toolId,tools){
const value=String(alias||"").trim()
if(!value)return "Give the tool an alias for @alias in the terminal."
if(!TOOLS_ALIAS_RX.test(value))return "Use lower case letters, digits, dot, dash or underscore, starting with a letter or digit, up to 32."
if(TOOLS_RESERVED_ALIASES.indexOf(value)>=0)return "@"+value+" is reserved by the shell or LOYA."
const taken=(tools||[]).find((tool)=>tool&&tool.id!==toolId&&String(tool.alias||"").toLowerCase()===value)
return taken?"@"+value+" is taken by "+taken.name+".":""
}
function toolsCheckBinary(binary,target,kind){
const value=String(binary||"").trim()
if(!value)return "Enter the program to start."
if(TOOLS_CONTROL_RX.test(value))return "The program has a control character."
if(target==="windows"){
if(kind==="gui"&&TOOLS_WINDOWS_SCRIPT_RX.test(value))return "GUI apps must be a .exe program. Scripts and shortcuts are not allowed."
if(/^[A-Za-z]:\\/.test(value))return /\.exe$/i.test(value)?"":"Use the full path of a .exe program, like C:\\Tools\\app.exe."
return TOOLS_BINARY_NAME_RX.test(value)?"":"Use a program name like notepad or a full path like C:\\Tools\\app.exe."
}
if(value.charAt(0)==="/"){
if(value.length>255)return "Keep the path under 255 characters."
return value.split("/").indexOf("..")>=0?"The path cannot contain a .. folder.":""
}
return TOOLS_BINARY_NAME_RX.test(value)?"":"Use a program name like nmap or a full path like /usr/bin/nmap."
}
function toolsCheckPackage(name){const value=String(name||"").trim();return !value||TOOLS_PACKAGE_RX.test(value)?"":"Use an apt package name like nmap, lower case."}
function toolsCheckArguments(text){
const value=String(text||"")
if(/[\r\n]/.test(value))return "Arguments must stay on one line."
if(value.indexOf("\u0000")>=0)return "The arguments have a NUL character."
return value.length>2000?"Keep the arguments under 2000 characters.":""
}
function toolsCheckWorkingDir(folder,target){
const value=String(folder||"").trim()
if(!value||value==="~")return ""
if(TOOLS_CONTROL_RX.test(value))return "The folder has a control character."
if(target==="windows")return /^[A-Za-z]:\\/.test(value)?"":"Use a full Windows folder like C:\\Work."
return value.charAt(0)==="/"||value.indexOf("~/")===0?"":"Use a full folder like /home/kali/work, or ~ for home."
}
function toolsCheckDistro(distro,target){
const value=String(distro||"").trim()
if(!value||target==="windows")return ""
return TOOLS_DISTRO_RX.test(value)?"":"Use a WSL distro name like kali-linux or Ubuntu-24.04."
}
function toolsCheckDocsUrl(url){
const value=String(url||"").trim()
if(!value)return ""
if(value.length>300)return "Keep the link under 300 characters."
return /^https?:\/\/[^\s]+$/i.test(value)?"":"Use a link that starts with http:// or https://."
}
function toolsCheckDescription(text){return String(text||"").length>500?"Keep the description under 500 characters.":""}
function toolsPlaceholders(text){
if(typeof LoyaElements==="undefined"||!LoyaElements)return []
return Array.from(new Set(LoyaElements.keys(String(text||""))))
}
function toolsArgumentsHint(names){
if(!names.length)return "Use {Element} placeholders like {IPv4}: you choose the values when it runs."
const listed=names.map((name)=>"{"+name+"}")
if(listed.length===1)return listed[0]+" is an element: you choose the value when it runs."
return listed.slice(0,-1).join(", ")+" and "+listed[listed.length-1]+" are elements: you choose the values when it runs."
}
function toolsPreviewLine(form){
const binary=String(form.binary||"").trim()||"program"
const args=String(form.arguments||"").trim()
return (form.kind!=="gui"&&form.target!=="windows"&&form.needs_root?"sudo ":"")+binary+(args?" "+args:"")
}
function toolsPreviewDestination(form,environment){
const linux=toolsIsLinux(environment)
if(form.kind==="gui"){
if(form.target==="windows")return "starts as a Windows app"
return (linux?"opens as a window on your desktop":"opens as a window through WSLg")+(form.needs_root?", as root after you confirm":"")
}
const distro=String(form.distro||"").trim()
const where=form.target==="windows"?"a Windows shell":linux?"your shell":distro&&distro!==TOOLS_DEFAULT_DISTRO?distro+" (WSL)":"Kali Linux (WSL)"
return "runs in "+where+", new tab"+(form.terminal_mode==="full"?", full terminal":"")
}
function toolsHotkeyCheck(combo,toolId,tools){
if(!combo)return {level:"",message:""}
if(typeof toolsHotkeyConflict==="function"){
try{const result=toolsHotkeyConflict(combo,toolId,{tools:tools||[]});if(result&&typeof result==="object")return {level:result.level||"",message:result.message||""}}catch(_){}
}
const normal=typeof shortcutNormalize==="function"?shortcutNormalize(combo):combo
if(!normal)return {level:"error",message:combo+" needs Ctrl or Alt, or use F1 to F12."}
const reserved=typeof shortcutConflict==="function"?shortcutConflict(normal):""
if(reserved)return {level:"error",message:reserved}
const taken=(tools||[]).find((tool)=>tool&&tool.id!==toolId&&tool.hotkey===normal)
if(taken)return {level:"error",message:"Already used by "+taken.name+"."}
return {level:"",message:""}
}
function toolsFormFromTool(tool,preset){
const form=Object.assign({},TOOLS_NEW_PRESET,tool||{},preset||{})
TOOLS_FORM_KEYS.forEach((key)=>{if(form[key]===undefined||form[key]===null)form[key]=TOOLS_NEW_PRESET[key]})
form.needs_root=!!form.needs_root
form.favorite=!!form.favorite
if(form.kind!=="gui")form.kind="cli"
if(form.target!=="windows")form.target="kali"
if(form.terminal_mode!=="full")form.terminal_mode="line"
if(form.target==="windows"||form.distro===TOOLS_DEFAULT_DISTRO)form.distro=""
return form
}
function toolsRecordFromForm(base,form){
const record=Object.assign({},base||{})
TOOLS_VIEW_ONLY_KEYS.forEach((key)=>{delete record[key]})
TOOLS_FORM_KEYS.forEach((key)=>{const value=form[key];record[key]=typeof value==="string"&&key!=="arguments"?value.trim():value})
record.alias=String(record.alias||"").toLowerCase()
if(record.kind==="gui")record.terminal_mode=base&&base.terminal_mode?base.terminal_mode:"line"
if(!base)record.source="user"
return record
}
function toolsFormErrors(form,toolId,tools){
const errors={}
const put=(key,message)=>{if(message)errors[key]=message}
put("name",toolsCheckName(form.name))
put("alias",toolsCheckAlias(form.alias,toolId,tools))
put("binary",toolsCheckBinary(form.binary,form.target,form.kind))
put("package",toolsCheckPackage(form.package))
put("arguments",toolsCheckArguments(form.arguments))
put("working_dir",toolsCheckWorkingDir(form.working_dir,form.target))
put("distro",toolsCheckDistro(form.distro,form.target))
put("docs_url",toolsCheckDocsUrl(form.docs_url))
put("description",toolsCheckDescription(form.description))
const hotkey=toolsHotkeyCheck(form.hotkey,toolId,tools)
if(hotkey.level==="error")errors.hotkey=hotkey.message
return errors
}
function toolsParseSaveErrors(error){
const message=error&&typeof error==="object"&&error.message!==undefined?String(error.message):String(error||"")
const at=message.indexOf("errors:")
if(at<0)return null
try{const list=JSON.parse(message.slice(at+7).trim());return Array.isArray(list)?list:null}catch(_){return null}
}
function toolsIsConflict(error){const message=error&&error.message?String(error.message):String(error||"");return /(^|\W)conflict:/i.test(message)}
function toolsSegHtml(field,value,options,label){return '<div class="tl-seg" role="radiogroup" aria-label="'+toolsEditorEscape(label)+'" data-seg="'+field+'">'+options.map((option)=>'<button type="button" class="tl-seg-option'+(option.value===value?" is-on":"")+'" role="radio" aria-checked="'+(option.value===value?"true":"false")+'" tabindex="'+(option.value===value?"0":"-1")+'" data-value="'+toolsEditorEscape(option.value)+'"'+(option.hidden?" hidden":"")+'>'+toolsEditorEscape(option.label)+'</button>').join("")+'</div>'}
function toolsSegChoose(option){
const seg=option.closest(".tl-seg")
seg.querySelectorAll(".tl-seg-option").forEach((button)=>{const on=button===option;button.classList.toggle("is-on",on);button.setAttribute("aria-checked",on?"true":"false");button.tabIndex=on?0:-1})
return seg
}
function toolsSegKeyTarget(option,key){
const step={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[key]
const options=Array.from(option.closest(".tl-seg").querySelectorAll(".tl-seg-option")).filter((button)=>!button.hidden)
if(!options.length)return null
if(key==="Home")return options[0]
if(key==="End")return options[options.length-1]
if(!step)return null
const at=options.indexOf(option)
return options[(at+step+options.length)%options.length]
}
let toolsHotkeyCounter=0
function toolsHotkeyHtml(value){const id="tlHkMsg"+(++toolsHotkeyCounter);return '<div class="tl-hk"><input type="text" class="tl-input tl-hk-input" readonly value="'+toolsEditorEscape(value)+'" placeholder="Not set" aria-label="Hot key, press the keys" aria-describedby="'+id+'" data-field="hotkey"><button type="button" class="tl-btn tl-hk-clear" aria-label="Clear the hot key">Clear</button><span class="tl-hk-msg" id="'+id+'" role="status" aria-live="polite">'+toolsEditorEscape(TOOLS_HOTKEY_HINT)+'</span></div>'}
function toolsBindHotkeyRecorder(wrap,options){
const input=wrap.querySelector(".tl-hk-input"),clear=wrap.querySelector(".tl-hk-clear"),message=wrap.querySelector(".tl-hk-msg")
const settings=Object.assign({value:"",toolId:"",tools:()=>[],onChange:()=>{}},options||{})
const recorder={value:settings.value||""}
const say=(text,level)=>{message.textContent=text||TOOLS_HOTKEY_HINT;message.classList.toggle("is-error",level==="error");message.classList.toggle("is-warn",level==="warn")}
const set=(combo)=>{recorder.value=combo;input.value=combo;settings.onChange(combo)}
const onKey=(event)=>{
if(document.activeElement!==input)return
if(event.key==="Tab"&&!event.ctrlKey&&!event.altKey)return
event.preventDefault()
event.stopPropagation()
if(event.key==="Escape"){input.blur();return}
if((event.key==="Backspace"||event.key==="Delete")&&!event.ctrlKey&&!event.altKey){set("");say("","");input.blur();return}
const combo=typeof shortcutFromEvent==="function"?shortcutFromEvent(event):""
if(!combo)return
const normal=typeof shortcutNormalize==="function"?shortcutNormalize(combo):combo
if(!normal){say(combo+" needs Ctrl or Alt, or use F1 to F12.","error");return}
const check=toolsHotkeyCheck(normal,settings.toolId,settings.tools())
if(check.level==="error"){say(check.message,"error");return}
set(normal)
say(check.message,check.level)
input.blur()
}
input.addEventListener("focus",()=>{input.value="";input.placeholder="Press keys...";window.addEventListener("keydown",onKey,true)})
input.addEventListener("blur",()=>{window.removeEventListener("keydown",onKey,true);input.value=recorder.value;input.placeholder="Not set"})
clear.addEventListener("click",()=>{set("");say("","")})
recorder.input=input
recorder.say=say
return recorder
}
function toolsEditorBodyHtml(form,state){
const prefix="tlEd"+(++toolsEditorCounter)
const linux=toolsIsLinux(state.environment)
const categories=state.categories&&state.categories.length?state.categories:(typeof toolsNormalizeCategories==="function"?toolsNormalizeCategories(null):[])
const icons=state.icons&&state.icons.length?state.icons:(typeof TOOLS_ICON_FALLBACK!=="undefined"?TOOLS_ICON_FALLBACK:["wrench"])
const field=(key,label,control,wide,hint)=>'<div class="tl-field'+(wide?" tl-field-wide":"")+'" data-for="'+key+'"><label class="tl-field-label" for="'+prefix+key+'">'+toolsEditorEscape(label)+'</label>'+control+(hint!==undefined?'<span class="tl-field-hint" data-hint="'+key+'">'+toolsEditorEscape(hint)+'</span>':"")+'<span class="tl-field-error" data-error="'+key+'" role="alert"></span></div>'
const text=(key,value,extra)=>'<input type="text" class="tl-input'+(extra&&extra.mono?" is-mono":"")+'" id="'+prefix+key+'" data-field="'+key+'" value="'+toolsEditorEscape(value)+'" autocomplete="off" spellcheck="false"'+(extra&&extra.placeholder?' placeholder="'+toolsEditorEscape(extra.placeholder)+'"':"")+(extra&&extra.max?' maxlength="'+extra.max+'"':"")+'>'
const select=(key,value,options)=>'<select class="tl-input tl-select" id="'+prefix+key+'" data-field="'+key+'">'+options.map((option)=>'<option value="'+toolsEditorEscape(option.value)+'"'+(option.value===value?" selected":"")+'>'+toolsEditorEscape(option.label)+'</option>').join("")+'</select>'
const groupField=(key,label,control,wide)=>'<div class="tl-field'+(wide?" tl-field-wide":"")+'" data-for="'+key+'"><span class="tl-field-label">'+toolsEditorEscape(label)+'</span>'+control+'</div>'
const categoryOptions=categories.map((category)=>({value:category.id,label:category.label}))
if(!categoryOptions.some((option)=>option.value===form.category))categoryOptions.push({value:form.category,label:form.category})
const iconOptions=icons.map((icon)=>({value:icon,label:icon.replace(/-/g," ")}))
if(!iconOptions.some((option)=>option.value===form.icon))iconOptions.push({value:form.icon,label:form.icon})
return '<div class="tl-ed-grid">'
+field("name","Name",text("name",form.name,{max:60,placeholder:"Nmap"}),false)
+field("alias","Alias",'<div class="tl-alias"><span class="tl-alias-prefix">@</span>'+text("alias",form.alias,{mono:true,max:32,placeholder:"nmap"})+'</div>',false)
+groupField("kind","Kind",toolsSegHtml("kind",form.kind,[{value:"cli",label:"CLI"},{value:"gui",label:"GUI"}],"Kind"),false)
+groupField("target","Runs on",toolsSegHtml("target",form.target,[{value:"kali",label:linux?"This machine":"Kali"},{value:"windows",label:"Windows",hidden:linux&&form.target!=="windows"}],"Runs on"),false)
+field("binary","Program",text("binary",form.binary,{mono:true,placeholder:"nmap"}),false)
+field("package","Package",text("package",form.package,{mono:true,max:64,placeholder:"nmap"}),false,"Only used to show the install command.")
+field("arguments","Arguments",text("arguments",form.arguments,{mono:true,max:2000,placeholder:"-sV -Pn {IPv4}"}),true,toolsArgumentsHint(toolsPlaceholders(form.arguments)))
+'<div class="tl-field tl-field-wide tl-ed-run" data-for="terminal_mode"><span class="tl-field-label">Terminal</span><div class="tl-ed-inline">'+toolsSegHtml("terminal_mode",form.terminal_mode,[{value:"line",label:"Line mode"},{value:"full",label:"Full terminal, for interactive programs"}],"Terminal")+'<label class="tl-check"><input type="checkbox" data-field="needs_root"'+(form.needs_root?" checked":"")+'><span>Needs root</span></label></div><span class="tl-field-hint" data-hint="needs_root"></span></div>'
+field("working_dir","Working folder",text("working_dir",form.working_dir,{mono:true,placeholder:form.target==="windows"?"C:\\Work":"~"}),linux)
+(linux?"":field("distro","WSL distro",text("distro",form.distro,{mono:true,max:64,placeholder:TOOLS_DEFAULT_DISTRO}),false,"Empty means kali-linux. Another distro runs the tool there."))
+field("category","Category",select("category",form.category,categoryOptions),false)
+'<div class="tl-field" data-for="icon"><label class="tl-field-label" for="'+prefix+'icon">Icon</label><div class="tl-ed-inline"><i class="icon icon-'+toolsEditorEscape(form.icon)+' tl-icon-preview" data-icon-preview></i>'+select("icon",form.icon,iconOptions)+'</div></div>'
+'<div class="tl-field tl-field-wide" data-for="favorite"><label class="tl-check"><input type="checkbox" data-field="favorite"'+(form.favorite?" checked":"")+'><span>Favourite, keep it at the top</span></label></div>'
+'<div class="tl-field tl-field-wide" data-for="hotkey"><span class="tl-field-label">Hot key</span>'+toolsHotkeyHtml(form.hotkey)+'<span class="tl-field-error" data-error="hotkey" role="alert"></span></div>'
+'<div class="tl-field tl-field-wide" data-for="description"><label class="tl-field-label" for="'+prefix+'description">Description</label><textarea class="tl-input tl-textarea" id="'+prefix+'description" data-field="description" rows="2" maxlength="500">'+toolsEditorEscape(form.description)+'</textarea><span class="tl-field-error" data-error="description" role="alert"></span></div>'
+'<div class="tl-field tl-field-wide" data-for="docs_url"><label class="tl-field-label" for="'+prefix+'docs_url">Docs link</label><div class="tl-ed-inline">'+text("docs_url",form.docs_url,{max:300,placeholder:"https://www.kali.org/tools/nmap/"})+'<button type="button" class="tl-btn tl-btn-icon" data-copy-docs title="Copy the link" aria-label="Copy the link"><i class="icon icon-copy"></i></button></div><span class="tl-field-hint">Saved here only, LOYA never opens it.</span><span class="tl-field-error" data-error="docs_url" role="alert"></span></div>'
+'<div class="tl-field tl-field-wide tl-preview" data-for="preview"><span class="tl-field-label">Preview</span><code class="tl-preview-line" data-preview-line></code><span class="tl-preview-dest" data-preview-dest></span></div>'
+'</div>'
}
function toolsEditorRead(root,form){
root.querySelectorAll("[data-field]").forEach((element)=>{
const key=element.dataset.field
if(key==="hotkey")return
form[key]=element.type==="checkbox"?element.checked:element.value
})
root.querySelectorAll(".tl-seg[data-seg]").forEach((seg)=>{const on=seg.querySelector(".tl-seg-option.is-on");if(on)form[seg.dataset.seg]=on.dataset.value})
return form
}
function toolsEditorShowErrors(root,errors,touched){
root.querySelectorAll("[data-error]").forEach((slot)=>{
const key=slot.dataset.error
const message=errors[key]&&(!touched||touched.has(key))?errors[key]:""
slot.textContent=message
const input=root.querySelector('[data-field="'+key+'"]')
if(input){if(message)input.setAttribute("aria-invalid","true");else input.removeAttribute("aria-invalid")}
const wrap=slot.closest(".tl-field")
if(wrap)wrap.classList.toggle("is-invalid",!!message)
})
}
function toolsEditorSync(root,form,environment){
const gui=form.kind==="gui"
const run=root.querySelector(".tl-ed-run")
const seg=run.querySelector('.tl-seg[data-seg="terminal_mode"]')
seg.classList.toggle("is-hidden",gui)
run.querySelector('[data-hint="needs_root"]').textContent=gui&&form.needs_root?(form.target==="windows"?"LOYA does not start Windows programs as administrator.":"GUI apps start as root only after you confirm each launch."):form.needs_root&&form.target!=="windows"?"The line starts with sudo; you type the password in the terminal.":""
const argsHint=root.querySelector('[data-hint="arguments"]')
if(argsHint)argsHint.textContent=toolsArgumentsHint(toolsPlaceholders(form.arguments))
const preview=root.querySelector("[data-icon-preview]")
if(preview)preview.className="icon icon-"+(/^[a-z0-9-]+$/.test(form.icon)?form.icon:"wrench")+" tl-icon-preview"
root.querySelector("[data-preview-line]").textContent=toolsPreviewLine(form)
root.querySelector("[data-preview-dest]").textContent="("+toolsPreviewDestination(form,environment)+")"
const folder=root.querySelector('[data-field="working_dir"]')
if(folder)folder.placeholder=form.target==="windows"?"C:\\Work":"~"
const distro=root.querySelector('[data-for="distro"]')
if(distro)distro.classList.toggle("is-hidden",form.target==="windows")
}
function toolsEditorSnapshot(form){return JSON.stringify(TOOLS_FORM_KEYS.map((key)=>form[key]))}
function toolsOpenEditor(toolId,preset){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
if(typeof toolsPageState!=="undefined"&&toolsPageState.readOnly){if(typeof toolsSay==="function")toolsSay(TOOLS_READ_ONLY_TEXT,"error");return Promise.resolve(null)}
const known=(wantedId)=>toolsKnownTools().find((tool)=>tool.id===wantedId)||null
const source=toolId?(known(toolId)?Promise.resolve(known(toolId)):bridgeCall("tools.get",[toolId])):Promise.resolve(null)
return source.then((tool)=>toolsEditorOpenCard(tool,preset)).catch((error)=>{if(typeof toolsSay==="function")toolsSay(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not open the tool."):"Could not open the tool.","error");return null})
}
function toolsEditorOpenCard(tool,preset){
const isNew=!tool
const state=typeof toolsPageState!=="undefined"?toolsPageState:{environment:null,categories:[],icons:[]}
const environment=toolsKnownEnvironment()
const form=toolsFormFromTool(tool,preset)
const toolId=tool?tool.id:""
const initial=toolsEditorSnapshot(form)
const touched=new Set(isNew?[]:TOOLS_FORM_KEYS)
const body=document.createElement("div")
body.className="tl-ed-body"
body.innerHTML=toolsEditorBodyHtml(form,state)
if(tool&&typeof LoyaToolsOsint!=="undefined"&&LoyaToolsOsint)LoyaToolsOsint.mountEditor(body,tool)
let saving=false
const refresh=()=>{toolsEditorRead(body,form);toolsEditorSync(body,form,environment);toolsEditorShowErrors(body,toolsFormErrors(form,toolId,toolsKnownTools()),touched)}
const recorder=toolsBindHotkeyRecorder(body.querySelector(".tl-hk"),{value:form.hotkey,toolId,tools:toolsKnownTools,onChange:(combo)=>{form.hotkey=combo;touched.add("hotkey");refresh()}})
const save=(launchAfter)=>{
if(saving)return
refresh()
TOOLS_FORM_KEYS.forEach((key)=>touched.add(key))
const errors=toolsFormErrors(form,toolId,toolsKnownTools())
toolsEditorShowErrors(body,errors,touched)
const firstKey=TOOLS_FORM_KEYS.find((key)=>errors[key])
if(firstKey){card.setStatus("Fix the marked fields.","error");const input=body.querySelector('[data-field="'+firstKey+'"]');if(input)input.focus();return}
saving=true
card.setBusy(true)
card.setStatus("Saving...")
const record=toolsRecordFromForm(tool,form)
bridgeCall("tools.save",[record,isNew?null:(tool.revision===undefined?null:tool.revision)]).then((view)=>{
saving=false
card.setBusy(false)
card.close("saved")
if(typeof toolsSay==="function")toolsSay((isNew?"Added ":"Saved ")+(view&&view.name||form.name),"success")
const after=typeof toolsAfterWrite==="function"?toolsAfterWrite():Promise.resolve()
return after.then(()=>{if(launchAfter&&typeof toolsPageLaunch==="function")return toolsPageLaunch(view||record,"card")})
}).catch((error)=>{
saving=false
card.setBusy(false)
const list=toolsParseSaveErrors(error)
if(list&&list.length){
const mapped={}
list.forEach((entry)=>{const key=entry&&entry.field;if(key&&TOOLS_FORM_KEYS.indexOf(key)>=0)mapped[key]=mapped[key]?mapped[key]+" "+entry.message:String(entry.message||"")})
toolsEditorShowErrors(body,mapped,null)
const loose=list.filter((entry)=>!entry||TOOLS_FORM_KEYS.indexOf(entry.field)<0).map((entry)=>String(entry&&entry.message||entry))
card.setStatus(loose.length?loose.join(" "):"Fix the marked fields.","error")
return
}
if(toolsIsConflict(error)){card.setStatus("This tool changed. Reload the page.","error");return}
card.setStatus(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not save the tool."):"Could not save the tool.","error")
})
}
const card=LoyaProfileCard.open({
onClose:()=>{if(typeof toolsReturnFocus==="function")toolsReturnFocus(toolId)},
title:isNew?"Add a tool":"Edit "+(tool.name||"tool"),
subtitle:isNew?"":(tool.builtin?"Built-in tool"+(tool.modified?", edited":""):tool.source==="detected"?"Found by Detect":"Your tool"),
icon:"wrench",size:"lg",className:"tl-ed",body,
initialFocus:'[data-field="name"]',
actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Save",kind:"primary",icon:"save"},{id:"save-launch",label:"Save and launch",icon:"play"}],
onAction:(actionId)=>{if(actionId==="save")save(false);if(actionId==="save-launch")save(true)},
onBeforeClose:(reason)=>{
refresh()
if(reason==="saved"||toolsEditorSnapshot(form)===initial)return true
return typeof appConfirm==="function"?appConfirm("Discard changes?",{okLabel:"Discard",danger:true}):true
}
})
body.addEventListener("input",(event)=>{
const key=event.target.dataset&&event.target.dataset.field
if(key)touched.add(key)
toolsEditorRead(body,form)
if(isNew&&key==="name"&&!touched.has("alias"))body.querySelector('[data-field="alias"]').value=toolsSuggestAlias(form.name,toolsKnownTools())
if(isNew&&key==="binary"&&!touched.has("package")&&form.target==="kali"&&TOOLS_BINARY_NAME_RX.test(form.binary.trim()))body.querySelector('[data-field="package"]').value=form.binary.trim().toLowerCase().replace(/[^a-z0-9+.-]/g,"")
refresh()
})
body.addEventListener("change",(event)=>{const key=event.target.dataset&&event.target.dataset.field;if(key)touched.add(key);refresh()})
body.addEventListener("click",(event)=>{
const option=event.target.closest(".tl-seg-option")
if(option){
const seg=toolsSegChoose(option)
touched.add(seg.dataset.seg)
refresh()
return
}
if(event.target.closest("[data-copy-docs]")){const value=String(form.docs_url||"").trim();if(value)toolsCopyText(value,"Link copied")}
})
body.addEventListener("keydown",(event)=>{
const segOption=event.target.closest?event.target.closest(".tl-seg-option"):null
if(segOption&&!event.ctrlKey&&!event.altKey&&!event.metaKey){
const next=toolsSegKeyTarget(segOption,event.key)
if(next){event.preventDefault();const seg=toolsSegChoose(next);next.focus();touched.add(seg.dataset.seg);refresh();return}
}
if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)){event.preventDefault();save(false);return}
if(event.key==="Enter"&&event.target.tagName==="INPUT"&&!event.target.classList.contains("tl-hk-input")&&event.target.type!=="checkbox"){event.preventDefault();save(false)}
})
body.querySelector('[data-field="alias"]').addEventListener("blur",()=>{touched.add("alias");refresh()})
card.recorder=recorder
refresh()
return card
}
function toolsSuggestAlias(name,tools){
const base=String(name||"").toLowerCase().replace(/[^a-z0-9_.-]+/g,"-").replace(/^[^a-z0-9]+/,"").replace(/-+$/,"").slice(0,32)
if(!base)return ""
const used=new Set((tools||[]).map((tool)=>String(tool.alias||"").toLowerCase()).concat(TOOLS_RESERVED_ALIASES))
if(!used.has(base))return base
for(let index=2;index<100;index++){const candidate=base.slice(0,30)+"-"+index;if(!used.has(candidate))return candidate}
return base
}
function toolsCopyText(text,doneMessage){
const done=()=>{if(typeof toolsSay==="function")toolsSay(doneMessage||"Copied","success")}
const failed=()=>{if(typeof toolsSay==="function")toolsSay("Could not copy","error")}
if(typeof navigator!=="undefined"&&navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text).then(done).catch(failed)
failed()
return Promise.resolve()
}
function toolsOpenHotkeyCard(tool){
if(!tool||typeof LoyaProfileCard==="undefined")return null
const body=document.createElement("div")
body.className="tl-hk-card"
body.innerHTML='<p class="tl-field-hint">Press the keys for @'+toolsEditorEscape(tool.alias)+'. Hot keys work inside LOYA only.</p>'+toolsHotkeyHtml(tool.hotkey||"")
let combo=tool.hotkey||""
const recorder=toolsBindHotkeyRecorder(body.querySelector(".tl-hk"),{value:combo,toolId:tool.id,tools:toolsKnownTools,onChange:(value)=>{combo=value}})
const card=LoyaProfileCard.open({
onClose:()=>{if(typeof toolsReturnFocus==="function")toolsReturnFocus(tool.id)},
title:"Hot key for "+tool.name,icon:"keyboard",size:"sm",className:"tl-ed tl-hk-dialog",body,
initialFocus:".tl-hk-input",
actions:[{id:"cancel",label:"Cancel"},{id:"save",label:"Save",kind:"primary",icon:"save"}],
onAction:(actionId)=>{
if(actionId!=="save")return
card.setBusy(true)
bridgeCall("tools.set_hotkey",[tool.id,combo]).then(()=>{
card.setBusy(false)
card.close("saved")
if(typeof toolsSay==="function")toolsSay(combo?tool.name+" starts with "+combo:"Hot key of "+tool.name+" removed","success")
if(typeof toolsAfterWrite==="function")toolsAfterWrite()
}).catch((error)=>{card.setBusy(false);card.setStatus(typeof toolsErrorText==="function"?toolsErrorText(error,"Could not save the hot key."):"Could not save the hot key.","error")})
}
})
card.recorder=recorder
return card
}
if(typeof module!=="undefined"&&module.exports)module.exports={TOOLS_ALIAS_RX,TOOLS_RESERVED_ALIASES,TOOLS_FORM_KEYS,TOOLS_NEW_PRESET,TOOLS_HOTKEY_HINT,toolsCheckName,toolsCheckDistro,toolsSegKeyTarget,toolsCheckAlias,toolsCheckBinary,toolsCheckPackage,toolsCheckArguments,toolsCheckWorkingDir,toolsCheckDocsUrl,toolsPlaceholders,toolsArgumentsHint,toolsPreviewLine,toolsPreviewDestination,toolsHotkeyCheck,toolsFormFromTool,toolsRecordFromForm,toolsFormErrors,toolsParseSaveErrors,toolsIsConflict,toolsSuggestAlias,toolsEditorBodyHtml}
