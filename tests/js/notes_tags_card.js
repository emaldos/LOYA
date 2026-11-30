const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const card=read("UI","js","pages","notes_tags_card.js"),notes=read("UI","js","pages","notes.js"),modal=read("UI","js","components","modal.js"),css=read("UI","css","pages","notes_tags_card.css"),notesCss=read("UI","css","pages","notes.css"),main=read("UI","windows","main.html")
const NotesPro=require(path.join(ROOT,"UI","js","pages","notes_pro_core.js"))
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
function cut(name){const start=notes.indexOf("function "+name+"("),end=notes.indexOf("\n}\n",start);if(start<0)throw new Error("notes.js has no "+name);return notes.slice(start,end+3)}
const doc={activeElement:null,listeners:{},byId:(id)=>doc.body.find((el)=>el.id===id)[0]||null}
class Element{
constructor(name){this.tagName=name.toUpperCase();this.attributes={};this.items=[];this.parentNode=null;this.listeners={};this.properties={};this.value="";this.scrollTop=0;this.clientWidth=600;this.clientHeight=900;this.offsetParent={};this.isShown=0
this.style={setProperty:(key,value)=>{this.properties[key]=value},removeProperty:(key)=>{delete this.properties[key]}}
this.classList={list:()=>(this.attributes.class||"").split(/\s+/).filter(Boolean),contains:(name)=>this.classList.list().includes(name),add:(name)=>this.classList.toggle(name,true),remove:(name)=>this.classList.toggle(name,false),toggle:(name,on)=>{const rest=this.classList.list().filter((item)=>item!==name),want=on===undefined?rest.length===this.classList.list().length:on;this.attributes.class=rest.concat(want?[name]:[]).join(" ");return want}}
this.dataset=new Proxy({},{get:(target,key)=>this.attributes["data-"+key]})}
get children(){return this.items.filter((item)=>item instanceof Element)}
get className(){return this.attributes.class||""}
set className(value){this.attributes.class=value}
get id(){return this.attributes.id||""}
set id(value){this.attributes.id=value}
get hidden(){return "hidden" in this.attributes}
set hidden(value){if(value)this.attributes.hidden="";else delete this.attributes.hidden}
get tabIndex(){return "tabindex" in this.attributes?Number(this.attributes.tabindex):/^(BUTTON|INPUT)$/.test(this.tagName)?0:-1}
set tabIndex(value){this.attributes.tabindex=String(value)}
get textContent(){return this.items.map((item)=>item instanceof Element?item.textContent:item).join("")}
set textContent(value){this.replaceChildren();if(value!=="")this.items.push(String(value))}
get isConnected(){let el=this;while(el.parentNode)el=el.parentNode;return el===doc.body}
get offsetHeight(){return 34}
get offsetTop(){
if(!this.isConnected||this.hidden)return 0
const among=this.parentNode.children.filter((el)=>!el.hidden&&(el.className||el.id)&&!el.classList.contains("notes-tags-none"))
return Math.floor(among.indexOf(this)/(this.classList.contains("notes-tags-row")?2:4))*38
}
set innerHTML(html){
this.replaceChildren()
let at=this
for(const [whole,close,name,attributes] of html.matchAll(/<(\/?)([a-z0-9]+)((?:\s+[a-z-]+(?:="[^"]*")?)*)\s*>|[^<]+/g)){
if(!name){if(whole.trim())at.items.push(whole);continue}
if(close){at=at.parentNode;continue}
const el=new Element(name)
for(const [,key,value] of (attributes||"").matchAll(/([a-z-]+)(?:="([^"]*)")?/g))el.attributes[key]=value||""
at.append(el)
if(!/^(input|img|br)$/.test(name))at=el
}
}
setAttribute(name,value){this.attributes[name]=String(value)}
getAttribute(name){return name in this.attributes?this.attributes[name]:null}
removeAttribute(name){delete this.attributes[name]}
insertBefore(el,before){el.remove();this.items.splice(before?this.items.indexOf(before):this.items.length,0,el);el.parentNode=this}
append(...list){list.forEach((el)=>this.insertBefore(el,null))}
appendChild(el){this.insertBefore(el,null);return el}
remove(){if(!this.parentNode)return;if(this.contains(doc.activeElement))doc.activeElement=doc.body;this.parentNode.items=this.parentNode.items.filter((item)=>item!==this);this.parentNode=null}
replaceChildren(...list){this.children.forEach((el)=>el.remove());this.items=[];this.append(...list)}
contains(el){while(el&&el!==this)el=el.parentNode;return el===this}
find(test){return this.children.flatMap((el)=>(test(el)?[el]:[]).concat(el.find(test)))}
matches(selector){return selector.split(",").some((one)=>one[0]==="#"?this.id===one.slice(1):one[0]==="."?this.classList.contains(one.slice(1)):one[0]==="["?one.slice(1,-1) in this.attributes:this.tagName===one.toUpperCase())}
querySelectorAll(selector){return this.find((el)=>el.matches(selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
closest(selector){let el=this;while(el&&!el.matches(selector))el=el.parentNode;return el}
addEventListener(name,listener){(this.listeners[name]=this.listeners[name]||[]).push(listener)}
fire(name,event){const e=Object.assign({type:name,target:this,detail:1,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true}},event);for(let el=this;el&&!e.stopped;el=name==="focus"?null:el.parentNode)(el.listeners[name]||[]).forEach((listener)=>listener(e));return e}
focus(){if(doc.activeElement===this||!this.isConnected)return;doc.activeElement=this;this.fire("focus")}
select(){this.selected=true}
click(){if(!this.disabled)this.fire("click",{detail:0})}
scrollIntoView(){this.isShown++}
}
doc.body=new Element("body")
Object.assign(doc,{createElement:(name)=>new Element(name),getElementById:doc.byId,contains:(el)=>doc.body.contains(el),querySelector:(selector)=>doc.body.querySelector(selector),addEventListener:(name,listener)=>{(doc.listeners[name]=doc.listeners[name]||[]).push(listener)},removeEventListener:(name,listener)=>{doc.listeners[name]=(doc.listeners[name]||[]).filter((item)=>item!==listener)}})
const settle=async()=>{for(let i=0;i<4;i++)await new Promise((resolve)=>setImmediate(resolve))}
function world(tags,picked,options){
const set=Object.assign({colors:{},fail:false,wait:null},options)
doc.body.replaceChildren();doc.listeners={};doc.activeElement=doc.body
const state={calls:[],dirty:0,toasts:[],picker:null,open:true,set}
const host=new Element("div");host.setAttribute("id","content")
host.innerHTML='<input id="notesEditorTags"><button id="notesEditorTagsBtn"></button><span id="notesEditorTagsLabel"></span>'
doc.body.append(host)
const bridgeCall=async(name,args)=>{
state.calls.push([name].concat(args||[]))
if(name==="notes.tags"){if(set.wait)await set.wait;if(set.fail)throw new Error("locked");return tags.map(([tag,count])=>({tag,count}))}
if(name==="tags.colors")return Object.assign({},set.colors)
if(name==="tags.set_color"){if(set.refuse)throw new Error("no");if(args[1])set.colors[args[0].toLowerCase()]=args[1];else delete set.colors[args[0].toLowerCase()]}
}
const popover=(anchor,colors,onPick,initial,clear)=>{const pop=new Element("div");pop.setAttribute("id","notesPopover");pop.append(new Element("button"));doc.body.append(pop);state.picker={anchor,initial,clear,pick:(hex)=>{pop.remove();onPick(hex)}}}
const source="let notesState={tagColors:"+JSON.stringify(set.colors)+",notes:[],editRun:1}\n"+["notesLoadTagColors","notesTagColor","notesSplitTags","notesEditorTagsArray","notesUpdateTagsButtonLabel","notesSetEditorTags","notesToggleEditorTag","notesHexToRgb"].map(cut).join("")+modal+"\n"+card+"\nreturn {open:notesOpenTagsPicker,set:notesSetEditorTags,state:notesState,visible:notesTagsVisible,closeModal}"
const api=new Function("document","window","bridgeCall","NotesPro","NOTES_TAG_COLOR_PRESETS","notesOpenColorPopover","notesClosePopover","notesMarkDirty","notesSameEdit","showToast","requestAnimationFrame","ResizeObserver",source)(doc,{addEventListener(){},removeEventListener(){}},bridgeCall,NotesPro,["#3b82f6"],popover,()=>{const pop=doc.byId("notesPopover");if(pop)pop.remove()},()=>{state.dirty++},(run)=>state.open&&run===api.state.editRun,(text,kind)=>state.toasts.push([text,kind]),(callback)=>callback(),class{observe(){}disconnect(){state.disconnected=true}})
api.set(picked||[])
doc.byId("notesEditorTagsBtn").focus()
api.open()
Object.assign(state,{api,
el:()=>doc.body.querySelector(".notes-tags-card"),
part:(name)=>doc.byId("notesTags"+name),
value:()=>doc.byId("notesEditorTags").value,
rows:()=>doc.body.querySelectorAll(".notes-tags-row"),
names:()=>state.rows().map((row)=>row.querySelector(".notes-tags-name").textContent),
row:(name)=>state.rows().find((row)=>row.querySelector(".notes-tags-name").textContent===name),
box:(name)=>state.row(name).querySelector(".notes-tags-main"),
chips:()=>doc.body.querySelectorAll(".notes-tags-chip").map((chip)=>chip.textContent),
type:(text)=>{state.part("Search").focus();state.part("Search").value=text;state.part("Search").fire("input")},
press:(key,more)=>{
const target=doc.activeElement,e={key,prevented:false,preventDefault(){this.prevented=true},stopPropagation(){this.halted=true}}
;(doc.listeners.keydown||[]).slice().forEach((listener)=>listener(Object.assign(e,{target})))
if(e.halted)return e
const fired=target.fire("keydown",Object.assign({key},more))
if(!fired.prevented&&doc.activeElement===target&&target.tagName==="BUTTON"&&(key==="Enter"||key===" "))target.click()
return fired
},
count:(name)=>state.calls.filter((call)=>call[0]===name).length})
return state
}
const TAGS=[["web",9],["sqli",4],["xss",12],["xss-stored",2],["Kerberos",4],["ad",0]]
async function main_(){
let w=world(TAGS,["sqli","KERBEROS"]);await settle()
check("the card is a modal dialog with a name",w.el().getAttribute("role")==="dialog"&&w.el().getAttribute("aria-modal")==="true"&&doc.byId(w.el().getAttribute("aria-labelledby")).textContent==="Tags")
eq("the header counts the selected tags",w.part("Total").textContent,"2 selected")
eq("selected first, then by use, then by name",w.names(),["Kerberos","sqli","xss","web","xss-stored","ad"])
eq("chips in the order and spelling of the note",w.chips(),["sqli","KERBEROS"])
eq("the search has the focus and says how many there are",[doc.activeElement.id,w.part("Matches").textContent],["notesTagsSearch","6 tags"])
eq("a row is a checkbox with its state and its use",[w.box("sqli").getAttribute("role"),w.box("sqli").getAttribute("aria-checked"),w.box("web").getAttribute("aria-checked"),w.box("web").getAttribute("aria-label"),w.row("xss").querySelector(".notes-tags-count").textContent],["checkbox","true","false","web, used by 9 notes","12"])
check("selected rows are marked",w.row("sqli").classList.contains("on")&&!w.row("web").classList.contains("on"))
const web=w.row("web"),order=w.names()
w.part("Scroll").scrollTop=120
w.box("web").click()
eq("a click adds the tag at the end",w.value(),"sqli,KERBEROS,web")
check("in place: same row, same order, same scroll position, focus on the row",w.row("web")===web&&JSON.stringify(w.names())===JSON.stringify(order)&&w.part("Scroll").scrollTop===120&&doc.activeElement===w.box("web"))
eq("the tags are asked for once and never again",w.count("notes.tags"),1)
eq("the state follows",[w.box("web").getAttribute("aria-checked"),w.part("Total").textContent,w.chips(),w.dirty],["true","3 selected",["sqli","KERBEROS","web"],1])
w.box("web").click()
eq("a second click removes it",[w.value(),w.box("web").getAttribute("aria-checked"),w.dirty,w.count("notes.tags")],["sqli,KERBEROS","false",2,1])
w.box("Kerberos").click()
eq("another spelling of the same tag is the same tag",w.value(),"sqli")
w.box("Kerberos").click()
eq("and comes back as the list writes it",[w.value(),doc.byId("notesEditorTagsLabel").textContent],["sqli,Kerberos","sqli, Kerberos"])
w.part("Search").focus()
w.press("Backspace");w.press("Backspace")
eq("Backspace in an empty search removes nothing",[w.value(),w.dirty],["sqli,Kerberos",4])
w.press("Enter")
eq("Enter in an empty search does nothing",[w.value(),!!w.el()],["sqli,Kerberos",true])
doc.body.querySelectorAll(".notes-tags-chip-x")[0].click()
eq("the x of a chip removes that tag and the focus goes to the next chip",[w.value(),doc.activeElement.getAttribute("aria-label"),w.box("sqli").getAttribute("aria-checked")],["Kerberos","Remove Kerberos","false"])
check("Clear all only with more than one",w.part("Clear").disabled&&w.part("Clear").classList.contains("off"))
w.box("ad").click()
check("Clear all is there with two",!w.part("Clear").disabled&&!w.part("Clear").classList.contains("off"))
w.part("Clear").click()
eq("Clear all empties the note and says so",[w.value(),w.part("Total").textContent,w.part("None").hidden,w.chips()],["","none selected",false,[]])
eq("and marks the note as changed",w.dirty,7)
w=world(TAGS,["sqli"]);await settle()
w.type("SS")
eq("the search is case insensitive, names that start with it come first",[w.names(),w.part("Matches").textContent],[["xss","xss-stored"],"2 of 6"])
w.type("xs")
check("the first tag that is not selected is the one Enter adds",w.row("xss").classList.contains("target")&&w.part("Status").textContent==="Enter adds xss")
w.press("Enter")
eq("Enter adds it and keeps the text, ready to be typed over",[w.value(),w.part("Search").value,w.part("Search").selected,w.dirty],["sqli,xss","xs",true,1])
w.type("XSS")
eq("an exact match wins",w.names()[0],"xss")
eq("the exact one, then what starts with it, then the rest, whatever is used most",w.api.visible([["a-web",9],["web-b",5],["web",1]].map(([tag,count])=>({tag,key:tag,count,on:false})),{parts:["web"],sort:"count",only:null}).map((row)=>row.tag),["web","web-b","a-web"])
w.press("Enter")
eq("Enter never removes a tag",[w.value(),w.part("Status").textContent],["sqli,xss","xss is already on this note"])
check("an exact match is not offered for creation",w.part("Create").hidden)
w.type("xss-s")
eq("a part of a name can still be a new tag",[w.part("Create").hidden,w.part("CreateText").textContent,w.part("CreateKey").textContent,w.part("Create").classList.contains("target")],[false,'Create "xss-s"',"Ctrl Enter",false])
w.press("Enter",{ctrlKey:true})
eq("Ctrl Enter creates it",w.value(),"sqli,xss,xss-s")
w.type("  New Tag ")
eq("no match: the offer is what Enter takes",[w.rows().length,w.part("Create").hidden,w.part("CreateText").textContent,w.part("CreateKey").textContent,w.part("MessageText").textContent],[0,false,'Create "New Tag"',"Enter",'No tag matches "New Tag".'])
const same=w.el()
w.press("Enter")
eq("creating adds it, empties the search and stays in the card",[w.value(),w.part("Search").value,w.el()===same,doc.activeElement.id,w.row("New Tag").querySelector(".notes-tags-count").textContent],["sqli,xss,xss-s,New Tag","",true,"notesTagsSearch","new"])
w.type("new tag")
check("it is a known tag from then on",w.part("Create").hidden&&w.names().length===1)
w.type("one, SQLI;two ,one")
eq("the separators split, repeats and known tags do not double",[w.part("CreateText").textContent,w.names()],['Add "one", "SQLI", "two"',["sqli"]])
w.press("Enter")
eq("all are added once",w.value(),"sqli,xss,xss-s,New Tag,one,two")
eq("still one request",[w.count("notes.tags"),w.count("tags.set_color")],[1,0])
w=world(TAGS,[],{colors:{web:"#ef4444",xss:"javascript:1",sqli:"#fff"}});await settle()
check("a tag colour is painted from a checked hex only",w.row("web").properties["--tag"]==="#ef4444"&&w.row("web").classList.contains("coloured")&&!w.row("xss").classList.contains("coloured")&&!("--tag" in w.row("xss").properties))
check("a very light or dark colour gets an edge",w.row("sqli").classList.contains("faint")&&!w.row("web").classList.contains("faint"))
const swatch=w.row("web").querySelector(".notes-tags-swatch")
eq("the colour button has a name of its own",swatch.getAttribute("aria-label"),"Colour of web")
w.box("web").click();swatch.click()
eq("it opens the colour picker on the tag's colour and can clear it",[w.picker.anchor===swatch,w.picker.initial,w.picker.clear],[true,"#ef4444",true])
w.picker.pick("#22c55e");await settle()
eq("the colour is stored and read back",w.calls.filter((call)=>/^tags\./.test(call[0])),[["tags.set_color","web","#22c55e"],["tags.colors"]])
eq("row and chip are repainted in place",[w.row("web").properties["--tag"],doc.body.querySelector(".notes-tags-chip").properties["--tag"],w.count("notes.tags"),w.dirty],["#22c55e","#22c55e",1,1])
swatch.click();w.picker.pick("transparent");await settle()
eq("no colour clears it",[w.calls.filter((call)=>call[0]==="tags.set_color").pop(),w.row("web").classList.contains("coloured"),"--tag" in w.row("web").properties],[["tags.set_color","web",""],false,false])
w.set.refuse=true
swatch.click();w.picker.pick("#22c55e");await settle()
eq("a colour that could not be saved is told",[w.toasts,w.row("web").classList.contains("coloured")],[[["no","error"]],false])
w.set.refuse=false
w.type("fresh");w.part("CreateColor").click();w.picker.pick("#6366f1");w.part("CreateMain").click();await settle()
eq("a new tag can be created with a colour",[w.value(),w.calls.filter((call)=>call[0]==="tags.set_color").pop(),w.row("fresh").properties["--tag"]],["web,fresh",["tags.set_color","fresh","#6366f1"],"#6366f1"])
w.type("fresh2")
check("the next one starts without a colour",!w.part("Create").classList.contains("coloured"))
w.press("Enter");await settle()
eq("and is created without one",w.calls.filter((call)=>call[0]==="tags.set_color").pop(),["tags.set_color","fresh","#6366f1"])
w=world(TAGS,[]);await settle()
w.press("ArrowDown")
check("arrow down goes from the search into the list",doc.activeElement===w.box("xss"))
eq("one row is in the tab order",w.rows().filter((row)=>row.querySelector(".notes-tags-main").tabIndex===0).length,1)
w.press("ArrowRight");check("right",doc.activeElement===w.box("web"))
w.press("ArrowDown");check("down keeps the column",doc.activeElement===w.box("sqli"),doc.activeElement.title)
w.press("ArrowLeft");check("left",doc.activeElement===w.box("Kerberos"))
w.press(" ");check("Space selects",w.value()==="Kerberos"&&doc.activeElement===w.box("Kerberos"))
w.press("Enter");check("Enter takes it back",w.value()===""&&doc.activeElement===w.box("Kerberos"))
w.press("End");check("End",doc.activeElement===w.box("ad")&&w.row("ad").isShown>0)
w.press("Home");check("Home",doc.activeElement===w.box("xss"))
w.press("Tab");check("Tab inside the card is left to the browser",doc.activeElement===w.box("xss"))
w.part("Done").focus();w.press("Tab");check("Tab on the last control goes to the first",doc.activeElement===w.part("Close"))
w.press("Tab",{shiftKey:true});check("Shift Tab on the first goes to the last",doc.activeElement===w.part("Done"))
w.box("xss").focus()
const typed=w.press("k");check("a letter goes to the search and to no page shortcut",doc.activeElement===w.part("Search")&&typed.stopped)
w.box("xss").focus()
w.press("ArrowUp");check("up from the first line goes to the search",doc.activeElement===w.part("Search"))
const sort=doc.body.querySelector(".notes-tags-sort").children
sort[1].click()
eq("sorted by name on request, shown as pressed",[w.names(),sort.map((button)=>button.getAttribute("aria-pressed")),w.count("notes.tags")],[["ad","Kerberos","sqli","web","xss","xss-stored"],["false","true"],1])
sort[0].click()
w.box("web").focus();w.press("Escape")
check("Escape closes the card and the focus goes back to the Tags field",!w.el()&&doc.activeElement.id==="notesEditorTagsBtn"&&w.disconnected)
check("nothing listens any more",!doc.listeners.keydown.length)
for(const name of ["Close","Done"]){w=world(TAGS,[]);await settle();w.part(name).click();check(name+" gives the focus back",!w.el()&&doc.activeElement.id==="notesEditorTagsBtn")}
w=world(TAGS,[]);await settle()
w.row("web").querySelector(".notes-tags-swatch").click();w.press("Escape")
check("Escape closes an open colour picker first and goes back to its button",!!w.el()&&!doc.byId("notesPopover")&&doc.activeElement===w.row("web").querySelector(".notes-tags-swatch"))
const backdrop=doc.byId("appModalBackdrop")
w.row("web").querySelector(".notes-tags-swatch").click();backdrop.fire("pointerdown");doc.byId("notesPopover").remove();backdrop.fire("mousedown")
check("a click beside that closes the colour picker keeps the card",!!w.el())
w.row("web").fire("mousedown");check("a click inside keeps it",!!w.el())
backdrop.fire("pointerdown");backdrop.fire("mousedown")
check("a click beside closes it and gives the focus back",!w.el()&&doc.activeElement.id==="notesEditorTagsBtn")
w=world(TAGS,[]);await settle()
w.open=false;w.box("web").click()
check("a note that was closed meanwhile is not changed",w.value()===""&&!w.el()&&w.dirty===0)
w=world(TAGS,[]);await settle()
w.api.state.editRun=2;w.type("brand");w.press("Enter")
check("nor is another note",w.value()===""&&!w.el())
const EVIL='<img src="x" onerror="alert(1)">',QUOTE='"] > #notesTagsDone{} \\',PROTO="__proto__"
w=world([[EVIL,1],[QUOTE,2],[PROTO,3]],[EVIL,PROTO.toUpperCase()],{colors:{}});await settle()
check("hostile names are text everywhere",w.names().includes(EVIL)&&w.chips()[0]===EVIL&&!doc.body.querySelector("img")&&w.box(EVIL).title.includes(EVIL))
w.type("<img")
check("also in the message and in the offer",w.part("CreateText").textContent==='Create "<img"'&&!doc.body.querySelector("img"))
w.type('<img src="y">')
check("also when nothing matches",w.part("MessageText").textContent.includes('<img src="y">')&&!doc.body.querySelector("img"))
w.press("Enter")
check("and when it is created",w.value().includes('<img src="y">')&&!doc.body.querySelector("img"))
w.type("");w.box(QUOTE).click()
check("names are never used as a selector or a style",w.row(QUOTE).classList.contains("on")&&!/cssText|style="/.test(card))
eq("the selectors are fixed ones",Array.from(new Set(card.match(/querySelector(All)?\([^)]*\)/g))).sort(),['querySelector("#notesTags"+name)','querySelector("button")','querySelectorAll("[data-sort]")','querySelectorAll("button,input")'])
check("and so are the names of the parts",!/[^=]\bpart\([^"]/.test(card))
check("the template has no tag in it",!/\$\{/.test(card.slice(card.indexOf("el.innerHTML=`"),card.indexOf("</div>`"))))
eq("__proto__ is a tag like any other",[w.names().includes(PROTO),w.box(PROTO).getAttribute("aria-checked")],[true,"true"])
let release
w=world(TAGS,["web"],{wait:new Promise((resolve)=>{release=resolve})});await settle()
w.type("xss");w.press("Enter")
eq("while the list loads: the chosen tags are there, Enter waits",[w.chips(),w.value(),w.part("MessageText").textContent,w.part("Create").hidden],[["web"],"web","Loading the tags...",true])
doc.body.querySelector(".notes-tags-chip-x").click();w.type("we");w.press("Enter")
eq("nothing is picked from a list that is not complete",w.value(),"")
w.api.set(["web"]);w.type("xss2");w.press("Enter");w.part("CreateMain").click()
eq("also for a name that could turn out to exist",w.value(),"web")
w.type("xss")
release();await settle()
check("the answer keeps what was typed",w.part("Search").value==="xss"&&w.names()[0]==="xss"&&w.part("Message").hidden)
w=world(TAGS,["web"],{fail:true});await settle()
check("a list that cannot be loaded says so and can be tried again",/could not be loaded/.test(w.part("MessageText").textContent)&&!w.part("Retry").hidden&&w.row("web").querySelector(".notes-tags-count").textContent==="")
w.set.fail=false;w.part("Retry").click();await settle()
check("and is there then",w.names().length===6&&w.part("Message").hidden&&w.row("web").querySelector(".notes-tags-count").textContent==="9")
w=world([],[]);await settle()
check("no tags at all: a friendly text",/No tags yet/.test(w.part("MessageText").textContent)&&!w.part("None").hidden&&w.part("Matches").textContent==="0 tags")
w=world(TAGS,["only-here"]);await settle()
eq("a tag that only this note has is listed as new",w.row("only-here").querySelector(".notes-tags-count").textContent,"new")
const many=Array.from({length:500},(x,index)=>["tag-"+index,index%7])
w=world(many,many.slice(0,20).map((item)=>item[0]));await settle()
check("500 tags: only a part is put into the page at first",w.rows().length<=100&&w.part("Matches").textContent==="500 tags",w.rows().length)
check("more chips than fit: the rest is behind one button",w.chips().length===20&&doc.body.querySelectorAll(".notes-tags-chip").filter((chip)=>!chip.hidden).length===7&&w.part("More").textContent==="+13",w.part("More").textContent)
w.part("More").click()
eq("which shows the selected ones in the list",[w.names().length,w.part("ListLabel").textContent,w.part("More").getAttribute("aria-pressed")],[20,"Selected tags","true"])
w.box("tag-3").click()
check("a tag taken off there stays in view",w.names().includes("tag-3")&&w.box("tag-3").getAttribute("aria-checked")==="false")
w.part("ShowAll").click()
w.press("ArrowDown");w.press("End")
check("End reaches the last of all 500",w.rows().length===500&&doc.activeElement===w.rows()[499].querySelector(".notes-tags-main"),w.rows().length)
const rows=many.map(([tag,count])=>({tag,count,key:tag,on:false})),began=process.hrtime.bigint()
for(let i=0;i<20;i++)w.api.visible(rows,{parts:["tag-"+i],sort:"count",only:null})
check("searching 500 tags takes no time",Number(process.hrtime.bigint()-began)/1e6<2000)
check("the old cards are gone",!/notesOpenCreateTagCard|notesTagPicker|notesNewTag/.test(notes)&&!/notes-newtag|notes-popover-item-colorbtn|notes-popover-item-row|notes-popover-actions-split/.test(notes+notesCss))
check("the Tags field opens it",/getElementById\("notesEditorTagsBtn"\)\.addEventListener\("click",notesOpenTagsPicker\)/.test(notes)&&main.indexOf("pages/notes.js")<main.indexOf("pages/notes_tags_card.js")&&main.indexOf("css/components.css")<main.indexOf("css/pages/notes_tags_card.css"))
check("what the group picker and the other pickers use is still there",[".notes-popover-item{",".notes-popover-item.active{",".notes-popover-create{",".notes-popover-item-main{",".notes-popover-item-checkbox{",".notes-popover-item-text{",".notes-picker-modal{"].every((rule)=>notesCss.includes(rule)))
check("one scroller: the card is cut, only the list scrolls",/\.notes-tags-card\{[^}]*overflow:hidden/.test(css)&&(css.match(/overflow(-y)?:auto/g)||[]).length===1&&/\.notes-tags-scroll\{[^}]*overflow-x:hidden;overflow-y:auto/.test(css))
check("no bare viewport unit, no new CSS",!/\d(vh|vw)(?!\*var\(--ui-vu\))/.test(css)&&!/:has\(|@container|color-mix|content-visibility/.test(css))
check("one rule per line and no blank line",css.split("\n").slice(0,-1).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/\n\n/.test(card)&&!/\r/.test(card+css))
}
main_().catch((error)=>check("the runner reaches its end",false,String(error&&error.stack||error))).then(()=>{
console.log("notes_tags_card: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
