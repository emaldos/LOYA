import unittest
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
class _FakeSession:
    def __init__(self):self.closed=False
    def close(self):self.closed=True
class SupersededJobTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        terminal._sessions.pop("tab1",None)
        self.isolated.stop()
    def running_in(self,session_id):
        return [job["job_key"] for job in terminal.list_jobs(session_id) if job["state"]=="running"]
    def test_superseded_is_a_known_finished_state(self):
        self.assertIn("superseded",terminal.JOB_STATES)
        terminal.start_job("old","tab1","python3")
        self.assertEqual("superseded",terminal.mark_job("old","superseded")["state"])
        self.assertEqual(1,terminal.clear_finished_jobs("tab1"))
    def test_starting_a_second_job_in_a_tab_supersedes_the_first(self):
        terminal.start_job("first","tab1","python3")
        terminal.start_job("second","tab1","whoami")
        first=terminal.get_job("first")
        self.assertEqual("superseded",first["state"])
        self.assertTrue(first["ended_at"])
        self.assertEqual(["second"],self.running_in("tab1"))
    def test_other_tabs_are_left_alone(self):
        terminal.start_job("a","tab1","sleep 100")
        terminal.start_job("b","tab2","sleep 100")
        self.assertEqual("running",terminal.get_job("a")["state"])
        self.assertEqual("running",terminal.get_job("b")["state"])
    def test_background_jobs_never_supersede_each_other(self):
        terminal.start_job("b1","batch:bash","sleep 1")
        terminal.start_job("b2","batch:bash","sleep 2")
        terminal.start_job("c1","chain:bash","sleep 3")
        terminal.start_job("c2","chain:bash","sleep 4")
        self.assertEqual({"running"},{terminal.get_job(k)["state"] for k in ("b1","b2","c1","c2")})
    def test_restarting_the_same_key_is_not_a_supersede(self):
        terminal.start_job("same","tab1","echo 'a")
        terminal.start_job("same","tab1","echo 'a\nb'")
        self.assertEqual(["same"],self.running_in("tab1"))
    def test_a_late_marker_records_the_real_exit_code(self):
        terminal.start_job("late","tab1","read x")
        terminal.start_job("next","tab1","ls")
        self.assertEqual("superseded",terminal.get_job("late")["state"])
        self.assertEqual("done",terminal.finish_job("late",0)["state"])
        terminal.start_job("late2","tab1","false")
        terminal.start_job("next2","tab1","ls")
        failed=terminal.finish_job("late2",1)
        self.assertEqual("failed",failed["state"])
        self.assertEqual(1,failed["exit_code"])
    def test_supersede_mark_never_overwrites_a_finished_job(self):
        terminal.start_job("fast","tab1","true")
        terminal.finish_job("fast",0)
        self.assertEqual("done",terminal.mark_job("fast","superseded")["state"])
    def test_closing_a_tab_reaps_only_its_running_jobs(self):
        terminal.start_job("mine","tab1","sleep 100")
        terminal.start_job("theirs","tab2","sleep 100")
        session=_FakeSession()
        terminal._sessions["tab1"]=session
        self.assertTrue(terminal.close_session("tab1"))
        self.assertTrue(session.closed)
        self.assertEqual("orphaned",terminal.get_job("mine")["state"])
        self.assertEqual("running",terminal.get_job("theirs")["state"])
    def test_reap_with_a_session_id_keeps_other_sessions(self):
        terminal.start_job("x","tab1","sleep 1")
        terminal.start_job("y","tab2","sleep 1")
        self.assertEqual(1,terminal.reap_running_jobs("tab1"))
        self.assertEqual("running",terminal.get_job("y")["state"])
        self.assertEqual(1,terminal.reap_running_jobs())
if __name__=="__main__":
    unittest.main()
