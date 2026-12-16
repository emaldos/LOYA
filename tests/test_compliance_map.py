import os,json,shutil,zipfile,tempfile,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import compliance_map as cm
from Cores.Services import report_export as rx
from Cores.Services import report_sections as sections
from Cores.Services import reports_service as reports
COMMON_CWES=("CWE-79","CWE-89","CWE-287","CWE-311","CWE-798","CWE-200","CWE-16")
class TableTests(unittest.TestCase):
    def test_every_table_loads(self):
        tables=cm.load_tables()
        self.assertEqual(set(cm.FRAMEWORK_IDS),set(tables["frameworks"]))
        self.assertEqual(["PCI DSS 4.0","ISO/IEC 27001 Annex A 2022","NIST CSF 2.0","OWASP ASVS 4.0.3"],[framework["label"] for framework in cm.frameworks()])
        self.assertTrue(tables["categories"])
    def test_control_ids_are_unique_and_every_mapping_points_at_a_known_control(self):
        for framework_id,file_name in cm.FRAMEWORK_FILES:
            with open(os.path.join(cm.TABLES_FOLDER,file_name),encoding="utf-8") as handle:document=json.load(handle)
            ids=[control["id"] for control in document["controls"]]
            self.assertEqual(len(ids),len(set(ids)),framework_id)
            self.assertTrue(all(control["title"].strip() for control in document["controls"]),framework_id)
            for source in ("cwe","categories"):
                for driver,mapped in document[source].items():
                    self.assertTrue(mapped,driver)
                    self.assertTrue(set(mapped)<=set(ids),f"{framework_id} {driver}")
            for driver in document["cwe"]:self.assertRegex(driver,r"^CWE-\d+$")
    def test_category_ids_match_between_files(self):
        known={category["id"] for category in cm.load_tables()["categories"]}
        for framework in cm.load_tables()["frameworks"].values():self.assertTrue(set(framework["categories"])<=known,framework["id"])
    def test_no_dashes_that_the_style_forbids(self):
        for name in os.listdir(cm.TABLES_FOLDER):
            with open(os.path.join(cm.TABLES_FOLDER,name),encoding="utf-8") as handle:text=handle.read()
            self.assertNotIn("\u2014",text,name);self.assertNotIn("\u2013",text,name);self.assertNotIn("\r",text,name)
    def test_duplicate_control_id_is_refused(self):
        folder=tempfile.mkdtemp(prefix="loya_cm_")
        try:
            for name in os.listdir(cm.TABLES_FOLDER):shutil.copy(os.path.join(cm.TABLES_FOLDER,name),folder)
            path=os.path.join(folder,"nist_csf_2_0.json")
            with open(path,encoding="utf-8") as handle:document=json.load(handle)
            document["controls"].append(dict(document["controls"][0]))
            with open(path,"w",encoding="utf-8") as handle:json.dump(document,handle)
            with self.assertRaises(ValueError):cm.load_tables(folder)
        finally:shutil.rmtree(folder,ignore_errors=True)
