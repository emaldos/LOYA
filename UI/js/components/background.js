const BACKGROUND_STYLES=["calm","aurora","constellation","grid","matrix","noise","none"]
const BACKGROUND_LOOP_STYLES=["constellation","grid","matrix"]
const BACKGROUND_DEFAULTS={style:"calm",intensity:60,speed:50,pointer:true}
const BACKGROUND_SLOW_FRAME_MILLISECONDS=42
const BACKGROUND_SLOW_WINDOW_MILLISECONDS=3000
const BACKGROUND_LEVEL_HALF=1
const BACKGROUND_LEVEL_SLOW=2
const BACKGROUND_LEVEL_STATIC=3
const BACKGROUND_SLOW_FRAMES_PER_SECOND=15
const BACKGROUND_MATRIX_STEP_MILLISECONDS=83
const BACKGROUND_PIXEL_BUDGET=3200000
const BACKGROUND_START_CLOCK=4000
const BACKGROUND_GLYPHS="0123456789ABCDEF"
const BACKGROUND_FULL_TURN=Math.PI*2
const BACKGROUND_WASH_PEAK_ALPHA={calm:0,aurora:0.49,constellation:0.24,grid:0.32,matrix:0.24,noise:0.36,none:0}
const BACKGROUND_TEXT_CONTRAST=4.5
const BACKGROUND_REASON_TEXT={motion:"Motion is set to Reduce",hidden:"the window is hidden",locked:"the app is locked",terminal:"the terminal covers the page",slow:"frames were slow",speed:"Speed is 0",focus:"you are writing in Focus Mode"}
function backgroundClampLevel(value,fallback){
if(typeof value==="boolean"||value===null||value===undefined||value==="")return fallback
const number=Number(value)
if(!Number.isFinite(number))return fallback
return Math.max(0,Math.min(100,Math.round(number)))
}
function backgroundNormalize(raw){
const source=raw&&typeof raw==="object"?raw:{}
const style=typeof source.style==="string"?source.style.trim().toLowerCase():""
return {style:BACKGROUND_STYLES.indexOf(style)!==-1?style:BACKGROUND_DEFAULTS.style,intensity:backgroundClampLevel(source.intensity,BACKGROUND_DEFAULTS.intensity),speed:backgroundClampLevel(source.speed,BACKGROUND_DEFAULTS.speed),pointer:typeof source.pointer==="boolean"?source.pointer:BACKGROUND_DEFAULTS.pointer}
}
function backgroundReadAttributes(root){
const read=(name)=>root&&typeof root.getAttribute==="function"?root.getAttribute(name):null
const pointer=read("data-background-pointer")
return backgroundNormalize({style:read("data-background")||"",intensity:read("data-background-intensity"),speed:read("data-background-speed"),pointer:pointer==="off"?false:pointer==="on"?true:undefined})
}
function backgroundLimits(webkit){
return webkit?{framesPerSecond:30,pixelRatio:1,maximumParticles:40,pointerLinks:false,intensityCap:60}:{framesPerSecond:60,pixelRatio:1.5,maximumParticles:90,pointerLinks:true,intensityCap:100}
}
function backgroundPlan(settings,context){
const value=backgroundNormalize(settings)
const situation=context||{}
const limits=backgroundLimits(!!situation.webkit)
const level=Math.max(0,Math.min(BACKGROUND_LEVEL_STATIC,Number(situation.level)||0))
const holds=Array.isArray(situation.holds)?situation.holds:[]
const loopStyle=BACKGROUND_LOOP_STYLES.indexOf(value.style)!==-1
const moving=loopStyle||value.style==="aurora"
const reason=situation.motion==="reduce"?"motion":holds.length?holds[0]:level>=BACKGROUND_LEVEL_STATIC?"slow":value.speed===0?"speed":""
const temporary=reason&&reason!=="motion"&&reason!=="slow"&&reason!=="speed"
const framesPerSecond=level>=BACKGROUND_LEVEL_SLOW?Math.min(BACKGROUND_SLOW_FRAMES_PER_SECOND,limits.framesPerSecond):limits.framesPerSecond
const strength=Math.min(value.intensity,limits.intensityCap)/100
const peak=BACKGROUND_WASH_PEAK_ALPHA[value.style]
const safeAlpha=typeof situation.safeAlpha==="number"?situation.safeAlpha:1
return {style:value.style,strength:strength,washStrength:peak>0?strength*Math.min(1,safeAlpha/peak):strength,pace:value.speed>0?50/value.speed:1,speed:value.speed,framesPerSecond:framesPerSecond,particleScale:level>=BACKGROUND_LEVEL_HALF?0.5:1,pixelRatio:limits.pixelRatio,maximumParticles:limits.maximumParticles,pointerLinks:value.pointer&&limits.pointerLinks&&value.style==="constellation",loopStyle:loopStyle,animate:loopStyle&&!reason,live:!reason,reason:reason,state:!moving?"still":!reason?"running":temporary?"paused":"static",level:level}
}
function createBackgroundWatchdog(){
const state={level:0,average:0,slowSince:-1}
function reset(){state.average=0;state.slowSince=-1}
function feed(frameMilliseconds,now){
if(state.level>=BACKGROUND_LEVEL_STATIC)return state.level
if(!(frameMilliseconds>0)||frameMilliseconds>1000){reset();return state.level}
state.average=state.average?state.average*0.8+frameMilliseconds*0.2:frameMilliseconds
if(state.average<=BACKGROUND_SLOW_FRAME_MILLISECONDS){state.slowSince=-1;return state.level}
if(state.slowSince<0)state.slowSince=now
if(now-state.slowSince>=BACKGROUND_SLOW_WINDOW_MILLISECONDS){state.level+=1;reset()}
return state.level
}
return {feed:feed,reset:reset,level:()=>state.level}
}
function backgroundRandom(seed){
let value=seed>>>0
return function(){
value=(value+0x6D2B79F5)>>>0
let mixed=Math.imul(value^(value>>>15),1|value)
mixed=(mixed+Math.imul(mixed^(mixed>>>7),61|mixed))^mixed
return ((mixed^(mixed>>>14))>>>0)/4294967296
}
}
function backgroundParseColor(text,fallback){
const value=String(text||"").trim()
const hex=/^#([0-9a-f]{3,8})$/i.exec(value)
if(hex&&[3,4,6,8].indexOf(hex[1].length)!==-1){
const digits=hex[1].length<6?hex[1].split("").map((digit)=>digit+digit).join(""):hex[1]
return {red:parseInt(digits.slice(0,2),16),green:parseInt(digits.slice(2,4),16),blue:parseInt(digits.slice(4,6),16),alpha:digits.length===8?parseInt(digits.slice(6,8),16)/255:1}
}
const parts=/^rgba?\(([^)]+)\)$/i.exec(value)
if(parts){
const numbers=parts[1].split(/[\s,\/]+/).filter(Boolean).map(Number)
if(numbers.length>=3&&numbers.slice(0,3).every(Number.isFinite))return {red:numbers[0],green:numbers[1],blue:numbers[2],alpha:Number.isFinite(numbers[3])?numbers[3]:1}
}
return fallback
}
function backgroundTint(color,alpha){
return "rgba("+Math.round(color.red)+","+Math.round(color.green)+","+Math.round(color.blue)+","+Math.max(0,Math.min(1,alpha)).toFixed(3)+")"
}
function backgroundLuminance(color){
const channel=(value)=>{const unit=value/255;return unit<=0.03928?unit/12.92:Math.pow((unit+0.055)/1.055,2.4)}
return 0.2126*channel(color.red)+0.7152*channel(color.green)+0.0722*channel(color.blue)
}
function backgroundBlend(top,alpha,bottom){
return {red:top.red*alpha+bottom.red*(1-alpha),green:top.green*alpha+bottom.green*(1-alpha),blue:top.blue*alpha+bottom.blue*(1-alpha),alpha:1}
}
function backgroundContrast(first,second){
const lighter=Math.max(backgroundLuminance(first),backgroundLuminance(second))
const darker=Math.min(backgroundLuminance(first),backgroundLuminance(second))
return (lighter+0.05)/(darker+0.05)
}
function backgroundPalette(read){
const pick=(name,fallback)=>backgroundParseColor(read(name),fallback)
const base=pick("--bg",{red:5,green:6,blue:10,alpha:1})
const light=backgroundLuminance(base)>0.4
const first=pick("--accent-a",{red:59,green:130,blue:246,alpha:1})
const second=pick("--accent-b",{red:168,green:85,blue:247,alpha:1})
const text=pick("--text",light?{red:18,green:23,blue:42,alpha:1}:{red:234,green:246,blue:255,alpha:1})
const spark=light?second:text
const dim=pick("--text-dim",text)
const glass=pick("--glass-bg",{red:255,green:255,blue:255,alpha:0.06})
return {dim:dim,glass:glass,light:light,gain:light?0.72:1,base:base,first:first,second:second,text:text,spark:spark,glowFirst:pick("--bg-blob-a",first),glowSecond:pick("--bg-blob-b",second),colors:[first,second,first],solid:[backgroundTint(first,1),backgroundTint(second,1),backgroundTint(first,1)],solidSpark:backgroundTint(spark,1)}
}
function backgroundScopeNormalize(raw){
if(!raw||typeof raw!=="object")return null
const style=typeof raw.style==="string"?raw.style.trim().toLowerCase():""
const tint=typeof raw.tint==="string"?raw.tint.trim().toLowerCase():""
const value={style:BACKGROUND_STYLES.indexOf(style)!==-1?style:"",tint:/^#[0-9a-f]{6}$/.test(tint)?tint:""}
return value.style||value.tint?value:null
}
function backgroundScopeSettings(settings,scope){
return scope&&scope.style?Object.assign({},settings,{style:scope.style}):settings
}
function backgroundTintedPalette(palette,tint){
const first=backgroundParseColor(tint,null)
if(!first)return palette
const second=backgroundBlend(palette.light?{red:0,green:0,blue:0,alpha:1}:{red:255,green:255,blue:255,alpha:1},0.28,first)
const spark=palette.light?second:palette.text
return Object.assign({},palette,{first:first,second:second,spark:spark,glowFirst:Object.assign({},first,{alpha:palette.glowFirst.alpha}),glowSecond:Object.assign({},second,{alpha:palette.glowSecond.alpha}),colors:[first,second,first],solid:[backgroundTint(first,1),backgroundTint(second,1),backgroundTint(first,1)],solidSpark:backgroundTint(spark,1)})
}
function backgroundSafeAlpha(palette){
const passes=(alpha)=>[palette.first,palette.second].every((color)=>{
const under=backgroundBlend(color,alpha,palette.base)
return backgroundContrast(palette.dim,under)>=BACKGROUND_TEXT_CONTRAST&&backgroundContrast(palette.dim,backgroundBlend(palette.glass,palette.glass.alpha,under))>=BACKGROUND_TEXT_CONTRAST
})
if(!passes(0))return 0
let low=0
let high=1
for(let round=0;round<14;round+=1){
const middle=(low+high)/2
if(passes(middle))low=middle
else high=middle
}
return low
}
function createBackgroundScene(width,height,options){
const settings=options||{}
const random=backgroundRandom(settings.seed||20261217)
const maximumParticles=Math.max(4,settings.maximumParticles||90)
const minimumParticles=Math.min(maximumParticles,settings.minimumParticles||28)
const dotCount=Math.max(minimumParticles,Math.min(maximumParticles,Math.round(width*height/(settings.areaPerParticle||21000))))
const dots=[]
for(let index=0;index<dotCount;index+=1){
const pace=4+random()*10
const direction=random()*BACKGROUND_FULL_TURN
dots.push({x:random()*width,y:random()*height,velocityX:Math.cos(direction)*pace,velocityY:Math.sin(direction)*pace,radius:(0.7+random()*1.5)*(settings.dotScale||1),colorIndex:Math.floor(random()*3),phase:random()*BACKGROUND_FULL_TURN})
}
const stars=[]
const starCount=Math.min(maximumParticles,settings.stars||44)
for(let index=0;index<starCount;index+=1)stars.push({x:random(),y:random(),size:(0.5+random())*(settings.dotScale||1),phase:random()*BACKGROUND_FULL_TURN})
const cell=settings.cell||18
const columnCount=Math.max(1,Math.min(maximumParticles>=90?400:maximumParticles,Math.ceil(width/cell)))
const columnGap=width/columnCount
const columns=[]
for(let index=0;index<columnCount;index+=1)columns.push({x:(index+0.5)*columnGap,row:random()*200,pace:0.18+random()*0.42,seed:Math.floor(random()*9973)})
return {width:width,height:height,maximumParticles:maximumParticles,dots:dots,stars:stars,columns:columns,cell:cell,fontSize:Math.max(7,Math.round(cell*0.72)),tailLength:settings.tailLength||10,linkDistance:settings.linkDistance||150,pointerReach:settings.pointerReach||190,lineWidth:settings.lineWidth||1,positionsX:new Float32Array(dotCount),positionsY:new Float32Array(dotCount),grain:null}
}
function backgroundWrap(value,size){
return ((value%size)+size)%size
}
function backgroundGlow(surface,scene,x,y,radius,color,alpha){
const gradient=surface.createRadialGradient(x,y,0,x,y,radius)
gradient.addColorStop(0,backgroundTint(color,alpha))
gradient.addColorStop(1,backgroundTint(color,0))
surface.fillStyle=gradient
surface.fillRect(0,0,scene.width,scene.height)
}
function backgroundDrawCalm(surface,scene,frame){
const palette=frame.palette
backgroundGlow(surface,scene,scene.width*0.08,scene.height*0.04,scene.width*0.5,palette.glowFirst,palette.glowFirst.alpha*0.8)
backgroundGlow(surface,scene,scene.width*0.94,scene.height*0.96,scene.width*0.52,palette.glowSecond,palette.glowSecond.alpha*0.8)
}
function backgroundDrawAurora(surface,scene,frame){
const seconds=frame.clock/1000
const palette=frame.palette
const paths=[[0.26,0.3,26,0],[0.74,0.4,34,2.1],[0.5,0.82,42,4.2]]
paths.forEach((path,index)=>{
const angle=seconds*BACKGROUND_FULL_TURN/path[2]+path[3]
backgroundGlow(surface,scene,(path[0]+Math.sin(angle)*0.16)*scene.width,(path[1]+Math.cos(angle*0.8)*0.14)*scene.height,scene.width*0.5,palette.colors[index],0.42*palette.gain)
})
}
function backgroundHaloSprites(surface,scene,palette){
if(scene.halos&&scene.halosFor===palette)return scene.halos
scene.halosFor=palette
scene.halos=null
const page=surface.canvas&&surface.canvas.ownerDocument
if(!page||typeof page.createElement!=="function")return null
try{
scene.halos=[palette.colors[0],palette.colors[1],palette.spark].map((color)=>{
const sprite=page.createElement("canvas")
sprite.width=sprite.height=64
const brush=sprite.getContext("2d")
const gradient=brush.createRadialGradient(32,32,0,32,32,32)
gradient.addColorStop(0,backgroundTint(color,0.36))
gradient.addColorStop(0.35,backgroundTint(color,0.13))
gradient.addColorStop(1,backgroundTint(color,0))
brush.fillStyle=gradient
brush.fillRect(0,0,64,64)
return sprite
})
}catch(error){scene.halos=null}
return scene.halos
}
function backgroundDrawConstellation(surface,scene,frame){
const seconds=frame.clock/1000
const palette=frame.palette
const gain=(palette.light?1.5:1)*(frame.boost||1)
const count=Math.max(1,Math.ceil(scene.dots.length*frame.particleScale))
const link=scene.linkDistance
const reach=scene.pointerReach
const xs=scene.positionsX
const ys=scene.positionsY
for(let index=0;index<count;index+=1){
const dot=scene.dots[index]
xs[index]=backgroundWrap(dot.x+dot.velocityX*seconds,scene.width)
ys[index]=backgroundWrap(dot.y+dot.velocityY*seconds,scene.height)
}
surface.lineWidth=scene.lineWidth
for(let first=0;first<count;first+=1){
surface.strokeStyle=palette.solid[scene.dots[first].colorIndex]
for(let second=first+1;second<count;second+=1){
const distanceX=xs[first]-xs[second]
const distanceY=ys[first]-ys[second]
if(distanceX>link||distanceX<-link||distanceY>link||distanceY<-link)continue
const distance=Math.sqrt(distanceX*distanceX+distanceY*distanceY)
if(distance>=link)continue
surface.globalAlpha=Math.min(1,(1-distance/link)*0.26*gain)
surface.beginPath()
surface.moveTo(xs[first],ys[first])
surface.lineTo(xs[second],ys[second])
surface.stroke()
}
if(!frame.pointerLinks)continue
const pointerX=xs[first]-frame.pointerX
const pointerY=ys[first]-frame.pointerY
const pointerDistance=Math.sqrt(pointerX*pointerX+pointerY*pointerY)
if(pointerDistance>=reach)continue
surface.globalAlpha=Math.min(1,(1-pointerDistance/reach)*0.5*gain)
surface.strokeStyle=palette.solid[0]
surface.beginPath()
surface.moveTo(xs[first],ys[first])
surface.lineTo(frame.pointerX,frame.pointerY)
surface.stroke()
}
const halos=backgroundHaloSprites(surface,scene,palette)
if(halos)for(let index=0;index<count;index+=1){
const dot=scene.dots[index]
const size=dot.radius*(index%5===0?56:26)
surface.globalAlpha=Math.min(1,(0.5+0.3*Math.sin(seconds*0.6+dot.phase))*gain)
surface.drawImage(halos[dot.colorIndex],xs[index]-size/2,ys[index]-size/2,size,size)
}
for(let index=0;index<count;index+=1){
const dot=scene.dots[index]
surface.globalAlpha=Math.min(1,(0.55+0.45*Math.sin(seconds*0.9+dot.phase))*0.85*gain)
surface.fillStyle=dot.colorIndex===2?palette.solidSpark:palette.solid[dot.colorIndex]
surface.beginPath()
surface.arc(xs[index],ys[index],dot.radius,0,BACKGROUND_FULL_TURN)
surface.fill()
}
surface.globalAlpha=1
}
function backgroundDrawGrid(surface,scene,frame){
const width=scene.width
const height=scene.height
const horizon=height*0.46
const center=width/2
const seconds=frame.clock/1000
const palette=frame.palette
const gain=(palette.light?1.35:1)*(frame.boost||1)
const starCount=Math.ceil(scene.stars.length*frame.particleScale)
surface.fillStyle=palette.solidSpark
for(let index=0;index<starCount;index+=1){
const star=scene.stars[index]
surface.globalAlpha=Math.min(1,(0.12+0.24*(0.5+0.5*Math.sin(star.phase+seconds*0.8)))*gain)
surface.beginPath()
surface.arc(star.x*width,star.y*horizon*0.92,star.size,0,BACKGROUND_FULL_TURN)
surface.fill()
}
surface.globalAlpha=1
surface.lineWidth=scene.lineWidth
const fan=surface.createLinearGradient(0,horizon,0,height)
fan.addColorStop(0,backgroundTint(palette.first,0))
fan.addColorStop(0.3,backgroundTint(palette.first,0.14*gain))
fan.addColorStop(1,backgroundTint(palette.first,0.38*gain))
surface.strokeStyle=fan
surface.beginPath()
for(let index=-14;index<=14;index+=1){
surface.moveTo(center+index*width*0.008,horizon)
surface.lineTo(center+index*width*0.2,height)
}
surface.stroke()
surface.strokeStyle=palette.solid[0]
const rows=frame.particleScale<1?8:14
const offset=backgroundWrap(seconds*0.16,1)
for(let index=0;index<rows;index+=1){
const depth=(index+offset)/rows
const y=horizon+(height-horizon)*depth*depth
surface.globalAlpha=Math.min(1,(0.04+depth*0.34)*gain)
surface.beginPath()
surface.moveTo(0,y)
surface.lineTo(width,y)
surface.stroke()
}
surface.globalAlpha=1
const line=surface.createLinearGradient(0,0,width,0)
line.addColorStop(0,backgroundTint(palette.second,0))
line.addColorStop(0.5,backgroundTint(palette.second,0.8))
line.addColorStop(1,backgroundTint(palette.second,0))
surface.fillStyle=line
surface.fillRect(0,horizon-1,width,2)
}
function backgroundDrawMatrix(surface,scene,frame){
const palette=frame.palette
const gain=(palette.light?1.5:1)*(frame.boost||1)
const cell=scene.cell
const step=Math.floor(frame.clock/BACKGROUND_MATRIX_STEP_MILLISECONDS)
const rows=Math.ceil(scene.height/cell)
const cycle=rows+scene.tailLength+16
const stride=frame.particleScale<1?2:1
surface.font=scene.fontSize+"px monospace"
surface.textAlign="center"
surface.textBaseline="top"
for(let index=0;index<scene.columns.length;index+=stride){
const column=scene.columns[index]
const head=Math.floor(column.row+step*column.pace)%cycle-8
for(let tail=0;tail<=scene.tailLength;tail+=1){
const row=head-tail
if(row<0||row>rows)continue
surface.globalAlpha=Math.min(1,(tail?0.28*(1-tail/(scene.tailLength+1)):0.35)*gain)
surface.fillStyle=tail?palette.solid[0]:palette.solidSpark
surface.fillText(BACKGROUND_GLYPHS.charAt((column.seed+row*7+(tail?0:step))%16),column.x,row*cell)
}
}
surface.globalAlpha=1
}
function backgroundDrawNoise(surface,scene,frame){
const palette=frame.palette
const gradient=surface.createLinearGradient(0,0,scene.width,scene.height)
gradient.addColorStop(0,backgroundTint(palette.first,0.4*palette.gain))
gradient.addColorStop(0.5,backgroundTint(palette.first,0))
gradient.addColorStop(1,backgroundTint(palette.second,0.4*palette.gain))
surface.fillStyle=gradient
surface.fillRect(0,0,scene.width,scene.height)
if(!scene.grain)return
for(let x=0;x<scene.width;x+=128)for(let y=0;y<scene.height;y+=128)surface.drawImage(scene.grain,x,y)
}
function backgroundDrawNone(){}
const BACKGROUND_PAINTERS={calm:backgroundDrawCalm,aurora:backgroundDrawAurora,constellation:backgroundDrawConstellation,grid:backgroundDrawGrid,matrix:backgroundDrawMatrix,noise:backgroundDrawNoise,none:backgroundDrawNone}
function backgroundGrainTile(page){
if(!page||typeof page.createElement!=="function")return null
try{
const tile=page.createElement("canvas")
tile.width=tile.height=128
const surface=tile.getContext("2d")
if(!surface)return null
const random=backgroundRandom(977)
const pixels=surface.createImageData(128,128)
for(let index=0;index<pixels.data.length;index+=4){
const shade=random()<0.5?0:255
pixels.data[index]=pixels.data[index+1]=pixels.data[index+2]=shade
pixels.data[index+3]=Math.floor(random()*34)
}
surface.putImageData(pixels,0,0)
return tile
}catch(error){return null}
}
function backgroundStatusText(status){
if(!status)return ""
const reason=BACKGROUND_REASON_TEXT[status.reason]||status.reason
if(status.scope)return "A pinned background for this workspace or project is showing. The choice here applies everywhere else."
if(status.state==="still")return status.style==="none"?"Flat color, nothing is drawn.":"A still picture, nothing moves."
if(status.state==="paused")return "Paused while "+reason+"."
if(status.state==="static")return status.reason==="slow"?"Showing one still frame until the next start because frames were slow.":"Showing one still frame because "+reason+"."
if(status.level>=BACKGROUND_LEVEL_SLOW)return "Running at 15 frames a second with half the detail because frames were slow."
if(status.level>=BACKGROUND_LEVEL_HALF)return "Running with half the detail because frames were slow."
return status.capped?"Running with the light limits for this desktop.":"Running."
}
function createBackgroundEngine(environment){
const view=environment.window
const page=environment.document
const root=page.documentElement
const layer=environment.layer
const canvas=environment.canvas
const surface=canvas&&typeof canvas.getContext==="function"?canvas.getContext("2d"):null
const watchdog=createBackgroundWatchdog()
const state={settings:backgroundReadAttributes(root),scope:null,holds:[],clock:BACKGROUND_START_CLOCK,handle:0,lastFrame:0,lastDraw:0,lastClock:0,width:0,height:0,ratio:1,scene:null,palette:null,plan:null,pointerX:-9999,pointerY:-9999,pointerBound:false,preview:null,grainReady:false,listeners:[],started:false,observer:null,signature:""}
function webkit(){return !!(root.classList&&root.classList.contains("engine-webkit"))}
function motion(){return root.getAttribute("data-motion")==="reduce"?"reduce":"full"}
function palette(){
if(!state.palette){
const computed=typeof view.getComputedStyle==="function"?view.getComputedStyle(root):null
const plain=backgroundPalette((name)=>computed&&typeof computed.getPropertyValue==="function"?computed.getPropertyValue(name):"")
state.palette=state.scope&&state.scope.tint?backgroundTintedPalette(plain,state.scope.tint):plain
}
return state.palette
}
function zoomFactor(){
const zoom=Number(root.getAttribute("data-zoom"))
return zoom>=50&&zoom<=300?zoom/100:1
}
function measure(){
const plan=state.plan
if(!canvas||!plan||!plan.loopStyle){
if(canvas&&canvas.width!==1){canvas.width=1;canvas.height=1}
return
}
const width=Math.max(1,Math.round((layer&&layer.clientWidth)||view.innerWidth||1))
const height=Math.max(1,Math.round((layer&&layer.clientHeight)||view.innerHeight||1))
let ratio=Math.min((view.devicePixelRatio||1)*zoomFactor(),plan.pixelRatio)
if(width*height*ratio*ratio>BACKGROUND_PIXEL_BUDGET)ratio=Math.sqrt(BACKGROUND_PIXEL_BUDGET/(width*height))
const pixelWidth=Math.max(1,Math.round(width*ratio))
const pixelHeight=Math.max(1,Math.round(height*ratio))
if(canvas.width!==pixelWidth||canvas.height!==pixelHeight){canvas.width=pixelWidth;canvas.height=pixelHeight}
state.width=width
state.height=height
state.ratio=ratio
if(!state.scene||state.scene.width!==width||state.scene.height!==height||state.scene.maximumParticles!==plan.maximumParticles)state.scene=createBackgroundScene(width,height,{maximumParticles:plan.maximumParticles})
}
function paintPreview(){
const preview=state.preview
if(!preview||!preview.surface)return
preview.surface.setTransform(preview.scale,0,0,preview.scale,0,0)
preview.surface.clearRect(0,0,preview.scene.width,preview.scene.height)
BACKGROUND_PAINTERS[preview.style](preview.surface,preview.scene,{clock:state.clock,palette:palette(),particleScale:1,pointerLinks:false,pointerX:-9999,pointerY:-9999,boost:2})
}
function draw(){
const plan=state.plan
if(surface&&plan&&plan.loopStyle&&state.scene){
surface.setTransform(state.ratio,0,0,state.ratio,0,0)
surface.globalAlpha=1
surface.clearRect(0,0,state.width,state.height)
BACKGROUND_PAINTERS[plan.style](surface,state.scene,{clock:state.clock,palette:palette(),particleScale:plan.particleScale,pointerLinks:plan.pointerLinks&&plan.live,pointerX:state.pointerX,pointerY:state.pointerY})
}
paintPreview()
}
function stop(){
if(state.handle)view.cancelAnimationFrame(state.handle)
state.handle=0
state.lastFrame=0
state.lastDraw=0
state.lastClock=0
}
function wantsLoop(){
return !!state.plan&&(state.plan.animate||(!!state.preview&&state.plan.live&&BACKGROUND_PAINTERS[state.preview.style]!==backgroundDrawNone&&state.preview.style!=="calm"&&state.preview.style!=="noise"))
}
function tick(time){
state.handle=view.requestAnimationFrame(tick)
const frameMilliseconds=state.lastFrame?time-state.lastFrame:0
state.lastFrame=time
if(frameMilliseconds){
const before=watchdog.level()
if(watchdog.feed(frameMilliseconds,time)!==before){
refresh()
if(!state.handle)return
}
}
const framesPerSecond=state.plan.style==="matrix"&&state.plan.animate&&!state.preview?Math.min(state.plan.framesPerSecond,1000/BACKGROUND_MATRIX_STEP_MILLISECONDS):state.plan.framesPerSecond
const interval=1000/framesPerSecond
if(state.lastDraw&&time-state.lastDraw<interval-2)return
const elapsed=state.lastClock?Math.min(100,time-state.lastClock):16
state.lastDraw=state.lastDraw&&time-state.lastDraw<interval*2?Math.min(time,state.lastDraw+interval):time
state.lastClock=time
state.clock+=elapsed*effective().speed/50
draw()
}
function onPointerMove(event){
state.pointerX=event.clientX
state.pointerY=event.clientY
}
function onPointerLeave(){
state.pointerX=-9999
state.pointerY=-9999
}
function bindPointer(wanted){
if(wanted===state.pointerBound)return
state.pointerBound=wanted
if(wanted){
view.addEventListener("pointermove",onPointerMove,{passive:true})
page.addEventListener("pointerleave",onPointerLeave)
}else{
view.removeEventListener("pointermove",onPointerMove,{passive:true})
page.removeEventListener("pointerleave",onPointerLeave)
onPointerLeave()
}
}
function ensureGrain(){
if(state.grainReady||!layer||!layer.style)return
state.grainReady=true
const tile=backgroundGrainTile(page)
if(!tile||typeof tile.toDataURL!=="function")return
try{layer.style.setProperty("--background-grain","url("+tile.toDataURL("image/png")+")")}catch(error){state.grainReady=true}
}
function effective(){return backgroundScopeSettings(state.settings,state.scope)}
function situation(){
return {webkit:webkit(),motion:motion(),level:watchdog.level(),holds:state.holds,safeAlpha:backgroundSafeAlpha(palette())}
}
function status(){
const plan=state.plan||backgroundPlan(effective(),situation())
return {style:plan.style,state:plan.state,reason:plan.reason,level:plan.level,looping:!!state.handle,capped:webkit(),strength:plan.strength,settings:Object.assign({},state.settings),scope:state.scope?Object.assign({},state.scope):null}
}
function refresh(){
state.plan=backgroundPlan(effective(),situation())
const plan=state.plan
root.setAttribute("data-background",plan.style)
root.setAttribute("data-background-state",plan.state)
if(layer&&layer.style){
layer.style.setProperty("--background-strength",plan.strength.toFixed(2))
layer.style.setProperty("--background-wash",plan.washStrength.toFixed(3))
layer.style.setProperty("--background-pace",plan.pace.toFixed(3))
}
if(plan.style==="noise")ensureGrain()
bindPointer(plan.pointerLinks&&plan.animate)
measure()
if(wantsLoop()){if(!state.handle)state.handle=view.requestAnimationFrame(tick)}
else stop()
if(!state.handle)draw()
const current=status()
state.listeners.slice().forEach((listener)=>{try{listener(current)}catch(error){}})
return current
}
function apply(settings){
state.settings=backgroundNormalize(Object.assign({},state.settings,settings&&typeof settings==="object"?settings:{}))
return refresh()
}
function paintTint(){
if(!layer||!layer.style||typeof layer.style.setProperty!=="function")return
const names=["--accent-a","--accent-b","--bg-blob-a","--bg-blob-b"]
if(!state.scope||!state.scope.tint){
if(typeof layer.style.removeProperty==="function")names.forEach((name)=>layer.style.removeProperty(name))
return
}
const colors=palette()
;[backgroundTint(colors.first,1),backgroundTint(colors.second,1),backgroundTint(colors.glowFirst,colors.glowFirst.alpha),backgroundTint(colors.glowSecond,colors.glowSecond.alpha)].forEach((color,index)=>layer.style.setProperty(names[index],color))
}
function commitScope(scope){
state.scope=scope
state.palette=null
paintTint()
state.signature=lookSignature()
return refresh()
}
function setScope(raw){
const scope=backgroundScopeNormalize(raw)
const current=state.scope
if((!scope&&!current)||(scope&&current&&scope.style===current.style&&scope.tint===current.tint))return status()
return commitScope(scope)
}
function paintStill(target,options){
const settings=options||{}
const style=effective().style
if(!target||typeof target.getContext!=="function"||!BACKGROUND_PAINTERS[style])return false
const brush=target.getContext("2d")
if(!brush)return false
const width=Math.max(1,Math.round(settings.width||target.clientWidth||view.innerWidth||1))
const height=Math.max(1,Math.round(settings.height||target.clientHeight||view.innerHeight||1))
let ratio=Math.min(view.devicePixelRatio||1,backgroundLimits(webkit()).pixelRatio)
if(width*height*ratio*ratio>BACKGROUND_PIXEL_BUDGET)ratio=Math.sqrt(BACKGROUND_PIXEL_BUDGET/(width*height))
target.width=Math.max(1,Math.round(width*ratio))
target.height=Math.max(1,Math.round(height*ratio))
const scene=createBackgroundScene(width,height,{maximumParticles:backgroundLimits(webkit()).maximumParticles})
if(style==="noise")scene.grain=backgroundGrainTile(page)
brush.setTransform(ratio,0,0,ratio,0,0)
brush.globalAlpha=1
brush.clearRect(0,0,width,height)
BACKGROUND_PAINTERS[style](brush,scene,{clock:BACKGROUND_START_CLOCK,palette:palette(),particleScale:1,pointerLinks:false,pointerX:-9999,pointerY:-9999,boost:settings.boost||1})
return style
}
function hold(reason){
const name=String(reason||"").trim()
if(!name||state.holds.indexOf(name)!==-1)return status()
state.holds.push(name)
return refresh()
}
function release(reason){
const index=state.holds.indexOf(String(reason||"").trim())
if(index===-1)return status()
state.holds.splice(index,1)
return refresh()
}
function setHold(reason,wanted){return wanted?hold(reason):release(reason)}
function syncCover(){
const lock=page.getElementById?page.getElementById("lockOverlay"):null
const work=page.querySelector?page.querySelector(".work-area"):null
setHold("locked",!!(lock&&lock.classList&&!lock.classList.contains("hidden")))
setHold("terminal",!!(work&&work.classList&&work.classList.contains("maximized")))
}
function onVisibility(){setHold("hidden",!!page.hidden)}
function onResize(){
measure()
if(!state.handle)draw()
}
function lookSignature(){
const colors=palette()
return [colors.solid[0],colors.solid[1],colors.solidSpark,backgroundTint(colors.base,1),backgroundTint(colors.glowFirst,colors.glowFirst.alpha),motion(),webkit(),zoomFactor()].join("|")
}
function onLookChange(){
state.palette=null
const signature=lookSignature()
if(signature===state.signature)return
paintTint()
state.signature=signature
refresh()
}
function onMutations(records){
let look=false
let cover=false
records.forEach((record)=>{if(record.target===root)look=true;else cover=true})
if(cover)syncCover()
if(look)onLookChange()
}
function setPreview(previewCanvas,style){
if(!previewCanvas||BACKGROUND_STYLES.indexOf(style)===-1){state.preview=null;refresh();return}
const scene=backgroundThumbnailScene(previewCanvas,page)
state.preview={style:style,surface:previewCanvas.getContext("2d"),scene:scene,scale:previewCanvas.width/scene.width}
refresh()
}
function clearPreview(){
if(!state.preview)return
const preview=state.preview
state.preview=null
backgroundPaintThumbnail(preview.surface&&preview.surface.canvas?preview.surface.canvas:null,preview.style,palette(),page)
refresh()
}
function start(){
if(state.started)return engine
state.started=true
page.addEventListener("visibilitychange",onVisibility)
view.addEventListener("resize",onResize)
const Observer=environment.MutationObserver||view.MutationObserver
if(typeof Observer==="function"){
state.observer=new Observer(onMutations)
state.observer.observe(root,{attributes:true,attributeFilter:["data-motion","data-theme","data-zoom","style","class"]})
const lock=page.getElementById?page.getElementById("lockOverlay"):null
const work=page.querySelector?page.querySelector(".work-area"):null
if(lock)state.observer.observe(lock,{attributes:true,attributeFilter:["class"]})
if(work)state.observer.observe(work,{attributes:true,attributeFilter:["class"]})
}
if(page.hidden)state.holds.push("hidden")
syncCover()
state.signature=lookSignature()
refresh()
if(typeof view.bridgeCall==="function")view.bridgeCall("theme.background").then((saved)=>{if(saved&&typeof saved==="object")apply(saved)}).catch(()=>{})
return engine
}
const engine={setScope:setScope,scope:()=>state.scope?Object.assign({},state.scope):null,paintStill:paintStill,start:start,apply:apply,hold:hold,release:release,status:status,refresh:refresh,setPreview:setPreview,clearPreview:clearPreview,palette:palette,onChange:(listener)=>{if(typeof listener==="function")state.listeners.push(listener)},offChange:(listener)=>{state.listeners=state.listeners.filter((entry)=>entry!==listener)}}
return engine
}
function backgroundThumbnailScene(canvas,page){
if(canvas.backgroundScene)return canvas.backgroundScene
const scene=createBackgroundScene(320,180,{seed:4177,maximumParticles:26,minimumParticles:26,linkDistance:62,cell:11,tailLength:7,stars:22,lineWidth:1})
scene.grain=backgroundGrainTile(page)
canvas.backgroundScene=scene
return scene
}
function backgroundPaintThumbnail(canvas,style,palette,page){
if(!canvas||typeof canvas.getContext!=="function"||!BACKGROUND_PAINTERS[style])return false
const surface=canvas.getContext("2d")
if(!surface)return false
const scene=backgroundThumbnailScene(canvas,page)
const scale=canvas.width/scene.width
surface.setTransform(scale,0,0,scale,0,0)
surface.globalAlpha=1
surface.clearRect(0,0,scene.width,scene.height)
BACKGROUND_PAINTERS[style](surface,scene,{clock:BACKGROUND_START_CLOCK,palette:palette,particleScale:1,pointerLinks:false,pointerX:-9999,pointerY:-9999,boost:2})
return true
}
if(typeof window!=="undefined"&&typeof document!=="undefined"&&typeof document.getElementById==="function"){
const backgroundStart=()=>{
const layer=document.getElementById("appBackground")
if(layer&&!window.backgroundEngine)window.backgroundEngine=createBackgroundEngine({window:window,document:document,layer:layer,canvas:document.getElementById("appBackgroundCanvas")}).start()
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",backgroundStart)
else backgroundStart()
}
if(typeof module!=="undefined"&&module.exports)module.exports={BACKGROUND_STYLES,BACKGROUND_LOOP_STYLES,BACKGROUND_DEFAULTS,BACKGROUND_WASH_PEAK_ALPHA,BACKGROUND_TEXT_CONTRAST,backgroundSafeAlpha,BACKGROUND_SLOW_FRAME_MILLISECONDS,BACKGROUND_SLOW_WINDOW_MILLISECONDS,BACKGROUND_LEVEL_STATIC,backgroundClampLevel,backgroundNormalize,backgroundReadAttributes,backgroundLimits,backgroundPlan,createBackgroundWatchdog,backgroundParseColor,backgroundTint,backgroundBlend,backgroundContrast,backgroundPalette,createBackgroundScene,backgroundStatusText,backgroundPaintThumbnail,createBackgroundEngine,BACKGROUND_PAINTERS,backgroundScopeNormalize,backgroundScopeSettings,backgroundTintedPalette}
