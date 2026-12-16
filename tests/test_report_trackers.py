import os,csv,json,shutil,tempfile,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import report_export as rx
from Cores.Services import report_trackers as trackers
class TrackerCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.tmp=tempfile.mkdtemp(prefix="loya_trk_")
        self.report=fx.report()
        self.report["findings"][0]["attack"]=[{"id":"T1190"}]
        self.report["findings"][0]["cves"]=[{"id":"CVE-2024-12345"}]
    def tearDown(self):
        shutil.rmtree(self.tmp,ignore_errors=True);self.iso.stop()
    def doc(self,options=None):return rx.prepare(self.report,options or {})
    def out(self,name):return os.path.join(self.tmp,name)
class DefectDojoTests(TrackerCase):
    def test_generic_findings_import_shape(self):
        data=trackers.build_defectdojo(self.doc())
        self.assertEqual(5,len(data["findings"]))
        first=data["findings"][0]
        self.assertEqual("F-01 SQL Injection in product catalogue",first["title"])
        self.assertEqual("Critical",first["severity"]);self.assertEqual(89,first["cwe"])
        self.assertEqual(9.8,first["cvssv3_score"]);self.assertTrue(first["cvssv3"].startswith("CVSS:3.1/"))
        self.assertEqual(["CVE-2024-12345"],first["vulnerability_ids"])
        self.assertEqual("2026-11-23",first["date"]);self.assertEqual("f-1",first["unique_id_from_tool"])
        self.assertIn("parameterised queries",first["mitigation"]);self.assertIn("customer records",first["impact"])
        self.assertIn({"host":"shop.acme.example","protocol":"https","path":"item"},first["endpoints"]);self.assertIn({"host":"10.20.0.15"},first["endpoints"])
        self.assertEqual(["Critical","High","Medium","Low","Info"],[row["severity"] for row in data["findings"]])
    def test_status_flags(self):
        rows=trackers.build_defectdojo(self.doc())["findings"]
        self.assertEqual([True,True,False,False,True],[row["active"] for row in rows])
        self.assertEqual([False,False,True,False,False],[row["is_mitigated"] for row in rows])
        self.assertEqual([False,False,False,True,False],[row["risk_accepted"] for row in rows])
        self.assertNotIn("cwe",rows[3]);self.assertNotIn("endpoints",rows[1])
    def test_file_through_the_export_path(self):
        path=rx.render_data(self.report,"defectdojo",self.out("dojo.json"),{})
        with open(path,encoding="utf-8") as handle:data=json.load(handle)
        self.assertEqual(5,len(data["findings"]));self.assertEqual(["dojo.json"],os.listdir(self.tmp))
        with open(rx.render_data(self.report,"defectdojo",self.out("open.json"),{"findings_status":["open"]}),encoding="utf-8") as handle:self.assertEqual(2,len(json.load(handle)["findings"]))
class JiraTests(TrackerCase):
    def read(self,path):
        with open(path,encoding="utf-8-sig",newline="") as handle:return list(csv.reader(handle))
    def test_csv_columns_and_rows(self):
        rows=self.read(rx.render_data(self.report,"jira",self.out("jira.csv"),{}))
        header=rows[0]
        self.assertEqual(["Summary","Issue Type","Priority","Description","Environment"],header[:5])
        self.assertTrue(len(header)>5 and set(header[5:])=={"Labels"})
        self.assertEqual(6,len(rows));self.assertTrue(all(len(row)==len(header) for row in rows))
        self.assertEqual(["Highest","High","Medium","Low","Lowest"],[row[2] for row in rows[1:]])
        self.assertEqual("F-01 SQL Injection in product catalogue",rows[1][0]);self.assertEqual("Bug",rows[1][1])
        self.assertIn("REMEDIATION",rows[1][3]);self.assertIn("Severity: Critical",rows[1][3])
        labels=[cell for cell in rows[1][5:] if cell]
        for expected in ("security","severity-critical","web","injection","CWE-89","CVE-2024-12345","attack-T1190"):self.assertIn(expected,labels)
        self.assertTrue(all(" " not in cell for row in rows[1:] for cell in row[5:]))
    def test_formula_cells_are_neutralised(self):
        rows=self.read(rx.render_data(self.report,"jira",self.out("jira.csv"),{}))
        for row in rows[1:]:
            for cell in row:self.assertFalse(cell[:1] in ("=","+","-","@"),cell[:40])
        self.assertTrue(rows[3][0].startswith("F-03 =cmd"))
