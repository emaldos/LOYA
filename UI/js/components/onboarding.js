const ONBOARDING_STEPS=[
{page:"dashboard",selector:"#dashGrid",icon:"home",title:"Welcome to your Dashboard",body:"Customizable widgets show your notes, commands, profiles, and recent activity at a glance. Click \"Edit Layout\" to rearrange or add more, or \"Layouts\" to save different setups."},
{page:"notes",selector:"#notesNewBtn",icon:"edit",title:"Notes",body:"Add New Note to start writing. Notes support rich text, embedded command blocks, tags, attachments, and links between notes."},
{page:"reporting",selector:"#bottomNav [data-page=reporting]",icon:"report",title:"Reporting",body:"Write penetration-test reports from templates: findings with CVSS and CVEs, evidence saved from terminal sessions, a timeline with deadline reminders, and export to PDF, Word, HTML and more."},
{page:"targets",selector:".tgt-tabs",icon:"target",title:"Targets",body:"Profiles hold what you know about each host, organization or application. Elements are the values your commands fill in, and Data keeps the loot. Set a profile live and commands fill in from it; when it holds more than one value, a picker asks which one. Workspaces keep each engagement apart."},
{page:"tools",selector:"#toolsAddBtn",icon:"wrench",title:"Tools",body:"Start your Kali tools with a click, a hot key, or @alias in the terminal. Detect installed tools finds what Kali already has, and Add tool saves your own."},
{page:"projects",selector:"#projectsNewBtn",icon:"briefcase",title:"Projects",body:"A project gathers one client's profiles, reports, notes and terminal work. Bind a terminal tab to a project and its runs land on the project's timeline. Nothing moves: every item stays in its own tab."},
{page:null,selector:"#dockTerminalBtn",icon:"command-line",title:"Terminal",body:"The built-in terminal: shell tabs with saved terminal profiles and command history, right inside the app. It is always here, next to the AI Assistant."},
{page:null,selector:"#aiToggleBtn",icon:"brain",title:"AI Assistant",body:"Turn on an AI provider in Settings > AI to get an assistant that can read and change your notes, commands, profiles and projects, with your approval."}
]
let onboardingIndex=0
const ONBOARDING_RING_PADDING=6
const ONBOARDING_GAP=14
const ONBOARDING_EDGE=14
const onboardingState={token:0,overlay:null,ring:null,tooltip:null,scale:1,target:null,opener:null,frame:0}
function onboardingElVisible(el){
return !!el&&!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length)
}
function onboardingClamp(value,low,high){return Math.max(low,Math.min(value,Math.max(low,high)))}
function onboardingLayout(rect,card,viewport){
const ring={left:Math.round(rect.left-ONBOARDING_RING_PADDING),top:Math.round(rect.top-ONBOARDING_RING_PADDING),width:Math.round(rect.width+ONBOARDING_RING_PADDING*2),height:Math.round(rect.height+ONBOARDING_RING_PADDING*2)}
const below=viewport.height-(ring.top+ring.height)
const above=ring.top
const right=viewport.width-(ring.left+ring.width)
const left=ring.left
const needHeight=card.height+ONBOARDING_GAP+ONBOARDING_EDGE
const needWidth=card.width+ONBOARDING_GAP+ONBOARDING_EDGE
let side="below"
if(below>=needHeight)side="below"
else if(above>=needHeight)side="above"
else if(right>=needWidth)side="right"
else if(left>=needWidth)side="left"
else side="inside"
const centerX=ring.left+ring.width/2-card.width/2
const centerY=ring.top+ring.height/2-card.height/2
const spot=side==="below"?{left:ring.left,top:ring.top+ring.height+ONBOARDING_GAP}:side==="above"?{left:ring.left,top:ring.top-card.height-ONBOARDING_GAP}:side==="right"?{left:ring.left+ring.width+ONBOARDING_GAP,top:centerY}:side==="left"?{left:ring.left-card.width-ONBOARDING_GAP,top:centerY}:{left:centerX,top:ring.top+ring.height-card.height-ONBOARDING_GAP*2}
return {ring:ring,side:side,card:{left:Math.round(onboardingClamp(spot.left,ONBOARDING_EDGE,viewport.width-card.width-ONBOARDING_EDGE)),top:Math.round(onboardingClamp(spot.top,ONBOARDING_EDGE,viewport.height-card.height-ONBOARDING_EDGE))}}
}
function onboardingKeyAction(event){
if(!event||event.ctrlKey||event.metaKey||event.altKey)return ""
if(event.key==="Escape")return "finish"
if(event.key==="ArrowRight"||event.key==="PageDown")return "next"
if(event.key==="ArrowLeft"||event.key==="PageUp")return "back"
if(event.key==="Tab")return event.shiftKey?"focus-back":"focus-next"
return ""
}
function onboardingDotsHtml(index,total){
let html=""
for(let position=0;position<total;position+=1)html+='<span class="onboarding-dot'+(position===index?" active":position<index?" done":"")+'"></span>'
return html
}
function onboardingTarget(step){
const wanted=step.selector?document.querySelector(step.selector):null
if(onboardingElVisible(wanted)||!step.page)return wanted
return document.querySelector('#bottomNav [data-page="'+step.page+'"]')||wanted
}
function onboardingRestoreNav(){
const nav=document.getElementById("bottomNav")
if(nav&&nav.dataset.onboardingForced){
nav.classList.remove("expanded")
delete nav.dataset.onboardingForced
}
}
function onboardingCloseOverlay(){
onboardingState.token+=1
const el=document.getElementById("onboardingOverlay")
if(el)el.remove()
document.removeEventListener("keydown",_onboardingKeydown,true)
window.removeEventListener("resize",onboardingOnResize)
if(onboardingState.frame&&typeof cancelAnimationFrame==="function")cancelAnimationFrame(onboardingState.frame)
onboardingState.frame=0
onboardingState.overlay=null
onboardingState.ring=null
onboardingState.tooltip=null
onboardingState.target=null
onboardingRestoreNav()
}
function onboardingFocusables(){
return onboardingState.tooltip?Array.from(onboardingState.tooltip.querySelectorAll("button:not([disabled]):not(.hidden)")):[]
}
function onboardingMove(step){
const next=onboardingIndex+step
if(next<0)return
onboardingIndex=next
onboardingRenderStep()
}
function _onboardingKeydown(e){
const action=onboardingKeyAction(e)
if(!action)return
e.preventDefault()
e.stopPropagation()
if(action==="finish"){onboardingFinish();return}
if(action==="next"){onboardingMove(1);return}
if(action==="back"){onboardingMove(-1);return}
const buttons=onboardingFocusables()
if(!buttons.length)return
const at=buttons.indexOf(document.activeElement)
const to=action==="focus-next"?(at+1)%buttons.length:(at<=0?buttons.length-1:at-1)
buttons[to].focus()
}
function onboardingFinish(){
const opener=onboardingState.opener
onboardingState.opener=null
onboardingCloseOverlay()
if(opener&&typeof opener.focus==="function"&&document.contains(opener))try{opener.focus()}catch(_){}
bridgeCall("onboarding.complete").catch(()=>{})
}
function onboardingBuild(){
if(onboardingState.overlay&&document.contains(onboardingState.overlay))return
const overlay=document.createElement("div")
overlay.id="onboardingOverlay"
overlay.className="onboarding-overlay onboarding-enter"
const ring=document.createElement("div")
ring.className="onboarding-ring onboarding-ring-hidden"
const tooltip=document.createElement("div")
tooltip.className="onboarding-tooltip glass-panel onboarding-tooltip-centered"
tooltip.setAttribute("role","dialog")
tooltip.setAttribute("aria-modal","true")
tooltip.setAttribute("aria-labelledby","onboardingTitle")
tooltip.setAttribute("aria-describedby","onboardingBody")
tooltip.innerHTML='<div class="onboarding-head"><span class="onboarding-badge" aria-hidden="true"><i class="icon" id="onboardingIcon"></i></span><div class="onboarding-head-text"><div class="onboarding-step-count" id="onboardingCount"></div><div class="onboarding-title" id="onboardingTitle"></div></div></div><div class="onboarding-body" id="onboardingBody"></div><div class="onboarding-dots" id="onboardingDots" aria-hidden="true"></div><div class="onboarding-actions"><button type="button" id="onboardingSkip">Skip Tour</button><span class="onboarding-actions-gap"></span><button type="button" id="onboardingBack">Back</button><button type="button" class="onboarding-next" id="onboardingNext">Next</button></div><div class="onboarding-keys" aria-hidden="true">Arrow keys move, Esc closes</div>'
overlay.appendChild(ring)
overlay.appendChild(tooltip)
document.body.appendChild(overlay)
onboardingState.overlay=overlay
onboardingState.ring=ring
onboardingState.tooltip=tooltip
const probe=document.createElement("div")
probe.className="onboarding-probe"
overlay.appendChild(probe)
const probeWidth=probe.getBoundingClientRect().width
probe.remove()
onboardingState.scale=probeWidth>0?probeWidth/100:1
document.getElementById("onboardingSkip").addEventListener("click",onboardingFinish)
document.getElementById("onboardingBack").addEventListener("click",()=>onboardingMove(-1))
document.getElementById("onboardingNext").addEventListener("click",()=>onboardingMove(1))
document.addEventListener("keydown",_onboardingKeydown,true)
window.addEventListener("resize",onboardingOnResize)
}
function onboardingPlace(){
const ring=onboardingState.ring
const tooltip=onboardingState.tooltip
const overlay=onboardingState.overlay
if(!ring||!tooltip||!overlay)return
const target=onboardingState.target
const visible=onboardingElVisible(target)
const snap=!visible||ring.classList.contains("onboarding-ring-hidden")
if(snap)overlay.classList.add("onboarding-snap")
overlay.classList.toggle("onboarding-dim",!visible)
tooltip.classList.toggle("onboarding-tooltip-centered",!visible)
if(visible){
const scale=onboardingState.scale||1
const rect=target.getBoundingClientRect()
const layout=onboardingLayout(rect,{width:tooltip.offsetWidth*scale,height:tooltip.offsetHeight*scale},{width:window.innerWidth,height:window.innerHeight})
const unit=(value)=>Math.round(value/scale)+"px"
ring.style.width=unit(layout.ring.width)
ring.style.height=unit(layout.ring.height)
ring.style.transform="translate("+unit(layout.ring.left)+","+unit(layout.ring.top)+")"
tooltip.style.transform="translate("+unit(layout.card.left)+","+unit(layout.card.top)+")"
tooltip.dataset.side=layout.side
}else{
tooltip.style.transform=""
}
if(snap){
void overlay.offsetWidth
overlay.classList.remove("onboarding-snap")
}
ring.classList.toggle("onboarding-ring-hidden",!visible)
}
function onboardingOnResize(){
if(onboardingState.frame||typeof requestAnimationFrame!=="function")return
onboardingState.frame=requestAnimationFrame(()=>{
onboardingState.frame=0
onboardingPlace()
})
}
function onboardingRenderStep(){
const step=ONBOARDING_STEPS[onboardingIndex]
if(!step){onboardingFinish();return}
onboardingBuild()
const token=onboardingState.token+=1
const current=()=>token===onboardingState.token&&!!onboardingState.overlay
const proceed=()=>{
if(!current())return
const target=onboardingTarget(step)
const nav=document.getElementById("bottomNav")
const inNav=!!(nav&&target&&nav.contains(target))
if(!inNav)onboardingRestoreNav()
if(inNav&&!nav.classList.contains("expanded")){
nav.classList.add("expanded")
nav.dataset.onboardingForced="1"
setTimeout(renderNow,340)
return
}
renderNow()
}
function renderNow(){
if(!current())return
const tooltip=onboardingState.tooltip
const isLast=onboardingIndex===ONBOARDING_STEPS.length-1
onboardingState.target=onboardingTarget(step)
tooltip.querySelector("#onboardingCount").textContent="Step "+(onboardingIndex+1)+" of "+ONBOARDING_STEPS.length
tooltip.querySelector("#onboardingTitle").textContent=step.title
tooltip.querySelector("#onboardingBody").textContent=step.body
tooltip.querySelector("#onboardingIcon").className="icon icon-"+(step.icon||"home")
tooltip.querySelector("#onboardingDots").innerHTML=onboardingDotsHtml(onboardingIndex,ONBOARDING_STEPS.length)
tooltip.querySelector("#onboardingNext").textContent=isLast?"Finish":"Next"
tooltip.querySelector("#onboardingBack").disabled=onboardingIndex===0
onboardingPlace()
setTimeout(()=>{if(current())onboardingPlace()},460)
onboardingState.overlay.classList.remove("onboarding-enter")
document.getElementById("onboardingNext").focus()
}
if(step.page)goToPage(step.page).then(()=>setTimeout(proceed,150))
else proceed()
}
function startOnboardingTour(){
onboardingState.opener=document.activeElement
onboardingIndex=0
onboardingRenderStep()
}
function initOnboarding(){
bridgeCall("onboarding.status").then((st)=>{
if(!st.first_run_complete)setTimeout(startOnboardingTour,700)
}).catch(()=>{})
}
if(typeof module!=="undefined"&&module.exports)module.exports={ONBOARDING_STEPS,onboardingLayout,onboardingKeyAction,onboardingDotsHtml,onboardingClamp}
