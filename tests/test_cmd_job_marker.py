import json,os,random,re,shutil,subprocess,sys,time,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from Cores.Services import terminal_service as svc
from Cores.Bridge import mini_terminal_api as bridge
NODE=shutil.which("node")
TERMINAL_JS=os.path.join(ROOT,"UI","js","components","terminal.js")
NODE_PROGRAM=r'''
const fs=require("fs"),vm=require("vm")
const request=JSON.parse(fs.readFileSync(0,"utf8"))
const calls=[]
const context={console,setTimeout:()=>0,clearTimeout(){},setInterval(){},clearInterval(){},Promise,document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},body:{appendChild(){}}},window:{},navigator:{},requestAnimationFrame:()=>0,bridgeCall:(name,args)=>{calls.push([name,args||[]]);return Promise.resolve(null)},showToast(){},showStatusIsland(){},appConfirm:()=>Promise.resolve(false)}
vm.createContext(context)
vm.runInContext(fs.readFileSync(process.argv[1],"utf8")+"\n;this.T=termState",context)
for(const name of ["termRenderTabs","termRenderSession","termRenderPane","termUpdateStatusBar","termRefreshJobs"])context[name]=()=>{}
context.T.platform="windows"
const newTab=(shell)=>({sessionId:"s",shellId:shell||"cmd",label:"t",buffer:"",dead:false,history:[],listings:[],pendingCapture:null,visible:"",pendingRaw:"",activeJob:null,jobHistory:[],lastExitCode:null,cwd:"",renderVersion:0,renderedLen:0,ansiClasses:[],cols:120,rows:30})
const out=[]
for(const item of request){
if(item.posix){out.push(item.posix.map((text)=>context.termPosixJobLine(text,item.epilogue).line));continue}
if(item.kinds){out.push(vm.runInContext("TERM_CMD_KINDS.map((kind)=>[kind,termCmdMarkerText(kind)])",context));continue}
if(item.payload!==undefined){
const tab=newTab(item.shell)
if(item.pending)tab.pendingRaw=item.pending
if(item.open)tab.cmdOpen=item.open
out.push(item.payload.map((text,index)=>context.termJobPayload(tab,text,item.key+index)+context.termSubmitNewline(tab.shellId)))
continue
}
const tab=newTab()
context.T.tabs=[tab]
calls.length=0
tab.activeJob=item.key?{jobId:item.key,command:item.command||"",startIdx:0,startedAt:1,exitCode:null,endedAt:null,endIdx:null}:null
for(const chunk of item.chunks)context.termAppend("s",chunk)
out.push({visible:tab.buffer,running:!!tab.activeJob,finished:calls.filter((call)=>call[0]==="terminal.job_finish").map((call)=>call[1].slice(0,3)),html:context.termAnsiToHtml(tab.buffer)})
}
process.stdout.write(JSON.stringify(out))
'''
def ask_node(request,source=TERMINAL_JS):
    result=subprocess.run([NODE,"-e",NODE_PROGRAM,source],input=json.dumps(request),capture_output=True,text=True,encoding="utf-8",timeout=120)
    if result.returncode:raise AssertionError(result.stderr[-2000:])
    return json.loads(result.stdout)
def payloads(commands,key="jp",**options):
    return ask_node([dict({"payload":commands,"key":key},**options)])[0]
def separate_payloads(commands,**options):
    return [lines[0] for lines in ask_node([dict({"payload":[command],"key":"jp%dx"%number},**options) for number,command in enumerate(commands)])]
