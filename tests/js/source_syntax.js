const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
let checked=0,failed=0
function walk(folder){return fs.readdirSync(folder,{withFileTypes:true}).flatMap((entry)=>entry.isDirectory()?(entry.name==="vendor"?[]:walk(path.join(folder,entry.name))):[path.join(folder,entry.name)])}
for(const file of walk(path.join(ROOT,"UI"))){
if(!/\.(js|css|html)$/.test(file))continue
const name=path.relative(ROOT,file).split(path.sep).join("/")
const text=fs.readFileSync(file,"utf8")
checked++
if(/^(<{7} |={7}$|>{7} )/m.test(text)){failed++;console.log("FAIL: merge conflict marker in "+name)}
if(!file.endsWith(".js"))continue
try{new vm.Script(text,{filename:name})}catch(error){failed++;console.log("FAIL: "+name+" does not parse: "+error.message)}
}
console.log("source_syntax: "+checked+" files checked, "+failed+" failed")
process.exit(failed||checked<100?1:0)
