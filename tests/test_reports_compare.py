import sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import reports_service as reports
from Cores.Bridge.reports_api import ReportsAPI
class VersionCompareTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.api=ReportsAPI()
        self.report=reports.create_report({"title":"ACME external test","meta":{"client":"ACME"}})
        self.rid=self.report["id"]
        self.section=reports.add_section(self.rid,{"kind":"custom","title":"Background","content":"<p>The test ran over two weeks against the web tier.</p>"})
        self.gone=reports.add_section(self.rid,{"kind":"custom","title":"Temporary notes","content":"<p>Remove before sending.</p>"})
        self.sqli=reports.add_finding(self.rid,{"title":"SQL injection","severity":"high","status":"open","description":"<p>The id parameter is injectable.</p>","tags":["web"]})
        self.xss=reports.add_finding(self.rid,{"title":"Reflected XSS","severity":"medium"})
        self.version=reports.version_create(self.rid,"Sent to the client")
    def tearDown(self):self.isolated.stop()
    def db_state(self):
        con=sqlite3.connect(common_db.db_path())
        try:return [con.execute(q).fetchall() for q in ("SELECT id,updated_at,title FROM Reports","SELECT id,label,snapshot FROM ReportVersions","SELECT id,title,data,updated_at FROM ReportFindings","SELECT id,title,content FROM ReportSections")]
        finally:con.close()
    def test_a_version_compared_with_itself_is_empty(self):
        for left,right in ((self.version["id"],self.version["id"]),("current","current"),(self.version["id"],"current")):
            r=self.api.version_compare(self.rid,left,right)
            self.assertTrue(r["same"],(left,right))
            self.assertEqual([],r["meta"])
            self.assertEqual({"added":0,"removed":0,"changed":0},{k:v for k,v in r["counts"]["findings"].items() if k!="unchanged"})
            self.assertTrue(all(s["state"]=="unchanged" for s in r["sections"]+r["findings"]))
    def test_added_removed_and_changed(self):
        reports.update_report(self.rid,{"title":"ACME external test v2","meta":{"client":"ACME Corp"}})
        reports.update_section(self.section["id"],{"content":"<p>The test ran over three weeks against the web tier.</p>"})
        reports.delete_section(self.gone["id"])
        reports.add_section(self.rid,{"kind":"custom","title":"Retest","content":"<p>All fixed.</p>"})
        reports.update_finding(self.sqli["id"],{"status":"fixed","severity":"critical","description":"<p>The id parameter was injectable.</p>","tags":["web","fixed"],"cvss_vector":"CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"})
        reports.delete_finding(self.xss["id"])
        reports.add_finding(self.rid,{"title":"Open redirect","severity":"low"})
        before=self.db_state()
        r=self.api.version_compare(self.rid,self.version["id"],"current")
        self.assertEqual(before,self.db_state())
        self.assertEqual("Sent to the client",r["left"]["label"])
        self.assertEqual("current",r["right"]["id"])
        self.assertFalse(r["same"])
        meta={m["field"]:m for m in r["meta"]}
        self.assertEqual({"title","client"},set(meta))
        self.assertEqual(("ACME","ACME Corp"),(meta["client"]["before"],meta["client"]["after"]))
        self.assertEqual({"added":1,"removed":1,"changed":1},{k:v for k,v in r["counts"]["sections"].items() if k!="unchanged"})
        changed=next(s for s in r["sections"] if s["state"]=="changed")
        self.assertEqual("Background",changed["title"])
        self.assertEqual(["content"],changed["changes"])
        self.assertIn({"type":"delete","text":"two"},changed["diff"])
        self.assertIn({"type":"insert","text":"three"},changed["diff"])
        self.assertEqual("Retest",next(s for s in r["sections"] if s["state"]=="added")["title"])
        self.assertEqual("Temporary notes",next(s for s in r["sections"] if s["state"]=="removed")["title"])
        self.assertEqual({"added":1,"removed":1,"changed":1,"unchanged":0},r["counts"]["findings"])
        sqli=next(f for f in r["findings"] if f["state"]=="changed")
        self.assertEqual(["high","critical"],sqli["severity"])
        fields={x["field"]:x for x in sqli["fields"]}
        self.assertEqual({"severity","status","cvss_vector","cvss_score","description","tags"},set(fields))
        self.assertEqual(("open","fixed"),(fields["status"]["before"],fields["status"]["after"]))
        self.assertEqual(("","9.3"),(fields["cvss_score"]["before"],fields["cvss_score"]["after"]))
        self.assertIn({"type":"delete","text":"is"},fields["description"]["diff"])
        self.assertIn({"type":"insert","text":"was"},fields["description"]["diff"])
        self.assertEqual(("web","web\nfixed"),(fields["tags"]["before"],fields["tags"]["after"]))
        self.assertEqual("Open redirect",next(f for f in r["findings"] if f["state"]=="added")["title"])
        removed=next(f for f in r["findings"] if f["state"]=="removed")
        self.assertEqual("Reflected XSS",removed["title"])
        self.assertIn("severity",[x["field"] for x in removed["fields"]])
        reverse=self.api.version_compare(self.rid,"current",self.version["id"])
        self.assertEqual("Reflected XSS",next(f for f in reverse["findings"] if f["state"]=="added")["title"])
    def test_findings_match_by_uid_then_by_title(self):
        reports.update_finding(self.sqli["id"],{"title":"SQL injection in search"})
        r=self.api.version_compare(self.rid,self.version["id"],"current")
        renamed=next(f for f in r["findings"] if f["uid"]==self.sqli["uid"])
        self.assertEqual("changed",renamed["state"])
        self.assertEqual(["title"],[x["field"] for x in renamed["fields"]])
        reports.delete_finding(self.xss["id"])
        reports.add_finding(self.rid,{"title":"reflected xss","severity":"medium"})
        r=self.api.version_compare(self.rid,self.version["id"],"current")
        by_title=[f for f in r["findings"] if f["title"].lower()=="reflected xss"]
        self.assertEqual(1,len(by_title))
        self.assertEqual("changed",by_title[0]["state"])
        self.assertEqual(["title"],[x["field"] for x in by_title[0]["fields"]])
    def test_two_saved_versions(self):
        reports.update_finding(self.xss["id"],{"status":"retest"})
        second=reports.version_create(self.rid,"Retest draft")
        r=self.api.version_compare(self.rid,self.version["id"],second["id"])
        self.assertEqual(["Sent to the client","Retest draft"],[r["left"]["label"],r["right"]["label"]])
        self.assertEqual(1,r["counts"]["findings"]["changed"])
    def test_bad_sides_are_refused(self):
        other=reports.create_report({"title":"Other"})
        other_version=reports.version_create(other["id"],"x")
        for left,right in ((999999,"current"),("current","nonsense"),(other_version["id"],"current")):
            with self.assertRaises(ValueError):self.api.version_compare(self.rid,left,right)
        with self.assertRaises(ValueError):self.api.version_compare(999999,"current","current")
    def test_word_diff(self):
        self.assertEqual([{"type":"equal","text":"a"},{"type":"delete","text":"b"},{"type":"insert","text":"c"},{"type":"equal","text":"d"}],reports.word_diff("a b d","a c d"))
        self.assertEqual([],reports.word_diff("",""))
if __name__=="__main__":unittest.main()
