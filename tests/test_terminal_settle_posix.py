import os,pickle,shutil,signal,sys,time,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import terminal_service as svc
OUTPUT_WAIT_SECONDS=60
NEVER_ENDED_WINDOW_SECONDS=1.6
def wait_for(check,seconds=OUTPUT_WAIT_SECONDS):
    deadline=time.monotonic()+seconds
    while True:
        result=check()
        if result or time.monotonic()>=deadline:return result
        time.sleep(0.02)
class PosixSettleCase(unittest.TestCase):
    shell=""
    @classmethod
    def setUpClass(cls):
        if os.name=="nt" or not cls.shell:raise unittest.SkipTest("a POSIX pty")
        cls.path=shutil.which(cls.shell)
        if not cls.path:raise unittest.SkipTest(cls.shell+" is not installed")
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.environment=mock.patch.dict(os.environ,{"SHELL":self.path,"HOME":self.iso.dir,"ZDOTDIR":self.iso.dir,"PS1":"loya> ","ENV":"","TERM":"xterm-256color"})
        self.environment.start()
        with open(os.path.join(self.iso.dir,".zshrc"),"w") as handle:handle.write("PS1='loya> '\nunsetopt BEEP\n")
        with open(os.path.join(self.iso.dir,".bashrc"),"w") as handle:handle.write("PS1='loya> '\n")
        self.session=svc.create_session("shell",None,100,24,cwd=self.iso.dir)
        self.text=""
        self.prompted()
        self.number=0
    def tearDown(self):
        svc.close_session(self.session)
        self.environment.stop()
        self.iso.stop()
    def prompt_seen(self):
        self.text+=svc.read_output(self.session)
        return self.text.rsplit("\n",1)[-1].find("loya>")>=0 and bool(svc._tty_prompt(svc._sessions[self.session]))
    def prompted(self):
        return wait_for(self.prompt_seen)
    def settled(self,command,expect_end=False):
        self.number+=1
        key="jp%d"%self.number
        svc.start_job(key,self.session,command)
        svc.write_input(self.session,command+"\n")
        self.text=""
        def ended():
            self.text+=svc.read_output(self.session)
            return svc.settle_job(self.session,key)
        return wait_for(ended,OUTPUT_WAIT_SECONDS if expect_end else NEVER_ENDED_WINDOW_SECONDS)
    def interrupt(self):
        svc.interrupt_session(self.session)
        return self.prompted()
class LineEditorTests(PosixSettleCase):
    def test_a_lost_marker_ends_without_an_exit_code_when_the_shell_waits_at_its_prompt(self):
        for command in ("true","ls","echo hi; false","sleep 30 &"):
            job=self.settled(command,expect_end=True)
            self.assertIsNotNone(job,command+repr(self.text[-300:]))
            self.assertEqual(("orphaned",None),(job["state"],job["exit_code"]),command)
    def test_a_marker_that_nobody_read_gives_the_real_code(self):
        line="(exit 5) ;printf '__LOYA_JOB__%s|%s|%s__END__\\n' 'jmark' \"$?\" \"$PWD\"\n"
        svc.start_job("jmark",self.session,"(exit 5)")
        svc.write_input(self.session,line)
        job=wait_for(lambda:svc.settle_job(self.session,"jmark"))
        self.assertIsNotNone(job)
        self.assertEqual(("failed",5),(job["state"],job["exit_code"]))
    def test_a_program_in_the_foreground_is_never_ended(self):
        for command in ("sleep 60","cat","printf 'loya> '; cat","sh -c 'printf \"loya> \"; sleep 60'"):
            self.assertIsNone(self.settled(command),command+repr(self.text[-300:]))
            self.assertTrue(self.interrupt(),command)
    def test_a_program_that_looks_like_the_waiting_shell_is_never_ended(self):
        sess=svc._sessions[self.session]
        state,line=svc._tty_prompt(sess)
        saved=os.path.join(self.iso.dir,"state.bin")
        with open(saved,"wb") as handle:pickle.dump(state,handle)
        with open(os.path.join(self.iso.dir,"look.py"),"w") as handle:handle.write("import os,pickle,sys,termios,time\ntermios.tcsetattr(0,termios.TCSANOW,pickle.load(open('state.bin','rb')))\nopen('pid','w').write(str(os.getpid()))\nsys.stdout.write('loya> ')\nsys.stdout.flush()\ntime.sleep(60)\n")
        self.assertIsNone(self.settled(sys.executable+" look.py"))
        self.assertEqual(line,svc._plain_line(sess.peek().rsplit("\n",1)[-1],100).rstrip())
        with open(os.path.join(self.iso.dir,"pid")) as handle:os.kill(int(handle.read()),signal.SIGKILL)
    def test_the_shell_itself_at_work_is_never_ended(self):
        for command in ("while :; do :; done","while :; do sleep 0.3; done","f() { printf 'loya> '; while :; do :; done; }; f"):
            self.assertIsNone(self.settled(command),command+repr(self.text[-300:]))
            self.assertTrue(self.interrupt(),command)
    def test_a_question_of_the_shell_is_never_ended(self):
        for command in ("read x","printf 'loya> '; read x","ask() { printf 'loya> '; read x; }; ask"):
            self.assertIsNone(self.settled(command),command+repr(self.text[-300:]))
            svc.write_input(self.session,"answer\n")
            self.assertTrue(self.prompted(),command)
    def test_a_line_that_is_not_complete_is_never_ended(self):
        for command in ("echo 'open","cat <<EOF","echo $(","for i in 1 2"):
            self.assertIsNone(self.settled(command),command+repr(self.text[-300:]))
            self.assertTrue(self.interrupt(),command)
    def test_a_line_typed_while_another_program_runs_is_never_ended(self):
        self.assertIsNone(self.settled("sleep 60"))
        self.assertIsNone(self.settled("echo later"))
        self.interrupt()
    def test_a_line_the_shell_did_not_read_yet_is_never_ended(self):
        sess=svc._sessions[self.session]
        os.kill(sess.proc.pid,signal.SIGSTOP)
        try:
            with mock.patch.object(svc.TerminalSession,"_filter_and_append",lambda self,chunk:None):self.assertIsNone(self.settled("true"))
        finally:os.kill(sess.proc.pid,signal.SIGCONT)
    def test_sessions_that_cannot_be_asked_are_left_alone(self):
        sess=svc._sessions[self.session]
        self.assertIsNotNone(self.settled("true",expect_end=True))
        job=svc.start_job("jleft",self.session,"true")
        self.assertTrue(svc._shell_at_prompt(sess,job["command"]))
        for name,value in (("elevated",True),("raw",True),("task","pwsh_install"),("_prompt_state",None),("_last_output",time.monotonic()+100),("_input_total",sess._total_bytes)):
            with mock.patch.object(sess,name,value,create=True):self.assertFalse(svc._shell_at_prompt(sess,"true"),name)
        for command in ("read x","vared x","source ./x",". ./x","eval \"$x\"","exec zsh","echo a; . ./x"):self.assertFalse(svc._shell_at_prompt(sess,command),command)
class BashSettleTests(LineEditorTests):shell="bash"
class ZshSettleTests(LineEditorTests):shell="zsh"
class DashSettleTests(PosixSettleCase):
    shell="dash"
    def prompt_seen(self):
        self.text+=svc.read_output(self.session)
        return bool(self.text)
    def test_a_shell_without_a_line_editor_is_never_judged(self):
        self.assertIsNone(self.settled("true"))
del LineEditorTests
if __name__=="__main__":unittest.main()
