const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const MAIN=read("UI","windows","main.html")
const SOURCE=read("UI","js","components","look-switcher.js")
const CSS=read("UI","css","look-switcher.css")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function makeElement(tag){
const node={tag,children:[],attributes:{},classes:new Set(),style:{props:{},setProperty(name,value){this.props[name]=value}},listeners:{},textContent:"",title:"",type:""}
Object.defineProperty(node,"className",{get(){return Array.from(node.classes).join(" ")},set(value){node.classes=new Set(String(value).split(/\s+/).filter(Boolean))}})
node.setAttribute=(name,value)=>{node.attributes[name]=String(value)}
node.getAttribute=(name)=>Object.prototype.hasOwnProperty.call(node.attributes,name)?node.attributes[name]:null
node.append=(...items)=>items.forEach((item)=>node.children.push(item))
node.appendChild=(item)=>{node.children.push(item);return item}
node.addEventListener=(type,handler)=>{node.listeners[type]=handler}
return node
}
global.document={readyState:"complete",createElement:makeElement,getElementById:()=>null,addEventListener:()=>{},removeEventListener:()=>{}}
const Look=require("../../UI/js/components/look-switcher.js")
const preset={id:"aurora-night",name:"Aurora Night",hint:"Dark glass",accent:{a:"#6366f1",b:"#8b5cf6"}}
const item=Look.lookSwitcherItem(preset,"aurora-night")
check("an item names the preset",item.children[1].children[0].textContent==="Aurora Night")
check("the active preset is checked",item.classes.has("is-active")&&item.attributes["aria-checked"]==="true")
const other=Look.lookSwitcherItem(preset,"kali-calm")
check("another preset is not checked",!other.classes.has("is-active")&&other.attributes["aria-checked"]==="false")
check("the swatch takes the preset accents through custom properties",item.children[0].style.props["--look-a"]==="#6366f1"&&item.children[0].style.props["--look-b"]==="#8b5cf6")
check("a click applies the preset",typeof item.listeners.click==="function")
check("without presets the list is empty",Array.isArray(Look.lookSwitcherPresets())&&Look.lookSwitcherPresets().length===0)
const panic=MAIN.indexOf('id="btnPanicLock"'),look=MAIN.indexOf('id="btnLookSwitch"'),bell=MAIN.indexOf('id="btnToastHistory"')
check("the look button sits right after the panic lock",panic>0&&look>panic&&look<bell)
check("the look button opens a menu",/id="btnLookSwitch"[^>]*aria-haspopup="menu"/.test(MAIN))
check("the script loads after the appearance presets",MAIN.indexOf("look-switcher.js")>MAIN.indexOf("appearance-presets.js"))
check("the stylesheet loads before glass.css",MAIN.indexOf("look-switcher.css")>0&&MAIN.indexOf("look-switcher.css")<MAIN.indexOf("glass.css"))
check("the look switcher reuses the preset apply and undo",/appearancePresetApply\(id\)/.test(SOURCE)&&!/bridgeCall\(/.test(SOURCE))
check("Escape and an outside click close the menu",/event\.key!=="Escape"/.test(SOURCE)&&/addEventListener\("mousedown",lookSwitcherOutside,true\)/.test(SOURCE))
check("the icon is local",/url\(\.\.\/\.\.\/Assets\/icons\/color\.svg\)/.test(CSS)&&!/https?:/.test(CSS))
check("look-switcher.css has no raw viewport units",!/\d(vw|vh)\b/.test(CSS.replace(/calc\([^()]*\*var\(--ui-vu\)[^()]*\)/g,"")))
console.log("look_switcher: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