class GitHubTests(TrackerCase):
    def test_issue_list(self):
        path=rx.render_data(self.report,"github",self.out("issues.json"),{})
        with open(path,encoding="utf-8") as handle:issues=json.load(handle)
        self.assertEqual(5,len(issues))
        self.assertEqual({"title","body","labels","state"},set(issues[0]))
        self.assertEqual("F-01 SQL Injection in product catalogue",issues[0]["title"])
        self.assertIn("## Remediation",issues[0]["body"]);self.assertIn("- **Severity:** Critical",issues[0]["body"]);self.assertIn("T1190",issues[0]["body"])
        self.assertIn("severity-critical",issues[0]["labels"])
        self.assertEqual(["open","open","closed","open","open"],[issue["state"] for issue in issues])
class MaskingTests(TrackerCase):
    def test_secrets_are_masked_like_a_report_export(self):
        self.report["findings"][0]["title"]="Login with --password=Sup3rS3cretValue9 works"
        self.report["findings"][0]["steps"]='<p>Password was <span class="rpt-redact">hunter2-very-secret</span>.</p><pre>mysql --password=Sup3rS3cretValue9 -u root</pre>'
        for kind,name in (("defectdojo","a.json"),("jira","b.csv"),("github","c.json")):
            with open(rx.render_data(self.report,kind,self.out(name),{"redact":True}),encoding="utf-8-sig") as handle:text=handle.read()
            self.assertNotIn("hunter2-very-secret",text,kind);self.assertNotIn("Sup3rS3cretValue9",text,kind)
    def test_unknown_tracker(self):
        with self.assertRaises(ValueError):trackers.write(self.doc(),"trello",self.out("x"))
        with self.assertRaises(ValueError):rx.render_data(self.report,"trello",self.out("x"))
    def test_labels_are_safe_and_unique(self):
        finding=self.doc()["findings"][0]
        finding["tags"]=["Web App","web app","a,b"]
        labels=trackers.labels(finding)
        self.assertIn("Web-App",labels);self.assertIn("a-b",labels);self.assertEqual(len(labels),len({label.lower() for label in labels}))
class BridgeTests(TrackerCase):
    def test_export_data_through_the_save_dialog(self):
        from Cores.Bridge import reports_io_api
        from Cores.Services import reports_service
        source=self.report
        created=reports_service.create_report({"title":source["title"],"template_id":"blank","meta":source["meta"],"sections":source["sections"],"findings":[{key:value for key,value in finding.items() if key!="evidence"} for finding in source["findings"]]})
        io=reports_io_api.ReportsIOAPI()
        self.assertEqual(["navigator","defectdojo","jira","github"],[row["id"] for row in io.data_formats()])
        names=[]
        for row in io.data_formats():
            target=self.out("out-"+row["id"]+"."+row["ext"])
            def save(label,ext,default,target=target):
                names.append((ext,default));return target
            io._save=save
            info=io.export_data(created["id"],row["id"],{"score":"severity"})
            self.assertEqual(os.path.abspath(target),info["path"]);self.assertEqual(row["id"],info["format"]);self.assertTrue(os.path.getsize(target)>20)
        self.assertEqual(["json","json","csv","json"],[ext for ext,_name in names])
        self.assertTrue(names[2][1].endswith("-jira.csv"))
        io._save=lambda label,ext,default:None
        self.assertIsNone(io.export_data(created["id"],"jira"))
        with self.assertRaises(ValueError):io.export_data(created["id"],"pdf")
if __name__=="__main__":unittest.main()
