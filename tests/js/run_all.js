const fs=require("fs")
const path=require("path")
const childProcess=require("child_process")
const runnerDirectory=__dirname
const ownName=path.basename(__filename)
const timeoutMilliseconds=Number(process.env.LOYA_JS_RUNNER_TIMEOUT_MS||600000)
const onlyNames=process.argv.slice(2)
const runners=fs.readdirSync(runnerDirectory).filter(name=>name.endsWith(".js")&&name!==ownName&&(!onlyNames.length||onlyNames.includes(name))).sort()
const failures=[]
const startedAll=Date.now()
for(const name of runners){
  const started=Date.now()
  const result=childProcess.spawnSync(process.execPath,[path.join(runnerDirectory,name)],{cwd:path.resolve(runnerDirectory,"..",".."),encoding:"utf8",timeout:timeoutMilliseconds,maxBuffer:64*1024*1024})
  const output=((result.stdout||"")+(result.stderr||"")).replace(/\r\n/g,"\n").trimEnd()
  const lastLine=output.split("\n").filter(line=>line.trim()).pop()||"(no output)"
  const seconds=((Date.now()-started)/1000).toFixed(1)
  const timedOut=result.error&&result.error.code==="ETIMEDOUT"
  const ok=!result.error&&result.status===0
  console.log((ok?"PASS ":"FAIL ")+name+" ("+seconds+"s): "+(timedOut?"timed out":lastLine))
  if(!ok){
    failures.push(name)
    const failedLines=output.split("\n").filter(line=>/^\s*(FAIL|not ok|Error|AssertionError)\b|\bFAIL\b/.test(line)).slice(0,40)
    for(const line of failedLines)console.log("    "+line)
    if(result.error&&!timedOut)console.log("    "+String(result.error.message||result.error))
  }
}
console.log("")
console.log(runners.length+" runners, "+(runners.length-failures.length)+" passed, "+failures.length+" failed ("+((Date.now()-startedAll)/1000).toFixed(1)+"s)")
if(failures.length)console.log("failed: "+failures.join(", "))
process.exit(failures.length?1:0)
