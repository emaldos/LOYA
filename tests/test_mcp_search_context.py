import base64,json,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import evidence_service,loot_service,reports_service,search_service,targets_service
from Cores.Services.projects import store as project_store
from Cores.Bridge import mcp_app_tools as app
from Cores.Bridge import mcp_server
PNG=base64.b64encode(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAAABJRU5ErkJggg==")).decode()
SECRET="Oriole-Secret-55"
def call(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    if not ok:raise AssertionError(f"{_tool} failed: {result}")
    return result
def fails(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    return None if ok else str(result)
class FakeWindow:
    def __init__(self,state):self.state=state
    def evaluate_js(self,script):return json.dumps(self.state)
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        ai.revoke_session_grant()
        search_service.invalidate_search_index()
        chat._get_server()
        store=targets_service.Store()
        ok,message,row=store.create_profile_target("Tern Holdings","organization",{"fields":{"online.domains":["tern.example"],"overview.client":"Tern Holdings plc"}},"in_progress")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        self.project=project_store.create({"name":"Tern external","client":"Tern Holdings","workspace_id":project_store.active_workspace_id(),"target_ids":[self.target_id]})
        loot_service.add({"username":"svc_tern","secret":SECRET,"kind":"password","target_id":self.target_id})
    def tearDown(self):
        search_service.invalidate_search_index()
        ai.revoke_session_grant()
        self.iso.stop()
class AppContextTests(Base):
    def test_the_context_script_reads_project_profile_and_bound_tab(self):
        for name in ("projectsState","pfEd","termActiveBinding","termState.activeId"):self.assertIn(name,app._CONTEXT_JS)
    def test_context_names_the_open_project_profile_and_the_bound_tab(self):
        state={"page":"projects","project":{"id":self.project["id"],"uid":self.project["uid"],"name":"Tern external","tab":"overview"},"profile":{"id":self.target_id,"name":"Tern Holdings","section":"company"},"terminal":{"session_id":"s1","label":"kali","open":True,"project":{"uid":self.project["uid"],"name":"stale name","target_id":self.target_id,"target_name":"Tern Holdings","report_uid":""}}}
        from Cores.Bridge import api
        with mock.patch.dict(api._windows,{"main":FakeWindow(state)}):context=call("app_context")
        self.assertEqual(("projects",self.project["id"],"overview"),(context["page"],context["project"]["id"],context["project"]["tab"]))
        self.assertEqual({"target_id":self.target_id,"name":"Tern Holdings","section":"company"},context["profile"])
        self.assertEqual(("s1","kali",True),(context["terminal"]["session_id"],context["terminal"]["label"],context["terminal"]["open"]))
        bound=context["terminal"]["project"]
        self.assertEqual((self.project["id"],self.project["uid"],"Tern external",self.target_id),(bound["id"],bound["uid"],bound["name"],bound["target_id"]))
    def test_context_drops_unknown_keys_bad_ids_and_foreign_projects(self):
        clean=app.clean_context({"page":"x"*900,"evil":"<script>","project":{"id":"1; drop","name":"n"},"terminal":{"session_id":"s2","project":{"uid":"pj_0000000000000000"}},"note":{"id":"7","name":"Note"}})
        self.assertEqual(300,len(clean["page"]))
        self.assertNotIn("evil",clean);self.assertNotIn("project",clean)
        self.assertIsNone(clean["terminal"]["project"])
        self.assertEqual(7,clean["note"]["id"])
        self.assertEqual({"page":""},app.clean_context("not a dict"))
class AppSearchTests(Base):
    def test_app_search_covers_the_new_kinds_without_secrets(self):
        result=call("app_search",query="Tern")
        kinds={row["kind"] for row in result["items"]}
        self.assertTrue({"project","target"}<=kinds,kinds)
        self.assertIn("loot",{row["kind"] for row in call("app_search",query="svc_tern")["items"]})
        self.assertEqual([],call("app_search",query=SECRET)["items"])
        self.assertNotIn(SECRET,json.dumps(call("app_search",query="svc_tern")))
    def test_a_kind_without_read_permission_is_left_out(self):
        ai.set_permission_levels({"projects_read":"deny","targets_read":"ask"})
        kinds={row["kind"] for row in call("app_search",query="Tern")["items"]}
        self.assertNotIn("project",kinds);self.assertNotIn("target",kinds);self.assertNotIn("loot",kinds)
        self.assertNotIn("project",app.search_kinds());self.assertIn("tool",app.search_kinds())
class ProjectReportTests(Base):
    def test_reports_create_makes_a_project_report_with_scope_and_fill(self):
        report=call("reports_create",title="Tern report",project_id=self.project["id"],target_ids=[self.target_id],fill_from=self.target_id)
        self.assertEqual(self.project["workspace_id"],report["profile_id"])
        self.assertEqual([self.target_id],[link["target_id"] for link in report["targets"]])
        self.assertEqual("Tern external",report["meta"]["engagement"])
        self.assertIn(self.project["id"],[item["id"] for item in project_store.projects_of("report",report["uid"])])
    def test_reports_create_checks_its_project_arguments(self):
        self.assertIn("fill_from",fails("reports_create",title="R",target_ids=[self.target_id],fill_from="other") or "")
        self.assertIn("not found",(fails("reports_create",title="R",project_id=999999) or "").lower())
        plain=call("reports_create",title="Plain",target_ids=[self.target_id])
        self.assertEqual([self.target_id],[link["target_id"] for link in plain["targets"]])
        self.assertEqual([],project_store.projects_of("report",plain["uid"]))
    def test_payload_without_project_keeps_the_old_shape(self):
        self.assertEqual({"title":"T","template_id":"blank","profile_id":"","meta":{"client":"C"}},mcp_server.report_create_payload("T","","","C"))
    def test_evidence_carries_the_project(self):
        text=call("report_evidence_add_text",content="PORT 80 open",title="scan",command="nmap x",project_id=self.project["id"])
        image=call("report_evidence_add_image",name="shot.png",data_base64=PNG,title="shot",project_id=self.project["id"])
        for item in (text,image):self.assertEqual(self.project["uid"],evidence_service.get(item["id"]).get("project_uid"))
        loose=call("report_evidence_add_text",content="no project",title="loose")
        self.assertEqual("",evidence_service.get(loose["id"]).get("project_uid") or "")
        self.assertIn("not found",(fails("report_evidence_add_text",content="x",project_id=424242) or "").lower())
    def test_server_instructions_name_profiles_and_projects(self):
        instructions=chat._get_server().instructions
        for word in ("profiles (targets)","projects","this project","this tab"):self.assertIn(word,instructions)
if __name__=="__main__":unittest.main()
