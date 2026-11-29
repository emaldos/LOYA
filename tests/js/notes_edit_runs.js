const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(name)=>fs.readFileSync(path.join(ROOT,"UI","js","pages",name),"utf8")
const notes=read("notes.js"),pro=read("notes_pro.js"),editor=read("notes_editor.js")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
function grab(name){const start=notes.indexOf("function "+name+"(");if(start<0)return "";const ends=["\nfunction ","\nconst NOTES_"].map((mark)=>notes.indexOf(mark,start+1)).filter((at)=>at>0);return notes.slice(start,ends.length?Math.min(...ends):undefined)}
const turn=async()=>{for(let i=0;i<20;i++)await Promise.resolve()}
function world(){
const calls=[],toasts=[],log=[]
const fields={notesEditorName:"Note A",notesEditorGroup:"",notesEditorTags:""}
const w={calls,toasts,log,fields,html:"A text",open:true,stored:null}
const bridge=(name,args)=>new Promise((resolve,reject)=>{calls.push({name,args:JSON.parse(JSON.stringify(args||[])),resolve,reject})})
const names=["notesDiscardAttachments","notesDiscardPendingAttachments","notesFormOpen","notesSameEdit","notesOpenAsk","notesFreeEditor","notesDraftQueue","notesRunToken","notesDraftOf","notesDraftWrite","notesDraftStore","notesDraftClear","notesDraftClearRun","notesDraftKeep","notesDraftText","notesDraftPart","notesDraftTrim","notesDraftList","notesDraftSame","notesDraftReplaced","notesDraftTakeOver","notesDraftWork","notesDraftNotice","notesDraftAskOver","notesDraftSeq","notesExtractAttachmentIds","notesSaveNote","notesMoveAttachmentLinks","notesConfirmLeaveEditor","notesCancelEdit","notesSaveAsDraft","notesBuildDraftPayload","notesOpenNewNote","notesOpenEditNote","notesOpenNow","notesShowLoaded","notesHostStore"]
const env=new Function("document","bridgeCall","w","fields","console",`
let notesState={editId:1,editRun:1,editOrigName:"",foldRev:"r",dirty:true,saving:false,saveRun:null,draft:null,draftsKept:[],draftTimer:null,pendingAttachments:[],selectedId:1,openTabs:[]}
let notesHost=null
const NOTES_MAX_TABS=8
const NOTES_SESSION="s"
${(notes.match(/^const NOTES_DRAFTS_.*$/gm)||[]).join("\n")}
function notesEditorOpen(){return w.open}
function notesProFoldSettled(){return Promise.resolve()}
function notesProFoldFlush(){return Promise.resolve()}
function notesFocusLeave(){return false}
function notesShowError(m){w.log.push("error:"+m)}
function showToast(m,kind){w.toasts.push(m)}
function notesSerializeContent(){return w.html}
function notesCollectCmds(){return []}
function notesRefreshLists(){return Promise.resolve()}
function notesRenderGroups(){}
function notesRenderTabStrip(){}
function notesTabIndex(){return 0}
function notesBacklinkHide(){}
function notesShowEditor(show){w.open=show}
function notesOpen(id){w.log.push("open:"+id+" dirty="+notesState.dirty)}
function notesRenderViewer(note){w.log.push("view:"+note.id)}
function notesScheduleDraftSave(){w.log.push("schedule")}
function notesEditorBody(){return {querySelectorAll:()=>[]}}
function notesApplyDraft(d){w.log.push("apply")}
function notesResetEditor(id){notesState.editId=id;notesState.editRun++;notesState.dirty=false;w.log.push("reset:"+id)}
function appConfirm(){return Promise.resolve(w.answer)}
${names.map(grab).join("\n")}
return {state:notesState,save:notesSaveNote,cancel:notesCancelEdit,asDraft:notesSaveAsDraft,newNote:notesOpenNewNote,editNote:notesOpenEditNote,openNow:notesOpenNow,store:notesHostStore,discard:notesDiscardPendingAttachments,payload:notesBuildDraftPayload,draftStore:typeof notesDraftStore==="function"?notesDraftStore:null,draftClear:typeof notesDraftClear==="function"?notesDraftClear:null}
`)({getElementById:(id)=>({get value(){return fields[id]||""},set value(v){fields[id]=v},focus(){},classList:{contains:()=>!w.open}})},bridge,w,fields,{error(){}})
return Object.assign(w,env,{names:()=>calls.map((c)=>c.name),last:(name)=>calls.filter((c)=>c.name===name).pop(),
async answer_(name,value){const call=w.last(name);if(call)call.resolve(value);await turn()},
async settle(){for(let i=0;i<30;i++){calls.filter((c)=>/draft_(save|clear)/.test(c.name)&&!c.done).forEach((c)=>{c.done=true;w.stored=c.name.endsWith("save")?c.args[0]:null;c.resolve(true)});await turn()}},
openB(){env.state.editId=2;env.state.editRun++;env.state.dirty=true;w.html="B unsaved text";fields.notesEditorName="Note B";env.state.pendingAttachments=["img-of-b"];w.open=true}})
}
async function main(){
let w=world()
w.save();await turn()
w.openB()
await w.answer_("notes.save",{id:1,action:"update",fold_rev:"x"});await w.settle()
check("saved after another note was opened: its unsaved text stays unsaved",w.state.dirty===true,w.state.dirty)
check("the saved note is not opened over it",!w.log.some((l)=>l.startsWith("open:")),w.log)
eq("its attachments are not forgotten",w.state.pendingAttachments,["img-of-b"])
check("the user is told the first one was saved",w.toasts.some((t)=>/Note A/.test(t)),w.toasts)
check("and another save is possible again",w.state.saving===false&&w.state.saveRun===null)
w=world()
w.save();await turn()
w.openB()
const bDraft=w.payload()
w.state.draft=bDraft
const failing=w.last("notes.save");failing.reject(new Error("disk full"));await turn();await w.settle()
check("a failed save of A shows no error in B",!w.log.some((l)=>l.startsWith("error:")),w.log)
check("a failed save of A is told to the user",w.toasts.some((t)=>/Note A was not saved: disk full/.test(t)&&/draft/.test(t)),w.toasts)
check("B is untouched",w.state.dirty===true&&w.html==="B unsaved text"&&w.state.pendingAttachments[0]==="img-of-b")
check("B's own draft stays the current one, A's text is kept behind it",!!w.stored&&w.stored.html==="B unsaved text"&&(w.stored.kept||[]).some((d)=>d.html==="A text"&&d.note_id===1&&d.name==="Note A"),w.stored)
w=world()
w.save();await turn()
w.openB()
w.last("notes.save").reject(new Error("no"));await turn();await w.settle()
check("no other draft: A's text becomes the draft",!!w.stored&&w.stored.html==="A text",w.stored)
w.state.draft=w.stored
if(w.draftStore){w.draftStore(w.payload());await w.settle()}
check("B's autosave does not overwrite it",!!w.stored&&w.stored.html==="B unsaved text"&&(w.stored.kept||[]).some((d)=>d.html==="A text"),w.stored)
w.cancel();await w.settle()
check("when B is done A's draft comes back",!!w.stored&&w.stored.html==="A text",w.stored)
w=world()
w.save();await turn()
w.last("notes.save").reject(new Error("no"));await turn()
check("a failed save in the same edit: the error in the editor, nothing closed",w.log.includes("error:no")&&w.open&&w.state.dirty,w.log)
w=world()
w.save();await turn()
w.html="A text and more"
await w.answer_("notes.save",{id:1,action:"update",fold_rev:"r2"});await w.settle()
check("text typed while the save ran is not thrown away",w.state.dirty===true&&!w.log.some((l)=>l.startsWith("open:")),w.log)
eq("the next save goes on from the saved note",[w.state.editId,w.state.foldRev],[1,"r2"])
w=world()
w.save();await turn()
await w.answer_("notes.save",{id:1,action:"update",fold_rev:"r2"});await w.settle()
check("the normal case is unchanged",w.log.includes("open:1 dirty=false")&&w.state.pendingAttachments.length===0,w.log)
w=world()
w.html='<img data-attachment-id="shot1">'
w.state.pendingAttachments=["shot1","unused"]
w.save();await turn()
w.cancel();await turn()
const dropped=w.calls.filter((c)=>c.name==="notes.discard_pending_attachments").map((c)=>c.args[0]).flat()
check("Discard does not delete the files a waiting save needs",!dropped.includes("shot1"),dropped)
w.state.editRun++
await w.answer_("notes.save",{id:1,action:"update"});await w.settle()
const later=w.calls.filter((c)=>c.name==="notes.discard_pending_attachments").map((c)=>c.args[0]).flat()
check("what that save did not use is removed afterwards",later.includes("unused")&&!later.includes("shot1"),later)
w=world()
w.html='<img data-attachment-id="shot1">'
w.state.pendingAttachments=["shot1"]
w.save();await turn()
w.openB()
w.last("notes.save").reject(new Error("no"));await turn();await w.settle()
check("a kept draft keeps its files",!w.calls.some((c)=>c.name==="notes.discard_pending_attachments"&&c.args[0].includes("shot1")))
w=world()
let error=""
w.store("a.png","data:").catch((e)=>{error=e.message})
await turn();w.openB()
await w.answer_("notes.insert_attachment",{id:"late"})
check("a file that finishes uploading after the note was closed does not land in the next one",/closed/.test(error)&&!w.state.pendingAttachments.includes("late"),[error,w.state.pendingAttachments])
check("and does not stay behind",w.calls.some((c)=>c.name==="notes.discard_pending_attachments"&&c.args[0].includes("late")))
w=world()
w.state.dirty=false
w.editNote(5);await turn()
w.openB()
await w.answer_("notes.edit_content",{id:5,commands:[],note_name:"five",content_html:""})
check("a note that loads late does not replace what is being written",!w.log.includes("reset:5")&&w.state.editId===2,w.log)
w=world()
w.state.dirty=false
w.openNow(5);await turn()
w.openB()
await w.answer_("notes.get",{id:5})
check("a note that loads late does not close the editor",!w.log.includes("view:5")&&w.open,w.log)
w=world()
w.state.dirty=false
w.newNote();await turn()
w.openB()
await w.answer_("notes.draft_get",null)
check("a new note that comes up late does not replace what is being written",!w.log.includes("reset:null")&&w.state.editId===2,w.log)
w=world()
w.answer=false
w.newNote();await turn();await w.answer_("notes.draft_get",null)
check("New note over unsaved text asks first",!w.log.includes("reset:null"),w.log)
w=world()
w.asDraft();await turn()
w.openB()
await w.settle()
check("Save as draft that answers late does not close the next note",w.open&&w.state.dirty===true)
w=world()
w.asDraft();await turn()
w.html="A text and more"
await w.settle()
check("Save as draft does not drop what was typed since",w.open&&w.state.dirty===true)
w=world()
w.state.draft={note_id:77,name:"other",html:"x",run:"old:1"}
w.cancel();await w.settle()
check("Cancel removes only its own draft",!w.calls.some((c)=>c.name==="notes.draft_clear"),w.names())
w=world()
if(w.draftStore){w.draftStore(w.payload());w.draftClear()}
await turn()
eq("draft writes and removals never overtake each other",w.names(),["notes.draft_save"])
check("AI tags, title and tag chips only land in the note they were asked for",/if\(notesSameEdit\(run\)\)notesRenderTagSuggestions/.test(notes)&&/if\(!notesSameEdit\(run\)\)return\nnotesProState\.aiSuggest/.test(pro))
check("links, index blocks and backlinks too",(notes.match(/if\(!notesSameEdit\(run\)/g)||[]).length>=4&&/if\(!notesSameEdit\(run\)\)return\nconst link=/.test(pro)&&/textNode\.textContent\|\|""\)!==full\)return/.test(notes))
check("a picture opened for drawing belongs to the note it came from",/if\(!fig\.isConnected\|\|\(native&&!notesSameEdit\(run\)\)\)return/.test(pro))
check("paste from the menu goes to the editor it was asked in",/notesHost!==host\|\|\(\(!host\|\|host\.native\)&&!notesSameEdit\(run\)\)/.test(editor))
check("templates ask first and check late answers",/notesFreeEditor\(\(\)=>\{\nconst wanted=notesOpenAsk\(\)\nbridgeCall\("notes\.new_from_template"/.test(notes))
check("every late note answer goes through the same check",!/then\(notesRenderViewer\)/.test(notes))
console.log("notes_edit_runs: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));console.log("notes_edit_runs: "+passed+" passed, "+(failed+1)+" failed");process.exit(1)})
