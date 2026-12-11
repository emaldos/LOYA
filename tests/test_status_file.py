import base64,hashlib,json,os,re,sys,shutil,subprocess,tempfile,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import report_status_file as status
from Cores.Services import osint_privacy as privacy
from Cores.Services import security_service as security
from Cores.Bridge.reports_api import ReportsAPI
from Cores.Bridge.reports_io_api import ReportsIOAPI
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","status_file.js")
PASSWORD="correct horse 42 battery"
HOSTILE='<img src=x onerror="alert(1)">'
EMAIL="jane.doe@corp.example"
SECRET_NOTE="INTERNAL-NOTE-7781"
SECRET_STEP="STEP-SECRET-5512"
class StatusFileTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.api=ReportsAPI()
        self.events=[]
        self._log=security.log_audit_event
        security.log_audit_event=lambda event,detail="",success=True:self.events.append((event,detail,success))
        with open(target_profiles.profile_targets_json_path("default"),"w",encoding="utf-8") as handle:
            json.dump([{"id":"t-web","name":"web01","status":"live","values":{"IPv4":"10.0.0.5","Email":EMAIL}}],handle)
        self.report=self.api.create({"title":"ACME web test","meta":{"client":"ACME Corp"}})
        self.link=self.api.target_link(self.report["id"],[{"target_id":"t-web","profile_id":"default"}])[0]["uid"]
        self.first=self.api.finding_add(self.report["id"],{"title":"SQL injection in login","severity":"critical","cvss_vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H","targets":[{"uid":self.link,"keys":["IPv4"]}],"affected":["10.0.0.5:443"],
            "description":"<p>"+SECRET_STEP+" description</p>","steps":"<p>"+SECRET_STEP+"</p>","retest_notes":SECRET_NOTE,"tags":["internal-tag-xyz"],"evidence":[{"asset_uid":"asset-123456","caption":"caption-secret-991"}]})
        self.second=self.api.finding_add(self.report["id"],{"title":"Account of "+EMAIL+" has a weak password","severity":"high","affected":[EMAIL,"vpn.acme.example"]})
        self.third=self.api.finding_add(self.report["id"],{"title":HOSTILE,"severity":"low"})
        self.api.board_move([self.first["id"]],"reported");self.api.board_move([self.first["id"]],"retest");self.api.board_move([self.first["id"]],"fixed")
        self.api.board_move([self.second["id"]],"confirmed")
        self.events.clear()
    def tearDown(self):
        security.log_audit_event=self._log
        common_db.set_locked(False)
        self.isolated.stop()
    def _payload(self,scope=None):return status.collect(scope or {"report_id":self.report["id"]})["payload"]
    def test_payload_has_the_progress_and_nothing_internal(self):
        payload=self._payload()
        self.assertEqual((payload["title"],payload["client"],payload["total"]),("ACME web test","ACME Corp",3))
        self.assertEqual({row["id"]:row["count"] for row in payload["stages"]},{"new":1,"confirmed":1,"reported":0,"retest":0,"fixed":1})
        self.assertEqual({row["id"]:row["count"] for row in payload["severities"]},{"critical":1,"high":1,"medium":0,"low":1,"info":0})
        self.assertEqual({row["id"]:row["count"] for row in payload["retests"]},{"not_tested":0,"fixed":1,"partially_fixed":0,"not_fixed":0})
        rows=payload["reports"][0]["findings"]
        self.assertEqual(set(rows[0]),{"number","title","severity","cvss","stage","status","status_label","retest","retest_label","retest_date","targets"})
        self.assertEqual((rows[0]["number"],rows[0]["title"],rows[0]["severity"],rows[0]["cvss"],rows[0]["stage"],rows[0]["status_label"],rows[0]["retest_label"]),("F-01","SQL injection in login","critical",9.8,"fixed","Fixed","Fixed"))
        self.assertRegex(rows[0]["retest_date"],r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(rows[0]["targets"],["web01","10.0.0.5:443"])
        text=json.dumps(payload)
        for secret in (SECRET_NOTE,SECRET_STEP,"internal-tag-xyz","caption-secret-991","asset-123456","Operator","workflow_history",self.first["uid"]):self.assertNotIn(secret,text)
    def test_personal_values_follow_the_report_option(self):
        self.assertEqual(privacy.report_mode({}),"masked")
        masked=self._payload()["reports"][0]["findings"][1]
        self.assertNotIn(EMAIL,json.dumps(masked))
        self.assertEqual(masked["title"],"Account of j***@corp.example has a weak password")
        self.assertEqual(masked["targets"],["j***@corp.example","vpn.acme.example"])
        self.api.update(self.report["id"],{"options":{"osint_personal":"omitted"}})
        omitted=self._payload()["reports"][0]["findings"][1]
        self.assertNotIn("corp.example",json.dumps(omitted))
        self.assertEqual(omitted["targets"],[privacy.OMITTED_TEXT,"vpn.acme.example"])
        self.api.update(self.report["id"],{"options":{"osint_personal":"full"}})
        self.assertIn(EMAIL,self._payload()["reports"][0]["findings"][1]["title"])
    def test_linked_personal_values_are_masked_wherever_they_show(self):
        masker=status.Masker({"options":{},"targets":[{"snapshot":{"values":{"employees.full_name":"Jane Doe","IPv4":"10.0.0.5"}}}]})
        self.assertEqual(masker.text("Weak password of jane doe on 10.0.0.5"),"Weak password of J. D. on 10.0.0.5")
        self.assertEqual(status.Masker({"options":{"osint_personal":"full"},"targets":[]}).text(EMAIL),EMAIL)
    def test_file_is_encrypted_and_round_trips(self):
        page,plan=status.build({"report_id":self.report["id"]},PASSWORD)
        for secret in ("SQL injection","ACME","web01","10.0.0.5","corp.example","onerror",PASSWORD,SECRET_NOTE):self.assertNotIn(secret,page)
        envelope=json.loads(re.search(r'<script type="application/json" id="statusData">(.*?)</script>',page,re.S).group(1))
        self.assertEqual((envelope["kdf"],envelope["cipher"],envelope["iterations"]),("PBKDF2-SHA256","AES-256-GCM",600000))
        self.assertEqual((len(base64.b64decode(envelope["salt"])),len(base64.b64decode(envelope["iv"]))),(16,12))
        self.assertEqual(status.decrypt(envelope,PASSWORD),plan["payload"])
        with self.assertRaises(Exception):status.decrypt(envelope,PASSWORD+"x")
        again=json.loads(re.search(r'id="statusData">(.*?)</script>',status.build({"report_id":self.report["id"]},PASSWORD)[0],re.S).group(1))
        self.assertNotEqual((envelope["salt"],envelope["iv"],envelope["data"]),(again["salt"],again["iv"],again["data"]))
        self.assertEqual(plan["filename"],"ACME-web-test-status-"+plan["payload"]["generated"]+".html")
    def test_file_is_self_contained_with_a_strict_policy(self):
        page=status.build({"report_id":self.report["id"]},PASSWORD)[0]
        style=re.search(r"<style>(.*?)</style>",page,re.S).group(1)
        script=re.findall(r"<script>(.*?)</script>",page,re.S)[0]
        digest=lambda text:"sha256-"+base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")
        policy=re.search(r'Content-Security-Policy" content="([^"]+)"',page).group(1)
        self.assertEqual(policy,f"default-src 'none'; style-src '{digest(style)}'; script-src '{digest(script)}'; base-uri 'none'; form-action 'none'")
        self.assertNotRegex(page,r"https?://|<link|<img|<iframe|@import|url\(")
        self.assertNotIn("\r",page);self.assertNotRegex(page,"[–—]")
        self.assertNotIn("__",page.replace(style,"").replace(script,""))
    def test_password_rules(self):
        for password in (None,7,"","short","aaaaaaaaaaaaaa"," leading space 42","trailing space 42 ","x"*257,["correct horse 42"]):
            with self.assertRaises(ValueError):status.build({"report_id":self.report["id"]},password)
        self.assertEqual(self.events,[])
    def test_scope_rules(self):
        for scope in (None,"all",{}, {"report_id":"1"},{"report_id":True},{"report_id":999999},{"project_uid":HOSTILE},{"project_uid":"nothing-linked"},[1]):
            with self.assertRaises(ValueError):status.build(scope,PASSWORD)
    def test_project_scope_takes_all_its_reports(self):
        from Cores.Services.projects import store
        project=store.create({"name":"ACME project"})
        other=self.api.create({"title":"ACME retest"})
        self.api.finding_add(other["id"],{"title":"Old TLS","severity":"low"})
        outside=self.api.create({"title":"Other client"})
        self.api.finding_add(outside["id"],{"title":"Not for ACME","severity":"low"})
        store.link(project["id"],[{"kind":"report","ref":self.report["uid"],"label":"a"},{"kind":"report","ref":other["uid"],"label":"b"}])
        payload=self._payload({"project_uid":project["uid"]})
        self.assertEqual((payload["title"],payload["total"],[report["title"] for report in payload["reports"]]),("ACME project",4,["ACME retest","ACME web test"]))
        self.assertNotIn("Not for ACME",json.dumps(payload))
    def test_bridge_saves_through_the_dialog_and_audits_without_content(self):
        io=ReportsIOAPI()
        folder=tempfile.mkdtemp(dir=self.isolated.dir)
        out=os.path.join(folder,"status.html")
        asked=[]
        io._save=lambda label,ext,default:(asked.append((label,ext,default)),out)[1]
        result=io.export_status_file({"report_id":self.report["id"]},PASSWORD)
        self.assertEqual((result["path"],result["findings"],result["reports"]),(out,3,1))
        self.assertEqual(asked[0][:2],("HTML","html"))
        with open(out,encoding="utf-8") as handle:page=handle.read()
        self.assertIn('id="statusData"',page)
        self.assertEqual([name for name in os.listdir(folder)],["status.html"])
        self.assertEqual([event for event,_,_ in self.events],["status_file_export"])
        detail=self.events[0][1]
        self.assertIn(self.report["uid"],detail)
        for secret in (PASSWORD,"SQL","ACME"):self.assertNotIn(secret,detail)
        io._save=lambda label,ext,default:None
        self.assertIsNone(io.export_status_file({"report_id":self.report["id"]},PASSWORD))
        io._save=lambda label,ext,default:self.fail("no dialog for a bad password")
        with self.assertRaises(ValueError):io.export_status_file({"report_id":self.report["id"]},"short")
    def test_password_is_stored_nowhere(self):
        status.build({"report_id":self.report["id"]},PASSWORD)
        for folder,_,names in os.walk(self.isolated.dir):
            for name in names:
                with open(os.path.join(folder,name),"rb") as handle:self.assertNotIn(PASSWORD.encode(),handle.read(),name)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_browser_side_decrypts_with_webcrypto(self):
        folder=tempfile.mkdtemp(dir=self.isolated.dir)
        page=os.path.join(folder,"status.html");expect=os.path.join(folder,"expect.json")
        status.write({"report_id":self.report["id"]},PASSWORD,page)
        with open(expect,"w",encoding="utf-8") as handle:
            json.dump({"hidden":["SQL injection","ACME","web01",PASSWORD],"shown":["ACME web test","ACME Corp","SQL injection in login","Critical 9.8","F-01","Fixed","j***@corp.example",HOSTILE,"1 of 3 findings fixed","10.0.0.5:443"],
                "never":[EMAIL,SECRET_NOTE,SECRET_STEP,"internal-tag-xyz","caption-secret-991"],"rows":3,"search":{"query":"sql CRITICAL","rows":1}},handle)
        done=subprocess.run(["node",RUNNER,page,PASSWORD,expect],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=180)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
