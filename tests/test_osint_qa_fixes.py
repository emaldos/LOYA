import json,os,re,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _osint_fixture import OsintCase
from Cores.Services.osint import actions,model,policy,quick
from Cores.Services.profiles import ingest
from Cores.Services.profiles.importers import recon
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(*parts):
    with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
class PersonalMailListTests(OsintCase):
    def test_the_quick_add_list_and_the_import_list_are_the_same(self):
        found=re.search(r"const OQC_PERSONAL_MAIL=(\[[^\]]*\])",read("UI","js","pages","osint_quick_add_core.js"))
        self.assertEqual(sorted(recon.PERSONAL_MAIL_DOMAINS),sorted(json.loads(found.group(1))))
        self.assertEqual(len(set(recon.PERSONAL_MAIL_DOMAINS)),len(recon.PERSONAL_MAIL_DOMAINS))
        for domain in ("web.de","fastmail.com","tutanota.com","tuta.io","mail.com","ymail.com","hey.com","gmx.net","126.com"):self.assertIn(domain,recon.PERSONAL_MAIL_DOMAINS)
        self.assertEqual(set(recon.PERSONAL_MAIL_DOMAINS),policy._personal_domains())
        self.assertEqual(set(recon.PERSONAL_MAIL_DOMAINS),quick._personal_domains())
    def test_an_import_holds_a_mailbox_the_quick_add_holds(self):
        self.assertEqual(1,len(actions.quick_add(self.store(),self.target_id,"email jane@web.de")["held"]))
        summary=ingest.commit(self.store(),self.target_id,{"source":"theharvester","fields":{"company.business_emails":["joe@web.de","it@example.com"]}})
        self.assertEqual(1,summary["osint"]["held"])
        self.assertNotIn("web.de",repr(self.profile()["fields"]))
        self.assertTrue(recon.is_personal_email("X@Tuta.io"))
GPS_DOCUMENT={"match":{"title":"report.pdf"},"fields":{"title":"report.pdf","metadata_summary":"Author jexample\nGPS Position: 51.5007, -0.1246\nSoftware Word","extra":[{"label":"GPS Latitude","value":"51.5007"},{"label":"Producer","value":"Word"}]}}
PARSER_GPS={"reason":"personal","kind":"gps","label":"photo.jpg: GPS position","type":"image","detail":"Location data from the metadata","batch":{"records":{"documents":[{"match":{"title":"photo.jpg"},"fields":{"title":"photo.jpg","extra":[{"label":"GPS position","value":"48.8584, 2.2945"}]}}]}}}
class GpsSettingTests(OsintCase):
    def keep_gps(self,on):
        patch=mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,keep_gps=on))
        patch.start();self.addCleanup(patch.stop)
    def commit(self):return ingest.commit(self.store(),self.target_id,{"source":"exiftool","records":{"documents":[json.loads(json.dumps(GPS_DOCUMENT)),{"match":{"title":"photo.jpg"},"fields":{"title":"photo.jpg"}}]},"held":[json.loads(json.dumps(PARSER_GPS))]})
    def held(self):
        from Cores.Services.osint import held as held_store
        return held_store.list_for(self.workspace_id,self.target_id)
    def test_with_the_setting_off_every_gps_is_held_and_each_can_be_kept(self):
        self.keep_gps(False)
        self.commit()
        rows=self.held()
        self.assertEqual(["gps"]*3,[row["kind"] for row in rows])
        self.assertTrue(all(row["keepable"] for row in rows),[row["label"] for row in rows if not row["keepable"]])
        self.assertNotIn("51.5007",json.dumps(self.profile()))
        self.assertNotIn("48.8584",json.dumps(self.profile()))
        out=actions.review_decide(self.store(),self.target_id,[row["id"] for row in rows],"keep","engagement_need")
        self.assertEqual((3,0),(out["kept"],out["not_keepable"]))
        stored=json.dumps(self.profile())
        for value in ("51.5007","48.8584","-0.1246"):self.assertIn(value,stored)
        self.assertEqual([],self.held())
        self.assertEqual(2,len(self.records("documents")))
    def test_keeping_gps_needs_the_reason_like_other_personal_data(self):
        self.keep_gps(False)
        self.commit()
        with self.assertRaises(ValueError):actions.review_decide(self.store(),self.target_id,[self.held()[0]["id"]],"keep")
    def test_with_the_setting_on_parser_gps_is_stored_too(self):
        self.keep_gps(True)
        summary=self.commit()
        self.assertEqual(0,summary["osint"]["held"])
        self.assertEqual([],self.held())
        stored=json.dumps(self.profile())
        for value in ("51.5007","48.8584","GPS Position: 51.5007, -0.1246"):self.assertIn(value,stored)
    def test_with_the_setting_on_gps_without_a_place_to_store_it_stays_held(self):
        self.keep_gps(True)
        ingest.commit(self.store(),self.target_id,{"source":"spiderfoot","fields":{"online.domains":["example.com"]},"held":[{"reason":"personal","kind":"gps","label":"Coordinates: 1, 2","type":"","batch":{}}]})
        self.assertEqual([False],[row["keepable"] for row in self.held()])
class EraseLeftoverTests(OsintCase):
    def setUp(self):
        super().setUp()
        from Cores import recycle_bin
        from Cores.Services import loot_service
        from Cores.Services.osint import erase,held,links
        from Cores.Services.scope import store as scope_store
        self.loot=loot_service;self.erase=erase;self.held=held;self.links=links;self.scope=scope_store;self.bin=recycle_bin
        ingest.commit(self.store(),self.target_id,{"source":"h8mail","fields":{"online.domains":["example.com"]},"records":{"breaches":[{"match":{"breach_name":"Example forum 2024"},"fields":{"breach_name":"Example forum 2024"}}],"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"]}}]},"credentials":[{"username":"jane@example.com","secret":"FakeTest123!","kind":"password","breach":"Example forum 2024"},{"username":"joe@example.com","secret":"5f4dcc3b5aa765d61d8327deb882cf99","kind":"hash","breach":"Example forum 2024"}]})
        self.loot.add({"target_id":self.target_id,"kind":"password","username":"admin","secret":"FoundOnTheHost1!","source":"manual","note":"from the web shell"},self.workspace_id)
        self.scope.log_override({"workspace_id":self.workspace_id,"project_uid":self.project["uid"],"target_id":self.target_id,"path":"tools","hosts":["jane@example.com"],"reasons":["out_of_scope"],"fingerprint":"f"*32,"reason":"client asked","by":"user"})
        self.scope.log_override({"workspace_id":self.workspace_id,"project_uid":self.project["uid"],"target_id":"t_other","path":"tools","hosts":["other.example.org"],"reasons":["out_of_scope"],"fingerprint":"e"*32,"reason":"","by":"user"})
    def loot_rows(self):return self.loot.list_loot(self.workspace_id,self.target_id,reveal=True)
    def override_targets(self):return sorted(row["target_id"] for row in self.scope.overrides(self.project["uid"]))
    def table_counts(self,target_id=None):
        with model.connection() as con:return {table:int(con.execute("SELECT COUNT(*) FROM "+table+" WHERE workspace_id=? AND target_id=?",(self.workspace_id,target_id or self.target_id)).fetchone()[0]) for table in model.TABLES}
    def test_erase_removes_the_osint_loot_the_authorization_and_the_scope_overrides(self):
        self.assertEqual(3,len(self.loot_rows()))
        self.assertEqual([self.target_id,"t_other"],sorted(self.override_targets()))
        result=self.erase.erase(self.store(),self.target_id,"Example Corp")
        self.assertEqual(["FoundOnTheHost1!"],[row["secret"] for row in self.loot_rows()])
        self.assertEqual((2,1,1),(result["counts"]["loot"],result["counts"]["authorization"],result["counts"]["scope_overrides"]))
        self.assertEqual("not_authorized",policy.authorization(self.workspace_id,self.target_id)["state"])
        self.assertEqual(["t_other"],self.override_targets())
        self.assertEqual({table:0 for table in model.TABLES},self.table_counts())
        self.assertNotIn("FakeTest123!",json.dumps(self.bin.list_entries()))
        self.assertNotIn("jane@example.com",json.dumps(self.scope.overrides(self.project["uid"])))
    def test_a_failed_commit_leaves_no_loot_and_no_raw_output(self):
        from Cores.Services import evidence_service,targets_service
        before=len(self.loot_rows());evidence_before=len(evidence_service.list_evidence({}))
        with mock.patch.object(targets_service.Store,"mutate",lambda *args,**kwargs:(False,"Save failed",None)):
            with self.assertRaises(ValueError):ingest.commit(self.store(),self.target_id,{"source":"h8mail","raw_output":"leak line","credentials":[{"username":"new@example.com","secret":"AnotherFake9!","kind":"password"},{"username":"jane@example.com","secret":"FakeTest123!","kind":"password"}]})
        self.assertEqual(before,len(self.loot_rows()))
        self.assertNotIn("AnotherFake9!",json.dumps(self.loot_rows()))
        self.assertIn("FakeTest123!",json.dumps(self.loot_rows()))
        self.assertEqual(evidence_before,len(evidence_service.list_evidence({})))
    def test_deleting_a_profile_takes_its_osint_rows_and_a_restore_brings_them_back(self):
        projection_refs=[ref for ref in __import__("Cores.Services.osint.view",fromlist=["x"]).project(self.row()).entities if ref.startswith("rec:")]
        self.links.add(self.workspace_id,self.target_id,projection_refs[0],projection_refs[1],"related_to","high","why")
        self.held.add_many(self.workspace_id,self.target_id,[{"reason":"personal","kind":"value","label":"someone@gmail.com","type":"email","batch":{"fields":{"company.business_emails":["someone@gmail.com"]}}}],"theharvester","")
        before=self.table_counts()
        self.assertTrue(all(before[table] for table in model.TABLES),before)
        ok,message=self.store().delete_target(self.target_id)
        self.assertTrue(ok,message)
        self.assertEqual({table:0 for table in model.TABLES},self.table_counts())
        entry=next(item for item in self.bin.list_entries(entity_type=self.bin.TYPE_TARGET) if item["entity_key"]==self.target_id)
        self.assertEqual((True,"Restored"),self.bin.restore_entry(entry["id"]))
        self.assertEqual(before,self.table_counts())
        self.assertEqual("authorized",policy.authorization(self.workspace_id,self.target_id)["state"])
        self.assertEqual(["someone@gmail.com"],[row["label"] for row in self.held.list_for(self.workspace_id,self.target_id)])
    def test_deleting_the_bin_entry_leaves_nothing(self):
        self.store().delete_target(self.target_id)
        entry=next(item for item in self.bin.list_entries(entity_type=self.bin.TYPE_TARGET) if item["entity_key"]==self.target_id)
        self.bin.delete_entry(entry["id"])
        self.assertEqual({table:0 for table in model.TABLES},self.table_counts())
