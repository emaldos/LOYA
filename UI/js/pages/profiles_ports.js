const pfPortsMeta={statuses:null,known:null,loading:null}
const PF_PORTS_MIN_HEIGHT=220
const PF_PORTS_CHROME=70
function pfPortsStatuses(){return ppStatuses(pfPortsMeta.statuses||[])}
function pfPortsLoadMeta(force){
if(pfPortsMeta.loading&&!force)return pfPortsMeta.loading
const call=(path)=>typeof bridgeCall==="function"?bridgeCall(path,[]).catch(()=>null):Promise.resolve(null)
pfPortsMeta.loading=Promise.all([call("profiles.port_statuses"),call("profiles.known_ports")]).then(([statuses,known])=>{if(Array.isArray(statuses))pfPortsMeta.statuses=statuses;if(Array.isArray(known))pfPortsMeta.known=known;return pfPortsMeta})
return pfPortsMeta.loading
}
function pfPortsUi(key){if(!pfEd.recordsUi[key])pfEd.recordsUi[key]={status:"",stale:false,host:"*",sort:"port",dir:"asc",page:0,size:50,selected:new Set(),query:""};return pfEd.recordsUi[key]}
function pfPortsHosts(){const section=pfEd.index&&pfEd.index.sections.get("hosts");return ((pfFormDoc().records||{}).hosts||[]).map((record)=>({id:record.id,label:pfRecordTitle(record,section),address:pfEntryValues((record.fields||{}).ipv4_addresses)[0]||pfEntryValues((record.fields||{}).ipv6_addresses)[0]||""}))}
function pfPortsHostAddress(port,hosts){const host=port.host_id?hosts.find((item)=>item.id===port.host_id):null;return host?host.address:(port.host_id?port.host_address||"":"")}
function pfPortsHostKey(port,hosts){return (pfPortsHostLabel(port,hosts)+" "+pfPortsHostAddress(port,hosts)).toLowerCase()}
function pfPortsHostHtml(port,hosts){const address=pfPortsHostAddress(port,hosts),label=pfPortsHostLabel(port,hosts);return '<span class="pf-port-host-name">'+pfEsc(label)+'</span>'+(address&&address!==label?'<span class="pf-port-host-ip">'+pfEsc(address)+'</span>':"")}
function pfPortsGroupRows(rows,hosts){return rows.map((port,index)=>({port,key:pfPortsHostKey(port,hosts),index})).sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:a.index-b.index).map((item)=>item.port)}
function pfPortsFit(root){
if(!root||root.classList.contains("is-embedded")||!pfEd.root)return
const body=pfEd.root.querySelector(".pf-ed-body"),head=pfEd.root.querySelector(".pf-sec-head"),wrap=root.querySelector(".pf-table-wrap")
if(!body||!wrap||!body.clientHeight)return
const used=(head?head.offsetHeight:0)+root.querySelector(".pf-ports-head").offsetHeight+root.querySelector(".pf-ports-selbar").offsetHeight+root.querySelector(".pf-ports-pager").offsetHeight
root.style.setProperty("--pf-ports-fit",Math.max(PF_PORTS_MIN_HEIGHT,body.clientHeight-used-PF_PORTS_CHROME)+"px")
}
function pfPortsFitAll(){if(pfEd.root)pfEd.root.querySelectorAll(".pf-ed-body .pf-ports").forEach(pfPortsFit)}
function pfPortsHostLabel(port,hosts){if(!port.host_id)return port.host_address||"Profile";const host=hosts.find((item)=>item.id===port.host_id);return host?host.label:(port.host_address||"Missing host")}
function pfPortsStaleTitle(port){const since=LoyaProfileValues.formatDate(port&&port.stale_since);return since?"Not seen in a rescan since "+since:"Not seen in the last rescan"}
function pfPortsStaleHtml(port){if(!port||!port.stale)return "";const title=pfPortsStaleTitle(port);return '<span class="pf-tag pf-port-stale" title="'+LoyaProfileValues.escape(title)+'" aria-label="Stale. '+LoyaProfileValues.escape(title)+'">Stale</span>'}
function pfPortsStaleOnly(ports,on){return on?(ports||[]).filter((port)=>port&&port.stale):(ports||[])}
function pfPortsStaleChipHtml(count,on){if(!count&&!on)return "";return '<button type="button" class="pf-chip pf-chip-stale'+(on?" is-on":"")+'" data-stale aria-pressed="'+(!!on)+'" title="Ports a rescan did not see again"><span class="pf-status-dot" aria-hidden="true"></span>Stale '+count+'</button>'}
function pfStatusChipHtml(statuses,id,attributes){return '<button type="button" class="pf-status '+ppStatusClass(statuses,id)+'" aria-haspopup="menu"'+(attributes||"")+'><span class="pf-status-dot" aria-hidden="true"></span><span>'+pfEsc(ppStatusLabel(statuses,id))+'</span></button>'}
function pfPortsRender(container,options){
const settings=options||{},hostId=settings.hostId===undefined?null:settings.hostId
const key="ports:"+(hostId===null?"*":hostId),ui=pfPortsUi(key)
const embedded=!!settings.embedded
container.innerHTML='<div class="pf-ports'+(embedded?" is-embedded":"")+'" data-host="'+pfEsc(hostId===null?"*":hostId)+'"><div class="pf-ports-head">'+(embedded?'<h3 class="pf-ports-title"><i class="icon icon-plug"></i><span>Ports</span></h3>':"")+'<div class="pf-ports-filters" role="group" aria-label="Filter by status"></div><div class="pf-ports-tools"></div></div><div class="pf-ports-selbar is-hidden" role="toolbar" aria-label="Selected ports"></div><div class="pf-table-wrap"><table class="pf-table pf-ports-table"><thead></thead><tbody></tbody></table></div><div class="pf-ports-pager"></div></div>'
const root=container.querySelector(".pf-ports")
const tools=embedded?root.querySelector(".pf-ports-tools"):(settings.actions||root.querySelector(".pf-ports-tools"))
tools.innerHTML=(!embedded&&!pfEd.readOnly&&pfFormCanImportScan()?'<button type="button" class="pf-button pf-ports-scan"><i class="icon icon-flow-scan"></i><span>Import scan</span></button>':"")+(pfEd.readOnly?"":'<button type="button" class="pf-button pf-button-primary pf-ports-pick"><i class="icon icon-plug"></i><span>Pick ports</span></button>')
const pick=tools.querySelector(".pf-ports-pick")
if(pick)pick.addEventListener("click",()=>pfPortsPickerOpen({hostId:hostId===null?"":hostId,hostLabel:settings.hostLabel||"",allowHostChoice:hostId===null,onDone:()=>pfPortsDraw(root,settings)}))
const scan=tools.querySelector(".pf-ports-scan")
if(scan)scan.addEventListener("click",()=>pfFormImportScan())
pfPortsWire(root,settings)
pfPortsDraw(root,settings)
if(!pfPortsMeta.statuses)pfPortsLoadMeta().then(()=>{if(root.isConnected)pfPortsDraw(root,settings)})
}
function pfPortsScoped(settings){const hostId=settings.hostId===undefined?null:settings.hostId;return ppForHost(pfFormDoc().ports||[],hostId)}
function pfPortsDraw(root,settings){
const hostId=settings.hostId===undefined?null:settings.hostId
const ui=pfPortsUi("ports:"+(hostId===null?"*":hostId)),statuses=pfPortsStatuses(),hosts=pfPortsHosts()
const scoped=pfPortsScoped(settings)
const showHost=hostId===null&&(hosts.length>0||scoped.some((port)=>port.host_id||port.host_address))
const counts=ppCountByStatus(scoped)
const staleCount=scoped.filter((port)=>port.stale).length
if(!staleCount)ui.stale=false
const everything=!ui.status&&!ui.stale
root.querySelector(".pf-ports-filters").innerHTML='<button type="button" class="pf-chip'+(everything?" is-on":"")+'" data-status="" aria-pressed="'+everything+'">All '+LoyaProfileValues.formatCount(scoped.length)+'</button>'+statuses.filter((status)=>counts[status.id]).map((status)=>'<button type="button" class="pf-chip pf-chip-status '+ppStatusClass(statuses,status.id)+(ui.status===status.id?" is-on":"")+'" data-status="'+pfEsc(status.id)+'" aria-pressed="'+(ui.status===status.id)+'"><span class="pf-status-dot" aria-hidden="true"></span>'+pfEsc(status.label)+' '+counts[status.id]+'</button>').join("")+pfPortsStaleChipHtml(staleCount,ui.stale)+(showHost&&hosts.length?'<select class="pf-select pf-ports-host" aria-label="Filter by host"><option value="*">All hosts</option><option value="">Profile level</option>'+hosts.map((host)=>'<option value="'+pfEsc(host.id)+'">'+pfEsc(host.label+(host.address&&host.address!==host.label?" ("+host.address+")":""))+'</option>').join("")+'</select>':"")+(showHost?'<button type="button" class="pf-chip pf-ports-group'+(ui.group?" is-on":"")+'" aria-pressed="'+(!!ui.group)+'">Group by host</button>':"")+(scoped.length>12?'<div class="pf-search pf-ports-search"><i class="icon icon-search"></i><input type="text" aria-label="Search ports" placeholder="Port, service, product..." spellcheck="false" autocomplete="off"></div>':"")
const hostSelect=root.querySelector(".pf-ports-host")
if(hostSelect)hostSelect.value=ui.host
const search=root.querySelector(".pf-ports-search input")
if(search){search.value=ui.query;search.oninput=()=>{ui.query=search.value;ui.page=0;pfPortsDrawRows(root,settings)}}
const sortHead=(id,label)=>'<th><button type="button" class="pf-th-sort'+(ui.sort===id?" is-on is-"+ui.dir:"")+'" data-sort="'+id+'">'+label+'</button></th>'
root.querySelector("thead").innerHTML='<tr><th class="pf-col-check">'+(pfEd.readOnly?"":'<input type="checkbox" class="pf-ports-all" aria-label="Select all on this page">')+'</th>'+sortHead("port","Port")+sortHead("service","Service")+sortHead("status","Status")+sortHead("product","Product and version")+(showHost&&!ui.group?sortHead("host","Host"):"")+sortHead("source","Source")+sortHead("seen","Last seen")+'<th class="pf-col-act"><span class="pf-visually-hidden">Actions</span></th></tr>'
root.dataset.showHost=showHost?"1":""
pfPortsDrawRows(root,settings)
}
function pfPortsVisible(settings,ui){
const hostId=settings.hostId===undefined?null:settings.hostId
const filtered=pfPortsStaleOnly(ppFilterPorts(pfPortsScoped(settings),{status:ui.status,hostId:hostId===null?ui.host:undefined,query:ui.query}),ui.stale)
const sorted=ppSortPorts(filtered,ui.sort,ui.dir)
return ui.group&&hostId===null?pfPortsGroupRows(sorted,pfPortsHosts()):sorted
}
function pfPortsDrawRows(root,settings){
const hostId=settings.hostId===undefined?null:settings.hostId
const ui=pfPortsUi("ports:"+(hostId===null?"*":hostId)),statuses=pfPortsStatuses(),hosts=pfPortsHosts(),showHost=!!root.dataset.showHost
const rows=pfPortsVisible(settings,ui),slice=LoyaPager.slice(rows,ui.page,ui.size)
ui.page=slice.page
const readOnly=pfEd.readOnly
const all=pfPortsScoped(settings)
const grouped=!!ui.group&&showHost,columns=showHost&&!grouped?9:8
const groupHead=(port,index)=>{if(!grouped||(index>0&&pfPortsHostKey(slice.rows[index-1],hosts)===pfPortsHostKey(port,hosts)))return "";const key=pfPortsHostKey(port,hosts),mine=rows.filter((item)=>pfPortsHostKey(item,hosts)===key);return '<tr class="pf-port-group"><td colspan="'+columns+'"><i class="icon icon-server" aria-hidden="true"></i>'+pfPortsHostHtml(port,hosts)+'<span class="pf-port-group-count">'+LoyaProfileValues.plural(mine.length,"port")+', '+mine.filter((item)=>item.status==="open").length+' open</span></td></tr>'}
root.querySelector("tbody").innerHTML=slice.rows.length?slice.rows.map((port,index)=>groupHead(port,index)+'<tr class="pf-port-row'+(ui.selected.has(port.id)?" is-selected":"")+(port.stale?" is-stale":"")+'" data-port="'+pfEsc(port.id)+'"><td class="pf-col-check">'+(readOnly?"":'<input type="checkbox" aria-label="Select '+pfEsc(ppLabel(port))+'"'+(ui.selected.has(port.id)?" checked":"")+'>')+'</td><td class="pf-port-label">'+pfEsc(ppLabel(port))+pfPortsStaleHtml(port)+'</td><td><input type="text" class="pf-input pf-cell-input pf-port-service" value="'+pfEsc(port.service||"")+'" maxlength="120" aria-label="Service for '+pfEsc(ppLabel(port))+'" spellcheck="false"'+(readOnly?" disabled":"")+'></td><td>'+pfStatusChipHtml(statuses,port.status,readOnly?" disabled":"")+'</td><td><button type="button" class="pf-cell-button pf-port-product'+(port.product||port.version?"":" is-empty")+'"'+(readOnly?" disabled":"")+'>'+pfEsc([port.product,port.version].filter(Boolean).join(" ")||(readOnly?"":"Add product"))+'</button></td>'+(showHost&&!grouped?'<td class="pf-port-host">'+pfPortsHostHtml(port,hosts)+'</td>':"")+'<td>'+LoyaProfileValues.sourceBadgeHtml(port)+'</td><td class="pf-port-seen">'+pfEsc(LoyaProfileValues.formatDate(port.last_seen_at).slice(0,10))+'</td><td class="pf-col-act">'+(readOnly?"":'<button type="button" class="pf-icon-button" data-port-act="edit" aria-label="Edit '+pfEsc(ppLabel(port))+'"><i class="icon icon-edit"></i></button><button type="button" class="pf-icon-button is-danger" data-port-act="remove" aria-label="Remove '+pfEsc(ppLabel(port))+'"><i class="icon icon-trash"></i></button>')+'</td></tr>').join(""):'<tr><td colspan="9" class="pf-ports-empty">'+(all.length?"No ports match the filter.":"No ports yet. Pick known services, add your own, or import a scan.")+'</td></tr>'
const allBox=root.querySelector(".pf-ports-all")
if(allBox)allBox.checked=slice.rows.length>0&&slice.rows.every((port)=>ui.selected.has(port.id))
const pagerBox=root.querySelector(".pf-ports-pager")
pagerBox.classList.toggle("is-hidden",rows.length<=ui.size)
if(rows.length>ui.size){if(!root.pager)root.pager=LoyaPager.create(pagerBox,{sizes:[50,100],size:ui.size,onPage:(page)=>{ui.page=page;pfPortsDrawRows(root,settings)},onSize:(size)=>{ui.size=size;ui.page=0;pfPortsDrawRows(root,settings)}});root.pager.update({page:slice.page,pages:slice.pages,size:ui.size,label:LoyaProfileValues.plural(rows.length,"port")})}
const bar=root.querySelector(".pf-ports-selbar")
ui.selected=new Set(Array.from(ui.selected).filter((id)=>all.some((port)=>port.id===id)))
bar.classList.toggle("is-hidden",!ui.selected.size)
pfPortsFit(root)
if(typeof requestAnimationFrame==="function")requestAnimationFrame(()=>pfPortsFit(root))
const selectedStale=all.some((port)=>port.stale&&ui.selected.has(port.id))
bar.innerHTML=ui.selected.size?'<span class="pf-selbar-count">'+LoyaProfileValues.formatCount(ui.selected.size)+' selected</span><button type="button" class="pf-button" data-bulk="status" aria-haspopup="menu">Set status</button>'+(selectedStale?'<button type="button" class="pf-button" data-bulk="unstale" title="Keep these ports and drop the stale mark">Not stale</button>':"")+'<button type="button" class="pf-button" data-bulk="copy"><i class="icon icon-copy"></i><span>Copy as list</span></button><button type="button" class="pf-button pf-button-danger" data-bulk="remove"><i class="icon icon-trash"></i><span>Remove</span></button><button type="button" class="pf-link" data-bulk="clear">Clear</button>':""
if(typeof profileSeenDecorate==="function")profileSeenDecorate(root)
if(typeof profileNextStepsDecorate==="function")profileNextStepsDecorate(root)
}
function pfPortsFind(id){return (pfFormDoc().ports||[]).find((port)=>port.id===id)}
function pfPortsChanged(root,settings){pfFormChanged();pfPortsDraw(root,settings)}
function pfPortsStatusMenu(anchor,current,onPick){
const statuses=pfPortsStatuses()
const menu=document.createElement("div")
menu.className="pf-menu pf-status-menu"
menu.innerHTML=statuses.map((status,index)=>'<button type="button" class="pf-menu-item'+(status.id===current?" is-on":"")+'" data-status="'+pfEsc(status.id)+'" role="menuitemradio" aria-checked="'+(status.id===current)+'"><span class="pf-status '+ppStatusClass(statuses,status.id)+'"><span class="pf-status-dot"></span></span><span>'+pfEsc(status.label)+'</span>'+(index<9?'<span class="pf-menu-key">'+(index+1)+'</span>':"")+'</button>').join("")
const pop=LoyaProfileValues.openPopover(anchor,menu,{role:"menu",label:"Port status",className:"pf-menu-pop"})
const choose=(id)=>{pop.close();onPick(id)}
menu.addEventListener("click",(event)=>{const item=event.target.closest("[data-status]");if(item)choose(item.dataset.status)})
menu.addEventListener("keydown",(event)=>{if(/^[1-9]$/.test(event.key)){const status=statuses[Number(event.key)-1];if(status){event.preventDefault();choose(status.id)}}else if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();const items=Array.from(menu.querySelectorAll(".pf-menu-item")),position=items.indexOf(document.activeElement);items[(position+(event.key==="ArrowDown"?1:-1)+items.length)%items.length].focus()}})
const on=menu.querySelector(".is-on")
if(on)on.focus()
}
function pfPortsProductPopover(anchor,port,done){
const box=document.createElement("div")
box.className="pf-port-pop"
box.innerHTML='<label class="pf-mini-field"><span>Product</span><input type="text" class="pf-input" data-key="product" maxlength="120" spellcheck="false"></label><label class="pf-mini-field"><span>Version</span><input type="text" class="pf-input" data-key="version" maxlength="300" spellcheck="false"></label><label class="pf-mini-field"><span>Note</span><input type="text" class="pf-input" data-key="note" maxlength="500" spellcheck="false"></label><div class="pf-port-pop-actions"><button type="button" class="pf-button pf-button-primary" data-done>Done</button></div>'
box.querySelectorAll("[data-key]").forEach((input)=>{input.value=port[input.dataset.key]||""})
const pop=LoyaProfileValues.openPopover(anchor,box,{className:"pf-port-popover",label:"Product and version",initialFocus:"input"})
const save=()=>{let changed=false;box.querySelectorAll("[data-key]").forEach((input)=>{const value=input.value.trim();if(value!==(port[input.dataset.key]||"")){port[input.dataset.key]=value;if(input.dataset.key!=="note")ppMarkManual(port,input.dataset.key);changed=true}});pop.close();if(changed)done()}
box.querySelector("[data-done]").addEventListener("click",save)
box.addEventListener("keydown",(event)=>{if(event.key==="Enter"){event.preventDefault();save()}})
}
function pfPortsWire(root,settings){
const hostId=settings.hostId===undefined?null:settings.hostId
const ui=pfPortsUi("ports:"+(hostId===null?"*":hostId))
root.addEventListener("click",(event)=>{
const staleChip=event.target.closest("[data-stale]")
if(staleChip&&staleChip.closest(".pf-ports-filters")){ui.stale=!ui.stale;ui.page=0;pfPortsDraw(root,settings);return}
const chip=event.target.closest("[data-status]")
if(chip&&chip.closest(".pf-ports-filters")){ui.status=chip.dataset.status;if(!ui.status)ui.stale=false;ui.page=0;pfPortsDraw(root,settings);return}
const group=event.target.closest(".pf-ports-group")
if(group){ui.group=!ui.group;ui.page=0;pfPortsDraw(root,settings);return}
const sort=event.target.closest("[data-sort]")
if(sort){if(ui.sort===sort.dataset.sort)ui.dir=ui.dir==="asc"?"desc":"asc";else{ui.sort=sort.dataset.sort;ui.dir="asc"}pfPortsDraw(root,settings);return}
const bulk=event.target.closest("[data-bulk]")
if(bulk){pfPortsBulk(root,settings,bulk.dataset.bulk,bulk);return}
const row=event.target.closest("tr[data-port]")
if(!row||pfEd.readOnly)return
const port=pfPortsFind(row.dataset.port)
if(!port)return
if(event.target.closest(".pf-status")){pfPortsStatusMenu(event.target.closest(".pf-status"),port.status,(status)=>{ppSetStatus(port,status);pfPortsChanged(root,settings)});return}
if(event.target.closest(".pf-port-product")){pfPortsProductPopover(event.target.closest(".pf-port-product"),port,()=>pfPortsChanged(root,settings));return}
if(event.target.closest("[data-src]")){LoyaProfileValues.sourcePopover(event.target.closest("[data-src]"),Object.assign({value:ppLabel(port)},port),{});return}
const act=event.target.closest("[data-port-act]")
if(act&&act.dataset.portAct==="edit"){pfPortsPickerOpen({hostId:port.host_id||"",hostLabel:settings.hostLabel||"",editPortId:port.id,onDone:()=>pfPortsDraw(root,settings)});return}
if(act&&act.dataset.portAct==="remove")pfPortsRemove(root,settings,[port.id])
})
root.addEventListener("change",(event)=>{
if(event.target.classList.contains("pf-ports-host")){ui.host=event.target.value;ui.page=0;pfPortsDrawRows(root,settings);return}
if(event.target.classList.contains("pf-ports-all")){LoyaPager.slice(pfPortsVisible(settings,ui),ui.page,ui.size).rows.forEach((port)=>{if(event.target.checked)ui.selected.add(port.id);else ui.selected.delete(port.id)});pfPortsDrawRows(root,settings);return}
const row=event.target.closest("tr[data-port]")
if(!row)return
if(event.target.type==="checkbox"){if(event.target.checked)ui.selected.add(row.dataset.port);else ui.selected.delete(row.dataset.port);pfPortsDrawRows(root,settings);return}
if(event.target.classList.contains("pf-port-service")){const port=pfPortsFind(row.dataset.port);if(!port)return;const value=event.target.value.trim().slice(0,120);if(value!==(port.service||"")){port.service=value;ppMarkManual(port,"service");pfFormChanged()}}
})
root.addEventListener("keydown",(event)=>{if(event.key==="Enter"&&event.target.classList.contains("pf-port-service")){event.preventDefault();event.target.blur()}})
}
function pfPortsBulk(root,settings,action,anchor){
const hostId=settings.hostId===undefined?null:settings.hostId
const ui=pfPortsUi("ports:"+(hostId===null?"*":hostId))
const chosen=(pfFormDoc().ports||[]).filter((port)=>ui.selected.has(port.id))
if(action==="clear"){ui.selected=new Set();pfPortsDrawRows(root,settings);return}
if(action==="copy"){LoyaProfileValues.copyValue(ppCopyList(chosen));return}
if(action==="remove"){pfPortsRemove(root,settings,chosen.map((port)=>port.id));return}
if(action==="unstale"){chosen.forEach((port)=>{if(port.stale){port.stale=false;delete port.stale_since}});pfPortsChanged(root,settings);return}
if(action==="status")pfPortsStatusMenu(anchor,"",(status)=>{chosen.forEach((port)=>ppSetStatus(port,status));pfPortsChanged(root,settings)})
}
function pfPortsRemove(root,settings,ids){
if(!ids.length)return
const doc=pfFormDoc(),ports=(doc.ports||[]).filter((port)=>ids.indexOf(port.id)>=0)
const label=ports.length===1?ppLabel(ports[0]):LoyaProfileValues.plural(ports.length,"port")
appConfirm("Remove "+label+"?",{okLabel:"Remove",danger:true,bodyHtml:'<p class="pf-confirm-text">You can still discard this change until you save.</p>'}).then((yes)=>{
if(!yes)return
doc.ports=(doc.ports||[]).filter((port)=>ids.indexOf(port.id)<0)
const ui=pfPortsUi("ports:"+(settings.hostId===undefined||settings.hostId===null?"*":settings.hostId))
ids.forEach((id)=>ui.selected.delete(id))
pfPortsChanged(root,settings)
})
}
if(typeof module!=="undefined"&&module.exports)module.exports={pfPortsStaleTitle,pfPortsStaleHtml,pfPortsStaleOnly,pfPortsStaleChipHtml}
