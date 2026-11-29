// Escapes quotes too: the result is also placed inside HTML attributes (title, data-*, value). The old textContent/innerHTML
// trick left " unescaped, so a saved name like  " onmouseover="...  injected a handler with full bridge access.
function snipEscapeHtml(s){
return String(s===undefined||s===null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function snipIterPlaceholders(text){
const t=String(text||"")
const out=[]
const keyRe=/^[A-Za-z_][A-Za-z0-9_ ]*$/
let i=0
const n=t.length
while(i<n){
if(t[i]!=="{"){i++;continue}
const start=i
let j=i+1,bad=false
while(j<n&&t[j]!=="}"){
if(t[j]==="{"||t[j]==="\r"||t[j]==="\n")bad=true
j++
}
if(j>=n)break
// ${VAR} is a shell variable, not a target placeholder.
if(!bad&&!(start>0&&t[start-1]==="$")){
const raw=t.slice(start+1,j).trim()
if(raw&&keyRe.test(raw))out.push([start,j+1,raw])
}
i=j+1
}
return out
}
function snipResolveCommand(cmd,liveMap){
return cmdsApplyLiveMap(String(cmd||"").trim(),liveMap)
}
function snipFavKey(n){
if(!n)return ""
const src=n.src||""
if(n.id!==undefined&&n.id!==null)return src+":"+n.id
if(n.command)return n.command.trim().toLowerCase()
if(n.title)return n.title.trim().toLowerCase()
return ""
}
function snipSortKey(n){
return [(n.title||"").toLowerCase(),(n.category||"").toLowerCase(),(n.sub||"").toLowerCase(),(n.command||"").toLowerCase()]
}
function snipCompareKeys(a,b){
for(let i=0;i<a.length;i++){
if(a[i]<b[i])return -1
if(a[i]>b[i])return 1
}
return 0
}
function snipSortRows(rows,mode,isFavorite){
const list=rows.slice()
if(mode==="Z -> A")return list.sort((a,b)=>-snipCompareKeys(snipSortKey(a),snipSortKey(b)))
if(mode==="Newest")return list.sort((a,b)=>(parseInt(b.id,10)||0)-(parseInt(a.id,10)||0))
if(mode==="Fav First")return list.sort((a,b)=>{
const fa=isFavorite(a)?0:1,fb=isFavorite(b)?0:1
if(fa!==fb)return fa-fb
return snipCompareKeys(snipSortKey(a),snipSortKey(b))
})
return list.sort((a,b)=>snipCompareKeys(snipSortKey(a),snipSortKey(b)))
}
function snipClosePopover(){
const p=document.getElementById("snipNotePopover")
if(p)p.remove()
}
function snipOpenNotePopover(notes,anchorX,anchorY){
snipClosePopover()
const pop=document.createElement("div")
pop.id="snipNotePopover"
pop.className="snip-note-popover glass-panel"
pop.style.top=Math.round(Math.min(anchorY,window.innerHeight-220))+"px"
pop.style.left=Math.round(Math.min(anchorX,window.innerWidth-296))+"px"
pop.innerHTML=`<div class="snip-note-popover-title">This command is used in ${notes.length} notes</div><div class="snip-note-popover-list" id="snipNoteList"></div>`
document.body.appendChild(pop)
const list=pop.querySelector("#snipNoteList")
notes.forEach((n)=>{
const btn=document.createElement("button")
btn.className="snip-note-popover-item"
btn.textContent=(n.note_name||"Untitled")+(n.group_name?"  |  "+n.group_name:"")
btn.addEventListener("click",()=>{
snipClosePopover()
goToPage("notes").then(()=>notesOpen(n.note_id))
})
list.appendChild(btn)
})
setTimeout(()=>document.addEventListener("mousedown",snipPopoverOutsideClick,true),0)
}
function snipPopoverOutsideClick(e){
const p=document.getElementById("snipNotePopover")
if(p&&!p.contains(e.target)){p.remove();document.removeEventListener("mousedown",snipPopoverOutsideClick,true)}
}
function snipShowInNote(n,x,y){
bridgeCall("search.related_notes",[n]).then((all)=>{
const notes=(all||[]).filter((r)=>r&&r.note_id!=null)
if(!notes.length){showToast("Related note not found.","error");return}
if(notes.length===1){goToPage("notes").then(()=>notesOpen(notes[0].note_id));return}
snipOpenNotePopover(notes,x,y)
}).catch((err)=>console.error("related_notes failed",err))
}
function snipLiveSig(res){
return ((res&&res.name)||"")+"\u0000"+JSON.stringify((res&&res.map)||{})
}
