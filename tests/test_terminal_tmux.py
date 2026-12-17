import subprocess,unittest
from _isolate import IsolatedData
from Cores.Services import terminal_tmux as tmux
from Cores.Services import terminal_service as terminal
class NameTests(unittest.TestCase):
    def test_names_are_prefixed(self):
        name=tmux._session_name("Client A pivot")
        self.assertTrue(name.startswith(tmux.LOYA_PREFIX))
        self.assertTrue(tmux.is_loya_session(name))
    def test_names_are_sanitised(self):
        name=tmux._session_name("drop: this/.thing")
        body=name[len(tmux.LOYA_PREFIX):]
        self.assertNotIn(":",body)
        self.assertNotIn("/",body)
        self.assertNotIn(".",body)
    def test_foreign_sessions_are_not_ours(self):
        self.assertFalse(tmux.is_loya_session("work"))
        self.assertFalse(tmux.is_loya_session("main"))
class SettingTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def test_off_by_default(self):
        self.assertFalse(terminal.get_settings()["tmux_enabled"])
        self.assertFalse(tmux.enabled())
    def test_can_be_turned_on_and_off(self):
        tmux.set_enabled(True)
        self.assertTrue(tmux.enabled())
        tmux.set_enabled(False)
        self.assertFalse(tmux.enabled())
    def test_start_refuses_while_off(self):
        with self.assertRaises(ValueError):tmux.start_persistent("x")
class ListParsingTests(unittest.TestCase):
    def setUp(self):
        self.real_run=tmux._run
        self.real_available=tmux.tmux_available
        self.real_argv=tmux._tmux_argv
        tmux.tmux_available=lambda:{"platform":"linux","supported":True,"available":True,"distro":"","reason":""}
        tmux._tmux_argv=lambda distro="":["tmux"]
    def tearDown(self):
        tmux._run=self.real_run
        tmux.tmux_available=self.real_available
        tmux._tmux_argv=self.real_argv
    def test_only_loya_sessions_are_listed(self):
        output="loya_lab_a1b2c3\t2\t1734300000\t1\nwork\t1\t1734300001\t0\nloya_pivot_9f8e7d\t1\t1734300002\t0\n"
        tmux._run=lambda argv,**kw:subprocess.CompletedProcess(argv,0,output,"")
        sessions=tmux.list_sessions()
        self.assertEqual(["loya_lab_a1b2c3","loya_pivot_9f8e7d"],[s["name"] for s in sessions])
        self.assertTrue(sessions[0]["attached"])
        self.assertFalse(sessions[1]["attached"])
    def test_no_server_returns_empty(self):
        tmux._run=lambda argv,**kw:subprocess.CompletedProcess(argv,1,"","no server running")
        self.assertEqual([],tmux.list_sessions())
    def test_kill_refuses_foreign_sessions(self):
        tmux._run=lambda argv,**kw:subprocess.CompletedProcess(argv,0,"","")
        with self.assertRaises(ValueError):tmux.kill_session("work")
    def test_attach_refuses_foreign_sessions(self):
        with self.assertRaises(ValueError):tmux.attach_command("someone_else")
class AvailabilityTests(unittest.TestCase):
    def test_reports_a_reason_when_missing(self):
        info=tmux.tmux_available()
        self.assertIn("platform",info)
        self.assertIn("available",info)
        if not info["available"]:self.assertTrue(info["reason"])
if __name__=="__main__":
    unittest.main()
