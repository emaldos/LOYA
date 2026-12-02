const LoyaTeamChatProjectTab=(()=>{
function core(){return typeof LoyaTeamChat!=="undefined"?LoyaTeamChat:null}
function openSettings(){
const go=typeof goToPage==="function"?Promise.resolve(goToPage("settings")):Promise.resolve()
return go.then(()=>{if(typeof setSwitchTab==="function")setSwitchTab("extensions")}).catch(()=>null)
}
function mount(container,project){
const chat=core()
if(!chat||!container||!project)return ()=>{}
const host=chat.el("div","tchat-project")
container.append(host)
let alive=true
let messages=null
let roomUid=""
const unmountRoom=()=>{if(messages){messages.destroy();messages=null}chat.setActive("project-tab",false)}
const notice=(text,withButton)=>{
host.textContent=""
host.append(chat.el("p","tchat-muted",text))
if(withButton)host.append(chat.button("Open Team chat settings","tchat-small",()=>openSettings(),{icon:"settings"}))
}
const createForm=()=>{
host.textContent=""
host.append(chat.el("h3","tchat-subtitle","Team chat"),chat.el("p","tchat-muted","This project has no room yet. Create it and pick the paired devices that work on "+String(project.name||"the project")+". You own the room and manage its members."))
const create=chat.button("Create the project room","tchat-primary",()=>{if(typeof LoyaTeamChatRooms!=="undefined")LoyaTeamChatRooms.openCreate({project}).then((room)=>{if(room)draw()})},{icon:"add"})
host.append(create)
}
const showRoom=(room)=>{
if(messages&&roomUid===room.uid)return
unmountRoom()
host.textContent=""
roomUid=room.uid
messages=LoyaTeamChatMessages.mount(host,{room:room.uid,showMembers:true})
chat.setActive("project-tab",true)
}
const draw=()=>{
if(!alive)return Promise.resolve()
if(!chat.bridgeReady()){unmountRoom();notice("Team chat is not part of this build.",false);return Promise.resolve()}
if(!chat.state.enabled){unmountRoom();roomUid="";notice("Team chat is off. Turn it on in Settings, Extensions, Team chat to talk with your team about this project.",true);return Promise.resolve()}
return chat.call("room_for_project",[String(project.uid||"")]).then((room)=>{
if(!alive)return
if(room&&room.uid){if(!chat.roomByUid(room.uid))chat.state.rooms=chat.state.rooms.concat([room]);showRoom(room)}
else{unmountRoom();roomUid="";createForm()}
}).catch((error)=>{if(alive){unmountRoom();notice(chat.errorText(error,"The project room could not be loaded."),false)}})
}
const offs=[chat.on("status",()=>{const on=!!chat.state.enabled;if(on!==!!messages||!on)draw()}),chat.on("rooms",()=>{if(!messages)draw();else if(roomUid&&!chat.roomByUid(roomUid))draw()})]
if(chat.bridgeReady()&&!chat.state.status)chat.refresh().then(draw);else draw()
return ()=>{alive=false;offs.forEach((off)=>off());unmountRoom();host.remove()}
}
function register(registry){
if(!registry||typeof registry.register!=="function")return false
registry.register("projects.tabs",{id:"teamchat",label:"Team chat",icon:"chat",order:80,mount})
return true
}
if(typeof window!=="undefined")register(window.LoyaExtensions)
return {mount,register,openSettings}
})()
if(typeof window!=="undefined")window.LoyaTeamChatProjectTab=LoyaTeamChatProjectTab
if(typeof module!=="undefined"&&module.exports)module.exports={LoyaTeamChatProjectTab}
