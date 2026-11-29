const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const editor=read("UI","js","pages","notes_editor.js"),pro=read("UI","js","pages","notes_pro.js"),notes=read("UI","js","pages","notes.js"),html=read("UI","pages","notes.html"),css=read("UI","css","pages","notes_editor.css")
const E=require(path.join(ROOT,"UI","js","pages","notes_editor_core.js"))
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
function part(source,from,to){const start=source.indexOf(from),end=source.indexOf(to,start);return start<0||end<0?"":source.slice(start,end)}
function fakeElement(id){
const classes=new Set()
const el={id:id||"",attrs:{},children:[],handlers:{},parentNode:null,innerHTML:"",textContent:"",title:"",inert:false,scrollTop:0,
classList:{add:(c)=>classes.add(c),remove:(c)=>classes.delete(c),contains:(c)=>classes.has(c),toggle:(c,on)=>{const want=on===undefined?!classes.has(c):!!on;if(want)classes.add(c);else classes.delete(c);return want}},
setAttribute(k,v){el.attrs[k]=v},removeAttribute(k){delete el.attrs[k]},addEventListener(n,f){el.handlers[n]=f},
querySelector(){return null},querySelectorAll(){return []},contains:(n)=>n===el,
appendChild(c){c.parentNode=el;el.children.push(c)},after(c){c.parentNode=el.parentNode;el.next=c},remove(){if(el.parentNode&&el.parentNode.children)el.parentNode.children=el.parentNode.children.filter((c)=>c!==el);el.parentNode=null},focus(){el.focused=(el.focused||0)+1}}
return el
}
let main=async()=>{}
const moreCode=part(editor,"function notesEdMoreRemembered(","function notesEdSavePins(")
check("More is a part of the toolbar, not a panel over it",!!moreCode)
if(moreCode){
const saved=[]
const prefs={}
const state={bars:[],moreCount:0,moreWanted:null,moreSave:null}
const body=fakeElement("body")
const env=new Function("document","notesEdState","NotesEd","notesEdPrefs","notesEdSetPref","notesEdPins","notesEdAllowedFor","notesEdMenuClose","notesEdBubbleHide","notesClosePopover","notesEdRefresh","notesEdRefreshSoon","notesEdKeepSelection","notesEdToolClick","notesEdSizeChange","notesEdRovingKeys","notesEdToolHtml","notesEdIconHtml","notesEscapeHtml",moreCode+"\nreturn {toggle:notesEdMoreToggle,sync:notesEdMoreSync,set:notesEdMoreSet,render:notesEdMoreRender}")({createElement:()=>fakeElement(),activeElement:null,body},state,E,()=>prefs,(k,v)=>{saved.push([k,v]);prefs[k]=v},()=>E.defaultMain(),(bar)=>(id)=>!(bar.host&&bar.host.features&&bar.host.features[id]===false),()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},(id)=>`<button data-ed="${id}"></button>`,()=>"",(s)=>String(s))
const makeBar=(host,framed)=>{
const button=fakeElement("more"),label=fakeElement(),el=fakeElement("bar"),frame=framed?fakeElement("notesTopbar"):null
button.querySelector=()=>label
el.querySelector=(s)=>s===".notes-ed-more-btn"?button:null
el.closest=()=>frame
el.parentNode=frame||fakeElement("field")
const bar={el,host:host||null,overflow:[],more:null,customise:false,button,label,frame}
state.bars.push(bar)
return bar
}
const bar=makeBar(null,true)
const settle=()=>new Promise((resolve)=>setImmediate(resolve))
main=async()=>{
env.toggle(bar)
await settle()
check("More opens inside the toolbar's own frame",!!bar.more&&bar.frame.children[0]===bar.more&&body.children.length===0)
eq("the button says what it does now",[bar.button.attrs["aria-expanded"],bar.button.attrs["aria-controls"]===bar.more.id,bar.label.textContent],["true",true,"Less"])
eq("the state is remembered",saved,[["editor_toolbar_more",true]])
const labels=Array.from(bar.more.innerHTML.matchAll(/class="notes-ed-more-label"[^>]*>([^<]*)</g)).map((m)=>m[1])
eq("the tools are grouped under their category names",labels,["Format","Alignment","Insert","Callouts","Pentest","Selection tools","View and editing"])
const shown=new Set(Array.from(bar.more.innerHTML.matchAll(/data-ed="([^"]+)"/g)).map((m)=>m[1]).concat(E.defaultMain()))
eq("everything the menu offered is reachable",E.COMMANDS.filter((c)=>E.pinnable(c.id)&&!shown.has(c.id)).map((c)=>c.id),[])
check("customising stays there",/notes-ed-customise/.test(bar.more.innerHTML))
bar.overflow=["ins.table"];env.render(bar)
check("tools pushed off a narrow bar come first",bar.more.innerHTML.indexOf("More from the toolbar")<bar.more.innerHTML.indexOf("Format")&&/data-ed="ins.table"/.test(bar.more.innerHTML))
const rep=makeBar({features:{"view.find":false}},false)
env.sync()
check("a report field does not follow the note editor's state",!rep.more)
env.toggle(rep)
check("a report field expands its own bar, right under it, without the tools it switched off",!!rep.more&&rep.el.next===rep.more&&!/data-ed="view.find"/.test(rep.more.innerHTML)&&/data-ed="ins.time"/.test(rep.more.innerHTML))
check("two bars never share an id",rep.more.id!==bar.more.id)
check("and the note editor's setting is not changed by it",saved.length===1)
env.toggle(rep);env.toggle(bar)
await settle()
check("Less collapses it and is remembered",!bar.more&&!rep.more&&prefs.editor_toolbar_more===false&&bar.label.textContent==="More"&&bar.frame.children.length===0)
prefs.editor_toolbar_more=true;state.moreWanted=null;env.sync()
check("the remembered state comes back with the preferences",!!bar.more)
saved.length=0
prefs.editor_toolbar_more=true;env.toggle(bar);env.toggle(bar);env.toggle(bar)
prefs.editor_toolbar_more=true;env.sync()
check("an old answer never reopens a bar that was closed since",!bar.more)
await settle();await settle()
eq("quick clicks: the last one is what is stored, in order",saved[saved.length-1],["editor_toolbar_more",false])
}
}
check("a tool does not close the expanded bar",!/where==="more"\)\{anchor=null/.test(editor)&&!/notesEdMoreClose/.test(editor))
check("the expanded bar is no popover: Escape in the text closes the editor as before",/function notesEdOverlayOpen\(\)\{return !!notesEdState\.menu\}/.test(editor))
check("the expanded bar is in the flow, so the editor shrinks",/\.notes-ed-more\{position:relative;/.test(css)&&!/\.notes-ed-more\{[^}]*(position:(fixed|absolute)|z-index)/.test(css)&&/\.notes-ed-topbar\{[^}]*flex-direction:column/.test(css))
check("a removed report field takes its expanded bar with it",/function notesEdUnmountToolbar\(el\)\{[\s\S]*?notesEdMoreSet\(bar,false\)/.test(editor))
check("the toolbar sits in the frame that expands",/<div class="notes-ed-topbar" id="notesTopbar">\n<div class="notes-ed-topline">\n<div class="notes-toolbar" id="notesToolbar"><\/div>/.test(html))
const focusCode=part(pro,"const notesFocusState=","// ---------------------------------------------------------------- lifecycle hooks called from notes.js")
check("focus mode exists",!!focusCode)
if(focusCode){
const els={}
;["root","aiPanel","terminalPanel","lockOverlay","notesFocusBtn","notesEditorName"].forEach((id)=>{els[id]=fakeElement(id)})
;["aiPanel","terminalPanel","lockOverlay"].forEach((id)=>els[id].classList.add("hidden"))
const body=fakeElement("notesEditorBody")
body.scrollTop=333
let observer=null
let popup=null
let open=true
const range=(copy)=>({startContainer:body,copy,cloneRange:()=>range(true)})
const state={savedRange:range(false),dirty:true}
const calls=[]
const env=new Function("document","notesState","notesEditorBody","notesEditorOpen","notesHostActivate","notesHostNotes","notesRestoreRange","notesProLayoutHover","MutationObserver",focusCode+"\nreturn {state:notesFocusState,enter:notesFocusEnter,leave:notesFocusLeave,see:notesFocusSeeKey}")({getElementById:(id)=>els[id]||null,querySelector:()=>popup},state,()=>body,()=>open,()=>{},{},()=>{calls.push("caret")},()=>{},class{constructor(fn){observer={fn,live:true}}observe(el){observer.on=(observer.on||[]).concat(el.id)}disconnect(){observer.live=false}})
env.enter()
check("the class that fills the window is on",els.root.classList.contains("notes-focus")&&env.state.on)
eq("caret, scroll position and dirty state are kept",[calls,body.scrollTop,body.focused,state.dirty,state.savedRange.copy],[["caret"],333,1,true,true])
eq("the covered panels take no focus",[els.aiPanel.inert,els.terminalPanel.inert],[true,true])
check("leaving gives them back",env.leave()===true&&!els.aiPanel.inert&&!els.terminalPanel.inert&&!els.root.classList.contains("notes-focus")&&observer.live===false)
check("leaving twice does nothing",env.leave()===false)
eq("the text keeps the keyboard",body.focused,2)
;["terminalPanel","aiPanel","lockOverlay"].forEach((id)=>{
env.enter()
els[id].classList.remove("hidden")
const before=body.focused
observer.fn()
check("showing "+id+" ends focus mode without taking its keyboard",!env.state.on&&body.focused===before)
els[id].classList.add("hidden")
})
els.terminalPanel.classList.remove("hidden")
env.enter()
observer.fn()
check("a panel that was already open does not end it",env.state.on)
els.terminalPanel.classList.add("hidden");observer.fn();els.terminalPanel.classList.remove("hidden");observer.fn()
check("but closing and opening it does",!env.state.on)
open=false
env.enter()
check("no focus mode without an open editor",!env.state.on)
open=true
popup={};env.see({key:"Escape"})
check("Escape with a popup open is remembered before anyone handles it",env.state.overlayAtKey===true)
popup=null;env.see({key:"a"});check("other keys are not looked at",env.state.overlayAtKey===true)
env.see({key:"Escape"});check("Escape without a popup",env.state.overlayAtKey===false)
const saveCode=part(notes,"function notesSaveNote(){","// One save at a time")
els.notesEditorName.value="  ";els.notesEditorName.focused=0
const errors=[]
new Function("document","notesFocusLeave","notesShowError",saveCode+"}\nreturn notesSaveNote")({getElementById:(id)=>els[id]},()=>true,(m)=>errors.push(m))()
eq("saving a new note without a name leaves focus mode and shows the name field",[els.notesEditorName.focused,errors],[1,["Note name is required."]])
const escape=part(notes,'if(e.key==="Escape"){\nif(notesFindState.open)',"function initNotes()")
check("Escape: popover first, then focus mode, then the editor",/notesPopover[\s\S]*notesClosePopover\(\)[\s\S]*if\(notesFocusState\.overlayAtKey\)return[\s\S]*if\(!notesFocusLeave\(\)\)notesRequestCloseEditor\(\)/.test(escape))
check("the key is seen before any popup handles it",/window\.addEventListener\("keydown",notesFocusSeeKey,true\)/.test(pro))
check("closing the note, another note and another page leave focus mode",/function notesProOnEditorClosed\(\)\{\nnotesFocusLeave\(false\)/.test(pro)&&/const body=notesEditorBody\(\)\nbody\.querySelectorAll\("\.note-embed-toolbar,\.note-embed-resize"\)\.forEach\(\(el\)=>el\.remove\(\)\)\nnotesFocusLeave\(false\)/.test(pro)&&/addEventListener\("loya:page-shown",\(\)=>notesFocusLeave\(false\)\)/.test(pro))
check("Send to terminal leaves focus mode",/notesFocusLeave\(false\)\nif\(!termState\.open\)termOpenPanel\(\)/.test(editor))
const hidden=/#root\.notes-focus :is\(([^)]*)\)\{display:none\}/.exec(css)
check("name, group, tags, AI tags, Maximize (the fields row), suggestions and the outline are hidden",hidden&&[".notes-editor-fields","#notesSuggestRow","#notesOutline"].every((s)=>hidden[1].includes(s)),hidden&&hidden[1])
const fields=html.slice(html.indexOf('<div class="notes-editor-fields">'),html.indexOf('id="notesSuggestRow"'))
check("all of them are in that row",["notesEditorName","notesEditorGroupBtn","notesEditorTagsBtn","notesTagSuggestBtn","notesOutlineBtn","notesMaxBtn","notesFocusBtn"].every((id)=>fields.includes('id="'+id+'"')))
check("Focus mode is next to Maximize",/id="notesMaxBtn"[^\n]*\n<button[^\n]*id="notesFocusBtn"/.test(html))
check("Close focus mode is next to the toolbar, the rest of the editor is not touched",/id="notesToolbar"><\/div>\n<button[^\n]*id="notesFocusClose"[^\n]*Close focus mode/.test(html)&&!/notes-focus[^{]*(notes-toolbar|notes-editor-actions|notes-ed-more-btn)[^{]*\{display:none/.test(css))
check("the panels underneath keep their size: only the positioned box changes",/#root\.notes-focus :is\(\.work-area,\.content\)\{position:static\}/.test(css)&&!/notes-focus[^{]*(ai-panel|terminal-panel)/.test(css))
check("the focus icon is a local file",fs.existsSync(path.join(ROOT,"Assets","icons","focus.svg"))&&/\.icon-focus\{[^}]*Assets\/icons\/focus\.svg/.test(css))
}
main().then(()=>{
console.log("notes_focus_more: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}).catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));process.exit(1)})
