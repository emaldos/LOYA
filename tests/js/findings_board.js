const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const B=require(path.join(ROOT,"UI","js","pages","findings_board_core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const HOSTILE='<img src=x onerror="alert(1)">'
const NOW=Date.parse("2026-12-11T12:00:00Z")
const TRANSITIONS={new:["confirmed","reported"],confirmed:["new","reported"],reported:["confirmed","retest","fixed"],retest:["reported","fixed"],fixed:["reported","retest"]}
const raw=[
{id:1,uid:"a",report_id:10,report_title:"Web test",project_uid:"p1",title:"SQL injection",severity:"critical",cvss_score:9.8,column:"new",status:"open",targets:["web01","10.0.0.5"],tags:["web"],evidence_count:2,created_at:"2026-12-01T12:00:00+00:00",updated_at:"2026-12-10T12:00:00+00:00"},
{id:2,uid:"b",report_id:10,report_title:"Web test",project_uid:"p1",title:"Old TLS",severity:"low",cvss_score:null,column:"new",status:"open",targets:["web01"],tags:[],evidence_count:0,created_at:"2026-11-01T12:00:00+00:00",updated_at:"2026-12-11T11:00:00+00:00"},
{id:3,uid:"c",report_id:11,report_title:"Internal",project_uid:"",title:"SMB signing",severity:"medium",cvss_score:5.3,column:"reported",status:"accepted",accepted:true,targets:["dc01"],tags:["ad"],evidence_count:1,created_at:"2026-10-01T12:00:00+00:00",updated_at:"2026-12-02T12:00:00+00:00"},
{id:4,uid:"d",report_id:11,report_title:"Internal",project_uid:"",title:"Kerberoast",severity:"high",cvss_score:7.5,column:"retest",status:"retest",retest_status:"not_tested",targets:["DC01"],tags:[],evidence_count:0,created_at:"2026-12-05T12:00:00+00:00",updated_at:"2026-12-05T12:00:00+00:00"},
{id:5,uid:"e",report_id:12,report_title:"alpha",project_uid:"p2",title:HOSTILE,severity:HOSTILE,cvss_score:"9",column:HOSTILE,status:"open",targets:[HOSTILE,7,null],tags:[HOSTILE],evidence_count:-3,created_at:"bad",updated_at:"",last_move:{at:"2026-12-11T10:00:00+00:00",by:HOSTILE,from:"new",to:HOSTILE}},
{id:6,uid:"f",report_id:10,report_title:"Web test",project_uid:"p1",title:"Admin panel",severity:"high",cvss_score:8.1,column:"fixed",status:"fixed",retest_status:"fixed",retest_date:"2026-12-09",targets:[],tags:[],evidence_count:3,created_at:"2026-12-02T12:00:00+00:00",updated_at:"2026-12-09T12:00:00+00:00",last_move:{at:"2026-12-09T12:00:00+00:00",by:"Ana",from:"retest",to:"fixed"},moves:4},
{id:6,uid:"dup",title:"Duplicate id"},
{id:0,title:"No id"},
"text",null
]
const cards=B.normCards(raw)
const ids=(list)=>list.map((card)=>card.id)
eq("cards: bad rows and repeated ids are dropped",ids(cards),[1,2,3,4,5,6])
eq("cards: a hostile card falls back to safe values and keeps its text as text",[cards[4].severity,cards[4].column,cards[4].cvss_score,cards[4].targets,cards[4].evidence_count,cards[4].title,cards[4].last_move.to],["info","new",null,[HOSTILE],0,HOSTILE,""])
eq("columns: five in workflow order",B.COLUMNS,["new","confirmed","reported","retest","fixed"])
eq("filters: unknown values fall back",B.normFilters({severity:HOSTILE,sort:HOSTILE,report:"x",project:7,query:null}),{query:"",project:"",report:0,severity:"",target:"",sort:"severity"})
eq("filters: active only when something is set",[B.filtersActive({}),B.filtersActive({sort:"title"}),B.filtersActive({query:"  "}),B.filtersActive({target:"web01"})],[false,false,false,true])
eq("filter: project",ids(B.filterCards(cards,{project:"p1"})),[1,2,6])
eq("filter: report",ids(B.filterCards(cards,{report:11})),[3,4])
eq("filter: severity",ids(B.filterCards(cards,{severity:"high"})),[4,6])
eq("filter: target ignores case and matches whole names",[ids(B.filterCards(cards,{target:"dc01"})),ids(B.filterCards(cards,{target:"web"}))],[[3,4],[]])
eq("filter: every search word must match, across title, report, target, tag and state",[ids(B.filterCards(cards,{query:"web sql"})),ids(B.filterCards(cards,{query:"INTERNAL ad"})),ids(B.filterCards(cards,{query:"risk accepted"})),ids(B.filterCards(cards,{query:"not tested"})),ids(B.filterCards(cards,{query:"zzz"}))],[[1],[3],[3],[4],[]])
eq("filter: a hostile query is only text",ids(B.filterCards(cards,{query:"onerror"})),[5])
eq("filter: filters combine",ids(B.filterCards(cards,{project:"p1",severity:"high",query:"admin"})),[6])
eq("sort: severity then score then title",ids(B.sortCards(cards,"severity")),[1,6,4,3,2,5])
eq("sort: recently updated, undated last",ids(B.sortCards(cards,"updated")),[2,1,6,4,3,5])
eq("sort: oldest first puts undated first",ids(B.sortCards(cards,"age")),[5,3,2,1,6,4])
eq("sort: title ignores case",ids(B.sortCards(cards,"title")),[5,6,4,2,3,1])
eq("sort: report then severity",ids(B.sortCards(cards,"report")),[5,4,3,1,6,2])
eq("sort: an unknown key means severity and the input is not changed",[ids(B.sortCards(cards,HOSTILE)),ids(cards)],[[1,6,4,3,2,5],[1,2,3,4,5,6]])
const columns=B.buildColumns(cards,{sort:"severity"})
eq("columns: every card lands in its column, sorted",columns.map((column)=>[column.id,ids(column.cards)]),[["new",[1,2,5]],["confirmed",[]],["reported",[3]],["retest",[4]],["fixed",[6]]])
const narrowed=B.buildColumns(cards,{project:"p1",sort:"title"})
eq("columns: counts show filtered and total",narrowed.map((column)=>B.countLabel(column.count,column.total)),["2 of 3","0","0 of 1","0 of 1","1"])
eq("columns: sort applies inside a column",ids(narrowed[0].cards),[2,1])
eq("moves: allowed pairs come from the server table",[B.canMove(TRANSITIONS,"new","confirmed"),B.canMove(TRANSITIONS,"new","fixed"),B.canMove(TRANSITIONS,"new","new"),B.canMove(TRANSITIONS,"retest","fixed"),B.canMove(TRANSITIONS,HOSTILE,"new"),B.canMove(null,"new","confirmed"),B.canMove({new:["new",HOSTILE,"fixed"]},"new","fixed")],[true,false,false,true,false,false,true])
eq("moves: a self move in a tampered table is dropped",B.normTransitions({new:["new","confirmed"]}).new,["confirmed"])
eq("moves: menu for one new card",B.moveChoices(TRANSITIONS,[cards[0]]).map((choice)=>[choice.column,choice.enabled]),[["new",false],["confirmed",true],["reported",true],["retest",false],["fixed",false]])
eq("moves: a retest card may record the result on the way back",B.moveChoices(TRANSITIONS,[cards[3]]).find((choice)=>choice.column==="reported").results,["not_fixed","partially_fixed"])
eq("moves: a mixed selection shows how many can go",B.moveChoices(TRANSITIONS,[cards[0],cards[2],cards[3]]).map((choice)=>choice.able),[0,2,2,1,2])
eq("moves: a mixed selection gets no result choice",B.moveChoices(TRANSITIONS,[cards[0],cards[3]]).find((choice)=>choice.column==="reported").results,[])
eq("moves: only the cards that may move are sent",B.movableIds(TRANSITIONS,cards,"fixed"),[3,4])
const moved=B.applyMoved(cards,{column:"fixed",moved:[{id:4,to:"fixed",status:"fixed",retest_status:"fixed",retest_date:"2026-12-11",updated_at:"2026-12-11T12:00:00+00:00",last_move:{at:"2026-12-11T12:00:00+00:00",by:"Ana",from:"retest",to:"fixed"},moves:1},{id:99,to:"new"}],skipped:[{id:3,reason:"x"}]})
eq("moves: the answer updates the moved card only",[moved[3].column,moved[3].retest_status,moved[3].last_move.by,moved[2].column,moved.length,cards[3].column],["fixed","fixed","Ana","reported",6,"retest"])
eq("moves: a hostile answer cannot invent a column",B.applyMoved(cards,{moved:[{id:1,to:HOSTILE,status:HOSTILE}]})[0].column,"new")
eq("moves: summary names what moved and what stayed",[B.moveSummary({column:"fixed",moved:[1],skipped:[]}),B.moveSummary({column:"retest",moved:[1,2],skipped:[3]})],["1 finding moved to Fixed","2 findings moved to Retest, 1 left in place"])
eq("age: short labels",[B.ageLabel("2026-12-11T11:59:40Z",NOW),B.ageLabel("2026-12-11T11:15:00+00:00",NOW),B.ageLabel("2026-12-11 07:00:00",NOW),B.ageLabel("2026-12-01T12:00:00Z",NOW),B.ageLabel("2026-08-01T12:00:00Z",NOW),B.ageLabel("2023-12-01T12:00:00Z",NOW),B.ageLabel("2027-01-01T00:00:00Z",NOW),B.ageLabel(HOSTILE,NOW),B.ageLabel(null,NOW)],["now","45m","5h","10d","4mo","3y","now","",""])
eq("cvss: one decimal or nothing",[B.cvssLabel(cards[0]),B.cvssLabel(cards[1]),B.cvssLabel(null)],["9.8","",""])
eq("history: the last move reads as a sentence",[B.moveNote(cards[5],NOW),B.moveNote(cards[0],NOW),B.moveNote(cards[4],NOW)],["Moved to Fixed by Ana 2d ago","",""])
eq("options: targets are unique without case, sorted",B.targetOptions(cards),["10.0.0.5",HOSTILE,"dc01","web01"])
eq("options: reports follow the chosen project",[B.reportOptions([{id:10,title:"Web test",project:{uid:"p1"}},{id:11,title:"",project:null},{id:"x"},null],"").map((report)=>report.title),B.reportOptions([{id:10,title:"Web test",project:{uid:"p1"}},{id:11,title:"Internal",project:null}],"p1").map((report)=>report.id)],[["Web test","Untitled report"],[10]])
const picked=B.toggleSelected(B.toggleSelected(new Set(),1),4)
eq("selection: toggle adds and removes",[Array.from(picked),Array.from(B.toggleSelected(picked,1))],[[1,4],[4]])
eq("selection: cards that left the view are dropped",Array.from(B.keepSelected(new Set([1,4,77]),cards)),[1,4])
const shown=[{id:"new",shown:3},{id:"confirmed",shown:0},{id:"reported",shown:1},{id:"retest",shown:1},{id:"fixed",shown:1}]
eq("keyboard: arrows walk cards and skip empty columns",[B.stepFocus(shown,"new",0,"ArrowDown"),B.stepFocus(shown,"new",2,"ArrowDown"),B.stepFocus(shown,"new",2,"ArrowRight"),B.stepFocus(shown,"reported",0,"ArrowLeft"),B.stepFocus(shown,"fixed",0,"ArrowRight"),B.stepFocus(shown,"new",1,"End"),B.stepFocus(shown,"new",1,"Home"),B.stepFocus(shown,"confirmed",0,"ArrowDown")],[{column:"new",index:1},{column:"new",index:2},{column:"reported",index:0},{column:"new",index:0},{column:"fixed",index:0},{column:"new",index:2},{column:"new",index:0},{column:"new",index:0}])
eq("keyboard: an empty board has nowhere to go",B.stepFocus(shown.map((column)=>({id:column.id,shown:0})),"new",0,"ArrowDown"),null)
const many=B.normCards(Array.from({length:3000},(_,index)=>({id:index+1,report_id:1+index%20,report_title:"Report "+index%20,title:"Finding "+index,severity:B.SEVERITIES[index%5],cvss_score:index%100/10,column:B.COLUMNS[index%5],targets:["host"+index%50],created_at:"2026-12-01T12:00:00Z",updated_at:"2026-12-0"+(1+index%9)+"T12:00:00Z"})))
const started=Date.now()
const big=B.buildColumns(many,{query:"finding",sort:"updated"})
check("speed: 3000 cards group, filter and sort quickly",Date.now()-started<500&&big.reduce((sum,column)=>sum+column.count,0)===3000,String(Date.now()-started)+"ms")
const view=read("UI","js","pages","findings_board.js")
const core=read("UI","js","pages","findings_board_core.js")
const style=read("UI","css","pages","findings_board.css")
check("view: no HTML is built from strings",!/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(view+core))
check("view: no inline style and no network",!/\.style\.|setAttribute\("style"|fetch\(|XMLHttpRequest|WebSocket|https?:\/\//.test(view+core))
check("view: state changes go through the validated bridge call",/reports\.board_move/.test(view)&&!/reports\.finding_update|reports\.findings_bulk/.test(view))
check("files: no blank lines, no comments, no long dashes",[view,core,style].every((source)=>!/\n\s*\n/.test(source)&&!/^\s*\/\//m.test(source)&&!/\/\*/.test(source)&&!/[–—]/.test(source)))
check("style: one rule per line and local icons only",style.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)||/^@media[^{]+\{.+\}\}$/.test(line))&&!/url\((?!\.\.\/\.\.\/\.\.\/Assets\/icons\/)/.test(style))
console.log("findings board: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
