import importlib.util,json,os,shutil,subprocess,tempfile,unittest,zipfile
from unittest import mock
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import attack_index
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE=os.path.join(ROOT,"tests","fixtures","attack","stix_sample.json")
def builder():
    spec=importlib.util.spec_from_file_location("build_attack_index",os.path.join(ROOT,"tools","build_attack_index.py"))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
class AttackBuilderTests(unittest.TestCase):
    def test_builder_on_a_small_stix_sample(self):
        tool=builder()
        index=tool.build_index(tool.load_bundle(SAMPLE))
        self.assertEqual("0.1",index["attack_version"])
        self.assertEqual(["T1078","T1110","T1110.003"],[t["id"] for t in index["techniques"]])
        by_id={t["id"]:t for t in index["techniques"]}
        self.assertEqual({"id":"T1110.003","name":"Password Spraying","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1110/003"},by_id["T1110.003"])
        self.assertEqual(["Initial Access","Credential Access"],by_id["T1078"]["tactics"])
        self.assertEqual("https://attack.mitre.org/techniques/T1078",by_id["T1078"]["url"])
        self.assertEqual({"id","name","tactics","url"},set(by_id["T1078"]))
        with tempfile.TemporaryDirectory() as folder:
            out=os.path.join(folder,"attack.json")
            self.assertEqual(1,tool.main(["--bundle",SAMPLE,"--out",out]))
            self.assertFalse(os.path.exists(out))
            self.assertEqual(0,tool.main(["--bundle",SAMPLE,"--out",out,"--min-techniques","1"]))
            with open(out,encoding="utf-8") as handle:written=json.load(handle)
            self.assertEqual(index["techniques"],written["techniques"])
            self.assertIn("MITRE",written["notice"])
        with self.assertRaises(ValueError):tool.build_index({"type":"nope"})
    def test_shipped_index(self):
        with open(attack_index.INDEX_PATH,encoding="utf-8") as handle:data=json.load(handle)
        self.assertGreaterEqual(len(data["techniques"]),400)
        self.assertTrue(all(set(t)=={"id","name","tactics","url"} for t in data["techniques"]))
        spraying=next(t for t in data["techniques"] if t["id"]=="T1110.003")
        self.assertEqual(("Password Spraying",["Credential Access"]),(spraying["name"],spraying["tactics"]))
        self.assertTrue(os.path.isfile(os.path.join(ROOT,"Assets","attack","LICENSE.txt")))
        self.assertIn("MITRE",data["notice"])
class AttackIndexTests(unittest.TestCase):
    def test_search(self):
        result=attack_index.search("T1110.003")
        self.assertTrue(result["available"])
        first=result["results"][0]
        self.assertEqual(("T1110.003","Password Spraying","Brute Force"),(first["id"],first["name"],first["parent"]))
        self.assertEqual("T1110.003",attack_index.search("password spraying")["results"][0]["id"])
        self.assertEqual("T1110.003",attack_index.search("brute force: password spraying")["results"][0]["id"])
        self.assertTrue(all(r["id"].startswith("T1110") for r in attack_index.search("T1110",5)["results"]))
        self.assertTrue(attack_index.search("credential access",50)["results"])
        self.assertEqual([],attack_index.search("zzzz no such technique")["results"])
        self.assertEqual("T1110.003 Brute Force: Password Spraying",attack_index.label(attack_index.get("t1110.003")))
    def test_missing_index_degrades_gracefully(self):
        with mock.patch.object(attack_index,"INDEX_PATH",os.path.join(ROOT,"tests","fixtures","attack","missing.json")):
            self.assertEqual(False,attack_index.status()["available"])
            self.assertEqual({"available":False,"attack_version":"","results":[]},attack_index.search("T1110"))
            self.assertEqual([{"id":"T1110.003","name":"Typed","tactics":[],"url":"https://attack.mitre.org/techniques/T1110/003"}],attack_index.normalize([{"id":"t1110.003","name":"Typed"}]))
        self.assertTrue(attack_index.status()["available"])
    def test_normalize_validates(self):
        rows=attack_index.normalize(["T1110.003","t1110.003",{"id":"T1078","name":"spoofed name"}])
        self.assertEqual(["T1110.003","T1078"],[r["id"] for r in rows])
        self.assertEqual("Password Spraying",rows[0]["name"])
        self.assertEqual("Valid Accounts",rows[1]["name"])
        self.assertEqual(["T1110","T1078"],[r["id"] for r in attack_index.normalize("T1110, T1078")])
        for bad in (["T11"],["CVE-2024-1"],[{"id":"T1110.3"}],["TA0001"]):
            with self.assertRaises(ValueError):attack_index.normalize(bad)
        self.assertEqual(["T1110"],[r["id"] for r in attack_index.normalize(["junk","T1110"],strict=False)])
        with self.assertRaises(ValueError):attack_index.normalize([f"T{1000+i}" for i in range(31)])
        self.assertEqual(30,len(attack_index.normalize([f"T{1000+i}" for i in range(31)],strict=False)))
class AttackFindingTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        from Cores.Services import reports_service
        from Cores.Bridge.reports_api import ReportsAPI
        self.reports=reports_service;self.api=ReportsAPI()
    def tearDown(self):self.isolated.stop()
    def test_field_on_findings_and_library(self):
        rep=self.reports.create_report({"title":"ATT&CK"})
        f=self.reports.add_finding(rep["id"],{"title":"Spraying","attack":["T1110.003"]})
        self.assertEqual([{"id":"T1110.003","name":"Password Spraying","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1110/003"}],f["attack"])
        f=self.reports.update_finding(f["id"],{"attack":[{"id":"T1078"},{"id":"T1110.003"}]})
        self.assertEqual(["T1078","T1110.003"],[t["id"] for t in self.reports.get_finding(f["id"])["attack"]])
        with self.assertRaises(ValueError):self.reports.update_finding(f["id"],{"attack":["T99"]})
        self.assertEqual(2,len(self.reports.get_finding(f["id"])["attack"]))
        entry=self.reports.library_save_from_finding(f["id"],"Web")
        self.assertEqual(["T1078","T1110.003"],[t["id"] for t in self.reports.library_get(entry["id"])["attack"]])
        self.assertEqual(["T1078","T1110.003"],[t["id"] for t in self.reports.finding_from_library(rep["id"],entry["id"])["attack"]])
        self.assertTrue(self.api.attack_status()["available"])
        self.assertEqual("T1110.003",self.api.attack_search("password spraying",5)["results"][0]["id"])
class AttackExportTests(unittest.TestCase):
    def setUp(self):
        from Cores.Services import report_export as rx
        self.rx=rx
        report=fx.report()
        report["findings"][0]["attack"]=[{"id":"T1110.003"}]
        self.report=report
        self.doc=rx.prepare(report,{})
        self.folder=tempfile.TemporaryDirectory()
    def tearDown(self):self.folder.cleanup()
    def out(self,name):return os.path.join(self.folder.name,name)
    def test_html_markdown_csv_and_sarif(self):
        page=self.rx.html_from_doc(self.doc)
        self.assertIn("T1110.003 Brute Force: Password Spraying",page)
        self.assertIn("https://attack.mitre.org/techniques/T1110/003",page)
        markdown,_files=self.rx.markdown_from_doc(self.doc)
        self.assertIn("T1110.003 Brute Force: Password Spraying",markdown)
        rows=self.rx.finding_rows(self.doc)
        self.assertEqual("T1110.003 Brute Force: Password Spraying",rows[0][list(self.rx.FINDING_COLUMNS).index("ATT&CK")])
        self.assertEqual("CVE",self.rx.FINDING_COLUMNS[-1])
        sarif=self.rx.build_sarif(self.doc)["runs"][0]
        self.assertEqual("T1110.003",sarif["results"][0]["properties"]["attack"][0]["id"])
        self.assertIn("attack/T1110.003",sarif["tool"]["driver"]["rules"][0]["properties"]["tags"])
        self.assertNotIn("attack",sarif["results"][1]["properties"])
    def test_docx_and_pdf(self):
        path=self.rx.render(self.report,"docx",self.out("r.docx"))
        with zipfile.ZipFile(path) as archive:xml=archive.read("word/document.xml").decode("utf-8")
        self.assertIn("T1110.003 Brute Force: Password Spraying",xml)
        blocks=[b for s in self.doc["sections"] for b in s["blocks"]]
        self.assertIn("T1110.003 Brute Force: Password Spraying",json.dumps(blocks,default=str))
        path=self.rx.render(self.report,"pdf",self.out("r.pdf"))
        with open(path,"rb") as handle:data=handle.read()
        self.assertTrue(data.startswith(b"%PDF-"))
        if not shutil.which("pdftotext"):self.skipTest("pdftotext not installed: the PDF is built from the checked blocks, its text is not read")
        text=subprocess.run([shutil.which("pdftotext"),"-layout",path,"-"],capture_output=True,timeout=60).stdout.decode("utf-8","replace")
        self.assertIn("T1110.003",text)
if __name__=="__main__":unittest.main()
