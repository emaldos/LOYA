import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import profiles_api
from Cores.Services import targets_service
from Cores.Services.profiles import resolve
from Cores.Services.projects import elements,store
SECRET="ProjectPass-Resolve-31"
class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        ok,message,row=targets_service.Store().create_profile_target("web01","host")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        self.api=profiles_api.ProfilesAPI()
        self.api.add_element_value(self.target_id,"User_Agent","ProfileUA")
        self.api.add_element_value(self.target_id,"User_Agent","OtherUA")
        self.project=store.create({"name":"Acme external 2026","target_ids":[self.target_id]})
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def element(self,result,name):return next(item for item in result["elements"] if item["lower"]==name)
    def test_no_project_no_change(self):
        before=resolve.run_candidates(["curl -A {User_Agent}"],self.target_id)
        elements.set_value(self.project["id"],"User_Agent","ProjectUA")
        after=resolve.run_candidates(["curl -A {User_Agent}"],self.target_id)
        self.assertEqual(before["elements"],after["elements"])
        self.assertNotIn("project",after)
        self.assertEqual("choose",self.element(after,"user_agent")["state"])
    def test_project_value_is_a_preselected_candidate(self):
        elements.set_value(self.project["id"],"User_Agent","ProjectUA")
        result=resolve.run_candidates(["curl -A {User_Agent}"],self.target_id,None,self.project["uid"])
        state=self.element(result,"user_agent")
        first=state["candidates"][0]
        self.assertEqual(("project","ProjectUA","Acme external 2026"),(first["origin"],first["value"],first["project_name"]))
        self.assertEqual(("default",[first["id"]]),(state["state"],state["default_ids"]))
        self.assertEqual(3,len([item for item in state["candidates"] if item["origin"]!="choice"]))
        self.assertEqual({"uid":self.project["uid"],"name":"Acme external 2026"},result["project"])
        context=resolve.RunContext(target_id=self.target_id,strict=True,project_uid=self.project["uid"])
        self.assertEqual("ProjectUA",context.map["user_agent"])
        picked=resolve.RunContext(target_id=self.target_id,selections={"User_Agent":"OtherUA"},strict=True,project_uid=self.project["uid"])
        self.assertEqual("OtherUA",picked.map["user_agent"])
        bridged=self.api.run_candidates(["curl -A {User_Agent}"],self.target_id,self.project["uid"])
        self.assertEqual("project",self.element(bridged,"user_agent")["candidates"][0]["origin"])
    def test_same_value_merges_and_works_without_profile(self):
        elements.set_value(self.project["id"],"User_Agent","ProfileUA")
        state=self.element(resolve.run_candidates(["{User_Agent}"],self.target_id,None,self.project["uid"]),"user_agent")
        self.assertEqual(["project","direct"],[item["origin"] for item in state["candidates"] if item["origin"]!="choice"])
        self.assertEqual("direct",state["candidates"][0]["also_in"][0]["origin"])
        elements.set_value(self.project["id"],"Client_Tag","ACME-26")
        lonely=self.element(resolve.run_candidates(["echo {Client_Tag}"],"",None,self.project["uid"]),"client_tag")
        self.assertEqual(("single","ACME-26"),(lonely["state"],lonely["candidates"][0]["value"]))
    def test_secret_project_values_are_masked_and_listed(self):
        elements.set_value(self.project["id"],"Password",SECRET)
        state=self.element(resolve.run_candidates(["login -p {Password}"],self.target_id,None,self.project["uid"]),"password")
        candidate=state["candidates"][0]
        self.assertTrue(candidate["secret"]);self.assertNotEqual(SECRET,candidate["display"])
        context=resolve.RunContext(target_id=self.target_id,strict=True,project_uid=self.project["uid"])
        self.assertIn(SECRET,context.secret_values)
        self.assertEqual(SECRET,context.map["password"])
        self.assertNotIn(SECRET,resolve.RunContext(target_id=self.target_id,strict=True).secret_values)
if __name__=="__main__":unittest.main()
