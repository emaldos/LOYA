function cpkEscape(value){return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")}
function cpkBridge(path,args){return typeof bridgeCall==="function"?bridgeCall(path,args||[]):Promise.reject(new Error("bridge unavailable"))}
function cpkToast(message,kind){if(typeof showToast==="function")showToast(message,kind)}
function cpkError(error,fallback){return error&&error.message?String(error.message):fallback}
function cpkPlural(count,word){return count+" "+word+(count===1?"":"s")}
function cpkWatch(callback){const boxes=document.querySelectorAll(".confirm-overlay .confirm-box");const box=boxes[boxes.length-1];if(box)callback(box)}
function cpkKeyHtml(key){
const known=!!(key&&key.known)
return '<div class="cpk-key '+(known?"cpk-key-known":"cpk-key-unknown")+'"><div class="cpk-key-head"><i class="icon icon-'+(known?"shield":"key")+'"></i><span>'+(known?"Signed with a key this install knows":"Signed with an unknown key")+'</span></div><div class="cpk-key-fingerprint">'+cpkEscape(key&&key.fingerprint_text)+"</div>"+(known?"":'<div class="cpk-note">'+cpkEscape(key&&key.message)+'</div><label class="cpk-check"><input type="checkbox" class="cpk-accept-key"> I checked this fingerprint with the author</label>')+"</div>"
}
function cpkChainRow(chain){
const notes=[]
if(chain.scripts)notes.push(cpkPlural(chain.scripts,"script node"))
if(chain.raw&&chain.raw.length)notes.push("uses ${raw:...}")
if(chain.conflict)notes.push("name taken, imported as a copy")
return '<li class="cpk-row"><span class="cpk-name">'+cpkEscape(chain.name)+'</span><span class="cpk-dim">'+cpkPlural(chain.nodes||0,"node")+(notes.length?", "+cpkEscape(notes.join(", ")):"")+"</span></li>"
}
function cpkRenamed(item,current){return item.renamed_from?'<span class="cpk-dim">renamed from '+cpkEscape(item.renamed_from)+", yours stays as it is</span>":'<span class="cpk-dim">'+cpkEscape(current)+"</span>"}
function cpkSectionHtml(title,checkClass,added,reused,skipped,rowHtml){
if(!added.length&&!reused.length&&!skipped.length)return ""
let html='<div class="cpk-section"><div class="cpk-section-title">'+cpkEscape(title)+"</div>"
if(added.length)html+='<label class="cpk-check"><input type="checkbox" class="'+checkClass+'"> Add '+cpkPlural(added.length,"new item")+" to your library</label><ul class=\"cpk-list\">"+added.map(rowHtml).join("")+"</ul>"
if(reused.length)html+='<div class="cpk-dim">'+cpkPlural(reused.length,"item")+" already in your library: "+cpkEscape(reused.map((item)=>item.alias||item.name).join(", "))+"</div>"
if(skipped.length)html+='<div class="cpk-warn">Skipped: '+cpkEscape(skipped.map((item)=>(item.name||"entry")+" ("+item.reason+")").join("; "))+"</div>"
return html+"</div>"
}
function cpkPreviewHtml(preview){
const tools=preview.tools||{added:[],reused:[],skipped:[]}
const elements=preview.elements||{added:[],reused:[],skipped:[]}
const meta=[preview.author?"by "+preview.author:"",preview.created_at||"",preview.app_version?"LOYA NG "+preview.app_version:""].filter(Boolean).join(", ")
return '<div class="cpk-card"><div class="cpk-title">'+cpkEscape(preview.name||"Chain pack")+'</div><div class="cpk-dim">'+cpkEscape(meta)+"</div>"+cpkKeyHtml(preview.key)+
'<div class="cpk-section"><div class="cpk-section-title">'+cpkPlural((preview.chains||[]).length,"chain")+'</div><ul class="cpk-list">'+(preview.chains||[]).map(cpkChainRow).join("")+"</ul></div>"+
cpkSectionHtml("Tools","cpk-include-tools",tools.added||[],tools.reused||[],tools.skipped||[],(tool)=>'<li class="cpk-row"><span class="cpk-name">@'+cpkEscape(tool.alias)+" "+cpkEscape(tool.name)+"</span>"+cpkRenamed(tool,tool.kind)+"</li>")+
cpkSectionHtml("Elements","cpk-include-elements",elements.added||[],elements.reused||[],elements.skipped||[],(item)=>'<li class="cpk-row"><span class="cpk-name">{'+cpkEscape(item.name)+"}</span>"+cpkRenamed(item,item.value_type)+"</li>")+
'<div class="cpk-note">'+cpkEscape(preview.review_note||"")+"</div></div>"
}
function cpkOptions(preview,state){return {digest:preview.digest,include_tools:!!state.tools,include_elements:!!state.elements,accept_unknown_key:!!state.acceptKey}}
function cpkCanImport(preview,state){return !!(preview&&preview.key&&preview.key.known)||!!state.acceptKey}
function cpkResultText(result){
const created=(result&&result.chains)||[]
const parts=[cpkPlural(created.length,"chain")+" imported for review"]
if(result&&result.tools)parts.push(cpkPlural(result.tools,"tool")+" added")
if(result&&result.elements&&result.elements.length)parts.push(cpkPlural(result.elements.length,"element")+" added")
return parts.join(", ")
}
function cpkRefresh(){
if(typeof acInvalidateCallers==="function")acInvalidateCallers()
if(typeof chainsFlowRefreshIndex==="function")Promise.resolve(chainsFlowRefreshIndex()).catch(()=>{})
if(typeof chainsRefreshList==="function")chainsRefreshList()
}
function cpkExportBody(chains,preselect){
return '<div class="cpk-fields"><label class="cpk-field"><span>Pack name</span><input type="text" class="cpk-pack-name" maxlength="120" spellcheck="false"></label><label class="cpk-field"><span>Author (optional)</span><input type="text" class="cpk-pack-author" maxlength="120" spellcheck="false"></label></div><div class="cpk-pick-list">'+
chains.map((chain)=>'<label class="cpk-pick-row"><input type="checkbox" class="cpk-pick" value="'+cpkEscape(chain.playbook_id)+'"'+(String(chain.playbook_id)===preselect?" checked":"")+'><span class="cpk-name">'+cpkEscape(chain.name)+"</span></label>").join("")+
'</div><div class="cpk-note">Sub-chains, the tools the steps call with @alias and your own element definitions go in the pack too. The pack is signed with your evidence signing key. Secret element values are never included.</div>'
}
function cpkExportPrompt(){
return cpkBridge("chainHistory.facets").then((facets)=>{
const chains=(facets&&facets.all_chains)||[]
if(!chains.length){cpkToast("There are no chains to export yet","error");return}
const preselect=typeof chainsState!=="undefined"&&chainsState.currentId!=null?String(chainsState.currentId):""
const state={ids:new Set(preselect?[preselect]:[]),name:"",author:""}
const ask=appConfirm("Export pack",{okLabel:"Export pack...",wide:true,bodyHtml:cpkExportBody(chains,preselect)})
cpkWatch((box)=>{
const ok=box.querySelector(".confirm-ok")
const sync=()=>{ok.disabled=!state.ids.size;ok.textContent=state.ids.size?"Export "+cpkPlural(state.ids.size,"chain")+"...":"Export pack..."}
box.querySelectorAll(".cpk-pick").forEach((checkbox)=>checkbox.addEventListener("change",()=>{if(checkbox.checked)state.ids.add(checkbox.value);else state.ids.delete(checkbox.value);sync()}))
box.querySelector(".cpk-pack-name").addEventListener("input",(event)=>{state.name=event.target.value})
box.querySelector(".cpk-pack-author").addEventListener("input",(event)=>{state.author=event.target.value})
sync()
})
return ask.then((ok)=>{
if(!ok||!state.ids.size)return
return cpkBridge("packs.export_file",[{chains:Array.from(state.ids).map(Number),name:state.name,author:state.author}]).then((result)=>{
if(!result||result.ok===false)return
cpkToast("Pack saved: "+cpkPlural(result.counts.chains,"chain")+", "+cpkPlural(result.counts.tools,"tool")+", "+cpkPlural(result.counts.elements,"element")+". Key "+result.fingerprint_text)
})
})
}).catch((error)=>cpkToast(cpkError(error,"Could not export the pack"),"error"))
}
function cpkImport(){
return cpkBridge("packs.import_pick",[]).then((preview)=>{
if(!preview||preview.ok===false)return
const state={tools:false,elements:false,acceptKey:false}
const ask=appConfirm("Import this chain pack?",{okLabel:"Import for review",wide:true,bodyHtml:cpkPreviewHtml(preview)})
cpkWatch((box)=>{
const ok=box.querySelector(".confirm-ok")
const sync=()=>{ok.disabled=!cpkCanImport(preview,state)}
const bind=(selector,key)=>{const input=box.querySelector(selector);if(input)input.addEventListener("change",()=>{state[key]=input.checked;sync()})}
bind(".cpk-include-tools","tools");bind(".cpk-include-elements","elements");bind(".cpk-accept-key","acceptKey")
sync()
})
return ask.then((ok)=>{
if(!ok||!cpkCanImport(preview,state)){cpkBridge("packs.import_cancel",[preview.token]).catch(()=>{});return}
return cpkBridge("packs.import_apply",[preview.token,cpkOptions(preview,state)]).then((result)=>{
cpkToast(cpkResultText(result))
const notes=((result&&result.warnings)||[]).map((warning)=>warning.message).filter(Boolean)
if(notes.length)appConfirm("Imported, review before running",{okLabel:"OK",wide:true,bodyHtml:'<ul class="cpk-list">'+notes.slice(0,12).map((message)=>"<li>"+cpkEscape(message)+"</li>").join("")+"</ul>"})
cpkRefresh()
})
})
}).catch((error)=>cpkToast(cpkError(error,"The pack was refused"),"error"))
}
function cpkClick(event){
const target=event.target&&event.target.closest?event.target.closest("#chainsExportPackBtn,#chainsImportPackBtn"):null
if(!target)return
if(target.id==="chainsExportPackBtn")cpkExportPrompt();else cpkImport()
}
if(typeof document!=="undefined"&&document.addEventListener)document.addEventListener("click",cpkClick)
if(typeof module!=="undefined"&&module.exports)module.exports={cpkEscape,cpkKeyHtml,cpkPreviewHtml,cpkOptions,cpkCanImport,cpkResultText,cpkExportBody,cpkClick}
