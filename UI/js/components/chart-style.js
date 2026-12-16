const ChartStyle=(()=>{
const TIP_SELECTOR=".dash-heat-strip .dash-heat-cell[title],.dash-bar-seg[title],.dash-col[title],[data-chart-tip]"
const TIP_GAP=8
const state={serial:0,drawn:new Set(),wired:false,tip:null,owner:null,title:""}
function root(){return typeof document!=="undefined"?document.documentElement:null}
function reduced(){const html=root();return !!(html&&html.getAttribute("data-motion")==="reduce")}
function escapeText(text){return String(text===null||text===undefined?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function numbers(series){return (Array.isArray(series)?series:[]).map((value)=>{const number=Number(value);return Number.isFinite(number)&&number>0?number:0})}
function points(series,width,height,pad){
const values=numbers(series)
if(values.length<2)return []
const top=Math.max(1,...values)
const step=width/(values.length-1)
return values.map((value,index)=>[Number((index*step).toFixed(2)),Number((height-pad-(value/top)*(height-pad*2)).toFixed(2))])
}
function firstDraw(key){
if(!key||reduced()||state.drawn.has(key))return false
state.drawn.add(key)
return true
}
function sparkline(series,options){
const settings=options||{}
const width=Number(settings.width)||100,height=Number(settings.height)||28
const list=points(series,width,height,Number(settings.pad)||3)
if(!list.length)return ""
const id="chartFill"+(++state.serial)
const text=list.map((point)=>point[0]+","+point[1]).join(" ")
const last=list[list.length-1]
const end=last[0]+","+last[1]+" "+(last[0]+0.01)+","+last[1]
const classes=[settings.className||"","chart-spark",firstDraw(settings.key)?"chart-draw":""].filter(Boolean).join(" ")
return '<svg class="'+escapeText(classes)+'" viewBox="0 0 '+width+" "+height+'" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="'+id+'" x1="0" y1="0" x2="0" y2="1"><stop class="chart-stop-top" offset="0"></stop><stop class="chart-stop-bottom" offset="1"></stop></linearGradient></defs><polygon class="chart-area" fill="url(#'+id+')" points="0,'+height+" "+text+" "+width+","+height+'"></polygon><polyline class="chart-line-glow" points="'+text+'"></polyline><polyline class="'+escapeText(((settings.lineClassName||"")+" chart-line").trim())+'" points="'+text+'"></polyline><polyline class="chart-end-halo" points="'+end+'"></polyline><polyline class="chart-end" points="'+end+'"></polyline></svg>'
}
function tipText(element){return element.getAttribute("data-chart-tip")||element.getAttribute("title")||""}
function place(rect,size,view){
const left=Math.min(Math.max(4,rect.left+rect.width/2-size.width/2),Math.max(4,view.width-size.width-4))
const above=rect.top-size.height-TIP_GAP
return {left:Math.round(left),top:Math.round(above>=4?above:rect.top+rect.height+TIP_GAP),below:above<4}
}
function hide(){
if(state.owner&&state.title){state.owner.setAttribute("title",state.title)}
state.owner=null
state.title=""
if(state.tip)state.tip.classList.remove("is-shown")
}
function show(element){
const text=tipText(element)
if(!text)return
if(!state.tip){
state.tip=document.createElement("div")
state.tip.className="chart-tip"
state.tip.setAttribute("role","tooltip")
document.body.appendChild(state.tip)
}
hide()
state.owner=element
state.title=element.getAttribute("title")||""
if(state.title)element.removeAttribute("title")
state.tip.textContent=text
const spot=place(element.getBoundingClientRect(),{width:state.tip.offsetWidth,height:state.tip.offsetHeight},{width:window.innerWidth,height:window.innerHeight})
state.tip.style.setProperty("--chart-tip-x",spot.left+"px")
state.tip.style.setProperty("--chart-tip-y",spot.top+"px")
state.tip.classList.toggle("is-below",spot.below)
state.tip.classList.add("is-shown")
}
function wire(){
if(state.wired||typeof document==="undefined")return
state.wired=true
document.addEventListener("mouseover",(event)=>{
const target=event.target&&typeof event.target.closest==="function"?event.target.closest(TIP_SELECTOR):null
if(target===state.owner)return
if(target)show(target)
else if(state.owner)hide()
})
document.addEventListener("scroll",()=>{if(state.owner)hide()},true)
window.addEventListener("blur",hide)
}
wire()
return {TIP_SELECTOR,numbers,points,sparkline,firstDraw,place,show,hide,wire}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=ChartStyle
