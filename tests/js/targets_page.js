const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const src=read("UI","js","pages","targets.js")
const T=require(path.join(ROOT,"UI","js","pages","targets.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
check("tabs: profiles and elements, data forwards to the workspace panel",T.tgtNormalizeTab("profiles").tab==="profiles"&&T.tgtNormalizeTab("elements").tab==="elements"&&T.tgtNormalizeTab("data").tab==="workspace"&&JSON.stringify(T.TGT_TABS)==='["profiles","elements"]'&&T.tgtShownTab("workspace")==="profiles"&&T.tgtShownTab("elements")==="elements")
check("tabs: targets is an alias of profiles",JSON.stringify(T.tgtNormalizeTab("targets"))==='{"tab":"profiles","area":""}')
check("tabs: loot opens the workspace data on the Loot area",JSON.stringify(T.tgtNormalizeTab("loot"))==='{"tab":"workspace","area":"loot"}')
check("tabs: unknown names fall back to profiles",T.tgtNormalizeTab("bogus").tab==="profiles"&&T.tgtNormalizeTab(undefined).tab==="profiles")
check("engagement options keep the four states",T.TGT_ENGAGEMENT_STATUSES.map((s)=>s.value).join()==="not_started,in_progress,compromised,reported"&&/<option value="reported" selected>Reported<\/option>/.test(T.tgtEngagementOptionsHtml("reported")))
check("count label",T.tgtCountLabel(4,4,"profile")==="4 profiles"&&T.tgtCountLabel(1,1,"item")==="1 item"&&T.tgtCountLabel(1,4,"profile")==="1 of 4")
const forwarded=[]
const context=vm.createContext({console,CustomEvent:class{constructor(name,init){this.type=name;this.detail=init&&init.detail}},document:{querySelectorAll:()=>[],dispatchEvent:(event)=>forwarded.push(["event",event.type,event.detail.kind]),addEventListener(){},getElementById:()=>null},
showToast:(message,type)=>forwarded.push(["toast",type]),
profilesOpenForm:(targetId,options)=>{forwarded.push(["form",targetId,JSON.stringify(options)]);return true},
profilesRefresh:()=>{forwarded.push(["refresh"]);return Promise.resolve()},
profilesShowTarget:(targetId)=>{forwarded.push(["show",targetId]);return targetId==="t1"},
elementsTabRefresh:()=>{forwarded.push(["keys"]);return Promise.resolve()},
elementsTabShowKey:(name)=>{forwarded.push(["key",name]);return name==="IPv4"},
tgtDataShow:(area)=>forwarded.push(["data",area])})
vm.runInContext(src+"\nglobalThis.state=tgtState",context)
const take=()=>forwarded.splice(0,forwarded.length).map((entry)=>entry.join(" ")).join(", ")
context.tgtSwitchTab("loot")
check("loot alias shows the Loot area",context.state.tab==="workspace"&&take()==="data loot")
context.tgtSwitchTab("data")
check("data tab keeps the last area",take()==="data loot")
context.tgtOpenTargetForm({id:"t1",values:{}})
check("tgtOpenTargetForm(target) opens the profile form on its id",take()==='form t1 {}'&&context.state.tab==="profiles")
context.tgtOpenTargetForm(null,{focusElements:["IPv4"]})
check("tgtOpenTargetForm(null) opens a new profile, options pass through",take()==='form  {"focusElements":["IPv4"]}')
check("tgtShowTarget forwards",context.tgtShowTarget("t1")===true&&take()==="show t1")
context.state.profiles=[{id:"t1",name:"Web01"}]
check("tgtShowTargetNamed matches the name without case",context.tgtShowTargetNamed(" web01 ")===true&&context.tgtShowTargetNamed("nope")===false&&take()==="show t1")
check("tgtState.targets is the profile list",context.state.targets===context.state.profiles)
check("tgtShowKey forwards to the Elements tab",context.tgtShowKey("IPv4")===true&&context.tgtShowKey("X")===false&&take()==="key IPv4, key X")
async function main(){
await context.tgtRefreshAll()
check("tgtRefreshAll refreshes profiles and elements",take()==="refresh, keys")
await context.tgtKeysChanged("rename")
check("tgtKeysChanged tells other pages, then refreshes",take()==="event loya:target-keys-changed rename, refresh, keys")
await context.tgtRevealTarget("t1")
check("tgtRevealTarget switches, refreshes and shows",take()==="refresh, show t1"&&context.state.tab==="profiles")
const callers=["components/notifications.js","components/live-target-badge.js","components/action-chains.js","components/command-form.js","components/palette.js","pages/dashboard.js"].map((name)=>read("UI","js",...name.split("/"))).join("\n")
const used=[...new Set([...callers.matchAll(/\b(tgt[A-Z]\w*)\(/g)].map((match)=>match[1]))]
const provided=["targets.js","targets_loot.js","targets_import.js","targets_data.js"].map((name)=>read("UI","js","pages",name)).join("\n")
const missing=used.filter((name)=>!new RegExp("function "+name+"\\(").test(provided))
check("every tgt function other pages call still exists",!missing.length,missing.join())
check("old Targets globals stay",["tgtSwitchTab","tgtRefreshAll","tgtRefreshTargets","tgtShowTarget","tgtShowTargetNamed","tgtRevealTarget","tgtOpenTargetForm","tgtShowKey","tgtRefreshKeys","tgtKeysChanged"].every((name)=>src.includes("function "+name+"(")))
check("workspaces use the new bridge aliases",["targets.list_workspaces","targets.switch_workspace","targets.create_workspace","targets.delete_workspace"].every((name)=>src.includes('"'+name+'"'))&&!/targets\.(list|switch|create|delete)_profile"/.test(src))
check("no old target form left",!/tgtFormSave|tgtFormFieldHtml|targets\.upsert_target|tgtPopover"\)\.|tgtFieldFind/.test(src))
const notice=T.tgtUpgradeNoticeHtml({show:true,active_has_backup:true,workspaces:[{id:"default",name:"Default"},{id:"w2",name:"<Client>"}]})
check("upgrade notice explains profiles, elements, data, workspaces and restore",["profile on the Profiles tab","Set Elements is now the Elements tab","views inside each profile","Workspace data","called workspaces","Restore targets from before 3.0.0"].every((text)=>notice.includes(text)))
check("upgrade notice names the upgraded workspaces escaped",notice.includes("2 workspaces (Default, &lt;Client&gt;)"))
check("upgrade notice offers the restore only when this workspace has a copy",notice.includes('data-upgrade="restore"')&&!T.tgtUpgradeNoticeHtml({show:true,active_has_backup:false,workspaces:[]}).includes('data-upgrade="restore"')&&notice.includes('data-upgrade="dismiss"'))
check("upgrade notice is shown after the first load and dismissed through the bridge",src.includes("tgtRefreshAll()).then(()=>{tgtShowUpgradeNotice()})")&&src.includes('bridgeCall("profiles.upgrade_notice")')&&src.includes('bridgeCall("profiles.dismiss_upgrade_notice")'))
check("no dash characters in the notice",!/[\u2013\u2014]/.test(notice))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
