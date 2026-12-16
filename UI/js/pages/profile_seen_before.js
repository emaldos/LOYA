const PROFILE_SEEN_REFRESH_MS=1500
const PROFILE_SEEN_KINDS=[{kind:"finding",label:"Findings",icon:"pf-seen-icon-finding"},{kind:"note",label:"Notes",icon:"pf-seen-icon-note"},{kind:"command",label:"Commands",icon:"pf-seen-icon-command"}]
const ProfileSeenBeforeCore={
escape(value){return String(value===null||value===undefined?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")},
plural(count,word){return count+" "+word+(count===1?"":(/ch$/.test(word)?"es":"s"))},
countLabel(count){return count>99?"99+":String(count)},
chipTitle(count){return "Seen before: "+ProfileSeenBeforeCore.plural(count,"match")+" in past work"},
chipHtml(portId,count){
if(!(count>0))return ""
const escape=ProfileSeenBeforeCore.escape
return '<button type="button" class="pf-seen-chip" data-seen-port="'+escape(portId)+'" aria-haspopup="dialog" title="'+escape(ProfileSeenBeforeCore.chipTitle(count))+'" aria-label="'+escape(ProfileSeenBeforeCore.chipTitle(count))+'"><i class="icon pf-seen-icon-history" aria-hidden="true"></i><span>'+ProfileSeenBeforeCore.countLabel(count)+'</span></button>'
},
serviceLabel(service){
const item=service||{}
const name=[item.product,item.version].filter(Boolean).join(" ")||item.service||""
const port=item.port?item.port+"/"+(item.protocol||"tcp"):""
return [name,port].filter(Boolean).join(" on ")
},
groups(matches){return PROFILE_SEEN_KINDS.map((group)=>Object.assign({},group,{items:(matches||[]).filter((match)=>match&&match.kind===group.kind)})).filter((group)=>group.items.length)},
rowHtml(match,index){
const escape=ProfileSeenBeforeCore.escape
const where=[match.project,match.project&&match.kind!=="finding"?"":match.context].filter(Boolean).join(", ")||(match.kind==="command"?"Command library":match.kind==="note"?"Notes":"Report")
const severity=match.kind==="finding"&&/^(critical|high|medium|low|info)$/.test(match.severity||"")?'<span class="pf-seen-sev is-'+match.severity+'">'+match.severity+'</span>':""
return '<button type="button" class="pf-seen-row" data-seen-index="'+index+'"><span class="pf-seen-row-main"><span class="pf-seen-row-title">'+escape(match.title)+'</span><span class="pf-seen-row-meta"><span class="pf-seen-tier is-tier-'+(Number(match.tier)||1)+'">'+escape(match.tier_label||"")+'</span><span class="pf-seen-row-where">'+escape(where)+'</span></span></span>'+severity+'<i class="icon pf-seen-icon-open" aria-hidden="true"></i></button>'
},
bodyHtml(result){
const escape=ProfileSeenBeforeCore.escape
const matches=(result&&result.matches)||[]
const lists=ProfileSeenBeforeCore.groups(matches).map((group)=>'<section class="pf-seen-group"><h4 class="pf-seen-group-head"><i class="icon '+group.icon+'" aria-hidden="true"></i><span>'+group.label+'</span><span class="pf-seen-group-count">'+((result.counts||{})[group.kind]||group.items.length)+'</span></h4>'+group.items.map((match)=>ProfileSeenBeforeCore.rowHtml(match,matches.indexOf(match))).join("")+'</section>').join("")
const empty='<p class="pf-seen-empty">Nothing in past work matches this service any more.</p>'
const more=result&&result.truncated?'<p class="pf-seen-more">Showing the best '+matches.length+' of '+escape(result.total)+'. Search for the product to see the rest.</p>':""
const label=ProfileSeenBeforeCore.serviceLabel(result&&result.service)
return '<header class="pf-seen-head"><span class="pf-seen-badge" aria-hidden="true"><i class="icon pf-seen-icon-history"></i></span><div class="pf-seen-head-text"><h3 class="pf-seen-title">Seen before</h3><p class="pf-seen-sub">'+escape(label||"This service")+'</p></div></header><div class="pf-seen-list">'+(lists||empty)+more+'</div><footer class="pf-seen-foot"><label class="pf-seen-switch"><input type="checkbox" data-seen-all'+(result&&result.all_workspaces?" checked":"")+'><span>Include all workspaces</span></label><button type="button" class="pf-link" data-seen-off>Turn off for this workspace</button></footer>'
}
}
const profileSeenState={targetId:"",counts:{},enabled:true,loadedAt:0,loading:null,popover:null}
function profileSeenCall(method,args){return typeof bridgeCall==="function"?bridgeCall("seen."+method,args||[]):Promise.reject(new Error("bridge missing"))}
function profileSeenTargetId(){return typeof pfEd!=="undefined"&&pfEd.open&&!pfEd.isNew?String(pfEd.targetId||""):""}
function profileSeenPaint(root){
if(!root||!root.isConnected)return
const targetId=profileSeenTargetId()
const known=targetId&&targetId===profileSeenState.targetId
root.querySelectorAll("tr[data-port]").forEach((row)=>{
const cell=row.querySelector(".pf-port-product")
if(!cell||!cell.parentElement)return
const count=known&&profileSeenState.enabled?profileSeenState.counts[row.dataset.port]||0:0
const old=cell.parentElement.querySelector(".pf-seen-chip")
if(old&&Number(old.dataset.seenCount)===count)return
if(old)old.remove()
if(!count)return
cell.parentElement.classList.add("pf-seen-cell")
cell.insertAdjacentHTML("afterend",ProfileSeenBeforeCore.chipHtml(row.dataset.port,count))
cell.parentElement.querySelector(".pf-seen-chip").dataset.seenCount=String(count)
})
const filters=root.querySelector(".pf-ports-filters")
if(!filters)return
const off=filters.querySelector(".pf-seen-off")
const show=known&&!profileSeenState.enabled
if(off&&!show)off.remove()
if(!off&&show)filters.insertAdjacentHTML("beforeend",'<button type="button" class="pf-link pf-seen-off" data-seen-on title="Show matches from past work on these rows">Seen before is off. Turn on</button>')
}
function profileSeenPaintAll(){document.querySelectorAll(".pf-ports").forEach(profileSeenPaint)}
function profileSeenLoad(force){
const targetId=profileSeenTargetId()
if(!targetId)return Promise.resolve()
if(profileSeenState.loading&&profileSeenState.loading.targetId===targetId&&!force)return profileSeenState.loading.promise
if(!force&&profileSeenState.targetId===targetId&&Date.now()-profileSeenState.loadedAt<PROFILE_SEEN_REFRESH_MS)return Promise.resolve()
const promise=profileSeenCall("for_target",[targetId]).then((result)=>{
if(profileSeenTargetId()!==targetId)return
profileSeenState.targetId=targetId
profileSeenState.counts=(result&&result.ports)||{}
profileSeenState.enabled=!result||result.enabled!==false
profileSeenState.loadedAt=Date.now()
profileSeenPaintAll()
}).catch(()=>{}).then(()=>{if(profileSeenState.loading&&profileSeenState.loading.promise===promise)profileSeenState.loading=null})
profileSeenState.loading={targetId,promise}
return promise
}
function profileSeenDecorate(root){
profileSeenPaint(root)
return profileSeenLoad(false)
}
function profileSeenOpenMatch(match){
if(profileSeenState.popover)profileSeenState.popover.close()
const openers=typeof PALETTE_OPENERS!=="undefined"?PALETTE_OPENERS:null
const open=openers&&openers[match.kind]
if(open)return Promise.resolve().then(()=>open(match)).catch(()=>{})
return Promise.resolve()
}
function profileSeenSet(patch){return profileSeenCall("set_settings",[patch]).then(()=>profileSeenLoad(true)).catch((error)=>{if(typeof showToast==="function")showToast(String((error&&error.message)||error||"Could not save the setting"),"error")})}
function profileSeenOpen(anchor){
const targetId=profileSeenTargetId(),portId=anchor.dataset.seenPort
if(!targetId||typeof LoyaProfileValues==="undefined"||typeof LoyaProfileValues.openPopover!=="function")return null
const box=document.createElement("div")
box.className="pf-seen"
box.innerHTML='<p class="pf-seen-loading">Looking through past work...</p>'
const pop=LoyaProfileValues.openPopover(anchor,box,{className:"pf-seen-popover",label:"Seen before",focus:false,onClose:()=>{profileSeenState.popover=null}})
profileSeenState.popover=pop
let matches=[]
const draw=()=>profileSeenCall("for_service",[targetId,"port:"+portId]).then((result)=>{
if(!box.isConnected)return
if(result&&result.enabled===false){pop.close();return profileSeenLoad(true)}
matches=(result&&result.matches)||[]
box.innerHTML=ProfileSeenBeforeCore.bodyHtml(result||{})
pop.place()
const first=box.querySelector(".pf-seen-row")
if(first)try{first.focus()}catch(_){}
}).catch((error)=>{if(box.isConnected)box.innerHTML='<p class="pf-seen-empty">'+ProfileSeenBeforeCore.escape(String((error&&error.message)||"Could not load the matches."))+'</p>'})
box.addEventListener("click",(event)=>{
const row=event.target.closest("[data-seen-index]")
if(row){const match=matches[Number(row.dataset.seenIndex)];if(match)profileSeenOpenMatch(match);return}
if(event.target.closest("[data-seen-off]")){pop.close();profileSeenSet({enabled:false}).then(()=>{if(typeof showToast==="function")showToast("Seen before is off for this workspace")})}
})
box.addEventListener("change",(event)=>{if(event.target.matches("[data-seen-all]"))profileSeenSet({all_workspaces:event.target.checked}).then(draw)})
draw()
return pop
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("click",(event)=>{
const target=event.target&&event.target.closest?event.target:null
if(!target)return
const chip=target.closest(".pf-seen-chip")
if(chip){event.preventDefault();event.stopPropagation();profileSeenOpen(chip);return}
if(target.closest("[data-seen-on]")){event.preventDefault();event.stopPropagation();profileSeenSet({enabled:true})}
},true)
if(typeof module!=="undefined"&&module.exports)module.exports=ProfileSeenBeforeCore
