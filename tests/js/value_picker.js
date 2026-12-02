const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" -> "+detail))}}
const eq=(name,got,want)=>check(name,JSON.stringify(got)===JSON.stringify(want),JSON.stringify(got)+" wanted "+JSON.stringify(want))
const turn=async()=>{for(let count=0;count<30;count++)await new Promise((resolve)=>setImmediate(resolve))}
const decode=(text)=>text.replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,"&")
const VOID=new Set(["INPUT","BR","IMG","HR"])
class FakeNode{
constructor(tag){this.tagName=tag?tag.toUpperCase():"";this.attributes={};this.children=[];this.parentNode=null;this.listeners={};this.text=""}
get className(){return this.attributes.class||""}
set className(value){this.attributes.class=String(value)}
get classList(){
const node=this,list=()=>node.className.split(/\s+/).filter(Boolean)
return {contains:(name)=>list().includes(name),add:(...names)=>{node.className=Array.from(new Set(list().concat(names))).join(" ")},remove:(...names)=>{node.className=list().filter((name)=>!names.includes(name)).join(" ")},toggle:(name,on)=>{const want=on===undefined?!list().includes(name):!!on;if(want)node.classList.add(name);else node.classList.remove(name);return want}}
}
get dataset(){const node=this,key=(name)=>"data-"+String(name).replace(/[A-Z]/g,(letter)=>"-"+letter.toLowerCase());return new Proxy({},{get:(target,name)=>node.attributes[key(name)],set:(target,name,value)=>{node.attributes[key(name)]=String(value);return true}})}
get id(){return this.attributes.id||""}
get type(){return this.attributes.type||""}
get options(){return this.querySelectorAll("option")}
get value(){
if(this.tagName==="SELECT"){const options=this.options;const chosen=options.find((option)=>"selected" in option.attributes)||options[0];return chosen?chosen.attributes.value||"":""}
return this.valueState!==undefined?this.valueState:this.attributes.value||""
}
set value(value){
if(this.tagName==="SELECT"){this.options.forEach((option)=>{if(option.attributes.value===String(value))option.attributes.selected="";else delete option.attributes.selected});return}
this.valueState=String(value)
}
get checked(){return this.checkedState!==undefined?this.checkedState:"checked" in this.attributes}
set checked(value){this.checkedState=!!value}
get disabled(){return this.disabledState!==undefined?this.disabledState:"disabled" in this.attributes}
set disabled(value){this.disabledState=!!value}
get textContent(){return this.tagName===""?this.text:this.children.map((child)=>child.textContent).join("")}
set textContent(value){this.children=[];if(String(value)!==""){const text=new FakeNode("");text.text=String(value);text.parentNode=this;this.children.push(text)}}
set innerHTML(html){this.children=[];parse(this,String(html))}
get firstChild(){return this.children[0]||null}
get nextElementSibling(){if(!this.parentNode)return null;const siblings=this.parentNode.children.filter((child)=>child.tagName);return siblings[siblings.indexOf(this)+1]||null}
setAttribute(name,value){this.attributes[name]=String(value)}
getAttribute(name){return name in this.attributes?this.attributes[name]:null}
removeAttribute(name){delete this.attributes[name]}
appendChild(node){node.parentNode=this;this.children.push(node);return node}
insertBefore(node,before){node.parentNode=this;const at=before?this.children.indexOf(before):-1;if(at<0)this.children.push(node);else this.children.splice(at,0,node);return node}
addEventListener(type,listener){(this.listeners[type]=this.listeners[type]||[]).push(listener)}
dispatch(type,extra){
const event=Object.assign({type,target:this,defaultPrevented:false,preventDefault(){event.defaultPrevented=true},stopPropagation(){}},extra||{})
let node=this
while(node){(node.listeners[type]||[]).forEach((listener)=>listener(event));node=node.parentNode}
return event
}
top(){let node=this;while(node.parentNode)node=node.parentNode;return node}
click(){
if(this.tagName==="INPUT"&&this.type==="checkbox")this.checked=!this.checked
if(this.tagName==="INPUT"&&this.type==="radio"){this.top().querySelectorAll("input").forEach((other)=>{if(other.type==="radio"&&other.attributes.name===this.attributes.name)other.checked=false});this.checked=true}
this.dispatch("click")
if(this.tagName==="INPUT")this.dispatch("change")
}
focus(){global.document.activeElement=this}
scrollIntoView(){}
closest(selector){let node=this;while(node&&node.tagName){if(matches(node,selector))return node;node=node.parentNode}return null}
querySelectorAll(selector){const out=[];const walk=(node)=>node.children.forEach((child)=>{if(child.tagName&&matches(child,selector))out.push(child);walk(child)});walk(this);return out}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
}
function compound(node,text){
const parts=text.match(/^[a-zA-Z]+|\.[\w-]+|#[\w-]+|\[[^\]]+\]|:[\w-]+/g)||[]
return parts.every((part)=>{
if(part[0]===".")return node.classList.contains(part.slice(1))
if(part[0]==="#")return node.id===part.slice(1)
if(part[0]===":")return part===":checked"?!!node.checked:false
if(part[0]==="["){const found=/^\[([\w-]+)(?:="([^"]*)")?\]$/.exec(part);return found[2]===undefined?found[1] in node.attributes:node.attributes[found[1]]===found[2]}
return node.tagName===part.toUpperCase()
})
}
function matches(node,selector){
return selector.split(",").some((one)=>{
const steps=one.trim().split(/\s+/)
if(!compound(node,steps[steps.length-1]))return false
let at=node.parentNode
for(let index=steps.length-2;index>=0;index--){while(at&&at.tagName&&!compound(at,steps[index]))at=at.parentNode;if(!at||!at.tagName)return false;at=at.parentNode}
return true
})
}
function parse(parent,html){
const tokens=/<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)((?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*\/?>|([^<]+)/g
let current=parent,match
while((match=tokens.exec(html))){
if(match[1]){if(current!==parent)current=current.parentNode;continue}
if(match[4]!==undefined){const text=new FakeNode("");text.text=decode(match[4]);current.appendChild(text);continue}
const node=new FakeNode(match[2])
const attributes=/([^\s=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g
let found
while((found=attributes.exec(match[3]||"")))node.attributes[found[1]]=decode(found[2]!==undefined?found[2]:found[3]!==undefined?found[3]:found[4]!==undefined?found[4]:"")
current.appendChild(node)
if(!VOID.has(node.tagName))current=node
}
}
global.document={createElement:(tag)=>new FakeNode(tag),activeElement:null,documentElement:{classList:{add(){}}},dispatchEvent:(event)=>events.push(event.type),getElementById:()=>null}
global.CustomEvent=class{constructor(type,init){this.type=type;this.detail=init&&init.detail}}
const events=[],calls=[],toasts=[],cards=[],forms=[],confirms=[]
let server={}
const api={
profiles:{
run_candidates:(texts,targetId)=>{calls.push(["run_candidates",texts,targetId]);if(server.fail)return Promise.reject(new Error("bridge method missing"));return Promise.resolve(JSON.parse(JSON.stringify(typeof server.data==="function"?server.data(targetId):server.data)))},
add_element_value:(targetId,element,value,remember)=>{calls.push(["add_element_value",targetId,element,value,remember]);if(server.refuse)return Promise.reject(new Error(server.refuse));return Promise.resolve({path:"element:"+element,candidate_id:"c_new_"+value})},
set_default:(targetId,element,ids)=>{calls.push(["set_default",targetId,element,ids]);return Promise.resolve({})},
set_live:(targetId)=>{calls.push(["set_live",targetId]);return Promise.resolve([])},
set_last_used:(targetId,element,ids)=>{calls.push(["set_last_used",targetId,element,ids]);return Promise.resolve({})}},
search:{live_target:()=>{calls.push(["live_target"]);return Promise.resolve(server.live||{name:"",map:{},names:[]})}}}
global.window={pywebview:{api},addEventListener(){}}
vm.runInThisContext(read("UI","js","bridge.js"))
global.showToast=(text,kind)=>toasts.push([text,kind||""])
global.appConfirm=(text)=>{confirms.push(text);return Promise.resolve(true)}
global.profilesOpenForm=(targetId,options)=>forms.push([targetId,options])
global.LoyaProfileCard={open(options){
const card={options,body:options.body,foot:new FakeNode("div"),busy:false,actions:{},closed:"",title:options.title,
close(reason){if(card.closed)return;card.closed=reason;if(options.onClose)options.onClose(reason)},
setBusy(flag){card.busy=!!flag},setAction(id,patch){card.actions[id]=Object.assign({},card.actions[id],patch)},setTitle(text){card.title=text},
act(id){return options.onAction(id,card)}}
cards.push(card)
return card
},top:()=>cards[cards.length-1]||null,closeAll(){}}
global.LoyaElements=require("../../UI/js/components/elements.js")
const Model=require("../../UI/js/components/value-picker-model.js")
const Picker=require("../../UI/js/components/value-picker.js")
const clone=(value)=>JSON.parse(JSON.stringify(value))
const IPV4={name:"IPv4",lower:"ipv4",builtin_id:"ipv4",value_type:"ipv4",multi:false,multi_mode:"each",separator:" ",secret:false,collect_choices:false,default_ids:[],steps:[],candidates:[{id:"c_a",value:"10.0.0.5",display:"10.0.0.5",origin:"record",record_id:"r_web",record_title:"web01",source:"nmap",host_id:""},{id:"c_b",value:"10.0.0.6",display:"10.0.0.6",origin:"record",record_id:"r_db",record_title:"db01",source:"nmap"},{id:"c_c",value:"10.0.0.7",display:"10.0.0.7",origin:"field",source:"manual"}]}
const PORT={name:"Port",lower:"port",builtin_id:"port",value_type:"port",multi:false,multi_mode:"each",separator:",",default_ids:["p_2"],candidates:[{id:"p_2",value:"443",display:"443/tcp https on 10.0.0.5",origin:"port",host_id:"r_web",source:"nmap"},{id:"p_1",value:"22",display:"22/tcp ssh on 10.0.0.6",origin:"port",host_id:"r_db",source:"nmap"}]}
const PORTS={name:"Ports",lower:"ports",builtin_id:"ports",value_type:"port",multi:true,multi_mode:"join",separator:",",default_ids:["p_1","p_2"],candidates:[{id:"p_1",value:"22",origin:"port"},{id:"p_2",value:"443",origin:"port"},{id:"p_3",value:"8080",origin:"port"}]}
const WORDLIST={name:"Wordlist",lower:"wordlist",builtin_id:"wordlist",value_type:"path",multi:false,collect_choices:true,default_ids:[],candidates:[{id:"c_w",value:"/usr/share/wordlists/rockyou.txt",display:"/usr/share/wordlists/rockyou.txt",origin:"choice",is_default:true},{id:"c_x",value:"/tmp/small.txt",origin:"choice"}]}
const PASSWORD={name:"Password",lower:"password",builtin_id:"password",value_type:"secret",multi:false,secret:true,default_ids:[],candidates:[{id:"loot:1",value:"Winter2026!",display:"alice (password)",origin:"loot",secret:true,source:"loot"},{id:"loot:2",value:"Summer2026!",display:"Summer2026!",origin:"loot",secret:true,source:"loot"}]}
const EMPLOYEE={name:"Employee",lower:"employee",builtin_id:"employee",value_type:"text",multi:true,multi_mode:"each",separator:",",default_ids:[],candidates:[{id:"e_1",value:"Ann Lee",origin:"record"},{id:"e_2",value:"Bo Kim",origin:"record"},{id:"e_3",value:"Cy Dee",origin:"record"}]}
const TENANT={name:"Tenant",lower:"tenant",value_type:"text",multi:false,default_ids:[],candidates:[]}
const DOMAIN={name:"Domain",lower:"domain",builtin_id:"domain",value_type:"domain",multi:false,default_ids:["d_1"],candidates:[{id:"d_1",value:"acme.test",origin:"field",source:"manual"},{id:"d_2",value:"acme-corp.test",origin:"field",source:"osint"}]}
const IPV4_MULTI=Object.assign(clone(IPV4),{multi:true,multi_mode:"join",separator:","})
const PROFILES=[{target_id:"t1",name:"ACME",live:true},{target_id:"t2",name:"Beta",live:false}]
const data=(elements,profile)=>({profile:profile===null?null:profile||PROFILES[0],profiles:PROFILES,names:elements.map((element)=>element.name),elements:clone(elements),needs_card:false})
const states=(elements)=>elements.map((element)=>Model.elementState(element))
eq("states: choose, default, single from a default choice, missing, default",states([IPV4,PORT,WORDLIST,TENANT,DOMAIN]),["choose","default","single","missing","default"])
eq("states: one own value, own value beside choices, several choices without default",states([{candidates:[{id:"a",value:"1",origin:"field"}]},{candidates:[{id:"a",value:"1",origin:"field"},{id:"b",value:"2",origin:"choice"},{id:"c",value:"3",origin:"choice"}]},{candidates:[{id:"b",value:"2",origin:"choice"},{id:"c",value:"3",origin:"choice"}]}]),["single","single","choose"])
eq("states: a lone choice fills silently only when it is the default choice, like resolve._state_of",states([{candidates:[{id:"w",value:"a",origin:"choice"}]},{candidates:[{id:"w",value:"a",origin:"choice",is_default:true}]},{default_ids:["w"],candidates:[{id:"w",value:"a",origin:"choice"}]},{default_choice:"w",candidates:[{id:"w",value:"a",origin:"choice"}]},{default_ids:["gone"],candidates:[{id:"w",value:"a",origin:"choice"}]}]),["choose","single","single","single","choose"])
eq("states: the backend state wins when it is known",Model.elementState(Object.assign(clone(IPV4),{state:"single"})),"single")
eq("states: a pin that no longer exists does not count",Model.elementState(Object.assign(clone(IPV4),{default_ids:["gone"]})),"choose")
const need=(elements,options,profile)=>Picker.stateOf(data(elements,profile),options).needsCard
eq("card: opens for a choice, not for filled values",[need([IPV4,PORT]),need([PORT,WORDLIST,DOMAIN])],[true,false])
eq("card: never in command mode without a live profile, unless forced",[need([IPV4],{},null),need([IPV4],{force:true},null)],[false,true])
eq("card: forced, and never for a text without elements",[need([PORT],{force:true}),need([],{force:true})],[true,false])
eq("card: a chain opens it for a missing value and without a profile",[need([PORT,TENANT],{mode:"action_chain"}),need([PORT],{mode:"action_chain"},null),need([TENANT],{mode:"command"})],[true,true,false])
eq("card: counts",Picker.stateOf(data([IPV4,PORT,WORDLIST,TENANT])).counts,{choose:1,missing:1,filled:2})
const first=Model.initialSelections(data([IPV4,PORT,PORTS,WORDLIST,EMPLOYEE,TENANT]))
eq("start: pins, the only value and the default choice are chosen, choices wait",[first.ipv4.ids,first.port.ids,first.ports.ids,first.wordlist.ids,first.employee.ids,first.tenant.ids],[[],["p_2"],["p_1","p_2"],["c_w"],[],[]])
eq("start: modes come from the element and only one runs per value",[first.ports.mode,first.employee.mode,Model.initialSelections(data([EMPLOYEE,Object.assign(clone(EMPLOYEE),{name:"Other",lower:"other"})])).other.mode],["join","each","join"])
eq("start: no each when the caller forbids it or for flows",[Model.initialSelections(data([EMPLOYEE]),{allowEach:false}).employee.mode,Model.initialSelections(data([EMPLOYEE]),{mode:"flow"}).employee.mode],["join","join"])
eq("start: save to profile starts off, the remembered switch of the session wins",[first.ipv4.save,first.wordlist.save,first.tenant.save,Model.saveDefault({lower:"ipv4"},{ipv4:true}),Model.saveDefault({lower:"ipv4"},{port:true}),Model.initialSelections(data([IPV4]),{saved:{ipv4:true}}).ipv4.save],[false,false,false,true,false,true])
eq("start: pin follows the option for elements that need a choice only",[Model.initialSelections(data([IPV4,PORT]),{pin:true}).ipv4.pin,Model.initialSelections(data([IPV4,PORT]),{pin:true}).port.pin],[true,false])
const quiet=Model.defaultResolution(data([PORT,PORTS,WORDLIST,IPV4]))
eq("no card: the map holds the single and default values",quiet.map,{port:"443",ports:"22,443",wordlist:"/usr/share/wordlists/rockyou.txt"})
eq("no card: profile and names come along",[quiet.targetId,quiet.targetName,quiet.names.length,quiet.each],["t1","ACME",4,null])
const build=(elements,selections,options)=>Model.buildResolution(data(elements),selections,options)
eq("map: a typed value wins over a picked one for a single element",build([IPV4],{ipv4:{ids:["c_a"],typed:["10.9.9.9"]}}).map,{ipv4:"10.9.9.9"})
eq("map: multi joins picked then typed values with the separator, without doubles",build([PORTS],{ports:{ids:["p_3","p_1"],typed:["22","9000"],mode:"join"}}).map,{ports:"8080,22,9000"})
const each=build([EMPLOYEE],{employee:{ids:["e_1","e_2","e_3"],typed:[],mode:"each"}})
eq("each: one loop element, the map holds the first value",[each.each,each.map.employee,each.selections.Employee.mode],[{element:"employee",values:["Ann Lee","Bo Kim","Cy Dee"]},"Ann Lee","each"])
eq("each: one value is a normal run",build([EMPLOYEE],{employee:{ids:["e_2"],mode:"each"}}).each,null)
eq("each: off when not allowed or in a flow",[build([EMPLOYEE],{employee:{ids:["e_1","e_2"],mode:"each"}},{allowEach:false}).map.employee,build([EMPLOYEE],{employee:{ids:["e_1","e_2"],mode:"each"}},{mode:"flow"}).each],["Ann Lee,Bo Kim",null])
eq("each: only the first element loops",build([EMPLOYEE,Object.assign(clone(EMPLOYEE),{name:"Other",lower:"other"})],{employee:{ids:["e_1","e_2"],mode:"each"},other:{ids:["e_1","e_3"],mode:"each"}}).map.other,"Ann Lee,Cy Dee")
eq("map: secret values are listed for hiding",build([PASSWORD],{password:{ids:["loot:1"]}}).secretValues,["Winter2026!"])
eq("map: the separator understands a new line",Model.separatorOf({separator:"\\n"})+Model.separatorOf({})+Model.separatorOf({separator:","}),"\n ,")
eq("map: chosen ids include new ones",build([IPV4],{ipv4:{ids:[],typed:["10.1.1.1"],newIds:["c_n"]}}).selections.IPv4,{ids:["c_n"],values:["10.1.1.1"],mode:"join"})
eq("expand: one filled text without a loop",Picker.expand("nmap {IPv4} {X}",{map:{ipv4:"10.0.0.5"},names:[]}).map((item)=>[item.text,item.value,item.missing]),[["nmap 10.0.0.5 {X}","",["X"]]])
eq("expand: one text per value",Picker.expand("ping {Employee} {Port}",{map:{employee:"a",port:"22"},each:{element:"employee",values:["a","b"]}}).map((item)=>item.text),["ping a 22","ping b 22"])
eq("expand: at most 64 runs",Picker.expand("x {N}",{map:{},each:{element:"n",values:Array.from({length:70},(value,index)=>String(index))}}).length,64)
const secretEach={map:{password:"s1"},each:{element:"password",values:["s1","s2"]},names:[],secretValues:["s1","s2"]}
const items=Picker.runItems("login -p {Password}",secretEach,"Login")
eq("run items: labels name the value, secrets masked in labels and shown text only",items.map((item)=>[item.label,item.command,item.shown]),[["Login ["+Model.MASK+"]","login -p s1","login -p "+Model.MASK],["Login ["+Model.MASK+"]","login -p s2","login -p "+Model.MASK]])
eq("run items: a plain run keeps the title",Picker.runItems("id",{map:{}},"Who").map((item)=>item.label),["Who"])
const steps=[{label:"Scan",command:"nmap {IPv4}"},{label:"Web",command:"curl {URL}"}]
eq("chain: steps loop value by value",Picker.expandSteps(steps,{map:{url:"http://a"},each:{element:"ipv4",values:["1.1.1.1","2.2.2.2"]}}).map((item)=>item.label+"="+item.command),["Scan [1.1.1.1]=nmap 1.1.1.1","Web [1.1.1.1]=curl http://a","Scan [2.2.2.2]=nmap 2.2.2.2","Web [2.2.2.2]=curl http://a"])
eq("chain: no loop fills each step once",Picker.expandSteps(steps,{map:{ipv4:"1.1.1.1"}}).map((item)=>item.command),["nmap 1.1.1.1","curl {URL}"])
eq("chain: at most 500 items",Picker.expandSteps([{command:"a {N}"},{command:"b {N}"},{command:"c {N}"}],{map:{},each:{element:"n",values:Array.from({length:400},(value,index)=>String(index))}}).length,498)
eq("limits: 64 for a command, 500 split over the steps for a chain",[Model.eachLimit({mode:"command"},1),Model.eachLimit({mode:"action_chain"},4)],[64,125])
eq("steps: numbers of the steps that use an element",Model.stepsUsing(["a {IPv4}","b","c {ipv4} {X}"],"ipv4"),[1,3])
const chainTexts=["nmap {IPv4}","subfinder -d {Domain}","az login --tenant {Tenant}"]
const problemsOf=(elements,selections,options,profile)=>Model.problems(data(elements,profile),selections,options,chainTexts).map((problem)=>[problem.lower,problem.blocking])
eq("problems: a choice is required, a missing value is not",problemsOf([IPV4,TENANT],{ipv4:{ids:[]},tenant:{ids:[]}}),[["ipv4",true],["tenant",false]])
eq("problems: a chain needs a profile",problemsOf([PORT],{port:{ids:["p_2"]}},{mode:"action_chain"},null),[["",true]])
eq("problems: too many values to loop",problemsOf([EMPLOYEE],{employee:{ids:[],typed:Array.from({length:200},(value,index)=>"v"+index),mode:"each"}},{mode:"action_chain"}),[["employee",true]])
eq("status: a command leaves a missing value open",Model.statusText(data([PORT,TENANT]),{port:{ids:["p_2"]},tenant:{}},{mode:"command"},["x {Port} {Tenant}"]),"{Tenant} stays open")
eq("status: a chain stops before the step that misses a value",Model.statusText(data([IPV4,DOMAIN,TENANT]),{ipv4:{ids:["c_a"]},domain:{ids:["d_1"]},tenant:{}},{mode:"action_chain"},chainTexts),"The chain stops before step 3")
eq("status: names what is still needed",Model.statusText(data([IPV4,DOMAIN]),{ipv4:{ids:[]},domain:{ids:["d_1"]}},{mode:"command"},["x"]),"Choose a value for {IPv4}")
eq("summary line",Model.summaryText(data([IPV4,PORT,WORDLIST,TENANT])),"1 element needs a choice, 2 are filled, 1 has no value")
const hostIds=Model.chosenRecordIds(data([IPV4,PORT]),{ipv4:{ids:["c_b"]}})
eq("ports: the ports of the chosen host come first",Model.orderCandidates(PORT,hostIds).map((row)=>[row.candidate.id,row.onHost]),[["p_1",true],["p_2",false]])
eq("ports: no host chosen keeps the order",Model.orderCandidates(PORT,new Set()).map((row)=>row.candidate.id),["p_2","p_1"])
eq("secrets: the label shows, a bare value is masked",[Model.displayOf(PASSWORD,PASSWORD.candidates[0]),Model.displayOf(PASSWORD,PASSWORD.candidates[1]),Picker.mask("x"),Picker.mask("")],["alice (password)",Model.MASK,Model.MASK,""])
eq("context: record title, else a different display",[Model.contextOf(IPV4,IPV4.candidates[0]),Model.contextOf(PORT,PORT.candidates[0]),Model.contextOf(IPV4,IPV4.candidates[2])],["web01","443/tcp https on 10.0.0.5",""])
const rows=(element)=>element.candidates.map((candidate)=>({candidate,onHost:false}))
eq("search: by value, context and source; secret values are not searched",[Model.filterCandidates(IPV4,rows(IPV4),"db0").length,Model.filterCandidates(IPV4,rows(IPV4),"MANUAL").length,Model.filterCandidates(PASSWORD,rows(PASSWORD),"winter").length,Model.filterCandidates(PASSWORD,rows(PASSWORD),"alice").length],[1,1,0,1])
eq("K-08 decision: pages hold 50 values and search shows from 8",[Model.PAGE_SIZE,Model.SEARCH_FROM],[50,8])
eq("pages of 50, clamped",[Model.pageOf(Array.from({length:120}),2).rows.length,Model.pageOf(Array.from({length:120}),9).page,Model.pageOf([],3).pages],[20,2,1])
const valid=(type,raw)=>Picker.validateValue(type,raw)
const cases=[["ipv4","10.0.0.5","10.0.0.5"],["ipv4","10.0.0.256",""],["ipv4","010.0.0.5",""],["ipv6","FE80::1","fe80::1"],["ipv6","fe80::1%eth0",""],["ipv6","1:2:3:4:5:6:7:8","1:2:3:4:5:6:7:8"],["ipv6","1:2:3",""],["ipv6","::ffff:10.0.0.1","::ffff:10.0.0.1"],["ip","10.1.1.1","10.1.1.1"],["ip","::1","::1"],["cidr","10.0.0.0/24","10.0.0.0/24"],["cidr","10.0.0.0/33",""],["cidr","10.0.0.1",""],["hostname","DC01.","dc01"],["hostname","bad host",""],["domain","*.Acme.Test","*.acme.test"],["domain","acme",""],["url","HTTPS://Acme.Test/Path","https://acme.test/Path"],["url","javascript://x",""],["url","acme.test",""],["email","Ann@ACME.test","Ann@acme.test"],["email","ann@",""],["port","443","443"],["port","0",""],["port","80-90","80-90"],["port","90-80",""],["interface","tun0","tun0"],["interface","eth 0",""],["path","/usr/share/x","/usr/share/x"],["text","a\nb",""],["text","  hi ","hi"],["secret","pa ss ","pa ss "],["unknown","x","x"]]
cases.forEach(([type,raw,want])=>{const got=valid(type,raw);check("validate "+type+" "+JSON.stringify(raw),want?got.value===want&&!got.error:!!got.error&&!got.value,JSON.stringify(got))})
check("validate: empty asks for a value",valid("ipv4","  ").error==="Enter a value")
const blocks=(card)=>card.body.querySelectorAll(".pf-val-block")
const blockOf=(card,lower)=>blocks(card).find((block)=>block.dataset.element===lower)
const optionsOf=(card,lower)=>blockOf(card,lower).querySelectorAll(".pf-val-options input")
const typeIn=(input,value)=>{input.value=value;input.dispatch("input")}
const reset=(value)=>{server=value;calls.length=0;toasts.length=0;cards.length=0;forms.length=0;confirms.length=0;events.length=0}
;(async()=>{
reset({data:data([PORT,WORDLIST])})
const plain=await Picker.resolveForRun("nmap -p {Port} -w {Wordlist}",{title:"Scan"})
eq("run: no card when every value is clear",[cards.length,plain.map],[0,{port:"443",wordlist:"/usr/share/wordlists/rockyou.txt"}])
eq("run: asks the bridge with the texts and the target",calls[0],["run_candidates",["nmap -p {Port} -w {Wordlist}"],""])
reset({data:data([IPV4,WORDLIST],null)})
const nobody=await Picker.resolveForRun(["nmap {IPv4} -w {Wordlist}"])
eq("run: no live profile stays as today, nothing filled and no card",[cards.length,nobody.map,nobody.targetId],[0,{},""])
reset({fail:true,live:{name:"Old",map:{ipv4:"10.0.0.9"},names:["IPv4"],target_id:"t9"}})
const old=await Picker.resolveForRun(["nmap {IPv4}"])
eq("run: without the new bridge the old live map is used",[old.map,old.targetName,old.names,calls.map((call)=>call[0])],[{ipv4:"10.0.0.9"},"Old",["IPv4"],["run_candidates","live_target"]])
reset({data:data([IPV4,PORT,WORDLIST])})
let pending=Picker.resolveForRun(["nmap -p {Port} {IPv4} -w {Wordlist}"],{title:"Scan"})
await turn()
let card=cards[0]
eq("card: command mode look",[card.options.title,card.options.size,card.options.className,card.options.icon,card.options.actions.map((action)=>action.id)],['Values for "Scan"',"md","pf-val","command-line",["fill","copy","cancel","run"]])
eq("card: the element that needs a choice comes first, filled ones are folded",blocks(card).map((block)=>block.dataset.element+":"+(block.closest(".pf-val-filled-blocks")?"folded":"open")),["ipv4:open","port:folded","wordlist:folded"])
check("card: the folded line lists the filled values",card.body.querySelector(".pf-val-filled-list").textContent.includes("{Port} 443"),card.body.querySelector(".pf-val-filled-list").textContent)
eq("card: run waits for the choice",[card.actions.run.disabled,card.foot.querySelector(".pf-val-status").textContent],[true,"Choose a value for {IPv4}"])
eq("card: options are radios with their context",optionsOf(card,"ipv4").map((input)=>input.type+":"+input.closest(".pf-val-option").querySelector(".pf-val-context").textContent),["radio:web01","radio:db01","radio:"])
eq("card: ports start pinned",optionsOf(card,"port").map((input)=>input.value+(input.checked?"*":"")),["p_2*","p_1"])
optionsOf(card,"ipv4")[1].click()
eq("card: choosing a host moves its ports first",optionsOf(card,"port").map((input)=>input.value+(input.checked?"*":"")),["p_1","p_2*"])
eq("card: run is ready",[card.actions.run.disabled,card.foot.querySelector(".pf-val-status").textContent,blockOf(card,"ipv4").querySelector(".pf-val-state").textContent],[false,"Enter to run","Chosen"])
eq("card: the preview shows the command",card.body.querySelector(".pf-val-preview-code").textContent,"nmap -p 443 10.0.0.6 -w /usr/share/wordlists/rockyou.txt")
card.act("run")
let result=await pending
eq("card: run hands back the map and the choices",[result.map,result.selections.IPv4,result.targetId,card.closed],[{ipv4:"10.0.0.6",port:"443",wordlist:"/usr/share/wordlists/rockyou.txt"},{ids:["c_b"],values:["10.0.0.6"],mode:"join"},"t1","action"])
eq("card: nothing saved when nothing was asked, only the last used value is noted",calls.filter((call)=>call[0]!=="run_candidates"),[["set_last_used","t1","IPv4",["c_b"]]])
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["nmap {IPv4}"],{title:"Scan"})
await turn()
card=cards[0]
const fresh=blockOf(card,"ipv4").querySelector('[data-role="new"]')
typeIn(fresh,"999.1.1.1")
eq("new value: a bad value is refused",[blockOf(card,"ipv4").querySelector(".pf-val-error").textContent,card.actions.run.disabled],["Not an IPv4 address",true])
optionsOf(card,"ipv4")[0].click()
typeIn(fresh,"10.9.9.9")
eq("new value: a good value replaces the picked one",[optionsOf(card,"ipv4").some((input)=>input.checked),card.actions.run.disabled,blockOf(card,"ipv4").querySelector(".pf-val-error").textContent],[false,false,""])
const pin=blockOf(card,"ipv4").querySelector('[data-flag="pin"]')
pin.click()
const saveBox=blockOf(card,"ipv4").querySelector('[data-flag="save"]')
check("new value: save to profile starts off so a one off value stays out of the profile",!saveBox.checked)
saveBox.click()
card.act("run")
result=await pending
eq("new value: saved, then pinned, before the result",calls.filter((call)=>!["run_candidates","set_last_used"].includes(call[0])),[["add_element_value","t1","IPv4","10.9.9.9",false],["set_default","t1","IPv4",["c_new_10.9.9.9"]]])
eq("new value: the result uses it",[result.map.ipv4,result.selections.IPv4.ids],["10.9.9.9",["c_new_10.9.9.9"]])
reset({data:data([IPV4]),refuse:"That value is not valid here"})
pending=Picker.resolveForRun(["nmap {IPv4}"])
await turn()
card=cards[0]
typeIn(blockOf(card,"ipv4").querySelector('[data-role="new"]'),"10.8.8.8")
await card.act("run")
await turn()
eq("save error: the card stays open with the message",[card.closed,card.busy,blockOf(card,"ipv4").querySelector(".pf-val-error").textContent],["",false,"That value is not valid here"])
card.act("cancel")
eq("cancel: nothing runs",await pending,null)
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["nmap {IPv4}"])
await turn()
cards[0].close("escape")
eq("escape: nothing runs",await pending,null)
reset({data:data([IPV4,TENANT])})
pending=Picker.resolveForRun(["x {IPv4} {Tenant}"])
await turn()
card=cards[0]
const box=optionsOf(card,"ipv4")[0]
box.dispatch("keydown",{key:"3"})
eq("keys: a number picks that value",optionsOf(card,"ipv4").map((input)=>input.checked),[false,false,true])
box.dispatch("keydown",{key:"n"})
check("keys: N goes to the new value",global.document.activeElement===blockOf(card,"ipv4").querySelector('[data-role="new"]'))
eq("keys: a missing value has Leave empty and keeps the command open",[!!blockOf(card,"tenant").querySelector('[data-act="leave"]'),card.foot.querySelector(".pf-val-status").textContent],[true,"{Tenant} stays open"])
box.dispatch("keydown",{key:"Enter"})
result=await pending
eq("keys: Enter runs when ready",[result.map,card.closed],[{ipv4:"10.0.0.7"},"action"])
reset({data:data([PASSWORD])})
pending=Picker.resolveForRun(["login {Password}"])
await turn()
card=cards[0]
const shownValues=()=>blockOf(card,"password").querySelectorAll(".pf-val-value").map((node)=>node.textContent)
eq("secrets: masked or labelled",shownValues(),["alice (password)",Model.MASK])
blockOf(card,"password").querySelectorAll('[data-act="reveal"]')[1].click()
eq("secrets: Show reveals one value",shownValues(),["alice (password)","Summer2026!"])
check("secrets: the new value field is a password field",blockOf(card,"password").querySelector('[data-role="new"]').type==="password")
optionsOf(card,"password")[0].click()
const markupOf=(node)=>node.text+Object.values(node.attributes).join(" ")+node.children.map(markupOf).join("")
const previewCode=()=>card.body.querySelector(".pf-val-preview-code")
check("secrets: the preview hides the value",previewCode().querySelector(".pf-val-secret-text").textContent===Model.MASK&&previewCode().textContent==="login "+Model.MASK+"Show",previewCode().textContent)
check("secrets: the secret is not in the preview markup",!markupOf(previewCode()).includes("Summer2026!"))
const secretListeners={}
global.document.addEventListener=(type,listener,capture)=>{secretListeners[type]={listener,capture}}
Picker.secretHtml("x",[])
check("secrets: one click listener on the document capture phase reveals values",!!secretListeners.click&&secretListeners.click.capture===true)
const secretHost=new FakeNode("div")
secretHost.innerHTML=Picker.secretHtml("login hunter2 then hunter2",["hunter2"])
const revealButtons=secretHost.querySelectorAll("[data-secret-reveal]")
eq("secrets: each secret value gets dots and its own reveal button",[secretHost.querySelectorAll(".pf-val-secret-text").map((node)=>node.textContent),revealButtons.length,markupOf(secretHost).includes("hunter2")],[[Model.MASK,Model.MASK],2,false])
let revealEvent={target:revealButtons[0],prevented:false,stopped:false,preventDefault(){revealEvent.prevented=true},stopPropagation(){revealEvent.stopped=true}}
secretListeners.click.listener(revealEvent)
eq("secrets: Show reveals only that value",[secretHost.querySelectorAll(".pf-val-secret-text").map((node)=>node.textContent),revealButtons[0].textContent,revealButtons[0].getAttribute("aria-pressed"),revealEvent.prevented&&revealEvent.stopped],[["hunter2",Model.MASK],"Hide","true",true])
secretListeners.click.listener({target:revealButtons[0],preventDefault(){},stopPropagation(){}})
eq("secrets: Hide puts the dots back",[secretHost.querySelectorAll(".pf-val-secret-text").map((node)=>node.textContent),revealButtons[0].textContent],[[Model.MASK,Model.MASK],"Show"])
eq("secrets: the longest secret wins and plain text stays escaped",Model.secretSegments("a<b> pass passw0rd",["pass","passw0rd"]),[{text:"a<b> ",secret:false},{text:"pass",secret:true},{text:" ",secret:false},{text:"passw0rd",secret:true}])
eq("secrets: secretsOf adds values of secret named elements",Model.secretsOf({map:{password:"pw1",ipv4:"10.0.0.1"},secretValues:["tok"]}).sort(),["pw1","tok"])
delete global.document.addEventListener
card.act("cancel")
await pending
reset({data:data([EMPLOYEE])})
pending=Picker.resolveForRun(["mail {Employee}"],{title:"Mail"})
await turn()
card=cards[0]
eq("multi: check boxes and a Join or Each switch",[optionsOf(card,"employee").map((input)=>input.type).join(),blockOf(card,"employee").querySelectorAll('[data-act="mode"]').map((button)=>button.dataset.mode+":"+button.getAttribute("aria-checked")).join()],["checkbox,checkbox,checkbox","join:false,each:true"])
blockOf(card,"employee").querySelector('[data-act="all"]').click()
const add=blockOf(card,"employee").querySelector('[data-role="new"]')
add.value="Di Fox"
add.dispatch("keydown",{key:"Enter"})
eq("multi: typed values become chips",blockOf(card,"employee").querySelectorAll(".pf-val-chip span").map((node)=>node.textContent),["Di Fox"])
eq("multi: each shows the runs",[card.body.querySelector(".pf-val-preview-head").textContent,blockOf(card,"employee").querySelector(".pf-val-state").textContent],["Runs 4 times","4 chosen"])
card.act("run")
result=await pending
eq("multi: one loop with every value",result.each,{element:"employee",values:["Ann Lee","Bo Kim","Cy Dee","Di Fox"]})
eq("multi: expand gives one command per value",Picker.expand("mail {Employee}",result).map((item)=>item.text),["mail Ann Lee","mail Bo Kim","mail Cy Dee","mail Di Fox"])
reset({data:data([EMPLOYEE])})
pending=Picker.resolveForRun(["mail {Employee}"],{allowEach:false})
await turn()
eq("multi: no switch when the caller cannot loop",blockOf(cards[0],"employee").querySelectorAll('[data-act="mode"]').length,0)
cards[0].act("cancel")
await pending
const CHAIN=["nmap -sV {IPv4}","subfinder -d {Domain}","az login --tenant {Tenant}","echo {Employee}"]
reset({data:data([IPV4_MULTI,DOMAIN,TENANT,EMPLOYEE])})
pending=Picker.resolveForRun(CHAIN,{title:"External recon",mode:"action_chain"})
await turn()
card=cards[0]
eq("chain: look",[card.options.title,card.options.size,card.options.className,card.options.icon,card.options.actions.map((action)=>action.id+":"+action.label)],['Run chain "External recon"',"lg","pf-val pf-val-chain","chain",["fill:Fill on profile","cancel:Cancel","run:Run chain"]])
eq("chain: order is no value, needs a choice, filled",blocks(card).map((block)=>block.dataset.element),["tenant","ipv4","employee","domain"])
eq("chain: step chips per element",blocks(card).map((block)=>block.querySelectorAll('[data-act="step"]').map((chip)=>chip.textContent).join(" ")),["3","1","4","2"])
eq("chain: summary",card.body.querySelector(".pf-val-summary").textContent,"2 elements need a choice, 1 is filled, 1 has no value")
check("chain: remember these choices is off by default",!card.body.querySelector('[data-role="pinall"]').checked&&!blockOf(card,"ipv4").querySelector('[data-flag="pin"]').checked)
eq("chain: run waits",[card.actions.run.disabled,card.foot.querySelector(".pf-val-status").textContent],[true,"2 elements still need a value"])
blockOf(card,"ipv4").querySelector('[data-act="all"]').click()
blockOf(card,"employee").querySelector('[data-act="all"]').click()
const modes=(lower)=>blockOf(card,lower).querySelectorAll('[data-act="mode"]').map((button)=>button.dataset.mode+":"+button.getAttribute("aria-checked")+(button.disabled?":off":"")).join()
eq("chain: only one loop element, the others cannot loop",[modes("ipv4"),modes("employee")],["join:true,each:false:off","join:false,each:true"])
blockOf(card,"employee").querySelector('[data-mode="join"]').click()
blockOf(card,"ipv4").querySelector('[data-mode="each"]').click()
eq("chain: the loop moves",[modes("ipv4"),modes("employee")],["join:false,each:true","join:true,each:false:off"])
const lines=card.body.querySelectorAll(".pf-val-step-line").map((line)=>line.className.split(" ")[1]+" "+line.querySelector("code").textContent)
eq("chain: steps preview with the stop",lines,["is-ready nmap -sV 10.0.0.5","is-ready subfinder -d acme.test","is-missing az login --tenant {Tenant}","is-ready echo Ann Lee,Bo Kim,Cy Dee"])
eq("chain: loop line and status",[card.body.querySelector(".pf-val-preview-head").textContent,card.foot.querySelector(".pf-val-status").textContent,card.actions.run.disabled],["Runs 3 times per step, once for each {IPv4}","The chain stops before step 3",false])
blockOf(card,"ipv4").querySelector('[data-act="step"]').click()
card.body.querySelector('[data-role="pinall"]').click()
check("chain: ticking remember marks every element that needed a choice",blockOf(card,"ipv4").querySelector('[data-flag="pin"]').checked&&blockOf(card,"employee").querySelector('[data-flag="pin"]').checked)
card.act("run")
result=await pending
eq("chain: pins are kept for the elements that needed a choice, never for the one that runs once per value",calls.filter((call)=>call[0]==="set_default"),[["set_default","t1","Employee",["e_1","e_2","e_3"]]])
eq("chain: result",[result.each,result.map.employee,result.map.domain,"tenant" in result.map],[{element:"ipv4",values:["10.0.0.5","10.0.0.6","10.0.0.7"]},"Ann Lee,Bo Kim,Cy Dee","acme.test",false])
const chainItems=Picker.expandSteps(CHAIN.map((command,index)=>({label:"Step "+(index+1),command})),result)
eq("chain: items run value by value",[chainItems.length,chainItems[0].label,chainItems[4].command],[12,"Step 1 [10.0.0.5]","nmap -sV 10.0.0.6"])
reset({data:(targetId)=>targetId?data([IPV4_MULTI,TENANT],PROFILES[1]):data([IPV4_MULTI,TENANT],null)})
pending=Picker.resolveForRun(CHAIN.slice(0,1).concat(["x {Tenant}"]),{title:"Recon",mode:"action_chain"})
await turn()
card=cards[0]
eq("chain without a profile: an empty profile choice and no blocks",[card.body.querySelector('[data-role="profile"]').value,blocks(card).length,!!card.body.querySelector(".pf-val-empty"),card.actions.run.disabled],["",0,true,true])
const select=card.body.querySelector('[data-role="profile"]')
select.value="t2"
select.dispatch("change")
await turn()
eq("chain without a profile: choosing one loads its values",[calls.filter((call)=>call[0]==="run_candidates").map((call)=>call[2]),blocks(card).length],[["","t2"],2])
const live=card.body.querySelector('[data-role="live"]')
check("chain without a profile: make it live is offered for a profile that is not live",!live.closest(".pf-val-check").classList.contains("hidden"))
live.click()
optionsOf(card,"ipv4")[0].click()
card.act("run")
result=await pending
eq("chain without a profile: made live before the result",[calls.filter((call)=>call[0]==="set_live"),events,result.targetId,result.targetName],[[["set_live","t2"]],["loya:live-target-changed"],"t2","Beta"])
reset({data:(targetId)=>data([IPV4,TENANT],targetId==="t2"?PROFILES[1]:undefined)})
pending=Picker.resolveForRun(["x {IPv4}"],{mode:"command"})
await turn()
typeIn(blockOf(cards[0],"tenant").querySelector('[data-role="new"]'),"contoso")
const switcher=cards[0].body.querySelector('[data-role="profile"]')
switcher.value="t2"
switcher.dispatch("change")
await turn()
eq("profile switch: asks before dropping typed values, then reloads",[confirms.length,calls.filter((call)=>call[0]==="run_candidates").map((call)=>call[2]),cards[0].title],[1,["","t2"],"Values for"])
cards[0].act("fill")
eq("fill on profile: closes and opens the form on the open elements",[await pending,forms],[null,[["t2",{focusElements:["IPv4","Tenant"]}]]])
reset({data:data([EMPLOYEE])})
pending=Picker.resolveForRun(["a {Employee}"],{mode:"flow"})
await turn()
eq("flow: join only, with the loop hint",[blockOf(cards[0],"employee").querySelectorAll('[data-act="mode"]').length,blockOf(cards[0],"employee").querySelector(".pf-val-hint").textContent],[0,"Use a Loop node to run per value"])
cards[0].act("cancel")
await pending
reset({data:data([IPV4,PORT])})
pending=Picker.chooseDefaults("t1",["IPv4","Port"])
await turn()
card=cards[0]
eq("choose values: a card to pin, no preview and no copy",[card.options.title,card.options.actions.map((action)=>action.id+":"+action.label),!!card.body.querySelector('[data-role="preview"]'),calls[0]],["Choose values for ACME",["cancel:Cancel","run:Save choices"],false,["run_candidates",["{IPv4} {Port}"],"t1"]])
optionsOf(card,"ipv4")[2].click()
card.act("run")
await pending
eq("choose values: the choice is pinned",calls.filter((call)=>call[0]==="set_default"),[["set_default","t1","IPv4",["c_c"]]])
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"],{force:true})
await turn()
eq("forced: the card opens even when nothing is ambiguous for a filled value",cards.length,1)
cards[0].act("cancel")
await pending
const many=Object.assign(clone(IPV4),{candidates:Array.from({length:120},(value,index)=>({id:"c"+index,value:"10.0."+Math.floor(index/250)+"."+(index%250),origin:"field",source:"nmap",record_title:"host"+index}))})
reset({data:data([many])})
pending=Picker.resolveForRun(["x {IPv4}"])
await turn()
card=cards[0]
const big=blockOf(card,"ipv4")
eq("long lists: search box, 50 per page, pager",[!!big.querySelector('[data-role="search"]'),optionsOf(card,"ipv4").length,big.querySelector(".pf-val-pager span").textContent],[true,50,"1 of 3"])
big.querySelector('[data-act="page"][data-dir="1"]').click()
eq("long lists: next page",optionsOf(card,"ipv4")[0].value,"c50")
typeIn(big.querySelector('[data-role="search"]'),"host119")
eq("long lists: search filters and goes back to page one",optionsOf(card,"ipv4").map((input)=>input.value),["c119"])
card.act("cancel")
await pending
const copied=[]
Object.defineProperty(globalThis,"navigator",{value:{clipboard:{writeText:(text)=>{copied.push(text);return Promise.resolve()}}},configurable:true,writable:true})
const unsafeCases=[["10.0.0.5",false],["web-01.acme.test",false],["pass!word",false],["",false],[null,false],[undefined,false],["a;b",true],["$(id)",true],["`id`",true],["a|b",true],["a&b",true],["x>y",true],["x<y",true],["it's",true],['say "hi"',true],["-oProxyCommand=id",true],["  -x",true],["a\nb",true],["a\tb",true],["a\u007fb",true]]
eq("unsafe: the MCP rule, shell characters, control characters or a leading dash",unsafeCases.map(([value])=>Picker.isUnsafeValue(value)),unsafeCases.map(([,want])=>want))
check("unsafe: the JS rule has the same pattern as UNSAFE_PLACEHOLDER_VALUE in search_service.py",read("Cores","Services","search_service.py").replace(/\\"/g,'"').includes('UNSAFE_PLACEHOLDER_VALUE=re.compile(r"'+Model.UNSAFE_VALUE.source+'")'),Model.UNSAFE_VALUE.source)
const SSID={name:"SSID",lower:"ssid",value_type:"text",multi:false,default_ids:[],candidates:[{id:"s_1",value:"Guest;reboot",origin:"field",source:"osint"}]}
eq("unsafe: the resolution names the elements with unsafe values",[build([SSID,PORT],{ssid:{ids:["s_1"]},port:{ids:["p_2"]}}).unsafe,Picker.unsafeNames({map:{ssid:"a;b",port:"443"}}),Picker.unsafeNames({map:{},selections:{SSID:{values:["ok"]}}})],[["SSID"],["ssid"],[]])
eq("unsafe: a multi element joined with a new line is judged by its values, not the separator",build([Object.assign(clone(PORTS),{separator:"\\n"})],{ports:{ids:["p_1","p_2"]}}).unsafe,[])
eq("unsafe: problems ask for a confirm that matches the values",[Model.problems(data([SSID]),{ssid:{ids:["s_1"]}},{mode:"command"},["x"]).map((problem)=>problem.unsafe),Model.problems(data([SSID]),{ssid:{ids:["s_1"]}},{mode:"command"},["x"],Model.unsafeSignature(data([SSID]),{ssid:{ids:["s_1"]}})).length,Model.problems(data([SSID]),{ssid:{ids:["s_1"]}},{purpose:"defaults"},["x"]).length],[[true],0,0])
eq("each single: list mode, all values, a loop",[Model.listMode(IPV4,{mode:"join"}),Model.listMode(IPV4,{mode:"each"}),Model.valuesOf(IPV4,{ids:["c_a","c_b"],typed:["10.9.9.9"],mode:"each"}),build([IPV4],{ipv4:{ids:["c_a","c_c"],typed:[],mode:"each"}}).each,build([IPV4],{ipv4:{ids:["c_a","c_c"],typed:[],mode:"join"}}).map],[false,true,["10.0.0.5","10.0.0.6","10.9.9.9"],{element:"ipv4",values:["10.0.0.5","10.0.0.7"]},{ipv4:"10.0.0.5"}])
eq("each single: the caps hold, 64 for a command and 500 items for a chain",[Model.problems(data([IPV4]),{ipv4:{ids:[],typed:Array.from({length:65},(value,index)=>"10.1.0."+index),mode:"each"}},{mode:"command"},["x {IPv4}"]).map((problem)=>problem.message),Model.problems(data([IPV4]),{ipv4:{ids:[],typed:Array.from({length:200},(value,index)=>"10.1.0."+index),mode:"each"}},{mode:"action_chain"},["a {IPv4}","b {IPv4}","c {IPv4}"]).map((problem)=>problem.blocking)],[["At most 64 values can run one per value for {IPv4}"],[true]])
const LAST=Object.assign(clone(IPV4),{last_ids:["c_b","gone"]})
eq("last used: preselected when there is no pin, a pin wins, unknown ids are dropped",[Model.initialSelections(data([LAST])).ipv4.ids,Model.initialSelections(data([Object.assign(clone(LAST),{default_ids:["c_c"]})])).ipv4.ids,Model.lastUsedIds(LAST),Model.initialSelections(data([Object.assign(clone(IPV4_MULTI),{last_ids:["c_a","c_c"]})])).ipv4.ids],[["c_b"],["c_c"],["c_b"],["c_a","c_c"]])
{
reset({data:data([IPV4,PORT])})
let pending=Picker.resolveForRun(["nmap -p {Port} {IPv4}"],{title:"Scan"})
await turn()
let card=cards[0]
const firstSave=blockOf(card,"ipv4").querySelector('[data-flag="save"]')
if(firstSave.checked)firstSave.click()
const eachBox=()=>blockOf(card,"ipv4").querySelector('[data-role="each"]')
check("each single: a single element offers Run once per value",!!eachBox()&&!eachBox().checked&&optionsOf(card,"ipv4").every((input)=>input.type==="radio"))
eachBox().click()
eq("each single: on, the values become check boxes",optionsOf(card,"ipv4").map((input)=>input.type),["checkbox","checkbox","checkbox"])
optionsOf(card,"ipv4")[0].click()
optionsOf(card,"ipv4")[2].click()
const ipNew=blockOf(card,"ipv4").querySelector('[data-role="new"]')
ipNew.value="10.9.9.9"
ipNew.dispatch("keydown",{key:"Enter"})
eq("each single: typed values become chips and the preview counts the runs",[blockOf(card,"ipv4").querySelectorAll(".pf-val-chip span").map((node)=>node.textContent),card.body.querySelector(".pf-val-preview-head").textContent,blockOf(card,"ipv4").querySelector(".pf-val-state").textContent],[["10.9.9.9"],"Runs 3 times","3 chosen"])
eachBox().click()
eq("each single: off again keeps one value",[optionsOf(card,"ipv4").map((input)=>input.type+(input.checked?"*":"")),card.body.querySelector(".pf-val-preview-code").textContent],[["radio","radio","radio"],"nmap -p 443 10.9.9.9"])
eachBox().click()
optionsOf(card,"ipv4")[0].click()
optionsOf(card,"ipv4")[1].click()
card.act("run")
let result=await pending
eq("each single: the result loops over the chosen values",[result.each,Picker.expand("nmap -p {Port} {IPv4}",result).map((item)=>item.text)],[{element:"ipv4",values:["10.0.0.5","10.0.0.6","10.9.9.9"]},["nmap -p 443 10.0.0.5","nmap -p 443 10.0.0.6","nmap -p 443 10.9.9.9"]])
eq("last used: recorded after the run with the chosen ids",calls.filter((call)=>call[0]==="set_last_used"),[["set_last_used","t1","IPv4",["c_a","c_b"]]])
for(const options of [{allowEach:false},{mode:"flow"}]){
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"],options)
await turn()
check("each single: hidden when the caller cannot loop "+JSON.stringify(options),!blockOf(cards[0],"ipv4").querySelector('[data-role="each"]'))
cards[0].act("cancel")
await pending
}
reset({data:data([IPV4,EMPLOYEE])})
pending=Picker.resolveForRun(["a {IPv4}","b {Employee}"],{title:"Loop",mode:"action_chain"})
await turn()
card=cards[0]
check("each single: in a chain the switch is off while another element loops",eachBox().disabled)
blockOf(card,"employee").querySelector('[data-mode="join"]').click()
check("each single: free again once the other element joins",!eachBox().disabled)
eachBox().click()
eq("each single: the multi element cannot loop at the same time",blockOf(card,"employee").querySelector('[data-mode="each"]').disabled,true)
card.act("cancel")
await pending
reset({data:data([LAST,PORT])})
pending=Picker.resolveForRun(["x {IPv4} {Port}"],{title:"Again"})
await turn()
card=cards[0]
const tagsOf=(lower)=>blockOf(card,lower).querySelectorAll(".pf-val-option").map((row)=>row.querySelectorAll(".pf-val-tag").map((tag)=>tag.textContent).join("+"))
eq("last used: the card still opens, the value is chosen and tagged, run is ready",[cards.length,optionsOf(card,"ipv4").map((input)=>input.checked),tagsOf("ipv4"),card.actions.run.disabled,blockOf(card,"ipv4").closest(".pf-val-filled-blocks")],[1,[false,true,false],["","Last used",""],false,null])
const askAgain=card.body.querySelector('[data-role="askagain"]'),pinAll=card.body.querySelector('[data-role="pinall"]')
pinAll.click()
askAgain.click()
eq("ask again: off by default, turning it on clears Remember",[askAgain.checked,pinAll.checked,blockOf(card,"ipv4").querySelector('[data-flag="pin"]').checked],[true,false,false])
card.act("run")
await pending
await turn()
eq("ask again: the last used value is cleared and nothing is pinned",calls.filter((call)=>call[0]!=="run_candidates"),[["set_last_used","t1","IPv4",[]]])
const lastUsed=api.profiles.set_last_used
delete api.profiles.set_last_used
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"])
await turn()
optionsOf(cards[0],"ipv4")[1].click()
cards[0].act("run")
result=await pending
await turn()
eq("last used: a bridge without set_last_used does not break the run",[result.map,toasts],[{ipv4:"10.0.0.6"},[]])
api.profiles.set_last_used=lastUsed
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"])
await turn()
let saveFlag=blockOf(cards[0],"ipv4").querySelector('[data-flag="save"]')
if(saveFlag.checked)saveFlag.click()
cards[0].act("cancel")
await pending
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"])
await turn()
saveFlag=blockOf(cards[0],"ipv4").querySelector('[data-flag="save"]')
const offAgain=!saveFlag.checked
saveFlag.click()
cards[0].act("cancel")
await pending
reset({data:data([IPV4,PORT])})
pending=Picker.resolveForRun(["x {IPv4} {Port}"])
await turn()
eq("save to profile: the last state of the switch is kept per element for the session",[offAgain,blockOf(cards[0],"ipv4").querySelector('[data-flag="save"]').checked,blockOf(cards[0],"port").querySelector('[data-flag="save"]').checked],[true,true,false])
cards[0].act("cancel")
await pending
reset({data:data([SSID,PORT])})
pending=Picker.resolveForRun(["iwconfig essid {SSID} -p {Port}"],{title:"Join"})
await turn()
card=cards[0]
eq("unsafe: a silent single value with shell characters opens the card",[cards.length,!!blockOf(card,"ssid").closest(".pf-val-filled-blocks"),!!blockOf(card,"port").closest(".pf-val-filled-blocks")],[1,false,true])
const unsafeBox=card.body.querySelector('[data-role="unsafeok"]')
eq("unsafe: tagged, warned in the block and above the preview, run waits for a confirm",[tagsOf("ssid"),blockOf(card,"ssid").querySelector(".pf-val-warning").textContent!=="",card.body.querySelector(".pf-val-unsafe-text").textContent.includes("{SSID} has shell characters"),card.body.querySelector(".pf-val-unsafe-text").textContent.includes("Guest;reboot"),card.body.querySelector('[data-role="preview"]').classList.contains("is-unsafe"),card.actions.run.disabled,card.foot.querySelector(".pf-val-status").textContent],[["Shell characters"],true,true,true,true,true,"Check the values with shell characters, then confirm them"])
await card.act("run")
eq("unsafe: Run without the confirm goes to the confirm box",[card.closed,global.document.activeElement===unsafeBox],["",true])
unsafeBox.click()
eq("unsafe: the confirm frees Run",[card.actions.run.disabled,card.foot.querySelector(".pf-val-status").textContent],[false,"Enter to run"])
card.act("run")
result=await pending
eq("unsafe: confirmed, the value runs",[result.map.ssid,result.unsafe],["Guest;reboot",["SSID"]])
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"])
await turn()
card=cards[0]
optionsOf(card,"ipv4")[0].click()
eq("unsafe: nothing to confirm for plain values",[card.body.querySelector('[data-role="unsafe"]').classList.contains("hidden"),card.actions.run.disabled],[true,false])
const TEXTUAL=Object.assign(clone(TENANT),{name:"Note",lower:"note"})
card.act("cancel")
await pending
reset({data:data([TEXTUAL])})
pending=Picker.resolveForRun(["echo {Note}"],{force:true})
await turn()
card=cards[0]
typeIn(blockOf(card,"note").querySelector('[data-role="new"]'),"x$(id)")
eq("unsafe: a typed value is flagged too",[blockOf(card,"note").classList.contains("is-unsafe"),card.actions.run.disabled],[true,true])
card.body.querySelector('[data-role="unsafeok"]').click()
typeIn(blockOf(card,"note").querySelector('[data-role="new"]'),"x`id`")
eq("unsafe: a new value needs a new confirm",[card.body.querySelector('[data-role="unsafeok"]').checked,card.actions.run.disabled],[false,true])
card.act("cancel")
await pending
reset({data:data([SSID])})
pending=Picker.chooseDefaults("t1",["SSID"])
await turn()
eq("unsafe: choosing defaults does not ask for the confirm",[!!cards[0].body.querySelector('[data-role="unsafe"]'),cards[0].actions.run.disabled],[false,false])
cards[0].act("cancel")
await pending
reset({data:data([IPV4,PORT])})
copied.length=0
pending=Picker.copyWithValues("nmap -p {Port} {IPv4}",{title:"Scan"})
await turn()
card=cards[0]
eq("copy with values: a card that copies",[card.options.title,card.options.actions.map((action)=>action.id+":"+action.label),card.foot.querySelector(".pf-val-status").textContent,!!card.body.querySelector('[data-role="askagain"]')],['Copy with values "Scan"',["fill:Fill on profile","cancel:Cancel","run:Copy"],"Choose a value for {IPv4}",false])
eachBox().click()
optionsOf(card,"ipv4")[0].click()
optionsOf(card,"ipv4")[1].click()
card.act("run")
eq("copy with values: the filled text is copied, one line per value",[await pending,copied],["nmap -p 443 10.0.0.5\nnmap -p 443 10.0.0.6",["nmap -p 443 10.0.0.5\nnmap -p 443 10.0.0.6"]])
eq("copy with values: no last used for a copy",calls.filter((call)=>call[0]==="set_last_used"),[])
reset({data:(targetId)=>targetId==="t2"?data([IPV4],PROFILES[1]):data([IPV4])})
const enhancedRoots=[]
global.uiSelectEnhanceIn=(root)=>enhancedRoots.push(root)
pending=Picker.copyWithValues("x {IPv4}")
await turn()
const copyTarget=cards[0].body.querySelector('[data-role="profile"]')
check("copy with values: the Target select is turned into a LOYA dropdown, also in the Mini window",enhancedRoots.length>0&&enhancedRoots[0].querySelector('[data-role="profile"]')===copyTarget)
copyTarget.value="t2"
copyTarget.dispatch("change")
await turn()
eq("copy with values: picking another target loads its values and keeps the card a copy card",[calls.filter((call)=>call[0]==="run_candidates").map((call)=>call[2]).pop(),cards[0].options.title,cards[0].body.querySelector('[data-role="profile"]').value],["t2","Copy with values","t2"])
delete global.uiSelectEnhanceIn
cards[0].act("cancel")
eq("copy with values: cancel copies nothing",[await pending,copied.length],[null,1])
reset({data:data([IPV4])})
pending=Picker.resolveForRun(["x {IPv4}"],{lockTarget:true,force:true,subtitle:"web"})
await turn()
check("locked target: no Target dropdown when the caller already fixed the target",!cards[0].body.querySelector('[data-role="profile"]')&&blocks(cards[0]).length===1)
cards[0].act("cancel")
await pending
reset({data:data([PORT])})
copied.length=0
pending=Picker.copyWithValues("x {Port}")
await turn()
eq("copy with values: the card opens even when every value is clear",cards.length,1)
cards[0].act("run")
eq("copy with values: clear values copy straight",await pending,"x 443")
}
const wiring=(answer)=>{
const log={picker:[],runs:[],stage:[],records:[],chain:[],toasts:[],live:0,menu:null,inputs:[],copies:[]}
const element=()=>({value:"",innerHTML:"",textContent:"",dataset:{},style:{},children:[],classList:{add(){},remove(){},toggle(){},contains:()=>false},addEventListener(){},appendChild(child){this.children.push(child)},setAttribute(){},focus(){},setSelectionRange(start,end){this.selection=[start,end]},querySelector(){return element()},querySelectorAll:()=>[]})
const input=element()
const sandbox={console,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},window:{addEventListener(){},innerWidth:1200,innerHeight:800},navigator:{clipboard:{writeText:()=>Promise.resolve()}},
document:{hidden:false,readyState:"loading",getElementById:(id)=>id==="terminalInput"?input:element(),querySelector:()=>({classList:{contains:()=>true}}),querySelectorAll:()=>[],createElement:element,addEventListener(){},body:element()},
showToast:(text)=>log.toasts.push(text),showStatusIsland(){},openModal(){},closeModal(){},openContextMenu:(items)=>{log.menu=items},appConfirm:()=>Promise.resolve(true),
notesCmdTypeBadgeHtml:()=>"",archChipHtml:()=>"",archMenuItem:()=>({label:"Archive",icon:"archive",fn(){}}),
bridgeCall:(name,args)=>{
if(name==="search.live_target"){log.live++;return Promise.resolve({name:"box",map:{ipv4:"10.0.0.5"},names:["IPv4"]})}
if(name==="terminal.chain_start"){log.chain.push(args);return Promise.resolve({chain_id:"chain1"})}
if(name==="commands.record_run"){log.records.push([args[2],args[3]]);return Promise.resolve(true)}
return Promise.resolve({})
},
LoyaValuePicker:{resolveForRun:(texts,options)=>{log.picker.push([texts,options]);return Promise.resolve(typeof answer==="function"?answer():answer)},runItems:Picker.runItems,expand:Picker.expand,isUnsafeValue:Picker.isUnsafeValue,copyWithValues:(text,options)=>{log.copies.push([text,options]);return Promise.resolve(text)}}}
vm.createContext(sandbox)
vm.runInContext(read("UI","js","components","elements.js")+"\n"+read("UI","js","components","terminal.js")+"\n"+read("UI","js","pages","snippets.js")+"\n"+read("UI","js","pages","commands.js")+"\n"+read("UI","js","pages","dashboard.js"),sandbox)
vm.runInContext("termDispatchRun=(text,meta)=>{__log.runs.push([text,meta.unresolved]);return Promise.resolve('s')};termStageCommand=(text)=>{__log.stage.push(text);return Promise.resolve(null)};termToggleJobsDrawer=()=>{};termRefreshJobs=()=>{};termStartJobsWatch=()=>{};termFindTab=()=>null;termUpdateLiveEcho=()=>{};termSuggestHide=()=>{};cmdsRenderTable=()=>{};dashRefresh=()=>{}",Object.assign(sandbox,{__log:log}))
return {log,input,run:(code)=>vm.runInContext(code,sandbox)}
}
const ROW='({id:4,src:"CommandsNotes",title:"Scan",noise_level:"normal",command:"nmap {IPv4} {Port}"})'
let world=wiring({map:{ipv4:"10.0.0.6"},names:["IPv4"],each:null,secretValues:[]})
world.run("cmdsRunInTerminal("+ROW+")")
await turn()
eq("commands: a run goes through the picker and records its map",[world.log.picker[0],world.log.runs,world.log.records,world.log.live],[[["nmap {IPv4} {Port}"],{mode:"command",title:"Scan",force:false}],[["nmap 10.0.0.6 {Port}",["Port"]]],[["nmap 10.0.0.6 {Port}",{ipv4:"10.0.0.6"}]],0])
world=wiring(null)
world.run("cmdsRunInTerminal("+ROW+")")
await turn()
eq("commands: a cancelled card runs nothing",[world.log.runs.length,world.log.records.length],[0,0])
world=wiring({map:{ipv4:"10.0.0.5"},names:[],each:{element:"ipv4",values:["10.0.0.5","10.0.0.6"]},secretValues:[]})
world.run("cmdsRunInTerminal("+ROW+")")
await turn()
eq("commands: each runs in the background runner, one item per value",[world.log.runs.length,world.log.chain.map((args)=>[args[1],args[2],args[3],args[4]])],[0,[[[{label:"Scan [10.0.0.5]",command:"nmap 10.0.0.5 {Port}",stored_command:"nmap 10.0.0.5 {Port}"},{label:"Scan [10.0.0.6]",command:"nmap 10.0.0.6 {Port}",stored_command:"nmap 10.0.0.6 {Port}"}],"continue","command","Scan"]]])
eq("commands: each value is recorded with its own map",world.log.records.map((record)=>record[1].ipv4),["10.0.0.5","10.0.0.6"])
world=wiring({map:{ipv4:"10.0.0.6"},names:[],each:null})
world.run("cmdsOpenContextMenu("+ROW+",10,10)")
const runWith=world.log.menu.find((item)=>item.label==="Run with values...")
check("commands: the row menu has Run with values...",!!runWith)
runWith.fn()
await turn()
eq("commands: Run with values... forces the card",world.log.picker[0][1].force,true)
world=wiring({map:{ipv4:"10.0.0.6"},names:[],each:null})
world.run("cmdsRunButton("+ROW+",{shiftKey:true})")
await turn()
eq("commands: typing without running cannot loop",[world.log.picker[0][1].allowEach,world.log.stage],[false,["nmap 10.0.0.6 {Port}"]])
eq("commands: open elements with several values show their count",world.run('cmdsMarkChoices("nmap {IPv4} {Port} {Password}",{port:"443",password:"x"},{ipv4:3,port:2})'),"nmap {IPv4: 3 values} 443 "+Model.MASK)
eq("commands: the card names the elements that will ask",world.run('cmdsChoiceNames(["IPv4","Port"],{ipv4:2,port:1})'),["IPv4"])
world=wiring({map:{ipv4:"10.0.0.7"},names:[],each:null})
world.run("termSuggestAccept({command:'x {IPv4} {Port}',title:'X'})")
await turn()
eq("terminal: a staged suggestion is filled through the picker without a loop",[world.log.picker[0][1].allowEach,world.input.value,world.input.selection],[false,"x 10.0.0.7 {Port}",[11,17]])
world=wiring(null)
world.input.value="kept"
world.run("termSuggestAccept({command:'x {IPv4}'})")
await turn()
eq("terminal: a cancelled card stages nothing",world.input.value,"kept")
world=wiring({map:{ipv4:"10.0.0.8"},names:[],each:null})
world.run("dashRunCommand({id:1,src:'Commands',title:'D',command:'x {IPv4}',resolved:'x {IPv4}',missing:['IPv4']},false)")
await turn()
eq("dashboard: an open element goes through the picker",[world.log.runs,world.log.records],[[["x 10.0.0.8",[]]],[["x 10.0.0.8",{ipv4:"10.0.0.8"}]]])
world=wiring({map:{ipv4:"10.0.0.5"},names:[],each:null,unsafe:[]})
world.run("dashRunCommand({id:1,src:'Commands',title:'D',command:'x {IPv4}',resolved:'x 10.0.0.5',missing:[]},false)")
await turn()
eq("dashboard: a filled command still asks the picker so an unsafe value can stop it, the text is the same",[world.log.picker.length,world.log.runs],[1,[["x 10.0.0.5",[]]]])
world=wiring({map:{},names:[],each:null})
world.run("dashRunCommand({id:1,src:'Commands',title:'D',command:'whoami',resolved:'whoami',missing:[]},false)")
await turn()
eq("dashboard: a command without elements runs as today",[world.log.picker.length,world.log.runs],[0,[["whoami",[]]]])
const asking=wiring(null)
asking.run("appConfirm=()=>{__log.toasts.push('asked');return Promise.resolve(false)}")
asking.run("termRunEach([{label:'a',command:'id',shown:'id'}],'T',{confirmMode:'always'})")
await turn()
eq("terminal: runs per value ask first when the setting says so",[asking.log.toasts,asking.log.chain.length],[["asked"],0])
world=wiring({map:{ipv4:"10.0.0.6"},names:[],each:null})
world.run("cmdsOpenContextMenu("+ROW+",10,10)")
eq("commands: Copy with values... sits after Copy Command and opens the picker for the copy",world.log.menu.map((item)=>item.label).slice(1,4),["Copy Command","Copy with values...","Copy Raw Command"])
world.log.menu.find((item)=>item.label==="Copy with values...").fn()
await turn()
eq("commands: Copy with values... hands the raw command and the title to the picker",world.log.copies,[["nmap {IPv4} {Port}",{title:"Scan"}]])
check("commands: the command card has Copy with values...",world.run("cmdsCardHtml("+ROW+")").includes('id="cmdsCardCopyValues"'))
world=wiring({map:{ipv4:"10.0.0.5"},names:[],each:{element:"ipv4",values:["10.0.0.5","10.0.0.6"]},secretValues:[]})
world.run("dashRunCommand({id:7,src:'Commands',title:'D',command:'x {IPv4}',resolved:'x {IPv4}',missing:['IPv4']},false)")
await turn()
eq("dashboard: each runs in the background runner and every value is recorded with its own map",[world.log.chain.length,world.log.records],[1,[["x 10.0.0.5",{ipv4:"10.0.0.5"}],["x 10.0.0.6",{ipv4:"10.0.0.6"}]]])
const MINI_JS=read("UI","js","windows","mini.js")
const needs=new Function("miniState",MINI_JS.split("\n").find((line)=>line.startsWith("function miniNeedsChoice("))+";return miniNeedsChoice")({liveChoices:{ipv4:2,port:1}})
eq("mini: the card is asked for only when an open element has several values",[needs(["IPv4"]),needs(["Port"]),needs([])],[true,false,false])
const miniUnsafeSource=MINI_JS.slice(MINI_JS.indexOf("function miniHasUnsafe("),MINI_JS.indexOf("function miniCopyWithValues("))
const miniUnsafe=new Function("miniState","LoyaValuePicker","LoyaElements",miniUnsafeSource+";return miniHasUnsafe")({liveMap:{ssid:"a;b",ipv4:"10.0.0.5"}},Picker,global.LoyaElements)
eq("mini: a live value with shell characters sends the run through the picker",[miniUnsafe("x {SSID}"),miniUnsafe("x {IPv4}"),miniUnsafe("whoami")],[true,false,false])
check("mini: the run goes through the picker for unsafe values, and the menu has Copy with values...",MINI_JS.includes("force||miniNeedsChoice(filled.missing)||miniHasUnsafe(raw)")&&MINI_JS.includes('label:"Copy with values...",icon:"copy",fn:()=>miniCopyWithValues(n)')&&MINI_JS.includes("LoyaValuePicker.copyWithValues(n.command||\"\",{title:n.title})"))
check("mini: Run with values... and no loop in the mini window, it has no background runner",MINI_JS.includes('label:"Run with values..."')&&/resolveForRun\(\[command\],\{title:n\.title,mode:"command",force,allowEach:false\}\)/.test(MINI_JS))
const JS=read("UI","js","components","value-picker.js"),MODEL=read("UI","js","components","value-picker-model.js"),CSS=read("UI","css","value-picker.css"),MINI=read("UI","windows","mini.html")
const files=[JS,MODEL,CSS,fs.readFileSync(__filename,"utf8")]
check("files: LF only, no dashes, no blank lines",files.every((text)=>!text.includes("\r")&&!/[\u2013\u2014]/.test(text)&&!/\n\s*\n/.test(text)))
check("files: no comments in the new code",[JS,MODEL].every((text)=>!text.split("\n").some((line)=>/^\s*\/\//.test(line)||/\/\*/.test(line))))
check("css: one rule per line",CSS.trim().split("\n").every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)))
check("css: theme variables only",!/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/.test(CSS))
check("css: nothing WebKitGTK cannot draw",!/:has\(|@container|color-mix|subgrid|content-visibility|backdrop-filter/.test(CSS))
check("js: no native tooltips, dialogs or date inputs in the card",!/\stitle=|<dialog|type="date"|type="color"|style=/.test(JS))
check("mini: loads the card shell, the model and the picker before its own code",["profile-card.css","value-picker.css"].every((name)=>MINI.indexOf(name)>0&&MINI.indexOf(name)<MINI.indexOf("glass.css"))&&MINI.indexOf("profile-card.js")<MINI.indexOf("value-picker-model.js")&&MINI.indexOf("value-picker-model.js")<MINI.indexOf("value-picker.js\"")&&MINI.indexOf("value-picker.js\"")<MINI.indexOf("windows/mini.js"))
const missingModel=new Function("module","require",JS+";return LoyaValuePicker")(undefined,undefined)
check("load: without the model the picker stays undefined so callers keep the old path",missingModel===undefined)
})().catch((error)=>check("the asynchronous checks finished",false,error&&error.stack)).then(()=>{
console.log("value_picker: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
