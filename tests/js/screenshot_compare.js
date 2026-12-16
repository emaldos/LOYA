const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const {makeDocument,texts,settle}=require("./fake_dom.js")
const C=require(path.join(ROOT,"UI","js","components","monitor-feed-core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const PNG="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
const COMPARE={current_uid:"ev_new",previous_uid:"ev_old",ratio:0.3125,distance:12,grid:16,cells:[0,1,17,300,-1,1.5,"2",1]}
function load(reply){
const document=makeDocument()
const calls=[]
const context={document,console,setTimeout,Promise,bridgeCall:(method,args)=>{calls.push([method,args]);return Promise.resolve(reply(args[0]))}}
context.window=context
vm.createContext(context)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","components","screenshot-compare.js"),"utf8")+"\nthis.LoyaScreenshotCompare=LoyaScreenshotCompare",context)
return {document,calls,api:context.LoyaScreenshotCompare}
}
async function main(){
const {document,calls,api}=load((uid)=>uid==="ev_new"?PNG:"")
const clean=api.scCleanCompare(COMPARE)
eq("clean: only whole cells inside the grid, once each",Array.from(clean.cells),[0,1,17])
eq("clean: ids and ratio kept",[clean.currentUid,clean.previousUid,clean.ratio,clean.grid],["ev_new","ev_old",0.3125,16])
eq("clean: a bad grid or id is refused",[api.scCleanCompare({...COMPARE,grid:7}),api.scCleanCompare({...COMPARE,current_uid:"<img>"}),api.scCleanCompare(null)],[null,null,null])
eq("clean: the ratio is clamped",api.scCleanCompare({...COMPARE,ratio:9}).ratio,1)
eq("percent text",api.scPercent(0.3125),"31% of the page changed")
eq("only image data URLs are shown",[api.scSafeImage(PNG)===PNG,api.scSafeImage("javascript:alert(1)"),api.scSafeImage("data:text/html;base64,PGI+"),api.scSafeImage(null)],[true,"","",""])
const side=document.createElement("div"),holder=document.createElement("div")
eq("attach: nothing without a valid compare",api.attach(side,holder,{grid:16}),null)
const button=api.attach(side,holder,COMPARE)
eq("attach: one Compare button",texts(side,".sc-toggle"),["Compare"])
button.click()
await settle()
eq("view: opens with both figures",texts(holder,".sc-caption"),["Before","After"])
eq("view: asks evidence for both images",calls.map((call)=>call[0]+":"+call[1][0]).sort(),["evidence.image_data:ev_new","evidence.image_data:ev_old"])
const frames=holder.querySelectorAll(".sc-frame")
eq("view: a full grid on each image",frames.map((frame)=>frame.querySelectorAll(".sc-cell").length),[256,256])
eq("view: changed cells are only lit on the new image",frames.map((frame)=>frame.querySelectorAll(".is-changed").length),[0,3])
const images=holder.querySelectorAll(".sc-image")
eq("view: the new image is shown, the missing one says so",[images[1].src===PNG,images[0].src||"",frames[0].classList.contains("is-empty")],[true,"",true])
check("view: summary counts the cells",texts(holder,".sc-summary")[0]==="31% of the page changed, 3 of 256 cells")
eq("view: aria state follows",button.getAttribute("aria-expanded"),"true")
button.click()
eq("view: a second click closes it",[holder.querySelectorAll(".sc-view").length,button.getAttribute("aria-expanded")],[0,"false"])
const item=C.mfcNormalize({id:"screenshot:ev_new",kind:"screenshot",change:"changed",source:"screenshot",compare:COMPARE})
eq("feed core: the screenshot kind, source and compare survive",[item.kind,item.source,item.compare&&item.compare.current_uid],["screenshot","screenshot","ev_new"])
eq("feed core: a list is not a compare",C.mfcNormalize({compare:[1]}).compare,null)
const feedSource=fs.readFileSync(path.join(ROOT,"UI","js","components","monitor-feed.js"),"utf8")
check("feed row: hook calls the compare view",feedSource.indexOf('if(item.compare&&typeof LoyaScreenshotCompare!=="undefined")LoyaScreenshotCompare.attach(side,text,item.compare)')>=0)
const html=fs.readFileSync(path.join(ROOT,"UI","windows","main.html"),"utf8")
check("main.html: script after the feed core and style loaded",html.indexOf("../js/components/screenshot-compare.js")>html.indexOf("../js/components/monitor-feed-core.js")&&html.indexOf("../css/screenshot-compare.css")>0&&html.indexOf("../css/screenshot-compare.css")<html.indexOf("../css/glass.css"))
const css=fs.readFileSync(path.join(ROOT,"UI","css","screenshot-compare.css"),"utf8")
check("css: one rule per line, no blank lines",css.split("\n").filter((line)=>line.trim()).every((line)=>(line.match(/\{/g)||[]).length===(line.match(/\}/g)||[]).length)&&!/\n\n/.test(css))
console.log("screenshot compare: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL "+(error&&error.stack||error));process.exit(1)})
