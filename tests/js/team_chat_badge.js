const path=require("path")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
global.bridgeResolve=()=>null
global.bridgeCall=()=>Promise.reject(new Error("no bridge"))
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
global.LoyaTeamChat=LoyaTeamChat
const {LoyaTeamChatDrawer}=require(path.join(ROOT,"UI","js","components","team-chat-drawer.js"))
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
check("no count is empty",LoyaTeamChat.unreadText(0)===""&&LoyaTeamChat.unreadText(-3)===""&&LoyaTeamChat.unreadText("x")==="")
check("counts up to 99",LoyaTeamChat.unreadText(1)==="1"&&LoyaTeamChat.unreadText(99)==="99")
check("over 99 shows 99+",LoyaTeamChat.unreadText(100)==="99+"&&LoyaTeamChat.unreadText(5000)==="99+")
const rooms=[{uid:"a"},{uid:"b",muted:true},{uid:"c"}]
check("muted rooms are not counted",LoyaTeamChat.totalUnread(rooms,{a:2,b:40,c:3})===5)
check("bad numbers ignored",LoyaTeamChat.totalUnread(rooms,{a:"x",c:-4})===0)
check("badge state hidden at zero",LoyaTeamChatDrawer.badgeState(0).hidden===true&&LoyaTeamChatDrawer.badgeState(0).label==="Team chat")
check("badge state label for screen readers",LoyaTeamChatDrawer.badgeState(3).label==="Team chat, 3 unread"&&LoyaTeamChatDrawer.badgeState(150).label==="Team chat, more than 99 unread"&&LoyaTeamChatDrawer.badgeState(150).text==="99+")
check("width clamped",LoyaTeamChatDrawer.clampWidth(100)===320&&LoyaTeamChatDrawer.clampWidth(900)===560&&LoyaTeamChatDrawer.clampWidth("abc")===380&&LoyaTeamChatDrawer.clampWidth(400)===400)
global.localStorage={getItem(){throw new Error("blocked")},setItem(){throw new Error("blocked")}}
check("storage failure falls back",LoyaTeamChatDrawer.loadWidth()===380)
LoyaTeamChatDrawer.saveWidth(400)
check("storage failure on save is quiet",true)
const toggle=doc.createElement("button")
toggle.id="teamChatToggleBtn"
toggle.className="ai-toggle-btn tchat-dock-btn hidden"
const badge=doc.createElement("span")
badge.id="teamChatBadge"
badge.className="tchat-dock-badge hidden"
toggle.append(badge)
const root=doc.createElement("aside")
root.id="teamChatRoot"
root.className="tchat-drawer hidden"
const shell=doc.createElement("div")
shell.append(toggle,root)
doc.body.append(shell)
check("init finds the markup",LoyaTeamChatDrawer.init()===true)
check("button visible while off, without a badge",!toggle.classList.contains("hidden")&&badge.classList.contains("hidden")&&toggle.getAttribute("aria-label")==="Team chat (off)")
check("button controls the drawer",toggle.getAttribute("aria-controls")==="teamChatRoot"&&toggle.getAttribute("aria-expanded")==="false")
check("badge hidden from screen readers (label carries the count)",badge.getAttribute("aria-hidden")==="true")
LoyaTeamChat.state.enabled=true
LoyaTeamChat.state.rooms=rooms
LoyaTeamChat.state.unread={a:4,b:9,c:1}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("button shown when on",!toggle.classList.contains("hidden"))
check("badge shows unmuted total",badge.textContent==="5"&&!badge.classList.contains("hidden"))
check("button label has the count",toggle.getAttribute("aria-label")==="Team chat, 5 unread")
LoyaTeamChat.state.unread={a:120}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("badge caps at 99+",badge.textContent==="99+")
LoyaTeamChat.state.unread={}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
check("badge hidden at zero",badge.classList.contains("hidden")&&badge.textContent==="")
LoyaTeamChat.state.unread={a:7}
LoyaTeamChat.emit("unread",LoyaTeamChat.state.unread)
LoyaTeamChat.state.enabled=false
LoyaTeamChat.emit("disabled",{enabled:false})
check("button stays when switched off, the badge hides",!toggle.classList.contains("hidden")&&badge.classList.contains("hidden")&&toggle.getAttribute("aria-label")==="Team chat (off)")
check("drawer opens the offline state while off",LoyaTeamChatDrawer.open()===true&&!root.classList.contains("hidden")&&!!root.querySelector(".tchat-offline"))
check("without the bridge the offline state says so and offers no settings button",/not part of this build/.test(root.querySelector(".tchat-problem").textContent)&&!root.querySelector(".tchat-primary"))
console.log((failed?"FAIL":"PASS")+" team_chat_badge: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
