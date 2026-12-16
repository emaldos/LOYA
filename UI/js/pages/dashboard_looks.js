const DashLooks=(()=>{
const ACCENTS=[["","Theme"],["a","Accent"],["b","Second accent"],["success","Green"],["teal","Teal"],["cyan","Cyan"],["violet","Violet"],["pink","Pink"],["amber","Amber"],["warn","Warning"],["danger","Red"]]
const STYLES=[["","Auto","Follows the app style"],["glass","Glass","Frosted panel"],["solid","Solid","Opaque panel"],["minimal","Minimal","No panel, content only"]]
const EFFECTS=[["countup","Count up","Numbers roll to their new value"],["glow","Glow","A soft glow in the card colour"],["tilt","Tilt","The card leans toward the pointer"]]
const ICONS=["target","shield","monitor","globe","network","server","bug","key","lock","gauge","clock","flow-schedule","certificate","board-columns","report","image","chat","users","briefcase","wrench","edit","commands","command-line","star-filled","pin","layers","database","crosshair","bell","warning"]
const COUNT_MS=650
const TILT_MAX=3.5
const shown=new Map()
let frame=0,tilted=null,pointer=null
function root(){return typeof document!=="undefined"?document.documentElement:null}
function reduced(){const html=root();return !!(html&&html.getAttribute("data-motion")==="reduce")}
function light(){const html=root();return !!(html&&html.classList.contains("engine-webkit"))}
function kit(){return typeof LoyaMicro!=="undefined"&&LoyaMicro&&typeof document!=="undefined"?LoyaMicro:null}
function allowed(effect){
if(effect==="glow")return true
if(reduced()||light())return false
return true
}
function clean(look){
const out={}
if(!look||typeof look!=="object")return out
if(ACCENTS.some((item)=>item[0]&&item[0]===look.accent))out.accent=look.accent
if(STYLES.some((item)=>item[0]&&item[0]===look.style))out.style=look.style
if(typeof look.icon==="string"&&/^[a-z0-9][a-z0-9-]{0,39}$/.test(look.icon))out.icon=look.icon
const effects=EFFECTS.map((item)=>item[0]).filter((name)=>Array.isArray(look.effects)&&look.effects.indexOf(name)!==-1)
if(effects.length)out.effects=effects
return out
}
function decorate(el,card){
const look=clean(card&&card.look)
if(look.accent)el.dataset.accent=look.accent
if(look.style)el.dataset.look=look.style
const effects=look.effects||[]
if(effects.indexOf("glow")!==-1)el.classList.add("fx-glow")
if(effects.indexOf("glow")!==-1&&allowed("tilt"))el.classList.add("fx-glow-live")
const shared=kit()?["tilt","glow"].filter((name)=>effects.indexOf(name)!==-1):[]
if(shared.length)el.setAttribute("data-fx",shared.join(" "))
else if(effects.indexOf("tilt")!==-1&&allowed("tilt"))el.classList.add("fx-tilt")
if(effects.indexOf("countup")!==-1)el.classList.add("fx-count")
}
function parse(text){
const match=/^(\D*?)(\d[\d,]*)(\D*)$/.exec(String(text||"").trim())
if(!match)return null
return {prefix:match[1],value:parseInt(match[2].replace(/,/g,""),10),suffix:match[3]}
}
function countNodes(cardEl){return Array.from(cardEl.querySelectorAll(".dash-kpi-value,.dash-card-value,.dash-num"))}
function runCount(node,from,to,parts){
const start=performance.now()
node.dataset.counting="1"
function step(now){
if(!node.isConnected)return
const progress=Math.min(1,(now-start)/COUNT_MS)
const eased=1-Math.pow(1-progress,3)
node.textContent=parts.prefix+Math.round(from+(to-from)*eased)+parts.suffix
if(progress<1)requestAnimationFrame(step)
else delete node.dataset.counting
}
requestAnimationFrame(step)
}
function afterRender(grid){
if(!grid)return
const alive=new Set()
grid.querySelectorAll(".dash-card").forEach((cardEl)=>{
const id=cardEl.dataset.id
alive.add(id)
const nodes=countNodes(cardEl)
const values=nodes.map((node)=>parse(node.textContent))
const before=shown.get(id)
shown.set(id,values.map((parts)=>parts?parts.value:null))
if(!cardEl.classList.contains("fx-count")||!allowed("countup")||typeof requestAnimationFrame!=="function")return
nodes.forEach((node,index)=>{
const parts=values[index]
if(!parts)return
const from=before&&typeof before[index]==="number"?before[index]:0
if(from===parts.value)return
runCount(node,from,parts.value,parts)
})
})
Array.from(shown.keys()).forEach((id)=>{if(!alive.has(id))shown.delete(id)})
if(kit())kit().scan(grid)
}
function resetTilt(el){
if(!el)return
el.style.removeProperty("--dash-tilt-x")
el.style.removeProperty("--dash-tilt-y")
el.classList.remove("fx-tilting")
}
function applyTilt(){
frame=0
if(!tilted||!pointer||!tilted.isConnected)return
const rect=tilted.getBoundingClientRect()
if(!rect.width||!rect.height)return
const x=(pointer.x-rect.left)/rect.width-0.5
const y=(pointer.y-rect.top)/rect.height-0.5
tilted.style.setProperty("--dash-tilt-x",(-y*2*TILT_MAX).toFixed(2)+"deg")
tilted.style.setProperty("--dash-tilt-y",(x*2*TILT_MAX).toFixed(2)+"deg")
tilted.classList.add("fx-tilting")
}
function onMove(event){
if(event.pointerType==="touch"||!allowed("tilt"))return
const el=event.target.closest?event.target.closest(".dash-card.fx-tilt:not(.editing)"):null
if(el!==tilted){resetTilt(tilted);tilted=el}
if(!el)return
pointer={x:event.clientX,y:event.clientY}
if(!frame)frame=requestAnimationFrame(applyTilt)
}
function onLeave(){resetTilt(tilted);tilted=null;pointer=null}
function wire(grid){
if(!grid||grid.dataset.looksWired||kit())return
grid.dataset.looksWired="1"
grid.addEventListener("pointermove",onMove)
grid.addEventListener("pointerleave",onLeave)
}
function toggleEffect(look,name){
const next=Object.assign({},look||{})
const effects=(next.effects||[]).slice()
const at=effects.indexOf(name)
if(at===-1)effects.push(name)
else effects.splice(at,1)
if(effects.length)next.effects=effects
else delete next.effects
return clean(next)
}
function withValue(look,key,value){
const next=Object.assign({},look||{})
if(value)next[key]=value
else delete next[key]
return clean(next)
}
function section(title){
const box=document.createElement("div")
box.className="dash-look-section"
const label=document.createElement("div")
label.className="dash-popover-title"
label.textContent=title
box.appendChild(label)
return box
}
function editor(card,meta,onChange){
const wrap=document.createElement("div")
wrap.className="dash-look-editor"
function draw(){
const look=clean(card.look)
wrap.textContent=""
const accents=section("Colour")
const swatches=document.createElement("div")
swatches.className="dash-look-swatches"
swatches.setAttribute("role","group")
swatches.setAttribute("aria-label","Card colour")
ACCENTS.forEach((item)=>{
const button=document.createElement("button")
button.type="button"
button.className="dash-look-swatch"+((look.accent||"")===item[0]?" active":"")
button.dataset.accent=item[0]
button.title=item[1]
button.setAttribute("aria-label","Colour: "+item[1])
button.setAttribute("aria-pressed",(look.accent||"")===item[0]?"true":"false")
button.addEventListener("click",()=>{onChange(withValue(card.look,"accent",item[0]));draw();wrap.querySelector(`.dash-look-swatch[data-accent="${item[0]}"]`).focus()})
swatches.appendChild(button)
})
accents.appendChild(swatches)
const styles=section("Style")
const segments=document.createElement("div")
segments.className="dash-look-segments"
segments.setAttribute("role","group")
segments.setAttribute("aria-label","Card style")
STYLES.forEach((item)=>{
const button=document.createElement("button")
button.type="button"
button.className="dash-look-segment"+((look.style||"")===item[0]?" active":"")
button.dataset.style=item[0]
button.textContent=item[1]
button.title=item[2]
button.setAttribute("aria-pressed",(look.style||"")===item[0]?"true":"false")
button.addEventListener("click",()=>{onChange(withValue(card.look,"style",item[0]));draw();wrap.querySelector(`.dash-look-segment[data-style="${item[0]}"]`).focus()})
segments.appendChild(button)
})
styles.appendChild(segments)
const effects=section("Effects")
EFFECTS.forEach((item)=>{
const on=(look.effects||[]).indexOf(item[0])!==-1
const button=document.createElement("button")
button.type="button"
button.className="dash-look-toggle"+(on?" active":"")
button.dataset.effect=item[0]
button.setAttribute("role","switch")
button.setAttribute("aria-checked",on?"true":"false")
const off=item[0]!=="glow"&&!allowed(item[0])
button.innerHTML=`<span class="dash-look-toggle-text"><span class="dash-look-toggle-name">${dashEsc(item[1])}</span><span class="dash-look-toggle-hint">${dashEsc(off?(reduced()?"Paused while Motion is set to Reduce":"Paused on this desktop to stay light"):item[2])}</span></span><span class="dash-look-knob" aria-hidden="true"></span>`
button.addEventListener("click",()=>{onChange(toggleEffect(card.look,item[0]));draw();wrap.querySelector(`.dash-look-toggle[data-effect="${item[0]}"]`).focus()})
effects.appendChild(button)
})
const icons=section("Icon")
const grid=document.createElement("div")
grid.className="dash-look-icons"
grid.setAttribute("role","group")
grid.setAttribute("aria-label","Card icon")
;[""].concat(ICONS.filter((name)=>name!==meta.icon)).forEach((name)=>{
const button=document.createElement("button")
button.type="button"
button.className="dash-look-icon"+((look.icon||"")===name?" active":"")
button.dataset.icon=name
button.title=name?name.replace(/-/g," "):"Default icon"
button.setAttribute("aria-label",name?"Icon: "+name.replace(/-/g," "):"Default icon")
button.setAttribute("aria-pressed",(look.icon||"")===name?"true":"false")
button.innerHTML=dashIcon(name||meta.icon)
button.addEventListener("click",()=>{onChange(withValue(card.look,"icon",name));draw();wrap.querySelector(`.dash-look-icon[data-icon="${name}"]`).focus()})
grid.appendChild(button)
})
icons.appendChild(grid)
wrap.append(accents,styles,effects,icons)
}
draw()
return wrap
}
return {decorate,afterRender,wire,editor,clean,parse,allowed,toggleEffect,withValue,ACCENTS,STYLES,EFFECTS,ICONS}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=DashLooks
