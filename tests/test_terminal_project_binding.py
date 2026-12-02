import os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
from Cores.Services import commands_service as commands
from Cores.Services import chain_history as history
from Cores.Services import flow_store
from Cores.Bridge import mini_terminal_api as mini
import Cores.Services.projects as projects_package
UID="pj_0123456789abcdef"
OTHER="pj_fedcba9876543210"
class FakeStore:
    def __init__(self,known):self.known=known;self.asked=[]
    def by_uid(self,uid):
        self.asked.append(uid)
        return self.known.get(uid)
class FakeBinding:
    def binding_state(self,uid,target_id=""):
        return {"state":"ok","project":{"uid":uid,"name":"Acme"},"target":{"target_id":target_id,"name":"web01" if target_id=="t1" else "api01"},"targets":[{"target_id":"t1","name":"web01"},{"target_id":"t2","name":"api01"}],"report":None}
def fake_session(session_id):
    sess=mock.MagicMock(spec=terminal.TerminalSession)
    sess.id=session_id
    sess.shell_id="bash"
    sess.label="BASH 1"
    sess.label_auto=True
    sess.elevated=False
    sess.raw=False
    sess.cols=80
    sess.rows=24
    sess.backend="pipe"
    sess._master_fd=None
    sess.alive.return_value=True
    for field in ("project_uid","project_target_id","project_target_name","project_name","project_color"):setattr(sess,field,"")
    return sess
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.store=FakeStore({UID:{"uid":UID,"name":"Acme external","color":"green","default_target_id":"t1"},OTHER:{"uid":OTHER,"name":"Beta","color":"violet","default_target_id":""}})
        self.patches=[mock.patch.object(projects_package,"store",self.store,create=True),mock.patch.object(projects_package,"binding",FakeBinding(),create=True),mock.patch.dict(sys.modules,{"Cores.Services.projects.store":self.store,"Cores.Services.projects.binding":FakeBinding()}),mock.patch.object(terminal,"audit_command",lambda *arguments,**keywords:True),mock.patch.object(terminal.threading,"Thread")]
        for patch in self.patches:patch.start()
        self.sessions={"s1":fake_session("s1"),"s2":fake_session("s2")}
        self.session_patch=mock.patch.dict(terminal._sessions,self.sessions)
        self.session_patch.start()
    def tearDown(self):
        self.session_patch.stop()
        for patch in reversed(self.patches):patch.stop()
        self.isolated.stop()
class BindingTests(Base):
    def test_bind_checks_the_project_through_the_store(self):
        bound=terminal.bind_session("s1",UID,"t1")
        self.assertEqual([UID],self.store.asked)
        self.assertEqual({"session_id":"s1","project_uid":UID,"target_id":"t1","target_name":"web01","project_name":"Acme external","project_color":"green"},bound)
    def test_bind_without_a_target_uses_the_default_target(self):
        self.assertEqual("t1",terminal.bind_session("s1",UID)["target_id"])
    def test_bind_refuses_an_unknown_or_malformed_project(self):
        with self.assertRaises(ValueError):terminal.bind_session("s1","pj_aaaaaaaaaaaaaaaa")
        with self.assertRaises(ValueError):terminal.bind_session("s1","not-a-uid")
        with self.assertRaises(ValueError):terminal.bind_session("nope",UID)
        self.assertIsNone(terminal.session_binding("s1"))
    def test_unbind_clears_the_binding(self):
        terminal.bind_session("s1",UID,"t2")
        self.assertEqual({"session_id":"s1","project_uid":"","target_id":""},terminal.unbind_session("s1"))
        self.assertIsNone(terminal.session_binding("s1"))
    def test_shared_sessions_carry_the_binding(self):
        terminal.bind_session("s1",UID,"t1")
        rows={row["session_id"]:row for row in terminal.shared_sessions()}
        self.assertEqual((UID,"Acme external","green","t1","web01"),tuple(rows["s1"][key] for key in ("project_uid","project_name","project_color","project_target_id","project_target_name")))
        self.assertEqual("",rows["s2"]["project_uid"])
    def test_mini_info_carries_the_binding(self):
        terminal.bind_session("s1",UID,"t1")
        api=mini.MiniTerminalAPI(mock.MagicMock())
        info=api._info("s1")
        self.assertEqual((UID,"Acme external","web01"),(info["project_uid"],info["project_name"],info["project_target_name"]))
        self.assertEqual("",api._info("s2")["project_uid"])
