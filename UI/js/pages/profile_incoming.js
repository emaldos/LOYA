const LoyaProfileIncoming=(()=>{
const LIMIT=6
const CACHE_MILLISECONDS=20000
const CAST_PREFIX="Live cast: "
const STATES={review:{label:"Review",tone:"review",note:"Landed unchecked. Check the values in the profile or in OSINT."},applied:{label:"Applied",tone:"applied",note:"In the profile."},undone:{label:"Undone",tone:"undone",note:"This import was undone."},gone:{label:"Removed",tone:"undone",note:"Nothing from this import is left in the profile."}}
const cache={key:"",at:0,result:null}
function text(value){return value===undefined||value===null?"":String(value)}
function escapeHtml(value){return text(value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function plural(count,word){const number=Number(count)||0;return number+" "+word+(number===1?"":"s")}
function castParts(label){
const raw=text(label)
if(raw.indexOf(CAST_PREFIX)!==0)return null
const rest=raw.slice(CAST_PREFIX.length),open=rest.lastIndexOf(" (")
if(open<0||rest.slice(-1)!==")")return {tool:rest.trim(),from:""}
return {tool:rest.slice(0,open).trim(),from:rest.slice(open+2,-1).trim()}
}
function titleOf(item){
const cast=item&&item.cast?castParts(item.label):null
if(cast&&cast.tool)return cast.tool
return text(item&&(item.label||item.format||item.source))||"Import"
}
function originOf(item){
const cast=item&&item.cast?castParts(item.label):null
if(cast)return cast.from?"Cast from "+cast.from:"Cast from the terminal"
const by=item&&item.by==="ai"?"AI":item&&item.by==="chain"?"Chain":""
const source=text(item&&item.source)
return [by,source&&source!=="manual"&&source.toLowerCase()!==titleOf(item).toLowerCase()?source:"",by||source?"":"Import"].filter(Boolean).join(", ")||"Import"
}
function countsText(counts){
const numbers=counts||{}
const parts=[["ports","port"],["records","record"],["values","value"]].filter((pair)=>Number(numbers[pair[0]])>0).map((pair)=>plural(numbers[pair[0]],pair[1]))
return parts.join(", ")||"Nothing new"
}
function ago(stamp,now){
const time=Date.parse(text(stamp))
if(!Number.isFinite(time))return ""
const seconds=Math.max(0,Math.round(((now===undefined?Date.now():now)-time)/1000))
if(seconds<45)return "Just now"
if(seconds<3600)return Math.max(1,Math.round(seconds/60))+" min ago"
if(seconds<86400)return Math.round(seconds/3600)+" h ago"
if(seconds<86400*7)return plural(Math.round(seconds/86400),"day")+" ago"
return typeof LoyaProfileValues!=="undefined"&&LoyaProfileValues.formatDate?LoyaProfileValues.formatDate(stamp):text(stamp).slice(0,10)
}
function stateInfo(item){
const state=STATES[item&&item.state]||STATES.applied
const waiting=Number(item&&item.unchecked)||0
return {tone:state.tone,label:item&&item.state==="review"&&waiting?"Review "+waiting:state.label,note:item&&item.state==="review"&&waiting?plural(waiting,"item")+" landed unchecked. Check them in the profile or in OSINT.":state.note}
}
function undoState(item,options){
const settings=options||{}
if(settings.readOnly)return {shown:false,disabled:true,note:""}
if(!item||!item.can_undo)return {shown:!(item&&(item.state==="undone"||item.state==="gone")),disabled:true,note:text(item&&item.undo_note)||"Nothing to undo."}
return {shown:true,disabled:false,note:"Take what this added out of the profile"}
}
function leftText(item){
const left=(item&&item.remaining)||{}
const parts=[["values","value"],["records","record"],["ports","port"],["stale","stale mark"]].filter((pair)=>Number(left[pair[0]])>0).map((pair)=>plural(left[pair[0]],pair[1]))
return parts.join(", ")
}
function sourceDot(item){return typeof LoyaProfileValues!=="undefined"&&LoyaProfileValues.sourceBadgeHtml?LoyaProfileValues.sourceBadgeHtml({source:item.source},{dotOnly:true}):""}
function itemHtml(item,options,now){
const state=stateInfo(item),undo=undoState(item,options),title=escapeHtml(titleOf(item)),when=ago(item.imported_at,now)
const job=item.job&&item.job.job_key?'<button type="button" class="pin-act" data-pin-act="job" title="Show the terminal job of this cast"><i class="icon icon-command-line" aria-hidden="true"></i><span>Job</span></button>':""
const undoButton=undo.shown?'<button type="button" class="pin-act is-undo" data-pin-act="undo"'+(undo.disabled?" disabled":"")+' title="'+escapeHtml(undo.note)+'" aria-label="Undo '+title+'"><i class="icon icon-history" aria-hidden="true"></i><span>Undo</span></button>':""
return '<li class="pin-item is-'+state.tone+(item.cast?" is-cast":"")+'" data-import-id="'+escapeHtml(item.id)+'">'
+'<div class="pin-item-top">'+sourceDot(item)+'<span class="pin-item-title" title="'+escapeHtml(item.label||titleOf(item))+'">'+title+'</span><span class="pin-state is-'+state.tone+'" title="'+escapeHtml(state.note)+'">'+escapeHtml(state.label)+'</span></div>'
+'<div class="pin-item-counts">'+escapeHtml(countsText(item.counts))+'</div>'
+'<div class="pin-item-meta"><span>'+escapeHtml(originOf(item))+'</span>'+(when?'<span class="pin-item-when" title="'+escapeHtml(item.imported_at)+'">'+escapeHtml(when)+'</span>':"")+'</div>'
+'<div class="pin-item-actions"><button type="button" class="pin-act" data-pin-act="open" aria-label="Details of '+title+'"><span>Details</span></button>'+job+undoButton+'</div>'
+'</li>'
}
function emptyHtml(){
const options={compact:true,title:"Nothing has come in yet",text:"Results cast from the terminal and imports into this profile show up here, each with an undo."}
if(typeof EmptyState!=="undefined"&&EmptyState&&typeof EmptyState.html==="function")return EmptyState.html("terminal",options)
return '<div class="empty-state is-compact"><div class="empty-state-title">'+escapeHtml(options.title)+'</div><div class="empty-state-text">'+escapeHtml(options.text)+'</div></div>'
}
function headHtml(result){
const items=(result&&result.items)||[],total=Number(result&&result.total)||0
const count=total>items.length?"Last "+items.length+" of "+total:total?String(total):""
return '<div class="pin-head"><h3 class="pin-title"><i class="icon icon-download" aria-hidden="true"></i><span>Incoming</span>'+(count?'<span class="pin-count">'+escapeHtml(count)+'</span>':"")+'</h3><span class="pin-hint">What tools and imports added to this profile</span></div>'
}
function html(result,options,now){
const items=(result&&result.items)||[]
return '<section class="pin" aria-label="Incoming">'+headHtml(result)+(items.length?'<ul class="pin-strip">'+items.map((item)=>itemHtml(item,options,now)).join("")+'</ul>':'<div class="pin-empty">'+emptyHtml()+'</div>')+'</section>'
}
function loadingHtml(){return '<section class="pin is-loading" aria-label="Incoming" aria-busy="true">'+headHtml(null)+'<ul class="pin-strip" aria-hidden="true"><li class="pin-item is-skeleton"></li><li class="pin-item is-skeleton"></li><li class="pin-item is-skeleton"></li></ul></section>'}
function cacheKey(settings){return text(settings.targetId)+"|"+text(typeof settings.revision==="function"?settings.revision():settings.revision)}
function invalidate(){cache.key="";cache.result=null;cache.at=0}
function errorText(error,fallback){return text((error&&error.message)||error||fallback).replace(/^Error:\s*/,"")||fallback}
function mount(box,options){
const settings=options||{}
const call=settings.call||((name,args)=>bridgeCall(name,args||[]))
const notify=settings.notify||((message,kind)=>{if(typeof showToast==="function")showToast(message,kind)})
let result=null,closed=false,busy=""
if(!box||!settings.targetId)return {refresh:()=>Promise.resolve(null),close:()=>{}}
function find(importId){return ((result&&result.items)||[]).find((item)=>item.id===importId)||null}
function draw(){if(!closed)box.innerHTML=html(result,{readOnly:!!settings.readOnly})}
function load(force){
const key=cacheKey(settings)
if(!force&&cache.result&&cache.key===key&&Date.now()-cache.at<CACHE_MILLISECONDS){result=cache.result;draw();return Promise.resolve(result)}
if(!result)box.innerHTML=loadingHtml()
return Promise.resolve().then(()=>call("profiles.import_log",[settings.targetId,LIMIT])).then((loaded)=>{
result=loaded&&Array.isArray(loaded.items)?loaded:{items:[],total:0}
cache.key=key;cache.at=Date.now();cache.result=result
draw()
return result
}).catch(()=>{if(!closed)box.innerHTML="";return null})
}
function openJob(item){
if(!item||!item.job)return
if(typeof termNotifyOpenJob==="function"){termNotifyOpenJob(item.job.session_id,item.job.job_key);return}
notify("The terminal is not ready yet","error")
}
function undo(item){
if(!item||busy)return Promise.resolve(false)
if(undoState(item,{readOnly:!!settings.readOnly}).disabled)return Promise.resolve(false)
if(typeof settings.dirty==="function"&&settings.dirty()){notify("Save or discard your changes before you undo an import","error");return Promise.resolve(false)}
const ask=typeof appConfirm==="function"?appConfirm("Undo "+titleOf(item)+"?",{okLabel:"Undo",danger:true,bodyHtml:'<p class="pf-confirm-text">This takes '+escapeHtml(leftText(item)||"its items")+' out of the profile. A record it created goes with every value in it. Changes it made to items that were already there stay.</p>'}):Promise.resolve(true)
return Promise.resolve(ask).then((yes)=>{
if(!yes)return false
busy=item.id
const revision=typeof settings.revision==="function"?settings.revision():settings.revision
return call("profiles.import_undo",[settings.targetId,item.id,revision]).then((done)=>{
busy=""
invalidate()
if(item.cast)Promise.resolve().then(()=>call("terminal.cast_undone",[item.job?item.job.job_key:"",settings.targetId,item.id])).catch(()=>{})
notify(item.cast?"Live cast undone":"Import undone")
if(typeof settings.undone==="function")settings.undone(done,item)
else load(true)
return true
}).catch((error)=>{
busy=""
if(typeof settings.conflict==="function"&&settings.conflict(error))return false
notify(errorText(error,"Could not undo the import"),"error")
return false
})
})
}
function onClick(event){
const button=event.target&&event.target.closest?event.target.closest("[data-pin-act]"):null
if(!button||button.disabled)return
const row=button.closest("[data-import-id]"),item=row?find(row.getAttribute("data-import-id")):null
if(!item)return
const act=button.getAttribute("data-pin-act")
if(act==="open"&&typeof settings.open==="function")settings.open(item.id)
else if(act==="job")openJob(item)
else if(act==="undo")undo(item)
}
box.addEventListener("click",onClick)
load(false)
return {refresh:()=>load(true),undo:(importId)=>undo(find(importId)),close:()=>{closed=true;box.removeEventListener("click",onClick)},items:()=>((result&&result.items)||[]).slice()}
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("loya:profiles-changed",invalidate)
return {LIMIT,STATES,castParts,titleOf,originOf,countsText,ago,stateInfo,undoState,leftText,itemHtml,emptyHtml,html,loadingHtml,invalidate,mount}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaProfileIncoming
