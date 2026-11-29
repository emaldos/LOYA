const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const pro=read("UI","js","pages","notes_pro.js"),notes=read("UI","js","pages","notes.js"),editor=read("UI","js","pages","notes_editor.js"),css=read("UI","css","pages","notes.css")
const Core=require(path.join(ROOT,"UI","js","pages","notes_pro_core.js"))
const Ed=require(path.join(ROOT,"UI","js","pages","notes_editor_core.js"))
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+(typeof detail==="string"?detail:JSON.stringify(detail))))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
const escapeText=(text)=>text.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
const decode=(text)=>text.replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&amp;/g,"&")
class Base{
constructor(){this.parentNode=null}
get index(){return this.parentNode.childNodes.indexOf(this)}
get nextSibling(){return this.parentNode?this.parentNode.childNodes[this.index+1]||null:null}
get parentElement(){return this.parentNode}
remove(){if(this.parentNode){this.parentNode.childNodes.splice(this.index,1);this.parentNode=null}}
replaceWith(node){const parent=this.parentNode,at=this.index;node.remove();parent.childNodes.splice(at,1,node);node.parentNode=parent;this.parentNode=null}
compareDocumentPosition(other){const list=order(rootOf(this));return list.indexOf(other)>list.indexOf(this)?4:2}
}
class Text extends Base{
constructor(text){super();this.nodeType=3;this.textContent=text}
contains(node){return node===this}
get html(){return escapeText(this.textContent)}
}
class Element extends Base{
constructor(tag){super();this.nodeType=1;this.tagName=tag.toUpperCase();this.childNodes=[];this.attrs={}}
getAttribute(name){return name in this.attrs?this.attrs[name]:null}
setAttribute(name,value){this.attrs[name]=String(value)}
hasAttribute(name){return name in this.attrs}
removeAttribute(name){delete this.attrs[name]}
get className(){return this.attrs.class||""}
set className(value){this.attrs.class=value}
get classes(){return this.className.split(/\s+/).filter(Boolean)}
get classList(){return {contains:(c)=>this.classes.includes(c),add:(c)=>{if(!this.classes.includes(c))this.className=this.classes.concat([c]).join(" ")},remove:(c)=>{if("class" in this.attrs)this.className=this.classes.filter((x)=>x!==c).join(" ")}}}
get id(){return this.attrs.id||""}
get dataset(){const el=this;return new Proxy({},{get:(_,k)=>el.attrs["data-"+k],set:(_,k,v)=>{el.attrs["data-"+k]=String(v);return true},deleteProperty:(_,k)=>{delete el.attrs["data-"+k];return true}})}
get nextElementSibling(){let n=this.nextSibling;while(n&&n.nodeType!==1)n=n.nextSibling;return n}
get firstChild(){return this.childNodes[0]||null}
get textContent(){return this.childNodes.map((c)=>c.textContent).join("")}
appendChild(node){return this.insertBefore(node,null)}
insertBefore(node,ref){node.remove();const at=ref?this.childNodes.indexOf(ref):this.childNodes.length;this.childNodes.splice(at,0,node);node.parentNode=this;return node}
contains(node){for(let n=node;n;n=n.parentNode)if(n===this)return true;return false}
normalize(){for(let i=this.childNodes.length-2;i>=0;i--){const a=this.childNodes[i],b=this.childNodes[i+1];if(a.nodeType===3&&b.nodeType===3){a.textContent+=b.textContent;b.remove()}}}
matches(selector){return selector.split(",").some((one)=>{const m=/^([a-z0-9]*)((?:[.#][\w-]+)*)(?:\[([\w-]+)\])?$/i.exec(one.trim());if(!m)throw new Error("selector "+one);const [,tag,marks,attr]=m;return (!tag||tag.toUpperCase()===this.tagName)&&(marks.match(/[.#][\w-]+/g)||[]).every((x)=>x[0]==="."?this.classes.includes(x.slice(1)):this.attrs.id===x.slice(1))&&(!attr||attr in this.attrs)})}
closest(selector){for(let n=this;n&&n.nodeType===1;n=n.parentNode)if(n.matches(selector))return n;return null}
querySelectorAll(selector){return order(this).filter((n)=>n!==this&&n.nodeType===1&&n.matches(selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
get offsetWidth(){return 400}
getBoundingClientRect(){return this.box||{left:0,right:400,top:0,bottom:24,width:400,height:24}}
get innerHTML(){return this.childNodes.map((c)=>c.html).join("")}
set innerHTML(html){this.childNodes.forEach((c)=>{c.parentNode=null});this.childNodes=[];parse(html,this)}
get html(){const attrs=Object.keys(this.attrs).map((k)=>` ${k}="${this.attrs[k]}"`).join("");return this.tagName==="BR"?`<br${attrs}>`:`<${this.tagName.toLowerCase()}${attrs}>${this.innerHTML}</${this.tagName.toLowerCase()}>`}
}
function rootOf(node){while(node.parentNode)node=node.parentNode;return node}
function order(root){const out=[];const walk=(n)=>{out.push(n);(n.childNodes||[]).forEach(walk)};walk(root);return out}
function parse(html,into){
let at=into
html.replace(/<(\/?)([a-z0-9]+)([^>]*)>|([^<]+)/gi,(all,close,tag,attrs,text)=>{
if(text!==undefined){at.appendChild(new Text(decode(text)));return ""}
if(close){at=at.parentNode;return ""}
const el=new Element(tag)
attrs.replace(/([\w-]+)(?:="([^"]*)")?/g,(m,name,value)=>{el.attrs[name]=value||"";return ""})
at.appendChild(el)
if(el.tagName!=="BR")at=el
return ""
})
}
const bridge=[]
let selection=null
const documentStub={createElement:(tag)=>{const el=new Element(tag);if(tag==="template")el.content=new Element("fragment");return tag==="template"?{content:el.content,set innerHTML(v){el.content.innerHTML=v},get innerHTML(){return el.content.innerHTML}}:el},createRange:()=>({selectNodeContents(h){this.h=h},getClientRects(){return this.h.lines||[]}})}
const start=pro.indexOf("function notesProHeadingLevel(")
const end=pro.indexOf("function notesProOutlineOpen(")
const hasFoldCode=pro.indexOf("function notesProFoldNodes(")>0
const undoPart=notes.slice(notes.indexOf("function notesMarkDirty("),notes.indexOf("let notesUndoState="))+notes.slice(notes.indexOf("function notesUndoPushSnapshot("),notes.indexOf("function notesUndoScheduleSnapshot("))+notes.slice(notes.indexOf("function notesUndoReset("),notes.indexOf("function notesUndoUndo("))
const env=new Function("document","window","getComputedStyle","bridgeCall","showToast","Node","log",`
let notesState={selectedId:7,selectedNote:{id:7,fold_rev:"rev7"},editId:3,editRun:1,foldRev:"rev3",dirty:false,draft:null,savedRange:null,saveRun:null}
let notesProState={foldPress:null,foldSave:null}
let notesUndoState={stack:[],pointer:0,debounceTimer:null,applying:false}
const NOTES_UNDO_MAX=50
let body=null
let notesHost={native:true}
function notesEditorBody(){return body}
function notesProEl(n){return n?(n.nodeType===1?n:n.parentElement):null}
function notesHostTouch(){log.push("touch")}
function notesScheduleDraftSave(){log.push("draft")}
function notesBuildDraftPayload(){return {html:body.innerHTML}}
function notesProLayoutHover(){}
function notesProCaretInto(h){log.push("caret:"+h.textContent)}
function notesUndoScheduleSnapshot(){}
function notesUndoCaretOffset(){return 0}
function notesUndoRestoreCaret(){}
function notesProSetHover(){}
function notesProAfterStructureChange(){}
${pro.slice(start,end)}
${hasFoldCode?"":"function notesProFoldSync(){}\nfunction notesProFoldKeys(){return []}\nfunction notesProFoldNodes(){return []}\nfunction notesProFoldFree(h){return h}"}
${undoPart}
return {state:notesState,pro:notesProState,undo:()=>notesUndoState,setBody:(b)=>{body=b;if(b)b.focus=()=>{}},setHost:(h)=>{notesHost=h},apply:notesProApplyCollapse,toggle:notesProToggleCollapse,sync:notesProFoldSync,keys:notesProFoldKeys,free:notesProFoldFree,click:notesProHeadingFoldClick,down:typeof notesProFoldMouseDown==="function"?notesProFoldMouseDown:()=>{},open:typeof notesProFoldOpen==="function"?notesProFoldOpen:()=>0,headFor:typeof notesProFoldHeadFor==="function"?notesProFoldHeadFor:()=>null,flush:typeof notesProFoldFlush==="function"?notesProFoldFlush:()=>Promise.resolve(),reset:notesUndoReset,push:notesUndoPushSnapshot,undoTo:notesUndoApply,dirty:notesMarkDirty}
`)(documentStub,{getSelection:()=>selection?{rangeCount:1,getRangeAt:()=>({startContainer:selection})}:{rangeCount:0}},(h)=>({direction:(h.attrs||{}).dir||"ltr"}),(name,args)=>{bridge.push([name,args]);return Promise.resolve({rev:name==="notes.set_folds"?args[2]:"",same:true,skipped:0})},()=>{},{DOCUMENT_POSITION_FOLLOWING:4},bridge)
function make(html,viewer){
const el=new Element("div")
if(viewer)el.attrs.id="notesViewerBody";else el.className="notes-editor-body"
el.innerHTML=html
selection=null
env.setBody(el)
env.setHost({native:true})
env.state.dirty=false
env.state.draft=null
return el
}
const visible=(root)=>{const out=[];const walk=(n)=>{if(n.nodeType===3){if(n.textContent.trim())out.push(n.textContent.trim());return}if(n.classList.contains("note-sec-hidden"))return;n.childNodes.forEach(walk)};root.childNodes.forEach(walk);return out}
const folded=(root)=>root.querySelectorAll("[data-collapsed]").map((h)=>h.textContent)
const head=(root,text)=>root.querySelectorAll("h1,h2,h3,h4").find((h)=>h.textContent===text)
let b=make('<h1 data-collapsed="1">A</h1><p>one</p><h2>Sub</h2><p>two</p><h1>B</h1><p>three</p>')
env.apply(b)
eq("a folded heading hides up to the next heading of its level",visible(b),["A","B","three"])
env.toggle(head(b,"A"))
eq("opening it shows everything",[visible(b),folded(b)],[["A","one","Sub","two","B","three"],[]])
check("no helper markup stays behind",!/note-sec|note-fold|class/.test(b.innerHTML),b.innerHTML)
b=make('<div style="text-align:center"><h1 data-collapsed="1">Nmap</h1></div><p>intro</p><h2>Using</h2><p>set</p><center><h1>Other</h1><p>in</p></center><p>rest</p>')
env.apply(b)
eq("wrapped (centred) heading: the marker matches what is shown",[visible(b),folded(b)],[["Nmap","Other","in","rest"],["Nmap"]])
b=make('<h2 data-collapsed="1">Head</h2>bare<br><b>bold</b> tail<h2>Next</h2>end')
const bareBefore=b.innerHTML
env.apply(b)
eq("bare text under a folded heading is hidden",visible(b),["Head","Next","end"])
env.toggle(head(b,"Head"))
eq("and comes back unchanged",b.innerHTML,bareBefore.replace(' data-collapsed="1"',""))
b=make('<h2 data-collapsed="1">Alone</h2><h2 data-collapsed="1"><br></h2><p>x</p>')
env.apply(b)
eq("a heading with nothing to fold, or without text, is never marked folded",[b.querySelectorAll("[data-collapsed]").length,visible(b)],[0,["Alone","x"]])
b=make('<h2 data-collapsed="1">Head</h2><p>one</p>')
env.apply(b)
b.insertBefore(Object.assign(new Element("p")),b.childNodes[1]).appendChild(new Text("typed"))
env.dirty()
eq("text that lands under a folded heading opens it",[visible(b),folded(b)],[["Head","typed","one"],[]])
b=make('<p>top</p><h2 data-collapsed="1">Head</h2><p>one</p>')
env.apply(b)
head(b,"Head").remove()
env.dirty()
eq("nothing stays hidden when its heading is removed",visible(b),["top","one"])
b=make('<h2 data-collapsed="1">Head</h2><p>one</p>')
env.apply(b)
selection=b.querySelector("p").firstChild
env.dirty()
eq("a section never hides the caret while the note is edited",folded(b),[])
b=make('<h1 data-collapsed="1">A</h1><p>one</p><h1>B</h1><p>two</p>')
env.reset(b.innerHTML)
env.apply(b)
b.querySelectorAll("p")[1].firstChild.textContent="two edited"
env.push()
env.undoTo(0)
eq("undo to the first step: the marker matches what is shown",[visible(b),folded(b)],[["A","B","two"],["A"]])
b=make("<h1>A</h1><p>one</p><h1>B</h1><p>two</p>")
env.reset(b.innerHTML)
env.toggle(head(b,"A"))
b.querySelectorAll("p")[1].firstChild.textContent="x"
env.push()
env.toggle(head(b,"A"))
eq("a fold is not an undo step",env.undo().stack.length,2)
env.undoTo(0)
env.undoTo(1)
eq("undo and redo never fold a heading the user opened",folded(b),[])
eq("undo steps carry no fold state",env.undo().stack.some((s)=>/data-collapsed|note-sec-hidden/.test(s.html)),false)
bridge.length=0
b=make("<h1>A</h1><p>one</p><h2>S</h2><p>x</p><h2>S</h2><p>y</p>")
env.toggle(b.querySelectorAll("h2")[1])
eq("keys name the heading by level, text and position",env.keys(b),[[2,"S",1]])
check("an opened or folded heading does not make the note dirty",!bridge.includes("touch"),bridge)
const marker=(h,x,y)=>({target:h,clientX:x,clientY:y,button:0,preventDefault(){}})
const press=(h,x,y)=>{env.down(marker(h,x,y));return env.click(marker(h,x,y))}
b=make('<h1 style="text-align: center;">Centred</h1><p>one</p>')
let h=b.querySelector("h1")
h.box={left:0,right:400,top:0,bottom:24,width:400,height:24}
h.lines=[{left:150,right:250,top:2,bottom:22,width:100,height:20}]
press(h,142,12)
eq("centred heading: the marker next to the text folds it",folded(b),["Centred"])
press(h,142,12)
eq("centred heading: and opens it again",folded(b),[])
press(h,6,12)
eq("centred heading: the far left edge does nothing",folded(b),[])
press(h,156,12)
eq("a click on the text does nothing",folded(b),[])
env.down(marker(h,245,12));env.click(marker(h,142,12))
eq("a selection dragged to the start of the heading does not fold it",folded(b),[])
h.lines=[{left:16,right:390,top:2,bottom:22,width:374,height:20},{left:0,right:90,top:26,bottom:46,width:90,height:20}]
press(h,3,36)
eq("the first letters of a wrapped line do not fold",folded(b),[])
h.box={left:0,right:600,top:0,bottom:36,width:600,height:36}
h.lines=[{left:24,right:390,top:2,bottom:32,width:366,height:30}]
press(h,1,12)
eq("the hit area grows with the zoom",folded(b),["Centred"])
b=make('<h2>One</h2><p>a</p><h3>Two</h3><p>b</p>')
eq("the fold command finds the heading of the caret",[env.headFor(b,b.querySelectorAll("p")[1].firstChild),env.headFor(b,b.querySelector("h2").firstChild)].map((x)=>x&&x.textContent),["Two","One"])
b=make('<h1 data-collapsed="1">A</h1><p>x</p><h2>Sub</h2><h1 data-collapsed="1">B</h1><p>y</p>')
env.apply(b)
env.open(b,head(b,"Sub"))
eq("a jump from the outline opens only the section that hides the heading",folded(b),["B"])
env.open(b)
eq("open all sections",folded(b),[])
eq("templates and undo steps are stored open",env.free('<h1 data-collapsed="1">A</h1><p class="note-sec-hidden">x</p>'),"<h1>A</h1><p>x</p>")
eq("pasted headings carry no fold state",Core.sanAttr("H1","data-collapsed","1","paste"),null)
eq("a saved note keeps its fold state",Core.sanAttr("H1","data-collapsed","1","render"),"1")
env.flush().then(()=>{
bridge.length=0
b=make('<h1 data-collapsed="1">A</h1><p>one</p>',true)
env.apply(b)
env.toggle(head(b,"A"))
return env.flush()
}).then(()=>{
eq("viewer: opening a section is stored with the note",bridge.filter((x)=>Array.isArray(x)),[["notes.set_folds",[7,[],"rev7",[[1,"A"]],true]]])
bridge.length=0
b=make("<h1>A</h1><p>one</p>")
env.toggle(head(b,"A"))
return env.flush()
}).then(()=>{
eq("editor: a fold is stored at once, without Save",bridge.filter((x)=>Array.isArray(x)),[["notes.set_folds",[3,[[1,"A",0]],"rev3",[[1,"A"]],true]]])
bridge.length=0
b=make("<h3>A</h3><p>one</p>")
env.setHost({id:"report"})
env.toggle(head(b,"A"))
return env.flush()
}).then(()=>{
eq("report field: a fold goes to the report, never to a note",bridge,["touch"])
const c=Ed.get("view.fold")
check("the fold command has a shortcut and works on the heading at the caret",!!c&&c.shortcut==="Ctrl+Alt+F"&&Ed.enabledFor("view.fold",{heading:true})&&!Ed.enabledFor("view.fold",{}))
check("open all sections is in the menus",!!Ed.get("view.unfold")&&Ed.menuIds(Ed.menuModel({})).includes("view.unfold"))
check("the outline no longer opens sections behind the user's back",!/querySelectorAll\("\[data-collapsed\]"\)\.forEach\(\(x\)=>delete/.test(pro)&&/notesProFoldOpen\(notesEditorBody\(\),h\)/.test(pro))
check("the viewer draws real buttons with their state",/notesProFoldButtons\(root\)\nnotesProApplyCollapse\(root\)/.test(pro)&&/aria-expanded/.test(pro)&&/\.note-fold-btn:focus-visible\{/.test(css))
check("buttons and helper spans are removed before saving",/querySelectorAll\("\.note-fold-btn"\)\.forEach\(\(el\)=>el\.remove\(\)\)\nnotesProFoldUnhide\(clone\)/.test(pro))
check("new notes from a template start open",/notesResetEditor\(null,"","","","",notesProFoldFree\(data\.content_html\),cmdCards\)/.test(notes)&&/const content=notesProFoldFree\(notesSerializeContent\(\)\)\nconst cmds=notesCollectCmds\(\)\nbridgeCall\("notes\.save_template"/.test(notes))
check("opening a note waits for a fold that is still being stored",(notes.match(/notesProFoldSettled\(\)\.then\(\(\)=>bridgeCall\("notes\.(get|edit_content)"/g)||[]).length===2)
check("duplicating a block does not copy its fold state",/\[clone\]\.concat\(Array\.from\(clone\.querySelectorAll\("\[data-collapsed\]"\)\)\)/.test(editor))
console.log("notes folds: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}).catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));process.exit(1)})
