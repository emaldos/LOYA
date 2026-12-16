const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","micro.js")
const CSS=read("UI","css","micro.css")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function matchesOne(node,selector){
const wanted=/^\[data-fx~="([a-z]+)"\]$/.exec(selector.trim())
if(!wanted)return false
return String(node.attributes["data-fx"]||"").split(/\s+/).indexOf(wanted[1])!==-1
}
function makeElement(tag,attributes,rect){
const classes=new Set()
const node={tagName:tag,attributes:Object.assign({},attributes||{}),children:[],parentNode:null,isConnected:true,dataset:{},textContent:"",disabled:false,offsetWidth:10,
style:{values:{},transform:"",setProperty(name,value){this.values[name]=value},removeProperty(name){delete this.values[name]}},
classList:{add:(...names)=>names.forEach((name)=>classes.add(name)),remove:(...names)=>names.forEach((name)=>classes.delete(name)),contains:(name)=>classes.has(name),toggle:(name,on)=>on?classes.add(name):classes.delete(name)},
classes,
getAttribute(name){return Object.prototype.hasOwnProperty.call(this.attributes,name)?this.attributes[name]:null},
setAttribute(name,value){this.attributes[name]=String(value)},
appendChild(child){if(child.parentNode)child.parentNode.removeChild(child);child.parentNode=this;this.children.push(child);return child},
removeChild(child){this.children=this.children.filter((item)=>item!==child);child.parentNode=null;return child},
matches(selector){return selector.split(",").some((part)=>matchesOne(this,part))},
closest(selector){let at=this;while(at){if(at.matches&&at.matches(selector))return at;at=at.parentNode}return null},
querySelectorAll(selector){const found=[];const walk=(item)=>item.children.forEach((child)=>{if(child.matches&&child.matches(selector))found.push(child);walk(child)});walk(this);return found},
rectCalls:0,
getBoundingClientRect(){this.rectCalls++;return rect||{left:0,top:0,width:200,height:100}}}
Object.defineProperty(node,"className",{get:()=>Array.from(classes).join(" "),set:(text)=>{classes.clear();String(text).split(/\s+/).filter(Boolean).forEach((name)=>classes.add(name))}})
return node
}
function environment(options){
const settings=options||{}
const frames=[],timers=[],listeners={document:{},window:{}},observed=[]
const rootClasses=new Set(settings.classes||[])
const rootAttributes=Object.assign({"data-motion":"full"},settings.attributes||{})
const root={getAttribute:(name)=>Object.prototype.hasOwnProperty.call(rootAttributes,name)?rootAttributes[name]:null,setAttribute:(name,value)=>{rootAttributes[name]=value},classList:{contains:(name)=>rootClasses.has(name),add:(name)=>rootClasses.add(name),remove:(name)=>rootClasses.delete(name)}}
const body=makeElement("body")
const document={documentElement:root,readyState:"complete",body,createElement:(tag)=>makeElement(tag),addEventListener:(type,handler)=>{(listeners.document[type]=listeners.document[type]||[]).push(handler)},querySelectorAll:(selector)=>body.querySelectorAll(selector)}
const window={addEventListener:(type,handler)=>{(listeners.window[type]=listeners.window[type]||[]).push(handler)}}
let observerCallback=null
function Observer(callback){observerCallback=callback}
Observer.prototype.observe=function(node){observed.push(node)}
Observer.prototype.unobserve=function(node){const at=observed.indexOf(node);if(at!==-1)observed.splice(at,1)}
let clock=0
const context={console,document,window,Math,Date,Number,String,Array,Map,Set,parseInt,performance:{now:()=>clock},requestAnimationFrame:(callback)=>{frames.push(callback);return frames.length},setTimeout:(callback,delay)=>{timers.push({callback,delay});return timers.length},clearTimeout:()=>{},module:{exports:{}}}
if(settings.observer!==false)context.IntersectionObserver=Observer
vm.createContext(context)
vm.runInContext(SOURCE,context,{filename:"micro.js"})
const kit=context.module.exports
return {kit,root,rootClasses,rootAttributes,body,frames,timers,listeners,observed,document,
runFrames:(advance)=>{let guard=0;while(frames.length&&guard++<400){clock+=advance===undefined?16:advance;frames.shift()(clock)}},
runTimers:()=>{while(timers.length)timers.shift().callback()},
fire:(type,event)=>(listeners.document[type]||[]).forEach((handler)=>handler(Object.assign({type},event))),
intersect:(nodes)=>observerCallback(nodes.map((target)=>({target,isIntersecting:true})))}
}
const plain=environment()
const kit=plain.kit
check("parse reads a number with a prefix and suffix",JSON.stringify(kit.parse("+1,204 new"))===JSON.stringify({prefix:"+",value:1204,suffix:" new"}))
check("parse refuses text with no number",kit.parse("none")===null&&kit.parse("")===null&&kit.parse(null)===null)
check("parse accepts a plain zero",kit.parse(0).value===0)
check("tilt stays inside 3 to 5 degrees",kit.TILT_MAX>=3&&kit.TILT_MAX<=5)
const corner=kit.tiltAngles({left:0,top:0,width:200,height:100},{x:200,y:0})
check("tilt leans toward the pointer",corner.x===kit.TILT_MAX&&corner.y===kit.TILT_MAX,JSON.stringify(corner))
const middle=kit.tiltAngles({left:0,top:0,width:200,height:100},{x:100,y:50})
check("tilt is flat in the middle",middle.x===0&&middle.y===0)
const outside=kit.tiltAngles({left:0,top:0,width:200,height:100},{x:900,y:900})
check("tilt is clamped outside the card",Math.abs(outside.x)<=kit.TILT_MAX&&Math.abs(outside.y)<=kit.TILT_MAX)
check("tilt of an empty box is flat",kit.tiltAngles({left:0,top:0,width:0,height:0},{x:1,y:1}).x===0)
check("count value starts, ends and eases",kit.countValue(0,100,0)===0&&kit.countValue(0,100,1)===100&&kit.countValue(0,100,0.5)>50)
check("count up runs at most 800 ms",kit.COUNT_MS<=800)
check("one handler serves every pointer event",plain.listeners.document.pointermove.length===1&&plain.listeners.document.pointerdown.length===1&&plain.listeners.document.pointermove[0]===plain.listeners.document.pointerdown[0]&&plain.listeners.document.pointermove[0]===plain.listeners.document.pointerout[0])
check("init runs once",kit.init()===false&&plain.listeners.document.pointermove.length===1)
check("the root is marked ready",plain.rootClasses.has("fx-ready"))
const card=makeElement("section",{"data-fx":"tilt glow"})
const inner=makeElement("span")
card.appendChild(inner)
plain.body.appendChild(card)
plain.fire("pointermove",{target:inner,clientX:180,clientY:10,pointerType:"mouse"})
check("a move schedules one frame",plain.frames.length===1)
plain.fire("pointermove",{target:inner,clientX:190,clientY:10,pointerType:"mouse"})
check("moves are coalesced into that frame",plain.frames.length===1)
plain.runFrames()
check("tilt writes CSS variables on the hovered card",card.classes.has("fx-live")&&/deg$/.test(card.style.values["--fx-tilt-x"])&&/deg$/.test(card.style.values["--fx-tilt-y"]),JSON.stringify(card.style.values))
check("tilt settles on the goal angle",parseFloat(card.style.values["--fx-tilt-y"])>3&&parseFloat(card.style.values["--fx-tilt-y"])<=kit.TILT_MAX,card.style.values["--fx-tilt-y"])
const layer=card.children.find((child)=>child.classes.has("fx-glow-layer"))
check("pointer glow adds one layer moved with transform",!!layer&&layer.classes.has("is-on")&&/^translate3d\(/.test(layer.children[0].style.transform)&&layer.attributes["aria-hidden"]==="true")
check("the frame loop stops when the tilt has settled",plain.frames.length===0)
const other=makeElement("section",{"data-fx":"tilt glow"})
plain.body.appendChild(other)
plain.fire("pointermove",{target:other,clientX:20,clientY:20,pointerType:"mouse"})
plain.runFrames()
check("only one card is live at a time",!card.classes.has("fx-live")&&other.classes.has("fx-live")&&card.style.values["--fx-tilt-x"]===undefined)
check("the glow layer moves to the new card",other.children.indexOf(layer)!==-1&&card.children.indexOf(layer)===-1)
plain.fire("pointermove",{target:plain.body,clientX:5,clientY:5,pointerType:"mouse"})
plain.runTimers()
check("leaving clears the tilt and removes the layer",!other.classes.has("fx-live")&&layer.parentNode===null)
const editing=makeElement("section",{"data-fx":"tilt"})
editing.classList.add("editing")
plain.body.appendChild(editing)
plain.fire("pointermove",{target:editing,clientX:20,clientY:20,pointerType:"mouse"})
plain.runFrames()
check("a card being edited does not tilt",!editing.classes.has("fx-live"))
plain.fire("pointermove",{target:card,clientX:20,clientY:20,pointerType:"touch"})
plain.runFrames()
check("touch does not tilt",!card.classes.has("fx-live"))
const button=makeElement("button",{"data-fx":"ripple"})
plain.body.appendChild(button)
plain.fire("pointerdown",{target:button,clientX:30,clientY:30,button:0})
const wave=button.children.find((child)=>child.classes.has("fx-ripple-layer"))
check("a press adds a ripple",!!wave&&wave.children[0].classes.has("fx-ripple")&&/px$/.test(wave.children[0].style.width))
plain.runTimers()
check("the ripple removes itself",button.children.length===0)
plain.fire("pointerdown",{target:button,clientX:30,clientY:30,button:2})
check("a secondary button press gives no ripple",button.children.length===0)
button.disabled=true
plain.fire("pointerdown",{target:button,clientX:30,clientY:30,button:0})
check("a disabled button gives no ripple",button.children.length===0)
const number=makeElement("span",{"data-fx":"count","data-fx-key":"t.jobs"})
number.textContent="40"
plain.body.appendChild(number)
kit.scan(plain.body)
check("count up starts from zero",number.textContent==="0"&&number.dataset.counting==="1",number.textContent)
plain.runFrames(100)
check("count up ends on the real value",number.textContent==="40"&&number.dataset.counting===undefined,number.textContent)
kit.scan(plain.body)
check("a counted node is not counted twice",plain.frames.length===0&&number.textContent==="40")
const again=makeElement("span",{"data-fx":"count","data-fx-key":"t.jobs"})
again.textContent="40"
plain.body.appendChild(again)
kit.scan(plain.body)
check("a rebuilt node with the same value does not replay",plain.frames.length===0&&again.textContent==="40")
const changed=makeElement("span",{"data-fx":"count","data-fx-key":"t.jobs"})
changed.textContent="55 jobs"
plain.body.appendChild(changed)
kit.scan(plain.body)
check("a changed value counts from the last value",changed.textContent==="40 jobs",changed.textContent)
plain.runFrames(100)
check("the suffix is kept",changed.textContent==="55 jobs")
const words=makeElement("span",{"data-fx":"count"})
words.textContent="none"
plain.body.appendChild(words)
kit.scan(plain.body)
check("text without a number is left alone",words.textContent==="none")
const rise=makeElement("div",{"data-fx":"reveal"})
plain.body.appendChild(rise)
kit.scan(plain.body)
check("reveal waits for the element to scroll in",rise.classes.has("fx-pending")&&plain.observed.indexOf(rise)!==-1)
plain.intersect([rise])
check("reveal shows the element once",rise.classes.has("fx-shown")&&!rise.classes.has("fx-pending")&&plain.observed.indexOf(rise)===-1)
plain.runTimers()
check("reveal cleans up its classes",!rise.classes.has("fx-shown")&&rise.style.values["--fx-delay"]===undefined)
const keyed=makeElement("div",{"data-fx":"reveal","data-fx-key":"t.card"})
plain.body.appendChild(keyed)
kit.scan(plain.body)
plain.intersect([keyed])
plain.runTimers()
const rebuilt=makeElement("div",{"data-fx":"reveal","data-fx-key":"t.card"})
plain.body.appendChild(rebuilt)
kit.scan(plain.body)
check("a rebuilt element with the same key does not rise again",!rebuilt.classes.has("fx-pending")&&plain.observed.indexOf(rebuilt)===-1)
kit.forget()
const fresh=makeElement("div",{"data-fx":"reveal","data-fx-key":"t.card"})
plain.body.appendChild(fresh)
kit.scan(plain.body)
check("forget lets a key rise again",fresh.classes.has("fx-pending"))
plain.intersect([fresh])
plain.runTimers()
const late=makeElement("div",{"data-fx":"reveal"})
plain.body.appendChild(late)
kit.scan(plain.body)
plain.runTimers()
check("a reveal that never fires still ends visible",!late.classes.has("fx-pending"))
check("pulse adds a short class",kit.pulse(button)===true&&button.classes.has("fx-pulse"))
plain.runTimers()
check("pulse removes its class",!button.classes.has("fx-pulse"))
const calm=environment({attributes:{"data-motion":"reduce"}})
const calmCard=makeElement("section",{"data-fx":"tilt glow ripple"})
calm.body.appendChild(calmCard)
calm.fire("pointermove",{target:calmCard,clientX:180,clientY:10,pointerType:"mouse"})
calm.runFrames()
check("Motion: Reduce stops tilt and glow in JavaScript",calm.frames.length===0&&!calmCard.classes.has("fx-live")&&calmCard.children.length===0&&calmCard.rectCalls===0)
calm.fire("pointerdown",{target:calmCard,clientX:30,clientY:30,button:0})
check("Motion: Reduce gives no ripple",calmCard.children.length===0)
const calmNumber=makeElement("span",{"data-fx":"count"})
calmNumber.textContent="12"
const calmRise=makeElement("div",{"data-fx":"reveal"})
calm.body.appendChild(calmNumber)
calm.body.appendChild(calmRise)
calm.kit.scan(calm.body)
check("Motion: Reduce shows numbers at once",calmNumber.textContent==="12"&&calm.frames.length===0)
check("Motion: Reduce never hides a reveal element",!calmRise.classes.has("fx-pending")&&calm.observed.length===0)
check("Motion: Reduce gives no pulse",calm.kit.pulse(calmCard)===false)
check("allowed reports the Reduce rule",["tilt","glow","ripple","count","reveal"].every((name)=>calm.kit.allowed(name)===false))
const kali=environment({classes:["engine-webkit"]})
const kaliCard=makeElement("section",{"data-fx":"tilt glow"})
kali.body.appendChild(kaliCard)
kali.fire("pointermove",{target:kaliCard,clientX:180,clientY:10,pointerType:"mouse"})
kali.runFrames()
check("WebKitGTK gets no tilt and no pointer glow",kali.frames.length===0&&!kaliCard.classes.has("fx-live")&&kaliCard.children.length===0&&kaliCard.rectCalls===0)
check("WebKitGTK keeps ripple, count up and reveal",kali.kit.allowed("ripple")&&kali.kit.allowed("count")&&kali.kit.allowed("reveal")&&!kali.kit.allowed("tilt")&&!kali.kit.allowed("glow"))
const bare=environment({observer:false})
const bareRise=makeElement("div",{"data-fx":"reveal"})
bare.body.appendChild(bareRise)
bare.kit.scan(bare.body)
check("without IntersectionObserver nothing is hidden",!bareRise.classes.has("fx-pending"))
check("the kit never calls the bridge",!/bridgeCall|pywebview|fetch\(|XMLHttpRequest/.test(SOURCE))
check("the kit has no polling timer",!/setInterval/.test(SOURCE))
check("the kit adds its listeners in one place",(SOURCE.match(/addEventListener\("pointer/g)||[]).length===3&&(SOURCE.match(/onPointer,/g)||[]).length===3)
const rules=CSS.split("\n").filter(Boolean)
check("micro.css keeps one rule per line",rules.every((line)=>/^(@keyframes [A-Za-z]+\{.*\}|[^{}]+\{[^{}]*\})$/.test(line)),rules.find((line)=>!/^(@keyframes [A-Za-z]+\{.*\}|[^{}]+\{[^{}]*\})$/.test(line)))
check("micro.css has no raw viewport units",!/\d(vw|vh)\b/.test(CSS.replace(/calc\([^()]*var\(--ui-vu\)[^()]*\)/g,"")))
const keyframes=rules.filter((line)=>line.indexOf("@keyframes")===0)
check("every keyframe animates transform and opacity only",keyframes.length>=3&&keyframes.every((line)=>(line.match(/[a-z-]+(?=:)/g)||[]).every((property)=>property==="transform"||property==="opacity")),keyframes.join(" | "))
const transitions=(CSS.match(/transition:[^;}]+/g)||[])
check("every transition animates transform or opacity only",transitions.every((text)=>text.replace("transition:","").split(",").every((part)=>/^(transform|opacity)\b/.test(part.trim()))),transitions.join(" | "))
check("micro.css turns the effects off under Reduce",CSS.includes('html[data-motion="reduce"] [data-fx~="tilt"].fx-live{transform:none}')&&CSS.includes('html[data-motion="reduce"] .fx-layer{display:none}'))
check("layers never catch the pointer",/\.fx-layer\{[^}]*pointer-events:none/.test(CSS))
const MAIN=read("UI","windows","main.html")
check("main.html loads the kit and its sheet once",(MAIN.match(/components\/micro\.js/g)||[]).length===1&&(MAIN.match(/css\/micro\.css/g)||[]).length===1)
const sheets=(MAIN.match(/href="\.\.\/css\/[^"]+"/g)||[]).map((text)=>text.slice(13,-1))
check("glass.css stays last with the chains sheets right before it",sheets[sheets.length-1]==="glass.css"&&sheets.slice(-4,-1).join(",")==="chains-fields.css,chains-icons.css,chains-studio.css",sheets.slice(-5).join(","))
const LOOKS=read("UI","js","pages","dashboard_looks.js")
check("the dashboard looks hand tilt and glow to the kit",LOOKS.includes('el.setAttribute("data-fx",shared.join(" "))')&&LOOKS.includes("kit().scan(grid)")&&LOOKS.includes("grid.dataset.looksWired||kit()"))
check("tool cards opt in",read("UI","js","pages","tools.js").includes('data-fx="tilt glow"')&&read("UI","js","pages","tools.js").includes('class="tl-launch" data-fx="ripple"'))
check("project cards opt in",read("UI","js","pages","projects_overview.js").includes('class="pj-card" data-fx="glow"'))
check("Intel resource cards opt in",read("UI","js","pages","intel_core.js").includes('data-fx="tilt glow"'))
console.log("micro: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
