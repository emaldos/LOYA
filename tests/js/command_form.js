const fs=require("fs")
const path=require("path")
const ROOT=path.resolve(__dirname,"..","..")
const at=(...parts)=>path.join(ROOT,...parts)
const read=(...parts)=>fs.readFileSync(at(...parts),"utf8")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail===undefined?"":"  ->  "+JSON.stringify(detail)))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),[a,b])}
if(!fs.existsSync(at("UI","js","components","command-editor.js"))){check("the command form has its own editor",false);console.log("command_form: "+passed+" passed, "+failed+" failed");process.exit(1)}
const Elements=require(at("UI","js","components","elements.js"))
global.LoyaElements=Elements
const {LoyaCommandText:T}=require(at("UI","js","components","command-editor.js"))
const source=read("UI","js","components","command-editor.js"),formSource=read("UI","js","components","command-form.js"),css=read("UI","css","command-form.css"),notes=read("UI","js","pages","notes.js"),commands=read("UI","js","pages","commands.js"),main=read("UI","windows","main.html")
const CMD='curl "http://{IPv4}:{Port}/" -d \'{"u":"{Username}"}\' -w "%{http_code}"\ndocker ps --format "{{.Names}} {{=IPv4}}"\nawk \'{ if(x) {print} }\' {!tmp}/out'
const shown=T.split(CMD)
check("the marks are not part of the shown text",!/\{[!=]/.test(shown.text)&&shown.text.includes("{tmp}/out")&&shown.text.includes("{{IPv4}}"),shown.text)
eq("and are put back on save",T.join(shown.text,shown.marks),CMD)
eq("what is marked, in the shown text",T.spans(shown.text,shown.marks).map((span)=>[shown.text.slice(span.start,span.end),span.kind]),[["{IPv4}","element"],["{Port}","element"],["{Username}","element"],["{IPv4}","forced"],["{tmp}","ignored"]])
const cases=JSON.parse(read("tests","fixtures","element_cases.json"))
const texts=[];(function walk(value){if(typeof value==="string")texts.push(value);else if(value&&typeof value==="object")Object.values(value).forEach(walk)})(cases)
const round=texts.filter((text)=>{const part=T.split(text);return T.join(part.text,part.marks)!==text})
eq("every shared case survives load and save",round,[])
const placed=texts.filter((text)=>{const part=T.split(text);const list=T.spans(part.text,part.marks);const raw=Elements.parse(text);return list.length!==raw.length||list.some((span,index)=>part.text.slice(span.start,span.end)!=="{"+raw[index].key+"}"||span.kind!==raw[index].kind)})
eq("every shared case is marked where its parser says",placed,[])
const track=(before,marks,after,caret)=>T.track(before,after,marks,caret).marks
const one=[{at:2,mark:"!"}]
eq("typing before an ignored word moves its mark",track("a {x} b",one,"ZZa {x} b",2),[{at:4,mark:"!"}])
eq("typing after it does not",track("a {x} b",one,"a {x} bZ",8),one)
eq("renaming it keeps it ignored",track("a {x} b",one,"a {xy} b",5),one)
eq("deleting its brace drops the mark",track("a {x} b",one,"a x} b",2),[])
eq("two equal words: deleting the second keeps the first mark",track("{t}{t}",[{at:0,mark:"!"}],"{t}",3),[{at:0,mark:"!"}])
eq("two equal words: deleting the first leaves the second plain",track("{t}{t}",[{at:0,mark:"!"}],"{t}",0),[])
eq("a mark on something that is no name any more is not saved",T.join("a {x,y} b",one),"a {x,y} b")
eq("nor after a dollar",T.join("a${x}",[{at:2,mark:"!"}]),"a${x}")
eq("text that looks like a mark is stored as text",[T.join("a {!x} {=y} {!!z}",[]),T.join("a {x}",one)],["a {!!x} {!=y} {!!!z}","a {!x}"])
eq("and is shown as it was typed, without a mark",[T.split("a {!!x} {!=y} {!!!z}").text,T.spans("a {!x} {=y}",[])],["a {!x} {=y} {!!z}",[]])
eq("its reason",T.explain("a {!x} {b}",[]).map((item)=>[item.start,item.end,item.kind,item.code]),[[2,6,"plain","literal"],[7,10,"element",""]])
eq("a mark that turned into text by typing is text",T.join("a {!x}",one),"a {!!x}")
eq("text that loses its ! is what is left",T.spans("a {x}",[{at:2,mark:"~"}]).map((span)=>span.kind),["element"])
let seedOf=7;const draw=(limit)=>{seedOf=(Math.imul(seedOf,1103515245)+12345)&0x7fffffff;return (seedOf>>>9)%limit}
const PIECES=["{!a}","{=a}","{a}","{!!a}","{!=a}","{{","}}","${","}","{","!","=","a"," ","\"","\n","{ a }","{{!a}}"]
const wrongText=[],wrongLoad=[],wrongPlace=[]
for(let round=0;round<6000;round++){
let text="";for(let count=1+draw(7);count>0;count--)text+=PIECES[draw(PIECES.length)]
const stored=T.join(text,[]),again=T.split(stored)
if(Elements.plain(stored)!==text&&wrongText.length<3)wrongText.push([text,stored,Elements.plain(stored)])
if((again.text!==text||T.join(again.text,again.marks)!==stored)&&wrongLoad.length<3)wrongLoad.push([text,stored,again])
const back=T.split(text)
if(T.join(back.text,back.marks)!==text&&wrongLoad.length<3)wrongLoad.push(["stored",text,back])
if(T.spans(text,[]).some((span)=>text.slice(span.start,span.end)!=="{"+span.key+"}")&&wrongPlace.length<3)wrongPlace.push(text)
}
eq("whatever is typed is sent as it was typed",wrongText,[])
eq("and loads and saves as it is",wrongLoad,[])
eq("with its elements in their place",wrongPlace,[])
const pairIn=(text,offset)=>T.pairAt(T.explain(text,[]),offset)
eq("which pair is under the pointer, the inner one of two",[pairIn("a {b} c",3),pairIn("a {b} c",5),pairIn("a {b} c",6),pairIn("{ {a} }",4),pairIn("{{b}}",2)],[{start:2,end:5},{start:2,end:5},null,{start:2,end:5},{start:1,end:4}])
eq("a position stays on the same text when spaces go",T.mapPosition("a { IPv4 } b","a {IPv4} b",8),7)
const live={ipv4:"10.0.0.5",password:"Winter2026!",empty:""}
eq("the preview is filled, secrets are masked, ignored stays {word}",T.preview("x {IPv4} {Password} {!tmp} {Port}\n y",live),"x 10.0.0.5 "+T.MASK+" {tmp} {Port} ⏎ y")
const parts=T.filledParts("curl {IPv4} {Password}\\\n -x {Port} {!tmp} {{=IPv4}}",Object.assign({},live,{ipv4:"{Port}"}))
eq("the whole command as it runs: line breaks kept, secrets masked, ignored as {word}",parts.map((item)=>item.text).join(""),"curl {Port} "+T.MASK+"\\\n -x {Port} {tmp} {{Port}}")
eq("values and elements without a value are told apart, a value is not read again",parts.filter((item)=>item.state).map((item)=>[item.text,item.state]),[["{Port}","value"],[T.MASK,"value"],["{Port}","missing"],["{Port}","value"]])
eq("an empty value counts as none, like in the chips",T.filledParts("{empty}",live),[{text:"{empty}",state:"missing"}])
check("the Runs on line is a button that opens to the whole text",/<button type="button" class="cmdform-preview" id="cmdFormPreview" aria-expanded="false" aria-controls="cmdFormFull">/.test(formSource)&&/id="cmdFormFull" role="region"[^>]*tabindex="0" hidden/.test(formSource)&&/fullOpen=!fullOpen\ndrawFound\(\)/.test(formSource)&&/setAttribute\("aria-expanded",fullOpen\?"true":"false"\)/.test(formSource))
check("open: wrapped, line breaks kept, ten lines and then its own scrolling",/\.cmdform-full\{[^}]*max-height:216px[^}]*overflow:auto[^}]*line-height:20px[^}]*white-space:pre-wrap[^}]*overflow-wrap:anywhere/.test(css))
check("the state is kept by the form, not by what is typed",(formSource.match(/fullOpen=/g)||[]).length===2)
check("a value that looks like an element is not read again",T.preview("{IPv4}",{ipv4:"{!x} {Port}"})==="{!x} {Port}")
eq("lines for the highlight layer join to the text",T.lines(shown.text,T.spans(shown.text,shown.marks)).map((line)=>line.parts.map((part)=>part.text).join("")).join("\n"),shown.text)
const reasons=T.explain("docker {{.Names}} {{IPv4}} {a,b} {!x} ${y}",[])
check("the reason of a plain one, at its place in the shown text",/inside \{\{ \}\}/.test(T.plainReason(reasons,"docker {{.Names}} {".length))&&/not a name/.test(T.plainReason(reasons,"docker {{.Names}} {{IPv4}} ".length)),reasons)
const marked=T.explain("{x} {{IPv4}}",[{at:0,mark:"!"}])
check("reasons keep their place behind a hidden mark",/inside/.test(T.plainReason(marked,5)),marked)
const big="{".repeat(1<<20)
const before=process.hrtime.bigint();T.split(big);T.spans(big,[]);void before
check("a megabyte of braces ends",true)
function makeEditor(value){
const listeners={},classes={}
const element=()=>({childNodes:[],get firstChild(){return this.childNodes[0]},style:{},dataset:{},className:"",classList:{toggle(){},add(){},remove(){}},appendChild(node){this.childNodes.push(node);node.parentNode=this;return node},insertBefore(node,ref){const index=ref?this.childNodes.indexOf(ref):this.childNodes.length;this.childNodes.splice(index,0,node);return node},removeChild(node){this.childNodes.splice(this.childNodes.indexOf(node),1);this.removed=(this.removed||0)+1},querySelectorAll:()=>[],addEventListener(){},setAttribute(){},getBoundingClientRect:()=>({left:0,top:0,right:0,bottom:0,width:0,height:0})})
const layer=element()
const native={stack:[],redo:[]}
const input=Object.assign(element(),{value:"",selectionStart:0,selectionEnd:0,selectionDirection:"none",focus(){doc.activeElement=input},setSelectionRange(a,b,d){this.selectionStart=a;this.selectionEnd=b;this.selectionDirection=d||"none"},setRangeText(text,a,b){this.value=this.value.slice(0,a)+text+this.value.slice(b)},addEventListener(name,fn){(listeners[name]=listeners[name]||[]).push(fn)}})
const root=Object.assign(element(),{scrollHeight:1,clientHeight:1,querySelector:(s)=>s===".cmded-layer"?layer:input})
const fire=(name,event)=>(listeners[name]||[]).forEach((fn)=>fn(Object.assign({preventDefault(){this.prevented=true},key:""},event||{})))
const write=(text,type)=>{
native.stack.push([input.value,input.selectionStart]);native.redo.length=0
const a=input.selectionStart,b=input.selectionEnd
fire("beforeinput",{inputType:type||"insertText"})
input.value=input.value.slice(0,a)+text+input.value.slice(b)
input.selectionStart=input.selectionEnd=a+text.length
fire("input",{inputType:type||"insertText"})
}
const doc={activeElement:null,createElement:(tag)=>doc.count++===0?root:element(),count:0,createTextNode:(text)=>({nodeValue:text}),createDocumentFragment:element,execCommand(command,ui,text){if(command!=="insertText"&&command!=="delete")return false;write(command==="delete"?"":text,command==="delete"?"deleteContentBackward":"insertText");return true}}
const {LoyaCommandEditor}=new Function("document","requestAnimationFrame","cancelAnimationFrame","LoyaElements","require","module",source+"\nreturn {LoyaCommandEditor}")(doc,()=>1,()=>{},Elements,require,undefined)
const editor=LoyaCommandEditor.create(element(),{value})
return {editor,input,layer,fire,rawCopied:(stored)=>LoyaCommandEditor.rawCopied&&LoyaCommandEditor.rawCopied(stored),
type(text,from,to){input.setSelectionRange(from,to===undefined?from:to);doc.activeElement=input;write(text)},
backspace(position){input.setSelectionRange(position-1,position);write("","deleteContentBackward")},
undo(){if(editor.undo())return;const last=native.stack.pop();if(!last)return;native.redo.push([input.value,input.selectionStart]);input.value=last[0];input.selectionStart=input.selectionEnd=last[1];fire("input",{inputType:"historyUndo"})},
redo(){if(editor.redo())return;const next=native.redo.pop();if(!next)return;native.stack.push([input.value,input.selectionStart]);input.value=next[0];fire("input",{inputType:"historyRedo"})},
paste(text){input.setSelectionRange(input.selectionStart,input.selectionEnd);let prevented=false;fire("paste",{clipboardData:{getData:()=>text},preventDefault(){prevented=true}});if(!prevented)write(text,"insertFromPaste")}}
}
const span=(w,word,index)=>w.editor.spans.filter((item)=>item.key===word)[index||0]
let w=makeEditor("a {IPv4} b {IPv4} c")
w.editor.toggle(span(w,"IPv4",1))
eq("ignoring one occurrence touches only that one",w.editor.value(),"a {IPv4} b {!IPv4} c")
eq("the textarea text does not change, so the caret cannot move",w.input.value,"a {IPv4} b {IPv4} c")
w.undo();eq("undo takes the menu action back in one step",w.editor.value(),"a {IPv4} b {IPv4} c")
w.redo();eq("redo does it again",w.editor.value(),"a {IPv4} b {!IPv4} c")
w.type("XX",0)
eq("typing keeps it",w.editor.value(),"XXa {IPv4} b {!IPv4} c")
w.undo();eq("undo of the typing keeps it",w.editor.value(),"a {IPv4} b {!IPv4} c")
w.undo();eq("the next undo takes the menu action back",w.editor.value(),"a {IPv4} b {IPv4} c")
w.redo();w.redo();eq("redo brings both back in order",w.editor.value(),"XXa {IPv4} b {!IPv4} c")
w=makeEditor("a {IPv4} b {IPv4} c")
w.editor.toggleAll("IPv4","element")
eq("ignore all of one name",w.editor.value(),"a {!IPv4} b {!IPv4} c")
w.undo();eq("is one step back",w.editor.value(),"a {IPv4} b {IPv4} c")
w=makeEditor("x {!tmp} y")
w.input.setSelectionRange(2,7);w.fire("cut",{});w.type("",2,7)
eq("cut removes the word with its mark",w.editor.value(),"x  y")
w.undo();eq("undo of the cut brings the mark back",w.editor.value(),"x {!tmp} y")
w.input.setSelectionRange(2,7);w.fire("copy",{});w.input.setSelectionRange(9,9);w.paste("{tmp}")
eq("copy and paste inside bring the mark along",w.editor.value(),"x {!tmp} y{!tmp}")
w.undo();eq("and undo takes it away",w.editor.value(),"x {!tmp} y")
w.input.setSelectionRange(0,1);w.fire("copy",{});w.input.setSelectionRange(9,9);w.paste("{tmp}")
eq("the same text from somewhere else has no mark",w.editor.value(),"x {!tmp} y{tmp}")
w=makeEditor("")
w.paste("curl {!a} {=b} {IPv4}")
eq("text with a ! that is pasted is that text",[w.input.value,w.editor.value()],["curl {!a} {=b} {IPv4}","curl {!!a} {!=b} {IPv4}"])
w=makeEditor("x ")
w.rawCopied("curl {!a} {=b} {!!c}");w.input.setSelectionRange(2,2);w.paste("curl {!a} {=b} {!!c}")
eq("what Copy raw copied keeps its marks",[w.input.value,w.editor.value()],["x curl {a} {b} {!c}","x curl {!a} {=b} {!!c}"])
w.undo();eq("and undo removes it in one step",w.editor.value(),"x ")
w.input.setSelectionRange(2,2);w.paste("curl {!a}")
eq("other text does not",w.editor.value(),"x curl {!!a}")
w=makeEditor("x {a}");w.rawCopied("{!a}");w.input.setSelectionRange(0,1);w.fire("copy",{});w.input.setSelectionRange(5,5);w.paste("{!a}")
eq("after something else was copied here neither",w.editor.value(),"x {a}{!!a}")
w=makeEditor("x {!b} y")
w.rawCopied("{!b}");w.input.setSelectionRange(2,5);if(w.editor.paste)w.editor.paste("{!b}")
eq("Paste of the menu does the same over a selection",w.editor.value(),"x {!b} y")
w=makeEditor("echo ")
w.type("{!x}",5)
eq("a typed ! is text",[w.input.value,w.editor.value(),w.editor.spans.length],["echo {!x}","echo {!!x}",0])
w.undo();eq("and one step",w.editor.value(),"echo ")
w.redo();w.editor.apply(w.editor.force({start:5,end:9}).text)
eq("Element makes it an element",[w.input.value,w.editor.value()],["echo {x}","echo {x}"])
w.undo();eq("undo makes it text again",[w.input.value,w.editor.value()],["echo {!x}","echo {!!x}"])
eq("an action that changes nothing is no step",w.editor.apply(w.editor.value()),false)
w=makeEditor("echo {{!!x}} {{!note}} {!!y}")
eq("text inside a template keeps its escape, a comment has none",[w.input.value,w.editor.value()],["echo {{!x}} {{!note}} {!y}","echo {{!!x}} {{!note}} {!!y}"])
w.type("Q",0)
eq("also while something before it changes",w.editor.value(),"Qecho {{!!x}} {{!note}} {!!y}")
w=makeEditor("a {!b} c")
w.input.setSelectionRange(2,5);w.fire("copy",{});w.input.setSelectionRange(8,8);w.paste("{b}");w.type("!",3)
eq("a ! typed into an ignored word makes it that text",w.editor.value(),"a {!!b} c{!b}")
w.undo();eq("and undo brings the ignored one back",w.editor.value(),"a {!b} c{!b}")
for(const [stored,word,put,wanted] of [["echo {!b} x","{b}","{IPv4}","echo {IPv4} x"],["echo {=b} x","{b}","{IPv4}","echo {IPv4} x"],["echo {!b} x","{b","{IPv4","echo {IPv4} x"],["a {!b}{!c}","{b}","{z}","a {z}{!c}"],["a {!b}{!c}","{b}{c}","{z}","a {z}"],["a {!b}{!b}","{b}","{b}","a {b}{!b}"]]){
for(const how of ["insertText","insertFromPaste"]){
w=makeEditor(stored)
const from=w.input.value.indexOf(word)
w.input.setSelectionRange(from,from+word.length)
if(how==="insertText")w.type(put,from,from+word.length)
else w.paste(put)
eq(how+" "+put+" over "+word+" in "+stored+" does not take its mark",w.editor.value(),wanted)
w.undo();eq("and undo brings the mark back",w.editor.value(),stored)
}
}
w=makeEditor("echo {!b} x")
w.type("{}",5,8);w.type("IPv4",6)
eq("typing the new word brace by brace over a selected ignored one",w.editor.value(),"echo {IPv4} x")
w=makeEditor("echo {!b} x")
w.editor.insert(5,8,"{IPv4}")
eq("the same from the element list",w.editor.value(),"echo {IPv4} x")
w=makeEditor("a {!b} c")
w.input.setSelectionRange(2,5);w.fire("copy",{});w.input.setSelectionRange(8,8);w.type("{b}",8)
eq("text that is typed never takes the mark of something that was copied",w.editor.value(),"a {!b} c{b}")
w=makeEditor("a {b} c")
w.editor.toggle(span(w,"b"));w.type("X",7);w.backspace(8);w.editor.toggle(span(w,"b"));w.type("Y",7)
const seen=[w.editor.value()]
for(let step=0;step<5;step++){w.undo();seen.push(w.editor.value())}
eq("undo goes back through the same text with the marks it had each time",seen,["a {b} cY","a {b} c","a {!b} c","a {!b} cX","a {!b} c","a {b} c"])
const again=[]
for(let step=0;step<5;step++){w.redo();again.push(w.editor.value())}
eq("and redo forward through them",again,seen.slice(0,5).reverse())
w=makeEditor("{b}")
w.type("Z",3);w.editor.toggle(span(w,"b"));w.type("",3,4);w.type("Z",3);w.editor.toggle(span(w,"b"))
const back=[w.editor.value()]
for(let step=0;step<5;step++){w.undo();back.push(w.editor.value())}
eq("the same with the text in between removed and typed again",back,["{b}Z","{!b}Z","{!b}","{!b}Z","{b}Z","{b}"])
w=makeEditor("docker {{ IPv4 }} and {a,b} {{Port}}")
w.input.setSelectionRange(8,36,"backward")
let result=w.editor.force({start:8,end:36})
eq("Element on a selection: how many, and why not the rest",[result.count,result.refused.length],[2,1])
w.editor.apply(result.text)
eq("forced ones are stored with = and shown without",[w.editor.value(),w.input.value],["docker {{=IPv4}} and {a,b} {{=Port}}","docker {{IPv4}} and {a,b} {{Port}}"])
eq("the selection stays on the same text, in its direction",[w.input.value.slice(w.input.selectionStart,w.input.selectionEnd),w.input.selectionDirection],["{IPv4}} and {a,b} {{Port}}","backward"])
w.undo();eq("undo takes the whole action back in one step, spaces too",w.editor.value(),"docker {{ IPv4 }} and {a,b} {{Port}}")
w=makeEditor("one\n{IPv4}\nthree")
w.type("\nnew",3)
w.backspace(4)
check("nothing is removed from the layer while typing, so the browser keeps one undo step for a typed word",!w.layer.removed)
w=makeEditor("a\r\nb {!x}\r\nc")
eq("line ends are kept when nothing is changed",[w.input.value,w.editor.value()],["a\nb {x}\nc","a\r\nb {!x}\r\nc"])
w.editor.toggle(span(w,"x"));eq("an action works with the shown ones",w.editor.value(),"a\nb {x}\nc")
w.undo();eq("and undo gives the stored text back",w.editor.value(),"a\r\nb {!x}\r\nc")
w.type("Z",0);eq("after an edit they are those of the form",w.editor.value(),"Za\nb {!x}\nc")
eq("every shared case opens and saves byte for byte in the form",texts.concat(["a\r\n{!x}\r","{!!x}\r\n{!=y}"]).filter((text)=>text.length<20000&&makeEditor(text).editor.value()!==text),[])
eq("and after typing a letter and taking it back",texts.filter((text)=>text.length<20000&&!text.includes("\r")).filter((text)=>{const made=makeEditor(text);made.type("Q",0);made.undo();return made.editor.value()!==text}),[])
eq("every shared case is shown as the text that is sent",texts.filter((text)=>T.split(text).text!==Elements.plain(text)),[])
const Form=new Function("document","window","LoyaCommandText","LoyaCommandEditor","LoyaElements","NotesEd","module",formSource+"\nreturn LoyaCommandForm")({},{},T,{},Elements,require(at("UI","js","pages","notes_editor_core.js")),undefined)
const full={cmd_note_title:"t",category:"c",sub_category:"s",command:"id",tags:"a,b"}
eq("errors are told per field",[Form.check({command:" "},{}),Object.keys(Form.check({command:"id"},{required:["cmd_note_title","command","category","sub_category"]})),Form.check(full,{required:["cmd_note_title","command","category","sub_category"]})],[{command:"Write the command first."},["cmd_note_title","category","sub_category"],{}])
check("the five tags limit",/at most 5/.test(Form.check(Object.assign({},full,{tags:"a,b,c,d,e,f"}),{tagMax:5}).tags)&&!Form.check(Object.assign({},full,{tags:"a,b,c,d,e,f"}),{tagMax:5,tagsBefore:"a,b,c,d,e,f"}).tags&&!Form.check(Object.assign({},full,{tags:"a,b,c,d,e,f"}),{}).tags)
eq("the counter",[Form.tagCounter("a, b",{tagMax:5}),Form.tagCounter("a,b,c,d,e",{tagMax:5}),Form.tagCounter("a",{})],[{label:"2 / 5",full:false},{label:"5 / 5",full:true},{label:"1 tag",full:false}])
eq("a server message goes to its field",["Category is required.","Sub Category is required.","Command Note Title is required.","The command block \"x\" has 6 tags. A command block can have at most 5.","Command is required.","Update failed."].map(Form.fieldOfError),["category","sub_category","cmd_note_title","tags","command",""])
eq("a shell type that is not in the list",[Form.typeChoice("powershell"),Form.typeChoice("Python"),Form.typeChoice("")],[{type:"PowerShell",other:""},{type:"Other",other:"Python"},{type:"Linux Shell",other:""}])
const list=(text)=>{const part=T.split(text);return T.spans(part.text,part.marks)}
eq("chips: one per name, values, secrets masked, no value, ignored apart",Form.chipModel(list("{IPv4} {IPv4} {Password} {Port} {!IPv4}"),{name:"DC",map:live}).map((chip)=>[chip.key,chip.ignored,chip.count,chip.state||"",chip.value||""]),[["IPv4",false,2,"set","10.0.0.5"],["Password",false,1,"set",T.MASK],["Port",false,1,"missing",""],["IPv4",true,1,"",""]])
check("no live target: no values and no 'no value'",Form.chipModel(list("{IPv4}"),null)[0].state==="none")
eq("chips: an open element with several values in the live profile says how many",Form.chipModel(list("{IPv4} {Port} {Domain}"),{name:"DC",map:{},choices:{ipv4:3,port:1}}).map((chip)=>[chip.key,chip.state,chip.value]),[["IPv4","choose","3 values"],["Port","missing",""],["Domain","missing",""]])
check("chips: a set value never turns into a choice",Form.chipModel(list("{IPv4}"),{name:"DC",map:live,choices:{ipv4:3}})[0].state==="set")
check("test run: only with the picker and the terminal, through the picker",/function testRunReady\(\)\{return typeof LoyaValuePicker!=="undefined"&&!!LoyaValuePicker&&typeof termDispatchRun==="function"\}/.test(formSource)&&formSource.includes("LoyaValuePicker.resolveForRun([text],{title,mode:\"command\"})"))
check("find: the tab is called Elements",formSource.includes("is not in Elements yet")&&!formSource.includes("Set Elements")&&formSource.includes("elementsTabShowKey"))
const labels=(model)=>model.filter((item)=>!item.sep).map((item)=>item.label)
const menuOf=(text,range,opts)=>{
const part=T.split(text)
const all=T.spans(part.text,part.marks),editor={text:part.text,spans:all,explained:T.explain(part.text,part.marks),reason(start){return T.plainReason(this.explained,start)},input:{selectionStart:0,selectionEnd:0},force:(r)=>Elements.force(text,T.toStored(part.text,part.marks,r.start),T.toStored(part.text,part.marks,r.end))}
const hitSpan=opts&&opts.span!==undefined?all[opts.span]:null
return Form.menuModel({span:hitSpan,pair:opts&&opts.pair?range:hitSpan?{start:hitSpan.start,end:hitSpan.end}:null,selection:opts&&opts.selection?range:null,range:range||(hitSpan&&{start:hitSpan.start,end:hitSpan.end})||null},editor,{live:{name:"DC",map:live}})
}
eq("menu of an element",labels(menuOf("{a} {a}",null,{span:0})).slice(0,4),["Ignore - Not element","Ignore all {a} in this command","Set value for the live target","Find in Targets"])
eq("only one of it: no Ignore all",labels(menuOf("{a}",null,{span:0})).slice(0,2),["Ignore - Not element","Set value for the live target"])
eq("menu of an ignored one",labels(menuOf("{!a} x",null,{span:0}))[0],"Use as element")
check("the normal text menu is always there",["Undo","Redo","Cut","Copy","Paste","Select all"].every((label)=>labels(menuOf("plain",null,{})).includes(label)))
eq("a selection without braces does not offer Element",labels(menuOf("plain text",{start:0,end:5},{selection:true}))[0],"Undo")
eq("a selection with two pairs says how many",labels(menuOf("{{a}} {{b}}",{start:0,end:11},{selection:true}))[0],"Element (2 in the selection)")
let item=menuOf("x {a,b} y",{start:2,end:7},{selection:true})[0]
check("not a name: shown disabled, with the shared reason",item.label==="Element"&&item.disabled===true&&item.note.includes(Elements.REASONS.not_name),item)
item=menuOf("docker {{.Names}}",{start:8,end:16},{selection:true})[0]
check("the reason is about the inner pair that was refused, not the braces around it",item.disabled===true&&item.note.includes(Elements.REASONS.not_name),item)
eq("half a pair stands for the whole pair",labels(menuOf("x {{abc}} y",{start:3,end:6},{selection:true}))[0],"Element")
item=menuOf("docker {{abc}}",{start:8,end:13},{pair:true})[0]
check("right click on a plain pair: Element, with the reason why it is plain",item.label==="Element"&&!item.disabled&&item.note===Elements.REASONS.double,item)
check("colours live in their own file and theme.css is not touched",/--cmd-el:/.test(css))
const block=(selector)=>{const found=css.split("\n").find((line)=>line.startsWith(selector+"{"));return Object.fromEntries(Array.from(found.matchAll(/--([a-z-]+):([^;}]+)/g)).map((m)=>[m[1],m[2]]))}
const dark=block(":root"),light=Object.assign({},dark,block('[data-theme="light"]')),royal=Object.assign({},dark,block('[data-theme="royal"]'))
const rgb=(value)=>{let m=/^#([0-9a-f]{6})$/i.exec(value.trim());if(m)return [0,2,4].map((i)=>parseInt(m[1].slice(i,i+2),16)).concat(1);m=/rgba?\(([^)]+)\)/.exec(value);const n=m[1].split(",").map(Number);return n.slice(0,3).concat(n[3]===undefined?1:n[3])}
const over=(top,under)=>{const a=rgb(top),b=under;return [0,1,2].map((i)=>a[i]*a[3]+b[i]*(1-a[3]))}
const light2=(c)=>{const f=c.slice(0,3).map((v)=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)});return 0.2126*f[0]+0.7152*f[1]+0.0722*f[2]}
const contrast=(a,b)=>{const x=light2(a),y=light2(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05)}
for(const [name,theme] of [["dark",dark],["light",light],["royal",royal]]){
const ratio=contrast(rgb(theme["cmd-el"]),over(theme["cmd-el-bg"],rgb(theme["cmd-field"])))
const grey=contrast(rgb(theme["cmd-ig"]),over(theme["cmd-ig-bg"],rgb(theme["cmd-field"])))
check(name+": green on its chip is at least 4.5:1",ratio>=4.5,ratio)
check(name+": grey of an ignored one is at least 4.5:1",grey>=4.5,grey)
check(name+": error text is at least 4.5:1",contrast(rgb(theme["cmd-bad"]),rgb(theme["cmd-page"]))>=4.5)
}
check("green is not the only signal: underline and outline",/\.cmded-element\{[^}]*box-shadow:0 0 0 1px[^}]*text-decoration-line:underline/.test(css)&&/\.cmd-card-el-element\{[^}]*box-shadow[^}]*underline/.test(css))
const shared=/\.cmded-layer,\.cmded-input\{([^}]*)\}/.exec(css)
check("layer and textarea share every metric in one rule",!!shared&&["font-family","font-size","line-height","letter-spacing","padding","white-space","overflow-wrap","word-break","tab-size"].every((name)=>shared[1].includes(name+":"))&&!/\.cmded-(element|ignored)\{[^}]*(padding|border:|margin|font)/.test(css))
check("the text only turns transparent when the layer is drawn",css.includes(".cmded-live .cmded-input{color:transparent")&&!css.split("\n").some((line)=>line.startsWith(".cmded-input{")&&line.includes("color:transparent")))
check("a scroll bar that comes and goes cannot rewrap the text",/\.cmded\{[^}]*scrollbar-gutter:stable/.test(css))
check("notes, report fields and the Commands page open the same form",/LoyaCommandForm\.open\(\{/.test(notes)&&/LoyaCommandForm\.open\(\{/.test(commands)&&!/cmdsFieldTitle/.test(commands)&&!/notesCmdTitle/.test(notes))
check("the form asks before it overwrites a block that was changed meanwhile",/conflict\(\)\.then\(\(go\)=>go&&!closed\?options\.onSave\(data\):false\)/.test(formSource)&&/current:existing&&/.test(notes)&&/current:isEdit/.test(commands))
check("editing keeps what the form does not show, like the place of the block",/const card=Object\.assign\(\{\},existing,data\)/.test(notes))
check("nothing works in the form while LOYA is locked",/if\(closed\|\|locked\(\)/.test(formSource))
check("note and viewer mark elements, Copy is filled",/LoyaCommandText\.paint\(/.test(notes)&&/notesPaintCards\(body\)/.test(notes)&&(notes.match(/notesCopyCommand\(/g)||[]).length>=4)
check("scripts and styles are loaded, after the elements rule",main.indexOf("components/elements.js")>0&&main.indexOf("components/elements.js")<main.indexOf("components/command-editor.js")&&main.indexOf("components/command-editor.js")<main.indexOf("components/command-form.js")&&main.includes("css/command-form.css"))
check("Copy raw tells the editor what it copied, in a note and in Commands",/notesProCopy\(data\.command\|\|"",[^;]*;LoyaCommandEditor\.rawCopied\(data\.command\)/.test(notes)&&/function cmdsCopyRaw\(row\)\{\ncmdsCopyText\(row\.command\)\n[^\n]*LoyaCommandEditor\.rawCopied\(row\.command\)/.test(commands)&&(commands.match(/cmdsCopyRaw\(row\)/g)||[]).length===5)
check("no second parser",!/\/\\\{\[\^\{\}/.test(formSource)&&!/notesPhIsCandidate/.test(notes)&&/LoyaElements\.parse\(t\)/.test(notes))
const pre={childNodes:[{nodeType:3,textContent:"a {x} "},{nodeType:1,textContent:"{tmp}",classList:{contains:(name)=>name==="cmd-card-ignored"}},{nodeType:1,textContent:"{y}",classList:{contains:(name)=>name==="cmd-card-forced"}}]}
eq("a block drawn by the server gives its marks back, so Copy and Edit know them",T.storedOf(pre),"a {x} {!tmp}{=y}")
const drawn=(nodes)=>({childNodes:nodes.map((node)=>typeof node==="string"?{nodeType:3,textContent:node}:{nodeType:1,textContent:node[1],classList:{contains:(name)=>name===node[0]}})})
eq("a literal drawn by the server gives its escape back",T.storedOf(drawn(["a ",["cmd-card-literal","{!x}"]," ",["cmd-card-literal","{=y}"]," {{!note}} {z}"])),"a {!!x} {!=y} {{!note}} {z}")
eq("marks in drawn text are text",T.storedOf(drawn(["a {!x} {=y} {!!z} {IPv4}"])),"a {!!x} {!=y} {!!!z} {IPv4}")
const painted={childNodes:[],get firstChild(){return this.childNodes[0]||null},removeChild(node){this.childNodes.splice(this.childNodes.indexOf(node),1)},appendChild(node){this.childNodes.push(node)}}
const documentBefore=global.document
global.document={createTextNode:(text)=>({nodeType:3,textContent:text}),createElement:()=>({nodeType:1,textContent:"",className:"",get classList(){return {contains:(name)=>this.className.split(" ").includes(name)}}})}
;["q={!!lucene} {!ig} {IPv4} {=f} {!=it}","{{!!x}} {{!note}} ${!!y}","plain"].forEach((stored)=>{
T.paint(painted,stored)
const elements=require("../../UI/js/components/elements.js")
eq("a drawn block shows what is sent: "+stored,painted.childNodes.map((node)=>node.textContent).join(""),elements.plain(stored))
delete painted.loyaCommand
eq("and can be read back: "+stored,T.storedOf(painted),stored)
})
global.document=documentBefore
eq("the line of what runs shows a literal as it is sent",T.filledParts("a {!!x} {!z} {x}",{x:"1"}).map((part)=>part.text).join(""),"a {!x} {z} 1")
eq("the editor keeps a literal byte for byte",T.join(T.split("a {!!x} {!=y} {!z}").text,T.split("a {!!x} {!=y} {!z}").marks),"a {!!x} {!=y} {!z}")
eq("the editor shows a literal as it is sent and not as a mark",[T.split("a {!!x} {!=y}").text,T.spans("a {!x} {=y}",T.split("a {!!x} {!=y}").marks)],["a {!x} {=y}",[]])
pre.loyaCommand="kept {!z}"
eq("a block drawn here remembers its stored text",T.storedOf(pre),"kept {!z}")
global.bridgeCall=()=>Promise.resolve({name:"DC",map:{x:"1.2.3.4",tmp:"WRONG"}})
T.filled("a {x} {!tmp} {=y}").then((text)=>{
eq("Copy: filled, ignored as {word}, no marks",text,"a 1.2.3.4 {tmp} {y}")
global.bridgeCall=()=>Promise.reject(new Error("locked"))
return T.filled("a {x} {!tmp}")
}).then((text)=>{
eq("Copy without a live target: as it is shown",text,"a {x} {tmp}")
console.log("command_form: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
}).catch((err)=>{console.log("  FAIL  "+(err&&err.stack||err));process.exit(1)})
