const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(name)=>fs.readFileSync(path.join(ROOT,"UI","js","pages",name),"utf8")
const pro=read("notes_pro.js"),notes=read("notes.js")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
function part(source,from,to){const start=source.indexOf(from);return source.slice(start,source.indexOf(to,start))}
const turn=async()=>{for(let i=0;i<12;i++)await Promise.resolve()}
function world(){
const calls=[],timers=[],toasts=[],log=[]
const fields={notesEditorName:{value:"N",focus(){}},notesEditorGroup:{value:"G"},notesEditorTags:{value:"t"}}
const w={calls,timers,toasts,log,html:"<h1>A</h1>",keys:[],outline:[[1,"A"]],open:true}
const body={id:"notesEditorBody"},viewer={id:"notesViewerBody"}
const bridge=(name,args)=>new Promise((resolve,reject)=>{calls.push({name,args:JSON.parse(JSON.stringify(args||[])),resolve,reject})})
const env=new Function("document","bridgeCall","showToast","setTimeout","clearTimeout","w","console",`
let notesState={editId:3,editRun:1,editOrigName:"",draftsKept:[],foldRev:"r1",selectedId:7,selectedNote:{id:7,fold_rev:"v1"},dirty:false,saving:false,saveRun:null,draft:null,pendingAttachments:[]}
let notesProState={foldSave:null,foldStuck:null}
let notesHost={native:true}
function notesEditorOpen(){return w.open}
function notesHostTouch(){w.log.push("touch")}
function notesScheduleDraftSave(){w.log.push("schedule")}
function notesBuildDraftPayload(){return {note_id:notesState.editId,html:w.html}}
function notesFocusLeave(){return false}
function notesShowError(m){w.log.push("error:"+m)}
function notesSerializeContent(){return w.html}
function notesCollectCmds(){return []}
function notesRefreshLists(){return Promise.resolve()}
function notesOpen(id){w.log.push("open:"+id)}
function notesProHeadingLevel(){return 1}
function notesProFoldLabel(){return ""}
${part(pro,pro.includes("const NOTES_PRO_FOLD_WAIT")?"const NOTES_PRO_FOLD_WAIT":"function notesProFoldSave(root){","function notesProToggleCollapse(")}
notesProFoldKeys=()=>w.keys
var notesProFoldKeys
${pro.includes("function notesProFoldOutline(")?"notesProFoldOutline=()=>w.outline":""}
${pro.includes("function notesProFoldSettled(")?"":"function notesProFoldSettled(){return notesProFoldFlush()}"}
function notesExtractAttachmentIds(){return []}
function notesRenderGroups(){}
function notesMoveAttachmentLinks(){}
${part(notes,"function notesDiscardAttachments(","function notesResetEditor(")}
${part(notes,"function notesSaveNote(){","function notesMoveAttachmentLinks(")}
return {state:notesState,pro:notesProState,fold:notesProFoldSave,settled:notesProFoldSettled,save:notesSaveNote}
`)({getElementById:(id)=>fields[id]},bridge,(m)=>toasts.push(m),(fn)=>{const t={fn,live:true};timers.push(t);return t},(t)=>{if(t)t.live=false},w,{error(){log.push("console")}})
return Object.assign(w,env,{body,viewer,fold(keys,root){w.keys=keys;env.fold(root||body)},names:()=>calls.map((c)=>c.name),expire(){timers.filter((t)=>t.live).forEach((t)=>{t.live=false;t.fn()})},last:(name)=>calls.filter((c)=>c.name===name).pop()})
}
const A=[[1,"A",0]]
async function main(){
let w=world()
w.fold(A);await turn()
w.save();await turn()
eq("a save waits for a fold that is being stored",w.names(),["notes.set_folds"])
w.html='<h1 data-collapsed="1">A</h1>'
w.last("notes.set_folds").resolve({rev:"r2",same:true,skipped:0});await turn()
eq("then it is sent, with the text of that moment and the revision after the fold",w.last("notes.save")&&[w.last("notes.save").args[3],w.last("notes.save").args[6]],['<h1 data-collapsed="1">A</h1>',"r2"])
w=world()
w.fold(A);await turn()
w.save();await turn()
w.last("notes.set_folds").reject(new Error("locked"));await turn()
check("a fold that fails never blocks the save",w.names().includes("notes.save"),w.names())
eq("and the save still says what it knew",w.last("notes.save")&&w.last("notes.save").args[6],"r1")
w=world()
w.fold(A);await turn()
w.save();await turn()
check("a fold that hangs: the save waits with a limit",!w.names().includes("notes.save")&&w.timers.filter((t)=>t.live).length===1,w.names())
w.expire();await turn()
check("and is sent when the limit is over",w.names().includes("notes.save"),w.names())
if(w.last("notes.save")){w.last("notes.save").resolve({id:3,action:"update",fold_rev:"r5"});await turn()}
check("the save ends normally",w.state.saving===false&&w.log.includes("open:3"),w.log)
let opened=false
w.settled().then(()=>{opened=true});await turn()
check("the same hanging call is not waited for twice",opened&&w.timers.filter((t)=>t.live).length===0)
w=world()
w.save();await turn()
eq("without a fold the save goes out at once",[w.names(),w.timers.length],[["notes.save"],0])
w.fold(A);await turn()
eq("a fold made during a save waits for it",w.names(),["notes.save"])
w.last("notes.save").resolve({id:3,action:"update",fold_rev:"r9"});await turn()
eq("and is then placed on exactly what was saved",w.last("notes.set_folds")&&w.last("notes.set_folds").args,[3,A,"r9",[[1,"A"]],true])
w=world()
w.save();await turn()
w.fold(A);await turn()
if(w.last("notes.save"))w.last("notes.save").reject(new Error("no"));await turn()
check("a save that fails does not lose the fold",w.names().includes("notes.set_folds")&&w.state.saving===false&&w.state.saveRun===null,w.names())
w=world()
w.state.editId=null
w.save();await turn()
w.fold(A);await turn()
w.last("notes.save").resolve({id:42,action:"insert",fold_rev:"n1"});await turn()
eq("a fold made while a new note is saved goes to the new note",w.last("notes.set_folds")&&w.last("notes.set_folds").args.slice(0,3),[42,A,"n1"])
w=world()
w.state.editId=null
w.fold(A);await turn()
eq("a new note that is not saved yet stores nothing",w.names(),[])
w=world()
w.fold(A);w.fold([]);await turn()
eq("two folds: the second waits for the first",w.calls.map((c)=>c.args[1]),[A])
w.calls[0].resolve({rev:"r2",same:true,skipped:0});await turn()
eq("and knows the revision the first one left",w.calls[1]&&[w.calls[1].args[1],w.calls[1].args[2]],[[],"r2"])
w=world()
w.fold(A);await turn()
w.calls[0].resolve({rev:"zz",same:false,skipped:1});await turn()
check("the note changed underneath: the next save does not claim to know its folds",w.state.foldRev==="",w.state.foldRev)
check("and the user is told that some sections kept their state",w.toasts.length===1,w.toasts)
w=world()
w.state.dirty=true
w.fold(A);await turn()
check("with unsaved text only headings that match by themselves may be placed",w.last("notes.set_folds").args[4]===false)
w=world()
w.fold(A,w.viewer);await turn()
eq("viewer: its own note and revision",w.last("notes.set_folds").args,[7,A,"v1",[[1,"A"]],true])
w.last("notes.set_folds").resolve({rev:"v2",same:true,skipped:0});await turn()
eq("viewer: the revision moves on, the editor's does not",[w.state.selectedNote.fold_rev,w.state.foldRev],["v2","r1"])
w=world()
w.fold(A);await turn()
w.state.editRun=2;w.state.editId=3;w.state.foldRev="other"
w.last("notes.set_folds").resolve({rev:"r2",same:true,skipped:0});await turn()
check("a late answer never becomes the revision of an editor opened since",w.state.foldRev==="other",w.state.foldRev)
w=world()
w.fold(A);await turn()
w.save();await turn()
w.state.editRun=2;w.state.editId=9;w.html="<p>another note</p>"
w.last("notes.set_folds").resolve({rev:"r2",same:true,skipped:0});await turn()
eq("another note opened while the save waited is not written into this one",w.last("notes.save")&&[w.last("notes.save").args[0],w.last("notes.save").args[3]],[3,"<h1>A</h1>"])
w=world()
w.state.draft={note_id:3}
w.fold(A);await turn()
eq("a restored draft takes over the fold first",w.names(),["notes.draft_save"])
w.save();await turn()
check("and the save waits for that draft",!w.names().includes("notes.save"),w.names())
w.last("notes.draft_save").resolve(true);await turn()
check("a draft stored while a save runs is not kept as the current one",w.names().includes("notes.set_folds"),w.names())
w=world()
w.state.draft={note_id:3}
w.fold(A);await turn()
w.state.draft=null;w.open=false
w.last("notes.draft_save").resolve(true);await turn()
if(w.last("notes.draft_clear"))w.last("notes.draft_clear").resolve(true)
await turn()
check("a draft that arrives after the note was saved is cleared again",w.names().includes("notes.draft_clear")&&w.state.draft===null,w.names())
console.log("notes_fold_save: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));console.log("notes_fold_save: "+passed+" passed, "+(failed+1)+" failed");process.exit(1)})
