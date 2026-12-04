const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
let refuseSave=false
global.bridgeResolve=()=>true
global.bridgeCall=(name,args)=>{calls.push([name,args]);if(name==="teamchat.settings_set"){if(refuseSave)return Promise.reject(new Error("Pick sidebar or full tab for the chat view."));return Promise.resolve(Object.assign({},args[0]))}return Promise.resolve(null)}
const toasts=[]
global.showToast=(text,type)=>toasts.push([text,type])
global.localStorage={getItem(){return null},setItem(){}}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const mounted=[]
global.LoyaTeamChatRooms={groupRooms:(rooms)=>({rooms:(rooms||[]).filter((room)=>room.kind!=="direct"),direct:(rooms||[]).filter((room)=>room.kind==="direct")}),renderList(host,options){const list=doc.createElement("div");list.className="tchat-rooms";host.append(list);return {selected:options.selected,setSelected(uid){this.selected=uid},destroy(){list.remove()}}}}
global.LoyaTeamChatMessages={mount(host,options){const view=doc.createElement("div");view.className="tchat-room-view";const log=doc.createElement("div");log.className="tchat-log";const input=doc.createElement("textarea");input.className="tchat-composer-input";input.value="";view.append(log,input);host.append(view);const api={room:options.room,input,log,setRoom(uid){api.room=uid},focus(){input.focus()},destroy(){view.remove()}};mounted.push(api);return api}}
const {LoyaTeamChatDrawer}=require(path.join(ROOT,"UI","js","components","team-chat-drawer.js"))
const {LoyaTeamChatSettings}=require(path.join(ROOT,"UI","js","components","team-chat-settings.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const node=(tag,id,className)=>{const item=doc.createElement(tag);if(id)item.id=id;if(className)item.className=className;return item}
const shell=node("div","","shell")
const content=node("main","content")
const pages={}
;["dashboard","notes","chat"].forEach((key)=>{const section=node("section","","page");section.setAttribute("data-page",key);section.dataset.page=key;pages[key]=section;content.append(section)})
const nav=node("nav","bottomNav")
const left=node("div","bottomNavLeft","bottom-nav-group")
const centre=node("div","bottomNavCenter","bottom-nav-center")
const right=node("div","bottomNavRight","bottom-nav-group")
const ai=node("button","aiToggleBtn","ai-toggle-btn hidden")
const toggle=node("button","teamChatToggleBtn","ai-toggle-btn tchat-dock-btn hidden")
const label=node("span","","tchat-dock-label")
label.textContent="Chat"
const badge=node("span","teamChatBadge","tchat-dock-badge hidden")
toggle.append(node("i","","icon icon-chat"),label,badge)
const terminal=node("button","dockTerminalBtn","ai-toggle-btn dock-terminal-btn")
centre.append(ai,toggle,terminal)
const projects=node("button","","nav-btn")
projects.setAttribute("data-page","projects")
right.append(projects,node("button","","nav-btn"))
nav.append(left,centre,right)
const root=node("aside","teamChatRoot","tchat-drawer hidden")
const after=node("div","resizeN","resize-edge")
shell.append(content,nav,root,after)
doc.body.append(shell)
const shown=[]
global.goToPage=(key)=>{Object.keys(pages).forEach((name)=>pages[name].classList.toggle("active",name===key));shown.push(key);LoyaTeamChatDrawer.pageShown(key);return Promise.resolve()}
goToPage("dashboard")
const key=(extra)=>dom.makeEvent("keydown",Object.assign({ctrlKey:true,shiftKey:true,altKey:false,metaKey:false,key:"O",code:"KeyO",target:doc.body},extra||{}))
const order=(parent)=>parent.children.map((child)=>child.id||child.getAttribute("data-page")||"?")
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
;(async()=>{
check("modes and default",JSON.stringify(LoyaTeamChatDrawer.MODES)===JSON.stringify(["sidebar","tab"])&&LoyaTeamChatDrawer.DEFAULT_MODE==="sidebar")
check("unknown modes fall back to the sidebar",["window","",null,undefined,"TAB",7].every((value)=>LoyaTeamChatDrawer.normalizeMode(value)==="sidebar")&&LoyaTeamChatDrawer.normalizeMode("tab")==="tab")
check("button look per mode",LoyaTeamChatDrawer.buttonLook("sidebar").className==="ai-toggle-btn tchat-dock-btn"&&LoyaTeamChatDrawer.buttonLook("tab").className==="nav-btn tchat-dock-btn tchat-dock-nav"&&LoyaTeamChatDrawer.buttonLook("tab").page==="chat"&&LoyaTeamChatDrawer.buttonLook("sidebar").page==="")
check("hot key is Ctrl+Shift+O only",LoyaTeamChatDrawer.VIEW_KEY==="Ctrl+Shift+O"&&LoyaTeamChatDrawer.isViewKey(key())&&LoyaTeamChatDrawer.isViewKey(key({key:"o"}))&&!LoyaTeamChatDrawer.isViewKey(key({altKey:true}))&&!LoyaTeamChatDrawer.isViewKey(key({shiftKey:false}))&&!LoyaTeamChatDrawer.isViewKey(key({ctrlKey:false}))&&!LoyaTeamChatDrawer.isViewKey(key({key:"P",code:"KeyP"})))
check("init finds the markup",LoyaTeamChatDrawer.init()===true)
check("sidebar: the round toggle sits between AI Assistant and Terminal",JSON.stringify(order(centre))===JSON.stringify(["aiToggleBtn","teamChatToggleBtn","dockTerminalBtn"]))
check("button is visible while chat is off, without a badge",!toggle.classList.contains("hidden")&&badge.classList.contains("hidden"))
check("hot key does nothing while chat is off",LoyaTeamChatDrawer.onViewKey(key())===false&&LoyaTeamChatDrawer.mode()==="sidebar")
LoyaTeamChat.state.enabled=true
LoyaTeamChat.state.rooms=[{uid:"rm_a",name:"Alpha"},{uid:"rm_b",name:"Bravo"}]
LoyaTeamChat.state.unread={rm_a:3}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("sidebar: button shown with the badge",!toggle.classList.contains("hidden")&&toggle.classList.contains("ai-toggle-btn")&&badge.textContent==="3"&&!badge.classList.contains("hidden"))
check("sidebar: no page link on the round toggle",toggle.getAttribute("data-page")===null&&toggle.getAttribute("aria-controls")==="teamChatRoot")
LoyaTeamChat.emit("settings",{view_mode:"tab"})
check("settings tab mode: Chat becomes a labeled nav button in the same place",toggle.classList.contains("nav-btn")&&toggle.classList.contains("tchat-dock-nav")&&!toggle.classList.contains("ai-toggle-btn")&&toggle.getAttribute("data-page")==="chat"&&toggle.parentNode===centre)
check("tab mode: the centre stays AI Assistant, Chat, Terminal and the right group starts with Projects",JSON.stringify(order(centre))===JSON.stringify(["aiToggleBtn","teamChatToggleBtn","dockTerminalBtn"])&&order(right)[0]==="projects"&&right.children.length===2)
check("tab mode: badge still works",badge.textContent==="3"&&toggle.getAttribute("aria-label")==="Team chat, 3 unread"&&toggle.children.indexOf(badge)>=0)
check("tab mode: the chat lives in the chat page",root.parentNode===pages.chat&&root.classList.contains("tchat-in-page"))
LoyaTeamChat.emit("settings",{view_mode:"sidebar"})
check("back to sidebar: toggle and drawer return",order(centre)[1]==="teamChatToggleBtn"&&root.parentNode===shell&&shell.children.indexOf(root)===shell.children.indexOf(after)-1&&!root.classList.contains("tchat-in-page"))
toggle.click()
check("sidebar: the toggle opens the drawer",LoyaTeamChatDrawer.isOpen()&&!root.classList.contains("hidden")&&toggle.getAttribute("aria-expanded")==="true"&&shell.classList.contains("tchat-drawer-open"))
LoyaTeamChatDrawer.selectRoom("rm_b")
const composer=mounted[0].input
composer.value="draft not sent yet"
composer.focus()
mounted[0].log.scrollHeight=2000
mounted[0].log.clientHeight=300
mounted[0].log.scrollTop=420
check("the header has the switch button",!!root.querySelector(".tchat-mode-btn")&&/full tab \(Ctrl\+Shift\+O\)/.test(root.querySelector(".tchat-mode-btn").getAttribute("aria-label")))
calls.length=0
check("hot key switches to the full tab",LoyaTeamChatDrawer.onViewKey(key())===true&&LoyaTeamChatDrawer.mode()==="tab")
await tick()
check("the mode is saved through the bridge",calls.some(([name,args])=>name==="teamchat.settings_set"&&JSON.stringify(args)===JSON.stringify([{view_mode:"tab"}])))
check("switching keeps the room, the draft and the open view",LoyaTeamChatDrawer.isOpen()&&LoyaTeamChatDrawer.view.room==="rm_b"&&mounted.length===1&&composer.value==="draft not sent yet"&&root.contains(composer)&&doc.activeElement===composer&&mounted[0].log.scrollTop===420)
check("the open view moves to the chat page",pages.chat.classList.contains("active")&&root.parentNode===pages.chat&&!root.classList.contains("hidden")&&!shell.classList.contains("tchat-drawer-open"))
check("tab mode: the Chat button did not move when switching with the hot key",JSON.stringify(order(centre))===JSON.stringify(["aiToggleBtn","teamChatToggleBtn","dockTerminalBtn"])&&toggle.classList.contains("nav-btn"))
check("tab mode: the Chat button is the active page",toggle.classList.contains("active")&&toggle.getAttribute("aria-current")==="page"&&toggle.getAttribute("aria-expanded")===null)
check("the header button now offers the sidebar",/sidebar/.test(root.querySelector(".tchat-mode-btn").getAttribute("aria-label"))&&root.querySelector(".tchat-mode-btn").querySelector(".tchat-icon").className.indexOf("tchat-icon-restore")>=0)
root.querySelector(".tchat-mode-btn").click()
await tick()
check("header button switches back, room and draft kept, previous page shown",LoyaTeamChatDrawer.mode()==="sidebar"&&LoyaTeamChatDrawer.isOpen()&&LoyaTeamChatDrawer.view.room==="rm_b"&&composer.value==="draft not sent yet"&&pages.dashboard.classList.contains("active")&&!root.classList.contains("hidden")&&root.parentNode===shell)
LoyaTeamChatDrawer.onViewKey(key())
await tick()
goToPage("notes")
check("tab mode: leaving the page closes the view",!LoyaTeamChatDrawer.isOpen()&&!toggle.classList.contains("active"))
toggle.click()
check("tab mode: the Chat button opens the page on the same room",LoyaTeamChatDrawer.isOpen()&&pages.chat.classList.contains("active")&&LoyaTeamChatDrawer.view.room==="rm_b")
LoyaTeamChatDrawer.close()
check("tab mode: close goes back to the page you came from",!LoyaTeamChatDrawer.isOpen()&&pages.notes.classList.contains("active"))
const xterm=node("div","","xterm")
const xtermInput=node("textarea")
xterm.append(xtermInput)
doc.body.append(xterm)
xtermInput.focus()
check("hot key is left to programs in the terminal emulator",LoyaTeamChatDrawer.onViewKey(key({target:xtermInput}))===false&&LoyaTeamChatDrawer.mode()==="tab")
const plainInput=node("input")
doc.body.append(plainInput)
plainInput.focus()
const typed=key({target:plainInput})
check("hot key works from a text field and types nothing",LoyaTeamChatDrawer.onViewKey(typed)===true&&typed.defaultPrevented&&LoyaTeamChatDrawer.mode()==="sidebar")
await tick()
check("hot key ignores held repeats",LoyaTeamChatDrawer.onViewKey(key({repeat:true}))===false)
refuseSave=true
await LoyaTeamChatDrawer.setMode("tab")
check("a refused save puts the mode back",LoyaTeamChatDrawer.mode()==="sidebar"&&toasts.some(([text,type])=>type==="error"&&/chat view/.test(text)))
refuseSave=false
await LoyaTeamChatDrawer.setMode("tab")
toggle.click()
check("tab mode open before panic",LoyaTeamChatDrawer.isOpen()&&pages.chat.classList.contains("active"))
LoyaTeamChat.state.enabled=false
LoyaTeamChat.emit("disabled",{enabled:false})
check("panic or off hides the page view and keeps the button",!LoyaTeamChatDrawer.isOpen()&&!pages.chat.classList.contains("active")&&root.children.length===0&&root.classList.contains("hidden")&&!toggle.classList.contains("hidden")&&badge.classList.contains("hidden"))
check("the chat page opens in the offline state while off",(goToPage("chat"),LoyaTeamChatDrawer.isOpen()&&pages.chat.classList.contains("active")&&!!root.querySelector(".tchat-offline")&&!root.querySelector(".tchat-rooms")))
LoyaTeamChatDrawer.close()
LoyaTeamChat.emit("settings",{view_mode:"sidebar"})
check("panic in sidebar mode keeps the drawer hidden",root.classList.contains("hidden")&&root.parentNode===shell)
LoyaTeamChat.state.enabled=true
const lockNode=node("div","lockOverlay","lock-overlay")
doc.body.append(lockNode)
check("locked: the drawer does not open and nothing is rendered",LoyaTeamChatDrawer.open("rm_a")===false&&!LoyaTeamChatDrawer.isOpen()&&root.children.length===0)
lockNode.remove()
const openedUnlocked=LoyaTeamChatDrawer.open("rm_a")&&LoyaTeamChatDrawer.isOpen()&&root.children.length>0
doc.body.append(lockNode)
LoyaTeamChat.lockCheck()
check("locking closes the drawer and drops the rendered history",openedUnlocked&&!LoyaTeamChatDrawer.isOpen()&&root.children.length===0&&root.classList.contains("hidden")&&LoyaTeamChatDrawer.view.room==="rm_a")
lockNode.remove()
LoyaTeamChat.lockCheck()
LoyaTeamChat.state.enabled=false
check("nothing ever written through innerHTML",dom.htmlWrites.length===0)
const S=LoyaTeamChatSettings
check("retention default is 90 days and on",JSON.stringify(S.retentionView({}))===JSON.stringify({on:true,unit:"days",value:90})&&JSON.stringify(S.retentionView({retention_hours:2160,retention_unit:"days"}))===JSON.stringify({on:true,unit:"days",value:90}))
check("retention shows hours back as hours",JSON.stringify(S.retentionView({retention_hours:36,retention_unit:"hours"}))===JSON.stringify({on:true,unit:"hours",value:36}))
check("retention off keeps a usable number",S.retentionView({retention_hours:0,retention_unit:"days"}).on===false&&S.retentionView({retention_hours:0}).value===90)
check("retention patch in days and hours",JSON.stringify(S.retentionPatch(true,"30","days").patch)===JSON.stringify({retention_hours:720,retention_unit:"days"})&&JSON.stringify(S.retentionPatch(true,"12","hours").patch)===JSON.stringify({retention_hours:12,retention_unit:"hours"}))
check("retention off sends zero",JSON.stringify(S.retentionPatch(false,"abc","hours").patch)===JSON.stringify({retention_hours:0,retention_unit:"hours"}))
check("retention range refused",!S.retentionPatch(true,"0","hours").ok&&!S.retentionPatch(true,"3651","days").ok&&!S.retentionPatch(true,"87601","hours").ok&&S.retentionPatch(true,"3650","days").ok&&S.retentionPatch(true,"1","hours").ok&&!S.retentionPatch(true,"1.5","days").ok&&!S.retentionPatch(true,"","days").ok&&!S.retentionPatch(true,"-3","days").ok)
check("retention hint",S.retentionHint(true,90,"days")==="Messages older than 90 days are deleted from this device. Other devices keep their own copy."&&S.retentionHint(true,1,"hours")==="Messages older than 1 hour are deleted from this device. Other devices keep their own copy."&&/until you delete it/.test(S.retentionHint(false,90,"days")))
const shortcuts=fs.readFileSync(path.join(ROOT,"UI","js","components","shortcuts.js"),"utf8")
check("the shortcuts sheet lists the hot key next to the panic key",/\{keys:"Ctrl\+Shift\+F12"[^\n]*\n\{keys:"Ctrl\+Shift\+O",desc:"Team chat: switch between the sidebar and the full tab/.test(shortcuts))
check("the hot key is reserved for chains, terminal keys and tools",/const out=\["Ctrl\+Shift\+O",/.test(shortcuts))
const settingsSource=fs.readFileSync(path.join(ROOT,"UI","js","components","team-chat-settings.js"),"utf8")
check("settings card has the view control and the history switch",settingsSource.indexOf('"Open Team chat as"')>=0&&settingsSource.indexOf('"Delete old chat history automatically"')>=0&&settingsSource.indexOf("retention_days")<0)
console.log((failed?"FAIL":"PASS")+" team_chat_view: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_view: "+(error&&error.stack||error));process.exit(1)})
