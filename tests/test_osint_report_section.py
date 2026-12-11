import json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _osint_fixture import OsintCase
from Cores.Services import osint_report,report_export,report_sections,reports_service,security_service
from Cores.Services.osint import actions,history,model
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PERSONAL=("jane.doe@example.com","Jane Doe","jdoe","bob.smith@example.com","Bob Smith")
LINES=("domain example.com","email jane.doe@example.com","email bob.smith@example.com",'person "Jane Doe"','person "Bob Smith"',"account github:jdoe","host 203.0.113.9","leak Example2024")
class FootprintCase(OsintCase):
    def setUp(self):
        super().setUp()
        for line in LINES:self.assertTrue(actions.quick_add(self.store(),self.target_id,line)["saved"],line)
        from Cores.Services.profiles import model as profile_model
        ok,message,_result=self.store().mutate(self.target_id,lambda work:profile_model.add_values(work,"network.subdomains",["vpn.example.com","mail.example.com"],"subfinder"),"subfinder")
        self.assertTrue(ok,message)
    def report(self,options=None,link=True):
        report=reports_service.create_report({"title":"Atlas pentest"})
        if options:reports_service.update_report(report["id"],{"options":options})
        if link:reports_service.target_link(report["id"],[{"target_id":self.target_id,"profile_id":self.workspace_id}])
        reports_service.add_section(report["id"],{"kind":"custom","title":"Notes","content":"<p>first</p>"})
        return reports_service.get_report(report["id"])
    def pair(self):return [{"workspace_id":self.workspace_id,"target_id":self.target_id}]
class SectionKindTest(FootprintCase):
    def test_the_kind_is_a_report_section_kind_with_a_title_and_starting_text(self):
        self.assertIn("external_footprint",report_sections.EXTRA_KINDS)
        self.assertIn("external_footprint",reports_service.SECTION_KINDS)
        self.assertNotIn("external_footprint",report_sections.AUTO_KINDS)
        info=reports_service.section_boilerplate("external_footprint")
        self.assertEqual(("external_footprint","External Footprint",False),(info["kind"],info["title"],info["auto"]))
        self.assertIn("{{client}}",info["content"])
        report=self.report(link=False)
        section=reports_service.add_section(report["id"],{"kind":"external_footprint"})
        self.assertEqual(("external_footprint","External Footprint"),(section["kind"],section["title"]))
        self.assertIn("public sources",section["content"])
        with open(os.path.join(ROOT,"UI","js","pages","reporting.js"),encoding="utf-8") as handle:text=handle.read()
        self.assertIn('{kind:"external_footprint",label:"External footprint",auto:false}',text)
        self.assertIn('external_footprint:{icon:"icon-globe"',text)
        self.assertIn('bridgeCall("osintGlue.report_section_add",[rep.id,"",payload.after_id])',text)
        self.assertIn('data-act="footprint-refresh"',text)
class FootprintDataTest(FootprintCase):
    def test_counts_domains_accounts_breaches_and_changes(self):
        data=osint_report.footprint(self.workspace_id,self.row(),"masked")
        counts={item["type"]:item["count"] for item in data["counts"]}
        self.assertEqual({"domain":3,"host":1,"person":2,"email":2,"account":1,"breach":1},counts)
        self.assertEqual((1,["example.com"]),(data["domains"]["total"],data["domains"]["items"]))
        self.assertEqual((2,["mail.example.com","vpn.example.com"]),(data["subdomains"]["total"],sorted(data["subdomains"]["items"])))
        self.assertEqual((1,2,2,[("GitHub",1)]),(data["accounts"]["total"],data["accounts"]["people"],data["accounts"]["emails"],data["accounts"]["platforms"]))
        self.assertEqual(["b***@example.com","j***@example.com"],sorted(data["accounts"]["email_samples"]))
        self.assertEqual((1,"Example2024"),(data["breaches"]["total"],data["breaches"]["items"][0]["name"]))
        self.assertGreaterEqual(data["changes"]["total"],8)
        self.assertEqual(osint_report.CHANGES_MAX,len(data["changes"]["items"]))
        self.assertEqual("high",data["changes"]["items"][0]["severity"])
        self.assertIn("manual",data["sources"])
        self.assertEqual(5,data["personal_total"])
        text=json.dumps(data)
        for value in PERSONAL:self.assertNotIn(value,text)
    def test_omitted_drops_people_and_full_shows_addresses(self):
        omitted=osint_report.footprint(self.workspace_id,self.row(),"omitted")
        self.assertEqual({"domain","host"},{item["type"] for item in omitted["counts"]})
        self.assertEqual((0,[],0),(omitted["accounts"]["total"],omitted["accounts"]["email_samples"],omitted["breaches"]["total"]))
        self.assertFalse([item for item in omitted["changes"]["items"] if item["kind"] in ("account","email","person","leak")])
        markup=osint_report.footprint_html(omitted)
        self.assertIn("[personal data omitted]",markup)
        for value in PERSONAL+("J. D.","j***","Example2024","GitHub"):self.assertNotIn(value,markup)
        full=osint_report.footprint(self.workspace_id,self.row(),"full")
        self.assertEqual(["bob.smith@example.com","jane.doe@example.com"],sorted(full["accounts"]["email_samples"]))
        self.assertEqual("masked",osint_report.footprint(self.workspace_id,self.row(),"bogus")["mode"])
    def test_the_html_is_escaped_and_survives_the_report_sanitizer(self):
        self.assertTrue(actions.quick_add(self.store(),self.target_id,'leak "<script>alert(1)</script> & co"')["saved"])
        markup=osint_report.footprint_html(osint_report.footprint(self.workspace_id,self.row(),"masked"))
        self.assertNotIn("<script",markup)
        self.assertIn("&lt;script&gt;",markup)
        self.assertEqual(markup,reports_service.sanitize_html(markup))
        for heading in ("Entities found","Domains and subdomains","Exposed accounts","Breaches","Notable changes (last 30 days)","Sources"):self.assertIn("<h4>"+heading+"</h4>",markup)
        self.assertIn("Personal values are masked",markup)
        self.assertNotIn(chr(0x2014),markup)
