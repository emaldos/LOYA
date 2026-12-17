const intelHome={built:false,packs:null,pins:[],groups:[],query:"",timer:null,serial:0,stale:true}
function intelHomeBody(){
const panel=intelPanel("home")
return panel?panel.querySelector("[data-intel-home-body]"):null
}
function intelHomeStale(){intelHome.stale=true}
function intelHomePins(){
const ids=(intelState.user.favourites&&intelState.user.favourites.resources)||[]
if(!ids.length)return Promise.resolve([])
const wanted=new Set(ids)
return intelLoadPack("resources").then(()=>intelItems("resources").filter((item)=>wanted.has(item.id)).slice(0,CodexCore.PINS_MAX))
}
function intelHomeTiles(){
const body=intelHomeBody()
if(!body||intelHome.query)return
body.innerHTML=CodexCore.tilesHtml(intelHome.packs||[])+CodexCore.pinsHtml(intelHome.pins)
}
function intelHomeShow(panel){
if(!panel)return Promise.resolve()
if(!intelHome.built){
panel.innerHTML=CodexCore.homeHtml(null)
intelHome.built=true
intelHomeTiles()
}
if(!intelHome.stale&&intelHome.packs)return Promise.resolve()
intelHome.stale=false
const packs=intelHome.packs?Promise.resolve(intelHome.packs):bridgeCall("knowledge.packs").catch(()=>[])
return Promise.all([packs,intelLoadUser().then(intelHomePins).catch(()=>[])]).then(([found,pins])=>{
intelHome.packs=Array.isArray(found)?found:[]
intelHome.pins=Array.isArray(pins)?pins:[]
const summary=panel.querySelector("[data-intel-home-summary]")
if(summary)summary.textContent=CodexCore.summaryText(intelHome.packs)
intelHomeTiles()
})
}
function intelHomeSearch(){
const body=intelHomeBody()
const query=intelHome.query
if(!body)return Promise.resolve()
intelHome.serial+=1
const serial=intelHome.serial
if(!query){
intelHome.groups=[]
intelHomeTiles()
return Promise.resolve()
}
return bridgeCall("knowledge.search",[{query,limit:CodexCore.SEARCH_LIMIT}]).then((reply)=>{
if(serial!==intelHome.serial)return
intelHome.groups=CodexCore.searchGroups(reply&&reply.items)
body.innerHTML=CodexCore.resultsHtml(intelHome.groups,query,reply&&typeof reply.total==="number"?reply.total:0)
}).catch((error)=>{
if(serial!==intelHome.serial)return
intelHome.groups=[]
body.innerHTML=intelEmptyHtml("search","The search did not run",intelErr(error,"The knowledge packs could not be searched."))
})
}
function intelHomeInput(input){
intelHome.query=String(input.value||"").trim().slice(0,200)
if(intelHome.timer)clearTimeout(intelHome.timer)
intelHome.timer=setTimeout(intelHomeSearch,160)
}
function intelHomeClick(event){
const go=event.target.closest("[data-intel-go]")
if(go){intelShowTab(go.dataset.intelGo,true);return}
const suggest=event.target.closest("[data-intel-suggest]")
if(suggest){
const input=intelPanel("home").querySelector("[data-intel-home-search]")
input.value=suggest.dataset.intelSuggest
intelHomeInput(input)
input.focus()
return
}
const site=event.target.closest("[data-intel-site]")
if(site){intelOpenLink(site.dataset.intelSite);return}
const section=event.target.closest("[data-intel-result-open]")
if(section){
const group=intelHome.groups[parseInt(section.dataset.intelResultOpen,10)]
if(group)intelOpen(group.tab,{view:group.view,query:intelHome.query,chip:CodexCore.resultTarget(group,group.items[0]).chip})
return
}
const result=event.target.closest("[data-intel-result]")
if(!result)return
const position=result.dataset.intelResult.split(":").map((part)=>parseInt(part,10))
const group=intelHome.groups[position[0]]
const found=group?group.items[position[1]]:null
if(!found)return
const target=CodexCore.resultTarget(group,found)
intelOpen(target.tab,{view:target.view,query:intelHome.query,chip:target.chip,find:target})
}
