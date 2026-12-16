import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import projects_api
from Cores.Services.projects import blueprints,store
from Cores.Services.scope import store as scope_store
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        blueprints.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        blueprints.forget()
        common_db.set_locked(False)
        self.iso.stop()
    def source(self):
        project=store.create({"name":"Acme external 2026","client":"Acme Ltd","code":"ACME-7","start_date":"2026-03-02","end_date":"2026-03-16","color":"teal","scope_note":"SECRET-SCOPE-NOTE","description":"SECRET-DESCRIPTION","contacts":[{"name":"SECRET-CONTACT","email":"ciso@acme.example"}]})
        store.task_add(project["id"],"Kick off call","2026-03-02","pre_engagement")
        store.task_add(project["id"],"Scan the perimeter","2026-03-05","scanning")
        store.task_add(project["id"],"Write the report","","reporting")
        scope_store.save("project",project["uid"],{"rules":[{"mode":"include","type":"cidr","value":"203.0.113.0/24","note":"SECRET-RULE-NOTE"}],"windows":[{"days":["mon","tue"],"start_time":"09:00","end_time":"17:00","valid_from":"2026-03-02","valid_to":"2026-03-16","note":"SECRET-WINDOW-NOTE"}],"settings":{"enforcement":"block","check_typed":True}})
        with store.connection() as con:
            con.execute("INSERT INTO Reports(uid,title,status,template_id,meta,created_at,updated_at) VALUES('rp_9','SECRET-REPORT-TITLE','draft','web_app','{}','x','x')")
            con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,'report','rp_9','SECRET-REPORT-TITLE',0,'x','user')",(project["id"],))
            con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,'chain','987654','Perimeter sweep',1,'x','user')",(project["id"],))
            con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,'target','t-secret','SECRET-TARGET',2,'x','user')",(project["id"],))
            con.commit()
        return project
    def stored(self,uid):
        with blueprints.connection() as con:return con.execute("SELECT name,description,data FROM ProjectBlueprints WHERE uid=?",(uid,)).fetchone()
class SaveTests(Base):
    def test_save_keeps_structure_only(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"  External   network  ","For perimeter work")
        self.assertEqual("External network",saved["name"]);self.assertRegex(saved["uid"],r"^pb_[0-9a-f]{16}$")
        self.assertEqual({"tasks":3,"chains":1,"scope_rules":0,"windows":1},saved["counts"])
        self.assertEqual([{"title":"Kick off call","phase":"pre_engagement","due":"start"},{"title":"Scan the perimeter","phase":"scanning","due":"start+3"},{"title":"Write the report","phase":"reporting","due":""}],saved["data"]["tasks"])
        self.assertEqual("web_app",saved["report_template"]);self.assertEqual(14,saved["duration_days"]);self.assertEqual("teal",saved["color"])
        self.assertEqual({"settings":{"enforcement":"block","check_typed":True},"windows":[{"days":["mon","tue"],"start_time":"09:00","end_time":"17:00","tz":"local"}],"rules":[],"has_settings":True},saved["data"]["scope"])
        text=" ".join(str(part) for part in self.stored(saved["uid"]))
        for secret in ("Acme","ACME-7","SECRET","203.0.113","acme.example","t-secret","rp_9",project["uid"],"2026-03"):self.assertNotIn(secret,text,secret)
    def test_scope_rules_are_copied_only_when_asked(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"With rules","",{"include_scope_rules":True})
        self.assertTrue(saved["holds_scope_rules"]);self.assertEqual("203.0.113.0/24",saved["data"]["scope"]["rules"][0]["value"])
        self.assertFalse(blueprints.save_from_project(project["id"],"Truthy is not enough","",{"include_scope_rules":"yes"})["holds_scope_rules"])
    def test_names_are_needed_and_unique(self):
        project=self.source()
        blueprints.save_from_project(project["id"],"Web")
        with self.assertRaises(ValueError):blueprints.save_from_project(project["id"],"web")
        with self.assertRaises(ValueError):blueprints.save_from_project(project["id"],"   ")
        with self.assertRaises(ValueError):blueprints.save_from_project(999999,"Other")
    def test_list_update_delete(self):
        project=self.source()
        first=blueprints.save_from_project(project["id"],"Zeta");blueprints.save_from_project(project["id"],"alpha")
        self.assertEqual(["alpha","Zeta"],[item["name"] for item in blueprints.list_blueprints()]);self.assertNotIn("data",blueprints.list_blueprints()[0])
        self.assertEqual("Renamed",blueprints.update(first["uid"],{"name":"Renamed","description":"New text"})["name"])
        with self.assertRaises(ValueError):blueprints.update(first["uid"],{"name":"ALPHA"})
        self.assertTrue(blueprints.delete(first["uid"])["deleted"])
        with self.assertRaises(ValueError):blueprints.get(first["uid"])
        with self.assertRaises(ValueError):blueprints.delete("pb_' OR 1=1")
    def test_stored_data_is_cleaned_on_read(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"Tampered")
        with blueprints.connection() as con:
            con.execute("UPDATE ProjectBlueprints SET data=? WHERE uid=?",(json.dumps({"color":"<img>","tasks":[{"title":""},{"title":"Fine","phase":"nope","due":"whenever"},7],"chains":"x","report_template":"web app<script>","scope":{"windows":[{"days":"mon"}]},"duration_days":"long"}),saved["uid"]));con.commit()
        data=blueprints.get(saved["uid"])["data"]
        self.assertEqual("blue",data["color"]);self.assertEqual([{"title":"Fine","phase":"nope","due":""}],data["tasks"]);self.assertEqual([],data["chains"]);self.assertEqual("webappscript",data["report_template"]);self.assertEqual(0,data["duration_days"])
