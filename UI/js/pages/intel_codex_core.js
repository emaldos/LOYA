const CodexCore=(()=>{
const Core=typeof IntelCore!=="undefined"?IntelCore:require("./intel_core.js")
const esc=Core.esc
const ico=Core.ico
const SEARCH_LIMIT=60
const TREE_DEPTH=3
const TREE_MAX=400
const TILE_STATS=3
const PINS_MAX=12
const HOME_SECTIONS=[
{id:"lookup",title:"Look it up",text:"Name the thing in front of you",tabs:["cve","ports","tools","glossary"]},
{id:"operate",title:"Work the system",text:"Commands and places on a host",tabs:["cheats","os","utilities"]},
{id:"respond",title:"Respond and learn",text:"Playbooks, AI security and the wider field",tabs:["playbooks","ai","resources"]}
]
const TAB_NOTES={cve:["Lookup","News feed","Watchlist"],utilities:["Encoders","Hashes","JWT","Subnets"]}
const SUGGESTIONS=["kerberos","445","persistence","T1003","prompt injection","ransomware","tcpdump"]
function number(value){return String(Math.max(0,Math.floor(Number(value)||0))).replace(/\B(?=(\d{3})+(?!\d))/g,",")}
function plural(count,noun){return number(count)+" "+(count===1?noun:(noun==="entry"?"entries":noun==="match"?"matches":noun+"s"))}
function tabOf(tabId){return Core.TABS.find((tab)=>tab.id===tabId)||null}
function placeOf(pack){
const viewId=Object.keys(Core.VIEWS).find((id)=>Core.VIEWS[id].pack===pack)
const tab=viewId?Core.TABS.find((entry)=>(entry.views||[]).indexOf(viewId)>=0):null
return tab?{tab:tab.id,view:viewId}:null
}
function packCounts(packs){
const counts={}
;(Array.isArray(packs)?packs:[]).forEach((pack)=>{if(pack&&typeof pack.pack==="string")counts[pack.pack]=Math.max(0,Math.floor(Number(pack.count)||0))})
return counts
}
function totals(packs){
const counts=packCounts(packs)
const names=Object.keys(counts)
return {packs:names.length,entries:names.reduce((total,name)=>total+counts[name],0)}
}
function tileStats(tab,counts){
const stats=(tab.views||[]).map((viewId)=>({view:viewId,count:counts[Core.VIEWS[viewId].pack]||0,text:plural(counts[Core.VIEWS[viewId].pack]||0,Core.VIEWS[viewId].noun)})).filter((stat)=>stat.count>0)
return stats.sort((left,right)=>right.count-left.count)
}
function homeTiles(packs){
const counts=packCounts(packs)
let position=0
return HOME_SECTIONS.map((section)=>({id:section.id,title:section.title,text:section.text,tiles:section.tabs.map((tabId)=>{
const tab=tabOf(tabId)
const stats=tileStats(tab,counts)
position+=1
return {id:tab.id,label:tab.label,icon:tab.icon,hint:tab.hint,tone:((position-1)%8)+1,total:stats.reduce((total,stat)=>total+stat.count,0),stats:stats.slice(0,TILE_STATS).map((stat)=>stat.text),more:Math.max(0,stats.length-TILE_STATS),notes:TAB_NOTES[tab.id]||[]}
})}))
}
function tileHtml(tile){
const chips=tile.stats.concat(tile.notes).map((text)=>`<span class="intel-chip">${esc(text)}</span>`).join("")+(tile.more?`<span class="intel-chip intel-chip-more">+${tile.more} more</span>`:"")
return `<button type="button" class="intel-home-tile intel-tone-${tile.tone}" data-intel-go="${esc(tile.id)}" data-fx="tilt glow"><span class="intel-home-icon">${ico(tile.icon)}</span><span class="intel-home-name">${esc(tile.label)}</span>${tile.total?`<span class="intel-home-total">${number(tile.total)}</span>`:""}<span class="intel-home-hint">${esc(tile.hint)}</span><span class="intel-home-stats">${chips}</span></button>`
}
function tilesHtml(packs){
return homeTiles(packs).map((section)=>`<section class="intel-home-section" aria-label="${esc(section.title)}"><div class="intel-home-heading"><h2 class="intel-home-title">${esc(section.title)}</h2><span class="intel-dim">${esc(section.text)}</span></div><div class="intel-home-tiles">${section.tiles.map(tileHtml).join("")}</div></section>`).join("")
}
function pinsHtml(sites){
const found=(sites||[]).filter((site)=>site&&Core.safeUrl(site.url))
if(!found.length)return ""
return `<section class="intel-home-section" aria-label="Your favourite sites"><div class="intel-home-heading"><h2 class="intel-home-title">Your favourite sites</h2><span class="intel-dim">Starred in Resources</span></div><div class="intel-pins">${found.map((site)=>`<button type="button" class="intel-pin intel-tone-${Core.toneOf(site.category)}" data-intel-site="${esc(Core.safeUrl(site.url))}" title="Open ${esc(Core.hostOf(site.url))} in your browser"><span class="intel-avatar" aria-hidden="true">${esc(Core.initialOf(site.name))}</span><span class="intel-pin-name">${esc(site.name)}</span><span class="intel-dim">${esc(Core.hostOf(site.url))}</span></button>`).join("")}</div></section>`
}
function summaryText(packs){
if(!Array.isArray(packs))return "Reading the knowledge packs from this computer."
const found=totals(packs)
return found.packs?plural(found.entries,"entry")+" in "+plural(found.packs,"pack")+", all on this computer.":"No knowledge pack is installed in this build yet."
}
function heroHtml(packs){
const summary=summaryText(packs)
return `<header class="intel-hero"><div class="intel-hero-top"><span class="intel-hero-mark">${ico("book-open")}</span><div class="intel-hero-text"><h1 class="intel-hero-title">Library</h1><p class="intel-hero-sub">Your offline field guide. <span data-intel-home-summary>${esc(summary)}</span></p></div></div><label class="intel-search intel-hero-search"><i class="icon icon-search"></i><input type="search" class="intel-search-input" data-intel-home-search maxlength="200" placeholder="Search every pack: a port, a path, a command, a term" aria-label="Search every pack" autocomplete="off" spellcheck="false"></label><div class="intel-suggest" role="group" aria-label="Try a search"><span class="intel-dim">Try</span>${SUGGESTIONS.map((word)=>`<button type="button" class="intel-chip intel-suggest-chip" data-intel-suggest="${esc(word)}">${esc(word)}</button>`).join("")}</div></header>`
}
function homeHtml(packs){return `<div class="intel-home">${heroHtml(packs)}<div class="intel-home-body" data-intel-home-body></div></div>`}
function searchGroups(items){
const groups=[]
const byPack=new Map()
;(Array.isArray(items)?items:[]).forEach((found)=>{
if(!found||typeof found.pack!=="string")return
const place=placeOf(found.pack)
if(!place)return
if(!byPack.has(found.pack)){
const tab=tabOf(place.tab)
const group={pack:found.pack,tab:place.tab,view:place.view,icon:tab.icon,label:tab.views.length>1?tab.label+": "+Core.VIEWS[place.view].label:tab.label,items:[]}
byPack.set(found.pack,group)
groups.push(group)
}
byPack.get(found.pack).items.push({title:String(found.title||""),snippet:String(found.snippet||""),item:found.item&&typeof found.item==="object"?found.item:{}})
})
const order=Object.keys(Core.VIEWS)
return groups.sort((left,right)=>right.items.length-left.items.length||order.indexOf(left.view)-order.indexOf(right.view))
}
function resultsHtml(groups,query,total){
const shown=groups.reduce((sum,group)=>sum+group.items.length,0)
if(!shown)return `<div class="intel-empty"><i class="icon icon-search"></i><div class="intel-empty-title">Nothing in the Library matches</div><div class="intel-empty-text">No pack holds every word of “${esc(query)}”. Try fewer words.</div></div>`
const summary=total>shown?"Best "+number(shown)+" of "+plural(total,"match"):plural(shown,"match")
return `<div class="intel-results-summary" aria-live="polite"><span>${esc(summary)} in ${plural(groups.length,"section")}</span><span class="intel-results-jump">${groups.map((group,position)=>`<button type="button" class="intel-chip intel-suggest-chip" data-intel-result-open="${position}" title="Open ${esc(group.label)} with this search">${esc(group.label)}<span class="intel-count">${group.items.length}</span></button>`).join("")}</span></div><div class="intel-results">${groups.map((group,position)=>`<section class="intel-result-group intel-tone-${(position%8)+1}" aria-label="${esc(group.label)}"><h3 class="intel-result-heading"><span class="intel-group-icon">${ico(group.icon)}</span><span class="intel-group-name">${esc(group.label)}</span><span class="intel-count">${group.items.length}</span></h3>${group.items.map((found,index)=>`<button type="button" class="intel-result" data-intel-result="${position}:${index}"><span class="intel-result-title">${esc(found.title)}</span><span class="intel-result-text">${esc(found.snippet)}</span></button>`).join("")}</section>`).join("")}</div>`
}
function resultTarget(group,found){
const view=Core.VIEWS[group.view]
const item=found.item||{}
const target={tab:group.tab,view:group.view,id:item.id!==undefined&&item.id!==null?String(item.id):"",title:String(item[view.title]!==undefined&&item[view.title]!==null?item[view.title]:found.title)}
if(view.chip&&!view.chip.compact&&item[view.chip.field]!==undefined)target.chip=String(item[view.chip.field])
return target
}
function findItem(items,viewId,target){
const view=Core.VIEWS[viewId]
const list=items||[]
if(target.id){const byId=list.find((item)=>item.id!==undefined&&String(item.id)===target.id&&(!target.chip||!view.chip||String(item[view.chip.field])===target.chip));if(byId)return byId}
return list.find((item)=>String(item[view.title])===target.title&&(!target.chip||!view.chip||String(item[view.chip.field])===target.chip))||null
}
function firstPath(path){return String(path===undefined||path===null?"":path).split(/ and |, | \(/)[0].trim()}
function pathParts(path){
const whole=String(path===undefined||path===null?"":path)
const first=firstPath(whole)
const windows=first.indexOf("\\")>=0
const separator=windows?"\\":"/"
if(!windows&&first.indexOf("/")<0)return {separator,folders:[],leaf:whole}
const pieces=first.split(separator)
if(pieces[pieces.length-1]==="")pieces.pop()
let prefix=""
if(!windows&&pieces[0]===""){pieces.shift();prefix="/"}
const folders=[]
pieces.slice(0,-1).slice(0,TREE_DEPTH).forEach((piece)=>{
const start=prefix
prefix+=piece+separator
folders.push({label:folders.length?piece+separator:start+piece+separator,prefix})
})
if(!folders.length&&prefix==="/")folders.push({label:"/",prefix:"/"})
return {separator,folders,leaf:prefix&&whole.indexOf(prefix)===0?whole.slice(prefix.length):whole}
}
function riskRank(risk){
const position=Core.RISK_ORDER.indexOf(String(risk))
return position<0?Core.RISK_ORDER.length:position
}
function newNode(label,prefix){return {label,prefix,folders:[],leaves:[],count:0,rank:Core.RISK_ORDER.length}}
function squash(node){
node.folders=node.folders.map(squash)
while(node.prefix&&!node.leaves.length&&node.folders.length===1){
const only=node.folders[0]
node.label+=only.label
node.prefix=only.prefix
node.leaves=only.leaves
node.folders=only.folders
}
return node
}
function pathTree(items){
const root=newNode("","")
const loose=newNode("Other locations","")
;(items||[]).forEach((item,index)=>{
const parts=pathParts(item.path)
const rank=riskRank(item.risk)
let node=parts.folders.length?root:loose
node.count+=1
node.rank=Math.min(node.rank,rank)
parts.folders.forEach((folder)=>{
let next=node.folders.find((entry)=>entry.prefix===folder.prefix)
if(!next){next=newNode(folder.label,folder.prefix);node.folders.push(next)}
next.count+=1
next.rank=Math.min(next.rank,rank)
node=next
})
node.leaves.push({item,index,label:parts.leaf})
})
const found=squash(root).folders
if(root.leaves.length)root.leaves.forEach((leaf)=>loose.leaves.push(leaf))
if(loose.leaves.length){loose.count=loose.leaves.length;found.push(loose)}
return found
}
function riskName(rank){return Core.RISK_ORDER[rank]||""}
function leafHtml(leaf){
const item=leaf.item
return `<li class="intel-tree-leaf" data-intel-item="${leaf.index}"><button type="button" class="intel-pick intel-tree-pick" data-intel-pick="${leaf.index}" title="Show the details"><span class="intel-risk-dot intel-dot-${Core.slug(item.risk)}" title="${esc(item.risk)}"></span><code class="intel-code">${esc(leaf.label)}</code><span class="intel-tree-what">${esc(item.contents)}</span></button><button type="button" class="intel-act" data-intel-act="copy" data-intel-row="${leaf.index}" data-intel-field="path" title="Copy the path" aria-label="Copy the path"><i class="icon icon-copy"></i></button></li>`
}
function folderHtml(node,collapsed){
return `<li class="intel-tree-folder${collapsed?" collapsed":""}"><button type="button" class="intel-tree-toggle" data-intel-fold aria-expanded="${collapsed?"false":"true"}"><span class="intel-tree-caret" aria-hidden="true"></span>${ico("folder")}<span class="intel-tree-name">${esc(node.label)}</span>${riskName(node.rank)?`<span class="intel-risk-dot intel-dot-${Core.slug(riskName(node.rank))}" title="Highest risk inside: ${esc(riskName(node.rank))}"></span>`:""}<span class="intel-count">${node.count}</span></button><ul class="intel-tree-children">${node.folders.map((folder)=>folderHtml(folder,collapsed)).join("")}${node.leaves.map(leafHtml).join("")}</ul></li>`
}
function treeHtml(nodes,collapsed){return `<ul class="intel-tree" aria-label="Folders">${(nodes||[]).map((node)=>folderHtml(node,!!collapsed)).join("")}</ul>`}
function riskCounts(items){
const counts=Core.RISK_ORDER.map((value)=>({value,count:0}))
;(items||[]).forEach((item)=>{const found=counts.find((entry)=>entry.value===String(item.risk));if(found)found.count+=1})
return counts
}
function meterHtml(counts){
const total=(counts||[]).reduce((sum,entry)=>sum+entry.count,0)
if(!total)return ""
let offset=0
const bars=counts.filter((entry)=>entry.count>0).map((entry)=>{
const width=Math.round(entry.count*1000/total)/10
const bar=`<rect class="intel-meter-${Core.slug(entry.value)}" x="${offset}" y="0" width="${width}" height="4"></rect>`
offset=Math.round((offset+width)*10)/10
return bar
}).join("")
return `<svg class="intel-meter" viewBox="0 0 100 4" preserveAspectRatio="none" role="img" aria-label="${esc(counts.filter((entry)=>entry.count>0).map((entry)=>entry.count+" "+entry.value).join(", "))}">${bars}</svg>`
}
function railHtml(select,values,selected,total){
const all=`<button type="button" class="intel-rail-item${selected?"":" active"}" data-intel-rail="${esc(select.field)}" data-intel-value="" aria-pressed="${selected?"false":"true"}"${select.letters?` title="${esc(select.label)} (${total})"`:""}>${select.letters?"":ico("layers")}<span class="intel-rail-name">${esc(select.label)}</span>${select.letters?"":`<span class="intel-count">${total}</span>`}</button>`
const rest=(values||[]).map((entry)=>{
const active=entry.value===selected
const icon=select.letters?"":`<span class="intel-rail-icon intel-tone-${Core.toneOf(entry.value)}">${ico((select.icons&&select.icons[entry.value])||select.icon||"layers")}</span>`
return `<button type="button" class="intel-rail-item${active?" active":""}${entry.count?"":" intel-rail-empty"}" data-intel-rail="${esc(select.field)}" data-intel-value="${esc(entry.value)}" aria-pressed="${active?"true":"false"}" title="${esc(Core.labelOf(entry.value))} (${entry.count})">${icon}<span class="intel-rail-name">${esc(Core.labelOf(entry.value))}</span>${select.letters?"":`<span class="intel-count">${entry.count}</span>`}</button>`
}).join("")
return `<nav class="intel-rail${select.letters?" intel-rail-letters":""}" aria-label="${esc(select.title||select.label)}"><div class="intel-rail-title">${esc(select.title||select.label)}</div><div class="intel-rail-items">${all}${rest}</div></nav>`
}
function facetHtml(select,values,selected){
return `<div class="intel-facet" role="group" aria-label="${esc(select.title||select.label)}"><span class="intel-facet-title">${esc(select.title||select.label)}</span>${(values||[]).map((entry)=>{
const active=entry.value===selected
return `<button type="button" class="intel-facet-chip${select.risk?" intel-facet-"+Core.slug(entry.value):""}${active?" active":""}" data-intel-facet="${esc(select.field)}" data-intel-value="${esc(entry.value)}" aria-pressed="${active?"true":"false"}">${select.risk?'<span class="intel-risk-dot intel-dot-'+Core.slug(entry.value)+'"></span>':""}<span>${esc(Core.labelOf(entry.value))}</span><span class="intel-count">${entry.count}</span></button>`
}).join("")}</div>`
}
function progressHtml(done,total){
const safeTotal=Math.max(0,Math.floor(Number(total)||0))
const safeDone=Math.max(0,Math.min(safeTotal,Math.floor(Number(done)||0)))
const percent=safeTotal?Math.round(safeDone*100/safeTotal):0
return `<div class="intel-progress-line"><progress class="intel-progress" value="${safeDone}" max="${safeTotal||1}" aria-label="Hardening checks done"></progress><span class="intel-progress-text" data-intel-progress-text>${safeDone} of ${safeTotal} done, ${percent}%</span></div>`
}
function pageFor(index,pageSize,shown){
if(index<shown)return shown
return (Math.floor(index/pageSize)+1)*pageSize
}
function usedIcons(){
const names=new Set(["book-open","layers","folder"])
Core.TABS.forEach((tab)=>names.add(tab.icon))
Object.keys(Core.VIEWS).forEach((id)=>{
const view=Core.VIEWS[id]
Object.keys(view.groupIcons||{}).forEach((key)=>names.add(view.groupIcons[key]))
if(view.chip&&view.chip.icons)Object.keys(view.chip.icons).forEach((key)=>names.add(view.chip.icons[key]))
;(view.selects||[]).forEach((select)=>{
if(select.icon)names.add(select.icon)
Object.keys(select.icons||{}).forEach((key)=>names.add(select.icons[key]))
})
})
return Array.from(names).sort()
}
return {SEARCH_LIMIT,TREE_MAX,PINS_MAX,summaryText,HOME_SECTIONS,SUGGESTIONS,number,plural,placeOf,packCounts,totals,homeTiles,tilesHtml,pinsHtml,heroHtml,homeHtml,searchGroups,resultsHtml,resultTarget,findItem,firstPath,pathParts,pathTree,treeHtml,riskCounts,meterHtml,railHtml,facetHtml,progressHtml,pageFor,usedIcons}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=CodexCore