class RawOutputRedactionTests(OsintCase):
    RAW="[>] Lookup jane@example.com\n[+] breach Example forum 2024 | jane@example.com:FakeTest123!\n[+] hash joe@example.com:5f4dcc3b5aa765d61d8327deb882cf99\npassword=AnotherFake9!\nAuthorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789\n"
    def commit(self):return ingest.commit(self.store(),self.target_id,{"source":"h8mail","label":"h8mail run","raw_output":self.RAW,"fields":{"online.domains":["example.com"]},"credentials":[{"username":"jane@example.com","secret":"FakeTest123!","kind":"password","breach":"Example forum 2024"},{"username":"joe@example.com","secret":"5f4dcc3b5aa765d61d8327deb882cf99","kind":"hash"},{"username":"private@gmail.com","secret":"HeldSecret77!","kind":"password","held_reason":"personal"}]})
    def evidence(self,uid):
        from Cores.Services import evidence_service
        return evidence_service.get(uid)
    def test_no_cleartext_secret_reaches_the_sealed_evidence_even_with_redaction_off(self):
        from Cores.Services import evidence_service
        with mock.patch.object(evidence_service,"redact_enabled",lambda:False):summary=self.commit()
        found=self.evidence(summary["osint"]["evidence_uid"])
        for secret in ("FakeTest123!","5f4dcc3b5aa765d61d8327deb882cf99","AnotherFake9!","abcdefghijklmnopqrstuvwxyz0123456789"):self.assertNotIn(secret,found["content"],secret)
        self.assertIn("Lookup",found["content"])
        self.assertIn("Example forum 2024",found["content"])
    def test_the_seal_is_the_hash_of_the_stored_redacted_text(self):
        from Cores.Services import evidence_service
        summary=self.commit()
        found=self.evidence(summary["osint"]["evidence_uid"])
        self.assertEqual("ok",found["integrity"]["state"])
        self.assertEqual(evidence_service.digest_text(found["content"]),found["meta"]["sha256"] if "sha256" in found["meta"] else found["integrity"].get("sha256") or found["integrity"].get("digest"))
        self.assertGreaterEqual(int(found["meta"].get("redacted") or 0),3)
        self.assertIn("secrets-removed",found["meta"]["tags"])
    def test_a_secret_that_was_held_or_listed_only_in_a_record_is_removed_too(self):
        summary=ingest.commit(self.store(),self.target_id,{"source":"h8mail","raw_output":"private@gmail.com:HeldSecret77!\nforum dump pass Winter2024!x\n","records":{"breaches":[{"match":{"breach_name":"Forum"},"fields":{"breach_name":"Forum","password":"Winter2024!x"}}]},"credentials":[{"username":"private@gmail.com","secret":"HeldSecret77!","kind":"password","held_reason":"personal"}]})
        content=self.evidence(summary["osint"]["evidence_uid"])["content"]
        self.assertNotIn("HeldSecret77!",content)
        self.assertNotIn("Winter2024!x",content)
    def test_when_the_redactor_fails_nothing_raw_is_kept(self):
        from Cores.Services import terminal_service
        with mock.patch.object(terminal_service,"redact_secrets",side_effect=RuntimeError("boom")):summary=self.commit()
        self.assertEqual("",summary["osint"]["evidence_uid"])
    def test_the_ui_says_secrets_were_removed(self):
        self.assertIn("secrets were removed",read("UI","js","pages","osint_timeline.js").lower())
        self.assertIn("secrets removed",read("UI","js","pages","targets_import.js").lower())
