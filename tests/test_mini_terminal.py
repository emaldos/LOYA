import json,os,sys,time,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import terminal_service as svc
from Cores.Services import security_service as sec
try:
    from Cores.Bridge import api
    from Cores.Bridge import mini_terminal_api as bridge
except Exception:
    api=None
EXPECTED_METHODS={"options","sessions","create","session_name","output","run","press","finish","settle","end","open_in_main"}
EXPECTED_MODULES={"window","theme","notes","commands","search","profiles","security","miniTerminal","projects","tools","scope"}
class FakeProcess:
    pid=0
    returncode=None
    def poll(self):return self.returncode
class FakeTerminal(svc.TerminalSession):
    def _start(self,cmd,cwd="",env=None):
        self.proc=FakeProcess()
        self.written=[]
        self.writable=True
    def write(self,data):
        if not self.writable:return False
        self.written.append(data)
        return True
    def close(self):self.proc.returncode=1
class FakeEvents:
    def __init__(self):
        for name in ("moved","resized","closing","shown"):setattr(self,name,FakeEvent())
class FakeEvent:
    def __init__(self):self.items=[]
    def __iadd__(self,handler):
        self.items.append(handler)
        return self
class FakeWindow:
    def __init__(self):
        self.events=FakeEvents()
        self.x,self.y,self.width,self.height=5,6,520,420
        self.calls=[]
        self.scripts=[]
    def show(self):self.calls.append("show")
    def hide(self):self.calls.append("hide")
    def run_js(self,script):self.scripts.append(script)
def job_line(key,command):
    return command+"&"+svc.cmd_marker_text("code").replace("{K}","__LOYA_JOB__"+key)+"\r\n"
def powershell_epilogue(key):
    return ' ;$LoyaOk=$?;Write-Output "__LOYA_JOB__'+key+'|$(if($LoyaOk){0}elseif($LASTEXITCODE){$LASTEXITCODE}else{1})|$($PWD.Path)__END__"'
def read_text(path):
    if not os.path.isfile(path):return ""
    with open(path,encoding="utf-8") as handle:return handle.read()
def published(root):
    found=set()
    for module_name,module in vars(root).items():
        if module_name.startswith("_") or callable(module):continue
        for name in dir(module):
            member=getattr(module,name,None)
            if name.startswith("_") or not callable(member) or not getattr(member,"_serializable",True):continue
            found.add(module_name+"."+name)
    return found
@unittest.skipIf(api is None,"pywebview not installed for this interpreter")
class MiniTerminalCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData()
        self.iso.start()
        self.saved_windows=dict(api._windows)
        self.saved_close=dict(api._CLOSE_STATE)
        self.saved_settings=api._quick_svc._save_mini_settings
        api._quick_svc._save_mini_settings=lambda cfg:True
        api._CLOSE_STATE["approved"]=False
        self.main=FakeWindow()
        self.window=FakeWindow()
        api._windows.clear()
        api._windows.update({"main":self.main,"mini":self.window})
        self.mini=api.MiniApi()
        self.mini.window.bind(self.window,(5,6,520,420),(520,420))
        self.terminal=self.mini.miniTerminal
        self.sessions=[]
        self.audit=[]
        self.audit_patch=mock.patch.object(sec,"log_audit_event",lambda *arguments,**keywords:self.audit.append(arguments))
        self.audit_patch.start()
    def tearDown(self):
        common_db.set_locked(False)
        self.audit_patch.stop()
        for session_id in self.sessions:svc.close_session(session_id)
        api._windows.clear()
        api._windows.update(self.saved_windows)
        api._CLOSE_STATE.clear()
        api._CLOSE_STATE.update(self.saved_close)
        api._quick_svc._save_mini_settings=self.saved_settings
        self.iso.stop()
    def fake(self,shell_id="cmd",raw=False,elevated=False):
        sess=FakeTerminal(shell_id,raw=raw)
        sess.elevated=elevated
        svc._sessions[sess.id]=sess
        self.sessions.append(sess.id)
        return sess
    def run_echo(self,sess,key="jone",command="echo hi",source="terminal"):
        return self.terminal.run(sess.id,key,command,job_line(key,command),source)
