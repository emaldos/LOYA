import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import base64,csv,hashlib,json,shutil,sqlite3,tempfile,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import evidence_service as evidence
from Cores.Services import reports_service as reports
from Cores.Services import report_export as rx
from Cores.Bridge.reports_api import ReportsAPI
from Cores.Bridge.evidence_api import EvidenceAPI
PNG_1X1=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start();evidence._streams.clear()
        self.api=ReportsAPI();self.ev=EvidenceAPI();self.tmp=tempfile.mkdtemp(prefix="loya_a6_",dir=os.environ.get("TEMP"))
        self.rid=self.api.create({"title":"Original","template_id":"web_app"})["id"]
    def tearDown(self):
        evidence._streams.clear();common_db.set_locked(False);self.isolated.stop();shutil.rmtree(self.tmp,ignore_errors=True)
    def job(self,**extra):
        info={"session_id":"s1","job_key":"j1","command":"nmap -sV 10.0.0.5","output":"80/tcp open http\n","exit_code":0,"started_at":"2026-11-23T10:00:00Z","ended_at":"2026-11-23T10:00:01Z"}
        info.update(extra)
        return evidence.save_job(info)
    def render(self,fmt,report_id=None):
        path=os.path.join(self.tmp,"out."+rx.FORMAT_BY_ID[fmt]["ext"].lstrip("."))
        rx.render(self.api.get(report_id or self.rid),fmt,path)
        return path
    def read(self,fmt,report_id=None):
        with open(self.render(fmt,report_id),encoding="utf-8") as handle:return handle.read()
    def raw_content(self,uid,value):
        con=sqlite3.connect(common_db.db_path())
        try:con.execute("UPDATE ReportEvidence SET content=? WHERE uid=?",(value,uid));con.commit()
        finally:con.close()
class HashTests(Base):
    def test_every_capture_kind_is_hashed_at_capture(self):
        item=self.job()
        self.assertEqual(hashlib.sha256(item["content"].encode("utf-8")).hexdigest(),item["meta"]["sha256"])
        self.assertEqual("content",item["meta"]["sha256_of"]);self.assertTrue(item["meta"]["hashed_at"])
        self.assertEqual("ok",item["integrity"]["state"])
        note=evidence.save_text({"content":"plain note"})
        self.assertEqual(hashlib.sha256(b"plain note").hexdigest(),note["meta"]["sha256"])
        image=evidence.save_image("shot.png",base64.b64encode(PNG_1X1).decode("ascii"))
        self.assertEqual(hashlib.sha256(PNG_1X1).hexdigest(),image["meta"]["sha256"]);self.assertEqual("image",image["meta"]["sha256_of"])
        self.assertEqual("ok",self.ev.verify(image["uid"])["state"])
        rec=evidence.recording_start({"session_id":"s9","title":"rec"})
        self.assertEqual("recording",self.ev.verify(rec["uid"])["state"])
        evidence.recording_append(rec["uid"],[{"kind":"cmd","data":"whoami"},{"kind":"out","data":"kali\n"}])
        done=evidence.recording_stop(rec["uid"])
        stored=evidence.get(rec["uid"])
        self.assertEqual(hashlib.sha256(stored["content"].encode("utf-8")).hexdigest(),stored["meta"]["sha256"])
        self.assertTrue(done is not None)
    def test_a_changed_capture_is_reported(self):
        item=self.job()
        self.raw_content(item["uid"],"tampered")
        result=self.ev.verify(item["uid"])
        self.assertEqual("changed",result["state"]);self.assertNotEqual(result["sha256"],result["current"])
    def test_an_old_item_without_hash_is_missing(self):
        item=self.job()
        con=sqlite3.connect(common_db.db_path())
        try:con.execute("UPDATE ReportEvidence SET meta=? WHERE uid=?",(json.dumps({"notes":""}),item["uid"]));con.commit()
        finally:con.close()
        self.assertEqual("missing",self.ev.verify(item["uid"])["state"])
