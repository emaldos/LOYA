import json,os,shutil,subprocess,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _osint_fixture import OsintCase
from Cores.Services import osint_findings,osint_glue,osint_report,reports_service,security_service
from Cores.Services.osint import actions,links,model,view
from Cores.Services.projects import model as project_model
from Cores.Services.projects import overview as project_overview
from Cores.Services.projects import store as projects_store
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES=("Cores/Services/osint_glue.py","Cores/Services/osint_findings.py","Cores/Services/osint_report.py","Cores/Bridge/osint_glue_api.py","UI/js/pages/osint_glue_core.js","UI/js/pages/osint_glue.js","UI/css/pages/osint_glue.css","tests/test_osint_findings.py","tests/test_osint_report_section.py","tests/js/osint_note_insert.js","tests/js/fake_dom.js")
PERSONAL=("jane.doe@example.com","Jane Doe","jdoe")
LINES=("domain example.com","email jane.doe@example.com",'person "Jane Doe"',"account github:jdoe","host 203.0.113.9")
class GlueCase(OsintCase):
    def setUp(self):
        super().setUp()
        for line in LINES:self.assertTrue(actions.quick_add(self.store(),self.target_id,line)["saved"],line)
        self.projection=view.project(self.row())
        self.refs=[ref for ref in self.projection.entities if ref!=self.projection.root]
        self.by_type={entity["type"]:ref for ref,entity in self.projection.entities.items() if ref!=self.projection.root}
        patch=mock.patch.object(security_service,"log_audit_event")
        self.logged=patch.start();self.addCleanup(patch.stop)
    def report(self,options=None):
        report=reports_service.create_report({"title":"Atlas pentest"})
        if options:report=reports_service.update_report(report["id"],{"options":options})
        return report
    def exports(self):return [call.args[1] for call in self.logged.call_args_list if call.args[0]=="osint_export"]
class FindingTemplatesTest(GlueCase):
    def test_the_library_gets_the_osint_templates_once(self):
        library={entry["uid"]:entry for entry in reports_service.library_list()}
        for uid in osint_findings.TEMPLATE_UIDS:
            self.assertIn(uid,library)
            self.assertEqual(("OSINT",True),(library[uid]["category"],library[uid]["builtin"]))
        self.assertEqual(5,len(osint_findings.TEMPLATE_UIDS))
        titles=" ".join(library[uid]["title"] for uid in osint_findings.TEMPLATE_UIDS).lower()
        for word in ("email","breach","subdomain","metadata","staff"):self.assertIn(word,titles)
        entry=reports_service.library_get("builtin-osint-breach-credentials")
        self.assertEqual("high",entry["severity"])
        for field in ("description","impact","remediation","steps"):self.assertTrue(entry[field],field)
        self.assertIn("osint",entry["tags"])
        self.assertTrue(entry["cvss_vector"].startswith("CVSS:3.1/"))
        reports_service.library_delete("builtin-osint-document-metadata")
        self.assertNotIn("builtin-osint-document-metadata",{entry["uid"] for entry in reports_service.library_list()})
        self.assertEqual(4,len([entry for entry in reports_service.library_list() if entry["category"]=="OSINT"]))
    def test_template_text_has_no_personal_data_placeholders_or_long_dashes(self):
        text=json.dumps(osint_findings.TEMPLATES,ensure_ascii=False)
        for word in (chr(0x2014),chr(0x2013),"{{","TODO"):self.assertNotIn(word,text)
        self.assertEqual(set(osint_findings.TEMPLATE_UIDS),set(osint_findings.TEMPLATE_TYPES))
    def test_the_suggestion_follows_the_selected_types(self):
        self.assertEqual("builtin-osint-exposed-emails",osint_findings.suggest(["email","person"]))
        self.assertEqual("builtin-osint-breach-credentials",osint_findings.suggest(["breach"]))
        self.assertEqual("builtin-osint-subdomain-takeover",osint_findings.suggest(["domain","host"]))
        self.assertEqual("builtin-osint-document-metadata",osint_findings.suggest(["document"]))
        self.assertEqual("builtin-osint-staff-exposure",osint_findings.suggest(["account","username"]))
        self.assertEqual("",osint_findings.suggest(["asn"]))
        options=osint_findings.options(self.store(),self.target_id,[self.by_type["domain"],self.by_type["host"]])
        self.assertEqual(["builtin-osint-subdomain-takeover"],[item["uid"] for item in options["templates"] if item["suggested"]])
        self.assertEqual(0,options["personal"])
