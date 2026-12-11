const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
const D=require(path.join(ROOT,"UI","js","pages","targets_data.js"))
const T=require(path.join(ROOT,"UI","js","pages","targets.js"))
const M=require(path.join(ROOT,"UI","js","pages","targets_loot_matrix.js"))
const shellSource=read("UI","js","pages","profiles_form_shell.js"),formSource=read("UI","js","pages","profiles_form.js"),lootSource=read("UI","js","pages","targets_loot.js"),matrixSource=read("UI","js","pages","targets_loot_matrix.js"),graphSource=read("UI","js","components","host-graph.js"),osintAreaSource=read("UI","js","pages","osint_data_area.js")
const page=read("UI","pages","targets.html"),css=read("UI","css","pages","profiles_data.css"),main=read("UI","windows","main.html")
check("points: per profile and workspace views are separate points",D.TGT_PROFILE_VIEW_POINT==="targets.profile_views"&&D.TGT_DATA_POINT==="targets.workspace_views")
const views=D.tgtProfileViewsFrom([{id:"graph",label:"Graph",icon:"icon-network",order:40,mount:()=>{}},{id:"loot",label:"Loot",icon:"key",order:10,mount:()=>{}},{id:"re use",label:"Reuse",order:20,mount:()=>{}},{id:"osint",label:"Clash",mount:()=>{}},{id:"form",label:"Clash",mount:()=>{}},{id:"broken",label:"No mount"},{id:"loot",label:"Twice",mount:()=>{}},{id:"late",mount:()=>{}},null])
check("profile views: sorted by order, ids cleaned, reserved and broken ones dropped",views.map((view)=>view.id).join(",")==="loot,reuse,graph,late")
check("profile views: icon without the prefix, label falls back to the id, default order",views[2].icon==="network"&&views[1].icon==="list"&&views[3].label==="late"&&views[3].order===100&&views[0].label==="Loot")
check("profile views: nothing registered gives an empty list",D.tgtProfileViewsFrom(undefined).length===0)
check("targets page: Profiles and Elements are the only tabs",JSON.stringify(T.TGT_TABS)==='["profiles","elements"]'&&[...page.matchAll(/class="tgt-tab[^"]*" data-tab="(\w+)"/g)].length===2&&!/data-tab="data"|<span>Data<\/span>/.test(page))
check("targets page: workspace data is a panel behind a button with a way back",page.includes('id="tgtWorkspaceDataBtn"')&&page.includes("<span>Workspace data</span>")&&[...page.matchAll(/data-tab-panel="workspace"/g)].length===2&&page.includes('id="pfDataBackBtn"')&&page.includes('id="pfDataNav"')&&!/style=|<style|<script/.test(page))
check("targets page: old deep links still land somewhere",T.tgtNormalizeTab("loot").tab==="workspace"&&T.tgtNormalizeTab("data").tab==="workspace"&&T.tgtNormalizeTab("workspace").tab==="workspace"&&T.tgtShownTab("workspace")==="profiles")
const notes=[]
const sandbox={console,notes,pfEd:{isNew:false,root:null,current:{kind:"host"},targetId:"t1",readOnly:false,open:true,invalid:new Set(),options:{}},tgtState:{workspaces:[{id:"w1",active:true},{id:"w2",active:false}],targets:[]},pfFormNotify:(message,kind)=>notes.push([message,kind]),pfFormDirty:()=>false,pfFormTargetName:()=>"dc01",tgtProfileViews:()=>views,LoyaProfileValues:{escape:(value)=>String(value)}}
vm.createContext(sandbox)
vm.runInContext(shellSource+"\nglobalThis.shell={pfShellViewOrder,pfShellViewStep,pfShellCountText,pfShellHashFor,pfShellParseHash,pfShellViewMode,pfShellSetView,pfShellViewSpecs,pfShellViews,pfShellViewContext,pfShellDisposeViews,pfShellViewState,pfShellWriteHash}",sandbox)
const S=sandbox.shell
check("switch: Form first, then the views by order, OSINT only when its view is loaded",S.pfShellViewSpecs().map((view)=>view.id).join(",")==="form,loot,reuse,graph,late"&&S.pfShellViewOrder(views,true).map((view)=>view.id).join(",")==="form,loot,reuse,osint,graph,late")
check("switch: an extension cannot replace Form or OSINT",S.pfShellViewOrder([{id:"osint",label:"X",order:1},{id:"form",label:"Y",order:2}],true).map((view)=>view.label).join(",")==="Form,OSINT")
const ids=["form","loot","reuse","osint","graph"]
check("keyboard: arrows wrap, Home and End jump",S.pfShellViewStep(ids,"form","ArrowRight")==="loot"&&S.pfShellViewStep(ids,"graph","ArrowRight")==="form"&&S.pfShellViewStep(ids,"form","ArrowLeft")==="graph"&&S.pfShellViewStep(ids,"reuse","Home")==="form"&&S.pfShellViewStep(ids,"reuse","End")==="graph"&&S.pfShellViewStep(ids,"reuse","a")===""&&S.pfShellViewStep([],"x","ArrowRight")==="")
check("keyboard: Alt+Shift+digit picks a view and form keys stay out of the other views",/event\.altKey&&event\.shiftKey&&!event\.ctrlKey&&!event\.metaKey&&\/\^Digit\[1-9\]\$\/\.test\(event\.code\|\|""\)/.test(formSource)&&formSource.includes('if(pfEd.root.classList.contains("is-view")){')&&formSource.indexOf('classList.contains("is-view")')<formSource.indexOf("pfShellFocusFinder();return}"))
check("counts: numbers only, capped, nothing for unknown",S.pfShellCountText(0)==="0"&&S.pfShellCountText(12)==="12"&&S.pfShellCountText("7")==="7"&&S.pfShellCountText(1000)==="999+"&&S.pfShellCountText(null)===""&&S.pfShellCountText(undefined)===""&&S.pfShellCountText("x")===""&&S.pfShellCountText(-1)===""&&S.pfShellCountText("")==="")
check("hash: format and parse round trip",S.pfShellHashFor("t 1/x","loot")==="#targets/profile/t%201%2Fx/loot"&&JSON.stringify(S.pfShellParseHash("#targets/profile/t%201%2Fx/loot"))==='{"targetId":"t 1/x","view":"loot","sub":""}'&&S.pfShellParseHash("#targets/profile/t1").view==="form")
check("hash: OSINT carries its view, Graph is the default and stays out of the hash",S.pfShellHashFor("t1","osint","table")==="#targets/profile/t1/osint/table"&&S.pfShellHashFor("t1","osint","graph")==="#targets/profile/t1/osint"&&S.pfShellHashFor("t1","osint","nope")==="#targets/profile/t1/osint"&&S.pfShellHashFor("t1","loot","table")==="#targets/profile/t1/loot"&&S.pfShellParseHash("#targets/profile/t1/osint/table").sub==="table"&&S.pfShellParseHash("#targets/profile/t1/osint").sub==="graph"&&S.pfShellParseHash("#targets/profile/t1/osint/cards").sub==="graph"&&S.pfShellParseHash("#targets/profile/t1/loot/table")===null)
check("hash: anything else is ignored",S.pfShellParseHash("")===null&&S.pfShellParseHash("#notes/1")===null&&S.pfShellParseHash("#targets/profile/")===null&&S.pfShellParseHash("#targets/profile/a/b/c")===null&&S.pfShellParseHash("#targets/profile/%E0%A4%A/loot")===null&&S.pfShellParseHash("#targets/profile/t1/<x>")===null)
check("view: Form by default",S.pfShellViewMode()==="form")
S.pfShellSetView("reuse")
check("view: the pick is remembered for the workspace",S.pfShellViewMode()==="reuse"&&S.pfShellViews.get("w1")==="reuse")
sandbox.tgtState.workspaces=[{id:"w1",active:false},{id:"w2",active:true}]
check("view: another workspace starts on Form",S.pfShellViewMode()==="form")
S.pfShellSetView("graph")
sandbox.tgtState.workspaces=[{id:"w1",active:true},{id:"w2",active:false}]
check("view: each workspace keeps its own last view",S.pfShellViewMode()==="reuse"&&S.pfShellViews.get("w2")==="graph")
S.pfShellSetView("nope")
check("view: an unknown view falls back to Form",S.pfShellViewMode()==="form")
S.pfShellSetView("osint")
check("view: OSINT is not offered when its view is not loaded",S.pfShellViewMode()==="form")
sandbox.pfEd.isNew=true
S.pfShellSetView("loot")
check("view: a new profile stays on Form and says why",S.pfShellViewMode()==="form"&&notes.length===1&&notes[0][0]==="Save the profile first, the Loot view works on a saved profile"&&notes[0][1]==="error")
sandbox.pfEd.isNew=false
S.pfShellViews.set("w1","gone")
check("view: a remembered view that no longer exists opens Form",S.pfShellViewMode()==="form")
const context=S.pfShellViewContext("loot")
check("context: the view gets this target and nothing wider",context.target_id==="t1"&&context.target_name==="dc01"&&context.kind==="host"&&context.read_only===false&&context.workspace_id==="w1"&&typeof context.show==="function"&&typeof context.refreshCounts==="function"&&Array.isArray(context.targets()))
let cleaned=0
S.pfShellViewState.cleanups.set("loot",()=>{cleaned++})
S.pfShellViewState.cleanups.set("bad",()=>{throw new Error("boom")})
S.pfShellViewState.hosts.set("loot",{})
S.pfShellViewState.counts.set("loot",3)
const tokenBefore=S.pfShellViewState.countToken
S.pfShellDisposeViews()
check("dispose: every cleanup runs, state is emptied, late counts are dropped",cleaned===1&&S.pfShellViewState.cleanups.size===0&&S.pfShellViewState.hosts.size===0&&S.pfShellViewState.counts.size===0&&S.pfShellViewState.countToken===tokenBefore+1)
check("dispose: runs before every repaint and on close",(shellSource.match(/pfShellDisposeViews\(\)/g)||[]).length>=4&&formSource.includes('if(typeof pfShellDisposeViews==="function")pfShellDisposeViews()')&&formSource.includes('pfShellWriteHash("")'))
check("shell: the switch is built from the registry with textContent",shellSource.includes('<div class="pf-segment pf-ed-view" role="tablist" aria-label="Views of this target"></div>')&&shellSource.includes('<div class="pf-ed-views is-hidden"></div>')&&shellSource.includes("label.textContent=view.label")&&shellSource.includes("badge.textContent=text")&&!/data-view="(loot|reuse|graph)"/.test(shellSource))
check("shell: hash follows the view and a hash change opens it",shellSource.includes('window.addEventListener("hashchange",pfShellOnHash)')&&shellSource.includes("pfShellWriteHash(mode)")&&shellSource.includes("history.replaceState("))
const L=new Function("LoyaExtensions","bridgeCall",lootSource+";return{tgtLootRowHtml,tgtLootViewEmptyState,tgtLootViewCount,tgtLootView,tgtLootFilter}")
const lootPoints=[]
const lootCalls=[]
const loot=L({register:(point,spec)=>lootPoints.push([point,spec])},(name,args)=>{lootCalls.push([name,args]);return Promise.resolve([{id:1},{id:2}])})
const item={id:5,target_id:"t1",target_name:"<dc>",kind:"password",username:"<alice>",has_secret:true,source:"s",note:"",verified:false}
const wide=loot.tgtLootRowHtml(item,new Map(),new Set()),narrow=loot.tgtLootRowHtml(item,new Map(),new Set(),true)
check("loot view: the row drops the profile cell and stays escaped",wide.includes("&lt;dc&gt;")&&!narrow.includes("&lt;dc&gt;")&&narrow.includes("&lt;alice&gt;")&&(wide.match(/<td/g)||[]).length===(narrow.match(/<td/g)||[]).length+1&&!narrow.includes("<alice>"))
check("loot view: registered as the first per profile view",lootPoints.length===1&&lootPoints[0][0]==="targets.profile_views"&&lootPoints[0][1].id==="loot"&&lootPoints[0][1].order===10&&lootPoints[0][1].icon==="key"&&["mount","refresh","count"].every((key)=>typeof lootPoints[0][1][key]==="function"))
const none=loot.tgtLootViewEmptyState(0,0,""),filtered=loot.tgtLootViewEmptyState(4,0,""),broken=loot.tgtLootViewEmptyState(0,0,"No answer")
check("loot view: empty, filtered and failed states differ",none.title==="No loot for this target yet"&&none.action==="add"&&filtered.title==="No loot matches these filters"&&filtered.button===""&&broken.action==="retry"&&broken.text==="No answer"&&loot.tgtLootViewEmptyState(4,2,"")===null)
check("loot view: the list is filtered by target id on the server",lootSource.includes('bridgeCall("loot.list",[{target_id:target}])')&&loot.tgtLootViewCount({})===null)
loot.tgtLootViewCount({target_id:"t9"}).then((count)=>{
check("loot view: the count asks for this target only",count===2&&JSON.stringify(lootCalls[0])==='["loot.list",[{"target_id":"t9"}]]')
return finish()
})
function finish(){
check("loot view: no ids, so the workspace table next to it keeps working",!/id="/.test(lootSource.slice(lootSource.indexOf("const TGT_LOOT_VIEW_HTML"),lootSource.indexOf("function tgtLootViewPart")))&&!/style=/.test(lootSource))
check("loot view: the profile overview links to the view, not to a Data tab",lootSource.includes("Open the Loot view")&&!/Data, Loot/.test(lootSource)&&lootSource.includes('pfShellSetView("loot")'))
M.lmState.scopeTarget=""
M.lmState.filters.target_id="t2"
check("reuse: the workspace matrix keeps its profile filter",M.lmFiltersPayload().target_id==="t2"&&M.lmFiltersPayload().focus_target_id===""&&M.lmToolbarHtml(M.lmState,{services:[]},[{id:"t2",name:"web"}],[]).includes('data-lm-filter="target_id"'))
check("reuse: opening it in a profile scopes it to that target",M.lmSetScope({target_id:"t1"})===true&&M.lmSetScope({target_id:"t1"})===false&&M.lmState.scopeTarget==="t1"&&M.lmState.data===null)
const payload=M.lmFiltersPayload()
check("reuse: the target goes to the server as the focus and the profile filter is left out",payload.focus_target_id==="t1"&&payload.target_id===""&&!M.lmToolbarHtml(M.lmState,{services:[]},[{id:"t2",name:"web"}],[]).includes('data-lm-filter="target_id"')&&M.lmToolbarHtml(M.lmState,{services:[]},[],[]).includes('data-lm-filter="service"'))
check("reuse: the summary says whose credentials are listed",M.lmScopeSummary({rows:[{target_id:"t1"},{target_id:"t2"},{target_id:""}]})==="1 from this target, 2 from other profiles."&&M.lmScopeSummary(null)===""&&M.lmSummaryLine({rows:[{target_id:"t1"}],totals:{rows:1,columns:2,checks:3,reused:0}})==="1 credential, 2 hosts, 3 checks, 0 reused. 1 from this target, 0 from other profiles.")
check("reuse: empty state names the target, a filter keeps the filter text",M.lmEmptyHtml({rows:[]},{target_id:"t2"},true).includes("No credential reuse for this target yet")&&M.lmEmptyHtml({rows:[]},{reused_only:true},true).includes("No credential matches")&&M.lmEmptyHtml({rows:[]},{},false).includes("No credentials to compare yet")&&M.lmEmptyHtml({rows:[{}]},{},true)==="")
check("reuse: no count without a target",M.lmCount({})===null&&M.lmCount(null)===null)
M.lmSetScope({})
check("reuse: back in the workspace the scope is gone",M.lmState.scopeTarget===""&&M.lmFiltersPayload().target_id==="t2")
M.lmState.filters.target_id=""
check("reuse: registered for the workspace and per profile",matrixSource.includes('LoyaExtensions.register("targets.workspace_views",{id:"reuse"')&&matrixSource.includes('LoyaExtensions.register("targets.profile_views",{id:"reuse",label:"Reuse",icon:"table",order:20,mount:lmMount,refresh:lmRefresh,count:lmCount})'))
check("graph: registered for the workspace only, the target graph is part of OSINT",graphSource.includes('LoyaExtensions.register("targets.workspace_views",{id:"graph"')&&!graphSource.includes('LoyaExtensions.register("targets.profile_views"'))
const bare={console,pfEd:{isNew:false,root:null,current:{kind:"host"},targetId:"t1",readOnly:false,open:true,invalid:new Set(),options:{}},tgtState:{workspaces:[{id:"w1",active:true}],targets:[]},pfFormNotify:()=>{},pfFormDirty:()=>false,pfFormTargetName:()=>"dc01",tgtProfileViews:()=>[],LoyaOsintView:{takeChanged:()=>false,isMounted:()=>false,hide:()=>{},mount:()=>{},mode:()=>"graph",setMode:()=>true},LoyaProfileValues:{escape:(value)=>String(value)}}
vm.createContext(bare)
vm.runInContext(shellSource+"\nglobalThis.shell={pfShellParseHash,pfShellViewMode,pfShellSetView,pfShellViews,pfShellViewSpecs}",bare)
bare.shell.pfShellSetView("graph")
check("graph: an old Graph link or remembered view lands on OSINT",bare.shell.pfShellViewSpecs().map((view)=>view.id).join(",")==="form,osint"&&bare.shell.pfShellViews.get("w1")==="osint"&&bare.shell.pfShellViewMode()==="osint"&&JSON.stringify(bare.shell.pfShellParseHash("#targets/profile/t1/graph"))==='{"targetId":"t1","view":"osint","sub":"graph"}')
check("osint: the per profile overview stays a workspace view",osintAreaSource.includes('LoyaExtensions.register("targets.workspace_views",{id:"osint"'))
check("osint: no encryption block in the workspace overview or in any per target view",!/encryption|osvOpenSecurity|osd-banners/i.test(osintAreaSource)&&[lootSource.slice(lootSource.indexOf("const tgtLootView=")),matrixSource,graphSource].every((source)=>!/encryption at rest|osvOpenSecurity/i.test(source))&&!/encryption/i.test(shellSource))
check("no registration is left on the old point",[lootSource,matrixSource,graphSource,osintAreaSource,shellSource].every((source)=>!source.includes('"targets.data_views"')))
check("css: views hide the form, keep the unsaved bar, fit small windows",css.includes(".pf-ed.is-view > .pf-ed-main { display: none; }")&&css.includes(".pf-ed.is-view > .pf-ed-bar.is-clean { display: none; }")&&css.includes(".pf-ed-view-count:empty { display: none; }")&&css.includes(".pf-ed.is-narrow .pf-ed-view > button > .icon { display: none; }")&&css.includes(".pf-ed-view-host {"))
check("css: one rule per line, no blank lines, tokens only",css.split("\n").filter((line)=>line.trim()).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line.trim()))&&!/\n\n/.test(css)&&!/#[0-9a-f]{3,8}\b/i.test(css.slice(css.indexOf(".pf-data-title"))))
const order=["js/components/extension-points.js","js/pages/targets_data.js","js/pages/targets_loot.js","js/pages/targets_loot_matrix.js","js/pages/profiles_form_shell.js"].map((name)=>main.indexOf('src="../'+name+'"'))
check("main.html: the registry loads before the views and the shell",order.every((index,position)=>index>0&&(position===0||index>order[position-1])),order.join(","))
const longDash=new RegExp("["+String.fromCharCode(8211,8212)+"]")
const own=[shellSource,lootSource,matrixSource,read("UI","js","pages","targets_data.js"),read("UI","js","pages","targets.js"),read("UI","js","components","extension-points.js"),page,css,read("tests","js","target_views.js")]
check("own files: no long dashes, LF only",own.every((text)=>!longDash.test(text)&&!text.includes("\r")))
console.log((failed?"FAIL":"PASS")+" target_views: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
