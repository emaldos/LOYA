const PROJECTS_TABS_MORE_LABEL="More"
const projectsTabsState={watching:false,frame:0,pressedWhileOpen:false}
function projectsTabsSplit(input){
const widths=(input&&input.widths||[]).map((width)=>Math.max(0,Number(width)||0))
const gap=Math.max(0,Number(input&&input.gap)||0),available=Number(input&&input.available)||0
const moreWidth=Math.max(0,Number(input&&input.moreWidth)||0),activeMoreWidth=Math.max(moreWidth,Number(input&&input.activeMoreWidth)||0)
const activeIndex=Number.isInteger(input&&input.activeIndex)?input.activeIndex:-1
const all={visible:widths.length,hidden:[]}
if(!widths.length||available<=0)return all
const total=widths.reduce((sum,width)=>sum+width,0)+gap*(widths.length-1)
if(total<=available)return all
for(let count=widths.length-1;count>=0;count--){
const used=widths.slice(0,count).reduce((sum,width)=>sum+width,0)+gap*count
const more=activeIndex>=count?activeMoreWidth:moreWidth
if(count===0||used+more<=available)return {visible:count,hidden:widths.map((_,index)=>index).slice(count)}
}
return all
}
function projectsTabsMoreState(labels,hidden,activeIndex){
const list=Array.isArray(hidden)?hidden:[]
if(!list.length)return {shown:false,active:false,label:PROJECTS_TABS_MORE_LABEL,title:"More project views"}
const active=list.indexOf(activeIndex)>=0
const name=active?String(labels[activeIndex]||""):""
return {shown:true,active:active&&!!name,label:name||PROJECTS_TABS_MORE_LABEL,title:name?name+", "+list.length+" more project views":list.length+" more project views"}
}
function projectsTabsParts(){
if(typeof document==="undefined")return null
const row=document.getElementById("projectsTabsRow"),tabs=document.getElementById("projectsTabs"),more=document.getElementById("projectsTabsMore")
if(!row||!tabs||!more)return null
return {row,tabs,more,bar:more.parentElement,label:more.querySelector(".pj-tabs-more-label"),buttons:Array.from(tabs.querySelectorAll("[data-tab]"))}
}
function projectsTabsLayout(){
const parts=projectsTabsParts()
if(!parts||!parts.label||!(parts.row.clientWidth>0))return null
const {row,tabs,more,bar,label,buttons}=parts
const labels=buttons.map((button)=>String(button.textContent||"").trim())
const activeIndex=buttons.findIndex((button)=>button.dataset.tab===projectsState.tab)
buttons.forEach((button)=>button.classList.remove("is-overflow"))
more.classList.remove("is-empty")
bar.classList.add("is-measuring")
label.textContent=PROJECTS_TABS_MORE_LABEL
const moreWidth=Math.ceil(more.getBoundingClientRect().width)
label.textContent=activeIndex>=0?labels[activeIndex]:PROJECTS_TABS_MORE_LABEL
const activeMoreWidth=Math.ceil(more.getBoundingClientRect().width)
const barStyle=getComputedStyle(bar)
const edges=["paddingLeft","paddingRight","borderLeftWidth","borderRightWidth"].reduce((sum,name)=>sum+(parseFloat(barStyle[name])||0),0)
const split=projectsTabsSplit({widths:buttons.map((button)=>Math.ceil(button.getBoundingClientRect().width)),gap:parseFloat(getComputedStyle(tabs).columnGap)||0,available:Math.floor(row.clientWidth-edges),moreWidth,activeMoreWidth,activeIndex})
const state=projectsTabsMoreState(labels,split.hidden,activeIndex)
bar.classList.remove("is-measuring")
buttons.forEach((button,index)=>button.classList.toggle("is-overflow",index>=split.visible))
more.classList.toggle("is-empty",!state.shown)
more.classList.toggle("is-on",state.active)
label.textContent=state.label
more.title=state.title
more.setAttribute("aria-label",state.title)
if(!state.shown&&more.getAttribute("aria-expanded")==="true"&&typeof closeContextMenu==="function")closeContextMenu()
return split
}
function projectsTabsSchedule(){
if(projectsTabsState.frame)return
projectsTabsState.frame=(typeof requestAnimationFrame==="function"?requestAnimationFrame:setTimeout)(()=>{projectsTabsState.frame=0;projectsTabsLayout()})
}
function projectsTabsFocusTarget(tab){
const parts=projectsTabsParts()
if(!parts)return null
const button=parts.buttons.find((item)=>item.dataset.tab===tab)
return button&&!button.classList.contains("is-overflow")?button:parts.more
}
function projectsTabsMenuItems(){
const parts=projectsTabsParts()
if(!parts)return []
return parts.buttons.filter((button)=>button.classList.contains("is-overflow")).map((button)=>({id:button.dataset.tab,label:String(button.textContent||"").trim(),active:button.dataset.tab===projectsState.tab}))
}
function projectsTabsOpenMenu(){
const parts=projectsTabsParts()
const items=projectsTabsMenuItems()
if(!parts||!items.length||typeof projectsMenuAt!=="function")return
const more=parts.more
projectsMenuAt(more,items.map((item)=>({label:item.label,fn:()=>Promise.resolve(projectsSwitchTab(item.id)).then(()=>{const target=projectsTabsFocusTarget(projectsState.tab);if(target)target.focus()})})))
const menu=document.querySelector("#appContextMenu.app-context-menu")
if(!menu)return
const entries=Array.from(menu.querySelectorAll(".app-context-menu-item"))
entries.forEach((entry,index)=>{const on=!!(items[index]&&items[index].active);entry.setAttribute("role","menuitemradio");entry.setAttribute("aria-checked",on?"true":"false");entry.classList.toggle("pj-tabs-menu-on",on)})
const current=entries.find((entry)=>entry.classList.contains("pj-tabs-menu-on"))
if(current)current.focus()
more.setAttribute("aria-expanded","true")
if(typeof MutationObserver!=="function"||!menu.parentNode)return
const observer=new MutationObserver(()=>{if(menu.isConnected)return;observer.disconnect();more.setAttribute("aria-expanded","false")})
observer.observe(menu.parentNode,{childList:true})
}
function projectsTabsWatch(){
const parts=projectsTabsParts()
if(!parts||projectsTabsState.watching)return
projectsTabsState.watching=true
const more=parts.more
more.addEventListener("pointerdown",()=>{projectsTabsState.pressedWhileOpen=more.getAttribute("aria-expanded")==="true"})
more.addEventListener("click",()=>{const wasOpen=projectsTabsState.pressedWhileOpen;projectsTabsState.pressedWhileOpen=false;if(wasOpen){if(typeof closeContextMenu==="function")closeContextMenu();return}projectsTabsOpenMenu()})
more.addEventListener("keydown",(event)=>{if(event.key!=="ArrowDown")return;event.preventDefault();event.stopPropagation();projectsTabsOpenMenu()})
if(typeof ResizeObserver==="function")new ResizeObserver(projectsTabsSchedule).observe(parts.row)
else window.addEventListener("resize",projectsTabsSchedule)
if(document.fonts&&document.fonts.ready&&typeof document.fonts.ready.then==="function")document.fonts.ready.then(projectsTabsSchedule)
projectsTabsSchedule()
}
if(typeof module!=="undefined"&&module.exports)module.exports={PROJECTS_TABS_MORE_LABEL,projectsTabsState,projectsTabsSplit,projectsTabsMoreState,projectsTabsLayout,projectsTabsFocusTarget,projectsTabsMenuItems,projectsTabsOpenMenu,projectsTabsWatch}
