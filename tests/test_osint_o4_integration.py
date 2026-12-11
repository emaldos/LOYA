import json,os,unittest
from unittest import mock
from _isolate import IsolatedData
from _osint_fixture import OsintCase,future
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import security_service
from Cores.Services.osint import erase,held,history,links,model,policy
from Cores.Services.profiles import ingest
HARVEST={"source":"theharvester","format":"theharvester","label":"theHarvester example.com","fields":{"company.business_emails":["info@example.com","someone@gmail.com"]},"records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"],"job_title":"IT Manager"}}]}}
class Base(OsintCase):
    def setUp(self):
        super().setUp()
        self.api=OsintAPI()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]}})
    def harvest(self):return ingest.commit(self.store(),self.target_id,HARVEST)
    def entity(self,type_name,label=None):return next(entity for entity in self.api.view(self.target_id)["entities"] if entity["type"]==type_name and (label is None or entity["label"]==label))
    def osint_details(self,logged,event):return [call.args[1] for call in logged.call_args_list if call.args and call.args[0]==event]
class TypedAuditTests(Base):
    def test_every_osint_event_uses_the_typed_fields(self):
        with mock.patch.object(security_service,"log_audit_event",return_value={}) as logged:
            self.harvest()
            person=self.entity("person")["ref"]
            link=self.api.link_add(self.target_id,person,"tgt:"+self.target_id,"member_of")
            self.api.link_remove(self.target_id,link["id"])
            held_id=self.api.held_list(self.target_id)["items"][0]["id"]
            self.api.review_decide(self.target_id,[held_id],"skip")
            self.api.export_csv(self.target_id,"masked")
            policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-2",future(20))
            self.api.erase(self.target_id,"Example Corp")
        self.assertEqual(["tool=theharvester; profile=%s; source=tool; counts=credential:0,held:1,records:1,values:1"%self.target_id],self.osint_details(logged,"osint_import"))
        self.assertEqual(["action=add; profile=%s; relation=member_of; count=1"%self.target_id,"action=remove; profile=%s; count=1"%self.target_id],self.osint_details(logged,"osint_link"))
        self.assertEqual(["action=skip; profile=%s; kept=0; skipped=1; reasons=personal"%self.target_id],self.osint_details(logged,"osint_review"))
        self.assertRegex(self.osint_details(logged,"osint_export")[0],r"^mode=masked; format=csv; kind=view; values=\d+$")
        self.assertTrue(self.osint_details(logged,"osint_authorize")[0].startswith("action=recorded; profile=%s; project=%s; valid_until="%(self.target_id,self.project["uid"])))
        self.assertTrue(self.osint_details(logged,"osint_erase")[0].startswith("profile=%s; counts="%self.target_id))
        text=json.dumps([call.args for call in logged.call_args_list if call.args and str(call.args[0]).startswith("osint_")])
        for value in ("Jane","jane@","gmail","Example Corp","info@","SOW-2"):self.assertNotIn(value,text)