class AllowListTests(MiniTerminalCase):
    def test_the_bridge_publishes_exactly_the_allow_list(self):
        names={name.split(".")[1] for name in published(self.mini) if name.startswith("miniTerminal.")}
        self.assertEqual(EXPECTED_METHODS,names)
        self.assertEqual(EXPECTED_METHODS,set(bridge.MINI_TERMINAL_METHODS))
    def test_the_mini_window_gets_no_other_module(self):
        modules={name for name,module in vars(self.mini).items() if not name.startswith("_") and not callable(module)}
        self.assertEqual(EXPECTED_MODULES,modules)
    def test_the_mini_window_gets_only_the_value_picker_profile_calls(self):
        from Cores.Bridge import profiles_api
        names={name.split(".")[1] for name in published(self.mini) if name.startswith("profiles.")}
        self.assertEqual(set(profiles_api.MINI_PROFILE_METHODS),names)
        for name in ("delete","create","import_apply","export_file","secret_values","save"):self.assertNotIn(name,names)
    def test_no_method_of_the_mini_terminal_stays_open_while_locked(self):
        self.assertNotIn("miniTerminal",api._LOCK_OPEN)
    def test_every_method_is_refused_while_locked_and_reaches_no_backend(self):
        sess=self.fake()
        sess._append(b"secret output\r\n")
        arguments={"options":(),"sessions":(),"create":("cmd",80,24),"session_name":(sess.id,),"output":(sess.id,0),"run":(sess.id,"jone","echo hi",job_line("jone","echo hi")),"press":(sess.id,"interrupt"),"finish":("jone",0),"settle":(sess.id,"jone"),"end":(sess.id,),"open_in_main":(sess.id,)}
        self.assertEqual(EXPECTED_METHODS,set(arguments))
        self.assertIn("secret output",self.terminal.output(sess.id,0)["text"])
        common_db.set_locked(True)
        for name,values in arguments.items():
            with self.assertRaises(ValueError,msg=name) as caught:getattr(self.terminal,name)(*values)
            self.assertIn("locked",str(caught.exception),name)
        self.assertEqual([],sess.written)
        self.assertEqual([],self.main.scripts)
        self.assertIn(sess.id,svc._sessions)
        common_db.set_locked(False)
        self.assertEqual([],svc.list_jobs())
    def test_options_carry_only_what_the_tab_needs(self):
        with mock.patch.object(svc,"list_shells",return_value=[{"id":"cmd","label":"Command Prompt","default":True}]):options=self.terminal.options()
        self.assertEqual({"platform","command_click_action","command_run_confirm","snippet_run_confirm","run_destination","confirm_multiline_paste","shells"},set(options))
        self.assertEqual([{"id":"cmd","label":"Command Prompt"}],options["shells"])
    def test_the_stricter_of_the_two_confirm_settings_is_handed_out(self):
        real=svc.get_settings
        for command,snippet,expected in (("risky","always","always"),("never","always","always"),("always","never","always"),("never","risky","risky"),("never","never","never"),("risky","risky","risky"),(None,None,"risky")):
            with mock.patch.object(svc,"list_shells",return_value=[]),mock.patch.object(svc,"get_settings",lambda:dict(real(),command_run_confirm=command,snippet_run_confirm=snippet)):options=self.terminal.options()
            self.assertEqual((expected,expected),(options["command_run_confirm"],options["snippet_run_confirm"]),(command,snippet))