class MappingTests(unittest.TestCase):
    def ids(self,result,framework_id):return [control["id"] for control in result["controls"][framework_id]]
    def test_common_cwes_map_to_every_framework(self):
        for cwe in COMMON_CWES:
            result=cm.map_finding({"title":"x","cwe":cwe})
            self.assertEqual([{"kind":"cwe","id":cwe,"label":cwe}],result["bases"],cwe)
            for framework_id in cm.FRAMEWORK_IDS:
                self.assertTrue(result["controls"][framework_id],f"{cwe} {framework_id}")
                for control in result["controls"][framework_id]:self.assertEqual([cwe],control["basis"])
    def test_known_rows(self):
        xss=cm.map_finding({"cwe":"CWE-79"});sql=cm.map_finding({"cwe":"89"})
        self.assertIn("6.2.4",self.ids(xss,"pci_dss"));self.assertIn("A.8.28",self.ids(xss,"iso_27001"));self.assertIn("PR.PS-06",self.ids(xss,"nist_csf"));self.assertIn("V5.3",self.ids(xss,"owasp_asvs"))
        self.assertIn("V5.3",self.ids(sql,"owasp_asvs"))
        secret=cm.map_finding({"cwe":"CWE-798"})
        self.assertEqual(["8.6.2"],self.ids(secret,"pci_dss"));self.assertIn("V6.4",self.ids(secret,"owasp_asvs"))
        self.assertEqual(["8.3.1"],self.ids(cm.map_finding({"cwe":"CWE-287"}),"pci_dss"))
        self.assertEqual(["PR.DS-01","PR.DS-02"],self.ids(cm.map_finding({"cwe":"CWE-311"}),"nist_csf"))
        self.assertEqual(["A.8.9"],self.ids(cm.map_finding({"cwe":"CWE-16"}),"iso_27001"))
        self.assertEqual(["V14.3"],self.ids(cm.map_finding({"cwe":"CWE-200"}),"owasp_asvs"))
    def test_cwe_parsing(self):
        self.assertEqual(["CWE-79","CWE-89"],cm.parse_cwes("CWE-79, cwe 89, CWE-079"))
        self.assertEqual(["CWE-22"],cm.parse_cwes("22"));self.assertEqual([],cm.parse_cwes("no id"));self.assertEqual(["CWE-20"],cm.parse_cwes(["CWE-20"]))
    def test_known_cwe_wins_over_the_title(self):
        bases=cm.map_finding({"cwe":"CWE-89","title":"Outdated server with weak TLS"})["bases"]
        self.assertEqual(["CWE-89"],[basis["id"] for basis in bases])
    def test_category_from_owasp_or_clear_title_keyword_only(self):
        bases=cm.map_finding({"title":"Admin panel","owasp":"A01:2021 Broken Access Control"})["bases"]
        self.assertEqual([("category","access_control")],[(basis["kind"],basis["id"]) for basis in bases])
        self.assertIn("OWASP A01:2021",bases[0]["label"])
        self.assertEqual(["security_headers"],[basis["id"] for basis in cm.map_finding({"title":"Missing security headers"})["bases"]])
        self.assertEqual(["weak_transport_encryption"],[basis["id"] for basis in cm.map_finding({"title":"Weak TLS ciphers enabled","cwe":"CWE-99999"})["bases"]])
        self.assertEqual([],cm.map_finding({"title":"Interesting behaviour","owasp":"A03"})["bases"])
        self.assertEqual([],cm.map_finding({"title":"Unusual sslx module"})["bases"])
        self.assertFalse(cm.map_finding({"title":"Something odd"})["mapped"])
    def test_framework_choice(self):
        result=cm.map_finding({"cwe":"CWE-79"},["owasp_asvs","bogus"])
        self.assertEqual(["owasp_asvs"],list(result["controls"]))
        self.assertEqual(list(cm.FRAMEWORK_IDS),cm.chosen_frameworks(None))
        self.assertEqual(["pci_dss","nist_csf"],cm.chosen_frameworks("nist_csf,pci_dss"))
        self.assertEqual([],cm.chosen_frameworks([]))
    def test_map_report_groups_findings_by_control(self):
        result=cm.map_report(fx.report())
        self.assertEqual(["F-01","F-02","F-03","F-04","F-05"],[entry["reference"] for entry in result["findings"]])
        self.assertEqual(["F-03","F-05"],result["unmapped"])
        pci=next(framework for framework in result["frameworks"] if framework["id"]=="pci_dss")
        row=next(control for control in pci["controls"] if control["id"]=="6.2.4")
        self.assertEqual(["F-01","F-02","F-04"],row["findings"]);self.assertIn("CWE-89",row["basis"]);self.assertIn("CWE-79",row["basis"])
