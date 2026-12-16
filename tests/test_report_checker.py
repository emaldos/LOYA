import copy,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import report_checker as checker
class CheckerCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.report=fx.report()
    def tearDown(self):self.iso.stop()
    def codes(self,result,level=None):return [issue["code"] for issue in result["issues"] if level is None or issue["severity"]==level]
    def find(self,result,code):return [issue for issue in result["issues"] if issue["code"]==code]
class PureHelperTests(unittest.TestCase):
    def test_cvss_bands_follow_the_standard_ranges(self):
        self.assertEqual(["info","low","low","medium","medium","high","high","critical","critical"],[checker.cvss_band(score) for score in (0,0.1,3.9,4.0,6.9,7.0,8.9,9.0,10)])
        self.assertEqual("",checker.cvss_band("abc"));self.assertEqual("",checker.cvss_band(11))
    def test_plain_text_leaves_masked_spans_out(self):
        self.assertNotIn("hunter2",checker.plain_text('<p>Password was <span class="rpt-redact">hunter2</span> then.</p>'))
    def test_name_variants(self):
        self.assertTrue(checker.name_variant("ACME","Acme Corp"))
        self.assertTrue(checker.name_variant("Acme Corporation","Acme Corp"))
        self.assertTrue(checker.name_variant("A.C.M.E","ACME Corp"))
        self.assertFalse(checker.name_variant("ACME Corp","ACME Corp"))
        self.assertFalse(checker.name_variant("ACME","ACME Corp"))
        self.assertFalse(checker.name_variant("Other","ACME Corp"))
