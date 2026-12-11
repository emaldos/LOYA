const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const {LoyaExtensions}=require(path.join(ROOT,"UI","js","components","extension-points.js"))
global.LoyaExtensions=LoyaExtensions
const toasts=[]
global.showToast=(message,type)=>toasts.push({message,type})
global.bridgeResolve=()=>null
global.bridgeCall=()=>Promise.reject(new Error("no bridge"))
const {LoyaEvidenceManifest:Manifest}=require(path.join(ROOT,"UI","js","components","evidence-manifest.js"))
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("    FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
function main(){
check("settings card registered in the Security section",LoyaExtensions.list("settings.cards").some((spec)=>spec.id==="evidence-manifest-key"&&spec.section==="security"&&typeof spec.mount==="function"))
const action=LoyaExtensions.list("projects.actions").find((spec)=>spec.id==="evidence-manifest")
check("project action registered and open for archived projects",!!action&&action.label==="Evidence manifest"&&action.allowArchived===true&&typeof action.run==="function")
check("a report wins over a project in the scope",JSON.stringify(Manifest.scopeOf({reportId:4,projectUid:"pj_1"}))===JSON.stringify({report_id:4}))
check("project scope",JSON.stringify(Manifest.scopeOf({projectUid:"pj_1"}))===JSON.stringify({project_uid:"pj_1"}))
check("empty scope",JSON.stringify(Manifest.scopeOf({reportId:""}))==="{}"&&JSON.stringify(Manifest.scopeOf(null))==="{}")
check("opening without a scope only tells the operator",Manifest.open({})===null&&toasts.length===1&&toasts[0].type==="error")
check("opening without the bridge only tells the operator",Manifest.open({reportId:1})===null&&toasts.length===2)
const lines=Manifest.countLines({evidence:1,changed:2,withheld:1,recording_in_progress:1,not_found:3})
check("count lines name every left out group",lines.length===5&&/^1 evidence item will/.test(lines[0])&&/2 items no longer match/.test(lines[1])&&/withheld/.test(lines[2])&&/still running/.test(lines[3])&&/3 linked items/.test(lines[4]),lines)
check("count lines stay short when all is well",Manifest.countLines({evidence:12}).length===1&&/^12 evidence items/.test(Manifest.countLines({evidence:12})[0]))
check("key line before the first key",/No signing key yet/.test(Manifest.keyLine({active:null})))
check("key line shows the fingerprint and where the key is",Manifest.keyLine({active:{fingerprint_text:"0a1b2c3d 4e5f6071",store_label:"OS keyring"}})==="Signed with key 0a1b2c3d 4e5f6071 (OS keyring).")
check("key line says loudly when the private key is missing",/missing on this computer/.test(Manifest.keyLine({active:{fingerprint_text:"0a1b2c3d",store_label:"OS keyring",lost:true}}))&&/0a1b2c3d/.test(Manifest.keyLine({active:{fingerprint_text:"0a1b2c3d",lost:true}})))
check("key warnings are listed as text",JSON.stringify(Manifest.keyWarnings({warnings:["The private signing key is gone"]}))==='["The private signing key is gone"]'&&Manifest.keyWarnings(null).length===0)
check("sizes",Manifest.sizeText(12)==="12 B"&&Manifest.sizeText(2048)==="2.0 KB"&&Manifest.sizeText(3*1024*1024)==="3.0 MB")
const source=fs.readFileSync(path.join(ROOT,"UI","js","components","evidence-manifest.js"),"utf8")
check("style: no blank lines, comments, long dashes or innerHTML",!/\n\s*\n/.test(source)&&!/(^|[^:])\/\/|\/\*/.test(source)&&!new RegExp("["+String.fromCharCode(8211,8212)+"]").test(source)&&!source.includes("innerHTML")&&!source.includes("style="))
check("the page never asks for a private key",!/private_key|export_private|signing_key\b/.test(source))
const css=fs.readFileSync(path.join(ROOT,"UI","css","evidence-manifest.css"),"utf8")
check("css one rule per line and WebKitGTK safe",css.split("\n").filter(Boolean).every((line)=>/^[^{}]+\{[^{}]*\}$/.test(line)&&/^(\.evm-|\[data-theme="light"\] \.evm-)/.test(line))&&!/:has\(|color-mix|@container/.test(css))
const exportSource=fs.readFileSync(path.join(ROOT,"UI","js","pages","reporting_export.js"),"utf8")
check("the report export dialog offers the manifest",exportSource.includes('{label:"Evidence manifest...",left:true,keepOpen:true')&&exportSource.includes("LoyaEvidenceManifest.open({reportId:report.id"))
console.log((failed?"FAIL":"PASS")+" evidence_manifest: "+passed+" passed, "+failed+" failed")
if(failed)process.exit(1)
}
main()
