import os,sys,unittest
from datetime import datetime,timedelta,timezone
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.projects import activity,store,time_store
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def project(self,name="Acme external 2026"):return store.create({"name":name,"client":"Acme Ltd"})
    def job(self,project,key,command,started,ended=""):
        with common_db.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,project_uid) VALUES(?,?,?,?,?,?,?,?,?,?)",(key,"s1",command,command,"terminal","done",0,started,ended or started,project["uid"]))
            con.commit()
class TimerTests(Base):
    def test_one_running_timer(self):
        first=self.project();second=self.project("Beta")
        started=time_store.timer_start(first["id"])
        self.assertEqual(first["id"],started["running"]["project_id"])
        switched=time_store.timer_start(second["id"])
        self.assertEqual([first["id"]],[item["project_id"] for item in switched["stopped"]])
        self.assertEqual(second["id"],time_store.running()["project_id"])
        with store.connection() as con:self.assertEqual(1,con.execute("SELECT COUNT(*) FROM ProjectTime WHERE ended_at=''").fetchone()[0])
        listed=time_store.time_list(first["id"])
        self.assertIsNone(listed["running"]);self.assertEqual(second["id"],listed["running_elsewhere"]["project_id"])
        self.assertEqual({"running":None,"stopped":[]},dict(time_store.timer_stop(first["id"]),running=None))
        stopped=time_store.timer_stop()
        self.assertEqual(1,len(stopped["stopped"]));self.assertIsNone(time_store.running())
        self.assertEqual("Operator",listed["entries"][0]["operator"])
    def test_operator_name_comes_from_settings_when_present(self):
        from Cores.Services import settings_service
        with mock.patch.object(settings_service,"get_operator_name",create=True,return_value="Mira"):
            self.assertEqual("Mira",time_store.operator_name())
    def test_manual_entries_validation_update_delete(self):
        project=self.project()
        entry=time_store.time_add(project["id"],{"started_at":"2026-12-01T09:00:00+01:00","ended_at":"2026-12-01T10:30:00+01:00","note":"Recon"})
        self.assertEqual((5400,"manual","2026-12-01T08:00:00+00:00"),(entry["seconds"],entry["source"],entry["started_at"]))
        minutes=time_store.time_add(project["id"],{"started_at":"2026-12-02T09:00:00Z","minutes":45})
        self.assertEqual(2700,minutes["seconds"])
        self.assertRaises(ValueError,time_store.time_add,project["id"],{"started_at":"2026-12-02T09:00:00Z","ended_at":"2026-12-02T08:00:00Z"})
        self.assertRaises(ValueError,time_store.time_add,project["id"],{"started_at":"2026-12-02T09:00:00Z","minutes":25*60})
        updated=time_store.time_update(entry["id"],{"ended_at":"2026-12-01T11:00:00+01:00","note":"Recon and scans"})
        self.assertEqual((7200,"Recon and scans"),(updated["seconds"],updated["note"]))
        self.assertTrue(time_store.time_delete(minutes["id"]))
        self.assertEqual(1,len(time_store.time_list(project["id"])["entries"]))
class TotalsTests(unittest.TestCase):
    def test_totals_split_at_midnight_and_follow_the_time_zone(self):
        entries=[{"started_at":"2026-12-01T23:00:00+00:00","seconds":7200}]
        utc=time_store.totals(entries,0)
        self.assertEqual([("2026-12-02",3600),("2026-12-01",3600)],[(day["day"],day["seconds"]) for day in utc["days"]])
        berlin=time_store.totals(entries,-60)
        self.assertEqual([("2026-12-02",7200)],[(day["day"],day["seconds"]) for day in berlin["days"]])
        new_york=time_store.totals(entries,300)
        self.assertEqual([("2026-12-01",7200)],[(day["day"],day["seconds"]) for day in new_york["days"]])
        self.assertEqual(7200,utc["total_seconds"]);self.assertEqual("2 h",utc["total_label"])
        week=time_store.totals([{"started_at":"2026-11-29T12:00:00+00:00","seconds":3600},{"started_at":"2026-11-30T12:00:00+00:00","seconds":1800}],0)["weeks"]
        self.assertEqual([("2026-W49",1800),("2026-W48",3600)],[(item["week"],item["seconds"]) for item in week])
class SuggestTests(Base):
    def test_suggest_groups_runs_by_gaps(self):
        project=self.project()
        base=datetime(2026,12,1,9,0,tzinfo=timezone.utc)
        for index,minutes in enumerate((0,10,25,120,130)):
            stamp=base+timedelta(minutes=minutes)
            self.job(project,f"j{index}",f"nmap -p {index} 10.0.0.5",stamp.isoformat(),(stamp+timedelta(minutes=2)).isoformat())
        window={"since":"2026-12-01","until":"2026-12-01"}
        sessions=time_store.suggest(project["id"],window)["sessions"]
        self.assertEqual(2,len(sessions))
        late,early=sessions
        self.assertEqual((3,"2026-12-01T09:00:00+00:00","2026-12-01T09:27:00+00:00"),(early["count"],early["started_at"],early["ended_at"]))
        self.assertEqual((2,12*60),(late["count"],late["seconds"]))
        result=time_store.apply_suggestions(project["id"],[early])
        self.assertEqual("suggested",result["entries"][0]["source"])
        self.assertEqual(1,len(time_store.suggest(project["id"],window)["sessions"]))
class ExportTests(Base):
    def test_csv_is_formula_safe_and_scrubbed(self):
        project=self.project()
        time_store.time_add(project["id"],{"started_at":"2026-12-01T09:00:00Z","minutes":30,"note":"=HYPERLINK(\"x\")"})
        content=time_store.export_csv(project["id"])["content"]
        self.assertIn("'=HYPERLINK",content);self.assertIn("0.50",content)
        self.assertEqual("'+1",activity.safe_cell("+1"));self.assertEqual("ok",activity.safe_cell("ok"))
    def test_report_values(self):
        project=self.project()
        self.job(project,"j1","whoami","2026-12-01T09:00:00+00:00")
        self.job(project,"j2","whoami","2026-12-03T09:00:00+00:00")
        time_store.time_add(project["id"],{"started_at":"2026-12-01T09:00:00Z","minutes":90})
        values=time_store.report_values(project["uid"],0)
        self.assertEqual(("2026-12-01 to 2026-12-03","1.5"),(values["testing_window"],values["hours"]))
        self.assertEqual({},time_store.report_values("pj_0000000000000000"))
if __name__=="__main__":unittest.main()
