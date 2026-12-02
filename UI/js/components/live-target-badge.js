const LIVE_BADGE_SECRET_RX=/pass|pwd|secret|token|hash|ntlm|key|cred|cookie|session|private|otp|pin|bearer/i
const liveBadge={target:null,profile:"",timer:null,choices:{},names:[],recent:null}
const LIVE_BADGE_KINDS={organization:"Organization",host:"Host",web_application:"Web application",network:"Network",custom:"Custom"}
const LIVE_BADGE_KIND_ICONS={organization:"building",host:"server",web_application:"app-window",network:"network",custom:"target"}
const LIVE_BADGE_ENGAGEMENT={not_started:"Not started",in_progress:"In progress",compromised:"Compromised",reported:"Reported"}
const LIVE_BADGE_SEARCH_FROM=7
const LIVE_BADGE_RECENT=6
const LIVE_BADGE_FOCUSABLE='button:not([disabled]),input:not([disabled])'
function liveBadgeEsc(s){return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function liveBadgePick(targets){return (targets||[]).find((t)=>String(t.status||"").toLowerCase()==="live")||null}
function liveBadgeHide(text){return LoyaElements.hide(text,liveBadge.target&&liveBadge.target.values)}
function liveBadgeIsSecret(key){return LIVE_BADGE_SECRET_RX.test(String(key||""))}
function liveBadgeKindLabel(kind){return LIVE_BADGE_KINDS[String(kind||"").toLowerCase()]||""}
function liveBadgeKindIcon(kind){return LIVE_BADGE_KIND_ICONS[String(kind||"").toLowerCase()]||"target"}
function liveBadgeAmbiguous(choices,names,vals){
const known=(names||[]).concat((vals||[]).map((pair)=>pair[0]))
return Object.keys(choices||{}).filter((lower)=>(Number(choices[lower])||0)>1).map((lower)=>({name:known.find((name)=>String(name).toLowerCase()===lower)||lower,count:Number(choices[lower])}))
}
function liveBadgeValueOf(values,name){const key=Object.keys(values||{}).find((item)=>item.toLowerCase()===name);return key?String(values[key]||"").trim():""}
function liveBadgeAgo(iso,now){
const time=Date.parse(String(iso||""))
if(!isFinite(time))return ""
const seconds=Math.max(0,Math.round(((now===undefined?Date.now():now)-time)/1000))
if(seconds<60)return "just now"
if(seconds<3600)return Math.floor(seconds/60)+"m ago"
if(seconds<86400)return Math.floor(seconds/3600)+"h ago"
return Math.floor(seconds/86400)+"d ago"
}
function liveBadgeFacts(target,now){
const values=(target&&target.values)||{},profile=(target&&target.profile)||{}
const ports=Array.isArray(profile.ports)?profile.ports:[]
const open=ports.filter((port)=>port&&port.status==="open").length
const hosts=((profile.records||{}).hosts||[]).length
const address=liveBadgeValueOf(values,"ipv4")||liveBadgeValueOf(values,"ipv6")
const domain=liveBadgeValueOf(values,"domain")||liveBadgeValueOf(values,"host")
const facts=[{label:"Address",value:address,mono:true},{label:"Domain",value:domain,mono:true},{label:"Open ports",value:ports.length?open+" of "+ports.length:"",mono:false}]
if(hosts)facts.push({label:"Hosts",value:String(hosts),mono:false})
facts.push({label:"Last used",value:liveBadgeAgo(target&&(target.last_used_at||target.updated),now),mono:false})
return facts.slice(0,4).map((fact)=>Object.assign(fact,{empty:!fact.value,value:fact.value||"None yet"}))
}
function liveBadgeEnvName(key){const name=String(key||"").toUpperCase().replace(/[^A-Z0-9_]+/g,"_").replace(/^_+|_+$/g,"");return /^[0-9]/.test(name)?"_"+name:name}
function liveBadgeEnv(vals){return (vals||[]).filter((pair)=>!liveBadgeIsSecret(pair[0])&&liveBadgeEnvName(pair[0])).map((pair)=>"export "+liveBadgeEnvName(pair[0])+"='"+String(pair[1]).replace(/'/g,"'\\''")+"'").join("\n")}
function liveBadgeNoticeText(several){
if(!several||!several.length)return ""
if(several.length===1)return "{"+several[0].name+"} has "+several[0].count+" values"
return several.length+" elements have several values"
}
function liveBadgeRefresh(){
return Promise.all([bridgeCall("targets.targets"),bridgeCall("targets.list_profiles").catch(()=>[]),bridgeCall("search.live_target").catch(()=>null)]).then(([targets,profiles,live])=>{
liveBadge.target=liveBadgePick(targets)
liveBadge.choices=(live&&liveBadge.target&&(!live.target_id||live.target_id===liveBadge.target.id)&&live.choices)||{}
liveBadge.names=(live&&live.names)||[]
const active=(profiles||[]).find((p)=>p.active)
liveBadge.profile=active?active.name:""
liveBadgeRender()
const card=document.getElementById("liveTargetCard")
if(card)liveBadgeFillCard(card)
}).catch(()=>{})
}
function liveBadgeExtras(btn,target){
if(typeof btn.querySelector!=="function"||typeof document.createElement!=="function")return
let kind=btn.querySelector(".titlebar-live-kind"),need=btn.querySelector(".titlebar-live-need")
if(!kind){kind=document.createElement("span");kind.className="titlebar-live-kind";btn.appendChild(kind)}
if(!need){need=document.createElement("span");need.className="titlebar-live-need";btn.appendChild(need)}
const label=target?liveBadgeKindLabel(target.kind):""
const several=target?liveBadgeAmbiguous(liveBadge.choices,liveBadge.names,Object.entries(target.values||{})).length:0
kind.textContent=label
kind.classList.toggle("hidden",!label)
need.textContent=several?String(several):""
need.classList.toggle("hidden",!several)
need.setAttribute("aria-label",several?several+" element"+(several===1?"":"s")+" need a choice":"")
}
function liveBadgeRender(){
const btn=document.getElementById("titlebarLive")
if(!btn)return
const t=liveBadge.target
btn.classList.toggle("hidden",false)
btn.classList.toggle("is-idle",!t)
document.getElementById("titlebarLiveName").textContent=t?t.name:"No live profile"
liveBadgeExtras(btn,t)
btn.dataset.tip=t?`Live: ${t.name}${liveBadge.profile?" (workspace "+liveBadge.profile+")":""} - click for details`:"No profile is live - click to choose one"
if(btn.getAttribute("aria-expanded")!=="true")btn.title=btn.dataset.tip
}
function liveBadgeClose(){
const card=document.getElementById("liveTargetCard")
if(card)card.remove()
document.removeEventListener("mousedown",liveBadgeOutside,true)
document.removeEventListener("keydown",liveBadgeKey,true)
const btn=document.getElementById("titlebarLive")
if(btn){btn.setAttribute("aria-expanded","false");if(btn.dataset.tip)btn.title=btn.dataset.tip}
}
function liveBadgeOutside(e){
const card=document.getElementById("liveTargetCard"),btn=document.getElementById("titlebarLive")
if(card&&!card.contains(e.target)&&!(btn&&btn.contains(e.target)))liveBadgeClose()
}
function liveBadgeKey(e){
if(e.key==="Escape"){e.stopPropagation();liveBadgeClose();const b=document.getElementById("titlebarLive");if(b)b.focus();return}
if(e.key!=="Tab")return
const card=document.getElementById("liveTargetCard")
if(!card)return
const items=Array.from(card.querySelectorAll(LIVE_BADGE_FOCUSABLE)).filter((item)=>item.offsetParent!==null)
if(!items.length)return
const first=items[0],last=items[items.length-1],active=document.activeElement
if(e.shiftKey&&(active===first||!card.contains(active))){e.preventDefault();last.focus()}
else if(!e.shiftKey&&(active===last||!card.contains(active))){e.preventDefault();first.focus()}
}
function liveBadgeFilter(vals,query){
const q=String(query||"").trim().toLowerCase()
if(!q)return vals.map((pair,i)=>({pair,i}))
return vals.map((pair,i)=>({pair,i})).filter(({pair})=>String(pair[0]).toLowerCase().includes(q)||(!liveBadgeIsSecret(pair[0])&&String(pair[1]).toLowerCase().includes(q)))
}
function liveBadgeRowHtml(k,v,i,count){
const secret=liveBadgeIsSecret(k)
return `<li class="live-card-row${secret?" is-secret":""}"><span class="live-card-key">{${liveBadgeEsc(k)}}</span><span class="live-card-val mono${secret?" masked":""}" data-i="${i}">${secret?"&bull;&bull;&bull;&bull;&bull;&bull;&bull;&bull;":liveBadgeEsc(v)}</span>${count>1?`<span class="pf-val-live-count">${count} values</span>`:""}${secret?`<button type="button" class="live-card-icon" data-act="reveal" data-i="${i}" aria-label="Show or hide {${liveBadgeEsc(k)}}"><i class="icon icon-eye"></i></button>`:""}<button type="button" class="live-card-icon" data-act="copy" data-i="${i}" aria-label="Copy {${liveBadgeEsc(k)}}"><i class="icon icon-copy"></i></button></li>`
}
function liveBadgeRenderList(card){
const host=card.querySelector(".live-card-body"),count=card.querySelector(".live-card-count")
if(!host)return
const vals=card._vals||[]
const input=card.querySelector(".live-card-search input")
const hits=liveBadgeFilter(vals,input?input.value:"")
if(!vals.length)host.innerHTML=`<div class="live-card-empty">This profile has no command values yet. Open the profile to add {IPv4}, {Domain} and the other elements your commands use.</div>`
else if(!hits.length)host.innerHTML=`<div class="live-card-empty">No value matches your search.</div>`
else host.innerHTML=`<ul class="live-card-list">${hits.map(({pair,i})=>liveBadgeRowHtml(pair[0],pair[1],i,Number(liveBadge.choices[String(pair[0]).toLowerCase()])||0)).join("")}</ul>`
if(count)count.textContent=input&&input.value.trim()?`${hits.length} of ${vals.length}`:String(vals.length)
}
function liveBadgeHeadHtml(t,several){
const eng=String(t.engagement_status||"not_started").toLowerCase(),kind=liveBadgeKindLabel(t.kind)
const sub=[kind,liveBadge.profile?"Workspace "+liveBadge.profile:""].filter(Boolean).map(liveBadgeEsc).join(" &middot; ")
const facts=liveBadgeFacts(t).map((fact)=>`<div class="live-card-fact${fact.empty?" is-empty":""}"><span class="live-card-fact-label">${liveBadgeEsc(fact.label)}</span><span class="live-card-fact-value${fact.mono&&!fact.empty?" mono":""}">${liveBadgeEsc(fact.value)}</span></div>`).join("")
const canChoose=several.length&&typeof LoyaValuePicker!=="undefined"&&LoyaValuePicker
const notice=canChoose?`<div class="live-card-notice"><i class="icon icon-info" aria-hidden="true"></i><span>${liveBadgeEsc(liveBadgeNoticeText(several))}. Commands ask which one to use until you choose.</span><button type="button" class="live-card-btn" data-act="choose">Choose values</button></div>`:""
return `<div class="live-card-head"><span class="live-card-kind" aria-hidden="true"><i class="icon icon-${liveBadgeKindIcon(t.kind)}"></i></span><div class="live-card-title"><div class="live-card-name">${liveBadgeEsc(t.name)}</div><div class="live-card-sub">${sub}</div></div><span class="live-card-live"><span class="live-card-dot" aria-hidden="true"></span>Live</span><span class="live-card-eng eng-${liveBadgeEsc(eng)}">${liveBadgeEsc(LIVE_BADGE_ENGAGEMENT[eng]||eng)}</span></div><div class="live-card-facts">${facts}</div>${notice}`
}
function liveBadgeFillCard(card){
const t=liveBadge.target
if(!t){if(!card.classList.contains("is-idle"))liveBadgeFillIdle(card);return}
const vals=Object.entries(t.values||{}).filter(([,v])=>String(v||"").trim())
card._vals=vals
const several=liveBadgeAmbiguous(liveBadge.choices,liveBadge.names,vals)
card._several=several
const head=liveBadgeHeadHtml(t,several)
if(!card.querySelector(".live-card-body")||card._targetId!==t.id){
card._targetId=t.id
card.classList.remove("is-idle")
card.innerHTML=`<div class="live-card-headwrap">${head}</div>
<div class="live-card-section"><span class="live-card-section-title">Command values</span><span class="live-card-count"></span><label class="live-card-search"><i class="icon icon-search"></i><input type="text" placeholder="Search values" aria-label="Search the live profile's values" spellcheck="false" autocomplete="off"></label></div>
<div class="live-card-body"></div>
<div class="live-card-actions"><button type="button" class="live-card-btn" data-act="env"><i class="icon icon-copy"></i><span>Copy as env</span></button><span class="live-card-spacer"></span><button type="button" class="live-card-btn" data-act="targets"><i class="icon icon-target"></i><span>Switch profile</span></button><button type="button" class="live-card-btn primary" data-act="edit"><i class="icon icon-edit"></i><span>Open profile</span></button></div>`
const input=card.querySelector(".live-card-search input")
input.addEventListener("input",()=>liveBadgeRenderList(card))
input.addEventListener("keydown",(e)=>{if(e.key==="Escape"&&input.value){e.stopPropagation();input.value="";liveBadgeRenderList(card)}})
}else{
card.querySelector(".live-card-headwrap").innerHTML=head
}
card.querySelector(".live-card-search").classList.toggle("hidden",vals.length<LIVE_BADGE_SEARCH_FROM)
const env=card.querySelector('[data-act="env"]')
if(env)env.disabled=!liveBadgeEnv(vals)
liveBadgeRenderList(card)
}
function liveBadgeRecentHtml(rows){
if(rows===null)return '<div class="live-card-empty">Loading profiles...</div>'
if(!rows.length)return '<div class="live-card-empty">There are no profiles in this workspace yet.</div>'
return `<ul class="live-card-recent">${rows.slice(0,LIVE_BADGE_RECENT).map((row)=>`<li><button type="button" class="live-card-pick" data-act="live" data-id="${liveBadgeEsc(row.id)}"><span class="live-card-kind" aria-hidden="true"><i class="icon icon-${liveBadgeKindIcon(row.kind)}"></i></span><span class="live-card-pick-name">${liveBadgeEsc(row.name)}</span><span class="live-card-pick-kind">${liveBadgeEsc(liveBadgeKindLabel(row.kind))}</span><span class="live-card-pick-go">Set live</span></button></li>`).join("")}</ul>`
}
function liveBadgeFillIdle(card){
card._targetId=""
card._vals=[]
card.classList.add("is-idle")
card.innerHTML=`<div class="live-card-head"><span class="live-card-kind is-idle" aria-hidden="true"><i class="icon icon-target"></i></span><div class="live-card-title"><div class="live-card-name">No live profile</div><div class="live-card-sub">Commands fill their {elements} from the live profile. Pick one to start.</div></div></div>
<div class="live-card-section"><span class="live-card-section-title">Recent profiles</span></div>
<div class="live-card-body">${liveBadgeRecentHtml(liveBadge.recent)}</div>
<div class="live-card-actions"><span class="live-card-spacer"></span><button type="button" class="live-card-btn primary" data-act="targets"><i class="icon icon-target"></i><span>All profiles</span></button></div>`
bridgeCall("profiles.list").then((rows)=>{
liveBadge.recent=(rows||[]).filter((row)=>!row.archived).sort((a,b)=>String(b.updated||"").localeCompare(String(a.updated||"")))
const body=card.querySelector(".live-card-body")
if(card.isConnected&&body&&card.classList.contains("is-idle"))body.innerHTML=liveBadgeRecentHtml(liveBadge.recent)
}).catch(()=>{liveBadge.recent=[];const body=card.querySelector(".live-card-body");if(body)body.innerHTML='<div class="live-card-empty">Could not load the profiles.</div>'})
}
function liveBadgeCopy(text,done){
if(!navigator.clipboard){showToast("Copy failed","error");return}
navigator.clipboard.writeText(text).then(()=>showToast(done)).catch(()=>showToast("Copy failed","error"))
}
function liveBadgeGoProfiles(id,edit){
liveBadgeClose()
Promise.resolve(goToPage("targets")).then(()=>{
if(typeof tgtSwitchTab==="function")tgtSwitchTab("profiles")
if(edit&&id&&typeof profilesOpenForm==="function")profilesOpenForm(id)
})
}
function liveBadgeAct(card,button){
const act=button.dataset.act,i=Number(button.dataset.i),pair=(card._vals||[])[i]
const id=liveBadge.target&&liveBadge.target.id
if(act==="copy"&&pair){liveBadgeCopy(pair[1],"Copied {"+pair[0]+"}");return}
if(act==="reveal"&&pair){const v=card.querySelector(`.live-card-val[data-i="${i}"]`);if(v){const shown=!v.classList.contains("masked");v.textContent=shown?"•".repeat(8):pair[1];v.classList.toggle("masked",shown);const icon=button.querySelector(".icon");if(icon)icon.className="icon icon-"+(shown?"eye":"eye-off")}return}
if(act==="env"){const text=liveBadgeEnv(card._vals);if(text)liveBadgeCopy(text,"Copied "+text.split("\n").length+" values as export lines, secrets left out");return}
if(act==="choose"){
liveBadgeClose()
LoyaValuePicker.chooseDefaults(id,(card._several||[]).map((item)=>item.name)).then((done)=>{if(done)liveBadgeRefresh()})
return
}
if(act==="live"){
button.disabled=true
bridgeCall("profiles.set_live",[button.dataset.id]).then(()=>{liveBadgeClose();document.dispatchEvent(new CustomEvent("loya:live-target-changed"));return liveBadgeRefresh()}).catch((error)=>{button.disabled=false;showToast(error&&error.message?error.message:"Could not set the profile live","error")})
return
}
if(act==="edit"){liveBadgeGoProfiles(id,true);return}
if(act==="targets")liveBadgeGoProfiles(id,false)
}
function liveBadgeOpen(){
if(document.getElementById("liveTargetCard")){liveBadgeClose();return}
const btn=document.getElementById("titlebarLive")
if(!btn)return
const card=document.createElement("div")
card.id="liveTargetCard"
card.className="live-target-card glass-panel"
card.setAttribute("role","dialog")
card.setAttribute("aria-label",liveBadge.target?"Live profile details":"Choose a live profile")
liveBadgeFillCard(card)
document.body.appendChild(card)
const r=btn.getBoundingClientRect()
card.style.left=Math.round(Math.max(8,Math.min(r.left,window.innerWidth-card.offsetWidth-8)))+"px"
card.style.top=Math.round(r.bottom+8)+"px"
btn.setAttribute("aria-expanded","true")
btn.removeAttribute("title")
const search=card.querySelector(".live-card-search:not(.hidden) input"),first=search||card.querySelector(".live-card-actions .primary")
if(first)first.focus()
card.addEventListener("click",(e)=>{const b=e.target.closest("[data-act]");if(b)liveBadgeAct(card,b)})
document.addEventListener("mousedown",liveBadgeOutside,true)
document.addEventListener("keydown",liveBadgeKey,true)
}
function initLiveTargetBadge(){
const btn=document.getElementById("titlebarLive")
if(!btn)return
btn.addEventListener("click",liveBadgeOpen)
document.addEventListener("loya:live-target-changed",liveBadgeRefresh)
document.addEventListener("loya:page-shown",liveBadgeRefresh)
document.addEventListener("loya:target-keys-changed",liveBadgeRefresh)
window.addEventListener("focus",liveBadgeRefresh)
liveBadge.timer=setInterval(()=>{if(!document.hidden)liveBadgeRefresh()},15000)
liveBadgeRefresh()
}
if(typeof document!=="undefined"){if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",initLiveTargetBadge);else initLiveTargetBadge()}
if(typeof module!=="undefined"&&module.exports)module.exports={liveBadgePick,liveBadgeIsSecret,liveBadgeEsc,liveBadgeFilter,liveBadgeRender,liveBadgeClose,liveBadge,liveBadgeKindLabel,liveBadgeKindIcon,liveBadgeAmbiguous,liveBadgeRowHtml,liveBadgeFacts,liveBadgeAgo,liveBadgeEnv,liveBadgeEnvName,liveBadgeNoticeText}
