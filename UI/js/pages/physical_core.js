const PhysicalCore=(()=>{
const ICON_ATTRIBUTES='viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
const ICONS={
map:"M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2Z M9 4v14 M15 6v14",
cursor:"M4 3l16 8-7 2-3 7Z",
control:"M12 2v20 M2 12h20 M9 5l3-3 3 3 M9 19l3 3 3-3 M5 9l-3 3 3 3 M19 9l3 3-3 3",
plan:"M3 3h18v18H3Z M3 10h8 M11 3v11 M11 18v3 M15 10h6",
model:"M12 2l9 5v10l-9 5-9-5V7Z M12 12l9-5 M12 12v10 M12 12L3 7",
walk:"M13 4a1.5 1.5 0 1 0 0 .01 M9 21l2-6-2-3 1-5 3 1 2 3h3 M10 7l-4 2v3 M13 14l2 3v4",
project:"M2 6h8l2 3h10v11H2Z",
floors:"M12 2l9 5-9 5-9-5Z M3 12l9 5 9-5 M3 17l9 5 9-5",
palette:"M3 3h7v7H3Z M14 6.5a3.5 3.5 0 1 0 7 0 3.5 3.5 0 0 0-7 0Z M7 14l4 7H3Z M14 14h7v7h-7Z",
fit:"M3 9V3h6 M15 3h6v6 M3 15v6h6 M15 21h6v-6",
rotate:"M20 11a8 8 0 1 0-2.3 5.7 M20 4v7h-7",
home:"M4 12a8 8 0 1 0 2.3-5.7 M4 5v6h6",
room:"M3 3h18v18H3Z M3 9h6 M13 9h8 M9 9v5 M9 18v3",
wall:"M3 5h18v14H3Z M3 12h18 M9 5v7 M15 12v7",
door:"M4 21h16 M6 21V3h12v18 M14 12h.01",
window:"M4 4h16v16H4Z M12 4v16 M4 12h16",
zone:"M4 4h4 M12 4h4 M20 4v4 M20 12v4 M20 20h-4 M12 20H8 M4 20v-4 M4 12V8",
label:"M4 7V4h16v3 M12 4v16 M9 20h6",
measure:"M2 16 16 2l6 6L8 22Z M7 13l2 2 M10 10l2 2 M13 7l2 2",
snap:"M4 4v8a8 8 0 0 0 16 0V4h-5v8a3 3 0 0 1-6 0V4Z M4 8h5 M15 8h5",
pin:"M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
person:"M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z M4 21a8 8 0 0 1 16 0",
note:"M5 3h14v12l-6 6H5Z M13 21v-6h6",
computer:"M3 4h18v12H3Z M8 20h8 M12 16v4",
laptop:"M5 5h14v10H5Z M2 19h20 M5 15l-3 4 M19 15l3 4",
server:"M3 4h18v7H3Z M3 13h18v7H3Z M7 7.5h.01 M7 16.5h.01",
rack:"M6 2h12v20H6Z M9 6h6 M9 10h6 M9 14h6 M9 18h6",
router:"M3 14h18v6H3Z M7 17h.01 M11 17h.01 M12 14V9 M8.5 6.5a5 5 0 0 1 7 0 M6 4a8.5 8.5 0 0 1 12 0",
switch:"M2 8h20v8H2Z M6 12h.01 M10 12h.01 M14 12h.01 M18 12h.01",
firewall:"M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5Z M5 10h14 M12 10V4 M9 10v6 M15 10v5",
"access-point":"M12 20h.01 M8.5 16.5a5 5 0 0 1 7 0 M5 13a10 10 0 0 1 14 0 M2 9.5a14.5 14.5 0 0 1 20 0",
printer:"M6 9V3h12v6 M6 18H3v-8h18v8h-3 M6 14h12v7H6Z",
phone:"M7 2h10v20H7Z M11 18h2",
iot:"M9 9h6v6H9Z M5 5h14v14H5Z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3",
"badge-reader":"M6 2h12v20H6Z M9 6h6v4H9Z M10 14h.01 M14 14h.01 M10 17h.01 M14 17h.01",
"door-controller":"M3 21V3h9v18Z M9 12h.01 M15 14h6v6h-6Z M16.5 14v-2a1.5 1.5 0 0 1 3 0v2",
nvr:"M2 6h20v9H2Z M6 10.5a1.5 1.5 0 1 0 0 .01 M12 9h6 M12 12h6 M7 19h10 M12 15v4",
camera:"M3 7l11-3 2 6-11 3Z M16 7l4 1-1 4-3-1 M7 12.5V19H3 M3 16v6",
desk:"M3 6h18v4H3Z M5 10v9 M19 10v9 M13 10h6v5h-6Z",
"meeting-table":"M6 8h12a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2Z M8 4v1 M12 4v1 M16 4v1 M8 19v1 M12 19v1 M16 19v1",
sofa:"M5 11V7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v4 M3 11h4v4h10v-4h4v7H3Z M6 18v2 M18 18v2",
chair:"M7 3h10v9H7Z M5 12h14v3H5Z M7 15v6 M17 15v6",
cabinet:"M5 3h14v18H5Z M12 3v18 M9.5 11v2 M14.5 11v2",
plant:"M12 14c-5 0-7-3-7-7 4 0 7 2 7 7Z M12 14c0-5 2-8 7-9 0 5-2 9-7 9Z M8 14h8l-1 7H9Z",
kitchen:"M5 8h11v6a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5Z M16 10h2a2 2 0 0 1 0 5h-2 M8 2v3 M12 2v3",
"emergency-exit":"M13 4a1.5 1.5 0 1 0 0 .01 M7 21l3-5 M10 16l-1-5 4-2 3 4h3 M9 11l-4 2 M13 14l1 4 3 3",
stairs:"M3 20h5v-5h5v-5h5V5h3",
elevator:"M4 3h16v18H4Z M12 3v18 M8 8l-1.5 2.5h3Z M16 10.5 14.5 8h3Z",
device:"M4 5h16v11H4Z M2 20h20 M9 16v4 M15 16v4",
furniture:"M3 9h18v4H3Z M5 13v7 M19 13v7 M8 9V5h8v4",
entry:"M13 4h6v16h-6 M3 12h11 M10 8l4 4-4 4",
outline:"M4 4h16v8h-8v8H4Z",
item:"M12 2l9 5v10l-9 5-9-5V7Z M12 12l9-5 M12 12v10 M12 12L3 7",
point:"M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11Z M12 7v6 M9 10h6",
fixed:"M3 7l11-3 2 6-11 3Z M16 7l4 1-1 4-3-1 M7 12.5V19H3 M3 16v6",
dome:"M4 9h16 M5 9a7 7 0 0 0 14 0 M12 13a1.5 1.5 0 1 0 0 .01 M9 5h6v4H9Z",
ptz:"M12 3v4 M7 7h10l2 8H5Z M12 12a1.5 1.5 0 1 0 0 .01 M8 19a6 6 0 0 0 8 0",
doorbell:"M7 2h10v20H7Z M12 7a2 2 0 1 0 0 .01 M12 15a1.5 1.5 0 1 0 0 .01",
"double-door":"M3 21h18 M5 21V3h14v18 M12 3v18 M10 12h.01 M14 12h.01",
"secure-door":"M4 21h16 M6 21V3h12v18 M10 13h4v4h-4Z M10.8 13v-1.5a1.2 1.2 0 0 1 2.4 0V13",
gate:"M3 21V7 M21 21V7 M3 10h18 M3 18h18 M7.5 10v8 M12 10v8 M16.5 10v8",
turnstile:"M12 21V11 M12 11l8-4 M12 11l-8-4 M12 11V3 M8 21h8",
finding:"M5 21V4h11l-2 4 2 4H5",
missing:"M12 3l9 16H3Z M12 10v4 M12 17h.01"
}
const ICON_NAMES=Object.keys(ICONS)
const COLORS=["accent","blue","green","amber","red","violet","teal","grey"]
const KIND_ICONS={room:"room",wall:"wall",door:"door",window:"window",zone:"zone",label:"label",measure:"measure",note:"note",pin:"pin",device:"device",camera:"camera",furniture:"furniture",entry:"entry"}
const KIND_COLORS={room:"accent",zone:"amber",pin:"accent",note:"amber",device:"teal",camera:"violet",furniture:"grey",entry:"green",label:"grey"}
const ZONE_COLORS={public:"green",staff:"blue",restricted:"amber",secure:"red"}
const KIND_ORDER=["zone","room","measure","wall","window","door","furniture","entry","label","note","device","camera","pin"]
const LINE_KINDS=["wall","door","window","measure"]
const AREA_KINDS=["room","zone"]
const BOX_KINDS=["furniture","device","entry"]
const POINT_KINDS=["pin","camera","label","note"]
const LIMITS={floors:100,items:2500,sizeMin:3,sizeMax:200,heightMin:2,heightMax:20}
const OUTLINE_MAX=64
const DOOR_SWINGS=["start_right","start_left","end_right","end_left","sliding","none"]
const DOOR_SWING_LABELS={start_right:"Hinge at the first end, opens to the right",start_left:"Hinge at the first end, opens to the left",end_right:"Hinge at the second end, opens to the right",end_left:"Hinge at the second end, opens to the left",sliding:"Sliding door",none:"Open passage without a door leaf"}
const DOOR_HEIGHT=2.1
const SILL_HEIGHT=0.9
const WALL_THICKNESS=0.16
const EYE_HEIGHT=1.65
const WALK_RADIUS=0.3
function field(key,label,expected,personal){return {key,label,expected:expected!==false,personal:!!personal}}
function typed(type,label,w,h,fields){return {type,label,icon:"phys-"+type.replace(/_/g,"-"),default:{w,h},fields:fields||null}}
const FALLBACK_KINDS={categories:[{id:"structure",label:"Structure"},{id:"annotation",label:"Annotations"},{id:"people",label:"People and points"},{id:"devices",label:"Devices"},{id:"cameras",label:"Cameras"},{id:"furniture",label:"Furniture"},{id:"entries",label:"Entries and exits"}],kinds:[
{kind:"room",label:"Room",icon:"phys-room",category:"structure",shape:"box",default:{w:5,h:4},fields:[field("purpose","Purpose",false),field("access","Access level",false)],types:[]},
{kind:"wall",label:"Wall",icon:"phys-wall",category:"structure",shape:"line",default:{w:0.2,h:0},fields:[],types:[]},
{kind:"door",label:"Door",icon:"phys-door",category:"structure",shape:"line",default:{w:0.9,h:0},fields:[field("lock_type","Lock type",false),field("access_control","Access control",false)],types:[]},
{kind:"window",label:"Window",icon:"phys-window",category:"structure",shape:"line",default:{w:1.2,h:0},fields:[],types:[]},
{kind:"zone",label:"Zone",icon:"phys-zone",category:"structure",shape:"box",default:{w:6,h:5},fields:[field("level","Security level",false),field("rule","Rule",false)],types:[typed("public","Public",6,5),typed("staff","Staff only",6,5),typed("restricted","Restricted",6,5),typed("secure","Secure",6,5)]},
{kind:"label",label:"Label",icon:"phys-label",category:"annotation",shape:"point",default:{w:0,h:0},fields:[],types:[]},
{kind:"measure",label:"Measure",icon:"phys-measure",category:"annotation",shape:"line",default:{w:0,h:0},fields:[],types:[]},
{kind:"note",label:"Note",icon:"phys-note",category:"annotation",shape:"point",default:{w:0,h:0},fields:[],types:[]},
{kind:"pin",label:"Pin",icon:"phys-pin",category:"people",shape:"point",default:{w:0,h:0},fields:[field("name","Name",true,true),field("role","Role"),field("email","Work email",true,true),field("phone","Work phone",true,true),field("desk","Desk"),field("description","Description"),field("access","Access",false)],types:[typed("person","Person",0,0,["name","role","email","phone","desk"]),typed("point","Point of interest",0,0,["description","access"])]},
{kind:"device",label:"Device",icon:"phys-device",category:"devices",shape:"box",default:{w:0.6,h:0.5},fields:[field("hostname","Hostname"),field("ip","IP address"),field("mac","MAC address"),field("os","Operating system"),field("owner","Owner",true,true),field("model","Model"),field("last_seen","Last seen"),field("open_ports","Open ports")],types:[typed("computer","Computer",0.6,0.5),typed("laptop","Laptop",0.4,0.3),typed("server","Server",0.6,1),typed("rack","Rack",0.8,1.2),typed("router","Router",0.4,0.3),typed("switch","Switch",0.5,0.3),typed("firewall","Firewall",0.5,0.3),typed("access_point","Access point",0.3,0.3),typed("printer","Printer",0.7,0.6),typed("phone","Phone",0.3,0.3),typed("iot","IoT device",0.3,0.3),typed("badge_reader","Badge reader",0.2,0.2),typed("door_controller","Door controller",0.3,0.2),typed("nvr","Video recorder",0.5,0.4)]},
{kind:"camera",label:"Camera",icon:"phys-camera",category:"cameras",shape:"point",default:{w:0,h:0},fields:[field("model","Model"),field("direction","Direction"),field("coverage","Coverage"),field("recording","Recording"),field("network","Network")],types:[typed("fixed","Fixed camera",0,0),typed("dome","Dome camera",0,0),typed("ptz","PTZ camera",0,0),typed("doorbell","Door camera",0,0)]},
{kind:"furniture",label:"Furniture",icon:"phys-furniture",category:"furniture",shape:"box",default:{w:1.4,h:0.7},fields:[field("owner","Used by",false,true),field("label","Label",false)],types:[typed("desk","Desk",1.4,0.7),typed("meeting_table","Meeting table",2.4,1.2),typed("sofa","Rest area",2,0.9),typed("chair","Chair",0.5,0.5),typed("cabinet","Cabinet",1,0.5),typed("plant","Plant",0.5,0.5),typed("kitchen","Kitchen",2,0.7)]},
{kind:"entry",label:"Entry",icon:"phys-entry",category:"entries",shape:"box",default:{w:1,h:0.3},fields:[field("access_control","Access control"),field("lock_type","Lock type",false),field("leads_to","Leads to",false)],types:[typed("door","Door",1,0.3),typed("double_door","Double door",1.8,0.3),typed("secure_door","Secure door",1,0.3),typed("emergency_exit","Emergency exit",1,0.3),typed("turnstile","Turnstile",1,0.6),typed("gate","Gate",3,0.3),typed("stairs","Stairs",1.2,3),typed("elevator","Elevator",1.6,1.6)]}
]}
const SHAPES={desk:[0,0.76],meeting_table:[0,0.76],sofa:[0,0.8],chair:[0,0.9],cabinet:[0,1.9],plant:[0,1.3],kitchen:[0,0.92],computer:[0.76,1.2],laptop:[0.76,1],server:[0,1.1],rack:[0,2],router:[0.76,0.86],switch:[0.76,0.84],firewall:[0.76,0.88],access_point:[2.5,2.6],printer:[0,1],phone:[0.76,0.9],iot:[1.2,1.35],badge_reader:[1.1,1.35],door_controller:[1.2,1.5],nvr:[0.76,0.9],emergency_exit:[0,2.1],door:[0,2.1],double_door:[0,2.1],secure_door:[0,2.1],gate:[0,1.6],stairs:[0,1.4],elevator:[0,2.3],turnstile:[0,1.1]}
function clamp(value,low,high){return Math.min(high,Math.max(low,value))}
function round2(value){return Math.round(Number(value)*100)/100}
function finite(value,fallback){const number=Number(value);return isFinite(number)?number:fallback}
function slug(text){return String(text===undefined||text===null?"":text).trim().toLowerCase().replace(/[^a-z0-9]+/g,"_").replace(/^_+|_+$/g,"")}
function escapeXml(text){return String(text===undefined||text===null?"":text).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function clone(value){return JSON.parse(JSON.stringify(value))}
function iconName(name){const clean=String(name||"").replace(/^icon-/,"").replace(/^phys(ical)?-/,"").replace(/_/g,"-");return Object.prototype.hasOwnProperty.call(ICONS,clean)?clean:""}
function iconFor(kind,typeIcon,kindIcon){return iconName(typeIcon)||iconName(kindIcon)||KIND_ICONS[kind]||"item"}
function symbolId(prefix,name){return String(prefix||"phm")+"-icon-"+name}
function iconClass(name){return "phys-"+(iconName(name)||"item")}
function symbolsMarkup(prefix){return ICON_NAMES.map((name)=>'<symbol id="'+symbolId(prefix,name)+'" '+ICON_ATTRIBUTES+'><path d="'+ICONS[name]+'"/></symbol>').join("")}
function iconFile(name){return '<svg xmlns="http://www.w3.org/2000/svg" '+ICON_ATTRIBUTES+'><path d="'+ICONS[name]+'"/></svg>\n'}
function itemData(item){return item&&item.data&&typeof item.data==="object"?item.data:{}}
function itemFields(item){const fields=itemData(item).fields;return fields&&typeof fields==="object"?fields:{}}
function itemProps(item){const props=itemData(item).props;return props&&typeof props==="object"?props:{}}
function itemType(item){return slug(itemData(item).type||"")}
function fieldValue(item,key){
if(key==="name")return String(itemData(item).name||itemFields(item).name||"")
const value=itemFields(item)[key]
return value===undefined||value===null?"":String(value)
}
function colorName(item){
const chosen=String(itemData(item).color||"")
if(COLORS.indexOf(chosen)>=0)return chosen
if(item&&item.kind==="zone")return ZONE_COLORS[itemType(item)]||KIND_COLORS.zone
if(item&&item.kind==="pin"&&itemType(item)==="point")return "teal"
return KIND_COLORS[item&&item.kind]||"accent"
}
function fieldSpec(entry){
if(entry&&typeof entry==="object"){const label=String(entry.label||entry.name||entry.key||"");return {key:slug(entry.key||entry.id||label),label:label||String(entry.key||""),expected:entry.expected!==false,personal:!!entry.personal,value_kind:String(entry.value_kind||"text")}}
return {key:slug(entry),label:String(entry),expected:true,personal:false,value_kind:"text"}
}
function sizeOf(entry){
const size=entry&&(entry.default||entry.default_size||entry.size)
if(Array.isArray(size))return [finite(size[0],0),finite(size[1],0)]
if(size&&typeof size==="object")return [finite(size.w,0),finite(size.h,0)]
return [finite(entry&&entry.w,0),finite(entry&&entry.h,0)]
}
function normalizeKinds(response){
const source=response&&Array.isArray(response.kinds)&&response.kinds.length?response:Array.isArray(response)&&response.length?{kinds:response}:FALLBACK_KINDS
const categories=new Map((Array.isArray(source.categories)?source.categories:FALLBACK_KINDS.categories).map((entry)=>[String(entry.id),String(entry.label||entry.id)]))
const list=[]
source.kinds.forEach((entry)=>{
if(!entry||typeof entry!=="object")return
const kind=slug(entry.kind||entry.id)
if(!kind)return
const fields=(Array.isArray(entry.fields)?entry.fields:[]).map(fieldSpec).filter((spec)=>spec.key)
const shape=["box","line","point"].indexOf(entry.shape)>=0?entry.shape:LINE_KINDS.indexOf(kind)>=0?"line":POINT_KINDS.indexOf(kind)>=0?"point":"box"
const category=categories.get(String(entry.category))||String(entry.category||kind)
const base=sizeOf(entry)
const types=Array.isArray(entry.types)&&entry.types.length?entry.types:[null]
types.forEach((chosen)=>{
const type=chosen?slug(typeof chosen==="string"?chosen:chosen.type):""
const keys=chosen&&Array.isArray(chosen.fields)&&chosen.fields.length?chosen.fields.map((key)=>slug(typeof key==="object"&&key?key.key:key)):null
const size=chosen&&typeof chosen==="object"&&(chosen.default||chosen.size)?sizeOf(chosen):base
list.push({kind,type,label:String(chosen&&chosen.label||entry.label||type||kind).slice(0,60),kindLabel:String(entry.label||kind),icon:iconFor(kind,chosen&&chosen.icon,entry.icon),category,shape,w:clamp(size[0],0,50),h:clamp(size[1],0,50),fields:keys?fields.filter((spec)=>keys.indexOf(spec.key)>=0):fields})
})
})
return list
}
function paletteTiles(kinds){return (kinds||[]).filter((entry)=>entry.shape!=="line"&&AREA_KINDS.indexOf(entry.kind)<0&&entry.kind!=="label")}
function paletteGroups(kinds,query){
const text=String(query||"").trim().toLowerCase()
const groups=[]
const byName=new Map()
paletteTiles(kinds).forEach((entry)=>{
if(text&&(entry.label+" "+entry.type+" "+entry.category+" "+entry.kindLabel).toLowerCase().indexOf(text)<0)return
if(!byName.has(entry.category)){const group={name:entry.category,tiles:[]};byName.set(entry.category,group);groups.push(group)}
byName.get(entry.category).tiles.push(entry)
})
return groups
}
function kindSpec(kinds,item){
const type=itemType(item)
const list=kinds||[]
return list.find((entry)=>entry.kind===item.kind&&entry.type===type)||list.find((entry)=>entry.kind===item.kind)||null
}
function kindTypes(kinds,kind){return (kinds||[]).filter((entry)=>entry.kind===kind&&entry.type)}
function newUid(random){
const source=typeof random==="function"?random:Math.random
let text=""
for(let index=0;index<16;index++)text+=Math.floor(source()*16).toString(16)
return "pi_"+text
}
function snapValue(value,step){return step>0?round2(Math.round(value/step)*step):round2(value)}
function snapPoint(point,options){
const settings=options||{}
if(settings.enabled===false)return {x:round2(point.x),y:round2(point.y),snapped:""}
const tolerance=finite(settings.tolerance,0.35)
let best=null
;(settings.ends||[]).forEach((end)=>{const distance=Math.hypot(end.x-point.x,end.y-point.y);if(distance<=tolerance&&(!best||distance<best.distance))best={x:end.x,y:end.y,distance}})
if(best)return {x:round2(best.x),y:round2(best.y),snapped:"end"}
const step=finite(settings.grid,0.5)
return {x:snapValue(point.x,step),y:snapValue(point.y,step),snapped:"grid"}
}
function constrainAxis(start,point){return Math.abs(point.x-start.x)>=Math.abs(point.y-start.y)?{x:point.x,y:start.y}:{x:start.x,y:point.y}}
function clampToFloor(point,floor){return {x:clamp(point.x,0,finite(floor&&floor.width_m,30)),y:clamp(point.y,0,finite(floor&&floor.depth_m,18))}}
function segmentLength(item){return Math.hypot(finite(item.u,0)-finite(item.x,0),finite(item.v,0)-finite(item.y,0))}
function lengthText(meters){return (Math.round(meters*100)/100).toFixed(2)+" m"}
function distanceToSegment(point,x1,y1,x2,y2){
const dx=x2-x1,dy=y2-y1,lengthSquared=dx*dx+dy*dy
const t=lengthSquared>0?clamp(((point.x-x1)*dx+(point.y-y1)*dy)/lengthSquared,0,1):0
const px=x1+dx*t,py=y1+dy*t
return {distance:Math.hypot(point.x-px,point.y-py),t,x:px,y:py}
}
function outlinePoints(value){
if(!Array.isArray(value))return []
const points=[]
for(let index=0;index<value.length;index++){
const entry=value[index],x=Number(Array.isArray(entry)?entry[0]:entry&&entry.x),y=Number(Array.isArray(entry)?entry[1]:entry&&entry.y)
if(!isFinite(x)||!isFinite(y))return []
points.push({x,y})
}
return points.length>=3?points:[]
}
function floorHasOutline(floor){return outlinePoints(floor&&floor.outline).length>=3}
function floorOutline(floor){
const given=outlinePoints(floor&&floor.outline)
if(given.length)return given
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
return [{x:0,y:0},{x:width,y:0},{x:width,y:depth},{x:0,y:depth}]
}
function outlineArea(points){
let sum=0
for(let index=0;index<points.length;index++){const here=points[index],next=points[(index+1)%points.length];sum+=here.x*next.y-next.x*here.y}
return sum/2
}
function outlineOriented(points){return outlineArea(points)<0?points.slice().reverse():points.slice()}
function outlineEdges(points){return points.map((here,index)=>{const next=points[(index+1)%points.length];return {x1:here.x,y1:here.y,x2:next.x,y2:next.y,index}})}
function pointInPolygon(point,points){
let inside=false
for(let index=0,last=points.length-1;index<points.length;last=index++){
const here=points[index],before=points[last]
if((here.y>point.y)!==(before.y>point.y)&&point.x<(before.x-here.x)*(point.y-here.y)/(before.y-here.y)+here.x)inside=!inside
}
return inside
}
function inFloorShape(point,floor,margin){
const edge=finite(margin,0.01),width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
if(point.x<-edge||point.y<-edge||point.x>width+edge||point.y>depth+edge)return false
if(!floorHasOutline(floor))return true
const points=floorOutline(floor)
return pointInPolygon(point,points)||outlineEdges(points).some((side)=>distanceToSegment(point,side.x1,side.y1,side.x2,side.y2).distance<=edge)
}
function turnOf(first,second,third){const value=(second.x-first.x)*(third.y-first.y)-(second.y-first.y)*(third.x-first.x);return Math.abs(value)<1e-9?0:value>0?1:-1}
function liesBetween(first,second,point){return point.x>=Math.min(first.x,second.x)-1e-9&&point.x<=Math.max(first.x,second.x)+1e-9&&point.y>=Math.min(first.y,second.y)-1e-9&&point.y<=Math.max(first.y,second.y)+1e-9}
function segmentsTouch(first,second,third,fourth){
const one=turnOf(first,second,third),two=turnOf(first,second,fourth),three=turnOf(third,fourth,first),four=turnOf(third,fourth,second)
if(one!==two&&three!==four)return true
return (one===0&&liesBetween(first,second,third))||(two===0&&liesBetween(first,second,fourth))||(three===0&&liesBetween(third,fourth,first))||(four===0&&liesBetween(third,fourth,second))
}
function outlineCrosses(points){
const count=points.length
for(let first=0;first<count;first++)for(let second=first+1;second<count;second++){
if(second===first+1||(first===0&&second===count-1))continue
if(segmentsTouch(points[first],points[(first+1)%count],points[second],points[(second+1)%count]))return true
}
return false
}
function outlineProblem(points,floor){
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
if(!Array.isArray(points)||points.length<3)return "The floor shape needs at least 3 corners."
if(points.length>OUTLINE_MAX)return "Keep the floor shape to "+OUTLINE_MAX+" corners."
if(points.some((point)=>point.x<-0.001||point.y<-0.001||point.x>width+0.001||point.y>depth+0.001))return "The floor shape must stay inside the width and depth of the floor."
if(points.some((point,index)=>{const next=points[(index+1)%points.length];return Math.hypot(next.x-point.x,next.y-point.y)<0.005}))return "Two corners of the floor shape are in the same place."
if(points.length>3&&outlineCrosses(points))return "The floor shape must not cross itself."
if(Math.abs(outlineArea(points))<1)return "The floor shape is too small."
return ""
}
function outlineData(points){return (points||[]).map((point)=>[round2(point.x),round2(point.y)])}
function outlineNearestEdge(points,point){
let best=null
outlineEdges(points).forEach((side)=>{const near=distanceToSegment(point,side.x1,side.y1,side.x2,side.y2);if(!best||near.distance<best.distance)best={index:side.index,distance:near.distance,x:near.x,y:near.y}})
return best
}
function outlineInsert(points,index,point){const next=points.slice();next.splice(index+1,0,{x:round2(point.x),y:round2(point.y)});return next}
function outlineMove(points,index,point){return points.map((existing,position)=>position===index?{x:round2(point.x),y:round2(point.y)}:existing)}
function outlineRemove(points,index){return points.length>3?points.filter((_point,position)=>position!==index):points.slice()}
function constrainAngle(start,point){
const dx=point.x-start.x,dy=point.y-start.y
if(Math.hypot(dx,dy)<1e-6)return {x:start.x,y:start.y}
const step=((Math.round(Math.atan2(dy,dx)/(Math.PI/4))%8)+8)%8
if(step===0||step===4)return {x:point.x,y:start.y}
if(step===2||step===6)return {x:start.x,y:point.y}
const reach=(Math.abs(dx)+Math.abs(dy))/2
return {x:round2(start.x+(dx<0?-reach:reach)),y:round2(start.y+(dy<0?-reach:reach))}
}
function triangulate(points){
const turned=outlineOriented(points)
const ring=turned.filter((point,index)=>turnOf(turned[(index+turned.length-1)%turned.length],point,turned[(index+1)%turned.length])!==0)
const order=ring.map((_point,index)=>index),triangles=[]
const covers=(point,first,second,third)=>turnOf(first,second,point)>=0&&turnOf(second,third,point)>=0&&turnOf(third,first,point)>=0
let guard=ring.length*ring.length+8
while(order.length>3&&guard-->0){
let cut=false
for(let index=0;index<order.length&&!cut;index++){
const first=ring[order[(index+order.length-1)%order.length]],second=ring[order[index]],third=ring[order[(index+1)%order.length]]
if(turnOf(first,second,third)<=0)continue
if(order.some((other)=>{const point=ring[other];return point!==first&&point!==second&&point!==third&&covers(point,first,second,third)}))continue
triangles.push([first,second,third])
order.splice(index,1)
cut=true
}
if(!cut)break
}
if(order.length===3)triangles.push([ring[order[0]],ring[order[1]],ring[order[2]]])
return triangles
}
function rotatePoint(x,y,centerX,centerY,degrees){
const angle=degrees*Math.PI/180,cos=Math.cos(angle),sin=Math.sin(angle),dx=x-centerX,dy=y-centerY
return {x:centerX+dx*cos-dy*sin,y:centerY+dx*sin+dy*cos}
}
function boxCorners(item){
const w=finite(item.w,0),h=finite(item.h,0),x=finite(item.x,0),y=finite(item.y,0),centerX=x+w/2,centerY=y+h/2,rotation=finite(item.rotation,0)
return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]].map((corner)=>rotatePoint(corner[0],corner[1],centerX,centerY,rotation))
}
function itemCenter(item){
if(LINE_KINDS.indexOf(item.kind)>=0)return {x:(finite(item.x,0)+finite(item.u,0))/2,y:(finite(item.y,0)+finite(item.v,0))/2}
if(POINT_KINDS.indexOf(item.kind)>=0)return {x:finite(item.x,0),y:finite(item.y,0)}
return {x:finite(item.x,0)+finite(item.w,0)/2,y:finite(item.y,0)+finite(item.h,0)/2}
}
function itemBounds(item){
if(LINE_KINDS.indexOf(item.kind)>=0)return {x1:Math.min(item.x,item.u),y1:Math.min(item.y,item.v),x2:Math.max(item.x,item.u),y2:Math.max(item.y,item.v)}
if(POINT_KINDS.indexOf(item.kind)>=0)return {x1:item.x,y1:item.y,x2:item.x,y2:item.y}
const corners=boxCorners(item)
return {x1:Math.min.apply(null,corners.map((corner)=>corner.x)),y1:Math.min.apply(null,corners.map((corner)=>corner.y)),x2:Math.max.apply(null,corners.map((corner)=>corner.x)),y2:Math.max.apply(null,corners.map((corner)=>corner.y))}
}
function pointInBox(point,item){
const center=itemCenter(item),local=rotatePoint(point.x,point.y,center.x,center.y,-finite(item.rotation,0))
return local.x>=item.x&&local.x<=item.x+item.w&&local.y>=item.y&&local.y<=item.y+item.h
}
function hitItem(item,point,tolerance){
const reach=finite(tolerance,0.3)
if(LINE_KINDS.indexOf(item.kind)>=0)return distanceToSegment(point,item.x,item.y,item.u,item.v).distance<=reach
if(POINT_KINDS.indexOf(item.kind)>=0)return Math.hypot(point.x-item.x,point.y-item.y)<=reach*1.6
if(AREA_KINDS.indexOf(item.kind)>=0)return pointInBox(point,item)
const padded={kind:item.kind,x:item.x-reach/3,y:item.y-reach/3,w:item.w+reach/1.5,h:item.h+reach/1.5,rotation:item.rotation}
return pointInBox(point,padded)
}
function layerOf(item){const position=KIND_ORDER.indexOf(item.kind);return position<0?KIND_ORDER.length:position}
function sortForPaint(items){return (items||[]).map((item,index)=>({item,index})).sort((first,second)=>layerOf(first.item)-layerOf(second.item)||finite(first.item.z,0)-finite(second.item.z,0)||first.index-second.index).map((entry)=>entry.item)}
function hitTest(items,point,tolerance){
const painted=sortForPaint(items)
for(let index=painted.length-1;index>=0;index--)if(hitItem(painted[index],point,tolerance))return painted[index]
return null
}
function boxSelect(items,first,second){
const x1=Math.min(first.x,second.x),y1=Math.min(first.y,second.y),x2=Math.max(first.x,second.x),y2=Math.max(first.y,second.y)
return (items||[]).filter((item)=>{const bounds=itemBounds(item);return bounds.x1>=x1&&bounds.x2<=x2&&bounds.y1>=y1&&bounds.y2<=y2}).map((item)=>item.uid)
}
function moveItem(item,dx,dy){
const moved=clone(item)
moved.x=round2(finite(item.x,0)+dx)
moved.y=round2(finite(item.y,0)+dy)
if(LINE_KINDS.indexOf(item.kind)>=0){moved.u=round2(finite(item.u,0)+dx);moved.v=round2(finite(item.v,0)+dy)}
return moved
}
function resizeBox(item,handle,point,minimum){
const least=finite(minimum,0.2)
const center=itemCenter(item),local=rotatePoint(point.x,point.y,center.x,center.y,-finite(item.rotation,0))
let x1=item.x,y1=item.y,x2=item.x+item.w,y2=item.y+item.h
if(handle.indexOf("w")>=0)x1=Math.min(local.x,x2-least)
if(handle.indexOf("e")>=0)x2=Math.max(local.x,x1+least)
if(handle.indexOf("n")>=0)y1=Math.min(local.y,y2-least)
if(handle.indexOf("s")>=0)y2=Math.max(local.y,y1+least)
const next=clone(item)
const rotation=finite(item.rotation,0)
if(rotation){
const newCenter=rotatePoint((x1+x2)/2,(y1+y2)/2,center.x,center.y,rotation)
next.w=round2(x2-x1);next.h=round2(y2-y1);next.x=round2(newCenter.x-next.w/2);next.y=round2(newCenter.y-next.h/2)
return next
}
next.x=round2(x1);next.y=round2(y1);next.w=round2(x2-x1);next.h=round2(y2-y1)
return next
}
function rotationTo(item,point,step){
const center=itemCenter(item)
let degrees=Math.atan2(point.y-center.y,point.x-center.x)*180/Math.PI+(POINT_KINDS.indexOf(item.kind)>=0?0:90)
if(step>0)degrees=Math.round(degrees/step)*step
return ((Math.round(degrees)%360)+360)%360
}
function handlePoints(item){
if(LINE_KINDS.indexOf(item.kind)>=0)return [{id:"start",x:item.x,y:item.y},{id:"end",x:item.u,y:item.v}]
if(item.kind==="camera"){const angle=finite(item.rotation,0)*Math.PI/180,reach=Math.min(2,cameraRange(item));return [{id:"rotate",x:item.x+Math.cos(angle)*reach,y:item.y+Math.sin(angle)*reach}]}
if(POINT_KINDS.indexOf(item.kind)>=0)return []
const corners=boxCorners(item),center=itemCenter(item)
const handles=["nw","ne","se","sw"].map((id,index)=>({id,x:corners[index].x,y:corners[index].y}))
if(AREA_KINDS.indexOf(item.kind)<0){const top=rotatePoint(center.x,item.y-0.7,center.x,center.y,finite(item.rotation,0));handles.push({id:"rotate",x:top.x,y:top.y})}
return handles
}
function rectFromDrag(start,end,minimum){
const least=finite(minimum,0)
const x=Math.min(start.x,end.x),y=Math.min(start.y,end.y)
return {x:round2(x),y:round2(y),w:round2(Math.max(least,Math.abs(end.x-start.x))),h:round2(Math.max(least,Math.abs(end.y-start.y)))}
}
function paletteDrop(spec,point,floor,options){
const settings=options||{}
const w=finite(spec.w,0),h=finite(spec.h,0)
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
let place={x:point.x,y:point.y}
if(settings.snap!==false){const step=finite(settings.grid,0.5)/2;place={x:snapValue(place.x,step),y:snapValue(place.y,step)}}
const data={}
if(spec.type)data.type=spec.type
if(spec.kind==="note")data.name="Note"
if(spec.kind==="camera"){data.fov=spec.type==="dome"?180:spec.type==="doorbell"?120:90;data.range=spec.type==="doorbell"?4:8}
const uid=settings.uid||newUid(settings.random)
if(spec.shape==="point"||(!w&&!h)){
const spot=clampToFloor(place,floor)
return {uid,kind:spec.kind,x:round2(spot.x),y:round2(spot.y),w:0,h:0,u:0,v:0,rotation:spec.kind==="camera"?90:0,z:0,data,source:"operator"}
}
const x=clamp(place.x-w/2,0,Math.max(0,width-w)),y=clamp(place.y-h/2,0,Math.max(0,depth-h))
return {uid,kind:spec.kind,x:round2(x),y:round2(y),w:round2(w),h:round2(h),u:0,v:0,rotation:0,z:0,data,source:"operator"}
}
function pasteItems(items,offset,random){return (items||[]).map((item)=>{const copy=moveItem(item,offset,offset);copy.uid=newUid(random);copy.source="operator";if(copy.data)delete copy.data.photo;return copy})}
function historyCreate(limit){return {undo:[],redo:[],limit:limit||200}}
function historyPush(history,forward,inverse){
if(!forward||!forward.length)return false
history.undo.push({forward:clone(forward),inverse:clone(inverse)})
if(history.undo.length>history.limit)history.undo.shift()
history.redo.length=0
return true
}
function historyUndo(history){const entry=history.undo.pop();if(!entry)return null;history.redo.push(entry);return clone(entry.inverse)}
function historyRedo(history){const entry=history.redo.pop();if(!entry)return null;history.undo.push(entry);return clone(entry.forward)}
function historyState(history){return {undo:history.undo.length,redo:history.redo.length}}
function diffOps(before,after){
const first=new Map((before||[]).map((item)=>[item.uid,item])),second=new Map((after||[]).map((item)=>[item.uid,item]))
const forward=[],inverse=[]
second.forEach((item,uid)=>{
if(!first.has(uid)){forward.push({op:"add",item:clone(item)});inverse.unshift({op:"delete",item:{uid}})}
else if(JSON.stringify(first.get(uid))!==JSON.stringify(item)){forward.push({op:"update",item:clone(item)});inverse.unshift({op:"update",item:clone(first.get(uid))})}
})
first.forEach((item,uid)=>{if(!second.has(uid)){forward.push({op:"delete",item:{uid}});inverse.unshift({op:"add",item:clone(item)})}})
return {forward,inverse}
}
function applyOps(items,ops){
let list=(items||[]).slice()
;(ops||[]).forEach((entry)=>{
const item=entry&&entry.item
if(!item||!item.uid)return
if(entry.op==="delete")list=list.filter((existing)=>existing.uid!==item.uid)
else if(entry.op==="update")list=list.map((existing)=>existing.uid===item.uid?Object.assign({},existing,clone(item)):existing)
else if(entry.op==="add"&&!list.some((existing)=>existing.uid===item.uid))list.push(clone(item))
})
return list
}
function remapOps(ops,mapping){return (ops||[]).map((entry)=>entry&&entry.item&&mapping[entry.item.uid]?{op:entry.op,item:Object.assign({},entry.item,{uid:mapping[entry.item.uid]})}:entry)}
function roomWalls(room,items,random){
const x1=room.x,y1=room.y,x2=round2(room.x+room.w),y2=round2(room.y+room.h)
const same=(wall,edge)=>(Math.hypot(wall.x-edge[0],wall.y-edge[1])<0.06&&Math.hypot(wall.u-edge[2],wall.v-edge[3])<0.06)||(Math.hypot(wall.x-edge[2],wall.y-edge[3])<0.06&&Math.hypot(wall.u-edge[0],wall.v-edge[1])<0.06)
return [[x1,y1,x2,y1],[x2,y1,x2,y2],[x2,y2,x1,y2],[x1,y2,x1,y1]].filter((edge)=>!(items||[]).some((item)=>item.kind==="wall"&&same(item,edge))).map((edge)=>({uid:newUid(random),kind:"wall",x:edge[0],y:edge[1],w:0,h:0,u:edge[2],v:edge[3],rotation:0,z:0,data:{},source:"operator"}))
}
function baseSegments(items){
const segments=[]
;(items||[]).forEach((item)=>{
if(item.kind==="wall"&&segmentLength(item)>0.01)segments.push({x1:item.x,y1:item.y,x2:item.u,y2:item.v,uid:item.uid})
})
return segments
}
function openingsOn(segment,items,tolerance){
const reach=finite(tolerance,0.35)
const dx=segment.x2-segment.x1,dy=segment.y2-segment.y1,length=Math.hypot(dx,dy)
if(length<0.01)return []
const ux=dx/length,uy=dy/length
const found=[]
;(items||[]).forEach((item)=>{
if(item.kind!=="door"&&item.kind!=="window")return
const ends=[[item.x,item.y],[item.u,item.v]].map((end)=>({along:(end[0]-segment.x1)*ux+(end[1]-segment.y1)*uy,off:Math.abs((end[0]-segment.x1)*uy-(end[1]-segment.y1)*ux)}))
if(ends[0].off>reach||ends[1].off>reach)return
const from=clamp(Math.min(ends[0].along,ends[1].along),0,length),to=clamp(Math.max(ends[0].along,ends[1].along),0,length)
if(to-from<0.1)return
found.push({from,to,kind:item.kind,uid:item.uid})
})
return found.sort((first,second)=>first.from-second.from)
}
function wallPieces(items){
const pieces=[]
baseSegments(items).forEach((segment)=>{
const dx=segment.x2-segment.x1,dy=segment.y2-segment.y1,length=Math.hypot(dx,dy),ux=dx/length,uy=dy/length
const part=(from,to,kind)=>{if(to-from>0.01)pieces.push({x1:segment.x1+ux*from,y1:segment.y1+uy*from,x2:segment.x1+ux*to,y2:segment.y1+uy*to,kind,uid:segment.uid})}
let cursor=0
openingsOn(segment,items).forEach((opening)=>{
if(opening.to<=cursor)return
const from=Math.max(opening.from,cursor)
part(cursor,from,"solid")
part(from,opening.to,opening.kind)
cursor=opening.to
})
part(cursor,length,"solid")
})
return pieces
}
function solidSegments(items){return wallPieces(items).filter((piece)=>piece.kind!=="door")}
function opaqueSegments(items){return wallPieces(items).filter((piece)=>piece.kind==="solid")}
function wallEnds(items){
const ends=[]
;(items||[]).forEach((item)=>{
if(item.kind==="wall"){ends.push({x:item.x,y:item.y},{x:item.u,y:item.v})}
else if(item.kind==="room"){ends.push({x:item.x,y:item.y},{x:item.x+item.w,y:item.y},{x:item.x+item.w,y:item.y+item.h},{x:item.x,y:item.y+item.h})}
})
return ends
}
function nearestWall(items,point,tolerance){
let best=null
baseSegments(items).forEach((segment)=>{
const near=distanceToSegment(point,segment.x1,segment.y1,segment.x2,segment.y2)
if(near.distance<=finite(tolerance,0.8)&&(!best||near.distance<best.distance))best={segment,distance:near.distance,t:near.t,x:near.x,y:near.y}
})
return best
}
function projectOnWall(segment,point){const near=distanceToSegment(point,segment.x1,segment.y1,segment.x2,segment.y2);return {x:round2(near.x),y:round2(near.y)}}
function openingAt(wall,width){
const segment=wall.segment,dx=segment.x2-segment.x1,dy=segment.y2-segment.y1,length=Math.hypot(dx,dy)
const half=Math.min(width,length)/2,along=clamp(wall.t*length,half,Math.max(half,length-half)),ux=dx/length,uy=dy/length
return {x:round2(segment.x1+ux*(along-half)),y:round2(segment.y1+uy*(along-half)),u:round2(segment.x1+ux*(along+half)),v:round2(segment.y1+uy*(along+half))}
}
function hostWall(item,items,tolerance){
const reach=finite(tolerance,0.35)
let best=null
baseSegments(items).forEach((segment)=>{
if(segment.uid===item.uid)return
const dx=segment.x2-segment.x1,dy=segment.y2-segment.y1,length=Math.hypot(dx,dy)
if(length<0.01)return
const ux=dx/length,uy=dy/length
const ends=[[item.x,item.y],[item.u,item.v]].map((end)=>({along:(end[0]-segment.x1)*ux+(end[1]-segment.y1)*uy,off:Math.abs((end[0]-segment.x1)*uy-(end[1]-segment.y1)*ux)}))
if(ends[0].off>reach||ends[1].off>reach)return
const start=clamp(ends[0].along,0,length),end=clamp(ends[1].along,0,length)
if(Math.abs(end-start)<0.1)return
const off=ends[0].off+ends[1].off
if(!best||off<best.off)best={segment,off,ux,uy,length,start,end}
})
return best
}
function doorSwing(item,items){
const chosen=String(itemData(item).swing||"")
if(chosen==="sliding"||chosen==="none")return {style:chosen,hinge:"start",side:1,name:chosen,chosen:true}
if(DOOR_SWINGS.indexOf(chosen)>=0){const parts=chosen.split("_");return {style:"swing",hinge:parts[0],side:parts[1]==="left"?-1:1,name:chosen,chosen:true}}
const wall=hostWall(item,items)
const against=!!wall&&(finite(item.u,0)-finite(item.x,0))*wall.ux+(finite(item.v,0)-finite(item.y,0))*wall.uy<0
return {style:"swing",hinge:against?"end":"start",side:against?-1:1,name:against?"end_left":"start_right",chosen:false}
}
function doorSwingFlip(item,items,what){
const now=doorSwing(item,items)
const hinge=what==="hinge"?(now.hinge==="start"?"end":"start"):now.hinge
const side=what==="side"?-now.side:now.side
return hinge+"_"+(side<0?"left":"right")
}
function doorLeaf(item,items){
const swing=doorSwing(item,items),wall=hostWall(item,items)
let start={x:finite(item.x,0),y:finite(item.y,0)},end={x:finite(item.u,0),y:finite(item.v,0)}
if(wall){start={x:wall.segment.x1+wall.ux*wall.start,y:wall.segment.y1+wall.uy*wall.start};end={x:wall.segment.x1+wall.ux*wall.end,y:wall.segment.y1+wall.uy*wall.end}}
const dx=end.x-start.x,dy=end.y-start.y,length=Math.hypot(dx,dy)
if(length<0.01)return null
const normal={x:-dy/length*swing.side,y:dx/length*swing.side}
const hinge=swing.hinge==="end"?end:start,free=swing.hinge==="end"?start:end
return {style:swing.style,name:swing.name,hinge,free,tip:{x:hinge.x+normal.x*length,y:hinge.y+normal.y*length},normal,length,hosted:!!wall,chosen:swing.chosen}
}
function rayHit(originX,originY,directionX,directionY,segment){
const sx=segment.x2-segment.x1,sy=segment.y2-segment.y1,cross=directionX*sy-directionY*sx
if(Math.abs(cross)<1e-9)return Infinity
const ox=segment.x1-originX,oy=segment.y1-originY
const along=(ox*sy-oy*sx)/cross,across=(ox*directionY-oy*directionX)/cross
return along>=0&&across>=0&&across<=1?along:Infinity
}
function rayDistance(originX,originY,angle,segments,limit){
const directionX=Math.cos(angle),directionY=Math.sin(angle)
let nearest=limit
for(let index=0;index<segments.length;index++){const hit=rayHit(originX,originY,directionX,directionY,segments[index]);if(hit<nearest)nearest=hit}
return nearest
}
function cameraFov(item){return clamp(finite(itemData(item).fov,90),10,360)}
function cameraRange(item){return clamp(finite(itemData(item).range,8),0.5,200)}
function cameraCone(item,segments,rays){
const fov=cameraFov(item)*Math.PI/180,range=cameraRange(item),direction=finite(item.rotation,0)*Math.PI/180
const count=Math.max(2,rays||Math.ceil(fov/(Math.PI/36)))
const points=[]
for(let index=0;index<=count;index++){
const angle=direction-fov/2+fov*index/count
const reach=rayDistance(item.x,item.y,angle,segments||[],range)
points.push({x:item.x+Math.cos(angle)*reach,y:item.y+Math.sin(angle)*reach})
}
return {origin:{x:item.x,y:item.y},points,full:fov>=359.5}
}
function coneCovers(item,segments,point){
const range=cameraRange(item),dx=point.x-item.x,dy=point.y-item.y,distance=Math.hypot(dx,dy)
if(distance>range)return false
if(distance<0.001)return true
const direction=finite(item.rotation,0)*Math.PI/180
let delta=Math.atan2(dy,dx)-direction
delta=Math.atan2(Math.sin(delta),Math.cos(delta))
if(Math.abs(delta)>cameraFov(item)*Math.PI/360)return false
return rayDistance(item.x,item.y,Math.atan2(dy,dx),segments||[],distance)>=distance-0.001
}
function pushOut(position,segment,radius){
const near=distanceToSegment(position,segment.x1,segment.y1,segment.x2,segment.y2)
if(near.distance>=radius)return position
if(near.distance<1e-6){const dx=segment.x2-segment.x1,dy=segment.y2-segment.y1,length=Math.hypot(dx,dy)||1;return {x:position.x-dy/length*radius,y:position.y+dx/length*radius}}
const scale=radius/near.distance
return {x:near.x+(position.x-near.x)*scale,y:near.y+(position.y-near.y)*scale}
}
function walkMove(position,delta,segments,floor,radius){
const reach=finite(radius,WALK_RADIUS)
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
const distance=Math.hypot(delta.x,delta.y)
const steps=Math.max(1,Math.ceil(distance/(reach*0.5)))
if(floorHasOutline(floor))segments=(segments||[]).concat(outlineEdges(floorOutline(floor)))
let current={x:position.x,y:position.y}
for(let step=0;step<steps;step++){
let next={x:current.x+delta.x/steps,y:current.y+delta.y/steps}
for(let pass=0;pass<3;pass++)for(let index=0;index<segments.length;index++)next=pushOut(next,segments[index],reach)
let crossed=false
for(let index=0;index<segments.length&&!crossed;index++)crossed=segmentsCross(current.x,current.y,next.x,next.y,segments[index])
if(crossed)break
current={x:clamp(next.x,reach,Math.max(reach,width-reach)),y:clamp(next.y,reach,Math.max(reach,depth-reach))}
}
return current
}
function segmentsCross(ax,ay,bx,by,segment){
const dx=bx-ax,dy=by-ay,sx=segment.x2-segment.x1,sy=segment.y2-segment.y1,cross=dx*sy-dy*sx
if(Math.abs(cross)<1e-12)return false
const ox=segment.x1-ax,oy=segment.y1-ay
const along=(ox*sy-oy*sx)/cross,across=(ox*dy-oy*dx)/cross
return along>0&&along<1&&across>0&&across<1
}
function lineOfSight(from,to,segments){for(let index=0;index<segments.length;index++)if(segmentsCross(from.x,from.y,to.x,to.y,segments[index]))return false;return true}
function zoneAt(items,point){
let best=null
;(items||[]).forEach((item)=>{
if(AREA_KINDS.indexOf(item.kind)<0||!pointInBox(point,item))return
const area=item.w*item.h,name=String(itemData(item).name||"")
if(!name)return
if(!best||(item.kind==="zone"&&best.kind!=="zone")||(item.kind===best.kind&&area<best.area))best={kind:item.kind,area,name,item}
})
return best?best.name:""
}
function floorLink(items,point,reach){
let best=null
;(items||[]).forEach((item)=>{
if(item.kind!=="entry")return
const type=itemType(item)
if(type!=="stairs"&&type!=="elevator")return
const center=itemCenter(item),distance=Math.hypot(center.x-point.x,center.y-point.y)
if(distance<=finite(reach,2.5)&&(!best||distance<best.distance))best={item,distance,type}
})
return best
}
function spawnPoint(floor,items,segments){
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18)
const candidates=[]
;(items||[]).forEach((item)=>{if(item.kind==="entry"||item.kind==="door"){const center=itemCenter(item);candidates.push({x:center.x,y:center.y})}})
candidates.push({x:width/2,y:depth/2})
for(let ring=1;ring<=6;ring++)for(let step=0;step<8;step++)candidates.push({x:width/2+Math.cos(step*Math.PI/4)*ring*1.5,y:depth/2+Math.sin(step*Math.PI/4)*ring*1.5})
const shaped=floorHasOutline(floor),shape=floorOutline(floor)
if(shaped)segments=(segments||[]).concat(outlineEdges(shape))
const clear=(spot)=>spot.x>WALK_RADIUS&&spot.y>WALK_RADIUS&&spot.x<width-WALK_RADIUS&&spot.y<depth-WALK_RADIUS&&(!shaped||pointInPolygon(spot,shape))&&(segments||[]).every((segment)=>distanceToSegment(spot,segment.x1,segment.y1,segment.x2,segment.y2).distance>=WALK_RADIUS)
const inner=shaped?triangulate(shape).sort((first,second)=>Math.abs(outlineArea(second))-Math.abs(outlineArea(first))).map((corners)=>({x:(corners[0].x+corners[1].x+corners[2].x)/3,y:(corners[0].y+corners[1].y+corners[2].y)/3})):[]
const found=inner.find(clear)||candidates.slice(candidates.length-49).find(clear)||candidates.find(clear)||inner[0]||{x:width/2,y:depth/2}
return {x:round2(found.x),y:round2(found.y)}
}
const INSPECT_KINDS=["pin","device","camera","entry","furniture","note"]
function inspectTarget(items,position,yaw,options){
const settings=options||{}
const reach=finite(settings.reach,3.5),half=finite(settings.halfAngle,0.6)
let best=null
;(items||[]).forEach((item)=>{
if(INSPECT_KINDS.indexOf(item.kind)<0)return
const center=itemCenter(item),dx=center.x-position.x,dy=center.y-position.y,distance=Math.hypot(dx,dy)
if(distance>reach)return
let delta=Math.atan2(dy,dx)-yaw
delta=Math.atan2(Math.sin(delta),Math.cos(delta))
if(distance>0.6&&Math.abs(delta)>half)return
if(settings.segments&&!lineOfSight(position,center,settings.segments))return
const score=distance+Math.abs(delta)*2+(item.kind==="furniture"?1.5:0)
if(!best||score<best.score)best={item,distance,score}
})
return best?best.item:null
}
function viewCreate(floor,width,height,mode){
const floorWidth=finite(floor&&floor.width_m,30),floorDepth=finite(floor&&floor.depth_m,18)
const model=mode==="model"
const scale=Math.max(4,Math.min((width-(model?200:160))/floorWidth,(height-(model?260:220))/(floorDepth*(model?0.8:1))))
return {mode:model?"model":"plan",scale,offsetX:width/2,offsetY:height/2+(model?20:0),yaw:model?0.5:0,pitch:model?0.75:Math.PI/2,centerX:floorWidth/2,centerY:floorDepth/2}
}
function viewProject(view,x,y,z){
const dx=x-view.centerX,dy=y-view.centerY,cos=Math.cos(view.yaw),sin=Math.sin(view.yaw)
const rx=dx*cos-dy*sin,ry=dx*sin+dy*cos
return {x:view.offsetX+rx*view.scale,y:view.offsetY+ry*view.scale*Math.sin(view.pitch)-finite(z,0)*view.scale*Math.cos(view.pitch),depth:ry}
}
function viewUnproject(view,screenX,screenY){
const rx=(screenX-view.offsetX)/view.scale,ry=(screenY-view.offsetY)/(view.scale*Math.sin(view.pitch)),cos=Math.cos(view.yaw),sin=Math.sin(view.yaw)
return {x:view.centerX+rx*cos+ry*sin,y:view.centerY-rx*sin+ry*cos}
}
function viewZoom(view,factor,screenX,screenY){
const before=viewUnproject(view,screenX,screenY)
const next=Object.assign({},view,{scale:clamp(view.scale*factor,3,400)})
const after=viewProject(next,before.x,before.y,0)
next.offsetX+=screenX-after.x
next.offsetY+=screenY-after.y
return next
}
function viewOrbit(view,yawDelta,pitchDelta){return Object.assign({},view,{yaw:view.yaw+yawDelta,pitch:clamp(view.pitch+pitchDelta,0.25,1.35)})}
function matrixMultiply(first,second){
const out=new Array(16)
for(let column=0;column<4;column++)for(let row=0;row<4;row++)out[column*4+row]=first[row]*second[column*4]+first[4+row]*second[column*4+1]+first[8+row]*second[column*4+2]+first[12+row]*second[column*4+3]
return out
}
function matrixPerspective(fovRadians,aspect,near,far){
const focal=1/Math.tan(fovRadians/2),range=1/(near-far)
return [focal/aspect,0,0,0,0,focal,0,0,0,0,(far+near)*range,-1,0,0,2*far*near*range,0]
}
function walkDirection(yaw,pitch){const flat=Math.cos(finite(pitch,0));return [Math.cos(yaw)*flat,Math.sin(finite(pitch,0)),Math.sin(yaw)*flat]}
function matrixView(eye,yaw,pitch){
const forward=walkDirection(yaw,pitch)
const right=[-Math.sin(yaw),0,Math.cos(yaw)]
const up=[right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]]
const dot=(vector)=>-(vector[0]*eye[0]+vector[1]*eye[1]+vector[2]*eye[2])
return [right[0],up[0],-forward[0],0,right[1],up[1],-forward[1],0,right[2],up[2],-forward[2],0,dot(right),dot(up),-dot(forward),1]
}
function projectPoint(matrix,x,y,z,width,height){
const clipX=matrix[0]*x+matrix[4]*y+matrix[8]*z+matrix[12],clipY=matrix[1]*x+matrix[5]*y+matrix[9]*z+matrix[13],clipW=matrix[3]*x+matrix[7]*y+matrix[11]*z+matrix[15]
if(clipW<=0.05)return null
return {x:(clipX/clipW*0.5+0.5)*width,y:(1-(clipY/clipW*0.5+0.5))*height,depth:clipW}
}
function meshCreate(){return {solid:[],glass:[]}}
function pushVertex(target,point,normal,color,material){target.push(point[0],point[1],point[2],normal[0],normal[1],normal[2],color[0],color[1],color[2],color.length>3?color[3]:1,material||0)}
function pushQuad(mesh,first,second,third,fourth,color,material){
const ux=second[0]-first[0],uy=second[1]-first[1],uz=second[2]-first[2],vx=fourth[0]-first[0],vy=fourth[1]-first[1],vz=fourth[2]-first[2]
let normal=[uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx]
const length=Math.hypot(normal[0],normal[1],normal[2])||1
normal=[normal[0]/length,normal[1]/length,normal[2]/length]
const target=color.length>3&&color[3]<1?mesh.glass:mesh.solid
;[first,second,third,first,third,fourth].forEach((point)=>pushVertex(target,point,normal,color,material))
}
function pushTriangle(mesh,first,second,third,normal,color,material){
const target=color.length>3&&color[3]<1?mesh.glass:mesh.solid
;[first,second,third].forEach((point)=>pushVertex(target,point,normal,color,material))
}
function pushPrism(mesh,corners,low,high,color,material,caps){
const count=corners.length
for(let index=0;index<count;index++){
const here=corners[index],next=corners[(index+1)%count]
pushQuad(mesh,[here.x,low,here.y],[next.x,low,next.y],[next.x,high,next.y],[here.x,high,here.y],color,material)
}
if(caps!==false&&count===4){
pushQuad(mesh,[corners[0].x,high,corners[0].y],[corners[1].x,high,corners[1].y],[corners[2].x,high,corners[2].y],[corners[3].x,high,corners[3].y],color,material)
if(low>0.01)pushQuad(mesh,[corners[3].x,low,corners[3].y],[corners[2].x,low,corners[2].y],[corners[1].x,low,corners[1].y],[corners[0].x,low,corners[0].y],color,material)
}
}
function segmentCorners(x1,y1,x2,y2,thickness){
const dx=x2-x1,dy=y2-y1,length=Math.hypot(dx,dy)||1,nx=-dy/length*thickness/2,ny=dx/length*thickness/2
return [{x:x1+nx,y:y1+ny},{x:x2+nx,y:y2+ny},{x:x2-nx,y:y2-ny},{x:x1-nx,y:y1-ny}]
}
function insetBox(item,inset,part){
const piece=part||[0,0,1,1]
const x=item.x+item.w*piece[0]+inset,y=item.y+item.h*piece[1]+inset,w=Math.max(0.02,item.w*(piece[2]-piece[0])-inset*2),h=Math.max(0.02,item.h*(piece[3]-piece[1])-inset*2)
const center=itemCenter(item),rotation=finite(item.rotation,0)
return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]].map((corner)=>rotatePoint(corner[0],corner[1],center.x,center.y,rotation))
}
function itemBlocks(item){
const type=itemType(item)
const shape=SHAPES[type]||(item.kind==="device"?[0.76,1]:[0,0.8])
const blocks=[]
const add=(part,low,high,tone,material,inset)=>blocks.push({corners:insetBox(item,inset||0,part),low,high,tone,material:material||0})
if(type==="desk"||type==="meeting_table"){add(null,0.7,0.76,"furnitureTop");add([0,0,0.06,1],0,0.7,"furniture");add([0.94,0,1,1],0,0.7,"furniture")}
else if(type==="sofa"){add(null,0,0.42,"furniture");add([0,0,1,0.28],0.42,0.8,"furnitureTop")}
else if(type==="chair"){add(null,0.4,0.46,"furnitureTop");add([0,0,1,0.15],0.46,0.9,"furniture");add([0.4,0.4,0.6,0.6],0,0.4,"furniture")}
else if(type==="plant"){add([0.25,0.25,0.75,0.75],0,0.45,"furniture");add(null,0.45,1.3,"plant")}
else if(type==="stairs"){for(let step=0;step<6;step++)add([step/6,0,(step+1)/6,1],0,(step+1)*0.23,"entry")}
else if(type==="elevator"){add(null,0,2.3,"entry");add([0.08,0.96,0.92,1],0.05,2.1,"glow",2)}
else if(type==="emergency_exit"){add(null,0,2.1,"entry");add([0.1,0,0.9,1],2.15,2.4,"exit",2)}
else if(item.kind==="device"){
if(shape[0]>0.5&&shape[0]<2)add(null,0,shape[0],"furniture",0,-0.12)
add(null,shape[0],shape[1],"device")
add([0.1,0.1,0.9,0.9],shape[1],shape[1]+0.02,"glow",2)
}
else add(null,shape[0],shape[1],item.kind==="entry"?"entry":"furniture")
return blocks
}
function buildWalkMesh(floor,items,tones){
const mesh=meshCreate()
const width=finite(floor&&floor.width_m,30),depth=finite(floor&&floor.depth_m,18),height=clamp(finite(floor&&floor.height_m,3),LIMITS.heightMin,LIMITS.heightMax)
const tone=(name)=>tones[name]||tones.wall
const shaped=floorHasOutline(floor),ring=outlineOriented(floorOutline(floor))
if(shaped)triangulate(ring).forEach((corners)=>{
pushTriangle(mesh,[corners[0].x,0,corners[0].y],[corners[2].x,0,corners[2].y],[corners[1].x,0,corners[1].y],[0,1,0],tone("floor"),1)
pushTriangle(mesh,[corners[0].x,height,corners[0].y],[corners[1].x,height,corners[1].y],[corners[2].x,height,corners[2].y],[0,-1,0],tone("ceiling"),0)
})
else{
pushQuad(mesh,[0,0,0],[0,0,depth],[width,0,depth],[width,0,0],tone("floor"),1)
pushQuad(mesh,[0,height,0],[width,height,0],[width,height,depth],[0,height,depth],tone("ceiling"),0)
}
const stripGap=Math.max(3,Math.round(width/8))
for(let x=stripGap/2;x<width;x+=stripGap)for(let y=1.5;y<depth-1;y+=4)if(!shaped||(pointInPolygon({x,y:y+0.1},ring)&&pointInPolygon({x,y:Math.min(depth-0.5,y+2.4)-0.1},ring)))pushQuad(mesh,[x-0.08,height-0.02,y],[x+0.08,height-0.02,y],[x+0.08,height-0.02,Math.min(depth-0.5,y+2.4)],[x-0.08,height-0.02,Math.min(depth-0.5,y+2.4)],tone("light"),2)
outlineEdges(ring).forEach((side)=>pushQuad(mesh,[side.x1,0,side.y1],[side.x2,0,side.y2],[side.x2,height,side.y2],[side.x1,height,side.y1],tone("shell"),0))
;(items||[]).forEach((item)=>{
if(AREA_KINDS.indexOf(item.kind)<0)return
const lift=item.kind==="zone"?0.012:0.006,color=tones["tint-"+colorName(item)]||tone("glow")
pushQuad(mesh,[item.x,lift,item.y],[item.x,lift,item.y+item.h],[item.x+item.w,lift,item.y+item.h],[item.x+item.w,lift,item.y],[color[0],color[1],color[2],item.kind==="zone"?0.2:0.1],0)
})
wallPieces(items).forEach((piece)=>{
const corners=segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,WALL_THICKNESS)
if(piece.kind==="solid"){pushPrism(mesh,corners,0,height,tone("wall"),0);pushPrism(mesh,segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,WALL_THICKNESS+0.02),0,0.05,tone("glow"),2,false);pushPrism(mesh,segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,WALL_THICKNESS+0.02),height-0.04,height,tone("glow"),2,false);return}
if(piece.kind==="door"){if(height>DOOR_HEIGHT)pushPrism(mesh,corners,DOOR_HEIGHT,height,tone("wall"),0);pushPrism(mesh,segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,WALL_THICKNESS+0.04),DOOR_HEIGHT-0.05,DOOR_HEIGHT,tone("glow"),2,false);return}
pushPrism(mesh,corners,0,SILL_HEIGHT,tone("wall"),0)
if(height>DOOR_HEIGHT)pushPrism(mesh,corners,DOOR_HEIGHT,height,tone("wall"),0)
const glass=tone("glass")
pushPrism(mesh,segmentCorners(piece.x1,piece.y1,piece.x2,piece.y2,0.03),SILL_HEIGHT,Math.min(height,DOOR_HEIGHT),[glass[0],glass[1],glass[2],0.22],0,false)
})
;(items||[]).forEach((item)=>{
if(item.kind==="door"||item.kind==="window"){
if(nearestWall(items,itemCenter(item),0.35))return
const corners=segmentCorners(item.x,item.y,item.u,item.v,0.06)
if(item.kind==="door")pushPrism(mesh,corners,0,DOOR_HEIGHT,tone("entry"),0)
else{const glass=tone("glass");pushPrism(mesh,corners,SILL_HEIGHT,DOOR_HEIGHT,[glass[0],glass[1],glass[2],0.22],0,false)}
return
}
if(BOX_KINDS.indexOf(item.kind)>=0){itemBlocks(item).forEach((block)=>pushPrism(mesh,block.corners,block.low,block.high,tone(block.tone),block.material));return}
if(item.kind==="pin"||item.kind==="note"){const color=tones["tint-"+colorName(item)]||tone("glow");pushPrism(mesh,segmentCorners(item.x-0.008,item.y,item.x+0.008,item.y,0.016),0,1.55,color,2,false);return}
if(item.kind==="camera"){
const mount=Math.min(height-0.15,2.6),angle=finite(item.rotation,0)*Math.PI/180
pushPrism(mesh,segmentCorners(item.x-Math.cos(angle)*0.12,item.y-Math.sin(angle)*0.12,item.x+Math.cos(angle)*0.18,item.y+Math.sin(angle)*0.18,0.14),mount-0.1,mount+0.06,tone("device"),0)
pushPrism(mesh,segmentCorners(item.x-0.02,item.y,item.x+0.02,item.y,0.04),mount+0.06,height,tone("device"),0,false)
const cone=cameraCone(item,opaqueSegments(items),14),color=tone("cone")
for(let index=0;index<cone.points.length-1;index++){
const first=cone.points[index],second=cone.points[index+1]
pushVertex(mesh.glass,[item.x,0.025,item.y],[0,1,0],[color[0],color[1],color[2],0.16],2)
pushVertex(mesh.glass,[first.x,0.025,first.y],[0,1,0],[color[0],color[1],color[2],0.05],2)
pushVertex(mesh.glass,[second.x,0.025,second.y],[0,1,0],[color[0],color[1],color[2],0.05],2)
}
}
})
return {solid:new Float32Array(mesh.solid),glass:new Float32Array(mesh.glass),stride:11,height}
}
const WALK_MOVES={KeyW:"forward",ArrowUp:"forward",KeyS:"back",ArrowDown:"back",KeyA:"left",ArrowLeft:"left",KeyD:"right",ArrowRight:"right",KeyQ:"turnLeft",KeyR:"turnRight"}
function walkKey(event){
const code=String(event&&event.code||"")
if(!code||event.altKey||event.metaKey)return null
if(code==="ShiftLeft"||code==="ShiftRight")return {type:"run"}
if(code==="ControlLeft"||code==="ControlRight")return {type:"run"}
if(WALK_MOVES[code])return {type:"move",name:WALK_MOVES[code]}
if(code==="KeyE")return {type:"inspect"}
if(code==="Space"||code==="PageUp")return {type:"floor",step:1}
if(code==="KeyC"||code==="PageDown")return {type:"floor",step:-1}
if(code==="Escape")return {type:"exit"}
return event.ctrlKey?{type:"block"}:null
}
function frameDue(now,last,framesPerSecond){return now-last>=1000/framesPerSecond-1}
function pinCode(item){
const code=String(itemProps(item).code||"").trim()
if(code)return code.slice(0,3).toUpperCase()
const words=String(itemData(item).name||"").trim().split(/\s+/).filter(Boolean)
if(!words.length)return item&&item.kind==="note"?"N":"?"
return (words.length>1?words[0][0]+words[words.length-1][0]:words[0].slice(0,2)).toUpperCase()
}
function itemTitle(item,spec){return String(itemData(item).name||fieldValue(item,"hostname")||(spec&&spec.label)||item.kind||"Item")}
function itemSubtitle(item,spec){
const named=!!String(itemData(item).name||"")
return fieldValue(item,"role")||fieldValue(item,"ip")||fieldValue(item,"model")||fieldValue(item,"description")||fieldValue(item,"purpose")||(named&&spec?spec.label:"")
}
function localMissing(item,spec){
if(Array.isArray(item.missing))return item.missing.map((entry)=>String(entry&&typeof entry==="object"?entry.label:entry))
const missing=((spec&&spec.fields)||[]).filter((entry)=>entry.expected&&entry.key!=="direction"&&!fieldValue(item,entry.key).trim()).map((entry)=>entry.label)
if(item.kind==="pin"&&itemType(item)==="person"&&!itemData(item).photo)missing.push("Photo")
return missing
}
function itemStatus(item,spec){
const data=itemData(item)
if(Array.isArray(data.finding_refs)&&data.finding_refs.length)return "finding"
return localMissing(item,spec).length?"missing":"known"
}
function localCard(item,spec){
const data=itemData(item)
const fields=((spec&&spec.fields)||[]).filter((entry)=>entry.key!=="name").map((entry)=>({key:entry.key,label:entry.label,value:entry.key==="direction"&&item.kind==="camera"&&!fieldValue(item,"direction")?Math.round(finite(item.rotation,0))+" degrees":fieldValue(item,entry.key),origin:"map"})).filter((entry)=>entry.value!=="")
if(data.notes)fields.push({key:"notes",label:"Notes",value:String(data.notes),origin:"map"})
const links=[]
;[["person_ref","person","OSINT person"],["host_ref","host","Target host"],["account_ref","account","Account"]].forEach((entry)=>{const ref=data[entry[0]];if(ref&&typeof ref==="object"&&ref.ref)links.push({kind:entry[1],ref:String(ref.ref),label:entry[2],target_id:String(ref.target_id||"")})})
return {title:itemTitle(item,spec),subtitle:itemSubtitle(item,spec),photo:"",fields,missing:localMissing(item,spec),links,findings:[],local:true}
}
const DATA_KINDS=[["hosts","Hosts and devices","phys-device"],["services","Ports and services","phys-item"],["subnets","Subnets","phys-item"],["domains","Domains and subdomains","phys-item"],["accounts","Accounts","phys-pin"],["findings","Findings","phys-item"],["loot","Loot, names only","phys-item"],["physical","Physical Map items","phys-item"],["osint","Other OSINT items","phys-pin"]]
const DATA_DEVICE_TYPES=[["firewall",/firewall|pfsense|fortigate|\bfw\b/],["router",/router|gateway|\bgw\b|openbsd|routeros|vyos/],["switch",/switch/],["access_point",/access point|\bap\d*\b|wifi|wlan/],["printer",/print|embedded|jetdirect/],["phone",/phone|voip|\bsip\b/],["laptop",/laptop|notebook/],["server",/server|linux|ubuntu|debian|rocky|centos|red hat|bsd|esxi|\bsrv|\bdb\d|mail|files|git/],["computer",/windows|macos|desktop|workstation/]]
function dataLink(value){return value&&typeof value==="object"&&value.ref?{target_id:String(value.target_id||""),ref:String(value.ref)}:null}
function dataRecord(raw){
const source=raw&&typeof raw==="object"?raw:{}
const detail=source.detail&&typeof source.detail==="object"?source.detail:{}
return {ref:String(source.ref||""),kind:String(source.kind||""),type:String(source.type||"other"),label:String(source.label||source.ref||""),sub:String(source.sub||""),personal:source.personal===true,children:Math.max(0,Math.floor(Number(source.children)||0)),host_ref:dataLink(source.host_ref),person_ref:dataLink(source.person_ref),account_ref:dataLink(source.account_ref),names:Array.isArray(detail.names)?detail.names.map(String):[],os:String(detail.os||"")}
}
function dataGroups(response){
const source=response&&typeof response==="object"?response:{}
const given=new Map((Array.isArray(source.kinds)?source.kinds:[]).filter((entry)=>entry&&entry.id).map((entry)=>[String(entry.id),entry]))
const groups=DATA_KINDS.map((kind)=>{
const found=given.get(kind[0])||{}
const records=(Array.isArray(found.records)?found.records:[]).map(dataRecord).filter((record)=>record.ref)
return {id:kind[0],label:String(found.label||kind[1]),icon:kind[2],total:Math.max(Math.floor(Number(found.total)||0),records.length),records,next:found.next_offset===null||found.next_offset===undefined?null:Math.max(0,Math.floor(Number(found.next_offset)||0))}
})
return {groups,total:groups.reduce((sum,group)=>sum+group.total,0),note:String(source.note||"")}
}
function dataMerge(group,page){
const more=dataGroups({kinds:[Object.assign({},page&&typeof page==="object"?page:{},{id:group.id})]}).groups.find((entry)=>entry.id===group.id)
const seen=new Set(group.records.map((record)=>record.ref))
return Object.assign({},group,{records:group.records.concat(more.records.filter((record)=>!seen.has(record.ref))),next:more.next,total:Math.max(group.total,more.total)})
}
function dataRequest(mapUid,state){
const info=state||{}
const request={map_uid:String(mapUid||""),limit:50}
const query=String(info.query||"").trim().slice(0,80)
if(query)request.query=query
if(info.kind){request.kind=String(info.kind);request.offset=Math.max(0,Math.floor(Number(info.offset)||0))}
return request
}
function dataDeviceType(record,types){
const known=(types||[]).map((entry)=>entry.type)
const text=(record.label+" "+record.sub+" "+record.os+" "+record.names.join(" ")).toLowerCase()
const guess=DATA_DEVICE_TYPES.find((entry)=>known.indexOf(entry[0])>=0&&entry[1].test(text))
return guess?guess[0]:known.indexOf("server")>=0?"server":known[0]||""
}
function dataDrop(record,kinds){
if(!record||!record.ref)return null
const key=record.host_ref?"host_ref":record.person_ref?"person_ref":record.account_ref?"account_ref":""
if(!key)return null
const kind=key==="host_ref"?"device":"pin"
const options=(kinds||[]).filter((entry)=>entry.kind===kind)
if(!options.length)return null
const type=kind==="device"?dataDeviceType(record,options):options[0].type
const tile=options.find((entry)=>entry.type===type)||options[0]
const name=(key==="host_ref"&&record.names.length?record.names[0]:record.label).slice(0,80)
const data={name}
data[key]={target_id:record[key].target_id,ref:record[key].ref}
return Object.assign({},tile,{label:name,recordRef:record.ref,recordKey:key,recordData:data})
}
function dataReason(record){return record&&(record.host_ref||record.person_ref||record.account_ref)?"":"This kind of record has no place on a floor plan. Hosts, people and accounts can be placed."}
function normalizeScan(scan){
if(!scan||typeof scan!=="object"||!Array.isArray(scan.ports))return null
const ports=scan.ports.filter((entry)=>entry&&typeof entry==="object").slice(0,200).map((entry)=>({port:String(entry.port===undefined||entry.port===null?"":entry.port),protocol:String(entry.protocol||""),service:String(entry.service||""),version:String(entry.version||""),risk:slug(entry.risk)}))
return {ports,total:Math.max(ports.length,Math.floor(Number(scan.total)||0))}
}
function scanLabel(entry){return (entry.port+(entry.protocol?"/"+entry.protocol:"")+" "+entry.service).trim()}
function normalizeCard(card,item,spec){
const base=localCard(item,spec)
if(!card||typeof card!=="object")return base
const text=(value)=>value===undefined||value===null?"":String(value)
return {title:text(card.title)||base.title,subtitle:text(card.subtitle)||base.subtitle,photo:/^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+\/=]+$/.test(text(card.photo))?card.photo:"",fields:Array.isArray(card.fields)?card.fields.filter((entry)=>entry&&text(entry.value)!==""&&!(text(entry.key)==="name"&&text(entry.value)===(text(card.title)||base.title))).map((entry)=>({key:text(entry.key),label:text(entry.label),value:text(entry.value),origin:text(entry.origin)||"map"})):base.fields,missing:Array.isArray(card.missing)?card.missing.map((entry)=>text(entry&&typeof entry==="object"?entry.label:entry)).filter(Boolean):base.missing,links:Array.isArray(card.links)?card.links.filter((link)=>link&&link.ref).map((link)=>({kind:text(link.kind),ref:text(link.ref),label:text(link.label)||text(link.kind),target_id:text(link.target_id)})):base.links,findings:Array.isArray(card.findings)?card.findings.filter(Boolean).map((finding)=>typeof finding==="object"?{id:text(finding.id||finding.ref),title:text(finding.title||finding.id),severity:slug(finding.severity),status:text(finding.status),report_id:text(finding.report_id)}:{id:text(finding),title:text(finding),severity:"",status:"",report_id:""}):[],personal:!!card.personal,source:text(card.source),scan:normalizeScan(card.scan),local:false}
}
function floorClean(input,position){
const source=input||{}
return {name:String(source.name||"").trim().slice(0,60)||"Floor "+((position||0)+1),width_m:round2(clamp(finite(source.width_m,30),LIMITS.sizeMin,LIMITS.sizeMax)),depth_m:round2(clamp(finite(source.depth_m,18),LIMITS.sizeMin,LIMITS.sizeMax)),height_m:round2(clamp(finite(source.height_m,3),LIMITS.heightMin,LIMITS.heightMax)),outline:outlineData(outlinePoints(source.outline))}
}
function floorCode(position){return String(position+1).padStart(2,"0")}
function unavailable(error){const text=String(error&&error.message?error.message:error||"");return /bridge m(ethod m)?issing|not a function|bridge missing|has no attribute|unknown (method|namespace)/i.test(text)}
function errorText(error,fallback){const text=String(error&&error.message?error.message:typeof error==="string"?error:"").replace(/^Error:\s*/,"");return text&&text.length<300?text:fallback}
function parseColor(text){
const value=String(text||"").trim()
let match=value.match(/^rgba?\(([^)]+)\)$/)
if(match){const parts=match[1].split(/[\s,\/]+/).filter(Boolean).map(Number);return [parts[0]/255,parts[1]/255,parts[2]/255,parts.length>3?parts[3]:1]}
match=value.match(/^color\(srgb\s+([^)]+)\)$/)
if(match){const parts=match[1].split(/[\s\/]+/).filter(Boolean).map(Number);return [parts[0],parts[1],parts[2],parts.length>3?parts[3]:1]}
match=value.match(/^#([0-9a-f]{6})$/i)
if(match){const number=parseInt(match[1],16);return [(number>>16&255)/255,(number>>8&255)/255,(number&255)/255,1]}
return null
}
function mixColor(first,second,amount){return [first[0]+(second[0]-first[0])*amount,first[1]+(second[1]-first[1])*amount,first[2]+(second[2]-first[2])*amount,1]}
return {ICONS,ICON_NAMES,ICON_ATTRIBUTES,FALLBACK_KINDS,COLORS,KIND_ICONS,KIND_ORDER,LINE_KINDS,AREA_KINDS,BOX_KINDS,POINT_KINDS,LIMITS,OUTLINE_MAX,DOOR_SWINGS,DOOR_SWING_LABELS,DOOR_HEIGHT,SILL_HEIGHT,WALL_THICKNESS,EYE_HEIGHT,WALK_RADIUS,SHAPES,clamp,round2,finite,slug,escapeXml,clone,iconName,iconFor,iconClass,symbolId,symbolsMarkup,iconFile,itemData,itemFields,itemProps,itemType,fieldValue,colorName,fieldSpec,normalizeKinds,paletteTiles,paletteGroups,kindSpec,kindTypes,newUid,snapValue,snapPoint,constrainAxis,clampToFloor,segmentLength,lengthText,distanceToSegment,outlinePoints,floorHasOutline,floorOutline,outlineArea,outlineOriented,outlineEdges,pointInPolygon,inFloorShape,outlineCrosses,outlineProblem,outlineData,outlineNearestEdge,outlineInsert,outlineMove,outlineRemove,constrainAngle,triangulate,rotatePoint,boxCorners,itemCenter,itemBounds,pointInBox,hitItem,sortForPaint,hitTest,boxSelect,moveItem,resizeBox,rotationTo,handlePoints,rectFromDrag,paletteDrop,pasteItems,historyCreate,historyPush,historyUndo,historyRedo,historyState,diffOps,applyOps,remapOps,roomWalls,baseSegments,openingsOn,wallPieces,solidSegments,opaqueSegments,wallEnds,nearestWall,projectOnWall,openingAt,hostWall,doorSwing,doorSwingFlip,doorLeaf,rayHit,rayDistance,cameraFov,cameraRange,cameraCone,coneCovers,pushOut,walkMove,segmentsCross,lineOfSight,zoneAt,floorLink,spawnPoint,inspectTarget,viewCreate,viewProject,viewUnproject,viewZoom,viewOrbit,matrixMultiply,matrixPerspective,walkDirection,matrixView,projectPoint,segmentCorners,insetBox,itemBlocks,buildWalkMesh,WALK_MOVES,walkKey,frameDue,pinCode,itemTitle,itemSubtitle,localMissing,itemStatus,localCard,dataRecord,dataGroups,dataMerge,dataRequest,dataDeviceType,dataDrop,dataReason,normalizeScan,scanLabel,normalizeCard,floorClean,floorCode,unavailable,errorText,parseColor,mixColor}
})()
if(typeof window!=="undefined")window.PhysicalCore=PhysicalCore
if(typeof module!=="undefined"&&module.exports)module.exports={PhysicalCore}
