const ONBOARDING_STEPS=[
{page:"dashboard",selector:"#dashGrid",title:"Welcome to your Dashboard",body:"Customizable widgets show your notes, commands, profiles, and recent activity at a glance. Click \"Edit Layout\" to rearrange or add more, or \"Layouts\" to save different setups."},
{page:"notes",selector:"#notesNewBtn",title:"Notes",body:"Add New Note to start writing. Notes support rich text, embedded command blocks, tags, attachments, and links between notes."},
{page:"reporting",selector:"#bottomNav [data-page=reporting]",title:"Reporting",body:"Write penetration-test reports from templates: findings with CVSS and CVEs, evidence saved from terminal sessions, a timeline with deadline reminders, and export to PDF, Word, HTML and more."},
{page:"targets",selector:".tgt-tabs",title:"Targets",body:"Profiles hold what you know about each host, organization or application. Elements are the values your commands fill in, and Data keeps the loot. Set a profile live and commands fill in from it; when it holds more than one value, a picker asks which one. Workspaces keep each engagement apart."},
{page:"tools",selector:"#toolsAddBtn",title:"Tools",body:"Start your Kali tools with a click, a hot key, or @alias in the terminal. Detect installed tools finds what Kali already has, and Add tool saves your own."},
{page:"projects",selector:"#projectsNewBtn",title:"Projects",body:"A project gathers one client's profiles, reports, notes and terminal work. Bind a terminal tab to a project and its runs land on the project's timeline. Nothing moves: every item stays in its own tab."},
{page:null,selector:"#dockTerminalBtn",title:"Terminal",body:"The built-in terminal: shell tabs with saved terminal profiles and command history, right inside the app. It is always here, next to the AI Assistant."},
{page:null,selector:"#aiToggleBtn",title:"AI Assistant",body:"Turn on an AI provider in Settings > AI to get an assistant that can read and change your notes, commands, profiles and projects, with your approval."}
]
let onboardingIndex=0
function onboardingElVisible(el){
return !!el&&!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length)
}
function onboardingCloseOverlay(){
const el=document.getElementById("onboardingOverlay")
if(el)el.remove()
document.removeEventListener("keydown",_onboardingKeydown,true)
const nav=document.getElementById("bottomNav")
if(nav&&nav.dataset.onboardingForced){
nav.classList.remove("expanded")
delete nav.dataset.onboardingForced
}
}
function _onboardingKeydown(e){
if(e.key==="Escape")onboardingFinish()
}
function onboardingFinish(){
onboardingCloseOverlay()
bridgeCall("onboarding.complete").catch(()=>{})
}
function onboardingRenderStep(){
onboardingCloseOverlay()
const step=ONBOARDING_STEPS[onboardingIndex]
if(!step){onboardingFinish();return}
const proceed=()=>{
const target=step.selector?document.querySelector(step.selector):null
const nav=document.getElementById("bottomNav")
if(nav&&target&&nav.contains(target)&&!nav.classList.contains("expanded")){
nav.classList.add("expanded")
nav.dataset.onboardingForced="1"
setTimeout(renderNow,340)
return
}
renderNow()
}
function renderNow(){
const target=step.selector?document.querySelector(step.selector):null
const visible=onboardingElVisible(target)
const overlay=document.createElement("div")
overlay.id="onboardingOverlay"
overlay.className="onboarding-overlay"
const tooltip=document.createElement("div")
tooltip.className="onboarding-tooltip glass-panel"+(visible?"":" onboarding-tooltip-centered")
tooltip.setAttribute("role","dialog")
tooltip.setAttribute("aria-labelledby","onboardingTitle")
tooltip.setAttribute("aria-describedby","onboardingBody")
const isLast=onboardingIndex===ONBOARDING_STEPS.length-1
tooltip.innerHTML=`<div class="onboarding-step-count">Step ${onboardingIndex+1} of ${ONBOARDING_STEPS.length}</div><div class="onboarding-title" id="onboardingTitle"></div><div class="onboarding-body" id="onboardingBody"></div><div class="onboarding-actions"><button type="button" id="onboardingSkip">Skip Tour</button><button type="button" class="onboarding-next" id="onboardingNext">${isLast?"Finish":"Next"}</button></div>`
tooltip.querySelector("#onboardingTitle").textContent=step.title
tooltip.querySelector("#onboardingBody").textContent=step.body
overlay.appendChild(tooltip)
if(visible){
const rect=target.getBoundingClientRect()
const ring=document.createElement("div")
ring.className="onboarding-ring"
ring.style.left=Math.round(rect.left-6)+"px"
ring.style.top=Math.round(rect.top-6)+"px"
ring.style.width=Math.round(rect.width+12)+"px"
ring.style.height=Math.round(rect.height+12)+"px"
overlay.appendChild(ring)
document.body.appendChild(overlay)
const tipH=tooltip.offsetHeight
const spaceBelow=window.innerHeight-rect.bottom
const top=spaceBelow>=tipH+14?rect.bottom+14:Math.max(14,Math.min(rect.top-tipH-14,window.innerHeight-tipH-14))
const left=Math.max(14,Math.min(rect.left,window.innerWidth-296))
tooltip.style.left=Math.round(left)+"px"
tooltip.style.top=Math.round(top)+"px"
}else{
document.body.appendChild(overlay)
}
document.getElementById("onboardingSkip").addEventListener("click",onboardingFinish)
document.getElementById("onboardingNext").addEventListener("click",()=>{
onboardingIndex++
onboardingRenderStep()
})
document.addEventListener("keydown",_onboardingKeydown,true)
document.getElementById("onboardingNext").focus()
}
if(step.page)goToPage(step.page).then(()=>setTimeout(proceed,150))
else proceed()
}
function startOnboardingTour(){
onboardingIndex=0
onboardingRenderStep()
}
function initOnboarding(){
bridgeCall("onboarding.status").then((st)=>{
if(!st.first_run_complete)setTimeout(startOnboardingTour,700)
}).catch(()=>{})
}
