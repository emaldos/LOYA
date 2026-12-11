class FakeClassList{
constructor(owner){this.owner=owner}
list(){return String(this.owner.className||"").split(/\s+/).filter(Boolean)}
contains(name){return this.list().indexOf(name)>=0}
add(...names){const list=this.list();names.forEach((name)=>{if(list.indexOf(name)<0)list.push(name)});this.owner.className=list.join(" ")}
remove(...names){this.owner.className=this.list().filter((name)=>names.indexOf(name)<0).join(" ")}
toggle(name,force){const on=force===undefined?!this.contains(name):!!force;if(on)this.add(name);else this.remove(name);return on}
}
class FakeElement{
constructor(tag){this.tagName=String(tag).toUpperCase();this.children=[];this.parentNode=null;this.attributes={};this.listeners={};this.className="";this.ownText="";this.value="";this.disabled=false;this.checked=false;this.classList=new FakeClassList(this);this.dataset=new Proxy({}, {get:(_target,key)=>this.attributes["data-"+String(key).replace(/[A-Z]/g,(letter)=>"-"+letter.toLowerCase())],set:(_target,key,value)=>{this.attributes["data-"+String(key).replace(/[A-Z]/g,(letter)=>"-"+letter.toLowerCase())]=String(value);return true}})}
get textContent(){return this.ownText+this.children.map((child)=>child.textContent).join("")}
set textContent(value){this.children.forEach((child)=>{child.parentNode=null});this.children=[];this.ownText=String(value===null||value===undefined?"":value)}
get firstChild(){return this.children[0]||null}
get isConnected(){return true}
get options(){const self=this;const list=this.children.filter((child)=>child.tagName==="OPTION");return Object.assign(list,{})&&new Proxy(list,{get:(target,key)=>key==="length"?self.children.filter((child)=>child.tagName==="OPTION").length:target[key]})}
setAttribute(name,value){this.attributes[name]=String(value);if(name==="value")this.value=String(value);if(name==="disabled")this.disabled=true}
getAttribute(name){return Object.prototype.hasOwnProperty.call(this.attributes,name)?this.attributes[name]:null}
removeAttribute(name){delete this.attributes[name]}
appendChild(child){if(child.parentNode)child.parentNode.removeChild(child);child.parentNode=this;this.children.push(child);return child}
append(...nodes){nodes.forEach((node)=>this.appendChild(node))}
removeChild(child){const index=this.children.indexOf(child);if(index>=0)this.children.splice(index,1);child.parentNode=null;return child}
remove(index){if(typeof index==="number"){const options=this.children.filter((child)=>child.tagName==="OPTION");if(options[index])this.removeChild(options[index]);return}if(this.parentNode)this.parentNode.removeChild(this)}
addEventListener(type,handler){(this.listeners[type]=this.listeners[type]||[]).push(handler)}
dispatch(type,event){const payload=Object.assign({target:this,preventDefault(){},stopPropagation(){}},event||{});let node=this;while(node){(node.listeners[type]||[]).slice().forEach((handler)=>handler(payload));node=node.parentNode}}
click(){if(!this.disabled)this.dispatch("click")}
focus(){this.focused=true}
contains(node){let current=node;while(current){if(current===this)return true;current=current.parentNode}return false}
matches(selector){
return selector.split(",").some((part)=>{
const text=part.trim()
const attribute=/^\[([a-z-]+)(?:="?([^"\]]*)"?)?\]$/.exec(text)
if(attribute)return this.getAttribute(attribute[1])!==null&&(attribute[2]===undefined||this.getAttribute(attribute[1])===attribute[2])
if(text.charAt(0)===".")return text.slice(1).split(".").every((name)=>this.classList.contains(name))
return this.tagName===text.toUpperCase()
})
}
closest(selector){let node=this;while(node){if(node.matches&&node.matches(selector))return node;node=node.parentNode}return null}
walk(visit){this.children.forEach((child)=>{visit(child);child.walk(visit)})}
querySelectorAll(selector){const found=[];this.walk((node)=>{if(node.matches(selector))found.push(node)});return found}
querySelector(selector){return this.querySelectorAll(selector)[0]||null}
}
function makeDocument(){
const body=new FakeElement("body")
return {body,activeElement:null,createElement:(tag)=>new FakeElement(tag),addEventListener(){},getElementById:(id)=>body.querySelectorAll("[id]").find((node)=>node.getAttribute("id")===id)||null,querySelector:(selector)=>body.querySelector(selector),querySelectorAll:(selector)=>body.querySelectorAll(selector)}
}
function texts(node,selector){return node.querySelectorAll(selector).map((found)=>found.textContent)}
function settle(){return new Promise((resolve)=>setTimeout(resolve,0))}
module.exports={FakeElement,makeDocument,texts,settle}
