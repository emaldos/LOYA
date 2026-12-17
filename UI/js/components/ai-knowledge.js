const AI_KNOWLEDGE_POLL_MS=1500
const aiKnowledgeState={root:null,timer:null}
function aiKnowledgeEscape(value){
return String(value===undefined||value===null?"":value).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;")
}
function aiKnowledgeSourcesHtml(knowledge){
if(!knowledge||typeof knowledge!=="object")return ""
const sources=Array.isArray(knowledge.sources)?knowledge.sources.filter((source)=>source&&source.title):[]
const note=String(knowledge.note||"").trim()
if(!sources.length&&!note)return ""
let html=""
if(sources.length)html+='<div class="ai-chat-sources"><span class="ai-chat-sources-label">Sources</span>'+sources.map((source)=>`<span class="ai-chat-source ai-chat-source-${source.kind==="ai_futures"?"futures":"pack"}" title="${aiKnowledgeEscape(source.source+(source.detail?": "+source.detail:""))}"><b>${aiKnowledgeEscape(source.id)}</b> ${aiKnowledgeEscape(source.title)}</span>`).join("")+"</div>"
if(note)html+=`<div class="ai-chat-sources-note">${aiKnowledgeEscape(note)}</div>`
return html
}
function aiKnowledgeSourcesElement(knowledge){
const html=aiKnowledgeSourcesHtml(knowledge)
if(!html)return null
const wrap=document.createElement("div")
wrap.className="ai-chat-sources-wrap"
wrap.innerHTML=html
return wrap
}
function aiKnowledgeStatusText(state){
if(!state)return ""
const packs=(state.packs&&state.packs.documents)|0
const futures=state.ai_futures||{}
const parts=[packs+" knowledge pack item"+(packs===1?"":"s")+(state.packs&&state.packs.allowed===false?" (Knowledge > Read is not Allow in AI Roles)":"")]
if(futures.building)parts.push("indexing your approved AI Futures records")
else if(futures.built)parts.push(((futures.documents|0)+" approved AI Futures record"+((futures.documents|0)===1?"":"s"))+(futures.truncated?" (time limit reached, some left out)":""))
else parts.push("AI Futures index not built yet (it builds on the first message)")
if(futures.error)parts.push("last build failed: "+futures.error)
return parts.join(", ")
}
function aiKnowledgeBoxHtml(state){
const chosen=(state&&state.settings)||{local:true,cloud:false}
const on=!!(chosen.local||chosen.cloud)
return '<div class="ai-provider-head"><span>Local knowledge search</span><span class="ai-status-pill'+(on?" online":"")+'">'+(on?"On":"Off")+"</span></div>"
+'<p class="set-info">Before it answers, the AI chat searches the bundled knowledge packs and the AI Futures records you approved, here on this PC, and adds the best matches as context. Nothing leaves the PC for the search. The sources used are listed under each answer. AI Roles apply: Knowledge > Read for the packs and the Read permission of each record type.</p>'
+'<div class="set-row"><label class="set-check"><input type="checkbox" data-knowledge="local"'+(chosen.local?" checked":"")+"><span>Search for local providers (Ollama, LM Studio)</span></label></div>"
+'<div class="set-row"><label class="set-check"><input type="checkbox" data-knowledge="cloud"'+(chosen.cloud?" checked":"")+"><span>Search for cloud providers too (knowledge packs only)</span></label></div>"
+`<p class="set-info">${aiKnowledgeEscape((state&&state.cloud_note)||"")}</p>`
+`<div class="set-row"><span class="set-status" data-knowledge-status>${aiKnowledgeEscape(aiKnowledgeStatusText(state))}</span><button type="button" class="set-btn" data-knowledge-rebuild${state&&state.ai_futures&&state.ai_futures.building?" disabled":""}>Rebuild AI Futures index</button></div>`
}
function aiKnowledgeRender(root,state){
root.innerHTML=aiKnowledgeBoxHtml(state)
root.querySelectorAll("[data-knowledge]").forEach((box)=>box.addEventListener("change",()=>{
box.disabled=true
bridgeCall("aiKnowledge.set_settings",[{[box.dataset.knowledge]:box.checked}]).then((next)=>aiKnowledgeRender(root,next)).catch((err)=>{aiKnowledgeMount(root);if(typeof showToast==="function")showToast(err&&err.message?err.message:"Could not save the switch.","error")})
}))
const rebuild=root.querySelector("[data-knowledge-rebuild]")
if(rebuild)rebuild.addEventListener("click",()=>{
rebuild.disabled=true
bridgeCall("aiKnowledge.rebuild").then((next)=>{aiKnowledgeRender(root,next);aiKnowledgeWatch(root)}).catch((err)=>{rebuild.disabled=false;const status=root.querySelector("[data-knowledge-status]");if(status)status.textContent=err&&err.message?err.message:"Rebuild failed"})
})
if(state&&state.ai_futures&&state.ai_futures.building)aiKnowledgeWatch(root)
}
function aiKnowledgeWatch(root){
if(aiKnowledgeState.timer)return
aiKnowledgeState.timer=setTimeout(()=>{
aiKnowledgeState.timer=null
if(!document.body.contains(root))return
aiKnowledgeMount(root)
},AI_KNOWLEDGE_POLL_MS)
}
function aiKnowledgeMount(root){
if(!root)return Promise.resolve(null)
aiKnowledgeState.root=root
return bridgeCall("aiKnowledge.state").then((state)=>{aiKnowledgeRender(root,state);return state}).catch(()=>null)
}
function aiKnowledgeSettingsHost(){
const existing=document.getElementById("aiKnowledgeBox")
if(existing)return existing
const anchor=document.querySelector('.ai-provider-box[data-provider="semantic"]')
if(!anchor||!anchor.parentNode)return null
const box=document.createElement("div")
box.className="ai-provider-box"
box.id="aiKnowledgeBox"
box.dataset.provider="knowledge"
anchor.parentNode.insertBefore(box,anchor.nextSibling)
return box
}
document.addEventListener("loya:page-shown",(event)=>{
if(!event.detail||event.detail.page!=="settings")return
const host=aiKnowledgeSettingsHost()
if(host)aiKnowledgeMount(host)
})
