const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok){passed++;return}failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}
function makeContext(webkit,dropped){
const calls=[]
const context={console,Promise,File,Uint8Array,atob,navigator:{userAgent:webkit?"Mozilla/5.0 AppleWebKit/605.1.15":"Mozilla/5.0 Chrome/120.0"},document:{documentElement:{classList:{list:new Set(),add(name){this.list.add(name)},contains(name){return this.list.has(name)}}}},window:{addEventListener(){},pywebview:{api:{importExport:{take_dropped:()=>{calls.push("take_dropped");return dropped}}}}}}
vm.createContext(context)
vm.runInContext(read("UI","js","bridge.js"),context,{filename:"bridge.js"})
context.calls=calls
return context
}
const dragEvent=(types,files)=>({dataTransfer:{types,files:files||[],getData:()=>""}})
async function main(){
const linux=makeContext(true,[{name:"shot.PNG",b64:Buffer.from("png").toString("base64")},{name:"notes.txt",b64:Buffer.from("hello").toString("base64")}])
check("webkit: a file manager drag with only a uri list counts as files",linux.loyaDropHasFiles(dragEvent(["text/uri-list"]))===true&&linux.loyaDropHasFiles(dragEvent(["text/plain"]))===false)
const files=await linux.loyaDroppedFiles(dragEvent(["text/uri-list"]))
check("webkit: dropped files come from the bridge",linux.calls.join()==="take_dropped"&&files.length===2&&files[0].name==="shot.PNG",linux.calls)
check("webkit: dropped files carry a type from the extension",files[0].type==="image/png"&&files[1].type==="text/plain",files.map((file)=>file.type))
check("type: unknown extension is empty",linux.loyaDropMimeType("scan.nmap")===""&&linux.loyaDropMimeType("a.jpeg")==="image/jpeg"&&linux.loyaDropMimeType("")==="")
const chromium=makeContext(false,[])
const own=new File(["x"],"own.png",{type:"image/png"})
const direct=await chromium.loyaDroppedFiles(dragEvent(["Files"],[own]))
check("chromium: page files are used as they are",direct.length===1&&direct[0]===own&&chromium.calls.length===0)
check("chromium: a uri list alone is not a file drop",chromium.loyaDropHasFiles(dragEvent(["text/uri-list"]))===false)
const notesSource=read("UI","js","pages","notes.js")
const carries=notesSource.match(/function notesDropCarriesFiles\(e\)\{[\s\S]*?\n\}\nfunction notesDropIsFileUris\(e\)\{[\s\S]*?\n\}/)
check("notes: the drop helper exists",!!carries)
if(carries){
vm.runInContext(carries[0],linux)
check("notes: a file manager drag carries files",linux.notesDropCarriesFiles(dragEvent(["text/uri-list"]))===true&&linux.notesDropCarriesFiles(dragEvent(["Files","text/uri-list"]))===true)
check("notes: a link dragged inside the page is left to the editor",linux.notesDropCarriesFiles(dragEvent(["text/uri-list","text/html"]))===false)
const dropEvent=(types,uris,html)=>({type:"drop",dataTransfer:{types,files:[],getData:(kind)=>kind==="text/uri-list"?uris:kind==="text/html"?(html||""):""}})
check("notes: a Thunar drop on WebKitGTK (uri list plus html, file uris) carries files",linux.notesDropCarriesFiles(dropEvent(["text/uri-list","text/html"],"file:///tmp/a.txt\r\nfile:///tmp/b.png"))===true)
check("notes: WebKitGTK hides the file uri list from the page, the file shows only as link text in the html",linux.notesDropCarriesFiles(dropEvent(["text/uri-list","text/html"],"",'<a style="color: red;">file:///tmp/loya-audit/p3-drop-note.txt</a>'))===true&&linux.notesDropCarriesFiles(dropEvent(["text/uri-list","text/html"],"",'<a href="https://example.com">https://example.com</a>'))===false)
check("notes: a dropped web link with html is still left to the editor",linux.notesDropCarriesFiles(dropEvent(["text/uri-list","text/html"],"https://example.com/a"))===false&&linux.notesDropCarriesFiles(dropEvent(["text/uri-list","text/html"],"file:///tmp/a.txt\nhttps://example.com/a"))===false)
}
const zones=[["UI","js","pages","notes.js"],["UI","js","components","report-evidence.js"],["UI","js","pages","reporting.js"],["UI","js","pages","reporting_widgets.js"],["UI","js","pages","reporting_export.js"],["UI","js","pages","settings.js"],["UI","js","pages","chains_flow.js"],["UI","js","pages","targets_import.js"],["UI","js","pages","profiles_transfer.js"]]
zones.forEach((parts)=>{
const text=read(...parts)
const name=parts.join("/")
check(name+": drops go through loyaDroppedFiles",text.includes("loyaDroppedFiles(e)")||text.includes("loyaDroppedFiles(event)"))
check(name+": no drop handler reads dataTransfer.files on its own",!/addEventListener\("drop"[^\n]*dataTransfer\.files/.test(text)&&!/dataTransfer\.files\[0\]/.test(text))
})
check("chain import: the dialog takes a dropped file",/pop\.addEventListener\("drop"[^\n]*loyaDroppedFiles\(e\)\.then\(\(files\)=>readChainFile\(files\[0\]\)\)/.test(read("UI","js","pages","chains_flow.js")))
check("report editor: a dropped file on Linux still has to be an image",/loyaDroppedFiles\(e\)\.then\(\(dropped\)=>\{[\s\S]{0,120}IMG_TYPES/.test(read("UI","js","pages","reporting_widgets.js")))
console.log("drop_zones: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}
main().catch((err)=>{console.log("FAIL: "+(err&&err.stack||err));process.exit(1)})
