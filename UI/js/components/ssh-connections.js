const LoyaSshConnections=(()=>{
const DEFAULT_PORT=22
const SCOPE_PATH="terminal"
const HOST_FIELDS=["ipv4_addresses","hostnames","host_name","ipv6_addresses"]
const RESULT_ICONS={ok:"ssh-icon-check",warn:"icon-info",error:"icon-close"}
const KEY_NOTE="The key file stays where it is. LOYA NG keeps only its path."
const KEYRING_NOTE="Kept in the OS keyring only, never in a file, a log or a command line."
const NO_KEYRING_NOTE="No OS keyring here: nothing is saved, ssh asks each time."
const PIVOT_NOTE="The scope check stays the same with or without the pivot."
const KEYS_NOTE="Enter connects, T tests, E edits, Delete removes, N adds."
const TEST_NOTE="Test runs ssh in batch mode with a 5 second timeout. It never sends a password or a passphrase."
const state={info:null,loading:null,rows:[],filter:"",selected:"",results:{},busy:{},card:null,form:null}
function ready(){return typeof bridgeCall==="function"}
function call(method,parameters){return ready()?bridgeCall("ssh."+method,parameters||[]):Promise.reject(new Error("The SSH bridge is not available."))}
function toast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function messageOf(error,fallback){
const raw=typeof ScopeGuard!=="undefined"&&ScopeGuard&&typeof ScopeGuard.cleanMessage==="function"?ScopeGuard.cleanMessage(error):String(error&&error.message!==undefined?error.message:error||"")
return raw.replace(/^(?:[A-Za-z]*Error:\s*)+/,"").trim()||fallback||"That did not work."
}
function escapeHtml(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function textOf(value){return String(value===undefined||value===null?"":value).trim()}
function destinationOf(row){
const host=textOf(row&&row.host)
const user=textOf(row&&row.user)
const port=Number(row&&row.port)||DEFAULT_PORT
return (user?user+"@":"")+host+(port!==DEFAULT_PORT?" port "+port:"")
}
function chipsOf(row){
const chips=[]
if(!row)return chips
if(row.project_uid)chips.push({kind:row.project_missing?"warn":"project",label:row.project_missing?"Project gone":"Client: "+(row.project_name||"project"),title:row.project_missing?"The linked project no longer exists. Edit the connection to pick another one.":"The session is bound to the project "+(row.project_name||"")+" and its scope."})
if(row.use_pivot)chips.push({kind:"pivot",label:"Pivot",title:"Goes through the pivot of the project."})
if(row.jump)chips.push({kind:"plain",label:"via "+row.jump,title:"Jump host (ProxyJump)"})
if(row.key_path)chips.push({kind:row.key_warning?"warn":"plain",label:"Key"+(row.passphrase_saved?" + passphrase":""),title:row.key_warning||row.key_path})
if(row.password_saved)chips.push({kind:"plain",label:"Password saved",title:"The password is in the OS keyring and is typed for you when ssh asks."})
return chips
}
function matches(row,needle){
const wanted=textOf(needle).toLowerCase()
if(!wanted)return true
return [row.name,row.host,row.user,row.jump,row.project_name,row.key_path].map((part)=>textOf(part).toLowerCase()).join(" ").includes(wanted)
}
function visibleRows(rows,needle){return (Array.isArray(rows)?rows:[]).filter((row)=>row&&matches(row,needle))}
function entryValues(value){
if(Array.isArray(value))return value.map((entry)=>entry&&typeof entry==="object"?entry.value:entry)
if(value&&typeof value==="object")return [value.value]
return value===undefined||value===null?[]:[value]
}
function hostOfRecord(record){
const fields=(record&&record.fields)||{}
for(const name of HOST_FIELDS){
const found=entryValues(fields[name]).map(textOf).find((value)=>value&&!/\s/.test(value))
if(found)return found
}
return ""
}
function hostOfUrl(value){
const found=/^[a-z][a-z0-9+.-]*:\/\/(?:[^@\/]*@)?(\[[^\]]+\]|[^:\/?#]+)/i.exec(textOf(value))
return found?found[1].replace(/^\[|\]$/g,""):""
}
function hostOfSummary(summary){
const headline=(summary&&summary.headline)||{}
return textOf(headline.ipv4)||textOf(headline.domain)||hostOfUrl(headline.url)
}
function cleanPayload(values){
const source=values||{}
const payload={name:textOf(source.name),host:textOf(source.host),port:textOf(source.port)||String(DEFAULT_PORT),user:textOf(source.user),key_path:textOf(source.key_path),jump:textOf(source.jump),use_pivot:!!source.use_pivot&&!!textOf(source.project_uid),options:Array.isArray(source.options)?source.options.map(textOf).filter(Boolean):[],project_uid:textOf(source.project_uid),target_id:textOf(source.target_id)}
if(textOf(source.id))payload.id=textOf(source.id)
if(source.password)payload.password=String(source.password)
if(source.passphrase)payload.passphrase=String(source.passphrase)
if(source.clear_password)payload.clear_password=true
if(source.clear_passphrase)payload.clear_passphrase=true
return payload
}
function validate(payload){
if(!payload.host)return "Type the host, for example 10.10.10.5"
if(/[\s\/]/.test(payload.host)||payload.host.charAt(0)==="-")return "The host is an IP address or a host name, with no spaces, slashes or options."
if(!/^\d{1,5}$/.test(payload.port)||Number(payload.port)<1||Number(payload.port)>65535)return "The port is a number from 1 to 65535."
if(payload.user&&!/^[A-Za-z0-9_][A-Za-z0-9_.$@\\-]*$/.test(payload.user))return "The user name can have letters, digits and . _ - $ @ \\ and cannot start with a dash."
if(payload.passphrase&&!payload.key_path)return "A passphrase needs a key file."
if(payload.options.includes("ipv4")&&payload.options.includes("ipv6"))return "Pick IPv4 only or IPv6 only, not both."
if(payload.options.includes("accept_new_host_key")&&payload.options.includes("no_host_key_check"))return "Pick one host key option, not both."
return ""
}
function quoteWord(word){return /^[A-Za-z0-9_@%+=:,.\/\\~-]+$/.test(word)?word:'"'+word+'"'}
function previewCommand(payload,info){
const words=["ssh"]
const known=(info&&info.options)||[]
known.forEach((option)=>{if((payload.options||[]).includes(option.id))(option.arguments||[]).forEach((word)=>words.push(word))})
if(Number(payload.port)&&Number(payload.port)!==DEFAULT_PORT)words.push("-p",String(Number(payload.port)))
if(payload.key_path)words.push("-i",payload.key_path)
if(payload.jump)words.push("-J",payload.jump)
if(payload.user)words.push("-l",payload.user)
words.push(payload.host||"host")
return words.map(quoteWord).join(" ")
}
function resultView(result){
if(!result)return {kind:"",text:""}
const kind=!result.ok?"error":result.state==="connected"?"ok":"warn"
const took=Number(result.elapsed_ms)>0?" ("+(Number(result.elapsed_ms)/1000).toFixed(1)+" s)":""
return {kind,text:textOf(result.message)+took+(result.pivot?" Went "+result.pivot+".":"")}
}
function chipHtml(chip){return '<span class="ssh-chip ssh-chip-'+escapeHtml(chip.kind)+'" title="'+escapeHtml(chip.title)+'">'+escapeHtml(chip.label)+"</span>"}
function resultHtml(view){return view&&view.text?'<div class="ssh-result ssh-result-'+escapeHtml(view.kind)+'" role="status"><i class="icon '+(RESULT_ICONS[view.kind]||"icon-info")+'"></i><span>'+escapeHtml(view.text)+"</span></div>":""}
function rowHtml(row,options){
const settings=options||{}
const busy=settings.busy||""
const disabled=busy?" disabled":""
const chips=chipsOf(row).map(chipHtml).join("")
return '<div class="ssh-row'+(settings.selected?" is-selected":"")+(busy?" is-busy":"")+'" role="option" aria-selected="'+(settings.selected?"true":"false")+'" tabindex="'+(settings.selected?"0":"-1")+'" data-id="'+escapeHtml(row.id)+'"><div class="ssh-row-main"><div class="ssh-row-top"><span class="ssh-row-name">'+escapeHtml(row.name)+'</span><code class="ssh-row-destination">'+escapeHtml(destinationOf(row))+"</code></div>"+(chips?'<div class="ssh-row-chips">'+chips+"</div>":"")+resultHtml(busy==="test"?{kind:"warn",text:"Testing..."}:settings.result)+'</div><div class="ssh-row-actions"><button type="button" class="pf-button pf-button-primary ssh-row-connect" data-act="connect" tabindex="-1"'+disabled+'><i class="icon icon-play"></i><span>'+(busy==="connect"?"Connecting...":"Connect")+'</span></button><button type="button" class="pf-icon-button" data-act="test" tabindex="-1" title="Test the connection" aria-label="Test '+escapeHtml(row.name)+'"'+disabled+'><i class="icon icon-refresh"></i></button><button type="button" class="pf-icon-button" data-act="edit" tabindex="-1" title="Edit" aria-label="Edit '+escapeHtml(row.name)+'"'+disabled+'><i class="icon icon-edit"></i></button><button type="button" class="pf-icon-button is-danger" data-act="delete" tabindex="-1" title="Delete" aria-label="Delete '+escapeHtml(row.name)+'"'+disabled+'><i class="icon icon-trash"></i></button></div></div>'
}
function listHtml(rows,view){
const settings=view||{}
const shown=visibleRows(rows,settings.filter)
if(!shown.length)return '<div class="ssh-empty"><i class="icon icon-command-line"></i><p>'+(rows&&rows.length?"No connection matches the search.":"No SSH connections yet. Add one, or use Connect over SSH on a host in a target profile.")+"</p></div>"
const selected=shown.some((row)=>row.id===settings.selected)?settings.selected:shown[0].id
return shown.map((row)=>rowHtml(row,{selected:row.id===selected,busy:(settings.busy||{})[row.id]||"",result:(settings.results||{})[row.id]||null})).join("")
}
function noticesHtml(info){
if(!info)return ""
const notices=[]
if(info.ssh===false)notices.push(info.ssh_missing||"The OpenSSH client (ssh) was not found.")
if(info.keyring===false)notices.push(NO_KEYRING_NOTE)
return notices.map((text)=>'<p class="ssh-notice"><i class="icon icon-warning"></i><span>'+escapeHtml(text)+"</span></p>").join("")
}
function nextSelection(rows,current,step){
const ids=rows.map((row)=>row.id)
if(!ids.length)return ""
const at=ids.indexOf(current)
if(step==="first")return ids[0]
if(step==="last")return ids[ids.length-1]
return ids[Math.max(0,Math.min(ids.length-1,(at<0?0:at)+step))]
}
function projectsWithTarget(projects,targetId){return (projects||[]).filter((project)=>(project.targets||[]).some((target)=>String(target.target_id)===String(targetId)))}
function describe(){
if(state.info)return Promise.resolve(state.info)
if(!state.loading)state.loading=call("describe").then((info)=>{state.info=info||{};state.loading=null;return state.info},(error)=>{state.loading=null;throw error})
return state.loading
}
function guard(run){return typeof ScopeGuard!=="undefined"&&ScopeGuard&&typeof ScopeGuard.guardCall==="function"?ScopeGuard.guardCall(SCOPE_PATH,run):Promise.resolve().then(run)}
function terminalReady(){return typeof termAddSessionTab==="function"&&typeof termShowPanelOnly==="function"}
function terminalGrid(){
if(typeof termCurrentGrid!=="function"||typeof termFocusedPane!=="function"||typeof termState==="undefined"||!termState.open)return null
try{return termCurrentGrid(termFocusedPane())}catch(_){return null}
}
function connect(row){
if(!row||!row.id)return Promise.resolve(null)
if(!terminalReady()){toast("The terminal is not available here.","error");return Promise.resolve(null)}
const grid=terminalGrid()
const emulator=typeof termEmuAvailable==="function"&&!!termEmuAvailable()
return guard(()=>call("connect",[row.id,grid?grid.cols:0,grid?grid.rows:0,emulator])).then((result)=>{
if(!result||!result.session_id)return null
termShowPanelOnly()
termAddSessionTab(result.session_id,result.shell_id,undefined,{name:result.label,cols:grid?grid.cols:0,rows:grid?grid.rows:0,rawInput:emulator,emulator,project:result.project_uid?{uid:result.project_uid,targetId:result.target_id||""}:null})
const typed=(result.autofill||[]).length?" The saved "+result.autofill.join(" and ")+" is typed for you when ssh asks.":""
toast("SSH session "+result.label+" opened."+(result.pivot?" It goes "+result.pivot+".":"")+typed,"success")
return result
})
}
function test(row,payload){return guard(()=>call("test",[row&&row.id?row.id:"",payload||null]))}
function reload(){return call("list").then((rows)=>{state.rows=Array.isArray(rows)?rows:[];return state.rows})}
function rowOf(id){return state.rows.find((row)=>row.id===id)||null}
function shownRows(){return visibleRows(state.rows,state.filter)}
function focusInList(){const active=typeof document!=="undefined"?document.activeElement:null;return !!(active&&active.closest&&active.closest(".ssh-list"))}
function render(focusRow){
const card=state.card
if(!card||!card.isOpen())return
const list=card.body.querySelector(".ssh-list")
const shown=shownRows()
if(!shown.some((row)=>row.id===state.selected))state.selected=shown.length?shown[0].id:""
list.innerHTML=listHtml(state.rows,{filter:state.filter,selected:state.selected,busy:state.busy,results:state.results})
card.body.querySelector(".ssh-notices").innerHTML=noticesHtml(state.info)
card.setSubtitle(state.rows.length?state.rows.length+" saved. One click opens a named terminal session.":"Saved SSH hosts. One click opens a named terminal session.")
if(focusRow){const row=list.querySelector(".ssh-row.is-selected");if(row)row.focus()}
}
function select(id,focusRow){state.selected=id;render(focusRow)}
function setBusy(id,kind){
const keepFocus=focusInList()
if(kind)state.busy[id]=kind
else delete state.busy[id]
render(keepFocus)
}
function runConnect(row){
if(!row||state.busy[row.id])return Promise.resolve(null)
setBusy(row.id,"connect")
return connect(row).then((result)=>{
setBusy(row.id,"")
if(result){if(state.form)state.form.close("api");if(state.card)state.card.close("api")}
return result
},(error)=>{state.results[row.id]={kind:"error",text:messageOf(error,"ssh could not start.")};setBusy(row.id,"");return null})
}
function runTest(row){
if(!row||state.busy[row.id])return Promise.resolve(null)
delete state.results[row.id]
setBusy(row.id,"test")
return test(row,null).then((result)=>{
if(result)state.results[row.id]=resultView(result)
setBusy(row.id,"")
return result
},(error)=>{state.results[row.id]={kind:"error",text:messageOf(error,"The test did not run.")};setBusy(row.id,"");return null})
}
function runDelete(row){
if(!row||typeof appConfirm!=="function")return Promise.resolve(false)
return appConfirm('Delete the SSH connection "'+row.name+'"?',{okLabel:"Delete",danger:true,bodyHtml:'<p class="ssh-confirm-note">'+escapeHtml(destinationOf(row))+". The saved password and passphrase are removed from the OS keyring. The key file is not touched.</p>"}).then((yes)=>{
if(!yes)return false
return call("delete",[row.id]).then(()=>{delete state.results[row.id];toast("SSH connection deleted.");return reload()}).then(()=>{render(true);return true},(error)=>{toast(messageOf(error,"Delete failed."),"error");return false})
})
}
function onListKey(event){
const row=event.target.closest(".ssh-row")
if(!row||event.target!==row||event.ctrlKey||event.metaKey||event.altKey)return
const current=rowOf(row.dataset.id)
const steps={ArrowDown:1,ArrowUp:-1,Home:"first",End:"last"}
if(Object.prototype.hasOwnProperty.call(steps,event.key)){event.preventDefault();select(nextSelection(shownRows(),row.dataset.id,steps[event.key]),true);return}
const key=event.key.length===1?event.key.toLowerCase():event.key
const actions={Enter:()=>runConnect(current),t:()=>runTest(current),e:()=>openForm(current),Delete:()=>runDelete(current),n:()=>openForm(null)}
if(Object.prototype.hasOwnProperty.call(actions,key)){event.preventDefault();actions[key]()}
}
function onListClick(event){
const row=event.target.closest(".ssh-row")
if(!row)return
const current=rowOf(row.dataset.id)
const button=event.target.closest("[data-act]")
if(!button){select(row.dataset.id,true);return}
state.selected=row.dataset.id
if(button.dataset.act==="connect")runConnect(current)
if(button.dataset.act==="test")runTest(current)
if(button.dataset.act==="edit")openForm(current)
if(button.dataset.act==="delete")runDelete(current)
}
function onSearchKey(event){
if(event.key==="ArrowDown"){event.preventDefault();render(true);return}
if(event.key!=="Enter")return
event.preventDefault()
const shown=shownRows()
if(shown.length)runConnect(rowOf(state.selected)||shown[0])
}
function open(options){
const settings=options||{}
if(typeof LoyaProfileCard==="undefined"){toast("The SSH connections panel is not available here.","error");return Promise.resolve(null)}
if(state.card&&state.card.isOpen())return Promise.resolve(state.card)
const root=document.createElement("div")
root.className="ssh-panel"
root.innerHTML='<div class="pf-search ssh-search"><i class="icon icon-search"></i><input type="text" aria-label="Search SSH connections" placeholder="Search by name, host, user or project..." spellcheck="false" autocomplete="off"></div><div class="ssh-notices"></div><div class="ssh-list" role="listbox" aria-label="SSH connections"><div class="ssh-empty"><p>Loading...</p></div></div><p class="ssh-keys">'+escapeHtml(KEYS_NOTE)+"</p>"
state.filter=textOf(settings.filter)
const search=root.querySelector(".ssh-search input")
search.value=state.filter
search.addEventListener("input",()=>{state.filter=search.value;render(false)})
search.addEventListener("keydown",onSearchKey)
const list=root.querySelector(".ssh-list")
list.addEventListener("keydown",onListKey)
list.addEventListener("click",onListClick)
list.addEventListener("dblclick",(event)=>{const row=event.target.closest(".ssh-row");if(row&&!event.target.closest("[data-act]"))runConnect(rowOf(row.dataset.id))})
state.card=LoyaProfileCard.open({title:"SSH connections",icon:"command-line",subtitle:"Saved SSH hosts. One click opens a named terminal session.",size:"lg",className:"ssh-card",body:root,initialFocus:".ssh-search input",closeOnBackdrop:true,actions:[{id:"cancel",label:"Close",kind:"ghost"},{id:"new",label:"New connection",icon:"add",kind:"primary"}],onClose:()=>{state.card=null},onAction:(id)=>{if(id==="new")openForm(null);return undefined}})
return Promise.all([describe().catch(()=>null),reload()]).then(()=>{render(false);return state.card},(error)=>{if(state.card)state.card.setStatus(messageOf(error,"The SSH connections could not be loaded."),"error");return state.card})
}
function fieldHtml(label,control,hint,className){return '<label class="ssh-field'+(className?" "+className:"")+'"><span class="ssh-field-label">'+escapeHtml(label)+"</span>"+control+(hint?'<span class="ssh-field-hint">'+escapeHtml(hint)+"</span>":"")+"</label>"}
function inputHtml(name,type,placeholder,maxLength,mono){return '<input class="pf-input'+(mono?" is-mono":"")+'" data-field="'+name+'" type="'+type+'" placeholder="'+escapeHtml(placeholder||"")+'" maxlength="'+maxLength+'" spellcheck="false" autocomplete="'+(type==="password"?"new-password":"off")+'">'}
function checkHtml(name,label,value){return '<label class="ssh-check"><input type="checkbox" data-check="'+name+'"'+(value?' value="'+escapeHtml(value)+'"':"")+"><span>"+escapeHtml(label)+"</span></label>"}
function formHtml(info,entry){
const keyring=!info||info.keyring!==false
const secretHint=keyring?KEYRING_NOTE:NO_KEYRING_NOTE
const options=((info&&info.options)||[]).map((option)=>checkHtml("option",option.label,option.id)).join("")
const clears=(entry&&entry.password_saved?checkHtml("clear_password","Remove the saved password"):"")+(entry&&entry.passphrase_saved?checkHtml("clear_passphrase","Remove the saved passphrase"):"")
return '<div class="ssh-form"><div class="ssh-existing"></div><div class="ssh-form-row">'+fieldHtml("Name",inputHtml("name","text","web01 as root",60))+fieldHtml("Host",inputHtml("host","text","10.10.10.5",253,true))+fieldHtml("Port",inputHtml("port","text","22",5,true),"","ssh-field-short")+fieldHtml("User",inputHtml("user","text","root",64,true))+'</div><div class="ssh-form-row">'+fieldHtml("Key file",inputHtml("key_path","text","~/.ssh/id_ed25519",1024,true),KEY_NOTE,"ssh-field-wide")+fieldHtml("Key passphrase",inputHtml("passphrase","password",entry&&entry.passphrase_saved?"Saved. Type to replace":"optional",1024),secretHint)+'</div><div class="ssh-form-row">'+fieldHtml("Password",inputHtml("password","password",entry&&entry.password_saved?"Saved. Type to replace":"optional",1024),secretHint)+fieldHtml("Jump host",inputHtml("jump","text","user@bastion:22",330,true),"Optional. ssh goes through it with ProxyJump.","ssh-field-wide")+"</div>"+(clears?'<div class="ssh-form-row ssh-clear-row">'+clears+"</div>":"")+'<div class="ssh-form-row">'+fieldHtml("Project",'<select class="pf-val-select ssh-select" data-field="project_uid"><option value="">No project</option></select>',"A linked project tags the session as Client and applies its scope.")+fieldHtml("Target profile",'<select class="pf-val-select ssh-select" data-field="target_id"><option value="">No target</option></select>')+'</div><div class="ssh-form-row ssh-pivot-row">'+checkHtml("use_pivot","Use the pivot of the project")+'<span class="ssh-field-hint">'+escapeHtml(PIVOT_NOTE)+'</span></div><fieldset class="ssh-options"><legend class="ssh-field-label">Options</legend>'+options+'</fieldset><div class="ssh-preview-box"><span class="ssh-field-label">Command</span><pre class="ssh-preview"></pre></div><div class="ssh-form-result"></div><p class="ssh-field-hint">'+escapeHtml(TEST_NOTE)+"</p></div>"
}
function fillSelect(select,items,selected){
const wanted=String(selected===undefined||selected===null?"":selected)
select.innerHTML=items.map((item)=>'<option value="'+escapeHtml(item.value)+'">'+escapeHtml(item.label)+"</option>").join("")
select.value=items.some((item)=>String(item.value)===wanted)?wanted:""
}
function readForm(root,entry){
const value=(name)=>{const node=root.querySelector('[data-field="'+name+'"]');return node?node.value:""}
const checked=(name)=>{const node=root.querySelector('[data-check="'+name+'"]');return !!(node&&node.checked)}
return cleanPayload({id:entry&&entry.id?entry.id:"",name:value("name"),host:value("host"),port:value("port"),user:value("user"),key_path:value("key_path"),jump:value("jump"),password:value("password"),passphrase:value("passphrase"),clear_password:checked("clear_password"),clear_passphrase:checked("clear_passphrase"),project_uid:value("project_uid"),target_id:value("target_id"),use_pivot:checked("use_pivot"),options:Array.from(root.querySelectorAll('[data-check="option"]')).filter((box)=>box.checked).map((box)=>box.value)})
}
function openForm(entry,prefill){
if(typeof LoyaProfileCard==="undefined")return Promise.resolve(null)
if(state.form&&state.form.isOpen())state.form.close("api")
const start=Object.assign({port:DEFAULT_PORT,options:[]},prefill||{},entry||{})
return Promise.all([describe().catch(()=>({})),ready()?bridgeCall("projects.binding_options").catch(()=>null):Promise.resolve(null)]).then(([info,binding])=>{
const projects=((binding&&binding.projects)||[]).filter((project)=>project&&project.uid&&(!project.archived||project.uid===start.project_uid))
if(!entry&&!start.project_uid&&start.target_id){const linked=projectsWithTarget(projects,start.target_id);if(linked.length===1)start.project_uid=linked[0].uid}
const root=document.createElement("div")
root.innerHTML=formHtml(info,entry)
const node=(name)=>root.querySelector('[data-field="'+name+'"]')
;["name","host","port","user","key_path","jump"].forEach((name)=>{node(name).value=start[name]===undefined||start[name]===null?"":String(start[name])})
root.querySelectorAll('[data-check="option"]').forEach((box)=>{box.checked=(start.options||[]).includes(box.value)})
const pivot=root.querySelector('[data-check="use_pivot"]')
pivot.checked=!!start.use_pivot
const keyring=info.keyring!==false
;["password","passphrase"].forEach((name)=>{node(name).disabled=!keyring})
const projectSelect=node("project_uid"),targetSelect=node("target_id")
const targetsOf=(uid)=>{
const project=projects.find((item)=>item.uid===uid)
const targets=project?(project.targets||[]).map((target)=>({value:target.target_id,label:target.name||target.target_id})):[]
if(start.target_id&&!targets.some((target)=>String(target.value)===String(start.target_id)))targets.push({value:start.target_id,label:start.target_name||"Target "+start.target_id})
return [{value:"",label:"No target"}].concat(targets)
}
fillSelect(projectSelect,[{value:"",label:"No project"}].concat(projects.map((project)=>({value:project.uid,label:project.name}))),start.project_uid)
fillSelect(targetSelect,targetsOf(projectSelect.value),start.target_id)
const result=root.querySelector(".ssh-form-result")
const preview=root.querySelector(".ssh-preview")
const existing=root.querySelector(".ssh-existing")
const known=(prefill&&prefill.existing)||[]
const show=(view)=>{result.innerHTML=resultHtml(view)}
if(known.length)existing.innerHTML='<p class="ssh-field-hint">Already saved for this host:</p>'+known.map((row)=>'<button type="button" class="pf-button ssh-existing-row" data-existing="'+escapeHtml(row.id)+'"><i class="icon icon-play"></i><span>'+escapeHtml(row.name)+" ("+escapeHtml(destinationOf(row))+")</span></button>").join("")
existing.addEventListener("click",(event)=>{
const button=event.target.closest("[data-existing]")
const row=button?known.find((item)=>item.id===button.dataset.existing):null
if(row)connect(row).then((done)=>{if(done&&state.form)state.form.close("api")},(error)=>show({kind:"error",text:messageOf(error,"ssh could not start.")}))
})
const sync=()=>{
const hasProject=!!projectSelect.value
pivot.disabled=!hasProject
if(!hasProject)pivot.checked=false
pivot.closest(".ssh-check").classList.toggle("is-off",!hasProject)
preview.textContent=previewCommand(readForm(root,entry),info)
}
root.addEventListener("input",sync)
root.addEventListener("change",(event)=>{if(event.target===projectSelect)fillSelect(targetSelect,targetsOf(projectSelect.value),start.target_id);sync()})
sync()
if(typeof uiSelectEnhanceIn==="function")uiSelectEnhanceIn(root)
let card=null
const checkedPayload=()=>{
const payload=readForm(root,entry)
const problem=validate(payload)
if(problem){show({kind:"error",text:problem});return null}
return payload
}
const afterSave=(saved,thenConnect)=>{
if(!thenConnect)return saved
if(state.card&&state.card.isOpen())return runConnect(saved)
return connect(saved).catch((error)=>{toast(messageOf(error,"ssh could not start."),"error");return null})
}
const save=(thenConnect)=>{
const payload=checkedPayload()
if(!payload)return null
card.setBusy(true)
return call("save",[payload]).then((saved)=>{
card.setBusy(false)
state.selected=saved.id
;(saved.notices||[]).forEach((text)=>toast(text,"warning"))
toast(entry?"SSH connection saved.":"SSH connection added.","success")
card.close("api")
return reload().then(()=>{render(true);return afterSave(saved,thenConnect)})
},(error)=>{card.setBusy(false);show({kind:"error",text:messageOf(error,"The connection could not be saved.")});return null})
}
const runFormTest=()=>{
const payload=checkedPayload()
if(!payload)return null
show({kind:"warn",text:"Testing..."})
card.setBusy(true)
return test(null,payload).then((outcome)=>{card.setBusy(false);show(outcome?resultView(outcome):{kind:"warn",text:"The test was cancelled."})},(error)=>{card.setBusy(false);show({kind:"error",text:messageOf(error,"The test did not run.")})})
}
root.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&event.target&&event.target.tagName==="INPUT"&&event.target.type!=="checkbox"){event.preventDefault();save(event.ctrlKey||event.metaKey)}})
card=LoyaProfileCard.open({title:entry?"Edit SSH connection":"New SSH connection",icon:"command-line",subtitle:entry?entry.name:(start.target_name?"For "+start.target_name:""),size:"lg",className:"ssh-card ssh-form-card",body:root,initialFocus:start.host?'[data-field="user"]':'[data-field="name"]',closeOnBackdrop:false,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"test",label:"Test",icon:"refresh",kind:"ghost"},{id:"save",label:"Save",icon:"save",kind:"ghost"},{id:"save-connect",label:"Save and connect",icon:"play",kind:"primary"}],onClose:()=>{if(state.form===card)state.form=null},onAction:(id)=>{if(id==="test")runFormTest();if(id==="save")save(false);if(id==="save-connect")save(true);return undefined}})
state.form=card
return card
})
}
function fromProfile(source){
const found=source||{}
const host=textOf(found.host)
if(!ready())return Promise.resolve(null)
return call("prefill",[textOf(found.targetId),host,textOf(found.projectUid)]).then((prefill)=>{
if(host&&!prefill.host)toast("That host value cannot be used for ssh: "+host,"warning")
return openForm(null,Object.assign({},prefill,{name:textOf(found.name).slice(0,60),target_name:textOf(found.targetName||found.name)}))
},(error)=>{toast(messageOf(error,"The SSH connection could not be prepared."),"error");return null})
}
function fromSummary(summary){return fromProfile({targetId:summary&&summary.id,name:summary&&summary.name,targetName:summary&&summary.name,host:hostOfSummary(summary)})}
function fromRecord(targetId,targetName,record,title){return fromProfile({targetId,targetName,name:/^Untitled /.test(textOf(title))?hostOfRecord(record):textOf(title)||hostOfRecord(record),host:hostOfRecord(record)})}
return {open,openForm,connect,fromProfile,fromSummary,fromRecord,destinationOf,chipsOf,matches,visibleRows,hostOfRecord,hostOfSummary,hostOfUrl,cleanPayload,validate,previewCommand,resultView,rowHtml,listHtml,noticesHtml,nextSelection,projectsWithTarget,_state:state}
})()
if(typeof window!=="undefined")window.LoyaSshConnections=LoyaSshConnections
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaSshConnections}