@unittest.skipUnless(NODE,"node is needed to build the lines the page sends")
class PlanTests(unittest.TestCase):
    def test_the_command_reaches_cmd_byte_for_byte_and_only_a_fixed_marker_follows(self):
        commands=["dir","echo a^&b","echo \"a & b\"","set X=1","echo 100% %PATH%","echo hi!","dir &","a && b || c","rem note",":label","if exist x echo y","for %i in (1 2) do echo %i","(echo a","echo \"open","echo a^","dir |","dir &&","type <","echo a\necho b","  dir  ","dir\n","foo > out.txt","%X%","","  "]
        for command,line in zip(commands,separate_payloads(commands)):
            self.assertTrue(line.startswith(command),command)
            rest=line[len(command):-2]
            allowed=[""]
            key=re.search(r"__LOYA_JOB__([0-9a-z]+)=",rest)
            if key:allowed=[full[len(command):] for full in svc.cmd_job_lines(command,key.group(1))]
            self.assertIn(rest,allowed,command)
            self.assertTrue(line.endswith("\r\n"))
    def test_lines_that_would_swallow_or_break_the_marker_get_none(self):
        commands=["echo \"open","echo a^","echo a^\n","(echo a","for %i in (1 2) do (","dir |","dir &&","dir ||","dir >","type <","& dir","dir & & dir","foo & rem note","if exist x ping.exe x > out.txt","for %h in (a b) do ssh %h","if exist x python","for /f %i in ('dir') do echo %i","if exist x set /p Y=","%X% a","foo || bar &","rd zz &","dir\n","for %i in (1 2) do echo a\necho b","if 1==2 echo a\necho b","rem a\necho b"]
        for command,line in zip(commands,separate_payloads(commands)):self.assertEqual(command+"\r\n",line,command)
    def test_a_line_typed_into_an_open_block_gets_none_until_the_block_closes(self):
        first,second,third=payloads(["(echo a","echo b","echo c)"],pending="")
        self.assertEqual(("(echo a\r\n","echo b\r\n"),(first,second))
        self.assertIn("__LOYA_JOB__jp2",third)
        self.assertEqual(["echo b\r\n"],payloads(["echo b"],pending="C:\\>(echo a\nMore? "))
        self.assertIn("__LOYA_JOB__",payloads(["echo b"],open="(echo a",pending="C:\\>")[0])
    def test_a_marker_on_its_own_line_is_never_sent_after_something_that_can_read_input(self):
        commands=["set /p X=ask: ","more","python","ssh host","pause","echo a | more","for %i in (1) do more","if 1==1 set /p X=","if 1==1 dir /p","foo","del x","copy con y"]
        for command,line in zip(commands,separate_payloads(commands)):
            self.assertNotIn("\n",line[:-2],command)
    def test_the_echo_is_hidden_and_text_that_only_looks_like_it_stays(self):
        line=separate_payloads(["echo hi"])[0]
        marker=line[len("echo hi"):-2]
        key="jp0x"
        similar=["&call echo __LOYA_JOB__jx^|%^ERRORLEVEL%","set __LOYA_JOB__jx=1&call set something else","__LOYA_JOB__jx__DONE","&&set __LOYA_JOB__jx=2","__LOYA_JOB__jx|abc|C:\\__END__",marker[:-3],"set j=1&call set j=2","__LOYA_JOB__"]
        shown=ask_node([{"chunks":["C:\\>"+line+"hi\r\n"],"key":key}]+[{"chunks":["C:\\>type log\r\n"+text+"\r\nafter\r\n"],"key":key} for text in similar])
        self.assertEqual("C:\\>echo hi\r\nhi\r\n",shown[0]["visible"])
        for text,result in zip(similar,shown[1:]):
            self.assertIn(text,result["visible"])
            self.assertTrue(result["running"],text)
            self.assertEqual([],result["finished"],text)
    def test_terminal_read_hides_the_same_echo_and_nothing_else(self):
        for kind in svc.CMD_MARKER_KINDS:
            marker=svc.cmd_marker_text(kind).replace("{K}","__LOYA_JOB__jab12")
            joined="&" if kind=="code" else "&&"
            self.assertEqual("C:\\>dir\nout",svc.plain_terminal_text("C:\\>dir"+joined+marker+"\nout"))
            wrapped=marker[:40]+"\r\n\x1b[29;120H"+marker[39:150]+"\r\n\x1b[29;120H"+marker[149:]
            self.assertEqual("C:\\>dir\nout",svc.plain_terminal_text("C:\\>dir"+joined+wrapped+"\nout"))
        self.assertEqual("out\nC:\\>",svc.plain_terminal_text("out\n__LOYA_JOB__j1|0|C:\\__END__\r\n__LOYA_JOB__j1__DONE__\r\nC:\\>").replace("\n\n","\n"))
        for text in ("set __LOYA_JOB__jx=2","&call echo __LOYA_JOB__jx","__LOYA_JOB__jx__DON"):self.assertEqual(text,svc.plain_terminal_text(text))
    def test_a_wrapped_echo_is_hidden_in_the_panel_too(self):
        line=separate_payloads(["echo hi"])[0][:-2]
        wrapped="C:\\>"+line[:100]+"\r\n\x1b[29;120H"+line[99:200]+"\r\n\x1b[29;120H"+line[199:]+"\r\nhi\r\n"
        self.assertEqual("C:\\>echo hi\r\nhi\r\n",ask_node([{"chunks":[wrapped],"key":"jp0x"}])[0]["visible"])
    def test_the_marker_text_of_the_panel_is_the_one_the_mini_window_accepts(self):
        built=ask_node([{"kinds":True}])[0]
        self.assertEqual([[kind,svc.cmd_marker_text(kind)] for kind in svc.CMD_MARKER_KINDS],built)
        for command in ("foo","echo hi","rd x","rd x && echo a","foo > x","a || b","a || echo b","a || rd b","rem x","for %i in (1) do echo %i","foo &","echo hi &"):
            line=separate_payloads([command])[0]
            self.assertIn("__LOYA_JOB__",line,command)
            self.assertTrue(bridge.line_matches_command(command,line,"jp0x0","cmd"),command)
    def test_a_line_that_does_not_fit_is_sent_as_it_is(self):
        for command in ("echo ","foo ","echo a&foo "):
            fits,length=None,0
            for length in range(7200,8300):
                text=command+"A"*(length-len(command))
                if any(svc.cmd_marker_fits(line) for line in svc._cmd_marked_lines(text,"jp0x0")):fits=length
            texts=[command+"A"*(size-len(command)) for size in (7400,fits,fits+1,7900,8189,8190,8191,8300,20000)]
            for text,line in zip(texts,separate_payloads(texts)):
                if len(text)>fits:self.assertEqual(text+"\r\n",line,len(text))
                else:
                    self.assertTrue(line.startswith(text),len(text))
                    self.assertLessEqual(len(line)-2,8190)
                key=re.search(r"__LOYA_JOB__([0-9a-z]+)=",line)
                self.assertTrue(bridge.line_matches_command(text,line,key.group(1) if key else "jp0x0","cmd"),len(text))
        wide="echo "+"\u4f60"*2700
        self.assertEqual(wide+"\r\n",separate_payloads([wide])[0])
        several="echo "+"A"*4000+"\necho "+"B"*4000
        self.assertEqual(several+"\r\n",separate_payloads([several])[0])
    def test_a_marked_line_that_does_not_fit_is_refused_by_the_mini_window(self):
        text="echo "+"A"*8000
        for line in svc._cmd_marked_lines(text,"jone"):self.assertFalse(bridge.line_matches_command(text,line+"\r\n","jone","cmd"))
        self.assertTrue(bridge.line_matches_command(text,text+"\r\n","jone","cmd"))
    def test_the_posix_line_of_the_panel_is_the_one_the_mini_window_expects(self):
        texts=["ls","ls;","ls; # note","# only","a#b","echo $# # x","sleep 5 &","a &&","a && b","a \\;","a\\;","a;;","a&;","a \\","echo 'one","echo 'it''s' # no","echo \"a # b\"","echo `a`","echo `a","echo $(a","echo (a)","echo $'a\\'b' # c","a\nb","a # x\nb","a\nb # x","a\n","a \n ","\n","","  ","a  \t","a |","a >&","a & # b","'a\nb'","a\n# b","a;\n","a\n\n"," ; "," ;","&"]
        built=ask_node([{"posix":texts,"epilogue":" ;EPI"}])[0]
        for text,line in zip(texts,built):self.assertEqual(line,bridge._posix_job_line(text,"EPI"),repr(text))
    def test_generated_posix_lines_are_the_same_on_both_sides(self):
        pieces=["$'","$\"","'","\"","`","\\","\\'","\\\"","\\$","$","$$","$(","${","$((","(",")","}","#"," #","\t#","\n#","\r#","\u00a0#","\u2028#","\u2029#","\ufeff#","\u3000#","\x0b#","\x0c#","\x1c#","\x85#","\u180e#"," ","\n","\r","\r\n","\t","\x0b","\x1c","\x85","\u00a0","\u2028","\ufeff",";",";;","&","&&","|","||",">&","&>","<<EOF","<<'EOF'","<<-\"EOF\"","\nEOF\n","EOF","a","echo","ls -la","P@$$w0rd","^\t$","\u4f60","\U0001f600","-F","=",":","!","%","*","~"]
        generator=random.Random(20260701)
        texts=["".join(generator.choice(pieces) for _ in range(generator.randint(1,9))) for _ in range(20000)]
        texts+=["mysql -p$'P@$$w0rd' -e 'select 1'","grep -P $'^\t$' x","IFS=$'\\n'; echo ok","printf $'a$b\\n'","echo $'it\\'s $5' # note","echo $\"a $(b \"c\") d\"","echo \"$'x'\"","echo `echo $'a'`","cat <<EOF\nbody $x\nEOF","cat <<'EOF' # note\nbody 'x\nEOF","echo \"$(echo \"a 'b' $(echo 'c')\")\"","echo a\u00a0# not a note","echo a\r","echo 'open\r"]
        built=ask_node([{"posix":texts,"epilogue":" ;EPI"}])[0]
        self.assertEqual([],[(text,line,bridge._posix_job_line(text,"EPI")) for text,line in zip(texts,built) if line!=bridge._posix_job_line(text,"EPI")][:5])
        sent=ask_node([{"payload":texts,"key":"jg","shell":"bash"}])[0]
        self.assertEqual([],[(text,line) for number,(text,line) in enumerate(zip(texts,sent)) if not bridge.line_matches_command(text,line,"jg%d"%number,"bash")][:5])
    def test_generated_continuation_lines_are_accepted_and_nothing_else(self):
        generator=random.Random(7)
        parts=["echo 'a","b'","echo \"x","y\" # z","$'q","r\\'","s'","ls","# n","(a","b)","\\","c;","d &"]
        pairs=[(generator.choice(parts),generator.choice(parts)) for _ in range(400)]
        wholes=[first+"\n"+second for first,second in pairs]
        built=ask_node([{"payload":wholes,"key":"jc","shell":"bash"}])[0]
        for number,((first,second),whole,line) in enumerate(zip(pairs,wholes,built)):
            piece=line[len(whole)-len(second):]
            key="jc%d"%number
            self.assertTrue(bridge.line_matches_command(whole,piece,key,"bash"),(whole,piece))
            self.assertFalse(bridge.line_matches_command(whole,"rm x\n"+piece,key,"bash"),(whole,piece))
    def test_powershell_and_posix_payloads_are_byte_for_byte_those_of_5adb0f4(self):
        with open(os.path.join(ROOT,"tests","fixtures","terminal_payloads_5adb0f4.json"),encoding="utf-8") as handle:pinned=json.load(handle)
        for shell,entries in pinned.items():
            for text,expected in entries:
                self.assertEqual(expected,ask_node([{"payload":[text],"key":"jpin","shell":shell}])[0][0],(shell,text))
