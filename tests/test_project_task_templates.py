import json,os,re,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import reports_service
from Cores.Services.projects import model,store,templates,transfer
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def project(self,name="Acme external 2026",**fields):return store.create(dict({"name":name,"client":"Acme Ltd","start_date":"2026-12-01","end_date":"2026-12-12"},**fields))
class BuiltinShapeTests(unittest.TestCase):
    def test_json_shape(self):
        with open(templates.BUILTIN_PATH,encoding="utf-8") as handle:raw=handle.read()
        self.assertNotIn("\r",raw);self.assertFalse(any(chr(code) in raw for code in (8211,8212)))
        data=json.loads(raw)
        ids=[item["id"] for item in data["templates"]]
        self.assertEqual(["external","internal","web","ad","wireless","retest"],ids)
        for item in data["templates"]:
            tasks=item["tasks"]
            self.assertTrue(25<=len(tasks)<=45,(item["id"],len(tasks)))
            self.assertEqual(len(tasks),len({task["key"] for task in tasks}),item["id"])
            self.assertEqual(set(model.PHASES),{task["phase"] for task in tasks},item["id"])
            for task in tasks:
                self.assertTrue(task["title"] and len(task["title"])<=model.TASK_TITLE_MAX)
                self.assertTrue(task["hint"],task["key"])
                self.assertRegex(task["hint"],r"PTES|NIST|OWASP|OSSTMM|MITRE")
                self.assertEqual(task["due"],templates.normalize_due_rule(task["due"]))
    def test_due_rules(self):
        self.assertEqual("2026-12-03",templates.due_date("start+2","2026-12-01","2026-12-12"))
        self.assertEqual("2026-11-29",templates.due_date("start-2","2026-12-01",""))
        self.assertEqual("2026-12-10",templates.due_date("end-2","2026-12-01","2026-12-12"))
        self.assertEqual("2026-12-12",templates.due_date("end","","2026-12-12"))
        self.assertEqual("",templates.due_date("end","2026-12-01",""))
        self.assertRaises(ValueError,templates.normalize_due_rule,"tomorrow")
class ApplyTests(Base):
    def test_preview_apply_is_idempotent_and_dates_follow_rules(self):
        project=self.project()
        preview=templates.preview(project["id"],"builtin:external")
        self.assertEqual(31,preview["new"]);self.assertEqual("pre_engagement",preview["phases"][0]["phase"])
        first=preview["phases"][0]["tasks"][0]
        self.assertEqual(("start-2","2026-11-29",False),(first["due"],first["due_date"],first["applied"]))
        keys=[task["key"] for task in preview["phases"][0]["tasks"]][:3]
        result=templates.apply(project["id"],"builtin:external",keys)
        self.assertEqual(3,result["added"])
        again=templates.apply(project["id"],"external",keys)
        self.assertEqual(0,again["added"])
        rest=templates.apply(project["id"],"builtin:external")
        self.assertEqual(28,rest["added"])
        tasks=store.tasks(project["id"])
        self.assertEqual(31,len(tasks))
        self.assertTrue(all(task["template_uid"]=="builtin:external" and task["phase"] for task in tasks))
        self.assertEqual(31,templates.preview(project["id"],"builtin:external")["applied"])
        with store.connection() as con:count=con.execute("SELECT COUNT(*) FROM ProjectEvents WHERE project_id=? AND kind='template_applied'",(project["id"],)).fetchone()[0]
        self.assertEqual(2,count)
    def test_task_limit_and_archived(self):
        project=self.project()
        with store.connection() as con:
            for position in range(model.TASKS_MAX-5):con.execute("INSERT INTO ProjectTasks(project_id,title,position,created_at) VALUES(?,?,?,?)",(project["id"],f"t{position}",position,"2026-12-01"))
        self.assertRaises(ValueError,templates.apply,project["id"],"builtin:retest")
        self.assertEqual(5,templates.apply(project["id"],"builtin:retest",["rt-01","rt-02","rt-03","rt-04","rt-05"])["added"])
    def test_overview_groups_by_phase_with_hints(self):
        project=self.project()
        templates.apply(project["id"],"builtin:web",["web-01","web-05","web-06"])
        task=[item for item in store.tasks(project["id"]) if item["template_task"]=="web-05"][0]
        store.task_update(task["id"],{"done":True})
        from Cores.Services.projects import overview
        data=overview.overview(project["id"])
        self.assertEqual([("pre_engagement",0,1),("recon",1,2)],[(group["phase"],group["done"],group["total"]) for group in data["tasks_phases"]])
        self.assertTrue(all(task["hint"] for task in data["tasks_open"]))
        manual=store.task_add(project["id"],"Call the client","","Reporting")
        self.assertEqual("reporting",manual["phase"])
