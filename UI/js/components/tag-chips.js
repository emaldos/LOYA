const LoyaTags=(()=>{
const KINDS=["note","command","finding","profile","project","report","chain","loot"]
const KIND_LABELS={note:"Notes",command:"Commands",finding:"Findings",profile:"Profiles",project:"Projects",report:"Reports",chain:"Chains",loot:"Loot"}
const KIND_ICONS={note:"edit",command:"command-line",finding:"flow-finding",profile:"target",project:"briefcase",report:"report",chain:"chain",loot:"key"}
const PROJECT_COLORS=["blue","green","amber","red","violet","teal","grey"]
const LABEL_MAX=60
const state={colors:{},colorsLoaded:false,colorsPromise:null,projectCache:new Map()}
function escapeHtml(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function label(value){return String(value===undefined||value===null?"":value).replace(/[,;\r\n\t\u0000-\u001f\u007f]+/g," ").replace(/\s+/g," ").trim().replace(/^#+/,"").trim().slice(0,LABEL_MAX).trim()}
function keyOf(value){return label(value).toLowerCase()}
function split(value){
const list=Array.isArray(value)?value:String(value===undefined||value===null?"":value).split(/[,;\r\n]+/)
const out=[],seen=new Set()
list.forEach((item)=>{const text=label(item);const key=text.toLowerCase();if(text&&!seen.has(key)){seen.add(key);out.push(text)}})
return out
}
function matches(itemTags,filter){
const wanted=split(filter&&filter.tags).map((tag)=>tag.toLowerCase())
if(!wanted.length)return true
const have=new Set(split(itemTags).map((tag)=>tag.toLowerCase()))
return filter&&filter.match==="all"?wanted.every((tag)=>have.has(tag)):wanted.some((tag)=>have.has(tag))
}
function normalHex(value){const text=String(value||"").trim();return /^#[0-9a-fA-F]{6}$/.test(text)?text.toLowerCase():""}
function colorOf(tag){return normalHex(state.colors[keyOf(tag)])}
function setColors(colors){state.colors=Object.assign({},colors||{});state.colorsLoaded=true;return state.colors}
function loadColors(force){
if(state.colorsPromise&&!force)return state.colorsPromise
if(typeof bridgeCall!=="function")return Promise.resolve(state.colors)
state.colorsPromise=bridgeCall("tags.colors").then((colors)=>setColors(colors)).catch(()=>state.colors)
return state.colorsPromise
}
function chipHtml(tag,options){
const opts=options||{}
const text=label(tag)
if(!text)return ""
const color=colorOf(text)
const open=opts.open===false?"":' data-tg-open="'+escapeHtml(text)+'"'
const tagName=opts.open===false||opts.span?"span":"button"
const type=tagName==="button"?' type="button"':""
const title=opts.open===false?escapeHtml(text):"Show everything tagged "+escapeHtml(text)
return "<"+tagName+type+' class="tg-chip'+(color?" tg-chip-colored":"")+'" data-tg-tag="'+escapeHtml(text)+'"'+(color?' data-tg-color="'+color+'"':"")+open+' title="'+title+'"><span class="tg-chip-dot" aria-hidden="true"></span><span class="tg-chip-text">'+escapeHtml(text)+"</span></"+tagName+">"
}
function chips(kind,ref,tags,options){
const opts=options||{}
const list=split(tags)
if(!list.length)return ""
const max=Number(opts.max)>0?Number(opts.max):list.length
const shown=list.slice(0,max)
const rest=list.slice(max)
let html=shown.map((tag)=>chipHtml(tag,opts)).join("")
if(rest.length)html+='<span class="tg-chip tg-chip-more" title="'+escapeHtml(rest.join(", "))+'">+'+rest.length+"</span>"
return '<span class="tg-chips" data-tg-kind="'+escapeHtml(kind||"")+'" data-tg-ref="'+escapeHtml(ref===undefined||ref===null?"":ref)+'">'+html+"</span>"
}
function paint(root){
const scope=root||(typeof document!=="undefined"?document:null)
if(!scope||typeof scope.querySelectorAll!=="function")return
scope.querySelectorAll(".tg-chip[data-tg-tag]").forEach((chip)=>{
const color=colorOf(chip.getAttribute("data-tg-tag"))
chip.classList.toggle("tg-chip-colored",!!color)
if(color)chip.style.setProperty("--tg-color",color)
else chip.style.removeProperty("--tg-color")
})
}
function projectColor(value){const text=String(value||"").toLowerCase();return PROJECT_COLORS.indexOf(text)>=0?text:"blue"}
function projectList(value){return (Array.isArray(value)?value:[]).filter((item)=>item&&typeof item==="object"&&(item.id!==undefined||item.uid))}
function projectChipsHtml(projects,max){
const list=projectList(projects)
if(!list.length)return ""
const limit=Number(max)>0?Number(max):2
const shown=list.slice(0,limit)
const rest=list.slice(limit)
let html=shown.map((project)=>{
const name=String(project.name||"Project")
return '<button type="button" class="pj-lc-chip pj-color-'+projectColor(project.color)+'" data-pj-lc-open="'+escapeHtml(project.id===undefined?"":project.id)+'" title="Open project '+escapeHtml(name)+'"><span class="pj-lc-dot" aria-hidden="true"></span><span class="pj-lc-name">'+escapeHtml(name)+"</span></button>"
}).join("")
if(rest.length)html+='<span class="pj-lc-chip pj-lc-more" title="'+escapeHtml(rest.map((project)=>String(project.name||"Project")).join(", "))+'">+'+rest.length+"</span>"
return '<span class="pj-lc-chips">'+html+"</span>"
}
function normalizeChipMap(raw,refs){
const out={}
const source=raw&&typeof raw==="object"?(raw.items&&typeof raw.items==="object"?raw.items:raw):{}
;(refs||[]).forEach((ref)=>{out[String(ref)]=projectList(source[String(ref)])})
return out
}
function projectChipsFor(kind,refs){
const list=Array.from(new Set((refs||[]).map((ref)=>String(ref)).filter(Boolean)))
if(!list.length||typeof bridgeCall!=="function")return Promise.resolve({})
const cacheKey=kind+"|"+list.join("\u0001")
const cached=state.projectCache.get(kind)
if(cached&&cached.key===cacheKey&&Date.now()-cached.at<4000)return cached.promise
const promise=bridgeCall("projects.chips_for",[kind,list]).then((raw)=>normalizeChipMap(raw,list)).catch(()=>({}))
state.projectCache.set(kind,{key:cacheKey,at:Date.now(),promise})
return promise
}
function forgetProjectChips(kind){if(kind)state.projectCache.delete(kind);else state.projectCache.clear()}
function openProject(projectId){
if(projectId===undefined||projectId===null||projectId==="")return Promise.resolve()
const id=Number(projectId)
return Promise.resolve(typeof goToPage==="function"?goToPage("projects"):null).then(()=>{if(typeof projectsSelect==="function")return projectsSelect(Number.isFinite(id)?id:projectId,"overview")})
}
function openTaggedFallback(tag){if(typeof LoyaTags.openTagged==="function"&&LoyaTags.openTagged!==openTaggedFallback)return LoyaTags.openTagged(tag);return null}
function onDocumentClick(event){
const target=event.target
if(!target||typeof target.closest!=="function")return
const project=target.closest("[data-pj-lc-open]")
if(project){event.preventDefault();event.stopPropagation();openProject(project.getAttribute("data-pj-lc-open"));return}
const chip=target.closest("[data-tg-open]")
if(!chip||chip.closest(".tg-editor"))return
event.preventDefault()
event.stopPropagation()
openTaggedFallback(chip.getAttribute("data-tg-open"))
}
function install(){
if(typeof document==="undefined"||install.done)return
install.done=true
document.addEventListener("click",onDocumentClick,true)
document.addEventListener("loya:tags-changed",()=>{loadColors(true).then(()=>paint(document))})
}
function changed(detail){
if(typeof document==="undefined"||typeof CustomEvent!=="function")return
document.dispatchEvent(new CustomEvent("loya:tags-changed",{detail:detail||{}}))
}
return {KINDS,KIND_LABELS,KIND_ICONS,LABEL_MAX,escapeHtml,label,keyOf,split,matches,colorOf,setColors,loadColors,chipHtml,chips,paint,projectChipsHtml,projectChipsFor,normalizeChipMap,forgetProjectChips,openProject,install,changed,onDocumentClick}
})()
if(typeof window!=="undefined"){window.LoyaTags=LoyaTags;LoyaTags.install();LoyaTags.loadColors()}
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTags}