class RunTests(MiniTerminalCase):
    def test_a_run_writes_the_line_and_creates_the_job_row_and_audit_entry(self):
        sess=self.fake()
        self.assertTrue(self.run_echo(sess,source="command"))
        self.assertEqual([job_line("jone","echo hi")],sess.written)
        job=svc.get_job("jone")
        self.assertEqual((sess.id,"echo hi","command","running"),(job["session_id"],job["command"],job["source"],job["state"]))
        entries=[entry for entry in self.audit if entry[0]=="terminal_command"]
        self.assertEqual(1,len(entries))
        self.assertIn("command:"+sess.id+" echo hi",entries[0][1])
    def test_a_run_stores_the_given_unresolved_text_and_writes_the_filled_line(self):
        sess=self.fake()
        command="login -p Hunter2secret"
        self.assertTrue(self.terminal.run(sess.id,"jone",command,job_line("jone",command),"command","login -p {Password}"))
        self.assertEqual("login -p {Password}",svc.get_job("jone")["command"])
        self.assertIn("Hunter2secret",sess.written[0])
    def test_a_run_without_stored_text_stores_the_command(self):
        sess=self.fake()
        self.run_echo(sess)
        self.assertEqual("echo hi",svc.get_job("jone")["command"])
    def test_the_job_row_exists_before_the_line_reaches_the_shell(self):
        sess=self.fake()
        seen=[]
        sess.write=lambda data:seen.append(svc.get_job("jone")["state"]) or True
        self.run_echo(sess)
        self.assertEqual(["running"],seen)
    def test_secrets_are_redacted_in_the_job_row_and_the_audit_entry(self):
        sess=self.fake()
        self.run_echo(sess,command="nxc smb 10.0.0.5 -u admin -p Hunter2secret")
        self.assertNotIn("Hunter2secret",json.dumps(svc.get_job("jone")))
        self.assertNotIn("Hunter2secret",json.dumps(self.audit))
        self.assertIn("Hunter2secret",sess.written[0])
    def test_a_second_run_supersedes_the_first_job_like_the_main_terminal(self):
        sess=self.fake()
        self.run_echo(sess,"jone")
        self.run_echo(sess,"jtwo","whoami")
        self.assertEqual("superseded",svc.get_job("jone")["state"])
        self.assertEqual("running",svc.get_job("jtwo")["state"])
    def test_an_unknown_source_is_stored_as_terminal(self):
        sess=self.fake()
        self.run_echo(sess,source="ai")
        self.assertEqual("terminal",svc.get_job("jone")["source"])
    def test_a_line_that_is_not_the_audited_command_is_refused(self):
        sess=self.fake()
        for line in ("format c:\r\n",job_line("jone","echo hi & del /q x"),job_line("jtwo","echo hi"),job_line("jone","echo hi")+"whoami\r\n"):
            with self.assertRaises(ValueError,msg=line):self.terminal.run(sess.id,"jone","echo hi",line)
        self.assertEqual([],sess.written)
        self.assertEqual([],svc.list_jobs())
    def test_the_lines_the_page_builds_are_accepted_for_every_shell_family(self):
        posix=" ;printf '__LOYA_JOB__%s|%s|%s__END__\\n' 'jone' \"$?\" \"$PWD\""
        powershell=powershell_epilogue("jone")
        for shell,command,line in (("bash","ls -la","ls -la"+posix+"\n"),("bash","ls; # note","ls"+posix+"\n"),("bash","sleep 5 &","sleep 5 &"+posix.replace(" ;"," ",1)+"\n"),("bash","echo 'one","echo 'one\n"),("bash","echo 'one\ntwo'","two'"+posix+"\n"),("bash","find . -exec echo {} \\;","find . -exec echo {} \\;"+posix+"\n"),("powershell","Get-ChildItem","Get-ChildItem"+powershell+"\r\n"),("pwsh","ls","ls"+powershell+"\r"),("cmd","dir",job_line("jone","dir")),("cmd","dir |","dir |\r\n")):
            self.assertTrue(bridge.line_matches_command(command,line,"jone",shell),command)
    def test_a_conpty_powershell_block_typed_with_carriage_returns_is_accepted(self):
        powershell=powershell_epilogue("jone")
        self.assertTrue(bridge.line_matches_command("Get-Date\nGet-Location","Get-Date\rGet-Location"+powershell+"\r","jone","powershell"))
        self.assertFalse(bridge.line_matches_command("Get-Date\nGet-Location","Get-Date\rRemove-Item x"+powershell+"\r","jone","powershell"))
        self.assertFalse(bridge.line_matches_command("Get-Date","Get-Date\rRemove-Item x"+powershell+"\r","jone","powershell"))
    def test_the_accepted_endings_are_the_ones_the_terminal_panel_builds(self):
        source=read_text(os.path.join(ROOT,"UI","js","components","terminal.js"))
        body=source[source.index("function termJobEpilogue("):source.index("function termExtractJobResults(")]
        built=[line.split("return ",1)[1] for line in body.splitlines() if "return " in line and "termCmdMarker(" not in line]
        expected=[]
        for expression in built:
            text=expression.replace("TERM_JOB_TOKEN",'"__LOYA_JOB__"').replace("TERM_JOB_END",'"__END__"').replace("TERM_PWSH_SHORT_START",'" ;__lj "').replace("jobId",'"jone"')
            expected.append(eval(text,{"__builtins__":{}}))
        self.assertEqual(3,len(expected))
        powershell,posix=bridge._epilogues("jone")
        self.assertEqual([svc.pwsh_short_epilogue("jone"),powershell," ;"+posix],expected)
    def test_bad_keys_and_empty_commands_are_refused(self):
        sess=self.fake()
        for key,command in (("","echo hi"),("../x","echo hi"),("jone\n","echo hi"),("jone","   "),("jone","x"*70000)):
            with self.assertRaises(ValueError):self.terminal.run(sess.id,key,command,job_line(key,command))
        self.assertEqual([],sess.written)
    def test_a_shell_that_cannot_be_written_to_leaves_no_running_job(self):
        sess=self.fake()
        sess.writable=False
        with self.assertRaises(ValueError):self.run_echo(sess)
        self.assertEqual("orphaned",svc.get_job("jone")["state"])
    def test_full_screen_and_elevated_sessions_take_no_input_from_the_mini_window(self):
        raw=self.fake(raw=True)
        with self.assertRaisesRegex(ValueError,"Open it in the main window"):self.run_echo(raw)
        with self.assertRaisesRegex(ValueError,"Open it in the main window"):self.terminal.press(raw.id,"interrupt")
        elevated=self.fake(elevated=True)
        for call in (lambda:self.run_echo(elevated,"jtwo"),lambda:self.terminal.press(elevated.id,"interrupt"),lambda:self.terminal.end(elevated.id),lambda:self.terminal.session_name(elevated.id),lambda:self.terminal.open_in_main(elevated.id)):
            with self.assertRaises(ValueError):call()
        self.assertTrue(self.terminal.output(elevated.id,0)["gone"])
        self.assertEqual(([],[]),(raw.written,elevated.written))
        self.assertEqual([],svc.list_jobs())
    def test_press_sends_only_the_known_keys(self):
        sess=self.fake("wsl:kali-linux")
        self.terminal.press(sess.id,"interrupt")
        self.terminal.press(sess.id,"eof")
        self.terminal.press(sess.id,"suspend")
        self.terminal.press(sess.id,"enter")
        self.assertEqual(["\x03","\x04","\x1a","\n"],sess.written)
        for key in ("whoami\n","",None,"\x03"):
            with self.assertRaises(ValueError):self.terminal.press(sess.id,key)
        self.assertEqual(4,len(sess.written))
    def test_enter_matches_the_newline_of_the_shell(self):
        self.assertEqual(["\r\n","\r\n","\n","\r","\n"],[bridge._enter_key(shell,platform) for shell,platform in (("cmd","windows"),("pwsh","windows"),("wsl:x","windows"),("pwsh","linux"),("bash","linux"))])
    def test_finish_accepts_only_jobs_this_window_started(self):
        sess=self.fake()
        svc.start_job("jother","s-main","whoami")
        with self.assertRaises(ValueError):self.terminal.finish("jother",0)
        self.assertEqual("running",svc.get_job("jother")["state"])
        self.run_echo(sess)
        self.assertTrue(self.terminal.finish("jone",3,"C:\\work",12))
        job=svc.get_job("jone")
        self.assertEqual(("failed",3,"C:\\work",12),(job["state"],job["exit_code"],job["cwd"],job["bytes_out"]))
        with self.assertRaises(ValueError):self.terminal.finish("jone",0)
    def test_settle_answers_only_for_jobs_this_window_started(self):
        sess=self.fake()
        svc.start_job("jother",sess.id,"whoami")
        with self.assertRaises(ValueError):self.terminal.settle(sess.id,"jother")
        self.run_echo(sess)
        self.assertIsNone(self.terminal.settle(sess.id,"jone"))
        sess._append(b"hi\r\n__LOYA_JOB__jone|4|C:\\work__END__\r\n")
        self.assertEqual({"state":"failed","exit_code":4,"cwd":"C:\\work"},self.terminal.settle(sess.id,"jone"))
    def test_settle_gives_no_exit_code_when_the_shell_is_back_at_its_prompt(self):
        sess=self.fake()
        self.run_echo(sess)
        with mock.patch.object(svc,"_shell_at_prompt",return_value=True):self.assertEqual({"state":"orphaned","exit_code":None,"cwd":""},self.terminal.settle(sess.id,"jone"))
    def test_settle_of_another_session_changes_nothing(self):
        sess,other=self.fake(),self.fake()
        self.run_echo(sess)
        with mock.patch.object(svc,"_shell_at_prompt",return_value=True):self.assertIsNone(self.terminal.settle(other.id,"jone"))
        self.assertEqual("running",svc.get_job("jone")["state"])
    def test_end_closes_the_session_and_marks_its_job_killed(self):
        sess=self.fake()
        self.run_echo(sess)
        self.assertTrue(self.terminal.end(sess.id))
        self.assertNotIn(sess.id,svc._sessions)
        self.assertEqual("killed",svc.get_job("jone")["state"])
        self.assertIn("termMiniEnded(",self.main.scripts[-1])