class SectionAddTest(FootprintCase):
    def test_from_the_report_editor_it_uses_the_linked_profiles(self):
        report=self.report()
        with mock.patch.object(security_service,"log_audit_event") as logged:out=osint_report.section_add(report["id"])
        section=out["section"]
        self.assertEqual(("external_footprint","External Footprint","masked",["Example Corp"]),(section["kind"],section["title"],out["mode"],out["profiles"]))
        self.assertEqual([{"workspace_id":self.workspace_id,"target_id":self.target_id}],section["options"]["osint_targets"])
        self.assertEqual("masked",section["options"]["osint_mode"])
        self.assertIn("example.com",section["content"])
        self.assertIn("j***@example.com",section["content"])
        for value in PERSONAL:self.assertNotIn(value,section["content"])
        stored=[item for item in reports_service.get_report(report["id"])["sections"] if item["kind"]=="external_footprint"]
        self.assertEqual([section["id"]],[item["id"] for item in stored])
        details=[call.args[1] for call in logged.call_args_list if call.args[0]=="osint_export"]
        self.assertTrue(any("mode=masked" in detail and "kind=report" in detail and "reports=1" in detail for detail in details))
    def test_from_the_osint_view_it_takes_one_profile_and_a_place(self):
        report=self.report(link=False)
        first=reports_service.get_report(report["id"])["sections"][0]
        out=osint_report.section_add(report["id"],self.pair(),first["id"])
        kinds=[item["kind"] for item in reports_service.get_report(report["id"])["sections"]]
        self.assertEqual("external_footprint",kinds[1])
        self.assertEqual(["Example Corp"],out["profiles"])
    def test_the_report_option_sets_the_mode_and_export_keeps_it(self):
        report=self.report({"osint_personal":"omitted"})
        section=osint_report.section_add(report["id"])["section"]
        self.assertEqual("omitted",section["options"]["osint_mode"])
        for value in PERSONAL+("j***@example.com","J. D."):self.assertNotIn(value,section["content"])
        self.assertIn("[personal data omitted]",section["content"])
        full=self.report({"osint_personal":"full"})
        content=osint_report.section_add(full["id"])["section"]["content"]
        self.assertIn("jane.doe@example.com",content)
        self.assertEqual("full",report_export.personal_mode(reports_service.get_report(full["id"])))
    def test_without_profiles_it_says_what_to_do(self):
        report=self.report(link=False)
        for pairs in (None,[],[{"workspace_id":self.workspace_id,"target_id":"missing"}],[{"workspace_id":"","target_id":self.target_id}],"junk"):
            with self.assertRaises(ValueError,msg=str(pairs)) as caught:osint_report.section_add(report["id"],pairs)
            self.assertIn("Link a profile",str(caught.exception))
        with self.assertRaises(ValueError):osint_report.section_add(987654,self.pair())
        self.assertFalse([item for item in reports_service.get_report(report["id"])["sections"] if item["kind"]=="external_footprint"])
    def test_refresh_rebuilds_the_text_from_the_same_profiles(self):
        report=self.report(link=False)
        section=osint_report.section_add(report["id"],self.pair())["section"]
        reports_service.update_section(section["id"],{"content":"<p>edited by hand</p>"})
        self.assertTrue(actions.quick_add(self.store(),self.target_id,"host 203.0.113.200")["saved"])
        out=osint_report.section_refresh(report["id"],section["id"])
        self.assertEqual(section["id"],out["section"]["id"])
        self.assertIn("2 hosts",out["section"]["content"])
        self.assertNotIn("edited by hand",out["section"]["content"])
        self.assertEqual(self.pair(),out["section"]["options"]["osint_targets"])
        other=reports_service.get_report(report["id"])["sections"][0]
        for section_id in (other["id"],987654,"x"):
            with self.assertRaises(ValueError,msg=str(section_id)):osint_report.section_refresh(report["id"],section_id)
    def test_two_profiles_get_a_heading_each(self):
        from Cores.Services import targets_service
        ok,message,other=targets_service.Store().create_profile_target("Other Corp","organization")
        self.assertTrue(ok,message)
        report=self.report(link=False)
        pairs=self.pair()+[{"workspace_id":self.workspace_id,"target_id":other["id"]}]
        out=osint_report.section_add(report["id"],pairs)
        self.assertEqual(["Example Corp","Other Corp"],out["profiles"])
        self.assertIn("<h3>Example Corp</h3>",out["section"]["content"])
        self.assertIn("<h3>Other Corp</h3>",out["section"]["content"])
        self.assertIn("Public sources show 0 entities for Other Corp.",out["section"]["content"])
    def test_the_section_is_exported_like_any_text_section(self):
        report=self.report()
        osint_report.section_add(report["id"])
        text=json.dumps(report_export.prepare(reports_service.get_report(report["id"]),{}),default=str)
        self.assertIn("External Footprint",text)
        self.assertIn("Entities found",text)
        for value in PERSONAL:self.assertNotIn(value,text)
if __name__=="__main__":unittest.main()
