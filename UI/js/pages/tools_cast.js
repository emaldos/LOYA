const LoyaToolsCast=(()=>{
const MODE_ORDER=["off","review","apply"]
const MODE_TEXT={off:{label:"Off",icon:"eye-off",note:"Results stay in the terminal."},review:{label:"Review",icon:"eye",note:"Results land in the bound profile unchecked, for you to review."},apply:{label:"Apply",icon:"check",note:"Results go straight into the bound profile."}}
const state={loaded:false,loading:null,modes:{},labels:{},choices:MODE_ORDER.map((id)=>({id,label:MODE_TEXT[id].label})),saving:""}
function text(value){return value===undefined||value===null?"":String(value)}
function escapeHtml(value){return text(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function programName(value){
const raw=text(value).trim(),quoted=/^"([^"]+)"/.exec(raw),withExtension=/^(.*?\.(?:exe|py))(?:\s|$)/i.exec(raw)
const program=quoted?quoted[1]:withExtension?withExtension[1]:raw.split(/\s+/)[0]
return program.split(/[\\/]/).pop().toLowerCase().replace(/\.(?:exe|py)$/,"")
}
function apply(settings){
if(!settings||!Array.isArray(settings.tools))return state
state.modes={};state.labels={}
settings.tools.forEach((tool)=>{if(tool&&tool.id){state.modes[tool.id]=MODE_TEXT[tool.mode]?tool.mode:"review";state.labels[tool.id]=text(tool.label||tool.id)}})
if(Array.isArray(settings.choices)&&settings.choices.length)state.choices=settings.choices.filter((choice)=>choice&&MODE_TEXT[choice.id]).map((choice)=>({id:choice.id,label:text(choice.label||MODE_TEXT[choice.id].label)}))
state.loaded=true
return state
}
function castId(tool){
if(!tool||tool.kind==="gui")return ""
const names=[programName(tool.binary),programName(tool.alias)]
return names.find((name)=>name&&Object.prototype.hasOwnProperty.call(state.modes,name))||""
}
function modeOf(tool){const id=castId(tool);return id?state.modes[id]:""}
function modeLabel(mode){return ((state.choices.find((choice)=>choice.id===mode)||{}).label)||(MODE_TEXT[mode]||{}).label||text(mode)}
function chipTitle(tool){
const id=castId(tool),mode=modeOf(tool)
if(!id)return ""
return "Cast to profile: "+modeLabel(mode)+". "+MODE_TEXT[mode].note+" Click to change it for every "+state.labels[id]+" run."
}
function chipHtml(tool){
const id=castId(tool),mode=modeOf(tool)
if(!id)return ""
return '<button type="button" class="tl-cast is-'+mode+'" data-tool-action="cast" data-cast-tool="'+escapeHtml(id)+'" aria-haspopup="menu" aria-label="Cast to profile for '+escapeHtml(state.labels[id])+': '+escapeHtml(modeLabel(mode))+'" title="'+escapeHtml(chipTitle(tool))+'"><i class="icon icon-download" aria-hidden="true"></i><span>Cast: '+escapeHtml(modeLabel(mode))+'</span></button>'
}
function spoken(tool){const mode=modeOf(tool);return mode?"cast to profile "+modeLabel(mode).toLowerCase():""}
function menuItems(tool){
const id=castId(tool)
if(!id)return []
return [{id:"cast",label:"Cast to profile: "+modeLabel(state.modes[id]),icon:"download"}]
}
function modeItems(tool){
const id=castId(tool)
if(!id)return []
return state.choices.map((choice)=>({id:choice.id,label:choice.label,icon:MODE_TEXT[choice.id].icon,current:state.modes[id]===choice.id,note:MODE_TEXT[choice.id].note}))
}
function say(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function redraw(){if(typeof toolsPageRender==="function"&&typeof toolsPageState!=="undefined"&&toolsPageState.ready)try{toolsPageRender()}catch(_){}}
function available(){return typeof bridgeCall==="function"&&(typeof bridgeResolve!=="function"||!!bridgeResolve("terminal.cast_settings"))}
function load(force){
if(!available())return Promise.resolve(state)
if(state.loading)return state.loading
if(state.loaded&&!force)return Promise.resolve(state)
state.loading=Promise.resolve().then(()=>bridgeCall("terminal.cast_settings")).then((settings)=>{state.loading=null;apply(settings);redraw();return state}).catch(()=>{state.loading=null;return state})
return state.loading
}
function setMode(tool,mode){
const id=castId(tool)
if(!id||!MODE_TEXT[mode]||state.saving)return Promise.resolve(false)
if(state.modes[id]===mode)return Promise.resolve(true)
state.saving=id
return Promise.resolve().then(()=>bridgeCall("terminal.cast_set_mode",[id,mode])).then((settings)=>{
state.saving=""
apply(settings)
redraw()
say(state.labels[id]+" cast to profile: "+modeLabel(mode))
return true
}).catch((error)=>{
state.saving=""
say(text((error&&error.message)||"Could not save the cast mode").replace(/^Error:\s*/,""),"error")
return load(true).then(()=>false)
})
}
function chipOf(tool){
if(typeof document==="undefined"||!tool)return null
return Array.from(document.querySelectorAll(".tl-card[data-tool-id]")).filter((card)=>card.dataset.toolId===text(tool.id)).map((card)=>card.querySelector(".tl-cast")||card.querySelector(".tl-card-more")||card)[0]||null
}
function openMenu(tool,anchor){
const items=modeItems(tool),from=anchor||chipOf(tool)
if(!items.length||!from||typeof openContextMenu!=="function")return false
const rect=from.getBoundingClientRect()
openContextMenu(items.map((item)=>({label:item.label,icon:item.icon,fn:()=>setMode(tool,item.id)})),rect.left,rect.bottom+4)
const menu=document.getElementById("appContextMenu")
if(menu){
menu.classList.add("tl-cast-menu")
menu.setAttribute("aria-label","Cast to profile")
Array.from(menu.querySelectorAll(".app-context-menu-item")).forEach((button,index)=>{
const item=items[index]
if(!item)return
button.setAttribute("role","menuitemradio")
button.setAttribute("aria-checked",item.current?"true":"false")
button.title=item.note
if(item.current)button.classList.add("is-current")
})
}
return true
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("loya:page-shown",(event)=>{if(event.detail&&event.detail.page==="tools")load(!event.detail.first)})
return {MODE_ORDER,MODE_TEXT,state,programName,apply,castId,modeOf,modeLabel,chipTitle,chipHtml,spoken,menuItems,modeItems,load,setMode,openMenu}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaToolsCast
