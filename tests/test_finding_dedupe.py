import os,sys,shutil,sqlite3,subprocess,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,recycle_bin
from Cores.Services import report_dedupe as dedupe
from Cores.Services import security_service as security
from Cores.Bridge.reports_api import ReportsAPI
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","finding_duplicates.js")
HOSTILE='<img src=x onerror="alert(1)">'
def sign(**fields):return dedupe.signature(dict({"title":"","description":"","references":[],"cves":[],"cwe":"","affected":[],"tags":[],"source":{}},**fields))
class SignatureTest(unittest.TestCase):
    def test_title_is_normalized(self):
        first=sign(title="[nuclei] SQL Injection in the Login form (CVE-2024-12345)")
        second=sign(title="sql injection in login form")
        self.assertEqual(first["title_key"],second["title_key"])
        self.assertEqual(first["cves"],{"CVE-2024-12345"})
    def test_ids_targets_and_locations_are_extracted(self):
        found=sign(title="[tls-version] Weak TLS on port 443",description="<p>Nessus Plugin ID 104743, template-id: weak-cipher-suites</p>",cwe="CWE-326",cves=[{"id":"cve-2016-2183"}],affected=[{"name":"web01.example.com:443","value":""},{"name":"","value":"https://Web01.example.com/login/"}])
        self.assertEqual(found["plugins"],{"tls-version","plugin:104743","weak-cipher-suites"})
        self.assertEqual((found["cwes"],found["cves"]),({"326"},{"CVE-2016-2183"}))
        self.assertEqual(found["targets"],{"web01.example.com"})
        self.assertTrue({"web01.example.com:443","https://web01.example.com/login"}<=found["locations"])
    def test_tools_are_recognized_from_tags_source_and_title(self):
        self.assertEqual(dedupe.tools_of({"title":"[Nuclei] X","tags":["Burp Suite","web"],"source":{"kind":"import","ref":"nmap"}}),["burp","nmap","nuclei"])
        self.assertEqual(dedupe.tools_of({"title":"X","tags":[HOSTILE],"source":{"kind":"note","ref":"7"}}),["notes"])
        self.assertEqual(dedupe.tools_of({"title":"X","found_by":["nessus"],"tags":["nessus"],"source":{}}),["nessus"])
    def test_scores_explain_themselves(self):
        same=dedupe.pair_score(sign(title="SQL injection in login",affected=[{"name":"web01"}]),sign(title="[nuclei] SQL Injection in login",affected=[{"name":"web01"}]))
        self.assertEqual(same[0],75)
        self.assertEqual([reason["label"] for reason in same[1]],["Same title","Same target: web01"])
        other_host=dedupe.pair_score(sign(title="SQL injection in login",affected=[{"name":"web01"}]),sign(title="SQL injection in login",affected=[{"name":"web02"}]))
        self.assertEqual(other_host[0],55)
        cve=dedupe.pair_score(sign(title="OpenSSH regreSSHion",cves=[{"id":"CVE-2024-6387"}],affected=[{"name":"srv"}]),sign(title="Remote code execution in sshd",cves=[{"id":"CVE-2024-6387"}],affected=[{"name":"srv"}]))
        self.assertEqual(cve[0],55)
        self.assertLess(dedupe.pair_score(sign(title="Outdated OpenSSL",cves=[{"id":"CVE-2022-0778"}]),sign(title="Outdated OpenSSL",cves=[{"id":"CVE-2023-0286"}]))[0],dedupe.THRESHOLD)
        self.assertEqual(dedupe.pair_score(sign(title="Missing HSTS header",affected=[{"name":"web01"}]),sign(title="Kerberoastable account",affected=[{"name":"web01"}]))[0],0)
        self.assertEqual(dedupe.pair_score(sign(title=""),sign(title=""))[0],0)
class DuplicatesTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.api=ReportsAPI()
        self.events=[]
        self._log=security.log_audit_event
        security.log_audit_event=lambda event,detail="",success=True:self.events.append((event,detail,success))
        self.report=self.api.create({"title":"Web test"})
        self.other=self.api.create({"title":"Second test"})
    def tearDown(self):
        security.log_audit_event=self._log
        common_db.set_locked(False)
        self.isolated.stop()
    def _finding(self,title,report=None,**fields):return self.api.finding_add((report or self.report)["id"],dict({"title":title,"severity":"medium"},**fields))
    def _pair(self):
        first=self._finding("[nuclei] SQL Injection in login (CVE-2024-12345)",severity="high",affected=["web01:443"],tags=["nuclei"],description="<p>From nuclei</p>",references=["https://a.example/1"],evidence=[{"asset_uid":"asset-111111","caption":"one"}])
        second=self._finding("SQL injection in login",severity="critical",cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",affected=["web01","db01"],tags=["burp","sqli"],cves=["CVE-2024-12345"],description="<p>From Burp, with much more detail</p>",remediation="<p>Use parameters</p>",references=["https://A.example/1","https://b.example/2"],evidence=[{"asset_uid":"asset-222222","caption":"two"}])
        return first,second
    def _set(self,sql,*values):
        con=sqlite3.connect(common_db.db_path());con.execute(sql,values);con.commit();con.close()
    def test_groups_inside_one_report_with_score_and_reasons(self):
        first,second=self._pair();self._finding("Missing HSTS header")
        data=self.api.duplicates({"report_id":self.report["id"]})
        self.assertEqual((len(data["groups"]),data["checked"]),(1,3))
        group=data["groups"][0]
        self.assertEqual({item["id"] for item in group["findings"]},{first["id"],second["id"]})
        self.assertEqual(group["suggested_keep"],second["id"])
        self.assertGreaterEqual(group["score"],dedupe.THRESHOLD)
        self.assertIn("Same CVE: CVE-2024-12345",[reason["label"] for reason in group["reasons"]])
        brief={item["id"]:item for item in group["findings"]}
        self.assertEqual((brief[first["id"]]["found_by"],brief[second["id"]]["found_by"],brief[second["id"]]["excerpt"]),(["nuclei"],["burp"],"From Burp, with much more detail"))
        self.assertNotIn("description",brief[first["id"]])
    def test_scope_is_validated_and_limits_the_search(self):
        self._finding("Open redirect");self._finding("Open redirect",report=self.other)
        self.assertEqual(len(self.api.duplicates()["groups"]),1)
        self.assertEqual(self.api.duplicates({"report_id":self.report["id"]})["groups"],[])
        self.assertEqual(self.api.duplicates({"project_uid":"nothing-linked"})["groups"],[])
        for scope in ("all",7,[1],{"report_id":"1"},{"report_id":True},{"report_id":-1},{"report_id":999999},{"project_uid":HOSTILE},{"project_uid":7}):
            with self.assertRaises(ValueError):self.api.duplicates(scope)
    def test_never_across_workspaces_and_not_a_retest_copy(self):
        first=self._finding("Open redirect");second=self._finding("Open redirect",report=self.other)
        self._set("UPDATE Reports SET profile_id='other-workspace' WHERE id=?",self.other["id"])
        self.assertEqual(self.api.duplicates()["groups"],[])
        with self.assertRaises(ValueError) as caught:self.api.merge_findings(first["id"],[second["id"]])
        self.assertIn("different workspaces",str(caught.exception))
        self.assertIsNotNone(self.api.finding_get(second["id"]))
        retest=self.api.start_retest(self.report["id"])
        self.assertEqual(self.api.duplicates({"project_uid":""})["groups"],[])
        self.assertEqual(len(retest["findings"]),1)
    def test_merge_keeps_the_choices_and_unions_the_rest(self):
        first,second=self._pair()
        done=self.api.merge_findings(second["id"],[first["id"]],{"title":second["id"],"severity":second["id"],"cvss":second["id"],"description":second["id"],"append_descriptions":True})
        merged=done["finding"]
        self.assertEqual((merged["id"],merged["title"],merged["severity"],merged["cvss_score"]),(second["id"],"SQL injection in login","critical",9.8))
        self.assertEqual(done["removed"],[first["id"]])
        self.assertTrue(merged["description"].startswith("<p>From Burp, with much more detail</p><h4>Also reported as: [nuclei] SQL Injection in login (CVE-2024-12345) (nuclei)</h4><p>From nuclei</p>"))
        self.assertEqual(merged["remediation"],"<p>Use parameters</p>")
        self.assertEqual([row["name"] for row in merged["affected"]],["web01","db01","web01:443"])
        self.assertEqual(merged["tags"],["burp","sqli","nuclei"])
        self.assertEqual(merged["references"],["https://A.example/1","https://b.example/2"])
        self.assertEqual({item["asset_uid"] for item in merged["evidence"]},{"asset-111111","asset-222222"})
        self.assertEqual([entry["id"] for entry in merged["cves"]],["CVE-2024-12345"])
        self.assertEqual(merged["found_by"],["burp","nuclei"])
        self.assertEqual([(entry["uid"],entry["found_by"],entry["by"]) for entry in merged["merged_from"]],[(first["uid"],["nuclei"],"Operator")])
        last=merged["workflow_history"][-1]
        self.assertEqual((last["action"],last["count"],last["from"],last["to"],last["by"]),("merge",1,"new","new","Operator"))
        self.assertEqual([finding["id"] for finding in self.api.get(self.report["id"])["findings"]],[second["id"]])
        self.assertEqual(self.api.get(self.report["id"])["findings"][0]["position"],0)
        card=next(card for card in self.api.board()["cards"] if card["id"]==second["id"])
        self.assertEqual((card["found_by"],card["merged"],card["last_move"]["action"]),(["burp","nuclei"],1,"merge"))
    def test_operator_can_pick_the_other_title_and_main_description(self):
        first,second=self._pair()
        merged=self.api.merge_findings(second["id"],[first["id"]],{"title":first["id"],"severity":first["id"],"description":first["id"],"append_descriptions":False})["finding"]
        self.assertEqual((merged["title"],merged["severity"],merged["description"]),("[nuclei] SQL Injection in login (CVE-2024-12345)","high","<p>From nuclei</p>"))
    def test_merged_away_findings_go_to_the_recycle_bin_and_come_back(self):
        first,second=self._pair()
        self.api.merge_findings(second["id"],[first["id"]])
        entries=recycle_bin.list_entries(entity_type="report_finding")
        self.assertEqual([entry["label"] for entry in entries],["[nuclei] SQL Injection in login (CVE-2024-12345)"])
        recycle_bin.restore_entry(entries[0]["id"])
        titles=[finding["title"] for finding in self.api.get(self.report["id"])["findings"]]
        self.assertEqual(sorted(titles),sorted(["SQL injection in login","[nuclei] SQL Injection in login (CVE-2024-12345)"]))
    def test_audit_has_ids_only(self):
        first,second=self._pair()
        self.api.merge_findings(second["id"],[first["id"]])
        self.assertEqual(len(self.events),1)
        event,detail,success=self.events[0]
        self.assertEqual((event,success),("finding_merge",True))
        self.assertIn(first["uid"],detail);self.assertIn(second["uid"],detail);self.assertIn(self.report["uid"],detail)
        self.assertNotIn("SQL",detail);self.assertNotIn("Burp",detail)
    def test_final_report_needs_a_real_confirmation(self):
        first,second=self._pair()
        self.api.update(self.report["id"],{"status":"final"})
        for options in (None,{},{"confirm_final":"yes"},{"confirm_final":1}):
            with self.assertRaises(ValueError) as caught:self.api.merge_findings(second["id"],[first["id"]],None,options)
            self.assertIn("Final report",str(caught.exception))
        self.assertEqual(len(self.api.get(self.report["id"])["findings"]),2)
        self.assertTrue(self.api.duplicates({"report_id":self.report["id"]})["groups"][0]["final"])
        self.assertEqual(self.api.merge_findings(second["id"],[first["id"]],None,{"confirm_final":True})["removed"],[first["id"]])
    def test_bad_requests_change_nothing(self):
        first,second=self._pair()
        before=self.api.get(self.report["id"])["findings"]
        cases=[(second["id"],[]),(second["id"],[second["id"]]),(second["id"],"x"),(second["id"],[HOSTILE]),(second["id"],[True]),(0,[first["id"]]),("1",[first["id"]]),(second["id"],[999999]),(999999,[first["id"]]),(second["id"],list(range(100,100+dedupe.MERGE_LIMIT+1)))]
        for keep,others in cases:
            with self.assertRaises(ValueError):self.api.merge_findings(keep,others)
        for choices in ("x",{"title":999999},{"title":HOSTILE},{"severity":True},{"append_descriptions":"yes"},{"status":"fixed"}):
            with self.assertRaises(ValueError):self.api.merge_findings(second["id"],[first["id"]],choices)
        for options in ("x",{"source":HOSTILE}):
            with self.assertRaises(ValueError):self.api.merge_findings(second["id"],[first["id"]],None,options)
        self._set("UPDATE Reports SET archived_at='2026-12-01T00:00:00+00:00' WHERE id=?",self.report["id"])
        with self.assertRaises(ValueError):self.api.merge_findings(second["id"],[first["id"]])
        self._set("UPDATE Reports SET archived_at=NULL WHERE id=?",self.report["id"])
        self.assertEqual(self.api.get(self.report["id"])["findings"],before)
        self.assertEqual(self.events,[])
    def test_merge_across_reports_of_one_workspace(self):
        first=self._finding("Open redirect",affected=["a.example"]);second=self._finding("Open redirect",report=self.other,affected=["b.example"])
        merged=self.api.merge_findings(first["id"],[second["id"]])["finding"]
        self.assertEqual([row["name"] for row in merged["affected"]],["a.example","b.example"])
        self.assertEqual(self.api.get(self.other["id"])["findings"],[])
    def test_hostile_text_stays_escaped_in_the_combined_description(self):
        first=self._finding(HOSTILE+" injection",description="<p>one</p>");second=self._finding(HOSTILE+" injection",description="<p>two</p><script>alert(1)</script>")
        merged=self.api.merge_findings(first["id"],[second["id"]])["finding"]
        self.assertNotIn("<img",merged["description"]);self.assertNotIn("<script",merged["description"])
        self.assertIn("&lt;img",merged["description"])
    def test_search_stays_quick_with_many_findings(self):
        import time
        for index in range(300):self._finding(f"Finding number {index} about topic {index%40}",affected=[f"host{index%25}"])
        started=time.perf_counter()
        data=self.api.duplicates({"report_id":self.report["id"]})
        self.assertLess(time.perf_counter()-started,8)
        self.assertEqual(data["checked"],300)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_duplicates_logic_runner_passes(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
