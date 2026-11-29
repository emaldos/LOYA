const fs=require("fs")
const path=require("path")
const vm=require("vm")
const read=(...parts)=>fs.readFileSync(path.join(__dirname,"..","..",...parts),"utf8")
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("FAIL: "+name)}}
const dashboard=read("UI","css","pages","dashboard.css"),findings=read("UI","css","pages","reporting_findings.css"),notes=read("UI","css","pages","notes.css"),sidebar=read("UI","js","pages","notes_sidebar.js")
const gap=Number((dashboard.match(/^\.dash-kv-list\{[^}]*gap:(\d+)px/m)||[])[1])
check("live target card: four rows and their gaps fill the list of a 1x1 card, so no value is cut",dashboard.includes('.dash-card:is([data-size="1x1"],[data-size="2x1"]) .dash-kv-list{display:grid;align-content:start;grid-auto-rows:calc((100% - '+3*gap+'px)/4)}'))
check("live target card: a row may be as low as its share",/\.dash-card:is\(\[data-size="1x1"\],\[data-size="2x1"\]\) \.dash-kv\{min-height:0;/.test(dashboard))
check("findings list: the default of a counter cannot beat its severity colour",!/^\.rpt-sev-chip\{[^}]*--rpt-c:/m.test(findings)&&findings.includes(":where(.rpt-sev-chip){--rpt-c:var(--rpt-sev-info)}"))
check("findings list: the search box keeps room for its text",/^\.rpt-fw-tools \.rpt-search\{flex:1 1 150px\}/m.test(findings))
const start=sidebar.indexOf("function notesSbUpdateJump")
const names={button:new Set(["hidden"]),wrap:new Set()}
const toggles=(set)=>({toggle:(name,on)=>on?set.add(name):set.delete(name)})
const list={scrollTop:0,clientHeight:100,parentElement:{classList:toggles(names.wrap)}}
const context=vm.createContext({document:{getElementById:()=>({classList:toggles(names.button)})},notesSbList:()=>list,notesState:{selectedId:7},notesSb:{model:{sections:[]},items:[{type:"row",note:{id:7}}],lay:{tops:[500],heights:{row:30}}},NotesSidebar:{sectionPath:()=>["a"],rowIndex:()=>0}})
vm.runInContext(sidebar.slice(start,sidebar.indexOf("\nfunction ",start+1)),context)
context.notesSbUpdateJump()
check("notes list: it ends above the Current note button while the button shows",!names.button.has("hidden")&&names.wrap.has("has-jump"))
list.scrollTop=450
context.notesSbUpdateJump()
check("notes list: the full height comes back with the note in view",names.button.has("hidden")&&!names.wrap.has("has-jump"))
const reserved=Number((notes.match(/^\.notes-sb-listwrap\.has-jump \.notes-groups\{bottom:(\d+)px\}/m)||[])[1])
check("notes list: the reserved space is higher than the button",reserved>=36)
console.log("layout_fit: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
