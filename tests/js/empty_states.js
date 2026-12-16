const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","empty-state.js")
const CSS=read("UI","css","empty-states.css")
const MAIN=read("UI","windows","main.html")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function makeElement(tag){
const classes=new Set()
const node={tagName:tag,attributes:{},children:[],parentNode:null,textContent:"",
classList:{add:(name)=>classes.add(name),contains:(name)=>classes.has(name)},
setAttribute(name,value){this.attributes[name]=String(value)},
getAttribute(name){return Object.prototype.hasOwnProperty.call(this.attributes,name)?this.attributes[name]:null},
appendChild(child){child.parentNode=this;this.children.push(child);return child},
insertBefore(child,before){child.parentNode=this;const at=before?this.children.indexOf(before):-1;if(at===-1)this.children.push(child);else this.children.splice(at,0,child);return child},
remove(){if(this.parentNode)this.parentNode.children=this.parentNode.children.filter((item)=>item!==this)},
querySelector(selector){return selector===":scope>.empty-art"?this.children.find((child)=>child.className&&child.className.split(" ").indexOf("empty-art")!==-1)||null:null}}
Object.defineProperty(node,"firstChild",{get(){return this.children[0]||null}})
Object.defineProperty(node,"className",{get:()=>Array.from(classes).join(" "),set:(text)=>{classes.clear();String(text).split(/\s+/).filter(Boolean).forEach((name)=>classes.add(name))}})
return node
}
function load(withDocument){
const context={module:{exports:{}}}
if(withDocument)context.document={createElement:(tag)=>makeElement(tag)}
vm.createContext(context)
vm.runInContext(SOURCE,context)
return context.module.exports
}
const E=load(true)
const WANTED=["notes","commands","targets","projects","chains","reports","findings","loot","osint","search","terminal","chat"]
check("twelve kinds",WANTED.every((kind)=>E.KINDS.indexOf(kind)!==-1)&&E.KINDS.length===12)
const files=fs.readdirSync(path.join(ROOT,"Assets","icons","empty")).filter((name)=>name.endsWith(".svg")).sort()
check("one local drawing per kind",JSON.stringify(files)===JSON.stringify(E.KINDS.map((kind)=>kind+".svg").sort()),files.join(","))
check("drawings are small local line art",files.every((name)=>{const text=read("Assets","icons","empty",name);return text.length<1500&&text.indexOf('viewBox="0 0 96 96"')!==-1&&text.indexOf('fill="none"')!==-1&&!/https?:\/\/(?!www\.w3\.org\/2000\/svg)/.test(text)&&!/<script|<image|<style/.test(text)}))
check("every kind has its mask rule with the webkit twin",E.KINDS.every((kind)=>CSS.indexOf('.empty-art[data-empty-art="'+kind+'"] .empty-art-ink{-webkit-mask-image:url(../../Assets/icons/empty/'+kind+'.svg);mask-image:url(../../Assets/icons/empty/'+kind+'.svg)}')!==-1))
const art=E.art("targets")
check("art markup",art==='<span class="empty-art" data-empty-art="targets" aria-hidden="true"><span class="empty-art-ink"><span class="empty-art-sweep"></span></span></span>',art)
check("small art",E.art("chat","small").indexOf('class="empty-art is-small"')!==-1)
check("unknown kind draws nothing",E.art("nope")===""&&E.art("")===""&&E.art(null)===""&&E.artForIcon("icon-warning")==="")
check("unknown size is ignored",E.art("notes",'x" onload="1').indexOf("onload")===-1)
check("icon names map to drawings",E.kindForIcon("icon-target")==="targets"&&E.kindForIcon("icon-key")==="loot"&&E.kindForIcon("icon-search")==="search"&&E.kindForIcon("osint-graph")==="osint"&&E.kindForIcon("osint-filter")==="search")
check("icon art",E.artForIcon("icon-key").indexOf('data-empty-art="loot"')!==-1)
const full=E.html("notes",{title:"No notes yet",text:"Notes you write appear here.",actions:[{label:"Create a note",action:"new",primary:true},{label:"Import",action:"import",disabled:true,title:"Read only"}]})
check("full state has the drawing, one sentence and the actions",full.indexOf('class="empty-state" data-empty-kind="notes"')!==-1&&full.indexOf('data-empty-art="notes"')!==-1&&full.indexOf('<div class="empty-state-title">No notes yet</div>')!==-1&&full.indexOf('<div class="empty-state-text">Notes you write appear here.</div>')!==-1&&full.indexOf('class="empty-state-btn is-primary" data-empty-act="new"')!==-1&&full.indexOf('data-empty-act="import" disabled title="Read only"')!==-1)
const hostile=E.html("search",{title:'<img src=x onerror=1>',text:'"quoted" & <b>',actions:[{label:"<i>go</i>",action:'a"b'}]})
check("text is escaped",hostile.indexOf("<img")===-1&&hostile.indexOf("<b>")===-1&&hostile.indexOf("<i>")===-1&&hostile.indexOf('a"b')===-1&&hostile.indexOf("&lt;img src=x onerror=1&gt;")!==-1)
check("no actions row without actions",E.html("chat",{title:"x"}).indexOf("empty-state-actions")===-1)
check("compact state uses the small drawing",E.html("terminal",{title:"x",compact:true}).indexOf('class="empty-state is-compact"')!==-1&&E.html("terminal",{title:"x",compact:true}).indexOf("empty-art is-small")!==-1)
const host=makeElement("div")
host.appendChild(makeElement("b"))
E.decorate(host,"commands")
check("decorate puts the drawing first",host.children.length===2&&host.children[0].className==="empty-art"&&host.children[0].attributes["data-empty-art"]==="commands"&&host.children[0].attributes["aria-hidden"]==="true"&&host.classList.contains("has-empty-art"))
E.decorate(host,"search")
check("decorate replaces the old drawing",host.children.length===2&&host.children[0].attributes["data-empty-art"]==="search")
const plain=makeElement("div")
E.decorate(plain,"nope")
check("decorate ignores an unknown kind",plain.children.length===0&&!plain.classList.contains("has-empty-art")&&E.decorate(null,"notes")===null)
const headless=load(false)
check("without a document the string helpers still work",headless.artNode("notes")===null&&headless.node("notes",{})===null&&headless.art("notes")!==""&&headless.decorate({},"notes")!==undefined)
const lines=CSS.split("\n").filter(Boolean)
check("one rule per line",lines.every((line)=>/^(@|[.:a-z\[])/i.test(line)&&line.trim().endsWith("}")))
check("no comments, no remote address, no raw viewport units",CSS.indexOf("/*")===-1&&!/https?:/.test(CSS)&&!/\d(vw|vh)\b(?!\*)/.test(CSS))
const keyframes=lines.filter((line)=>line.startsWith("@keyframes"))
check("idle motion animates transform and opacity only",keyframes.length===2&&keyframes.every((line)=>(line.match(/[{;]\s*([a-z-]+):/g)||[]).every((item)=>/(transform|opacity):$/.test(item))))
check("static under Motion Reduce and on WebKitGTK",CSS.indexOf('html[data-motion="reduce"] :is(.empty-art-ink,.empty-art-sweep),html.engine-webkit :is(.empty-art-ink,.empty-art-sweep){animation:none}')!==-1&&CSS.indexOf('html[data-motion="reduce"] .empty-art-sweep,html.engine-webkit .empty-art-sweep{display:none}')!==-1)
check("drawing uses the accent colors",CSS.indexOf("--empty-ink-a:var(--accent-a)")!==-1&&CSS.indexOf("--empty-ink-b:var(--accent-b)")!==-1)
check("a hidden list stays hidden",CSS.indexOf(".has-empty-art:not(.hidden,.is-hidden,[hidden]){display:flex")!==-1)
check("no backdrop filter",CSS.indexOf("backdrop-filter")===-1)
check("stylesheet and script are linked once",MAIN.split('href="../css/empty-states.css"').length===2&&MAIN.split('src="../js/components/empty-state.js"').length===2)
const order=(name)=>MAIN.indexOf(name)
check("the helper loads before the pages that call it",order("components/empty-state.js")<order("js/pages/")&&order("components/empty-state.js")<order("components/terminal.js"))
const SITES=[["UI/js/pages/targets.js","EmptyState.artForIcon(icon)"],["UI/js/pages/notes_sidebar.js",'EmptyState.art(narrowed?"search":"notes")'],["UI/js/pages/commands.js",'EmptyState.decorate(empty,"commands")'],["UI/js/pages/projects.js",'EmptyState.art("projects")'],["UI/js/pages/chains.js",'EmptyState.art("chains")'],["UI/js/pages/chains_history.js",'EmptyState.art(filtered?"search":"chains")'],["UI/js/pages/reporting.js",'EmptyState.art("reports")'],["UI/js/pages/reporting_findings.js",'EmptyState.decorate(emptyRow,st.findings.length?"search":"findings")'],["UI/js/pages/osint_view.js","EmptyState.decorate(box,EmptyState.kindForIcon(icon))"],["UI/js/components/terminal.js",'EmptyState.art("terminal","small")'],["UI/js/components/team-chat-messages.js",'EmptyState.decorate(empty,"chat")']]
SITES.forEach((site)=>{
const text=read(...site[0].split("/"))
const at=text.indexOf(site[1])
check("adopted in "+site[0],at!==-1)
check("guarded in "+site[0],at!==-1&&text.lastIndexOf('typeof EmptyState!=="undefined"',at)>at-90)
})
console.log("empty_states: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
