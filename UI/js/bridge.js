// WebKitGTK drops ::-webkit-scrollbar styling once scrollbar-width/color are set, so those are applied to Chromium only (see base.css).
if(typeof document!=="undefined"&&typeof navigator!=="undefined"&&!/\bChrom(e|ium)\//.test(navigator.userAgent))document.documentElement.classList.add("engine-webkit")
// A file dropped where no drop zone handled it would make the webview navigate to that file and replace the app; refuse it.
if(typeof window!=="undefined"&&window.addEventListener){
const loyaHasFiles=(e)=>!!(e.dataTransfer&&Array.prototype.indexOf.call(e.dataTransfer.types||[],"Files")>=0)
window.addEventListener("dragover",(e)=>{if(loyaHasFiles(e)&&!e.defaultPrevented){e.preventDefault();e.dataTransfer.dropEffect="none"}})
window.addEventListener("drop",(e)=>{if(loyaHasFiles(e)&&!e.defaultPrevented)e.preventDefault()})
}
function bridgeResolve(path){
let obj=window.pywebview&&window.pywebview.api
if(!obj)return null
let ctx=null
const parts=path.split(".")
for(let i=0;i<parts.length;i++){
ctx=obj
obj=obj[parts[i]]
if(obj===undefined||obj===null)return null
}
return {fn:obj,ctx:ctx}
}
function bridgeCall(path,args){
args=args||[]
return typeof BridgeScheduler!=="undefined"?BridgeScheduler.call(path,args,bridgeCallNow):bridgeCallNow(path,args)
}
function bridgeCallNow(path,args){
args=args||[]
return new Promise((resolve,reject)=>{
function run(){
const target=bridgeResolve(path)
if(!target||typeof target.fn!=="function"){reject(new Error("bridge method missing: "+path));return}
Promise.resolve(target.fn.apply(target.ctx,args)).then(resolve).catch(reject)
}
if(window.pywebview&&window.pywebview.api)run()
else window.addEventListener("pywebviewready",run,{once:true})
})
}
function loyaDropHasFiles(e){
const types=Array.from((e&&e.dataTransfer&&e.dataTransfer.types)||[])
return types.indexOf("Files")>=0||(types.indexOf("text/uri-list")>=0&&document.documentElement.classList.contains("engine-webkit"))
}
function loyaDroppedFiles(e){
const transfer=e&&e.dataTransfer
const files=transfer&&transfer.files?Array.from(transfer.files):[]
if(files.length||!loyaDropHasFiles(e))return Promise.resolve(files)
return bridgeCall("importExport.take_dropped").then((list)=>(list||[]).map((item)=>{const raw=atob(item.b64||"");const bytes=new Uint8Array(raw.length);for(let index=0;index<raw.length;index++)bytes[index]=raw.charCodeAt(index);return new File([bytes],item.name,{type:loyaDropMimeType(item.name)})}))
}
const LOYA_DROP_MIME_TYPES={png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",gif:"image/gif",webp:"image/webp",svg:"image/svg+xml",bmp:"image/bmp",pdf:"application/pdf",txt:"text/plain",log:"text/plain",md:"text/markdown",csv:"text/csv",tsv:"text/tab-separated-values",json:"application/json",xml:"application/xml",html:"text/html",htm:"text/html",zip:"application/zip"}
function loyaDropMimeType(name){const match=/\.([a-z0-9]+)$/i.exec(String(name||""));return (match&&LOYA_DROP_MIME_TYPES[match[1].toLowerCase()])||""}
