const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const notes=fs.readFileSync(path.join(ROOT,"UI","js","pages","notes.js"),"utf8")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail).slice(0,400)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
function grab(name){const start=notes.indexOf("\nfunction "+name+"(");if(start<0)return "";const ends=["\nfunction ","\nconst NOTES_"].map((mark)=>notes.indexOf(mark,start+1)).filter((at)=>at>0);return notes.slice(start,ends.length?Math.min(...ends):undefined)}
const turn=async()=>{for(let i=0;i<60;i++)await Promise.resolve()}
const own=Array.from(new Set((notes.match(/^function notes\w*Draft\w*/gm)||[]).map((line)=>line.slice(9)))).filter((name)=>!["notesScheduleDraftSave"].includes(name))
const names=own.concat(["notesFormOpen","notesSameEdit","notesOpenAsk","notesFreeEditor","notesRunToken","notesExtractAttachmentIds","notesDiscardAttachments","notesDiscardPendingAttachments","notesSaveNote","notesMoveAttachmentLinks","notesConfirmLeaveEditor","notesCancelEdit","notesOpenNewNote","notesOpenEditNote"])
function world(stored){
const w={disk:stored||null,toasts:[],asked:[],answers:[],shown:[],log:[],open:true,html:"",saveAnswer:null,state_answer:null,fail:"",writes:0,held:null}
const fields={notesEditorName:"",notesEditorGroup:"",notesEditorTags:""}
const elements={}
const element=(id)=>elements[id]||(elements[id]={id,hidden:true,text:"",get value(){return fields[id]||""},set value(v){fields[id]=v},focus(){},querySelector:()=>({set textContent(v){elements[id].text=v}}),classList:{contains:()=>id==="notesEditor"?!w.open:elements[id].hidden,toggle(_n,on){elements[id].hidden=!!on},add(){elements[id].hidden=true},remove(){elements[id].hidden=false}}})
const bridge=(name,args)=>{
const list=JSON.parse(JSON.stringify(args||[]))
w.log.push(name)
if(w.fail&&new RegExp(w.fail).test(name))return Promise.reject(new Error("locked"))
if(name==="notes.draft_save"){w.disk=Object.assign(list[0],{saved_at:"now"});w.writes++;return Promise.resolve(true)}
if(name==="notes.draft_clear"){w.disk=null;return Promise.resolve(true)}
if(name==="notes.draft_get")return Promise.resolve(w.disk?JSON.parse(JSON.stringify(w.disk)):null)
if(name==="notes.draft_state"){w.asked_state=list;return Promise.resolve(w.state_answer||{state:"same"})}
if(name==="notes.save"){w.saved=list;const answer=typeof w.saveAnswer==="function"?w.saveAnswer(list):w.saveAnswer;if(w.held)return w.held.then(()=>answer instanceof Error?Promise.reject(answer):answer);return answer instanceof Error?Promise.reject(answer):Promise.resolve(answer)}
return Promise.resolve(null)
}
const env=new Function("document","bridgeCall","w","console",`
const NOTES_SESSION="now"
${(notes.match(/^const NOTES_DRAFTS_.*$/gm)||[]).join("\n")}
let notesState={editId:null,editRun:0,editOrigName:"",foldRev:"",dirty:false,saving:false,saveRun:null,draft:null,draftsKept:[],draftTimer:null,pendingAttachments:[]}
let notesHost=null
function notesEditorOpen(){return w.open}
function notesProFoldSettled(){return Promise.resolve()}
function notesFocusLeave(){return false}
function notesShowError(m){w.shown.push(m)}
function showToast(m){w.toasts.push(m)}
function notesSerializeContent(){return w.html}
function notesCollectCmds(){return []}
function notesRefreshLists(){return Promise.resolve()}
function notesRenderGroups(){}
function notesBacklinkHide(){}
function notesShowEditor(show){w.open=show}
function notesOpen(id){w.log.push("open:"+id)}
function notesScheduleDraftSave(){}
function notesEditorBody(){return {querySelectorAll:()=>[]}}
function notesResetEditor(id,orig,name,group,tags,html){notesState.editId=id;notesState.editRun++;notesState.dirty=false;notesState.textRev="";notesState.draftBase=null;w.html=html;w.open=true;document.getElementById("notesEditorName").value=name;if(typeof notesDraftNotice==="function")notesDraftNotice("",false)}
function appConfirm(message){w.asked.push(message);return Promise.resolve(w.answers.shift())}
${names.map(grab).join("\n")}
return {state:notesState,save:notesSaveNote,cancel:notesCancelEdit,asDraft:notesSaveAsDraft,payload:notesBuildDraftPayload,store:notesDraftStore,keep:notesDraftKeep,clearRun:notesDraftClearRun,clear:notesDraftClear,apply:notesApplyDraft,check:notesCheckDraft,token:notesRunToken,discard:notesDiscardDraft}
`)({getElementById:element},bridge,w,{error(){}})
return Object.assign(w,env,{fields,elements,
edit(id,html,name){env.state.editId=id;env.state.editRun++;env.state.dirty=true;env.state.saving=false;w.html=html;w.open=true;fields.notesEditorName=name||"Note "+id},
async put(id,html,name){w.edit(id,html,name);await env.store(env.payload()).catch(()=>{})},
on(){return w.disk&&w.disk.html},behind(){return (w.disk&&w.disk.kept||[]).map((draft)=>draft.html)}})
}
async function main(){
let w=world()
await w.put(1,"A v1");await w.put(2,"B v1");await w.put(1,"A v2")
eq("a new draft of a note replaces every older one of it",[w.on(),w.behind()],["A v2",["B v1"]])
await w.clearRun(w.state.editRun,1)
eq("after that note is saved no older draft of it comes back",[w.on(),w.behind()],["B v1",[]])
w=world()
await w.put(1,"A old");await w.put(2,"B")
w.edit(1,"A new","Note A");w.saveAnswer={id:1,action:"update"}
await w.save();await turn()
eq("a save removes the old draft of that note behind the draft of another one",[w.on(),w.behind()],["B",[]])
w=world()
await w.put(1,"A old");await w.put(2,"B")
w.edit(1,"A failed");await w.keep(w.payload())
eq("a failed save keeps one entry for its note",[w.on(),w.behind()],["B",["A failed"]])
w=world()
for(let i=0;i<60;i++)await w.put(i%3+1,"x".repeat(1000)+i)
eq("sixty edits of three notes leave three drafts",w.behind().length,2)
w=world()
for(let i=0;i<30;i++){w.edit(null,"same text","new");await w.keep(w.payload())}
eq("thirty failed saves of the same new note leave one",[w.on(),w.behind()],["same text",[]])
w=world()
for(let i=0;i<40;i++)await w.put(i+1,"text "+i)
check("a list of many notes is capped",w.behind().length===20,w.behind().length)
check("the newest stay",w.behind()[0]==="text 38"&&w.behind()[19]==="text 19",w.behind())
check("the user is told by name what was removed",w.toasts.some((text)=>/Note 1(\D|$)/.test(text)),w.toasts)
w=world()
for(let i=0;i<8;i++)await w.put(i+1,"y".repeat(500000)+i)
check("the total size is capped",JSON.stringify(w.disk).length<3000000,JSON.stringify(w.disk).length)
check("and the user is told",w.toasts.length>0,w.toasts)
w=world()
await w.put(1,"A")
w.edit(2,"z".repeat(3000000));await w.keep(w.payload())
check("the text of a failed save is never the one that is dropped",w.behind().length===1&&!w.toasts.length,[w.behind().length,w.toasts])
w=world()
await w.put(3,"C")
w.fail="draft_save"
await w.put(4,"D1");await w.put(4,"D2")
eq("a write that failed changes nothing in the list",[w.state.draft.html,w.state.draftsKept.length],["C",0])
w.fail=""
await w.store(w.payload())
eq("and adds no copies later",[w.on(),w.behind()],["D2",["C"]])
w=world()
await w.put(1,"A");await w.put(2,"B")
w.fail="draft_"
await w.clear().catch(()=>{})
eq("a removal that failed forgets nothing",[w.state.draft.html,w.state.draftsKept.map((draft)=>draft.html)],["B",["A"]])
w.fail=""
await w.clear()
eq("a discard shows the next one, in one write",[w.on(),w.behind()],["A",[]])
check("with no moment in which the file is empty",!w.log.includes("notes.draft_clear"),w.log)
w=world({note_id:5,name:"old",html:"old draft",cmd_cards:[],saved_at:"2026-01-01T00:00:00+00:00"})
w.fail="draft_get"
w.check();await turn()
w.fail=""
await w.put(6,"new")
eq("a draft that could not be read at the start is not overwritten",[w.on(),w.behind()],["new",["old draft"]])
w=world({note_id:5,name:"five",html:"draft of five",cmd_cards:[],group:"",tags:"",saved_at:"2026-01-01T00:00:00+00:00"})
w.open=false
w.check();await turn()
w.state_answer={state:"newer",rev:"r9",updated_label:"today"}
w.apply(w.state.draft);await turn()
eq("a 2.0.0 draft opens",[w.state.editId,w.html],[5,"draft of five"])
eq("it is compared with the stored note by its time",w.asked_state,[5,{rev:"",saved_at:"2026-01-01T00:00:00+00:00"}])
check("the editor says that the draft is older",/older than the stored note \(changed today\)/.test((w.elements.notesEditorDraftNotice||{}).text||""),(w.elements.notesEditorDraftNotice||{}).text)
w.saveAnswer=(list)=>list[7]&&list[7].rev==="r9"?{id:5,action:"update"}:list[7]?{id:5,action:"newer",rev:"r9",updated_label:"today"}:{id:5,action:"update"}
w.answers=[false]
eq("a save of it asks first",[await w.save(),w.asked.length,w.state.saving],[false,1,false])
check("and stores nothing when the answer is no",!w.log.some((line)=>line.startsWith("open:"))&&w.shown.length===1,[w.log,w.shown])
w.answers=[true]
check("Replace saves over exactly the version that was asked about",await w.save()===true&&(w.saved[7]||{}).rev==="r9",w.saved)
w=world({note_id:5,name:"five",html:"draft of five",cmd_cards:[],base_rev:"r1",saved_at:"2026-01-01T00:00:00+00:00"})
w.open=false
w.check();await turn()
w.apply(w.state.draft);await turn()
w.state.dirty=true
w.html="draft of five, more"
await w.store(w.payload())
eq("an autosave does not make an old draft look new",[w.disk.base_rev,w.disk.html],["r1","draft of five, more"])
w=world({note_id:5,name:"five",html:"draft of five",cmd_cards:[],saved_at:"2026-01-01T00:00:00+00:00"})
w.open=false
w.check();await turn()
w.apply(w.state.draft);await turn()
w.state.dirty=true
await w.store(w.payload())
eq("the same for a 2.0.0 draft",w.disk.base_saved_at,"2026-01-01T00:00:00+00:00")
w=world({note_id:5,name:"five",html:"draft of five",cmd_cards:[]})
w.open=false
w.check();await turn()
w.apply(w.state.draft);await turn()
w.cancel();await turn()
check("closing a draft that was only looked at keeps it",w.on()==="draft of five",w.disk)
w=world({note_id:5,name:"five",html:"draft of five",cmd_cards:[]})
w.check();await turn()
w.edit(6,"unsaved six")
w.answers=[false]
w.apply(w.state.draft);await turn()
eq("a draft is not opened over unsaved text without asking",[w.html,w.asked.length],["unsaved six",1])
w=world()
w.edit(1,"A sent","Note A")
let let_go
w.held=new Promise((resolve)=>{let_go=resolve})
w.saveAnswer={id:1,action:"update"}
const saving=w.save();await turn()
w.html="A sent and typed since"
w.asDraft();await turn()
let_go();await saving;await turn()
eq("a draft made after the save was sent survives that save",w.on(),"A sent and typed since")
w=world()
w.edit(1,"A sent","Note A")
w.held=new Promise((resolve)=>{let_go=resolve})
w.saveAnswer=new Error("disk full")
const failing=w.save();await turn()
w.html="A sent and typed since"
w.asDraft();await turn()
let_go();await failing;await turn()
eq("and a failure of that save does not put the older text over it",w.on(),"A sent and typed since")
const opened={rev:"r1",saved_at:"",name:"Note A",group:"",tags:"",content:"stored"}
const changed=(list)=>!list[0]?{id:9,action:"insert"}:(list[7]||{}).rev==="r1"?{id:1,action:"newer",rev:"r2",updated_label:"today",copy_name:"Note A (my version)"}:{id:1,action:"update"}
const normal=()=>{w=world();w.edit(1,"mine","Note A");w.state.editBase=opened;w.saveAnswer=changed}
normal();w.answers=[false]
eq("a normal edit of a note that changed meanwhile asks and stores nothing on Cancel",[await w.save(),w.asked.length,w.log.filter((name)=>name==="notes.save").length,w.state.dirty,w.open],[false,1,1,true,true])
check("it says why",/changed while you were editing/.test(w.shown.join()),w.shown)
eq("the save carries what was opened",w.saved&&w.saved[7],opened)
normal();w.answers=[true]
eq("Replace it saves over the version that was asked about",[await w.save(),w.saved[0],w.saved[7]],[true,1,{rev:"r2",saved_at:""}])
normal();w.answers=["extra"]
eq("Keep both saves a new note under the other name and opens it",[await w.save(),w.saved[0],w.saved[1],w.saved[3],w.saved.length,w.log.includes("open:9")],[true,null,"Note A (my version)","mine",7,true])
normal();w.held=new Promise((resolve)=>{let_go=resolve})
const gone=w.save();await turn();w.edit(2,"B");let_go();await gone;await turn()
eq("when that note was left before the answer, its text is kept as a draft",[w.on(),w.asked.length],["mine",0])
w=world()
w.edit(1,"failed text","Note A");w.held=new Promise((resolve)=>{let_go=resolve});w.saveAnswer=new Error("disk full")
let lost=w.save();await turn();w.edit(2,"B");let_go();await lost;await turn()
w.held=null
await w.put(1,"a new edit","Note A")
eq("a new edit does not remove the text of a failed save",[w.on(),w.behind()],["a new edit",["failed text"]])
await w.put(1,"and one more","Note A")
eq("nor does one more",[w.on(),w.behind()],["and one more",["failed text"]])
for(let i=0;i<40;i++)await w.put(i+10,"text "+i)
check("nor do many drafts of other notes",w.behind().includes("failed text")&&w.behind().length===20,w.behind())
w.edit(1,"saved","Note A");w.saveAnswer={id:1,action:"update"}
await w.save();await turn()
check("a save of that note does",!w.behind().includes("failed text")&&w.on()!=="failed text",w.behind())
w=world({note_id:5,name:"five",html:"failed five",cmd_cards:[],failed:true,base_rev:"r1",run:"old:1"})
w.open=false
w.check();await turn()
w.apply(w.state.draft);await turn()
w.state.dirty=true;w.html="failed five, more"
await w.store(w.payload())
await w.put(5,"another edit")
eq("also after it was opened again and typed in",w.behind(),["failed five, more"])
w=world()
await w.put(1,"A");await w.put(2,"B")
eq("a 2.0.0 reader of the file finds the newest draft in the old fields",[w.disk.note_id,w.disk.html,w.disk.name,Array.isArray(w.disk.cmd_cards)],[2,"B","Note 2",true])
console.log("notes_drafts: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));console.log("notes_drafts: "+passed+" passed, "+(failed+1)+" failed");process.exit(1)})
