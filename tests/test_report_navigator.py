import os,json,shutil,tempfile,unittest
from _isolate import IsolatedData
import _report_fixture as fx
from Cores.Services import report_export as rx
from Cores.Services import report_navigator as navigator
class NavigatorCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.tmp=tempfile.mkdtemp(prefix="loya_nav_")
        self.report=fx.report()
        self.report["findings"][0]["attack"]=[{"id":"T1190"},{"id":"T1110.003"}]
        self.report["findings"][1]["attack"]=[{"id":"T1190"}]
        self.report["findings"][3]["attack"]=[{"id":"T1059"}]
    def tearDown(self):
        shutil.rmtree(self.tmp,ignore_errors=True);self.iso.stop()
    def by_id(self,layer):return {technique["techniqueID"]:technique for technique in layer["techniques"]}
class LayerTests(NavigatorCase):
    def test_layer_header(self):
        layer=navigator.build_layer(self.report,{})
        self.assertEqual({"attack":"20","navigator":navigator.NAVIGATOR_VERSION,"layer":"4.5"},layer["versions"])
        self.assertEqual("enterprise-attack",layer["domain"])
        self.assertEqual("ACME External Pentest Report",layer["name"])
        self.assertIn({"name":"ATT&CK data version","value":"20.1"},layer["metadata"])
        self.assertIn("ACME Corp",layer["description"])
        json.dumps(layer)
    def test_score_by_count(self):
        techniques=self.by_id(navigator.build_layer(self.report,{"score":"count"}))
        self.assertEqual(2,techniques["T1190"]["score"]);self.assertEqual(1,techniques["T1110.003"]["score"]);self.assertEqual(1,techniques["T1059"]["score"])
        self.assertNotIn("score",techniques["T1110"]);self.assertTrue(techniques["T1110"]["showSubtechniques"])
        layer=navigator.build_layer(self.report,{"score":"count"})
        self.assertEqual(2,layer["gradient"]["maxValue"]);self.assertEqual([],layer["legendItems"])
    def test_score_by_highest_severity(self):
        layer=navigator.build_layer(self.report,{"score":"severity"})
        techniques=self.by_id(layer)
        self.assertEqual(5,techniques["T1190"]["score"]);self.assertEqual(2,techniques["T1059"]["score"])
        self.assertEqual(5,layer["gradient"]["maxValue"]);self.assertEqual(5,len(layer["legendItems"]))
        self.assertEqual("count",[row["value"] for row in navigator.build_layer(self.report,{"score":"nonsense"})["metadata"] if row["name"]=="Score"][0])
    def test_comments_carry_the_finding_titles(self):
        comment=self.by_id(navigator.build_layer(self.report,{}))["T1190"]["comment"]
        self.assertIn("Finding: F-01 SQL Injection in product catalogue (Critical)",comment)
        self.assertIn("F-02 Stored XSS",comment)
    def test_comments_are_masked_as_reports_are(self):
        self.report["findings"][0]["title"]="Login with --password=Sup3rS3cretValue9 works"
        masked=self.by_id(navigator.build_layer(self.report,{"redact":True}))["T1190"]["comment"]
        self.assertNotIn("Sup3rS3cretValue9",masked)
        plain=self.by_id(navigator.build_layer(self.report,{"redact":False}))["T1190"]["comment"]
        self.assertIn("Sup3rS3cretValue9",plain)
    def test_status_filter_and_hidden_sections(self):
        techniques=self.by_id(navigator.build_layer(self.report,{"findings_status":["open"]}))
        self.assertNotIn("T1059",techniques);self.assertEqual(1,techniques["T1190"]["score"])
        self.report["sections"][7]["content"]="<p>T1566 phishing was planned</p>"
        self.assertNotIn("T1566",self.by_id(navigator.build_layer(self.report,{})))
    def test_techniques_named_in_text_and_unknown_ids(self):
        self.report["sections"][3]["content"]="<p>Initial access used T1566.001 and the made up T9999.</p>"
        self.report["findings"][4]["description"]="<p>Banner grabbing, see T1046.</p>"
        techniques=self.by_id(navigator.build_layer(self.report,{}))
        self.assertIn("Section: Methodology",techniques["T1566.001"]["comment"])
        self.assertIn("F-05",techniques["T1046"]["comment"])
        self.assertNotIn("T9999",techniques)
        self.assertNotIn("T1566.001",self.by_id(navigator.build_layer(self.report,{"include_sections":False})))
    def test_techniques_in_text_helper(self):
        known={"T1190":{},"T1110.003":{}}
        self.assertEqual(["T1190","T1110.003"],navigator.techniques_in_text("<p>T1190, <b>T1110.003</b>, T1190, T0000, XT1190</p>",known))
    def test_notes_behind_findings(self):
        from Cores.Services import reports_service
        with reports_service._db() as connection:
            cursor=connection.cursor()
            cursor.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",("Recon notes","<p>Used T1595.002 for scanning</p>"))
            note_id=cursor.lastrowid
            connection.commit()
        self.report["findings"][2]["source"]={"kind":"note","ref":str(note_id)}
        techniques=self.by_id(navigator.build_layer(self.report,{}))
        self.assertIn("Note: Recon notes",techniques["T1595.002"]["comment"])
        self.assertNotIn("T1595.002",self.by_id(navigator.build_layer(self.report,{"include_notes":False})))
    def test_empty_report_gives_an_empty_layer(self):
        for finding in self.report["findings"]:finding["attack"]=[]
        layer=navigator.build_layer(self.report,{})
        self.assertEqual([],layer["techniques"]);self.assertEqual(1,layer["gradient"]["maxValue"])
class ExportPathTests(NavigatorCase):
    def test_render_data_writes_the_layer_atomically(self):
        out=os.path.join(self.tmp,"layer.json")
        self.assertEqual(os.path.abspath(out),rx.render_data(self.report,"navigator",out,{"score":"severity"}))
        with open(out,encoding="utf-8") as handle:layer=json.load(handle)
        self.assertEqual("4.5",layer["versions"]["layer"])
        self.assertEqual([os.path.basename(out)],os.listdir(self.tmp))
        with self.assertRaises(ValueError):rx.render_data(self.report,"nope",out)
    def test_data_formats_do_not_change_the_report_formats(self):
        self.assertEqual(["navigator","defectdojo","jira","github"],[row["id"] for row in rx.DATA_FORMATS])
        self.assertEqual(["pdf","docx","html","markdown","json","csv","xlsx","sarif"],[row["id"] for row in rx.FORMATS])
        self.assertEqual("ACME-External-Pentest-Report-2026-11-23-navigator.json",rx.data_filename(self.report,"navigator"))
        self.assertEqual("ACME-External-Pentest-Report-2026-11-23-jira.csv",rx.data_filename(self.report,"jira"))
    def test_no_network_modules(self):
        for name in ("report_navigator.py","report_trackers.py","report_checker.py"):
            with open(os.path.join(os.path.dirname(os.path.abspath(rx.__file__)),name),encoding="utf-8") as handle:source=handle.read()
            for word in ("urlopen","requests","http.client","socket","subprocess"):self.assertNotIn(word,source,name+" "+word)
if __name__=="__main__":unittest.main()