class AddToFindingTest(GlueCase):
    def test_a_draft_lists_the_entities_masked_and_links_back(self):
        report=self.report()
        out=osint_findings.add_to_finding(self.store(),self.target_id,self.refs,report["id"],"builtin-osint-exposed-emails")
        self.assertEqual((5,3,"masked",5),(out["entities"],out["personal"],out["mode"],out["links"]))
        finding=reports_service.get_finding(out["finding"]["id"])
        self.assertEqual(("Employee work email addresses exposed in public sources","low","open"),(finding["title"],finding["severity"],finding["status"]))
        self.assertEqual({"kind":"osint","ref":self.target_id},finding["source"])
        self.assertIn("osint",finding["tags"])
        self.assertIn("<h4>Affected entities</h4>",finding["description"])
        for shown in ("J. D.","j***@example.com","j*** on GitHub","example.com","203.0.113.9"):self.assertIn(shown,finding["description"])
        text=json.dumps(finding)
        for value in PERSONAL:self.assertNotIn(value,text)
        self.assertEqual({"example.com","203.0.113.9"},{row["value"] for row in finding["affected"]})
        self.assertTrue(finding["impact"] and finding["remediation"])
        stored=[link for link in links.list_for(self.workspace_id,self.target_id) if link["from"]=="fnd:"+finding["uid"]]
        self.assertEqual(set(self.refs),{link["to"] for link in stored})
        self.assertEqual({"mentions"},{link["relation"] for link in stored})
        self.assertTrue(any("mode=masked" in detail and "kind=report" in detail and "reports=1" in detail and "values=5" in detail for detail in self.exports()))
        self.assertEqual([finding["id"]],[item["id"] for item in reports_service.get_report(report["id"])["findings"]])
    def test_the_report_option_decides_between_masked_full_and_omitted(self):
        omitted=self.report({"osint_personal":"omitted"})
        out=osint_findings.add_to_finding(self.store(),self.target_id,self.refs,omitted["id"])
        finding=reports_service.get_finding(out["finding"]["id"])
        self.assertEqual("omitted",out["mode"])
        self.assertIn("3 personal entries left out",finding["description"])
        for value in PERSONAL+("J. D.","j***"):self.assertNotIn(value,finding["description"])
        self.assertIn("example.com",finding["description"])
        self.assertEqual("OSINT finding for Example Corp",finding["title"])
        full=self.report({"osint_personal":"full"})
        out=osint_findings.add_to_finding(self.store(),self.target_id,self.refs,full["id"],"","Custom title")
        finding=reports_service.get_finding(out["finding"]["id"])
        self.assertEqual(("full","Custom title"),(out["mode"],finding["title"]))
        for value in ("jane.doe@example.com","Jane Doe"):self.assertIn(value,finding["description"])
    def test_raw_output_kept_at_import_is_attached_as_evidence(self):
        from Cores.Services.profiles import model as profile_model
        email=self.by_type["email"]
        def change(work):
            profile=profile_model.ensure_profile(work)
            entry=actions.locate(profile,email)["entry"]
            import_id=profile_model.add_import(work,"theharvester","text","theHarvester run","import")
            entry["import_id"]=import_id
            for item in profile["imports"]:
                if item["id"]==import_id:item["evidence_uid"]="a"*32
        ok,message,_result=self.store().mutate(self.target_id,change,"manual")
        self.assertTrue(ok,message)
        found=osint_glue.selection(self.store(),self.target_id,[email],"masked")
        self.assertEqual([{"evidence_uid":"a"*32,"caption":"OSINT raw output: theHarvester run"}],found["evidence"])
        report=self.report()
        out=osint_findings.add_to_finding(self.store(),self.target_id,[email],report["id"])
        self.assertEqual(1,out["evidence"])
        self.assertEqual(["a"*32],[row["evidence_uid"] for row in reports_service.get_finding(out["finding"]["id"])["evidence"]])
    def test_bad_input_is_refused_before_anything_is_written(self):
        report=self.report()
        store=self.store()
        cases=((["rec:employees:r_ffffffffffff"],report["id"],""),([],report["id"],""),(["<script>"],report["id"],""),(self.refs,987654,""),(self.refs,report["id"],"builtin-sqli"),(self.refs,report["id"],"missing-template"),(["x"]*500,report["id"],""))
        for refs,report_id,template in cases:
            with self.assertRaises(ValueError,msg=str((refs[:1],report_id,template))):osint_findings.add_to_finding(store,self.target_id,refs,report_id,template)
        self.assertEqual([],reports_service.get_report(report["id"])["findings"])
        self.assertEqual([],self.exports())
    def test_options_list_masked_items_reports_and_templates(self):
        report=self.report()
        projects_store.link(self.project["id"],[{"kind":"target","ref":self.target_id},{"kind":"report","ref":report["uid"]}],"user")
        other=reports_service.create_report({"title":"Unrelated"})
        options=osint_findings.options(self.store(),self.target_id,self.refs)
        self.assertEqual([(report["id"],True),(other["id"],False)],[(item["id"],item["linked"]) for item in options["reports"]])
        self.assertEqual(5,len(options["templates"]))
        text=json.dumps(options)
        for value in PERSONAL:self.assertNotIn(value,text)
        self.assertEqual(3,options["personal"])
class AddToNoteTest(GlueCase):
    def notes_api(self):
        from Cores.Bridge.api import NotesAPI
        return NotesAPI()
    def test_the_block_is_masked_text_with_one_line_per_entity(self):
        block=osint_glue.note_block(self.store(),self.target_id,self.refs)
        self.assertEqual((5,3,"masked"),(block["count"],block["personal"],block["mode"]))
        self.assertTrue(block["head"].startswith("OSINT: Example Corp (5 entities, "))
        self.assertEqual(5,len(block["lines"]))
        for shown in ("Person: J. D.","Email: j***@example.com","Domain: example.com"):self.assertTrue(any(line.startswith(shown) for line in block["lines"]),shown)
        for value in PERSONAL:
            self.assertNotIn(value,block["html"]);self.assertNotIn(value,block["text"])
        self.assertTrue(block["html"].startswith("<p><strong>OSINT: Example Corp"))
        self.assertIn("Personal values are masked",block["foot"])
        one=osint_glue.note_block(self.store(),self.target_id,[self.by_type["domain"]])
        self.assertEqual(("",1),(one["foot"],one["count"]))
        self.assertIn("(1 entity, ",one["head"])
    def test_full_in_settings_still_masks_notes_and_omitted_leaves_people_out(self):
        with mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,report_personal="full")):
            self.assertEqual("masked",osint_glue.note_block(self.store(),self.target_id,self.refs)["mode"])
        with mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,report_personal="omitted")):
            block=osint_glue.note_block(self.store(),self.target_id,self.refs)
        self.assertEqual("omitted",block["mode"])
        self.assertEqual(3,len(block["lines"]))
        self.assertIn("3 personal entries left out",block["lines"][-1])
        for value in PERSONAL+("J. D.","j***"):self.assertNotIn(value,block["html"])
    def test_hostile_labels_are_escaped_in_the_block(self):
        self.assertTrue(actions.quick_add(self.store(),self.target_id,'document "<img src=x onerror=alert(1)>.pdf"')["saved"])
        projection=view.project(self.row())
        ref=[ref for ref,entity in projection.entities.items() if entity["type"]=="document"][0]
        block=osint_glue.note_block(self.store(),self.target_id,[ref])
        self.assertNotIn("<img",block["html"])
        self.assertIn("&lt;img",block["html"])
    def test_the_block_is_appended_and_the_note_is_linked_to_the_profile(self):
        from Cores.Services import notes_service
        api=self.notes_api()
        saved=api.save(None,"Recon notes","Atlas","<p>Existing text</p>",[],"")
        out=osint_glue.add_to_note(api,self.store(),self.target_id,self.refs,saved["id"])
        self.assertEqual((5,3,"masked",True),(out["count"],out["personal"],out["mode"],out["linked"]))
        self.assertEqual({"id":saved["id"],"name":"Recon notes"},out["note"])
        content=notes_service.note_by_id(saved["id"])["content"]
        self.assertIn("Existing text",content)
        self.assertIn("OSINT: Example Corp",content)
        self.assertIn("j***@example.com",content)
        for value in PERSONAL:self.assertNotIn(value,content)
        self.assertEqual([self.target_id],[target["id"] for target in notes_service.note_target_list(saved["id"],self.workspace_id)])
        osint_glue.add_to_note(api,self.store(),self.target_id,[self.by_type["domain"]],saved["id"])
        self.assertEqual(1,len(notes_service.note_target_list(saved["id"],self.workspace_id)))
        self.assertEqual(2,notes_service.note_by_id(saved["id"])["content"].count("OSINT: Example Corp"))
        self.assertTrue(any("mode=masked" in detail and "reports=0" in detail and "values=5" in detail for detail in self.exports()))
        options=osint_glue.note_options(self.store(),self.target_id,self.refs)
        self.assertEqual(([saved["id"]],[saved["id"]]),([note["id"] for note in options["notes"]],options["linked"]))
        self.assertNotIn("content",options["notes"][0])
    def test_a_missing_note_or_entity_changes_nothing(self):
        api=self.notes_api()
        for note_id in (987654,"x",0,-1,True,None):
            with self.assertRaises(ValueError,msg=str(note_id)):osint_glue.add_to_note(api,self.store(),self.target_id,self.refs,note_id)
        saved=api.save(None,"Recon notes","Atlas","<p>Existing text</p>",[],"")
        with self.assertRaises(ValueError):osint_glue.add_to_note(api,self.store(),self.target_id,["rec:employees:r_ffffffffffff"],saved["id"])
        from Cores.Services import notes_service
        self.assertNotIn("OSINT",notes_service.note_by_id(saved["id"])["content"])
