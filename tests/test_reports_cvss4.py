import json,os,re,unittest
from _isolate import IsolatedData
from Cores.Services import cvss,cvss4
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES=os.path.join(ROOT,"tests","fixtures","cvss4")
def load_fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return json.load(handle)
class Cvss4ScoreTests(unittest.TestCase):
    def test_first_published_examples(self):
        examples=load_fixture("first_examples.json")["examples"]
        self.assertGreaterEqual(len(examples),50)
        for vector,expected in examples:
            result=cvss.calc(vector)
            self.assertTrue(result["valid"],vector)
            self.assertEqual(float(expected),result["score"],vector)
            self.assertEqual("4.0",result["version"])
            self.assertEqual(cvss.severity(expected),result["severity"],vector)
    def test_reference_calculator_scores(self):
        vectors=load_fixture("reference_scores.json")["vectors"]
        self.assertGreaterEqual(len(vectors),2000)
        wrong=[(v,s,cvss4.calc(v)["score"]) for v,s in vectors if cvss4.calc(v)["score"]!=float(s)]
        self.assertEqual([],wrong[:10])
    def test_specification_samples_are_valid(self):
        for vector in ("CVSS:4.0/AV:A/AC:H/AT:P/PR:L/UI:P/VC:H/VI:H/VA:H/SC:L/SI:L/SA:L/E:P","CVSS:4.0/AV:L/AC:H/AT:N/PR:N/UI:A/VC:N/VI:N/VA:L/SC:H/SI:H/SA:H/CR:H/IR:H/AR:M/MAV:N/MAC:L/MAT:P/MPR:L/MUI:A/MVC:N/MVI:H/MVA:L/MSC:L/MSI:S/MSA:H",
            "CVSS:4.0/AV:P/AC:H/AT:P/PR:L/UI:P/VC:H/VI:H/VA:H/SC:L/SI:L/SA:L/E:A/S:P/AU:Y/R:A/V:D/RE:L/U:Red","CVSS:4.0/AV:N/AC:L/AT:N/PR:H/UI:N/VC:L/VI:L/VA:N/SC:N/SI:N/SA:N/E:U/CR:L/IR:X/AR:L/MAV:A/MAC:H/MAT:N/MPR:N/MUI:P/MVC:X/MVI:N/MVA:H/MSC:N/MSI:L/MSA:S/S:N/AU:N/R:I/V:C/RE:H/U:Green"):
            self.assertTrue(cvss.calc(vector)["valid"],vector)
    def test_specification_invalid_samples(self):
        for vector in ("CVSS:4.0/AV:F/AC:L/AT:N/PR:N/UI:N/VC:N/VI:L/VA:N/SC:N/SI:N/SA:N","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:N/VA:N/SC:N/SI:N/SA:N/E:A/E:X","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/ui:N/VC:N/VI:L/VA:N/SC:N/SI:N/SA:N",
            "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:L/SC:N/SI:N/SA:N","CVSS:4.0/AC:L/AV:N/PR:H/UI:N/VC:L/VI:L/VA:N/SC:N/SI:N/SA:N/CR:L/IR:X/AR:L/RE:H/MAV:A/MAC:H/MAT:N/MPR:N/MUI:P/AT:N/MVC:X/MVI:N/MVA:H/MSC:N/MSI:L/MSA:S/E:U/S:N/AU:N/R:I/V:C/U:Green",
            "CVSS:4.0/","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/ZZ:1","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/MSC:S","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/U:red"):
            result=cvss.calc(vector)
            self.assertFalse(result["valid"],vector)
            self.assertIsNone(result["score"])
            self.assertTrue(result["error"])
        self.assertFalse(cvss.calc("AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N")["valid"])
    def test_vector_is_normalised_and_not_defined_values_dropped(self):
        result=cvss.calc("  CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:X/CR:X/MAV:X/S:X \n")
        self.assertEqual("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N",result["vector"])
        self.assertEqual(9.3,result["score"])
        self.assertEqual("CVSS-B",result["nomenclature"])
        self.assertEqual("CVSS-BT",cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:U")["nomenclature"])
        self.assertEqual("CVSS-BTE",cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:U/MAV:L")["nomenclature"])
        self.assertEqual("CVSS-BE",cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/CR:L")["nomenclature"])
    def test_no_impact_scores_zero(self):
        self.assertEqual(0.0,cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:N/VA:N/SC:N/SI:N/SA:N")["score"])
        self.assertEqual("info",cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:N/VA:N/SC:N/SI:N/SA:N")["severity"])
    def test_highest_vector_scores_ten(self):
        self.assertEqual(10.0,cvss.calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:H/SI:H/SA:H")["score"])
        self.assertEqual("000000",cvss4.macro_vector(cvss4.parse("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:H/SI:H/SA:H/MSI:S")[0]))
    def test_lookup_table_matches_the_javascript_copy(self):
        with open(os.path.join(ROOT,"UI","js","pages","reporting_cvss4_data.js"),encoding="utf-8") as handle:text=handle.read()
        match=re.match(r"const ReportCvss4Data=(\{.*?\n\})\n",text,re.S)
        self.assertIsNotNone(match)
        self.assertEqual(cvss4.data(),json.loads(match.group(1)))
        self.assertEqual(270,len(cvss4.data()["lookup"]))
        self.assertTrue(os.path.isfile(os.path.join(ROOT,"Assets","cvss","LICENSE.txt")))
    def test_cvss31_results_are_unchanged(self):
        result=cvss.calc("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H")
        self.assertEqual((True,9.8,"critical","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H","3.1"),(result["valid"],result["score"],result["severity"],result["vector"],result["version"]))
        self.assertIn("4.0",cvss.calc("CVSS:2.0/AV:N/AC:L/Au:N/C:P/I:P/A:P")["error"])
    def test_finding_keeps_a_cvss4_vector_and_score(self):
        iso=IsolatedData();iso.start()
        try:
            from Cores.Services import reports_service as svc
            report=svc.create_report({"title":"CVSS 4.0"})
            finding=svc.add_finding(report["id"],{"title":"Spraying","cvss_vector":"CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:X"})
            self.assertEqual("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N",finding["cvss_vector"])
            self.assertEqual(9.3,finding["cvss_score"])
            self.assertEqual("critical",finding["severity"])
            low=svc.add_finding(report["id"],{"title":"Low","cvss_vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N"})
            ordered=svc.sort_findings(report["id"],"cvss")
            self.assertEqual([finding["id"],low["id"]],[f["id"] for f in ordered])
            from Cores.Bridge.reports_api import ReportsAPI
            self.assertEqual(9.3,ReportsAPI().cvss_calc("CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N")["score"])
        finally:iso.stop()
class Cvss4ExportTests(unittest.TestCase):
    def test_exports_carry_the_cvss4_vector(self):
        import _report_fixture as fx
        from Cores.Services import report_export as rx
        vector="CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:P"
        report=fx.report()
        report["findings"][0].update({"cvss_vector":vector,"cvss_score":cvss.calc(vector)["score"]})
        doc=rx.prepare(report,{})
        page=rx.html_from_doc(doc)
        self.assertIn(vector,page)
        self.assertIn("CVSS v4.0",page)
        markdown,_files=rx.markdown_from_doc(doc)
        self.assertIn(vector,markdown)
        result=rx.build_sarif(doc)["runs"][0]["results"][0]["properties"]
        self.assertEqual((vector,"4.0"),(result["cvssVector"],result["cvssVersion"]))
if __name__=="__main__":unittest.main()
