const NotesDesktop=(function(){
const Sidebar=typeof NotesSidebar!=="undefined"?NotesSidebar:require("./notes_sidebar_core.js")
const LAYOUTS=Sidebar.DESKTOP_LAYOUTS
const SORTS=["name","updated","tags"]
const DIRECTIONS=["asc","desc"]
const ROOT=""
const ROOT_LABEL="Notes"
const HISTORY_LIMIT=50
const NAME_LIMIT=300
const METRICS={icons:{cellWidth:116,cellHeight:112,gap:6,padding:10},details:{cellWidth:0,cellHeight:34,gap:0,padding:10}}
function pickFrom(value,allowed,fallback){
const text=String(value||"").toLowerCase()
return allowed.indexOf(text)>=0?text:fallback
}
function normLayout(value){return pickFrom(value,LAYOUTS,"icons")}
function normSort(value){return pickFrom(value,SORTS,"name")}
function normDirection(value){return pickFrom(value,DIRECTIONS,"asc")}
function metrics(layout){return METRICS[normLayout(layout)]}
function visibleNotes(notes){return (notes||[]).filter((note)=>note&&!note.archived)}
function countNotes(nodes){
let sum=0
nodes.forEach((node)=>{
node.total=node.rows.length+countNotes(node.children)
node.latest=node.children.reduce((latest,child)=>Math.max(latest,child.latest),node.rows.reduce((latest,note)=>Math.max(latest,Number(note.updated_ts)||0),0))
sum+=node.total
})
return sum
}
function buildTree(notes,groups,nested){
const tree=Sidebar.groupTree(Sidebar.groupNames(notes,groups),nested!==false,null)
const rootNotes=[]
visibleNotes(notes).forEach((note)=>{
const name=Sidebar.norm(note.group_name)
const node=name?tree.byKey.get(name.toLowerCase()):null
if(node)node.rows.push(note)
else rootNotes.push(note)
})
countNotes(tree.children)
return {children:tree.children,byKey:tree.byKey,rootNotes,nested:nested!==false}
}
function resolvePath(tree,key){
let path=String(key||"").toLowerCase()
while(path&&!tree.byKey.has(path)){
const cut=path.lastIndexOf("/")
path=cut<0?ROOT:path.slice(0,cut)
}
return path
}
function parentKey(tree,key){
const node=key?tree.byKey.get(key):null
return node?node.parent:ROOT
}
function groupOfKey(tree,key){
if(!key)return ROOT
const node=tree.byKey.get(key)
return node?node.name:null
}
function breadcrumb(tree,key){
const parts=[]
let node=key?tree.byKey.get(key):null
while(node){
parts.unshift({key:node.key,label:node.label,group:node.name})
node=node.parent?tree.byKey.get(node.parent):null
}
return [{key:ROOT,label:ROOT_LABEL,group:ROOT}].concat(parts)
}
function tagList(note){return Sidebar.splitTags(note&&note.tags)}
function folderItem(node){return {type:"folder",key:"folder:"+node.key,path:node.key,parent:node.parent,name:node.name,label:node.label,real:node.real,count:node.total,folders:node.children.length,latest:node.latest||0}}
function noteItem(note){return {type:"note",key:"note:"+note.id,label:String(note.note_name===undefined||note.note_name===null?"":note.note_name),note,tags:tagList(note)}}
function sortNotes(notes,sort,direction){
const field=normSort(sort),sign=normDirection(direction)==="desc"?-1:1
const byName=(a,b)=>Sidebar.cmpText(a.note_name,b.note_name)||a.id-b.id
const value=(note)=>field==="updated"?Number(note.updated_ts)||0:tagList(note).length
return notes.slice().sort((a,b)=>field==="name"?byName(a,b)*sign:(value(a)-value(b))*sign||byName(a,b))
}
function listFolder(tree,key,sort,direction){
const node=key?tree.byKey.get(key):null
if(key&&!node)return []
const folders=(node?node.children:tree.children).map(folderItem).sort((a,b)=>Sidebar.cmpText(a.label,b.label)||Sidebar.cmpText(a.path,b.path))
if(normSort(sort)==="name"&&normDirection(direction)==="desc")folders.reverse()
return folders.concat(sortNotes(node?node.rows:tree.rootNotes,sort,direction).map(noteItem))
}
function indexOfKey(items,key){
for(let index=0;index<items.length;index++)if(items[index].key===key)return index
return -1
}
function plural(count,word){return count+" "+word+(count===1?"":"s")}
function countLabel(items){
const folders=items.filter((item)=>item.type==="folder").length,notes=items.length-folders
if(!items.length)return "Empty"
return [folders?plural(folders,"folder"):"",notes?plural(notes,"note"):""].filter(Boolean).join(", ")
}
function folderCountLabel(item){
const parts=[]
if(item.folders)parts.push(plural(item.folders,"folder"))
parts.push(plural(item.count,"note"))
return parts.join(", ")
}
function columnsFor(width,layout){
const size=metrics(layout)
if(!size.cellWidth)return 1
return Math.max(1,Math.floor((Math.max(0,Number(width)||0)-size.padding*2+size.gap)/(size.cellWidth+size.gap)))
}
function rowCount(count,columns){return Math.ceil(Math.max(0,count)/Math.max(1,columns))}
function rowHeight(layout){
const size=metrics(layout)
return size.cellHeight+size.gap
}
function windowRange(count,columns,layout,scrollTop,viewHeight,overscanRows){
const rows=rowCount(count,columns),step=rowHeight(layout),size=metrics(layout)
if(!rows)return {start:0,end:-1,offset:0,height:0}
const over=overscanRows===undefined?3:overscanRows
const top=Math.max(0,Number(scrollTop)||0),view=Math.max(0,Number(viewHeight)||0)
const firstRow=Math.max(0,Math.min(rows-1,Math.floor(top/step)-over))
const lastRow=Math.max(firstRow,Math.min(rows-1,Math.floor((top+view)/step)+over))
return {start:firstRow*columns,end:Math.min(count-1,(lastRow+1)*columns-1),offset:firstRow*step,height:rows*step-size.gap+size.padding*2}
}
function scrollFor(index,columns,layout,scrollTop,viewHeight){
const step=rowHeight(layout),size=metrics(layout)
const top=Math.floor(Math.max(0,index)/Math.max(1,columns))*step,bottom=top+size.cellHeight+size.padding*2
const current=Math.max(0,Number(scrollTop)||0),view=Math.max(0,Number(viewHeight)||0)
if(top<current)return top
if(bottom>current+view)return Math.max(0,bottom-view)
return current
}
function moveIndex(count,index,columns,key,pageRows){
if(!count)return -1
const wide=Math.max(1,columns),last=count-1
if(key==="Home")return 0
if(key==="End")return last
if(index<0||index>last)return key==="ArrowUp"||key==="ArrowLeft"||key==="PageUp"?last:0
if(key==="ArrowLeft")return Math.max(0,index-1)
if(key==="ArrowRight")return Math.min(last,index+1)
if(key==="ArrowUp")return index-wide>=0?index-wide:index
if(key==="ArrowDown"){
if(index+wide<=last)return index+wide
return Math.floor(index/wide)<Math.floor(last/wide)?last:index
}
const jump=Math.max(1,pageRows||1)*wide
if(key==="PageUp"){
let target=index-jump
while(target<0)target+=wide
return Math.min(target,index)
}
if(key==="PageDown"){
let target=index+jump
while(target>last)target-=wide
return Math.max(target,index)
}
return index
}
function typeAhead(items,index,text){
const query=String(text||"").toLowerCase()
if(!query||!items.length)return -1
const from=query.length===1?index+1:Math.max(0,index)
for(let step=0;step<items.length;step++){
const at=(from+step+items.length)%items.length
if(String(items[at].label).toLowerCase().indexOf(query)===0)return at
}
return -1
}
function dropAllowed(note,group){
if(!note||group===null||group===undefined)return false
return Sidebar.norm(group).toLowerCase()!==Sidebar.norm(note.group_name).toLowerCase()
}
function pushHistory(history,key){
const list=(history||[]).slice()
if(list[list.length-1]!==key)list.push(key)
return list.slice(-HISTORY_LIMIT)
}
function popHistory(history,tree){
const list=(history||[]).slice()
while(list.length){
const key=list.pop()
if(!key||tree.byKey.has(key))return {history:list,key}
}
return {history:list,key:null}
}
function nextSort(sort,direction,clicked){
const field=normSort(clicked)
if(field!==normSort(sort))return {sort:field,direction:field==="name"?"asc":"desc"}
return {sort:field,direction:normDirection(direction)==="asc"?"desc":"asc"}
}
function rangeKeys(items,anchorKey,toKey){
const to=indexOfKey(items,toKey)
if(to<0)return []
const from=indexOfKey(items,anchorKey)
const start=from<0?to:Math.min(from,to),end=from<0?to:Math.max(from,to)
return items.slice(start,end+1).map((item)=>item.key)
}
function toggleKey(keys,key){
const list=(keys||[]).slice(),at=list.indexOf(key)
if(at<0)list.push(key)
else list.splice(at,1)
return list
}
function keepKeys(items,keys){
const live=new Set(items.map((item)=>item.key))
return (keys||[]).filter((key,index,list)=>live.has(key)&&list.indexOf(key)===index)
}
function selectedItems(items,keys){
const chosen=new Set(keys||[])
return items.filter((item)=>chosen.has(item.key))
}
function bandIndices(count,columns,layout,width,band){
const size=metrics(layout),step=rowHeight(layout),wide=Math.max(1,columns),rows=rowCount(count,wide),out=[]
if(!rows||!band)return out
const left=Math.min(band.left,band.right),right=Math.max(band.left,band.right),top=Math.min(band.top,band.bottom),bottom=Math.max(band.top,band.bottom)
const firstRow=Math.max(0,Math.ceil((top-size.padding-size.cellHeight)/step)),lastRow=Math.min(rows-1,Math.floor((bottom-size.padding)/step))
let firstColumn=0,lastColumn=0
if(size.cellWidth){
const pitch=size.cellWidth+size.gap
firstColumn=Math.max(0,Math.ceil((left-size.padding-size.cellWidth)/pitch))
lastColumn=Math.min(wide-1,Math.floor((right-size.padding)/pitch))
}else if(right<size.padding||left>Math.max(size.padding,(Number(width)||0)-size.padding))return out
for(let row=firstRow;row<=lastRow;row++)for(let column=firstColumn;column<=lastColumn;column++){
const index=row*wide+column
if(index<count)out.push(index)
}
return out
}
function dragItems(items,keys,key,nested){
const index=indexOfKey(items,key)
if(index<0)return []
const chosen=(keys||[]).indexOf(key)>=0&&keys.length>1?selectedItems(items,keys):[items[index]]
return chosen.filter((entry)=>entry.type==="note"||!!nested)
}
function insideFolder(path,folderPath){return path===folderPath||String(path).indexOf(folderPath+"/")===0}
function dropPlan(dragged,targetPath,targetGroup,nested){
if(targetGroup===null||targetGroup===undefined||!dragged||!dragged.length)return null
const notes=[],folders=[]
for(const entry of dragged){
if(entry.type==="note"){
if(dropAllowed(entry.note,targetGroup))notes.push(entry.note)
continue
}
if(!nested||insideFolder(targetPath,entry.path))return null
if(entry.parent!==targetPath)folders.push(entry)
}
return notes.length||folders.length?{notes,folders,group:targetGroup}:null
}
function pinPlan(notes){
const list=notes||[],pin=list.some((note)=>!note.pinned)
return {pin,notes:list.filter((note)=>!!note.pinned!==pin)}
}
function selectionSummary(entries){
const folders=(entries||[]).filter((entry)=>entry.type==="folder").length,notes=(entries||[]).length-folders
return [folders?plural(folders,"folder"):"",notes?plural(notes,"note"):""].filter(Boolean).join(" and ")||"nothing"
}
function renameValue(label,value){
const next=Sidebar.norm(value)
return !next||next===label||next.length>NAME_LIMIT?null:next
}
function commonGroup(notes){
const names=Array.from(new Set((notes||[]).map((note)=>Sidebar.norm(note.group_name).toLowerCase())))
return names.length===1&&notes.length?Sidebar.norm(notes[0].group_name):""
}
function stepHistory(from,to,tree,current){
let step=popHistory(from,tree)
while(step.key!==null&&step.key===current)step=popHistory(step.history,tree)
if(step.key===null)return {from:step.history,to:(to||[]).slice(),key:null}
return {from:step.history,to:pushHistory(to,current),key:step.key}
}
function navigationButton(event){
if(!event)return ""
if(event.button===3||event.key==="BrowserBack")return "back"
if(event.button===4||event.key==="BrowserForward")return "forward"
if(event.altKey&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&event.key==="ArrowLeft")return "back"
if(event.altKey&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&event.key==="ArrowRight")return "forward"
return ""
}
function groupPathLabel(group,nested){
const parts=nested?Sidebar.pathParts(group):[Sidebar.norm(group)].filter(Boolean)
return parts.length?[ROOT_LABEL].concat(parts).join(" > "):ROOT_LABEL
}
function cardTime(stamp,now,format){
const value=Number(stamp)||0
if(!value)return "Unknown"
const exact=typeof format==="function"?String(format(value)||""):""
const relative=Sidebar.relTimeLong(value,now)
return exact&&relative?exact+" ("+relative+")":exact||relative
}
function noteCard(note,nested,now,format){
const tags=tagList(note),linked=Array.isArray(note.linked_targets)?note.linked_targets.length:0,words=Math.max(0,Math.round(Number(note.words)||0))
return {kind:"note",title:String(note.note_name===undefined||note.note_name===null?"":note.note_name),color:"",tags,lines:[
{label:"Folder",value:groupPathLabel(note.group_name,nested)},
{label:"Created",value:cardTime(note.created_ts,now,format)},
{label:"Updated",value:cardTime(note.updated_ts,now,format)},
{label:"Size",value:plural(words,"word")},
{label:"Pinned",value:note.pinned?"Yes":"No"},
{label:"Targets",value:linked?plural(linked,"linked target"):"None linked"}
]}
}
function folderCard(item,color,nested,now,format){
return {kind:"folder",title:String(item.label),color:Sidebar.normHex(color),tags:[],lines:[
{label:"Path",value:groupPathLabel(item.name,nested)},
{label:"Notes",value:plural(item.count,"note")+(item.folders?", sub folders included":"")},
{label:"Sub folders",value:String(item.folders)},
{label:"Updated",value:item.latest?cardTime(item.latest,now,format):"No notes yet"},
{label:"Colour",value:Sidebar.normHex(color)||"Default"}
]}
}
function clipEntries(entries){
return (entries||[]).map((entry)=>entry.type==="folder"?{type:"folder",key:entry.key,label:entry.label,path:entry.path,parent:entry.parent,name:entry.name}:{type:"note",key:entry.key,label:entry.label,note:{id:entry.note.id,note_name:entry.note.note_name,group_name:entry.note.group_name}})
}
function liveClip(clip,notes,tree){
if(!clip||(clip.mode!=="copy"&&clip.mode!=="cut"))return null
const byId=new Map((notes||[]).map((note)=>[note.id,note]))
const entries=(clip.entries||[]).map((entry)=>{
if(entry.type==="folder"){
const node=tree.byKey.get(entry.path)
return node?{type:"folder",key:entry.key,label:node.label,path:node.key,parent:node.parent,name:node.name}:null
}
const note=byId.get(entry.note.id)
return note?{type:"note",key:entry.key,label:String(note.note_name),note}:null
}).filter(Boolean)
return entries.length?{mode:clip.mode,entries}:null
}
function pastePlan(clip,targetPath,targetGroup,nested){
if(!clip||!clip.entries||!clip.entries.length||targetGroup===null||targetGroup===undefined)return null
if(clip.mode==="cut"){
const plan=dropPlan(clip.entries,targetPath,targetGroup,nested)
return plan?{mode:"cut",notes:plan.notes,folders:plan.folders,group:targetGroup}:null
}
const notes=clip.entries.filter((entry)=>entry.type==="note").map((entry)=>entry.note)
const folders=clip.entries.filter((entry)=>entry.type==="folder"&&(!!nested||targetPath===ROOT))
return notes.length||folders.length?{mode:"copy",notes,folders,group:targetGroup}:null
}
function exportRequest(entries,baseGroup){
const list=entries||[]
return {ids:list.filter((entry)=>entry.type==="note").map((entry)=>entry.note.id),groups:list.filter((entry)=>entry.type==="folder").map((entry)=>entry.name),base:Sidebar.norm(baseGroup)}
}
return {LAYOUTS,SORTS,DIRECTIONS,ROOT,ROOT_LABEL,METRICS,HISTORY_LIMIT,normLayout,normSort,normDirection,metrics,visibleNotes,buildTree,resolvePath,parentKey,groupOfKey,breadcrumb,tagList,listFolder,sortNotes,indexOfKey,countLabel,folderCountLabel,columnsFor,rowCount,rowHeight,windowRange,scrollFor,moveIndex,typeAhead,dropAllowed,pushHistory,popHistory,nextSort,rangeKeys,toggleKey,keepKeys,selectedItems,bandIndices,dragItems,insideFolder,dropPlan,pinPlan,selectionSummary,renameValue,commonGroup,NAME_LIMIT,stepHistory,navigationButton,groupPathLabel,cardTime,noteCard,folderCard,clipEntries,liveClip,pastePlan,exportRequest}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=NotesDesktop
