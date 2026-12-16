const EmptyState=(()=>{
const KINDS=["notes","commands","targets","projects","chains","reports","findings","loot","osint","search","terminal","chat"]
const SIZES=["small","large"]
const ICON_KINDS={"target":"targets","search":"search","key":"loot","report":"reports","chain":"chains","commands":"commands","edit":"notes","briefcase":"projects","bug":"findings","chat":"chat","command-line":"terminal","osint-graph":"osint","osint-filter":"search"}
function known(name){return KINDS.indexOf(name)!==-1?name:""}
function kindForIcon(icon){return ICON_KINDS[String(icon||"").replace(/^icon-/,"")]||""}
function escapeText(text){return String(text===null||text===undefined?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function sizeClass(size){return SIZES.indexOf(size)!==-1?" is-"+size:""}
function art(name,size){
const kind=known(name)
if(!kind)return ""
return '<span class="empty-art'+sizeClass(size)+'" data-empty-art="'+kind+'" aria-hidden="true"><span class="empty-art-ink"><span class="empty-art-sweep"></span></span></span>'
}
function artForIcon(icon,size){return art(kindForIcon(icon),size)}
function artNode(name,size){
const kind=known(name)
if(!kind||typeof document==="undefined")return null
const box=document.createElement("span")
box.className="empty-art"+sizeClass(size)
box.setAttribute("data-empty-art",kind)
box.setAttribute("aria-hidden","true")
const ink=document.createElement("span")
ink.className="empty-art-ink"
const sweep=document.createElement("span")
sweep.className="empty-art-sweep"
ink.appendChild(sweep)
box.appendChild(ink)
return box
}
function decorate(element,name,size){
const node=element?artNode(name,size):null
if(!node)return element
const old=typeof element.querySelector==="function"?element.querySelector(":scope>.empty-art"):null
if(old)old.remove()
element.insertBefore(node,element.firstChild)
element.classList.add("has-empty-art")
return element
}
function html(name,options){
const settings=options||{}
const actions=(settings.actions||[]).filter((item)=>item&&item.label)
const buttons=actions.map((item)=>'<button type="button" class="empty-state-btn'+(item.primary?" is-primary":"")+'" data-empty-act="'+escapeText(item.action||"")+'"'+(item.disabled?" disabled":"")+(item.title?' title="'+escapeText(item.title)+'"':"")+'><span>'+escapeText(item.label)+'</span></button>').join("")
return '<div class="empty-state'+(settings.compact?" is-compact":"")+'" data-empty-kind="'+escapeText(known(name))+'">'+art(name,settings.compact?"small":settings.size)+(settings.title?'<div class="empty-state-title">'+escapeText(settings.title)+'</div>':"")+(settings.text?'<div class="empty-state-text">'+escapeText(settings.text)+'</div>':"")+(buttons?'<div class="empty-state-actions">'+buttons+'</div>':"")+'</div>'
}
function node(name,options){
if(typeof document==="undefined")return null
const holder=document.createElement("div")
holder.innerHTML=html(name,options)
const box=holder.firstChild
const actions=((options||{}).actions||[]).filter((item)=>item&&item.label)
Array.from(box.querySelectorAll(".empty-state-btn")).forEach((button,index)=>{const run=actions[index]&&actions[index].run;if(typeof run==="function")button.addEventListener("click",run)})
return box
}
return {KINDS,known,kindForIcon,art,artForIcon,artNode,decorate,html,node}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=EmptyState