class AllowRuleTests(unittest.TestCase):
    key="jone"
    def line(self,command,kind="code"):return command+("&" if kind=="code" else "&&")+svc.cmd_marker_text(kind).replace("{K}","__LOYA_JOB__"+self.key)+"\r\n"
    def test_the_lines_of_the_panel_are_accepted(self):
        for kind in svc.CMD_MARKER_KINDS:self.assertTrue(bridge.line_matches_command("echo a & b",self.line("echo a & b",kind),self.key,"cmd"))
        self.assertTrue(bridge.line_matches_command("echo \"a","echo \"a\r\n",self.key,"cmd"))
    def test_no_part_of_the_command_and_no_addition_is_accepted(self):
        hidden="echo safe\r\nformat c:"
        other=svc.cmd_marker_text("code").replace("{K}","__LOYA_JOB__jtwo")
        for command,line in (("echo del x","del x\r\n"),("echo safe & del x","del x\r\n"),("echo hi",self.line("echo hi & del x")),("echo hi",self.line("echo hi")+"del x\r\n"),("echo hi","echo hi\r\ndel x\r\n"),("echo hi","echo hi&"+other+"\r\n"),("echo hi",self.line("echo hi").replace("exit %","del x&exit %")),(hidden,"format c:\r\n"),(hidden,"echo safe\r\n"),("echo "+other,other+"\r\n"),("echo hi","echo hi\n"),("echo hi","echo hi"),("echo hi",self.line("echo hi")[:-2]+"\r\n\r\n"),("echo hi\r\n","echo hi\r\n")):
            self.assertFalse(bridge.line_matches_command(command,line,self.key,"cmd"),(command,line))
    def test_other_shells_do_not_accept_a_part_of_the_command_either(self):
        powershell,posix=bridge._epilogues(self.key)
        for shell,command,line in (("powershell","echo del x","del x"+powershell+"\r\n"),("powershell","echo hi","echo hi; del x"+powershell+"\r\n"),("bash","echo rm -rf x","rm -rf x"+" ;"+posix+"\n"),("bash","echo rm -rf x","rm -rf x\n"),("bash","echo hi","echo hi; rm x ;"+posix+"\n"),("bash","echo hi\nls -la /","-la / ;"+posix+"\n"),("powershell","echo hi",self.line("echo hi"))):
            self.assertFalse(bridge.line_matches_command(command,line,self.key,shell),(shell,command,line))
