const LoyaCommandText=(function(){
const elements=()=>typeof LoyaElements!=="undefined"?LoyaElements:require("./elements.js")
const SECRET=/pass|pwd|secret|token|hash|ntlm|key|cred|cookie|session|private|otp|pin|bearer/i
const MASK="••••••"
const asText=(value)=>value===undefined||value===null?"":String(value)
const isSecret=(key)=>SECRET.test(String(key||""))
const TEXT="~"
const written=(mark)=>mark==="="?"=":"!"
function isPair(text,at,mark){
const close=text.indexOf("}",at)
if(close<0||close-at>80)return false
const before=at>0?text[at-1]:""
const span=elements().tokens(before+text.slice(at,at+1)+"!"+text.slice(at+1,close+1)).find((item)=>item.start===before.length)
return !!span&&span.kind===(mark===TEXT?"literal":"ignored")&&span.end===before.length+close-at+2
}
function split(stored){
const source=asText(stored),marks=[]
let text="",last=0
elements().tokens(source).forEach((span)=>{
if(span.kind==="element")return
text+=source.slice(last,span.start+1)
marks.push({at:text.length-1,mark:span.kind==="ignored"?"!":span.kind==="forced"?"=":TEXT})
last=span.start+2
})
return {text:text+source.slice(last),marks}
}
function valid(text,marks){return (marks||[]).filter((item)=>isPair(text,item.at,item.mark)).sort((a,b)=>a.at-b.at)}
function put(text,used){
let out="",last=0
used.forEach((item)=>{out+=text.slice(last,item.at+1)+written(item.mark);last=item.at+1})
return out+text.slice(last)
}
function whole(text,marks){
const used=valid(text,marks),stored=put(text,used),tokens=elements().tokens(stored)
const all=[]
let next=0,typed=false
tokens.forEach((span)=>{
if(span.kind==="element")return
while(next<used.length&&used[next].at+next<span.start)next++
if(next<used.length&&used[next].at+next===span.start)return
all.push({at:span.start-next,mark:TEXT})
typed=true
})
if(!typed)return {used,stored,tokens}
const merged=used.concat(all).sort((one,other)=>one.at-other.at),full=put(text,merged)
return {used:merged,stored:full,tokens:elements().tokens(full)}
}
function join(text,marks){return whole(text,marks).stored}
function toStored(text,marks,position){return position+whole(text,marks).used.filter((item)=>item.at<position).length}
function shownTokens(text,marks){
const found=whole(text,marks),used=found.used
let next=0
return found.tokens.map((span)=>{
while(next<used.length&&used[next].at+next<span.start)next++
const own=span.kind==="element"?0:1
return {start:span.start-next,end:span.end-next-own,key:span.key,kind:span.kind}
})
}
function spans(text,marks){return shownTokens(text,marks).filter((span)=>span.kind!=="literal")}
function explain(text,marks){
const found=whole(text,marks),used=found.used
let next=0
return elements().explain(found.stored).map((item)=>{
while(next<used.length&&used[next].at+next<item.start)next++
const inside=used.filter((mark,index)=>mark.at+index>=item.start&&mark.at+index<item.end).length
return Object.assign({},item,{start:item.start-next,end:item.end-next-inside})
})
}
function plainReason(list,start){
const item=list.find((entry)=>entry.start===start&&entry.kind==="plain")
return item&&item.reason?item.reason:""
}
function replaced(before,after,range){
if(!range||!Number.isInteger(range.start)||!Number.isInteger(range.end)||range.start>range.end||range.end>before.length)return null
const tail=before.length-range.end,from=after.length-tail
if(from<range.start||after.slice(0,range.start)!==before.slice(0,range.start)||after.slice(from)!==before.slice(range.end))return null
return {start:range.start,end:range.end,inserted:after.slice(range.start,from)}
}
function change(before,after,caret){
const shared=Math.min(before.length,after.length)
let head=0,tail=-1
if(Number.isInteger(caret)&&caret>=0&&caret<=after.length){
const wanted=after.length-caret
if(wanted<=before.length&&before.slice(before.length-wanted)===after.slice(caret))tail=Math.min(wanted,shared)
}
if(tail>=0)while(head<shared-tail&&before[head]===after[head])head++
else{
while(head<shared&&before[head]===after[head])head++
tail=0
while(tail<shared-head&&before[before.length-1-tail]===after[after.length-1-tail])tail++
}
return {start:head,end:before.length-tail,inserted:after.slice(head,after.length-tail)}
}
function track(before,after,marks,caret,range){
const edit=replaced(before,after,range)||change(before,after,caret)
const delta=after.length-before.length
const kept=[]
marks.forEach((item)=>{
if(item.at<edit.start)kept.push({at:item.at,mark:item.mark})
else if(item.at>=edit.end)kept.push({at:item.at+delta,mark:item.mark})
})
return {marks:kept,edit}
}
function mapPosition(before,after,position){
let i=0,j=0
while(i<position&&i<before.length){
if(j<after.length&&before[i]===after[j])j++
i++
}
return j
}
function pairAt(list,offset){
const around=list.filter((item)=>item.number>0&&item.start<=offset&&offset<=item.end)
return around.length?{start:around[around.length-1].start,end:around[around.length-1].end}:null
}
function keys(text,marks){
const out=[]
spans(text,marks).forEach((span)=>{if(span.kind!=="ignored"&&!out.includes(span.key))out.push(span.key)})
return out
}
function lookup(map){
const values=map||{}
return (key)=>{
const name=String(key).toLowerCase()
return Object.prototype.hasOwnProperty.call(values,name)?values[name]:undefined
}
}
function preview(stored,map){
const find=lookup(map)
return elements().fill(stored,(key)=>{const value=find(key);return value!==undefined&&value!==null&&value!==""&&isSecret(key)?MASK:value}).replace(/\s*\r?\n\s*/g," ⏎ ").trim()
}
function filledParts(stored,map){
const source=asText(stored),find=lookup(map),out=[]
let last=0
const put=(text,state)=>{if(text)out.push({text,state})}
elements().tokens(source).forEach((span)=>{
put(source.slice(last,span.start),"")
last=span.end
const asWritten=span.kind==="ignored"||span.kind==="literal"
const value=asWritten?undefined:find(span.key)
const set=value!==undefined&&value!==null&&String(value)!==""
if(asWritten)put("{"+span.key+"}","")
else if(set)put(isSecret(span.key)?MASK:String(value),"value")
else put("{"+span.key+"}","missing")
})
put(source.slice(last),"")
return out
}
function pieces(line,offset,list){
const out=[]
let last=0
list.forEach((span)=>{
const start=span.start-offset,end=span.end-offset
if(start>last)out.push({text:line.slice(last,start)})
out.push({text:line.slice(start,end),kind:span.kind==="ignored"||span.kind==="literal"?span.kind:"element",mark:span.kind==="element"?"":span.kind,start:span.start})
last=end
})
if(last<line.length)out.push({text:line.slice(last)})
return out
}
function lines(text,list){
const out=[]
let offset=0,next=0
text.split("\n").forEach((line)=>{
const own=[]
while(next<list.length&&list[next].start<=offset+line.length){own.push(list[next]);next++}
out.push({key:line+"\u0000"+own.map((span)=>(span.start-offset)+":"+span.kind).join(","),offset,parts:pieces(line,offset,own)})
offset+=line.length+1
})
return out
}
function storedOf(pre){
if(pre.loyaCommand!==undefined)return pre.loyaCommand
let out=""
pre.childNodes.forEach((node)=>{
const text=node.textContent||""
const has=(name)=>node.nodeType===1&&node.classList.contains(name)
const mark=has("cmd-card-ignored")||has("cmd-card-literal")?"!":has("cmd-card-forced")?"=":""
out+=mark?text.slice(0,1)+mark+text.slice(1):elements().literal(text)
})
return out
}
function paint(pre,stored){
const shown=split(stored)
while(pre.firstChild)pre.removeChild(pre.firstChild)
pieces(shown.text,0,shownTokens(shown.text,shown.marks)).forEach((part)=>{
if(!part.kind){pre.appendChild(document.createTextNode(part.text));return}
const span=document.createElement("span")
span.className=part.kind==="literal"?"cmd-card-literal":"cmd-card-el cmd-card-el-"+part.kind+(part.mark?" cmd-card-"+part.mark:"")
span.title=part.kind==="literal"?"Text: sent as it is shown":part.kind==="element"?"Element: filled with the live target's value":"Ignored: sent as it is written"
span.textContent=part.text
pre.appendChild(span)
})
pre.loyaCommand=asText(stored)
}
function filled(stored){
return bridgeCall("search.live_target").catch(()=>null).then((live)=>elements().fill(stored,lookup(live&&live.map)))
}
return {split,join,valid,spans,shownTokens,explain,plainReason,toStored,change,track,mapPosition,pairAt,keys,lookup,preview,filledParts,lines,paint,storedOf,filled,isSecret,isPair,MASK}
})()
const LoyaCommandEditor=(function(){
const T=LoyaCommandText
const STEPS=200
const LARGE=60000
const clip={text:"",marks:[],raw:""}
function rawCopied(stored){
clip.text=""
clip.marks=[]
clip.raw=String(stored===undefined||stored===null?"":stored).replace(/\r\n?/g,"\n")
}
function create(host,options){
const opts=options||{}
const root=document.createElement("div")
root.className="cmded"
root.innerHTML='<div class="cmded-page"><div class="cmded-layer" aria-hidden="true"></div><textarea class="cmded-input" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" wrap="soft"></textarea></div>'
const layer=root.querySelector(".cmded-layer"),input=root.querySelector(".cmded-input")
input.placeholder=opts.placeholder||""
if(opts.id)input.id=opts.id
if(opts.label)input.setAttribute("aria-label",opts.label)
host.appendChild(root)
let text="",marks=[],drawn=[],rows=[],list=[],applying=false,pending=0,revealing=0,pressed=null
let explained=null,hover=0,place=0,chosen=null,opened={given:"",stored:""}
const steps=[]
const copyOf=(items)=>items.map((item)=>Object.assign({},item))
function remember(only){
steps.length=place+1
steps.push({text,marks:copyOf(marks),only:!!only,undone:false})
const limit=text.length>LARGE?20:STEPS
while(steps.length>limit)steps.shift()
place=steps.length-1
}
function restore(index){
place=index
marks=copyOf(steps[index].marks)
}
function stepFor(value,back){
if(back){
for(let index=place-1;index>=0;index--)if(steps[index].text===value)return index
return -1
}
for(let index=place+1;index<steps.length;index++){
if(steps[index].text!==value)continue
while(index+1<steps.length&&steps[index+1].only&&!steps[index+1].undone)index++
return index
}
return -1
}
function fillRow(row,line){
line.parts.forEach((part,index)=>{
let cell=row.cells[index]
if(!cell){
const span=document.createElement("span")
span.appendChild(document.createTextNode(""))
row.node.appendChild(span)
cell={span,text:span.firstChild}
row.cells.push(cell)
}
const name=part.kind?"cmded-"+part.kind:""
if(cell.span.className!==name)cell.span.className=name
if(cell.text.nodeValue!==part.text)cell.text.nodeValue=part.text
})
for(let index=line.parts.length;index<row.cells.length;index++){
const cell=row.cells[index]
if(cell.text.nodeValue)cell.text.nodeValue=""
if(cell.span.className)cell.span.className=""
}
row.key=line.key
}
function newRow(before){
const node=document.createElement("div")
node.className="cmded-line"
layer.insertBefore(node,before)
return {node,cells:[],key:""}
}
function tidy(){layer.querySelectorAll(".cmded-gone").forEach((node)=>node.remove())}
function draw(){
pending=0
list=T.spans(text,marks)
explained=null
const next=T.lines(text,list)
let head=0,tail=0
const most=Math.min(rows.length,next.length)
while(head<most&&rows[head].key===next[head].key)head++
while(tail<most-head&&rows[rows.length-1-tail].key===next[next.length-1-tail].key)tail++
const kept=rows.slice(0,head),middle=rows.slice(head,rows.length-tail),after=rows.slice(rows.length-tail)
const before=after.length?after[0].node:null
for(let index=head;index<next.length-tail;index++)kept.push(middle.shift()||newRow(before))
middle.forEach((row)=>{row.node.className="cmded-gone"})
rows=kept.concat(after)
for(let index=head;index<rows.length;index++){const number=String(index+1);if(rows[index].node.dataset.n===number&&index>=next.length-tail)break;rows[index].node.dataset.n=number}
for(let index=head;index<next.length-tail;index++)fillRow(rows[index],next[index])
drawn=next
root.classList.toggle("cmded-many",next.length>99)
root.classList.add("cmded-live")
if(opts.onChange)opts.onChange(api)
}
function redraw(){
if(text.length<=LARGE){draw();return}
if(!pending)pending=requestAnimationFrame(draw)
}
function settle(){if(pending){cancelAnimationFrame(pending);draw()}}
function replaceRange(start,end,value){
input.focus({preventScroll:true})
input.setSelectionRange(start,end)
const before=input.value
applying=true
let done=false
try{done=value===""?document.execCommand("delete",false,null):document.execCommand("insertText",false,value)}catch(error){done=false}
if(!done||input.value===before&&value!==before.slice(start,end))input.setRangeText(value,start,end,"end")
applying=false
}
function sync(event){
const type=event&&event.inputType||""
const history=type==="historyUndo"||type==="historyRedo"
const value=input.value,range=chosen
chosen=null
if(value===text&&!history&&!(range&&range.start<range.end))return
const known=history?stepFor(value,type==="historyUndo"):-1
if(known>=0){
restore(known)
text=value
}else{
const caret=type==="deleteByDrag"?undefined:input.selectionEnd
const tracked=T.track(text,value,marks,caret,history?null:range)
marks=tracked.marks
text=value
if(!history&&clip.marks.length&&tracked.edit.inserted&&tracked.edit.inserted.replace(/\r\n?/g,"\n")===clip.text&&/^insertFrom(Paste|Drop|Yank)$/.test(type))clip.marks.forEach((item)=>marks.push({at:tracked.edit.start+item.at,mark:item.mark}))
marks.sort((a,b)=>a.at-b.at)
remember()
}
redraw()
revealSoon()
}
function setMarks(next,only){
marks=copyOf(next).sort((a,b)=>a.at-b.at)
remember(only)
draw()
}
function apply(stored){
const next=T.split(stored)
const selection=[input.selectionStart,input.selectionEnd,input.selectionDirection]
if(next.text===text){
if(T.join(text,marks)===T.join(next.text,next.marks))return false
setMarks(next.marks,true)
}else{
const edit=T.change(text,next.text)
const from=T.mapPosition(text,next.text,selection[0]),to=T.mapPosition(text,next.text,selection[1])
replaceRange(edit.start,edit.end,edit.inserted)
text=input.value
setMarks(next.marks)
selection[0]=from
selection[1]=to
}
input.focus({preventScroll:true})
input.setSelectionRange(selection[0],selection[1],selection[2])
return true
}
function undo(){
if(!place||!steps[place].only)return false
steps[place].undone=true
restore(place-1)
draw()
return true
}
function redo(){
const next=steps[place+1]
if(!next||!next.only)return false
next.undone=false
restore(place+1)
draw()
return true
}
function insert(start,end,value,caret){
replaceRange(start,end,value)
chosen={start,end}
sync({inputType:"insertText"})
if(Number.isInteger(caret))input.setSelectionRange(caret,caret)
}
function copied(){
const start=input.selectionStart,end=input.selectionEnd
if(start===end)return
clip.raw=""
clip.text=text.slice(start,end)
clip.marks=T.valid(text,marks).filter((item)=>item.at>=start&&item.at<end).map((item)=>({at:item.at-start,mark:item.mark}))
}
function pasteRaw(raw){
const shown=T.split(raw)
const start=input.selectionStart,end=input.selectionEnd
if(raw!==clip.raw||!shown.marks.length){
replaceRange(start,end,raw)
chosen={start,end}
sync({inputType:"insertFromPaste"})
return
}
const old=T.track(text,text.slice(0,start)+shown.text+text.slice(end),marks,start+shown.text.length,{start,end}).marks
replaceRange(start,end,shown.text)
text=input.value
setMarks(old.concat(shown.marks.map((item)=>({at:start+item.at,mark:item.mark}))))
reveal()
}
function paste(event){
if(input.readOnly)return
const data=event.clipboardData
const raw=data?data.getData("text/plain").replace(/\r\n?/g,"\n"):""
if(!raw||raw!==clip.raw)return
event.preventDefault()
pasteRaw(raw)
}
function nodeAt(offset){
let index=0
while(index+1<drawn.length&&drawn[index+1].offset<=offset)index++
const line=rows[index]&&rows[index].node
if(!line)return null
let left=offset-drawn[index].offset
const walker=document.createTreeWalker(line,NodeFilter.SHOW_TEXT,null)
let node,last=null
while((node=walker.nextNode())){
if(!node.nodeValue)continue
last=node
if(left<=node.nodeValue.length)return {node,offset:left}
left-=node.nodeValue.length
}
return last?{node:last,offset:last.nodeValue.length}:{node:line,offset:0}
}
function rects(start,end){
settle()
const from=nodeAt(start),to=nodeAt(end)
if(!from||!to)return []
const range=document.createRange()
try{range.setStart(from.node,from.offset);range.setEnd(to.node,to.offset)}catch(error){return []}
const found=Array.from(range.getClientRects()).filter((rect)=>rect.height>0)
if(found.length)return found
const own=from.node.nodeType===1?from.node:from.node.parentElement
const box=own.getBoundingClientRect()
return [{left:box.left,right:box.left,top:box.top,bottom:box.top+Math.min(box.height,22),width:0,height:Math.min(box.height,22)}]
}
function covers(start,end,x,y){return rects(start,end).some((rect)=>x>=rect.left-1&&x<=rect.right+1&&y>=rect.top-1&&y<=rect.bottom+1)}
function offsetAt(x,y){
settle()
const keep=[input.style.pointerEvents,layer.style.pointerEvents]
input.style.pointerEvents="none"
layer.style.pointerEvents="auto"
let node=null,offset=0
if(document.caretPositionFromPoint){const at=document.caretPositionFromPoint(x,y);if(at){node=at.offsetNode;offset=at.offset}}
else if(document.caretRangeFromPoint){const at=document.caretRangeFromPoint(x,y);if(at){node=at.startContainer;offset=at.startOffset}}
input.style.pointerEvents=keep[0]
layer.style.pointerEvents=keep[1]
if(!node||!layer.contains(node))return -1
const line=(node.nodeType===1?node:node.parentElement).closest(".cmded-line")
if(!line)return -1
const index=rows.findIndex((row)=>row.node===line)
if(index<0)return -1
const range=document.createRange()
range.selectNodeContents(line)
try{range.setEnd(node,offset)}catch(error){return -1}
return drawn[index].offset+range.toString().length
}
function revealSoon(){if(!revealing)revealing=requestAnimationFrame(()=>{revealing=0;reveal()})}
function reveal(){
if(document.activeElement!==input)return
settle()
if(root.scrollHeight<=root.clientHeight+1)return
const at=rects(input.selectionEnd,input.selectionEnd)[0]
if(!at)return
const box=root.getBoundingClientRect()
const scale=root.offsetHeight?box.height/root.offsetHeight:1
if(at.bottom+6>box.bottom)root.scrollTop+=(at.bottom+6-box.bottom)/(scale||1)
else if(at.top-6<box.top)root.scrollTop-=(box.top-at.top+6)/(scale||1)
}
input.addEventListener("beforeinput",(event)=>{if(!applying)chosen=/^insert/.test(event.inputType||"")&&event.inputType!=="insertFromDrop"||input.selectionStart!==input.selectionEnd?{start:input.selectionStart,end:input.selectionEnd}:null})
input.addEventListener("input",(event)=>{if(!applying)sync(event)})
input.addEventListener("compositionend",()=>{if(!applying)sync({inputType:"insertCompositionText"})})
input.addEventListener("copy",copied)
input.addEventListener("cut",copied)
input.addEventListener("dragstart",copied)
input.addEventListener("paste",paste)
input.addEventListener("keydown",(event)=>{
const mod=event.ctrlKey||event.metaKey
const key=(event.key||"").toLowerCase()
if(!mod||event.altKey||input.readOnly)return
if(key==="z"&&!event.shiftKey&&undo())event.preventDefault()
else if((key==="y"||key==="z"&&event.shiftKey)&&redo())event.preventDefault()
},true)
input.addEventListener("keyup",revealSoon)
input.addEventListener("mousemove",(event)=>{
clearTimeout(hover)
const x=event.clientX,y=event.clientY
hover=setTimeout(()=>{
const at=offsetAt(x,y),pair=at<0?null:T.pairAt(api.explained,at)
const shown=pair&&covers(pair.start,pair.end,x,y)?api.reason(pair.start):""
input.title=shown?"Not an element: "+shown:""
},160)
})
input.addEventListener("mouseleave",()=>{clearTimeout(hover);input.title=""})
input.addEventListener("blur",tidy)
input.addEventListener("mousedown",(event)=>{if(event.button===2)pressed={start:input.selectionStart,end:input.selectionEnd,direction:input.selectionDirection}},true)
input.addEventListener("contextmenu",(event)=>{
if(event.shiftKey||!opts.onMenu)return
event.preventDefault()
const before=pressed
pressed=null
const fromKeyboard=event.button!==2
const kept=before&&before.start!==before.end&&(fromKeyboard||covers(before.start,before.end,event.clientX,event.clientY))?before:null
if(kept)input.setSelectionRange(kept.start,kept.end,kept.direction)
menuAt(fromKeyboard?null:[event.clientX,event.clientY],kept)
})
input.addEventListener("keydown",(event)=>{
if(event.key!=="ContextMenu"&&!(event.key==="F10"&&event.shiftKey))return
if(!opts.onMenu||event.ctrlKey||event.altKey)return
event.preventDefault()
pressed=null
menuAt(null,null)
})
function menuAt(point,kept){
settle()
const selection=kept||{start:input.selectionStart,end:input.selectionEnd,direction:input.selectionDirection}
const selected=point&&!kept?false:selection.start!==selection.end
let offset=selection.end
if(point){
offset=offsetAt(point[0],point[1])
}
let span=offset<0?null:list.find((item)=>offset>=item.start&&offset<=item.end)||null
if(span&&point&&!covers(span.start,span.end,point[0],point[1]))span=null
let pair=offset<0?null:span?{start:span.start,end:span.end}:T.pairAt(api.explained,offset)
if(pair&&point&&!covers(pair.start,pair.end,point[0],point[1]))pair=null
const at=point||(()=>{const rect=rects(span?span.start:selection.end,span?span.end:selection.end)[0];return rect?[rect.left,rect.bottom+4]:[40,40]})()
opts.onMenu({x:at[0],y:at[1],span,pair,selection:selected?selection:null,range:selected?{start:selection.start,end:selection.end}:pair,keyboard:!point})
}
const api={
root,input,
get text(){return text},
get marks(){return T.valid(text,marks)},
get spans(){settle();return list},
value(){const now=T.join(text,marks);return now===opened.stored?opened.given:now},
load(stored){
const given=String(stored===undefined||stored===null?"":stored)
const next=T.split(given.replace(/\r\n?/g,"\n"))
input.value=next.text
text=input.value
marks=next.marks
opened={given,stored:T.join(text,marks)}
place=-1
remember()
tidy()
draw()
},
apply,insert,paste:pasteRaw,undo,redo,rects,offsetAt,
get explained(){settle();if(!explained)explained=T.explain(text,marks);return explained},
reason(start){return T.plainReason(api.explained,start)},
stored:(position)=>T.toStored(text,marks,position),
toggle(span){return apply(LoyaElements.toggle(T.join(text,marks),api.stored(span.start)))},
toggleAll(key,kind){
let stored=T.join(text,marks)
for(;;){
const span=LoyaElements.parse(stored).find((item)=>item.key===key&&(item.kind==="ignored")===(kind==="ignored"))
if(!span)break
const next=LoyaElements.toggle(stored,span.start)
if(next===stored)break
stored=next
}
return apply(stored)
},
force(range){return LoyaElements.force(T.join(text,marks),api.stored(range.start),api.stored(range.end))},
go(span){input.focus({preventScroll:true});input.setSelectionRange(span.start,span.end);reveal()},
focus(){input.focus()}
}
api.load(opts.value)
return api
}
return {create,rawCopied}
})()
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaCommandText,LoyaCommandEditor}