class UserTemplateTests(Base):
    def test_save_update_rename_delete(self):
        project=self.project()
        templates.apply(project["id"],"builtin:retest",["rt-01","rt-12"])
        store.task_add(project["id"],"Own check","2026-12-04","recon")
        saved=templates.save_from_project(project["id"],"Acme retest","Our list")
        self.assertFalse(saved["builtin"]);self.assertEqual(3,saved["count"])
        full=templates.get_template(saved["uid"])
        own=[task for task in full["tasks"] if task["title"]=="Own check"][0]
        self.assertEqual("start+3",own["due"])
        self.assertTrue([task for task in full["tasks"] if task["key"]=="rt-12"][0]["hint"])
        self.assertRaises(ValueError,templates.create,"Acme retest",[{"title":"x"}])
        self.assertRaises(ValueError,templates.create,"Retest",[{"title":"x"}])
        updated=templates.update(saved["uid"],{"name":"Acme retest v2","tasks":[{"title":"Only one","phase":"recon","due":"end"}]})
        self.assertEqual(("Acme retest v2",1),(updated["name"],len(updated["tasks"])))
        self.assertIn("Acme retest v2",[item["name"] for item in templates.list_templates()])
        self.assertRaises(ValueError,templates.update,"builtin:web",{"name":"x"})
        self.assertRaises(ValueError,templates.delete,"builtin:web")
        other=self.project("Beta")
        self.assertEqual(1,templates.apply(other["id"],saved["uid"])["added"])
        self.assertTrue(templates.delete(saved["uid"]))
        self.assertRaises(ValueError,templates.get_template,saved["uid"])
    def test_suggestion_from_report_template(self):
        project=self.project()
        self.assertIsNone(templates.suggestion(project["id"]))
        report=reports_service.create_report({"title":"Acme internal","template_id":"internal_network"})
        store.link(project["id"],[{"kind":"report","ref":report["uid"]}])
        found=templates.suggestion(project["id"])
        self.assertEqual("builtin:internal",found["template"]["uid"])
        templates.apply(project["id"],found["template"]["uid"],["int-01"])
        self.assertIsNone(templates.suggestion(project["id"]))
    def test_transfer_round_trip_keeps_phase_and_template_refs(self):
        project=self.project()
        templates.apply(project["id"],"builtin:ad",["ad-01","ad-05"])
        store.task_add(project["id"],"Own task","","exploitation")
        saved=templates.save_from_project(project["id"],"Acme AD")
        other=self.project("Beta")
        templates.apply(other["id"],saved["uid"],["ad-01"])
        document=transfer.export_document(other["id"])
        self.assertEqual("pre_engagement",document["tasks"][0]["phase"])
        self.assertEqual([saved["uid"]],[item["uid"] for item in document["task_templates"]])
        templates.delete(saved["uid"])
        store.delete(other["id"])
        preview=transfer.import_preview(json.dumps(document))
        result=transfer.import_apply(preview["token"])
        tasks=store.tasks(result["project_id"])
        self.assertEqual([("pre_engagement",saved["uid"],"ad-01")],[(task["phase"],task["template_uid"],task["template_task"]) for task in tasks])
        self.assertEqual("Acme AD",templates.get_template(saved["uid"])["name"])
if __name__=="__main__":unittest.main()