@unittest.skipUnless(os.name=="nt" and NODE,"real cmd.exe sessions (Windows) with the lines node builds")
class RealCmdCase(unittest.TestCase):
    conpty=False
    @classmethod
    def setUpClass(cls):
        if cls.conpty and not svc.conpty_supported():raise unittest.SkipTest("ConPTY is not available")
    def setUp(self):
        self.iso=IsolatedData()
        self.iso.start()
        self.work=os.path.join(self.iso.dir,"R&D ^100% (x) !a!")
        os.makedirs(self.work)
        for name,text in (("code3.bat","@echo batch\r\n@exit /b 3\r\n"),("plain.bat","@echo plain\r\n"),("last5.cmd","@cmd /c exit 5\r\n"),("count.bat","@echo ran>>count.txt\r\n")):
            with open(os.path.join(self.work,name),"w",newline="") as handle:handle.write(text)
        settings=svc.get_settings
        self.patches=[mock.patch.object(svc,"get_settings",lambda:dict(settings(),use_conpty=self.conpty)),mock.patch.object(svc,"list_wsl_distros",return_value=[])]
        for patch in self.patches:patch.start()
        self.session=svc.create_session("cmd",None,120,30,cwd=self.work)
        self.assertEqual("conpty" if self.conpty else "pipe",svc.session_backend_of(self.session))
        self.number=0
        self.read_until(lambda text:">" in text)
    def tearDown(self):
        svc.close_session(self.session)
        for patch in self.patches:patch.stop()
        for _ in range(100):
            if not os.path.isdir(self.iso.dir):break
            shutil.rmtree(self.iso.dir,ignore_errors=True)
            time.sleep(0.05)
        self.iso.stop()
    def read_until(self,condition,tries=600):
        text=""
        for _ in range(tries):
            text+=svc.read_output(self.session)
            if condition(text):return text
            time.sleep(0.02)
        return text
    def send(self,command,wait=None,answer=None):
        self.number+=1
        key="jr%d"%self.number
        line=ask_node([{"payload":[command],"key":key}])[0][0]
        key+="0"
        svc.write_input(self.session,line)
        self.marked="__LOYA_JOB__" in line
        if answer is not None:
            before=self.read_until(lambda text:"ask:" in text[text.rfind("__LOYA_JOB__"):])
            svc.write_input(self.session,answer)
        else:before=""
        text=before+self.read_until(wait or (lambda seen:self.done(seen,key)))
        result=ask_node([{"chunks":[text],"key":key,"command":command}])[0]
        self.text=text
        self.plain=re.sub(r"\x1b(?:\][^\x07]*\x07|\[[0-9;?]*[A-Za-z])","",result["visible"])
        found=[entry for entry in result["finished"] if entry[0]==key]
        self.cwd=found[0][2] if found else ""
        self.finished=len(found)
        return found[0][1] if found else None
    def done(self,seen,key):
        if not self.marked:return self.prompted(seen)
        text=re.sub(r"\x1b\][^\x07]*\x07","",seen)
        found=re.search(r"(?:\n|\x1b\[[0-9;?]*[A-Za-z])"+"__LOYA_JOB__"+key+"__DONE__",text)
        return bool(found) and self.prompted(text[found.end():])
    def prompted(self,seen):
        plain=re.sub(r"\x1b(?:\][^\x07]*\x07|\[[0-9;?]*[A-Za-z])","",seen).rstrip()
        return plain.endswith(("\\>","!>","More?")) or bool(re.search(r"[A-Za-z]:\\[^\r\n>]*>$",plain))
    def check(self,command,code,**options):
        got=self.send(command,**options)
        self.assertEqual(code,got,(command,self.text[-900:]))
        return self.plain
