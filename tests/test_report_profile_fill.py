import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,sqlite3,unittest
from unittest import mock
from Cores import common_db,target_profiles
from Cores.Services import report_profile_fill as fill
from Cores.Services import report_export as export
from Cores.Services import reports_service as reports
from Cores.Services.profiles import catalog
from test_report_project import ProjectBase,acme_rows,entry
LOOT_SECRET="LootPassw0rd-Zeta"
def finding_record(record_id,title,severity="High",report_link="",**fields):
    out={"title":entry(title),"severity":entry(severity),"business_impact":entry("Customer data exposed.\nSecond line."),"corrective_action":entry("Patch the server."),"affected_hosts":[entry("r_aaaaaaaaaaaa")]}
    if report_link:out["report_link"]=entry(report_link)
    out.update(fields)
    return {"id":record_id,"fields":out}
class FillBase(ProjectBase):
    def read(self,pid):
        with open(target_profiles.profile_targets_json_path(pid),encoding="utf-8") as handle:return json.load(handle)
class MappingTests(FillBase):
    def test_project_values_win_over_profile_values(self):
        out=fill.proposals({"overview.client":"Profile Client","company.legal_name":"Acme Ltd","scope.assessment_name":"Profile assessment","scope.start_date":"2026-01-01"},self.project,[])
        self.assertEqual(("Acme Corp","Project"),out["client"])
        self.assertEqual(("Acme external 2026","Project"),out["engagement"])
        self.assertEqual("2026-12-01",out["start_date"][0])
        self.assertEqual(("Jane Roe, jane@acme.test","Project"),out["client_contact"])
    def test_profile_sources_in_order_without_a_project(self):
        out=fill.proposals({"company.legal_name":"Acme Ltd","company.company_name":"Acme","company.security_contact":"sec@acme.test","scope.assessment_name":"External"},None,[])
        self.assertEqual("Acme Ltd",out["client"][0])
        self.assertEqual("sec@acme.test",out["client_contact"][0])
        self.assertEqual("External",out["engagement"][0])
        self.assertEqual(("",""),out["project_code"])
        out=fill.proposals({"overview.client":"Overview Client","company.legal_name":"Acme Ltd"},None,[])
        self.assertEqual("Overview Client",out["client"][0])
        self.assertEqual("Acme",fill.proposals({"company.company_name":"Acme"},None,[])["client"][0])
    def test_scope_in_starts_with_linked_targets_then_profile_lists_deduplicated(self):
        fields={"scope.included_ranges":"10.0.0.0/24","scope.included_domains":"acme.test\nweb01","scope.included_urls":"https://shop.acme.test","scope.included_hosts":"web01.acme.test","scope.included_applications":"Shop"}
        out=fill.proposals(fields,None,[{"name":"web01","values":{"IPv4":"10.0.0.5"}},{"name":"api01","values":{}}])
        self.assertEqual(["web01: 10.0.0.5","api01","10.0.0.0/24","acme.test","web01","https://shop.acme.test","web01.acme.test","Shop"],out["scope_in"][0])
    def test_text_fields_read_profile_data_only(self):
        fields=fill.profile_text_fields("default","t-web")
        self.assertEqual("Acme Ltd",fields["company.legal_name"])
        self.assertEqual("10.0.0.0/24",fields["scope.included_ranges"])
        self.assertEqual("web01.acme.test",fields["scope.included_hosts"])
        self.assertTrue(all(path.split(".")[0] in fill.ALLOWED_SECTIONS for path in fields))
        self.assertNotIn("ElementSecret-42",json.dumps(fields))
        self.assertNotIn("Sup3r-Secret",json.dumps(fields))
        self.assertEqual({},fill.profile_text_fields("default","nope"))
        self.assertEqual({},fill.profile_text_fields("no-such-workspace","t-web"))
    def test_secret_looking_paths_are_skipped(self):
        self.assertFalse(fill.allowed_path("company.api_key"))
        self.assertFalse(fill.allowed_path("scope.login_user"))
        self.assertFalse(fill.allowed_path("employees.full_name"))
        self.assertTrue(fill.allowed_path("company.legal_name"))
        spec={"id":"admin_password","label":"Admin password","type":"text","section":"company","path":"company.admin_password","repeatable":False}
        rows=acme_rows();rows[0]["profile"]["fields"]["company.admin_password"]=entry("Hunter2-Profile")
        self.write("default",rows)
        with mock.patch.object(catalog,"fields",lambda:[spec]+[f for f in catalog._state()["fields"].values()]):
            fields=fill.profile_text_fields("default","t-web")
        self.assertNotIn("company.admin_password",fields)
        self.assertNotIn("Hunter2-Profile",json.dumps(fields))
        self.assertEqual({},reports._norm_profile_fields({"company.admin_password":"x"}))
    def test_masked_entries_and_non_text_values_are_ignored(self):
        rows=acme_rows();rows[0]["profile"]["fields"]["company.industry"]=dict(entry("Masked"),masked=True);rows[0]["profile"]["fields"]["company.headquarters"]=entry({"nested":"x"})
        self.write("default",rows)
        fields=fill.profile_text_fields("default","t-web")
        self.assertNotIn("company.industry",fields);self.assertNotIn("company.headquarters",fields)
