const PF_PICKER_LIMIT=300
const PF_PICKER_SHORT=820
function pfPickerKnown(){
const known=(pfPortsMeta.known||[]).slice()
;(pfFormDoc().ports||[]).forEach((port)=>{if(!known.some((item)=>Number(item.port)===Number(port.port)&&item.protocol===port.protocol))known.push({port:Number(port.port),protocol:port.protocol,service:port.service||"",builtin:true,seen:true})})
return known
}
function pfPickerIsShort(height){return Number(height)>0&&Number(height)<PF_PICKER_SHORT}
function pfPortsPickerOpen(options){
const settings=options||{}
const hosts=pfPortsHosts()
const state={hostId:String(settings.hostId||""),query:"",protocol:"all",group:"",tab:"known",selection:[],page:0,limit:PF_PICKER_LIMIT,anchor:-1,remember:true,customProtocol:"tcp",changed:false}
const doc=pfFormDoc()
const editPort=settings.editPortId?(doc.ports||[]).find((port)=>port.id===settings.editPortId):null
if(editPort){state.hostId=String(editPort.host_id||"");state.selection=[{port:Number(editPort.port),protocol:editPort.protocol,service:editPort.service||"",status:editPort.status,custom:false}]}
const hostLabel=()=>{if(!state.hostId)return settings.hostLabel||pfFormTargetName();const host=hosts.find((item)=>item.id===state.hostId);return host?host.label:settings.hostLabel||"host"}
const onHost=()=>new Map((pfFormDoc().ports||[]).filter((port)=>String(port.host_id||"")===state.hostId).map((port)=>[ppKey(port.port,port.protocol,""),port]))
const selectedKey=(item)=>ppKey(item.port,item.protocol,"")
const isSelected=(item)=>state.selection.some((chosen)=>selectedKey(chosen)===selectedKey(item))
const statuses=()=>pfPortsStatuses()
const body=document.createElement("div")
body.className="pf-pp"
body.innerHTML='<div class="pf-pp-quick"><input type="text" class="pf-input is-mono pf-pp-quick-input" aria-label="Type ports to add" placeholder="22, 80, 443, 8000-8010, 53/udp, 3389/tcp rdp" spellcheck="false" autocomplete="off"><button type="button" class="pf-button pf-pp-quick-add">Add</button>'+(settings.allowHostChoice&&hosts.length&&!editPort?'<label class="pf-pp-host"><span>Host</span><select class="pf-select pf-pp-host-select"><option value="">Profile level</option>'+hosts.map((host)=>'<option value="'+pfEsc(host.id)+'">'+pfEsc(host.label)+'</option>').join("")+'</select></label>':"")+'<p class="pf-field-message pf-pp-quick-message" role="alert"></p></div><div class="pf-segment pf-pp-tabs" role="tablist" aria-label="Panes"><button type="button" role="tab" data-pane="known">Known ports</button><button type="button" role="tab" data-pane="selected">Selected</button></div><div class="pf-pp-panes"><section class="pf-pp-known" aria-label="Known ports"><div class="pf-pp-tools"><div class="pf-search"><i class="icon icon-search"></i><input type="text" class="pf-pp-search" aria-label="Search known ports" placeholder="Service or port number" spellcheck="false" autocomplete="off"></div><div class="pf-segment pf-pp-proto" role="radiogroup" aria-label="Protocol"><button type="button" role="radio" data-proto="all">All</button><button type="button" role="radio" data-proto="tcp">TCP</button><button type="button" role="radio" data-proto="udp">UDP</button></div></div><div class="pf-pp-groups" role="group" aria-label="Groups"></div><div class="pf-pp-list-head"><span class="pf-pp-list-count"></span><button type="button" class="pf-link pf-pp-all">Select all shown</button></div><ul class="pf-pp-list" role="listbox" aria-multiselectable="true" aria-label="Known ports" tabindex="0"></ul><div class="pf-pp-custom"><button type="button" class="pf-pp-custom-title" aria-expanded="true"><i class="icon icon-caret-down"></i><span>Custom port</span></button><div class="pf-pp-custom-row"><input type="text" class="pf-input is-mono pf-pp-c-port" inputmode="numeric" aria-label="Port number" placeholder="Port" maxlength="5"><div class="pf-segment pf-pp-c-proto" role="radiogroup" aria-label="Custom port protocol"><button type="button" role="radio" data-cproto="tcp">TCP</button><button type="button" role="radio" data-cproto="udp">UDP</button><button type="button" role="radio" data-cproto="sctp">SCTP</button></div><input type="text" class="pf-input pf-pp-c-service" aria-label="Service name" placeholder="Service name" maxlength="120" spellcheck="false"></div><div class="pf-pp-custom-row"><input type="text" class="pf-input pf-pp-c-product" aria-label="Product" placeholder="Product" maxlength="120" spellcheck="false"><input type="text" class="pf-input pf-pp-c-version" aria-label="Version" placeholder="Version" maxlength="300" spellcheck="false"><select class="pf-select pf-pp-c-status" aria-label="Status of the custom port"></select></div><div class="pf-pp-custom-row"><label class="pf-switch"><input type="checkbox" class="pf-pp-c-remember" checked><span class="pf-switch-track" aria-hidden="true"></span><span>Remember this port</span></label><button type="button" class="pf-button pf-pp-c-add"><i class="icon icon-add"></i><span>Add</span></button></div><p class="pf-field-message pf-pp-c-message" role="alert"></p></div></section><section class="pf-pp-selected" aria-label="Selected ports"><div class="pf-pp-selected-head"><span class="pf-pp-selected-count"></span><button type="button" class="pf-link pf-pp-clear">Clear</button></div><div class="pf-pp-bulk"><span>Status for all</span><select class="pf-select pf-pp-bulk-status" aria-label="Status for all selected ports"></select><button type="button" class="pf-button pf-pp-bulk-apply">Apply</button></div><ul class="pf-pp-chosen" aria-label="Selected ports"></ul><div class="pf-pp-pager"></div></section></div>'
function setCustomOpen(open){const custom=body.querySelector(".pf-pp-custom");custom.classList.toggle("is-collapsed",!open);custom.querySelector(".pf-pp-custom-title").setAttribute("aria-expanded",open?"true":"false");if(open)custom.querySelector(".pf-pp-c-port").focus()}
const short=pfPickerIsShort(typeof window!=="undefined"?window.innerHeight:0)
if(short){body.classList.add("is-short");body.querySelector(".pf-pp-custom").classList.add("is-collapsed");body.querySelector(".pf-pp-custom-title").setAttribute("aria-expanded","false")}
const card=LoyaProfileCard.open({title:"Ports for "+hostLabel(),subtitle:"",icon:"plug",size:"xl",className:"pf-pp-card",body,initialFocus:editPort?".pf-pp-chosen input":".pf-pp-quick-input",actions:[{id:"statuses",label:"Manage statuses",kind:"link"},{id:"cancel",label:"Cancel",kind:"ghost"},{id:"apply",label:editPort?"Save port":"Add ports",kind:"primary",disabled:!editPort}],onAction:(id)=>{if(id==="apply")apply();if(id==="statuses")pfPortsStatusesOpen(()=>{renderStatusSelects();renderSelected();renderKnown()})},onBeforeClose:(reason)=>reason==="action"||reason==="api"||!state.changed||appConfirm("Close without adding the selected ports?",{okLabel:"Close"})})
if(short&&card&&card.root)card.root.classList.add("is-short")
let pager=null
function statusOptions(selected){return statuses().map((status)=>'<option value="'+pfEsc(status.id)+'"'+(status.id===selected?" selected":"")+'>'+pfEsc(status.label)+'</option>').join("")}
function renderStatusSelects(){body.querySelector(".pf-pp-c-status").innerHTML=statusOptions("open");body.querySelector(".pf-pp-bulk-status").innerHTML=statusOptions("open")}
function renderSegments(){
body.querySelectorAll("[data-proto]").forEach((button)=>{const on=button.dataset.proto===state.protocol;button.setAttribute("aria-checked",String(on));button.classList.toggle("is-on",on)})
body.querySelectorAll("[data-cproto]").forEach((button)=>{const on=button.dataset.cproto===state.customProtocol;button.setAttribute("aria-checked",String(on));button.classList.toggle("is-on",on)})
body.querySelectorAll("[data-pane]").forEach((button)=>{const on=button.dataset.pane===state.tab;button.setAttribute("aria-selected",String(on));button.classList.toggle("is-on",on)})
body.classList.toggle("show-selected",state.tab==="selected")
body.querySelector('[data-pane="selected"]').textContent="Selected "+state.selection.length
}
function shownKnown(){return ppFilterKnown(pfPickerKnown(),{query:state.query,protocol:state.protocol,group:state.group})}
function renderKnown(){
const known=pfPickerKnown()
body.querySelector(".pf-pp-groups").innerHTML=PP_GROUPS.filter((group)=>group.id!=="mine"||known.some((item)=>item.builtin===false)).map((group)=>'<button type="button" class="pf-chip'+(state.group===group.id?" is-on":"")+'" data-group="'+group.id+'" aria-pressed="'+(state.group===group.id)+'">'+pfEsc(group.label)+'</button>').join("")
const shown=shownKnown(),here=onHost()
body.querySelector(".pf-pp-list-count").textContent=LoyaProfileValues.plural(shown.length,"port")+(shown.length>state.limit?", showing "+state.limit:"")
body.querySelector(".pf-pp-list").innerHTML=shown.slice(0,state.limit).map((item,index)=>{const existing=here.get(selectedKey(item)),on=isSelected(item);return '<li class="pf-pp-row'+(on?" is-on":"")+(existing?" is-existing":"")+'" role="option" aria-selected="'+on+'" data-index="'+index+'"><span class="pf-check" aria-hidden="true"><i class="icon icon-check"></i></span><span class="pf-pp-port">'+pfEsc(ppLabel(item))+'</span><span class="pf-pp-service">'+pfEsc(item.service||"")+'</span><span class="pf-pp-note">'+(existing?"on host, "+pfEsc(ppStatusLabel(statuses(),existing.status).toLowerCase()):item.builtin===false?"mine":"")+'</span></li>'}).join("")+(shown.length>state.limit?'<li class="pf-pp-more"><button type="button" class="pf-link pf-pp-more-button">Show '+Math.min(PF_PICKER_LIMIT,shown.length-state.limit)+' more</button></li>':"")+(!shown.length?'<li class="pf-pp-none">No known port matches. Add it as a custom port below.</li>':"")
}
function counts(){return editPort?{added:0,updated:1}:ppSelectionCounts(pfFormDoc().ports||[],state.selection,state.hostId)}
function renderSelected(){
const list=body.querySelector(".pf-pp-chosen"),slice=LoyaPager.slice(state.selection,state.page,50)
state.page=slice.page
body.querySelector(".pf-pp-selected-count").textContent="Selected ("+LoyaProfileValues.formatCount(state.selection.length)+")"
list.innerHTML=slice.rows.length?slice.rows.map((item)=>{const index=state.selection.indexOf(item);return '<li class="pf-pp-chosen-row" data-chosen="'+index+'"><span class="pf-pp-port">'+pfEsc(ppLabel(item))+'</span><input type="text" class="pf-input pf-pp-chosen-service" value="'+pfEsc(item.service||"")+'" maxlength="120" aria-label="Service for '+pfEsc(ppLabel(item))+'" spellcheck="false">'+pfStatusChipHtml(statuses(),item.status||"open")+(editPort?"":'<button type="button" class="pf-icon-button" data-unpick aria-label="Remove '+pfEsc(ppLabel(item))+'"><i class="icon icon-close"></i></button>')+'</li>'}).join(""):'<li class="pf-pp-none">Tick known ports, type them above, or add a custom port.</li>'
const pagerBox=body.querySelector(".pf-pp-pager")
pagerBox.classList.toggle("is-hidden",state.selection.length<=50)
if(state.selection.length>50){if(!pager)pager=LoyaPager.create(pagerBox,{onPage:(page)=>{state.page=page;renderSelected()}});pager.update({page:slice.page,pages:slice.pages,label:LoyaProfileValues.plural(state.selection.length,"port")})}
const total=counts()
card.setStatus(LoyaProfileValues.formatCount(total.added)+" new, "+LoyaProfileValues.formatCount(total.updated)+" updated")
card.setAction("apply",{label:editPort?"Save port":total.added?"Add "+LoyaProfileValues.plural(total.added,"port"):"Save ports",disabled:!editPort&&!total.added&&!total.updated})
card.setSubtitle(LoyaProfileValues.formatCount(onHost().size)+" on this "+(state.hostId?"host":"profile"))
renderSegments()
}
function pick(items){
const here=onHost()
let added=0
items.forEach((item)=>{if(isSelected(item))return;const existing=here.get(selectedKey(item));state.selection.push({port:Number(item.port),protocol:item.protocol,service:item.service||(existing&&existing.service)||ppServiceFor(pfPickerKnown(),item.port,item.protocol),status:item.status||(existing?existing.status:body.querySelector(".pf-pp-bulk-status").value||"open"),custom:!!item.custom,product:item.product||"",version:item.version||"",remember:!!item.remember});added++})
if(added)state.changed=true
return added
}
function unpick(item){state.selection=state.selection.filter((chosen)=>selectedKey(chosen)!==selectedKey(item));state.changed=true}
function quickAdd(){
const input=body.querySelector(".pf-pp-quick-input"),message=body.querySelector(".pf-pp-quick-message")
const parsed=ppParseQuick(input.value)
const go=()=>{const added=pick(parsed.items);input.value=parsed.invalid.join(", ");message.textContent=parsed.invalid.length?"Not a port: "+parsed.invalid.slice(0,5).join(", "):added?"":parsed.items.length?"Already selected":"";renderKnown();renderSelected()}
if(!parsed.items.length&&!parsed.invalid.length)return
if(parsed.rangeSize>1024){appConfirm("Add "+LoyaProfileValues.formatCount(parsed.items.length)+" ports from the ranges?",{okLabel:"Add them"}).then((yes)=>{if(yes)go()});return}
go()
}
function customAdd(){
const message=body.querySelector(".pf-pp-c-message")
const item={port:body.querySelector(".pf-pp-c-port").value.trim(),protocol:state.customProtocol,service:body.querySelector(".pf-pp-c-service").value.trim(),product:body.querySelector(".pf-pp-c-product").value.trim(),version:body.querySelector(".pf-pp-c-version").value.trim(),status:body.querySelector(".pf-pp-c-status").value,custom:true,remember:body.querySelector(".pf-pp-c-remember").checked}
const problem=ppValidateCustom(item,state.selection)
message.textContent=problem
if(problem)return
item.port=Number(item.port)
pick([item])
;["port","service","product","version"].forEach((key)=>{body.querySelector(".pf-pp-c-"+key).value=""})
renderKnown()
renderSelected()
body.querySelector(".pf-pp-c-port").focus()
}
function apply(){
const docNow=pfFormDoc()
const host=hosts.find((item)=>item.id===state.hostId)
if(editPort){
const item=state.selection[0],port=(docNow.ports||[]).find((entry)=>entry.id===editPort.id)
if(port&&item){if(item.status!==port.status)ppSetStatus(port,item.status);if((item.service||"")!==(port.service||"")){port.service=item.service.slice(0,120);ppMarkManual(port,"service")}}
}else{
const result=ppApplySelection(docNow.ports||[],state.selection,{hostId:state.hostId,hostAddress:host?host.address:""})
result.ports.forEach((port)=>{const custom=state.selection.find((item)=>item.custom&&Number(item.port)===Number(port.port)&&item.protocol===port.protocol);if(custom&&port.source==="manual"&&!port.product&&!port.version){port.product=custom.product.slice(0,120);port.version=custom.version.slice(0,300)}})
docNow.ports=result.ports
const remember=state.selection.filter((item)=>item.custom&&item.remember).map((item)=>({port:Number(item.port),protocol:item.protocol,service:item.service}))
if(remember.length&&typeof bridgeCall==="function")bridgeCall("profiles.add_known_ports",[remember]).then((known)=>{if(Array.isArray(known))pfPortsMeta.known=known}).catch(()=>pfFormNotify("Could not remember the custom ports","error"))
}
pfFormChanged()
card.close("action")
if(typeof settings.onDone==="function")settings.onDone()
}
body.addEventListener("click",(event)=>{
const target=event.target
const proto=target.closest("[data-proto]")
if(proto){state.protocol=proto.dataset.proto;renderSegments();renderKnown();return}
const cproto=target.closest("[data-cproto]")
if(cproto){state.customProtocol=cproto.dataset.cproto;renderSegments();return}
const pane=target.closest("[data-pane]")
if(pane){state.tab=pane.dataset.pane;renderSegments();return}
const group=target.closest("[data-group]")
if(group){state.group=state.group===group.dataset.group?"":group.dataset.group;renderKnown();return}
if(target.closest(".pf-pp-more-button")){state.limit+=PF_PICKER_LIMIT;renderKnown();return}
if(target.closest(".pf-pp-all")){pick(shownKnown().slice(0,state.limit));renderKnown();renderSelected();return}
if(target.closest(".pf-pp-clear")){if(!editPort){state.selection=[];state.changed=true;renderKnown();renderSelected()}return}
if(target.closest(".pf-pp-quick-add")){quickAdd();return}
if(target.closest(".pf-pp-custom-title")){setCustomOpen(body.querySelector(".pf-pp-custom").classList.contains("is-collapsed"));return}
if(target.closest(".pf-pp-c-add")){customAdd();return}
if(target.closest(".pf-pp-bulk-apply")){const status=body.querySelector(".pf-pp-bulk-status").value;state.selection.forEach((item)=>{item.status=status});state.changed=true;renderSelected();return}
const row=target.closest(".pf-pp-row")
if(row&&!editPort){
const shown=shownKnown(),index=Number(row.dataset.index),item=shown[index]
if(!item)return
if(event.shiftKey&&state.anchor>=0){const from=Math.min(state.anchor,index),to=Math.max(state.anchor,index);pick(shown.slice(from,to+1))}
else if(isSelected(item))unpick(item)
else pick([item])
state.anchor=index
renderKnown()
renderSelected()
return
}
const chosen=target.closest("[data-chosen]")
if(!chosen)return
const item=state.selection[Number(chosen.dataset.chosen)]
if(target.closest("[data-unpick]")){unpick(item);renderKnown();renderSelected();return}
const chip=target.closest(".pf-status")
if(chip)pfPortsStatusMenu(chip,item.status,(status)=>{item.status=status;state.changed=true;renderSelected();const again=body.querySelector('[data-chosen="'+state.selection.indexOf(item)+'"] .pf-status');if(again)again.focus()})
})
body.addEventListener("input",(event)=>{
if(event.target.classList.contains("pf-pp-search")){state.query=event.target.value;state.limit=PF_PICKER_LIMIT;renderKnown();return}
if(event.target.classList.contains("pf-pp-chosen-service")){const item=state.selection[Number(event.target.closest("[data-chosen]").dataset.chosen)];if(item){item.service=event.target.value;state.changed=true;const total=counts();card.setStatus(total.added+" new, "+total.updated+" updated")}return}
if(event.target.classList.contains("pf-pp-c-port")){const service=body.querySelector(".pf-pp-c-service");if(!service.value||service.dataset.auto==="1"){const found=ppServiceFor(pfPickerKnown(),event.target.value,state.customProtocol);if(found){service.value=found;service.dataset.auto="1"}}}
if(event.target.classList.contains("pf-pp-c-service"))event.target.dataset.auto=""
})
body.addEventListener("change",(event)=>{if(event.target.classList.contains("pf-pp-host-select")){state.hostId=event.target.value;card.setTitle("Ports for "+hostLabel());renderKnown();renderSelected()}})
body.addEventListener("keydown",(event)=>{
if(event.key==="Enter"&&(event.ctrlKey||event.metaKey)){event.preventDefault();apply();return}
if(event.key==="Enter"&&event.target.classList.contains("pf-pp-quick-input")){event.preventDefault();quickAdd();return}
if(event.key==="Enter"&&event.target.closest(".pf-pp-custom")&&event.target.tagName==="INPUT"){event.preventDefault();customAdd();return}
if(event.key==="/"&&!/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)){event.preventDefault();body.querySelector(".pf-pp-search").focus();return}
const list=event.target.closest(".pf-pp-list")
if(list&&(event.key==="ArrowDown"||event.key==="ArrowUp"||event.key===" ")){
const rows=Array.from(list.querySelectorAll(".pf-pp-row"))
if(!rows.length)return
event.preventDefault()
let position=rows.findIndex((row)=>row.classList.contains("is-cursor"))
if(event.key===" "){if(position>=0)rows[position].click();return}
position=Math.max(0,Math.min(rows.length-1,position+(event.key==="ArrowDown"?1:-1)))
rows.forEach((row,index)=>row.classList.toggle("is-cursor",index===position))
if(rows[position].scrollIntoView)rows[position].scrollIntoView({block:"nearest"})
return
}
const chosenRow=event.target.closest("[data-chosen]")
if(chosenRow&&/^[1-9]$/.test(event.key)&&event.target.tagName!=="INPUT"){const status=statuses()[Number(event.key)-1];if(status){event.preventDefault();state.selection[Number(chosenRow.dataset.chosen)].status=status.id;state.changed=true;renderSelected()}}
})
renderStatusSelects()
renderKnown()
renderSelected()
if(!pfPortsMeta.known||!pfPortsMeta.statuses)pfPortsLoadMeta(true).then(()=>{if(card.isOpen()){renderStatusSelects();renderKnown();renderSelected()}})
return card
}
function pfPortsStatusesOpen(onDone){
let list=pfPortsStatuses().map((status)=>Object.assign({},status))
const body=document.createElement("div")
body.className="pf-statuses"
const card=LoyaProfileCard.open({title:"Port statuses",subtitle:"Shared by every profile",icon:"sliders",size:"md",className:"pf-statuses-card",body,actions:[{id:"cancel",label:"Cancel",kind:"ghost"},{id:"save",label:"Save",kind:"primary"}],onAction:(id)=>{if(id==="save")save()}})
function render(){
const custom=list.filter((status)=>!status.builtin)
body.innerHTML='<ul class="pf-status-list">'+list.map((status,index)=>'<li class="pf-status-item" data-index="'+index+'"><span class="pf-status '+ppStatusClass(list,status.id)+'"><span class="pf-status-dot"></span></span>'+(status.builtin?'<span class="pf-status-name">'+pfEsc(status.label)+'</span><span class="pf-status-id">'+pfEsc(status.id)+'</span><i class="icon icon-lock" aria-label="Built in"></i>':'<input type="text" class="pf-input pf-status-label" value="'+pfEsc(status.label)+'" maxlength="40" aria-label="Label of '+pfEsc(status.id)+'"><span class="pf-status-id">'+pfEsc(status.id)+'</span><button type="button" class="pf-icon-button" data-move="-1" aria-label="Move up"'+(custom.indexOf(status)===0?" disabled":"")+'><i class="icon icon-arrow-up"></i></button><button type="button" class="pf-icon-button" data-move="1" aria-label="Move down"'+(custom.indexOf(status)===custom.length-1?" disabled":"")+'><i class="icon icon-arrow-down"></i></button><button type="button" class="pf-icon-button is-danger" data-delete aria-label="Delete '+pfEsc(status.label)+'"'+(status.in_use?" disabled":"")+'><i class="icon icon-trash"></i></button>'+(status.in_use?'<span class="pf-status-note">In use, move its ports to another status first</span>':""))+'</li>').join("")+'</ul><div class="pf-status-add"><input type="text" class="pf-input pf-status-new" maxlength="40" placeholder="New status, for example Tested" aria-label="New status label"><button type="button" class="pf-button" data-add><i class="icon icon-add"></i><span>Add status</span></button></div><p class="pf-field-message pf-status-message" role="alert"></p>'
}
function message(text){body.querySelector(".pf-status-message").textContent=text||""}
function add(){
const input=body.querySelector(".pf-status-new"),label=input.value.trim()
const id=ppStatusIdFrom(label)
if(!label){message("Type a label first");return}
if(!ppStatusIdValid(id)){message("Use letters and digits in the label");return}
if(list.some((status)=>status.id===id)){message("A status with the id "+id+" exists");return}
list.push({id,label,builtin:false,in_use:false})
render()
body.querySelector(".pf-status-new").focus()
}
function save(){
const custom=list.filter((status)=>!status.builtin).map((status)=>({id:status.id,label:status.label.trim()||status.id}))
card.setBusy(true)
bridgeCall("profiles.set_port_statuses",[custom]).then((saved)=>{pfPortsMeta.statuses=Array.isArray(saved)?saved:custom;card.close("action");if(typeof onDone==="function")onDone()}).catch((error)=>{card.setBusy(false);message(pfErrorMessage(error)||"Could not save the statuses")})
}
body.addEventListener("click",(event)=>{
if(event.target.closest("[data-add]")){add();return}
const item=event.target.closest("[data-index]")
if(!item)return
const index=Number(item.dataset.index)
if(event.target.closest("[data-delete]")){list.splice(index,1);render();return}
const move=event.target.closest("[data-move]")
if(move){const custom=list.filter((status)=>!status.builtin),position=custom.indexOf(list[index]),next=position+Number(move.dataset.move);if(next<0||next>=custom.length)return;const swap=custom[next];custom[next]=custom[position];custom[position]=swap;list=list.filter((status)=>status.builtin).concat(custom);render()}
})
body.addEventListener("input",(event)=>{if(event.target.classList.contains("pf-status-label"))list[Number(event.target.closest("[data-index]").dataset.index)].label=event.target.value})
body.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&event.target.classList.contains("pf-status-new")){event.preventDefault();add()}})
render()
if(!pfPortsMeta.statuses)pfPortsLoadMeta(true).then(()=>{list=pfPortsStatuses().map((status)=>Object.assign({},status));if(card.isOpen())render()})
return card
}