class OutputTests(MiniTerminalCase):
    def test_reading_in_the_mini_window_takes_nothing_from_the_main_terminal(self):
        sess=self.fake()
        sess._append(b"line one\r\n")
        first=self.terminal.output(sess.id,0)
        self.assertEqual("line one\r\n",first["text"])
        sess._append(b"line two\r\n")
        self.assertEqual("line one\r\nline two\r\n",svc.read_output(sess.id))
        self.assertEqual("line two\r\n",self.terminal.output(sess.id,first["cursor"])["text"])
    def test_nothing_new_returns_nothing(self):
        sess=self.fake()
        sess._append(b"abc")
        cursor=self.terminal.output(sess.id,0)["cursor"]
        again=self.terminal.output(sess.id,cursor)
        self.assertEqual(("",cursor,False),(again["text"],again["cursor"],again["reset"]))
    def test_a_character_split_over_two_chunks_is_not_broken(self):
        sess=self.fake()
        euro="€".encode("utf-8")
        sess._append(b"cost "+euro[:1])
        first=self.terminal.output(sess.id,0)
        self.assertEqual("cost ",first["text"])
        sess._append(euro[1:])
        self.assertEqual("€",self.terminal.output(sess.id,first["cursor"])["text"])
    def test_a_reader_that_fell_behind_restarts_on_a_whole_line(self):
        sess=self.fake()
        for number in range(9000):sess._append(b"line %05d\r\n"%number)
        result=self.terminal.output(sess.id,10)
        self.assertTrue(result["reset"])
        self.assertRegex(result["text"],r"\Aline \d{5}\r\n")
        self.assertTrue(result["text"].endswith("line 08999\r\n"))
        self.assertEqual(sess._total_bytes,result["cursor"])
    def test_a_cursor_from_another_session_restarts(self):
        sess=self.fake()
        sess._append(b"abc")
        for cursor in (99,-5):
            result=self.terminal.output(sess.id,cursor)
            self.assertEqual((True,"abc"),(result["reset"],result["text"]))
    def test_an_ended_shell_is_reported_and_its_job_is_closed(self):
        sess=self.fake()
        self.run_echo(sess)
        sess.proc.returncode=0
        result=self.terminal.output(sess.id,0)
        self.assertFalse(result["alive"])
        self.assertEqual("orphaned",svc.get_job("jone")["state"])
    def test_a_closed_session_is_gone(self):
        self.assertTrue(self.terminal.output("nope",0)["gone"])
    def test_sessions_lists_the_shared_backend_sessions_without_elevated_ones(self):
        plain=self.fake()
        self.fake(elevated=True)
        ended=self.fake()
        ended.proc.returncode=0
        svc.set_session_label(plain.id,"PS1")
        listed=[entry for entry in self.terminal.sessions() if entry["session_id"] in self.sessions]
        self.assertEqual([(plain.id,"cmd","PS1")],[(entry["session_id"],entry["shell_id"],entry["label"]) for entry in listed])
