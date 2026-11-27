const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const Z=require("../../UI/js/components/ui-zoom.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const near=(a,b)=>Math.abs(a-b)<1e-9
check("levels are 80 to 150 in steps of 10",JSON.stringify(Z.UI_ZOOM_LEVELS)==="[80,90,100,110,120,130,140,150]"&&Z.UI_ZOOM_DEFAULT===100)
check("clamp keeps valid levels",Z.UI_ZOOM_LEVELS.every((level)=>Z.uiZoomClamp(level)===level))
check("clamp rounds to a step and bounds the range",Z.uiZoomClamp(104)===100&&Z.uiZoomClamp(106)===110&&Z.uiZoomClamp(10)===80&&Z.uiZoomClamp(999)===150&&Z.uiZoomClamp("120")===120)
check("clamp falls back to 100 on junk",[null,undefined,"",true,false,"big",NaN,{}].every((value)=>Z.uiZoomClamp(value)===100))
check("step in and out",Z.uiZoomStep(100,1)===110&&Z.uiZoomStep(100,-1)===90&&Z.uiZoomStep(150,1)===150&&Z.uiZoomStep(80,-1)===80)
check("step 0 resets",Z.uiZoomStep(140,0)===100&&Z.uiZoomStep(80,0)===100)
let walk=100,ups=0
while(Z.uiZoomStep(walk,1)!==walk){walk=Z.uiZoomStep(walk,1);ups++}
check("five presses reach 150 and then stop",ups===5&&walk===150)
const key=(k,code,extra)=>Object.assign({type:"keydown",key:k,code,ctrlKey:true,shiftKey:false,altKey:false,metaKey:false},extra||{})
check("Ctrl+= zooms in",Z.uiZoomKeyDirection(key("=","Equal"))===1)
check("Ctrl+Shift+= (Ctrl++) zooms in",Z.uiZoomKeyDirection(key("+","Equal",{shiftKey:true}))===1)
check("numpad plus zooms in",Z.uiZoomKeyDirection(key("+","NumpadAdd"))===1)
check("Ctrl+- zooms out",Z.uiZoomKeyDirection(key("-","Minus"))===-1&&Z.uiZoomKeyDirection(key("-","NumpadSubtract"))===-1)
check("Ctrl+0 resets",Z.uiZoomKeyDirection(key("0","Digit0"))===0&&Z.uiZoomKeyDirection(key("0","Numpad0"))===0)
check("a layout where = sits on Shift+0 still zooms in",Z.uiZoomKeyDirection(key("=","Digit0",{shiftKey:true}))===1)
check("other layouts fall back to the physical key",Z.uiZoomKeyDirection(key("´","Equal"))===1&&Z.uiZoomKeyDirection(key("ß","Minus"))===-1)
check("without Ctrl nothing happens",Z.uiZoomKeyDirection(key("=","Equal",{ctrlKey:false}))===null&&Z.uiZoomKeyDirection(key("0","Digit0",{ctrlKey:false}))===null)
check("AltGr (Ctrl+Alt) and Meta are left alone",Z.uiZoomKeyDirection(key("=","Equal",{altKey:true}))===null&&Z.uiZoomKeyDirection(key("-","Minus",{metaKey:true}))===null)
check("note editor Ctrl+Alt+0 is not a zoom key",Z.uiZoomKeyDirection(key("0","Digit0",{altKey:true}))===null)
check("Ctrl+Shift+0, Ctrl+Shift+- and terminal Ctrl+1 are not zoom keys",Z.uiZoomKeyDirection(key(")","Digit0",{shiftKey:true}))===null&&Z.uiZoomKeyDirection(key("_","Minus",{shiftKey:true}))===null&&Z.uiZoomKeyDirection(key("1","Digit1"))===null)
check("keyup is ignored",Z.uiZoomKeyDirection(key("=","Equal",{type:"keyup"}))===null)
check("keys inside the full terminal belong to the program",Z.uiZoomKeyBelongsToTerminal({closest:(selector)=>selector===".terminal-emu-host"?{}:null})&&!Z.uiZoomKeyBelongsToTerminal({closest:()=>null})&&!Z.uiZoomKeyBelongsToTerminal(null))
check("value scaling",Z.uiZoomScaleValue(150,1.5)===100&&Z.uiZoomScaleValue(80,0.8)===100&&Z.uiZoomScaleValue(42,1)===42)
const scaled=Z.uiZoomScaleRect({left:150,top:30,width:300,height:75,right:450,bottom:105},1.5)
check("rect scaling keeps every edge consistent",scaled.left===100&&scaled.top===20&&scaled.width===200&&scaled.height===50&&scaled.right===300&&scaled.bottom===70&&scaled.x===100&&scaled.y===20)
const same={left:1,top:2,width:3,height:4}
check("factor 1 returns the very same rect",Z.uiZoomScaleRect(same,1)===same)
const list=Z.uiZoomScaleRectList([{left:12,top:0,width:24,height:12}],1.2)
check("rect lists scale and keep item()",list.length===1&&near(list[0].left,10)&&near(list.item(0).width,20)&&list.item(3)===null)
check("calibration: rects carry the zoom (Chromium)",near(Z.uiZoomRectScaleFrom(150,100),1.5))
check("calibration: rects already unzoomed (older engines)",Z.uiZoomRectScaleFrom(100,100)===1)
check("calibration: broken measure means no scaling",Z.uiZoomRectScaleFrom(0,100)===1&&Z.uiZoomRectScaleFrom(NaN,100)===1)
check("viewport units that grow with zoom are divided back",near(Z.uiZoomViewportUnitScaleFrom(1060.5,707,1.5),1/1.5))
check("viewport units that do not grow stay",Z.uiZoomViewportUnitScaleFrom(707,707,1.5)===1)
check("viewport units at 100% stay",Z.uiZoomViewportUnitScaleFrom(707,707,1)===1)
function fakeScope(zoom){
function Element(){}
Element.prototype.getBoundingClientRect=function(){return {left:this.cssLeft*zoom,top:this.cssTop*zoom,width:this.cssWidth*zoom,height:this.cssHeight*zoom}}
Element.prototype.getClientRects=function(){return [{left:this.cssLeft*zoom,top:this.cssTop*zoom,width:this.cssWidth*zoom,height:this.cssHeight*zoom}]}
function Range(){}
Range.prototype.getBoundingClientRect=function(){return {left:40*zoom,top:10*zoom,width:8*zoom,height:16*zoom}}
function MouseEvent(viewportX,viewportY){this.viewportX=viewportX;this.viewportY=viewportY}
;["clientX","pageX","x"].forEach((name)=>Object.defineProperty(MouseEvent.prototype,name,{configurable:true,enumerable:true,get(){return this.viewportX}}))
;["clientY","pageY","y"].forEach((name)=>Object.defineProperty(MouseEvent.prototype,name,{configurable:true,enumerable:true,get(){return this.viewportY}}))
function Document(){}
const hits=[]
Document.prototype.elementFromPoint=function(x,y){hits.push([x,y]);return "hit"}
Document.prototype.caretRangeFromPoint=function(x,y){hits.push([x,y]);return "range"}
const scope={Element,Range,MouseEvent,Document,hits}
Object.defineProperty(scope,"innerWidth",{configurable:true,enumerable:true,get(){return 1500}})
Object.defineProperty(scope,"innerHeight",{configurable:true,enumerable:true,get(){return 900}})
return scope
}
function element(Element,left,top,width,height){const el=new Element();el.cssLeft=left;el.cssTop=top;el.cssWidth=width;el.cssHeight=height;return el}
const scope=fakeScope(1.5)
check("install patches once",Z.uiZoomInstall(scope)===true&&Z.uiZoomInstall(scope)===false)
Z.uiZoomState.zoom=1;Z.uiZoomState.rectScale=1
const button=element(scope.Element,100,40,80,30)
const atOne=button.getBoundingClientRect()
check("100%: rects pass through untouched",atOne.left===150&&atOne.width===120)
check("100%: pointer and viewport pass through",new scope.MouseEvent(300,90).clientX===300&&scope.innerWidth===1500)
Z.uiZoomState.zoom=1.5;Z.uiZoomState.rectScale=1.5
const rect=button.getBoundingClientRect()
check("150%: element rects come back in CSS px",near(rect.left,100)&&near(rect.top,40)&&near(rect.width,80)&&near(rect.height,30)&&near(rect.right,180)&&near(rect.bottom,70))
check("150%: getClientRects too",near(button.getClientRects()[0].left,100)&&near(button.getClientRects().item(0).width,80))
check("150%: text range rects too",near(new scope.Range().getBoundingClientRect().left,40))
const press=new scope.MouseEvent(270,105)
check("150%: pointer positions come back in CSS px",near(press.clientX,180)&&near(press.clientY,70)&&near(press.pageX,180)&&near(press.y,70))
check("150%: viewport size comes back in CSS px",near(scope.innerWidth,1000)&&near(scope.innerHeight,600))
check("150%: native viewport is kept for calibration",Z.uiZoomState.native.innerHeight()===900&&typeof Z.uiZoomState.native.rect==="function")
const doc=new scope.Document()
doc.elementFromPoint(100,40)
doc.caretRangeFromPoint(10,20)
check("150%: hit tests get viewport px back",JSON.stringify(scope.hits)==="[[150,60],[15,30]]")
const pointerOverButton=new scope.MouseEvent(150+80*1.5-1,60+1)
check("150%: a pointer at the button's right edge is inside its CSS rect",pointerOverButton.clientX<rect.right&&pointerOverButton.clientX>rect.left)
const popoverWidth=300,margin=8
const left=Math.max(margin,Math.min(rect.left,scope.innerWidth-popoverWidth-margin))
check("150%: popover clamping uses one unit (style px)",near(left,100)&&near(Math.max(margin,Math.min(900,scope.innerWidth-popoverWidth-margin)),692))
Z.uiZoomState.rectScale=1
check("older engine: rects already in CSS px are left alone while pointers still scale",near(element(scope.Element,10,10,10,10).getBoundingClientRect().left,15)&&near(new scope.MouseEvent(150,0).clientX,100))
Z.uiZoomState.rectScale=1.5
check("screen deltas become CSS px",near(Z.uiZoomFromScreen(150),100))
check("CSS px go back to viewport px for native window moves",near(Z.uiZoomToViewport(100),150)&&near(Z.uiZoomFactor(),1.5))
const fakeDoc={body:{children:[],appendChild(child){this.children.push(child);child.remove=()=>{this.children.splice(this.children.indexOf(child),1)}}},createElement(){return {}}}
Z.uiZoomState.native.rect=function(){return {width:150,height:900*1.5}}
const measured=Z.uiZoomMeasure(fakeDoc,1.5)
check("measure: probe is removed and the factors come back",fakeDoc.body.children.length===0&&near(measured.rectScale,1.5)&&near(measured.viewportUnitScale,1/1.5))
check("measure at 100% does nothing",JSON.stringify(Z.uiZoomMeasure(fakeDoc,1))==='{"rectScale":1,"viewportUnitScale":1}')
Z.uiZoomState.zoom=1;Z.uiZoomState.rectScale=1
const resizeSource=read("UI","js","components","side-panel-resize.js")
function dragSidePanel(zoom,dx){
const listeners={},panel={style:{},getBoundingClientRect(){return {width:380,height:300}}},handleEvents={}
const win={addEventListener(name,fn){listeners[name]=fn}}
const init=new Function("window","uiZoomFromScreen",resizeSource+";return initSidePanelResize")(win,(value)=>value/zoom)
init({handle:{addEventListener(name,fn){handleEvents[name]=fn}},panel,config:()=>({axis:"x",anchorSide:"right",min:200,max:900})})
handleEvents.mousedown({screenX:500,screenY:0,preventDefault(){}})
listeners.mousemove({screenX:500+dx,screenY:0})
return panel.style.width
}
check("side panel: at 100% the edge follows the pointer",dragSidePanel(1,-150)==="530px")
check("side panel: at 150% a 150px screen drag is 100 CSS px",dragSidePanel(1.5,-150)==="480px")
check("side panel: at 80% a 80px screen drag is 100 CSS px",dragSidePanel(0.8,-80)==="480px")
const titlebarSource=read("UI","js","components","titlebar.js")
function dragTitlebar(zoom){
const calls=[],listeners={},elements={}
const el=()=>({listeners:{},addEventListener(name,fn){this.listeners[name]=fn},classList:{toggle(){}}})
;["titlebar","btnShrink","btnMin","btnMax","btnMaxIcon","btnClose"].forEach((id)=>{elements[id]=el()})
const doc={getElementById:(id)=>elements[id],documentElement:{classList:{toggle(){}}}}
const win={addEventListener(name,fn){listeners[name]=fn},innerWidth:1000/zoom}
const bridge=(name,args)=>{calls.push([name,args]);return Promise.resolve(false)}
new Function("document","window","bridgeCall","uiZoomToViewport",titlebarSource+";return initTitleBar")(doc,win,bridge,(value)=>value*zoom)()
elements.titlebar.listeners.mousedown({target:{closest:()=>null},clientX:300/zoom,clientY:15/zoom,preventDefault(){}})
listeners.mousemove({clientX:350/zoom,clientY:15/zoom,screenX:1350,screenY:415})
return calls.filter(([name])=>name==="window.drag_to").map(([,args])=>args)
}
check("title bar drag at 100% keeps the grab point",JSON.stringify(dragTitlebar(1))==="[[1050,400]]")
check("title bar drag at 150% keeps the grab point",JSON.stringify(dragTitlebar(1.5))==="[[1050,400]]")
check("title bar drag at 80% keeps the grab point",JSON.stringify(dragTitlebar(0.8))==="[[1050,400]]")
const miniSource=read("UI","js","windows","mini.js")
check("mini window drag converts the grab point back to viewport px",/dragAnchorX=viewportPx\(e\.clientX\);dragAnchorY=viewportPx\(e\.clientY\)/.test(miniSource)&&/window\.drag_to",\[e\.screenX-dragAnchorX,e\.screenY-dragAnchorY\]/.test(miniSource))
global.window={matchMedia:()=>({matches:false})}
const rootAttributes={}
global.document={documentElement:{setAttribute(name,value){rootAttributes[name]=value},getAttribute(name){return rootAttributes[name]}}}
const T=require("../../UI/js/components/theme.js")
check("motion: Follow system follows the OS",T.themeMotionResolve("system",true)==="reduce"&&T.themeMotionResolve("system",false)==="full")
check("motion: Reduce and Full win over the OS",T.themeMotionResolve("reduce",false)==="reduce"&&T.themeMotionResolve("full",true)==="full")
check("motion: junk means Follow system",T.themeMotionResolve("slow",true)==="reduce"&&T.themeMotionResolve(undefined,false)==="full")
T.applyMotionState({motion:"reduce"})
check("motion: Reduce sets data-motion on <html>",rootAttributes["data-motion"]==="reduce"&&rootAttributes["data-motion-setting"]==="reduce")
global.window.matchMedia=()=>({matches:true})
T.applyMotionState({motion:"system"})
check("motion: Follow system with an OS that reduces",rootAttributes["data-motion"]==="reduce"&&rootAttributes["data-motion-setting"]==="system")
T.applyMotionState({motion:"full"})
check("motion: Full",rootAttributes["data-motion"]==="full")
T.applyMotionState(null)
check("motion: a missing value is Follow system",rootAttributes["data-motion-setting"]==="system")
const themeSource=read("UI","js","components","theme.js")
check("theme: themeApplyAll pulls zoom and motion",/bridgeCall\("theme\.zoom"\)\)\.then\(applyZoomState\)/.test(themeSource)&&/bridgeCall\("theme\.motion"\)\)\.then\(applyMotionState\)/.test(themeSource))
check("theme: OS motion changes are followed live",/prefers-reduced-motion: reduce\)"\)\.addEventListener\("change",\(\)=>\{if\(themeMotionSetting==="system"\)applyMotionState/.test(themeSource))
const shortcutsSource=read("UI","js","components","shortcuts.js")
const S=new Function(shortcutsSource.slice(shortcutsSource.indexOf("const SHORTCUT_MODIFIER_KEYS"),shortcutsSource.indexOf("function shortcutSheetSections"))+";return{shortcutNormalize,shortcutConflict}")()
check("shortcuts: the zoom keys cannot be given to a chain or a terminal action",["Ctrl+=","Ctrl+-","Ctrl+0","Ctrl+Shift++"].every((combo)=>S.shortcutConflict(S.shortcutNormalize(combo))!==""))
check("shortcuts: zoom is listed in the sheet",/\{keys:"Ctrl\+=  \/  Ctrl\+-",desc:"Zoom the whole app/.test(shortcutsSource)&&/\{keys:"Ctrl\+0",desc:"Reset the zoom to 100%"\}/.test(shortcutsSource))
check("shortcuts: the zoom handler runs in the capture phase",/document\.addEventListener\("keydown",uiZoomOnKeydown,true\)/.test(shortcutsSource))
const settingsSource=read("UI","js","pages","settings.js")
check("settings: zoom and motion are loaded with the appearance tab",/bridgeCall\("theme\.zoom"\)/.test(settingsSource)&&/bridgeCall\("theme\.motion"\)/.test(settingsSource)&&/setShowZoom\(zoomState&&zoomState\.zoom\)/.test(settingsSource))
check("settings: both selects are wired",/getElementById\("setZoomSelect"\)\.addEventListener\("change",setDoChangeZoom\)/.test(settingsSource)&&/getElementById\("setMotionSelect"\)\.addEventListener\("change",setDoChangeMotion\)/.test(settingsSource))
check("settings: keyboard zoom updates the select",/addEventListener\("loya:zoom-changed",\(e\)=>setShowZoom\(e\.detail&&e\.detail\.zoom\)\)/.test(settingsSource))
check("settings: motion saves then applies",/bridgeCall\("theme\.set_motion",\[motion\]\)\.then\(applyMotionState\)/.test(settingsSource))
const settingsModule=new Function(settingsSource.slice(settingsSource.indexOf("function setZoomValue"),settingsSource.indexOf("function setShowZoom"))+";return{setZoomValue,setMotionValue}")()
check("settings: select values are normalised",settingsModule.setZoomValue(130)==="130"&&settingsModule.setZoomValue(135)==="100"&&settingsModule.setZoomValue(undefined)==="100"&&settingsModule.setMotionValue("reduce")==="reduce"&&settingsModule.setMotionValue("x")==="system")
const zoomSource=read("UI","js","components","ui-zoom.js")
check("ui-zoom: saves through the bridge",/bridgeCall\("theme\.set_zoom",\[value\]\)/.test(zoomSource))
check("ui-zoom: a zoom change re-runs layout code",/window\.dispatchEvent\(new Event\("resize"\)\)/.test(zoomSource)&&/loya:zoom-changed/.test(zoomSource))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
