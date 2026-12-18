const LoyaDatePicker=(function(){
const core=()=>typeof LoyaDatePickerCore!=="undefined"?LoyaDatePickerCore:require("./date-picker-core.js")
const POPOVER_ID="datePickerPopover"
let state=null
function isDateInput(node){return !!node&&node.tagName==="INPUT"&&String(node.type||"").toLowerCase()==="date"}
function usable(input){return isDateInput(input)&&!input.disabled&&!input.readOnly&&!(input.closest&&input.closest("[data-native-date]"))}
function limits(input){return {min:input.min||"",max:input.max||""}}
function startDate(input){
const calendar=core()
const chosen=calendar.parse(input.value)
if(chosen)return chosen
return calendar.clampInto(calendar.fromTime(Date.now()),limits(input))
}
function isOpen(input){return !!state&&(!input||state.input===input)}
function close(refocus){
const popover=document.getElementById(POPOVER_ID)
if(popover)popover.remove()
document.removeEventListener("mousedown",onOutside,true)
document.removeEventListener("scroll",onScroll,true)
window.removeEventListener("keydown",onKey,true)
window.removeEventListener("resize",dismiss)
window.removeEventListener("blur",dismiss)
const input=state&&state.input
if(input){input.classList.remove("date-picker-open");input.removeEventListener("input",onTyped)}
state=null
if(refocus&&input&&typeof input.focus==="function")input.focus({preventScroll:true})
}
function dismiss(){close(false)}
function onOutside(event){
const popover=document.getElementById(POPOVER_ID)
if(!popover||popover.contains(event.target))return
if(state&&event.target===state.input)return
close(false)
}
function onScroll(event){
const popover=document.getElementById(POPOVER_ID)
if(popover&&event.target&&event.target.nodeType===1&&popover.contains(event.target))return
close(false)
}
function setValue(input,value){
if(input.value===value)return
input.value=value
input.dispatchEvent(new Event("input",{bubbles:true}))
input.dispatchEvent(new Event("change",{bubbles:true}))
}
function choose(date){
if(!state||!core().allowed(date,limits(state.input)))return
const input=state.input
close(true)
setValue(input,core().format(date))
}
function clearValue(){
if(!state)return
const input=state.input
close(true)
setValue(input,"")
}
function element(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined)node.textContent=text
return node
}
function control(className,label,title,action){
const node=element("button",className,label)
node.type="button"
if(title){node.title=title;node.setAttribute("aria-label",title)}
node.addEventListener("mousedown",(event)=>event.preventDefault())
node.addEventListener("click",(event)=>{event.preventDefault();event.stopPropagation();action()})
return node
}
function arrow(direction,title,action){
const node=control("date-picker-step",undefined,title,action)
node.appendChild(element("i","icon icon-arrow-"+direction))
return node
}
function shift(months){
if(!state)return
state.focus=core().addMonths(state.focus,months)
render()
}
function render(){
const popover=document.getElementById(POPOVER_ID)
if(!popover||!state)return
const calendar=core()
const bounds=limits(state.input)
const today=calendar.fromTime(Date.now())
popover.textContent=""
const head=element("div","date-picker-head")
const monthPart=element("div","date-picker-part")
monthPart.append(arrow("left","Previous month",()=>shift(-1)),element("span","date-picker-month",calendar.monthLabel(state.focus.month)),arrow("right","Next month",()=>shift(1)))
const yearPart=element("div","date-picker-part")
yearPart.append(arrow("left","Previous year",()=>shift(-12)),element("span","date-picker-year",String(state.focus.year)),arrow("right","Next year",()=>shift(12)))
head.append(monthPart,yearPart)
const days=element("div","date-picker-grid")
days.setAttribute("role","grid")
calendar.WEEKDAYS.forEach((name)=>days.appendChild(element("span","date-picker-weekday",name)))
calendar.grid(state.focus.year,state.focus.month).forEach((cell)=>{
const date={year:cell.year,month:cell.month,day:cell.day}
const classes=["date-picker-day"]
if(cell.outside)classes.push("is-outside")
if(calendar.same(date,today))classes.push("is-today")
if(calendar.same(date,state.selected))classes.push("is-selected")
if(calendar.same(date,state.focus))classes.push("is-focus")
const day=control(classes.join(" "),String(cell.day),calendar.longLabel(date),()=>choose(date))
day.dataset.date=calendar.format(date)
day.setAttribute("role","gridcell")
if(!calendar.allowed(date,bounds))day.disabled=true
days.appendChild(day)
})
const foot=element("div","date-picker-foot")
const todayButton=control("date-picker-action","Today","Pick today",()=>choose(today))
if(!calendar.allowed(today,bounds))todayButton.disabled=true
foot.appendChild(todayButton)
if(!state.input.required)foot.appendChild(control("date-picker-action","Clear","Clear the date",clearValue))
popover.append(head,days,foot)
}
function place(input,popover){
const rect=input.getBoundingClientRect()
const width=popover.offsetWidth,height=popover.offsetHeight
const left=Math.max(8,Math.min(rect.left,window.innerWidth-width-8))
const below=window.innerHeight-rect.bottom-6,above=rect.top-6
let top=below>=height||below>=above?rect.bottom+6:rect.top-height-6
top=Math.max(8,Math.min(top,window.innerHeight-height-8))
popover.style.left=Math.round(left)+"px"
popover.style.top=Math.round(top)+"px"
popover.style.visibility="visible"
}
function onTyped(){
if(!state)return
const typed=core().parse(state.input.value)
state.selected=typed
if(typed)state.focus=typed
render()
}
function onKey(event){
if(!state)return
if(event.key==="Escape"){event.preventDefault();event.stopImmediatePropagation();close(true);return}
if(event.key==="Tab"){close(false);return}
if(event.key==="Enter"){event.preventDefault();event.stopImmediatePropagation();choose(state.focus);return}
const next=core().moveByKey(state.focus,event.key,event.shiftKey)
if(!next)return
event.preventDefault()
event.stopImmediatePropagation()
state.focus=next
render()
}
function open(input){
close(false)
const calendar=core()
state={input,focus:startDate(input),selected:calendar.parse(input.value)}
const popover=element("div","date-picker glass-panel")
popover.id=POPOVER_ID
popover.setAttribute("role","dialog")
popover.setAttribute("aria-label","Choose a date")
popover.style.visibility="hidden"
document.body.appendChild(popover)
render()
place(input,popover)
input.classList.add("date-picker-open")
input.addEventListener("input",onTyped)
setTimeout(()=>{if(state&&state.input===input){document.addEventListener("mousedown",onOutside,true);document.addEventListener("scroll",onScroll,true)}},0)
window.addEventListener("keydown",onKey,true)
window.addEventListener("resize",dismiss)
window.addEventListener("blur",dismiss)
}
function onPress(event){
const input=event.target
if(event.button!==0||!usable(input))return
event.preventDefault()
if(typeof input.focus==="function")input.focus({preventScroll:true})
if(isOpen(input)){close(false);return}
open(input)
}
function onClick(event){if(usable(event.target))event.preventDefault()}
function onOpenKey(event){
const input=event.target
if(!usable(input)||isOpen(input))return
if((event.altKey&&(event.key==="ArrowDown"||event.key==="ArrowUp"))||event.key==="F4"){event.preventDefault();event.stopPropagation();open(input)}
}
function init(root){
const target=root||document
if(target.dataset&&target.dataset.datePickerReady)return
if(target.documentElement)target.documentElement.dataset.datePickerReady="1"
target.addEventListener("mousedown",onPress,true)
target.addEventListener("click",onClick,true)
target.addEventListener("keydown",onOpenKey,true)
}
return {init,open,close,isOpen,usable}
})()
function initDatePickers(){if(!document.documentElement.dataset.datePickerReady)LoyaDatePicker.init(document)}
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaDatePicker
