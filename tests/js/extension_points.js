const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const {LoyaExtensions,LOYA_EXTENSION_POINTS,LOYA_EXTENSION_ALIASES}=require(path.join(ROOT,"UI","js","components","extension-points.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
check("points published",JSON.stringify(LOYA_EXTENSION_POINTS)===JSON.stringify(["projects.tabs","projects.actions","targets.profile_views","targets.workspace_views","settings.cards","chains.toolbar","chains.row_actions"]))
check("the old Data tab point is an alias of the per profile views",LOYA_EXTENSION_ALIASES["targets.data_views"]==="targets.profile_views"&&LoyaExtensions.points.indexOf("targets.data_views")<0)
LoyaExtensions.register("targets.data_views",{id:"old-name",mount:()=>{}})
check("a registration under the old name lands in the profile views",LoyaExtensions.list("targets.profile_views").some((item)=>item.id==="old-name")&&LoyaExtensions.list("targets.data_views").some((item)=>item.id==="old-name")&&!LoyaExtensions.list("targets.workspace_views").length)
LoyaExtensions.unregister("targets.data_views","old-name")
check("unregister through the old name",!LoyaExtensions.list("targets.profile_views").length)
let threw=false
try{LoyaExtensions.register("nope.point",{id:"x"})}catch(_){threw=true}
check("unknown point refused",threw)
threw=false
try{LoyaExtensions.register("projects.tabs",{})}catch(_){threw=true}
check("spec without id refused",threw)
LoyaExtensions.register("projects.tabs",{id:"b",order:20,mount:()=>{}})
LoyaExtensions.register("projects.tabs",{id:"a",order:10,mount:()=>{}})
check("list sorted by order",LoyaExtensions.list("projects.tabs").map((item)=>item.id).join(",")==="a,b")
LoyaExtensions.register("projects.tabs",{id:"a",order:30,mount:()=>{}})
check("register again replaces",LoyaExtensions.list("projects.tabs").map((item)=>item.id).join(",")==="b,a")
const calls=[]
LoyaExtensions.register("settings.cards",{id:"ok",order:1,mount:(container,context)=>{calls.push(["mount",container,context]);return ()=>calls.push(["cleanup"])}})
LoyaExtensions.register("settings.cards",{id:"broken",order:2,mount:()=>{throw new Error("boom")}})
const realWarn=console.warn
console.warn=()=>{}
const cleanup=LoyaExtensions.mount("settings.cards","box",{x:1})
console.warn=realWarn
check("mount calls each extension with container and context",calls.length===1&&calls[0][1]==="box"&&calls[0][2].x===1)
cleanup()
check("cleanup runs returned functions",calls.length===2&&calls[1][0]==="cleanup")
LoyaExtensions.register("projects.actions",{id:"go",run:(project)=>"ran "+project})
check("run calls the action",LoyaExtensions.run("projects.actions","go","p1")==="ran p1")
check("run of a missing action is null",LoyaExtensions.run("projects.actions","missing","p1")===null)
LoyaExtensions.unregister("projects.actions","go")
check("unregister removes",LoyaExtensions.list("projects.actions").length===0)
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","extension-points.js"),"utf8")
check("style: no blank lines, no comments, no long dashes",!/\n\s*\n/.test(source)&&!/\/\/|\/\*/.test(source.replace(/https?:\/\//g,""))&&!/[–—]/.test(source))
const main=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
const mini=fs.readFileSync(path.join(ROOT,"UI","windows","mini.html"),"utf8")
const firstScript=(html)=>{const all=[...html.matchAll(/<script src="\.\.\/js\/(components|pages|windows)\/([^"]+)"/g)];return all.length?all[0][2]:""}
check("main.html loads it before every page and component script",firstScript(main)==="extension-points.js")
check("mini.html loads it before every page and component script",firstScript(mini)==="extension-points.js")
console.log((failed?"FAIL":"PASS")+" extension_points: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
