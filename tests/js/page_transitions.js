const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","page-transitions.js")
const CSS=read("UI","css","transitions.css")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
function classList(){
const names=new Set()
return {add:(name)=>names.add(name),remove:(name)=>names.delete(name),contains:(name)=>names.has(name),toggle:(name,on)=>on?names.add(name):names.delete(name),list:()=>Array.from(names).sort()}
}
function world(options){
const settings=options||{}
const attributes={"data-motion":settings.motion||"full"}
const root={classList:classList(),getAttribute:(name)=>Object.prototype.hasOwnProperty.call(attributes,name)?attributes[name]:null,setAttribute:(name,value)=>{attributes[name]=String(value)},removeAttribute:(name)=>{delete attributes[name]}}
if(settings.webkit)root.classList.add("engine-webkit")
const pages={}
;["dashboard","notes","targets"].forEach((key)=>{pages[key]={dataset:{page:key},classList:classList()}})
const timers=[],listeners=[],stored={}
const document={documentElement:root,addEventListener:(type,handler,capture)=>listeners.push([type,capture]),querySelector:(selector)=>{const match=/data-page="([a-z]+)"/.exec(selector);return match?pages[match[1]]||null:null},querySelectorAll:()=>Object.values(pages).filter((page)=>["page-enter","page-enter-fade","page-leave"].some((name)=>page.classList.contains(name)))}
const context={document,console,Date,setTimeout:(handler,ms)=>{timers.push([handler,ms]);return timers.length},clearTimeout(){},requestAnimationFrame:(handler)=>handler(),localStorage:{getItem:(key)=>Object.prototype.hasOwnProperty.call(stored,key)?stored[key]:null,setItem:(key,value)=>{stored[key]=String(value)}}}
if(settings.stored)Object.assign(stored,settings.stored)
vm.createContext(context)
vm.runInContext(SOURCE,context)
return {context,root,pages,timers,listeners,attributes,stored}
}
const pure=world().context
eq("Motion: Reduce gives no transition",pure.pageTransitionPlan({motion:"reduce",previous:"notes",next:"targets",elapsed:5000}),"none")
eq("the first page appears at once",pure.pageTransitionPlan({motion:"full",previous:"",next:"dashboard",elapsed:5000}),"none")
eq("the same page again does nothing",pure.pageTransitionPlan({motion:"full",previous:"notes",next:"notes",elapsed:5000}),"none")
eq("fast switching stays instant",pure.pageTransitionPlan({motion:"full",previous:"notes",next:"targets",elapsed:120}),"none")
eq("WebKitGTK gets the plain fade",pure.pageTransitionPlan({motion:"full",webkit:true,previous:"notes",next:"targets",elapsed:5000}),"fade")
eq("the normal case is the cross fade with a rise",pure.pageTransitionPlan({motion:"full",previous:"notes",next:"targets",elapsed:5000}),"full")
eq("a tab to the right slides forward, to the left back",[pure.pageTabDirection(0,2),pure.pageTabDirection(3,1),pure.pageTabDirection(1,1),pure.pageTabDirection(-1,2)],["forward","back","",""])
eq("tab attributes map to their panel attributes",[pure.pageTabPanelAttribute("data-tab"),pure.pageTabPanelAttribute("data-intel-tab"),pure.pageTabPanelAttribute("data-page"),pure.pageTabPanelAttribute("data-tabs")],["data-tab-panel","data-intel-panel","",""])
const full=world()
eq("the first page only sets the page attribute",[full.context.pageTransitionRun("dashboard",1000),full.attributes["data-page-active"],full.pages.dashboard.classList.list()],["none","dashboard",[]])
eq("a later page change cross fades",[full.context.pageTransitionRun("notes",5000),full.attributes["data-page-active"],full.pages.notes.classList.list(),full.pages.dashboard.classList.list()],["full","notes",["page-enter"],["page-leave"]])
check("the classes are cleared by one timer just after the 160 ms",full.timers.length===1&&full.timers[0][1]>=160&&full.timers[0][1]<=300,full.timers.map((timer)=>timer[1]))
full.timers[0][0]()
eq("after the timer no page keeps a transition class",[full.pages.notes.classList.list(),full.pages.dashboard.classList.list()],[[],[]])
eq("a second change within 300 ms is instant and cleans up",[full.context.pageTransitionRun("targets",5100),full.pages.targets.classList.list(),full.pages.notes.classList.list(),full.attributes["data-page-active"]],["none",[],[],"targets"])
const reduced=world({motion:"reduce"})
reduced.context.pageTransitionRun("dashboard",1000)
eq("under Motion: Reduce no class is added",[reduced.context.pageTransitionRun("notes",9000),reduced.pages.notes.classList.list(),reduced.pages.dashboard.classList.list(),reduced.timers.length],["none",[],[],0])
const webkit=world({webkit:true})
webkit.context.pageTransitionRun("dashboard",1000)
eq("on WebKitGTK only the new page fades, the old one is not kept",[webkit.context.pageTransitionRun("notes",9000),webkit.pages.notes.classList.list(),webkit.pages.dashboard.classList.list()],["fade",["page-enter-fade"],[]])
eq("the page tint is off by default",[full.context.pageTintEnabled(),full.attributes["data-page-tint"]],[false,"off"])
eq("the switch turns the tint off with one attribute and remembers it",[full.context.pageTintSet(false),full.attributes["data-page-tint"],full.stored["loya.pageTint"]],[false,"off","off"])
eq("and on again",[full.context.pageTintSet(true),full.attributes["data-page-tint"],full.stored["loya.pageTint"]],[true,undefined,"on"])
eq("a saved off is read at start",[world({stored:{"loya.pageTint":"off"}}).attributes["data-page-tint"]],["off"])
eq("a saved on is read at start",[world({stored:{"loya.pageTint":"on"}}).attributes["data-page-tint"]],[undefined])
check("the main window starts with the tint off, so nothing flashes before the setting loads",/<html [^>]*data-page-tint="off"/.test(fs.readFileSync(path.join(__dirname,"..","..","UI","windows","main.html"),"utf8")))
check("sub tabs are watched by one delegated click listener",full.listeners.length===1&&full.listeners[0][0]==="click")
const app=read("UI","js","app.js")
check("goToPage calls the hook right after the page classes change, without waiting",/page\.classList\.toggle\("active",page\.dataset\.page===key\)\)\nif\(typeof pageTransitionRun==="function"\)pageTransitionRun\(key\)\n/.test(app))
check("the transition is 160 ms on opacity and transform only",/@keyframes page-enter\{from\{opacity:0;transform:translate3d\(0,12px,0\)\}to\{opacity:1;transform:none\}\}/.test(CSS)&&/\.page\.page-enter\{animation:page-enter 160ms/.test(CSS))
check("the leaving page takes no input",/\.page\.page-leave\{display:block;pointer-events:none;/.test(CSS))
check("Motion: Reduce turns the animations off in CSS too",/html\[data-motion="reduce"\] :is\(\.page\.page-enter,[^)]*\)\{animation:none\}/.test(CSS)&&/html\[data-motion="reduce"\] \.page\.page-leave\{display:none;animation:none\}/.test(CSS))
check("each tinted page has one color",["notes","commands","targets","tools","projects","chains","reporting","cve"].every((page)=>new RegExp('html\\[data-page-active="'+page+'"\\]\\{--page-tint-color:#[0-9a-f]{6}\\}').test(CSS)))
check("the tint switch clears the color",/html\[data-page-tint="off"\]\{--page-tint-color:initial\}/.test(CSS))
check("the dock has no tinted indicator",!/\.nav-indicator/.test(CSS))
check("focus mode dims the background and fades the chrome",/html\[data-focus-mode\] \.app-background\{opacity:0\.4\}/.test(CSS)&&/html\[data-focus-mode\] \.titlebar\{opacity:0\.3\}/.test(CSS))
const notes=read("UI","js","pages","notes.js")
check("focus mode holds the background engine while writing and lets go after",/if\(active\)engine\.hold\("focus"\)\nelse engine\.release\("focus"\)/.test(notes)&&/focusModeShowMood\(active\)/.test(notes))
;[["transitions.css",CSS],["appearance-presets.css",read("UI","css","appearance-presets.css")],["palette.css",read("UI","css","palette.css")],["notifications.css",read("UI","css","notifications.css")]].forEach(([name,text])=>{
check(name+" has no raw vw or vh",!text.replace(/calc\(\d+v[wh]\*var\(--ui-vu\)[^)]*\)/g,"").match(/\d(vw|vh)\b/))
check(name+" keeps one rule per line and no em or en dash",text.split("\n").every((line)=>!line||/^(@|[^{}]+\{.*\}$)/.test(line))&&!/[\u2013\u2014]/.test(text))
})
const main=read("UI","windows","main.html")
const sheets=Array.from(main.matchAll(/<link rel="stylesheet" href="\.\.\/css\/([^"]+)">/g)).map((match)=>match[1])
eq("glass.css stays last with the chains sheets right before it",sheets.slice(-4),["chains-fields.css","chains-icons.css","chains-studio.css","glass.css"])
check("the new sheets and scripts are loaded",sheets.includes("transitions.css")&&sheets.includes("appearance-presets.css")&&main.includes('<script src="../js/components/page-transitions.js"></script>')&&main.includes('<script src="../js/components/appearance-presets.js"></script>'))
check("the transition script loads before app.js",main.indexOf("components/page-transitions.js")<main.indexOf('js/app.js"'))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
