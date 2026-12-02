const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","ui-select.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function makeClassList(initial){
const names=new Set(initial)
return {add(name){names.add(name)},remove(name){names.delete(name)},contains(name){return names.has(name)}}
}
function setup(labels,options){
const settings=options||{}
const items=labels.map((label,index)=>{
const item={label,disabled:(settings.disabled||[]).indexOf(index)!==-1,clicked:0,scrolled:0,classList:makeClassList(["ui-select-popover-item"].concat(index===(settings.selected||0)?["active","is-active"]:[]))}
item.click=()=>{item.clicked++;state.popoverRemoved=true;trigger.classList.remove("open")}
item.scrollIntoView=()=>{item.scrolled++}
return item
})
const popover={
querySelectorAll(query){
if(query===".ui-select-popover-item")return items
if(query===".ui-select-popover-item.is-active")return items.filter((item)=>item.classList.contains("is-active"))
return []
},
querySelector(query){return this.querySelectorAll(query)[0]||null},
remove(){state.popoverRemoved=true},
}
const state={popoverRemoved:false,focused:0}
const trigger={classList:makeClassList(["ui-select-trigger","open"]),focus(){state.focused++}}
const document={
getElementById:(id)=>id==="uiSelectPopover"&&!state.popoverRemoved?popover:null,
querySelector:(query)=>query===".ui-select-trigger.open"&&trigger.classList.contains("open")?trigger:null,
addEventListener(){},removeEventListener(){},
}
const window={addEventListener(){},removeEventListener(){}}
const api=new Function("document","window",source+";return {uiSelectKey}")(document,window)
const press=(key)=>{
const event={key,prevented:0,stopped:0,preventDefault(){event.prevented++},stopImmediatePropagation(){event.stopped++}}
api.uiSelectKey(event)
return event
}
const activeLabel=()=>{const active=items.find((item)=>item.classList.contains("is-active"));return active?active.label:null}
return {items,state,trigger,press,activeLabel}
}
{
const view=setup(["One","Two","Three","Four"])
let event=view.press("ArrowDown")
check("ArrowDown moves the active item to the next option",view.activeLabel()==="Two",view.activeLabel())
check("ArrowDown is kept from the page and the modal",event.prevented===1&&event.stopped===1)
check("the new active item scrolls into view",view.items[1].scrolled===1)
view.press("ArrowDown")
view.press("ArrowDown")
view.press("ArrowDown")
check("ArrowDown stops at the last option",view.activeLabel()==="Four",view.activeLabel())
view.press("ArrowUp")
check("ArrowUp moves back one option",view.activeLabel()==="Three",view.activeLabel())
view.press("Home")
check("Home jumps to the first option",view.activeLabel()==="One",view.activeLabel())
view.press("ArrowUp")
check("ArrowUp stops at the first option",view.activeLabel()==="One",view.activeLabel())
view.press("End")
check("End jumps to the last option",view.activeLabel()==="Four",view.activeLabel())
check("only one item is active",view.items.filter((item)=>item.classList.contains("is-active")).length===1)
event=view.press("Enter")
check("Enter picks the active option",view.items[3].clicked===1)
check("Enter closes the list and refocuses the trigger",view.state.popoverRemoved&&view.state.focused===1&&!view.trigger.classList.contains("open"))
check("Enter is kept from the modal underneath",event.prevented===1&&event.stopped===1)
}
{
const view=setup(["One","Off","Three"],{disabled:[1]})
view.press("ArrowDown")
check("disabled options are skipped",view.activeLabel()==="Three",view.activeLabel())
}
{
const view=setup(["One","Two"])
const event=view.press("Tab")
check("Tab closes the list and refocuses the trigger",view.state.popoverRemoved&&view.state.focused===1)
check("Tab keeps its default so focus moves on from the trigger",event.prevented===0)
}
{
const view=setup(["One","Two"])
const event=view.press("Escape")
check("Escape closes the list and refocuses the trigger",view.state.popoverRemoved&&view.state.focused===1&&event.prevented===1)
check("Escape does not pick an option",view.items.every((item)=>item.clicked===0))
}
{
const view=setup(["One","Two"])
const event=view.press("a")
check("other keys are left alone",!view.state.popoverRemoved&&event.prevented===0&&view.activeLabel()==="One")
}
check("the selected option starts as the active item",/opt\.selected\?" active is-active":""/.test(source))
check("opening focuses the trigger so WebKitGTK keeps the keys on it",/trigger\.focus\(\{preventScroll:true\}\)/.test(source))
check("ArrowDown or ArrowUp on a closed trigger opens the list",/trigger\.addEventListener\("keydown"/.test(source))
const css=fs.readFileSync(path.join(ROOT,"UI","css","components.css"),"utf8")
check("the active item has a visible style from theme tokens",/\.ui-select-popover-item\.is-active\{[^}]*var\(--accent-a\)/.test(css))
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