PERSONAL_VALUES=("Jane Example","jane@example.com","info@example.com","jane.example","+1 555 0100","FakeTest123!")
class AiSideDoorTests(OsintCase):
    def setUp(self):
        super().setUp()
        from test_mcp_osint_tools import Check,Server
        from Cores.Bridge import mcp_profile_tools
        from Cores.Services import ai_service,osint_ai,security_service
        self.tools=mcp_profile_tools;self.ai=ai_service;self.osint_ai=osint_ai
        provider=osint_ai._PROVIDER.set(None);self.addCleanup(osint_ai.reset_provider,provider)
        client=ai_service.set_client(None);self.addCleanup(ai_service.reset_client,client)
        self.server=Server();self.check=Check()
        mcp_profile_tools.register(self.server,self.check)
        for patch in (mock.patch.object(mcp_profile_tools._app_tools,"notify_ui",lambda kind:True),mock.patch.object(security_service,"log_audit_event",return_value={}),mock.patch.object(mcp_profile_tools._approval,"locked",lambda:None)):
            patch.start();self.addCleanup(patch.stop)
        summary=ingest.commit(self.store(),self.target_id,{"source":"theharvester","format":"theharvester","label":"theHarvester example.com","raw_output":"jane@example.com Jane Example +1 555 0100","fields":{"online.domains":["example.com"],"company.business_emails":["info@example.com"]},"records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"],"work_phones":["+1 555 0100"],"work_account_names":["jane.example"],"job_title":"IT Manager"}}]}})
        self.import_id=summary["import_id"];self.evidence_uid=summary["osint"]["evidence_uid"]
    def call(self,_tool,**arguments):return self.server.tools[_tool](**arguments)
    def mode(self,mode,local=False,denied=True):
        for patch in (mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,ai_personal=mode)),mock.patch.object(self.osint_ai,"current_provider",lambda:{"provider":"ollama" if local else "anthropic","local":local,"external":False}),mock.patch.object(self.osint_ai,"osint_read_denied",lambda:denied)):
            patch.start();self.addCleanup(patch.stop)
    def assert_clean(self,result):
        text=json.dumps(result,ensure_ascii=False,default=str)
        for value in PERSONAL_VALUES:self.assertNotIn(value,text,value)
    def people(self):return [record for record in self.records("employees")]
    def test_import_detail_masks_personal_values(self):
        self.mode("never")
        found=self.call("profile_import_detail",target_id=self.target_id,import_id=self.import_id)
        self.assertTrue(found["rows"])
        self.assert_clean(found)
        self.assertIn("example.com",json.dumps(found))
        self.assertEqual("never",found["osint_personal"]["mode"])
    def test_run_candidates_mask_personal_values(self):
        self.mode("never")
        found=self.call("profile_run_candidates",texts=["holehe {Email}","sherlock {Username}","amass enum -d {Domain}"],target_id=self.target_id)
        self.assert_clean(found)
        by_name={item["name"].lower():item for item in found["elements"]}
        self.assertTrue(by_name["email"]["candidates"])
        self.assertTrue(all(candidate["ref"] for candidate in by_name["email"]["candidates"]))
        self.assertIn("example.com",[candidate.get("value") for candidate in by_name["domain"]["candidates"]])
    def test_local_only_shows_real_values_only_when_osint_read_is_allowed(self):
        self.mode("local_only",True,True)
        self.assert_clean(self.call("profile_import_detail",target_id=self.target_id,import_id=self.import_id))
    def test_local_only_with_osint_read_allowed_shows_the_values(self):
        self.mode("local_only",True,False)
        self.assertIn("info@example.com",json.dumps(self.call("profile_import_detail",target_id=self.target_id,import_id=self.import_id)))
    def test_writes_of_personal_data_need_the_authorization(self):
        self.mode("never")
        with model.connection() as con:policy.forget_authorization(self.workspace_id,self.target_id,con)
        before=json.dumps(self.profile(),sort_keys=True)
        batch={"source":"osint","label":"ai","records":{"employees":[{"match":{"full_name":"New Person"},"fields":{"full_name":"New Person","work_emails":["new.person@example.com"]}}]}}
        calls=(("profile_ingest",{"target_id":self.target_id,"batch":batch}),("profile_ingest",{"target_id":self.target_id,"batch":batch,"preview_only":True}),("profile_values_add",{"target_id":self.target_id,"field":"company.business_emails","values":["sales@example.com"]}),("profile_record_upsert",{"target_id":self.target_id,"section":"employees","fields":{"full_name":"New Person"}}),("profile_record_upsert",{"target_id":self.target_id,"section":"social_accounts","fields":{"account_name":"x on GitHub"}}))
        for name,arguments in calls:
            with self.assertRaises(ValueError,msg=name) as caught:self.call(name,**arguments)
            self.assertIn("authorization",str(caught.exception).lower(),name)
        self.assertEqual(before,json.dumps(self.profile(),sort_keys=True))
        self.assertEqual({"added":["10.0.0.9"],"duplicates":[],"invalid":[],"warnings":[]},self.call("profile_values_add",target_id=self.target_id,field="network.ipv4_addresses",values=["10.0.0.9"]))
    def test_writes_of_personal_data_work_with_encryption_off(self):
        self.mode("never")
        self.assertEqual(1,len(self.call("profile_values_add",target_id=self.target_id,field="employees.work_emails",values=["x@example.com"],record_id=self.people()[0]["id"])["added"]))
        self.assertIn("x@example.com",json.dumps(self.profile()))
    def test_writes_of_personal_data_wait_while_locked(self):
        self.mode("never")
        with mock.patch.object(model,"tables_ready",lambda:False):
            with self.assertRaises(ValueError):self.call("profile_values_add",target_id=self.target_id,field="employees.work_emails",values=["x@example.com"],record_id=self.people()[0]["id"])
    def test_an_ingest_with_people_goes_through_the_osint_policy(self):
        self.mode("never")
        out=self.call("profile_ingest",target_id=self.target_id,batch={"source":"osint","label":"ai","fields":{"company.business_emails":["someone@gmail.com","hr@example.com"]},"records":{"employees":[{"match":{"full_name":"New Person"},"fields":{"full_name":"New Person","work_emails":["new.person@example.com"]}}]}})
        self.assertIn("osint",out)
        self.assertGreaterEqual(out["osint"]["held"],1)
        self.assertNotIn("someone@gmail.com",json.dumps(self.profile()))
        self.assertNotIn("someone@gmail.com",json.dumps(out))
        self.assertNotIn("new.person@example.com",json.dumps(out))
        self.assertIn("new.person@example.com",json.dumps(self.profile()))
    def test_a_new_profile_cannot_start_with_personal_data(self):
        self.mode("never")
        made=self.call("profile_create",name="Other Corp",kind="organization",records={"employees":[{"fields":{"full_name":"Jane Example"}}]})
        self.assertFalse(made["created"])
        self.assertIn("authorization",made["errors"][0]["message"].lower())
        self.assertTrue(self.call("profile_create",name="Other Corp",kind="organization",fields={"online.domains":["other.example"]})["created"])
    def test_answers_of_the_write_tools_are_masked(self):
        self.mode("never")
        person=self.people()[0]["id"]
        self.assert_clean(self.call("profile_values_add",target_id=self.target_id,field="employees.work_emails",values=["jane@example.com","jane.second@example.com"],record_id=person))
        out=self.call("profile_record_upsert",target_id=self.target_id,section="employees",fields={"full_name":"Jane Example","job_title":"CISO"},record_id=person)
        self.assert_clean(out)
        self.assertNotIn("jane.second@example.com",json.dumps(out))
        self.assert_clean(self.call("profile_set_default",target_id=self.target_id,element="Email",value="jane@example.com"))
    def test_raw_osint_evidence_is_not_readable_by_the_ai(self):
        from Cores.Services import report_ai
        self.mode("never")
        found=report_ai.evidence_for_ai(self.evidence_uid)
        self.assert_clean(found)
        self.assertEqual("",found["content"])
        self.assertTrue(found["withheld"])
        listed=[row for row in report_ai.evidence_list_for_ai("","",50) if row["uid"]==self.evidence_uid]
        self.assertEqual(1,len(listed))
        self.assert_clean(listed)
    def test_raw_osint_evidence_follows_the_local_only_rule(self):
        from Cores.Services import report_ai
        self.mode("local_only",True,True)
        self.assertEqual("",report_ai.evidence_for_ai(self.evidence_uid)["content"])
    def test_raw_osint_evidence_is_readable_when_local_only_and_osint_read_allow(self):
        from Cores.Services import evidence_service,report_ai
        self.mode("local_only",True,False)
        self.assertIn("jane@example.com",report_ai.evidence_for_ai(self.evidence_uid)["content"])
        other=evidence_service.save_text({"content":"nmap done: 1 host up","title":"nmap"})
        self.mode("never")
        self.assertIn("1 host up",report_ai.evidence_for_ai(other["uid"])["content"])
