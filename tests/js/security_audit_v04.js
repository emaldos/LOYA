const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const NotesPro=require(path.join(ROOT,"UI","js","pages","notes_pro_core.js"))
const notesProSource=fs.readFileSync(path.join(ROOT,"UI","js","pages","notes_pro.js"),"utf8")
const contextMenuSource=fs.readFileSync(path.join(ROOT,"UI","js","components","context-menu.js"),"utf8")
let passed=0,failed=0
function check(name,condition,detail){if(condition){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function grab(source,name){
const start=source.indexOf("function "+name+"(")
if(start<0)throw new Error("missing "+name)
const next=source.indexOf("\nfunction ",start+1)
return source.slice(start,next<0?undefined:next)
}
class FakeElement{
constructor(tagName,attributes,children){this.nodeType=1;this.tagName=tagName;this.attributeMap=new Map(Object.entries(attributes||{}));this.childNodes=[];this.parentNode=null;(children||[]).forEach((child)=>this.appendChild(child));this.classList={add:()=>{},remove:()=>{}};this.dataset={}}
get attributes(){return Array.from(this.attributeMap.entries()).map(([name,value])=>({name,value}))}
getAttribute(name){return this.attributeMap.has(name)?this.attributeMap.get(name):null}
setAttribute(name,value){this.attributeMap.set(name,String(value))}
removeAttribute(name){this.attributeMap.delete(name)}
hasAttribute(name){return this.attributeMap.has(name)}
appendChild(child){child.parentNode=this;this.childNodes.push(child);return child}
remove(){if(this.parentNode)this.parentNode.childNodes=this.parentNode.childNodes.filter((node)=>node!==this)}
get firstChild(){return this.childNodes[0]||null}
querySelectorAll(){return this.childNodes.filter((node)=>node.hasAttribute&&node.hasAttribute("data-loya-file-src"))}
}
const sanitizeNode=new Function("NotesPro","notesState","document",grab(notesProSource,"notesProRemoteImagesBlocked")+"\n"+grab(notesProSource,"notesProBlockRemoteImg")+"\n"+grab(notesProSource,"notesProSanitizeNode")+"\nreturn notesProSanitizeNode")(NotesPro,{prefs:{block_remote_images:true}},{})
const attachmentsForSave=new Function("NotesPro","document",grab(notesProSource,"notesProAttachmentsForSave")+"\nreturn notesProAttachmentsForSave")(NotesPro,{addEventListener(){}})
const windowsRules=!NotesPro.sanLocalFileUrl("file:///home/test/a.png")
;["file://attacker.example/share/pixel.png","file:///%5C%5Cattacker.example/x.png"].concat(windowsRules?["file:////attacker.example/share/x.png"]:[]).forEach((smuggledSource)=>{
const smuggled=new FakeElement("IMG",{src:"data:image/png;base64,AAAA","data-loya-file-src":smuggledSource})
sanitizeNode(new FakeElement("DIV",{},[smuggled]),"render")
check("SA-151 render never restores a UNC data-loya-file-src: "+smuggledSource,smuggled.getAttribute("src")!==smuggledSource,smuggled.getAttribute("src"))
const saved=new FakeElement("IMG",{src:"data:image/png;base64,AAAA","data-loya-file-src":smuggledSource})
attachmentsForSave(new FakeElement("DIV",{},[saved]))
check("SA-151 save never restores a UNC data-loya-file-src: "+smuggledSource,saved.getAttribute("src")!==smuggledSource&&!saved.hasAttribute("data-loya-file-src"),saved.getAttribute("src"))
})
const localSource=windowsRules?"file:///C:/Users/test/LOYA/Data/Attachments/1/0123456789abcdef.png":"file:///home/test/LOYA/Data/Attachments/1/0123456789abcdef.png"
const local=new FakeElement("IMG",{src:"data:image/png;base64,AAAA","data-loya-file-src":localSource})
sanitizeNode(new FakeElement("DIV",{},[local]),"render")
check("SA-151 a local attachment URL is still restored",local.getAttribute("src")===localSource,local.getAttribute("src"))
check("SA-151 annotation reset checks the stored attachment URL",/attachmentUrl&&NotesPro\.sanUrl\(fig\.dataset\.attachmentUrl,"src"\)!==null\)img\.src=/.test(notesProSource))
const created=[]
function fakeElement(tagName){const element={tagName:String(tagName).toUpperCase(),style:{},children:[],className:"",textContent:"",appendChild(child){this.children.push(child);return child},addEventListener(){}};Object.defineProperty(element,"innerHTML",{set(value){element.htmlWritten=value},get(){return element.htmlWritten||""}});created.push(element);return element}
const fakeDocument={getElementById(){return null},createElement:fakeElement,body:{appendChild(){}},addEventListener(){},removeEventListener(){}}
const openContextMenu=new Function("document","window","setTimeout",contextMenuSource+"\nreturn openContextMenu")(fakeDocument,{innerHeight:800,innerWidth:1200},()=>{})
const hostileLabel='<img src=x onerror="pywebview.api.terminal.run(1)"> (profile)'
openContextMenu([{label:hostileLabel,icon:'command-line" onmouseover="x',fn(){}}],10,10)
const button=created.find((element)=>element.tagName==="BUTTON")
check("SA-166 menu buttons never get HTML",button&&!button.htmlWritten,button&&button.htmlWritten)
const labelSpan=button&&button.children.find((child)=>child.tagName==="SPAN")
check("SA-166 the label is set as text",labelSpan&&labelSpan.textContent===hostileLabel)
const icon=button&&button.children.find((child)=>child.tagName==="I")
check("SA-166 the icon class keeps safe characters only",icon&&icon.className==="icon icon-command-lineonmouseoverx",icon&&icon.className)
const terminalSource=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
const miniSource=fs.readFileSync(path.join(ROOT,"UI","js","windows","mini.js"),"utf8")
check("SA-166 callers no longer pre-escape labels",!/label:termEscapeHtml\(/.test(terminalSource)&&!/label:"Open: "\+miniEscapeHtml\(/.test(miniSource))
console.log("security_audit_v04: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
