import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import notes_service,reports_service,targets_service
from Cores.Services.projects import store,transfer
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start();self.configured=common_db.encryption_configured
        with common_db.connection() as con:common_db.ensure_schema(con)
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization",{"fields":{"company.company_name":"ACME Corp"},"element_values":{"Password":["hunter2"],"RHOST":["10.0.0.5"]}},"in_progress")
        self.assertTrue(ok,message)
        self.target=row["id"]
        self.report=reports_service.create_report({"title":"Acme external","findings":[{"title":"SQLi","severity":"high"}]})
        self.note,_count,_action=notes_service.save_note(common_db.db_path(),None,"Recon notes","Recon","<p>scan done</p>",None,"")
        self.project=store.create({"name":"Acme 2026","client":"Acme Ltd","code":"ACME-26","contacts":[{"name":"Ann","primary":True}],"target_ids":[self.target]})
        store.link(self.project["id"],[{"kind":"report","ref":self.report["uid"]},{"kind":"note","ref":str(self.note)}])
        store.task_add(self.project["id"],"Retest","2026-12-05")
    def tearDown(self):
        common_db.encryption_configured=self.configured
        self.iso.stop()
class ExportTests(Base):
    def test_links_only_by_default(self):
        document=transfer.export_document(self.project["id"])
        self.assertEqual(("loya-project",1,"LOYA NG"),(document["format"],document["version"],document["app"]))
        self.assertEqual({},document["bundle"])
        self.assertEqual({("target","ACME"),("report","Acme external"),("note","Recon notes")},{(link["kind"],link["label"]) for link in document["links"]})
        report_link=next(link for link in document["links"] if link["kind"]=="report")
        self.assertEqual({"uid":self.report["uid"],"title":"Acme external"},report_link["match"])
        self.assertEqual({"name":"Recon notes","group":"Recon"},next(link for link in document["links"] if link["kind"]=="note")["match"])
        self.assertEqual(["Retest"],[task["title"] for task in document["tasks"]])
        self.assertIn("created",[event["kind"] for event in document["events"]])
        self.assertNotIn("hunter2",json.dumps(document))
    def test_bundle_reports_profiles_and_notes_without_secrets(self):
        document=transfer.export_document(self.project["id"],{"bundle":["reports","profiles","notes"]})
        self.assertEqual("loya-report-bundle",document["bundle"]["reports"]["format"])
        self.assertEqual("loya-profiles",document["bundle"]["profiles"]["format"])
        self.assertEqual(["ACME"],[row["name"] for row in document["bundle"]["profiles"]["profiles"]])
        self.assertEqual(["Recon notes"],[row["name"] for row in document["bundle"]["notes"]])
        text=json.dumps(document)
        self.assertNotIn("hunter2",text);self.assertIn("10.0.0.5",text)
        self.assertNotIn("TargetLoot",text)
    def test_pin_required_with_encryption_on(self):
        path=os.path.join(self.dir,"acme.loyaproject")
        common_db.encryption_configured=lambda:True
        with self.assertRaises(ValueError):transfer.export_file(path,self.project["id"],{})
        self.assertFalse(os.path.exists(path))
        common_db.encryption_configured=self.configured
        result=transfer.export_file(path,self.project["id"],{})
        self.assertEqual((path,3),(result["path"],result["count"]))
        with open(path,encoding="utf-8") as handle:self.assertEqual("loya-project",json.load(handle)["format"])