class AuditLabelTests(unittest.TestCase):
    NAMED=("finding_board_move","finding_merge","status_file_export","chain_from_history","chain_profile_ingest","ext_cli_session")
    PREFIXES=("closeout_","evidence_manifest_","quick_capture_","pivot_","notify_channel_")
    def labels(self):
        found=re.search(r"const SET_AUDIT_LABELS=\{([^}]*)\}",read("UI","js","pages","settings.js"))
        return dict(re.findall(r'([a-z_]+):"([^"]*)"',found.group(1)))
    def test_the_audit_log_names_the_new_events_in_plain_words(self):
        from Cores.Services import security_service
        labels=self.labels()
        for name in self.NAMED+tuple(security_service.OSINT_AUDIT_EVENTS):self.assertIn(name,labels,name)
        for prefix in self.PREFIXES:self.assertGreaterEqual(sum(1 for name in labels if name.startswith(prefix)),4,prefix)
        self.assertTrue(all(text and text[0].isupper() and "_" not in text and len(text)<=48 for text in labels.values()))
    def test_every_event_the_code_writes_in_those_groups_has_a_label(self):
        labels=self.labels();written=set()
        for folder,_dirs,files in os.walk(os.path.join(ROOT,"Cores")):
            for name in files:
                if not name.endswith(".py"):continue
                with open(os.path.join(folder,name),encoding="utf-8") as handle:text=handle.read()
                written.update(re.findall(r"(?:log_audit_event|_audit)\(\s*\"((?:closeout|evidence_manifest|quick_capture|pivot|notify_channel)_[a-z_]+)\"",text))
        self.assertEqual([],sorted(written-set(labels)))
    def test_the_table_shows_the_label_escaped_and_keeps_the_event_name(self):
        text=read("UI","js","pages","settings.js")
        self.assertIn('<td title="${setEscapeHtml(r.event)}">${setEscapeHtml(setAuditLabel(r.event))}</td>',text)
