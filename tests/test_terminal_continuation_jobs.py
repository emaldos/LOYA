import unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
class FakeSession:
    def __init__(self,prompt_state):
        self._prompt_state=prompt_state
class ContinuationPromptTests(unittest.TestCase):
    def test_a_powershell_continuation_prompt_is_not_back_at_the_prompt(self):
        sess=FakeSession(("tty",">>"))
        with mock.patch.object(terminal,"_tty_prompt",return_value=("tty",">>")):self.assertFalse(terminal._line_editor_waits(sess,"line one"))
    def test_a_posix_continuation_prompt_is_not_back_at_the_prompt(self):
        sess=FakeSession(("tty",">"))
        with mock.patch.object(terminal,"_tty_prompt",return_value=("tty",">")):self.assertFalse(terminal._line_editor_waits(sess,"more text"))
    def test_the_same_normal_prompt_still_counts_as_waiting(self):
        sess=FakeSession(("tty","PS /home/kali>"))
        with mock.patch.object(terminal,"_tty_prompt",return_value=("tty","PS /home/kali>")):self.assertTrue(terminal._line_editor_waits(sess,"Get-Date"))
    def test_no_recorded_prompt_is_not_waiting(self):
        with mock.patch.object(terminal,"_tty_prompt",return_value=("tty",">>")):self.assertFalse(terminal._line_editor_waits(FakeSession(None),"x"))
class HereStringJobTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def test_a_here_string_job_is_not_orphaned_while_powershell_waits(self):
        sess=mock.MagicMock(spec=terminal.TerminalSession)
        sess.peek.return_value="PS /home/kali> $t=@'\r\n>> line one\r\n>> "
        sess.alive.return_value=True
        terminal.start_job("jhere1","shere","$t=@'")
        with mock.patch.dict(terminal._sessions,{"shere":sess}),mock.patch.object(terminal,"_shell_at_prompt",side_effect=lambda session,command:terminal._line_editor_waits(FakeSession(("tty",">>")),command)),mock.patch.object(terminal,"_tty_prompt",return_value=("tty",">>")):
            self.assertIsNone(terminal.settle_job("shere","jhere1"))
        self.assertEqual("running",terminal.get_job("jhere1")["state"])
    def test_the_closing_marker_finishes_the_one_job(self):
        sess=mock.MagicMock(spec=terminal.TerminalSession)
        sess.peek.return_value=">> '@\r\n__LOYA_JOB__jhere2|0|/home/kali__END__\r\nPS /home/kali> "
        sess.alive.return_value=True
        terminal.start_job("jhere2","shere","$t=@'")
        with mock.patch.dict(terminal._sessions,{"shere":sess}):
            done=terminal.settle_job("shere","jhere2")
        self.assertEqual("done",done["state"])
        self.assertEqual(0,done["exit_code"])
class PowerShellShortMarkerTests(unittest.TestCase):
    def test_linux_pwsh_defines_the_marker_function_at_start(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",False),mock.patch.object(terminal.shutil,"which",return_value="/usr/bin/pwsh"):
            command=terminal._shell_command("pwsh")
        self.assertIn("Remove-Module PSReadLine",command[-1])
        self.assertIn("function global:__lj",command[-1])
    def test_the_short_marker_echo_is_removed_from_plain_text(self):
        self.assertEqual("PS /home/kali> Get-Date",terminal.plain_terminal_text("PS /home/kali> Get-Date ;__lj jab12 $?"))
    def test_the_mini_window_accepts_the_short_marker_line(self):
        from Cores.Bridge import mini_terminal_api as mini
        self.assertTrue(mini.line_matches_command("Get-Date","Get-Date ;__lj jab12 $?\r","jab12","pwsh"))
        self.assertFalse(mini.line_matches_command("Get-Date","Get-Date ;__lj jzz99 $?\r","jab12","pwsh"))
class TypedSecretAuditTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.audit=[]
        from Cores.Services import security_service as security
        self.patch=mock.patch.object(security,"log_audit_event",lambda *arguments,**keywords:self.audit.append(arguments))
        self.patch.start()
        self.thread=mock.patch.object(terminal.threading,"Thread")
        self.thread.start()
    def tearDown(self):
        self.thread.stop()
        self.patch.stop()
        self.isolated.stop()
    def audited(self):return " ".join(str(entry[1]) for entry in self.audit)
    def test_a_tab_job_audits_the_stored_command(self):
        terminal.start_job("jsec1","s1","echo p2-bg-done fake-test-pass-p2","command","echo p2-bg-done {Password}")
        self.assertNotIn("fake-test-pass-p2",self.audited())
        self.assertIn("{Password}",self.audited())
        self.assertNotIn("fake-test-pass-p2",terminal.get_job("jsec1")["command"])
    def test_a_chain_audits_the_stored_command(self):
        terminal.start_chain(terminal.list_shells()[0]["id"],[{"command":"echo p2-bg-done fake-test-pass-p2","stored_command":"echo p2-bg-done {Password}","label":"step"}],"stop","command","Typed")
        self.assertNotIn("fake-test-pass-p2",self.audited())
    def test_a_chain_hides_a_typed_secret_value_without_a_stored_command(self):
        result=terminal.start_chain(terminal.list_shells()[0]["id"],[{"command":"echo p2-bg-done fake-test-pass-p2","label":"step"}],"stop","command","Typed",None,None,{"Password":"fake-test-pass-p2"})
        self.assertNotIn("fake-test-pass-p2",self.audited())
        self.assertNotIn("fake-test-pass-p2",terminal.get_job(result["job_keys"][0])["command"])
        self.assertIn("{Password}",terminal.get_job(result["job_keys"][0])["command"])
    def test_a_batch_audits_the_stored_command(self):
        terminal.start_batch(terminal.list_shells()[0]["id"],[{"command":"echo p2-bg-done fake-test-pass-p2","stored_command":"echo p2-bg-done {Password}"}])
        self.assertNotIn("fake-test-pass-p2",self.audited())
if __name__=="__main__":
    unittest.main()
