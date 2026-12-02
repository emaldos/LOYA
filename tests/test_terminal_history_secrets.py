import base64,json,os,stat,subprocess,sys,threading,time,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
from Cores.Services import job_runner
from test_mini_terminal import MiniTerminalCase,bridge
_IS_WINDOWS=os.name=="nt"
SECRET="Hunter2secretValue"
def wait_for(condition,timeout=30.0):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=condition()
        if value:return value
        time.sleep(0.05)
    return condition()
class IsolatedCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
class ShellHistoryGuardTests(IsolatedCase):
    def test_zsh_ignores_lines_that_start_with_a_space(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",False):
            self.assertEqual(["/usr/bin/zsh","-o","histignorespace","-i"],terminal.history_guarded_command(["/usr/bin/zsh","-i"]))
    def test_bash_reads_the_users_rc_then_adds_ignorespace(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",False):
            command=terminal.history_guarded_command(["/bin/bash","-i"])
        self.assertEqual(["/bin/bash","--rcfile"],command[:2])
        self.assertEqual("-i",command[-1])
        self.assertTrue(command[2].startswith(self.dir))
        with open(command[2],encoding="utf-8") as handle:body=handle.read()
        self.assertIn('. "$HOME/.bashrc"',body)
        self.assertIn("ignorespace",body)
        self.assertNotIn(os.path.expanduser("~"),os.path.dirname(command[2]).replace(self.dir,""))
        if not _IS_WINDOWS:self.assertEqual(0o600,stat.S_IMODE(os.stat(command[2]).st_mode))
    def test_other_shells_and_windows_keep_their_command(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",False):
            self.assertEqual(["/usr/bin/fish","-i"],terminal.history_guarded_command(["/usr/bin/fish","-i"]))
        with mock.patch.object(terminal,"_IS_WINDOWS",True):
            self.assertEqual(["cmd.exe"],terminal.history_guarded_command(["cmd.exe"]))
    def test_wsl_sessions_share_ignorespace_with_bash(self):
        env=terminal.history_guarded_environment("wsl:kali-linux",{"WSLENV":"PATH/l:HISTCONTROL/u"})
        self.assertEqual("ignorespace",env["HISTCONTROL"])
        self.assertEqual("PATH/l:HISTCONTROL/u",env["WSLENV"])
        self.assertIsNone(terminal.history_guarded_environment("cmd",None))
    def test_a_new_posix_session_starts_with_the_guard(self):
        started=[]
        with mock.patch.object(terminal,"_IS_WINDOWS",False),mock.patch.object(terminal,"_posix_shell_path",lambda shell_id:"/usr/bin/zsh"),mock.patch.object(terminal.TerminalSession,"_start",lambda self,cmd,cwd="",env=None:started.append(cmd)):
            terminal.TerminalSession("zsh")
            terminal.TerminalSession("zsh",command=["/usr/bin/zsh","-i"])
        self.assertEqual([["/usr/bin/zsh","-o","histignorespace","-i"],["/usr/bin/zsh","-i"]],started)
    def test_a_line_with_a_secret_gets_a_leading_space(self):
        self.assertEqual(" login "+SECRET+"\n",terminal.history_hidden_line("bash","login "+SECRET,"login "+SECRET+"\n",[SECRET]))
        self.assertEqual("login "+SECRET+"\r\n",terminal.history_hidden_line("cmd","login "+SECRET,"login "+SECRET+"\r\n",[SECRET]))
        self.assertEqual("echo hi\n",terminal.history_hidden_line("bash","echo hi","echo hi\n",[SECRET]))
        self.assertEqual(" mysql -pAnother2pass\n",terminal.history_hidden_line("zsh","mysql -pAnother2pass","mysql -pAnother2pass\n",[]))
@unittest.skipUnless(_IS_WINDOWS,"ConPTY is Windows only")
class PowerShellHistoryGuardTests(IsolatedCase):
    def test_the_guard_is_added_or_merged_with_a_startup_script(self):
        from Cores.Services import conpty
        guard=conpty.POWERSHELL_HISTORY_GUARD
        self.assertEqual(["powershell.exe","-NoLogo","-NoExit","-Command",guard],conpty.history_guarded(["powershell.exe","-NoLogo"]))
        self.assertEqual(["pwsh.exe","-NoExit","-Command","setup;"+guard],conpty.history_guarded(["pwsh.exe","-NoExit","-Command","setup"]))
        self.assertEqual(["powershell.exe","-Command","Get-Date"],conpty.history_guarded(["powershell.exe","-Command","Get-Date"]))
        self.assertEqual(["cmd.exe"],conpty.history_guarded(["cmd.exe"]))
    def test_only_powershell_sessions_ask_for_the_guarded_console(self):
        made=[]
        class Fake:
            def __init__(self,cmd,cols,rows,cwd,env):made.append(type(self).__name__)
            def alive(self):return True
        class HistoryGuardedSession(Fake):pass
        class Module:
            ConptySession=Fake
        Module.HistoryGuardedSession=HistoryGuardedSession
        with mock.patch.object(terminal,"_conpty",lambda:Module),mock.patch.object(terminal,"_CONPTY_PROBE_SECONDS",0):
            for shell_id in ("powershell","cmd"):
                session=object.__new__(terminal.TerminalSession)
                session._initial_size=None
                session._history_guard=shell_id=="powershell"
                session._try_conpty(["x"],None,None)
        self.assertEqual(["HistoryGuardedSession","Fake"],made)
    def test_a_started_conpty_powershell_drops_lines_that_start_with_a_space(self):
        from Cores.Services import conpty
        if not conpty.available():self.skipTest("no ConPTY")
        answer=os.path.join(self.dir,"handler.txt")
        session=conpty.HistoryGuardedSession(["powershell.exe","-NoLogo"],120,30,None,None)
        threading.Thread(target=lambda:[session.read() for _ in range(5000) if session.alive()],daemon=True).start()
        try:
            time.sleep(1.5)
            session.write((" $LoyaHandler=(Get-PSReadLineOption).AddToHistoryHandler;[IO.File]::WriteAllText('"+answer+"',[string]$LoyaHandler.Invoke(' login "+SECRET+"')+'|'+[string]$LoyaHandler.Invoke('Get-Date')+'|end')\r").encode("utf-8"))
            text=wait_for(lambda:open(answer,encoding="utf-8-sig").read() if os.path.exists(answer) else "",30)
        finally:session.close()
        self.assertTrue(text.endswith("|end"),text)
        dropped,kept,_=text.split("|")
        self.assertEqual("False",dropped)
        self.assertNotIn(kept,("False","SkipAdding","MemoryOnly"))
class OneShotSpecTests(IsolatedCase):
    def test_the_command_never_reaches_the_argv(self):
        command="login -p "+SECRET+" && echo done"
        for shell_id in ("cmd","powershell","pwsh"):
            with self.subTest(shell=shell_id),mock.patch.object(terminal,"_IS_WINDOWS",True):
                argv,data=terminal.one_shot_spec(shell_id,command)
                self.assertFalse(any(SECRET in part for part in argv))
                self.assertIn(SECRET.encode(),data)
        with mock.patch.object(terminal,"_IS_WINDOWS",False),mock.patch.object(terminal,"_posix_shell_path",lambda shell_id:"/bin/bash"):
            argv,data=terminal.one_shot_spec("bash",command)
        self.assertEqual(["/bin/bash","-lc",terminal.POSIX_STDIN_SCRIPT],argv)
        self.assertEqual(command.encode(),data)
    def test_unknown_shells_and_text_cmd_cannot_read_keep_the_old_argv(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",False),mock.patch.object(terminal,"_posix_shell_path",lambda shell_id:"/usr/bin/fish"):
            self.assertEqual((["/usr/bin/fish","-lc","ls"],None),terminal.one_shot_spec("fish","ls"))
        with mock.patch.object(terminal,"_IS_WINDOWS",True),mock.patch.object(terminal,"_oem_codec",lambda:"cp437"):
            self.assertEqual((["cmd.exe","/c","echo \u65e5\u672c"],None),terminal.one_shot_spec("cmd","echo \u65e5\u672c"))
            self.assertEqual(b"echo \x82\r\nexit\r\n",terminal.one_shot_spec("cmd","echo \u00e9")[1])
    def test_the_runner_gets_the_input_through_its_private_file(self):
        folder=terminal._spill_dir()
        log_path,result_path=os.path.join(folder,"s1.log"),os.path.join(folder,"s1.json")
        captured=[]
        class FakePopen:
            def __init__(self,argv,**keywords):captured.append(argv);self.pid=1
        with mock.patch.object(terminal.subprocess,"Popen",FakePopen):terminal.spawn_runner(log_path,result_path,["sh","-lc",terminal.POSIX_STDIN_SCRIPT],("login "+SECRET).encode())
        self.assertNotIn(SECRET," ".join(captured[0]))
        command_path=terminal.runner_command_path(result_path)
        with open(command_path,encoding="utf-8") as handle:stored=json.load(handle)
        self.assertEqual(["sh","-lc",terminal.POSIX_STDIN_SCRIPT],stored["argv"])
        self.assertEqual(("login "+SECRET).encode(),base64.b64decode(stored["input"]))
        log,result,command=job_runner.parse_arguments(captured[0][3:])
        self.assertEqual({"argv":["sh","-lc",terminal.POSIX_STDIN_SCRIPT],"input":("login "+SECRET).encode()},command)
        self.assertFalse(os.path.exists(command_path))
    def test_a_bad_input_in_the_command_file_is_refused(self):
        path=os.path.join(self.dir,"bad.command.json")
        with open(path,"w",encoding="utf-8") as handle:json.dump({"argv":["x"],"input":"%%%"},handle)
        with self.assertRaises(job_runner.CommandFileError):job_runner.read_command_file(path)
def windows_shells():
    found=[shell["id"] for shell in terminal.list_shells()]
    return [shell for shell in ("cmd","powershell") if shell in found]
@unittest.skipUnless(_IS_WINDOWS,"real Windows shells")
class OneShotRunTests(IsolatedCase):
    CASES={"cmd":["echo first& echo second","echo hi& exit /b 3","cmd /c exit 4","if 1==1 (echo yes) else (echo no)","echo %OS%","for %i in (a b) do @echo %i","cd"],"powershell":["Write-Output hi; cmd /c exit 4","exit 7","Write-Output ok","Get-Item C:\\no_such_loya_path","$x=2`n$y=3`nWrite-Output ($x+$y)"]}
    def old_and_new(self,shell_id,text):
        flags=subprocess.CREATE_NO_WINDOW
        old=subprocess.run(terminal._one_shot_command(shell_id,text),stdin=subprocess.DEVNULL,capture_output=True,creationflags=flags,cwd=self.dir)
        argv,data=terminal.one_shot_spec(shell_id,text)
        new=subprocess.run(argv,input=data,capture_output=True,creationflags=flags,cwd=self.dir)
        return old,new
    def test_output_exit_code_and_folder_match_the_old_run(self):
        for shell_id in windows_shells():
            for text in self.CASES[shell_id]:
                with self.subTest(shell=shell_id,text=text):
                    old,new=self.old_and_new(shell_id,text)
                    self.assertEqual(old.returncode,new.returncode)
                    self.assertEqual(old.stdout,new.stdout)
    def test_the_detached_runner_feeds_the_command_and_keeps_the_exit_code(self):
        if "cmd" not in windows_shells():self.skipTest("no cmd")
        log_path,result_path=os.path.join(self.dir,"r.log"),os.path.join(self.dir,"r.json")
        process=terminal.spawn_runner(log_path,result_path,*terminal.one_shot_spec("cmd","echo from the pipe "+SECRET[:4]+"& exit /b 5"))
        self.assertEqual(5,process.wait(timeout=60))
        result=wait_for(lambda:(terminal.read_runner_result(result_path) or {}).get("state")=="finished" and terminal.read_runner_result(result_path))
        self.assertEqual(5,result["exit_code"])
        self.assertIn("from the pipe",terminal.read_runner_log(log_path))
    def test_an_in_process_job_reads_the_command_from_stdin(self):
        if "powershell" not in windows_shells():self.skipTest("no powershell")
        started,code,text=terminal._execute_in_process("powershell","jstdin1","Write-Output 'piped in'; exit 6")
        self.assertTrue(started)
        self.assertEqual(6,code)
        self.assertIn("piped in",text)
class AiRequestSecretTests(IsolatedCase):
    def tearDown(self):
        terminal.clear_ai_requests()
        super().tearDown()
    def test_the_request_list_names_the_secrets_in_the_command(self):
        with mock.patch.object(terminal,"_launch_ai_request",lambda request_id:None):
            created=terminal.request_ai_command("sshpass -p "+SECRET+" ssh admin@10.0.0.5","bash","check",mode="ask")
        self.assertNotIn("secret_values",created)
        with mock.patch.object(terminal,"known_secret_values",lambda:[SECRET,"unused-secret-1"]):
            row=terminal.list_ai_requests(True)[0]
            status=terminal.ai_request_status(created["request_id"])
        self.assertEqual([SECRET],row["secret_values"])
        self.assertNotIn("secret_values",status)
    def test_pattern_secrets_are_listed_without_quotes(self):
        self.assertEqual(["abcdef123456"],terminal.command_secret_values('curl -H "Authorization: Bearer abcdef123456" http://x',[]))
class MiniHistoryTests(MiniTerminalCase):
    def test_a_mini_run_with_a_secret_starts_with_a_space(self):
        sess=self.fake("bash")
        command="login -p "+SECRET
        line=bridge._posix_job_line(command,bridge._epilogues("jmini1")[1])+"\n"
        with mock.patch.object(terminal,"known_secret_values",lambda:[SECRET]):self.assertTrue(self.terminal.run(sess.id,"jmini1",command,line,"command"))
        self.assertEqual(" "+line,sess.written[0])
    def test_a_mini_run_without_a_secret_is_unchanged(self):
        sess=self.fake("bash")
        line=bridge._posix_job_line("echo hi",bridge._epilogues("jmini2")[1])+"\n"
        with mock.patch.object(terminal,"known_secret_values",lambda:[SECRET]):self.assertTrue(self.terminal.run(sess.id,"jmini2","echo hi",line,"command"))
        self.assertEqual(line,sess.written[0])
class PwshEchoTests(unittest.TestCase):
    def make(self):
        sess=object.__new__(terminal.TerminalSession)
        sess._initial_size=(100,30);sess._master_fd=99;sess._edit_buf=None;sess._last_line=b"";sess._sent_line=None;sess._cursor_row=1;sess.rows=30
        sess._edit_lock=threading.Lock();sess.raw=False;sess._line_redraw_to_cr=True;sess._closed=False;sess._pty=None;sess._total_bytes=0;sess._append=lambda chunk:None
        return sess
    def test_the_sent_line_replaces_the_repaints_without_the_marker(self):
        sess=self.make()
        with mock.patch.object(terminal,"_tty_prompt",lambda session:("state","PS>")),mock.patch.object(terminal.os,"write"):
            sess.write("Get-Date ;__lj jabc123 $?\r")
            out=sess._collapse_line_edit(b"G\x1b[30;5HGe\x1b[30;5HGet-Date ;__lj jabc123 $\x1b[31;1H?\r\nTuesday\r\n")
        self.assertEqual(b"Get-Date\r\nTuesday\r\n",out)
        self.assertIsNone(sess._sent_line)
    def test_a_wrapped_repaint_never_shows_a_marker_fragment(self):
        sess=self.make()
        with mock.patch.object(terminal.os,"write"):
            self.assertEqual(b"PS> \x1b[6n",sess._collapse_line_edit(b"PS> \x1b[6n"))
            out=sess._collapse_line_edit(b"\x1b[30;5Hls -la ;__lj jtxvrdzg9 $\x1b[31;1H?\r\n")
        self.assertEqual(b"ls -la\r\n",out)
    def test_a_line_sent_while_a_program_runs_is_not_held(self):
        sess=self.make()
        with mock.patch.object(terminal,"_tty_prompt",lambda session:None),mock.patch.object(terminal.os,"write"):sess.write("y\r")
        self.assertIsNone(sess._edit_buf)
        self.assertIsNone(sess._sent_line)
    def test_full_terminal_pwsh_gets_its_cursor_answer_at_once(self):
        sess=self.make();sess.raw=True;written=[]
        with mock.patch.object(terminal.os,"write",side_effect=lambda fd,data:written.append(data)):
            sess._filter_and_append(b"\x1b[2J\x1b[H\x1b[94mPS /home>\x1b[0m \x1b[6n")
            sess._filter_and_append(b"\r\nout\r\nmore\r\nPS> \x1b[6n")
            sess._filter_and_append(b"\x1b[3;5Hab\x1b[6n")
        self.assertEqual([b"\x1b[1;11R",b"\x1b[4;5R",b"\x1b[3;7R"],written)
    def test_other_full_terminal_sessions_leave_the_answer_to_the_emulator(self):
        sess=self.make();sess.raw=True;sess._line_redraw_to_cr=False;written=[]
        with mock.patch.object(terminal.os,"write",side_effect=lambda fd,data:written.append(data)):sess._filter_and_append(b"$ \x1b[6n")
        self.assertEqual([],written)
if __name__=="__main__":
    unittest.main()