class PreviewApplyTests(FillBase):
    def setUp(self):
        super().setUp()
        self.rep=self.create(meta={"client":"Different Client"})
        con=sqlite3.connect(common_db.db_path())
        try:
            con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,created_at,updated_at) VALUES('default','t-web','password','admin',?,'2026-01-01','2026-01-01')",(LOOT_SECRET,))
            con.commit()
        finally:con.close()
    def test_preview_rows_ticks_and_hidden_equal_rows(self):
        preview=self.api.profile_fill_preview(self.rep["id"],"t-web")
        rows={row["key"]:row for row in preview["rows"]}
        self.assertNotIn("engagement",rows)
        self.assertFalse(rows["client"]["ticked"]);self.assertEqual("Acme Corp",rows["client"]["proposed"]);self.assertEqual("Different Client",rows["client"]["current"])
        self.assertTrue(rows["authorization_reference"]["ticked"])
        self.assertEqual("Profile: Authorization reference",rows["authorization_reference"]["source"])
        self.assertEqual({"target_id":"t-web","name":"web01"},preview["target"])
        self.assertEqual("Acme Ltd",preview["profile_fields"]["company.legal_name"])
        self.assertEqual(self.project["uid"],preview["project"]["uid"])
        dump=json.dumps(preview)
        for secret in (LOOT_SECRET,"ElementSecret-42","Sup3r-Secret"):self.assertNotIn(secret,dump)
    def test_apply_writes_ticked_rows_and_snapshots_once(self):
        report=self.api.profile_fill_apply(self.rep["id"],"t-web",["client","authorization_reference"])
        meta=report["meta"]
        self.assertEqual("Acme Corp",meta["client"]);self.assertEqual("SOW-77",meta["authorization_reference"])
        self.assertEqual("",meta["emergency_contact"])
        self.assertEqual("Acme Ltd",meta["profile_fields"]["company.legal_name"])
        self.assertEqual("web01",meta["profile_source"]["name"])
        self.assertEqual(self.project["uid"],meta["project"]["uid"])
        dump=json.dumps(meta)
        for secret in (LOOT_SECRET,"ElementSecret-42","Sup3r-Secret"):self.assertNotIn(secret,dump)
    def test_target_outside_the_workspace_is_refused(self):
        with self.assertRaisesRegex(ValueError,"not in this report's workspace"):self.api.profile_fill_preview(self.rep["id"],"nope")
    def test_approved_scope_is_exported_before_scope_in(self):
        self.api.profile_fill_apply(self.rep["id"],"t-web",["approved_scope"])
        text=export.build_html(self.api.get(self.rep["id"]))
        self.assertIn("External perimeter only.",text)
        self.assertLess(text.index("Approved scope"),text.index("In scope"))
class ProfileFindingTests(FillBase):
    def setUp(self):
        super().setUp()
        self.rep=self.create()
        rows=acme_rows()
        rows[0]["profile"]["records"]["findings"]=[finding_record("r_f00000000001","Outdated nginx"),finding_record("r_f00000000002","Linked elsewhere",report_link="report:999/finding:1"),finding_record("r_f00000000003","Linked here","Critical",report_link="report:"+str(self.rep["id"])+"/finding:5")]
        self.write("default",rows)
    def test_lists_unlinked_and_own_findings(self):
        found=self.api.profile_findings(self.rep["id"])
        self.assertEqual(["Outdated nginx","Linked here"],[f["title"] for f in found])
        self.assertEqual(["high","critical"],[f["severity"] for f in found])
        self.assertEqual(["web01.acme.test"],found[0]["affected"])
    def test_import_creates_drafts_and_writes_the_link_back(self):
        res=self.api.profile_findings_import(self.rep["id"],[{"target_id":"t-web","record_id":"r_f00000000001"}],True)
        self.assertEqual((1,1,[]),(res["created"],res["linked"],res["failed"]))
        finding=self.api.get(self.rep["id"])["findings"][-1]
        self.assertEqual("Outdated nginx",finding["title"]);self.assertEqual("high",finding["severity"])
        self.assertIn("Customer data exposed.",finding["impact"]);self.assertIn("Patch the server.",finding["remediation"])
        self.assertEqual(["web01.acme.test"],[a["name"] for a in finding["affected"]])
        self.assertEqual("import",finding["source"]["kind"])
        self.assertEqual(1,len(finding["targets"]))
        record=next(r for r in self.read("default")[0]["profile"]["records"]["findings"] if r["id"]=="r_f00000000001")
        stored=record["fields"]["report_link"]
        stored=stored[0] if isinstance(stored,list) else stored
        self.assertEqual("report:"+str(self.rep["id"])+"/finding:"+str(finding["id"]),stored["value"])
        again=self.api.profile_findings_import(self.rep["id"],[{"target_id":"t-web","record_id":"r_f00000000001"}],True)
        self.assertEqual(0,again["created"])
    def test_import_without_write_back_leaves_the_profile_alone(self):
        before=self.read("default")
        res=self.api.profile_findings_import(self.rep["id"],[{"target_id":"t-web","record_id":"r_f00000000003"},{"target_id":"t-web","record_id":"r_f00000000002"}],False)
        self.assertEqual((1,0),(res["created"],res["linked"]))
        self.assertEqual(before,self.read("default"))
if __name__=="__main__":unittest.main()