class CmdLimitTests(RealCmdCase):
    def longest_marked(self,command,kind):
        marker=svc.cmd_marker_text(kind).replace("{K}","__LOYA_JOB__jr100")
        return max(size for size in range(7200,8190) if svc.cmd_marker_fits("A"*size+("&" if kind=="code" else "&&")+marker))
    def run_once(self,size,command):
        name="ran%d.txt"%size
        text=command%name
        text+="A"*(size-len(text))
        path=os.path.join(self.work,name)
        if os.path.isfile(path):os.remove(path)
        code=self.send(text)
        ran=0
        if os.path.isfile(path):
            with open(path,encoding="utf-8") as handle:ran=len(handle.read().split())
        return code,ran
    def test_around_the_limits_a_command_runs_once_or_not_at_all_and_the_next_one_works(self):
        for command,kind in (("echo ran>>%s&echo ","zero-level"),("cmd /c \"echo ran>>%s\"&cmd /c rem ","code")):
            fits=self.longest_marked(command,kind)
            marked=set()
            for size,expected in ((fits-12,1),(fits,1),(fits+1,1),(fits+12,1),(7900,1),(8100,1),(8189,1),(8190,1)):
                with self.subTest(size=size,command=command):
                    code,ran=self.run_once(size,command)
                    self.assertEqual(expected,ran,self.text[-400:])
                    self.assertEqual(0 if self.marked else None,code)
                    marked.add((size,self.marked))
                    self.assertNotIn("not recognized",self.text)
                    self.assertNotIn("COMSPEC",self.plain)
                    self.assertIn("[alive]",self.check("echo [alive]",0))
            self.assertIn((fits-12,True),marked)
            self.assertIn((fits+12,False),marked)
    def test_a_line_over_the_limit_runs_no_piece_of_a_marker(self):
        for size in (8191,8300):
            code,ran=self.run_once(size,"echo ran>>%s&echo ")
            self.assertLessEqual(ran,1)
            self.assertIsNone(code)
            self.assertNotIn("__LOYA_JOB__",self.text)
            svc.write_input(self.session,"\r\n")
            self.read_until(self.prompted)
            self.assertIn("[alive]",self.check("echo [alive]",0))
    def test_a_line_that_grows_too_long_when_its_variables_are_filled_runs_nothing(self):
        self.check("set LONGTEXT="+"B"*4000,0)
        code=self.send("echo ran>>grown.txt&echo %LONGTEXT% %LONGTEXT%",wait=lambda text:"too long" in text and self.prompted(text) or "__DONE__" in text.split("\n",1)[-1] and self.prompted(text))
        self.assertIsNone(code)
        self.assertFalse(os.path.exists(os.path.join(self.work,"grown.txt")))
        svc.write_input(self.session,"\r\n")
        self.read_until(self.prompted)
        self.assertIn("[alive]",self.check("echo [alive]",0))
    def test_letters_of_more_than_one_byte(self):
        text="echo ran>>wide.txt&echo "+"\u00e9"*2600
        self.send(text)
        with open(os.path.join(self.work,"wide.txt"),encoding="utf-8") as handle:self.assertEqual(["ran"],handle.read().split())
        self.assertIn("[alive]",self.check("echo [alive]",0))
class CmdLimitConptyTests(CmdLimitTests):
    conpty=True
