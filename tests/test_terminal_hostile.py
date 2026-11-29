import os,subprocess,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services import terminal_service as svc
from Cores.Bridge import mini_terminal_api as bridge
SIZE=int(os.environ.get("LOYA_HOSTILE_BYTES",str(512*1024)))
LONG=max(SIZE,2*1024*1024)
LONG_PLAIN=(" ","\x1b[99999999B","&set __LOYA_JOB__a=1&"," ;printf '")
KILL_SECONDS=int(os.environ.get("LOYA_HOSTILE_KILL_SECONDS","240"))
E="\x1b"
UNITS=["&set __LOYA_JOB__a=1&","set __LOYA_JOB__a=1","&set __LOYA_JOB__","&"," ","\t","\n","\r","\r\n"," \n",E+"P",E+"]",E+"[",E+"[1",E+"_",E+"Pa"+E+"]b","1",E,E+"[A",E+"[A\r","\r"+E+"[A",E+"[0m",E+"[B",E+"[99999999B",E+"[999C",E+"[2J","\f","s\r\n"+E+"[1;1He","&\r\n"+E+"[1;1H&","__LOYA_JOB__","__LOYA_JOB__a","__LOYA_JOB__a|0|","__LOYA_JOB__a|","__LOYA_JOB__a|-1","__LOYA_JOB__a|0|x__END_","__END__","__LOYA_JOB__a__DONE_","\n__LOYA_JOB__a__DONE__",E+"[m__LOYA_JOB__a__DONE_"," ;printf '__LOYA_JOB__"," ;printf '"," ;$LoyaOk=$?;Write-Output \"__LOYA_JOB__",";$LoyaOk=$?;","a.","a-","a@","a:","10.0.0.1 ","https://a:","a/b:","-----BEGIN PRIVATE KEY-----","-----BEGIN ","-","- -","password","password ","password=","password : "," -p"," -u a:"," -u a"," -U a%"," --password "," -hashes ","Authorization: Bearer ","AWS_SECRET_ACCESS_KEY ",": ",": $1$","$1$aaaaaaaaaa","a b:","a","a1_-.","%","你","á","a\b"," \r","\n ","#","# ","'","\\","(","$(",";\n","admin:500:aad3b435b51404eeaad3b435b51404ee:8846f7eaee8fb117ad06bdd830b7586c:::\n","d41d8cd98f00b204e9800998ecf8427e ","eyJ","::",":0:","a line of plain output\r\n"]
for kind in ("code","loop","zero-level","clear-level"):
    text=svc.cmd_marker_text(kind).replace("{K}","__LOYA_JOB__a")
    UNITS+=[text,text[:-1],"\n&&"+text[:-3]]
def plain(text):svc.plain_terminal_text(text,80)
def scrollback(text):svc.clean_scrollback(text,svc.SAVED_SCROLLBACK_MAX)
def redact(text):svc.redact_secrets(text)
def detect(text):svc.detect_credentials(text,text[:svc.DETECT_COMMAND_MAX])
def since(text):
    class Holder:
        pass
    import threading
    holder=Holder()
    holder._buf_lock=threading.Lock();holder._tail=bytearray(text.encode("utf-8")[-svc._SESSION_TAIL_BYTES:]);holder._total_bytes=len(holder._tail)+10
    svc.TerminalSession.read_since(holder,0)
def prompt(text):
    svc._prompt_line(text)
    svc._PROMPT_RX["cmd"].match("C:\\"+text[:svc._SETTLE_TAIL_CHARS])
    svc._PROMPT_RX["powershell"].match("PS "+text[:svc._SETTLE_TAIL_CHARS])
    for command in (text[:svc._CMD_TEXT_MAX],"for %i in ("+text[:8000],"if "+text[:8000],"if a"+text[:8000]):
        svc._cmd_cannot_wait(command,"C:\\")
        for pattern in svc._ASKS_RX.values():pattern.search(command)
def allow_posix(text):
    for command in (text[:65536],text[:65536]+"x","x"+text[:65536]):
        for line in (command+" ;"+bridge._epilogues("ja")[1]+"\n","x ;"+bridge._epilogues("ja")[1]+"\n"):bridge.line_matches_command(command,line,"ja","bash")
        for core in (""," ","ls"," ;",";","&"):
            for tail in (" ;"," "):bridge.line_matches_command(command,core+tail+bridge._epilogues("ja")[1]+"\n","ja","bash")
        bridge.line_matches_command(command,"\n","ja","bash")
        bridge.line_matches_command(command,command[len(command)//2:]+"\n","ja","bash")
def allow_cmd(text):
    command=text[:65536]
    bridge.line_matches_command(command,command+"&"+svc.cmd_marker_text("code").replace("{K}","__LOYA_JOB__ja")+"\r\n","ja","cmd")
STEPS={"plain":plain,"scrollback":scrollback,"redact":redact,"detect":detect,"since":since,"prompt":prompt,"allow_posix":allow_posix,"allow_cmd":allow_cmd}
def run(name,numbers):
    for number in numbers:
        unit=UNITS[number]
        print("start",ascii(unit),flush=True)
        size=SIZE if name!="plain" else LONG if unit in LONG_PLAIN else SIZE//8
        text=unit*max(1,size//len(unit))
        STEPS[name](text)
        STEPS[name](text+"\nafter>")
    print("finished",flush=True)
class HostileOutputTests(unittest.TestCase):
    def check(self,name):
        half=len(UNITS)//2
        children=[subprocess.Popen([sys.executable,os.path.abspath(__file__),"--run",name,",".join(map(str,part))],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",cwd=ROOT) for part in (range(half),range(half,len(UNITS)))]
        for child in children:
            try:output,_=child.communicate(timeout=KILL_SECONDS)
            except subprocess.TimeoutExpired:
                child.kill()
                output,_=child.communicate()
            self.assertIn("finished",output.splitlines(),name+" did not get through: "+output[-400:])
    def test_plain_terminal_text(self):self.check("plain")
    def test_clean_scrollback(self):self.check("scrollback")
    def test_redact_secrets(self):self.check("redact")
    def test_detect_credentials(self):self.check("detect")
    def test_read_since(self):self.check("since")
    def test_prompt_line(self):self.check("prompt")
    def test_the_allow_rule_for_posix_lines(self):self.check("allow_posix")
    def test_the_allow_rule_for_cmd_lines(self):self.check("allow_cmd")
if __name__=="__main__":
    if sys.argv[1:2]==["--run"]:run(sys.argv[2],[int(n) for n in sys.argv[3].split(",")])
    else:unittest.main()
