const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const pager=require("../../UI/js/components/pager.js")
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("FAIL: "+name)}}
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
class FakeElement{
constructor(tag){
this.tagName=tag
this.children=[]
this.listeners={}
this.attributes={}
this.className=""
this.value=""
this.disabled=false
this.textContent=""
this.style={setProperty(){}}
const names=new Set()
this.classList={add:(name)=>names.add(name),contains:(name)=>names.has(name)}
}
append(...nodes){this.children.push(...nodes)}
appendChild(node){this.children.push(node);return node}
setAttribute(name,value){this.attributes[name]=value}
addEventListener(name,handler){this.listeners[name]=handler}
fire(name,event){this.listeners[name](Object.assign({preventDefault(){},stopPropagation(){}},event||{}))}
select(){}
blur(){this.fire("blur")}
}
global.document={createElement:(tag)=>new FakeElement(tag)}
check("page counts",pager.pageCount(0,20)===1&&pager.pageCount(20,20)===1&&pager.pageCount(21,20)===2)
check("slice clamps past the end",JSON.stringify(pager.slice([1,2,3,4,5],9,2))==='{"rows":[5],"page":2,"pages":3}')
check("slice of nothing",JSON.stringify(pager.slice([],3,20))==='{"rows":[],"page":0,"pages":1}')
check("typed pages are one based and clamped",pager.typedPage("3",9)===2&&pager.typedPage("0",9)===0&&pager.typedPage("999",9)===8&&pager.typedPage(" 2 ",9)===1)
check("junk is refused",["","abc","-1","1.5","1e3",null].every((value)=>pager.typedPage(value,9)===null))
const host=new FakeElement("div")
const calls=[]
const sizes=[]
const bar=pager.create(host,{onPage:(page)=>calls.push(page),onSize:(size)=>sizes.push(size)})
bar.update({page:2,pages:6,label:"120 commands",size:50})
const [first,previous,input,label,next,last]=host.children[1].children
check("label and input",label.textContent==="of 6"&&input.value==="3"&&host.children[0].textContent==="120 commands")
first.fire("click")
previous.fire("click")
next.fire("click")
last.fire("click")
check("first, previous, next and last",JSON.stringify(calls)==="[0,1,3,5]")
calls.length=0
input.value="5"
input.fire("keydown",{key:"Enter"})
check("Enter goes to the typed page",JSON.stringify(calls)==="[4]")
calls.length=0
input.value="x"
input.fire("blur")
check("junk puts the current page back",calls.length===0&&input.value==="3")
input.value="5"
input.fire("keydown",{key:"Escape"})
check("Escape cancels",calls.length===0&&input.value==="3")
input.value="3"
input.fire("blur")
check("the current page does not reload",calls.length===0)
input.value="4"
document.activeElement=input
bar.update({page:2,pages:6,label:"121 commands",size:50})
check("a background update keeps a half typed number",input.value==="4"&&host.children[0].textContent==="121 commands")
bar.update({page:3,pages:6,label:"121 commands",size:50})
check("a new page still replaces the number",input.value==="4"&&label.textContent==="of 6")
bar.update({page:1,pages:6,label:"121 commands",size:50})
check("the box follows the page while focused",input.value==="2")
document.activeElement=null
bar.update({page:0,pages:1,label:"",size:20})
check("one page disables every button",[first,previous,next,last].every((node)=>node.disabled))
const select=host.children[2].children[0]
select.value="100"
select.fire("change")
check("page size",JSON.stringify(sizes)==="[100]")
const bare=new FakeElement("div")
pager.create(bare,{onPage(){}})
check("no size box without onSize",bare.children[2].children.length===0)
const css=read("UI","css","pager.css")
check("the bars are opaque",/--bar-solid:[^;}]*var\(--bg\)/.test(css)&&/\.data-bar\{[^}]*background:var\(--bar-solid\)/.test(css)&&/thead th\{[^}]*background:var\(--bar-solid\)/.test(css))
check("a narrow card wraps the bar instead of cutting it",/\.pager-bar\{[^}]*flex-wrap:wrap/.test(css))
for(const name of ["page-first","page-last"])check(name+" icon is local",fs.existsSync(path.join(ROOT,"Assets","icons",name+".svg")))
const page=read("UI","windows","main.html")
check("main window loads the pager",page.includes("css/pager.css")&&page.includes("components/pager.js"))
console.log("pager: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
