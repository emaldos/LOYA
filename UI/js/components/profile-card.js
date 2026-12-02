const LoyaProfileCard=(()=>{
const FOCUSABLE='button:not([disabled]),[href],input:not([disabled]):not([type="hidden"]):not([type="file"]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'
const BASE_Z=130
const SIZES=["sm","md","lg","xl"]
const stack=[]
let counter=0
let listening=false
function escape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function host(){return document.getElementById("content")||document.body}
function top(){return stack.length?stack[stack.length-1]:null}
function focusables(root){return Array.from(root.querySelectorAll(FOCUSABLE)).filter((element)=>!element.closest("[hidden],.is-hidden,.hidden")&&!(element.classList&&element.classList.contains("ui-select-native")))}
function onKey(event){
const card=top()
if(!card||document.querySelector(".confirm-overlay"))return
if(event.key==="Escape"){
if(event.defaultPrevented)return
event.preventDefault()
event.stopPropagation()
card.requestClose("escape")
return
}
if(event.key!=="Tab")return
const items=focusables(card.root)
if(!items.length){event.preventDefault();return}
const first=items[0],last=items[items.length-1],active=document.activeElement
if(event.shiftKey&&(active===first||!card.root.contains(active))){event.preventDefault();last.focus()}
else if(!event.shiftKey&&(active===last||!card.root.contains(active))){event.preventDefault();first.focus()}
}
function sync(){
if(document.body&&document.body.classList)document.body.classList.toggle("pf-card-open",stack.length>0)
stack.forEach((card,index)=>{card.layer.classList.toggle("is-top",index===stack.length-1);card.layer.style.zIndex=String(BASE_Z+index*2)})
if(stack.length&&!listening){document.addEventListener("keydown",onKey,true);listening=true}
if(!stack.length&&listening){document.removeEventListener("keydown",onKey,true);listening=false}
}
function actionHtml(action){
const kind=action.kind==="primary"?" pf-button-primary":action.kind==="danger"?" pf-button-danger":action.kind==="link"?" pf-link":" pf-button-ghost"
return '<button type="button" class="'+(action.kind==="link"?"pf-link":"pf-button")+kind+(action.hidden?" is-hidden":"")+'" data-action="'+escape(action.id)+'"'+(action.disabled?" disabled":"")+'>'+(action.icon?'<i class="icon icon-'+escape(action.icon)+'"></i>':"")+'<span>'+escape(action.label||action.id)+'</span></button>'
}
function open(options){
const settings=Object.assign({size:"md",closeOnBackdrop:true,actions:[]},options||{})
const id="pfCard"+(++counter)
const opener=document.activeElement
const layer=document.createElement("div")
layer.className="pf-card-layer"
const scrim=document.createElement("div")
scrim.className="pf-card-scrim"
const root=document.createElement("div")
root.className="pf-card pf-card-"+(SIZES.indexOf(settings.size)>=0?settings.size:"md")+(settings.className?" "+settings.className:"")
root.setAttribute("role","dialog")
root.setAttribute("aria-modal","true")
root.setAttribute("aria-labelledby",id+"Title")
root.innerHTML='<header class="pf-card-head">'+(settings.icon?'<i class="icon icon-'+escape(settings.icon)+' pf-card-icon"></i>':"")+'<div class="pf-card-titles"><h2 class="pf-card-title" id="'+id+'Title"></h2><p class="pf-card-sub"></p></div><button type="button" class="pf-card-close" aria-label="Close"><i class="icon icon-close"></i></button></header><div class="pf-card-body"></div><footer class="pf-card-foot"><span class="pf-card-status" aria-live="polite"></span><div class="pf-card-actions"></div></footer>'
layer.append(scrim,root)
const body=root.querySelector(".pf-card-body"),foot=root.querySelector(".pf-card-foot"),actionsBox=root.querySelector(".pf-card-actions")
root.querySelector(".pf-card-title").textContent=settings.title||""
root.querySelector(".pf-card-sub").textContent=settings.subtitle||""
root.querySelector(".pf-card-sub").classList.toggle("is-hidden",!settings.subtitle)
if(typeof settings.body==="string")body.innerHTML=settings.body
else if(settings.body)body.appendChild(settings.body)
let actions=(settings.actions||[]).map((action)=>Object.assign({},action))
const renderActions=()=>{actionsBox.innerHTML=actions.map(actionHtml).join("");foot.classList.toggle("is-empty",!actions.length&&!foot.querySelector(".pf-card-status").textContent)}
renderActions()
let closed=false,busy=false,observer=null,sizeFrame=0
const card={id,root,body,foot,layer,
close(reason){
if(closed)return
closed=true
const index=stack.indexOf(card)
if(index>=0)stack.splice(index,1)
if(observer)observer.disconnect()
if(sizeFrame&&typeof cancelAnimationFrame==="function")cancelAnimationFrame(sizeFrame)
sizeFrame=0
layer.remove()
sync()
const next=top()
if(opener&&typeof opener.focus==="function"&&document.contains(opener))try{opener.focus()}catch(_){}
else if(next){const first=focusables(next.root)[0];if(first)first.focus()}
if(typeof settings.onClose==="function")settings.onClose(reason||"api")
},
requestClose(reason){
if(closed)return Promise.resolve(false)
if(busy&&reason!=="api")return Promise.resolve(false)
const check=typeof settings.onBeforeClose==="function"?settings.onBeforeClose:settings.beforeClose
const guard=typeof check==="function"?check(reason,card):true
return Promise.resolve(guard).then((allowed)=>{if(allowed===false)return false;card.close(reason);return true})
},
setBusy(flag){busy=!!flag;root.classList.toggle("is-busy",busy);root.setAttribute("aria-busy",busy?"true":"false");actionsBox.querySelectorAll("button").forEach((button)=>{const action=actions.find((item)=>item.id===button.dataset.action);button.disabled=busy||!!(action&&action.disabled)})},
setAction(actionId,patch){const action=actions.find((item)=>item.id===actionId);if(!action)return;Object.assign(action,patch||{});renderActions();if(busy)card.setBusy(true)},
setActions(list){actions=(list||[]).map((action)=>Object.assign({},action));renderActions()},
setTitle(value){root.querySelector(".pf-card-title").textContent=value||""},
setSubtitle(value){const sub=root.querySelector(".pf-card-sub");sub.textContent=value||"";sub.classList.toggle("is-hidden",!value)},
setStatus(value,kind){const status=root.querySelector(".pf-card-status");status.textContent=value||"";status.classList.toggle("is-error",kind==="error");status.classList.toggle("is-warning",kind==="warning");foot.classList.toggle("is-empty",!actions.length&&!value)},
isOpen(){return !closed}
}
actionsBox.addEventListener("click",(event)=>{
const button=event.target.closest("[data-action]")
if(!button||button.disabled)return
const actionId=button.dataset.action
const handled=typeof settings.onAction==="function"?settings.onAction(actionId,card):undefined
if(actionId==="cancel"&&handled!==false)card.close("action")
})
root.querySelector(".pf-card-close").addEventListener("click",()=>card.requestClose("close"))
scrim.addEventListener("mousedown",(event)=>{if(event.target===scrim&&settings.closeOnBackdrop&&top()===card)card.requestClose("backdrop")})
stack.push(card)
host().appendChild(layer)
sync()
const sizeNow=()=>{sizeFrame=0;if(closed)return;const width=root.getBoundingClientRect().width;root.classList.toggle("is-narrow",width>0&&width<600)}
if(typeof ResizeObserver==="function"){observer=new ResizeObserver(()=>{if(sizeFrame)return;if(typeof requestAnimationFrame==="function")sizeFrame=requestAnimationFrame(sizeNow);else sizeNow()});observer.observe(root)}
const wanted=settings.initialFocus?root.querySelector(settings.initialFocus):null
const target=wanted||focusables(body)[0]||root.querySelector(".pf-card-close")
if(target)try{target.focus()}catch(_){}
return card
}
function closeAll(reason){stack.slice().reverse().forEach((card)=>card.close(reason||"api"))}
return {open,top,closeAll,count:()=>stack.length}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaProfileCard
