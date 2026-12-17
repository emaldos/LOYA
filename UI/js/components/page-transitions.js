const PAGE_TRANSITION_MS=160
const PAGE_TRANSITION_CLEAR_MS=220
const PAGE_TRANSITION_FAST_MS=300
const PAGE_TINT_KEY="loya.pageTint"
const PAGE_TRANSITION_CLASSES=["page-enter","page-enter-fade","page-leave"]
const PAGE_TAB_CLASSES=["tab-slide-forward","tab-slide-back","tab-slide-fade"]
const pageTransitionState={page:"",changedAt:0,timer:0,tint:true,bound:false}
function pageTransitionPlan(situation){
const value=situation||{}
if(value.motion==="reduce"||!value.previous||!value.next||value.previous===value.next)return "none"
if(Number(value.elapsed)<PAGE_TRANSITION_FAST_MS)return "none"
return value.webkit?"fade":"full"
}
function pageTabDirection(previousIndex,nextIndex){
if(previousIndex<0||nextIndex<0||previousIndex===nextIndex)return ""
return nextIndex>previousIndex?"forward":"back"
}
function pageTabPanelAttribute(tabAttribute){
const name=String(tabAttribute||"")
if(name==="data-tab")return "data-tab-panel"
return /^data-[a-z-]+-tab$/.test(name)?name.slice(0,-3)+"panel":""
}
function pageTransitionRoot(){
return document.documentElement
}
function pageTransitionMotion(){
return pageTransitionRoot().getAttribute("data-motion")==="reduce"?"reduce":"full"
}
function pageTransitionWebkit(){
const root=pageTransitionRoot()
return !!(root.classList&&root.classList.contains("engine-webkit"))
}
function pageTransitionClear(){
if(pageTransitionState.timer){clearTimeout(pageTransitionState.timer);pageTransitionState.timer=0}
document.querySelectorAll(".page.page-enter,.page.page-enter-fade,.page.page-leave").forEach((page)=>PAGE_TRANSITION_CLASSES.forEach((name)=>page.classList.remove(name)))
}
function pageTintRead(){
if(typeof LoyaPrefs!=="undefined")return LoyaPrefs.get(PAGE_TINT_KEY,false)===true
try{return localStorage.getItem(PAGE_TINT_KEY)==="on"}catch(_){return false}
}
function pageTintApply(){
const root=pageTransitionRoot()
if(pageTransitionState.tint)root.removeAttribute("data-page-tint")
else root.setAttribute("data-page-tint","off")
return pageTransitionState.tint
}
function pageTintSet(enabled){
pageTransitionState.tint=!!enabled
if(typeof LoyaPrefs!=="undefined")LoyaPrefs.set(PAGE_TINT_KEY,pageTransitionState.tint)
else try{localStorage.setItem(PAGE_TINT_KEY,pageTransitionState.tint?"on":"off")}catch(_){}
return pageTintApply()
}
function pageTintEnabled(){
return pageTransitionState.tint
}
function pageTransitionRun(key,now){
const previous=pageTransitionState.page
const time=typeof now==="number"?now:Date.now()
const plan=pageTransitionPlan({motion:pageTransitionMotion(),webkit:pageTransitionWebkit(),previous:previous,next:key,elapsed:time-pageTransitionState.changedAt})
pageTransitionState.page=key
pageTransitionState.changedAt=time
pageTransitionRoot().setAttribute("data-page-active",key)
pageTransitionClear()
if(plan==="none")return plan
const entering=document.querySelector('.page[data-page="'+key+'"]')
const leaving=document.querySelector('.page[data-page="'+previous+'"]')
if(!entering)return "none"
entering.classList.add(plan==="full"?"page-enter":"page-enter-fade")
if(plan==="full"&&leaving)leaving.classList.add("page-leave")
pageTransitionState.timer=setTimeout(()=>{pageTransitionState.timer=0;pageTransitionClear()},PAGE_TRANSITION_CLEAR_MS)
return plan
}
function pageTabAttribute(button){
const names=typeof button.getAttributeNames==="function"?button.getAttributeNames():[]
return names.find((name)=>!!pageTabPanelAttribute(name))||""
}
function pageTabOnClick(event){
if(pageTransitionMotion()==="reduce")return
const origin=event.target&&event.target.closest?event.target:null
const button=origin?origin.closest("button,[role=tab]"):null
const attribute=button?pageTabAttribute(button):""
if(!attribute||!button.parentElement)return
const tabs=Array.from(button.parentElement.children).filter((child)=>child.hasAttribute(attribute))
if(tabs.length<2)return
const direction=pageTabDirection(tabs.findIndex((tab)=>tab.classList.contains("active")||tab.getAttribute("aria-selected")==="true"),tabs.indexOf(button))
if(!direction)return
const scope=button.closest(".page")||document
const selector="["+pageTabPanelAttribute(attribute)+'="'+String(button.getAttribute(attribute)).replace(/["\\]/g,"")+'"]'
const name=pageTransitionWebkit()?"tab-slide-fade":"tab-slide-"+direction
requestAnimationFrame(()=>{
scope.querySelectorAll(selector).forEach((panel)=>{
if(!panel.offsetParent)return
PAGE_TAB_CLASSES.forEach((other)=>panel.classList.remove(other))
panel.classList.add(name)
setTimeout(()=>panel.classList.remove(name),PAGE_TRANSITION_CLEAR_MS)
})
})
}
function pageTransitionStart(){
if(pageTransitionState.bound)return
pageTransitionState.bound=true
pageTransitionState.tint=pageTintRead()
pageTintApply()
if(typeof LoyaPrefs!=="undefined")LoyaPrefs.subscribe((keys)=>{if(keys.indexOf(PAGE_TINT_KEY)<0)return;pageTransitionState.tint=pageTintRead();pageTintApply()})
document.addEventListener("click",pageTabOnClick,true)
}
if(typeof document!=="undefined"&&typeof document.addEventListener==="function")pageTransitionStart()
if(typeof module!=="undefined"&&module.exports)module.exports={PAGE_TRANSITION_MS,PAGE_TRANSITION_FAST_MS,pageTransitionPlan,pageTabDirection,pageTabPanelAttribute,pageTransitionRun,pageTintSet,pageTintEnabled,pageTransitionState}
