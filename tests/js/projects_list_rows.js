const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
const CSS=read("UI","css","pages","projects.css")
const PAGE=read("UI","js","pages","projects.js")
const renders=[]
const listElement={set innerHTML(value){renders.push(String(value))},get innerHTML(){return renders[renders.length-1]||""},contains:()=>false}
const documentStub={listeners:{},addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)},dispatchEvent(){return true},querySelector:()=>null,querySelectorAll:()=>[],getElementById:(id)=>id==="projectsList"?listElement:null}
const calls=[]
let releaseTags=null
const tagsGate=new Promise((resolve)=>{releaseTags=resolve})
const projects=[{id:1,uid:"pj_a",name:"Acme <b>",status:"active",color:"teal",workspace_id:"w1",counts:{targets:2},client:"Acme"},{id:2,uid:"pj_b",name:"Beta",status:"on_hold",color:"blue",workspace_id:"w1",counts:{targets:0},archived:true},{id:3,uid:"pj_c",name:"Plain",status:"active",color:"red",workspace_id:"w1",counts:{targets:0}}]
function bridgeCall(name,args){
calls.push([name,args||[]])
if(name==="targets.list_workspaces")return Promise.resolve([{id:"w1",name:"Default",active:true}])
if(name==="projects.list")return Promise.resolve(projects)
if(name==="search.live_target")return Promise.resolve({target_id:""})
if(name==="tags.of")return tagsGate.then(()=>({pj_a:["web","retest","q4"],pj_b:["old"]}))
if(name==="tags.colors")return Promise.resolve({})
return Promise.resolve(null)
}
const sandbox={console,document:documentStub,window:{},module:{exports:{}},CustomEvent:function(type,init){this.type=type;this.detail=init&&init.detail},setTimeout,setInterval,clearInterval,Promise,Date,showToast:()=>{},bridgeCall}
vm.createContext(sandbox)
const run=(code)=>vm.runInContext(code,sandbox)
vm.runInContext(read("UI","js","components","extension-points.js"),sandbox,{filename:"extension-points.js"})
;["projects_model","projects_overview","projects_items","projects_timeline","projects_details","projects_transfer","projects"].forEach((name)=>vm.runInContext(read("UI","js","pages",name+".js"),sandbox,{filename:name+".js"}))
vm.runInContext(read("UI","js","components","tag-chips.js"),sandbox,{filename:"tag-chips.js"})
function nestedButtons(html){
let depth=0,nested=0
const tags=html.match(/<\/?button\b/g)||[]
tags.forEach((tag)=>{if(tag==="<button"){if(depth)nested++;depth++}else depth--})
return {nested,balanced:depth===0,count:tags.filter((tag)=>tag==="<button").length}
}
function rowsOf(html){return html.split('<div class="pj-list-row ').slice(1).map((part)=>'<div class="pj-list-row '+part)}
const tick=()=>new Promise((resolve)=>setTimeout(resolve,0))
async function main(){
run('projectsState.tagsByUid={pj_a:["web","retest","q4"]}')
const tagged=run('projectsListRowHtml({id:1,uid:"pj_a",name:"A",status:"active",color:"blue",counts:{targets:0}},true)')
const plain=run('projectsListRowHtml({id:3,uid:"pj_c",name:"C",status:"active",color:"red",counts:{targets:0}},false)')
eq("row: no button inside a button, with or without chips",[nestedButtons(tagged).nested,nestedButtons(tagged).balanced,nestedButtons(plain).nested,nestedButtons(plain).balanced],[0,true,0,true])
check("row: a container, not a button",/^<div class="pj-list-row pj-color-blue is-on has-tags">/.test(tagged)&&/<\/div>$/.test(tagged)&&/^<div class="pj-list-row pj-color-red">/.test(plain),tagged.slice(0,80))
eq("row: one open action, a real button that says which row is current",[(tagged.match(/data-project-id=/g)||[]).length,/<button type="button" class="pj-list-open" data-project-id="1" aria-current="true">/.test(tagged),/<button type="button" class="pj-list-open" data-project-id="3" aria-current="false">/.test(plain)],[1,true,true])
const open=tagged.slice(tagged.indexOf("<button"),tagged.indexOf("</button>"))
check("row: name, line and status sit in the open button, chips do not",open.includes("pj-list-name")&&open.includes("pj-list-sub")&&open.includes("pj-list-status")&&!open.includes("tg-chip"))
const after=tagged.slice(tagged.indexOf("</button>"))
eq("row: chips come after the open button and stay buttons of their own",[(after.match(/<button type="button" class="tg-chip/g)||[]).length,(after.match(/data-tg-open="/g)||[]).length,after.includes(">+1<"),after.includes('<div class="pj-list-tags">')],[2,2,true,true])
check("row: a row without tags has no tag strip",!plain.includes("pj-list-tags")&&!plain.includes("has-tags"))
check("row: nothing in the row needs a tabindex or a role to be reachable",!/tabindex|role="button"/.test(tagged))
check("page: the list click opens through data-project-id only",/const row=event\.target\.closest\("\[data-project-id\]"\)/.test(PAGE))
check("css: the open button covers the whole row",/\.pj-list-row\{[^}]*position:relative/.test(CSS)&&/\.pj-list-open::after\{[^}]*position:absolute;inset:-1px/.test(CSS))
check("css: chips sit above the open area and only chip buttons take the click",/\.pj-list-tags\{[^}]*position:relative;z-index:1[^}]*pointer-events:none\}/.test(CSS)&&/\.pj-list-tags button\{pointer-events:auto\}/.test(CSS))
check("css: keyboard focus shows on the whole row",/\.pj-list-open:focus-visible::after\{outline:2px solid var\(--accent-a\)/.test(CSS))
check("css: rows keep their height in the scrolling list",/\.pj-list-row\{[^}]*flex:0 0 auto/.test(CSS))
run("projectsState.tagsByUid={}")
renders.length=0
const refresh=run("projectsRefresh()").catch(()=>{})
await tick();await tick();await tick()
eq("load: no row is drawn before the tags are known",[renders.filter((html)=>html.includes("pj-list-row")).length,calls.some((call)=>call[0]==="tags.of")],[0,true])
releaseTags()
await refresh;await tick()
const withRows=renders.filter((html)=>html.includes("pj-list-row"))
check("load: rows are drawn after the tags arrive",withRows.length>0)
const signature=(html)=>rowsOf(html).map((row)=>[(row.match(/data-project-id="(\d+)"/)||[])[1],row.includes("pj-list-tags")])
eq("load: the first drawn rows already carry their chips, so no row shifts later",signature(withRows[0]||""),[["1",true],["3",false]])
check("load: every later draw has the same rows and chips",withRows.every((html)=>JSON.stringify(signature(html))===JSON.stringify(signature(withRows[0]))))
const full=withRows[withRows.length-1]||""
eq("list: whole list has no nested button",[nestedButtons(full).nested,nestedButtons(full).balanced],[0,true])
check("list: the name is escaped",full.includes("Acme &lt;b&gt;")&&!full.includes("<b>"))
const clicked=[]
sandbox.window.LoyaTags.openTagged=(tag)=>{clicked.push(tag)}
let stopped=0
const chip={getAttribute:(name)=>name==="data-tg-open"?"web":null,closest:(selector)=>selector==="[data-tg-open]"?chip:null}
sandbox.window.LoyaTags.onDocumentClick({target:chip,preventDefault(){},stopPropagation(){stopped++}})
eq("chip: a chip click opens the tag and never reaches the row",[clicked,stopped],[["web"],1])
console.log("projects_list_rows: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