class NameTests(MiniTerminalCase):
    def test_the_name_is_the_label_of_the_backend_session(self):
        sess=self.fake()
        svc.set_session_label(sess.id,"My shell")
        self.assertEqual({"label":"My shell","auto":False},self.terminal.session_name(sess.id))
    def test_the_numbering_of_the_terminal_service_is_used_where_it_exists(self):
        sess=self.fake()
        with mock.patch.object(svc,"session_name",lambda session_id,hint="":{"label":"CMD3","auto":True},create=True):
            self.assertEqual({"label":"CMD3","auto":True},self.terminal.session_name(sess.id))
            self.terminal.run(sess.id,"jone","echo hi",job_line("jone","echo hi"))
        self.assertIn('"label": "CMD3", "auto": true',self.main.scripts[-1])
    def test_a_service_without_numbering_gives_the_plain_label(self):
        sess=self.fake()
        with mock.patch.object(svc,"session_name",None,create=True):self.assertEqual({"label":"","auto":False},self.terminal.session_name(sess.id))
    @unittest.skipUnless(hasattr(svc,"session_name"),"the session numbering comes with the terminal branch")
    def test_a_new_session_shares_the_numbering_of_the_main_terminal(self):
        with mock.patch.object(svc,"TerminalSession",FakeTerminal),mock.patch.object(svc,"list_shells",return_value=[{"id":"cmd","label":"CMD"}]):
            first=svc.create_session("cmd")
            self.sessions.append(first)
            info=self.terminal.create("cmd")
            self.sessions.append(info["session_id"])
        self.assertEqual(["CMD1","CMD2"],[svc.session_name(first)["label"],info["label"]])
        self.assertTrue(info["auto"])
