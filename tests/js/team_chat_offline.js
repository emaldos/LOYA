const path=require("path"),fs=require("fs"),vm=require("vm")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
let info={encryption:true,tls_ok:true}
global.bridgeResolve=()=>true
global.bridgeCall=(name,args)=>{calls.push(name);if(name==="teamchat.available")return Promise.resolve(Object.assign({},info));if(name==="teamchat.settings_get")return Promise.resolve({view_mode:"sidebar"});return Promise.resolve(null)}
global.showToast=()=>null
global.localStorage={getItem(){return null},setItem(){}}
const opened=[]
global.openSettingsTab=(tab,options)=>{opened.push([tab,options&&options.focus?options.focus:""]);return Promise.resolve(true)}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
global.LoyaTeamChatRooms={groupRooms:(rooms)=>({rooms:rooms||[],direct:[]}),renderList(host){const list=doc.createElement("div");list.className="tchat-rooms";host.append(list);return {setSelected(){},destroy(){list.remove()}}}}
global.LoyaTeamChatMessages={mount(host){const view=doc.createElement("div");view.className="tchat-room-view";host.append(view);return {setRoom(){},focus(){},destroy(){view.remove()}}}}
const {LoyaTeamChatDrawer}=require(path.join(ROOT,"UI","js","components","team-chat-drawer.js"))
let passed=0,failed=0
function check(name,ok,extra){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(extra===undefined?"":"  ->  "+JSON.stringify(extra)))}}
const node=(tag,id,className)=>{const item=doc.createElement(tag);if(id)item.id=id;if(className)item.className=className;return item}
const shell=node("div","","shell")
const pages={}
;["dashboard","chat","settings"].forEach((key)=>{const section=node("section","","page");section.setAttribute("data-page",key);section.dataset.page=key;pages[key]=section;shell.append(section)})
const centre=node("div","bottomNavCenter","bottom-nav-center")
const right=node("div","bottomNavRight","bottom-nav-group")
const toggle=node("button","teamChatToggleBtn","ai-toggle-btn tchat-dock-btn")
const badge=node("span","teamChatBadge","tchat-dock-badge hidden")
toggle.append(badge)
centre.append(toggle,node("button","dockTerminalBtn","ai-toggle-btn dock-terminal-btn"))
const root=node("aside","teamChatRoot","tchat-drawer hidden")
shell.append(centre,right,root)
doc.body.append(shell)
global.goToPage=(key)=>{Object.keys(pages).forEach((name)=>pages[name].classList.toggle("active",name===key));LoyaTeamChatDrawer.pageShown(key);return Promise.resolve()}
goToPage("dashboard")
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
const texts=(selector)=>root.querySelectorAll(selector).map((item)=>item.textContent)
const startingCalls=["teamchat.enable","teamchat.poll","teamchat.status","teamchat.rooms","teamchat.peers","teamchat.identity","teamchat.presence_set","teamchat.activity"]
;(async()=>{
check("init finds the markup",LoyaTeamChatDrawer.init()===true)
LoyaTeamChat.state.unread={a:4}
LoyaTeamChat.state.rooms=[{uid:"a"}]
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("off: the dock button is visible",!toggle.classList.contains("hidden"))
check("off: no unread badge, the label says off",badge.classList.contains("hidden")&&badge.textContent===""&&toggle.getAttribute("aria-label")==="Team chat (off)")
calls.length=0
toggle.click()
await tick()
check("off: the button opens the sidebar in the offline state",LoyaTeamChatDrawer.isOpen()&&!root.classList.contains("hidden")&&!!root.querySelector(".tchat-offline")&&!root.querySelector(".tchat-rooms"))
check("offline: the text tells how to turn it on",texts(".tchat-offline-text")[0]==="Team chat is off. Turn it on to chat with paired devices on your network."&&LoyaTeamChat.OFFLINE_TEXT===texts(".tchat-offline-text")[0])
check("offline: Open Team chat settings, no encryption button while encryption is on",texts(".tchat-button-text").indexOf("Open Team chat settings")>=0&&texts(".tchat-button-text").indexOf("Open encryption settings")<0)
check("offline: no panic and no view switch in the header",!root.querySelector(".tchat-panic")&&!root.querySelector(".tchat-mode-btn")&&texts(".tchat-drawer-status")[0]==="Off")
check("offline: only a read of availability, nothing that starts chat",calls.length===1&&calls[0]==="teamchat.available"&&!calls.some((name)=>startingCalls.indexOf(name)>=0),calls)
check("offline: no poll timer",LoyaTeamChat.state.timer===null&&LoyaTeamChat.state.active.size===0)
const settingsButton=root.querySelectorAll(".tchat-button").find((item)=>item.textContent==="Open Team chat settings")
settingsButton.click()
await tick()
check("Open Team chat settings goes to the Team chat tab and closes the sidebar",JSON.stringify(opened.pop())===JSON.stringify(["teamchat",""])&&!LoyaTeamChatDrawer.isOpen()&&root.classList.contains("hidden"))
info={encryption:false,tls_ok:true}
toggle.click()
await tick()
await tick()
check("encryption off: the need is shown with its button",texts(".tchat-problem")[0]==="Team chat needs encryption at rest. Turn it on in Settings, Security, then come back."&&texts(".tchat-button-text").indexOf("Open encryption settings")>=0)
root.querySelectorAll(".tchat-button").find((item)=>item.textContent==="Open encryption settings").click()
await tick()
check("Open encryption settings goes to Security at the encryption at rest control",JSON.stringify(opened.pop())===JSON.stringify(["security","#setEncToggle"])&&LoyaTeamChat.ENCRYPTION_TARGET==="#setEncToggle"&&!LoyaTeamChatDrawer.isOpen())
check("availability names the missing piece",LoyaTeamChat.availability({encryption:false}).need==="encryption"&&LoyaTeamChat.availability({encryption:true,tls_ok:true}).need===undefined)
const box=LoyaTeamChat.problemBox(LoyaTeamChat.availability({encryption:false}))
check("problem box: the encryption message carries its button",box.querySelector(".tchat-problem")&&box.querySelectorAll(".tchat-button").length===1&&box.querySelector(".tchat-button").textContent==="Open encryption settings")
check("problem box: a TLS problem has no encryption button",LoyaTeamChat.problemBox(LoyaTeamChat.availability({encryption:true,tls_ok:false,tls_message:"No TLS 1.3"})).querySelectorAll(".tchat-button").length===0)
LoyaTeamChatDrawer.applyMode("tab")
calls.length=0
toggle.click()
await tick()
check("tab mode off: the Chat button opens the chat page in the offline state",pages.chat.classList.contains("active")&&LoyaTeamChatDrawer.isOpen()&&root.parentNode===pages.chat&&!!root.querySelector(".tchat-offline"))
check("tab mode off: nothing that starts chat",!calls.some((name)=>startingCalls.indexOf(name)>=0),calls)
LoyaTeamChat.state.enabled=true
LoyaTeamChat.emit("status",{enabled:true})
check("turned on while the offline view is open: the rooms view replaces it",LoyaTeamChatDrawer.isOpen()&&!root.querySelector(".tchat-offline")&&!!root.querySelector(".tchat-rooms"))
LoyaTeamChat.state.unread={a:2}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("on: the badge shows",!badge.classList.contains("hidden")&&badge.textContent==="2")
LoyaTeamChat.state.enabled=false
LoyaTeamChat.emit("disabled",{enabled:false})
check("panic: the view closes, the button stays, the badge hides",!LoyaTeamChatDrawer.isOpen()&&!toggle.classList.contains("hidden")&&badge.classList.contains("hidden")&&root.children.length===0)
LoyaTeamChatDrawer.applyMode("sidebar")
toggle.click()
await tick()
check("after panic: the button opens the offline state",LoyaTeamChatDrawer.isOpen()&&!!root.querySelector(".tchat-offline"))
LoyaTeamChatDrawer.close()
check("closing the offline view drops it",!LoyaTeamChatDrawer.isOpen()&&root.children.length===0&&root.classList.contains("hidden"))
const lockNode=node("div","lockOverlay","lock-overlay")
doc.body.append(lockNode)
check("locked: the offline view does not open either",LoyaTeamChatDrawer.open()===false&&!LoyaTeamChatDrawer.isOpen()&&root.children.length===0)
lockNode.remove()
LoyaTeamChat.lockCheck()
check("hot key still needs chat on",LoyaTeamChatDrawer.onViewKey(dom.makeEvent("keydown",{ctrlKey:true,shiftKey:true,key:"O",code:"KeyO",target:doc.body}))===false)
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages","settings.js"),"utf8")
const pick=(name)=>{const start=source.indexOf("function "+name+"(");const next=source.indexOf("\nfunction ",start+1);return source.slice(start,next)}
const switched=[]
const flash=new Set()
const row={classList:{add:(name)=>flash.add(name),remove:(name)=>flash.delete(name)},scrolled:false,scrollIntoView(){this.scrolled=true}}
const encToggle={focused:false,closest:()=>row,focus(){this.focused=true}}
const tabs={teamchat:true,security:true}
const sandbox={goToPage:(key)=>{switched.push("page:"+key);return Promise.resolve()},setSwitchTab:(tab,sub)=>switched.push(tab+(sub?"/"+sub:"")),setTimeout:(run)=>run,document:{querySelector:(selector)=>{const tab=/data-tab="([a-z]+)"/.exec(selector);if(tab)return tabs[tab[1]]?{}:null;return selector==="#setProtectionChoice"?encToggle:null}}}
vm.createContext(sandbox)
vm.runInContext(pick("openSettingsTab")+"\nthis.openSettingsTab=openSettingsTab",sandbox)
check("deep link: the helper exists next to setSwitchTab",/function openSettingsTab\(tab,options\)/.test(source))
check("deep link: opens the Team chat tab",await sandbox.openSettingsTab("teamchat")===true&&switched.join(",")==="page:settings,teamchat")
switched.length=0
check("deep link: Security scrolls to and focuses the encryption at rest control",await sandbox.openSettingsTab("security",{focus:"#setEncToggle"})===true&&switched.join(",")==="page:settings,security"&&row.scrolled&&encToggle.focused&&flash.has("set-target-flash"))
switched.length=0
check("deep link: an unknown tab is refused",await sandbox.openSettingsTab("nope")===false&&switched.join(",")==="page:settings")
check("settings tab refresh tells the card to reload",/else if\(tab==="teamchat"&&typeof LoyaTeamChat!=="undefined"\)LoyaTeamChat\.emit\("settings-shown",tab\)/.test(source))
const html=fs.readFileSync(path.join(ROOT,"UI","pages","settings.html"),"utf8")
check("the Protection control the encryption link maps to exists in Security",html.split('data-tab-panel="security"')[1].split('data-tab-panel="backup"')[0].indexOf('id="setProtectionChoice"')>=0)
check("nothing ever written through innerHTML",dom.htmlWrites.length===0)
console.log((failed?"FAIL":"PASS")+" team_chat_offline: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_offline: "+(error&&error.stack||error));process.exit(1)})
