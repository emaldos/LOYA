(function(root){
const tags=root.LoyaTags||(typeof require==="function"?require("./tag-picker.js").LoyaTags:null)
if(!tags)return
const PALETTE_KIND={profile:"target"}
const PALETTE_MAX=8
function openerItem(row){
const open=row&&row.open&&typeof row.open==="object"?row.open:{}
return Object.assign({kind:PALETTE_KIND[row.kind]||row.kind,title:row.title},open)
}
function fallbackOpen(item){
const go=(page)=>Promise.resolve(typeof goToPage==="function"?goToPage(page):null)
if(item.kind==="note")return go("notes").then(()=>{if(typeof notesOpen==="function")return notesOpen(item.id)})
if(item.kind==="command")return go("commands").then(()=>{if(typeof cmdsOpenCommand==="function")return cmdsOpenCommand(item.id,item.src)})
if(item.kind==="target")return go("targets").then(()=>{if(typeof tgtRevealTarget==="function")return tgtRevealTarget(item.id)})
if(item.kind==="project")return tags.openProject(item.id)
if(item.kind==="report")return root.Reporting&&typeof root.Reporting.open==="function"?root.Reporting.open(item.id):go("reporting")
if(item.kind==="chain")return typeof loyaOpenChain==="function"?loyaOpenChain(item.id):go("chains")
return go("targets")
}
function openItem(row){
const item=openerItem(row)
const openers=typeof PALETTE_OPENERS!=="undefined"?PALETTE_OPENERS:null
const open=openers&&openers[item.kind]?openers[item.kind]:fallbackOpen
return Promise.resolve().then(()=>open(item)).catch(()=>{})
}
function groupRows(rows){
const groups=[]
tags.KINDS.forEach((kind)=>{
const items=(rows||[]).filter((row)=>row&&row.kind===kind)
if(items.length)groups.push({kind,label:tags.KIND_LABELS[kind],items})
})
return groups
}
function rowHtml(row,index,tag){
const others=(row.tags||[]).filter((item)=>tags.keyOf(item)!==tags.keyOf(tag))
return '<li class="tg-tagged-row"><button type="button" class="tg-tagged-open" data-tg-index="'+index+'"><span class="tg-tagged-title">'+tags.escapeHtml(row.title)+"</span>"+(row.subtitle?'<span class="tg-tagged-sub">'+tags.escapeHtml(row.subtitle)+"</span>":"")+(row.archived?'<span class="arch-chip">Archived</span>':"")+"</button>"+(others.length?tags.chips(row.kind,row.ref,others,{max:4}):"")+"</li>"
}
function bodyHtml(rows,tag,kindFilter){
const groups=groupRows(rows).filter((group)=>!kindFilter||group.kind===kindFilter)
if(!groups.length)return '<div class="tg-tagged-empty">Nothing carries this tag'+(kindFilter?" in "+tags.escapeHtml(tags.KIND_LABELS[kindFilter]):"")+".</div>"
const order=new Map((rows||[]).map((row,position)=>[row,position]))
return groups.map((group)=>'<section class="tg-tagged-group" aria-label="'+tags.escapeHtml(group.label)+'"><h4 class="tg-tagged-group-head"><i class="icon icon-'+tags.KIND_ICONS[group.kind]+'" aria-hidden="true"></i><span>'+tags.escapeHtml(group.label)+'</span><span class="tg-tagged-count">'+group.items.length+'</span></h4><ul class="tg-tagged-list">'+group.items.map((row)=>rowHtml(row,order.get(row),tag)).join("")+"</ul></section>").join("")
}
function kindsHtml(rows,kindFilter){
const groups=groupRows(rows)
if(groups.length<2)return ""
return '<button type="button" class="tg-tagged-kind'+(kindFilter?"":" active")+'" data-tg-kind="" aria-pressed="'+(kindFilter?"false":"true")+'">All <span>'+rows.length+"</span></button>"+groups.map((group)=>'<button type="button" class="tg-tagged-kind'+(kindFilter===group.kind?" active":"")+'" data-tg-kind="'+group.kind+'" aria-pressed="'+(kindFilter===group.kind?"true":"false")+'">'+tags.escapeHtml(group.label)+" <span>"+group.items.length+"</span></button>").join("")
}
function openTagged(tag){
const name=tags.label(tag)
if(!name||typeof openModal!=="function"||typeof document==="undefined")return null
const card=document.createElement("div")
card.className="tg-tagged glass-panel"
card.setAttribute("role","dialog")
card.setAttribute("aria-label","Tagged: "+name)
card.innerHTML='<div class="tg-tagged-head"><h3 class="tg-tagged-heading">Tagged: '+tags.chipHtml(name,{open:false})+'</h3><label class="tg-tagged-archived"><input type="checkbox" class="tg-tagged-archived-box"><span>Show archived</span></label><button type="button" class="tg-tagged-close" aria-label="Close"><i class="icon icon-close"></i></button></div><div class="tg-tagged-kinds" role="toolbar" aria-label="Kinds"></div><div class="tg-tagged-body" aria-live="polite"><div class="tg-tagged-empty">Loading...</div></div>'
openModal(card)
tags.paint(card)
const body=card.querySelector(".tg-tagged-body")
const kinds=card.querySelector(".tg-tagged-kinds")
const archived=card.querySelector(".tg-tagged-archived-box")
let rows=[]
let kindFilter=""
function render(){
kinds.innerHTML=kindsHtml(rows,kindFilter)
body.innerHTML=bodyHtml(rows,name,kindFilter)
tags.paint(card)
}
function load(){
return bridgeCall("tags.items",[[name],null,"any",archived.checked]).then((result)=>{rows=Array.isArray(result)?result:[];if(kindFilter&&!rows.some((row)=>row.kind===kindFilter))kindFilter="";render()}).catch((error)=>{body.innerHTML='<div class="tg-tagged-empty tg-error">'+tags.escapeHtml(error&&error.message?error.message:"The tagged items could not be loaded.")+"</div>"})
}
card.querySelector(".tg-tagged-close").addEventListener("click",()=>closeModal())
archived.addEventListener("change",load)
kinds.addEventListener("click",(event)=>{const button=event.target.closest("[data-tg-kind]");if(!button)return;kindFilter=button.getAttribute("data-tg-kind")||"";render()})
body.addEventListener("click",(event)=>{
const button=event.target.closest("[data-tg-index]")
if(!button)return
const row=rows[Number(button.getAttribute("data-tg-index"))]
if(!row)return
closeModal(true)
openItem(row)
})
body.addEventListener("keydown",(event)=>{
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return
const buttons=Array.from(body.querySelectorAll(".tg-tagged-open"))
const at=buttons.indexOf(document.activeElement)
if(!buttons.length)return
event.preventDefault()
const next=buttons[(at<0?0:at+(event.key==="ArrowDown"?1:-1)+buttons.length)%buttons.length]
if(next)next.focus()
})
load().then(()=>{const first=body.querySelector(".tg-tagged-open");if(first)first.focus()})
return card
}
function paletteQuery(query){
const text=String(query||"").trim()
return text.charAt(0)==="#"?tags.keyOf(text.slice(1)):null
}
function paletteActions(query){
const needle=paletteQuery(query)
if(needle===null)return Promise.resolve(null)
return tags.catalog(true).then((rows)=>(rows||[]).filter((row)=>row&&row.tag&&Number(row.total||0)>0&&(!needle||tags.keyOf(row.tag).indexOf(needle)>=0)).sort((first,second)=>(tags.keyOf(first.tag).indexOf(needle)===0?0:1)-(tags.keyOf(second.tag).indexOf(needle)===0?0:1)||Number(second.total||0)-Number(first.total||0)).slice(0,PALETTE_MAX).map((row)=>({id:"tag-"+tags.keyOf(row.tag),label:"Tagged: "+row.tag+" ("+row.total+" item"+(Number(row.total)===1?"":"s")+")",keywords:"tag",run:()=>openTagged(row.tag),__action:true})))
}
Object.assign(tags,{openTagged,openItem,openerItem,groupRows,bodyHtml,kindsHtml,paletteQuery,paletteActions})
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTags:tags}
})(typeof window!=="undefined"?window:globalThis)