class ImportTests(Base):
    def document(self,**options):return json.dumps(transfer.export_document(self.project["id"],options))
    def test_preview_matches_by_uid_and_name(self):
        text=self.document()
        preview=transfer.import_preview(text,"acme.loyaproject")
        self.assertTrue(preview["token"])
        self.assertEqual(("Acme 2026 (imported)",True),(preview["project"]["final_name"],preview["project"]["clash"]))
        self.assertEqual({"target":"found","report":"found","note":"found"},{link["kind"]:link["status"] for link in preview["links"]})
        data=json.loads(text)
        for link in data["links"]:link["ref"]="0" if link["kind"]=="note" else "unknown"+link["kind"]
        data["links"].append({"kind":"chain","ref":"55","label":"Gone chain","match":{"name":"Gone chain"}})
        preview=transfer.import_preview(data)
        self.assertEqual({"target":"found_by_name","report":"found_by_name","note":"found_by_name","chain":"missing"},{link["kind"]:link["status"] for link in preview["links"]})
        with self.assertRaisesRegex(ValueError,"not a LOYA project"):transfer.import_preview({"format":"other"})
        with self.assertRaisesRegex(ValueError,"newer"):transfer.import_preview(dict(json.loads(text),version=9))
        with self.assertRaisesRegex(ValueError,"expired"):transfer.import_apply("nope")
    def test_apply_in_the_active_workspace_from_the_bundle_with_dropped_links(self):
        data=json.loads(self.document(bundle=["reports","profiles","notes"]))
        data["links"].append({"kind":"chain","ref":"55","label":"Gone chain","match":{"name":"Gone chain"}})
        ok,_message,other=target_profiles.create_profile("Fresh")
        target_profiles.switch_profile(other)
        reports_service.delete_report(self.report["uid"]);store.delete(self.project["id"])
        preview=transfer.import_preview(data,"acme.loyaproject")
        self.assertEqual({"target":"bundle","report":"bundle","note":"found","chain":"missing"},{link["kind"]:link["status"] for link in preview["links"]})
        self.assertEqual("Acme 2026",preview["project"]["final_name"])
        result=transfer.import_apply(preview["token"])
        project=store.get(result["project_id"])
        self.assertEqual((other,"Acme 2026","Acme Ltd","ACME-26"),(project["workspace_id"],project["name"],project["client"],project["code"]))
        self.assertEqual([{"kind":"chain","label":"Gone chain","reason":"Not found"}],result["dropped"])
        self.assertEqual((1,1,0),(result["created"]["reports"],result["created"]["profiles"],result["created"]["notes"]))
        links={link["kind"]:link for link in store.links(project["id"])}
        self.assertEqual({"target","report","note"},set(links))
        self.assertTrue(all(link["state"]=="ok" for link in links.values()))
        self.assertEqual("ACME",links["target"]["label"])
        imported=targets_service.Store(other).get_target(links["target"]["ref"])
        self.assertNotIn("hunter2",json.dumps(imported))
        self.assertEqual(links["target"]["ref"],project["default_target_id"]);self.assertEqual(links["report"]["ref"],project["default_report_uid"])
        self.assertEqual(["Retest"],[task["title"] for task in store.tasks(project["id"])])
        with self.assertRaisesRegex(ValueError,"expired"):transfer.import_apply(preview["token"])
    def test_drop_decision_and_name_override(self):
        preview=transfer.import_preview(self.document())
        note_index=next(link["index"] for link in preview["links"] if link["kind"]=="note")
        result=transfer.import_apply(preview["token"],{"drop":[note_index],"name":"Copy of Acme"})
        self.assertEqual("Copy of Acme",result["project"]["name"])
        self.assertEqual(["Left out","In another project"],[item["reason"] for item in result["dropped"]])
        self.assertEqual(["target"],[link["kind"] for link in store.links(result["project_id"])])
class WorkExportTests(Base):
    def test_projects_travel_with_the_work_export_and_refs_are_remapped(self):
        from Cores.Services import work_export,work_import
        path=os.path.join(self.dir,"..",os.path.basename(self.dir)+"_work.zip")
        self.addCleanup(lambda:os.path.exists(path) and os.remove(path))
        exported=work_export.export_work_zip(path)
        self.assertEqual(1,exported["counts"]["projects"])
        self.assertEqual(1,work_import.apply(path,"merge")["skipped"]["projects"])
        store.delete(self.project["id"])
        result=work_import.apply(path,"merge")
        self.assertEqual(1,result["added"]["projects"])
        project=store.by_uid(self.project["uid"])
        links={link["kind"]:link for link in store.links(project["id"])}
        self.assertNotEqual(str(self.note),links["note"]["ref"]);self.assertEqual(("Recon notes (imported 2)","ok"),(links["note"]["label"],links["note"]["state"]))
        self.assertNotEqual(self.report["uid"],links["report"]["ref"]);self.assertEqual("ok",links["report"]["state"])
        self.assertEqual(links["report"]["ref"],project["default_report_uid"])
        self.assertEqual(["Retest"],[task["title"] for task in store.tasks(project["id"])])
if __name__=="__main__":unittest.main()
