const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const C=require(path.join(ROOT,"UI","js","pages","osint_core.js"))
const G=require(path.join(ROOT,"UI","js","components","osint-graph-core.js"))
const S=require(path.join(ROOT,"UI","js","components","osint-graph-studio-core.js"))
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
const HOSTILE='<img src=x onerror="alert(1)">'
const ref=(number)=>"rec:employees:r_"+String(number).padStart(12,"0")
eq("types: the picker offers every creatable type, text first, image included",[S.ogsNewTypes()[0].key,S.ogsNewTypes().some((item)=>item.key==="image"),S.ogsNewTypes().every((item)=>item.label&&item.icon&&fs.existsSync(path.join(ROOT,"Assets","icons","osint",item.icon+".svg")))],["text",true,true])
eq("types: text is a known type with its own group name",[C.oscType("text").label,C.oscType("text").plural,C.oscType("text").icon,Object.prototype.hasOwnProperty.call(G.OGC_KINDS,"text")],["Text","To sort","text",true])
eq("linked types: the fallback knows what fits a person and a domain",[S.ogsLinkedTypes(null,"person").map((item)=>item.key),S.ogsLinkedTypes(null,"domain").map((item)=>item.label)],[["account","email","phone","image","username"],["Host","Email","Subdomain"]])
eq("linked types: the answer of the service wins, bad keys are dropped, labels are kept",S.ogsLinkedTypes({types:[{key:"image",label:"Photo"},{key:"<x>",label:"bad"},{key:"image",label:"again"},"email"]},"person").map((item)=>[item.key,item.label,item.type]),[["image","Photo","image"],["email","Email","email"]])
eq("linked types: an empty answer falls back",S.ogsLinkedTypes({types:[]},"organization").map((item)=>item.key),["person","domain","account"])
eq("relations: the fallback suggests by pair and knows the direction",[S.ogsPairRelation("person","email"),S.ogsPairRelation("email","person"),S.ogsPairRelation("person","organization").suggested,S.ogsPairRelation("host","host").suggested,S.ogsPairRelation("phone","document").suggested],[{suggested:"has_email",reversed:false},{suggested:"has_email",reversed:true},"works_for","related_to","appears_in"])
const fallback=S.ogsRelations(null,"email","person")
eq("relations: without the service every relation is offered, the suggestion first and reversed when it reads the other way",[fallback.relations[0].key,fallback.suggested,fallback.reversed,fallback.fromBackend,fallback.relations.length,S.ogsRelationReversed(fallback.relations,"related_to")],["has_email","has_email",true,false,C.OSC_RELATIONS.length,false])
const answered=S.ogsRelations({relations:[{key:"works_for",label:"works for",reverse:true},{key:"same_as",label:"same as",reverse:true},{key:"BAD KEY",label:"x"},{key:"related_to",label:HOSTILE}],suggested:"works_for"},"organization","person")
eq("relations: the answer of the service is cleaned and its direction flags are kept",[answered.relations.map((item)=>item.key),answered.suggested,answered.reversed,answered.fromBackend,S.ogsRelationReversed(answered.relations,"same_as"),answered.relations[2].label===HOSTILE],[["works_for","same_as","related_to"],"works_for",true,true,false,true])
eq("relations: an unknown suggestion falls back to the first relation",S.ogsRelations({relations:[{key:"mentions",label:"mentions"}],suggested:"nonsense"},"document","person").suggested,"mentions")
eq("detail: dots far, nodes in between, cards near, fewer cards on WebKitGTK",[S.ogsLod(0.1,10,false).level,S.ogsLod(0.6,10,false).level,S.ogsLod(1.2,10,false).level,S.ogsLod(1.2,10,false).cap,S.ogsLod(1.2,10,true).cap,S.ogsLod(0.4,10,false).thumbs,S.ogsLod(0.6,10,false).thumbs,S.ogsLod(0.6,5000,false).thumbs,S.ogsLod(0.6,300,true).thumbs],["dot","node","card",S.OGS_CARD_CAP,S.OGS_CARD_CAP_WEBKIT,false,true,false,false])
check("detail: a card fits the layout cell",S.OGS_CARD_WIDTH<G.OGC_CELL_X&&S.OGS_CARD_HEIGHT<G.OGC_CELL_Y&&S.OGS_CARD_CAP_WEBKIT<S.OGS_CARD_CAP)
const person=C.oscNormalizeEntity({ref:ref(1),type:"person",label:"Jane Example",fields:{job_title:"Head of Security"},handle:"@jexample",tags:["#admin","vpn"],completeness:62.4,missing:["Phone","Source"],thumbnail:true})
const node={id:ref(1),type:"person",text:"J. E.",degree:3,loot:1}
const masked=S.ogsCard(node,person,false),shown=S.ogsCard(node,person,true)
eq("card: masked view hides the handle and the photo of a person",[masked.title,masked.sub,masked.thumbnail,masked.tags,masked.completeness,masked.missing,masked.toSort],["J. E.",C.oscMaskHandle("@jexample"),false,["#admin","#vpn"],62,["Phone","Source"],false])
eq("card: revealed view shows the handle and allows the photo",[shown.sub,shown.thumbnail,shown.meta],["@jexample",true,"#admin #vpn"])
const image=C.oscNormalizeEntity({ref:"rec:documents:r_00000000000a",type:"image",label:"badge.png",thumbnail:true})
eq("card: an image is not personal, its thumbnail shows while masked",S.ogsCard({id:image.ref,type:"image",text:"badge.png",degree:0},image,false).thumbnail,true)
const text=C.oscNormalizeEntity({ref:"txt:7",type:"text",label:"call back",to_sort:true})
const textCard=S.ogsCard({id:"txt:7",type:"text",text:"call back",degree:0},text,false)
eq("card: a text node is marked to sort and has no completeness",[textCard.toSort,textCard.sub,textCard.completeness,textCard.typeLabel,text.to_sort],[true,"To sort",-1,"Text, to sort",true])
eq("card: without view data the card still draws",[S.ogsCard({id:"hg:h:0123456789ab",type:"host",text:"10.0.0.1",degree:2},null,false).sub,S.ogsCard({id:"x",type:"host",text:"",degree:0},null,false).title],["Host","Host"])
eq("view fields: completeness is clamped, absent values are marked, flags are strict",[C.oscCompleteness(140),C.oscCompleteness(-3),C.oscCompleteness("55"),C.oscCompleteness(undefined),C.oscCompleteness(true),C.oscCompleteness("x"),C.oscNormalizeEntity({ref:ref(2),type:"person",thumbnail:"yes",to_sort:1}).thumbnail,C.oscNormalizeEntity({ref:ref(2),type:"person"}).completeness,C.oscNormalizeEntity({ref:ref(2),type:"person"}).to_sort],[100,0,55,-1,-1,-1,false,-1,false])
eq("view fields: the handle is masked for personal entities only",[C.oscHandleText({handle:"@acme",personal:false},false),C.oscHandleText({handle:"@jane",personal:true},false)===C.oscMaskHandle("@jane"),C.oscHandleText({handle:"@jane",personal:true},true),C.oscHandleText({},false)],["@acme",true,"@jane",""])
eq("ring: the arc follows completeness and has a tone",[S.ogsRing(-1),S.ogsRing(undefined),S.ogsRing(0).share,S.ogsRing(30).tone,S.ogsRing(50).tone,S.ogsRing(90).tone,Math.round((S.ogsRing(50).end-S.ogsRing(50).start)/Math.PI*100)/100],[null,null,0,"low","warn","ok",1])
eq("text: fit and wrap keep cards tidy",[S.ogsFit("abcdef",4),S.ogsFit("abc",4),S.ogsWrap("call back the reception desk about badge policy today",24,3).length,S.ogsWrap("short",24,3),S.ogsWrap("",24,3)],["abc\u2026","abc",3,["short"],[]])
const positions={a:[0,0],b:[100,40],c:[300,-20],d:[50,200]}
eq("hit: a card is hit by its rectangle, the nearest wins",[S.ogsCardHit(new Set(["a","b"]),positions,40,20),S.ogsCardHit(new Set(["a","b"]),positions,60,25),S.ogsCardHit(new Set(["a"]),positions,60,25),S.ogsCardHit(new Set(["a","b"]),positions,-80,0)],["a","b","",""])
const view={scale:2,x:10,y:10}
eq("box select: picks entity nodes inside the box in any drag direction",[S.ogsBoxPick([{id:"a"},{id:"b"},{id:"c"},{id:"d",cluster:true}],positions,view,{x1:0,y1:0,x2:250,y2:120}),S.ogsBoxPick([{id:"a"},{id:"b"}],positions,view,{x1:250,y1:120,x2:0,y2:0}),S.ogsBoxPick([{id:"a"}],positions,view,{x1:500,y1:500,x2:600,y2:600})],[["a","b"],["a","b"],[]])
eq("align: left, center, bottom and middle",[S.ogsAlign(["a","b","c"],positions,"left"),S.ogsAlign(["a","b"],positions,"center"),S.ogsAlign(["a","b"],positions,"bottom"),S.ogsAlign(["a","c"],positions,"middle")],[{a:[0,0],b:[0,40],c:[0,-20]},{a:[50,0],b:[50,40]},{a:[0,40],b:[100,40]},{a:[0,-10],c:[300,-10]}])
eq("align: spreading keeps the ends and needs three items",[S.ogsAlign(["a","b","c"],positions,"spread-horizontal"),S.ogsAlign(["a","b"],positions,"spread-horizontal"),S.ogsAlign(["a"],positions,"left"),S.ogsAlign(["a","missing"],positions,"left")],[{a:[0,0],b:[150,40],c:[300,-20]},{},{},{}])
eq("align: every mode has a local icon and a label",S.OGS_ALIGN_MODES.every((mode)=>mode.label&&fs.existsSync(path.join(ROOT,"Assets","icons","osint",mode.icon.replace(/^osg-/,"")+".svg"))),true)
eq("placing: a free spot stays, a taken spot moves aside, a linked node lands next to its source",[S.ogsFreeSpot([500,500],positions,108,66),S.ogsFreeSpot([0,0],positions,108,66)[0]!==0||S.ogsFreeSpot([0,0],positions,108,66)[1]!==0,S.ogsNextTo([0,0],{a:[0,0]},108,66)],[[500,500],true,[135,0]])
eq("files: images, tool output and documents are told apart",[S.ogsClassifyFile({name:"photo.JPG",size:10,type:"image/jpeg"}).kind,S.ogsClassifyFile({name:"scan.xml",size:10}).kind,S.ogsClassifyFile({name:"harvest.json",size:10}).kind,S.ogsClassifyFile({name:"report.pdf",size:10}).kind,S.ogsClassifyFile({name:"clip",size:10,type:"image/png"}).kind,S.ogsClassifyFile({name:"logo.svg",size:10,type:"image/svg+xml"}).kind],["image","tool","tool","document","image","document"])
check("files: limits give friendly errors",/empty/.test(S.ogsClassifyFile({name:"a.png",size:0}).error)&&/Images can be up to 10 MB/.test(S.ogsClassifyFile({name:"big.png",size:S.OGS_IMAGE_BYTES_MAX+1}).error)&&/Tool output can be up to/.test(S.ogsClassifyFile({name:"big.json",size:S.OGS_FILE_BYTES_MAX+1}).error)&&S.ogsClassifyFile({name:"ok.png",size:S.OGS_IMAGE_BYTES_MAX}).error==="")
const many=[];for(let index=0;index<S.OGS_DROP_FILES_MAX+3;index++)many.push({name:"p"+index+".png",size:5})
const plan=S.ogsDropPlan([{name:"a.png",size:5},{name:"nmap.xml",size:5},{name:"second.json",size:5},{name:"cv.pdf",size:5},{name:"empty.png",size:0}])
eq("drop plan: one tool file, images and documents are split, errors are kept",[plan.images.length,plan.tool.name,plan.toolsSkipped,plan.documents.length,plan.errors.length,S.ogsDropPlan(many).extra,S.ogsDropPlan(many).images.length,S.ogsDropPlan([]).tool],[1,"nmap.xml",1,1,1,3,S.OGS_DROP_FILES_MAX,null])
eq("drop hint: names the node or the count",[S.ogsDropHint(1,""),S.ogsDropHint(3,""),S.ogsDropHint(2,"J. E.")],["Drop to add it to the graph","Drop 3 files to add them to the graph","Drop to attach to J. E."])
eq("thumbnail: only small PNG or JPEG data URIs are drawn",[S.ogsDataUri("data:image/png;base64,AAAA"),S.ogsDataUri("data:image/jpeg;base64,/9j+A=="),S.ogsDataUri("data:image/svg+xml;base64,AAAA"),S.ogsDataUri("data:text/html;base64,AAAA"),S.ogsDataUri("https://example.com/a.png"),S.ogsDataUri("data:image/png;base64,AA\"><script>"),S.ogsDataUri(null),S.ogsDataUri("data:image/png;base64,"+"A".repeat(500000))],["data:image/png;base64,AAAA","data:image/jpeg;base64,/9j+A==","","","","","",""])
eq("detect: the surest match wins and is cleaned",[S.ogsDetectBest({matches:[{type:"domain",confidence:"maybe",label:"a domain"},{type:"ip",confidence:"sure",label:"an IPv4 address",normalized:" 192.168.1.40 "},{type:"<b>",confidence:"sure"}]}),S.ogsDetectBest({matches:[]}),S.ogsDetectBest(null),S.ogsDetectBest({matches:[{type:"email",confidence:"odd"}]}).confidence],[{key:"ip",type:"host",confidence:"sure",label:"an IPv4 address",normalized:"192.168.1.40",reason:""},null,null,"maybe"])
eq("value: control characters and long text are cleaned",[S.ogsCleanValue("  a\u0000b\n\tc  "),S.ogsCleanValue("x".repeat(900)).length,S.ogsCleanValue(null)],["a b c",S.OGS_VALUE_MAX,""])
eq("payload: follows the contract, the link names its direction",[S.ogsCreatePayload("t1","text"," note ",[10.04,-20.06],null),S.ogsCreatePayload("t1","email","a@b.example",null,{to_ref:ref(1),relation:"has_email",reversed:false}),S.ogsCreatePayload("t1","person","Jane",[NaN,1],{to_ref:ref(1),relation:"",reversed:true}).link],[{target_id:"t1",type:"text",value:"note",fields:{},position:{x:10,y:-20.1}},{target_id:"t1",type:"email",value:"a@b.example",fields:{},link:{to_ref:ref(1),relation:"has_email",direction:"in"}},{to_ref:ref(1),relation:"related_to",direction:"out"}])
const history=S.ogsHistory(3)
history.push({kind:"move",id:1});history.push({kind:"create",id:2})
const undone=history.takeUndo()
history.putUndone(undone)
eq("history: undo moves a step to redo",[undone.id,history.canUndo(),history.canRedo(),history.peekRedo().id,history.size()],[2,true,true,2,1])
const redone=history.takeRedo()
history.putDone(redone)
eq("history: redo moves it back",[redone.id,history.canRedo(),history.size()],[2,false,2])
history.takeUndo();history.putUndone({kind:"create",id:2});history.push({kind:"links",links:[{}],id:3})
eq("history: a new edit clears redo, the list is capped",[history.canRedo(),history.size(),(()=>{for(let index=0;index<9;index++)history.push({kind:"move",id:10+index});return history.size()})(),history.takeRedo(),S.ogsHistory().takeUndo()],[false,2,3,null,null])
eq("history: steps are named for the menu",[S.ogsEntryLabel({kind:"move"}),S.ogsEntryLabel({kind:"move",label:"align left"}),S.ogsEntryLabel({kind:"create"}),S.ogsEntryLabel({kind:"links",links:[1]}),S.ogsEntryLabel({kind:"links",links:[1,2,3]}),S.ogsEntryLabel(null)],["move","align left","new node","link","3 links",""])
eq("pair bar: two items ask to be linked, more show the count",[S.ogsPairText(2),S.ogsPairText(5)],["Link these two?","5 selected"])
eq("pins: text nodes can be pinned and saved",[G.OGC_REF_PATTERN.test("txt:12"),G.OGC_REF_PATTERN.test("txt:abc"),Object.keys(G.ogcCleanPins({"txt:3":[1,2],"txt:x":[1,2]}))],[true,false,["txt:3"]])
eq("delete: a text node can be deleted from the view",[C.oscDeletePlan(["txt:9"]).records,C.oscDeletePlan(["txt:x","loot:4"]).unsupported],[[{ref:"txt:9",section:"text",id:"9"}],["txt:x","loot:4"]])
const studio=read("UI","js","components","osint-graph-studio.js"),studioCore=read("UI","js","components","osint-graph-studio-core.js"),graph=read("UI","js","components","osint-graph.js"),viewSource=read("UI","js","pages","osint_view.js"),css=read("UI","css","pages","osint_studio.css"),html=read("UI","windows","main.html")
;[["osint-graph-studio.js",studio],["osint-graph-studio-core.js",studioCore]].forEach(([name,source])=>{
check(name+": never builds html from data",["innerHTML","outerHTML","insertAdjacentHTML","document.write","eval("].every((word)=>source.indexOf(word)<0))
check(name+": only custom properties are set as inline style",(source.match(/\.style\.[a-zA-Z]+/g)||[]).every((use)=>use===".style.setProperty")&&(source.match(/setProperty\("([^"]+)"/g)||[]).every((use)=>use.indexOf('"--osg-')>0))
check(name+": no blank lines, no comments, no long dashes",!/\n\s*\n/.test(source)&&!/^\s*\/\//m.test(source)&&!/\/\*/.test(source)&&!/[\u2013\u2014]/.test(source))
})
check("css: one rule per line, no long dashes",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line))&&!/[\u2013\u2014]/.test(css))
const usedIcons=new Set()
;[studio,studioCore].forEach((source)=>{for(const match of source.matchAll(/"(osg-(?:node-[a-z]+|align-[a-z]+|spread-[a-z]+|undo|redo|drop|swap|select-box))"/g))usedIcons.add(match[1])})
const allCss=css+read("UI","css","pages","osint.css")
check("icons: every studio icon has a class and a local file",usedIcons.size>=10&&Array.from(usedIcons).every((name)=>allCss.indexOf(".icon-"+name+"{")>=0&&fs.existsSync(path.join(ROOT,"Assets","icons","osint",name.replace(/^osg-/,"")+".svg"))),Array.from(usedIcons).filter((name)=>allCss.indexOf(".icon-"+name+"{")<0).join(","))
check("icons: the stylesheet names only local files",(css.match(/url\(([^)]+)\)/g)||[]).every((use)=>/^url\(\.\.\/\.\.\/\.\.\/Assets\/icons\/osint\/[a-z-]+\.svg\)$/.test(use)&&fs.existsSync(path.join(ROOT,"Assets","icons","osint",use.replace(/^.*\//,"").replace(")","")))))
check("page: the stylesheet and both scripts are loaded, the core first and after the graph",html.indexOf('href="../css/pages/osint_studio.css"')>0&&html.indexOf("osint-graph.js")<html.indexOf("osint-graph-studio-core.js")&&html.indexOf("osint-graph-studio-core.js")<html.indexOf("osint-graph-studio.js")&&html.indexOf("osint-graph-studio.js")>0)
check("guards: every new service call is behind a feature check",["node_create","image_attach","thumbnail","detect","relations_for","linked_types"].every((method)=>studio.indexOf('ogsHas("'+method+'")')>=0)&&/function ogsHas\(method\)\{return typeof bridgeResolve==="function"&&!!bridgeResolve\("osint\."\+method\)\}/.test(studio))
check("guards: the graph works without the studio file",(graph.match(/typeof ogs[A-Za-z]+==="function"/g)||[]).length>=14&&/const detail=typeof ogsFrameStart==="function"\?ogsFrameStart\(scale,nodes\.length\):null/.test(graph)&&/typeof ogs!=="undefined"\?ogs\.carded:null/.test(graph))
check("gates: writes ask the access rules first",/function ogsWriteReason\(\)\{const access=ogsAccess\(\);return access\?oscWriteReason\(access\)/.test(studio)&&/function ogsComposerOpen\(settings\)\{\nconst options=settings\|\|\{\}\nconst reason=ogsCreateReason\(\)\nif\(reason\)/.test(studio)&&/function ogsDropFiles\(files,world,nodeId\)\{[\s\S]{0,200}const reason=ogsWriteReason\(\)\nif\(reason\)/.test(studio)&&/function ogsPairAccept\(\)\{[\s\S]{0,120}const reason=ogsWriteReason\(\)\nif\(reason\)/.test(studio)&&/function ogsPickImage\(spec\)\{\nconst reason=ogsWriteReason\(\)/.test(studio))
check("masking: photos of people stay hidden while personal data is masked",/entity\.thumbnail!==true\|\|\(entity\.personal===true&&!ogsReveal\(\)\)/.test(studio)&&/thumbnail:known\.thumbnail===true&&!\(known\.personal===true&&reveal!==true\)/.test(studioCore)&&/oscHandleText\(known,reveal\)/.test(studioCore))
check("menu: right click opens the entity menu with the studio actions, empty space offers a new node",/dom\.canvas\.addEventListener\("contextmenu",ogsContextMenu\)/.test(studio)&&/osvMenuWith\(extra,\(\)=>osvEntityMenu\(anchor,id\)\)/.test(studio)&&/label:"Link from here"/.test(studio)&&/label:"New linked node"/.test(studio)&&/label:"New node here"/.test(studio)&&/function osvMenuWith\(extra,run\)/.test(viewSource))
check("keys: N, undo, redo, select all, the menu key, link and delete are handled",/key==="n"\|\|key==="N"/.test(studio)&&/key==="z"\|\|key==="Z"/.test(studio)&&/key==="y"\|\|key==="Y"/.test(studio)&&/key==="ContextMenu"\|\|\(key==="F10"&&event\.shiftKey\)/.test(studio)&&/key==="Enter"&&ogs\.picked\.length>=2/.test(studio)&&/key==="Delete"/.test(studio)&&/ogsEscape\(\)\)return true/.test(viewSource))
check("drop: the graph takes its own drops and keeps them from the scan import",/function ogsDrop\(event\)\{\nif\(!ogsDropActive\(event\)\)return\nevent\.preventDefault\(\)\nevent\.stopPropagation\(\)/.test(studio)&&/function ogsDragOver\(event\)\{\nif\(!ogsDropActive\(event\)\)return\nevent\.preventDefault\(\)\nevent\.stopPropagation\(\)/.test(studio)&&/function osvBindDrop\(root\)/.test(viewSource)&&(viewSource.match(/event\.stopPropagation\(\)/g)||[]).length>=4)
check("drop: images go through the staged upload to image_attach",/bridgeCall\("importExport\.stage_upload",\[file\.name,encoded\]\)/.test(studio)&&/staged_id:upload&&upload\.path\?upload\.path:""/.test(studio)&&/ogsCall\("image_attach",payload\)/.test(studio)&&/context\.importFile\(plan\.tool\)/.test(studio))
check("motion: the studio adds no animation or transition",!/animation|transition|@keyframes/.test(css))
check("css: popups hide with a class and follow the theme tokens",/\.osg-composer\.is-hidden,\.osg-pairbar\.is-hidden,\.osg-drop\.is-hidden\{display:none\}/.test(css)&&!/#[0-9a-fA-F]{3,8}\b/.test(css)&&/var\(--osg-panel\)/.test(css))
function world(){
const calls=[],toasts=[],said=[]
const sandbox={console,setTimeout,clearTimeout,Promise,Math,Number,String,Array,Object,Set,Map,JSON,Error,isFinite}
sandbox.window=sandbox
sandbox.document={documentElement:{classList:{contains:()=>false}},activeElement:null,getElementById:()=>null}
const context=vm.createContext(sandbox)
;["UI/js/pages/osint_core.js","UI/js/components/host-graph-layout.js","UI/js/components/osint-graph-core.js","UI/js/components/osint-graph-studio-core.js"].forEach((name)=>vm.runInContext(fs.readFileSync(path.join(ROOT,name),"utf8"),context,{filename:name}))
const state={revision:1,counter:0,fail:"",noEntity:null}
const answers={
node_create:(payload)=>state.noEntity?state.noEntity:{ok:true,entity:{ref:payload.type==="text"?"txt:"+(++state.counter):"rec:employees:r_"+String(++state.counter).padStart(12,"0")},link:payload.link?{id:900+state.counter}:null,held:false,suggestions:[]},
link_add:()=>{if(state.fail==="link")throw new Error("The link is refused.");return {id:++state.counter}},
link_remove:()=>({removed:1}),
delete:(target,refs)=>({deleted:refs.length}),
layout_save:()=>({saved:true}),
relations_for:()=>({}),
image_attach:(payload)=>({ok:true,entity:{ref:payload.ref||"rec:documents:r_"+String(++state.counter).padStart(12,"0")},thumbnail:true})
}
const call=(method,args)=>{if(method!=="relations_for")calls.push([method].concat(args));return new Promise((resolve,reject)=>{try{resolve(answers[method].apply(null,args))}catch(error){reject(error)}})}
vm.runInContext("var ogv={dom:null,graph:{},context:null,positions:{},target:{},pins:{},byId:new Map(),shown:{nodes:[]},view:{x:0,y:0,scale:1},size:{width:800,height:600},selected:'',focused:'',hover:'',path:{on:false},labelsDirty:false,box:null,move:null,hoverPoint:null};var saves=0;function ogvEntityId(id){return id&&ogv.byId.has(id)&&!ogv.byId.get(id).cluster?id:''}function ogvSavePinsSoon(){saves++}function ogvQueue(){}function ogvSyncBar(){}function ogvNow(){return 1000}function ogvLayout(){ogv.laidOut=(ogv.laidOut||0)+1}function ogvHideTip(){}function ogvSelect(){}function ogvFit(){}",context)
sandbox.ogvSay=(message)=>said.push(message)
sandbox.showToast=(message,kind)=>toasts.push([message,kind||""])
sandbox.bridgeResolve=(name)=>state.missing&&state.missing.indexOf(name)>=0?null:{fn:()=>null}
sandbox.bridgeCall=(name,args)=>{calls.push([name].concat(args));return Promise.resolve({path:"staged/"+args[0],name:args[0]})}
sandbox.FileReader=function(){this.readAsDataURL=()=>{this.result="data:image/png;base64,QUJD";this.onload()}}
vm.runInContext(studio,context,{filename:"osint-graph-studio.js"})
const run=(code)=>vm.runInContext(code,context)
const nodes=[{id:ref(1),type:"person",text:"J. E."},{id:ref(2),type:"email",text:"j***@example.com"},{id:ref(3),type:"person",text:"A. B."},{id:"cluster:domain",type:"domain",text:"40 Domains",cluster:true}]
const ogv=run("ogv")
nodes.forEach((item,position)=>{ogv.byId.set(item.id,item);ogv.positions[item.id]=[position*120,position*30];ogv.target[item.id]=[position*120,position*30]})
ogv.shown.nodes=nodes
const selections=[],imports=[]
ogv.context={targetId:"t1",access:{archived:false,authorization:{state:"authorized"}},byRef:new Map(nodes.map((item)=>[item.id,{ref:item.id,type:item.type}])),reveal:false,view:{target:{revision:4}},call,reload:()=>{calls.push(["reload"]);return Promise.resolve(true)},selectMany:(refs)=>selections.push(refs),importFile:(file)=>imports.push(file.name)}
return {run,calls,toasts,said,state,ogv,selections,imports,context}
}
const settle=()=>new Promise((resolve)=>setTimeout(resolve,10))
async function flows(){
let w=world()
eq("flow: creating a quick text node follows the contract, pins it and reloads",[await w.run("ogsCreateNode({type:'text',value:'  call back  ',world:[400,300]})"),w.calls.map((item)=>item[0]),w.calls[0][1],w.ogv.pins["txt:1"],w.run("ogs.history.size()"),w.run("saves")>0],[true,["node_create","reload"],{target_id:"t1",type:"text",value:"call back",fields:{},position:{x:400,y:300}},[400,300],1,true])
eq("flow: undo deletes the new node with the profile revision, redo creates it again",[await w.run("ogsUndo()"),w.calls[2],w.ogv.pins["txt:1"],w.run("ogs.history.canRedo()"),await w.run("ogsRedo()"),w.calls.slice(3).map((item)=>item[0]),w.ogv.pins["txt:2"],w.run("ogs.history.canUndo()")],[true,["delete","t1",["txt:1"],4],undefined,true,true,["reload","node_create","reload"],[400,300],true])
w=world()
await w.run("ogsCreateNode({type:'email',value:'a@b.example',world:[0,0],source:'"+ref(1)+"',relation:'has_email',reversed:false})")
eq("flow: a linked node is created in one call, linked from its source, at a free spot",[w.calls[0][0],w.calls[0][1].link,w.calls[0][1].position.x!==0||w.calls[0][1].position.y!==0,w.said[0]],["node_create",{to_ref:ref(1),relation:"has_email",direction:"in"},true,"Email added and linked to J. E."])
eq("flow: a subdomain is created as a domain",[await w.run("ogsCreateNode({type:'subdomain',value:'vpn.example.com',world:[900,900]})"),w.calls[w.calls.length-2][1].type],[true,"domain"])
w=world()
w.state.noEntity={ok:true,entity:null,held:true,message:"This item is held for review. Open the review queue to keep or skip it."}
eq("flow: a held node says so and is not put in the history",[await w.run("ogsCreateNode({type:'person',value:'Jane',world:[0,0]})"),w.toasts[0],w.run("ogs.history.size()")],[true,["This item is held for review. Open the review queue to keep or skip it.","info"],0])
w.state.noEntity={ok:true,entity:null,held:false,secret:{count:1},message:"That looks like a secret. It went to Loot and was not put in the graph."}
eq("flow: a secret goes to Loot and the message is shown",[await w.run("ogsCreateNode({type:'text',value:'AKIA...',world:[0,0]})"),w.toasts[1][1]],[true,"info"])
w.state.noEntity={ok:true,entity:null,held:false,message:"Nothing new was added."}
eq("flow: nothing new is reported, not treated as done",[await w.run("ogsCreateNode({type:'email',value:'a@b.example',world:[0,0]})"),w.toasts[2]],[false,["Nothing new was added.","info"]])
w=world()
w.ogv.context.access={archived:false,authorization:{state:"none"}}
eq("gate: without an authorization nothing is created, dropped or linked",[w.run("ogsComposerOpen({})"),await w.run("ogsDropFiles([{name:'a.png',size:5}],[0,0],'')"),w.run("ogs.picked=['"+ref(1)+"','"+ref(2)+"'];ogsPairAccept()"),w.calls.length,w.toasts.every((item)=>item[0]==="Record an authorization first"&&item[1]==="error"),w.toasts.length],[false,false,false,0,true,3])
w=world()
w.state.missing=["osint.node_create","osint.image_attach","osint.thumbnail","osint.detect","osint.relations_for","osint.linked_types"]
eq("guard: before the service has the calls the page stays usable and says why",[w.run("ogsCreateReason()"),w.run("ogsComposerOpen({})"),w.run("ogsThumb('"+ref(1)+"')"),await w.run("ogsDropFiles([{name:'a.png',size:5},{name:'cv.pdf',size:5}],[0,0],'')"),w.calls.length,w.toasts.map((item)=>item[0])],["Creating nodes from the graph is not available in this build",false,null,false,0,["Creating nodes from the graph is not available in this build","Storing images is not available in this build","Creating nodes from the graph is not available in this build"]])
w=world()
w.run("ogsTogglePick('"+ref(1)+"');ogsTogglePick('"+ref(2)+"');ogsTogglePick('cluster:domain')")
eq("select: Ctrl click collects entity nodes in order and tells the view",[w.run("ogs.picked"),w.selections[w.selections.length-1],w.said[w.said.length-1]],[[ref(1),ref(2)],[ref(1),ref(2)],"2 items selected. Press Enter to link them."])
eq("link two: the suggested relation and direction come from the pair",[w.run("ogsPairState().relation"),w.run("ogsPairState().reversed")],["has_email",false])
eq("link two: Enter links them, clears the selection and can be undone",[await w.run("ogsPairAccept()"),w.calls[0],w.run("ogs.picked"),w.run("ogs.history.peekUndo().kind"),await w.run("ogsUndo()"),w.calls.filter((item)=>item[0]==="link_remove")[0]],[true,["link_add","t1",ref(1),ref(2),"has_email","unrated",""],[],"links",true,["link_remove","t1",1]])
w=world()
w.run("ogsTogglePick('"+ref(2)+"');ogsTogglePick('"+ref(1)+"')")
await w.run("ogsPairAccept()")
eq("link two: picked the other way round the link still reads person has email",w.calls[0].slice(2,5),[ref(1),ref(2),"has_email"])
w=world()
w.run("ogs.picked=['"+ref(1)+"','"+ref(2)+"','"+ref(3)+"'];ogsPairState().relation='related_to';ogsPairState().reversed=false")
await w.run("ogsPairAccept()")
eq("link many: every other item is linked to the first",w.calls.filter((item)=>item[0]==="link_add").map((item)=>[item[2],item[3]]),[[ref(1),ref(2)],[ref(1),ref(3)]])
w=world()
w.state.fail="link"
w.run("ogs.picked=['"+ref(1)+"','"+ref(3)+"']")
eq("link two: a refused link is reported and nothing is recorded",[await w.run("ogsPairAccept()"),w.toasts[0],w.run("ogs.history.size()"),w.run("ogs.picked.length")],[false,["The link is refused.","error"],0,2])
w=world()
w.run("ogs.picked=['"+ref(1)+"','"+ref(2)+"','"+ref(3)+"'];ogsAlignPicked('top')")
eq("align: moves and pins the selection, undo restores positions and releases the pins",[w.ogv.positions[ref(3)],w.ogv.pins[ref(2)],w.run("ogs.history.peekUndo().label"),await w.run("ogsUndo()"),w.ogv.pins[ref(2)],w.ogv.laidOut,await w.run("ogsRedo()"),w.ogv.pins[ref(3)]],[[240,0],[120,0],"align top",true,undefined,1,true,[240,0]])
w=world()
const before=w.run("ogsMoveStart(ogsDragGroup('"+ref(1)+"'))")
w.ogv.positions[ref(1)]=[50,50];w.ogv.pins[ref(1)]=[50,50]
w.run("ogs.picked=['"+ref(1)+"','"+ref(2)+"']")
eq("move: a drag is one undo step, a picked node drags the whole selection",[Object.keys(before),w.run("ogsDragGroup('"+ref(1)+"')"),w.run("ogsDragGroup('"+ref(3)+"')"),(w.context.held=before,w.run("ogsMoveEnd(held,['"+ref(1)+"']);ogs.history.size()")),await w.run("ogsUndo()"),w.ogv.pins[ref(1)]],[[ref(1)],[ref(1),ref(2)],[ref(3)],1,true,undefined])
w=world()
await w.run("ogsDropFiles([{name:'a.png',size:5},{name:'b.jpg',size:5},{name:'cv.pdf',size:5},{name:'scan.xml',size:5},{name:'huge.png',size:99999999}],[0,0],'"+ref(1)+"')")
await settle()
const dropCalls=w.calls.filter((item)=>item[0]!=="reload")
eq("drop on a node: the first image is attached to it, the rest become linked nodes, tool output opens the import",[dropCalls.map((item)=>item[0]),dropCalls[1][1],dropCalls[3][1].ref,dropCalls[4].slice(2,5),dropCalls[5][1].type,dropCalls[5][1].link,w.imports,/huge\.png is .* Images can be up to 10 MB/.test(w.toasts[0][0])],[["importExport.stage_upload","image_attach","importExport.stage_upload","image_attach","link_add","node_create"],{target_id:"t1",staged_id:"staged/a.png",name:"a.png",ref:ref(1)},undefined,[ref(1),"rec:documents:r_000000000001","appears_in"],"document",{to_ref:ref(1),relation:"appears_in",direction:"in"},["scan.xml"],true])
w=world()
w.run("ogs.picked=['"+ref(1)+"','"+ref(2)+"']")
const frame=w.run("ogsFrameAdd()")
eq("frames: a frame holds the selection, follows its items and is one undo step",[frame.title,frame.members,w.run("ogsFrameList().length"),w.run("ogsFrameBox(ogsFrameList()[0]).count"),w.run("ogs.history.peekUndo().kind"),await w.run("ogsUndo()"),w.run("ogsFrameList().length"),await w.run("ogsRedo()"),w.run("ogsFrameList()[0].title"),w.calls.length],["Group 1",[ref(1),ref(2)],1,2,"frame",true,0,true,"Group 1",0])
eq("frames: removing is recorded, one item is not enough",[w.run("ogsFrameRemove(ogsFrameList()[0])"),w.run("ogsFrameList().length"),w.run("ogs.history.peekUndo().added"),w.run("ogs.picked=['"+ref(1)+"'];ogsFrameAdd()")],[true,0,false,null])
w=world()
eq("escape: closes the newest thing first",[w.run("ogsEscape()"),w.run("ogs.picked=['"+ref(1)+"'];ogsLinkStart('"+ref(1)+"',false)"),w.run("ogsEscape()"),w.run("ogs.link"),w.run("ogs.picked.length"),w.run("ogsEscape()"),w.run("ogs.picked.length"),w.run("ogsEscape()")],[false,true,true,null,1,true,0,false])
w=world()
w.run("ogsLinkStart('"+ref(1)+"',false);ogsLinkComplete('"+ref(1)+"')")
eq("link from here: the source itself is not a target, another node opens the relation picker",[w.run("ogs.link!==null"),w.run("ogsLinkComplete('"+ref(2)+"')"),w.run("ogs.picked"),w.run("ogs.link")],[true,true,[ref(1),ref(2)],null])
w=world()
const key=(name,extra)=>Object.assign({key:name,ctrlKey:false,metaKey:false,altKey:false,shiftKey:false,preventDefault(){this.prevented=true},stopPropagation(){}},extra||{})
w.ogv.focused=ref(1)
eq("keys: Ctrl+A selects, Shift+Space toggles, K links, Ctrl+Z is taken, plain letters pass",[w.run("ogsKeydown")(key("a",{ctrlKey:true})),w.run("ogs.picked.length"),w.run("ogsKeydown")(key(" ",{shiftKey:true})),w.run("ogs.picked.length"),w.run("ogsKeydown")(key("k")),w.run("ogs.link.from"),w.run("ogsKeydown")(key("z",{ctrlKey:true})),w.run("ogsKeydown")(key("q")),w.run("ogsKeydown")(key("z",{altKey:true}))],[true,3,true,2,true,ref(1),true,false,false])
}
flows().catch((error)=>{failed++;console.log("  FAIL  flows crashed  ->  "+(error&&error.stack||error))}).then(()=>{
console.log("osint graph studio: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
