const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const dom=require("./team_chat_dom.cjs")
const doc=dom.install()
const calls=[]
const HOSTILE='<img src=x onerror="window.pwned=1">'
const rows=[
{id:1,uid:"m1",room_uid:"r1",sender_device:"tc_b",sender_label:"Sam "+HOSTILE,kind:"text",body:"hi "+HOSTILE,sent_at:"2026-12-03T10:42:00Z",state:"received"},
{id:2,uid:"m2",room_uid:"r1",sender_device:"tc_a",own:true,kind:"text",body:"run:\n```bash\nnmap -sV 10.0.0.1\n```\ndone",sent_at:"2026-12-03T10:43:00Z",state:"delivered"},
{id:3,uid:"m3",room_uid:"r1",sender_device:"tc_b",sender_label:"Lee",kind:"share",ref_uid:"s1",share:{uid:"s1",kind:"profiles",label:"Web01 "+HOSTILE,counts:{profiles:2},secret:false,state:"offered"},sent_at:"2026-12-03T10:44:00Z"},
{id:4,uid:"m4",room_uid:"r1",sender_device:"tc_b",sender_label:"Lee",kind:"file",ref_uid:"f1",file:{uid:"f1",name:"payload.exe",size:2048,state:"offered"},sent_at:"2026-12-03T10:45:00Z"}]
const bridge={
status:()=>({enabled:true,listening:true}),
messages:()=>rows.map((row)=>Object.assign({},row)),
send:(room,text,reply)=>({id:9,uid:"m9",room_uid:room,own:true,kind:"text",body:text,state:"queued",sent_at:"2026-12-03T10:50:00Z"}),
mark_read:()=>true
}
global.bridgeResolve=(name)=>{const key=name.split(".").pop();return name.indexOf("teamchat.")===0&&bridge[key]?{fn:bridge[key]}:null}
global.bridgeCall=(name,args)=>{calls.push([name,args]);const key=name.split(".").pop();return bridge[key]?Promise.resolve(bridge[key].apply(null,args||[])):Promise.reject(new Error("missing "+name))}
global.showToast=()=>{}
const {LoyaTeamChat}=require(path.join(ROOT,"UI","js","components","team-chat-core.js"))
const {LoyaTeamChatMessages}=require(path.join(ROOT,"UI","js","components","team-chat-messages.js"))
const {LoyaTeamChatShare}=require(path.join(ROOT,"UI","js","components","team-chat-share.js"))
const {LoyaTeamChatRooms}=require(path.join(ROOT,"UI","js","components","team-chat-rooms.js"))
global.LoyaTeamChat=LoyaTeamChat
global.LoyaTeamChatShare=LoyaTeamChatShare
global.LoyaTeamChatRooms=LoyaTeamChatRooms
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const tick=()=>new Promise((resolve)=>setImmediate(resolve))
;(async()=>{
const split=LoyaTeamChatMessages.splitFences
check("plain text is one part",JSON.stringify(split("hello"))===JSON.stringify([{type:"text",text:"hello"}]))
const fenced=split("a\n```sh\nls -la\n```\nb")
check("fence splits into text, code, text",fenced.length===3&&fenced[1].type==="code"&&fenced[1].lang==="sh"&&fenced[1].text==="ls -la"&&fenced[2].text==="\nb")
check("unterminated fence stays text",split("```js\nalert(1)").every((part)=>part.type==="text"))
check("two fences",split("```\na\n```x```\nb\n```").filter((part)=>part.type==="code").length===2)
const box=doc.createElement("div")
LoyaTeamChatMessages.renderBody(box,"hi "+HOSTILE+"\n```bash\nrm -rf / "+HOSTILE+"\n```")
check("hostile text kept as text",box.textContent.indexOf(HOSTILE)>=0)
check("no element made from message text",box.querySelectorAll("img,script,a,iframe").length===0)
check("code fence becomes a pre block",!!box.querySelector("pre")&&box.querySelector("pre").textContent.indexOf("rm -rf /")===0)
const fenceButtons=box.querySelectorAll("button").map((node)=>node.textContent)
check("code fence offers Copy only, never Run",fenceButtons.length===1&&fenceButtons[0]==="Copy"&&!fenceButtons.some((text)=>/run|insert|terminal/i.test(text)))
const png="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
check("png data URL accepted",LoyaTeamChatShare.safeImageUrl(png)===png)
check("other data URLs refused",["data:image/svg+xml;base64,PHN2Zz4=","data:image/jpeg;base64,AAAA","data:text/html;base64,PGI+","javascript:alert(1)","http://10.0.0.5/a.png","","data:image/png;base64,AA\"><img"].every((value)=>LoyaTeamChatShare.safeImageUrl(value)===null))
const share=LoyaTeamChatShare.shareCard(rows[2])
check("share card label stays text",share.element.getAttribute("aria-label").indexOf(HOSTILE)>=0&&share.element.querySelectorAll("img").length===0)
check("incoming share offers preview and dismiss",share.element.querySelectorAll("button").map((node)=>node.textContent).join(",")==="Preview import,Dismiss")
const ownShare=LoyaTeamChatShare.shareCard(Object.assign({},rows[2],{own:true}))
check("own share has no preview button",ownShare.element.querySelectorAll("button").length===0)
const exe=LoyaTeamChatShare.fileCard(rows[3])
check("executable labelled",exe.element.querySelector(".tchat-badge-danger")&&exe.element.querySelector(".tchat-badge-danger").textContent==="Executable")
check("incoming file needs accept first",exe.element.querySelectorAll("button").map((node)=>node.textContent).join(",")==="Accept,Decline")
check("executable never previewed",!LoyaTeamChatShare.canPreviewImage({name:"a.exe",mime:"image/png",state:"done"}))
check("svg never previewed",!LoyaTeamChatShare.canPreviewImage({name:"a.svg",mime:"image/svg+xml",state:"done"}))
check("png previewed only when done",LoyaTeamChatShare.canPreviewImage({name:"a.png",mime:"image/png",state:"done"})&&!LoyaTeamChatShare.canPreviewImage({name:"a.png",mime:"image/png",state:"transferring"}))
check("executable by extension",["x.ps1","x.BAT","x.sh","x.dll"].every((name)=>LoyaTeamChatShare.isExecutable({name}))&&!LoyaTeamChatShare.isExecutable({name:"x.txt"}))
check("counts text",LoyaTeamChatShare.countsText({profiles:2,notes:1,loot:0})==="2 profiles, 1 note")
const done=LoyaTeamChatShare.fileCard({own:false,sender_label:"Lee",file:{uid:"f2",name:"shot.png",mime:"image/png",state:"done",size:10}})
check("done image offers save and preview",done.element.querySelectorAll("button").map((node)=>node.textContent).join(",")==="Save as,Preview")
done.update({state:"failed"})
check("card update redraws",done.element.querySelectorAll("button").length===0)
LoyaTeamChat.state.rooms=[{uid:"r1",kind:"project",name:"ACME "+HOSTILE,members:[{device_id:"tc_a",label:"Me"},{device_id:"tc_b",label:"Sam"}]}]
const host=doc.createElement("div")
doc.body.append(host)
const view=LoyaTeamChatMessages.mount(host,{room:"r1",showMembers:true})
await tick();await tick()
check("messages listed",host.querySelectorAll(".tchat-msg").length===4)
check("room title stays text",host.querySelector(".tchat-room-title").textContent==="# ACME "+HOSTILE)
check("sender label stays text",host.querySelector(".tchat-msg-who").textContent==="Sam "+HOSTILE)
check("own message shows delivery state",host.querySelector(".tchat-msg-own .tchat-msg-state").textContent==="Delivered")
check("log is a live region",host.querySelector(".tchat-log").getAttribute("role")==="log"&&host.querySelector(".tchat-log").getAttribute("aria-live")==="polite")
const input=host.querySelector("textarea")
check("composer has a label",input.getAttribute("aria-label")==="Message")
input.value="hello "+HOSTILE
input.dispatchEvent(dom.makeEvent("input"))
host.querySelector("form.tchat-composer").dispatchEvent(dom.makeEvent("submit"))
await tick();await tick()
const sent=calls.find((call)=>call[0]==="teamchat.send")
check("send calls the bridge with the raw text",sent&&sent[1][0]==="r1"&&sent[1][1]==="hello "+HOSTILE)
check("sent message appended as text",host.querySelectorAll(".tchat-msg").length===5&&host.textContent.indexOf("hello "+HOSTILE)>=0)
LoyaTeamChat.handleEvent({type:"message",room:"r1",message:{id:10,uid:"m10",room_uid:"r1",sender_device:"tc_b",sender_label:"Sam",kind:"text",body:"new one",sent_at:"2026-12-03T10:51:00Z"}})
check("poll message appended",host.querySelectorAll(".tchat-msg").length===6)
LoyaTeamChat.handleEvent({type:"message_state",room:"r1",uid:"m9",state:"delivered"})
const stateChip=host.querySelectorAll(".tchat-msg").find((node)=>node.dataset.uid==="m9").querySelector(".tchat-msg-state")
check("message state updates in place",stateChip.textContent==="Delivered")
LoyaTeamChat.handleEvent({type:"message",room:"other",message:{id:11,uid:"m11",room_uid:"other",kind:"text",body:"elsewhere"}})
check("other room messages ignored",host.querySelectorAll(".tchat-msg").length===6)
check("counter quiet under 15000",LoyaTeamChatMessages.counterText(100)===""&&/left/.test(LoyaTeamChatMessages.counterText(15500))&&/Too long/.test(LoyaTeamChatMessages.counterText(16001)))
view.destroy()
check("destroy removes the view",!doc.body.contains(host.querySelector(".tchat-room-view"))&&host.children.length===0)
check("nothing ever written through innerHTML",dom.htmlWrites.length===0)
const names=["team-chat-core","team-chat-drawer","team-chat-rooms","team-chat-messages","team-chat-share","team-chat-pairing","team-chat-settings","team-chat-project-tab","team-chat-drop"]
const sources=names.map((name)=>fs.readFileSync(path.join(ROOT,"UI","js","components",name+".js"),"utf8"))
const css=fs.readFileSync(path.join(ROOT,"UI","css","team-chat.css"),"utf8")
check("style: no blank lines, no comments, no long dashes",sources.concat([css]).every((source)=>!/\n\s*\n/.test(source)&&!/(^|[^:])\/\/|\/\*/.test(source)&&!new RegExp("["+String.fromCharCode(8211,8212)+"]").test(source)))
check("no HTML sinks in team chat code",sources.every((source)=>!/innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function/.test(source)))
check("no href and the only src values are checked images",sources.every((source)=>!/\.href\s*=/.test(source))&&sources.join("\n").split(/\.src\s*=/).length===3&&/image\.src=url/.test(sources[4])&&/const url=typeof LoyaTeamChatShare!=="undefined"\?LoyaTeamChatShare\.safeImageUrl\(item\.preview\):null[\s\S]{0,120}preview\.src=url/.test(sources[8]))
check("css: one rule per line",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
check("css: WebKitGTK safe",!/:has\(|color-mix|@container|backdrop-filter/.test(css))
check("css: classes use the tchat prefix",css.split("\n").filter(Boolean).every((line)=>(line.split("{")[0].match(/\.[A-Za-z][A-Za-z0-9_-]*/g)||[]).every((name)=>name.indexOf(".tchat-")===0||name===".bottom-nav"||name===".expanded")))
const icons=[...css.matchAll(/Assets\/icons\/([a-z0-9-]+\.svg)/g)].map((match)=>match[1])
check("css: every icon is a local file",icons.length>10&&icons.every((name)=>fs.existsSync(path.join(ROOT,"Assets","icons",name))))
const used=[...sources.join("\n").matchAll(/icon:"([a-z-]+)"|chat\.icon\("([a-z-]+)"\)/g)].map((match)=>match[1]||match[2])
check("every icon used in code has a css rule",used.length>10&&used.every((name)=>css.indexOf(".tchat-icon-"+name+" ")>=0))
check("ids use the teamChat prefix, plus the dock slots the chat button moves between",sources.every((source)=>[...source.matchAll(/getElementById\("([^"]+)"\)/g)].every((match)=>match[1].indexOf("teamChat")===0||["lockOverlay","bottomNavCenter","dockTerminalBtn"].indexOf(match[1])>=0)))
const layoutCss=fs.readFileSync(path.join(ROOT,"UI","css","layout.css"),"utf8")
const fillRule=layoutCss.split(/\r?\n/).find((line)=>line.indexOf('.page[data-page="projects"]')>=0&&/padding-bottom:\d+px\}$/.test(line))||""
check("tab mode: the chat page fills the page area like Projects",fillRule.indexOf('.page[data-page="chat"]')>=0&&!/\.page\[data-page="chat"\]\{padding-bottom:48px\}/.test(layoutCss))
check("tab mode: bubbles are capped, the sidebar keeps its widths",/\.tchat-in-page \.tchat-msg \{ max-width: min\(70%, 720px\); \}/.test(css)&&/\.tchat-in-page \.tchat-msg-card \{ width: 560px; max-width: 86%; \}/.test(css)&&/\.tchat-msg \{[^}]*max-width: 86%;/.test(css))
console.log((failed?"FAIL":"PASS")+" team_chat_render: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL team_chat_render: "+(error&&error.stack||error));process.exit(1)})
