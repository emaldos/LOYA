import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,note_targets
from Cores.Services import notes_service,reports_service,targets_service
from Cores.Services.projects import binding,overview,store
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        ok,message,row=targets_service.Store().create_profile_target("web01","host")
        self.assertTrue(ok,message)
        self.target=row["id"]
        self.project=store.create({"name":"Acme external","client":"Acme Ltd","target_ids":[self.target]})
    def tearDown(self):self.iso.stop()
    def note(self,name):
        nid,_count,_action=notes_service.save_note(common_db.db_path(),None,name,"Recon","<p>"+name+"</p>",None,"")
        return nid
    def job(self,key,started,project_uid=None,command="nmap -sV web01"):
        with common_db.connection() as con:con.execute("INSERT INTO TerminalJobs(job_key,session_id,command,source,state,exit_code,started_at,ended_at,profile,project_uid) VALUES(?,?,?,?,?,?,?,?,?,?)",(key,"s1",command,"terminal","done",0,started,started,"web01",project_uid))
    def evidence(self,uid,created,project_uid):
        with common_db.connection() as con:con.execute("INSERT INTO ReportEvidence(uid,kind,title,command,content,created_at,project_uid) VALUES(?,?,?,?,?,?,?)",(uid,"command","Port scan","nmap","output",created,project_uid))
class OverviewTests(Base):
    def test_counts_findings_notes_and_loot(self):
        report=reports_service.create_report({"title":"Acme report","findings":[{"title":"SQLi","severity":"critical"},{"title":"XSS","severity":"high"},{"title":"Info","severity":"info"},{"title":"Weird","severity":"nope"}]})
        store.link(self.project["id"],[{"kind":"report","ref":report["uid"]}])
        direct=self.note("Direct note");via=self.note("Target note");self.note("Other note")
        store.link(self.project["id"],[{"kind":"note","ref":str(direct)}])
        with common_db.connection() as con:
            note_targets.add_link(con.cursor(),via,"default",self.target)
            note_targets.add_link(con.cursor(),direct,"default",self.target)
            con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,created_at,updated_at) VALUES('default',?,'password','admin','Winter2024!','x','x')",(self.target,))
            con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,created_at,updated_at) VALUES('default','other','password','root','toor','x','x')")
        self.evidence("ev1","2026-12-01T10:00:00+00:00",self.project["uid"])
        result=overview.overview(self.project["id"])
        self.assertEqual([(self.target,"web01",True,"ok")],[(t["target_id"],t["name"],t["default"],t["state"]) for t in result["targets"]])
        self.assertEqual({"critical":1,"high":1,"medium":0,"low":0,"info":2},result["reports"][0]["findings"])
        self.assertEqual(4,result["findings_total"])
        self.assertEqual({(direct,"link"),(via,"target")},{(n["id"],n["via"]) for n in result["notes"]})
        self.assertEqual((1,1),(result["loot_count"],result["evidence_count"]))
        text=json.dumps(result)
        self.assertNotIn("Winter2024!",text);self.assertNotIn("admin",text)
        self.assertEqual(self.project["uid"],result["project"]["uid"])
    def test_runs_come_from_tagged_jobs_only(self):
        self.job("k1","2026-12-01T10:00:00+00:00",self.project["uid"])
        self.job("k2","2026-12-01T11:00:00+00:00",self.project["uid"],"ffuf -u http://web01")
        self.job("k3","2026-12-01T12:00:00+00:00",None)
        self.job("k4","2026-12-01T13:00:00+00:00","pj_00000000000000aa")
        runs=overview.runs(self.project["id"])
        self.assertEqual(["k2","k1"],[run["job_key"] for run in runs])
        self.assertEqual(("web01","done",0),(runs[0]["target_name"],runs[0]["state"],runs[0]["exit_code"]))
        self.assertEqual(["k1"],[run["job_key"] for run in overview.runs(self.project["id"],50,"2026-12-01T11:00:00+00:00")])
        self.assertEqual(1,len(overview.runs(self.project["id"],1)))
        self.assertEqual(["k2","k1"],[run["job_key"] for run in overview.overview(self.project["id"])["runs"]])
    def test_timeline_merges_newest_first(self):
        self.job("k1","2030-01-01T10:00:00+00:00",self.project["uid"])
        self.evidence("ev1","2030-01-01T11:00:00+00:00",self.project["uid"])
        store.add_event(self.project["id"],"milestone","Kick-off",ts="2030-01-01T12:00:00+00:00")
        items=overview.timeline(self.project["id"])
        self.assertEqual(["milestone","evidence","run"],[item["kind"] for item in items[:3]])
        self.assertEqual({"created","link"},{item["kind"] for item in items[3:]})
        self.assertEqual(["run"],[item["kind"] for item in overview.timeline(self.project["id"],kinds=["run"])])
        self.assertEqual(["run"],[item["kind"] for item in overview.timeline(self.project["id"],"2030-01-01T11:00:00+00:00",1)])
class BindingTests(Base):
    def test_options_and_states(self):
        options=binding.binding_options()
        self.assertEqual("default",options["workspace_id"])
        self.assertEqual([(self.project["uid"],[self.target])],[(p["uid"],[t["target_id"] for t in p["targets"]]) for p in options["projects"]])
        state=binding.binding_state(self.project["uid"])
        self.assertEqual(("ok",self.target),(state["state"],state["target"]["target_id"]))
        self.assertEqual("target_missing",binding.binding_state(self.project["uid"],"gone")["state"])
        self.assertEqual("deleted",binding.binding_state("pj_00000000000000aa")["state"])
        from Cores.Services import archive_service
        archive_service.archive("projects",[self.project["id"]])
        self.assertEqual("archived",binding.binding_state(self.project["uid"])["state"])
        self.assertEqual([],binding.binding_options()["projects"])
        from Cores import target_profiles
        ok,_message,other=target_profiles.create_profile("Other")
        target_profiles.switch_profile(other)
        state=binding.binding_state(self.project["uid"],self.target)
        self.assertEqual(("other_workspace","Default"),(state["state"],state["project"]["workspace_name"]))
if __name__=="__main__":unittest.main()