class UseAsElementTest(GlueCase):
    def test_an_entity_offers_the_elements_that_take_its_value(self):
        expected={"domain":"Domain","host":"IPv4","email":"Email","person":"Employee","account":"Username"}
        for type_name,element in expected.items():
            options=osint_glue.element_options(self.store(),self.target_id,self.by_type[type_name])
            self.assertIn(element,[option["element"] for option in options["options"]],type_name)
        person=osint_glue.element_options(self.store(),self.target_id,self.by_type["person"])
        self.assertEqual(("J. D.",True),(person["label"],person["personal"]))
        self.assertNotIn("Jane Doe",json.dumps(person))
    def test_using_a_value_pins_the_element_default(self):
        self.assertTrue(actions.quick_add(self.store(),self.target_id,"host 203.0.113.77")["saved"])
        projection=view.project(self.row())
        second=[ref for ref,entity in projection.entities.items() if entity["label"]=="203.0.113.77"][0]
        out=osint_glue.use_as_element(self.store(),self.target_id,second,"ipv4")
        self.assertEqual(("IPv4","203.0.113.77",False),(out["element"],out["label"],out["multi"]))
        pin=self.profile()["defaults"]["ipv4"]
        self.assertEqual((1,"user"),(len(pin["ids"]),pin["by"]))
        options=osint_glue.element_options(self.store(),self.target_id,second)["options"]
        self.assertTrue([option for option in options if option["element"]=="IPv4"][0]["is_default"])
        self.assertEqual(2,[option for option in options if option["element"]=="IPv4"][0]["candidates"])
        first=osint_glue.use_as_element(self.store(),self.target_id,self.by_type["host"],"IPv4")
        self.assertEqual("203.0.113.9",first["label"])
        self.assertNotEqual(pin["ids"],self.profile()["defaults"]["ipv4"]["ids"])
    def test_an_element_that_does_not_take_the_value_is_refused(self):
        for element in ("Email","","NoSuchElement","<b>"):
            with self.assertRaises(ValueError,msg=element):osint_glue.use_as_element(self.store(),self.target_id,self.by_type["domain"],element)
        with self.assertRaises(ValueError):osint_glue.element_options(self.store(),self.target_id,"rec:domains:r_ffffffffffff")
        with self.assertRaises(ValueError):osint_glue.element_options(self.store(),self.target_id,"not a ref")
        self.assertEqual({},self.profile()["defaults"])
