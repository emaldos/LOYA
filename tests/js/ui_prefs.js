const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const SOURCE=read("UI","js","components","ui-prefs.js")
const TRANSITIONS=read("UI","js","components","page-transitions.js")
const MAIN=read("UI","windows","main.html")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail!==undefined?" - "+JSON.stringify(detail):""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),{actual,expected})}
const flush=()=>new Promise((resolve)=>setTimeout(resolve,0))
function backend(options){
const settings=options||{}
const stored=Object.assign({},settings.stored||{})
const calls=[]
const held=[]
const server={stored,calls,held,locked:!!settings.locked,private:["loya.palette.recent"],hold:false,normalize:settings.normalize||((key,value)=>value)}
server.call=(name,args)=>{
calls.push([name].concat(JSON.parse(JSON.stringify(args||[]))))
if(name==="prefs.get"){
const keys=args&&args.length&&Array.isArray(args[0])?args[0]:null
const values={},withheld=[]
Object.keys(stored).forEach((key)=>{
if(keys&&keys.indexOf(key)<0)return
if(server.locked&&server.private.indexOf(key)>=0){withheld.push(key);return}
values[key]=stored[key]
})
if(server.locked)server.private.forEach((key)=>{if((!keys||keys.indexOf(key)>=0)&&withheld.indexOf(key)<0)withheld.push(key)})
return Promise.resolve({values,withheld})
}
if(name==="prefs.set"){
if(server.locked)return Promise.reject(new Error("LOYA NG is locked. Unlock it to continue."))
const key=args[0],value=args[1]
const answer=()=>{
const clean=value===null?null:server.normalize(key,value)
if(clean===null)delete stored[key];else stored[key]=clean
return {key,value:clean}
}
if(server.hold)return new Promise((resolve)=>held.push(()=>resolve(answer())))
return Promise.resolve(answer())
}
return Promise.reject(new Error("bridge method missing: "+name))
}
return server
}
function world(options){
const settings=options||{}
const local=Object.assign({},settings.local||{})
const server=settings.server||backend()
const localStorage=settings.noStorage?undefined:{getItem:(key)=>Object.prototype.hasOwnProperty.call(local,key)?local[key]:null,setItem:(key,value)=>{local[key]=String(value)},removeItem:(key)=>{delete local[key]}}
const context={console,Date,JSON,Promise,setTimeout,localStorage,window:{}}
if(!settings.noBridge)context.bridgeCall=server.call
vm.createContext(context)
vm.runInContext(SOURCE+"\nthis.LoyaPrefs=LoyaPrefs",context)
return {context,prefs:context.LoyaPrefs,local,server}
}
async function main(){
const plain=world({server:backend({stored:{"loya.pageTint":false,"loya.intel.hardening":["a","b"]}})})
eq("before the answer the fallback is used",plain.prefs.get("loya.pageTint",true),true)
await flush()
eq("one bridge call loads every allowed key at start",plain.server.calls,[["prefs.get"]])
eq("after the answer the saved values are used",[plain.prefs.get("loya.pageTint",true),plain.prefs.get("loya.intel.hardening",[]),plain.prefs.known("loya.pageTint")],[false,["a","b"],true])
eq("a key with no saved value gives the fallback",[plain.prefs.get("loya.notes.glossary",true),plain.prefs.known("loya.notes.glossary")],[true,true])
const copy=plain.prefs.get("loya.intel.hardening",[]);copy.push("changed")
eq("a returned list is a copy",plain.prefs.get("loya.intel.hardening",[]),["a","b"])
plain.prefs.set("loya.notes.glossary",false)
eq("set changes the cache at once",plain.prefs.get("loya.notes.glossary",true),false)
await flush()
eq("and writes through the bridge",plain.server.calls.slice(1),[["prefs.set","loya.notes.glossary",false]])
eq("the backend holds the value",plain.server.stored["loya.notes.glossary"],false)
eq("unknown keys are not sent",[await plain.prefs.set("loya.other",1),plain.server.calls.length],[undefined,2])
const migrate=world({local:{"loya.pageTint":"off","loya.notes.glossary":"off","loya.palette.recent":JSON.stringify([{kind:"note",id:1,title:"A"}]),"loya.commandBuilder":JSON.stringify({shell:"powershell",tool:"nmap"}),"loya.intel.utility":"base64","loya.teamchat.drawerWidth":"420","loya.intel.hardening":"not json","unrelated":"x"}})
await flush();await flush()
eq("old localStorage values move to the backend once",migrate.server.stored,{"loya.pageTint":false,"loya.notes.glossary":false,"loya.palette.recent":[{kind:"note",id:1,title:"A"}],"loya.intel.utility":"base64","loya.commandBuilder":{shell:"powershell",tool:"nmap"},"loya.teamchat.drawerWidth":420})
eq("and leave localStorage, a broken value is left alone",migrate.local,{"loya.intel.hardening":"not json","unrelated":"x"})
const again=world({server:migrate.server,local:{"loya.pageTint":"on"}})
await flush();await flush()
eq("the backend wins over a stale localStorage value",[again.prefs.get("loya.pageTint",true),again.server.stored["loya.pageTint"],again.local],[false,false,{}])
eq("no write is made when nothing needs moving",again.server.calls.filter((call)=>call[0]==="prefs.set").length,migrate.server.calls.filter((call)=>call[0]==="prefs.set").length)
const lockedServer=backend({stored:{"loya.palette.recent":[{kind:"note",id:2,title:"B"}],"loya.pageTint":false},locked:true})
const locked=world({server:lockedServer})
await flush()
eq("while locked the private recents are withheld but the switches load",[locked.prefs.get("loya.palette.recent",[]),locked.prefs.known("loya.palette.recent"),locked.prefs.get("loya.pageTint",true)],[[],false,false])
lockedServer.locked=false
await new Promise((resolve)=>setTimeout(resolve,2100))
eq("after unlock the first read asks for the withheld key again",locked.prefs.get("loya.palette.recent",[]),[])
await flush()
eq("and then has it",[locked.prefs.get("loya.palette.recent",[]),lockedServer.calls[lockedServer.calls.length-1]],[[{kind:"note",id:2,title:"B"}],["prefs.get",["loya.palette.recent"]]])
const refused=world({server:backend({locked:true})})
await flush()
await refused.prefs.set("loya.pageTint",false)
eq("a refused write keeps the value for the session",refused.prefs.get("loya.pageTint",true),false)
const ordered=backend();const order=world({server:ordered})
await flush()
ordered.hold=true
order.prefs.set("loya.commandBuilder",{shell:"bash",tool:"a"})
order.prefs.set("loya.commandBuilder",{shell:"bash",tool:"b"})
await flush()
eq("writes of one key go one at a time",ordered.held.length,1)
ordered.held.shift()();await flush();await flush()
eq("the second write starts after the first",ordered.held.length,1)
ordered.held.shift()();await flush();await flush()
eq("the last value wins in the backend and the cache",[ordered.stored["loya.commandBuilder"],order.prefs.get("loya.commandBuilder",{})],[{shell:"bash",tool:"b"},{shell:"bash",tool:"b"}])
const cleaned=world({server:backend({normalize:(key,value)=>key==="loya.palette.recent"?value.filter((entry)=>!/password/.test(entry.title)):value})})
await flush()
await cleaned.prefs.set("loya.palette.recent",[{kind:"note",id:1,title:"password=x"},{kind:"note",id:2,title:"fine"}])
eq("the cache takes the value the backend kept",cleaned.prefs.get("loya.palette.recent",[]),[{kind:"note",id:2,title:"fine"}])
const seen=[];const listening=world({server:backend({stored:{"loya.pageTint":false}})})
listening.prefs.subscribe((keys)=>seen.push(keys))
await flush()
eq("listeners hear which keys arrived",seen,[["loya.pageTint"]])
const offline=world({noBridge:true,local:{"loya.pageTint":"off"}})
eq("without a bridge the old localStorage value is still read",[offline.prefs.get("loya.pageTint",true),offline.prefs.get("loya.notes.glossary",true)],[false,true])
const bare=world({noStorage:true,noBridge:true})
eq("without localStorage and a bridge the fallback is used",bare.prefs.get("loya.intel.hardening",["x"]),["x"])
const tintServer=backend({stored:{"loya.pageTint":true}})
const attributes={}
const tintContext={console,Date,JSON,Promise,setTimeout,clearTimeout(){},window:{},bridgeCall:tintServer.call,localStorage:{getItem:()=>null,setItem:(key,value)=>{attributes["local:"+key]=value},removeItem(){}},requestAnimationFrame:(handler)=>handler()}
tintContext.document={documentElement:{classList:{contains:()=>false},getAttribute:(name)=>attributes[name]||null,setAttribute:(name,value)=>{attributes[name]=String(value)},removeAttribute:(name)=>{delete attributes[name]}},addEventListener(){},querySelector:()=>null,querySelectorAll:()=>[]}
vm.createContext(tintContext)
vm.runInContext(SOURCE,tintContext)
vm.runInContext(TRANSITIONS,tintContext)
eq("the page tint starts off before the backend answers",attributes["data-page-tint"],"off")
await flush()
eq("a saved tint on is applied when the backend answers",attributes["data-page-tint"],undefined)
vm.runInContext("pageTintSet(false)",tintContext)
await flush()
eq("the switch saves to the backend, not localStorage",[tintServer.stored["loya.pageTint"],attributes["local:loya.pageTint"],attributes["data-page-tint"]],[false,undefined,"off"])
const consumers=[["UI/js/components/page-transitions.js","PAGE_TINT_KEY"],["UI/js/components/palette.js","PALETTE_RECENT_KEY"],["UI/js/pages/notes_glossary.js","NOTES_GLOSSARY_KEY"],["UI/js/pages/intel.js","INTEL_HARDENING_KEY"],["UI/js/components/command-builder.js","storageKey"],["UI/js/pages/intel_utilities.js","key"]]
consumers.forEach(([file,name])=>{
const text=read(...file.split("/"))
check(file+" saves through LoyaPrefs and keeps the old path when it is missing",text.includes("LoyaPrefs.set("+name)&&text.includes("typeof LoyaPrefs!==\"undefined\"")&&text.includes("localStorage"))
})
const scripts=[...MAIN.matchAll(/<script src="\.\.\/js\/([^"]+)"/g)].map((match)=>match[1])
const at=scripts.indexOf("components/ui-prefs.js")
check("main.html loads ui-prefs.js once, after the bridge and extension points",at>0&&scripts.lastIndexOf("components/ui-prefs.js")===at&&scripts.indexOf("bridge.js")<at&&scripts.indexOf("components/extension-points.js")===at-1)
check("main.html loads ui-prefs.js before every consumer",["components/page-transitions.js","components/appearance-presets.js","components/palette.js","components/command-builder.js","pages/intel_utilities.js","pages/intel.js","pages/notes_glossary.js"].every((name)=>scripts.indexOf(name)>at))
check("style: no blank lines, no comments, no long dashes",!/\n\s*\n/.test(SOURCE)&&!/\/\/|\/\*/.test(SOURCE)&&!/[\u2013\u2014]/.test(SOURCE))
console.log((failed?"FAIL":"PASS")+" ui_prefs: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exitCode=1})
