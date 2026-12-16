const TOOLS_CATEGORY_FALLBACK=[["recon","Recon","crosshair"],["osint","OSINT","eye"],["web","Web","globe"],["passwords","Passwords","key"],["wireless","Wireless","wifi"],["exploitation","Exploitation","bug"],["sniffing","Sniffing","network"],["forensics","Forensics","search"],["reporting","Reporting","report"],["custom","My tools","wrench"],["other","Other","app-window"]]
const TOOLS_ICON_FALLBACK=["wrench","command-line","app-window","crosshair","globe","key","wifi","bug","network","search","report","shield","server","database","hash","lock","eye","target","scope","terminal-out"]
const TOOLS_READ_ONLY_TEXT="This tool library was saved by a newer LOYA NG. Update LOYA NG to change it."
const TOOLS_SKELETON_COUNT=6
const TOOLS_KALI_MISSING_TEXT="Kali tools need Kali Linux on WSL."
const toolsPageState={ready:false,loading:true,error:"",overview:null,tools:[],categories:[],icons:TOOLS_ICON_FALLBACK.slice(),settings:{hotkeys_enabled:true,confirm_mode:"risky",show_hidden:false},environment:null,readOnly:false,query:"",kind:"",installedOnly:false,favoritesOnly:false,category:"",selectedId:"",subscribed:false}
function toolsEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function toolsIconName(value,fallback){const name=String(value||"");return /^[a-z0-9-]+$/.test(name)?name:(fallback||"wrench")}
function toolsPlural(count,word,plural){return count+" "+(count===1?word:(plural||word+"s"))}
function toolsApi(){return typeof LoyaTools!=="undefined"&&LoyaTools?LoyaTools:null}
function toolsSay(message,type){if(typeof showToast==="function")showToast(message,type)}
function toolsNormalizeCategories(raw){
const list=Array.isArray(raw)&&raw.length?raw:TOOLS_CATEGORY_FALLBACK
return list.map((entry)=>Array.isArray(entry)?{id:String(entry[0]||""),label:String(entry[1]||entry[0]||""),icon:toolsIconName(entry[2],"wrench")}:{id:String(entry&&entry.id||""),label:String(entry&&(entry.label||entry.id)||""),icon:toolsIconName(entry&&entry.icon,"wrench")}).filter((entry)=>entry.id)
}
function toolsCategoryOf(tool,categories){const id=String(tool&&tool.category||"");return categories.some((category)=>category.id===id)?id:"other"}
function toolsCategoryLabel(id,categories){const found=categories.find((category)=>category.id===id);return found?found.label:"Other"}
function toolsCategoryIcon(id,categories){const found=categories.find((category)=>category.id===id);return found?found.icon:"app-window"}
function toolsSearchText(tool,categories){return [tool.name,tool.alias,"@"+(tool.alias||""),tool.binary,tool.description,toolsCategoryLabel(toolsCategoryOf(tool,categories),categories)].join(" ").toLowerCase()}
function toolsMatchesQuery(tool,query,categories){
const words=String(query||"").toLowerCase().split(/\s+/).filter(Boolean)
if(!words.length)return true
const text=toolsSearchText(tool,categories)
return words.every((word)=>text.includes(word))
}
function toolsSortTools(list){return list.slice().sort((first,second)=>(second.favorite?1:0)-(first.favorite?1:0)||String(first.name||"").toLowerCase().localeCompare(String(second.name||"").toLowerCase()))}
function toolsVisibleTools(tools,settings){return (tools||[]).filter((tool)=>tool&&(!tool.hidden||!!(settings&&settings.show_hidden)))}
function toolsFilterTools(tools,filters,categories,ignoreCategory){
return tools.filter((tool)=>(!filters.kind||tool.kind===filters.kind)&&(!filters.installedOnly||tool.installed===true)&&(!filters.favoritesOnly||!!tool.favorite)&&(ignoreCategory||!filters.category||toolsCategoryOf(tool,categories)===filters.category)&&toolsMatchesQuery(tool,filters.query,categories))
}
function toolsPageGroups(tools,filters,categories){
const shown=toolsFilterTools(tools,filters,categories,false)
const groups=[]
const favorites=shown.filter((tool)=>tool.favorite)
if(favorites.length)groups.push({id:"favorites",label:"Favourites",icon:"star",tools:toolsSortTools(favorites)})
categories.forEach((category)=>{
const list=shown.filter((tool)=>!tool.favorite&&toolsCategoryOf(tool,categories)===category.id)
if(list.length)groups.push({id:category.id,label:category.label,icon:category.icon,tools:toolsSortTools(list)})
})
return groups
}
function toolsCategoryCounts(tools,filters,categories){
const shown=toolsFilterTools(tools,filters,categories,true)
const counts={all:shown.length}
categories.forEach((category)=>{counts[category.id]=shown.filter((tool)=>toolsCategoryOf(tool,categories)===category.id).length})
return counts
}
function toolsCountsLabel(tools){
const list=tools.filter((tool)=>!tool.hidden)
const parts=[toolsPlural(list.length,"tool")]
const installed=list.filter((tool)=>tool.installed===true).length
if(list.some((tool)=>tool.installed===true||tool.installed===false))parts.push(installed+" installed")
const hotkeys=list.filter((tool)=>tool.hotkey).length
parts.push(toolsPlural(hotkeys,"hot key"))
const hidden=tools.length-list.length
if(hidden)parts.push(hidden+" hidden")
return parts.join(", ")
}
function toolsEnvChips(environment){
if(!environment)return []
const chips=[],kali=environment.kali||{},linux=environment.platform==="linux"
if(linux)chips.push({tone:kali.available===false?"bad":"ok",label:"Kali tools on this machine",title:kali.reason||"CLI tools open in your login shell."})
else if(kali.available)chips.push({tone:"ok",label:"Kali Linux (WSL) ready",title:kali.setup_finished===false?"The LOYA setup of Kali is not finished. Tools still run.":"Kali tools run in the kali-linux WSL distro."})
else{chips.push({tone:"bad",label:"Kali Linux (WSL) missing",title:kali.reason||"Kali tools need Kali Linux on WSL."});return chips}
if(kali.gui===true)chips.push({tone:"ok",label:"GUI apps ready",title:linux?"GUI apps open on your desktop.":"GUI apps open through WSLg."})
else if(kali.gui===false)chips.push({tone:"warn",label:linux?"GUI apps: no display":"GUI apps: need WSLg",title:kali.gui_reason||""})
else chips.push({tone:"",label:"GUI apps: not checked",title:"Checked on the first GUI launch or by Detect installed tools."})
return chips
}
function toolsBanners(state){
const list=[]
if(state.readOnly)list.push({tone:"info",text:TOOLS_READ_ONLY_TEXT,detail:"",action:"",actionLabel:""})
const environment=state.environment
if(environment&&environment.platform!=="linux"&&environment.kali&&environment.kali.available===false)list.push({tone:"warn",text:TOOLS_KALI_MISSING_TEXT,detail:String(environment.kali.reason||"").replace(TOOLS_KALI_MISSING_TEXT,"").trim(),action:"kali-settings",actionLabel:"Open Kali Linux on WSL settings"})
if(state.error)list.push({tone:"warn",text:"Could not load the tool library.",detail:state.error,action:"retry",actionLabel:"Try again"})
return list
}
function toolsEmptyState(state,visible,shownCount){
if(shownCount||state.loading)return null
if(!visible.length)return {title:"Your tool list is empty.",text:"Add your own tool, or bring back the built-in Kali tools.",actions:[{id:"add",label:"Add tool",icon:"add",primary:true,disabled:state.readOnly},{id:"show-hidden",label:"Show hidden built-ins",icon:"eye"}]}
if(state.favoritesOnly&&!visible.some((tool)=>tool.favorite))return {title:"No favourites yet. Star a tool to keep it at the top.",text:"",actions:[{id:"clear",label:"Show all tools",icon:"list"}]}
const query=String(state.query||"").trim()
return {title:query?"No tool matches \""+query+"\".":"No tool matches these filters.",text:"",actions:[{id:"clear",label:"Clear filters",icon:"close"}]}
}
function toolsKaliMissing(environment){return !!(environment&&environment.kali&&environment.kali.available===false)}
function toolsPageBadges(tool,environment){
const badges=[]
if(tool.hidden)badges.push({tone:"",label:"Hidden",title:"Hidden built-in tool"})
if(tool.installed===false)badges.push({tone:"missing",label:"Not installed",title:tool.install_command?"Install it with: "+tool.install_command:"Not found by the last Detect."})
else if(tool.available===false&&!(tool.target!=="windows"&&toolsKaliMissing(environment)))badges.push({tone:"missing",label:"Unavailable",title:tool.unavailable_reason||""})
if(tool.needs_root)badges.push({tone:"root",label:"needs root",title:tool.kind==="gui"?(tool.target==="windows"?"LOYA does not start Windows programs as administrator.":"Starts as root only after you confirm."):"The command starts with sudo."})
if(tool.kind!=="gui"&&tool.terminal_mode==="full")badges.push({tone:"full",label:"full terminal",title:"Opens in full terminal mode for interactive programs."})
const osint=typeof LoyaToolsOsint!=="undefined"&&LoyaToolsOsint?LoyaToolsOsint.badge(tool):null
if(osint)badges.push(osint)
if(tool.target==="windows")badges.push({tone:"",label:"Windows",title:"A Windows program"})
if(tool.modified)badges.push({tone:"modified",label:"edited",title:"Built-in tool with your changes"})
return badges
}
function toolsCardSpoken(tool,state){
const parts=[String(tool.name||""),tool.kind==="gui"?"GUI app":"CLI tool","@"+String(tool.alias||"")]
if(tool.favorite)parts.push("favourite")
if(tool.hotkey)parts.push("hot key "+tool.hotkey)
toolsPageBadges(tool,state.environment).forEach((badge)=>parts.push(badge.label))
return parts.filter(Boolean).join(", ")
}
function toolsCardHtml(tool,state){
const categories=state.categories
const icon=toolsIconName(tool.icon,toolsCategoryIcon(toolsCategoryOf(tool,categories),categories))
const gui=tool.kind==="gui"
const classes=["tl-card"]
if(tool.installed===false)classes.push("is-missing")
if(tool.available===false)classes.push("is-unavailable")
if(tool.hidden)classes.push("is-hidden")
if(state.selectedId===tool.id)classes.push("is-selected")
const readOnlyTitle=state.readOnly?' title="'+toolsEscape(TOOLS_READ_ONLY_TEXT)+'"':""
const badges=toolsPageBadges(tool,state.environment).map((badge)=>'<span class="tl-badge'+(badge.tone?" is-"+badge.tone:"")+'"'+(badge.title?' title="'+toolsEscape(badge.title)+'"':"")+'>'+toolsEscape(badge.label)+'</span>').join("")
const launchTitle=tool.available===false?tool.unavailable_reason||"Not available here, click to see why":"Launch "+(tool.name||"")
const name=toolsEscape(tool.name||"")
return '<article class="'+classes.join(" ")+'" tabindex="0" data-tool-id="'+toolsEscape(tool.id)+'" aria-label="'+toolsEscape(toolsCardSpoken(tool,state))+'" aria-describedby="toolsCardHelp" data-fx="tilt glow"'+(tool.hotkey?' aria-keyshortcuts="'+toolsEscape(tool.hotkey)+'"':"")+'>'
+'<div class="tl-card-head"><i class="icon icon-'+icon+' tl-card-icon" aria-hidden="true"></i><span class="tl-card-name" title="'+toolsEscape(tool.name)+'">'+toolsEscape(tool.name)+'</span>'
+'<button type="button" class="tl-fav'+(tool.favorite?" is-on":"")+'" data-tool-action="favorite" aria-pressed="'+(tool.favorite?"true":"false")+'" aria-label="Favourite '+name+'"'+(state.readOnly?" disabled"+readOnlyTitle:' title="'+(tool.favorite?"Remove from favourites":"Add to favourites")+'"')+'><i class="icon icon-'+(tool.favorite?"star-filled":"star")+'" aria-hidden="true"></i></button>'
+'<span class="tl-kind '+(gui?"is-gui":"is-cli")+'">'+(gui?"GUI":"CLI")+'</span></div>'
+'<div class="tl-card-meta"><span class="tl-card-alias" title="Type @'+toolsEscape(tool.alias)+' in the terminal">@'+toolsEscape(tool.alias)+'</span>'+(tool.hotkey?'<kbd class="tl-hotkey" title="Hot key">'+toolsEscape(tool.hotkey)+'</kbd>':"")+badges+toolsCastChip(tool)+'</div>'
+'<p class="tl-card-desc">'+toolsEscape(tool.description||tool.binary||"")+'</p>'
+'<div class="tl-card-foot"><button type="button" class="tl-launch" data-fx="ripple" data-tool-action="launch" title="'+toolsEscape(launchTitle)+'" aria-label="Launch '+name+'"><i class="icon icon-play" aria-hidden="true"></i><span>Launch</span></button>'
+'<span class="tl-card-tools"><button type="button" class="tl-btn-icon tl-card-edit" data-tool-action="edit" aria-label="Edit '+name+'"'+(state.readOnly?" disabled"+readOnlyTitle:' title="Edit (F2)"')+'><i class="icon icon-edit" aria-hidden="true"></i></button>'
+'<button type="button" class="tl-btn-icon tl-card-more" data-tool-action="more" aria-haspopup="menu" aria-label="More actions for '+name+'" title="More actions"><i class="icon icon-dots-vertical" aria-hidden="true"></i></button></span></div>'
+'</article>'
}
function toolsSkeletonHtml(){
let html='<div class="tl-group"><div class="tl-grid">'
for(let index=0;index<TOOLS_SKELETON_COUNT;index++)html+='<div class="tl-card is-loading" aria-hidden="true"><div class="tl-card-head"><span class="tl-skel tl-skel-icon"></span><span class="tl-skel tl-skel-name"></span></div><span class="tl-skel tl-skel-line"></span><span class="tl-skel tl-skel-short"></span></div>'
return html+'</div></div>'
}
function toolsEmptyHtml(empty){
return '<div class="tl-empty"><i class="icon icon-wrench"></i><p class="tl-empty-title">'+toolsEscape(empty.title)+'</p>'+(empty.text?'<p class="tl-empty-text">'+toolsEscape(empty.text)+'</p>':"")+'<div class="tl-empty-actions">'+empty.actions.map((action)=>'<button type="button" class="tl-btn'+(action.primary?" tl-btn-primary":"")+'" data-tl-action="'+toolsEscape(action.id)+'"'+(action.disabled?' disabled title="'+toolsEscape(TOOLS_READ_ONLY_TEXT)+'"':"")+'>'+(action.icon?'<i class="icon icon-'+toolsIconName(action.icon)+'"></i>':"")+'<span>'+toolsEscape(action.label)+'</span></button>').join("")+'</div></div>'
}
function toolsListHtml(state){
if(state.loading&&!state.tools.length)return toolsSkeletonHtml()
const visible=toolsVisibleTools(state.tools,state.settings)
const groups=toolsPageGroups(visible,state,state.categories)
const shownCount=groups.reduce((sum,group)=>sum+group.tools.length,0)
const empty=toolsEmptyState(state,visible,shownCount)
if(empty)return toolsEmptyHtml(empty)
return groups.map((group)=>'<section class="tl-group" data-group="'+toolsEscape(group.id)+'"><h3 class="tl-group-title"><i class="icon icon-'+toolsIconName(group.icon)+'"></i><span>'+toolsEscape(group.label)+'</span><span class="tl-group-count">'+group.tools.length+'</span></h3><div class="tl-grid">'+group.tools.map((tool)=>toolsCardHtml(tool,state)).join("")+'</div></section>').join("")
}
function toolsCatsHtml(state){
const visible=toolsVisibleTools(state.tools,state.settings)
const counts=toolsCategoryCounts(visible,state,state.categories)
const chip=(id,label,count)=>'<button type="button" class="tl-cat'+(state.category===id?" is-active":"")+'" data-category="'+toolsEscape(id)+'" aria-pressed="'+(state.category===id?"true":"false")+'" aria-label="'+toolsEscape(label+", "+toolsPlural(count,"tool"))+'"><span>'+toolsEscape(label)+'</span><span class="tl-cat-count">'+count+'</span></button>'
return chip("","All",counts.all)+state.categories.filter((category)=>counts[category.id]||state.category===category.id).map((category)=>chip(category.id,category.label,counts[category.id]||0)).join("")
}
function toolsEnvHtml(environment){return toolsEnvChips(environment).map((chip)=>'<span class="tl-env-chip'+(chip.tone?" is-"+chip.tone:"")+'" title="'+toolsEscape(chip.title)+'"><span class="tl-env-dot"></span><span>'+toolsEscape(chip.label)+'</span></span>').join("")}
function toolsBannersHtml(state){return toolsBanners(state).map((banner)=>'<div class="tl-banner is-'+banner.tone+'" role="status"><i class="icon icon-'+(banner.tone==="info"?"info":"warning")+'"></i><div class="tl-banner-text"><strong>'+toolsEscape(banner.text)+'</strong>'+(banner.detail?'<span>'+toolsEscape(banner.detail)+'</span>':"")+'</div>'+(banner.action?'<button type="button" class="tl-btn" data-tl-action="'+toolsEscape(banner.action)+'">'+toolsEscape(banner.actionLabel)+'</button>':"")+'</div>').join("")}
function toolsShownCount(state){
const visible=toolsVisibleTools(state.tools,state.settings)
return toolsPageGroups(visible,state,state.categories).reduce((sum,group)=>sum+group.tools.length,0)
}
function toolsLiveText(state){
if(state.loading&&!state.tools.length)return "Loading tools"
const shown=toolsShownCount(state)
const total=toolsVisibleTools(state.tools,state.settings).length
return shown===total?toolsPlural(shown,"tool")+" shown":toolsPlural(shown,"tool")+" of "+total+" shown"
}
const TOOLS_CARD_KEYS=["ArrowRight","ArrowLeft","ArrowDown","ArrowUp","Home","End"]
function toolsGridMove(sizes,columns,group,index,key){
const count=sizes.length
if(!count||group<0||group>=count)return null
const width=(at)=>Math.max(1,Number(columns[at])||1)
const lastGroup=count-1
if(key==="Home")return {group:0,index:0}
if(key==="End")return {group:lastGroup,index:sizes[lastGroup]-1}
if(key==="ArrowRight"){if(index+1<sizes[group])return {group,index:index+1};return group<lastGroup?{group:group+1,index:0}:{group,index}}
if(key==="ArrowLeft"){if(index>0)return {group,index:index-1};return group>0?{group:group-1,index:sizes[group-1]-1}:{group,index}}
const cols=width(group),column=index%cols
if(key==="ArrowDown"){
if(index+cols<sizes[group])return {group,index:index+cols}
if(Math.floor(index/cols)<Math.floor((sizes[group]-1)/cols))return {group,index:sizes[group]-1}
return group<lastGroup?{group:group+1,index:Math.min(column,sizes[group+1]-1)}:{group,index}
}
if(key==="ArrowUp"){
if(index-cols>=0)return {group,index:index-cols}
if(group===0)return {group,index}
const before=width(group-1),rowStart=Math.floor((sizes[group-1]-1)/before)*before
return {group:group-1,index:Math.min(rowStart+column,sizes[group-1]-1)}
}
return null
}
function toolsGridColumns(card){
const grid=card&&card.parentElement
if(!grid)return 1
const cards=Array.from(grid.children)
const top=cards.length?cards[0].offsetTop:0
return Math.max(1,cards.filter((element)=>element.offsetTop===top).length)
}
function toolsFocusCard(toolId){
const root=toolsPageRoot()
if(!root)return false
const card=toolId?root.querySelector('.tl-card[data-tool-id="'+(typeof CSS!=="undefined"&&CSS.escape?CSS.escape(toolId):toolId)+'"]'):null
const target=card||document.getElementById("toolsAddBtn")
if(!target)return false
try{target.focus();return true}catch(_){return false}
}
function toolsReturnFocus(toolId){
setTimeout(()=>{
const active=document.activeElement
if(active&&active!==document.body&&document.contains(active))return
if(document.querySelector(".pf-card-layer"))return
toolsFocusCard(toolId)
},0)
}
function toolsPageRoot(){return typeof document!=="undefined"&&document.getElementById?document.getElementById("toolsPage"):null}
function toolsPageRender(){
const root=toolsPageRoot()
if(!root)return
const state=toolsPageState
const active=document.activeElement
const focusId=active&&active.closest&&active.closest(".tl-card")?active.closest(".tl-card").dataset.toolId:""
const focusAction=active&&active.dataset?active.dataset.toolAction||"":""
document.getElementById("toolsCounts").textContent=state.loading&&!state.tools.length?"Loading tools...":toolsCountsLabel(state.tools)
document.getElementById("toolsEnv").innerHTML=toolsEnvHtml(state.environment)
document.getElementById("toolsBanners").innerHTML=toolsBannersHtml(state)
document.getElementById("toolsCats").innerHTML=toolsCatsHtml(state)
const list=document.getElementById("toolsList")
list.innerHTML=toolsListHtml(state)
list.setAttribute("aria-busy",state.loading&&!state.tools.length?"true":"false")
const live=document.getElementById("toolsLiveStatus")
if(live){const spoken=toolsLiveText(state);if(live.textContent!==spoken)live.textContent=spoken}
document.getElementById("toolsSearchClear").classList.toggle("hidden",!state.query)
const addButton=document.getElementById("toolsAddBtn")
addButton.disabled=state.readOnly
addButton.title=state.readOnly?TOOLS_READ_ONLY_TEXT:"Add your own tool"
if(focusId){
const card=root.querySelector('.tl-card[data-tool-id="'+(typeof CSS!=="undefined"&&CSS.escape?CSS.escape(focusId):focusId)+'"]')
const target=card&&focusAction?card.querySelector('[data-tool-action="'+focusAction+'"]')||card:card
if(target)try{target.focus()}catch(_){}
}
}
function toolsPageApply(overview){
const state=toolsPageState
state.loading=false
if(!overview||typeof overview!=="object")return state
state.overview=overview
state.error=""
state.tools=Array.isArray(overview.tools)?overview.tools:[]
state.categories=toolsNormalizeCategories(overview.categories)
state.icons=Array.isArray(overview.icons)&&overview.icons.length?overview.icons.map((icon)=>toolsIconName(icon)):TOOLS_ICON_FALLBACK.slice()
state.settings=Object.assign({hotkeys_enabled:true,confirm_mode:"risky",show_hidden:false},overview.settings||{})
if(overview.environment)state.environment=overview.environment
state.readOnly=!!overview.read_only
toolsPageRender()
return state
}
function toolsPageLoad(force){
const api=toolsApi()
if(api&&typeof api.load==="function")return Promise.resolve(api.load(!!force))
return bridgeCall("tools.overview")
}
function toolsPageRefresh(force){
toolsPageState.loading=true
if(!toolsPageState.tools.length)toolsPageRender()
return toolsPageLoad(force!==false).then(toolsPageApply).catch((error)=>{toolsPageState.loading=false;toolsPageState.error=toolsErrorText(error,"The bridge did not answer.");toolsPageRender();return toolsPageState})
}
function toolsAfterWrite(){return toolsPageRefresh(true)}
function toolsErrorText(error,fallback){
const message=error&&typeof error==="object"&&error.message!==undefined?String(error.message):String(error===undefined||error===null?"":error)
const toolAt=message.indexOf("tool_error:")
if(toolAt>=0){try{const parsed=JSON.parse(message.slice(toolAt+11).trim());if(parsed&&parsed.message)return String(parsed.message)}catch(_){}}
const errorsAt=message.indexOf("errors:")
if(errorsAt>=0){try{const list=JSON.parse(message.slice(errorsAt+7).trim());if(Array.isArray(list)&&list.length)return list.map((entry)=>String(entry&&entry.message||entry)).join(" ")}catch(_){}}
const conflictAt=message.indexOf("conflict:")
if(conflictAt>=0)return message.slice(conflictAt+9).trim()||fallback
return message.replace(/^Error:\s*/,"")||fallback||""
}
function toolsFindTool(toolId){return toolsPageState.tools.find((tool)=>tool.id===toolId)||null}
function toolsShowError(error,tool){
const api=toolsApi()
if(api&&typeof api.showError==="function"){api.showError(error,tool);return}
toolsSay(toolsErrorText(error,"Could not do that."),"error")
}
function toolsPageLaunch(tool,via){
const api=toolsApi()
if(!tool)return Promise.resolve(null)
toolsPageState.selectedId=tool.id
if(!api||typeof api.launch!=="function"){toolsSay("Tool launching is not ready yet.","error");return Promise.resolve(null)}
return Promise.resolve().then(()=>api.launch(tool,{via:via||"card",arguments:null,tab:null})).catch((error)=>{toolsShowError(error,tool);return null})
}
function toolsWrite(method,args,doneMessage){
if(toolsPageState.readOnly&&method!=="tools.export_file"){toolsSay(TOOLS_READ_ONLY_TEXT,"error");return Promise.resolve(null)}
return bridgeCall(method,args||[]).then((result)=>{if(doneMessage)toolsSay(doneMessage,"success");return toolsAfterWrite().then(()=>result)}).catch((error)=>{toolsSay(toolsErrorText(error,"Could not save the change."),"error");return null})
}
function toolsToggleFavorite(tool){
if(!tool)return Promise.resolve(null)
return toolsWrite("tools.set_favorite",[tool.id,!tool.favorite],"")
}
function toolsDuplicate(tool){return toolsWrite("tools.duplicate",[tool.id],"Copy of "+tool.name+" added")}
function toolsResetBuiltin(tool){
const ask=typeof appConfirm==="function"?appConfirm("Reset "+tool.name+" to the built-in default? Your favourite and hot key stay.",{okLabel:"Reset"}):Promise.resolve(true)
return ask.then((yes)=>yes?toolsWrite("tools.reset_builtin",[tool.id],tool.name+" is back to the default"):null)
}
function toolsSetHidden(tool,hidden){return toolsWrite("tools.set_hidden",[tool.id,!!hidden],hidden?tool.name+" is hidden. Show hidden built-ins brings it back.":tool.name+" is shown again")}
function toolsDelete(tool){
const ask=typeof appConfirm==="function"?appConfirm("Delete "+tool.name+"? It goes to the Recycle Bin.",{okLabel:"Delete",danger:true}):Promise.resolve(true)
return ask.then((yes)=>{
if(!yes)return null
return toolsWrite("tools.delete",[tool.id],"").then((result)=>{if(result)toolsSay(result.recycled?tool.name+" moved to the Recycle Bin":tool.name+" deleted","success");return result})
})
}
function toolsSetShowHidden(show){return toolsWrite("tools.set_settings",[{show_hidden:!!show}],"")}
function toolsIntegrationActions(tool){
const api=toolsApi()
if(!api||typeof api.integrations!=="function")return []
let registered=[]
try{registered=api.integrations()||[]}catch(_){return []}
const specs=Array.isArray(registered)?registered:Object.keys(registered).map((key)=>Object.assign({key},registered[key]))
const actions=[]
specs.forEach((spec)=>{
const source=spec&&(typeof spec.cardActions==="function"?spec:spec.spec)
if(!source||typeof source.cardActions!=="function")return
try{(source.cardActions(tool)||[]).forEach((action)=>{if(action&&action.label&&typeof action.run==="function")actions.push({id:"integration:"+(action.id||action.label),label:String(action.label),icon:toolsIconName(action.icon,"plug"),run:action.run})})}catch(_){}
})
return actions
}
function toolsBuilderFor(tool){return typeof LoyaCommandBuilder!=="undefined"&&LoyaCommandBuilder&&typeof LoyaCommandBuilder.toolFor==="function"?LoyaCommandBuilder.toolFor(tool):""}
function toolsCastChip(tool){return typeof LoyaToolsCast!=="undefined"&&LoyaToolsCast?LoyaToolsCast.chipHtml(tool):""}
function toolsCastMenuItems(tool){return typeof LoyaToolsCast!=="undefined"&&LoyaToolsCast?LoyaToolsCast.menuItems(tool):[]}
function toolsCardMenuItems(tool,state){
const items=[{id:"launch",label:"Launch",icon:"play"}]
if(tool.kind!=="gui"){items.push({id:"new-tab",label:"Open in a new terminal",icon:"command-line"});items.push({id:"stage",label:"Type in terminal without running",icon:"terminal-out"})}
items.push({id:"copy",label:"Copy command",icon:"copy"})
if(toolsBuilderFor(tool))items.push({id:"build",label:"Build command",icon:"command-line"})
toolsCastMenuItems(tool).forEach((item)=>items.push(item))
items.push({sep:true})
items.push({id:"edit",label:"Edit",icon:"edit",disabled:state.readOnly})
items.push({id:"hotkey",label:tool.hotkey?"Change hot key":"Set hot key",icon:"keyboard",disabled:state.readOnly})
items.push({id:"favorite",label:tool.favorite?"Remove from favourites":"Add to favourites",icon:tool.favorite?"star-filled":"star",disabled:state.readOnly})
items.push({id:"duplicate",label:"Duplicate",icon:"add",disabled:state.readOnly})
if(tool.builtin&&tool.modified)items.push({id:"reset",label:"Reset to default",icon:"restore",disabled:state.readOnly})
if(tool.builtin)items.push(tool.hidden?{id:"unhide",label:"Show again",icon:"eye",disabled:state.readOnly}:{id:"hide",label:"Hide",icon:"eye-off",disabled:state.readOnly})
else items.push({id:"delete",label:"Delete",icon:"trash",danger:true,disabled:state.readOnly})
const extra=toolsIntegrationActions(tool)
if(extra.length){items.push({sep:true});extra.forEach((action)=>items.push(action))}
return items
}
function toolsPageAct(actionId,tool){
const api=toolsApi()
if(!tool)return Promise.resolve(null)
toolsPageState.selectedId=tool.id
const viaApi=(name)=>{if(!api||typeof api[name]!=="function"){toolsSay("Tool launching is not ready yet.","error");return Promise.resolve(null)}return Promise.resolve().then(()=>api[name](tool)).catch((error)=>{toolsShowError(error,tool);return null})}
if(actionId==="launch")return toolsPageLaunch(tool,"card")
if(actionId==="new-tab")return viaApi("runInNewTab")
if(actionId==="stage")return viaApi("stage")
if(actionId==="copy")return viaApi("copyCommand")
if(actionId==="build"){const builderTool=toolsBuilderFor(tool);if(builderTool)LoyaCommandBuilder.open(builderTool);return Promise.resolve(null)}
if(actionId==="cast"){if(typeof LoyaToolsCast!=="undefined")LoyaToolsCast.openMenu(tool);return Promise.resolve(null)}
if(actionId==="edit"){if(typeof toolsOpenEditor==="function")toolsOpenEditor(tool.id,null);return Promise.resolve(null)}
if(actionId==="hotkey"){if(typeof toolsOpenHotkeyCard==="function")toolsOpenHotkeyCard(tool);return Promise.resolve(null)}
if(actionId==="favorite")return toolsToggleFavorite(tool)
if(actionId==="duplicate")return toolsDuplicate(tool)
if(actionId==="reset")return toolsResetBuiltin(tool)
if(actionId==="hide")return toolsSetHidden(tool,true)
if(actionId==="unhide")return toolsSetHidden(tool,false)
if(actionId==="delete")return toolsDelete(tool)
return Promise.resolve(null)
}
function toolsOpenCardMenu(tool,anchor){
const rect=anchor.getBoundingClientRect()
const items=toolsCardMenuItems(tool,toolsPageState).map((item)=>item.sep?{sep:true}:{label:item.label,icon:item.icon,danger:!!item.danger,disabled:!!item.disabled,fn:()=>item.run?Promise.resolve().then(()=>item.run(tool)).catch((error)=>toolsShowError(error,tool)):toolsPageAct(item.id,tool)})
openContextMenu(items,rect.right-210,rect.bottom+4)
}
function toolsOpenMoreMenu(anchor){
const state=toolsPageState,rect=anchor.getBoundingClientRect()
const readOnly=state.readOnly
openContextMenu([
{label:"Import tools...",icon:"download",disabled:readOnly,fn:()=>{if(typeof toolsOpenImport==="function")toolsOpenImport()}},
{label:"Export tools...",icon:"upload",fn:toolsExportLibrary},
{sep:true},
{label:state.settings.show_hidden?"Hide hidden built-ins":"Show hidden built-ins",icon:state.settings.show_hidden?"eye-off":"eye",disabled:readOnly,fn:()=>toolsSetShowHidden(!state.settings.show_hidden)},
{label:"OSINT API keys...",icon:"key",disabled:typeof LoyaToolsOsint==="undefined",fn:()=>LoyaToolsOsint.openKeys(null)},
{label:"What OSINT tools contact...",icon:"shield",disabled:typeof LoyaToolsOsint==="undefined",fn:()=>LoyaToolsOsint.openPrivacy()},
{label:"Settings",icon:"settings",fn:()=>{if(typeof toolsOpenSettings==="function")toolsOpenSettings(anchor)}}
],rect.right-210,rect.bottom+4)
}
function toolsExportLibrary(){
return bridgeCall("tools.export_file").then((result)=>{
if(!result||result.cancelled)return null
toolsSay("Exported "+toolsPlural(Number(result.count)||0,"tool")+(result.path?" to "+result.path:""),"success")
return result
}).catch((error)=>{toolsSay(toolsErrorText(error,"Could not export the tools."),"error");return null})
}
function toolsOpenKaliSettings(){
if(typeof goToPage!=="function")return Promise.resolve()
return Promise.resolve(goToPage("settings")).then(()=>{
if(typeof setSwitchTab==="function")setSwitchTab("extensions")
setTimeout(()=>{const box=document.getElementById("tshKaliBox");if(box&&box.scrollIntoView)box.scrollIntoView({block:"start",behavior:"smooth"})},150)
})
}
function toolsClearFilters(){
const state=toolsPageState
state.query="";state.kind="";state.installedOnly=false;state.favoritesOnly=false;state.category=""
document.getElementById("toolsSearch").value=""
document.getElementById("toolsKindFilter").value=""
document.getElementById("toolsInstalledOnly").checked=false
document.getElementById("toolsFavoritesOnly").checked=false
toolsPageRender()
}
function toolsPageCommand(actionId){
if(actionId==="add"){if(typeof toolsOpenEditor==="function")toolsOpenEditor(null,null);return}
if(actionId==="show-hidden"){toolsSetShowHidden(true);return}
if(actionId==="clear"){toolsClearFilters();return}
if(actionId==="kali-settings"){toolsOpenKaliSettings();return}
if(actionId==="retry")toolsPageRefresh(true)
}
function toolsOnListClick(event){
const command=event.target.closest("[data-tl-action]")
if(command){toolsPageCommand(command.dataset.tlAction);return}
const card=event.target.closest(".tl-card[data-tool-id]")
if(!card)return
const tool=toolsFindTool(card.dataset.toolId)
if(!tool)return
const button=event.target.closest("[data-tool-action]")
toolsPageState.selectedId=tool.id
toolsPageRoot().querySelectorAll(".tl-card.is-selected").forEach((element)=>element.classList.remove("is-selected"))
card.classList.add("is-selected")
if(!button||button.disabled)return
if(button.dataset.toolAction==="more"){toolsOpenCardMenu(tool,button);return}
toolsPageAct(button.dataset.toolAction,tool)
}
function toolsOnListDoubleClick(event){
if(event.target.closest("button"))return
const card=event.target.closest(".tl-card[data-tool-id]")
if(card&&!toolsPageState.readOnly)toolsPageAct("edit",toolsFindTool(card.dataset.toolId))
}
function toolsOnListKeydown(event){
const card=event.target.closest?event.target.closest(".tl-card[data-tool-id]"):null
if(!card||event.target!==card||event.altKey||event.ctrlKey||event.metaKey)return
const tool=toolsFindTool(card.dataset.toolId)
if(!tool)return
if(TOOLS_CARD_KEYS.indexOf(event.key)>=0&&!event.shiftKey){
const grids=Array.from(toolsPageRoot().querySelectorAll(".tl-grid")).map((grid)=>Array.from(grid.querySelectorAll(".tl-card[data-tool-id]"))).filter((cards)=>cards.length)
const group=grids.findIndex((cards)=>cards.indexOf(card)>=0)
if(group<0)return
const move=toolsGridMove(grids.map((cards)=>cards.length),grids.map((cards)=>toolsGridColumns(cards[0])),group,grids[group].indexOf(card),event.key)
event.preventDefault()
const next=move?grids[move.group][move.index]:null
if(next&&next!==card){next.focus();if(next.scrollIntoView)next.scrollIntoView({block:"nearest"})}
return
}
if(event.key==="Enter"){event.preventDefault();toolsPageAct("launch",tool);return}
if(event.key==="F2"){event.preventDefault();if(!toolsPageState.readOnly)toolsPageAct("edit",tool);return}
if(event.key===" "){event.preventDefault();if(!toolsPageState.readOnly)toolsToggleFavorite(tool);return}
if(event.key==="ContextMenu"){event.preventDefault();toolsOpenCardMenu(tool,card.querySelector(".tl-card-more")||card)}
}
function toolsBindPage(root){
const search=document.getElementById("toolsSearch")
search.addEventListener("input",()=>{toolsPageState.query=search.value;toolsPageRender()})
search.addEventListener("keydown",(event)=>{if(event.key==="Escape"&&search.value){event.preventDefault();event.stopPropagation();search.value="";toolsPageState.query="";toolsPageRender()}})
document.getElementById("toolsSearchClear").addEventListener("click",()=>{search.value="";toolsPageState.query="";toolsPageRender();search.focus()})
document.getElementById("toolsKindFilter").addEventListener("change",(event)=>{toolsPageState.kind=event.target.value;toolsPageRender()})
document.getElementById("toolsInstalledOnly").addEventListener("change",(event)=>{toolsPageState.installedOnly=event.target.checked;toolsPageRender()})
document.getElementById("toolsFavoritesOnly").addEventListener("change",(event)=>{toolsPageState.favoritesOnly=event.target.checked;toolsPageRender()})
document.getElementById("toolsCats").addEventListener("click",(event)=>{const chip=event.target.closest(".tl-cat");if(!chip)return;toolsPageState.category=chip.dataset.category||"";toolsPageRender()})
document.getElementById("toolsDetectBtn").addEventListener("click",()=>{if(typeof toolsOpenDetect==="function")toolsOpenDetect()})
document.getElementById("toolsAddBtn").addEventListener("click",()=>toolsPageCommand("add"))
document.getElementById("toolsMoreBtn").addEventListener("click",(event)=>toolsOpenMoreMenu(event.currentTarget))
document.getElementById("toolsBanners").addEventListener("click",(event)=>{const command=event.target.closest("[data-tl-action]");if(command)toolsPageCommand(command.dataset.tlAction)})
const list=document.getElementById("toolsList")
list.addEventListener("click",toolsOnListClick)
list.addEventListener("dblclick",toolsOnListDoubleClick)
list.addEventListener("keydown",toolsOnListKeydown)
list.addEventListener("contextmenu",(event)=>{const card=event.target.closest(".tl-card[data-tool-id]");const tool=card&&toolsFindTool(card.dataset.toolId);if(!tool)return;event.preventDefault();toolsOpenCardMenu(tool,card.querySelector(".tl-card-more")||card)})
root.dataset.bound="1"
}
function toolsSubscribe(){
const api=toolsApi()
if(toolsPageState.subscribed||!api||typeof api.onChange!=="function")return
toolsPageState.subscribed=true
api.onChange((overview)=>{
if(overview&&Array.isArray(overview.tools)){toolsPageApply(overview);return}
if(typeof api.list==="function"){toolsPageState.tools=api.list()||[];toolsPageRender()}
})
}
function initTools(){
return fetch("../pages/tools.html").then((response)=>response.text()).then((html)=>{
document.querySelector('.page[data-page="tools"]').innerHTML=html
toolsBindPage(toolsPageRoot())
toolsPageState.ready=true
toolsSubscribe()
return toolsPageRefresh(false)
}).catch((error)=>console.error("tools init failed",error))
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("loya:page-shown",(event)=>{
const detail=event.detail||{}
if(detail.page!=="tools"){if(typeof toolsCloseSettings==="function")toolsCloseSettings();return}
if(detail.first||!toolsPageState.ready)return
toolsPageRefresh(false)
})
if(typeof module!=="undefined"&&module.exports)module.exports={toolsCardSpoken,toolsLiveText,toolsGridMove,toolsReturnFocus,toolsFocusCard,TOOLS_CATEGORY_FALLBACK,TOOLS_ICON_FALLBACK,TOOLS_READ_ONLY_TEXT,toolsPageState,toolsEscape,toolsNormalizeCategories,toolsCategoryOf,toolsMatchesQuery,toolsSortTools,toolsVisibleTools,toolsFilterTools,toolsPageGroups,toolsCategoryCounts,toolsCountsLabel,toolsEnvChips,toolsBanners,toolsEmptyState,toolsPageBadges,toolsCardHtml,toolsListHtml,toolsCatsHtml,toolsErrorText,toolsCardMenuItems,toolsPageApply,toolsPageAct,toolsToggleFavorite}
