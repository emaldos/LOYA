import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,shutil,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import reports_service as reports
from Cores.Services import report_export as rx
from Cores.Services.profiles import element_config
from Cores.Bridge.reports_api import ReportsAPI
VAULT="n0t-a-pw-7731"
def tv(uid,key,text="stale"):return f'<span class="rpt-tv" data-target="{uid}" data-key="{key}">{text}</span>'
class SecretTypedTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start();self.api=ReportsAPI()
        element_config.set_element("Vault Note",{"value_type":"secret"})
        with open(target_profiles.profile_targets_json_path("default"),"w",encoding="utf-8") as handle:
            json.dump([{"id":"t-web","name":"web01","status":"live","engagement_status":"in_progress","values":{"IPv4":"10.0.0.5"},"profile":{"element_values":{"Vault Note":[{"value":VAULT,"source":"manual"}]}}}],handle)
        self.rid=self.api.create({"title":"Typed secret","template_id":"web_app"})["id"]
        self.uid=self.api.target_link(self.rid,[{"target_id":"t-web","profile_id":"default"}])[0]["uid"]
    def tearDown(self):
        common_db.set_locked(False);self.isolated.stop()
    def dump_db(self):
        con=sqlite3.connect(common_db.db_path())
        try:return json.dumps(con.execute("SELECT * FROM ReportTargets").fetchall())+json.dumps(con.execute("SELECT * FROM ReportSections").fetchall())
        finally:con.close()
    def test_a_secret_typed_value_stays_out_until_allowed(self):
        link=self.api.targets_list(self.rid)[0]
        self.assertEqual(["Vault Note"],link["secret_keys"])
        self.assertEqual({"IPv4":"10.0.0.5"},link["snapshot"]["values"])
        self.assertEqual(["Vault Note"],link["snapshot"]["secret_names"])
        self.assertNotIn(VAULT,json.dumps(self.api.targets_available())+json.dumps(reports.sources("default"))+self.dump_db())
        self.assertEqual(["Vault Note"],self.api.targets_available()[0]["secret_keys"])
    def test_allow_then_withdraw(self):
        link=self.api.target_allow_secret(self.rid,self.uid,"vault note",True)[0]
        self.assertEqual(["Vault Note"],link["allowed_secret_keys"]);self.assertEqual(VAULT,link["snapshot"]["values"]["Vault Note"]);self.assertEqual([],link["secret_keys"])
        self.assertEqual(VAULT,reports.target_value([link],self.uid,"Vault Note"))
        link=self.api.target_allow_secret(self.rid,self.uid,"Vault Note",False)[0]
        self.assertEqual([],link["allowed_secret_keys"]);self.assertNotIn("Vault Note",link["snapshot"]["values"])
        self.assertIsNone(reports.target_value([link],self.uid,"Vault Note"))
        self.assertNotIn(VAULT,self.dump_db())
    def test_reference_is_withheld_after_withdraw_and_unlink(self):
        self.api.target_allow_secret(self.rid,self.uid,"Vault Note",True)
        rep=self.api.get(self.rid);scope=next(s for s in rep["sections"] if s["kind"]=="scope")
        self.api.section_update(scope["id"],{"content":"<p>"+tv(self.uid,"Vault Note")+"</p>"})
        self.assertIn(VAULT,next(s for s in self.api.get(self.rid)["sections"] if s["kind"]=="scope")["content"])
        self.api.target_allow_secret(self.rid,self.uid,"Vault Note",False)
        content=next(s for s in self.api.get(self.rid)["sections"] if s["kind"]=="scope")["content"]
        self.assertNotIn(VAULT,content);self.assertIn(reports.TV_WITHHELD,content)
        self.api.target_allow_secret(self.rid,self.uid,"Vault Note",True)
        self.api.target_unlink(self.rid,self.uid)
        self.assertNotIn(VAULT,self.dump_db())
    def test_export_honours_the_snapshot_names(self):
        report={"targets":[{"uid":"u1","name":"web01","snapshot":{"values":{"IPv4":"10.0.0.5","Vault Note":VAULT},"engagement_status":"in_progress","secret_names":["Vault Note"]},"allowed_secret_keys":[]}]}
        links=rx.report_links(report)
        self.assertNotIn("Vault Note",links[0]["values"])
        self.assertEqual(rx.TV_WITHHELD,rx.resolve_target_values(tv("u1","Vault Note"),{"u1":links[0]}))
        self.assertNotIn("Vault Note",rx.scope_columns(links))
        report["targets"][0]["allowed_secret_keys"]=["Vault Note"]
        self.assertEqual(VAULT,rx.resolve_target_values(tv("u1","Vault Note"),{l["uid"]:l for l in rx.report_links(report)}))
    def test_a_plain_name_is_still_not_protected_without_the_type(self):
        with self.assertRaisesRegex(ValueError,"not a protected"):self.api.target_allow_secret(self.rid,self.uid,"IPv4",True)
        self.assertFalse(reports.is_protected_key("Notes",[]));self.assertTrue(reports.is_protected_key("notes",["Notes"]));self.assertTrue(reports.is_protected_key("Password",[]))
if __name__=="__main__":unittest.main()
