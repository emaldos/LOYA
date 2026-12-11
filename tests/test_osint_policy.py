import json,unittest
from unittest import mock
from Cores import common_db
from _osint_fixture import OsintCase,future,values_of
from Cores.Services import loot_service
from Cores.Services.osint import held,history,model,policy
from Cores.Services.profiles import ingest
def batch(**parts):return dict({"source":"spiderfoot","format":"spiderfoot","label":"spiderfoot example.com"},**parts)
class GateTests(OsintCase):
    authorized=False
    def test_no_authorization_refuses_the_import(self):
        with self.assertRaises(ValueError) as error:ingest.preview(self.target_id,batch(fields={"online.domains":["example.com"]}),"operator",self.store())
        self.assertIn("No authorization recorded",str(error.exception))
        with self.assertRaises(ValueError):ingest.commit(self.store(),self.target_id,batch(fields={"online.domains":["example.com"]}))
        self.assertEqual({},self.profile()["fields"])
    def test_authorization_is_validated_and_recorded(self):
        with self.assertRaises(ValueError):policy.authorize(self.workspace_id,self.target_id,"pj_0000000000000000","SOW","2030-01-01")
        with self.assertRaises(ValueError):policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"","2030-01-01")
        with self.assertRaises(ValueError):policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW","2020-01-01")
        with self.assertRaises(ValueError):policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW",future(4000))
        with self.assertRaises(ValueError):policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW","31-12-2030")
        state=policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-1",future(10))
        self.assertEqual(("authorized","SOW-1",self.project["uid"],"Atlas"),(state["state"],state["reference"],state["project_uid"],state["project_name"]))
        self.assertTrue(state["retention_date"])
        cleared=policy.authorize(self.workspace_id,self.target_id,"","","")
        self.assertEqual("not_authorized",cleared["state"])
    def test_plain_osint_infra_batches_keep_working_without_the_gate(self):
        plan=ingest.preview(self.target_id,{"source":"osint","fields":{"online.domains":["example.com"]}},"operator",self.store())
        self.assertNotIn("osint",plan)
        self.assertFalse(policy.applies({"source":"subfinder","fields":{"network.subdomains":["a.example.com"]}}))
        self.assertTrue(policy.applies({"source":"osint","records":{"employees":[{"fields":{"full_name":"Jane Example"}}]}}))
        self.assertTrue(policy.applies({"source":"sherlock"}))
        self.assertTrue(policy.applies({"source":"ai","osint":True}))
class EncryptionOffTests(OsintCase):
    encrypted=False
    authorized=False
    def test_writes_need_only_an_authorization_with_encryption_off(self):
        with self.assertRaises(ValueError) as error:ingest.commit(self.store(),self.target_id,batch(fields={"online.domains":["example.com"]}))
        self.assertIn("No authorization recorded",str(error.exception))
        policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-2026-014",future(30))
        ingest.commit(self.store(),self.target_id,batch(fields={"online.domains":["example.com"]}))
        self.assertEqual(["example.com"],values_of(self.profile()["fields"]["online.domains"]))
    def test_writes_wait_while_locked(self):
        policy.authorize(self.workspace_id,self.target_id,self.project["uid"],"SOW-2026-014",future(30))
        with mock.patch.object(common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError) as error:policy.require_write(self.workspace_id,self.target_id)
        self.assertIn("locked",str(error.exception))
