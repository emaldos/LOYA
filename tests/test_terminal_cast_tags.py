import os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import terminal_service as terminal
class FakeSession:
    def __init__(self,session_id):
        self.id=session_id;self.shell_id="bash";self.label="bash 1";self.label_auto=True
class TagTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
    def tearDown(self):
        terminal._sessions.pop("tag1",None)
        self.iso.stop()
    def test_only_the_three_tags_are_kept(self):
        self.assertEqual(("local","lab","client"),terminal.SESSION_TAGS)
        self.assertEqual(["client","lab","local","","",""],[terminal.clean_session_tag(value) for value in (" Client ","LAB","local","prod",None,"<b>")])
    def test_saved_sessions_keep_the_tag(self):
        state=terminal.save_saved_session({"name":"Acme jump","shell_id":"bash","cwd":"/tmp","tag":"client"})
        entry=state["saved"][0]
        self.assertEqual("client",entry["tag"])
        state=terminal.save_saved_session({"id":entry["id"],"name":"Acme jump","shell_id":"bash","cwd":"/tmp","tag":"lab"})
        self.assertEqual("lab",terminal.sessions_state()["saved"][0]["tag"])
        state=terminal.save_saved_session({"name":"Plain","shell_id":"bash","tag":"root"})
        self.assertNotIn("tag",[entry for entry in state["saved"] if entry["name"]=="Plain"][0])
    def test_closed_sessions_and_the_workspace_keep_the_tag(self):
        state=terminal.remember_closed_session("",{"name":"lab box","shell_id":"bash","tag":"lab"})
        self.assertEqual("lab",state["closed"][0]["tag"])
        workspace=terminal.set_workspace({"layout":"single","panes":[{"name":"one","shell_id":"bash","tag":"client"}]})
        self.assertEqual("client",workspace["panes"][0]["tag"])
        self.assertEqual("client",terminal.sessions_state()["workspace"]["panes"][0]["tag"])
    def test_a_live_session_carries_its_tag_to_the_mini_window_fields(self):
        session=FakeSession("tag1")
        terminal._sessions["tag1"]=session
        self.assertEqual("",terminal.session_project_fields(session)["tag"])
        self.assertEqual({"session_id":"tag1","tag":"client","found":True},terminal.set_session_tag("tag1","Client"))
        self.assertEqual("client",terminal.session_project_fields(session)["tag"])
        self.assertEqual("",terminal.set_session_tag("tag1","prod")["tag"])
        self.assertFalse(terminal.set_session_tag("missing","lab")["found"])
if __name__=="__main__":unittest.main()