class LinkTests(Base):
    def test_link_both_ways(self):
        item=self.job();finding=self.api.finding_add(self.rid,{"title":"Open HTTP"})
        self.ev.link_finding(item["uid"],finding["id"],"scan")
        self.ev.link_finding(item["uid"],finding["id"],"again")
        self.assertEqual([{"evidence_uid":item["uid"],"asset_uid":"","caption":"scan"}],self.api.finding_get(finding["id"])["evidence"])
        found=self.ev.findings(item["uid"])
        self.assertEqual([(finding["id"],["evidence"])],[(f["finding_id"],f["roles"]) for f in found]);self.assertEqual("Original",found[0]["report_title"])
        self.ev.link_finding(item["uid"],finding["id"],"",True)
        self.assertEqual(["evidence","retest"],self.ev.findings(item["uid"])[0]["roles"])
        self.ev.unlink_finding(item["uid"],finding["id"])
        self.assertEqual([],self.api.finding_get(finding["id"])["evidence"])
        self.assertEqual(["retest"],self.ev.findings(item["uid"])[0]["roles"])
        self.ev.unlink_finding(item["uid"],finding["id"],True)
        self.assertEqual([],self.ev.findings(item["uid"]))
    def test_new_finding_from_evidence(self):
        item=self.job()
        with self.assertRaisesRegex(ValueError,"Choose a report"):self.ev.new_finding(item["uid"])
        out=self.ev.new_finding(item["uid"],self.rid)
        f=out["finding"]
        self.assertEqual(self.rid,out["report_id"]);self.assertEqual(item["title"],f["title"])
        self.assertEqual([item["uid"]],[e["evidence_uid"] for e in f["evidence"]])
        self.assertEqual({"kind":"evidence","ref":item["uid"]},f["source"]);self.assertIn("nmap -sV 10.0.0.5",f["steps"])
    def test_new_finding_uses_the_bound_target(self):
        item=self.job()
        con=sqlite3.connect(common_db.db_path())
        try:con.execute("UPDATE ReportEvidence SET target='web01' WHERE uid=?",(item["uid"],));con.commit()
        finally:con.close()
        f=self.ev.new_finding(item["uid"],self.rid)["finding"]
        self.assertEqual([{"target_id":"","name":"web01","value":""}],f["affected"])
    def test_hash_in_the_appendix_and_csv(self):
        item=self.job();finding=self.api.finding_add(self.rid,{"title":"Open HTTP"})
        self.ev.link_finding(item["uid"],finding["id"],"scan")
        doc=rx.prepare(self.api.get(self.rid))
        appendix=rx.blocks_text(next(s for s in doc["sections"] if s["kind"]=="appendix_evidence")["blocks"])
        self.assertIn(item["meta"]["sha256"],appendix);self.assertIn("Matches",appendix);self.assertIn("Evidence integrity",appendix)
        with open(self.render("csv"),encoding="utf-8-sig",newline="") as handle:rows=list(csv.reader(handle))
        self.assertEqual(item["meta"]["sha256"],rows[1][rows[0].index("Evidence SHA-256")])
        self.assertIn(item["meta"]["sha256"],self.read("html"))
        data=self.read("json")
        self.assertIn(item["meta"]["sha256"],data);self.assertNotIn('"integrity"',data)
