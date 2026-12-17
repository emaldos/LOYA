const NAV_TIP_DELAY_MS=320
function navBadgeText(count){
const total=Math.max(0,Math.floor(Number(count)||0))
if(!total)return ""
return total>99?"99+":String(total)
}
function navSentence(text){
const clean=String(text||"").trim()
return clean?clean.charAt(0).toUpperCase()+clean.slice(1):""
}
function navTipParts(button){
if(!button)return {label:"",detail:""}
const span=button.querySelector?button.querySelector("span:not(.tchat-dock-badge):not(.nav-running)"):null
const label=String((span&&span.textContent)||"").trim()
const title=String(button.dataset.navTitle||button.getAttribute("title")||"").trim()
if(!label){
const cut=title.indexOf(":")
return cut>0&&cut<24?{label:title.slice(0,cut).trim(),detail:navSentence(title.slice(cut+1))}:{label:title,detail:""}
}
return {label,detail:title&&title.toLowerCase()!==label.toLowerCase()?navSentence(title.replace(new RegExp("^"+label.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")+"\\s*[:-]\\s*","i"),"")):""}
}
function navLabelHidden(button){
const span=button.querySelector?button.querySelector("span:not(.tchat-dock-badge):not(.nav-running)"):null
return !span||span.offsetWidth<=1
}
function navInitTips(nav){
const tip=document.createElement("div")
tip.className="nav-tip glass-panel"
tip.setAttribute("role","tooltip")
tip.setAttribute("aria-hidden","true")
const label=document.createElement("span")
label.className="nav-tip-label"
const detail=document.createElement("span")
detail.className="nav-tip-detail"
tip.append(label,detail)
document.body.appendChild(tip)
let timer=0,current=null
function restore(button){
if(button&&button.dataset.navTitle!==undefined){
if(!button.getAttribute("title"))button.setAttribute("title",button.dataset.navTitle)
delete button.dataset.navTitle
}
}
function hide(){
if(timer){clearTimeout(timer);timer=0}
restore(current)
current=null
tip.classList.remove("is-on")
}
function show(button){
const parts=navTipParts(button)
if(!parts.label||(!parts.detail&&!navLabelHidden(button)))return
label.textContent=parts.label
detail.textContent=parts.detail
detail.classList.toggle("hidden",!parts.detail)
const rect=button.getBoundingClientRect()
const width=tip.offsetWidth
const center=rect.left+rect.width/2
const left=Math.max(8,Math.min(window.innerWidth-width-8,center-width/2))
tip.style.left=Math.round(left)+"px"
tip.style.top=Math.round(rect.top-tip.offsetHeight-10)+"px"
tip.classList.add("is-on")
}
function over(event){
const button=event.target.closest?event.target.closest(".nav-btn,.ai-toggle-btn"):null
if(button===current)return
const wasOn=tip.classList.contains("is-on")
hide()
if(!button||!nav.contains(button))return
current=button
if(button.getAttribute("title")){button.dataset.navTitle=button.getAttribute("title");button.removeAttribute("title")}
timer=setTimeout(()=>{timer=0;if(current===button&&button.isConnected)show(button)},wasOn?0:NAV_TIP_DELAY_MS)
}
nav.addEventListener("mouseover",over)
nav.addEventListener("mouseleave",hide)
nav.addEventListener("mousedown",hide)
nav.addEventListener("focusout",hide)
return {show,hide}
}
function navInitRunning(){
const button=document.getElementById("dockTerminalBtn")
const source=document.getElementById("terminalJobsBadge")
if(!button||typeof MutationObserver!=="function")return null
const dot=document.createElement("span")
dot.className="nav-running hidden"
dot.setAttribute("aria-hidden","true")
button.appendChild(dot)
function sync(){
const text=navBadgeText(typeof termRunningJobCount==="function"?termRunningJobCount():0)
dot.textContent=text
dot.classList.toggle("hidden",!text)
button.classList.toggle("has-running",!!text)
}
if(source)new MutationObserver(sync).observe(source,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:["class"]})
sync()
return {sync}
}
function initNav(){
const nav=document.getElementById("bottomNav")
const buttons=nav.querySelectorAll(".nav-btn[data-page]")
let hideTimer=null
nav.addEventListener("mouseenter",()=>{
if(hideTimer)clearTimeout(hideTimer)
nav.classList.add("expanded")
})
nav.addEventListener("mouseleave",()=>{
hideTimer=setTimeout(()=>nav.classList.remove("expanded"),140)
})
buttons.forEach((btn)=>{
btn.addEventListener("click",()=>goToPage(btn.dataset.page))
})
navInitTips(nav)
navInitRunning()
}
if(typeof module!=="undefined"&&module.exports)module.exports={navBadgeText,navTipParts}
