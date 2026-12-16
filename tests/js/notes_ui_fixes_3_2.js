const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail?" - "+detail:""))}}
function eq(name,actual,expected){check(name,JSON.stringify(actual)===JSON.stringify(expected),JSON.stringify(actual)+" != "+JSON.stringify(expected))}
const between=(source,from,to)=>source.slice(source.indexOf(from),source.indexOf(to,source.indexOf(from)+from.length))
const cssFiles=(directory)=>fs.readdirSync(directory,{withFileTypes:true}).flatMap((entry)=>entry.isDirectory()?cssFiles(path.join(directory,entry.name)):entry.name.endsWith(".css")?[path.join(directory,entry.name)]:[])
const rulesOf=(source)=>Array.from(source.matchAll(/([^{}]+)\{([^{}]*)\}/g)).map((match)=>({selector:match[1].replace(/\/\*[\s\S]*?\*\//g,"").trim(),body:match[2]}))
const zIndexOf=(body)=>{const match=/(?:^|;)\s*z-index:\s*(\d+)/.exec(body);return match?Number(match[1]):NaN}
async function main(){
const tagsCss=read("UI","css","tags.css")
const tagSettingsJs=read("UI","js","components","tag-settings.js")
const tagRules=rulesOf(tagsCss)
const alignOf=(selector)=>{const rule=tagRules.filter((item)=>item.selector===selector).pop();const match=rule&&/text-align:(\w+)/.exec(rule.body);return match?match[1]:""}
eq("B-05: number values are right aligned",alignOf(".tg-set-num"),"right")
eq("B-05: number headers are right aligned over their values, stronger than the left aligned header rule",[alignOf(".tg-set-table th"),alignOf(".tg-set-table th.tg-set-num")],["left","right"])
check("B-05: every kind and the total use the number class in the header and in the row",/tags\.KINDS\.map\(\(kind\)=>'<th class="tg-set-num">'/.test(tagSettingsJs)&&tagSettingsJs.includes('<th class="tg-set-num">Total</th>')&&/tags\.KINDS\.map\(\(kind\)=>'<td class="tg-set-num">'/.test(tagSettingsJs)&&tagSettingsJs.includes('<td class="tg-set-num tg-set-total">'))
const allCss=cssFiles(path.join(ROOT,"UI","css")).map((file)=>({file:path.relative(ROOT,file).replace(/\\/g,"/"),rules:rulesOf(fs.readFileSync(file,"utf8"))}))
const popoverRules=allCss.flatMap((sheet)=>sheet.rules.filter((rule)=>/\.ui-select-popover(?![\w-])/.test(rule.selector)&&!isNaN(zIndexOf(rule.body))).map((rule)=>({file:sheet.file,selector:rule.selector,z:zIndexOf(rule.body)})))
const basePopover=popoverRules.find((rule)=>rule.file==="UI/css/components.css"&&rule.selector===".ui-select-popover")
const popoverZ=basePopover?Math.min(...popoverRules.map((rule)=>rule.z)):NaN
eq("B-06: no dialog specific rule puts the dropdown on a lower layer than components.css does",popoverRules.filter((rule)=>!basePopover||rule.z<basePopover.z).map((rule)=>rule.file+" "+rule.selector+" "+rule.z),[])
const lockZ=zIndexOf(allCss.find((sheet)=>sheet.file==="UI/css/components.css").rules.find((rule)=>rule.selector===".lock-overlay").body)
const dialogLayers=allCss.flatMap((sheet)=>sheet.rules.filter((rule)=>/(overlay|backdrop|modal|dialog|layer)/i.test(rule.selector)&&!/lock-overlay|ai-approval/.test(rule.selector)&&!isNaN(zIndexOf(rule.body))).map((rule)=>({name:sheet.file+" "+rule.selector,z:zIndexOf(rule.body)})))
check("B-06: the scan found the dialog layers",dialogLayers.some((layer)=>/\.confirm-overlay$/.test(layer.name))&&dialogLayers.length>=5,String(dialogLayers.length))
eq("B-06: a dropdown opens above every overlay dialog",dialogLayers.filter((layer)=>layer.z>=popoverZ).map((layer)=>layer.name+" "+layer.z),[])
check("B-06: the lock screen still covers an open dropdown",popoverZ<lockZ,popoverZ+" vs "+lockZ)
const notesCss=read("UI","css","pages","notes.css")
const cssString=(text)=>text.replace(/\\([0-9a-fA-F]{1,6})[ \t\n]?|\\(.)/g,(whole,hex,other)=>hex?String.fromCodePoint(parseInt(hex,16)):other)
const contentText=(value,attributes)=>Array.from(value.matchAll(/"((?:[^"\\]|\\.)*)"|attr\(([\w-]+)\)/g)).map((token)=>token[2]?attributes[token[2]]:cssString(token[1])).join("")
const badgeRules=rulesOf(notesCss).filter((rule)=>/^\.note-callout\[data-sev="\w+"\]\[data-cvss\]::after$/.test(rule.selector))
eq("B-15: the test reads the CSS escape the way a browser does",contentText('"Critical \\00b7 CVSS " attr(data-cvss)',{"data-cvss":"9.8"}),"Critical ·CVSS 9.8")
eq("B-15: every severity badge keeps the space between the dot and CVSS",badgeRules.map((rule)=>contentText(/content:([^;]*)/.exec(rule.body)[1],{"data-cvss":"9.8"})),["Critical · CVSS 9.8","High · CVSS 9.8","Medium · CVSS 9.8","Low · CVSS 9.8","Info · CVSS 9.8"])
const cveNotes=require(path.join(ROOT,"UI","js","pages","cve_notes.js"))
const indexRecord={id:"CVE-2021-44228",title:"Apache Log4j2 JNDI features do not protect against attacker controlled LDAP <endpoints>",description:"",index_only:true,origin:"index",severity:"critical",score:10,cvss:{},sources:["Offline CVE index (CVE.org)"]}
const indexHtml=cveNotes.cveNotesCalloutHtml(indexRecord)
check("B-15: an index summary fills Description with the summary text, escaped",indexHtml.includes("<h4>Description</h4><p>Apache Log4j2 JNDI features do not protect against attacker controlled LDAP &lt;endpoints&gt; <em>(summary from the offline index, fetch the full record for the full description)</em></p>"),indexHtml.slice(indexHtml.indexOf("<h4>Description"),indexHtml.indexOf("<h4>Description")+220))
eq("B-15: a full record keeps its own description",cveNotes.cveNotesDescription({id:"CVE-2021-44228",title:"Title",description:"Remote <code> execution."}),"Remote &lt;code&gt; execution.")
eq("B-15: a record with no text at all stays empty",[cveNotes.cveNotesDescription({id:"CVE-2021-44228",title:"cve-2021-44228",description:""}),cveNotes.cveNotesDescription(null)],["",""])
check("B-15: an empty description still leaves a paragraph to type in",cveNotes.cveNotesCalloutHtml({id:"CVE-2021-44228"}).includes("<h4>Description</h4><p><br></p>"))
const toasts=[],pages=[],inserted=[],opened=[]
const editor={open:false}
Object.assign(globalThis,{document:{getElementById:(id)=>id==="notesEditor"?{}:null},notesState:{selectedId:null,editId:null},notesEditorOpen:()=>editor.open,showToast:(message,kind)=>toasts.push([message,kind||""]),goToPage:(key)=>{pages.push(key);return Promise.resolve()},notesOpenEditNote:(id)=>{opened.push(id);setTimeout(()=>{globalThis.notesState.editId=id;editor.open=true},20)},notesEdBody:()=>({focus(){}}),notesEdCollapseAfter(){},notesRestoreRange(){},notesProLeaveIsland(){},notesProFragment:(html)=>({firstElementChild:{html,querySelector:()=>({})}}),notesProInsertBlock:(node)=>inserted.push(node.html),notesMarkDirty(){}})
eq("B-14: no note selected and no editor: nothing to insert into",[cveNotes.cveNotesInsertTarget(),cveNotes.cveNotesCanInsert()],[{mode:"none",noteId:null},false])
eq("B-14: without a note the button explains what to do",[await cveNotes.cveNotesInsertRecord(indexRecord),toasts.pop(),inserted.length,pages.length],[false,["Select a note in Notes first, then insert the CVE.","error"],0,0])
globalThis.notesState.selectedId=7
eq("B-14: a note selected in the viewer is a target, the editor does not have to be open already",[cveNotes.cveNotesInsertTarget(),cveNotes.cveNotesCanInsert()],[{mode:"open",noteId:7},true])
eq("B-14: insert opens the selected note in the editor, then inserts the callout",[await cveNotes.cveNotesInsertRecord(indexRecord),opened,pages,inserted.length,toasts.pop()],[true,[7],["notes"],1,["CVE-2021-44228 inserted into the note",""]])
check("B-14: the callout that was inserted is the CVE callout",/^<div class="note-callout note-finding" data-callout="vuln" data-sev="critical"/.test(inserted[0]||""))
eq("B-14: with the editor open the callout goes into the open note, no second open",[cveNotes.cveNotesInsertTarget().mode,await cveNotes.cveNotesInsertRecord(indexRecord),opened,inserted.length],["editor",true,[7],2])
eq("B-14: a record without a CVE id is refused",[await cveNotes.cveNotesInsertRecord({id:"nope"}),inserted.length],[false,2])
const cveJs=read("UI","js","pages","cve.js")
const insertBranch=between(cveJs,'else if(a==="insert"','function cveOpenCard(')
check("B-14: the CVE card closes before the insert so the editor is reachable",/if\(view\.card&&typeof cveNotesCanInsert==="function"&&cveNotesCanInsert\(\)\)cveCardDismiss\(\)\s*cveNotesInsertRecord\(r\)/.test(insertBranch),insertBranch.slice(0,200))
const {HostGraphLayout}=require(path.join(ROOT,"UI","js","components","host-graph-layout.js"))
const notesJs=read("UI","js","pages","notes.js")
const graphSource=between(notesJs,"const NOTES_GRAPH=","function notesRenderGraph(")
const notesGraphLayout=new Function("HostGraphLayout",graphSource+";return notesGraphLayout")(HostGraphLayout)
const meet=(first,second)=>first.left<second.right&&second.left<first.right&&first.top<second.bottom&&second.top<first.bottom
const names=["Recon","Kerberoasting and AS-REP roasting notes","Web01 enumeration","Privilege escalation checklist (Linux)","Loot","AD","Summary of findings for the final report","Pivot through DMZ","Index","x"]
const graphProblems=[]
let shownOfTwelve=0
for(let count=1;count<=90;count++){
const nodes=Array.from({length:count},(unused,position)=>({id:position+1,note_name:names[position%names.length]+" "+(position+1),index:position%9===0}))
const edges=nodes.slice(1).map((node,position)=>({source:node.id,target:nodes[(position*7)%count].id}))
const layout=notesGraphLayout(nodes,edges)
const visible=nodes.filter((node)=>!layout.labels[node.id].hidden)
if(count===12)shownOfTwelve=visible.length
if(!visible.length)graphProblems.push(count+": no label shown")
nodes.forEach((node)=>{
const point=layout.positions[node.id]
if(point.x-point.radius<0||point.y-point.radius<0||point.x+point.radius>layout.width||point.y+point.radius>layout.height)graphProblems.push(count+": node "+node.id+" outside the drawing")
})
for(let first=0;first<nodes.length;first++)for(let second=first+1;second<nodes.length;second++){
const one=layout.positions[nodes[first].id],two=layout.positions[nodes[second].id]
if(Math.hypot(one.x-two.x,one.y-two.y)<one.radius+two.radius)graphProblems.push(count+": nodes "+nodes[first].id+" and "+nodes[second].id+" overlap")
}
visible.forEach((node,position)=>{
const box=layout.labels[node.id].box
if(box.left<0||box.top<0||box.right>layout.width||box.bottom>layout.height)graphProblems.push(count+": label "+node.id+" outside the drawing")
visible.slice(position+1).forEach((other)=>{if(meet(box,layout.labels[other.id].box))graphProblems.push(count+": labels "+node.id+" and "+other.id+" overlap")})
nodes.forEach((other)=>{
const point=layout.positions[other.id]
if(other.id!==node.id&&meet(box,{left:point.x-point.radius,top:point.y-point.radius,right:point.x+point.radius,bottom:point.y+point.radius}))graphProblems.push(count+": label "+node.id+" covers node "+other.id)
})
})
}
eq("B-16: ring labels never overlap each other or a node, from 1 to 90 notes",graphProblems.slice(0,6),[])
eq("B-16: a small ring shows every label",shownOfTwelve,12)
const oldRingOverlaps=(count)=>{
const boxes=Array.from({length:count},(unused,position)=>{const angle=(position/count)*Math.PI*2-Math.PI/2,x=280+160*Math.cos(angle),y=210+160*Math.sin(angle),half=HostGraphLayout.estimateTextWidth("Kerberoasting no…",10)/2;return {left:x-half,right:x+half,top:y+13,bottom:y+25}})
let hits=0
boxes.forEach((box,position)=>boxes.slice(position+1).forEach((other)=>{if(meet(box,other))hits++}))
return hits
}
check("B-16: the 3.1 placement (every label centred under its node) did overlap on the same ring",oldRingOverlaps(24)>0,String(oldRingOverlaps(24)))
const sideLabels=notesGraphLayout(Array.from({length:8},(unused,position)=>({id:position+1,note_name:"Note "+position,index:false})),[]).labels
eq("B-16: labels point away from the ring",[sideLabels[1].place,sideLabels[3].place,sideLabels[5].place,sideLabels[7].place],["above","right","below","left"])
check("B-16: a hidden label stays readable: full name tooltip and shown on hover",/<title>\$\{notesEscapeHtml\(n\.note_name\)\}<\/title>/.test(notesJs)&&/\.notes-graph-node-quiet text\{display:none\}/.test(notesCss)&&/\.notes-graph-node-quiet:hover text\{display:inline/.test(notesCss))
check("B-16: a large ring scrolls at full text size instead of shrinking",/const roomy=layout\.width>NOTES_GRAPH\.width\|\|layout\.height>NOTES_GRAPH\.height/.test(notesJs)&&/\$\{roomy\?` width="\$\{layout\.width\}" height="\$\{layout\.height\}"`:""\}/.test(notesJs)&&/\.notes-graph-wrap\{[^}]*overflow:auto/.test(notesCss)&&/\.notes-graph-svg-roomy\{[^}]*width:auto;height:auto;max-width:none/.test(notesCss)&&notesGraphLayout(Array.from({length:12},(unused,position)=>({id:position,note_name:"n"})),[]).width===560&&notesGraphLayout(Array.from({length:90},(unused,position)=>({id:position,note_name:"n"})),[]).width>560)
const NotesSidebar=require(path.join(ROOT,"UI","js","pages","notes_sidebar_core.js"))
const sidebarJs=read("UI","js","pages","notes_sidebar.js")
const stickySource=between(sidebarJs,"function notesSbUpdateSticky(){","function notesSbUpdateJump(){")
const sidebarNotes=[]
const groupNames=["","CTF","CTF/HTB","CTF/HTB/Easy","CTF/THM","Recon","Reporting","Zeta/Deep/Deeper"]
for(let id=1;id<=64;id++)sidebarNotes.push({id,note_name:"note "+id,group_name:groupNames[id%groupNames.length],tags:id%3?"web, ad":"loot",updated_ts:1700000000000-id*86400000*(id%5),created_ts:1600000000000,pinned:id%10===0,cmds:0,findings:0,sev:"",targets:[]})
const stickyProblems=[]
let stickyChecks=0
const scenarios=[{view:"groups",nested:true,density:"comfortable",collapsed:{}},{view:"groups",nested:true,density:"compact",collapsed:{"ctf/htb":true,"recon":true}},{view:"groups",nested:false,density:"comfortable",collapsed:{"ctf":true}},{view:"tags",nested:true,density:"comfortable",collapsed:{}},{view:"recent",nested:true,density:"compact",collapsed:{}}]
scenarios.forEach((scenario)=>{
const model=NotesSidebar.buildSections({notes:sidebarNotes,groups:["Empty Group","CTF"],pinned:[10,20,30],recent:[4,5,6],targets:[],prefs:{view:scenario.view,nested:scenario.nested,density:scenario.density},search:"",now:1700000000000})
const items=NotesSidebar.flatten(model.sections,scenario.collapsed,false)
const lay=NotesSidebar.layout(items,scenario.density)
const notesSb={items,lay,stickyKey:"\0",prefs:{group_styles:{}},model}
const list={scrollTop:0}
const sticky={style:{transform:"",removeProperty(){},setProperty(){}},hiddenNow:true,classList:{toggle(name,on){if(name==="hidden")sticky.hiddenNow=!!on}},dataset:{},className:"",textContent:"",innerHTML:""}
const update=new Function("notesSb","NotesSidebar","notesSbList","document","notesSbHeadHtml",stickySource+";return notesSbUpdateSticky")(notesSb,NotesSidebar,()=>list,{getElementById:()=>sticky},(item)=>item.label+"|"+item.count)
const expectedAt=(scrollTop)=>{
if(scrollTop<=0)return null
let top=0
for(let index=0;index<items.length;index++)if(lay.tops[index]<=scrollTop)top=index
const head=items[top].type==="head"?top:items.map((item,index)=>index<top&&item.type==="head"&&item.key===items[top].section?index:-1).reduce((best,index)=>Math.max(best,index),-1)
return head>=0&&lay.tops[head]<scrollTop?items[head]:null
}
const sweep=[]
for(let scrollTop=0;scrollTop<=lay.total;scrollTop+=3)sweep.push(scrollTop)
sweep.concat(sweep.slice().reverse(),[0,lay.total,lay.tops[Math.floor(items.length/2)]+1,7,lay.total-1]).forEach((scrollTop)=>{
list.scrollTop=scrollTop
update()
stickyChecks++
const expected=expectedAt(scrollTop)
const shown=sticky.hiddenNow?null:sticky.innerHTML
const wanted=expected?(expected.title||expected.label)+"|"+expected.count:null
if(shown!==wanted||(expected&&items[Number(sticky.dataset.i)]!==expected))stickyProblems.push(scenario.view+"/"+scenario.density+" at "+scrollTop+": shows "+shown+", wants "+wanted)
})
})
check("B-23: the sweep ran over real scroll positions",stickyChecks>2000,String(stickyChecks))
eq("B-23: the pinned header always shows the label and count of the section under it (not reproducible, kept as a guard)",stickyProblems.slice(0,5),[])
console.log((failed?"FAIL":"ok")+": notes ui fixes 3.2, "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((error)=>{console.log("FAIL: "+(error&&error.stack||error));process.exit(1)})
