const NOTES_GLOSSARY_KEY="loya.notes.glossary"
const NOTES_GLOSSARY_MAX=50
const NOTES_GLOSSARY_PACK_LIMIT=500
const NOTES_GLOSSARY_TIP_ID="notesGlossaryTip"
const NOTES_GLOSSARY_SKIP='a,code,pre,kbd,samp,script,style,textarea,button,select,label,summary,svg,math,h1,h2,h3,h4,h5,h6,[role="button"],[contenteditable="true"],.cmd-card,.cmd-card-embed,.note-secret,.cve-ref,.notes-glossary-term'
const NotesGlossaryCore=(()=>{
const ACRONYM=/^[A-Z0-9]{2,6}$/
const WORD_CHARACTER=/[A-Za-z0-9_]/
const EXACT_CASE_LENGTH=3
function forms(term){
const text=String(term==null?"":term).trim()
if(!text)return []
const short=text.match(/^(.+?)\s*\(([^()]+)\)$/)
if(short)return [short[1].trim(),short[2].trim()].filter(Boolean)
const parts=text.split(/,\s*|\s+and\s+/).map((part)=>part.trim()).filter(Boolean)
if(parts.length>1&&parts.every((part)=>ACRONYM.test(part)))return parts
return [text]
}
function buildIndex(items){
const byFirst=new Map(),entries=new Map()
;(Array.isArray(items)?items:[]).forEach((item)=>{
if(!item||typeof item.id!=="string"||typeof item.term!=="string"||typeof item.definition!=="string"||!item.id||entries.has(item.id))return
entries.set(item.id,{id:item.id,term:item.term,definition:item.definition})
forms(item.term).forEach((form)=>{
const lower=form.toLowerCase()
const first=(lower.match(/^[a-z0-9]+/)||[""])[0]
if(!first)return
if(!byFirst.has(first))byFirst.set(first,[])
byFirst.get(first).push({id:item.id,form,lower,exact:form.length<=EXACT_CASE_LENGTH})
})
})
byFirst.forEach((list)=>list.sort((left,right)=>right.lower.length-left.lower.length))
return {byFirst,entries}
}
function scan(text,index,seen,room){
const found=[]
if(typeof text!=="string"||!index||room<=0)return found
const words=/[A-Za-z0-9]+/g
let match
while(found.length<room&&(match=words.exec(text))){
const start=match.index
if(start>0&&(text[start-1]==="_"||text[start-1]==="{"))continue
const candidates=index.byFirst.get(match[0].toLowerCase())
if(!candidates)continue
for(const candidate of candidates){
if(seen.has(candidate.id))continue
const end=start+candidate.lower.length
if(end>text.length)continue
const slice=text.slice(start,end)
if(candidate.exact?slice!==candidate.form:slice.toLowerCase()!==candidate.lower)continue
if(end<text.length&&WORD_CHARACTER.test(text[end]))continue
seen.add(candidate.id)
found.push({start,end,id:candidate.id})
words.lastIndex=end
break
}
}
return found
}
function pieces(text,marks){
const out=[]
let position=0
marks.forEach((mark)=>{
if(mark.start>position)out.push({text:text.slice(position,mark.start)})
out.push({text:text.slice(mark.start,mark.end),id:mark.id})
position=mark.end
})
if(position<text.length)out.push({text:text.slice(position)})
return out
}
function plan(texts,index,limit){
const seen=new Set(),out=[]
let room=Math.max(0,Number(limit)||0)
for(let position=0;position<texts.length&&room>0;position++){
const marks=scan(texts[position],index,seen,room)
if(marks.length){out.push({node:position,marks});room-=marks.length}
}
return out
}
return {forms,buildIndex,scan,pieces,plan,MAX:NOTES_GLOSSARY_MAX}
})()
const notesGlossaryState={loading:null,index:null,runs:new WeakMap(),wired:new WeakSet(),shown:null,scrollWired:false}
function notesGlossaryEnabled(){if(typeof LoyaPrefs!=="undefined")return LoyaPrefs.get(NOTES_GLOSSARY_KEY,true)!==false;try{return localStorage.getItem(NOTES_GLOSSARY_KEY)!=="off"}catch(error){return true}}
function notesGlossaryLoad(){
if(notesGlossaryState.loading)return notesGlossaryState.loading
if(typeof bridgeCall!=="function")return Promise.resolve(null)
notesGlossaryState.loading=bridgeCall("knowledge.pack",[{pack:"glossary",offset:0,limit:NOTES_GLOSSARY_PACK_LIMIT}]).then((reply)=>{
notesGlossaryState.index=NotesGlossaryCore.buildIndex(reply&&reply.items)
return notesGlossaryState.index
}).catch(()=>{notesGlossaryState.loading=null;return null})
return notesGlossaryState.loading
}
function notesGlossaryTip(){
let tip=document.getElementById(NOTES_GLOSSARY_TIP_ID)
if(tip)return tip
tip=document.createElement("div")
tip.id=NOTES_GLOSSARY_TIP_ID
tip.className="notes-glossary-tip"
tip.setAttribute("role","tooltip")
tip.innerHTML='<strong class="notes-glossary-tip-term"></strong><span class="notes-glossary-tip-text"></span><span class="notes-glossary-tip-source">Glossary, Intel hub</span>'
document.body.appendChild(tip)
return tip
}
function notesGlossaryHide(){
const tip=document.getElementById(NOTES_GLOSSARY_TIP_ID)
if(tip)tip.classList.remove("is-open")
if(notesGlossaryState.shown)notesGlossaryState.shown.removeAttribute("aria-describedby")
notesGlossaryState.shown=null
}
function notesGlossaryShow(term){
const entry=notesGlossaryState.index&&notesGlossaryState.index.entries.get(term.dataset.glossary)
const box=term.getBoundingClientRect()
if(!entry||(!box.width&&!box.height)){notesGlossaryHide();return}
if(notesGlossaryState.shown&&notesGlossaryState.shown!==term)notesGlossaryState.shown.removeAttribute("aria-describedby")
const tip=notesGlossaryTip()
tip.querySelector(".notes-glossary-tip-term").textContent=entry.term
tip.querySelector(".notes-glossary-tip-text").textContent=entry.definition
tip.classList.add("is-open")
notesGlossaryPlace(tip,term)
term.setAttribute("aria-describedby",NOTES_GLOSSARY_TIP_ID)
notesGlossaryState.shown=term
}
function notesGlossaryPlace(tip,term){
const rect=term.getBoundingClientRect(),height=tip.offsetHeight,width=tip.offsetWidth
let top=rect.bottom+6
if(top+height>window.innerHeight-8&&rect.top-height-6>8)top=rect.top-height-6
tip.style.top=Math.round(Math.max(8,Math.min(top,window.innerHeight-height-8)))+"px"
tip.style.left=Math.round(Math.max(8,Math.min(rect.left,window.innerWidth-width-8)))+"px"
}
function notesGlossaryFollow(){
const term=notesGlossaryState.shown,tip=document.getElementById(NOTES_GLOSSARY_TIP_ID)
if(!term||!tip)return
const rect=term.getBoundingClientRect()
if(!document.contains(term)||(!rect.width&&!rect.height)||rect.bottom<0||rect.top>window.innerHeight||rect.right<0||rect.left>window.innerWidth){notesGlossaryHide();return}
notesGlossaryPlace(tip,term)
}
function notesGlossaryTermOf(event){return event.target&&event.target.closest?event.target.closest(".notes-glossary-term"):null}
function notesGlossaryWire(root){
if(notesGlossaryState.wired.has(root))return
notesGlossaryState.wired.add(root)
root.addEventListener("mouseover",(event)=>{const term=notesGlossaryTermOf(event);if(term&&term!==notesGlossaryState.shown)notesGlossaryShow(term)})
root.addEventListener("mouseout",(event)=>{const term=notesGlossaryTermOf(event);if(term&&!term.contains(event.relatedTarget)&&document.activeElement!==term)notesGlossaryHide()})
root.addEventListener("focusin",(event)=>{const term=notesGlossaryTermOf(event);if(term)notesGlossaryShow(term)})
root.addEventListener("focusout",(event)=>{if(notesGlossaryTermOf(event))notesGlossaryHide()})
root.addEventListener("keydown",(event)=>{if(event.key==="Escape"&&notesGlossaryState.shown){event.stopPropagation();notesGlossaryHide()}})
if(notesGlossaryState.scrollWired)return
notesGlossaryState.scrollWired=true
window.addEventListener("scroll",notesGlossaryFollow,true)
window.addEventListener("resize",notesGlossaryFollow)
document.addEventListener("mousedown",notesGlossaryHide,true)
document.addEventListener("keydown",(event)=>{if(notesGlossaryState.shown&&["Escape","Tab","Shift","Control","Alt","Meta"].indexOf(event.key)<0)notesGlossaryHide()},true)
}
function notesGlossaryClear(root){
if(!root)return
notesGlossaryHide()
root.querySelectorAll(".notes-glossary-term").forEach((term)=>{
const parent=term.parentNode
while(term.firstChild)parent.insertBefore(term.firstChild,term)
parent.removeChild(term)
parent.normalize()
})
}
function notesGlossaryApply(root,index){
if(root.querySelector(".notes-glossary-term"))return 0
const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,null)
const nodes=[]
let node
while((node=walker.nextNode())){
if(!node.nodeValue||!node.nodeValue.trim())continue
const parent=node.parentElement
if(!parent||parent.closest(NOTES_GLOSSARY_SKIP))continue
nodes.push(node)
}
let count=0
NotesGlossaryCore.plan(nodes.map((entry)=>entry.nodeValue),index,NOTES_GLOSSARY_MAX).forEach((found)=>{
const target=nodes[found.node]
const fragment=document.createDocumentFragment()
NotesGlossaryCore.pieces(target.nodeValue,found.marks).forEach((piece)=>{
if(!piece.id){fragment.appendChild(document.createTextNode(piece.text));return}
const term=document.createElement("span")
term.className="notes-glossary-term"
term.tabIndex=0
term.dataset.glossary=piece.id
term.textContent=piece.text
fragment.appendChild(term)
count+=1
})
target.parentNode.replaceChild(fragment,target)
})
if(count)notesGlossaryWire(root)
return count
}
function notesGlossaryMark(root){
if(!root||typeof document==="undefined")return Promise.resolve(0)
notesGlossaryHide()
const run=(notesGlossaryState.runs.get(root)||0)+1
notesGlossaryState.runs.set(root,run)
if(!notesGlossaryEnabled())return Promise.resolve(0)
return notesGlossaryLoad().then((index)=>{
if(!index||notesGlossaryState.runs.get(root)!==run||!notesGlossaryEnabled()||!document.contains(root))return 0
return notesGlossaryApply(root,index)
})
}
function notesGlossarySetEnabled(enabled){
if(typeof LoyaPrefs!=="undefined")LoyaPrefs.set(NOTES_GLOSSARY_KEY,!!enabled)
else try{if(enabled)localStorage.removeItem(NOTES_GLOSSARY_KEY);else localStorage.setItem(NOTES_GLOSSARY_KEY,"off")}catch(error){return false}
const viewer=document.getElementById("notesViewerBody")
if(!viewer)return true
if(enabled)notesGlossaryMark(viewer)
else notesGlossaryClear(viewer)
return true
}
function notesGlossarySettingsRow(){
const anchor=document.getElementById("setNoteSuggestTags")
if(!anchor||document.getElementById("setNoteGlossaryTips"))return
const before=anchor.closest(".set-row")
if(!before||!before.parentNode)return
const row=document.createElement("div")
row.className="set-row"
row.innerHTML='<label class="set-check" title="Security terms from the Intel hub glossary get a dotted underline in the note reader. Hover or focus one to read its definition. Never shown while you edit."><input type="checkbox" id="setNoteGlossaryTips"><span>Glossary tooltips in the note reader</span></label>'
const box=row.querySelector("input")
box.checked=notesGlossaryEnabled()
box.addEventListener("change",()=>{if(!notesGlossarySetEnabled(box.checked))box.checked=!box.checked})
before.parentNode.insertBefore(row,before.nextSibling)
}
function notesGlossaryWatchSettings(){
const page=document.querySelector('.page[data-page="settings"]')
if(!page||typeof MutationObserver==="undefined")return
notesGlossarySettingsRow()
new MutationObserver(notesGlossarySettingsRow).observe(page,{childList:true,subtree:true})
}
if(typeof document!=="undefined"){
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",notesGlossaryWatchSettings)
else notesGlossaryWatchSettings()
}
if(typeof module!=="undefined"&&module.exports)module.exports=Object.assign({},NotesGlossaryCore,{NOTES_GLOSSARY_SKIP,NOTES_GLOSSARY_KEY})