class RetestTests(Base):
    def seed(self):
        a=self.api.finding_add(self.rid,{"title":"SQLi","severity":"high","status":"open"})
        b=self.api.finding_add(self.rid,{"title":"XSS","severity":"medium","status":"fixed"})
        c=self.api.finding_add(self.rid,{"title":"Weak TLS","severity":"low","status":"retest"})
        return a,b,c
    def test_retest_fields_and_status(self):
        a,_b,_c=self.seed()
        f=self.api.finding_update(a["id"],{"retest_status":"fixed","retest_date":"2026-12-01","retest_notes":"Parameter now bound."})
        self.assertEqual(("fixed","fixed","open","2026-12-01"),(f["retest_status"],f["status"],f["original_status"],f["retest_date"]))
        f=self.api.finding_update(a["id"],{"retest_status":"not_fixed"})
        self.assertEqual(("not_fixed","open","open"),(f["retest_status"],f["status"],f["original_status"]))
        f=self.api.finding_update(a["id"],{"retest_status":"partially fixed","status":"accepted"})
        self.assertEqual(("partially_fixed","accepted"),(f["retest_status"],f["status"]))
        with self.assertRaisesRegex(ValueError,"retest result"):self.api.finding_update(a["id"],{"retest_status":"maybe"})
        with self.assertRaisesRegex(ValueError,"retest date"):self.api.finding_update(a["id"],{"retest_date":"tomorrow"})
        f=self.api.finding_update(a["id"],{"retest_status":""})
        self.assertEqual("",f["retest_status"])
    def test_retest_date_defaults_to_today(self):
        a,_b,_c=self.seed()
        self.assertRegex(self.api.finding_update(a["id"],{"retest_status":"not_tested"})["retest_date"],r"^\d{4}-\d{2}-\d{2}$")
    def test_start_retest_copies_open_findings_and_keeps_their_ids(self):
        a,b,c=self.seed()
        rep=self.api.start_retest(self.rid)
        self.assertEqual("retest",rep["template_id"]);self.assertEqual("Original - Retest",rep["title"])
        self.assertEqual(["SQLi","Weak TLS"],[f["title"] for f in rep["findings"]])
        self.assertEqual(["F-01","F-03"],[f["original_number"] for f in rep["findings"]])
        self.assertEqual([a["uid"],c["uid"]],[f["retest_of"] for f in rep["findings"]])
        self.assertEqual(["open","retest"],[f["original_status"] for f in rep["findings"]])
        self.assertEqual(["retest","retest"],[f["status"] for f in rep["findings"]])
        self.assertEqual(self.api.get(self.rid)["uid"],rep["options"]["retest_of"])
        self.assertIn("retest_results",[s["kind"] for s in rep["sections"]])
        self.assertEqual(3,len(self.api.start_retest(self.rid,{"include_closed":True})["findings"]))
        self.api.finding_update(a["id"],{"status":"fixed"});self.api.finding_update(c["id"],{"status":"accepted"})
        with self.assertRaisesRegex(ValueError,"nothing to retest"):self.api.start_retest(self.rid)
    def test_retest_export_shows_original_and_retest_status(self):
        self.seed()
        rep=self.api.start_retest(self.rid)
        item=self.job()
        first=rep["findings"][0]
        self.api.finding_update(first["id"],{"retest_status":"fixed","retest_date":"2026-12-01","retest_notes":"Now parameterised.","retest_evidence":[{"evidence_uid":item["uid"],"caption":"after"}]})
        doc=rx.prepare(self.api.get(rep["id"]))
        self.assertEqual(["F-01","F-03"],[f["number"] for f in doc["findings"]])
        results=rx.blocks_text(next(s for s in doc["sections"] if s["kind"]=="retest_results")["blocks"])
        for text in ("Original status","Retest result","Fixed","Not retested","2026-12-01","F-03"):self.assertIn(text,results)
        detail=rx.blocks_text(next(s for s in doc["sections"] if s["kind"]=="findings")["blocks"])
        for text in ("Retest Evidence","Now parameterised.","Original status"):self.assertIn(text,detail)
        self.assertIn(item["meta"]["sha256"],rx.blocks_text(next(s for s in doc["sections"] if s["kind"]=="appendix_evidence")["blocks"]))
        self.assertEqual([(first["id"],["retest"])],[(f["finding_id"],f["roles"]) for f in self.ev.findings(item["uid"])])
        with open(self.render("csv",rep["id"]),encoding="utf-8-sig",newline="") as handle:rows=list(csv.reader(handle))
        head=rows[0]
        self.assertEqual(("F-01","Open","Fixed","2026-12-01"),(rows[1][0],rows[1][head.index("Original Status")],rows[1][head.index("Retest Result")],rows[1][head.index("Retest Date")]))
        for fmt in ("html","docx","pdf","markdown","xlsx"):self.assertGreater(os.path.getsize(self.render(fmt,rep["id"])),200,fmt)
        html=self.read("html",rep["id"])
        self.assertIn("Retest Results",html);self.assertIn("Not retested",html)
    def test_json_round_trip_keeps_the_retest(self):
        from Cores.Services import report_import
        self.seed()
        rep=self.api.start_retest(self.rid)
        item=self.job()
        first=rep["findings"][0]
        self.api.finding_update(first["id"],{"retest_status":"not_fixed","retest_date":"2026-12-02","retest_evidence":[{"evidence_uid":item["uid"],"caption":"still there"}]})
        path=self.render("json",rep["id"])
        out=report_import.apply(path,"report_json")
        new_id=out["report_ids"][0]
        back=self.api.get(new_id)["findings"][0]
        self.assertEqual(("not_fixed","2026-12-02","open","F-01",first["retest_of"]),(back["retest_status"],back["retest_date"],back["original_status"],back["original_number"],back["retest_of"]))
        self.assertEqual(1,len(back["retest_evidence"]))
    def test_section_and_template(self):
        self.assertIn("retest_results",reports.SECTION_KINDS)
        self.assertEqual("Retest Results",reports.section_boilerplate("retest_results")["title"])
        self.assertTrue(reports.section_boilerplate("retest_results")["auto"])
        self.assertIn("retest",[t["id"] for t in reports.templates()])
if __name__=="__main__":unittest.main()
