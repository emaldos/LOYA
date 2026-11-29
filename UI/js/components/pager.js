const LoyaPager=(()=>{
const DEFAULT_SIZES=[10,20,50,100]
function pageCount(total,size){return Math.max(1,Math.ceil(Math.max(0,total|0)/Math.max(1,size|0)))}
function clampPage(page,total,size){return Math.min(Math.max(0,page|0),pageCount(total,size)-1)}
function slice(list,page,size){const current=clampPage(page,list.length,size);const step=Math.max(1,size|0);return {rows:list.slice(current*step,current*step+step),page:current,pages:pageCount(list.length,size)}}
function typedPage(text,pages){const value=String(text==null?"":text).trim();if(!/^\d{1,9}$/.test(value))return null;return Math.min(Math.max(1,parseInt(value,10)),Math.max(1,pages))-1}
function button(icon,title){const node=document.createElement("button");node.type="button";node.className="pager-btn";node.title=title;node.setAttribute("aria-label",title);const glyph=document.createElement("i");glyph.className="icon "+icon;node.appendChild(glyph);return node}
function create(host,options){
const settings=Object.assign({onPage:()=>{},onSize:null,sizes:DEFAULT_SIZES,size:20},options||{})
let page=0,pages=1
host.classList.add("pager-bar")
host.textContent=""
const total=document.createElement("span")
total.className="pager-total"
const nav=document.createElement("div")
nav.className="pager-nav"
const first=button("icon-page-first","First page")
const previous=button("icon-arrow-left","Previous page")
const input=document.createElement("input")
input.type="text"
input.inputMode="numeric"
input.className="pager-input"
input.title="Type a page number and press Enter"
input.setAttribute("aria-label","Page number")
const label=document.createElement("span")
label.className="pager-label"
const next=button("icon-arrow-right","Next page")
const last=button("icon-page-last","Last page")
nav.append(first,previous,input,label,next,last)
const sizeBox=document.createElement("div")
sizeBox.className="pager-size"
const select=document.createElement("select")
if(settings.onSize){
settings.sizes.forEach((value)=>{const option=document.createElement("option");option.value=String(value);option.textContent=String(value);select.appendChild(option)})
select.className="pager-size-select"
select.setAttribute("aria-label","Rows per page")
select.value=String(settings.size)
const caption=document.createElement("span")
caption.textContent="per page"
sizeBox.append(select,caption)
select.addEventListener("change",()=>settings.onSize(parseInt(select.value,10)||settings.size))
}
host.append(total,nav,sizeBox)
const go=(target)=>{const wanted=Math.min(Math.max(0,target),pages-1);if(wanted!==page)settings.onPage(wanted)}
const commit=()=>{const wanted=typedPage(input.value,pages);input.value=String(page+1);if(wanted!==null)go(wanted)}
first.addEventListener("click",()=>go(0))
previous.addEventListener("click",()=>go(page-1))
next.addEventListener("click",()=>go(page+1))
last.addEventListener("click",()=>go(pages-1))
input.addEventListener("focus",()=>input.select())
input.addEventListener("blur",commit)
input.addEventListener("keydown",(event)=>{
if(event.key==="Enter"){event.preventDefault();event.stopPropagation();commit();input.select()}
else if(event.key==="Escape"){event.preventDefault();event.stopPropagation();input.value=String(page+1);input.blur()}
})
function update(state){
const typing=state.page===page&&document.activeElement===input
page=state.page
pages=state.pages
total.textContent=state.label||""
label.textContent="of "+pages
if(!typing)input.value=String(page+1)
input.style.setProperty("--pager-digits",String(Math.max(2,String(pages).length)))
first.disabled=previous.disabled=page<=0
next.disabled=last.disabled=page>=pages-1
if(settings.onSize&&state.size)select.value=String(state.size)
}
return {update,element:host}
}
return {create,slice,pageCount,clampPage,typedPage,DEFAULT_SIZES}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaPager
