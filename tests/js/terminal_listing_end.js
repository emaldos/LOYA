const fs=require("fs")
const path=require("path")
const vm=require("vm")
const ROOT=path.resolve(__dirname,"..","..")
const SOURCE=fs.readFileSync(path.join(ROOT,"UI","js","components","terminal.js"),"utf8")
let passed=0,failed=0
function check(name,ok,detail){if(ok)passed++;else{failed++;console.log("FAIL: "+name+(detail===undefined?"":" - "+JSON.stringify(detail)))}}
function load(){
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Promise,document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall:()=>Promise.resolve(null),showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(SOURCE+"\n;this.state=termState",context)
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termRenderActiveOutput","termSaveWorkspaceSoon","termWakePolling","termRefreshJobs","termUpdateStatusBar","termSuggestHide","termActivateTab","termFocusInput"])context[name]=()=>{}
context.state.platform="win32"
return context
}
const REPORT="Nmap scan report for 10.0.0.5\r\nPORT   STATE SERVICE VERSION\r\n22/tcp open  ssh     OpenSSH 9.6\r\n80/tcp open  http    nginx\r\n"
const SHELLS={
powershell:{prompt:"PS C:\\work> ",cwd:"C:\\work",lead:"",echo:(id)=>' ;$LoyaOk=$?;Write-Output "__LOYA_JOB__'+id+'|$(if($LoyaOk){0}elseif($LASTEXITCODE){$LASTEXITCODE}else{1})|$($PWD.Path)__END__"'},
cmd:{prompt:"C:\\work>",cwd:"C:\\work",lead:"\r\n",echo:()=>""}
}
function run(shell,chunksOf,before){
const context=load()
const spec=SHELLS[shell]
const tab={sessionId:"s1",shellId:shell,label:"t",buffer:"",dead:false,history:[],historyIdx:null,listings:[],pendingCapture:null,elevated:false,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedVersion:-1,renderedLen:0,ansiClasses:[],profileId:"",prior:null,staged:"",cols:120,rows:30}
context.state.tabs=[tab]
context.state.activeId="s1"
context.termAppend("s1",(before||"")+spec.prompt)
context.termSubmitCommand("nmap -sV 10.0.0.5")
const id=tab.activeJob.jobId
const marker="__LOYA_JOB__"+id+"|0|"+spec.cwd+"__END__\r\n"
chunksOf("nmap -sV 10.0.0.5"+spec.echo(id)+"\r\n",REPORT,marker,spec.lead+spec.prompt).forEach((chunk)=>context.termAppend("s1",chunk))
const listing=tab.listings[0]
return {tab,listing,after:listing?tab.buffer.slice(listing.endIdx):null,spec,context,id}
}
for(const shell of Object.keys(SHELLS)){
const cases={"everything in one poll":(echo,report,marker,prompt)=>[echo+report+marker+prompt],"the marker and the prompt in one poll":(echo,report,marker,prompt)=>[echo,report,marker+prompt],"the prompt in a later poll":(echo,report,marker,prompt)=>[echo+report+marker,prompt],"a whole line after the prompt":(echo,report,marker,prompt)=>[echo+report+marker+prompt+"\r\n"+prompt]}
for(const [name,chunks] of Object.entries(cases)){
const result=run(shell,chunks)
check(shell+": "+name+" gives the table",result.listing&&result.listing.rows.length===2,result.listing)
if(!result.listing)continue
check(shell+": "+name+" leaves the prompt outside the table",result.after.includes(result.spec.prompt.trimEnd())&&!result.listing.rawText.slice(20).includes(result.spec.prompt.trimEnd()),[result.listing.rawText,result.after])
check(shell+": "+name+" keeps the whole report in the table",result.listing.rawText.includes("80/tcp open  http    nginx")&&!result.after.includes("80/tcp"),result.after)
}
const redrawn=run(shell,(echo,report,marker,prompt)=>[echo+"\x1b[32mscanning\x1b[0m\r\n"+report+marker+prompt])
check(shell+": colours before the report do not move the end",redrawn.listing&&!redrawn.after.includes("80/tcp")&&redrawn.after.includes(redrawn.spec.prompt.trimEnd()),redrawn.after)
const earlier=run(shell,(echo,report,marker,prompt)=>[echo+report+marker+prompt],"older output\r\n".repeat(50))
check(shell+": output above the command is not in the table",earlier.listing&&!earlier.listing.rawText.includes("older")&&earlier.after.includes(earlier.spec.prompt.trimEnd()))
check(shell+": the job closes",earlier.tab.activeJob===null&&earlier.tab.lastExitCode===0)
}
console.log("terminal_listing_end: "+passed+" passed, "+failed+" failed")
process.exit(failed?1:0)
