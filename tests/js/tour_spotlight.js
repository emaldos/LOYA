const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","onboarding.js")
const CSS=read("UI","css","onboarding.css")
const T=require("../../UI/js/components/onboarding.js")
const VIEW={width:1440,height:900}
const CARD={width:320,height:220}
check("the eight steps are kept in order",T.ONBOARDING_STEPS.map((step)=>step.title).join("|")==="Welcome to your Dashboard|Notes|Reporting|Targets|Tools|Projects|Terminal|AI Assistant"&&T.ONBOARDING_STEPS.every((step)=>step.selector&&step.body&&step.icon))
check("the seen flag is the same bridge pair",/bridgeCall\("onboarding\.status"\)\.then\(\(st\)=>\{\nif\(!st\.first_run_complete\)setTimeout\(startOnboardingTour,700\)/.test(SOURCE)&&/function onboardingFinish\(\)\{[\s\S]*?bridgeCall\("onboarding\.complete"\)\.catch\(\(\)=>\{\}\)\n\}/.test(SOURCE)&&(SOURCE.match(/bridgeCall\(/g)||[]).length===2)
const below=T.onboardingLayout({left:100,top:80,width:200,height:40},CARD,VIEW)
check("the ring hugs the target with a small margin",JSON.stringify(below.ring)===JSON.stringify({left:94,top:74,width:212,height:52}))
check("the card sits under the target when there is room",below.side==="below"&&below.card.top===74+52+14&&below.card.left===94)
const above=T.onboardingLayout({left:600,top:820,width:60,height:60},CARD,VIEW)
check("near the bottom edge the card goes above",above.side==="above"&&above.card.top+CARD.height+14===above.ring.top)
const right=T.onboardingLayout({left:20,top:10,width:60,height:880},CARD,VIEW)
check("beside a tall target the card goes to the side",right.side==="right"&&right.card.left===right.ring.left+right.ring.width+14)
const left=T.onboardingLayout({left:1300,top:10,width:130,height:880},CARD,VIEW)
check("or to the left when the right is full",left.side==="left"&&left.card.left+CARD.width+14===left.ring.left)
const huge=T.onboardingLayout({left:30,top:120,width:1380,height:760},CARD,VIEW)
check("over a target that fills the window the card stays inside the window",huge.side==="inside"&&huge.card.top>=14&&huge.card.top+CARD.height<=VIEW.height-14&&huge.card.left>=14&&huge.card.left+CARD.width<=VIEW.width-14)
const edge=T.onboardingLayout({left:1380,top:80,width:50,height:30},CARD,VIEW)
check("the card never leaves the window",edge.card.left+CARD.width<=VIEW.width-14&&edge.card.left>=14)
const tiny=T.onboardingLayout({left:10,top:10,width:40,height:20},{width:320,height:400},{width:300,height:300})
check("a window smaller than the card still gets a sane spot",tiny.card.left===14&&tiny.card.top===14)
const key=(name,extra)=>T.onboardingKeyAction(Object.assign({key:name},extra||{}))
check("keyboard: Esc closes, arrows move, Tab stays in the card",key("Escape")==="finish"&&key("ArrowRight")==="next"&&key("ArrowLeft")==="back"&&key("PageDown")==="next"&&key("PageUp")==="back"&&key("Tab")==="focus-next"&&key("Tab",{shiftKey:true})==="focus-back")
check("keyboard: other keys and shortcuts pass through",key("a")===""&&key("Enter")===""&&key("ArrowRight",{ctrlKey:true})===""&&key("ArrowLeft",{altKey:true})===""&&T.onboardingKeyAction(null)==="")
const dots=T.onboardingDotsHtml(2,8)
check("the progress row has a dot per step with one active",(dots.match(/onboarding-dot/g)||[]).length===8&&(dots.match(/ active"/g)||[]).length===1&&(dots.match(/ done"/g)||[]).length===2)
function run(){
const calls=[]
const listeners={}
const buttons=[{id:"skip",focus(){calls.push("focus:skip")}},{id:"back",focus(){calls.push("focus:back")}},{id:"next",focus(){calls.push("focus:next")}}]
const document={activeElement:buttons[2],removeEventListener(){},addEventListener:(type,handler)=>{listeners[type]=handler},getElementById:()=>null,contains:()=>true,querySelector:()=>null}
const context={document,window:{removeEventListener(){},addEventListener(){}},setTimeout:()=>0,cancelAnimationFrame(){},bridgeCall:(name)=>{calls.push(name);return Promise.resolve({})},module:{exports:{}}}
vm.createContext(context)
vm.runInContext(SOURCE+"\nthis.state=onboardingState;this.setIndex=(value)=>{onboardingIndex=value};this.getIndex=()=>onboardingIndex;this.keydown=_onboardingKeydown;this.finish=onboardingFinish",context)
context.onboardingRenderStep=()=>calls.push("render:"+context.getIndex())
context.state.tooltip={querySelectorAll:()=>buttons}
const press=(name,extra)=>{const event=Object.assign({key:name,prevented:false,stopped:false,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true}},extra||{});context.keydown(event);return event}
return {context,calls,press,document,buttons}
}
const tour=run()
tour.context.setIndex(3)
const next=tour.press("ArrowRight")
check("Right arrow shows the next step and the key goes no further",tour.calls.join(",")==="render:4"&&next.prevented&&next.stopped)
tour.press("ArrowLeft")
check("Left arrow goes back one step",tour.calls.join(",")==="render:4,render:3")
tour.context.setIndex(0)
tour.press("ArrowLeft")
check("Back on the first step does nothing",tour.calls.length===2&&tour.context.getIndex()===0)
const typed=tour.press("x")
check("typing is not swallowed",!typed.prevented&&!typed.stopped&&tour.calls.length===2)
tour.press("Tab")
tour.document.activeElement=tour.buttons[0]
tour.press("Tab",{shiftKey:true})
check("Tab wraps inside the card in both directions",tour.calls.slice(2).join(",")==="focus:skip,focus:next")
tour.press("Escape")
check("Esc ends the tour and marks it seen",tour.calls[tour.calls.length-1]==="onboarding.complete")
check("the card is a labelled dialog, text goes in as text and Next takes focus",SOURCE.includes('setAttribute("role","dialog")')&&SOURCE.includes('setAttribute("aria-labelledby","onboardingTitle")')&&SOURCE.includes('querySelector("#onboardingBody").textContent=step.body')&&SOURCE.includes('document.getElementById("onboardingNext").focus()')&&!SOURCE.includes("${step.body}"))
check("the ring and the card move with transform only",/ring\.style\.transform="translate\("/.test(SOURCE)&&/tooltip\.style\.transform="translate\("/.test(SOURCE)&&!/style\.(left|top)=/.test(SOURCE))
check("the target is measured per step, never per frame",(SOURCE.match(/getBoundingClientRect\(\)/g)||[]).length===2&&!/requestAnimationFrame\(\(\)=>\{[^}]*requestAnimationFrame/.test(SOURCE)&&!/setInterval/.test(SOURCE))
check("a step whose element is hidden points at its page in the dock",/function onboardingTarget\(step\)\{[\s\S]*?#bottomNav \[data-page="'\+step\.page\+'"\]/.test(SOURCE))
const rule=(selector)=>{const line=CSS.split("\n").find((entry)=>entry.startsWith(selector+"{"));return line?line.slice(selector.length):""}
check("the spotlight is one element with a large shadow",/box-shadow:[^;]*0 0 0 9999px var\(--onboarding-dim\)/.test(rule(".onboarding-ring"))&&/transition:transform /.test(rule(".onboarding-ring"))&&/pointer-events:none/.test(rule(".onboarding-ring")))
check("the page dims when there is nothing to point at",/background-color:var\(--onboarding-dim\)/.test(rule(".onboarding-overlay.onboarding-dim,.onboarding-overlay.onboarding-enter")))
const zIndex=(body)=>Number((/z-index:(\d+)/.exec(body)||[])[1])
const lockZ=zIndex(read("UI","css","components.css").split("\n").find((line)=>line.startsWith(".lock-overlay{")))
check("the tour stays under the lock screen",[".onboarding-overlay",".onboarding-ring",".onboarding-tooltip"].every((selector)=>zIndex(rule(selector))<lockZ)&&zIndex(rule(".onboarding-overlay"))<zIndex(rule(".onboarding-ring"))&&zIndex(rule(".onboarding-ring"))<zIndex(rule(".onboarding-tooltip")))
check("Motion: Reduce turns the movement and the glow pulse off",CSS.includes('html[data-motion="reduce"] .onboarding-overlay,html[data-motion="reduce"] .onboarding-ring,html[data-motion="reduce"] .onboarding-tooltip,html[data-motion="reduce"] .onboarding-dot{transition:none}')&&/html\[data-motion="reduce"\] \.onboarding-ring::after\{animation:none/.test(CSS))
check("each theme has its own dim",/^\[data-theme="light"\]\{--onboarding-dim:/m.test(CSS)&&/^\[data-theme="royal"\]\{--onboarding-dim:/m.test(CSS))
check("the old tour rules left components.css",!/\.onboarding-/.test(read("UI","css","components.css")))
check("the sheet is linked and has one rule per line, no raw viewport units, no comments",read("UI","windows","main.html").includes('href="../css/onboarding.css"')&&CSS.split("\n").slice(0,-1).every((line)=>/^[^{}]+\{([^{}]*|([^{}]+\{[^{}]*\})+)\}$/.test(line))&&!/\d(vw|vh)\b/.test(CSS)&&!/\/\*/.test(CSS))
check("the script has no comments and no blank lines",!/^\s*\/\//m.test(SOURCE)&&!/\n\n/.test(SOURCE))
check("other parts still find the tour by its overlay class",/overlay\.className="onboarding-overlay /.test(SOURCE)&&/overlay\.id="onboardingOverlay"/.test(SOURCE))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
