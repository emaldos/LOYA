const BridgeScheduler=(function(){
const READ_HEADS=["get","list","load","search","count","stats","status","find","describe","has","is","catalog","summary","info","current","recent","preview","lookup"]
const READ_NAMES=["of","keys","targets","targets_list","templates","accent","background","background_scopes","style","motion","favorites","live_target","binding_state","shells"]
const READ_PATHS=["ai.pending_approvals","ai.auto_approve","ai.test_provider","window.running_tasks","commands.stamp","terminal.jobs_list","terminal.ai_requests","update.progress"]
const PROFILES={
webkitgtk:{name:"webkitgtk",maxActive:4,slotReleaseMs:1500,hiddenSpacingMs:10000,slowMs:1000,slowFactor:2,slowSpacingCapMs:10000,keyStatsLimit:400},
default:{name:"default",maxActive:Infinity,slotReleaseMs:1500,hiddenSpacingMs:0,slowMs:Infinity,slowFactor:0,slowSpacingCapMs:0,keyStatsLimit:400}
}
function isReadPath(path){
const name=String(path||"").split(".").pop()
const head=name.split("_")[0]
return READ_HEADS.indexOf(head)>=0||READ_NAMES.indexOf(name)>=0||READ_PATHS.indexOf(String(path))>=0
}
function detectProfile(userAgent){
const agent=String(userAgent||"")
return !/\bChrom(e|ium)\//.test(agent)&&/\b(Linux|X11)\b/.test(agent)&&!/\bAndroid\b/.test(agent)?"webkitgtk":"default"
}
function callKey(path,args){
try{return path+"\u0000"+JSON.stringify(args||[])}catch(error){return null}
}
function copyValue(value){
if(value===null||typeof value!=="object")return value
try{return typeof structuredClone==="function"?structuredClone(value):JSON.parse(JSON.stringify(value))}catch(error){return value}
}
function create(options){
options=options||{}
const base=PROFILES[options.profile]||PROFILES.default
const config=Object.assign({},base,options.config||{})
const now=options.now||(()=>Date.now())
const setTimer=options.setTimer||((callback,milliseconds)=>setTimeout(callback,milliseconds))
const clearTimer=options.clearTimer||((handle)=>clearTimeout(handle))
const isHidden=options.isHidden||(()=>typeof document!=="undefined"&&!!document.hidden)
const state={active:0,queue:[],entries:new Map(),deferred:new Set(),keyStats:new Map(),writeEpoch:0}
const counters={calls:0,started:0,coalesced:0,deferred:0,released:0,slow:0,peakActive:0,peakQueue:0,totalWaitMs:0,totalRunMs:0}
function spacingFor(key){
let spacing=0
if(config.hiddenSpacingMs>0&&isHidden())spacing=config.hiddenSpacingMs
const stats=state.keyStats.get(key)
if(stats&&stats.lastDurationMs>=config.slowMs)spacing=Math.max(spacing,Math.min(stats.lastDurationMs*config.slowFactor,config.slowSpacingCapMs))
if(!stats)return 0
return Math.max(0,stats.lastStartedAt+spacing-now())
}
function rememberKey(key,values){
let stats=state.keyStats.get(key)
if(!stats){
if(state.keyStats.size>=config.keyStatsLimit){const oldest=state.keyStats.keys().next().value;state.keyStats.delete(oldest)}
stats={lastStartedAt:0,lastDurationMs:0}
state.keyStats.set(key,stats)
}
Object.assign(stats,values)
}
function enqueue(entry){
if(entry.timer!==null){clearTimer(entry.timer);entry.timer=null}
state.deferred.delete(entry)
entry.state="queued"
entry.queuedAt=now()
state.queue.push(entry)
if(state.queue.length>counters.peakQueue)counters.peakQueue=state.queue.length
pump()
}
function pump(){
while(state.queue.length&&state.active<config.maxActive)start(state.queue.shift())
}
function releaseSlot(entry){
if(!entry.holdsSlot)return
entry.holdsSlot=false
state.active--
}
function start(entry){
if(!entry.read)state.writeEpoch++
entry.state="active"
entry.epoch=state.writeEpoch
entry.startedAt=now()
counters.started++
counters.totalWaitMs+=entry.startedAt-entry.queuedAt
state.active++
entry.holdsSlot=true
if(state.active>counters.peakActive)counters.peakActive=state.active
if(entry.key)rememberKey(entry.key,{lastStartedAt:entry.startedAt})
if(config.maxActive!==Infinity)entry.slotTimer=setTimer(()=>{entry.slotTimer=null;if(entry.holdsSlot){counters.released++;releaseSlot(entry);pump()}},config.slotReleaseMs)
let outcome
try{outcome=Promise.resolve(entry.run(entry.path,entry.args))}catch(error){outcome=Promise.reject(error)}
outcome.then((value)=>settle(entry,true,value),(error)=>settle(entry,false,error))
}
function settle(entry,ok,value){
if(entry.slotTimer!==null){clearTimer(entry.slotTimer);entry.slotTimer=null}
releaseSlot(entry)
entry.state="done"
const durationMs=now()-entry.startedAt
counters.totalRunMs+=durationMs
if(durationMs>=config.slowMs)counters.slow++
if(!entry.read)state.writeEpoch++
if(entry.key){
rememberKey(entry.key,{lastDurationMs:durationMs})
if(state.entries.get(entry.key)===entry)state.entries.delete(entry.key)
}
entry.waiters.forEach((waiter,index)=>ok?waiter.resolve(index?copyValue(value):value):waiter.reject(value))
pump()
}
function joinable(entry){
return entry.state==="queued"||entry.state==="deferred"||(entry.state==="active"&&entry.epoch===state.writeEpoch)
}
function call(path,args,run){
counters.calls++
const read=isReadPath(path)
const key=read?callKey(path,args):null
return new Promise((resolve,reject)=>{
const existing=key?state.entries.get(key):null
if(existing&&joinable(existing)){counters.coalesced++;existing.waiters.push({resolve,reject});return}
const entry={path,args,run,read,key,state:"new",waiters:[{resolve,reject}],timer:null,slotTimer:null,holdsSlot:false,epoch:0,queuedAt:now(),startedAt:0}
if(key)state.entries.set(key,entry)
const wait=key?spacingFor(key):0
if(wait>0){
counters.deferred++
entry.state="deferred"
state.deferred.add(entry)
entry.timer=setTimer(()=>{entry.timer=null;enqueue(entry)},wait)
return
}
enqueue(entry)
})
}
function flushDeferred(){
Array.from(state.deferred).forEach(enqueue)
}
function stats(){
return Object.assign({profile:config.name,active:state.active,queued:state.queue.length,deferredNow:state.deferred.size,avgWaitMs:counters.started?Math.round(counters.totalWaitMs/counters.started):0},counters)
}
function onVisibilityChange(){
if(!isHidden())flushDeferred()
}
return {call,stats,flushDeferred,onVisibilityChange,config}
}
function install(){
const agent=typeof navigator!=="undefined"?navigator.userAgent:""
const forced=typeof window!=="undefined"&&window.LOYA_BRIDGE_PROFILE
const scheduler=create({profile:forced||detectProfile(agent)})
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("visibilitychange",scheduler.onVisibilityChange)
return scheduler
}
const shared=typeof window!=="undefined"&&typeof window.document!=="undefined"?install():null
return {create,copyValue,isReadPath,detectProfile,callKey,PROFILES,call:(path,args,run)=>shared?shared.call(path,args,run):Promise.resolve().then(()=>run(path,args)),stats:()=>shared?shared.stats():null,instance:()=>shared}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=BridgeScheduler
