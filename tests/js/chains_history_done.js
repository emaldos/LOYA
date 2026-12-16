const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SRC=fs.readFileSync(path.join(ROOT,"UI","js","pages","chains_history.js"),"utf8")
let passed=0,failed=0
function check(name,cond,detail){if(cond){passed++;return}failed++;console.log("  FAIL  "+name+(detail?"  ->  "+detail:""))}
function eq(name,a,b){check(name,JSON.stringify(a)===JSON.stringify(b),JSON.stringify(a)+" != "+JSON.stringify(b))}
const sandbox={module:{exports:{}},console,Date,setTimeout,clearTimeout}
vm.createContext(sandbox)
vm.runInContext(SRC,sandbox)
const H=sandbox.module.exports
eq("nodes that end in done count as ok",H.chhNodesText({total:5,success:0,done:5}),"5/5 ok")
eq("done and success add up",H.chhNodesText({total:6,success:2,done:2,fail:1,skipped:1}),"4/6 ok, 1 failed, 1 skipped")
eq("ok never passes the total",H.chhNodesText({total:3,success:3,done:3}),"3/3 ok")
eq("success alone is unchanged",H.chhNodesText({total:6,success:4,fail:1,skipped:1}),"4/6 ok, 1 failed, 1 skipped")
eq("done and ok node states are ok",["done","ok","success","fail","failed","skipped","running","pending","other"].map(H.chhNodeStateKind),["ok","ok","ok","bad","bad","muted","live","idle","muted"])
const bars=H.chhTimelineBars([{node:"a",title:"A",state:"done",started_at:"2026-12-01T10:00:00+00:00",ended_at:"2026-12-01T10:00:02+00:00",duration_ms:2000}],"2026-12-01T10:00:00+00:00","2026-12-01T10:00:02+00:00")
check("a done node draws an ok bar",Array.isArray(bars)&&bars.length===1&&bars[0].kind==="ok",JSON.stringify(bars))
console.log(passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