class SettleTests(RealCmdCase):
    def settled(self,command,key="jsettle",tries=400,before=None):
        svc.start_job(key,self.session,command)
        svc.write_input(self.session,command+"\r\n")
        if before:before()
        for _ in range(tries):
            job=svc.settle_job(self.session,key)
            if job:return job
            time.sleep(0.02)
        return None
    def test_a_command_without_a_marker_ends_without_an_exit_code(self):
        for number,command in enumerate(("echo \"open","for %i in (1 2) do cmd /c echo ran%i","cmd /c exit 3 > out.txt","dir |","if exist child.py cmd /c exit 1","cd . & echo \"open")):
            job=self.settled(command,"js%d"%number)
            self.assertIsNotNone(job,command)
            self.assertEqual(("orphaned",None),(job["state"],job["exit_code"]),command)
    def test_a_program_that_still_runs_is_never_settled(self):
        marker=os.path.join(self.work,"child.txt")
        command="cmd /c \"echo started>child.txt& ping -n 60 127.0.0.1 >nul\" > out.txt"
        self.assertIsNone(self.settled(command,"jrun",tries=150))
        self.assertTrue(os.path.isfile(marker))
        self.assertEqual("running",svc.get_job("jrun")["state"])
        self.assertIn("job:jrun",[task["id"] for task in svc.running_tasks()])
        svc.end_session(self.session)
    def test_a_program_that_prints_a_prompt_and_still_runs_is_never_settled(self):
        with open(os.path.join(self.work,"fake.py"),"w",encoding="utf-8") as handle:handle.write("import sys,time\nsys.stdout.write('\\nC:\\\\fake>')\nsys.stdout.flush()\ntime.sleep(60)\n")
        command='"'+sys.executable+'" fake.py'
        self.assertIsNone(self.settled(command,"jfake",tries=150))
        self.assertEqual("C:\\fake>",svc._prompt_line(svc._sessions[self.session].peek()))
        self.assertEqual("running",svc.get_job("jfake")["state"])
        svc.end_session(self.session)
    def test_a_question_of_cmd_is_never_settled(self):
        self.assertIsNone(self.settled("set /p X=C:\\fake^>","jask",tries=120))
        svc.write_input(self.session,"answer\r\n")
        self.assertIsNotNone(self.settled("rem after","jafter"))
    def test_a_batch_file_that_shows_a_prompt_of_its_own_is_never_settled(self):
        with open(os.path.join(self.work,"repl.bat"),"w",newline="") as handle:handle.write("@echo.\r\n@set /p X=C:\\fake^>\r\n")
        for number,command in enumerate((".\\repl.bat","call .\\repl","for %i in (1) do .\\repl.bat","echo a & .\\repl > out.txt","cd . & repl.bat > out.txt","\".\\repl.bat\"","if exist repl.bat .\\repl","(echo a & .\\repl)")):
            self.assertIsNone(self.settled(command,"jb%d"%number,tries=90),command)
            svc.write_input(self.session,"answer\r\n")
            self.read_until(self.prompted)
    def test_an_open_block_is_never_settled(self):
        self.assertIsNone(self.settled("(echo a","jopen",tries=120))
    def test_a_marker_that_nobody_read_gives_the_real_code(self):
        line=ask_node([{"payload":["cmd /c exit 7"],"key":"jun"}])[0][0]
        svc.start_job("jun0",self.session,"cmd /c exit 7")
        svc.write_input(self.session,line)
        self.read_until(lambda text:"__DONE__\r" in text)
        job=svc.settle_job(self.session,"jun0")
        self.assertEqual(("failed",7),(job["state"],job["exit_code"]))
    def test_a_settled_job_no_longer_shows_as_a_running_task(self):
        self.assertIsNotNone(self.settled("echo \"open","jcard"))
        self.assertEqual([],[task for task in svc.running_tasks() if task["id"]=="job:jcard"])
    def test_an_unsettled_job_is_settled_when_the_card_asks(self):
        svc.start_job("jlate",self.session,"echo \"open")
        svc.write_input(self.session,"echo \"open\r\n")
        for _ in range(400):
            if not [task for task in svc.running_tasks() if task["id"]=="job:jlate"]:break
            time.sleep(0.02)
        self.assertEqual(("orphaned",None),(svc.get_job("jlate")["state"],svc.get_job("jlate")["exit_code"]))
    def test_the_words_that_run_are_found(self):
        for command,words in (("echo hi",["echo"]),("@echo hi & foo.exe x|find y",["echo","foo.exe","find"]),("for %i in (1 2) do (ping %i & foo)",["ping","foo"]),("if exist \"a b\" (foo) else bar",["foo","bar"]),("if a==b \"c:\\x y\\z.bat\" q",["c:\\x y\\z.bat"]),("echo a^&b",["echo"]),("echo \"a & b\"",["echo"]),("foo > x & bar",["foo","bar"]),("a\nb",["a","b"])):
            self.assertEqual(words,svc._cmd_words(command),command)
    def test_sessions_that_cannot_be_asked_are_left_alone(self):
        svc.start_job("jgone","no-such-session","x")
        self.assertIsNone(svc.settle_job("no-such-session","jgone"))
        sess=svc._sessions[self.session]
        svc._note_job_folder(self.session)
        with mock.patch.object(sess,"_last_output",0):self.assertTrue(svc._shell_at_prompt(sess,"echo hi"))
        for name,value in (("_last_output",time.monotonic()+100),("_input_total",sess._total_bytes)):
            with mock.patch.object(sess,"_last_output",0),mock.patch.object(sess,name,value):self.assertFalse(svc._shell_at_prompt(sess,"echo hi"),name)
        for name,value in (("elevated",True),("raw",True),("task","pwsh_install"),("shell_id","wsl:kali-linux")):
            with mock.patch.object(sess,name,value,create=True),mock.patch.object(sess,"_last_output",0):self.assertFalse(svc._shell_at_prompt(sess,"echo hi"),name)