class CreateTests(Base):
    def test_new_project_from_a_template(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"External network")
        made=blueprints.create_project(saved["uid"],{"name":"Beta external","client":"Beta GmbH","start_date":"2026-06-01"})
        fresh=made["project"]
        self.assertEqual(("Beta external","Beta GmbH","planned","teal","2026-06-01","2026-06-15"),(fresh["name"],fresh["client"],fresh["status"],fresh["color"],fresh["start_date"],fresh["end_date"]))
        self.assertNotEqual(project["uid"],fresh["uid"])
        self.assertEqual([("Kick off call","pre_engagement","2026-06-01",False),("Scan the perimeter","scanning","2026-06-04",False),("Write the report","reporting","",False)],[(task["title"],task["phase"],task["due"],task["done"]) for task in store.tasks(fresh["id"])])
        self.assertEqual(3,made["tasks_added"]);self.assertEqual("web_app",made["report_template"]);self.assertTrue(made["scope_applied"])
        self.assertEqual(0,made["chains_linked"]);self.assertEqual(["Perimeter sweep"],made["chains_missing"])
        scope=scope_store.get("project",fresh["uid"])
        self.assertEqual([],scope["rules"]);self.assertEqual("block",scope["settings"]["enforcement"])
        self.assertEqual([(["mon","tue"],"09:00","17:00","","","")],[(window["days"],window["start_time"],window["end_time"],window["valid_from"],window["valid_to"],window["note"]) for window in scope["windows"]])
        self.assertEqual({"report_template":"web_app"},blueprints.report_choice(fresh["id"]));self.assertEqual({"report_template":""},blueprints.report_choice(project["id"]))
        self.assertEqual([],store.links(fresh["id"],"target"));self.assertEqual("",fresh["scope_note"]);self.assertEqual([],fresh["contacts"])
    def test_scope_rules_follow_when_the_template_holds_them(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"Same client","",{"include_scope_rules":True})
        made=blueprints.create_project(saved["uid"],{"name":"Acme retest"})
        self.assertEqual(["203.0.113.0/24"],[rule["value"] for rule in scope_store.get("project",made["project"]["uid"])["rules"]])
    def test_a_project_needs_a_name_and_a_known_template(self):
        project=self.source()
        saved=blueprints.save_from_project(project["id"],"External network")
        with self.assertRaises(ValueError):blueprints.create_project(saved["uid"],{"name":""})
        with self.assertRaises(ValueError):blueprints.create_project(saved["uid"],{"name":"Acme external 2026"})
        with self.assertRaises(ValueError):blueprints.create_project("pb_0000000000000000",{"name":"X"})
        self.assertEqual(1,len(store.list_projects()))
class BridgeTests(Base):
    def test_bridge_round_trip(self):
        api=projects_api.ProjectsAPI()
        project=self.source()
        saved=api.project_template_save(project["id"],"Web app","text",{"include_scope_rules":False})
        self.assertEqual([saved["uid"]],[item["uid"] for item in api.project_templates()])
        self.assertEqual("Web app",api.project_template_get(saved["uid"])["name"])
        self.assertEqual("Web",api.project_template_update(saved["uid"],{"name":"Web"})["name"])
        made=api.project_template_create(saved["uid"],{"name":"Gamma","source":"ai"})
        self.assertEqual("web_app",api.project_template_report(made["project"]["id"])["report_template"])
        self.assertTrue(api.project_template_delete(saved["uid"])["deleted"])
if __name__=="__main__":unittest.main()
