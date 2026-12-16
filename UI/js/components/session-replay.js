(function(root){
const SRP_SPEEDS=[0.5,1,2,4,8]
const SRP_IDLE_LIMIT=2
const SRP_TAIL=0.5
const SRP_SEEK_STEP=5
function srpClock(seconds){
const total=Math.max(0,Math.floor(Number(seconds)||0))
const hours=Math.floor(total/3600),minutes=Math.floor(total%3600/60),rest=total%60
const pad=(value)=>(value<10?"0":"")+value
return hours?hours+":"+pad(minutes)+":"+pad(rest):minutes+":"+pad(rest)
}
function srpSpeedLabel(speed){return String(speed)+"x"}
function srpPlan(frames,skipIdle,limit){
const cap=limit===undefined?SRP_IDLE_LIMIT:limit
const times=[]
let previous=0,position=0,skipped=0
;(frames||[]).forEach((frame)=>{
const real=Math.max(previous,Number(frame&&frame.time)||0)
let gap=real-previous
if(skipIdle&&gap>cap){skipped+=gap-cap;gap=cap}
position+=gap
times.push(Math.round(position*1000)/1000)
previous=real
})
return {times,total:Math.round((position+SRP_TAIL)*1000)/1000,skipped:Math.round(skipped*1000)/1000}
}
function srpCountAt(times,time){
let low=0,high=times.length
while(low<high){
const middle=(low+high)>>1
if(times[middle]<=time)low=middle+1
else high=middle
}
return low
}
function srpMapTime(frames,plan,real){
const list=frames||[]
if(!list.length)return 0
let index=-1
for(let at=0;at<list.length;at++){if(list[at].time<=real)index=at;else break}
if(index<0)return 0
const next=index+1<list.length?plan.times[index+1]:plan.total
return Math.min(next,plan.times[index]+Math.max(0,real-list[index].time))
}
function srpMarkerView(replay,plan){
const frames=replay&&replay.frames||[]
const total=plan.total||1
return (replay&&replay.markers||[]).filter((marker)=>marker&&marker.frame>=0&&marker.frame<frames.length).map((marker)=>{
const start=plan.times[marker.frame]
const open=marker.end===null||marker.end===undefined
const end=open?start:Math.max(start,srpMapTime(frames,plan,marker.end))
const state=open?"open":marker.code===0?"ok":marker.code===null||marker.code===undefined?"unknown":"fail"
const result=open?"no exit recorded":state==="unknown"?"no exit code":"exit "+marker.code
return {time:start,left:Math.round(start/total*10000)/100,width:Math.round((end-start)/total*10000)/100,command:String(marker.command||""),code:marker.code,state,label:String(marker.command||"")+" ("+result+", at "+srpClock(start)+")"}
})
}
function srpSearch(frames,query){
const needle=String(query||"").toLowerCase()
const hits=[]
if(!needle)return hits
;(frames||[]).forEach((frame,index)=>{
const text=String(frame&&frame.text||"").toLowerCase()
let at=text.indexOf(needle)
while(at>=0){
hits.push({frame:index,start:at,length:needle.length})
at=text.indexOf(needle,at+needle.length)
}
})
return hits
}
function srpPieces(text,hits){
const pieces=[]
let at=0
;(hits||[]).forEach((hit)=>{
if(hit.start<at)return
if(hit.start>at)pieces.push({text:text.slice(at,hit.start),hit:null})
pieces.push({text:text.slice(hit.start,hit.start+hit.length),hit})
at=hit.start+hit.length
})
if(at<text.length)pieces.push({text:text.slice(at),hit:null})
return pieces
}
function srpTranscript(frames){return (frames||[]).map((frame)=>String(frame&&frame.text||"")).join("")}
function srpStep(position,elapsedMilliseconds,speed,total){
return Math.min(total,Math.max(0,position+Math.max(0,elapsedMilliseconds)/1000*speed))
}
function srpNextSpeed(speed,direction){
const at=SRP_SPEEDS.indexOf(speed)
return SRP_SPEEDS[Math.min(SRP_SPEEDS.length-1,Math.max(0,(at<0?1:at)+direction))]
}
const pure={speeds:SRP_SPEEDS,idleLimit:SRP_IDLE_LIMIT,clock:srpClock,speedLabel:srpSpeedLabel,plan:srpPlan,countAt:srpCountAt,mapTime:srpMapTime,markerView:srpMarkerView,search:srpSearch,pieces:srpPieces,transcript:srpTranscript,step:srpStep,nextSpeed:srpNextSpeed}
if(typeof module!=="undefined"&&module.exports)module.exports=pure
if(typeof document==="undefined")return
function srpToast(message,isError){if(typeof showToast==="function")showToast(message,isError?"error":undefined)}
function srpFail(fallback){return (error)=>{srpToast(error&&error.message?error.message:fallback,true)}}
function srpReducedMotion(){return document.documentElement.getAttribute("data-motion")==="reduce"}
function srpNode(tag,className,text){
const node=document.createElement(tag)
if(className)node.className=className
if(text!==undefined)node.textContent=text
return node
}
function srpButton(label,className,title){
const button=srpNode("button","rpt-ev-btn"+(className?" "+className:""),label)
button.type="button"
if(title)button.title=title
return button
}
function srpExport(evidenceId){
return bridgeCall("evidence.export_cast",[evidenceId]).then((result)=>{
if(result&&result.path)srpToast("Exported the recording to "+result.path)
return result
}).catch(srpFail("Could not export the recording"))
}
let srpCurrent=null
function srpShow(replay){
if(srpCurrent)srpCurrent.close()
const frames=replay.frames||[]
const state={plan:srpPlan(frames,true),skipIdle:true,position:0,speed:1,playing:false,timer:null,last:0,shown:0,query:"",hits:[],hitIndex:-1,byFrame:{},closed:false}
const previousFocus=document.activeElement
const wrap=srpNode("div","srp-overlay")
const card=srpNode("div","srp-modal glass-panel")
card.setAttribute("role","dialog")
card.setAttribute("aria-modal","true")
card.setAttribute("aria-label","Session replay")
const head=srpNode("div","srp-head")
const title=srpNode("div","srp-title",replay.title||"Session recording")
const closeButton=srpNode("button","rpt-ev-icon-btn srp-close")
closeButton.type="button"
closeButton.title="Close"
closeButton.setAttribute("aria-label","Close")
closeButton.appendChild(srpNode("i","icon icon-close"))
head.appendChild(title)
head.appendChild(closeButton)
const info=srpNode("div","srp-info",[replay.target,replay.shell&&replay.shell!=="shell"?replay.shell:"",String(replay.started_at||"").slice(0,19).replace("T"," ")+(replay.started_at?" UTC":""),frames.length+" events",replay.redacted?"secrets redacted":""].filter(Boolean).join(" · "))
const searchRow=srpNode("div","srp-search")
const searchInput=srpNode("input","rpt-ev-input srp-search-input")
searchInput.type="search"
searchInput.placeholder="Search the transcript"
searchInput.setAttribute("aria-label","Search the transcript")
const searchCount=srpNode("span","srp-search-count","")
searchCount.setAttribute("aria-live","polite")
const previousHit=srpButton("Previous","srp-small","Previous match")
const nextHit=srpButton("Next","srp-small","Next match")
searchRow.appendChild(searchInput)
searchRow.appendChild(searchCount)
searchRow.appendChild(previousHit)
searchRow.appendChild(nextHit)
const screen=srpNode("pre","srp-screen")
screen.tabIndex=0
screen.setAttribute("aria-label","Recorded terminal output")
const timeline=srpNode("div","srp-timeline")
const markerStrip=srpNode("div","srp-markers")
const range=srpNode("input","srp-range")
range.type="range"
range.min="0"
range.step="1"
range.setAttribute("aria-label","Position in the recording")
timeline.appendChild(markerStrip)
timeline.appendChild(range)
const controls=srpNode("div","srp-controls")
const playButton=srpButton("Play","rpt-ev-primary srp-play")
const clock=srpNode("span","srp-clock","")
const speedGroup=srpNode("div","srp-speeds")
speedGroup.setAttribute("role","group")
speedGroup.setAttribute("aria-label","Playback speed")
const speedButtons=SRP_SPEEDS.map((speed)=>{
const button=srpButton(srpSpeedLabel(speed),"srp-small srp-speed")
button.addEventListener("click",()=>setSpeed(speed))
speedGroup.appendChild(button)
return button
})
const idleLabel=srpNode("label","srp-idle")
const idleBox=srpNode("input","srp-idle-box")
idleBox.type="checkbox"
idleBox.checked=true
idleLabel.appendChild(idleBox)
idleLabel.appendChild(srpNode("span","","Skip idle gaps over "+SRP_IDLE_LIMIT+" s"))
const spacer=srpNode("span","srp-spacer")
const copyButton=srpButton("Copy transcript","")
const exportButton=srpButton("Export .cast","","Save as an asciinema recording")
controls.appendChild(playButton)
controls.appendChild(clock)
controls.appendChild(speedGroup)
controls.appendChild(idleLabel)
controls.appendChild(spacer)
controls.appendChild(copyButton)
controls.appendChild(exportButton)
card.appendChild(head)
card.appendChild(info)
card.appendChild(searchRow)
card.appendChild(screen)
card.appendChild(timeline)
card.appendChild(controls)
wrap.appendChild(card)
function frameNode(index){
const frame=frames[index]
const node=srpNode("span","srp-frame srp-frame-"+frame.kind)
const hits=state.byFrame[index]
if(!hits){node.textContent=frame.text;return node}
srpPieces(frame.text,hits).forEach((piece)=>{
if(!piece.hit){node.appendChild(document.createTextNode(piece.text));return}
const mark=srpNode("mark","srp-hit"+(state.hits[state.hitIndex]===piece.hit?" srp-hit-current":""),piece.text)
node.appendChild(mark)
})
return node
}
function paint(force){
const count=srpCountAt(state.plan.times,state.position)
if(force){screen.textContent="";state.shown=0}
while(state.shown>count){screen.removeChild(screen.lastChild);state.shown--}
if(state.shown<count){
const fragment=document.createDocumentFragment()
while(state.shown<count){fragment.appendChild(frameNode(state.shown));state.shown++}
screen.appendChild(fragment)
}
range.max=String(Math.round(state.plan.total*1000))
range.value=String(Math.round(state.position*1000))
range.setAttribute("aria-valuetext",srpClock(state.position)+" of "+srpClock(state.plan.total))
clock.textContent=srpClock(state.position)+" / "+srpClock(state.plan.total)
}
function follow(){screen.scrollTop=screen.scrollHeight}
function paintMarkers(){
markerStrip.textContent=""
srpMarkerView(replay,state.plan).forEach((marker)=>{
const button=srpNode("button","srp-marker srp-marker-"+marker.state)
button.type="button"
button.title=marker.label
button.setAttribute("aria-label","Jump to "+marker.label)
button.style.setProperty("left",marker.left+"%")
button.style.setProperty("width",marker.width+"%")
button.addEventListener("click",()=>{seek(marker.time);follow()})
markerStrip.appendChild(button)
})
}
function stopTimer(){if(state.timer){clearInterval(state.timer);state.timer=null}}
function setPlaying(on){
state.playing=on
playButton.textContent=on?"Pause":state.position>=state.plan.total?"Replay":"Play"
stopTimer()
if(!on)return
state.last=performance.now()
state.timer=setInterval(tick,srpReducedMotion()?250:50)
}
function tick(){
const now=performance.now()
state.position=srpStep(state.position,now-state.last,state.speed,state.plan.total)
state.last=now
paint(false)
follow()
if(state.position>=state.plan.total)setPlaying(false)
}
function seek(position){
state.position=Math.min(state.plan.total,Math.max(0,position))
state.last=performance.now()
paint(false)
if(!state.playing)playButton.textContent=state.position>=state.plan.total?"Replay":"Play"
}
function toggle(){
if(state.playing){setPlaying(false);return}
if(state.position>=state.plan.total){state.position=0;paint(false)}
setPlaying(true)
}
function setSpeed(speed){
state.speed=speed
speedButtons.forEach((button,index)=>{
const on=SRP_SPEEDS[index]===speed
button.classList.toggle("srp-speed-on",on)
button.setAttribute("aria-pressed",on?"true":"false")
})
}
function setSkipIdle(on){
const count=srpCountAt(state.plan.times,state.position)
state.skipIdle=on
state.plan=srpPlan(frames,on)
state.position=state.position>=0&&count?Math.min(state.plan.total,state.plan.times[count-1]):0
paintMarkers()
paint(false)
}
function paintSearchCount(){
searchCount.textContent=state.query?(state.hits.length?(state.hitIndex+1)+" of "+state.hits.length:"No matches"):""
previousHit.disabled=nextHit.disabled=!state.hits.length
}
function showHit(index){
if(!state.hits.length)return
state.hitIndex=(index+state.hits.length)%state.hits.length
const hit=state.hits[state.hitIndex]
setPlaying(false)
state.position=Math.max(state.position,state.plan.times[hit.frame])
paint(true)
playButton.textContent=state.position>=state.plan.total?"Replay":"Play"
const mark=screen.querySelector(".srp-hit-current")
if(mark)mark.scrollIntoView({block:"center",behavior:"auto"})
paintSearchCount()
}
function runSearch(){
state.query=searchInput.value
state.hits=srpSearch(frames,state.query)
state.byFrame={}
state.hits.forEach((hit)=>{(state.byFrame[hit.frame]=state.byFrame[hit.frame]||[]).push(hit)})
state.hitIndex=-1
if(state.hits.length)showHit(0)
else{paint(true);paintSearchCount()}
}
function onKey(event){
if(state.closed||document.querySelector(".confirm-overlay"))return
const typing=/^(INPUT|TEXTAREA|SELECT)$/.test(event.target&&event.target.tagName||"")&&event.target.type!=="range"&&event.target.type!=="checkbox"
if(event.key==="Escape"){
event.stopPropagation();event.preventDefault()
if(event.target===searchInput&&searchInput.value){searchInput.value="";runSearch();return}
close()
return
}
if(event.key==="Enter"&&event.target===searchInput){event.preventDefault();showHit(state.hitIndex+(event.shiftKey?-1:1));return}
if(typing||event.ctrlKey||event.metaKey||event.altKey)return
if(event.key===" "&&!(event.target&&event.target.tagName==="BUTTON")){event.preventDefault();toggle();return}
if(event.target===range)return
if(event.key==="ArrowRight"){event.preventDefault();seek(state.position+SRP_SEEK_STEP);follow()}
else if(event.key==="ArrowLeft"){event.preventDefault();seek(state.position-SRP_SEEK_STEP);follow()}
else if(event.key==="+"||event.key==="="){setSpeed(srpNextSpeed(state.speed,1))}
else if(event.key==="-"){setSpeed(srpNextSpeed(state.speed,-1))}
}
function close(){
if(state.closed)return
state.closed=true
stopTimer()
window.removeEventListener("keydown",onKey,true)
wrap.remove()
if(srpCurrent===handle)srpCurrent=null
if(previousFocus&&typeof previousFocus.focus==="function"&&document.contains(previousFocus))previousFocus.focus()
}
const handle={close,element:card}
closeButton.addEventListener("click",close)
wrap.addEventListener("mousedown",(event)=>{if(event.target===wrap)close()})
playButton.addEventListener("click",toggle)
range.addEventListener("input",()=>{seek(Number(range.value)/1000);follow()})
idleBox.addEventListener("change",()=>setSkipIdle(idleBox.checked))
searchInput.addEventListener("input",runSearch)
previousHit.addEventListener("click",()=>showHit(state.hitIndex-1))
nextHit.addEventListener("click",()=>showHit(state.hitIndex+1))
copyButton.addEventListener("click",()=>{
if(!navigator.clipboard){srpToast("The clipboard is not available",true);return}
navigator.clipboard.writeText(srpTranscript(frames)).then(()=>srpToast("Transcript copied")).catch(srpFail("Could not copy the transcript"))
})
exportButton.addEventListener("click",()=>{
exportButton.disabled=true
srpExport(replay.id).then(()=>{exportButton.disabled=false})
})
window.addEventListener("keydown",onKey,true)
document.body.appendChild(wrap)
srpCurrent=handle
setSpeed(1)
paintMarkers()
paint(true)
paintSearchCount()
playButton.focus()
return handle
}
function srpOpen(evidenceId){
return bridgeCall("evidence.replay",[evidenceId]).then((replay)=>{
if(!replay||!(replay.frames||[]).length){srpToast("This recording has nothing to replay",true);return null}
return srpShow(replay)
}).catch(srpFail("Could not open the replay"))
}
root.SessionReplay={open:srpOpen,show:srpShow,exportCast:srpExport,_pure:pure}
})(typeof window!=="undefined"?window:globalThis)
