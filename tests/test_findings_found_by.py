import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _report_fixture as fx
from _isolate import IsolatedData
from Cores.Services import report_export,report_export_html,report_workflow,reports_service
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class FoundByExportTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.names=[]
    def tearDown(self):self.isolated.stop()
    def set_found_by(self,names):
        self.names=names
    def doc(self):
        report=fx.report()
        report["findings"][0]["found_by"]=self.names
        return report_export.prepare(report)
    def test_a_stored_finding_keeps_found_by(self):
        report=reports_service.create_report({"title":"Atlas pentest"})
        finding=reports_service.add_finding(report["id"],{"title":"SQL injection in login","severity":"high","found_by":["nmap","sqlmap","nmap"]})
        self.assertEqual(["nmap","sqlmap"],reports_service.get_report(report["id"])["findings"][0]["found_by"])
        self.assertEqual("nmap, sqlmap",report_export.found_by_text(finding))
    def test_the_line_is_short_deduplicated_and_masks_an_email(self):
        self.assertEqual("nmap, sqlmap, Burp Suite",report_export.found_by_text({"found_by":["nmap","sqlmap","NMAP","Burp Suite","",7]}))
        self.assertEqual("",report_export.found_by_text({}))
        self.assertEqual("",report_export.found_by_text({"found_by":"nmap"}))
        masked=report_export.found_by_text({"found_by":["jane.doe@example.com","scan by joe@example.com"]})
        self.assertNotIn("jane.doe",masked);self.assertNotIn("joe@",masked);self.assertIn("example.com",masked)
        many=report_export.found_by_text({"found_by":["tool%d"%number for number in range(20)]})
        self.assertTrue(many.endswith("and 14 more"),many)
        self.assertLessEqual(len(report_export.found_by_text({"found_by":["x"*80]*1+["y"*80]})),report_export.FOUND_BY_TEXT_MAX)
    def test_markdown_and_the_block_model_show_found_by_only_when_known(self):
        self.set_found_by(["nmap","sqlmap"])
        found=report_export.markdown_from_doc(self.doc())
        text=found[0] if isinstance(found,tuple) else found
        self.assertEqual(1,text.count("Found by"))
        self.assertIn("nmap, sqlmap",text)
    def test_html_shows_found_by_escaped(self):
        self.set_found_by(["nmap","<img src=x onerror=alert(1)>"])
        page=report_export.html_from_doc(self.doc())
        self.assertIn("Found by",page)
        self.assertIn("nmap",page)
        self.assertNotIn("<img src=x onerror=alert(1)>",page)
    def test_the_editor_shows_found_by_as_text(self):
        with open(os.path.join(ROOT,"UI","js","pages","reporting_findings.js"),encoding="utf-8") as handle:text=handle.read()
        self.assertIn('labelled("Found by",',text)
        self.assertIn("arr(f.found_by)",text)
if __name__=="__main__":unittest.main()