REPORT_PERSONAL=("jane.doe@example.com","Jane Doe","jdoe","+1 555 0100","held.person@gmail.com","FakeTest123!")
class ReportMaskFollowsTests(OsintCase):
    def setUp(self):
        super().setUp()
        from Cores.Services import osint_findings,osint_report,report_export,reports_service
        from Cores.Services.osint import view
        self.reports=reports_service;self.export=report_export
        ingest.commit(self.store(),self.target_id,{"source":"theharvester","label":"theHarvester example.com","raw_output":"found jane.doe@example.com Jane Doe jdoe +1 555 0100 and held.person@gmail.com Private Person","fields":{"online.domains":["example.com"],"company.business_emails":["held.person@gmail.com"]},"records":{"employees":[{"match":{"work_emails":"jane.doe@example.com"},"fields":{"full_name":"Jane Doe","work_emails":["jane.doe@example.com"],"work_phones":["+1 555 0100"],"work_account_names":["jdoe"]}}]}})
        report=reports_service.create_report({"title":"Atlas pentest"})
        reports_service.update_report(report["id"],{"options":{"osint_personal":"full"}})
        reports_service.target_link(report["id"],[{"target_id":self.target_id,"profile_id":self.workspace_id}])
        self.report_id=report["id"]
        osint_report.section_add(self.report_id)
        refs=[ref for ref,entity in view.project(self.row()).entities.items() if entity["type"] in ("person","email","username","phone")]
        self.finding=osint_findings.add_to_finding(self.store(),self.target_id,refs,self.report_id)
        self.assertGreaterEqual(self.finding["evidence"],1)
    def report(self):return self.reports.get_report(self.report_id)
    def set_mode(self,mode):self.reports.update_report(self.report_id,{"options":{"osint_personal":mode}})
    def texts(self):
        report=self.report()
        doc=self.export.prepare(report)
        markdown=self.export.markdown_from_doc(doc)[0]
        return {"json":json.dumps(self.export.build_json(report),ensure_ascii=False),"bundle":json.dumps(self.export.build_bundle([report]),ensure_ascii=False),"markdown":markdown,"html":self.export.html_from_doc(doc)}
    def test_full_by_choice_shows_the_values_everywhere(self):
        for name,text in self.texts().items():
            self.assertIn("jane.doe@example.com",text,name)
        self.assertIn("held.person@gmail.com",self.texts()["json"])
    def test_a_later_switch_to_masked_reaches_every_export_without_a_refresh(self):
        self.set_mode("masked")
        for name,text in self.texts().items():
            for value in REPORT_PERSONAL:self.assertNotIn(value,text,name+": "+value)
        self.assertIn("j***@example.com",self.texts()["json"])
        self.assertIn("example.com",self.texts()["markdown"])
    def test_a_later_switch_to_omitted_reaches_every_export(self):
        self.set_mode("omitted")
        for name,text in self.texts().items():
            for value in REPORT_PERSONAL+("j***@example.com",):self.assertNotIn(value,text,name+": "+value)
    def test_the_export_option_wins_over_the_stored_mode(self):
        report=self.report()
        text=json.dumps(self.export.build_json(report,{"osint_personal":"masked"}),ensure_ascii=False)
        for value in REPORT_PERSONAL:self.assertNotIn(value,text,value)
    def test_raw_osint_output_is_left_out_unless_full_and_the_hash_stays(self):
        from Cores.Services import osint_ai
        full=[row for row in self.export.build_json(self.report())["evidence"] if osint_ai.is_osint_evidence(row)]
        self.assertEqual(1,len(full))
        self.assertIn("jane.doe@example.com",full[0]["content"])
        self.set_mode("masked")
        masked=[row for row in self.export.build_json(self.report())["evidence"] if osint_ai.is_osint_evidence(row)]
        self.assertEqual(1,len(masked))
        self.assertNotIn("found",masked[0]["content"])
        self.assertIn("left out",masked[0]["content"])
        self.assertEqual(full[0]["meta"]["sha256"],masked[0]["meta"]["sha256"])
        self.assertEqual(full[0]["uid"],masked[0]["uid"])
    def test_other_text_of_the_report_is_not_touched(self):
        self.reports.add_section(self.report_id,{"kind":"custom","title":"Contacts","content":"<p>Client contact: ciso@client.example</p>"})
        self.reports.add_finding(self.report_id,{"title":"Weak TLS","severity":"low","description":"<p>Reported to it-security@client.example</p>"})
        self.set_mode("masked")
        text=self.texts()["json"]
        self.assertIn("ciso@client.example",text)
        self.assertIn("it-security@client.example",text)
        stored=self.report()
        self.assertIn("jane.doe@example.com",json.dumps(stored["sections"]))
