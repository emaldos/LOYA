const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
let info={encryption:true,tls_ok:true}
let status={enabled:false}
const calls=[]
global.bridgeResolve=()=>true
global.bridgeCall=(name)=>{calls.push(name);const answers={"teamchat.available":info,"teamchat.settings_get":{view_mode:"sidebar",port:47820,retention_hours:2160,retention_unit:"days"},"teamchat.status":status,"teamchat.identity":null,"teamchat.interfaces":[],"teamchat.peers":[]};return Promise.resolve(answers[name]===undefined?null:answers[name])}
global.showToast=()=>null
const opened=[]
global.openSettingsTab=(tab,options)=>{opened.push([tab,options&&options.focus?options.focus:""]);return Promise.resolve(true)}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const {LoyaTeamChatSettings}=require(path.join(ROOT,"UI","js","components","team-chat-settings.js"))
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":"  ->  "+JSON.stringify(extra)))}}
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
const settle=async()=>{for(let index=0;index<6;index++)await tick()}
;(async()=>{
const host=doc.createElement("div")
doc.body.append(host)
const unmount=LoyaTeamChatSettings.mount(host)
await settle()
const titles=host.querySelectorAll(".tchat-subtitle").map((item)=>item.textContent)
check("the tab is organised in sections",JSON.stringify(titles)===JSON.stringify(["Status","This device","Network","Chat view","Messages and files","Chat history","Paired devices"]),titles)
check("status and paired devices span the full width",host.querySelectorAll(".tchat-set-wide").map((item)=>item.querySelector(".tchat-subtitle").textContent).join(",")==="Status,Paired devices")
check("the on and off switch, status line and panic sit in Status",(()=>{const box=host.querySelector(".tchat-set-wide");return !!box.querySelector("input")&&!!box.querySelector(".tchat-set-status")&&!!box.querySelector(".tchat-panic")})())
const sectionWith=(title)=>host.querySelectorAll("section").find((item)=>item.querySelector(".tchat-subtitle").textContent===title)
const buttonsIn=(title)=>sectionWith(title).querySelectorAll(".tchat-button").map((item)=>item.textContent)
check("Firewall help lives in Network",buttonsIn("Network").indexOf("Firewall help")>=0)
check("Pair a device lives in Paired devices",buttonsIn("Paired devices").indexOf("Pair a device")>=0)
check("the history remover has its own section",!!sectionWith("Chat history").querySelector(".tchat-retention-row")&&!sectionWith("Messages and files").querySelector(".tchat-retention-row"))
check("the view mode control is kept",!!host.querySelector(".tchat-view-mode"))
unmount()
info={encryption:false,tls_ok:true}
calls.length=0
const second=doc.createElement("div")
doc.body.append(second)
const unmountSecond=LoyaTeamChatSettings.mount(second)
await settle()
check("encryption off: the need is shown with its button and the switch is disabled",/encryption at rest/.test(second.querySelector(".tchat-problem").textContent)&&second.querySelector(".tchat-problem-box").querySelector(".tchat-button").textContent==="Open encryption settings"&&second.querySelector("input").disabled)
second.querySelector(".tchat-problem-box").querySelector(".tchat-button").click()
await tick()
check("the button opens Security at the encryption at rest control",JSON.stringify(opened.pop())===JSON.stringify(["security","#setEncToggle"]))
info={encryption:true,tls_ok:true}
calls.length=0
LoyaTeamChat.emit("settings-shown","teamchat")
await settle()
check("showing the tab again reads the state again, so encryption turned on meanwhile is seen",calls.indexOf("teamchat.available")>=0&&!second.querySelector(".tchat-problem-box")&&!second.querySelector("input").disabled)
check("reading the tab starts nothing",calls.indexOf("teamchat.enable")<0&&calls.indexOf("teamchat.poll")<0)
unmountSecond()
const project=fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-project-tab.js"),"utf8")
check("the project tab links to the Team chat tab through the shared helper",/return chat\?chat\.openSettings\(\):Promise\.resolve\(false\)/.test(project)&&project.indexOf('setSwitchTab("extensions")')<0)
check("nothing ever written through innerHTML",dom.htmlWrites.length===0)
console.log((failed?"FAIL":"PASS")+" team_chat_settings_tab: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_settings_tab: "+(error&&error.stack||error));process.exit(1)})
