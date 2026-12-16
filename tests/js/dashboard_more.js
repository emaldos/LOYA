const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const {FakeElement}=require("./fake_dom.js")
const html={attributes:{},classes:new Set(),getAttribute(name){return this.attributes[name]||null},classList:{contains:(name)=>html.classes.has(name)}}
const ctx={console,LoyaElements:require("../../UI/js/components/elements.js"),document:{documentElement:html,createElement:(tag)=>new FakeElement(tag)},Date,Math}
vm.createContext(ctx)
const load=(file)=>vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js",file),"utf8"),ctx,{filename:file})
load("components/card.js")
load("pages/dashboard_cards_more.js")
load("pages/dashboard_looks.js")
load("pages/dashboard_layouts.js")
const get=(name)=>vm.runInContext(name,ctx)
const DashMore=get("DashMore"),DashLooks=get("DashLooks"),DashLayouts=get("DashLayouts")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
const EVIL='<img src=x onerror="alert(1)">'
const body=(widget,stats)=>get("renderCardBody")(widget,stats)
function clean(name,markup){
check(name+": no raw tag",markup.indexOf("<img")===-1&&markup.indexOf("<script")===-1,markup.slice(0,240))
check(name+": text kept escaped",markup.indexOf("&lt;img")!==-1,markup.slice(0,240))
}
const FULL={
schedules:{enabled:true,total:2,on:1,due_day:1,items:[{id:1,name:EVIL,kind:"chain",kind_label:"Chain",when:EVIL,next_text:"in 5m",next_in:300,last_text:""}]},
expiry_alerts:{total:1,week:1,overdue:0,items:[{kind:"expiry",text:EVIL,date:"2026-12-20",days_left:3,when:"in 3 days",level:"warn",place_kind:"target",place_id:'t"1',place_name:EVIL}]},
osint_summary:{state:"ok",profiles:2,with_records:1,records:3,held:2,sections:[{id:"employees",label:EVIL,count:3}],more_sections:0,top:[{id:"t1",name:EVIL,count:3}]},
findings_board:{total:2,open:1,reports:1,columns:[{id:"new",label:EVIL,count:2}],severity:{critical:1},recent:[{id:1,title:EVIL,severity:"critical",column:"new",report_id:4,report_title:EVIL}]},
recent_evidence:{total:1,week:1,kinds:[{id:"command",label:"Command",count:1}],items:[{id:1,uid:'u"1',kind:"command",kind_label:"Command",title:EVIL,source:EVIL,relative:"1h ago"}]},
team_chat:{state:"ok",enabled:true,listening:true,paired_devices:1,unread:3,room_count:1,rooms:[{name:EVIL,kind:"group",members:2,unread:3,relative:"now"}]},
cve_watch:{state:"ok",unread:4,kev_new:1,watch_hits:1,watchlist:1,kev:[{id:EVIL,title:EVIL,severity:"critical",score:9.8,kev:true,published:"2026-12-01",watch:[EVIL],is_read:false}],watch:[],refreshed:"1h ago"},
capture_inbox:{enabled:true,hotkey:EVIL,note_count:1,images_week:2,fresh:1,notes:[{id:5,name:EVIL,relative:"1h ago",size:10,fresh:true}]},
project_time:{running:{project_id:3,project_name:EVIL,color:'red"x',seconds:3725,started_at:"x"},today_seconds:3725,week_seconds:9000,days:[{label:"Mon",seconds:5275},{label:EVIL,seconds:3725}],projects:[{id:3,name:EVIL,color:"red",seconds:9000}]},
pivot_status:{total:1,active:1,items:[{project_id:3,project_name:EVIL,color:"red",type:"socks5",type_label:"SOCKS5",endpoint:EVIL,uses:["terminal",EVIL],active:true}]},
loot_counts:{total:3,verified:1,week:2,kinds:[{id:"password",label:EVIL,count:3}],targets:[{id:"t1",name:EVIL,count:3}]}
}
check("every new widget has a renderer",JSON.stringify(DashMore.widgets().sort())===JSON.stringify(Object.keys(FULL).sort()))
Object.keys(FULL).forEach((widget)=>{
const stats={[widget]:FULL[widget],errors:[]}
clean(widget,body(widget,stats))
clean(widget+" detail",DashMore.body(widget,stats,true))
check(widget+": loading skeleton before its data arrives",/dash-loading/.test(body(widget,{errors:[]})))
check(widget+": its own error state",/Couldn&#39;t load this card/.test(body(widget,{[widget]:FULL[widget],errors:[widget]}))&&/data-act="retry"/.test(body(widget,{[widget]:FULL[widget],errors:[widget]})))
check(widget+": whole dashboard error",/Couldn&#39;t load the dashboard/.test(body(widget,{__error:true})))
check(widget+": loading before any stats",/dash-loading/.test(body(widget,null)))
})
const EMPTY={schedules:{enabled:false,total:0,on:0,due_day:0,items:[]},expiry_alerts:{total:0,week:0,overdue:0,items:[]},osint_summary:{state:"ok",profiles:0,with_records:0,records:0,held:0,sections:[],more_sections:0,top:[]},findings_board:{total:0,open:0,reports:0,columns:[],severity:{},recent:[]},recent_evidence:{total:0,week:0,kinds:[],items:[]},team_chat:{state:"off",enabled:false,unread:0,room_count:0,rooms:[]},cve_watch:{state:"ok",unread:0,kev_new:0,watch_hits:0,watchlist:0,kev:[],watch:[],refreshed:""},capture_inbox:{enabled:false,hotkey:"",note_count:0,images_week:0,fresh:0,notes:[]},project_time:{running:null,today_seconds:0,week_seconds:0,days:[],projects:[]},pivot_status:{total:0,active:0,items:[]},loot_counts:{total:0,verified:0,week:0,kinds:[],targets:[]}}
Object.keys(EMPTY).forEach((widget)=>{
const markup=body(widget,{[widget]:EMPTY[widget],errors:[]})
check(widget+": empty state has text",/dash-empty-text|dash-allgood/.test(markup),markup.slice(0,200))
check(widget+": empty state shows no badge",DashMore.badge(widget,{[widget]:EMPTY[widget]})==="")
})
check("team chat locked state",/dash-locked/.test(body("team_chat",{team_chat:{state:"locked",rooms:[]},errors:[]}))&&/encryption at rest/.test(body("team_chat",{team_chat:{state:"locked",rooms:[]},errors:[]})))
check("cve locked state",/dash-locked/.test(body("cve_watch",{cve_watch:{state:"locked"},errors:[]})))
check("osint locked note",/Review counts need the app unlocked/.test(body("osint_summary",{osint_summary:Object.assign({},FULL.osint_summary,{state:"locked"}),errors:[]})))
check("schedules warns when scheduled runs are off",/Scheduled runs off/.test(body("schedules",{schedules:Object.assign({},FULL.schedules,{enabled:false}),errors:[]}))&&!/Scheduled runs off/.test(body("schedules",{schedules:FULL.schedules,errors:[]})))
check("loot shows counts and the hidden note only",/secrets stay hidden/.test(body("loot_counts",{loot_counts:FULL.loot_counts,errors:[]})))
check("team chat caps the unread badge",/99\+/.test(DashMore.badge("team_chat",{team_chat:{unread:150}})))
check("badges for the new cards",/1 today/.test(DashMore.badge("schedules",{schedules:FULL.schedules}))&&/1 soon/.test(DashMore.badge("expiry_alerts",{expiry_alerts:FULL.expiry_alerts}))&&/2 held/.test(DashMore.badge("osint_summary",{osint_summary:FULL.osint_summary}))&&/1 KEV/.test(DashMore.badge("cve_watch",{cve_watch:FULL.cve_watch}))&&/dash-live-dot/.test(DashMore.badge("project_time",{project_time:FULL.project_time})))
check("the running timer carries its tick data",/class="[^"]*dash-tick[^"]*" data-tick-seconds="3725" data-tick-from="\d+"/.test(body("project_time",{project_time:FULL.project_time,errors:[]})))
check("clock and span text",DashMore.clock(3725)==="01:02:05"&&DashMore.clock(-4)==="00:00:00"&&DashMore.span(59)==="59s"&&DashMore.span(3725)==="1h 2m"&&DashMore.span(125)==="2m")
check("compact cve card lists two per section, the detail five",(body("cve_watch",{cve_watch:Object.assign({},FULL.cve_watch,{kev:[1,2,3,4,5,6].map((n)=>({id:"CVE-"+n,title:"t",severity:"high",score:7}))}),errors:[]}).match(/class="dash-row-main" data-act="more-cve"/g)||[]).length===2&&(DashMore.body("cve_watch",{cve_watch:Object.assign({},FULL.cve_watch,{kev:[1,2,3,4,5,6].map((n)=>({id:"CVE-"+n,title:"t",severity:"high",score:7}))})},true).match(/class="dash-row-main" data-act="more-cve"/g)||[]).length===5)
const cardHtml=(card,extra)=>get("renderCardHtml")(card,Object.assign({catalog:{widgets:[{id:"loot_counts",label:"Loot",icon:"key",kind:"loot"}]},stats:{loot_counts:FULL.loot_counts,errors:[]},editMode:false},extra||{}))
check("a card has an open button with a name",/class="dash-card-open" data-act="card-open" data-id="c1"[^>]*aria-label="Open Loot with more details"/.test(cardHtml({id:"c1",widget:"loot_counts",size:"1x1"})))
check("edit mode has the menu, not the open button",!/dash-card-open/.test(cardHtml({id:"c1",widget:"loot_counts",size:"1x1"},{editMode:true}))&&/dash-card-menu/.test(cardHtml({id:"c1",widget:"loot_counts",size:"1x1"},{editMode:true})))
check("a look icon replaces the catalog icon",/icon-database dash-card-icon/.test(cardHtml({id:"c1",widget:"loot_counts",size:"1x1",look:{icon:"database"}}))&&/icon-key dash-card-icon/.test(cardHtml({id:"c1",widget:"loot_counts",size:"1x1"})))
check("a hostile look icon is escaped",cardHtml({id:"c1",widget:"loot_counts",size:"1x1",look:{icon:'x"><img src=x>'}}).indexOf("<img")===-1)
const live={profile:"Default",targets:[{id:"t1",name:"old",live:true},{id:"t2",name:EVIL}],target:{id:"t1",name:"old",engagement_status:"in_progress",engagement_label:"In Progress",values:[{key:"IPv4",value:"10.0.0.1"}],value_count:1}}
const switching=body("live_target",{live_target:live,live_switch:{id:"t2",name:"",values:[]},errors:[]})
clean("live switching",switching)
check("live switching: the old profile is gone at once",switching.indexOf("10.0.0.1")===-1&&!/>old</.test(switching)&&/dash-live-switching/.test(switching)&&/>Switching</.test(switching)&&/dash-skel/.test(switching))
const filled=body("live_target",{live_target:live,live_switch:{id:"t2",name:"web02",values:[{key:"IPv4",value:"10.0.0.9"},{key:"Password",value:"hunter2"}]},errors:[]})
check("live switching: early values show and secrets stay masked",/10\.0\.0\.9/.test(filled)&&filled.indexOf("hunter2")===-1&&/>web02</.test(filled))
check("live clearing state",/>Clearing</.test(body("live_target",{live_target:live,live_switch:{id:"",name:"",values:[]},errors:[]}))&&/No live target/.test(body("live_target",{live_target:live,live_switch:{id:"",name:"",values:[]},errors:[]})))
check("live: no switch state means the normal card",/10\.0\.0\.1/.test(body("live_target",{live_target:live,errors:[]})))
check("look: unknown values are dropped",JSON.stringify(DashLooks.clean({accent:"javascript:x",style:"<b>",icon:"../x",effects:["glow","nope","tilt"],other:1}))===JSON.stringify({effects:["glow","tilt"]}))
check("look: good values are kept in a fixed order",JSON.stringify(DashLooks.clean({accent:"violet",style:"solid",icon:"shield",effects:["tilt","countup"]}))===JSON.stringify({accent:"violet",style:"solid",icon:"shield",effects:["countup","tilt"]}))
check("look: toggle adds and removes an effect",JSON.stringify(DashLooks.toggleEffect({accent:"a"},"glow"))===JSON.stringify({accent:"a",effects:["glow"]})&&JSON.stringify(DashLooks.toggleEffect({accent:"a",effects:["glow"]},"glow"))===JSON.stringify({accent:"a"}))
check("look: clearing a value removes the key",JSON.stringify(DashLooks.withValue({accent:"a",style:"solid"},"accent",""))===JSON.stringify({style:"solid"}))
check("count up parses plain numbers only",DashLooks.parse("12").value===12&&DashLooks.parse("+7 new").suffix===" new"&&DashLooks.parse("1,204").value===1204&&DashLooks.parse("Never")===null&&DashLooks.parse("01:02:03")===null)
function decorated(look){const el=new FakeElement("section");DashLooks.decorate(el,{look});return el}
html.attributes={};html.classes=new Set()
let el=decorated({accent:"teal",style:"minimal",effects:["countup","glow","tilt"]})
check("full motion: every effect class is set",el.dataset.accent==="teal"&&el.dataset.look==="minimal"&&["fx-glow","fx-glow-live","fx-tilt","fx-count"].every((name)=>el.classList.contains(name)))
check("full motion: effects are allowed",DashLooks.allowed("tilt")&&DashLooks.allowed("countup"))
html.attributes={"data-motion":"reduce"}
el=decorated({effects:["countup","glow","tilt"]})
check("Reduce motion: no tilt, no live glow, no count up in JavaScript",!el.classList.contains("fx-tilt")&&!el.classList.contains("fx-glow-live")&&el.classList.contains("fx-glow")&&!DashLooks.allowed("tilt")&&!DashLooks.allowed("countup"))
html.attributes={};html.classes=new Set(["engine-webkit"])
el=decorated({effects:["countup","glow","tilt"]})
check("WebKitGTK: no tilt, no live glow, no count up",!el.classList.contains("fx-tilt")&&!el.classList.contains("fx-glow-live")&&el.classList.contains("fx-glow")&&!DashLooks.allowed("tilt")&&!DashLooks.allowed("countup"))
html.classes=new Set()
el=decorated(undefined)
check("no look leaves the card plain",el.dataset.accent===undefined&&el.dataset.look===undefined&&!el.classList.contains("fx-glow"))
const looksSource=fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard_looks.js"),"utf8")
check("effects never call the bridge",looksSource.indexOf("bridgeCall")===-1&&looksSource.indexOf("pywebview")===-1)
const boxes=DashLayouts.place([{widget:"a",size:"0.75x1.5"},{widget:"b",size:"0.25x1.5"},{widget:"c",size:"0.25x1.5"},{widget:"d",size:"1x1"},{widget:"e",size:"1x1"},{widget:"f",size:"2x0.5"}])
check("preview: tiles stack beside a three quarter card",boxes[0].col===0&&boxes[0].width===12&&boxes[1].col===12&&boxes[1].row===0&&boxes[2].col===12&&boxes[2].row===6)
check("preview: the next row starts under both",boxes[3].row===12&&boxes[3].col===0&&boxes[4].col===8&&boxes[4].row===12&&boxes[5].row===20&&boxes[5].width===16)
check("preview: nothing overlaps",boxes.every((a,i)=>boxes.every((b,j)=>i===j||a.col+a.width<=b.col||b.col+b.width<=a.col||a.row+a.height<=b.row||b.row+b.height<=a.row)))
check("preview: unknown sizes fall back",DashLayouts.place([{widget:"a",size:"9x9"}])[0].width===8)
check("preview markup carries no user text",DashLayouts.preview([{widget:EVIL,size:"1x1"}]).indexOf("img")===-1)
const css=fs.readFileSync(path.join(ROOT,"UI","css","pages","dashboard_more.css"),"utf8")+fs.readFileSync(path.join(ROOT,"UI","css","pages","dashboard.css"),"utf8")
const service=fs.readFileSync(path.join(ROOT,"Cores","Services","dashboard_service.py"),"utf8")
const sizes=JSON.parse(/SIZE_PRESETS=(\[[^\]]+\])/.exec(service)[1])
const labels=get("typeof DASH_SIZE_LABELS==='undefined'?null:DASH_SIZE_LABELS")
sizes.forEach((size)=>{
check("size "+size+" has a grid rule",css.indexOf('.dash-card[data-size="'+size+'"]{grid-column:span ')!==-1)
check("size "+size+" has a swatch",css.indexOf('.dash-size-swatch-shape[data-size="'+size+'"]{')!==-1)
})
const dashboardSource=fs.readFileSync(path.join(ROOT,"UI","js","pages","dashboard.js"),"utf8")
sizes.forEach((size)=>check("size "+size+" has a label",dashboardSource.indexOf('"'+size+'":"')!==-1))
check("webkit gets no blur on the detail overlay",/html\.engine-webkit \.dash-detail-overlay\{backdrop-filter:none/.test(css)&&/html\.engine-webkit \.dash-detail\{animation:none\}/.test(css))
check("css keeps one rule per line",css.split("\n").every((line)=>!line.trim()||/^(@media[^{]+\{|\}|\/\*.*\*\/|.*\}\s*)$/.test(line.trim())),css.split("\n").find((line)=>line.trim()&&!/^(@media[^{]+\{|\}|\/\*.*\*\/|.*\}\s*)$/.test(line.trim())))
const catalog=JSON.parse(fs.readFileSync(path.join(ROOT,"Cores","Services","dashboard_defaults.json"),"utf8"))
catalog.layouts.forEach((layout)=>{
const placed=DashLayouts.place(layout.cards)
const rows={}
placed.forEach((box)=>{for(let row=box.row;row<box.row+box.height;row++)rows[row]=(rows[row]||0)+box.width})
check("shipped layout "+layout.id+" leaves no hole in a row",Object.keys(rows).every((row)=>rows[row]===16),JSON.stringify(rows))
check("shipped layout "+layout.id+" has version, name and description",layout.version>=1&&!!layout.name&&!!layout.description)
})
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
