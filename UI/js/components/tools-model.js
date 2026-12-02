const TOOLS_EXTRA_RESERVED=["F1","F5","F11","F12","Ctrl+K","Ctrl+P","Ctrl+Shift+P","Alt+F4"]
const TOOLS_DESKTOP_KEYS=["Alt+F1","Alt+F2","Alt+F3","Alt+F6","Alt+F7","Alt+F8","Alt+F11","Alt+F12","Alt+Space","Alt+Insert","Alt+Delete","Alt+Shift+Tab","Alt+Shift+PageUp","Alt+Shift+PageDown","Ctrl+Escape","Ctrl+Shift+Escape","Ctrl+Alt+Escape","Ctrl+Alt+D","Ctrl+Alt+F","Ctrl+Alt+Home","Ctrl+Alt+End","Ctrl+Alt+Shift+T","Ctrl+Alt+Shift+ArrowLeft","Ctrl+Alt+Shift+ArrowRight","Ctrl+Alt+Shift+ArrowUp","Ctrl+Alt+Shift+ArrowDown"].concat("1234567890".split("").map((digit)=>"Ctrl+Alt+"+digit))
const TOOLS_CATEGORIES=[{id:"recon",label:"Recon",icon:"crosshair"},{id:"web",label:"Web",icon:"globe"},{id:"passwords",label:"Passwords",icon:"key"},{id:"wireless",label:"Wireless",icon:"wifi"},{id:"exploitation",label:"Exploitation",icon:"bug"},{id:"sniffing",label:"Sniffing",icon:"network"},{id:"forensics",label:"Forensics",icon:"search"},{id:"reporting",label:"Reporting",icon:"report"},{id:"custom",label:"My tools",icon:"wrench"},{id:"other",label:"Other",icon:"app-window"}]
const TOOLS_FAVOURITES_GROUP={id:"favourites",label:"Favourites",icon:"star"}
const TOOLS_ALIAS_WORD=/^\s*@([A-Za-z0-9][A-Za-z0-9_.-]{0,31})(?=\s|$)/
const TOOLS_AT_TYPING=/^\s*@[A-Za-z0-9_.-]*$/
const TOOLS_WINDOWS_SHELLS=["pwsh","powershell","cmd"]
const TOOLS_KALI_SHELL="wsl:kali-linux"
const TOOLS_SUGGEST_LIMIT=8
function toolsModelText(value){return value===undefined||value===null?"":String(value)}
function toolsModelLower(value){return toolsModelText(value).toLowerCase()}
function toolsModelVisible(tools){return (Array.isArray(tools)?tools:[]).filter((tool)=>tool&&!tool.hidden)}
function toolsCategoryList(categories){
const list=Array.isArray(categories)&&categories.length?categories:TOOLS_CATEGORIES
return list.map((category)=>Array.isArray(category)?{id:toolsModelText(category[0]),label:toolsModelText(category[1]),icon:toolsModelText(category[2])}:{id:toolsModelText(category.id),label:toolsModelText(category.label),icon:toolsModelText(category.icon)})
}
function toolsCategoryInfo(id,categories){
const list=toolsCategoryList(categories)
return list.find((category)=>category.id===id)||list.find((category)=>category.id==="other")||{id:"other",label:"Other",icon:"app-window"}
}
function toolsCompareByName(first,second){
const favourite=(second.favorite?1:0)-(first.favorite?1:0)
if(favourite)return favourite
return toolsModelLower(first.name).localeCompare(toolsModelLower(second.name))||toolsModelLower(first.alias).localeCompare(toolsModelLower(second.alias))
}
function toolsParseAtLine(text,tools){
const value=toolsModelText(text)
if(/[\r\n]/.test(value))return null
if(!/^\s*@/.test(value))return null
if(/^\s*@@/.test(value))return {escape:true,text:value.replace("@@","@")}
const match=TOOLS_ALIAS_WORD.exec(value)
if(!match)return null
const alias=match[1].toLowerCase()
const tool=toolsModelVisible(tools).find((item)=>toolsModelLower(item.alias)===alias)
if(!tool)return null
const rest=value.slice(match[0].length).trim()
return {tool,args:rest===""?null:rest}
}
function toolsAtActive(text,caret){
const value=toolsModelText(text)
if(/[\r\n]/.test(value))return false
if(caret!==undefined&&caret!==null&&caret!==value.length)return false
return TOOLS_AT_TYPING.test(value)
}
function toolsModelFuzzy(text,query){
let from=0
for(const character of query){
const at=text.indexOf(character,from)
if(at<0)return false
from=at+1
}
return true
}
function toolsSuggestMatches(text,tools,limit){
const word=toolsModelLower(toolsModelText(text).replace(/^\s*@/,"")).trim()
const max=limit||TOOLS_SUGGEST_LIMIT
const tierOf=(tool)=>{
if(!word)return 0
const alias=toolsModelLower(tool.alias),name=toolsModelLower(tool.name)
if(alias.startsWith(word))return 0
if(name.startsWith(word))return 1
if(alias.includes(word)||name.includes(word)||toolsModelLower(tool.binary).includes(word))return 2
if(toolsModelFuzzy(alias,word)||toolsModelFuzzy(name,word))return 3
return -1
}
return toolsModelVisible(tools).map((tool)=>({tool,tier:tierOf(tool)})).filter((row)=>row.tier>=0).sort((first,second)=>first.tier-second.tier||(second.tool.favorite?1:0)-(first.tool.favorite?1:0)||toolsModelLower(first.tool.alias).localeCompare(toolsModelLower(second.tool.alias))).slice(0,max).map((row)=>row.tool)
}
function toolsShellFamily(shellId){
const id=toolsModelText(shellId)
if(id==="powershell"||id==="pwsh")return "powershell"
if(id==="cmd")return "cmd"
return "posix"
}
function toolsDefaultWindowsShell(shells){
const found=(Array.isArray(shells)?shells:[]).find((shell)=>shell&&TOOLS_WINDOWS_SHELLS.includes(toolsModelText(shell.id)))
return found?found.id:"powershell"
}
function toolsNewTabShell(tool,environment){
const platform=toolsModelText(environment&&environment.platform)
if(tool.target==="windows")return toolsDefaultWindowsShell(environment&&environment.shells)
if(tool.shell_id)return tool.shell_id
return platform==="windows"?TOOLS_KALI_SHELL:"shell"
}
function toolsTabCompatible(tool,tab,environment){
if(!tab||tab.dead||tab.rawInput||tab.emulator)return false
const platform=toolsModelText(environment&&environment.platform)
const shellId=toolsModelText(tab.shellId)
if(tool.target==="windows")return platform!=="linux"&&TOOLS_WINDOWS_SHELLS.includes(shellId)
if(platform==="windows")return shellId===(toolsModelText(tool.shell_id).startsWith("wsl:")?toolsModelText(tool.shell_id):TOOLS_KALI_SHELL)
return toolsShellFamily(shellId)==="posix"&&!shellId.startsWith("profile:")&&!shellId.startsWith("cli:")
}
function toolsTerminalPlan(tool,tab,environment){
const fresh={destination:"new",shellId:toolsNewTabShell(tool,environment),sessionId:""}
if(!tool||tool.kind==="gui")return Object.assign(fresh,{destination:"none"})
if(!tab||tab.busy||tab.activeJob||!toolsTabCompatible(tool,tab,environment))return fresh
return {destination:"current",shellId:toolsModelText(tab.shellId),sessionId:toolsModelText(tab.sessionId)}
}
function toolsNormalizer(normalize){return typeof normalize==="function"?normalize:typeof shortcutNormalize==="function"?shortcutNormalize:(value)=>toolsModelText(value)||null}
function toolsExpandRange(part){
const match=/^(.*?)([A-Za-z0-9])\s+-\s+(.*?)([A-Za-z0-9])$/.exec(part)
if(!match||match[1]!==match[3])return [part]
const first=match[2].toUpperCase().charCodeAt(0),last=match[4].toUpperCase().charCodeAt(0)
const digits=/[0-9]/.test(match[2])&&/[0-9]/.test(match[4]),letters=/[A-Z]/i.test(match[2])&&/[A-Z]/i.test(match[4])
if((!digits&&!letters)||last<first||last-first>25)return [part]
const out=[]
for(let code=first;code<=last;code++)out.push(match[1]+String.fromCharCode(code))
return out
}
function toolsKeysCombos(keys,normalize){
const normal=toolsNormalizer(normalize)
const out=[]
toolsModelText(keys).split(/\s+or\s+/).forEach((choice)=>{
let prefix=""
choice.split(/\s+\/\s+/).map((part)=>part.trim()).filter(Boolean).forEach((part)=>{
const full=part.includes("+")&&part.length>1?part:prefix+part
const expanded=toolsExpandRange(full)
const last=expanded[expanded.length-1]
if(part.includes("+")&&part.length>1)prefix=last.slice(0,last.lastIndexOf("+",last.length-2)+1)
expanded.forEach((one)=>{const combo=normal(one);if(combo&&!out.includes(combo))out.push(combo)})
})
})
return out
}
function toolsAppCombos(sections,normalize){
const out=[]
;(Array.isArray(sections)?sections:[]).forEach((section)=>{
if(!section||section.scope==="Tools")return
;(section.items||[]).forEach((item)=>toolsKeysCombos(item.keys,normalize).forEach((combo)=>out.push({combo,scope:toolsModelText(section.scope),desc:toolsModelText(item.desc)})))
})
return out
}
function toolsTerminalShortcutRows(){
if(typeof TERM_SHORTCUT_ACTIONS==="undefined"||typeof termShortcutFor!=="function")return []
const shortcuts=typeof termSuggest!=="undefined"&&termSuggest?termSuggest.shortcuts||{}:{}
return TERM_SHORTCUT_ACTIONS.map((action)=>({combo:termShortcutFor(shortcuts,action.id),label:action.label})).filter((row)=>row.combo)
}
function toolsHotkeyContext(overrides){
const context=Object.assign({},overrides||{})
context.normalize=toolsNormalizer(context.normalize)
if(typeof context.reserved!=="function")context.reserved=typeof shortcutConflict==="function"?shortcutConflict:()=>""
if(!Array.isArray(context.tools))context.tools=typeof LoyaTools!=="undefined"&&LoyaTools&&typeof LoyaTools.list==="function"?LoyaTools.list():[]
if(!Array.isArray(context.terminal))context.terminal=toolsTerminalShortcutRows()
if(!Array.isArray(context.sections))context.sections=typeof shortcutSheetSections==="function"?shortcutSheetSections():[]
return context
}
function toolsModelShortDesc(text){
const value=toolsModelText(text)
return value.length>70?value.slice(0,67)+"...":value
}
function toolsHotkeyConflict(combo,toolId,context){
const raw=toolsModelText(combo).trim()
if(!raw)return {level:"",message:"",combo:""}
const options=toolsHotkeyContext(context)
const canonical=options.normalize(raw)
const error=(message)=>({level:"error",message,combo:canonical||raw})
if(!canonical)return error("Use Ctrl or Alt with a key, or F1 to F12.")
const reserved=options.reserved(canonical)
if(reserved)return error(reserved)
if(TOOLS_EXTRA_RESERVED.includes(canonical))return error(canonical+" is already used by the app.")
const terminal=options.terminal.find((row)=>options.normalize(row.combo)===canonical)
if(terminal)return error(canonical+" is a terminal shortcut: "+terminal.label+".")
const app=toolsAppCombos(options.sections,options.normalize).find((row)=>row.combo===canonical)
if(app)return error(canonical+" is already used by the app ("+app.scope+": "+toolsModelShortDesc(app.desc)+").")
const other=toolsModelText(toolId)
const owner=(options.tools||[]).find((tool)=>tool&&tool.id!==other&&tool.hotkey&&options.normalize(tool.hotkey)===canonical)
if(owner)return error("Already used by "+toolsModelText(owner.name||owner.alias)+".")
if(TOOLS_DESKTOP_KEYS.includes(canonical))return {level:"warn",message:"The Kali desktop (XFCE) uses "+canonical+" itself, so LOYA may never see it.",combo:canonical}
if(/^Ctrl\+Alt\+[A-Z0-9]$/.test(canonical))return {level:"warn",message:"On AltGr keyboard layouts this combo types a character.",combo:canonical}
if(/^Alt\+[A-Z]$/.test(canonical))return {level:"warn",message:"Pages may use Alt+letter for their own keys; Alt+Shift+letter is safer.",combo:canonical}
return {level:"",message:"",combo:canonical}
}
function toolsModelMatchesQuery(tool,words,categories){
if(!words.length)return true
const text=[tool.name,tool.alias,tool.binary,tool.description,toolsCategoryInfo(tool.category,categories).label].map(toolsModelLower).join(" ")
return words.every((word)=>text.includes(word))
}
function toolsFilterAndGroup(tools,filters,categories){
const options=Object.assign({query:"",kind:"all",installedOnly:false,favouritesOnly:false,category:"all",showHidden:false},filters||{})
const list=toolsCategoryList(categories)
const words=toolsModelLower(options.query).split(/\s+/).filter(Boolean)
const kept=(Array.isArray(tools)?tools:[]).filter((tool)=>tool&&(options.showHidden||!tool.hidden)&&(options.kind==="all"||!options.kind||tool.kind===options.kind)&&(!options.installedOnly||tool.installed===true)&&(!(options.favouritesOnly||options.favoritesOnly)||tool.favorite)&&toolsModelMatchesQuery(tool,words,list))
const counts={all:kept.length}
list.forEach((category)=>{counts[category.id]=0})
kept.forEach((tool)=>{const id=toolsCategoryInfo(tool.category,list).id;counts[id]=(counts[id]||0)+1})
const shown=kept.filter((tool)=>!options.category||options.category==="all"||toolsCategoryInfo(tool.category,list).id===options.category).sort(toolsCompareByName)
const groups=[]
const favourites=shown.filter((tool)=>tool.favorite)
if(favourites.length)groups.push(Object.assign({},TOOLS_FAVOURITES_GROUP,{tools:favourites}))
list.forEach((category)=>{
const members=shown.filter((tool)=>!tool.favorite&&toolsCategoryInfo(tool.category,list).id===category.id)
if(members.length)groups.push(Object.assign({},category,{tools:members}))
})
return {groups,counts,total:shown.length}
}
function toolsCardBadges(tool){
const out=[]
if(!tool)return out
if(tool.installed===false)out.push({kind:"missing",label:"Not installed",title:toolsModelText(tool.install_command)})
if(tool.needs_root)out.push({kind:"root",label:"needs root",title:tool.kind==="gui"?"Starts as root only after you confirm":"Runs with sudo"})
if(tool.kind!=="gui"&&tool.terminal_mode==="full")out.push({kind:"full",label:"full terminal",title:"Opens in full terminal mode for interactive programs"})
if(tool.modified)out.push({kind:"modified",label:"modified",title:"Changed from the built-in default"})
return out
}
function toolsErrorOf(error){
if(!error)return null
const message=typeof error==="string"?error:toolsModelText(error.message||error)
const at=message.indexOf("tool_error:")
if(at<0)return null
try{
const data=JSON.parse(message.slice(at+"tool_error:".length).trim())
if(!data||typeof data!=="object")return null
return {code:toolsModelText(data.code),message:toolsModelText(data.message),install_command:toolsModelText(data.install_command),staged:toolsModelText(data.staged),confirm:toolsModelText(data.confirm)}
}catch(_){return null}
}
if(typeof module!=="undefined"&&module.exports)module.exports={TOOLS_EXTRA_RESERVED,TOOLS_DESKTOP_KEYS,TOOLS_CATEGORIES,TOOLS_KALI_SHELL,toolsParseAtLine,toolsAtActive,toolsSuggestMatches,toolsShellFamily,toolsTabCompatible,toolsTerminalPlan,toolsKeysCombos,toolsAppCombos,toolsHotkeyContext,toolsHotkeyConflict,toolsFilterAndGroup,toolsCardBadges,toolsErrorOf,toolsCategoryInfo,toolsCategoryList,toolsCompareByName}