class MainWindowTests(MiniTerminalCase):
    def test_a_new_session_is_handed_to_the_main_terminal(self):
        with mock.patch.object(svc,"TerminalSession",FakeTerminal),mock.patch.object(svc,"list_shells",return_value=[{"id":"cmd","label":"Command Prompt"}]):info=self.terminal.create("cmd",90,20)
        self.sessions.append(info["session_id"])
        self.assertIn(info["session_id"],svc._sessions)
        self.assertEqual((90,20,"cmd"),(info["cols"],info["rows"],info["shell_id"]))
        self.assertIn("termMiniAdopt("+json.dumps(info)+")",self.main.scripts[-1])
    def test_a_job_is_announced_as_data_that_cannot_break_out_of_the_script(self):
        sess=self.fake()
        command='echo "\u2028</script>\'"); alert(1); ("'
        self.run_echo(sess,command=command)
        script=self.main.scripts[-1]
        prefix="typeof termMiniJobStarted==='function'&&termMiniJobStarted("
        self.assertTrue(script.startswith(prefix) and script.endswith(");0"))
        info,job=json.loads("["+script[len(prefix):-3]+"]")
        self.assertEqual((sess.id,command),(info["session_id"],job["command"]))
        self.assertTrue(script.isascii())
    def test_open_in_the_main_window_shows_it_hides_mini_and_keeps_the_session(self):
        sess=self.fake()
        self.run_echo(sess)
        self.assertTrue(self.terminal.open_in_main(sess.id))
        self.assertEqual((["show"],["hide"]),(self.main.calls,self.window.calls))
        self.assertIn("termMiniReveal(",self.main.scripts[-1])
        self.assertTrue(svc.session_alive(sess.id))
        self.assertEqual("running",svc.get_job("jone")["state"])
    def test_restoring_the_main_window_keeps_the_session_and_its_job(self):
        sess=self.fake()
        self.run_echo(sess)
        self.mini.window.restore()
        self.assertTrue(svc.session_alive(sess.id))
        self.assertEqual("running",svc.get_job("jone")["state"])
    def test_a_missing_main_window_does_not_stop_a_run(self):
        sess=self.fake()
        api._windows.pop("main")
        self.assertTrue(self.run_echo(sess))
        self.assertFalse(self.terminal.open_in_main(sess.id))
