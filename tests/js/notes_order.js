const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const S=require("../../UI/js/pages/notes_sidebar_core.js")
const dom=read("UI","js","pages","notes_sidebar.js"),notesJs=read("UI","js","pages","notes.js"),css=read("UI","css","pages","notes.css")
let passed=0,failed=0
process.exitCode=1
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
function between(text,start,end){
const a=text.indexOf(start),b=text.indexOf(end,a+start.length)
if(a<0||b<0)throw new Error("Cannot find "+start)
return text.slice(a,b)
}
const note=(id,name,group,position,extra)=>Object.assign({id,note_name:name,group_name:group,tags:"t",position,updated_ts:id*1000,created_ts:id*1000},extra||{})
const notes=[note(1,"A","G",3000),note(2,"B","g",1000),note(3,"C","G",null),note(4,"D","G",null),note(5,"E","CTF/HTB",2),note(6,"F","CTF/THM",1),note(7,"X","",5),note(8,"Y","",4),note(9,"P","CTF",1,{pinned:true})]
const order={g:1,ctf:3,other:2,"ctf/thm":1,"ctf/htb":2}
const state=(prefs,over)=>Object.assign({notes,groups:["Other","CTF","G"],pinned:[],recent:[],targets:[],groupOrder:order,prefs:Object.assign({manual:true,show_recent:false},prefs||{})},over||{})
const build=(prefs,over)=>S.buildSections(state(prefs,over))
const keys=(m)=>m.sections.map((s)=>s.key)
const ids=(rows)=>rows.map((n)=>n.id)
const sec=(m,key)=>{let hit=null;const walk=(s)=>{if(s.key===key)hit=s;s.children.forEach(walk)};m.sections.forEach(walk);return hit}
eq("prefs: manual is off by default and must be a real true",[S.normPrefs({}).manual,S.normPrefs({manual:"yes"}).manual,S.normPrefs({manual:true}).manual],[false,false,true])
eq("manual: saved positions first, new notes last in the order they came",ids(S.manualNotes(notes.slice(0,4))),[2,1,3,4])
eq("manual: junk positions count as new",ids(S.manualNotes([note(1,"a","",NaN),note(2,"b","","5"),note(3,"c","",1)])),[3,1,2])
eq("manual: groups follow the saved order",keys(build()),["__ungrouped__","g","other","ctf"])
eq("manual: sub groups follow theirs",sec(build(),"ctf").children.map((c)=>c.key),["ctf/thm","ctf/htb"])
eq("manual: groups without a place come last, A to Z",keys(build({}, {groups:["Other","CTF","G","Zeta","Alpha"]})),["__ungrouped__","g","other","ctf","alpha","zeta"])
eq("manual: notes in a group",ids(sec(build(),"g").rows),[2,1,3,4])
eq("manual: ungrouped notes",ids(sec(build(),"__ungrouped__").rows),[8,7])
eq("A-Z ignores the saved order",[keys(build({manual:false})),ids(sec(build({manual:false}),"g").rows)],[["__ungrouped__","ctf","g","other"],[1,2,3,4]])
eq("the tags view keeps its own sort",ids(sec(build({view:"tags",sort:"edited",dir:"desc"}),"tag:t").rows),[9,8,7,6,5,4,3,2,1])
eq("the targets view keeps its own sort",ids(sec(build({view:"targets",sort:"name"}),"target:").rows),ids(S.sortNotes(notes,"name","asc")))
eq("manual works with nesting off",keys(build({nested:false},{groupOrder:{"ctf/thm":1,g:2,ctf:3,"ctf/htb":4,other:5}})),["__ungrouped__","ctf/thm","g","ctf","ctf/htb","other"])
eq("heads carry their parent",S.flatten(build().sections,{},false).filter((i)=>i.type==="head").map((i)=>i.key+"<"+i.parent),["__ungrouped__<","g<","other<","ctf<","ctf/thm<ctf","ctf/htb<ctf"])
eq("ids of a group ignore search and filters",[S.groupNoteIds(notes,"G",S.normPrefs({manual:true})),S.groupNoteIds(notes,"g",S.normPrefs({dir:"desc"})),S.groupNoteIds(notes,"",S.normPrefs({}))],[[2,1,3,4],[4,3,2,1],[7,8]])
const list=S.orderedGroups(notes,["Other","CTF","G"],S.normPrefs({manual:true}),order)
eq("groups in the order on screen",list.map((g)=>g.name),["g","Other","CTF","CTF/THM","CTF/HTB"].map((n)=>n==="g"?"G":n))
eq("names of one level",[S.siblingNames(list,""),S.siblingNames(list,"ctf")],[["G","Other","CTF"],["CTF/THM","CTF/HTB"]])
eq("moving a name is case-insensitive",[S.moveName(["A","B","C"],"c","a",false),S.moveName(["A","B","C"],"a","C",true),S.moveName(["A","B"],"x","a",true)],[["C","A","B"],["B","C","A"],["A","B"]])
const model=build(),items=S.flatten(model.sections,{},false),lay=S.layout(items,"compact")
const at=(key)=>items.findIndex((i)=>i.type==="head"&&i.key===key)
const row=(id)=>items.findIndex((i)=>i.type==="row"&&i.note.id===id)
const drag=(i,view)=>S.dragOf(items[i],view||"groups")
const manual={view:"groups",manual:true,nested:true},plain={view:"groups",manual:false,nested:true}
const drop=(from,i,fraction,opts)=>S.dropTarget(items,i,fraction,drag(from),opts||manual)
eq("drag: notes everywhere, groups only in the groups view, never Ungrouped",[drag(row(1)).type,S.dragOf(items[row(1)],"tags").type,drag(at("g")).type,S.dragOf(items[at("g")],"tags"),drag(at("__ungrouped__")),S.dragOf({type:"draft"},"groups")],["note","note","group",null,null,null])
eq("note: before and after a note of its group",[drop(row(1),row(3),0.2),drop(row(1),row(3),0.8)].map((t)=>[t.type,t.anchor,t.after,t.same]),[["place",3,false,true],["place",3,true,true]])
eq("note: not onto itself, not onto its own header",[drop(row(1),row(1),0.2),drop(row(1),at("g"),0.5)],[null,null])
eq("note: onto a header moves it there, as before",[drop(row(1),at("ctf/htb"),0.1),drop(row(1),at("__ungrouped__"),0.9)].map((t)=>[t.type,t.group]),[["move","CTF/HTB"],["move",""]])
eq("note: between the notes of another group, manual order takes the place",[drop(row(1),row(5),0.8)].map((t)=>[t.type,t.group,t.anchor,t.same])[0],["place","CTF/HTB",5,false])
eq("note: in A-Z a drop in another group only moves it, as before",(({type,group,row:r})=>[type,group,r===row(5)])(drop(row(1),row(5),0.8,plain)),["move","CTF/HTB",true])
eq("note: in A-Z a drop in its own group places it",drop(row(1),row(3),0.8,plain).type,"place")
eq("note: no drop in another view",drop(row(1),row(5),0.5,{view:"tags",manual:true,nested:true}),null)
const pm=S.flatten(build({}, {pinned:[9,1],notes:notes.map((n)=>n.id===1?Object.assign({},n,{pinned:true}):n)}).sections,{},false)
const pinnedNote=S.dragOf(pm[1],"groups"),other=S.dragOf(pm.find((i)=>i.type==="row"&&i.note.id===2),"groups")
eq("pinned: reorder, pin by dropping, and nothing for a pinned note on the header",[S.dropTarget(pm,2,0.9,pinnedNote,manual),S.dropTarget(pm,0,0.5,other,manual),S.dropTarget(pm,0,0.5,pinnedNote,manual)],[{type:"reorder",toId:1,after:true,index:2},{type:"pin"},null])
const brief=(t)=>t&&[t.type,t.anchor||t.group,t.after===undefined?null:t.after]
eq("group: upper part goes before, middle goes into",[brief(drop(at("other"),at("g"),0.1)),brief(drop(at("other"),at("g"),0.5))],[["groupPlace","g",false],["groupInto","G",null]])
eq("group: below a closed group goes after, below an open one goes into it",[brief(S.dropTarget(S.flatten(model.sections,{g:true},false),1+2,0.9,drag(at("other")),manual)),brief(drop(at("other"),at("ctf"),0.9))],[["groupPlace","g",true],["groupInto","CTF",null]])
eq("group: over the notes of a group goes after that group",brief(drop(at("other"),row(1),0.5)),["groupPlace","g",true])
eq("group: over a sub group's notes a top level group goes after its top level group",brief(drop(at("g"),row(5),0.5)),["groupPlace","ctf",true])
eq("group: never into itself or under itself",[drop(at("ctf"),at("ctf"),0.5),drop(at("ctf"),at("ctf/htb"),0.5),drop(at("ctf"),row(5),0.5)],[null,null,null])
eq("group: a sub group among its siblings",[brief(drop(at("ctf/htb"),at("ctf/thm"),0.1)),brief(drop(at("ctf/htb"),row(6),0.5))],[["groupPlace","ctf/thm",false],["groupPlace","ctf/thm",true]])
eq("group: a sub group onto its own parent does nothing, onto another group it moves",[drop(at("ctf/htb"),at("ctf"),0.5),brief(drop(at("ctf/htb"),at("other"),0.5))],[null,["groupInto","Other",null]])
eq("group: a sub group between two top level groups moves out",(({type,parent,anchor})=>[type,parent,anchor])(drop(at("ctf/htb"),at("g"),0.1)),["groupPlace","","g"])
eq("group: below the list goes after the last top level group",[brief(S.dropTarget(items,items.length,0,drag(at("g")),manual)),S.dropTarget(items,items.length,0,drag(at("ctf")),manual)],[["groupPlace","ctf",true],null])
eq("group: not onto Ungrouped",[drop(at("g"),at("__ungrouped__"),0.5),drop(at("g"),row(7),0.5)],[null,null])
eq("group: nesting off never nests",[0.1,0.5,0.9].map((f)=>S.dropTarget(items,at("other"),f,drag(at("g")),{view:"groups",manual:true,nested:false})).map((t)=>t.type),["groupPlace","groupPlace","groupPlace"])
eq("group: the pinned header on top of the list takes no line",[brief(drop(at("other"),at("g"),0.5,Object.assign({edges:true},manual))),drop(at("other"),at("g"),0.5,{view:"groups",manual:true,nested:false,edges:true})],[["groupInto","G",null],null])
eq("no drop above the list",S.dropTarget(items,-1,0,drag(row(1)),manual),null)
eq("line: above a header, at the end of everything under a group, and at the end of the list",[S.dropLine(items,lay,{type:"groupPlace",head:at("g"),after:false}).y===lay.tops[at("g")],S.dropLine(items,lay,{type:"groupPlace",head:at("g"),after:true}).y===lay.tops[at("other")]-3,S.dropLine(items,lay,{type:"groupPlace",head:at("ctf"),after:true}).y===lay.total],[true,true,true])
eq("line: above and below a note, indented to its depth",[S.dropLine(items,lay,{type:"place",index:row(1),after:false}),S.dropLine(items,lay,{type:"place",index:row(1),after:true})],[{y:lay.tops[row(1)],depth:1},{y:lay.tops[row(1)]+28,depth:1}])
eq("line: none for a move or a pin",[S.dropLine(items,lay,{type:"move",head:0}),S.dropLine(items,lay,{type:"pin"})],[null,null])
eq("hit test: item and part of it",[S.itemAt(items,lay,lay.tops[2]+14),S.itemAt(items,lay,-1).index,S.itemAt(items,lay,lay.total+50).index===items.length,S.itemAt([],{tops:[],total:0},5).index],[{index:2,fraction:0.5},-1,true,-1])
const nudge=(i,d)=>{const t=S.nudge(items,i,d);return t&&[t.type,t.anchor,t.after]}
eq("keyboard: notes move by one inside their group",[nudge(row(1),-1),nudge(row(1),1),nudge(row(2),-1),nudge(row(4),1)],[["place",2,false],["place",3,true],null,null])
eq("keyboard: groups move past their siblings, whatever is open between them",[nudge(at("g"),1),nudge(at("ctf"),-1),nudge(at("g"),-1),nudge(at("ctf"),1),nudge(at("ctf/thm"),1),nudge(at("ctf/htb"),1)],[["groupPlace","other",true],["groupPlace","other",false],null,null,["groupPlace","ctf/htb",true],null])
eq("keyboard: Ungrouped and drafts do not move",[nudge(at("__ungrouped__"),1),S.nudge([{type:"draft",kind:"draft"}],0,1),S.nudge(items,-1,1)],[null,null,null])
const many=[];for(let i=0;i<2000;i++)many.push(note(i+1,"note "+i,"Big",i*1024))
const bigItems=S.flatten(S.buildSections({notes:many,groups:[],pinned:[],recent:[],targets:[],groupOrder:{},prefs:{manual:true,show_recent:false}}).sections,{},false),bigLay=S.layout(bigItems,"compact")
let tests=0
const realRange=S.windowRange
for(let y=0;y<bigLay.total;y+=bigLay.total/500){const hit=S.itemAt(bigItems,bigLay,y);if(bigLay.tops[hit.index]<=y&&hit.fraction<=1)tests++}
check("2000 notes: the hit test finds the right row by position, without the DOM",tests>=500&&!!realRange,String(tests))
check("drag uses pointer events, no HTML5 drag and drop",/addEventListener\("pointerdown",notesSbOnPointerDown\)/.test(dom)&&!/draggable=true|dataTransfer|"dragover"|"drop",notes/.test(dom))
check("a drag ends when the list is drawn again",/function notesSbRender\(opts\)\{[\s\S]{0,260}notesSbEndDrag\(\)/.test(dom))
check("Alt with the arrow keys moves the item",/e\.altKey\)\{\nif\(!e\.shiftKey&&\(e\.key==="ArrowUp"\|\|e\.key==="ArrowDown"\)\)\{e\.preventDefault\(\);notesSbNudge\(/.test(dom))
check("the menu offers Delete Group for every named group",/label:"Delete Group",icon:"trash",danger:true,disabled:!named\|\|!it\.real,/.test(dom)&&!/Delete Empty Group/.test(dom))
check("the sort menu offers Manual order and A-Z",/"Manual order"\),disabled:p\.view!=="groups"/.test(dom)&&/"A-Z"\)/.test(dom))
check("the drop line is drawn by the style sheet",/\.notes-sb-canvas>\.notes-sb-dropline\{[^}]*background:var\(--accent-a\)/.test(css)&&!/drop-before|drop-after/.test(css+dom))
check("the line and the ghost never catch the pointer",["notes-sb-dropline","notes-sb-ghost"].every((name)=>new RegExp("\\."+name+"\\{[^}]*pointer-events:none").test(css)))
function sandbox(over){
const calls=[],toasts=[]
const env=Object.assign({NotesSidebar:S,notesState:{notes:notes.map((n)=>Object.assign({},n))},notesSb:{prefs:S.normPrefs({manual:true}),data:{groups:["Other","CTF","G"],groupOrder:Object.assign({},order)},items,queue:null,cursor:""},bridgeCall:(name,args)=>{calls.push([name,args]);return Promise.resolve(over&&over.replies&&name in over.replies?over.replies[name]:null)},showToast:(m)=>toasts.push(m),notesRefreshLists:()=>{calls.push(["refresh"]);return Promise.resolve()},notesAfterGroupChange:(m)=>{calls.push(["after",m]);return Promise.resolve()},notesSbRender(){},notesSbCursorIndex:()=>env.index===undefined?-1:env.index,notesSbScrollToIndex(){},notesSbApplyPrefs(){},notesMoveNote:(n,g)=>calls.push(["notesMoveNote",n.id,g]),notesTogglePinned:(n)=>calls.push(["pin",n.id]),notesSbMovePinned:(n,d)=>calls.push(["movePinned",n.id,d]),notesSbItemKey:(it)=>it.type==="row"?"r:"+it.section+":"+it.note.id:it.type+":"+(it.key||it.section)},over&&over.env||{})
const code=between(dom,"function notesSbFail(","// ---- drag with pointer events")
const names=Object.keys(env)
const fns=new Function(...names,code+"\nreturn {notesSbApplyDrop,notesSbNudge,notesSbMoveItems,notesSbStartManual}")(...names.map((k)=>env[k]))
return Object.assign({calls,toasts,env},fns)
}
const settle=(box)=>(box.env.notesSb.queue||Promise.resolve()).then(()=>new Promise((r)=>setTimeout(r,0)))
async function flows(){
let box=sandbox({replies:{"notes.place_note":{1:500}}})
box.notesSbApplyDrop(drag(row(1)),drop(row(1),row(2),0.1))
await settle(box)
eq("manual drop: one small call, no refresh, the note takes the place it got",[box.calls,box.env.notesState.notes[0].position],[[["notes.place_note",[1,2,false]]],500])
box=sandbox()
box.notesSbApplyDrop(drag(row(1)),drop(row(1),row(2),0.9))
await settle(box)
eq("a drop that changes nothing calls nothing",box.calls,[])
box=sandbox({replies:{"notes.start_manual_order":{manual:true}}})
box.env.notesSb.prefs=S.normPrefs({})
box.notesSbApplyDrop(drag(row(4)),{type:"place",group:"G",same:true,anchor:1,after:false})
await settle(box)
eq("A-Z drop: switch to manual first, then the order on screen with the move in it",[box.calls.map((c)=>c[0]),box.calls[0][1][0].slice(0,4),box.calls[1][1]],[["notes.start_manual_order","notes.reorder_notes","refresh"],ids(S.sortNotes(notes,"name","asc")).slice(0,4),["G",[4,1,2,3]]])
eq("A-Z drop: the order on screen goes along for the other lists",[box.calls[0][1][0].length,box.calls[0][1][1],box.toasts],[9,["CTF","CTF/HTB","CTF/THM","G","Other"],["Switched to manual order"]])
check("A-Z drop: the sort is now manual",box.env.notesSb.prefs.manual===true)
box=sandbox()
box.notesSbApplyDrop(drag(row(1)),drop(row(1),row(5),0.9))
await settle(box)
eq("a drop between the notes of another group moves, then places",box.calls.slice(0,2),[["notes.move_note",[1,"CTF/HTB"]],["notes.place_note",[1,5,true]]])
box=sandbox()
box.notesSbApplyDrop(drag(row(1)),drop(row(1),at("ctf/htb"),0.5))
box.notesSbApplyDrop(drag(row(1)),{type:"pin"})
eq("drops on a header and on Pinned do what they did",box.calls,[["notesMoveNote",1,"CTF/HTB"],["pin",1]])
box=sandbox({replies:{"notes.place_group":{g:9}}})
box.notesSbApplyDrop(drag(at("g")),drop(at("g"),row(5),0.5))
await settle(box)
eq("group drop",[box.calls,box.env.notesSb.data.groupOrder],[[["notes.place_group",["G","CTF",true,true]]],{g:9}])
box=sandbox()
box.env.notesSb.prefs=S.normPrefs({})
box.notesSbApplyDrop(drag(at("g")),{type:"groupPlace",anchor:"ctf",group:"CTF",parent:"",after:false})
await settle(box)
eq("group drop in A-Z",box.calls.map((c)=>c[0]==="notes.reorder_groups"?c:c[0]),["notes.start_manual_order",["notes.reorder_groups",["",["G","CTF","Other"],true]],"refresh"])
box=sandbox({replies:{"notes.move_group":{group:"Other/HTB"}}})
box.notesSbApplyDrop(drag(at("ctf/htb")),drop(at("ctf/htb"),at("other"),0.5))
await settle(box)
eq("group into another group",box.calls,[["notes.move_group",["CTF/HTB","Other","",false]],["after","Moved group to Other/HTB"]])
box=sandbox({replies:{"notes.move_group":{group:"HTB"}}})
box.notesSbApplyDrop(drag(at("ctf/htb")),drop(at("ctf/htb"),at("g"),0.1))
await settle(box)
eq("sub group out to the top level",box.calls[0],["notes.move_group",["CTF/HTB","","G",false]])
box=sandbox({replies:{"notes.place_note":{}}})
box.env.index=row(1)
box.notesSbNudge(-1);box.notesSbNudge(1)
await settle(box)
eq("Alt and the arrows: one call after the other",box.calls,[["notes.place_note",[1,2,false]],["notes.place_note",[1,3,true]]])
eq("menu items: disabled at the ends",[box.notesSbMoveItems(items[row(2)]),box.notesSbMoveItems(items[at("ctf")])].map((x)=>x.map((i)=>[i.label,i.disabled])),[[["Move Up",true],["Move Down",false]],[["Move Up",false],["Move Down",true]]])
box=sandbox({env:{bridgeCall:()=>Promise.reject(new Error("LOYA NG is locked."))}})
box.notesSbApplyDrop(drag(row(1)),drop(row(1),row(2),0.1))
await settle(box)
eq("a refused change says so and shows the saved order again",[box.toasts,box.calls],[["LOYA NG is locked."],[["refresh"]]])
class Node{
constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.attributes={};this.textContent="";this.value="";this.disabled=false;this.found={};this.focused=0}
set innerHTML(html){this.html=html;(html.match(/id="([A-Za-z]+)"[^>]*/g)||[]).forEach((x)=>{const n=new Node("x");n.disabled=/ disabled/.test(x);this.found["#"+x.match(/id="([A-Za-z]+)"/)[1]]=n})}
get innerHTML(){return this.html}
querySelector(s){return this.found[s]||null}
setAttribute(k,v){this.attributes[k]=v}
appendChild(n){this.children.push(n);return n}
addEventListener(k,fn){this.listeners[k]=fn}
focus(){this.focused++}
fire(k,e){return this.listeners[k](Object.assign({preventDefault(){}},e||{}))}
}
function deleteBox(over){
const o=over||{},calls=[],toasts=[]
let live=null
const documentListeners={}
const page={createElement:(t)=>new Node(t),addEventListener:(k,fn)=>{documentListeners[k]=fn},removeEventListener:(k)=>{delete documentListeners[k]},contains:(n)=>n===live||n===page.activeElement,querySelector:()=>null,activeElement:new Node("list")}
const modal={el:null,opts:null}
const plan=Object.assign({group:"CTF",notes:3,archived:1,pinned:0,subgroups:["CTF/<b>"],note_ids:[5,6,9],empty:false,token:"tok"},o.plan||{})
const env={document:page,openModal:(el,opts)=>{modal.el=el;modal.opts=opts;live=el},closeModal:()=>{live=null},confirmTrapKey(){},appConfirm:(m)=>{calls.push(["confirm",m]);return Promise.resolve(o.yes!==false)},bridgeCall:(name,args)=>{calls.push([name,args]);if(o.refuse&&name==="notes.delete_group")return Promise.reject(new Error(o.refuse));return Promise.resolve(name==="notes.delete_group_plan"?plan:{note_ids:plan.note_ids})},showToast:(m)=>toasts.push(m),notesState:Object.assign({openTabs:[5,7],selectedId:5,editId:o.editing||null},{}),notesEditorOpen:()=>!!o.editing,notesConfirmLeaveEditor:()=>{calls.push(["leave"]);return Promise.resolve(o.leave)},notesCancelEdit:()=>calls.push(["cancelEdit"]),notesSetViewerMode:(m)=>calls.push(["viewer",m]),notesAfterGroupChange:(m)=>{calls.push(["after",m]);return Promise.resolve()}}
const names=Object.keys(env)
const fn=new Function(...names,between(notesJs,"function notesDeleteGroupLines(","function notesStripHtmlPreview(")+"\nreturn notesDeleteGroup")(...names.map((k)=>env[k]))
return {calls,toasts,env,modal,fn,page}
}
const wait=()=>new Promise((r)=>setTimeout(r,5))
let d=deleteBox(),run=d.fn({group_name:"CTF",label:"CTF"})
await wait()
const input=d.modal.el.querySelector("#notesDelGroupInput"),ok=d.modal.el.querySelector("#notesDelGroupOk")
eq("dialog: says exactly what goes",[d.modal.el.querySelector("#notesDelGroupWhat").textContent,d.modal.el.querySelector("#notesDelGroupList").children.map((c)=>c.textContent)],["Deleting the group CTF also deletes:",["3 notes (1 archived)","1 sub group: CTF/<b>"]])
check("dialog: group names are set as text, never as HTML",!/CTF/.test(d.modal.el.html)&&!/\$\{/.test(d.modal.el.html))
check("dialog: the button starts disabled and the field has the focus",ok.disabled===true&&input.focused===1)
const states=["confirm","CONFORM","CONFIR","CONFIRM"," CONFIRM ","CONFIRMED"].map((v)=>{input.value=v;input.fire("input");return ok.disabled})
eq("dialog: only CONFIRM, case sensitive and trimmed, enables it",states,[true,true,true,false,false,true])
input.value="nope";input.fire("keydown",{key:"Enter"});ok.fire("click")
await wait()
check("dialog: Enter and a click do nothing until it matches",!d.calls.some((c)=>c[0]==="notes.delete_group"))
input.value="CONFIRM";input.fire("input");input.fire("keydown",{key:"Enter"})
await run
eq("dialog: Enter deletes, with the word and the plan it showed",d.calls.find((c)=>c[0]==="notes.delete_group")[1],["CTF","CONFIRM","tok"])
eq("the open note and its tab go, the other tab stays",[d.env.notesState.openTabs,d.env.notesState.selectedId],[[7],7])
check("focus goes back to the list",d.page.activeElement.focused===1)
d=deleteBox();run=d.fn({group_name:"CTF",label:"CTF"})
await wait()
d.modal.opts.onBeforeClose()
await run
check("Escape deletes nothing",!d.calls.some((c)=>c[0]==="notes.delete_group"))
d=deleteBox({plan:{empty:true,notes:0,archived:0,subgroups:[],note_ids:[]}})
await d.fn({group_name:"Spare",label:"Spare"})
eq("an empty group keeps the simple question",[d.calls.map((c)=>c[0]),d.modal.el,d.calls[2][1]],[["notes.delete_group_plan","confirm","notes.delete_group","after"],null,["Spare","","tok"]])
d=deleteBox({editing:5,leave:false});d.fn({group_name:"CTF",label:"CTF"})
await wait()
eq("unsaved text: Cancel stops the delete before any dialog",[d.calls.map((c)=>c[0]),d.modal.el],[["notes.delete_group_plan","leave"],null])
d=deleteBox({editing:5,leave:"saved"});d.fn({group_name:"CTF",label:"CTF"})
await wait()
eq("unsaved text: Save keeps it, then the plan is read again",[d.calls.map((c)=>c[0]),!!d.modal.el],[["notes.delete_group_plan","leave","notes.delete_group_plan"],true])
d=deleteBox({editing:5,leave:true});d.fn({group_name:"CTF",label:"CTF"})
await wait()
eq("unsaved text: Discard closes the editor",d.calls.map((c)=>c[0]),["notes.delete_group_plan","leave","cancelEdit","notes.delete_group_plan"])
d=deleteBox({editing:77});d.fn({group_name:"CTF",label:"CTF"})
await wait()
check("a note of another group in the editor is left alone",!d.calls.some((c)=>c[0]==="leave"||c[0]==="cancelEdit")&&!!d.modal.el)
d=deleteBox({refuse:"This group changed"});run=d.fn({group_name:"CTF",label:"CTF"})
await wait()
d.modal.el.querySelector("#notesDelGroupInput").value="CONFIRM";d.modal.el.querySelector("#notesDelGroupOk").fire("click")
await run
eq("a refusal is shown and nothing is closed",[d.toasts,d.env.notesState.openTabs],[["This group changed"],[5,7]])
}
flows().catch((err)=>{failed++;console.log("  FAIL  flows threw  ->  "+(err&&err.stack||err))}).then(()=>{
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
