const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const G=require(path.join(ROOT,"UI","js","pages","osint_glue_core.js"))
const {makeDocument,texts,settle}=require("./fake_dom.js")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const HOSTILE='<img src=x onerror="alert(1)">'
const PERSON="rec:employees:r_0123456789ab",EMAIL="val:company.business_emails:v_0123456789ab",DOMAIN="rec:domains:r_ba9876543210",ROOT_REF="tgt:t1"
eq("refs: only well formed references pass, once each",G.ogcRefs([PERSON,PERSON,EMAIL,"rec:x",HOSTILE,null,"loot:5"]),[PERSON,EMAIL])
eq("refs: a single value works and the list is capped",[G.ogcRefs(DOMAIN),G.ogcRefs(Array.from({length:500},(_value,index)=>"rec:domains:r_"+String(index).padStart(12,"0"))).length],[[DOMAIN],200])
eq("menu: one entity gets every action",G.ogcMenuItems([PERSON],{root:false},false).map((item)=>item.id||"sep"),["sep","glue-finding","glue-note","glue-element"])
eq("menu: a selection gets the bulk actions with the count",G.ogcMenuItems([PERSON,EMAIL],{root:false},true).map((item)=>item.label||"sep"),["sep","Add to finding (2)...","Add to note (2)..."])
eq("menu: the profile itself offers the report section, not the element",G.ogcMenuItems([ROOT_REF],{root:true},false).map((item)=>item.id||"sep"),["sep","glue-finding","glue-note","glue-footprint"])
eq("menu: nothing without an entity or a valid ref",[G.ogcMenuItems([],{root:false},false),G.ogcMenuItems([HOSTILE],{root:false},false),G.ogcMenuItems([PERSON],null,false)],[[],[],[]])
eq("menu: only its own ids are handled",["glue-note","glue-finding","glue-element","glue-footprint","delete",HOSTILE].map(G.ogcIsAction),[true,true,true,true,false,false])
const block={head:"OSINT: Example Corp (3 entities, 2026-12-10 12:00)",lines:["Person: J. D.","Email: j***@example.com","Domain: example.com",HOSTILE,""],foot:"Personal values are masked.",count:3,personal:2,mode:"masked"}
const preview=G.ogcPreviewLines(block)
eq("preview: the block of the service, line by line",[preview.head,preview.lines.length,preview.foot,preview.count,preview.personal,preview.mode,preview.more],[block.head,4,block.foot,3,2,"masked",0])
eq("preview: a long block is cut with a count",[G.ogcPreviewLines({lines:Array.from({length:75},(_value,index)=>"line "+index)}).lines.length,G.ogcPreviewLines({lines:Array.from({length:75},(_value,index)=>"line "+index)}).more],[60,15])
eq("preview: a broken block is empty, an unknown mode is masked",[G.ogcPreviewLines(null).lines,G.ogcPreviewLines({mode:"full"}).mode,G.ogcPreviewLines({mode:"omitted"}).mode],[[],"masked","omitted"])
const notes=[{id:1,name:"Recon notes",group:"Atlas",updated_at:"2026-12-01T10:00:00"},{id:2,name:"Phishing plan",group:"Atlas",updated_at:"2026-12-09T10:00:00"},{id:3,name:"Old ideas",group:"Misc",updated_at:"2026-11-01T10:00:00"},{id:"x",name:"broken"},{id:4,name:HOSTILE,group:""}]
eq("notes: linked first, then newest",G.ogcNotes(notes,"",[3]).rows.map((note)=>[note.id,note.linked]),[[3,true],[2,false],[1,false],[4,false]])
eq("notes: search looks at the name and the category",[G.ogcNotes(notes,"atlas",[]).rows.map((note)=>note.id),G.ogcNotes(notes,"PHISH",[]).rows.map((note)=>note.id),G.ogcNotes(notes,"zzz",[]).total],[[2,1],[2],0])
eq("notes: a long list is cut and counted",[G.ogcNotes(Array.from({length:150},(_value,index)=>({id:index+1,name:"n"+index})),"",[]).rows.length,G.ogcNotes(Array.from({length:150},(_value,index)=>({id:index+1,name:"n"+index})),"",[]).total],[60,150])
eq("note payload: needs a profile, entities and a note",[G.ogcNotePayload("t1",[PERSON],2),G.ogcNotePayload("",[PERSON],2).error,G.ogcNotePayload("t1",[],2).error,G.ogcNotePayload("t1",[PERSON],"x").error,G.ogcNotePayload("../t",[PERSON],2).ok],[{ok:true,args:["t1",[PERSON],2]},"Open a profile first","Select at least one entity","Choose a note",false])
const reports=[{id:5,title:"Atlas pentest",status:"draft",linked:true},{id:6,title:"Other",status:"final",linked:false},{id:0,title:"bad"}]
eq("reports: rows and the default pick",[G.ogcReports(reports,"").rows.map((report)=>report.id),G.ogcReports(reports,"atl").rows.map((report)=>report.id),G.ogcDefaultReport(reports),G.ogcDefaultReport([reports[1]]),G.ogcDefaultReport([{id:1,title:"a"},{id:2,title:"b"}])],[[5,6],[5],5,6,0])
eq("templates: the suggested one is chosen",[G.ogcTemplates([{uid:"a",title:"A",severity:"low"},{uid:"b",title:"B",severity:"high",suggested:true},{uid:"",title:"x"}]).chosen,G.ogcTemplates([{uid:"a",title:"A"}]).chosen,G.ogcTemplates(null).rows],["b","",[]])
eq("finding payload: report, template and title are cleaned",[G.ogcFindingPayload("t1",[PERSON,DOMAIN],5,"builtin-osint-exposed-emails","  My   title "),G.ogcFindingPayload("t1",[PERSON],0,"","").error],[{ok:true,args:["t1",[PERSON,DOMAIN],5,"builtin-osint-exposed-emails","My title"]},"Choose a report"])
eq("results: what the toast says",[G.ogcResultText("note",{count:3,note:{name:"Recon notes"},linked:true}),G.ogcResultText("note",{count:1,note:{name:"N"},linked:false}),G.ogcResultText("finding",{report:{title:"Atlas pentest"},evidence:2}),G.ogcResultText("element",{element:"Domain",label:"example.com"}),G.ogcResultText("footprint",{report:{title:"Atlas pentest"}})],["3 entities added to the note Recon notes, and the note is linked to the profile","1 entity added to the note N","Finding draft added to Atlas pentest with 2 evidence items","{Domain} now uses example.com","External footprint section added to Atlas pentest"])
eq("mode: the privacy line under the list",[G.ogcModeText("masked",2),G.ogcModeText("omitted",2),G.ogcModeText("full",1),G.ogcModeText("masked",0)],["Personal values are masked.","Personal data is left out, following the OSINT setting for reports.","This report prints personal data in full.",""])
eq("footprint: counts as lines",G.ogcFootprintLines({total:9,mode:"masked",counts:[{label:"Domain",count:2},{label:HOSTILE,count:"x"}],breaches:{total:1},changes:{total:4}}),{total:9,lines:["Domain: 2",HOSTILE+": 0","Breaches listed: 1","Notable changes in the last 30 days: 4"],mode:"masked"})
eq("items: a line per entity, detail only when it adds something",[G.ogcItemLine({type_label:"Email",label:"j***@example.com",detail:"j***@example.com",personal:true}),G.ogcItemLine(null)],[{type:"Email",label:"j***@example.com",detail:"",personal:true},{type:"Entity",label:"(no value)",detail:"",personal:false}])
function world(replies){
const document=makeDocument()
const calls=[],toasts=[],cards=[]
const element=(tag,className,text,attributes)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text);Object.keys(attributes||{}).forEach((name)=>{if(attributes[name]!==false&&attributes[name]!==undefined&&attributes[name]!==null)node.setAttribute(name,attributes[name])});return node}
const context={document,console,setTimeout,Promise,
bridgeCall:(method,args)=>{calls.push([method,JSON.parse(JSON.stringify(args))]);const reply=replies[method];if(reply instanceof Error)return Promise.reject(reply);return Promise.resolve(typeof reply==="function"?reply(args):reply)},
osvState:{targetId:"t1",access:{},reveal:false},
osvEl:element,
osvClear:(node)=>{node.textContent=""},
osvField:(label,control,hint)=>{const row=element("label","osv-field");row.appendChild(element("span","osv-field-label",label));row.appendChild(control);if(hint)row.appendChild(element("span","osv-field-hint",hint));return row},
osvToast:(message,kind)=>toasts.push([message,kind||""]),
osvReload:()=>{calls.push(["reload",[]]);return Promise.resolve()},
oscErrorText:(error,fallback)=>String(error&&error.message||fallback),
oscWriteReason:()=>"",
LoyaProfileCard:{open:(options)=>{const card={options,body:options.body,busy:false,closed:false,actions:options.actions.map((action)=>Object.assign({},action)),setBusy(flag){card.busy=!!flag},setAction(id,patch){Object.assign(card.actions.find((action)=>action.id===id),patch)},close(){card.closed=true},press(id){return options.onAction(id,card)}};cards.push(card);return card}}}
context.window=context
vm.createContext(context)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages","osint_glue_core.js"),"utf8"),context)
vm.runInContext(fs.readFileSync(path.join(ROOT,"UI","js","pages","osint_glue.js"),"utf8"),context)
return {context,calls,toasts,cards}
}
async function dialogs(){
const noteWorld=world({"osintGlue.note_options":{block,notes,linked:[3]},"osintGlue.add_to_note":{note:{id:2,name:"Phishing plan"},count:3,linked:true}})
const noteCard=vm.runInContext("osgNoteDialog",noteWorld.context)([PERSON,EMAIL,DOMAIN,HOSTILE])
await settle()
eq("note dialog: asks the service for the block and the notes",noteWorld.calls[0],["osintGlue.note_options",["t1",[PERSON,EMAIL,DOMAIN]]])
eq("note dialog: the preview is the masked block as text",[texts(noteCard.body,".osg-preview-head"),noteCard.body.querySelector(".osg-preview-lines").children.map((line)=>line.textContent),noteCard.body.querySelectorAll("img").length],[[block.head],["Person: J. D.","Email: j***@example.com","Domain: example.com",HOSTILE],0])
eq("note dialog: notes are listed, linked first",noteCard.body.querySelectorAll("[data-choose]").map((row)=>[row.getAttribute("data-choose"),row.querySelector(".osg-chooser-meta").textContent]),[["3","linked to this profile"],["2","Atlas"],["1","Atlas"],["4",""]])
eq("note dialog: nothing is saved before a note is chosen",[noteCard.actions[1].disabled,noteCard.press("save"),texts(noteCard.body,".osv-form-error")],[true,false,["Choose a note"]])
noteCard.body.querySelectorAll("[data-choose]")[1].click()
eq("note dialog: choosing a note arms the button",[noteCard.actions[1].disabled,texts(noteCard.body,".osv-form-error")],[false,[""]])
noteCard.press("save")
await settle()
eq("note dialog: the insert goes to the service with refs and the note id",noteWorld.calls[1],["osintGlue.add_to_note",["t1",[PERSON,EMAIL,DOMAIN],2]])
eq("note dialog: it closes and says what happened",[noteCard.closed,noteWorld.toasts],[true,[["3 entities added to the note Phishing plan, and the note is linked to the profile",""]]])
const failWorld=world({"osintGlue.note_options":{block,notes,linked:[]},"osintGlue.add_to_note":new Error("Unarchive the note to add to it.")})
const failCard=vm.runInContext("osgNoteDialog",failWorld.context)([PERSON])
await settle()
failCard.body.querySelectorAll("[data-choose]")[0].click()
failCard.press("save")
await settle()
eq("note dialog: a refusal stays in the dialog",[failCard.closed,failCard.busy,texts(failCard.body,".osv-form-error")],[false,false,["Unarchive the note to add to it."]])
const emptyWorld=world({"osintGlue.note_options":{block,notes:[],linked:[]}})
const emptyCard=vm.runInContext("osgNoteDialog",emptyWorld.context)([PERSON])
await settle()
eq("note dialog: without notes it says where to make one",texts(emptyCard.body,".osv-form-error"),["There is no note yet. Create one in Notes first."])
eq("note dialog: no valid ref, no dialog",vm.runInContext("osgNoteDialog",emptyWorld.context)([HOSTILE]),null)
const findingWorld=world({"osintGlue.finding_options":{items:[{ref:PERSON,type_label:"Person",label:"J. D.",detail:"",personal:true},{ref:DOMAIN,type_label:"Domain",label:HOSTILE,detail:"",personal:false}],personal:1,templates:[{uid:"builtin-osint-exposed-emails",title:"Exposed emails",severity:"low",suggested:true},{uid:"builtin-osint-staff-exposure",title:"Staff exposure",severity:"low"}],reports},"osintGlue.add_to_finding":{finding:{id:9},report:{title:"Atlas pentest"},evidence:1}})
const findingCard=vm.runInContext("osgFindingDialog",findingWorld.context)([PERSON,DOMAIN])
await settle()
eq("finding dialog: entities are shown as text, personal ones marked",[texts(findingCard.body,".osg-item-label"),findingCard.body.querySelectorAll(".osg-chip").length,findingCard.body.querySelectorAll("img").length],[["J. D.",HOSTILE],1,0])
eq("finding dialog: the suggested template and the report of the project are preselected",[findingCard.body.querySelector("select").value,findingCard.actions[1].disabled],["builtin-osint-exposed-emails",false])
findingCard.press("save")
await settle()
eq("finding dialog: the draft is created through the service",findingWorld.calls[1],["osintGlue.add_to_finding",["t1",[PERSON,DOMAIN],5,"builtin-osint-exposed-emails",""]])
eq("finding dialog: the toast names the report",findingWorld.toasts,[["Finding draft added to Atlas pentest with 1 evidence item",""]])
const elementWorld=world({"osintGlue.element_options":{type_label:"Domain",label:"example.com",options:[{element:"Domain",candidate_id:"c_1",is_default:false,multi:false},{element:HOSTILE,candidate_id:"c_2",is_default:false,multi:true}]},"osintGlue.use_as_element":{element:"Domain",label:"example.com"}})
const elementCard=vm.runInContext("osgElementDialog",elementWorld.context)(DOMAIN)
await settle()
eq("element dialog: one radio per element that takes the value",texts(elementCard.body,".osv-radio-text"),["{Domain}","{"+HOSTILE+"} (added to its values)"])
elementCard.press("save")
await settle()
eq("element dialog: the pin goes to the service",[elementWorld.calls[1],elementWorld.toasts[0][0]],[["osintGlue.use_as_element",["t1",DOMAIN,"Domain"]],"{Domain} now uses example.com"])
const noneWorld=world({"osintGlue.element_options":{type_label:"Certificate",label:"CN=example.com",options:[]}})
const noneCard=vm.runInContext("osgElementDialog",noneWorld.context)("rec:certificates:r_0123456789ab")
await settle()
check("element dialog: without a matching element it explains feeds",texts(noneCard.body,".osv-form-text").join(" ").indexOf("No element takes this value yet")>=0&&noneCard.actions[1].disabled===true)
const footprintWorld=world({"osintGlue.report_options":{reports,footprint:{total:9,mode:"masked",counts:[{label:"Domain",count:2}],breaches:{total:1},changes:{total:0}}},"osintGlue.report_section_add":{report:{title:"Atlas pentest"},section:{id:3}}})
const footprintCard=vm.runInContext("osgFootprintDialog",footprintWorld.context)()
await settle()
eq("footprint dialog: shows the figures",footprintCard.body.querySelector(".osg-preview-lines").children.map((line)=>line.textContent),["Domain: 2","Breaches listed: 1"])
footprintCard.press("save")
await settle()
eq("footprint dialog: adds the section for this profile",[footprintWorld.calls[1],footprintWorld.toasts[0][0]],[["osintGlue.report_section_add",[5,"t1",null]],"External footprint section added to Atlas pentest"])
const pick=vm.runInContext("osgMenuPick",footprintWorld.context)
eq("menu pick: only glue ids are taken",[pick("delete",[PERSON],PERSON),pick("glue-note",[PERSON],PERSON)],[false,true])
}
for(const name of ["osint_glue_core.js","osint_glue.js"]){
const source=fs.readFileSync(path.join(ROOT,"UI","js","pages",name),"utf8")
check(name+": never builds html from data",["innerHTML","outerHTML","insertAdjacentHTML","document.write"].every((word)=>source.indexOf(word)<0))
}
const detail=fs.readFileSync(path.join(ROOT,"UI","js","pages","osint_detail.js"),"utf8")
check("the entity menu and the detail panel offer the actions",detail.indexOf("osgMenuItems(refs,entity,many)")>=0&&detail.indexOf("osgMenuPick(id,refs,ref)")>=0&&detail.indexOf("osgMenuPick(id,[ref],ref)")>=0)
dialogs().catch((error)=>{failed++;console.log("  FAIL  dialogs crashed  ->  "+(error&&error.stack||error))}).then(()=>{
console.log("osint note insert: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
})
