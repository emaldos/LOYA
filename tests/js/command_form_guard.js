const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail).slice(0,300)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
const turn=async()=>{for(let i=0;i<60;i++)await Promise.resolve()}
const Elements=require(path.join(ROOT,"UI","js","components","elements.js"))
global.LoyaElements=Elements
const {LoyaCommandText}=require(path.join(ROOT,"UI","js","components","command-editor.js"))
const NotesEd=require(path.join(ROOT,"UI","js","pages","notes_editor_core.js"))
const formSource=read("UI","js","components","command-form.js"),app=read("UI","js","app.js"),notes=read("UI","js","pages","notes.js")
function element(id){
const listeners={},classes=new Set(),made=new Map()
const own={id,value:"",textContent:"",innerHTML:"",disabled:false,readOnly:false,hidden:false,dataset:{},style:{setProperty(){}},children:[],attributes:{},tabIndex:0,
classList:{add:(name)=>classes.add(name),remove:(name)=>classes.delete(name),toggle(name,on){if(on)classes.add(name);else classes.delete(name)},contains:(name)=>classes.has(name)},
setAttribute(name,value){own.attributes[name]=value},getAttribute:(name)=>own.attributes[name],
addEventListener(name,fn){(listeners[name]=listeners[name]||[]).push(fn)},removeEventListener(){},
fire(name,event){(listeners[name]||[]).forEach((fn)=>fn(Object.assign({preventDefault(){},stopPropagation(){}},event||{})))},
querySelector(selector){if(!made.has(selector))made.set(selector,element(selector.replace("#","")));return made.get(selector)},
querySelectorAll(selector){return selector.startsWith("button,input")?["#cmdFormSave","#cmdFormCancel","#cmdFormX","#cmdFormTitle"].map((name)=>own.querySelector(name)):[]},
appendChild(node){own.children.push(node);own.firstChild=own.children[0];return node},contains:()=>true,remove(){own.removed=true},focus(){},closest:()=>element("field"),scrollIntoView(){},getBoundingClientRect:()=>({left:0,top:0,bottom:0})}
return own
}
function world(){
const w={asked:[],answers:[],toasts:[],pages:[],boxes:[],observers:[],order:[]}
const overlay=element("lockOverlay");overlay.classList.add("hidden")
const page={dataset:{page:"notes"}}
let text=""
const document={activeElement:null,body:element("body"),createElement(){const made=element("new");w.boxes.push(made);return made},createTextNode:(value)=>({nodeType:3,nodeValue:value}),getElementById:(id)=>id==="lockOverlay"?overlay:null,querySelector:(selector)=>selector===".page.active"?page:null,querySelectorAll:()=>[],addEventListener(){},removeEventListener(){},contains:()=>true,dispatchEvent(){}}
const editor={input:element("input"),root:element("root"),get text(){return text},get spans(){return []},explained:[],value:()=>text,load(value){text=value},focus(){},insert(){},apply(){}}
editor.root.offsetHeight=1
const keys=[]
const window={addEventListener(name,fn){if(name==="keydown")keys.push(fn)},removeEventListener(name,fn){if(keys.includes(fn))keys.splice(keys.indexOf(fn),1)}}
class Observer{constructor(fn){this.fn=fn;w.observers.push(this)}observe(){}}
const Editor={create(_host,options){text=options.value;w.editorOptions=options;return editor}}
const source=formSource+"\n"+app.slice(app.indexOf("function goToPage("),app.indexOf("function initTitlebarVersion("))+"\nreturn {Form:LoyaCommandForm,goToPage}"
const api=new Function("document","window","LoyaCommandText","LoyaCommandEditor","LoyaElements","NotesEd","module","requestAnimationFrame","cancelAnimationFrame","bridgeCall","showToast","appConfirm","MutationObserver","PAGE_ALIASES","pagesLoaded","ensurePageLoaded","CustomEvent",source)(document,window,LoyaCommandText,Editor,Elements,NotesEd,undefined,()=>1,()=>{},()=>Promise.resolve(null),(message)=>w.toasts.push(message),(message,options)=>{w.asked.push([message,options]);return w.ask?w.ask:Promise.resolve(w.answers.shift())},Observer,{},{},(key)=>{w.pages.push(key);page.dataset.page=key;return Promise.resolve()},class{})
return Object.assign(w,api,{editor,page,keys,
type(value){text=value},text:()=>text,
get box(){return w.boxes[w.boxes.length-1]},
part:(id)=>w.boxes.filter((box)=>/role/.test(Object.keys(box.attributes).join()))[w.boxes.filter((box)=>/role/.test(Object.keys(box.attributes).join())).length-1].querySelector("#"+id),
save:()=>api.Form.current?api.Form.current.save():Promise.resolve("no form"),
closeForm:()=>api.Form.current?api.Form.current.close():Promise.resolve("no form"),
leaveForm:()=>api.Form.leave?api.Form.leave():Promise.resolve("no leave"),
lock(on){overlay.classList.toggle("hidden",!on);w.observers.forEach((observer)=>observer.fn())},
form(options){return api.Form.open(Object.assign({title:"t",saveLabel:"Insert",values:{command:"id"},onSave(data){w.order.push("saved "+data.command);return true},onClose(saved){w.order.push("closed "+saved)}},options||{}))}})
}
async function main(){
let w=world()
w.form();w.type("changed");w.answers=["no"]
w.goToPage("targets");await turn()
eq("changing the page with a changed form asks first",[w.asked.length,w.pages,w.Form.isOpen()],[1,[],true])
eq("Save, Discard or Stay",w.asked.map((item)=>[item[1].okLabel,item[1].extraLabel,item[1].cancelLabel]),[["Insert","Discard","Stay"]])
w.answers=["extra"];w.goToPage("targets");await turn()
eq("Discard closes the form and goes on",[w.pages,w.Form.isOpen(),w.order],[["targets"],false,["closed false"]])
w=world()
w.form();w.type("changed");w.answers=[true];w.goToPage("targets");await turn()
eq("Save saves and goes on",[w.pages,w.order],[["targets"],["saved changed","closed true"]])
w=world()
w.form();w.goToPage("targets");await turn()
eq("an unchanged form closes without a question",[w.asked.length,w.pages,w.Form.isOpen()],[0,["targets"],false])
w=world()
w.form();w.type("changed");w.goToPage("notes");await turn()
eq("the page that is shown already is no change",[w.asked.length,w.pages,w.Form.isOpen()],[0,["notes"],true])
w=world()
w.form();w.type("first");w.answers=["no"];w.form({values:{command:"second"}});await turn()
eq("a second form does not throw the text of the first away",[w.text(),w.asked.length],["first",1])
w=world()
let where="The note is not open any more."
w.form({gone:()=>where});w.type("changed")
eq("a save for a note that is not open any more fails",[await w.save(),w.order,w.Form.isOpen(),w.part("cmdFormErrorAll").textContent],[false,[],true,where])
where=""
eq("and works when it is open again",[await w.save(),w.order],[true,["saved changed","closed true"]])
w=world()
let release
w.form({onSave:()=>new Promise((resolve)=>{release=resolve})});w.type("changed")
const saving=w.save();await turn()
eq("while it saves nothing can be changed",[w.editor.input.readOnly,w.part("cmdFormTitle").disabled,w.part("cmdFormCancel").disabled,w.part("cmdFormSave").textContent],[true,true,true,"Saving..."])
w.editorOptions.onMenu({})
const closing=w.closeForm();await turn()
eq("and Discard is not offered for something that is being written",[w.asked.length,w.Form.isOpen()],[0,true])
release(true);await saving
eq("closing waits for the answer of the save",[await closing,w.Form.isOpen(),w.order],[true,false,["closed true"]])
w=world()
let refuse
w.form({onSave:()=>new Promise((resolve,reject)=>{refuse=reject})});w.type("changed")
const failing=w.save();await turn()
w.answers=["no"]
const leaving=w.leaveForm();await turn()
refuse(new Error("disk full"));await failing;await turn()
eq("a save that failed gives the fields back and then asks",[w.editor.input.readOnly,w.part("cmdFormTitle").disabled,w.part("cmdFormSave").textContent,w.part("cmdFormErrorAll").textContent,w.asked.length,await leaving],[false,false,"Insert","disk full",1,false])
w=world()
w.form();w.type("written before the lock")
w.lock(true);await turn()
eq("a lock closes the form, without a question and without moving the focus",[w.Form.isOpen(),w.asked.length,w.order],[false,0,[]])
w.lock(false);await turn()
check("unlocking brings it back as it was",w.Form.isOpen()&&w.text()==="written before the lock",[w.Form.isOpen(),w.text()])
check("and says so",w.toasts.some((message)=>/before the lock/.test(message)),w.toasts)
if(w.Form.isOpen()){
check("it still counts as unsaved",w.Form.current.dirty()===true)
eq("and can be saved",[await w.save(),w.order],[true,["saved written before the lock","closed true"]])
}
w=world()
w.form();w.lock(true);w.lock(false);await turn()
eq("a form without changes is just closed by a lock",[w.Form.isOpen(),w.toasts.length],[false,0])
w=world()
w.form({gone:()=>w.away?"not open any more":""});w.type("mine")
w.lock(true);w.away=true;w.lock(false);await turn()
eq("when its note is gone after the lock the text is still shown, with the reason",[w.Form.isOpen(),w.text(),w.Form.isOpen()&&w.part("cmdFormErrorAll").textContent],[true,"mine","not open any more"])
w=world()
w.form({onSave:()=>new Promise((resolve)=>{release=resolve})});w.type("sent")
w.save();await turn()
w.lock(true);w.lock(false);release(true);await turn()
eq("a save that ended during the lock does not come back",[w.Form.isOpen(),w.toasts.length],[false,0])
w=world()
w.form({onSave:()=>new Promise((resolve,reject)=>{refuse=reject})});w.type("sent")
w.save();await turn()
w.lock(true);refuse(new Error("locked"));await turn();w.lock(false);await turn()
eq("a save the lock refused comes back",[w.Form.isOpen(),w.text()],[true,"sent"])
check("opening or leaving a note asks the form first",["notesOpen","notesFreeEditor","notesConfirmLeaveEditor"].every((name)=>new RegExp("function "+name+"\\([a-z]*\\)\\{\\nif\\(notesFormOpen\\(\\)\\)").test(notes)))
check("Insert and Save look whether the note, the report field and the block are still there",/if\(gone\(\)\)throw new Error\(gone\(\)\)\nnotesHostActivate\(host\)/.test(notes)&&/if\(!shown\)throw new Error/.test(notes)&&/notesSameEdit\(run\)\?"":/.test(notes)&&/notesHosts\.includes\(host\)&&host\.body\.isConnected/.test(notes))
check("and the place is not focused when it is gone",/onClose:\(saved\)=>\{\nif\(gone\(\)\)return/.test(notes))
console.log("command_form_guard: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));console.log("command_form_guard: "+passed+" passed, "+(failed+1)+" failed");process.exit(1)})