class CheckTests(CheckerCase):
    def test_result_shape_and_order(self):
        result=checker.check(self.report,{})
        self.assertEqual({"error","warning","info"},set(result["counts"]))
        self.assertEqual(result["total"],len(result["issues"]))
        self.assertEqual(sorted(result["issues"],key=lambda issue:checker.LEVELS.index(issue["severity"])),result["issues"])
        for issue in result["issues"]:
            self.assertIn(issue["severity"],checker.LEVELS)
            self.assertIn(issue["target"]["kind"],("finding","section","details","report"))
            self.assertTrue(issue["message"])
        self.assertFalse(result["ok"])
    def test_report_not_found(self):
        with self.assertRaises(ValueError):checker.check(None)
    def test_finding_without_evidence(self):
        result=checker.check(self.report,{})
        rows=self.find(result,"no_evidence")
        self.assertEqual([104],[row["target"]["id"] for row in rows])
        self.assertEqual("warning",rows[0]["severity"])
        self.report["findings"][0]["evidence"]=[];self.report["findings"][0]["steps"]="<p>none</p>"
        rows=self.find(checker.check(self.report,{}),"no_evidence")
        self.assertEqual({"error","warning"},{row["severity"] for row in rows})
        self.assertEqual("finding",rows[0]["target"]["kind"])
    def test_inline_evidence_counts(self):
        self.report["findings"][3]["steps"]='<figure class="rpt-ev" data-evidence="ev-nmap"><pre>x</pre></figure>'
        self.assertEqual([],self.find(checker.check(self.report,{}),"no_evidence"))
    def test_cvss_does_not_match_the_severity(self):
        rows=self.find(checker.check(self.report,{}),"cvss_mismatch")
        self.assertEqual([102],[row["target"]["id"] for row in rows])
        self.assertIn("5.4",rows[0]["message"]);self.assertIn("Medium",rows[0]["message"])
        self.report["findings"][1]["severity"]="medium"
        self.assertEqual([],self.find(checker.check(self.report,{}),"cvss_mismatch"))
        self.report["findings"][1]["cvss_score"]=12
        self.assertEqual(["error"],[row["severity"] for row in self.find(checker.check(self.report,{}),"cvss_range")])
    def test_placeholders_left(self):
        rows=self.find(checker.check(self.report,{}),"placeholder")
        self.assertEqual(1,len(rows));self.assertIn("{{nope}}",rows[0]["message"]);self.assertEqual("error",rows[0]["severity"])
        self.assertEqual({"kind":"section","id":2,"uid":"s-ex"},rows[0]["target"])
        self.report["sections"][3]["content"]="<p>TODO write this. See [[link later]] and [Tool name and version].</p>"
        self.report["findings"][0]["impact"]="<p>{{client_contact}} and {{engagement}}</p>"
        self.report["meta"]["client_contact"]=""
        messages=" | ".join(row["message"] for row in self.find(checker.check(self.report,{}),"placeholder"))
        for expected in ("TODO","[[link later]]","[Tool name and version]","{{client_contact}} has no value yet"):self.assertIn(expected,messages)
        self.assertNotIn("{{engagement}}",messages);self.assertNotIn("{{client}}",messages)
    def test_element_placeholder_left(self):
        self.report["findings"][0]["remediation"]="<p>Restrict access to {target ip} on the firewall.</p>"
        messages=[row["message"] for row in self.find(checker.check(self.report,{}),"placeholder")]
        self.assertTrue(any("{target ip}" in message for message in messages),messages)
    def test_sections_empty_hidden_and_needed_by_the_template(self):
        result=checker.check(self.report,{})
        self.assertEqual([8],[row["target"]["id"] for row in self.find(result,"section_hidden_info")])
        self.assertEqual([],self.find(result,"section_empty"))
        self.report["sections"][3]["content"]="<p> </p>"
        self.assertEqual([4],[row["target"]["id"] for row in self.find(checker.check(self.report,{}),"section_empty")])
        self.report["sections"][5]["hidden"]=True
        result=checker.check(self.report,{})
        self.assertEqual(["error"],[row["severity"] for row in self.find(result,"findings_section")])
    def test_template_sections(self):
        from Cores.Services import reports_service
        template=reports_service.template_get(self.report["template_id"])
        kinds=[section["kind"] for section in template["sections"] if section["kind"]!="custom"]
        self.assertTrue(kinds)
        report=copy.deepcopy(self.report)
        report["sections"]=[section for section in report["sections"] if section["kind"]!=kinds[0]]
        self.assertTrue(self.find(checker.check(report,{}),"section_missing"))
        present=[section for section in self.report["sections"] if section["kind"] in kinds and not section["hidden"]]
        if present:
            report=copy.deepcopy(self.report)
            for section in report["sections"]:
                if section["kind"]==present[0]["kind"]:section["hidden"]=True
            self.assertTrue(self.find(checker.check(report,{}),"section_hidden"))
    def test_unmasked_secret(self):
        self.assertEqual([],self.find(checker.check(self.report,{}),"secret"))
        self.report["findings"][0]["steps"]="<p>Log in with mysql --password=Sup3rS3cretValue9 -u root</p>"
        rows=self.find(checker.check(self.report,{}),"secret")
        self.assertEqual(["error"],[row["severity"] for row in rows])
        self.assertEqual(101,rows[0]["target"]["id"])
        self.assertNotIn("Sup3rS3cretValue9",str(rows))
        self.report["findings"][0]["steps"]='<p>Log in with mysql <span class="rpt-redact">--password=Sup3rS3cretValue9</span></p>'
        self.assertEqual([],self.find(checker.check(self.report,{}),"secret"))
    def test_code_blocks_are_masked_by_the_export_so_only_prose_counts(self):
        self.report["findings"][0]["steps"]="<pre>mysql --password=Sup3rS3cretValue9 -u root</pre>"
        self.assertEqual([],self.find(checker.check(self.report,{"redact":True}),"secret"))
        self.assertEqual([101],[row["target"]["id"] for row in self.find(checker.check(self.report,{"redact":False}),"secret")])
    def test_masking_switched_off_is_a_warning(self):
        self.assertEqual(["warning"],[row["severity"] for row in self.find(checker.check(self.report,{"redact":False}),"masking_off")])
        self.assertEqual([],self.find(checker.check(self.report,{"redact":True}),"masking_off"))
    def test_client_name_spelled_two_ways(self):
        self.assertEqual([],self.find(checker.check(self.report,{}),"client_name"))
        self.report["sections"][1]["content"]+="<p>The team thanks Acme Corporation for its help. ACME Corp staff were helpful.</p>"
        rows=self.find(checker.check(self.report,{}),"client_name")
        self.assertEqual(1,len(rows));self.assertIn("Acme Corporation",rows[0]["message"]);self.assertEqual("warning",rows[0]["severity"])
        self.report["meta"]["project"]={"uid":"","client":"ACME Corporation"}
        self.assertEqual(2,len(self.find(checker.check(self.report,{}),"client_name")))
        self.report["meta"]["client"]=""
        self.assertTrue(self.find(checker.check(self.report,{}),"client_missing"))
    def test_dates_outside_the_test_window(self):
        result=checker.check(self.report,{})
        for code in ("dates_order","report_date","evidence_date","retest_date","text_date"):self.assertEqual([],self.find(result,code),code)
        self.report["_evidence"][1]["started_at"]="2026-12-02T10:00:00+00:00"
        self.report["findings"][1]["retest_date"]="2026-10-01"
        self.report["findings"][3]["description"]="<p>Seen on 2025-01-05 and on 2026-11-18.</p>"
        result=checker.check(self.report,{})
        self.assertEqual([101],[row["target"]["id"] for row in self.find(result,"evidence_date")])
        self.assertEqual([102],[row["target"]["id"] for row in self.find(result,"retest_date")])
        rows=self.find(result,"text_date")
        self.assertEqual(1,len(rows));self.assertIn("2025-01-05",rows[0]["message"]);self.assertEqual("info",rows[0]["severity"])
        self.report["meta"]["report_date"]="2026-11-18"
        self.assertEqual(["warning"],[row["severity"] for row in self.find(checker.check(self.report,{}),"report_date")])
        self.report["meta"]["start_date"]="2026-11-25"
        self.assertEqual(["error"],[row["severity"] for row in self.find(checker.check(self.report,{}),"dates_order")])
    def test_project_dates(self):
        self.report["meta"]["project"]={"uid":"","start_date":"2026-11-17","end_date":"2026-11-19"}
        self.assertEqual(2,len(self.find(checker.check(self.report,{}),"project_dates")))
    def test_no_test_window_is_a_note(self):
        self.report["meta"]["start_date"]="";self.report["meta"]["end_date"]=""
        self.assertEqual(["info"],[row["severity"] for row in self.find(checker.check(self.report,{}),"dates_missing")])
    def test_duplicate_titles(self):
        self.assertEqual([],self.find(checker.check(self.report,{}),"duplicate_title"))
        self.report["findings"][4]["title"]="  missing   SECURITY headers "
        rows=self.find(checker.check(self.report,{}),"duplicate_title")
        self.assertEqual([105],[row["target"]["id"] for row in rows])
    def test_status_filter_limits_the_findings(self):
        result=checker.check(self.report,{"findings_status":["open"]})
        self.assertEqual([],self.find(result,"cvss_mismatch"));self.assertEqual([],self.find(result,"no_evidence"))
    def test_clean_report(self):
        report=self.report
        report["sections"]=[section for section in report["sections"] if not section["hidden"]]
        report["sections"][1]["content"]="<p>Summary for {{client}}.</p>"
        report["findings"]=report["findings"][:1]
        report["template_id"]="blank"
        result=checker.check(report,{})
        self.assertEqual([],result["issues"],result["issues"])
        self.assertTrue(result["ok"]);self.assertTrue(result["clean"])
class BridgeTests(CheckerCase):
    def test_check_through_the_bridge(self):
        from Cores.Bridge import reports_io_api
        from Cores.Services import reports_service
        source=self.report
        created=reports_service.create_report({"title":source["title"],"template_id":"blank","meta":source["meta"],"sections":source["sections"],"findings":[{key:value for key,value in finding.items() if key!="evidence"} for finding in source["findings"]]})
        result=reports_io_api.ReportsIOAPI().check(created["id"])
        self.assertEqual(created["id"],result["report_id"])
        self.assertIn("cvss_mismatch",self.codes(result))
        ids={finding["id"] for finding in created["findings"]}
        self.assertTrue(all(issue["target"]["id"] in ids for issue in result["issues"] if issue["target"]["kind"]=="finding"))
        with self.assertRaises(ValueError):reports_io_api.ReportsIOAPI().check(999999)
if __name__=="__main__":unittest.main()
