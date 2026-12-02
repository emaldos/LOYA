const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const Core=require(path.join(ROOT,"UI","js","pages","elements_tab_core.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail).slice(0,400)))}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),[got,want])
const turn=async()=>{for(let count=0;count<20;count++)await new Promise((resolve)=>setImmediate(resolve))}
const clone=(value)=>JSON.parse(JSON.stringify(value))
const ENTITIES={amp:"&",lt:"<",gt:">",quot:"\"","#39":"'",minus:"−",nbsp:" "}
const decode=(text)=>String(text).replace(/&(amp|lt|gt|quot|#39|minus|nbsp);/g,(whole,name)=>ENTITIES[name])
const VOID=new Set(["INPUT","BR","IMG","COL","HR","META"])
const kebab=(key)=>String(key).replace(/[A-Z]/g,(letter)=>"-"+letter.toLowerCase())
let doc=null
function makeEvent(type,init){return Object.assign({type,bubbles:true,defaultPrevented:false,stopped:false,key:"",shiftKey:false,altKey:false,ctrlKey:false,metaKey:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){this.stopped=true},stopImmediatePropagation(){this.stopped=true}},init||{})}
function compoundMatches(el,compound){
if(!(el instanceof FakeElement))return false
const pattern=/([a-zA-Z][a-zA-Z0-9-]*)|#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:=(?:"([^"]*)"|([^\]]*)))?\]|:(checked|disabled)/g
let match
let consumed=0
while((match=pattern.exec(compound))){
consumed+=match[0].length
if(match[1]&&el.tagName!==match[1].toUpperCase())return false
if(match[2]&&el.id!==match[2])return false
if(match[3]&&!el.classList.contains(match[3]))return false
if(match[4]){if(!(match[4] in el.attributes))return false;const want=match[5]!==undefined?match[5]:match[6];if(want!==undefined&&el.attributes[match[4]]!==want)return false}
if(match[7]==="checked"&&!el.checked)return false
if(match[7]==="disabled"&&!el.disabled)return false
}
return consumed===compound.length
}
function selectorMatches(el,selector){
return selector.split(",").some((one)=>{
const parts=one.trim().match(/(?:\[[^\]]*\]|[^\s\[])+/g)||[]
if(!compoundMatches(el,parts[parts.length-1]))return false
let node=el.parentNode
for(let index=parts.length-2;index>=0;index--){
while(node&&!compoundMatches(node,parts[index]))node=node.parentNode
if(!node)return false
node=node.parentNode
}
return true
})
}
class FakeElement{
constructor(tag){this.tagName=String(tag).toUpperCase();this.attributes={};this.items=[];this.parentNode=null;this.listeners={};this.props={};this.scrollTop=0;this.clientWidth=1200;this.offsetWidth=320;const style={};style.setProperty=(key,value)=>{style[key]=value};style.removeProperty=(key)=>{delete style[key]};this.style=style}
get nodeType(){return 1}
get children(){return this.items.filter((item)=>item instanceof FakeElement)}
get firstElementChild(){return this.children[0]||null}
get parentElement(){return this.parentNode instanceof FakeElement?this.parentNode:null}
get id(){return this.attributes.id||""}
set id(value){this.attributes.id=String(value)}
get className(){return this.attributes.class||""}
set className(value){this.attributes.class=String(value)}
get classList(){
const el=this
const list=()=>el.className.split(/\s+/).filter(Boolean)
return {contains:(name)=>list().includes(name),add:(...names)=>{el.className=Array.from(new Set(list().concat(names))).join(" ")},remove:(...names)=>{el.className=list().filter((item)=>!names.includes(item)).join(" ")},toggle:(name,force)=>{const on=force===undefined?!list().includes(name):!!force;if(on)el.classList.add(name);else el.classList.remove(name);return on}}
}
get dataset(){const el=this;return new Proxy({},{get:(target,key)=>el.attributes["data-"+kebab(key)],set:(target,key,value)=>{el.attributes["data-"+kebab(key)]=String(value);return true}})}
get hidden(){return "hidden" in this.attributes}
set hidden(value){if(value)this.attributes.hidden="";else delete this.attributes.hidden}
get disabled(){return "disabled" in this.attributes}
set disabled(value){if(value)this.attributes.disabled="";else delete this.attributes.disabled}
get checked(){return "checked" in this.props?this.props.checked:"checked" in this.attributes}
set checked(value){this.props.checked=!!value}
get type(){return this.attributes.type||(this.tagName==="BUTTON"?"submit":"text")}
set type(value){this.attributes.type=String(value)}
get name(){return this.attributes.name||""}
get title(){return this.attributes.title||""}
set title(value){this.attributes.title=String(value)}
get options(){return this.querySelectorAll("option")}
get value(){
if(this.tagName==="SELECT"){const options=this.options;const index="selectedIndex" in this.props?this.props.selectedIndex:Math.max(0,options.findIndex((option)=>"selected" in option.attributes));return options[index]?options[index].value:""}
if("value" in this.props)return this.props.value
if(this.tagName==="TEXTAREA")return this.textContent
if(this.tagName==="OPTION")return "value" in this.attributes?this.attributes.value:this.textContent
return this.attributes.value||""
}
set value(value){if(this.tagName==="SELECT"){this.props.selectedIndex=Math.max(0,this.options.findIndex((option)=>option.value===String(value)));return}this.props.value=String(value)}
get textContent(){return this.items.map((item)=>item instanceof FakeElement?item.textContent:item).join("")}
set textContent(value){this.replaceChildren();if(value!==""&&value!==undefined&&value!==null)this.items.push(String(value))}
set innerHTML(html){
this.replaceChildren()
let at=this
const tags=/<(\/?)([a-zA-Z0-9]+)((?:\s+[a-zA-Z_:][-a-zA-Z0-9_:.]*(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+))?)*)\s*\/?>|[^<]+/g
for(const [whole,closing,name,attributes] of String(html).matchAll(tags)){
if(!name){at.items.push(decode(whole));continue}
if(closing){let node=at;while(node&&node!==this&&node.tagName!==name.toUpperCase())node=node.parentNode;if(node&&node!==this)at=node.parentNode;continue}
const el=new FakeElement(name)
for(const [,key,quoted,single,bare] of (attributes||"").matchAll(/([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g))el.attributes[key]=decode(quoted!==undefined?quoted:single!==undefined?single:bare!==undefined?bare:"")
at.appendChild(el)
if(!VOID.has(el.tagName))at=el
}
}
get innerHTML(){return this.items.map((item)=>item instanceof FakeElement?"<"+item.tagName.toLowerCase()+">"+item.innerHTML:item).join("")}
setAttribute(name,value){this.attributes[name]=String(value)}
getAttribute(name){return name in this.attributes?this.attributes[name]:null}
removeAttribute(name){delete this.attributes[name]}
hasAttribute(name){return name in this.attributes}
insertBefore(el,before){if(el.parentNode)el.remove();const index=before?this.items.indexOf(before):-1;if(index<0)this.items.push(el);else this.items.splice(index,0,el);el.parentNode=this;return el}
appendChild(el){return this.insertBefore(el,null)}
append(...list){list.forEach((el)=>typeof el==="string"?this.items.push(el):this.appendChild(el))}
remove(){if(!this.parentNode)return;if(doc&&this.contains(doc.activeElement))doc.activeElement=doc.body;this.parentNode.items=this.parentNode.items.filter((item)=>item!==this);this.parentNode=null}
replaceChildren(...list){this.children.forEach((el)=>{el.parentNode=null});this.items=[];this.append(...list)}
contains(el){while(el&&el!==this)el=el.parentNode;return el===this}
descendants(){return this.children.flatMap((el)=>[el].concat(el.descendants()))}
matches(selector){return selectorMatches(this,selector)}
querySelectorAll(selector){return this.descendants().filter((el)=>el.matches(selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
closest(selector){let el=this;while(el instanceof FakeElement&&!el.matches(selector))el=el.parentNode;return el instanceof FakeElement?el:null}
addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)}
removeEventListener(type,handler){this.listeners[type]=(this.listeners[type]||[]).filter((item)=>item!==handler)}
dispatchEvent(event){
event.target=event.target||this
let node=this
while(node){
event.currentTarget=node
;(node.listeners[event.type]||[]).slice().forEach((handler)=>handler.call(node,event))
if(event.stopped||!event.bubbles)break
node=node.parentNode||(node===doc.documentElement?doc:null)
}
return !event.defaultPrevented
}
click(){
if(this.disabled)return
if(this.tagName==="INPUT"&&this.type==="checkbox")this.checked=!this.checked
if(this.tagName==="INPUT"&&this.type==="radio"){let root=this;while(root.parentNode instanceof FakeElement)root=root.parentNode;root.querySelectorAll("input").filter((input)=>input.type==="radio"&&input.name===this.name).forEach((input)=>{input.checked=false});this.checked=true}
this.dispatchEvent(makeEvent("click"))
if(this.tagName==="INPUT"&&(this.type==="checkbox"||this.type==="radio"))this.dispatchEvent(makeEvent("change"))
}
focus(){if(doc.activeElement===this)return;if(doc.activeElement&&doc.activeElement!==doc.body)doc.activeElement.blur();doc.activeElement=this;this.dispatchEvent(makeEvent("focusin"))}
blur(){if(doc.activeElement!==this)return;doc.activeElement=doc.body;this.dispatchEvent(makeEvent("focusout"))}
select(){}
setSelectionRange(){}
scrollIntoView(){this.scrolled=true}
getBoundingClientRect(){return {left:600,top:40,right:700,bottom:74,width:100,height:34}}
}
function makeDocument(){
const html=new FakeElement("html")
const body=new FakeElement("body")
html.appendChild(body)
const documentObject={documentElement:html,body,activeElement:body,listeners:{},createElement:(tag)=>new FakeElement(tag),getElementById:(id)=>html.querySelector("#"+id),querySelector:(selector)=>html.querySelector(selector),querySelectorAll:(selector)=>html.querySelectorAll(selector),addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)},removeEventListener(type,handler){this.listeners[type]=(this.listeners[type]||[]).filter((item)=>item!==handler)},dispatchEvent(event){(this.listeners[event.type]||[]).slice().forEach((handler)=>handler(event));return true}}
return documentObject
}
const ROWS=[
{key:"IPv4",priority:0,manual:false,links:5,last_seen:"",builtin_id:"ipv4",value_type:"ipv4",multi:false,multi_mode:"each",separator:" ",choices_count:0,feeds:["network.ipv4_addresses","hosts.ipv4_addresses"],hidden:false,modified:false},
{key:"Ports",priority:1,manual:false,links:2,last_seen:"",builtin_id:"ports",value_type:"port",multi:true,multi_mode:"join",separator:",",choices_count:0,feeds:["ports"],hidden:false,modified:true},
{key:"Wordlist",priority:2,manual:false,links:0,last_seen:"",builtin_id:"wordlist",value_type:"path",multi:false,multi_mode:"each",separator:" ",choices_count:2,feeds:[],hidden:false,modified:false},
{key:"Password",priority:3,manual:false,links:1,last_seen:"",builtin_id:"password",value_type:"secret",multi:false,multi_mode:"each",separator:" ",choices_count:1,feeds:["loot:password"],hidden:false,modified:false,secret:true},
{key:"IP",priority:4,manual:true,links:3,last_seen:"",builtin_id:"",value_type:"text",multi:false,multi_mode:"each",separator:" ",choices_count:0,feeds:[],hidden:false},
{key:"Share",priority:5,manual:false,links:0,last_seen:"",builtin_id:"share",value_type:"text",multi:false,multi_mode:"each",separator:" ",choices_count:0,feeds:[],hidden:true,modified:true},
{key:"Tenant",priority:9,manual:false,links:0,last_seen:"",builtin_id:"",value_type:"text",multi:false,multi_mode:"each",separator:" ",choices_count:0,feeds:[],hidden:false}]
const CATALOG={groups:[{id:"network",label:"Network and infrastructure"}],sections:[{id:"network",label:"Network",group:"network",fields:[{id:"ipv4_addresses",label:"IPv4 addresses",type:"ipv4_list"},{id:"hostnames",label:"Hostnames",type:"hostname_list"}]},{id:"hosts",label:"Hosts",group:"network",fields:[{id:"ipv4_addresses",label:"IPv4 addresses",type:"ipv4_list"},{id:"host_type",label:"Host type",type:"select"}]}]}
const CONFIGS={
wordlist:{name:"Wordlist",lower:"wordlist",builtin_id:"wordlist",value_type:"path",multi:false,multi_mode:"each",separator:" ",choices:[{id:"c_aaaaaaaaaaaa",value:"/usr/share/wordlists/rockyou.txt",label:"rockyou",builtin:true},{id:"c_bbbbbbbbbbbb",value:"/opt/lists/common.txt",label:""}],default_choice:"c_aaaaaaaaaaaa",feeds:[],port_statuses:[],collect_choices:true,hidden:false,secret:false,meaning:"Word list",description:"Path of a word list file",modified:false},
ip:{name:"IP",lower:"ip",builtin_id:"",value_type:"text",multi:false,multi_mode:"each",separator:" ",choices:[],default_choice:"",feeds:[],port_statuses:[],collect_choices:false,hidden:false,secret:false,meaning:"",description:""},
password:{name:"Password",lower:"password",builtin_id:"password",value_type:"secret",multi:false,multi_mode:"each",separator:" ",choices:[{id:"c_cccccccccccc",value:"Winter2026!",label:"seasonal"}],default_choice:"",feeds:["loot:password"],port_statuses:[],collect_choices:false,hidden:false,secret:true,modified:false},
ports:{name:"Ports",lower:"ports",builtin_id:"ports",value_type:"port",multi:true,multi_mode:"join",separator:",",choices:[],default_choice:"",feeds:["ports"],port_statuses:["open"],collect_choices:false,hidden:false,secret:false,modified:true}}
const FEEDS={ipv4:["network.ipv4_addresses","hosts.ipv4_addresses","hosts.ipv4_addresses?host_type=Domain controller"],ip:["network.ipv4_addresses"],path:[],text:["network.hostnames"],port:["ports"],secret:[]}
function makePage(options){
const settings=Object.assign({rows:ROWS,suggestions:[],keysFail:false,observer:false},options||{})
doc=makeDocument()
const world={log:[],asked:[],answers:[],toasts:[],cards:[],events:[],timers:[],rows:clone(settings.rows),suggestions:clone(settings.suggestions),keysFail:settings.keysFail,observers:[]}
const call=(name,impl)=>(...args)=>{world.log.push([name,clone(args)]);return Promise.resolve().then(()=>impl(...args))}
const configOf=(name)=>{const config=CONFIGS[String(name).toLowerCase()];if(config)return clone(config);const row=world.rows.find((item)=>item.key.toLowerCase()===String(name).toLowerCase());return {name:row?row.key:name,value_type:"text",multi:false,multi_mode:"each",separator:" ",choices:[],default_choice:"",feeds:[],port_statuses:[],builtin_id:row?row.builtin_id:""}}
const api={targets:{
keys:call("targets.keys",()=>{if(world.keysFail)throw new Error("The store is locked");return clone(world.rows)}),
adopt_suggestions:call("targets.adopt_suggestions",()=>clone(world.suggestions)),
get_page_sizes:call("targets.get_page_sizes",()=>({profiles:20,elements:20,loot:20})),
set_page_size:call("targets.set_page_size",()=>true),
key_pattern:call("targets.key_pattern",()=>false),
set_key_pattern:call("targets.set_key_pattern",()=>true),
add_key:call("targets.add_key",(name,priority)=>{world.rows.push({key:name,priority,manual:true,links:0,builtin_id:"",value_type:"text",multi:false,feeds:[],choices_count:0});return true}),
rename_key:call("targets.rename_key",(oldName,newName)=>{world.rows.forEach((row)=>{if(row.key===oldName)row.key=newName});return oldName+" -> "+newName}),
set_priority:call("targets.set_priority",()=>true),
bulk_rename:call("targets.bulk_rename",(sources,target)=>target),
remove_key:call("targets.remove_key",(name)=>{world.rows=world.rows.filter((row)=>row.key!==name);return true}),
key_usage:call("targets.key_usage",()=>[{note:"Recon",src:"Commands",command:"nmap {IP}"}]),
audit:call("targets.audit",()=>({unused:[{key:"Wordlist"},{key:"Tenant"}],undefined:[{key:"RHOST",count:2}]})),
element_config:call("targets.element_config",(name)=>configOf(name)),
set_element_config:call("targets.set_element_config",(name,patch)=>Object.assign(configOf(name),patch)),
reset_element:call("targets.reset_element",(name)=>configOf(name)),
adopt_builtin:call("targets.adopt_builtin",()=>({})),
element_feed_options:call("targets.element_feed_options",(type)=>clone(FEEDS[type]||[])),
restore_targets_backup:call("targets.restore_targets_backup",()=>({restored:4}))},
profiles:{
restore_preview:call("profiles.restore_preview",()=>({available:true,created_at:"2026-11-20T10:00:00+00:00",counts:{changed:1,unchanged:1,deleted:1,new_since:1},new_since:[{id:"n1",name:"Made later"}],profiles:[{key:"a1",name:"Web <01>",state:"changed",before:{values:3,ports:2},now:{values:5,ports:2},current_name:"Web 01 renamed"},{key:"a2",name:"DC",state:"unchanged",before:{values:1,ports:0},now:{values:1,ports:0},current_name:"DC"},{key:"a3",name:"Gone",state:"deleted",before:{values:2,ports:1},now:{values:0,ports:0},current_name:""}]})),
restore_apply:call("profiles.restore_apply",(keys)=>({restored:keys==="all"?3:keys.length,recycled:0,message:"Restored "+(keys==="all"?3:keys.length)+" targets from before 3.0.0."})),
catalog:call("profiles.catalog",()=>clone(CATALOG)),
port_statuses:call("profiles.port_statuses",()=>[{id:"open",label:"Open",builtin:true},{id:"tested",label:"Tested",builtin:false}]),
parse_list:call("profiles.parse_list",(type,text)=>({valid:["10.0.0.1","10.0.0.2"],invalid:[{value:"bad",reason:"Not an IPv4 address"}],duplicates:["10.0.0.1"],total:4}))}}
const LoyaProfileCard={open(options){
const root=doc.createElement("div")
root.className="pf-card "+(options.className||"")
let body=options.body
if(typeof body==="string"){const holder=doc.createElement("div");holder.innerHTML=body;body=holder}
root.appendChild(body)
doc.body.appendChild(root)
const card={root,body,foot:null,options,closedWith:null,busy:false,close(reason){if(card.closedWith)return;card.closedWith=reason||"api";root.remove();if(options.onClose)options.onClose(card.closedWith)},setBusy(flag){card.busy=!!flag},actions:{},status:"",setAction(id,patch){card.actions[id]=Object.assign({},card.actions[id]||{},patch)},setStatus(text){card.status=text},setTitle(text){options.title=text}}
world.cards.push(card)
return card
},top(){return world.cards.filter((card)=>!card.closedWith).pop()||null},closeAll(reason){world.cards.forEach((card)=>card.close(reason))}}
const windowObject={innerWidth:1280,innerHeight:800,pywebview:{api},listeners:{},addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)},removeEventListener(){}}
class CustomEvent{constructor(type,init){this.type=type;this.detail=init&&init.detail}}
const context={console,Promise,document:doc,window:windowObject,navigator:{userAgent:"Mozilla/5.0 Chrome/120.0"},CustomEvent,LoyaProfileCard,setTimeout:(handler)=>{world.timers.push(handler);return world.timers.length},clearTimeout:(id)=>{if(id)world.timers[id-1]=null},showToast:(message,type)=>world.toasts.push([message,type||""]),appConfirm:(message,options)=>{world.asked.push(message);return Promise.resolve(world.answers.length?world.answers.shift():true)}}
if(settings.observer)context.ResizeObserver=class{constructor(handler){this.handler=handler;world.observers.push(this)}observe(target){this.target=target}disconnect(){}}
doc.addEventListener("loya:target-keys-changed",(event)=>world.events.push(event.detail&&event.detail.kind))
vm.createContext(context)
for(const file of [["UI","js","pages","elements_tab_core.js"],["UI","js","bridge.js"],["UI","js","components","pager.js"],["UI","js","pages","elements_tab.js"],["UI","js","pages","elements_tab_tools.js"],["UI","js","pages","elements_tab_editor.js"]])vm.runInContext(read(...file),context,{filename:file.join("/")})
const panel=doc.createElement("div")
panel.className="tgt-table-wrap data-card glass-panel tgt-panel"
const toolbar=doc.createElement("div")
toolbar.className="tgt-toolbar tgt-panel"
doc.body.appendChild(toolbar)
doc.body.appendChild(panel)
world.panel=panel
world.toolbar=toolbar
world.context=context
world.run=(code)=>vm.runInContext(code,context)
world.calls=(name)=>world.log.filter((entry)=>entry[0]===name).map((entry)=>entry[1])
world.rowEl=(name)=>panel.querySelectorAll("tr").find((tr)=>tr.dataset.rowId===name)||null
world.shownRows=()=>panel.querySelectorAll("tbody tr").map((tr)=>tr.dataset.rowId)
world.runTimers=()=>{const list=world.timers.slice();world.timers=[];list.forEach((handler)=>{if(handler)handler()})}
world.top=()=>world.cards.filter((card)=>!card.closedWith).pop()||null
world.act=(card,id)=>card.options.onAction(id,card)
return world
}
const input=(el,value)=>{el.value=value;el.dispatchEvent(makeEvent("input"))}
const change=(el,value)=>{if(value!==undefined)el.value=value;el.dispatchEvent(makeEvent("change"))}
const key=(el,name,extra)=>el.dispatchEvent(makeEvent("keydown",Object.assign({key:name},extra||{})))
async function coreTests(){
eq("strip braces",[Core.stripBraces(" {IPv4} "),Core.stripBraces("{a"),Core.stripBraces("")],["IPv4","{a",""])
const valid=(type,value,range)=>!Core.validateValue(type,value,range).error
eq("ipv4 check",[valid("ipv4","10.0.0.5"),valid("ipv4","10.0.0.256"),valid("ipv4","10.0.0")],[true,false,false])
eq("ipv6 check",[valid("ipv6","fe80::1"),valid("ipv6","::"),valid("ipv6","::ffff:10.0.0.1"),valid("ipv6","1::2::3"),valid("ipv6","1:2:3:4:5:6:7:8"),valid("ipv6","1:2:3")],[true,true,true,false,true,false])
eq("cidr check",[valid("cidr","10.0.0.0/24"),valid("cidr","10.0.0.1"),valid("cidr","10.0.0.0/33"),valid("cidr","fe80::/64")],[true,false,false,true])
eq("port check",[valid("port","443"),valid("port","0"),valid("port","80-90"),valid("port","80-90",true),valid("port","90-80",true),valid("port","65536")],[true,false,false,true,false,false])
eq("url, domain, host, email, interface",[valid("url","https://acme.example/x"),valid("url","acme.example"),valid("url","gopher://x"),valid("domain","*.acme.example"),valid("domain","acme"),valid("hostname","dc01"),valid("email","a@acme.example"),valid("email","a@"),valid("interface","tun0"),valid("interface","eth 0")],[true,false,false,true,false,true,true,false,true,false])
eq("text and secret",[valid("text","a\nb"),valid("text",""),valid("secret"," spaced "),Core.validateValue("secret"," spaced ").value],[false,false,true," spaced "])
eq("origins",ROWS.map(Core.originOf),["builtin","builtin","builtin","builtin","mine","builtin","found"])
eq("configured user element is mine",Core.originOf({key:"X",manual:false,feeds:["network.hostnames"]}),"mine")
eq("modified and unused",[ROWS.filter(Core.isModified).map((row)=>row.key),ROWS.filter(Core.isUnused).map((row)=>row.key)],[["Ports","Share"],["Wordlist","Share","Tenant"]])
const names=(filters)=>Core.filterRows(ROWS,Object.assign(Core.emptyFilters(),filters)).map((row)=>row.key)
eq("filter built-in",names({origin:"builtin"}),["IPv4","Ports","Wordlist","Password","Share"])
eq("filter mine and found",[names({origin:"mine"}),names({origin:"found"})],[["IP"],["Tenant"]])
eq("filter modified, manual, unused",[names({modified:true}),names({manual:true}),names({unused:true})],[["Ports","Share"],["IP"],["Wordlist","Share","Tenant"]])
eq("search ignores braces and case",names({search:"{ip}"}),["IPv4","IP"])
check("filters active",Core.filtersActive({search:" x "})&&!Core.filtersActive(Core.emptyFilters()))
eq("feed labels",[Core.feedLabel("network.ipv4_addresses",CATALOG),Core.feedLabel("hosts.ipv4_addresses?host_type=Domain controller",CATALOG),Core.feedLabel("ports",CATALOG),Core.feedLabel("loot:password",CATALOG),Core.feedLabel("scope.included_ranges",null)],["Network, IPv4 addresses","Hosts, IPv4 addresses (Host type: Domain controller)","Ports and services, Ports","Loot, Passwords","Scope, Included ranges"])
eq("values from",[Core.valuesFrom(ROWS[0],CATALOG).text,Core.valuesFrom(ROWS[2],CATALOG).text,Core.valuesFrom(ROWS[4],CATALOG).text,Core.valuesFrom(ROWS[3],CATALOG).text],["Network, IPv4 addresses +1","Choices (2)","Typed at run","Loot, Passwords, choices (1)"])
eq("feed options normalized and deduped",Core.normalizeFeedOptions(["network.ipv4_addresses",{path:"hosts.ipv4_addresses",label:"Host IPs"},"network.ipv4_addresses"],CATALOG),[{path:"network.ipv4_addresses",label:"IPv4 addresses",group:"Network"},{path:"hosts.ipv4_addresses",label:"Host IPs",group:"Hosts"}])
const FIT_CATALOG={sections:[{id:"overview",label:"Overview",fields:[{id:"tags",label:"Tags",type:"list"},{id:"client",label:"Client",type:"text"}]},{id:"network",label:"Network",fields:[{id:"ipv4_addresses",label:"IPv4 addresses",type:"ipv4_list"},{id:"asn",label:"ASN",type:"list",format:"asn"}]},{id:"domains",label:"Domains",fields:[{id:"domain_name",label:"Domain name",type:"text",format:"domain"}]}]}
const fitPaths=(type)=>Core.filterFeedOptions(["overview.tags","overview.client","network.ipv4_addresses","network.asn","domains.domain_name","ports","loot:username","loot:password"].map((item)=>({path:item})),type,FIT_CATALOG).map((option)=>option.path)
eq("feed fit: a path element reads no profile field",fitPaths("path"),[])
eq("feed fit: an interface element reads no profile field",fitPaths("interface"),[])
eq("feed fit: text takes plain text fields and user names",fitPaths("text"),["overview.tags","overview.client","domains.domain_name","loot:username"])
eq("feed fit: ipv4, domain, port and secret",[fitPaths("ipv4"),fitPaths("domain"),fitPaths("port"),fitPaths("secret")],[["network.ipv4_addresses"],["domains.domain_name"],["ports"],["loot:password"]])
eq("feed fit: no catalog keeps the options",Core.filterFeedOptions([{path:"overview.tags"}],"path",null).length,1)
eq("separators",[Core.separatorChoice(","),Core.separatorChoice("\n"),Core.separatorChoice("\\n"),Core.separatorChoice(";"),Core.separatorFrom("space",""),Core.separatorFrom("custom",";;")],["comma","newline","newline","custom"," ",";;"])
eq("separator errors",[Core.separatorError(""),Core.separatorError("123456789"),Core.separatorError(",")].map(Boolean),[true,true,false])
const start=[{id:"c_1",value:"/a",label:"",hidden:false,builtin:true},{id:"c_2",value:"/b",label:"",hidden:false,builtin:false}]
const added=Core.addChoices(start,["/c","/A","/b","x\ny",""],"path")
eq("add choices dedupes and validates",[added.added.map((choice)=>choice.value),added.duplicates,added.invalid.length,added.choices.length],[["/c","/A"],["/b"],2,4])
check("new choice ids",/^c_[0-9a-f]{12}$/.test(added.added[0].id),added.added[0].id)
const full=Core.addChoices(Array.from({length:Core.CHOICES_MAX},(item,index)=>({id:"c"+index,value:"/v"+index,label:""})),["/new"],"path")
eq("choices limit",[full.added.length,full.over],[0,["/new"]])
eq("move choice",[Core.moveChoice(start,0,1).map((choice)=>choice.id),Core.moveChoice(start,0,-1).map((choice)=>choice.id)],[["c_2","c_1"],["c_1","c_2"]])
eq("remove keeps built-in choices",[Core.removeChoice(start,0).length,Core.removeChoice(start,1).length],[2,1])
eq("hide and sort",[Core.toggleChoiceHidden(start,1)[1].hidden,Core.sortChoices([{value:"b"},{value:"A"}]).map((choice)=>choice.value)],[true,["A","b"]])
const draft=Core.draftFromConfig(CONFIGS.wordlist)
eq("unchanged draft has an empty patch",Core.buildPatch(CONFIGS.wordlist,draft,true),{})
draft.multi=true
draft.separator=","
draft.hidden=true
draft.value_type="text"
eq("patch holds only the changes, built-in keeps its type",Core.buildPatch(CONFIGS.wordlist,draft,true),{multi:true,separator:",",hidden:true})
const user=Core.draftFromConfig(CONFIGS.ip)
user.value_type="ipv4"
user.hidden=true
user.feeds.push("network.ipv4_addresses")
eq("user patch",Core.buildPatch(CONFIGS.ip,user,false),{feeds:["network.ipv4_addresses"],value_type:"ipv4"})
const hiddenDefault=Core.draftFromConfig(CONFIGS.wordlist)
hiddenDefault.choices=Core.toggleChoiceHidden(hiddenDefault.choices,0)
eq("hidden default is cleared",Core.cleanDefault(hiddenDefault).default_choice,"")
const errors=Core.draftErrors(Object.assign(Core.draftFromConfig(CONFIGS.wordlist),{multi:true,separator:"",choices:[{id:"",value:"",label:""}]}))
eq("draft errors",[!!errors.separator,Object.keys(errors.choices),errors.count],[true,["0"],2])
const preview=Core.draftFromConfig(CONFIGS.wordlist)
eq("preview single uses the default choice",Core.previewOf("Wordlist",preview,false),{template:"gobuster dir -u https://acme.example -w {Wordlist}",lines:["gobuster dir -u https://acme.example -w /usr/share/wordlists/rockyou.txt"],sampled:false})
const joined=Core.draftFromConfig(CONFIGS.ports)
eq("preview join and each",[Core.previewOf("Ports",joined,false).lines,Core.previewOf("Ports",Object.assign(joined,{multi_mode:"each"}),false).lines],[["nc -nv 10.0.0.5 443,80,8080"],["nc -nv 10.0.0.5 443","nc -nv 10.0.0.5 80","nc -nv 10.0.0.5 8080"]])
eq("preview masks secrets",Core.previewOf("Password",Core.draftFromConfig(CONFIGS.password),true).lines,["login --password "+Core.MASK])
eq("adopt or merge",[Core.adoptAction({name:"IP",builtin_id:"ipv4",builtin_name:"IPv4"},ROWS),Core.adoptAction({name:"Lst",builtin_id:"wordlist",builtin_name:"Wordlist"},ROWS)],["merge","adopt"])
eq("dismissed suggestions",Core.visibleSuggestions([{name:"IP",builtin_id:"ipv4"},{name:"X",builtin_id:"host"}],{"ip|ipv4":true}).map((item)=>item.name),["X"])
eq("parse result",Core.normalizeParseResult({valid:["a",{value:"b"}],invalid:["c",{input:"d",error:"bad"}],duplicates:[{value:"e"}]}),{valid:["a","b"],invalid:[{value:"c",reason:"Not valid"},{value:"d",reason:"bad"}],duplicates:["e"]})
eq("list field types",[Core.listFieldType("ipv4"),Core.listFieldType("path")],["ipv4_list",""])
eq("size classes",[1200,1000,800,600,400].map(Core.sizeClass),["xl","lg","md","sm","xs"])
}
async function tableTests(){
const page=makePage({suggestions:[{name:"IP",builtin_id:"ipv4",builtin_name:"IPv4"},{name:"Target_Port",builtin_id:"port",builtin_name:"Port"}]})
await page.run("elementsTabInit")(page.panel,page.toolbar)
await turn()
eq("boot calls",["targets.get_page_sizes","targets.key_pattern","targets.keys","targets.adopt_suggestions","profiles.catalog"].map((name)=>page.calls(name).length>0),[true,true,true,true,true])
eq("toolbar chips",page.toolbar.querySelectorAll("[data-filter]").map((chip)=>chip.textContent),["Built-in","Mine","Found","Modified","Manual","Unused"])
check("toolbar tools and add",!!page.toolbar.querySelector('[data-act="tools"]')&&!!page.toolbar.querySelector('[data-act="add"]'))
check("tools button has no native tooltip",!page.toolbar.querySelector('[data-act="tools"]').hasAttribute("title"))
eq("rows in order",page.shownRows(),["IPv4","Ports","Wordlist","Password","IP","Share","Tenant"])
eq("pager label",page.panel.querySelector(".pager-total").textContent,"7 elements")
check("built-in rows have no delete",!page.rowEl("IPv4").querySelector('[data-act="delete"]')&&!!page.rowEl("IP").querySelector('[data-act="delete"]'))
check("reset only on modified built-ins",!!page.rowEl("Ports").querySelector('[data-act="reset"]')&&!page.rowEl("IPv4").querySelector('[data-act="reset"]'))
eq("origin badges",["IPv4","Ports","IP","Tenant","Share"].map((name)=>page.rowEl(name).querySelector(".pf-el-badges").textContent),["Built-in","Built-inModified","Mine","Found","Built-inModifiedHidden"])
eq("values from text",page.rowEl("IPv4").querySelector(".pf-el-from").textContent,"Network, IPv4 addresses +1")
check("secret tag",page.rowEl("Password").querySelector(".pf-el-tag").textContent==="secret")
check("name width set",page.rowEl("IPv4").querySelector('[data-role="name"]').style["--pf-el-chars"]==="5")
const chip=(id)=>page.toolbar.querySelector(`[data-filter="${id}"]`)
chip("builtin").click()
eq("built-in filter",page.shownRows(),["IPv4","Ports","Wordlist","Password","Share"])
check("chip pressed",chip("builtin").getAttribute("aria-pressed")==="true"&&chip("builtin").classList.contains("active"))
chip("mine").click()
eq("origin chips exclusive",[page.shownRows(),chip("builtin").getAttribute("aria-pressed")],[["IP"],"false"])
chip("mine").click()
chip("modified").click()
eq("modified filter",page.shownRows(),["Ports","Share"])
chip("modified").click()
chip("manual").click()
chip("unused").click()
eq("manual and unused exclusive",[page.shownRows(),chip("manual").getAttribute("aria-pressed")],[["Wordlist","Share","Tenant"],"false"])
chip("found").click()
chip("modified").click()
check("empty filtered state",page.panel.querySelector('[data-role="empty"]').textContent.includes("No elements match")&&page.panel.querySelector("table").hidden)
page.panel.querySelector('[data-empty-act="clear"]').click()
eq("clear filters",[page.shownRows().length,chip("found").getAttribute("aria-pressed")],[7,"false"])
const search=page.toolbar.querySelector(".pf-el-search-input")
input(search,"{ip}")
eq("search",page.shownRows(),["IPv4","IP"])
check("clear button shown",!page.toolbar.querySelector('[data-act="clear-search"]').hidden)
key(search,"Escape")
eq("escape clears search",page.shownRows().length,7)
const adopt=page.panel.querySelector('[data-role="adopt"]')
eq("adopt banner",[adopt.hidden,adopt.querySelectorAll(".pf-el-adopt-item").length,adopt.querySelectorAll('[data-adopt-act="merge"]').length,adopt.querySelectorAll('[data-adopt-act="adopt"]').length],[false,2,1,1])
adopt.querySelector('[data-adopt-act="merge"]').click()
await turn()
eq("merge suggestion",page.calls("targets.bulk_rename"),[[["IPv4"],"IP"]])
adopt.querySelector('[data-adopt-act="adopt"]').click()
await turn()
eq("adopt suggestion",page.calls("targets.adopt_builtin"),[["port","Target_Port"]])
check("adopt refreshes and tells other pages",page.events.includes("adopt")&&page.events.includes("merge"),page.events)
page.panel.querySelector('[data-role="adopt"] [data-adopt-act="dismiss"]').click()
eq("dismiss hides one",page.panel.querySelectorAll('[data-role="adopt"] .pf-el-adopt-item').length,1)
const nameInput=page.rowEl("IP").querySelector('[data-role="name"]')
nameInput.focus()
check("editing hint",page.rowEl("IP").classList.contains("is-editing"))
change(nameInput,"{Target_IP}")
await turn()
eq("rename",page.calls("targets.rename_key"),[["IP","Target_IP"]])
check("rename asked",page.asked.some((text)=>text.includes("Rename {IP} to {Target_IP}")))
page.answers.push(false)
const portsName=page.rowEl("Ports").querySelector('[data-role="name"]')
change(portsName,"PortList")
await turn()
eq("declined rename puts the name back",[portsName.value,page.calls("targets.rename_key").length],["Ports",1])
const priority=page.rowEl("Tenant").querySelector('[data-role="priority"]')
change(priority,"abc")
await turn()
eq("bad priority reverts",[priority.value,page.calls("targets.set_priority").length],["9",0])
change(page.rowEl("Tenant").querySelector('[data-role="priority"]'),"7")
await turn()
eq("priority saved",page.calls("targets.set_priority"),[["Tenant",7]])
page.rowEl("Wordlist").querySelector('[data-act="step"][data-step="1"]').click()
page.runTimers()
await turn()
eq("stepper saves after a pause",page.calls("targets.set_priority").pop(),["Wordlist",3])
page.rowEl("IPv4").querySelector('[data-act="multi"][data-multi="1"]').click()
await turn()
eq("switch to multi",page.calls("targets.set_element_config"),[["IPv4",{multi:true}]])
page.rowEl("Ports").querySelector('[data-act="multi"][data-multi="0"]').click()
await turn()
check("single asks first",page.asked.some((text)=>text.includes("Switch {Ports} to a single value")))
eq("switch to single",page.calls("targets.set_element_config").pop(),["Ports",{multi:false}])
page.rowEl("Ports").querySelector('[data-act="reset"]').click()
await turn()
eq("reset row",page.calls("targets.reset_element"),[["Ports"]])
page.answers.push(true)
page.rowEl("Target_IP").querySelector('[data-act="delete"]').click()
await turn()
check("linked element shows usage",page.asked.some((text)=>text.includes("is used in 3 places"))&&page.calls("targets.key_usage").length===1,page.asked)
check("usage card",page.top().body.textContent.includes("nmap {IP}"))
page.top().close("action")
page.rowEl("Tenant").querySelector('[data-act="delete"]').click()
await turn()
eq("remove unused",page.calls("targets.remove_key"),[["Tenant"]])
check("removed row is gone",!page.rowEl("Tenant"))
check("show key",page.run("elementsTabShowKey")("password")&&page.rowEl("Password").classList.contains("is-found"))
chip("found").click()
check("show key clears filters",page.run("elementsTabShowKey")("IPv4")&&chip("found").getAttribute("aria-pressed")==="false")
check("show key unknown",page.run("elementsTabShowKey")("Nope")===false)
const sizeSelect=page.panel.querySelector(".pager-size-select")
change(sizeSelect,"50")
await turn()
eq("page size saved",page.calls("targets.set_page_size"),[["elements",50]])
}
async function toolsTests(){
const page=makePage()
await page.run("elementsTabInit")(page.panel,page.toolbar)
await turn()
const tools=page.toolbar.querySelector('[data-act="tools"]')
tools.click()
const menu=()=>doc.body.querySelector(".pf-el-menu")
check("tools menu opens",!!menu()&&tools.getAttribute("aria-expanded")==="true")
eq("menu items",menu().querySelectorAll(".pf-el-menu-item b").map((item)=>item.textContent),["Audit elements...","Merge elements...","Restore targets from before 3.0.0..."])
menu().querySelector('[data-role="pattern"]').click()
await turn()
eq("pattern toggle",page.calls("targets.set_key_pattern"),[[true]])
menu().querySelector('[data-menu="restore"]').click()
await turn()
const restore=page.top()
check("restore opens a preview card, not a blind confirm",!menu()&&!!restore&&restore.options.title==="Restore targets from before 3.0.0"&&page.asked.length===0)
eq("restore lists every profile of the copy",restore.body.querySelectorAll('[data-role="list"] input').map((item)=>item.value),["a1","a2","a3"])
check("restore states are shown",restore.body.textContent.includes("Changed since the upgrade")&&restore.body.textContent.includes("Deleted since the upgrade"),restore.body.textContent)
check("restore names are escaped",restore.body.textContent.includes("Web <01>")&&page.run("elementsTabRestoreRowHtml")({key:"k",name:"<b>x</b>",state:"deleted",before:{},now:{}}).includes("&lt;b&gt;x&lt;/b&gt;"))
check("restore counts before and now",restore.body.textContent.includes("Before 3.0.0: 3 values, 2 ports. Now: 5 values, 2 ports, named Web 01 renamed."),restore.body.textContent)
check("profiles made after the upgrade are named as kept",restore.body.textContent.includes("Made after the upgrade, kept: Made later"))
check("restore waits for a pick",restore.actions.restore.disabled===true)
const restoreBox=(key)=>restore.body.querySelectorAll('[data-role="list"] input').find((item)=>item.value===key)
restoreBox("a2").click()
eq("one unchanged profile needs no typed word",[restore.actions.restore.disabled,restore.actions.restore.label,restore.body.querySelector('[data-role="word-field"]').hidden],[false,"Restore 1",true])
restoreBox("a1").click()
eq("a changed profile asks for the typed word",[restore.actions.restore.disabled,restore.body.querySelector('[data-role="word-field"]').hidden],[true,false])
input(restore.body.querySelector('[data-role="word"]'),"restore")
check("the word unlocks the button",restore.actions.restore.disabled===false)
await page.act(restore,"restore")
await turn()
eq("restore sends the picked keys",page.calls("profiles.restore_apply"),[[["a1","a2"]]])
eq("restore result",[restore.closedWith,page.toasts.pop()[0],page.calls("targets.restore_targets_backup").length],["action","Restored 2 targets from before 3.0.0.",0])
check("restore tells other pages",page.events.includes("restore"))
tools.click()
menu().querySelector('[data-menu="restore"]').click()
await turn()
const again=page.top()
again.body.querySelector('[data-role="all"]').click()
input(again.body.querySelector('[data-role="word"]'),"RESTORE")
eq("select all restores all",again.actions.restore.label,"Restore all 3")
await page.act(again,"restore")
await turn()
eq("all is sent as all",page.calls("profiles.restore_apply")[1],["all"])
tools.click()
page.runTimers()
doc.listeners.keydown.forEach((handler)=>handler(makeEvent("keydown",{key:"Escape"})))
check("escape closes the menu",!menu())
tools.click()
menu().querySelector('[data-menu="audit"]').click()
await turn()
const audit=page.top()
eq("audit lists user elements only",audit.body.querySelectorAll('[data-role="unused"] input').map((item)=>item.value),["Tenant"])
eq("undefined placeholders",audit.body.querySelector('[data-role="undefined"]').textContent,"RHOST (2 uses)")
audit.body.querySelector('[data-role="unused-all"]').click()
audit.body.querySelector('[data-act="remove"]').click()
await turn()
eq("audit remove",page.calls("targets.remove_key"),[["Tenant"]])
audit.body.querySelector('[data-role="undefined-all"]').click()
audit.body.querySelector('[data-act="register"]').click()
await turn()
eq("audit register",page.calls("targets.add_key"),[["RHOST",0]])
check("audit status",audit.body.querySelector('[data-role="status"]').textContent==="Registered 1 element.")
audit.close("action")
tools.click()
menu().querySelector('[data-menu="merge"]').click()
const merge=page.top()
page.act(merge,"merge")
check("merge needs a choice",!merge.body.querySelector('[data-role="error"]').hidden)
merge.body.querySelectorAll('[data-role="sources"] input').filter((item)=>["IP","Share"].includes(item.value)).forEach((item)=>item.click())
merge.body.querySelector('[data-role="target"]').value="{Host_IP}"
await page.act(merge,"merge")
await turn()
eq("merge runs",page.calls("targets.bulk_rename"),[[["IP","Share"],"Host_IP"]])
check("merge card closed",merge.closedWith==="action")
page.toolbar.querySelector('[data-act="add"]').click()
const add=page.top()
check("add card",add.options.title==="Add Element"&&add.options.actions.map((action)=>action.id).join()==="cancel,setup,add")
await page.act(add,"add")
await turn()
check("add needs a name",add.body.querySelector('[data-role="error"]').textContent.includes("Enter an element name"))
add.body.querySelector('[data-role="name"]').value="ipv4"
await page.act(add,"add")
check("add refuses duplicates",add.body.querySelector('[data-role="error"]').textContent==="{ipv4} already exists.")
input(add.body.querySelector('[data-role="name"]'),"{LHOST2}")
eq("braces stripped while typing",[add.body.querySelector('[data-role="name"]').value,add.body.querySelector('[data-role="preview"]').textContent],["LHOST2","{LHOST2}"])
eq("next priority",add.body.querySelector('[data-role="priority"]').value,"6")
await page.act(add,"setup")
await turn()
eq("add element",page.calls("targets.add_key").pop(),["LHOST2",6])
check("add and set up opens the editor",page.calls("targets.element_config").pop()[0]==="LHOST2"&&page.top().options.title==="Edit element")
}
async function editorTests(){
const page=makePage()
await page.run("elementsTabInit")(page.panel,page.toolbar)
await turn()
page.rowEl("Wordlist").querySelector(".pf-el-c-type").click()
await turn()
const card=page.top()
check("row click opens the editor",card&&card.options.title==="Edit element"&&card.options.subtitle==="{Wordlist}")
eq("feed options for the type",page.calls("targets.element_feed_options"),[["path"]])
eq("editor actions",card.options.actions.map((action)=>[action.id,!!action.disabled]),[["reset",true],["cancel",false],["save",false]])
check("no backdrop close",card.options.closeOnBackdrop===false)
const body=card.body
check("built-in type is locked",!body.querySelector('[data-ed-field="value_type"]')&&body.querySelector(".pf-el-type-locked").textContent==="Word list")
eq("choices rendered",body.querySelectorAll(".pf-el-choice").length,2)
check("built-in choice has a lock and no remove",!!body.querySelector('[data-index="0"] .pf-el-choice-lock')&&!body.querySelector('[data-index="0"] [data-ed-act="choice-remove"]')&&!!body.querySelector('[data-index="1"] [data-ed-act="choice-remove"]'))
check("default radio",body.querySelector('[data-index="0"] [data-ed-field="default"]').checked)
check("collect note",body.textContent.includes("Remember ticked"))
check("preview uses the default",body.querySelector(".pf-el-preview-line").textContent.endsWith("rockyou.txt"))
check("no feeds message",body.querySelector('[data-block="feeds"]').textContent.includes("No profile field fits"))
check("hidden switch for built-ins",!!body.querySelector('[data-ed-field="hidden"]'))
check("multi options hidden",body.querySelector('[data-role="multi-options"]').hidden)
body.querySelector('[data-ed-act="multi"][data-value="1"]').click()
check("multi options shown",!body.querySelector('[data-role="multi-options"]').hidden)
change(body.querySelector('[data-ed-field="separator_choice"]'),"custom")
check("custom separator input",!body.querySelector('[data-ed-field="separator_custom"]').hidden)
input(body.querySelector('[data-ed-field="separator_custom"]'),"")
check("empty separator error",!body.querySelector('[data-role="separator-error"]').hidden)
change(body.querySelector('[data-ed-field="separator_choice"]'),"comma")
body.querySelector('[data-ed-act="mode"][data-value="join"]').click()
check("preview joins",body.querySelector(".pf-el-preview-line").textContent.includes("rockyou.txt,/opt/lists/common.txt"))
body.querySelector('[data-ed-act="choice-add"]').click()
eq("choice added",body.querySelectorAll(".pf-el-choice").length,3)
check("new choice focused",doc.activeElement===body.querySelector('[data-index="2"] [data-choice-field="value"]'))
await page.act(card,"save")
check("save blocked by an empty choice",!body.querySelector('[data-role="error"]').hidden&&page.calls("targets.set_element_config").length===0)
input(body.querySelector('[data-index="2"] [data-choice-field="value"]'),"bad\nline")
check("choice warning",body.querySelector('[data-index="2"]').classList.contains("has-warning"))
input(body.querySelector('[data-index="2"] [data-choice-field="value"]'),"/opt/lists/big.txt")
check("choice warning clears",!body.querySelector('[data-index="2"]').classList.contains("has-warning"))
key(body.querySelector('[data-index="2"] [data-choice-field="value"]'),"ArrowUp",{altKey:true})
eq("alt up moves the choice",body.querySelector('[data-index="1"] [data-choice-field="value"]').value,"/opt/lists/big.txt")
body.querySelector('[data-index="0"] [data-ed-act="choice-hide"]').click()
check("hiding the default clears it",!body.querySelector('[data-ed-field="default"]:checked'))
body.querySelector('[data-index="2"] [data-ed-field="default"]').click()
check("new default",body.querySelector('[data-index="2"] [data-ed-field="default"]').checked)
body.querySelector('[data-ed-act="choice-sort"]').click()
eq("sorted",body.querySelectorAll('[data-choice-field="value"]').map((item)=>item.value),["/opt/lists/big.txt","/opt/lists/common.txt","/usr/share/wordlists/rockyou.txt"])
body.querySelector('[data-ed-field="hidden"]').click()
check("hidden badge",body.querySelector(".pf-el-ed-badges").textContent.includes("Hidden"))
await page.act(card,"save")
await turn()
const saved=page.calls("targets.set_element_config")
eq("save patch keys",saved.length?Object.keys(saved[0][1]).sort():[],["choices","default_choice","hidden","multi","multi_mode","separator"])
eq("saved choices",saved.length?saved[0][1].choices.map((choice)=>[choice.value,!!choice.hidden]):[],[["/opt/lists/big.txt",false],["/opt/lists/common.txt",false],["/usr/share/wordlists/rockyou.txt",true]])
eq("saved default",saved.length?saved[0][1].default_choice:"",saved.length?saved[0][1].choices[1].id:"x")
check("editor closed and toast",card.closedWith==="action"&&page.toasts.some((toast)=>toast[0]==="Saved {Wordlist}"))
page.rowEl("IP").querySelector('[data-act="edit"]').click()
await turn()
const user=page.top()
const userBody=user.body
eq("user editor has reset",user.options.actions.map((action)=>action.id),["cancel","save"])
change(userBody.querySelector('[data-ed-field="value_type"]'),"ipv4")
await turn()
eq("type change reloads fields",page.calls("targets.element_feed_options").pop(),["ipv4"])
eq("feed groups",userBody.querySelectorAll(".pf-el-feed-group-title").map((item)=>item.textContent),["Network","Hosts"])
check("filtered feed label",userBody.querySelector('[data-block="feeds"]').textContent.includes("IPv4 addresses (Host type: Domain controller)"))
userBody.querySelector('[data-ed-field="feed"][value="network.ipv4_addresses"]').click()
eq("feed count",userBody.querySelector('[data-block="feeds"] .pf-el-count').textContent,"1 selected")
userBody.querySelector('[data-ed-act="choice-paste"]').click()
const paste=page.top()
paste.body.querySelector('[data-role="text"]').value="10.0.0.1\n10.0.0.1\nbad\n10.0.0.2"
await page.act(paste,"add")
await turn()
eq("paste uses parse_list",page.calls("profiles.parse_list"),[["ipv4_list","10.0.0.1\n10.0.0.1\nbad\n10.0.0.2"]])
eq("pasted choices",userBody.querySelectorAll('[data-choice-field="value"]').map((item)=>item.value),["10.0.0.1","10.0.0.2"])
eq("invalid lines stay",[paste.closedWith,paste.body.querySelector('[data-role="text"]').value],[null,"bad"])
check("paste message",paste.body.querySelector('[data-role="error"]').textContent.includes("1 not valid (Not an IPv4 address)"),paste.body.querySelector('[data-role="error"]').textContent)
paste.close("action")
const fileButton=userBody.querySelector('[data-ed-act="choice-file"]'),filePicker=userBody.querySelector('[data-role="choice-file"]')
check("add from file sits next to paste many",!!fileButton&&!!filePicker&&fileButton.textContent.includes("Add from file")&&filePicker.attributes.accept===".txt,.lst,.list,text/plain")
fileButton.click()
filePicker.files=[{name:"hosts.txt",size:14,text:()=>Promise.resolve("10.0.0.3\nbad")}]
change(filePicker)
await turn()
const fromFile=page.top()
eq("add from file goes through the paste path",[page.calls("profiles.parse_list").pop(),fromFile&&fromFile.options.title],[["ipv4_list","10.0.0.3\nbad"],"Paste choices"])
eq("add from file leaves the invalid lines",fromFile.body.querySelector('[data-role="text"]').value,"bad")
fromFile.close("action")
filePicker.files=[{name:"huge.txt",size:6*1024*1024,text:()=>Promise.resolve("")}]
change(filePicker)
await turn()
check("add from file refuses a big file",page.toasts.some((toast)=>toast[0]==="The file is larger than 5 MB")&&page.top()===user)
input(userBody.querySelector('[data-ed-field="name"]'),"{RHOST}")
check("preview follows the name",userBody.querySelector(".pf-el-preview-template").textContent==="nmap -sV {RHOST}")
const guard=await user.options.onBeforeClose("escape")
check("escape on a dirty editor asks",guard===true&&page.asked.pop().includes("Discard your changes"))
await page.act(user,"save")
await turn()
eq("rename then config",page.log.filter((entry)=>["targets.rename_key","targets.set_element_config"].includes(entry[0])).slice(-2).map((entry)=>[entry[0],entry[1][0]]),[["targets.rename_key","IP"],["targets.set_element_config","RHOST"]])
const userPatch=page.calls("targets.set_element_config").pop()[1]
eq("user patch",Object.keys(userPatch).sort(),["choices","feeds","value_type"])
page.rowEl("Password").querySelector('[data-act="edit"]').click()
await turn()
const secret=page.top()
const valueInput=()=>secret.body.querySelector('[data-index="0"] [data-choice-field="value"]')
check("secret choice masked",valueInput().type==="password")
check("secret preview masked",secret.body.querySelector(".pf-el-preview-line").textContent==="login --password "+Core.MASK)
secret.body.querySelector('[data-ed-act="choice-reveal"]').click()
check("reveal shows the value",valueInput().type==="text")
input(valueInput(),"Spring2027!")
page.answers.push(false)
await page.act(secret,"cancel")
check("cancel asks and keeps the card",secret.closedWith===null)
await page.act(secret,"cancel")
check("cancel discards",secret.closedWith==="action")
page.rowEl("Ports").querySelector('[data-act="edit"]').click()
await turn()
const ports=page.top()
check("port statuses block",!ports.body.querySelector('[data-block="statuses"]').hidden&&ports.body.querySelectorAll('[data-ed-field="status"]').length===2)
ports.body.querySelector('[data-ed-field="status"][value="tested"]').click()
check("reset enabled when modified",ports.options.actions[0].id==="reset"&&!ports.options.actions[0].disabled)
await page.act(ports,"reset")
await turn()
check("reset reopens the editor",ports.closedWith==="action"&&page.calls("targets.reset_element").length===1&&page.top()!==ports)
}
async function stateTests(){
const page=makePage({keysFail:true,observer:true})
await page.run("elementsTabInit")(page.panel,page.toolbar)
await turn()
check("load error state",page.panel.querySelector('[data-role="empty"]').textContent.includes("Could not load the elements")&&!!page.panel.querySelector('[data-empty-act="retry"]'))
page.keysFail=false
page.panel.querySelector('[data-empty-act="retry"]').click()
await turn()
eq("retry loads",page.shownRows().length,7)
const observer=page.observers[0]
observer.handler([{contentRect:{width:500}}])
eq("size class",page.panel.getAttribute("data-pf-size"),"xs")
observer.handler([{contentRect:{width:1300}}])
eq("size class wide",page.panel.getAttribute("data-pf-size"),"xl")
const empty=makePage({rows:[]})
await empty.run("elementsTabInit")(empty.panel,empty.toolbar)
await turn()
check("empty state",empty.panel.querySelector('[data-role="empty"]').textContent.includes("No elements yet"))
empty.panel.querySelector('[data-empty-act="add"]').click()
check("empty add opens the card",empty.top()&&empty.top().options.title==="Add Element")
}
function styleTests(){
const files=[["UI","js","pages","elements_tab_core.js"],["UI","js","pages","elements_tab.js"],["UI","js","pages","elements_tab_tools.js"],["UI","js","pages","elements_tab_editor.js"],["UI","css","pages","elements_tab.css"],["UI","css","pages","elements_tab_editor.css"],["tests","js","elements_tab.js"]]
files.forEach((file)=>{
const name=file.join("/")
const text=read(...file)
check(name+": LF only",!text.includes("\r"))
check(name+": no blank lines",!/\n\s*\n/.test(text))
check(name+": no comments",!/^\s*\/\/|\/\*/m.test(text.replace(/"[^"\n]*"|'[^'\n]*'|`[^`]*`/g,"\"\"")))
check(name+": no em or en dash",!/[\u2013\u2014]/.test(text))
if(!name.startsWith("tests"))check(name+": no browser storage",!/localStorage|sessionStorage/.test(text))
})
;[["UI","js","pages","elements_tab.js"],["UI","js","pages","elements_tab_tools.js"],["UI","js","pages","elements_tab_editor.js"]].forEach((file)=>{
const text=read(...file)
check(file.join("/")+": no inline style or handlers",!/\sstyle="|\son[a-z]+="/.test(text))
check(file.join("/")+": no openModal for new cards",!/openModal\(/.test(text))
check(file.join("/")+": under 350 lines",text.split("\n").length<=350,text.split("\n").length)
})
;[["UI","css","pages","elements_tab.css"],["UI","css","pages","elements_tab_editor.css"]].forEach((file)=>{
const name=file.join("/")
const lines=read(...file).trimEnd().split("\n")
check(name+": one rule per line",lines.every((line)=>(line.match(/\{/g)||[]).length===1&&line.endsWith("}")&&(line.match(/\}/g)||[]).length===1),lines.find((line)=>(line.match(/\{/g)||[]).length!==1))
check(name+": no colour literals",!lines.some((line)=>/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/.test(line)))
check(name+": WebKitGTK safe",!lines.some((line)=>/:has\(|@container|color-mix\(|subgrid|content-visibility|backdrop-filter/.test(line)))
check(name+": under 120 rules",lines.length<=120,lines.length)
})
}
;(async()=>{
await coreTests()
await tableTests()
await toolsTests()
await editorTests()
await stateTests()
styleTests()
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
