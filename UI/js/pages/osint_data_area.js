const osdState={host:null,overview:null,query:"",page:0,size:20,token:0,error:"",loading:false,pager:null,waiting:null}
function osdCell(className,child){
const cell=osvEl("td","osd-td "+className)
if(child)cell.appendChild(child)
return cell
}
function osdMount(host){
osdState.host=host
osvClear(host)
host.classList.add("osd")
const toolbar=osvEl("div","pf-data-toolbar osd-toolbar")
const search=osvEl("div","pf-search osd-search","",{role:"search"})
search.appendChild(osvIcon("search"))
const input=osvEl("input","","",{type:"text",placeholder:"Find a profile...","aria-label":"Find a profile",autocomplete:"off",spellcheck:"false",maxlength:"200"})
input.value=osdState.query
input.addEventListener("input",()=>{osdState.query=input.value;osdState.page=0;osdRender()})
search.appendChild(input)
toolbar.appendChild(search)
toolbar.appendChild(osvEl("span","osd-summary","",{"aria-live":"polite"}))
toolbar.appendChild(osvEl("span","osv-spacer"))
const refresh=osvButton("pf-button","Refresh","refresh")
refresh.addEventListener("click",()=>osdRefresh())
toolbar.appendChild(refresh)
host.appendChild(toolbar)
host.appendChild(osvEl("div","osv-banners osd-banners is-hidden"))
host.appendChild(osvEl("div","osd-body"))
host.appendChild(osvEl("div","osd-pager"))
const notice=osvEl("footer","osv-notice")
notice.appendChild(osvIcon("info"))
notice.appendChild(osvEl("span","",OSC_NOTICE))
host.appendChild(notice)
if(typeof LoyaPager!=="undefined")osdState.pager=LoyaPager.create(host.querySelector(".osd-pager"),{size:osdState.size,onPage:(page)=>{osdState.page=page;osdRender()},onSize:(size)=>{osdState.size=size;osdState.page=0;osdRender()}})
const body=host.querySelector(".osd-body")
body.addEventListener("click",(event)=>{const row=event.target.closest("[data-profile]");if(row)osdOpen(row.dataset.profile)})
body.addEventListener("keydown",(event)=>{
const row=event.target.closest("[data-profile]")
if(!row)return
if(event.key==="Enter"||event.key===" "){event.preventDefault();osdOpen(row.dataset.profile);return}
if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return
event.preventDefault()
const rows=Array.from(host.querySelectorAll("[data-profile]")),position=rows.indexOf(row)
const next=rows[Math.max(0,Math.min(rows.length-1,position+(event.key==="ArrowDown"?1:-1)))]
if(next)next.focus()
})
host.querySelector(".osd-banners").addEventListener("click",(event)=>{if(event.target.closest("[data-block]"))osvOpenSecurity()})
return ()=>{osdState.token++;osdState.host=null}
}
function osdOpen(profileId){if(typeof profilesOpenForm==="function")profilesOpenForm(profileId,{view:"osint"})}
function osdRefresh(){
if(!osdState.host)return Promise.resolve()
const token=++osdState.token
osdState.loading=!osdState.overview
osdState.error=""
osdRender()
return osvCall("overview",[]).then((overview)=>{
if(token!==osdState.token)return
osdState.loading=false
osdState.overview=overview
osdRender()
}).catch((error)=>{
if(token!==osdState.token)return
osdState.loading=false
osdState.overview=null
const text=oscErrorText(error,"The OSINT overview could not be loaded")
osdState.error=/bridge m(ethod m)?issing/.test(text)?"The OSINT service is not available in this build.":text
osdRender()
})
}
function osdRowNode(row){
const node=osvEl("tr","osd-row","",{tabindex:"0","data-profile":row.id,"aria-label":"Open the OSINT view of "+(row.name||"this profile")})
const name=osvEl("div","osd-name")
name.appendChild(osvEl("span","osd-name-text",row.name||"Unnamed profile",{title:row.name||false}))
if(row.kind)name.appendChild(osvEl("span","pf-kind-tag",oscFieldLabel(row.kind)))
node.appendChild(osdCell("osd-td-name",name))
const types=osvEl("div","osd-types")
types.appendChild(osvEl("span","osd-total",String(row.total)))
row.types.slice(0,6).forEach((type)=>{const chip=osvEl("span","osd-type","",{title:type.label});chip.appendChild(osvIcon("osint-"+type.icon));chip.appendChild(osvEl("span","",String(type.count)));types.appendChild(chip)})
if(row.types.length>6)types.appendChild(osvEl("span","osd-type","+"+(row.types.length-6)))
node.appendChild(osdCell("osd-td-types",types))
const review=osvEl("span","osv-chip"+(row.review?" is-review":" is-quiet"),"",{title:row.review?row.held+" held, "+row.unchecked+" unchecked":false})
if(row.review)review.appendChild(osvIcon("osint-review"))
review.appendChild(osvEl("span","",row.review?row.review+" waiting":"None"))
node.appendChild(osdCell("osd-td-review",review))
node.appendChild(osdCell("osd-td-auth",osvBadge(row.authorization.tone,row.authorization.state==="authorized"?"osint-authorized":"osint-unauthorized",row.authorization.state==="authorized"?"Authorized":row.authorization.label,row.authorization.detail)))
const monitors=osvEl("span","osv-chip"+(row.monitors.total?"":" is-quiet"),oscMonitorText(row.monitors),{title:row.monitors.total?oscPlural(row.monitors.total,"schedule")+" feed this profile, "+row.monitors.enabled+" switched on":"No schedule feeds this profile"})
node.appendChild(osdCell("osd-td-monitors",monitors))
node.appendChild(osdCell("osd-td-retention",osvEl("span","osd-retention",row.retention?oscFormatDate(row.retention,Date.now(),true):"Not set")))
return node
}
function osdRender(){
const host=osdState.host
if(!host)return
const body=host.querySelector(".osd-body"),pagerHost=host.querySelector(".osd-pager"),summary=host.querySelector(".osd-summary"),banners=host.querySelector(".osd-banners")
osvClear(body)
osvClear(banners)
banners.classList.add("is-hidden")
summary.textContent=""
pagerHost.classList.add("is-hidden")
if(osdState.loading){for(let index=0;index<5;index++)body.appendChild(osvEl("div","pf-skeleton osv-skeleton-row"));return}
if(osdState.error){body.appendChild(osvEmpty("warning","Could not load the OSINT overview",osdState.error,[{label:"Try again",primary:true,run:()=>osdRefresh()}]));return}
if(!osdState.overview)return
const all=oscDataRows(osdState.overview,"",Date.now()),data=oscDataRows(osdState.overview,osdState.query,Date.now())
osdState.waiting=all.review||null
if(!all.encryption){
const banner=osvEl("div","osv-banner is-bad","",{role:"alert"})
banner.appendChild(osvIcon("osint-encryption"))
const text=osvEl("div","osv-banner-text")
text.appendChild(osvEl("strong","","OSINT data needs encryption at rest"))
text.appendChild(osvEl("span","","Turn it on in Settings > Security. Until then the OSINT views are read only."))
banner.appendChild(text)
banner.appendChild(osvButton("pf-button pf-button-primary","Open Security settings","",{"data-block":"security"}))
banners.appendChild(banner)
banners.classList.remove("is-hidden")
}
if(!all.rows.length){body.appendChild(osvEmpty("osint-radar","No profiles in this workspace yet","Create a profile on the Profiles tab, then open its OSINT view.",[]));return}
summary.textContent=oscPlural(all.entities,"entity","entities")+" in "+oscPlural(all.rows.length,"profile")+", "+all.review+" waiting for review"
if(!data.rows.length){body.appendChild(osvEmpty("search","No profile matches","Change the text in the search box.",[]));return}
const slice=typeof LoyaPager!=="undefined"?LoyaPager.slice(data.rows,osdState.page,osdState.size):{rows:data.rows.slice(0,osdState.size),page:0,pages:1}
osdState.page=slice.page
const table=osvEl("table","osv-table osd-table","",{"aria-label":"OSINT per profile"})
const head=osvEl("tr")
;[["Profile","name"],["Entities","types"],["Review","review"],["Authorization","auth"],["Monitors","monitors"],["Keep until","retention"]].forEach((column)=>head.appendChild(osvEl("th","osv-th osd-th-"+column[1],column[0],{scope:"col"})))
const thead=osvEl("thead")
thead.appendChild(head)
table.appendChild(thead)
const tbody=osvEl("tbody")
slice.rows.forEach((row)=>tbody.appendChild(osdRowNode(row)))
table.appendChild(tbody)
const wrap=osvEl("div","osv-table-wrap")
wrap.appendChild(table)
body.appendChild(wrap)
pagerHost.classList.toggle("is-hidden",data.rows.length<=10)
if(osdState.pager)osdState.pager.update({page:slice.page,pages:slice.pages,size:osdState.size,label:oscPlural(data.rows.length,"profile")})
}
if(typeof LoyaExtensions!=="undefined")LoyaExtensions.register("targets.data_views",{id:"osint",label:"OSINT",icon:"radar",order:30,mount:(host)=>osdMount(host),refresh:()=>osdRefresh(),count:()=>osdState.waiting})
