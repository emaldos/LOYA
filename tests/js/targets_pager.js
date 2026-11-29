const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
class FakeElement{
constructor(){
this.children=[]
this.dataset={}
this.style={setProperty(){}}
this.value=""
this.textContent=""
this.scrollTop=0
this.listeners={}
this.names=new Set()
this.classList={add:(name)=>this.names.add(name),remove:(name)=>this.names.delete(name),contains:(name)=>this.names.has(name),toggle:(name,on)=>on?this.names.add(name):this.names.delete(name)}
}
set innerHTML(html){this.html=html;this.children=Array.from(String(html).matchAll(/data-row-id="([^"]*)"/g)).map((match)=>{const row=new FakeElement();row.dataset.rowId=match[1];row.html=html;return row})}
get innerHTML(){return this.html||""}
append(...nodes){this.children.push(...nodes)}
appendChild(node){this.children.push(node);return node}
setAttribute(){}
addEventListener(name,handler){this.listeners[name]=handler}
closest(selector){if(selector===".data-scroll"||selector==="table")return this.scroller=this.scroller||new FakeElement();return null}
querySelector(){return new FakeElement()}
scrollIntoView(){this.shown=true}
select(){}
}
const elements={}
const calls=[]
const context=vm.createContext({console,setTimeout:()=>0,clearTimeout(){},CustomEvent:class{},document:{getElementById:(id)=>elements[id]=elements[id]||new FakeElement(),createElement:()=>new FakeElement(),querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},dispatchEvent(){}},bridgeCall:(name,args)=>{calls.push([name,args]);return Promise.resolve(name==="targets.get_page_sizes"?{targets:50,elements:10,loot:33}:null)},showToast(){},archIncluded:()=>false,archSyncToggle:()=>false})
vm.runInContext(read("UI","js","components","pager.js")+read("UI","js","pages","targets.js")+read("UI","js","pages","targets_loot.js")+"\nglobalThis.state=tgtState;globalThis.loot=tgtLootState",context)
const {state,loot}=context
context.tgtRenderTargetRow=(target)=>{const row=new FakeElement();row.dataset.rowId=String(target.id);return row}
context.tgtRenderKeyRow=(key)=>{const row=new FakeElement();row.dataset.rowId=key.key;return row}
const pad=(number)=>String(number).padStart(3,"0")
const ids=(body)=>elements[body].children.map((row)=>row.dataset.rowId)
const label=(host)=>elements[host].children[0].textContent
state.targets=Array.from({length:137},(_,index)=>({id:"t"+index,name:"host-"+pad(index),values:{}}))
state.keys=Array.from({length:45},(_,index)=>({key:"Key"+index,priority:index,manual:index%2===0,links:0}))
loot.items=Array.from({length:75},(_,index)=>({id:index+1,target_id:"",kind:"password",username:"user"+pad(index),has_secret:true,verified:index>=20}))
for(const name of ["tgtTableBody","keysTableBody","lootTableBody"])context.document.getElementById(name)
context.tgtRenderTargets()
context.tgtRenderKeys()
context.tgtLootRender()
check("targets: one page of rows",ids("tgtTableBody").length===20&&ids("tgtTableBody")[0]==="t0",ids("tgtTableBody").length)
check("elements: one page of rows",ids("keysTableBody").length===20,ids("keysTableBody").length)
check("loot: one page of rows",ids("lootTableBody").length===20,ids("lootTableBody").length)
check("totals on the left of the bar",label("tgtPager")==="137 targets"&&label("keysPager")==="45 elements"&&label("lootPager")==="75 items")
elements.tgtTableBody.closest(".data-scroll").scrollTop=300
context.tgtGoToTablePage("targets",6)
check("last page, scrolled to the top",ids("tgtTableBody").join()===Array.from({length:17},(_,index)=>"t"+(120+index)).join()&&elements.tgtTableBody.scroller.scrollTop===0)
state.targetSearch="host-13"
context.tgtGoToTablePage("targets",0)
check("the search runs over every page",ids("tgtTableBody").join()==="t130,t131,t132,t133,t134,t135,t136"&&label("tgtPager")==="7 of 137")
check("a target outside the search is shown on its page",context.tgtShowTarget("t99")===true&&state.targetSearch===""&&state.pages.targets===4&&ids("tgtTableBody").includes("t99"))
check("the shown row is scrolled to and marked",elements.tgtTableBody.children.find((row)=>row.dataset.rowId==="t99").shown&&elements.tgtTableBody.children.find((row)=>row.dataset.rowId==="t99").names.has("is-found"))
check("a target by name, as after a create or an import",context.tgtShowTargetNamed(" HOST-000 ")===true&&state.pages.targets===0)
check("an unknown target changes nothing",context.tgtShowTarget("gone")===false&&context.tgtShowTargetNamed("")===false&&state.pages.targets===0)
state.pages.targets=6
state.targets=state.targets.slice(0,30)
context.tgtRenderTargets()
check("a shorter list falls back to its last page",state.pages.targets===1&&ids("tgtTableBody").length===10)
context.tgtGoToTablePage("elements",2)
context.tgtSetManualOnly(true)
check("a filter chip goes to page 1",state.pages.elements===0&&label("keysPager")==="23 of 45")
check("a new element is shown on its page, filters off",context.tgtShowKey("key43")===true&&state.manualOnly===false&&state.pages.elements===2&&ids("keysTableBody").includes("Key43"))
loot.selected.add(1)
loot.revealed.set(1,"Winter2024!")
context.tgtGoToTablePage("loot",3)
loot.selected.add(61)
context.tgtLootRender()
check("a revealed secret is only on its own page",!elements.lootTableBody.html.includes("Winter2024!"))
check("the report button counts the selection of every page",Array.from(loot.selected).join()==="1,61"&&elements.lootReportBtn.disabled===false)
context.tgtGoToTablePage("loot",0)
check("selection and revealed secret come back with the page",elements.lootTableBody.html.includes("Winter2024!")&&/data-loot-id="1"[\s\S]*?checked/.test(elements.lootTableBody.html.split("</tr>")[0]))
context.tgtGoToTablePage("loot",2)
loot.filters.verifiedOnly=true
context.tgtLootFiltersChanged()
check("a loot filter goes to page 1",state.pages.loot===0&&ids("lootTableBody")[0]==="21")
loot.filters.verifiedOnly=false
check("a new loot entry is shown on its page",context.tgtLootShowItem(75)===true&&state.pages.loot===3)
context.tgtSetPageSize("loot",50)
check("the page size is saved per tab",JSON.stringify(calls[calls.length-1])==='["targets.set_page_size",["loot",50]]'&&state.sizes.targets===20&&ids("lootTableBody").length===50&&state.pages.loot===0)
const targetsSource=read("UI","js","pages","targets.js"),lootSource=read("UI","js","pages","targets_loot.js")
check("the export keeps using the whole filtered list",/function tgtLootOpenExport\(\)\{\nconst list=tgtLootFilter\(tgtLootState\.items,tgtLootState\.filters\)/.test(lootSource))
check("searching goes to page 1",/const render=\(\)=>tgtGoToTablePage\(tab,0\)/.test(targetsSource)&&(lootSource.match(/tgtLootFiltersChanged\(\)/g)||[]).length===6)
check("the edit form brings up the page of its target",targetsSource.includes('if(!tgtFindRow("targets",target.id))tgtShowTarget(target.id)'))
check("the palette opens the target's page",read("UI","js","components","palette.js").includes("tgtRevealTarget(item.id)"))
check("an import shows the imported target",read("UI","js","pages","targets_import.js").includes("tgtShowTargetNamed((summary.targets||[])[0])"))
const page=read("UI","pages","targets.html"),css=read("UI","css","pages","targets.css")
check("every tab has a card, a scroller and a bar",(page.match(/tgt-table-wrap data-card/g)||[]).length===3&&(page.match(/class="data-scroll"/g)||[]).length===3&&(page.match(/<\/div>\n<div class="data-bar" id="(tgt|keys|loot)Pager"><\/div>\n<\/div>/g)||[]).length===3)
const headRule=css.match(/\.tgt-table th\{[^}]*\}/)[0]
check("the header keeps the opaque background of the shared style",!/background|backdrop|border-radius/.test(headRule)&&!/\.tgt-table th:(first|last)-child\{[^}]*radius/.test(css))
check("nothing scrolls outside the scroller",!/overflow|padding/.test(css.match(/\.tgt-table-wrap\.tgt-panel\.active\{[^}]*\}/)[0]))
context.tgtLoadPageSizes().then(()=>{
check("saved sizes are read, unknown ones are ignored",state.sizes.targets===50&&state.sizes.elements===10&&state.sizes.loot===50)
console.log("targets_pager: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