class RunningTasksTests(MiniTerminalCase):
    def setUp(self):
        super().setUp()
        self.destroyed=[]
        self.destroy_patch=mock.patch.object(api,"_destroy_soon",lambda window,delay=0.15:self.destroyed.append(window))
        self.destroy_patch.start()
        self.sess=self.fake()
        svc.set_session_label(self.sess.id,"CMD1")
        self.run_echo(self.sess)
    def tearDown(self):
        self.destroy_patch.stop()
        super().tearDown()
    def test_a_mini_command_is_a_running_task(self):
        tasks=[task for task in svc.running_tasks() if task["id"]=="job:jone"]
        self.assertEqual([("echo hi","terminal","CMD1",False)],[(task["name"],task["kind"],task["detail"],task["can_keep"]) for task in tasks])
    def test_quitting_from_mini_with_a_running_command_shows_the_card_instead(self):
        self.assertFalse(self.mini.window.close(True))
        self.assertEqual([],self.destroyed)
        self.assertEqual((["show"],["hide"]),(self.main.calls,self.window.calls))
        self.assertIn("runningTasksOpen()",self.main.scripts[-1])
        self.assertFalse(api._CLOSE_STATE["approved"])
        self.assertIn("mini",api._windows)
        self.assertIs(False,self.mini.window._on_closing())
    def test_the_hung_page_fallback_does_not_quit_after_the_card_was_shown(self):
        timers=[]
        class HeldTimer:
            def __init__(self,delay,function):timers.append(function)
            def start(self):pass
        with mock.patch.object(api.threading,"Timer",HeldTimer):self.mini.window._quit_from_wm()
        self.mini.window.close(True)
        timers[0]()
        self.assertEqual([],self.destroyed)
        self.assertEqual(1,sum("runningTasksOpen" in script for script in self.main.scripts))
    def test_a_job_whose_shell_is_back_at_its_prompt_does_not_hold_the_window_open(self):
        with mock.patch.object(svc,"_shell_at_prompt",return_value=True):self.assertTrue(self.mini.window.close(True))
        self.assertEqual([self.window,self.main],self.destroyed)
        self.assertEqual(("orphaned",None),(svc.get_job("jone")["state"],svc.get_job("jone")["exit_code"]))
    def test_a_job_that_ended_unseen_is_stored_with_its_real_code(self):
        self.sess._append(b"__LOYA_JOB__jone|6|C:\\__END__\r\n")
        self.assertEqual([],[task for task in svc.running_tasks() if task["id"]=="job:jone"])
        self.assertEqual(("failed",6),(svc.get_job("jone")["state"],svc.get_job("jone")["exit_code"]))
    def test_quitting_goes_through_when_nothing_runs(self):
        self.terminal.finish("jone",0)
        self.assertTrue(self.mini.window.close(True))
        self.assertEqual([self.window,self.main],self.destroyed)
    def test_quitting_while_locked_does_not_show_task_names(self):
        common_db.set_locked(True)
        self.assertTrue(self.mini.window.close(True))
        self.assertFalse(any("runningTasksOpen" in script for script in self.main.scripts))
class RealShellTests(MiniTerminalCase):
    def wait_for(self,condition,tries=400):
        for _ in range(tries):
            value=condition()
            if value:return value
            time.sleep(0.05)
        self.fail("the shell did not answer")
    def open_shell(self):
        shell="powershell" if os.name=="nt" else "shell"
        with mock.patch.object(svc,"list_wsl_distros",return_value=[]):info=self.terminal.create(shell,100,24)
        self.sessions.append(info["session_id"])
        return info
    def line(self,info,key,command):
        if info["shell_id"]=="powershell":return command+powershell_epilogue(key)+"\r\n"
        return command+" ;printf '__LOYA_JOB__%s|%s|%s__END__\\n' '"+key+"' \"$?\" \"$PWD\"\n"
    def test_a_command_runs_and_both_windows_read_its_output(self):
        info=self.open_shell()
        self.terminal.run(info["session_id"],"jreal","echo mini-marker",self.line(info,"jreal","echo mini-marker"))
        text=[]
        state={"cursor":0}
        def collect():
            result=self.terminal.output(info["session_id"],state["cursor"])
            state["cursor"]=result["cursor"]
            text.append(result["text"])
            return "__LOYA_JOB__jreal|0|" in "".join(text)
        self.wait_for(collect)
        self.assertIn("__LOYA_JOB__jreal|0|",svc.read_output(info["session_id"]))
    @unittest.skipUnless(os.name=="nt","the pipe backend that ignores Ctrl+C is the Windows one")
    def test_ending_a_session_stops_the_program_it_runs(self):
        info=self.open_shell()
        marker=os.path.join(self.iso.dir,"child.txt")
        script=os.path.join(self.iso.dir,"child.py")
        with open(script,"w",encoding="utf-8") as handle:handle.write("import os,time\nopen(r'"+marker+"','w').write(str(os.getpid()))\ntime.sleep(300)\n")
        command="& '"+sys.executable+"' '"+script+"'"
        self.terminal.run(info["session_id"],"jreal",command,self.line(info,"jreal",command))
        pid=int(self.wait_for(lambda:read_text(marker)))
        self.assertTrue(svc.pid_alive(pid))
        self.terminal.end(info["session_id"])
        self.wait_for(lambda:not svc.pid_alive(pid))
        self.assertEqual("killed",svc.get_job("jreal")["state"])
if __name__=="__main__":unittest.main()