class SectionTests(unittest.TestCase):
    def test_section_kind_is_registered(self):
        self.assertIn("compliance_mapping",reports.SECTION_KINDS);self.assertIn("compliance_mapping",sections.AUTO_KINDS);self.assertIn("compliance_mapping",rx.AUTO_KINDS)
        self.assertEqual("Compliance Mapping",sections.EXTRA_TITLES["compliance_mapping"])
        self.assertIn("CWE",sections.boilerplate("compliance_mapping"))
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.tmp=tempfile.mkdtemp(prefix="loya_cm_")
        self.report=fx.report()
        self.report["sections"].append({"id":40,"uid":"s-cm","kind":"compliance_mapping","title":"Compliance Mapping","content":"<p>Mapping intro COMPLIANCEINTRO.</p>","position":8,"hidden":False,"options":{"frameworks":["pci_dss","owasp_asvs"]}})
    def tearDown(self):
        shutil.rmtree(self.tmp,ignore_errors=True);self.iso.stop()
    def out(self,name):return os.path.join(self.tmp,name)
    def section(self,doc):return next(section for section in doc["sections"] if section["kind"]=="compliance_mapping")
    def test_document_section(self):
        section=self.section(rx.prepare(self.report,{}))
        text=rx.blocks_text(section["blocks"])
        self.assertIn("COMPLIANCEINTRO",text);self.assertIn("PCI DSS 4.0",text);self.assertIn("OWASP ASVS 4.0.3",text);self.assertNotIn("NIST CSF",text)
        self.assertIn("6.2.4",text);self.assertIn("V5.3",text);self.assertIn("CWE-89",text);self.assertIn("Security headers",text);self.assertIn("F-03, F-05",text)
    def test_no_framework_and_auto_off(self):
        self.report["sections"][-1]["options"]={"frameworks":[]}
        self.assertIn("No framework is chosen",rx.blocks_text(self.section(rx.prepare(self.report,{}))["blocks"]))
        self.report["sections"][-1]["options"]={"auto":False}
        self.assertNotIn("6.2.4",rx.blocks_text(self.section(rx.prepare(self.report,{}))["blocks"]))
    def test_html_export(self):
        with open(rx.render(self.report,"html",self.out("r.html")),encoding="utf-8") as handle:page=handle.read()
        self.assertIn("Compliance Mapping",page);self.assertIn("PCI DSS 4.0",page);self.assertIn("V5.3",page);self.assertIn("CWE-79",page)
    def test_markdown_export(self):
        with zipfile.ZipFile(rx.render(self.report,"markdown",self.out("r.zip"))) as archive:text=archive.read("report.md").decode("utf-8")
        self.assertIn("Compliance Mapping",text);self.assertIn("OWASP ASVS 4.0.3",text);self.assertIn("6.2.4",text)
    def test_docx_export(self):
        import docx
        document=docx.Document(rx.render(self.report,"docx",self.out("r.docx")))
        text="\n".join(paragraph.text for paragraph in document.paragraphs)+"\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)
        self.assertIn("Compliance Mapping",text);self.assertIn("PCI DSS 4.0",text);self.assertIn("6.2.4",text);self.assertIn("V5.3",text)
    def test_pdf_export(self):
        with open(rx.render(self.report,"pdf",self.out("r.pdf")),"rb") as handle:data=handle.read()
        self.assertTrue(data.startswith(b"%PDF-"));self.assertIn(b"%%EOF",data[-64:])
        self.assertIn(b"Compliance Mapping",data)
class PreviewTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_preview_of_a_saved_report(self):
        report=reports.create_report({"title":"Compliance preview","findings":[{"title":"Login form SQL injection","severity":"high","cwe":"CWE-89"},{"title":"Odd behaviour","severity":"low"}]})
        result=cm.preview(report["id"],["iso_27001"])
        self.assertEqual(["iso_27001"],[framework["id"] for framework in result["frameworks"]])
        self.assertEqual(["F-01"],next(control for control in result["frameworks"][0]["controls"] if control["id"]=="A.8.28")["findings"])
        self.assertEqual(["F-02"],result["unmapped"])
if __name__=="__main__":unittest.main()
