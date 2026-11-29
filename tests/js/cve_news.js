const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const C=require("../../UI/js/pages/cve_core.js")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
let focused=null
class FakeElement{
constructor(id){
this.id=id||""
this.children=[]
this.dataset={}
this.style={setProperty(){}}
this.value=""
this.textContent=""
this.scrollTop=0
this.listeners={}
this.parts={}
this.renders=0
this.isConnected=true
this.names=new Set()
this.classList={add:(name)=>this.names.add(name),remove:(name)=>this.names.delete(name),contains:(name)=>this.names.has(name),toggle:(name,on)=>on?this.names.add(name):this.names.delete(name)}
}
set innerHTML(html){
this.html=html
this.renders++
this.children=Array.from(String(html).matchAll(/class="cve-row[^>]*data-cve-id="([^"]*)"/g)).map((match)=>{const row=new FakeElement();row.dataset.cveId=match[1];return row})
}
get innerHTML(){return this.html||""}
append(...nodes){this.children.push(...nodes)}
appendChild(node){this.children.push(node);return node}
setAttribute(){}
addEventListener(name,handler){this.listeners[name]=handler}
querySelector(selector){return this.parts[selector]=this.parts[selector]||new FakeElement()}
querySelectorAll(){return []}
contains(node){return node===this||this.children.includes(node)}
closest(selector){return selector===".cve-row"?this:null}
focus(){focused=this}
select(){}
}
const elements={}
const calls=[]
const modal={card:null,options:null}
const waiting=[]
const server={total:5000,unread:2500,items:null}
let feedRequests=0
const ALL=Array.from({length:5000},(_,index)=>({id:"CVE-2026-"+(10000+index),severity:"high",score:8,description:"text "+index,published:"2026-11-20",is_read:false,watch:[]}))
const answers={
"cve.feed":(filters)=>{feedRequests++;const offset=filters.offset||0;return Promise.resolve({items:ALL.slice(0,server.total).slice(offset,offset+filters.limit).map((item)=>Object.assign({},item)),total:server.total,unread:server.unread,refreshing:false,last_refresh:"2026-11-29T10:00:00Z"})},
"cve.lookup":(id)=>new Promise((resolve,reject)=>waiting.push({id,resolve:()=>resolve({id,title:"Title of "+id,description:"Body of "+id,severity:"high",score:8,cvss:{},affected:[{vendor:"Apache Software Foundation",product:"Apache Log4j2",versions:"2"}],origin:"cache"}),reject:()=>reject(new Error("no <b>luck</b>"))})),
"cve.mark_read":(ids,read)=>{ALL.forEach((item)=>{if(ids.includes(item.id))item.is_read=read});server.unread-=read?ids.length:-ids.length;return Promise.resolve(server.unread)},
"cve.tick":()=>Promise.resolve({unread:server.unread,refreshing:true,notifications:[]}),
"cve.set_settings":(patch)=>Promise.resolve({watchlist:patch.watchlist}),
"cve.get_page_size":()=>Promise.resolve(50)
}
const pageEvents={}
const context=vm.createContext({console,setTimeout:(handler,delay)=>{if(!delay)handler();return 0},clearTimeout(){},setInterval:()=>0,clearInterval(){},CustomEvent:class{},
document:{readyState:"complete",getElementById:(id)=>id==="lockOverlay"?null:elements[id]=elements[id]||new FakeElement(id),createElement:()=>new FakeElement(),querySelector:()=>null,querySelectorAll:()=>[],addEventListener:(name,handler)=>{pageEvents[name]=handler},get activeElement(){return focused}},
bridgeCall:(name,args)=>{calls.push([name,args]);return answers[name]?answers[name](...args):Promise.resolve({})},showToast(){},
openModal:(card,options)=>{if(modal.card)modal.card.isConnected=false;modal.card=card;modal.options=options},
closeModal:(force)=>{if(!modal.card)return;if(force!==true&&modal.options.onBeforeClose)modal.options.onBeforeClose();modal.card.isConnected=false;modal.card=null}})
vm.runInContext(read("UI","js","components","pager.js")+read("UI","js","pages","cve_core.js")+read("UI","js","pages","cve.js")+"\nglobalThis.state=cveState;globalThis.card=()=>cveCard",context)
const {state}=context
state.ready=true
state.tab="news"
state.filters={severity:"",kev_only:false,epss_min:0,q:"",from:"",to:"",unread_only:false,watch_only:false}
const list=context.document.getElementById("cveFeedList")
const label=()=>elements.cveFeedPager.children[0].textContent
const lastFeed=()=>calls.filter((call)=>call[0]==="cve.feed").pop()[1][0]
const answer=async(id)=>{const index=waiting.findIndex((entry)=>entry.id===id);waiting.splice(index,1)[0].resolve();await settle()}
const settle=()=>new Promise((resolve)=>setImmediate(resolve))
const body=(view)=>view.box.innerHTML
const rowClick=(id)=>({target:{closest:(selector)=>selector===".cve-row[data-cve-id]"?{dataset:{cveId:id}}:null}})
const cardAct=(view,name,value)=>context.cveCardClick({target:{closest:(selector)=>selector==="["+name+"]"?{dataset:{[name==="data-cve-card"?"cveCard":"cveAct"]:value}}:null}},view)
async function run(){
await context.cveLoadFeed()
check("only the page is asked for and rendered",list.children.length===20&&lastFeed().limit===20&&lastFeed().offset===undefined,[list.children.length,lastFeed()])
check("the total and the unread count are over the whole list",label()==="5,000 CVEs · 2,500 unread",label())
list.scrollTop=200
await context.cveGoToFeedPage(6)
check("page 7 comes from the server, at the top",lastFeed().offset===120&&list.children[0].dataset.cveId==="CVE-2026-10120"&&list.scrollTop===0)
const requests=feedRequests,renders=list.renders
await context.cveTick()
check("a tick during a refresh keeps the rows in place",list.renders===renders&&feedRequests===requests)
state.feed.refreshing=true
answers["cve.tick"]=()=>Promise.resolve({unread:server.unread,refreshing:false,notifications:[]})
await context.cveTick()
await settle()
check("a finished background refresh keeps the page",feedRequests===requests+1&&lastFeed().offset===120&&state.feedPage===6)
state.record={id:"CVE-2020-0001",description:"lookup body"}
context.cveRenderDetail()
const lookupHtml=elements.cveDetail.innerHTML
state.loading=""
list.scrollTop=140
context.cveFeedClick(rowClick("CVE-2026-10125"))
await settle()
const first=context.card()
check("a click opens the card over News",!!first&&modal.card===first.card&&state.tab==="news"&&first.card.className.includes("cve-card"))
check("the entry is marked as read",ALL[125].is_read&&label()==="5,000 CVEs · 2,499 unread",label())
await answer("CVE-2026-10125")
check("the card shows the record",body(first).includes("Body of CVE-2026-10125"))
check("the card and Lookup share one renderer",body(first)===context.cveDetailHtml({record:first.record}))
check("Lookup keeps its own record and content",elements.cveDetail.innerHTML===lookupHtml&&state.record.id==="CVE-2020-0001"&&state.lookupSeq===0)
check("the page and the scroll position stay",state.feedPage===6&&list.scrollTop===140)
cardAct(first,"data-cve-act","refs")
check("show all only changes the card",first.refsAll===true&&state.refsAll===false&&elements.cveDetail.innerHTML===lookupHtml)
cardAct(first,"data-cve-card","close")
check("the close button closes and gives the focus back to the row",modal.card===null&&context.card()===null&&focused&&focused.dataset.cveId==="CVE-2026-10125",focused&&focused.dataset)
context.cveOpenCard("CVE-2026-10126")
const second=context.card()
context.closeModal()
await answer("CVE-2026-10126")
check("a result after the card was closed changes nothing",!body(second).includes("Body of")&&elements.cveDetail.innerHTML===lookupHtml&&context.card()===null)
context.cveOpenCard("CVE-2026-10127")
const third=context.card()
context.cveOpenCard("CVE-2026-10128")
const fourth=context.card()
await answer("CVE-2026-10128")
await answer("CVE-2026-10127")
check("a late result of another CVE is dropped",body(fourth).includes("Body of CVE-2026-10128")&&!body(third).includes("Body of")&&context.card()===fourth)
const gone=context.cveOpenCard("CVE-2026-10129")
const fifth=context.card()
waiting.splice(waiting.findIndex((entry)=>entry.id==="CVE-2026-10129"),1)[0].reject()
await gone
check("an error is shown in the card, escaped",body(fifth).includes("no &lt;b&gt;luck&lt;/b&gt;")&&elements.cveDetail.innerHTML===lookupHtml)
context.cveOpenCard("CVE-2026-10125")
const sixth=context.card()
await answer("CVE-2026-10125")
const watchButton=sixth.card.querySelector('[data-cve-card="watch"]')
check("the card offers the product for the watchlist",!watchButton.names.has("hidden")&&watchButton.textContent==="Add to watchlist"&&watchButton.title.includes("Apache Log4j2"))
cardAct(sixth,"data-cve-card","watch")
await settle()
check("added to the watchlist once",JSON.stringify(state.settings.watchlist)==='["Apache Log4j2"]'&&watchButton.disabled===true&&watchButton.textContent==="On the watchlist")
cardAct(sixth,"data-cve-act","refresh")
check("refresh in the card asks the sources and only loads the card",JSON.stringify(calls.filter((call)=>call[0]==="cve.lookup").pop()[1])==='["CVE-2026-10125",true]'&&sixth.loading==="CVE-2026-10125"&&state.loading==="")
await answer("CVE-2026-10125")
const before=calls.filter((call)=>call[0]==="cve.lookup").length
cardAct(sixth,"data-cve-card","lookup")
check("Open in Lookup shows the same record without another request",state.tab==="lookup"&&modal.card===null&&state.record.id==="CVE-2026-10125"&&elements.cveDetail.innerHTML.includes("Body of CVE-2026-10125")&&calls.filter((call)=>call[0]==="cve.lookup").length===before)
state.tab="news"
context.cveOpenCard("CVE-2026-10130")
pageEvents["loya:page-shown"]({detail:{page:"notes"}})
check("leaving the page closes the card",modal.card===null&&context.card()===null)
context.cveReadFilters()
check("changing a filter goes to page 1",state.feedPage===0)
state.filters.unread_only=true
await context.cveLoadFeed()
context.cveFeedClick(rowClick("CVE-2026-10003"))
await settle()
await context.cveGoToFeedPage(1)
check("entries read under Unread only stay until the filter changes",JSON.stringify(lastFeed().keep)==='["CVE-2026-10003"]'&&lastFeed().offset===20)
context.cveReadFilters()
check("a filter change forgets them",state.feedKeep.length===0)
state.feedPage=9
server.total=30
await context.cveLoadFeed()
check("a page past the end falls back to the last one",state.feedPage===1&&list.children.length===10)
server.total=0
await context.cveLoadFeed()
check("an empty feed still has one page",state.feedPage===0&&list.innerHTML.includes("cve-empty")&&elements.cveFeedPager.children[1].children[3].textContent==="of 1")
server.total=5000
state.feed=null
context.cveSetFeedSize(50)
await settle()
check("the page size is saved and goes to page 1",JSON.stringify(calls.filter((call)=>call[0]==="cve.set_page_size")[0][1])==="[50]"&&lastFeed().limit===50&&list.children.length===50)
state.feedSize=20
await context.cveLoadFeedSize()
check("the saved page size is read",state.feedSize===50)
check("keep: only CVE ids, only with Unread only, at most 500",JSON.stringify(C.feedFilterNormalize({unread_only:true,keep:["cve-2026-1234","x",null]}).keep)==='["CVE-2026-1234"]'&&C.feedFilterNormalize({keep:["CVE-2026-1234"]}).keep===undefined&&C.feedFilterNormalize({unread_only:true,keep:ALL.map((item)=>item.id)}).keep.length===500)
check("feed label",C.feedLabel(1,0)==="1 CVE · 0 unread"&&C.feedLabel(0,0)===""&&C.feedLabel(0,3)==="0 CVEs · 3 unread")
check("watch term: vendor and product",C.watchTerm({affected:[{vendor:"n/a",product:"n/a"},{vendor:"microsoft",product:"windows_10"}]})==="microsoft windows 10")
check("watch term: the vendor is not repeated, nothing for no product",C.watchTerm({affected:[{vendor:"Apache Software Foundation",product:"Apache Log4j2"}]})==="Apache Log4j2"&&C.watchTerm({affected:[]})===""&&C.watchTerm(null)==="")
const html=read("UI","pages","cve.html"),css=read("UI","css","pages","cve.css"),source=read("UI","js","pages","cve.js")
check("News has a card, a scroller and a bar",/<div class="cve-feed data-card glass-panel">\n<div class="cve-feed-list data-scroll" id="cveFeedList" tabindex="-1"><\/div>\n<div class="data-bar" id="cveFeedPager"><\/div>/.test(html))
check("the detail markup has no ids, so the card cannot repeat one",!/\sid="/.test(source.slice(source.indexOf("function cveDetailHtml"),source.indexOf("function cveRefreshFeed"))))
check("the severity colours reach the card",css.includes(".cve-page,.cve-card{--cve-crit-bg")&&css.includes('[data-theme="light"] .cve-page,[data-theme="light"] .cve-card{--cve-crit-bg'))
check("the card cannot be taller than the window",/\.cve-card\{[^}]*max-height:100%/.test(css))
console.log("cve_news: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
run().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