class ProjectEventsTest(GlueCase):
    def test_the_timeline_knows_the_two_osint_kinds(self):
        for kind in ("osint_import","osint_review"):
            self.assertIn(kind,project_model.SYSTEM_EVENT_KINDS)
            self.assertNotIn(kind,project_model.USER_EVENT_KINDS)
        with open(os.path.join(ROOT,"UI","js","pages","projects_timeline.js"),encoding="utf-8") as handle:text=handle.read()
        self.assertIn('osint_import:"globe"',text)
        self.assertIn('osint_review:"check"',text)
    def test_an_import_adds_a_project_event_with_counts_and_no_values(self):
        event=osint_glue.project_event_import(self.workspace_id,self.target_id,{"source":"recon_ng","counts":{"values_new":12,"records_new":1,"records_updated":0},"osint":{"held":2,"credentials":1,"history":14}})
        self.assertEqual(("osint_import","Imported OSINT results (recon ng) into Example Corp","target",self.target_id,"system"),(event["kind"],event["title"],event["ref_kind"],event["ref"],event["source"]))
        self.assertEqual("12 new values, 1 new record, 0 updated records, 2 items held for review, 1 credential sent to Loot, 14 changes in the history",event["detail"])
        timeline=project_overview.timeline(self.project["id"],"",50,["osint_import"])
        self.assertEqual(event["id"],timeline[0]["id"])
        self.assertEqual(len(LINES)+1,len(timeline))
    def test_a_review_adds_an_event_only_when_something_was_decided(self):
        self.assertIsNone(osint_glue.project_event_review(self.workspace_id,self.target_id,"keep",{"kept":0,"skipped":0,"merged":0}))
        event=osint_glue.project_event_review(self.workspace_id,self.target_id,"keep",{"kept":3,"skipped":1,"merged":0,"not_keepable":2})
        self.assertEqual(("osint_review","Reviewed OSINT results (keep) in Example Corp","3 kept, 1 skipped, 2 could not be kept"),(event["kind"],event["title"],event["detail"]))
    def test_without_an_authorizing_project_nothing_is_written_and_nothing_breaks(self):
        from Cores.Services import targets_service
        ok,message,other=targets_service.Store().create_profile_target("No project","organization")
        self.assertTrue(ok,message)
        self.assertIsNone(osint_glue.project_event_import(self.workspace_id,other["id"],{"source":"whois","counts":{"values_new":1}}))
        self.assertIsNone(osint_glue.project_event_import(self.workspace_id,"missing",None))
        self.assertIsNone(osint_glue.project_event_review("other-workspace",self.target_id,"skip",{"skipped":1}))
        broken=osint_glue.project_event_import(self.workspace_id,self.target_id,{"counts":"x","osint":[]})
        self.assertEqual("0 new values, 0 new records, 0 updated records",broken["detail"])
class GlueBridgeTest(GlueCase):
    def test_the_bridge_validates_the_profile_and_passes_through(self):
        from Cores.Bridge.api import NotesAPI
        from Cores.Bridge.osint_glue_api import OsintGlueAPI
        api=OsintGlueAPI(NotesAPI())
        self.assertEqual(5,len(api.preview(self.target_id,self.refs)["items"]))
        self.assertNotIn("row",api.preview(self.target_id,self.refs))
        self.assertEqual(5,len(api.finding_options(self.target_id,self.refs)["templates"]))
        self.assertEqual(5,api.note_options(self.target_id,self.refs)["block"]["count"])
        self.assertTrue(api.element_options(self.target_id,self.by_type["domain"])["options"])
        self.assertEqual(5,api.footprint(self.target_id)["total"])
        self.assertEqual(5,api.report_options(self.target_id)["footprint"]["total"])
        report=self.report()
        self.assertEqual("Atlas pentest",api.add_to_finding(self.target_id,self.refs,report["id"])["report"]["title"])
        self.assertEqual("external_footprint",api.report_section_add(report["id"],self.target_id)["section"]["kind"])
        for call in (lambda:api.preview("../x",self.refs),lambda:api.preview("missing",self.refs),lambda:api.report_section_add(report["id"],"missing"),lambda:OsintGlueAPI().add_to_note(self.target_id,self.refs,1)):
            with self.assertRaises(ValueError):call()
class GlueFilesTest(unittest.TestCase):
    def test_files_follow_the_house_style(self):
        for relative in FILES:
            with open(os.path.join(ROOT,*relative.split("/")),"rb") as handle:data=handle.read()
            self.assertTrue(data,relative)
            self.assertNotIn(b"\r",data,relative)
            text=data.decode("utf-8")
            self.assertNotIn(chr(0x2014),text,relative)
            self.assertNotIn(chr(0x2013),text,relative)
            self.assertNotIn("\n\n",text,relative)
            self.assertNotIn("sty"+"le=",text,relative)
    def test_css_is_one_rule_per_line_and_local(self):
        with open(os.path.join(ROOT,"UI","css","pages","osint_glue.css"),encoding="utf-8") as handle:css=handle.read()
        self.assertNotIn("http",css)
        for line in css.strip().split("\n"):self.assertTrue(line.endswith("}") and line.count("{")==1,line)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_the_note_insert_runner_passes(self):
        done=subprocess.run(["node",os.path.join(ROOT,"tests","js","osint_note_insert.js")],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
