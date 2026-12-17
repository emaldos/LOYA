const lookSwitcherState={open:false,popover:null}
function lookSwitcherButton(){return document.getElementById("btnLookSwitch")}
function lookSwitcherPresets(){return typeof APPEARANCE_PRESETS!=="undefined"&&Array.isArray(APPEARANCE_PRESETS)?APPEARANCE_PRESETS:[]}
function lookSwitcherItem(preset,activeId){
const item=document.createElement("button")
item.type="button"
item.className="look-switch-item"+(preset.id===activeId?" is-active":"")
item.setAttribute("data-preset",preset.id)
item.setAttribute("role","menuitemradio")
item.setAttribute("aria-checked",preset.id===activeId?"true":"false")
item.title=preset.hint||preset.name
const swatch=document.createElement("span")
swatch.className="look-switch-swatch"
swatch.setAttribute("aria-hidden","true")
swatch.style.setProperty("--look-a",preset.accent.a)
swatch.style.setProperty("--look-b",preset.accent.b)
const text=document.createElement("span")
text.className="look-switch-text"
const name=document.createElement("span")
name.className="look-switch-name"
name.textContent=preset.name
const hint=document.createElement("span")
hint.className="look-switch-hint"
hint.textContent=preset.hint||""
text.append(name,hint)
const check=document.createElement("i")
check.className="icon icon-check look-switch-check"
check.setAttribute("aria-hidden","true")
item.append(swatch,text,check)
item.addEventListener("click",()=>lookSwitcherApply(preset.id))
return item
}
function lookSwitcherMark(activeId){
const popover=lookSwitcherState.popover
if(!popover)return
popover.querySelectorAll(".look-switch-item").forEach((item)=>{
const on=item.getAttribute("data-preset")===activeId
item.classList.toggle("is-active",on)
item.setAttribute("aria-checked",on?"true":"false")
})
}
function lookSwitcherPlace(){
const popover=lookSwitcherState.popover,button=lookSwitcherButton()
if(!popover||!button)return
const rect=button.getBoundingClientRect()
const width=popover.offsetWidth
popover.style.top=Math.round(rect.bottom+8)+"px"
popover.style.left=Math.round(Math.max(8,Math.min(window.innerWidth-width-8,rect.right-width)))+"px"
}
function lookSwitcherOutside(event){
const popover=lookSwitcherState.popover,button=lookSwitcherButton()
if(popover&&!popover.contains(event.target)&&!(button&&button.contains(event.target)))lookSwitcherClose()
}
function lookSwitcherKey(event){
if(event.key!=="Escape")return
event.stopPropagation()
lookSwitcherClose()
const button=lookSwitcherButton()
if(button)button.focus()
}
function lookSwitcherClose(){
if(lookSwitcherState.popover)lookSwitcherState.popover.remove()
lookSwitcherState.popover=null
lookSwitcherState.open=false
document.removeEventListener("mousedown",lookSwitcherOutside,true)
document.removeEventListener("keydown",lookSwitcherKey,true)
window.removeEventListener("resize",lookSwitcherPlace)
const button=lookSwitcherButton()
if(button)button.setAttribute("aria-expanded","false")
}
function lookSwitcherOpen(){
const presets=lookSwitcherPresets()
const button=lookSwitcherButton()
if(!button||!presets.length)return
lookSwitcherClose()
const popover=document.createElement("div")
popover.className="look-switch-popover glass-panel"
popover.id="lookSwitchPopover"
popover.setAttribute("role","menu")
popover.setAttribute("aria-label","Change look")
const head=document.createElement("div")
head.className="look-switch-head"
head.textContent="Change look"
const list=document.createElement("div")
list.className="look-switch-list"
presets.forEach((preset)=>list.appendChild(lookSwitcherItem(preset,"")))
const more=document.createElement("button")
more.type="button"
more.className="look-switch-more"
more.textContent="More look settings"
more.addEventListener("click",()=>{
lookSwitcherClose()
if(typeof openSettingsTab==="function")openSettingsTab("appearance")
else if(typeof goToPage==="function")goToPage("settings")
})
popover.append(head,list,more)
document.body.appendChild(popover)
lookSwitcherState.popover=popover
lookSwitcherState.open=true
button.setAttribute("aria-expanded","true")
lookSwitcherPlace()
document.addEventListener("mousedown",lookSwitcherOutside,true)
document.addEventListener("keydown",lookSwitcherKey,true)
window.addEventListener("resize",lookSwitcherPlace)
if(typeof appearancePresetRead==="function"&&typeof appearancePresetActive==="function")appearancePresetRead().then((look)=>lookSwitcherMark(appearancePresetActive(look))).catch(()=>{})
const first=list.querySelector(".look-switch-item")
if(first)first.focus()
}
function lookSwitcherApply(id){
if(typeof appearancePresetApply!=="function")return Promise.resolve(false)
lookSwitcherMark(id)
return appearancePresetApply(id).then((changed)=>{
lookSwitcherClose()
return changed
})
}
function lookSwitcherToggle(){
if(lookSwitcherState.open)lookSwitcherClose()
else lookSwitcherOpen()
}
function initLookSwitcher(){
const button=lookSwitcherButton()
if(!button||button.dataset.lookWired)return
button.dataset.lookWired="1"
button.addEventListener("click",lookSwitcherToggle)
}
if(typeof document!=="undefined"){if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",initLookSwitcher);else initLookSwitcher()}
if(typeof module!=="undefined"&&module.exports)module.exports={lookSwitcherItem,lookSwitcherPresets,lookSwitcherApply,lookSwitcherToggle,lookSwitcherState}