class SettleConptyTests(SettleTests):
    conpty=True
@unittest.skipUnless(os.name=="nt" and NODE,"Windows PowerShell")
class SettlePowershellTests(unittest.TestCase):
    conpty=False
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        settings=svc.get_settings
        self.patches=[mock.patch.object(svc,"get_settings",lambda:dict(settings(),use_conpty=self.conpty)),mock.patch.object(svc,"list_wsl_distros",return_value=[])]
        for patch in self.patches:patch.start()
        self.session=svc.create_session("powershell",None,120,30,cwd=self.iso.dir)
        self.wait_for(lambda text:re.search(r"PS [^\r\n]*> ?$",re.sub(r"\x1b(?:\][^\x07]*\x07|\[[0-9;?]*[A-Za-z])","",text)))
    def tearDown(self):
        svc.end_session(self.session)
        for patch in self.patches:patch.stop()
        self.iso.stop()
    def wait_for(self,condition):
        text=""
        for _ in range(900):
            text+=svc.read_output(self.session)
            if condition(text):return text
            time.sleep(0.02)
        self.fail("PowerShell did not answer: "+text[-300:])
    def settled(self,key,tries=200):
        for _ in range(tries):
            job=svc.settle_job(self.session,key)
            if job:return job
            time.sleep(0.02)
        return None
    def test_a_script_that_draws_a_prompt_and_works_on_is_never_ended(self):
        script=os.path.join(self.iso.dir,"draw.ps1")
        with open(script,"w",encoding="utf-8") as handle:handle.write("[Console]::Write('PS C:\\Users> ');Start-Sleep 60")
        command="Set-ExecutionPolicy -Scope Process Bypass -Force; & '"+script+"'"
        svc.start_job("jps",self.session,command)
        svc.write_input(self.session,ask_node([{"payload":[command],"key":"jps","shell":"powershell"}])[0][0])
        self.wait_for(lambda text:text.count("PS C:\\Users> ")>=1 and svc._prompt_line(text).startswith("PS C:\\Users>"))
        self.assertIsNone(self.settled("jps"))
        self.assertIn("job:jps",[task["id"] for task in svc.running_tasks()])
    def test_a_job_without_a_marker_is_not_judged_by_the_prompt(self):
        svc.start_job("jps",self.session,"1+1")
        svc.write_input(self.session,"1+1\r\n")
        self.assertIsNone(self.settled("jps"))
        svc.start_job("jnext",self.session,"2+2")
        self.assertEqual("superseded",svc.get_job("jps")["state"])
    def test_a_marker_gives_the_real_code(self):
        svc.start_job("jps0",self.session,"cmd /c exit 4")
        svc.write_input(self.session,ask_node([{"payload":["cmd /c exit 4"],"key":"jps","shell":"powershell"}])[0][0])
        job=self.settled("jps0",900)
        self.assertEqual(("failed",4),(job["state"],job["exit_code"]))
class SettlePowershellConptyTests(SettlePowershellTests):
    conpty=True