class StampingTests(Base):
    def test_a_tab_job_in_a_bound_session_is_stamped(self):
        terminal.bind_session("s1",UID,"t1")
        job=terminal.start_job("jb1","s1","nmap 10.0.0.5")
        self.assertEqual(UID,job["project_uid"])
        self.assertEqual({"target_id":"t1","name":"web01"},job["profile"])
        self.assertEqual(UID,terminal.job_project("jb1"))
    def test_a_job_in_an_unbound_session_has_no_project(self):
        job=terminal.start_job("ju1","s2","whoami")
        self.assertEqual("",job["project_uid"])
        self.assertIsNone(job["profile"])
        self.assertEqual("",terminal.job_project("ju1"))
        self.assertEqual("",terminal.job_project("missing"))
    def test_a_mini_window_run_is_stamped_through_the_session(self):
        terminal.bind_session("s1",UID,"t1")
        api=mini.MiniTerminalAPI(mock.MagicMock())
        line="id ;printf '__LOYA_JOB__%s|%s|%s__END__\\n' 'jm1' \"$?\" \"$PWD\"\n"
        with mock.patch.object(terminal,"session_alive",return_value=True),mock.patch.object(terminal,"write_input",return_value=True):api.run("s1","jm1","id",line)
        self.assertEqual(UID,terminal.get_job("jm1")["project_uid"])
    def test_batch_jobs_take_the_project(self):
        started=terminal.start_batch(terminal.list_shells()[0]["id"],[{"command":"echo a"},{"command":"echo b"}],project_uid=UID)
        self.assertEqual([UID,UID],[terminal.get_job(key)["project_uid"] for key in started["job_keys"]])
        plain=terminal.start_batch(terminal.list_shells()[0]["id"],[{"command":"echo c"}])
        self.assertEqual("",terminal.get_job(plain["job_keys"][0])["project_uid"])
    def test_a_malformed_project_uid_is_not_stored(self):
        started=terminal.start_batch(terminal.list_shells()[0]["id"],[{"command":"echo a"}],project_uid="x' OR 1=1")
        self.assertEqual("",terminal.get_job(started["job_keys"][0])["project_uid"])
    def test_chain_steps_and_record_take_the_project(self):
        with mock.patch.object(terminal,"_chain_record",wraps=terminal._chain_record) as record:
            started=terminal.start_chain(terminal.list_shells()[0]["id"],[{"command":"echo a"},{"command":"echo b"}],"stop","playbook","Recon",project_uid=UID)
        self.assertEqual(UID,started["project_uid"])
        self.assertEqual([UID,UID],[terminal.get_job(key)["project_uid"] for key in started["job_keys"]])
        self.assertEqual(UID,record.call_args.args[-1])
        built=terminal._chain_record("chainx","playbook","Recon",None,None,None,None,None,UID)
        self.assertEqual(UID,built["project_uid"])
    def test_list_jobs_filters_on_the_project(self):
        terminal.bind_session("s1",UID,"t1")
        terminal.bind_session("s2",OTHER,"")
        terminal.start_job("jf1","s1","one")
        terminal.start_job("jf2","s2","two")
        terminal.start_job("jf3","s1","three")
        self.assertEqual(["jf3","jf1"],[job["job_key"] for job in terminal.list_jobs(project_uid=UID)])
        self.assertEqual(["jf2"],[job["job_key"] for job in terminal.list_jobs(None,200,OTHER)])
        self.assertEqual([],terminal.list_jobs(project_uid="bad"))
        self.assertEqual(3,len(terminal.list_jobs()))
    def test_command_runs_take_the_project(self):
        commands.log_command_run(None,"commands","whoami",{},"",UID)
        commands.log_command_run(None,"commands","id",{},"","garbage")
        from Cores import common_db
        con=common_db.connect(common_db.db_path(),timeout=5)
        try:rows=con.execute("SELECT text,project_uid FROM CommandRuns ORDER BY id").fetchall()
        finally:con.close()
        self.assertEqual([("whoami",UID),("id",None)],[tuple(row) for row in rows])
class PersistenceTests(Base):
    def test_cleaners_keep_the_two_fields(self):
        saved=terminal._clean_saved_session({"name":"Acme recon","shell_id":"bash","project_uid":UID,"project_target_id":"t2"})
        closed=terminal._clean_closed_session({"name":"Old","shell_id":"bash","project_uid":UID,"project_target_id":"t1"})
        workspace=terminal.clean_workspace({"layout":"cols2","panes":[{"name":"A","shell_id":"bash","project_uid":UID,"project_target_id":"t1"},{"name":"B","shell_id":"bash"}]})
        self.assertEqual((UID,"t2"),(saved["project_uid"],saved["project_target_id"]))
        self.assertEqual((UID,"t1"),(closed["project_uid"],closed["project_target_id"]))
        self.assertEqual((UID,"t1"),(workspace["panes"][0]["project_uid"],workspace["panes"][0]["project_target_id"]))
        self.assertNotIn("project_uid",workspace["panes"][1])
    def test_unbound_entries_look_as_before(self):
        saved=terminal._clean_saved_session({"name":"Plain","shell_id":"bash"})
        self.assertNotIn("project_uid",saved)
        self.assertNotIn("project_uid",terminal._clean_closed_session({"name":"Plain"}))
        self.assertNotIn("project_uid",terminal._clean_saved_session({"name":"Bad","project_uid":"x"}))
    def test_saved_sessions_round_trip_the_binding(self):
        state=terminal.save_saved_session({"name":"Acme recon","shell_id":"bash","project_uid":UID,"project_target_id":"t1"})
        self.assertEqual(UID,state["saved"][0]["project_uid"])
        self.assertEqual(UID,terminal.sessions_state()["saved"][0]["project_uid"])
class ChainHistoryTests(Base):
    def run_status(self,run_id,project_uid):
        status={"run_id":run_id,"playbook_id":None,"name":"Recon","mode":"run","state":"done","reason":"","source":"manual","target":"web01","started_at":"2026-11-20T10:00:0"+run_id[-1]+"+00:00","ended_at":"2026-11-20T10:00:09+00:00","nodes":{},"events":[],"edges_taken":[],"kind":"linear"}
        if project_uid:status["project_uid"]=project_uid
        flow_store.save_run(status)
    def test_list_runs_filters_on_the_project_and_reports_it(self):
        self.run_status("chain1",UID)
        self.run_status("chain2",OTHER)
        self.run_status("chain3","")
        mine=history.list_runs({"project_uid":UID})
        self.assertEqual(["chain1"],[item["run_id"] for item in mine["items"]])
        self.assertEqual(UID,mine["items"][0]["project_uid"])
        self.assertEqual(3,history.list_runs({})["total"])
        self.assertEqual("",[item for item in history.list_runs({})["items"] if item["run_id"]=="chain3"][0]["project_uid"])
        self.assertEqual(0,history.list_runs({"project_uid":"bad"})["total"])
if __name__=="__main__":
    unittest.main()