class ScreenTests(OsintCase):
    def seed_domain(self):ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]}})
    def test_personal_mail_is_held_never_stored(self):
        self.seed_domain()
        summary=ingest.commit(self.store(),self.target_id,batch(fields={"company.business_emails":["info@example.com","someone@gmail.com"]},records={"employees":[{"match":{"work_emails":"jane@gmail.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@gmail.com"]}}]}))
        self.assertEqual(["info@example.com"],values_of(self.profile()["fields"]["company.business_emails"]))
        self.assertEqual([],self.records("employees"))
        self.assertEqual(2,summary["osint"]["held"])
        items=held.list_for(self.workspace_id,self.target_id)
        self.assertEqual({"personal"},{item["reason"] for item in items})
        self.assertEqual({"someone@gmail.com","jane@gmail.com"},{item["label"] for item in items})
        self.assertNotIn("gmail.com",json.dumps(self.profile()))
    def test_out_of_scope_names_and_mail_are_held(self):
        self.seed_domain()
        ingest.commit(self.store(),self.target_id,batch(fields={"network.subdomains":["vpn.example.com","shop.other.org"],"company.business_emails":["sales@other.org"]},records={"domains":[{"match":{"domain_name":"other.org"},"fields":{"domain_name":"other.org"}}]}))
        self.assertEqual(["vpn.example.com"],values_of(self.profile()["fields"]["network.subdomains"]))
        self.assertEqual([],self.records("domains"))
        reasons=sorted(item["reason"] for item in held.list_for(self.workspace_id,self.target_id))
        self.assertEqual(["out_of_scope"]*3,reasons)
    def test_gps_is_held_and_family_data_is_dropped(self):
        summary=ingest.commit(self.store(),self.target_id,batch(source="exiftool",records={"documents":[{"match":{"title":"report.pdf"},"fields":{"title":"report.pdf","metadata_summary":"Author jexample\nGPS Position: 51.5007, -0.1246\nSoftware Word","extra":[{"label":"GPS Latitude","value":"51.5007"},{"label":"Birth date","value":"1990-01-01"},{"label":"Producer","value":"Word"}]}}]}))
        document=self.records("documents")[0]
        self.assertEqual("Author jexample\nSoftware Word",document["fields"]["metadata_summary"]["value"])
        self.assertEqual(["Producer"],[item["label"] for item in document["extra"]])
        self.assertEqual(1,summary["osint"]["dropped"])
        kinds=sorted(item["kind"] for item in held.list_for(self.workspace_id,self.target_id))
        self.assertEqual(["gps","gps"],kinds)
        self.assertNotIn("51.5007",json.dumps(self.profile()))
        self.assertNotIn("1990-01-01",json.dumps(self.profile()))
    def test_credentials_go_to_loot_and_the_breach_keeps_only_the_id(self):
        summary=ingest.commit(self.store(),self.target_id,batch(source="h8mail",records={"breaches":[{"match":{"breach_name":"Example forum 2024"},"fields":{"breach_name":"Example forum 2024","password":"Winter2024!","data_classes":["Passwords"]}}]},credentials=[{"username":"jane@example.com","secret":"5f4dcc3b5aa765d61d8327deb882cf99","kind":"hash","breach":"Example forum 2024"}]))
        self.assertEqual(2,summary["osint"]["credentials"])
        breach=self.records("breaches")[0]
        self.assertEqual(sorted(summary["osint"]["loot_ids"]),sorted(values_of(breach["fields"]["loot_ids"])))
        text=json.dumps(self.profile())
        self.assertNotIn("Winter2024!",text);self.assertNotIn("5f4dcc3b",text)
        loot=loot_service.list_loot(self.workspace_id,self.target_id)
        self.assertEqual(2,len(loot))
    def test_personal_credentials_are_held_without_the_secret(self):
        summary=ingest.commit(self.store(),self.target_id,batch(source="h8mail",credentials=[{"username":"jane@gmail.com","secret":"Summer2025!","kind":"password","held_reason":"personal"},{"username":"bob@example.com","secret":"Autumn2025!","kind":"password"}]))
        self.assertEqual(1,summary["osint"]["credentials"])
        loot=loot_service.list_loot(self.workspace_id,self.target_id,reveal=True)
        self.assertEqual(["bob@example.com"],[item["username"] for item in loot])
        items=held.list_for(self.workspace_id,self.target_id,with_batch=True)
        self.assertEqual([("personal","credential","j***@gmail.com",False)],[(item["reason"],item["kind"],item["label"],item["keepable"]) for item in items])
        with model.connection() as con:stored=json.dumps([row for row in con.execute("SELECT * FROM OsintHeld").fetchall()])
        self.assertNotIn("Summer2025!",stored)
    def test_parser_held_items_and_raw_output_from_scan_import(self):
        from Cores.Services import scan_import
        parsed={"format":"spiderfoot","hosts":[],"records":{},"fields":{"online.domains":["example.com"]},"warnings":[],"held":[{"reason":"low_confidence","kind":"record","label":"Jane Example","type":"person","batch":{"records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example"}}]}}}]}
        made=scan_import.profile_batch(parsed,{"raw_output":"HUMAN_NAME Jane Example"},"spiderfoot")
        self.assertTrue(made.get("osint"))
        summary=ingest.commit(self.store(),self.target_id,made)
        self.assertEqual(1,summary["osint"]["held"])
        self.assertTrue(summary["osint"]["evidence_uid"])
        self.assertEqual(["low_confidence"],[item["reason"] for item in held.list_for(self.workspace_id,self.target_id)])
        self.assertEqual([],self.records("employees"))
    def test_sherlock_personal_accounts_are_held_work_platforms_stay(self):
        ingest.commit(self.store(),self.target_id,batch(source="sherlock",records={"social_accounts":[{"match":{"account_name":"jexample on GitHub"},"fields":{"account_name":"jexample on GitHub","platform":"GitHub","handle":"jexample"}},{"match":{"account_name":"jexample on Instagram"},"fields":{"account_name":"jexample on Instagram","platform":"Instagram","handle":"jexample"}}]}))
        self.assertEqual(["jexample on GitHub"],[record["fields"]["account_name"]["value"] for record in self.records("social_accounts")])
        self.assertEqual(["personal"],[item["reason"] for item in held.list_for(self.workspace_id,self.target_id)])
    def test_name_only_people_are_held_as_weak(self):
        ingest.commit(self.store(),self.target_id,batch(records={"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example"}},{"match":{"full_name":"Bob Example"},"fields":{"full_name":"Bob Example","job_title":"CFO"}}]}))
        self.assertEqual(["Bob Example"],[record["fields"]["full_name"]["value"] for record in self.records("employees")])
        self.assertEqual(["low_confidence"],[item["reason"] for item in held.list_for(self.workspace_id,self.target_id)])
    def test_conflicting_scalars_are_held(self):
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"company.company_name":"Example Corp"},"records":{"employees":[{"match":{"full_name":"Bob Example"},"fields":{"full_name":"Bob Example","job_title":"CFO"}}]}})
        ingest.commit(self.store(),self.target_id,batch(fields={"company.company_name":"Example Holdings"},records={"employees":[{"match":{"full_name":"Bob Example"},"fields":{"full_name":"Bob Example","job_title":"CEO"}}]}))
        self.assertEqual("Example Corp",self.profile()["fields"]["company.company_name"]["value"])
        self.assertEqual("CFO",self.records("employees")[0]["fields"]["job_title"]["value"])
        self.assertEqual(["conflict","conflict"],[item["reason"] for item in held.list_for(self.workspace_id,self.target_id)])
    def test_results_land_unchecked_with_the_tool_confidence_and_history(self):
        summary=ingest.commit(self.store(),self.target_id,batch(fields={"online.domains":["example.com"]},records={"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"]}}]}))
        entry=self.profile()["fields"]["online.domains"][0]
        self.assertEqual((True,"medium"),(entry["unchecked"],entry["confidence"]))
        record=self.records("employees")[0]
        self.assertEqual((True,"medium"),(record["unchecked"],record["confidence"]))
        self.assertTrue(summary["osint"]["unchecked"])
        changes=history.list_for(self.workspace_id,self.target_id)
        self.assertEqual({"added"},{item["change"] for item in changes})
        self.assertIn(model.record_ref("employees",record["id"]),{item["ref"] for item in changes})
    def test_preview_reports_held_items_without_saving(self):
        self.seed_domain()
        plan=ingest.preview(self.target_id,batch(fields={"company.business_emails":["a@gmail.com","b@example.com"]}),"operator",self.store())
        self.assertEqual((1,{"personal":1}),(plan["osint"]["held"],plan["osint"]["held_reasons"]))
        self.assertEqual(1,plan["counts"]["values_new"])
        self.assertEqual([],held.list_for(self.workspace_id,self.target_id))
        ingest.apply(plan["plan_id"],None,self.store())
        self.assertEqual(1,len(held.list_for(self.workspace_id,self.target_id)))
    def test_raw_output_is_kept_as_evidence(self):
        summary=ingest.commit(self.store(),self.target_id,batch(fields={"online.domains":["example.com"]},raw_output="INTERNET_NAME example.com"))
        self.assertTrue(summary["osint"]["evidence_uid"])
        log=self.profile()["imports"][-1]
        self.assertEqual(summary["osint"]["evidence_uid"],log["evidence_uid"])
if __name__=="__main__":unittest.main()