class RawOutputForEveryImportTests(OsintCase):
    authorized=False
    def evidence(self,uid):
        from Cores.Services import evidence_service
        return evidence_service.get(uid)
    def test_sources_outside_the_osint_gate_keep_their_raw_output_too(self):
        for source,raw in (("amass","vpn.example.com (FQDN) --> a_record --> 203.0.113.9"),("subfinder","mail.example.com\nvpn.example.com"),("dnsx","www.example.com [A] [203.0.113.10]"),("crtsh","{\"name_value\":\"shop.example.com\"}"),("nmap","Nmap scan report for 203.0.113.9")):
            batch={"source":source,"label":source+" run","raw_output":raw,"fields":{"network.subdomains":["%s.example.com"%source]}}
            self.assertFalse(policy.applies(ingest.normalize_batch(batch)),source)
            summary=ingest.commit(self.store(),self.target_id,batch)
            self.assertTrue(summary.get("evidence_uid"),source)
            found=self.evidence(summary["evidence_uid"])
            self.assertEqual(raw.replace("\r\n","\n").strip(),found["content"].strip(),source)
            self.assertEqual("ok",found["integrity"]["state"],source)
            self.assertEqual(summary["evidence_uid"],self.profile()["imports"][-1]["evidence_uid"],source)
            self.assertIn("secrets-removed",found["meta"]["tags"])
    def test_that_raw_output_is_redacted_before_sealing(self):
        from Cores.Services import evidence_service
        with mock.patch.object(evidence_service,"redact_enabled",lambda:False):summary=ingest.commit(self.store(),self.target_id,{"source":"subfinder","raw_output":"vpn.example.com\npassword=FakeTest123!\nAuthorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789","fields":{"network.subdomains":["vpn.example.com"]}})
        content=self.evidence(summary["evidence_uid"])["content"]
        self.assertNotIn("FakeTest123!",content)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz0123456789",content)
        self.assertIn("vpn.example.com",content)
    def test_an_import_without_raw_output_keeps_nothing_and_a_failed_one_cleans_up(self):
        from Cores.Services import evidence_service,targets_service
        summary=ingest.commit(self.store(),self.target_id,{"source":"subfinder","fields":{"network.subdomains":["a.example.com"]}})
        self.assertEqual("",summary.get("evidence_uid",""))
        before=len(evidence_service.list_evidence({}))
        with mock.patch.object(targets_service.Store,"mutate",lambda *args,**kwargs:(False,"Save failed",None)):
            with self.assertRaises(ValueError):ingest.commit(self.store(),self.target_id,{"source":"subfinder","raw_output":"b.example.com","fields":{"network.subdomains":["b.example.com"]}})
        self.assertEqual(before,len(evidence_service.list_evidence({})))
if __name__=="__main__":unittest.main()