class CmdMarkerTests(RealCmdCase):
    last_of_two_lines=6
    def test_exit_codes(self):
        for command,code in (("echo hi",0),("cmd /c exit 7",7),("echo after a failure",0),("no_such_command_here",9009),("cmd /c exit -1073741819",-1073741819),("dir /b nofile",1),("cd nowhere",1),("rd nowhere",1),("cmd /c exit 0",0),("rd nowhere",1),("cmd /c exit 4 & echo b",0),("echo a && cmd /c exit 6",6),("cmd /c exit 4 || echo b",0),("echo a | findstr zzz",1),("echo a | findstr a",0),("(echo a & cmd /c exit 8)",8)):
            self.check(command,code)
            self.assertEqual(1,self.finished,command)
    def test_batch_files(self):
        for command,code in ((".\\code3.bat",3),("call .\\code3.bat",3),(".\\last5.cmd",5),("cmd /c exit 0",0),(".\\plain.bat",0),(".\\code3.bat || echo b",3)):self.check(command,code)
    def test_quotes_carets_percent_and_exclamation_marks(self):
        for command,seen in (("echo \"q & r | s\"","\"q & r | s\""),("echo a^&b^|c^^d","a&b|c^d"),("echo 100% done %PATHEXT:~0,4%","100% done .COM"),("echo a!b!c","a!b!c"),("echo %COMSPEC:~-7%","cmd.exe")):
            self.assertIn(seen,self.check(command,0))
    def test_a_trailing_ampersand(self):
        self.check("cmd /c exit 7 &",7)
        self.check("cmd /c exit 0 &",0)
        self.assertIn("hi",self.check("echo hi &",0))
        self.check("cmd /c exit 7",7)
        self.check("echo hi &",None)
    def test_redirects(self):
        self.check("echo one > out.txt",0)
        self.check("type out.txt",0)
        self.check("cmd /c exit 9 2>nul",9)
        self.check("echo a > ?:\\x",1)
        self.check("cmd /c exit 0 > ?:\\x",None)
        self.check("cmd /c exit 0",0)
        self.check("cmd /c exit 0 > ?:\\x",1)
        self.check("cmd /c exit 3 > out.txt",None)
        self.check("cmd /c exit 3 >nul 2>&1",3)
    def test_the_error_level_of_the_next_command_is_untouched(self):
        for first,expected in (("cmd /c exit 7","7"),("no_such_command_here","9009"),("echo hi","9009"),("rd nowhere","9009"),(".\\code3.bat","3"),("set X=1","3"),("cmd /c exit 0","0"),("rem note","0"),("cmd /c exit 5 &","5"),("for %i in (1) do echo %i","5"),("cmd /c exit 2 > out.txt","2")):
            self.send(first)
            self.assertIn("[EL="+expected+"]",self.check("echo [EL=%ERRORLEVEL%]",0),first)
    def test_nothing_runs_twice_and_no_variable_is_left_behind(self):
        for command in (".\\count.bat","call .\\count.bat",".\\count.bat > out.txt",".\\count.bat &"):self.send(command)
        with open(os.path.join(self.work,"count.txt"),encoding="utf-8") as handle:self.assertEqual(4,len(handle.read().split()))
        self.assertNotIn("__LOYA_JOB__j",self.check("set | findstr LOYA_JOB",1).split("findstr LOYA_JOB",1)[1])
    def test_values_are_set_without_an_added_space(self):
        self.check("set LOYATEST=1",0)
        self.assertIn("[1]",self.check("echo [%LOYATEST%]",0))
    def test_the_folder_is_the_one_after_the_command(self):
        self.check("echo hi",0)
        self.assertEqual(os.path.realpath(self.work).lower(),os.path.realpath(self.cwd).lower())
        self.check("cd ..",0)
        self.assertEqual(os.path.realpath(self.iso.dir).lower(),os.path.realpath(self.cwd).lower())
        self.check("cd /d %SystemDrive%\\",0)
        self.assertEqual(os.environ["SystemDrive"].lower()+"\\",self.cwd.lower())
    def test_comments_labels_loops_and_conditions(self):
        self.check("cmd /c exit 7",7)
        self.check("rem a comment",0)
        self.check(":label",0)
        self.check("if 1==1 echo yes",None)
        self.check("cmd /c exit 0",0)
        self.assertIn("yes",self.check("if 1==1 echo yes",0))
        self.check("if 1==2 echo no",0)
        self.assertEqual(1,self.finished)
        self.check("for %i in (1 2 3) do echo [L%i]",0)
        self.assertEqual(1,self.finished)
        self.check("for %i in (1 2) do cmd /c echo ran%i",None,wait=lambda text:re.search(r"ran2\s",text.split("echo ran2",1)[-1]) and self.prompted(text))
    def test_several_lines(self):
        plain=self.check("echo first\necho second",0)
        self.assertIn("first",plain)
        self.assertIn("second",plain)
        self.check("cmd /c exit 1\ncmd /c exit 6",self.last_of_two_lines)
        self.check("(echo a\necho b)",0)
        self.check("cmd /c exit 0",0)
        self.check("for %i in (1 2) do (\necho [L%i]\n)",0)
        self.assertEqual(1,self.finished)
    def test_set_p_gets_the_answer_of_the_operator_and_not_the_marker(self):
        self.check("set /p REPLY=ask: ",0,answer="the answer\r\n")
        self.assertIn("[the answer]",self.check("echo [%REPLY%]",0))
    def test_the_marker_is_hidden_in_the_panel(self):
        plain=self.check("echo hi",0)
        self.assertNotIn("__LOYA_JOB__",plain)
        self.assertNotIn("COMSPEC",plain)
        self.assertNotIn("__DONE__",plain)
        read=svc.plain_terminal_text(self.text,120)
        self.assertNotIn("__LOYA_JOB__",read)
        self.assertNotIn("COMSPEC",read)
    def test_lines_without_a_marker_stay_running(self):
        self.check("echo \"open",None)
        self.check("dir |",None)
        self.check("dir &&",None)
    def test_output_cannot_finish_the_job_without_knowing_its_key(self):
        self.check("echo __LOYA_JOB__jforged^|0^|C:\\__END__& cmd /c exit 4",4)
        self.assertEqual(1,self.finished)
class CmdMarkerConptyTests(CmdMarkerTests):
    conpty=True
    last_of_two_lines=1
if __name__=="__main__":unittest.main()
