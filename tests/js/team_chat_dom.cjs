const htmlWrites=[]
class FakeClassList{
constructor(node){this.node=node}
list(){return String(this.node.className||"").split(/\s+/).filter(Boolean)}
add(...names){const now=this.list();names.forEach((name)=>{if(now.indexOf(name)<0)now.push(name)});this.node.className=now.join(" ")}
remove(...names){this.node.className=this.list().filter((name)=>names.indexOf(name)<0).join(" ")}
contains(name){return this.list().indexOf(name)>=0}
toggle(name,force){const want=force===undefined?!this.contains(name):!!force;if(want)this.add(name);else this.remove(name);return want}
}
function matches(node,selector){
if(!node||!node.tagName)return false
return selector.split(",").map((part)=>part.trim()).some((part)=>{
const last=part.split(/\s+/).pop()
const tag=/^[a-z]+/i.exec(last)
if(tag&&tag[0].toLowerCase()!==node.tagName.toLowerCase())return false
const classes=(last.match(/\.[A-Za-z0-9_-]+/g)||[]).map((item)=>item.slice(1))
if(!classes.every((name)=>node.classList.contains(name)))return false
const attributes=last.match(/\[([a-z-]+)(?:="([^"]*)")?\]/g)||[]
return attributes.every((text)=>{const found=/\[([a-z-]+)(?:="([^"]*)")?\]/.exec(text);const value=node.getAttribute(found[1]);return found[2]===undefined?value!==null:value===found[2]})
})
}
class FakeNode{
constructor(tag,doc){this.tagName=String(tag).toUpperCase();this.ownerDocument=doc;this.children=[];this.parentNode=null;this.attributes={};this.dataset={};this.listeners={};this.className="";this.classList=new FakeClassList(this);this.style={};this.ownText="";this.value="";this.checked=false;this.disabled=false;this.scrollTop=0;this.scrollHeight=0;this.clientHeight=0;this.tabIndex=-1}
get childNodes(){return this.children}
get textContent(){return this.ownText+this.children.map((child)=>child.textContent).join("")}
set textContent(value){this.children.forEach((child)=>{child.parentNode=null});this.children=[];this.ownText=String(value===undefined||value===null?"":value)}
get innerHTML(){return this.textContent}
set innerHTML(value){htmlWrites.push(String(value));throw new Error("innerHTML used: "+String(value).slice(0,60))}
insertAdjacentHTML(position,value){htmlWrites.push(String(value));throw new Error("insertAdjacentHTML used")}
get offsetParent(){return this.parentNode?this.parentNode:null}
append(...nodes){nodes.forEach((node)=>{if(node===null||node===undefined)return;if(typeof node==="string")node=this.ownerDocument.createTextNode(node);if(node.parentNode)node.parentNode.removeChild(node);node.parentNode=this;this.children.push(node)})}
appendChild(node){this.append(node);return node}
insertBefore(node,before){if(node.parentNode)node.parentNode.removeChild(node);const index=this.children.indexOf(before);node.parentNode=this;if(index<0)this.children.push(node);else this.children.splice(index,0,node);return node}
removeChild(node){const index=this.children.indexOf(node);if(index>=0)this.children.splice(index,1);node.parentNode=null;return node}
remove(){if(this.parentNode)this.parentNode.removeChild(this)}
setAttribute(name,value){this.attributes[name]=String(value);if(name==="class")this.className=String(value)}
getAttribute(name){return Object.prototype.hasOwnProperty.call(this.attributes,name)?this.attributes[name]:null}
removeAttribute(name){delete this.attributes[name]}
addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)}
removeEventListener(type,handler){this.listeners[type]=(this.listeners[type]||[]).filter((item)=>item!==handler)}
dispatchEvent(event){event.target=event.target||this;let node=this;while(node){(node.listeners[event.type]||[]).slice().forEach((handler)=>handler(event));if(event.stopped)break;node=node.parentNode}return true}
click(){if(this.disabled)return;this.dispatchEvent(makeEvent("click"))}
focus(){this.ownerDocument.activeElement=this}
contains(node){while(node){if(node===this)return true;node=node.parentNode}return false}
closest(selector){let node=this;while(node){if(matches(node,selector))return node;node=node.parentNode}return null}
descendants(){return this.children.flatMap((child)=>child.tagName?[child].concat(child.descendants()):[])}
querySelectorAll(selector){return this.descendants().filter((node)=>matches(node,selector))}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
getBoundingClientRect(){return {left:0,top:0,width:0,height:0}}
}
class FakeText{
constructor(text){this.text=String(text);this.parentNode=null}
get textContent(){return this.text}
set textContent(value){this.text=String(value)}
remove(){if(this.parentNode)this.parentNode.removeChild(this)}
}
function makeEvent(type,extra){return Object.assign({type,defaultPrevented:false,stopped:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){this.stopped=true}},extra||{})}
function install(){
const doc={activeElement:null,hidden:false,listeners:{},createElement(tag){return new FakeNode(tag,doc)},createTextNode(text){return new FakeText(text)},getElementById(id){return doc.body.descendants().find((node)=>node.id===id)||null},querySelector(selector){return doc.body.querySelector(selector)},querySelectorAll(selector){return doc.body.querySelectorAll(selector)},addEventListener(type,handler){(doc.listeners[type]=doc.listeners[type]||[]).push(handler)},removeEventListener(type,handler){doc.listeners[type]=(doc.listeners[type]||[]).filter((item)=>item!==handler)},hasFocus(){return true},contains(node){return doc.body.contains(node)}}
doc.body=new FakeNode("body",doc)
global.document=doc
global.window=undefined
return doc
}
module.exports={install,makeEvent,htmlWrites,FakeNode}
