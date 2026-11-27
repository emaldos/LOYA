import json,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,recycle_bin,target_profiles
from Cores.Services import reports_service as reports
from Cores.Bridge.reports_api import ReportsAPI
class BulkTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.api=ReportsAPI()
        with open(target_profiles.profile_targets_json_path("default"),"w",encoding="utf-8") as handle:
            json.dump([{"id":"t-web","name":"web01","status":"live","values":{"IPv4":"10.0.0.5"}},{"id":"t-db","name":"db01","status":"live","values":{"IPv4":"10.0.0.22"}}],handle)
        self.rid=self.api.create({"title":"Bulk"})["id"]
        self.links=self.api.target_link(self.rid,[{"target_id":"t-web","profile_id":"default"},{"target_id":"t-db","profile_id":"default"}])
        self.web=self.links[0]["uid"];self.db=self.links[1]["uid"]
        self.ids=[]
        for i in range(10):
            f=self.api.finding_add(self.rid,{"title":f"Finding {i}","severity":"high" if i%2 else "medium","status":"open" if i<7 else "retest","tags":["web"] if i%3==0 else ["Infra"],"targets":[{"uid":self.web,"keys":["IPv4"]}] if i==4 else []})
            self.ids.append(f["id"])
    def tearDown(self):
        common_db.set_locked(False)
        self.isolated.stop()
    def state(self):
        con=sqlite3.connect(common_db.db_path())
        try:return [con.execute("SELECT id,position,title,severity,status,data,updated_at FROM ReportFindings ORDER BY id").fetchall(),con.execute("SELECT finding_id,report_target_uid,keys,position FROM ReportFindingTargets ORDER BY finding_id,position").fetchall(),con.execute("SELECT COUNT(*) FROM RecycleBin").fetchone()[0]]
        finally:con.close()
    def content(self):
        rep=self.api.get(self.rid)
        return [{k:f[k] for k in ("id","title","severity","status","tags","targets","position","uid")} for f in rep["findings"]]
    def test_ten_findings_marked_fixed_and_undone_in_one_action(self):
        before=self.content()
        result=self.api.findings_bulk(self.rid,self.ids,{"status":"fixed"})
        self.assertEqual((10,10),(result["count"],result["changed"]))
        self.assertTrue(all(f["status"]=="fixed" for f in self.api.get(self.rid)["findings"]))
        self.assertEqual({str(i):{"status":"open" if n<7 else "retest"} for n,i in enumerate(self.ids)},result["before"])
        self.api.findings_bulk_revert(self.rid,{"update":result["before"]})
        self.assertEqual(before,self.content())
    def test_severity_tags_and_targets(self):
        before=self.content()
        chosen=self.ids[:5]
        result=self.api.findings_bulk(self.rid,chosen,{"severity":"critical","tags_add":["retest-2026","WEB"],"tags_remove":["infra"],"targets_add":[self.db]})
        after={f["id"]:f for f in self.api.get(self.rid)["findings"]}
        for fid in chosen:
            self.assertEqual("critical",after[fid]["severity"])
            self.assertNotIn("Infra",after[fid]["tags"])
            self.assertIn("retest-2026",after[fid]["tags"])
            self.assertEqual(1,sum(1 for t in after[fid]["tags"] if t.lower()=="web"))
            self.assertIn(self.db,[t["uid"] for t in after[fid]["targets"]])
        self.assertEqual([{"uid":self.web,"keys":["IPv4"]},{"uid":self.db,"keys":[]}],after[self.ids[4]]["targets"])
        self.assertEqual("medium",after[self.ids[6]]["severity"])
        self.api.findings_bulk_revert(self.rid,{"update":result["before"]})
        self.assertEqual(before,self.content())
        result=self.api.findings_bulk(self.rid,[self.ids[4]],{"targets_remove":[self.web]})
        self.assertEqual([],self.api.finding_get(self.ids[4])["targets"])
        self.api.findings_bulk_revert(self.rid,{"update":result["before"]})
        self.assertEqual([{"uid":self.web,"keys":["IPv4"]}],self.api.finding_get(self.ids[4])["targets"])
    def test_unchanged_findings_are_not_recorded(self):
        result=self.api.findings_bulk(self.rid,self.ids,{"severity":"high"})
        self.assertEqual(5,result["changed"])
        self.assertEqual(sorted(str(i) for n,i in enumerate(self.ids) if n%2==0),sorted(result["before"]))
    def test_validation_and_atomicity(self):
        before=self.state()
        bad=[(self.ids,{"status":"nope"}),(self.ids,{"severity":"extreme"}),(self.ids,{"title":"x"}),(self.ids,{}),([],{"status":"fixed"}),(self.ids+[999999],{"status":"fixed"}),(self.ids,{"targets_add":["not-a-link"]}),(self.ids,{"delete":True,"status":"fixed"}),(self.ids,{"delete":"yes"}),(self.ids,"fixed"),(["x"],{"status":"fixed"})]
        for ids,patch in bad:
            with self.assertRaises(ValueError,msg=repr(patch)):self.api.findings_bulk(self.rid,ids,patch)
        self.assertEqual(before,self.state())
        other=self.api.create({"title":"Other"})
        stranger=self.api.finding_add(other["id"],{"title":"Elsewhere"})
        with self.assertRaises(ValueError):self.api.findings_bulk(self.rid,self.ids+[stranger["id"]],{"status":"fixed"})
        self.assertEqual("open",self.api.finding_get(stranger["id"])["status"])
        before=self.state()
        original=reports._set_finding_targets
        calls=[]
        def failing(cur,fid,rid,v):
            calls.append(fid)
            if len(calls)==3:raise RuntimeError("disk full")
            return original(cur,fid,rid,v)
        reports._set_finding_targets=failing
        try:
            with self.assertRaises(RuntimeError):self.api.findings_bulk(self.rid,self.ids,{"status":"fixed","targets_add":[self.db]})
        finally:reports._set_finding_targets=original
        self.assertEqual(before[0],self.state()[0])
        self.assertEqual(before[1],self.state()[1])
        with self.assertRaises(ValueError):self.api.findings_bulk_revert(self.rid,{"update":{str(self.ids[0]):{"title":"x"}}})
        with self.assertRaises(ValueError):self.api.findings_bulk_revert(self.rid,{})
    def test_bulk_delete_and_undo_restores_every_finding(self):
        before=self.content()
        chosen=[self.ids[1],self.ids[4],self.ids[8]]
        result=self.api.findings_bulk(self.rid,chosen,{"delete":True})
        self.assertEqual([1,4,8],[d["index"] for d in result["deleted"]])
        self.assertEqual(7,len(self.api.get(self.rid)["findings"]))
        self.assertEqual(3,len([e for e in recycle_bin.list_entries() if e.get("entity_type")==reports.TYPE_REPORT_FINDING]))
        revert=self.api.findings_bulk_revert(self.rid,{"restore":result["deleted"]})
        self.assertEqual(3,len(revert["restored"]))
        self.assertEqual(sorted(str(i) for i in chosen),sorted(revert["map"]))
        self.assertEqual(sorted(revert["restored"]),sorted(revert["map"].values()))
        after=self.content()
        strip=lambda rows:[{k:v for k,v in r.items() if k!="id"} for r in rows]
        self.assertEqual(strip(before),strip(after))
        self.assertEqual([{"uid":self.web,"keys":["IPv4"]}],after[4]["targets"])
if __name__=="__main__":unittest.main()
