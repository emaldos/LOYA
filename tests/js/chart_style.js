const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","chart-style.js")
const CSS=read("UI","css","charts.css")
const MAIN=read("UI","windows","main.html")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function makeElement(tag,attributes,rect){
const classes=new Set()
const node={tagName:tag,attributes:Object.assign({},attributes||{}),children:[],textContent:"",offsetWidth:120,offsetHeight:26,
style:{values:{},setProperty(name,value){this.values[name]=value}},
classList:{add:(name)=>classes.add(name),remove:(name)=>classes.delete(name),contains:(name)=>classes.has(name),toggle:(name,on)=>on?classes.add(name):classes.delete(name)},
getAttribute(name){return Object.prototype.hasOwnProperty.call(this.attributes,name)?this.attributes[name]:null},
setAttribute(name,value){this.attributes[name]=String(value)},
removeAttribute(name){delete this.attributes[name]},
appendChild(child){this.children.push(child);return child},
closest(){return this.chart?this:null},
getBoundingClientRect(){return rect||{left:300,top:200,width:20,height:20}}}
Object.defineProperty(node,"className",{get:()=>Array.from(classes).join(" "),set:(text)=>{classes.clear();String(text).split(/\s+/).filter(Boolean).forEach((name)=>classes.add(name))}})
return node
}
function environment(options){
const settings=options||{}
const listeners={document:{},window:{}}
const attributes={"data-motion":settings.motion||"full"}
const body=makeElement("body")
const document={documentElement:{getAttribute:(name)=>attributes[name]||null},body,createElement:(tag)=>makeElement(tag),addEventListener:(type,handler)=>{(listeners.document[type]=listeners.document[type]||[]).push(handler)}}
const window={innerWidth:1000,innerHeight:700,addEventListener:(type,handler)=>{(listeners.window[type]=listeners.window[type]||[]).push(handler)}}
const context={module:{exports:{}},document,window}
vm.createContext(context)
vm.runInContext(SOURCE,context)
return {C:context.module.exports,listeners,body}
}
const headless={module:{exports:{}}}
vm.createContext(headless)
vm.runInContext(SOURCE,headless)
const H=headless.module.exports
check("loads without a document",typeof H.sparkline==="function")
check("numbers are cleaned",JSON.stringify(H.numbers([1,"2",null,-4,"x",NaN,Infinity]))==="[1,2,0,0,0,0,0]"&&H.numbers(null).length===0)
check("fewer than two values draw nothing",H.sparkline([])===""&&H.sparkline([5])===""&&H.sparkline(null)==="")
const points=H.points([0,5,10],100,28,3)
check("points span the box with padding",JSON.stringify(points)==="[[0,25],[50,14],[100,3]]",JSON.stringify(points))
check("a flat zero series sits on the base line",H.points([0,0,0],100,28,3).every((point)=>point[1]===25))
const svg=H.sparkline([1,4,2,8],{className:"dash-spark",lineClassName:"dash-spark-line"})
check("svg keeps the page class and adds the shared one",svg.indexOf('<svg class="dash-spark chart-spark" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">')===0,svg.slice(0,120))
const id=(/<linearGradient id="(chartFill\d+)"/.exec(svg)||[])[1]
check("gradient fill under the line",!!id&&svg.indexOf('<polygon class="chart-area" fill="url(#'+id+')"')!==-1&&svg.indexOf('class="chart-stop-top"')!==-1&&svg.indexOf('class="chart-stop-bottom"')!==-1)
check("line, glow and glowing end point",svg.indexOf('class="chart-line-glow"')!==-1&&svg.indexOf('class="dash-spark-line chart-line"')!==-1&&svg.indexOf('class="chart-end-halo" points="100,3 100.01,3"')!==-1&&svg.indexOf('class="chart-end" points="100,3 100.01,3"')!==-1)
check("no inline style and no script",svg.indexOf("style=")===-1&&svg.indexOf("<script")===-1)
const second=H.sparkline([1,2])
check("every chart has its own gradient id",(/id="(chartFill\d+)"/.exec(second)||[])[1]!==id)
check("class names are escaped",H.sparkline([1,2],{className:'a"><b'}).indexOf('"><b')===-1)
const live=environment()
const first=live.C.sparkline([1,2,3],{key:"k"})
const again=live.C.sparkline([1,2,3],{key:"k"})
check("draws in once per key",first.indexOf("chart-draw")!==-1&&again.indexOf("chart-draw")===-1)
check("no draw in without a key",live.C.sparkline([1,2,3]).indexOf("chart-draw")===-1)
const calm=environment({motion:"reduce"})
check("no draw in under Motion Reduce",calm.C.sparkline([1,2,3],{key:"k"}).indexOf("chart-draw")===-1)
const spot=H.place({left:300,top:200,width:20,height:20},{width:120,height:26},{width:1000,height:700})
check("tooltip sits centred above",spot.left===250&&spot.top===166&&spot.below===false,JSON.stringify(spot))
const low=H.place({left:2,top:10,width:20,height:20},{width:120,height:26},{width:1000,height:700})
check("tooltip flips below and stays on screen",low.left===4&&low.top===38&&low.below===true,JSON.stringify(low))
check("tooltip stays inside the right edge",H.place({left:990,top:200,width:8,height:8},{width:120,height:26},{width:1000,height:700}).left===876)
check("one delegated hover listener, no pointermove",(live.listeners.document.mouseover||[]).length===1&&!live.listeners.document.pointermove&&!live.listeners.document.mousemove)
live.C.wire()
check("wiring twice adds nothing",live.listeners.document.mouseover.length===1)
const cell=makeElement("span",{title:"Mon: 4 actions"})
cell.chart=true
live.listeners.document.mouseover[0]({target:cell})
const tip=live.body.children[0]
check("hover shows the styled tooltip",!!tip&&tip.className.indexOf("chart-tip")!==-1&&tip.classList.contains("is-shown")&&tip.textContent==="Mon: 4 actions"&&tip.attributes.role==="tooltip")
check("the native title is parked while shown",cell.getAttribute("title")===null)
check("position goes through CSS variables",tip.style.values["--chart-tip-x"]==="250px"&&tip.style.values["--chart-tip-y"]==="166px")
live.listeners.document.mouseover[0]({target:makeElement("div")})
check("leaving hides it and restores the title",!tip.classList.contains("is-shown")&&cell.getAttribute("title")==="Mon: 4 actions")
const marked=makeElement("span",{"data-chart-tip":"Custom"})
marked.chart=true
live.listeners.document.mouseover[0]({target:marked})
check("data-chart-tip works without a title",tip.textContent==="Custom"&&live.body.children.length===1)
live.listeners.window.blur[0]()
check("window blur hides it",!tip.classList.contains("is-shown"))
check("no timers, frames or bridge calls",!/setTimeout|setInterval|requestAnimationFrame|pywebview/.test(SOURCE))
const lines=CSS.split("\n").filter(Boolean)
check("one rule per line",lines.every((line)=>/^(@|[.:a-z\[])/i.test(line)&&line.trim().endsWith("}")))
check("no comments, no remote address, no raw viewport units",CSS.indexOf("/*")===-1&&!/https?:/.test(CSS)&&!/\d(vw|vh)\b(?!\*)/.test(CSS))
check("no backdrop filter",CSS.indexOf("backdrop-filter")===-1)
const keyframes=lines.filter((line)=>line.startsWith("@keyframes"))
check("animations use transform and opacity only",keyframes.length===3&&keyframes.every((line)=>(line.match(/[{;]\s*([a-z-]+):/g)||[]).every((item)=>/(transform|opacity):$/.test(item))))
check("shared variables",["--chart-line","--chart-fill-top","--chart-fill-bottom","--chart-end-size","--chart-halo-size","--chart-track","--chart-grid","--chart-axis-ink","--chart-axis-size","--chart-bar-radius","--chart-sheen","--chart-tip-fill","--chart-tip-shadow"].every((name)=>CSS.indexOf(name+":")!==-1))
check("light theme has its own values",/\[data-theme="light"\]\{[^}]*--chart-fill-top:/.test(CSS))
check("rounded bars everywhere",CSS.indexOf(".rpg-bar-fill,.dash-meter-fill,.chh-gantt-bar,.pj-phase-fill{border-radius:var(--chart-bar-radius)}")!==-1&&CSS.indexOf(".dash-bar-seg{border-radius:var(--chart-bar-radius)}")!==-1)
check("consistent axes",CSS.indexOf(".dash-col-label,.dash-heat-foot,.rpg-bar-label,.chh-gantt-label{font-size:var(--chart-axis-size);color:var(--chart-axis-ink)")!==-1)
check("dashboard card accents reach the charts",CSS.indexOf("--chart-line:var(--dash-accent,var(--accent-a))")!==-1)
check("complete under Motion Reduce",CSS.indexOf('html[data-motion="reduce"] :is(.chart-draw :is(.chart-area,.chart-line,.chart-line-glow,.chart-end,.chart-end-halo),.rpg-bar-fill){animation:none}')!==-1&&CSS.indexOf('html[data-motion="reduce"] .chart-tip{transition:none}')!==-1)
check("tooltip is a solid floating surface",/\.chart-tip\{[^}]*position:fixed[^}]*background:var\(--chart-tip-fill\)[^}]*pointer-events:none/.test(CSS))
check("stylesheet and script are linked once",MAIN.split('href="../css/charts.css"').length===2&&MAIN.split('src="../js/components/chart-style.js"').length===2)
check("charts.css loads after the page sheets and before glass.css",MAIN.indexOf("css/charts.css")>MAIN.indexOf("css/pages/dashboard_more.css")&&MAIN.indexOf("css/charts.css")>MAIN.indexOf("css/chains-history.css")&&MAIN.indexOf("css/charts.css")<MAIN.indexOf("css/glass.css"))
check("the helper loads before the dashboard cards",MAIN.indexOf("components/chart-style.js")<MAIN.indexOf("components/card.js"))
const CARD=read("UI","js","components","card.js")
check("dashboard sparklines use the helper with a fallback",CARD.indexOf('if(typeof ChartStyle!=="undefined")return ChartStyle.sparkline(series,{className:"dash-spark",lineClassName:"dash-spark-line"')!==-1&&CARD.indexOf('<polyline class="dash-spark-line"')!==-1)
console.log("chart_style: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
