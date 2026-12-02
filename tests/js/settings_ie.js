const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","settings.js"),"utf8")
function fn(name){
const start=source.indexOf("\nfunction "+name+"(")
if(start<0)throw new Error("missing "+name)
const end=source.indexOf("\nfunction ",start+1)
return source.slice(start,end<0?undefined:end)
}
function constant(name){
const match=new RegExp("\nconst "+name+"=([^\n]*(?:\n(?!const |function )[^\n]*)*)").exec(source)
if(!match)throw new Error("missing "+name)
return new Function("return "+match[1])()
}
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function harness(state){
const calls=[],statuses=[],confirms=[]
const els={setTagNew:{value:state.newTag||""},setTagLinked:{checked:!!state.linked}}
const env={
setState:{tagSelected:new Set(state.tags||[]),rb:state.rb||[],rbSearch:"",rbSelected:new Set(),tags:[]},
document:{getElementById:(id)=>els[id]||{value:"",checked:false}},
bridgeCall:(name,args)=>{calls.push([name,args]);return Promise.resolve(state.reply?state.reply(name,args):{commands_notes:0,linked:0,notes:0,note_tags:0})},
appConfirm:(msg)=>{confirms.push(msg);return Promise.resolve(state.confirm)},
setStatus:(id,msg,err)=>statuses.push([id,msg,!!err]),
setRefreshTags:()=>Promise.resolve(),
setRefreshRb:()=>Promise.resolve(),
RB_TYPE_LABELS:{},
SET_IE_DUP_ACTS:constant("SET_IE_DUP_ACTS"),
}
const names=Object.keys(env)
const mod=new Function(...names,fn("setIeDupActs")+fn("setIeResultText")+fn("setFilteredRb")+fn("setRbReport")+fn("setDoPurgeNow")+";return{setIeDupActs,setIeResultText,setDoPurgeNow}")(...names.map((n)=>env[n]))
return {mod,calls,statuses,confirms,env}
}
const tick=()=>new Promise((r)=>setTimeout(r,0))
async function main(){
const h0=harness({})
check("old tags table is gone from settings.js",source.indexOf("setTagTableBody")<0&&source.indexOf("function setTagApply(")<0&&source.indexOf("function setRefreshTags(")<0)
const cardsHost=new Function("setState","setEscapeHtml","LoyaExtensions","document",fn("setExtensionApi")+fn("setMountExtensionCard")+fn("setMountExtensionCards")+";return setMountExtensionCards")
class FakeNode{constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.className="";this.textContent="";this.innerHTML="";this.parent=null}
appendChild(child){child.parent=this;this.children.push(child);return child}
remove(){if(this.parent)this.parent.children=this.parent.children.filter((item)=>item!==this)}
get childNodes(){return this.children}
get classList(){const node=this;return {contains:(name)=>String(node.className).split(" ").indexOf(name)>=0}}
querySelector(selector){const walk=(node)=>{for(const child of node.children){if(selector.split(",").indexOf(child.tagName)>=0)return child;const found=walk(child);if(found)return found}return null};return walk(this)}}
const panels=["tags","update","extensions"].map((section)=>{const panel=new FakeNode("div");panel.dataset.tabPanel=section;return panel})
const mounted=[]
const specs=[{id:"tags.all_kinds",section:"tags",title:"Tags",order:10,mount:(container,context)=>{mounted.push(["tags",context.section]);container.appendChild(new FakeNode("h3"));return ()=>mounted.push(["cleanup"])}},{id:"diagnostics",section:"update",title:"Diagnostics",order:90,mount:(container)=>{container.appendChild(new FakeNode("div"))}},{id:"broken",section:"extensions",title:"Broken",mount:()=>{throw new Error("boom")}},{id:"nowhere",section:"missing",title:"Nowhere",mount:()=>mounted.push(["nowhere"])}]
const cardState={extensionCleanup:null}
const fakeDocument={createElement:(tag)=>new FakeNode(tag),querySelectorAll:()=>panels}
const consoleWarn=console.warn;console.warn=()=>{}
const mountCards=cardsHost(cardState,(text)=>String(text),{list:()=>specs},fakeDocument)
mountCards()
console.warn=consoleWarn
const hostOf=(panel)=>panel.children.find((child)=>child.className==="set-ext-cards")
check("settings cards: each card mounts in its own section with {section}",mounted.length===1&&mounted[0][0]==="tags"&&mounted[0][1]==="tags"&&hostOf(panels[0])&&hostOf(panels[1]),JSON.stringify(mounted))
check("settings cards: a card with its own heading drops the box title",hostOf(panels[0]).children[0].children.every((child)=>child.className!=="set-box-title"))
check("settings cards: the box title shows for a card without a heading",hostOf(panels[1]).children[0].children[0].className==="set-box-title"&&hostOf(panels[1]).children[0].children[0].textContent==="Diagnostics")
check("settings cards: a broken card shows a message and the page goes on",String(hostOf(panels[2]).children[0].children[1].innerHTML).indexOf("could not be loaded")>=0)
console.warn=()=>{}
mountCards()
console.warn=consoleWarn
check("settings cards: mounting again cleans up and does not duplicate",mounted.filter((item)=>item[0]==="cleanup").length===1&&panels[0].children.filter((child)=>child.className==="set-ext-cards").length===1)
check("settings init mounts the cards",fn("initSettings").indexOf("setMountExtensionCards()")>=0)
// S10/S4 result text
const txt=h0.mod.setIeResultText({added:2,replaced:1,overwritten:0,skipped:3,bad:1,invalid:4})
check("ie result shows failed and invalid",txt.includes("Failed:1")&&txt.includes("ignored:4"),txt)
check("ie result hides invalid when zero",!h0.mod.setIeResultText({added:1}).includes("ignored"))
check("ie result shows merged and copied for profiles",h0.mod.setIeResultText({added:1,merged:2,copied:3,replaced:0,skipped:0}).includes("Merged:2")&&h0.mod.setIeResultText({copied:3}).includes("Copied:3"))
check("ie result hides zero merged, copied and overwritten",!/Merged|Copied|Overwritten/.test(h0.mod.setIeResultText({added:1,merged:0,copied:0,overwritten:0})))
check("ie result still shows overwritten for notes",h0.mod.setIeResultText({overwritten:2}).includes("Overwritten:2"))
const entities=constant("SET_IE_ENTITIES")
check("profiles import offers Skip, Merge, Replace and Copy",JSON.stringify(h0.mod.setIeDupActs(entities.targets))==='["Skip","Merge","Replace","Copy"]',JSON.stringify(h0.mod.setIeDupActs(entities.targets)))
check("profiles import help names every decision",["Merge","Replace","Copy","Skip","Recycle Bin"].every((word)=>entities.targets.dupHelp.includes(word)))
check("other imports keep Skip, Replace and Overwrite",JSON.stringify(h0.mod.setIeDupActs(entities.notes))==='["Skip","Replace","Overwrite"]'&&JSON.stringify(h0.mod.setIeDupActs(entities.target_values))==='["Skip","Replace","Overwrite"]'&&JSON.stringify(h0.mod.setIeDupActs(undefined))==='["Skip","Replace","Overwrite"]')
check("confirm step uses the entity decisions and help",fn("setRenderImportConfirmStep").includes("setIeDupActs(cfg)")&&fn("setRenderImportConfirmStep").includes("cfg.dupHelp||SET_IE_DUP_HELP")&&!fn("setRenderImportConfirmStep").includes("SET_IE_DUP_ACTS.map"))
// Purge All uses the unfiltered list and purge_all
const h4=harness({confirm:true,rb:[{id:1,label:"x"}],reply:(n)=>n==="recycleBin.list"?[{id:1},{id:2},{id:3}]:3})
h4.mod.setDoPurgeNow();await tick();await tick();await tick()
check("purge: lists unfiltered",h4.calls[0][0]==="recycleBin.list"&&JSON.stringify(h4.calls[0][1])==='[""]')
check("purge: prompt counts all and hidden",h4.confirms[0]&&h4.confirms[0].includes("ALL 3")&&h4.confirms[0].includes("2 not shown"),h4.confirms[0])
check("purge: calls purge_all",h4.calls.some((c)=>c[0]==="recycleBin.purge_all"))
check("settings.js: no parallel restore",!/Promise\.all\(ids\.map\(\(id\)=>bridgeCall\("recycleBin\.restore"/.test(source))
check("settings.js: channel select is read",source.includes('getElementById("setUpChannel")'))
console.log("")
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main()