class ReviewAndEntityTests(Base):
    def test_keep_clears_the_review_mark_of_the_record_and_its_values(self):
        self.harvest()
        person=self.entity("person")
        self.assertTrue(person["review"])
        self.api.review_decide(self.target_id,[person["ref"]],"keep")
        self.assertFalse(self.entity("person")["review"])
    def test_entities_carry_the_latest_import(self):
        summary=self.harvest()
        person=self.entity("person")
        self.assertEqual(summary["import_id"],person["import_id"])
        second=ingest.commit(self.store(),self.target_id,{"source":"theharvester","format":"theharvester","records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"work_phones":["+1 555 0199"]}}]}})
        self.assertEqual(second["import_id"],self.entity("person")["import_id"])
        self.assertIn("import_id",self.entity("domain"))
    def test_notice_acknowledgement_is_per_workspace_and_audited(self):
        self.assertFalse(self.api.view(self.target_id)["notice_acknowledged"])
        with mock.patch.object(security_service,"log_audit_event",return_value={}) as logged:
            result=self.api.notice_ack(self.workspace_id)
        self.assertTrue(result["acknowledged"])
        self.assertTrue(self.api.view(self.target_id)["notice_acknowledged"])
        self.assertEqual(1,len(self.osint_details(logged,"osint_notice_ack")))
        self.assertTrue(self.osint_details(logged,"osint_notice_ack")[0].startswith("version=1"))
        with self.assertRaises(ValueError):self.api.notice_ack("another-workspace")
        self.assertFalse(policy.notice_acknowledged("another-workspace"))
    def test_delete_checks_the_revision_records_history_and_prunes_links(self):
        self.harvest()
        person=self.entity("person")["ref"]
        self.api.link_add(self.target_id,person,"tgt:"+self.target_id,"member_of")
        with self.assertRaises(ValueError):self.api.delete(self.target_id,[person],int(self.row()["revision"])-1)
        with self.assertRaises(ValueError):self.api.delete(self.target_id,["tgt:"+self.target_id])
        result=self.api.delete(self.target_id,[person,"rec:employees:r_000000000000"],self.row()["revision"])
        self.assertEqual((1,1),(result["deleted"],result["missing"]))
        self.assertEqual([],self.records("employees"))
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
        self.assertIn("removed",{item["change"] for item in history.list_for(self.workspace_id,self.target_id)})
    def test_export_csv_file_uses_the_save_dialog(self):
        self.harvest()
        target=os.path.join(self.dir,"osint.csv")
        with self.assertRaises(ValueError):self.api.export_csv_file(self.target_id,"masked")
        self.api.bind(object())
        from Cores.Bridge import api as bridge
        with mock.patch.object(bridge,"_save_dialog",return_value=target) as dialog:result=self.api.export_csv_file(self.target_id,"masked")
        self.assertEqual("osint_Example_Corp_masked.csv",dialog.call_args.args[3])
        self.assertEqual(target,result["path"])
        with open(target,encoding="utf-8-sig") as handle:text=handle.read()
        self.assertIn("j***@example.com",text);self.assertNotIn("jane@example.com",text)
        with mock.patch.object(bridge,"_save_dialog",return_value=None):self.assertIsNone(self.api.export_csv_file(self.target_id,"full"))
        with self.assertRaises(ValueError):self.api.export_csv_file(self.target_id,"raw")
    def test_scope_is_out_of_scope_when_the_project_scope_leaves_the_profile_out(self):
        from Cores.Services.scope import store as scope_store
        self.assertNotEqual("out_of_scope",self.api.view(self.target_id)["scope"]["status"])
        scope_store.set_rules("project",self.project["uid"],[{"mode":"include","type":"domain","value":"acme.test"}])
        found=self.api.view(self.target_id)["scope"]
        self.assertEqual(("out_of_scope","project"),(found["status"],found["source"]))
        scope_store.set_rules("project",self.project["uid"],[{"mode":"include","type":"domain","value":"example.com"}])
        self.assertEqual("in_scope",self.api.view(self.target_id)["scope"]["status"])
class FormSaveTests(Base):
    def test_form_edits_write_history_and_prune_links(self):
        from Cores.Bridge.profiles_api import ProfilesAPI
        profiles=ProfilesAPI()
        self.harvest()
        person=self.entity("person")["ref"]
        self.api.link_add(self.target_id,person,"tgt:"+self.target_id,"member_of")
        record_id=person.rsplit(":",1)[1]
        before=len(history.list_for(self.workspace_id,self.target_id))
        profiles.upsert_record(self.target_id,"employees",{"job_title":"CISO"},record_id)
        changed=history.list_for(self.workspace_id,self.target_id)
        self.assertGreater(len(changed),before)
        self.assertEqual(("changed","IT Manager","CISO","manual"),(changed[0]["change"],changed[0]["old_value"],changed[0]["new_value"],changed[0]["source"]))
        profiles.remove_record(self.target_id,"employees",record_id)
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
        view=profiles.get(self.target_id)
        document=view["document"]
        document["fields"]["online.domains"]=document["fields"]["online.domains"]+[{"value":"example.org"}]
        profiles.save(self.target_id,{"document":document},view["revision"])
        self.assertIn("example.org",[item["new_value"] for item in history.list_for(self.workspace_id,self.target_id) if item["change"]=="added"])
class ReportOptionTests(unittest.TestCase):
    def test_the_report_keeps_the_personal_data_choice(self):
        from Cores.Services import reports_service as rs
        self.assertEqual("full",rs._norm_options({"osint_personal":"Full"})["osint_personal"])
        self.assertNotIn("osint_personal",rs._norm_options({"osint_personal":"raw"}))
        self.assertEqual("omitted",rs._norm_options({"osint_personal":"bad"},{"osint_personal":"omitted"})["osint_personal"])
        self.assertNotIn("osint_personal",rs._norm_options({"osint_personal":""},{"osint_personal":"omitted"}))
        self.assertNotIn("osint_personal",rs._norm_options({}))
    def test_ai_copies_of_a_report_are_never_full(self):
        from Cores.Services import report_ai,report_export
        self.assertEqual({"osint_personal":"masked"},report_ai.ai_personal_options({"options":{"osint_personal":"full"}}))
        self.assertEqual({"osint_personal":"omitted"},report_ai.ai_personal_options({"options":{"osint_personal":"omitted"}}))
        report={"id":1,"title":"R","options":{"osint_personal":"full"}}
        with mock.patch.object(report_export,"load_report",return_value=report),mock.patch.object(report_export,"build_json",return_value={"report":{},"assets":{},"evidence":[]}) as built:
            report_ai.export_text(1,"json")
        self.assertEqual({"osint_personal":"masked"},built.call_args.args[1])
        with mock.patch.object(report_export,"load_report",return_value=report),mock.patch.object(report_export,"prepare",side_effect=ValueError("stop")) as prepared:
            with self.assertRaises(ValueError):report_ai.export_text(1,"markdown")
        self.assertEqual({"osint_personal":"masked","redact":True},prepared.call_args.args[1])
class RecycleBinTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_purge_also_purges_expired_held_items(self):
        from Cores import common_db,recycle_bin
        with mock.patch.object(held,"purge_expired",return_value=2) as purged:
            recycle_bin.purge_expired()
            self.assertEqual(1,purged.call_count)
            recycle_bin.purge_expired(os.path.join(common_db.data_dir(),"other.db"))
            self.assertEqual(1,purged.call_count)
        with mock.patch.object(held,"purge_expired",side_effect=RuntimeError("boom")):self.assertEqual(0,recycle_bin.purge_expired_osint_held())
class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_osint_settings_are_validated_and_saved(self):
        from Cores.Services import settings_service as ss
        self.assertEqual(model.SETTINGS_DEFAULTS,ss.get_osint_settings())
        saved=ss.set_osint_settings({"held_days":"30","ai_personal":"pseudonymized","keep_gps":True})
        self.assertEqual((30,"pseudonymized",True),(saved["held_days"],saved["ai_personal"],saved["keep_gps"]))
        self.assertEqual(30,model.settings()["held_days"])
        api=OsintAPI()
        self.assertEqual("pseudonymized",api.settings_get()["settings"]["ai_personal"])
        self.assertEqual("omitted",api.settings_save({"report_personal":"omitted"})["settings"]["report_personal"])
        for bad in ({"held_days":0},{"held_days":61},{"held_days":True},{"retention_days_after_project":"x"},{"ai_personal":"always"},{"keep_gps":"yes"},{"colour":"red"},{},None):
            with self.assertRaises(ValueError):ss.set_osint_settings(bad)
        self.assertEqual(30,ss.get_osint_settings()["held_days"])
if __name__=="__main__":unittest.main()
