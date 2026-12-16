const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const B=require("../../UI/js/components/background.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const DARK={"--bg":"#05060a","--text":"#eaf6ff","--text-dim":"#9fb3c8","--glass-bg":"rgba(255,255,255,0.06)","--accent-a":"#3b82f6","--accent-b":"#a855f7","--bg-blob-a":"#3b82f688","--bg-blob-b":"#a855f788"}
function fakeEnvironment(options){
const settings=options||{}
const frames=[]
const operations=[]
const bridgeCalls=[]
const listeners={window:{},document:{}}
const attributes=Object.assign({"data-motion":"full"},settings.attributes||{})
const classes=new Set(settings.classes||[])
const lockClasses=new Set(["lock-overlay","hidden"])
const workClasses=new Set(["work-area"])
const tokens=Object.assign({},DARK,settings.tokens||{})
let nextHandle=1
const root={getAttribute:(name)=>Object.prototype.hasOwnProperty.call(attributes,name)?attributes[name]:null,setAttribute:(name,value)=>{attributes[name]=String(value)},classList:{contains:(name)=>classes.has(name)}}
const surface=new Proxy({},{get:(target,key)=>{
if(Object.prototype.hasOwnProperty.call(target,key))return target[key]
if(key==="canvas")return undefined
if(key==="createLinearGradient"||key==="createRadialGradient")return ()=>({addColorStop(){}})
return ()=>{operations.push(key)}
},set:(target,key,value)=>{target[key]=value;return true}})
const canvas={width:1,height:1,getContext:()=>surface}
const layer={clientWidth:settings.width||1280,clientHeight:settings.height||720,style:{values:{},setProperty(name,value){this.values[name]=value}}}
const lock={classList:{contains:(name)=>lockClasses.has(name)}}
const work={classList:{contains:(name)=>workClasses.has(name)}}
const observed=[]
let observerCallback=null
function Observer(callback){observerCallback=callback}
Observer.prototype.observe=function(target,config){observed.push({target,config})}
const listen=(store)=>({add:(type,handler)=>{(store[type]=store[type]||[]).push(handler)},remove:(type,handler)=>{store[type]=(store[type]||[]).filter((entry)=>entry!==handler)}})
const windowListeners=listen(listeners.window)
const documentListeners=listen(listeners.document)
const view={devicePixelRatio:settings.devicePixelRatio||1,innerWidth:1280,innerHeight:720,requestAnimationFrame:(callback)=>{const handle=nextHandle++;frames.push({handle,callback});return handle},cancelAnimationFrame:(handle)=>{const index=frames.findIndex((frame)=>frame.handle===handle);if(index>=0)frames.splice(index,1)},addEventListener:windowListeners.add,removeEventListener:windowListeners.remove,getComputedStyle:()=>({getPropertyValue:(name)=>tokens[name]||""}),MutationObserver:Observer}
if(settings.bridge)view.bridgeCall=(pathName,args)=>{bridgeCalls.push(pathName);return Promise.resolve(settings.bridge)}
const page={documentElement:root,hidden:!!settings.hidden,addEventListener:documentListeners.add,removeEventListener:documentListeners.remove,getElementById:(id)=>id==="lockOverlay"?lock:null,querySelector:(selector)=>selector===".work-area"?work:null,createElement:()=>({})}
const engine=B.createBackgroundEngine({window:view,document:page,layer,canvas})
return {engine,frames,operations,bridgeCalls,listeners,attributes,classes,tokens,canvas,layer,page,view,observed,
step(time){frames.splice(0).forEach((frame)=>frame.callback(time))},
run(from,to,stepMilliseconds){let time=from;while(time<=to){this.step(time);time+=stepMilliseconds}return time},
count(name){return operations.filter((entry)=>entry===name).length},
fire(target,type,event){(listeners[target][type]||[]).slice().forEach((handler)=>handler(event||{}))},
setLocked(locked){if(locked)lockClasses.delete("hidden");else lockClasses.add("hidden");observerCallback([{target:lock}])},
setTerminalFull(full){if(full)workClasses.add("maximized");else workClasses.delete("maximized");observerCallback([{target:work}])},
setRoot(name,value){attributes[name]=value;observerCallback([{target:root}])},
setToken(name,value){tokens[name]=value;observerCallback([{target:root}])}}
}
check("seven styles with Calm as the default",B.BACKGROUND_STYLES.join(",")==="calm,aurora,constellation,grid,matrix,noise,none"&&B.BACKGROUND_DEFAULTS.style==="calm"&&B.BACKGROUND_DEFAULTS.intensity===60&&B.BACKGROUND_DEFAULTS.speed===50&&B.BACKGROUND_DEFAULTS.pointer===true)
check("only the canvas styles need the frame loop",B.BACKGROUND_LOOP_STYLES.join(",")==="constellation,grid,matrix")
check("normalize keeps good values",JSON.stringify(B.backgroundNormalize({style:" Grid ",intensity:"35",speed:80,pointer:false}))===JSON.stringify({style:"grid",intensity:35,speed:80,pointer:false}))
check("normalize falls back on junk",[null,undefined,7,"x",{style:"neon",intensity:"big",speed:NaN,pointer:"yes"},{style:5,intensity:true,speed:null}].every((value)=>JSON.stringify(B.backgroundNormalize(value))===JSON.stringify(B.BACKGROUND_DEFAULTS)))
check("levels are clamped to 0..100",B.backgroundNormalize({intensity:-5,speed:400}).intensity===0&&B.backgroundNormalize({intensity:-5,speed:400}).speed===100&&B.backgroundClampLevel(49.6,0)===50)
const attributeReader=(values)=>({getAttribute:(name)=>Object.prototype.hasOwnProperty.call(values,name)?values[name]:null})
check("no boot attributes means the defaults",JSON.stringify(B.backgroundReadAttributes(attributeReader({})))===JSON.stringify(B.BACKGROUND_DEFAULTS))
check("boot attributes are read",JSON.stringify(B.backgroundReadAttributes(attributeReader({"data-background":"matrix","data-background-intensity":"20","data-background-speed":"0","data-background-pointer":"off"})))===JSON.stringify({style:"matrix",intensity:20,speed:0,pointer:false}))
const desktop=B.backgroundLimits(false)
const kali=B.backgroundLimits(true)
check("WebKitGTK limits",kali.framesPerSecond===30&&kali.pixelRatio===1&&kali.maximumParticles===40&&kali.pointerLinks===false&&kali.intensityCap===60)
check("WebView2 limits",desktop.framesPerSecond===60&&desktop.maximumParticles===90&&desktop.pointerLinks===true&&desktop.intensityCap===100)
const planKali=B.backgroundPlan({style:"constellation",intensity:100,speed:50,pointer:true},{webkit:true,motion:"full",level:0,holds:[]})
check("plan on WebKitGTK caps intensity, frames and pointer links",planKali.strength===0.6&&planKali.framesPerSecond===30&&planKali.pointerLinks===false&&planKali.animate===true&&planKali.maximumParticles===40)
const planDesktop=B.backgroundPlan({style:"constellation",intensity:100,speed:50,pointer:true},{webkit:false,motion:"full",level:0,holds:[]})
check("plan on WebView2 runs full",planDesktop.strength===1&&planDesktop.framesPerSecond===60&&planDesktop.pointerLinks===true&&planDesktop.state==="running")
check("pointer links only for Constellation with the switch on",B.backgroundPlan({style:"grid",pointer:true},{}).pointerLinks===false&&B.backgroundPlan({style:"constellation",pointer:false},{}).pointerLinks===false)
check("Reduce makes every moving style static",["aurora","constellation","grid","matrix"].every((style)=>{const plan=B.backgroundPlan({style},{motion:"reduce"});return plan.animate===false&&plan.live===false&&plan.state==="static"&&plan.reason==="motion"}))
check("still styles never animate",["calm","noise","none"].every((style)=>{const plan=B.backgroundPlan({style},{motion:"full"});return plan.animate===false&&plan.state==="still"}))
check("a hold pauses",(()=>{const plan=B.backgroundPlan({style:"grid"},{holds:["hidden"]});return plan.animate===false&&plan.state==="paused"&&plan.reason==="hidden"})())
check("speed 0 is a still frame",B.backgroundPlan({style:"matrix",speed:0},{}).animate===false&&B.backgroundPlan({style:"matrix",speed:0},{}).reason==="speed")
check("watchdog levels: half, 15 fps, static",B.backgroundPlan({style:"grid"},{level:1}).particleScale===0.5&&B.backgroundPlan({style:"grid"},{level:1}).framesPerSecond===60&&B.backgroundPlan({style:"grid"},{level:2}).framesPerSecond===15&&B.backgroundPlan({style:"grid"},{level:3}).animate===false&&B.backgroundPlan({style:"grid"},{level:3}).reason==="slow")
check("speed maps to the aurora pace",B.backgroundPlan({style:"aurora",speed:100},{}).pace===0.5&&B.backgroundPlan({style:"aurora",speed:25},{}).pace===2)
function feedFor(watchdog,start,duration,frame){let now=start;const end=start+duration;while(now<end){now+=frame;watchdog.feed(frame,now)}return now}
const dog=B.createBackgroundWatchdog()
let clock=feedFor(dog,0,10000,16)
check("fast frames never step down",dog.level()===0)
clock=feedFor(dog,clock,2500,50)
check("slow for under 3 s does not step down",dog.level()===0)
clock=feedFor(dog,clock,400,10)
clock=feedFor(dog,clock,2500,50)
check("a recovery restarts the 3 s window",dog.level()===0)
clock=feedFor(dog,clock,1200,50)
check("over 42 ms for 3 s steps to half the particles",dog.level()===1)
clock=feedFor(dog,clock,3400,50)
check("still slow steps to 15 fps",dog.level()===2)
clock=feedFor(dog,clock,3400,50)
check("still slow steps to static",dog.level()===3)
clock=feedFor(dog,clock,60000,8)
check("the watchdog never steps up again",dog.level()===3)
clock=feedFor(dog,clock,9000,90)
check("and never goes past static",dog.level()===3)
const sleepy=B.createBackgroundWatchdog()
for(let index=0;index<10;index+=1)sleepy.feed(5000,index*5000)
check("a suspended window is not counted as slow frames",sleepy.level()===0)
const calm=fakeEnvironment({})
calm.engine.start()
check("Calm starts no loop and keeps the canvas at 1 pixel",calm.frames.length===0&&calm.canvas.width===1&&calm.attributes["data-background"]==="calm"&&calm.attributes["data-background-state"]==="still")
check("Calm at the default intensity is the look of today",calm.layer.style.values["--background-strength"]==="0.60")
const live=fakeEnvironment({attributes:{"data-background":"constellation"},bridge:{style:"constellation",intensity:60,speed:50,pointer:true}})
live.engine.start()
check("a canvas style starts exactly one loop",live.frames.length===1&&live.engine.status().state==="running"&&live.canvas.width===1280&&live.canvas.height===720)
live.run(1000,2000,16)
check("the loop keeps one frame request alive",live.frames.length===1&&live.count("clearRect")>40)
check("settings are read from the bridge once and never per frame",live.bridgeCalls.join(",")==="theme.background")
check("one pointer listener while Constellation reacts to the pointer",(live.listeners.window.pointermove||[]).length===1)
for(let index=0;index<200;index+=1)live.fire("window","pointermove",{clientX:index,clientY:index})
check("pointer moves never reach the bridge",live.bridgeCalls.length===1)
live.engine.apply({pointer:false})
check("the pointer listener is removed when the switch is off",(live.listeners.window.pointermove||[]).length===0)
live.page.hidden=true
live.fire("document","visibilitychange")
const drawsWhenHidden=live.count("clearRect")
live.run(3000,4000,16)
check("a hidden window stops the loop",live.frames.length===0&&live.engine.status().state==="paused"&&live.engine.status().reason==="hidden"&&live.count("clearRect")===drawsWhenHidden)
live.page.hidden=false
live.fire("document","visibilitychange")
check("showing the window resumes",live.frames.length===1&&live.engine.status().state==="running")
live.setLocked(true)
check("the lock screen pauses",live.frames.length===0&&live.engine.status().reason==="locked")
live.setLocked(false)
live.setTerminalFull(true)
check("full terminal mode pauses",live.frames.length===0&&live.engine.status().reason==="terminal")
live.setTerminalFull(false)
live.engine.hold("job")
check("another component can hold the effects for a heavy job",live.frames.length===0&&live.engine.status().reason==="job")
live.engine.hold("job")
live.engine.release("job")
check("releasing the hold resumes",live.frames.length===1)
const beforeReduce=live.count("clearRect")
live.setRoot("data-motion","reduce")
check("Reduce stops the loop in JavaScript and draws one static frame",live.frames.length===0&&live.count("clearRect")===beforeReduce+1&&live.attributes["data-background-state"]==="static")
live.run(5000,6000,16)
check("nothing is drawn while reduced",live.count("clearRect")===beforeReduce+1)
live.setRoot("data-motion","full")
check("Full starts it again",live.frames.length===1)
live.engine.apply({style:"aurora"})
check("a CSS style stops the canvas loop and frees the canvas",live.frames.length===0&&live.canvas.width===1&&live.attributes["data-background"]==="aurora"&&live.attributes["data-background-state"]==="running")
live.engine.apply({speed:100})
check("speed reaches the CSS pace variable",live.layer.style.values["--background-pace"]==="0.500")
live.setRoot("data-motion","reduce")
check("Reduce marks the CSS style static too",live.attributes["data-background-state"]==="static")
const slow=fakeEnvironment({attributes:{"data-background":"constellation"}})
slow.engine.start()
let now=slow.run(0,2000,16)
slow.operations.length=0
slow.step(now)
const fullDots=slow.count("arc")
now=slow.run(now+50,now+3600,50)
check("slow frames step the engine down to half the particles",slow.engine.status().level===1&&slow.frames.length===1)
slow.operations.length=0
slow.step(now)
const halfDots=slow.count("arc")
check("half the particles are drawn",fullDots>=28&&halfDots===Math.ceil(fullDots/2),fullDots+" then "+halfDots)
now=slow.run(now+50,now+3600,50)
check("then 15 frames a second",slow.engine.status().level===2&&slow.frames.length===1)
slow.operations.length=0
const startSecond=now+50
let end=slow.run(startSecond,startSecond+1000,8)
const drawsInSecond=slow.count("clearRect")
check("15 fps draws about 15 frames in a second",drawsInSecond>=13&&drawsInSecond<=17,String(drawsInSecond))
now=slow.run(end,end+4000,50)
check("then static with the loop stopped",slow.engine.status().level===3&&slow.frames.length===0&&slow.engine.status().state==="static"&&slow.engine.status().reason==="slow")
slow.engine.apply({style:"grid"})
slow.engine.apply({intensity:90})
slow.engine.hold("job")
slow.engine.release("job")
check("a stepped down session never starts the loop again",slow.frames.length===0&&slow.engine.status().level===3)
check("the status line explains the step down",/frames were slow/.test(B.backgroundStatusText(slow.engine.status())))
const webkit=fakeEnvironment({attributes:{"data-background":"constellation","data-background-intensity":"100"},classes:["engine-webkit"],devicePixelRatio:2})
webkit.engine.start()
check("WebKitGTK uses device pixel ratio 1",webkit.canvas.width===1280&&webkit.canvas.height===720)
check("WebKitGTK caps intensity at 60",webkit.layer.style.values["--background-strength"]==="0.60")
check("WebKitGTK gets no pointer listener",(webkit.listeners.window.pointermove||[]).length===0)
webkit.run(0,100,16)
webkit.operations.length=0
webkit.run(1000,1990,10)
const webkitDraws=webkit.count("clearRect")
check("WebKitGTK draws at 30 fps",webkitDraws>=28&&webkitDraws<=32,String(webkitDraws))
webkit.operations.length=0
webkit.step(3000)
check("WebKitGTK draws at most 40 particles",webkit.count("arc")<=40&&webkit.count("arc")>0,String(webkit.count("arc")))
const wide=fakeEnvironment({attributes:{"data-background":"grid"},devicePixelRatio:2,width:3840,height:2160})
wide.engine.start()
check("the canvas stays inside the pixel budget on a 4K window",wide.canvas.width*wide.canvas.height<=3300000,wide.canvas.width+"x"+wide.canvas.height)
const desktopRatio=fakeEnvironment({attributes:{"data-background":"grid"},devicePixelRatio:2})
desktopRatio.engine.start()
check("WebView2 limits the device pixel ratio to 1.5",desktopRatio.canvas.width===1920)
const matrix=fakeEnvironment({attributes:{"data-background":"matrix"}})
matrix.engine.start()
matrix.run(0,100,16)
matrix.operations.length=0
matrix.run(1000,1992,8)
check("Matrix rain redraws about 12 times a second",matrix.count("clearRect")>=11&&matrix.count("clearRect")<=13,String(matrix.count("clearRect")))
const preview=fakeEnvironment({})
preview.engine.start()
const thumbnailOperations=[]
const thumbnail={width:320,height:180,getContext:()=>new Proxy({},{get:(target,key)=>Object.prototype.hasOwnProperty.call(target,key)?target[key]:key==="canvas"?thumbnail:(key==="createLinearGradient"||key==="createRadialGradient")?()=>({addColorStop(){}}):()=>{thumbnailOperations.push(key)},set:(target,key,value)=>{target[key]=value;return true}})}
check("every style can paint a static thumbnail",B.BACKGROUND_STYLES.every((style)=>B.backgroundPaintThumbnail(thumbnail,style,preview.engine.palette(),preview.page)===true)&&preview.frames.length===0)
preview.engine.setPreview(thumbnail,"grid")
check("only a hovered thumbnail animates, in the same single loop",preview.frames.length===1)
preview.run(0,200,16)
preview.engine.clearPreview()
check("leaving the thumbnail stops the loop",preview.frames.length===0)
preview.setRoot("data-motion","reduce")
preview.engine.setPreview(thumbnail,"grid")
check("thumbnails stay still under Reduce",preview.frames.length===0)
const hiddenStart=fakeEnvironment({attributes:{"data-background":"grid"},hidden:true})
hiddenStart.engine.start()
check("a window that starts hidden starts paused",hiddenStart.frames.length===0&&hiddenStart.engine.status().reason==="hidden")
const look=fakeEnvironment({attributes:{"data-background":"grid"}})
look.engine.start()
const firstColor=look.engine.palette().solid[0]
look.setToken("--accent-a","#22c55e")
check("an accent change is picked up without a restart",look.engine.palette().solid[0]!==firstColor&&look.frames.length===1)
const tokens=JSON.parse(read("UI","js","theme-tokens.json"))
const accents=[["#3b82f6","#a855f7"],["#14b8a6","#06b6d4"],["#f43f5e","#ec4899"],["#f59e0b","#f97316"],["#22c55e","#84cc16"],["#6366f1","#8b5cf6"],["#d4af37","#c0c0c0"],["#ffffff","#ffff00"],["#000000","#101010"]]
const weak=[]
;["dark","light","royal"].forEach((theme)=>accents.forEach((pair)=>{
const palette=B.backgroundPalette((name)=>name==="--accent-a"?pair[0]:name==="--accent-b"?pair[1]:tokens[theme][name.slice(2)])
const safeAlpha=B.backgroundSafeAlpha(palette)
B.BACKGROUND_STYLES.forEach((style)=>{
const plan=B.backgroundPlan({style,intensity:100},{safeAlpha})
const alpha=plan.washStrength*B.BACKGROUND_WASH_PEAK_ALPHA[style]
;[palette.first,palette.second].forEach((color)=>{
const under=B.backgroundBlend(color,alpha,palette.base)
const onGlass=B.backgroundBlend(palette.glass,palette.glass.alpha,under)
const lowest=Math.min(B.backgroundContrast(palette.dim,under),B.backgroundContrast(palette.dim,onGlass),B.backgroundContrast(palette.text,under),B.backgroundContrast(palette.text,onGlass))
if(lowest<4.5)weak.push(theme+" "+style+" "+pair.join("/")+" "+lowest.toFixed(2))
})
})
}))
check("text and dim text keep 4.5 to 1 over every style at intensity 100 in Dark, Light and Royal",weak.length===0,weak.slice(0,6).join("; "))
const css=read("UI","css","background.css")
const percent=(pattern)=>{const match=pattern.exec(css);return match?Number(match[1])/100:-1}
const auroraCenter=percent(/\.background-ribbon-a\{[^}]*?var\(--accent-a\) (\d+)%/)
const auroraMiddle=percent(/\.background-ribbon-a\{[^}]*?var\(--accent-a\) \d+%,transparent\),color-mix\(in srgb,var\(--accent-a\) \d+%,transparent\) \d+%,color-mix\(in srgb,var\(--accent-a\) (\d+)%/)
check("the aurora peak in the stylesheet matches the contrast budget",auroraCenter>0&&auroraMiddle>0&&auroraCenter+(1-auroraCenter)*auroraMiddle<=B.BACKGROUND_WASH_PEAK_ALPHA.aurora+0.005,auroraCenter+" "+auroraMiddle)
const noiseLine=percent(/data-background="noise"\] \.background-wash\{[^}]*?linear-gradient\(135deg,color-mix\(in srgb,var\(--accent-a\) (\d+)%/)
const noiseCorner=percent(/data-background="noise"\] \.background-wash\{[^}]*?radial-gradient\([^,]*,color-mix\(in srgb,var\(--accent-b\) (\d+)%/)
check("the noise gradient peak matches the contrast budget",noiseLine>0&&noiseCorner>0&&noiseLine+(1-noiseLine)*noiseCorner<=B.BACKGROUND_WASH_PEAK_ALPHA.noise+0.005)
check("the grid horizon glow matches the contrast budget",percent(/data-background="grid"\] \.background-wash\{[^}]*?var\(--accent-b\) (\d+)%/)<=B.BACKGROUND_WASH_PEAK_ALPHA.grid&&percent(/data-background="grid"\] \.background-wash\{[^}]*?var\(--accent-b\) (\d+)%/)>0)
check("the constellation and matrix wash matches the contrast budget",percent(/data-background="matrix"\] \.background-wash\{[^}]*?var\(--accent-a\) (\d+)%/)<=B.BACKGROUND_WASH_PEAK_ALPHA.matrix&&percent(/data-background="matrix"\] \.background-wash\{[^}]*?var\(--accent-a\) (\d+)%/)>0)
check("the washes use the safe strength variable",(css.match(/opacity:var\(--background-wash\)/g)||[]).length>=4)
check("the stylesheet animates only transform",css.split("\n").filter((line)=>line.indexOf("@keyframes")===0).length===3&&css.split("\n").filter((line)=>line.indexOf("@keyframes")===0).every((line)=>!/(opacity|filter|width|height|top|left|box-shadow)\s*:/.test(line))&&/@keyframes background-ribbon-a\{from\{transform:/.test(css))
check("no backdrop-filter and no blur on a moving element",!/backdrop-filter/.test(css)&&!/\.background-ribbon[^{]*\{[^}]*filter/.test(css)&&!/\.background-canvas[^{]*\{[^}]*filter/.test(css))
check("Reduce and the static state remove the CSS animation",/html\[data-background-state="static"\] \.background-ribbon,html\[data-motion="reduce"\] \.background-ribbon\{animation:none\}/.test(css)&&/html\[data-background-state="paused"\] \.background-ribbon\{animation-play-state:paused\}/.test(css))
check("no blank lines and one rule per line in the stylesheet",css.split("\n").filter((line)=>line.trim()).every((line)=>/^(@keyframes [a-z-]+\{.*\}\}|[^{}]+\{[^{}]*\})$/.test(line))&&!/\n\n/.test(css))
const main=read("UI","windows","main.html")
check("one background layer sits before #root and the old blobs are gone",main.indexOf('id="appBackground"')>0&&main.indexOf('id="appBackground"')<main.indexOf('id="root"')&&!/class="blob /.test(main)&&(main.match(/<canvas class="background-canvas"/g)||[]).length===1)
check("the stylesheet and the scripts are linked locally",main.indexOf('<link rel="stylesheet" href="../css/background.css">')>0&&main.indexOf('<script src="../js/components/background.js"></script>')>0&&main.indexOf('<script src="../js/components/background-settings.js"></script>')>main.indexOf('<script src="../js/components/background.js"></script>'))
const source=read("UI","js","components","background.js")
check("the engine has one requestAnimationFrame call site pair and no timers",(source.match(/requestAnimationFrame\(/g)||[]).length===2&&!/setInterval|setTimeout/.test(source))
check("the engine calls the bridge once, at start",(source.match(/bridgeCall\(/g)||[]).length===1&&/function start\(\)[\s\S]*bridgeCall\("theme\.background"\)/.test(source))
check("status text covers every state",["still","running","paused","static"].every((state)=>B.backgroundStatusText({style:"grid",state,reason:state==="paused"?"hidden":state==="static"?"motion":"",level:0}).length>0)&&B.backgroundStatusText({style:"none",state:"still",reason:"",level:0})==="Flat color, nothing is drawn.")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
